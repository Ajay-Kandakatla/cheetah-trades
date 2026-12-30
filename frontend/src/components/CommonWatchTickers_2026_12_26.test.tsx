/* 👀 Watch List: every ticker opens its SEPA page (2026-12-26). Ajay: "Whenever I see a ticker I need it to go to our details or
 * ticker on SEPA please IN all these tabs." The page, the address and the way back are real; the charts are stubbed and the
 * detail page is a stand-in that reads the same back target the real one does. The rows are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, createEvent, fireEvent, render, screen, within } from '@testing-library/react';
import { Link, MemoryRouter, Route, Routes, useLocation, useSearchParams } from 'react-router-dom';
import fixture from '../test/fixtures/common_watch.json';
import { resolveBack } from '../lib/navSource';

vi.mock('./CommonWatchChart', () => ({ CommonWatchChart: ({ symbol }: { symbol: string }) => <div data-testid={`chart-${symbol}`} /> }));
/* The 5-min box and his own list have their own files and CommonWatchWire_2026_12_29.test: here a card draws its strategy's chart alone. */
vi.mock('./CommonWatchRich', () => ({ CommonWatchRich: ({ own }: any) => <>{own}</>, CwRichProvider: ({ children }: any) => <>{children}</> }));   // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('./CommonWatchMine', () => ({ CommonWatchMine: () => null, CwPlus: () => null }));
/* 2026-12-30: the Daily Shortlist above the tabs has its own files and its own request. */
vi.mock('./DailyShortlist', () => ({ DailyShortlist: () => null }));
import { CommonWatchGate } from './CommonWatchGate';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const S = (r: Any, k: string) => r.blocks.flatMap((b: Any) => b.sources).find((s: Any) => s.key === k);
const DAY = 'tab=gajjala_watch', SWING = 'tab=gajjala_watch&cw=swing';
const sepa = (sym: string, q: string) => `/sepa/${sym}?${new URLSearchParams({ from: 'chart-maps', from_q: q })}`;

let body: Any;
let at: string;
let kept: Map<string, string>;
function Where() { const l = useLocation(); at = l.pathname + l.search; return null; }
function Detail() {
  const [q] = useSearchParams();
  const cold = resolveBack(null, q.get('from'), q.get('from_q'));                  // a new tab: the address is all it has
  const back = resolveBack(useLocation().state, q.get('from'), q.get('from_q'))!;
  return <><Link to={back.path} data-testid="back">Back to {back.label}</Link><i data-testid="cold">{cold?.path}</i><i data-testid="cold-label">{cold?.label}</i></>;
}
async function flush() { await act(async () => { await vi.advanceTimersByTimeAsync(0); }); }
async function open(q = DAY) {
  const r = render(
    <MemoryRouter initialEntries={[`/chart-maps?${q}`]}><Where />
      <Routes>
        <Route path="/chart-maps" element={<CommonWatchGate legacy={<div data-testid="old-board" />} />} />
        <Route path="/sepa/:ticker" element={<Detail />} />
      </Routes>
    </MemoryRouter>);
  await flush();
  return r;
}
const id = (t: string) => screen.getByTestId(t);
const link = (t: string) => within(id(t)).getByRole('link', { name: /on the SEPA page$/ });
const fold = (t: string) => fireEvent.click(within(id(t)).getAllByRole('button')[0]);
/** What the browser does with Enter on a focused link or button. */
const enter = (el: HTMLElement) => { el.focus(); expect(document.activeElement).toBe(el); if (fireEvent.keyDown(el, { key: 'Enter' })) fireEvent.click(el); };
const scrolls = () => (Element.prototype.scrollIntoView as Any).mock.calls.length;

/** A swing pick, a history and a row view: everything the page can print a ticker in. */
const full = () => {
  const r = JSON.parse(JSON.stringify(fixture.on));
  const card = S(r, 'gajjala').cards[1], m = S(r, 'minervini');
  m.cards = [{ ...card, playbook: 'swing', symbol: 'BRK.B', setup_key: 's0', fresh_until: null, is_top: true, state: 'armed', also: ['Antonacci'], also_setups: ['VCP'] }];
  m.list_total = 1;
  m.top = { can_hold: true, setup_key: 's0', symbol: 'BRK.B', reason: null };
  S(r, 'luk').history = JSON.parse(JSON.stringify((fixture.variants as Any).weekend_gajjala.history));
  return r;
};

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(Date.parse('2026-12-28T11:02:10-05:00'));
  kept = new Map();
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); },
  } });
  body = full();
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => body })));
  Element.prototype.scrollIntoView = vi.fn();
  vi.spyOn(console, 'error').mockImplementation(() => {});      // jsdom cannot open the tab a Cmd click asks for
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

