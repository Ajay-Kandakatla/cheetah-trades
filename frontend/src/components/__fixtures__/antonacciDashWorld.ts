/* The Antonacci dashboard's made-up world (spec antonacci-dash rev 2 §10, 2026-12-29): one served reply per state the page
 * can be in. PUBLIC REPO: every ticker, price, return, fund and 2031 date here is invented. The words the server writes
 * (rules, legends, the paper caveat) come from the frozen fixture, whose shape the charts keep.
 *
 * Imports only what the base commit has, so the "before" pictures can be made again on a clean checkout of it. */
import FX from './antonacci_2026_12_24.json';
import type {
  AntCard, AntChart, AntChartBar, AntChartMarker, AntDeal, AntFoldRow, AntFundRow, AntFunds, AntIndustry, AntIndustryPublic,
  AntReply, AntUniverseRow,
} from '../../lib/antonacci';
import type { AntTopRow, AntTopWatch } from '../AntonacciTop10';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const r2 = (x: number) => Math.round(x * 100) / 100;

export const DASH_NOW = '2031-11-28T23:26:00Z';
export const DASH_AS_OF = '2031-11-28';
export const DASH_PRIOR = '2031-11-26';
const SPY_12_1 = 0.06;
const SPY_12M = 0.08;
const BILL = 0.03;

// ── charts ───────────────────────────────────────────────────────────────────────────────────────────────────────────
const N_BARS = 252;
const DAYS: string[] = (() => {
  const out: string[] = [];
  for (const d = new Date(`${DASH_AS_OF}T12:00:00Z`); out.length < N_BARS; d.setUTCDate(d.getUTCDate() - 1)) {
    if (d.getUTCDay() % 6) out.unshift(d.toISOString().slice(0, 10));
  }
  return out;
})();
const ema = (xs: number[], n: number): number[] => {
  let e = xs[0];
  return xs.map((x) => { e += (x - e) * (2 / (n + 1)); return e; });
};

/** 252 invented daily bars that end near `close`, with a base, a run and a pullback, and every line the chart can draw. */
export function dashChart(symbol: string, role: 'etf' | 'stock', close = 50): AntChart {
  const key = [...symbol].reduce((a, c) => a + c.charCodeAt(0), 0);
  const raw = DAYS.map((_, i) => 100 + i * 0.16 + 6 * Math.sin((i + key) / 17) + 2 * Math.sin((i * 7 + key) / 11));
  const k = close / raw[N_BARS - 1];
  const c = raw.map((x) => x * k);
  const mid = ema(c, 20);
  const step = c.map((x, i) => (i ? Math.abs(x - c[i - 1]) : 0));
  const inTrendFrom = N_BARS - 38;
  const stopKey = role === 'stock' ? 'channel_stop' : 'stop';
  const bars: AntChartBar[] = c.map((x, i) => {
    const o = i ? c[i - 1] : x;
    const band = k * 4;
    const hi = Math.max(...c.slice(Math.max(0, i - 19), i + 1));
    const lo = Math.min(...c.slice(Math.max(0, i - 39), i + 1));
    const inTrend = i >= inTrendFrom;
    return {
      d: DAYS[i], o: r2(o), h: r2(Math.max(o, x) + k * 0.5), l: r2(Math.min(o, x) - k * 0.5), c: r2(x),
      v: Math.round(400000 + 900000 * Math.min(1, step[i] / k)), ema20: r2(mid[i]), keltner_up: r2(mid[i] + band), keltner_lo: r2(mid[i] - band),
      donchian_up: r2(hi), donchian_dn40: r2(lo), in_trend: inTrend, [stopKey]: inTrend ? r2(close * 0.9) : null,
    };
  });
  const markers: AntChartMarker[] = [[40, 'entry'], [95, 'exit'], [inTrendFrom, 'entry']].map(([i, kind]) => ({
    kind: String(kind), date: DAYS[Number(i)], close: bars[Number(i)].c, level: bars[Number(i)].donchian_up, on_or_before: false,
    ...(role === 'stock' && kind === 'exit' ? { display: 'channel, display only' } : {}),
  }));
  const from: AntChart = clone((FX as any).good.charts[role === 'stock' ? 'CART' : 'XBI']); // eslint-disable-line @typescript-eslint/no-explicit-any
  const overlay = ([9, 21, 50] as const).map((n) => {
    const e = ema(c, n).map((x, i) => (i < n - 1 ? null : r2(x)));
    return { tone: `ema${n}` as const, label: `${n} EMA`, values: e, last: e[N_BARS - 1] };
  });
  return {
    symbol, role, bars, markers, legend: from.legend, lines: from.lines, closed_only: true, ema_overlay: overlay,
    levels: role === 'stock' ? { ...from.levels, pivot: r2(close * 1.04), stop: r2(close * 0.94) } : {},
    header: {
      ...from.header, as_of: DASH_AS_OF, first_confirmed: DAYS[inTrendFrom], first_confirmed_on_or_before: false, mom_12_1: 0.31,
      stop: r2(close * (role === 'stock' ? 0.94 : 0.9)), dist_to_stop_pct: role === 'stock' ? 6 : 10,
      ...(role === 'stock' ? { status: 'ready', channel_stop: r2(close * 0.9), channel_status: 'active' } : { status: 'active' }),
    },
  };
}

