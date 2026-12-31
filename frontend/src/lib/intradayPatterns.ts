/* intradayPatterns — the pure half of Screeners → Day Trading → Intraday Patterns (2026-12-31).
 *
 * Ajay 2026-12-31 (relayed): "redesign ... to match the Gajjala Watch list visually and functionally." The scan is market
 * wide and carries no Gajjala eligibility; this file only shapes what the stored scan served. Nothing here fetches, alerts,
 * gates, sorts or trades. A missing number is null and prints as a dash, never as 0.
 * docs/patterns/intraday_patterns_watch_look_2026_12_31.md */
import type { CmCurve, CmLine, CmTile } from './chartMaps';
import { etStampOfUtc } from './dailyRange';
import type { GgwFrame, GgwRow } from './gajjalaWatch';
import { GGW_DENSE_DEFAULT, parseGgwDense, type GgwDense } from './ggwFrames';
import { fmtAge } from './overnightSession';
import type { ServedVolAvg } from './volumePane';

export const IP_SETUPS = [
  ['horizontal_fade', 'Horizontal Fade'],
  ['intraday_vcp', 'Intraday VCP'],
  ['reversal_squeeze', 'Reversal Squeeze'],
] as const;
export type IpSetup = typeof IP_SETUPS[number][0];

export type IpCriterion = { key: string; label: string; ok: boolean | null; value?: string | null; need?: string | null };
export type IpRow = {
  symbol: string; setup?: string; status: string; frame: string; bar_as_of: string | null;
  trigger: number | null; stop: number | null; risk_pct: number | null; price: number | null; volume: number | null;
  cycles: number | null; entry_bar_t?: string | null; reason?: string | null; coverage?: string | null;
  criteria: IpCriterion[];
};
export type IpResult = {
  run_id?: string; status: string; as_of?: string | null; session?: string | null;
  total?: number | null; done?: number | null; coverage?: Record<string, number> | null; counts?: Record<string, number> | null;
  matched: number; results: IpRow[]; error?: string | null;
};
export type IpChart = Pick<CmTile, 'bars'> & { curves?: CmCurve[]; vol_avg?: ServedVolAvg | null };
export type IpCharts = Record<string, IpChart | undefined>;

/** The three stored frames, shortest first. */
export const IP_TFS = ['1m', '5m', '15m'] as const;
/** DISPLAY ONLY, HIS CALL: a card's closed bar older than this many minutes wears the "stale" chip. It hides, sorts and
 *  gates nothing. No existing constant covers a stored closed bar (see the doc). */
export const IP_STALE_MIN = 20;

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/* ── words and numbers ─────────────────────────────────────────────────── */

export const IP_DASH = '—';
export const ipPx = (v: unknown): string => {
  const n = num(v);
  return n == null ? IP_DASH : '$' + n.toLocaleString('en-US', { maximumFractionDigits: 4 });
};
export const ipInt = (v: unknown): string => {
  const n = num(v);
  return n == null ? IP_DASH : n.toLocaleString('en-US', { maximumFractionDigits: 0 });
};
/** 7,654,321 → "7.7M". */
export const ipShort = (v: unknown): string => {
  const n = num(v);
  return n == null ? IP_DASH : n.toLocaleString('en-US', { notation: 'compact', maximumFractionDigits: 1 });
};
export const ipPct = (v: unknown): string => { const n = num(v); return n == null ? IP_DASH : `${n.toFixed(2)}%`; };
export const ipRatio = (v: unknown): string => { const n = num(v); return n == null ? IP_DASH : `${n.toFixed(1)}×`; };

/* ── the setup state ───────────────────────────────────────────────────── */

export type IpTone = 'go' | 'wait' | 'stop' | 'unknown';
export function ipTone(status: unknown): IpTone {
  if (status === 'breakout' || status === 'ready') return 'go';
  if (status === 'forming' || status === 'partial') return 'wait';
  if (status === 'stopped') return 'stop';
  return 'unknown';
}

