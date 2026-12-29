/* Regression (Ajay 2026-12-29, relayed by Dot): "the QQQ/SPY header panels disappeared ... restoration of BOTH panels ... desktop/
 * mobile, refresh/load, correct source/as-of, one correction badge". Spec rev 2 §6, R1-R7.
 *
 * The real border, NavBar, stores, bus and libraries run; only the network and the browser APIs jsdom lacks are stand-ins.
 * Whatever happens to the intraday read, lines 1 and 2 of BOTH symbols must be byte for byte what they are when it is good.
 * Every price, average and date is invented: SPY near 500, QQQ near 400, in a December 2037. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const ms = (d: string, t: string) => Date.parse(`${d}T${t}-05:00`);
const at = (t: string) => ms('2037-12-22', t);
const NOW = at('14:02:01');
const SYMBOLS = ['SPY', 'QQQ'] as const;
const PX = { SPY: 500, QQQ: 400 };
const session = (date: string, prev: string, eve: string) => ({
  date, prev, overnight_open_ms: ms(eve, '20:00:00'), overnight_close_ms: ms(date, '04:00:00'),
  open_ms: ms(date, '09:30:00'), close_ms: ms(date, '16:00:00'), ext_close_ms: ms(date, '20:00:00'),
});
const daily = (c: number) => ({
  ok: true, reason: null, as_of: '2037-12-21', close: c, prev_as_of: '2037-12-18', prev_close: c, bars: 120, dates: ['2037-12-18', '2037-12-21'], closes: [c, c],
  curves: [['ema9', 0.99], ['ema21', 0.98], ['ema50', 0.97]].map(([tone, k]) => ({ tone, values: [c * (k as number), c * (k as number)], last: c * (k as number) })),
});
const SEED = () => ({
  server_ms: Date.now(), stale_print_sec: 180, prev_close_tol_pct: 1, calendar_reason: null, rows: { SPY: daily(500), QQQ: daily(400) },
  sessions: [session('2037-12-21', '2037-12-18', '2037-12-20'), session('2037-12-22', '2037-12-21', '2037-12-21'), session('2037-12-23', '2037-12-22', '2037-12-22')],
});
const row = (px: number, seq: number) => ({
  seq, check: { minutes: 0, max_vwap_diff: null, lost: 0 },
  vwap: { state: 'live', value: px * 0.99, as_of_ms: at('14:02:00'), minutes: 273, unconfirmed: 0, since_ms: null, next_read_ms: null, read_failed: false, silent_since_ms: null },
  m1: { bar_ms: at('14:02:00'), close: px, vwap: px * 0.99, cross: { dir: 'up', bar_ms: at('13:32:00'), close: px, vwap: px * 0.99 } },
  m5: {
    ok: true, reason: null, bar_ms: at('14:00:00'), due_ms: null, vwap: px * 0.99, closes: [px, px], bars: 300, ema_reason: null,
    curves: [['ema9', 0.999], ['ema21', 0.998], ['ema50', 0.997]].map(([tone, k]) => ({ tone, values: [px * (k as number) - 1, px * (k as number)], last: px * (k as number) })),
  },
});
const read = (seq = 1, over: Any = {}) => ({
  server_ms: Date.now(), boot: 1, frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, reason: null,
  session: { date: '2037-12-22', open_ms: at('09:30:00'), close_ms: at('16:00:00'), next_open_ms: ms('2037-12-23', '09:30:00') },
  rows: { SPY: row(500, seq), QQQ: row(400, seq) }, ...over,
});
const MENU = {
  primary: [{ to: '/chart-maps', label: 'Chart Maps', feature: 'chart-maps' }], scanners: [], misc: [{ to: '/market-gauge', label: 'Market Gauge', feature: 'market-gauge' }],
  profile: [], admin: [], is_owner: false, is_admin: false,
};
const GAUGE = { score: 43, state: 'caution', state_label: 'Caution', as_of_label: 'live 14:02 ET', drivers: [], components: [], exposure_band: { low: 0, high: 25, note: '' }, weekly: { score: 43, state: 'caution', state_label: 'Caution' } };

class FakeSource {
  static all: FakeSource[] = [];
  readyState = 1;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  on = new Map<string, ((e: Any) => void)[]>();
  constructor() { FakeSource.all.push(this); }
  addEventListener(t: string, fn: (e: Any) => void) { this.on.set(t, [...(this.on.get(t) ?? []), fn]); }
  close() {}
}
const send = (type: string, data: string) => act(() => { for (const s of FakeSource.all) for (const fn of s.on.get(type) ?? []) fn({ data }); });
const event = (payload: unknown) => send('index.intraday', JSON.stringify({ type: 'index.intraday', ts: 1, payload }));
const quote = (symbol: string, price: number, prev: number) => send('quote.update', JSON.stringify({
  type: 'quote.update', ts: 1, payload: { symbol, price, source: 'massive_ws', trade_ts: NOW - 500, print: { class: 'regular', prev_close: prev } },
}));

type Reply = { status?: number; body?: unknown; junk?: boolean } | 'hangs' | 'refused';
let phone = false;
let reply: () => Reply;
let asked: string[];
const json = (body: unknown, status = 200) => ({ ok: status < 300, status, json: async () => body, text: async () => '' });
async function net(u: string) {
  asked.push(u);
  if (u.endsWith('/market/index-intraday')) {
    const r = reply();
    if (r === 'hangs') return new Promise(() => {});
    if (r === 'refused') throw new TypeError('Failed to fetch');
    if (r.junk) return { ok: true, status: 200, json: async () => { throw new SyntaxError('Unexpected token <'); } };
    return json(r.body, r.status);
  }
  if (u.endsWith('/market/index-ema')) return json(SEED());
  if (u.endsWith('/me/menu')) return json(MENU);
  if (u.endsWith('/market/gauge')) return json(GAUGE);
  if (u.endsWith('/market/regime')) return json({ label: 'market_in_correction', tagline: '', score: 40, as_of: '2037-12-21' });
  return json(null, 404);
}
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(NOW);
  reply = () => ({ body: read() });
  vi.stubGlobal('EventSource', FakeSource);
  vi.stubGlobal('matchMedia', (m: string) => ({ matches: /max-width/.test(m) && phone, media: m, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
  const mem = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => { mem.set(k, v); }, removeItem: (k: string) => { mem.delete(k); }, clear: () => mem.clear() });
  vi.stubGlobal('fetch', vi.fn((u: RequestInfo | URL) => net(String(u))));
  vi.spyOn(console, 'debug').mockImplementation(() => {});
  vi.spyOn(console, 'error').mockImplementation(() => {});
});
afterEach(() => { cleanup(); vi.doUnmock('../lib/indexIntraday'); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const flush = async (n = 6) => { for (let i = 0; i < n; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };
/** A page load: new modules, a new stream, the border and the header as App.tsx mounts them, then one trade in each symbol. */
async function load(variant: 'bar' | 'strip') {
  cleanup();
  vi.resetModules();
  FakeSource.all = [];
  asked = [];
  phone = variant === 'strip';
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: phone ? 375 : 1280 });
  const { NavBar } = await import('./NavBar');
  const { MarketDayBorder } = await import('./MarketDayBorder');
  render(<MemoryRouter initialEntries={['/chart-maps']}><div className="app"><MarketDayBorder /><NavBar /></div></MemoryRouter>);
  await flush();
  quote('SPY', 499, 500);
  quote('QQQ', 399.5, 400);
}
const link = (s: string) => screen.getByRole('link', { name: new RegExp(`^${s} `) });
/** Lines 1 and 2 of one symbol, byte for byte. */
const panel = (variant: 'bar' | 'strip', s: string) => (variant === 'bar' ? ['.hix-l1', '.hix-l2'] : ['.hix-grid']).map((c) => link(s).querySelector(c)!.outerHTML);
const both = (variant: 'bar' | 'strip') => Object.fromEntries(SYMBOLS.map((s) => [s, panel(variant, s)]));
const line3 = (s: string) => screen.getByTestId(`hix-5m-${s}`).textContent;
const GOOD = '5m Bullish 14:00 now above VWAP';
/** "Market in correction" in every text node and attribute. */
const phrases = () => [...document.querySelectorAll('*')].filter((e) => !/^(SCRIPT|STYLE)$/.test(e.tagName)).flatMap((e) => [
  ...[...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.nodeValue ?? ''), ...[...e.attributes].map((a) => a.value),
]).flatMap((x) => x.match(/market in correction/gi) ?? []);

