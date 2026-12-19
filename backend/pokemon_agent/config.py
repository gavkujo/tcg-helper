"""Project paths and runtime config."""
from __future__ import annotations

import os
from pathlib import Path

# Resolve the project root (backend/.. -> project root).
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Data locations. PKMN_DATA_DIR points the app at a different ledger, wiki
# and raw/ inbox (e.g. a demo dataset) without touching the real ones.
DATA_ROOT = Path(os.environ["PKMN_DATA_DIR"]).expanduser() if os.environ.get("PKMN_DATA_DIR") else PROJECT_ROOT
LEDGER_DIR = DATA_ROOT / "ledger"
LEDGER_DB_PATH = LEDGER_DIR / "ledger.sqlite"
WIKI_DIR = DATA_ROOT / "wiki"
RAW_DIR = DATA_ROOT / "raw"

# Network
BACKEND_HOST = os.environ.get("PKMN_BACKEND_HOST", "127.0.0.1")
BACKEND_PORT = int(os.environ.get("PKMN_BACKEND_PORT", "8765"))

# Ollama
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("PKMN_OLLAMA_MODEL", "qwen2.5:7b")


def ensure_dirs() -> None:
    """Create data directories if missing. Safe to call repeatedly."""
    for d in (LEDGER_DIR, WIKI_DIR, RAW_DIR):
        d.mkdir(parents=True, exist_ok=True)
