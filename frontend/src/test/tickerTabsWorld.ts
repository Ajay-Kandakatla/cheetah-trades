/* One world for the ticker-link checks (2026-12-26): every named tab, fed by the fixtures its own tests use. `answer` is the
 * API: a path in, the stored body out, nothing else. Test data only; the names in it are the fixtures' own. */
import watchList from './fixtures/common_watch.json';
import ggHand from '../components/__fixtures__/gajjala_board_2026_10_13.json';
import ggOpen from '../components/__fixtures__/gajjala_on_open_golden_2026_10_15.json';
import ggPot from '../components/__fixtures__/gajjala_potential_golden_2026_10_15.json';
import ggTrack from '../components/__fixtures__/gajjala_track_record_golden_2026_10_16.json';
import ggFrames from '../components/__fixtures__/gajjala_card_frames_FOFO_2026_11_27.json';
import ggWatch from '../components/__fixtures__/gajjala_watch_board_2026_11_15.json';
import ggPast from '../components/__fixtures__/gajjala_past_aplus_luk_2026_12_14.json';
import roster from '../lib/__fixtures__/ggwRunRoster.golden.json';
import stockfessor from '../components/__fixtures__/stockfessor_board_2026_12_13.json';
import sst from '../components/__fixtures__/sst_2026_12_24.json';
import ant from '../components/__fixtures__/antonacci_2026_12_24.json';
import dm from '../components/__fixtures__/dual_momentum_tab_live_2026_09_29.json';
import dmNext from '../components/__fixtures__/dm_next_in_line_2026_12_19.json';
import hb from '../components/__fixtures__/high_beta_board_2026_10_14.json';
import lukUc from '../components/__fixtures__/luk_sector_undercuts_2026_12_30.json';

/* ✂️ Its answers live with the backend's tests. Read off disk here (antonacciCss's way), never imported: the image builds from frontend/ alone. */
const fsMod: any = await import(/* @vite-ignore */ ('node:' + 'fs')); // eslint-disable-line @typescript-eslint/no-explicit-any
const stCross: Any = JSON.parse(fsMod.readFileSync('../backend/tests/fixtures/short_term_cross_served_2026_12_30.json', 'utf8'));

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const clone = (x: unknown): Any => JSON.parse(JSON.stringify(x));

/** The two served boards that live with the backend's tests; the caller reads them off disk. */
export type BackendBoards = { luk: Any; bnf: Any };
export const LUK_FILE = 'backend/tests/fixtures/luk/luk_board_golden_2026_11_01.json';
export const BNF_FILE = 'backend/tests/fixtures/bnf_dip_served_2026_12_10.json';

const source = (r: Any, key: string): Any => r.blocks.flatMap((b: Any) => b.sources).find((s: Any) => s.key === key);

/** The Watch List with something in every place a ticker is printed: both strips, cards, folds, a history, every chart kind. */
function watchListBody(): Any {
  const r = clone(watchList.on);
  const card = source(r, 'gajjala').cards[1];
  const swing = (symbol: string, kind: string, over: Any = {}) => ({
    ...clone(card), playbook: 'swing', symbol, setup_key: `s-${symbol}`, fresh_until: null, state: 'armed', is_top: false, also: ['Antonacci'],
    chart: { kind, url: `/chart-maps/common-watch/chart/x/${symbol}?setup=s`, frame: '1D', frame_label: 'Daily', params: {} }, ...over,
  });
  const put = (key: string, cards: Any[]) => {
    const s = source(r, key);
    s.cards = cards; s.list_total = cards.length; s.status = 'live';
    s.top = { can_hold: true, setup_key: cards[0].setup_key, symbol: cards[0].symbol, reason: null };
    cards[0].is_top = true;
  };
  put('minervini', [swing('CXW', 'sst', { chart: { kind: 'sst', url: '/sepa/short-term/chart/SST-CH-MID/CXW', frame: '1D', frame_label: 'Daily', params: { rule: 'SST-CH-MID' } } }), swing('BRK.B', 'daily')]);
  put('antonacci', [swing('CART', 'antonacci')]);
  put('patterns', [swing('MMMM', 'daily')]);
  source(r, 'luk').history = clone((watchList.variants as Any).weekend_gajjala.history);
  return r;
}

