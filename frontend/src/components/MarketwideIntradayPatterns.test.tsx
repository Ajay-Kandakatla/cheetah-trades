/* Intraday Patterns on the 👀 Watch's cards (2026-12-31). Synthetic fixtures only. NEGATIVES: nothing but the scan's own
 * stored reads is asked for, no scan starts by itself, and no missing number reads as 0. */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fx from './__fixtures__/intraday_patterns_2026_12_31.json';
import type { CurrentUser } from '../hooks/useUser';
import { publishCachedUser } from '../hooks/userCache';
import { closeExpandView } from '../lib/expandView';
import { tvcCleanChart } from '../lib/tvcStore';
import { MarketwideIntradayPatterns } from './MarketwideIntradayPatterns';

type RunKey = keyof typeof fx.runs;
type Call = { method: string; url: string; signal?: AbortSignal | null };
const NOW = Date.parse('2026-12-31T20:34:00Z');
const manyRows = (n: number, from = 0) => Array.from({ length: n }, (_, i) => ({ ...fx.rows[0], symbol: `T${String.fromCharCode(65 + from + i)}T` }));
const RUN_B = 'b'.repeat(32);
const answer = (k: RunKey, rows: unknown[] = [], over: object = {}) => ({ matched: rows.length, results: rows, ...fx.runs[k], ...over });

let calls: Call[];
let store: Map<string, string>;
let results: (url: string) => unknown;
let chart: (url: string) => unknown;

const resultCalls = () => calls.filter((c) => c.url.includes('/results'));
const chartCalls = () => calls.filter((c) => c.url.includes('/chart/'));
const board = () => render(<MemoryRouter initialEntries={['/day-trading?view=intraday-patterns']}><MarketwideIntradayPatterns /></MemoryRouter>);
const stateOf = (s: string) => waitFor(() => {
  const el = document.querySelector(`[data-state="${s}"].ip-state`);
  if (!el) throw new Error(`no ${s} block`);
  return el as HTMLElement;
});
const chartSyms = () => chartCalls().map((c) => /chart\/(\w+)/.exec(c.url)![1]);
const button = (name: string | RegExp) => screen.getByRole('button', { name }) as HTMLButtonElement;
const refresh = () => fireEvent.click(button('Refresh'));
/** Every timer on the fake clock; `tick(0)` lets the pending answers land. */
const allFake = () => { vi.useRealTimers(); vi.useFakeTimers({ now: NOW }); };
const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const pageAt = () => screen.queryByTestId('ip-pager-at')?.textContent ?? null;
const drawn = (sym: string) => !!screen.getByTestId(`ip-card-${sym}`).querySelector('.ggw-frame svg');
const text = (id: string) => screen.getByTestId(id).textContent;

beforeEach(() => {
  vi.useFakeTimers({ now: NOW, toFake: ['Date'] });
  calls = [];
  store = new Map();
  results = () => answer('complete', fx.rows);
  chart = () => fx.charts;
  vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => { store.set(k, v); } });
  vi.stubGlobal('fetch', vi.fn(async (u: string, o?: RequestInit) => {
    calls.push({ method: String(o?.method || 'GET'), url: String(u), signal: o?.signal });
    const body = await (u.includes('/chart/') ? chart(u) : u.includes('/scan') ? {} : results(u));
    return { ok: true, json: async () => body };
  }));
});
afterEach(() => {
  act(() => { closeExpandView(); publishCachedUser(null); });
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('the screener asks only for its own stored results', () => {
  it('shows three scans, coverage and a card per hit; no scan on open; the tab and the button do what they say', async () => {
    results = () => answer('partial', fx.rows);
    board();
    await screen.findByTestId('ip-card-AAAT');
    expect(screen.getByText('400 / 400 attempted')).toBeTruthy();
    for (const w of ['Failed: 5', 'Read: 300', 'No bars: 94', 'No prior history: 1', 'Snapshots of closed bars, not live quotes']) expect(screen.getByText(w)).toBeTruthy();
    expect(text('ip-run-word')).toBe('Partial');
    expect(screen.getByText(/12\/31\/2026, 2:31:00 PM CT/)).toBeTruthy();
    expect(calls.every((c) => c.method === 'GET')).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: /Reversal Squeeze/ }));
    await waitFor(() => expect(calls.some((c) => c.url.includes('setup=reversal_squeeze'))).toBe(true));
    fireEvent.click(screen.getByRole('button', { name: 'Scan all stocks' }));
    await waitFor(() => expect(calls.filter((c) => c.method === 'POST')).toHaveLength(1));
    expect(calls.find((c) => c.method === 'POST')!.url).toMatch(/\/patterns\/intraday\/scan$/);
  });

  it('NEGATIVE: cards, charts, ⤢ and its frames never leave /patterns/intraday/, even though the remembered chart pick is TV', async () => {
    expect(tvcCleanChart(undefined)).toBe('tv');
    act(() => publishCachedUser({ is_primary_admin: true, is_admin: true } as unknown as CurrentUser));
    board();
    fireEvent.click(await screen.findByTestId('ggw-stretch-btn-AAAT'));
    for (const t of ['1m', '15m', '5m']) fireEvent.click(await screen.findByTestId(`ip-tf-${t}`));
    fireEvent.click(screen.getByTestId('ggw-stretch-next'));
    await waitFor(() => expect(chartCalls()).toHaveLength(6));
    expect(document.querySelector('.tvc-host, .tvc-wrap')).toBeNull();
    for (const c of calls) {
      expect(c.method).toBe('GET');
      expect(new URL(c.url, 'http://x').pathname).toMatch(/^\/patterns\/intraday\/(results|chart\/[A-Z]+)$/);
    }
  });
});

