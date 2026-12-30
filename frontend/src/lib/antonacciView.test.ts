/* The Antonacci dashboard's read of one reply (spec antonacci-dash rev 2 §9 WP-1, 2026-12-29). Every reply is made up. Negative
 * cases marked N. The lead's ruling of 2026-12-29 on status cards 1 and 2 (green on a decided pass, never on a missing
 * input) replaces the spec's teal and is pinned here. */
import { describe, expect, it } from 'vitest';
import SRC from './antonacciView.ts?raw';
import WORLD_SRC from '../components/__fixtures__/antonacciDashWorld.ts?raw';
import FX from '../components/__fixtures__/antonacci_2026_12_24.json';
import { DASH_AS_OF, DASH_PRIOR, dashCases } from '../components/__fixtures__/antonacciDashWorld';
import { ANTONACCI_CAVEAT_FALLBACK, parseAntonacci, type AntReply, type AntUniverseRow } from './antonacci';
import {
  ANT_EMPTY_STATE, ANT_SERVED_CAVEAT, ANT_STATE, HOUSE_PASS_TONE, SPY_BILL_PASS_TONE, antBoardState, antGaps, antWait, barAt, barScale, cardPill,
  caveatLine, gapText, gateRows, houseTone, leadOf, marketFoldTone, outcomeTone, sameWords, spyBillTone, type AntBoardState,
} from './antonacciView';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const COUNTS = { names: 9, industry: 0, momentum: 0, eligibility: 0, structure: 0, deal_check: 0, names_not_read: 0 };
/** A decided board: everything read, nothing left, no gap. */
const board = (code: string | null, over: Any = {}): AntReply => ({
  state: 'ready', header: 'h', as_of: DASH_AS_OF, cards: [], industries: [], industries_qualifying_n: 1, industries_unverified_in_trend_n: 0,
  reads: { spy_vs_bill: { state: 'risk_on', spy: 0.06, bill: 0.03 }, house_market: { state: 'not_correction' } },
  folds: { blocked_by_market: [], needs_deal_check: [] }, charts: {}, sst: { state: 'ready', as_of: DASH_AS_OF, reason: null }, splits_reason: null,
  universe: { n: 9, rows: [], industries_all: [{ labels: ['A'], etf: 'XQA', qualified: true, state: 'active' }, { labels: ['B'], etf: 'XQB', qualified: false, state: 'inactive' }] },
  empty_reason: code ? { headline: 'No qualified setup.', code, text: 't', counts: COUNTS } : null, ...over,
}) as AntReply;
const row = (over: Partial<AntUniverseRow>): AntUniverseRow => ({ symbol: 'ZQAA', outcome: 'blocked', first_fail: null, ...over });
const rows = (...xs: Partial<AntUniverseRow>[]) => ({ universe: { ...board(null).universe, rows: xs.map(row) } });
const texts = (r: AntReply) => antGaps(r).map((g) => g.text);

