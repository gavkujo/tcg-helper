"""Pricing engine.

Phase 4 components:

  * card_keys.py — canonical (set, number, grade) -> string identity used to
    index everything we know about a price track.
  * ebay.py      — sold + active listings scraper. eBay is the primary signal.
  * candles.py   — daily OHLC aggregation from sold listings.
  * signals.py   — EMA, momentum, buy/sell rating.
  * cache.py     — read/write to prices_solds and prices_actives tables.

Cross-checks (TCGPlayer / PriceCharting / 130point) and the trending-set
discovery are deferred to Phase 4.5; eBay alone is enough to light up
candles, EMAs, and watchlist signals on day one.
"""