// ── the parts of a reply ─────────────────────────────────────────────────────────────────────────────────────────────
const DEAL_OK: AntDeal = { ok: true, text: 'deal checked: none as target', reason: null, source: 'reviewed deal file' };
const DEAL_OPEN: AntDeal = { ok: false, text: 'deal not checked', reason: 'deal not checked', source: null };

/** [group, invented fund, invented 12-1, close] */
const THEMES: [string, string, number][] = [
  ['Cybersecurity', 'XQCY', 0.51], ['Biotech', 'XQBI', 0.44], ['Semiconductors', 'XQSE', 0.39], ['Cloud software', 'XQCL', 0.335],
  ['Aerospace and defense', 'XQAE', 0.3], ['Regional banks', 'XQBK', 0.27], ['Homebuilders', 'XQHO', 0.24], ['Uranium', 'XQUR', 0.21],
  ['Residential REITs', 'XQRE', 0.18], ['Water', 'XQWA', 0.15], ['Medical devices', 'XQMD', 0.12], ['Retail', 'XQRT', 0.09], ['Shipping', 'XQSH', 0.07],
];

function fundRow(symbol: string, group: string, mom: number | null, i: number, over: Partial<AntFundRow> = {}): AntFundRow {
  const close = 40 + i * 7.5;
  return {
    symbol, group: group.toLowerCase().replace(/\W+/g, '_'), group_name: group, scope: i % 3 ? 'narrow' : 'sector', lead: true, trend_since: DAYS[N_BARS - 60 + i],
    trend_since_on_or_before: false, mom_12_1: mom, spy_12_1: SPY_12_1, close, stop: r2(close * 0.88), dist_to_stop_pct: 12 + (i % 5),
    mapped_label: null, holdings: i === 1 ? 'verified' : null, ...over,
  };
}
/** 26 funds in 13 themes, each theme's best fund first. */
const funds = (over: Partial<AntFunds> = {}): AntFunds => ({
  as_of: DASH_AS_OF, n: 90, in_trend_n: 26, beat_spy_n: 26, stale: [], not_in_cache: [], reason: null, text: 'Funds only. No card uses this list.',
  rows: THEMES.flatMap(([g, sym, m], i) => [fundRow(sym, g, m, i), fundRow(`XJ${sym.slice(2)}`, g, r2(m - 0.005), i, { lead: false })]), ...over,
});

