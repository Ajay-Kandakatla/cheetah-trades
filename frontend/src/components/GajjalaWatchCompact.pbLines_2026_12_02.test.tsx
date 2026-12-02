/* 📍 The compact 👀 Watch tile's ⋯ drawer — pullback-lines rows (2026-12-02, spec pblines rev 5 §3.4 / §4.5, WP fe-ui).
 * Ajay 2026-12-02: "...add good potential entry lines on these watch lists.. Like after pull backs like now line vs
 * Better entries based on the AMD or ICT type of logic please".
 * GgwDrawer prints the row's SERVED title + rows verbatim, with NO note, in the order GG rows → … → 📍 rows → the 📐
 * levels line. TWOP's served row from the GG golden (a real GG block) + a served-shaped 📍 block; every 📍 word here is a
 * stand-in for a served one.
 * NEGATIVES: no block → no drawer node; the board's 📍 box unticked → no rows; no provider → shown as served; a junk
 * served block (parsed null) → nothing; GgwProvLine is NOT edited — same child count with the block, GG's chip last. */
import { cleanup, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import type { ReactNode } from 'react';
import golden from '../lib/__fixtures__/ggwGgEntry.golden.json';
import { parseGgw, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';
import { GgwPbCtx } from '../hooks/useGgwPbLines';
import { GgwDrawer, GgwProvLine } from './GajjalaWatchCompact';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const SYM = 'TWOP';
const PB = {
  rows: [{ kind: 'fvg', text: 'served-pb-row one' }, { kind: 'amd', text: 'served-pb-row two' }],
  title: 'served-pb-title', as_of: '11:45',
};
const LEVELS = { state: 'ok', text: 'served-levels-line', title: null };
const NONE = Symbol('no pb_lines key');
function row(pb: unknown = PB): GgwRow {
  const raw = clone(golden) as any;
  raw.rows = raw.rows.filter((r: any) => r.symbol === SYM);
  raw.rows[0].levels = LEVELS;
  if (pb !== NONE) raw.rows[0].pb_lines = clone(pb);
  return (parseGgw(raw) as GgwBoard).rows[0];
}
const wrap = (on: boolean | null, node: ReactNode) => (on === null ? node
  : <GgwPbCtx.Provider value={{ on, note: 'served-note-not-for-the-drawer' }}>{node}</GgwPbCtx.Provider>);
const drawer = (r: GgwRow, on: boolean | null = true) =>
  render(wrap(on, <GgwDrawer row={r} open />)).container.querySelector(`[data-testid="ggw-drawer-${SYM}"]`) as HTMLElement;
const ids = (el: HTMLElement) => Array.from(el.querySelectorAll('[data-testid]')).map((e) => e.getAttribute('data-testid'));

afterEach(() => { cleanup(); });

describe('📍 GgwDrawer — the served rows right before the 📐 levels line', () => {
  it('prints the served title + rows verbatim, no note, in the order GG rows → 📍 → levels', () => {
    const r = row();
    expect(r.gg_entry?.rows.length).toBeGreaterThan(0);
    const d = drawer(r);
    const pb = d.querySelector('[data-testid="ggw-pb"]') as HTMLElement;
    expect(pb).not.toBeNull();
    expect(pb.className).toBe('ggw-drawer-row ggw-pb');
    expect(pb.querySelector('[data-testid="ggw-pb-title"]')!.textContent).toBe(PB.title);
    expect(Array.from(pb.querySelectorAll('[data-testid="ggw-pb-row"]')).map((p) => p.textContent))
      .toEqual(PB.rows.map((x) => x.text));
    expect(pb.querySelector('[data-testid="ggw-pb-note"]')).toBeNull();
    expect(d.textContent).not.toContain('served-note-not-for-the-drawer');
    expect(pb.nextElementSibling?.getAttribute('data-testid')).toBe(`ggw-levels-${SYM}`);
    const order = ids(d);
    const lastGg = order.lastIndexOf('ggw-ggentry-row') >= 0 ? Math.max(order.lastIndexOf('ggw-ggentry-row'),
      order.lastIndexOf('ggw-ggentry-note')) : -1;
    expect(lastGg).toBeGreaterThanOrEqual(0);
    expect(order.indexOf('ggw-pb')).toBeGreaterThan(lastGg);
    expect(order.indexOf(`ggw-levels-${SYM}`)).toBeGreaterThan(order.lastIndexOf('ggw-pb-row'));
    expect(d.querySelectorAll('[data-testid="ggw-pb"]')).toHaveLength(1);
  });

  it('no provider → the rows show as served', () => {
    const d = drawer(row(), null);
    expect(d.querySelectorAll('[data-testid="ggw-pb-row"]')).toHaveLength(PB.rows.length);
  });

  it('NEGATIVE the board\'s 📍 box unticked → no 📍 node; the GG rows and the levels line stay', () => {
    const d = drawer(row(), false);
    expect(d.querySelector('[data-testid="ggw-pb"]')).toBeNull();
    expect(d.querySelectorAll('[data-testid="ggw-ggentry-row"]').length).toBeGreaterThan(0);
    expect(d.querySelector(`[data-testid="ggw-levels-${SYM}"]`)).not.toBeNull();
  });

  it('NEGATIVE no block, or a junk served block → no 📍 node; the drawer is otherwise identical', () => {
    const base = drawer(row(NONE)).outerHTML;
    expect(base).not.toContain('ggw-pb');
    cleanup();
    const junk = row({ rows: [{ text: 7 }], title: 'x' });
    expect(junk.pb_lines).toBeNull();
    expect(drawer(junk).outerHTML).toBe(base);
    cleanup();
    expect(drawer(row(NONE), false).outerHTML).toBe(base);
  });
});

describe('📍 NEGATIVE GgwProvLine is untouched', () => {
  it('with pb_lines the .ggw-prov row has the same children and GG\'s chip is still the last child', () => {
    const a = render(<GgwProvLine row={row(NONE)} />).container.querySelector(`[data-testid="ggw-prov-${SYM}"]`)!;
    const before = a.outerHTML;
    const n = a.children.length;
    cleanup();
    const b = render(<GgwProvLine row={row()} />).container.querySelector(`[data-testid="ggw-prov-${SYM}"]`)!;
    expect(b.children.length).toBe(n);
    expect(b.lastElementChild!.getAttribute('data-testid')).toBe(`ggw-ggentry-${SYM}`);
    expect(b.outerHTML).toBe(before);
  });

  it('the source: GgwProvLine names nothing 📍; the drawer mounts GgwPbDrawerRows right before GgwLevelsLine', async () => {
    const src = await readSource('src/components/GajjalaWatchCompact.tsx');
    const prov = src.slice(src.indexOf('export function GgwProvLine'), src.indexOf('export function GgwDrawer'));
    expect(prov).not.toMatch(/GgwPb|pb_lines/);
    expect(src).toMatch(/<GgwPbDrawerRows row=\{row\} \/>\s*\n\s*<GgwLevelsLine row=\{row\} \/>/);
    expect(src.split('<GgwPbDrawerRows').length - 1).toBe(1);
  });
});
