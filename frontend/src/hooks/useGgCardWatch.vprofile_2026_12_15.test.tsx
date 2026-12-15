/* 📊🅰️ useGgCardWatch.vpBy — the served profiles of the loaded cards (2026-12-15, spec aplusvp rev 2 §3.3 / §4 WP fe-wire).
 * Ajay, verbatim: "Can I get volume profile in past A+ too please default on on all the charts".
 * The REAL hook over a fake `fetch` (the useGgCardWatch.test.tsx harness): payloads = the REAL 11-27 WHLR card payload
 * (backend card_frames.build → JSON) relabelled per symbol, carrying a REAL served block from the 12-06 Watch night fixture.
 * `vpBy[sym]` IS the load's parsed object (parseGgc is wrapped to record what it returned). NEGATIVES: a card served none
 * → no key; not active → GGC_VP_NONE; a quotes batch → the SAME vpBy; a failed re-read keeps it; the GET count equals the
 * same mount without the key (no extra request). */
import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import whlr from '../components/__fixtures__/gajjala_card_frames_WHLR_2026_11_27.json';
import { GGC_PATH, GGC_VP_NONE, type GgcPayload } from '../lib/gajjalaCardView';
import { parseGgwVProfile } from '../lib/ggwVProfile';
import type { GgTile } from '../lib/gajjala';

const busHandlers = new Map<string, Set<(e: any) => void>>();
vi.mock('../lib/eventBus', () => ({
  subscribe: (type: string, fn: (e: any) => void) => {
    let s = busHandlers.get(type);
    if (!s) { s = new Set(); busHandlers.set(type, s); }
    s.add(fn);
    return () => { busHandlers.get(type)?.delete(fn); };
  },
}));
const parsed = vi.hoisted(() => ({ list: [] as any[] }));
vi.mock('../lib/gajjalaCardView', async (importOriginal) => {
  const m: any = await importOriginal();
  return { ...m, parseGgc: (raw: unknown) => { const p = m.parseGgc(raw); parsed.list.push(p); return p; } };
});

import { useGgCardWatch } from './useGgCardWatch';

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const NIGHT: any = JSON.parse(await readRepo('src/components/__fixtures__/gajjala_watch_night_2026_12_06.json'));
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const SERVED = (): any => clone(NIGHT.at_night.rows.find((r: any) => r.symbol === 'CIGL').vprofile);

/** The real WHLR payload relabelled to `sym`; `vp` = the served key (undefined → key absent). */
function payload(sym: string, vp?: unknown): any {
  const p = clone(whlr as any);
  p.symbol = sym;
  for (const f of p.frames) f.tile.symbol = sym;
  if (vp !== undefined) p.vprofile = vp;
  return p;
}
const SYMS = ['SYM1', 'SYM2', 'SYM3'];
function card(sym: string): GgTile {
  return {
    symbol: sym, href: `/sepa/${sym}`, bars: [{ t: '2026-11-27 10:30', o: 1, h: 1, l: 1, c: 1, v: 1 }], stats: [], why: '', tf: '5m',
    lines: [], bands: [], markers: [], gajjala: { plan_text: null },
  } as unknown as GgTile;
}
const cards = () => SYMS.map(card);

type Answer = { ok: boolean; body: any };
let answer: (sym: string) => Answer = (sym) => ({ ok: true, body: payload(sym, SERVED()) });
const fetchMock = vi.fn(async (url: string) => {
  const u = new URL(String(url), 'http://x');
  if (u.pathname.startsWith(GGC_PATH + '/')) {
    const a = answer(decodeURIComponent(u.pathname.slice(GGC_PATH.length + 1)));
    return { ok: a.ok, status: a.ok ? 200 : 500, json: async () => a.body };
  }
  return { ok: true, status: 200, json: async () => ({}) };
});
const gets = () => fetchMock.mock.calls.map(([u]) => decodeURIComponent(String(u).split(GGC_PATH + '/')[1]));
const emit = (payload: unknown) => act(async () => {
  for (const fn of busHandlers.get('gajjala.update') || []) fn({ type: 'gajjala.update', ts: 0, payload });
});
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

function mem(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(),
  };
}
type P = { tiles: GgTile[]; vkey: string; boardSeq: number; focus: string | null; stretched: boolean; enabled: boolean; sub?: string | null };
/* the 🅰️ sub (All: every card on one page; jsdom has no IntersectionObserver → every card is fetched, fail-open) */
const base = (over: Partial<P> = {}): P => ({
  tiles: cards(), vkey: 'gajjala', boardSeq: 1, focus: null, stretched: false, enabled: true, sub: 'past_aplus', ...over,
});
const hook = (p: P = base()) => renderHook((props: P) => useGgCardWatch(props), { initialProps: p });
const lastOk = (sym: string): GgcPayload => parsed.list.filter((p) => p?.state === 'ok' && p.symbol === sym).at(-1);

