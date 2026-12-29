/* SPY / QQQ in the header, drawn (2026-12-28, header spec rev 2 §3.7-3.8; the intraday line 2026-12-29). Rows come from the
 * real lib/indexHeader and lib/indexIntraday; every price here is synthetic. */
import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { EMA_TRIO } from '../lib/emaTrio';
import { buildRow, parseSeed, type LinkState, type PrintClass, type Quotes, type Tick } from '../lib/indexHeader';
import { parseIntraday } from '../lib/indexIntraday';
import type { IndexHeader } from '../hooks/useIndexHeader';
import type { IndexIntraday } from '../hooks/useIndexIntraday';
import src from './HeaderIndexQuotes.tsx?raw';

let store: IndexHeader = { rows: null, failed: false };
vi.mock('../hooks/useIndexHeader', () => ({ useIndexHeader: () => store }));
const LOADING: IndexIntraday = { read: null, failed: false, offsetMs: 0, checking: true };
let intraday: IndexIntraday = LOADING;
vi.mock('../hooks/useIndexIntraday', () => ({ useIndexIntraday: () => intraday }));
import { HeaderIndexQuotes } from './HeaderIndexQuotes';

const ms = (d: string, t: string) => Date.parse(`${d}T${t}-05:00`);
const session = (date: string, prev: string, eve: string) => ({
  date, prev, overnight_open_ms: ms(eve, '20:00:00'), overnight_close_ms: ms(date, '04:00:00'),
  open_ms: ms(date, '09:30:00'), close_ms: ms(date, '16:00:00'), ext_close_ms: ms(date, '20:00:00'),
});
const row = (over: Record<string, unknown> = {}) => ({
  ok: true, reason: null, as_of: '2037-12-21', close: 100, prev_as_of: '2037-12-18', prev_close: 99, bars: 120,
  dates: ['2037-12-14', '2037-12-15', '2037-12-16', '2037-12-17', '2037-12-18', '2037-12-21'], closes: [95, 96, 97, 98, 99, 100],
  curves: [
    { tone: 'ema9', values: [94, 95, 96, 97, 98, 99], last: 99 },
    { tone: 'ema21', values: [91, 92, 93, 94, 95, 96], last: 96 },
    { tone: 'ema50', values: [90, 90, 90, 90, 90, 90], last: 90 },
  ], ...over,
});
const NO_CURVES = { bars: 31, curves: row().curves.map((c) => (c.tone === 'ema50' ? { ...c, values: c.values.map(() => null), last: null } : c)) };
const seed = (spy: unknown = row(), over: Record<string, unknown> = {}) => parseSeed({
  server_ms: 0, stale_print_sec: 180, prev_close_tol_pct: 1, calendar_reason: null, rows: { SPY: spy, QQQ: row() },
  sessions: [session('2037-12-21', '2037-12-18', '2037-12-20'), session('2037-12-22', '2037-12-21', '2037-12-21'), session('2037-12-23', '2037-12-22', '2037-12-22')],
  ...over,
})!;
const tick = (t: string, cls: PrintClass = 'regular', prevClose: number | null = 100, price = 110, d = '2037-12-22'): Tick => ({
  symbol: 'SPY', price, source: 'massive_ws', tradeTs: ms(d, t), cls, prevClose,
});
const q = (last: Tick | null, reg: Tick | null = last): Quotes => ({ last, reg });

