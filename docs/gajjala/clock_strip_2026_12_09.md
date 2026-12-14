# ⏰ ET clock strip on 🚩 Gajjala and 👀 Watch (2026-12-09)

## His words

Ajay 2026-12-09 ~01:20 ET, verbatim:

> we have done some ideal time for trading can you add that some where on the page to show clock and may be like an indicator or tag to show our ideal time and percentage of winenrs

GG tag: 🟡 supports GG, changes no decision. Display only: no gate, push, record, sort, filter or trade.

## What it is

The 2026-11-24 ⏰ time-window glow (`docs/gajjala/time_window_glow_2026_11_24.md`) no longer hides outside a window.
The same component (`frontend/src/components/GgTimeWindow.tsx`, same export, same `enabled` prop, same 🚩 mount line)
is now a compact strip:

- a live **ET clock** (`HH:MM:SS ET`), ticking every second, plus the browser's local time when the browser is not on ET
  (e.g. `00:20 CST`);
- a **NOW tag** for the window the clock is in (the window glows, as since 11-24), with GG's **⏳ no-trade tag** beside
  it during his first `NO_TRADE_AFTER_OPEN_MIN` minutes; since 2026-12-13 a muted `NOW: no window` when the clock is
  between windows (see the dated section below);
- a **NEXT tag** for the next window, with a fixed-width countdown;
- the served **closed / half-day marker**; the served **fault text** when the study file cannot be read;
- an **ⓘ** that opens every sentence (the house fold, `gg-fold:time_windows`, closed by default, shared by 🚩 and 👀).

## 2026-12-13 — NOW lead + plain share words

Ajay 2026-12-13, looking at `⏰ Burst window Mon 09:30 ET · in 12h 19m · 33.8% of winners vs 9.5% of clock · ⏳ GG no-trade to 09:45`, verbatim:

> I need to know which winder we are in.. I don't understand 33% vs 9.5

Wording only — the same study numbers, no new number, no rule, gate or threshold.

- **Which window we are in.** Right after the clocks the strip now leads with a NOW tag in every state it can know:
  in a window `NOW: <label> <start>–<end> ET · ends in …`; in GG's no-trade quarter `NOW: <label>` plus the ⏳ chip
  `⏳ GG no-trade until 09:45`; otherwise (between windows, overnight, weekend, holiday, half-day afternoon) a muted
  `NOW: no window`, then the NEXT tag with the window's range. "NOW:" and "no window" are served words
  (`words.now`, `words.none`). When the strip cannot know (fault, a block of another ET date, any unreadable served
  window, an empty `windows` list) there is no NOW tag at all — unknown is never shown as "no window".
- **"33% vs 9.5", in plain words.** The row now prints one sentence per span, naming its own range:
  `33.8% of winners start their biggest move 09:30–10:30 — 3.5× the average pace`. The clock share left the row; the
  ⓘ fold says the base in one line: `09:30–10:30 is 9.5% of the 09:30–20:00 clock we track — the share an even
  spread would put there.`
- **What "the average pace" is.** The multiple is the span's rate of burst starts against an **even spread over the
  WHOLE 09:30–20:00 clock we track** — the window itself and after hours included. It is not "vs a typical hour",
  not "vs the other hours" and not "vs a regular-session hour"; each of those would be a different number, and none
  is served.
- **The multiple printed is the served one: 3.5×**, computed from the unrounded counts (492 / 1,457 over 60 / 630 min).
  It is not 33.8 ÷ 9.5 (= 3.6 from the two rounded percentages); the FE never divides the two percentages.
- **W1's base share is computed from the clock it prints** (`_clock_pct`, the one formula `_span` also uses), no longer
  copied from the file's stored `null_pct`; on the shipped file the two are equal (9.5). If the file's clock span ever
  moved, the share, the span and the multiple in W1's fold sentence would move together.
- **No number changed.** Same file, same sample, same shares, clock shares and multiples as on 2026-12-09.

## Where it mounts

| Surface | Mount | Owner |
|---|---|---|
| 🚩 Gajjala (GG5 + 🧪 audited) | the existing `<GgTimeWindow enabled={vkey === 'gajjala' \|\| vkey === 'gajjala_audited'} />` in `GajjalaBoard.tsx` (unchanged) | fe-strip |
| 👀 Watch | the page's `headExtra` slot, after the owner-only QQQ chip (`ChartMaps.tsx`) | fe-watch-mount |

**It scrolls with its head and is not pinned.** Nothing on either surface is sticky; the strip leaves the screen with
the first scroll and is not inside the ⤢ full-screen card. A pinned strip is his call (spec HIS CALL 14).

## States

Since 2026-12-13 (ET instant → the visible row, clocks omitted; pieces separated by ` · `):