describe('the board state', () => {
  const CODES: [string, AntBoardState][] = [
    ['still_building', 'building'], ['sst_failed', 'failed'], ['session_not_read', 'input_missing'], ['bill_not_loaded', 'input_missing'], ['spy_bill_unknown', 'input_missing'],
    ['market_unknown', 'input_missing'], ['needs_deal_check', 'waiting_check'], ['in_trend_holdings_unverified', 'waiting_check'], ['spy_below_bill', 'market_blocked'],
    ['market_correction', 'market_blocked'], ['no_industry', 'none_left'], ['no_momentum', 'none_left'], ['none_eligible', 'none_left'], ['no_structure', 'none_left'],
  ];
  it.each(CODES)('code %s is %s', (code, state) => { expect(antBoardState(board(code))).toBe(state); });
  it('the 14 codes and no other', () => { expect(Object.keys(ANT_EMPTY_STATE).sort()).toEqual(CODES.map(([c]) => c).sort()); });
  it('a list still building beats any code and any card', () => {
    const warming = { state: 'warming', reason: 'still building' };
    expect(antBoardState(board('no_industry', { sst: warming }))).toBe('building');
    expect(antBoardState(board(null, { sst: warming, cards: [{}] }))).toBe('building');
  });
  it('a served card is qualified, whatever the gaps', () => {
    expect(antBoardState(board(null, { cards: [{}], splits_reason: 'splits on file not read: X' }))).toBe('qualified');
  });
  it('the server\'s other-session sentence is an old session', () => {
    expect(antBoardState(board('sst_failed', { sst: { state: 'error', reason: `it was built for session ${DASH_PRIOR}, the last session is ${DASH_AS_OF}` } }))).toBe('old_session');
  });
  it.each([['TimeoutError', DASH_PRIOR], ['no SEPA Short Term entry', null], [null, null], ['the read says it was built for session X', null]])('N: any other error reason (%s) is a failure, also when the days differ', (reason, as_of) => {
    expect(antBoardState(board('sst_failed', { sst: { state: 'error', reason, as_of } }))).toBe('failed');
  });
  it.each(['new_code', '', 'constructor', 'toString', null, 7])('N: an unknown code (%s) is not known, never a finished zero', (code) => {
    expect(antBoardState(board('x', { empty_reason: { headline: 'h', code, text: 't' } }))).toBe('not_known');
  });
  it('N: missing parts never throw and never read as decided', () => {
    expect(antBoardState(board(null))).toBe('not_known');
    expect(antBoardState(board('no_industry', { sst: undefined }))).toBe('none_left');
    const bare = { state: 'ready', cards: null, reads: null, universe: null, empty_reason: null, sst: null } as unknown as AntReply;
    expect([antBoardState(bare), antGaps(bare), gateRows(bare, 'not_known')]).toEqual(['not_known', [], []]);
  });
  it('only the three states of a list that is not usable ask for a wait', () => {
    expect((Object.keys(ANT_STATE) as AntBoardState[]).filter((s) => antWait(s))).toEqual(['building', 'old_session', 'failed']);
  });
  it('N: every state has its own words, and green is the qualified one alone', () => {
    const all = Object.values(ANT_STATE);
    expect(new Set(all.map((s) => s.word)).size).toBe(all.length);
    const own = all.map((s) => s.headline).filter(Boolean);
    expect(new Set(own).size).toBe(own.length);
    expect(own.join()).not.toMatch(/No qualified setup/);
    expect((Object.keys(ANT_STATE) as AntBoardState[]).filter((s) => ANT_STATE[s].tone === 'good')).toEqual(['qualified']);
    for (const s of all) if (!s.final) expect(s.headline).toBeTruthy();       // the served headline is not true yet
  });
});

