"""FastAPI app — thin shell that wires routers and lifecycle hooks.

Domain logic lives under `pokemon_agent.routes.*`.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__, db, scheduler, wiki
from .routes import (
    dashboard,
    grading,
    inventory,
    pricing,
    pulls,
    purchases,
    sales,
    system,
    watchlist,
)

app = FastAPI(title="Pokemon Agent Backend", version=__version__)

# Local-only origins (Electron renderer + Vite dev server).
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^(file://|tauri://localhost|http://localhost(:\d+)?|http://127\.0\.0\.1(:\d+)?)$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    wiki.bootstrap_wiki()
    scheduler.start()


@app.on_event("shutdown")
def _shutdown() -> None:
    scheduler.stop()


# Routers
app.include_router(system.router, tags=["system"])
app.include_router(purchases.router, tags=["purchases"])
app.include_router(inventory.router, tags=["inventory"])
app.include_router(pulls.router, tags=["pulls"])
app.include_router(sales.router, tags=["sales"])
app.include_router(dashboard.router, tags=["dashboard"])
app.include_router(pricing.router, tags=["pricing"])
app.include_router(watchlist.router, tags=["watchlist"])
app.include_router(grading.router, tags=["grading"])
