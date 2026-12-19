"""EMAs, momentum, simple buy/sell rating.

We treat each card_key like a tiny stock. Signals are computed off daily
close prices from the candle series.
"""
from __future__ import annotations

from typing import Literal


def ema(values: list[float], period: int) -> list[float | None]:
    """Standard EMA. First `period - 1` values are None (warm-up)."""
    if not values or period <= 1:
        return [None] * len(values)
    alpha = 2.0 / (period + 1)
    out: list[float | None] = []
    seed = sum(values[:period]) / period if len(values) >= period else None
    prev: float | None = None
    for i, v in enumerate(values):
        if i < period - 1:
            out.append(None)
            continue
        if i == period - 1:
            prev = seed
            out.append(seed)
            continue
        prev = v * alpha + (prev or v) * (1 - alpha)
        out.append(prev)
    return out


Signal = Literal[
    "strong_buy", "buy", "neutral", "sell", "strong_sell", "no_data",
]


def signal_for(closes: list[float]) -> dict:
    """Compute a single signal label and supporting numbers for the latest
    bar. Returns a dict so callers can show the breakdown in the UI."""
    if len(closes) < 7:
        return {"signal": "no_data", "ema7": None, "ema21": None, "ema50": None,
                "delta_7d_pct": None, "spread_7_50_pct": None}

    ema7 = ema(closes, 7)
    ema21 = ema(closes, 21)
    ema50 = ema(closes, 50)

    last = closes[-1]
    e7 = ema7[-1]
    e21 = ema21[-1]
    e50 = ema50[-1]

    # 7-day return (last vs ~7 bars ago)
    base = closes[-8] if len(closes) >= 8 else closes[0]
    delta_7d_pct = (last - base) / base * 100 if base else None

    # spread: short EMA vs long EMA — > 0 means uptrend
    spread_pct = None
    if e7 is not None and e50 is not None and e50:
        spread_pct = (e7 - e50) / e50 * 100

    # Categorisation. Tunable; chosen for "card market" volatility (wider
    # bands than equities).
    if spread_pct is None:
        sig: Signal = "neutral"
    elif spread_pct > 8:
        sig = "strong_buy"
    elif spread_pct > 3:
        sig = "buy"
    elif spread_pct < -8:
        sig = "strong_sell"
    elif spread_pct < -3:
        sig = "sell"
    else:
        sig = "neutral"

    return {
        "signal": sig,
        "ema7": round(e7, 2) if e7 is not None else None,
        "ema21": round(e21, 2) if e21 is not None else None,
        "ema50": round(e50, 2) if e50 is not None else None,
        "delta_7d_pct": round(delta_7d_pct, 2) if delta_7d_pct is not None else None,
        "spread_7_50_pct": round(spread_pct, 2) if spread_pct is not None else None,
    }


def attach_emas(candles: list[dict]) -> list[dict]:
    """Add ema7 / ema21 / ema50 onto each candle dict for chart overlays."""
    closes = [c["close"] for c in candles]
    e7 = ema(closes, 7)
    e21 = ema(closes, 21)
    e50 = ema(closes, 50)
    for i, c in enumerate(candles):
        c["ema7"] = round(e7[i], 2) if e7[i] is not None else None
        c["ema21"] = round(e21[i], 2) if e21[i] is not None else None
        c["ema50"] = round(e50[i], 2) if e50[i] is not None else None
    return candles
