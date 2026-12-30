/* 🔔 alertChart — which chart an alert opens (2026-12-30, spec alert_links §3.1, package A).
 *
 * Ajay 2026-12-30 (relayed): "wants all alerts clickable directly to exact ticker/chart and appropriate timeframe".
 *
 * The ONE place that turns an alert's kind and its own page into a chart frame. The service worker only builds the link
 * (public/sw.js tapUrl); it knows no frame, so a change here never needs a worker update. Pure: no storage, no fetch.
 * Navigation only, UNMEASURED: a frame here says where the alert was read, never that it works. */
import { expandSymbol, expandTfOf } from './expandView';

/** HIS CALL 1. 'page' = a tap goes to the alert's own page, as before 2026-12-30. */
export const ALERT_TAP_OPENS: 'chart' | 'page' = 'chart';
export const ALERT_CHART_PATH = '/chart';
/** none = the alert has no bar frame of its own; page = the tap keeps its own page. */
export type AlertFrame = '1m' | '5m' | '15m' | 'daily' | 'none' | 'page';

export const ALERT_FRAME: Readonly<Record<string, AlertFrame>> = {
  // read on 5-minute bars (backend gajjala/variant.py GG5.primary, luk/variant.py LUK primary, the scalp-tape cron)
  gajjala_setup: '5m', gajjala_potential: '5m', gajjala_vol_dried: '5m', gajjala_si_cross: '5m', luk_setup: '5m', scalp_tape: '5m',
  gajjala_audited_setup: '5m',      // GGA.primary; recorded in shadow, never sent, but a row can carry it
  // read on 1-minute bars (gajjala/variant.py GG1.primary, setups/orb.py)
  gajjala_1m_setup: '1m', gajjala_1m_potential: '1m', setup_orb_capture: '1m', setup_orb_triggered: '1m',
  // read on daily bars or daily zones
  long_term: 'daily', position_alert: 'daily',
  demand_alert: 'daily', zone_bounce_alert: 'daily', supply_break_alert: 'daily', key_level_alert: 'daily',
  pivot_alert: 'daily', stage_out_alert: 'daily', stage_breakdown: 'daily', watchlist_stage_breakdown: 'daily',
  stage_breakdown_2_3: 'daily', stage_breakdown_2_4: 'daily', stage_breakdown_3_4: 'daily',
  sepa_new_candidate: 'daily', volume_breakout: 'daily', rising_momentum: 'daily', watchlist_breakout: 'daily',
  leaderboard_breakout: 'daily', juggernaut_watchlist: 'daily', pattern_alert: 'daily', hot_pullback_alert: 'daily',
  board_arrival: 'daily', growth_demand_alert: 'daily', earnings_reaction: 'daily', accumulation_change: 'daily',
  capital_quality_upgrade: 'daily',
  setup_inside_day: 'daily', setup_peg: 'daily', setup_base_n_break: 'daily', setup_bull_flag: 'daily', setup_cheat: 'daily',
  setup_ema_crossback: 'daily', setup_episodic_pivot: 'daily', setup_exhaustion_extension: 'daily', setup_high_tight_flag: 'daily',
  setup_post_earnings_drift: 'daily', setup_reversal_extension: 'daily', setup_wedge_drop: 'daily', setup_wedge_pop: 'daily',
  // HIS CALL 2: prints, news, his own number, or a list with no ticker
  price_alert: 'none', promo_alert: 'none', trade_flash: 'none', tape_burst_highbeta: 'none', tape_burst_chartmaps: 'none',
  tape_control: 'none', med_catalyst: 'none', potus_investment: 'none', overnight_movers: 'none', product_launch: 'none',
  morning_brief: 'none', market_hours_reminder: 'none',
  // HIS CALL 3: a trade event, not a setup
  autopilot: 'page',
};
export const ALERT_NO_FRAME_NOTE = 'Opened on Daily: this alert is not read off one chart frame.';

/** ➖ Horizontal Fade is the one Gajjala setup read on 15-minute bars (gajjala/variant.py GG5.slow). */
const FADE_SUB = 'horizontal_fade';
/** ⏹ The retired 1-minute page read its Fade on 5-minute bars (GG1.slow); its old rows still name that tab. */
const TAB_1M = 'gajjala_1m';
/** expandTfOf answers Daily for an unknown key too, so its own daily keys are named here (test-pinned). */
const DAILY_KEYS: ReadonlyArray<string> = ['daily', '1D', 'D'];

