/* ⇄ The TV-style chart on the shared tile.
 * 2026-12-06 (spec tvchart rev 2 §3.6, WP fe-mount) — Ajay: "Give me a toggle for traderview.. I will add the indicators
 * manually. but I want you to hook up our massive data in to trader view."
 * 2026-12-07 (spec tvdefault rev 2 §3.8 / §4.3, WP fe-mount; re-pinned IN PLACE — the file name is contract-pinned) —
 * Ajay: "Can you default trading view on the top not the button on the chart itself the house button but on the top." ·
 * "Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it".
 * `./TvcChart` is mocked with a stub that prints its `symbol` and JSON.stringify(levels) and records its props. The page's
 * TvcScopeContext is given per test. NEGATIVES FIRST: no provider / `on` false / no owner signal / denied → the House
 * frames, no tvc node, zero fetches; no per-card chip in either branch; a pending tile never gets a TV chart; a row from
 * another session gets the TV chart with NO level; no switch inside the ⤢ view. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GgwStretch, Tile } from './GajjalaWatchTile';
import { GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { parseGgw, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';
import { TvcScopeContext, resetTvcStoreForTests, tvcDeny, useTvcChart, type TvcScopeValue } from '../lib/tvcStore';
import { TVC_WORDS, tvcTickOf } from '../lib/tvcBars';
import { tvcLevelsOf } from '../lib/tvcLevels';
import { tvcPickForTests } from '../test/tvcPick';
import type { GgwLiveSym } from '../lib/ggwLive';

const chart = vi.hoisted(() => ({ props: [] as any[], throwFor: new Set<string>() }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => {
    chart.props.push(p);
    if (chart.throwFor.has(p.symbol)) throw new Error('engine boom');
    return (
      <div data-testid={`tvc-chart-${p.symbol}`} data-big={p.big ? '1' : '0'}>
        {`${p.symbol} ${JSON.stringify(p.levels)}`}
      </div>
    );
  },
}));

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const noComments = (t: string) => t.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/[^\n]*/g, '$1');

/** A card's served lines, the shape of backend gajjala/tab.py _tile_lines (copied, never computed). */
const CARD_LINES = [
  { price: 3.61, label: 'TRIGGER 3.61', tone: 'buy', text: '3.61' },
  { price: 3.4, label: 'STOP 3.40', tone: 'stop', text: '3.40' },
];

const S = (fixture as any).rows[0].symbol as string;
function row(sym = S, o: { lines?: unknown[]; from_session?: string | null } = {}): GgwRow {
  const raw = clone(fixture) as any;
  const r = raw.rows[0];
  for (const f of r.frames) if (f.tf === '3m') { f.tf = '15m'; f.label = '15-min'; }
  const served = ['1m', '5m', '15m'];
  r.frames.sort((a: any, b: any) => served.indexOf(a.tf) - served.indexOf(b.tf));
  r.symbol = sym;
  for (const f of r.frames) { f.tile.symbol = sym; if (o.lines) f.tile.lines = clone(o.lines); }
  if (o.from_session !== undefined) r.from_session = o.from_session;
  raw.rows = [r];
  return (parseGgw(raw) as GgwBoard).rows[0];
}
const pendingRow = (sym = S): GgwRow =>
  ({ ...row(sym), state: 'pending', text: 'stub served pending words', frames: [], rang: [], from_session: null, as_of_et: null, stale: false });

const WATCH: TvcScopeValue = { on: true, watch: true, owner: false };
const OWNER: TvcScopeValue = { on: true, watch: false, owner: true };
type TP = Partial<Parameters<typeof Tile>[0]>;
const el = (r: GgwRow, p: TP = {}) => (
  <Tile row={r} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false} {...p} />
);
/** NONE = no TvcScopeContext provider at all (a default parameter would swallow `undefined`). */
const NONE = 'none' as const;
type Scope = TvcScopeValue | null | typeof NONE;
const wrap = (scope: Scope, node: ReactNode) => (
  <MemoryRouter>{scope === NONE ? node : <TvcScopeContext.Provider value={scope}>{node}</TvcScopeContext.Provider>}</MemoryRouter>
);
const tile = (r: GgwRow, p: TP = {}, scope: Scope = WATCH) => render(wrap(scope, el(r, p)));
const runSlot = (open: boolean) => ({ button: <button type="button" data-testid="run-b">▶</button>,
  panel: <aside data-testid="run-p" />, open });
