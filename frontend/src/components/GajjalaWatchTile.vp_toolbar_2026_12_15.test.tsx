/* 📊 2026-12-15 — the Watch card's 📊 button rides in the TV chart's toolbar row, so ticking 📊 costs the chart no height.
 * Ajay 2026-12-15: "When I check volume profule all the charts shrink like this not showing the MACD and Volume
 * indicators" → "I wanna see all of them in a small view". Measured in his Chrome before the fix: chart box 183 px with
 * 📊 off, 164 px with 📊 on (the footer row under the chart).
 * `./TvcChart` is mocked with a stub that records its props and draws the `toolbarExtra` it was handed.
 * NEGATIVES: a House card keeps the footer as the section's LAST child (unchanged); no `foot` → the chart gets none and
 * the section has no footer; the footer is never drawn twice; the toolbar slot absent → TvcToolbar's DOM unchanged; the
 * MACD cut is 140 px (a 164 px box draws MACD, 139 px does not). */
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Tile } from './GajjalaWatchTile';
import TvcToolbar, { type TvcToolbarProps } from './TvcToolbar';
import { parseGgw, type GgwRow } from '../lib/gajjalaWatch';
import { TvcScopeContext, resetTvcStoreForTests, type TvcScopeValue } from '../lib/tvcStore';
import { TVC_IND_START, TVC_SUB_MIN_BOX_PX, tvcPaneLayout } from '../lib/tvcIndicators';
import { tvcPickForTests } from '../test/tvcPick';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

const chart = vi.hoisted(() => ({ props: [] as any[] }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => {
    chart.props.push(p);
    return <div data-testid={`tvc-chart-${p.symbol}`}><div data-testid="stub-toolbar">{p.toolbarExtra ?? null}</div></div>;
  },
}));

async function readRepo(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
const NIGHT: any = JSON.parse(await readRepo('src/components/__fixtures__/gajjala_watch_night_2026_12_06.json'));
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const rowOf = (): GgwRow => {
  const rows = (parseGgw(clone(NIGHT.at_night)) as any).rows as GgwRow[];
  return rows.find((r) => r.state === 'ok') ?? rows[0];
};
const WATCH: TvcScopeValue = { on: true, watch: true, owner: false };
const FOOT = <div data-testid="the-foot">📊 Volume profile 12-15 10:34</div>;
function mount(r: GgwRow, foot?: JSX.Element) {
  return render(
    <MemoryRouter><TvcScopeContext.Provider value={WATCH}>
      <Tile row={r} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false} foot={foot} />
    </TvcScopeContext.Provider></MemoryRouter>,
  );
}
function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; } };
}
const settle = () => act(async () => { await vi.dynamicImportSettled(); await new Promise((res) => setTimeout(res, 0)); });

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }) as unknown as Response));
  tvcPickForTests('tv');
  chart.props.length = 0;
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); });

describe('📊 on a TV card the footer rides in the chart toolbar', () => {
  it('TV card: the footer is handed to the chart as toolbarExtra and drawn inside it, once', async () => {
    const v = mount(rowOf(), FOOT);
    await settle();
    expect(chart.props.length).toBeGreaterThan(0);
    expect(chart.props.at(-1).toolbarExtra).toBeTruthy();
    const feet = v.container.querySelectorAll('[data-testid="the-foot"]');
    expect(feet).toHaveLength(1);
    expect(v.getByTestId('stub-toolbar').contains(feet[0])).toBe(true);
  });
  it('NEGATIVE: TV card — the footer is NOT a child of the section any more (no row under the chart)', async () => {
    const v = mount(rowOf(), FOOT);
    await settle();
    const sec = v.container.querySelector('section.ggw-tile')!;
    expect([...sec.children].some((c) => c.getAttribute('data-testid') === 'the-foot')).toBe(false);
  });
  it('NEGATIVE: House card — the footer stays the LAST child of the section; no TV chart', async () => {
    tvcPickForTests('house');
    const v = mount(rowOf(), FOOT);
    await settle();
    expect(chart.props).toHaveLength(0);
    const sec = v.container.querySelector('section.ggw-tile')!;
    expect(sec.lastElementChild?.getAttribute('data-testid')).toBe('the-foot');
    expect(v.container.querySelectorAll('[data-testid="the-foot"]')).toHaveLength(1);
  });
  it('NEGATIVE: no foot (📊 off) → the chart gets no toolbarExtra and nothing is drawn', async () => {
    const v = mount(rowOf());
    await settle();
    expect(chart.props.length).toBeGreaterThan(0);
    expect(chart.props.at(-1).toolbarExtra).toBeUndefined();
    expect(v.container.querySelector('[data-testid="the-foot"]')).toBeNull();
  });
});

describe('📊 TvcToolbar extra slot', () => {
  const props = (o: Partial<TvcToolbarProps> = {}): TvcToolbarProps => ({
    tf: '1m', frames: null, onTf: () => {}, inds: { list: TVC_IND_START.map((i) => ({ ...i })), add: () => {}, edit: () => {}, remove: () => {} },
    subHidden: false, tool: 'cursor', onTool: () => {}, selected: null, onDeleteSelected: () => {}, drawCount: 0, staleCount: 0,
    onClear: () => {}, ...o,
  } as TvcToolbarProps);
  it('extra is drawn after ✎ and before the bar-time stamp', () => {
    const v = render(<TvcToolbar {...props({ extra: <span data-testid="x-extra">📊</span> })} />);
    const kids = [...v.getByTestId('tvc-toolbar').children].map((c) => c.getAttribute('data-testid'));
    expect(kids.indexOf('x-extra')).toBe(kids.indexOf('tvc-draw') + 1);
    expect(kids.indexOf('tvc-stamp')).toBe(kids.indexOf('x-extra') + 1);
  });
  it('NEGATIVE: no extra → the toolbar children are exactly today\'s', () => {
    const v = render(<TvcToolbar {...props()} />);
    const kids = [...v.getByTestId('tvc-toolbar').children].map((c) => c.getAttribute('data-testid'));
    expect(kids.slice(0, 4)).toEqual(['tvc-tf', 'tvc-ind', 'tvc-draw', 'tvc-stamp']);
  });
});

describe('📊 MACD cut for small cards', () => {
  it('the cut is 140 px: the 164 px box measured with 📊 on draws MACD', () => {
    expect(TVC_SUB_MIN_BOX_PX).toBe(140);
    const L = tvcPaneLayout(false, true, 164);
    expect(L.macd).not.toBeNull();
    expect(L.hidden).toBe(false);
  });
  it('NEGATIVE: under the cut (139 px) → MACD not drawn and hidden flagged', () => {
    const L = tvcPaneLayout(false, true, 139);
    expect(L.macd).toBeNull();
    expect(L.hidden).toBe(true);
  });
});
