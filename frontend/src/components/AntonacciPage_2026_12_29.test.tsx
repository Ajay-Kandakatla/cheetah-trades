/* The Antonacci dashboard's page (spec antonacci-dash rev 2 §9 WP-2, 2026-12-29): status cards, the one status line, the key,
 * the order, the folds and what the lists are handed. The lists and the card are stand-ins here; their own files test them.
 * Every reply is made up (antonacciDashWorld). Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import SRC from './AntonacciTab.tsx?raw';
import { AntonacciTab } from './AntonacciTab';
import { DASH_AS_OF, DASH_PRIOR, dashCases } from './__fixtures__/antonacciDashWorld';
import { cssProblems } from '../test/antonacciCss';
import { ANTONACCI_CAVEAT_FALLBACK, ANTONACCI_PATH, type AntReply } from '../lib/antonacci';
import { SST_WARM_MAX_TRIES, SST_WARM_RETRY_MS } from '../hooks/useSepaShortTerm';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const got = vi.hoisted(() => ({ top10: [] as Any[], industries: [] as Any[], funds: [] as Any[], cards: [] as Any[] })); // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('./AntonacciTop10', () => ({ AntonacciTop10: (p: Any) => { got.top10.push(p); return <section data-testid="ant-top10" />; } }));
vi.mock('./AntonacciFunds', () => ({ AntonacciFunds: (p: Any) => { got.funds.push(p); return <section data-testid="ant-funds" />; }, LazyChart: () => null }));
vi.mock('./AntonacciIndustries', () => ({ AntonacciIndustries: (p: Any) => { got.industries.push(p); return <section data-testid="ant-industries" />; } }));
vi.mock('./AntonacciCard', () => ({ AntonacciCard: (p: Any) => { got.cards.push(p); return <div data-testid={`card-${p.card.symbol}`} />; } }));

const C = dashCases() as Record<string, Any>;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
let body: unknown;
const urls = () => (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
const store = vi.spyOn(Storage.prototype, 'setItem');
beforeEach(() => {
  for (const k of Object.values(got)) k.length = 0;
  store.mockClear();
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => clone(body) }) as unknown as Response));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });
async function mount(b: unknown) {
  cleanup();
  body = b;
  render(<MemoryRouter initialEntries={['/sepa?view=antonacci']}><AntonacciTab /></MemoryRouter>);
  await flush();
}
const at = (id: string) => screen.getByTestId(id);
const tone = (id: string) => at(id).dataset.antTone;
const last = (xs: Any[]) => xs[xs.length - 1];
const order = () => Array.from(at('ant-view').children).map((e) => e.getAttribute('data-testid'));
const change = (name: string, f: (r: Any) => void) => { const r = clone(C[name]); f(r); return r; };

/** A reply nobody has a word for. */
const ODD = change('live_shape', (r) => { r.empty_reason.code = 'something_new'; r.empty_reason.text = 'a new served reason'; });
const NQ = 'No qualified setup.';
const STATES: [string, unknown, string, string, string, string][] = [
  ['building', C.building, 'building', 'warn', 'Building, no result yet', 'Still building. No result yet.'],
  ['old_session', C.old_session, 'old_session', 'warn', 'Old session, not used', 'The Short Term list is from another session. No result yet.'],
  ['failed', C.failed, 'failed', 'bad', 'Short Term list failed', 'The Short Term list failed. This is an error, not an empty board.'],
  ['bill not loaded', C.live_shape, 'input_missing', 'warn', 'Inputs missing', 'Not decided: inputs missing.'],
  ['splits not read', C.splits_not_read, 'input_missing', 'warn', 'Inputs missing', 'Not decided: inputs missing.'],
  ['funds stale', C.funds_stale, 'input_missing', 'warn', 'Inputs missing', 'Not decided: inputs missing.'],
  ['old Short Term bars', C.sst_bars_old, 'input_missing', 'warn', 'Inputs missing', 'Not decided: inputs missing.'],
  ['waiting_check', C.waiting_check, 'waiting_check', 'warn', '0 qualified, waiting for a check', NQ],
  ['correction', C.market_blocked, 'market_blocked', 'bad', '0 qualified, market blocks', NQ],
  ['SPY below the bill', C.defensive, 'market_blocked', 'bad', '0 qualified, market blocks', NQ],
  ['none_left', C.none_left, 'none_left', 'none', '0 qualified, check finished', NQ],
  ['an unknown code', ODD, 'not_known', 'none', 'State not known', 'State not known.'],
];

