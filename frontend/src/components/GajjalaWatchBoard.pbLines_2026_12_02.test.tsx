/* 📍 👀 Pullback lines on the REAL Watch board (2026-12-02, spec pblines rev 5 §3.4 / §4.5, WP fe-ui).
 * Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these watch lists.. Like after pull
 * backs like now line vs Better entries based on the AMD or ICT type of logic please".
 *
 * The REAL GajjalaWatchBoard → Tile / Frame / PatternChart / GgwFramesMenu / useGgwPbLines over the GG golden (the real
 * payload.build output, GG's lines on every frame) plus a served-shaped 📍 block on TWOP: `pb_lines` {rows, title, as_of}
 * and one `src` "pb" / tone `alt_entry` / `ctx` line at the END of each frame's `lines` (spec §3.2), `info.pb_text` and
 * `info.pb_toggle`. Every 📍 word here is a stand-in for a served one. fetch is a routed stub; localStorage in memory.
 *  - default (no stored choice) → ON: the 📍, now and GG lines all draw, the gutter prints the served "FVG x.xx" at its
 *    own y, two label heights clear of every other label (base case);
 *  - crowded (the 📍 price a few cents from VWAP / the 9 EMA): the 📍 LINE still draws, its label may be absent, and every
 *    9 EMA / 21 EMA / VWAP / now / GG label is present at the SAME y as without the 📍 line [C1];
 *  - the ▾ menu carries the served checkbox after 📊; ⓘ prints the served pb_text; a non-compact tile has the closed fold;
 *  - untick → every alt_entry line, the fold and the rows are gone (board AND ⤢), GG's line counts unchanged, the choice
 *    is saved under `ggw.pblines`, a remount keeps it.
 * NEGATIVES: pb_toggle absent → no checkbox (board and ⤢); pb_text absent → no ggw-info-pb; rows without the block → no
 * fold; a tick never calls fetch. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import golden from '../lib/__fixtures__/ggwGgEntry.golden.json';
import { GGW_FRAMES_KEY, GGW_STRETCH_FRAMES_KEY } from '../lib/ggwFrames';
import { GGW_PB_KEY, GGW_PB_SRC, GGW_PB_TONE } from '../lib/ggwPbLines';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));   // the live bus is not under test here

import GajjalaWatchBoard from './GajjalaWatchBoard';

const GOLD = golden as any;
const TFS = ['1m', '5m', '15m'];
const SYM = 'TWOP';
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const PB_TEXT = 'served-pb-text: 📍 Pullback lines rule — display only, UNMEASURED';
const PB_TOGGLE = { label: 'served-pb-label', title: 'served-pb-hover' };
const PB_BLOCK = {
  rows: [{ kind: 'fvg', text: 'served-pb-row FVG under now' }, { kind: 'amd', text: 'served-pb-row AMD' }],
  title: 'served-pb-title 5-min chart, 11:45', as_of: '11:45',
};
const lbl = (p: number) => `FVG ${p.toFixed(2)}`;
const pbLine = (p: number) => ({ price: p, label: lbl(p), tone: GGW_PB_TONE, text: p.toFixed(2), src: GGW_PB_SRC, kind: 'fvg', ctx: true });

/** The GG golden with a 📍 block on TWOP. `prices` = the 📍 lines on every TWOP frame; `firstPair` false drops GG's 🎾
 *  trigger / stop pair (the base case's room); `info` false serves no board words. */
