/* 🔔 The in-app ways from an alert to its chart (2026-12-30, spec alert_links §3.6, WP-C): /alerts, the 🔔 bell, /notifications,
 * the breakout toast. The REAL ⤢ button and store. NEGATIVES: anyone but the owner sees the page as it was (same DOM, same
 * hrefs); every ticker keeps its SEPA link; no link inside a link; ⤢ never navigates and never dismisses; it asks nothing. */
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CurrentUser } from '../hooks/useUser';
import { publishCachedUser } from '../hooks/userCache';

const h = vi.hoisted(() => ({ dismiss: vi.fn(), dismissAll: vi.fn(), alerts: [] as any[] }));
vi.mock('../hooks/useBreakouts', () => ({
  useBreakouts: () => ({ alerts: h.alerts, newAlerts: [], dismiss: h.dismiss, dismissAll: h.dismissAll }),
}));

import { _resetAlertHistoryCache } from '../hooks/useAlertHistory';
import { ALERT_NO_FRAME_NOTE } from '../lib/alertChart';
import { closeExpandView, useExpandOpen } from '../lib/expandView';
import { AlertsPage } from '../pages/Alerts';
import { AlertChartButton } from './AlertChartButton';
import { AlertItems, type AlertItem } from './AlertItems';
import { BreakoutAlertBanner } from './BreakoutAlertBanner';
import { NotificationBell } from './NotificationBell';
import { PushHistoryPanel } from './PushHistoryPanel';
import { TickerChips } from './TickerChips';

const OWNER = { is_admin: true, is_primary_admin: true } as unknown as CurrentUser;
const FRIEND = { is_admin: true, is_primary_admin: false } as unknown as CurrentUser;
const enc = encodeURIComponent;
const WATCH = '/chart-maps?tab=gajjala_watch&focus=SNTI';
const FADE = '/chart-maps?tab=gajjala&sub=horizontal_fade&focus=RFL';

const row = (o: Record<string, unknown>) => ({
  _id: String(o.kind), ts: Math.floor(Date.now() / 1000) - 60, ts_iso: '', title: `T ${o.kind}`, body: 'b', ticker: null, tickers: null,
  url: null, user_email: null, sent: 1, failed: 0, total: 1, source: 'push', ...o,
});
const APLUS = row({ kind: 'gajjala_setup', ticker: 'SNTI', url: WATCH });
const DIGEST = row({ kind: 'growth_demand_alert', tickers: ['AAA', 'BBB'], url: '/chart-maps?tab=growth' });
const PILOT = row({ kind: 'autopilot', ticker: 'MU', url: '/trading' });
const ACK = row({ kind: 'position_alert', ticker: 'MU', url: '/portfolio?ack=MU' });
const OPS = row({ kind: 'ops_alert', url: '/alerts' });
const NOURL = row({ kind: 'todo_reminder' });
const ENTRIES: AlertItem[] = [
  { symbol: 'CRWV', text: '🆕 CRWV 13:17 burst', url: '/sepa/CRWV?tab=tape', pushed: true },
  { symbol: 'NVDA', text: 'a line without its name', url: '/chart-maps?tab=support&symbol=NVDA', pushed: true },
  { symbol: null, text: 'Not advice.', url: null, pushed: true },
];
const ITEMS = row({ kind: 'trade_flash', tickers: ['CRWV', 'NVDA'], url: '/sepa/CRWV?tab=tape', items_not_stored: 0, items: ENTRIES });
const ALL = [APLUS, DIGEST, PILOT, ACK, OPS, NOURL, ITEMS];

let fetched: string[];
let where = '';
function Where() { const l = useLocation(); where = l.pathname + l.search; return null; }
const draw = (ui: React.ReactNode, at = '/alerts') => render(<MemoryRouter initialEntries={[at]}>{ui}<Where /></MemoryRouter>);
const opened = () => renderHook(() => useExpandOpen()).result.current;
const hrefs = (c: ParentNode) => [...c.querySelectorAll('a')].map((a) => a.getAttribute('href'));
const chartButtons = () => screen.queryAllByTestId(/^expand-btn-/);

