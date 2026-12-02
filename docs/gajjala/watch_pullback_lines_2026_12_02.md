# 📍 Pullback lines under "now" on 👀 Watch, ⤢ and 🚩 cards — 2026-12-02

🔴 **Outside Gajjala's playbook.** This is display only. **UNMEASURED** as resting lines. Not proven better than GG's entry.
Every return prior below is null or inverted; none shows that a resting line pays.

Spec: `pblines` rev 5 (rev 4 + the critique's findings C1–C10). Branch `feat/watch-pullback-lines-2026-12-02`, built on
`1a03893f` (the landed 🎯 GG entry lines). This doc was written last, by the `be-probe` package.

## 1. The ask and his picks, verbatim

> "Can you add a new logic to add good potential entry lines on these watch lists.. Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please"

Ajay, 2026-12-02 ~11:35 ET, with a 👀 Watch screenshot.

His picks, 2026-12-02 ~12:25 ET: "FVG + AMD" lines, max 2 per card · AMD = "Swept low": the line at the swept
04:00–08:00 low, the stop at the manipulation low · "On by default" · "Watch, ⤢ and 🚩 cards" · everything else = "your
pick" (the spec's defaults). His later answer on the 📺 Video view line whitelist: yes, BUILD IT.

## 2. The engines (one per concept; none edited)

| Concept | Engine (file:line) | How 📍 uses it |
|---|---|---|
| Fair value gap | `backend/ict/structure.py:183` `fair_value_gaps_raw`, `:218` `fvg_state` | bullish gaps, status `active` / `mitigated` kept; the line = gap top, the stop = gap bottom |
| 3-candle swing high | `backend/ict/structure.py:108` `swing_points_fractal` | the pullback rule: now under the newest swing high |
| Intraday AMD | `backend/daytrading/amd_sessions.py:86` `session_cycle(…, day=None)`; windows `:41-43`; `_et :65` | side `low` in distribution: the line = the swept 04:00–08:00 low, the stop = the manipulation low |
| Plan and R | `backend/chart_maps/gajjala/ledger.py:189` `plan_of`, `:203` `r_past`, `PLANS :68` | a line needs an `ok` plan; "now is xR past it" |
| Broker-grid price | `backend/chart_maps/gajjala/tab.py:341` `_px` | every printed price; a line that prints the same as its stop or as now is dropped |

The wrapper is `backend/chart_maps/gajjala_watch/pb_lines.py` (474 lines). It holds no ICT or AMD formula and never
imports 🎯 `gg_entry`.

## 3. The constants (`pb_lines.py:38-59`)

| Constant | Value | Kind |
|---|---|---|
| `ON` | `True` | kill switch, shipped ON [his pick 2026-12-02] |
| `TILE_KEY` | `"pb_lines"` | transport: Watch tile doc = 🚩 read doc = row key = card key |
| `SRC` | `"pb"` | transport: every served line's `src` (GG's is `"gg"`) |
| `TONE` | `"alt_entry"` | transport: FE `CmLineTone` member |
| `BOARD_TEXT_KEY` / `BOARD_TOGGLE_KEY` | `"pb_text"` / `"pb_toggle"` | transport: the ⓘ rule / the ▾ checkbox words |
| `ENGINE_FRAME` | `"5m"` | [his pick 2026-12-02] |
| `WATCH_DRAW_FRAMES` | `("1m", "5m", "15m")` | [his pick 2026-12-02] — 👀 Watch only (a 🚩 card carries ONE `lines` list) |
| `KINDS_ON` | `("fvg", "amd")` | [his pick 2026-12-02] "FVG + AMD" |
| `MAX_LINES` | `2` | [his pick 2026-12-02] — separate from GG's `MAX_PAIRS` |
| `PULLBACK_RULE` | `"swing_high"` (of `swing_high`, `under_ema9`, `always`) | [his pick 2026-12-02] |
| `FVG_STATUSES` | `("active", "mitigated")` | [his pick 2026-12-02] |
| `FVG_PICK` | `"nearest"` (of `nearest`, `newest`) | [his pick 2026-12-02] |
| `FVG_SKIP_TIME_HOLES` | `True` | [his pick 2026-12-02] |

No other number is typed: the bucket width comes from `C.FRAMES`, the AMD clocks from `amd_sessions`.

## 4. The priors — all five (recorded facts; nothing pins a sha)

