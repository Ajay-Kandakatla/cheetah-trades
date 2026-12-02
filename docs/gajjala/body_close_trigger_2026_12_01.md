# 🕯 Body-close trigger (2026-12-01) — the core

**Status: UNMEASURED.** A rule change by Ajay's word; no study in this app says it wins or loses.

## His words

Ajay 2026-12-01, on a 5-minute chart where one wick touched TRIGGER 1.98 and the candle closed back at ~1.82:

> "For triggers Ineed the candle body to go over not the wick"

Scope: "Everything". To the 5-minute body close: "Sure lets do it".

## Whose rule (🟡)

Inside GG's latitude, **not his default**:

- verified_rules **E1** (confirmed first hand, his call): GG enters "right at the break" intrabar by default; sometimes
  he waits for the bar to close — "no hard rule, will depend on the strength and candle size".
- S8 1:40:56–1:41:55 (playbook.py): "I'll enter right at the break [of the previous bar's high]; sometimes I wait for
  the bar to close and **enter in the next bar**." GG's own bar-close entry is the NEXT bar, never the closing bar's
  close.

The body-close rule is **Ajay's**. No served word calls it "GG's entry".

## The one engine

`backend/chart_maps/gajjala/break_rule.py` (new, pure: imports `constants` + the standard library only):

| name | what |
|---|---|
| `over(o, h, c, level, mode=None)` | THE predicate. wick: high > level · body_close: `body_px(o, c)` > level. Strict. |
| `bar_over(F, i, level)` | `over` on bar i of a detector Frame |
| `mode(override)` / `using(m)` | the live mode (read at call time; junk → body_close, fail closed) / a block under one mode, always restored |
| `live_is_body()` | THE RULE as it runs now — takes no argument |
| `stamped(obj)` / `copy_stamp(src)` | about ONE object: `break_on == "body_close"` / a writer's copy of `break_on` + `break_close` |
| `stamp()` / `read_stamp(close)` | `{}` in wick, `{"break_on": "body_close"}` in body · `{"break_close": close}` on a read that broke |
| `buckets(bars_1m)` | the grader's 5-minute buckets, pinned EQUAL to `supply_demand.timeframes.resample_ohlcv` |
| `WORDS`, `word`, `track_line`, `rules_line` | every new sentence, typed once |

There is no `is_body`: round 1's `is_body(None)` meant "the live mode", so a missing block read as stamped. A source
test bans a bare `is_body(` call under `backend/chart_maps`, `trading`, `supply_demand`, `scripts`.

## The constants (`constants.py`, one block before the 🔀 blinker block)

| constant | shipped | the other value does |
|---|---|---|
| `BREAK_ON` | `"body_close"` (Ajay 2026-12-01) | `"wick"` = every byte of the old rule (the revert) |
| `BREAK_BODY` | `"close"` — close > trigger, strict (MINE, HIS CALL) | `"body_top"` = max(open, close) > trigger: a red bar that opened above and closed under is a break |
| `BREAK_BAR_UNDER_STOP` | `"invalid"` (MINE, HIS CALL) | `"valid"` = an entry bar that traded under the stop and then closed above the trigger is a break; later bars still stop it |
| `BREAK_ENTRY_PX` | `"next_open"` (MINE, HIS CALL; GG "enter in the next bar") | `"trigger"` = GG's trade math after the confirming close (the 🏁 grader, WP-D) |
| `BREAK_STUDY_ON` | `BREAK_MODES[0]` = `"wick"` | derived: the studies of record measured the wick entry; the study scripts name it (WP-F: `scripts/gajjala_study.py`, `scripts/gajjala_replay.py`, `scripts/gajjala_examples.py`, `scripts/si_cradle_squeeze_study.py`) |
| `BREAK_FRAME_MIN` | `int(RUN_BASE_FRAME.rstrip("m"))` = 5 | derived: the candle he reads (GG T1) |
| `BREAK_ASK` | his sentence, verbatim | — |

No env var reads any of these.

## What a wick-only bar becomes (reading "A" — no new number)

A bar that only wicks over the level is **not a break**. The setup's own rule goes on:

| setup | the wick bar becomes |
|---|---|
| 🚩 Bull Flag | a pullback bar — K3 depth, K3 volume and K4 judge it; the next trigger = its high, the next stop = its low |
| 💋 Kiss & Fly (and near-kiss) | a pullback bar (K3, K4, K5a judge it) |
| ➖ Fade (5m and 15m) | a base bar — the base high (the trigger) rises to its high |
| 🌀 VCP | the cycle top moves to it — a new cycle when a confirmed pivot low sits between, else the same cycle with a higher top; the walk stops at the body break (C8 holds) |
| 🎾 Squeeze | the top moves to it and the quiet base starts over |

