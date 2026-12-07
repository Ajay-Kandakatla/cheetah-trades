/* ⇄ The TV-style chart on the shared tile (2026-12-06, spec tvchart rev 2 §3.6, WP fe-mount).
 * Ajay 2026-12-06: "Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our
 * massive data in to trader view."
 * `./TvcChart` is mocked with a stub that records its props. NEGATIVES FIRST: a non-owner 🚩 tile carries zero ⇄ TV nodes
 * and makes zero fetches; a denied page shows no chip and a stored "on" card still draws the House frames; a pending tile
 * never gets a chip or a TV chart; the charts container's first child, last child and className pins hold. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import { MemoryRouter, Link } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GgwStretch, Tile } from './GajjalaWatchTile';
import { GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { parseGgw, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';
import { loadGgwList, resetGgwList } from '../lib/ggWatchList';
import { TVC_MODE_KEY, resetTvcStoreForTests, tvcDeny, useTvcOn } from '../lib/tvcStore';
import { TVC_WORDS, tvcTickOf } from '../lib/tvcBars';
import type { GgwLiveSym } from '../lib/ggwLive';

const chart = vi.hoisted(() => ({ props: [] as any[], throwFor: new Set<string>() }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => {
    chart.props.push(p);
    if (chart.throwFor.has(p.symbol)) throw new Error('engine boom');
    return <div data-testid={`tvc-chart-${p.symbol}`} data-big={p.big ? '1' : '0'} />;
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

const S = (fixture as any).rows[0].symbol as string;
function row(sym = S): GgwRow {
  const raw = clone(fixture) as any;
  const r = raw.rows[0];
  for (const f of r.frames) if (f.tf === '3m') { f.tf = '15m'; f.label = '15-min'; }
  const served = ['1m', '5m', '15m'];
  r.frames.sort((a: any, b: any) => served.indexOf(a.tf) - served.indexOf(b.tf));
  r.symbol = sym;
  for (const f of r.frames) f.tile.symbol = sym;
  raw.rows = [r];
  return (parseGgw(raw) as GgwBoard).rows[0];
}
const pendingRow = (sym = S): GgwRow =>
  ({ ...row(sym), state: 'pending', text: 'stub served pending words', frames: [], rang: [], from_session: null, as_of_et: null, stale: false });

type TP = Partial<Parameters<typeof Tile>[0]>;
const el = (r: GgwRow, p: TP = {}) => (
  <Tile row={r} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false} {...p} />
);
const tile = (r: GgwRow, p: TP = {}) => render(<MemoryRouter>{el(r, p)}</MemoryRouter>);
const runSlot = (open: boolean) => ({ button: <button type="button" data-testid="run-b">▶</button>,
  panel: <aside data-testid="run-p" />, open });
const tfs = (root: ParentNode) => Array.from(root.querySelectorAll('figure.ggw-frame')).map((f) => f.getAttribute('data-tf'));
const flips = () => document.querySelectorAll('[data-testid^="tvc-flip-"]');
const wraps = () => document.querySelectorAll('[data-testid^="tvc-wrap-"]');

const okList = { state: 'ok', symbols: [S], full: false, full_text: null,
  labels: { add: '➕', remove: '➖', add_title: 'Add {sym}', remove_title: 'Remove {sym}' } };
function resp(j: unknown, ok = true) { return { ok, json: async () => j } as unknown as Response; }
async function listPhase(kind: 'ok' | 'hidden' | 'loading') {
  if (kind === 'loading') {
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})));
    void loadGgwList();
    await act(async () => { await Promise.resolve(); });
  } else {
    vi.stubGlobal('fetch', vi.fn(async () => resp(kind === 'ok' ? okList : { state: 'owner_only', text: 'x' })));
    await act(async () => { await loadGgwList(); });
  }
}
/** A quiet fetch for the Watch head's own chips (short interest etc.) — never the network. */
const quietFetch = () => { const f = vi.fn(async () => resp({ state: 'error' }, false)); vi.stubGlobal('fetch', f); return f; };
function setOn(sym: string) {
  const h = renderHook(() => useTvcOn(sym));
  if (!h.result.current.on) act(() => h.result.current.flip());
  h.unmount();
}
function setAll(all: boolean) {
  const h = renderHook(() => useTvcOn(S));
  act(() => h.result.current.setAll(all));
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
  resetGgwList();
  chart.props.length = 0;
  chart.throwFor.clear();
});
afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); document.body.style.overflow = '';
  resetTvcStoreForTests(); resetGgwList();
});

