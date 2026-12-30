/* Daily Gainers: the opened row, drawn with the real Watch chart and the real daily chart (2026-12-29). The payload is the
 * frozen one, on invented bars. Negative cases marked N. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fixture from '../test/fixtures/daily_gainers.json';
import { emaOverlayStore } from '../lib/emaOverlay';
import { DailyGainersChart } from './DailyGainersChart';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const chart = (edit: (r: Any) => void = () => {}): Any => { const r = JSON.parse(JSON.stringify(fixture.chart)); edit(r); return r; };
const ok = (body: unknown) => async () => ({ ok: true, json: async () => body });
let answer: () => Promise<unknown>;
let asked: { url: string; init?: RequestInit }[];
let kept: Map<string, string>;
async function flush() { await act(async () => { await new Promise((r) => { setTimeout(r, 0); }); }); }
async function open(edit?: (r: Any) => void) {
  if (edit) answer = ok(chart(edit));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><DailyGainersChart symbol="AAAA" /></MemoryRouter>);
  await flush();
  return r;
}
const id = (t: string) => screen.getByTestId(t);
const frames = () => within(screen.getByRole('group', { name: 'Chart frame' }));
const pick = (name: string) => fireEvent.click(frames().getByRole('button', { name }));
const on = () => frames().getAllByRole('button').filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.textContent);
const boxes = () => Array.from(document.querySelectorAll('.pc-ov-spans > g'));

beforeEach(() => {
  kept = new Map();
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); },
  } });
  emaOverlayStore.resetForTests();
  asked = [];
  answer = ok(chart());
  vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => { asked.push({ url: String(url).replace(/^https?:\/\/[^/]+/, ''), init }); return answer(); }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('the frames', () => {
  it('one read; 5-min first; four buttons; a switch asks for nothing', async () => {
    await open();
    expect(asked.map((a) => a.url)).toEqual(['/chart-maps/daily-gainers/chart/AAAA']);
    expect(asked[0].init?.method).toBeUndefined();
    expect(frames().getAllByRole('button').map((b) => b.textContent)).toEqual(['5-min', '1-min', '15-min', 'Daily']);
    expect(on()).toEqual(['5-min']);
    expect(id('ggw-frame-AAAA-5m')).toBeTruthy();
    for (const n of ['1-min', '15-min', 'Daily', '5-min']) { pick(n); expect(on()).toEqual([n]); }
    expect(asked).toHaveLength(1);
  });
  it('says it is stored, not live, and where the bars came from', async () => {
    await open();
    expect(id('dg-panel-AAAA').textContent).toContain('Stored bars for 12-29. Not live.');
    expect(id('dg-panel-AAAA').textContent).toContain('Stored 5-minute bars');
    pick('Daily');
    expect(id('dg-panel-AAAA').textContent).toContain('Daily bars stored with this list, 12-29 is the last');
  });
  it('VWAP is drawn and named under the minute frames only; EMA 9, 21 and 50 have their chips everywhere', async () => {
    await open();
    expect(document.querySelector('.pc-vwap')).toBeTruthy();
    expect(screen.getByText('VWAP (from 04:00 ET), built from 5-minute bars')).toBeTruthy();
    const chips = () => within(id('ema-legend-AAAA')).getAllByRole('button').map((b) => b.textContent);
    expect(chips()).toEqual(['5-min EMA 9 4.35', '5-min EMA 21 4.16', '5-min EMA 50 4.04']);
    pick('Daily');
    expect(chips()[0]).toBe('Daily EMA 9 4.29');
    expect(screen.queryByText(/VWAP \(from/)).toBeNull();
    expect(document.querySelector('.pc-vwap')).toBeNull();
  });
  it('N: no bars and unreadable bars print their own different words, and draw nothing', async () => {
    await open((r) => { Object.assign(r.frames[2], { state: 'unreadable', empty_text: 'The 15-minute bars for AAAA could not be read.' }); r.frames[2].tile.bars = []; });
    pick('1-min');
    expect(id('dg-no-bars').textContent).toBe('No stored 1-minute bars for AAAA on 12-29.');
    expect(id('dg-no-bars').className).toBe('cw-muted');
    expect(document.querySelector('svg')).toBeNull();
    pick('15-min');
    expect(id('dg-no-bars').textContent).toBe('The 15-minute bars for AAAA could not be read.');
    expect(id('dg-no-bars').className).toBe('cw-warn');
    expect(screen.queryByText(/VWAP/)).toBeNull();
  });
  it('N: no minute bars at all: Daily is on first, and the session profile says why it is missing', async () => {
    await open((r) => { for (const i of [0, 2]) r.frames[i].tile.bars = []; r.profiles.session = null; r.profiles.session_text = 'No stored intraday bars for 12-29.'; });
    expect(on()).toEqual(['Daily']);
    pick('5-min');
    expect(id('dg-profile').textContent).toBe('No stored intraday bars for 12-29.');
  });
});

describe('the volume profile', () => {
  it.each([
    ['5-min', 'POC 4.29 · VAL 4.01 · VAH 4.78 · Buy 720K · Sell 260K (estimated)', '5-minute bars, 12-29 09:30 to 09:45 ET', 'Estimated from 5-minute bars'],
    ['Daily', 'POC 4.42 · VAL 3.48 · VAH 4.71 · Buy 6.2M · Sell 8.1M (estimated)', 'daily bars, 25 sessions to 12-29', 'Estimated from daily bars'],
  ])('%s: drawn, with its numbers, its bars and its method', async (name, nums, label, method) => {
    await open();
    pick(name);
    expect(document.querySelector('[class*="vprofile"], [data-testid*="vprofile"], [class*="ggw-vp"]')).toBeTruthy();
    const p = id('dg-profile');
    expect(p.querySelector('p')!.textContent).toBe(nums);
    expect([p.querySelector('.dg-up')!.textContent!.slice(0, 3), p.querySelector('.dg-down')!.textContent!.slice(0, 4)]).toEqual(['Buy', 'Sell']);
    expect(p.textContent).toContain(label);
    expect(p.textContent).not.toContain(method);                 // one tap away
    fireEvent.click(within(id('dg-method')).getByRole('button'));
    expect(p.textContent).toContain(method);
    expect(p.textContent).toContain('Not actual buys and sells.');
  });
});

describe('the order blocks', () => {
  it('numbers, formed day, age, dated status with its mark, and the price that breaks it', async () => {
    await open();
    expect(id('dg-blocks').textContent).toContain('Order blocks: price ranges from past daily bars, read at the 12-29 close');
    const t = screen.getByRole('table');
    expect(within(t).getAllByRole('columnheader').map((c) => c.textContent)).toEqual(['Range', 'Formed', 'Age at 12-29', 'Status', 'Broken below']);
    const cells = within(t).getAllByRole('cell');
    expect(cells.map((c) => c.textContent)).toEqual(['3.30–3.60', '12-17', '7 sessions', '✓ intact at the 12-29 close', '3.30']);
    expect([cells[3].dataset.status, cells[3].title]).toEqual(['intact', 'intact at the 12-29 close']);
  });
  it('a broken one is only in the closed "Broken (1)" fold, whose name is not a trade word', async () => {
    await open();
    expect(id('dg-blocks').textContent).not.toContain('4.10–4.35');
    const b = within(id('dg-broken')).getByRole('button');
    expect(b.textContent).toBe('▸ Broken (1)');
    fireEvent.click(b);
    expect(id('dg-broken').textContent).toContain('4.10–4.35');
    expect(id('dg-broken').textContent).toContain('✕ broken 12-11, read at the 12-29 close');
  });
  it('drawn on Daily only: each box starts on its own bar; the broken one ends where it broke', async () => {
    await open();
    expect(boxes()).toHaveLength(0);
    pick('Daily');
    expect(boxes().map((g) => g.querySelector('title')!.textContent)).toEqual(['intact at the 12-29 close', 'broken 12-11, read at the 12-29 close']);
    const [a, b] = boxes().map((g) => g.querySelector('rect')!).map((r) => [Number(r.getAttribute('x')), Number(r.getAttribute('x')) + Number(r.getAttribute('width'))]);
    const slot = (a[1] - a[0]) / 8;                              // 12-17 to 12-29 = 8 bars
    expect(b[0]).toBeCloseTo(a[0] - 7 * slot, 1);                // 12-08 is 7 bars before 12-17
    expect((b[1] - b[0]) / slot).toBeCloseTo(4, 1);              // 12-08 to 12-11
    expect(b[0]).toBeGreaterThan(slot);                          // never from the chart's left edge
  });
  it('N: a block older than the chart has no box and is still in the table', async () => {
    await open((r) => { r.blocks.items[0].formed = '2026-10-01'; });
    pick('Daily');
    expect(boxes()).toHaveLength(1);
    expect(screen.getByRole('table').textContent).toContain('3.30–3.60');
  });
  it.each(['Order blocks not computed: price scale jump on 12-01', 'Too few daily bars to look for an order block: 6 to 12-29'])('N: no block: the served reason in words, never a bare date: %s', async (note) => {
    await open((r) => { Object.assign(r.blocks, { state: 'none', items: [], found: 0, note }); });
    expect(id('dg-blocks').textContent).toBe(note);
    expect(screen.queryByRole('table')).toBeNull();
  });
  it('N: no block: no heading, no table', async () => {
    await open((r) => { Object.assign(r.blocks, { state: 'none', items: [], found: 0 }); });
    expect(screen.queryByRole('table')).toBeNull();
    expect(id('dg-blocks').textContent).toBe('');
  });
});

describe('when it cannot be shown', () => {
  it('the server\'s own reason is printed as served, with nothing to retry', async () => {
    answer = ok({ state: 'not_listed', symbol: 'AAAA', text: 'AAAA is not on the 12-29 list.' });
    await open();
    expect(id('dg-panel-AAAA').textContent).toBe('AAAA is not on the 12-29 list.');
  });
  it.each<[string, () => Promise<unknown>]>([
    ['HTTP 500', async () => ({ ok: false, status: 500 })], ['another name', ok(chart((r) => { r.symbol = 'BBBB'; }))],
    ['a bad shape', ok({ state: 'ok', symbol: 'AAAA' })], ['no network', async () => { throw new TypeError('down'); }],
  ])('N: %s: one line, and Try again reads it', async (_n, a) => {
    answer = a;
    await open();
    expect(screen.getByRole('alert').textContent).toBe('Could not load this chart. Try again');
    answer = ok(chart());
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    await flush();
    expect(on()).toEqual(['5-min']);
  });
  it('N: a drawing fault stays in the row', async () => {
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    await open((r) => { r.frames[0].tile.curves = [{ tone: 'vwap', label: 'VWAP', values: 5 }]; });
    expect(screen.getByRole('alert').textContent).toBe('Could not load this chart.');
    quiet.mockRestore();
  });
  it('leaving drops the request in flight', async () => {
    answer = () => new Promise(() => {});
    const r = await open();
    expect(screen.getByRole('status').textContent).toBe('Loading…');
    r.unmount();
    expect(asked[0].init!.signal!.aborted).toBe(true);
  });
});

it('N: every fold open, every frame: no trade, list or alert control, no claim, no hole', async () => {
  const { container } = await open();
  fireEvent.click(within(id('dg-broken')).getByRole('button'));
  for (const n of ['5-min', '1-min', '15-min', 'Daily']) {
    pick(n);
    fireEvent.click(within(id('dg-method')).getByRole('button'));
    for (const b of Array.from(container.querySelectorAll('button'))) expect(b.textContent).not.toMatch(/➕|✕|⬆|★|☆|buy|sell|order|alert/i);
    expect(container.textContent).not.toMatch(/bounc|resting|institution|x ATR|NaN|undefined|null|@/i);
  }
  expect(container.querySelector('form, input, a')).toBeNull();
});