function industry(labels: string[], etf: string, ret: number | null, i: number, over: Partial<AntIndustry> = {}): AntIndustry {
  const close = 60 + i * 12;
  return {
    labels, etf, qualified: true, reason: null, holdings: ['verified'], mom_12_1: ret, ret_12m: ret, spy_12m: SPY_12M,
    vs_spy: ret == null ? null : r2(ret - SPY_12M), dollar_vol: 210e6 + i * 45e6, vol_14: 0.0142 + i * 0.002, members_n: 11 + i, dist_to_stop_pct: 9.4 + i, rotation: null,
    state: { state: 'active', as_of: DASH_AS_OF, basis: 'price', close, entry_date: DAYS[N_BARS - 38 + i], entry_on_or_before: false, upper_band: r2(close * 1.05), stop_next_session: r2(close * 0.9), vol_14: 0.0142 + i * 0.002 },
    ...over,
  };
}
const NOT_VERIFIED: Partial<AntIndustry> = {
  qualified: false, reason: 'fund holdings not verified', holdings: ['unverified'], note: 'holdings not verified: not a qualifying industry; its stocks are not read',
};
const pub = (etf: string, label: string, state: string, over: Partial<AntIndustryPublic> = {}): AntIndustryPublic => ({
  labels: [label], etf, qualified: false, reason: state === 'active' ? 'fund holdings not verified' : `industry ETF ${state}`, state,
  entry_date: state === 'active' ? DAYS[N_BARS - 38] : null, vs_spy: 0.11, dollar_vol: 190e6, members_n: 24, ...over,
});
const FUND_STATES: AntIndustryPublic[] = [
  pub('XQBI', 'Biotechnology', 'active'), pub('XQSE', 'Semiconductors', 'active'), pub('XQBK', 'Banks - Regional', 'active'),
  pub('XQOI', 'Oil & Gas E&P', 'inactive', { vs_spy: -0.04 }), pub('XQST', 'Steel', 'inactive', { vs_spy: -0.09 }),
];

const uRow = (symbol: string, over: Partial<AntUniverseRow> = {}): AntUniverseRow => ({
  symbol, industry: 'Biotechnology', sector: 'Healthcare', etf: 'XQBI', outcome: 'blocked', first_fail: 'industry', reason: 'fund holdings not verified',
  mom_12_1: null, vs_bill: null, vs_spy: null, industry_diff: null, eligibility: { status: null, reasons: null }, sst: null, ...over,
});
const code3 = (n: number) => `XZ${String.fromCharCode(65 + Math.floor(n / 26))}${String.fromCharCode(65 + (n % 26))}`;
/** n pool names that were never read: their industry does not qualify. */
const unread = (n: number): AntUniverseRow[] => Array.from({ length: n }, (_, i) => uRow(code3(i)));

const counts = (names: number, over: Record<string, number> = {}) => ({
  names, industry: 0, momentum: 0, eligibility: 0, structure: 0, deal_check: 0, cards_before_cap: 0, needs_deal_check: 0, blocked_by_market: 0, names_not_read: 0, ...over,
});

const topRow = (rank: number, symbol: string, over: Partial<AntTopRow> = {}): AntTopRow => {
  const close = r2(20 + rank * 6.35);
  return {
    rank, symbol, group: THEMES[rank % THEMES.length][0], fund: THEMES[rank % THEMES.length][1], group_note: 'our industry label, not the fund\'s verified holdings',
    close, buy_above: r2(close * 1.05), stop: r2(close * 0.97), risk_pct: 7.6, to_go_pct: 5, mom_12_1: r2(1.1 - rank * 0.08), setup: '5 completed weeks, tight',
    setup_state: 'ready', status: 'ready', missing: null, tag: 'Check deal', holding: ['setup done', 'deal not checked', 'splits not proven'], caution: null,
    deal_ok: false, deal_text: 'deal not checked', split_ok: false, split_text: 'split history not proven',
    ema_daily: { as_of: DASH_AS_OF, bars: N_BARS, basis: 'closed daily bars', ema9: r2(close * 0.99), ema21: r2(close * 0.96), reason: null, text: null }, ...over,
  };
};
const ALMOST: Partial<AntTopRow> = { status: 'almost', missing: 'under a falling 200-day', holding: ['under a falling 200-day', 'deal not checked', 'splits not proven'] };
const CHECKED: Partial<AntTopRow> = { deal_ok: true, deal_text: 'no deal found as of 11-28', split_ok: true, split_text: 'split history proven' };
const MARKET_OK = { state: 'not_correction', text: 'Market not in correction. Watch only.' };
const MARKET_STOP = { state: 'correction', text: 'Market in correction: wait. Watch only.' };
const MARKET_OPEN = { state: 'unknown', text: 'Market state not known: watch only.' };
const TOP_NAMES = ['ZQVA', 'ZQVB', 'ZQVC', 'ZQVD', 'ZQVE', 'ZQVF', 'ZQVG', 'ZQVH', 'ZQVI', 'ZQVJ'];
const top = (over: Partial<AntTopWatch> = {}): AntTopWatch => ({
  as_of: DASH_AS_OF, rows: TOP_NAMES.map((s, i) => topRow(i + 1, s, i < 6 ? {} : ALMOST)), n_ready: 6, n_almost: 8, pool_n: 300, market: MARKET_OK,
  dropped: { 'fund not in trend': 180, '12-1 not above SPY': 74, 'no setup': 32 },
  groups: THEMES.map(([group, fund, m]) => ({ group, fund, n: 23, listed: true, reason: null, in_trend: true, mom_12_1: m, spy_12_1: SPY_12_1 })),
  text: 'Research, not tested. Not a buy list.', ...over,
});
/** The served empty list: its reason is also its text. */
const topEmpty = (reason: string, over: Partial<AntTopWatch> & { reason?: string | null } = {}): AntTopWatch & { reason?: string | null } => ({
  ...top({ rows: [], n_ready: 0, n_almost: 0, pool_n: 0, dropped: {}, groups: [], text: reason, ...over }), reason,
});

