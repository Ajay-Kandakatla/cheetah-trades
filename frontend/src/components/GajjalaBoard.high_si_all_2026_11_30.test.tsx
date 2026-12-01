import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import { GGC_PATH, GGC_STRETCH_ORDER, GGC_LAYOUT_KEY } from '../lib/gajjalaCardView';
import { GGW_NEAR_MARGIN } from '../lib/ggwScroll';

/* 🩳 2026-11-30 (spec sisort §3.2 / §4 WP fe-all, test 4) — Ajay, verbatim: "Can you show all cards on SI tab please by
 * deafult no filter view for # of cards.." and "Also sort them my percentage gain in a day or over night the most gained
 * one currently in the day..".
 *
 * The REAL board (the GajjalaBoard.card_watch.test.tsx harness): 🩳 opens on All — every card in one grid, no pager, the
 * served order drawn as is (the server ranks; the FE never sorts), the served % on each card. The near gate [C2] is driven
 * by a controllable IntersectionObserver stub: no frames GET until it answers, then only the cards in / near the window,
 * once per symbol per landed board read. The 18 names + % are his 11-30 ~21:50 ET board (spec §1.3) in the expected
 * served order; the cards are CLONES of the frozen 2026-10-13 hand fixture (never edited).
 * NEGATIVES: every other sub and 🧪 Audited keep today's paging with the shared pick; a paged pick on 🩳 builds no
 * observer; the phone shows every card with no pick and no pager; null / NaN % prints no chip and never "NaN".
 * Display only, UNMEASURED — the order makes no claim that the top gainer is a better trade. */

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => undefined }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('../lib/ggwFrames', async (orig) => (await import('../test/ggcFramesLegacy')).ggcFramesLegacy(orig));
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  return {
    ...m,
    PatternChart: (props: any) => (props.chartOnly
      ? <div data-testid="frame-chart" data-bars={props.tile.bars.length} />
      : <div data-testid={`chart-${props.tile.symbol}`} />),
  };
});
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));

import GajjalaBoard from './GajjalaBoard';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const HAND: Record<string, any> = (hand as any).boards;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

/* his 11-30 board in the expected served order (spec §1.3: 🔒 first, gain inside, then 🚫 last) */
const SERVED: Array<[string, number | null]> = [
  ['GOVX', 3.9], ['HCAI', 47.5], ['CABO', 41.5], ['ARQQ', 17.8], ['BNAI', 10.4], ['AEHL', -3.1], ['GYGY', -9.1],
  ['SEAT', -11.7], ['NCPL', -14.8], ['WHLR', -25.5], ['ALGS', -29.0],
  ['MEDS', -3.8], ['RETO', 93.4], ['MNDR', 38.1], ['JZ', 9.7], ['TWG', -10.8], ['ZNB', -11.0], ['DKI', -11.2],
];
const NAMES = SERVED.map(([s]) => s);

function siBoard(sub = 'high_si', pct: Record<string, unknown> = {}): any {
  const b = clone(HAND.bull_flag);
  b.sub = sub;
  b.tiles = SERVED.map(([s, p], i) => {
    const t = clone(HAND.bull_flag.tiles[i % HAND.bull_flag.tiles.length]);
    t.symbol = s;
    t.href = `/sepa/${s}?tab=supply`;
    t.gajjala.chips = { ...t.gajjala.chips, change_pct: s in pct ? pct[s] : p };
    return t;
  });
  return b;
}

function payload(sym: string) {
  return {
    state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames: GGC_STRETCH_ORDER.map((tf) => ({ tf, label: tf, tile: { symbol: sym, bars: [] }, axis: null })),
  };
}

let boardFor: (sub: string, path: string) => any = (sub) => siBoard(sub);
const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const sym = decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1));
    return { ok: true, status: 200, json: async () => payload(sym) };
  }
  if (u.pathname.endsWith('/scan')) return { ok: true, status: 200, json: async () => ({ state: 'closed', latest_at: null, text: 'served closed line' }) };
  if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) {
    return { ok: true, status: 200, json: async () => boardFor(u.searchParams.get('sub') || 'bull_flag', u.pathname) };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});
const framesSyms = () => fetchMock.mock.calls.map(([u]) => String(u)).filter((u) => u.includes(GGC_PATH + '/'))
  .map((u) => decodeURIComponent(u.split(GGC_PATH + '/')[1]));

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

/** A controllable IntersectionObserver: records each construction, its options and targets. */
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
  /** report these names in (true) / out (false) of the near window */
  report(syms: string[], on: boolean) {
    const entries = this.targets.filter((t) => syms.includes(t.id.slice('ggw-'.length))).map((target) => ({ target, isIntersecting: on }));
    act(() => { this.cb(entries); });
  }
}
/** The near-gate observers (the ones watching card tiles). */
const nearIos = () => IOStub.all.filter((io) => io.targets.some((t) => (t.id || '').startsWith('ggw-')));

