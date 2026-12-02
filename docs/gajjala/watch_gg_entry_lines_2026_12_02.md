# 🎯 GG's own entry on every 👀 Watch card — lines + one served word (2026-12-02)

Spec: `ggentry` revision 2 (packages be-engine, be-wire, fe-chart, fe-face, seam). Display only. **UNMEASURED. Not
advice.** No alert, push, gate, sort, lane, ledger or paper trade reads any of it.

**Scope: ✅ inside Gajjala's playbook** for the numbers and the state words (his stored trigger / stop, the 🚩 card's
own pill). 🟡 two pieces are Watch-only readings, both HIS CALL: the tail "wait for his pull back" (#2) and "under GG's
stop" (#8). 🔴 nothing: no "too extended" number, no threshold anywhere.

## His words

Ajay 2026-12-02 ~11:50 ET, verbatim, with a screenshot of the 👀 Watch card for STEM:

> "Like stem for example looks really good  to enter but pull back is what GG rules say.. Show me GG based entry atleast
>   So I stay away"

Same morning, earlier: "I am entering on bull flags today and getting wrecked".

## What shows

**On the chart** (every frame that has bars — 1-min, 5-min, 15-min, the ⤢ view): GG's STORED trigger and stop of the
card's first one or two carded setups, from the 🚩 pass's own read.

| Look | When | Label |
|---|---|---|
| dashed **green** (`gg_enter`) | the 🚩 card's own entry rule holds (`tab.is_entry_plan`: A+, or forming AND ready, trigger above the stop) AND the read is fresh AND the tile is live (not stale) AND the last close is not under the stored stop | "🎾 GG entry 1.56" · on a ready 💋: "💋 GG pull-back 1.84" |
| dashed **grey** (`gg_level`) | everything else with a trigger — a rule failed (partial), a break that was not A+, not ready, triggered earlier, a stale read, a stale tile, under the stop | "🎾 GG trigger 1.56" |
| dashed red (`stop`) | the stored stop, when it is a number above 0 | "🎾 stop 1.43" |

The first pair may stretch the price scale (the 🚩 card's behaviour); the second pair carries `ctx` and never moves
it — it is drawn only where it already falls. A level farther than one series-height from the bars is not drawn; the
word carries it.

**On the card** (one chip, the last thing in the card's `.ggw-prov` row — ONE line + ellipsis in the fitted grid, the
whole sentence on hover, in the ⋯ fold and in ⤢). It LEADS with the 🚩 card's own state pill, then "now" + the
distance, then the missed rules. First matching row wins:

| # | When | Example (served verbatim by the engine, pinned in tests) |
|---|---|---|
| 1 | the read is frozen (older than two passes, in window) | `⚠️ 🎾 GG's last read 10:15 · trigger 1.56 · stop 1.43 · risk 8.3%` |
| 2 | no last price / the tile is stale | `🎾 broke — not A+ · trigger 1.56 · stop 1.43 · risk 8.3% · missed: K3 volume dried up in the base` |
| 3 | last close strictly UNDER the stored stop | `🎾 now 4.36 · under GG's stop 4.65 · broke — not A+ · missed: K3 volume dried up in the base` |
| 4 | an entry look (green line) | `💋 forming — ready: the next bar that closes above 1.84 · now 1.80, 2.2% under GG's pull-back entry 1.84` |
| 5 | partial + broke (a break that was not A+) | `🎾 broke — not A+ · now 1.87, +19.9% over GG's trigger 1.56 · missed: K3 volume dried up in the base · wait for his pull back` |
| 6 | every other read | `🎾 partial · now 0.1756, 6.7% under GG's trigger 0.1882 · missed: K3 volume dried up in the base` |

Row 5 ends with "his pull-back entry 💋 1.84" instead of "wait for his pull back" when the same card draws a ready 💋
pull-back entry as its second pair. A `forming` read over its trigger (stamped) adds "no bar has closed above its
trigger".

**The ⋯ fold**: one line per pick ("🎾 Reversal Squeeze — {pill} · {plan}"; a third pick "· not on the chart"), "🚩 read
as of HH:MM ET", then the note (what green / grey mean, GG's own chase quote, "Display only", UNMEASURED; the owner's
body-close rule is quoted verbatim from `break_rule.rules_line()` only when a drawn read is stamped).

## Where every word and number comes from

| What | Source (worktree file:line at the build) |
|---|---|
| trigger / stop price + broker-grid text | `chart_maps/gajjala/tab.py:1465` `_tile_lines` (unchanged; only label + tone replaced) |
| the state pill | `tab.py:865` `state_label`, or the row's served `tags.setups[].state_label` when its `state` equals the read's (D10 ring answer); `" · UNMEASURED"` cut once |
| the plan sentence | `tab.py:1491` `plan_text` (verbatim, never corrected) |
| entry look | `tab.py:1452` `is_entry_plan` + `gg_entry.fresh` + `gg_entry.under_stop` + the tile not in the stale set |
| strict "under the stop" | `detectors.py:231` `stopped_after`'s own `<` compare |
| distance | `alerts.py:310` `chase_text`'s formula `(last / trigger − 1) × 100`, printed by `tab.py:365` `_pct` |
| prices | `tab.py:341` `_px`; last close = `gajjala_watch/levels.py` `_last_close` of the stored 1-min frame |
| glyph / setup label | `gajjala/constants.py:300` `SUBS`; `tab.py:2247` `_setup_label` |
| GG's chase quote | `gajjala/constants.py:516` `MY_A5_TEXT` ("No hard rule, will depend on the strength and candle size.") |
| body-close words | `break_rule.py:64` `stamped`, `:174` `hint_no_break`, `:199` `word`, `:217` `rules_line` |
| every typed word | `gajjala_watch/gg_entry.py:50` `WORDS` (no digit in any value) |
| the cap | `gg_entry.py:38` `MAX_PAIRS = 2` (MINE — HIS CALL #1) |
| `stopped` skipped | `gg_entry.py:39` `SKIP_STATES` (HIS CALL #9) |
| kill switch | `gg_entry.py:32` `ON` |
| the one read | `gg_entry.py:352` `blocks` → `tags._find_reads` with `READ_FIELDS` (`:43`), through `gg_entry._store()` = `store.default()` (never `tags._store`) |
| wiring | `gajjala_watch/payload.py:232-233` `GG_ENTRY_MODULE` / `GG_ENTRY_KEY`; `:1326` `_gg_entry_section`; `:1356` `_apply_gg_entry`; call sites `:1457`, `:1460` |
| FE tones | `frontend/src/lib/chartMaps.ts:809` union; `:2931` label priority; `:3371-3372` colours; `:2756` `ctx` never moves the scale |
| FE chip / fold | `frontend/src/components/GgwGgEntry.tsx` (prints served strings only) |

## What it never does

No gate, no alert, no push, no sort, no filter, no lane, no ledger row, no paper trade, no Auto-Pilot read. No new
threshold: the distance is printed, never judged. Nothing is added to `info`, `legend`, `sections`, the roster or any
top-level key. A name with no block has NO `gg_entry` key and its `lines` stay `[]`.

## The seam (pinned by `backend/tests/test_gajjala_watch_gg_entry_golden_2026_12_02.py`)

- `payload.GG_ENTRY_KEY == gg_entry.ROW_KEY == "gg_entry"`; `payload.GG_ENTRY_MODULE == gg_entry.__name__`.
- `gg_entry.TONE_ENTRY` / `TONE_LEVEL` / `TONE_STOP` are members of the FE `CmLineTone` union (read from
  `chartMaps.ts`); `CmLine` declares `ctx?: boolean`.
- The golden `frontend/src/lib/__fixtures__/ggwGgEntry.golden.json` is a fresh build of the REAL `payload.build`
  (seven names: broke-over STEM, partial-under SRTM, ready 💋 KFLY, under-stop OMH, two-pair TWOP, invalid-only INVD,
  no-read NORD); the FE board test `GajjalaWatchBoard.ggEntry_2026_12_02.test.tsx` renders the SAME file through the
  real `GajjalaWatchBoard`.

**Key-for-key diff, `gg_entry.ON` False vs True** (fixture AND the live body of the measure below) — the ONLY paths
that differ:

```
rows[i].frames[j].tile.lines
rows[i].gg_entry
```

The two names without a block are deep-equal ON vs OFF; every top-level key is equal.

## Measured cost (2026-12-02 13:16 ET, in window, live board of 72 names)

Throwaway container (never `cheetah-market-app-api-1`), read-only wrappers on every collection (a write raises):

```bash
docker run -d --rm --name verify-ggentry --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e PYTHONDONTWRITEBYTECODE=1 -v /Users/ajay/clinet-test/.wt-ggentry/backend:/app -v /Users/ajay/clinet-test/.wt-ggentry/frontend:/frontend -w /app cheetah-api:latest sleep 1800
docker exec -w /app verify-ggentry python -m scripts.watch_gg_entry_probe_2026_12_02 --measure
docker stop verify-ggentry
```

`payload.build` alternates fast / slow on every other call (feature OFF too — predates this build), so the arms are
PHASE-BALANCED: each repeat runs off, on, on, off, then the same four slots with the feature OFF throughout as the
placebo. 20 repeats, 2000 seeded resamples (seed 20261202) of the paired differences, 13:44 ET, two runs:

| | run 1 | run 2 |
|---|---|---|
| **added (ON − OFF)**, median ms [95%] | **+3.0** [+1.6, +7.3] | **+3.5** [+2.5, +15.1] |
| placebo (OFF − OFF, same slots) | −0.4 [−0.9, +1.0] | −0.0 [−0.7, +2.5] |
| per name (72 names) | +0.04 ms | +0.05 ms |

**Verdict: about +3 ms per Watch GET (~3% of a ~105 ms build), separable from the placebo.** (The first fixed-order
run reported +11.4 ms [−22.6, +29.1]; that order put ON in the other phase every time — verify pass 2 caught it.) The new read itself: **1.0 ms** median
(95% [1.0, 1.1]). Reads finds per GET: OFF 2 → ON 3 (**+1**, as designed).

Coverage of that same body: names 72 · with a stored read 51 · fresh 51 · with a block **21** · pairs per card
{1: 18, 2: 3} · served state {broke 7, partial 7, forming 3, triggered 2, under_stop 2} · **entry looks 0** ·
under-stop 2 · reads with no stop 1 · GG lines outside one series-height 0 · longest chip 178 characters.

Earlier probes the same day (spec §1.5, read-only, sub-second): ~11:50 ET — 74 Watch tiles, 51 with a stored read,
23 none; eligible setups per name none 31 · one 16 · two 4 · three+ 0; 2 eligible reads with a trigger and no stop.
12:17 ET (critic) — 25 eligible picks: partial no break 12 · partial + broke 7 · forming 4 (0 ready) · triggered 2;
3 under the stop. ~12:35 ET (every stored tile doc with a read of today, 86 names): 38 eligible picks — partial no
break 16 (2 under the stop) · partial + broke 17 (6 under) · forming 3 (1 ready, under its stop) · triggered 2;
`is_entry_plan` true on 1 of 38; longest pill 126 characters.

Re-run the fixture (hermetic, no Mongo): `cd backend && .venv/bin/python -m scripts.watch_gg_entry_probe_2026_12_02 --fixture`
(`--write` regenerates the golden).

## A discrepancy, stated

The task said the stored read is "the same read the ▸ Gajjala's rules panel prints". It is not the same object: that
panel is an on-demand LIVE re-run (`gajjala_watch/run_rules.py`). The stored read exists only for names on the 🚩 pass
list (51 of 72 at 13:16). For STEM the two agreed. This build uses stored reads only → names with no stored read show
nothing new (HIS CALL #10).

## Critique ledger (spec §R)

| C# | Finding | Disposition |
|---|---|---|
| C1 | chip + line could not tell "GG entry ahead" from "a rule already failed" | fixed — the chip leads with the 🚩 pill; green only for an entry plan |
| C2 | a second caller of `tags._store` doubled four find pins | fixed — `gg_entry._store()` = `store.default()`; +1 find measured |
| C3 | price under the stop printed as "under his trigger" | fixed — row 3 (strict `<`, the engine's own compare) |
| C4 | the chip ate chart height in the fitted grid | fixed — one line inside `.ggw-prov`, full sentence on hover / fold / ⤢ |
| C5 | the BE command ran zero tests | fixed — the Watch-subset and full-suite lines with the cache purge |
| C6 | the note credited GG with the owner's body-close rule | fixed — `break_rule.rules_line()` quoted verbatim, only when stamped |
| C7a | `True` counted as a trigger | fixed — `ledger._num` (a bool is None) |
| C7b | stop 0 / negative contradiction | fixed — no line, `plan` verbatim |
| C7c | a ban on `—` that a word carries | fixed — the ban is on a missing price print |
| C8 | "candles shrink to about half" wrong | fixed — one pair may stretch up to 3×; the second pair is `ctx` |
| C9a | `stopped` skipped while 🎯 says "A+, then stopped" | HIS CALL #9 |
| C9b | git inside pytest fails in the container | fixed — no git in any test |
| C9c | `block()` dropped a tile with no `session` | fixed — the wire owns the session rule |

## UNMEASURED

This is a DISPLAY of his rule, not a signal. Priors (memory): no entry-timing variant has beaten GG's own trigger
after costs (alt entries NOT SHOWN 2026-11-25; alt formulas nothing after costs; burst vs A+ ≈ −2R after costs
2026-11-27), and "neither waiting nor chasing pays after costs" (2026-11-26). "Wait for his pull back" is his own
sentence, not a measured edge. Nothing here may be worded as one.

## HIS CALL (built with the default named first)

1. Cap: 2 pairs per card — or 1, or 3.
2. Tail "wait for his pull back" on a break that was not A+ sitting over the trigger — or facts only.
3. Word order: the 🚩 state words first, then now + distance, then the missed rules — or the distance first.
4. Chart label "GG entry" only when the 🚩 card's own entry rule holds; "GG trigger" otherwise; "💋 GG pull-back" on a ready 💋 — or one label for all.
5. Look: entry dashed green, level dashed grey — or one colour, or the 🚩 card's solid green TRIGGER.
6. The setup's own glyph leads the label, not 🎯.
7. Pull-back wording on 💋 Kiss & Fly only — or a ready 🚩 Bull Flag too.
8. "under GG's stop {S}" in amber when the last close is strictly under the stored stop — or hide those lines, or plain distance words.
9. `stopped` reads: not drawn, no chip — or a grey level with the 🚩 card's "stopped" words.
10. Cards with no GG entry / no stored read: unchanged — or a quiet "GG: no entry now"; and whether to add those names to the 🚩 pass.
11. A frozen read: grey + ⚠️ + its clock, no over / under — or draw nothing.
12. A `triggered` read: the card's own tag words, grey line — or green while it holds over the trigger.
13. Scale: the first pair may stretch it; the second never does — or no GG line ever moves it.
14. Fitted grid: one line + ellipsis — or let it wrap.
15. A ▾ checkbox to hide the GG lines — not built.

Also not done here: today's measure found **0 entry looks** on the live board — every drawn line was grey at 13:16 ET.