const BARS = Array.from({ length: 30 }, (_, i) => ({ t: `2026-11-${String(i + 1).padStart(2, '0')}`, o: 30 + i / 5, h: 31 + i / 5, l: 29 + i / 5, c: 30.4 + i / 5, v: 1e6 }));
const tile = (symbol: string): Any => ({ symbol, bars: BARS, bands: [], lines: [], markers: [], curves: [] });
const sstChart = (rule: string, symbol: string): Any => ({ v: 1, state: 'ready', chart: { v: 1, strategy: 'sst', symbol, rule, title: 'Mid cheat', frame: 'D',
  frame_text: 'Daily', as_of: '2026-11-30', bars: BARS.map((b) => ({ ...b, t1: b.t })), lines: [], volume_avg: null, boxes: [], levels: [], marks: [], bar_labels: [], facts: [], notes: [], missing: [] } });

function gajjalaBody(sub: string): Any {
  const hand = (ggHand as Any).boards, open = (ggOpen as Any).boards, pot = (ggPot as Any).boards;
  let b: Any;
  if (sub === 'stockfessor') {
    b = clone(hand.bull_flag);
    const g = clone((stockfessor as Any).ok);
    Object.assign(b, { sub: 'stockfessor', sub_resolved_from: 'param', stockfessor: g.block, tiles: g.tiles, empty_note: null });
  } else if (sub === 'past_aplus') b = clone(ggPast);
  else if (sub === 'track_record') b = clone((ggTrack as Any).boards['5d']);
  else if (sub === 'potential') b = clone(pot.potential);
  else if (hand[sub]) b = clone(hand[sub]);
  else b = clone(hand.bull_flag);
  if (sub === 'bull_flag') {
    b.enterable = clone(open.bull_flag.enterable);
    b.potential = clone(pot.bull_flag.potential);
    b.broker_flags = { ...b.broker_flags, editable: true, symbols: ['ABCD'] };
  }
  if (sub === 'premarket') b.day2 = { title: 'day two', rows: [{ symbol: 'PFAI', text: 'PFAI · day two', href: '/chart-maps?tab=gajjala&sub=bull_flag&focus=PFAI' }] };
  b.session = { ...(b.session || {}), refresh_sec: 0 };
  return b;
}

const PATTERNS = { ok: true, generated_at: 1789000000, validation: {}, results: [
  { symbol: 'BKH', pattern: 'cup_with_handle', status: 'confirmed', confirmed_date: '2026-09-09', last_close: 72.82, neckline: 74.16, stop: 70.51,
    target: 78.24, ext_past_confirm_pct: 0.4, lows: [{ price: 70.1, date: '2026-07-14' }], sepa: { is_candidate: true, rs_rank: 71, stage: 2 } },
  { symbol: 'CRC', pattern: 'double_bottom', status: 'forming', to_confirm_pct: 1.8, last_close: 56.7, neckline: 57.7, stop: 50.51, target: 62.21,
    lows: [{ price: 50.9, date: '2026-08-01' }], sepa: {} }] };
const VERDICTS = { generated_at: 1789000000, n_symbols: 2, verdicts: [
  { symbol: 'BKH', matches: [PATTERNS.results[0]], no_match: false, candles: { formations: [] }, sepa: { rs_rank: 71, stage: 2 } },
  { symbol: 'NOPAT', matches: [], no_match: true, candles: { formations: [] }, sepa: { rs_rank: 5, stage: 1 } }] };

