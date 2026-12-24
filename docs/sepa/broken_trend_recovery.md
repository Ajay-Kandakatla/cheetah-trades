# Broken Trend Recovery — SEPA Short Term section 5 (`SST-BT`)

**2026-12-24 — built on `feat/sepa-short-term-2026-12-24` (WP-3). Research only. Unmeasured. Not served yet:** the API
is WP-4's (`GET /sepa/short-term`), the section on screen WP-5's. Nothing here writes, pushes, trades or feeds a trade
route; no trading, push or scanner module imports it (tested).

**A reclaim is not a setup. It needs a pivot and a stop.** Every row is `pool`: never Watch, Ready or Buy-ready. A
name here reaches Ready or Buy-ready only through its own row in sections 1–3 of the SEPA Short Term view, under those
rules. **The 35-day average is our experimental metric, not a Minervini rule** (his answer 2026-12-24). RS 70 is not
applied here; RS is printed.

Spec: `broken_trend/spec.md` (BT v2) §2, amended by `sepa_short_term_spec.md` v2.1 §1.7. Code:
`backend/sepa/broken_trend.py` (engine, pure), `backend/sepa/broken_trend_context.py` (universe, read-only context,
section build). Every number comes from `backend/sepa/short_term/rules.py` (`SST-BT`, `SST-STATE`, `SST-F3`, `SST-F5`);
the full list with labels is in `docs/sepa/short_term_rules.md`.

## The read
- **Bars:** completed daily bars only, through the one closed-bar rule (`sepa.short_term.bars.closed` →
  `mcp_rs.bars_ro.closed_split`; 13:00 on a half day plus the house settle time). A bar's day is the date part of
  its stored stamp. A last closed bar older than the last completed session is `stale`: counted, not listed.
- **Two proofs on the row:** `last_close_basis` (the last bar only) and `prior_close_basis` for the bar before the
  reclaim: `full_fetch` when its stamp hour is 02:00 / 04:00 / 05:00, else `not_provable` (listed with the note).
- **Reclaim** = a close above the average with the prior close at or below it, compared at 4 decimals (equal is
  not above). Current reclaim = the start of the present run above. Held, retests (low touched, close above) and
  up-crosses in the last 60 sessions are counts, not verdicts. The gap to the line is always shown; there is no "on
  the line" tag (BT A3, not picked).
- **Where it came from:** `last_broken` = the most recent Stage 3 or 4 session **by averages** before the reclaim
  (the later reclaim when both averages were reclaimed within W). Read from a one-pass geometric path that a test
  pins equal to `stage_turn.stage_as_of` on every geometric session. The path reads the live Stage 3 band from
  `stage.classify` itself; it refuses rather than guess if that line is not found. A Stage 2 stack marked 3 on volume
  alone is never "from Stage 3/4".
- **Sections, first match wins:** unreadable (no bars, stale, short history under 221 bars, bad bars, split jump,
  200-day unknown) · `etf` · `stage2_steady` · `volume_only_s3` · `no_recent_reclaim` · **1** under a falling
  200-day (the 20-session read OR the code's 21-session read; fixed text "Not a SEPA buy") · **4** back in Stage 2,
  not a recapture · **2** from Stage 3/4 within L · **3a** Stage 1, was under the 200-day (tag "150 still above
  200") · **3b** Stage 1, other.
- **W and L are display chips** (W 1 / 3 / 5 / 10, L 5 / 10 / 20 / 40; opening 5 and 20). All UNMEASURED. Each row
  carries its section for every chip pair. A study must freeze them first.
- **Fields** are `{value, reason, as_of}`; null is unknown, never false and never zero. RS is copied from the latest
  scan and always overwrites `evaluate()`'s True; RS unknown leaves both counts ("6 of 7 known"). Base levels
  (`vcp.detect`) are titled "Base levels, not an entry" and are null when there is no base. Sector RS reads
  `engine_not_landed` (never a QQQ fallback); catalyst `not_covered`; dilution from `board_metrics` or `not_covered`.

## Acceptance on the frozen 2026-12-24 bars (`tests/test_broken_trend.py`)
| Name | Lands in |
|---|---|
| CALY | 3b, 35-day; last Stage 3 40 sessions back (L 40 → section 2); base pivot 17.43, stop 15.96 |
| COMP | 3b, 35-day; last Stage 4 34 sessions back; 6/8 with RS 68; no base, so no levels |
| PTEN | 2, "50 reclaimed" on 12-23; Stage 1 the session before, Stage 3 three sessions before |
| EXEL | not listed, `no_recent_reclaim`; at the IEX price 67.64 it reads Stage 2 and lands in section 4 |
| ONDS | 1, under a 200-day down 6.9% in 20 sessions; 2/8 with RS 8 |

These names prove behaviour; they did not choose W, L or any number.

## Judgement calls (2026-12-24)
- Relative volume leaves its own bar and half days out of the 50-session average; a half-day bar reads `half_day`.
- Names with no scan row that sit on the static ETF lists are left out as ETFs; other names with no row are kept and
  tagged "type unknown".
- Base and power-play reads run on listed rows only.
