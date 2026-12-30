/* ⤢ HIS CALL 1's other value, `live`, OFF as shipped (2026-12-29, spec shared-expand rev 2 §3.5). The constant is mocked here
 * only. One frames GET per open, however often the page re-renders; and a chart that cannot be loaded leaves the page alone. */
import { act, cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../lib/expandView', async (orig) => ({ ...(await orig<typeof import('../lib/expandView')>()), EXPAND_READS: 'live' }));
const chart = vi.hoisted(() => ({ props: [] as any[] }));
vi.mock('./TvcChart', () => ({ default: (p: any) => { chart.props.push(p); return <div data-testid="chart" />; } }));
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { publishCachedUser } from '../hooks/userCache';
import type { CurrentUser } from '../hooks/useUser';
import { closeExpandView, openExpandView } from '../lib/expandView';
import * as Data from '../hooks/useExpandData';
import * as Card from './GgCardView';
import ExpandViewHost from './ExpandViewHost';

vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: null, loading: false }) }));
const fetchMock = vi.fn(async (_u: string) => ({ ok: true, status: 200, json: async () => ({ state: 'ok', symbol: 'MU', frames: [], is_today: true }) }));
const settle = () => act(async () => { for (let i = 0; i < 12; i += 1) await new Promise<void>((r) => { (globalThis as any).setImmediate(r); }); });
beforeAll(async () => { await import('./ExpandView'); });
beforeEach(() => {
  fetchMock.mockClear(); chart.props.length = 0;
  vi.stubGlobal('fetch', fetchMock); vi.stubGlobal('IntersectionObserver', undefined); vi.stubGlobal('EventSource', class {});
  act(() => publishCachedUser({ is_primary_admin: true } as CurrentUser));
});
afterEach(() => { act(() => closeExpandView()); cleanup(); act(() => publishCachedUser(null)); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const page = (n: number) => <MemoryRouter><i>{n}</i><ExpandViewHost /></MemoryRouter>;

describe('live mode', () => {
  it('one frames GET per open even when the page re-renders; the chart gets the frame and no stored bars', async () => {
    const stored = vi.spyOn(Data, 'useExpandData');
    const r = render(page(0));
    act(() => openExpandView({ symbol: 'MU', tf: '5m', from: 't' })); await settle();
    for (let i = 1; i < 5; i += 1) { r.rerender(page(i)); await settle(); }
    expect(fetchMock.mock.calls.map((c) => String(c[0]))).toEqual([expect.stringMatching(/\/chart-maps\/gajjala\/frames\/MU$/)]);
    expect(stored).not.toHaveBeenCalled();
    const v = chart.props.at(-1).view;
    expect(v.tf).toBe('5m');
    expect('stored' in v).toBe(false);
  });

  it('NEGATIVE a view that throws: words and a Close, the page stays; Escape closes it', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(Card, 'GgCardView').mockImplementation(() => { throw new Error('boom'); });
    render(page(7));
    act(() => openExpandView({ symbol: 'MU', tf: null, from: 't' })); await settle();
    expect(screen.getByRole('alert').textContent).toContain('The full chart could not be opened.');
    expect(screen.getByText('7')).toBeTruthy();
    act(() => { document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); });
    expect(screen.queryByRole('alert')).toBeNull();
  });
});