type V = 'gajjala' | 'gajjala_audited';
async function mount(opts: { variant?: V; sub?: string } = {}) {
  const tab = opts.variant ?? 'gajjala';
  const r = render(
    <MemoryRouter initialEntries={[`/chart-maps?tab=${tab}&sub=${opts.sub ?? 'high_si'}`]}>
      {opts.variant ? <GajjalaBoard variant={opts.variant} /> : <GajjalaBoard />}
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  await waitFor(() => expect(screen.getByTestId('gg-cardwatch')).toBeTruthy());
  return r;
}
const card = (sym: string) => screen.getByTestId(`gg-tile-${sym}`);
const allCards = (c: HTMLElement) => [...c.querySelectorAll('[data-testid^="gg-tile-"]')]
  .filter((e) => /^gg-tile-[A-Z]+$/.test(e.getAttribute('data-testid') || ''));
const shownCards = (c: HTMLElement) => allCards(c).filter((e) => !(e as HTMLElement).hidden)
  .map((e) => e.getAttribute('data-testid')!.slice('gg-tile-'.length));
const watchTiles = (c: HTMLElement) => [...c.querySelectorAll('[data-testid^="ggw-tile-"]')]
  .map((e) => e.getAttribute('data-testid')!.slice('ggw-tile-'.length));
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(20); });

let store = mem();
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  fetchMock.mockClear();
  IOStub.all = [];
  boardFor = (sub) => siBoard(sub);
  store = mem();
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', store);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  document.body.style.overflow = '';
});

describe('🩳 (1) All by default — every card, the served order, the served %', () => {
  it('18 cards: none hidden, no pager, All pressed and no per-screen pick lit; DOM order = served order', async () => {
    const { container } = await mount();
    expect(shownCards(container)).toEqual(NAMES);
    for (const s of NAMES) expect(card(s).hidden).toBe(false);
    expect(watchTiles(container)).toEqual(NAMES);
    expect(screen.queryByTestId('ggc-pager')).toBeNull();
    expect(screen.getByTestId('ggc-layout-all').getAttribute('aria-pressed')).toBe('true');
    for (const l of [1, 2, 4, 9]) expect(screen.getByTestId(`ggc-layout-${l}`).getAttribute('aria-pressed')).toBe('false');
    expect(screen.getByTestId('gg-cardgrid').getAttribute('data-layout')).toBe('all');
    /* the FE never re-sorts: RETO (+93.4%, 🚫) stays where the server put it */
    expect(NAMES.indexOf('RETO')).toBe(12);
    expect(shownCards(container)[12]).toBe('RETO');
  });

  it('each card prints its served % (RETO +93.4%, AEHL -3.1%)', async () => {
    await mount();
    expect(card('RETO').textContent).toContain('+93.4%');
    expect(card('AEHL').textContent).toContain('-3.1%');
    expect(card('HCAI').textContent).toContain('+47.5%');
  });

  it('NEGATIVE: a null / NaN % → no change chip, never "NaN" / "undefined"', async () => {
    boardFor = (sub) => siBoard(sub, { WHLR: null, ALGS: Number.NaN });
    const { container } = await mount();
    /* a change chip is a signed % (changeText); the fixture's psych chip "3.2% above" is not one */
    expect(card('WHLR').textContent).not.toMatch(/[+-]\d+\.\d%/);
    expect(card('ALGS').textContent).not.toMatch(/[+-]\d+\.\d%/);
    expect(card('HCAI').textContent).toMatch(/[+-]\d+\.\d%/);
    expect(container.textContent).not.toContain('NaN');
    expect(container.textContent).not.toContain('undefined');
  });

  it('no IntersectionObserver (jsdom) → fail-open: a frames GET for every card', async () => {
    await mount();
    await waitFor(() => expect(framesSyms()).toHaveLength(NAMES.length));
    expect(new Set(framesSyms())).toEqual(new Set(NAMES));
  });
});

