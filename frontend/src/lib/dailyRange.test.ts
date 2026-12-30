/* ATR9 / ADR9 on the page: the parser, today's range from bars, the ratios and the words (2026-12-30, spec atr9-adr9 §4 WP-2).
 * The golden blocks are the backend's (tests/test_daily_range_2026_12_30.py compares them key by key). Synthetic bars only. */
import { afterEach, describe, expect, it } from 'vitest';
import golden from '../test/fixtures/daily_range.json';
import {
  DR_WORDS, dailyRangeView, dayRangeOfBars, dayRangeOfFrames, etStampOfUtc, inRegularHours, parseDailyRange, readToday, widenDayRange,
  type DailyRange, type DailyRangePart, type DayRange,
} from './dailyRange';
import { parseFrame, type GgwFrame } from './gajjalaWatch';
import type { GgwLiveSym } from './ggwLive';

const G = golden as unknown as Record<string, any>;
const ok = (x: any = {}): DailyRange => parseDailyRange({ ...G.ok, ...x })!;
const D = ok();
const bar = (t: string, h = 13, l = 12.7, c = 12.9) => ({ t, o: c, h, l, c, v: 1 });
const at = (hm: string, ...x: number[]) => bar(`2026-12-17 ${hm}`, ...x);
const DAY: DayRange = { hi: 13.1, lo: 12.6, last: 12.9, from: '09:30', to: '14:05' };
const view = (d: DailyRange, day: DayRange | null, carries?: boolean) => dailyRangeView(d, readToday(d, day, carries));
const say = (ps: DailyRangePart[]) => ps.map((p) => `${p.lead ?? ''}${p.text}${p.wide ? `${p.wide})` : ''}`);
/** The two rows, then the fold. */
const face = (d: DailyRange, day: DayRange | null, carries?: boolean) => { const v = view(d, day, carries); return [say(v.values).join(' · '), say(v.today).join(' · ')].filter(Boolean); };
const fold = (d: DailyRange, day: DayRange | null, carries?: boolean) => say(view(d, day, carries).more);
const warns = (d: DailyRange, day: DayRange | null) => { const v = view(d, day); return say([...v.values, ...v.today, ...v.more].filter((p) => p.warn)); };

describe('parseDailyRange', () => {
  it('the five golden blocks come through whole', () => {
    for (const k of Object.keys(G)) expect(parseDailyRange(G[k]), k).toEqual(G[k]);
  });

  it('NEGATIVE: junk is null, never a number', () => {
    for (const v of [null, undefined, 0, 'x', [], {}, { state: 'ok' }, { ...G.ok, state: 'fine' }, { ...G.ok, adr9: -0.01 },
      { ...G.ok, atr9: null }, { ...G.ok, adr9: 'x' }, { ...G.ok, adr9: NaN }, { ...G.ok, adr9_pct: Infinity }, { ...G.ok, atr9: -1 },
      { ...G.ok, session: '12-17' }, { ...G.ok, as_of: null }, { ...G.ok, rth: null }, { ...G.ok, rth: ['16:00', '09:30'] },
      { ...G.ok, rth: ['9:30', '16:00'] }, { ...G.ok, scale_max: 1 }, { ...G.ok, n: 0 }, { ...G.store_down, text: null }]) {
      expect(parseDailyRange(v), JSON.stringify(v)).toBeNull();
    }
  });

  it('an unavailable block never carries a number, and a served day that is not whole reads as unread', () => {
    const u = parseDailyRange({ ...G.scale_changed, atr9: 1, adr9: 1, adr9_pct: 1, prev_close: 9 })!;
    expect([u.atr9, u.adr9, u.adr9_pct, u.prev_close]).toEqual([null, null, null, null]);
    expect(ok({ day_state: 'served', day: { hi: 1 } })).toMatchObject({ day: null, day_state: 'unread' });
    expect(ok({ day_state: 'served', day: { ...DAY, lo: 99 } })).toMatchObject({ day: null, day_state: 'unread' });
    expect(ok({ day_state: null, day: DAY })).toMatchObject({ day: null, day_state: null });
  });
});