describe('the state of the board', () => {
  it.each(STATES)('%s: tone, word, headline and the served reason', async (_n, b, state, t, word, headline) => {
    await mount(b);
    expect([tone('ant-status-board'), at('ant-board-state').textContent]).toEqual([t, word]);
    expect([tone('ant-empty'), at('ant-empty').dataset.antState, at('ant-empty-head').textContent]).toEqual([t, state, headline]);
    // building: the served "still building" is the headline's own first sentence, so it is not said twice
    expect(screen.queryByTestId('ant-empty-reason')?.textContent).toBe(state === 'building' ? undefined : (b as AntReply).empty_reason!.text);
  });
  it('the served reason is not said twice; N: a reason that says more is always shown', async () => {
    await mount(C.building);
    expect(at('ant-empty').textContent!.match(/still building/gi)).toHaveLength(1);
    expect(at('ant-empty').textContent).toMatch(/^Still building\. No result yet\. (Not read: [^.]+\. )?This page asks again/);
    await mount(change('building', (r) => { r.empty_reason.text = 'still building: the last try timed out'; }));
    expect(at('ant-empty-reason').textContent).toBe('still building: the last try timed out');
  });
  it('N: building, old session, failed, missing inputs and a finished zero never read alike', async () => {
    const seen: string[][] = [];
    for (const k of ['building', 'old_session', 'failed', 'live_shape', 'none_left']) {
      await mount(C[k]);
      seen.push([at('ant-board-state').textContent!, at('ant-empty-head').textContent!]);
    }
    expect(new Set(seen.map((x) => x[0])).size).toBe(5);
    expect(new Set(seen.map((x) => x[1])).size).toBe(5);
  });
  it.each(['building', 'old_session', 'failed', 'live_shape', 'splits_not_read'])('N: %s is not decided, so it never says "No qualified setup"', async (k) => {
    await mount(C[k]);
    expect(at('ant-view').textContent).not.toMatch(/No qualified setup|check finished/);
  });
  it('names what was not read; N: nothing is named when everything was', async () => {
    for (const [k, text] of [['splits_not_read', /^Not read: .*splits on file not read: TimeoutError/], ['funds_stale', /^Not read: 2 of 5 industry funds: bars old or missing/],
      ['sst_bars_old', new RegExp(`^Not read: .*Short Term bars stop at ${DASH_PRIOR}`)]] as const) {
      await mount(C[k]);
      expect(at('ant-empty-gaps').textContent).toMatch(text);
    }
    await mount(C.none_left);
    expect(screen.queryByTestId('ant-empty-gaps')).toBeNull();
  });
  it('N: one industry qualifies and another in trend is not verified = never "check finished", and it says so', async () => {
    await mount(change('none_left', (r) => { r.industries_qualifying_n = 1; r.industries_unverified_in_trend_n = 1; }));
    expect([tone('ant-status-board'), at('ant-board-state').textContent]).toEqual(['warn', 'Inputs missing']);
    expect(at('ant-empty-gaps').textContent).toBe('Not read: 1 in trend, holdings not verified.');
    expect(at('ant-view').textContent).not.toMatch(/No qualified setup|check finished/);
  });
  it('N: every fund in trend unverified: the fold prints "not decided" five times and no zero', async () => {
    await mount(change('live_shape', (r) => { r.empty_reason.code = 'in_trend_holdings_unverified'; }));
    const said = ['industry', 'momentum', 'eligibility', 'structure', 'deal_check'].map((k) => at(`ant-gate-${k}`).querySelector('b')!.textContent);
    expect(said).toEqual(Array(5).fill('not decided'));
  });
  it('a missing reason says so; N: no board word is made up', async () => {
    await mount(C.missing);
    expect(at('ant-board-state').textContent).toBe('State not known');
    expect(at('ant-empty-reason').textContent).toBe('Reason not served');
    expect(at('ant-view').textContent).not.toMatch(/NaN|undefined|null/);
  });
  it('building says how long the page asks by itself, from the hook\'s own numbers; N: no other state does', async () => {
    await mount(C.building);
    expect(at('ant-empty-again').textContent).toBe(`This page asks again by itself for about ${(SST_WARM_RETRY_MS * SST_WARM_MAX_TRIES) / 60000} minutes. After that, tap Try again.`);
    await mount(C.old_session);
    expect(screen.queryByTestId('ant-empty-again')).toBeNull();
  });
});

