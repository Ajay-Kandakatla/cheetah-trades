/* 👀 Common Watch: two subviews, one expandable section per strategy (2026-12-26, layout L1-L8). Ajay (relayed 13:18 CT): "I
 * wanna see expandable sections per strategy of course intraday priotiry. May be create two day one for intraday in it and
 * another for Swing tab.." Charts are stubbed: a stub that mounts is a chart that would be asked for. The rows are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, useLocation, useNavigate, useNavigationType } from 'react-router-dom';
import fixture from '../test/fixtures/common_watch.json';

const seen = vi.hoisted(() => ({ charts: [] as string[] }));
vi.mock('./CommonWatchChart', () => ({
  CommonWatchChart: ({ symbol }: { symbol: string }) => { seen.charts.push(symbol); return <div data-testid={`chart-${symbol}`} />; },
}));
/* The 5-min box and his own list have their own files and CommonWatchWire_2026_12_29.test: here a card draws its strategy's chart alone. */
vi.mock('./CommonWatchRich', () => ({ CommonWatchRich: ({ own }: any) => <>{own}</>, CwRichProvider: ({ children }: any) => <>{children}</> }));   // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('./CommonWatchMine', () => ({ CommonWatchMine: () => null, CwPlus: () => null }));
/* 2026-12-30: the Daily Shortlist above the tabs has its own files and its own request. */
vi.mock('./DailyShortlist', () => ({ DailyShortlist: () => null }));
import { CommonWatchGate } from './CommonWatchGate';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const S = (r: Any, k: string) => r.blocks.flatMap((b: Any) => b.sources).find((s: Any) => s.key === k);
/** The fixture with Minervini holding five of 27 swing cards (S0…S4) and a sixth sent by mistake. */
const raw = (edit: (r: Any) => void = () => {}): Any => {
  const r = JSON.parse(JSON.stringify(fixture.on));
  const card = S(r, 'gajjala').cards[1];
  S(r, 'minervini').cards = Array.from({ length: 6 }, (_, i) => ({ ...card, playbook: 'swing', symbol: `S${i}`, setup_key: `s${i}`, fresh_until: null }));
  S(r, 'minervini').list_total = 27;
  edit(r);
  return r;
};
/** Minervini's first card made its top pick. */
const swingPick = (r: Any) => {
  const s = S(r, 'minervini');
  Object.assign(s.cards[0], { is_top: true, state: 'armed' });
  s.top = { can_hold: true, setup_key: 's0', symbol: 'S0', reason: null };
};
const noDayPick = (r: Any) => { S(r, 'gajjala').top = { can_hold: true, reason: 'nothing' }; };
const snap = (id: string, edit: (r: Any) => void = () => {}) => raw((r) => { r.snapshot_id = id; edit(r); });

