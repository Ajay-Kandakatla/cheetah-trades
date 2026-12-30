/* "Ajay's Watch List" on 👀 Watch List (2026-12-29, watch_mine spec §3.3). The real store and the real reads run against a
 * routed fetch; only `removeMineOnly` is a mock. Names and dates are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const sw = vi.hoisted(() => ({ plus: true, remove: vi.fn() }));
vi.mock('../lib/ggWatchList', async (orig) => ({ ...(await orig<typeof import('../lib/ggWatchList')>()), removeMineOnly: sw.remove }));
vi.mock('../lib/cwMine', async (orig) => {
  const real = await orig<typeof import('../lib/cwMine')>();
  return { ...real, get CW_PLUS_ON() { return sw.plus; } };
});
import { CommonWatchMine, CwPlus } from './CommonWatchMine';
import { CW_TIMEOUT_MS } from '../lib/commonWatch';
import { CW_MINE_OPEN_KEY, CW_MINE_PATH, CW_MINE_TITLE, CW_MINE_WORDS } from '../lib/cwMine';
import { GGW_LIST_PATH, loadGgwList, resetGgwList } from '../lib/ggWatchList';

const AT = '2026-12-29T14:10:00-05:00';
const WORDS = {
  empty: 'No names yet. ➕ Watch on a ticker chart or a Gajjala board adds one here.', remove_label: '✕', remove_title: 'Remove {sym} from your watch list',
  chart_label: 'Chart', info: ['line one', 'line two'],
};
const mineOf = (...rows: [string, string | null][]) => ({
  state: 'ok', title: CW_MINE_TITLE, count: rows.length, max: 18, rows: rows.map(([symbol, added_at]) => ({ symbol, added_at })), words: WORDS,
});
const listOf = (symbols: string[], full = false) => ({
  state: 'ok', symbols, max: 18, full, full_text: full ? 'Your list is full: the next ➕ replaces the oldest.' : null,
  labels: { add: '➕ Watch', remove: '➖ Watch', add_title: 'Add {sym}', remove_title: 'Take {sym} off' },
});

type Reply = { ok: boolean; status: number; json: () => Promise<unknown> };
const reply = (body: unknown, status = 200): Reply => ({ ok: status < 400, status, json: async () => body });
/** Each request waits here until the test answers it. */
type Ask = { url: string; init: RequestInit; answer: (r: Reply) => Promise<void>; fail: () => Promise<void> };
let asks: Ask[] = [];
const of = (path: string) => asks.filter((a) => a.url.endsWith(path));
const last = (path: string) => of(path)[of(path).length - 1];
const flush = () => act(async () => { for (let i = 0; i < 8; i += 1) await Promise.resolve(); });