describe('dayRangeOfBars', () => {
  const end = { frameMin: 1, stamp: 'end' } as const;
  const start = { frameMin: 1, stamp: 'start' } as const;

  it('an END stamp: 09:30 out, 09:31 in, 16:00 in, 16:01 out', () => {
    expect(dayRangeOfBars([at('09:30')], D, end)).toBeNull();
    expect(dayRangeOfBars([at('09:31')], D, end)).toEqual({ hi: 13, lo: 12.7, last: 12.9, from: '09:30', to: '09:31' });
    expect(dayRangeOfBars([at('16:00')], D, end)).toMatchObject({ from: '15:59', to: '16:00' });
    expect(dayRangeOfBars([at('16:01')], D, end)).toBeNull();
  });

  it('a START stamp: 09:29 out, 09:30 in, 15:59 in, 16:00 out', () => {
    expect(dayRangeOfBars([at('09:29')], D, start)).toBeNull();
    expect(dayRangeOfBars([at('09:30')], D, start)).toMatchObject({ from: '09:30', to: '09:31' });
    expect(dayRangeOfBars([at('15:59')], D, start)).toMatchObject({ from: '15:59', to: '16:00' });
    expect(dayRangeOfBars([at('16:00')], D, start)).toBeNull();
  });

  it('a half day ends at the served time', () => {
    const half = ok({ rth: ['09:30', '13:00'] });
    expect(dayRangeOfBars([at('13:00'), at('13:01', 99, 1, 50)], half, end)).toMatchObject({ hi: 13, lo: 12.7, to: '13:00' });
    expect(dayRangeOfBars([at('12:59'), at('13:00', 99, 1, 50)], half, start)).toMatchObject({ hi: 13, to: '13:00' });
  });

  it('NEGATIVE: the prior session, junk numbers and pre-market never count', () => {
    const bars = [bar('2026-12-16 15:59', 99, 1), at('08:00', 99, 1), at('10:00'), at('10:01', NaN, 12), at('10:02', 13, NaN),
      at('10:03', 12, 13), at('10:04', 13, 0), at('10:05', 13, 12.7, NaN), at('17:00', 99, 1)];
    expect(dayRangeOfBars(bars, D, end)).toEqual({ hi: 13, lo: 12.7, last: 12.9, from: '09:59', to: '10:00' });
    expect(dayRangeOfBars([], D, end)).toBeNull();
    expect(dayRangeOfBars([null, {}] as any, D, end)).toBeNull();
  });

  it('NEGATIVE: a date-only stamp gives nothing, always', () => {
    for (const o of [end, start, { frameMin: 5, stamp: 'end' } as const]) {
      for (const t of ['2026-12-17', '2026-12-17T10:00', '2026-12-17 10:00:00', '2026-12-17 ']) {
        expect(dayRangeOfBars([bar(t, 14.4, 12)], D, o), t).toBeNull();
      }
    }
  });

  it('`last` is the newest bar\'s close whatever the order handed over', () => {
    expect(dayRangeOfBars([at('10:01', 13, 12, 12.2), at('10:00', 13, 12, 12.8)], D, end)!.last).toBe(12.2);
  });
});