const tfs = (root: ParentNode) => Array.from(root.querySelectorAll('figure.ggw-frame')).map((f) => f.getAttribute('data-tf'));
const flips = () => document.querySelectorAll('[data-testid^="tvc-flip-"], .tvc-flip');
const wraps = () => document.querySelectorAll('[data-testid^="tvc-wrap-"]');
function resp(j: unknown, ok = true) { return { ok, json: async () => j } as unknown as Response; }
/** A quiet fetch for the Watch head's own chips (short interest etc.) — never the network. */
const quietFetch = () => { const f = vi.fn(async () => resp({ state: 'error' }, false)); vi.stubGlobal('fetch', f); return f; };
function pick(c: 'tv' | 'house') {
  const h = renderHook(() => useTvcChart());
  act(() => h.result.current.setChart(c));
  h.unmount();
}

function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; } };
}

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  resetTvcStoreForTests();
  chart.props.length = 0;
  chart.throwFor.clear();
});
afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); document.body.style.overflow = '';
  resetTvcStoreForTests();
});

describe('scope gate — NEGATIVE first: a tile the page does not allow draws the House frames and asks nothing', () => {
  const cases: Array<[string, Scope]> = [
    ['no provider', NONE],
    ['a null provider value', null],
    ['on: false', { on: false, watch: true, owner: true }],
    ['on, not the Watch, not the owner', { on: true, watch: false, owner: false }],
  ];
  for (const [name, scope] of cases) {
    it(`NEGATIVE: ${name} → House frames, zero tvc nodes, zero fetches, TvcChart never mounted (board + stack tiles)`, () => {
      const f = vi.fn(); vi.stubGlobal('fetch', f);
      const a = tile(row(), {}, scope);
      expect(tfs(a.container)).toEqual(['1m', '5m', '15m']);
      expect(a.container.innerHTML).not.toContain('tvc-');
      a.unmount();
      const b = tile(row(), { stack: true, order: GGC_STRETCH_ORDER }, scope);
      expect(tfs(b.container)).toEqual(['15m', '5m', '1m']);
      expect(b.container.innerHTML).not.toContain('tvc-');
      expect(f).not.toHaveBeenCalled();
      expect(chart.props).toHaveLength(0);
    });
  }
  it('{on, owner: true} (🚩 Gajjala\'s for the owner) → TV; {on, watch: true} → TV — with no tap', async () => {
    quietFetch();
    const a = tile(row(), { stack: true, order: GGC_STRETCH_ORDER }, OWNER);
    expect(screen.getByTestId(`tvc-wrap-${S}`)).toBeTruthy();
    expect(tfs(a.container)).toEqual([]);
    a.unmount();
    tile(row(), {}, WATCH);
    expect(screen.getByTestId(`tvc-wrap-${S}`)).toBeTruthy();
    expect(await screen.findByTestId(`tvc-chart-${S}`)).toBeTruthy();
  });
  it('NEGATIVE: denied → House frames on the Watch AND the owner scope, no tvc-wrap', () => {
    quietFetch();
    act(() => tvcDeny());
    const a = tile(row(), { siNote: true }, WATCH);
    expect(wraps()).toHaveLength(0);
    expect(tfs(a.container)).toEqual(['1m', '5m', '15m']);
    a.unmount();
    const b = tile(row(), { stack: true, order: GGC_STRETCH_ORDER }, OWNER);
    expect(wraps()).toHaveLength(0);
    expect(tfs(b.container)).toEqual(['15m', '5m', '1m']);
    expect(chart.props).toHaveLength(0);
  });
});