| ET instant | Row |
|---|---|
| Sun 21:11 (his 12-13 screenshot) | `NOW: no window` (muted) · `closed today — weekend` · `next ⏰ Burst window Mon 09:30–10:30 ET` · `in 12h 19m` · `33.8% of winners start their biggest move 09:30–10:30 — 3.5× the average pace` · `⏳ GG no-trade until 09:45` |
| Mon 08:18 | `NOW: no window` · `next ⏰ Burst window 09:30–10:30 ET` · `in 01h 12m` · share · ⏳ note |
| 09:35 | `NOW: ⏰ Burst window` + chip `⏳ GG no-trade until 09:45` — strip glows |
| 09:50 | `NOW: ⏰ Burst window 09:30–10:30 ET` · `ends in 40m 00s` · `13.0% of winners start their biggest move 09:45–10:30 — 1.8× the average pace` — glows |
| 12:00 | `NOW: no window` · `next ⏰ Second wave 15:00–17:00 ET` · `in 03h 00m` · `22.7% of winners start their biggest move 15:00–17:00 — 1.2× the average pace` |
| 15:30 | `NOW: ⏰ Second wave 15:00–17:00 ET` · `ends in 01h 30m` · `22.7% …` — glows |
| Fri 17:30 | `NOW: no window` · `next ⏰ Burst window Mon 09:30–10:30 ET` · `in 02d 16h` · … |
| half day 12-24, 14:00 | `NOW: no window` · `half day — closes 13:00 ET` · `next ⏰ Burst window Mon 09:30–10:30 ET` · … (Second wave never named) |
| fault | the served fault text only — no NOW tag |
| stale block (other ET date) | no NOW tag, no glow; NEXT only from a served start still ahead (as before) |
| a served window unreadable / `windows: []` | no `no window` tag; in a readable window the NOW tag still shows |
| 09:35, `quiet_text` missing | `NOW: ⏰ Burst window` + chip `⏳ GG no-trade` · `ends in 10m 00s` (the 12-09 chip) |
| old api (11-24 / 12-09 shape) + new FE | no "NOW:" word, no "no window" tag; in-window head = `<label> <start>–<end> ET`; 12-09 chip = its served `⏳ GG no-trade to 09:45` |

`[day]` (the served `day_text`) shows only when the block is today's. A closed day never has a window NOW tag or a glow.
No served block at all (first GET failed, a wrong-shape body, `enabled` false) → nothing renders, no 1 s timer.
`data-state` (`fault` / `now` / `next` / `idle`), `data-window` and the glow are unchanged; the root also carries
`data-now` = `window` / `quiet` / `none` when the NOW read is known, absent otherwise. Row order: ET clock · local
clock · NOW lead · day marker · NEXT tag · fault text · ⓘ.

The countdown is always seven characters, two digits per field (`MMm SSs`, `HHh MMm`, `DDd HHh`), inside a fixed-width
box (`.gg-tw-cd`, `min-width` in `ch`, tabular numerals), so the per-second tick never changes the strip's width — the 👀
head re-fits its chart rows on a width change. A wrap falls only between pieces; at 640 px and under (the 👀 phone
break, no fitted rows) a piece may wrap inside itself. Since 2026-12-13 the share piece (static text, the one long
piece) may also wrap inside itself at any width; every other piece stays no-wrap.

