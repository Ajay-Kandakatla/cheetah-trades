// GENERATED — do not edit. Source: backend/supply_demand/timeframes.py HALF_DAYS
// and backend/market_hours/session_hours.py, via backend/scripts/gen_market_calendar.py --write.
// Drift fails backend/tests/test_market_calendar_mirror_2026_12_24.py and frontend/scripts/contracts.mjs.
// NOTE: 2027-12-23 is not on the NYSE page (read 2026-12-24); his call pending.

/** NYSE half days (YYYY-MM-DD, ET): the regular session closes early. */
export const US_MARKET_HALF_DAYS: readonly string[] = [
  '2025-07-03',
  '2025-11-28',
  '2025-12-24',
  '2026-11-27',
  '2026-12-24',
  '2027-11-26',
  '2027-12-23',
];

/** Regular close on a half day, minutes after 00:00 ET (13:00). */
export const HALF_DAY_CLOSE_MIN_ET = 780;

/** Extended-session close on a half day, minutes after 00:00 ET (17:00). */
export const HALF_DAY_EXT_CLOSE_MIN_ET = 1020;
