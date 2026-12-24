/* marketSession — half days end at 13:00 ET; the next session is found by
 * exchange DATE (2026-12-24).
 *
 * On 2026-12-24 15:40 ET getMarketSession said 'live' (polls kept going as if
 * the market was open until 16:00, then 'after' to 20:00). Every case runs
 * under three browser zones — the helpers must not read the browser's clock
 * zone. Negatives: the day before the half day, the full holidays, a malformed
 * key, and an ordinary Tuesday that must equal the base-commit function.
 */
import { describe, it, expect, afterAll } from 'vitest';
import {
  getMarketSession, sessionCloseMinET, extCloseMinET, nextMarketDayKey,
  sessionOpenInstant, isHalfDay, dateKeyET, US_MARKET_HOLIDAYS,
} from './marketSession';
import {
  US_MARKET_HALF_DAYS, HALF_DAY_CLOSE_MIN_ET, HALF_DAY_EXT_CLOSE_MIN_ET,
} from './marketCalendar.generated';

/** The UTC instant that reads `h:mi` in New York on y-m-d (EST or EDT). */
function etInstant(y: number, mo: number, d: number, h: number, mi: number): Date {
  for (const off of [5, 4]) {
    const t = new Date(Date.UTC(y, mo - 1, d, h + off, mi));
    const p = new Intl.DateTimeFormat('en-US', {
      timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hour12: false,
    }).formatToParts(t);
    const g = (k: string) => parseInt(p.find(x => x.type === k)!.value, 10);
    if (g('year') === y && g('month') === mo && g('day') === d && g('hour') % 24 === h && g('minute') === mi) return t;
  }
  throw new Error('no such ET instant');
}

/** Frozen copy of the base-commit (6f553bb8) getMarketSession. */
function oldGetMarketSession(now: Date): string {
  const wday = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', weekday: 'short' }).format(now);
  if (wday === 'Sat' || wday === 'Sun') return 'closed';
  if (US_MARKET_HOLIDAYS[dateKeyET(now)]) return 'closed';
  const etParts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hour12: false,
  }).formatToParts(now);
  const hourRaw = etParts.find(p => p.type === 'hour')?.value || '0';
  const hh = hourRaw === '24' ? 0 : parseInt(hourRaw, 10);
  const mm = parseInt(etParts.find(p => p.type === 'minute')?.value || '0', 10);
  const t = hh + mm / 60;
  if (t >= 4.0 && t < 9.5) return 'pre';
  if (t >= 9.5 && t < 16.0) return 'live';
  if (t >= 16.0 && t < 20.0) return 'after';
  return 'closed';
}

const ENV = (globalThis as any).process.env as Record<string, string | undefined>;
const ORIG_TZ = ENV.TZ;
afterAll(() => { if (ORIG_TZ === undefined) delete ENV.TZ; else ENV.TZ = ORIG_TZ; });