describe('gaps: a zero with something unread is not finished', () => {
  const ELIG = { first_fail: 'eligibility', eligibility: { status: 'blocked', reasons: ['splits_not_read'] } };
  const GAPS: [string, Any, string, string][] = [
    ['none_eligible', { splits_reason: 'splits on file not read: TimeoutError' }, 'splits', 'splits on file not read: TimeoutError'],
    ['no_industry', { universe: { n: 0, rows: [], industries_all: [{ state: 'active' }, { state: 'inactive' }, { state: 'stale' }] } }, 'funds', '1 of 3 industry funds: bars old or missing'],
    ['no_momentum', rows({ first_fail: 'momentum', vs_spy: 'pass', vs_bill: 'unknown' }), 'momentum', '1 stocks: 12-1 not decided'],
    ['none_eligible', rows(ELIG, ELIG), 'eligibility', '2 stocks: checks not read'],
    ['no_structure', { sst: { state: 'ready', as_of: DASH_PRIOR } }, 'sst_bars', `Short Term bars stop at ${DASH_PRIOR}`],
    ['no_industry', { industries_qualifying_n: 0, industries_unverified_in_trend_n: 2 }, 'holdings', '2 in trend, holdings not verified'],
  ];
  it.each(GAPS)('%s with a gap is inputs missing, and says which', (code, over, id, text) => {
    const r = board(code, over);
    expect(antBoardState(r)).toBe('input_missing');
    expect(texts(r)).toEqual([text]);
    expect(gapText(antGaps(r), id as Any)).toBe(text);
  });
  it.each(['no_momentum', 'none_eligible', 'no_structure'])('N: %s: one industry qualifies, another is in trend with holdings not verified = never a finished zero', (code) => {
    // The critic's shape (verify.md V1): one fund verified, one in trend and not verified, whose stock was never read.
    const r = board(code, { industries_qualifying_n: 1, industries_unverified_in_trend_n: 1, empty_reason: { headline: 'No qualified setup.', code, text: 't', counts: { ...COUNTS, names: 2, industry: 1, names_not_read: 1 } } });
    expect(antBoardState(r)).toBe('input_missing');
    expect(ANT_STATE[antBoardState(r)]).toMatchObject({ tone: 'warn', word: 'Inputs missing' });
    expect(texts(r)).toEqual(['1 in trend, holdings not verified']);
    expect(gateRows(r, 'input_missing').find((g) => g.key === 'industry')!.text).toBe('1, not all read');
  });
  it('N: no unverified fund in trend, or a count that is not served, is no gap', () => {
    for (const n of [0, null, undefined, NaN, '1']) expect(texts(board('no_momentum', { industries_unverified_in_trend_n: n }))).toEqual([]);
  });
  it.each(['none_eligible', 'no_industry', 'no_momentum', 'no_structure'])('N: %s with no gap is a finished zero', (code) => {
    expect(antGaps(board(code))).toEqual([]);
    expect(antBoardState(board(code))).toBe('none_left');
  });
  it('N: a stock behind SPY is decided, whatever the bill says', () => {
    expect(texts(board('no_momentum', rows({ first_fail: 'momentum', vs_spy: 'fail', vs_bill: 'unknown' }, { first_fail: 'momentum', vs_spy: 'pass', vs_bill: 'fail' })))).toEqual([]);
  });
  it('an eligibility status of unknown is a gap; N: a real reason beside the unread one is not, nor is an empty list of reasons', () => {
    const one = (eligibility: Any) => texts(board('none_eligible', rows({ first_fail: 'eligibility', eligibility }))).length;
    expect(one({ status: 'unknown', reasons: [] })).toBe(1);
    expect(one({ status: 'blocked', reasons: ['splits_not_read', 'session_not_read'] })).toBe(1);
    expect(one({ status: 'blocked', reasons: ['splits_not_read', 'liquidity'] })).toBe(0);
    expect(one({ status: 'blocked', reasons: [] })).toBe(0);
    expect(one({ status: 'blocked', reasons: null })).toBe(0);
    expect(one(undefined)).toBe(0);
  });
  it('N: bars are old only when both days are served and theirs is earlier', () => {
    for (const as_of of [DASH_AS_OF, '2031-12-01', null, undefined, '', 'yesterday']) expect(texts(board('no_structure', { sst: { state: 'ready', as_of } }))).toEqual([]);
    expect(texts(board('no_structure', { as_of: null, sst: { state: 'ready', as_of: DASH_PRIOR } }))).toEqual([]);
  });
  it('N: a gap never repeats the served reason beside it', () => {
    expect(texts(board('in_trend_holdings_unverified', { industries_qualifying_n: 0, industries_unverified_in_trend_n: 2 }))).toEqual([]);
    expect(texts(board('bill_not_loaded', rows({ first_fail: 'momentum', vs_spy: 'pass', vs_bill: 'unknown' })))).toEqual([]);
  });
  it('N: a gap never changes a market block, a waiting check or a failure', () => {
    const gap = { splits_reason: 'splits on file not read: X' };
    expect(['market_correction', 'spy_below_bill', 'needs_deal_check', 'new_code'].map((c) => antBoardState(board(c, gap)))).toEqual(['market_blocked', 'market_blocked', 'waiting_check', 'not_known']);
    expect(texts(board('market_correction', gap))).toHaveLength(1);          // still printed
  });
  it('N: blank or non-text split words are no gap', () => {
    for (const splits_reason of ['', '  ', null, undefined, 4]) expect(texts(board('none_eligible', { splits_reason }))).toEqual([]);
  });
});

