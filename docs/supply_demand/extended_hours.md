# Extended hours on Chart Maps — pre-market and after-hours prints (2026-09-08)

Ajay, 2026-09-08 08:10 ET: *"I am not seeing premarket pricing? Can you enable pre market
pricing and let me scan premarket hours please? To see the latest results in Chart maps
based on the pre market pricing … Also after hours."* Then, with ORCL: *"showing last
closed but I would like it to show real time premarket and Extended hours trading info as
well in all the chart maps."* The ticker page already read **$166.73 · Pre-Market** while
the Support tile's `now` line sat on the **$158.78** close.

## What was wrong

- `sepa/prices.with_today_bar` (the one overlay every chart and zone read uses) rejected the
  pre-market snapshot because the day aggregate is all zeros until 09:30 — the frame ended on
  yesterday's close. After 16:00 the day bar froze at the close; after the 16:30 fast-scan the
  frame already held today, so the after-hours print was never read either.
- `supply_demand/zone_edge` (the Breaking / near-demand minute pass) refused outside
  09:31–16:00 ET, so the 🚀 Breaking board and the 🔔 near-demand rows were yesterday's pass
  until the open.
- Every board tab's `now` line was the scan row's `last_price` — the previous close.

## The rule

**One print, three readers, one clock.** The print is Massive's `last_trade_price` +
`last_trade_ts_ms` (the field the demand boards' room gate already read); the clock is the
ET wall clock: pre-market 04:00–09:30, RTH 09:30–16:00, after-hours 16:00–20:00, else closed
(`prices.trade_session`; `zone_edge.session_state` adds the holiday calendar).

1. **Price overlay** (`prices.with_today_bar`, `extended_print`):
   - pre-market (day OHLC zero, print stamped today ≥ 04:00) → a synthetic **gap bar**:
     open = yesterday's close, close = the print, high/low the span, volume 0,
     `info.source="premarket"` (IONS 2026-09-08 −10%: the first cut's flat o=h=l=c tick was
     invisible beside the close — "Maps are not accurate"). The snapshot carries no pre-market
     high/low, so the span is the honest extent of what is known; the bar is flagged
     `s: "pre"` (`board._tag_live_bar`) and PatternChart shades it like the intraday frames'
     extended-hours bars (`ah` for an after-hours-carried close);
   - after-hours (print stamped today ≥ 16:00) → the day bar's close = print, high/low
     widened — appended when the frame ends yesterday, `adjusted` in the returned copy when
     the frame already holds today (`info.adjusted`, `info.appended` False);
   - `info.session` names the print's session; prints from another day, before 04:00,
     after 20:00 or on a weekend change nothing. The cache is never written.
   - Readers: `chart_maps.support._overlay_today` (adjusted counts as live; the closed
     frame the caller keeps is the original), `price_zones.for_symbol` (adjusted prices the
     verdict), `chart_maps.board.bars_for` (tiles draw the pre-market bar).
2. **Minute pass** (`zone_edge`): `SESSION_OPEN/CLOSE` 04:00–20:00 ET on trading days;
   `PUSH_OPEN/CLOSE` 09:31–16:00 (`push_window`). `check_once` forces `push=False`
   outside the push window and records `push_window` + `session`; no state row is written
   for a suppressed push, so the first RTH pass can still fire it. Crontab
   `* 4-19 * * 1-5`; the zone-store warm moved from 9:20 to **04:05 ET** so the first
   pre-market pass has bands to read (closed bars only — same data either hour). Paper lane
   unaffected (it gates on the broker clock).
3. **Boards** (`chart_maps.board.attach_live_now`, end of `board()` for EVERY tab): one
   `bulk_live_prices` call for the shown tiles; each tile's `now`-toned line moves to the
   live print and is tagged `now · pre` / `now · AH` when the print is stamped today outside
   RTH (`now_label`); the Breaking tile's line is `LAST · PRE` / `LAST · AH` (`last_label`).
   A tile with no now line (demand / VCP boards) gets one only for an extended-hours print
   (the flat pre-market bar is invisible; in RTH the candle is the marker). The Support tab
   route applies the same overlay to its one tile.
   Tiles record `live_price` / `live_session`; the board records `tape_session`
   (`premarket|rth|afterhours|closed` — NOT `session`, which the 0DTE tab already uses for
   its chain-liveness block).
4. **Page**: one `cm-note` under any board read outside RTH (`sessionNoteText`) and the
   Breaking pass line names the tape (`breakingPassText`); both state the push window.

**Phone pushes (revised the same afternoon).** The first cut kept pushes RTH-only (thin tape).
Ajay, 08:50 ET: *"Make phone push also pre and post market"* — `PUSH_OPEN/CLOSE` are now
04:00–20:00 too, the same gates apply (2 touches, cap ≥ $1B, ≥ 5% room, once per band/day),
and an extended-hours print is tagged `pre-mkt` / `after-hrs` at the end of the push body
(`tape_tag`) so a 5am title is never read as a session print. `push_window` stays a separate
gate so the two windows can be split again by editing two constants. Quiet hours were checked:
off on both of his devices, so early pushes deliver. The 5-minute `zone_bounce_alert` /
`demand_alerts` crons keep their RTH windows — a bounce needs a session low; near-demand
arrivals already push from the minute pass.

## Where it shows

- Chart Maps, every tab: `now · pre` / `now · AH` on the tiles, the note under the tab bar.
- 🚀 Breaking: the pass line reads "pre-market pass as of 08:20 ET · thin tape, no phone
  pushes outside regular hours"; tiles say `LAST · PRE`.
- ℹ️ Rules ▸ Zone alerts: "pass every minute 04:00–20:00 ET incl. pre-market and
  after-hours; phone pushes 04:00–20:00 ET".

## Tests

`backend/tests/test_prices_today_bar.py` (pre-market synthetic bar; after-hours extends the
appended bar and adjusts a frame that already holds today; NEGATIVE stale / off-session /
weekend / unpriced / unstamped prints; the session clock; the support + zones readers),
`test_zone_edge.py` (pass window, push window, session tag, a pre-market pass lists and
tracks but never pushes, constants, crontab hours), `test_chart_maps.py`
(`attach_live_now` moves/tags per tile, runs at the end of `board()`; `last_label`),
`test_alert_status.py` (16:01 is a live pass, 20:01 is not); frontend
`chartMaps.test.ts` (`breakingPassText` tape wording, `sessionNoteText`), `ChartMaps.test.tsx`
(note on a non-Breaking tab; NEGATIVE none in RTH), contract "Chart Maps names the
extended-hours tape under every board (2026-09-08)".

## Half days end at 13:00 ET (2026-12-24)

On 2026-12-24 at 15:40 ET the strip said "Market open" and the 15:45 reminder pinged
"Market closes in 15 min", 2 h 45 after the 13:00 early close. The fix, and nothing else:

- **One reader, no new list.** `market_hours/session_hours.py` answers `is_half_day`,
  `regular_close` (reuses `catalysts.medical.reaction.rth_close_time`), `extended_close`
  (`HALF_DAY_EXT_CLOSE` 17:00, pinned equal to `gajjala/alerts.HALF_DAY_AH_CLOSE`; else
  `daytrading.data.ET_AFTERHOURS_CLOSE`) and `session_minutes` (390 / 210). The dates stay in
  `supply_demand.timeframes.HALF_DAYS`.
- **`timeframes.live_state`**: on a half day `rth` → `afterhours` from 13:00, `closed` from
  17:00. `supply_watch` tags its text "AH" from 13:00 (when and what it pushes is unchanged);
  `promo_live` fills `ah_pct` from 13:00.
- **`prices.trade_session`**: the same two steps; the calendar is read only at or after 13:00
  (it runs per row over the whole market), a calendar fault logs a warning and gives ordinary
  hours. It still does NOT apply the full-holiday calendar — callers do. From 13:00 on a half
  day the day bar counts as complete and the after-hours print extends it, as after 16:00 on a
  full day. `gajjala/scanner.pass_tape_session` and `momentum_burst.burst_session` give the
  same answers as before (they already cut the half day). `key_levels._is_after_hours_print`
  now reads a 13:00–13:04 print as after hours, as a 16:00–16:04 print already reads on a full
  day.
- **Reminder**: the 15:45 close ping is silent after 13:00 on a half day; `close-early`
  (12:45 ET, half days only, "Early close today, 13:00 ET.") is the half-day close ping — its
  cron line is his call. `_now_et` uses `America/New_York`, not a fixed −5 h.
- `daytrading.data._classify_session` (the stored minute-bar tag) is unchanged.
- **2027-12-23 is NOT a half day (removed 2026-12-24, his word).** The NYSE page
  (https://www.nyse.com/trade/hours-calendars, read 2026-12-24) lists one 2027 early close,
  Friday 2027-11-26 (1:00 p.m., the day after Thanksgiving); Christmas is observed Friday
  2027-12-24, a full closure; no December 2027 early close is listed. Removed from
  `HALF_DAYS`, `frontend/src/lib/marketCalendar.generated.ts` regenerated.
- Tests: `backend/tests/test_half_day_clocks_2026_12_24.py`.

## Same-day close-outs follow the exchange close (2026-12-24)

His words: "correct exchange-based close-outs". Every same-day flatten and entry cut-off on an
order path now keeps its minutes before the exchange close, through one helper,
`market_hours.session_hours.before_close(day, full_day_time)` (a full day returns the constant
itself; a calendar fault logs a warning and reads ordinary hours). No constant moved, no lane
switched on or off.

| Path | Full day | Half day |
|---|---|---|
| `zone_edge_entry` quick_bounce same-day flatten (`qb_eod_flatten_et`) | 15:55 | 12:55 |
| `zone_edge_entry` / `catalyst_entry` / `options_lane` last new entry (`last_entry_et`) | 15:45 | 12:45 |
| `zero_dte_lane` flatten (`flatten_et`) | 15:45 | 12:45 |
| `zero_dte_lane` last new entry (`last_entry_et`) | 14:30 | 11:30 |
| `broker_sim.clock` is_open | until 16:00 | until 13:00 |
| `demand_reentry._session_fraction` (RVOL pace, today's-bar split, `index_zones._bar_closed`) | /390 | /210 |

Already on the exchange close before this: the 🚩 Gajjala lane (`cutoff_et` / `flatten_et`),
`auto_entry` volume pace, `sepa.live_gate.session_fraction`. The engine's flatten queue and
`exit_engine` read the broker clock (Alpaca knows half days), no hard-coded time.

Found and NOT changed (no order, flatten or sizing): push / alert windows
(`demand_alerts`, `zone_bounce_alerts`, `bounce_room`, `zone_edge` push window, `sepa/alerts`
9:30-16:00 with a fixed −4 h offset, `portfolio/alerts`), board / label clocks
(`session_board`, `flow`, `portfolio/supply_watch`, `sepa/earnings_watch` AMC), rules text
(`rules_info` "15:55", the lanes' `rules_list` / status `last_entry_et` / `flatten_et` strings,
which still print the full-day times), and `trading/autopsy.session_frac` (post-trade tags,
390-minute day). `momentum_burst.session_frac` already returns None on a half day.

Tests: `backend/tests/test_halfday_closeouts_2026_12_24.py` (every 2026-2027 full day pinned to
the base behaviour, every minute for the 0DTE window and the session fraction).
