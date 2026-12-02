/* 📊 👀 Gajjala's Watch — the "📊 Volume profile" refresh footer on the REAL board (2026-12-01, spec vpbtn §3.6-§3.10,
 * §4 WP fe). Ajay 2026-12-01: "The new build you are doing can you make it on demand to re calculate for newly added
 * Stock from Zeonddo live.. So I can refresh it if the volume profile is stale like the rules button give me a volume
 * profile button. at the bottom".
 *
 * The REAL board (Tile / GgwStretch / PatternChart / GgwVolumeProfile / useGgwVpRefresh) over the real 2026-11-23 payload
 * with a served-shape `vprofile` on ZONE built in-test from ZONE's own 5-min range (the 2026-11-29 vprofile board test's
 * builder — the vprofile_real JSON fixture is not in the tree, so that file skips), plus a synthetic pending row and a
 * `no_prints` row (no frames). fetch is a routed stub that records every call; localStorage is in memory.
 * NEGATIVES (spec §4 a, c, d, e, f, i, m): 📊 off → no footer anywhere; the 🚩 / 🧪 grid and GgCardView never pass it;
 * a double tap = ONE POST; 404 → nothing printed; a served failure keeps the old profile; `vprofile: null` overlays
 * nothing; an answered block OLDER than the board's is ignored. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import { API } from '../lib/apiBase';
import { GGW_LIVE_PATH, GGW_PATH, GGW_TAB, parseGgw, type GgwBoard } from '../lib/gajjalaWatch';
import {
  GGW_VP_REFRESH, GGW_VP_REFRESH_PATH, GGW_VPROFILE_KEY, GGW_VPROFILE_WORDS, ggwVpEndText, ggwVpRefreshPath,
  parseGgwVProfile, type GgwVProfile,
} from '../lib/ggwVProfile';
import cardGridSrc from './GgCardGrid.tsx?raw';
import cardViewSrc from './GgCardView.tsx?raw';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));

import GajjalaWatchBoard from './GajjalaWatchBoard';
import { Tile } from './GajjalaWatchTile';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;
const r4 = (x: number) => Math.round(x * 10000) / 10000;
const BOARD_END = '2026-11-20 10:59';

/** A served-shape block over `row`'s 5-min range: `n` rows, data end `toEt`. */
function vpFor(row: any, n = 40, toEt = BOARD_END, o: Record<string, unknown> = {}): any {
  const bars = row.frames.find((f: any) => f.tf === '5m').tile.bars;
  const lo = Math.min(...bars.map((b: any) => b.l));
  const hi = Math.max(...bars.map((b: any) => b.h));
  const step = (hi - lo) / n;
  const rows = Array.from({ length: n }, (_, i) => [r4(lo + i * step), i < n - 1 ? r4(lo + (i + 1) * step) : r4(hi),
    800 + ((i * 7) % 5) * 400, 700 + ((i * 3) % 4) * 350]);
  const pi = Math.floor(n / 2);
  rows[pi][2] = 9000;
  const mid = (i: number) => r4(lo + (i + 0.5) * step);
  const buy = rows.reduce((s, r) => s + (r[2] as number), 0);
  const sell = rows.reduce((s, r) => s + (r[3] as number), 0);
  return {
    rows, poc_i: pi, val_i: Math.max(0, pi - 3), vah_i: Math.min(n - 1, pi + 3), poc: mid(pi),
    val: mid(Math.max(0, pi - 3)), vah: mid(Math.min(n - 1, pi + 3)), lo: r4(lo), hi: r4(hi),
    buy, sell, delta: buy - sell, bars: 1194, from_et: '2026-11-19 09:30', to_et: toEt,
    prev_session: '2026-11-19', prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '11:00', stale: false,
    title: '📊 SERVED TITLE', row_text: '{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}',
    poc_text: 'POC SERVED', off_text: { above: '▲ {pct}% above', below: '▼ {pct}% below' }, ...o,
  };
}
const zone0 = () => RAW.rows.find((r: any) => r.symbol === 'ZONE');
/** The board: ZONE with a 40-row block, a pending row NEWP and a no_prints row NOPR (no frames), every other row none. */
function boardOf(mut: (b: any) => void = () => {}): any {
  const b = clone(RAW);
  const by = (s: string) => b.rows.find((r: any) => r.symbol === s);
  by('ZONE').vprofile = vpFor(by('ZONE'));
  const pend = { ...clone(by('PENNY')), symbol: 'NEWP', state: 'pending', text: 'served pending words', frames: [],
    as_of_et: null, vprofile: null };
  const nopr = { ...clone(by('PENNY')), symbol: 'NOPR', state: 'no_prints', text: 'served no prints words', frames: [],
    vprofile: null };
  b.rows.push(pend, nopr);
  b.symbols = [...(b.symbols || []), 'NEWP', 'NOPR'];
  mut(b);
  return b;
}
function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
const res = (body: unknown, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => body }) as unknown as Response;
const okAnswer = (sym: string, block: any, o: Record<string, unknown> = {}) => ({
  state: 'ok', symbol: sym, text: '📊 Recomputed 11:30 ET', at_et: '11:30', stored: true, vprofile: block, ...o,
});

