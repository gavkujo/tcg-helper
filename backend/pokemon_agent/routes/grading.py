"""Grading routes — submit cards for grading + log return grades.

Flow:
  1. POST /grading/submit  — create a grading_sub, transition selected cards
     raw -> submitted, log the fee as a purchase.
  2. POST /grading/return  — cards come back; for each card enter the grade,
     transition submitted -> graded, update inventory with company/grade/cert.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import wiki
from ..db import db_session

router = APIRouter()


class GradingSubmitRequest(BaseModel):
    company: str = Field(min_length=1)  # PSA, BGS, CGC, TAG, ACE, SGC, DSG...
    inventory_item_ids: list[int] = Field(min_length=1)
    fee_cents: int = Field(ge=0)
    shipping_cents: int = Field(ge=0, default=0)
    submitted_at: Optional[str] = None
    notes: Optional[str] = None


class GradeEntry(BaseModel):
    inventory_item_id: int
    grade: float = Field(ge=1, le=10)
    cert_number: Optional[str] = None


class GradingReturnRequest(BaseModel):
    sub_id: int
    returned_at: Optional[str] = None
    grades: list[GradeEntry] = Field(min_length=1)
    notes: Optional[str] = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/grading/submit")
def submit_for_grading(req: GradingSubmitRequest) -> dict:
    """Submit a batch of raw cards for grading."""
    submitted_at = req.submitted_at or _now_iso()

    with db_session() as conn:
        # Validate all items exist and are in 'raw' state
        for item_id in req.inventory_item_ids:
            row = conn.execute(
                "SELECT id, state, card_name FROM inventory_items WHERE id = ?",
                (item_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(404, f"inventory item {item_id} not found")
            if row["state"] != "raw":
                raise HTTPException(
                    400,
                    f"item {item_id} is in state '{row['state']}', must be 'raw' to submit",
                )

        # Create grading_sub
        cur = conn.execute(
            """
            INSERT INTO grading_subs (company, submitted_at, fee_cents, shipping_cents, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (req.company, submitted_at, req.fee_cents, req.shipping_cents, req.notes),
        )
        sub_id = int(cur.lastrowid)

        # Link items + transition state
        for item_id in req.inventory_item_ids:
            conn.execute(
                "INSERT INTO grading_sub_items (sub_id, inventory_item_id) VALUES (?, ?)",
                (sub_id, item_id),
            )
            conn.execute(
                "UPDATE inventory_items SET state = 'submitted', grading_company = ? WHERE id = ?",
                (req.company, item_id),
            )

        # Log fee as a purchase so it shows in spend
        total_fee = req.fee_cents + req.shipping_cents
        if total_fee > 0:
            conn.execute(
                """
                INSERT INTO purchases
                  (occurred_at, vendor, product_name, product_kind,
                   quantity, unit_cost_cents, total_cost_cents, currency, notes)
                VALUES (?, ?, ?, 'grading_fee', ?, ?, ?, 'USD', ?)
                """,
                (
                    submitted_at,
                    req.company,
                    f"{req.company} grading · {len(req.inventory_item_ids)} card(s)",
                    1,
                    total_fee,
                    total_fee,
                    f"Sub #{sub_id}" + (f" · {req.notes}" if req.notes else ""),
                ),
            )

    wiki.append_log(
        f"grading submit #{sub_id} · {req.company} · "
        f"{len(req.inventory_item_ids)} card(s) · fee ${total_fee/100:.2f}"
    )
    return {
        "ok": True,
        "sub_id": sub_id,
        "cards_submitted": len(req.inventory_item_ids),
    }


@router.post("/grading/return")
def return_from_grading(req: GradingReturnRequest) -> dict:
    """Log grades for a returned grading submission."""
    returned_at = req.returned_at or _now_iso()

    with db_session() as conn:
        # Validate sub exists
        sub = conn.execute(
            "SELECT * FROM grading_subs WHERE id = ?", (req.sub_id,)
        ).fetchone()
        if sub is None:
            raise HTTPException(404, f"grading sub {req.sub_id} not found")

        # Update return date
        conn.execute(
            "UPDATE grading_subs SET returned_at = ?, notes = COALESCE(?, notes) WHERE id = ?",
            (returned_at, req.notes, req.sub_id),
        )

        results = []
        for entry in req.grades:
            row = conn.execute(
                "SELECT id, state, card_name, grading_company FROM inventory_items WHERE id = ?",
                (entry.inventory_item_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(404, f"item {entry.inventory_item_id} not found")
            if row["state"] != "submitted":
                raise HTTPException(
                    400,
                    f"item {entry.inventory_item_id} is '{row['state']}', expected 'submitted'",
                )

            conn.execute(
                """
                UPDATE inventory_items
                SET state = 'graded',
                    kind = 'graded_card',
                    grade = ?,
                    cert_number = ?
                WHERE id = ?
                """,
                (entry.grade, entry.cert_number, entry.inventory_item_id),
            )
            results.append({
                "id": entry.inventory_item_id,
                "card_name": row["card_name"],
                "grade": entry.grade,
                "company": row["grading_company"],
            })

    wiki.append_log(
        f"grading return sub #{req.sub_id} · "
        f"{len(req.grades)} card(s) graded · "
        + " · ".join(f"{r['card_name']} {r['company']}{r['grade']:g}" for r in results)
    )
    return {"ok": True, "sub_id": req.sub_id, "graded": results}


@router.get("/grading/subs")
def list_subs(status: Optional[str] = None) -> list[dict]:
    """List grading submissions. status = 'pending' | 'returned' | None (all)."""
    sql = "SELECT * FROM grading_subs"
    args: list = []
    if status == "pending":
        sql += " WHERE returned_at IS NULL"
    elif status == "returned":
        sql += " WHERE returned_at IS NOT NULL"
    sql += " ORDER BY submitted_at DESC"
    with db_session() as conn:
        rows = conn.execute(sql, args).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            items = conn.execute(
                """
                SELECT ii.id, ii.card_name, ii.set_name, ii.card_number,
                       ii.state, ii.grade, ii.cert_number
                FROM grading_sub_items gsi
                JOIN inventory_items ii ON ii.id = gsi.inventory_item_id
                WHERE gsi.sub_id = ?
                """,
                (d["id"],),
            ).fetchall()
            d["items"] = [dict(i) for i in items]
            out.append(d)
    return out
