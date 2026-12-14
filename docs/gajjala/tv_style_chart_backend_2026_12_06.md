# ⇄ TV-style chart — the bars endpoint (backend, 2026-12-06)

**2026-12-06 — spec tvchart rev 2 §3.1–§3.3, WP `be-bars`.** Ajay (as relayed by the launching session): "Since we have
full night trading enabled.. Can you actually use Traderview charts please. Give me a toggle for traderview.. I will add
the indicators manually. but I want you to hook up our massive data in to trader view." This page is the backend half;
the canonical page for the chart itself is `docs/gajjala/tv_style_chart_2026_12_06.md`.

Display only: nothing here pushes, alerts, seats, gates, sorts or changes a rule, trigger, stop or track record.
**UNMEASURED** — no signal, gate or number is proposed.

## Endpoint

`GET /chart-maps/tvc/bars/{symbol}?tf=1m|5m|15m|1h|1D&before=<epoch s>` — `chart_maps/api.py`, engine
`chart_maps/tvc_bars.py`.

- Owner only (`tvc_bars.READERS = "owner"`, HIS CALL #2). `"signed_in"` opens it to every signed-in reader; any other
  value fails closed. A non-reader (another email, no email, a blank header, a direct call with the Depends object) gets
  `{"state": "owner_only", "text": OWNER_ONLY_TEXT}` and nothing is read. `reader_ok` tests `isinstance(email, str)`
  FIRST, so a Depends object never reaches `is_primary_admin`.
- `before` is a string on purpose: junk (`abc`, `0`, `-5`, `1.5`) falls back to the live window, never a 422.
- HTTP 200 for every state, never a 500; `Cache-Control: no-store`; GET only (no write route).
- The body is built in a worker thread (`asyncio.to_thread(tvc_bars.body, …)`), NaN-scrubbed (`growth.api._scrub`).

## Fetcher change (`daytrading/data.py`)

`_fetch_massive_minute(symbol, from, to, cb=None, *, multiplier=1, timespan="minute", adjusted=True)`. The defaults build
the URL and params byte-for-byte as before (`/range/1/minute/`, `adjusted: "true"`). A multiplier that is not an int ≥ 1
(a bool refused) or a timespan outside `_AGG_TIMESPANS = ("minute", "hour", "day")` is a provider failure with no GET and
no breaker strike. `load_intraday`, the day cache, `_classify_session` and `_filter_sessions` are untouched.

## Payload (`ok`)

`state, symbol, tf, bar_sec, frames, bars{t,x,o,h,l,c,v,s}, has_more, forming, view_bars, right_gap_bars, roll_hour,
tick_until, session_words, splits, basis, notes, as_of_et, refresh_sec, source, text`. Other states (`empty`, `error`,
`busy`, `bad_symbol`, `owner_only`, `off`) carry `state, symbol, tf, text` (+ `retry_sec` on `busy`).

- `t` = the bar START in real epoch seconds; `x` = the ET wall clock of the START written as-if-UTC (1D: that date's
  midnight). A bar whose `x` does not rise (the November repeated hour) is dropped and counted. Prices 4 dp, volume 2 dp.
  Bars stay START-stamped; the browser applies the display stamp.
- `basis`: `""` = no split, `null` = unknown, else `"{date}:{from}:{to}"` — the same on all five frames.
- `tick_until`: the next session edge after the last bar on the `x` scale (live intraday only, else `null`).
- History page: `view_bars 0`, `refresh_sec 0`, `tick_until null`, `forming false`.

## Frames

| key | Massive read | bar s | first view (live = this only) | history page span |
|---|---|---|---|---|
| 1m | 1 × minute | 60 | newest 240 bars | 3 calendar days |
| 5m | 5 × minute | 300 | 1 counted trade date + 🌙 | 7 calendar days |
| 15m | 15 × minute | 900 | 2 counted trade dates + 🌙 | `tf_spec(M15)["days"]` (15) |
| 1h | 60 × minute (clock hours) | 3600 | 10 counted trade dates + 🌙 | `tf_spec(H1)["days"]` (70) |
| 1D | 1 × day | 86400 | newest 126 bars | `PERIOD_DAYS["2y"]` (730) |

## Session rule

Judged on the bucket's LAST minute (start + bar − 60 s, ET): at/after 20:00 or before 04:00 → `on` (🌙 overnight); before
09:30 → `pre`; at/after that date's regular close (`alerts._closes`, 13:00 on a half day; any fault → 16:00) → `ah`; else
regular (`null`). A bar starting at/after 20:00 belongs to the NEXT calendar day's trade date. The 1h 09:00 bucket is
regular, 16:00 after-hours, 20:00 / 03:00 overnight, 04:00 pre-market. 1D bars carry no session.

## Live window + first view

- Read: `M` = today when it trades, else the market day before (house calendar `catalysts.medical.reaction`). Intraday:
  `from = add_market_days(M, −k) − 1 day` (k = the view's dates; 1 for 1m), so the view is whole even before today has a
  daytime bar. 1D: `from = add_market_days(M, −126)`. `to = today + 1`. A calendar fault → `today − span_days`.
- First view (`view_cut`): walking back from the newest bar, a trade date COUNTS once it holds a bar that is not 🌙; the
  view starts at the first bar of the k-th newest counted date. Sunday 20:05 on 5m → from Friday's first bar (Thu 20:00)
  through Sunday's 🌙 bars. A read holding only 🌙 bars → every bar served.
- A live answer serves the first view ONLY; `has_more` is true whenever a bar is served.
- History (`before`): `to = ET date of before + 1`, `from = to − 1 − k·span`, rows `t ≤ before` (the boundary bar kept for
  the seam check); up to 3 spans until a bar older than `before` exists, else `has_more: false`. Never cut to a view.

## Splits + the one-basis rule

- `drop10_tab.fetch_splits_strict(sym, today − 730 d)`, one answered check per symbol per hour; a raise → `basis null`,
  note `split_unchecked`, no retry for `RUNCHART_SPLIT_RETRY_SEC`.
- Horizon = `reaction.next_market_day(today)` (a Saturday, Sunday or holiday eve already sees the next session's split).
- The newest in-horizon split is checked: two daily reads of [E − 10 d, E − 1 d], adjusted and raw; `ratio = adj / raw`
  on the last common day; adjusted when the ratio sits nearer `from/to` than 1 (`|log(ratio/expected)| < |log ratio|` — no
  threshold). Unadjusted / unknown answers are re-checked after 55 s.
- `basis` is computed from the whole 2-year answer and that check — never from a frame's bars: checked true → its key;
  unknown → `null`; checked false → the key of the split before it when that one is already past, `""` when there is none,
  `null` otherwise. Split ROWS (and their notes) are per frame: in-horizon splits on/after the first served bar's date.

## Cache, refresh

- Key `(SYM, tf, before)`; `ok` / `empty` held 55 s live, 600 s history; `error` / `busy` never; 128 bodies max (the one
  nearest expiry goes). One gate per key: a second caller waits `RUNCHART_WAIT_SEC` (4 s) then answers `busy`
  (`retry_sec 2`). The module lock guards the dicts only, never a read.
- `refresh_sec`: 60 (`GG1M_CADENCE_SEC`) while a market day's 04:00–20:00 or the 🌙 session is open; closed (Fri 20:00 →
  Sun 20:00, a holiday) → the seconds to the next 20:00 open (e.g. Fri 20:00 → 172,800); never 0 on a live read.

## What it never does

No Mongo read or write, no day cache, no `load_intraday`, no price cache, no shared breaker (its own
`daytrading.data.new_breaker()`), no URL or key in a log line (type names only), no push / alert / gate. The licensed
TradingView library and the dormant UDF routes are not used.

## Measured 2026-12-06 (read-only probes in the live api container, spec §1.3)

| What | Result |
|---|---|
| Splits listed | ABTS 2026-12-07 22→1 · CIGL 2026-12-07 15→1 |
| `adjusted=true` already applies them the evening before | ABTS Fri 19:55 close 1.672 = 0.076 × 22; CIGL Fri 19:35 6.30 = 0.42 × 15 |
| Native 5/15/60-min bars | clock-aligned, stamped at bucket START; 60-min buckets = clock hours 04:00 … 19:00 |
| A daily bar's `t` | 00:00 ET of the session date (through 12-04; from the 12-07 bar it is 02:00 UTC = 21:00 ET the evening before — see 2026-12-13 below) |
| Volume | fractional (MU 5m 8924.64) |
| House minute cache | ABTS / CIGL 2026-12-03 cached on the OLD share count (not touched here — HIS CALL #11) |
| Cost per fetch (pass 1) | 5m × 2 sessions 86 ms / 23 KB · 15m × 10 sessions 142 ms / 62 KB · 1m × 2 sessions 149 ms / 109 KB · 1D × 2y 136 ms / 54 KB · 60m 89–346 ms |
| Pass 2 — 60-min × 70 d, MU | one provider page: 784 rows · 540 ms · 87 KB |
| Pass 2 — 60-min × 130 d, MU | 2 pages, no repeated `t`, the seam between two whole buckets, 32 bars around it equal a one-page read (n = 1 seam) |

Seen once (2026-12-07, spec tvdefault §1.7 — ONE GET each, ONE name, live api, Mon 2026-12-07 ~02:43 ET, 5m; whether the
server answered from a held body was NOT recorded, so read the times as "seen once", not as typical):

| Read (JEM, 5m) | Bars | Raw | Gzip | Time | Note |
|---|---|---|---|---|---|
| Live read | 261 | 15.5 KB | 4.2 KB | 0.20 s | `refresh_sec` 60 |
| First history page | 739 | 43.9 KB | 12.2 KB | 0.29 s | |

Raw bodies kept in the 12-07 session scratchpad (`live_jem_5m.json`, `hist_jem_5m.json`), not in the repo.

Still not measured (owed by the main session): the same reads on the other frames (1m / 15m / 1h / 1D) and on more than
one name and hour, a 24-hour name's provider-page seam, and the Monday 12-07 split proof on ABTS / CIGL. The provider
reads behind one browser read are DERIVED from this module, never counted (see
`docs/gajjala/tv_default_top_switch_2026_12_07.md`).

## Tests

`backend/tests/test_daytrading_fetch_agg_2026_12_06.py`, `backend/tests/test_tvc_bars_2026_12_06.py`,
`backend/tests/test_tvc_bars_api_2026_12_06.py`. Three mutation checks were run by hand (flip the adjusted comparison;
hand `basis_of` the frame's window; drop the "not 🌙" test in `view_cut`) — each turned its test red.

## 2026-12-13 — 1D bars dated by the stamp's UTC date

Massive moved a day aggregate's `t` at the 12-07 bar: through Fri 12-04 it was 05:00 UTC (00:00 ET); from Mon 12-07 it
is 02:00 UTC (Sun 21:00 ET, the overnight open of the trade date). `columns` took the ET date of that stamp, so every
1D bar from 12-07 was drawn one day early (Monday at Sunday) and a weekday chart showed a "not printed yet" note for a
bar that had printed. The 1D `x` is now midnight of the stamp's UTC date, which is the trade date under both stamps
(and in daylight time: 04:00 / 01:00 UTC). `t` stays the provider START. The intraday frames (1m / 5m / 15m / 1h) are
unchanged: `x` is still the ET wall clock of the START, so a 02:00 UTC 🌙 bar stays at Sun 21:00. Display only; no rule,
gate or threshold changed. Tests: `backend/tests/test_day_bar_utc_date_tvc_2026_12_13.py` (two hand mutation checks —
revert to the ET date; date intraday by UTC — each turned it red).