/* ── the run ───────────────────────────────────────────────────────────── */

const SERVED_STATES = ['not_run', 'running', 'complete', 'partial', 'interrupted', 'failed'] as const;
const FINISHED: ReadonlyArray<string> = ['complete', 'partial', 'interrupted', 'failed'];
export type IpRunState = 'loading' | 'unavailable' | typeof SERVED_STATES[number];

/** `state` of the page and whether a FINISHED run matched nothing on the picked tab. A failed request and a status this
 *  page does not know are both "unavailable": neither may read as an empty market. */
export function ipRunState(result: IpResult | null, error?: string | null): { state: IpRunState; zeroHits: boolean } {
  if (error) return { state: 'unavailable', zeroHits: false };
  if (!result) return { state: 'loading', zeroHits: false };
  const state = SERVED_STATES.find((s) => s === result.status);
  if (!state) return { state: 'unavailable', zeroHits: false };
  return { state, zeroHits: FINISHED.includes(state) && result.matched === 0 };
}

export type IpCoverage = {
  attempted: number | null; total: number | null; pct: number | null;
  read: number | null; noBars: number | null; noPrior: number | null; failed: number | null;
};
/** The server counts a kind only once it has seen one, so a kind missing from a served block is a real 0; a missing block
 *  is unknown. */
export function ipCoverage(result: IpResult | null): IpCoverage {
  const attempted = num(result?.done);
  const total = num(result?.total);
  const c = result?.coverage && typeof result.coverage === 'object' ? result.coverage : null;
  const of = (k: string): number | null => (!c ? null : c[k] === undefined ? 0 : num(c[k]));
  const a = of('no_bars');
  const b = of('no_closed_bars');
  return {
    attempted, total,
    pct: attempted != null && total != null && total > 0 ? Math.min(100, Math.max(0, (attempted / total) * 100)) : null,
    read: of('read'), noBars: a == null || b == null ? null : a + b, noPrior: of('no_prior'), failed: of('failed'),
  };
}

/* ── freshness ─────────────────────────────────────────────────────────── */

const STAMP_RE = /^(\d{4}-\d{2}-\d{2}) (([01]\d|2[0-3]):[0-5]\d)$/;
/** 'YYYY-MM-DD HH:MM' on the New York clock → epoch ms; null on junk and on an hour the clocks skipped. */
export function ipEtMs(stamp: unknown): number | null {
  const m = typeof stamp === 'string' ? STAMP_RE.exec(stamp) : null;
  if (!m) return null;
  for (const behind of [4, 5]) {
    const ms = Date.parse(`${m[1]}T${m[2]}:00Z`) + behind * 3_600_000;
    if (Number.isFinite(ms) && etStampOfUtc(new Date(ms).toISOString()) === stamp) return ms;
  }
  return null;
}

export type IpFreshness = { barText: string; ageMin: number | null; stale: boolean | null };
/** The closed bar's own stamp (bars are stamped by their END) and its age now. A bar stamped after the scan's cut-off or
 *  after now cannot be judged: age and stale are null, not "fresh". */
export function ipFreshness(barAsOf: unknown, asOf: unknown, nowMs: number): IpFreshness {
  const at = ipEtMs(barAsOf);
  const barText = typeof barAsOf === 'string' && barAsOf ? `${barAsOf} ET` : IP_DASH;
  const cut = typeof asOf === 'string' ? Date.parse(asOf) : NaN;
  if (at == null || !Number.isFinite(nowMs) || at > nowMs || (Number.isFinite(cut) && at > cut)) {
    return { barText, ageMin: null, stale: null };
  }
  const ageMin = Math.floor((nowMs - at) / 60_000);
  return { barText, ageMin, stale: ageMin > IP_STALE_MIN };
}

/** Whole minutes → "4 min", "23 h", "3 d", each rounded down. */
export const ipAge = (min: number): string =>
  min < 60 ? fmtAge(min * 60) : min < 24 * 60 ? `${Math.floor(min / 60)} h` : `${Math.floor(min / (24 * 60))} d`;

