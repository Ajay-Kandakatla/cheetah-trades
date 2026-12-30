/* The page header after 2026-12-28 (header spec rev 2): SPY / QQQ in, the IV badge out, one correction badge, every other
 * control where it was. The real App, NavBar, hooks and store run; only the network and the browser APIs jsdom lacks are
 * stand-ins. Every price, average and date is invented: SPY near 500, QQQ near 400, in a December 2037. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import appSrc from '../App.tsx?raw';

const themeDraws = vi.hoisted(() => ({ n: 0 }));
vi.mock('./ThemeToggle', () => ({ ThemeToggle: () => { themeDraws.n += 1; return <button type="button" className="theme-toggle" aria-label="Theme" />; } }));

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const NOW = Date.parse('2037-12-22T14:02:01-05:00');
const ms = (d: string, t: string) => Date.parse(`${d}T${t}-05:00`);
const session = (date: string, prev: string, eve: string) => ({
  date, prev, overnight_open_ms: ms(eve, '20:00:00'), overnight_close_ms: ms(date, '04:00:00'),
  open_ms: ms(date, '09:30:00'), close_ms: ms(date, '16:00:00'), ext_close_ms: ms(date, '20:00:00'),
});
const row = (c: number) => ({
  ok: true, reason: null, as_of: '2037-12-21', close: c, prev_as_of: '2037-12-18', prev_close: c, bars: 120,
  dates: ['2037-12-18', '2037-12-21'], closes: [c, c],
  curves: [['ema9', 0.99], ['ema21', 0.98], ['ema50', 0.97]].map(([tone, k]) => ({ tone, values: [c * (k as number), c * (k as number)], last: c * (k as number) })),
});
const indexSeed = (spy = 500, qqq = 400) => ({
  server_ms: Date.now(), stale_print_sec: 180, prev_close_tol_pct: 1, calendar_reason: null, rows: { SPY: row(spy), QQQ: row(qqq) },
  sessions: [session('2037-12-21', '2037-12-18', '2037-12-20'), session('2037-12-22', '2037-12-21', '2037-12-21'), session('2037-12-23', '2037-12-22', '2037-12-22')],
});
/* The intraday answer: the last completed bar's close, VWAP and averages as shares of one invented price; then the session VWAP
 * now, and the last 1-minute close across it. */
