# 🇯🇵 BNF 25-day dip — Chart Maps tab (2026-12-10)

🔴 **Outside Gajjala.** Display only: no push, no gate, no lane, no order. **LEAD, not proven.**

## The asks, verbatim

- 2026-12-09 (the study): "can you back test this strategey" — the video YouTube H82q1Dk1IjI, with its four steps
  pasted by Ajay.
- 2026-12-10 (the tab, relayed by the workflow — HIS CALL #1 in the spec): "Creat a new tab for BNF's strategy" —
  after the report that the quick test shows some edge but is not proven. The tab ships WITH its honesty line.
- 2026-12-10 (the run's own question): "Did we ever figure out a volume rate number we wanna use?" — answered in
  words in the spec §0.1: no number has held up. The only volume number in this tab is the 2× below, which is mine.

## The rules — which numbers are BNF's and which are mine

| # | rule | numbers | whose |
|---|---|---|---|
| 1 | close at least 20% under its 25-day simple average | `SMA_N` 25, `DEV_MIN_PCT` 20 | BNF (the video) |
| 2 | a signal candle the same day: volume ≥ 2× its PRIOR 20-day average AND lower wick (min(open, close) − low) ≥ 50% of the day's range | `VOL_N` 20, `VOL_MULT` 2.0, `WICK_MIN_FRAC` 0.5 | **Cheetah defaults — mine, HIS CALL #10.** The video says "volume spike" and "long lower wick" |
| 3 | the measured trade buys that close; stop = that day's low | — | the video |
| 4 | target = the 25-day average (the study reads the PRIOR day's average, so it moves every day) | — | the video |

`MIN_BARS = SMA_N + VOL_N` = 45 (derived). Every threshold lives once, in `backend/chart_maps/bnf_dip.py`; the tab,
the served words, the FE headers (`payload.thresholds`) and the shipped study all read it by name, at call time.

## Engine — one detector

`backend/chart_maps/bnf_dip.py` (PURE: numpy / pandas only):

- `prep(frame)` — sorted, de-duplicated (`keep="last"`) copy with `sma`, `dev`, `av20`, `wick`, `volx`. **No row is
  dropped.**
- `dip_mask`, `signal_mask` — thresholds default to `None` and read the constants at call time.
- `read_last(frame)` — the last row as finite-or-None values: `close, low, sma25, dev_pct, vol_x, wick_pct, dip,
  signal, entry, stop, target, risk_pct, reward_pct, reward_risk`. `signal` also needs `close > low > 0`. Flags are
  decided on unrounded values. No NaN / inf leaves it.

Two guards against the 12-09 code (they differ only where it produced inf or a ratio off a bad bar):

1. a zero (or missing) prior average volume → unknown, never a signal (12-09 divided by zero: `inf ≥ 2` was a signal);
2. a zero-range or inverted day, or a body outside the day's range → wick unknown, never a signal.

The tab (`chart_maps/bnf_dip_tab.py`) and the study (`scripts/bnf_25dma_quick_study.py`) both import it; a test
(X1) proves the tab's read at every cut day equals the study's mask, and a frozen verbatim copy of the 12-09 code
equals the engine on seeded frames (D3).

## The tab — `GET /chart-maps/bnf-dip`

Universe: the latest scan's rows only (what the study used). Frames: `prices.bulk_cached_frames` in
`OT.FRAMES_CHUNK` chunks — a find, never a fetch. Closed bars only (`KL.closed_frame`): a bar dated the session or
later is never read; the session rolls at `KL.ROLL_AT` (20:00 ET), so from 16:00 to 20:00 the tab still shows the prior
close.

Read order, one clean frame per name: **no_bars → short (< 45) → stale (last bar before `KL.prev_market_day`) →
suspect (`FAL._suspect`, a 5× one-session close move in the last 252 sessions) → ok.** A held name is counted and
named, never a row. An ok name is a row when its last close is a dip: section `signal` (a signal candle on that
close) else `watch`. Order: signal first, deepest `dev_pct` first, ties A→Z.

`missing_sessions` — how many of the last 45 market days (house calendar) the name has no bar on. Such a name is still
read and listed, marked "gap" (HIS CALL #21). Only a hole in the last 25 sessions stretches its 25-day average back
past 25 sessions; a hole 26–45 sessions back leaves the average untouched but still marks "gap". 2026-12-10 refix: the
served data line said every gappy name's average reached back further — reworded to this (the count stays over 45,
matching the FE gap title).

Payload: `status, tab, label, session, expected_as_of, built_at, stale_scan, scan_as_of, display_only, headline,
thresholds{sma_n, dev_min_pct, vol_n, vol_mult, wick_min_pct, min_bars}, sections[{key, label, count, empty}],
counts{universe, read, no_bars, short, stale, suspect, signal, watch, thin, gappy, gappy_listed, unread_unnamed},
lines{honesty, rules[6], measured[], data[], rr_note, source_url}, measured (the 12-09 json), rerun (the re-run json
or null), rows[{symbol, name, is_etf, section, as_of, close, sma25, dev_pct, vol_x, wick_pct, entry, stop, target,
risk_pct, reward_pct, reward_risk, liquid, missing_sessions}], unread[{symbol, state, reason}]` (at most
`OT.UNREAD_LINES_MAX` per state). Warming → `retry_sec`; error → `reason`; same keys, zero counts. `entry` is the
payload key; the FE column reads "Signal close" (it is the price the trade was measured at — it has passed).

Memo: one background build per (session, scan key), stale-while-revalidate inside a session, an older session never
served, failures back off `FAL.FAIL_RETRY_SEC`. The build reads the shared scan through the tab's own `_scan_source`
(audited in `tests/test_scan_offloop_2026_09_30.py`) and never writes to it.

## Measured — the 2026-12-09 quick run (from `backend/scripts/bnf_25dma_measured.json`)

The json is PARSED from the byte copy of the research `results.txt`
(`backend/scripts/bnf_25dma_quick_results_2026_12_09.txt`) by
`python -m scripts.bnf_25dma_quick_study --from-results scripts/bnf_25dma_quick_results_2026_12_09.txt --json scripts/bnf_25dma_measured.json`.
Universe: 2,096 current scan names by its README (the frames read were not saved), up to 2 years of daily bars, 0.2%
round-trip cost, 20-session max hold. SURVIVORSHIP.

| line | n | avg / trade | 95% CI (by week) | notes |
|---|---|---|---|---|
| primary 20% / 2× / 50% | 238 | +3.06% | +0.90 to +5.73 | median −3.81%, won 34%, target 29%, stop 63%, +0.31R, held 7.4d |
| same dip, no candle (placebo A) | 5,714 | +0.65% | −0.41 to +1.81 | median −2.07%, won 16%, stop 84% |
| same dip, no candle, stop width matched (draw 1) | 4,246 | +1.26% | −0.56 to +3.30 | median −4.49%, won 31%, stop 66% |
| first half of dates | 119 | +3.37% | +0.55 to +7.59 | |
| second half of dates | 119 | +2.74% | −0.55 to +6.34 | spans zero |
| minus 5 best | 233 | +1.76% | −0.12 to +4.21 | spans zero |
| minus 10 best | 228 | +0.90% | −0.63 to +2.77 | spans zero |
| 15% deep | 442 | +1.80% | +0.42 to +3.47 | no-candle placebo n=12,403 +0.31% [−0.51 to +1.15] |
| 20% deep | 238 | +3.06% | +0.90 to +5.73 | no-candle placebo n=5,714 +0.65% [−0.41 to +1.81] |
| 25% deep | 123 | +4.23% | +1.27 to +7.91 | no-candle placebo n=2,653 +0.93% [−0.49 to +2.47] |
| 30% deep | 60 | +8.22% | +2.94 to +14.10 | no-candle placebo n=1,202 +1.77% [−0.02 to +3.83] |
| loose 1.5× / 40% | 652 | +0.91% | −0.62 to +2.65 | its placebo A +0.68% [−0.44 to +1.92] — no better |
| candle's share, the 12-09 diff line (draw 4) | | +1.94% | +0.25 to +3.90 — **NOT served** | draw 4's own average (derived) +1.12% |
| candle's share vs the PRINTED matched draw (draw 1, derived) | | +1.80% | — | |

Stop distance of the signals: median 6.1%, p25 4.4%, p75 9.3%. The table above was rendered from the json, not typed;
`tests/test_bnf_25dma_quick_study_2026_12_10.py` S1 pins json == parse(results), and the tab serves no typed figure
(T9 tokenizes `bnf_dip_tab.py`).

Served (ⓘ fold, `lines.measured` 1–7): the primary line; the candle's share as two single draws (+1.80% and +1.94%)
with NO interval; minus-5 and minus-10 with "spans zero"; both halves; the depth ladder each beside its own no-candle
placebo ("a deeper dip sits farther from its target, so both rise"); the loose variant beside its placebo; "5
variants were looked at. No delisted names, no out-of-sample split — a frozen study is still owed."

`lines.rr_note` (the R/R header's hover): every row is 20%+ under its target, so R/R reads large on every row; measured:
29% reached the target, 63% hit the stop, +0.31R a trade.

## Four defects of the 12-09 run

1. **The +1.94% is against a draw nobody printed.** `diff.py` imports `checks` (three printed draws off ONE
   `default_rng(9)`) and calls `placebo_matched("any")` a FOURTH time on the advanced generator. Against the printed
   draw the share is 3.06 − 1.26 = 1.80; the diff line's own draw averaged 1.12. The 12-09 interval holds none of that
   draw-to-draw noise — it is not served.
2. **The best trade exits across a missing session.** REPL signal 2026-07-29; the cache has no REPL bar on 2026-07-30;
   the next bar (07-31) opens 11.379 → +110.1%. That one trade is 0.46 of the 3.06 points (2.61% without it). CAPR
   lacks 2026-07-29. Nothing in the 12-09 study checked for holes; `rolling(25)` counts rows, not sessions.
3. **Mid-series rows were removed under a positional walk** (`dropna` on `sma` / `av20`), so the bars either side of a
   removed stretch became neighbours in the trade walk.
4. **2,096 names and "2 years" are typed from the README** — the frames read and names with 60+ rows were never
   saved; JBLU (a top-10 trade) has one year of bars.

The 12-09 run cannot be reproduced byte for byte: no `daily.pkl` / `ev20.pkl` survives, and the 2-year cache window and
the scan universe both roll daily.

## The port — `backend/scripts/bnf_25dma_quick_study.py`

One file = `bnf.py` + `checks.py` + `diff.py` + `dump.py`, the detector imported. Four differences from 12-09:

| 12-09 | port | why |
|---|---|---|
| `dropna` removed rows | rows stay; `usable` is a mask | adjacency |
| `av20 == 0` → `inf` → a signal | unknown, never a signal | the detector's guard |
| frames as cached | `OT.clean_frame` first, as the tab does | one population for tab and study |
| raw `len >= 85` in the checks, prepped `len >= 60` in the run | `eligible` (60 usable sessions) for both | one rule |

New in the port: ONE generator for placebo draws 1–4 in the 12-09 order with draw 4's own line printed; `many_draws`
over `MATCH_SEED_N` = 20 fresh generators (seeds 9–28 — my harness count, not a rule); a path check marking every
signal trade whose path from signal bar to exit bar crosses a missing session (house calendar
`market_hours.reminder.ALL_HOLIDAYS`, 2025–2027 — an earlier path is "not checked", never a hole). `--dump` and
`--frames` refuse 09:30–16:00 ET (`scripts.gajjala_study.refused_window`).

**2026-12-10 — re-run audit fixes.** (1) The many-draw block is also run on the CLEAN trades only (exit on
consecutive sessions; a trade that fills across a missing session is out) and written as `multi_seed_clean`
(`seeds`, `first_seed`, `n`, `diff_mean_pct`, `diff_min_pct`, `diff_max_pct`, `above_zero` = draws whose lower bound
is above 0). Per seed the placebo draw is the same as the full block's (the same stop widths); only the BNF side
drops the crossing trades. The tab prints it in the same served line, right after the full figures; a json without
it prints `CLEAN_DRAWS_NOT_RUN` (no number), a damaged one makes the whole re-run block unavailable. The contract
requires it in `bnf_25dma_rerun.json`. (2) A frame the tab holds out as suspect (`FAL._suspect`, the price layer's
split guard, the same call `bnf_dip_tab.read_one` makes) is skipped by the study too and counted:
`suspect_skipped_n` and `suspect_skipped` ([symbol, date of the move]) in the json, the line
`suspect frames skipped:` in the results text. Tests: `backend/tests/test_bnf_clean_draws_2026_12_10.py`.

## The re-run — recipe (MAIN SESSION, spec §5 step 3)

Throwaway container only (never the live api / cron; `--cpus 2`; tree read-only; `/out` writable), after 16:00 ET:

```bash
python -m scripts.bnf_25dma_quick_study --dump /out/daily.pkl
python -m scripts.bnf_25dma_quick_study --frames /out/daily.pkl --end 2026-12-09 --out /out/bnf_25dma_rerun_results.txt --json /out/bnf_25dma_rerun.json
```

Copy both outputs to `backend/scripts/`. The tab then serves `lines.measured` 8–10 (bars through, names read, eligible
names, trades, average and interval; the candle's share over 20 draws — mean, min, max, draws clearing zero; trades
across a missing session and the average without them). Sanity: REPL 2026-07-29 must be in the "across a missing
session" list.

**Re-run numbers:** _to be filled by the main session — n, average, interval; frames read / eligible; many-draw mean,
min, max, above_zero; crosses_hole_n with the names; the clean-path line._

## Caveats (served in the ⓘ fold, few words)

- LEAD, not proven. Most trades lose (median −3.81%, 63% stopped); a few big winners carry it — minus the 5 best the
  interval spans zero; minus 10 it is +0.90%.
- The second half of the dates spans zero.
- Survivorship in its full sense: only names still in today's scan were tested; delisted, dropped and thinned-out
  names are missing — which flatters any buy-the-crash rule.
- 5 variants were looked at; no out-of-sample split.
- Not a Gajjala rule. Not advice.

## HIS CALL (spec §7)

- **#9** The tab ships before the frozen study (the 12-09 note said no tab without one).
- **#10** 2× volume, 50% wick, prior-20-day average are mine, not BNF's. The looser 1.5× / 40% read no better than the
  dip with no candle.
- **#11** Minimum history 45 sessions (25 + 20). The study only traded names with 60 usable sessions.
- **#12** Closed bars only: a signal appears from 20:00 ET and sits through the next session; the study bought AT that
  close. A next-open entry is unmeasured.
- **#13** The price-jump guard holds a name out — the study did not use it, and a real collapse can trip it.
- **#14** Universe = the scan's rows only, as the study. ETFs are shown with a mark (LABU was a top-10 trade).
- **#15** Label "🇯🇵 BNF 25-day dip", key `bnf_dip`, slot right after 🪫 Oversold.
- **#16** One visible line on landing: "🔴 Outside Gajjala — LEAD, not proven." Drop even that?
- **#17** Which run headlines: both are served, labelled; the 12-09 "+1.94% (CI +0.25 to +3.90)" is not.
- **#18** The frozen study (delisted names, out-of-sample split, next-open entry) — still owed.
- **#21** Names with a missing session are listed with a "gap" mark — or hold them out?
- **#22** Trades across a missing session (REPL +110.1% is one): which average headlines, and does the word stay LEAD if
  the clean interval spans zero or the many-draw share is not above zero?
- **#23** A "signal on MM-DD" mark on 👀 rows — not built (needs a look-back length, a new number). The label says
  "no signal candle on this close".
- **#24** The R/R column reads large on every row by construction — kept, with the measured rates on its header; or drop
  it?

## Files

`backend/chart_maps/bnf_dip.py` · `backend/chart_maps/bnf_dip_tab.py` · route in `backend/chart_maps/api.py` ·
`backend/scripts/bnf_25dma_quick_study.py` · `backend/scripts/bnf_25dma_quick_results_2026_12_09.txt` ·
`backend/scripts/bnf_25dma_measured.json` · tests `backend/tests/test_bnf_dip_2026_12_10.py`,
`backend/tests/test_bnf_25dma_quick_study_2026_12_10.py` · fixture `backend/tests/fixtures/bnf_dip_served_2026_12_10.json`
(rewrite with `BNF_FIXTURE_WRITE=1`) · guards widened in `backend/tests/test_key_levels.py` (`ALLOWED`) and
`backend/tests/test_scan_offloop_2026_09_30.py` (`AUDITED_SHARED_CALLERS`).