/** Each place: how to reach it, the element that holds the ticker, the ticker, the subview. */
const PLACES: [string, string, string, string, () => void][] = [
  ['the top strip', 'cw-slot-gajjala', 'AAAA', DAY, () => {}],
  ['the open section\'s top pick', 'cw-pick-gajjala', 'AAAA', DAY, () => {}],
  ['the collapsed section\'s top pick', 'cw-pick-gajjala', 'AAAA', DAY, () => fireEvent.click(id('cw-toggle-gajjala'))],
  ['the card header', 'cw-card-gajjala-BBBB', 'BBBB', DAY, () => {}],
  ['a row of the Rows view', 'cw-row-gajjala-AAAA', 'AAAA', DAY, () => fireEvent.click(screen.getByRole('button', { name: 'Rows' }))],
  ['a day row in a fold', 'cw-row-gajjala-CCCC', 'CCCC', DAY, () => fold('cw-fold-gajjala-failed')],
  ['a swing row in a fold', 'cw-row-minervini-GGGG', 'GGGG', SWING, () => fold('cw-fold-minervini-failed')],
  ['the swing strip', 'cw-slot-minervini', 'BRK.B', SWING, () => {}],
  ['the swing card header', 'cw-card-minervini-BRK.B', 'BRK.B', SWING, () => {}],
  ['the history', 'cw-history-luk', 'KKKK', DAY, () => { fireEvent.click(id('cw-toggle-luk')); fold('cw-history-luk'); }],
];

describe.each(PLACES)('the ticker in %s', (_name, holder, sym, q, reach) => {
  const go = async () => {
    await open(q);
    reach();
    const a = holder.startsWith('cw-history') ? within(id(holder)).getAllByRole('link')[0] : link(holder);
    return a;
  };
  it('is a link to its SEPA page; the page then knows the way back, in this tab and in a new one', async () => {
    const a = await go();
    expect([a.textContent, a.getAttribute('href')]).toEqual([sym, sepa(sym, q)]);
    fireEvent.click(a);
    expect(at).toBe(sepa(sym, q));
    expect(id('back').textContent).toBe('Back to Watch List');
    expect(id('cold').textContent).toBe(`/chart-maps?${q}`);
    expect(id('cold-label').textContent).toBe('Watch List');
    expect(scrolls()).toBe(0);
    fireEvent.click(id('back'));
    await flush();
    expect(at).toBe(`/chart-maps?${q}`);
    expect(id(q === SWING ? 'cw-source-minervini' : 'cw-source-gajjala')).toBeTruthy();
  });
  it.each([['Cmd', { metaKey: true }], ['Ctrl', { ctrlKey: true }], ['middle', { button: 1 }]])('%s click is left to the browser', async (_n, init) => {
    const a = await go();
    const ev = createEvent.click(a, init);
    fireEvent(a, ev);
    expect([ev.defaultPrevented, at]).toEqual([false, `/chart-maps?${q}`]);
  });
  it('Enter opens it', async () => {
    enter(await go());
    expect(at).toBe(sepa(sym, q));
  });
});