describe('dayRangeOfFrames', () => {
  const MIN: Record<string, number> = { '1m': 1, '5m': 5, '15m': 15 };
  const two = (n: number) => String(n).padStart(2, '0');
  const START = Date.UTC(2026, 11, 17, 9) / 1000;
  /** End stamps from..to (minutes of the day), every value the same but where `peak` says so. */
  const frame = (tf: string, from: number, to: number, peak: Record<number, [number, number]> = {}): GgwFrame => {
    const m = MIN[tf] ?? 1440;
    const ends: number[] = [];
    for (let e = from; e <= to; e += m) ends.push(e);
    return parseFrame({
      tf, label: tf,
      tile: { bars: ends.map((e) => { const [h, l] = peak[e] ?? [13, 12.8]; return { t: `2026-12-17 ${two(Math.floor(e / 60))}:${two(e % 60)}`, o: 12.9, h, l, c: 12.9, v: 1 }; }) },
      axis: { slots: 960 / m, x: ends.map((e) => (e - 240) / m - 1), shade: [{ from_slot: 720 / m, to_slot: 960 / m, kind: 'ah' }], ticks: [], start_epoch: START, frame_min: m, from_et: '04:00' },
    }, 'AAA')!;
  };
  const live = (by: Record<string, any[]>): GgwLiveSym => ({ last_epoch: 1, by });
  const lb = (bucket: number, h: number, l: number, c: number) => ({ bucket, o: c, h, l, c, v: 1, as_of: START + bucket * 60 });

  it('a cut 1-minute frame and a whole 5-minute frame give the whole day', () => {
    const one = frame('1m', 14 * 60, 14 * 60 + 5);
    const five = frame('5m', 9 * 60 + 35, 14 * 60, { 580: [13.4, 12.8], 700: [13, 12.1] });
    expect(dayRangeOfFrames([one, five], undefined, D)).toEqual({ hi: 13.4, lo: 12.1, last: 12.9, from: '09:30', to: '14:05' });
  });

  it('a first 5-minute bar stamped 09:50 starts at 09:45, and the 15-minute frame never pushes `to` past the 1-minute one', () => {
    expect(dayRangeOfFrames([frame('5m', 9 * 60 + 50, 10 * 60)], undefined, D)).toMatchObject({ from: '09:45', to: '10:00' });
    expect(dayRangeOfFrames([frame('15m', 9 * 60 + 45, 10 * 60 + 15), frame('1m', 9 * 60 + 31, 10 * 60 + 4)], undefined, D))
      .toMatchObject({ from: '09:30', to: '10:04' });
  });

  it('a live bar widens the range; an after-hours one does not', () => {
    const f = frame('1m', 9 * 60 + 31, 10 * 60);
    const next = 10 * 60 - 240;
    expect(dayRangeOfFrames([f], live({ '1m': [lb(next, 13.6, 12.5, 13.5)] }), D)).toEqual({ hi: 13.6, lo: 12.5, last: 13.5, from: '09:30', to: '10:01' });
    const late = frame('1m', 15 * 60 + 50, 16 * 60);
    const base = dayRangeOfFrames([late], undefined, D);
    expect(dayRangeOfFrames([late], live({ '1m': [lb(720, 20, 5, 19)] }), D)).toEqual(base);
  });

  it('NEGATIVE: a daily frame is not a minute frame; no frame, no range', () => {
    expect(dayRangeOfFrames([frame('1d', 600, 600)], undefined, D)).toBeNull();
    expect(dayRangeOfFrames([], undefined, D)).toBeNull();
  });

  it('NEGATIVE: the served averages are the same whatever the frames, their bars or the live prints say', () => {
    const nine = frame('1m', 9 * 60 + 31, 9 * 60 + 39, { 575: [20, 5] });
    expect(nine.tile.bars).toHaveLength(9);
    for (const fs of [[nine], [frame('5m', 575, 900)], [frame('15m', 585, 900)], []]) {
      const day = dayRangeOfFrames(fs, live({ '1m': [lb(400, 50, 1, 14)] }), D);
      expect(face(D, day)[0]).toBe('ATR9 $0.772 · ADR9 $0.644 (5.70% of prior close)');
    }
  });
});

