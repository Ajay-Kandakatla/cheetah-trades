/* 📍 The 👀 Watch tile — pullback lines at the ONE draw seam and the CLOSED fold (2026-12-02, spec pblines rev 5 §3.4 /
 * §4.5, WP fe-ui). Ajay 2026-12-02: "...add good potential entry lines on these watch lists.. Like after pull backs like
 * now line vs Better entries based on the AMD or ICT type of logic please".
 *
 * TWOP's served row from the GG golden (the REAL payload.build output: GG's trigger / stop / pull-back lines on every
 * frame) plus a served-shaped 📍 block + one `src` "pb" line at the END of each frame's `lines` (spec §3.2 shape). Every
 * 📍 word here is a stand-in for a served string. PatternChart is the REAL one, wrapped by a spy that records the tile
 * it receives.
 * NEGATIVES: no provider → served lines drawn as is; ticked with no 📍 line → PatternChart gets the SAME tile object
 * (identity spy); unticked → a stable cached copy, GG's lines untouched; no block → no fold; the landing face carries no
 * 📍 word; `.ggw-prov` child count unchanged with GG's chip last; a frame with no bars draws no line and throws nothing;
 * the live tail keeps the 📍 line; `useGgwVpTile(` once in the tile file; the css has no nowrap; GgwPbLines.tsx types
 * no word but the glyph. */
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import golden from '../lib/__fixtures__/ggwGgEntry.golden.json';
import { parseGgw, type GgwBoard, type GgwFrame, type GgwRow } from '../lib/gajjalaWatch';
import type { GgwLiveBar } from '../lib/ggwLive';
import { GGW_PB_SRC, GGW_PB_TONE } from '../lib/ggwPbLines';
import { GgwPbCtx } from '../hooks/useGgwPbLines';

const spy = vi.hoisted(() => ({ tiles: [] as unknown[] }));
vi.mock('./PatternChart', async (orig) => {
  const m: any = await orig();
  const Real = m.PatternChart;
  return { ...m, PatternChart: (p: any) => { spy.tiles.push(p.tile); return <Real {...p} />; } };
});

import { Frame, GgwStretch, Tile } from './GajjalaWatchTile';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const noComments = (t: string) => t.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/[^\n]*/g, '$1');

const SYM = 'TWOP';
const PB_PX = 1.495;   // inside every TWOP frame's candles, midway between GG's 🎾 trigger 1.56 and its stop 1.43
const PB_LABEL = 'FVG 1.50';
const PB = {
  rows: [{ kind: 'fvg', text: 'served-pb-row FVG 1.50 under now' }, { kind: 'amd', text: 'served-pb-row AMD 1.47' }],
  title: 'served-pb-title 5-min chart, 11:45', as_of: '11:45',
};
const LEVELS = { state: 'ok', text: 'served-levels-line', title: 'served-levels-title' };
const NOTE = 'served-pb-note';
const pbLine = () => ({ price: PB_PX, label: PB_LABEL, tone: GGW_PB_TONE, text: '1.50', src: GGW_PB_SRC, kind: 'fvg', ctx: true });

/** TWOP's served row; `pb` adds the block + a 📍 line on every frame; `levels` the served 📐 line. */
function row(o: { pb?: boolean; levels?: boolean; bars?: boolean } = {}): GgwRow {
  const raw = clone(golden) as any;
  raw.rows = raw.rows.filter((r: any) => r.symbol === SYM);
  const r = raw.rows[0];
  if (o.levels !== false) r.levels = LEVELS;
  if (o.pb !== false) {
    r.pb_lines = clone(PB);
    for (const f of r.frames) f.tile.lines = [...(f.tile.lines || []), pbLine()];
  }
  if (o.bars === false) for (const f of r.frames) { f.tile.bars = []; f.tile.curves = []; }
  return (parseGgw(raw) as GgwBoard).rows[0];
}
const frame5 = (r: GgwRow): GgwFrame => r.frames.find((f) => f.tf === '5m')!;
const ctxWrap = (on: boolean | null, node: ReactNode, note: string | null = NOTE) => (
  <MemoryRouter>{on === null ? node : <GgwPbCtx.Provider value={{ on, note }}>{node}</GgwPbCtx.Provider>}</MemoryRouter>);
