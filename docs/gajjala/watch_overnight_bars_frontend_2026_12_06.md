# 🌙 Overnight bars on 👀 Gajjala's Watch — frontend — 2026-12-06

SPEC overnight (rev 2) §3.4 / §4.3, WP `fe-watch-night`. The backend half is in
`docs/gajjala/watch_overnight_bars_2026_12_06.md`. Display only — the night bars and the 🌙 chip ring nothing, seat
nothing and feed no rule, trigger, stop or entry mark. UNMEASURED.

## The ask (Ajay, 2026-12-06 ~22:4x ET, verbatim)

> "Over night trading is enabled in US from tonight.. So Massive must be providing current date too for us.."
>
> "I am talking about Gajjala's watch list"
>
> "fix those bugs.."

BUG 2 = the Watch sat frozen on Friday 20:00 while his names traded overnight (JEM 1.14 → 1.86).

## What the board does now

| When | Served | Board |
|---|---|---|
| In window (04:00–20:05 on a market day) | `refresh_sec 60` | unchanged — one GET a minute, live socket on |
| Night window open, board out of window (20:06 → 04:00) | `refresh_sec 0`, `night.refresh_sec 60` | one full GET every `night.refresh_sec` while visible (`ggwCadenceSec`); the return GET after one night cadence hidden; **no `POST /live`, no forming candle** (`liveOn` stays on `refresh_sec`) |
| Night window closed, board out of window (Fri 20:06 → Sun 19:59, holidays) | `night_opens_sec` | ONE re-GET at the **sooner** of `next_window_sec` and `night_opens_sec` (`ggwNextGetSec`, [C1]) — a board left open from 19:30 starts the night view at 20:00 by itself, no reload |
| Older server / no key | — | exactly today's behaviour: ONE re-GET at `next_window_sec` |

Every input of the two clocks counts only as a positive finite number; 0 / negative / NaN / a string is ignored. No
number is typed in the frontend — both cadences are served.

## What he sees

- **Tile:** the served `row.night` chip, e.g. `🌙 1.86 +63.2%` (hover = the served title: last price, time, % vs the
  last bar on the chart, high / low / overnight shares). Plain tile: in the head right after the 🎯 A+ chip. Compact
  tile: on the one time line, right before the 🌙 EOD-potential tag — never twice. A changed price scale (a split — ABTS
  / CIGL Monday) serves `🌙 {price} 🔀` with no %. A name with no overnight print gets no chip. A stale read keeps its
  text and looks dimmed (dashed border).
- **Chart:** the served night bars sit right of the last session's 20:00 in a tinted band (`PC_NIGHT_FILL`
  `var(--accent-night, #6f7bd9)`, `PC_NIGHT_OPACITY` 0.13 — look values, mine, not a rule); pre / after-hours shading is
  unchanged (`var(--ink)` 0.06). Night candles keep the extended-hours dim. The 9 / 21 EMA and VWAP stop at 20:00 (the
  server pads them with null — no EMA math in the frontend). Hover on a night bar: `· 🌙 overnight`.
- **Head:** the served 🌙 stamp right after the pass line (`🌙 overnight · bars to 22:29 ET`, or the reading / stale
  words), hover = the served title. The pass line itself is unchanged.
- **ⓘ fold:** the served overnight rule (`info.night_text`) — never on the landing face.

Every visible word is served; the frontend composes none and does no arithmetic on the price or the %.

## Files

- `frontend/src/lib/ggwNight.ts` (new) — `parseNightRow`, `parseNightBoard` (strict: unknown state, no text,
  `refresh_sec <= 0` → null), `ggwCadenceSec`, `ggwNextGetSec`, `GGW_NIGHT_FLAG`. Imports nothing.
- `frontend/src/lib/gajjalaWatch.ts` — `GgwRow.night`, `GgwBoard.night`, `GgwBoard.night_opens_sec`,
  `GgwInfo.night_text`; each key set ONLY when served (a day payload parses byte-equal).
- `frontend/src/components/GgwNightChip.tsx` (new), mounted by `GajjalaWatchTile.tsx` and `GajjalaWatchCompact.tsx`.
- `frontend/src/components/GajjalaWatchBoard.tsx` — `armMain` on `ggwCadenceSec` / `ggwNextGetSec`; return GET on
  `ggwCadenceSec`; stamp; ⓘ line. `ggwReturn.ts` and `ggwLive.ts` are NOT edited.
- `frontend/src/components/PatternChart.tsx` — the night shade look; `frontend/src/lib/chartMaps.ts` — the hover word.
- `frontend/src/styles/gajjalaWatch.css` — `.ggw-chip.ggw-night`, its stale look, `.ggw-night-pass`.

## Tests

- `src/lib/ggwNight.test.ts` — parsers, cadence, `ggwNextGetSec` (30600/1800 → 1800 both ways; NEGATIVES 0 / negative /
  NaN / undefined ignored, both unusable → null); the module imports nothing.
- `src/lib/gajjalaWatch.night_2026_12_06.test.ts` — keys parse when served, absent otherwise; junk → null.
- `src/lib/chartMaps.night_2026_12_06.test.ts` — hover word; `ah` / `pre` / `forming` unchanged.
- `src/components/GgwNightChip.test.tsx`, `GajjalaWatchTile.night_2026_12_06.test.tsx` — chip placement, scale chip
  has no %, no chip without a block, no client arithmetic.
- `src/components/PatternChart.night_2026_12_06.test.tsx` — tinted night rect per frame, pre / ah unchanged, no curve
  point in the night slots, hover.
- `src/components/GajjalaWatchBoard.night_2026_12_06.test.tsx` — fake timers: at night one GET per 60 s, stamp, ⓘ line,
  return GET; [C1] Sun 19:30 → no GET for 1799 s, ONE at 1800 s, then one per 60 s; NEGATIVES: key absent → today's
  single re-GET at `next_window_sec`; larger than `next_window_sec` → fires at `next_window_sec`; ignored in window; no
  night block → no stamp / ⓘ line / chip; hidden → no GET; no `POST /live` at night.
- `src/components/GajjalaWatchBoard.night_real_2026_12_06.test.tsx` — the real `payload.build` JSON
  (`__fixtures__/gajjala_watch_night_2026_12_06.json`, `{at_night, before_open}`, written by the main session from
  `backend/scripts/gajjala_watch_night_fixture_2026_12_06.py`); reports WAITING until it exists.
- Hand-built board: `src/components/__fixtures__/ggw_night_handbuilt_2026_12_06.ts` (never a measured payload).

## Open (HIS CALL — spec §7, not decided here)

The % base (#2), night chart width (#3), EMA / VWAP through the night (#4), the per-second live candle at night (#6),
the 🌙 glyph next to the 🌙 EOD-potential tag (#7), sorting by the overnight move (#8), drawing the forming 5- / 15-min
bar (#15).
