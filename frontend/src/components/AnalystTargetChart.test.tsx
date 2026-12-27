/* 🔭 The Analyst Targets card chart (2026-12-27, spec §3.7): fetched only in view, two lines only, the off-chart sentence,
 * and the empty / error states. PatternChart is stubbed to record what it is handed. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { CARD_CHART_FLUSH_MS, __resetCardChartsForTest } from '../hooks/useCardChart';
import { attChartLines, attChartTile, attRow } from '../lib/analystTargetsTab';
import { ERROR_NOTE, emptyNote, validServedTile } from '../lib/sepaCardChart';
import DM_TILE from './__fixtures__/cardChart.dmTile.json';
import { AnalystTargetChart } from './AnalystTargetChart';

const drawn: any[] = [];
vi.mock('./PatternChart', () => ({ PatternChart: (p: any) => { drawn.push(p); return <svg data-testid="pc" />; } }));

class MockIO {
  static all: MockIO[] = [];
  els = new Set<Element>();
  constructor(public cb: IntersectionObserverCallback) { MockIO.all.push(this); }
  observe(el: Element) { this.els.add(el); }
  unobserve(el: Element) { this.els.delete(el); }
  disconnect() { this.els.clear(); }
  takeRecords() { return []; }
}
const setView = (el: Element, on: boolean) => act(() => {
  for (const io of MockIO.all) if (io.els.has(el)) io.cb([{ target: el, isIntersecting: on } as any], io as any);
});
const settle = async () => {
  await act(async () => { await vi.advanceTimersByTimeAsync(CARD_CHART_FLUSH_MS); });
  await act(async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); });
};

const TILE = {
  symbol: 'AAA', bars: [{ t: '2026-12-23', o: 9, h: 11, l: 9, c: 10, v: 5 }, { t: '2026-12-24', o: 10, h: 12, l: 10, c: 11, v: 6 }],
  bands: [{ kind: 'demand', lo: 9, hi: 10 }], lines: [{ price: 9, label: 'BUY', tone: 'buy' }],
  curves: [{ tone: 'sma200', label: '200', values: [9, 9] }], markers: [], vol_avg: null,
};
const row = (over: Record<string, unknown> = {}) => attRow({
  symbol: 'AAA', target: { mean: 40 }, math: { ratio: 0.275, midpoint: 25.5 }, basis: { state: 'ok' }, ...over,
})!;
let get: ReturnType<typeof vi.fn>;
const answer = (body: unknown, ok = true) => {
  get = vi.fn(async () => ({ ok, status: ok ? 200 : 503, json: async () => body }) as unknown as Response);
  vi.stubGlobal('fetch', get);
};
const mount = (r = row()) => {
  const view = render(<MemoryRouter><AnalystTargetChart row={r} /></MemoryRouter>);
  return { ...view, box: view.getByTestId('att-chart-AAA') };
};

beforeEach(() => {
  vi.useFakeTimers();
  __resetCardChartsForTest();
  MockIO.all = [];
  drawn.length = 0;
  vi.stubGlobal('IntersectionObserver', MockIO);
  answer({ bars: 252, tiles: { AAA: TILE }, missing: [], failed: [] });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

describe('AnalystTargetChart', () => {
  it('NEG: nothing is requested until the card is in view; then one read-only GET', async () => {
    const { box, queryByTestId } = mount();
    await settle();
    expect(get).not.toHaveBeenCalled();
    setView(box, true);
    await settle();
    expect(get).toHaveBeenCalledTimes(1);
    expect(String(get.mock.calls[0][0])).toContain('/chart-maps/card-charts?symbols=AAA');
    expect(get.mock.calls[0][1]?.method ?? 'GET').toBe('GET');
    expect(queryByTestId('pc')).not.toBeNull();
    setView(box, false);
    expect(queryByTestId('pc')).toBeNull();
  });

  it('draws only the mean target and midpoint, and says which are above the chart', async () => {
    const { box, getAllByTestId } = mount();
    setView(box, true);
    await settle();
    const p = drawn[drawn.length - 1];
    expect(p.chartOnly).toBe(true);
    expect(p.tile.bands).toEqual([]);
    expect(p.tile.curves).toEqual([]);
    expect(p.tile.lines.map((l: any) => [l.label, l.price, l.tone])).toEqual([['Mean target', 40, 'target'], ['Midpoint', 25.5, 'neutral']]);
    expect(getAllByTestId('att-offchart-AAA').map((e) => e.textContent)).toEqual([
      'Mean target $40.00 is above this chart', 'Midpoint $25.50 is above this chart']);
  });

  it.each(['quarantined', 'scale_unverified'])('NEG: a %s name gets a chart with no lines and no off-chart sentence', async (state) => {
    const { box, queryByTestId } = mount(row({ basis: { state } }));
    setView(box, true);
    await settle();
    expect(drawn[drawn.length - 1].tile.lines).toEqual([]);
    expect(queryByTestId('att-offchart-AAA')).toBeNull();
  });

  it('no history and a failed read say different things', async () => {
    answer({ bars: 252, tiles: {}, missing: ['AAA'], failed: [] });
    const a = mount();
    setView(a.box, true);
    await settle();
    expect(a.box.textContent).toBe(emptyNote('AAA'));
    cleanup();
    __resetCardChartsForTest();
    answer({}, false);
    const b = mount();
    setView(b.box, true);
    await settle();
    expect(b.box.textContent).toBe(ERROR_NOTE);
    expect(b.box.getAttribute('data-state')).toBe('error');
  });

  it('the real PatternChart draws the two lines on a real served tile, and none of its own', async () => {
    const { PatternChart } = await vi.importActual<typeof import('./PatternChart')>('./PatternChart');
    const served = validServedTile(DM_TILE)!;
    const r = row({ target: { mean: 14 }, math: { ratio: 0.78, midpoint: 12.48 } });
    const { container } = render(<MemoryRouter><PatternChart tile={attChartTile(served, attChartLines(r))} chartOnly /></MemoryRouter>);
    const words = Array.from(container.querySelectorAll('svg text')).map((t) => t.textContent).join('|');
    expect(words).toContain('Mean target');
    expect(words).toContain('Midpoint');
    expect(served.curves!.length + served.lines.length).toBeGreaterThan(0);
    for (const l of [...served.lines, ...served.curves!]) if (l.label) expect(words).not.toContain(l.label);
  });
});