describe('every scan state says its own thing', () => {
  it('no scan yet: dashes, no coverage, not zero matches', async () => {
    results = () => answer('not_run');
    board();
    expect((await stateOf('not_run')).textContent).toMatch(/No scan yet/);
    expect(screen.getByRole('button', { name: 'Horizontal Fade (—)' })).toBeTruthy();
    expect(screen.queryByTestId('ip-coverage')).toBeNull();
    expect(screen.queryByText(/patterns in/)).toBeNull();
  });
  it('loading', async () => {
    results = () => new Promise(() => {});
    board();
    expect((await stateOf('loading')).textContent).toMatch(/Loading/);
  });
  it('running with no rows: still scanning, a part-filled bar, the button off', async () => {
    results = () => answer('running');
    board();
    expect((await stateOf('running')).textContent).toBe('Still scanning. No Horizontal Fade rows yet.');
    const bar = screen.getByRole('progressbar');
    expect([bar.getAttribute('aria-valuenow'), bar.getAttribute('aria-valuemax')]).toEqual(['120', '400']);
    expect((bar.firstChild as HTMLElement).style.width).toBe('30%');
    expect((screen.getByRole('button', { name: 'Scanning all stocks…' }) as HTMLButtonElement).disabled).toBe(true);
  });
  it('zero hits: clean only when the run is complete', async () => {
    results = () => answer('complete', [], { counts: {} });
    const { unmount } = board();
    expect((await stateOf('zero')).textContent).toBe('No Horizontal Fade patterns in 310 names read.');
    expect(screen.getByRole('button', { name: 'Horizontal Fade (0)' })).toBeTruthy();
    unmount();
    const said = new Set<string>();
    for (const k of ['partial', 'interrupted', 'failed'] as const) {
      results = () => answer(k, [], { counts: {} });
      const v = board();
      const t = (await stateOf(`zero_${k}`)).textContent!;
      expect(t).toMatch(/not a clean zero/);
      said.add(t);
      if (k === 'failed') expect((await stateOf('run_error')).textContent).toBe('Scan interrupted; coverage is partial');
      v.unmount();
    }
    expect(said.size).toBe(3);
  });
  it('unavailable: an alert that is not "no patterns"; a later failure keeps the last good cards, marked stale', async () => {
    results = () => { throw new Error('boom'); };
    const { unmount } = board();
    expect((await stateOf('unavailable')).getAttribute('role')).toBe('alert');
    expect(screen.getByText(/not the same as no patterns/)).toBeTruthy();
    unmount();
    results = () => answer('complete', fx.rows);
    board();
    await screen.findByTestId('ip-card-AAAT');
    expect(screen.queryByTestId('ip-stale-AAAT')).toBeNull();
    results = () => { throw new Error('boom'); };
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect((await stateOf('unavailable')).textContent).toMatch(/last good read/);
    expect(text('ip-stale-AAAT')).toBe('stale');
    expect(screen.getByTestId('ip-grid').getAttribute('data-stale')).toBe('1');
  });
  it('NEGATIVE: a state the page does not know is unavailable, not complete', async () => {
    results = () => answer('complete', [], { status: 'paused' });
    board();
    expect((await stateOf('unavailable')).textContent).toMatch(/does not know/);
  });
  it('a refused scan says so and leaves the results alone', async () => {
    board();
    await screen.findByTestId('ip-card-AAAT');
    vi.mocked(fetch).mockResolvedValueOnce({ ok: false, status: 503 } as Response);
    fireEvent.click(screen.getByRole('button', { name: 'Scan all stocks' }));
    expect((await stateOf('scan_error')).textContent).toMatch(/503/);
    expect(screen.getByTestId('ip-card-AAAT')).toBeTruthy();
  });
});