describe('TV is the default — no stored pick', () => {
  beforeEach(() => { quietFetch(); });
  it('scope {on, watch} → tvc-wrap-SYM (class exact, host first) and NO House frame', async () => {
    const { container } = tile(row(), { siNote: true });
    const w = screen.getByTestId(`tvc-wrap-${S}`);
    expect(w.className).toBe('ggw-dark ggw-charts tvc-wrap');
    expect(w.firstElementChild).toBe(screen.getByTestId(`tvc-host-${S}`));
    expect(w.children).toHaveLength(1);
    expect(tfs(container)).toEqual([]);
    expect(container.querySelector('.ggw-frame')).toBeNull();
    expect(await screen.findByTestId(`tvc-chart-${S}`)).toBeTruthy();
    expect(chart.props.at(-1).big).toBe(false);
    expect(chart.props.at(-1).visible).toBe(true);
  });
  it('NEGATIVE: no tvc-flip-* anywhere — the TV branch, the House branch, the stacked and one-chart tiles', () => {
    tile(row(), { siNote: true, run: runSlot(true) });
    tile(row('BBB'), { stack: true, order: GGC_STRETCH_ORDER });
    expect(flips()).toHaveLength(0);
    cleanup();
    pick('house');
    tile(row(), { siNote: true, run: runSlot(true) });
    tile(row('BBB'), { stack: true, order: GGC_STRETCH_ORDER });
    tile(row('CCC'), { siNote: true, frames: ['5m'], one: true });
    expect(flips()).toHaveLength(0);
    expect(document.body.innerHTML).not.toContain('⇄ TV');
  });
  it('▶ Rules open + TV → the run panel is the LAST child of tvc-wrap, the container carries ggw-charts--run', () => {
    tile(row(), { siNote: true, run: runSlot(true) });
    const w = screen.getByTestId(`tvc-wrap-${S}`);
    expect(w.className).toBe('ggw-dark ggw-charts tvc-wrap ggw-charts--run');
    expect(w.lastElementChild).toBe(screen.getByTestId('run-p'));
    expect(w.firstElementChild).toBe(screen.getByTestId(`tvc-host-${S}`));
    expect(w.children).toHaveLength(2);
  });
  it('NEGATIVE: the card head and the action group are the same under TV and House (no switch on a card)', () => {
    const kids = (root: ParentNode, sel: string) => Array.from(root.querySelector(sel)!.children).map((c) => c.outerHTML);
    const a = tile(row(), { siNote: true, onStretch: () => {} });
    const headA = kids(a.container, '.ggw-tile-head');
    const actA = kids(a.container, '.ggw-actions');
    expect(a.container.querySelector('.ggw-tile-head [data-testid="tvc-top"]')).toBeNull();
    a.unmount();
    pick('house');
    const b = tile(row(), { siNote: true, onStretch: () => {} });
    expect(kids(b.container, '.ggw-tile-head')).toEqual(headA);
    expect(kids(b.container, '.ggw-actions')).toEqual(actA);
    expect(document.querySelector('[data-testid="tvc-top"]')).toBeNull();
  });
});

describe('stored pick House → the pre-12-06 DOM', () => {
  beforeEach(() => { quietFetch(); tvcPickForTests('house'); });
  it('every tile draws the House frames; NEGATIVE: TvcChart never mounted', () => {
    render(wrap(WATCH, <>{el(row('AAA'), { siNote: true })}{el(row('BBB'), { stack: true, order: GGC_STRETCH_ORDER })}</>));
    expect(tfs(screen.getByTestId('ggw-tile-AAA'))).toEqual(['1m', '5m', '15m']);
    expect(tfs(screen.getByTestId('ggw-tile-BBB'))).toEqual(['15m', '5m', '1m']);
    expect(wraps()).toHaveLength(0);
    expect(chart.props).toHaveLength(0);
  });
  it('Watch tile: the charts box = the frames, nothing else; ▶ open → the frames then the run panel, nothing else', () => {
    const a = tile(row(), { siNote: true });
    const charts = a.container.querySelector('.ggw-charts') as HTMLElement;
    expect(charts.className).toBe('ggw-dark ggw-charts');
    expect(Array.from(charts.children).map((c) => c.tagName)).toEqual(['FIGURE', 'DIV']);
    expect((charts.firstElementChild as HTMLElement).getAttribute('data-tf')).toBe('1m');
    expect(charts.lastElementChild!.className).toBe('ggw-frame-pair');
    a.unmount();
    const b = tile(row(), { siNote: true, run: runSlot(true) });
    const c2 = b.container.querySelector('.ggw-charts') as HTMLElement;
    expect(c2.className).toBe('ggw-dark ggw-charts ggw-charts--run');
    expect(Array.from(c2.children).map((c) => c.tagName)).toEqual(['FIGURE', 'DIV', 'ASIDE']);
    expect(c2.lastElementChild).toBe(screen.getByTestId('run-p'));
  });
  it('stacked card tile and the one-chart dense tile: only figures in the box (className exact)', () => {
    const a = tile(row(), { stack: true, order: GGC_STRETCH_ORDER });
    const st = screen.getByTestId('ggw-stack-charts');
    expect(st.className).toBe('ggw-dark ggw-charts ggw-charts--stretch ggw-charts--stack');
    expect(Array.from(st.children).map((c) => c.tagName)).toEqual(['FIGURE', 'FIGURE', 'FIGURE']);
    expect(tfs(st)).toEqual(['15m', '5m', '1m']);
    a.unmount();
    tile(row(), { siNote: true, frames: ['5m'], one: true });
    const one = screen.getByTestId('ggw-one-charts');
    expect(one.className).toBe('ggw-dark ggw-charts ggw-charts--one');
    expect(Array.from(one.children).map((c) => c.getAttribute('data-tf'))).toEqual(['5m']);
  });
  it('the House tile under the scope == the House tile with ./TvcMount mocked to draw nothing (byte-identical)', async () => {
    const real = tile(row(), { stack: true, order: GGC_STRETCH_ORDER, onStretch: () => {} });
    const want = real.container.innerHTML;
    real.unmount();
    vi.resetModules();
    vi.doMock('./TvcMount', () => ({ TvcHost: () => null, useTvcShown: () => false }));
    const mod = await import('./GajjalaWatchTile');
    const rr = await import('react-router-dom');
    const mocked = render(<rr.MemoryRouter><mod.Tile row={row()} phone={false} fit={false} removeLabel="Remove" focused={false}
      busy={false} stack order={GGC_STRETCH_ORDER} onStretch={() => {}} /></rr.MemoryRouter>);
    expect(mocked.container.innerHTML).toBe(want);
    vi.doUnmock('./TvcMount');
  });
});

