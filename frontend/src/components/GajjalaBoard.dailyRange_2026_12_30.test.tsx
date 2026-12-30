/* ATR9 / ADR9 on the 🚩 board, its card view and the 👀 Watch board (2026-12-30, spec atr9-adr9 §3.6). The real boards over a
 * routed fetch stub. Synthetic bars only. */
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({ useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }) }));
vi.mock('./TvcChart', async () => {
  const { DailyRangeReadout } = await import('./DailyRange');
  return { default: (p: any) => <div data-testid={`tvc-chart-${p.symbol}`}><DailyRangeReadout /></div> };
});

import { DR_NOT_READ, drOk, drText } from '../test/drFace';
import golden from '../test/fixtures/daily_range.json';
import GajjalaBoard from './GajjalaBoard';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import { GGC_PATH, GGC_WATCH_LS } from '../lib/gajjalaCardView';
import { TvcScopeContext, resetTvcStoreForTests } from '../lib/tvcStore';
import { dailyRangeStore } from '../hooks/useDailyRange';

const G = golden as unknown as Record<string, any>;
const MIN: Record<string, number> = { '1m': 1, '5m': 5, '15m': 15 };
const two = (n: number) => String(n).padStart(2, '0');
const START = Date.UTC(2026, 11, 17, 9) / 1000;
const ends = (tf: string) => { const out: number[] = []; for (let e = 555; e <= 600; e += MIN[tf]) out.push(e); return out; };
/** 09:15 to 10:00 ET, END stamps; 14 / 12 before the open must never count. */
const tileOf = (tf: string): any => ({
  symbol: 'AAA', name: null, href: '', bands: [], lines: [], markers: [], curves: [], stats: [], why: '',
  bars: ends(tf).map((e) => ({ t: `2026-12-17 ${two(Math.floor(e / 60))}:${two(e % 60)}`, o: 12.9, h: e <= 570 ? 14 : e === 600 ? 13.1 : 13, l: e <= 570 ? 12 : e === 600 ? 12.6 : 12.8, c: 12.9, v: 1 })),
});
const frame = (tf: string) => ({ tf, label: `${MIN[tf]}-min`, tile: tileOf(tf),
  axis: { slots: 960 / MIN[tf], x: ends(tf).map((e) => (e - 240) / MIN[tf] - 1), shade: [], ticks: [], start_epoch: START, frame_min: MIN[tf], from_et: '04:00' } });
const frames = () => ['1m', '5m', '15m'].map(frame);
let block: any;
let tileTf: string | undefined;
const key = () => (block === undefined ? {} : { daily_range: block });
const boardPayload = (sub: string) => ({
  tab: 'gajjala', sub, sub_resolved_from: 'param', tf: '5m', subs: [{ key: sub, emoji: '🚩', label: 'Sub', count: 1 }],
  session: { date: '2026-12-17', label: 'today', tape: 'rth', badge: 'RTH', refresh_sec: 0 },
  pass: { as_of_et: '10:00 ET', stale: false, stale_after_sec: 900, warming: false }, counts: {}, awaiting: [], note: '', empty_note: '',
  tiles: [{ ...tileOf('5m'), ...(tileTf ? { tf: tileTf } : {}), href: '/sepa/AAA?tab=supply', gajjala: null, ...key() }],
});
const watchPayload = () => ({
  state: 'ok', title: 'Watch', session: '2026-12-17', is_today: true, in_window: true, refresh_sec: 0, symbols: ['AAA'], full: false,
  add_label: 'Add', remove_label: 'Remove', legend: [], pass: null, info: null,
  rows: [{ symbol: 'AAA', state: 'ok', text: null, from_session: null, as_of_et: '10:00', stale: false, rang: [], frames: frames(), ...key() }],
});
const fetchMock = vi.fn(async (url: string) => {
  const u = new URL(String(url), 'http://x');
  const ok = (b: any) => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(b)) });
  if (u.pathname.startsWith(`${GGC_PATH}/`)) return ok({ state: 'ok', symbol: 'AAA', session: '2026-12-17', is_today: true, in_window: true, as_of_et: '10:00', stale: false, text: null, frames: frames(), ...key() });
  if (/\/chart-maps\/gajjala$/.test(u.pathname)) return ok(boardPayload(u.searchParams.get('sub') || 'bull_flag'));
  if (u.pathname.endsWith('/gajjala-watch')) return ok(watchPayload());
  return ok({});
});
let kept: Map<string, string>;
beforeEach(() => {
  kept = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); } });
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class { addEventListener() {} close() {} });
  fetchMock.mockClear();
  block = G.ok;
  tileTf = '5m';
  resetTvcStoreForTests();
  dailyRangeStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); document.body.style.overflow = ''; });

