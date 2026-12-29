# SEPA Short Term — rule charts

## 2026-12-25 — one chart per row, in the rule's own frame, with only the rule's lines

Ajay: "I am hoping our app charts can also show this detailed" · "I need each strategy only have the the required emas
of tha straegy" · "also please honor the time frames of the strategies..".

**Route.** `GET /sepa/short-term/chart/{rule}/{symbol}` (`sepa/short_term/api.py` → `sepa/short_term/charts.py`). It
covers one name per call and is served only when the row's "chart" toggle mounts `SstRuleChart`. It reads the cached list
(`build.cached_or_warm(sync=False)`, so it never builds inline), finds the row, and loads that one symbol's bars
(`bars.load`). It cuts them to the row's `close_date` (`bars.closed`) and NaN-scrubs the reply. The list reply carries
none of this. An unknown or non-section rule gets a 404, a malformed ticker a 400, and a signed-out caller a 401. If
the row is not in the list, the bars are not on file, or the stored last close no longer equals the row's, the reply
gives a plain reason and draws nothing. If the price store is down, the reply is an error.

**Frames.** 5W is weekly and MO is monthly (`contraction.read_5w` / `read_mo` read `bars.weeks` / `bars.months`). S5W is
weekly as context (see "review answers" below). Every other rule is daily. The weeks and months are the app's own
(`bars.weeks` / `bars.months`): volume per full session, and gaps skipped and named. On 5W and MO an unfinished week or
month is drawn **hollow**. It counts closed sessions only, and no mark or range label is ever drawn on it; an event
inside it is listed in the notes. Spans shown: 189 sessions, 39 completed weeks or 18 completed months. These are
display choices, and a daily chart reaches back to the oldest dated anchor of the row.

**Lines (his picks, 2026-12-25).** All are simple averages of closes, with lengths read from `rules.py`:

| rules | lines | roles |
|---|---|---|
| 5W · MO · PP · CH-LOW · CH-MID · CH-HANDLE | 20 · 50 · 200 | 20 and 50: Minervini's post-breakout warning lines, no gate (TTLAC p.35-40 · TLSW p.230/232 · TraderLion 2021-11-03). 200: the rule's trend gate reads it. PP's 200 is labelled as the line the code uses to hold a row at Watch (SST-F4), not an entry gate. CH-LOW's 50 carries the 8–10% allowance from `SST-S5W`. |
| S1M · S5M | 50 · 150 · 200 | the template's |
| S5W | 50 · 150 · 200, plus 8% and 10% under the 50 | `below_ma50_tag_pct` / `below_ma50_max_pct` |
| BT | 35 · 50 · 150 · 200 | `SST-BT ma_set_sessions`. The 35 is labelled "ours, not Minervini's". |

None of the rules reads a 9, 10 or 21 EMA. Besides the lines above, only the display-only EMA 9 / 21 / 50 are drawn (next paragraph). The 20 is the only length without a
`rules.py` constant: it is `charts.WARN_MA_SESSIONS`, cited in `WARN_MA_SOURCE` and used for display only.

2026-12-28: EMA 9 / 21 / 50 of the chart's own candles are drawn under these lines, on by default, on their own key (`ema_overlay`). The picks above are unchanged. Monthly charts have no 50 (23 months on file).

**Drawn from the row.** The pivot and stop are drawn from their window start. They are the list row's exact numbers,
pinned by a test. Pools draw neither and say so. Also drawn: the cheat base box (base high → today, base low to base
high) with the pause window, and the PP run and flag. 5W draws the window plus each week's range, and MO each month's
range. Earlier breaks are drawn as △ with a dated earlier pivot, and ✕ where they failed. Then ▲ for the first close
above the pivot, ○ for a close back under it, ■ for the stop hit, and E for earnings. BT draws the stage path strip and
R35 / R50 reclaims. The volume average is drawn where the rule reads one: `breakout_vol_avg_sessions`, or BT's
`rel_vol_sessions`. The chart serves no state word and no deal status; the row above it prints those.

**Not drawn (listed on the chart).** Contraction leg dates, plus an earlier break's window start, stop-hit day and
breakout volume. The detectors do not serve these yet.

**Frontend.** `SstRuleChart({rule, symbol})` fetches on mount and parses through `lib/sstCharts.ts`, which maps dates
to bars and computes no number. It draws with the shared `PatternChart` through its new opt-in `overlay` prop (hollow
bars, spans, dated segments, marks, bar labels, colours per curve). Without that prop, PatternChart renders byte for
byte as before. The legend lists only what is drawn. Light and dark themes come from CSS variables, and a phone
(≤ 600 px) gets a narrower viewBox.

## 2026-12-25 — review answers: weekly S5W, 18 months, two stops, a euro offer

- **S5W is weekly context.** Weekly candles, completed weeks only. The unfinished week is not drawn, and a note says so.
  The 50, 150 and 200 are still the averages of **daily** closes, read at each week's last session. They are never
  10-week or 50-week averages, and the line labels say so. The 8% and 10% lines hang from that same 50-day. The screen
  itself reads daily closes and is unchanged. A holiday or half-day week ends on its real last session (2026-12-24, for
  example). A week with a missing session is left out and named.
- **Monthly = 18 completed months**, then the unfinished month, hollow. A month with a gap is named and not counted. A
  short history shows what it has.
- **Two stops on an Antonacci card.** Beside the SEPA Short Term trade stop (CART 55.59), the channel's own stop (56.00)
  reads "channel stop, display only" in the header and both legends, in its own colour. If either one is missing it
  stays missing; the other never fills in for it. On the plot itself the tags stay short: "ch stop" / "CH STOP" and
  "SST STOP".
- **QGEN's offer stays in euros** ("EUR 46.50 cash per share"). No dollar cash price is filed, so no "above terms" read
  and no percent against terms is ever made from the dollar price.
- **Timing tab.** The Antonacci 5-minute request carries the board's `industry_filter` when it is on (default off).
