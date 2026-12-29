/* The intraday line, pure (2026-12-29, spec rev 2 §4). The bars are the spec's synthetic 2037 table; the backend test builds the
 * same numbers from trades and from minutes. */
import { describe, expect, it } from 'vitest';
import type { RowState } from './indexHeader';
import {
  EMPTY_READS, aboutFive, applyFrame, buildReads, parseIntraday, verdictOf, type IntradayRead, type IntradaySnapshot, type Reads,
} from './indexIntraday';
import { readEmaFrame, type Side } from './indexEmaRead';
import src from './indexIntraday.ts?raw';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
type Trio = [number, number, number];
type Bar = { day: string; t: string; close: number; prev: number; vwap: number; e: Trio; before: Trio; bars: number };
const ms = (d: string, t: string) => Date.parse(`${d}T${t}-05:00`);
const at = (t: string, d = '2037-12-22') => ms(d, t);
const T: Record<string, Bar> = {
  '12-22 09:35': { day: '2037-12-22', t: '09:35', close: 505.15, prev: 505.05, vwap: 505.242354, e: [505.095983, 504.997201, 504.715176], before: [505.082478, 504.981921, 504.697428], bars: 259 },
  '12-22 10:35': { day: '2037-12-22', t: '10:35', close: 505.43, prev: 505.33, vwap: 505.326065, e: [505.357497, 505.24791, 504.959868], before: [505.339372, 505.229701, 504.940679], bars: 271 },
  '12-22 16:00': { day: '2037-12-22', t: '16:00', close: 506.67, prev: 506.57, vwap: 505.969215, e: [506.644156, 506.542201, 506.25746], before: [506.637694, 506.529421, 506.240621], bars: 336 },
  '12-24 13:00': { day: '2037-12-24', t: '13:00', close: 506.16, prev: 506.06, vwap: 505.605077, e: [505.95777, 505.831486, 505.540448], before: [505.907212, 505.798635, 505.515161], bars: 300 },
  '12-28 09:35': { day: '2037-12-28', t: '09:35', close: 505.15, prev: 505.05, vwap: 505.242354, e: [505.095982, 504.99436, 504.600253], before: [505.082478, 504.978796, 504.577814], bars: 175 },
  '12-28 10:35': { day: '2037-12-28', t: '10:35', close: 505.43, prev: 505.33, vwap: 505.326065, e: [505.357497, 505.247005, 504.88876], before: [505.339371, 505.228705, 504.866669], bars: 187 },
};
const mirror = (b: Bar): Bar => {
  const m = (x: number) => Number((1000 - x).toFixed(6));
  return { ...b, close: m(b.close), prev: m(b.prev), vwap: m(b.vwap), e: b.e.map(m) as Trio, before: b.before.map(m) as Trio };
};
const SESSIONS: Record<string, [string, string | null]> = {
  '2037-12-21': ['16:00:00', '2037-12-22'], '2037-12-22': ['16:00:00', '2037-12-23'], '2037-12-23': ['16:00:00', '2037-12-24'],
  '2037-12-24': ['13:00:00', '2037-12-28'], '2037-12-28': ['16:00:00', '2037-12-29'],
};
const c2 = (x: number) => Number(x.toFixed(2));
const wireBar = (b: Bar) => ({
  ok: true, reason: null, id: 'SPY|5m|0|0', bar_ms: ms(b.day, `${b.t}:00`), due_ms: null as number | null, vwap: b.vwap, closes: [b.prev, b.close], bars: b.bars, ema_reason: null as string | null,
  curves: ['ema9', 'ema21', 'ema50'].map((tone, i) => ({ tone, values: [c2(b.before[i]), c2(b.e[i])] as (number | null)[], last: b.e[i] as number | null })),
});
const bad = (reason: string | null) => ({ ok: false, reason, id: null, bar_ms: null, due_ms: null as number | null, vwap: null, closes: [], curves: [], bars: 0, ema_reason: null });
const vwap = (over: Any = {}) => ({
  state: 'live', value: 505.406065, as_of_ms: at('14:02:00'), minutes: 273, unconfirmed: 0, since_ms: null, next_read_ms: null, read_failed: false, silent_since_ms: null, ...over,
});
const CROSS = { dir: 'up', bar_ms: at('13:32:00'), close: 505.44, vwap: 505.401234 };
const one = (over: Any = {}) => ({ id: 'SPY|1m|0|0', bar_ms: at('14:02:00'), close: 505.43, vwap: 505.406065, cross: CROSS, ...over });
const sym = (over: Any = {}) => ({ seq: 1, vwap: vwap(), m1: one(), m5: wireBar({ ...T['12-22 10:35'], t: '14:00' }), check: { minutes: 0, max_vwap_diff: null, lost: 0 }, ...over });
const wire = (day: string, row: unknown, over: Any = {}): Any => ({
  server_ms: ms(day, '12:00:00'), boot: 1, frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, reason: null,
  session: {
    date: day, open_ms: ms(day, '09:30:00'), close_ms: ms(day, SESSIONS[day][0]),
    next_open_ms: SESSIONS[day][1] && ms(SESSIONS[day][1] as string, '09:30:00'),
  },
  rows: { SPY: row, QQQ: row }, ...over,
});
const read = (day: string, row: unknown, over: Any = {}): IntradayRead => parseIntraday(wire(day, row, over))!;
const snap = (r: IntradayRead | null, over: Partial<IntradaySnapshot> = {}): IntradaySnapshot => ({ read: r, failed: false, offsetMs: 0, checking: false, ...over });
/** The 5-minute part alone: no trade in the VWAP, so the bar's own rules show. */
const of = (b: Bar, now: number, checking = false) => buildReads('SPY', snap(read(b.day, sym({ m5: wireBar(b), m1: null, vwap: vwap({ state: 'waiting', value: null, as_of_ms: null }) })), { checking }), 'live', '505.60', now).five;
/** Line 3 as the desktop header prints it. */
const five = (f: Reads['five']) => ['5m', f.word, f.tag].filter(Boolean).join(' ');
const text = (r: Reads) => [five(r.five), ...(r.vwap.kind ? [`${r.vwap.kind === 'live' ? 'now ' : ''}${r.vwap.text}`] : []), ...(r.one.dir ? [r.one.text] : [])].join(' | ');
const soon = (b: Bar) => ms(b.day, `${b.t}:00`) + 31_000;
/** Everything, at 14:02:30 unless told, with a live 505.60 on line 1. */
const NOW = at('14:02:30');
const say = (row: Any, now = NOW, { state = 'live' as RowState, price = '505.60' as string | null, over = {} as Any, day = '2037-12-22', ...s }: Any = {}) =>
  buildReads('SPY', snap(read(day, sym(row), { server_ms: now, ...over }), s), state, price, now);

