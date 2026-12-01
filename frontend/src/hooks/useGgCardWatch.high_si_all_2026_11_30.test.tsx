import { act, render, renderHook, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GGC_PATH, GGC_STRETCH_ORDER, GGC_LAYOUT_KEY } from '../lib/gajjalaCardView';
import { GGW_NEAR_MARGIN } from '../lib/ggwScroll';
import type { GgTile } from '../lib/gajjala';

/* 🩳 2026-11-30 (spec sisort §3.2 / §4 WP fe-all, test 2) — Ajay, verbatim: "Can you show all cards on SI tab please by
 * deafult no filter view for # of cards..".
 * The REAL hook over a fake `fetch` (the useGgCardWatch.test.tsx harness). jsdom has no IntersectionObserver → the All
 * near gate fails open (every barred card is asked for). A tiny Probe draws the hook's grid (`.gg-card > .ggw-tile#ggw-SYM`)
 * for the cases that install an IntersectionObserver stub. NEGATIVES: every other sub, an absent sub, the phone on
 * another sub, a paged pick — none offer All, none build an observer. Display only, UNMEASURED. */

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => undefined }));

import { useGgCardWatch, type GgCardWatch } from './useGgCardWatch';

function payload(sym: string) {
  return {
    state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames: GGC_STRETCH_ORDER.map((tf) => ({ tf, label: tf, tile: { symbol: sym, bars: [] }, axis: null })),
  };
}
const SYMS = ['SYM1', 'SYM2', 'SYM3', 'SYM4', 'SYM5', 'SYM6'];
function card(sym: string): GgTile {
  return {
    symbol: sym, href: `/sepa/${sym}`, bars: [{ t: '2026-11-13 10:30', o: 1, h: 1, l: 1, c: 1, v: 1 }], stats: [], why: '',
    tf: '5m', lines: [], bands: [], markers: [], gajjala: { plan_text: `plan of ${sym}` },
  } as unknown as GgTile;
}
const cards = (syms = SYMS) => syms.map(card);

const fetchMock = vi.fn(async (url: string) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const sym = decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1));
    return { ok: true, status: 200, json: async () => payload(sym) };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});
const gets = () => fetchMock.mock.calls.map(([u]) => String(u)).filter((u) => u.includes(GGC_PATH + '/'))
  .map((u) => decodeURIComponent(u.split(GGC_PATH + '/')[1]));
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

function mem(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    m,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(),
  };
}
const phoneMM = () => vi.stubGlobal('matchMedia', (q: string) => ({
  matches: q.includes('max-width: 640px'), media: q, addEventListener: () => {}, removeEventListener: () => {},
  addListener: () => {}, removeListener: () => {}, onchange: null, dispatchEvent: () => false,
}));

/** A controllable IntersectionObserver: records every construction, its options and its targets. */
class IOStub {
  static all: IOStub[] = [];
  cb: (entries: any[]) => void;
  opts: any;
  targets: Element[] = [];
  disconnected = false;
  constructor(cb: (entries: any[]) => void, opts: any) { this.cb = cb; this.opts = opts; IOStub.all.push(this); }
  observe(t: Element) { this.targets.push(t); }
  unobserve() {}
  disconnect() { this.disconnected = true; }
  takeRecords() { return []; }
}

type P = {
  tiles: GgTile[]; vkey: string; boardSeq: number; focus: string | null; stretched: boolean; enabled: boolean;
  sub?: string | null;
};
const base = (over: Partial<P> = {}): P => ({
  tiles: cards(), vkey: 'gajjala', boardSeq: 1, focus: null, stretched: false, enabled: true, sub: 'high_si', ...over,
});
const hook = (p: P = base()) => renderHook((props: P) => useGgCardWatch(props), { initialProps: p });

/** The hook + its own grid, drawn the way GajjalaBoard draws the barred cards. */
const box: { cw: GgCardWatch | null } = { cw: null };
function Probe(p: P) {
  const cw = useGgCardWatch(p);
  box.cw = cw;
  return (
    <div ref={cw.gridRef} data-testid="grid">
      {p.tiles.map((t) => (
        <div key={t.symbol} className="gg-card"><section className="ggw-tile" id={`ggw-${t.symbol}`} /></div>
      ))}
    </div>
  );
}