function boardOf(o: { prices?: number[]; firstPair?: boolean; info?: boolean; block?: boolean } = {}): any {
  const b = clone(GOLD);
  const r = b.rows.find((x: any) => x.symbol === SYM);
  for (const f of r.frames) {
    let lines = f.tile.lines || [];
    if (o.firstPair === false) lines = lines.filter((l: any) => !(l.src === 'gg' && l.setup === 'reversal_squeeze' && !l.ctx));
    f.tile.lines = [...lines, ...(o.prices ?? []).map(pbLine)];
  }
  if (o.block !== false && (o.prices ?? []).length) r.pb_lines = clone(PB_BLOCK);
  if (o.info !== false) { b.info.pb_text = PB_TEXT; b.info.pb_toggle = clone(PB_TOGGLE); }
  return b;
}
function memStorage(seed: Record<string, string> = {}): Storage {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
let store: Storage;
let calls = 0;
async function mount(board: any, keepStore = false) {
  if (!keepStore) store = memStorage({ [GGW_FRAMES_KEY]: TFS.join(','), [GGW_STRETCH_FRAMES_KEY]: TFS.join(',') });
  vi.stubGlobal('localStorage', store);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    calls += 1;
    return (String(url).includes('gajjala_watch') || String(url).includes('gajjala-watch')
      ? { ok: true, status: 200, json: async () => clone(board) }
      : { ok: false, status: 404, json: async () => ({}) }) as unknown as Response;
  }));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /></MemoryRouter>);
  for (let i = 0; i < 4; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  return r;
}
const tileEl = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-tile-${s}"]`) as HTMLElement | null;
const svgOf = (root: ParentNode | null, tf: string) => (root ? root.querySelector(`.ggw-frame[data-tf="${tf}"] svg`) : null);
const lines = (el: ParentNode | null, tone: string) => (el ? el.querySelectorAll(`line[data-tone="${tone}"]`).length : 0);
/** The gutter labels (the line-label layer at the right edge), text → y. The time ticks / volume tick are left out. */
function labels(svg: Element | null): Map<string, number> {
  const out = new Map<string, number>();
  if (!svg) return out;
  for (const t of Array.from(svg.querySelectorAll('text'))) {
    const s = t.textContent || '';
    if (/^\d{2}:\d{2}$/.test(s) || /^[\d.]+[KM]?$/.test(s)) continue;
    out.set(s, Number(t.getAttribute('y')));
  }
  return out;
}
const counts = (el: ParentNode | null) => ({ gg_enter: lines(el, 'gg_enter'), gg_level: lines(el, 'gg_level'), stop: lines(el, 'stop') });
const openMenu = (id: string) => fireEvent.click(screen.getByTestId(`${id}-btn`));

beforeEach(() => { vi.useFakeTimers(); calls = 0; });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); document.body.style.overflow = ''; });

describe('📍 default ON — the lines draw beside GG\'s and now', () => {
  it('base case: 📍, now and gg_enter lines draw on every frame; the gutter prints "FVG x.xx" two label heights clear', async () => {
    const P = 1.47;   // under VWAP's label and every GG label, inside the candles
    const { container } = await mount(boardOf({ prices: [P], firstPair: false }));
    expect(store.getItem(GGW_PB_KEY)).toBeNull();   // nothing stored → the default
    const t = tileEl(container, SYM)!;
    for (const tf of TFS) {
      const svg = svgOf(t, tf);
      expect(svg, tf).not.toBeNull();
      expect(lines(svg, GGW_PB_TONE), tf).toBe(1);
      expect(lines(svg, 'now'), tf).toBe(1);
      expect(lines(svg, 'gg_enter'), tf).toBe(1);
    }
    const svg = svgOf(t, '5m')!;
    const lab = labels(svg);
    expect(lab.has(lbl(P))).toBe(true);
    const y = lab.get(lbl(P))!;
    const lineY = Number(svg.querySelector(`line[data-tone="${GGW_PB_TONE}"]`)!.getAttribute('y1'));
    expect(Math.abs(y - lineY)).toBeLessThan(6);   // at its own line, not shoved
    /* two label heights clear (lineLabels' minGap = 9.5 + 2) of every other gutter label */
    for (const [s, yy] of lab) if (s !== lbl(P)) expect(Math.abs(yy - y), s).toBeGreaterThanOrEqual(2 * 11.5);
    /* names without the block draw no 📍 line */
    for (const s of ['STEM', 'KFLY', 'INVD']) expect(lines(tileEl(container, s), GGW_PB_TONE), s).toBe(0);
  });

  /* a few cents from VWAP 1.73 / from the 9 EMA 1.87 */
  it.each([1.735, 1.86])('crowded [C1] at %s: the 📍 line draws, its label may be absent, every EMA / VWAP / now / GG label keeps its y', async (P) => {
    {
      const base = await mount(boardOf({}));
      const want = new Map<string, Map<string, number>>();
      for (const tf of TFS) want.set(tf, labels(svgOf(tileEl(base.container, SYM), tf)));
      cleanup();
      const { container } = await mount(boardOf({ prices: [P] }));
      const t = tileEl(container, SYM)!;
      for (const tf of TFS) {
        const svg = svgOf(t, tf);
        expect(lines(svg, GGW_PB_TONE), `${P} ${tf}`).toBe(1);
        const got = labels(svg);
        const w = want.get(tf)!;
        const curve = Array.from(w.keys()).filter((s) => /^(9 EMA|21 EMA|VWAP) /.test(s));
        /* the 5- / 15-min charts carry the curve labels (the 120-px 1-min drops some even without 📍) */
        if (tf !== '1m') expect(curve.length, `${P} ${tf}`).toBeGreaterThanOrEqual(2);
        if (tf === '5m') for (const k of ['9 EMA ', '21 EMA ', 'VWAP ']) expect(curve.some((s) => s.startsWith(k)), `${P} ${k}`).toBe(true);
        for (const [s, yy] of w) {
          expect(got.has(s), `${P} ${tf} ${s}`).toBe(true);
          expect(got.get(s), `${P} ${tf} ${s}`).toBeCloseTo(yy, 6);
        }
        for (const s of got.keys()) if (!w.has(s)) expect(s, `${P} ${tf}`).toBe(lbl(P));
      }
    }
  }, 30_000);
});