const foldRow = (symbol: string, i: number, deal: AntDeal, blocked_by: string[] = []): AntFoldRow => {
  const pivot = r2(34 + i * 11.4);
  return {
    symbol, industry: 'Biotechnology', sector: 'Healthcare', etf: 'XQBI', state_if_clear: i ? 'ready' : 'buy_ready', rule: 'SST-5W', pivot, stop: r2(pivot * 0.94),
    mom_12_1: 0.42, deal, blocked_by, line: `${symbol} · SST-5W · pivot ${pivot} · stop ${r2(pivot * 0.94)} · ${deal.text}`,
  };
};

function card(symbol: string, ind: string, etf: string, state: 'buy_ready' | 'ready', close: number, over: Partial<AntCard> = {}): AntCard {
  const from: AntCard = clone((FX as any).good.cards[0]); // eslint-disable-line @typescript-eslint/no-explicit-any
  const pivot = r2(close * (state === 'buy_ready' ? 0.99 : 1.04));
  const stop = r2(close * 0.94);
  const word = state === 'buy_ready' ? 'Buy-ready' : 'Ready';
  const why = `Why: ${etf} in trend, 12-1 above the bill and SPY, SST 5 completed weeks, tight ${word}`;
  const extra = {
    pivot_set_on: DAYS[N_BARS - 5], dist_to_pivot_pct: ((close - pivot) / pivot) * 100, risk_pct_at_pivot: ((pivot - stop) / pivot) * 100, sst_stop_pct: ((pivot - stop) / pivot) * 100,
  };
  return {
    ...from, ...extra, symbol, industry: ind, sector: 'Healthcare', etf, state, state_label: word, pivot, stop, last_close: close, mom_12_1: 0.42, spy_12_1: SPY_12_1,
    industry_12_1: 0.31, industry_diff: 0.11, etf_in_trend_since: DAYS[N_BARS - 38], deal: DEAL_OK, also: ['SST-MO'], why,
    face: [`${symbol} · ${ind} · ${word}`, '5 completed weeks, tight (weekly)',
      `pivot ${pivot} · stop ${stop} · risk ${(((pivot - stop) / pivot) * 100).toFixed(1)}% at pivot · ${(((close - pivot) / pivot) * 100).toFixed(1)}% to pivot`,
      `12-1 +42.0% vs SPY +6.0% · ${etf} in trend since ${DAYS[N_BARS - 38].slice(5)}`, 'earnings date unknown · deal checked: none as target', why],
    drawer: {
      ...from.drawer, context_returns: { return_1m: 0.03, return_3m: 0.12, return_6m: 0.21, return_12m: 0.4 }, rs: 88,
      liquidity: { avg_dollar_vol: 64e6, known: true, liquid: true, reason: null }, vs_bill: { basis: 'price_close_ratio', bill: BILL, state: 'pass', stock: 0.42 },
      vs_spy: { basis: 'price_close_ratio', spy: SPY_12_1, state: 'pass', stock: 0.42 }, vs_industry: { basis: 'price_close_ratio', diff: 0.11, etf_12_1: 0.31, gate: 'shown only unless the industry filter is on' },
    },
    entry: { ...from.entry, pivot, stop, max_buy: r2(pivot * 1.02) }, ...over,
  };
}