const five = (px: number, [close, vwap, e9, e21, e50]: number[], bar = '14:00:00') => ({
  ok: true, reason: null, bar_ms: ms('2037-12-22', bar), due_ms: null as number | null, vwap: px * vwap, closes: [px * close, px * close], bars: 300, ema_reason: null as string | null,
  curves: [['ema9', e9], ['ema21', e21], ['ema50', e50]].map(([tone, k]) => ({ tone, values: [px * (k as number) * (vwap < close ? 0.999 : 1.001), px * (k as number)], last: px * (k as number) })),
});
const UP = [1.01, 1, 1.005, 1.004, 1.003];
const DOWN = [0.99, 1, 0.995, 0.996, 0.997];
const at = (t: string) => ms('2037-12-22', t);
const vwapOf = (px: number, over: Any = {}) => ({
  state: 'live', value: px, as_of_ms: at('14:02:00'), minutes: 273, unconfirmed: 0, since_ms: null, next_read_ms: null, read_failed: false, silent_since_ms: null, ...over,
});
const crossOf = (px: number, dir: 'up' | 'down', t = '13:32:00') => ({ bar_ms: at('14:02:00'), close: px, vwap: px, cross: { dir, bar_ms: at(t), close: px, vwap: px } });
const sym = (px: number, over: Any = {}) => ({ seq: 1, vwap: vwapOf(px), m1: null, m5: five(px, UP), check: { minutes: 273, max_vwap_diff: 0.001, lost: 0 }, ...over });
const fiveRead = (row5: (px: number) => unknown = (px) => sym(px), spy = 500, qqq = 400) => ({
  server_ms: Date.now(), boot: 1, frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, reason: null,
  session: { date: '2037-12-22', open_ms: ms('2037-12-22', '09:30:00'), close_ms: ms('2037-12-22', '16:00:00'), next_open_ms: ms('2037-12-23', '09:30:00') },
  rows: { SPY: row5(spy), QQQ: row5(qqq) },
});
const frame = (symbol: string, price: number, prev: number, over: Any = {}) => ({
  type: 'quote.update', ts: 1, payload: { symbol, price, source: 'massive_ws', trade_ts: Date.now() - 500, print: { class: 'regular', prev_close: prev }, ...over },
});
const PRIMARY = [['Morning', 'morning'], ['SEPA', 'sepa'], ['Chart Maps', 'chart-maps'], ['Overnight', 'overnight'], ['Supply / Demand', 'supply-demand']];
const menu = (gauge: boolean) => ({
  primary: PRIMARY.map(([label, f]) => ({ to: `/${f}`, label, feature: f })), scanners: [{ to: '/pullbacks', label: 'Pullbacks', feature: 'pullbacks' }],
  misc: [...(gauge ? [{ to: '/market-gauge', label: 'Market Gauge', feature: 'market-gauge' }] : []), { to: '/alerts', label: 'Alerts', feature: 'alerts' }],
  profile: [{ to: '/portfolio', label: 'Portfolio', feature: 'portfolio' }, { to: '/watchlist', label: 'Watchlist', feature: 'watchlist' }], admin: [], is_owner: false, is_admin: false,
});
const GAUGE = { score: 43, state: 'caution', state_label: 'Caution', as_of_label: 'live 14:02 ET', drivers: [], components: [], exposure_band: { low: 0, high: 25, note: '' }, weekly: { score: 43, state: 'caution', state_label: 'Caution' } };
const IV = { vix: 24.5, prev: 23.5, chg: 1, chg_pct: 4.2, pct_252: 80, regime: 'elevated', regime_label: 'Elevated', term: null, vvix: 101, as_of: '2037-12-21', read: 'Synthetic.', disclaimer: 'Synthetic.' };

class FakeSource {
  static all: FakeSource[] = [];
  readyState = 1;
  on = new Map<string, ((e: Any) => void)[]>();
  constructor() { FakeSource.all.push(this); }
  addEventListener(t: string, fn: (e: Any) => void) { this.on.set(t, [...(this.on.get(t) ?? []), fn]); }
  removeEventListener() {}
  close() {}
}
const push = (evt: Any) => act(() => { for (const s of FakeSource.all) for (const fn of s.on.get('quote.update') ?? []) fn({ data: JSON.stringify(evt) }); });