describe('etStampOfUtc', () => {
  const env = (globalThis as any).process.env;
  const tz = env.TZ;
  afterEach(() => { if (tz === undefined) delete env.TZ; else env.TZ = tz; });

  it('winter, summer and a Z stamp; the same in every browser zone', () => {
    for (const zone of ['UTC', 'America/Chicago', 'Asia/Kolkata']) {
      env.TZ = zone;
      expect(etStampOfUtc('2026-12-29T14:30:00'), zone).toBe('2026-12-29 09:30');
      expect(etStampOfUtc('2026-07-01T13:30:00')).toBe('2026-07-01 09:30');
      expect(etStampOfUtc('2026-12-29T14:30:00Z')).toBe('2026-12-29 09:30');
      expect(etStampOfUtc('2026-12-30T02:15:00.000Z')).toBe('2026-12-29 21:15');
      expect(etStampOfUtc('2026-12-29T05:00:00')).toBe('2026-12-29 00:00');
    }
  });

  it('NEGATIVE: junk and other zones', () => {
    for (const v of ['', 'x', '2026-12-29', '2026-12-29T14:30:00-05:00', '2026-13-45T14:30:00', null, 5]) expect(etStampOfUtc(v as string), String(v)).toBeNull();
  });
});

describe('widenDayRange', () => {
  it('a price inside the session moves the high or low, the last and the clock', () => {
    expect(widenDayRange(DAY, 13.5, '2026-12-17 14:07', D)).toEqual({ ...DAY, hi: 13.5, last: 13.5, to: '14:07' });
    expect(widenDayRange(DAY, 12, '2026-12-17 14:01', D)).toEqual({ ...DAY, lo: 12, last: 12 });
  });

  it('NEGATIVE: no bar yet, another day, before 09:30, from 16:00 on, or junk change nothing', () => {
    expect(widenDayRange(null, 13, '2026-12-17 14:07', D)).toBeNull();
    for (const s of ['2026-12-18 14:07', '2026-12-17 09:29', '2026-12-17 16:00', '2026-12-17', null]) expect(widenDayRange(DAY, 99, s, D)).toBe(DAY);
    for (const px of [0, -1, NaN]) expect(widenDayRange(DAY, px, '2026-12-17 14:07', D)).toBe(DAY);
  });
});

describe('inRegularHours', () => {
  it('from the open up to, not with, the close of the served session', () => {
    expect(['09:29', '09:30', '15:59', '16:00'].map((t) => inRegularHours(`2026-12-17 ${t}`, D))).toEqual([false, true, true, false]);
    for (const s of ['2026-12-16 10:00', '2026-12-17', '', null]) expect(inRegularHours(s, D), String(s)).toBe(false);
  });
});

