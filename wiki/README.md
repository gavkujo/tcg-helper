# wiki/

The qualitative half of the system. Hard numbers (purchases, pulls,
inventory, grading, sales, prices) live in the SQLite ledger; everything
subjective, narrative or contextual lives here as plain markdown that both
you and the agent can read and edit.

The contents are personal, so they are not committed. The backend creates
this layout on first run (`bootstrap_wiki()` in `backend/pokemon_agent/wiki.py`):

```
wiki/
  index.md     what the wiki is and how it is maintained
  log.md       activity feed: every ledger event and wiki edit, newest first
  sets/        one page per set: meta, chase cards, your history with it
  cards/       one page per card you own or watch: notes, pull stories
  vendors/     one page per retailer or seller: reliability, purchase history
  strategy/    your rules: budget, when to grade, when to flip
  news/        ingested news items, RSS digests, market commentary
```

## How it stays up to date

The agent updates pages in response to:

1. Items dropped into `raw/` (receipts, pull lists, news links, screenshots).
2. Ledger events, such as a new purchase, a graded card returning or a sale.
3. Direct requests, such as "update my Prismatic Evolutions page with this article".

Pages link back to ledger rows with `[[ledger:purchase:42]]`-style references,
so the agent can move between the numbers and the notes.
