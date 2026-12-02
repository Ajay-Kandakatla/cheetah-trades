# 🕯 Body-close trigger — the served words (2026-12-01, WP-B `be-words`)

Ajay 2026-12-01, verbatim: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".
The engine (WP-A, `chart_maps/gajjala/break_rule.py`) now needs a closed bar's body over the trigger. This package
makes the card, the 🟢 marks, the ⏸ hint and the ℹ️ panel say so. **UNMEASURED** — the one bar-close test on file was
too small to tell. GG tag 🟡: his default is "right at the break"; the body close is Ajay's rule.

## One principle — which stamp a word reads (spec §3.8)

| word is about | reads | surfaces |
|---|---|---|
| ONE read | `BR.stamped(read)` — the read's own `break_on` | A+ / ready pill (`tab.state_label`), plan line (`tab.plan_text`), BUY line (`tab._tile_lines`), 🟢 ready / 🧠 armed words (`entry_marks.green_block`) |
| THE RULE | `BR.live_is_body()` — `GC.BREAK_ON` now | counts legend A+ / forming rows (`tab.count_legend`), A+ note (`tab._aplus_note`), 🎯 banner title (`tab.aplus_block`), ⏸ hint (`breakout_state.hint`), ℹ️ panel (`rules_info._gajjala_section`) |

A stored read from before the deploy has no stamp, so it keeps its wick words until the next pass rewrites it — the
truth about that read. Every body sentence is typed once, in `BR.WORDS`; every legacy literal stays where it was
(contracts.mjs pins source text), so an unstamped read and the wick mode keep every byte.

## What each surface says (body mode)

- A+ pill: "A+ — every rule met, the entry bar closed {close} above the trigger {trigger} · UNMEASURED" — `{close}` is
  the read's `break_close`. A stamped A+ with no `break_close` keeps today's pill (never prints a close).
- Ready pill: "forming — ready: the next bar that closes above {trigger} · UNMEASURED" (a forming read has no close).
- Plan line: "Entry on a close above {T} · stop {S} · risk {r}%" — only on an entry plan (`tab.is_entry_plan`); a
  no-risk / no-plan / non-entry read still says "trigger …".
- BUY line: label "BUY close > {tx}", tone `buy` and `text` unchanged (the PLAN row is named by tone).
- 🟢 marks: "ready — the next bar that closes above the trigger is the entry", "🧠 trigger armed — the next bar that
  closes above the trigger is the entry". Rows now carry a 4th element (the read's stamp); a 3-tuple or False keeps
  today's words; mixed stamps in one kind print two groups.
- Legend A+ / forming rows, A+ note (GG's verbatim S8 quote kept after it), banner "🎯 A+ — the bar closed above the
  trigger (your rule) · n · UNMEASURED" — never "GG's entry" in body mode.
- ⏸ hint: "No breakout yet = a 🧠 potential: no bar has closed above its trigger." `read_breakout` / `read_forming`
  are untouched and answer the same in both modes.
- ℹ️ panel: the 💋 line ends "entry when the very next bar closes above the kiss bar's high."; the Entry stop line
  gains `BR.rules_line()` (minutes from `GC.BREAK_FRAME_MIN`, no other digit).

No served key was added: the board payload's key set is identical in both modes (tested). No gate, threshold, count,
push or order reads any of these words.

## Judgement calls (no number involved)

1. The panel's rule line rides the existing Entry stop line instead of a 7th stop line — the legacy shape pins say
   `len(stops) <= 6` and they pin layout, not wick bytes.
2. The 💋 panel verb "closes above" (vs "trades over") is typed in `rules_info` — `BR.WORDS` has no key for it.
3. The A+ note keeps GG's verbatim S8 quote after the body sentence (the quote says he sometimes waits for the close).

## Legacy tests (wick era)

`backend/tests/wick_era/be-words.txt` — 9 NODE entries, each a golden or a served string of the wick words (reason on
each line). With `GG_WICK_ERA_OFF=1` all 9 fail (none stale). New tests:
`backend/tests/test_gajjala_body_close_words_2026_12_01.py` (shipped default; the wick side via `BR.using(BR.WICK)`).

## Revert

One word: `GC.BREAK_ON = "wick"` in `chart_maps/gajjala/constants.py` — every word above returns to its wick bytes
(rule words at once; read words as the next pass rewrites the reads). Then `./deploy-cheetah-main.sh api frontend cron`.