const tile = (r: GgwRow, on: boolean | null = true, extra: Record<string, unknown> = {}) => render(
  ctxWrap(on, <Tile row={r} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false}
                    onRemove={() => {}} onStretch={() => {}} {...extra} />),
);
const pbSvg = (el: ParentNode) => el.querySelectorAll(`line[data-tone="${GGW_PB_TONE}"]`);
const tones = (el: ParentNode, t: string) => el.querySelectorAll(`line[data-tone="${t}"]`).length;
const gutter = (el: ParentNode) => Array.from(el.querySelectorAll('svg text')).map((t) => t.textContent || '');

afterEach(() => { cleanup(); spy.tiles.length = 0; vi.unstubAllGlobals(); vi.restoreAllMocks(); document.body.style.overflow = ''; });

describe('📍 Frame — the ONE draw seam', () => {
  it('NEGATIVE no provider (a bare Frame) → the served tile itself, 📍 line + its gutter label drawn', () => {
    const f = frame5(row());
    const { container } = render(ctxWrap(null, <Frame f={f} phone={false} fit={false} />));
    expect(Object.is(spy.tiles.at(-1), f.tile)).toBe(true);
    expect(pbSvg(container)).toHaveLength(1);
    expect(gutter(container)).toContain(PB_LABEL);
  });

  it('NEGATIVE ticked with no 📍 line → PatternChart receives the SAME tile object as before this change (identity spy)', () => {
    const f = frame5(row({ pb: false }));
    const { rerender } = render(ctxWrap(true, <Frame f={f} phone={false} fit={false} />));
    expect(Object.is(spy.tiles.at(-1), f.tile)).toBe(true);
    rerender(ctxWrap(true, <Frame f={f} phone={false} fit={false} />));
    expect(Object.is(spy.tiles.at(-1), f.tile)).toBe(true);
    /* unticked with nothing to hide → still the same object */
    rerender(ctxWrap(false, <Frame f={f} phone={false} fit={false} />));
    expect(Object.is(spy.tiles.at(-1), f.tile)).toBe(true);
  });

  it('ticked with a 📍 line → the same served tile; unticked → a stable copy without ONLY the src "pb" lines', () => {
    const f = frame5(row());
    const { container, rerender } = render(ctxWrap(true, <Frame f={f} phone={false} fit={false} />));
    expect(Object.is(spy.tiles.at(-1), f.tile)).toBe(true);
    const gg = { gg_enter: tones(container, 'gg_enter'), gg_level: tones(container, 'gg_level'), stop: tones(container, 'stop') };
    expect(gg.gg_enter + gg.gg_level).toBeGreaterThan(0);
    rerender(ctxWrap(false, <Frame f={f} phone={false} fit={false} />));
    const off = spy.tiles.at(-1) as any;
    expect(Object.is(off, f.tile)).toBe(false);
    expect(off.lines.some((l: any) => l.src === GGW_PB_SRC)).toBe(false);
    const kept = f.tile.lines!.filter((l) => l.src !== GGW_PB_SRC);
    expect(off.lines).toHaveLength(kept.length);
    off.lines.forEach((l: unknown, i: number) => expect(Object.is(l, kept[i])).toBe(true));
    expect(f.tile.lines!.some((l) => l.src === GGW_PB_SRC)).toBe(true);   // the served tile is never mutated
    expect(pbSvg(container)).toHaveLength(0);
    expect(gutter(container)).not.toContain(PB_LABEL);
    expect({ gg_enter: tones(container, 'gg_enter'), gg_level: tones(container, 'gg_level'), stop: tones(container, 'stop') })
      .toEqual(gg);
    rerender(ctxWrap(false, <Frame f={f} phone={false} fit={false} />));
    expect(Object.is(spy.tiles.at(-1), off)).toBe(true);   // the cached copy — PatternChart's memo holds
  });

  it('NEGATIVE the live tail (a forming bar after the last served bucket) keeps the 📍 line', () => {
    const f = frame5(row());
    const last = f.axis!.x[f.axis!.x.length - 1];
    const live: GgwLiveBar[] = [{ bucket: last + 1, o: 1.87, h: 1.88, l: 1.86, c: 1.875, v: 5000, as_of: 0 }];
    const { container, rerender } = render(ctxWrap(true, <Frame f={f} phone={false} fit={false} />));
    expect(pbSvg(container)).toHaveLength(1);
    rerender(ctxWrap(true, <Frame f={f} phone={false} fit={false} live={live} />));
    const t = spy.tiles.at(-1) as any;
    expect(t.bars).toHaveLength(f.tile.bars.length + 1);   // the tick really landed
    expect(t.lines.filter((l: any) => l.src === GGW_PB_SRC)).toHaveLength(1);
    expect(pbSvg(container)).toHaveLength(1);
    expect(gutter(container)).toContain(PB_LABEL);
  });

  it('NEGATIVE a frame with no bars → no chart line; nothing throws', () => {
    const f = frame5(row({ bars: false }));
    expect(f.tile.lines!.some((l) => l.src === GGW_PB_SRC)).toBe(true);
    const { container } = render(ctxWrap(true, <Frame f={f} phone={false} fit={false} />));
    expect(pbSvg(container)).toHaveLength(0);
  });
});

