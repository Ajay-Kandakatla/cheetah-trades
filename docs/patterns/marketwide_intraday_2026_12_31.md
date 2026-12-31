# Intraday Patterns — market-wide discovery

Owner: Screeners → Day Trading → Intraday Patterns. Three sub-tabs: Horizontal
Fade, Intraday VCP, Reversal Squeeze. Scan all stocks starts one independent
background process over the complete Massive common-stock/ADRC reference map;
no market-cap, price, gap, relative volume, session volume, float, SEPA, sector,
watchlist, or Gajjala-listed-name eligibility. ETFs and other non-stock
instruments are excluded by the existing STOCK_TYPES classification.

Reuse the existing closed 5m/15m Gajjala geometry; the 1m frame is display only.
Read the reversal with float_binding=False in this independent scan only. The
existing default and all Gajjala callers remain float-bound. Do not apply K11
(the minimum session-volume eligibility) to discovery. Pattern-internal dry
volume, EMA, contractions, reversal shape, trigger and invalidation rules remain
unchanged. A geometry breakout is not a Gajjala A+ entry. No trading, alerts,
broker, websocket, or cron changes.

Each manual scan uses a single cutoff and reports attempted, missing prior,
missing bars and failed counts. Existing prior-day cache and minute provider
are reused, with four concurrent workers; no second stream. This can take
minutes, especially on cold cache, and is deliberately not advertised as a
real-time alert service. Each row shows its closed-bar stamp, price, volume,
risk, pattern criteria; chart expansion retrieves persisted 1m, 5m and 15m
bars, existing EMA 9/21 plus EMA50, volume, trigger and invalidation. No
production full-universe latency or strategy expectancy has been measured.
A later event-driven service should be gated by load and freshness tests.