describe('gate by gate', () => {
  const at = (r: AntReply) => gateRows(r, antBoardState(r)).map((x) => x.text);
  const withCounts = (code: string, c: Any, over: Any = {}) => board(code, { ...over, empty_reason: { headline: 'h', code, text: 't', counts: { ...COUNTS, ...c } } });
  it('the bill is missing: the pool and the industry gate are counted, the rest is not decided', () => {
    expect(at(withCounts('bill_not_loaded', { names: 2, industry: 2 }))).toEqual(['2', '2', 'not decided', 'not decided', 'not decided', 'not decided', '0']);
  });
  it('the session is missing: nothing after the pool is decided', () => {
    expect(at(withCounts('session_not_read', {}))).toEqual(['9', ...Array(5).fill('not decided'), '0']);
  });
  it('N: every fund in trend is unverified: no stock was read, so no gate prints a zero', () => {
    const r = withCounts('in_trend_holdings_unverified', { names_not_read: 9 }, { industries_qualifying_n: 0, industries_unverified_in_trend_n: 2 });
    expect(antBoardState(r)).toBe('waiting_check');
    expect(at(r)).toEqual(['9', ...Array(5).fill('not decided'), '9']);
  });
  it('a gap on a gate that let some through says not all were read, and the later gates keep their counts', () => {
    expect(at(withCounts('none_eligible', { industry: 6, momentum: 4, eligibility: 2, structure: 1 }, { splits_reason: 'x' }))).toEqual(['9', '6', '4', '2, not all read', '1', '0', '0']);
  });
  it('N: a gap with a zero hides it and every zero after it', () => {
    expect(at(withCounts('none_eligible', { industry: 6, momentum: 4 }, { splits_reason: 'x' }))).toEqual(['9', '6', '4', 'not decided', 'not decided', 'not decided', '0']);
  });
  it('N: a market-wide unknown hides no stock gate, and a finished zero prints its zeros', () => {
    const c = { industry: 6, momentum: 4, eligibility: 3, structure: 2, deal_check: 1 };
    for (const code of ['spy_bill_unknown', 'market_unknown']) expect(at(withCounts(code, c))).toEqual(['9', '6', '4', '3', '2', '1', '0']);
    expect(at(withCounts('no_momentum', { industry: 6 }))).toEqual(['9', '6', '0', '0', '0', '0', '0']);
  });
  it('N: not drawn while the list is not usable, or when no count is served', () => {
    for (const s of ['building', 'old_session', 'failed'] as const) expect(gateRows(board('no_industry'), s)).toEqual([]);
    for (const counts of [undefined, null, {}, [], { names: 'nine' }]) expect(gateRows(board('x', { empty_reason: { headline: 'h', code: 'no_industry', text: 't', counts } }), 'none_left')).toEqual([]);
  });
  it('with cards the funnel is read; N: a count that was not served says so', () => {
    const r = board(null, { cards: [{}], funnel: { names: 3, industry: 2, momentum: NaN } });
    expect(at(r)).toEqual(['3', '2', 'not served', 'not served', 'not served', 'not served', 'not served']);
    expect(gateRows(r, 'qualified').map((x) => x.label)).toEqual(['in the pool', 'industry ETF in trend', '12-1 above bill and SPY', 'eligible', 'SST structure Ready', 'deal checked', 'Not read, their industry does not qualify']);
  });
});

