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
  it during his first `NO_TRADE_AFTER_OPEN_MIN` minutes;
- a **NEXT tag** for the next window, with a fixed-width countdown;
- the served **closed / half-day marker**; the served **fault text** when the study file cannot be read;
- an **ⓘ** that opens every sentence (the house fold, `gg-fold:time_windows`, closed by default, shared by 🚩 and 👀).

## Where it mounts

| Surface | Mount | Owner |
|---|---|---|
| 🚩 Gajjala (GG5 + 🧪 audited) | the existing `<GgTimeWindow enabled={vkey === 'gajjala' \|\| vkey === 'gajjala_audited'} />` in `GajjalaBoard.tsx` (unchanged) | fe-strip |
| 👀 Watch | the page's `headExtra` slot, after the owner-only QQQ chip (`ChartMaps.tsx`) | fe-watch-mount |

**It scrolls with its head and is not pinned.** Nothing on either surface is sticky; the strip leaves the screen with
the first scroll and is not inside the ⤢ full-screen card. A pinned strip is his call (spec HIS CALL 14).

## States

| State | What the visible row shows | `data-state` |
|---|---|---|
| `state === 'fault'` | clock · local · served `fault_text` (no ⓘ) | `fault` |
| ok, inside a window | clock · local · [day] · NOW tag (+ ⏳ tag while in GG's no-trade span) · ⓘ — the strip glows | `now` |
| ok, not inside, a next window exists | clock · local · [day] · NEXT tag · ⓘ | `next` |
| ok, nothing next (a stale block with nothing ahead, or the old payload) | clock · local · [day] · ⓘ | `idle` |

`[day]` = the served `day_text`, only when the block is today's. A closed day never has a NOW tag or a glow. No served
block at all (first GET failed, a wrong-shape body, `enabled` false) → nothing renders, no 1 s timer.

Row pieces (each one no-wrap span; ` | ` separates them), final strings on 2026-12-09:

- NEXT 01:20 ET: `next ⏰ Burst window 09:30 ET | in 08h 10m | 33.8% of winners vs 9.5% of clock | ⏳ GG no-trade to 09:45`
- 09:35 ET: NOW `⏰ Burst window | 33.8% of winners vs 9.5% of clock | ends in 55m 00s` + ⏳ `⏳ GG no-trade | ends in 10m 00s`
- 09:50 ET: NOW `⏰ Burst window | 09:45–10:30: 13.0% of winners vs 7.1% of clock | ends in 40m 00s` — once the served
  `rest.start_at` has passed, the tag prints the part he can trade (C2)
- 15:30 ET: NOW `⏰ Second wave | 22.7% of winners vs 19.0% of clock | ends in 01h 30m` (C1: the share never prints
  without its clock share)
- Fri 17:30 ET: `next ⏰ Burst window Mon 09:30 ET | in 02d 16h | …`

The countdown is always seven characters, two digits per field (`MMm SSs`, `HHh MMm`, `DDd HHh`), inside a fixed-width
box (`.gg-tw-cd`, `min-width` in `ch`, tabular numerals), so the per-second tick never changes the strip's width — the 👀
head re-fits its chart rows on a width change. A wrap falls only between pieces; at 640 px and under (the 👀 phone
break, no fitted rows) a piece may wrap inside itself.

The ⓘ fold, in served order: each window's sentence, its clock sentence (W2) and the rest sentence (W1), the
not-independent caveat, the costs line, the source line (sample dates, "Descriptive timing, not an entry rule.
UNMEASURED as a trade signal. Not advice."). No sentence is ever on the visible row (C5).

## Served vs typed

Everything printed is served by `backend/chart_maps/gajjala/time_windows.py` (labels, `short_text`, `rest.short_text`,
`quiet_text`, `words.next` / `words.in` / `words.ends_in`, `day_text`, `caveat_text`, `cost_text`, `source_text`,
`fault_text`, the `start_at` / `end_at` ISO instants with the ET offset). The FE types only two things: the zone label
`ET` (`GG_CLOCK_TZ_LABEL`) and the countdown's unit letters `d` / `h` / `m` / `s`. A piece whose served part is missing
or blank is dropped — the FE never types a fallback word. `GgTimeWindow.tsx` contains no digit (source-guarded). The
countdown and the NEXT pick are pure epoch compares on the served instants (DST-safe; no ET wall-clock math in the FE).

The live api serves the 2026-11-24 shape until his deploy: every new field is optional. On the old payload the NOW tag
is the bare label (no share, no countdown) and outside a window the strip shows the clock only.

## The numbers (study file, no new study, no new estimate)

`backend/chart_maps/gajjala/data/winner_time_of_day_2026_11_22.json`, sample `B_w40_universe` — 1,457 winner days
(high ≥ +40% over prior close, float ≤ 10M) from 413 names, 2026-05-28 → 2026-11-16; clock = 630 min, 09:30–20:00.

| Span | Share of burst starts | Share of the clock | Multiple |
|---|---|---|---|
| ⏰ Burst window 09:30–10:30 | 33.8 | 9.5 | 3.5 |
| — ⏳ GG no-trade 09:30–09:45 | 20.8 | 2.4 | 8.7 |
| — rest 09:45–10:30 | 13.0 | 7.1 | 1.8 |
| ⏰ Second wave 15:00–17:00 | 22.7 | 19.0 | 1.2 |

**Share of burst starts beside its share of the clock — not a win rate.** The % is the share of winner days whose
biggest burst BEGAN in that span; the clock share is the study's own null (`null_pct`, the span's minutes over the
630-minute clock). The days are not independent (same names repeat); no share here carries an adjusted error band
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
`nextWindow`, `sharePiece`, `nowPieces` / `quietPieces` / `nextPieces`, `foldLines`), `frontend/src/hooks/useGgTimeWindows.ts`,
`frontend/src/components/GgTimeWindow.tsx`, `frontend/src/styles/gajjala_time_window.css`. Tests:
`GgTimeWindow.test.tsx` (sentinel-word fixture), `lib/ggTimeWindows.test.ts`, `GgTimeWindow.real_payload_2026_12_09.test.tsx`
(the real `build` output via `__fixtures__/gajjala_time_windows_2026_12_09.json`; reports WAITING until it exists).
