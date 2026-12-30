/* Daily Gainers: the two parsers and the number rules (2026-12-29). The fixture is the frozen payload of the build spec, made on
 * invented names and prices. Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import fixture from '../test/fixtures/daily_gainers.json';
import {
  DG_CHART_PREFIX, DG_PATH, dgChartPath, dgDay, dgFirstFrame, dgMark, dgPct, dgPx, dgRange, dgSpans, parseDg, parseDgChart,
} from './dailyGainers';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const list = (edit: (r: Any) => void = () => {}): Any => { const r = JSON.parse(JSON.stringify(fixture.list)); edit(r); return r; };
const chart = (edit: (r: Any) => void = () => {}): Any => { const r = JSON.parse(JSON.stringify(fixture.chart)); edit(r); return r; };
const got = (edit?: (r: Any) => void) => parseDgChart(chart(edit), 'AAAA')?.chart ?? null;

describe('parseDg', () => {
  it('keeps the served rows, groups, words and clocks', () => {
    const d = parseDg(list())!;
    expect(d.state).toBe('ready');
    expect(d.rows.map((r) => [r.rank, r.symbol, r.chg_pct, r.close, r.dollar_vol])).toEqual([[1, 'AAAA', 50, 6, 12e6], [2, 'BBBB', 10, 24.75, 24.75e6]]);
    expect(d.rows[0].zone_line?.status).toBe('intact');
    expect(d.groups.map((g) => [g.key, g.total, g.rows.length])).toEqual([['not_final', 3, 1], ['split_held', 1, 1], ['no_session_bar', 2, 2]]);
    expect(d.until_ms! - d.server_ms!).toBe(6 * 3600_000 + 30_000);
    expect(d.notes).toHaveLength(5);
    expect(d.last_good).toBeNull();
  });
  it.each([null, undefined, 'x', 7, [], {}, { state: 'on' }, { state: 'READY' }])('N: %j is not an answer', (v) => { expect(parseDg(v)).toBeNull(); });
  it('N: rows under any state but ready are dropped, and a last good list only counts for pending and stale', () => {
    for (const state of ['pending', 'stale', 'never', 'off', 'owner_only', 'error']) {
      const d = parseDg(list((r) => { r.state = state; r.last_good = { session: '2026-12-28', rows: r.rows, groups: [], coverage: null, finality: null }; }))!;
      expect([d.rows, d.groups]).toEqual([[], []]);
      expect(d.last_good?.rows.length ?? null).toBe(state === 'pending' || state === 'stale' ? 2 : null);
    }
    expect(parseDg(list((r) => { r.last_good = { session: '2026-12-28', rows: r.rows }; }))!.last_good).toBeNull();
  });
  it('N: junk rows are dropped and a junk number stays missing, never 0', () => {
    const d = parseDg(list((r) => { r.rows = [null, 5, {}, { rank: 1 }, { symbol: 'CCCC' }, { rank: 2, symbol: 'DDDD', chg_pct: null, close: '6', dollar_vol: true, chips: [{}, 'x'] }]; }))!;
    expect(d.rows).toEqual([{ rank: 2, symbol: 'DDDD', close: null, chg_pct: null, dollar_vol: null, chips: [], zone_line: null, profile_line: null }]);
    const bad = parseDg({ state: 'ready', rows: 'x', groups: { a: 1 }, notes: 3, coverage: 'x', server_now: 'soon', current_until: null })!;
    expect([bad.rows, bad.groups, bad.notes, bad.coverage, bad.server_ms, bad.until_ms]).toEqual([[], [], [], null, null, null]);
  });
  it('N: an unknown chip tone is muted, never a warning it did not send', () => {
    expect(parseDg(list((r) => { r.rows[0].chips = [{ key: 'k', text: 't', tone: 'red' }]; }))!.rows[0].chips[0].tone).toBe('muted');
  });
});

describe('parseDgChart', () => {
  it('four frames, two profiles with their label and method, two blocks', () => {
    const c = got()!;
    expect(c.frames.map((f) => [f.tf, f.state, f.frame.tile.bars.length])).toEqual([['5m', 'ok', 3], ['1m', 'none', 0], ['15m', 'ok', 1], ['1D', 'ok', 25]]);
    expect([c.session!.label, c.daily!.label]).toEqual(['5-minute bars, 12-29 09:30 to 09:45 ET', 'daily bars, 25 sessions to 12-29']);
    expect(c.session!.method_text).toMatch(/^Estimated from 5-minute bars/);
    expect(c.daily!.method_text).toMatch(/^Estimated from daily bars/);
    expect(c.blocks.map((b) => [b.lo, b.hi, b.status, b.age, b.invalidation])).toEqual([[3.3, 3.6, 'intact', 7, 3.3], [4.1, 4.35, 'broken', 14, 4.1]]);
  });
  it('the server\'s own reason is kept', () => {
    expect(parseDgChart({ state: 'not_listed', symbol: 'AAAA', text: 'Not on this list.' }, 'AAAA')).toEqual({ chart: null, text: 'Not on this list.' });
  });
  it('N: another name, no name, no frames, or a reason with no words is not a chart', () => {
    expect(parseDgChart(chart(), 'BBBB')).toBeNull();
    for (const v of [null, {}, { state: 'ok', symbol: 'AAAA' }, { state: 'ok', symbol: 'AAAA', frames: [] }, { state: 'error', symbol: 'AAAA' }]) expect(parseDgChart(v, 'AAAA')).toBeNull();
  });
  it('N: a frame with a broken bar is dropped; a junk profile or block is dropped, the rest stays', () => {
    const c = got((r) => { r.frames[0].tile.bars[1].c = null; r.profiles.daily.rows = []; r.blocks.items[0].lo = 9; })!;
    expect(c.frames.map((f) => f.tf)).toEqual(['1m', '15m', '1D']);
    expect(c.daily).toBeNull();
    expect(c.session).not.toBeNull();
    expect(c.blocks).toHaveLength(1);
  });
});

describe('the first frame', () => {
  const first = (edit: (r: Any) => void) => dgFirstFrame(got(edit)!.frames)!.tf;
  const empty = (r: Any, ...at: number[]) => at.forEach((i) => { r.frames[i].tile.bars = []; });
  it('5-min, else the first with bars, else Daily', () => {
    expect(first(() => {})).toBe('5m');
    expect(first((r) => empty(r, 0))).toBe('15m');
    expect(first((r) => empty(r, 0, 2))).toBe('1D');
    expect(first((r) => empty(r, 0, 2, 3))).toBe('1D');
  });
});

describe('numbers and boxes', () => {
  it('prices: 4 decimals under $1, else 2; percent keeps its sign', () => {
    expect([dgPx(0.33), dgPx(1), dgPx(24.755), dgRange({ lo: 0.9, hi: 1.2 })]).toEqual(['0.3300', '1.00', '24.75', '0.9000–1.20']);
    expect([dgPct(50), dgPct(-1.25), dgPct(0)]).toEqual(['▲ +50.0%', '▼ −1.3%', '0.0%']);
    expect(dgDay('2026-12-29')).toBe('12-29');
    expect([dgMark('intact'), dgMark('broken'), dgMark('unknown'), dgMark('none'), dgMark('no_bars')]).toEqual(['✓', '✕', '?', null, null]);
    expect([DG_CHART_PREFIX.startsWith(DG_PATH), dgChartPath('BRK.B'), dgChartPath('A/B')]).toEqual([true, `${DG_PATH}/chart/BRK.B`, `${DG_PATH}/chart/A%2FB`]);
  });
  it('a box runs from its own bar to the last bar, or to the bar that broke it', () => {
    const c = got()!, bars = c.frames[3].frame.tile.bars;
    const [a, b] = dgSpans(bars, c.blocks);
    expect([bars[a.i0].t, a.i1, a.label, a.title]).toEqual(['2026-12-17', bars.length - 1, '3.30–3.60', 'intact at the 12-29 close']);
    expect([bars[b.i0].t, bars[b.i1].t, b.title, b.label]).toEqual(['2026-12-08', '2026-12-11', 'broken 12-11, read at the 12-29 close', '']);
  });
  it('N: no box when its own bar, or the bar that broke it, is not on the chart', () => {
    const c = got()!, bars = c.frames[3].frame.tile.bars;
    expect(dgSpans(bars.slice(18), c.blocks)).toEqual([]);
    expect(dgSpans(bars, [{ ...c.blocks[1], broken_on: '2026-12-12' }])).toEqual([]);
    expect(dgSpans([], c.blocks)).toEqual([]);
  });
});