describe('🩳 (2) the near gate [C2] (IntersectionObserver stub)', () => {
  it('0 GETs on the first commit; 3 near → 3 GETs; a 4th → +1; leave + return on the same read → 0; next read → the near ones only', async () => {
    vi.stubGlobal('IntersectionObserver', IOStub);
    await mount();
    await flush();
    expect(framesSyms()).toEqual([]);
    const ios = nearIos();
    expect(ios).toHaveLength(1);
    const io = ios[0];
    expect(io.opts.rootMargin).toBe(GGW_NEAR_MARGIN);
    /* the observed targets are the ggw-SYM tiles, in served order, never a header */
    expect(io.targets.map((t) => t.id)).toEqual(NAMES.map((s) => `ggw-${s}`));
    for (const t of io.targets) expect(t.classList.contains('ggw-tile')).toBe(true);

    io.report(['GOVX', 'HCAI', 'CABO'], true);
    await waitFor(() => expect(framesSyms()).toEqual(['GOVX', 'HCAI', 'CABO']));
    await flush();
    io.report(['ARQQ'], true);
    await waitFor(() => expect(framesSyms()).toHaveLength(4));
    expect(framesSyms()[3]).toBe('ARQQ');
    await flush();
    io.report(['GOVX'], false);
    await flush();
    io.report(['GOVX'], true);
    await flush();
    expect(framesSyms()).toHaveLength(4);

    io.report(['GOVX', 'HCAI'], false);
    await flush();
    /* the next landed board read (the served refresh_sec cadence) → GETs for the names near NOW only */
    await act(async () => { await vi.advanceTimersByTimeAsync(HAND.bull_flag.session.refresh_sec * 1000); });
    await waitFor(() => expect(framesSyms()).toHaveLength(6));
    expect(framesSyms().slice(4).sort()).toEqual(['ARQQ', 'CABO']);
    expect(nearIos()).toHaveLength(1);
  });

  it('NEGATIVE: a stored 4 on 🩳 → paged as today, no observer built, GETs for the first page only', async () => {
    vi.stubGlobal('IntersectionObserver', IOStub);
    store.m.set('ggc.layout.high_si', '4');
    const { container } = await mount();
    await waitFor(() => expect(framesSyms()).toEqual(NAMES.slice(0, 4)));
    expect(IOStub.all).toHaveLength(0);
    expect(shownCards(container)).toEqual(NAMES.slice(0, 4));
    expect(screen.getByTestId('ggc-pager-at').textContent).toBe('1 / 5');
  });

  it('NEGATIVE: a non-🩳 sub → no observer built', async () => {
    vi.stubGlobal('IntersectionObserver', IOStub);
    await mount({ sub: 'bull_flag' });
    await waitFor(() => expect(framesSyms().length).toBeGreaterThan(0));
    expect(IOStub.all).toHaveLength(0);
  });
});

describe('🩳 (2b) the near gate — a card whose bars land on a later read, same order (refix)', () => {
  const liveTargets = () => IOStub.all.filter((io) => !io.disconnected).flatMap((io) => io.targets.map((t) => t.id));
  const nextRead = () => act(async () => { await vi.advanceTimersByTimeAsync(HAND.bull_flag.session.refresh_sec * 1000); });

  it('read 1 GOVX bar-less, read 2 the same order with bars → its tile is observed and, once near, fetched', async () => {
    vi.stubGlobal('IntersectionObserver', IOStub);
    let read = 0;
    boardFor = (sub) => {
      read += 1;
      const b = siBoard(sub);
      if (read === 1) b.tiles.find((x: any) => x.symbol === 'GOVX').bars = [];
      return b;
    };
    await mount();
    await flush();
    expect(screen.queryByTestId('ggw-tile-GOVX')).toBeNull();
    expect(liveTargets()).not.toContain('ggw-GOVX');
    await nextRead();
    await waitFor(() => expect(screen.queryByTestId('ggw-tile-GOVX')).not.toBeNull());
    await flush();
    expect(read).toBe(2);
    expect(liveTargets()).toContain('ggw-GOVX');
    expect(IOStub.all.filter((io) => !io.disconnected)).toHaveLength(1);
    for (const io of IOStub.all.filter((io) => !io.disconnected)) io.report(['GOVX', 'HCAI'], true);
    await waitFor(() => expect(framesSyms().sort()).toEqual(['GOVX', 'HCAI']));
    await flush();
    expect(framesSyms().filter((s) => s === 'GOVX')).toHaveLength(1);
  });

  it('NEGATIVE: GOVX bar-less on both reads → no tile, never observed, never fetched even when reported near', async () => {
    vi.stubGlobal('IntersectionObserver', IOStub);
    let read = 0;
    boardFor = (sub) => {
      read += 1;
      const b = siBoard(sub);
      b.tiles.find((x: any) => x.symbol === 'GOVX').bars = [];
      return b;
    };
    await mount();
    await flush();
    await nextRead();
    await waitFor(() => expect(read).toBe(2));
    await flush();
    expect(screen.queryByTestId('ggw-tile-GOVX')).toBeNull();
    expect(liveTargets()).not.toContain('ggw-GOVX');
    /* the same bar set on read 2 → the observer is NOT rebuilt */
    expect(nearIos()).toHaveLength(1);
    for (const io of IOStub.all.filter((io) => !io.disconnected)) io.report(['GOVX', 'HCAI'], true);
    await waitFor(() => expect(framesSyms()).toEqual(['HCAI']));
    await flush();
    expect(framesSyms()).not.toContain('GOVX');
  });
});

