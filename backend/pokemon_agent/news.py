"""News RSS pulls into `raw/news/`.

Phase 4.0 just ingests; the agent (Phase 5) compiles raw items into curated
wiki pages. We dedupe by entry id / link so re-runs don't pile up.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import feedparser

from .config import RAW_DIR, ensure_dirs
from .wiki import slugify

log = logging.getLogger("pokemon_agent.news")

FEEDS = [
    ("pokebeach", "https://www.pokebeach.com/feed/"),
    ("pokeguardian", "https://www.pokeguardian.com/news?format=rss"),
    ("reddit_pokemon_tcg", "https://www.reddit.com/r/PokemonTCG/.rss"),
    ("reddit_pokeinvesting", "https://www.reddit.com/r/PokeInvesting/.rss"),
]


def _seen_path() -> Path:
    return RAW_DIR / "news" / "_seen.json"


def _load_seen() -> set[str]:
    p = _seen_path()
    if not p.exists():
        return set()
    try:
        return set(json.loads(p.read_text()))
    except Exception:  # noqa: BLE001
        return set()


def _save_seen(seen: set[str]) -> None:
    p = _seen_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(sorted(seen)))


def pull_all_feeds() -> int:
    """Returns the number of new items written to raw/news/."""
    ensure_dirs()
    (RAW_DIR / "news").mkdir(parents=True, exist_ok=True)
    seen = _load_seen()
    new_count = 0

    for feed_name, url in FEEDS:
        try:
            parsed = feedparser.parse(url)
        except Exception as e:  # noqa: BLE001
            log.warning("[news] parse failed for %s: %s", feed_name, e)
            continue

        for entry in parsed.entries[:20]:
            entry_id = entry.get("id") or entry.get("link") or entry.get("title")
            if not entry_id or entry_id in seen:
                continue
            seen.add(entry_id)

            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
            title = entry.get("title", "untitled")
            slug = slugify(title)[:60] or "untitled"
            fname = f"{ts}-{feed_name}-{slug}.md"
            path = RAW_DIR / "news" / fname

            published = entry.get("published") or entry.get("updated") or "?"
            link = entry.get("link") or ""
            summary = entry.get("summary") or ""

            body = (
                f"# {title}\n\n"
                f"- Source: {feed_name}\n"
                f"- Published: {published}\n"
                f"- Link: {link}\n\n"
                f"## Summary\n\n{summary}\n"
            )
            path.write_text(body)
            new_count += 1

    _save_seen(seen)
    return new_count
