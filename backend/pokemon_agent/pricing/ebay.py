"""eBay sold + active listings scraper.

We scrape the public search results pages — no API, no auth, no signup.

Politeness rules:
  * one card per request, 2-3s delay between requests
  * realistic User-Agent
  * nightly cadence on solds, every-4h on actives, on-demand for stale
  * no parallelism beyond a tiny pool

eBay's HTML changes frequently. Parsing is defensive: missing fields are
skipped silently rather than raising.
"""
from __future__ import annotations

import logging
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator, Optional
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

from .card_keys import CardIdent, build_query, parse_grade_from_title

log = logging.getLogger("pokemon_agent.pricing.ebay")

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:124.0) "
    "Gecko/20100101 Firefox/124.0",
]

# Words that flag "this is a lot / bundle / damaged / proxy / partial" — we
# skip listings whose titles include any of these to keep the price series
# clean.
EXCLUDE_KEYWORDS = (
    "lot", "bundle", "lots of", "set of", "playset", "x4 ", "x10",
    "damaged", "creased", "bent", "miscut", "mc",
    "proxy", "custom", "fake", "replica",
    "empty", "wrapper only", "no card",
)


@dataclass
class Listing:
    title: str
    price_cents: int
    sold_at: Optional[str]    # ISO date string, only present on sold pages
    seen_at: str              # when we observed this listing (ISO)
    url: Optional[str]
    parsed_grade: str


def _ua() -> str:
    return random.choice(USER_AGENTS)


def _headers() -> dict:
    """Browser-shaped headers. Helps with eBay's casual bot detection."""
    return {
        "User-Agent": _ua(),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Cache-Control": "max-age=0",
        "DNT": "1",
    }


def _ebay_url(query: str, *, sold: bool) -> str:
    base = "https://www.ebay.com/sch/i.html"
    if sold:
        return (
            f"{base}?_nkw={quote_plus(query)}"
            f"&LH_Sold=1&LH_Complete=1&_sop=13&_ipg=120"
        )
    return (
        f"{base}?_nkw={quote_plus(query)}"
        f"&_sop=15&LH_BIN=1&_ipg=120"   # buy-it-now sorted by lowest price
    )


def _parse_price(text: str) -> Optional[int]:
    if not text:
        return None
    # Skip ranges like "$45.00 to $80.00" — too fuzzy.
    if " to " in text.lower():
        return None
    m = re.search(r"\$([\d,]+(?:\.\d{1,2})?)", text)
    if not m:
        return None
    try:
        return int(round(float(m.group(1).replace(",", "")) * 100))
    except ValueError:
        return None


def _parse_sold_date(text: str) -> Optional[str]:
    """eBay shows "Sold  Mar 15, 2026" or "Sold  15 Mar 2026" depending on locale."""
    if not text:
        return None
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("Sold ", "").replace("Ended ", "").strip()
    for fmt in ("%b %d, %Y", "%d %b %Y", "%b %d %Y"):
        try:
            d = datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
            return d.date().isoformat()
        except ValueError:
            continue
    return None


def _excluded(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in EXCLUDE_KEYWORDS)


def _parse_listings(html: str, *, sold: bool) -> Iterator[Listing]:
    soup = BeautifulSoup(html, "lxml")
    now_iso = datetime.now(timezone.utc).isoformat()
    for li in soup.select("li.s-item"):
        title_el = li.select_one(".s-item__title")
        price_el = li.select_one(".s-item__price")
        link_el = li.select_one("a.s-item__link")
        if not title_el or not price_el:
            continue
        title = title_el.get_text(" ", strip=True)
        # eBay's first card is often a "Shop on eBay" boilerplate.
        if title.lower().startswith("shop on ebay"):
            continue
        if _excluded(title):
            continue
        price_cents = _parse_price(price_el.get_text(" ", strip=True))
        if price_cents is None or price_cents <= 0:
            continue

        sold_at = None
        if sold:
            date_el = (
                li.select_one(".s-item__caption--signal.POSITIVE")
                or li.select_one(".s-item__ended-date")
                or li.select_one(".s-item__caption")
            )
            if date_el:
                sold_at = _parse_sold_date(date_el.get_text(" ", strip=True))

        url = link_el["href"] if link_el and link_el.get("href") else None
        yield Listing(
            title=title,
            price_cents=price_cents,
            sold_at=sold_at,
            seen_at=now_iso,
            url=url,
            parsed_grade=parse_grade_from_title(title),
        )


def fetch_listings(
    ident: CardIdent,
    *,
    sold: bool,
    timeout: float = 20.0,
    polite_delay: float = 2.5,
) -> list[Listing]:
    """Scrape eBay for one card. Returns parsed listings. Empty list on
    network or parse failures (logged, never raised)."""
    query = build_query(ident)
    url = _ebay_url(query, sold=sold)
    log.info("[ebay] %s %s", "solds" if sold else "actives", query)
    try:
        time.sleep(polite_delay * (0.8 + 0.4 * random.random()))
        with httpx.Client(headers=_headers(), timeout=timeout, follow_redirects=True, http2=True) as c:
            r = c.get(url)
        if r.status_code == 429:
            log.warning("[ebay] 429 rate-limited on %s", query)
            return []
        if r.status_code == 403:
            log.warning("[ebay] 403 bot-blocked on %s — eBay's anti-bot tripped", query)
            return []
        r.raise_for_status()
    except httpx.HTTPError as e:
        log.warning("[ebay] http error on %r: %s", query, e)
        return []

    out: list[Listing] = []
    for lst in _parse_listings(r.text, sold=sold):
        # Filter to listings whose detected grade matches what we asked for —
        # raw queries get tonnes of graded results otherwise.
        if lst.parsed_grade != ident.grade:
            continue
        out.append(lst)
    return out


# ---- outlier filtering ----------------------------------------------------

def filter_outliers(prices: list[int], *, drop_pct: float = 0.10) -> list[int]:
    """Drop the top and bottom drop_pct of values, then drop anything more
    than 2.5 std devs from the median."""
    if len(prices) < 4:
        return prices
    sorted_p = sorted(prices)
    n = len(sorted_p)
    cut = max(1, int(n * drop_pct))
    trimmed = sorted_p[cut:-cut] if n > 2 * cut else sorted_p
    if not trimmed:
        return prices
    median = trimmed[len(trimmed) // 2]
    mean = sum(trimmed) / len(trimmed)
    var = sum((p - mean) ** 2 for p in trimmed) / len(trimmed)
    sd = var ** 0.5
    if sd == 0:
        return trimmed
    return [p for p in trimmed if abs(p - median) <= 2.5 * sd]
