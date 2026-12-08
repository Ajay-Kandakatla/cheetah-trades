# QQQ flow — the basket and its weights

**2026-12-07** — new: `backend/orderflow/qqq_basket.py` (spec qqqflow §3.1, rev 2). Ajay's ask: *"But QQQ is based on
tech you need to look at major AI and Chip and tech related to stocks to constitute that"*. The QQQ order-flow read
(`docs/orderflow/qqq_flow_read.md`) reads the tape of the heaviest AI / chip / tech holdings of QQQ, each counted at
its real QQQ weight. This page is how that basket and those weights are built. Owner-only, display-only, UNMEASURED:
nothing (no push, alert, gate, sort, size or lane) reads it.

## Source

- `HOLDINGS_URL` = `https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/QQQ/holdings/fund?idType=ticker&interval=monthly&productType=ETF`
  — the fund's own published holdings (`percentageOfTotalNetAssets` per line).
- Headers `HOLDINGS_HEADERS` (`Accept: application/json, text/csv, */*`, `Referer: https://www.invesco.com/qqq-etf/en/about.html`),
  `HOLDINGS_TIMEOUT_SEC = 25` (the value the 12-07 probe used).
- **Why TLS impersonation.** Plain `requests` / curl got HTTP 406 five times out of five on 12-07; `curl_cffi`
  (already in `requirements.txt`) with `impersonate="chrome"` (`HOLDINGS_IMPERSONATE`) got HTTP 200 JSON, 27,086 bytes,
  as of 2026-12-04, 106 rows. House precedent: `stocktwits_client._http_get`.
- The module has ONE outside-call seam, `qqq_basket._http(url, *, headers, impersonate, timeout)`. Tests replace it
  (the test file assigns a raising refuser; the main session adds one to `tests/conftest.py`).
- Ruled out: Massive `/etf-global/v1/constituents` (403, not entitled); `api.nasdaq.com` Nasdaq-100 caps (GOOGL and
  GOOG each carry the whole company: 8.69% + 8.58% against the real 2.87% + 2.67%).

## Rows kept

`EQUITY_TYPE_CODES = ("COM", "ADR", "DRNY")` — on the 12-04 file 98 + 2 + 1 = 101 equity rows, summed weight 99.87%.
Dropped: `IFUT` (index future), `CURR`, `CURRCOL` (cash / collateral), `SYN`. A row also needs a non-empty ticker and a
finite weight > 0 (None, NaN, inf, 0, negative are dropped). Rows sort by weight, then symbol. GOOGL and GOOG stay two
lines, each with its own tape and its own weight — never merged.

## Groups (first match wins, in `GROUP_ORDER = chips, platforms, tech`)

Built at call time from the house rosters, then the EXTRA tuples. `supply_demand.sectors.SECTORS` is a list of dicts
(`s["id"]`, `s["sp_tickers"]`).

| Group | Label | House rosters | EXTRA (HIS CALL — on no house roster) |
|---|---|---|---|
| `chips` | 🔌 Chips | theme `ai_semis`; sectors `ai_chips`, `memory_hbm` | `CHIPS_EXTRA` = INTC, TXN, QCOM, ADI |
| `platforms` | 🧠 AI / platforms | sectors `ai_software`, `cloud_infra` | `PLATFORMS_EXTRA` = AAPL, GOOG, TSLA |
| `tech` | 💻 Other tech | themes `infosec`, `data_infra`, `cloud_infra`, `optical`, `ai_infra`; sector `cybersecurity` | `TECH_EXTRA` = CSCO |

NVDA is in sector `cloud_infra` too, but chips is checked first, so it is a chip. Display order is `GROUP_SHOW`
(platforms, chips, tech). A holding in no group is NOT in the basket.

## The basket

`build_basket(holdings, day, n=BASKET_N)` walks the rows by weight and keeps the first `n` that have a group
(`BASKET_N = 20`, HIS CALL). Each name's `w = weight_pct / covered_weight_pct`, so the basket weights sum to 1.
`left_out` = every un-grouped holding heavier than the lightest basket name. With `n` larger than the grouped holdings
it takes all of them and `n` / the text say how many it got.

On the 12-04 file (pinned by a test): AAPL, NVDA, MSFT, AMZN, MU, TSLA, AMD, META, GOOGL, GOOG, AVGO, CSCO, PLTR, PANW,
INTC, CRWD, TXN, AMAT, LRCX, KLAC

60.27% of QQQ · chips 9 names 21.66% · platforms 8 names 33.47% · other tech 3 names 5.14%

`left_out`: WMT 2.92, SPCX 2.68, COST 2.32, AMGN 1.25, LIN 1.16, NFLX 1.14, GILD 1.03, PEP 0.90. All 32 grouped
holdings = 66.45% of QQQ.

## As-of rule (point in time)

- `lookahead` = the file's `as_of` is after the day (only the committed snapshot can do that, on a replay of a day
  before 12-04). The text then says `NOT point in time (weights newer than the day)`; `sessions_old` is None, never
  negative; `fresh` is False.