type Case = { quotes: Quotes; now: number; link?: LinkState; seed?: ReturnType<typeof seed> };
const at = (t: string, d = '2037-12-22') => ms(d, t);
const LIVE: Case = { quotes: q(tick('14:02:00')), now: at('14:02:01') };
const CASES: Record<string, Case & { tag: string; strip: string; quote: string | RegExp; note?: string }> = {
  live: { ...LIVE, tag: '14:02', strip: 'Live quote', quote: 'Live quote 110.00 · 12-22 14:02 ET · Massive' },
  'pre-market': { quotes: q(tick('08:00:00', 'extended'), null), now: at('08:00:01'), tag: 'pre 08:00', strip: 'Pre-market', quote: "Pre-market quote 110.00 · 12-22 08:00 ET · Massive · not in today's EMAs", note: "Today's EMAs start at the 9:30 ET open" },
  'after hours': { quotes: q(tick('17:00:00', 'extended'), tick('15:59:00')), now: at('17:00:01'), tag: 'AH 17:00', strip: 'After hours', quote: "After-hours quote 110.00 · 12-22 17:00 ET · Massive · not in today's EMAs", note: 'Waiting for the stored 12-22 close' },
  overnight: { quotes: q(tick('02:00:00', 'extended'), null), now: at('02:00:01'), tag: '🌙 02:00', strip: 'Overnight', quote: /^Overnight quote 110\.00/ },
  stale: { quotes: q(tick('14:02:00')), now: at('14:05:01'), tag: 'stale 14:02', strip: 'Stale', quote: 'No new trade for over 3 min. Last quote 110.00 · 12-22 14:02 ET · Massive' },
  offline: { ...LIVE, link: 'offline', tag: 'offline 14:02', strip: 'Offline, reload', quote: 'Disconnected. Reload the page. Last quote 110.00 · 12-22 14:02 ET · Massive' },
  reconnecting: { ...LIVE, link: 'reconnecting', tag: 'reconnecting 14:02', strip: 'Reconnecting', quote: 'Reconnecting. Last quote 110.00 · 12-22 14:02 ET · Massive' },
  closed: { quotes: q(tick('19:59:00', 'extended', 100, 110, '2037-12-23'), null), now: at('12:00:00', '2037-12-26'), tag: 'closed 12-23', strip: 'Closed', quote: 'Market closed. Last quote 110.00 · 12-23 19:59 ET · Massive', note: 'Waiting for the stored 12-23 close' },
  'no quote': { quotes: q(null), now: at('14:02:00'), tag: 'close 12-21', strip: 'No live quote yet', quote: 'No live quote yet', note: "Today's EMAs wait for the first regular trade" },
};
function put(c: Case, both = true) {
  const s = c.seed ?? seed();
  store = { rows: ['SPY', 'QQQ'].map((sym) => buildRow(sym, s, both || sym === 'SPY' ? c.quotes : q(null), c.link ?? 'open', c.now)), failed: false };
}
const draw = (variant: 'bar' | 'strip') => render(<MemoryRouter initialEntries={['/morning']}><HeaderIndexQuotes variant={variant} /></MemoryRouter>);
const link = (s: string) => screen.getByRole('link', { name: new RegExp(`^${s} `) });
const openInfo = () => { fireEvent.click(screen.getByRole('button', { name: /SPY · QQQ daily EMA and 5-minute read/ })); return screen.getByRole('dialog'); };
const spy = () => within(screen.getByRole('dialog')).getByRole('region', { name: 'SPY detail' });
const line = (name: string) => spy().querySelector(`[data-line="${name}"]`)?.textContent ?? null;
const cells = (name: string) => [...within(spy()).getByRole('rowheader', { name }).parentElement!.querySelectorAll('td')].map((t) => t.textContent);

beforeEach(() => { store = { rows: null, failed: false }; intraday = LOADING; });
afterEach(() => { vi.useRealTimers(); });

describe('each state, both layouts', () => {
  it.each(Object.entries(CASES))('%s', (_n, c) => {
    put(c);
    const bar = draw('bar');
    expect(link('SPY').querySelector('.hix-tag')!.textContent).toBe(c.tag);
    expect(link('SPY').querySelectorAll('.hix-dot')).toHaveLength(c.strip === 'Live quote' ? 1 : 0);
    openInfo();
    if (typeof c.quote === 'string') expect(line('quote')).toBe(c.quote); else expect(line('quote')).toMatch(c.quote);
    if (c.note) expect(line('note')).toBe(c.note);
    bar.unmount();
    draw('strip');
    expect(document.querySelector('.hix-state')!.textContent).toBe(c.strip);
    expect(link('SPY').querySelector('.hix-tag')!.textContent).toBe(c.tag.split(' ').pop());
  });

  it('two different states are each named on the phone line', () => {
    put(LIVE, false);
    draw('strip');
    expect(document.querySelector('.hix-state')!.textContent).toBe('SPY live · QQQ no quote yet');
  });

  it('nothing before the first seed; a failed first seed says so and shows no number', () => {
    const none = draw('bar');
    expect(none.container).toBeEmptyDOMElement();
    none.unmount();
    store = { rows: null, failed: true };
    const bar = draw('bar');
    expect(link('SPY').textContent!.trim()).toBe('SPY –');
    expect(link('SPY').getAttribute('aria-label')).toBe('SPY index read unavailable. Open SPY.');
    openInfo();
    expect(line('quote')).toBe('Index read unavailable');
    expect(within(spy()).queryByRole('table')).toBeNull();
    bar.unmount();
    draw('strip');
    expect(document.querySelector('.hix-state')!.textContent).toBe('Unavailable');
    for (const s of ['SPY', 'QQQ']) expect(link(s).textContent).toBe(`${s}––––`);
  });
});

