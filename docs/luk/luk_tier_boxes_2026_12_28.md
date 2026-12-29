# 🥇 Luk tiers by sector — three boxes (2026-12-28)

**Ask (Ajay via Dot):** "three visual boxes on the Luk page and Luk section of the shared Watch List: Leading /
Mediocre / Lagging, organized by sector/theme (sector ETF context alongside its member stocks)".

**Display only.** No rank, gate, flag, alert, order, write or provider fetch. Enabled for the visible release on Dec 29 per Ajay’s request (`LC.LUK_TIER_BOXES_ON = True`).
Rollback switch `False`: the route answers `{"state": "off"}` and nothing is drawn.

## Rule (existing, not new)

`chart_maps.luk.tiers.tier_of` on the last **closed** daily bar, against the daily `LC.LUK_TIER_EMAS` (50, 150):

| Box | Rule |
|---|---|
| Leading | close above both |
| Mediocre | between them, or exactly on either line (the row says which line) |
| Lagging | close below both |

The 9 / 21 / 50 cluster is timing context and is not part of the tier.

## Never forced

A name is placed only when its last closed bar is the expected closed session, its history covers both EMAs and no
split problem is read. Otherwise it is listed under "Not placed" with the reason:

| Reason | Meaning |
|---|---|
| `no_bars` | no saved daily bars |
| `no_closed_bar` | the session's bar is on file but not proven closed |
| `stale` | the last closed bar is older than the expected session |
| `short_history` | fewer closed bars than the long EMA needs |
| `split_questionable` | a split cliff, or a split on file the bars are not adjusted for (`cross.split_read`) |

## Sector and its ETF

Sector from `companies.store.get_many_cached`; ETF from `rotation.tracker.SECTOR_ETF`. The ETF's own tier is printed
beside the sector and never moves a stock: a stock can lead a lagging sector, and the row says "differs from this
box". A sector with no mapped ETF, or an ETF with no usable bars, says so. Theme (`sepa.universe.theme_for`) is a chip.

## Names and coverage

Names are the newest saved `luk_screens` doc (Pre-market, Leader, Potent; top `LUK_SCREEN_TOP_N` each). The payload
states the source, its date, how many were placed, and that the weekly observer roster is not deployed.
`tier_boxes.assemble(names=…)` takes any name list, so the roster can replace the source later with no other change.

Prior tier and direction are shown only when stored: the newest `luk_daily` facts dated before the row's as-of.

A sector shows its first `LUK_TIER_BOX_FOCUS_N` (5) names in saved-list order; "Show all" reveals the rest.

## Surfaces

- `GET /chart-maps/luk/tier-boxes` (public read like the Luk board; reads only).
- `components/LukTierBoxes.tsx`: on the 🥇 tab above the sub content, and in the Luk section of the Watch List.
  Three columns from 900px, one stack below. One GET on mount, no poll.

## Tests

`backend/tests/test_luk_tier_boxes_2026_12_28.py`, `frontend/src/components/LukTierBoxes.test.tsx`. Synthetic rows
only.

## Limits

- Coverage is the saved Luk lists, not the market.
- "Expected session" is the newest settled close by the house clock; a name whose saved bar lags it is not placed.
- A name with no split record on file is placed and counted; only a read problem keeps a name out.
- No whole-market final is stored, so "closed" rests on the cache write time, as elsewhere in the app.
