"""PackMagik scraper.

No API key needed. Two data paths:

1. POST /api/cards/filter — search + current prices + signals (lightweight)
2. GET /cards/{uid} with RSC:1 header — full card detail + daily price history

Both use curl-cffi for Chrome TLS fingerprinting to avoid bot detection.
Polite usage: small delays, low frequency (nightly + on-demand).
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from curl_cffi import requests as cffi_requests

log = logging.getLogger("pokemon_agent.pricing.packmagik")

BASE = "https://www.packmagik.com"

# ---- Data classes ----

@dataclass
class PackMagikCard:
    """Full card data from PackMagik."""
    unique_id: str
    name: str
    card_number: str
    set_name: str
    set_series: Optional[str]
    tcg: str
    language: str
    rarity: Optional[str]
    image_small: Optional[str]
    image_large: Optional[str]
    release_date: Optional[str]
    nickname: Optional[str]

    # Current prices (USD)
    market: Optional[float]
    market_high: Optional[float]
    market_low: Optional[float]
    market_confidence: Optional[str]
    market_count: Optional[int]
    psa10: Optional[float]
    psa10_confidence: Optional[str]
    psa10_count: Optional[int]
    graded9: Optional[float]
    graded8: Optional[float]
    bgs10: Optional[float]
    cgc10: Optional[float]

    # Condition prices
    price_lp: Optional[float]
    price_mp: Optional[float]
    price_hp: Optional[float]
    price_dmg: Optional[float]

    # Deltas
    change_7d_dollars: Optional[float]
    change_7d_percent: Optional[float]
    change_30d_dollars: Optional[float]
    change_30d_percent: Optional[float]
    change_90d_dollars: Optional[float]
    change_90d_percent: Optional[float]

    # Signals
    buy_label_raw: Optional[str]
    buy_label_psa10: Optional[str]
    buy_indicator_raw: Optional[float]
    buy_indicator_psa10: Optional[float]
    movement_index_raw: Optional[float]
    movement_index_psa10: Optional[float]
    volatility_score: Optional[float]
    breakout_score: Optional[float]
    liquidity_psa10: Optional[int]

    # Gradeability
    gradeable: Optional[str]
    gradeable_index: Optional[float]
    gradeable_label: Optional[str]
    gradeable_pros: Optional[str]
    gradeable_cons: Optional[str]

    # Population
    pop10: Optional[int]
    pop9: Optional[int]
    pop8: Optional[int]
    graded_pop: Optional[int]

    # Pack odds / cost
    pack_odds: Optional[float]
    cost_to_pull: Optional[float]

    # Listings
    ebay_listing_count: Optional[int]
    listings_removed: Optional[int]
    listings_new: Optional[int]

    # Buy signal breakdown (nested dict, stored as-is)
    buy_signal_breakdown: Optional[dict]

    # Price history (populated only from RSC fetch)
    price_history: Optional[list[dict]]  # [{date, market, psa10, psa9, bgs10, cgc10, listings_removed}, ...]


def _session() -> cffi_requests.Session:
    return cffi_requests.Session(impersonate="chrome")


# ---- Search / Filter ----

def search_cards(query: str, *, limit: int = 20) -> list[dict]:
    """Search cards via POST /api/cards/filter. Returns raw dicts."""
    s = _session()
    s.get(BASE, timeout=10)  # warm cookies
    time.sleep(0.5)
    r = s.post(
        f"{BASE}/api/cards/filter",
        json={"search": query, "limit": limit},
        timeout=15,
    )
    if r.status_code != 200:
        log.warning("cards/filter returned %d", r.status_code)
        return []
    data = r.json()
    return data.get("cards") or data.get("data") or (data if isinstance(data, list) else [])


# ---- Full card detail (prices + history) ----

def fetch_card_detail(unique_id: str) -> Optional[PackMagikCard]:
    """Fetch full card detail + price history via RSC payload.

    This is the primary data source for the pricing engine.
    """
    s = _session()
    s.get(BASE, timeout=10)
    time.sleep(1)

    url = f"{BASE}/cards/{unique_id}"
    r = s.get(url, headers={"RSC": "1", "Next-Url": f"/cards/{unique_id}"}, timeout=20)

    if r.status_code != 200:
        log.warning("card RSC fetch returned %d for %s", r.status_code, unique_id)
        return None

    text = r.text

    # Extract the card data object
    card_data = _extract_card_object(text)
    if card_data is None:
        log.warning("could not parse card object from RSC for %s", unique_id)
        return None

    # Extract price history
    history = _extract_price_history(text)

    return _build_card(card_data, history)


def fetch_current_prices(unique_id: str) -> Optional[dict]:
    """Lightweight fetch of just current prices via /api/cards/{uid}/prices."""
    s = _session()
    s.get(BASE, timeout=10)
    time.sleep(0.5)
    r = s.get(f"{BASE}/api/cards/{unique_id}/prices", timeout=10)
    if r.status_code != 200:
        return None
    return r.json().get("prices")


# ---- Internal parsing ----

def _extract_card_object(rsc_text: str) -> Optional[dict]:
    """Find the main card JSON object in the RSC payload."""
    # Look for unique_id field which marks the card object
    idx = rsc_text.find('"psa10_confidence"')
    if idx == -1:
        idx = rsc_text.find('"market_confidence"')
    if idx == -1:
        return None

    # Walk backward to find the opening {
    start = rsc_text.rfind("{", 0, idx)
    if start == -1:
        return None

    # Walk forward to find matching }
    depth = 0
    for i in range(start, min(start + 50000, len(rsc_text))):
        if rsc_text[i] == "{":
            depth += 1
        elif rsc_text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(rsc_text[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None


def _extract_price_history(rsc_text: str) -> Optional[list[dict]]:
    """Find the priceHistory array in the RSC payload."""
    idx = rsc_text.find('"priceHistory"')
    if idx == -1:
        return None
    start = rsc_text.find("[", idx)
    if start == -1:
        return None
    depth = 0
    for i in range(start, min(start + 500000, len(rsc_text))):
        if rsc_text[i] == "[":
            depth += 1
        elif rsc_text[i] == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(rsc_text[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None


def _build_card(data: dict, history: Optional[list[dict]]) -> PackMagikCard:
    """Map raw dict to PackMagikCard dataclass."""
    return PackMagikCard(
        unique_id=data.get("unique_id", ""),
        name=data.get("name", ""),
        card_number=data.get("card_number", ""),
        set_name=data.get("set_name", ""),
        set_series=data.get("set_series"),
        tcg=data.get("tcg", "Pokemon"),
        language=data.get("language", "English"),
        rarity=data.get("rarity"),
        image_small=data.get("image_small"),
        image_large=data.get("image_large"),
        release_date=data.get("release_date"),
        nickname=data.get("nickname"),
        market=data.get("market"),
        market_high=data.get("market_high"),
        market_low=data.get("market_low"),
        market_confidence=data.get("market_confidence"),
        market_count=data.get("market_count"),
        psa10=data.get("psa10"),
        psa10_confidence=data.get("psa10_confidence"),
        psa10_count=data.get("psa10_count"),
        graded9=data.get("graded9"),
        graded8=data.get("graded8"),
        bgs10=data.get("bgs10"),
        cgc10=data.get("cgc10"),
        price_lp=data.get("price_lp"),
        price_mp=data.get("price_mp"),
        price_hp=data.get("price_hp"),
        price_dmg=data.get("price_dmg"),
        change_7d_dollars=data.get("change_7d_dollars"),
        change_7d_percent=data.get("change_7d_percent"),
        change_30d_dollars=data.get("change_30d_dollars"),
        change_30d_percent=data.get("change_30d_percent"),
        change_90d_dollars=data.get("change_90d_dollars"),
        change_90d_percent=data.get("change_90d_percent"),
        buy_label_raw=data.get("buy_label_raw"),
        buy_label_psa10=data.get("buy_label_psa10"),
        buy_indicator_raw=data.get("buy_indicator_raw"),
        buy_indicator_psa10=data.get("buy_indicator_psa10"),
        movement_index_raw=data.get("movement_index_raw"),
        movement_index_psa10=data.get("movement_index_psa10"),
        volatility_score=data.get("volatility_score"),
        breakout_score=data.get("breakout_score"),
        liquidity_psa10=data.get("liquidity_psa10"),
        gradeable=data.get("gradeable"),
        gradeable_index=data.get("gradeable_index"),
        gradeable_label=data.get("gradeable_label"),
        gradeable_pros=data.get("gradeable_pros"),
        gradeable_cons=data.get("gradeable_cons"),
        pop10=data.get("pop10"),
        pop9=data.get("pop9"),
        pop8=data.get("pop8"),
        graded_pop=data.get("graded_pop"),
        pack_odds=data.get("pack_odds"),
        cost_to_pull=data.get("cost_to_pull"),
        ebay_listing_count=data.get("ebay_listing_count"),
        listings_removed=data.get("listings_removed"),
        listings_new=data.get("listings_new"),
        buy_signal_breakdown=data.get("buy_signal_breakdown"),
        price_history=history,
    )


# ---- Convenience: resolve a card by search then fetch full detail ----

def search_and_fetch(query: str) -> Optional[PackMagikCard]:
    """Search by name, take first result, fetch full detail with history."""
    results = search_cards(query, limit=1)
    if not results:
        return None
    uid = results[0].get("unique_id")
    if not uid:
        return None
    time.sleep(1.5)
    return fetch_card_detail(uid)
