/* EmaShortNote, and the boards that print it: Chart Maps, Support, Holdings, POTUS (2026-12-28, spec all-charts rev 2 §3.2).
 * The boards and the charts are the real ones, fetch is stubbed, every bar is made up. NEGATIVES: no served key → no note and
 * the grid as before; a switched-off line is not named; a frame switch leaves nothing of the old frame. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { EmaShortNote } from './EmaShortNote';
import HoldingsBoard from './HoldingsBoard';
import PotusBoard from './PotusBoard';
import { SupportLevels } from './SupportLevels';
import ChartMaps from '../pages/ChartMaps';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';
import { toneColor, type CmCurve, type CmTile } from '../lib/chartMaps';
import type { EmaPeriod } from '../lib/emaTrio';

const HIST = 'not enough history stored for this chart';
const N = 12;
const bars = (base = 100) => Array.from({ length: N }, (_, i) => ({
  t: `2026-08-${String(i + 1).padStart(2, '0')}`, o: base, h: base + 1, l: base - 1, c: base + (i % 3) * 0.1, v: 1000 + i,
}));
const line = (period: EmaPeriod, v = 100): CmCurve => ({ tone: `ema${period}` as CmCurve['tone'], label: `${period} EMA`, values: Array(N).fill(v) });
const tile = (symbol: string, over: Partial<CmTile> = {}, base = 100): CmTile => ({
  symbol, href: `/sepa/${symbol}?tab=supply`, bars: bars(base), bands: [], lines: [], markers: [], stats: [], why: 'x', badges: [],
  curves: [line(9, base)], ...over,
});
const mem = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, String(v)); }, removeItem: (k: string) => { m.delete(k); } };
};
const serve = (route: (url: string) => unknown) =>
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => ({ ok: true, status: 200, json: async () => route(String(u)) ?? {} })));
const notes = () => [...document.querySelectorAll('.ema-note')].map((n) => n.textContent);
const drawn = (period: EmaPeriod) => document.querySelectorAll(`polyline[stroke="${toneColor(`ema${period}` as 'ema9')}"]`).length;
const svgs = (n: number) => waitFor(() => expect(document.querySelectorAll('svg.cm-svg')).toHaveLength(n));

beforeEach(() => { vi.stubGlobal('localStorage', mem()); _resetBounceRoomCache(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('the note itself', () => {
  const on = (...p: EmaPeriod[]) => new Set<EmaPeriod>(p);
  it('one muted sentence, with the frame when one is given', () => {
    const { container, rerender } = render(<EmaShortNote tile={tile('X', { ema_overlay: [] })} on={on(9, 21, 50)} frame="5-min" />);
    expect(container.innerHTML).toBe(`<p class="ema-note" title="5-min EMA 21 and 50: ${HIST}">5-min EMA 21 and 50: ${HIST}</p>`);
    rerender(<EmaShortNote tile={tile('X', { ema_overlay: [line(21)] })} on={on(9, 21, 50)} />);
    expect(container.textContent).toBe(`EMA 50: ${HIST}`);
    expect(container.querySelector('p')!.title).toBe(`EMA 50: ${HIST}`);   // a fitted tile cuts the line; the hover never does
  });
  it('NEGATIVE: no key, nothing missing, or the missing one switched off → nothing at all', () => {
    for (const [t, o] of [[tile('X'), on(9, 21, 50)], [tile('X', { ema_overlay: [line(21), line(50)] }), on(9, 21, 50)],
      [tile('X', { ema_overlay: [line(21)] }), on(9, 21)]] as const) {
      expect(render(<EmaShortNote tile={t} on={o} />).container.innerHTML).toBe('');
    }
  });
});

describe('Chart Maps grid', () => {
  const page = async (tiles: CmTile[]) => {
    serve((u) => (u.includes('/chart-maps?') ? { tab: 'zones', count: tiles.length, matched: tiles.length, scanned: 9, tiles, disclaimer: 'Study board.' } : {}));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    await waitFor(() => expect(document.querySelectorAll('.cm-grid svg.cm-svg')).toHaveLength(tiles.length));
    return [...document.querySelector('.cm-grid')!.children] as HTMLElement[];
  };
  it('a new browser draws the 9, 21 and 50; a card short of the 50 is wrapped with its note; the others stay bare', async () => {
    const cells = await page([tile('AAA', { ema_overlay: [line(21), line(50)] }), tile('BBB', { ema_overlay: [line(21)] }), tile('CCC')]);
    expect(cells).toHaveLength(3);                                   // the note is never a grid cell of its own
    expect(cells.map((c) => c.classList.contains('cm-fallen-card'))).toEqual([false, true, false]);
    expect(notes()).toEqual([`EMA 50: ${HIST}`]);
    expect(cells[1].querySelector('.ema-note')).not.toBeNull();
    expect([drawn(9), drawn(21), drawn(50)]).toEqual([3, 2, 1]);
  });
  it('NEGATIVE: the 50 box unticked before → no 50 line and no note, on any card', async () => {
    window.localStorage.setItem('cm-ema-boxes-v1', '{"ema21":true,"ema50":false}');
    const cells = await page([tile('AAA', { ema_overlay: [line(21), line(50)] }), tile('BBB', { ema_overlay: [line(21)] })]);
    expect(notes()).toEqual([]);
    expect(drawn(50)).toBe(0);
    expect(cells.some((c) => c.classList.contains('cm-fallen-card'))).toBe(false);
  });
});

describe('Support, Holdings, POTUS', () => {
  const support = (t: CmTile, tf = 'daily') => ({
    symbol: t.symbol, window: '6m', tf, window_label: '6 months', recent_bars: 21, last_price: 100, bars_used: N, short_history: null,
    tile: t, supports: [], overhead: [], standing_in: null, levels_capped: false, note: '', disclaimer: 'Not advice.',
  });
  const noop = () => {};
  const view = (tf: string) => <MemoryRouter><SupportLevels symbol="AAA" window="6m" tf={tf} onSymbol={noop} onWindow={noop} onView={noop} /></MemoryRouter>;

  it('Support: a frame switch draws the new frame\'s lines only, and its note names no frame', async () => {
    const byTf: Record<string, CmTile> = {
      '15min': tile('AAA', { curves: [line(9, 100)], ema_overlay: [line(21, 100), line(50, 100)] }, 100),
      daily: tile('AAA', { curves: [line(9, 50)], ema_overlay: [line(21, 50)] }, 50),
    };
    serve((u) => {
      const tf = /[?&]tf=([^&]+)/.exec(u)?.[1] ?? 'daily';
      return u.includes('/chart-maps/support') ? support(byTf[tf] ?? byTf.daily, tf) : {};
    });
    const { rerender } = render(view('15min'));
    await waitFor(() => expect(drawn(50)).toBe(1));
    expect(notes()).toEqual([]);
    expect(document.querySelector('svg.cm-svg')!.textContent).toContain('21 EMA 100.00');
    rerender(view('daily'));
    await waitFor(() => expect(notes()).toEqual([`EMA 50: ${HIST}`]));
    expect([drawn(9), drawn(21), drawn(50)]).toEqual([1, 1, 0]);
    expect(document.querySelector('svg.cm-svg')!.textContent).toContain('21 EMA 50.00');
    expect(document.querySelector('svg.cm-svg')!.textContent).not.toMatch(/EMA 100\.00/);
  });

  it('Holdings: the note sits with its own card inside one grid cell; NEGATIVE: the other cell is the bare card', async () => {
    serve((u) => {
      if (u.includes('/portfolio/holdings')) return { rows: ['AAA', 'BBB'].map((symbol) => ({ symbol, avg_cost: 100, quantity: 1, cost_basis: 100, current_price: 100, stop: null })) };
      const sym = /symbol=([A-Z]+)/.exec(u)?.[1];
      return u.includes('/chart-maps/support') && sym ? { tile: tile(sym, { ema_overlay: sym === 'AAA' ? [] : [line(21), line(50)] }), last_price: 100 } : {};
    });
    render(<MemoryRouter><HoldingsBoard days={130} /></MemoryRouter>);
    await svgs(2);
    const cells = [...document.querySelector('.cm-grid')!.children];
    expect(cells).toHaveLength(2);
    expect(notes()).toEqual([`EMA 21 and 50: ${HIST}`]);
    expect(cells.filter((c) => c.classList.contains('cm-fallen-card')).map((c) => c.textContent!.includes('AAA'))).toEqual([true]);
  });

  it('POTUS: the note sits in that name\'s tile; NEGATIVE: a name whose server never tried has none', async () => {
    const entry = (ticker: string) => ({ ticker, company: ticker, sector: 'x', categories: ['govt_investment'], disclosureBand: null, govtStake: null, notes: null, asOf: null, addedOn: null, is_new: false });
    serve((u) => {
      if (u.includes('/political/board')) {
        return { as_of: null, new_days: 14, entries: ['AAA', 'BBB'].map(entry), groups: { govt_investment: ['AAA', 'BBB'], govt_contractor: [], potus_family: [], inferred: [] }, candidates: [], watch: {} };
      }
      const sym = /symbol=([A-Z]+)/.exec(u)?.[1];
      return u.includes('/chart-maps/support') && sym ? { tile: tile(sym, sym === 'AAA' ? { ema_overlay: [line(21)] } : {}), last_price: 100 } : {};
    });
    render(<MemoryRouter><PotusBoard /></MemoryRouter>);
    await svgs(2);
    expect(screen.getByTestId('pb-tile-govt_investment-AAA').querySelector('.ema-note')!.textContent).toBe(`EMA 50: ${HIST}`);
    expect(screen.getByTestId('pb-tile-govt_investment-BBB').querySelector('.ema-note')).toBeNull();
  });
});