describe('owner gate — NEGATIVE first: a non-owner 🚩 tile draws nothing new and asks nothing', () => {
  for (const phase of ['idle', 'loading', 'hidden'] as const) {
    it(`🚩 card tile (no siNote), list ${phase} → zero tvc-flip / tvc-wrap nodes, zero fetches; a stored "on" still draws the House frames`, async () => {
      if (phase !== 'idle') await listPhase(phase);
      setOn(S);
      const f = vi.fn(); vi.stubGlobal('fetch', f);
      const { container } = tile(row(), { stack: true, order: GGC_STRETCH_ORDER });
      expect(flips()).toHaveLength(0);
      expect(wraps()).toHaveLength(0);
      expect(container.innerHTML).not.toContain('tvc-');
      expect(tfs(container)).toEqual(['15m', '5m', '1m']);
      expect(f).not.toHaveBeenCalled();
      expect(chart.props).toHaveLength(0);
    });
  }
  it('NEGATIVE: a board (non-stack) 🚩 tile with the list idle → no chip, zero fetches', () => {
    const f = vi.fn(); vi.stubGlobal('fetch', f);
    tile(row());
    expect(flips()).toHaveLength(0);
    expect(f).not.toHaveBeenCalled();
  });
  it('the same 🚩 tile once the list answered ok → the chip (and still no fetch from the tile)', async () => {
    await listPhase('ok');
    const f = vi.fn(); vi.stubGlobal('fetch', f);
    tile(row(), { stack: true, order: GGC_STRETCH_ORDER });
    expect(screen.getByTestId(`tvc-flip-${S}`)).toBeTruthy();
    expect(f).not.toHaveBeenCalled();
  });
  it('a 👀 Watch tile (siNote) → the chip with the list store still idle', () => {
    quietFetch();
    tile(row(), { siNote: true });
    expect(screen.getByTestId(`tvc-flip-${S}`).textContent).toBe('⇄ TV');
  });
  it('NEGATIVE: denied → no chip anywhere (Watch and 🚩 ok) and a stored "on" card shows the House chart', async () => {
    await listPhase('ok');
    setOn(S);
    act(() => tvcDeny());
    quietFetch();
    const { container } = tile(row(), { siNote: true });
    expect(flips()).toHaveLength(0);
    expect(wraps()).toHaveLength(0);
    expect(tfs(container)).toEqual(['1m', '5m', '15m']);
    cleanup();
    tile(row(), { stack: true, order: GGC_STRETCH_ORDER });
    expect(flips()).toHaveLength(0);
  });
  it('source guards: GgCardGrid / GgCardView never pass siNote; TvcMount reads the list passively only', async () => {
    for (const f of ['src/components/GgCardGrid.tsx', 'src/components/GgCardView.tsx']) {
      expect(noComments(await readSource(f))).not.toMatch(/siNote/);
    }
    const m = noComments(await readSource('src/components/TvcMount.tsx'));
    expect(m).toMatch(/useGgwListPhase/);
    expect(m).not.toMatch(/\buseGgwList\b/);
    expect(m).not.toMatch(/loadGgwList/);
  });
});