/* ── the chart ─────────────────────────────────────────────────────────── */

/** The last closed bar's volume ÷ the served average at that bar. NOT relative volume. */
export function ipBarVolRatio(chart: IpChart | null | undefined): number | null {
  const bars = chart?.bars;
  const avg = chart?.vol_avg?.values;
  if (!Array.isArray(bars) || !bars.length || !Array.isArray(avg) || avg.length !== bars.length) return null;
  const v = num(bars[bars.length - 1].v);
  const a = num(avg[avg.length - 1]);
  return v == null || a == null || !(a > 0) ? null : v / a;
}

export function ipHasBars(charts: IpCharts | null | undefined, tf: string): boolean {
  const b = charts?.[tf]?.bars;
  return Array.isArray(b) && b.length > 0;
}

/** Trigger and invalidation, only the ones the scan stored. */
export function ipLines(row: IpRow): CmLine[] {
  const out: CmLine[] = [];
  if (num(row.trigger) != null) out.push({ price: row.trigger!, label: `TRIGGER ${ipPx(row.trigger)}`, tone: 'buy' });
  if (num(row.stop) != null) out.push({ price: row.stop!, label: `INVALIDATION ${ipPx(row.stop)}`, tone: 'stop' });
  return out;
}

export const IP_CHART_WORDS = {
  loading: 'Loading chart…', failed: 'Chart unavailable', none: 'No stored bars for this timeframe.',
} as const;
export type IpChartState = 'idle' | 'loading' | 'ready' | 'error';

/** One scan row on one frame → the row the shared Watch tile draws. It sets no served Gajjala key (no A+, tags, float,
 *  zones), so the tile prints none. */
export function ipRow(row: IpRow, charts: IpCharts | null, tf: string, state: IpChartState = 'ready'): GgwRow {
  const chart = ipHasBars(charts, tf) ? charts![tf]! : null;
  /* the shared bold chart names the last close "now"; these are stored closed bars, so it says so */
  const close = num(chart?.bars[chart.bars.length - 1].c);
  const last: CmLine[] = close == null ? [] : [{ price: close, label: 'last bar', tone: 'now' }];
  const tile: CmTile & { vol_avg?: ServedVolAvg | null } = {
    symbol: row.symbol, href: `/sepa/${encodeURIComponent(row.symbol)}`,
    bars: chart?.bars ?? [], curves: chart?.curves ?? [], vol_avg: chart?.vol_avg ?? null,
    bands: [], lines: [...ipLines(row), ...last], markers: [], stats: [], why: row.reason || '',
  };
  const frame: GgwFrame = {
    tf, label: `${tf.replace(/m$/, '')}-min`, tile, axis: null, ema_tail: null, ema_cross: null, uptrend: null, held: null,
    run_bases: null, ema_blink: null,
    empty_text: chart ? null : state === 'error' ? IP_CHART_WORDS.failed : state === 'ready' ? IP_CHART_WORDS.none : IP_CHART_WORDS.loading,
  };
  return { symbol: row.symbol, state: 'ok', text: null, from_session: null, as_of_et: null, stale: false, frames: [frame], rang: [] };
}

/* ── the per-screen pick (its own key, never a `ggw.*` one) ─────────────── */

export const IP_LAYOUT_KEY = 'ip.layout';
export function readIpLayout(): GgwDense {
  try { return parseGgwDense(window.localStorage.getItem(IP_LAYOUT_KEY)) ?? GGW_DENSE_DEFAULT; } catch { return GGW_DENSE_DEFAULT; }
}
export function saveIpLayout(d: GgwDense): void {
  try { window.localStorage.setItem(IP_LAYOUT_KEY, String(d)); } catch { /* private window: the pick lasts this visit */ }
}
export function ipPages(matched: unknown, per: number): number {
  const n = num(matched);
  return n == null || n <= 0 ? 1 : Math.ceil(n / per);
}