describe('📍 Tile — the CLOSED fold after the 📐 levels line (non-compact)', () => {
  it('the fold is closed, right after the levels line, its summary the one glyph; opening shows title, rows, ctx.note', () => {
    const r = row();
    const { container } = tile(r);
    const fold = container.querySelector(`[data-testid="ggw-pb-fold-${SYM}"]`) as HTMLDetailsElement;
    expect(fold).not.toBeNull();
    expect(fold.tagName).toBe('DETAILS');
    expect(fold.open).toBe(false);
    expect(fold.hasAttribute('open')).toBe(false);
    expect(fold.previousElementSibling?.getAttribute('data-testid')).toBe(`ggw-levels-${SYM}`);
    const sum = fold.querySelector('summary')!;
    expect(sum.textContent).toBe('📍');
    expect(sum.getAttribute('title')).toBe(PB.title);
    fireEvent.click(sum);
    expect(fold.querySelector('[data-testid="ggw-pb-title"]')!.textContent).toBe(PB.title);
    expect(Array.from(fold.querySelectorAll('[data-testid="ggw-pb-row"]')).map((p) => p.textContent))
      .toEqual(PB.rows.map((x) => x.text));
    expect(fold.querySelector('[data-testid="ggw-pb-note"]')!.textContent).toBe(NOTE);
    expect(container.querySelectorAll('[data-testid="ggw-pb"]')).toHaveLength(1);
  });

  it('no provider → the fold shows (served as is), with no note', () => {
    const { container } = tile(row(), null);
    const fold = container.querySelector(`[data-testid="ggw-pb-fold-${SYM}"]`)!;
    expect(fold).not.toBeNull();
    expect(fold.querySelector('[data-testid="ggw-pb-note"]')).toBeNull();
  });

  it('NEGATIVE unticked → no fold and no 📍 line on any frame', () => {
    const { container } = tile(row(), false);
    expect(container.querySelector(`[data-testid="ggw-pb-fold-${SYM}"]`)).toBeNull();
    expect(container.querySelector('[data-testid="ggw-pb"]')).toBeNull();
    expect(pbSvg(container)).toHaveLength(0);
  });

  it('NEGATIVE pb_lines absent → no fold, no drawer node; without a levels line the fold still mounts once', () => {
    const a = tile(row({ pb: false }));
    expect(a.container.querySelector('.ggw-pb-fold')).toBeNull();
    expect(a.container.querySelector('[data-testid="ggw-pb"]')).toBeNull();
    cleanup();
    const b = tile(row({ levels: false }));
    expect(b.container.querySelectorAll('.ggw-pb-fold')).toHaveLength(1);
  });

  it('NEGATIVE the landing face carries no 📍 word: outside <details> no node holds the served title or a row text', () => {
    const { container } = tile(row());
    const face = container.cloneNode(true) as HTMLElement;
    face.querySelectorAll('details, .ggw-drawer').forEach((d) => d.remove());
    const text = face.textContent || '';
    expect(text).not.toContain(PB.title);
    for (const x of PB.rows) expect(text).not.toContain(x.text);
    /* the only 📍 trace on the face is the chart's own gutter label */
    expect(Array.from(face.querySelectorAll('[title]')).map((e) => e.getAttribute('title'))).not.toContain(PB.title);
  });

  it('NEGATIVE a compact tile mounts no fold (its rows live in the ⋯ drawer); .ggw-prov child count unchanged, GG chip last', () => {
    const without = tile(row({ pb: false }), true, { compact: true });
    const prov0 = without.container.querySelector(`[data-testid="ggw-prov-${SYM}"]`)!;
    const n0 = prov0.children.length;
    expect(prov0.lastElementChild!.getAttribute('data-testid')).toBe(`ggw-ggentry-${SYM}`);
    cleanup();
    const { container } = tile(row(), true, { compact: true });
    expect(container.querySelector('.ggw-pb-fold')).toBeNull();
    const prov = container.querySelector(`[data-testid="ggw-prov-${SYM}"]`)!;
    expect(prov.children.length).toBe(n0);
    expect(prov.lastElementChild!.getAttribute('data-testid')).toBe(`ggw-ggentry-${SYM}`);
    expect(prov.querySelector('[data-testid="ggw-pb"]')).toBeNull();
    /* the drawer carries the rows instead */
    expect(container.querySelector(`[data-testid="ggw-drawer-${SYM}"] [data-testid="ggw-pb"]`)).not.toBeNull();
  });

  it('⤢ GgwStretch (compact) shows the 📍 lines and the drawer rows', () => {
    const r = row();
    act(() => {
      render(ctxWrap(true, <GgwStretch row={r} phone={false} removeLabel="Remove" onClose={() => {}}
                                       onStep={null} compact />));
    });
    const root = document.querySelector('[data-testid="ggw-stretch"]') as HTMLElement;
    expect(root).not.toBeNull();
    expect(pbSvg(root).length).toBe(r.frames.length);
    const drawer = root.querySelector(`[data-testid="ggw-drawer-${SYM}"]`) as HTMLElement;
    expect(drawer.hidden).toBe(false);
    expect(Array.from(drawer.querySelectorAll('[data-testid="ggw-pb-row"]')).map((p) => p.textContent))
      .toEqual(PB.rows.map((x) => x.text));
  });
});