// ── the reply ────────────────────────────────────────────────────────────────────────────────────────────────────────
const RISK_ON = { state: 'risk_on', text: 'SPY vs bill: risk-on', reason: null, spy: SPY_12_1, bill: BILL };
const NO_BILL = { state: 'unknown', text: 'SPY vs bill not known', reason: 'Treasury-bill rate not loaded', spy: SPY_12_1, bill: null };
const HOUSE_OK = { state: 'not_correction', reason: null };
const HEADLINE = 'No qualified setup.';

type Over = Partial<AntReply> & { top_watch?: unknown };
/** The app as it is today, in invented numbers: the setups are read, the bill is not, nothing can qualify. */
function reply(over: Over = {}): AntReply {
  const unv = [industry(['Biotechnology'], 'XQBI', 0.33, 0, NOT_VERIFIED), industry(['Semiconductors'], 'XQSE', 0.27, 1, NOT_VERIFIED),
    industry(['Banks - Regional'], 'XQBK', 0.14, 2, NOT_VERIFIED)];
  const c = counts(600, { names_not_read: 600 });
  return {
    state: 'ready', header: 'Research. Unmeasured. No proven edge.', subtitle: (FX as any).good.subtitle, as_of: DASH_AS_OF, basis: 'price', // eslint-disable-line @typescript-eslint/no-explicit-any
    basis_text: (FX as any).good.basis_text, rules_version: (FX as any).good.rules_version, built_at: '2031-11-28T23:26:00Z', // eslint-disable-line @typescript-eslint/no-explicit-any
    reads: { spy_vs_bill: NO_BILL, house_market: HOUSE_OK }, cards: [], qualified_n: 0, not_shown_over_max: 0, funnel: c,
    industries: [], industries_qualifying_n: 0, industries_unverified_in_trend: unv, industries_unverified_in_trend_n: unv.length,
    folds: { blocked_by_market: [], needs_deal_check: [] },
    universe: { rows: unread(600), n: 600, no_etf_industries: [{ label: 'Leisure', n: 14 }, { label: 'Tobacco', n: 3 }], no_label_n: 5, industries_all: FUND_STATES },
    concentration: { lines: [], warning: null }, empty_reason: { headline: HEADLINE, code: 'bill_not_loaded', text: 'Treasury-bill rate not loaded', counts: c },
    charts: Object.fromEntries(unv.map((r, i) => [r.etf, dashChart(r.etf, 'etf', 60 + i * 12)])), info: clone((FX as any).good.info), // eslint-disable-line @typescript-eslint/no-explicit-any
    splits_reason: null, funds: funds(), sst: { state: 'ready', reason: null, as_of: DASH_AS_OF }, top_watch: top(), ...clone(over),
  };
}

/** Everything read, `n` pool names, two industries that qualify. */
function decided(n: number, over: Over = {}): AntReply {
  const ind = [industry(['Biotechnology'], 'XQBI', 0.33, 0), industry(['Semiconductors'], 'XQSE', 0.27, 1)];
  return reply({
    reads: { spy_vs_bill: RISK_ON, house_market: HOUSE_OK }, industries: ind, industries_qualifying_n: 2, industries_unverified_in_trend: [], industries_unverified_in_trend_n: 0,
    charts: Object.fromEntries(ind.map((r, i) => [r.etf, dashChart(r.etf, 'etf', 60 + i * 12)])),
    universe: {
      n, no_etf_industries: [], no_label_n: 0, industries_all: FUND_STATES.map((f, i) => (i < 2 ? { ...f, qualified: true, reason: null } : i === 2 ? { ...f, state: 'inactive', reason: 'industry ETF inactive', entry_date: null } : f)),
      rows: Array.from({ length: n }, (_, i) => uRow(code3(i), { first_fail: 'momentum', reason: '12-1 not above SPY', mom_12_1: r2(0.05 - i * 0.01), vs_bill: i > 2 ? 'unknown' : 'pass', vs_spy: 'fail', eligibility: { status: 'eligible', reasons: [] } })),
    },
    ...over,
  });
}
const why = (code: string, text: string, c: Record<string, number>): Over => ({ funnel: c, empty_reason: { headline: HEADLINE, code, text, counts: c } });
const withRows = (r: AntReply, rows: AntUniverseRow[]): AntReply => ({ ...r, universe: { ...r.universe, rows: [...rows, ...r.universe.rows], n: r.universe.n + rows.length } });

