/* The 5-minute read, pure (2026-12-29, spec §4.1 and §5). The bars are the spec's synthetic 2037 table: the backend test
 * builds the same numbers from minutes, on the engine and on a plain loop. */
import { describe, expect, it } from 'vitest';
import { aboutFive, buildFive, delayMs, developingLine, parseIntraday, verdictOf, type Five, type IntradayRead } from './indexIntraday';
import { readEmaFrame, type Side } from './indexEmaRead';
import src from './indexIntraday.ts?raw';

type Trio = [number, number, number];
type Bar = { day: string; t: string; close: number; prev: number; vwap: number; e: Trio; before: Trio; bars: number };
const ms = (d: string, t: string) => Date.parse(`${d}T${t}-05:00`);
const T: Record<string, Bar> = {
  '12-22 09:35': { day: '2037-12-22', t: '09:35', close: 505.15, prev: 505.05, vwap: 505.231601, e: [505.095983, 504.997201, 504.715176], before: [505.082478, 504.981921, 504.697428], bars: 259 },
  '12-22 10:35': { day: '2037-12-22', t: '10:35', close: 505.43, prev: 505.33, vwap: 505.319216, e: [505.357497, 505.24791, 504.959868], before: [505.339372, 505.229701, 504.940679], bars: 271 },
  '12-22 16:00': { day: '2037-12-22', t: '16:00', close: 506.67, prev: 506.57, vwap: 505.962478, e: [506.644156, 506.542201, 506.25746], before: [506.637694, 506.529421, 506.240621], bars: 336 },
  '12-24 13:00': { day: '2037-12-24', t: '13:00', close: 506.16, prev: 506.06, vwap: 505.59831, e: [505.95777, 505.831486, 505.540448], before: [505.907212, 505.798635, 505.515161], bars: 300 },
  '12-28 09:35': { day: '2037-12-28', t: '09:35', close: 505.15, prev: 505.05, vwap: 505.231601, e: [505.095982, 504.99436, 504.600253], before: [505.082478, 504.978796, 504.577814], bars: 175 },
  '12-28 10:35': { day: '2037-12-28', t: '10:35', close: 505.43, prev: 505.33, vwap: 505.319216, e: [505.357497, 505.247005, 504.88876], before: [505.339371, 505.228705, 504.866669], bars: 187 },
};
const mirror = (b: Bar): Bar => {
  const m = (x: number) => Number((1000 - x).toFixed(6));
  return { ...b, close: m(b.close), prev: m(b.prev), vwap: m(b.vwap), e: b.e.map(m) as Trio, before: b.before.map(m) as Trio };
};
const SESSIONS: Record<string, [string, string | null]> = {
  '2037-12-21': ['16:00:00', '2037-12-22'], '2037-12-22': ['16:00:00', '2037-12-23'], '2037-12-24': ['13:00:00', '2037-12-28'], '2037-12-28': ['16:00:00', '2037-12-29'],
};
const c2 = (x: number) => Number(x.toFixed(2));
const wireRow = (b: Bar) => ({
  ok: true, reason: null, bar_ms: ms(b.day, `${b.t}:00`), vwap: b.vwap, closes: [b.prev, b.close], bars: b.bars, ema_reason: null as string | null,
  curves: ['ema9', 'ema21', 'ema50'].map((tone, i) => ({ tone, values: [c2(b.before[i]), c2(b.e[i])] as (number | null)[], last: b.e[i] as number | null })),
});
const bad = (reason: string | null) => ({ ok: false, reason, bar_ms: null, vwap: null, closes: [], curves: [], bars: 0, ema_reason: null });
const wire = (day: string, row: unknown, over: Record<string, unknown> = {}) => ({
  server_ms: ms(day, '12:00:00'), frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, retry_sec: 55, reason: null, next_ms: null,
  session: {
    date: day, open_ms: ms(day, '09:30:00'), close_ms: ms(day, SESSIONS[day][0]),
    next_open_ms: SESSIONS[day][1] && ms(SESSIONS[day][1] as string, '09:30:00'),
  },
  rows: { SPY: row, QQQ: row }, ...over,
});
const read = (day: string, row: unknown, over: Record<string, unknown> = {}): IntradayRead => parseIntraday(wire(day, row, over))!;
const of = (b: Bar, now: number) => buildFive('SPY', read(b.day, wireRow(b)), false, now);
/** Line 3 as the header prints it. */
const text = (f: Five) => ['5m', f.word, f.tag, f.vwap].filter(Boolean).join(' ');
const soon = (b: Bar) => ms(b.day, `${b.t}:00`) + 31_000;

