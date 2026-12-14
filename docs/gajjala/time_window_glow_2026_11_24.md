# ⏰ Time-window glow on the 🚩 Gajjala page (2026-11-24)

Ajay 2026-11-24, verbatim: "We did some research yesterday about highest price action time 33% was after hours can you
add a reminder of that somwhere for me like radiating when we enter those timings"

**What the study actually says.** His 33% is the **first-hour burst**, not after hours. The shares below are of winners'
biggest 30-minute burst or of the day's high.
- 33.8% of the bursts start 09:30–10:30, which is 3.5× that hour's share of the clock.
- 20.8% start 09:30–09:45, inside GG's "no trades the first 15 minutes".
- 22.7% of the bursts start 15:00–17:00.
- 16:00–17:00 is the busiest hour for the day's high (15.0%).
- After hours as a whole holds 39.0% of the highs on 38.1% of the clock, which is about its fair share.

## Provenance

- **Where it comes from.** The study is in `eod-audits/research/2026-11-22_winner_time_of_day/` (report.md, prereg.md,
  tod.py, results.json).
- **What ships.** `backend/chart_maps/gajjala/data/winner_time_of_day_2026_11_22.json`, re-run from
  `backend/scripts/winner_time_of_day_2026_11_22.py`. That script is the study's tod.py plus three additive outputs per
  sample, and its logic is unchanged:
  - `burst_quarter_k` / `peak_quarter_k`: counts per 15-minute slot.
  - `first_day` / `last_day`.
  - `float_max_shares`, `burst_window_min`, `min_high_gain_pct`: the study's own 1e7 / 30 / 1.4, now named.
- **Checked.** On 2026-11-24 every original key matched the study's results.json byte for byte. The 15-minute counts
  re-add to the study's bucket counts and hourly shares (tested).
- **Why the extra outputs.** results.json alone did not carry the 09:30–09:45 share, the exact 15:00–17:00 share (its
  hourly sum rounds to 22.8), the date window or the float cap. The added outputs let every served number come from the
  file, so none is typed.

## What is served

`GET /chart-maps/gajjala/time-windows` returns
`{kind:"gajjala_time_windows", date, closed, closed_reason, half_day, state, windows:[{key,start,end,label,text}], note, source_text, fault_text}`.
It is built by `chart_maps/gajjala/time_windows.py`, which reads the file once per process.

The two windows:
- **W1 "⏰ Burst window"** is the study's first-hour bucket (09:30–10:30 ET).
- **W2 "⏰ Second wave"** is the 15:00 and 16:00 hours of the file's hourly tables (15:00–17:00 ET).

Where each part of the text comes from:
- **GG's first-15 clause** uses `GC.NO_TRADE_AFTER_OPEN_MIN` by name. If that value is not a multiple of the
  15-minute slots, the clause is dropped.
- **The 🧨 Divergence line** uses `GC.DIVERGENCE_IS["ah"]` and `GC.DIVERGENCE_IS_WINDOW`, the same source as
  `high_si.honesty()`: after-hours entries LOST MONEY, 32 trades, −8.93% net per trade.
- **The "fair share" word** follows the after-hours confidence interval against its clock share.
- **The tail** reads: "Descriptive timing, not an entry rule. UNMEASURED as a trade signal. Not advice."

How the route handles special days and errors:
- **Closed day** (`market_hours.gate.closed_reason`, weekends and holidays): returns `closed: true`. The windows are
  still listed, but the page does not glow.
- **Half day** (the house calendar `supply_demand.timeframes.HALF_DAYS`, for example 2026-11-27): the ⏰ Second wave is
  **dropped**, not cut short, because the study measured full sessions. With a 13:00 close, 15:00–17:00 no longer
  covers the close into after hours. The served `note` says so, and it is added to `source_text`. W1 is kept.
- **Missing or corrupt file, or any error:** returns 200 with `state: "fault"` and no windows, never a 500. The page
  then shows nothing.
- **Access:** the route has the same audience as the board GET, with no owner gate. It serves nothing owner-only. No
  key was added to the board payload, so no golden file moved.

## Frontend

- **Files:** `GgTimeWindow.tsx`, `hooks/useGgTimeWindows.ts`, `lib/ggTimeWindows.ts` and
  `styles/gajjala_time_window.css`.
- **Where it shows:** mounted on `GajjalaBoard.tsx` beside the ⏳ first-15 line, on 🚩 GG5 and the 🧪 audited page only.
  It is never on the 1-minute page or on Luk.
- **Behaviour since 2026-12-09** (when it fetches, what shows inside and outside a window, the clock, the fold): see
  `docs/gajjala/clock_strip_2026_12_09.md`. The glow inside a window and its `prefers-reduced-motion` static highlight
  are kept.
- **On a phone (430 px)** the text wraps (min-width 0, max-width 100%, wrap-anywhere).
- **Text:** the FE types no number or served word. A source guard test checks this.

Display only: it is not a gate, a push, a record or a trade. UNMEASURED as a trade signal.

## 2026-12-09 — additive keys for the ⏰ clock strip

Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
clock and may be like an indicator or tag to show our ideal time and percentage of winenrs"