/** The Short Term list is not usable: no card, no Top 10, everything else as served. */
const waiting = (state: string, reason: string | null, code: string, text: string, topReason: string): AntReply =>
  reply({ sst: { state, reason, as_of: null }, ...why(code, text, counts(600, { names_not_read: 600 })), top_watch: topEmpty(topReason) });

function qualified(): AntReply {
  const a = card('ZQAD', 'Biotechnology', 'XQBI', 'buy_ready', 48.6);
  const chartA = dashChart('ZQAD', 'stock', 48.6);
  chartA.levels = { ...chartA.levels, pivot: a.pivot, stop: a.stop, state: 'buy_ready' };
  chartA.header.status = 'buy_ready';
  const b = card('ZQBO', 'Semiconductors', 'XQSE', 'ready', 112.4, { sector: 'Technology', also: [] });
  const c = counts(8, { industry: 8, momentum: 2, eligibility: 2, structure: 2, deal_check: 2, cards_before_cap: 2 });
  const base = decided(6);
  const inds = [...base.industries, industry(['Banks - Regional'], 'XQBK', 0.03, 2),
    industry(['Steel'], 'XQST', null, 3, { vs_spy: null, spy_12m: null, dist_to_stop_pct: null, dollar_vol: null, vol_14: null, state: { state: 'active', entry_date: null } })];
  const rows = [
    topRow(1, 'ZQVA', { ...CHECKED, tag: 'Ready', holding: ['setup done'] }),
    topRow(2, 'ZQVB', { ...CHECKED, tag: 'Ready', holding: ['setup done'], setup_state: 'buy_ready', to_go_pct: -1.2 }),
    topRow(3, 'ZQVC', { ...CHECKED, ...ALMOST, tag: 'Almost', holding: ['under a falling 200-day'] }),
    topRow(4, 'ZQVD', { ...CHECKED, split_ok: false, split_text: 'split history not proven', tag: 'Watch only', holding: ['setup done', 'splits not proven', 'RS 65'], caution: 'RS 65' }),
    topRow(5, 'ZQVE'),
    topRow(6, 'ZQVF', { tag: 'Ready' }),
    topRow(7, 'ZQVG', { mom_12_1: null, group: 'Not a listed group', fund: null, ema_daily: { as_of: DASH_AS_OF, bars: 12, ema9: null, ema21: null, reason: 'short', text: 'only 12 daily bars' } }),
  ];
  return withRows({
    ...base, cards: [a, b], qualified_n: 2, funnel: c, empty_reason: null, industries: inds, industries_qualifying_n: 4,
    concentration: { lines: ['1 of 2 are Healthcare', '1 of 2 are Technology'], warning: null },
    charts: { ...base.charts, XQBK: dashChart('XQBK', 'etf', 84), ZQAD: chartA, ZQBO: dashChart('ZQBO', 'stock', 112.4) },
    top_watch: top({ rows, n_ready: 6, n_almost: 1 }),
  }, [uRow('ZQAD', { outcome: 'card', first_fail: null, reason: null, mom_12_1: 0.42, vs_bill: 'pass', vs_spy: 'pass', eligibility: { status: 'eligible', reasons: [] }, sst: { rule: 'SST-5W', state: 'buy_ready' } }),
    uRow('ZQBO', { outcome: 'card', first_fail: null, reason: null, industry: 'Semiconductors', etf: 'XQSE', mom_12_1: 0.42, vs_bill: 'pass', vs_spy: 'pass', eligibility: { status: 'eligible', reasons: [] }, sst: { rule: 'SST-5W', state: 'ready' } })]);
}