describe('tones', () => {
  it('RULING 2026-12-29, status card 1: pass is green, below the bill is red, unknown and missing are amber', () => {
    expect(SPY_BILL_PASS_TONE).toBe('good');
    expect(spyBillTone({ state: 'risk_on', spy: 0.06, bill: 0.03 })).toBe('good');
    expect(spyBillTone({ state: 'risk_on', spy: 0, bill: 0 })).toBe('good');
    expect(spyBillTone({ state: 'defensive', spy: null, bill: null })).toBe('bad');
    expect(spyBillTone({ state: 'unknown', spy: 0.06, bill: null, reason: 'Treasury-bill rate not loaded' })).toBe('warn');
  });
  it('N: card 1 is never green on a missing input', () => {
    const bad: Any[] = [null, undefined, {}, { state: null }, { state: 'unknown', spy: 0.06, bill: 0.03 }, { state: 'RISK_ON', spy: 0.06, bill: 0.03 }, { state: 'risk_on' }, { state: 'risk_on', spy: null, bill: 0.03 },
      { state: 'risk_on', spy: 0.06, bill: null }, { state: 'risk_on', spy: NaN, bill: 0.03 }, { state: 'risk_on', spy: '0.06', bill: 0.03 }];
    expect(bad.map(spyBillTone)).toEqual(bad.map(() => 'warn'));
  });
  it('RULING 2026-12-29, status card 2: no correction is green, a correction is red, unknown and missing are amber', () => {
    expect(HOUSE_PASS_TONE).toBe('good');
    expect(houseTone({ state: 'not_correction' })).toBe('good');
    expect(houseTone({ state: 'correction' })).toBe('bad');
    const bad: Any[] = [null, undefined, {}, { state: null }, { state: '' }, { state: 'unknown' }, { state: 'NOT_CORRECTION' }, { state: 'not read' }];
    expect(bad.map(houseTone)).toEqual(bad.map(() => 'warn'));
  });
  it('the market fold is red only on a decided block; N: amber when the house is not read, never green', () => {
    const fold = (house: Any, spy: Any) => marketFoldTone({ house_market: house, spy_vs_bill: spy });
    expect(fold({ state: 'correction' }, { state: 'unknown' })).toBe('bad');
    expect(fold({ state: 'unknown' }, { state: 'defensive' })).toBe('bad');
    expect(fold({ state: 'unknown' }, { state: 'risk_on' })).toBe('warn');
    expect(fold({ state: 'not_correction' }, { state: 'risk_on', spy: 0.06, bill: 0.03 })).toBe('warn');
    expect(marketFoldTone(null as Any)).toBe('warn');
  });
  it('the A to Z dot; N: blocked and an unknown outcome have none', () => {
    expect(['card', 'needs_deal_check', 'blocked_by_market', 'blocked', 'new', ''].map((o) => outcomeTone(o, 'bad'))).toEqual(['good', 'warn', 'bad', 'none', 'none', 'none']);
    expect(outcomeTone('blocked_by_market', 'warn')).toBe('warn');
  });
  it('the card pill; N: an unknown state is grey', () => {
    expect(cardPill('buy_ready')).toEqual({ text: 'Buy-ready', tone: 'good', solid: true });
    expect(cardPill('ready')).toEqual({ text: 'Setup ready', tone: 'good', solid: false });
    for (const s of ['', 'Ready', 'watch', undefined as Any]) expect(cardPill(s)).toEqual({ text: 'State not known', tone: 'none', solid: false });
  });
});

describe('a return against SPY\'s', () => {
  it('ahead, behind, level; N: a missing or non-number side is unknown, never behind', () => {
    expect([leadOf(0.2, 0.06), leadOf(-0.2, 0.06), leadOf(0.06, 0.06), leadOf(0, 0)]).toEqual(['ahead', 'behind', 'level', 'level']);
    for (const [a, b] of [[null, 0.06], [0.2, null], [NaN, 0.06], [0.2, Infinity], ['0.2', 0.06], [undefined, undefined]]) expect(leadOf(a, b)).toBe('unknown');
  });
  it('the scale holds zero and drops what is not a number; N: empty or flat is no scale', () => {
    expect(barScale([0.5, 0.06, null, NaN, '9'])).toEqual({ lo: 0, hi: 0.5 });
    expect(barScale([-0.3, -0.1])).toEqual({ lo: -0.3, hi: 0 });
    for (const xs of [[], [0, 0], [null, undefined, NaN, Infinity]]) expect(barScale(xs)).toBeNull();
  });
  it('the bar runs from zero to the value, the tick is SPY', () => {
    expect(barAt(0.5, 0.25, { lo: 0, hi: 0.5 })).toEqual({ from: 0, to: 100, tick: 50 });
    expect(barAt(-0.25, 0.25, { lo: -0.5, hi: 0.5 })).toEqual({ from: 25, to: 50, tick: 75 });
  });
  it('N: always inside 0 to 100, and no bar for a missing number or a broken scale', () => {
    expect(barAt(9, -9, { lo: -0.5, hi: 0.5 })).toEqual({ from: 50, to: 100, tick: 0 });
    const s = { lo: 0, hi: 1 };
    for (const b of [barAt(null, 0.1, s), barAt(0.1, null, s), barAt(NaN, 0.1, s), barAt(0.1, 0.1, null), barAt(0.1, 0.1, { lo: 0, hi: 0 }), barAt(0.1, 0.1, { lo: NaN, hi: 1 })]) expect(b).toBeNull();
  });
});

