# 🎯 A+ winner = +15% from the trigger (2026-11-29; it was +30% from 2026-11-26)

Spec: win15 rev 2 (session scratchpad `win15/spec.md`), §3.3 + §4 work package `be-seat` for this note. Display and
labels only. No alert, gate, stop, entry or Track record grade changes. **UNMEASURED.**

## The ask, verbatim

Ajay 2026-11-29 (Sun): “Ok lets change that rule now I think even 15% is a win.. I am getting better with entries now..” ·
“Its just takes patience with right setup” · “Horizontal fades are what I am waiting on now lately and they are working out”.

"That rule" is his STANDING rule of 2026-11-26: “Unless there are 30% uptrend don't call them winners from our A+ trigger..” ·
“You can call them losers..  Update the privous videos also”.

## The rule

An A+ is a **WINNER** when price runs **+15% or more above the A+ trigger** after the trigger, in the same session through
20:00 ET. The start, the end, the base (the trigger) and the exact-decimal `reaches()` test are all unchanged. Only the number moved.

- Exact decimals: 0.9 → 1.035, 1.0 → 1.15 and 8.42 → 9.683 pass. Float division reads each of them as 14.999999999999991, which is why `reaches()` compares
  decimals. 0.9 → 1.0349, 1.0 → 1.1499 (14.99%) and 8.42 → 9.6829 fail.
- BNAI 11-27: trigger 8.42, high 9.70 at 11:51 ET = +15.2% → **WINNER** (the bar is 9.683, so it cleared by 0.017).
- A premarket-only high never counts. The window opens at max(ring + 30 s, 09:45 ET).
- An L-graded A+ that ran the bar is labelled winner under the unchanged 11-26 reading `L_GRADE_CAN_WIN` (GIPR 11-17,
  L −1R, +27.6%). That is HIS CALL 4.

## The homes of the number

There is ONE number per side, and a test pins the two equal (`tests/test_gajjala_watch_runseat_rule_pin_2026_11_26.py` reads the
pipeline module from the host folder).

| home | what |
|---|---|
| `eod-audits/replays/replay_win30.py` `WIN_MIN_RUN_FROM_TRIGGER_PCT = 15` | the pipeline bar; `ASK` = his 11-29 words, `ASK_HISTORY` = his 11-26 words; `KEY = "win30"` stays (an identifier) |
| `backend/chart_maps/gajjala_watch/constants.py` `RUNNERS_SEAT_APLUS_PCT = 15` | the app bar: 📅 seats, the 🧘 ledger notes (`gg_like_track._pct_cut()`), the runners record (`runtrack.py`) |
| `runseat.reaches` / `runseat.from_trigger` | the app twin of `replay_win30.reaches` / `measure` (the rule pin compares them on synthetic frames) |
| `RUNNERS_SEAT_HINT_RULE`, `RUNNERS_SEAT_WHY["aplus_under"]`, `runseat.rules_line()` | every served word formats `{ap:g}` from the constant, so there is no text edit |
| `gg_like_track.WIN30_CLAUSE` / `NOTE` | "ran +{pct}%" from the constant; NOTE now says "your 11-29 rule" |
| `backend/scripts/gajjala_watch_runseat_probe.py` | its origin/main fallback literal is 15; an AST test pins it equal to the constant |
| `frontend/scripts/contracts.mjs`, `newFeatures.ts` | the ✨ text and the contract pins (main session) |

Sidecars and ledger notes keep the key name `win30`, and every stored block carries the bar it was measured at
(`min_pct`).

## Backfill pass (pipeline, `replay_win30_backfill.py`, folder `_superseded/loser_over15_2026-11-29`)

A stored `win30` block whose `min_pct` differs from the live bar is **stale, not final**. The 11-26 move log
`_superseded/winner_under30_2026-11-26` is read only. Run it outside RTH, one container at a time, and never between 20:15 ET
and the 🎬 nightly reporting done. `busy()` refuses any folder holding a `*.part.mp4` / `*.part`. Runbook:
`eod-audits/replays/README.md`.

Predicted from the read-only probe of 2026-11-29 (77 sidecars with `win30`, all `min_pct` 30, all final: 15 winner · 62 loser):

| | count |
|---|---|
| flip loser → winner | **23** = 14 swap-back (the 11-26 original winner reel comes back) · 2 re-render (BNAI 11-27 5-min + multi-day, "(under 30%)" burned in) · 7 sidecar-only |
| stay winner | 15 |
| stay loser | 39 |
| not final | 0 |
| `audit` expected | restamp 61 · swap-back 14 · rerender 2 · anomaly 0 · wait 0 |
| re-audit after the pass | none 71 · hold 6 |
| 11-26 superseded reels | 14 come back, 11 stay (OGEN, CRIS, GP, NUR, SEGG, INDI, KDK, CKX, VSA, XHLD, GDHG) |

