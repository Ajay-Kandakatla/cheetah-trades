/* SPY / QQQ in the header, drawn (2026-12-28, header spec rev 2 §3.7-3.8; the 5-minute line 2026-12-29). Rows come from the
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
const LOADING: IndexIntraday = { read: null, failed: false, offsetMs: 0 };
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

  it('NEGATIVE: while the 5-minute read loads: no verdict, no transport word, in any state or attribute', () => {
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

/* ── the 5-minute line ───────────────────────────────────────────────────────────────────────────────────────────── */
type Bars = { close: number; prev: number; vwap: number; e: [number, number, number]; before: [number, number, number] };
const BULL: Bars = { close: 505.43, prev: 505.33, vwap: 505.319216, e: [505.357497, 505.24791, 504.959868], before: [505.339372, 505.229701, 504.940679] };
const MIXED: Bars = { close: 505.15, prev: 505.05, vwap: 505.231601, e: [505.095983, 504.997201, 504.715176], before: [505.082478, 504.981921, 504.697428] };
const flip = (x: number) => Number((1000 - x).toFixed(6));
const BEAR: Bars = { close: flip(BULL.close), prev: flip(BULL.prev), vwap: flip(BULL.vwap), e: BULL.e.map(flip) as Bars['e'], before: BULL.before.map(flip) as Bars['e'] };
const barRow = (t: string, b: Bars) => ({
  ok: true, reason: null, bar_ms: at(t), vwap: b.vwap, closes: [b.prev, b.close], bars: 271, ema_reason: null,
  curves: ['ema9', 'ema21', 'ema50'].map((tone, i) => ({ tone, values: [b.before[i], b.e[i]], last: b.e[i] })),
});
const badRow = (reason: string) => ({ ok: false, reason, bar_ms: null, vwap: null, closes: [], curves: [], bars: 0, ema_reason: null });
const answer = (spyRow: unknown, over: Record<string, unknown> = {}) => parseIntraday({
  server_ms: at('14:00:31'), frame: '5m', bar_sec: 300, settle_sec: 30, stale_print_sec: 180, retry_sec: 55, reason: null, next_ms: null,
  session: { date: '2037-12-22', open_ms: at('09:30:00'), close_ms: at('16:00:00'), next_open_ms: at('09:30:00', '2037-12-23') },
  rows: { SPY: spyRow, QQQ: spyRow }, ...over,
})!;
/** The device clock at `now`, the daily row live unless told, and this 5-minute answer. */
function put5(read: ReturnType<typeof answer> | null, now: number, c: Case = { ...LIVE, now }, failed = false) {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(now);
  put(c);
  intraday = { read, failed, offsetMs: 0 };
}
const l3 = (s = 'SPY') => screen.getByTestId(`hix-5m-${s}`);
const inside = (name: string) => screen.getByTestId('hix-5m-detail-SPY').querySelector(`[data-line="${name}"]`)?.textContent ?? null;
const NOW5 = at('14:02:01');
const NO_EMAS = { ...barRow('14:00:00', BULL), curves: [], ema_reason: 'the session before is not on file' };