describe('the table', () => {
  it.each([
    ['12-22 09:35', '5m Mixed at 09:35 below VWAP 505.23', 'Up: order 9 > 21 > 50, EMA 9, 21 and 50 rising. Down: close below VWAP.'],
    ['12-22 10:35', '5m Bullish at 10:35 above VWAP 505.32', 'Up: close above VWAP, order 9 > 21 > 50, EMA 9, 21 and 50 rising.'],
    ['12-28 09:35', '5m Mixed at 09:35 below VWAP 505.23', 'Up: order 9 > 21 > 50, EMA 9, 21 and 50 rising. Down: close below VWAP.'],
    ['12-28 10:35', '5m Bullish at 10:35 above VWAP 505.32', 'Up: close above VWAP, order 9 > 21 > 50, EMA 9, 21 and 50 rising.'],
  ])('%s', (k, line3, why) => {
    const f = of(T[k], soon(T[k]));
    expect([text(f), f.why]).toEqual([line3, why]);
  });

  it('the two closing bars are shown Closed, their verdict only in the ⓘ; 16:00 is Mixed: EMA 9 flat at the cent', () => {
    const a = of(T['12-22 16:00'], soon(T['12-22 16:00']));
    expect(text(a)).toBe('5m Closed at 16:00 above VWAP 505.96');
    expect(a.line).toBe('Closed. Last 5-minute read: Mixed · bar closed 16:00 ET, 12-22');
    expect(a.why).toBe('Up: close above VWAP, order 9 > 21 > 50, EMA 21 and 50 rising. Neither: EMA 9 flat.');
    const b = of(T['12-24 13:00'], soon(T['12-24 13:00']));
    expect(text(b)).toBe('5m Closed at 13:00 above VWAP 505.60');
    expect(b.line).toBe('Closed. Last 5-minute read: Bullish · bar closed 13:00 ET, 12-24');
  });

  it('the mirror is Bearish, and says each leg', () => {
    const f = of(mirror(T['12-22 10:35']), soon(T['12-22 10:35']));
    expect([f.state, text(f)]).toEqual(['bearish', '5m Bearish at 10:35 below VWAP 494.68']);
    expect(f.why).toBe('Down: close below VWAP, order 50 > 21 > 9, EMA 9, 21 and 50 falling.');
    expect(f.num).toBe('At 10:35: close 494.57 · VWAP 494.68 · 5-minute EMA 9 494.64, 21 494.75, 50 495.04');
  });

  it('NEGATIVE: a close at the printed VWAP is at it, not above: Mixed', () => {
    const b = { ...T['12-22 10:35'], close: 505.32 };
    expect(b.vwap).toBe(505.319216);
    const f = of(b, soon(b));
    expect([f.state, text(f)]).toEqual(['mixed', '5m Mixed at 10:35 at VWAP 505.32']);
    expect(f.why).toBe('Up: order 9 > 21 > 50, EMA 9, 21 and 50 rising. Neither: close at VWAP.');
  });

  it('the ⓘ lines of an open bar', () => {
    const f = of(T['12-22 09:35'], soon(T['12-22 09:35']));
    expect(f.line).toBe('5-minute read: Mixed · bar closed 09:35 ET, 12-22');
    expect(f.num).toBe('At 09:35: close 505.15 · VWAP 505.23 · 5-minute EMA 9 505.10, 21 505.00, 50 504.72');
    expect(f.aria).toBe('5-minute read mixed at 09:35 ET, close below VWAP 505.23.');
  });
});

