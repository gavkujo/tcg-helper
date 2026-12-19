"""Sales — record a sale and transition the inventory item to 'sold'.

Net = gross - fees - shipping. The dashboard's lifetime P&L will pair sales
against their item's cost basis (purchase + grading + shipping in) in
Phase 3.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import wiki
from ..db import db_session
from .inventory import _describe

router = APIRouter()


class SaleCreate(BaseModel):
    inventory_item_id: int
    occurred_at: Optional[str] = None
    venue: Optional[str] = None
    gross_cents: int = Field(ge=0)
    fees_cents: int = Field(ge=0, default=0)
    shipping_cents: int = Field(ge=0, default=0)
    currency: str = "USD"
    notes: Optional[str] = None


class SaleRow(BaseModel):
    id: int
    occurred_at: str
    inventory_item_id: int
    venue: Optional[str]
    gross_cents: int
    fees_cents: int
    shipping_cents: int
    net_cents: int
    currency: str
    notes: Optional[str]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/sales", response_model=dict)
def create_sale(s: SaleCreate) -> dict:
    occurred_at = s.occurred_at or _now_iso()
    net = s.gross_cents - s.fees_cents - s.shipping_cents

    with db_session() as conn:
        item = conn.execute(
            "SELECT * FROM inventory_items WHERE id = ?",
            (s.inventory_item_id,),
        ).fetchone()
        if item is None:
            raise HTTPException(404, "inventory item not found")
        if item["state"] == "sold":
            raise HTTPException(400, "item is already sold")
        if item["kind"] == "sealed" and item["state"] not in ("sealed",):
            # Selling an already-opened sealed product doesn't make sense.
            raise HTTPException(
                400,
                f"can't sell a sealed item in state {item['state']!r}",
            )

        cur = conn.execute(
            """
            INSERT INTO sales
              (occurred_at, inventory_item_id, venue, gross_cents,
               fees_cents, shipping_cents, net_cents, currency, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                occurred_at, s.inventory_item_id, s.venue, s.gross_cents,
                s.fees_cents, s.shipping_cents, net, s.currency, s.notes,
            ),
        )
        sale_id = int(cur.lastrowid)
        conn.execute(
            "UPDATE inventory_items SET state = 'sold' WHERE id = ?",
            (s.inventory_item_id,),
        )

    label = _describe(item)
    wiki.append_log(
        f"sale #{sale_id} · {label} · "
        f"{s.currency} {net/100:.2f} net "
        f"(gross {s.gross_cents/100:.2f} - fees {s.fees_cents/100:.2f}"
        f" - ship {s.shipping_cents/100:.2f})"
    )
    return {"id": sale_id, "net_cents": net, "occurred_at": occurred_at}


@router.get("/sales", response_model=list[SaleRow])
def list_sales(limit: int = 500) -> list[dict]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM sales ORDER BY occurred_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/sales/summary")
def sales_summary() -> dict:
    with db_session() as conn:
        n = conn.execute("SELECT COUNT(*) AS n FROM sales").fetchone()["n"]
        net = conn.execute(
            "SELECT COALESCE(SUM(net_cents), 0) AS s FROM sales"
        ).fetchone()["s"]
        ym = datetime.now(timezone.utc).strftime("%Y-%m")
        month = conn.execute(
            "SELECT COALESCE(SUM(net_cents), 0) AS s FROM sales "
            "WHERE occurred_at LIKE ?",
            (f"{ym}-%",),
        ).fetchone()["s"]
    return {
        "count": int(n),
        "total_net_cents": int(net),
        "month_to_date_net_cents": int(month),
    }