let body: Any;
let kept: Map<string, string>;
let where: string;
let nav: ReturnType<typeof useNavigate>;
let kind: string;
function Where() { where = useLocation().search; nav = useNavigate(); kind = useNavigationType(); return null; }
async function flush(ms = 0) { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); }
async function open(q = '') {
  const r = render(
    <MemoryRouter initialEntries={[`/chart-maps?tab=gajjala_watch${q}`]}><Where /><CommonWatchGate legacy={<div data-testid="old-board" />} /></MemoryRouter>);
  await flush();
  return r;
}
const poll = async (next: Any) => { body = next; await flush(5_000); };
const tab = (k: string) => screen.getByTestId(`cw-tab-${k}`);
const head = (k: string) => screen.getByTestId(`cw-toggle-${k}`);
const pickOf = (k: string) => screen.queryByTestId(`cw-pick-${k}`)?.textContent;
const isOpen = (k: string) => head(k).getAttribute('aria-expanded') === 'true';
const tap = (k: string) => fireEvent.click(head(k));
const scrolls = () => (Element.prototype.scrollIntoView as Any).mock.calls.length;
const store = (get: () => string | null, set: (k: string, v: string) => void) => Object.defineProperty(window, 'localStorage', {
  configurable: true, value: { getItem: get, setItem: set, removeItem: () => {} },
});

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(Date.parse('2026-12-28T11:02:10-05:00'));
  kept = new Map();
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); },
  } });
  seen.charts = [];
  body = raw();
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => body })));
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('Intraday and Swing', () => {
  it('opens on Intraday; Swing is one tap away and lives in the address, replacing it', async () => {
    await open('&per=6');
    expect(screen.getAllByRole('tab').map((t) => [t.textContent, t.getAttribute('aria-selected')])).toEqual([['Intraday', 'true'], ['Swing', 'false']]);
    expect(where).toBe('?tab=gajjala_watch&per=6');
    fireEvent.click(tab('swing'));
    expect(where).toBe('?tab=gajjala_watch&per=6&cw=swing');
    expect(kind).toBe('REPLACE');
    expect(tab('swing').getAttribute('aria-selected')).toBe('true');
    expect(screen.getByTestId('cw-source-minervini')).toBeTruthy();
    expect(screen.queryByTestId('cw-source-gajjala')).toBeNull();
    fireEvent.click(tab('intraday'));
    expect(where).toBe('?tab=gajjala_watch&per=6');
    expect([...kept.keys()]).toEqual([]);                       // never stored: the page always starts on Intraday
  });
  it('arrow keys, Home and End move the choice and the keyboard focus; other keys do nothing', async () => {
    await open();
    const press = (k: string, key: string) => fireEvent.keyDown(tab(k), { key });
    press('intraday', 'ArrowRight');
    expect([where, document.activeElement]).toEqual(['?tab=gajjala_watch&cw=swing', tab('swing')]);
    expect([tab('swing').tabIndex, tab('intraday').tabIndex]).toEqual([0, -1]);
    press('swing', 'ArrowRight');
    expect(where).toBe('?tab=gajjala_watch');
    press('intraday', 'ArrowLeft');
    expect(where).toBe('?tab=gajjala_watch&cw=swing');
    press('swing', 'Home');
    expect(where).toBe('?tab=gajjala_watch');
    press('intraday', 'End');
    press('swing', 'a');
    expect(where).toBe('?tab=gajjala_watch&cw=swing');
  });
  it('each tab names a panel that exists; only the one on screen is shown', async () => {
    await open();
    for (const k of ['intraday', 'swing']) {
      const panel = document.getElementById(tab(k).getAttribute('aria-controls')!)!;
      expect(panel.getAttribute('role')).toBe('tabpanel');
      expect(panel.getAttribute('aria-labelledby')).toBe(tab(k).id);
      expect(panel.hidden).toBe(k === 'swing');
    }
  });
  it('?cw=swing on load opens Swing', async () => {
    await open('&cw=swing');
    expect(screen.getByTestId('cw-source-minervini')).toBeTruthy();
    expect(seen.charts).not.toContain('AAAA');
  });
  it.each(['junk', 'SWING', '', 'intraday'])('NEGATIVE: ?cw=%s is Intraday', async (v) => {
    await open(`&cw=${v}`);
    expect(screen.getByTestId('cw-source-gajjala')).toBeTruthy();
    expect(screen.queryByTestId('cw-source-minervini')).toBeNull();
  });
  it('NEGATIVE: the subview off screen asks for no chart, on load and on a poll', async () => {
    await open();
    await poll(snap('b', swingPick));
    expect(screen.getByTestId('cw-block-swing').childElementCount).toBe(0);
    expect(seen.charts.filter((s) => s.startsWith('S'))).toEqual([]);
    fireEvent.click(tab('swing'));
    expect(seen.charts).toContain('S0');
  });
  it('each strip holds its own strategies only; a pick in the other subview is said on its button', async () => {
    body = raw(swingPick);
    await open();
    const strip = () => screen.getByTestId('cw-strip');
    expect(within(strip()).getAllByTestId(/^cw-slot-/).map((e) => e.dataset.testid)).toEqual(['cw-slot-gajjala', 'cw-slot-luk']);
    expect(screen.getByTestId('cw-list-only').textContent).toBe('List only: Stock Fessor');
    expect([tab('intraday').textContent, tab('swing').textContent]).toEqual(['Intraday', 'Swing · 1 pick']);
    fireEvent.click(tab('swing'));
    expect(within(strip()).getAllByTestId(/^cw-slot-/).map((e) => e.dataset.testid)).toEqual(['cw-slot-minervini']);
    expect(screen.getByTestId('cw-slot-minervini').textContent).toContain('S0');
    expect([tab('intraday').textContent, tab('swing').textContent]).toEqual(['Intraday · 1 pick', 'Swing']);
  });
});

