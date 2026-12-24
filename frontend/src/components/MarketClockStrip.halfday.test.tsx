/* MarketClockStrip.computeSession — half days and the next session (2026-12-24).
 *
 * At 15:40 ET on 2026-12-24 the strip said "Market open · Close in 20m";
 * every weekday evening it printed "Opens tomorrow 8:30 AM CT", wrong every
 * Friday and before every holiday (tonight included). Everything is decided in
 * ET minutes on the ET date and printed in CT; the next session is stepped by
 * exchange date. Every case runs under three browser zones. NEGATIVE: an
 * ordinary Tuesday equals the base-commit function string for string.
 */
import { describe, it, expect, afterAll, vi } from 'vitest';
import { render, screen } from '@testing-library/react';

const flags = vi.hoisted(() => ({ nullNext: false }));
vi.mock('../lib/marketSession', async (importOriginal) => {
  const orig = await importOriginal<typeof import('../lib/marketSession')>();
  return { ...orig, nextMarketDayKey: (k: string) => (flags.nullNext ? null : orig.nextMarketDayKey(k)) };
});

import { computeSession, MarketClockStrip } from './MarketClockStrip';
import { US_MARKET_HOLIDAYS, dateKeyET } from '../lib/marketSession';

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

// ── Frozen copy of the base-commit (6f553bb8) computeSession, ordinary days only ──
function oldTimeInTZ(d: Date, tz: string) {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: tz, weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false,
  }).formatToParts(d);
  const get = (t: string) => parts.find(p => p.type === t)?.value || '';
  const hh = parseInt(get('hour') === '24' ? '00' : get('hour'), 10);
  const mm = parseInt(get('minute'), 10);
  return { minutes: hh * 60 + mm, weekday: ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].indexOf(get('weekday')) };
}
function oldDur(mins: number): string {
  if (mins < 0) return '0m';
  const h = Math.floor(mins / 60); const m = mins % 60;
  return h === 0 ? `${m}m` : `${h}h ${m}m`;
}
function oldComputeSession(d: Date) {
  const { minutes } = oldTimeInTZ(d, 'America/Chicago');
  const OPEN = 8 * 60 + 30, CLOSE = 15 * 60, PRE = 3 * 60, AFTER = 19 * 60;
  if (US_MARKET_HOLIDAYS[dateKeyET(d)]) throw new Error('ordinary days only');
  const today = 'Next SEPA scan: today 15:30 CT (after close)';
  if (minutes < PRE) return { label: 'Market closed', detail: `Pre-market opens in ${oldDur(PRE - minutes)} (3:00 AM CT)`, mood: 'closed', nextScan: today };
  if (minutes < OPEN) return { label: 'Pre-market', detail: `Opens in ${oldDur(OPEN - minutes)} (8:30 AM CT / 9:30 AM ET)`, mood: 'pre', nextScan: today };
  if (minutes < CLOSE) return { label: 'Market open', detail: `Close in ${oldDur(CLOSE - minutes)} (3:00 PM CT / 4:00 PM ET)`, mood: 'live', nextScan: today };
  if (minutes < AFTER) return {
    label: 'After hours', detail: `Closed at 3:00 PM CT · After-hours ends ${oldDur(AFTER - minutes)}`, mood: 'after',
    nextScan: minutes < (15 * 60 + 30) ? 'SEPA scan running soon — fresh ratings shortly' : 'SEPA scan ran at 15:30 CT — ratings reflect today\'s close',
  };
  return { label: 'Market closed', detail: `Opens tomorrow 8:30 AM CT (in ${oldDur((24 * 60 - minutes) + OPEN)})`, mood: 'closed',
    nextScan: 'SEPA scan ran at 15:30 CT — ratings reflect today\'s close' };
}

const RAN = 'SEPA scan ran at 15:30 CT — ratings reflect today\'s close';
const TODAY = 'Next SEPA scan: today 15:30 CT (after close)';
const SOON = 'SEPA scan running soon — fresh ratings shortly';

const ENV = (globalThis as any).process.env as Record<string, string | undefined>;
const ORIG_TZ = ENV.TZ;
afterAll(() => { if (ORIG_TZ === undefined) delete ENV.TZ; else ENV.TZ = ORIG_TZ; flags.nullNext = false; });

