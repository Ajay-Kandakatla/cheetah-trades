# Antonacci tab on /sepa: wiring, switch, guards

Research. Unmeasured. No proven edge. Spec: `antonacci` build spec v2, 2026-12-24 (§3 the tab, §8 PR 3).
The paper is Zarattini & Antonacci, "A Century of Profitable Industry Trends". Its tradable ETF version earned
7.7% a year against SPY's 10.0% (2005-2024, p25). That caveat is printed on the tab in every state.
The stock half of the tab is a Pounce stock-selection adaptation, not Antonacci's original ETF strategy.

## 2026-12-25: WP-K, the wiring (PR 3, last)

**Switch.** `ANTONACCI_ON` in `backend/sepa/antonacci/constants.py` is False. It is read on every call through
`constants.antonacci_on()`. While it is off, `GET /sepa/antonacci` answers `{"state":"off"}`. It reads nothing,
and the build module is never imported. A signed-out call gets 401.

**Route.** `backend/main.py` includes `sepa.antonacci.api.router` once, right after the SEPA Short Term router. That
router has one route, `GET /sepa/antonacci`. No other route the app registers matches that path, whether an
`@app.*` route or a route in an included router, prefixes counted. `tests/test_antonacci_source_guard.py` checks this
with starlette's own path compiler, so a later catch-all such as `/sepa/{symbol}` would fail the test.

**The /sepa switch** (`frontend/src/components/SepaShortTerm.tsx` `SepaViewGate` / `SepaViewSwitch`,
`frontend/src/lib/sepaShortTerm.ts` `sepaViewOf`, `sepaViews`, `antonacciServedOn`):

| Server answers GET /sepa/antonacci | Switch | `/sepa?view=antonacci` |
|---|---|---|
| `{"state":"off"}` (the shipped value) | Strict 8/8 \| SEPA Short Term: today's DOM, byte-equal to the pre-edit golden | the strict page, as before |
| a failed read, non-2xx, 401, a non-object, no state, an empty or non-string state | same as off | the strict page |
| any other state (`ready`, or a served `error`) | Strict 8/8 \| SEPA Short Term \| Antonacci | the Antonacci tab (`AntonacciTab`, WP-J) |

- The switch reads the route once per /sepa mount. Until the answer arrives the switch is off. A deep link to
  `?view=antonacci` therefore shows the strict page for a moment, then the tab.
- A served build `error` still counts as on. The tab shows that error; it is never an empty board.
- The button label is the tab's own title (`ANTONACCI_TITLE`).
- With the switch on, the probe and the tab each make one request. The second is served from WP-I's memo.

**Guards** (`backend/tests/test_antonacci_source_guard.py`). No module in `backend/sepa/antonacci/` imports any of
these, directly, lazily inside a function, or transitively:
- a broker: `trading.*`, `alpaca*`, `ib_insync`, `ibapi`
- push or alerts: `push.*`, `*_alerts`, `notify*`, `twilio`, `pywebpush`
- a lane: `*_lane`
- account data: `fidelity`, `portfolio`
- Common Watch
- a Mongo client: `pymongo`, `motor`

The transitive check loads every imported module in a clean interpreter. The package also makes no Mongo write
call, no `load_prices(force=...)` and no file write. Every switch ships False, and the b-word appears nowhere in the
package. Each guard has a negative case, and 21 of 21 mutants were killed
(`scratchpad/antonacci/build/wpk/mut_k.py`).

**Not changed.** Strict 8/8, the GG lane, broker, risk, alert gates and push are untouched. `pages/Sepa.tsx` is
unchanged. There is no write, no cron line and no fetch.

**Rollback.** Leave `ANTONACCI_ON` False. The switch then draws today's two buttons, and nothing migrates.

## 2026-12-25: refix, the charts and the empty reason

**Chart looks** (his 12-25 list). `PatternChart` has three opt-in `CmCurve` fields: `fillTo` (shade between two
series), `dash` and `step`. When a chart sets none of them its markup is byte-identical to before. A snapshot
recorded with the old `PatternChart.tsx` pins this (`PatternChart.curveStyle_2026_12_25.snapshot.test.tsx`). The
Antonacci tiles use all three:
- the Keltner band is shaded between its two served edges;
- the Donchian 20 upper is dashed;
- every ratcheting stop is a step line, drawn only while in trend.

**Stock cards** now draw the channel's own ratcheting stop and its exits too:
- The stop is served as `channel_stop` and drawn violet. It is never red: red is SST's stop.
- The exits are tagged "▼ ch", and the served marker says `display: "channel, display only"`.
- The legend reads "channel, display only: NOT the trade stop".
- The card's stop is still SEPA Short Term's structural stop, drawn as a level.

**Unverified industries.** An industry ETF can be in trend while its map row's holdings are not verified. It is
still never a qualifying industry. The board now names it instead of saying "no industry in trend":
- The empty reason reads `in_trend_holdings_unverified`, "{n} in trend, holdings not verified".
- The Leading industries section lists those ETFs with the note, and their charts are served.
- "No industry in trend." appears only when no ETF is in trend at all.

**MCP id.** Cards and fold rows carry SST's own `pivot_set_on`, so `ant_candidate_id` is no longer null. A row
without a pivot date serves None. Nothing guesses a date.

**Scan audit.** `sepa/antonacci/build.py` is registered in `AUDITED_SHARED_CALLERS`. It deep-copies the scan
fields it keeps, and a test pins that no reply field aliases the shared scan. The bill tripwire in
`test_antonacci_fetch.py` is now a real parity test: the script's written file reads back through `sepa.bills`.
