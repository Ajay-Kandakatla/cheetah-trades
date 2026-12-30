/* 👀 Common Watch at the Watch route: the gate, the page and the clock (2026-12-26, common_watch build contract §6, §8).
 * Ajay (relayed 12-26): "at most one qualified daily top pick per source, and max five cards per strategy" · "Never promote
 * prior-session triggered/stopped cards" · "Do not count no_data as no signal." Charts are stubbed here (their own file
 * tests them); the rows are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { useContext } from 'react';
import fixture from '../test/fixtures/common_watch.json';
import { TvcScopeContext } from '../lib/tvcStore';

const seen = vi.hoisted(() => ({ charts: [] as string[], legacy: 0 }));
vi.mock('./CommonWatchChart', () => ({
  CommonWatchChart: ({ chart, symbol, state }: any) => {   // eslint-disable-line @typescript-eslint/no-explicit-any
    seen.charts.push(symbol);
    const scope = useContext(TvcScopeContext);
    return <div data-testid={`chart-${symbol}`} data-frame={chart?.frame_label} data-state={state} data-tv={String(scope?.on)} />;
  },
}));
/* The 5-min box and his own list have their own files and CommonWatchWire_2026_12_29.test: here a card draws its strategy's chart alone. */
vi.mock('./CommonWatchRich', () => ({ CommonWatchRich: ({ own }: any) => <>{own}</>, CwRichProvider: ({ children }: any) => <>{children}</> }));   // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('./CommonWatchMine', () => ({ CommonWatchMine: () => null, CwPlus: () => null }));
/* 2026-12-30: the Daily Shortlist above the tabs has its own files and its own request. */
vi.mock('./DailyShortlist', () => ({ DailyShortlist: () => null }));
import { CommonWatchGate } from './CommonWatchGate';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const raw = (edit: (r: Any) => void = () => {}): Any => { const r = JSON.parse(JSON.stringify(fixture.on)); edit(r); return r; };
const VAR = fixture.variants as Any;
const T0 = Date.parse('2026-12-28T11:02:10-05:00');
let answer: () => Promise<unknown>;
let kept: Map<string, string>;
let asked: { url: string; init?: RequestInit }[];
const ok = (body: unknown) => async () => ({ ok: true, json: async () => body });

