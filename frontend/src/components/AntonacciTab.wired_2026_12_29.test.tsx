/* The Antonacci dashboard, the whole page with its real lists and cards (spec antonacci-dash rev 2 §9, 2026-12-29). Every reply is
 * made up (antonacciDashWorld); the last block runs on the frozen fixture. Negative cases marked N.
 *
 * The lead's ruling pinned here: status cards 1 and 2 are green only on a decided pass with its numbers served and amber on
 * anything not known; below them green is a served QUALIFIED card and nothing else; red is a served block with a decided
 * reason, or a failed read; a Top 10 "Ready" is blue. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import { AntonacciTab } from './AntonacciTab';
import { DASH_PRIOR, dashCases } from './__fixtures__/antonacciDashWorld';
import { ANT_LOAD_ERROR, ANT_WORDS, ANTONACCI_PATH } from '../lib/antonacci';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const C = dashCases() as Record<string, Any>;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const change = (name: string, f: (r: Any) => void) => { const r = clone(C[name]); f(r); return r; };
let body: unknown;
const urls = () => (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
beforeEach(() => { vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => clone(body) }) as unknown as Response)); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });
async function mount(b: unknown) {
  cleanup();
  body = b;
  render(<MemoryRouter initialEntries={['/sepa?view=antonacci']}><AntonacciTab /></MemoryRouter>);
  await flush();
}
const phone = (yes: boolean) => vi.stubGlobal('matchMedia', () => ({ matches: yes, addEventListener() {}, removeEventListener() {} }));
const at = (id: string) => screen.getByTestId(id);
const text = (id: string) => (screen.queryByTestId(id)?.textContent ?? '').replace(/\s+/g, ' ');
const tone = (id: string) => at(id).dataset.antTone;
const order = () => Array.from(at('ant-view').children).map((e) => e.getAttribute('data-testid'));
/** Where a tone is drawn: the status card, else the section of the page. The colour key names every colour and is left out. */
const placesOf = (t: string) => [...new Set(Array.from(at('ant-view').querySelectorAll(`[data-ant-tone="${t}"]`))
  .filter((e) => !e.closest('[data-testid="ant-key"]'))
  .map((e) => {
    const status = e.closest('.ant-status-card');
    if (status) return status.getAttribute('data-testid');
    let x: Element = e;
    while (x.parentElement && x.parentElement !== at('ant-view')) x = x.parentElement;
    return x.getAttribute('data-testid');
  }))];

const SPY = 'ant-status-spy';
const HOUSE = 'ant-status-house';
const BOARD = 'ant-status-board';
const BOARDS = Object.keys(C).filter((k) => !['error', 'off'].includes(k));

describe('every reply, on both layouts', () => {
  it.each([['table', false], ['cards', true]])('N: %s: nothing prints NaN, undefined or null, and one request is made', async (_n, stack) => {
    phone(stack);
    for (const k of Object.keys(C)) {
      (fetch as unknown as ReturnType<typeof vi.fn>).mockClear();
      await mount(C[k]);
      expect(at('ant-view').textContent, k).not.toMatch(/NaN|undefined|\bnull\b/);
      expect(urls(), k).toHaveLength(1);
      expect(urls()[0].endsWith(ANTONACCI_PATH), k).toBe(true);
    }
  });
});

