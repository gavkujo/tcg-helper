"""Canonical card identity.

A `card_key` is the string we use everywhere to index price data:

    <set_id>:<card_number>:<grade>

  set_id     — set_code if known, else slug of set_name
  card_number— "161/131" or just "161" — kept as-is, used in eBay queries
  grade      — "RAW", "PSA10", "PSA9", "BGS9.5", "CGC10", etc.

This way one card has *multiple* price tracks (raw, PSA 9, PSA 10) and we
can compare them to compute grading EV.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


def slug(text: str) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-") or "unknown"


def grade_string(grading_company: Optional[str], grade: Optional[float]) -> str:
    """Return RAW for ungraded; otherwise e.g. PSA10, BGS9.5, CGC9."""
    if grading_company and grade is not None:
        clean = re.sub(r"[^A-Z]", "", grading_company.upper())
        return f"{clean or 'GRD'}{grade:g}"
    return "RAW"


def make_card_key(
    *,
    set_code: Optional[str],
    set_name: Optional[str],
    card_number: Optional[str],
    grade: str = "RAW",
) -> Optional[str]:
    """Build a card key from whatever identifiers we have. Returns None
    if there's not enough to form a usable key."""
    if not card_number:
        return None
    set_id = (set_code or "").strip().lower() or slug(set_name or "")
    if not set_id or set_id == "unknown":
        return None
    return f"{set_id}:{card_number}:{grade}"


@dataclass(frozen=True)
class CardIdent:
    """Everything needed both to search eBay for a card and to label it
    in the UI."""
    card_key: str
    card_name: str
    set_name: Optional[str]
    set_code: Optional[str]
    card_number: str
    grade: str  # "RAW" | "PSA10" | ...


def build_query(ident: CardIdent) -> str:
    """eBay search query that's specific enough to find the card without
    being so specific that we lose recall."""
    parts = [ident.card_name]
    if ident.card_number:
        parts.append(ident.card_number)
    if ident.set_name:
        parts.append(ident.set_name)
    if ident.grade != "RAW":
        # split "PSA10" -> "PSA 10"
        m = re.match(r"([A-Z]+)([\d.]+)", ident.grade)
        parts.append(f"{m.group(1)} {m.group(2)}" if m else ident.grade)
    return " ".join(parts)


def parse_grade_from_title(title: str) -> str:
    """Best-effort extraction of grade from an eBay listing title.

    We're more conservative than eBay sellers: if it's not clearly graded,
    we treat it as RAW (and if we're querying for a specific grade we'll
    later filter out RAW results)."""
    t = title.upper()
    for company in ("PSA", "BGS", "CGC", "SGC"):
        m = re.search(rf"\b{company}\s*(10|9\.5|9|8\.5|8|7|6|5|4|3|2|1)\b", t)
        if m:
            return f"{company}{m.group(1)}"
    return "RAW"
