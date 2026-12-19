"""LLM-wiki skeleton.

Phase 1 just bootstraps the folder layout and writes index.md / log.md if
they don't already exist. Later phases hand control to the agent which will
read and write these files freely.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .config import RAW_DIR, WIKI_DIR, ensure_dirs

# Page taxonomy locked in the roadmap.
WIKI_SUBDIRS = ("sets", "cards", "vendors", "strategy", "news")

INDEX_TEMPLATE = """# Pokemon Agent Wiki

The qualitative half of the system. Hard numbers live in the SQLite ledger.
Everything subjective, narrative, or contextual lives here.

## Layout

- `sets/`      — one page per set you care about (meta, chase cards, your history)
- `cards/`     — one page per card you own or watch (notes, narrative, pull stories)
- `vendors/`   — one page per retailer / seller (reliability, your purchase history)
- `strategy/`  — your evolving doctrine (budget rules, when to grade, when to flip)
- `news/`      — ingested news items, RSS digests, market commentary

## How this gets maintained

The agent updates pages in response to:
1. Items you drop into `raw/` (receipts, pull lists, news links, screenshots).
2. Ledger events (a new purchase, a graded card returning, a sale closed).
3. Your direct asks ("update my Prismatic page with this article").

Cross-references to ledger rows use the form `[[ledger:purchase:42]]`, etc.
"""

LOG_TEMPLATE = """# Activity log

A chronological feed of what the agent has done in this wiki and what
has flowed into the ledger. Newest entries at the top.

---
"""


def bootstrap_wiki() -> None:
    """Create the wiki folder layout and seed index.md + log.md if missing."""
    ensure_dirs()
    for sub in WIKI_SUBDIRS:
        (WIKI_DIR / sub).mkdir(parents=True, exist_ok=True)
        keep = WIKI_DIR / sub / ".gitkeep"
        if not keep.exists():
            keep.write_text("")

    index = WIKI_DIR / "index.md"
    if not index.exists():
        index.write_text(INDEX_TEMPLATE)

    log = WIKI_DIR / "log.md"
    if not log.exists():
        log.write_text(LOG_TEMPLATE)

    raw_keep = RAW_DIR / ".gitkeep"
    if not raw_keep.exists():
        raw_keep.write_text("")


def append_log(line: str) -> None:
    """Prepend a timestamped line to the wiki activity log."""
    log = WIKI_DIR / "log.md"
    if not log.exists():
        bootstrap_wiki()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    existing = log.read_text()
    head, _, body = existing.partition("---\n")
    new_body = f"\n- **{ts}** — {line.strip()}\n" + body
    log.write_text(head + "---\n" + new_body)


def stats() -> dict[str, int]:
    """Return basic counts so the dashboard can show 'wiki has N pages'."""
    counts: dict[str, int] = {}
    if not WIKI_DIR.exists():
        return counts
    for sub in WIKI_SUBDIRS:
        path = WIKI_DIR / sub
        if path.exists():
            counts[sub] = sum(
                1 for p in path.iterdir() if p.is_file() and p.suffix == ".md"
            )
    return counts


def list_paths() -> list[Path]:
    """Return all .md paths under the wiki for debugging / pickers."""
    return sorted(p for p in WIKI_DIR.rglob("*.md"))



# ---- Page builders --------------------------------------------------------
# Phase 2 establishes the pages; the agent will enrich them over time.

import re
from typing import Iterable


def slugify(text: str) -> str:
    """Filename-safe slug: ascii lowercase, dashes, no punctuation."""
    s = (text or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = s.strip("-")
    return s or "untitled"


def _ensure_page(path, title: str, body: str) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {title}\n\n{body}\n")


def vendor_page(vendor: str) -> str:
    """Get/create the wiki page for a vendor. Returns relative path string."""
    if not vendor:
        return ""
    bootstrap_wiki()
    slug = slugify(vendor)
    path = WIKI_DIR / "vendors" / f"{slug}.md"
    _ensure_page(
        path,
        title=vendor,
        body=(
            "_Vendor page. The agent will track your purchase history, "
            "average prices, reliability, and shipping experience here._\n\n"
            "## Purchase history\n\n"
            "Populated from the ledger by the agent.\n"
        ),
    )
    return str(path.relative_to(WIKI_DIR.parent))


def set_page(set_name: str, set_code: str | None = None) -> str:
    """Get/create the wiki page for a Pokémon TCG set."""
    if not set_name:
        return ""
    bootstrap_wiki()
    slug = slugify(set_name)
    path = WIKI_DIR / "sets" / f"{slug}.md"
    code_line = f"\n_Set code: `{set_code}`_\n" if set_code else ""
    _ensure_page(
        path,
        title=set_name,
        body=(
            f"{code_line}\n"
            "## Chase cards\n\n"
            "_Filled by the agent from price data and news mentions._\n\n"
            "## Your history with this set\n\n"
            "_Purchases, opens, and pulls referenced from the ledger._\n\n"
            "## Notes\n\n"
            "_Your strategy notes, set-specific observations, predictions._\n"
        ),
    )
    return str(path.relative_to(WIKI_DIR.parent))


def card_page(card_name: str, set_name: str | None, card_number: str | None) -> str:
    """Get/create the wiki page for a single card."""
    if not card_name:
        return ""
    bootstrap_wiki()
    parts = [card_name]
    if set_name:
        parts.append(set_name)
    if card_number:
        parts.append(card_number)
    slug = slugify(" ".join(parts))
    path = WIKI_DIR / "cards" / f"{slug}.md"
    header_lines = []
    if set_name:
        header_lines.append(f"- Set: {set_name}")
    if card_number:
        header_lines.append(f"- Number: {card_number}")
    header = "\n".join(header_lines)
    _ensure_page(
        path,
        title=card_name,
        body=(
            f"{header}\n\n" if header else "" +
            "## Your copies\n\n_Linked from inventory rows by the agent._\n\n"
            "## Price history\n\n_Populated by the pricing engine in Phase 4._\n\n"
            "## Notes\n\n_Your observations, pull stories, grading thoughts._\n"
        ),
    )
    return str(path.relative_to(WIKI_DIR.parent))


def link_ledger_to_pages(
    conn,
    *,
    entity_type: str,
    entity_id: str | int,
    pages: Iterable[str],
) -> None:
    """Insert wiki_links rows so the agent can navigate from ledger -> wiki."""
    eid = str(entity_id)
    for page in pages:
        if not page:
            continue
        try:
            conn.execute(
                "INSERT OR IGNORE INTO wiki_links (entity_type, entity_id, wiki_path) "
                "VALUES (?, ?, ?)",
                (entity_type, eid, page),
            )
        except Exception:  # noqa: BLE001
            # Best-effort linking — never fail a write because of this.
            pass
