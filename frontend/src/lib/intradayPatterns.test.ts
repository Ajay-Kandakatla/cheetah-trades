/* lib/intradayPatterns — what a card may claim. NEGATIVES throughout: an unknown is never green, never 0, never "fresh". */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fx from '../components/__fixtures__/intraday_patterns_2026_12_31.json';
import {
  IP_LAYOUT_KEY, IP_STALE_MIN, ipAge, ipBarVolRatio, ipCoverage, ipEtMs, ipFreshness, ipLines, ipPages, ipPct, ipPx, ipRatio, ipRow, ipRunState,
  ipShort, ipTone, readIpLayout, saveIpLayout, type IpChart, type IpCharts, type IpResult, type IpRow,
} from './intradayPatterns';

const runOf = (k: keyof typeof fx.runs, over: Partial<IpResult> = {}): IpResult =>
  ({ matched: 0, results: [], ...fx.runs[k], ...over }) as unknown as IpResult;
const rows = fx.rows as unknown as IpRow[];
const charts = fx.charts as unknown as IpCharts;

/* jsdom here has no window.localStorage: a plain in-memory stand-in */
let store: Map<string, string>;
beforeEach(() => {
  store = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => { store.set(k, v); } });
});
afterEach(() => vi.unstubAllGlobals());

describe('ipTone', () => {
  it('go / wait / stop; NEGATIVE: anything else is unknown', () => {
    expect(['breakout', 'ready', 'forming', 'partial', 'stopped'].map(ipTone)).toEqual(['go', 'go', 'wait', 'wait', 'stop']);
    for (const x of ['aplus', 'READY', '', null, undefined, 1]) expect(ipTone(x)).toBe('unknown');
  });
});

describe('ipRunState', () => {
  it('every served state is itself; loading before an answer', () => {
    expect(ipRunState(null)).toEqual({ state: 'loading', zeroHits: false });
    for (const k of Object.keys(fx.runs) as (keyof typeof fx.runs)[]) expect(ipRunState(runOf(k, { matched: 3 }))).toEqual({ state: k, zeroHits: false });
  });
  it('zero hits only on a finished run', () => {
    for (const k of ['complete', 'partial', 'interrupted', 'failed'] as const) expect(ipRunState(runOf(k)).zeroHits, k).toBe(true);
    for (const k of ['running', 'not_run'] as const) expect(ipRunState(runOf(k)).zeroHits, k).toBe(false);
  });
  it('NEGATIVE: a failed request, a state nobody knows and a missing match count never read as an empty market', () => {
    expect(ipRunState(null, 'x')).toEqual({ state: 'unavailable', zeroHits: false });
    expect(ipRunState(runOf('complete'), 'x')).toEqual({ state: 'unavailable', zeroHits: false });
    expect(ipRunState(runOf('complete', { status: 'paused' }))).toEqual({ state: 'unavailable', zeroHits: false });
    expect(ipRunState(runOf('complete', { matched: undefined as unknown as number })).zeroHits).toBe(false);
  });
});

describe('ipCoverage', () => {
  it('sums both kinds of no bars; a kind the server never counted is a real 0', () => {
    expect(ipCoverage(runOf('partial'))).toEqual({ attempted: 400, total: 400, pct: 100, read: 300, noBars: 94, noPrior: 1, failed: 5 });
    expect(ipCoverage(runOf('running'))).toMatchObject({ pct: 30, noBars: 20, noPrior: 0, failed: 0 });
  });
  it('NEGATIVE: null, NaN and a 0 total give no percent; a missing block is unknown, not 0', () => {
    expect(ipCoverage(null)).toEqual({ attempted: null, total: null, pct: null, read: null, noBars: null, noPrior: null, failed: null });
    for (const over of [{ total: 0, done: 0 }, { total: NaN }, { total: null }, { done: null }]) expect(ipCoverage(runOf('partial', over)).pct).toBeNull();
    expect(ipCoverage(runOf('partial', { coverage: null })).failed).toBeNull();
    expect(ipCoverage(runOf('partial', { coverage: { read: NaN } })).read).toBeNull();
  });
});