let store: Map<string, string>;
beforeEach(() => {
  asks = [];
  store = new Map();
  sw.plus = true;
  sw.remove.mockReset();
  resetGgwList();
  vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => { store.set(k, v); }, removeItem: (k: string) => { store.delete(k); } });
  vi.stubGlobal('fetch', vi.fn((url: string, init: RequestInit) => new Promise<Reply>((yes, no) => {
    asks.push({ url, init, answer: async (r) => { yes(r); await flush(); }, fail: async () => { no(new Error('net')); await flush(); } });
  })));
});
afterEach(() => { cleanup(); resetGgwList(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const chart = vi.fn((sym: string, stamp: string) => <i data-testid={`chart-${sym}`}>{stamp}</i>);
const ui = (p: { onSettled?: () => void; tick?: string } = {}) => (
  <MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><div className="cw-board">
    <CommonWatchMine tick={p.tick ?? 't1'} renderChart={chart} onSettled={p.onSettled} />
  </div></MemoryRouter>
);
const order = () => screen.queryAllByTestId(/^cw-mine-row-/).map((e) => e.getAttribute('data-testid')!.replace('cw-mine-row-', ''));
const lines = () => [...screen.getByTestId('cw-mine').querySelectorAll('.cw-body p')].map((p) => p.textContent);
/** Both first reads answered. */
async function settled(mine: Reply, list: Reply, p: Parameters<typeof ui>[0] = {}) {
  const r = render(ui(p));
  await flush();
  await last(CW_MINE_PATH).answer(mine);
  await last(GGW_LIST_PATH).answer(list);
  return r;
}
const THREE = mineOf(['CCC', AT], ['AAA', '2026-12-28T10:00:00-05:00'], ['BBB', null]);

beforeEach(() => { chart.mockClear(); });

describe('the first paint and the two reads', () => {
  it('the header is there before any answer, open, and both reads start on mount', async () => {
    render(ui());
    const head = screen.getByTestId('cw-mine-toggle');
    expect(head.textContent).toBe(`▾ ${CW_MINE_TITLE}`);
    expect(head).toHaveAttribute('aria-expanded', 'true');
    await flush();
    expect(asks.map((a) => a.url.replace(/^.*(?=\/chart-maps)/, '')).sort()).toEqual([CW_MINE_PATH, GGW_LIST_PATH].sort());
    expect(of(CW_MINE_PATH)[0].init).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect(of(CW_MINE_PATH)[0].init.method).toBeUndefined();
  });

  for (const first of ['mine', 'list'] as const) {
    it(`NEGATIVE: ${first} first: no row and only the loading line until the other answers; never the store's order`, async () => {
      const seen: string[] = [];
      render(ui());
      const eye = new MutationObserver(() => { seen.push(order().join()); });
      eye.observe(screen.getByTestId('cw-mine'), { childList: true, subtree: true });
      await flush();
      const go = { mine: () => last(CW_MINE_PATH).answer(reply(THREE)), list: () => last(GGW_LIST_PATH).answer(reply(listOf(['BBB', 'AAA', 'CCC']))) };
      await go[first]();
      expect(order()).toEqual([]);
      expect(lines()).toEqual([CW_MINE_WORDS.loading]);
      expect(screen.queryByTestId('cw-mine-count')).toBeNull();
      await go[first === 'mine' ? 'list' : 'mine']();
      expect(order()).toEqual(['CCC', 'AAA', 'BBB']);
      expect(new Set(seen.filter(Boolean))).toEqual(new Set(['CCC,AAA,BBB']));
      eye.disconnect();
      expect(screen.getByTestId('cw-mine-count')).toHaveTextContent('3 of 18');
      expect(of(CW_MINE_PATH)).toHaveLength(1);               // the list landing is no change: the order is not asked twice
    });
  }

  it('onSettled fires once, and not before', async () => {
    const done = vi.fn();
    render(ui({ onSettled: done }));
    await flush();
    await last(CW_MINE_PATH).answer(reply(THREE));
    expect(done).not.toHaveBeenCalled();
    await last(GGW_LIST_PATH).answer(reply(listOf(['BBB', 'AAA', 'CCC'])));
    expect(done).toHaveBeenCalledTimes(1);
    await act(async () => { void loadGgwList(true); });
    await last(GGW_LIST_PATH).answer(reply(listOf(['AAA'])));
    await last(CW_MINE_PATH).answer(reply(mineOf(['AAA', AT])));
    expect(done).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: the list never settles: failed after the timeout, said once, onSettled still fires', async () => {
    vi.useFakeTimers();
    const done = vi.fn();
    render(ui({ onSettled: done }));
    await flush();
    await last(CW_MINE_PATH).answer(reply(THREE));
    await act(async () => { vi.advanceTimersByTime(CW_TIMEOUT_MS - 1); });
    expect(lines()).toEqual([CW_MINE_WORDS.loading]);
    expect(done).not.toHaveBeenCalled();
    await act(async () => { vi.advanceTimersByTime(1); });
    expect(lines()[0]).toBe(CW_MINE_WORDS.readFailed);
    expect(order()).toEqual([]);
    expect(done).toHaveBeenCalledTimes(1);
    await last(GGW_LIST_PATH).answer(reply(listOf(['AAA', 'BBB', 'CCC'])));      // it came after all: the rows, not "loading"
    expect(order()).toEqual(['CCC', 'AAA', 'BBB']);
    expect(done).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: its own read never answers: failed after the timeout, with the names of the store', async () => {
    vi.useFakeTimers();
    render(ui());
    await flush();
    await last(GGW_LIST_PATH).answer(reply(listOf(['AAA', 'BBB'])));
    expect(order()).toEqual([]);
    await act(async () => { vi.advanceTimersByTime(CW_TIMEOUT_MS); });
    expect(screen.getByText(CW_MINE_WORDS.readFailed)).toHaveAttribute('role', 'status');
    expect(order()).toEqual(['BBB', 'AAA']);
    expect(of(CW_MINE_PATH)[0].init.signal!.aborted).toBe(true);
  });
});

describe('a read that failed', () => {
  for (const [name, bad] of [['HTTP 500', reply({}, 500)], ['state error', reply({ state: 'error', reason: 'X' })], ['owner only', reply({ state: 'owner_only' })]] as const) {
    it(`NEGATIVE: ${name}: says so, and still lists the names of the store, undated, with ✕ and Chart`, async () => {
      await settled(bad, reply(listOf(['AAA', 'BBB'])));
      expect(lines()).toEqual([CW_MINE_WORDS.readFailed]);
      expect(order()).toEqual(['BBB', 'AAA']);
      expect(screen.getByTestId('cw-mine').textContent).not.toMatch(/added/);
      expect(screen.queryByTestId('cw-mine-count')).toBeNull();
      expect(screen.queryByTestId('cw-mine-empty')).toBeNull();
      expect(screen.queryByTestId('cw-mine-info')).toBeNull();
      expect(screen.getByTestId('cw-mine-open-AAA')).toHaveTextContent('Chart');
      const x = screen.getByTestId('cw-mine-remove-AAA');
      expect([x.textContent, x.getAttribute('aria-label')]).toEqual(['✕', 'Take AAA off your list only']);
    });
  }
  it('NEGATIVE: a network error reads the same', async () => {
    render(ui());
    await flush();
    await last(CW_MINE_PATH).fail();
    await last(GGW_LIST_PATH).answer(reply(listOf(['AAA'])));
    expect([lines(), order()]).toEqual([[CW_MINE_WORDS.readFailed], ['AAA']]);
  });
  it('NEGATIVE: the list is hidden: the section stays, says so, and draws no row', async () => {
    await settled(reply(THREE), reply({ state: 'owner_only' }));
    expect(screen.getByTestId('cw-mine-toggle')).toHaveTextContent(CW_MINE_TITLE);
    expect(lines()[0]).toBe(CW_MINE_WORDS.readFailed);
    expect(order()).toEqual([]);
  });
  it('NEGATIVE: a later read that fails keeps the last good order and dates', async () => {
    await settled(reply(THREE), reply(listOf(['BBB', 'AAA', 'CCC'])));
    await act(async () => { void loadGgwList(true); });
    await last(GGW_LIST_PATH).answer(reply(listOf(['BBB', 'AAA', 'CCC', 'NEW'])));
    await last(CW_MINE_PATH).answer(reply({}, 500));
    expect(order()).toEqual(['NEW', 'CCC', 'AAA', 'BBB']);
    expect(screen.queryByText(CW_MINE_WORDS.readFailed)).toBeNull();
    expect(screen.queryByText(CW_MINE_WORDS.loading)).toBeNull();
  });
});

describe('the rows', () => {
  it('a name added through the store is on top at once; its date comes with the next answer', async () => {
    await settled(reply(THREE), reply(listOf(['BBB', 'AAA', 'CCC'])));
    await act(async () => { void loadGgwList(true); });
    await last(GGW_LIST_PATH).answer(reply(listOf(['BBB', 'AAA', 'CCC', 'NEW'])));
    expect(order()).toEqual(['NEW', 'CCC', 'AAA', 'BBB']);
    expect(screen.getByTestId('cw-mine-row-NEW')).not.toHaveTextContent('added');
    expect(of(CW_MINE_PATH)).toHaveLength(2);
    expect(asks.filter((a) => a.url.endsWith('/chart-maps/common-watch'))).toEqual([]);
    await last(CW_MINE_PATH).answer(reply(mineOf(['NEW', '2026-12-29T15:00:00-05:00'], ['CCC', AT], ['AAA', AT], ['BBB', null])));
    expect(order()).toEqual(['NEW', 'CCC', 'AAA', 'BBB']);
    expect(screen.getByTestId('cw-mine-row-NEW')).toHaveTextContent('added 12-29 15:00 ET');
  });
  it('NEGATIVE: an older answer that lands late never replaces the newer one', async () => {
    render(ui());
    await flush();
    await last(GGW_LIST_PATH).answer(reply(listOf(['AAA'])));
    await act(async () => { void loadGgwList(true); });
    await last(GGW_LIST_PATH).answer(reply(listOf(['AAA', 'BBB'])));
    const [old, now] = of(CW_MINE_PATH);
    await now.answer(reply(mineOf(['BBB', AT], ['AAA', AT])));
    await old.answer(reply(mineOf(['AAA', null])));
    expect(order()).toEqual(['BBB', 'AAA']);
    expect(screen.getByTestId('cw-mine-row-AAA')).toHaveTextContent('added');
  });
  it('the ticker is a link, Chart and ✕ are buttons of their own; NEGATIVE: none sits inside another', async () => {
    await settled(reply(THREE), reply(listOf(['BBB', 'AAA', 'CCC'])));
    const row = screen.getByTestId('cw-mine-row-CCC');
    expect(within(row).getByRole('link').getAttribute('href')).toMatch(/^\/sepa\/CCC/);
    expect(within(row).getAllByRole('button').map((b) => b.getAttribute('aria-label'))).toEqual(['CCC chart', 'Take CCC off your list only']);
    expect(row.querySelector(':is(a, button) :is(a, button)')).toBeNull();
    expect(screen.getByTestId('cw-mine').querySelector(':is(a, button) :is(a, button)')).toBeNull();
    expect(row).toHaveTextContent('added 12-29 14:10 ET');
    expect(screen.getByTestId('cw-mine-row-BBB')).not.toHaveTextContent('added');      // no date: nothing printed
  });
  it('the chart is asked for only after a tap, follows the tick, and goes with a second tap', async () => {
    const r = await settled(reply(THREE), reply(listOf(['BBB', 'AAA', 'CCC'])));
    expect(chart).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId('cw-mine-open-AAA'));
    expect(new Set(chart.mock.calls.map((c) => c.join()))).toEqual(new Set(['AAA,t1']));
    expect(screen.getByTestId('cw-mine-open-AAA')).toHaveAttribute('aria-expanded', 'true');
    r.rerender(ui({ tick: 't2' }));
    expect(screen.getByTestId('chart-AAA')).toHaveTextContent('t2');
    fireEvent.click(screen.getByTestId('cw-mine-open-AAA'));
    expect(screen.queryByTestId('chart-AAA')).toBeNull();
  });
  it('an empty list prints the one served line', async () => {
    await settled(reply(mineOf()), reply(listOf([])));
    expect(screen.getByTestId('cw-mine-empty')).toHaveTextContent(WORDS.empty);
    expect(lines()).toEqual([WORDS.empty]);
    expect(screen.getByTestId('cw-mine-count')).toHaveTextContent('0 of 18');
  });
  it('NEGATIVE: at 18 names the served cap line shows and no control is disabled', async () => {
    const names = Array.from({ length: 18 }, (_, i) => `N${String.fromCharCode(65 + i)}`);
    await settled(reply(mineOf(...names.map((n): [string, null] => [n, null]))), reply(listOf(names, true)));
    expect(screen.getByTestId('cw-mine-full')).toHaveTextContent('Your list is full: the next ➕ replaces the oldest.');
    expect(screen.getByTestId('cw-mine-count')).toHaveTextContent('18 of 18');
    expect(within(screen.getByTestId('cw-mine')).getAllByRole('button').filter((b) => (b as HTMLButtonElement).disabled)).toEqual([]);
    render(<CwPlus symbol="ZZZ" />);
    expect(screen.getByTestId('ggw-card-btn-ZZZ')).toBeEnabled();
  });
  it('the ⓘ is closed and holds the served lines', async () => {
    await settled(reply(THREE), reply(listOf(['AAA'])));
    expect(screen.queryByText('line one')).toBeNull();
    fireEvent.click(within(screen.getByTestId('cw-mine-info')).getByRole('button'));
    expect(lines()).toEqual(['line one', 'line two']);
  });
});

describe('✕', () => {
  const answerer = () => { let yes!: (a: unknown) => void; sw.remove.mockReturnValue(new Promise((r) => { yes = r; })); return (a: unknown) => act(async () => { yes(a); }); };

  it('NEGATIVE: the row stays until the store drops the name', async () => {
    await settled(reply(THREE), reply(listOf(['BBB', 'AAA', 'CCC'])));
    const answer = answerer();
    fireEvent.click(screen.getByTestId('cw-mine-remove-AAA'));
    await flush();
    expect(sw.remove.mock.calls).toEqual([['AAA']]);
    expect(order()).toEqual(['CCC', 'AAA', 'BBB']);
    await answer({ ok: true, state: 'removed', text: 'AAA removed.' });
    expect(order()).toEqual(['CCC', 'AAA', 'BBB']);             // the store has not said so yet
    expect(screen.queryByTestId('cw-mine-msg-AAA')).toBeNull();
    await act(async () => { void loadGgwList(true); });
    await last(GGW_LIST_PATH).answer(reply(listOf(['BBB', 'CCC'])));
    expect(order()).toEqual(['CCC', 'BBB']);
    expect(screen.getByTestId('cw-mine-count')).toHaveTextContent('2 of 18');
  });
  for (const text of ['The list could not be written.', 'The removal was not confirmed. Try again.']) {
    it(`NEGATIVE: it fails: the row stays and says "${text}" until the next tap`, async () => {
      await settled(reply(THREE), reply(listOf(['BBB', 'AAA', 'CCC'])));
      const answer = answerer();
      fireEvent.click(screen.getByTestId('cw-mine-remove-AAA'));
      await answer({ ok: false, state: null, text });
      const row = screen.getByTestId('cw-mine-row-AAA');
      expect(within(row).getByTestId('cw-mine-msg-AAA')).toHaveTextContent(text);
      expect(screen.getByTestId('cw-mine-msg-AAA')).toHaveAttribute('role', 'status');
      expect(screen.queryByTestId('cw-mine-msg-CCC')).toBeNull();
      answerer();
      fireEvent.click(screen.getByTestId('cw-mine-remove-AAA'));
      expect(screen.queryByTestId('cw-mine-msg-AAA')).toBeNull();
    });
  }
  it('NEGATIVE: an answer with no words prints nothing', async () => {
    await settled(reply(THREE), reply(listOf(['AAA'])));
    const answer = answerer();
    fireEvent.click(screen.getByTestId('cw-mine-remove-AAA'));
    await answer({ ok: false, state: null, text: null });
    expect(screen.queryByTestId('cw-mine-msg-AAA')).toBeNull();
  });
});

describe('open or closed', () => {
  it('his choice survives a remount; NEGATIVE: a closed section draws no row, and still settles', async () => {
    await settled(reply(THREE), reply(listOf(['AAA'])));
    fireEvent.click(screen.getByTestId('cw-mine-toggle'));
    expect([order(), store.get(CW_MINE_OPEN_KEY)]).toEqual([[], '0']);
    cleanup();
    resetGgwList();
    const done = vi.fn();
    await settled(reply(THREE), reply(listOf(['AAA'])), { onSettled: done });
    expect(screen.getByTestId('cw-mine-toggle')).toHaveAttribute('aria-expanded', 'false');
    expect(order()).toEqual([]);
    expect(done).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByTestId('cw-mine-toggle'));
    expect(order()).toEqual(['AAA']);
    expect(store.get(CW_MINE_OPEN_KEY)).not.toBe('0');
  });
});

describe('CwPlus', () => {
  it('is the ➕ every card has; NEGATIVE: switched off it draws nothing and the ✕ stays', async () => {
    await settled(reply(THREE), reply(listOf(['AAA'])));
    const { unmount } = render(<CwPlus symbol="ZZZ" />);
    expect(screen.getByTestId('ggw-card-btn-ZZZ')).toHaveTextContent('➕ Watch');
    unmount();
    sw.plus = false;
    const { container } = render(<CwPlus symbol="ZZZ" />);
    expect(container.innerHTML).toBe('');
    expect(screen.getByTestId('cw-mine-remove-AAA')).toBeInTheDocument();
  });
});

describe('the files', () => {
  const file = async (rel: string): Promise<string> => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));   // eslint-disable-line @typescript-eslint/no-explicit-any
    return (mod?.default || mod).readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/src/${rel}`, 'utf8');   // eslint-disable-line @typescript-eslint/no-explicit-any
  };
  it('430 px: both row controls and the header are 40 px taps; NEGATIVE: no fixed width, and the row may wrap', async () => {
    const css = (await file('styles/commonWatchMine.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    const phone = css.slice(css.indexOf('@media (max-width: 640px)')).replace(/^[^{]*\{/, '');
    const tall = [...phone.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((m) => /min-height: 40px/.test(m[2])).map((m) => m[1].trim()).join(',');
    await settled(reply(THREE), reply(listOf(['BBB', 'AAA', 'CCC'])));
    const taps = [...screen.getByTestId('cw-mine').querySelectorAll('button')];
    expect(taps.length).toBe(8);                               // the header, two on each of three rows, the ⓘ
    for (const b of taps) expect(b.matches(tall), b.outerHTML.slice(0, 160)).toBe(true);
    for (const a of screen.getByTestId('cw-mine').querySelectorAll('a')) expect(a.matches('a.tk-link.sym-link--tap')).toBe(true);
    expect(css).not.toMatch(/(^|[\s;{])(width|max-width|flex-basis):\s*\d/m);
    expect(css).toMatch(/\.cw-mine-tools \{[^}]*flex-wrap: wrap/);
  });
  it('NEGATIVE: no bare ticker, no write of its own, no stream, no toggle, one ➕ button', async () => {
    const all = (await Promise.all(['components/CommonWatchMine.tsx', 'hooks/useCwMine.ts', 'lib/cwMine.ts'].map(file)));
    for (const src of all) {
      expect(src).not.toMatch(/method:|sendBeacon|EventSource|WebSocket|toggleGgw|['"`]ggw\./);
      expect(src).not.toMatch(new RegExp('bou' + 'nc', 'i'));
    }
    expect(all[0]).not.toMatch(/<b[^>]*>\{(?:sym|symbol|r\.symbol|row\.symbol)\}<\/b>/);
    expect(all[0].split('<GgWatchButton')).toHaveLength(2);
  });
});
