"""SQLite ledger: connection helper + schema migration.

Schema philosophy: this is the structured source of truth for *numbers*.
Anything qualitative (notes, narrative, news, set/card prose) lives in the
LLM-wiki as markdown. The ledger only holds things we'll do math on.

All money is stored in *minor units* (cents) as INTEGERs to avoid float drift.
All timestamps are ISO-8601 strings in UTC.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from .config import LEDGER_DB_PATH, ensure_dirs

SCHEMA_VERSION = 1

# ---- Schema --------------------------------------------------------------
# Notes:
#   * `inventory_items` represents a *physical thing you own* and tracks the
#     state machine sealed -> opened -> raw -> submitted -> graded -> listed -> sold.
#   * `purchases` and `sales` are the cash-flow events.
#   * `pulls` records every card pulled from a sealed product (links opened
#     product -> raw card inventory_item).
#   * `grading_subs` track grading submissions (a batch of inventory_items).
#   * `prices_solds` and `prices_actives` are the price cache populated by
#     the scrapers in Phase 4. Empty for now.
#   * `wiki_links` lets ledger rows reference relevant wiki pages by path.
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS packmagik_cache (
    card_name     TEXT NOT NULL,
    set_name      TEXT,
    card_number   TEXT,
    packmagik_uid TEXT NOT NULL,
    cached_at     TEXT NOT NULL,
    PRIMARY KEY (card_name, set_name, card_number)
);

CREATE TABLE IF NOT EXISTS purchases (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at   TEXT    NOT NULL,
    vendor        TEXT,
    product_name  TEXT    NOT NULL,
    product_kind  TEXT    NOT NULL CHECK (product_kind IN
                  ('booster_box','etb','booster_bundle','single_pack',
                   'single_card','sealed_other','grading_fee','shipping','other')),
    quantity      INTEGER NOT NULL DEFAULT 1,
    unit_cost_cents  INTEGER NOT NULL,
    total_cost_cents INTEGER NOT NULL,
    currency      TEXT    NOT NULL DEFAULT 'USD',
    notes         TEXT,
    raw_path      TEXT
);

CREATE TABLE IF NOT EXISTS inventory_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    kind            TEXT    NOT NULL CHECK (kind IN ('sealed','raw_card','graded_card')),
    -- For sealed: product_name (e.g. "Prismatic Evolutions Booster Box").
    -- For cards : card_name + set_code + card_number.
    product_name    TEXT,
    set_code        TEXT,
    set_name        TEXT,
    card_name       TEXT,
    card_number     TEXT,
    rarity          TEXT,
    -- Lifecycle state.
    state           TEXT    NOT NULL CHECK (state IN
                    ('sealed','opened','raw','submitted','graded','listed','sold')),
    -- For graded cards.
    grading_company TEXT,
    grade           REAL,
    cert_number     TEXT,
    -- Provenance.
    source_purchase_id INTEGER REFERENCES purchases(id),
    source_pull_id     INTEGER, -- forward ref; pulls.id
    acquired_at        TEXT,
    notes              TEXT
);

CREATE TABLE IF NOT EXISTS pulls (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at         TEXT    NOT NULL,
    -- The sealed inventory_item this came out of (when known).
    source_inventory_id INTEGER REFERENCES inventory_items(id),
    -- The raw card inventory_item this pull produced.
    card_inventory_id   INTEGER REFERENCES inventory_items(id),
    -- Snapshot at time of pull (for hit/loss math, even if card later sells).
    estimated_value_cents_at_pull INTEGER,
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS grading_subs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company         TEXT    NOT NULL,
    submitted_at    TEXT,
    returned_at     TEXT,
    fee_cents       INTEGER NOT NULL DEFAULT 0,
    shipping_cents  INTEGER NOT NULL DEFAULT 0,
    notes           TEXT
);

CREATE TABLE IF NOT EXISTS grading_sub_items (
    sub_id              INTEGER NOT NULL REFERENCES grading_subs(id),
    inventory_item_id   INTEGER NOT NULL REFERENCES inventory_items(id),
    PRIMARY KEY (sub_id, inventory_item_id)
);

CREATE TABLE IF NOT EXISTS sales (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at       TEXT    NOT NULL,
    inventory_item_id INTEGER NOT NULL REFERENCES inventory_items(id),
    venue             TEXT,
    gross_cents       INTEGER NOT NULL,
    fees_cents        INTEGER NOT NULL DEFAULT 0,
    shipping_cents    INTEGER NOT NULL DEFAULT 0,
    net_cents         INTEGER NOT NULL,
    currency          TEXT    NOT NULL DEFAULT 'USD',
    notes             TEXT
);

-- Price cache. card_key uniquely identifies a card+grade combo.
-- e.g. "sv8pt5-161/PSA10" or "sv8pt5-161/RAW".
CREATE TABLE IF NOT EXISTS prices_solds (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    card_key     TEXT    NOT NULL,
    sold_at      TEXT    NOT NULL,
    price_cents  INTEGER NOT NULL,
    source       TEXT    NOT NULL,  -- 'ebay' | 'pricecharting' | '130point' ...
    listing_url  TEXT,
    raw_title    TEXT,
    UNIQUE (source, listing_url)
);
CREATE INDEX IF NOT EXISTS idx_solds_card_time ON prices_solds(card_key, sold_at);

CREATE TABLE IF NOT EXISTS prices_actives (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    card_key     TEXT    NOT NULL,
    seen_at      TEXT    NOT NULL,
    price_cents  INTEGER NOT NULL,
    source       TEXT    NOT NULL,
    listing_url  TEXT,
    raw_title    TEXT
);
CREATE INDEX IF NOT EXISTS idx_actives_card_time ON prices_actives(card_key, seen_at);

-- Watchlist of cards we actively track (owned cards are tracked implicitly).
CREATE TABLE IF NOT EXISTS watchlist (
    card_key   TEXT PRIMARY KEY,
    added_at   TEXT NOT NULL,
    reason     TEXT,
    pinned     INTEGER NOT NULL DEFAULT 0
);

-- Cross-references from ledger rows to wiki pages.
CREATE TABLE IF NOT EXISTS wiki_links (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type  TEXT NOT NULL,   -- 'purchase' | 'inventory_item' | 'pull' | 'sale' | 'card_key'
    entity_id    TEXT NOT NULL,   -- stringified id (or card_key)
    wiki_path    TEXT NOT NULL,   -- e.g. 'wiki/sets/prismatic-evolutions.md'
    UNIQUE (entity_type, entity_id, wiki_path)
);
"""


def get_connection() -> sqlite3.Connection:
    """Open a connection with sane defaults for a local single-user app."""
    ensure_dirs()
    conn = sqlite3.connect(LEDGER_DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables and stamp the schema version. Idempotent."""
    with db_session() as conn:
        conn.executescript(SCHEMA_SQL)
        conn.execute(
            "INSERT OR REPLACE INTO schema_meta(key, value) VALUES (?, ?)",
            ("version", str(SCHEMA_VERSION)),
        )
