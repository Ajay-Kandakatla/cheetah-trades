# Relative-volume observations: BNF, Oversold, Explosive Growth (2026-12-30)

Display only. No rule, row, order, alert, lane or order path changes. **Unmeasured:** no study in `docs/` tests a daily
volume cross as a signal, and related volume reads came out null or inverted. The prior is null.

## The ask

Ajay, 2026-12-30 00:12 CT:
> "Add relative-volume spike/acceleration alerts for existing oversold scanner/BNF (independent universe including watches and
> recent recovered separately) … keep rules unchanged; show current RVOL, prior session RVOL and delta, threshold cross and
> turnover, with reversal vs selling context. … never partial-day/full-day comparisons. … event-driven existing cache, no
> extra socket/provider polling. Missing/insufficient data = unavailable, not zero. Alerts are observation only, not order
> signals."

Ajay, 2026-12-30 00:29 CT:
> "include ALL current Explosive Growth board stocks … not only five Common Watch summary cards … Add daily RVOL/delta and
> same-time minute baseline coverage to the cohort; test all 41 are represented including insufficient-history rows. … a costed
> minimal-data option for real-time in-session RVOL … Keep all new provider traffic/flags off until Ajay approves."

## Implementation status

| Part | Status |
|---|---|
| Daily relative volume on BNF (3 sections), Oversold and all Explosive Growth names | **built** |
| Crossed-2× line, dollar and float turnover, up/down context | **built** |
| Same-time base, "k of 20 sessions stored", per name | **built** |
| Bars saved before the close are refused; unsettled volume is marked "not final" | **built** |
| Observation log | **Part B: built, switched off.** Records only when someone opens a board |
| Intraday same-time relative volume | **Part B: built and tested, wired to nothing** |
| Acceleration · Cooldown | off: each **needs his number** |
| Minute warmup, daily top-up, live stream | not built: costed below, **needs his yes** |
| Daily Gainers cohort | not built: Part C |
| Golden Cross cohort | not on this branch: coverage numbers only |
| Phone push / listing on the alerts page | not built: **his decision** |

## What is shown

Four columns on each table, all served by `backend/rvol_obs/` as the `rvol` block of the three existing GETs
(`/chart-maps/bnf-dip`, `/chart-maps/oversold`, `/growth/board`). No second request, no poll.

| Column | Content |
|---|---|
| Rel. volume, prior → last | prior session's read → this session's, the change, the mark, "as of HH:MM, not final" beside a mark |
| $ traded | close × volume of the session. Float turnover, with the float's date, is in the hover |
| Volume context | up or down day (against the prior close), closed near the high or the low |
| Same-time base | how many of the last 20 full sessions have stored minute bars |

- BNF: at the end of each section's table (signal, watch, recovered each on its own). Oversold: after `$ vol 50d`.
  Explosive Growth: after `$ vol/day`. No sort on them; no order changes.
- Relative volume **is** `chart_maps.bnf_dip.prep(...)["volx"]`: volume ÷ the average of the 20 sessions before it. The 2× is
  BNF's own `VOL_MULT`. Neither number is typed a second time.
- "Crossed 2×" = the session before was under it and this one is at or over it.
- Near the high = close in the top 40% of the day's range, near the low = the bottom 40% (`earnings.MIN_CLOSE_LOC`). These are
  bar facts. They do not say who traded.
- A value that cannot be read says so, never 0: "18 of 21 bars", "last bar 12-04", "bar saved 10:26".
- Frontend: `lib/rvolObs.ts`, `components/RvolObsCells.tsx`, `styles/rvolObs.css`. Without the block the three boards draw
  exactly what they drew before.

## When a daily bar is final

- `price_cache.cached_at` says when a name's record was last written. It proves the state of the **last** bar only.
- The last broad scan is 16:30 ET. The provider's final bar for day D is written at the first price update of D+1.
- A name outside that scan keeps whatever a single fetch left, for example 10:26 ET.
- So, for a last bar dated D: saved before D's close → **partial, refused**; later that day → **shown, "not final"**; on a later
  date → **final**.
- Limit: the correction for day D is the first step of the next day's price update. If it fails for a name, D keeps whatever was
  stored, while the save time moves on. That can be the 16:30 volume, or a **fragment saved before the close**. As the last bar
  the fragment then reads as final; as the prior bar it makes the prior read too low. Either can still print **"crossed 2×"**
  with no "not final" beside it. The store cannot show this.
- `window.missing` (sessions in the average with no bar) is null when the name could not be read: not counted is not zero.

## When the database is slow or down

