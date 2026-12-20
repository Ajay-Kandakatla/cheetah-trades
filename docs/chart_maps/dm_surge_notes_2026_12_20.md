# 📝 Surge and breakout notes on the 🏎️ Dual Momentum charts (2026-12-20)

Display only. **UNMEASURED as a signal.** No gate, filter, sort, threshold, alert or push reads these notes.
Tag: 🔴 outside GG (house Dual Momentum side). Spec: `scratchpad/dm_surge/spec.md` revision 2 (critique C1–C9 all fixed).

## The ask, verbatim

Ajay 2026-12-20:

> On all the DUAL MOMENTUM stocks can you add when there are breakouts and rapid.
>
> Add a small note on charts like Quallmaggie does.
>
> if they are tied to earning reports or analyst rating or theme related increase. Like for Semis usually.
>
> Add notes on the charts with pointers on when the bursts happened and why when there are huge surges of 20 to 30% in a month or sometimes a week... like SLS had one recently and NTSK also

Surface: the chart tiles of `GET /chart-maps?tab=dual_momentum`. The notes are computed in the tab's background memo build
(`chart_maps/dual_momentum_tab.build`, one pass per rebuild) and only COPIED onto the shown tiles on a request (O(1) per tile).
Nothing here looks like Qullamaggie's edge: only the look of his chart notes. His EP / breakout study here was NULL / too small
(`ptag_aplus_page_qulla_ask_2026_12_13`).

## The rule

Module: `backend/chart_maps/dm_surges.py` (pure; writes nothing; never fetches).

**Surge** (`find_surges`, the only new rule — his number). Every closed daily close on file for the name (no tail):
1. For each bar `j`, the LATEST `i` in the month before it with `c[j] / c[i] − 1 ≥ +20%` (the shortest qualifying window).
2. Windows that overlap are unioned into one cluster (sorted by `(i, j)`; clusters never share a bar).
3. Per cluster: the high close `P` (first index of the highest close), the low close `L` (last index of the lowest close
   before it). `pct = c[P] / c[L] − 1`; dropped when `L == P` or `pct < +20%`. `sessions = P − L`.
4. Kept when its first session (`L + 1`) is inside the last 252 sessions.
A non-finite or non-positive close breaks the series. Today's unfinished bar is never read (`split_today_partial`).
The note sits on the FIRST surge session, labelled `+88%/22d`.