describe('📍 source guards', () => {
  it('useGgwVpTile( and useGgwPbTile( each appear exactly once in GajjalaWatchTile.tsx; PatternChart draws pbTile', async () => {
    const src = noComments(await readSource('src/components/GajjalaWatchTile.tsx'));
    expect(src.split('useGgwVpTile(').length - 1).toBe(1);
    expect(src.split('useGgwPbTile(').length - 1).toBe(1);
    expect(src).toContain('useGgwPbTile(vpTile)');
    expect(src).toContain('<PatternChart tile={pbTile}');
    expect(src).not.toContain('<PatternChart tile={vpTile}');
  });

  it('GgwPbLines.tsx types no word: no JSX text, the one string literal shown is the glyph 📍', async () => {
    const src = noComments(await readSource('src/components/GgwPbLines.tsx'))
      .split('\n').filter((l) => !l.trim().startsWith('import ')).join('\n');
    /* JSX text between tags: nothing but whitespace / expressions */
    const jsxText = Array.from(src.matchAll(/(?<![=])>([^<>{}]*)</g)).map((m) => m[1].trim()).filter(Boolean);
    expect(jsxText).toEqual([]);
    /* every {'…'} literal is the glyph */
    expect(Array.from(src.matchAll(/\{'([^']*)'\}/g)).map((m) => m[1])).toEqual(['📍']);
    /* every other quoted literal is a class name / testid (lower-case, digits, dashes, spaces) */
    const lits = Array.from(src.matchAll(/(["'])([^"'\n]*)\1/g)).map((m) => m[2]).filter((s) => s !== '📍');
    for (const s of lits) expect(s, s).toMatch(/^[a-z0-9 -]*$/);
    /* no literal title / aria-label attribute */
    expect(src).not.toMatch(/(title|aria-label)="/);
  });

  it('ggwPbLines.css: wraps (430 px) — no nowrap, no fixed height / width; touches no .ggw-prov or GG-entry rule', async () => {
    const css = noComments(await readSource('src/styles/ggwPbLines.css'));
    expect(css).not.toMatch(/nowrap/);
    expect(css).not.toMatch(/(^|[;{\s])(height|width|min-width:\s*[1-9])\s*:/);
    expect(css).not.toMatch(/\.ggw-prov|\.ggw-gg/);
    expect(css).toMatch(/\.ggw-pb-fold\s*\{[^}]*max-width:\s*100%/);
    expect(css).toMatch(/overflow-wrap:\s*anywhere/);
    expect(await readSource('src/components/GgwPbLines.tsx')).toContain("import '../styles/ggwPbLines.css';");
  });
});
