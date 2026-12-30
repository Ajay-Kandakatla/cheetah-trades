/* ATR9 / ADR9 on the 👀 Watch List charts (2026-12-30, spec atr9-adr9 §3.6). The real chart components over a fetch stub.
 * Synthetic bars only. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('./SstRuleChart', () => ({ SST_CHART_VIEW: { desktop: { w: 620, h: 300 }, phone: { w: 430, h: 280 } }, SstRuleChart: () => <div data-testid="sst" /> }));
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
import { DR_DOWN, DR_NOT_READ, drOk, drText } from '../test/drFace';
import golden from '../test/fixtures/daily_range.json';
import { CommonWatchChart } from './CommonWatchChart';
import { dailyRangeStore } from '../hooks/useDailyRange';
import { emaOverlayStore } from '../lib/emaOverlay';

const G = golden as unknown as Record<string, any>;
const two = (n: number) => String(n).padStart(2, '0');
const MIN: Record<string, number> = { '1m': 1, '5m': 5, '15m': 15 };
/** The 1-minute frame holds only the last 10 minutes; the high and the low of the day are in the 5- and 15-minute ones. */
const frame = (tf: string) => {
  const bars: any[] = [];
  for (let e = tf === '1m' ? 836 : 570 + MIN[tf]; e <= 845; e += MIN[tf]) {
    bars.push({ t: `2026-12-17 ${two(Math.floor(e / 60))}:${two(e % 60)}`, o: 12.9, h: tf !== '1m' && e <= 585 ? 13.1 : 13, l: tf !== '1m' && e <= 585 ? 12.6 : 12.8, c: 12.9, v: 1 });
  }
  return { tf, label: tf, tile: { symbol: 'AAAA', bars, bands: [], lines: [], markers: [], curves: [] } };
};
const GG = (x: any = {}) => ({ state: 'ok', symbol: 'AAAA', frames: ['1m', '5m', '15m'].map(frame), ...x });
const daily = (x: any = {}) => ({ symbol: 'AAAA', bands: [], lines: [], markers: [], curves: [],
  bars: Array.from({ length: 12 }, (_, i) => ({ t: `2026-12-${two(i + 6)}`, o: 12, h: i === 11 ? 99 : 12.5, l: 11.5, c: 12, v: 1 })), ...x });
const ref = (kind: string, more: any = {}) => ({ kind, url: '/chart-maps/common-watch/chart/x/AAAA?setup=s', frame: '1D', frame_label: 'Daily', params: {}, ...more });
const FIVE = { frame: '5m', frame_label: '5-min' };

let kept: Map<string, string>;
let fetchSpy: ReturnType<typeof vi.fn>;
beforeEach(() => {
  kept = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: () => {} });
  dailyRangeStore.resetForTests();
  emaOverlayStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const show = async (chart: any, payload: unknown) => {
  fetchSpy = vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ state: 'ok', symbol: 'AAAA', payload }) }));
  vi.stubGlobal('fetch', fetchSpy);
  const r = render(<MemoryRouter><CommonWatchChart chart={chart} symbol="AAAA" stamp="a" state="armed" /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 10)); });
  return r;
};
const text = () => drText(screen.getByTestId('daily-range-AAAA'));

describe('intraday card', () => {
  it('a tap on 1-min, 5-min or 15-min changes no value and no ratio', async () => {
    await show(ref('gg_frames', FIVE), GG({ daily_range: G.ok }));
    const want = drOk('to 14:05 ET');
    expect(text()).toBe(want);
    for (const name of ['1-min', '15-min', '5-min']) {
      fireEvent.click(screen.getByRole('button', { name }));
      expect(text(), name).toBe(want);
    }
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it('the switch is the shared one: off keeps the button and the EMA chips', async () => {
    await show(ref('gg_frames', FIVE), GG({ daily_range: G.behind_unchecked }));
    expect(screen.getByText('split not checked').className).toContain('dr-warn');
    const chips = screen.getByTestId('ema-legend-AAAA').innerHTML;
    fireEvent.click(screen.getByTestId('daily-range-toggle-AAAA'));
    expect(text()).toBe('ATR9 / ADR9');
    expect(dailyRangeStore.get()).toBe(false);
    expect(screen.getByTestId('ema-legend-AAAA').innerHTML).toBe(chips);
    expect([...kept.keys()]).toEqual(['cm.dailyRange.v1']);
  });
});

describe('daily card', () => {
  it('the served values and no ratio, whatever its last bar says', async () => {
    await show(ref('daily'), daily({ daily_range: G.ok }));
    expect(text()).toBe(DR_NOT_READ);
    cleanup();
    await show(ref('daily'), { tile: daily({ daily_range: G.store_down }) });
    expect(text()).toBe(DR_DOWN);
  });
});

describe('NEGATIVE', () => {
  it('no block, or junk → no new node, on both kinds', async () => {
    for (const [r, p] of [[ref('gg_frames', FIVE), GG], [ref('daily'), daily]] as [any, (x?: any) => any][]) {
      const plain = (await show(r, p())).container.innerHTML;
      expect(plain).not.toMatch(/daily-range|dr-line/);
      cleanup();
      expect((await show(r, p({ daily_range: 5 }))).container.innerHTML).toBe(plain);
      cleanup();
      const c = (await show(r, p({ daily_range: G.ok }))).container;
      screen.getByTestId('daily-range-AAAA').remove();
      expect(c.innerHTML).toBe(plain);
      cleanup();
    }
  });
});
