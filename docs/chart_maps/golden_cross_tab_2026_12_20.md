# 📈 Golden Cross tab — the engine (2026-12-20)

Module: `backend/chart_maps/golden_cross_tab.py` · tests: `backend/tests/test_golden_cross_tab.py` ·
probe: `backend/scripts/golden_cross_probe.py`. Board wiring is in
`golden_cross_tab_board_2026_12_20.md`, the page in `golden_cross_tab_frontend_2026_12_20.md`.

Tag vs Gajjala: 🔴 outside GG (GG has no 50/200 and no MACD). His own explicit ask; display only.

## His words (2026-12-20, in order)

1. "Also can you give me a new page for Golden cross. Where 50day MA crosses over 200 MA? I need this in chart maps left of Gajjala.. Even if the cross happened with in a week show me that.."
2. "The cross has to be angled really well like atleast 50%"
3. "In an uptrend"
4. (asked how to measure the angle) "Show all, I pick"
5. "May be worth showing MAC D to be over the zero line? to find the right uptrends?"

## What is listed

A name is listed when its 50-day simple average of the close closed above its 200-day simple average on one
of the last 5 **closed** daily sessions, after being at or below it the session before, and is still above it
at the latest close.

- Closed bars only: `KL.closed_frame` drops the bar dated the session; the session rolls at `KL.ROLL_AT`
  (20:00 ET). Today's unfinished bar never makes a cross — a cross printed today joins the tab after 20:00 ET.