describe('🩳 (3) the pick round trip', () => {
  it('click 4 → "1 / 5", stored under ggc.layout.high_si only; click All → pager gone, every card back', async () => {
    const { container } = await mount();
    fireEvent.click(screen.getByTestId('ggc-layout-4'));
    expect(screen.getByTestId('ggc-pager-at').textContent).toBe('1 / 5');
    expect(shownCards(container)).toEqual(NAMES.slice(0, 4));
    expect(screen.getByTestId('ggc-layout-all').getAttribute('aria-pressed')).toBe('false');
    expect(screen.getByTestId('ggc-layout-4').getAttribute('aria-pressed')).toBe('true');
    expect(store.m.get('ggc.layout.high_si')).toBe('4');
    expect(store.m.has(GGC_LAYOUT_KEY)).toBe(false);
    fireEvent.click(screen.getByTestId('ggc-layout-all'));
    expect(screen.queryByTestId('ggc-pager')).toBeNull();
    expect(shownCards(container)).toEqual(NAMES);
    expect(store.m.get('ggc.layout.high_si')).toBe('all');
  });
});

describe('🩳 (4) NEGATIVES — every other sub, 🧪 Audited', () => {
  it('🎾 / bull_flag / 🧠 with ggc.layout = 1 → 1 per page, "1 / 18", no All button', async () => {
    for (const sub of ['reversal_squeeze', 'bull_flag', 'potential']) {
      vi.stubGlobal('localStorage', mem({ [GGC_LAYOUT_KEY]: '1' }));
      const r = await mount({ sub });
      expect(screen.getByTestId('ggc-pager-at').textContent).toBe('1 / 18');
      expect(shownCards(r.container)).toEqual(['GOVX']);
      expect(screen.queryByTestId('ggc-layout-all')).toBeNull();
      expect(screen.getByTestId('ggc-layout-1').getAttribute('aria-pressed')).toBe('true');
      expect(screen.getByTestId('gg-cardgrid').getAttribute('data-layout')).toBe('1');
      r.unmount();
    }
  });

  it('nothing stored on a non-🩳 sub → today\'s default 2 per page, no All', async () => {
    const r = await mount({ sub: 'bull_flag' });
    expect(shownCards(r.container)).toEqual(['GOVX', 'HCAI']);
    expect(screen.getByTestId('ggc-pager-at').textContent).toBe('1 / 9');
    expect(screen.queryByTestId('ggc-layout-all')).toBeNull();
  });

  it('🧪 Audited asked for high_si (the server fails open off a GG5-only sub) → no All, paged', async () => {
    boardFor = (sub, path) => (path.endsWith('-audited') ? { ...siBoard('bull_flag'), sub_resolved_from: sub } : siBoard(sub));
    vi.stubGlobal('localStorage', mem({ [GGC_LAYOUT_KEY]: '1' }));
    const r = await mount({ variant: 'gajjala_audited', sub: 'high_si' });
    expect(screen.queryByTestId('ggc-layout-all')).toBeNull();
    expect(screen.getByTestId('ggc-pager-at').textContent).toBe('1 / 18');
    expect(shownCards(r.container)).toEqual(['GOVX']);
  });
});

describe('🩳 (5) the phone', () => {
  it('🩳 on the phone → every card shown, no pick, no All button, no pager', async () => {
    phoneMM();
    const { container } = await mount();
    expect(shownCards(container)).toEqual(NAMES);
    expect(screen.queryByTestId('ggc-layout')).toBeNull();
    expect(screen.queryByTestId('ggc-layout-all')).toBeNull();
    expect(screen.queryByTestId('ggc-pager')).toBeNull();
  });

  it('NEGATIVE: bull_flag on the phone → 1 per page, the pager present', async () => {
    phoneMM();
    const { container } = await mount({ sub: 'bull_flag' });
    expect(shownCards(container)).toEqual(['GOVX']);
    expect(screen.getByTestId('ggc-pager')).toBeTruthy();
  });

  it('CSS guard: the 3-column grid collapses to one column at ≤640 px', async () => {
    const css = await readSource('src/styles/gajjalaWatch.css');
    expect(css).toMatch(/@media \(max-width: 640px\) \{ \.ggw-grid\.ggw-grid--cols3 \{ grid-template-columns: 1fr; \} \}/);
  });
});
