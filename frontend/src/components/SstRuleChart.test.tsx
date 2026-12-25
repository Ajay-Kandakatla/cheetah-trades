/* 📐 SstRuleChart + lib/sstCharts + PatternChart's opt-in `overlay` (P6, 2026-12-25). Ajay: "I am hoping our app charts
 * can also show this detailed" · "each strategy only have the required emas" · "honor the time frames".
 * Negative cases are marked N: no overlay = PatternChart byte for byte as before; an unfinished bar is hollow and never
 * marked; a bad reply, a missing row and a failed read each print their own plain words; nothing is fetched before
 * mount. The served payloads here are small and made up: they prove the drawing, they choose no line (the backend
 * test pins each rule's line set). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { SstRuleChart, SST_CHART_VIEW } from './SstRuleChart';
import { PatternChart } from './PatternChart';
import {
  BAD_REPLY, SST_LINE_COLOR, parseSstChartReply, sstChartPath, toPlot, type SstChart,
} from '../lib/sstCharts';
import { SST_WARM_RETRY_MS } from '../hooks/useSepaShortTerm';
import type { CmTile } from '../lib/chartMaps';

const days = (n: number, start = new Date(Date.UTC(2026, 5, 1))) => {
  const out: string[] = [];
  const d = new Date(start);
  while (out.length < n) {
    if (d.getUTCDay() !== 0 && d.getUTCDay() !== 6) out.push(d.toISOString().slice(0, 10));
    d.setUTCDate(d.getUTCDate() + 1);
  }
  return out;
};

function dailyChart(): Record<string, unknown> {
  const t = days(60);
  const bars = t.map((d, i) => ({ t: d, t1: d, o: 30 + i * 0.05, h: 30.6 + i * 0.05, l: 29.5 + i * 0.05, c: 30.2 + i * 0.05, v: 1e6 + i }));
  const ma = (k: number, off: number) => t.map((_, i) => (i < k ? null : 29 + off + i * 0.04));
  return {
    v: 1, strategy: 'sst', symbol: 'CXW', rule: 'SST-CH-MID', title: 'Mid cheat (the classic cheat)', frame: 'D',
    frame_text: 'Daily candles · 60 closed sessions', as_of: t[59], bars,
    lines: [
      { id: 'ma20', n: 20, kind: 'sma', label: "20-day · Minervini's post-breakout warning line (context, no gate)", short: '20d', role: 'context', values: ma(19, 1) },
      { id: 'ma50', n: 50, kind: 'sma', label: "50-day · Minervini's post-breakout warning line (context, no gate)", short: '50d', role: 'context', values: ma(49, 0.5) },
      { id: 'ma200', n: 200, kind: 'sma', label: "200-day · the rule's trend gate reads it", short: '200d', role: 'gate', values: t.map(() => null) },
    ],
    volume_avg: { n: 50, label: '50-day average volume', values: t.map((_, i) => (i < 49 ? null : 1e6)) },
    boxes: [{ id: 'base', t0: t[5], t1: t[59], lo: 29.5, hi: 33.4, label: 'base 26.5% deep', kind: 'base', tone: 'base' },
            { id: 'window', t0: t[45], t1: t[59], lo: null, hi: null, label: 'pause 8.8%', kind: 'window', tone: 'window' }],
    levels: [{ id: 'pivot', price: 33.1, t0: t[45], t1: t[59], label: 'pivot 33.10' },
             { id: 'stop', price: 30.2, t0: t[45], t1: t[59], label: 'stop 30.20' },
             { id: 'prior_pivot0', price: 31.6, t0: t[40], t1: t[44], label: 'earlier pivot 31.60' }],
    marks: [{ id: 'prior_up0', t: t[41], on: t[41], shape: 'up_old', text: '△', title: 'break', place: 'below' },
            { id: 'prior_x0', t: t[44], on: t[44], shape: 'x', text: '✕', title: 'failed', place: 'above' }],
    bar_labels: [],
    facts: [{ label: 'pivot', value: '33.10' }, { label: 'stop', value: '30.20' }],
    notes: [], missing: ['200-day not drawn: fewer than 200 closed bars (60)'],
  };
}

function monthlyChart(): Record<string, unknown> {
  const t = ['2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-11-01', '2026-12-01'];
  const bars = t.map((d, i) => ({ t: d, t1: i === 6 ? '2026-12-24' : d.replace(/-01$/, '-28'), o: 150 + i, h: 160 + i, l: 145 + i, c: 155 + i, v: 2e6, dev: i === 6 }));
  return {
    ...dailyChart(), symbol: 'YUM', rule: 'SST-MO', title: 'Months', frame: 'M', frame_text: 'Monthly candles', bars,
    lines: [{ id: 'ma200', n: 200, kind: 'sma', label: '200-day', short: '200d', role: 'gate', values: t.map(() => 150) }],
    volume_avg: null, boxes: [], levels: [{ id: 'pivot', price: 168.68, t0: t[5], t1: t[6], label: 'pivot 168.68' }],
    marks: [{ id: 'first_cross', t: t[6], on: '2026-12-09', shape: 'up', text: '▲', title: 'first close above', place: 'below' },
            { id: 'prior_x0', t: t[5], on: '2026-11-03', shape: 'x', text: '✕', title: 'failed', place: 'above' }],
    bar_labels: [{ t: t[4], text: '14%' }, { t: t[6], text: '9%' }],
    notes: ['unfinished month: drawn hollow, closed sessions only, never a signal'], missing: [],
  };
}

const ready = (chart: Record<string, unknown>) => ({ v: 1, state: 'ready', reason: null, rules_sha: 'x', chart, missing: null });

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});
const answer = (body: unknown, ok = true, status = 200) => fetchMock.mockResolvedValueOnce({ ok, status, json: async () => body });
const mount = (rule = 'SST-CH-MID', symbol = 'CXW') => render(<MemoryRouter><SstRuleChart rule={rule} symbol={symbol} /></MemoryRouter>);

describe('fetch: one name, only when mounted', () => {
  it('N: nothing is fetched until the component mounts; then exactly one GET for this rule and name', async () => {
    expect(fetchMock).not.toHaveBeenCalled();
    answer(ready(dailyChart()));
    mount();
    await waitFor(() => expect(screen.getByTestId('sst-rule-chart-SST-CH-MID-CXW')).toHaveAttribute('data-state', 'ready'));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/sepa\/short-term\/chart\/SST-CH-MID\/CXW$/);
  });
  it('the path upper-cases and encodes', () => {
    expect(sstChartPath('sst-5w', 'brk.b')).toBe('/sepa/short-term/chart/SST-5W/BRK.B');
    expect(sstChartPath('SST-5W', 'A/B')).toBe('/sepa/short-term/chart/SST-5W/A%2FB');
  });
  it('a warming list is asked again, then drawn', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    answer({ state: 'warming', chart: null, missing: 'the list is still building' });
    answer(ready(dailyChart()));
    mount();
    await waitFor(() => expect(screen.getByTestId('sst-rule-chart-msg').textContent).toMatch(/still building/));
    await act(async () => { vi.advanceTimersByTime(SST_WARM_RETRY_MS + 10); });
    await waitFor(() => expect(screen.getByTestId('sst-rule-chart-SST-CH-MID-CXW')).toHaveAttribute('data-state', 'ready'));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

describe('the plain states read differently', () => {
  it('N: no bars on file → the served reason, plainly', async () => {
    answer({ v: 1, state: 'ready', chart: null, missing: 'no price bars on file for this name' });
    mount();
    await waitFor(() => expect(screen.getByTestId('sst-rule-chart-msg').textContent).toBe('No chart: no price bars on file for this name.'));
    expect(document.querySelector('svg')).toBeNull();
  });
  it('N: a failed read and a bad reply are errors, never "no bars"', async () => {
    answer({}, false, 500);
    mount();
    await waitFor(() => expect(screen.getByTestId('sst-rule-chart-msg').textContent).toMatch(/could not be read \(HTTP 500\)/));
    cleanup();
    const bad = dailyChart();
    (bad.bars as Array<{ t: string }>)[3].t = (bad.bars as Array<{ t: string }>)[2].t;   // not rising
    answer(ready(bad));
    mount();
    await waitFor(() => expect(screen.getByTestId('sst-rule-chart-msg').textContent).toContain(BAD_REPLY));
    expect(screen.getByTestId('sst-rule-chart-msg').textContent).not.toMatch(/No chart/);
  });
  it('N: a line whose values do not match the bars rejects the chart', () => {
    const bad = dailyChart();
    (bad.lines as Array<{ values: unknown[] }>)[0].values.pop();
    expect(parseSstChartReply(ready(bad)).phase).toBe('error');
    expect(parseSstChartReply(null).phase).toBe('error');
    expect(parseSstChartReply({ state: 'error', reason: 'the price store is not reachable' })).toEqual(
      { phase: 'error', chart: null, reason: 'the price store is not reachable' });
  });
});

describe('what is drawn = what was served, and the legend lists only that', () => {
  it('curves: each served line with values, plus pivot and stop; a line with no values is neither drawn nor listed', async () => {
    answer(ready(dailyChart()));
    const { container } = mount();
    await waitFor(() => expect(container.querySelector('svg.cm-svg')).not.toBeNull());
    const strokes = Array.from(container.querySelectorAll('svg.cm-svg polyline')).map((p) => p.getAttribute('stroke'));
    expect(strokes).toContain(SST_LINE_COLOR.ma20);
    expect(strokes).toContain(SST_LINE_COLOR.ma50);
    expect(strokes).not.toContain(SST_LINE_COLOR.ma200);
    const legend = Array.from(container.querySelectorAll('[data-legend]')).map((x) => x.getAttribute('data-legend'));
    expect(legend).toEqual(['ma20', 'ma50', 'pivot', 'stop', 'prior_pivot', 'base', 'window', 'mark_up_old', 'mark_x', 'vol_avg']);
    expect(legend).not.toContain('ma200');
    expect(legend).not.toContain('hollow');
    expect(container.querySelectorAll('line.pc-ov-seg')).toHaveLength(1);
    expect(container.querySelectorAll('[data-span-kind="base"]')).toHaveLength(1);
    expect(screen.getByTestId('sst-rule-chart-missing').textContent).toMatch(/200-day not drawn/);
  });
  it('N: no 9 / 21 EMA on these charts — the curve labels are exactly the served ones', () => {
    const p = parseSstChartReply(ready(dailyChart()));
    if (p.phase !== 'ready') throw new Error('parse');
    const plot = toPlot(p.chart);
    expect((plot.tile.curves || []).map((c) => c.label)).toEqual(['20d', '50d', 'pivot', 'stop']);
    expect((plot.tile.curves || []).some((c) => c.tone === 'ema9' || c.tone === 'ema21')).toBe(false);
  });
  it('the pivot starts at its served day; the earlier pivot is a dated segment, never a full-width line', () => {
    const p = parseSstChartReply(ready(dailyChart()));
    if (p.phase !== 'ready') throw new Error('parse');
    const plot = toPlot(p.chart);
    const piv = (plot.tile.curves || []).find((c) => c.label === 'pivot')!;
    expect(piv.values.findIndex((v) => v != null)).toBe(45);
    expect(piv.values.every((v, i) => (i < 45 ? v == null : v === 33.1))).toBe(true);
    expect(plot.overlay.segs).toEqual([{ i0: 40, i1: 44, price: 31.6, color: expect.any(String), dash: '2,3', title: 'earlier pivot 31.60' }]);
    expect(plot.tile.lines).toEqual([]);
  });
});

describe('frames: the unfinished period is hollow and never a signal', () => {
  it('monthly: the developing month is an outline; its mark and range label are not drawn; the older mark is', async () => {
    answer(ready(monthlyChart()));
    const { container } = mount('SST-MO', 'YUM');
    await waitFor(() => expect(container.querySelector('svg.cm-svg')).not.toBeNull());
    expect(screen.getByTestId('sst-rule-chart-SST-MO-YUM')).toHaveAttribute('data-frame', 'M');
    const hollow = container.querySelectorAll('g.pc-candle-hollow');
    expect(hollow).toHaveLength(1);
    expect(hollow[0].querySelector('rect')!.getAttribute('fill')).toBe('none');
    expect(container.querySelectorAll('[data-mark-i="6"]')).toHaveLength(0);
    expect(container.querySelectorAll('[data-mark-i="5"]')).toHaveLength(1);
    expect(Array.from(container.querySelectorAll('text.pc-ov-barlabel')).map((x) => x.textContent)).toEqual(['14%']);
    expect(container.querySelector('[data-legend="hollow"]')).not.toBeNull();
    expect(container.querySelector('svg.cm-svg')!.getAttribute('aria-label')).toBe('YUM SST-MO monthly chart, 7 bars');
  });
  it('N: a daily chart has no hollow bar', async () => {
    answer(ready(dailyChart()));
    const { container } = mount();
    await waitFor(() => expect(container.querySelector('svg.cm-svg')).not.toBeNull());
    expect(container.querySelectorAll('g.pc-candle-hollow')).toHaveLength(0);
    expect(container.querySelectorAll('[data-hollow]')).toHaveLength(0);
  });
});

describe('S5W: weekly context (package E 2026-12-25)', () => {
  const sampled = 'average of daily closes, read at each week\'s last session; not a weekly average';
  const weekly = (): Record<string, unknown> => {
    const t = ['2026-11-23', '2026-11-30', '2026-12-07', '2026-12-14', '2026-12-21'];
    const t1 = ['2026-11-27', '2026-12-04', '2026-12-11', '2026-12-18', '2026-12-24'];
    return {
      ...dailyChart(), symbol: 'BMBL', rule: 'SST-S5W', title: 'S5W', frame: 'W',
      frame_text: 'Weekly candles (context) · 5 weeks, completed weeks only',
      bars: t.map((d, i) => ({ t: d, t1: t1[i], o: 6, h: 6.4, l: 5.6, c: 6 + i * 0.05, v: 1e6, dev: false })),
      lines: [{ id: 'ma50', n: 50, kind: 'sma', label: `50-day · the 8/8 template · ${sampled}`, short: '50d', role: 'template', values: [5.7, 5.8, 5.85, 5.9, 5.99] },
              { id: 'under50_max', pct: 10, kind: 'under_ma50', label: "10% under the 50-day · the screen's limit", short: '-10%', role: 'gate', values: [5.13, 5.22, 5.27, 5.31, 5.39] }],
      volume_avg: null, boxes: [], levels: [], marks: [], bar_labels: [], notes: [], missing: [],
    };
  };
  it('weekly candles, the served sampled 50-day as is, and its label in the legend; no hollow candle', async () => {
    answer(ready(weekly()));
    const { container } = mount('SST-S5W', 'BMBL');
    await waitFor(() => expect(container.querySelector('svg.cm-svg')).not.toBeNull());
    expect(screen.getByTestId('sst-rule-chart-SST-S5W-BMBL')).toHaveAttribute('data-frame', 'W');
    expect(container.querySelector('svg.cm-svg')!.getAttribute('aria-label')).toBe('BMBL SST-S5W weekly chart, 5 bars');
    expect(Array.from(container.querySelectorAll('[data-legend]')).map((x) => x.getAttribute('data-legend'))).toEqual(['ma50', 'under50_max']);
    expect(container.querySelector('[data-legend="ma50"]')!.textContent).toContain(sampled);
    expect(container.querySelectorAll('g.pc-candle-hollow')).toHaveLength(0);
  });
  it('N: the browser computes no weekly average: the curve is exactly the served values', () => {
    const p = parseSstChartReply(ready(weekly()));
    if (p.phase !== 'ready') throw new Error('parse');
    expect(toPlot(p.chart).tile.curves!.map((c) => [c.label, c.values])).toEqual([
      ['50d', [5.7, 5.8, 5.85, 5.9, 5.99]], ['-10%', [5.13, 5.22, 5.27, 5.31, 5.39]]]);
  });
});

describe('phone 430 px', () => {
  it('a narrower viewBox on a phone so the text stays legible; desktop otherwise', async () => {
    vi.stubGlobal('matchMedia', (q: string) => ({ matches: q.includes('max-width'), addEventListener: () => {}, removeEventListener: () => {} }));
    answer(ready(dailyChart()));
    const { container } = mount();
    await waitFor(() => expect(container.querySelector('svg.cm-svg')).not.toBeNull());
    expect(container.querySelector('svg.cm-svg')!.getAttribute('viewBox')).toBe(`0 0 ${SST_CHART_VIEW.phone.w} ${SST_CHART_VIEW.phone.h}`);
    cleanup();
    vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: () => {}, removeEventListener: () => {} }));
    answer(ready(dailyChart()));
    const r = mount();
    await waitFor(() => expect(r.container.querySelector('svg.cm-svg')).not.toBeNull());
    expect(r.container.querySelector('svg.cm-svg')!.getAttribute('viewBox')).toBe(`0 0 ${SST_CHART_VIEW.desktop.w} ${SST_CHART_VIEW.desktop.h}`);
  });
});

describe('N: PatternChart without the overlay is byte for byte as before', () => {
  beforeEach(() => { fetchMock.mockImplementation(() => new Promise(() => {})); });   // the card's chips read; never answered
  const N = 40;
  const bars = Array.from({ length: N }, (_, i) => ({
    t: `2026-${i < 28 ? '10' : '11'}-${String((i % 28) + 1).padStart(2, '0')}`,
    o: 50 + i * 0.2, h: 51 + i * 0.2, l: 49.4 + i * 0.2, c: 50 + i * 0.2 + (i % 3 ? 0.3 : -0.25), v: 90000 + i * 7,
  }));
  const tile: CmTile = {
    symbol: 'T', href: '', bars, bands: [{ kind: 'demand', lo: 50, hi: 51 }], stats: [], why: '',
    lines: [{ price: 55, label: 'BUY', tone: 'buy' }], markers: [{ date: bars[20].t, kind: 'buy', label: '▲' }],
    curves: [{ tone: 'sma50', label: '50d', values: bars.map((_, i) => (i < 5 ? null : 50 + i * 0.19)) }],
  };
  const html = (el: JSX.Element) => {
    const { container } = render(<MemoryRouter>{el}</MemoryRouter>);
    const out = container.innerHTML;
    cleanup();
    return out;
  };
  it('no prop = null = an empty overlay, on a card and chartOnly', () => {
    for (const extra of [{}, { chartOnly: true, height: 260 }]) {
      const base = html(<PatternChart tile={tile} {...extra} />);
      expect(html(<PatternChart tile={tile} {...extra} overlay={null} />)).toBe(base);
      expect(html(<PatternChart tile={tile} {...extra} overlay={{ hollow: [], spans: [], segs: [], marks: [], barLabels: [], colors: {} }} />)).toBe(base);
      expect(base).not.toMatch(/pc-ov-|pc-candle-hollow|data-hollow/);
    }
  });
  it('colors recolour only the named curve and its right-edge label', () => {
    const { container } = render(<MemoryRouter><PatternChart tile={tile} chartOnly overlay={{ colors: { '50d': 'rgb(1, 2, 3)' } }} /></MemoryRouter>);
    expect(container.querySelector('polyline')!.getAttribute('stroke')).toBe('rgb(1, 2, 3)');
    const lab = Array.from(container.querySelectorAll('text')).find((x) => (x.textContent || '').startsWith('50d '))!;
    expect(lab.getAttribute('fill')).toBe('rgb(1, 2, 3)');
    const buy = Array.from(container.querySelectorAll('text')).find((x) => x.textContent === 'BUY')!;
    expect(buy.getAttribute('fill')).not.toBe('rgb(1, 2, 3)');
  });
});

describe('toPlot keeps the served chart honest', () => {
  it('N: a mark on a hollow bar is dropped even if a reply carried one', () => {
    const p = parseSstChartReply(ready(monthlyChart()));
    if (p.phase !== 'ready') throw new Error('parse');
    const plot = toPlot(p.chart as SstChart);
    expect(plot.overlay.hollow).toEqual([6]);
    expect((plot.overlay.marks || []).map((m) => m.i)).toEqual([5]);
    expect(plot.volAvg).toBe(false);
  });
});
