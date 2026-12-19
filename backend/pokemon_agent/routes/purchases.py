"""Purchases — money out + inventory in.

A purchase is the universal cash-flow event. Depending on `product_kind`
it may also create inventory items:

  * sealed_*   -> N sealed inventory_items, state='sealed'
  * single_pack -> N sealed inventory_items (treated like a tiny sealed product)
  * single_card -> N raw_card inventory_items, state='raw'
  * grading_fee / shipping / other -> no inventory created

Wiki side-effects: vendor page is upserted, set page is upserted (if
identifiable), and log.md gets an entry.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import wiki
from ..db import db_session

router = APIRouter()

ProductKind = Literal[
    "booster_box",
    "etb",
    "booster_bundle",
    "single_pack",
    "single_card",
    "sealed_other",
    "grading_fee",
    "shipping",
    "other",
]

SEALED_KINDS: set[str] = {
    "booster_box", "etb", "booster_bundle", "single_pack", "sealed_other",
}


class PurchaseCreate(BaseModel):
    occurred_at: Optional[str] = None  # ISO8601, defaults to now
    vendor: Optional[str] = None
    product_name: str = Field(min_length=1)
    product_kind: ProductKind
    quantity: int = Field(ge=1, default=1)
    unit_cost_cents: int = Field(ge=0)
    currency: str = "USD"
    notes: Optional[str] = None
    raw_path: Optional[str] = None  # source receipt in raw/ if any

    # Set / card metadata used to enrich the wiki and (for singles) the
    # auto-created inventory rows.
    set_name: Optional[str] = None
    set_code: Optional[str] = None
    card_name: Optional[str] = None
    card_number: Optional[str] = None
    rarity: Optional[str] = None


class PurchaseRow(BaseModel):
    id: int
    occurred_at: str
    vendor: Optional[str]
    product_name: str
    product_kind: str
    quantity: int
    unit_cost_cents: int
    total_cost_cents: int
    currency: str
    notes: Optional[str]
    raw_path: Optional[str]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_occurred_at(value: Optional[str]) -> str:
    if not value:
        return _now_iso()
    # Accept "YYYY-MM-DD" or ISO datetime; normalize to ISO.
    try:
        if len(value) == 10:  # date only
            dt = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        else:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError as e:
        raise HTTPException(400, f"invalid occurred_at: {e}") from e


@router.post("/purchases", response_model=dict)
def create_purchase(p: PurchaseCreate) -> dict:
    occurred_at = _resolve_occurred_at(p.occurred_at)
    total = p.unit_cost_cents * p.quantity

    pages_touched: list[str] = []

    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO purchases
              (occurred_at, vendor, product_name, product_kind, quantity,
               unit_cost_cents, total_cost_cents, currency, notes, raw_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                occurred_at, p.vendor, p.product_name, p.product_kind,
                p.quantity, p.unit_cost_cents, total, p.currency, p.notes,
                p.raw_path,
            ),
        )
        purchase_id = int(cur.lastrowid)

        # Wiki: vendor page
        if p.vendor:
            page = wiki.vendor_page(p.vendor)
            pages_touched.append(page)
            wiki.link_ledger_to_pages(
                conn, entity_type="purchase", entity_id=purchase_id,
                pages=[page],
            )

        # Wiki: set page
        if p.set_name:
            page = wiki.set_page(p.set_name, p.set_code)
            pages_touched.append(page)
            wiki.link_ledger_to_pages(
                conn, entity_type="purchase", entity_id=purchase_id,
                pages=[page],
            )

        # Inventory creation rules.
        created_inventory_ids: list[int] = []
        if p.product_kind in SEALED_KINDS:
            for _ in range(p.quantity):
                cur = conn.execute(
                    """
                    INSERT INTO inventory_items
                      (kind, product_name, set_code, set_name,
                       state, source_purchase_id, acquired_at)
                    VALUES ('sealed', ?, ?, ?, 'sealed', ?, ?)
                    """,
                    (
                        p.product_name, p.set_code, p.set_name,
                        purchase_id, occurred_at,
                    ),
                )
                created_inventory_ids.append(int(cur.lastrowid))

        elif p.product_kind == "single_card":
            if not p.card_name:
                raise HTTPException(
                    400,
                    "single_card purchases require card_name",
                )
            page = wiki.card_page(p.card_name, p.set_name, p.card_number)
            pages_touched.append(page)
            for _ in range(p.quantity):
                cur = conn.execute(
                    """
                    INSERT INTO inventory_items
                      (kind, set_code, set_name, card_name, card_number,
                       rarity, state, source_purchase_id, acquired_at)
                    VALUES ('raw_card', ?, ?, ?, ?, ?, 'raw', ?, ?)
                    """,
                    (
                        p.set_code, p.set_name, p.card_name, p.card_number,
                        p.rarity, purchase_id, occurred_at,
                    ),
                )
                inv_id = int(cur.lastrowid)
                created_inventory_ids.append(inv_id)
                wiki.link_ledger_to_pages(
                    conn, entity_type="inventory_item",
                    entity_id=inv_id, pages=[page],
                )

        # Else: grading_fee / shipping / other — no inventory created.

    money = f"{p.currency} {total / 100:.2f}"
    log_line = (
        f"purchase #{purchase_id} · {p.product_kind} · {p.product_name}"
        f" × {p.quantity} · {money}"
    )
    if p.vendor:
        log_line += f" · {p.vendor}"
    wiki.append_log(log_line)

    return {
        "id": purchase_id,
        "occurred_at": occurred_at,
        "total_cost_cents": total,
        "inventory_ids_created": created_inventory_ids,
        "wiki_pages": [pg for pg in pages_touched if pg],
    }


@router.get("/purchases", response_model=list[PurchaseRow])
def list_purchases(
    limit: int = 200,
    kind: Optional[str] = None,
    vendor: Optional[str] = None,
) -> list[dict]:
    where: list[str] = []
    args: list = []
    if kind:
        where.append("product_kind = ?")
        args.append(kind)
    if vendor:
        where.append("vendor = ?")
        args.append(vendor)
    sql = "SELECT * FROM purchases"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY occurred_at DESC LIMIT ?"
    args.append(limit)
    with db_session() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


@router.get("/purchases/{purchase_id}", response_model=PurchaseRow)
def get_purchase(purchase_id: int) -> dict:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM purchases WHERE id = ?", (purchase_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "purchase not found")
    return dict(row)


@router.get("/purchases/summary/totals")
def purchase_totals() -> dict:
    """Quick aggregate used by the Purchases page header."""
    with db_session() as conn:
        total = conn.execute(
            "SELECT COALESCE(SUM(total_cost_cents), 0) AS s FROM purchases"
        ).fetchone()["s"]
        by_kind = conn.execute(
            "SELECT product_kind, COALESCE(SUM(total_cost_cents),0) AS s, "
            "       COUNT(*) AS n "
            "FROM purchases GROUP BY product_kind ORDER BY s DESC"
        ).fetchall()
        # Sum for current calendar month UTC
        ym = datetime.now(timezone.utc).strftime("%Y-%m")
        month = conn.execute(
            "SELECT COALESCE(SUM(total_cost_cents),0) AS s FROM purchases "
            "WHERE occurred_at LIKE ?",
            (f"{ym}-%",),
        ).fetchone()["s"]
    return {
        "total_cents": total,
        "month_to_date_cents": month,
        "by_kind": [
            {"kind": r["product_kind"], "total_cents": r["s"], "count": r["n"]}
            for r in by_kind
        ],
    }