describe('one section per strategy', () => {
  it('a closed header still says status, trade date, read time, coverage and counts; its tab link is not in the button', async () => {
    await open();
    expect(isOpen('luk')).toBe(false);
    const h = head('luk');
    expect(h.tagName).toBe('BUTTON');
    for (const w of ['Luk (shadow)', 'live: pass 11:01 ET', '1 of 1 listed', 'Trade date Monday 12-28', 'read 12-28 11:01 ET', '40 of 370 shortlisted names']) {
      expect(h.textContent).toContain(w);
    }
    expect(screen.getByRole('button', { name: 'Luk (shadow)' })).toBe(h);
    expect(h.querySelector('a')).toBeNull();
    expect(within(screen.getByTestId('cw-source-luk')).getByRole('link').getAttribute('href')).toBe('/chart-maps?tab=luk');
    expect(pickOf('gajjala')).toBe('top pick AAAA');
    expect(h.textContent).not.toContain('top pick');
    expect(pickOf('luk')).toBeUndefined();
    fireEvent.click(tab('swing'));
    expect(screen.getByTestId('cw-counts-minervini').textContent).toBe('5 of 27 listed · 376 in folds');
  });
  it('NEGATIVE: a source nobody read shows no count, and its open section says why', async () => {
    await open();
    expect(screen.queryByTestId('cw-counts-stockfessor')).toBeNull();
    tap('stockfessor');
    const panel = document.getElementById(head('stockfessor').getAttribute('aria-controls')!)!;
    expect(panel.textContent).toBe('No data: its lists have never run');
  });
  it('closed asks for no chart; open does, five at most; closing takes them away', async () => {
    body = raw(noDayPick);
    await open('&cw=swing');
    expect(isOpen('minervini')).toBe(true);                     // no pick here: the first strategy with cards
    expect([...new Set(seen.charts)]).toEqual(['S0', 'S1', 'S2', 'S3', 'S4']);
    tap('minervini');
    expect(screen.queryByTestId('chart-S0')).toBeNull();
    fireEvent.click(tab('intraday'));
    seen.charts = [];
    expect(isOpen('luk')).toBe(false);
    expect(seen.charts).not.toContain('DDDD');
    tap('luk');
    expect(seen.charts).toEqual(['DDDD']);
  });
  it('his choice wins over the default and is remembered under cw.open', async () => {
    const first = await open();
    tap('gajjala');
    tap('luk');
    expect(JSON.parse(kept.get('cw.open')!)).toEqual({ gajjala: false, luk: true });
    first.unmount();
    await open();
    expect([isOpen('gajjala'), isOpen('luk'), isOpen('stockfessor')]).toEqual([false, true, false]);
  });
  it.each(['{', '[true]', 'null', '7', '{"gajjala":"no","luk":1}'])('NEGATIVE: %s in storage is "never tapped"', async (junk) => {
    kept.set('cw.open', junk);
    await open();
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([true, false]);
  });
  it('NEGATIVE: blocked storage: the defaults, and a tap still works for this visit', async () => {
    const no = () => { throw new Error('blocked'); };
    store(no, no);
    await open();
    expect(isOpen('gajjala')).toBe(true);
    tap('gajjala');
    await poll(snap('b'));
    expect(isOpen('gajjala')).toBe(false);
  });
  it('NEGATIVE: a poll never flips a section he tapped, even for a new top pick, and never closes one', async () => {
    body = raw(noDayPick);
    await open();
    expect(isOpen('gajjala')).toBe(true);
    tap('gajjala');
    tap('luk');
    await poll(snap('b'));                                      // Gajjala now holds a pick
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([false, true]);
    expect(pickOf('gajjala')).toBe('top pick AAAA');
    await poll(snap('c', (r) => { noDayPick(r); S(r, 'luk').cards = []; }));
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([false, true]);
  });
  it('a new top pick opens a section he has not touched; the open one stays open', async () => {
    body = raw(noDayPick);
    await open();
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([true, false]);
    const lukPick = (r: Any) => {
      noDayPick(r);
      Object.assign(S(r, 'luk').cards[0], { is_top: true, state: 'armed' });
      S(r, 'luk').top = { can_hold: true, setup_key: S(r, 'luk').cards[0].setup_key };
    };
    await poll(snap('b', lukPick));
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([true, true]);
    expect(kept.has('cw.open')).toBe(false);
    await poll(snap('c', noDayPick));                           // the pick goes: nothing closes under him
    expect(isOpen('luk')).toBe(true);
  });
  it('a new top pick opens its section when nothing under it is open', async () => {
    body = raw((r) => { noDayPick(r); S(r, 'gajjala').cards = []; S(r, 'luk').cards = []; });
    await open();
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([false, false]);
    await poll(snap('b'));
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([true, false]);
  });
  it.each(['the page', 'he'])('NEGATIVE: a new top pick above a section %s opened stays closed and is named; a tap on it opens it', async (who) => {
    const none = (r: Any) => { noDayPick(r); S(r, 'gajjala').cards = []; };
    body = raw((r) => { none(r); if (who === 'he') S(r, 'luk').cards = []; });
    await open();
    if (who === 'he') tap('luk');
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([false, true]);
    await poll(snap('b'));
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([false, true]);
    expect(pickOf('gajjala')).toBe('top pick AAAA');
    fireEvent.click(screen.getByTestId('cw-go-gajjala'));
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([true, true]);
  });
  it('NEGATIVE: page load is not a poll: a remembered open Luk does not keep Gajjala\'s pick closed', async () => {
    kept.set('cw.open', '{"luk":true}');
    await open();
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([true, true]);
  });
  it('Swing after a restart: a later list that arrives first opens nothing; Minervini opens when it lands', async () => {
    const wait = (...keys: string[]) => (r: Any) => { for (const k of keys) Object.assign(S(r, k), { status: 'building', cards: [], list_total: 0 }); };
    const bnf = (r: Any) => Object.assign(S(r, 'bnf'), { status: 'last_session', cards: [{ ...S(r, 'minervini').cards[0], symbol: 'BB', setup_key: 'bb' }], list_total: 1 });
    body = raw(wait('minervini', 'bnf', 'antonacci', 'patterns'));
    await open('&cw=swing');
    await poll(snap('b', (r) => { bnf(r); wait('minervini', 'antonacci', 'patterns')(r); }));
    expect([isOpen('minervini'), isOpen('bnf')]).toEqual([false, false]);
    await poll(snap('c', bnf));
    expect([isOpen('minervini'), isOpen('bnf')]).toEqual([true, false]);
  });
  it('NEGATIVE: history opens as plain text, never A+, never green', async () => {
    body = raw((r) => {
      Object.assign(S(r, 'gajjala'), (fixture.variants as Any).weekend_gajjala);
      S(r, 'gajjala').history.rows[0].state_label = 'A+';
    });
    await open();
    expect(isOpen('gajjala')).toBe(false);
    expect(screen.getByTestId('cw-counts-gajjala').textContent).toBe('0 listed · history 5');
    tap('gajjala');
    const h = screen.getByTestId('cw-history-gajjala');
    fireEvent.click(within(h).getByRole('button'));
    expect(h.textContent).not.toContain('A+');
    expect(screen.getByTestId('cw-source-gajjala').querySelector('[data-state="confirmed"]')).toBeNull();
  });
});