🌀 as-of count, as built (MAIN SESSION'S CALL, open): when the wick prints before the pullback low between is a
CONFIRMED pivot (`VCP_PIVOT_WINDOW` bars later), the read at the wick bar shows the COMPLETED cycles only — one less
than the bar before — and the next bar shows one more (2 → 1 → 3). The trigger on that bar and the next is the same
(it only ever moves up); only the shown count dips. Pinned by `test_vcp_iv_pivot_lag_…`.

`entry_event` in body mode: the close came last, so a trade under the stop came before it — the bar's low under the
stop → `invalid` ("stopped before the break — the entry bar traded under the stop before it closed above the
trigger"); the same-minute "ambiguous" case does not exist. `stopped_after` reads later bars only.

A body read carries `break_on: "body_close"`; once broke, `break_close` = the confirming bar's close (a fact about the
bar, never a fill). A wick read carries neither key (byte-identical to before).

## What the numbers say (descriptive, never an edge)

- 129 live pushed A+ claims with cached minutes (2026-10-19 → 2026-12-01, all 5m): the entry bar **closed above** the
  trigger on **82 (64%)**; **wick only on 47 (36%)** — 🌀 28 / 20 · 🎾 33 / 19 · 💋 17 / 7 · 🚩 3 / 1 · ➖ 1 / 0.
- That count only walks names that RANG. **Rings the new rule ADDS are not counted yet** (a wick bar becomes a
  pullback bar and the setup can ring later on a new trigger) — the count tool `scripts/gajjala_break_count.py` (WP-F)
  is to run before the deploy (§5.3).
- The one bar-close test on file — the 2026-11-24 alt-entry arm **C3** ("wait for a 5-min close at/above the
  trigger, buy the next bar's open") — traded 52% of 61, stopped 21%, −0.22R per alert vs GG's entry +0.03R: **NOT
  SHOWN different, TOO SMALL (9 dates)**. C3 used close ≥ trigger; this ships close > trigger. **UNMEASURED.**

## Revert

One word: `BREAK_ON = "wick"` in `backend/chart_maps/gajjala/constants.py`, then roll the container that rings too:

```bash
./deploy-cheetah-main.sh api frontend cron
```

(between ticks, `:x2`–`:x4`). Stored rows keep their own stamp and are graded by it.

## Legacy tests that pin wick-era bytes — `backend/tests/wick_era/<package>.txt`

- One entry a line: `test_file.py` (FILE level) or `test_file.py::test_name` (NODE level, every parametrization);
  text after ` # ` is the reason. Each package owns its own list file; nobody edits a legacy test file.
- `tests/conftest.py` holds two autouse fixtures below the DB guard (which is untouched):
  `_wick_era_module` (module-scoped — a FILE entry, so the module's OWN module-scoped fixtures are built on the wick)
  and `_wick_era_node` (function-scoped — a NODE entry). Both set `GC.BREAK_ON = GC.BREAK_MODES[0]` and restore it.
- A test fed by a module-scoped fixture must be listed at FILE level (a NODE entry cannot reach that fixture).
- `GG_WICK_ERA_OFF=1` disables both — the sweep that proves the lists exact: its NEW failures must be exactly the
  listed nodes plus at least one node inside every listed file.
- An entry is allowed only for a test that pins wick-era BYTES (a golden, an intrabar-order case, a served string),
  never to hide a real failure. Every NEW test runs on the shipped default.
- Self-test: `tests/test_gajjala_wick_era_selftest_2026_12_01.py` (FILE-listed in `selftest.txt`) and the node
  `test_gajjala_body_close_core_2026_12_01.py::test_wick_era_node_entry_sees_wick`.

## Tests

`backend/tests/test_gajjala_body_close_core_2026_12_01.py` (shipped default) — per setup (🚩, 💋, near-kiss, ➖ 5m,
➖ 15m, 🌀, 🎾, 🎾 K3S): wick-over/close-under and close == trigger are not breaks (N), close above = `aplus` then
`triggered` with `break_close`; the under-stop entry bar is invalid (N) and the `"valid"` flip; the red bar (N) and the
`"body_top"` flip; a failed wick continues each structure; the 🌀 scan (i)–(v) incl. a FROZEN copy of the 95202547
`_vcp_cycles` equal in wick mode on fixtures and 300 seeded random frames; `entry_event(mode="wick")` = the legacy
answers; prefix property in body mode; `BR.*` negatives; `buckets` == `resample_ohlcv`; the 🧪 G1 close half ==
`BR.over(mode="body_close")`; source guards.

## 2026-12-01 (main session) — the body-mode golden pair, the end-to-end test, the ✨

**Golden pair [C7].** `backend/tests/fixtures/gajjala/gg5_writes_body_close_2026_12_01.json` and
`gg5_board_body_close_2026_12_01.json`, pinned by `backend/tests/test_gajjala_body_close_golden_2026_12_01.py` on the
SHIPPED default (the file is in no wick-era list). Same day and same recipe as the GG5 identity goldens — that file's own
`scenario` and `_dump` (two real `run.run_pass`, LIVE and SHADOW, wall stamps / lease token / pid masked), hermetic:

    GG_WRITE_GOLDEN=1 python -m pytest tests/test_gajjala_body_close_golden_2026_12_01.py

The fixture day's break bar was checked, not assumed: GGA's Bull Flag entry bar (`detector_frames.BF_E`) CLOSES 11.20
above its trigger 10.97 (P2's high), so no bar was lifted; the day still holds one 🧠 (10:31) and one A+ (10:41).
The wick goldens stay untouched and wick-era listed; the two pairs together pin both modes.

Key-for-key diff against the wick golden (pinned by `test_every_leaf_that_differs_from_the_wick_golden_is_a_stamp_or_a_word`
— every differing leaf must be `break_on`, `break_close` or a string under a §3.9 word field; anything else fails):

| file | leaves wick → body | added | changed | removed |
|---|---|---|---|---|
| WRITES | 6111 → 6151 | 40: `break_on` 34 (every setup read of the three read docs per mode, the A+ claim, the 🧠 `push`), `break_close` 6 (GGA's broke reads + the A+ claim) | 6: the A+ push `body` (live sent + shadow `would_push`) and `items/0/text` — "closed 11.20 above the trigger 10.97 … (−3.5% from the close)"; the 🧠 push `body` (live + shadow) — "enter on a close above it" | 0 |
| BOARD | 16825 → 16825 | 0 (the tab serves no stamp key) | 234, words only: `title` 94 (🟢 marks, the A+ banner, sparks), `text` 60 (legend rows), `note` 30 (the A+ note), `hint` 20 (the breakout hint), `state_label` 12, `plan_text` 10 ("Entry on a close above"), `label` 6 ("BUY close >"), `rule_text` 2 (the 🏁 fold: `track_line` + the stamped count appended after today's words) | 0 |

No count, state, price, tile, order or grade leaf moved. Numbers above are from the regen of 2026-12-01 ~00:05 ET;
**the board words were still being written by WP-B (`be-words`) when it was taken — regenerate by the recipe once WP-B and
WP-F have landed, and re-read the diff test (it re-checks every leaf).**

**End to end.** `backend/tests/test_gajjala_body_close_end_to_end_2026_12_01.py` — detectors → `run.run_pass`
(→ `alerts.run_pass`) on a fake store → `ledger.alert_of` → `ledger.grade` → `audited_exits.t3_grade` / `t5_grade`:
the positive (one stamped ring; the 🏁 fills the OPEN of the first minute ≥ ring + `BAR_SETTLE_SEC`, R = fill − stop;
T3 / T5 on the grade's own R), the wick-only negative (no claim, no push) with its wick-rule control (the same bars ring
under `BR.using("wick")`), the unstamped-claim contrast, and the no-fill-before-the-ring invariant over every horizon and
every T3 multiple. Mutation-checked: a wick predicate fails the negative; `BREAK_ENTRY_PX = "trigger"` fails the R asserts.

**✨** `gajjala-body-close-trigger-2026-12-01` (his two messages verbatim, UNMEASURED, no digit outside his quote), placed
past index 102 directly above the 🩳 entry. **contracts.mjs** "🕯 body-close trigger (2026-12-01)" pins the switch, the
predicate, the five `BR.bar_over` searches, the stamp copy, the 🏁 branch, `LEDGER_GRADE_VERSION` 1 and the ✨; the
"🚫 Gajjala no-risk A+" block's `PLAN_ENTRY_HEAD` count moved 2 → 3 (WP-B's stamped-read head swap), re-pinned by line.

**Not done here:** the pre-deploy count (§5.3) — `scripts/gajjala_break_count.py` (WP-F) is built and not yet
run; it runs in a throwaway container on the branch outside 09:30–16:00 ET. `eod-audits/replays/test_replay_ggcheck.py`,
commits, push and the deploy are the main session's / HIS.