describe('a card', () => {
  it('wears its state as a tone AND a word, links its ticker, and states levels, bar and why', async () => {
    board();
    const tones = await waitFor(() => {
      const c = screen.getAllByTestId(/^ip-card-/);
      return c.map((x) => [x.getAttribute('data-tone'), within(x).getByTestId(/^ip-status-/).textContent]);
    });
    expect(tones).toEqual([['go', 'breakout'], ['go', 'ready'], ['wait', 'forming'], ['wait', 'partial'], ['stop', 'stopped'], ['unknown', 'someday']]);
    const card = screen.getByTestId('ip-card-AAAT');
    expect(within(card).getByRole('link').getAttribute('href')).toMatch(/^\/sepa\/AAAT/);
    expect([text('ip-price-AAAT'), text('ip-trigger-AAAT'), text('ip-stop-AAAT'), text('ip-risk-AAAT'), text('ip-vol-AAAT')])
      .toEqual(['$10.63', 'Trigger $10.8', 'Invalidation $10.2', 'Risk 5.56%', 'Volume 1.2M']);
    expect(within(card).getByText('3 contractions')).toBeTruthy();
    expect(within(card).getByText('Broke 15:25 ET')).toBeTruthy();
    expect(text('ip-bar-AAAT')).toBe('Closed bar 2026-12-31 15:30 ET · 4 min old');
    expect(screen.queryByTestId('ip-stale-AAAT')).toBeNull();
    expect(text('ip-stale-EEET')).toBe('stale');
    const why = screen.getByTestId('ip-why-AAAT') as HTMLDetailsElement;
    expect(why.open).toBe(false);
    expect(Array.from(why.querySelectorAll('li')).map((l) => [l.getAttribute('data-ok'), l.textContent!.slice(0, 1)])).toEqual([['true', '✓'], ['false', '✗'], ['open', '…']]);
    await waitFor(() => expect(text('ip-barvol-AAAT')).toBe('Bar vol ×avg 2.5×'));
    expect(within(card).getByTestId('ggw-frame-AAAT-5m').querySelector('svg')).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId('ggw-frame-BBBT-15m').querySelector('svg')).toBeTruthy());
  });
  it('NEGATIVE: missing numbers are dashes, the day gain and RVOL are n/a; nothing prints 0 or $0', async () => {
    board();
    const card = await screen.findByTestId('ip-card-DDDT');
    expect([text('ip-price-DDDT'), text('ip-trigger-DDDT'), text('ip-stop-DDDT'), text('ip-risk-DDDT'), text('ip-vol-DDDT')])
      .toEqual(['—', 'Trigger —', 'Invalidation —', 'Risk —', 'Volume —']);
    expect(screen.getByTestId('ip-day-DDDT').textContent).toBe('Day n/a');
    expect(screen.getByTestId('ip-day-DDDT').title).toBe('not in the scan data');
    expect(text('ip-rvol-DDDT')).toBe('RVOL n/a');
    expect(within(card).getByText('Prior history missing')).toBeTruthy();
    expect(screen.getByTestId('ip-facts-DDDT').textContent).not.toMatch(/\$0|\b0%/);
  });
});