Paths are relative to `/Users/ajay/clinet-test/`. The sha256 prefixes were recorded on 2026-12-02 by this package; they
are recorded facts, pinned nowhere (C8). The hermetic pin is: every `quote` below is a substring of THIS doc
(`backend/tests/test_watch_pb_lines_probe_2026_12_02.py` and the main session's contract).

| key | kind | serve | lead | quote (byte-exact) | source | sha256 prefix |
|---|---|---|---|---|---|---|
| `fvg_1128` | fvg | **True** | ICT gap re-entry on ≥20% runners, 5-min, RTH + AH entries (11-28): | 955 trades on 32 days, 52% stopped, -2.31% a trade after costs; twin gap 0.95 pts [-0.97, 3.06] | `eod-audits/research/2026-11-28_ict_choch_meanrev_runners/out/PLAIN.md:44` | `e900d24837297718` |
| `alt_1124` | any | **True** | Other entries vs GG's (11-24): | None of these entries is proven better than GG's entry. | `eod-audits/research/2026-11-24_alt_entry_search/out/report.md:23` | `aedfd6f5e8dfc9f0` |
| `raid_0924` | amd | **True** | Daily-bar AMD raid-low limit, not this intraday read (09-24): | lift -0.01pp [-0.06, +0.03] · all raid fills +0.03% · vs RSP +0.10pp [-0.06, +0.26] · filled 57% vs 60% · stopped 95% | `git:origin/feat/amd-raid-low-study-2026-09-24:docs/supply_demand/amd_raid_low_study_2026_09_24.md:299` (NOT on main) | `c0581c9bfc313970` |
| `reclaim_1124` | amd | **False** | Provisional, one window — buying the first reclaim of a swept level, any level type, against a made-up level (11-24): | -0.83 % vs -0.7 % net a trade, Δ -0.13 [-0.88, 0.61] | `eod-audits/research/2026-11-24_resting_liquidity/report.md:7` | `cd6c02b4834bb644` |
| `pm_low_1124` | amd | **False** | Provisional, a different level and a how-often number, not a return — premarket lows swept and reclaimed against made-up levels (11-24): | premarket lows +7.6 pp [5.57, 9.70] | `eod-audits/research/2026-11-24_resting_liquidity/report.md:6` | `cd6c02b4834bb644` |

The ⓘ rule prints a prior only when `serve` is True and its kind is `any` or in `KINDS_ON`: three as shipped
(`fvg_1128`, `alt_1124`, `raid_0924`), each a null / not-proven read.

**The resting-liquidity split, in full** (`report.md:6`, verbatim):

> That 'separates' is the average of the five level types, and they point opposite ways (lows): premarket lows +7.6 pp [5.57, 9.70] and round numbers +8.8 pp [7.33, 10.18] separate; 3-bar swings -2.59 pp [-2.91, -2.24] and equal lows -1.82 pp [-2.28, -1.32] are **INVERTED** (swept LESS than made-up levels), and they are 89.6 % of touched levels (98,431 of 109,909); prior-day lows null, +2.42 pp [-0.33, 5.43]. Pooled without the equal weights: -1.31 pp [-1.56, -1.01]. Quote the split, never the average alone.

Its PROVISIONAL line (`report.md:10`, verbatim): "PROVISIONAL — one window (2026-01-02 → 2026-11-20), read once;
nothing ships from this study." So BOTH resting-liquidity entries ship `serve: False` (C5). `pm_low_1124` is a
how-often number on a different level (any premarket low, not the 04:00–08:00 low swept in 08:00–09:45), never a
return. The −4.2pp "AMD Raided" result (`docs/supply_demand/amd_all_raids_2026_09_24.md` §8) is a different bet and is
never quoted as his raid-low answer.

Not measured anywhere: a RESTING line at the gap top or at the swept 04:00–08:00 low with the served stop, or any
premarket-formed line.

## 5. The rules

- **Pullback.** A card gets lines only when now is under the newest 3-candle swing high of today's 5-min bars.
- **Time holes.** The resampler drops empty buckets, so two adjacent 5-min rows can be 30+ minutes apart. A gap counts
  only when its three 5-min bars are back to back (`FVG_SKIP_TIME_HOLES`).
- **The stop traded — one rule, a touch (`low <= stop`)** (C2). It is read on the 5-min bars (an AMD stop touched on a
  bar starting at or after 09:45; a gap whose bottom was reached is `filled` by the engine) AND, on 👀 only, on the
  1-min bars after the last closed 5-min bar (`floor_since`). A nearer gap whose bottom traded gives way to the next
  one. 🚩 has no 1-min frame: its read is consistent but up to one pass (300 s) old.
- **Two "now"s.** 👀 Watch: the last closed 1-min close, every loop. 🚩 cards: the last closed 5-min close, every pass.
- **Two clocks** (C10). The title carries the 5-min bar the lines were read from ("… 5-min chart, 10:35"); each row
  carries the "now" clock ("(3.57, 10:37)").
- **`WATCH_DRAW_FRAMES` reaches the 👀 Watch only** (C10). A 🚩 card carries ONE `lines` list that the FE copies to
  every frame it draws.
- **Today's session only** (C10). No 📍 on a weekend / holiday / pre-04:00 board (it shows the LAST session) — one rule
  on both surfaces. `is_today` stays True from the first pass time until midnight ET, so the evening board keeps the
  day's lines.
- **The 🚩 small-card layout draws none** (C4). With the Watch layout unticked there is no ▾ menu, no fold and no ⓘ —
  nowhere to say UNMEASURED and no way to hide a line — so `GajjalaBoard.tsx:1192` passes `ggwPbShown(t, false)`.
- **The label is placed LAST** (C1). `TONE_PRIORITY.alt_entry = -1` (`frontend/src/lib/chartMaps.ts:2940`): a 📍 label
  never moves or drops his 9 EMA / 21 EMA / VWAP / zone / GG / BUY / STOP / now labels; on a crowded gutter the 📍
  label is the one dropped and its dashed line still draws. Every 📍 line carries `ctx: true`, so it never moves the
  price scale.
- **Faults** (C6, C7). Each kind runs in its own fence (an AMD fault never removes the FVG line); the board words are
  built FIRST inside the fence on both surfaces, so a line never shows without its checkbox and an `error` board never
  comes from 📍; `warn_once` logs ONE WARNING per key (`fvg`, `amd`, `block`, `build`) per process, then debug.
- **Staleness.** 👀: no line on a stale / pending / `from_session` row, nor on any row while the loop is stale
  (`pass.stale`). 🚩: none while the board's `pass.stale`. Lines refresh per loop / per pass; the forming candle can
  cross a line between reads (the FE never hides it).

## 6. 🎯 GG vs 📍 — the collision rules

| Thing | 🎯 GG entry (untouched) | 📍 Pullback lines | Rule |
|---|---|---|---|
| Backend module | `gajjala_watch/gg_entry.py` | `gajjala_watch/pb_lines.py` | neither imports the other |
| When computed | GET time, api | cron (👀 loop / 🚩 pass); served at GET | 📍 adds no read to a GET |
| Row / card key | `gg_entry` | `pb_lines` | both ABSENT unless served; 👀 `pb_lines` is set only when ≥1 frame with bars drew the lines (2026-12-02 refix) |
| Line `src` | `"gg"` | `"pb"` | the 📍 toggle filters `src === 'pb'` only |
| Tones | `gg_enter`, `gg_level`, `stop` | `alt_entry` | 📍 never uses `buy` / `stop` / `gg_*` |
| Colour, dash | green / grey / stop red, dashed | teal `--cm-teal`, dashed | his call §8 #3 |
| Label priority | 3 / 2 / 3 | −1 (placed last) | a 📍 label never moves another |
| Label text | "{glyph} GG entry 3.40" … | "FVG 3.42" / "AMD 3.30" | no shared prefix |
| Cap | `MAX_PAIRS = 2` | `MAX_LINES = 2` | separate caps; no de-dupe at an equal price |
| Price scale | first pair stretches; later picks `ctx` | every line `ctx: true` | toggling 📍 never moves GG's lines or the candles |
| Order in `tile.lines` | first | after GG's | GG's lines byte-identical with 📍 on or off |
| Chip on `.ggw-prov` | one chip, the last child | none | child count unchanged |
| Words | drawer rows; non-compact line | drawer rows before the 📐 levels line; a CLOSED 📍 fold after it | nothing on the landing face but the dash + "FVG 3.42" |
| Board words | none | `pb_text`, `pb_toggle`, only while served | `info` otherwise byte-identical |
| Browser key | none | `ggw.pblines` | one key for 👀 and 🚩 |
| 🚩 small-card layout | no `src "gg"` line on a 🚩 card | never drawn | no surface draws 📍 without UNMEASURED + a checkbox |
| A fault | GG's own fence | per-kind fence; words first; WARNING once | a 📍 fault never removes a GG line |

## 7. The wirings (cron computes → the GET serves)

**👀 Watch.**
- Compute: `backend/chart_maps/gajjala_watch/build.py:242` `_pb_block` (fence) and `:251` `tile_update(…, *, pb=False)`;
  `:269` stores `PBL.TILE_KEY` on a `loaded` tile doc only when `pb=True` (a None block is written and clears old lines).
- Only the minute loop opts in: `backend/chart_maps/gajjala_watch/loop.py:292` (run_iteration), `:340` (REST re-read),
  `:567` (build_pending). Every other `tile_update` caller (incl. the GET-time `card_frames.py:235`) keeps today's bytes.
- Serve: `backend/chart_maps/gajjala_watch/payload.py:1374` `_pb_lines_section` (words first, then `PBL.served` per row),
  `:1402` `_apply_pb_lines` (appends copies AFTER GG's lines on frames with bars in `WATCH_DRAW_FRAMES`); in `_build`:
  `:1463` one `pass_block` call, `:1505` the section right after the `gg_by = …` line, `:1509` the apply right after
  `_apply_gg_entry`, `:1530` `pb_any`, `:1567` `info.update(pb_words)` only while a row carries a block.

**🚩 cards.**
- Compute: `backend/chart_maps/gajjala/run.py:162` `_pb_lines_into` (fenced, logged once per pass via `pb_log :701`),
  called at `:746` after the `gg_like` lines and before `st.upsert_read` (a full replace: nothing goes stale).
- Serve: `backend/chart_maps/gajjala/tab.py:2229` `_pb_lines_tag` → `PBL.tag_cards`, called through `_soft` at `:3023`
  on GG5 setup subs and 🧠 only, with `stale = (not is_today) or pass.stale`. 🧪 Audited, GG1, 📋, premarket,
  postmarket and the list subs never get it.

**Frontend.** `frontend/src/lib/chartMaps.ts:814` (`'alt_entry'` tone), `:2940` (priority −1), `:3384` (teal);
`frontend/src/lib/ggwPbLines.ts` (parsers, `GGW_PB_KEY = 'ggw.pblines'`, `ggwPbShown`); `frontend/src/hooks/useGgwPbLines.ts`;
`frontend/src/components/GgwPbLines.tsx` (`GgwPbRows`, `GgwPbDrawerRows`, `GgwPbFold`); `GajjalaWatchTile.tsx:177`
(`useGgwPbTile`, the one draw seam) and `:405` (the fold); `GajjalaWatchCompact.tsx:147` (drawer rows);
`GajjalaWatchBoard.tsx:963` (provider), `:1021` / `:882` (▾ checkbox), `:1052` (ⓘ line); `GajjalaBoard.tsx:696`
(card ▾ checkbox), `:858` (provider), `:1192` (small cards: never); `frontend/src/lib/gajjalaCardView.ts:108`
(card → row).

## 8. 📺, the toggle, and what it is NOT

- **📺 Video view.** `frontend/src/lib/videoLook.ts:18`: `VIDEO_LOOK_LINE_TONES = ['buy', 'stop', 'now', 'alt_entry']`
  (his yes). `GG_LOOK_VIDEO_TITLE` is NOT edited (it also shows on 🧪 Audited); the 📺 button adds
  `GG_LOOK_VIDEO_PB_JOIN` + the served toggle label only on a board that serves 📍 in the Watch layout.
- **The toggle.** "📍 Pullback lines" in the ▾ menu, ON by default, remembered in this browser under ONE key
  (`ggw.pblines`) for 👀 and 🚩: unticking on 🚩 hides 📍 on 👀 after a reload, and the reverse. The checkbox and the ⓘ
  line appear only while at least one card carries a line.
- **What it is NOT.** Not an entry trigger and not a buy call; not proven better than GG's entry; no alert, push, sort,
  gate, lane, ledger or paper trade reads it; NOT the Support-tab FVG (`supply_demand/patterns.py`, ATR stop); not the
  daily AMD read.

## 9. Cost and census (be-probe Step A)

**Commands** (a throwaway container; never `cheetah-market-app-api-1`; one `--cpus 2` container; stopped by name):

```bash
docker run -d --rm --name verify-pblines --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e PYTHONDONTWRITEBYTECODE=1 -v /Users/ajay/clinet-test/.wt-pblines/backend:/app -v /Users/ajay/clinet-test/.wt-pblines/frontend:/frontend -w /app cheetah-api:latest sleep 1800
docker exec -w /app verify-pblines python -m scripts.watch_pb_lines_probe_2026_12_02 --measure --allow-missing
docker stop verify-pblines
```

**Method** (`backend/scripts/watch_pb_lines_probe_2026_12_02.py`). Four measures, each in the arm order off, on, on, off
plus an all-off placebo in the same four slots; 20 repeats; per repeat the balanced difference
((on1 + on2) − (off1 + off2)) / 2 and the placebo's ((p2 + p3) − (p1 + p4)) / 2; the median and a 95% bootstrap
interval (2,000 resamples, seed 20261202, `watch_gg_entry_probe_2026_12_02.boot_median_ci`). "Separable from the
placebo: yes" = the two 95% intervals do not overlap. M1 👀 `tile_update` loaded pb=False vs pb=True per name; M2 🚩
`run._pb_lines_into` with `ON` False vs True per name; M3 👀 `payload.build` over a read-only db carrying M1's blocks;
M4 🚩 `tab.build` on the 3 busiest setup subs + 🧠 over a read-only store carrying M2's blocks. Bars come from the
1-minute day cache only: the board session when it and its previous market day are cached, else the vprofile probe's
own substitute pair (`pairs_for`, ≤ 10 market days back) read at `midnight_after(that day)`. Exit 2 on short coverage,
unless `--allow-missing` (`scripts/watch_pb_lines_probe_2026_12_02.py:621`, gate `:346`): a name with no cached day
pair is left out and listed on a `PARTIAL` line; a surface with no covered name still exits 2.

**Run 2026-12-02 15:53 ET — EXIT 0, `--measure --allow-missing`, the throwaway `--cpus 2` container.** Raw output:

```
as-of clock 2026-12-02T15:53:20.129916-05:00 · repeats 20 · resamples 2000 · seed 20261202 · chart_maps.gajjala.tab in sys.modules before the first _px: False
session 2026-12-02 · is_today True · in_window True · 👀 names 85 (real 0 · substitute 82 · missing 3) · 🚩 names 115 (real 0 · substitute 109 · missing 6)
PARTIAL (--allow-missing): measured 👀 82 of 85 · 🚩 109 of 115 · NOT measured (no cached day pair) 👀 ['BFRG', 'BNGO', 'EZGO'] · 🚩 ['BFRG', 'BNGO', 'EZGO', 'LUCD', 'OXBR', 'SDOT']
frames built · 👀 82 of 85 · 🚩 109 of 115 · bar days ['2026-11-17', '2026-11-19', '2026-11-20', '2026-11-25', '2026-11-27', '2026-12-01'] · each name read at VPP.midnight_after(its day)
M1 👀 cron build (BLD.tile_update loaded, pb=False vs pb=True)
  per loop (sum over names): added median +116.131 ms [95% +44.882, +232.433] · per name +1.416 ms · placebo median +73.057 ms [95% -75.193, +227.070] · separable from the placebo: no
  added per name (median over repeats) n 82 · median 1.649 · p90 4.161 · max 6.540 ms
  PBL.tile_block alone per name n 82 · median 2.243 · p90 2.970 · max 5.132 ms · sum 166.2 ms vs GG1M_MINUTE_BUDGET_SEC 35 s
  added per loop +116.1 ms vs GG1M_MINUTE_BUDGET_SEC 35 s
M2 🚩 pass (RUN._pb_lines_into, PBL.ON False vs True)
  per pass (sum over names): added median +218.644 ms [95% +216.627, +222.928] · per name +2.006 ms · placebo median -0.000 ms [95% -0.001, -0.000] · separable from the placebo: yes
  added per name (median over repeats) n 109 · median 2.224 · p90 2.857 · max 3.190 ms
  added per pass +218.6 ms vs PASS_BUDGET_SEC 240 s
M3 👀 GET (PL.build, PBL.ON False vs True, read-only db carrying M1's blocks)
  per GET: added median +2.011 ms [95% -6.003, +8.814] · placebo median +0.305 ms [95% -4.621, +36.261] · separable from the placebo: no
  OFF bytes raw 6,985,436 · gzip 1,865,356
  ON  bytes raw 7,010,707 · gzip 1,874,307
  body Δ raw +25,271 · gzip +8,951 · allow_nan OK (both bodies)
  👀 cards with ≥1 📍 line (his ON default): 33 / 77 · info.pb_text served: True · pass.stale False
  👀 cards where a 📍 price prints on a 🎯 GG line: 0 / 33
  ON/OFF diff paths (live body, generic): info.pb_text, info.pb_toggle, rows[i].frames[j].tile.lines, rows[i].pb_lines
M4 🚩 GET (GT.build, PBL.ON False vs True; subs ['bull_flag', 'horizontal_fade', 'intraday_vcp', 'potential']; read docs carry M2's blocks)
  bull_flag per GET: added median +0.932 ms [95% -1.304, +2.521] · placebo median -0.633 ms [95% -4.798, +2.107] · separable from the placebo: no
  bull_flag: gzip OFF 17,948 · ON 18,806 · Δ +858 · allow_nan OK · cards with ≥1 📍 line 1 / 2 · pb_toggle served True
  horizontal_fade per GET: added median -0.293 ms [95% -1.710, +2.861] · placebo median -0.025 ms [95% -2.722, +8.615] · separable from the placebo: no
  horizontal_fade: gzip OFF 23,188 · ON 24,351 · Δ +1,163 · allow_nan OK · cards with ≥1 📍 line 2 / 4 · pb_toggle served True
  intraday_vcp per GET: added median -0.577 ms [95% -3.660, +1.117] · placebo median +0.168 ms [95% -4.182, +10.114] · separable from the placebo: no
  intraday_vcp: gzip OFF 65,409 · ON 67,314 · Δ +1,905 · allow_nan OK · cards with ≥1 📍 line 11 / 14 · pb_toggle served True
  potential per GET: added median +1.115 ms [95% -4.514, +2.911] · placebo median -0.610 ms [95% -2.207, +5.119] · separable from the placebo: no
  potential: gzip OFF 57,033 · ON 58,103 · Δ +1,070 · allow_nan OK · cards with ≥1 📍 line 3 / 6 · pb_toggle served True
census · 👀 Watch (1-min now, 1-min floor) · names 82 · no engine bars 0
  pulled back: {"always": 82, "swing_high": 65, "under_ema9": 41}
  gaps by status: {"active": 187, "filled": 135, "inverted": 1294, "mitigated": 187}
  FVG lines by gap_status: {"active": 12, "mitigated": 23}
  dropped (stop traded on 1-min since): {"amd": 0, "fvg": 0}
  AMD low sweeps in distribution: {"dropped (other)": 0, "dropped (stop traded)": 0, "kept": 8}
  cards by lines: {"0 · none": 45, "1 · amd": 2, "1 · fvg": 31, "2 · amd+fvg": 4}
  dropped by time hole: 13 · dropped by grid collapse: 3
census · 🚩 cards (5-min now, no 1-min frame) · names 109 · no engine bars 0
  pulled back: {"always": 109, "swing_high": 90, "under_ema9": 56}
  gaps by status: {"active": 284, "filled": 207, "inverted": 1679, "mitigated": 283}
  FVG lines by gap_status: {"active": 18, "mitigated": 36}
  dropped (stop traded on 1-min since): {"amd": 0, "fvg": 0}
  AMD low sweeps in distribution: {"dropped (other)": 0, "dropped (stop traded)": 3, "kept": 9}
  cards by lines: {"0 · none": 52, "1 · amd": 3, "1 · fvg": 49, "2 · amd+fvg": 5}
  dropped by time hole: 18 · dropped by grid collapse: 4
precedents: 📊 4.10 ms per name and +14.2 ms per GET; 🎯 GG +3.0 / +3.5 ms per GET
EXIT 0
```

(The earlier 15:20 ET runs, without `--allow-missing`, exited 2 on short coverage and recorded nothing.)

**Not measured** (no cached day pair): 👀 BFRG, BNGO, EZGO (3 of 85); 🚩 BFRG, BNGO, EZGO, LUCD, OXBR, SDOT (6 of 115).
Measured: 👀 82 of 85, 🚩 109 of 115, every name on a substitute day pair (real 0 — the live session is not in the day
cache while it runs).

**Caveats.** (a) A full host pytest ran during the measurement: it widens the M1 and M3 placebo intervals. (b) The run
started 15:53 ET, 7 minutes inside RTH, in the throwaway container, not `cheetah-market-app-api-1`.

| Measure | 👀 Watch | 🚩 cards |
|---|---|---|
| Cron build, added ms (median [95%]) | M1 per loop +116.131 [+44.882, +232.433] · per name +1.416 | M2 per pass +218.644 [+216.627, +222.928] · per name +2.006 |
| The placebo's (median [95%]) | +73.057 [-75.193, +227.070] | -0.000 [-0.001, -0.000] |
| Separable from the placebo | no | yes |
| Added per name, median / p90 / max ms | 1.649 / 4.161 / 6.540 (n 82) | 2.224 / 2.857 / 3.190 (n 109) |
| Added per loop / per pass vs the budget | +116.1 ms vs `GG1M_MINUTE_BUDGET_SEC` 35 s; upper bound 232 ms = 0.66% | +218.6 ms vs `PASS_BUDGET_SEC` 240 s; upper bound 223 ms = 0.09% |
| GET build, added ms (median [95%]) · placebo | M3 +2.011 [-6.003, +8.814] · placebo +0.305 [-4.621, +36.261] · not separable | M4, all four subs not separable (below) |
| Body Δ gzip bytes | +8,951 (1,865,356 → 1,874,307) | +858 to +1,905 per sub |
| NaN | `allow_nan` OK, both bodies | `allow_nan` OK, every sub |

M4 per sub (added ms per GET median [95%] · placebo · gzip Δ · cards with ≥1 📍 line): `bull_flag` +0.932 [-1.304, +2.521]
· -0.633 [-4.798, +2.107] · +858 · 1 / 2; `horizontal_fade` -0.293 [-1.710, +2.861] · -0.025 [-2.722, +8.615] · +1,163
· 2 / 4; `intraday_vcp` -0.577 [-3.660, +1.117] · +0.168 [-4.182, +10.114] · +1,905 · 11 / 14; `potential` +1.115
[-4.514, +2.911] · -0.610 [-2.207, +5.119] · +1,070 · 3 / 6. `PBL.tile_block` alone per 👀 name: median 2.243 / p90
2.970 / max 5.132 ms, sum 166.2 ms.

Worst upper bound: 232 ms of a 35 s loop, under 1%.

| Census (live) | 👀 Watch (1-min now, 1-min floor) | 🚩 cards (5-min now, no 1-min frame) |
|---|---|---|
| Names · no engine bars | 82 · 0 | 109 · 0 |
| Pulled back (always / swing_high / under_ema9) | 82 / 65 / 41 | 109 / 90 / 56 |
| Gaps by status (active / filled / inverted / mitigated) | 187 / 135 / 1,294 / 187 | 284 / 207 / 1,679 / 283 |
| FVG lines by gap_status (active / mitigated) | 12 / 23 | 18 / 36 |
| Dropped, stop traded on 1-min since (amd / fvg) | 0 / 0 | 0 / 0 |
| AMD low sweeps in distribution (kept / dropped stop traded / dropped other) | 8 / 0 / 0 | 9 / 3 / 0 |
| Cards by lines (none / 1 amd / 1 fvg / amd+fvg) | 45 / 2 / 31 / 4 | 52 / 3 / 49 / 5 |
| Dropped by time hole · by grid collapse | 13 · 3 | 18 · 4 |
| Served cards with ≥1 📍 line | 33 / 77 (`info.pb_text` served, `pass.stale` False) | M4 subs: 1/2, 2/4, 11/14, 3/6 |
| 📍 price printing on a 🎯 GG line | 0 / 33 | — |

Precedents: 📊 4.10 ms per name and +14.2 ms per GET; 🎯 GG +3.0 / +3.5 ms per GET.

**Hermetic fixture facts** (the real engines over the fixtures' synthetic minutes; descriptive, not live):

| World | Result |
|---|---|
| 👀 GG's seven fixture names (session 2026-12-02, now 12:00 ET) | STEM `FVG 1.84 / stop 1.80` · SRTM `FVG 0.1752 / 0.1715` · TWOP `FVG 1.84 / 1.80` · INVD `FVG 2.17 / 2.14`; KFLY, OMH, NORD: none — the spec's §1.9 table, unchanged |
| 👀 the AMD name `AMDL` (sweep 08:30 to 2.80 under the 04:00–08:00 low 2.95, climb to 3.60, pullback to 3.30) | `FVG 3.04 / 3.03` + `AMD 2.95 / stop 2.80` (both kinds, the 2-line cap) |
| 👀 census of those 8 names | cards with no line 3; FVG lines 5 (all `active`); AMD low sweeps in distribution kept 1 |
| 🚩 `run_pass` world (session 2026-10-13, now 11:11 ET): GGA after a thrust + pullback, GGB the plain A+ day | GGA `FVG 11.45 / stop 11.30`, `ref_frame` 5m, `gap_status` active; GGB none |

## 10. Fixtures and goldens

- New: `frontend/src/components/__fixtures__/gajjala_watch_pb_lines_2026_12_02.json` (sha256 `ac887a414bf3dbd9`) —
  GG's seven names + `AMDL` through the REAL `build.tile_update(…, pb=True)` and `payload.build`
  (`watch_pb_lines_probe_2026_12_02.watch_fixture`); and
  `frontend/src/components/__fixtures__/gajjala_cards_pb_lines_2026_12_02.json` (sha256 `6f01e2bb7dfdea79`) — ONE real
  `run_pass`, the real `tab.build` of `bull_flag` and the real `card_frames.build` of each carded name
  (`tests/test_watch_pb_lines_probe_2026_12_02.cards_fixture`). A natural scenario produced the carded block; no block
  was hand-typed or seeded. Regenerate: `PB_FIXTURE_WRITE=1` + the backend test file; without the flag both are
  compared (sorted JSON) and never written.
- 👀 ON/OFF diff of the fixture body (generic paths): `info.pb_text`, `info.pb_toggle`, `rows[i].frames[j].tile.lines`,
  `rows[i].pb_lines` — every changed `lines` list = the OFF list + appended `src "pb"` lines only.
- 🚩 ON/OFF diff: `tiles[i].lines[k]` (`src "pb"` only, after BUY / STOP), `tiles[i].pb_lines`, `pb_text`, `pb_toggle`;
  the card-frames GET bodies are byte-equal.
- **Key-for-key golden record: no existing golden moved.** `ggwGgEntry.golden.json` sha256 prefix `4c08b1ec59c6825f`
  before and after; on the seven shared names `gg_entry` and every `src "gg"` line equal that golden byte-for-byte.
- Pins moved: `frontend/src/lib/videoLook.test.ts:106` → `['buy', 'stop', 'now', 'alt_entry']` (PIN MOVED comment,
  `fe-gg`); `backend/tests/test_gajjala_watch_hook_2026_11_15.py:202` (`test_NEGATIVE_tab_imports_only_the_watch_build_reader_never_its_switch_or_store`)
  → `["chart_maps.gajjala_watch.build", "chart_maps.gajjala_watch.pb_lines"]`, plus `:205` `PBL.` attributes ==
  `["tag_cards"]` (PIN MOVED comment, refix; tab.py's lazy `_pb_lines_tag`, §3.3; colls / constants / loop / payload /
  `WCO.` stay banned). `backend/tests/test_gajjala_run_bases_pass_2026_11_15.py` is unmodified in the worktree.

## 11. Open — HIS CALL (each built as stated; the flip is one constant or one line unless said)

1. **Cost gate.** Built: none. Measured 15:53 ET (§9): 👀 +116.1 ms per loop [+44.9, +232.4], not separable from the
   placebo, vs 35 s; 🚩 +218.6 ms per pass [+216.6, +222.9], separable, vs 240 s; the GETs not separable (👀 +2.0 ms,
   gzip +8,951 bytes; 🚩 gzip +858 to +1,905). Worst upper bound 232 ms of 35 s, under 1%. Add a budget gate anyway?
2. **The name beside GG's.** "📍 Pullback lines" sits next to GG's "GG pull-back x.xx". Keep, or rename (e.g. "📍 FVG /
   AMD lines")?
3. **Colour.** Teal dashed (built) near GG's green dashed. Keep, or another colour / a dotted stroke?
4. **Price scale.** Built: 📍 never moves the scale (`ctx`); a line outside the candles' range on one frame is not drawn
   there. Or let 📍 stretch the scale.
5. **How many lines.** Built: separate caps (up to 4 GG + 2 📍 + now) and an equal-price 📍 line still draws. Or cap 📍
   at 1 when GG pairs are drawn, or drop a 📍 line that prints on a GG line.
6. **When the ▾ checkbox and the ⓘ rule show.** Built: only while ≥1 card carries a line. Or always (moves the Watch
   `info` pin and GG's golden by two keys).
7. **The 🚩 small-card layout.** Built: no 📍 line there. Or draw them, which first needs the served fold and a 📍
   checkbox in that layout.
8. **A gap already touched (`mitigated`).** Built: still a line, same row words. Or say "touched once already", or draw
   untouched gaps only (`FVG_STATUSES = ("active",)`).
9. **The resting-liquidity numbers in the ⓘ rule.** Built: not served (PROVISIONAL). Or serve `reclaim_1124`, or also
   `pm_low_1124` (a frequency on a different level, not a return).
10. **A past session's board.** Built: no 📍 on either surface. Or keep the last session's lines with the date in the
    title.
