/* 📊 👀 Gajjala's Watch — the volume profile on the REAL board (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view".
 *
 * The REAL board, Tile / Frame / GgwStretch / PatternChart / GgwFramesMenu / useGgwVProfile, over the real 2026-11-23
 * payload with a §3.4-shaped `vprofile` on ZONE (built in-test from ZONE's own 5-min candle range, rows off the bottom so
 * ▼ shows) and the served `info.vprofile_text`. fetch is a routed stub; localStorage is in memory; matchMedia is stubbed.
 * NEGATIVES: a row with `vprofile: null`, junk, or no key draws nothing and throws nothing; a 📊 tick never calls fetch;
 * unticked → no layer anywhere (board AND ⤢ — ONE key), and a remount keeps it off. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import { GGW_LIVE_PATH, GGW_PATH, GGW_PHONE_MQ, GGW_TAB } from '../lib/gajjalaWatch';
import { GGW_VP_WIDTH_FRAC, GGW_VPROFILE_KEY, GGW_VPROFILE_WORDS } from '../lib/ggwVProfile';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));

import GajjalaWatchBoard from './GajjalaWatchBoard';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;
const r4 = (x: number) => Math.round(x * 10000) / 10000;
const VP_TEXT = '📊 Volume profile (the right side of every Watch chart): served sentence for the ⓘ fold.';
/** A §3.4-shaped served block over ZONE's 5-min candle range: 40 rows from 40% of the range BELOW the lowest low to the
 *  highest high (rows under the candles — the scale stretches to them, his pick 2026-11-29), the POC inside the candles. */
