/* 🔔 /chart/:symbol (2026-12-30, spec alert_links §3.3). The REAL store and the REAL ⤢ host; only the chart itself is a stub. */
import { Suspense, lazy, StrictMode } from 'react';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation, useNavigate, type NavigateFunction } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => ({ who: { user: null as any, loading: false }, opens: [] as any[] }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => h.who }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../components/ExpandView', async () => {
  const { Link } = await import('react-router-dom');
  return {
    default: ({ open, onClose }: any) => {
      h.opens.push(open);
      return (
        <div role="dialog" data-tf={open.tf} data-symbol={open.symbol} data-note={open.note ?? ''}>
          <button onClick={onClose}>close chart</button>
          <Link to="/slow">ticker in chart</Link>
        </div>
      );
    },
  };
});

import ExpandViewHost from '../components/ExpandViewHost';
import { publishCachedUser } from '../hooks/userCache';
import { ALERT_NO_FRAME_NOTE } from '../lib/alertChart';
import { closeExpandView, setExpandTf } from '../lib/expandView';
import { AlertChartPage } from './AlertChart';

const enc = encodeURIComponent;
const WATCH = '/chart-maps?tab=gajjala_watch&focus=SNTI';
const link = (sym: string, k: string, to: string) => `/chart/${sym}?k=${k}&to=${enc(to)}`;
const OWNER = { is_admin: true, is_primary_admin: true };
const be = (user: any, loading = false) => { h.who = { user, loading }; publishCachedUser(user); };

let go: NavigateFunction;
let trail: string[];
function Where() {
  const l = useLocation();
  go = useNavigate();
  const at = l.pathname + l.search;
  if (trail[trail.length - 1] !== at) trail.push(at);
  return null;
}
const Slow = lazy(() => new Promise<never>(() => {}));
const settle = () => act(async () => { for (let i = 0; i < 8; i += 1) await new Promise((r) => { setTimeout(r, 0); }); });
const tree = (entries: string[], hostLast = false) => (
  <MemoryRouter initialEntries={entries}>
    <Where />
    {!hostLast && <ExpandViewHost />}
    <Suspense fallback={<p>wait</p>}>
      <Routes>
        <Route path="/chart/:symbol" element={<AlertChartPage />} />
        <Route path="/slow" element={<Slow />} />
        <Route path="*" element={<p>other page</p>} />
      </Routes>
    </Suspense>
    {hostLast && <ExpandViewHost />}
  </MemoryRouter>
);
const mount = async (...entries: string[]) => { const r = render(tree(entries)); await settle(); return r; };
const chart = () => screen.queryByRole('dialog');
const shown = () => { const d = chart(); return d && [d.dataset.symbol, d.dataset.tf]; };