describe('the numbers', () => {
  it('today so far: each EMA one step from the stored one, in the trio\'s own colours', () => {
    put(LIVE);
    for (const v of ['bar', 'strip'] as const) {
      const r = draw(v);
      const nums = [...link('SPY').querySelectorAll('.hix-num')] as HTMLElement[];
      expect(nums.map((n) => n.textContent)).toEqual(['101.20', '97.27', '90.78']);      // 99 + .2·11, 96 + 14/11, 90 + 20·2/51
      expect(nums.map((n) => n.style.borderBottomColor.replace(/\s/g, ''))).toEqual(EMA_TRIO.map(({ color }) => `rgb(${[1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)).join(',')})`));
      expect(link('SPY').querySelector('.hix-basis')!.textContent!.trim()).toBe('now');
      expect(link('SPY').querySelector('.hix-chg')).toHaveAttribute('data-dir', 'up');
      expect(link('SPY').querySelector('.hix-chg')!.textContent).toBe('+10.00%');
      r.unmount();
    }
  });

  it('a held value says its time: "at 14:02" on desktop, "14:02" in the phone column', () => {
    put(CASES.stale);
    const bar = draw('bar');
    expect(link('SPY').querySelector('.hix-basis')!.textContent!.trim()).toBe('at 14:02');
    bar.unmount();
    draw('strip');
    expect(link('SPY').querySelector('.hix-basis')!.textContent).toBe('14:02');
  });

  it('NEGATIVE: too few bars gives a dash and the reason, never 0 or NaN', () => {
    put({ ...LIVE, seed: seed(row(NO_CURVES)) });
    draw('bar');
    expect([...link('SPY').querySelectorAll('.hix-num')].map((n) => n.textContent)).toEqual(['101.20', '97.27', '–']);
    openInfo();
    expect(cells('EMA 50')).toEqual(['–', '–']);
    expect([cells('Order'), cells('Compression')]).toEqual([['–', '–'], ['–', '–']]);
    expect(line('note')).toBe('EMA 50 needs 50 daily bars (31 here)');
    expect(document.body.textContent).not.toMatch(/NaN|undefined|null|\b0\.00\b/);
  });

  it.each([
    ['unknown conditions', { quotes: q(tick('14:02:00', 'unknown'), null), now: at('14:02:01') }, "Today's EMAs unavailable: trade conditions unknown"],
    ['no prior close yet', { quotes: q(tick('14:02:00', 'regular', null)), now: at('14:02:01') }, "Today's EMAs wait for the prior-close check"],
    ['another prior close', { quotes: q(tick('14:02:00', 'regular', 103)), now: at('14:02:01') }, "Today's EMAs unavailable: the quote's prior close 103.00 does not match the stored 12-21 close 100.00"],
    ['no calendar', { ...LIVE, seed: seed(row(), { sessions: [], calendar_reason: 'calendar_unknown' }) }, "Today's EMAs unavailable: no session calendar for this date"],
    ['a store one session behind', { quotes: q(tick('14:02:00', 'regular', 100, 110, '2037-12-23')), now: at('14:02:01', '2037-12-23') }, "Today's EMAs unavailable: stored history stops at 12-21"],
  ] as [string, Case, string][])('NEGATIVE: %s: the stored averages with their date, and why', (_n, c, note) => {
    put(c);
    draw('bar');
    expect(link('SPY').querySelector('.hix-basis')!.textContent!.trim()).toBe('12-21');
    expect([...link('SPY').querySelectorAll('.hix-num')].map((n) => n.textContent)).toEqual(['99.00', '96.00', '90.00']);
    openInfo();
    expect(line('note')).toBe(note);
    expect(within(spy()).queryByRole('columnheader', { name: 'Today so far' })).toBeNull();
  });
});

