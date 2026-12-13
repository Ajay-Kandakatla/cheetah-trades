# 🇸🇪 Qullamaggie — Chart Maps tab (2026-12-13)

🔴 **Outside Gajjala.** It adds a decision GG never makes (multi-day breakout holds and EP gaps on mid / large caps).
Display only: no push, no alert, no gate, no Auto-Pilot lane, no sizing, no order. **NOT MEASURED** until the frozen
study's json exists (`backend/scripts/qullamaggie_measured.json`, written by `scripts/qullamaggie_study.py render`;
prereg `docs/research/qullamaggie_2026_12_13_prereg.md`). The deploy waits on that json and his word.

Spec: qulla revision 2 (session scratchpad `qulla/spec.md`), work package WP-3. Research report:
`reports/Qullamaggie setups scanners and watchlist.md`.

## The asks, verbatim

Ajay 2026-12-13, relayed by the workflow task text (not typed into the building session — spec §7 HIS CALL #1):

> "https://www.youtube.com/watch?v=HcvYyQx2rfQ Once done can you implement Quallmaggies strategy please"

> "I need his setup with scanners and watch list and find stocks like he does and find other pages where his
> strategies are mentioned"

The video is a secondary explainer (Trading Notes, 2026-12-11), not his; it changes no rule. Every number traces to his
own pages through the report.

## His answers on 2026-12-13 (spec §7)

| § 7 | his answer | in code |
|---|---|---|
| #1 setups | "Breakouts + EPs + 5-day" — all three lists | the three gainer scans + watchlist, the EP pass, the 5-day lists |
| #4 rank cut | top 2% | `QR.TOP_PCT = 2.0` |
| #5 / #7 floors | "Viewer: $10–20M / 5–6%" (what he tells most viewers), the lower edge | `QR.DVOL_MIN = 10_000_000`, `QR.ADR_MIN_PCT = 5.0`, each tagged "HIS PICK 2026-12-13: viewer range $10–20M / 5–6%, lower edge" — a flip to $20M / 6% is one constant each |
| every other item | "Use proposed defaults" | built with the spec's proposed default; each stays HIS CALL (list below) |

## What each section is

| landing section | what it lists | engine |
|---|---|---|
| banner | QQQ (his "NASDAQ") 10-day above 20-day, both rising over 1 bar — green when true, amber otherwise. A banner, never a hide. | `qulla_setup.market_state` |
| Watchlist | every listed name whose breakout read has both must-haves (prior move + base); a `PatternChart` tile with his 10 / 20 / 50 SMA, the base band, PIVOT and 1 ADR lines; five rule chips; flag chips; a closed `▸ His plan` fold | `qulla_setup.setup_read` on the SAME store frame |
| 1M / 3M / 6M | his gainer scans: close ÷ lowest low of the last 22 / 67 / 126 sessions, ranked across the universe, top 2%, then the floors | `qulla_setup.rank_lists` (the ONE rank — the study imports it) |
| EP | premarket gappers of 10%+ with a print dated today in the premarket session; at 10:00 the first-20-minute pace against the 20-session average day | `qulla_setup.ep_pre_read`, `ep_pace_read` |
| 5d ↑ / 5d ↓ | 5-day gainers (his parabolic short list — this app does not short) and losers (his parabolic reversal list), top 50 each after the base floors | `qulla_setup.five_day` |

The ⓘ fold (`StudyNote`, closed) carries the honesty line, the display-only line, every rule line with its tag and
source link, the measured lines, the data lines (incl. "Ranked across N US common stocks and ADRs (every age, our daily
store) — his TC2000 ranks his own list.") and **Sources** — the report's catalogue (`QR.SOURCES`), the served answer to
"find other pages where his strategies are mentioned".

## Every rule → tag → source

Tags: **STATED** (his blog / FAQ) · **STATED-T** (his words via the auto-caption transcript) · **SECONDARY** (interview
notes, the book second-hand, the AI scan summary) · **VENDOR** · **INFERRED** (ours — a labelled parameter) ·
**ENGINEERING** (storage / transport, never a rule). The served `rules` lines are built from `chart_maps/qulla_rules.py`
at call time; the numbers below are that file's today.

| rule | number | tag | report |
|---|---|---|---|
| ADR% = 100 × (mean high/low over 20 sessions − 1), today included | 20 | STATED (FAQ) | :39, :93-94 |
| gain = close ÷ lowest low of the last 22 / 67 / 126 sessions − 1, ranked across the universe | 22 / 67 / 126 | STATED-T (rank base INFERRED) | :37, :97 |
| rank cut | top 2% (HIS PICK) | STATED | :37, :98-99 |
| at most 50 names a scan — shown all, "more than his 50" | 50 | STATED-T | :37, :100 |
| $-volume floor | $10M (HIS PICK, viewer range lower edge) | STATED-T | :39, :102 |
| $-volume window | 20 sessions | INFERRED — HIS CALL #6 | :103 |
| ADR floor | 5% (HIS PICK, viewer range lower edge) | STATED-T | :39, :104 |
| price floor (after the rank) | $1 (`SUB_DOLLAR_LINE`) | SECONDARY — HIS CALL #8 | :41, :105 |
| universe | every US common stock + ADR in our store, every age; ETFs out | INFERRED — HIS CALL #9 | — |
| prior move | ≥ 30%, peak inside the last 67 sessions, made in ≤ 20 sessions | STATED (length INFERRED) — #12 | :15, :107 |
| base | 10–42 sessions since that peak | STATED — #13 | :15, :108 |
| higher lows | ≥ 2 rising confirmed swing lows (house 3-bar swings) | INFERRED — #14 | :109 |
| tightening | last third of the base ranges less than the first third | INFERRED — #15 | :109 |
| surfing | close within 1 × ADR of a 10- or 20-day SMA that rose over the last bar | INFERRED — #16 | :109 |
| rating | must-haves = prior move + base; "rules met n/5" (a count, not his ★) | INFERRED — #17 | — |
| volume dry-up | last 5 sessions ≤ 0.5 × the 5 before — shown, never rated | VENDOR — #18 | :43, :111 |
| skip: earnings | within 3 ET calendar days, counted from the NEXT session | STATED-T — #20 | :17, :113 |
| skip: extended | up more than 1 × ADR on the day (exactly 1 × is not) | STATED-T — #21 | :17, :112 |
| trigger | ORH of the first 1 / 5 / 60-min candle (plan text) | STATED | :15, :114 |
| trigger ladder | gap → 1-min; < 9:35 → 5-min; 9:35–10:00 → 9:30–9:59 high; later → pivot (plan text) | SECONDARY (CWT) | :15, :115 |
| stop | the day's low; skip if > 1.0 × ADR (breakout), > 1.5 × ADR (EP) | STATED — #22 | :17, :21, :117-118 |
| partial / trail | 1/3–1/2 after 3–5 days, stop to breakeven; first close under the 10- or 20-day | STATED — #23 / #24 | :33, :125-126 |
| risk | 0.3–0.5% (words only; nothing is sized) | STATED (FAQ) — #39 | :29, :120 |
| market | NASDAQ (QQQ) 10 SMA > 20 SMA, both rising | STATED-T (QQQ INFERRED) — #19 | :49, :95-96 |
| EP | gap ≥ 10%, whole average day in the first 20 min, 1-min ORH, LOD ≤ 1.5 × ADR; no other floor | STATED — #26 / #27 | :21, :41, :129-133 |
| EP average-volume window / prior-EP lookback | 20 / 90 sessions | INFERRED — #26 / #28 | :132 |
| 5-day base floors | $1, 40k shares, $1.5M, ADR 2.2% | SECONDARY — #30 | :41, :105 |
| parabolic | 3+ up days; large caps +50%+, small +300%+; split at $2B (ours) | STATED (split INFERRED) — #30 | :25, :135-138 |
| long side | down 50%+ in days | STATED | :25, :138 |

## The store (`qulla_daily`, chart_maps/qulla_store.py — WP-2)

- What it holds: one doc per session, every US common stock / ADR (`QR.STORE_TYPES` = CS, ADRC) plus QQQ, from ONE
  Massive grouped-daily call per session (adjusted, no OTC — the study's params). Window = `store_sessions()` market
  days, derived at call time (179 today: the 130-bar tile plus its 50-day warm-up is the longest read).
- Calls a night: 1 grouped call + ≤ 15 type pages + ≤ 5 split pages. **The first night seeds the window: ~179 grouped
  calls** (after 21:05, outside RTH). A failed day is listed `missing`, never a partial doc; the next night resumes.
- Splits: the grouped bars are adjusted as of the fetch day; each doc carries `fetched_on`, and the read divides the
  prices (multiplies the volume) by the splits executed after it. The as-of column is kept raw — **the printed close
  is what meets the $1 floor**. A missed split looks like a huge one-day move → `FAL._suspect` holds the name (counted,
  named, never listed).
- Old seeded days use today's type map (a name delisted since is simply absent — fine for a live list, never for a
  measure); a rename inside the window reads `short`, not stitched.
- **Why not the house scan universe:** the scan ranks ~1,815 names (2026-12-11), skips names with < 220 bars or no
  cached research, so nothing under ~1 year is in it (his IPO-under-a-year scan, report :41 / :106), and no study can
  rebuild its membership point-in-time. The store ranks every age (5,665 CS + ADRC on 2026-12-11). The shared scan
  parse is read once a night for company names and (EP) fundamentals only — never the rank universe.

## The writer (`chart_maps/qulla_scan.py`) and the reader (`chart_maps/qulla_tab.py`)

- **Cron writes, the GET reads.** `qulla_scan` is the only writer; `qulla_tab.served()` reads `qulla_scan` and
  `qulla_ep` and nothing else (never `qulla_daily`, never the store module, never the shared scan parse); it never
  raises (any exception → `status "error"`, a scrubbed reason).
- Collections: `qulla_scan` (`_id` = the as-of close ISO; replace_one upsert; `tiles` $unset on every doc but the
  newest `QR.TILE_KEEP` = 10 — the rows stay as a forward record) · `qulla_ep` (`_id` = the ET trading date;
  `pre` and `pace` sub-docs; a re-run of `ep-pre` clears that day's `pace`).
- Read order per name: short (< `QR.SHORT_MIN_BARS` = 23 bars) → stale (no bar on the as-of day; a NaN close counts as
  no bar) → suspect → ok.
- Tiles are built from the SAME frame the rules read (`board._frame_to_bars` + `board._ma_curves(specs=QR.TILE_MA_SPECS)`):
  no `bars_for`, no `load_prices`, no fetch. `board._ma_series` / `_ma_curves` gained a `specs` keyword; `None` (every
  other caller) is the house 9 EMA / 20 SMA / 200 SMA, byte-identical.
- `--dry-run` = no Mongo write of any collection; the fetches the pass needs are still made and printed. Without
  `--store-dir` a dry nightly reads the Mongo store and keeps what it fetches in memory; with `--store-dir` the store
  is that directory. `ep-pace` uses the dry minute loader (`_fetch_massive_minute` + `_filter_sessions`) — no cache
  write on any day, so `--now` replays write nothing either.
- Exit 0 ok · 2 refused (window) · 1 failed (e.g. the as-of store doc missing after the update → no scan doc).

### Cron (main session installs; `backend/crontab` is host-mounted — HIS CALL #31)

```text
5   21 * * 1-5  /usr/local/bin/python -m market_hours.gate chart_maps.qulla_scan nightly
20  9  * * 1-5  /usr/local/bin/python -m market_hours.gate chart_maps.qulla_scan ep-pre
0   10 * * 1-5  /usr/local/bin/python -m market_hours.gate chart_maps.qulla_scan ep-pace
```

**As-of rule.** `KL.levels_session` is today until `KL.ROLL_AT` (20:00 ET), else the next market day; the nightly
reads the close before that session. A nightly before 20:00 on a market day would read the PRIOR close, so the pass
refuses (exit 2) unless `--now` is given; the cron runs at 21:05 (after the 20:15 GG nightly and the 20:30 research
guard). At 21:05 Friday the session is Monday, so an earnings date counts its days from Monday: Mon = 0, Thu = 3 (both
flagged), next Fri = 4 (not). `ep-pre` runs 04:00–09:30 ET only (one snapshot call); `ep-pace` from 09:30 + 20 min to
16:00 ET (≤ one minute fetch per premarket row — work during RTH, HIS CALL #26). The tab shows the scan doc of the
expected close, else the newest older one marked stale; the EP doc of today on a market day, else the newest one on or
before today (its date printed).

## The payload (GET `/chart-maps/qullamaggie`)

```text
status "ready"|"empty"|"error" · reason? · tab "qullamaggie" · label "🇸🇪 Qullamaggie" · display_only true
headline · verdict {"breakout": {"word","lines"[]}, "ep": {...}} | null
as_of · expected_as_of · stale · built_at (ET iso) · ep_date · ep_pass "pre"|"pace"|null · ep_empty str|null
market {symbol, as_of, close, sma_fast, sma_slow, above, rising_fast, rising_slow, momentum, line, tag} | null
lists [ {key, label, lookback, top_pct, ranked, count, over_cap, cap, over_cap_line|null,
         filtered{price, unknown, dollar_vol, adr}, candidates, rows[ListRow], empty} ×3 ]
watchlist {count, rules_total, rows[WatchRow], tiles[CmTile], tile_cap, empty}
p5 {gainers: {label, count, filtered{price, unknown, shares, dollar_vol, adr}, cap_unknown, rows[P5Row], empty}, losers}
ep {date, pass, built_at, all_gappers, count, filtered{no_print, type, price, no_bars}, rows[EpRow], empty} | null
counts {universe, read, short, stale, suspect, type_unknown}
store {sessions, from, to, missing[], types_complete, splits_complete}
thresholds {QR.thresholds()} · built_under {the doc's thresholds}
lines {honesty, display_only, rules[{text, tag, url}], sources[QR.SOURCES], data[str], measured[str]}
unread [{symbol, state, reason}]
```

- `ListRow {symbol, name, close (printed), gain_pct, rank_pct, adr_pct, dollar_vol, in_lists[], rules_met, must}`
- `WatchRow {symbol, name, as_of, close, rules_met, rules{leg, base, higher_lows, tightening, surfing — each {ok, …, tag,
  url}}, vol_dry{ratio, met, tag "VENDOR"}, pivot, base_low, depth_pct, adr_pct, sma10, sma20, sma50, ceiling,
  stop_floor, earnings{date, days_to, soon}|null, flags[earnings_soon|extended_last], plan[{text, tag, url}], in_lists[]}`
- `P5Row {symbol, name, close, g5_pct, streak, streak_move_pct, cap, size_met, drop_met, tags[]}` — caps from the weekly
  shares cache (`promo_circuit.market_caps_for(cap=0)`: no provider call); unknown = `cap` null, `size_met` null,
  counted in `cap_unknown`.
- `EpRow {symbol, name, gap_pct, last, prev_close, last_trade_et, pm_shares, adv_shares, pm_vol_x, pace_x,
  pace_minutes, full_by, adr_pct, stop_cap_pct, stop_floor, dollar_vol, g3_pct, g6_pct, prior_gaps[], sales_yoy_pct,
  sales_read ("not on file"|"comparable"|the house reason), catalyst{kind, date, text, url}|null, catalyst_count,
  earnings_today, plan[]}` — the catalyst is the first on-file item in [prior session, today] (our cache only — "nothing
  on file" is not "no news").
- Measured verdict: parsed field by field from the study json (§3.10 keys); absent → "NOT MEASURED yet"; any damaged
  field → "The measured study is not available." Words EDGE / LEAD / NULL / INVERTED / TOO_SMALL only.

**Review fixes 2026-12-13.** (1) A TOO_SMALL family carries null CIs (fewer weeks than the CI needs) and may carry null
means: it now prints `"<family>: TOO_SMALL — n trades of N candidates, W weeks, S names."` (+ its flags) and no number,
instead of turning the whole block into "not available" — so one TOO_SMALL family no longer hides the other family's
word. A null CI on EDGE / LEAD / NULL / INVERTED is still damaged; the counts stay strictly parsed. (2) The EP plan's
catalyst line is our cache's text: tagged ENGINEERING with no source (was STATED + `ep_post`). (3) `ep_empty`: served
only when `ep` is null — "No premarket EP pass yet for <today>." on a market day, "No premarket EP pass on file."
otherwise; the FE prints it in the EP section. (4) The FE list and 5-day headers read `built_under` per key over
`thresholds` (the server's `_thr(scan)` reads the same way), so a floor flip never relabels counts taken under the old
floors before the next 21:05 nightly; the EP header keeps `thresholds` (the EP doc stores no floors — it is built by its
own premarket pass).

### FE section map (WP-4)

| payload | FE |
|---|---|
| `headline`, `market.line` (green on `momentum`), `as_of` (+ stale chip) | the one landing row |
| `lines.*` | the ⓘ `StudyNote` fold, closed |
| `watchlist.count`, `lists[i].count`, `ep.count`, `p5.*.count` | the section switch `Watchlist · 1M · 3M · 6M · EP · 5d ↑ · 5d ↓` (default Watchlist) |
| `watchlist.tiles` | `<PatternChart tile>` cards, served order |
| `lists[i]` | header from `ranked` / `filtered` / `thresholds` + `over_cap_line`; table in served order |
| `ep` | "as of HH:MM ET (pre|pace)" + table; plan in a fold |
| `p5` | two tables with the served labels; "n without a cached cap" from `cap_unknown` |

Fixture: `backend/tests/fixtures/qulla_served_2026_12_13.json` = `served()` over docs written by the real writer from
synthetic inputs at his real thresholds (rewrite with `QULLA_FIXTURE_WRITE=1`); the FE fixture test renders it.

## Still HIS CALL (built with the proposed default — spec §7)

#2 tab slot (after 🇯🇵 BNF) · #3 label · #6 $-volume window 20 · #8 $1 price floor · #9 rank universe (every CS / ADRC,
every age, rank before the $1 floor, a name short of a lookback left out of that list) · #10 the `qulla_daily` store
(~179 calls the first night) · #11 show all over 50 · #12 prior move ≥ 30% in ≤ 20 sessions inside 67 · #13 base 10–42
· #14 higher lows ≥ 2 on 3-bar swings · #15 tightening by thirds · #16 surfing within 1 × ADR of a rising 10 / 20 · #17
"rules met n/5", order rules met → fewer flags → tighter → symbol · #18 volume dry-up info only · #19 QQQ banner only ·
#20 earnings 3 ET calendar days from the next session · #21 1 × ADR ceiling · #22 EP stop cap 1.5 × ADR · #23 / #24
partial / trail words · #26 EP pace 20 min, ADV 20, passes 09:20 + 10:00 (10:00 = RTH fetches) · #27 EP price floor
only · #28 prior-EP lookback 90 · #29 sales YoY info only · #30 5-day base floors and the $2B split · #31 cron times and
his install · #32 tiles: 130 bars, 10 SMA sky / 20 mint / 50 amber, kept on the newest 10 docs · #39 risk % in words ·
#40 nightly refresh (he refreshes weekly). Study items #33–#38, #41 live in the prereg.

Also his call (review 2026-12-13, spec-conformant as built): **the suspect hold.** A name whose close moves ≥ 5× or
≤ 0.2× in one session (`fallen_tab._suspect` over the last `KL.YEAR_BARS`, ratio `sepa.prices._SCALE_GLITCH_RATIO` = 5) reads `suspect` and is kept off
every list — the 5-day parabolic lists included — for as long as that day sits in the store window (~179 sessions).
The study applies no such hold, so the parity check (V7) will show those names as mismatches. Keep, shorten, or drop.

## Tests

- `backend/tests/test_qulla_scan_2026_12_13.py` — S1–S10 (counts add up, raw close at the price floor, the young
  listing, over 50, watch order, earnings from the next session, extended at exactly 1 × ADR, 5-day lists and the one
  caps read, tiles with every frame loader raising, refusals, dry runs with and without `--store-dir` incl. the real
  WP-2 store module, a missing store bar, NaN, a stale banner, the tile trim, ep-pre stamps ns / ms / yesterday /
  closed session, 9.99% out / 10.00% in, one snapshot call, ep-pace through the dry loader only, board `specs`
  byte-identical).
- `backend/tests/test_qulla_tab_2026_12_13.py` — B1–B8 (doc selection, EP selection, the measured parser with eight
  damaged shapes, db errors with a scrubbed reason, plan lines, the route with every fetch path raising, the label typed
  once per side, the fixture).
- Re-pins: `test_scan_offloop_2026_09_30.py` (`chart_maps/qulla_scan.py: 1`), `test_key_levels.py` (`ALLOWED` +
  `qulla_store.py`, `qulla_scan.py`, `qulla_tab.py`).
