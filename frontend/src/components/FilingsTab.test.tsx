/* 📑 Filings tab (2026-12-16, spec `filings` §3.6, WP-C). Ajay 2026-12-16: "track all the filings by this channels
 * notification ... add them to a new tab and track their progress" · "please have themes for them if they are in hot
 * sectors ... with all the attributes we have in hot sectors like sales and eps and quality score and explosive growth".
 *
 * The component with fetch stubbed and a payload HAND-BUILT to the §3.5 shape (row keys, px keys, counts, window,
 * poll). Positives: day groups with the served count line, chips with served counts, the 🔥 Hottest fund cells, the
 * TickerLink, the group's three legs. NEGATIVES throughout: blank price cells never print 0 or a dash, a sell is never
 * a buy, a several-symbol post is three rows and one post, a theme-hot / sector-cold name gets no hot-sector chip, the
 * paging, the refreshing re-fetch and its cap, the stale class, the sort stays inside a day, a non-https link, the
 * layout, no email literal and none of the four words in the sources. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import FilingsTab from './FilingsTab';
import { HS_FUND_KEYS, HsFundCell, tone } from './HottestSectors';
import type { HsFundKey, HsFundRow } from './HottestSectors';
import { FILINGS_PATH, FT_FAST_POLLS_MAX, FT_HOT_LABEL } from '../lib/filings';
import type { FtPayload, FtRow } from '../lib/filings';
import { HS_MAX_SORT_KEYS } from '../lib/hottestSort';
import { _resetGrowthTagsCache } from '../hooks/useGrowthTags';

const FUND = {
  sales_yoy: 42.1, sales_prior_yoy: 30.2, sales_accelerating: true, sales_tier: 'explosive', period_ok: true,
  q_eps_yoy: 120, net_margin: 12.5, margin_expanding: true, eq_score: 81, eq_tier: 'strong', code_33: true,
  inventory_flag: false, next_earnings: '2027-02-10', earnings_when: 'AMC',
};
const HEAT_HOT = {
  tone: 'hot', grain: 'industry', group: 'Biotechnology', rel_1d: 0.8, rel_5d: 3.4, rel_21d: -1.2, heat_window: '5d',
  percentile: 92, thin: false, n: 40, as_of: '2026-12-16', bench: 'RSP',
  text: `${FT_HOT_LABEL} · Biotechnology +3.4% vs RSP (5d)`,
};
const HEAT_NEUTRAL = { ...HEAT_HOT, tone: 'neutral', group: 'Industrial Machinery', rel_1d: -0.4, rel_5d: 0.2,
                       rel_21d: 0, text: '— sector flat · Industrial Machinery +0.2% vs RSP (5d)' };

const base = (row_id: string, extra: Partial<FtRow>): FtRow => ({
  row_id, id: Number(row_id.split(':')[0]), of_post: 1, posted_at: '2026-12-17T15:05:00Z', posted_epoch: 1797519900,
  time_et: '10:05', day_et: '2026-12-17', kind: 'insider_buy', cluster: false, what: 'Bought',
  symbol: row_id.split(':')[1] ?? null, symbols: row_id.split(':')[1] ? [row_id.split(':')[1]] : [],
  who: 'Director', insiders_n: null, forms_n: null, filed_text: null, shares: null, value_usd: null,
  insider_price: null, insider_gap_pct: null, link: 'https://filingtracker.ai/filing/1', link_host: 'filingtracker.ai',
  body: 'body', px: null, sector: null, industry: null, theme: null, heat: null, hot: false, theme_heat: null,
  theme_hot: false, fund: null, market_cap: null, small_cap: null, float: null, ...extra,
});

const NXGL = base('101:NXGL', {
  shares: 14_700, value_usd: 82_900, insider_price: 5.5, insider_gap_pct: 102.21,
  px: { post: 2.72, post_first: 2.72, post_at_text: '12-17 10:04 ET', post_age_sec: 5, post_reason: null, st_stamp: 2.71,
        now: 2.9, now_kind: 'rth', now_at_text: '12-17 11:00 ET', now_reason: null, pct: 6.62, pct_reason: null,
        hi: 3.0, hi_pct: 10.29, hi_on: '2026-12-17', lo: 2.6, lo_pct: -4.41, lo_on: '2026-12-17',
        through_text: 'read 12-17 11:00 ET', sessions: 1, tracking: 'live' },
  sector: 'Healthcare', industry: 'Biotechnology', heat: HEAT_HOT, hot: true, fund: FUND, market_cap: 50e6,
  small_cap: true, float: { shares: 12_300_000, as_of: '2026-12-15', stale: false },
});
const RCUS = base('102:RCUS', {
  posted_epoch: 1797517800, time_et: '09:30', kind: 'insider_sell', what: 'Sold', who: 'CFO', shares: 4261,
  value_usd: 62_200, insider_price: 14.59, insider_gap_pct: -1.5,
  px: { post: 14.81, post_first: 14.81, post_at_text: '12-17 09:29 ET', post_age_sec: 5700, post_reason: null,
        st_stamp: 14.59, now: null, now_kind: null, now_at_text: null, now_reason: 'no_price', pct: null,
        pct_reason: 'no_trade_since_post', hi: null, hi_pct: null, hi_on: null, lo: null, lo_pct: null, lo_on: null,
        through_text: 'read 12-17 09:40 ET', sessions: 0, tracking: 'live' },
  market_cap: null, small_cap: null,
});
const multi = (sym: string, extra: Partial<FtRow>): FtRow => base(`103:${sym}`, {
  posted_epoch: 1797451200, time_et: '15:00', day_et: '2026-12-16', posted_at: '2026-12-16T20:00:00Z',
  kind: 'other', what: 'Other', who: null, of_post: 3, symbols: ['HOOD', 'SYM', 'TDW'],
  body: '$HOOD $SYM $TDW three names in one video short', link: null, link_host: null, ...extra,
});
const pxLive = (pct: number | null, now = 10) => ({
  post: 10, post_first: 10, post_at_text: '12-16 14:59 ET', post_age_sec: 30, post_reason: null, st_stamp: null,
  now, now_kind: 'afterhours', now_at_text: '12-16 19:00 ET', now_reason: null, pct,
  pct_reason: pct === null ? 'no_trade_since_post' : null, hi: 12, hi_pct: 20, hi_on: '2026-12-16', lo: 9, lo_pct: -10,
  lo_on: '2026-12-16', through_text: 'read 12-16 20:01 ET', sessions: 1, tracking: 'live',
});
const HOOD = multi('HOOD', { theme: 'crypto', theme_heat: { group: 'crypto', tone: 'cold', text: 'crypto -2.0% vs RSP (5d)' },
                             theme_hot: false, sector: 'Financial Services', industry: 'Capital Markets',
                             heat: { ...HEAT_NEUTRAL, group: 'Capital Markets' }, px: pxLive(5) });
const SYM = multi('SYM', { theme: 'robotics', theme_heat: { group: 'robotics', tone: 'hot', text: 'robotics +4.1% vs RSP (5d)' },
                           theme_hot: true, hot: false, sector: 'Industrials', industry: 'Industrial Machinery',
                           heat: HEAT_NEUTRAL, px: pxLive(null) });
const TDW = multi('TDW', { hot: true, heat: { ...HEAT_HOT, group: 'Oil & Gas Equipment' }, sector: 'Energy',
                           industry: 'Oil & Gas Equipment', px: pxLive(-3, 9.7), market_cap: 3.1e9, small_cap: false });
const NOSYM = base('104', {
  posted_epoch: 1797440400, time_et: '12:00', day_et: '2026-12-16', kind: 'weird_kind', what: 'Weird', symbol: null,
  symbols: [], who: null, body: 'A post with no cashtag at all', link: 'http://insecure.example/x', link_host: 'insecure.example',
  px: { post: null, post_reason: 'no_symbol', now: null, now_reason: 'no_price', pct: null, pct_reason: 'no_price_at_post',
        hi: null, lo: null, tracking: 'live' },
});
const ENDED = base('105:ABC', {
  posted_epoch: 1797429600, time_et: '09:00', day_et: '2026-12-16', kind: 'cluster_buy', cluster: true, what: 'Cluster buy',
  insider_price: 2.1, insider_gap_pct: 5,
  px: { post: 40, post_first: 2, post_at_text: '12-16 08:59 ET', post_age_sec: 60, post_reason: null, st_stamp: 2.05,
        now: 45, now_kind: 'tracking_ended', now_at_text: '12-30 19:59 ET', now_reason: null, pct: 12.5, pct_reason: null,
        hi: 46, hi_pct: 15, hi_on: '2026-12-29', lo: 39, lo_pct: -2.5, lo_on: '2026-12-17',
        through_text: 'tracked to 12-30, 10 sessions', sessions: 10, tracking: 'ended' },
  fund: { ...FUND, q_eps_yoy: null }, market_cap: 400e6, small_cap: true,
  float: { shares: 8_000_000, as_of: '2026-11-01', stale: true },
});

const POLL_OK = {
  status: 'ok', stale: false, refreshing: false, reason: null, reason_code: null, last_ok_at: '2026-12-17T16:15:00Z',
  last_ok_text: '11:15', gap_texts: [], refresh_sec: 900, retry_after_sec: null,
  text: 'Read from StockTwits @FilingTracker · last read 11:15 ET',
};
function payload(over: Partial<FtPayload> = {}): FtPayload {
  return {
    tab: 'filings', label: '📑 Filings',
    note: 'What StockTwits @FilingTracker posted in the last 10 sessions (2026-12-16 to 2026-12-17) and where price went after each post. A list — nothing here is measured.',
    as_of: { built_at_text: '11:16 ET', prices_text: 'Prices read 11:16 ET · 04:00–20:00 ET prints only', heat_as_of: '2026-12-16' },
    poll: { ...POLL_OK },
    window: { sessions: 10, first_day: '2026-12-16', last_day: '2026-12-17', latest: true, older_end: null, floor_day: '2026-12-16' },
    days: [
      { day: '2026-12-17', label: 'Thu 12-17', n: 2, counts: {}, text: '2 posts: 1 buys, 0 cluster buys, 1 sells, 0 other' },
      { day: '2026-12-16', label: 'Wed 12-16', n: 3, counts: {}, text: '3 posts: 0 buys, 1 cluster buys, 0 sells, 2 other' },
    ],
    rows: [NXGL, RCUS, HOOD, SYM, TDW, NOSYM, ENDED],
    counts: { posts: { insider_buy: 1, cluster_buy: 1, insider_sell: 1, other: 2, total: 5 },
              names: { total: 6, hot: 2, theme_hot: 1, hot_any: 3, small_cap: 2, cap_unknown: 3 } },
    small_cap: { usd: 700_000_000, label: 'Under $700M' },
    quality_info: null,
    coverage: { names: 6, fund: 2, cap: 4, float: 2, float_fresh: 1, sector: 5, heat: 5, hot: 2, theme: 2, theme_hot: 1 },
    ...over,
  };
}

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
type Answer = FtPayload | 'fail';
/** fetch stub: /growth/tags answers an empty board; the filings GET answers the queue (the last entry repeats). */
function stub(queue: Answer[]) {
  const calls: string[] = [];
  const f = vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    if (url.includes('/growth/tags')) {
      return { ok: true, status: 200, json: async () => ({ tags: {} }) } as unknown as Response;
    }
    calls.push(url);
    const a = queue.length > 1 ? queue.shift()! : queue[0];
    if (a === 'fail') return { ok: false, status: 500, json: async () => ({}) } as unknown as Response;
    return { ok: true, status: 200, json: async () => clone(a) } as unknown as Response;
  });
  vi.stubGlobal('fetch', f);
  return calls;
}
/* tsc-safe source read (the GajjalaBoard.broker_section.test precedent): vitest serves a `.css?raw` import empty. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const root = (globalThis as any).process?.cwd?.() || '.';
  return (mod?.default || mod).readFileSync(`${root}/${rel}`, 'utf8');
}
const flush = async (ms = 0) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };
async function mount(queue: Answer[]) {
  const calls = stub(queue);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=filings']}><FilingsTab /></MemoryRouter>);
  await screen.findByTestId('ft-poll');
  return { ...r, calls };
}
async function mountFake(queue: Answer[]) {
  vi.useFakeTimers();
  const calls = stub(queue);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=filings']}><FilingsTab /></MemoryRouter>);
  await flush();
  return { ...r, calls };
}
const cell = (key: string, rowId: string) => screen.getByTestId(`ft-cell-${key}-${rowId}`);
const rowIds = () => Array.from(document.querySelectorAll('[data-testid^="ft-row-"]'))
  .map((el) => (el.getAttribute('data-testid') || '').replace('ft-row-', ''));
const bodySeq = () => Array.from(document.querySelectorAll('table.ft-table tbody tr'))
  .map((el) => el.getAttribute('data-testid') || '');
const PRICE_KEYS = ['post', 'now', 'pct', 'hilo'] as const;

beforeEach(() => { _resetGrowthTagsCache(); });
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('📑 positives', () => {
  it('day groups newest first, each with its served count line; rows newest first inside a day', async () => {
    await mount([payload()]);
    expect(bodySeq()).toEqual([
      'ft-day-2026-12-17', 'ft-row-101:NXGL', 'ft-row-102:RCUS',
      'ft-day-2026-12-16', 'ft-row-103:HOOD', 'ft-row-103:SYM', 'ft-row-103:TDW', 'ft-row-104', 'ft-row-105:ABC']);
    expect(screen.getByTestId('ft-day-2026-12-17').textContent).toContain('Thu 12-17');
    expect(screen.getByTestId('ft-day-text-2026-12-17').textContent).toBe('2 posts: 1 buys, 0 cluster buys, 1 sells, 0 other');
    expect(screen.getByTestId('ft-day-text-2026-12-16').textContent).toBe('3 posts: 0 buys, 1 cluster buys, 0 sells, 2 other');
  });

  it('chips carry the served counts (posts for kinds, names for hot / small cap)', async () => {
    await mount([payload()]);
    expect(screen.getByTestId('ft-chip-insider_buy').textContent).toBe('Buys 1');
    expect(screen.getByTestId('ft-chip-cluster_buy').textContent).toBe('Cluster buys 1');
    expect(screen.getByTestId('ft-chip-insider_sell').textContent).toBe('Sells 1');
    expect(screen.getByTestId('ft-chip-other').textContent).toBe('Other 2');
    expect(screen.getByTestId('ft-chip-hot').textContent).toBe('🔥 Hot sector or theme · 3 names');
    expect(screen.getByTestId('ft-chip-small').textContent).toBe('Under $700M · 2 names');
  });

  it('fund cells are 🔥 Hottest HsFundCell, byte for byte', async () => {
    await mount([payload()]);
    for (const k of HS_FUND_KEYS) {
      const own = render(<table><tbody><tr>
        <HsFundCell k={k as HsFundKey} r={FUND as unknown as HsFundRow} symbol="NXGL" testId={`ft-cell-${k}-101:NXGL`} />
      </tr></tbody></table>);
      const ref = own.container.querySelector('td')!;
      const got = screen.getAllByTestId(`ft-cell-${k}-101:NXGL`)[0];
      expect(got.outerHTML, k).toBe(ref.outerHTML);
      own.unmount();
    }
  });

  it('Symbol is a TickerLink to the stock page', async () => {
    await mount([payload()]);
    const a = within(cell('symbol', '101:NXGL')).getByRole('link', { name: 'NXGL' });
    expect(a.getAttribute('href')).toMatch(/^\/sepa\/NXGL\?/);
    // NEG (main-session 2026-12-16): the stock page has no 'filings' tab (lib/sepaTabs resolveSepaTab) — the link
    // carries no ?tab= and opens on the house default tab.
    expect(a.getAttribute('href')).not.toMatch(/[?&]tab=/);
    expect(a.className).toContain('tk-link');
  });

  it("the group's legs line prints today / 5d / 21d in tone() classes with the group's title", async () => {
    await mount([payload()]);
    const legs = screen.getByTestId('ft-cell-theme-101:NXGL-legs');
    expect(legs.textContent).toBe('today +0.8% · 5d +3.4% · 21d -1.2%');
    const spans = legs.querySelectorAll('span');
    expect(Array.from(spans).map((s) => s.className)).toEqual([tone(0.8), tone(3.4), tone(-1.2)]);
    expect(legs.getAttribute('title')).toBe("Biotechnology: the group's own legs vs RSP");
  });

  it('price cells print the served numbers', async () => {
    await mount([payload()]);
    expect(cell('post', '101:NXGL').textContent).toBe('2.725 s before');
    expect(cell('now', '101:NXGL').textContent).toBe('2.9012-17 11:00 ET');
    expect(cell('pct', '101:NXGL').textContent).toBe('+6.62%');
    expect(cell('pct', '101:NXGL').className).toContain(tone(6.62));
    expect(cell('hilo', '101:NXGL').textContent).toBe('3.00 / 2.60+10.29% / -4.41%');
    expect(cell('market_cap', '101:NXGL').textContent).toBe('$50.0M');
    expect(cell('float', '101:NXGL').textContent).toBe('12.3M');
  });
});

describe('📑 What cell and the kinds', () => {
  it('NEG a sell renders "Sold" with the sell chip and the Buys chip hides it', async () => {
    await mount([payload()]);
    const w = screen.getByTestId('ft-what-102:RCUS');
    expect(w.textContent).toBe('Sold');
    expect(w.className).toContain('ft-sell');
    expect(screen.getByTestId('ft-what-101:NXGL').className).not.toContain('ft-sell');
    fireEvent.click(screen.getByTestId('ft-chip-insider_buy'));
    expect(rowIds()).toEqual(['101:NXGL']);
  });

  it('NEG an unknown kind renders as Other (muted, body in title and in Who)', async () => {
    await mount([payload()]);
    const w = screen.getByTestId('ft-what-104');
    expect(w.textContent).toBe('Other');
    expect(w.className).toContain('ft-other');
    expect(w.getAttribute('title')).toBe('A post with no cashtag at all');
    expect(cell('who', '104').textContent).toBe('A post with no cashtag at all');
    fireEvent.click(screen.getByTestId('ft-chip-other'));
    expect(rowIds()).toEqual(['103:HOOD', '103:SYM', '103:TDW', '104']);
  });

  it("NEG insider's gap is neutral for both signs", async () => {
    await mount([payload()]);
    const up = screen.getByTestId('ft-gap-101:NXGL');
    const dn = screen.getByTestId('ft-gap-102:RCUS');
    expect(up.textContent).toBe('+102.21% vs price at post');
    expect(dn.textContent).toBe('-1.50% vs price at post');
    for (const g of [up, dn]) {
      expect(g.className).toContain('ft-neutral');
      expect(g.className).not.toMatch(/hs-up|hs-dn/);
    }
  });
});

describe('📑 blanks (price cells only) [C11b]', () => {
  it('NEG blank pct / Now / High-Low: EMPTY with the reason title, never 0, never a dash', async () => {
    await mount([payload()]);
    const pct = cell('pct', '102:RCUS');
    expect(pct.textContent).toBe('');
    expect(pct.getAttribute('title')).toBe('no trade since the post yet');
    expect(cell('now', '102:RCUS').textContent).toBe('');
    expect(cell('now', '102:RCUS').getAttribute('title')).toBe('no price for this symbol');
    expect(cell('hilo', '102:RCUS').textContent).toBe('');
    expect(cell('hilo', '102:RCUS').getAttribute('title')).toBe('no trade since the post yet');
    for (const k of PRICE_KEYS) {
      const t = cell(k, '102:RCUS').textContent || '';
      if (k === 'post') continue;
      expect(t).not.toMatch(/0%|—/);
    }
  });

  it('NEG blank Price at post says why (no print before the post)', async () => {
    const p = payload();
    p.rows[0] = { ...NXGL, insider_gap_pct: null,
                  px: { ...NXGL.px!, post: null, post_first: null, post_reason: 'no_print_before_post', pct: null,
                        pct_reason: 'no_price_at_post' } };
    await mount([p]);
    expect(cell('post', '101:NXGL').textContent).toBe('');
    expect(cell('post', '101:NXGL').getAttribute('title')).toBe('no print before the post');
    expect(cell('pct', '101:NXGL').getAttribute('title')).toBe('no price at the post');
    expect(screen.getByTestId('ft-gap-101:NXGL').textContent).toBe('');
    expect(screen.getByTestId('ft-gap-101:NXGL').getAttribute('title')).toBe('no print before the post');
    expect(cell('insider_price', '101:NXGL').textContent).toBe('5.50');
  });

  it('NEG fund: null -> six empty cells, row kept; a filled fund with one null prints what HsFundCell prints', async () => {
    await mount([payload()]);
    for (const k of HS_FUND_KEYS) {
      const td = cell(k, '102:RCUS');
      expect(td.textContent, k).toBe('');
      expect(td.className, k).toBe('');
    }
    const own = render(<table><tbody><tr>
      <HsFundCell k="q_eps_yoy" r={{ ...FUND, q_eps_yoy: null } as unknown as HsFundRow} symbol="ABC" testId="x" />
    </tr></tbody></table>);
    expect(cell('q_eps_yoy', '105:ABC').textContent).toBe(own.container.querySelector('td')!.textContent);
    expect(cell('q_eps_yoy', '105:ABC').textContent).toBe('—');
  });

  it('NEG a row with symbol null renders no link and blank price cells ("no symbol in the post")', async () => {
    await mount([payload()]);
    expect(within(cell('symbol', '104')).queryByRole('link')).toBeNull();
    for (const k of PRICE_KEYS) {
      expect(cell(k, '104').textContent, k).toBe('');
      expect(cell(k, '104').getAttribute('title'), k).toBe('no symbol in the post');
    }
  });
});

describe('📑 several-symbol post [C3]', () => {
  it('NEG three rows, each with its own TickerLink, its own price cells and {i} of 3', async () => {
    await mount([payload()]);
    for (const [i, s] of ['HOOD', 'SYM', 'TDW'].entries()) {
      const id = `103:${s}`;
      expect(within(cell('symbol', id)).getByRole('link', { name: s })).toBeTruthy();
      expect(screen.getByTestId(`ft-of-${id}`).textContent).toBe(`${i + 1} of 3`);
    }
    expect(cell('pct', '103:HOOD').textContent).toBe('+5.00%');
    expect(cell('pct', '103:SYM').textContent).toBe('');
    expect(cell('pct', '103:TDW').textContent).toBe('-3.00%');
  });

  it('NEG the filter line counts POSTS (three rows of one post = 1)', async () => {
    await mount([payload()]);
    fireEvent.click(screen.getByTestId('ft-chip-other'));
    expect(screen.getByTestId('ft-filterline').textContent).toContain('Showing 2 of 5 posts — 3 hidden by the filters');
  });
});

describe('📑 Theme / sector [C9, C10]', () => {
  it('NEG heat: null -> no legs line', async () => {
    await mount([payload()]);
    expect(screen.queryByTestId('ft-cell-theme-102:RCUS-legs')).toBeNull();
  });

  it('NEG sector neutral + theme hot -> hot THEME chip, NO 🔥 hot sector chip', async () => {
    await mount([payload()]);
    const t = screen.getByTestId('ft-cell-theme-103:SYM-theme');
    expect(t.textContent).toBe('🔥 Robotics');
    expect(t.className).toContain('ft-hot');
    expect(t.getAttribute('title')).toBe('robotics +4.1% vs RSP (5d)');
    expect(screen.queryByTestId('ft-cell-theme-103:SYM-hot')).toBeNull();
  });

  it('NEG theme not hot -> plain theme chip; label from THEME_LABELS', async () => {
    await mount([payload()]);
    const t = screen.getByTestId('ft-cell-theme-103:HOOD-theme');
    expect(t.textContent).toBe('Crypto equities');
    expect(t.className).not.toContain('ft-hot');
    expect(screen.queryByTestId('ft-cell-theme-103:HOOD-hot')).toBeNull();
    expect(cell('theme', '103:HOOD').textContent).toContain('Capital Markets');
  });

  it('hot true -> the 🔥 hot sector chip with heat.text + as of in its title', async () => {
    await mount([payload()]);
    const h = screen.getByTestId('ft-cell-theme-101:NXGL-hot');
    expect(h.textContent).toBe(FT_HOT_LABEL);
    expect(h.getAttribute('title')).toBe(`${HEAT_HOT.text} as of 2026-12-16`);
    expect(screen.queryByTestId('ft-cell-theme-101:NXGL-theme')).toBeNull();
  });

  it('NEG hot chip absent when both are false; the hot filter keeps sector-hot AND theme-hot names', async () => {
    await mount([payload()]);
    expect(screen.queryByTestId('ft-cell-theme-102:RCUS-hot')).toBeNull();
    expect(screen.queryByTestId('ft-cell-theme-102:RCUS-theme')).toBeNull();
    fireEvent.click(screen.getByTestId('ft-chip-hot'));
    expect(rowIds()).toEqual(['101:NXGL', '103:SYM', '103:TDW']);
  });

  it('FT_HOT_LABEL equals backend rotation/heat.py HOT_LABEL', async () => {
    const { default: src } = await import('../../../backend/rotation/heat.py?raw');
    const m = /^HOT_LABEL = "([^"]+)"/m.exec(src);
    expect(m).not.toBeNull();
    const decoded = m![1].replace(/\\U([0-9A-Fa-f]{8})/g, (_, h) => String.fromCodePoint(parseInt(h, 16)));
    expect(FT_HOT_LABEL).toBe(decoded);
  });
});

describe('📑 paging [C8]', () => {
  it('NEG no ◀ Older days without window.older_end; no Latest ▶ on the latest page', async () => {
    await mount([payload()]);
    expect(screen.queryByTestId('ft-older')).toBeNull();
    expect(screen.queryByTestId('ft-latest')).toBeNull();
  });

  it('◀ Older days fetches ?end=<older_end>; Latest ▶ fetches without end', async () => {
    const latest = payload({ window: { sessions: 10, first_day: '2026-12-16', last_day: '2026-12-30', latest: true,
                                       older_end: '2026-12-15', floor_day: '2026-12-16' } });
    const older = payload({ window: { sessions: 10, first_day: '2026-12-02', last_day: '2026-12-15', latest: false,
                                      older_end: null, floor_day: '2026-12-16' } });
    const { calls } = await mount([latest, older, latest]);
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(new RegExp(`${FILINGS_PATH}$`));
    fireEvent.click(screen.getByTestId('ft-older'));
    await screen.findByTestId('ft-latest');
    expect(calls[1]).toMatch(new RegExp(`${FILINGS_PATH}\\?end=2026-12-15$`));
    expect(screen.queryByTestId('ft-older')).toBeNull();
    fireEvent.click(screen.getByTestId('ft-latest'));
    await screen.findByTestId('ft-older');
    expect(calls[2]).toMatch(new RegExp(`${FILINGS_PATH}$`));
  });

  it('NEG no interval refresh on an older page', async () => {
    const older = payload({ window: { sessions: 10, first_day: '2026-12-02', last_day: '2026-12-15', latest: false,
                                      older_end: null, floor_day: '2026-12-16' } });
    const { calls } = await mountFake([older]);
    expect(calls).toHaveLength(1);
    await flush(900_000 * 3);
    expect(calls).toHaveLength(1);
  });

  it('the latest page re-reads every served refresh_sec', async () => {
    const { calls } = await mountFake([payload()]);
    await flush(899_000);
    expect(calls).toHaveLength(1);
    await flush(1_000);
    expect(calls).toHaveLength(2);
  });
});

describe('📑 poll line and the refreshing re-fetch [C13]', () => {
  const refreshing = (status = 'reading') => payload({ poll: {
    ...POLL_OK, status, stale: false, refreshing: true, retry_after_sec: 20,
    text: 'Last read 2026-12-17 09:00 ET — reading again now.' } });

  it('NEG refreshing -> a re-fetch every retry_after_sec past the first, stopping when it turns false', async () => {
    const { calls } = await mountFake([refreshing(), refreshing(), payload()]);
    expect(calls).toHaveLength(1);
    await flush(19_000);
    expect(calls).toHaveLength(1);
    await flush(1_000);
    expect(calls).toHaveLength(2);
    await flush(20_000);
    expect(calls).toHaveLength(3);
    await flush(20_000 * 5);
    expect(calls).toHaveLength(3);
  });

  it('NEG the re-fetch stops at FT_FAST_POLLS_MAX in a row', async () => {
    const { calls } = await mountFake([refreshing()]);
    await flush(20_000 * (FT_FAST_POLLS_MAX + 5));
    expect(calls).toHaveLength(1 + FT_FAST_POLLS_MAX);
  });

  it('NEG "reading" has no ft-stale class; poll.stale true has it; gap_texts lines render', async () => {
    const r1 = await mount([refreshing()]);
    expect(screen.getByTestId('ft-poll').className).not.toContain('ft-stale');
    expect(screen.getByTestId('ft-poll').textContent).not.toContain('STALE');
    r1.unmount();
    const stale = payload({ poll: { ...POLL_OK, status: 'stale', stale: true, refreshing: false,
                                    text: 'STALE — last read 2026-12-17 09:00 ET.',
                                    gap_texts: ['Posts between 2026-12-16 10:00 ET and 2026-12-16 12:00 ET were not fetched — the list has a hole there.'] } });
    await mount([stale]);
    expect(screen.getByTestId('ft-poll').className).toContain('ft-stale');
    expect(screen.getAllByTestId('ft-hole-line').map((e) => e.textContent)).toEqual(stale.poll!.gap_texts);
  });

  it('NEG pending is plain too; a failed read keeps the stored rows on screen', async () => {
    const failed = payload({ poll: { ...POLL_OK, status: 'failed', stale: true,
      text: 'STALE — StockTwits is challenging this client (http 403). Last good read 2026-12-17 09:00 ET. The rows below are the stored ones.' } });
    await mount([failed]);
    expect(screen.getByTestId('ft-poll').className).toContain('ft-stale');
    expect(rowIds()).toHaveLength(7);
  });
});

describe('📑 bar age, first read, ended rows [C16, P4, C7]', () => {
  it('NEG the bar age line prints (5 s before, 95 min before)', async () => {
    await mount([payload()]);
    expect(screen.getByTestId('ft-age-101:NXGL').textContent).toBe('5 s before');
    expect(screen.getByTestId('ft-age-102:RCUS').textContent).toBe('95 min before');
  });

  it('NEG post_first != post adds the "first read" title; equal does not', async () => {
    await mount([payload()]);
    expect(cell('post', '105:ABC').getAttribute('title')).toContain('first read 2.00 — our bars were re-based or corrected since');
    expect(cell('post', '101:NXGL').getAttribute('title') || '').not.toContain('first read');
    expect(cell('post', '101:NXGL').getAttribute('title')).toContain("StockTwits' stamp 2.71");
  });

  it('NEG an ended row prints "tracking ended" and its date', async () => {
    await mount([payload()]);
    expect(screen.getByTestId('ft-now-at-105:ABC').textContent).toBe('12-30 19:59 ET · tracking ended');
    expect(cell('pct', '105:ABC').textContent).toBe('+12.50%');
    expect(screen.getByTestId('ft-row-105:ABC').className).toContain('ft-ended');
    expect(cell('float', '105:ABC').textContent).toBe('8M' + 'as of 2026-11-01');
  });
});

describe('📑 filters, links, sort, empty, layout', () => {
  it('NEG filters report the hidden count and Clear restores all', async () => {
    await mount([payload()]);
    expect(screen.queryByTestId('ft-filterline')).toBeNull();
    fireEvent.click(screen.getByTestId('ft-chip-insider_sell'));
    expect(screen.getByTestId('ft-filterline').textContent).toContain('Showing 1 of 5 posts — 4 hidden by the filters');
    fireEvent.click(screen.getByTestId('ft-clear'));
    expect(screen.queryByTestId('ft-filterline')).toBeNull();
    expect(rowIds()).toHaveLength(7);
  });

  it('NEG small-cap chip prints the no-cap count and keeps only small caps', async () => {
    await mount([payload()]);
    fireEvent.click(screen.getByTestId('ft-chip-small'));
    expect(screen.getByTestId('ft-filterline').textContent).toContain('3 names have no market cap on file');
    expect(rowIds()).toEqual(['101:NXGL', '105:ABC']);
  });

  it('NEG a non-https link renders no anchor; an https anchor has rel noopener', async () => {
    await mount([payload()]);
    expect(within(cell('link', '104')).queryByRole('link')).toBeNull();
    const a = screen.getByTestId('ft-link-101:NXGL');
    expect(a.getAttribute('href')).toBe('https://filingtracker.ai/filing/1');
    expect(a.getAttribute('target')).toBe('_blank');
    expect(a.getAttribute('rel')).toContain('noopener');
    expect(a.getAttribute('rel')).toContain('noreferrer');
    expect(a.textContent).toBe('filingtracker.ai');
  });

  it('NEG sort never moves a row to another day; a missing value is last both ways', async () => {
    await mount([payload()]);
    fireEvent.click(screen.getByTestId('ft-sort-pct'));
    expect(bodySeq()).toEqual([
      'ft-day-2026-12-17', 'ft-row-101:NXGL', 'ft-row-102:RCUS',
      'ft-day-2026-12-16', 'ft-row-105:ABC', 'ft-row-103:HOOD', 'ft-row-103:TDW', 'ft-row-103:SYM', 'ft-row-104']);
    expect(screen.getByTestId('ft-col-pct').getAttribute('aria-sort')).toBe('descending');
    fireEvent.click(screen.getByTestId('ft-sort-pct'));
    expect(bodySeq()).toEqual([
      'ft-day-2026-12-17', 'ft-row-101:NXGL', 'ft-row-102:RCUS',
      'ft-day-2026-12-16', 'ft-row-103:TDW', 'ft-row-103:HOOD', 'ft-row-105:ABC', 'ft-row-103:SYM', 'ft-row-104']);
    expect(screen.getByTestId('ft-col-pct').getAttribute('aria-sort')).toBe('ascending');
  });

  it('the Theme / sector column sorts on the group 5-day leg', async () => {
    await mount([payload()]);
    fireEvent.click(screen.getByTestId('ft-sort-theme'));
    expect(rowIds().slice(2)).toEqual(['103:TDW', '103:HOOD', '103:SYM', '104', '105:ABC']);
  });

  it('NEG shift-click beyond HS_MAX_SORT_KEYS adds nothing', async () => {
    await mount([payload()]);
    fireEvent.click(screen.getByTestId('ft-sort-pct'));
    fireEvent.click(screen.getByTestId('ft-sort-shares'), { shiftKey: true });
    fireEvent.click(screen.getByTestId('ft-sort-now'), { shiftKey: true });
    fireEvent.click(screen.getByTestId('ft-sort-market_cap'), { shiftKey: true });
    expect(HS_MAX_SORT_KEYS).toBe(3);
    expect(screen.getByTestId('ft-sort-pct').textContent).toBe('% since post 1▼');
    expect(screen.getByTestId('ft-sort-shares').textContent).toBe('Shares 2▼');
    expect(screen.getByTestId('ft-sort-now').textContent).toBe('Now 3▼');
    expect(screen.getByTestId('ft-sort-market_cap').textContent).toBe('Mkt cap');
  });

  it('NEG rows: [] shows one plain sentence and no table', async () => {
    await mount([payload({ rows: [], days: [] })]);
    expect(screen.getByTestId('ft-empty').textContent).toBe('No @FilingTracker posts in these sessions yet.');
    expect(screen.queryByTestId('ft-table')).toBeNull();
  });

  it('NEG a failed first GET shows one line and a 🔄 that asks again', async () => {
    const { calls } = await (async () => {
      const c = stub(['fail', payload()]);
      render(<MemoryRouter><FilingsTab /></MemoryRouter>);
      await screen.findByTestId('ft-failed');
      return { calls: c };
    })();
    fireEvent.click(screen.getByTestId('ft-refresh'));
    await screen.findByTestId('ft-table');
    expect(calls).toHaveLength(2);
  });

  it('NEG layout: tab root min-width 0; the table sits in hs-scrollwrap > hs-scroll; Time + Symbol sticky', async () => {
    await mount([payload()]);
    const root = screen.getByTestId('ft-tab');
    expect(root.classList.contains('ft-tab')).toBe(true);
    const table = screen.getByTestId('ft-table');
    expect(table.classList.contains('hs-table')).toBe(true);
    expect(table.parentElement!.classList.contains('hs-scroll')).toBe(true);
    expect(table.parentElement!.parentElement!.classList.contains('hs-scrollwrap')).toBe(true);
    expect(screen.getByTestId('ft-col-symbol').classList.contains('hs-sym')).toBe(true);
    expect(cell('symbol', '101:NXGL').classList.contains('hs-sym')).toBe(true);
    const css = await readSource('src/styles/filings.css');
    expect(css).toMatch(/\.ft-tab\s*\{[^}]*min-width:\s*0/);
    expect(css).toMatch(/\.ft-chips\s*\{[^}]*flex-wrap:\s*wrap/);
  });

  it('the ⓘ fold opens on the served note and the coverage counts', async () => {
    await mount([payload()]);
    fireEvent.click(screen.getByRole('button', { name: /About this table|ⓘ/ }));
    const lines = screen.getAllByTestId('ft-info-line').map((l) => l.textContent);
    expect(lines[0]).toBe(payload().note);
    expect(lines.some((l) => l!.includes('(2 of 6 names filled)'))).toBe(true);
    expect(lines.some((l) => l!.includes('Theme on file for 2 of 6 names'))).toBe(true);
    expect(lines.some((l) => l!.includes('tracked for 10 sessions'))).toBe(true);
    expect(lines.some((l) => l!.includes("GROUP's legs vs RSP"))).toBe(true);
  });
});

describe('📑 source scans', () => {
  it('NEG no email literal and none of signal / indicator / bullish / edge in the three sources', async () => {
    const srcs = [
      (await import('./FilingsTab.tsx?raw')).default,
      (await import('../lib/filings.ts?raw')).default,
      await readSource('src/styles/filings.css'),
    ];
    for (const s of srcs) {
      expect(s.length).toBeGreaterThan(500);
      expect(s).not.toMatch(/[\w.+-]+@[\w-]+\.[\w.]+/);
      expect(s).not.toMatch(/\b(signal|indicator|bullish|edge)\b/i);
    }
  });
});
