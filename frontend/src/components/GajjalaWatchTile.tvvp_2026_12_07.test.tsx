/* ⇄📊 The served volume profile reaches the TV chart from the Watch tile (2026-12-07, spec tvvp §3.4 / §4 WP-B).
 * Ajay 2026-12-07: "Also anyway to see volume profile from our Trading view chart?"
 * `./TvcChart` is mocked with a stub that records its props. REAL: the night fixture (written by the backend's real
 * payload.build) → parseGgw → Tile inside the board's GgwVpCtx → the chart's `vprofile` IS that row's parsed object.
 * NEGATIVES: the 📊 tick off → null; no GgwVpCtx (every 🚩 card grid except 🅰️ Past A+) with a forged row `vprofile` → null; the House
 * pick → no TV chart and the House frame still draws `ggw-vp` (House unchanged); a row the map lacks → null; the raw
 * source keeps ONE House hook call and threads `vprofile=` on TvcHost. */
import { act, cleanup, render } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Tile } from './GajjalaWatchTile';
import { GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { parseGgw, type GgwRow } from '../lib/gajjalaWatch';
import { ggwVpBySymbol } from '../lib/ggwVProfile';
import { GgwVpCtx, type GgwVpCtxValue } from '../hooks/useGgwVProfile';
import { TvcScopeContext, resetTvcStoreForTests, type TvcScopeValue } from '../lib/tvcStore';
import { tvcPickForTests } from '../test/tvcPick';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

const chart = vi.hoisted(() => ({ props: [] as any[] }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => {
    chart.props.push(p);
    return <div data-testid={`tvc-chart-${p.symbol}`} />;
  },
}));

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const NIGHT: any = JSON.parse(await readRepo('src/components/__fixtures__/gajjala_watch_night_2026_12_06.json'));
const TILE_SRC = await readRepo('src/components/GajjalaWatchTile.tsx');
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

/** The board's own parse of the REAL payload, fresh per call (identity per parse, like a board GET). */
const rowsOf = (): GgwRow[] => (parseGgw(clone(NIGHT.at_night)) as any).rows as GgwRow[];
const withVp = (rows: GgwRow[]): GgwRow => rows.find((r) => r.vprofile && r.state === 'ok') ?? rows.find((r) => r.vprofile)!;

const WATCH: TvcScopeValue = { on: true, watch: true, owner: false };
type TP = Partial<Parameters<typeof Tile>[0]>;
const el = (r: GgwRow, p: TP = {}) => (
  <Tile row={r} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false} {...p} />
);
function mount(r: GgwRow, vp: GgwVpCtxValue | 'none', p: TP = {}) {
  const inner: ReactNode = vp === 'none' ? el(r, p) : <GgwVpCtx.Provider value={vp}>{el(r, p)}</GgwVpCtx.Provider>;
  return render(<MemoryRouter><TvcScopeContext.Provider value={WATCH}>{inner}</TvcScopeContext.Provider></MemoryRouter>);
}
function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; } };
}
/** The lazy TvcChart chunk resolves inside act (no stray state update outside it). */
const settle = () => act(async () => { await vi.dynamicImportSettled(); await new Promise((res) => setTimeout(res, 0)); });
const lastVp = (sym: string) => chart.props.filter((p) => p.symbol === sym).at(-1)?.vprofile;

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }) as unknown as Response));
  tvcPickForTests('tv');
  chart.props.length = 0;
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); });

