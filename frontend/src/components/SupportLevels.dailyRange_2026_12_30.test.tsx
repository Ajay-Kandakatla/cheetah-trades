/* ATR9 / ADR9 on the Support chart (2026-12-30, spec atr9-adr9 §3.6). Today's high and low are served with the block here:
 * no bar on the page is ever folded, so every frame shows the same ratios. Synthetic only. */
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DR_DOWN, DR_NO_RANGE, DR_TAIL, DR_VALUES, drOk, drText } from '../test/drFace';
import golden from '../test/fixtures/daily_range.json';
import { SupportLevels } from './SupportLevels';
import { dailyRangeStore } from '../hooks/useDailyRange';

vi.mock('./PatternChart', () => ({ PatternChart: ({ tile }: any) => <div data-testid="chart">{tile.symbol}</div> }));

const G = golden as unknown as Record<string, any>;
const DAY = { hi: 13.1, lo: 12.6, last: 12.9, from: '09:30', to: '14:05' };
const SERVED = { ...G.ok, day: DAY, day_state: 'served' };
/** A last bar far wider than the served day: it must never be read. */
const BARS: Record<string, any[]> = {
  '1d': [{ t: '2026-12-17', o: 12, h: 99, l: 1, c: 12, v: 1 }], '1w': [{ t: '2026-12-14', o: 12, h: 99, l: 1, c: 12, v: 1 }],
  '5m_today': [{ t: '2026-12-17 10:00', o: 12, h: 99, l: 1, c: 12, v: 1 }],
};
let block: any;
let tf = '1d';
const payload = () => ({
  symbol: 'AAA', name: 'A', window: '3m', window_label: '3 months', windows: [{ key: '3m', label: '3 months', bars: 63 }],
  recent_bars: 21, last_price: 12.9, bars_used: 63, short_history: null, supports: [], overhead: [], standing_in: null, levels_capped: false,
  tile: { symbol: 'AAA', href: '/sepa/AAA', bars: BARS[tf], bands: [], lines: [], markers: [], stats: [], why: '' },
  note: 'n', disclaimer: 'd', ...(block === undefined ? {} : { daily_range: block }),
});
const fetchSpy = vi.fn((url: string) => Promise.resolve({ ok: true, status: 200, json: async () => (String(url).includes('/chart-maps/support') ? payload() : {}) }));
let kept: Map<string, string>;
beforeEach(() => {
  kept = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: () => {} });
  vi.stubGlobal('fetch', fetchSpy);
  fetchSpy.mockClear();
  dailyRangeStore.resetForTests();
  tf = '1d';
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const show = async (b: any, frame = '1d') => {
  block = b;
  tf = frame;
  const r = render(<SupportLevels symbol="AAA" window="1d" tf={frame} onSymbol={() => {}} onWindow={() => {}} />);
  await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
  return r;
};
const text = () => drText(screen.getByTestId('daily-range-AAA'));

describe('SupportLevels', () => {
  it('the same values and ratios on a daily, a weekly and a minute frame', async () => {
    for (const f of ['1d', '1w', '5m_today']) {
      await show(SERVED, f);
      expect(text(), f).toBe(drOk('to 14:05 ET'));
      cleanup();
    }
  });

  it('no trade yet and a price that did not come say different words; neither prints a ratio', async () => {
    await show({ ...G.ok, day: null, day_state: 'none' });
    expect(text()).toBe(DR_NO_RANGE);
    cleanup();
    await show({ ...G.ok, day: null, day_state: 'unread' });
    expect(text()).toBe(`${DR_VALUES} | today's range could not be read | ${DR_TAIL}`);
    expect(screen.getByText("today's range could not be read").className).toContain('dr-warn');
  });

  it('store down is amber words; the switch hides them and stays', async () => {
    await show(G.store_down);
    expect(text()).toBe(DR_DOWN);
    fireEvent.click(screen.getByTestId('daily-range-toggle-AAA'));
    expect(text()).toBe('ATR9 / ADR9');
  });

  it('NEGATIVE: no block, or junk → no new node; no request that was not made before', async () => {
    /* the short-interest and analyst stores ask on a timer and remember for the whole file, so their requests can land in any render */
    const urls = () => fetchSpy.mock.calls.map((c) => String(c[0])).filter((u) => !/\/(short-interest|analyst-targets)\//.test(u));
    const support = () => urls().filter((u) => u.includes('/chart-maps/support'));
    const a = await show(undefined);
    const plain = a.container.innerHTML;
    const before = urls();
    expect(support()).toHaveLength(1);
    expect(plain).not.toMatch(/daily-range|dr-line/);
    cleanup(); fetchSpy.mockClear();
    const b = await show('junk');
    expect(b.container.innerHTML).toBe(plain);
    cleanup(); fetchSpy.mockClear();
    const c = await show(SERVED);
    expect(support()).toHaveLength(1);
    for (const u of urls()) expect(before).toContain(u);
    screen.getByTestId('daily-range-AAA').remove();
    expect(c.container.innerHTML).toBe(plain);
  });
});