describe('landing on a card', () => {
  it.each([['cards', 'cw-card-gajjala-BBBB'], ['rows', 'cw-row-gajjala-BBBB']])(
    '?focus= from Swing with his section closed, in %s: Intraday, open, scrolled to and focused; his choice is kept', async (view, id) => {
      kept.set('cw.view', view);
      kept.set('cw.open', '{"gajjala":false}');
      await open('&cw=swing&focus=BBBB');
      expect(where).toBe('?tab=gajjala_watch&focus=BBBB');
      expect(isOpen('gajjala')).toBe(true);
      expect(document.activeElement).toBe(screen.getByTestId(id));
      expect(screen.getByTestId(id).dataset.focus).toBe('1');
      expect(scrolls()).toBe(1);
      expect(seen.charts.filter((s) => s.startsWith('S'))).toEqual([]);    // Swing was never drawn on the way
      expect(kept.get('cw.open')).toBe('{"gajjala":false}');
      await poll(snap('b'));
      expect([scrolls(), isOpen('gajjala')]).toEqual([1, true]);           // once per name; the poll closes nothing
    });
  it('an A+ tap while Swing is on screen lands too, and so does the same name tapped again after he moved on', async () => {
    kept.set('cw.open', '{"gajjala":false}');
    await open('&cw=swing');
    for (const n of [1, 2]) {
      await act(async () => { nav('/chart-maps?tab=gajjala_watch&focus=BBBB'); });
      await flush();
      expect(document.activeElement).toBe(screen.getByTestId('cw-card-gajjala-BBBB'));
      expect(scrolls()).toBe(n);
      fireEvent.click(tab('swing'));
      expect(where).toBe('?tab=gajjala_watch&cw=swing');                    // a reload stays on Swing
      expect(screen.getByTestId('cw-source-minervini')).toBeTruthy();
    }
  });
  it('NEGATIVE: the same name tapped again after it left the cards opens the old board', async () => {
    await open('&focus=BBBB');
    fireEvent.click(tab('swing'));
    await poll(snap('b', (r) => { S(r, 'gajjala').cards.pop(); }));
    await act(async () => { nav('/chart-maps?tab=gajjala_watch&focus=BBBB'); });
    await flush();
    expect(screen.getByTestId('old-board')).toBeTruthy();
  });
  it('NEGATIVE: ?focus= on a name with no Gajjala card is the old board, from either subview', async () => {
    await open('&cw=swing&focus=S0');
    expect(screen.getByTestId('old-board')).toBeTruthy();
    expect(screen.queryByTestId('cw-board')).toBeNull();
  });
  it('he can close a section a tap opened', async () => {
    await open('&focus=BBBB');
    tap('gajjala');
    expect(isOpen('gajjala')).toBe(false);
    await poll(snap('b'));
    expect(isOpen('gajjala')).toBe(false);
  });
  it.each([['cards', 'cw-card-minervini-S0'], ['rows', 'cw-row-minervini-S0']])(
    'a top pick tapped in Swing opens the section he had closed, in %s, and keeps his choice', async (view, id) => {
      kept.set('cw.view', view);
      kept.set('cw.open', '{"minervini":false}');
      body = raw(swingPick);
      await open();
      fireEvent.click(tab('swing'));
      expect(isOpen('minervini')).toBe(false);
      fireEvent.click(screen.getByTestId('cw-go-minervini'));
      expect(isOpen('minervini')).toBe(true);
      expect(document.activeElement).toBe(screen.getByTestId(id));
      expect(scrolls()).toBe(1);
      expect(kept.get('cw.open')).toBe('{"minervini":false}');
    });
});