The boards never wait for this read beyond the house's 2-second Mongo selection timeout (`mcp_rs.db.CLIENT_KWARGS`), and only
the viewer who started it waits. Everyone else gets the board at once without the columns, or with the reads already held for
that same table. A failed or overdue read shows "Relative volume could not be read." and is not tried again for
`FAL.FAIL_RETRY_SEC`.

## Facts that shape the design

1. Most names have no 20-session same-time baseline (tables below).
2. Today's minutes are never stored; only completed days are.
3. These boards get no live bars. A live same-time read needs new provider traffic, which waits for his yes.
4. Daily Gainers has its nightly build and its whole-market source off. Both stay off.
5. Stored day bars carry a naive stamp of 00:00 or 02:00. The date part is read; it is never converted to ET. `cached_at` is an
   epoch and is read in ET.
6. BNF's average counts half days. 2026-12-24 is inside the 20 sessions before 12-29.
7. An unadjusted 2:1 to 4:1 split reads as a volume jump; the scale guard fires only at a 5× close move.

## Measured on the 12-29 close

Read-only, stored data, 2026-12-30 02:06 ET. BNF 178 names, Oversold 180, Explosive Growth 41 (built Sunday 12-27), Golden Cross
37 (41 crosses found, 37 over the board's liquidity floor).

**Can the session be read?**

| Board | Names | ≥ 21 bars | Bar saved before the close | Last bar older | Readable | of those, final |
|---|---|---|---|---|---|---|
| BNF | 178 | 178 | **41** (23 watch, 18 recovered, 0 signal) | 0 | **137** | 0 |
| Oversold | 180 | 180 | 0 | 0 | **180** | 0 |
| Explosive Growth | 41 | 41 | 1 | 3 | **37** | 0 |
| Golden Cross | 37 | 37 | 0 | 0 | **37** | 0 |

None was final overnight: nearly all were saved at 16:30. Volume added after 16:30, 128 names on 12-28: median 0.6%, p75 3.0%,
p90 13.2%.

**The marks**

| Board | At or over 2× | Crossed 2× | Up ≥ 0.5 | Up ≥ 1.0 | Up ≥ 1.5 | Crossed on 12-28, same names | Crossed on 12-28, all listed |
|---|---|---|---|---|---|---|---|
| BNF | 17 | 10 (5 watch, 5 recovered) | 14 | 11 | 10 | 10 | 19 |
| Oversold | 3 | 1 | 7 | 1 | 1 | 2 | 2 |
| Explosive Growth | 3 | 2 | 5 | 2 | 1 | 1 | 1 |
| Golden Cross | 0 | 0 | 2 | 0 | 0 | 0 | 0 |

- One close. It sizes the list; it says nothing about results.
- 12-28 followed the 12-24 half day, which lifts a cross count. For BNF compare **10 with 10**, the same readable names. The 19
  also counts the 41 names whose 12-29 bar is refused.
- The 10 BNF crossings: 5 up day near the high, 3 up day near the low, 1 down day near the low, 1 mixed.

**Stored-minute days, last 20 full sessions**

| Board | median | 0 | ≥ 10 | ≥ 19 | 20 |
|---|---|---|---|---|---|
| BNF | 15 | 19 | 135 | 50 | 4 |
| Oversold | 10 | 47 | 112 | 20 | 1 |
| Explosive Growth | 19 | 2 | 34 | 23 | 1 |
| Golden Cross | 16 | 5 | 27 | 10 | 4 |

**Names whose every stored day has every minute** (264 BNF, Oversold and Growth names with ≥ 10 stored days)

| Through | 5 min | 30 min | 60 min | full day |
|---|---|---|---|---|
| Names that pass | 39 (15%) | 28 (11%) | 23 (9%) | 12 (4.5%) |

A stored day is a whole-day fetch, so a missing minute in it is a minute with no trade, not lost data.

**Overlaps:** BNF and Oversold 20, BNF and Growth 2, Oversold and Growth 1, Golden Cross and Oversold 3, Golden Cross and Growth 1.
De-duplicated: 377 names (399 rows), 410 with Golden Cross (436 rows).

**Cost of the read** in the running app: 0.5 to 0.8 s for BNF and for Oversold, 0.1 to 0.2 s for Growth, once per build (once an
hour for Growth).

## Real-time same-time relative volume: the costed option

Nothing here is built or switched on. Counts are the planner's run of 00:25 to 00:55 CT, when Oversold held 182 names (379
de-duplicated). The 02:06 ET run gave 377 names and 3,078 missing name-days; 410 and 3,299 with Golden Cross.

**What it buys, first.** With every minute day stored, the strict rule still passes few names: about 15% in the first 5 minutes,
11% at 30, 9% at 60, 4.5% at the close. **Without item d the cost buys a read for roughly 5 to 15% of names.**