let calls: string[] = [];
let serve: () => any = () => boardOf();
let answer: (sym: string) => { body: unknown; status?: number } | 'reject' = (s) => ({ body: okAnswer(s, null) });
let hold = false;
let held: Array<() => void> = [];
function stubAll() {
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    const method = (init?.method || 'GET').toUpperCase();
    calls.push(`${method} ${url}`);
    if (method === 'POST' && url.includes(GGW_VP_REFRESH_PATH)) {
      const sym = decodeURIComponent(url.split('/').pop() || '');
      const go = () => {
        const a = answer(sym);
        if (a === 'reject') throw new TypeError('network');
        return res(a.body, a.status ?? 200);
      };
      if (hold) return new Promise<Response>((ok, bad) => held.push(() => { try { ok(go()); } catch (e) { bad(e); } }));
      return go();
    }
    if (method === 'POST' && url.endsWith(GGW_LIVE_PATH)) {
      return res({ state: 'ok', stream: { on: true, word: null, state: 'live' }, tab: GGW_TAB, symbols: [] });
    }
    if (!url.includes(GGW_PATH)) return res({});
    return res(clone(serve()));
  }));
}
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
async function mount() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /></MemoryRouter>);
  for (let i = 0; i < 4; i += 1) await flush();
  return r;
}
const tile = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-tile-${s}"]`) as HTMLElement;
const foot = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-vp-foot-${s}"]`) as HTMLElement | null;
const btn = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-vp-btn-${s}"]`) as HTMLButtonElement;
const asof = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-vp-asof-${s}"]`) as HTMLElement;
const msg = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-vp-msg-${s}"]`) as HTMLElement | null;
const vpRows = (c: ParentNode, s: string) =>
  c.querySelectorAll(`[data-testid="ggw-frame-${s}-5m"] .ggw-vp g[data-vp-row]`).length;
const posts = () => calls.filter((x) => x.startsWith('POST') && x.includes(GGW_VP_REFRESH_PATH));
const gets = () => calls.filter((x) => x.startsWith('GET') && x.includes(GGW_PATH)).length;
const tap = async (c: ParentNode, s: string) => { fireEvent.click(btn(c, s)); await flush(); await flush(); };

const origScroll = (Element.prototype as any).scrollIntoView;
beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('localStorage', memStorage());
  calls = [];
  hold = false;
  held = [];
  serve = () => boardOf();
  answer = (s) => ({ body: okAnswer(s, null) });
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

