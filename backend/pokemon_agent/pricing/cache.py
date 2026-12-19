"""Persistence for scraped prices.

Writes to `prices_solds` (uniqueness on `source + listing_url` so re-scrapes
are idempotent) and `prices_actives` (always appended; we'll roll up by
seen_at when querying).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from ..db import db_session
from .ebay import Listing


def save_solds(card_key: str, listings: Iterable[Listing], source: str = "ebay") -> int:
    n = 0
    with db_session() as conn:
        for lst in listings:
            if not lst.sold_at:
                continue
            try:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO prices_solds
                      (card_key, sold_at, price_cents, source, listing_url, raw_title)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (card_key, lst.sold_at, lst.price_cents, source, lst.url, lst.title),
                )
                if conn.total_changes:
                    n += 1
            except Exception:  # noqa: BLE001
                continue
    return n


def save_actives(card_key: str, listings: Iterable[Listing], source: str = "ebay") -> int:
    n = 0
    with db_session() as conn:
        for lst in listings:
            try:
                conn.execute(
                    """
                    INSERT INTO prices_actives
                      (card_key, seen_at, price_cents, source, listing_url, raw_title)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (card_key, lst.seen_at, lst.price_cents, source, lst.url, lst.title),
                )
                n += 1
            except Exception:  # noqa: BLE001
                continue
    return n


def load_solds(card_key: str, *, days: int | None = None) -> list[dict]:
    sql = "SELECT sold_at, price_cents, source FROM prices_solds WHERE card_key = ?"
    args: list = [card_key]
    if days is not None:
        cutoff = (datetime.now(timezone.utc).date()).isoformat()
        sql += " AND sold_at >= date(?, ?)"
        args.extend([cutoff, f"-{days} day"])
    sql += " ORDER BY sold_at ASC"
    with db_session() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def load_actives_snapshot(card_key: str, *, hours: int = 24) -> list[dict]:
    """Most-recent active observations within the last `hours`."""
    sql = """
        SELECT seen_at, price_cents, source, listing_url, raw_title
        FROM prices_actives
        WHERE card_key = ?
          AND seen_at >= datetime('now', ?)
        ORDER BY price_cents ASC
    """
    with db_session() as conn:
        rows = conn.execute(sql, (card_key, f"-{hours} hours")).fetchall()
    return [dict(r) for r in rows]


def watchlist_keys() -> list[str]:
    """All card_keys we should be polling regularly. Combines:
       * everything in the explicit `watchlist` table
       * card keys derivable from currently-held inventory items
    """
    from .card_keys import grade_string, make_card_key

    keys: set[str] = set()
    with db_session() as conn:
        for r in conn.execute("SELECT card_key FROM watchlist"):
            keys.add(r["card_key"])
        for r in conn.execute("""
            SELECT set_code, set_name, card_number, grading_company, grade
            FROM inventory_items
            WHERE state != 'sold' AND kind != 'sealed'
        """):
            grade = grade_string(r["grading_company"], r["grade"])
            for g in _grades_to_track(grade):
                ck = make_card_key(
                    set_code=r["set_code"],
                    set_name=r["set_name"],
                    card_number=r["card_number"],
                    grade=g,
                )
                if ck:
                    keys.add(ck)
    return sorted(keys)


def _grades_to_track(owned_grade: str) -> set[str]:
    """For each owned card, what grades should we track?

    For a graded card we just track that grade. For raw cards we track the
    raw price *and* the PSA 9 / PSA 10 hypotheticals — that's how the
    grading-EV math works.
    """
    if owned_grade == "RAW":
        return {"RAW", "PSA9", "PSA10"}
    return {owned_grade}


def watchlist_idents() -> list[dict]:
    """Resolve watchlist card_keys back to enough card metadata to query
    eBay. Joins inventory_items for owned cards; manual watchlist entries
    only have card_key (we'll skip them in Phase 4.0 — pinning lookup is
    Phase 4.5)."""
    from .card_keys import grade_string

    out: list[dict] = []
    seen: set[str] = set()
    with db_session() as conn:
        for r in conn.execute("""
            SELECT set_code, set_name, card_number, card_name,
                   grading_company, grade
            FROM inventory_items
            WHERE state != 'sold' AND kind != 'sealed'
              AND card_number IS NOT NULL
        """):
            from .card_keys import make_card_key
            owned_grade = grade_string(r["grading_company"], r["grade"])
            for grade in _grades_to_track(owned_grade):
                ck = make_card_key(
                    set_code=r["set_code"],
                    set_name=r["set_name"],
                    card_number=r["card_number"],
                    grade=grade,
                )
                if not ck or ck in seen:
                    continue
                seen.add(ck)
                out.append({
                    "card_key": ck,
                    "card_name": r["card_name"] or "",
                    "set_name": r["set_name"],
                    "set_code": r["set_code"],
                    "card_number": r["card_number"],
                    "grade": grade,
                })
    return out
