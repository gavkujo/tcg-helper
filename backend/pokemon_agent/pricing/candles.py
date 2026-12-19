"""OHLC aggregation from sold listings.

Bucket size is configurable so the same data can power daily candles or
weekly/biweekly candles. For typical Pokemon cards (handful of sales per
week) weekly buckets give cleaner candles; for hot cards daily works.

Output shape stays the same regardless of bucket size: list of
{time, open, high, low, close, volume} dicts, sorted ascending.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Iterable


def _parse_date(s: str) -> date | None:
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def aggregate_ohlc(rows: Iterable[dict], *, bucket_days: int = 1) -> list[dict]:
    """rows: dicts with sold_at and price_cents.

    bucket_days = 1  -> daily candles
    bucket_days = 7  -> weekly candles (Sun-anchored windows)
    bucket_days = 30 -> ~monthly candles
    """
    bucket_days = max(1, int(bucket_days))

    # ((bucket_start_date, [(sold_date, price_cents), ...])
    buckets: dict[date, list[tuple[date, int]]] = defaultdict(list)
    for r in rows:
        d = _parse_date(r.get("sold_at") or "")
        if d is None:
            continue
        try:
            p = int(r["price_cents"])
        except (KeyError, TypeError, ValueError):
            continue
        # epoch for grouping; floor to bucket start
        days_since_epoch = d.toordinal()
        bucket_start = date.fromordinal(
            days_since_epoch - (days_since_epoch % bucket_days)
        )
        buckets[bucket_start].append((d, p))

    out: list[dict] = []
    for start in sorted(buckets):
        sales = sorted(buckets[start])  # by date asc
        prices = [p for _, p in sales]
        out.append({
            "time": start.isoformat(),
            "open": prices[0] / 100,
            "high": max(prices) / 100,
            "low": min(prices) / 100,
            "close": prices[-1] / 100,
            "volume": len(prices),
        })
    return out


# Back-compat alias used elsewhere.
def aggregate_daily_ohlc(rows: Iterable[dict]) -> list[dict]:
    return aggregate_ohlc(rows, bucket_days=1)


def median_close_series(rows: Iterable[dict]) -> list[dict]:
    """Daily median price, used for the line-chart view. Less choppy than
    using the close of the daily candle when there are few sales."""
    by_day: dict[date, list[int]] = defaultdict(list)
    for r in rows:
        d = _parse_date(r.get("sold_at") or "")
        if d is None:
            continue
        try:
            by_day[d].append(int(r["price_cents"]))
        except (KeyError, TypeError, ValueError):
            continue
    out: list[dict] = []
    for d in sorted(by_day):
        ps = sorted(by_day[d])
        median = ps[len(ps) // 2]
        out.append({
            "time": d.isoformat(),
            "value": median / 100,
            "volume": len(ps),
        })
    return out


def daterange(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]
