/* The LUK-MODIFIED tab on the synthetic fixture (2026-12-31). The real charts draw; only the network is a stand-in. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/luk_modified_2026_12_31.json';
import LukModified from './LukModified';
import { price } from '../lib/lukModified';
import { __resetLkmCharts } from '../lib/lukModifiedApi';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
let scan: Any;
let study: Any;
let studyChart: Any;
let intraday: Any;
let refuse: Record<string, [number, Any]>;
let asked: { method: string; path: string; body: Any }[];
function memStore(): Storage {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: () => null, length: 0 } as Storage;
}
const clone = (x: Any): Any => JSON.parse(JSON.stringify(x));

function answer(path: string): Any {
  if (path.startsWith('/scan')) return { run_id: 'b'.repeat(32) };
  if (path.startsWith('/intraday')) return intraday;
  if (path.startsWith('/events')) return FX.events;
  if (path.startsWith('/study/chart/')) return { ...studyChart, symbol: path.split('/')[3].split('?')[0] };
  if (path.startsWith('/study')) return study;
  if (path.startsWith('/chart/')) return { ...FX.chart, symbol: path.split('/')[2].split('?')[0] };
  return { ...scan, variant: new URLSearchParams(path.slice(1)).get('variant') ?? scan.variant };
}
beforeEach(() => {
  __resetLkmCharts();
  vi.stubGlobal('localStorage', memStore());
  scan = clone(FX.scan); study = FX.study; studyChart = FX.study_chart; intraday = FX.intraday; refuse = {}; asked = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, o?: RequestInit) => {
    const path = String(url).split('/chart-maps/luk-modified')[1];
    asked.push({ method: o?.method ?? 'GET', path, body: o?.body ? JSON.parse(String(o.body)) : null });
    const no = Object.entries(refuse).find(([p]) => path.startsWith(p));
    return no ? { ok: false, status: no[1][0], json: async () => no[1][1] } : { ok: true, status: 200, json: async () => answer(path) };
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

const flush = async () => { for (let i = 0; i < 4; i += 1) await act(async () => { await Promise.resolve(); }); };
async function open() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=luk_modified']}><LukModified /></MemoryRouter>);
  await flush();
  return r;
}
const click = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const big = () => within(screen.getByLabelText('Chart'));
const shownSymbol = () => screen.getByLabelText('Chart').querySelector('h2 a')!.textContent;
const text = () => document.body.textContent ?? '';

describe('opening the tab', () => {
  it('sends GETs only: the scan and the one chart on screen', async () => {
    await open();
    expect(asked.map((a) => `${a.method} ${a.path}`)).toEqual(['GET ', 'GET /chart/AAA1?variant=ND']);
  });
  it('lights the variant the server read, and asks for another on a click', async () => {
    await open();
    expect(button(/ND · preferred/)).toHaveAttribute('aria-pressed', 'true');
    await click(button('S'));
    expect(asked.some((a) => a.path === '?variant=S' && a.method === 'GET')).toBe(true);
  });
  it('every chart is asked for in the variant of its list, and remembered apart', async () => {
    await open();
    await click(button('W'));
    expect(asked.at(-1)!.path).toBe('/chart/AAA1?variant=W');
    await click(button('Grid'));
    const charts = asked.filter((a) => a.path.startsWith('/chart/')).map((a) => a.path);
    expect(charts).toEqual(['/chart/AAA1?variant=ND', ...['AAA1', 'AAA2', 'AAA3', 'AAA5', 'AAA4'].map((s) => `/chart/${s}?variant=W`)]);
    await click(button('Book'));
    await click(button(/ND · preferred/));
    expect(asked.filter((a) => a.path === '/chart/AAA1?variant=ND')).toHaveLength(1);
  });
  it('NEGATIVE: an account that is not the owner gets one plain sentence', async () => {
    refuse[''] = [403, { detail: 'x' }];
    await open();
    expect(screen.getByRole('alert')).toHaveTextContent('Owner only.');
    expect(screen.queryByTestId('lkm-book')).toBeNull();
  });
});

describe('each run status reads differently', () => {
  it.each([
    ['not_run', 'No scan yet'], ['running', 'Scan running'], ['partial', 'Scan partial: some names were not read'],
    ['failed', 'Scan failed'], ['complete', 'Scan complete'],
  ])('%s', async (status, words) => {
    scan = { ...scan, status, ...(status === 'not_run' ? { rows: [], run_id: null } : {}) };
    await open();
    expect(screen.getByTestId('lkm-status')).toHaveTextContent(words);
    expect(screen.queryByTestId('lkm-zero')).toBeNull();
  });
  it('zero rows is its own sentence, and a running scan with none says so', async () => {
    scan = { ...scan, rows: [] };
    await open();
    expect(screen.getByTestId('lkm-zero')).toHaveTextContent('No names are in any state in the bars read');
    cleanup();
    scan = { ...scan, status: 'running' };
    await open();
    expect(screen.getByTestId('lkm-zero')).toHaveTextContent('Still scanning');
  });
  it('coverage and as-of are printed; a missing count is unknown, not 0', async () => {
    delete scan.coverage.failed;
    await open();
    expect(screen.getByTestId('lkm-coverage')).toHaveTextContent('Read 48 of 60 · Short history 6 · Stale 3 · No bars 2 · Failed unknown');
    expect(screen.getByTestId('lkm-status')).toHaveTextContent('Bars through 2037-12-22');
  });
  it('cut point missing: says why, and does not claim zero matches', async () => {
    scan = FX.scan_tau_missing;
    await open();
    expect(screen.getByTestId('lkm-unavailable')).toHaveTextContent('ND cannot be read: threshold not copied from the study yet.');
    expect(screen.queryByTestId('lkm-zero')).toBeNull();
    await click(screen.getByTestId('lkm-rules'));
    expect(screen.getByTestId('lkm-tau')).toHaveTextContent('not copied from the study yet');
  });
  it('a running scan is asked again; a finished one is not', async () => {
    vi.useFakeTimers();
    scan = { ...scan, status: 'running' };
    await open();
    const scans = () => asked.filter((a) => a.path === '').length;
    expect(scans()).toBe(1);
    scan = { ...scan, status: 'complete' };
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(scans()).toBe(2);
    await act(async () => { await vi.advanceTimersByTimeAsync(60000); });
    expect(scans()).toBe(2);
    expect(asked.every((a) => a.method === 'GET')).toBe(true);
  });
  const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  const reads = () => asked.filter((a) => a.path === '').length;
  it('a failed read while a scan runs is said, and asked again at the same pace until it is over', async () => {
    vi.useFakeTimers();
    scan = { ...scan, status: 'running' };
    await open();
    refuse[''] = [503, { detail: 'storage is not reachable' }];
    await tick(5000);
    expect(reads()).toBe(2);
    expect(screen.getByRole('alert')).toHaveTextContent('storage is not reachable');
    expect(screen.getByTestId('lkm-list')).toBeInTheDocument();
    await tick(10000);
    expect(reads()).toBe(4);
    refuse = {}; scan = { ...scan, status: 'complete' };
    await tick(5000);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(button('Scan all stocks')).toBeEnabled();
    await tick(60000);
    expect(reads()).toBe(5);
  });
  it('the same when the first read after Scan all stocks fails', async () => {
    vi.useFakeTimers();
    await open();
    const real = globalThis.fetch;
    let down = true;
    vi.stubGlobal('fetch', vi.fn(async (u: string, o?: RequestInit): Promise<Any> => (down && String(u).endsWith('/luk-modified')
      ? { ok: false, status: 503, json: async () => null } : real(u, o))));
    await click(button('Scan all stocks'));
    down = false; scan = { ...scan, status: 'running' };
    await tick(5000);
    expect(screen.getByTestId('lkm-status')).toHaveTextContent('Scan running');
  });
  it('NEGATIVE: a failed read with no scan running is not repeated', async () => {
    vi.useFakeTimers();
    refuse[''] = [503, null];
    await open();
    await tick(60000);
    expect(reads()).toBe(1);
  });
});

describe('the last good list', () => {
  const old = { run_id: 'c'.repeat(32), status: 'complete', finished_at: '2037-12-21T21:07:30+00:00', as_of: '2037-12-21' };
  it.each([['running', 'Scan running'], ['failed', 'Scan failed']])('a %s rescan keeps it on screen with its own date', async (status, words) => {
    scan = { ...scan, status, as_of: null, finished_at: null, coverage: {}, list: old };
    await open();
    expect(screen.getByTestId('lkm-status')).toHaveTextContent(words);
    expect(screen.getByTestId('lkm-status')).toHaveTextContent('Bars through unknown');
    expect(screen.getByTestId('lkm-list-from')).toHaveTextContent('List from the last finished scan: bars through 2037-12-21, finished Dec 21, 2037');
    expect(screen.getByTestId('lkm-row-AAA1')).toBeInTheDocument();
    expect(screen.queryByTestId('lkm-zero')).toBeNull();
  });
  it('a partial one says so; an empty one is not blamed on the scan that runs', async () => {
    scan = { ...scan, status: 'running', rows: [], list: { ...old, status: 'partial' } };
    await open();
    expect(screen.getByTestId('lkm-list-from')).toHaveTextContent('last finished scan, a partial one:');
    expect(screen.getByTestId('lkm-zero')).toHaveTextContent('No names were in any state in that scan.');
  });
  it('its charts are kept while the new scan runs, and asked again once the new list is in', async () => {
    vi.useFakeTimers();
    scan = { ...scan, run_id: 'd'.repeat(32), status: 'running', list: old };
    await open();
    const charts = () => asked.filter((a) => a.path === '/chart/AAA1?variant=ND').length;
    await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
    expect(charts()).toBe(1);
    scan = { ...scan, status: 'complete', list: { ...old, run_id: 'd'.repeat(32) } };
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    await flush();
    expect(charts()).toBe(2);
  });
  it('NEGATIVE: a list of the last run itself has no second line', async () => {
    await open();
    expect(screen.queryByTestId('lkm-list-from')).toBeNull();
  });
});

describe('the scan button', () => {
  it('sends one POST and reads again', async () => {
    await open();
    await click(button('Scan all stocks'));
    expect(asked.filter((a) => a.method === 'POST').map((a) => a.path)).toEqual(['/scan']);
    expect(asked.filter((a) => a.path === '')).toHaveLength(2);
  });
  it('NEGATIVE: a refused second scan prints the server sentence; a running one disables the button', async () => {
    refuse['/scan'] = [409, { detail: 'a scan is already running' }];
    await open();
    await click(button('Scan all stocks'));
    expect(screen.getByRole('alert')).toHaveTextContent('a scan is already running');
    cleanup();
    scan = { ...scan, status: 'running' };
    await open();
    expect(button('Scanning all stocks…')).toBeDisabled();
  });
});

describe('Book', () => {
  it('every ticker opens its SEPA page; the row button flips the chart', async () => {
    await open();
    const row = screen.getByTestId('lkm-row-AAA4');
    expect(within(row).getByRole('link').getAttribute('href')).toMatch(/^\/sepa\/AAA4\?/);
    await click(within(row).getByRole('button'));
    expect(shownSymbol()).toBe('AAA4');
    expect(asked.at(-1)!.path).toBe('/chart/AAA4?variant=ND');
  });
  it('the chart: three EMA lines, volume, dashed dates and the invalidation line', async () => {
    const { container } = await open();
    const svg = container.querySelector('[data-testid="lkm-chart"] svg')!;
    expect(svg.querySelector('.pc-vol-pane')).not.toBeNull();
    expect(svg.querySelectorAll('.pc-ma-cross line[stroke-dasharray]').length).toBe(2);
    for (const w of ['9 EMA', '21 EMA', '50 EMA']) expect([...svg.querySelectorAll('text')].some((t) => t.textContent!.startsWith(`${w} `))).toBe(true);
    expect(svg.querySelector('line[data-tone="stop"]')).not.toBeNull();
    expect(svg.textContent).toContain('Merge · Bull turn');
    expect(svg.textContent).toContain('INVALIDATION 47.10');
    for (const c of ['#FACC15', '#BE78FF', '#FF8A3D']) expect(svg.querySelector(`polyline[stroke="${c}"]`)).not.toBeNull();
  });
  it('All marks is off at first, adds the earlier dates thin and wordless, and is remembered', async () => {
    const faint = () => screen.getByTestId('lkm-chart').querySelectorAll('.pc-ma-cross-faint').length;
    const words = () => [...screen.getByTestId('lkm-chart').querySelectorAll('.pc-ma-cross text')].map((t) => t.textContent).filter(Boolean);
    await open();
    expect([faint(), button('All marks').getAttribute('aria-pressed')]).toEqual([0, 'false']);
    await click(button('All marks'));
    expect([faint(), button('All marks').getAttribute('aria-pressed')]).toEqual([3, 'true']);
    expect(words()).toEqual(['Merge · Bull turn']);
    expect(window.localStorage.getItem('lkm.marks')).toBe('on');
    cleanup();
    await open();
    expect(faint()).toBe(3);
    await click(button('All marks'));
    expect([faint(), window.localStorage.getItem('lkm.marks')]).toEqual([0, 'off']);
  });
  it('NEGATIVE: a card never draws the earlier dates or a word, also with All marks on', async () => {
    window.localStorage.setItem('lkm.marks', 'on'); window.localStorage.setItem('lkm.layout', 'grid');
    await open();
    const card = screen.getByTestId('lkm-card-AAA1');
    expect([card.querySelectorAll('.pc-ma-cross').length, card.querySelectorAll('.pc-ma-cross-faint').length]).toEqual([2, 0]);
    expect([...card.querySelectorAll('.pc-ma-cross text')].every((t) => !t.textContent)).toBe(true);
  });
  it('Zoom 80 draws 80 bars, 1Y · D all of them', async () => {
    await open();
    expect(screen.getByTestId('lkm-chart')).toHaveAttribute('data-bars', '252');
    await click(button('Zoom 80'));
    expect(screen.getByTestId('lkm-chart')).toHaveAttribute('data-bars', '80');
    await click(button('1Y · D'));
    expect(screen.getByTestId('lkm-chart')).toHaveAttribute('data-bars', '252');
  });
  it('hover prints that bar: prices, EMAs, volume and gap; leaving goes back to the last bar', async () => {
    const { container } = await open();
    const svg = container.querySelector('[data-testid="lkm-chart"] svg')!;
    svg.getBoundingClientRect = () => ({ left: 0, top: 0, width: 620, height: 310, right: 620, bottom: 310, x: 0, y: 0, toJSON() {} });
    expect(screen.getByTestId('lkm-hover')).toHaveTextContent('2037-12-22');
    fireEvent.mouseMove(svg, { clientX: 250, clientY: 100 });
    const said = screen.getByTestId('lkm-hover').textContent!;
    const bar = (FX.chart.bars as Any[]).find((b) => said.startsWith(b.t))!;
    expect(bar.t).not.toBe('2037-12-22');
    expect(said).toContain(`O ${bar.o.toFixed(2)} H ${bar.h.toFixed(2)} L ${bar.l.toFixed(2)} C ${bar.c.toFixed(2)}`);
    expect(said).toMatch(/EMA 9 \/ 21 \/ 50: [\d.]+ \/ [\d.]+ \/ [\d.]+ Volume \d+K Gap [\d.]+%/);
    fireEvent.mouseLeave(svg);
    expect(screen.getByTestId('lkm-hover')).toHaveTextContent('2037-12-22');
  });
  it('↓ and j go on, ↑ and k go back, and the ends hold', async () => {
    await open();
    const key = async (k: string, el: Element | Window = window) => { fireEvent.keyDown(el, { key: k }); await flush(); };
    await key('ArrowDown'); expect(shownSymbol()).toBe('AAA2');
    await key('j'); expect(shownSymbol()).toBe('AAA3');
    await key('k'); expect(shownSymbol()).toBe('AAA2');
    await key('ArrowUp'); await key('ArrowUp'); expect(shownSymbol()).toBe('AAA1');
  });
  it('NEGATIVE: a key typed in the search box, or with a modifier, flips nothing', async () => {
    await open();
    fireEvent.keyDown(screen.getByLabelText('Find a symbol'), { key: 'j' });
    fireEvent.keyDown(window, { key: 'j', metaKey: true });
    await flush();
    expect(shownSymbol()).toBe('AAA1');
  });
  it('a chart already read in this run is not asked for twice', async () => {
    await open();
    await click(button('Next')); await click(button('Previous'));
    expect(asked.filter((a) => a.path === '/chart/AAA1?variant=ND')).toHaveLength(1);
  });
  it('search, state and kind narrow the list; a filter with no match says so', async () => {
    await open();
    await click(button(/^Pass-through 1/));
    expect(screen.getByTestId('lkm-shown')).toHaveTextContent('1 of 5 shown');
    expect(shownSymbol()).toBe('AAA2');
    await click(button(/^Bear confirmed 1/));
    expect(screen.getByText('No rows match these filters.')).toBeInTheDocument();
  });
  it('pass-through carries its tag and is in the list from the start', async () => {
    await open();
    expect(within(screen.getByTestId('lkm-row-AAA2')).getByText('Pass-through')).toBeInTheDocument();
    expect(within(screen.getByTestId('lkm-row-AAA1')).getByText('Merge')).toBeInTheDocument();
  });
  it('a stale row says so with its date, and its missing context is unknown', async () => {
    await open();
    const row = screen.getByTestId('lkm-row-AAA5');
    expect(within(row).getByText('Stale, 2037-12-17')).toBeInTheDocument();
    await click(within(row).getByRole('button'));
    const read = screen.getByTestId('lkm-read');
    for (const k of ['21 sessions vs QQQ', 'Former runner', 'Sector', 'Price and 50 EMA', 'Dollar volume, 50 bars']) expect(within(read).getByText(k).nextSibling).toHaveTextContent('unknown');
    expect(read).toHaveTextContent('2037-12-17 (stale)');
  });
  it('a watch row has no invalidation and no turn', async () => {
    await open();
    await click(within(screen.getByTestId('lkm-row-AAA3')).getByRole('button'));
    expect(screen.getByTestId('lkm-read')).toHaveTextContent('none while on watch');
    expect(big().queryByText(/INVALIDATION/)).toBeNull();
  });
  it('a chart that fails says why and can be asked again', async () => {
    refuse['/chart/AAA1'] = [500, null];
    await open();
    expect(big().getByRole('alert')).toHaveTextContent('Request failed (500).');
    refuse = {};
    await click(button('Try again'));
    expect(screen.getByTestId('lkm-chart')).toBeInTheDocument();
  });
});

describe('Grid', () => {
  it('is remembered; a card opens the Book on its name', async () => {
    await open();
    await click(button('Grid'));
    expect(window.localStorage.getItem('lkm.layout')).toBe('grid');
    expect(screen.getAllByTestId(/^lkm-card-/)).toHaveLength(5);
    cleanup();
    await open();
    await click(screen.getByTestId('lkm-card-AAA4'));
    expect(shownSymbol()).toBe('AAA4');
  });
  it('pages, and asks only for the charts on the page', async () => {
    window.localStorage.setItem('lkm.layout', 'grid');
    await open();
    asked = []; __resetLkmCharts();
    cleanup();
    await open();
    await click(screen.getByTestId('lkm-per-4'));
    expect(screen.getAllByTestId(/^lkm-card-/)).toHaveLength(4);
    await click(screen.getByTestId('lkm-pager-next'));
    expect(screen.getAllByTestId(/^lkm-card-/)).toHaveLength(1);
    expect(screen.getByTestId('lkm-pager-at')).toHaveTextContent('2 / 2');
  });
  it('at most four chart requests are open at once', async () => {
    window.localStorage.setItem('lkm.layout', 'grid');
    const real = globalThis.fetch;
    const go: (() => void)[] = [];
    vi.stubGlobal('fetch', vi.fn(async (u: string, o?: RequestInit) => {
      if (String(u).includes('/chart/')) await new Promise<void>((r) => { go.push(r); });
      return real(u, o);
    }));
    await open();
    expect(go).toHaveLength(4);
    await act(async () => { go[0](); });
    await flush();
    expect(go).toHaveLength(5);
  });
});

describe('the intraday check', () => {
  it('is never sent on open; a click posts the names and prints the label, the states and the failures', async () => {
    await open();
    expect(asked.some((a) => a.path.startsWith('/intraday'))).toBe(false);
    expect(screen.queryByTestId('lkm-intraday')).toBeNull();
    await click(button('Intraday check, 5 names'));
    expect(asked.at(-1)).toEqual({ method: 'POST', path: '/intraday', body: { symbols: ['AAA1', 'AAA2', 'AAA3', 'AAA5', 'AAA4'] } });
    const panel = screen.getByTestId('lkm-intraday');
    expect(panel).toHaveTextContent('Intraday thresholds not validated');
    expect(panel).toHaveTextContent('Dec 22, 2037');
    expect(panel).toHaveTextContent('1.40×');
    expect(panel).toHaveTextContent('Not read: no completed bars');
  });
  it('NEGATIVE: never more than 20 names, from either layout', async () => {
    scan.rows = Array.from({ length: 45 }, (_, i) => ({ ...clone(FX.scan.rows[0]), symbol: `AAB${String(i).padStart(2, '0')}` }));
    await open();
    await click(button('Intraday check, 20 names'));
    expect(asked.at(-1)!.body.symbols).toHaveLength(20);
    await click(button('Grid'));
    await click(button('Intraday check, 9 names'));
    expect(asked.at(-1)!.body.symbols).toHaveLength(9);
  });
  it('a frame that could not be read is unknown; one that was read and is in no state says no state', async () => {
    intraday = { ...FX.intraday, rows: [{ ...FX.intraday.rows[0], frame_1m: 'unknown', frame_5m: null }] };
    await open();
    await click(button('Intraday check, 5 names'));
    const cells = [...screen.getByTestId('lkm-intraday').querySelectorAll('tbody td')].map((c) => c.textContent);
    expect(cells.slice(1, 3)).toEqual(['unknown', 'no state']);
    expect(screen.getByTestId('lkm-intraday').querySelector('.lkm-chip')).toBeNull();      // neither is a state
  });
  it('NEGATIVE: it is not repeated on a timer', async () => {
    vi.useFakeTimers();
    await open();
    await click(button('Intraday check, 5 names'));
    await act(async () => { await vi.advanceTimersByTimeAsync(600000); });
    expect(asked.filter((a) => a.path === '/intraday')).toHaveLength(1);
  });
});

describe('folds', () => {
  it('the shadow log is asked for when opened', async () => {
    await open();
    expect(asked.some((a) => a.path.startsWith('/events'))).toBe(false);
    await click(screen.getByTestId('lkm-events'));
    expect(asked.at(-1)).toMatchObject({ method: 'GET', path: '/events?limit=100' });
    expect(screen.getAllByRole('row')).toHaveLength(4 + 3);          // the slopes table and the log
  });
  it('the rules are closed at first, and say what this is', async () => {
    await open();
    expect(text()).not.toContain('Research only, not A+');
    await click(screen.getByTestId('lkm-rules'));
    expect(text()).toContain('Research only, not A+, no measured edge.');
    expect(screen.getByTestId('lkm-tau')).toHaveTextContent('0.33 ranges (invented cut point)');
  });
});

describe('Study cases', () => {
  const study_ = async () => { await open(); await click(button('Study cases')); };
  it('failures first, side by side; the chart stops at the signal date', async () => {
    await study_();
    expect(screen.getAllByTestId(/^lkm-bucket-/).map((b) => b.querySelector('h3')!.textContent)).toEqual(['Worst', 'Best', 'Random']);
    expect(shownSymbol()).toBe('BBB1');
    expect(asked.at(-1)!.path).toBe('/study/chart/BBB1?signal_date=2037-03-04&variant=ND');
    expect(screen.getByTestId('lkm-chart')).toHaveAttribute('data-bars', '252');
    expect(screen.getByTestId('lkm-hover')).toHaveTextContent('2037-03-04');
  });
  it('each case is drawn in the variant of its arm; an arm of no variant leaves it to the server', async () => {
    study = clone(FX.study); study.cases[2].arm = 'PT_bull_conf';
    await study_();
    await click(button('Show the BBB2 case of 2037-04-08'));
    expect(asked.at(-1)!.path).toBe('/study/chart/BBB2?signal_date=2037-04-08&variant=S');
    await click(button('Show the BBB3 case of 2037-05-13'));
    expect(asked.at(-1)!.path).toBe('/study/chart/BBB3?signal_date=2037-05-13');
  });
  it('says once how many can be drawn; the ones that cannot are last in their bucket and muted', async () => {
    await study_();
    expect(screen.getByTestId('lkm-stored')).toHaveTextContent('5 of 6 can be drawn; older ones have no stored bars');
    const random = screen.getByTestId('lkm-bucket-random');
    expect([...random.querySelectorAll('.lkm-case')].map((c) => [c.querySelector('b')!.textContent, c.classList.contains('lkm-case--off')])).toEqual([['BBB6', false], ['BBB5', true]]);
    expect(document.querySelectorAll('.lkm-case--off')).toHaveLength(1);
    expect(button('Show the BBB5 case of 2037-07-15, no stored bars')).toBeEnabled();
  });
  it('NEGATIVE: with the store down it says unknown and mutes nothing', async () => {
    study = clone(FX.study); for (const c of study.cases) c.stored = null;
    await study_();
    expect(screen.getByTestId('lkm-stored')).toHaveTextContent('How many of 6 can be drawn is unknown');
    expect(document.querySelectorAll('.lkm-case--off')).toHaveLength(0);
  });
  it('the signal date has its word; All marks adds the others without one', async () => {
    await study_();
    const svg = () => screen.getByTestId('lkm-chart');
    const words = () => [...svg().querySelectorAll('.pc-ma-cross text')].map((t) => t.textContent);
    expect([words(), svg().querySelectorAll('.pc-ma-cross-faint').length]).toEqual([['Signal'], 0]);
    await click(button('All marks'));
    expect([words(), svg().querySelectorAll('.pc-ma-cross-faint').length]).toEqual([['Signal'], 5]);
  });
  it('the price note is in a closed fold', async () => {
    await study_();
    expect(text()).not.toContain('a later split moves the candles');
    await click(screen.getByTestId('lkm-case-prices'));
    expect(text()).toContain('Prices as printed then; a later split moves the candles');
  });
  it('the measured file: a closed fold with its own top-level numbers and words, and nothing else of it', async () => {
    study = { ...clone(FX.study), measured: { invented_name: 'invented word', invented_count: 7, zero: 0, none: null, flag: true, cells: [{ hidden: 1 }], lines: { a: 'nested' } } };
    await study_();
    expect(text()).not.toContain('invented word');
    await click(screen.getByTestId('lkm-measured'));
    const dl = screen.getByTestId('lkm-measured-list');
    expect([...dl.querySelectorAll('dt')].map((t) => [t.textContent, t.nextSibling!.textContent])).toEqual([['invented_name', 'invented word'], ['invented_count', '7'], ['zero', '0']]);
    study = { ...study, cases: [] };
    cleanup(); await study_();
    expect(text()).toContain('The study has no cases.');
    expect(screen.getByTestId('lkm-measured')).toBeInTheDocument();
  });
  it.each([[null], [[1, 2]], [{ cells: [] }]])('NEGATIVE: %j measured has no fold', async (measured) => {
    study = { ...clone(FX.study), measured };
    await study_();
    expect(screen.queryByTestId('lkm-measured')).toBeNull();
  });
  it('NEGATIVE: before Reveal no result, exit or fill is on the page', async () => {
    await study_();
    expect(screen.queryByTestId('lkm-result')).toBeNull();
    for (const w of ['Result', '-1.31', '18.70', 'ENTRY', FX.study.cases[0].exit_date]) expect(text()).not.toContain(w);
  });
  it('Reveal shows the next 20 bars and the result in R; the next case starts hidden', async () => {
    await study_();
    await click(screen.getByTestId('lkm-reveal'));
    expect(screen.getByTestId('lkm-chart')).toHaveAttribute('data-bars', '272');
    expect(screen.getByTestId('lkm-result')).toHaveTextContent('Result -1.31 R after costs.');
    expect(screen.getByTestId('lkm-hover')).toHaveTextContent(`${price(studyChart.curves_after.ema9[19])} / ${price(studyChart.curves_after.ema21[19])}`);
    fireEvent.keyDown(window, { key: 'ArrowDown' }); await flush();
    expect(shownSymbol()).toBe('BBB2');
    expect(screen.queryByTestId('lkm-result')).toBeNull();
    expect(screen.getByTestId('lkm-chart')).toHaveAttribute('data-bars', '252');
  });
  it('NEGATIVE: no study yet, and bars not stored', async () => {
    study = FX.study_missing;
    await study_();
    expect(screen.getByTestId('lkm-study-none')).toHaveTextContent('Study not copied yet');
    cleanup();
    study = FX.study; studyChart = FX.study_chart_unavailable;
    await study_();
    expect(text()).toContain('No chart: bars not stored.');
    expect(screen.getByTestId('lkm-reveal')).toBeDisabled();
  });
});

describe('the live view never shows an outcome', () => {
  it('even when the server sends later bars and a result with a live chart or row', async () => {
    scan.rows[0] = { ...scan.rows[0], r_net: 9.99, exit: 77.77 };
    const real = globalThis.fetch;
    vi.stubGlobal('fetch', vi.fn(async (u: string, o?: RequestInit) => {
      const r = await real(u, o) as Any;
      return String(u).includes('/chart/') ? { ...r, json: async () => ({ ...(await r.json()), after: FX.study_chart.after }) } : r;
    }));
    await open();
    expect(screen.getByTestId('lkm-chart')).toHaveAttribute('data-bars', '252');
    expect(screen.queryByTestId('lkm-reveal')).toBeNull();
    for (const w of ['Reveal', 'Result', '9.99', '77.77', 'After the signal']) expect(text()).not.toContain(w);
    await click(button('Grid'));
    for (const w of ['Reveal', 'Result', '9.99', '77.77']) expect(text()).not.toContain(w);
  });
});