**Breakout** = `sepa.volume.breakout_points` verbatim (the Breakouts page's 🚀 pins): a close above the prior 21-session
closing high on volume above 1.5× its 50-day average, with the close in the upper half of the day. No new breakout rule.

**What was on file** = the 📉 tab's catalyst engine `chart_maps.fallen_catalysts` (`load`, `items_for`, `public_by_close`),
plus an earnings-date history kept by `sepa.earnings_watch` (`reports`, additive; `last_report` untouched).

## Constants and their sources

| Name | Value | Source |
|---|---|---|
| `SURGE_MIN_PCT` | `20.0` | his words "huge surges of 20 to 30%" — the floor; the only numeric rule literal |
| `SURGE_WEEK` | `rotation.tracker.WINDOW_FAST` (5) | "sometimes a week" |
| `SURGE_MONTH` | `rotation.tracker.WINDOW_SHORT` (21) | "in a month" (= `dual_momentum.LOOKBACKS["return_1m"]`) |
| `LOOKBACK` | `sepa.volume.BREAKOUT_COUNT_LOOKBACK` (252) | the breakout engine's own year |
| `TAG_BEFORE` | `fallen_catalysts.WINDOW_BEFORE` (1) | the 📉 tab's window; catches an after-close report whose reaction is the first surge bar |
| `TAG_KINDS` | earnings, analyst, medical, filing, news | the kinds read and listed in the fold (`index` and `model` are out) |
| `WORD_KINDS` | earnings, analyst, medical, filing | the kinds that may be a word on the chart; `news` never is (C4) |
| `ANALYST_WORD_ACTIONS` | `fallen_catalysts.ANALYST_CHANGE_ACTIONS` (up, down, init) | an analyst item is a word only for a rating change or new coverage (HIS CALL 12) |
| `EVENT_MARKS` | `True` | a later-inside item gets its own small mark (HIS CALL 11) |
| `THEME_TAG_CUT` | `None` | mirrors `FC.GROUP_DAY_CUT`: no cut until he gives one (HIS CALL 4) |
| `NOTE_ITEMS_MAX` | `3` | display cap on headlines / maintained ratings served per role (payload size, not a rule) |
| `CAVEAT` | "A date that lines up, never proof of cause." | the sentence inside `FC.POSSIBLE_NOTE` |
| `PAYLOAD_BUDGET_PCT` (probe) | `25.0` | engineering tripwire, not a rule (before-build estimate +21.2%) |

## The wording rule

Facts, never causes. Strings the module composes never contain *because, caused, bounce, signal, buy, entry*. An item's
stored `text` (a headline, a rating line) is third-party wording and is served unchanged. "No word" reads
`no tagged cause — nothing dated on file`, which means this app holds nothing dated at the start, not that nothing happened.
Every surge note carries the gap line ("Not covered at the start — …"), built from the SYMBOL's own item dates, and the
caveat sentence.

## Roles: start, later inside, after the high (C1)

Each dated item gets a role from the first session that could react to it (`reaction_day` = the first session on or after
the item's date by whose close `FC.public_by_close` says it was out):
- **start** — reacts on or before the first surge session. Only a start item can be the word beside the `%`.
- **later inside** — reacts after the first session, up to the high. It gets its own small word on its own bar.
- **after the high** — not public by the high day's close; fold only, prefixed `after the high:`.

**NTSK example** (the before-build probe, last closed bar 2026-12-18): close 20.85 (2026-11-17) → 39.29 (2026-12-18) =
`+88%/22d`, still at its high. At the start (2026-11-17 to 2026-11-18) nothing dated was on file → no word; the theme part
reads `infosec +37%` (median of 14 roster peers, the name left out). The earnings report of 2026-12-02 came out AFTER the
close, so its first reacting session is **2026-12-03**: a small `earnings` word on that bar, never the word beside `+88%`.
The 15 headlines (e.g. an Oppenheimer "Maintains Outperform … Raises Price Target" line on 11-23) stay in the fold.
Analyst actions on file for NTSK end 2026-11-12, which the gap line says.

## Sources and their as-of (before the build, 2026-12-20)

| Source | As-of on the 80 pool names |
|---|---|
| Daily bars (`prices.bulk_cached_frames`) | last closed bar 2026-12-18; 286–501 closed bars a name (median 501) |
| Earnings (`earnings_watch`, Yahoo) | ONE report a name today (78 of 80 with `last_report`); MU's still reads 2026-09-30 though it reported 12-17. History fills over about three weeknights of the 17:45 sweep after a `cron` deploy |
| Analyst actions (`analyst_pulse`, Yahoo, 90 days kept) | newest action 2026-11-12 (docs refetched 12-18; the feed lags) |
| Medical, 8-K / offering, news | per the served sources line; a name's headlines start 2026-07-16 at the median |

The served `sources_line` on the board prints what the build actually read each rebuild.

## Before the build — scratch probes (NOT the shipped module)

Scripts piped on stdin from `scratchpad/dm_surge/` (`probe1.py`…`probe5.py`, `critic/probe.py`, `critic/probe2.py`,
`rev/probe_rev*.py`), api container, Sunday 2026-12-20, read-only. Kept here for continuity; the measured tables below
replace them.

**B. The rule as written (revision probes).**

| What | Number |
|---|---|
| Surges, 80 names, last 252 sessions | 391; median 5 a name, max 9, none with 0 |
| Full frame vs a 274-bar tail (N1) | identical on 4,693 (name, as-of) pairs; 48 ms for 80 names |
| With a member window of ≤ 5 sessions | 283 |
| Low to high longer than 21 sessions | 148 (median 18, max 101) |
| Still at the high | 24 |
| First session inside the tile's drawn window | 205; began left and runs into it 52; entirely left 134; 1 tile of 80 draws no surge note |
| Began before the lookback, high inside it (not listed) | 20 |
| Breakouts | 591 (median 7 a name, max 18); 331 in drawn windows; 519 inside a surge |
| Word at the START of the surge | 21 of 391 (medical 10, earnings 8, analyst change 3); 19 of the 113 begun in the last 63 sessions |
| A headline only at the start (no word) | 38 |
| Later-inside marks | 93 (earnings 42, medical 26, analyst change 22, 8-K 3) on 65 surges, max 5 in one |
| Start word / later mark only / no word | 21 / 58 / 312 |
| Nothing on file at all | 206 |
| Marks per tile, drawn window | surge notes median 2, max 7 · later marks median 1, max 6 · breakouts median 4, max 10 · all median 8, max 14 |
| Theme | 21 of 80 names on a roster; 106 surges with a roster median, 100 up, 1 would print `+0%` |
| High close under the close 21 sessions before the base (C8) | 60 of 391 |
| Payload ESTIMATE, limit 80, default windows | +500,815 bytes = +21.2% on 2,361,064 |

**C. The critic's whole-span read (first-draft rule, 406 surges).** Whole-surge windows vs same-name same-length windows
touching no surge, last 63 sessions (118 vs 1,397): any item 77.1% vs 54.7%, name-clustered bootstrap 95% of the difference
[+8.3, +27.0] pts, 45 names; earnings 41.5% vs 7.8%; analyst 32.2% vs 21.4%; medical 19.5% vs 5.9%; news 70.3% vs 44.6%.
Theme median above zero: 94.4% of surge windows vs 35.6% of placebo windows (102 of 108 vs 2,472 of 6,943).
Hindsight (C1): of 190 tagged surges, the tag item's reaction bar was the first surge session in 44, 1–4 sessions later in
39, 5 or more later in 107 — why only a start item may be the word.

**D. Start-word placebo (revision probe).**

| Last 63 sessions | Surge first sessions (113) | Ordinary sessions (2,409) |
|---|---|---|
| A word | 16.8% (19) | 4.94% (119) |
| earnings | 7.1% (8) | 1.41% (34) |
| medical | 9.7% (11) | 1.99% (48) |
| analyst rating change | 1.8% (2) | 1.58% (38) |
| analyst maintained (never a word) | 7.1% (8) | 7.02% (169) |
| news (never a word) | 38.9% (44) | 21.46% (517) |

"A word": +11.9 pts, name-clustered bootstrap 95% [+5.3, +18.7], 73 names. Whole lookback (391 vs 12,210): 5.4% vs 1.09%,
+4.3 pts [+2.4, +6.4], 80 names.

## Measured with the shipped module (2026-12-20)

Both scripts ran in a throwaway container with the worktree's `backend` mounted read-only (`--cpus 2 --memory 3g`), Sunday
2026-12-20 about 04:14 ET (outside the session), on the real caches; last closed bar 2026-12-18. Both exited 0. Outputs:
`dm_surge_probe_summary.json`, `dm_surge_sls_ntsk.json`, `pool.json` (80 names), `dm_surge_tab_3tiles.json` (NTSK, SLS, CON),
`dm_surge_placebo.json`. These numbers replace B and D above where they differ.
Re-run by the main session at 04:31–04:33 ET the same morning on the refixed module (same command): every count, payload
size, interval and exit code identical; only the timings moved (request medians days=130 1,015.0 / 1,016.0 / +1.0 ms,
days=252 1,173.0 / 1,195.3 / +22.3 ms; `dm_surges.build` 766.8 ms). Its 3-tile payload is the FE fixture
`frontend/src/components/__fixtures__/dm_surge_tab_2026_12_20.json` (NTSK, SLS, CON).

**Probe** — `backend/scripts/dm_surge_notes_probe.py` (no seed; counts, sizes, timings; 5 requests each way per window).

| What | days=130 | days=252 |
|---|---|---|
| Median request ms, without / with / difference | 1,040.1 / 1,019.8 / −20.3 | 1,167.7 / 1,193.4 / +25.7 |
| Payload bytes, without / with / growth % (budget 25.0%) | 2,324,427 / 2,811,854 / **+20.97%** | 3,590,506 / 4,215,683 / **+17.41%** |
| Bytes stable over the 5 runs | yes | yes |
| `allow_nan=False` on every payload | pass (without, with) | pass (without, with); memo notes and the 3-tile fixture pass too |

| Build step | Number |
|---|---|
| DM memo build s, without / with | 3.772 / 4.346 |
| `surge_read_ms` · `dm_surges.build` ms · `find_surges` ms (80 names) | 796.7 · 794.6 · 256.1 |
| Notes stored on the memo entry | 542,387 bytes |
| Writes attempted (all blocked by the harness) | 18; one data write, `chart_maps_membership.replace_one`, which the without-notes run also attempts (baseline); **0 data writes beyond the baseline**; the rest are `create_index` calls |
| Refused connects · exit code | 0 · **0** |

The first without-notes request at days=130 took 1,631.3 ms (cold); it is one of the five, and the median is not moved by
it. The before-build 2.98 s was the live board on the api container, not this stubbed harness: do not compare the two.

**§1.4 B re-read** (`counts_memo`, `counts_engine`, `counts_window`).

| What | Shipped module | Before the build (B) |
|---|---|---|
| Surges, 80 names, last 252 sessions | **391**; median 5 a name, max 9, none with 0 | same |
| Full frame vs a 274-bar tail (N1) | 0 names differ | same |
| With a member window of ≤ 5 sessions | 283 | same |
| Low to high longer than 21 sessions | 148 (median **37**, max 101) | 148 (median 18, max 101) |
| Still at the high | 24 | same |
| Began before the lookback, high inside it (not listed) | 20 | same |
| High close under the close 21 sessions before the base (C8) | 60 | same |
| Breakouts | 591 (median 7 a name, max 18); 519 inside a surge | same |
| Word at the START | **21** (medical 10, earnings 8, analyst change 3); 19 of the 113 begun in the last 63 sessions | same |
| Later-inside marks | 93 (earnings 42, medical 26, analyst change 22, 8-K 3) on 65 surges, max 5 in one | same |
| Start word / later mark only / no word | 21 / 58 / 312 | same |
| A headline only at the start · nothing on file at all | 38 · 206 | same |
| Theme part printed | 99 surges, **0** print `+0%` (C9) | 100 up, 1 would print `+0%` |
| Gap line | all 391; median 182 bytes | all 391; median 184 bytes |
| Default chart (130 bars) | first session inside 205; runs into it 52; entirely left 134; 1 tile draws no surge note | same |
| Marks per tile, 130 bars | surge notes median 2, max 7 (205) · later marks median 1, max 6 (90) · breakouts median 4, max 10 (331) · all median 8, max 14 | same |
| Marks per tile, 252 bars | surge notes median 5, max 9 (391) · later marks median 1, max 6 (93) · breakouts median 7, max 18 (591) · all median 14, max 24 | — |
| Every DM marker carries exactly `date` + `kind` | yes, both windows | — |

**Placebo** — `backend/scripts/dm_surge_notes_placebo.py`, `SEED = 20261220`, `BOOT_N = 4000`, run 2026-12-20 04:16 ET,
80 names with bars, earnings read from the `reports` map. Name-clustered bootstrap 95% intervals. 0 data writes, 0 refused
connects, exit 0. An ordinary session = one where neither it nor the one before sits inside a surge.

| Read | Last 63 sessions: surge vs ordinary · diff [95%] · names | Whole lookback (252): same |
|---|---|---|
| P1 a word at the first session | 16.81% (19/113) vs 4.88% (120/2,457) · **+11.9 [+5.9, +19.1]** · 73 | 5.37% (21/391) vs 1.30% (133/10,262) · **+4.1 [+2.1, +6.2]** · 80 |
| P1 earnings | 7.08% (8) vs 1.38% (34) · +5.7 [+1.4, +11.6] · 73 | 2.05% (8) vs 0.36% (37) · +1.7 [+0.4, +3.2] · 80 |
| P1 analyst rating change / new coverage | 1.77% (2) vs 1.59% (39) · +0.2 [−2.0, +3.1] · 73 | 1.02% (4) vs 0.48% (49) · +0.5 [−0.4, +1.7] · 80 |
| P1 analyst maintained (never a word) | 7.08% (8) vs 7.16% (176) · −0.1 [−5.2, +4.3] · 73 | 2.81% (11) vs 2.22% (228) · +0.6 [−0.8, +2.1] · 80 |
| P1 medical | 9.73% (11) vs 1.95% (48) · +7.8 [+2.9, +13.0] · 73 | 2.81% (11) vs 0.47% (48) · +2.3 [+1.0, +3.9] · 80 |
| P1 8-K / offering | 0.00% (0) vs 0.04% (1) · −0.0 [−0.2, 0.0] · 73 | 0.00% (0) vs 0.01% (1) · −0.0 [−0.0, 0.0] · 80 |
| P1 news (never a word) | 38.94% (44) vs 21.37% (525) · +17.6 [+9.0, +25.7] · 73 | 14.83% (58) vs 7.18% (737) · +7.7 [+4.6, +10.8] · 80 |
| **P2 later-inside sessions carrying a mark vs ordinary sessions** | 3.89% (87/2,235) vs 3.13% (77/2,457) · **+0.8 [−0.5, +2.0]** · 77 | 1.10% (93/8,482) vs 0.82% (84/10,262) · **+0.3 [−0.1, +0.6]** · 80 |
| P3 theme median above zero, surge spans vs same-length windows | 100.0% (26/26) vs 23.48% (81/345) · +76.5 [+68.7, +83.7] · 11 | 94.34% (100/106) vs 28.15% (1,327/4,714) · +66.2 [+54.8, +77.1] · 21 |
| P4 any item in the whole span vs same-length windows | 77.88% (88/113) vs 56.24% (757/1,346) · +21.6 [+7.4, +27.6] · 45 | 47.31% (185/391) vs 23.12% (5,010/21,668) · +24.2 [+18.2, +30.1] · 80 |
| P4 earnings | 42.48% (48) vs 8.40% (113) · +34.1 [+13.6, +35.9] · 45 | 13.30% (52) vs 3.13% (678) · +10.2 [+6.7, +13.4] · 80 |
| P4 analyst (any action) | 32.74% (37) vs 22.59% (304) · +10.2 [−9.7, +12.2] · 45 | 19.18% (75) vs 9.80% (2,123) · +9.4 [+5.9, +12.9] · 80 |
| P4 medical | 20.35% (23) vs 6.39% (86) · +14.0 [+5.8, +26.1] · 45 | 6.39% (25) vs 2.39% (517) · +4.0 [+1.2, +7.0] · 80 |
| P4 8-K / offering | 1.77% (2) vs 0.07% (1) · +1.7 [−0.2, +6.2] · 45 | 0.51% (2) vs 0.00% (1) · +0.5 [−0.0, +1.3] · 80 |
| P4 news | 69.91% (79) vs 45.25% (609) · +24.7 [+11.9, +31.1] · 45 | 41.94% (164) vs 18.24% (3,952) · +23.7 [+18.0, +28.9] · 80 |

How to read it:
- **The start word is above base rate** (+11.9 pts last 63, interval clear of zero), carried by earnings and medical. An
  analyst rating change is not distinguishable from an ordinary session at either horizon.
- **P2: the later-inside marks sit at base rate.** A later-inside session carries a mark 3.89% of the time vs 3.13% of
  ordinary sessions, +0.8 pts [−0.5, +2.0], 77 names (whole lookback +0.3 [−0.1, +0.6]). A later mark tells you a dated item
  came out on that bar, nothing more than an ordinary session would show. Whether they stay on the chart is HIS CALL 11.
- The point estimate pools every name; the interval resamples only the names with both a surge row and an ordinary row
  (the names column). Where the point sits near an edge (P4 last 63: earnings +34.1 [+13.6, +35.9], analyst +10.2
  [−9.7, +12.2]) read the interval.
- Ordinary sessions differ from D (2,457 vs 2,409 last 63; 10,262 vs 12,210 whole): D was a scratch probe; this is the
  shipped module's definition.
- Every earnings number is a floor until the history fills (re-run below).

No trade is defined, so there is no expectancy and no stop-out rate: these are base rates of what was on file, nothing more.

### How to run (throwaway container, outside 09:30–16:05 ET on weekdays)

```bash
docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 -e DM_SURGE_PROBE_OUT=/out -v <worktree>/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -v <outdir>:/out -w /out cheetah-api:latest sh -c 'python -u /app/scripts/dm_surge_notes_probe.py && python -u /app/scripts/dm_surge_notes_placebo.py'
```

Probe exit codes: 0 pass · 1 NaN, a data write beyond the without-notes baseline, a refused connect, or payload growth above
`PAYLOAD_BUDGET_PCT` at either window · 2 inside the session · 3 module not importable. Over budget → lower `NOTE_ITEMS_MAX`;
never drop the gap line. Outputs: `dm_surge_probe_summary.json`, `dm_surge_sls_ntsk.json`, `pool.json`,
`dm_surge_tab_3tiles.json` (the FE fixture source), `dm_surge_placebo.json`. Both scripts take `--self-test`
(the exit-code and bootstrap checks, negative cases included).

## SLS and NTSK (before the build)

**SLS** — 7 surges in 252 sessions, 4 on the default chart. Latest: close 7.47 (11-16) → 19.15 (11-17) = **+156.4% in 1
session**; at the start: medical event 2026-11-17 "Phase 3 topline positive" plus headlines → word `medical`. Earnings 11-12
is 2 sessions before the base → not an item. No theme roster. Earlier: `+22%/7d` (10-19), `+54%/15d` (08-03),
`+105%/8d` (06-17); left of the chart `+78%/12d` (05-13), `+30%/13d` (03-31), `+63%/14d` (02-18).

**NTSK** — 5 surges, 2 on the default chart. Latest `+88%/22d` from 2026-11-18 (above), no word, `infosec +37%`, a later
`earnings` mark on 2026-12-03. Before it: `+90%/37d` from 09-08, `infosec +27%`, one analyst rating change marked on 10-08
(the 10-06 and 10-15 actions are maintained ratings → fold only). Left of the chart: `+91%/44d` (06-11, runs into the chart),
`+66%/44d` (03-30), `+33%/10d` (02-24).

**Measured with the shipped module (probe, 2026-12-20, `dm_surge_sls_ntsk.json`)** — every fact above holds:
- SLS: 7 surges, the same seven labels and dates; 4 surge notes on the 130-bar chart (11-17, 10-19, 08-03, 06-17) and the
  window note "3 surges began before this chart's first bar"; latest `+156%/1d` from 2026-11-17, word `medical` (medical
  event 2026-11-17, Phase 3 topline positive); 11 dated items at the start, 7 after the high; 8 breakouts, latest 2026-08-21.
  Gap line: earnings last on file 2026-11-12; no analyst action or 8-K for this name.
- NTSK: 5 surges, the same five labels and dates; 2 on the 130-bar chart; latest `+88%/22d` from 2026-11-18, still at its
  high, no word, `infosec +37%` (median +36.7%, n=14); start line "no tagged cause — nothing dated on file"; a later
  `earnings` mark on **2026-12-03** (report 2026-12-02 after the close, EPS −0.01 vs −0.03 est); 16 dated items later
  inside; gap line "earnings: first on file 2026-12-02 · analyst action: last on file 2026-11-12". `+90%/37d` from 09-08
  carries `infosec +27%` and one later `analyst` mark on 10-08 (Amerx init → Hold); the 10-06 and 10-15 maintained ratings
  are fold only. 10 breakouts, latest 2026-12-18.
- Every DM marker on both tiles is exactly `{date, kind}`.

Still owed by eye (local FE preview, desktop and 430 px): the notes do not sit on each other; no gold "confirmed" line.

## Limits

- **Most notes carry no word.** 21 of 391 surges have a word at their start; 312 have neither a start word nor a later mark.
  One earnings report a name until the history fills; analyst actions on file end 2026-11-12; headlines start mid-2026.
- A headline is a fact of publication, on file on about 21% of ordinary sessions: never a word, fold and hover only.
- The theme part is co-movement over the same sessions, not a cause, and with no cut it prints for any rise.
- Long merged surges print as one (`+1541%/74d` on AGL, `+377%/101d` on TXG).
- No split check: an unadjusted split in the cache would draw a false surge.
- 186 of 391 surges begin left of the default 130-bar chart (52 run into it): one line each in the fold; Window = 1 year draws them.
- A surge older than the 252-session lookback that is still running would not be listed (20 began before it with the high inside; none open today).
- A report whose EPS Yahoo never filled is not a report on file (NTSK 2026-09-02).
- On a 430 px phone the chart text is small, like every chart label; the fold is the phone's reading surface (no hover on touch).
- An analyst word is thin either way: a rating change sat at 2 of 113 recent surge starts vs 1.59% of ordinary sessions
  (+0.2 pts [−2.0, +3.1], shipped placebo).
- **The later-inside marks are at base rate**: 3.89% of later-inside sessions vs 3.13% of ordinary sessions, +0.8 pts
  [−0.5, +2.0], 77 names (whole lookback +0.3 [−0.1, +0.6]). They date an item; they do not set those bars apart.

## His calls

1. Chart window: DM tiles draw 130 bars by default; make the tab draw 1 year?
2. Analyst source: accept Yahoo's 90 days with the "last on file" line, keep more, or add another source?
3. Earnings history: OK to store every past report date (additive)? Three weeknights to fill, or one forced refresh (~3,300 Yahoo calls)?
4. Theme part: give a minimum move? Sector ETF for names with no roster?
5. Medical and 8-K / offering as words beyond the three he named — keep?
6. One word when several are on file (earnings, analyst, medical, 8-K); split or cap long merged surges?
7. Both check boxes ON by default (median 8 marks a tile, max 14) — start "Breakout marks" OFF?
8. "No tagged cause" in hover and fold only — print it on the chart too?
9. Split check: a Massive split read per rebuild (80 calls, background), or leave it?
10. Scope: DM tab only — also SEPA card charts or other tabs?
11. A dated item that came out LATER inside a surge: its own small word (ships) or fold only (`EVENT_MARKS`)? Measured: those
    marks sit at base rate (P2 +0.8 pts [−0.5, +2.0], 77 names; whole lookback +0.3 [−0.1, +0.6]).
12. Which analyst actions are a word: rating changes and new coverage only (ships) or every action (`ANALYST_WORD_ACTIONS = None`)?
13. Headlines: allow "news" as a word?
14. Rebounds inside a decline (60 of 391): label, drop, or leave (ships unlabelled)?
15. An ⓘ Rules pill on the 🏎️ tab (none added; the rule is in the rules payload and the fold)?

## Re-run

**Re-run the placebo after the earnings history has filled** (count `earnings_calendar` docs with `reports` after the first
17:45 runs on the new `cron` image); until then every earnings number above is a floor.