describe('where green, blue and red may stand', () => {
  /** Exactly the places with green, per reply. */
  const GREEN: Record<string, string[]> = {
    live_shape: [HOUSE], qualified: [SPY, HOUSE, BOARD, 'ant-cards', 'ant-universe'], long_words: [SPY, HOUSE, BOARD, 'ant-cards', 'ant-universe'],
    market_blocked: [SPY], defensive: [HOUSE], waiting_check: [SPY, HOUSE], building: [HOUSE], old_session: [HOUSE], failed: [HOUSE],
    none_left: [SPY, HOUSE], splits_not_read: [SPY, HOUSE], funds_stale: [SPY, HOUSE], sst_bars_old: [SPY, HOUSE], missing: [],
  };
  it('the table above names every reply', () => { expect(Object.keys(GREEN).sort()).toEqual([...BOARDS].sort()); });
  it.each(Object.entries(GREEN))('%s: green stands in %j and nowhere else', async (k, want) => {
    for (const stack of [false, true]) { phone(stack); await mount(C[k]); expect(placesOf('good'), `${k} ${stack}`).toEqual(want); }
  });
  it.each(['ant-top10', 'ant-funds', 'ant-industries'])('N: %s is never green, in any reply', async (id) => {
    for (const k of BOARDS) { await mount(C[k]); expect(placesOf('good'), k).not.toContain(id); }
  });
  it('N: the bill is not loaded, the house is clear and a row is tagged Ready: the row is blue, no candidate is green', async () => {
    await mount(change('live_shape', (r) => { Object.assign(r.top_watch.rows[0], { tag: 'Ready', deal_ok: true, split_ok: true, holding: ['setup done'] }); }));
    const pill = within(at('ant-top10-ZQVA')).getByTestId('ant-top10-tag');
    expect([pill.textContent, pill.dataset.antTone]).toEqual(['Setup ready · watch only', 'setup']);
    expect(placesOf('good')).toEqual([HOUSE]);
    expect(tone(SPY)).toBe('warn');
    expect(screen.queryByTestId('ant-cards')).toBeNull();
  });
  it('red: only a decided block or a failed read', async () => {
    const red: Record<string, (string | null)[]> = {};
    for (const k of BOARDS) { await mount(C[k]); const p = placesOf('bad'); if (p.length) red[k] = p; }
    expect(red).toEqual({
      market_blocked: [HOUSE, BOARD, 'ant-empty', 'ant-top10', 'ant-market-fold', 'ant-universe'],
      defensive: [SPY, BOARD, 'ant-empty', 'ant-market-fold', 'ant-universe'],
      failed: [BOARD, 'ant-empty', 'ant-top10'],
    });
  });
});

describe('status cards 1 and 2: green on a pass, amber on anything not known', () => {
  it('both numbers served and a pass: green', async () => {
    await mount(C.none_left);
    expect([tone(SPY), tone(HOUSE)]).toEqual(['good', 'good']);
    expect(text(SPY)).toContain('SPY 12-1 +6.0% · bill +3.0%');
  });
  it.each([
    ['the bill is null', (r: Any) => { r.reads.spy_vs_bill.bill = null; }],
    ['the SPY number is gone', (r: Any) => { delete r.reads.spy_vs_bill.spy; }],
    ['the state is unknown', (r: Any) => { r.reads.spy_vs_bill.state = 'unknown'; }],
    ['the state is no word we know', (r: Any) => { r.reads.spy_vs_bill.state = 'RISK_ON'; }],
  ])('N: card 1 is amber when %s, even beside a served card', async (_n, f) => {
    await mount(change('qualified', f));
    expect(tone(SPY)).toBe('warn');
    expect(text(SPY)).toContain('No card can qualify until this is known.');
  });
  it.each(['unknown', '', 'stale'])('N: card 2 is amber when the house reads %j', async (state) => {
    await mount(change('none_left', (r) => { r.reads.house_market = { state, reason: 'not read' }; }));
    expect(tone(HOUSE)).toBe('warn');
    expect(text(HOUSE)).toContain('No card can qualify until this is read.');
  });
  it('N: the bill is not loaded: the page says so in amber and draws no Qualified section', async () => {
    await mount(C.live_shape);
    expect([tone(SPY), tone(BOARD), tone('ant-empty')]).toEqual(['warn', 'warn', 'warn']);
    expect(text('ant-empty')).toBe('Not decided: inputs missing. Treasury-bill rate not loaded. Not read: 3 in trend, holdings not verified.');
    expect(screen.queryByTestId('ant-cards')).toBeNull();
    expect(at('ant-view').textContent).not.toContain(ANT_WORDS.cards);
  });
});

describe('what stands first', () => {
  it('a served card: "Qualified swing candidates" above the Top 10, and no status line', async () => {
    await mount(C.qualified);
    const o = order();
    expect(o.slice(o.indexOf('ant-status'), o.indexOf('ant-status') + 4)).toEqual(['ant-status', 'ant-key', 'ant-cards', 'ant-top10']);
    expect(o).not.toContain('ant-empty');
    expect(at('ant-cards').querySelector('h3')!.textContent).toBe('Qualified swing candidates (2)');
    expect(within(at('ant-cards')).getAllByTestId(/^ant-card-/).length).toBeGreaterThan(0);
  });
  it.each(BOARDS.filter((k) => !C[k].cards.length))('N: %s has no card: one status line, and the Top 10 is the first list', async (k) => {
    await mount(C[k]);
    const o = order();
    expect(o.slice(o.indexOf('ant-status'), o.indexOf('ant-status') + 4)).toEqual(['ant-status', 'ant-empty', 'ant-key', 'ant-top10']);
    expect(o).not.toContain('ant-cards');
  });
});