function blocked(kind: 'correction' | 'defensive'): AntReply {
  const line = kind === 'correction' ? 'house market in correction' : 'SPY below the bill';
  const c = counts(8, { industry: 8, momentum: 2, eligibility: 2, structure: 2, deal_check: 2, blocked_by_market: 2 });
  const names = ['ZQCA', 'ZQDO'];
  const w = kind === 'correction' ? why('market_correction', 'house market in correction: 2 would be Ready without it', c) : why('spy_below_bill', 'SPY below the bill', c);
  return withRows(decided(6, {
    ...w,
    reads: kind === 'correction' ? { spy_vs_bill: RISK_ON, house_market: { state: 'correction', reason: line } }
      : { spy_vs_bill: { state: 'defensive', text: 'SPY below the bill', reason: null, spy: 0.012, bill: BILL }, house_market: HOUSE_OK },
    folds: { blocked_by_market: names.map((s, i) => foldRow(s, i, DEAL_OK, [line])), needs_deal_check: [] },
    top_watch: kind === 'correction' ? top({ market: MARKET_STOP, rows: TOP_NAMES.map((s, i) => topRow(i + 1, s, i === 0 ? { ...CHECKED, tag: 'Watch only', holding: ['setup done', 'RS 65'], caution: 'RS 65' } : {})) }) : top(),
  }), names.map((s) => uRow(s, { outcome: 'blocked_by_market', first_fail: kind === 'correction' ? 'house_market' : 'spy_vs_bill', reason: line, mom_12_1: 0.42, vs_bill: 'pass', vs_spy: 'pass', eligibility: { status: 'eligible', reasons: [] }, sst: { rule: 'SST-5W', state: 'ready' } })));
}

/** Nothing served beyond the shape the page asks for: every optional part is null, empty or gone. */
const missing = (): AntReply => ({
  state: 'ready', header: 'Research. Unmeasured. No proven edge.', as_of: null, reads: { spy_vs_bill: { state: 'risk_on', spy: null, bill: null }, house_market: { state: '' } },
  cards: [], industries: [industry(['Steel'], 'XQST', null, 0, { vs_spy: null, spy_12m: null, dist_to_stop_pct: null, dollar_vol: null, vol_14: null, state: undefined })],
  folds: { blocked_by_market: [], needs_deal_check: [] }, universe: { rows: [uRow('XZAA', { outcome: 'blocked', first_fail: null, reason: null, eligibility: undefined })], n: 1 },
  charts: {}, empty_reason: null, sst: null,
  funds: { rows: [fundRow('XQCY', 'Cybersecurity', null, 0, { spy_12_1: null, stop: null, dist_to_stop_pct: null, close: null, trend_since: null })] },
  top_watch: { rows: [topRow(1, 'ZQVA', { group: '', fund: null, close: null, buy_above: null, stop: null, risk_pct: null, to_go_pct: null, mom_12_1: null, tag: null, holding: null, deal_text: null, split_text: null, setup: null, ema_daily: null })], market: null },
});

const LONG = 'Pharmaceutical Retailers, Specialty Distributors and Healthcare Information Services';
function longWords(): AntReply {
  const base = qualified();
  const [a, b] = base.cards;
  return {
    ...base, cards: [{ ...a, industry: LONG, face: [`${a.symbol} · ${LONG} · Buy-ready`, ...a.face.slice(1, 5), `${a.face[5]} · ${LONG}`] }, b],
    concentration: { lines: [`2 of 2 are ${LONG}`], warning: `Both cards sit in one sector: ${LONG}. One piece of news can move them together.` },
    industries: [industry([LONG, 'Diagnostics & Research'], 'XQBI', 12.345, 0), ...base.industries.slice(1)],
    folds: { blocked_by_market: [], needs_deal_check: [foldRow('ZQEK', 1, { ok: false, text: `deal not checked: a review of 11-03 names ${LONG} and could not be dated against this setup`, reason: null, source: null })] },
    funds: funds({ rows: [fundRow('XQCY', LONG, 12.345, 0), fundRow('XQBI', 'Biotech', 0.44, 1)], stale: [{ symbol: 'XQOL', state: 'stale', reason: `last bar ${DASH_PRIOR} is older than the session ${DASH_AS_OF}` }] }),
    top_watch: top({ rows: [topRow(1, 'ZQVA', { group: LONG, close: 1234.56, buy_above: 1298.7, stop: 1190.25, holding: ['pivot over a falling 200-day average, two closes needed', 'deal not checked', 'splits not proven', 'RS 65'] }), ...TOP_NAMES.slice(1).map((s, i) => topRow(i + 2, s))] }),
  };
}

