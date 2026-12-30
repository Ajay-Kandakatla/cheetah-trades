/* ATR9 / ADR9 on the 🥇 Luk card (2026-12-30, spec atr9-adr9 §3.6): the card draws through the Watch tile, so the line under
 * the charts and the ▾ switch are the tile's own. Synthetic bars only. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { drOk, drText } from '../test/drFace';
import golden from '../test/fixtures/daily_range.json';
import { lukChartTile, LUK_BASE, type LukTile } from '../lib/luk';
import { parseLukChart } from '../lib/lukCharts';
import { dailyRangeStore } from '../hooks/useDailyRange';

vi.mock('./PromoOriginChip', () => ({ PromoOriginChip: () => null }));
vi.mock('./GgWatchButton', () => ({ GgWatchButton: () => null }));
vi.mock('./SignalWatchButton', () => ({ SignalWatchButton: () => null }));
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
import { LukCardChart } from './LukCardChart';

const G = golden as unknown as Record<string, any>;
const BARS5 = ['09:30', '09:35', '09:40', '17:00'].map((hm) => ({ t: `2026-12-17 ${hm}`, o: 12.9, h: hm === '09:35' ? 13.1 : hm > '16' ? 20 : 13, l: hm === '09:40' ? 12.6 : hm === '09:30' ? 5 : 12.8, c: 12.9, v: 1 }));
const OPTIONS = [{ tf: '1d', label: 'Daily' }, { tf: '5m', label: '5-min' }, { tf: '1m', label: '1-min' }];
const luk = (x: any = {}): LukTile => ({
  symbol: 'AAA', href: '/sepa/AAA', setup: 'pullback', state: 'aplus', state_label: 'A+', bars5: BARS5, curves5: [], lines: [], markers: [], as_of_bar_t5: '2026-12-17 09:40',
  chart: {
    tf: '5m', label: '5-min', default_tf: '5m', own_title: null, options: OPTIONS, order: OPTIONS.map((o) => o.tf), live_tfs: ['1m', '5m'], axis: null, curve_labels: {},
    level_src: null, lines: [], bands: [], markers: [], legend: [], as_of_text: null, frames_path: `${LUK_BASE}/frames/AAA`,
  }, ...x,
} as unknown as LukTile);

let fetchSpy: ReturnType<typeof vi.fn>;
beforeEach(() => {
  const kept = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: () => {} });
  fetchSpy = vi.fn(async () => ({ ok: false, status: 503, json: async () => ({}) }));
  vi.stubGlobal('fetch', fetchSpy);
  dailyRangeStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); document.body.style.overflow = ''; });
const mount = async (t: LukTile) => {
  const r = render(<MemoryRouter><LukCardChart tile={t} chart={lukChartTile(t)} block={parseLukChart(t.chart)!} /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 5)); });
  return r;
};
const TEXT = drOk('to 09:40 ET');

describe('LukCardChart', () => {
  it('the served values and today\'s regular-hours ratios, on the card and expanded', async () => {
    await mount(luk({ daily_range: G.ok }));
    expect(drText(screen.getByTestId('daily-range-row-AAA'))).toBe(TEXT);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AAA'));
    expect(screen.getAllByTestId('daily-range-row-AAA').map(drText)).toEqual([TEXT, TEXT]);
    fireEvent.click(screen.getByTestId('luk-sframes-btn'));
    fireEvent.click(screen.getByTestId('luk-sframes-dailyrange'));
    expect(screen.queryByTestId('daily-range-row-AAA')).toBeNull();
  });

  it('store down is one amber line; the ▾ menu takes it off and brings it back', async () => {
    await mount(luk({ daily_range: G.store_down }));
    expect(screen.getByTestId('daily-range-row-AAA').innerHTML).toContain('dr-warn');
    fireEvent.click(screen.getByTestId('luk-frames-AAA-btn'));
    const box = screen.getByTestId('luk-frames-AAA-dailyrange');
    fireEvent.click(box);
    expect(screen.queryByTestId('daily-range-row-AAA')).toBeNull();
    fireEvent.click(box);
    expect(screen.getByTestId('daily-range-row-AAA')).toBeTruthy();
  });

  it('NEGATIVE: no block, or junk → the card of before, no menu row, the same requests', async () => {
    const a = await mount(luk());
    const plain = a.container.innerHTML;
    const n = fetchSpy.mock.calls.length;
    expect(plain).not.toMatch(/daily-range|dr-line/);
    fireEvent.click(screen.getByTestId('luk-frames-AAA-btn'));
    expect(screen.queryByTestId('luk-frames-AAA-dailyrange')).toBeNull();
    a.unmount();
    const b = await mount(luk({ daily_range: 'x' }));
    expect(b.container.innerHTML).toBe(plain);
    b.unmount();
    fetchSpy.mockClear();
    const c = await mount(luk({ daily_range: G.ok }));
    expect(fetchSpy.mock.calls.length).toBe(n);
    screen.getByTestId('daily-range-row-AAA').remove();
    expect(c.container.innerHTML).toBe(plain);
  });
});