describe('⇄📊 Tile → TvcHost → TvcChart: the served profile (REAL night payload)', () => {
  it('the fixture carries a served block (the real payload, parsed)', () => {
    const r = withVp(rowsOf());
    expect(r).toBeTruthy();
    expect(r.vprofile!.rows.length).toBeGreaterThan(0);
  });
  it('REAL: inside the board GgwVpCtx (on) the chart gets THAT row\'s parsed object (identity)', async () => {
    const rows = rowsOf();
    const r = withVp(rows);
    mount(r, { on: true, by: ggwVpBySymbol(rows) });
    await settle();
    expect(chart.props.length).toBeGreaterThan(0);
    expect(lastVp(r.symbol)).toBe(r.vprofile);
  });
  it('NEGATIVE: 📊 tick off (on:false) → the chart gets null', async () => {
    const rows = rowsOf();
    const r = withVp(rows);
    mount(r, { on: false, by: ggwVpBySymbol(rows) });
    await settle();
    expect(chart.props.length).toBeGreaterThan(0);
    expect(lastVp(r.symbol)).toBeNull();
  });
  it('NEGATIVE: the symbol is missing from the board map → null (never the row field read directly)', async () => {
    const rows = rowsOf();
    const r = withVp(rows);
    mount(r, { on: true, by: {} });
    await settle();
    expect(lastVp(r.symbol)).toBeNull();
  });
  // REWORDED 2026-12-15 (spec aplusvp §4 fe-wire): the 🅰️ Past A+ card grid now provides a GgwVpCtx; every other 🚩 card grid still does not.
  it('NEGATIVE: no GgwVpCtx (every 🚩 card grid except 🅰️ Past A+: stack, GGC_STRETCH_ORDER) with a row carrying a forged vprofile → null', async () => {
    const r = withVp(rowsOf());
    expect(r.vprofile).toBeTruthy();                                   // the forge is real: the row DOES carry one
    mount(r, 'none', { stack: true, frames: [...GGC_STRETCH_ORDER] } as TP);
    await settle();
    expect(chart.props.length).toBeGreaterThan(0);
    expect(lastVp(r.symbol)).toBeNull();
  });
  // ADDED 2026-12-15 (spec aplusvp §4 fe-wire): Ajay "Can I get volume profile in past A+ too please default on on all the charts".
  it('the card-grid mount (stack, GGC_STRETCH_ORDER) inside a GgwVpCtx (what the 🅰️ Past A+ board provides) → the chart gets that object', async () => {
    const rows = rowsOf();
    const r = withVp(rows);
    const prof = r.vprofile!;
    const { vprofile: _drop, ...bare } = r;                            // the card row never carries it — the context does
    mount(bare as GgwRow, { on: true, by: { [r.symbol]: prof } }, { stack: true, frames: [...GGC_STRETCH_ORDER] } as TP);
    await settle();
    expect(chart.props.length).toBeGreaterThan(0);
    expect(lastVp(r.symbol)).toBe(prof);
  });
  it('NEGATIVE: the House pick → no TV chart, and the House frame still draws ggw-vp (House unchanged)', async () => {
    tvcPickForTests('house');
    const rows = rowsOf();
    const r = withVp(rows);
    const v = mount(r, { on: true, by: ggwVpBySymbol(rows) });
    await settle();
    expect(chart.props).toHaveLength(0);
    expect(v.container.querySelector('[data-testid^="tvc-wrap-"]')).toBeNull();
    expect(v.container.querySelectorAll('[data-testid="ggw-vp"]').length).toBeGreaterThan(0);
  });
  it('NEGATIVE: the House pick with 📊 off → no ggw-vp either (the one tick governs both)', async () => {
    tvcPickForTests('house');
    const rows = rowsOf();
    const v = mount(withVp(rows), { on: false, by: ggwVpBySymbol(rows) });
    expect(v.container.querySelectorAll('[data-testid="ggw-vp"]')).toHaveLength(0);
  });
});

describe('⇄📊 source pins', () => {
  it('GajjalaWatchTile.tsx: the House hook call appears exactly once; TvcHost carries vprofile=', () => {
    expect(TILE_SRC.split('useGgwVpTile(').length - 1).toBe(1);
    expect(TILE_SRC).toMatch(/<TvcHost\b[^>]*\bvprofile=\{/);
    expect(TILE_SRC).toMatch(/useGgwVpOf\(row\.symbol\)/);
  });
  it('NEGATIVE: the tile never reads row.vprofile for the TV chart directly, never re-bins, no "bounce" word', () => {
    expect(TILE_SRC).not.toMatch(/vprofile=\{row\.vprofile\}/);
    expect(TILE_SRC).not.toMatch(/PROFILE_BUCKETS|VALUE_AREA_PCT/);
    expect(TILE_SRC).not.toMatch(/bounc/i);
  });
});