/** R1, R6 and R7, whatever the intraday read does. */
function stands(variant: 'bar' | 'strip') {
  expect(document.querySelectorAll('.hix')).toHaveLength(1);
  expect(document.querySelector('.hix')!.className).toBe(`hix hix--${variant}`);
  expect([...document.querySelectorAll('.hix-tile, .hix-row')].map((e) => e.querySelector('.hix-sym')!.textContent)).toEqual(['SPY', 'QQQ']);
  for (const [s, px, chg] of [['SPY', '499.00', '−0.20%'], ['QQQ', '399.50', '−0.13%']]) {
    const a = link(s);
    const base = PX[s as 'SPY'];
    const want = [[9, 0.99], [21, 0.98], [50, 0.97]].map(([n, k]) => (base * k + (2 / (n + 1)) * (Number(px) - base * k)).toFixed(2));
    expect([a.querySelector('.hix-px')!.textContent, a.querySelector('.hix-chg')!.textContent, a.querySelector('.hix-tag')!.textContent], s).toEqual([px, chg, '14:02']);
    expect(a.querySelector('.hix-basis')!.textContent!.trim()).toBe('now');
    expect([...a.querySelectorAll('.hix-num')].map((e) => e.textContent)).toEqual(want);
    expect(a.getAttribute('aria-label')).toMatch(new RegExp(`^${s} live quote ${px} at 14:02 ET\\. EMA 9 ${want[0]}, EMA 21 ${want[1]}, EMA 50 ${want[2]}, today so far\\.`));
  }
  if (variant === 'strip') {
    expect(document.querySelector('.hix-state')!.textContent).toBe('Live quote');
    expect([...document.querySelectorAll('.hix-h')].map((e) => e.textContent)).toEqual(['9', '21', '50']);
  }
  expect(phrases()).toEqual(['Market in correction']);
  expect(document.querySelector('[class*="iv-badge"]')).toBeNull();
  expect(document.body.innerHTML).not.toMatch(/\bIV\b|\bVIX\b|implied vol/i);
  expect(asked.filter((u) => /\/market\/iv/.test(u))).toEqual([]);
  expect(FakeSource.all).toHaveLength(1);
}
const JUNK: unknown[] = [null, 'x', [], {}, { ...read(9), boot: null }, read(9, { rows: null }), read(9, { rows: { SPY: 5, QQQ: { seq: 9 } } }), read(9, { session: 'x' })];