/** Minervini as the server sends it in a correction: nothing ready, five of 27 blocked rows drawn, the fold whole. */
const correction = (r: Any) => {
  const s = JSON.parse(JSON.stringify(S(fixture.on, 'minervini')));
  const row = s.folds.find((f: Any) => f.key === 'market_blocked').rows[0];
  s.cards = Array.from({ length: 5 }, (_, i) => ({ ...row, symbol: `W${i}`, setup_key: `w${i}`, fold: 'market_blocked', state_label: 'blocked: market in correction' }));
  Object.assign(s, { list_total: 0, blocked_total: 27 });
  s.folds[0].total = 27;
  Object.assign(S(r, 'minervini'), s);
};

describe('first visit: nothing in storage (2026-12-26 R3)', () => {
  it('Intraday, cards with their charts, the first strategy with cards open; nothing is written', async () => {
    body = raw(noDayPick);
    await open();
    expect(tab('intraday').getAttribute('aria-selected')).toBe('true');
    expect(screen.getByRole('button', { name: 'Cards' }).getAttribute('aria-pressed')).toBe('true');
    expect([isOpen('gajjala'), isOpen('luk'), isOpen('stockfessor')]).toEqual([true, false, false]);
    expect(screen.getByTestId('cw-card-gajjala-AAAA')).toBeTruthy();
    expect(seen.charts).toContain('AAAA');
    expect(kept.size).toBe(0);
  });
  it('Swing in a correction opens on Minervini, as charts', async () => {
    body = raw(correction);
    await open('&cw=swing');
    expect([isOpen('minervini'), isOpen('patterns')]).toEqual([true, false]);
    expect([...new Set(seen.charts)]).toEqual(['W0', 'W1', 'W2', 'W3', 'W4']);
  });
});