describe('tabs, page size and pages', () => {
  it('a tab restarts at page 1; the count of a setup nobody matched is 0', async () => {
    results = (u) => answer('complete', manyRows(6), { matched: u.includes('intraday_vcp') ? 13 : 20 });
    board();
    await screen.findByText('page 1 of 4 · 20 matches');
    expect(screen.getByRole('button', { name: 'Reversal Squeeze (0)' })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    await screen.findByText('page 2 of 4 · 20 matches');
    expect(resultCalls().at(-1)!.url).toMatch(/setup=horizontal_fade&offset=6&limit=6$/);
    const vcp = screen.getByRole('button', { name: 'Intraday VCP (13)' });
    expect(vcp.getAttribute('aria-pressed')).toBe('false');
    fireEvent.click(vcp);
    await screen.findByText('page 1 of 3 · 13 matches');
    expect(vcp.getAttribute('aria-pressed')).toBe('true');
    expect(resultCalls().at(-1)!.url).toMatch(/setup=intraday_vcp&offset=0&limit=6$/);
    expect((screen.getByRole('button', { name: 'Prev' }) as HTMLButtonElement).disabled).toBe(true);
  });
  it('the per-screen pick is the page size and is remembered under its own key', async () => {
    results = () => answer('complete', manyRows(6), { matched: 20 });
    const { unmount } = board();
    fireEvent.click(await screen.findByRole('button', { name: 'Next' }));
    await screen.findByText('page 2 of 4 · 20 matches');
    fireEvent.click(screen.getByTestId('ip-layout-16'));
    await screen.findByText('page 1 of 2 · 20 matches');
    expect(resultCalls().at(-1)!.url).toMatch(/offset=0&limit=16$/);
    expect([...store]).toEqual([['ip.layout', '16']]);
    expect(screen.getByTestId('ip-grid').className).toContain('ggw-grid--cols4');
    unmount();
    board();
    await screen.findByTestId('ip-grid');
    expect(resultCalls().at(-1)!.url).toMatch(/limit=16$/);
  });
});

describe('the mini charts', () => {
  it('at most four are read at a time, each once per run, and again for a new run', async () => {
    const open: (() => void)[] = [];
    chart = () => new Promise((r) => { open.push(() => r(fx.charts)); });
    results = () => answer('complete', manyRows(6));
    board();
    await waitFor(() => expect(chartCalls()).toHaveLength(4));
    await act(async () => { open[0](); });
    await waitFor(() => expect(chartCalls()).toHaveLength(5));
    await act(async () => { open.slice(1).forEach((f) => f()); });
    await waitFor(() => expect(chartCalls()).toHaveLength(6));
    await act(async () => { open.forEach((f) => f()); });
    chart = () => fx.charts;
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    await waitFor(() => expect(resultCalls()).toHaveLength(2));
    await act(async () => {});
    expect(chartCalls()).toHaveLength(6);
    results = () => answer('complete', manyRows(6), { run_id: 'b'.repeat(32) });
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    await waitFor(() => expect(chartCalls()).toHaveLength(12));
    expect(chartCalls().slice(6).every((c) => c.url.endsWith('b'.repeat(32)))).toBe(true);
  });
  it('a failed chart says so and is asked for again only on a tap', async () => {
    results = () => answer('complete', [fx.rows[0]]);
    chart = () => { throw new Error('gone'); };
    board();
    expect((await screen.findByText('Chart unavailable')).className).toContain('ggw-frame-empty');
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    await waitFor(() => expect(resultCalls()).toHaveLength(2));
    await act(async () => {});
    expect(chartCalls()).toHaveLength(1);
    chart = () => fx.charts;
    fireEvent.click(screen.getByTestId('ip-retry-AAAT'));
    await waitFor(() => expect(screen.getByTestId('ggw-frame-AAAT-5m').querySelector('svg')).toBeTruthy());
    expect(chartCalls()).toHaveLength(2);
    expect(screen.queryByTestId('ip-retry-AAAT')).toBeNull();
  });
  it('with an observer, only a card near the screen is read', async () => {
    let seen: (e: { target: Element; isIntersecting: boolean }[]) => void = () => {};
    const watched: Element[] = [];
    vi.stubGlobal('IntersectionObserver', class { constructor(cb: typeof seen) { seen = cb; } observe(e: Element) { watched.push(e); } disconnect() {} });
    board();
    await screen.findByTestId('ip-card-AAAT');
    await waitFor(() => expect(watched).toHaveLength(6));
    expect(chartCalls()).toHaveLength(0);
    await act(async () => seen([{ target: watched[1], isIntersecting: true }, { target: watched[2], isIntersecting: false }]));
    expect(chartCalls().map((c) => /chart\/(\w+)/.exec(c.url)![1])).toEqual(['BBBT']);
  });
});

describe('⤢', () => {
  const shownTf = () => within(screen.getByTestId('ggw-stretch')).getByTestId(/^ggw-frame-/).getAttribute('data-tf');
  it('opens on the frame the pattern was read on, toggles 1m / 5m / 15m, steps through the page and closes on Esc', async () => {
    chart = () => ({ '5m': fx.charts['5m'], '15m': fx.charts['15m'] });
    board();
    fireEvent.click(await screen.findByTestId('ggw-stretch-btn-AAAT'));
    const dlg = screen.getByTestId('ggw-stretch');
    expect(shownTf()).toBe('5m');
    expect(within(dlg).getByText('Pattern evaluated on 5m; closed bars only')).toBeTruthy();
    await waitFor(() => expect((screen.getByTestId('ip-tf-1m') as HTMLButtonElement).disabled).toBe(true));
    expect((screen.getByTestId('ip-tf-15m') as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(screen.getByTestId('ip-tf-15m'));
    expect([shownTf(), screen.getByTestId('ip-tf-15m').getAttribute('aria-pressed'), screen.getByTestId('ip-tf-5m').getAttribute('aria-pressed')]).toEqual(['15m', 'true', 'false']);
    expect(dlg.querySelector('svg')!.textContent).toMatch(/TRIGGER/);
    expect(dlg.querySelector('svg')!.textContent).toMatch(/INVALIDATION/);
    expect(dlg.querySelector('svg')!.textContent).toMatch(/last bar/);
    expect(dlg.querySelector('svg')!.textContent).not.toMatch(/\bnow\b/);
    fireEvent.click(screen.getByTestId('ggw-stretch-prev'));
    expect(within(screen.getByTestId('ggw-stretch')).getByTestId('ggw-stretch-tile-FFFT')).toBeTruthy();
    fireEvent.click(screen.getByTestId('ggw-stretch-next'));
    expect(shownTf()).toBe('5m');
    fireEvent.keyDown(document, { key: 'ArrowRight' });
    expect(screen.getByTestId('ggw-stretch-tile-BBBT')).toBeTruthy();
    expect(shownTf()).toBe('15m');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByTestId('ggw-stretch')).toBeNull();
    expect(document.activeElement).toBe(screen.getByTestId('ggw-stretch-btn-BBBT'));
  });
  it('the shared expanded chart is one tap away for the owner, and this view steps aside while it is open', async () => {
    act(() => publishCachedUser({ is_primary_admin: true } as unknown as CurrentUser));
    board();
    expect(screen.queryByTestId('expand-btn-AAAT')).toBeNull();
    fireEvent.click(await screen.findByTestId('ggw-stretch-btn-AAAT'));
    fireEvent.click(screen.getByTestId('expand-btn-AAAT'));
    expect(screen.queryByTestId('ggw-stretch')).toBeNull();
    act(() => closeExpandView());
    expect(screen.getByTestId('ggw-stretch')).toBeTruthy();
  });
  it('NEGATIVE: nobody else gets that button; one card has no ◀ ▶', async () => {
    results = () => answer('complete', [fx.rows[0]]);
    board();
    fireEvent.click(await screen.findByTestId('ggw-stretch-btn-AAAT'));
    expect(screen.queryByTestId('expand-btn-AAAT')).toBeNull();
    expect(screen.queryByTestId('ggw-stretch-next')).toBeNull();
  });
});

describe('the clock', () => {
  it('re-reads every 5 seconds while a scan runs and stops when it ends', async () => {
    vi.useRealTimers();
    vi.useFakeTimers({ now: NOW });
    results = () => answer('running');
    board();
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(resultCalls()).toHaveLength(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(4_999); });
    expect(resultCalls()).toHaveLength(1);
    results = () => answer('complete', [fx.rows[0]]);
    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
    expect(resultCalls()).toHaveLength(2);
    await act(async () => { await vi.advanceTimersByTimeAsync(25 * 60_000); });
    expect([resultCalls().length, chartCalls().length]).toEqual([2, 1]);
    expect(text('ip-stale-AAAT')).toBe('stale');
    expect(calls.some((c) => c.method === 'POST')).toBe(false);
  });
  it('Scan all stocks posts once however often it is tapped', async () => {
    board();
    const btn = await screen.findByRole('button', { name: 'Scan all stocks' });
    fireEvent.click(btn); fireEvent.click(btn);
    await waitFor(() => expect(resultCalls()).toHaveLength(2));
    expect(calls.filter((c) => c.method === 'POST')).toHaveLength(1);
  });
});

describe('⤢ stays his while the scan moves the cards', () => {
  beforeEach(allFake);
  const openSym = () => screen.queryByTestId(/^ggw-stretch-tile-/)?.getAttribute('data-testid')?.replace('ggw-stretch-tile-', '') ?? null;
  const openLast = async () => {
    results = () => answer('running', manyRows(6), { matched: 7 });
    board(); await tick(0);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-TFT'));
    expect(openSym()).toBe('TFT');
  };
  it('a re-read that pushes its card off the page does not close it; ◀ ▶ then walk the page there is now', async () => {
    await openLast();
    results = () => answer('running', [...manyRows(1, 10), ...manyRows(5)], { matched: 7 });
    await tick(5_000);
    expect(screen.queryByTestId('ip-card-TFT')).toBeNull();
    expect(openSym()).toBe('TFT');
    expect(within(screen.getByTestId('ggw-stretch')).getByTestId('ip-trigger-TFT').textContent).toBe('Trigger $10.8');
    fireEvent.click(screen.getByTestId('ggw-stretch-next'));
    expect(openSym()).toBe('TKT');
    fireEvent.click(screen.getByTestId('ggw-stretch-prev'));
    expect(openSym()).toBe('TET');
  });
  it('NEGATIVE: once he closed it, no later re-read opens it again', async () => {
    await openLast();
    results = () => answer('running', manyRows(5), { matched: 7 });
    await tick(5_000);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(openSym()).toBeNull();
    results = () => answer('running', manyRows(6), { matched: 7 });
    await tick(5_000);
    expect(screen.getByTestId('ip-card-TFT')).toBeTruthy();
    expect(openSym()).toBeNull();
  });
  it('another tab, page or page size closes it', async () => {
    results = () => answer('complete', manyRows(6), { matched: 13 });
    board(); await tick(0);
    for (const b of [() => button(/Intraday VCP/), () => button('Next'), () => screen.getByTestId('ip-layout-9')]) {
      fireEvent.click(screen.getByTestId('ggw-stretch-btn-TAT'));
      expect(openSym()).toBe('TAT');
      fireEvent.click(b());
      expect(openSym()).toBeNull();
      await tick(0);
      expect(openSym()).toBeNull();
    }
  });
  it('a new run gives it the new run\'s chart, not "Loading chart…" for good (its card is far down, nothing else asks)', async () => {
    vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} });
    await openLast(); await tick(0);
    expect(chartSyms()).toEqual(['TFT']);
    results = () => answer('running', manyRows(6), { matched: 7, run_id: RUN_B });
    await tick(5_000); await tick(0);
    expect(chartCalls().map((c) => c.url.endsWith(RUN_B))).toEqual([false, true]);
    expect(within(screen.getByTestId('ggw-stretch')).queryByText('Loading chart…')).toBeNull();
  });
  it('its chart is asked for before the waiting cards, and still is when its card leaves the page first', async () => {
    const land: (() => void)[] = [];
    chart = () => new Promise((r) => { land.push(() => r(fx.charts)); });
    await openLast(); await tick(0);
    expect(chartSyms()).toEqual(['TAT', 'TBT', 'TCT', 'TDT']);
    results = () => answer('running', manyRows(5), { matched: 7 });
    await tick(5_000);
    land[0](); await tick(0);
    expect(chartSyms().slice(4)).toEqual(['TFT']);
    land[1](); await tick(0);
    expect(chartSyms().slice(4)).toEqual(['TFT', 'TET']);
  });
});