describe('the ⓘ detail', () => {
  it('both sets with their dates, and the four reads for each', () => {
    put(LIVE);
    draw('bar');
    openInfo();
    expect(within(spy()).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Completed 12-21', 'Today so far']);
    expect(within(spy()).getAllByRole('rowheader').map((h) => h.textContent)).toEqual(['EMA 9', 'EMA 21', 'EMA 50', 'Location', 'Slope', 'Order', 'Compression']);
    expect(cells('EMA 9')).toEqual(['99.00', '101.20']);
    expect(cells('Location')).toEqual(['Above EMA 9, 21 and 50', 'Above EMA 9, 21 and 50']);
    expect(cells('Slope')[0]).toBe('9 up, 21 up, 50 flat from 1 session ago9 up, 21 up, 50 flat from 5 sessions ago');
    expect(cells('Order')).toEqual(['9 > 21 > 50', '9 > 21 > 50']);
    expect(cells('Compression')).toEqual([
      '9.00% of the close · wider than 1 session ago (8.08%) · wider than 5 sessions ago (4.21%)',
      '9.47% of the price · wider than 1 session ago (9.00%) · wider than 5 sessions ago (5.21%)',
    ]);
    expect(line('change')).toBe('+10.00% from the 12-21 close');
  });

  it('opens from the keyboard; Esc closes it and gives focus back', () => {
    put(LIVE);
    draw('strip');
    const b = screen.getByRole('button');
    expect([b.tagName, b.tabIndex]).toEqual(['BUTTON', 0]);
    b.focus();
    const dialog = openInfo();
    expect(dialog.contains(document.activeElement)).toBe(true);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(document.activeElement).toBe(b);
  });
});

describe('links and words', () => {
  it.each(['bar', 'strip'] as const)('%s: one link per symbol to its SEPA page, one ⓘ beside them, nothing inside another', (v) => {
    put(LIVE);
    const { container } = draw(v);
    expect(screen.getAllByRole('link').map((a) => a.getAttribute('href')!.split('?')[0])).toEqual(['/sepa/SPY', '/sepa/QQQ']);
    expect(screen.getAllByRole('button')).toHaveLength(1);
    openInfo();
    const inter = 'a, button, input, select, [role="button"], [role="link"], [tabindex]';
    for (const el of document.body.querySelectorAll(inter)) expect(el.querySelector(inter), el.outerHTML.slice(0, 80)).toBeNull();
    expect(container.querySelectorAll('.wl-btn')).toHaveLength(0);
    expect(link('SPY').getAttribute('aria-label')).toBe('SPY live quote 110.00 at 14:02 ET. EMA 9 101.20, EMA 21 97.27, EMA 50 90.78, today so far. Open SPY.');
  });

  it('NEGATIVE: while the intraday reads load: no verdict, no transport word, in any state or attribute', () => {
    for (const c of Object.values(CASES)) {
      for (const v of ['bar', 'strip'] as const) {
        put(c);
        const r = draw(v);
        openInfo();
        expect(document.body.innerHTML).not.toMatch(/\b(buy|sell|bullish|bearish|support|resistance|signal|bounce|SSE|WebSocket|stream|NaN|undefined)\b/i);
        r.unmount();
      }
    }
  });

  it('NEGATIVE: the component fetches nothing, subscribes to nothing and types no EMA colour', () => {
    const code = src.replace(/\/\*[\s\S]*?\*\//g, ' ');
    expect(code).not.toMatch(/\bfetch\(|setTimeout|setInterval|quote\.update|registerSymbolInterest|useLiveQuote|EventSource|emaStep|#[0-9A-F]{6}/i);
  });
});

/* ── the intraday line ───────────────────────────────────────────────────────────────────────────────────────────── */
type Bars = { close: number; prev: number; vwap: number; e: [number, number, number]; before: [number, number, number] };
const BULL: Bars = { close: 505.43, prev: 505.33, vwap: 505.326065, e: [505.357497, 505.24791, 504.959868], before: [505.339372, 505.229701, 504.940679] };
const MIXED: Bars = { close: 505.15, prev: 505.05, vwap: 505.242354, e: [505.095983, 504.997201, 504.715176], before: [505.082478, 504.981921, 504.697428] };
const flip = (x: number) => Number((1000 - x).toFixed(6));
const BEAR: Bars = { close: flip(BULL.close), prev: flip(BULL.prev), vwap: flip(BULL.vwap), e: BULL.e.map(flip) as Bars['e'], before: BULL.before.map(flip) as Bars['e'] };
const bar = (t: string, b: Bars, over: Record<string, unknown> = {}) => ({
  ok: true, reason: null, bar_ms: at(t), due_ms: null, vwap: b.vwap, closes: [b.prev, b.close], bars: 271, ema_reason: null,
  curves: ['ema9', 'ema21', 'ema50'].map((tone, i) => ({ tone, values: [b.before[i], b.e[i]], last: b.e[i] })), ...over,
});
const noBar = (reason: string) => ({ ok: false, reason, bar_ms: null, due_ms: null, vwap: null, closes: [], curves: [], bars: 0, ema_reason: null });
const vw = (over: Record<string, unknown> = {}) => ({
  state: 'live', value: 505.406065, as_of_ms: at('14:02:00'), minutes: 273, unconfirmed: 0, since_ms: null, next_read_ms: null, read_failed: false, silent_since_ms: null, ...over,
});
const UP = { dir: 'up', bar_ms: at('13:32:00'), close: 505.44, vwap: 505.401234 };
const DOWN = { dir: 'down', bar_ms: at('13:40:00'), close: 505.38, vwap: 505.401234 };
const m1 = (cross: unknown, t = '14:02:00') => ({ bar_ms: at(t), close: 505.43, vwap: 505.406065, cross });
const APPROX = vw({ state: 'approx', unconfirmed: 3, since_ms: at('13:58:00'), next_read_ms: at('14:05:30') });
const WAITING = vw({ state: 'waiting', value: null, as_of_ms: null, minutes: 0 });
const sym = (over: Record<string, unknown> = {}) => ({ seq: 1, vwap: vw(), m1: m1(UP), m5: bar('14:00:00', BULL), check: { minutes: 273, max_vwap_diff: 0.001, lost: 0 }, ...over });
const answer = (row5: unknown, now: number, over: Record<string, unknown> = {}) => parseIntraday({
  server_ms: now, boot: 1, frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, reason: null,
  session: { date: '2037-12-22', open_ms: at('09:30:00'), close_ms: at('16:00:00'), next_open_ms: at('09:30:00', '2037-12-23') },
  rows: { SPY: row5, QQQ: row5 }, ...over,
})!;
const NOW5 = at('14:02:01');
const near = row({ close: 505, prev_close: 504, closes: [500, 501, 502, 503, 504, 505] });
const trade = (price: number, now = NOW5, c: Partial<Case> = {}): Case => ({ quotes: q({ ...tick('14:02:00', 'regular', 505, price), tradeTs: now - 1000 }), now, seed: seed(near), ...c });
/** The device clock at `now`, a live 505.60 on the daily row unless told, and this answer. */
function put5(read: ReturnType<typeof answer> | null, now: number, c: Case = trade(505.6, now), over: Partial<IndexIntraday> = {}) {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(now);
  put(c);
  intraday = { read, failed: false, offsetMs: 0, checking: false, ...over };
}
const l3 = (s = 'SPY') => screen.getByTestId(`hix-5m-${s}`);
const inside = (name: string) => screen.getByTestId('hix-5m-detail-SPY').querySelector(`[data-line="${name}"]`)?.textContent ?? null;

type State = { row?: Record<string, unknown>; now?: number; over?: Partial<IndexIntraday>; none?: boolean; state: string; vwap: string | null; cross: string | null; text: string; said: string; lines: (string | null)[] };
const AFTER = at('16:01:00');
const STATES: Record<string, State> = {
  loading: { none: true, over: { checking: true }, state: 'loading', vwap: null, cross: null, text: '5m –', said: '', lines: [] },
  'route down': { none: true, over: { failed: true }, state: 'unavailable', vwap: null, cross: null, text: '5m Unavailable', said: '5-minute read unavailable.', lines: ['5-minute read unavailable: the 5-minute bars could not be read', null, null, null] },
  'bullish, reclaimed': {
    row: {}, state: 'bullish', vwap: 'live', cross: 'up', text: '5m Bullish 14:00 now above VWAP 505.41 1m ↑ 13:32',
    said: '5-minute read bullish at 14:00 ET. Price now above VWAP 505.41. 1-minute close reclaimed VWAP at 13:32 ET.',
    lines: ['5-minute read: Bullish · bar closed 14:00 ET, 12-22', 'VWAP now 505.41 at 14:02 ET, still developing. The price 505.60 is above it.',
      '1-minute ↑: reclaimed VWAP, the 13:32 ET close 505.44 is back above 505.40. One completed minute, not part of the 5-minute read.',
      "Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00."],
  },
  'bearish, lost': {
    row: { m5: bar('14:00:00', BEAR), m1: m1(DOWN) }, state: 'bearish', vwap: 'live', cross: 'down', text: '5m Bearish 14:00 now above VWAP 505.41 1m ↓ 13:40',
    said: '5-minute read bearish at 14:00 ET. Price now above VWAP 505.41. 1-minute close lost VWAP at 13:40 ET.',
    lines: ['5-minute read: Bearish · bar closed 14:00 ET, 12-22', 'VWAP now 505.41 at 14:02 ET, still developing. The price 505.60 is above it.',
      '1-minute ↓: lost VWAP, the 13:40 ET close 505.38 is below 505.40. One completed minute, not part of the 5-minute read.',
      "Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00."],
  },
  'mixed, no cross': {
    row: { m5: bar('14:00:00', MIXED), m1: m1(null), check: { minutes: 0, max_vwap_diff: null } }, state: 'mixed', vwap: 'live', cross: null, text: '5m Mixed 14:00 now above VWAP 505.41',
    said: '5-minute read mixed at 14:00 ET. Price now above VWAP 505.41.',
    lines: ['5-minute read: Mixed · bar closed 14:00 ET, 12-22', 'VWAP now 505.41 at 14:02 ET, still developing. The price 505.60 is above it.', '1-minute: no close across VWAP yet today.', "Not yet checked against the provider's minute bars."],
  },
  held: {
    row: {}, now: at('14:04:30'), state: 'bullish', vwap: 'held', cross: null, text: '5m Bullish 14:00 VWAP 505.41 at 14:02', said: '5-minute read bullish at 14:00 ET. VWAP 505.41 at 14:02 ET.',
    lines: ['5-minute read: Bullish · bar closed 14:00 ET, 12-22', 'VWAP 505.41 at 14:02 ET. No newer trade.',
      '1-minute ↑: reclaimed VWAP, the 13:32 ET close 505.44 is back above 505.40. One completed minute, not part of the 5-minute read. Confirmed through 14:02 ET only.',
      "Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00."],
  },
  approx: {
    row: { vwap: APPROX, m1: m1(UP, '13:58:00') }, state: 'bullish', vwap: 'approx', cross: null, text: '5m Bullish 14:00 ≈ VWAP 505.41', said: '5-minute read bullish at 14:00 ET. VWAP about 505.41, 3 minutes unconfirmed.',
    lines: ['5-minute read: Bullish · bar closed 14:00 ET, 12-22', '≈ VWAP 505.41, with trades to 14:02 ET. 3 of 273 minutes unconfirmed since 13:58: the trade stream was interrupted. Next read 14:05 ET.',
      '1-minute ↑: reclaimed VWAP, the 13:32 ET close 505.44 is back above 505.40. One completed minute, not part of the 5-minute read. Confirmed through 13:58 ET only.',
      "Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00."],
  },
  repairing: {
    row: { vwap: APPROX, m1: m1(null, '13:58:00'), m5: bar('13:55:00', BULL, { due_ms: at('14:00:00') }) }, state: 'unavailable', vwap: 'approx', cross: null, text: '5m Unavailable repairing ≈ VWAP 505.41',
    said: '5-minute read unavailable, being repaired. VWAP about 505.41, 3 minutes unconfirmed.',
    lines: ['5-minute read unavailable: bars being repaired. The 14:00 bar is not confirmed. Next read 14:05 ET. Last confirmed: Bullish at 13:55 ET.',
      '≈ VWAP 505.41, with trades to 14:02 ET. 3 of 273 minutes unconfirmed since 13:58: the trade stream was interrupted. Next read 14:05 ET.',
      '1-minute: no close across VWAP yet today. Confirmed through 13:58 ET only.', "Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00."],
  },
  filling: {
    row: { vwap: vw({ state: 'filling', value: null, next_read_ms: at('14:05:30') }), m1: null, m5: noBar('the session before is not on file') }, state: 'unavailable', vwap: 'filling', cross: null, text: '5m Unavailable VWAP filling in',
    said: '5-minute read unavailable. VWAP filling in.',
    lines: ['5-minute read unavailable: the session before is not on file', 'VWAP is not shown: the earlier minutes of this session are still being read.', null, null],
  },
  stale: { row: { m5: bar('10:35:00', BULL), m1: null }, state: 'stale', vwap: 'live', cross: null, text: '5m Stale 10:35 now above VWAP 505.41', said: '5-minute read stale at 10:35 ET. Price now above VWAP 505.41.', lines: ['Stale: no completed 5-minute bar since 10:35 ET. Last read: Bullish', 'VWAP now 505.41 at 14:02 ET, still developing. The price 505.60 is above it.', null, "Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00."] },
  closed: {
    row: { m5: bar('16:00:00', BULL), m1: m1(DOWN, '16:00:00'), vwap: vw({ state: 'final', as_of_ms: at('15:59:59') }) }, now: AFTER, state: 'closed', vwap: 'final', cross: null, text: '5m Closed 16:00 above VWAP 505.33',
    said: '5-minute read closed at 16:00 ET. Close above VWAP 505.33.',
    lines: ['Closed. Last 5-minute read: Bullish · bar closed 16:00 ET, 12-22', null, '1-minute ↓: lost VWAP, the 13:40 ET close 505.38 is below 505.40. One completed minute, not part of the 5-minute read.', "Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00."],
  },
  'an earlier session': { row: { m5: bar('16:00:00', BULL), vwap: vw({ state: 'final' }) }, now: at('10:00:00', '2037-12-23'), state: 'stale', vwap: null, cross: null, text: '5m Stale 12-22', said: '5-minute read stale, from 12-22.', lines: ['Stale: the last 5-minute read is from 12-22.', null, null, null] },
  'before the open': { row: { m5: noBar('closed'), m1: null, vwap: WAITING }, now: at('08:00:01'), state: 'closed', vwap: null, cross: null, text: '5m Closed opens 9:30', said: '5-minute read closed, opens 9:30 ET.', lines: ['Closed. No 5-minute read held: no bars are read while the market is closed.', 'VWAP starts at the 9:30 ET open.', null, null] },
  'first bar': { row: { m5: noBar('x'), m1: null, vwap: vw({ as_of_ms: at('09:33:00') }) }, now: at('09:33:01'), state: 'unavailable', vwap: 'live', cross: null, text: '5m Unavailable now above VWAP 505.41', said: '5-minute read unavailable, first bar 9:35 ET. Price now above VWAP 505.41.', lines: ['5-minute read unavailable: the first 5-minute bar is not complete yet (first bar 9:35 ET)', 'VWAP now 505.41 at 09:33 ET, still developing. The price 505.60 is above it.', null, "Checked against the provider's minute bars: 273 minutes, largest VWAP gap 0.00."] },
};
/** The 5-minute word with every VWAP part it can stand beside: what the probe measures, pinned here as text. */
const LINES: [string, Record<string, unknown>, number, string][] = (() => {
  const early = at('09:33:01');
  const v = (over: Record<string, unknown> = {}) => vw({ as_of_ms: at('09:33:00'), minutes: 4, ...over });
  const cross = m1({ ...UP, bar_ms: at('09:32:00') }, '09:33:00');
  const first = noBar('x');
  const due = bar('13:55:00', BULL, { due_ms: at('14:00:00') });
  return [
    ['first bar, live, reclaimed', { m5: first, vwap: v(), m1: cross }, early, '5m Unavailable now above VWAP 505.41 1m ↑ 09:32'],
    ['first bar, held', { m5: first, vwap: v({ as_of_ms: at('09:31:00') }), m1: cross }, early, '5m Unavailable VWAP 505.41 at 09:31'],
    ['first bar, approx', { m5: first, vwap: v({ state: 'approx', unconfirmed: 1, since_ms: at('09:32:00'), next_read_ms: at('09:35:30') }), m1: cross }, early, '5m Unavailable ≈ VWAP 505.41'],
    ['first bar, filling', { m5: first, vwap: v({ state: 'filling', value: null, next_read_ms: at('09:35:30') }), m1: null }, early, '5m Unavailable VWAP filling in'],
    ['no averages, live, reclaimed', { m5: bar('14:00:00', BULL, { curves: [], ema_reason: 'x' }) }, NOW5, '5m Unavailable now above VWAP 505.41 1m ↑ 13:32'],
    ['stale, live, reclaimed', { m5: bar('10:35:00', BULL) }, NOW5, '5m Stale 10:35 now above VWAP 505.41 1m ↑ 13:32'],
    ['repairing, filling', { m5: due, vwap: vw({ state: 'filling', value: null, next_read_ms: at('14:05:30') }), m1: null }, NOW5, '5m Unavailable repairing VWAP filling in'],
    ['a due bar beside a live VWAP', { m5: due, vwap: vw({ next_read_ms: at('14:05:30') }) }, NOW5, '5m Unavailable now above VWAP 505.41 1m ↑ 13:32'],
    ['a due bar beside a held VWAP', { m5: due, vwap: vw({ next_read_ms: at('14:05:30'), as_of_ms: at('13:58:00') }) }, NOW5, '5m Unavailable VWAP 505.41 at 13:58'],
  ];
})();
function putState(f: State) {
  const now = f.now ?? NOW5;
  put5(f.none ? null : answer(sym(f.row), now), now, undefined, f.over);
}

describe('the intraday line', () => {
  it.each(Object.entries(STATES))('%s, in both layouts, the label and the ⓘ', (_n, f) => {
    putState(f);
    for (const v of ['bar', 'strip'] as const) {
      const r = draw(v);
      for (const s of ['SPY', 'QQQ']) {
        expect([l3(s).getAttribute('data-read'), l3(s).textContent]).toEqual([f.state, f.text]);
        expect(link(s).contains(l3(s))).toBe(true);
        expect(screen.queryByTestId(`hix-vwap-${s}`)?.getAttribute('data-vwap') ?? null).toBe(f.vwap);
        expect(screen.queryByTestId(`hix-1m-${s}`)?.getAttribute('data-cross') ?? null).toBe(f.cross);
      }
      const label = link('SPY').getAttribute('aria-label')!;
      expect(label.endsWith(`${f.said ? ` ${f.said}` : ''} Open SPY.`), label).toBe(true);
      if (!f.said) expect(label).not.toContain('5-minute');
      openInfo();
      if (!f.lines.length) expect(screen.queryByTestId('hix-5m-detail-SPY')).toBeNull();
      else expect(['five', 'vwap', 'one', 'check'].map(inside)).toEqual(f.lines);
      r.unmount();
    }
  });

  it.each(LINES)('the line of %s, in both layouts; what is not on it is in the label and the ⓘ', (name, over, now, said) => {
    put5(answer(sym(over), now), now);
    for (const v of ['bar', 'strip'] as const) {
      const r = draw(v);
      expect([l3('SPY').textContent, l3('QQQ').textContent]).toEqual([said, said]);
      openInfo();
      if (name.startsWith('first bar')) {
        expect(link('SPY').getAttribute('aria-label')).toContain('5-minute read unavailable, first bar 9:35 ET.');
        expect(inside('five')).toBe('5-minute read unavailable: the first 5-minute bar is not complete yet (first bar 9:35 ET)');
      }
      if (/due bar|repairing/.test(name)) {
        expect(link('SPY').getAttribute('aria-label')).toContain('5-minute read unavailable, being repaired.');
        expect(inside('five')).toContain('bars being repaired. The 14:00 bar is not confirmed.');
      }
      r.unmount();
    }
  });

  it('three separate parts on one line; "now" is its own piece, so the phone can drop it', () => {
    putState(STATES['bullish, reclaimed']);
    const bar1 = draw('bar');
    expect([...link('SPY').children].map((e) => e.className)).toEqual(['hix-l1', 'hix-l2', 'hix-l3']);
    expect([...l3().children].map((e) => [e.className, e.textContent])).toEqual([['hix-n', '5m'], ['hix-five', 'Bullish'], ['hix-tag', '14:00'], ['hix-vwap', 'now above VWAP 505.41'], ['hix-1m', '1m ↑ 13:32']]);
    expect(l3().querySelector('.hix-vwap > .hix-now')!.textContent).toBe('now ');
    expect(link('SPY').querySelector('.hix-tag')!.textContent).toBe('14:02');            // the quote's own time is still first
    bar1.unmount();
    draw('strip');
    expect([...link('SPY').children].map((e) => e.className)).toEqual(['hix-grid', 'hix-l3']);
    expect(link('SPY').querySelector('.hix-grid')!.children).toHaveLength(8);
  });

  it('NEGATIVE: a symbol with no read at all gets no line and an unchanged label', () => {
    putState(STATES['bullish, reclaimed']);
    store = { rows: null, failed: true };
    draw('bar');
    expect(screen.queryByTestId('hix-5m-SPY')).toBeNull();
    expect(link('SPY').getAttribute('aria-label')).toBe('SPY index read unavailable. Open SPY.');
  });

  it('the ⓘ: the reasons, the numbers and one definition, before the daily table, which is as it was', () => {
    put5(answer(sym({ m5: bar('14:00:00', MIXED) }), NOW5), NOW5, LIVE);
    draw('bar');
    const dialog = openInfo();
    expect(inside('five-why')).toBe('Up: order 9 > 21 > 50, EMA 9, 21 and 50 rising. Down: close below VWAP.');
    expect(inside('five-num')).toBe('At 14:00: close 505.15 · VWAP 505.24 · 5-minute EMA 9 505.10, 21 505.00, 50 504.72');
    const about = dialog.querySelectorAll('[data-line="five-about"]');
    expect(about).toHaveLength(1);
    for (const w of ['completed regular-hours bars only', 'since the 9:30 open', 'Negotiated blocks count', 'The charts and the Watch use', 'A description, not a trade call.']) expect(about[0].textContent).toContain(w);
    expect([...spy().children].map((e) => e.tagName + (e.className ? `.${e.className}` : ''))).toEqual(['H4', 'P', 'P', 'DIV.hix-5m', 'TABLE']);
    expect(cells('EMA 9')).toEqual(['99.00', '101.20']);
  });

  it('NEGATIVE (C4): 1,000 live trades across VWAP move the VWAP part and never the 5-minute or the 1-minute one', () => {
    put5(answer(sym(), NOW5), NOW5);
    const r = draw('bar');
    openInfo();
    const fixed = () => [l3().querySelector('.hix-five')!.outerHTML, l3().querySelector('.hix-tag')!.outerHTML, screen.getByTestId('hix-1m-SPY').outerHTML, inside('five'), inside('five-why'), inside('five-num'), inside('one')].join('|');
    const before = fixed();
    const sides = new Set<string>();
    for (let i = 1; i <= 1000; i += 1) {
      put(trade(505.9 - i / 1000));
      r.rerender(<MemoryRouter initialEntries={['/morning']}><HeaderIndexQuotes variant="bar" /></MemoryRouter>);
      if (fixed() !== before) throw new Error(`trade ${i} moved a completed read`);
      sides.add(screen.getByTestId('hix-vwap-SPY').textContent!);
    }
    expect([...sides]).toEqual(['now above VWAP 505.41', 'now at VWAP 505.41', 'now below VWAP 505.41']);
  }, 30_000);

  it.each([
    ['reconnecting', trade(505.6, NOW5, { link: 'reconnecting' })], ['offline', trade(505.6, NOW5, { link: 'offline' })], ['no quote yet', { ...trade(505.6), quotes: q(null) }],
  ] as [string, Case][])('NEGATIVE: line 1 is %s: no "now", no side, no 1-minute part', (_n, c) => {
    put5(answer(sym(), NOW5), NOW5, c);
    draw('bar');
    expect(l3().textContent).toBe('5m Bullish 14:00 VWAP 505.41 at 14:02');
  });

  it('the server\'s clock decides, not this device\'s', () => {
    put5(answer(sym(), NOW5), NOW5);
    vi.setSystemTime(NOW5 + 2 * 3_600_000);                                              // 2 h fast: on its own clock the session is over
    intraday = { ...intraday, offsetMs: -2 * 3_600_000 };
    draw('bar');
    expect(l3().textContent).toBe(STATES['bullish, reclaimed'].text);
  });

  it('NEGATIVE: no trade word, in any state or attribute', () => {
    for (const f of Object.values(STATES)) {
      for (const v of ['bar', 'strip'] as const) {
        putState(f);
        const r = draw(v);
        openInfo();
        expect(document.body.innerHTML).not.toMatch(/\b(buy|sell|entry|support|resistance|signal|bounce|SSE|WebSocket|NaN|undefined|null)\b/i);
        r.unmount();
      }
    }
  });
});