The ten keys above and each window's five keys are unchanged. They are built first, exactly as before, and the new keys
come after them. The frontend that reads them is described in `docs/gajjala/clock_strip_2026_12_09.md`.

**New keys on each window** (today's and the next session's; one builder, `_window_extra`):

| Key | ⏰ Burst window | ⏰ Second wave |
|---|---|---|
| `pct` / `clock_pct` / `multiple` | share of burst starts / share of the clock / ratio | same |
| `short_text` (the row) | `SHORT_TPL` (since 2026-12-13): "33.8% of winners start their biggest move 09:30–10:30 — 3.5× the average pace" | "22.7% of winners start their biggest move 15:00–17:00 — 1.2× the average pace" |
| `clock_text` (the ⓘ fold) | `None`: its `text` already prints the clock share and multiple | `CLOCK_TPL` (since 2026-12-13): "⏰ Second wave: 22.7% of winners start their biggest move 15:00–17:00 — 1.2× the average pace. 15:00–17:00 is 19.0% of the 09:30–20:00 clock we track — the share an even spread would put there." |
| `start_at` / `end_at` | ISO instants in ET with the offset (`-05:00` in EST, `-04:00` in EDT) | same |
| `quiet_text` | `QUIET_UNTIL_TPL` (since 2026-12-13): "⏳ GG no-trade until 09:45" (the window that holds the open; was "⏳ GG no-trade to {first_end}") | `None` |
| `rest` | the part after GG's no-trade span: `start`, `end`, shares, `short_text`, `clock_text`, `start_at`. Since 2026-12-13 `rest.short_text` = "13.0% of winners start their biggest move 09:45–10:30 — 1.8× the average pace" and `rest.clock_text` = "After ⏳ GG no-trade (09:30–09:45: 20.8%, 8.7× the average pace): 13.0% of winners start their biggest move 09:45–10:30 — 1.8× the average pace. 09:45–10:30 is 7.1% of the 09:30–20:00 clock we track — the share an even spread would put there." | `None` |

**New top-level keys:**

| Key | ok payload | fault payload |
|---|---|---|
| `quiet` | GG's no-trade span after the open (`NO_TRADE_AFTER_OPEN_MIN` by name), with its shares and instants | `None` |
| `next` | the next open session: `date`, `half_day`, decorated `windows`, `quiet` | `None` |
| `day_text` | "closed today — {reason}" or "half day — closes {HH:MM} ET", else `None` | `None` |
| `caveat_text` | the not-independent caveat | `None` |
| `cost_text` | `COST_TEXT` | `None` |
| `words` | `{"next", "in", "ends_in"}`, the words for the strip's pieces; since 2026-12-13 also `"now": "NOW:"` and `"none": "no window"` | same |

There is no `now_at` key. Whether to serve a server clock is his call.

**The spans** (from the shipped study file, sample `B_w40_universe`, 1,457 winner days, clock 09:30–20:00 = 630 min):

| Span | Share of burst starts | Share of the clock | Multiple | Count |
|---|---|---|---|---|
| ⏰ Burst window 09:30–10:30 | 33.8% | 9.5% | 3.5× | 492 |
| ⏳ GG no-trade 09:30–09:45 | 20.8% | 2.4% | 8.7× | 303 |
| rest 09:45–10:30 | 13.0% | 7.1% | 1.8× | 189 |
| ⏰ Second wave 15:00–17:00 | 22.7% | 19.0% | 1.2× | 331 |

- **Formula.** `shares()` / `_span()` sum the file's 15-minute `burst_quarter_k` slots over a span. The clock share is
  the study's own null, `null_pct = round(100 * (b - a) / 630, 1)`
  (`backend/scripts/winner_time_of_day_2026_11_22.py:72`), with the 630 summed from the file's bucket labels. For the
  Burst window it equals the file's `null_pct` (tested). The multiple uses the same formula as the Burst window's
  existing multiple. The two parts of the Burst window re-add to the hour by count (303 + 189 = 492).
- **Off the slot grid.** If `NO_TRADE_AFTER_OPEN_MIN` is not a multiple of 15, or the span reaches the end of the
  Burst window, `rest` is `None` and the `quiet` share fields are `None`. The `quiet` span itself is still served.
- **Half day.** The drop rule moved into `_split_half`, line for line, so today and the next session use one rule: a
  window ending after the regular close is dropped, never cut short.
- **Closed day.** `day_text` says so. There is never a NOW tag on a closed day, because the frontend reads `closed`.
- **Next session.** Uses `catalysts.medical.reaction.next_market_day` / `is_market_day`, the same holiday table as
  `closed_reason`. Its windows are fresh copies decorated for that date, so today's instants never leak into it. If
  the next day is not a market day, `next` is `None`.
- **`_safe`.** Every additive key is built through `_safe`. If it raises, that key is `None` and a warning is logged
  ("time_windows: additive {key} failed"), so it can never turn a working payload into a fault. The study file is
  still read once per process, and `numbers()` still runs once per request.