describe('try again', () => {
  it.each(['building', 'old_session', 'failed'])('%s: a button here even when the reply has no Top 10; it asks the same address', async (k) => {
    await mount(change(k, (r) => { delete r.top_watch; }));
    expect(screen.queryByTestId('ant-top10')).toBeNull();
    expect(at('ant-empty').getAttribute('role')).toBe('status');
    fireEvent.click(within(at('ant-empty')).getByRole('button', { name: 'Try again' }));
    await flush();
    expect(urls()).toHaveLength(2);
    expect(new Set(urls()).size).toBe(1);
  });
  it.each(['live_shape', 'none_left', 'market_blocked', 'waiting_check'])('N: %s has no button and is not announced', async (k) => {
    await mount(C[k]);
    expect(within(at('ant-empty')).queryByRole('button')).toBeNull();
    expect(at('ant-empty').getAttribute('role')).toBeNull();
  });
});

describe('order', () => {
  const top = ['ant-subtitle', 'ant-header', 'ant-reads', 'ant-caveat', 'ant-status'];
  it('a served card: Qualified above the Top 10, and no status line', async () => {
    await mount(C.qualified);
    expect(order()).toEqual([null, ...top, 'ant-key', 'ant-cards', 'ant-top10', 'ant-market-fold', 'ant-gates', 'ant-funds', 'ant-industries', 'ant-info', 'ant-universe']);
    expect(got.cards.map((p) => p.card.symbol)).toEqual(C.qualified.cards.map((c: Any) => c.symbol));
    expect(last(got.cards).chart.symbol).toBe(last(C.qualified.cards).symbol);
  });
  it('N: no card: no Qualified section at all, one line, and the Top 10 leads', async () => {
    await mount(C.live_shape);
    expect(order()).toEqual([null, ...top, 'ant-empty', 'ant-key', 'ant-top10', 'ant-market-fold', 'ant-gates', 'ant-funds', 'ant-industries', 'ant-info', 'ant-universe']);
    expect(at('ant-view').textContent).not.toMatch(/Qualified swing candidates|Top Swing Candidates/);
  });
  it('the deal fold comes right after the Top 10, open; the others are closed', async () => {
    await mount(C.waiting_check);
    const o = order();
    expect(o[o.indexOf('ant-top10') + 1]).toBe('ant-deal-fold');
    expect((at('ant-deal-fold') as HTMLDetailsElement).open).toBe(true);
    for (const id of ['ant-market-fold', 'ant-gates', 'ant-info', 'ant-universe']) expect((at(id) as HTMLDetailsElement).open).toBe(false);
  });
  it('N: the status row is a group, not a section', async () => {
    await mount(C.live_shape);
    expect([at('ant-status').tagName, at('ant-status').getAttribute('role'), at('ant-status').children.length]).toEqual(['DIV', 'group', 3]);
  });
});

