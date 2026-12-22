/* 📈 Golden Cross — the tab's URL tokens, its served shapes and the one
 * client-side partition (2026-12-20).
 *
 * Ajay 2026-12-20, verbatim: "Also can you give me a new page for Golden
 * cross. Where 50day MA crosses over 200 MA? … Even if the cross happened with
 * in a week show me that.." · "Show all, I pick" (the angle) · "May be worth
 * showing MAC D to be over the zero line? to find the right uptrends?"
 * Ajay 2026-12-21, verbatim: "In the golder cross just give am filter that says
 * reclaiming 200 MA" (spec gc_reclaim rev 2 §3.3).
 *
 * The server (backend/chart_maps/golden_cross_tab.py) finds the crosses, reads
 * the MACD and the angle, and serves EVERY word and every method number. This
 * file only:
 *   - parses / writes the three URL keys (`gc_macd`, `gc_reclaim`, `gc_angle`) — the filter
 *     state lives in the URL only, never in the browser (the 🎯 rule: a filter
 *     he cannot see the state of quietly eats a board tomorrow);
 *   - hides the drawn tiles he asked to hide, keeping the served order, and
 *     counts what it hid and what it could not read.
 *
 * The MACD token is SYMMETRIC (`on` / `off`): whichever state equals the
 * default writes nothing, the other writes its own word — so the default is ONE
 * constant here (`GC_MACD_DEFAULT_ON`, == backend `MACD_DEFAULT_ON`) and a flip
 * is one edit per side, never a reworded URL. The reclaim box reuses the same
 * token engine with its own default (`GC_RECLAIM_DEFAULT_ON`, == backend
 * `RECLAIM_DEFAULT_ON`, OFF): absent = off, `on` = ticked.
 *
 * The reclaim filter reads ONLY the served `reclaim200` (true / false / null);
 * the rule and its sessions live on the server. `prior_sessions` is never read.
 *
 * `sma200_dir` is NOT a filter input (a "200-day rising" control is his call).
 * Nothing here alerts, sizes or enters.
 */

export const GC_TAB = 'golden_cross';
export const GC_MACD_PARAM = 'gc_macd';
export const GC_MACD_ON = 'on';
export const GC_MACD_OFF = 'off';
/** == backend `golden_cross_tab.MACD_DEFAULT_ON` (contract). ON: his uptrend test ("In an uptrend" + MACD over zero). */
export const GC_MACD_DEFAULT_ON = true;
export const GC_RECLAIM_PARAM = 'gc_reclaim';
/** == backend `golden_cross_tab.RECLAIM_DEFAULT_ON` (contract). OFF: Ajay 2026-12-21 "just give am filter that says reclaiming 200 MA". */
export const GC_RECLAIM_DEFAULT_ON = false;
export const GC_ANGLE_PARAM = 'gc_angle';
/** The slider's range — atan's range; pinned equal to the served `min_deg` / `max_deg`. */
export const GC_ANGLE_MIN = 0;
export const GC_ANGLE_MAX = 90;

export type GcMacdState = 'above' | 'not_above' | 'unknown';
export type GcSma200Dir = 'rising' | 'falling' | 'flat' | 'unknown';

export type CmGoldenCrossRead = {
  cross_date?: string | null;
  sessions_ago?: number | null;
  asof?: string | null;
  below_sessions?: number | null;
  below_capped?: boolean | null;
  sma50?: number | null;
  sma200?: number | null;
  gap_pct?: number | null;
  ext50_pct?: number | null;
  ext200_pct?: number | null;
  close_above_sma50?: boolean | null;
  slope50_pct?: number | null;
  angle_deg?: number | null;
  slope200_pct?: number | null;
  angle200_deg?: number | null;
  sma200_dir?: GcSma200Dir | string | null;
  macd?: {
    line?: number | null;
    signal?: number | null;
    hist?: number | null;
    state?: GcMacdState | string | null;
  } | null;
  n_bars?: number | null;
  reclaim200?: boolean | null;
};

export type CmGoldenCrossBoard = {
  state?: string;
  header?: string;
  info?: string[];
  counts?: Record<string, number>;
  macd?: {
    label?: string;
    default_on?: boolean;
    hidden_text?: string;
    unknown_text?: string;
    fast?: number;
    slow?: number;
    signal?: number;
  };
  reclaim?: {
    label?: string;
    default_on?: boolean;
    prior_sessions?: number;
    hidden_text?: string;
    unknown_text?: string;
  };
  angle?: {
    label?: string;
    min_deg?: number;
    max_deg?: number;
    default_deg?: number;
    hidden_fmt?: string;
    unknown_text?: string;
    all_text?: string;
  };
  hidden_fmt?: string;
  show_all_text?: string;
  as_of?: string;
  built_at?: string;
};

/** `'on'` → true · `'off'` → false · anything else (absent, `'ON'`, `'1'`, `''`) → `def`. */
export function parseGcMacd(raw: string | null | undefined, def: boolean = GC_MACD_DEFAULT_ON): boolean {
  if (raw === GC_MACD_ON) return true;
  if (raw === GC_MACD_OFF) return false;
  return def;
}

/** The URL value for a MACD state: null (delete the key) when it equals `def`. */
export function gcMacdParam(on: boolean, def: boolean = GC_MACD_DEFAULT_ON): string | null {
  if (on === def) return null;
  return on ? GC_MACD_ON : GC_MACD_OFF;
}