const EPOCH = 1795000000;
const RUNNERS = { state: 'ok', title: '📅 runners', text: '2', refresh_sec: 0, fold_at: 8, fold_at_phone: 3, more_text: '+{n} more', less_text: 'less', n: 2,
  n_not_read: 0, no_bars: 0, removed_text: 'gone', removed: [{ symbol: 'VIVS', run_text: '+241%', today_pct: 1, text: 'gone' }],
  rows: ['MEDS', 'MSS'].map((symbol) => ({ symbol, run_pct: 50, run_text: '+50%', timing: null, timing_text: null, peak_et: null, float_text: null, float_title: null,
    past_winner_text: null, past_winner_title: null, broker_text: null, today_state: null, today_pct: null, today_text: null, title: null })) };

const POT = { symbol: 'VESI', setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', text: 'near its high', state: 'armed', live: true, kind: 'armed', url: '/chart-maps?tab=gajjala&focus=VESI' };
const STRIPS = { newpot: { state: 'ok', lead: '🆕', seen_label: '✓', items: [POT] }, eodpot: { state: 'ok', lead: '🌙', title: 'last night', items: [{ ...POT, symbol: 'GLXG' }] } };

/** GET `url` → the body. A path nobody fixed answers empty. */
export function answer(url: string, be: BackendBoards): Any {
  const u = new URL(url, 'http://x');
  const p = u.pathname, q = u.searchParams;
  const ends = (s: string) => p.endsWith(s);
  const last = decodeURIComponent(p.slice(p.lastIndexOf('/') + 1));
  if (ends('/auth/me')) return { email: 'owner', display_name: 'owner', given_name: null, picture: null, is_default_user: false, is_admin: true, is_primary_admin: true };
  if (ends('/chart-maps/common-watch')) return watchListBody();
  if (p.includes('/common-watch/chart/')) {
    if (p.includes('/gajjala/')) return { state: 'ok', symbol: last, payload: { ...clone(ggFrames), symbol: last } };
    if (p.includes('/luk/')) return { state: 'ok', symbol: last, payload: { ...clone(be.luk.default.tiles[0]), symbol: last } };
    return { state: 'ok', symbol: last, payload: tile(last) };
  }
  if (p.includes('/chart-maps/gajjala/frames/')) return { ...clone(ggFrames), symbol: last };
  if (ends('/chart-maps/gajjala-watch/runners')) return RUNNERS;
  if (p.includes('/gajjala-watch/runners')) return q.get('symbol') === 'BGLC' ? clone((roster as Any).track_symbol) : p.endsWith('/track') ? clone((roster as Any).track_all) : {};
  if (ends('/chart-maps/gajjala-watch')) return { ...clone(ggWatch), refresh_sec: 0, runners: clone((roster as Any).runners), ...STRIPS };
  if (ends('/chart-maps/gajjala')) return gajjalaBody(q.get('sub') || 'bull_flag');
  if (ends('/chart-maps/luk')) {
    const s = q.get('sub') || '';
    const b = clone(be.luk[s] ?? be.luk.default);
    b.session = { ...b.session, refresh_sec: 0 };
    delete b.pass.next_read_sec;
    b.strip.folded = false;
    return b;
  }
  if (ends('/chart-maps/sector-undercuts')) return { ...clone((lukUc as Any).ok_long), refresh_sec: null };
  if (ends('/chart-maps/bnf-dip')) return clone(be.bnf);
  if (ends('/chart-maps/short-term-cross')) return clone(stCross.ready);
  if (ends('/chart-maps')) {
    if (q.get('tab') === 'dual_momentum') { const b = clone(dm); b.dual_momentum_board.next_in_line = clone(dmNext); return { ...b, tab: 'dual_momentum' }; }
    if (q.get('tab') === 'high_beta') return clone((hb as Any).default);
    return { tab: q.get('tab'), count: 0, tiles: [] };
  }
  if (ends('/sepa/short-term/rules')) return clone((sst as Any).rules);
  if (ends('/sepa/short-term/deals')) return clone((sst as Any).deals);
  if (p.includes('/sepa/short-term/chart/')) return sstChart(decodeURIComponent(p.split('/').slice(-2)[0]), last);
  if (ends('/sepa/short-term')) {
    const o = clone((sst as Any).not_correction);
    o.sections = [...o.sections, ...clone((sst as Any).correction.sections).filter((s: Any) => ['4', '5'].includes(s.section))];
    return o;
  }
  const charts = (ant as Any).good.charts;
  if (p.includes('/sepa/antonacci/fund/') || p.includes('/sepa/antonacci/stock/')) return { state: 'ready', symbol: last, chart: { ...clone(charts[last] ?? charts.CART), symbol: last } };
  if (ends('/sepa/antonacci')) {
    const g = clone((ant as Any).good);
    const top = (rank: number, symbol: string) => ({ rank, symbol, group: 'Biotech', fund: 'XBI', group_note: 'our label', close: 50, buy_above: 53, stop: 49, risk_pct: 7,
      to_go_pct: 5, setup: 'Five-week base', setup_state: 'ready', status: 'ready', deal_text: 'deal not checked', split_text: 'split history not proven' });
    const fund = (symbol: string, group: string) => ({ symbol, group, group_name: group, scope: 'narrow', trend_since: '2026-11-30', trend_since_on_or_before: false,
      mom_12_1: 0.5, spy_12_1: 0.045, stop: 48.79, dist_to_stop_pct: 20.5, mapped_label: null, holdings: 'unverified' });
    return { ...g, top_watch: { rows: [top(1, 'ZZTA'), top(2, 'ZZTB')] }, funds: { as_of: '2026-12-24', reason: null, text: 'Funds only.',
      rows: [fund('BUG', 'cyber'), fund('HACK', 'cyber')], stale: [{ symbol: 'KRE', state: 'stale', reason: 'last bar is old' }], not_in_cache: ['XYZ'] } };
  }
  if (p.includes('/patterns/qualifiers')) return VERDICTS;
  if (p.includes('/patterns/latest')) return PATTERNS;
  if (p.includes('/patterns/accuracy')) return { ok: true, patterns: {}, candles: {}, pending: 0 };
  if (p.includes('/sepa/candidate/')) return { base: { symbol: last, name: `${last} Inc`, score: 72, rating: 'B', last_close: 31.5, trend: { passed: 8, checks: {} } } };
  if (ends('/chart-maps/live')) return { session: 'closed', as_of_epoch: EPOCH, quotes: {}, asked: 0, served: 0, missing: [], fault: null };
  return p.includes('/chart-maps') || p.includes('/growth/') || p.includes('/prices/') ? {} : null;
}

/** Every string a body serves as a ticker, by the field it sits in. */
export function servedTickers(body: unknown, into: Set<string> = new Set()): Set<string> {
  if (Array.isArray(body)) body.forEach((x) => servedTickers(x, into));
  else if (body && typeof body === 'object') {
    for (const [k, v] of Object.entries(body)) {
      if (['symbol', 'ticker', 'etf', 'fund'].includes(k) && typeof v === 'string') into.add(v);
      if (['symbols', 'not_in_cache'].includes(k) && Array.isArray(v)) v.forEach((x) => { if (typeof x === 'string') into.add(x); });
      servedTickers(v, into);
    }
  }
  return into;
}

/** Every named tab, at an address that names its sub-view. `see` = tickers its fixture must draw; the first one is the one the
 *  round trip opens. */
export const TABS: { tab: string; url: string; see: string[] }[] = [
  { tab: 'Watch List, Intraday', url: '/chart-maps?tab=gajjala_watch', see: ['AAAA', 'BBBB', 'CCCC', 'DDDD', 'KKKK'] },
  { tab: 'Watch List, Swing', url: '/chart-maps?tab=gajjala_watch&cw=swing', see: ['CXW', 'BRK.B', 'CART', 'MMMM', 'GGGG'] },
  { tab: 'Gajjala, bull flag', url: '/chart-maps?tab=gajjala&sub=bull_flag', see: ['PFAI', 'BKYI', 'GGA', 'JJJ', 'ABCD', 'MEDS', 'VIVS'] },
  { tab: 'Gajjala, premarket', url: '/chart-maps?tab=gajjala&sub=premarket', see: ['YJ', 'LIFW', 'PFAI'] },
  { tab: 'Gajjala, potentials', url: '/chart-maps?tab=gajjala&sub=potential', see: ['BBB', 'GGG', 'ZZZ', 'PMX', 'CARY'] },
  { tab: 'Gajjala, track record', url: '/chart-maps?tab=gajjala&sub=track_record', see: ['HCAI', 'TGL', 'XLAB'] },
  { tab: 'Gajjala, intraday VCP', url: '/chart-maps?tab=gajjala&sub=intraday_vcp', see: ['AIXI'] },
  { tab: 'Gajjala, recap', url: '/chart-maps?tab=gajjala&sub=postmarket', see: ['AVGR'] },
  { tab: 'Gajjala, A+ tab', url: '/chart-maps?tab=gajjala_aplus', see: ['CABO', 'SFIX', 'LCARD'] },
  { tab: 'GG Watch', url: '/chart-maps?tab=gajjala_watch&view=gg', see: ['OMH', 'AMD', 'NVDA', 'HZN', 'BGLC', 'VESI', 'GLXG'] },
  { tab: 'Luk, opening range', url: '/chart-maps?tab=luk&sub=opening_range_high', see: ['AAA', 'BBB', 'QQQ', 'IWM'] },
  { tab: 'Luk, premarket scan', url: '/chart-maps?tab=luk&sub=premarket', see: ['AAA', 'EEE'] },
  { tab: 'Luk, track record', url: '/chart-maps?tab=luk&sub=track_record', see: ['AAA', 'QQQ'] },
  { tab: 'Luk, undercut by sector', url: '/chart-maps?tab=luk&sub=undercut', see: ['AAAA', 'MMMM', 'TTTT', 'EEEE', 'BBBB', 'CCCC', 'FFFF', 'DDDD', 'XLV', 'XLY', 'QQQ'] },
  { tab: 'Stock Fessor', url: '/chart-maps?tab=stockfessor', see: ['YSXT', 'FPSH', 'NXL', 'OLDR'] },
  { tab: 'BNF', url: '/chart-maps?tab=bnf_dip', see: ['SIGA', 'WDEEP', 'NOBX'] },
  { tab: 'Short-Term Cross', url: '/chart-maps?tab=short_term_cross', see: ['ZZTB', 'ZZTE', 'ZZTA', 'ZZTC', 'ZZTD'] },
  { tab: 'SEPA Short Term', url: '/sepa?view=short_term', see: ['EXEL', 'CUZ', 'CXW', 'LIND'] },
  { tab: 'Antonacci', url: '/sepa?view=antonacci', see: ['CART', 'ZZTA', 'XBI', 'BUG', 'KRE', 'SMH'] },
  { tab: 'Dual Momentum', url: '/chart-maps?tab=dual_momentum&dm=cap', see: ['SNDK', 'NUAI', 'ZQXA'] },
  { tab: 'Chart Patterns', url: '/chart-maps?tab=patterns', see: ['BKH', 'CRC', 'NOPAT'] },
  { tab: 'High Beta, Price', url: '/chart-maps?tab=high_beta&hb_view=price&sort=hb_swing', see: ['AAA', 'THIN', 'BBB'] },
  { tab: 'High Beta, Sales', url: '/chart-maps?tab=high_beta&hb_view=sales&sort=hb_swing', see: ['AAA', 'THIN', 'BBB'] },
];
