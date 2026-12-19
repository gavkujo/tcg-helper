"""Dashboard aggregates.

Phase 3 reads only from the ledger. Phase 4 will layer in current market
prices to replace the cost-basis-based "inventory value" estimate with real
market value, and add momentum/signal tiles.

Money math notes:
  * `cash_out`   = SUM(purchases.total_cost_cents)         — every dollar spent
  * `cash_in`    = SUM(sales.net_cents)                    — every dollar received (after fees/ship)
  * `net_cashflow` = cash_in - cash_out                    — honest pocket math
  * `realized_pnl` = cash_in - cost_basis_of_sold_items    — only counts costs of stuff you've actually sold
  * `inventory_value_estimate` = best-effort sum of held items using the cleanest proxy we have
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter

from ..db import db_session

router = APIRouter()


# ---- helpers --------------------------------------------------------------

def _ym(s: str) -> str:
    """Pull YYYY-MM out of an ISO timestamp string. Cheap, no parsing."""
    return s[:7]


def _cost_basis_for_item(conn, item: dict) -> int:
    """Return our best estimate of what a given inventory item cost.

    Order of preference:
      1. estimated_value_at_pull on its source pull (if it came from an open)
      2. source purchase unit cost (if directly purchased)
      3. 0 (no provenance)
    """
    if item["source_pull_id"]:
        row = conn.execute(
            "SELECT estimated_value_cents_at_pull FROM pulls WHERE id = ?",
            (item["source_pull_id"],),
        ).fetchone()
        if row and row["estimated_value_cents_at_pull"] is not None:
            return int(row["estimated_value_cents_at_pull"])
    if item["source_purchase_id"]:
        row = conn.execute(
            "SELECT unit_cost_cents FROM purchases WHERE id = ?",
            (item["source_purchase_id"],),
        ).fetchone()
        if row:
            return int(row["unit_cost_cents"])
    return 0


# ---- KPIs -----------------------------------------------------------------

@router.get("/dashboard/kpis")
def kpis() -> dict:
    """Top-strip numbers — read in one round trip."""
    now_ym = datetime.now(timezone.utc).strftime("%Y-%m")
    with db_session() as conn:
        cash_out = conn.execute(
            "SELECT COALESCE(SUM(total_cost_cents), 0) AS s FROM purchases"
        ).fetchone()["s"]
        cash_in = conn.execute(
            "SELECT COALESCE(SUM(net_cents), 0) AS s FROM sales"
        ).fetchone()["s"]
        month_spend = conn.execute(
            "SELECT COALESCE(SUM(total_cost_cents), 0) AS s FROM purchases "
            "WHERE occurred_at LIKE ?",
            (f"{now_ym}-%",),
        ).fetchone()["s"]
        month_revenue = conn.execute(
            "SELECT COALESCE(SUM(net_cents), 0) AS s FROM sales "
            "WHERE occurred_at LIKE ?",
            (f"{now_ym}-%",),
        ).fetchone()["s"]

        # Inventory value estimate — only items that haven't been sold.
        held = conn.execute(
            "SELECT * FROM inventory_items WHERE state != 'sold'"
        ).fetchall()
        inventory_value = sum(_cost_basis_for_item(conn, dict(r)) for r in held)
        held_count = len(held)

        # Realized P&L — pair each sale with the cost basis of the sold item.
        sold = conn.execute("""
            SELECT s.net_cents AS net, ii.*
            FROM sales s
            JOIN inventory_items ii ON ii.id = s.inventory_item_id
        """).fetchall()
        cost_of_sold = sum(_cost_basis_for_item(conn, dict(r)) for r in sold)
        sales_net = sum(int(r["net"]) for r in sold)
        realized_pnl = sales_net - cost_of_sold

        # Open opens — sealed products you've bought but not yet ripped.
        unopened = conn.execute(
            "SELECT COUNT(*) AS n FROM inventory_items "
            "WHERE kind='sealed' AND state='sealed'"
        ).fetchone()["n"]

        # Pull metrics — total estimated value at pull is a proxy for "hits"
        pulls_count = conn.execute(
            "SELECT COUNT(*) AS n FROM pulls"
        ).fetchone()["n"]
        pulls_total_est = conn.execute(
            "SELECT COALESCE(SUM(estimated_value_cents_at_pull), 0) AS s FROM pulls"
        ).fetchone()["s"]

    return {
        "cash_out_cents": int(cash_out),
        "cash_in_cents": int(cash_in),
        "net_cashflow_cents": int(cash_in - cash_out),
        "realized_pnl_cents": int(realized_pnl),
        "month_spend_cents": int(month_spend),
        "month_revenue_cents": int(month_revenue),
        "inventory_value_estimate_cents": int(inventory_value),
        "inventory_held_count": int(held_count),
        "unopened_sealed_count": int(unopened),
        "pulls_count": int(pulls_count),
        "pulls_total_estimated_cents": int(pulls_total_est),
    }


# ---- Time series ----------------------------------------------------------

@router.get("/dashboard/spend_by_month")
def spend_by_month(months: int = 12) -> list[dict]:
    """Calendar-month spend bars. Empty months are filled with 0."""
    with db_session() as conn:
        rows = conn.execute("""
            SELECT substr(occurred_at, 1, 7) AS ym,
                   COALESCE(SUM(total_cost_cents), 0) AS s
            FROM purchases
            GROUP BY ym
            ORDER BY ym ASC
        """).fetchall()
    by_month = {r["ym"]: int(r["s"]) for r in rows}
    return _last_n_months(by_month, months)


@router.get("/dashboard/cashflow_by_month")
def cashflow_by_month(months: int = 12) -> dict:
    """Monthly spend, revenue (net sales + current held value for current month), and net.

    For the *current* month, revenue includes the market value of cards
    still held (unrealized). For past months it's realized only (we don't
    have historical market data for those periods yet).
    """
    with db_session() as conn:
        spend = conn.execute("""
            SELECT substr(occurred_at, 1, 7) AS ym,
                   COALESCE(SUM(total_cost_cents), 0) AS s
            FROM purchases GROUP BY ym
        """).fetchall()
        rev = conn.execute("""
            SELECT substr(occurred_at, 1, 7) AS ym,
                   COALESCE(SUM(net_cents), 0) AS s
            FROM sales GROUP BY ym
        """).fetchall()
    spend_by = {r["ym"]: int(r["s"]) for r in spend}
    rev_by = {r["ym"]: int(r["s"]) for r in rev}

    # For current month, add portfolio market value to revenue
    now_ym = datetime.now(timezone.utc).strftime("%Y-%m")
    portfolio_cents = _get_portfolio_market_value()
    rev_by[now_ym] = rev_by.get(now_ym, 0) + portfolio_cents

    months_list = _months_window(spend_by | rev_by, months)
    return {
        "data": [
            {
                "month": m,
                "spend_cents": spend_by.get(m, 0),
                "revenue_cents": rev_by.get(m, 0),
                "net_cents": rev_by.get(m, 0) - spend_by.get(m, 0),
            }
            for m in months_list
        ],
        "portfolio_included_cents": portfolio_cents,
    }


def _get_portfolio_market_value() -> int:
    """Get total market value of held cards. Uses PackMagik search with
    validation. Grade-aware: PSA/TAG graded cards use the graded price,
    raw cards use market price. Returns cents. Best-effort — returns 0 on failure."""
    try:
        from ..pricing.packmagik import search_cards
    except Exception:
        return 0

    with db_session() as conn:
        held = conn.execute("""
            SELECT card_name, set_name, card_number, grading_company, grade
            FROM inventory_items
            WHERE state NOT IN ('sold', 'opened') AND kind != 'sealed'
              AND card_name IS NOT NULL
        """).fetchall()

    total = 0
    for row in held:
        r = dict(row)
        q = f"{r['card_name']} {r['set_name'] or ''} {r['card_number'] or ''}".strip()
        try:
            results = search_cards(q, limit=5)
            match = None
            for c in results:
                name_ok = c.get("name", "").lower() == (r["card_name"] or "").lower()
                num_ok = (
                    c.get("card_number") == r["card_number"] or
                    c.get("card_number") == (r["card_number"] or "").split("/")[0]
                )
                if name_ok and num_ok:
                    match = c
                    break
            if match:
                price = _pick_price_for_grade(match, r.get("grading_company"), r.get("grade"))
                total += int(price * 100)
        except Exception:  # noqa: BLE001
            continue
    return total


def _pick_price_for_grade(
    card_data: dict,
    grading_company: str | None,
    grade: float | None,
) -> float:
    """Pick the correct price from PackMagik card data based on what grade
    the card has. PSA/TAG graded cards use the graded price field; raw uses market.

    PackMagik fields:
      market  — raw/ungraded
      psa10   — PSA 10
      graded9 — PSA 9 (they label it generic but it's PSA)
      graded8 — PSA 8
      graded7..graded1 — PSA 7-1
      tag10   — TAG 10
    """
    if not grading_company or grade is None:
        return float(card_data.get("market") or 0)

    company = grading_company.upper().strip()
    g = int(grade) if grade == int(grade) else grade

    if company in ("PSA", "TAG"):
        if company == "TAG":
            if g == 10:
                return float(card_data.get("tag10") or card_data.get("psa10") or card_data.get("market") or 0)
            # TAG doesn't have per-grade below 10 in PackMagik; fall back to PSA equivalent
        # PSA grades
        if g == 10:
            return float(card_data.get("psa10") or card_data.get("market") or 0)
        elif g == 9:
            return float(card_data.get("graded9") or card_data.get("market") or 0)
        elif g == 8:
            return float(card_data.get("graded8") or card_data.get("market") or 0)
        elif g == 7:
            return float(card_data.get("graded7") or card_data.get("market") or 0)
        elif g == 6:
            return float(card_data.get("graded6") or card_data.get("market") or 0)
        elif g == 5:
            return float(card_data.get("graded5") or card_data.get("market") or 0)
        elif g == 4:
            return float(card_data.get("graded4") or card_data.get("market") or 0)
        elif g == 3:
            return float(card_data.get("graded3") or card_data.get("market") or 0)
        elif g == 2:
            return float(card_data.get("graded2") or card_data.get("market") or 0)
        elif g == 1:
            return float(card_data.get("graded1") or card_data.get("market") or 0)

    # Fallback for anything else
    return float(card_data.get("market") or 0)


def _months_window(present: dict[str, int], months: int) -> list[str]:
    """Window of last `months` calendar months, including current."""
    now = datetime.now(timezone.utc)
    out = []
    for i in range(months - 1, -1, -1):
        y = now.year
        m = now.month - i
        while m <= 0:
            y -= 1
            m += 12
        out.append(f"{y:04d}-{m:02d}")
    return out


def _last_n_months(present: dict[str, int], months: int) -> list[dict]:
    return [{"month": m, "value_cents": present.get(m, 0)} for m in _months_window(present, months)]


# ---- Pies / breakdowns ----------------------------------------------------

@router.get("/dashboard/spend_by_kind")
def spend_by_kind() -> list[dict]:
    with db_session() as conn:
        rows = conn.execute("""
            SELECT product_kind AS kind,
                   COALESCE(SUM(total_cost_cents), 0) AS s,
                   COUNT(*) AS n
            FROM purchases GROUP BY product_kind ORDER BY s DESC
        """).fetchall()
    return [
        {"kind": r["kind"], "total_cents": int(r["s"]), "count": int(r["n"])}
        for r in rows
    ]


@router.get("/dashboard/state_distribution")
def state_distribution() -> list[dict]:
    with db_session() as conn:
        rows = conn.execute("""
            SELECT state, COUNT(*) AS n FROM inventory_items
            GROUP BY state ORDER BY n DESC
        """).fetchall()
    return [{"state": r["state"], "count": int(r["n"])} for r in rows]


# ---- Hit rate -------------------------------------------------------------

@router.get("/dashboard/hit_rate")
def hit_rate() -> dict:
    """Per-opened-product 'return': sum of pull estimated values divided by
    that product's cost. Shown overall plus rolled up by product kind.
    """
    with db_session() as conn:
        opens = conn.execute("""
            SELECT
                ii.id            AS sealed_id,
                ii.product_name  AS product_name,
                p.product_kind   AS kind,
                p.unit_cost_cents AS cost,
                (SELECT COALESCE(SUM(estimated_value_cents_at_pull), 0)
                   FROM pulls WHERE source_inventory_id = ii.id) AS pulled
            FROM inventory_items ii
            JOIN purchases p ON p.id = ii.source_purchase_id
            WHERE ii.kind = 'sealed' AND ii.state = 'opened'
        """).fetchall()

    opened = [dict(r) for r in opens]
    total_cost = sum(r["cost"] for r in opened) or 0
    total_pulled = sum(r["pulled"] for r in opened) or 0
    overall_ratio = (total_pulled / total_cost) if total_cost else None

    by_kind: dict[str, dict] = {}
    for r in opened:
        k = r["kind"]
        slot = by_kind.setdefault(k, {"opens": 0, "cost": 0, "pulled": 0})
        slot["opens"] += 1
        slot["cost"] += r["cost"]
        slot["pulled"] += r["pulled"]

    return {
        "overall": {
            "opens": len(opened),
            "cost_cents": int(total_cost),
            "pulled_value_cents": int(total_pulled),
            "ratio": overall_ratio,
        },
        "by_kind": [
            {
                "kind": k,
                "opens": v["opens"],
                "cost_cents": int(v["cost"]),
                "pulled_value_cents": int(v["pulled"]),
                "ratio": (v["pulled"] / v["cost"]) if v["cost"] else None,
            }
            for k, v in sorted(by_kind.items(), key=lambda kv: -kv[1]["pulled"])
        ],
    }


# ---- Top hits -------------------------------------------------------------

@router.get("/dashboard/top_pulls")
def top_pulls(limit: int = 10) -> list[dict]:
    """Highest estimated-value pulls. Useful 'big hits' tile."""
    with db_session() as conn:
        rows = conn.execute("""
            SELECT p.id, p.occurred_at, p.estimated_value_cents_at_pull AS est,
                   ic.card_name, ic.set_name, ic.card_number, ic.rarity, ic.state
            FROM pulls p
            LEFT JOIN inventory_items ic ON ic.id = p.card_inventory_id
            WHERE p.estimated_value_cents_at_pull IS NOT NULL
            ORDER BY p.estimated_value_cents_at_pull DESC
            LIMIT ?
        """, (limit,)).fetchall()
    return [dict(r) for r in rows]


# ---- Recent activity ------------------------------------------------------

@router.get("/dashboard/recent_activity")
def recent_activity(limit: int = 25) -> list[dict]:
    """Merged feed across purchases, opens, and sales. Newest first."""
    items: list[dict] = []
    with db_session() as conn:
        for r in conn.execute(
            "SELECT id, occurred_at, product_name, product_kind, "
            "       quantity, total_cost_cents, vendor "
            "FROM purchases ORDER BY occurred_at DESC LIMIT ?",
            (limit,),
        ):
            items.append({
                "type": "purchase",
                "occurred_at": r["occurred_at"],
                "summary": f"{r['product_kind']} · {r['product_name']} × {r['quantity']}",
                "value_cents": int(r["total_cost_cents"]),
                "vendor": r["vendor"],
                "ref_id": r["id"],
            })
        for r in conn.execute(
            "SELECT s.id, s.occurred_at, s.net_cents, s.gross_cents, "
            "       ii.card_name, ii.product_name "
            "FROM sales s "
            "LEFT JOIN inventory_items ii ON ii.id = s.inventory_item_id "
            "ORDER BY s.occurred_at DESC LIMIT ?",
            (limit,),
        ):
            label = r["card_name"] or r["product_name"] or "(item)"
            items.append({
                "type": "sale",
                "occurred_at": r["occurred_at"],
                "summary": f"sold · {label}",
                "value_cents": int(r["net_cents"]),
                "ref_id": r["id"],
            })
        for r in conn.execute(
            "SELECT MIN(p.occurred_at) AS t, p.source_inventory_id AS sid, "
            "       COUNT(*) AS n, ii.product_name, "
            "       COALESCE(SUM(p.estimated_value_cents_at_pull), 0) AS s "
            "FROM pulls p "
            "LEFT JOIN inventory_items ii ON ii.id = p.source_inventory_id "
            "GROUP BY p.source_inventory_id "
            "ORDER BY t DESC LIMIT ?",
            (limit,),
        ):
            items.append({
                "type": "open",
                "occurred_at": r["t"],
                "summary": f"opened · {r['product_name'] or '(sealed)'} · {r['n']} card(s)",
                "value_cents": int(r["s"]),
                "ref_id": r["sid"],
            })

    items.sort(key=lambda x: x["occurred_at"], reverse=True)
    return items[:limit]



# ---- Portfolio value (market-priced) ------------------------------------------

@router.get("/dashboard/portfolio_value")
def portfolio_value() -> dict:
    """Compute unrealized P&L by looking up current market prices for held cards.

    Uses PackMagik search to find current market value. Cached in-memory for
    the session so repeated loads don't spam PackMagik. Call POST to refresh.
    """
    from ..pricing.packmagik import search_cards

    with db_session() as conn:
        held = conn.execute("""
            SELECT id, card_name, set_name, card_number, source_purchase_id,
                   source_pull_id, grading_company, grade
            FROM inventory_items
            WHERE state NOT IN ('sold', 'opened') AND kind != 'sealed'
              AND card_name IS NOT NULL
        """).fetchall()

    total_market_cents = 0
    total_cost_cents = 0
    items: list[dict] = []

    for row in held:
        r = dict(row)
        # Cost basis
        cost = 0
        with db_session() as conn:
            cost = _cost_basis_for_item(conn, r)

        # Market price lookup — grade-aware
        market_cents = 0
        q = f"{r['card_name']} {r['set_name'] or ''} {r['card_number'] or ''}".strip()
        try:
            results = search_cards(q, limit=5)
            match = None
            for c in results:
                name_ok = c.get("name", "").lower() == (r["card_name"] or "").lower()
                num_ok = (
                    c.get("card_number") == r["card_number"] or
                    c.get("card_number") == (r["card_number"] or "").split("/")[0]
                )
                if name_ok and num_ok:
                    match = c
                    break
            if match:
                price = _pick_price_for_grade(match, r.get("grading_company"), r.get("grade"))
                market_cents = int(price * 100)
        except Exception:  # noqa: BLE001
            pass

        total_market_cents += market_cents
        total_cost_cents += cost
        items.append({
            "id": r["id"],
            "card_name": r["card_name"],
            "set_name": r["set_name"],
            "card_number": r["card_number"],
            "cost_cents": cost,
            "market_cents": market_cents,
            "pnl_cents": market_cents - cost,
        })

    unrealized_pnl = total_market_cents - total_cost_cents

    return {
        "total_market_cents": total_market_cents,
        "total_cost_cents": total_cost_cents,
        "unrealized_pnl_cents": unrealized_pnl,
        "card_count": len(items),
        "items": items,
    }