/** `'on'` → true · anything else (absent, `'off'`, `'ON'`, `'1'`, `''`) → false. The MACD token engine with this filter's default. */
export function parseGcReclaim(raw: string | null | undefined): boolean {
  return parseGcMacd(raw, GC_RECLAIM_DEFAULT_ON);
}

/** `'on'` when ticked; null (delete the key) when off. */
export function gcReclaimParam(on: boolean): string | null {
  return gcMacdParam(on, GC_RECLAIM_DEFAULT_ON);
}

/** Whole degrees, clamped to the slider's range; junk → `GC_ANGLE_MIN`. */
export function parseGcAngle(raw: string | null | undefined): number {
  if (typeof raw !== 'string' || raw.trim() === '') return GC_ANGLE_MIN;
  const n = Number(raw);
  if (!Number.isFinite(n)) return GC_ANGLE_MIN;
  return Math.min(GC_ANGLE_MAX, Math.max(GC_ANGLE_MIN, Math.floor(n)));
}

/** The URL value for a minimum angle: null (delete the key) at or under the minimum. */
export function gcAngleParam(n: number): string | null {
  if (typeof n !== 'number' || !Number.isFinite(n)) return null;
  const v = Math.min(GC_ANGLE_MAX, Math.floor(n));
  if (v <= GC_ANGLE_MIN) return null;
  return String(v);
}

export type GcPartition<T> = {
  rows: T[];
  total: number;
  hidden: number;
  hiddenMacd: number;
  hiddenReclaim: number;
  hiddenAngle: number;
  macdUnknown: number;
  reclaimUnknown: number;
  angleUnknown: number;
  noRead: number;
};

const isObj = (v: unknown): v is Record<string, unknown> =>
  !!v && typeof v === 'object' && !Array.isArray(v);

/**
 * Hide the drawn tiles he asked to hide. Stable: the served order is kept,
 * never re-sorted. Rules (golden_cross spec §3.4 + gc_reclaim spec §3.3):
 *  1. no read / not an object → shown, `noRead`;
 *  2. a MACD state that is neither `above` nor `not_above` → never hidden by
 *     the MACD filter; counted in `macdUnknown` only when the row is SHOWN
 *     (a hidden unknown row is counted once, under the filter that hid it);
 *  3. `macdOnly` and `not_above` → hidden, `hiddenMacd` (checked FIRST: a row
 *     failing several filters counts once, under the first in the order
 *     MACD → reclaim → angle);
 *  4. `reclaimOnly` and `reclaim200 === false` (strictly) → hidden,
 *     `hiddenReclaim`; null / absent / any other value is never hidden by it
 *     and counts in `reclaimUnknown` when the row is SHOWN (filter on or off);
 *  5. `minAngle > 0`: finite angle under it → hidden, `hiddenAngle`; no finite
 *     angle → shown, `angleUnknown`;
 *  6. `hidden === hiddenMacd + hiddenReclaim + hiddenAngle`,
 *     `rows.length + hidden === total`; filters combine with AND;
 *  7. every filter off → `rows` IS `tiles` (same array).
 * `sma200_dir` and the served `prior_sessions` are never read.
 */
export function partitionGoldenCross<T>(
  tiles: readonly T[],
  read: (t: T) => CmGoldenCrossRead | null | undefined,
  opts: { macdOnly: boolean; minAngle: number; reclaimOnly?: boolean },
): GcPartition<T> {
  const macdOnly = opts.macdOnly === true;
  const reclaimOn = opts.reclaimOnly === true;
  const minAngle = typeof opts.minAngle === 'number' && Number.isFinite(opts.minAngle) ? opts.minAngle : 0;
  const angleOn = minAngle > 0;
  const filtering = macdOnly || reclaimOn || angleOn;

  const rows: T[] = [];
  let hiddenMacd = 0;
  let hiddenReclaim = 0;
  let hiddenAngle = 0;
  let macdUnknown = 0;
  let reclaimUnknown = 0;
  let angleUnknown = 0;
  let noRead = 0;

  for (const t of tiles) {
    const r: unknown = read(t);
    if (!isObj(r)) {
      noRead += 1;
      rows.push(t);
      continue;
    }
    const macd = isObj(r.macd) ? r.macd : null;
    const state = macd ? macd.state : undefined;
    const known = state === 'above' || state === 'not_above';
    if (macdOnly && state === 'not_above') {
      hiddenMacd += 1;
      continue;
    }
    const reclaim = r.reclaim200;
    if (reclaimOn && reclaim === false) {
      hiddenReclaim += 1;
      continue;
    }
    if (angleOn) {
      const a = r.angle_deg;
      if (typeof a === 'number' && Number.isFinite(a)) {
        if (a < minAngle) {
          hiddenAngle += 1;
          continue;
        }
      } else {
        angleUnknown += 1;
      }
    }
    if (!known) macdUnknown += 1;
    if (reclaim !== true && reclaim !== false) reclaimUnknown += 1;
    rows.push(t);
  }

  return {
    rows: filtering ? rows : (tiles as T[]),
    total: tiles.length,
    hidden: hiddenMacd + hiddenReclaim + hiddenAngle,
    hiddenMacd,
    hiddenReclaim,
    hiddenAngle,
    macdUnknown,
    reclaimUnknown,
    angleUnknown,
    noRead,
  };
}

/** Fill `{key}` placeholders in a SERVED template. Unknown keys are left as written. */
export function fillGc(fmt: string, vals: Record<string, string | number>): string {
  let out = fmt;
  for (const [k, v] of Object.entries(vals)) out = out.split(`{${k}}`).join(String(v));
  return out;
}
