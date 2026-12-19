"""System / status / scheduler / LLM routes.

Everything that's about the app itself rather than the user's collection.
"""
from __future__ import annotations

from fastapi import APIRouter

from .. import __version__, db, llm, scheduler, wiki
from ..config import LEDGER_DB_PATH, OLLAMA_MODEL, WIKI_DIR

router = APIRouter()


@router.get("/health")
def health() -> dict:
    """Cheap liveness probe used by the Electron shell at startup."""
    return {
        "ok": True,
        "version": __version__,
        "ledger_db": str(LEDGER_DB_PATH),
        "wiki_dir": str(WIKI_DIR),
    }


@router.get("/system/status")
async def system_status() -> dict:
    """One-stop status for the Settings page. Each subsystem is reported
    individually so a single failure doesn't sink the whole response."""
    # Ledger
    ledger_status: dict
    try:
        with db.db_session() as conn:
            row = conn.execute(
                "SELECT value FROM schema_meta WHERE key = 'version'"
            ).fetchone()
            schema_version = int(row["value"]) if row else None
            counts = {}
            for table in (
                "purchases", "inventory_items", "pulls",
                "grading_subs", "sales", "prices_solds",
                "prices_actives", "watchlist",
            ):
                c = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()
                counts[table] = c["n"]
        ledger_status = {"ok": True, "schema_version": schema_version, "counts": counts}
    except Exception as e:  # noqa: BLE001
        ledger_status = {"ok": False, "error": str(e)}

    # Wiki
    try:
        wiki_status = {"ok": True, "page_counts": wiki.stats()}
    except Exception as e:  # noqa: BLE001
        wiki_status = {"ok": False, "error": str(e)}

    # Scheduler
    try:
        sched_status = {"ok": True, **scheduler.jobs_status()}
    except Exception as e:  # noqa: BLE001
        sched_status = {"ok": False, "error": str(e)}

    # Ollama
    try:
        ollama_info = await llm.ping()
        ollama_status = {"ok": True, **ollama_info}
    except llm.OllamaUnavailable as e:
        ollama_status = {
            "ok": False,
            "error": str(e),
            "configured_model": OLLAMA_MODEL,
        }

    return {
        "backend": {"ok": True, "version": __version__},
        "ledger": ledger_status,
        "wiki": wiki_status,
        "scheduler": sched_status,
        "ollama": ollama_status,
    }


@router.post("/llm/echo")
async def llm_echo(payload: dict) -> dict:
    """One-shot LLM round-trip used by the Agent page in Phase 1."""
    prompt = (payload.get("prompt") or "Say 'ready' in one word.").strip()
    try:
        text = await llm.generate(prompt)
        return {"ok": True, "model": OLLAMA_MODEL, "response": text}
    except llm.OllamaUnavailable as e:
        return {"ok": False, "model": OLLAMA_MODEL, "error": str(e)}


@router.get("/scheduler/jobs")
def scheduler_jobs() -> dict:
    return scheduler.jobs_status()


@router.post("/scheduler/run/{job_id}")
def scheduler_run(job_id: str) -> dict:
    ok = scheduler.trigger_now(job_id)
    return {"ok": ok, "job_id": job_id}