- The pair is compared at 4 decimals (`PX_DP`, the board's bar precision): two means of the same closes can
  differ by 1e-13 and fake a cross.
- Up, back under, up again inside the week → the LATEST up-cross is the cross bar.
- Not listed, counted: `no_bars`, `stale` (no bar for the last closed session), `short_history` (under 201
  bars), `bad_bars` (a missing / zero / negative close in the last 210 bars), `data_suspect` (the 📉 tab's
  scale-glitch guard, `FAL._suspect`), `no_cross`, `crossed_back`.
- ETFs stay in; universe `full`.

## What each tile carries (read off the frame — none of it filters on the server)

| field | definition |
|---|---|
| `sessions_ago`, `cross_date` | the cross bar, 0..4 sessions before the latest close |
| `below_sessions`, `below_capped` | sessions in a row the 50 sat at or below the 200 right before the cross (≥ 1). `capped` = the count ran to the first readable 200-day value of the stored frame, printed `N+` |
| `slope50_pct`, `angle_deg` | the 50-day's mean daily % change over the 5 sessions ending AT the cross bar; `angle = degrees(atan(slope / 1.0))` |
| `slope200_pct`, `angle200_deg`, `sma200_dir` | the same for the 200-day; `sma200_dir` is the SIGN of the served 4-dp slope (rising / falling / flat; unknown when the cross bar has under 5 readable 200-day values before it) |
| `gap_pct` | 50 over 200 at the latest close, % |
| `ext50_pct`, `ext200_pct`, `close_above_sma50` | close vs each average at the latest close; `close_above_sma50` compares the served 4-dp numbers (equal = not above) |
| `macd` | 12/26/9 EMA MACD on every closed bar, last values; `state` read off the served 4-dp line (> 0 above, else not_above; under 26 closes unknown) |
| `adv50` | `quick_bounce.avg_dollar_vol` — the boards' liquidity input |

Order: newest cross first, then steepest angle, unknown angle last in its day, symbol tie-break
(`order_key` sorts on `sessions_ago`, never on the ISO date string).

### The angle convention and its algebra

1 % per session = 45°. The chart slope you see depends on the axis scale; this number does not.
`SMA50[i] − SMA50[i−1] = (close[i] − close[i−50]) / 50`, so the angle is the 50-session price change spread
over 50 sessions: **a steep angle means the price already ran.** Today's split (below) shows it — the ≥ 20°
names sit a median +10.1% above the 200-day vs +0.6% for the rest. His "atleast 50" would leave about one name.

## Constants

| constant | value | source |
|---|---|---|
| `SMA_FAST` / `SMA_SLOW` | 50 / 200 | his words, ask 1 |
| `CROSS_WINDOW_SESSIONS` | 5 | "with in a week" = one trading week (HIS CALL 5) |
| `SLOPE_SESSIONS` | = `CROSS_WINDOW_SESSIONS` | the same week, never a second number |
| `MACD_FAST/SLOW/SIGNAL` | 12 / 26 / 9 | the standard setting; == `frontend/src/lib/tvcIndicators.ts` |
| `ANGLE_UNIT_PCT` | 1.0 | convention: 1 %/session = 45° (HIS CALL 3) |
| `MIN_BARS` | 201 | derived: the pair on two consecutive closed bars |
| `READ_SPAN` | 210 | derived: 200 + 5 + 5, bars the read touches |
| `PX_DP` | 4 | == `board._frame_to_bars` precision (HIS CALL 8) |
| `ANGLE_MIN/MAX/DEFAULT_DEG` | 0 / 90 / 0 | atan's range; "Show all, I pick" |
| `MACD_DEFAULT_ON` | **False** | "Show all, I pick" + "worth showing" (HIS CALL 1) |
| `MEMO_TTL_SEC` / `FAIL_RETRY_SEC` | `FAL.*` | the 📉 memo, imported |
| `MEASURED_ADV_MIN_USD` / `MAX` | `DR.LIQ_THIN_USD` / `DR.LIQ_DEEP_USD` | the 12-18 study's range, by name |

Every served sentence (`header_text`, `empty_note`, `cross_line`, `angle_line`, `macd_line`, `uptrend_line`,
`not_listed_line`, `honesty_line`, `warming_note`, `error_note`, `order_label`) is a function built at call
time from these constants and the served counts; a test monkeypatches each constant and proves the sentence
changes, and another proves no module-level sentence constant exists.

## The memo and what the read costs

`build` makes ONE `prices.bulk_cached_frames` read for the universe (Mongo finds, no TTL check, never a
fetch, never a write) and reads every name; the 📉 / 🕯️ memo keyed `(session, universe)` holds the result
for `MEMO_TTL_SEC`, served stale-while-revalidate from a background thread; a failure is an error state
retried after `FAIL_RETRY_SEC`, never memoised. The module imports no push / notify / alert code and writes
nothing.

## Measured, and what is not

- **The plain 50/200 cross was measured 2026-12-18 — NULL.**
  `eod-audits/research/2026-12-17_cross_alerts/report.md:142-156` (prereg `prereg.md:173-187`, frozen sha
  `fe3b14ae`). Scope: names trading `DR.LIQ_THIN_USD` ($2M) to under `DR.LIQ_DEEP_USD` ($50M) a day, entry next
  open, no stop, vs matched same-day names, after costs: 1 session +0.04% [−0.12%, +0.20%] n 7,760 ·
  5 sessions +0.10% [−0.30%, +0.49%] n 7,744 · 20 sessions +0.35% [−0.51%, +1.22%] n 7,688 — none shown.
- **Names trading ≥ $50M a day were never measured** — 29 of today's 39.
- **The angle, the 200-day direction and the MACD-above-zero filter are not measured anywhere.**
- The served `honesty_line` states the range from the two constants and prints how many listed names sit
  outside it.

## Probe — real bars, read-only (2026-12-20 21:47 ET, Sunday)

Throwaway container `verify-gc-engine`, `--cpus 2`, never the live api, never 09:30-16:00 ET. Session
2026-12-21, latest closed bar 2026-12-18, universe `full`. The probe carries its own copy of the read, pinned
equal to the module by `test_120`–`test_124`.

**Scope of every number below: counts on the CURRENT 2,740 names (survivors), no forward return. Nothing
here says a filter pays; none of these is an edge.**

### Default mode — today

| measure | value |
|---|---|
| universe / frames | 2,740 / 2,740 |
| seconds: resolve · `bulk_cached_frames` · read all | 0.18 · 3.01 · 2.12 |
| stale / short history / bad bars / data suspect / no bars | 10 / 54 / 0 / 0 / 0 |
| no cross / crossed back / **listed (fired)** | 2,637 / 0 / **39** |
| by sessions ago 0..4 | 7 / 6 / 9 / 8 / 9 |
| angle°: min · p25 · median · p75 · max | 3.81 · 10.42 · 21.1 · 25.65 · 58.86 |
| angle ≥ 10° / ≥ 20° / ≥ 30° / ≥ 45° · negative | 30 / 21 / 5 / 2 · 0 |
| 50-bar $ volume ≥ `LIQ_DEEP_USD` / ≥ `LIQ_OK_USD` (house floor) / ≥ `LIQ_THIN_USD` | 29 / 38 / 39 |

Over today's 39 listed names (no floor):

| read | value |
|---|---|
| MACD above / not above / unknown | 26 / 13 / 0 |
| close above the 50-day | 28 |
| MACD-above-zero and close-above-50 give the same answer | **37 of 39** |
| 200-day rising / falling / flat / unknown (at the cross bar) | 13 / **26** / 0 / 0 |
| close under the 200-day | 10 |
| sessions at or below before the cross: median · ≤ 20 · ≤ 60 (not capped) · capped | 114 · 1 · 13 · 9 |
| outside the measured $2M–$50M range | **29** |
| at the house floor (≥ $10M/day): listed · MACD above · same answer · 200-day falling · outside measured | 38 · 25 · 36 · 25 · 29 |

| angle split | ≥ 20° (21) | < 20° (18) |
|---|---|---|
| median close vs 200-day | +10.1% | +0.59% |
| median close vs 50-day | +8.3% | +0.01% |
| median 50-bar $ volume | $87.3M | $236.3M |

These reproduce the planner's §1.5 and the critic's §1.6 "today" column exactly (39 · 26/13 · angles · 37 same ·
26 falling · 29 outside · 10 under the 200 · 13 re-crosses within 60). One difference from the spec's §1.5 note:
the house $10M floor hides **1** name today (TCMD, $6.3M), not "at most 5".

### `--history` — every readable closed session in the cached frames

First line of its output: `DESCRIPTIVE — current names only (survivors), no forward return; nothing here says a filter pays.`

| read (listed name-days at the house floor ≥ `DR.LIQ_OK_USD`) | value |
|---|---|
| listed name-days · names · dates with any listing | 8,692 · 1,368 · 322 (2019-05-07 → 2026-12-18; most names' frames start ~2 years back) |
| MACD line > 0 | 7,555 (86.9%) |
| close > 50-day | 7,508 (86.4%) |
| MACD-above-zero and close-above-50 give the SAME answer (of MACD-known) | **8,203 of 8,692 (94.4%)** |
| 200-day falling at the cross bar | 3,842 (44.2%); unknown 132 |
| … among MACD > 0 | 2,999 of 7,555 (39.7%) |
| re-cross: 50 back at or below for ≤ 60 sessions (not capped), of cross events at the floor | 537 of 1,767 (30.4%) |
| most names listed on one date — no floor / at the floor | 73 (2026-08-17) / 62 (2026-08-17, 2026-08-19); never over 80 |
| seconds: `bulk_cached_frames` · walk | 3.02 · 7.02 |

Against the critic's §1.6 (8,638 name-days, 94.4% same answer, 43.4% falling, 30.2% re-cross, 73 / 62 most on
one date): the same within definitions. The differences are stated, not smoothed — this walk uses the module's
own read (200-day direction at the CROSS bar from the mean daily % slope; bad-close check over the 210-bar span
only; re-cross as `below_sessions ≤ 60`), the critic's used the listed day, a whole-frame finite check and
"above within the 60 sessions before".

## Re-run (from the worktree root; a throwaway container; never 09:30-16:00 ET)

```bash
docker run --rm -i --name verify-gc-engine --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e SEPA_UNIVERSE_MODE=full -e PYTHONDONTWRITEBYTECODE=1 -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -w /app cheetah-api:latest python - < backend/scripts/golden_cross_probe.py
docker run --rm -i --name verify-gc-engine --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e SEPA_UNIVERSE_MODE=full -e PYTHONDONTWRITEBYTECODE=1 -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -w /app cheetah-api:latest python - --history < backend/scripts/golden_cross_probe.py
```

Tests: `cd backend && .venv/bin/python -m pytest -q tests/test_golden_cross_tab.py -p no:cacheprovider`
(caches purged first).

## HIS CALL (nothing below is decided here)

1. MACD toggle starts ON (decided 2026-12-20 from his "In an uptrend" + "MAC D over the zero line"; was built OFF) — ON hides 13 of 39 today; on 94.4% of listed name-days it gives the same answer as "close above the 50-day".
2. The honesty line's wording — the 12-18 NULL with its $2M–$50M range and the count outside it (29 of 39 today).
3. Angle convention (1 %/session = 45°, 5-session slope) and the order "newest cross, then steepest" (puts the already-extended names first).
4. Liquidity floor — house `ok` ($10M/day) hides 1 of 39 today; `any` is the "Show all" reading.
5. "Within a week" = the last 5 closed sessions (vs 7 calendar days).
6. Slot and name — "📈 Golden Cross" between 🇯🇵 BNF dip and 🚩 Gajjala.
7. Lines and colours on the tile (50 SMA blue, 9 EMA yellow beside the 200's gold).
8. Equal at 4 decimals counts as "not above".
9. ETFs stay in; universe `full`.
10. House rows (🧨 / 🩳 Rules, 🎯 Enterable box) stay or go.
11. No "also on 📈" link on other boards.
12. A week with more than 80 crosses (never happened in the stored history: most 73).
13. Filter state in the URL only vs remembered in the browser.
14. Tile window — 130 bars vs a 1-year default here.
15. A frozen study of angle + MACD-above-zero (+ 200-day rising) on the fresh cross — only on his word.
16. "In an uptrend" as a filter — built as a badge and a count only (26 of 39 crossed a still-falling 200-day; the MACD filter keeps 16 of them). Also: the 200-day direction at the cross bar (built) or at the latest close.
17. Re-crosses — a minimum "sessions below before the cross" is a new threshold and his.