beforeEach(() => { trail = []; h.opens = []; be(OWNER); });
afterEach(() => { act(() => closeExpandView()); cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe('the owner', () => {
  it('an A+ link opens the chart on 5 minutes, with the alert defaults asked for; closing goes to the 👀 Watch card', async () => {
    await mount(link('SNTI', 'gajjala_setup', WATCH));
    expect(shown()).toEqual(['SNTI', '5m']);
    expect(h.opens[0]).toMatchObject({ from: 'alert:gajjala_setup', alert: true });
    fireEvent.click(screen.getByText('close chart'));
    await settle();
    expect(chart()).toBeNull();
    expect(trail).toEqual([link('SNTI', 'gajjala_setup', WATCH), WATCH]);
  });

  it('closing REPLACES the chart in the history: Back goes to where he was, not to the chart again', async () => {
    await mount('/start');
    act(() => go(link('SNTI', 'gajjala_setup', WATCH)));
    await settle();
    expect(shown()).toEqual(['SNTI', '5m']);               // opened from inside the app, not closed by the page change
    fireEvent.click(screen.getByText('close chart'));
    await settle();
    act(() => go(-1));
    await settle();
    expect(trail[trail.length - 1]).toBe('/start');
    expect(chart()).toBeNull();
  });

  it('opens wherever the host sits in the shell: the host closes ⤢ on a page change BEFORE this page opens it', async () => {
    render(tree(['/start'], true));
    await settle();
    act(() => go(link('SNTI', 'gajjala_setup', WATCH)));
    await settle();
    expect(shown()).toEqual(['SNTI', '5m']);
  });

  it('Back while the chart is open closes it and does not go to the alert page', async () => {
    await mount('/start');
    act(() => go(link('SNTI', 'gajjala_setup', WATCH)));
    await settle();
    act(() => go(-1));
    await settle();
    expect(chart()).toBeNull();
    expect(trail).not.toContain(WATCH);
    expect(trail[trail.length - 1]).toBe('/start');
  });

  it('a reload opens the same chart again, on the alert frame: his own frame is not in the address', async () => {
    const at = link('SNTI', 'gajjala_setup', WATCH);
    const first = await mount(at);
    act(() => setExpandTf('1D'));
    expect(shown()).toEqual(['SNTI', '1D']);
    expect(trail).toEqual([at]);
    first.unmount();
    await mount(at);
    expect(shown()).toEqual(['SNTI', '5m']);
  });

  it('under the chart: the ticker opens its SEPA detail, and the alert page has its link', async () => {
    await mount(link('SNTI', 'long_term', '/chart-maps?tab=long_term'));
    expect(shown()).toEqual(['SNTI', '1D']);
    expect(screen.getByText('SNTI').getAttribute('href')).toMatch(/^\/sepa\/SNTI/);
    expect(screen.getByText("Open the alert's page").getAttribute('href')).toBe('/chart-maps?tab=long_term');
  });

  it('a second alert while the first is open: its own chart, and never the first one\'s page', async () => {
    await mount(link('SNTI', 'gajjala_setup', WATCH));
    const second = link('INTU', 'long_term', '/chart-maps?tab=long_term');
    act(() => go(second));
    await settle();
    expect(shown()).toEqual(['INTU', '1D']);
    expect(trail).toEqual([link('SNTI', 'gajjala_setup', WATCH), second]);
    fireEvent.click(screen.getByText('close chart'));
    await settle();
    expect(trail[trail.length - 1]).toBe('/chart-maps?tab=long_term');
    expect(trail).not.toContain(WATCH);
  });

  it('a second alert on the SAME stock, pushed or replacing, opens on its own frame', async () => {
    await mount(link('SNTI', 'gajjala_setup', WATCH));
    act(() => go(link('SNTI', 'gajjala_1m_setup', '/a')));
    await settle();
    expect(shown()).toEqual(['SNTI', '1m']);
    act(() => go(link('SNTI', 'long_term', '/b'), { replace: true }));
    await settle();
    expect(shown()).toEqual(['SNTI', '1D']);
    expect(trail).not.toContain('/a');
    fireEvent.click(screen.getByText('close chart'));
    await settle();
    expect(trail[trail.length - 1]).toBe('/b');
  });

  it('a link inside the chart to a page still loading goes there, not to the alert page', async () => {
    await mount(link('SNTI', 'gajjala_setup', WATCH));
    fireEvent.click(screen.getByText('ticker in chart'));
    await settle();
    expect(chart()).toBeNull();
    expect(trail).toEqual([link('SNTI', 'gajjala_setup', WATCH), '/slow']);
  });

  it('StrictMode (his dev build) opens it once and stays', async () => {
    render(<StrictMode>{tree([link('SNTI', 'gajjala_setup', WATCH)])}</StrictMode>);
    await settle();
    expect(shown()).toEqual(['SNTI', '5m']);
    expect(new Set(trail)).toEqual(new Set([link('SNTI', 'gajjala_setup', WATCH)]));
  });

  it('saves nothing and asks the api for nothing', async () => {
    const set = vi.spyOn(Storage.prototype, 'setItem');
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    await mount(link('SNTI', 'gajjala_setup', WATCH));
    fireEvent.click(screen.getByText('close chart'));
    await settle();
    expect(set).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe('NEGATIVE', () => {
  it('a ticker nobody stores still opens: the chart says what is missing', async () => {
    await mount(link('ZZZZ', 'gajjala_setup', '/x'));
    expect(shown()).toEqual(['ZZZZ', '5m']);
  });

  it('an unknown kind, or none, opens on Daily with the sentence', async () => {
    for (const at of [link('SNTI', 'brand_new_kind', '/x'), '/chart/SNTI']) {
      const r = await mount(at);
      expect(shown()).toEqual(['SNTI', '1D']);
      expect(chart()!.dataset.note).toBe(ALERT_NO_FRAME_NOTE);
      r.unmount();
    }
  });

  it('not a plain ticker → the alert page, or /alerts; no chart', async () => {
    for (const [at, to] of [[link('%5EGSPC', 'long_term', '/portfolio'), '/portfolio'], ['/chart/ES%3DF', '/alerts'], ['/chart/..%2Fx?to=//evil.test', '/alerts']]) {
      const r = await mount(at);
      expect(trail[trail.length - 1]).toBe(to);
      r.unmount();
    }
    expect(h.opens).toEqual([]);
  });

  it('Auto-Pilot and an acknowledging link go to their own page, untouched', async () => {
    for (const [k, to] of [['autopilot', '/trading'], ['position_alert', '/portfolio?ack=SNTI']]) {
      const r = await mount(link('SNTI', k, to));
      expect(trail[trail.length - 1]).toBe(to);
      r.unmount();
    }
    expect(h.opens).toEqual([]);
  });

  it('an unsafe way out is never followed', async () => {
    await mount(link('SNTI', 'gajjala_setup', '//evil.test'));
    fireEvent.click(screen.getByText('close chart'));
    await settle();
    expect(trail[trail.length - 1]).toBe('/sepa/SNTI');
  });

  it('a friend, a co-owner and a failed sign-in check land where they land today; the chart is never mounted', async () => {
    for (const user of [{ is_admin: false }, { is_admin: false, is_primary_admin: false }, { is_admin: true, is_primary_admin: false }, null]) {
      be(user);
      const r = await mount(link('SNTI', 'gajjala_setup', WATCH));
      expect(trail[trail.length - 1]).toBe(WATCH);
      r.unmount();
    }
    expect(h.opens).toEqual([]);
  });

  it('while it is still asking who he is: a loader, no jump; then the chart', async () => {
    be(null, true);
    const at = link('SNTI', 'gajjala_setup', WATCH);
    const r = await mount(at);
    expect(screen.getByText('Loading…')).toBeTruthy();
    expect(trail).toEqual([at]);
    expect(h.opens).toEqual([]);
    act(() => be(OWNER));
    r.rerender(tree([at]));
    await settle();
    expect(shown()).toEqual(['SNTI', '5m']);
  });
});