/** One reply per state of the page. A fresh copy on every call. */
export function dashCases(): Record<string, unknown> {
  const seen = { industry: 8, momentum: 2 };
  const ok = { mom_12_1: 0.42, vs_bill: 'pass', vs_spy: 'pass' };
  return clone({
    live_shape: reply(),
    qualified: qualified(),
    market_blocked: blocked('correction'),
    defensive: blocked('defensive'),
    waiting_check: withRows(decided(6, {
      ...why('needs_deal_check', '2 need a deal check', counts(8, { ...seen, eligibility: 2, structure: 2, needs_deal_check: 2 })),
      folds: { blocked_by_market: [], needs_deal_check: ['ZQCA', 'ZQDO'].map((s, i) => foldRow(s, i, DEAL_OPEN)) },
    }), ['ZQCA', 'ZQDO'].map((s) => uRow(s, { ...ok, outcome: 'needs_deal_check', first_fail: 'deal_check', reason: 'deal not checked', eligibility: { status: 'needs_deal_check', reasons: ['deal_not_checked'] }, sst: { rule: 'SST-5W', state: 'ready' } }))),
    building: waiting('warming', 'still building', 'still_building', 'still building', 'SEPA Short Term list not ready: still building'),
    old_session: waiting('error', `it was built for session ${DASH_PRIOR}, the last session is ${DASH_AS_OF}`, 'sst_failed',
      `SST list failed: it was built for session ${DASH_PRIOR}, the last session is ${DASH_AS_OF}`,
      `SEPA Short Term list not ready: it was built for session ${DASH_PRIOR}, the last session is ${DASH_AS_OF}`),
    failed: waiting('error', 'TimeoutError', 'sst_failed', 'SST list failed: TimeoutError', 'SEPA Short Term list not ready: TimeoutError'),
    none_left: decided(6, {
      ...why('no_industry', 'no industry in trend', counts(6, { names_not_read: 6 })), industries: [], industries_qualifying_n: 0, charts: {},
      universe: { n: 6, rows: unread(6).map((r) => ({ ...r, reason: 'industry ETF inactive' })), no_etf_industries: [], no_label_n: 0, industries_all: FUND_STATES.map((f) => ({ ...f, state: 'inactive', reason: 'industry ETF inactive', entry_date: null })) },
      funds: funds({ rows: [], in_trend_n: 0, beat_spy_n: 0 }), top_watch: topEmpty('No stock passes today.', { pool_n: 300, dropped: { 'fund not in trend': 300 } }),
    }),
    splits_not_read: withRows(decided(6, { ...why('none_eligible', 'momentum yes, none eligible', counts(8, seen)), splits_reason: 'splits on file not read: TimeoutError' }),
      ['ZQCA', 'ZQDO'].map((s) => uRow(s, { ...ok, first_fail: 'eligibility', reason: 'splits not read', eligibility: { status: 'blocked', reasons: ['splits_not_read'] } }))),
    funds_stale: decided(6, {
      ...why('no_industry', 'no industry in trend', counts(6, { names_not_read: 6 })), industries: [], industries_qualifying_n: 0, charts: {},
      universe: { n: 6, rows: unread(6).map((r) => ({ ...r, reason: 'industry ETF stale' })), no_etf_industries: [], no_label_n: 0, industries_all: FUND_STATES.map((f, i) => ({ ...f, state: i < 2 ? 'stale' : 'inactive', reason: i < 2 ? 'industry ETF stale' : 'industry ETF inactive', entry_date: null })) },
      funds: funds({ rows: [], in_trend_n: 0, beat_spy_n: 0, stale: [{ symbol: 'XQBI', state: 'stale', reason: `last bar ${DASH_PRIOR} is older than the session ${DASH_AS_OF}` }], not_in_cache: ['XQOL'] }),
      top_watch: topEmpty('No stock passes today.', { pool_n: 300, dropped: { 'fund not in trend': 298, 'fund not read': 2 } }),
    }),
    sst_bars_old: withRows(decided(6, {
      ...why('no_structure', 'momentum yes, no structure', counts(8, { ...seen, eligibility: 2 })), sst: { state: 'ready', reason: null, as_of: DASH_PRIOR },
      top_watch: topEmpty('No stock passes today.', { pool_n: 300, dropped: { 'no setup': 300 } }),
    }), ['ZQCA', 'ZQDO'].map((s) => uRow(s, { ...ok, first_fail: 'structure', reason: 'no setup', eligibility: { status: 'eligible', reasons: [] } }))),
    missing: missing(),
    long_words: longWords(),
    error: { state: 'error', view: 'antonacci', reason: 'TimeoutError' },
    off: { state: 'off' },
  });
}

/** One not-known market line, for a test that needs it beside a case above. */
export const DASH_MARKET_UNKNOWN = MARKET_OPEN;