type Five = { read: ReturnType<typeof answer> | null; now: number; failed?: boolean; state: string; text: string; said: string; line: string | null };
const FIVES: Record<string, Five> = {
  loading: { read: null, now: NOW5, state: 'loading', text: '5m –', said: '', line: null },
  bullish: { read: answer(barRow('14:00:00', BULL)), now: NOW5, state: 'bullish', text: '5m Bullish at 14:00 above VWAP 505.32', said: '5-minute read bullish at 14:00 ET, close above VWAP 505.32.', line: '5-minute read: Bullish · bar closed 14:00 ET, 12-22' },
  bearish: { read: answer(barRow('14:00:00', BEAR)), now: NOW5, state: 'bearish', text: '5m Bearish at 14:00 below VWAP 494.68', said: '5-minute read bearish at 14:00 ET, close below VWAP 494.68.', line: '5-minute read: Bearish · bar closed 14:00 ET, 12-22' },
  mixed: { read: answer(barRow('14:00:00', MIXED)), now: NOW5, state: 'mixed', text: '5m Mixed at 14:00 below VWAP 505.23', said: '5-minute read mixed at 14:00 ET, close below VWAP 505.23.', line: '5-minute read: Mixed · bar closed 14:00 ET, 12-22' },
  'no EMAs': { read: answer(NO_EMAS), now: NOW5, state: 'unavailable', text: '5m Unavailable 14:00 above VWAP 505.32', said: '5-minute read unavailable at 14:00 ET, close above VWAP 505.32.', line: '5-minute read unavailable: the session before is not on file' },
  'no volume': { read: answer(badRow('a bar has no volume')), now: NOW5, state: 'unavailable', text: '5m Unavailable', said: '5-minute read unavailable.', line: '5-minute read unavailable: a bar has no volume' },
  'route down': { read: null, failed: true, now: NOW5, state: 'unavailable', text: '5m Unavailable', said: '5-minute read unavailable.', line: '5-minute read unavailable: the 5-minute bars could not be read' },
  stale: { read: answer(barRow('10:35:00', BULL)), now: NOW5, state: 'stale', text: '5m Stale at 10:35 above VWAP 505.32', said: '5-minute read stale at 10:35 ET, close above VWAP 505.32.', line: 'Stale: no completed 5-minute bar since 10:35 ET. Last read: Bullish' },
  'an earlier session': { read: answer(barRow('16:00:00', BULL)), now: at('10:00:00', '2037-12-23'), state: 'stale', text: '5m Stale 12-22', said: '5-minute read stale, from 12-22.', line: 'Stale: the last 5-minute read is from 12-22.' },
  closed: { read: answer(barRow('16:00:00', BULL)), now: at('17:00:01'), state: 'closed', text: '5m Closed at 16:00 above VWAP 505.32', said: '5-minute read closed at 16:00 ET, close above VWAP 505.32.', line: 'Closed. Last 5-minute read: Bullish · bar closed 16:00 ET, 12-22' },
  'before the open': { read: answer(badRow('no bars are read while the market is closed')), now: at('08:00:01'), state: 'closed', text: '5m Closed opens 9:30', said: '5-minute read closed, opens 9:30 ET.', line: 'Closed. No 5-minute read held: no bars are read while the market is closed.' },
  'first bar': { read: answer(badRow('the first 5-minute bar is not complete yet')), now: at('09:33:00'), state: 'unavailable', text: '5m Unavailable first bar 9:35', said: '5-minute read unavailable, first bar 9:35 ET.', line: '5-minute read unavailable: the first 5-minute bar is not complete yet' },
};