describe('a page that no longer exists', () => {
  beforeEach(allFake);
  const onPage3 = async () => {
    results = () => answer('complete', manyRows(6), { matched: 18 });
    board(); await tick(0);
    for (let i = 0; i < 2; i += 1) { fireEvent.click(button('Next')); await tick(0); }
    expect(pageAt()).toBe('page 3 of 3 · 18 matches');
  };
  it('a new run with fewer matches moves to its last page and reads that one; no false "no rows yet"', async () => {
    await onPage3();
    results = (u) => answer('running', u.includes('offset=6') ? manyRows(4) : [], { matched: 10, run_id: RUN_B });
    refresh(); await tick(0);
    expect(pageAt()).toBe('page 2 of 2 · 10 matches');
    expect(resultCalls().at(-1)!.url).toMatch(/offset=6&limit=6$/);
    expect(screen.getAllByTestId(/^ip-card-/)).toHaveLength(4);
    expect(document.querySelector('.ip-state')).toBeNull();
    const n = resultCalls().length;
    await tick(5_000);
    expect(resultCalls()).toHaveLength(n + 1);
  });
  it('no match at all goes to page 1 and says so; NEGATIVE: the last real page is left alone', async () => {
    await onPage3();
    refresh(); await tick(0);
    expect(pageAt()).toBe('page 3 of 3 · 18 matches');
    results = () => answer('complete', [], { matched: 0, counts: {}, run_id: RUN_B });
    refresh(); await tick(0);
    expect(document.querySelector('.ip-state')!.getAttribute('data-state')).toBe('zero');
    expect(pageAt()).toBeNull();
    expect(resultCalls().at(-1)!.url).toMatch(/offset=0&limit=6$/);
  });
  it('Next stops on the last page, also when the matches fill it exactly', async () => {
    results = () => answer('complete', manyRows(6), { matched: 12 });
    board(); await tick(0);
    expect(button('Next').disabled).toBe(false);
    fireEvent.click(button('Next')); await tick(0);
    expect([pageAt(), button('Next').disabled, button('Prev').disabled]).toEqual(['page 2 of 2 · 12 matches', true, false]);
  });
  it('the keyboard stays on the pager: while the page loads, and when the button it used greys out', async () => {
    results = () => answer('complete', manyRows(6), { matched: 18 });
    board(); await tick(0);
    let land: (v: unknown) => void = () => {};
    results = () => new Promise((r) => { land = r; });
    button('Next').focus();
    fireEvent.click(button('Next')); await tick(0);
    expect(document.querySelector('[data-state="loading"].ip-state')).toBeTruthy();
    expect([document.activeElement, pageAt()]).toEqual([button('Next'), 'page 2 of 3 · 18 matches']);
    land(answer('complete', manyRows(6), { matched: 18 })); await tick(0);
    expect(document.activeElement).toBe(button('Next'));
    results = () => answer('complete', manyRows(6), { matched: 18 });
    fireEvent.click(button('Next')); await tick(0);
    expect(document.activeElement).toBe(button('Prev'));
    fireEvent.click(button('Prev')); fireEvent.click(button('Prev')); await tick(0);
    expect([document.activeElement, pageAt()]).toEqual([button('Next'), 'page 1 of 3 · 18 matches']);
  });
  it('NEGATIVE: another tab never borrows the old tab\'s page count', async () => {
    results = (u) => (u.includes('intraday_vcp') ? new Promise(() => {}) : answer('complete', manyRows(6), { matched: 18 }));
    board(); await tick(0);
    fireEvent.click(button(/Intraday VCP/)); await tick(0);
    expect(pageAt()).toBeNull();
  });
});

