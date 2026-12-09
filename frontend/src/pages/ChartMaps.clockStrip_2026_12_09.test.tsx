/* ⏰ clock strip on 👀 Gajjala's Watch (2026-12-09, ggclock spec §3.6 / WP fe-watch-mount). Ajay: "we have done some
 * ideal time for trading can you add that some where on the page to show clock and may be like an indicator or tag to
 * show our ideal time and percentage of winenrs". The page hands the Watch head TWO nodes: the owner-only 🚦 QQQ chip
 * (first) and the ⏰ strip (always). The board stub renders its headExtra; the chip and the strip are markers.
 * NEGATIVES: a loaded co-owner gets no board at all; ?tab=gajjala gets no PAGE-level clock (the board owns its own). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { ReactNode } from 'react';

const USER = vi.hoisted(() => ({ user: null as null | Record<string, unknown>, loading: true }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: USER.user, loading: USER.loading }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts']), catalog: [], email: null }),
}));
vi.mock('../components/GajjalaWatchBoard', () => ({
  default: ({ headExtra }: { headExtra?: ReactNode }) => <div data-testid="ggw-stub">{headExtra}</div>,
}));
vi.mock('../components/GgTimeWindow', () => ({
  GgTimeWindow: () => <span data-testid="clock-marker" />,
  default: () => <span data-testid="clock-marker" />,
}));
vi.mock('../components/QqqFlowChip', () => ({ default: () => <span data-testid="qqq-marker" /> }));
vi.mock('../components/GajjalaBoard', () => ({ default: () => <div data-testid="gg-stub" /> }));
vi.mock('../components/LukBoard', () => ({ default: () => <div data-testid="luk-stub" /> }));
vi.mock('../components/LongTermBoard', () => ({ default: () => <div data-testid="lt-stub" /> }));

import ChartMaps from './ChartMaps';

const BOARD = { tab: 'zones', count: 0, matched: 0, scanned: 100, tiles: [], disclaimer: 'Study board.' };
beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    return { ok: true, json: async () => (url.includes('/chart-maps?') ? BOARD : {}) } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function mount(tab: string) {
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=${tab}`]}><ChartMaps /></MemoryRouter>);
  await act(async () => { await new Promise((res) => setTimeout(res, 20)); });
  return r;
}
const owner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: true }; USER.loading = false; };
const coOwner = () => { USER.user = { email: 'x', is_admin: true, is_primary_admin: false }; USER.loading = false; };
const markers = (el: HTMLElement) => Array.from(el.querySelectorAll('[data-testid$="-marker"]'))
  .map((n) => n.getAttribute('data-testid'));

async function readSource(rel: string): Promise<string> {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const fs: any = mod?.default || mod;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const MOUNT_LINE =
  '<GajjalaWatchBoard headExtra={<>{me?.is_primary_admin ? <QqqFlowChip /> : null}<GgTimeWindow /></>} />';

describe('⏰ the 👀 Watch head carries the clock strip', () => {
  it('owner: both markers inside the board head, QQQ first', async () => {
    owner();
    const { getByTestId } = await mount('gajjala_watch');
    const stub = getByTestId('ggw-stub');
    expect(markers(stub)).toEqual(['qqq-marker', 'clock-marker']);
  });
  it('while /auth/me loads: the clock is there, the owner-only QQQ chip is not', async () => {
    USER.user = null; USER.loading = true;
    const { getByTestId, queryByTestId } = await mount('gajjala_watch');
    const stub = getByTestId('ggw-stub');
    expect(markers(stub)).toEqual(['clock-marker']);
    expect(queryByTestId('qqq-marker')).toBeNull();
  });
  it('NEGATIVE: a loaded co-owner gets no board and no marker', async () => {
    coOwner();
    const { queryByTestId } = await mount('gajjala_watch');
    expect(queryByTestId('ggw-stub')).toBeNull();
    expect(queryByTestId('clock-marker')).toBeNull();
    expect(queryByTestId('qqq-marker')).toBeNull();
  });
  it('NEGATIVE: ?tab=gajjala — the PAGE mounts no clock (the board owns its own)', async () => {
    owner();
    const { queryByTestId } = await mount('gajjala');
    expect(queryByTestId('gg-stub')).not.toBeNull();
    expect(queryByTestId('ggw-stub')).toBeNull();
    expect(queryByTestId('clock-marker')).toBeNull();
    expect(queryByTestId('qqq-marker')).toBeNull();
  });
});

describe('⏰ source guards', () => {
  it('ChartMaps.tsx carries the §3.6 mount line exactly once', async () => {
    const src = await readSource('src/pages/ChartMaps.tsx');
    expect(src.split(MOUNT_LINE).length - 1).toBe(1);
    expect(src).toContain("import { GgTimeWindow } from '../components/GgTimeWindow';");
    expect(src).not.toContain('headExtra={me?.is_primary_admin ? <QqqFlowChip /> : undefined}');
  });
  it('NEGATIVE: GajjalaWatchBoard.tsx never imports the clock strip', async () => {
    const src = await readSource('src/components/GajjalaWatchBoard.tsx');
    expect(src).not.toMatch(/GgTimeWindow|useGgTimeWindows|ggTimeWindows/);
  });
});