describe('the paper caveat', () => {
  it('today\'s served text, or none, has the short line', () => {
    expect((FX as Any).good.info.caveat).toBe(ANT_SERVED_CAVEAT);
    for (const s of [ANT_SERVED_CAVEAT, '', null, undefined]) expect(caveatLine(s)).toBe(ANTONACCI_CAVEAT_FALLBACK);
  });
  it('N: any other served text is printed whole, one word more included', () => {
    for (const s of [`${ANT_SERVED_CAVEAT} New.`, ANT_SERVED_CAVEAT.replace('7.7%', '7.6%'), ` ${ANT_SERVED_CAVEAT}`]) expect(caveatLine(s)).toBe(s);
  });
});

describe('the made-up world, and the source', () => {
  const STATES: Record<string, AntBoardState> = {
    live_shape: 'input_missing', qualified: 'qualified', market_blocked: 'market_blocked', defensive: 'market_blocked', waiting_check: 'waiting_check', building: 'building',
    old_session: 'old_session', failed: 'failed', none_left: 'none_left', splits_not_read: 'input_missing', funds_stale: 'input_missing', sst_bars_old: 'input_missing', missing: 'not_known', long_words: 'qualified',
  };
  it('one case per state, each read as it is named', () => {
    const cases = dashCases();
    expect(Object.keys(cases).sort()).toEqual([...Object.keys(STATES), 'error', 'off'].sort());
    for (const [name, state] of Object.entries(STATES)) {
      const p = parseAntonacci(cases[name]);
      expect(p.phase, name).toBe('ready');
      expect(antBoardState(p.reply!), name).toBe(state);
    }
    expect([parseAntonacci(cases.error).phase, parseAntonacci(cases.off).phase]).toEqual(['error', 'off']);
    expect(texts(cases.live_shape as AntReply)).toEqual(['3 in trend, holdings not verified']);
  });
  it('N: the world has made-up tickers and 2031 days only (the chart starts in 2030), and a fresh copy each call', () => {
    const all = JSON.stringify(dashCases());
    expect([...new Set([...all.matchAll(/\b(20\d\d)-\d\d-\d\d/g)].map((m) => m[1]))].sort()).toEqual(['2030', '2031']);
    const names = [...new Set([...all.matchAll(/"(?:symbol|etf|fund)":"([^"]+)"/g)].map((m) => m[1]))];
    expect(names.length).toBeGreaterThan(600);
    expect(names.filter((n) => !/^(ZQ|XQ|XJ|XZ)[A-Z]{2}$/.test(n))).toEqual([]);
    const a = dashCases();
    (a.qualified as Any).cards.length = 0;
    expect((dashCases().qualified as Any).cards).toHaveLength(2);
    expect(WORLD_SRC).not.toMatch(/antonacciView|AntonacciParts/);           // the base commit has neither
  });
  it('N: pure: no fetch, no store, no re-ranking, no React, and no banned word', () => {
    const code = SRC.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
    expect(code).not.toMatch(/fetch\(|useAntonacci|\/api\/|placeOrder|subscribe|pushKind|watchlist|gajjala|localStorage|\.sort\(|\.reverse\(/i);
    expect(SRC).not.toMatch(/bounce/i);
    expect(Array.from(code.matchAll(/from '([^']+)'/g)).map((m) => m[1])).toEqual(['./antonacci']);
  });
});

describe('a reason that only repeats the headline', () => {
  const H = ANT_STATE.building.headline;
  it.each(['still building', 'Still Building.', ' still building! ', 'No result yet', 'Still building. No result yet.'])('%j says it again', (r) => { expect(sameWords(H, r)).toBe(true); });
  it.each(['still building: the last try timed out', 'building', 'not building', 'Reason not served', '', '.', null, undefined])('N: %j does not', (r) => { expect(sameWords(H, r)).toBe(false); });
  it('N: with no headline nothing is a repeat', () => { expect([sameWords(null, 'x'), sameWords(undefined, ''), sameWords('', '')]).toEqual([false, false, false]); });
});