describe('Minervini in a correction (2026-12-26 R2)', () => {
  it('five cards that say blocked, a slot that says why it is empty, true counts, the fold still closed and whole', async () => {
    body = raw(correction);
    await open('&cw=swing');
    for (let i = 0; i < 5; i += 1) expect(screen.getByTestId(`cw-card-minervini-W${i}`).querySelector('.cw-state')!.textContent).toBe('blocked: market in correction');
    expect(screen.getByTestId('cw-counts-minervini').textContent).toMatch(/^0 ready · 5 of 27 blocked shown · /);
    expect(screen.getByTestId('cw-slot-minervini').textContent).toContain('No qualified setup: market in correction');
    expect(screen.getByTestId('cw-fold-minervini-market_blocked').textContent).toBe('▸ Ready, only the market blocks (27)');
    expect(screen.queryByText(/more on its tab/)).toBeNull();
  });
  it('NEGATIVE: never A+, armed, confirmed or a top pick, not even when the row says so; Rows says blocked too', async () => {
    body = raw((r) => { correction(r); S(r, 'minervini').cards[0].state_label = 'A+'; });
    await open('&cw=swing');
    const s = screen.getByTestId('cw-source-minervini');
    expect(s.textContent).not.toMatch(/A\+|armed|confirmed/);
    expect(s.querySelector('[data-top], [data-state="armed"], [data-state="confirmed"]')).toBeNull();
    expect(head('minervini').textContent).not.toContain('top pick');
    expect(pickOf('minervini')).toBeUndefined();
    expect(tab('swing').textContent).toBe('Swing');
    fireEvent.click(screen.getByRole('button', { name: 'Rows' }));
    expect(screen.getByTestId('cw-row-minervini-W1').textContent).toContain('blocked: market in correction');
  });
});

describe('two taps in the same instant (2026-12-26 R4)', () => {
  it('on two sections: both count, on screen and in storage', async () => {
    await open();
    act(() => { head('gajjala').click(); head('luk').click(); });
    expect([isOpen('gajjala'), isOpen('luk')]).toEqual([false, true]);
    expect(JSON.parse(kept.get('cw.open')!)).toEqual({ gajjala: false, luk: true });
  });
  it('on one section: open, closed, as it was', async () => {
    await open();
    act(() => { head('luk').click(); head('luk').click(); });
    expect(isOpen('luk')).toBe(false);
    act(() => { head('luk').click(); head('luk').click(); head('luk').click(); });
    expect(isOpen('luk')).toBe(true);
  });
  it('NEGATIVE: a landing alone writes nothing', async () => {
    await open('&focus=BBBB');
    expect(kept.has('cw.open')).toBe(false);
  });
});

describe('Long Term research subview', () => {
  it('keeps Intraday default, opens third tab with keyboard, limits cards and links to the original board', async () => {
    body = raw((r) => {
      const sample = S(r, 'minervini');
      const source = (key: string, name: string, path: string) => ({
        ...sample, key, name, playbook: 'long_term', top: { can_hold: false, reason: 'list only' },
        tab: { label: 'Open its tab', to: path }, status: 'last_session', status_text: 'Weekly lists',
        cards: sample.cards.map((c: Any, i: number) => ({
          ...c, setup_key: key+i, symbol: key === 'growth' ? 'G'+i : 'L'+i,
          state: 'watching', state_label: 'Weekly watch', playbook: 'long_term',
          is_top: false, chart: { kind: 'link', url: '/sepa/'+(key === 'growth' ? 'G'+i : 'L'+i), frame: '1W', frame_label: 'Weekly context' },
        })), list_total: 6,
      });
      r.blocks.push({ key: 'long_term', title: 'Long Term', sources: [
        source('growth', 'Explosive Growth', '/chart-maps?tab=growth'),
        source('long_term', 'Long Term', '/chart-maps?tab=long_term'),
      ] });
    });
    await open();
    expect(tab('intraday').getAttribute('aria-selected')).toBe('true');
    fireEvent.keyDown(tab('intraday'), { key: 'End' });
    expect(where).toBe('?tab=gajjala_watch&cw=long_term');
    expect(document.activeElement).toBe(tab('long_term'));
    if (!isOpen('growth')) tap('growth');
    if (!isOpen('long_term')) tap('long_term');
    const growth = screen.getByTestId('cw-source-growth');
    expect(within(growth).getAllByTestId(/^cw-card-growth-/)).toHaveLength(5);
    expect(within(growth).getByText('Open its tab').getAttribute('href')).toBe('/chart-maps?tab=growth');
    expect(screen.queryByTestId('cw-pick-growth')).toBeNull();
    expect(within(screen.getByTestId('cw-source-long_term')).getAllByTestId(/^cw-card-long_term-/)).toHaveLength(5);
  });
});