describe('readToday', () => {
  it('the worked example: true range 0.70 and range 0.50 are separate numbers', () => {
    const r = readToday(D, DAY);
    expect(r.range).toBeCloseTo(0.5, 9);
    expect(r.tr).toBeCloseTo(0.7, 9);
    expect(r.trOverAtr!.toFixed(2)).toBe('0.91');
    expect(r.rangeOverAdr!.toFixed(2)).toBe('0.78');
    expect([r.clock, r.why, r.trWhy]).toEqual(['to 14:05 ET', null, null]);
  });

  it('a gap up and a gap down count in the true range only', () => {
    expect(readToday(D, { ...DAY, hi: 15, lo: 14.5, last: 14.8 }).tr).toBeCloseTo(2.6, 9);
    expect(readToday(D, { ...DAY, hi: 11, lo: 10.5, last: 10.8 }).tr).toBeCloseTo(1.9, 9);
    expect(readToday(D, { ...DAY, hi: 11, lo: 10.5, last: 10.8 }).range).toBeCloseTo(0.5, 9);
  });

  it('no stored prior close: the range ratio alone, and why', () => {
    const r = readToday(ok({ prev_close: null }), DAY);
    expect([r.tr, r.trOverAtr, r.trWhy]).toEqual([null, null, DR_WORDS.noDtr]);
    expect(r.rangeOverAdr).not.toBeNull();
  });

  it('the scale guard starts exactly at the served line, both ways', () => {
    const shown = (last: number) => readToday(D, { hi: Math.max(last, 13), lo: Math.min(last, 12), last, from: '09:30', to: '10:00' });
    for (const last of [62, 70, 2.48, 1]) expect(shown(last), String(last)).toMatchObject({ trOverAtr: null, rangeOverAdr: null, why: "today's price is 5x or more away from the last stored close: ratios not shown" });
    for (const last of [61.99, 2.49]) expect(shown(last).why, String(last)).toBeNull();
  });

  it('one print is a real 0; no bar is no number', () => {
    expect(face(D, { hi: 12.4, lo: 12.4, last: 12.4, from: '09:30', to: '09:31' })[1]).toBe('today DTR/ATR9 0.00× · range/ADR9 0.00×');
    const r = readToday(D, null);
    expect([r.range, r.tr, r.trOverAtr, r.rangeOverAdr, r.clock]).toEqual([null, null, null, null, null]);
    expect(r.why).toBe('no range yet today');
  });

  it('the block\'s own day wins, and each day state says its own words', () => {
    const served = ok({ day: DAY, day_state: 'served' });
    expect(readToday(served, { ...DAY, hi: 99 }).rangeOverAdr!.toFixed(2)).toBe('0.78');
    expect(readToday(ok({ day_state: 'none' }), DAY).why).toBe('no range yet today');
    expect(readToday(ok({ day_state: 'unread' }), DAY).why).toBe("today's range could not be read");
    expect(warns(ok({ day_state: 'unread' }), null)).toEqual(["today's range could not be read"]);
    expect(warns(ok({ day_state: 'none' }), null)).toEqual([]);
  });

  it('a 0 average divides nothing: no Infinity and no NaN, and the fold says why', () => {
    const flat = ok({ atr9: 0, adr9: 0, adr9_pct: 0 });
    for (const day of [DAY, { hi: 12.4, lo: 12.4, last: 12.4, from: '09:30', to: '14:05' }]) {
      expect(readToday(flat, day)).toMatchObject({ trOverAtr: null, rangeOverAdr: null, why: null, clock: 'to 14:05 ET' });
      expect(face(flat, day)).toEqual(['ATR9 $0.00 · ADR9 $0.00 (0.00% of prior close)', 'today no DTR/ATR9 · no range/ADR9']);
      expect(fold(flat, day)).toEqual(expect.arrayContaining(['DTR/ATR9 not shown: ATR9 is 0', 'range/ADR9 not shown: ADR9 is 0', 'Range read to 14:05 ET']));
      expect(warns(flat, day)).toEqual([]);
    }
    expect(face(ok({ adr9: 0, adr9_pct: 0 }), DAY)[1]).toBe('today DTR/ATR9 0.91× · no range/ADR9');
  });

  it('a chart that does not read today\'s range shows no ratio', () => {
    expect(readToday(D, DAY, false)).toMatchObject({ trOverAtr: null, rangeOverAdr: null, clock: null, why: "today's range is not read on this chart" });
  });
});

