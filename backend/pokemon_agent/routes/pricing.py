"""Pricing endpoints — powered by PackMagik scraper.

Main flows:
  * /pricing/search?q=...         — search cards, returns list with summary data
  * /pricing/card/{uid}           — full detail + history for one card
  * /pricing/card/{uid}/prices    — just current prices (all grades)
  * /pricing/card/{uid}/history   — just price history array
  * /pricing/card/{uid}/refresh   — re-fetch from PackMagik right now
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..pricing.packmagik import (
    PackMagikCard,
    fetch_card_detail,
    fetch_current_prices,
    search_cards,
)

router = APIRouter(prefix="/pricing")
log = logging.getLogger("pokemon_agent.routes.pricing")

# ---- In-memory cache so we don't re-fetch on every UI interaction ----
_card_cache: dict[str, PackMagikCard] = {}


def _serialize_card(card: PackMagikCard) -> dict:
    """Full card serialization for the frontend."""
    return {
        "unique_id": card.unique_id,
        "name": card.name,
        "card_number": card.card_number,
        "set_name": card.set_name,
        "set_series": card.set_series,
        "tcg": card.tcg,
        "language": card.language,
        "rarity": card.rarity,
        "image_small": card.image_small,
        "image_large": card.image_large,
        "release_date": card.release_date,
        "nickname": card.nickname,
        # prices
        "market": card.market,
        "market_high": card.market_high,
        "market_low": card.market_low,
        "market_confidence": card.market_confidence,
        "market_count": card.market_count,
        "psa10": card.psa10,
        "psa10_confidence": card.psa10_confidence,
        "psa10_count": card.psa10_count,
        "graded9": card.graded9,
        "graded8": card.graded8,
        "bgs10": card.bgs10,
        "cgc10": card.cgc10,
        "price_lp": card.price_lp,
        "price_mp": card.price_mp,
        "price_hp": card.price_hp,
        "price_dmg": card.price_dmg,
        # deltas
        "change_7d_dollars": card.change_7d_dollars,
        "change_7d_percent": card.change_7d_percent,
        "change_30d_dollars": card.change_30d_dollars,
        "change_30d_percent": card.change_30d_percent,
        "change_90d_dollars": card.change_90d_dollars,
        "change_90d_percent": card.change_90d_percent,
        # signals
        "buy_label_raw": card.buy_label_raw,
        "buy_label_psa10": card.buy_label_psa10,
        "buy_indicator_raw": card.buy_indicator_raw,
        "buy_indicator_psa10": card.buy_indicator_psa10,
        "movement_index_raw": card.movement_index_raw,
        "movement_index_psa10": card.movement_index_psa10,
        "volatility_score": card.volatility_score,
        "breakout_score": card.breakout_score,
        "liquidity_psa10": card.liquidity_psa10,
        # gradeability
        "gradeable": card.gradeable,
        "gradeable_index": card.gradeable_index,
        "gradeable_label": card.gradeable_label,
        "gradeable_pros": card.gradeable_pros,
        "gradeable_cons": card.gradeable_cons,
        # population
        "pop10": card.pop10,
        "pop9": card.pop9,
        "pop8": card.pop8,
        "graded_pop": card.graded_pop,
        # odds
        "pack_odds": card.pack_odds,
        "cost_to_pull": card.cost_to_pull,
        # listings
        "ebay_listing_count": card.ebay_listing_count,
        "listings_removed": card.listings_removed,
        "listings_new": card.listings_new,
        # breakdown
        "buy_signal_breakdown": card.buy_signal_breakdown,
        # history
        "price_history": card.price_history,
    }


@router.get("/search")
def search(q: str, limit: int = 20) -> dict:
    """Search cards. Returns summary-level data (no history)."""
    results = search_cards(q, limit=limit)
    return {"query": q, "count": len(results), "cards": results}


@router.get("/card/{uid}")
def card_detail(uid: str, refresh: bool = False) -> dict:
    """Full card detail including price history."""
    if not refresh and uid in _card_cache:
        return _serialize_card(_card_cache[uid])

    card = fetch_card_detail(uid)
    if card is None:
        raise HTTPException(404, f"Could not fetch card {uid}")
    _card_cache[uid] = card
    return _serialize_card(card)


@router.get("/card/{uid}/prices")
def card_prices(uid: str) -> dict:
    """Just current prices (lightweight, no history)."""
    prices = fetch_current_prices(uid)
    if prices is None:
        raise HTTPException(404, f"Could not fetch prices for {uid}")
    return {"unique_id": uid, "prices": prices}


@router.get("/card/{uid}/history")
def card_history(uid: str) -> dict:
    """Just the price history array."""
    if uid in _card_cache and _card_cache[uid].price_history:
        return {"unique_id": uid, "history": _card_cache[uid].price_history}
    card = fetch_card_detail(uid)
    if card is None or not card.price_history:
        raise HTTPException(404, f"No history for {uid}")
    _card_cache[uid] = card
    return {"unique_id": uid, "history": card.price_history}


@router.post("/card/{uid}/refresh")
def card_refresh(uid: str) -> dict:
    """Force re-fetch from PackMagik."""
    card = fetch_card_detail(uid)
    if card is None:
        raise HTTPException(502, f"PackMagik fetch failed for {uid}")
    _card_cache[uid] = card
    return {"ok": True, "unique_id": uid, "name": card.name}



# ---- UID cache + manual link ----

class ManualLinkBody(BaseModel):
    card_name: str
    set_name: Optional[str] = None
    card_number: Optional[str] = None
    packmagik_uid: Optional[str] = None
    packmagik_url: Optional[str] = None  # e.g. https://www.packmagik.com/cards/174306...


@router.post("/pricing/link")
def link_card(body: ManualLinkBody) -> dict:
    """Manually link a card to a PackMagik UID. You can provide either the
    uid directly or a packmagik URL (we extract the uid from it)."""
    import re
    uid = body.packmagik_uid
    if not uid and body.packmagik_url:
        m = re.search(r"/cards/([a-zA-Z0-9]+x[a-zA-Z0-9]+)", body.packmagik_url)
        if m:
            uid = m.group(1)
    if not uid:
        raise HTTPException(400, "Provide packmagik_uid or a valid packmagik_url")

    now = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO packmagik_cache
              (card_name, set_name, card_number, packmagik_uid, cached_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (body.card_name, body.set_name, body.card_number, uid, now),
        )
    return {"ok": True, "card_name": body.card_name, "packmagik_uid": uid}


@router.get("/pricing/resolve")
def resolve_uid(card_name: str, set_name: Optional[str] = None, card_number: Optional[str] = None) -> dict:
    """Look up the cached PackMagik UID for a card. If not cached, try search
    with validation. Returns uid or null."""
    # 1. Check cache
    with db_session() as conn:
        row = conn.execute(
            "SELECT packmagik_uid FROM packmagik_cache WHERE card_name = ? AND set_name = ? AND card_number = ?",
            (card_name, set_name, card_number),
        ).fetchone()
        if row:
            return {"uid": row["packmagik_uid"], "source": "cache"}

    # 2. Try search with validation
    q = f"{card_name} {set_name or ''} {card_number or ''}".strip()
    results = search_cards(q, limit=20)

    # Exact match: name + number (handling /xxx suffix)
    num_base = (card_number or "").split("/")[0]
    match = None
    for c in results:
        name_ok = c.get("name", "").lower() == card_name.lower()
        num_ok = c.get("card_number") == card_number or c.get("card_number") == num_base
        set_ok = not set_name or (c.get("set_name", "").lower() == set_name.lower())
        if name_ok and num_ok and set_ok:
            match = c
            break

    # Fallback: name + set match (ignoring number — covers PackMagik numbering differences)
    if not match:
        for c in results:
            name_ok = c.get("name", "").lower() == card_name.lower()
            set_ok = set_name and c.get("set_name", "").lower() == set_name.lower()
            if name_ok and set_ok:
                match = c
                break

    if match:
        uid = match.get("unique_id")
        # Cache it
        now = datetime.now(timezone.utc).isoformat()
        with db_session() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO packmagik_cache (card_name, set_name, card_number, packmagik_uid, cached_at) VALUES (?, ?, ?, ?, ?)",
                (card_name, set_name, card_number, uid, now),
            )
        return {"uid": uid, "source": "search", "matched_number": match.get("card_number")}

    # No match — return candidates so the UI can show them for manual pick
    candidates = [
        {"name": c.get("name"), "card_number": c.get("card_number"), "set_name": c.get("set_name"), "uid": c.get("unique_id")}
        for c in results[:10]
        if c.get("name", "").lower() == card_name.lower()
    ]
    return {"uid": None, "source": "not_found", "candidates": candidates}
