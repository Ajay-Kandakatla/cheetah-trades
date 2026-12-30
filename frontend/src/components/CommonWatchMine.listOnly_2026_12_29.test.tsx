/* Ajay's Watch List: ✕ is list only, and there is no order book on this page (2026-12-29). The store, the button, the section
 * and the chart box are real; a small server holds his list and the scanner's dismiss list. The depth hook is a spy. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const S = vi.hoisted(() => ({ depth: vi.fn() }));
vi.mock('../hooks/useDepthBook', async (orig) => {
  const real = await orig<typeof import('../hooks/useDepthBook')>();
  return { ...real, useDepthBook: (sym: string | null, last: number | null) => { S.depth(sym); return real.useDepthBook(sym, last); } };
});
vi.mock('./PatternChart', () => ({ PATTERN_CHART_VIEW_W: 620, PatternChart: () => <div data-testid="pc" /> }));
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
import { CommonWatchMine } from './CommonWatchMine';
import { CommonWatchRich, CwRichProvider } from './CommonWatchRich';
import { GgWatchButton } from './GgWatchButton';
import { CW_MINE_PATH, CW_MINE_TITLE } from '../lib/cwMine';
import { resetCwWatchTiles } from '../lib/cwWatchTiles';
import { GGW_LIST_PATH, GGW_SAVE_FAILED, resetGgwList } from '../lib/ggWatchList';

let his: string[];                                            // the server's list, oldest first
let dismissed: string[];                                      // what the old route also tells the scanner
let asked: string[];
let fail: null | (() => unknown);
const streams = vi.fn();
const ok = (body: unknown) => ({ ok: true, status: 200, json: async () => body });
const bars = Array.from({ length: 3 }, (_, i) => ({ t: `2026-12-29 10:0${i}`, o: 10, h: 11, l: 9, c: 10 + i, v: 5 }));
const AXIS = { slots: 10, x: [0, 1, 2], shade: [], ticks: [], start_epoch: 1000, frame_min: 5, from_et: '04:00' };

function server(u: string, init?: RequestInit): unknown {
  const path = decodeURIComponent(u.replace(/^.*(?=\/chart-maps|\/orderflow)/, '')), method = init?.method ?? 'GET';
  asked.push(`${method} ${path}`);
  if (path === CW_MINE_PATH) {
    return ok({
      state: 'ok', title: CW_MINE_TITLE, count: his.length, max: 18, rows: [...his].reverse().map((symbol) => ({ symbol, added_at: null })),
      words: { empty: 'No names yet.', remove_label: '✕', remove_title: 'served title', chart_label: 'Chart', info: [] },
    });
  }
  if (path === GGW_LIST_PATH) {
    return ok({ state: 'ok', symbols: [...his], max: 18, full: false, full_text: null, labels: { add: '➕ Watch', remove: '➖ Watch', add_title: 'Add {sym}', remove_title: 'Take {sym} off' } });
  }
  if (path.startsWith('/chart-maps/gajjala-watch?symbols=')) {
    return ok({ state: 'ok', rows: his.map((symbol) => ({ symbol, state: 'ok', from_session: null, as_of_et: '10:05 ET', stale: false, frames: [{ tf: '5m', label: '5m', axis: AXIS, tile: { symbol, bars } }] })) });
  }
  if (fail) return fail();
  const symbol = path.slice(path.lastIndexOf('/') + 1), old = path.startsWith(`${GGW_LIST_PATH}/`);
  his = his.filter((s) => s !== symbol);
  if (method === 'POST') his = [...his, symbol];
  else if (old) dismissed.push(symbol);
  return ok({ state: method === 'POST' ? 'added' : 'removed', symbols: [...his], symbol, text: 'done' });
}

beforeEach(() => {
  his = ['CRMX', 'CRML', 'OMH']; dismissed = []; asked = []; fail = null;
  S.depth.mockClear(); streams.mockClear();
  resetGgwList(); resetCwWatchTiles();
  vi.useFakeTimers();
  vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {}, removeItem: () => {} });
  vi.stubGlobal('fetch', vi.fn(async (u: string, init?: RequestInit) => server(String(u), init)));
  vi.stubGlobal('EventSource', class { constructor(url: string) { streams(url); } addEventListener() {} close() {} });
});
afterEach(() => { cleanup(); resetGgwList(); resetCwWatchTiles(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const flush = async () => { for (let i = 0; i < 6; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); }); };
const names = () => screen.queryAllByTestId(/^cw-mine-row-/).map((e) => e.dataset.testid!.replace('cw-mine-row-', ''));
const writes = () => asked.filter((a) => !a.startsWith('GET '));
const x = (s: string) => screen.getByTestId(`cw-mine-remove-${s}`);
const page = (
  <MemoryRouter><CwRichProvider>
    <CommonWatchMine tick="t" renderChart={(symbol, stamp) => <CommonWatchRich source="mine" symbol={symbol} stamp={stamp} />} />
  </CwRichProvider></MemoryRouter>
);
async function open() { const r = render(page); await flush(); return r; }

describe('✕ takes the name off his list only', () => {
  it('asks the list-only path once, never the old route, and the scanner is told nothing', async () => {
    await open();
    expect(names()).toEqual(['OMH', 'CRML', 'CRMX']);
    fireEvent.click(x('OMH'));
    await flush();
    expect(writes()).toEqual([`DELETE ${CW_MINE_PATH}/OMH`]);
    expect(names()).toEqual(['CRML', 'CRMX']);
    expect(dismissed).toEqual([]);
  });
  it('says so on its title and its label', async () => {
    await open();
    expect([x('OMH').title, x('OMH').getAttribute('aria-label')]).toEqual(['Take OMH off your list only', 'Take OMH off your list only']);
  });
  it('NEGATIVE: CRML off leaves CRMX', async () => {
    await open();
    fireEvent.click(x('CRML'));
    await flush();
    expect(names()).toEqual(['OMH', 'CRMX']);
    expect(his).toEqual(['CRMX', 'OMH']);
  });
  it('stays off: a focus read and a hard refresh both show the name gone', async () => {
    const r = await open();
    fireEvent.click(x('OMH'));
    await flush();
    asked = [];
    act(() => { window.dispatchEvent(new Event('focus')); });
    await flush();
    expect(asked).toContain(`GET ${GGW_LIST_PATH}`);
    expect(names()).toEqual(['CRML', 'CRMX']);
    r.unmount(); resetGgwList();
    await open();
    expect(names()).toEqual(['CRML', 'CRMX']);
  });
  it.each<[string, () => unknown, string]>([
    ['the network', () => Promise.reject(new Error('down')), GGW_SAVE_FAILED],
    ['HTTP 500', () => ({ ok: false, status: 500, json: async () => ({}) }), GGW_SAVE_FAILED],
    ['no object', () => ok(null), GGW_SAVE_FAILED],
    ['a served error', () => ok({ state: 'error', symbols: [], symbol: 'OMH', text: 'served words' }), 'served words'],
  ])('NEGATIVE: %s: the row stays and says the sentence; the next tap works', async (_n, bad, words) => {
    await open();
    fail = bad;
    fireEvent.click(x('OMH'));
    await flush();
    expect(names()).toEqual(['OMH', 'CRML', 'CRMX']);
    expect(screen.getByTestId('cw-mine-msg-OMH')).toHaveTextContent(words);
    expect(x('OMH')).toBeEnabled();
    fail = null;
    fireEvent.click(x('OMH'));
    await flush();
    expect(names()).toEqual(['CRML', 'CRMX']);
  });
  it('NEGATIVE: ➕ / ➖ on a card still asks the old route, and its ➖ still tells the scanner', async () => {
    render(<GgWatchButton symbol="AMD" />);
    await open();
    for (const n of ['➕ Watch', '➖ Watch']) {
      expect(screen.getByTestId('ggw-card-btn-AMD')).toHaveTextContent(n);
      fireEvent.click(screen.getByTestId('ggw-card-btn-AMD'));
      await flush();
    }
    expect(writes()).toEqual([`POST ${GGW_LIST_PATH}/AMD`, `DELETE ${GGW_LIST_PATH}/AMD`]);
    expect(dismissed).toEqual(['AMD']);
  });
});

describe('no order book on this page', () => {
  it('NEGATIVE: opening the in-row box draws the chart, with no 📖, no depth request, no stream and no depth hook', async () => {
    await open();
    fireEvent.click(screen.getByTestId('cw-mine-open-OMH'));
    await flush();
    const box: Any = screen.getByTestId('cw-rich-mine-OMH');
    expect(screen.getByTestId('pc')).toBeTruthy();
    expect(box.querySelector('.depth-btn, .depth-panel')).toBeNull();
    expect(document.body.textContent).not.toContain('📖');
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    expect(asked.filter((a) => /depth/i.test(a))).toEqual([]);
    expect(streams).not.toHaveBeenCalled();
    expect(S.depth).not.toHaveBeenCalled();
  });
});