describe('the status cards', () => {
  it('both reads passed and two cards: three greens, the served count in front', async () => {
    await mount(C.qualified);
    expect(['ant-status-spy', 'ant-status-house', 'ant-status-board'].map(tone)).toEqual(['good', 'good', 'good']);
    expect(at('ant-board-state').textContent).toBe('2 qualified');
    expect(at('ant-status-spy').textContent).toContain('SPY 12-1 +6.0% · bill +3.0%');
    expect(at('ant-status-spy').textContent).not.toMatch(/No card can qualify/);
  });
  it('more qualified than shown: the count is the served one', async () => {
    await mount(change('qualified', (r) => { r.qualified_n = 7; r.not_shown_over_max = 5; }));
    expect(at('ant-board-state').textContent).toBe('7 qualified');
    expect(at('ant-cards').textContent).toMatch(/5 more qualified, not shown/);
  });
  it('N: the bill is not loaded: amber, says so, and is never green', async () => {
    await mount(C.live_shape);
    expect(tone('ant-status-spy')).toBe('warn');
    expect(at('ant-read-spy').textContent).toBe('SPY vs bill not known (Treasury-bill rate not loaded)');
    expect(at('ant-status-spy').textContent).toMatch(/bill n\/a.*No card can qualify until this is known\./);
  });
  it('N: a "risk_on" without its two numbers, and a house read of no known word, are amber', async () => {
    await mount(C.missing);
    expect([tone('ant-status-spy'), tone('ant-status-house')]).toEqual(['warn', 'warn']);
    expect(at('ant-status-house').textContent).toMatch(/until this is read\./);
  });
  it('a decided block is red and says which', async () => {
    await mount(C.market_blocked);
    expect(tone('ant-status-house')).toBe('bad');
    expect(at('ant-status-house').textContent).toMatch(/No card can qualify in a correction\./);
    await mount(C.defensive);
    expect(tone('ant-status-spy')).toBe('bad');
    expect(at('ant-status-spy').textContent).toMatch(/while SPY is below the bill\./);
  });
  it('the Short Term date: amber when older than the board, grey when not served', async () => {
    const line = () => at('ant-status-board').querySelector<HTMLElement>('.ant-status-line')!;
    await mount(C.live_shape);
    expect([line().textContent, line().dataset.antTone]).toEqual([`Short Term list as of ${DASH_AS_OF}`, undefined]);
    await mount(C.sst_bars_old);
    expect([line().textContent, line().dataset.antTone]).toEqual([`Short Term list as of ${DASH_PRIOR}`, 'warn']);
    await mount(C.building);
    expect([line().textContent, line().dataset.antTone]).toEqual(['Short Term list date: not served', 'none']);
  });
  it('N: the pool is a size: no percent beside it, no "of"; coverage is "not served here"', async () => {
    for (const k of ['live_shape', 'building', 'qualified']) {
      await mount(C[k]);
      const t = at('ant-status-board').textContent!;
      expect(t).toContain(`Pool: ${C[k].universe.n} stocks (its size, not progress)`);
      expect(t).toContain('Scan coverage: not served here');
      expect(t).not.toMatch(/%|\d+ (of|\/) \d+/);
    }
  });
  it('cards with a gap: green, and the gap is named in amber', async () => {
    await mount(change('qualified', (r) => { r.splits_reason = 'splits on file not read: TimeoutError'; }));
    const l = last(Array.from(at('ant-status-board').querySelectorAll('.ant-status-line'))) as HTMLElement;
    expect([l.textContent, l.dataset.antTone]).toEqual(['Not read: splits on file not read: TimeoutError', 'warn']);
  });
  it('N: with no card served nothing on the board card is green', async () => {
    for (const [, b] of STATES) { await mount(b); expect(tone('ant-status-board')).not.toBe('good'); }
  });
});

describe('the key', () => {
  it('green is named for a pass and a qualified card; each colour has its own mark and no edge is claimed', async () => {
    await mount(C.live_shape);
    const words = Array.from(at('ant-key').querySelectorAll<HTMLElement>('.ant-key-word'));
    expect(words.map((w) => w.dataset.antTone)).toEqual(['good', 'setup', 'warn', 'bad', 'none']);
    expect(new Set(words.map((w) => w.dataset.icon)).size).toBe(5);
    expect(at('ant-key').textContent).toMatch(/^Green: qualified card, or a market check passed \(not a signal\) · Blue: setup ready, watch only · Amber: watch, or not known yet · Red: /);
    expect(at('ant-key').textContent).not.toMatch(/teal|buy/i);
  });
});