function Legacy() {
  seen.legacy += 1;
  return <div data-testid="old-board">{useLocation().search}</div>;
}
async function flush(ms = 0) { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); }
async function open(q = '') {
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=gajjala_watch${q}`]}><CommonWatchGate legacy={<Legacy />} legacyHead={<p data-testid="old-words">old words</p>} /></MemoryRouter>);
  await flush();
  return r;
}
const card = (k: string) => screen.queryByTestId(`cw-card-${k}`);
const src = (k: string) => screen.getByTestId(`cw-source-${k}`);
/** Open a strategy's section (its header is the button). */
const expand = (k: string) => { const b = screen.getByTestId(`cw-toggle-${k}`); if (b.getAttribute('aria-expanded') !== 'true') fireEvent.click(b); };

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(T0);
  kept = new Map();
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); },
  } });
  seen.charts = []; seen.legacy = 0; asked = [];
  answer = ok(raw());
  vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => { asked.push({ url: String(url), init }); return answer(); }));
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('the gate falls back to the old board', () => {
  it.each([
    ['off', ok({ state: 'off' })],
    ['owner only (a stranger): no strategy data', ok({ state: 'owner_only', reason: 'r', title: 't' })],
    ['404', async () => ({ ok: false, status: 404, json: async () => ({}) })],
    ['500', async () => ({ ok: false, status: 500, json: async () => raw() })],
    ['{}', ok({})],
    ['a bad shape', ok({ state: 'on', blocks: 'x' })],
    ['not JSON', async () => ({ ok: true, json: async () => { throw new Error('html'); } })],
    ['a network error', async () => { throw new TypeError('down'); }],
  ])('%s', async (_n, a) => {
    answer = a as Any;
    await open();
    expect(screen.getByTestId('old-board')).toBeTruthy();
    expect(screen.queryByTestId('cw-board')).toBeNull();
    expect(screen.queryByTestId('cw-back')).toBeNull();     // the old board alone, exactly as before
    expect(screen.getByTestId('old-words')).toBeTruthy();
    expect(screen.queryByTestId('cw-blurb')).toBeNull();
    await flush(120_000);
    expect(asked).toHaveLength(1);                          // and nothing more is asked
  });
  it('a hang: one line while waiting, the old board after one card poll', async () => {
    answer = () => new Promise(() => {});
    await open();
    expect(screen.getByTestId('cw-loading')).toBeTruthy();
    expect(screen.queryByTestId('old-words')).toBeNull();   // no flash of the old description
    expect(seen.legacy).toBe(0);
    await flush(29_999);
    expect(seen.legacy).toBe(0);
    await flush(1);
    expect(screen.getByTestId('old-board')).toBeTruthy();
  });
  it('on: the old board is never mounted, so it asks nothing', async () => {
    await open();
    expect(screen.getByTestId('cw-board')).toBeTruthy();
    expect(seen.legacy).toBe(0);
    expect(asked.map((a) => a.url.replace(/^https?:\/\/[^/]+/, ''))).toEqual(['/chart-maps/common-watch']);
    expect(asked[0].init).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect(asked[0].init?.method).toBeUndefined();
  });
});

describe('?view=gg and ?focus=', () => {
  it('view=gg: the old board under its own words and a link back; the link opens the Watch List', async () => {
    await open('&view=gg');
    expect(screen.getByTestId('old-board')).toBeTruthy();
    expect(screen.queryByTestId('cw-board')).toBeNull();
    expect(screen.getByTestId('old-words')).toBeTruthy();
    expect(screen.getByTestId('cw-back').textContent).toBe('Back to 👀 Watch List');
    fireEvent.click(screen.getByTestId('cw-back'));
    await flush();
    expect(screen.getByTestId('cw-board')).toBeTruthy();
    expect(screen.queryByTestId('old-words')).toBeNull();
    expect(screen.queryByTestId('old-board')).toBeNull();
  });
  it('👀 GG Watch opens the old board', async () => {
    await open();
    fireEvent.click(screen.getByText('👀 GG Watch'));
    await flush();
    expect(screen.getByTestId('old-board').textContent).toContain('view=gg');
  });
  it('while the old board is on screen nothing is polled', async () => {
    await open('&view=gg');
    await flush(120_000);
    expect(asked).toHaveLength(1);
  });
  it('focus on a card: scrolled to and focused, once', async () => {
    await open('&focus=bbbb');
    expect(screen.getByTestId('cw-board')).toBeTruthy();
    expect(document.activeElement).toBe(card('gajjala-BBBB'));
    expect(card('gajjala-BBBB')!.dataset.focus).toBe('1');
    const n = (Element.prototype.scrollIntoView as Any).mock.calls.length;
    await flush(10_000);
    expect((Element.prototype.scrollIntoView as Any).mock.calls.length).toBe(n);
  });
  it('focus on a name that is not a card (even one in a fold): the old board on that name', async () => {
    await open('&focus=CCCC');
    expect(screen.getByTestId('old-board').textContent).toContain('focus=CCCC');
    expect(screen.getByTestId('cw-back')).toBeTruthy();
    expect(screen.getByTestId('old-words')).toBeTruthy();   // a focus fallback brings the old board's words with it
  });
  it('NEGATIVE: focus on a name only another strategy holds: the old board on it, not that strategy\'s card', async () => {
    await open('&focus=DDDD');
    expect(screen.getByTestId('old-board').textContent).toContain('focus=DDDD');
    expect(screen.queryByTestId('cw-board')).toBeNull();
  });
  it('NEGATIVE: a focused name that leaves the list later does not swap the board', async () => {
    await open('&focus=BBBB');
    answer = ok(raw((r) => { r.snapshot_id = 'b'; r.blocks[0].sources[0].cards.pop(); }));
    await flush(5_000);
    expect(card('gajjala-BBBB')).toBeNull();
    expect(screen.getByTestId('cw-board')).toBeTruthy();
    expect(screen.queryByTestId('old-board')).toBeNull();
  });
});

describe('the page', () => {
  it('head: trade date, session, next session; the honesty words once; each subview has its strategies in order', async () => {
    await open();
    const names = (k: string) => Array.from(screen.getByTestId(`cw-block-${k}`).querySelectorAll('.cw-source')).map((e) => e.getAttribute('aria-label'));
    expect(screen.getByTestId('cw-head').textContent).toBe('Trade date Monday 12-28 · open until 16:00 ET · next session Tuesday 12-29');
    expect(screen.getAllByText('Display only. No proven edge. Not a buy list.')).toHaveLength(1);
    expect(names('intraday')).toEqual(['Gajjala', 'Luk (shadow)', 'Stock Fessor']);
    fireEvent.click(screen.getByTestId('cw-tab-swing'));
    expect(names('swing')).toEqual(['Minervini (SEPA Short Term)', 'BNF 25-day dip', 'Antonacci Top 10', 'Chart Patterns']);
  });
  it('👀 Watch List: its own title and one short line, never the old name or words', async () => {
    const { container } = await open();
    expect(screen.getByRole('heading', { level: 2 }).textContent).toBe('👀 Watch List');
    expect(screen.getByTestId('cw-blurb').textContent).toBe('Every strategy in one place: Intraday, Swing and Long Term.');
    expect(screen.queryByTestId('old-words')).toBeNull();
    expect(container.textContent).not.toMatch(/Common Watch|Gajjala's Watch|15-minute/);
  });
  it('strip: one filled slot that goes to its card, empty slots with reasons, one line for the lists', async () => {
    await open();
    const strip = screen.getByTestId('cw-strip');
    const slot = screen.getByTestId('cw-slot-gajjala');
    expect(slot.textContent).toContain('trigger 4.20 · stop 4.02');
    expect(within(strip).queryByTestId('chart-AAAA')).toBeNull();
    fireEvent.click(screen.getByTestId('cw-go-gajjala'));
    expect(document.activeElement).toBe(card('gajjala-AAAA'));
    expect(screen.getByTestId('cw-slot-luk').textContent).toContain('No qualified setup: 1 needs a deal check');
    expect(screen.getByTestId('cw-list-only').textContent).toBe('List only: Stock Fessor');
    expect(within(strip).getAllByRole('button')).toHaveLength(1);
    fireEvent.click(screen.getByTestId('cw-tab-swing'));
    expect(screen.getByTestId('cw-slot-minervini').textContent).toContain('No qualified setup: market in correction');
    expect(screen.getByTestId('cw-list-only').textContent).toBe('List only: BNF 25-day dip, Antonacci Top 10, Chart Patterns');
  });
  it('every source prints its status, trade date, read time and coverage', async () => {
    await open();
    expect(src('gajjala').querySelector('.cw-status')!.textContent).toBe('live: pass 11:01 ET');
    expect(screen.getByTestId('cw-meta-gajjala').textContent).toBe('Trade date Monday 12-28 · read 12-28 11:01 ET · 152 names read by the 11:01 pass');
    expect(screen.getByTestId('cw-meta-stockfessor').textContent).toBe('Trade date none · not read · 0 day lists, 0 passes on file');
    fireEvent.click(screen.getByTestId('cw-tab-swing'));
    expect(src('minervini').querySelector('.cw-status')!.textContent).toBe('last session');
    expect(src('minervini').textContent).toContain('bars through 12-24');
    expect(screen.getByTestId('cw-meta-bnf').textContent).toBe('Trade date none · not read');
  });
  it.each([
    ['stockfessor', 'No data: its lists have never run'], ['bnf', 'could not be read: RuntimeError'],
    ['antonacci', 'still building'], ['patterns', 'stale: scanned 12-23 17:07 ET, 12-24 is missing'],
  ])('NEGATIVE: %s says what is wrong and never "No qualified setup"', async (key, words) => {
    answer = ok(raw((r) => { for (const b of r.blocks) for (const s of b.sources) if (!s.cards.length) s.empty_text = 'No qualified setup'; }));
    await open(key === 'stockfessor' ? '' : '&cw=swing');
    expand(key);
    expect(src(key).textContent).toContain(words);
    expect(src(key).textContent).not.toContain('No qualified setup');
    expect(src(key).textContent).not.toMatch(/signal/i);
  });
  it('not running is its own word', async () => {
    answer = ok(raw((r) => { r.blocks[1].sources[2] = VAR.antonacci_off; }));
    await open('&cw=swing');
    expect(src('antonacci').querySelector('.cw-status')!.textContent).toBe('not running: switched off on the server');
  });
  it('five cards at most, then a link to the tab', async () => {
    answer = ok(raw((r) => {
      const s = r.blocks[0].sources[0];
      s.cards = Array.from({ length: 7 }, (_, i) => ({ ...s.cards[1], symbol: `N${i}`, setup_key: `k${i}` }));
      s.list_total = 12;
    }));
    await open();
    expect(src('gajjala').querySelectorAll('.cw-card')).toHaveLength(5);
    expect(within(src('gajjala')).getByText('+7 more on its tab').getAttribute('href')).toBe('/chart-maps?tab=gajjala');
  });
  it('a card: frame, plan, exit, one why line, details closed until asked; the TV chart is off here', async () => {
    await open();
    const c = card('gajjala-BBBB')!;
    expect(within(c).getByTestId('chart-BBBB').dataset).toMatchObject({ frame: '5-min', tv: 'false' });
    expect(c.textContent).toContain('trigger 2.10 · stop 1.98 (5.7%) · zone 2.10–2.22');
    expect(within(c).getByTestId('cw-why').textContent).toBe('Not a top pick: not triggered yet');
    expect(c.textContent).toContain('deal not checked');
    expect(within(c).getByTestId('cw-drawer').hidden).toBe(true);
    fireEvent.click(within(c).getByRole('button', { name: 'BBBB details' }));
    expect(within(c).getByTestId('cw-drawer').hidden).toBe(false);
    expect(within(c).getByTestId('cw-drawer').textContent).toContain('Still needed: a 5-min close over 2.10');
  });
  it('NEGATIVE: no control that adds, removes, sends or orders; no write is ever sent', async () => {
    const { container } = await open();
    for (const b of Array.from(container.querySelectorAll('button'))) expect(b.textContent).not.toMatch(/➕|✕|⬆|buy|sell|order|alert/i);
    expect(container.querySelector('form, input')).toBeNull();
    expect(container.textContent).not.toMatch(/bounc|@|shares/i);
    expect(asked.every((a) => !a.init?.method)).toBe(true);
  });
  it('the ⓘ is closed; its first line is the served order note', async () => {
    await open();
    expect(screen.queryByText('Order is ours, not measured.')).toBeNull();
    fireEvent.click(within(screen.getByTestId('cw-about')).getByRole('button'));
    expect(screen.getByTestId('cw-about').querySelector('p')!.textContent).toBe('Order is ours, not measured.');
  });
});

describe('folds and history', () => {
  it('folds are closed with their true totals; a swing row opens its chart, a day row does not', async () => {
    await open('&cw=swing');
    expand('minervini');
    expect(screen.queryByTestId('cw-row-minervini-EEEE')).toBeNull();
    const fold = screen.getByTestId('cw-fold-minervini-failed');
    expect(fold.textContent).toBe('▸ Failed (120)');
    fireEvent.click(within(fold).getByRole('button'));
    expect(fold.textContent).toContain('1 of 120 shown. The rest are on its tab.');
    fireEvent.click(within(screen.getByTestId('cw-row-minervini-GGGG')).getByRole('button'));
    expect(screen.getByTestId('chart-GGGG').dataset.frame).toBe('Weekly');
    fireEvent.click(screen.getByTestId('cw-tab-intraday'));
    fireEvent.click(within(screen.getByTestId('cw-fold-gajjala-failed')).getByRole('button'));
    expect(within(screen.getByTestId('cw-row-gajjala-CCCC')).queryByRole('button')).toBeNull();
  });
  it('NEGATIVE: a row with neither a trigger nor a stop (a dip with no signal) prints no plan line, never dashes', async () => {
    answer = ok(raw((r) => {
      const row = r.blocks[1].sources[0].folds.find((f: Any) => f.key === 'failed').rows[0];
      Object.assign(row, { trigger: null, stop: null, trigger_word: 'signal close' });
    }));
    await open('&cw=swing');
    expand('minervini');
    fireEvent.click(within(screen.getByTestId('cw-fold-minervini-failed')).getByRole('button'));
    const row = screen.getByTestId('cw-row-minervini-GGGG');
    expect(row.querySelector('.cw-plan')).toBeNull();
    expect(row.textContent).not.toMatch(/—|signal close/);
  });
  it('NEGATIVE: a closed session shows no card, no A+ and no green; its rows are plain text in one closed fold', async () => {
    answer = ok(raw((r) => {
      r.blocks[0].sources[0] = VAR.weekend_gajjala;
      r.blocks[0].sources[0].history.rows[0].state_label = 'A+';
    }));
    await open();
    expand('gajjala');
    const s = src('gajjala');
    expect(s.querySelector('.cw-card')).toBeNull();
    expect(screen.getByTestId('cw-empty-gajjala').textContent).toBe('No session is open.');
    expect(screen.getByTestId('cw-slot-gajjala').textContent).toContain('No qualified setup: session closed');
    const h = screen.getByTestId('cw-history-gajjala');
    expect(h.textContent).toBe('▸ History · Thursday 12-24 (5)');
    fireEvent.click(within(h).getByRole('button'));
    expect(h.textContent).toContain('session ended, never triggered');
    expect(h.textContent).not.toContain('A+');
    expect(h.querySelector('[data-state]')).toBeNull();
    expect(seen.charts).not.toContain('KKKK');
  });
});

describe('Cards / Rows', () => {
  it('Cards by default; Rows draws the same names without charts and is remembered under cw.view', async () => {
    const first = await open();
    expect(card('gajjala-AAAA')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Rows' }));
    expect(card('gajjala-AAAA')).toBeNull();
    expect(screen.getByTestId('cw-row-gajjala-AAAA').textContent).toContain('A+');
    expect(screen.queryByTestId('chart-AAAA')).toBeNull();
    expect(screen.getByRole('button', { name: 'Rows' }).getAttribute('aria-pressed')).toBe('true');
    expect([...kept.entries()]).toEqual([['cw.view', 'rows']]);
    fireEvent.click(screen.getByTestId('cw-go-gajjala'));
    expect(document.activeElement).toBe(screen.getByTestId('cw-row-gajjala-AAAA'));
    first.unmount();
    await open();
    expect(card('gajjala-AAAA')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Cards' }));
    expect(card('gajjala-AAAA')).toBeTruthy();
  });
});

describe('the clock and the poll', () => {
  it('confirmed turns to missed on the local timer, with no new answer: card, slot and chart', async () => {
    await open();
    answer = () => new Promise(() => {});                      // the server goes quiet
    await flush(199_000);
    expect(card('gajjala-AAAA')!.dataset.state).toBe('confirmed');
    await flush(3_000);                                        // 11:05:32, two seconds past its window
    const c = card('gajjala-AAAA')!;
    expect(c.dataset.state).toBe('missed');
    expect(c.textContent).toContain('missed: the window passed');
    expect(c.textContent).not.toContain('A+');
    expect(within(c).getByTestId('chart-AAAA').dataset.state).toBe('missed');
    expect(screen.getByTestId('cw-slot-gajjala').textContent).toContain('the window passed');
    expect(card('gajjala-BBBB')!.dataset.state).toBe('armed');
  });
  it('a slow answer runs out early, never late: the clock starts when the request was sent', async () => {
    answer = () => new Promise((res) => { setTimeout(() => res({ ok: true, json: async () => raw() }), 20_000); });
    await open();
    await flush(20_000);
    answer = () => new Promise(() => {});
    await flush(178_000);                                      // 198 s after it was sent, 178 s after it landed
    expect(card('gajjala-AAAA')!.dataset.state).toBe('confirmed');
    await flush(4_000);
    expect(card('gajjala-AAAA')!.dataset.state).toBe('missed');
  });
  it('polls on the served seconds, and a failed read keeps the page and says so', async () => {
    await open();
    answer = async () => ({ ok: false, status: 502, json: async () => ({}) });
    await flush(4_999);
    expect(asked).toHaveLength(1);
    await flush(1);
    expect(asked).toHaveLength(2);
    expect(screen.getByRole('status').textContent).toBe('last refresh failed, showing 12-28 11:02 ET');
    expect(card('gajjala-AAAA')).toBeTruthy();
    answer = ok(raw());
    await flush(5_000);
    expect(screen.queryByRole('status')).toBeNull();
  });
  it('NEGATIVE: "off" after the page is on is a failed refresh, never a swap', async () => {
    await open();
    answer = ok({ state: 'off' });
    await flush(5_000);
    expect(screen.getByTestId('cw-board')).toBeTruthy();
    expect(screen.getByRole('status')).toBeTruthy();
  });
  it('the same snapshot draws no card again', async () => {
    await open();
    const n = seen.charts.length;
    await flush(15_000);
    expect(asked.length).toBeGreaterThan(2);
    expect(seen.charts.length).toBe(n);
  });
  it('a hidden tab asks nothing; coming back asks at once; leaving stops it', async () => {
    const hide = (v: boolean) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => v }); document.dispatchEvent(new Event('visibilitychange')); };
    const r = await open();
    hide(true);
    await flush(60_000);
    expect(asked).toHaveLength(1);
    hide(false);
    await flush();
    expect(asked).toHaveLength(2);
    r.unmount();
    await flush(60_000);
    expect(asked).toHaveLength(2);
  });
});