/* R4: what the route can do. R5: what the events can do. `line` = line 3 of both symbols. */
const FAILURES: [string, { reply?: () => Reply; before?: () => void; after?: () => void; line: string }][] = [
  ['the route answers 500', { reply: () => ({ status: 500, body: { detail: 'x' } }), line: '5m Unavailable' }],
  ['the route answers 404', { reply: () => ({ status: 404, body: { detail: 'Not Found' } }), line: '5m Unavailable' }],
  ['the route answers a page that is not JSON', { reply: () => ({ junk: true }), line: '5m Unavailable' }],
  ['the route answers another payload', { reply: () => ({ body: { ok: true, rows: [] } }), line: '5m Unavailable' }],
  ['the network refuses', { reply: () => 'refused', line: '5m Unavailable' }],
  ['the route never answers', { reply: () => 'hangs', line: '5m –' }],
  ['the builder throws', {
    before: () => vi.doMock('../lib/indexIntraday', async (orig) => ({ ...(await orig() as object), buildReads: () => { throw new Error('x'); } })), line: '5m Unavailable',
  }],
  ['the payload passes the parser and breaks the builder: a time no clock can print', { reply: () => { const r = read(); r.rows.SPY.m5.bar_ms = 1e300; return { body: r }; }, line: '5m Unavailable' }],
  ['no event ever comes, and the route fails', { reply: () => ({ status: 503, body: null }), line: '5m Unavailable' }],
  ['the events are malformed, and the route fails', {
    reply: () => ({ status: 503, body: null }), after: () => { for (const x of JUNK) event(x); send('index.intraday', 'not json'); send('index.intraday', '{}'); }, line: '5m Unavailable',
  }],
];