describe.each(['UTC', 'America/Chicago', 'Asia/Tokyo'])('browser zone %s', (tz) => {
  const at = (y: number, mo: number, d: number, h: number, mi: number) => {
    ENV.TZ = tz;
    return computeSession(etInstant(y, mo, d, h, mi));
  };

  it('12-24 half day, through the session', () => {
    const s1259 = at(2026, 12, 24, 12, 59);
    expect(s1259.label).toBe('Market open');
    expect(s1259.detail).toBe('Close in 1m (12:00 PM CT / 1:00 PM ET, early close)');
    expect(s1259.nextScan).toBe(TODAY);

    const s1300 = at(2026, 12, 24, 13, 0);
    expect(s1300.label).toBe('After hours');
    expect(s1300.mood).toBe('after');
    expect(s1300.detail).toBe('Closed at 12:00 PM CT (early close) · After-hours ends 4h 0m');
    expect(s1300.nextScan).toBe(TODAY);

    expect(at(2026, 12, 24, 13, 5).detail).toBe('Closed at 12:00 PM CT (early close) · After-hours ends 3h 55m');

    const s1540 = at(2026, 12, 24, 15, 40);
    expect(s1540.label).toBe('After hours');
    expect(s1540.label.toLowerCase()).not.toContain('open');
    expect(s1540.nextScan).not.toContain('running soon');
    expect(s1540.nextScan).toBe(TODAY);
    expect(s1540.detail).toBe('Closed at 12:00 PM CT (early close) · After-hours ends 1h 20m');

    expect(at(2026, 12, 24, 16, 5).nextScan).toBe(SOON);
    expect(at(2026, 12, 24, 16, 30).nextScan).toBe(RAN);
    const s1659 = at(2026, 12, 24, 16, 59);
    expect(s1659.label).toBe('After hours');
    expect(s1659.detail).toBe('Closed at 12:00 PM CT (early close) · After-hours ends 1m');
  });

  it('12-24 after the 17:00 extended close names Monday', () => {
    const s17 = at(2026, 12, 24, 17, 0);
    expect(s17.label).toBe('Market closed');
    expect(s17.detail).toBe('Opens Mon 8:30 AM CT (in 88h 30m)');
    expect(s17.nextScan).toBe(RAN);
    const s2030 = at(2026, 12, 24, 20, 30);
    expect(s2030.detail).toBe('Opens Mon 8:30 AM CT (in 85h 0m)');
    expect(s2030.detail).not.toContain('tomorrow');
  });

  it('12-25 Christmas → Monday 12-28', () => {
    const noon = at(2026, 12, 25, 12, 0);
    expect(noon.label).toBe('Market closed · Christmas');
    expect(noon.detail).toBe('US market holiday. Opens in 69h 30m (next trading day Mon 8:30 AM CT)');
    expect(at(2026, 12, 25, 20, 30).detail).toBe('US market holiday. Opens in 61h 0m (next trading day Mon 8:30 AM CT)');
  });

  it('Friday evening names Monday; Wednesday evening says tomorrow', () => {
    expect(at(2026, 12, 18, 20, 30).detail).toBe('Opens Mon 8:30 AM CT (in 61h 0m)');
    expect(at(2026, 12, 16, 20, 30).detail).toBe('Opens tomorrow 8:30 AM CT (in 13h 0m)');
  });

  it('NEGATIVE: Wed 12-23 evening is "tomorrow" — the half day 12-24 is a session', () => {
    expect(at(2026, 12, 23, 20, 30).detail).toBe('Opens tomorrow 8:30 AM CT (in 13h 0m)');
    expect(at(2026, 12, 23, 15, 40).label).toBe('Market open');
    expect(at(2026, 12, 23, 15, 40).detail).toBe('Close in 20m (3:00 PM CT / 4:00 PM ET)');
  });

  it('Thanksgiving names Friday; Fri 11-27 is a half day', () => {
    expect(at(2026, 11, 26, 12, 0).detail).toBe('US market holiday. Opens in 21h 30m (next trading day Fri 8:30 AM CT)');
    expect(at(2026, 11, 25, 20, 30).detail).toBe('Opens Fri 8:30 AM CT (in 37h 0m)');
    const s1301 = at(2026, 11, 27, 13, 1);
    expect(s1301.label).toBe('After hours');
    expect(s1301.detail).toContain('(early close)');
    const s1701 = at(2026, 11, 27, 17, 1);
    expect(s1701.label).toBe('Market closed');
    expect(s1701.detail).toBe('Opens Mon 8:30 AM CT (in 64h 29m)');
  });

  it('Saturday before MLK Monday names Tuesday, detail and scan line alike', () => {
    const s = at(2027, 1, 16, 12, 0);
    expect(s.label).toBe('Weekend · Market closed');
    expect(s.detail).toBe('Opens Tue 8:30 AM CT (in ~69h)');
    expect(s.nextScan).toBe('Next SEPA scan: Tue 15:30 CT (after close)');
    const ordinary = at(2026, 12, 19, 12, 0);
    expect(ordinary.detail).toBe('Opens Mon 8:30 AM CT (in ~45h)');
    expect(ordinary.nextScan).toBe('Next SEPA scan: Mon 15:30 CT (after close)');
  });

  it('DST: exact countdowns across both clock changes and in July', () => {
    // Fri 2027-03-12 20:30 EST → Mon 03-15 09:30 EDT = 60 real hours (not 61)
    expect(at(2027, 3, 12, 20, 30).detail).toBe('Opens Mon 8:30 AM CT (in 60h 0m)');
    // Fri 2026-10-30 20:30 EDT → Mon 11-02 09:30 EST = 62 real hours
    expect(at(2026, 10, 30, 20, 30).detail).toBe('Opens Mon 8:30 AM CT (in 62h 0m)');
    // July evening: 13h, not the old 14:30Z stamp's 14h
    expect(at(2026, 7, 14, 20, 30).detail).toBe('Opens tomorrow 8:30 AM CT (in 13h 0m)');
  });

  it('NEGATIVE: an ordinary Tuesday, every 5 minutes 01:00–23:55 ET, equals the base commit', () => {
    for (const [y, mo, d] of [[2026, 12, 22], [2026, 7, 14]]) {
      ENV.TZ = tz;
      const start = etInstant(y, mo, d, 1, 0).getTime();
      for (let i = 0; i < 276; i++) {
        const t = new Date(start + i * 300_000);
        expect(computeSession(t)).toEqual(oldComputeSession(t));
      }
    }
  });

  it('NEGATIVE: literal strings printed by the base commit on Tue 2026-12-22', () => {
    expect(at(2026, 12, 22, 1, 0)).toEqual({ label: 'Market closed', detail: 'Pre-market opens in 3h 0m (3:00 AM CT)', mood: 'closed', nextScan: TODAY });
    expect(at(2026, 12, 22, 8, 20)).toEqual({ label: 'Pre-market', detail: 'Opens in 1h 10m (8:30 AM CT / 9:30 AM ET)', mood: 'pre', nextScan: TODAY });
    expect(at(2026, 12, 22, 16, 40)).toEqual({ label: 'After hours', detail: 'Closed at 3:00 PM CT · After-hours ends 3h 20m', mood: 'after', nextScan: RAN });
    expect(at(2026, 12, 22, 20, 50)).toEqual({ label: 'Market closed', detail: 'Opens tomorrow 8:30 AM CT (in 12h 40m)', mood: 'closed', nextScan: RAN });
  });

  it('NEGATIVE: no next session → "Next open unknown", no countdown', () => {
    flags.nullNext = true;
    try {
      const hol = at(2026, 12, 25, 12, 0);
      expect(hol.detail).toBe('US market holiday. Next open unknown');
      const eve = at(2026, 12, 24, 20, 30);
      expect(eve.detail).toBe('Next open unknown');
      const wk = at(2026, 12, 26, 12, 0);
      expect(wk.detail).toBe('Next open unknown');
      expect(wk.detail).not.toMatch(/\bin\b/);
    } finally {
      flags.nullNext = false;
    }
  });
});

describe('MarketClockStrip renders the half-day state', () => {
  it('shows After hours at 15:40 ET on 12-24', () => {
    vi.useFakeTimers();
    vi.setSystemTime(etInstant(2026, 12, 24, 15, 40));
    try {
      render(<MarketClockStrip />);
      expect(screen.getByText(/After hours/)).toBeInTheDocument();
      expect(screen.queryByText(/Market open/)).toBeNull();
      expect(screen.getByText(/early close/)).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