const page = (ui: JSX.Element, tv: boolean) => render(
  <MemoryRouter initialEntries={['/chart-maps?tab=gajjala&sub=bull_flag']}>
    {tv ? <TvcScopeContext.Provider value={{ on: true, watch: true, owner: true }}>{ui}</TvcScopeContext.Provider> : ui}
  </MemoryRouter>);
const board = async (o: { small?: boolean; tv?: boolean } = {}) => {
  if (o.small) kept.set(GGC_WATCH_LS, '0');
  const r = page(<GajjalaBoard variant="gajjala" />, !!o.tv);
  await waitFor(() => expect(r.container.querySelector('.gg-board[data-state="loaded"]')).not.toBeNull());
  await waitFor(() => expect(r.container.querySelector(o.tv ? '[data-testid="tvc-chart-AAA"]' : '.gg-card svg.cm-svg')).not.toBeNull());
  return r;
};
const watch = async (tv = false) => {
  const r = page(<GajjalaWatchBoard />, tv);
  await waitFor(() => expect(r.container.querySelector('[data-testid="ggw-tile-AAA"]')).not.toBeNull());
  if (tv) await screen.findByTestId('tvc-chart-AAA');
  return r;
};
const TEXT = drOk('to 10:00 ET');

describe('🚩 small cards', () => {
  it('one line under the chart, from the card\'s own minute bars; a card with no frame of its own uses the board\'s', async () => {
    for (const tf of ['5m', undefined]) {
      tileTf = tf;
      const r = await board({ small: true });
      expect(drText(screen.getByTestId('daily-range-AAA')), String(tf)).toBe(TEXT);
      r.unmount();
    }
  });

  it('NEGATIVE: a frame that is not minutes shows no ratio', async () => {
    tileTf = '1d';
    await board({ small: true });
    expect(drText(screen.getByTestId('daily-range-AAA'))).toBe(DR_NOT_READ);
  });

  it('store down is amber; off, nothing', async () => {
    block = G.store_down;
    const r = await board({ small: true });
    expect(screen.getByTestId('daily-range-AAA').innerHTML).toContain('dr-warn');
    r.unmount();
    kept.set('cm.dailyRange.v1', '0');
    await board({ small: true });
    expect(screen.queryByTestId('daily-range-AAA')).toBeNull();
  });

  it('NEGATIVE: no block, or junk → the card of before; no request more', async () => {
    block = undefined;
    const a = await board({ small: true });
    const card = () => screen.getByTestId('gg-tile-AAA').innerHTML;
    const plain = card();
    /* the short-interest and analyst stores ask on a timer and remember for the whole file, so their requests can land in any render */
    const asked = () => fetchMock.mock.calls.map((c) => String(c[0])).filter((u) => !/\/(short-interest|analyst-targets)\//.test(u)).sort();
    const n = asked();
    expect(n.length).toBeGreaterThan(0);
    expect(plain).not.toMatch(/daily-range|dr-line/);
    a.unmount();
    block = { state: 'ok' };
    const b = await board({ small: true });
    expect(card()).toBe(plain);
    b.unmount();
    fetchMock.mockClear();
    block = G.ok;
    await board({ small: true });
    expect(asked()).toEqual(n);
    screen.getByTestId('daily-range-AAA').remove();
    expect(card()).toBe(plain);
  });
});

describe('🚩 the Watch layout and the card view', () => {
  it('House: the line, and the switch in both ▾ menus', async () => {
    await board();
    await waitFor(() => expect(drText(screen.getByTestId('daily-range-row-AAA'))).toBe(TEXT));
    fireEvent.click(screen.getByTestId('ggc-frames-btn'));
    const n = fetchMock.mock.calls.length;
    fireEvent.click(screen.getByTestId('ggc-frames-dailyrange'));
    expect(screen.queryByTestId('daily-range-row-AAA')).toBeNull();
    fireEvent.click(screen.getByTestId('ggc-frames-dailyrange'));
    expect(fetchMock.mock.calls.length).toBe(n);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AAA'));
    await waitFor(() => expect(screen.getAllByTestId('daily-range-row-AAA')).toHaveLength(2));
    fireEvent.click(await screen.findByTestId('ggc-sframes-btn'));
    fireEvent.click(await screen.findByTestId('ggc-sframes-dailyrange'));
    expect(screen.queryByTestId('daily-range-row-AAA')).toBeNull();
  });

  it('TV: the chart\'s readout; NEGATIVE: no House menu row beside it', async () => {
    await board({ tv: true });
    expect(drText((await screen.findByTestId('daily-range-readout')))).toBe(TEXT);
    fireEvent.click(await screen.findByTestId('ggc-frames-btn'));
    expect(screen.getByTestId('ggc-frames-volavg')).toBeTruthy();
    expect(screen.queryByTestId('ggc-frames-dailyrange')).toBeNull();
  });

  it('NEGATIVE: no block → no menu row', async () => {
    block = undefined;
    await board();
    fireEvent.click(await screen.findByTestId('ggc-frames-btn'));
    expect(screen.queryByTestId('ggc-frames-dailyrange')).toBeNull();
    expect(document.body.innerHTML).not.toMatch(/daily-range|dr-line/);
  });
});

describe('👀 the Watch board', () => {
  it('House: the line and the switch, on the board and expanded', async () => {
    await watch();
    expect(drText(screen.getByTestId('daily-range-row-AAA'))).toBe(TEXT);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AAA'));
    fireEvent.click(await screen.findByTestId('ggw-sframes-btn'));
    fireEvent.click(screen.getByTestId('ggw-sframes-dailyrange'));
    expect(screen.queryByTestId('daily-range-row-AAA')).toBeNull();
    expect(kept.get('cm.dailyRange.v1')).toBe('0');
    fireEvent.click(screen.getByTestId('ggw-frames-btn'));
    fireEvent.click(screen.getByTestId('ggw-frames-dailyrange'));
    expect(screen.getAllByTestId('daily-range-row-AAA')).toHaveLength(2);
  });

  it('TV: the readout, no menu row; NEGATIVE: no block → nothing', async () => {
    const r = await watch(true);
    expect(drText((await screen.findByTestId('daily-range-readout')))).toBe(TEXT);
    fireEvent.click(screen.getByTestId('ggw-frames-btn'));
    expect(screen.queryByTestId('ggw-frames-dailyrange')).toBeNull();
    /* expanded, the menu reads "Chart options": no frame ticks, the switch is there and works */
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AAA'));
    const btn = await screen.findByTestId('ggw-sframes-btn');
    expect(btn.textContent).toBe('Chart options ▾');
    fireEvent.click(btn);
    expect(screen.queryByTestId('ggw-sframes-5m')).toBeNull();
    fireEvent.click(screen.getByTestId('ggw-sframes-dailyrange'));
    expect(screen.queryByTestId('daily-range-readout')).toBeNull();
    fireEvent.click(screen.getByTestId('ggw-sframes-dailyrange'));
    r.unmount();
    block = undefined;
    await watch();
    fireEvent.click(screen.getByTestId('ggw-frames-btn'));
    expect(screen.queryByTestId('ggw-frames-dailyrange')).toBeNull();
    expect(document.body.innerHTML).not.toMatch(/daily-range|dr-line/);
  });
});