describe('toggle off, allowed — the pins of §1.1 hold, the chip sits after the frames', () => {
  beforeEach(() => { quietFetch(); });
  it('Watch tile: first child = the 1-min frame, className exact, chip after the frames; NEGATIVE: TvcChart never mounted', () => {
    const { container } = tile(row(), { siNote: true });
    const charts = container.querySelector('.ggw-charts') as HTMLElement;
    expect(charts.className).toBe('ggw-dark ggw-charts');
    expect((charts.firstElementChild as HTMLElement).getAttribute('data-tf')).toBe('1m');
    expect(charts.lastElementChild).toBe(screen.getByTestId(`tvc-flip-${S}`));
    expect(tfs(container)).toEqual(['1m', '5m', '15m']);
    expect(chart.props).toHaveLength(0);
  });
  it('▶ Rules open: last child = the run panel, the chip right before it, className exact', () => {
    const { container } = tile(row(), { siNote: true, run: runSlot(true) });
    const charts = container.querySelector('.ggw-charts') as HTMLElement;
    expect(charts.className).toBe('ggw-dark ggw-charts ggw-charts--run');
    expect(charts.lastElementChild).toBe(screen.getByTestId('run-p'));
    expect(charts.lastElementChild!.previousElementSibling).toBe(screen.getByTestId(`tvc-flip-${S}`));
    expect((charts.firstElementChild as HTMLElement).getAttribute('data-tf')).toBe('1m');
  });
  it('stacked card tile (list ok) and a one-chart dense tile: frames unchanged, className exact, first child a frame', async () => {
    await listPhase('ok');
    quietFetch();
    const a = tile(row(), { stack: true, order: GGC_STRETCH_ORDER });
    const st = screen.getByTestId('ggw-stack-charts');
    expect(st.className).toBe('ggw-dark ggw-charts ggw-charts--stretch ggw-charts--stack');
    expect(tfs(st)).toEqual(['15m', '5m', '1m']);
    expect(st.firstElementChild!.tagName).toBe('FIGURE');
    expect(st.lastElementChild).toBe(screen.getByTestId(`tvc-flip-${S}`));
    a.unmount();
    tile(row(), { siNote: true, frames: ['5m'], one: true });
    const one = screen.getByTestId('ggw-one-charts');
    expect(one.className).toBe('ggw-dark ggw-charts ggw-charts--one');
    expect(tfs(one)).toEqual(['5m']);
    expect(one.firstElementChild!.getAttribute('data-tf')).toBe('5m');
  });
  it('⤢ (GgwStretch, Watch) → frames as today + the chip; the action group and head children are unchanged by it', () => {
    render(<MemoryRouter><GgwStretch row={row()} phone={false} removeLabel="Remove" onClose={() => {}} onStep={null} siNote /></MemoryRouter>);
    const charts = screen.getByTestId('ggw-stretch-charts');
    expect(charts.firstElementChild!.tagName).toBe('FIGURE');
    expect(charts.querySelector(':scope > .tvc-flip')).toBeTruthy();
    expect(document.querySelector('.ggw-actions .tvc-flip')).toBeNull();
    expect(document.querySelector('.ggw-tile-head .tvc-flip')).toBeNull();
  });
  it('the chip never sits in .ggw-actions nor the head; head + actions children equal a not-allowed render', () => {
    const kids = (root: ParentNode, sel: string) => Array.from(root.querySelector(sel)!.children).map((c) => c.outerHTML);
    const a = tile(row(), { siNote: true, onStretch: () => {} });
    const headA = kids(a.container, '.ggw-tile-head');
    const actA = kids(a.container, '.ggw-actions');
    expect(a.container.querySelector('.ggw-actions .tvc-flip')).toBeNull();
    a.unmount();
    act(() => tvcDeny());
    const b = tile(row(), { siNote: true, onStretch: () => {} });
    expect(kids(b.container, '.ggw-tile-head')).toEqual(headA);
    expect(kids(b.container, '.ggw-actions')).toEqual(actA);
  });
});

describe('toggle off, not allowed — byte-identical to a tile without the mount', () => {
  it('NEGATIVE: 🚩 tile innerHTML == a render with ./TvcMount mocked to draw nothing', async () => {
    const f = vi.fn(); vi.stubGlobal('fetch', f);
    const real = tile(row(), { stack: true, order: GGC_STRETCH_ORDER, onStretch: () => {} });
    const want = real.container.innerHTML;
    real.unmount();
    vi.resetModules();
    vi.doMock('./TvcMount', () => ({ TvcFlipChip: () => null, TvcHost: () => null, useTvcShown: () => false }));
    const mod = await import('./GajjalaWatchTile');
    const rr = await import('react-router-dom');
    const mocked = render(<rr.MemoryRouter><mod.Tile row={row()} phone={false} fit={false} removeLabel="Remove" focused={false}
      busy={false} stack order={GGC_STRETCH_ORDER} onStretch={() => {}} /></rr.MemoryRouter>);
    expect(mocked.container.innerHTML).toBe(want);
    vi.doUnmock('./TvcMount');
    expect(f).not.toHaveBeenCalled();
  });
});

