/* Minervini's rule chart and its served `ema_read` (2026-12-28, spec ema-overlay addendum 2 §3.3, §3.5). The chart itself
 * prints nothing new: only a page that passes `above` gets the text. NEGATIVE: no line, tone or legend row is added. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { SstRuleChart } from './SstRuleChart';
import { parseSstChartReply, toPlot } from '../lib/sstCharts';

const READ = { frame: 'Weekly', unit: 'week', ema9: 66.96, ema21: 63.04, n: 103, as_of: '2026-12-24', why: null };
const t = Array.from({ length: 12 }, (_, i) => new Date(Date.UTC(2026, 8, 7 + 7 * i)).toISOString().slice(0, 10));
const chart = (extra: Record<string, unknown> = {}) => ({
  v: 1, strategy: 'sst', symbol: 'CXW', rule: 'SST-5W', title: 'Five weeks', frame: 'W', frame_text: 'Weekly candles', as_of: '2026-12-24',
  bars: t.map((d, i) => ({ t: d, t1: d, o: 30 + i, h: 31 + i, l: 29 + i, c: 30.5 + i, v: 1e6 })),
  lines: [{ id: 'ma50', n: 50, kind: 'sma', label: '50-day', short: '50d', role: 'context', values: t.map(() => 30) }],
  volume_avg: null, boxes: [], levels: [], marks: [], bar_labels: [], facts: [{ label: 'pivot', value: '33.10' }], notes: [], missing: [], ...extra,
});
const reply = (c: unknown) => ({ v: 1, state: 'ready', reason: null, chart: c, missing: null });
const parsed = (extra?: Record<string, unknown>) => {
  const p = parseSstChartReply(reply(chart(extra)));
  if (p.phase !== 'ready') throw new Error(p.phase);
  return p.chart;
};
let served: unknown;
beforeEach(() => { vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => reply(served) }))); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const draw = async (c: unknown, above?: Parameters<typeof SstRuleChart>[0]['above']) => {
  served = c;
  const r = render(<MemoryRouter><SstRuleChart rule="SST-5W" symbol="CXW" above={above} /></MemoryRouter>);
  await waitFor(() => screen.getByTestId('sst-rule-chart-svg'));
  const html = r.container.innerHTML;
  return { html, r };
};

describe('ema_read', () => {
  it('is read as served', () => { expect(parsed({ ema_read: READ }).ema_read).toEqual(READ); });
  it.each([['missing', undefined], ['junk', 'x'], ['a list', []], ['a string value', { ...READ, ema9: '1' }], ['another frame\'s', { ...READ, frame: 'Daily', unit: 'day' }]])(
    'NEGATIVE: %s → null, and the chart still draws', (_n, ema_read) => {
      const c = parsed({ ema_read });
      expect(c.ema_read).toBeNull();
      expect(c.bars).toHaveLength(12);
    });
  it('NEGATIVE: it draws nothing: the same curves, colours, overlay and legend with and without it', () => {
    expect(toPlot(parsed({ ema_read: READ }))).toEqual(toPlot(parsed()));
  });
});

describe('`above`', () => {
  it('stands right under the frame line, before the facts, and is given the served chart', async () => {
    await draw(chart({ ema_read: READ }), (c) => <p data-testid="up">{c.symbol} {c.ema_read?.n}</p>);
    expect(screen.getByTestId('up').textContent).toBe('CXW 103');
    expect(screen.getByTestId('up').previousElementSibling).toBe(screen.getByTestId('sst-rule-chart-frame'));
    expect(screen.getByTestId('up').nextElementSibling).toBe(screen.getByTestId('sst-rule-chart-facts'));
  });
  it('NEGATIVE: absent → the same page as a reply without ema_read, and no EMA word', async () => {
    const a = await draw(chart());
    a.r.unmount();
    const b = await draw(chart({ ema_read: READ }));
    expect(b.html).toBe(a.html);
    expect(b.html).not.toMatch(/EMA|66\.96/);
  });
  it('taking the text out leaves the chart as it is without it', async () => {
    const a = await draw(chart());
    a.r.unmount();
    const b = await draw(chart({ ema_read: READ }), () => <p data-testid="up">x</p>);
    screen.getByTestId('up').remove();
    expect(b.r.container.innerHTML).toBe(a.html);
  });
});
