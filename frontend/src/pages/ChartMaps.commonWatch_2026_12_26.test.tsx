/* 👀 Common Watch on the real page, at the existing route (2026-12-26, common_watch build contract §6). Owner only: the tab
 * filter decides before the gate mounts, so a loaded co-owner never asks for it. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fixture from '../test/fixtures/common_watch.json';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: false }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/GajjalaWatchBoard', () => ({ default: () => <div data-testid="ggw-stub" /> }));
vi.mock('../components/CommonWatchChart', () => ({ CommonWatchChart: () => <div /> }));
vi.mock('../components/GajjalaBoard', () => ({ default: () => <div data-testid="gg-stub" /> }));
import ChartMaps from './ChartMaps';

const PATH = '/chart-maps/common-watch';
let asked: string[]; let served: unknown;
beforeEach(() => {
  asked = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    asked.push(String(u));
    return { ok: true, json: async () => (String(u).endsWith(PATH) ? served : {}) } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
async function mount(q: string, primary = true) {
  USER.user = { email: 'x', is_admin: true, is_primary_admin: primary };
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=${q}`]}><ChartMaps /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
  return r;
}
const wanted = () => asked.filter((u) => u.endsWith(PATH)).length;

const OLD = /1-, 5- and 15-minute/;
const tabText = (c: HTMLElement) => c.querySelector('.cm-tabs a[aria-selected="true"]')!.textContent;

describe('👀 the Watch route', () => {
  it('on: the tab and the title read 👀 Watch List, over its own line and not the old description', async () => {
    served = fixture.on;
    const { container, getByTestId, queryByTestId } = await mount('gajjala_watch');
    expect(tabText(container)).toBe('👀 Watch List');
    expect(container.querySelector('.cw-head h2')!.textContent).toBe('👀 Watch List');
    expect(getByTestId('cw-blurb').textContent).toBe('Every strategy in one place: Intraday, Swing and Long Term.');
    expect(queryByTestId('cm-blurb')).toBeNull();
    expect(container.textContent).not.toMatch(OLD);
  });
  it.each([['off', 'gajjala_watch', () => ({ state: 'off' })], ['view=gg', 'gajjala_watch&view=gg', () => fixture.on],
    ['a focus with no card', 'gajjala_watch&focus=ZZZZ', () => fixture.on]])('the old board (%s) keeps its own description, once', async (_n, q, s) => {
    served = s();
    const { container, queryAllByTestId, queryByTestId } = await mount(q);
    expect(queryByTestId('ggw-stub')).not.toBeNull();
    expect(queryAllByTestId('cm-blurb')).toHaveLength(1);
    expect(container.textContent).toMatch(OLD);
    expect(queryByTestId('cw-blurb')).toBeNull();
  });
  it('NEGATIVE: while the answer is on its way neither description is drawn', async () => {
    vi.stubGlobal('fetch', vi.fn((u: RequestInfo | URL) => (String(u).endsWith(PATH) ? new Promise(() => {})
      : Promise.resolve({ ok: true, json: async () => ({}) } as unknown as Response))));
    const { container, queryByTestId } = await mount('gajjala_watch');
    expect(queryByTestId('cw-loading')).not.toBeNull();
    expect(queryByTestId('cm-blurb')).toBeNull();
    expect(container.textContent).not.toMatch(OLD);
  });
  it('NEGATIVE: another tab still draws its description in its own place', async () => {
    served = fixture.on;
    const { queryAllByTestId } = await mount('vcp');
    expect(queryAllByTestId('cm-blurb')).toHaveLength(1);
  });
  it('on: Common Watch, and the old board is not mounted', async () => {
    served = fixture.on;
    const { queryByTestId } = await mount('gajjala_watch');
    expect(queryByTestId('cw-board')).not.toBeNull();
    expect(queryByTestId('ggw-stub')).toBeNull();
  });
  it('off: the old board', async () => {
    served = { state: 'off' };
    const { queryByTestId } = await mount('gajjala_watch');
    expect(queryByTestId('ggw-stub')).not.toBeNull();
    expect(queryByTestId('cw-board')).toBeNull();
  });
  it('NEGATIVE: a loaded co-owner gets neither board and asks nothing', async () => {
    served = fixture.on;
    const { queryByTestId } = await mount('gajjala_watch', false);
    expect(queryByTestId('cw-board')).toBeNull();
    expect(queryByTestId('ggw-stub')).toBeNull();
    expect(wanted()).toBe(0);
  });
  it('NEGATIVE: the 🚩 tab never asks for it', async () => {
    served = fixture.on;
    const { queryByTestId } = await mount('gajjala');
    expect(queryByTestId('gg-stub')).not.toBeNull();
    expect(wanted()).toBe(0);
  });
});