describe('click the chip → the TV-style chart in that tile only', () => {
  beforeEach(() => { quietFetch(); });
  it('the charts container becomes tvc-wrap-SYM with tvc-host-SYM; frames gone; the other tile unchanged', async () => {
    render(<MemoryRouter>{el(row('AAA'), { siNote: true })}{el(row('BBB'), { siNote: true })}</MemoryRouter>);
    fireEvent.click(screen.getByTestId('tvc-flip-AAA'));
    const w = screen.getByTestId('tvc-wrap-AAA');
    expect(w.className).toBe('ggw-dark ggw-charts tvc-wrap');
    expect(w.querySelector('[data-testid="tvc-host-AAA"]')).toBeTruthy();
    expect(tfs(screen.getByTestId('ggw-tile-AAA'))).toEqual([]);
    expect(await screen.findByTestId('tvc-chart-AAA')).toBeTruthy();
    expect(tfs(screen.getByTestId('ggw-tile-BBB'))).toEqual(['1m', '5m', '15m']);
    expect(screen.queryByTestId('tvc-wrap-BBB')).toBeNull();
    expect(screen.getByTestId('tvc-flip-BBB')).toBeTruthy();
  });
  it('the click does not navigate (a tile inside a <Link>)', () => {
    render(<MemoryRouter initialEntries={['/here']}><Link to="/elsewhere" data-testid="lnk">{el(row(), { siNote: true })}</Link></MemoryRouter>);
    const ev = new MouseEvent('click', { bubbles: true, cancelable: true });
    act(() => { screen.getByTestId(`tvc-flip-${S}`).dispatchEvent(ev); });
    expect(ev.defaultPrevented).toBe(true);
    expect(screen.getByTestId(`tvc-wrap-${S}`)).toBeTruthy();
  });
  it('a re-mount keeps it (stored in tvc.mode); ⤢ of the same name opens TV-style with big', async () => {
    const a = tile(row(), { siNote: true });
    fireEvent.click(screen.getByTestId(`tvc-flip-${S}`));
    a.unmount();
    expect(localStorage.getItem(TVC_MODE_KEY) || '').toContain(S);
    act(() => resetTvcStoreForTests());               // forget the memory: the next read comes from localStorage
    tile(row(), { siNote: true });
    expect(screen.getByTestId(`tvc-wrap-${S}`)).toBeTruthy();
    cleanup();
    render(<MemoryRouter><GgwStretch row={row()} phone={false} removeLabel="Remove" onClose={() => {}} onStep={null} siNote /></MemoryRouter>);
    const c = await screen.findByTestId(`tvc-chart-${S}`);
    expect(c.getAttribute('data-big')).toBe('1');
    expect(chart.props.at(-1).big).toBe(true);
  });
  it('board tile → big false; ⇄ House (onHouse) brings the frames back', async () => {
    const { container } = tile(row(), { siNote: true });
    fireEvent.click(screen.getByTestId(`tvc-flip-${S}`));
    await screen.findByTestId(`tvc-chart-${S}`);
    const p = chart.props.at(-1);
    expect(p.big).toBe(false);
    expect(p.visible).toBe(true);
    act(() => p.onHouse());
    expect(screen.queryByTestId(`tvc-wrap-${S}`)).toBeNull();
    expect(tfs(container)).toEqual(['1m', '5m', '15m']);
    expect(screen.getByTestId(`tvc-flip-${S}`)).toBeTruthy();
  });
  it('▶ Rules open + TV on → the run panel is still the last child, the container carries ggw-charts--run', () => {
    setOn(S);
    tile(row(), { siNote: true, run: runSlot(true) });
    const w = screen.getByTestId(`tvc-wrap-${S}`);
    expect(w.className).toBe('ggw-dark ggw-charts tvc-wrap ggw-charts--run');
    expect(w.lastElementChild).toBe(screen.getByTestId('run-p'));
    expect(w.firstElementChild).toBe(screen.getByTestId(`tvc-host-${S}`));
  });
});

