"""pokemontcg.io client.

Public, no auth required for low volume. Rate limit (anonymous):
  1000 requests/day, 30 requests/minute.

Useful for two things:
  1. Card metadata (image url, set list, rarities) on first contact.
  2. Daily price snapshot — TCGPlayer marketplace prices for raw/holo/etc.

The snapshots get written into `prices_solds` with source='pokemontcg' so
they accumulate into a usable line-chart series over time, without us
having to fight eBay's bot wall.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone
from typing import Optional

import httpx

log = logging.getLogger("pokemon_agent.pricing.pokemontcg")

API_BASE = "https://api.pokemontcg.io/v2"
USER_AGENT = "pokemon-agent/0.1 (+personal use)"


def _short_number(card_number: str) -> str:
    """'161/131' -> '161'. '156/SV03.5' -> '156'. Etc."""
    return card_number.split("/")[0].strip()


def _card_id(set_code: str, card_number: str) -> str:
    """pokemontcg.io card id format: '<set_id>-<short_number>'."""
    return f"{set_code.lower()}-{_short_number(card_number)}"


def _client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=15.0,
        follow_redirects=True,
    )


def fetch_card_by_set_number(set_code: str, card_number: str) -> Optional[dict]:
    """Lookup a card by canonical id. Returns the raw API card dict or None."""
    if not set_code or not card_number:
        return None
    cid = _card_id(set_code, card_number)
    try:
        with _client() as c:
            r = c.get(f"{API_BASE}/cards/{cid}")
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json().get("data")
    except httpx.HTTPError as e:
        log.warning("pokemontcg fetch error %s/%s: %s", set_code, card_number, e)
        return None


def search_card(card_name: str, set_name: Optional[str], card_number: Optional[str]) -> Optional[dict]:
    """Fallback search when we don't know the set_code. Less reliable —
    returns first hit."""
    parts = [f'name:"{_escape(card_name)}"']
    if set_name:
        parts.append(f'set.name:"{_escape(set_name)}"')
    if card_number:
        parts.append(f'number:{_short_number(card_number)}')
    q = " ".join(parts)
    try:
        with _client() as c:
            r = c.get(f"{API_BASE}/cards", params={"q": q, "pageSize": 1})
            r.raise_for_status()
            data = r.json().get("data") or []
            return data[0] if data else None
    except httpx.HTTPError as e:
        log.warning("pokemontcg search error %r: %s", q, e)
        return None


def _escape(s: str) -> str:
    return s.replace('"', '\\"')


# -------------------------------------------------------------------------
# Price extraction.
# -------------------------------------------------------------------------

def extract_price_cents(card: dict, *, grade: str = "RAW") -> Optional[int]:
    """Best-effort current market price in cents.

    For RAW we try TCGPlayer's `market` price across all variants
    (normal / holofoil / reverseHolofoil / firstEditionHolofoil) and pick
    the one matching the rarity. If only one variant exists, use it.

    pokemontcg.io doesn't give graded-card prices — for graded we return
    None and fall back to the cardmarket trend or skip.
    """
    if grade != "RAW":
        return None
    tcg = (card.get("tcgplayer") or {}).get("prices") or {}
    if not tcg:
        # Cardmarket as fallback (EUR converted at 1:1 — caller can refine)
        cm = (card.get("cardmarket") or {}).get("prices") or {}
        v = cm.get("trendPrice") or cm.get("averageSellPrice") or cm.get("avg30")
        if v is None:
            return None
        return int(round(float(v) * 100))

    # Pick best variant — prefer holofoil > 1stEd > reverseHolofoil > normal
    for variant in ("holofoil", "1stEditionHolofoil", "reverseHolofoil",
                    "1stEditionNormal", "normal", "unlimited"):
        v = (tcg.get(variant) or {}).get("market")
        if v:
            return int(round(float(v) * 100))
    # Fallback: any variant's market price
    for d in tcg.values():
        v = (d or {}).get("market")
        if v:
            return int(round(float(v) * 100))
    return None


def extract_image_url(card: dict) -> Optional[str]:
    imgs = card.get("images") or {}
    return imgs.get("large") or imgs.get("small")


def extract_set_id(card: dict) -> Optional[str]:
    return ((card.get("set") or {}).get("id") or "").lower() or None


# -------------------------------------------------------------------------
# Snapshot helpers — write into prices_solds with source='pokemontcg'.
# -------------------------------------------------------------------------

def take_snapshot(card_key: str, card: dict, grade: str) -> Optional[int]:
    """Insert a snapshot row for today if we have a market price. Returns
    the price in cents (or None if no price available). Idempotent on
    (source, listing_url) where listing_url is a synthetic 'pkmtcg://card_key/date'.
    """
    from ..db import db_session

    price = extract_price_cents(card, grade=grade)
    if price is None:
        return None

    today = datetime.now(timezone.utc).date().isoformat()
    synthetic_url = f"pkmtcg://{card_key}/{today}"
    title = f"{card.get('name', '')} {card.get('number', '')} (pokemontcg snapshot)"

    with db_session() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO prices_solds
              (card_key, sold_at, price_cents, source, listing_url, raw_title)
            VALUES (?, ?, ?, 'pokemontcg', ?, ?)
            """,
            (card_key, today, price, synthetic_url, title),
        )
    return price


def snapshot_watchlist() -> dict:
    """Snapshot every owned-card watchlist key. Returns counts."""
    from . import cache

    idents = cache.watchlist_idents()
    n_ok = 0
    n_skip = 0
    for d in idents:
        # Need at least set_code or set_name + number
        set_code = d.get("set_code")
        card_number = d.get("card_number")
        card_name = d.get("card_name") or ""
        if not card_number:
            n_skip += 1
            continue

        card = None
        if set_code:
            card = fetch_card_by_set_number(set_code, card_number)
        if card is None and card_name:
            card = search_card(card_name, d.get("set_name"), card_number)
        if card is None:
            n_skip += 1
            continue

        price = take_snapshot(d["card_key"], card, d["grade"])
        if price is not None:
            n_ok += 1
        else:
            n_skip += 1

        time.sleep(0.4)  # well under 30 req/min

    return {"snapshots_taken": n_ok, "skipped": n_skip, "total": len(idents)}