function vpFor(row: any): any {
  const bars = row.frames.find((f: any) => f.tf === '5m').tile.bars;
  const lo0 = Math.min(...bars.map((b: any) => b.l));
  const hi = Math.max(...bars.map((b: any) => b.h));
  const lo = lo0 - 0.4 * (hi - lo0);
  const n = 40;
  const step = (hi - lo) / n;
  const rows = Array.from({ length: n }, (_, i) => [r4(lo + i * step), i < n - 1 ? r4(lo + (i + 1) * step) : r4(hi),
    800 + ((i * 7) % 5) * 400, 700 + ((i * 3) % 4) * 350]);
  rows[30][2] = 9000;
  const mid = (i: number) => r4(lo + (i + 0.5) * step);
  const buy = rows.reduce((s, r) => s + (r[2] as number), 0);
  const sell = rows.reduce((s, r) => s + (r[3] as number), 0);
  return {
    rows, poc_i: 30, val_i: 22, vah_i: 36, poc: mid(30), val: mid(22), vah: mid(36), lo: r4(lo), hi: r4(hi),
    buy, sell, delta: buy - sell, bars: 1194, from_et: '2026-11-19 09:30', to_et: '2026-11-20 10:59',
    prev_session: '2026-11-19', prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '11:00', stale: false,
    title: '📊 Volume profile SERVED TITLE', row_text: '{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}',
    poc_text: 'POC SERVED', off_text: { above: '▲ {pct}% above', below: '▼ {pct}% below' },
  };
}
function boardOf(mut: (b: any) => void = () => {}): any {
  const b = clone(RAW);
  const by = (s: string) => b.rows.find((r: any) => r.symbol === s);
  by('ZONE').vprofile = vpFor(by('ZONE'));
  by('PENNY').vprofile = null;                                         // served null
  by('OLDDOC').vprofile = { rows: 'junk', poc_i: 99 };                 // served junk
  /* RETRY: no key at all (an older server) */
  b.info.vprofile_text = VP_TEXT;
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
const res = (body: unknown) => ({ ok: true, json: async () => body }) as unknown as Response;
let calls: string[] = [];
let serve: () => any = () => boardOf();
function stubAll(phone = false) {
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('matchMedia', (qq: string) => ({
    matches: phone && qq === GGW_PHONE_MQ, media: qq, addEventListener: () => {}, removeEventListener: () => {},
  }));
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    const method = (init?.method || 'GET').toUpperCase();
    calls.push(`${method} ${url}`);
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
const tile = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-tile-${s}"]`) as HTMLElement | null;
const vpIn = (el: ParentNode | null) => (el ? el.querySelectorAll('[data-testid="ggw-vp"]').length : 0);
const stretch = () => document.querySelector('[data-testid="ggw-stretch"]') as HTMLElement | null;
function openMenu(prefix: string) {
  if (!screen.queryByTestId(`${prefix}-menu`)) fireEvent.click(screen.getByTestId(`${prefix}-btn`));
}
/** Every rect of the layer inside [plotW − frac × plotW, plotW], plotW read off the full-width POC line. */
function withinFrac(svg: Element) {
  const poc = svg.querySelector('line[data-vp-poc-line]')!;
  expect(poc).not.toBeNull();
  const plotW = Number(poc.getAttribute('x2'));
  const rects = Array.from(svg.querySelectorAll('.ggw-vp rect'));
  expect(rects.length).toBeGreaterThan(0);
  for (const r of rects) {
    const x = Number(r.getAttribute('x'));
    expect(x).toBeGreaterThanOrEqual(plotW - GGW_VP_WIDTH_FRAC * plotW - 1e-6);
    expect(x + Number(r.getAttribute('width'))).toBeLessThanOrEqual(plotW + 1e-6);
  }
}

const origScroll = (Element.prototype as any).scrollIntoView;
beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('localStorage', memStorage());
  calls = [];
  serve = () => boardOf();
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

describe('📊 the volume profile on the 👀 Watch board', { timeout: 30000 }, () => {
  it("the 5-min tile draws it (rows, the POC line, every row on the chart); hovers are the served words", async () => {
    stubAll();
    const { container } = await mount();
    const frame = container.querySelector('[data-testid="ggw-frame-ZONE-5m"]')!;
    expect(frame).not.toBeNull();
    expect(vpIn(frame)).toBe(1);
    expect(frame.querySelectorAll('.ggw-vp g[data-vp-row]').length).toBeGreaterThan(0);
    expect(frame.querySelector('line[data-vp-poc-line] > title')!.textContent).toBe('POC SERVED\n📊 Volume profile SERVED TITLE');
    // PIN MOVED 2026-11-29 (his pick: stretch to fit) — the rows under the candles widen the scale: no ▼ / ▲ now.
    expect(frame.querySelector('text[data-vp-off]')).toBeNull();
    expect(frame.querySelectorAll('.ggw-vp g[data-vp-row]').length).toBe(40);
    const t = frame.querySelector('.ggw-vp g[data-vp-row] > title')!.textContent!;
    expect(t.endsWith('\n📊 Volume profile SERVED TITLE')).toBe(true);
    expect(t).toMatch(/^\d+\.\d{2}–\d+\.\d{2} · buy /);
  });
  it('NEGATIVE a row with vprofile null / junk / no key draws nothing and throws nothing', async () => {
    stubAll();
    const { container } = await mount();
    for (const s of ['PENNY', 'OLDDOC', 'RETRY']) {
      expect(tile(container, s), s).not.toBeNull();
      expect(tile(container, s)!.querySelector('svg'), `${s} has its chart`).not.toBeNull();
      expect(vpIn(tile(container, s)), s).toBe(0);
    }
    expect(vpIn(container)).toBe(1);
  });
  it('the ⓘ fold prints info.vprofile_text verbatim; NEGATIVE not served → no line', async () => {
    stubAll();
    const a = await mount();
    expect(a.getByTestId('ggw-info-vprofile').textContent).toBe(VP_TEXT);
    cleanup();
    serve = () => boardOf((b) => { delete b.info.vprofile_text; });
    const b = await mount();
    expect(b.queryByTestId('ggw-info-vprofile')).toBeNull();
  });
  it("unticking 📊 in the board menu removes every layer, stores '0', never calls fetch; a remount keeps it off", async () => {
    stubAll();
    const { container } = await mount();
    expect(vpIn(container)).toBe(1);
    openMenu('ggw-frames');
    const box = screen.getByTestId('ggw-frames-vprofile') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.closest('label')!.textContent).toBe(GGW_VPROFILE_WORDS.label);
    const before = calls.length;
    fireEvent.click(box);
    await flush();
    expect(calls.length, 'a 📊 tick re-fetched').toBe(before);
    expect(vpIn(document)).toBe(0);
    expect(localStorage.getItem(GGW_VPROFILE_KEY)).toBe('0');
    expect((screen.getByTestId('ggw-frames-vprofile') as HTMLInputElement).checked).toBe(false);
    cleanup();
    const again = await mount();
    expect(vpIn(again.container)).toBe(0);
    openMenu('ggw-frames');
    fireEvent.click(screen.getByTestId('ggw-frames-vprofile'));
    await flush();
    expect(vpIn(again.container)).toBe(1);
    expect(localStorage.getItem(GGW_VPROFILE_KEY)).toBeNull();
  });
  it('⤢ draws it and its menu carries the same checkbox (ONE key: unticking there clears the board too)', async () => {
    stubAll();
    const { container } = await mount();
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-ZONE'));
    await flush();
    expect(stretch()).not.toBeNull();
    expect(vpIn(stretch())).toBe(1);
    openMenu('ggw-sframes');
    const sbox = screen.getByTestId('ggw-sframes-vprofile') as HTMLInputElement;
    expect(sbox.checked).toBe(true);
    const before = calls.length;
    fireEvent.click(sbox);
    await flush();
    expect(calls.length).toBe(before);
    expect(vpIn(stretch())).toBe(0);
    expect(vpIn(container)).toBe(0);
    expect(localStorage.getItem(GGW_VPROFILE_KEY)).toBe('0');
  });
  it('phone (430 px, the phone media query true) still draws it within frac of the plot', async () => {
    stubAll(true);
    const { container } = await mount();
    const svg = container.querySelector('[data-testid="ggw-frame-ZONE-5m"] svg')!;
    expect(svg).not.toBeNull();
    expect(vpIn(svg)).toBe(1);
    withinFrac(svg);
  });
  it('desktop: the layer stays within frac of the plot on the board tile and in ⤢', async () => {
    stubAll();
    const { container } = await mount();
    withinFrac(container.querySelector('[data-testid="ggw-frame-ZONE-5m"] svg')!);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-ZONE'));
    await flush();
    withinFrac(stretch()!.querySelector('svg')!);
  });
});