describe('the five legs', () => {
  const UP = { side: 'above' as Side, e: [103, 102, 101], before: [102, 101, 100] };
  const DOWN = { side: 'below' as Side, e: [101, 102, 103], before: [102, 103, 104] };
  const run = (x: { side: Side; e: (number | null)[]; before: (number | null)[] }) => verdictOf(x.side, readEmaFrame({
    asOf: null, closes: [100, 100], curves: ['ema9', 'ema21', 'ema50'].map((tone, i) => ({ tone, values: [x.before[i], x.e[i]], last: x.e[i] })),
  }));
  const swap = (l: number[], i: number, v: number | null) => l.map((x, j) => (j === i ? v : x));

  it('all five one way', () => {
    expect([run(UP).verdict, run(DOWN).verdict]).toEqual(['bullish', 'bearish']);
  });

  it.each([
    ['close below', { ...UP, side: 'below' as Side }, 'down', 'close below VWAP'],
    ['close at', { ...UP, side: 'at' as Side }, 'neither', 'close at VWAP'],
    ['order turned', { ...UP, e: [101, 102, 103], before: [100, 101, 102] }, 'down', 'order 50 > 21 > 9'],
    ['order tangled', { ...UP, e: [102, 103, 101], before: [101, 102, 100] }, 'neither', 'order 21 > 9 > 50'],
    ['order equal', { ...UP, e: [102, 102, 101], before: [101, 101, 100] }, 'neither', 'order 9 = 21 > 50'],
    ...[9, 21, 50].flatMap((n, i) => [
      [`EMA ${n} falling`, { ...UP, before: swap(UP.before, i, 104) }, 'down', `EMA ${n} falling`],
      [`EMA ${n} flat`, { ...UP, before: swap(UP.before, i, UP.e[i]) }, 'neither', `EMA ${n} flat`],
      [`EMA ${n} flat at the cent`, { ...UP, before: swap(UP.before, i, UP.e[i] - 0.004) }, 'neither', `EMA ${n} flat`],
      [`EMA ${n} rising in a fall`, { ...DOWN, before: swap(DOWN.before, i, 100) }, 'up', `EMA ${n} rising`],
    ]),
  ] as [string, typeof UP, 'up' | 'down' | 'neither', string][])('NEGATIVE: %s alone gives Mixed and is named', (_n, x, group, said) => {
    const r = run(x);
    expect(r.verdict).toBe('mixed');
    expect(r[group]).toEqual([said]);
  });

  it.each([
    ['no VWAP side', { ...UP, side: 'unknown' as Side }],
    ...[0, 1, 2].flatMap((i) => [
      [`EMA ${i} missing`, { ...UP, e: swap(UP.e, i, null) }], [`EMA ${i} has no bar before`, { ...UP, before: swap(UP.before, i, null) }],
      [`EMA ${i} missing in a conflict`, { ...UP, side: 'below' as Side, e: swap(UP.e, i, null) }],
    ]),
  ] as [string, typeof UP][])('NEGATIVE: %s gives Unavailable, never Mixed', (_n, x) => {
    expect(run(x).verdict).toBe('unavailable');
  });

  it('a row without its averages keeps its VWAP, its time and the reason', () => {
    const b = T['12-22 10:35'];
    const f = buildFive('SPY', read(b.day, { ...wireRow(b), curves: [], ema_reason: 'the session before is not on file' }), false, soon(b));
    expect([f.state, text(f), f.line, f.why]).toEqual(['unavailable', '5m Unavailable 10:35 above VWAP 505.32', '5-minute read unavailable: the session before is not on file', null]);
    expect(f.num).toBe('At 10:35: close 505.43 · VWAP 505.32 · 5-minute EMA 9 –, 21 –, 50 –');
    const short = { ...wireRow(b), curves: wireRow(b).curves.slice(0, 2), ema_reason: 'EMA 50 needs 50 five-minute bars (49 here)' };
    expect(buildFive('SPY', read(b.day, short), false, soon(b)).line).toBe('5-minute read unavailable: EMA 50 needs 50 five-minute bars (49 here)');
  });
});

