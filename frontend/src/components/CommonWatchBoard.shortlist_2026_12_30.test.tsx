/* 📋 The Daily Shortlist on the 👀 Watch List (2026-12-30): where it stands, how often it asks, and what it must not disturb. Ajay:
 * "Daily Shortlist at top of Common Watch, non-evicting" · "Keep Ajay 18/18 personal slots untouched." The board, his list and
 * the section are the real ones; only the API (the shared test world) and the charts are stand-ins. Negative cases marked N. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import shortlist from '../test/fixtures/daily_shortlist.json';
import { answer } from '../test/tickerTabsWorld';

vi.mock('./CommonWatchChart', () => ({ CommonWatchChart: () => <div /> }));
vi.mock('./CommonWatchRich', () => ({ CommonWatchRich: ({ own }: any) => <>{own}</>, CwRichProvider: ({ children }: any) => <>{children}</> }));   // eslint-disable-line @typescript-eslint/no-explicit-any
import { CommonWatchGate } from './CommonWatchGate';
import { DS_OPEN_KEY, DS_PATH } from '../lib/dailyShortlist';
import { resetGgwList } from '../lib/ggWatchList';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const BOARD = '/chart-maps/common-watch', LIST = '/chart-maps/gajjala-watch/symbols';
const EIGHTEEN = Array.from({ length: 18 }, (_, i) => `Q${String.fromCharCode(65 + i)}`);
const clone = (x: unknown): Any => JSON.parse(JSON.stringify(x));

let board: Any;
let asked: string[];
let ds: () => Promise<unknown>;                                // what the shortlist's address answers
let kept: Map<string, string>;
const ok = (body: unknown) => async () => ({ ok: true, status: 200, json: async () => clone(body), text: async () => '' });

function other(path: string, url: string): unknown {
  if (path === BOARD) return board;
  if (path === `${BOARD}/mine`) {
    return { state: 'ok', title: "Ajay's Watch List", count: 18, max: 18, rows: EIGHTEEN.map((symbol) => ({ symbol, added_at: null })),
      words: { empty: 'e', remove_label: '✕', remove_title: 'Remove {sym}', chart_label: 'Chart', info: ['line'] } };
  }
  if (path === LIST) return { state: 'ok', symbols: EIGHTEEN, max: 18, full: true, full_text: 'full', labels: { add: 'a', remove: 'r', add_title: 'a {sym}', remove_title: 'r {sym}' } };
  return answer(url, { luk: {}, bnf: {} });
}

beforeEach(() => {
  board = answer(BOARD, { luk: {}, bnf: {} });
  const long = clone(board.blocks[1]);                         // the third subview, as the server sends it since Long Term was added
  board.blocks.push({ ...long, key: 'long_term', title: 'Long Term', sources: [{ ...long.sources[1], key: 'long_term', name: 'Long Term', playbook: 'long_term' }] });
  asked = [];
  ds = ok(shortlist.served);
  kept = new Map();
  resetGgwList();
  vi.useFakeTimers();
  vi.setSystemTime(Date.parse('2026-12-28T11:02:10-05:00'));
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); },
  });
  vi.stubGlobal('fetch', vi.fn(async (u: string, init?: RequestInit) => {
    const url = new URL(String(u), 'http://x');
    asked.push(`${init?.method ?? 'GET'} ${url.pathname}${url.search}`);
    return url.pathname === DS_PATH ? ds() : ok(other(url.pathname, url.href))();
  }));
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => { cleanup(); resetGgwList(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const flush = async (ms = 0) => { for (let i = 0; i < 4; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(i ? 0 : ms); }); };
async function open(q = '') {
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=gajjala_watch${q}`]}><CommonWatchGate legacy={<i data-testid="old-board" />} /></MemoryRouter>);
  await flush();
  return r;
}
const id = (t: string) => screen.getByTestId(t);
const tablist = () => within(id('cw-board')).getByRole('tablist');
const reads = () => asked.filter((a) => a.includes(DS_PATH));
const scrolls = () => (Element.prototype.scrollIntoView as Any).mock.contexts.map((e: Element) => e.id);
const his = () => within(id('cw-mine')).queryAllByTestId(/^cw-mine-row-/).map((e) => e.dataset.testid!.replace('cw-mine-row-', ''));

describe('where it stands', () => {
  it('directly above the tabs, once, the same in all three subviews, with one read in all', async () => {
    await open();
    const first = id('ds-section');
    for (const k of ['intraday', 'swing', 'long_term', 'intraday']) {
      fireEvent.click(id(`cw-tab-${k}`));
      await flush();
      expect(id(`cw-tab-${k}`).getAttribute('aria-selected')).toBe('true');
      expect(screen.getAllByTestId('ds-section')).toEqual([first]);            // the same element: it was not made again
      expect(id('ds-section').nextElementSibling).toBe(tablist());
      expect(id('ds-section').closest('[role="tabpanel"]')).toBeNull();
    }
    expect(reads()).toEqual([`GET ${DS_PATH}`]);
  });
  it('N: a poll of the board does not read the report again', async () => {
    await open();
    const n = asked.length;
    board.snapshot_id = 'next';
    await flush(30_000);
    expect(asked.length).toBeGreaterThan(n);
    expect(reads()).toHaveLength(1);
  });
  it('the ⓘ fold is still above it; his list and the strategies keep their places under the tabs', async () => {
    await open();
    expect(id('cw-about').nextElementSibling).toBe(id('ds-section'));
    expect(id('cw-strip').nextElementSibling).toBe(id('cw-mine'));
    expect(id('cw-mine').nextElementSibling).toBe(id('cw-source-gajjala'));
  });
});

describe('open or closed', () => {
  const isOpen = () => id('ds-toggle').getAttribute('aria-expanded');
  it('open on a plain visit', async () => {
    await open();
    expect(isOpen()).toBe('true');
    expect(id('ds-row-luk_watch-SAIL')).toBeTruthy();
  });
  it('closed when an alert brought him here, and that is not remembered', async () => {
    const r = await open('&focus=BBBB');
    expect(isOpen()).toBe('false');
    expect(screen.queryByTestId('ds-row-luk_watch-SAIL')).toBeNull();
    expect(kept.has(DS_OPEN_KEY)).toBe(false);
    r.unmount();
    await open();
    expect(isOpen()).toBe('true');
  });
});

describe('what it must not disturb', () => {
  it('N: a report that arrives after the landing moves nothing: only the card is scrolled to, and it keeps the focus', async () => {
    let go = () => {};
    const wait = new Promise<void>((r) => { go = r; });
    ds = async () => { await wait; return ok(shortlist.served)(); };
    await open('&focus=BBBB');
    const before = scrolls();
    expect(before.length).toBeGreaterThan(0);
    expect(new Set(before)).toEqual(new Set(['cw-gajjala-BBBB']));
    go();
    await flush();
    expect(id('ds-when').textContent).toContain(shortlist.served.report.when);
    expect(scrolls()).toEqual(before);
    expect(document.activeElement!.id).toBe('cw-gajjala-BBBB');
  });
  it('N: his 18 names stay as they are, with every fold of the section open and every group read; the page sends no write', async () => {
    await open();
    expect(his()).toEqual(EIGHTEEN);
    for (const b of id('ds-section').querySelectorAll('button[aria-expanded="false"]')) fireEvent.click(b);
    await flush();
    expect(his()).toEqual(EIGHTEEN);
    expect(asked.filter((a) => !a.startsWith('GET '))).toEqual([]);
    expect(id('ds-section').querySelector('[data-testid^="ggw-card-btn-"], [data-testid^="cw-mine-"]')).toBeNull();
  });
  it('N: no name of the report leaks into his list or a strategy, and none of theirs into the report', async () => {
    await open();
    const names = shortlist.served.report.sections.flatMap((s) => s.groups.flatMap((g) => g.rows.map((r) => r.symbol)));
    const drawn = [...id('ds-section').querySelectorAll('[data-testid^="ds-row-"]')].map((e) => e.getAttribute('data-testid')!.split('-').pop());
    expect(drawn).toEqual(names);
    expect(his().filter((s) => names.includes(s))).toEqual([]);
    const cards = screen.queryAllByTestId(/^cw-card-/).map((e) => e.dataset.testid!.split('-').pop()!);
    expect(cards.length).toBeGreaterThan(0);
    expect(cards.filter((s) => names.includes(s))).toEqual([]);
  });
  it.each([
    ['the api is older than the page (404)', async () => ({ ok: false, status: 404, json: async () => ({}), text: async () => '' })],
    ['off', ok({ v: 1, state: 'off' })],
  ])('N: %s: nothing is drawn and the rest of the page is whole', async (_n, a) => {
    ds = a;
    await open();
    expect(screen.queryByTestId('ds-section')).toBeNull();
    expect(id('cw-about').nextElementSibling).toBe(tablist());
    expect(his()).toEqual(EIGHTEEN);
    expect(id('cw-card-gajjala-BBBB')).toBeTruthy();
  });
});