describe('the 5-minute table', () => {
  it.each([
    ['12-22 09:35', '5m Mixed 09:35', 'Up: order 9 > 21 > 50, EMA 9, 21 and 50 rising. Down: close below VWAP.'],
    ['12-22 10:35', '5m Bullish 10:35', 'Up: close above VWAP, order 9 > 21 > 50, EMA 9, 21 and 50 rising.'],
    ['12-28 09:35', '5m Mixed 09:35', 'Up: order 9 > 21 > 50, EMA 9, 21 and 50 rising. Down: close below VWAP.'],
    ['12-28 10:35', '5m Bullish 10:35', 'Up: close above VWAP, order 9 > 21 > 50, EMA 9, 21 and 50 rising.'],
  ])('%s', (k, line3, why) => {
    const f = of(T[k], soon(T[k]));
    expect([five(f), f.why]).toEqual([line3, why]);
  });

  it('the two closing bars are shown Closed, their verdict only in the ⓘ; 16:00 is Mixed: EMA 9 flat at the cent', () => {
    const a = of(T['12-22 16:00'], soon(T['12-22 16:00']));
    expect([five(a), a.line]).toEqual(['5m Closed 16:00', 'Closed. Last 5-minute read: Mixed · bar closed 16:00 ET, 12-22']);
    expect(a.why).toBe('Up: close above VWAP, order 9 > 21 > 50, EMA 21 and 50 rising. Neither: EMA 9 flat.');
    const b = of(T['12-24 13:00'], soon(T['12-24 13:00']));
    expect([five(b), b.line]).toEqual(['5m Closed 13:00', 'Closed. Last 5-minute read: Bullish · bar closed 13:00 ET, 12-24']);
  });

  it('the mirror is Bearish, and says each leg', () => {
    const f = of(mirror(T['12-22 10:35']), soon(T['12-22 10:35']));
    expect([f.state, five(f)]).toEqual(['bearish', '5m Bearish 10:35']);
    expect(f.why).toBe('Down: close below VWAP, order 50 > 21 > 9, EMA 9, 21 and 50 falling.');
    expect(f.num).toBe('At 10:35: close 494.57 · VWAP 494.67 · 5-minute EMA 9 494.64, 21 494.75, 50 495.04');
  });

  it('NEGATIVE: a close at the printed VWAP is at it, not above: Mixed', () => {
    const f = of({ ...T['12-22 10:35'], close: 505.32, vwap: 505.319216 }, soon(T['12-22 10:35']));
    expect([f.state, f.why]).toEqual(['mixed', 'Up: order 9 > 21 > 50, EMA 9, 21 and 50 rising. Neither: close at VWAP.']);
  });

  it('the ⓘ lines and the sentence of an open bar', () => {
    const f = of(T['12-22 09:35'], soon(T['12-22 09:35']));
    expect(f.line).toBe('5-minute read: Mixed · bar closed 09:35 ET, 12-22');
    expect(f.num).toBe('At 09:35: close 505.15 · VWAP 505.24 · 5-minute EMA 9 505.10, 21 505.00, 50 504.72');
    expect(f.aria).toBe('5-minute read mixed at 09:35 ET.');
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
});

describe('the 5-minute part, state by state (§4.2)', () => {
  const B = T['12-22 10:35'];
  const only = (m5: Any, now: number, over: Any = {}, s: Any = {}, day = '2037-12-22', v: Any = { state: 'waiting', value: null, as_of_ms: null }) =>
    say({ m5, m1: null, vwap: vwap(v) }, now, { over, day, ...s }).five;

  it('loading, then unavailable when nothing is held and the ask failed', () => {
    const a = buildReads('SPY', snap(null, { checking: true }), 'live', '505.60', NOW);
    expect([text(a), a.five.aria, a.five.line]).toEqual(['5m –', '', null]);
    const b = buildReads('SPY', snap(null, { failed: true }), 'live', '505.60', NOW);
    expect(b).toBe(EMPTY_READS);
    expect([text(b), b.five.line]).toEqual(['5m Unavailable', '5-minute read unavailable: the 5-minute bars could not be read']);
  });

  it('a symbol whose row has not come: – while an ask runs, else unavailable; the other one stands', () => {
    const r = read('2037-12-22', sym(), { server_ms: NOW });
    delete r.rows.QQQ;
    expect(text(buildReads('QQQ', snap(r, { checking: true }), 'live', '400.00', NOW))).toBe('5m –');
    expect(text(buildReads('QQQ', snap(r), 'live', '400.00', NOW))).toBe('5m Unavailable');
    expect(text(buildReads('SPY', snap(r), 'live', '505.60', NOW))).toBe('5m Bullish 14:00 | now above VWAP 505.41 | 1m ↑ 13:32');
  });

  it('a failed ask changes nothing on a held read', () => {
    expect(say({}, NOW, { failed: true })).toEqual(say({}));
  });

  it('a newer bar due and not confirmed: repairing, with the next read and the last confirmed word', () => {
    const v = { state: 'approx', unconfirmed: 3, since_ms: at('13:58:00'), next_read_ms: at('14:10:30') };
    const r = say({ m5: { ...wireBar({ ...B, t: '14:00' }), due_ms: at('14:05:00') }, vwap: vwap(v) }, at('14:05:40'));
    expect(text(r)).toBe('5m Unavailable repairing | ≈ VWAP 505.41');
    expect(r.five.line).toBe('5-minute read unavailable: bars being repaired. The 14:05 bar is not confirmed. Next read 14:10 ET. Last confirmed: Bullish at 14:00 ET.');
    expect(r.five.aria).toBe('5-minute read unavailable, being repaired.');
    expect(r.five.num).toMatch(/^At 14:00: /);
    const none = say({ m5: { ...bad('x'), due_ms: at('14:05:00') }, vwap: vwap(v) }, at('14:05:40'));
    expect(none.five.line).toBe('5-minute read unavailable: bars being repaired. The 14:05 bar is not confirmed. Next read 14:10 ET.');
  });

  it('NEGATIVE: no tag after "Unavailable" beside a live or held VWAP: it would not fit; the ⓘ and the label keep it', () => {
    const m5 = { ...wireBar({ ...B, t: '14:00' }), due_ms: at('14:05:00') };
    for (const [now, line3] of [[at('14:05:40'), '5m Unavailable | VWAP 505.41 at 14:02'], [at('14:05:40'), '5m Unavailable | now above VWAP 505.41 | 1m ↑ 13:32']] as [number, string][]) {
      const live = line3.includes('now');
      const r = say({ m5, vwap: vwap({ next_read_ms: at('14:10:30'), as_of_ms: live ? now : at('14:02:00') }) }, now);
      expect(text(r)).toBe(line3);
      expect([r.five.line, r.five.aria]).toEqual([expect.stringContaining('bars being repaired. The 14:05 bar is not confirmed.'), '5-minute read unavailable, being repaired.']);
    }
    const first = say({ m5: bad(null), m1: one({ cross: { ...CROSS, bar_ms: at('09:32:00') } }), vwap: vwap({ as_of_ms: at('09:33:00') }) }, at('09:33:01'));
    expect(text(first)).toBe('5m Unavailable | now above VWAP 505.41 | 1m ↑ 09:32');
  });

  it('NEGATIVE: "repair" is not said when no read is left', () => {
    const r = say({ m5: { ...wireBar({ ...B, t: '14:00' }), due_ms: at('14:05:00') }, vwap: vwap({ state: 'approx', unconfirmed: 3, since_ms: at('13:58:00') }) }, at('14:05:40'));
    expect(text(r)).toBe('5m Unavailable | ≈ VWAP 505.41');
    expect(r.five.line).toBe('5-minute read unavailable: not confirmed, no more reads today. The 14:05 bar is not confirmed. Last confirmed: Bullish at 14:00 ET.');
    expect(JSON.stringify(r)).not.toMatch(/repair/i);
  });

  it('NEGATIVE: a due bar told 180 s ago is no longer "repairing": Stale once the bar is late', () => {
    const m5 = { ...wireBar({ ...B, t: '14:00' }), due_ms: at('14:05:00') };
    const told = { server_ms: at('14:05:30') };
    expect(five(only(m5, at('14:08:29'), told, {}, undefined, { state: 'approx', next_read_ms: at('14:10:30') }))).toBe('5m Unavailable repairing');
    expect(five(only(m5, at('14:08:31'), told))).toBe('5m Stale 14:00');
  });

  it('stale at the bar\'s due time + 180 s: fresh exactly there, Stale 1 ms later, – while an ask runs', () => {
    const edge = at('10:43:30');
    expect(of(B, edge).state).toBe('bullish');
    const f = of(B, edge + 1);
    expect([five(f), f.line, f.aria]).toEqual(['5m Stale 10:35', 'Stale: no completed 5-minute bar since 10:35 ET. Last read: Bullish', '5-minute read stale at 10:35 ET.']);
    const w = of(B, edge + 1, true);
    expect([five(w), w.line, w.aria]).toEqual(['5m –', null, '']);
  });

  it('the first bar: named until it is due, then the served reason, unless that was given before', () => {
    const early = { server_ms: at('09:31:00') };
    const f = only(bad('the first 5-minute bar is not complete yet'), at('09:35:29'), early);
    expect([five(f), f.line, f.aria]).toEqual([
      '5m Unavailable', '5-minute read unavailable: the first 5-minute bar is not complete yet (first bar 9:35 ET)', '5-minute read unavailable, first bar 9:35 ET.',
    ]);
    const late = only(bad('the first 5-minute bar is not complete yet'), at('09:50:00'), early);
    expect([five(late), late.line]).toEqual(['5m Unavailable', '5-minute read unavailable: the 5-minute bars could not be read']);
    expect(only(bad('a served reason'), at('09:50:00'), { server_ms: at('09:49:00') }).line).toBe('5-minute read unavailable: a served reason');
  });

  it('a row without its averages: Unavailable, the reason, and the numbers it has', () => {
    const f = only({ ...wireBar(B), curves: [], ema_reason: 'the session before is not on file' }, soon(B));
    expect([five(f), f.line, f.why]).toEqual(['5m Unavailable', '5-minute read unavailable: the session before is not on file', null]);
    expect(f.num).toBe('At 10:35: close 505.43 · VWAP 505.33 · 5-minute EMA 9 –, 21 –, 50 –');
  });

  it('no calendar: Unavailable, with the served reason, and no VWAP', () => {
    const r = say({}, NOW, { over: { session: null, reason: 'no session calendar for this date' } });
    expect([text(r), r.five.line, r.vwap.line]).toEqual(['5m Unavailable', '5-minute read unavailable: no session calendar for this date', null]);
    expect(aboutFive(read('2037-12-22', sym(), { session: null }))).toBeNull();
  });

  it('before the open: Closed, with the time it opens', () => {
    expect(five(only(bad(null), at('08:00:00')))).toBe('5m Closed opens 9:30');
    expect(only(bad(null), at('09:30:00') - 1).state).toBe('closed');
    expect(only(bad(null), at('09:30:00')).state).toBe('unavailable');
  });

  it('NEGATIVE (C3): yesterday\'s read is Closed only until the next open, – for 180 s, then Stale with its date', () => {
    const y = wireBar({ ...T['12-22 16:00'], day: '2037-12-21' });
    const on = (now: number, checking = false) => say({ m5: y, m1: null, vwap: vwap({ state: 'final', as_of_ms: at('15:59:59', '2037-12-21') }) }, now, { day: '2037-12-21', checking });
    expect(text(on(at('17:00:00', '2037-12-21')))).toBe('5m Closed 16:00 | above VWAP 505.97');
    for (const now of [at('08:00:00'), at('09:30:00') - 1]) expect(text(on(now))).toBe('5m Closed 12-21 | above VWAP 505.97');
    for (const now of [at('09:30:00'), at('09:33:00') - 1]) expect(text(on(now))).toBe('5m –');
    for (const now of [at('09:33:00'), at('18:00:00'), at('10:00:00', '2037-12-24')]) {
      const r = on(now);
      expect([text(r), r.five.line, r.five.why, r.five.num]).toEqual(['5m Stale 12-21', 'Stale: the last 5-minute read is from 12-21.', null, null]);
      expect(text(on(now, true))).toBe('5m –');
    }
  });

  it('NEGATIVE (C3): the same across a holiday weekend, after an early close', () => {
    const on = (now: number) => five(of(T['12-24 13:00'], now));
    expect(on(at('12:59:59', '2037-12-24'))).toMatch(/^5m Bullish/);
    expect(on(at('13:00:00', '2037-12-24'))).toBe('5m Closed 13:00');
    expect(on(at('12:00:00', '2037-12-25'))).toBe('5m Closed 12-24');
    expect(on(at('09:30:00', '2037-12-28') - 1)).toBe('5m Closed 12-24');
    expect(on(at('09:33:00', '2037-12-28'))).toBe('5m Stale 12-24');
  });

  it('NEGATIVE (C3): the next session unknown is not a proof of Closed', () => {
    const session = { ...wire('2037-12-22', null).session, next_open_ms: null };
    expect(text(say({ m5: wireBar(T['12-22 16:00']), vwap: vwap({ state: 'final' }) }, at('17:00:00'), { over: { session } }))).toBe('5m Unavailable');
  });

  it('NEGATIVE: a last bar short of the close is Closed with no time; the ⓘ names that bar\'s', () => {
    const f = only(wireBar(B), at('16:30:00'));
    expect([five(f), f.line]).toEqual(['5m Closed', 'Closed. Last 5-minute read: Bullish · bar closed 10:35 ET, 12-22']);
    expect(five(only(bad(null), at('16:30:00')))).toBe('5m Closed');
  });
});

describe('the VWAP part (§4.2)', () => {
  const kind = (r: Reads) => [r.vwap.kind, r.vwap.text];

  it('live: the printed price against the printed VWAP, and "now"', () => {
    const r = say({});
    expect(text(r)).toBe('5m Bullish 14:00 | now above VWAP 505.41 | 1m ↑ 13:32');
    expect(r.vwap.line).toBe('VWAP now 505.41 at 14:02 ET, still developing. The price 505.60 is above it.');
    expect(r.vwap.aria).toBe('Price now above VWAP 505.41.');
    expect(kind(say({}, NOW, { price: '505.40' }))).toEqual(['live', 'below VWAP 505.41']);
    expect(kind(say({ vwap: vwap({ value: 505.319216 }) }, NOW, { price: '505.32' }))).toEqual(['live', 'at VWAP 505.32']);
  });

  it('NEGATIVE (C4): "now" needs a trade in this or the last clock minute, a live line 1 and a price', () => {
    const held = ['held', 'VWAP 505.41 at 14:02'];
    expect(kind(say({}, at('14:03:59')))).toEqual(['live', 'above VWAP 505.41']);
    const old = say({}, at('14:04:00'));
    expect([kind(old), old.vwap.line, old.vwap.aria]).toEqual([held, 'VWAP 505.41 at 14:02 ET. No newer trade.', 'VWAP 505.41 at 14:02 ET.']);
    for (const state of ['reconnecting', 'offline', 'stale', 'no_quote', 'pre', 'after', 'closed', 'overnight'] as RowState[]) expect(kind(say({}, NOW, { state })), state).toEqual(held);
    for (const price of [null, '–']) expect(kind(say({}, NOW, { price }))).toEqual(held);
    expect(kind(say({ vwap: vwap({ as_of_ms: null }) }))).toEqual([null, '']);
  });

  it('NEGATIVE: past the close a live frame is held, never "now"', () => {
    const r = say({ vwap: vwap({ as_of_ms: at('15:59:59') }) }, at('16:00:10'));
    expect(text(r)).toBe('5m Closed | VWAP 505.41 at 15:59');
  });

  it('the clock: a trade seen later than it moves it on, so a slow clock makes nothing new', () => {
    const r = read('2037-12-22', sym(), { server_ms: NOW });
    r.rows.QQQ.vwap.as_of_ms = at('14:20:00');
    expect(buildReads('SPY', snap(r), 'live', '505.60', at('14:02:01')).vwap.kind).toBe('held');
    expect(buildReads('QQQ', snap(r), 'live', '505.60', at('14:02:01')).vwap.kind).toBe('live');
  });

  it('approx: no side, no "now"; the ⓘ says what is missing, since when, and what comes next', () => {
    const v = { state: 'approx', unconfirmed: 3, since_ms: at('13:58:00'), next_read_ms: at('14:05:30') };
    const base = '≈ VWAP 505.41, with trades to 14:02 ET. 3 of 273 minutes unconfirmed since 13:58: the trade stream was interrupted.';
    const r = say({ vwap: vwap(v) });
    expect(text(r)).toBe('5m Bullish 14:00 | ≈ VWAP 505.41');
    expect([r.vwap.line, r.vwap.aria]).toEqual([`${base} Next read 14:05 ET.`, 'VWAP about 505.41, 3 minutes unconfirmed.']);
    expect(say({ vwap: vwap({ ...v, unconfirmed: 1 }) }).vwap.aria).toBe('VWAP about 505.41, 1 minute unconfirmed.');
    expect(say({ vwap: vwap({ ...v, next_read_ms: null }) }).vwap.line).toBe(`${base} No more reads today.`);
    expect(say({ vwap: vwap({ ...v, read_failed: true, silent_since_ms: at('13:58:00') }) }).vwap.line)
      .toBe(`${base} Next read 14:05 ET. The last read failed. No SPY trade since the stream restarted at 13:58 ET.`);
    // An old frame's plan is not repeated as news.
    expect(say({ vwap: vwap(v) }, at('14:30:00'), { over: { server_ms: NOW } }).vwap.line).toBe(base);
    expect(text(say({ vwap: vwap(v), m5: wireBar(T['12-22 10:35']) }, at('16:03:00')))).toBe('5m Closed | ≈ VWAP 505.41');
  });

  it('filling: said while a read is to come; NEGATIVE: not when none is', () => {
    const v = { state: 'filling', value: null, next_read_ms: at('14:05:30') };
    const r = say({ vwap: vwap(v), m1: null });
    expect([kind(r), r.vwap.line]).toEqual([['filling', 'VWAP filling in'], 'VWAP is not shown: the earlier minutes of this session are still being read.']);
    const none = say({ vwap: vwap({ ...v, next_read_ms: null }), m1: null });
    expect([kind(none), none.vwap.line]).toEqual([[null, ''], 'VWAP is not shown: the earlier minutes of this session are not confirmed, no more reads today.']);
    expect(kind(say({ vwap: vwap(v) }, at('16:30:00')))).toEqual([null, '']);
  });

  it('final: the closing bar against its VWAP; NEGATIVE: nothing without that bar', () => {
    const r = say({ vwap: vwap({ state: 'final', value: 505.969215 }), m5: wireBar(T['12-22 16:00']) }, at('16:01:00'), { state: 'after' });
    expect([text(r), r.vwap.aria]).toEqual(['5m Closed 16:00 | above VWAP 505.97', 'Close above VWAP 505.97.']);
    expect(text(say({ vwap: vwap({ state: 'final' }) }, at('16:01:00')))).toBe('5m Closed');
  });

  it('NEGATIVE: waiting, off and no value draw nothing; from another day only the closing value stands', () => {
    const w = say({ vwap: vwap({ state: 'waiting', value: null, as_of_ms: null }), m5: bad(null), m1: null }, at('08:00:00'));
    expect([text(w), w.vwap.line, w.vwap.check]).toEqual(['5m Closed opens 9:30', 'VWAP starts at the 9:30 ET open.', null]);
    for (const v of [{ state: 'off', value: null }, { value: null }, { state: 'approx', value: null }]) expect(kind(say({ vwap: vwap(v) }))).toEqual([null, '']);
    for (const state of ['live', 'approx', 'filling']) expect(kind(say({ vwap: vwap({ state }) }, at('08:00:00', '2037-12-23')))).toEqual([null, '']);
  });

  it('the check line: what was compared, or that nothing was', () => {
    expect(say({ check: { minutes: 273, max_vwap_diff: 0.0004, lost: 0 } }).vwap.check).toBe("Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00.");
    for (const check of [{ minutes: 0, max_vwap_diff: null }, { minutes: 5, max_vwap_diff: null }, null]) expect(say({ check }).vwap.check).toBe("Not yet checked against the provider's minute bars.");
  });
});

describe('the 1-minute part (§4.2, §4.3)', () => {
  const down = one({ cross: { dir: 'down', bar_ms: at('13:40:00'), close: 505.38, vwap: 505.401234 } });
  it('reclaimed and lost: the arrow and the time on the line, the words in the ⓘ and the label', () => {
    const a = say({}).one;
    expect(a).toEqual({
      dir: 'up', text: '1m ↑ 13:32', aria: '1-minute close reclaimed VWAP at 13:32 ET.',
      line: '1-minute ↑: reclaimed VWAP, the 13:32 ET close 505.44 is back above 505.40. One completed minute, not part of the 5-minute read.',
    });
    const b = say({ m1: down }).one;
    expect([b.dir, b.text, b.aria]).toEqual(['down', '1m ↓ 13:40', '1-minute close lost VWAP at 13:40 ET.']);
    expect(b.line).toBe('1-minute ↓: lost VWAP, the 13:40 ET close 505.38 is below 505.40. One completed minute, not part of the 5-minute read.');
  });

  it('no cross yet: only the ⓘ says so', () => {
    const r = say({ m1: one({ cross: null }) });
    expect([r.one.dir, r.one.text, r.one.aria, r.one.line]).toEqual([null, '', '', '1-minute: no close across VWAP yet today.']);
  });

  it('NEGATIVE: off the line unless the VWAP is live; the ⓘ then says through when it is confirmed', () => {
    const gap = say({ vwap: vwap({ state: 'approx', unconfirmed: 3, since_ms: at('13:58:00') }), m1: one({ bar_ms: at('13:58:00') }) }).one;
    expect([gap.dir, gap.text, gap.aria]).toEqual([null, '', '']);
    expect(gap.line).toMatch(/ Confirmed through 13:58 ET only\.$/);
    expect(say({ m1: one({ cross: null }) }, at('14:20:00')).one.line).toBe('1-minute: no close across VWAP yet today. Confirmed through 14:02 ET only.');
    expect(say({ vwap: vwap({ state: 'filling', value: null, next_read_ms: at('14:05:30') }) }).one.line).toBeNull();
    expect(say({ m1: null }).one.line).toBeNull();
  });

  it('NEGATIVE: an unreadable cross is not "no cross"', () => {
    for (const cross of ['x', {}, { ...CROSS, dir: 'x' }, { ...CROSS, close: null }]) expect(say({ m1: one({ cross }) }).one.line, JSON.stringify(cross)).toBeNull();
  });

  it('it never moves the 5-minute word, and neither does the live price', () => {
    const f = say({}).five;
    expect(say({ m1: down }).five).toEqual(f);
    for (const price of ['1.00', '505.41', '9999.00', null]) expect(say({}, NOW, { price }).five).toEqual(f);
  });
});

describe('over every minute of three days, with drops', () => {
  /* A server that says what §3.3-3.4 says: minutes are confirmed, except from a drop until its repair; a bar is out when every
   * minute before it is confirmed. The page hears it once a minute, except while its own stream is cut. */
  const DAYS = ['2037-12-22', '2037-12-23', '2037-12-24'];
  const DROPS: [string, string, string][] = [['2037-12-22', '11:20', '11:26'], ['2037-12-22', '15:59', '16:05'], ['2037-12-23', '09:31', '10:06'], ['2037-12-24', '12:50', '14:30']];
  const CUTS: [string, string, string][] = [['2037-12-22', '13:00', '13:20'], ['2037-12-23', '14:00', '23:59'], ['2037-12-24', '00:00', '10:15']];
  const within = (list: [string, string, string][], now: number) => list.find(([d, a, b]) => now >= at(`${a}:00`, d) && now < at(`${b}:00`, d));
  const M = 60_000;
  const serve = (now: number, seq: number) => {
    const day = [...DAYS].reverse().find((d) => now >= at('00:00:00', d)) as string;
    const { open_ms: open, close_ms: close } = wire(day, null).session;
    const drop = within(DROPS, now);
    const since = drop ? at(`${drop[1]}:00`, drop[0]) : null;
    const end = Math.min(now, close);
    const sound = Math.min(since ?? end, end);
    const barAt = open + Math.floor((sound - open) / (5 * M)) * 5 * M;
    const newest = open + Math.floor((end - open) / (5 * M)) * 5 * M;
    const state = now < open ? 'waiting' : since !== null ? 'approx' : now >= close ? 'final' : 'live';
    const n = Math.floor((sound - open) / M);
    const b = { ...T['12-22 10:35'], day };
    const m5 = now >= open && barAt > open ? { ...wireBar(b), bar_ms: barAt } : bad(null);
    return parseIntraday(wire(day, sym({
      seq, vwap: vwap({ state, value: now < open ? null : 505.41, as_of_ms: now < open ? null : end - 500, unconfirmed: since === null ? 0 : 2, since_ms: since, next_read_ms: since === null ? null : now + M }),
      m1: now >= open && n > 0 ? one({ bar_ms: open + n * M, cross: n > 3 ? { ...CROSS, dir: n % 2 ? 'up' : 'down', bar_ms: open + n * M } : null }) : null,
      m5: { ...m5, due_ms: newest > Math.max(barAt, open) && now - newest >= 30_000 ? newest : null },
    }), { server_ms: now }))!;
  };

  it('NEGATIVE: a side or "now" only when live, a word never over a due bar, no 1-minute part unless live, nothing undated', () => {
    const seen = new Set<string>();
    let held: IntradayRead | null = null;
    let seq = 0;
    for (let now = at('00:00:20'); now < at('23:59:00', '2037-12-24'); now += M) {
      if (!within(CUTS, now)) held = applyFrame(held, serve(now, seq += 1));
      const row = held!.rows.SPY;
      for (const checking of [false, true]) {
        const r = buildReads('SPY', snap(held, { checking }), 'live', '505.60', now);
        const said = `${new Date(now).toISOString()} ${text(r)}`;
        seen.add(`five ${r.five.state}`).add(`vwap ${r.vwap.kind}`).add(`one ${r.one.dir}`);
        if (r.five.tag === 'repairing') seen.add('repairing');
        if (/above|below|\bat VWAP/.test(r.vwap.text)) expect(['live', 'final'], said).toContain(r.vwap.kind);
        if (r.vwap.kind === 'live') {
          expect(row.vwap.state, said).toBe('live');
          expect(Math.floor(now / M) - Math.floor(row.vwap.as_of_ms! / M), said).toBeLessThanOrEqual(1);
        } else expect([r.one.dir, /\bnow\b/i.test(r.vwap.line ?? '')], said).toEqual([null, false]);
        if (r.vwap.kind === 'final') expect(r.five.tag, said).toMatch(/^(16:00|13:00|12-2\d)$/);
        if (['bullish', 'bearish', 'mixed'].includes(r.five.state)) expect([row.m5.due_ms, r.five.tag], said).toEqual([null, expect.stringMatching(/^\d\d:\d\d$/)]);
        if (r.five.tag === 'repairing') expect(r.vwap.kind, said).toBe('approx');
        if (checking) expect(r.five.state, said).not.toBe('stale');
      }
    }
    expect([...seen].sort()).toEqual([
      'five bullish', 'five closed', 'five loading', 'five stale', 'five unavailable', 'one down', 'one null', 'one up', 'repairing',
      'vwap approx', 'vwap final', 'vwap held', 'vwap live', 'vwap null',
    ]);
  });
});

describe('applyFrame', () => {
  const f = (seq: number, { day = '2037-12-22', boot = 1, server = at('14:00:00', day), only = null as string | null, ...over }: Any = {}) => {
    const w = wire(day, sym({ seq }), { boot, server_ms: server, ...over });
    if (only) w.rows = { [only]: w.rows[only] };
    return parseIntraday(w)!;
  };
  const seqs = (r: IntradayRead) => [r.rows.SPY?.seq, r.rows.QQQ?.seq];

  it('nothing held: the frame; the same frame again, or an older one: the SAME object', () => {
    const a = applyFrame(null, f(5));
    expect(seqs(a)).toEqual([5, 5]);
    for (const x of [f(5), f(4), f(5, { server: at('15:00:00') }), f(1, { only: 'SPY' })]) expect(applyFrame(a, x)).toBe(a);
  });

  it('one symbol moves alone, the other keeps its object', () => {
    const a = f(5);
    const b = applyFrame(a, f(6, { only: 'SPY' }));
    expect(seqs(b)).toEqual([6, 5]);
    expect(b.rows.QQQ).toBe(a.rows.QQQ);
  });

  it('another process: only a later server time; its low numbers then count for each symbol by themselves', () => {
    const a = f(500);
    expect(applyFrame(a, f(900, { boot: 2, server: at('13:59:59') }))).toBe(a);
    const b = applyFrame(a, f(1, { boot: 2, server: at('14:00:01'), only: 'SPY' }));
    expect(seqs(b)).toEqual([1, 500]);
    const c = applyFrame(b, f(1, { boot: 2, server: at('14:00:02'), only: 'QQQ' }));
    expect(seqs(c)).toEqual([1, 1]);
    expect(applyFrame(c, f(501, { server: at('14:00:00'), only: 'QQQ' }))).toBe(c);
  });

  it('NEGATIVE (C10): yesterday\'s queued frame after today\'s is ignored, on the same and on another process', () => {
    const today = f(5, { day: '2037-12-23' });
    for (const boot of [1, 2]) expect(applyFrame(today, f(9999, { boot, server: at('23:00:00', '2037-12-23') }))).toBe(today);
  });

  it('a newer session starts with only the row it brought', () => {
    const b = applyFrame(f(500), f(1, { day: '2037-12-23', only: 'SPY' }));
    expect([b.session!.date, Object.keys(b.rows)]).toEqual(['2037-12-23', ['SPY']]);
  });

  it('NEGATIVE: a frame with an unreadable session never wipes a held one; a served reason does', () => {
    const a = f(5);
    expect(applyFrame(a, f(6, { session: 'x', server: at('14:00:01') }))).toBe(a);
    const none = applyFrame(a, f(6, { session: null, reason: 'no session calendar for this date', server: at('14:00:01') }));
    expect(none.session).toBeNull();
    expect(applyFrame(none, f(7, { server: at('14:00:02') })).session!.date).toBe('2037-12-22');
    expect(applyFrame(none, f(7))).toBe(none);
  });
});

describe('the wire', () => {
  const good = () => wire('2037-12-22', sym(), { server_ms: NOW });
  it('NEGATIVE: what is not this payload is null', () => {
    for (const x of [null, undefined, 'x', 1, [], {}, { ...good(), frame: '15m' }, { ...good(), server_ms: '1' }, { ...good(), boot: null }, { ...good(), rows: null },
      ...['bar_sec', 'settle_sec', 'stale_print_sec'].map((k) => ({ ...good(), [k]: null })), { ...good(), bar_sec: 0 }]) expect(parseIntraday(x), JSON.stringify(x)?.slice(0, 60)).toBeNull();
  });

  it('NEGATIVE: a malformed row is that row\'s alone, never a number on screen', () => {
    const row = sym();
    for (const x of [null, 5, {}, { ...row, seq: null }, { ...row, vwap: null }, { ...row, m5: 'x' }, { ...row, vwap: vwap({ state: 'x' }) }]) {
      const r = parseIntraday({ ...good(), rows: { SPY: x, QQQ: row } })!;
      expect(text(buildReads('SPY', snap(r), 'live', '505.60', NOW)), JSON.stringify(x)?.slice(0, 60)).toBe('5m Unavailable');
      expect(buildReads('QQQ', snap(r), 'live', '505.60', NOW).five.state).toBe('bullish');
    }
    const m5 = row.m5;
    for (const x of [{ ...m5, vwap: null }, { ...m5, vwap: 0 }, { ...m5, bar_ms: 'x' }, { ...m5, closes: [] }, { ...m5, closes: [505, null] }]) {
      const r = say({ m5: x });
      expect([five(r.five), r.five.line, r.vwap.kind]).toEqual(['5m Unavailable', '5-minute read unavailable: the 5-minute bars could not be read', 'live']);
    }
  });

  it('NEGATIVE: a session without its times is no session', () => {
    for (const s of [null, 'x', { date: '2037-12-22' }, { ...good().session, close_ms: null }]) expect(parseIntraday({ ...good(), session: s })!.session).toBeNull();
  });
});

describe('words and sources', () => {
  it('the definition: the rule, the VWAP, and why the charts can differ', () => {
    const about = aboutFive(read('2037-12-22', sym()))!;
    expect(about).toContain('Anything else is Mixed.');
    expect(about).toContain('VWAP: volume times average trade price since the 9:30 open, over volume. Negotiated blocks count, so it can move when the price does not. '
      + 'The charts and the Watch use (high + low + close) / 3, so theirs can differ. A late trade can still correct a bar. A description, not a trade call.');
    expect(aboutFive(null)).toBeNull();
  });
  it('NEGATIVE: no trade word, no average of its own, no request, no clock of its own', () => {
    const code = src.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/^\s*\/\/.*$/gm, ' ');
    expect(code).not.toMatch(/\b(?:buy|sell|signal|entry|support|bounce|SSE|WebSocket)\b/i);
    expect(code).not.toMatch(/emaStep|emaSeries|emaAlpha|\bfetch\(|Date\.now|2 \/ \(/);
  });
});
