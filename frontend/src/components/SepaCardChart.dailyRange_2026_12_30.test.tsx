/* ATR9 / ADR9 on the /sepa card (2026-12-30, spec atr9-adr9 §3.6): one line UNDER the chart box, nothing on the chart; never a
 * ratio, because this chart's last daily bar can hold extended-hours prints. The real slot, chart and line over a stubbed
 * tile read. Synthetic bars only. */
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => ({ chart: null as any }));
vi.mock('../hooks/useCardChart', () => ({ useCardChart: () => h.chart }));
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '0px', useInView: () => true }));
import { DR_DOWN, DR_NOT_READ, DR_VALUES, drFace, drText } from '../test/drFace';
import golden from '../test/fixtures/daily_range.json';
import { SepaCardChartSlot } from './SepaCardChartSlot';
import { DailyRangeSwitch } from './DailyRange';
import { validServedTile } from '../lib/sepaCardChart';
import { dailyRangeStore } from '../hooks/useDailyRange';
import type { SepaCandidate } from '../hooks/useSepa';

const G = golden as unknown as Record<string, any>;
const bars = (last?: any) => [...Array.from({ length: 12 }, (_, i) => ({ t: `2026-12-${String(i + 1).padStart(2, '0')}`, o: 12, h: 12.5, l: 11.5, c: 12, v: 100 })),
  { t: '2026-12-17', o: 12.4, h: 13, l: 12.4, c: 12.9, v: 100, ...last }];
const served = (x: any = {}, last?: any) => validServedTile({ symbol: 'AAA', bars: bars(last), bands: [], lines: [], curves: [], markers: [], ...x })!;
const ROW = { symbol: 'AAA', last_close: 12.9 } as unknown as SepaCandidate;
const card = async (tile: any, onClick?: () => void) => {
  h.chart = { state: tile ? 'ok' : 'loading', tile, fullBars: null };
  const r = render(<MemoryRouter><DailyRangeSwitch /><div data-testid="card" onClick={onClick}><SepaCardChartSlot row={ROW} /></div></MemoryRouter>);
  if (tile) await waitFor(() => expect(r.container.querySelector('.sepa-card-chart svg')).not.toBeNull());
  return r;
};
const box = () => screen.getByTestId('sepa-card-chart-AAA');
const line = () => screen.getByTestId('daily-range-AAA');

let kept: Map<string, string>;
const fetchSpy = vi.fn();
beforeAll(async () => { await import('./SepaCardChart'); }, 30000);   // the lazy chunk, loaded before the clock starts
beforeEach(() => {
  kept = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: () => {} });
  vi.stubGlobal('fetch', fetchSpy);
  dailyRangeStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('the /sepa card', () => {
  it('one row under the box, no ratio; the box is byte for byte the box without a block', async () => {
    await card(served());
    const plain = box().outerHTML;
    expect(plain).toContain('<svg');
    cleanup();
    await card(served({ daily_range: G.ok }));
    expect(box().outerHTML).toBe(plain);
    expect(box().nextElementSibling).toBe(line());
    expect(box().contains(line())).toBe(false);
    expect(drFace(line())).toEqual([DR_VALUES]);
    expect(drText(line())).toBe(DR_NOT_READ);
  });

  it('NEGATIVE: a last bar widened before the open or after the close changes nothing', async () => {
    for (const last of [{ h: 14.4 }, { h: 15 }, { l: 1 }]) {
      await card(served({ daily_range: G.ok }, last));
      expect(drText(line())).toBe(DR_NOT_READ);
      cleanup();
    }
  });

  it('a tap on the line opens its fold, not the card; a tap on the chart still opens the card', async () => {
    const tap = vi.fn();
    await card(served({ daily_range: G.store_down }), tap);
    expect(drText(line())).toBe(DR_DOWN);
    fireEvent.click(line().querySelector('summary')!);
    expect(line().querySelector('details')!.open).toBe(true);
    expect(tap).not.toHaveBeenCalled();
    fireEvent.click(box());
    expect(tap).toHaveBeenCalledTimes(1);
  });

  it('the page pill takes the line off and stays to bring it back', async () => {
    await card(served({ daily_range: G.ok }));
    fireEvent.click(screen.getByTestId('daily-range-switch'));
    expect(screen.queryByTestId('daily-range-AAA')).toBeNull();
    fireEvent.click(screen.getByTestId('daily-range-switch'));
    expect(line()).toBeTruthy();
  });

  it('NEGATIVE: no block, junk, or a card still loading → no line, no pill, no request', async () => {
    const t = served();
    expect('daily_range' in t).toBe(false);
    for (const x of [t, served({ daily_range: { state: 'ok' } }), null]) {
      const { container } = await card(x);
      expect(container.innerHTML).not.toMatch(/daily-range|dr-/);
      expect(screen.queryByTestId('daily-range-switch')).toBeNull();
      expect(screen.getByTestId('card').children).toHaveLength(1);
      cleanup();
    }
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('the line\'s height is kept free under the box while there is none; the switch marks the page, never a card', async () => {
    const root = document.documentElement;
    await card(served({ daily_range: G.ok }));
    expect(root.hasAttribute('data-daily-range')).toBe(false);
    fireEvent.click(screen.getByTestId('daily-range-switch'));
    expect(root.getAttribute('data-daily-range')).toBe('off');
    expect(screen.getByTestId('card').innerHTML).not.toMatch(/data-daily-range|dr-/);
    cleanup();                                                    // charts off, or another page
    expect(root.hasAttribute('data-daily-range')).toBe(false);
    /* the heights themselves are measured in Chrome by scripts/daily-range-layout-probe.mjs */
    const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const css = (f: string): string => (fs.default || fs).readFileSync(`${(globalThis as any).process.cwd()}/src/${f}`, 'utf8');
    const own = css('styles/sepaCardChart.css');
    expect(own).toContain(".sepa-card > .sepa-card-chart + .dr-line { margin-top: calc(0.3rem - 0.55rem); }");
    expect(own).toContain(":root:not([data-daily-range='off']) .sepa-card > .sepa-card-chart:not(:has(+ .dr-line)) { margin-bottom: calc(0.3rem + 12px * 1.3); }");
    expect(css('styles/dailyRange.css')).toMatch(/\.dr-line, \.dr-readout \{[^}]*font-size: 12px; line-height: 1\.3;/);
    expect(css('styles.css')).toMatch(/\.sepa-card \{[^}]*display: flex; flex-direction: column; gap: 0\.55rem;/);
  });

  it('the page has the one pill, after the EMA switch, on the live scan only', async () => {
    const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const page: string = (fs.default || fs).readFileSync(`${(globalThis as any).process.cwd()}/src/pages/Sepa.tsx`, 'utf8');
    expect(page.split('<DailyRangeSwitch />')).toHaveLength(2);
    expect(page.indexOf('<DailyRangeSwitch />')).toBeGreaterThan(page.indexOf('<EmaSwitch '));
    expect(page).toContain('{chartsOn && !historicalDate ? <DailyRangeSwitch /> : null}');
  });
});