**a. One-time warmup of the minute baseline**

| | BNF + Oversold + Growth | + Golden Cross |
|---|---|---|
| Names, de-duplicated | 379 | 412 |
| Name-days needed: names × 20 | 7,580 | 8,240 |
| Already stored | 4,470 | 4,909 |
| **Missing** | **3,110** | **3,331** |
| One request per missing day (the code we have) | 3,110 | 3,331 |
| One request per name for the whole range | **374** | **404** |

- One call takes a from-date and a to-date, up to 50,000 bars a page; 20 sessions of 04:00–20:00 minutes are at most 19,200. It
  needs a small new splitter by day.
- Time: a one-day request was measured at 0.15 s a name, so 3,110 take about 8 minutes, one after another. **Unknown:** the time of
  a 20-session range request.
- Space: about 166 MB more in today's document shape; about 24 MB for a compact store of regular-hours volumes only. Suggested:
  the compact one.

**b. Daily top-up, not a nightly full pull**
- One finished session per name per day: **379 requests**, about 1 minute. A full pull would be 7,580.
- A name that joins a board needs its own 20 sessions once. Between the 12-28 and 12-29 closes 65 of the 379 were new.
- After a split that name's 20 days must be fetched again: stored days keep the old share count.
- Later the stream's own bars can replace this. **Unknown:** whether stream volume equals the provider's finished minute bars.

**c. Live volume on the one existing socket**
- One connection per account is the hard limit, so names are added to the socket the app already holds. A second socket would
  knock out the live prices.

| Channel | Load | Status |
|---|---|---|
| Per-minute bars (`AM`), all 379 names | at most 379 messages a minute, about 6 a second | not handled by our code. **Unknown:** whether our plan includes it |
| Every trade (`T`), about half the names | 301 to 365 trades a second on average in regular hours, more at the open. The full 379 is unmeasured | code exists; heavy for the API process |

- **Unknown:** any cap on symbols per connection.
- Suggested: `AM`. First step after his yes: a short test of one symbol on the existing socket.

**d. Count a minute with no trade as zero volume**, when that day was fetched whole. This is what makes a, b and c useful. The switch
is in the intraday engine, set to strict.

**e. Or accept fewer than 20 sessions.** With 10, today's stored days already cover 135 of 178 BNF, 112 of Oversold, 34 of 41 Growth
and 27 of 37 Golden Cross names, before the no-trade-minute rule.

## His decisions

1. BNF itself still reads the 41 unfinished bars (its dip, its `Vol ×`, its signal candle). Not changed here. Leave, mark, or hold
   those rows out.
2. Turn the observation log on? It sees a day only when someone opens one of these boards. A once-a-day job on stored bars would
   close that gap, with no provider traffic.
3. What "acceleration" means, and at what number. 4. Whether 2× is right here too.
5. A cooldown, or none. It is off. A cooldown of n blocks a repeat of the same name and kind on the next n market days after
   the last record.
6. Alerts page or phone: neither is built.
7. Half days in the average: kept, as on BNF. **Correction:** the like-for-like BNF count is **10 crossed on 12-29 against 10 on
   12-28**, the same readable names. It is not 19 against 10: the 19 also counts names whose 12-29 bar is refused.
8. The costed option above. 9. The 40% cut for "near". 10. The read on Daily Gainers rows.
11. The app's price layer drops a last bar that repeats the previous close and volume (volume within 0.5%). Such a name reads one
    session older, so here it says "last bar" with the earlier date and is unavailable. Kept, as on every other board.
12. Float turnover is in the hover only, so a phone cannot reach it. Leave it, or print it in the $ traded cell.

## Probe and tests

Read-only, outside market hours; it refuses writes and web requests. The script and its output, which holds real names, stay out
of the repo in `eod-audits/research/2026-12-30_rvol/`.

```bash
docker exec -i -w /app cheetah-market-app-api-1 python - < rvol_obs_probe.py
```

Layout, in a real browser at 375, 430, 768 and 1280 px, dark and light:

```bash
RVOL_LAYOUT_SNAPSHOT=/tmp/rvol_ npx vitest run src/components/RvolObs.layout.test.tsx
node scripts/rvol-obs-layout-probe.mjs /tmp/rvol_bnf.html /tmp/rvol_oversold.html /tmp/rvol_growth.html
```

Tests: `backend/tests/test_rvol_obs_*_2026_12_30.py`; `frontend/src/lib/rvolObs.test.ts`,
`frontend/src/components/RvolObsCells.test.tsx`, `RvolObs.fixture.test.tsx`, `RvolObs.layout.test.tsx` and the three
`*.rvol.test.tsx`.

**Rollback:** remove the three `attach` calls; the boards draw what they drew before.