beforeEach(() => {
  fetched = [];
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    fetched.push(String(u));
    return { ok: true, status: 200, json: async () => (String(u).includes('/notifications/recent') ? { rows: ALL } : {}) } as Response;
  }));
  h.alerts = [{ _id: 'b1', ts: 1, ts_iso: '', ticker: 'MU', kind: 'volume_breakout', reason: 'r', score: null, context: {} }];
  closeExpandView();
  _resetAlertHistoryCache();
  publishCachedUser(OWNER);
});
afterEach(() => {
  cleanup();
  act(() => { closeExpandView(); publishCachedUser(null); });
  vi.unstubAllGlobals(); vi.clearAllMocks();
});

async function bell() {
  const r = draw(<NotificationBell />, '/track');
  await waitFor(() => expect(fetched.length).toBeGreaterThan(0));
  fireEvent.click(screen.getByRole('button', { name: /Notifications/ }));
  await screen.findAllByTestId('bell-row');
  return r;
}
async function history() {
  const r = draw(<PushHistoryPanel />, '/notifications');
  await screen.findAllByTestId('ph-row');
  return r;
}
async function alerts() {
  const r = draw(<AlertsPage />, '/alerts?kinds=all');
  await screen.findAllByTestId('alert-row');
  return r;
}

describe('AlertChartButton', () => {
  it.each([
    ['gajjala_setup', WATCH, '5m', null],
    ['gajjala_vol_dried', FADE, '15m', null],
    ['gajjala_audited_setup', null, '5m', null],
    ['long_term', '/chart-maps?tab=long_term', '1D', null],
    ['price_alert', '/sepa/MU', '1D', ALERT_NO_FRAME_NOTE],
    ['a_kind_nobody_wrote', null, '1D', ALERT_NO_FRAME_NOTE],
  ])('%s %s opens on %s with the alert set', (kind, url, tf, note) => {
    draw(<AlertChartButton symbol="mu" kind={kind} url={url} from="t" />);
    const btn = screen.getByTestId('expand-btn-MU');
    expect(btn.className).toBe('expand-btn alert-chart-btn');
    fireEvent.click(btn);
    expect(opened()).toEqual({ symbol: 'MU', tf, note, from: 't', opener: btn, alert: true });
    expect(fetched).toEqual([]);
  });
  it('NEGATIVE: an index, a future, junk, or not the owner → nothing drawn', () => {
    for (const s of ['^GSPC', 'ES=F', '?', '']) { draw(<AlertChartButton symbol={s} from="t" />); expect(chartButtons()).toHaveLength(0); cleanup(); }
    for (const u of [FRIEND, null]) { publishCachedUser(u); draw(<AlertChartButton symbol="MU" from="t" />); expect(chartButtons()).toHaveLength(0); cleanup(); }
  });
});

describe('TickerChips `after`', () => {
  it('draws it after each link, outside the link; NEGATIVE: absent, or drawing nothing → the same DOM', () => {
    const bare = draw(<TickerChips tickers={['AAA', 'BBB']} fromKey="alerts" />).container.innerHTML;
    cleanup();
    expect(draw(<TickerChips tickers={['AAA', 'BBB']} fromKey="alerts" after={() => null} />).container.innerHTML).toBe(bare);
    cleanup();
    const { container } = draw(<TickerChips tickers={['AAA', 'BBB']} fromKey="alerts" after={(s) => <i>{s}!</i>} />);
    expect([...container.querySelectorAll('i')].map((x) => x.textContent)).toEqual(['AAA!', 'BBB!']);
    expect(container.querySelectorAll('a i')).toHaveLength(0);
  });
});