describe('what the lists are handed', () => {
  it.each([['building', 'building'], ['old_session', 'old_session'], ['failed', 'failed'], ['live_shape', undefined], ['none_left', undefined], ['qualified', undefined]])(
    '%s: the Top 10 gets wait=%s, and a retry only while the Short Term list is not ready', async (k, wait) => {
      await mount(C[k]);
      const p = last(got.top10);
      expect([p.wait, p.gap, typeof p.onRetry]).toEqual([wait, null, wait ? 'function' : 'undefined']);
      expect(p.top).toEqual(C[k].top_watch);
      if (wait) { act(() => p.onRetry()); await flush(); expect(new Set(urls()).size).toBe(1); expect(urls()).toHaveLength(2); }
    });
  it('the gaps go to the list they belong to', async () => {
    await mount(C.sst_bars_old);
    expect([last(got.top10).gap, last(got.industries).gap]).toEqual([`Short Term bars stop at ${DASH_PRIOR}`, null]);
    await mount(C.funds_stale);
    expect([last(got.top10).gap, last(got.industries).gap]).toEqual([null, '2 of 5 industry funds: bars old or missing']);
  });
  it('the served rows go through untouched', async () => {
    await mount(C.qualified);
    expect(last(got.funds).funds).toEqual(C.qualified.funds);
    const p = last(got.industries);
    expect([p.rows, p.qualifyingN, p.unverifiedN]).toEqual([C.qualified.industries, 4, 0]);
  });
  it('N: a reply with no top_watch key draws no Top 10', async () => {
    await mount(change('live_shape', (r) => { delete r.top_watch; }));
    expect(got.top10).toHaveLength(0);
  });
});

describe('the folds', () => {
  it('blocked by the market: red on a correction and below the bill; the row keeps its words and its link', async () => {
    for (const k of ['market_blocked', 'defensive']) { await mount(C[k]); expect(tone('ant-market-fold')).toBe('bad'); }
    await mount(C.market_blocked);
    expect(at('ant-market-fold').querySelector('summary')!.textContent).toBe('Blocked only by the market (2)');
    const r = C.market_blocked.folds.blocked_by_market[0];
    const row = at(`ant-market-${r.symbol}`);
    expect(row.textContent).toBe(`${r.symbol} · SST-5W · pivot 34.00 · stop 31.96 · Buy-ready if clear · stopped by: house market in correction · deal checked: none as target`);
    expect(within(row).getByTestId('sst-detail-link').getAttribute('href')).toMatch(new RegExp(`/sepa/${r.symbol}`));
  });
  it('N: amber, not red, when the market was not read; grey when the fold is empty', async () => {
    await mount(change('market_blocked', (r) => { r.reads.house_market = { state: 'unknown', reason: 'not read' }; }));
    expect(tone('ant-market-fold')).toBe('warn');
    await mount(C.live_shape);
    expect(tone('ant-market-fold')).toBe('none');
  });
  it('an unchecked deal is marked amber on its row; N: a checked one is not, and a missing one never reads as checked', async () => {
    await mount(C.waiting_check);
    expect(tone('ant-deal-fold')).toBe('warn');
    const flag = (id: string) => within(at(id)).getByTestId('ant-deal-text').querySelector<HTMLElement>('.ant-flag');
    expect([flag('ant-deal-ZQCA')!.dataset.antTone, flag('ant-deal-ZQCA')!.textContent]).toEqual(['warn', 'deal not checked']);
    await mount(change('market_blocked', (r) => { r.folds.blocked_by_market[1].deal = null; }));
    expect(flag('ant-market-ZQCA')).toBeNull();
    expect(flag('ant-market-ZQDO')!.textContent).toBe('deal not checked');
  });
  it('the pool gate by gate: after the missing bill nothing reads as a zero', async () => {
    await mount(change('live_shape', (r) => { r.empty_reason.counts.industry = 2; }));
    const rows = Array.from(at('ant-gates').querySelectorAll('li')).map((l) => [l.dataset.testid, l.querySelector('b')!.textContent]);
    expect(rows[0]).toEqual(['ant-gate-names', '600']);
    expect(rows.slice(2, 6).map((r) => r[1])).toEqual(Array(4).fill('not decided'));
    expect(last(rows)).toEqual(['ant-gate-names_not_read', '600']);
  });
  it.each(['building', 'old_session', 'failed', 'missing'])('N: %s draws no gate fold', async (k) => {
    await mount(C[k]);
    expect(screen.queryByTestId('ant-gates')).toBeNull();
  });
  it('the one-sector warning is amber and stands in words', async () => {
    await mount(C.long_words);
    expect(at('ant-concentration-warning').textContent).toBe(C.long_words.concentration.warning);
    expect(at('ant-concentration-warning').querySelector<HTMLElement>('.ant-flag')!.dataset.antTone).toBe('warn');
  });
});