describe('pending tile — no chart of either kind', () => {
  beforeEach(() => { quietFetch(); });
  it('NEGATIVE: a pending tile (no frames) → the pending panel, no tvc-host, under TV and under House', () => {
    const a = tile(pendingRow(), { siNote: true });
    expect(document.querySelector('[data-testid^="tvc-host-"]')).toBeNull();
    expect(wraps()).toHaveLength(0);
    const tv = a.container.innerHTML;
    a.unmount();
    pick('house');
    const b = tile(pendingRow(), { siNote: true });
    expect(document.querySelector('[data-testid^="tvc-host-"]')).toBeNull();
    expect(b.container.innerHTML).toBe(tv);
    expect(chart.props).toHaveLength(0);
  });
});

describe('[relayed] the served entry / trigger and stop levels reach the chart', () => {
  beforeEach(() => { quietFetch(); });
  it('the chart stub receives tvcLevelsOf(row) — both served lines, labels verbatim', async () => {
    const r = row(S, { lines: CARD_LINES });
    const want = tvcLevelsOf(r);
    expect(want.map((l) => [l.side, l.label, l.price])).toEqual([['entry', 'TRIGGER 3.61', 3.61], ['stop', 'STOP 3.40', 3.4]]);
    tile(r, { stack: true, order: GGC_STRETCH_ORDER }, OWNER);
    const c = await screen.findByTestId(`tvc-chart-${S}`);
    expect(chart.props.at(-1).levels).toEqual(want);
    expect(c.textContent).toBe(`${S} ${JSON.stringify(want)}`);
  });
  it('NEGATIVE: a row without served lines → []', async () => {
    tile(row(), { siNote: true });
    const c = await screen.findByTestId(`tvc-chart-${S}`);
    expect(chart.props.at(-1).levels).toEqual([]);
    expect(c.textContent).toBe(`${S} []`);
  });
  it('[C1] NEGATIVE: a row from another session WITH served lines → [] while the TV chart itself still mounts', async () => {
    const r = row(S, { lines: CARD_LINES, from_session: '2026-12-04' });
    expect(r.from_session).toBe('2026-12-04');
    tile(r, { stack: true, order: GGC_STRETCH_ORDER }, OWNER);
    expect(screen.getByTestId(`tvc-wrap-${S}`)).toBeTruthy();
    const c = await screen.findByTestId(`tvc-chart-${S}`);
    expect(chart.props.at(-1).levels).toEqual([]);
    expect(c.textContent).toBe(`${S} []`);
  });
});

describe('a card that faults falls back to House alone', () => {
  beforeEach(() => { quietFetch(); });
  it('fault → "House chart" → THAT card draws House; NEGATIVE: the second card stays TV; TV at the top → the first is TV again', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    chart.throwFor.add('AAA');
    render(wrap(WATCH, <>{el(row('AAA'), { siNote: true })}{el(row('BBB'), { siNote: true })}</>));
    const fault = await screen.findByTestId('tvc-fault-AAA');
    expect(fault.textContent).toContain(TVC_WORDS.fault);
    expect(screen.getByTestId('tvc-house-AAA').textContent).toBe(TVC_WORDS.houseCard);
    expect(screen.getByTestId('tvc-retry-AAA').textContent).toBe('↻');
    expect(await screen.findByTestId('tvc-chart-BBB')).toBeTruthy();
    expect(warn.mock.calls.some((c) => c.join(' ').includes('engine boom'))).toBe(false);
    fireEvent.click(screen.getByTestId('tvc-house-AAA'));
    expect(tfs(screen.getByTestId('ggw-tile-AAA'))).toEqual(['1m', '5m', '15m']);
    expect(screen.queryByTestId('tvc-wrap-AAA')).toBeNull();
    expect(screen.getByTestId('tvc-wrap-BBB')).toBeTruthy();
    expect(tfs(screen.getByTestId('ggw-tile-BBB'))).toEqual([]);
    chart.throwFor.clear();
    pick('tv');
    expect(screen.getByTestId('tvc-wrap-AAA')).toBeTruthy();
    expect(await screen.findByTestId('tvc-chart-AAA')).toBeTruthy();
  });
  it('↻ on the fault box mounts the chart again (the card stays TV)', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    chart.throwFor.add(S);
    tile(row(), { siNote: true });
    await screen.findByTestId(`tvc-fault-${S}`);
    chart.throwFor.clear();
    fireEvent.click(screen.getByTestId(`tvc-retry-${S}`));
    expect(await screen.findByTestId(`tvc-chart-${S}`)).toBeTruthy();
    expect(screen.queryByTestId(`tvc-fault-${S}`)).toBeNull();
  });
});