describe('building, old session, failed, not read and a finished zero are five different things', () => {
  const FIVE = ['building', 'old_session', 'failed', 'funds_stale', 'none_left'];
  /** The words only a finished board may use. */
  const FINISHED = /No qualified setup|check finished|0 qualified|None today|No stock passes today|No industry in trend/;
  it('N: they differ in the board line, in status card 3 and in the Top 10', async () => {
    const seen: string[][] = [];
    for (const k of FIVE) { await mount(C[k]); seen.push([text('ant-empty-head'), text('ant-board-state'), text('ant-top10-empty-state')]); }
    expect(seen.map((s) => s[2])).toEqual(['Building', 'Old session', 'Failed', 'Inputs missing', 'None today']);
    for (const i of [0, 1, 2]) expect(new Set(seen.map((s) => s[i])).size).toBe(5);
  });
  it.each(['building', 'old_session', 'failed'])('N: %s never uses the words of a finished zero', async (k) => {
    await mount(C[k]);
    expect(at('ant-view').textContent).not.toMatch(FINISHED);
    expect(screen.queryByTestId('ant-gates')).toBeNull();
    expect(within(at('ant-empty')).getByRole('button', { name: 'Try again' })).toBeTruthy();
    expect(within(at('ant-top10')).getByRole('button', { name: 'Try again' })).toBeTruthy();
  });
  it('building says it once on the board line', async () => {
    await mount(C.building);
    expect(text('ant-empty').match(/still building/gi)).toHaveLength(1);
    expect(text('ant-top10-empty')).toBe('SEPA Short Term list not ready: still building');
  });
  it('old session is amber and names both sessions; N: a failure is red and is never called old', async () => {
    await mount(C.old_session);
    expect([tone(BOARD), tone('ant-empty'), tone('ant-top10-empty-state')]).toEqual(['warn', 'warn', 'warn']);
    expect(text('ant-empty')).toContain(`it was built for session ${DASH_PRIOR}`);
    await mount(C.failed);
    expect([tone(BOARD), tone('ant-empty'), tone('ant-top10-empty-state')]).toEqual(['bad', 'bad', 'bad']);
    expect(text('ant-empty')).toContain('TimeoutError');
    expect(text('ant-empty')).not.toMatch(/session/);
  });
  it('a finished zero is grey, in the served words, with nothing named as not read', async () => {
    await mount(C.none_left);
    expect([tone(BOARD), tone('ant-empty'), tone('ant-top10-empty-state')]).toEqual(['none', 'none', 'none']);
    expect(text('ant-empty')).toBe('No qualified setup. no industry in trend.');
    expect(text('ant-top10-empty')).toBe('No stock passes today.');
    expect(text('ant-ind-empty')).toBe(ANT_WORDS.no_industry);
    expect(at('ant-view').textContent).not.toMatch(/Not read:/);
  });
  it('N: a failed load is an error with its reason and a retry, never a board; off and loading are not errors', async () => {
    await mount(C.error);
    expect(text('ant-error')).toContain(ANT_LOAD_ERROR);
    expect(text('ant-error')).toContain('TimeoutError');
    for (const id of ['ant-status', 'ant-empty', 'ant-cards', 'ant-top10']) expect(screen.queryByTestId(id)).toBeNull();
    body = C.none_left;
    fireEvent.click(within(at('ant-error')).getByRole('button', { name: 'Try again' }));
    await flush();
    expect(at('ant-status')).toBeTruthy();
    await mount(C.off);
    expect(screen.queryByTestId('ant-error')).toBeNull();
    cleanup();
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})));
    render(<MemoryRouter><AntonacciTab /></MemoryRouter>);
    expect(text('ant-loading')).toBe('Loading…');
    for (const id of ['ant-error', 'ant-status', 'ant-empty', 'ant-top10']) expect(screen.queryByTestId(id)).toBeNull();
  });
});

