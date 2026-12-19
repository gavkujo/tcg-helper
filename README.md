# Pokemon Agent

A personal Pokémon TCG portfolio + market intelligence tool. Tracks what you
own, what you've spent, what you've pulled, what the market's doing, and
gives you opinionated buy/sell advice using your actual data.

For personal, non-commercial use only.

## Architecture

Three layers, one agent on top:

- **Ledger** (`ledger/`, SQLite) — structured truth for purchases, pulls,
  inventory, grading subs, sales, prices.
- **LLM-wiki** (`wiki/`, markdown) — qualitative knowledge: per-set, per-card,
  vendor notes, strategy doctrine, news.
- **Dashboard** (web UI) — read-views over the ledger with trading-app
  aesthetic.
- **Agent** — local Ollama model with tools to read/write across all three.

Everything ingested goes through `raw/` first.

## Build phases

1. **Foundations** ✅ — pipes connected end to end (current).
2. Inventory + purchases + pulls.
3. Dashboard with KPIs and charts.
4. Pricing engine: scrapers (eBay sold + actives, TCGPlayer, PriceCharting,
   130point), EMAs, momentum, signals. News RSS.
5. Agent with tools and the buy/sell advisor.
6. Card grader (CNN, optional, much later).

## Running it

Prereqs:
- Python 3.13
- Node 20+
- [Ollama](https://ollama.com) running locally with a 7B model pulled
  (`ollama pull qwen2.5:7b`)

First-time setup:
```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
( cd app && npm install )
```

Boot everything:
```bash
./run.sh
```

The Electron app opens its own window, spawns the Python backend as a child
process, and parks a tray icon in the menubar. Closing the window keeps the
app running in the tray — that's what lets the background scheduler keep
ticking (nightly scrapers, RSS news, signal recomputes). Quit fully via the
tray menu's "Quit" item or Cmd-Q.

The Settings page shows live status of every subsystem and lets you trigger
scheduled jobs on demand.

## Layout

```
pokemon_agent/
  app/                  # Electron + React + Vite (the standalone window)
    electron/main.cjs   # main process: window, tray, spawns backend
    src/                # React UI
  backend/              # Python FastAPI service (own venv)
    .venv/
    pokemon_agent/
      api.py            # HTTP routes
      db.py             # SQLite schema
      llm.py            # Ollama client
      scheduler.py      # background jobs (scrapers, news, signals)
      wiki.py           # markdown wiki bootstrapper
      config.py         # paths, ports, model name
  wiki/                 # the LLM-wiki (markdown)
    index.md, log.md
    sets/  cards/  vendors/  strategy/  news/
  raw/                  # ingestion inbox
  ledger/               # SQLite db (gitignored except schema)
  run.sh                # one-shot launcher
```

## Scope discipline

- Personal single-user, runs entirely on your machine.
- No paid services, no signup-gated APIs.
- Track only owned cards + trending-set chase cards (not the whole TCG universe).
- Nightly scrape cadence on solds, every-few-hours on actives, on-demand for
  anything else. Respects rate limits, no auth bypass.
- Code is open; scraped data stays on your disk.