describe.each(['UTC', 'America/Chicago', 'Asia/Tokyo'])('browser zone %s', (tz) => {
  const withTz = () => { ENV.TZ = tz; };

  it('the browser zone is really applied', () => {
    withTz();
    const off = new Date(Date.UTC(2026, 0, 15)).getTimezoneOffset();
    expect(off).toBe(tz === 'UTC' ? 0 : tz === 'Asia/Tokyo' ? -540 : 360);
  });

  it('reads the generated mirror', () => {
    withTz();
    expect(US_MARKET_HALF_DAYS).toContain('2026-12-24');
    expect(HALF_DAY_CLOSE_MIN_ET).toBe(780);
    expect(HALF_DAY_EXT_CLOSE_MIN_ET).toBe(1020);
    expect(isHalfDay('2026-12-24')).toBe(true);
    expect(isHalfDay('2026-11-27')).toBe(true);
    expect(isHalfDay('2026-12-23')).toBe(false);
    expect(isHalfDay('2026-12-25')).toBe(false);
  });

  it('close helpers: 780/1020 on a half day, 960/1200 otherwise', () => {
    withTz();
    expect(sessionCloseMinET('2026-12-24')).toBe(780);
    expect(extCloseMinET('2026-12-24')).toBe(1020);
    expect(sessionCloseMinET('2026-12-23')).toBe(960);
    expect(extCloseMinET('2026-12-23')).toBe(1200);
  });

  it('getMarketSession on the 12-24 half day', () => {
    withTz();
    const at = (h: number, m: number) => getMarketSession(etInstant(2026, 12, 24, h, m));
    expect(at(9, 29)).toBe('pre');
    expect(at(9, 30)).toBe('live');
    expect(at(12, 59)).toBe('live');
    expect(at(13, 0)).toBe('after');
    expect(at(15, 40)).toBe('after');
    expect(at(16, 59)).toBe('after');
    expect(at(17, 0)).toBe('closed');
    expect(at(19, 59)).toBe('closed');
  });

  it('NEGATIVE: the day before the half day runs to 16:00 / 20:00', () => {
    withTz();
    const at = (h: number, m: number) => getMarketSession(etInstant(2026, 12, 23, h, m));
    expect(at(13, 0)).toBe('live');
    expect(at(15, 59)).toBe('live');
    expect(at(16, 0)).toBe('after');
    expect(at(19, 59)).toBe('after');
    expect(at(20, 0)).toBe('closed');
  });

  it('NEGATIVE: full holidays and weekends stay closed', () => {
    withTz();
    expect(getMarketSession(etInstant(2026, 12, 25, 11, 0))).toBe('closed');
    expect(getMarketSession(etInstant(2026, 11, 26, 11, 0))).toBe('closed');
    expect(getMarketSession(etInstant(2026, 12, 26, 11, 0))).toBe('closed');
  });

  it('a July half day (EDT) closes 13:00 ET', () => {
    withTz();
    expect(getMarketSession(etInstant(2025, 7, 3, 12, 59))).toBe('live');
    expect(getMarketSession(etInstant(2025, 7, 3, 13, 0))).toBe('after');
    expect(getMarketSession(etInstant(2025, 7, 3, 17, 0))).toBe('closed');
  });

  it('an ordinary Tuesday, every 5 minutes, equals the base-commit function', () => {
    withTz();
    for (const [y, mo, d] of [[2026, 12, 22], [2026, 7, 14]]) {
      const start = etInstant(y, mo, d, 0, 0).getTime();
      for (let i = 0; i < 288; i++) {
        const t = new Date(start + i * 300_000);
        expect(getMarketSession(t)).toBe(oldGetMarketSession(t));
      }
    }
  });

  it('nextMarketDayKey steps the exchange date', () => {
    withTz();
    expect(nextMarketDayKey('2026-12-24')).toBe('2026-12-28');
    expect(nextMarketDayKey('2026-12-25')).toBe('2026-12-28');
    expect(nextMarketDayKey('2026-12-16')).toBe('2026-12-17');
    expect(nextMarketDayKey('2026-12-18')).toBe('2026-12-21');
    expect(nextMarketDayKey('2026-12-23')).toBe('2026-12-24');
    expect(nextMarketDayKey('2026-11-25')).toBe('2026-11-27');
    expect(nextMarketDayKey('2027-01-16')).toBe('2027-01-19');
    expect(nextMarketDayKey('2027-03-12')).toBe('2027-03-15');
    expect(nextMarketDayKey('2026-10-30')).toBe('2026-11-02');
    expect(nextMarketDayKey('2026-12-31')).toBe('2027-01-04');
  });

  it('NEGATIVE: nextMarketDayKey returns null on a malformed key', () => {
    withTz();
    expect(nextMarketDayKey('2026-12')).toBeNull();
    expect(nextMarketDayKey('')).toBeNull();
  });

  it('sessionOpenInstant is 09:30 New York in EST and EDT', () => {
    withTz();
    expect(sessionOpenInstant('2026-12-28')!.toISOString()).toBe('2026-12-28T14:30:00.000Z');
    expect(sessionOpenInstant('2026-07-14')!.toISOString()).toBe('2026-07-14T13:30:00.000Z');
    expect(sessionOpenInstant('2027-03-15')!.toISOString()).toBe('2027-03-15T13:30:00.000Z');
    expect(sessionOpenInstant('2026-11-02')!.toISOString()).toBe('2026-11-02T14:30:00.000Z');
    expect(sessionOpenInstant('bad')).toBeNull();
  });
});
