# 🥇 Luk weekly context — the engine (2026-12-23, spec entry-quality §5 A1)

**2026-12-23.** `backend/chart_maps/luk/weekly.py` (pure) + `weekly_params.py` (every number, all UNMEASURED). Display
only, and **off** (`LUK_WEEKLY_ON = False`, HIS CALL #2). Weekly weakness is evidence for your pre-open review. It is
**not a short signal**: no `shorts.*` detector reads it, it gates nothing, it rings nothing. A short still needs its
intraday confirmation and the high-of-day stop.

## His words behind it (-XRflzsd2H0)

- "potential reversal um weekly candle" [1:22:27], with "the volume starting to increase" [1:22:23]
- a "failed breakout … this weekly candle is really bearish … for the trend change … with the increasing volume too"
  [1:47:26–1:47:46]
- "a daily or like a weekly um resistance level", confirmed intraday [1:32:28]
- leaders "maybe a week ago, maybe a month ago, maybe like one year ago … degraded to the mediocre and the lagging"
  [2:13:40–2:14:02]
- "I don't have a particular scans for the shorts" [2:14:02]

He gives the idea, not the numbers. Every definition below is **ours** (MINE + a HIS CALL number). Nothing is measured,
and there is no score or grade.

## What a week is

- Weekly bars come from `ema_frames.resample_ohlcv(df, "weekly")`: W-FRI, Mon–Fri, labelled by the Friday.
- A week is **complete** when every market day of it is in the frame and its last market day `d` passes
  `daily.trusted_through(now, d)`. Good Friday 2026-04-03 is shut, so that week completes on Thursday 04-02's close.
  Thanksgiving week 2026-11-27 completes on the Friday half day, at the time the trust rule sets (16:00:30 today; 13:00:30
  only once `LUK_HALF_DAY_CLOSE_ON`, A2).
- The **first** week of the frame, if short, is `partial_start`. It is shown and never counted.
- Only the **last** week can be `developing`. It gets a volume ratio labelled "partial week (n sessions)", never
  pro-rated, and no EMA.
- Any other short week, or a whole week with no rows, is a `data_gap`. Every value is then withheld.
- Every series (EMAs, volume ratio, ranges, the failed breakout, the components) counts **complete weeks only**.
- The daily scalar `facts.weekly_ema9` (which counts the developing week) is unchanged. A test pins the parity.

## What it serves (`context`, `WEEKLY_KEYS`)

- **Weekly 9 / 21 EMA** over complete closes, with the slope vs the previous complete week.
- **Failed weekly breakout (`wk_fb_v1`)**: the last complete week's high is above the max high of the prior complete
  weeks in the frame, and its close is at or under that level. It needs at least 21 prior complete weeks; with fewer it
  says "too few prior weeks".
- **Change of character**: four components, each with its value and what it needs. No grade.
  - bear range expansion
  - elevated volume
  - close deterioration (under the prior week's low OR under the weekly 9)
  - extended before. This one shows its value only, because no threshold is set (HIS CALL #6).
- **Tier history**: Lead / Mediocre / Lag per day from the daily 50 / 150 EMA (`tiers.tier_of`). A day is judged only
  with 150 bars before it. **So on the 1-year frame "former Lead" covers roughly the last ~100 sessions, not a year.**
- **Liquidity**: 10-day average $ volume. The bucket uses his $100M / $500M bands [2:11:39].
- **`rel_basis`**: a small stored basis for the relative step (A3). It holds the last 22 closes and the complete
  weeks. `relative()` compares the stock vs its sector ETF and the ETF vs QQQ over 1 complete week and 21 sessions. Every
  leg is read on the **same** anchor date. A leg without that date reads "not served", never 0.

## States

| State | Meaning |
|---|---|
| `ok` | complete weeks only; at least 21 of them |
| `short_history` | fewer than 21 complete weeks |
| `partial_start_only` | only a short first week |
| `data_gap` | a week inside the frame is missing sessions; everything withheld |
| `split_suspect` | a listed split moved the close by its own ratio, so the data is not adjusted; or the house 5× line tripped; everything withheld |
| `split_unchecked` | the split list was not read; values served with the note, never ranked |
| `no_frame` | no usable daily frame |

The split guard reads the split **list**. The 5× line alone misses 2–4× splits. The ratio test is
`tvc_bars.adjusted_check`'s own inequality as a pure function, and a test pins the parity.

## Readings the spec left open (most conservative chosen)

- The failed breakout and the components judge the **last complete week only**.
- When the last week has its final day but is missing an earlier day, it is a `data_gap`, not complete.
- Rows dated after `now` are dropped.
- A listed split whose adjacent closes are not both in the frame is `split_unchecked`.
- `close_deterioration`'s "any" mode is its own constant, `LUK_WK_CLOSE_DETERIORATION_MODE`.

## His calls (defaults in code)

#2 on/off [off] · #3 the 21 EMA [9, 21] · #4 volume lookback [10 weeks] · #34 per-session volume · #35 component
numbers [1.0×, 1 prior week, any] · #5 resistance [the frame's prior-week high] · #36 [21 weeks, 150 bars] · #6
extended [value only] · #7 windows [1 week + 21 sessions] · #8 sector map [SOXX / GDX by industry, else SPDR] · #9
SPY [no] · #10 liquid [$100M] · #11 rank order · #37 warm the prior watchlist [on, only when the context is on] · #28
half-day close [off].