describe('all — every tile with a chart block switches', () => {
  beforeEach(() => { quietFetch(); });
  it('all on: both tiles TV; one flipped back stays House', () => {
    setAll(true);
    render(<MemoryRouter>{el(row('AAA'), { siNote: true })}{el(row('BBB'), { siNote: true })}</MemoryRouter>);
    expect(screen.getByTestId('tvc-wrap-AAA')).toBeTruthy();
    expect(screen.getByTestId('tvc-wrap-BBB')).toBeTruthy();
    const h = renderHook(() => useTvcOn('BBB'));
    act(() => h.result.current.flip());
    h.unmount();
    expect(screen.getByTestId('tvc-wrap-AAA')).toBeTruthy();
    expect(screen.queryByTestId('tvc-wrap-BBB')).toBeNull();
    expect(tfs(screen.getByTestId('ggw-tile-BBB'))).toEqual(['1m', '5m', '15m']);
  });
  it('NEGATIVE: a pending tile (no frames) shows no chip and no TV chart, with all off and all on', () => {
    const a = tile(pendingRow(), { siNote: true });
    expect(flips()).toHaveLength(0);
    expect(wraps()).toHaveLength(0);
    const off = a.container.innerHTML;
    a.unmount();
    setAll(true);
    const b = tile(pendingRow(), { siNote: true });
    expect(flips()).toHaveLength(0);
    expect(wraps()).toHaveLength(0);
    expect(b.container.innerHTML).toBe(off);
    expect(chart.props).toHaveLength(0);
  });
});

describe('lazy + boundary inside the tile', () => {
  beforeEach(() => { quietFetch(); });
  it('a TvcChart that throws → tvc-fault-SYM with the words, ⇄ House and ↻; the head and the other tile stay; ↻ remounts', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    setAll(true);
    chart.throwFor.add('AAA');
    render(<MemoryRouter>{el(row('AAA'), { siNote: true })}{el(row('BBB'), { siNote: true })}</MemoryRouter>);
    const fault = await screen.findByTestId('tvc-fault-AAA');
    expect(fault.textContent).toContain(TVC_WORDS.fault);
    expect(fault.textContent).toContain('⇄ House');
    expect(screen.getByTestId('tvc-retry-AAA').textContent).toBe('↻');
    expect(screen.getByTestId('ggw-tile-AAA').querySelector('.ggw-tile-head')).toBeTruthy();
    expect(await screen.findByTestId('tvc-chart-BBB')).toBeTruthy();
    expect(warn.mock.calls.some((c) => c.join(' ').includes('Error'))).toBe(true);
    expect(warn.mock.calls.some((c) => c.join(' ').includes('engine boom'))).toBe(false);
    chart.throwFor.clear();
    fireEvent.click(screen.getByTestId('tvc-retry-AAA'));
    expect(await screen.findByTestId('tvc-chart-AAA')).toBeTruthy();
    expect(screen.queryByTestId('tvc-fault-AAA')).toBeNull();
  });
  it('⇄ House on the fault box brings the frames back', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    setOn(S);
    chart.throwFor.add(S);
    const { container } = tile(row(), { siNote: true });
    await screen.findByTestId(`tvc-fault-${S}`);
    fireEvent.click(screen.getByTestId(`tvc-house-${S}`));
    expect(tfs(container)).toEqual(['1m', '5m', '15m']);
  });
});

describe('live → tick', () => {
  beforeEach(() => { quietFetch(); });
  it('live given → tick = tvcTickOf(live); no live → null', async () => {
    const live: GgwLiveSym = { last_epoch: 1796400000, by: { '1m': [{ bucket: 1796399940, o: 1, h: 1.2, l: 0.9, c: 1.1, v: 10, as_of: 1796400000 }] } };
    setOn(S);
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

describe('contract guard kept', () => {
  it('the Tile source still names none of ggRunChart | GgRunChart | sessionsPrimitive | ggrc', async () => {
    const t = await readSource('src/components/GajjalaWatchTile.tsx');
    expect(t).not.toMatch(/ggRunChart|GgRunChart|sessionsPrimitive|ggrc/);
    expect(noComments(t)).not.toMatch(/['"]\.\/TvcChart['"]/);
  });
});

