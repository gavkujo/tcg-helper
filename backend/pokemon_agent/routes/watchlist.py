"""Watchlist routes.

Phase 4.0 watchlist = (auto) every owned card_key + their PSA10 hypothetical.
Manual pin/unpin via this endpoint persists into the `watchlist` table.

The Watchlist UI lists each card_key with a small summary (last sold, floor,
signal) so the user can see everything at a glance.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..db import db_session
from ..pricing import cache
from ..pricing.candles import aggregate_ohlc
from ..pricing.signals import attach_emas, signal_for

router = APIRouter()


class WatchlistAdd(BaseModel):
    card_key: str
    reason: Optional[str] = None
    pinned: bool = True


@router.get("/watchlist")
def list_watchlist() -> list[dict]:
    """Every card_key we're tracking, with a summary tile per row.

    Auto-derived owned cards plus manually pinned entries.
    """
    idents = cache.watchlist_idents()
    by_key = {i["card_key"]: i for i in idents}

    # Manual pins that aren't already auto-derived
    with db_session() as conn:
        for r in conn.execute("SELECT card_key, reason, pinned FROM watchlist"):
            ck = r["card_key"]
            if ck not in by_key:
                by_key[ck] = {
                    "card_key": ck,
                    "card_name": ck,
                    "set_name": None,
                    "set_code": None,
                    "card_number": ck.split(":")[1] if ":" in ck else "",
                    "grade": ck.split(":")[2] if ck.count(":") >= 2 else "RAW",
                }

    out: list[dict] = []
    for ck, ident in by_key.items():
        solds = cache.load_solds(ck)
        actives = cache.load_actives_snapshot(ck, hours=72)
        candles_s = attach_emas(aggregate_ohlc(solds, bucket_days=1))
        closes = [c["close"] for c in candles_s]
        sig = signal_for(closes)
        last_sold = solds[-1] if solds else None
        floor = min((int(r["price_cents"]) for r in actives), default=None)

        sparkline = [c["close"] for c in candles_s[-30:]]

        out.append({
            **ident,
            "solds_count": len(solds),
            "actives_count": len(actives),
            "last_sold_cents": int(last_sold["price_cents"]) if last_sold else None,
            "last_sold_at": last_sold["sold_at"] if last_sold else None,
            "floor_ask_cents": floor,
            "signal": sig.get("signal"),
            "delta_7d_pct": sig.get("delta_7d_pct"),
            "spread_7_50_pct": sig.get("spread_7_50_pct"),
            "ema7": sig.get("ema7"),
            "ema21": sig.get("ema21"),
            "ema50": sig.get("ema50"),
            "sparkline": sparkline,
        })

    # Stable order: signal direction (sells first to flag, buys second), then card name.
    sig_order = {
        "strong_sell": 0, "sell": 1, "strong_buy": 2, "buy": 3,
        "neutral": 4, "no_data": 5,
    }
    out.sort(key=lambda x: (sig_order.get(x.get("signal") or "no_data", 9), x["card_name"]))
    return out


@router.post("/watchlist")
def add_to_watchlist(body: WatchlistAdd) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO watchlist (card_key, added_at, reason, pinned) "
            "VALUES (?, ?, ?, ?)",
            (body.card_key, now, body.reason, 1 if body.pinned else 0),
        )
    return {"ok": True, "card_key": body.card_key}


@router.delete("/watchlist/{card_key:path}")
def remove_from_watchlist(card_key: str) -> dict:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM watchlist WHERE card_key = ?", (card_key,))
        if cur.rowcount == 0:
            raise HTTPException(404, "not in watchlist")
    return {"ok": True}