describe('dailyRangeView', () => {
  const block = (k: string) => parseDailyRange(G[k])!;
  const VALUES = 'ATR9 $0.772 · ADR9 $0.644 (5.70% of prior close)';

  it('ok: two short rows; the daily words, the clock and what each number is are in the fold', () => {
    expect(face(block('ok'), DAY)).toEqual([VALUES, 'today DTR/ATR9 0.91× · range/ADR9 0.78×']);
    expect(fold(block('ok'), DAY)).toEqual([
      '9 sessions (daily), last session 12-16', 'Range read to 14:05 ET',
      "ATR9: Average true range of the last completed daily sessions (Wilder, 9). Daily bars, not this chart's bars.",
      "ADR9: Average of high minus low over the last 9 completed daily sessions. Daily bars, not this chart's bars. 5.70% = its average share of the prior close.",
      "DTR/ATR9 0.91× = Today's true range / ATR9. It counts the gap from the prior close. Regular hours only.",
      "Range/ADR9 0.78× = Today's range / ADR9. High minus low, regular hours only."]);
    expect(warns(block('ok'), DAY)).toEqual([]);
  });

  it('one session behind and not checked for a split', () => {
    expect(face(block('behind_unchecked'), DAY)).toEqual([VALUES, 'today no DTR/ATR9 · range/ADR9 0.78×']);
    expect(warns(block('behind_unchecked'), DAY)).toEqual(['today no DTR/ATR9', 'DTR/ATR9 unavailable: the prior close is not stored',
      'stored daily bars end 12-16, 12-17 is missing', 'split not checked']);
  });

  it('NEGATIVE: unavailable is one short amber row, never a 0; the whole served reason is in the fold', () => {
    const short: Record<string, string> = { scale_changed: 'price scale changed', split_unproven: 'split not adjusted yet', store_down: 'daily bars not read' };
    for (const k of Object.keys(short)) {
      expect(view(block(k), DAY), k).toEqual({
        values: [{ id: 'unavailable', text: `No ATR9/ADR9: ${short[k]}`, warn: true }], today: [],
        more: [{ id: 'reason', text: `ATR9/ADR9 unavailable: ${G[k].text}`, warn: true }],
      });
    }
    expect(face(parseDailyRange({ ...G.store_down, code: 'new_code' })!, null)).toEqual(['No ATR9/ADR9: see the reason']);
  });

  it('no ratio: a reason in a few words, whole in the fold', () => {
    expect(face(D, null)).toEqual([VALUES, 'no range yet today']);
    expect(fold(D, null)).not.toContain('no range yet today');
    const far = { hi: 70, lo: 60, last: 70, from: '09:30', to: '10:00' };
    expect(face(D, far)[1]).toBe('ratios not shown: price scale changed');
    expect(warns(D, far)).toEqual(['ratios not shown: price scale changed', "today's price is 5x or more away from the last stored close: ratios not shown"]);
    expect(face(D, DAY, false)).toEqual([VALUES]);
    expect(fold(D, DAY, false)).toContain("today's range is not read on this chart");
  });

  it('a late start, a restart of the history, another year, a finished day', () => {
    expect(fold(D, { ...DAY, from: '09:45' })).toContain('Range read from 09:45 to 14:05 ET');
    expect(fold(ok({ since: '2026-12-07' }), DAY)[0]).toBe('9 sessions (daily), last session 12-16, history since 12-07');
    expect(fold(ok({ session: '2027-01-08', as_of: '2027-01-07', since: '2026-12-28' }), null)[0]).toBe('9 sessions (daily), last session 01-07, history since 2026-12-28');
    const past = ok({ is_today: false });
    expect(face(past, { ...DAY, to: '16:00' })[1]).toBe('12-17 DTR/ATR9 0.91× · range/ADR9 0.78×');
    expect(fold(past, { ...DAY, to: '16:00' })).toContain('Range read 12-17 to 16:00 ET');
    expect(face(past, null)[1]).toBe('no 12-17 bars on this chart');
    expect(fold(past, null, false)).toContain('12-17 range is not read on this chart');
  });

  it('NEGATIVE: no word that reads as a call', () => {
    const all = Object.keys(G).flatMap((k) => [...face(block(k), DAY), ...fold(block(k), DAY)])
      .concat(Object.values(DR_WORDS).map((w) => (typeof w === 'string' ? w : ''))).join(' ');
    expect(all).not.toMatch(/\b(buy|sell|bullish|bearish|signal|edge|bounce)\b/i);
  });
});

describe('NEGATIVE: 9 minutes is never 9 days (source)', () => {
  it('the page side holds no average over bars', async () => {
    const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const root = `${(globalThis as any).process.cwd()}/src`;
    const code = (p: string) => (fs.default || fs).readFileSync(`${root}/${p}`, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/[^\n]*/g, '$1');
    const lib = code('lib/dailyRange.ts');
    expect(lib).not.toMatch(/\.reduce\(|\bsum\b|\bmean\b|\bema\w*\(|sma\(|slice\(-/i);
    expect(lib).not.toMatch(/atr9\s*=[^=]|adr9\s*=[^=]/);
    expect(code('components/DailyRange.tsx')).not.toMatch(/fetch\(|\.reduce\(/);
    expect(code('lib/tvcIndicators.ts')).not.toMatch(/['"](atr|adr)/i);
  });
});
