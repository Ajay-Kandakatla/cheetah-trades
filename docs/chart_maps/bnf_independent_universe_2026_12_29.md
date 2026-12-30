# BNF independent stock universe

The BNF page previously inherited the SEPA scan's classified rows and its
institutional liquidity filter. It also showed ETFs. It now selects common
stocks and ADRs from the intersection of the stored daily price cache and
the existing instrument type reference map. Other and unknown instrument types
are counted but excluded. The reference date, completeness, cache coverage,
missing/short/stale/suspect bars and gaps are explicit. No new provider
requests, no database writes, no new cache indexes and no change to SEPA.

The existing 25-day dip and same-day volume/wick signal detector are unchanged.
Thin names are marked, not rejected. There is no minimum share price. A name
that closes outside the dip threshold after qualifying on one of the five
prior completed market sessions is displayed separately, with the date and
deviation of the most recent qualifying close. It is not a new signal and does
not flow into the common-watch signal/watch lanes. The historical backtest
still describes the old SEPA population, not this expanded unmeasured sample.

The session-keyed background memo and manual refresh pacing remain; the memo
is independent of SEPA's frequent scan generations and refreshes on session
roll, TTL expiry or explicit refresh. Each build reads stored data only, in
bounded chunks, using a shared read-only Mongo connection pool.
No trading, alert, position-size or live deployment change is involved.