The ⓘ fold, in served order: each window's sentence, its clock sentence (W2) and the rest sentence (W1) — since
2026-12-13 each carries the base line `<start>–<end> is <clock share>% of the 09:30–20:00 clock we track — the
share an even spread would put there.` — the not-independent caveat, the costs line, the source line (sample dates, "Descriptive timing, not an entry rule.
UNMEASURED as a trade signal. Not advice."). No sentence is ever on the visible row (C5).

## Served vs typed

Everything printed is served by `backend/chart_maps/gajjala/time_windows.py` (labels, `short_text`, `rest.short_text`,
`quiet_text`, `words.next` / `words.in` / `words.ends_in`, since 2026-12-13 `words.now` ("NOW:") / `words.none`
("no window"), `day_text`, `caveat_text`, `cost_text`, `source_text`, `fault_text`, the `start` / `end` strings, the
`start_at` / `end_at` ISO instants with the ET offset). The FE types only three things: the zone label `ET`
(`GG_CLOCK_TZ_LABEL`), the range dash `–` between a served start and end (`GG_RANGE_SEP`, since 2026-12-13; the times
are printed as served) and the countdown's unit letters `d` / `h` / `m` / `s`. With no served `words.none` there is
no `no window` tag; with no served `words.now` the tags carry no "NOW:" word. A piece whose served part is missing
or blank is dropped — the FE never types a fallback word. `GgTimeWindow.tsx` contains no digit (source-guarded). The
countdown and the NEXT pick are pure epoch compares on the served instants (DST-safe; no ET wall-clock math in the FE).

The live api serves the 2026-12-09 shape until his deploy: every new field is optional. On the 2026-11-24 payload the
in-window head is `<label> <start>–<end> ET` (no share, no countdown) and outside a window the strip shows the clock
only. On the 12-09 payload with the 12-13 FE: no "NOW:" word, no `no window` tag, the in-window head is
`<label> <start>–<end> ET`, and the ⏳ chip is its served `⏳ GG no-trade to 09:45`.

## The numbers (study file, no new study, no new estimate)

`backend/chart_maps/gajjala/data/winner_time_of_day_2026_11_22.json`, sample `B_w40_universe` — 1,457 winner days
(high ≥ +40% over prior close, float ≤ 10M) from 413 names, 2026-05-28 → 2026-11-16; clock = 630 min, 09:30–20:00.

| Span | Share of burst starts | Share of the clock | Multiple |
|---|---|---|---|
| ⏰ Burst window 09:30–10:30 | 33.8 | 9.5 | 3.5 |
| — ⏳ GG no-trade 09:30–09:45 | 20.8 | 2.4 | 8.7 |
| — rest 09:45–10:30 | 13.0 | 7.1 | 1.8 |
| ⏰ Second wave 15:00–17:00 | 22.7 | 19.0 | 1.2 |

**Share of burst starts with its multiple on the row, its clock share in the ⓘ fold — not a win rate** (2026-12-13;
on 12-09 the row printed the share beside its clock share). The % is the share of winner days whose biggest burst
BEGAN in that span; the multiple ("× the average pace") is that share over the span's clock share, from the
unrounded counts. The clock share is the study's own null (`null_pct`, the span's minutes over the 630-minute clock),
computed by one helper (`_clock_pct`) and printed in the fold's base line. The days are not independent (same names repeat); no share here carries an adjusted error band
(UNMEASURED) — the served caveat says so. "Winners" here are the study's +40% days, not the +15% A+ winner (his call 2).

Two studies, by path:

- `eod-audits/research/2026-11-22_winner_time_of_day/report.md` — descriptive timing of winner days; the source of every
  % on the strip. "Descriptive timing, not an entry rule."
- `eod-audits/research/2026-11-16_time_of_day/REPORT.md` — our own trades by time of day (provisional, in-sample): no
  clock window cleared its rule, and the 9/21 up-cross entries lost money after costs in every clock window. Its numbers
  are in no repo artefact, so the served costs line cites it in words only.

## Fetch, retry and the clock (C3, C8)

- One GET on mount and one on the ET-date rollover (`useGgTimeWindows`, the 30 s `TICK_MS` interval checks the date).
- **Retry (C3):** a failed GET — rejected fetch, non-ok status, a body that is not JSON — keeps the previous block on
  screen, and the same 30 s interval re-GETs until one parses; no new timer. A kept block of yesterday's date renders as
  stale: clock ticks, no NOW tag, no glow, a NEXT tag only while a served `start_at` is still ahead. A parsed body of the
  wrong shape (`{}`, a board) is not a failure: nothing renders and nothing retries (the board tests answer `{}`).
- **Stale-date retry (2026-12-09, C3 refix):** if the server clock is behind the browser at the ET midnight roll, the
  roll GET parses YESTERDAY's block. That block is shown as stale AND marked failed, so the same 30 s interval re-GETs
  until the served `date` equals the browser's ET date; then the GETs stop. Before this, a parse counted as success:
  no further GET until the next midnight, so the next morning showed no NOW tag and no glow inside the Burst window
  and a NEXT tag pointing at the afternoon window. Cost: while the two clocks disagree, one GET per 30 s instead of one.
- **Clock (C8):** while a block is served, `now` ticks every `CLOCK_TICK_MS` (1 s), started on the second boundary, and
  is re-read when the block lands. With no block there is no 1 s timer. The clock is the **browser's**: NOW / ⏳ /
  countdown follow the Mac's clock and nothing shows a skew. A server-synced clock is his call (HIS CALL 16). There is no
  `now_at` key.
- Not a live region (no `role="status"`: a node that changes every second must not be announced). Reduced motion → a
  static highlight; the clock still updates.

## Files

`frontend/src/lib/ggTimeWindows.ts` (types, `etClock`, `localClock`, `weekdayET`, `fmtCountdown`, `quietActive`,
`nextWindow`, `sharePiece`, `nowPieces` / `quietPieces` / `nextPieces`, `foldLines`; since 2026-12-13 `nowRead`,
`rangeText`, `quietNowPieces`, `nonePieces`, `GG_RANGE_SEP`), `frontend/src/hooks/useGgTimeWindows.ts`,
`frontend/src/components/GgTimeWindow.tsx`, `frontend/src/styles/gajjala_time_window.css`. Tests:
`GgTimeWindow.test.tsx` (sentinel-word fixture), `lib/ggTimeWindows.test.ts`, `GgTimeWindow.real_payload_2026_12_09.test.tsx`
(the real `build` output via `__fixtures__/gajjala_time_windows_2026_12_09.json`; reports WAITING until it exists).