describe('what a tap on the ticker used to do has its own control', () => {
  const showing = () => screen.queryByTestId('chart-GGGG');
  it('strip: "show card" scrolls to the card and focuses it; the ticker does neither', async () => {
    await open();
    const b = screen.getByRole('button', { name: 'Show the AAAA card: Kiss & Fly, A+' });
    expect(b).toBe(id('cw-go-gajjala'));
    enter(b);
    expect(document.activeElement).toBe(id('cw-card-gajjala-AAAA'));
    expect([scrolls(), at]).toEqual([1, `/chart-maps?${DAY}`]);
  });
  it('swing row: the rest of the line opens and closes the chart; the ticker does not', async () => {
    await open(SWING);
    fold('cw-fold-minervini-failed');
    const row = id('cw-row-minervini-GGGG');
    const b = within(row).getByRole('button', { name: /^GGGG chart: / });
    fireEvent.click(link('cw-row-minervini-GGGG'), { metaKey: true });
    expect([showing(), b.getAttribute('aria-expanded')]).toEqual([null, 'false']);
    enter(b);
    expect(showing()).toBeTruthy();
    expect(b.getAttribute('aria-expanded')).toBe('true');
    fireEvent.click(b);
    expect(showing()).toBeNull();
    expect(at).toBe(`/chart-maps?${SWING}`);
  });
  it('NEGATIVE: a Cmd click on the header\'s pick neither opens nor closes the section, and nothing is remembered', async () => {
    await open();
    fireEvent.click(link('cw-pick-gajjala'), { metaKey: true });
    expect(id('cw-toggle-gajjala').getAttribute('aria-expanded')).toBe('true');
    expect(kept.has('cw.open')).toBe(false);
  });
  it('the keyboard meets the ticker first, then its control', async () => {
    await open(SWING);
    fold('cw-fold-minervini-failed');
    for (const t of ['cw-slot-minervini', 'cw-row-minervini-GGGG']) {
      expect([...id(t).querySelectorAll('a, button')].map((e) => e.tagName)).toEqual(['A', 'BUTTON']);
    }
  });
  it('the section button still names and describes itself, its pick included', async () => {
    await open();
    const b = screen.getByRole('button', { name: 'Gajjala' });
    const said = b.getAttribute('aria-describedby')!.split(' ').map((i) => document.getElementById(i)!.textContent).join(' ');
    expect(said).toMatch(/^top pick AAAA live: pass 11:01 ET/);
    expect(document.getElementById(id('cw-toggle-luk').getAttribute('aria-describedby')!)).toBeTruthy();
  });
  it('?focus= lands on the card as before, and the way back keeps it', async () => {
    await open(`${DAY}&focus=BBBB`);
    expect(document.activeElement).toBe(id('cw-card-gajjala-BBBB'));
    expect(scrolls()).toBe(1);
    expect(link('cw-card-gajjala-BBBB').getAttribute('href')).toBe(sepa('BBBB', `${DAY}&focus=BBBB`));
  });
});

describe('NEGATIVE: what must not be a link', () => {
  const sweep = () => {
    const page = id('cw-board');
    expect(page.querySelector('a button, button a, a a')).toBeNull();
    for (const a of page.querySelectorAll('a')) {
      const href = a.getAttribute('href')!;
      expect(href).toMatch(/^\/(?!\/)/);                                            // this app only
      if (href.startsWith('/sepa/')) expect(href).toMatch(/^\/sepa\/[A-Z0-9][A-Z0-9.-]{0,9}\?from=chart-maps&/);
    }
  };
  it.each([DAY, SWING])('strategy names, "also", an empty slot and the list-only line stay text; no control sits in another (%s)', async (q) => {
    await open(q);
    for (const b of document.querySelectorAll<HTMLElement>('[data-testid^="cw-toggle-"][aria-expanded="false"]')) fireEvent.click(b);
    for (const b of document.querySelectorAll<HTMLElement>('.cw-fold-head[aria-expanded="false"]')) fireEvent.click(b);
    sweep();
    expect(id('cw-list-only').querySelector('a')).toBeNull();
    const names = [...document.querySelectorAll('a.sym-link')].map((a) => a.textContent!);
    expect(names.length).toBeGreaterThan(4);
    for (const n of names) expect(n).toMatch(/^([A-Z])\1{3}$|^BRK\.B$/);             // the invented tickers, nothing else
    if (q === DAY) expect(id('cw-slot-luk').querySelector('a, button')).toBeNull();
    else expect(within(id('cw-card-minervini-BRK.B')).getAllByRole('link')).toHaveLength(1);
  });
  it.each(['^VIX', 'SPX', 'O:SPY251219C00500000', 'ES=F', '//evil.example', 'https://evil.example/x', 'aaaa'])(
    '%s in the data is printed and never linked, in cards and in rows', async (bad) => {
      const s = S(body, 'gajjala');
      s.cards = [{ ...s.cards[0], symbol: bad, setup_key: 'b0' }];
      s.top = { can_hold: true, setup_key: 'b0', symbol: bad, reason: null };
      await open();
      const src = id('cw-source-gajjala');
      expect(src.textContent).toContain(bad);
      expect([src.querySelector('a.sym-link'), id('cw-slot-gajjala').querySelector('a')]).toEqual([null, null]);
      sweep();
      fireEvent.click(id('cw-go-gajjala'));
      expect(scrolls()).toBe(1);                                                    // its card control still works
      fireEvent.click(screen.getByRole('button', { name: 'Rows' }));
      expect(src.querySelector('.cw-row a')).toBeNull();
    });
});