describe('the states', () => {
  const B = T['12-22 10:35'];
  const at = (t: string, d = '2037-12-22') => ms(d, t);
  const say = (row: unknown, now: number, over: Record<string, unknown> = {}, day = '2037-12-22') => buildFive('SPY', read(day, row, over), false, now);

  it('loading, then unavailable when nothing is held and the ask failed', () => {
    expect(buildFive('SPY', null, false, at('10:00:00'))).toMatchObject({ state: 'loading', word: '–', tag: '', vwap: '', aria: '', line: null });
    const f = buildFive('SPY', null, true, at('10:00:00'));
    expect([text(f), f.line]).toEqual(['5m Unavailable', '5-minute read unavailable: the 5-minute bars could not be read']);
  });

  it('a failed ask changes nothing on a held read', () => {
    const r = read(B.day, wireRow(B));
    expect(buildFive('SPY', r, true, soon(B))).toEqual(buildFive('SPY', r, false, soon(B)));
  });

  it('stale at the bar\'s due time + 180 s: fresh exactly there, Stale 1 ms later', () => {
    const edge = at('10:35:00') + (300 + 30 + 180) * 1000;
    expect(edge).toBe(at('10:43:30'));
    expect(say(wireRow(B), edge).state).toBe('bullish');
    const f = say(wireRow(B), edge + 1);
    expect([text(f), f.line]).toEqual(['5m Stale at 10:35 above VWAP 505.32', 'Stale: no completed 5-minute bar since 10:35 ET. Last read: Bullish']);
    expect(f.beside).toBeNull();
  });

  it('the first bar: named until it is due, then the served reason, unless that was given before', () => {
    const early = { server_ms: at('09:31:00') };
    const f = say(bad('the first 5-minute bar is not complete yet'), at('09:35:29'), early);
    expect([text(f), f.line]).toEqual(['5m Unavailable first bar 9:35', '5-minute read unavailable: the first 5-minute bar is not complete yet']);
    expect(say(bad('no bars are read while the market is closed'), at('09:31:00'), { server_ms: at('09:00:00') }).line).toBe(f.line);
    const late = say(bad('the first 5-minute bar is not complete yet'), at('09:50:00'), early);
    expect([text(late), late.line]).toEqual(['5m Unavailable', '5-minute read unavailable: the 5-minute bars could not be read']);
    expect(say(bad('a bar has no volume'), at('09:50:00'), { server_ms: at('09:49:00') }).line).toBe('5-minute read unavailable: a bar has no volume');
  });

  it('no calendar: Unavailable, with the served reason', () => {
    const f = say(bad(null), at('10:00:00'), { session: null, reason: 'no session calendar for this date' });
    expect([text(f), f.line]).toEqual(['5m Unavailable', '5-minute read unavailable: no session calendar for this date']);
    expect(aboutFive(read('2037-12-22', bad(null), { session: null }))).toBeNull();
  });

  it('before the open: Closed, with the time it opens', () => {
    const f = say(bad('no bars are read while the market is closed'), at('08:00:00'));
    expect([text(f), f.line]).toEqual(['5m Closed opens 9:30', 'Closed. No 5-minute read held: no bars are read while the market is closed.']);
    expect(say(bad(null), at('09:30:00') - 1).state).toBe('closed');
    expect(say(bad(null), at('09:30:00')).state).toBe('unavailable');
  });

  it('NEGATIVE (C3): yesterday\'s read is Closed only until the next open, then Stale with its date and no VWAP', () => {
    const y = { ...T['12-22 16:00'], day: '2037-12-21' };
    const on = (now: number) => say(wireRow(y), now, {}, '2037-12-21');
    expect(text(on(at('17:00:00', '2037-12-21')))).toBe('5m Closed at 16:00 above VWAP 505.96');
    for (const now of [at('08:00:00'), at('09:30:00') - 1]) expect(text(on(now))).toBe('5m Closed 12-21 above VWAP 505.96');
    for (const now of [at('09:30:00'), at('10:00:00'), at('18:00:00'), at('10:00:00', '2037-12-24')]) {
      const f = on(now);
      expect([text(f), f.line, f.why, f.num]).toEqual(['5m Stale 12-21', 'Stale: the last 5-minute read is from 12-21.', null, null]);
    }
  });

  it('NEGATIVE (C3): the same across a holiday weekend, after an early close', () => {
    const on = (now: number) => text(of(T['12-24 13:00'], now));
    expect(on(at('12:59:59', '2037-12-24'))).toMatch(/^5m Bullish/);
    expect(on(at('13:00:00', '2037-12-24'))).toBe('5m Closed at 13:00 above VWAP 505.60');
    expect(on(at('12:00:00', '2037-12-25'))).toBe('5m Closed 12-24 above VWAP 505.60');
    expect(on(at('09:30:00', '2037-12-28') - 1)).toBe('5m Closed 12-24 above VWAP 505.60');
    expect(on(at('09:30:00', '2037-12-28'))).toBe('5m Stale 12-24');
  });

  it('NEGATIVE (C3): the next session unknown is not a proof of Closed', () => {
    const r = wire('2037-12-22', wireRow(T['12-22 16:00']));
    r.session.next_open_ms = null;
    expect(text(buildFive('SPY', parseIntraday(r), false, at('15:59:59')))).toMatch(/^5m Mixed at 16:00/);
    expect(text(buildFive('SPY', parseIntraday(r), false, at('17:00:00')))).toBe('5m Unavailable');
  });

  it('NEGATIVE: a last bar short of the close is Closed with no side; the ⓘ names that bar\'s time', () => {
    const f = say(wireRow(B), at('16:30:00'));
    expect([text(f), f.line]).toEqual(['5m Closed', 'Closed. Last 5-minute read: Bullish · bar closed 10:35 ET, 12-22']);
    expect(text(say(bad(null), at('16:30:00')))).toBe('5m Closed');
  });

  it('NEGATIVE (C4): over every minute of three days, a side never stands without its bar\'s time or date', () => {
    const rows = [wireRow(B), wireRow(T['12-22 16:00']), wireRow(mirror(B)), { ...wireRow(B), curves: [] }, bad(null)];
    const seen = new Set<string>();
    for (const row of rows) {
      for (let now = at('00:00:00'); now < at('23:59:00', '2037-12-24'); now += 60_000) {
        const f = say(row, now);
        seen.add(f.state);
        if (f.vwap) expect(f.tag).toMatch(/^(?:at )?(?:10:35|16:00)$|^12-22$/);
        if (f.vwap) expect(f.aria).toMatch(/ (?:at \d\d:\d\d ET|12-22), close /);
      }
    }
    expect([...seen].sort()).toEqual(['bearish', 'bullish', 'closed', 'mixed', 'stale', 'unavailable']);
  });
});

