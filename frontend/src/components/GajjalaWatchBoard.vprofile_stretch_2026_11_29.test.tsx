/* 📐 👀 Gajjala's Watch — "stretch to fit" on the REAL board and its ⤢ (2026-11-29). Ajay picked it on HIS CALL #8 (D5):
 * while 📊 is on the chart's price scale widens to the profile's whole range, so every row and the POC are on the chart.
 * The REAL board over the real 2026-11-23 payload, ZONE carrying a runner-shaped profile (rows far under AND over its
 * 5-min candles). The ⤢ (GgwStretch, the same Frame → PatternChart path) behaves exactly like the tile: every row drawn,
 * no ▲ / ▼, the POC line. NEGATIVE: unticking 📊 puts the tile's and the ⤢'s candles back byte-for-byte on the payload
 * that never carried a profile. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import { GGW_LIVE_PATH, GGW_PATH, GGW_TAB } from '../lib/gajjalaWatch';
import { GGW_VPROFILE_KEY } from '../lib/ggwVProfile';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));

import GajjalaWatchBoard from './GajjalaWatchBoard';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const r4 = (x: number) => Math.round(x * 10000) / 10000;
/** ZONE's runner profile: 40 rows from 80% of its 5-min candle range under the lowest low to 30% over the highest high. */
function runnerVp(row: any): any {
  const bars = row.frames.find((f: any) => f.tf === '5m').tile.bars;
  const lo0 = Math.min(...bars.map((b: any) => b.l));
  const hi0 = Math.max(...bars.map((b: any) => b.h));
  const lo = lo0 - 0.8 * (hi0 - lo0);
  const hi = hi0 + 0.3 * (hi0 - lo0);
  const n = 40;
  const step = (hi - lo) / n;
  const rows = Array.from({ length: n }, (_, i) => [r4(lo + i * step), i < n - 1 ? r4(lo + (i + 1) * step) : r4(hi),
    800 + ((i * 7) % 5) * 400, 700 + ((i * 3) % 4) * 350]);
  rows[5][2] = 9000;
  const mid = (i: number) => r4(lo + (i + 0.5) * step);
  return {
    rows, poc_i: 5, val_i: 2, vah_i: 20, poc: mid(5), val: mid(2), vah: mid(20), lo: r4(lo), hi: r4(hi),
    buy: 1, sell: 1, delta: 0, bars: 1194, from_et: '2026-11-19 09:30', to_et: '2026-11-20 10:59',
    prev_session: '2026-11-19', prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '11:00', stale: false,
    title: 'SERVED TITLE', row_text: '{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}', poc_text: 'POC SERVED',
    off_text: { above: '▲ {pct}% above', below: '▼ {pct}% below' },
  };
}
const withVp = () => { const b = clone(fixture as any); const z = b.rows.find((r: any) => r.symbol === 'ZONE'); z.vprofile = runnerVp(z); return b; };
function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
const res = (body: unknown) => ({ ok: true, json: async () => body }) as unknown as Response;
function stubAll(board: () => any) {
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    if ((init?.method || 'GET').toUpperCase() === 'POST' && url.endsWith(GGW_LIVE_PATH)) {
      return res({ state: 'ok', stream: { on: true, word: null, state: 'live' }, tab: GGW_TAB, symbols: [] });
    }
    return res(url.includes(GGW_PATH) ? clone(board()) : {});
  }));
}
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
async function mount() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /></MemoryRouter>);
  for (let i = 0; i < 4; i += 1) await flush();
  return r;
}
const stretch = () => document.querySelector('[data-testid="ggw-stretch"]') as HTMLElement | null;
const tileSvg = (c: ParentNode) => c.querySelector('[data-testid="ggw-frame-ZONE-5m"] svg') as SVGElement;
const candleYs = (svg: Element) => Array.from(svg.querySelectorAll('g'))
  .filter((g) => !g.closest('.ggw-vp') && g.children.length === 2 && g.children[0].tagName.toLowerCase() === 'line'
    && g.children[1].tagName.toLowerCase() === 'rect')
  .map((g) => [g.children[0].getAttribute('y1'), g.children[0].getAttribute('y2'), g.children[1].getAttribute('y'),
    g.children[1].getAttribute('height')].join(','));
function allOn(svg: Element) {
  expect(svg.querySelectorAll('.ggw-vp g[data-vp-row]')).toHaveLength(40);
  expect(svg.querySelector('[data-vp-off]')).toBeNull();
  expect(svg.querySelector('line[data-vp-poc-line]')).not.toBeNull();
}
async function openStretch() {
  fireEvent.click(screen.getByTestId('ggw-stretch-btn-ZONE'));
  await flush();
  const s = stretch()!;
  expect(s).not.toBeNull();
  return s.querySelector('svg')!;
}

const origScroll = (Element.prototype as any).scrollIntoView;
beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('localStorage', memStorage());
  (Element.prototype as any).scrollIntoView = function () {};
  vi.spyOn(window, 'scrollBy').mockImplementation(() => {});
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  (Element.prototype as any).scrollIntoView = origScroll;
  document.body.style.overflow = '';
});

describe('📐 stretch to fit on the 👀 Watch board and ⤢ (his pick 2026-11-29)', { timeout: 30000 }, () => {
  it('the tile and the ⤢ both draw every row, the POC line and no ▲ / ▼', async () => {
    stubAll(withVp);
    const { container } = await mount();
    allOn(tileSvg(container));
    allOn(await openStretch());
  });
  it("NEGATIVE 📊 unticked → the tile's and the ⤢'s candles are byte-identical to a payload with no profile", async () => {
    stubAll(() => clone(fixture as any));
    const plain = await mount();
    const tileA = candleYs(tileSvg(plain.container));
    const stretchA = candleYs(await openStretch());
    cleanup();
    stubAll(withVp);
    const on = await mount();
    expect(candleYs(tileSvg(on.container))).not.toEqual(tileA);
    cleanup();
    localStorage.setItem(GGW_VPROFILE_KEY, '0');
    const off = await mount();
    expect(off.container.querySelector('[data-testid="ggw-vp"]')).toBeNull();
    expect(candleYs(tileSvg(off.container))).toEqual(tileA);
    expect(candleYs(await openStretch())).toEqual(stretchA);
  });
});