const frameOfKind = (kind: string | null | undefined): AlertFrame | null =>
  (typeof kind === 'string' && Object.prototype.hasOwnProperty.call(ALERT_FRAME, kind) ? ALERT_FRAME[kind] : null);

/** The url's own query, whatever stands before the "?". */
function queryOf(url: unknown): URLSearchParams {
  const s = typeof url === 'string' ? url.split('#')[0] : '';
  const at = s.indexOf('?');
  return new URLSearchParams(at < 0 ? '' : s.slice(at + 1));
}

function knownTf(tf: string | null | undefined): tf is string {
  if (typeof tf !== 'string' || !tf) return false;
  if (DAILY_KEYS.includes(tf)) return true;
  const read = expandTfOf(tf);
  return read.tf !== '1D' || read.note !== null;
}

/** One "/" and not a second one: "//host" and "/\host" leave the app, and a browser drops tabs and newlines from an
 *  address, so "/<tab>/host" would too. */
// eslint-disable-next-line no-control-regex
const inApp = (url: unknown): url is string => typeof url === 'string' && /^\/(?![/\\])/.test(url) && !/[\u0000-\u001f]/.test(url);

/** The frame an alert's chart opens on. First match: the asked `tf`, the url's own `tf=`, the Fade sub, the kind's row.
 *  Anything else (an unknown kind, a kind with no frame) → Daily, and the sentence that says so. */
export function alertFrameOf(kind?: string | null, url?: string | null, tf?: string | null): { tf: string; note: string | null } {
  if (knownTf(tf)) return { tf, note: null };
  const q = queryOf(url);
  const own = q.get('tf');
  if (knownTf(own)) return { tf: own, note: null };
  if (q.get('sub') === FADE_SUB && q.get('tab') === TAB_1M) return { tf: '5m', note: null };
  if (q.get('sub') === FADE_SUB) return { tf: '15m', note: null };
  const frame = frameOfKind(kind);
  if (frame === null || frame === 'none' || frame === 'page') return { tf: 'daily', note: ALERT_NO_FRAME_NOTE };
  return { tf: frame, note: null };
}

/** The alert's own page when it is a safe path inside the app, else the stock's detail page, else /alerts. Never another
 *  alert chart: closing one must not open the next. */
export function alertPage(url: unknown, symbol: string | null): string {
  if (inApp(url) && url !== '/' && !/^\/chart\//i.test(url)) return url;
  return symbol ? `/sepa/${encodeURIComponent(symbol)}` : '/alerts';
}

/** True when a tap keeps the alert's own page: his switch, a trade event, or a link whose opening IS the
 *  acknowledgement (`?ack=`, backend portfolio/alerts.py). */
export function alertStays(kind: string | null | undefined, url: unknown): boolean {
  return ALERT_TAP_OPENS === 'page' || frameOfKind(kind) === 'page' || queryOf(url).has('ack');
}

/** /chart/SYM?k=KIND&to=URL. `k` stays FIRST: a login redirect can cut the address at its first "&" (spec §6 trap 4). */
export function alertChartHref(symbol: string, kind?: string | null, url?: string | null): string {
  const q: string[] = [];
  if (kind) q.push(`k=${encodeURIComponent(kind)}`);
  if (url) q.push(`to=${encodeURIComponent(url)}`);
  return `${ALERT_CHART_PATH}/${encodeURIComponent(expandSymbol(symbol) ?? symbol)}${q.length ? `?${q.join('&')}` : ''}`;
}

/** Where a tap on an alert row goes: its chart, or the row's own url exactly as it is today. */
export function alertTapHref(row: { kind?: string | null; ticker?: string | null; url?: string | null }, allowed: boolean): string | null {
  const own = row.url ?? null;
  const symbol = expandSymbol(row.ticker);
  if (!allowed || !symbol || alertStays(row.kind, own) || (own && !inApp(own))) return own;
  return alertChartHref(symbol, row.kind, own);
}

/** The /chart/:symbol address, read back. Only the cleaned `to` is used, for the way out and for the frame. */
export function parseAlertChart(symbol: string | undefined, q: URLSearchParams):
  { symbol: string | null; kind: string | null; tf: string; note: string | null; to: string; stays: boolean } {
  const sym = expandSymbol(symbol);
  const kind = q.get('k') || null;
  const to = alertPage(q.get('to'), sym);
  return { symbol: sym, kind, ...alertFrameOf(kind, to, q.get('tf')), to, stays: alertStays(kind, to) };
}
