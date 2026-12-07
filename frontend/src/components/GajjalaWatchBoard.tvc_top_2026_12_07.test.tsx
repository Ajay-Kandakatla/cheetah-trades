/* ⇄ The ONE TV | House switch in the 👀 Watch head (2026-12-07, spec tvdefault rev 2 §3.8 / §4.3, WP fe-mount).
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on the
 * top." · "Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it".
 * The REAL board over the 2026-11-15 Watch fixture (the GajjalaWatchBoard.test.tsx harness: fetch stubbed, fake timers),
 * wrapped in the page's TvcScopeContext; `./TvcChart` is a stub (the chart engine never loads). NEGATIVES: no rows → no
 * switch; no provider → no switch and every tile House; at the phone width the switch is still there and the head holds
 * no second one. */
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import { GGW_PHONE_MQ } from '../lib/gajjalaWatch';
import { TVC_CHART_KEY, TvcScopeContext, resetTvcStoreForTests, type TvcScopeValue } from '../lib/tvcStore';

vi.mock('./TvcChart', () => ({
  default: (p: any) => <div data-testid={`tvc-chart-${p.symbol}`}>{`${p.symbol} ${JSON.stringify(p.levels)}`}</div>,
}));

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const WATCH: TvcScopeValue = { on: true, watch: true, owner: false };
const NONE = 'none' as const;

function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; } };
}
function stubFetch(board: () => any) {
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    const q = url.split('?symbols=')[1];
    if (q != null) {
      const syms = decodeURIComponent(q).split(',');
      return { ok: true, json: async () => ({ ...board(), rows: board().rows.filter((r: any) => syms.includes(r.symbol)) }) } as unknown as Response;
    }
    return { ok: true, json: async () => board() } as unknown as Response;
  }));
}
function stubPhone(phone: boolean) {
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: phone && q === GGW_PHONE_MQ, media: q, addEventListener: () => {}, removeEventListener: () => {},
  }));
}
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
async function mount(scope: TvcScopeValue | typeof NONE = WATCH) {
  const board = <GajjalaWatchBoard />;
  const inner: ReactNode = scope === NONE ? board : <TvcScopeContext.Provider value={scope}>{board}</TvcScopeContext.Provider>;
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}>{inner}</MemoryRouter>);
  for (let i = 0; i < 3; i += 1) await flush();
  return r;
}
const tops = (c: ParentNode) => Array.from(c.querySelectorAll('[data-testid="tvc-top"]'));
const tilesOf = (c: ParentNode) => Array.from(c.querySelectorAll('.ggw-board .ggw-grid > .ggw-tile')) as HTMLElement[];
const tvTiles = (c: ParentNode) => tilesOf(c).filter((t) => t.querySelector('[data-testid^="tvc-wrap-"]'));
const houseTiles = (c: ParentNode) => tilesOf(c).filter((t) => t.querySelector('figure.ggw-frame'));

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('localStorage', memStorage());
  resetTvcStoreForTests();
  stubPhone(false);
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); });

describe('👀 Watch head — the ONE switch', () => {
  it('under {on, watch}: exactly ONE tvc-top, inside .ggw-head, after ggw-frames, kind ggw; every charted tile is TV', async () => {
    stubFetch(() => clone(fixture));
    const { container } = await mount();
    const t = tops(container);
    expect(t).toHaveLength(1);
    const head = container.querySelector('.ggw-head') as HTMLElement;
    expect(head.contains(t[0])).toBe(true);
    const frames = head.querySelector('[data-testid="ggw-frames"]') as HTMLElement;
    expect(frames).toBeTruthy();
    expect(frames.compareDocumentPosition(t[0]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(frames.contains(t[0])).toBe(false);
    expect(t[0].getAttribute('data-scope')).toBe('cards');
    expect((t[0].querySelector('[data-testid="tvc-top-tv"]') as HTMLElement).className).toBe('ggw-btn ggw-layout-btn tvc-top-btn is-on');
    expect(tvTiles(container).length).toBeGreaterThan(0);
    expect(houseTiles(container)).toHaveLength(0);
    expect(container.querySelector('[data-testid^="tvc-flip-"]')).toBeNull();
    expect(container.querySelectorAll('.ggw-tile [data-testid="tvc-top"]')).toHaveLength(0);
  });
  it('a click on House → every tile House (stored); back to TV → every tile TV', async () => {
    stubFetch(() => clone(fixture));
    const { container } = await mount();
    const nTv = tvTiles(container).length;
    expect(nTv).toBeGreaterThan(0);
    fireEvent.click(container.querySelector('[data-testid="tvc-top-house"]')!);
    expect(tvTiles(container)).toHaveLength(0);
    expect(houseTiles(container)).toHaveLength(nTv);
    expect(localStorage.getItem(TVC_CHART_KEY)).toBe('"house"');
    expect(tops(container)).toHaveLength(1);
    fireEvent.click(container.querySelector('[data-testid="tvc-top-tv"]')!);
    expect(tvTiles(container)).toHaveLength(nTv);
    expect(houseTiles(container)).toHaveLength(0);
  });
  it('NEGATIVE: no rows → no switch (the frames menu is not there either)', async () => {
    stubFetch(() => ({ ...clone(fixture), rows: [], symbols: [] }));
    const { container } = await mount();
    expect(container.querySelector('[data-testid="ggw-empty"]')).toBeTruthy();
    expect(tops(container)).toHaveLength(0);
    expect(container.querySelector('[data-testid="ggw-frames"]')).toBeNull();
  });
  it('NEGATIVE: no provider → no switch and every charted tile draws the House frames', async () => {
    stubFetch(() => clone(fixture));
    const { container } = await mount(NONE);
    expect(container.querySelector('[data-testid="ggw-frames"]')).toBeTruthy();
    expect(tops(container)).toHaveLength(0);
    expect(tvTiles(container)).toHaveLength(0);
    expect(houseTiles(container).length).toBeGreaterThan(0);
    expect(container.innerHTML).not.toContain('tvc-');
  });
  it('NEGATIVE: scope on false (another tab) → no switch, House tiles', async () => {
    stubFetch(() => clone(fixture));
    const { container } = await mount({ on: false, watch: true, owner: true });
    expect(tops(container)).toHaveLength(0);
    expect(tvTiles(container)).toHaveLength(0);
  });
  it('NEGATIVE: at the phone width the switch is still rendered and the head holds no second one', async () => {
    stubPhone(true);
    stubFetch(() => clone(fixture));
    const { container } = await mount();
    const head = container.querySelector('.ggw-head') as HTMLElement;
    expect(head.querySelectorAll('[data-testid="tvc-top"]')).toHaveLength(1);
    expect(tops(container)).toHaveLength(1);
  });
});
