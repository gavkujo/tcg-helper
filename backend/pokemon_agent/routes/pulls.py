"""Pulls — opening a sealed product produces N raw cards.

This is the most complex transaction in the ledger because one user action
mutates four things:

  1. The sealed inventory_item transitions sealed -> opened.
  2. For each pulled card we create a raw_card inventory_item (state='raw').
  3. We create a pull row linking the sealed source to each new raw card.
  4. We back-fill source_pull_id on each new raw card.

Everything happens in a single transaction so the ledger never sees a
partial open.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import wiki
from ..db import db_session

router = APIRouter()


class PullInput(BaseModel):
    card_name: str = Field(min_length=1)
    set_name: Optional[str] = None
    set_code: Optional[str] = None
    card_number: Optional[str] = None
    rarity: Optional[str] = None
    estimated_value_cents_at_pull: Optional[int] = Field(default=None, ge=0)
    notes: Optional[str] = None


class OpenSealedRequest(BaseModel):
    sealed_inventory_id: int
    occurred_at: Optional[str] = None
    pulls: list[PullInput] = Field(min_length=1)


class PullRow(BaseModel):
    id: int
    occurred_at: str
    source_inventory_id: Optional[int]
    card_inventory_id: Optional[int]
    estimated_value_cents_at_pull: Optional[int]
    notes: Optional[str]
    # joined view
    card_name: Optional[str] = None
    set_name: Optional[str] = None
    card_number: Optional[str] = None
    rarity: Optional[str] = None
    state: Optional[str] = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/opens", response_model=dict)
def open_sealed(req: OpenSealedRequest) -> dict:
    """Open a sealed inventory item and record what came out."""
    occurred_at = req.occurred_at or _now_iso()

    with db_session() as conn:
        sealed = conn.execute(
            "SELECT * FROM inventory_items WHERE id = ?",
            (req.sealed_inventory_id,),
        ).fetchone()
        if sealed is None:
            raise HTTPException(404, "sealed item not found")
        if sealed["kind"] != "sealed":
            raise HTTPException(
                400, f"item #{req.sealed_inventory_id} is not sealed"
            )
        if sealed["state"] != "sealed":
            raise HTTPException(
                400,
                f"item #{req.sealed_inventory_id} is in state "
                f"{sealed['state']!r}, can't be opened again",
            )

        conn.execute(
            "UPDATE inventory_items SET state='opened' WHERE id = ?",
            (req.sealed_inventory_id,),
        )

        pull_ids: list[int] = []
        card_ids: list[int] = []
        wiki_pages: list[str] = []
        seen_sets: set[tuple[Optional[str], Optional[str]]] = set()

        for pull in req.pulls:
            # 1. raw_card inventory_item
            cur = conn.execute(
                """
                INSERT INTO inventory_items
                  (kind, set_code, set_name, card_name, card_number, rarity,
                   state, source_purchase_id, acquired_at)
                VALUES ('raw_card', ?, ?, ?, ?, ?, 'raw', ?, ?)
                """,
                (
                    pull.set_code, pull.set_name, pull.card_name,
                    pull.card_number, pull.rarity,
                    sealed["source_purchase_id"], occurred_at,
                ),
            )
            card_id = int(cur.lastrowid)
            card_ids.append(card_id)

            # 2. pull row
            cur = conn.execute(
                """
                INSERT INTO pulls
                  (occurred_at, source_inventory_id, card_inventory_id,
                   estimated_value_cents_at_pull, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    occurred_at, req.sealed_inventory_id, card_id,
                    pull.estimated_value_cents_at_pull, pull.notes,
                ),
            )
            pull_id = int(cur.lastrowid)
            pull_ids.append(pull_id)

            # 3. back-link card -> pull
            conn.execute(
                "UPDATE inventory_items SET source_pull_id = ? WHERE id = ?",
                (pull_id, card_id),
            )

            # 4. wiki: card page + (once per set) set page
            card_path = wiki.card_page(pull.card_name, pull.set_name, pull.card_number)
            if card_path:
                wiki_pages.append(card_path)
                wiki.link_ledger_to_pages(
                    conn, entity_type="inventory_item",
                    entity_id=card_id, pages=[card_path],
                )
            set_key = (pull.set_name, pull.set_code)
            if set_key not in seen_sets and pull.set_name:
                set_path = wiki.set_page(pull.set_name, pull.set_code)
                wiki_pages.append(set_path)
                seen_sets.add(set_key)

    # Wiki log line summarising the open
    label = sealed["product_name"] or f"sealed #{req.sealed_inventory_id}"
    total_est = sum(
        (p.estimated_value_cents_at_pull or 0) for p in req.pulls
    )
    est_str = f" · est value ${total_est/100:.2f}" if total_est else ""
    wiki.append_log(
        f"opened · {label} · {len(req.pulls)} card(s){est_str}"
    )

    return {
        "ok": True,
        "sealed_inventory_id": req.sealed_inventory_id,
        "pull_ids": pull_ids,
        "card_inventory_ids": card_ids,
        "wiki_pages": wiki_pages,
    }


@router.get("/pulls", response_model=list[PullRow])
def list_pulls(limit: int = 500, source_id: Optional[int] = None) -> list[dict]:
    sql = """
        SELECT p.*, ic.card_name, ic.set_name, ic.card_number, ic.rarity, ic.state
        FROM pulls p
        LEFT JOIN inventory_items ic ON ic.id = p.card_inventory_id
    """
    args: list = []
    if source_id is not None:
        sql += " WHERE p.source_inventory_id = ?"
        args.append(source_id)
    sql += " ORDER BY p.occurred_at DESC, p.id DESC LIMIT ?"
    args.append(limit)
    with db_session() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


@router.get("/pulls/summary")
def pulls_summary() -> dict:
    """Quick aggregate: pull count, total estimated value."""
    with db_session() as conn:
        n = conn.execute("SELECT COUNT(*) AS n FROM pulls").fetchone()["n"]
        est = conn.execute(
            "SELECT COALESCE(SUM(estimated_value_cents_at_pull), 0) AS s FROM pulls"
        ).fetchone()["s"]
    return {"count": int(n), "total_estimated_cents": int(est)}
