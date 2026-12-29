# The four EMA 9 / 21 / 50 reads — Location, Slope, Order, Compression (2026-12-28)

Ask (Ajay via Dot, 2026-12-28 20:43 CT): the lesson's four reads "should be actual computed figures in the Luk boxes",
beside the existing Hot Sectors return windows, in Hot Sectors (sector ETF and member drilldown) and in the Luk tier UI.

**Facts only.** No threshold, no verdict, no gate, no signal, no order, no write. Both switches ship **off**.

## The figures (one module: `backend/chart_maps/ema_reads.py`)

| Read | Figure | Word |
|---|---|---|
| Location | EMA value, `close − EMA`, `(close / EMA − 1) × 100` | above / below / at |
| Slope | `(EMA_now / EMA_5_completed_bars_ago − 1) × 100`, per EMA | rising / falling / flat |
| Order | the three EMAs highest first, `>` between different values, `=` between equal ones | strict or not |
| Compression | `100 × (max EMA − min EMA) / the same bar's close`, now, 1 bar back, 5 bars back | narrowing / widening / same |

- EMA = the app's one EMA (`orderflow.signals.ema`, `ewm(span, adjust=False)`), full precision, never rounded.
- Words are decided on the unrounded figures with the house decimal compare (`gajjala.ledger._D`, the one `tier_of` uses).
  The page prints the served word; it never re-derives one from a printed number. A tiny non-zero figure prints with
  more digits (`+1.0e-7%`), never as `+0.00% rising`.
- Completed bars only (`sepa.short_term.bars.closed`). Daily is labelled "daily completed bars". Weekly is a separate
  block, "weekly completed weeks", built from complete weeks only (`bars.weeks` / `completed`); the developing week
  never enters.
- Unknown, never guessed: an EMA of span N with fewer than N bars; a slope without 5 more bars behind it; compression
  legs without the earlier bar; the whole read on a missing / non-positive close, a scale jump, an unadjusted split,
  a stale or unproven last bar. Each carries its reason.
- The Luk 50 / 150 tier is independent: `luk/tiers.py` does not import this module and this module's code does not
  mention the tier. A Leading name can sit below its 9 and 21 (pinned by a test).

## Where it shows

| Surface | What | Requests |
|---|---|---|
| 🥇 Luk tier boxes (Luk page + Watch List Luk section) | each row and each sector ETF: a closed "9 / 21 / 50" line that opens to the figures | none extra: rides in `GET /chart-maps/luk/tier-boxes` (`reads`, `etf_reads`) |
| 🔥 Hot Sectors drilldown | sector ETF (the 11 mapped sectors) and every member, under the unchanged 1d / 5d / 21d / 63d table | ONE `GET /rotation/ema-reads?symbols=…&sector=…` per opened panel |

Hot Sectors math, windows, ranking, chips and colours are untouched (`rotation/tracker.py` and `heat.py` do not import
the module; pinned).

## Switches (both on for the approved Dec 29 visible release)

- `chart_maps.luk.constants.LUK_TIER_BOXES_ON` — the boxes (and the reads inside them).
- `chart_maps.ema_reads.EMA_READS_ON` — the Hot Sectors route. Off → `{"state": "off"}`, nothing read, nothing drawn.

## Limits (said, not hidden)

- The windows on the Hot Sectors surface today are 1 / 5 / 21 / 63 sessions. No 10-session window exists in the
  rotation code; none was added (a new window is his call).
- A theme or an industry has no ETF mapped anywhere in the app; only the 11 sectors do (`tracker.SECTOR_ETF`). The
  panel says "no sector ETF mapped" instead of picking one.
- The strip's chips carry no reads (a chip is a group median, not one price series). Reads appear in the drilldown.
- One request reads at most `EMA_READS_MAX_SYMBOLS` (60) names; the answer says how many were asked and not read.
- Tier-box payload grows (about 25 KB → 158 KB on the 12-28 list before compression).
- PR #47's index read (`indexEmaRead.ts`) covers the same idea for the index chart and compares at printed 2 decimals.
  Nothing was lifted from it; when it lands it can call this module's output instead of its own math.

## Tests (synthetic only)

`backend/tests/test_ema_reads_2026_12_28.py` — known answers: a flat series (at / flat / `9 = 21 = 50` / width 0 /
same); a 2000-bar ramp (EMA trails by (N − 1) / 2 → 4, 10, 24.5; width `100 × 20.5 / T`, narrowing); a falling ramp;
a zigzag against an independent pure-Python EMA; short histories bar by bar; bad closes; split cliff and unadjusted
split; one bars read and one splits read for many names; switch off reads nothing.
Frontend: `EmaFourReads.test.tsx`, `HotSectorEmaReads.test.tsx`, additions in `LukTierBoxes.test.tsx` and
`SectorMembersModal.test.tsx`.