describe('the top lines', () => {
  it('as-of, basis and the read time in ET; the two market reads live in their cards', async () => {
    await mount(C.live_shape);
    expect(at('ant-reads').textContent).toBe(`As of ${DASH_AS_OF} · price return (no dividends) · read 6:26 PM ET`);
    expect(at('ant-read-spy').closest('[data-testid="ant-status-spy"]')).not.toBeNull();
  });
  it('N: no as-of reads "not known" in amber; an unreadable or date-only stamp prints no time', async () => {
    await mount(C.missing);
    expect(at('ant-reads').textContent).toBe('As of not known · basis n/a');
    expect(at('ant-reads').querySelector<HTMLElement>('.ant-flag')!.dataset.antTone).toBe('warn');
    for (const built_at of ['soon', DASH_AS_OF, null]) {
      await mount(change('live_shape', (r) => { r.built_at = built_at; }));
      expect(at('ant-reads').textContent).not.toMatch(/read /);
    }
  });
  it('the short caveat on the page, the served one whole in the info fold', async () => {
    await mount(C.live_shape);
    expect(at('ant-caveat').textContent).toBe(ANTONACCI_CAVEAT_FALLBACK);
    expect(at('ant-info').textContent).toContain(C.live_shape.info.caveat);
  });
  it('N: a served caveat with one more sentence is printed whole', async () => {
    const text = `${C.live_shape.info.caveat} One more thing.`;
    await mount(change('live_shape', (r) => { r.info.caveat = text; }));
    expect(at('ant-caveat').textContent).toBe(text);
  });
  it('N: loading, off and error have no status card and no status line, and keep the caveat', async () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})));
    render(<MemoryRouter><AntonacciTab /></MemoryRouter>);
    expect(at('ant-loading').textContent).toBe('Loading…');
    expect(at('ant-loading').querySelector('[aria-hidden="true"]')!.children).toHaveLength(3);
    expect(screen.queryByTestId('ant-status')).toBeNull();
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => clone(body) }) as unknown as Response));
    for (const [k, id] of [['off', 'ant-off'], ['error', 'ant-error']]) {
      await mount(C[k]);
      expect(at(id)).toBeTruthy();
      for (const x of ['ant-status', 'ant-empty', 'ant-key', 'ant-cards']) expect(screen.queryByTestId(x)).toBeNull();
      expect(at('ant-caveat').textContent).toBe(ANTONACCI_CAVEAT_FALLBACK);
    }
  });
});

describe('reads, writes and source', () => {
  it('N: one request, the board\'s own, and nothing stored, in every state', async () => {
    for (const k of Object.keys(C)) {
      (fetch as unknown as ReturnType<typeof vi.fn>).mockClear();
      await mount(C[k]);
      expect(urls(), k).toHaveLength(1);
      expect(urls()[0].endsWith(ANTONACCI_PATH), k).toBe(true);
      expect(at('ant-view').textContent, k).not.toMatch(/NaN|undefined|\bnull\b/);
    }
    expect(store).not.toHaveBeenCalled();
  });
  it('N: no re-ranking, no fetch, no store, no faded or tiny text in the page\'s source', () => {
    const code = SRC.replace(/\/\*[\s\S]*?\*\//g, '');
    expect(code).not.toMatch(/\.sort\(|fetch\(|localStorage|opacity|bounce/i);
    expect(code).not.toMatch(/fontSize: '0\.[0-6]\d*rem'|fontSize: '0\.7[0-4]\d*rem'/);
  });
  it('the sheet breaks no rule', () => { expect(cssProblems('antonacciPage.css')).toEqual([]); });
});
