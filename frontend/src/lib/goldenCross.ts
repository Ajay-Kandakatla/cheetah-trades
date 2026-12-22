/* 📈 Golden Cross — the tab's URL tokens, its served shapes and the one
 * client-side partition (2026-12-20).
 *
 * Ajay 2026-12-20, verbatim: "Also can you give me a new page for Golden
 * cross. Where 50day MA crosses over 200 MA? … Even if the cross happened with
 * in a week show me that.." · "Show all, I pick" (the angle) · "May be worth
 * showing MAC D to be over the zero line? to find the right uptrends?"
 *
 * The server (backend/chart_maps/golden_cross_tab.py) finds the crosses, reads
 * the MACD and the angle, and serves EVERY word and every method number. This
 * file only:
 *   - parses / writes the two URL keys (`gc_macd`, `gc_angle`) — the filter
 *     state lives in the URL only, never in the browser (the 🎯 rule: a filter
 *     he cannot see the state of quietly eats a board tomorrow);
 *   - hides the drawn tiles he asked to hide, keeping the served order, and
 *     counts what it hid and what it could not read.
 *
 * The MACD token is SYMMETRIC (`on` / `off`): whichever state equals the
 * default writes nothing, the other writes its own word — so the default is ONE
 * constant here (`GC_MACD_DEFAULT_ON`, == backend `MACD_DEFAULT_ON`) and a flip
 * is one edit per side, never a reworded URL.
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
  hiddenAngle: number;
  macdUnknown: number;
  angleUnknown: number;
  noRead: number;
};

const isObj = (v: unknown): v is Record<string, unknown> =>
  !!v && typeof v === 'object' && !Array.isArray(v);

/**
 * Hide the drawn tiles he asked to hide. Stable: the served order is kept,
 * never re-sorted. Rules (spec §3.4):
 *  1. no read / not an object → shown, `noRead`;
 *  2. a MACD state that is neither `above` nor `not_above` → never hidden by
 *     the MACD filter; counted in `macdUnknown` only when the row is SHOWN
 *     (an angle-hidden unknown row is counted once, under `hiddenAngle`);
 *  3. `macdOnly` and `not_above` → hidden, `hiddenMacd` (checked FIRST: a row
 *     failing both counts once, here);
 *  4. `minAngle > 0`: finite angle under it → hidden, `hiddenAngle`; no finite
 *     angle → shown, `angleUnknown`;
 *  5. `hidden === hiddenMacd + hiddenAngle`, `rows.length + hidden === total`;
 *  6. both filters off → `rows` IS `tiles` (same array).
 * `sma200_dir` is never read.
 */
export function partitionGoldenCross<T>(
  tiles: readonly T[],
  read: (t: T) => CmGoldenCrossRead | null | undefined,
  opts: { macdOnly: boolean; minAngle: number },
): GcPartition<T> {
  const macdOnly = opts.macdOnly === true;
  const minAngle = typeof opts.minAngle === 'number' && Number.isFinite(opts.minAngle) ? opts.minAngle : 0;
  const angleOn = minAngle > 0;
  const filtering = macdOnly || angleOn;

  const rows: T[] = [];
  let hiddenMacd = 0;
  let hiddenAngle = 0;
  let macdUnknown = 0;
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
    rows.push(t);
  }

  return {
    rows: filtering ? rows : (tiles as T[]),
    total: tiles.length,
    hidden: hiddenMacd + hiddenAngle,
    hiddenMacd,
    hiddenAngle,
    macdUnknown,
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