describe('an input was not read: amber with the served reason, never a finished zero', () => {
  const amber = () => { expect([tone(BOARD), tone('ant-empty')]).toEqual(['warn', 'warn']); expect(text('ant-empty-head')).toBe('Not decided: inputs missing.'); };
  it('the splits were not read', async () => {
    await mount(C.splits_not_read);
    amber();
    expect(text('ant-empty-gaps')).toContain('splits on file not read: TimeoutError');
    expect(text('ant-gate-eligibility')).toMatch(/not decided$/);
  });
  it('two industry funds have old bars: the board line, the industries, the funds and the Top 10 all say so', async () => {
    await mount(C.funds_stale);
    amber();
    expect(text('ant-empty-gaps')).toContain('2 of 5 industry funds: bars old or missing');
    expect([text('ant-ind-empty'), tone('ant-ind-empty')]).toEqual(['Not known: 2 of 5 industry funds: bars old or missing.', 'warn']);
    expect(text('ant-funds-gap')).toBe('2 funds not read');
    expect([text('ant-top10-gap'), tone('ant-top10-empty-state')]).toEqual(['Not read: fund not read 2', 'warn']);
  });
  it('the Short Term bars are of the session before: the board line and the Top 10 say so', async () => {
    await mount(C.sst_bars_old);
    amber();
    expect(text('ant-empty-gaps')).toContain(`Short Term bars stop at ${DASH_PRIOR}`);
    expect([text('ant-top10-gap'), tone('ant-top10-empty-state')]).toEqual([`Not read: Short Term bars stop at ${DASH_PRIOR}`, 'warn']);
  });
  it.each(['fund not read', 'no bars', '12-1 not known', 'dollar volume not known'])('the Top 10 left names out as "%s": its own empty line is amber', async (why) => {
    await mount(change('none_left', (r) => { r.top_watch.dropped = { 'fund not in trend': 298, [why]: 2 }; }));
    expect([text('ant-top10-empty-state'), tone('ant-top10-empty-state'), text('ant-top10-gap')]).toEqual(['Inputs missing', 'warn', `Not read: ${why} 2`]);
  });
});

// ── moved here from AntonacciFunds.test.tsx (it renders the whole page) ──────────────────────────────────────────────
describe('Trending funds on the tab', () => {
  const row = (symbol: string, group: string, name: string, m: number) => ({
    symbol, group, group_name: name, scope: 'narrow', trend_since: '2026-11-30', trend_since_on_or_before: false,
    mom_12_1: m, spy_12_1: 0.045, stop: 48.79, dist_to_stop_pct: 20.5, mapped_label: null, holdings: 'unverified',
  });
  const FUNDS = {
    as_of: '2026-12-24', n: 91, in_trend_n: 6, beat_spy_n: 4, reason: null, text: 'Funds only. No card uses this list.',
    rows: [row('BUG', 'cyber', 'Cybersecurity', 0.51), row('HACK', 'cyber', 'Cybersecurity', 0.459), row('XBI', 'biotech', 'Biotechnology', 0.35)],
    stale: [{ symbol: 'KRE', state: 'stale', reason: 'last bar 2026-08-14 is older than the session of 2026-12-24' }], not_in_cache: ['XYZ'],
  };
  it('sits between the swing cards and the leading industries', async () => {
    await mount({ ...clone(FX.good), funds: FUNDS });
    const ids = Array.from(at('ant-view').querySelectorAll('section')).map((s) => s.getAttribute('data-testid'));
    expect(ids.slice(0, 3)).toEqual(['ant-cards', 'ant-funds', 'ant-industries']);
  });
  it('N: the list changes nothing else on the page', async () => {
    const strip = () => { const v = at('ant-view').cloneNode(true) as Element; v.querySelector('[data-testid="ant-funds"]')?.remove(); return v.innerHTML; };
    await mount({ ...clone(FX.good), funds: FUNDS });
    expect(at('ant-funds')).toBeTruthy();
    const withFunds = strip();
    const bare = clone(FX.good) as Any;
    delete bare.funds;
    await mount(bare);
    expect(screen.queryByTestId('ant-funds')).toBeNull();
    expect(strip()).toBe(withFunds);
  });
  it('N: funds trend while the board is not decided: still no card, still the served reason', async () => {
    await mount({ ...clone((FX as Any).bill_not_loaded), funds: FUNDS });
    expect(at('ant-funds').textContent).toContain('BUG');
    expect(at('ant-empty').textContent).toContain('Not decided: inputs missing.');
    expect(at('ant-empty-reason').textContent).toBe('Treasury-bill rate not loaded');
    expect(screen.queryByTestId(/^ant-card-/)).toBeNull();
  });
});
