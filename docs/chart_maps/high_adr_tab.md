# 📏 High ADR tab (Chart Maps) — 2026-12-07

Ajay 2026-12-07 (on the SEPA "Average Daily Range (ADR)" drill for NLST): "Can you create me a tab with high ADR next
to Gajjala and gajjala watch.." · "Sort by highest ADR" · "Ignore the board cards" · "I need a new tab for high ADR.,
do they have a real edge?"

## What it is

One table, no tiles or cards. It sits immediately before 👀 Gajjala's Watch (after 🚩 Gajjala's 1-min) in `CM_TABS`.
Every signed-in user with Chart Maps sees it (not owner-only).

| Piece | Where |
| --- | --- |
| Floors | `backend/sepa/adr.py` — `ADR_LEADER_MIN = 4.0` ("ADR ≥ 4% = tradeable", the SEPA drill's ≥4% leader gate / `adr_score`), `ADR_MOMENTUM_MIN = 6.0` ("≥ 6% = momentum-ready") |
| Builder | `backend/chart_maps/high_adr_tab.py` — pure `build(payload, *, include_etfs=False)`; `served()` memoises it per `sepa.scanner.latest_key()` |
| API | `GET /chart-maps/high-adr?etfs=0\|1` (`backend/chart_maps/api.py`), run in `asyncio.to_thread`, `_scrub`bed |
| FE | `frontend/src/components/HighAdrTab.tsx` (+ `src/styles/highAdr.css`), mounted in `pages/ChartMaps.tsx`; `isBoardTab('high_adr') === false` so no `/chart-maps` board fetch fires |

## Data

The latest SEPA scan (`sepa.scanner.load_latest_shared()` — the shared read-only dict; the builder copies fields and
never mutates the payload or a row). Rows = `all_results` with a finite `adr_pct ≥ ADR_LEADER_MIN`, sorted `adr_pct`
desc, ties symbol A→Z. `adr_pct` is the row's own `sepa.adr.adr_pct` (20 bars) — the same number the SEPA drill shows.
ETF rows are hidden by default and counted in `hidden_etfs`; `etfs=1` keeps them. None / NaN / inf ADR rows are
dropped and counted out of `rated`; every other float is scrubbed to null (no NaN in JSON). No price fetch, no thread,
no Mongo write. The scan row's `stage` is a dict; the table serves its stage number only.

Payload: `status` (`ready` | `no_scan`), `as_of` (scan `generated_at`, ISO in ET), `scan_rows`, `rated`, `min_adr`,
`momentum_min`, `hidden_etfs`, `count`, `rows[{symbol, name, last_close, day_change_pct, adr_pct, liquid,
avg_dollar_vol, stage, rs_rank, sector, industry, is_etf}]`, `note`.

## Table

Header: `N names · ADR ≥ 4% · scan as of <time ET> · M ETFs hidden [show]`, the served note under it. Columns: Symbol
(name on hover, opens the ticker page like every Chart Maps table) · Last · ADR % · Today % · Liquid ($ vol 50d, red
"thin" when the scan's liquidity check fails) · Stage · RS. ADR % desc by default; every header taps to sort, a second
tap flips, missing values sort last both ways. ADR ≥ the served `momentum_min` gets the stronger tone. On a 430px phone
the table scrolls sideways in its own box.

## Status

Display only. **MEASURED 2026-12-07: no edge (not shown).** 59 monthly formation dates, 2021-12-01 .. 2026-10-09,
names ≥ $1 with ≥ $2M/day: ADR ≥ 4% minus ADR < 4% mean 21-session excess = −0.69 pp (95% CI −1.92 to +1.12 over
dates; beta-matched −0.69, CI crosses 0). Closed −10% within 21 sessions: 51% vs 19%; hit +15%: 32% vs 10%. The lower
median of high-ADR names is mostly volatility drag, not an inverse edge (critic rebuild). Constants in
`chart_maps/high_adr_tab.py`, pinned to `backend/scripts/high_adr_measured.json`; study, report and audit in
`eod-audits/research/2026-12-07_high_adr_edge/` (the script reuses the resil_traits bar store on branch
research/resilience-traits-2026-12-07). Nothing here gates, pushes, ranks for a lane or trades.