describe('/alerts', () => {
  it('a ⤢ beside every ticker, on that alert\'s frame; the ticker still opens SEPA; nothing navigates', async () => {
    const { container } = await alerts();
    const cell = screen.getByTestId('alert-tk-SNTI');
    expect(within(cell).getByRole('link').getAttribute('href')).toMatch(/^\/sepa\/SNTI\?tab=supply&from=alerts/);
    const asked = fetched.length;
    fireEvent.click(within(cell).getByTestId('expand-btn-SNTI'));
    expect(opened()).toMatchObject({ symbol: 'SNTI', tf: '5m', note: null, alert: true, from: 'Alerts' });
    expect(where).toBe('/alerts?kinds=all');
    expect(fetched).toHaveLength(asked);
    for (const s of ['AAA', 'BBB', 'CRWV', 'NVDA']) expect(screen.getByTestId(`expand-btn-${s}`)).toBeInTheDocument();
    expect(container.querySelectorAll('a a, a button')).toHaveLength(0);
  });
  it('an entry of a consolidated push: the button follows its symbol, the push kind picks the frame', () => {
    draw(<AlertItems kind="gajjala_setup" items={ENTRIES} />);
    const lines = screen.getAllByTestId('alert-item');
    expect(lines[0].textContent).toBe('🆕 CRWV⤢ 13:17 burst');
    expect(within(lines[0]).getByRole('link').getAttribute('href')).toMatch(/^\/sepa\/CRWV\?tab=tape/);
    expect(within(lines[1]).getByRole('link').getAttribute('href')).toBe('/chart-maps?tab=support&symbol=NVDA');
    fireEvent.click(within(lines[1]).getByTestId('expand-btn-NVDA'));
    expect(opened()).toMatchObject({ symbol: 'NVDA', tf: '5m', alert: true });
    expect(within(lines[2]).queryByRole('button')).toBeNull();
  });
  it('a Fade potential: the ⤢ of the push\'s own ticker opens 15m, as the push tap does; its link keeps the served page', async () => {
    const plain = (s: string) => `/chart-maps?tab=gajjala&focus=${s}`;          // push/recent item_url: no `sub`
    const line = (s: string) => ({ symbol: s, text: `${s} · Horizontal Fade`, url: plain(s), pushed: true });
    const rows = [row({ kind: 'gajjala_potential', ticker: 'RFL', url: FADE, items_not_stored: 0, items: [line('RFL'), line('SNTI')] })];
    vi.stubGlobal('fetch', vi.fn(async (u: string) => ({ ok: true, status: 200, json: async () => (String(u).includes('/notifications/recent') ? { rows } : {}) } as Response)));
    await alerts();
    const lines = screen.getAllByTestId('alert-item');
    expect(within(lines[0]).getByRole('link').getAttribute('href')).toBe(plain('RFL'));
    fireEvent.click(within(lines[0]).getByTestId('expand-btn-RFL'));
    expect(opened()).toMatchObject({ symbol: 'RFL', tf: '15m', note: null, alert: true });
    // NEGATIVE: another name in the same push does not take the push's url
    fireEvent.click(within(lines[1]).getByTestId('expand-btn-SNTI'));
    expect(opened()).toMatchObject({ symbol: 'SNTI', tf: '5m', note: null });
  });
  it('an entry\'s own url still picks its frame: another name, no ticker on the push, or no url on it', () => {
    const items: AlertItem[] = [{ symbol: 'RFL', text: 'RFL x', url: FADE, pushed: true }];
    for (const push of [{ ticker: 'MU', url: WATCH }, { ticker: null, url: WATCH }, { ticker: 'RFL', url: null }]) {
      draw(<AlertItems kind="gajjala_potential" items={items} {...push} />);
      fireEvent.click(screen.getByTestId('expand-btn-RFL'));
      expect(opened()).toMatchObject({ symbol: 'RFL', tf: '15m' });
      act(() => closeExpandView()); cleanup();
    }
  });
  it('NEGATIVE: not the owner → no ⤢, and the page a signed-out reader gets', async () => {
    publishCachedUser(null);
    const none = (await alerts()).container.innerHTML;
    cleanup(); _resetAlertHistoryCache(); publishCachedUser(FRIEND);
    const { container } = await alerts();
    expect(container.innerHTML).toBe(none);
    expect(chartButtons()).toHaveLength(0);
    expect(container.innerHTML).not.toContain('/chart/');
  });
});

