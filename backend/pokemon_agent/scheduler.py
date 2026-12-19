"""Background scheduler.

This is what makes the app actually 'run in the background' — even with the
window closed, the Electron tray keeps the Python process alive and these
jobs keep firing.

Phase 1 ships **stub** jobs that just log they would have run. Phase 4 swaps
the stubs for real scrapers, news pulls, and signal recomputation.

Job cadence (locked in roadmap):
  * solds:       nightly  (cron 02:30 local)
  * actives:     every 4 hours for watchlist cards
  * news RSS:    every 6 hours
  * signals:     every hour (rebuild EMAs / momentum / sentiment from cache)
  * wiki sweep:  daily 03:30 local (agent compiles raw/ into wiki/)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from .wiki import append_log

log = logging.getLogger("pokemon_agent.scheduler")

# Module-level singleton; FastAPI startup/shutdown owns its lifecycle.
_scheduler: BackgroundScheduler | None = None


@dataclass(frozen=True)
class JobSpec:
    job_id: str
    name: str            # human-readable description
    trigger_type: str    # 'cron' | 'interval'
    trigger_kwargs: dict
    func: Callable[[], None]


# ---------- Stub job implementations -------------------------------------
# Each one is a placeholder that logs and notes the run in the wiki log so we
# can verify the schedule is firing in Phase 1. They get replaced by real
# implementations as later phases land.

def _snapshot_prices() -> None:
    """Phase 4 placeholder. Originally wired to pokemontcg.io but we backed
    that out — data source TBD. The job stays registered so swapping in a
    real source later is a one-function change."""
    log.info("[stub] snapshot_prices: no source configured")
    append_log("scheduler · snapshot_prices stub ran (no source configured)")


def _scrape_solds() -> None:
    """Best-effort eBay sold-listings scrape. eBay's anti-bot may block us
    from many IPs; failures are logged, not fatal."""
    from .pricing import cache
    from .pricing.card_keys import CardIdent
    from .pricing.ebay import fetch_listings, filter_outliers

    idents = cache.watchlist_idents()
    if not idents:
        log.info("scrape_solds: watchlist empty")
        return

    total_new = 0
    blocked = 0
    for d in idents:
        ident = CardIdent(
            card_key=d["card_key"],
            card_name=d["card_name"],
            set_name=d["set_name"],
            set_code=d["set_code"],
            card_number=d["card_number"],
            grade=d["grade"],
        )
        listings = fetch_listings(ident, sold=True)
        if not listings:
            blocked += 1
            continue
        prices = [l.price_cents for l in listings]
        keep = set(filter_outliers(prices))
        listings = [l for l in listings if l.price_cents in keep]
        total_new += cache.save_solds(d["card_key"], listings)
    append_log(
        f"scheduler · ebay solds · {len(idents) - blocked}/{len(idents)} reachable · {total_new} new rows"
    )
    log.info("scrape_solds: reachable=%d/%d new=%d", len(idents) - blocked, len(idents), total_new)


def _scrape_actives() -> None:
    """Best-effort eBay actives scrape."""
    from .pricing import cache
    from .pricing.card_keys import CardIdent
    from .pricing.ebay import fetch_listings

    idents = cache.watchlist_idents()
    if not idents:
        log.info("scrape_actives: watchlist empty")
        return
    total_new = 0
    blocked = 0
    for d in idents:
        ident = CardIdent(
            card_key=d["card_key"],
            card_name=d["card_name"],
            set_name=d["set_name"],
            set_code=d["set_code"],
            card_number=d["card_number"],
            grade=d["grade"],
        )
        listings = fetch_listings(ident, sold=False)
        if not listings:
            blocked += 1
            continue
        total_new += cache.save_actives(d["card_key"], listings)
    append_log(
        f"scheduler · ebay actives · {len(idents) - blocked}/{len(idents)} reachable · {total_new} new rows"
    )
    log.info("scrape_actives: reachable=%d/%d new=%d", len(idents) - blocked, len(idents), total_new)


def _pull_news() -> None:
    """Pull RSS feeds into raw/news/ for the agent to compile later."""
    from .news import pull_all_feeds

    n = pull_all_feeds()
    append_log(f"scheduler · pulled news · {n} new item(s)")
    log.info("pull_news: %d new items", n)


def _recompute_signals() -> None:
    log.info("[stub] would recompute EMAs / momentum / sentiment in cache")


def _wiki_sweep() -> None:
    log.info("[stub] would compile new raw/ items into wiki pages (phase 5)")
    append_log("scheduler · wiki-sweep stub ran")


# ---------- Job registry ----------

JOBS: list[JobSpec] = [
    JobSpec(
        job_id="snapshot_prices",
        name="Snapshot prices (pokemontcg.io)",
        trigger_type="cron",
        trigger_kwargs={"hour": 2, "minute": 5},
        func=_snapshot_prices,
    ),
    JobSpec(
        job_id="scrape_solds",
        name="Scrape sold listings (eBay, best-effort)",
        trigger_type="cron",
        trigger_kwargs={"hour": 2, "minute": 30},
        func=_scrape_solds,
    ),
    JobSpec(
        job_id="scrape_actives",
        name="Scrape active listings (eBay, best-effort)",
        trigger_type="interval",
        trigger_kwargs={"hours": 4},
        func=_scrape_actives,
    ),
    JobSpec(
        job_id="pull_news",
        name="Pull RSS news",
        trigger_type="interval",
        trigger_kwargs={"hours": 6},
        func=_pull_news,
    ),
    JobSpec(
        job_id="recompute_signals",
        name="Recompute EMAs / momentum / sentiment",
        trigger_type="interval",
        trigger_kwargs={"hours": 1},
        func=_recompute_signals,
    ),
    JobSpec(
        job_id="wiki_sweep",
        name="Compile raw/ into wiki",
        trigger_type="cron",
        trigger_kwargs={"hour": 3, "minute": 30},
        func=_wiki_sweep,
    ),
]


def _build_trigger(spec: JobSpec):
    if spec.trigger_type == "cron":
        return CronTrigger(**spec.trigger_kwargs)
    if spec.trigger_type == "interval":
        return IntervalTrigger(**spec.trigger_kwargs)
    raise ValueError(f"unknown trigger type {spec.trigger_type!r}")


def start() -> None:
    """Start the background scheduler. Idempotent."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return
    _scheduler = BackgroundScheduler(timezone="UTC")
    for spec in JOBS:
        _scheduler.add_job(
            spec.func,
            trigger=_build_trigger(spec),
            id=spec.job_id,
            name=spec.name,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=60 * 30,  # 30 min slack for missed wakeups
        )
    _scheduler.start()
    log.info("scheduler started with %d jobs", len(JOBS))


def stop() -> None:
    global _scheduler
    if _scheduler is None:
        return
    try:
        _scheduler.shutdown(wait=False)
    except Exception:  # noqa: BLE001
        pass
    _scheduler = None


def jobs_status() -> dict:
    """Snapshot used by the Settings UI to show what's scheduled."""
    if _scheduler is None or not _scheduler.running:
        return {"running": False, "jobs": []}

    jobs_info = []
    for job in _scheduler.get_jobs():
        next_run: datetime | None = job.next_run_time
        jobs_info.append({
            "id": job.id,
            "name": job.name,
            "trigger": str(job.trigger),
            "next_run": next_run.astimezone(timezone.utc).isoformat() if next_run else None,
        })
    jobs_info.sort(key=lambda j: j["next_run"] or "")
    return {"running": True, "jobs": jobs_info}


def trigger_now(job_id: str) -> bool:
    """Run a specific job immediately. Returns False if it doesn't exist."""
    if _scheduler is None:
        return False
    job = _scheduler.get_job(job_id)
    if job is None:
        return False
    job.modify(next_run_time=datetime.now(timezone.utc))
    return True