Up to 13 stay-loser reels keep "(under 30%)" in the last frame or the multi-day footer while their sidecar says "(under 15%)".
That is still true, since under 15 is also under 30. They are not re-rendered (his 11-21 “Don't Re render the old videos”, HIS CALL 2).

### Results — filled after the run

_(main session fills this after `./run.sh win30 audit`, `restamp`, the 14 `swap-back`s, the 2 re-renders and the re-audit.)_

## Ledger notes (🧘 GG-like counts) — recompute command

`gg_like_track.record_night` re-measures a stale note with the one engine (`runseat.from_trigger`) and keeps the old verdict
as `rebar_of`. The 20:15 nightly does this by itself after the deploy. To run it once by hand (container, after the deploy),
first the dry run:

```
docker exec -i -w /app cheetah-market-app-api-1 python -m chart_maps.gajjala.gg_like_track --once --dry-run
```

Expect `win30_rebar 5`, `win30_flipped 2` (RAYA intraday_vcp +20.3%, BNAI reversal_squeeze +15.2%), `win30_stale_left 0`
and `written 0`. Before the write run, the BNAI `rebar` row's `high_px` 9.7 / `high_et` 11:51 / `run_pct` 15.2 must equal
the BNAI sidecars (5-min and multi-day ring). On any mismatch, stop. Then:

```
docker exec -i -w /app cheetah-market-app-api-1 python -m chart_maps.gajjala.gg_like_track --once
```

## 📅 Runners seats — the default, and the records

- **No re-seat.** `processed` is keyed by reading only, so a session already judged is never re-read when the cut changes. The first
  session judged at 15 is the first one not in `processed`. 11-27 is judged at 15 if the deploy lands before Mon 11-30's first
  Watch step (BNAI, RAYA and DOGZ would then seat by the A+ rule); if the deploy lands after that step, 11-27 is judged at 30.
- **The records carry the bar** (two additive keys; nothing reads them to decide):
  - an A+ run dict: `min_pct` = `C.RUNNERS_SEAT_APLUS_PCT`, the bar that seated it;
  - `processed[iso]`: `aplus_pct` = the A+ bar that session was judged at (not `day_cut()`, which is the +40% day rule
    under `after_aplus`).
  - A session or run **without** these keys was judged at **30**. Docs written before 2026-11-29 are never backfilled,
    and their stored `not_seated` sentences stay "… under +30% above the trigger." (HIS CALL 1).
- `seat_cut` (not live) would now mean +15% vs the prior close for every name (HIS CALL 3).

## Push audit

There are none to decide. No new push path exists. `C.RUNNERS_PUSH_MODE` stays "off" (`runseat.push_mode()` fails closed), and runseat
imports no push / alert module (a test pins it). The 🩳 SI queue that runner seats feed does not push. The nightly 🎬 send
sends the same files; only the caption counts change (it reads `win30.min_pct`).

## Why the winner count jumps

23 of 77 flipped because the bar moved — not a measure of entries.

A+ winners go from 15/77 to 38/77 from the bar alone, while the Track record grade does not move: at 15, 21 reels graded
W +1R stay losers, and 2 winners are graded L (GIPR-type). The 4 multi-day sidecars carry no single grade. Never present the jump
as better entries.

## Horizontal fades — not covered

- The winner tag labels A+ rows only, and a horizontal fade never grades A+. So no fade trade shows as a winner on 🏁 Replays,
  📅 Runners or the 🧘 counts, before or after this change. No fade rule, gate or push is touched here.
- 2026-10-14 study: 0 HF events in 250 sessions; `K6_TIGHT_PCT` (backend/chart_maps/gajjala/constants.py, 8.0) kills
  8 of 13 of GG's own HF examples. 11-26 fade-width study: no cap pays, 8% stays.
- The 11-29 fade read (🧠 potentials since 11-09: 22 W / 16 L; 12 of 42 ran ≥ 15% from the fill) is a same-day
  house-grade **win rate before costs**, with **no CI, no placebo, no expectancy and no stop-out rate**. It also counts a
  run after a stop-out (`best_pct`). It is not evidence that fades are "working out", and it is never cited as such.
- A fade winner tag (+15% from the fill on 🧠 rows) would be a separate spec, and any fade number would ship with a CI, a
  placebo, expectancy and the stop-out rate. That is HIS CALL 7.

## Studies measured at +30%

These were reported at +30% and NOT re-run. The prior on any new number is null.

| study (eod-audits/research/) | reads the bar at | freeze lists RP/replay_win30.py? | a re-run after this change |
|---|---|---|---|
| 2026-11-26_smooth_vs_run_length | sm_const.py:58 `W30.WIN_MIN_RUN_FROM_TRIGGER_PCT` (live RP; run.sh:6 `RP=`, :16 PYTHONPATH) | no (its design.sha256 has no such line) | **silently measures at 15** |
| 2026-11-27_gg_strict_rs | sr_const.py:77 (live RP; run.sh:13 `RP=`, :22 RUNPATH) | no (prereg.sha256 = design.md only) | **silently measures at 15** |
| 2026-11-27_burst_entry_vs_trigger | bt_const.py:59 (live RP; run.sh:11, :15) | yes — design.sha256:41 (bt_const.py:147-149 FOREIGN_FILES; burst_entry.py:421-447 `freeze_ok`, :466 `gates_in`) | refuses (exit 3 "changed since the freeze") |
| 2026-11-28_aplus_eventual_success_multiday_hold | mh_const.py:69 `WC.RUNNERS_SEAT_APLUS_PCT` from engine_tree at 04db6bf8 (= 30: engine_tree/backend/chart_maps/gajjala_watch/constants.py:314; run.sh:156 PYTHONPATH `/engine/backend`) | yes — design.sha256:34 (mh_const.py:134; mh.py:192 `freeze_ok`) | refuses |
| 2026-11-28_ict_choch_meanrev_runners | rv_const.py:160 (live RP) | yes — design.sha256:77 (rv_const.py:273 FOREIGN) | listed; its gate was not re-read here |

To pin 30 for the two that would re-measure silently, put the pre-change copy of the pipeline (M0) first on the PYTHONPATH.
Run one at a time, never in RTH, and never `pytest` with the prefix (M0 holds a conftest.py). These lines bypass the run.sh guards.

```
M0=/Users/ajay/clinet-test/eod-audits/replays/_superseded/code-before-win15-2026-11-29
R=/Users/ajay/clinet-test/eod-audits/research
shasum -a 256 $M0/replay_win30.py
```

Expect `89890b86aecc96a69fee8523c39c09464ceed077a61c4a17ba7088066320fb9a`. smooth_vs_run_length (its run.sh:16 line, M0 first):

```
SM=$R/2026-11-26_smooth_vs_run_length
BE=/Users/ajay/clinet-test/.wt-watchrun/backend
env MONGO_URL=mongodb://127.0.0.1:9 MONGO_DB=none MASSIVE_API_KEY= MASSIVE_API_KEY_STOCKS= PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$M0:$SM:/Users/ajay/clinet-test/eod-audits/replays:$R/2026-11-24_vol_dried:$BE/scripts:$BE" "$BE/.venv/bin/python" -B -c "import replay_win30 as W; print(W.WIN_MIN_RUN_FROM_TRIGGER_PCT, W.__file__)"
```

Expect `30 /Users/ajay/clinet-test/eod-audits/replays/_superseded/code-before-win15-2026-11-29/replay_win30.py`. To run a stage, use
the same line with `"$SM/smooth.py" STAGE` in place of `-c "…"`. gg_strict_rs (its run.sh:21-25 lines, M0 first):

```
SR=$R/2026-11-27_gg_strict_rs
BE=/Users/ajay/clinet-test/.wt-gglike/backend
env MONGO_URL=mongodb://127.0.0.1:9 MONGO_DB=none MASSIVE_API_KEY= MASSIVE_API_KEY_STOCKS= PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONWARNINGS=ignore PYTHONPATH="$M0:$SR:$R/2026-11-26_gg_slides_backtest:$R/2026-11-25_alt_formulas_backtest:$R/2026-11-24_vol_dried:$R/2026-11-24_entry_exit_grid:$R/2026-11-24_alt_entry_search:$R/2026-11-22_winners_running_again:/Users/ajay/clinet-test/eod-audits/replays:$BE" "$BE/.venv/bin/python" -B -c "import replay_win30 as W; print(W.WIN_MIN_RUN_FROM_TRIGGER_PCT, W.__file__)"
```

Same expectation. To run a stage, use `"$SR/gg_strict.py" STAGE`. burst / multiday-hold / ict refuse at their freeze, and no bypass is
written down. Whether any study is re-run, at 30 or at 15, is HIS CALL 8.

## HIS CALL

1. Re-judge the 9 already-checked 📅 Runners sessions (11-13 → 11-25) at +15%? Doing so would seat BENF (11-24, +29.4%) and FFAI
   (11-25, +21.8%) and add an A+ run to AKAN (11-20, +19.1%; already seated). Default: no. Their lines keep "under +30%".
2. Re-render the up to 13 reels that stay losers but show "(under 30%)" on the last frame or the multi-day footer? Default: no.
3. `seat_cut` (not live) would now mean +15% vs the prior close for every name. If it is ever picked, should it use 15 or 30?
4. An L-graded A+ that ran +15% is now labelled winner (GIPR 11-17). Should an L never be a winner?
5. Pushes: none to decide (see the push audit).
6. Still open from 11-26: the 12 held 04:00–16:00 reels (6 now winners, 6 losers) are not on the tab. Re-render them at 20:00?
7. Horizontal fades: a fade winner tag as a separate spec, yes or no? Any fade number would ship with a CI, a placebo, expectancy
   and the stop-out rate.
8. Studies reported at +30%: re-run any of them at 30 (commands above), at 15, or leave them as reported? Default: leave them.