describe.each(['bar', 'strip'] as const)('both panels, %s', { timeout: 30_000 }, (variant) => {
  it('R1, R6, R7: SPY and QQQ each with price, change, time, daily EMA 9 / 21 / 50 and the intraday line; one correction phrase; no IV', async () => {
    await load(variant);
    stands(variant);
    expect(SYMBOLS.map(line3)).toEqual([`${GOOD} 495.00 1m ↑ 13:32`, `${GOOD} 396.00 1m ↑ 13:32`]);
  });

  it.each(SYMBOLS)('R2: the ⓘ of %s names the quote\'s source and time and the date of the completed averages', async (s) => {
    await load(variant);
    fireEvent.click(screen.getByRole('button', { name: /SPY · QQQ daily EMA/ }));
    const detail = within(screen.getByRole('dialog')).getByRole('region', { name: `${s} detail` });
    expect(detail.querySelector('[data-line="quote"]')!.textContent).toBe(`Live quote ${s === 'SPY' ? '499.00' : '399.50'} · 12-22 14:02 ET · Massive`);
    expect(within(detail).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Completed 12-21', 'Today so far']);
    expect(within(detail).getByRole('rowheader', { name: 'EMA 9' }).parentElement!.querySelector('td')!.textContent).toBe((PX[s] * 0.99).toFixed(2));
  });

  it('R3: the same after a reload, whether the read was good or failed, before and after', async () => {
    await load(variant);
    const first = both(variant);
    for (const r of [() => ({ status: 500 }), () => ({ body: read() }), () => 'hangs'] as (() => Reply)[]) {
      reply = r;
      await load(variant);
      stands(variant);
      expect(both(variant)).toEqual(first);
    }
  });

  it.each(FAILURES)('R4, R5: %s: lines 1 and 2 of BOTH are what they are when it is good', async (_n, f) => {
    await load(variant);
    const good = both(variant);
    expect(line3('QQQ')).toContain(GOOD);
    f.before?.();
    if (f.reply) reply = f.reply;
    await load(variant);
    f.after?.();
    await flush();
    stands(variant);
    for (const s of SYMBOLS) {
      expect(panel(variant, s), s).toEqual(good[s]);
      expect(line3(s)).toBe(f.line);
    }
    // And a live trade still moves them.
    quote('SPY', 498, 500);
    expect(link('SPY').querySelector('.hix-px')!.textContent).toBe('498.00');
  });

  it('R4: a slow answer: both panels stand from the start, and only line 3 changes when it comes', async () => {
    let give: (v: unknown) => void = () => {};
    vi.stubGlobal('fetch', vi.fn((u: RequestInfo | URL) => (String(u).endsWith('/market/index-intraday') ? new Promise((ok) => { give = ok; }) : net(String(u)))));
    await load(variant);
    stands(variant);
    const before = both(variant);
    expect(SYMBOLS.map(line3)).toEqual(['5m –', '5m –']);
    give(json(read()));
    await flush();
    stands(variant);
    expect(both(variant)).toEqual(before);
    expect(line3('QQQ')).toContain(GOOD);
  });

  it('R5: malformed events after a good read change nothing at all', async () => {
    await load(variant);
    const page = document.body.innerHTML;
    for (const x of JUNK) event(x);
    send('index.intraday', 'not json');
    expect(document.body.innerHTML).toBe(page);
  });

  it('R5: with no route at all, one good event is enough for its own symbol', async () => {
    reply = () => ({ status: 500 });
    await load(variant);
    const before = both(variant);
    const r = read(3);
    event({ ...r, rows: { QQQ: r.rows.QQQ } });
    expect([line3('SPY'), line3('QQQ')]).toEqual(['5m Unavailable', `${GOOD} 396.00 1m ↑ 13:32`]);
    expect(both(variant)).toEqual(before);
  });

  it('the page stream is closed: both panels keep their numbers and say so, the same with and without the intraday read', async () => {
    const closed = async (r: () => Reply) => {
      reply = r;
      await load(variant);
      FakeSource.all[0].readyState = 2;
      quote('SPY', 498, 500);                                    // the last frames before the page notices
      quote('QQQ', 398, 400);
      expect([...document.querySelectorAll('.hix-px')].map((e) => e.textContent)).toEqual(['498.00', '398.00']);
      expect(document.querySelectorAll('.hix-num')).toHaveLength(6);
      expect(document.querySelector('.hix')!.textContent).toMatch(/offline/i);
      expect(document.querySelector('.hix')!.textContent).not.toContain('now');
      expect(phrases()).toEqual(['Market in correction']);
      return both(variant);
    };
    const good = await closed(() => ({ body: read() }));
    expect(line3('SPY')).toBe('5m Bullish 14:00 VWAP 495.00 at 14:02');
    expect(await closed(() => ({ status: 500 }))).toEqual(good);
  });
});
