"""Inventory items — list, detail, state transitions.

Lifecycle (validated by `_allowed_transitions`):

  sealed   ──open──▶ opened
  raw      ──submit─▶ submitted ──return─▶ graded
  raw      ──list───▶ listed
  raw      ──sell───▶ sold
  graded   ──list───▶ listed
  graded   ──sell───▶ sold
  listed   ──sell───▶ sold

Opening is handled by the pulls route (it creates pull rows + raw inventory
in one transaction). Selling is handled by the sales route (records the
cash receipt alongside the transition).
"""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import wiki
from ..db import db_session

router = APIRouter()

State = Literal[
    "sealed", "opened", "raw", "submitted", "graded", "listed", "sold"
]
Kind = Literal["sealed", "raw_card", "graded_card"]

# Permissive transition table — used for manual edits via PATCH /state.
# More specific transitions (open, submit-for-grading, sell) flow through
# their own dedicated endpoints which know the surrounding side-effects.
_ALLOWED: dict[str, set[str]] = {
    "sealed":    {"opened"},
    "opened":    set(),                     # terminal for the sealed item
    "raw":       {"submitted", "listed", "sold"},
    "submitted": {"graded", "raw"},          # raw = grading rejection / pulled back
    "graded":    {"listed", "sold", "submitted"},  # 'submitted' = regrade
    "listed":    {"sold", "raw", "graded"},  # de-list back to prior bucket
    "sold":      set(),                     # terminal
}


class InventoryItemRow(BaseModel):
    id: int
    kind: Kind
    product_name: Optional[str]
    set_code: Optional[str]
    set_name: Optional[str]
    card_name: Optional[str]
    card_number: Optional[str]
    rarity: Optional[str]
    state: State
    grading_company: Optional[str]
    grade: Optional[float]
    cert_number: Optional[str]
    source_purchase_id: Optional[int]
    source_pull_id: Optional[int]
    acquired_at: Optional[str]
    notes: Optional[str]


class InventoryUpdateState(BaseModel):
    new_state: State
    note: Optional[str] = None


class InventoryUpdate(BaseModel):
    """Patchable fields. Anything left None is unchanged."""
    card_name: Optional[str] = None
    set_name: Optional[str] = None
    set_code: Optional[str] = None
    card_number: Optional[str] = None
    rarity: Optional[str] = None
    grading_company: Optional[str] = None
    grade: Optional[float] = Field(default=None, ge=1, le=10)
    cert_number: Optional[str] = None
    notes: Optional[str] = None


@router.get("/inventory", response_model=list[InventoryItemRow])
def list_inventory(
    state: Optional[State] = None,
    kind: Optional[Kind] = None,
    limit: int = 500,
) -> list[dict]:
    where: list[str] = []
    args: list = []
    if state:
        where.append("state = ?")
        args.append(state)
    if kind:
        where.append("kind = ?")
        args.append(kind)
    sql = "SELECT * FROM inventory_items"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with db_session() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


@router.get("/inventory/{item_id}", response_model=InventoryItemRow)
def get_item(item_id: int) -> dict:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM inventory_items WHERE id = ?", (item_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "inventory item not found")
    return dict(row)


@router.patch("/inventory/{item_id}", response_model=InventoryItemRow)
def update_item(item_id: int, patch: InventoryUpdate) -> dict:
    fields = patch.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(400, "no fields supplied")
    set_clauses = ", ".join(f"{k} = ?" for k in fields)
    args = list(fields.values()) + [item_id]
    with db_session() as conn:
        cur = conn.execute(
            f"UPDATE inventory_items SET {set_clauses} WHERE id = ?",
            args,
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "inventory item not found")
        row = conn.execute(
            "SELECT * FROM inventory_items WHERE id = ?", (item_id,),
        ).fetchone()
    return dict(row)


@router.patch("/inventory/{item_id}/state", response_model=InventoryItemRow)
def transition_state(item_id: int, body: InventoryUpdateState) -> dict:
    new_state = body.new_state
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM inventory_items WHERE id = ?", (item_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "inventory item not found")
        current = row["state"]
        if new_state == current:
            return dict(row)
        if new_state not in _ALLOWED.get(current, set()):
            raise HTTPException(
                400,
                f"transition {current!r} -> {new_state!r} is not allowed; "
                f"open / sell / grade flows have their own endpoints",
            )
        conn.execute(
            "UPDATE inventory_items SET state = ? WHERE id = ?",
            (new_state, item_id),
        )
        row = conn.execute(
            "SELECT * FROM inventory_items WHERE id = ?", (item_id,),
        ).fetchone()

    label = _describe(row)
    note = f" — {body.note}" if body.note else ""
    wiki.append_log(
        f"inventory #{item_id} state · {current} → {new_state} · {label}{note}"
    )
    return dict(row)


@router.delete("/inventory/{item_id}")
def delete_item(item_id: int) -> dict:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM inventory_items WHERE id = ?", (item_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "inventory item not found")
        conn.execute("DELETE FROM inventory_items WHERE id = ?", (item_id,))
    wiki.append_log(f"inventory #{item_id} deleted · {_describe(row)}")
    return {"ok": True}


def _describe(row) -> str:
    """Short human label for log lines."""
    if row["kind"] == "sealed":
        name = row["product_name"] or "(sealed)"
        return name
    parts = []
    if row["card_name"]:
        parts.append(row["card_name"])
    if row["set_name"]:
        parts.append(row["set_name"])
    if row["card_number"]:
        parts.append(f"#{row['card_number']}")
    if row["grade"]:
        parts.append(f"{row['grading_company'] or ''}{row['grade']:g}".strip())
    return " · ".join(parts) if parts else "(card)"