describe('the 5-minute line', () => {
  it.each(Object.entries(FIVES))('%s, in both layouts, the label and the ⓘ', (_n, f) => {
    put5(f.read, f.now, { ...LIVE, now: f.now }, f.failed);
    for (const v of ['bar', 'strip'] as const) {
      const r = draw(v);
      for (const s of ['SPY', 'QQQ']) {
        expect([l3(s).getAttribute('data-read'), l3(s).textContent]).toEqual([f.state, f.text]);
        expect(link(s).contains(l3(s))).toBe(true);
      }
      const label = link('SPY').getAttribute('aria-label')!;
      expect(label.endsWith(`${f.said ? ` ${f.said}` : ''} Open SPY.`)).toBe(true);
      if (!f.said) expect(label).not.toContain('5-minute');
      openInfo();
      if (f.line === null) expect(screen.queryByTestId('hix-5m-detail-SPY')).toBeNull();
      else expect(inside('five')).toBe(f.line);
      r.unmount();
    }
  });

  it('desktop: the third line of the tile; phone: under the row of cells, not among them', () => {
    put5(FIVES.bullish.read, NOW5);
    const bar = draw('bar');
    expect([...link('SPY').children].map((e) => e.className)).toEqual(['hix-l1', 'hix-l2', 'hix-l3']);
    expect(link('SPY').querySelector('.hix-tag')!.textContent).toBe('14:02');            // the quote's own time is still first
    bar.unmount();
    draw('strip');
    expect([...link('SPY').children].map((e) => e.className)).toEqual(['hix-grid', 'hix-l3']);
    expect(link('SPY').querySelector('.hix-grid')!.children).toHaveLength(8);
  });

  it('NEGATIVE: a symbol with no read at all gets no line and an unchanged label', () => {
    put5(FIVES.bullish.read, NOW5);
    store = { rows: null, failed: true };
    draw('bar');
    expect(screen.queryByTestId('hix-5m-SPY')).toBeNull();
    expect(link('SPY').getAttribute('aria-label')).toBe('SPY index read unavailable. Open SPY.');
  });

  it('the ⓘ: the reasons, the numbers, the developing line and one definition, all above or after the daily table', () => {
    put5(FIVES.mixed.read, NOW5);
    draw('bar');
    const dialog = openInfo();
    expect(inside('five-why')).toBe('Up: order 9 > 21 > 50, EMA 9, 21 and 50 rising. Down: close below VWAP.');
    expect(inside('five-num')).toBe('At 14:00: close 505.15 · VWAP 505.23 · 5-minute EMA 9 505.10, 21 505.00, 50 504.72');
    expect(inside('five-now')).toBe('Developing: the last regular trade 110.00 is below the 14:00 VWAP 505.23. Not part of the read.');
    const about = dialog.querySelectorAll('[data-line="five-about"]');
    expect(about).toHaveLength(1);
    for (const w of ['completed regular-hours bars only', 'VWAP counts from the 9:30 open', 'Updated about 30 seconds after', 'A description, not a trade call.']) expect(about[0].textContent).toContain(w);
    expect([...spy().children].map((e) => e.tagName + (e.className ? `.${e.className}` : ''))).toEqual(['H4', 'P', 'P', 'DIV.hix-5m', 'TABLE']);
    expect(cells('EMA 9')).toEqual(['99.00', '101.20']);                                  // the daily set is as it was
  });

  it('NEGATIVE (C4): 1,000 live trades on the other side of VWAP move only the developing line', () => {
    const near = row({ close: 505, prev_close: 504, closes: [500, 501, 502, 503, 504, 505] });
    const trade = (price: number): Case => ({ quotes: q(tick('14:02:00', 'regular', 505, price)), now: NOW5, seed: seed(near) });
    put5(FIVES.bullish.read, NOW5, trade(505.4));
    const r = draw('bar');
    openInfo();
    const line3 = l3().outerHTML;
    const said = () => link('SPY').getAttribute('aria-label')!.match(/5-minute read .*$/)![0];
    const [label, num, first] = [said(), inside('five-num'), inside('five-now')];
    expect(first).toBe('Developing: the last regular trade 505.40 is above the 14:00 VWAP 505.32. Not part of the read.');
    for (let i = 1; i <= 1000; i += 1) {
      put(trade(505.3 - i / 1000));
      r.rerender(<MemoryRouter initialEntries={['/morning']}><HeaderIndexQuotes variant="bar" /></MemoryRouter>);
      if (l3().outerHTML !== line3 || said() !== label) throw new Error(`trade ${i} moved the header line`);
    }
    expect(inside('five-num')).toBe(num);
    expect(inside('five-now')).toBe('Developing: the last regular trade 504.30 is below the 14:00 VWAP 505.32. Not part of the read.');
  });

  it.each([
    ['the trade is held, not now', FIVES.bullish.read, NOW5, { ...LIVE, link: 'reconnecting' }],
    ['closed', FIVES.closed.read, at('17:00:01'), CASES['after hours']],
    ['stale', FIVES.stale.read, NOW5, LIVE],
    ['pre-market', FIVES['before the open'].read, at('08:00:01'), CASES['pre-market']],
    ['no regular trade yet', FIVES.bullish.read, NOW5, CASES['no quote']],
  ] as [string, ReturnType<typeof answer> | null, number, Case][])('NEGATIVE: no developing line when %s', (_n, read, now, c) => {
    put5(read, now, c);
    draw('bar');
    openInfo();
    expect(inside('five')).not.toBeNull();
    expect(inside('five-now')).toBeNull();
    expect(document.body.textContent).not.toContain('Developing');
  });

  it('the server\'s clock decides, not this device\'s', () => {
    put5(FIVES.bullish.read, NOW5 + 2 * 3_600_000);                              // 2 h fast: on its own clock the session is over
    intraday = { ...intraday, offsetMs: -2 * 3_600_000 };
    draw('bar');
    expect(l3().textContent).toBe(FIVES.bullish.text);
  });

  it('NEGATIVE: with a read, no trade word and no transport word, in any state or attribute', () => {
    for (const f of Object.values(FIVES)) {
      for (const v of ['bar', 'strip'] as const) {
        put5(f.read, f.now, { ...LIVE, now: f.now }, f.failed);
        const r = draw(v);
        openInfo();
        expect(document.body.innerHTML).not.toMatch(/\b(buy|sell|support|resistance|signal|bounce|SSE|WebSocket|stream|NaN|undefined|null)\b/i);
        r.unmount();
      }
    }
  });
});