describe('ipEtMs / ipFreshness', () => {
  it('reads the New York clock in winter and in summer', () => {
    expect(new Date(ipEtMs('2026-12-31 15:30')!).toISOString()).toBe('2026-12-31T20:30:00.000Z');
    expect(new Date(ipEtMs('2026-07-01 15:30')!).toISOString()).toBe('2026-07-01T19:30:00.000Z');
    expect(new Date(ipEtMs('2026-03-09 09:30')!).toISOString()).toBe('2026-03-09T13:30:00.000Z');
    expect(new Date(ipEtMs('2026-03-06 09:30')!).toISOString()).toBe('2026-03-06T14:30:00.000Z');
  });
  it('NEGATIVE: junk, and the hour the clocks skip, are null', () => {
    for (const x of [null, undefined, '', '2026-12-31', '15:30', '2026-12-31 25:00', '2026-13-40 10:00', '2026-02-30 10:00', '2026-03-08 02:30', 5]) expect(ipEtMs(x), String(x)).toBeNull();
  });
  const at = Date.parse('2026-12-31T20:30:00Z');
  const min = 60_000;
  it('age in whole minutes; stale only past the cut-off', () => {
    expect(ipFreshness('2026-12-31 15:30', null, at + 4 * min)).toEqual({ barText: '2026-12-31 15:30 ET', ageMin: 4, stale: false });
    expect(ipFreshness('2026-12-31 15:30', null, at + IP_STALE_MIN * min).stale).toBe(false);
    expect(ipFreshness('2026-12-31 15:30', null, at + (IP_STALE_MIN + 1) * min).stale).toBe(true);
  });
  it('an age reads in minutes, then hours, then days, rounded down', () => {
    expect([4, 59, 60, 119, 1414, 1439, 1440, 4320].map(ipAge)).toEqual(['4 min', '59 min', '1 h', '1 h', '23 h', '23 h', '1 d', '3 d']);
  });
  it('NEGATIVE: a bad stamp, a bar from the future or after the cut-off is unknown (null), not fresh (false)', () => {
    expect(ipFreshness('soon', null, at)).toEqual({ barText: 'soon ET', ageMin: null, stale: null });
    expect(ipFreshness(null, null, at)).toEqual({ barText: '—', ageMin: null, stale: null });
    expect(ipFreshness('2026-12-31 15:30', null, at - min)).toMatchObject({ ageMin: null, stale: null });
    expect(ipFreshness('2026-12-31 15:30', '2026-12-31T20:29:00+00:00', at + min)).toMatchObject({ ageMin: null, stale: null });
  });
});

describe('ipBarVolRatio', () => {
  const c = charts['5m'] as IpChart;
  const withAvg = (last: number | null): IpChart => ({ ...c, vol_avg: { ...c.vol_avg!, values: [...c.vol_avg!.values.slice(0, -1), last] } });
  it('last closed bar over the served average', () => expect(ipBarVolRatio(c)).toBe(2.5));
  it('NEGATIVE: no average, a 0 or null one, a misaligned one, no bars → null', () => {
    for (const x of [null, undefined, { ...c, vol_avg: null }, withAvg(0), withAvg(null), { ...c, bars: [] }, { ...c, bars: c.bars.slice(1) }]) expect(ipBarVolRatio(x)).toBeNull();
  });
});

describe('ipRow / ipLines', () => {
  it('hands the tile the stored bars, the 9 / 21 / 50 EMAs and the two lines', () => {
    const f = ipRow(rows[0], charts, '5m').frames[0];
    expect(f.tile.bars).toBe(charts['5m']!.bars);
    expect(f.tile.curves!.map((c) => c.tone)).toEqual(['ema9', 'ema21', 'ema50']);
    expect(f.tile.lines).toEqual([{ price: 10.8, label: 'TRIGGER $10.8', tone: 'buy' }, { price: 10.2, label: 'INVALIDATION $10.2', tone: 'stop' }, { price: charts['5m']!.bars.at(-1)!.c, label: 'last bar', tone: 'now' }]);
    expect([f.tf, f.label, f.empty_text]).toEqual(['5m', '5-min', null]);
  });
  it('NEGATIVE: no line for a missing level, none at all without bars but the levels; no bars says why; no Gajjala key is set', () => {
    expect(ipLines(rows[3])).toEqual([]);
    expect(ipLines({ ...rows[0], trigger: NaN })).toHaveLength(1);
    expect(ipRow(rows[3], null, '5m').frames[0].tile.lines).toEqual([]);
    const words = (['idle', 'loading', 'error', 'ready'] as const).map((s) => ipRow(rows[0], null, '1m', s).frames[0].empty_text);
    expect(words).toEqual(['Loading chart…', 'Loading chart…', 'Chart unavailable', 'No stored bars for this timeframe.']);
    const row = ipRow(rows[0], charts, '5m');
    for (const k of ['aplus', 'tags', 'float', 'auto', 'levels', 'gg_entry', 'sf_text', 'broker_text']) expect(k in row).toBe(false);
  });
});

describe('words, pages and the remembered pick', () => {
  it('NEGATIVE: a missing number is a dash, never 0 or $0', () => {
    for (const f of [ipPx, ipPct, ipRatio, ipShort]) for (const x of [null, undefined, NaN, Infinity, '5']) expect(f(x)).toBe('—');
    expect([ipPx(0.1234), ipPct(5.5556), ipRatio(2.5), ipShort(7654321.5)]).toEqual(['$0.1234', '5.56%', '2.5×', '7.7M']);
  });
  it('pages', () => expect([ipPages(13, 6), ipPages(12, 6), ipPages(0, 6), ipPages(null, 6)]).toEqual([3, 2, 1, 1]));
  it('its own key; junk and a blocked store fall back to the default', () => {
    saveIpLayout(16);
    expect([...store]).toEqual([[IP_LAYOUT_KEY, '16']]);
    expect(readIpLayout()).toBe(16);
    window.localStorage.setItem(IP_LAYOUT_KEY, '7');
    expect(readIpLayout()).toBe(6);
    vi.stubGlobal('localStorage', { getItem: () => { throw new Error('no'); }, setItem: () => { throw new Error('no'); } });
    expect(readIpLayout()).toBe(6);
    expect(() => saveIpLayout(9)).not.toThrow();
  });
});