describe('📍 the words: menu, ⓘ, fold', () => {
  it('the ▾ menu shows the SERVED checkbox after 📊 (ticked); ⓘ prints the served pb_text; TWOP has the CLOSED fold', async () => {
    const { container } = await mount(boardOf({ prices: [1.58], firstPair: false }));
    openMenu('ggw-frames');
    const box = screen.getByTestId('ggw-frames-pblines') as HTMLInputElement;
    expect(box.checked).toBe(true);
    const item = box.closest('label')!;
    expect(item.textContent).toBe(PB_TOGGLE.label);
    expect(item.getAttribute('title')).toBe(PB_TOGGLE.title);
    expect(item.previousElementSibling).toHaveClass('ggw-frames-item--vp');
    expect(screen.getByTestId('ggw-info-pb').textContent).toBe(PB_TEXT);
    expect(screen.getByTestId('ggw-info-pb').closest('details.ggw-info')).not.toBeNull();
    const fold = container.querySelector(`[data-testid="ggw-pb-fold-${SYM}"]`) as HTMLDetailsElement;
    expect(fold.open).toBe(false);
    expect(fold.closest(`[data-testid="ggw-tile-${SYM}"]`)).not.toBeNull();
    expect(fold.querySelector('[data-testid="ggw-pb-title"]')!.textContent).toBe(PB_BLOCK.title);
    expect(Array.from(fold.querySelectorAll('[data-testid="ggw-pb-row"]')).map((p) => p.textContent))
      .toEqual(PB_BLOCK.rows.map((x) => x.text));
    expect(fold.querySelector('[data-testid="ggw-pb-note"]')).toBeNull();   // the Watch's note is null (the ⓘ has the rule)
    expect(container.querySelectorAll('.ggw-pb-fold')).toHaveLength(1);
  });

  it('⤢ shows the 📍 lines, the fold and its own checkbox', async () => {
    await mount(boardOf({ prices: [1.58], firstPair: false }));
    fireEvent.click(screen.getByTestId(`ggw-stretch-btn-${SYM}`));
    const root = document.querySelector('[data-testid="ggw-stretch"]') as HTMLElement;
    for (const tf of TFS) expect(lines(svgOf(root, tf), GGW_PB_TONE), tf).toBe(1);
    expect(root.querySelector(`[data-testid="ggw-pb-fold-${SYM}"]`)).not.toBeNull();
    openMenu('ggw-sframes');
    expect((screen.getByTestId('ggw-sframes-pblines') as HTMLInputElement).checked).toBe(true);
  });
});