describe('late answers, stopped reads and old lines', () => {
  beforeEach(allFake);
  const toVcp = () => fireEvent.click(button(/Intraday VCP/));
  it('another tab starts empty: the old tab\'s cards are gone while it loads', async () => {
    results = (u) => (u.includes('intraday_vcp') ? new Promise(() => {}) : answer('complete', manyRows(2)));
    board(); await tick(0);
    toVcp(); await tick(0);
    expect(screen.queryAllByTestId(/^ip-card-/)).toHaveLength(0);
    expect(document.querySelector('.ip-state')!.getAttribute('data-state')).toBe('loading');
  });
  it('a late answer of the old tab changes nothing and starts no re-reads', async () => {
    let slow: (v: unknown) => void = () => {};
    results = (u) => (u.includes('horizontal_fade') ? new Promise((r) => { slow = r; }) : answer('complete', manyRows(1, 5)));
    board(); await tick(0);
    toVcp(); await tick(0);
    slow(answer('running', manyRows(1))); await tick(10_000);
    expect(screen.queryByTestId('ip-card-TAT')).toBeNull();
    expect(screen.getByTestId('ip-card-TFT')).toBeTruthy();
    expect(text('ip-run-word')).toBe('Complete');
    expect(resultCalls()).toHaveLength(2);
  });
  it('a late failure of the old tab does not wipe the new tab\'s own', async () => {
    let fail: (e: Error) => void = () => {};
    results = (u) => { if (u.includes('horizontal_fade')) return new Promise((_, no) => { fail = no; }); throw new Error('vcp down'); };
    board(); await tick(0);
    toVcp(); await tick(0);
    fail(new Error('old tab down')); await tick(0);
    expect(document.querySelector('.ip-state')!.textContent).toMatch(/vcp down/);
  });
  it('NEGATIVE: an interrupted scan is not re-read, and can be started again', async () => {
    results = () => answer('interrupted', manyRows(1));
    board(); await tick(0); await tick(60_000);
    expect(resultCalls()).toHaveLength(1);
    expect(button('Scan all stocks').disabled).toBe(false);
  });
  it('a failed read during a scan says auto-refresh stopped, in whole sentences; Refresh starts it again', async () => {
    results = () => answer('running', manyRows(2));
    board(); await tick(0);
    results = () => { throw new Error('Screener request failed (502)'); };
    await tick(5_000);
    expect(document.querySelector('.ip-state')!.textContent)
      .toBe('Error: Screener request failed (502). The cards below are the last good read and may be out of date. Auto-refresh stopped. Press Refresh.');
    const n = resultCalls().length;
    results = () => answer('running', manyRows(2));
    await tick(60_000);
    expect(resultCalls()).toHaveLength(n);
    refresh(); await tick(0);
    expect(document.querySelector('.ip-state')).toBeNull();
    await tick(5_000);
    expect(resultCalls()).toHaveLength(n + 2);
  });
  it('NEGATIVE: with no scan running there was no auto-refresh to stop', async () => {
    results = () => answer('complete', manyRows(2));
    board(); await tick(0);
    results = () => { throw new Error('boom'); };
    refresh(); await tick(0);
    expect(document.querySelector('.ip-state')!.textContent).toBe('Error: boom. The cards below are the last good read and may be out of date.');
  });
  it('"could not be started" goes after a good Refresh; NEGATIVE: not after a failed one', async () => {
    results = () => answer('complete', manyRows(1));
    board(); await tick(0);
    vi.mocked(fetch).mockResolvedValueOnce({ ok: false, status: 503 } as Response);
    fireEvent.click(button('Scan all stocks')); await tick(0);
    const said = () => !!document.querySelector('[data-state="scan_error"]');
    expect(said()).toBe(true);
    results = () => { throw new Error('boom'); };
    refresh(); await tick(0);
    expect(said()).toBe(true);
    results = () => answer('complete', manyRows(1));
    refresh(); await tick(0);
    expect(said()).toBe(false);
  });
  it('leaving the page ends the re-reads, aborts the chart reads and asks for no waiting chart', async () => {
    const land: (() => void)[] = [];
    chart = () => new Promise((r) => { land.push(() => r(fx.charts)); });
    results = () => answer('running', manyRows(6));
    const v = board(); await tick(0);
    expect(chartCalls().map((c) => c.signal?.aborted)).toEqual([false, false, false, false]);
    v.unmount();
    expect(chartCalls().map((c) => c.signal?.aborted)).toEqual([true, true, true, true]);
    land.forEach((f) => f());
    const n = calls.length;
    await tick(60_000);
    expect(calls).toHaveLength(n);
  });
  it('yesterday\'s bar reads in hours', async () => {
    results = () => answer('complete', [{ ...fx.rows[0], bar_as_of: '2026-12-30 16:00' }]);
    board(); await tick(0);
    expect(text('ip-bar-AAAT')).toBe('Closed bar 2026-12-30 16:00 ET · 23 h old');
  });
});