- **Caveat, and why no error band is served.** The 1,457 days come from 413 names, so the days are not independent. The
  file's intervals are per-day Wilson intervals, and no interval adjusted by name exists. A naive band beside a 1.2×
  window would suggest a significance nobody measured. So the new spans serve no interval, and `caveat_text` says this
  is UNMEASURED and that a multiple near 1× says little. When no kept window has a multiple (`shares()` failed),
  the multiples sentence (`CAVEAT_MULT_TPL`) is dropped rather than printed with an empty list.
- **The costs line, and why it carries no number.** `cost_text` points to
  `eod-audits/research/2026-11-16_time_of_day/REPORT.md` (provisional, in-sample): no time of day cleared its rule, and
  its 9/21 up-cross entries lost money after costs in every clock window. That study's numbers are in no repo file, so
  the line cites the report by path and retypes none of them.
- **The number is not a win rate.** It is the share of winner days whose biggest burst began in that window, shown
  beside that window's share of the clock (since 2026-12-13: beside its multiple, the clock share in the ⓘ fold). "Winners" here means the study's winner days (high ≥ +40% over the prior
  close, float ≤ 10M), not the +15% A+ winner.
- **Fixture.** `backend/scripts/gajjala_time_windows_fixture_2026_12_09.py` writes
  `frontend/src/components/__fixtures__/gajjala_time_windows_2026_12_09.json` from the real `build` for an open day, a
  Friday, a Saturday, the eve of a half day, the half day, a holiday and the fault shape. A backend test pins the
  fixture to `build`, and its failure message prints the regenerate command. The script refuses to run under
  `CHEETAH_IGNORE_HOLIDAY`. The fixture goes stale when the study file, `HALF_DAYS`, the holiday table or
  `GC.DIVERGENCE_IS` change. That calls for a regenerate, not a bug hunt.
- **Tests:** `backend/tests/test_gajjala_time_windows_clock_2026_12_09.py`.

Display only: it is not a gate, a push, a record or a trade. UNMEASURED as a trade signal.

## 2026-12-13 — NOW lead + plain share words

Ajay 2026-12-13, looking at the strip `⏰ Burst window Mon 09:30 ET · in 12h 19m · 33.8% of winners vs 9.5% of clock ·
⏳ GG no-trade to 09:45`, verbatim:

> I need to know which winder we are in.. I don't understand 33% vs 9.5

Wording only. Same file, same sample, same numbers; no number changed, no key added or removed (`pct`, `clock_pct`,
`multiple` are still served per span). The strip's NOW lead is described in `docs/gajjala/clock_strip_2026_12_09.md`.

- **Templates** in `chart_maps/gajjala/time_windows.py`: `PACE_TPL` ("%s× the average pace"), `SHORT_TPL` (the row:
  share, the span's own range, the multiple; ends with `PACE_TPL`), `REST_SHORT_TPL = SHORT_TPL`, `BASE_TPL` (fold
  only: "<start>–<end> is <clock share>% of the <clock start>–<clock end> clock we track — the share an even spread
  would put there."), `CLOCK_TPL` / `REST_CLOCK_TPL` built on `SHORT_TPL` + `BASE_TPL`, `QUIET_UNTIL_TPL` ("%s until
  %s"). The new key strings are in the table above.
- **`words`** gains `now` ("NOW:") and `none` ("no window"), also on the fault payload. Still no `now_at` key.
- **W1 `text` (the ⓘ sentence) has a new tail.** It now ends "— 3.5× the average pace." followed by the base line:
  "⏰ Burst window 09:30–10:30 ET: 33.8% of the winners' biggest 30-minute burst started in this hour — 3.5× the
  average pace. 09:30–10:30 is 9.5% of the 09:30–20:00 clock we track — the share an even spread would put there.
  20.8% started 09:30–09:45, inside GG's first 15 minutes — he takes no trades then." (was "… 3.5× its 9.5% share of
  the 09:30–20:00 clock"). The GG first-minutes clause is unchanged.
- **What "the average pace" means.** The multiple = the span's rate of burst starts ÷ the average rate of an even
  spread over the WHOLE 09:30–20:00 clock we track — the window itself and after hours included. It is not "vs a
  typical hour", "vs the other hours" or "vs a regular-session hour"; each of those is a different number, and none is
  served.
- **The multiple printed is the served one: 3.5×**, from the unrounded counts (492 / 1,457 over 60 / 630 min). It is
  not 33.8 ÷ 9.5 (= 3.6 from the two rounded percentages). Nothing divides the printed percentages.
- **W1's base share is computed from the printed clock.** One helper, `_clock_pct(minutes, clock_min)`, is called by
  `_span` and by `_w1_text` (from `w1_start` / `w1_end` / `clock_min`); W1 `text` no longer prints the file's stored
  `null_pct`. On the shipped file the two are equal (9.5, tested). `numbers()` is unchanged (`w1_clock_pct` stays).
- **`quiet_text`** is built where it was, independent of the shares: a failing `shares()` still serves it.

Display only: it is not a gate, a push, a record or a trade. UNMEASURED as a trade signal.