beforeEach(() => {
  busHandlers.clear();
  fetchMock.mockClear();
  parsed.list.length = 0;
  answer = (sym) => ({ ok: true, body: payload(sym, SERVED()) });
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '1' }));
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('📊🅰️ vpBy — the loaded cards\' served profiles', () => {
  it('vpBy[sym] IS the load\'s parsed object (identity), keyed by the served symbol', async () => {
    const h = hook();
    await waitFor(() => expect(Object.keys(h.result.current.vpBy!)).toEqual(SYMS));
    for (const s of SYMS) {
      const p = lastOk(s);
      expect(p.vprofile).toBeTruthy();
      expect(h.result.current.vpBy![s]).toBe(p.vprofile);
      expect(h.result.current.vpBy![s]).toEqual(parseGgwVProfile(SERVED()));
    }
  });
  it('NEGATIVE a card served none (key absent / null / junk) → no key for it; the others keep theirs', async () => {
    answer = (sym) => {
      if (sym === 'SYM1') return { ok: true, body: payload(sym) };
      if (sym === 'SYM2') return { ok: true, body: payload(sym, null) };
      return { ok: true, body: payload(sym, SERVED()) };
    };
    const h = hook();
    await waitFor(() => expect(gets()).toHaveLength(3));
    await flush();
    expect(Object.keys(h.result.current.vpBy!)).toEqual(['SYM3']);
  });
  it('NEGATIVE nothing served on any card → GGC_VP_NONE', async () => {
    answer = (sym) => ({ ok: true, body: payload(sym) });
    const h = hook();
    await waitFor(() => expect(gets()).toHaveLength(3));
    await flush();
    expect(h.result.current.vpBy).toBe(GGC_VP_NONE);
  });
  it('NEGATIVE not active (the layout off / not enabled) → GGC_VP_NONE and no GET', async () => {
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '0' }));
    const off = hook();
    await flush();
    expect(off.result.current.active).toBe(false);
    expect(off.result.current.vpBy).toBe(GGC_VP_NONE);
    off.unmount();
    vi.stubGlobal('localStorage', mem({ 'gg-card-watch': '1' }));
    const dis = hook(base({ enabled: false }));
    await flush();
    expect(dis.result.current.vpBy).toBe(GGC_VP_NONE);
    expect(gets()).toEqual([]);
  });
  it('NEGATIVE an active board that goes inactive → GGC_VP_NONE', async () => {
    const h = hook();
    await waitFor(() => expect(Object.keys(h.result.current.vpBy!)).toHaveLength(3));
    h.rerender(base({ enabled: false }));
    expect(h.result.current.vpBy).toBe(GGC_VP_NONE);
  });
  it('NEGATIVE a quotes batch and a new tiles array (same names) → the SAME vpBy object', async () => {
    const h = hook();
    await waitFor(() => expect(Object.keys(h.result.current.vpBy!)).toHaveLength(3));
    const before = h.result.current.vpBy;
    await emit({ kind: 'quotes', variant: 'gajjala', quotes: { SYM1: { price: 0.4, as_of_epoch: 1, vs: null, size: 1 } } });
    h.rerender(base({ tiles: cards() }));
    await flush();
    expect(h.result.current.vpBy).toBe(before);
  });
  it('NEGATIVE a failed re-read keeps it (the same object)', async () => {
    const h = hook();
    await waitFor(() => expect(Object.keys(h.result.current.vpBy!)).toHaveLength(3));
    const before = h.result.current.vpBy;
    answer = () => ({ ok: false, body: {} });
    h.rerender(base({ boardSeq: 2 }));
    await waitFor(() => expect(gets()).toHaveLength(6));
    await flush();
    expect(h.result.current.vpBy).toBe(before);
  });
  it('NEGATIVE no extra request — the GET count equals the same mount without the served key', async () => {
    const a = hook();
    await waitFor(() => expect(Object.keys(a.result.current.vpBy!)).toHaveLength(3));
    a.rerender(base({ boardSeq: 2 }));
    await flush();
    await flush();
    const withKey = gets().length;
    a.unmount();
    fetchMock.mockClear();
    answer = (sym) => ({ ok: true, body: payload(sym) });
    const b = hook();
    await waitFor(() => expect(gets()).toHaveLength(3));
    b.rerender(base({ boardSeq: 2 }));
    await flush();
    await flush();
    expect(gets().length).toBe(withKey);
    expect(withKey).toBe(6);
  });
});
