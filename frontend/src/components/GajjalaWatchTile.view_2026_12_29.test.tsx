/* ⤢ The shared expanded view's opt-in props on the Gajjala ⤢ (2026-12-29, spec shared-expand rev 2 §3.5 / §3.6 / §6.2,
 * package A). `./TvcChart` is a stub that records its props. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const chart = vi.hoisted(() => ({ props: [] as any[], boom: false }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => {
    chart.props.push(p);
    if (chart.boom) throw new Error('boom');
    return <div data-testid={`tvc-chart-${p.symbol}`} />;
  },
}));
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { GgwStretch, Tile } from './GajjalaWatchTile';
import { GgCardView } from './GgCardView';
import { useTvcShown } from './TvcMount';
import type { GgTile } from '../lib/gajjala';
import type { GgwRow } from '../lib/gajjalaWatch';
import { resetTvcStoreForTests, TvcScopeContext, TVC_CHART_KEY, tvcDeny, useTvcCardHouse, type TvcScopeValue } from '../lib/tvcStore';
import type { TvcView } from '../lib/tvcView';

const EMPTY: GgwRow = { symbol: 'MU', state: 'ok', text: null, from_session: null, as_of_et: null, stale: false, frames: [], rang: [] };
const frame = (tf: string, bands: any[] = []) => ({ tf, label: tf, tile: { symbol: 'MU', bars: [], bands, lines: [], markers: [], stats: [] }, axis: null }) as any;
const VIEW: TvcView = {
  tf: '1D', setTf: () => {}, daily: { bands: [{ kind: 'board_demand', lo: 1, hi: 2 }], lines: [] }, zonesOn: true, overlays: [], notes: [],
};
const OWNER: TvcScopeValue = { on: true, watch: false, owner: true };
const FORCE: TvcScopeValue = { ...OWNER, force: true };
const wrap = (node: ReactNode, scope: TvcScopeValue | null = FORCE) => (
  <MemoryRouter><TvcScopeContext.Provider value={scope}>{node}</TvcScopeContext.Provider></MemoryRouter>
);
const stretch = (o: Partial<Parameters<typeof GgwStretch>[0]> = {}) => (
  <GgwStretch kind="card" row={EMPTY} phone={false} removeLabel={null} onClose={() => {}} onStep={null} {...o} />
);
let mem = new Map<string, string>();
const house = () => { mem.set(TVC_CHART_KEY, JSON.stringify('house')); resetTvcStoreForTests(); };
const fell = () => { const r = renderHook(() => useTvcCardHouse('MU')); const v = r.result.current; r.unmount(); return v; };
const fallBack = () => { const { fall } = fell(); act(() => fall()); };
const shown = (scope: TvcScopeValue | null) => {
  const r = renderHook(() => useTvcShown('MU'), { wrapper: ({ children }: { children: ReactNode }) => <TvcScopeContext.Provider value={scope}>{children}</TvcScopeContext.Provider> });
  const v = r.result.current;
  r.unmount();
  return v;
};

beforeEach(() => {
  mem = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => { mem.set(k, String(v)); }, removeItem: (k: string) => { mem.delete(k); } });
  vi.stubGlobal('IntersectionObserver', undefined);
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404, json: async () => null })));
  chart.props.length = 0; chart.boom = false;
  resetTvcStoreForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); document.body.style.overflow = ''; resetTvcStoreForTests(); });

describe('force — the saved House pick', () => {
  it('House + force → the TV chart, and neither the pick nor a fall-back is touched', () => {
    house();
    fallBack();
    expect(shown(FORCE)).toBe(true);
    expect(mem.get(TVC_CHART_KEY)).toBe(JSON.stringify('house'));
    expect(fell().house).toBe(true);
  });
  it('NEGATIVE: without force House stays House, and a fallen card stays fallen', () => {
    house();
    expect(shown(OWNER)).toBe(false);
    mem.clear();
    resetTvcStoreForTests();
    expect(shown(OWNER)).toBe(true);
    fallBack();
    expect(shown(OWNER)).toBe(false);
  });
  it('NEGATIVE: force opens nothing for someone not allowed: off, not the owner, denied, no provider', () => {
    expect(shown({ ...FORCE, on: false })).toBe(false);
    expect(shown({ ...FORCE, owner: false })).toBe(false);
    expect(shown(null)).toBe(false);
    act(() => tvcDeny());
    expect(shown(FORCE)).toBe(false);
  });
});

describe('view on the tile', () => {
  it('an empty row still draws the TV chart, never empty House frames; the view reaches the chart untouched', async () => {
    house();
    render(wrap(stretch({ view: VIEW })));
    await screen.findByTestId('tvc-chart-MU');
    expect(document.querySelector('.ggw-frame')).toBeNull();
    expect(chart.props.at(-1).view).toBe(VIEW);
    expect(chart.props.at(-1).big).toBe(true);
    expect(chart.props.at(-1).zones).toEqual([{ lo: 1, hi: 2, kind: 'demand', isEntry: false }]);
  });
  it('a frame with zone bands beats the daily ones; the zones keep their identity through a re-render', async () => {
    const row = { ...EMPTY, frames: [frame('5m', [{ kind: 'board_supply', lo: 8, hi: 9 }])] };
    const r = render(wrap(stretch({ row, view: VIEW })));
    await screen.findByTestId('tvc-chart-MU');
    const z = chart.props.at(-1).zones;
    expect(z).toEqual([{ lo: 8, hi: 9, kind: 'supply', isEntry: false }]);
    r.rerender(wrap(stretch({ row, view: { ...VIEW } })));
    expect(chart.props.at(-1).zones).toBe(z);
  });
  it('NEGATIVE: no view → an empty row draws no chart, and a drawn one gets neither view nor zones', async () => {
    const a = render(wrap(stretch()));
    expect(screen.queryByTestId('tvc-host-MU')).toBeNull();
    a.unmount();
    render(wrap(stretch({ row: { ...EMPTY, frames: [frame('5m', [{ kind: 'board_supply', lo: 8, hi: 9 }])] } })));
    await screen.findByTestId('tvc-chart-MU');
    expect(chart.props.at(-1).view).toBeUndefined();
    expect(chart.props.at(-1).zones).toBeUndefined();
  });
  it('a chart fault: the words and ↻ only, and no Gajjala card falls back; without a view the House button is there', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    chart.boom = true;
    const a = render(wrap(stretch({ view: VIEW })));
    await screen.findByTestId('tvc-fault-MU');
    expect(screen.queryByTestId('tvc-house-MU')).toBeNull();
    act(() => chart.props.at(-1).onHouse());
    expect(fell().house).toBe(false);
    chart.boom = false;
    fireEvent.click(screen.getByTestId('tvc-retry-MU'));
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    a.unmount();
    chart.boom = true;
    render(wrap(stretch({ row: { ...EMPTY, frames: [frame('5m')] } }), OWNER));
    await screen.findByTestId('tvc-fault-MU');
    fireEvent.click(screen.getByTestId('tvc-house-MU'));
    expect(fell().house).toBe(true);
  });
});

describe('guide', () => {
  const guide = <button type="button" data-testid="guide-stub">g</button>;
  it('sits right before ⤡ in the ⤢ view', () => {
    render(wrap(stretch({ guide, onStep: () => {} })));
    expect(screen.getByTestId('guide-stub').nextElementSibling).toBe(screen.getByTestId('ggw-unstretch'));
    expect(screen.getByTestId('guide-stub').previousElementSibling).toBe(screen.getByTestId('ggw-stretch-next'));
  });
  it('NEGATIVE: never on a board tile', () => {
    render(wrap(<Tile row={EMPTY} phone={false} fit={false} removeLabel={null} focused={false} busy={false} guide={guide} />));
    expect(screen.queryByTestId('guide-stub')).toBeNull();
  });
});

describe('GgCardView', () => {
  const card = { symbol: 'MU', bars: [], lines: [], bands: [], markers: [], href: '', stats: [], why: '' } as unknown as GgTile;
  it('forwards view and guide; one frames GET, none again when the page re-renders', async () => {
    const node = (v: TvcView) => wrap(<GgCardView card={card} at="MU" variant="" boardSeq={0} onClose={() => {}} onStep={null} view={v} guide={<i data-testid="g" />} />);
    const r = render(node(VIEW));
    await screen.findByTestId('tvc-chart-MU');
    expect(chart.props.at(-1).view).toBe(VIEW);
    expect(screen.getByTestId('g')).toBeTruthy();
    for (let i = 0; i < 3; i += 1) r.rerender(node({ ...VIEW }));
    await act(async () => {});
    expect((fetch as any).mock.calls.filter(([u]: [string]) => String(u).includes('/gajjala/frames/'))).toHaveLength(1);
  });
});