let phone = false;
let asked: string[];
let hasGauge = true;
let regime = 'market_in_correction';
let seedBody: () => unknown;
let fiveBody: () => unknown;
let hangs = false;                                              // the intraday route never answers
const answer = (u: string): unknown => {
  if (u.endsWith('/me/menu')) return menu(hasGauge);
  if (u.endsWith('/market/gauge')) return GAUGE;
  if (u.endsWith('/market/regime')) return { label: regime, tagline: '', score: 40, as_of: '2037-12-21' };
  if (u.endsWith('/market/index-ema')) return seedBody();
  if (u.endsWith('/market/index-intraday')) return fiveBody();
  if (u.endsWith('/market/iv')) return IV;
  if (u.endsWith('/auth/me')) return { email: 'tester@example.com', display_name: 'Test Person', given_name: 'Test', picture: null, is_default_user: false, is_admin: true, is_primary_admin: true };
  if (u.endsWith('/health/audit')) return { status: 'ok', checks: Array.from({ length: 16 }, (_, i) => ({ name: `c${i}`, category: 'x', ok: true, severity: null })) };
  return null;
};
beforeEach(() => {
  vi.resetModules();
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(NOW);
  FakeSource.all = []; asked = []; phone = false; hangs = false; hasGauge = true; regime = 'market_in_correction'; themeDraws.n = 0;
  seedBody = () => indexSeed();
  fiveBody = () => fiveRead();
  vi.stubGlobal('EventSource', FakeSource);
  vi.stubGlobal('matchMedia', (m: string) => ({ matches: /max-width/.test(m) && phone, media: m, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
  const mem = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => { mem.set(k, v); }, removeItem: (k: string) => { mem.delete(k); }, clear: () => mem.clear() });
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    asked.push(String(u));
    if (hangs && String(u).endsWith('/market/index-intraday')) return new Promise<Response>(() => {});
    const body = answer(String(u));
    return { ok: body !== null, status: body === null ? 404 : 200, json: async () => body, text: async () => '' } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const flush = async (n = 6) => { for (let i = 0; i < n; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };
function layout(isPhone: boolean) {
  phone = isPhone;
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: isPhone ? 430 : 1280 });
}
/** The border and the header as App.tsx mounts them. */
async function header(isPhone: boolean, path = '/morning') {
  layout(isPhone);
  const { NavBar } = await import('./NavBar');
  const { MarketDayBorder } = await import('./MarketDayBorder');
  const r = render(<MemoryRouter initialEntries={[path]}><div className="app"><MarketDayBorder /><NavBar /></div></MemoryRouter>);
  await flush();
  return r;
}
/** Every place the phrase can be read: text nodes and attributes. */
function phrases(root: ParentNode = document): string[] {
  const out: string[] = [];
  const count = (s: string | null) => { for (const m of s?.match(/market in correction/gi) ?? []) out.push(m); };
  for (const el of root.querySelectorAll('*')) {
    if (el.tagName === 'SCRIPT' || el.tagName === 'STYLE') continue;
    for (const n of el.childNodes) if (n.nodeType === 3) count(n.nodeValue);
    for (const a of el.attributes) count(a.value);
  }
  return out;
}
const CONTROLS: Record<string, string[]> = {
  desktop: ['.cm-posture-pill', '.mg-badge', '.hix--bar', '.ollama-icon', '.sh-navchip', '.cm-nav__meta-date', '.theme-toggle', '.cm-search__trigger', '.cm-nav__bell', '.cm-nav__profile-btn'],
  phone: ['.mg-badge', '.sh-navchip', '[aria-label="Search"]', '[aria-label="Open portfolio"]', '[aria-label="Open watchlist"]', '.cm-nav__hamburger'],
};

describe.each([['desktop', false], ['phone', true]] as const)('%s', (name, isPhone) => {
  /* The app SHELL (App.tsx: border, header, posture pill) on a route with no page. Two page bodies print the phrase themselves,
   * unchanged: the /morning brief (backend/morning/brief.py) and /portfolio (MarketPulsePanel). This says nothing about them. */
  it('the app shell, on a route whose body has no such phrase, says "Market in correction" once, in a correction', async () => {
    layout(isPhone);
    const { App } = await import('../App');
    render(<MemoryRouter initialEntries={['/no-such-page']}><App /></MemoryRouter>);
    await flush(12);
    push(frame('SPY', 499, 500));
    expect(phrases()).toEqual(['Market in correction']);
    expect(document.querySelectorAll('.cm-posture-pill')).toHaveLength(1);
    expect(document.querySelectorAll('[data-testid="market-day-border"]')).toHaveLength(1);
    expect(document.querySelectorAll('.hix')).toHaveLength(1);
  }, 30_000);

  it('the pill is the one badge; the gauge keeps its score, word, weekly, class and link', async () => {
    await header(isPhone);
    expect(phrases()).toEqual(['Market in correction']);
    expect(document.querySelector('.cm-posture-pill')!.textContent).toBe('Market in correction');
    const g = document.querySelector('.mg-badge')!;
    expect(g.getAttribute('href')).toBe('/market-gauge');
    expect(g.className).toContain('mg-badge--caution');
    expect(g.getAttribute('aria-label')).toBe('Market gauge: daily Caution 43 of 100, weekly Caution 43 of 100');
    expect(g.textContent).toBe(isPhone ? '●43' : '●43CautionW43live 14:02');
    const border = screen.getByTestId('market-day-border');
    expect(border.style.border).toBe('1px solid rgba(239, 68, 68, 0.5)');
  });

  it('no IV badge and no IV request; every other control is there', async () => {
    await header(isPhone);
    expect(document.querySelector('[class*="iv-badge"]')).toBeNull();
    expect(document.body.innerHTML).not.toMatch(/\bIV\b|\bVIX\b|implied vol/i);
    expect(asked.filter((u) => /\/market\/iv/.test(u))).toEqual([]);
    for (const c of CONTROLS[name]) expect(document.querySelectorAll(c), c).toHaveLength(1);
  });

  it('SPY and QQQ: one link each, live values after a print, nothing interactive inside another', async () => {
    await header(isPhone);
    push(frame('SPY', 499, 500));
    const spy = screen.getByRole('link', { name: /^SPY live quote 499\.00 at 14:02 ET/ });
    expect(spy.getAttribute('href')).toMatch(/^\/sepa\/SPY(\?|$)/);
    expect(screen.getAllByRole('link', { name: /^(SPY|QQQ) / })).toHaveLength(2);
    const strip = document.querySelector('.hix')!;
    expect(strip.classList.contains(isPhone ? 'hix--strip' : 'hix--bar')).toBe(true);
    const nav = document.querySelector('header.cm-nav')!;
    if (isPhone) { expect(nav.contains(strip)).toBe(false); expect(nav.nextElementSibling).toBe(strip); }
    else expect(strip.previousElementSibling).toBe(document.querySelector('.mg-badge'));
    const inter = 'a, button, input, [role="button"], [role="link"]';
    for (const el of document.querySelectorAll(inter)) expect(el.querySelector(inter), el.outerHTML.slice(0, 80)).toBeNull();
    expect(FakeSource.all).toHaveLength(1);
    expect(asked.filter((u) => u.endsWith('/market/index-ema'))).toHaveLength(1);
  });

  it('the intraday line under the quote; the daily row, the quote and the one correction phrase are as they were', async () => {
    fiveBody = () => null;
    const without = await header(isPhone);
    push(frame('SPY', 499, 500));
    const daily = () => [...document.querySelectorAll('.hix .hix-px, .hix .hix-chg, .hix .hix-basis, .hix .hix-ema, .hix .hix-state')].map((e) => e.outerHTML);
    const before = daily();
    expect(screen.getByTestId('hix-5m-SPY').textContent).toBe('5m Unavailable');
    without.unmount();
    vi.resetModules();
    FakeSource.all = []; asked = [];
    fiveBody = () => fiveRead();
    await header(isPhone);
    push(frame('SPY', 499, 500));
    expect(daily()).toEqual(before);
    expect(screen.getByTestId('hix-5m-SPY').textContent).toBe('5m Bullish 14:00 now below VWAP 500.00');
    push(frame('QQQ', 401, 400));
    expect(screen.getByTestId('hix-5m-QQQ').textContent).toBe('5m Bullish 14:00 now above VWAP 400.00');
    expect(phrases()).toEqual(['Market in correction']);
    for (let i = 1; i <= 50; i += 1) push(frame('SPY', 495 + i / 100, 500));
    expect(asked.filter((u) => u.endsWith('/market/index-intraday'))).toHaveLength(1);
    expect(FakeSource.all).toHaveLength(1);
  });

  /* Ajay 2026-12-29: "the QQQ/SPY header panels disappeared". Spec rev 2 §6; every failure mode is in
   * HeaderIndexQuotes.panels_2026_12_29.test.tsx. */
  it.each([['answers', () => {}], ['fails', () => { fiveBody = () => null; }], ['hangs', () => { hangs = true; }]] as [string, () => void][])(
    'both panels, on load and after a reload, when the intraday route %s', async (_n, set) => {
      set();
      const seen: string[][] = [];
      for (let i = 0; i < 2; i += 1) {
        const r = await header(isPhone, '/chart-maps');
        push(frame('SPY', 499, 500));
        push(frame('QQQ', 399.5, 400));
        const rows = [...document.querySelectorAll(isPhone ? '.hix--strip .hix-row' : '.hix--bar .hix-tile')];
        expect(rows.map((e) => [e.querySelector('.hix-sym')!.textContent, e.querySelector('.hix-px')!.textContent, e.querySelectorAll('.hix-num').length, e.querySelectorAll('.hix-l3').length]))
          .toEqual([['SPY', '499.00', 3, 1], ['QQQ', '399.50', 3, 1]]);
        expect(phrases()).toEqual(['Market in correction']);
        expect(document.querySelector('[class*="iv-badge"]')).toBeNull();
        seen.push(rows.map((e) => e.outerHTML));
        r.unmount();
        vi.resetModules();
        FakeSource.all = [];
      }
      expect(seen[1]).toEqual(seen[0]);
    });

  it('NEGATIVE: without the gauge permission there are no quotes and no seed read, and the pill keeps its score', async () => {
    hasGauge = false;
    seedBody = () => { throw new Error('must not be asked'); };
    fiveBody = seedBody;
    await header(isPhone);
    expect(document.querySelector('.hix')).toBeNull();
    expect(document.querySelector('.mg-badge')).toBeNull();
    expect(asked.filter((u) => /index-(?:ema|intraday)/.test(u))).toEqual([]);
    expect(FakeSource.all).toEqual([]);                          // the store never started, so no stream was opened for it
    expect(document.querySelector('.cm-posture-pill')!.textContent).toBe('Market in correction· 43');
  });

  it('NEGATIVE: outside a correction nothing names one', async () => {
    regime = 'confirmed_uptrend';
    await header(isPhone);
    expect(phrases()).toEqual([]);
    expect(screen.queryByTestId('market-day-border')).toBeNull();
    expect(document.querySelectorAll('.hix')).toHaveLength(1);
  });
});

describe('around the header', () => {
  it('App.tsx mounts one border and one NavBar', () => {
    expect([appSrc.match(/<MarketDayBorder\b/g), appSrc.match(/<NavBar\b/g)].map((m) => m?.length)).toEqual([1, 1]);
  });

  it('IV is still on its own page', async () => {
    const { MarketGaugePage: Page } = await import('../pages/MarketGauge');
    render(<MemoryRouter initialEntries={['/market-gauge']}><Page /></MemoryRouter>);
    await flush();
    const card = screen.getByRole('region', { name: 'Implied volatility' });
    expect(card.textContent).toContain('24.5');
    expect(card.textContent).toContain('Elevated');
    expect(asked.filter((u) => u.endsWith('/market/iv'))).toHaveLength(1);
  });

  it('a tick redraws the quotes, not the NavBar', async () => {
    await header(false);
    const before = themeDraws.n;
    for (let i = 1; i <= 20; i += 1) push(frame('SPY', 495 + i / 100, 500));
    expect(screen.getByRole('link', { name: /^SPY / }).textContent).toContain('495.20');
    expect(themeDraws.n).toBe(before);
  });

  it('the phone drawer still opens, and Esc still closes it', async () => {
    await header(true);
    fireEvent.click(screen.getByRole('button', { name: 'Open menu' }));
    expect(screen.getByRole('navigation', { name: 'Primary' })).toBeTruthy();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('navigation', { name: 'Primary' })).toBeNull();
  });
});

describe('gated snapshots for the real-browser probe (scripts/header-layout-probe.mjs)', () => {
  it('writes the header in both layouts when HEADER_LAYOUT_SNAPSHOT is set: four-digit prices, longest words', async () => {
    const out = (globalThis as Any).process?.env?.HEADER_LAYOUT_SNAPSHOT;
    if (!out) return;
    const snap: Record<string, Record<string, string>> = { desktop: {}, phone: {} };
    for (const isPhone of [false, true]) {
      const put = snap[isPhone ? 'phone' : 'desktop'];
      const shot = async (name: string, drive: () => void, seed: () => unknown = () => indexSeed(6000, 5000), read5: () => unknown = () => fiveRead((px) => sym(px, { m5: five(px, DOWN) }), 6000, 5000), now = NOW) => {
        vi.resetModules();
        vi.setSystemTime(now);
        FakeSource.all = [];
        seedBody = seed;
        fiveBody = read5;
        hangs = name === 'intraday pending';
        const r = await header(isPhone);
        drive();
        const root = name === 'detail' ? document.body : r.container;
        // jsdom rewrites the pill's calc(env(…)) into one no browser reads; put the source's own value back.
        put[name] = root.innerHTML.replace(/bottom: calc\([^;]*;/, 'bottom: calc(env(safe-area-inset-bottom, 0px) + 10px);');
        cleanup();
      };
      const both = (over: Any = {}) => { push(frame('SPY', 5280, 6000, over)); push(frame('QQQ', 4400, 5000, over)); };
      await shot('today', () => { push(frame('SPY', 499, 500)); push(frame('QQQ', 399.5, 400)); }, () => indexSeed(), () => fiveRead());
      await shot('longest live', () => both());
      await shot('dated', () => both({ trade_ts: ms('2037-12-21', '15:59:00'), print: { class: 'regular', prev_close: null } }));
      await shot('two states', () => push(frame('SPY', 5280, 6000, { trade_ts: ms('2037-12-22', '09:31:00') })));
      await shot('no seed', () => {}, () => null);
      await shot('five live', () => both(), undefined, () => fiveRead((px) => sym(px), 6000, 5000));
      await shot('five unavailable', () => both(), undefined, () => fiveRead((px) => sym(px, { m5: { ...five(px, DOWN), curves: [], ema_reason: 'the session before is not on file' } }), 6000, 5000));
      await shot('five closed', () => both({ print: { class: 'extended', prev_close: 5000 } }), undefined, () => fiveRead((px) => sym(px, { m5: five(px, DOWN, '16:00:00'), vwap: vwapOf(px, { state: 'final', as_of_ms: at('15:59:59') }) }), 6000, 5000), ms('2037-12-22', '16:02:01'));
      // The intraday line in each of its states (spec rev 2 §4.2), the longest 5-minute word first.
      const gap = { state: 'approx', unconfirmed: 3, since_ms: at('13:58:00'), next_read_ms: at('14:05:30') };
      const with5 = (over: (px: number) => Any) => () => fiveRead((px) => sym(px, { m5: five(px, DOWN), ...over(px) }), 6000, 5000);
      await shot('one reclaimed', () => both(), undefined, with5((px) => ({ m1: crossOf(px, 'up') })));
      await shot('vwap held', () => both(), undefined, with5((px) => ({ vwap: vwapOf(px, { as_of_ms: at('13:58:00') }) })));
      await shot('approx', () => both(), undefined, with5((px) => ({ vwap: vwapOf(px, gap) })));
      await shot('repairing', () => both(), undefined, with5((px) => ({ vwap: vwapOf(px, gap), m5: { ...five(px, DOWN, '13:55:00'), due_ms: at('14:00:00') } })));
      // The longest lines each 5-minute word can make, among them 9:30 to 9:35:30.
      const early = ms('2037-12-22', '09:33:01');
      const noBar = { ok: false, reason: 'x', bar_ms: null, due_ms: null, vwap: null, closes: [], curves: [], bars: 0, ema_reason: null };
      const first = (v: Any, one: boolean) => with5((px) => ({ m5: noBar, vwap: vwapOf(px, { as_of_ms: at('09:33:00'), minutes: 4, ...v }), m1: one ? { ...crossOf(px, 'up', '09:32:00'), bar_ms: at('09:33:00') } : null }));
      const due = (px: number) => ({ ...five(px, DOWN, '13:55:00'), due_ms: at('14:00:00') });
      const next = { next_read_ms: at('14:05:30') };
      await shot('first bar live', () => both(), undefined, first({}, true), early);
      await shot('first bar held', () => both(), undefined, first({ as_of_ms: at('09:31:00') }, true), early);
      await shot('first bar approx', () => both(), undefined, first({ state: 'approx', unconfirmed: 1, since_ms: at('09:32:00'), next_read_ms: at('09:35:30') }, true), early);
      await shot('first bar filling', () => both(), undefined, first({ state: 'filling', value: null, next_read_ms: at('09:35:30') }, false), early);
      await shot('no averages reclaimed', () => both(), undefined, with5((px) => ({ m5: { ...five(px, DOWN), curves: [], ema_reason: 'x' }, m1: crossOf(px, 'up') })));
      await shot('stale reclaimed', () => both(), undefined, with5((px) => ({ m5: five(px, DOWN, '10:35:00'), m1: crossOf(px, 'up') })));
      await shot('repairing filling', () => both(), undefined, with5((px) => ({ m5: due(px), vwap: vwapOf(px, { state: 'filling', value: null, ...next }) })));
      await shot('due beside live', () => both(), undefined, with5((px) => ({ m5: due(px), vwap: vwapOf(px, next), m1: crossOf(px, 'up') })));
      await shot('due beside held', () => both(), undefined, with5((px) => ({ m5: due(px), vwap: vwapOf(px, { ...next, as_of_ms: at('13:58:00') }) })));
      await shot('intraday failed', () => both(), undefined, () => null);
      await shot('intraday pending', () => both());
      await shot('detail', () => { both(); fireEvent.click(screen.getByRole('button', { name: /daily EMA/ })); });
    }
    // What the probe is about to measure is what each name says.
    const l3 = (l: string, n: string) => [...new DOMParser().parseFromString(snap[l][n], 'text/html').querySelectorAll('.hix-l3')].map((e) => e.textContent);
    for (const l of ['desktop', 'phone']) {
      expect(l3(l, 'one reclaimed')).toEqual(['5m Bearish 14:00 now below VWAP 6000.00 1m ↑ 13:32', '5m Bearish 14:00 now below VWAP 5000.00 1m ↑ 13:32']);
      expect([l3(l, 'vwap held')[0], l3(l, 'approx')[0], l3(l, 'repairing')[0]]).toEqual(['5m Bearish 14:00 VWAP 6000.00 at 13:58', '5m Bearish 14:00 ≈ VWAP 6000.00', '5m Unavailable repairing ≈ VWAP 6000.00']);
      expect(['first bar live', 'first bar held', 'first bar approx', 'first bar filling', 'no averages reclaimed', 'stale reclaimed', 'repairing filling', 'due beside live', 'due beside held'].map((n) => l3(l, n)[0])).toEqual([
        '5m Unavailable now below VWAP 6000.00 1m ↑ 09:32', '5m Unavailable VWAP 6000.00 at 09:31', '5m Unavailable ≈ VWAP 6000.00', '5m Unavailable VWAP filling in',
        '5m Unavailable now below VWAP 6000.00 1m ↑ 13:32', '5m Stale 10:35 now below VWAP 6000.00 1m ↑ 13:32', '5m Unavailable repairing VWAP filling in',
        '5m Unavailable now below VWAP 6000.00 1m ↑ 13:32', '5m Unavailable VWAP 6000.00 at 13:58',
      ]);
      expect([l3(l, 'intraday failed')[0], l3(l, 'intraday pending')[0]]).toEqual(['5m Unavailable', '5m –']);
    }
    const fs: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    (fs.default || fs).writeFileSync(out, JSON.stringify(snap), 'utf8');
  }, 60_000);
});