- `fresh` = not lookahead and `as_of >= prev_market_day(day)` (a fact, no threshold). A Friday file on Monday is fresh.
- `sessions_old` = market days strictly between `as_of` and the day (`catalysts.medical.reaction` calendar; weekends
  and holidays do not count). Shown as `· {k} sessions old` when not fresh.

## Refresh cadence and fallbacks — `holdings_for(day, *, allow_fetch, today)`

1. The stored doc `_id = day` in `qqq_flow_basket`, if its `as_of <= day` → as stored.
2. ONLY when `allow_fetch` AND `day` is today (ET) AND the day's tries doc holds fewer than
   `HOLDINGS_TRIES_PER_DAY = 3` failures: ONE live GET → parse → `validate_holdings`. Accepted → stored once
   (`$setOnInsert`, never rewritten): `{_id: day, source: "live", fetched_at, as_of, n_rows, weight_sum_pct, rows}`.
   So in practice: one GET per trading day, on the first rider pass that succeeds.
3. Else the newest stored live doc with `_id < day` and `as_of <= day` → `source: "stored"`.
4. Else the committed snapshot → `source: "snapshot"` (text says `committed snapshot`).

A past day is NEVER given a live GET (a replay of 11-20 run on 12-08 must not store 12-07 weights under 11-20). Only
the cron rider passes `allow_fetch=True`; the API and every replay pass False. With no Mongo there is no GET at all
(no try budget and nowhere to store it) — the snapshot serves.

## Acceptance bounds — `validate_holdings(parsed, day, reference)`

`reference` = the newest stored live doc before the day, else the committed snapshot (101 rows, 99.87%). The first
bound that fails is the reason:

| # | Bound | Reason |
|---|---|---|
| 1 | `as_of` parses and `as_of <= day` | `as-of after the day` |
| 2 | `as_of >= reference.as_of` (when the reference is itself not after the day) | `as-of went backward` |
| 3 | `abs(n_rows − ref) <= HOLDINGS_ROWS_TOL = 5` | `rows {n} vs {ref}` |
| 4 | `abs(weight_sum_pct − ref) <= HOLDINGS_WEIGHT_TOL_PCT = 2.0` | `weight {x} vs {ref}` |

Both tolerances are mine (ops, §7 item 17 — his to change). A normal reconstitution (two names swapped, 101 rows,
99.9%) passes. A refused file, a failed GET (`fetch failed`) or an unparsable body (`unparsable`) adds one to
`{_id: "{day}|tries", n, last_why, last_at}`, stores NOTHING as live, and the day falls to step 3 / 4. The call that
refused a file sets `note = "today's file refused: {reason}"`, which is appended to the weights text.

**2026-12-07 refix.** The note no longer lives only on the call that refused. Whenever the day has no live doc,
`holdings_for` reads `last_why` back from the `{day}|tries` doc (a Mongo read, never a GET), so every later cron pass
of the day (including those past the try budget) and the API read (`allow_fetch=False`) carry the same
`today's file refused: {reason}`. `fetch failed` and `unparsable` are not a refused file and give no note; if the
last try of the day was one of those, the note is dropped. Each refusal is also logged at WARNING
(`qqq_basket: {day} holdings file refused: {reason}`).

**2026-12-07 fix (refusal note kept).** The paragraph above had a hole: a refusal on pass 1 followed by a failed GET
on pass 2 overwrote `last_why` with `fetch failed`, so passes 2–3 and the API read lost the note. A refused file now
also sets `last_refused` in the `{day}|tries` doc; a failed GET or an unparsable body updates `last_why` only and never
clears it. The note is served from `last_refused` for the rest of the day and on the API read (a tries doc written
before this fix, with no `last_refused`, falls back to `last_why` when that is a refusal reason). A later refusal of the
same day replaces the reason. Wording: `today's file refused: {reason}` when the day read is today,
`file refused: {reason}` when it is a past day. A day with no refusal carries no note. Tests:
`backend/tests/test_qqq_basket_2026_12_07.py` (the `last_refused` block at the end).

## Refreshing the committed snapshot

`backend/orderflow/data/qqq_holdings_snapshot.json` is the 12-04 Invesco JSON exactly as fetched (public holdings, no
personal data); `backend/tests/fixtures/qqq_holdings_2026_12_04.json` is the same bytes (a test pins them equal). To
refresh: fetch `HOLDINGS_URL` with `qqq_basket._http(HOLDINGS_URL, headers=HOLDINGS_HEADERS,
impersonate=HOLDINGS_IMPERSONATE, timeout=HOLDINGS_TIMEOUT_SEC)`, save the body over the snapshot, and update the test
pins (as-of, rows, weights, the default 20 and `left_out`) in `backend/tests/test_qqq_basket_2026_12_07.py` — or keep
the fixture at 12-04 and pin only the snapshot's as-of.

## Not measured / his call

- Whether the basket's tape tells QQQ's direction: UNMEASURED (the ledger grades it).
- What as-of the Invesco file carries at 09:02 ET: UNMEASURED (Monday 12-07 at 17:4x it still carried Friday).
- `BASKET_N`, the EXTRA tuples, the heavier non-tech names left out, SHOP / APP / ADBE on no roster — his call (§7).