describe('⤢ (GgwStretch) follows the pick; no switch inside it', () => {
  beforeEach(() => { quietFetch(); });
  const stretch = (scope: TvcScopeValue, kind?: 'card') => render(wrap(scope,
    <GgwStretch row={row()} phone={false} removeLabel="Remove" onClose={() => {}} onStep={null} kind={kind} siNote={!kind} />));
  it('pick tv → tvc-wrap with big; NEGATIVE: no tvc-top inside the stretch view', async () => {
    stretch(WATCH);
    const st = screen.getByTestId('ggw-stretch');
    expect(st.querySelector(`[data-testid="tvc-wrap-${S}"]`)).toBeTruthy();
    const c = await screen.findByTestId(`tvc-chart-${S}`);
    expect(c.getAttribute('data-big')).toBe('1');
    expect(chart.props.at(-1).big).toBe(true);
    expect(st.querySelector('[data-testid="tvc-top"]')).toBeNull();
    expect(document.querySelector('[data-testid="tvc-top"]')).toBeNull();
  });
  it('pick house → the House frames in ⤢ (the 🚩 card view too); NEGATIVE: no tvc-wrap, no switch', () => {
    pick('house');
    stretch(WATCH);
    const charts = screen.getByTestId('ggw-stretch-charts');
    expect(charts.firstElementChild!.tagName).toBe('FIGURE');
    expect(Array.from(charts.children).every((c) => c.tagName === 'FIGURE')).toBe(true);
    expect(wraps()).toHaveLength(0);
    cleanup();
    stretch(OWNER, 'card');
    expect(screen.getByTestId('ggw-stretch-charts')).toBeTruthy();
    expect(wraps()).toHaveLength(0);
    expect(document.querySelector('[data-testid="tvc-top"]')).toBeNull();
  });
});

describe('live → tick', () => {
  beforeEach(() => { quietFetch(); });
  it('live given → tick = tvcTickOf(live); no live → null', async () => {
    const live: GgwLiveSym = { last_epoch: 1796400000, by: { '1m': [{ bucket: 1796399940, o: 1, h: 1.2, l: 0.9, c: 1.1, v: 10, as_of: 1796400000 }] } };
    const a = tile(row(), { siNote: true, live });
    await screen.findByTestId(`tvc-chart-${S}`);
    expect(chart.props.at(-1).tick).toEqual(tvcTickOf(live));
    a.unmount();
    chart.props.length = 0;
    tile(row(), { siNote: true });
    await screen.findByTestId(`tvc-chart-${S}`);
    expect(chart.props.at(-1).tick).toBeNull();
  });
});

describe('source guards', () => {
  it('the Tile source names none of ggRunChart | GgRunChart | sessionsPrimitive | ggrc, and never ./TvcChart', async () => {
    const t = await readSource('src/components/GajjalaWatchTile.tsx');
    expect(t).not.toMatch(/ggRunChart|GgRunChart|sessionsPrimitive|ggrc/);
    expect(noComments(t)).not.toMatch(/['"]\.\/TvcChart['"]/);
  });
  it('useTvcShown(row.symbol) + levels={ on TvcHost; NEGATIVE: no TvcFlipChip, no tvc-flip, no siNote-based TV gate', async () => {
    const t = noComments(await readSource('src/components/GajjalaWatchTile.tsx'));
    expect(t).toMatch(/useTvcShown\(row\.symbol\)/);
    expect(t).toMatch(/<TvcHost [^>]*levels=\{tvLevels\}/);
    expect(t).toMatch(/tvcLevelsOf\(row\)/);
    expect(t).not.toMatch(/TvcFlipChip|tvc-flip|tvWatch/);
  });
});
