# SEPA Short Term fixtures — frozen 2026-12-24

**2026-12-24.** `price_cache` docs of 30 names as stored on 2026-12-24 (cached 16:00 ET, after the 13:00 half-day
close), read once, read-only, by the design probe (one `find`, no fetch, no write). One file per symbol:
`{symbol, cached_at, bars: [[stamp, open, high, low, close, volume], ...]}`, stamps as stored (00:00 / 02:00 / 05:00).

- `scan_rows.json` — RS rank, template count, stage, candidate, ETF and entry-setup type from the latest scan.
- `live_golden.json` — outputs of the live detectors on these bars, recorded on the base commit `35ff3adb` before any
  edit of this build (`tests/test_sst_live_unchanged.py --record`). Never re-record to turn a red test green.
- Loaded through `tests/_sst_fixtures.py`; import it, never copy it.

These names prove behaviour. **They cannot choose a number** (spec §5.1). VRDN and BRBR were seen before the 1% flag-high
zone was set.
