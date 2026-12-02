# 🕯 Body close vs wick — the count tool (2026-12-01)

Ajay 2026-12-01, on a 5-minute chart where one wick touched the trigger and the candle closed back under it:
"For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".

Script: `backend/scripts/gajjala_break_count.py` (spec body-close rev 2 §3.7 / §5.3, WP-F, critic C4).
Tests: `backend/tests/test_gajjala_body_close_lane_scripts_2026_12_01.py`.

## What it is

A COUNT, both rules, on past sessions: for every name the 🚩 pass read that day (`store.scan_docs`), at every pass
clock, the detectors read the closed bars twice — once under the wick rule, once under the body-close rule
(`BR.using`). Per rule and setup the FIRST A+ read inside the A+ window (`alerts.window_reason`) is that rule's ring.
Each name / setup / session with a ring under either rule is one of:

| class | meaning |
|---|---|
| `same_bar` | both rules ring on the same entry bar |
| `later_bar` | both ring; the body-close rule on a LATER bar (a wick bar was not the break) |
| `removed` | the wick rule rings; the body-close rule never does that day |
| `added` | the body-close rule rings; the wick rule never does that day |
| `other` | both ring and the body-close bar is not the same or a later bar (an earlier bar, or another frame) |

The output JSON: the five counts per setup and in total (`counts`), the rings per rule and setup (`rings`), the
sessions, `names_read`, `skipped_cold`, `no_bars`, `faulted`, one row per counted name / setup (both rings' entry
bar, frame, trigger, stop and pass clock), the approximations in words, and a note. It answers the one question the
probe of spec §1.10 could not: how many rings the body-close rule ADDS (the probe walked only names that rang).

## What it is NOT

- Not an edge, not a win share, not an R, not a verdict — no such key exists in the output (a test pins it).
- Not the pass: the float is the cached read only (no Yahoo, no Massive, no fetch), K11 reads the minute-volume sum
  through the pass clock (not the snapshot the pass read), and the 🧠 one-ring-per-name rule, the freshness gate and
  the halts are not modelled.
- Not a fetch: bars come from the intraday cache only (`audited_exits.is_warm` for the day AND the prior market day,
  then `audited_exits.load_day_df`). A name without both days cached is counted `skipped_cold` and never loaded.
- Not a write: Mongo / cache reads only; nothing is stored, nothing is sent.

The body-close rule ships **UNMEASURED**. Whether the `added` / `removed` numbers change anything is HIS CALL (spec §7.14).

## How to run it

Outside 09:30–16:00 ET (it refuses inside the regular session on a weekday), in a THROWAWAY container on the branch
(the recipe of `scripts/gajjala_replay.py`; one container at a time), before the deploy:

```bash
docker exec -i -w /app <throwaway container> python -m scripts.gajjala_break_count --from 2026-10-19 --to <last session> --out /tmp/break_count.json
```

Smoke run: add `--limit 5` (the first five names a session). It prints the per-setup table and writes the JSON.
Sanity: its `removed + later_bar` on names that rang should sit near the 47 wick-only rings of spec §1.10.

`GC.BREAK_ON` is the same after a run as before it, also when it raises (`BR.using` + a `finally`).

## The studies of record stay on the wick

`gajjala_study.py`, `gajjala_replay.py` (through it), `gajjala_examples.py` and `si_cradle_squeeze_study.py` measured
the WICK entry; each pins it by name (`GC.BREAK_STUDY_ON`) so a re-run reproduces its published numbers, and names the
mode in its output (`break_on`). `gajjala_replay`'s stored docs keep their frozen keys (`store.REPLAY_KEYS`) — the mode
rides on replay.json only. `gajjala_si_ssr_replay.py` ("what would the live app do") follows the LIVE mode and prints
it.