describe('📊 the refresh footer on the 👀 Watch board', { timeout: 30000 }, () => {
  it('6. the footer is the LAST child of every tile section (ok, pending, no_prints) and of the ⤢ tile; label + data end', async () => {
    stubAll();
    const { container: c } = await mount();
    const served = parseGgwVProfile(boardOf().rows.find((r: any) => r.symbol === 'ZONE').vprofile) as GgwVProfile;
    for (const s of ['ZONE', 'PENNY', 'NEWP', 'NOPR']) {
      const f = foot(c, s);
      expect(f, s).not.toBeNull();
      expect(tile(c, s).lastElementChild, s).toBe(f);
      expect(btn(c, s).textContent).toBe(GGW_VPROFILE_WORDS.label);
    }
    expect(asof(c, 'ZONE').textContent).toBe(ggwVpEndText(served));
    expect(asof(c, 'ZONE').textContent).toBe('11-20 10:59');
    expect(asof(c, 'ZONE').title).toBe(served.title);
    expect(asof(c, 'PENNY').textContent).toBe(GGW_VP_REFRESH.none);
    /* the pending body stays right before the footer */
    expect(foot(c, 'NEWP')!.previousElementSibling).toBe(screen.getByTestId('ggw-pending-NEWP'));
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-ZONE'));
    await flush();
    const st = screen.getByTestId('ggw-stretch-tile-ZONE');
    const sf = st.querySelector('[data-testid="ggw-vp-foot-ZONE"]');
    expect(sf).not.toBeNull();
    expect(st.lastElementChild).toBe(sf);
  });
  it('6. a served stale block prints ⚠️ before its data end', async () => {
    serve = () => boardOf((b) => { b.rows.find((r: any) => r.symbol === 'ZONE').vprofile.stale = true; });
    stubAll();
    const { container: c } = await mount();
    expect(asof(c, 'ZONE').textContent).toBe('⚠️ 11-20 10:59');
    expect(asof(c, 'ZONE').className).toContain('ggw-warn');
  });
  it('7. tap → ONE POST to the path, no board re-GET; busy face; on ok the chart draws the ANSWERED block and the end time moves', async () => {
    const fresh = vpFor(zone0(), 24, '2026-11-20 11:29');
    answer = (s) => ({ body: okAnswer(s, fresh) });
    hold = true;
    stubAll();
    const { container: c } = await mount();
    expect(vpRows(c, 'ZONE')).toBe(40);
    const g0 = gets();
    fireEvent.click(btn(c, 'ZONE'));
    await flush();
    expect(btn(c, 'ZONE').textContent).toBe(GGW_VP_REFRESH.busy);
    expect(btn(c, 'ZONE').getAttribute('aria-busy')).toBe('true');
    expect(btn(c, 'ZONE').disabled).toBe(true);
    expect(posts()).toEqual([`POST ${API}${ggwVpRefreshPath('ZONE')}`]);
    held.splice(0).forEach((f) => f());
    await flush(); await flush();
    expect(btn(c, 'ZONE').textContent).toBe(GGW_VPROFILE_WORDS.label);
    expect(vpRows(c, 'ZONE')).toBe(24);
    expect(asof(c, 'ZONE').textContent).toBe('11-20 11:29');
    expect(msg(c, 'ZONE')).toBeNull();                 // stored → no line
    expect(gets()).toBe(g0);                           // NEGATIVE: no board re-GET
    expect(posts()).toHaveLength(1);
    /* a later minute GET whose block has the SAME to_et → the board's block is drawn (30 rows) */
    serve = () => boardOf((b) => {
      const z = b.rows.find((r: any) => r.symbol === 'ZONE');
      z.vprofile = vpFor(z, 30, '2026-11-20 11:29');
    });
    await act(async () => { await vi.advanceTimersByTimeAsync(61_000); });
    await flush();
    expect(gets()).toBeGreaterThan(g0);
    expect(vpRows(c, 'ZONE')).toBe(30);
    expect(asof(c, 'ZONE').textContent).toBe('11-20 11:29');
  });
  it('7b. an unsaved ok prints its served line under that block; the overlay still draws', async () => {
    const fresh = vpFor(zone0(), 24, '2026-11-20 11:29');
    answer = (s) => ({ body: okAnswer(s, fresh, { stored: false, text: '📊 Recomputed 11:30 ET — shown on this screen only (not saved).' }) });
    stubAll();
    const { container: c } = await mount();
    await tap(c, 'ZONE');
    expect(vpRows(c, 'ZONE')).toBe(24);
    expect(msg(c, 'ZONE')!.textContent).toBe('📊 Recomputed 11:30 ET — shown on this screen only (not saved).');
    expect(msg(c, 'ZONE')!.className).not.toContain('ggw-warn');
  });
  it('8. [C7] a pending row and a no_prints row: tap → `building` → the served words in .ggw-vp-msg, nothing overlaid', async () => {
    answer = (s) => ({ body: { state: 'building', symbol: s, text: `📊 ${s} has no chart yet — building it now; the profile comes with it.`, at_et: null, stored: false, vprofile: null } });
    stubAll();
    const { container: c } = await mount();
    for (const s of ['NEWP', 'NOPR']) {
      await tap(c, s);
      expect(msg(c, s)!.textContent).toBe(`📊 ${s} has no chart yet — building it now; the profile comes with it.`);
      expect(asof(c, s).textContent).toBe(GGW_VP_REFRESH.none);
      expect(c.querySelectorAll(`[data-testid="ggw-tile-${s}"] .ggw-vp`)).toHaveLength(0);
    }
    expect(posts()).toHaveLength(2);
  });
});