describe('the developing line', () => {
  const f = of(T['12-22 09:35'], soon(T['12-22 09:35']));
  it('sets the trade beside the bar\'s own VWAP, at the cent', () => {
    expect(developingLine(f, 505.4)).toBe('Developing: the last regular trade 505.40 is above the 09:35 VWAP 505.23. Not part of the read.');
    expect(developingLine(f, 505.233)).toContain('505.23 is at the 09:35 VWAP 505.23');
    expect(developingLine(f, 505)).toContain('is below the');
  });
  it('NEGATIVE: nothing without a trade, or once closed or stale', () => {
    for (const p of [null, undefined, NaN]) expect(developingLine(f, p)).toBeNull();
    const b = T['12-22 10:35'];
    for (const t of ['11:00:00', '17:00:00']) expect(developingLine(of(b, ms(b.day, t)), 505.4)).toBeNull();
  });
});

describe('the wire', () => {
  const good = () => wire('2037-12-22', wireRow(T['12-22 10:35']));
  it('NEGATIVE: what is not this payload is null', () => {
    for (const x of [null, undefined, 'x', 1, [], {}, { ...good(), frame: '15m' }, { ...good(), server_ms: '1' }, { ...good(), rows: null },
      ...['bar_sec', 'settle_sec', 'stale_print_sec', 'retry_sec'].map((k) => ({ ...good(), [k]: null })), { ...good(), retry_sec: 0 }]) expect(parseIntraday(x), JSON.stringify(x)?.slice(0, 60)).toBeNull();
  });

  it('NEGATIVE: a malformed row is that row\'s alone, never a number on screen', () => {
    const row = wireRow(T['12-22 10:35']);
    for (const x of [null, 5, {}, { ...row, vwap: null }, { ...row, vwap: 0 }, { ...row, bar_ms: 'x' }, { ...row, closes: [] }, { ...row, closes: [505, null] }]) {
      const r = parseIntraday({ ...good(), rows: { SPY: x, QQQ: row } })!;
      const now = ms('2037-12-22', '10:36:00');
      expect(text(buildFive('SPY', r, false, now))).toBe('5m Unavailable');
      expect(buildFive('SPY', r, false, now).line).toBe('5-minute read unavailable: the 5-minute bars could not be read');
      expect(buildFive('QQQ', r, false, now).state).toBe('bullish');
    }
    expect(buildFive('SPY', parseIntraday({ ...good(), rows: {} }), false, ms('2037-12-22', '10:36:00')).state).toBe('unavailable');
  });

  it('NEGATIVE: a session without its times is no session', () => {
    for (const s of [null, 'x', { date: '2037-12-22' }, { ...good().session, close_ms: null }]) expect(parseIntraday({ ...good(), session: s })!.session).toBeNull();
  });
});

