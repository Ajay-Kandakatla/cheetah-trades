/* SPY / QQQ in the header, drawn (2026-12-28, header spec rev 2 §3.7-3.8). Rows come from the real lib/indexHeader; every
 * price here is synthetic. */
import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EMA_TRIO } from '../lib/emaTrio';
import { buildRow, parseSeed, type LinkState, type PrintClass, type Quotes, type Tick } from '../lib/indexHeader';
import type { IndexHeader } from '../hooks/useIndexHeader';
import src from './HeaderIndexQuotes.tsx?raw';

let store: IndexHeader = { rows: null, failed: false };
vi.mock('../hooks/useIndexHeader', () => ({ useIndexHeader: () => store }));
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
const openInfo = () => { fireEvent.click(screen.getByRole('button', { name: /SPY · QQQ daily EMA/ })); return screen.getByRole('dialog'); };
const spy = () => within(screen.getByRole('dialog')).getByRole('region', { name: 'SPY detail' });
const line = (name: string) => spy().querySelector(`[data-line="${name}"]`)?.textContent ?? null;
const cells = (name: string) => [...within(spy()).getByRole('rowheader', { name }).parentElement!.querySelectorAll('td')].map((t) => t.textContent);

beforeEach(() => { store = { rows: null, failed: false }; });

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

  it('NEGATIVE: no verdict, no transport word, in any state or attribute', () => {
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
    expect(code).not.toMatch(/\bfetch\(|quote\.update|registerSymbolInterest|useLiveQuote|EventSource|emaStep|#[0-9A-F]{6}/i);
  });
});