describe.each([['the bell', bell, 'bell-row'], ['/notifications', history, 'ph-row']] as const)('%s', (name, open, testid) => {
  const titleHref = (kind: string) => screen.queryByRole('link', { name: new RegExp(`T ${kind}$`) })?.getAttribute('href') ?? null;
  it('the title of a stock push opens its chart; the chip keeps SEPA', async () => {
    const { container } = await open();
    expect(titleHref('gajjala_setup')).toBe(`/chart/SNTI?k=gajjala_setup&to=${enc(WATCH)}`);
    expect(hrefs(screen.getAllByTestId(testid)[0]).filter((x) => x?.startsWith('/sepa/SNTI?tab=supply'))).toHaveLength(1);
    expect(container.querySelectorAll('a a')).toHaveLength(0);
    expect(chartButtons()).toHaveLength(0);          // the title is the way to the chart here
  });
  it('NEGATIVE: a digest without a ticker, Auto-Pilot, an ack link and a page alert keep their url; no url → no link', async () => {
    await open();
    expect(['growth_demand_alert', 'autopilot', 'position_alert', 'ops_alert', 'todo_reminder'].map(titleHref))
      .toEqual(['/chart-maps?tab=growth', '/trading', '/portfolio?ack=MU', '/alerts', null]);
  });
  it('NEGATIVE: not the owner → every title keeps its own url', async () => {
    publishCachedUser(FRIEND);
    const { container } = await open();
    expect(titleHref('gajjala_setup')).toBe(WATCH);
    expect(hrefs(container).some((x) => x?.startsWith('/chart/'))).toBe(false);
    if (name === '/notifications') expect(container.textContent).toContain('Tap the title to open its target page, or a ticker chip to open that name.');
  });
  it('a push with a ticker but no url still has a chart; NEGATIVE: another site keeps its address', async () => {
    const rows = [row({ kind: 'long_term', ticker: 'INTU' }), row({ kind: 'gajjala_setup', ticker: 'MU', url: 'https://x.test/a' })];
    vi.stubGlobal('fetch', vi.fn(async (u: string) => { fetched.push(String(u)); return { ok: true, status: 200, json: async () => ({ rows }) } as Response; }));
    const { container } = await open();
    expect(titleHref('long_term')).toBe('/chart/INTU?k=long_term');
    expect(hrefs(container).some((x) => x?.startsWith('/chart/MU'))).toBe(false);
  });
});

describe('the breakout toast', () => {
  it('⤢ in its head opens Daily; the card still links to SEPA; it neither navigates nor dismisses', () => {
    draw(<BreakoutAlertBanner />, '/track');
    const card = screen.getByRole('link', { name: /Open MU/ });
    expect(card.getAttribute('href')).toBe('/sepa/MU');
    const btn = screen.getByTestId('expand-btn-MU');
    expect(btn.nextElementSibling).toBe(screen.getByRole('button', { name: 'Dismiss alert' }));
    expect(fireEvent.click(btn)).toBe(false);
    expect(opened()).toMatchObject({ symbol: 'MU', tf: '1D', note: null, alert: true, from: 'Breakout toast' });
    expect(where).toBe('/track');
    expect(h.dismiss).not.toHaveBeenCalled();
    expect(h.dismissAll).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss alert' }));
    expect(h.dismiss).toHaveBeenCalledWith('b1');
  });
  it('NEGATIVE: not the owner, or a row with no ticker → the head as it was', () => {
    publishCachedUser(FRIEND);
    draw(<BreakoutAlertBanner />);
    expect(chartButtons()).toHaveLength(0);
    cleanup(); publishCachedUser(OWNER);
    h.alerts = [{ ...h.alerts[0], ticker: '' }];
    draw(<BreakoutAlertBanner />);
    expect(chartButtons()).toHaveLength(0);
  });
});