describe('when to ask again', () => {
  const TTL = 300_000;
  const r = (next: number | null) => read('2037-12-22', bad(null), { next_ms: next });
  it('the served time when it lies ahead and under the TTL, else the TTL', () => {
    expect([delayMs(r(1_055_000), 1_000_000, 0, TTL), delayMs(r(1_299_999), 1_000_000, 0, TTL)]).toEqual([55_000, 299_999]);
    for (const n of [null, 1_000_000, 999_999, 5, 1_300_000, 9_000_000]) expect(delayMs(r(n), 1_000_000, 0, TTL), String(n)).toBe(TTL);
  });
  it('the first failure waits retry_sec, later ones or nothing held the TTL', () => {
    expect([1, 2, 3].map((n) => delayMs(r(1_010_000), 1_000_000, n, TTL))).toEqual([55_000, TTL, TTL]);
    expect([0, 1, 2].map((n) => delayMs(null, 1_000_000, n, TTL))).toEqual([TTL, TTL, TTL]);
  });
});

describe('words and sources', () => {
  it('the definition takes its two numbers from the answer', () => {
    const about = aboutFive(read('2037-12-22', bad(null)))!;
    expect(about).toContain('VWAP counts from the 9:30 open, without pre-market or after-hours volume.');
    expect(about).toContain('Updated about 30 seconds after each bar closes. Massive. A description, not a trade call.');
    expect(aboutFive(null)).toBeNull();
  });
  it('NEGATIVE: no trade word, no average of its own, no request, no clock of its own', () => {
    const code = src.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/^\s*\/\/.*$/gm, ' ');
    expect(code).not.toMatch(/\b(?:buy|sell|signal|support|bounce|SSE|WebSocket)\b/i);
    expect(code).not.toMatch(/emaStep|emaSeries|emaAlpha|\bfetch\(|Date\.now|2 \/ \(/);
  });
});