describe('📊 the refresh footer — NEGATIVES', { timeout: 30000 }, () => {
  it('a. 📊 off → no footer anywhere (board AND ⤢)', async () => {
    localStorage.setItem(GGW_VPROFILE_KEY, '0');
    stubAll();
    const { container: c } = await mount();
    expect(c.querySelectorAll('.ggw-vp-foot')).toHaveLength(0);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-ZONE'));
    await flush();
    expect(document.querySelectorAll('.ggw-vp-foot')).toHaveLength(0);
  });
  it('c. the 🚩 / 🧪 card grid and GgCardView never pass `foot`; a Tile without it draws no footer (innerHTML == foot undefined)', () => {
    for (const src of [cardGridSrc, cardViewSrc]) {
      expect(src).not.toMatch(/\bfoot=/);
      expect(src).not.toContain('GgwVpRefresh');
    }
    const B = parseGgw(boardOf()) as GgwBoard;
    const base = { phone: false, fit: false, removeLabel: 'Remove', focused: false, busy: false, onRemove: () => {} };
    /* PatternChart's svg ids carry React's useId counter (differs per render) — normalised, nothing else is. */
    const norm = (h: string) => h.replace(/(pc-[a-z]+-)[^-"]+/g, '$1ID');
    for (const sym of ['ZONE', 'NEWP']) {
      const row = B.rows.find((r) => r.symbol === sym)!;
      const a = norm(render(<MemoryRouter><Tile {...base} row={row} /></MemoryRouter>).container.innerHTML);
      cleanup();
      const b = norm(render(<MemoryRouter><Tile {...base} row={row} foot={undefined} /></MemoryRouter>).container.innerHTML);
      cleanup();
      expect(b, sym).toBe(a);
      expect(a).not.toContain('ggw-vp-foot');
    }
  });
  it('d. a double tap makes ONE POST', async () => {
    hold = true;
    stubAll();
    const { container: c } = await mount();
    fireEvent.click(btn(c, 'ZONE'));
    fireEvent.click(btn(c, 'ZONE'));
    await flush();
    fireEvent.click(btn(c, 'ZONE'));
    await flush();
    expect(posts()).toHaveLength(1);
    held.splice(0).forEach((f) => f());
    await flush();
  });
  it('e. 404 → nothing printed, the button back', async () => {
    answer = () => ({ body: { detail: 'Not Found' }, status: 404 });
    stubAll();
    const { container: c } = await mount();
    await tap(c, 'ZONE');
    expect(msg(c, 'ZONE')).toBeNull();
    expect(btn(c, 'ZONE').textContent).toBe(GGW_VPROFILE_WORDS.label);
    expect(btn(c, 'ZONE').disabled).toBe(false);
    expect(vpRows(c, 'ZONE')).toBe(40);
  });
  it('f. a served failed / busy / not_listed → the served words in .ggw-vp-msg (warn); the old profile still drawn', async () => {
    for (const state of ['failed', 'busy', 'not_listed']) {
      cleanup();
      calls = [];
      const text = `served ${state} words`;
      answer = (s) => ({ body: { state, symbol: s, text, at_et: null, stored: false, vprofile: vpFor(zone0(), 12, '2026-11-21 09:00') } });
      stubAll();
      const { container: c } = await mount();
      await tap(c, 'ZONE');
      expect(msg(c, 'ZONE')!.textContent, state).toBe(text);
      expect(msg(c, 'ZONE')!.className).toContain('ggw-warn');
      expect(vpRows(c, 'ZONE'), state).toBe(40);          // no fresh entry: a non-ok block is never overlaid
      expect(asof(c, 'ZONE').textContent).toBe('11-20 10:59');
    }
  });
  it('g / h. network error and junk JSON → GGW_VP_REFRESH.failed', async () => {
    for (const a of ['reject', { body: 'junk' }, { body: { state: 7 } }] as const) {
      cleanup();
      answer = () => a as any;
      stubAll();
      const { container: c } = await mount();
      await tap(c, 'ZONE');
      expect(msg(c, 'ZONE')!.textContent).toBe(GGW_VP_REFRESH.failed);
      expect(vpRows(c, 'ZONE')).toBe(40);
    }
  });
  it('i. ok with `vprofile: null` → nothing overlaid, nothing printed', async () => {
    answer = (s) => ({ body: okAnswer(s, null) });
    stubAll();
    const { container: c } = await mount();
    await tap(c, 'ZONE');
    expect(vpRows(c, 'ZONE')).toBe(40);
    expect(msg(c, 'ZONE')).toBeNull();
    expect(asof(c, 'ZONE').textContent).toBe('11-20 10:59');
  });
  it('m. an answered block OLDER than the board\'s → ignored (the board\'s block drawn)', async () => {
    answer = (s) => ({ body: okAnswer(s, vpFor(zone0(), 12, '2026-11-20 09:00')) });
    stubAll();
    const { container: c } = await mount();
    await tap(c, 'ZONE');
    expect(vpRows(c, 'ZONE')).toBe(40);
    expect(asof(c, 'ZONE').textContent).toBe('11-20 10:59');
  });
  it('o. a failure line hides once the board serves a newer to_et', async () => {
    answer = (s) => ({ body: { state: 'failed', symbol: s, text: 'served failed words', at_et: null, stored: false, vprofile: null } });
    stubAll();
    const { container: c } = await mount();
    await tap(c, 'ZONE');
    expect(msg(c, 'ZONE')!.textContent).toBe('served failed words');
    serve = () => boardOf((b) => {
      const z = b.rows.find((r: any) => r.symbol === 'ZONE');
      z.vprofile = vpFor(z, 40, '2026-11-20 11:59');
    });
    await act(async () => { await vi.advanceTimersByTimeAsync(61_000); });
    await flush();
    expect(asof(c, 'ZONE').textContent).toBe('11-20 11:59');
    expect(msg(c, 'ZONE')).toBeNull();
  });
});