describe('📍 untick → gone everywhere, GG untouched, remembered', () => {
  it('every alt_entry line, the fold and the rows go (board AND ⤢); GG counts unchanged; saved; a remount keeps it', async () => {
    const board = boardOf({ prices: [1.58], firstPair: false });
    const { container } = await mount(board);
    const before = counts(container);
    expect(before.gg_enter).toBeGreaterThan(0);
    expect(lines(container, GGW_PB_TONE)).toBe(TFS.length);
    const n0 = calls;
    openMenu('ggw-frames');
    fireEvent.click(screen.getByTestId('ggw-frames-pblines'));
    expect(calls).toBe(n0);   // a tick never fetches
    expect(store.getItem(GGW_PB_KEY)).toBe('0');
    expect(lines(container, GGW_PB_TONE)).toBe(0);
    expect(container.querySelector('.ggw-pb-fold')).toBeNull();
    expect(container.querySelector('[data-testid="ggw-pb"]')).toBeNull();
    expect(counts(container)).toEqual(before);
    for (const tf of TFS) expect(labels(svgOf(tileEl(container, SYM), tf)).has(lbl(1.58)), tf).toBe(false);
    /* ⤢ follows the same box */
    fireEvent.click(screen.getByTestId(`ggw-stretch-btn-${SYM}`));
    const root = document.querySelector('[data-testid="ggw-stretch"]') as HTMLElement;
    expect(lines(root, GGW_PB_TONE)).toBe(0);
    expect(root.querySelector('.ggw-pb-fold')).toBeNull();
    openMenu('ggw-sframes');
    expect((screen.getByTestId('ggw-sframes-pblines') as HTMLInputElement).checked).toBe(false);
    /* a remount reads the stored choice */
    cleanup();
    const again = await mount(board, true);
    expect(lines(again.container, GGW_PB_TONE)).toBe(0);
    expect(again.container.querySelector('.ggw-pb-fold')).toBeNull();
    expect(counts(again.container)).toEqual(before);
    openMenu('ggw-frames');
    const box = screen.getByTestId('ggw-frames-pblines') as HTMLInputElement;
    expect(box.checked).toBe(false);
    /* and a re-tick brings them back */
    fireEvent.click(box);
    expect(store.getItem(GGW_PB_KEY)).toBe('1');
    expect(lines(again.container, GGW_PB_TONE)).toBe(TFS.length);
  });
});

describe('📍 NEGATIVES', () => {
  it('pb_toggle / pb_text absent → no checkbox (board and ⤢), no ggw-info-pb; the served lines still draw', async () => {
    const { container } = await mount(boardOf({ prices: [1.58], firstPair: false, info: false }));
    openMenu('ggw-frames');
    expect(screen.getByTestId('ggw-frames-menu')).toBeInTheDocument();
    expect(screen.queryByTestId('ggw-frames-pblines')).toBeNull();
    expect(document.querySelector('.ggw-frames-item--pb')).toBeNull();
    expect(screen.queryByTestId('ggw-info-pb')).toBeNull();
    expect(lines(container, GGW_PB_TONE)).toBe(TFS.length);
    fireEvent.click(screen.getByTestId(`ggw-stretch-btn-${SYM}`));
    openMenu('ggw-sframes');
    expect(screen.queryByTestId('ggw-sframes-pblines')).toBeNull();
  });

  it('a board with no 📍 anywhere: no line, no fold, no drawer node, no checkbox, no ⓘ line', async () => {
    const { container } = await mount(boardOf({ info: false }));
    expect(lines(container, GGW_PB_TONE)).toBe(0);
    expect(container.querySelector('.ggw-pb-fold')).toBeNull();
    expect(container.querySelector('[data-testid="ggw-pb"]')).toBeNull();
    expect(screen.queryByTestId('ggw-info-pb')).toBeNull();
    openMenu('ggw-frames');
    expect(screen.queryByTestId('ggw-frames-pblines')).toBeNull();
  });

  it('a row with 📍 lines but no served block → lines draw, no fold (the fold reads the block only)', async () => {
    const { container } = await mount(boardOf({ prices: [1.58], firstPair: false, block: false }));
    expect(lines(container, GGW_PB_TONE)).toBe(TFS.length);
    expect(container.querySelector('.ggw-pb-fold')).toBeNull();
  });

  it('the landing face carries no 📍 word: outside <details> no node holds the served title, a row or pb_text', async () => {
    const { container } = await mount(boardOf({ prices: [1.58], firstPair: false }));
    const face = container.cloneNode(true) as HTMLElement;
    face.querySelectorAll('details, .ggw-drawer, .ggw-frames-menu').forEach((d) => d.remove());
    const text = face.textContent || '';
    for (const s of [PB_BLOCK.title, PB_TEXT, ...PB_BLOCK.rows.map((x) => x.text)]) expect(text).not.toContain(s);
  });
});