let store = mem();
beforeEach(() => {
  fetchMock.mockClear();
  IOStub.all = [];
  box.cw = null;
  store = mem({ 'gg-card-watch': '1' });
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', store);
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('🩳 All — the default on high_si', () => {
  it('nothing stored → all, offered, every name shown, not paged, 1 page, a GET for every barred card (no IO → fail-open)', async () => {
    const h = hook();
    const cw = h.result.current;
    expect(cw.all).toBe(true);
    expect(cw.allOffered).toBe(true);
    expect(cw.layout).toBe(9);
    expect(cw.paged).toBe(false);
    expect(cw.pages).toBe(1);
    expect(cw.page).toBe(0);
    for (const s of SYMS) expect(cw.shown(s)).toBe(true);
    await waitFor(() => expect(gets()).toEqual(SYMS));
  });

  it('a card without bars is never asked for, even in All', async () => {
    const tiles = cards();
    (tiles[2] as any).bars = [];
    hook(base({ tiles }));
    await waitFor(() => expect(gets()).toHaveLength(5));
    expect(gets()).not.toContain('SYM3');
  });

  it('← → move nothing in All', async () => {
    const h = hook();
    await flush();
    act(() => { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' })); });
    expect(h.result.current.page).toBe(0);
    for (const s of SYMS) expect(h.result.current.shown(s)).toBe(true);
  });

  it('T4: a stale pick from another sub sharing a name is ignored in All', async () => {
    const h = hook(base({ sub: 'bull_flag' }));
    act(() => h.result.current.togglePick('SYM5'));
    expect(h.result.current.usePick).toBe(true);
    h.rerender(base({ sub: 'high_si' }));
    expect(h.result.current.all).toBe(true);
    expect(h.result.current.usePick).toBe(false);
    expect(h.result.current.pick).toBeNull();
    for (const s of SYMS) expect(h.result.current.shown(s)).toBe(true);
  });

  it('?focus= in All → the focused card shown with every other, no pick', async () => {
    const h = hook(base({ focus: 'SYM5' }));
    await flush();
    expect(h.result.current.all).toBe(true);
    expect(h.result.current.pick).toBeNull();
    for (const s of SYMS) expect(h.result.current.shown(s)).toBe(true);
  });

  it('the phone on high_si → All too (every card, nothing paged)', async () => {
    phoneMM();
    const h = hook();
    await flush();
    expect(h.result.current.phone).toBe(true);
    expect(h.result.current.all).toBe(true);
    expect(h.result.current.paged).toBe(false);
    for (const s of SYMS) expect(h.result.current.shown(s)).toBe(true);
  });
});

describe('🩳 the sub\'s own pick', () => {
  it('setLayout(4) → 4 per page, saved under ggc.layout.high_si, ggc.layout untouched; a re-mount reads 4; setAll → All, stored', async () => {
    const h = hook();
    act(() => h.result.current.setLayout(4));
    expect(h.result.current.all).toBe(false);
    expect(h.result.current.layout).toBe(4);
    expect(h.result.current.paged).toBe(true);
    expect(h.result.current.pages).toBe(2);
    expect(h.result.current.page).toBe(0);
    expect(SYMS.filter((s) => h.result.current.shown(s))).toEqual(['SYM1', 'SYM2', 'SYM3', 'SYM4']);
    expect(store.m.get('ggc.layout.high_si')).toBe('4');
    expect(store.m.has(GGC_LAYOUT_KEY)).toBe(false);
    h.unmount();
    const h2 = hook();
    expect(h2.result.current.all).toBe(false);
    expect(h2.result.current.layout).toBe(4);
    act(() => h2.result.current.goPage(1));
    expect(h2.result.current.page).toBe(1);
    act(() => h2.result.current.setAll!());
    expect(h2.result.current.all).toBe(true);
    expect(h2.result.current.page).toBe(0);
    expect(store.m.get('ggc.layout.high_si')).toBe('all');
    expect(store.m.has(GGC_LAYOUT_KEY)).toBe(false);
  });

  it('NEGATIVE: a shared ggc.layout = 1 does not narrow high_si', () => {
    store.m.set(GGC_LAYOUT_KEY, '1');
    const h = hook();
    expect(h.result.current.all).toBe(true);
    for (const s of SYMS) expect(h.result.current.shown(s)).toBe(true);
  });
});

describe('🩳 NEGATIVES — every other sub is today', () => {
  it('bull_flag with ggc.layout = 1 → 1 per page, All not offered, setAll a no-op, no IO constructed', async () => {
    store.m.set(GGC_LAYOUT_KEY, '1');
    vi.stubGlobal('IntersectionObserver', IOStub);
    const tiles = cards();
    const r = render(<Probe {...base({ sub: 'bull_flag', tiles })} />);
    await flush();
    const cw = box.cw!;
    expect(cw.allOffered).toBe(false);
    expect(cw.all).toBe(false);
    expect(cw.layout).toBe(1);
    expect(cw.pages).toBe(6);
    expect(SYMS.filter((s) => cw.shown(s))).toEqual(['SYM1']);
    act(() => cw.setAll!());
    expect(box.cw!.all).toBe(false);
    expect(store.m.has('ggc.layout.bull_flag')).toBe(false);
    expect(IOStub.all).toHaveLength(0);
    await waitFor(() => expect(gets()).toEqual(['SYM1']));
    r.unmount();
  });

  it('sub absent / null → exactly today (the shared pick, default 2), All not offered', () => {
    for (const sub of [undefined, null]) {
      const h = hook(base({ sub }));
      expect(h.result.current.allOffered).toBe(false);
      expect(h.result.current.all).toBe(false);
      expect(h.result.current.layout).toBe(2);
      expect(h.result.current.paged).toBe(true);
      h.unmount();
    }
  });

  it('the phone on bull_flag → 1 per page', () => {
    phoneMM();
    const h = hook(base({ sub: 'bull_flag' }));
    expect(h.result.current.all).toBe(false);
    expect(h.result.current.pages).toBe(6);
    expect(SYMS.filter((s) => h.result.current.shown(s))).toEqual(['SYM1']);
  });
});

describe('🩳 [C2] the near gate (IntersectionObserver stub)', () => {
  it('All: ONE observer on the ggw-SYM tiles with the Watch\'s margin; 0 GETs until it answers, then only the near ones', async () => {
    vi.stubGlobal('IntersectionObserver', IOStub);
    render(<Probe {...base()} />);
    await flush();
    expect(IOStub.all).toHaveLength(1);
    const io = IOStub.all[0];
    expect(io.opts.rootMargin).toBe(GGW_NEAR_MARGIN);
    expect(io.targets.map((t) => t.id)).toEqual(SYMS.map((s) => `ggw-${s}`));
    expect(gets()).toEqual([]);
    act(() => io.cb(io.targets.slice(0, 2).map((target) => ({ target, isIntersecting: true }))));
    await waitFor(() => expect(gets()).toEqual(['SYM1', 'SYM2']));
  });

  it('NEGATIVE: a paged pick (4) on high_si builds no observer and asks as today', async () => {
    vi.stubGlobal('IntersectionObserver', IOStub);
    store.m.set('ggc.layout.high_si', '4');
    render(<Probe {...base()} />);
    await waitFor(() => expect(gets()).toEqual(['SYM1', 'SYM2', 'SYM3', 'SYM4']));
    expect(IOStub.all).toHaveLength(0);
  });

  it('switching All → 4 disconnects the observer', async () => {
    vi.stubGlobal('IntersectionObserver', IOStub);
    render(<Probe {...base()} />);
    await flush();
    expect(IOStub.all).toHaveLength(1);
    act(() => box.cw!.setLayout(4));
    await flush();
    expect(IOStub.all[0].disconnected).toBe(true);
    expect(IOStub.all).toHaveLength(1);
  });
});