describe('a chart belongs to its run and its frame', () => {
  beforeEach(allFake);
  it('a new run drops the old run\'s drawn charts at once', async () => {
    let seen: (e: { target: Element; isIntersecting: boolean }[]) => void = () => {};
    vi.stubGlobal('IntersectionObserver', class { constructor(cb: typeof seen) { seen = cb; } observe() {} disconnect() {} });
    results = () => answer('complete', manyRows(1));
    board(); await tick(0);
    await act(async () => seen([{ target: screen.getByTestId('ip-card-TAT'), isIntersecting: true }])); await tick(0);
    expect(drawn('TAT')).toBe(true);
    results = () => answer('complete', manyRows(1), { run_id: RUN_B });
    refresh(); await tick(0);
    expect(drawn('TAT')).toBe(false);
    expect(text('ip-barvol-TAT')).toBe('Bar vol ×avg —');
  });
  it('a late chart of the old run is not drawn under the new one', async () => {
    const land: Record<string, () => void> = {};
    chart = (u) => new Promise((r) => { land[u.endsWith(RUN_B) ? 'b' : 'a'] = () => r(fx.charts); });
    results = () => answer('complete', manyRows(1));
    board(); await tick(0);
    results = () => answer('complete', manyRows(1), { run_id: RUN_B });
    refresh(); await tick(0);
    expect(chartCalls().map((c) => c.signal?.aborted)).toEqual([true, false]);
    land.a(); await tick(0);
    expect([drawn('TAT'), screen.getByTestId('ip-card-TAT').getAttribute('data-chart')]).toEqual([false, 'loading']);
    land.b(); await tick(0);
    expect(drawn('TAT')).toBe(true);
  });
  it('a waiting card that left the page is not read', async () => {
    const land: (() => void)[] = [];
    chart = () => new Promise((r) => { land.push(() => r(fx.charts)); });
    results = () => answer('complete', manyRows(6));
    board(); await tick(0);
    results = () => answer('complete', [...manyRows(4), ...manyRows(2, 10)]);
    refresh(); await tick(0);
    for (let i = 0; i < 4; i += 1) { land[i](); await tick(0); }
    expect(chartSyms()).toEqual(['TAT', 'TBT', 'TCT', 'TDT', 'TKT', 'TLT']);
  });
  it('"Bar vol ×avg" is read from the frame the pattern was read on, also when ⤢ shows another one', async () => {
    const at = (tf: '1m' | '5m' | '15m', avg: number) => ({ ...fx.charts[tf], vol_avg: { ...fx.charts[tf].vol_avg, values: fx.charts[tf].vol_avg.values.map(() => avg) } });
    chart = () => ({ '1m': at('1m', 2500), '5m': at('5m', 1000), '15m': at('15m', 625) });
    results = () => answer('complete', fx.rows.slice(0, 2));
    board(); await tick(0);
    expect([text('ip-barvol-AAAT'), text('ip-barvol-BBBT')]).toEqual(['Bar vol ×avg 2.5×', 'Bar vol ×avg 4.0×']);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-BBBT'));
    fireEvent.click(screen.getByTestId('ip-tf-1m'));
    expect(within(screen.getByTestId('ggw-stretch')).getByTestId('ip-barvol-BBBT').textContent).toBe('Bar vol ×avg 4.0×');
  });
});
