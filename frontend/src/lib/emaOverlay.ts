/* EMA 9 / 21 / 50 on a chart — the math from bars, the one merge, the legend's states and the remembered choice
 * (2026-12-28, spec ema-overlay rev 2 §3.3).
 *
 * The backend serves the lines a chart lacks under `tile.ema_overlay`, never inside `curves`. PatternChart ignores that
 * key, so a chart draws them only where its surface calls `withEmaOverlay`. Display only: nothing here ranks, gates or
 * alerts, and nothing here says what a line means. */
import { emaLastNumber, emaSeries } from './ema';
import { EMA_TRIO, isEmaTone, type EmaPeriod, type EmaTone } from './emaTrio';
import { barDomain, pxText, type CmCurve, type CmTile } from './chartMaps';

export type EmaScope = 'index' | 'luk' | 'cw' | 'cw_daily' | 'sepa' | 'zone';

const ALL: ReadonlyArray<EmaPeriod> = EMA_TRIO.map((s) => s.period);
const NONE: ReadonlyArray<EmaPeriod> = [];
export const EMA_SCOPE_DEFAULT: Record<EmaScope, ReadonlyArray<EmaPeriod>> = {
  index: ALL, luk: ALL, cw: ALL, cw_daily: NONE, sepa: ALL, zone: NONE,
};
/** {"luk":[9,21]} — only the scopes he touched are written. */
export const EMA_OVERLAY_KEY = 'cm.emaOverlay.v1';

const PERIOD_OF = Object.fromEntries(EMA_TRIO.map((s) => [s.tone, s.period])) as Record<EmaTone, EmaPeriod>;
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** The browser-side math, one place: lib/ema.emaSeries over the closes given, in bar order. A period with no more bars
 *  than its seed has no line to draw (a line needs two points), so it has no curve. Any non-finite close → no curve at
 *  all. Never throws. */
export function emaCurvesFromBars(bars: ReadonlyArray<{ c: number }>): CmCurve[] {
  const closes = (bars || []).map((b) => b?.c);
  if (!closes.every(fin)) return [];
  return EMA_TRIO.filter((s) => closes.length > s.period)
    .map((s) => ({ tone: s.tone, label: s.curveLabel, values: emaSeries(closes, s.period) }));
}

/** The ONLY merge. (1) drops the trio tones not in `on` from `tile.curves`; (2) adds the tones in `on` that `curves` lack
 *  from `tile.ema_overlay`, each marked `fit: 'last'`; (3) the result has no `ema_overlay` key. Every other curve and key
 *  keeps its reference, the input is never mutated, and a tile with nothing to change comes back as the same object. */
export function withEmaOverlay<T extends CmTile>(tile: T, on: ReadonlySet<EmaPeriod>): T {
  if (!tile) return tile;
  const curves = Array.isArray(tile.curves) ? tile.curves : [];
  const kept = curves.filter((c) => !isEmaTone(c?.tone) || on.has(PERIOD_OF[c.tone]));
  const have = new Set<string>(kept.map((c) => c?.tone));
  const added: CmCurve[] = [];
  for (const c of Array.isArray(tile.ema_overlay) ? tile.ema_overlay : []) {
    if (!c || !isEmaTone(c.tone) || !Array.isArray(c.values) || !on.has(PERIOD_OF[c.tone]) || have.has(c.tone)) continue;
    have.add(c.tone);
    added.push({ ...c, fit: 'last' });
  }
  const moved = kept.length !== curves.length || added.length > 0;
  if (!moved && !('ema_overlay' in tile)) return tile;
  const out = { ...tile };
  delete out.ema_overlay;
  if (moved) out.curves = [...kept, ...added];
  return out;
}

/** What one line is doing on this chart:
 *  - `drawn`: two neighbouring values inside the drawn price range (what a line segment needs);
 *  - `off`: his choice; - `short`: no two neighbouring values (too few bars, or nothing served);
 *  - `scale`: the values are there, outside the drawn price range.
 *  `have` = the bars on the chart; `last` = the line's number to print (lib/ema.emaLastNumber), null for `off` and `short`. */
export type EmaState = { period: EmaPeriod; state: 'drawn' | 'off' | 'short' | 'scale'; have: number; last: number | null };

/** Takes the tile BEFORE the merge. */
export function emaStates(tile: CmTile, on: ReadonlySet<EmaPeriod>): EmaState[] {
  const merged = withEmaOverlay(tile, on);
  const bars = merged.bars || [];
  const d = barDomain(bars, merged.bands || [], merged.lines || [], undefined, merged.curves || []);
  return EMA_TRIO.map(({ period, tone }) => {
    const base = { period, have: bars.length };
    if (!on.has(period)) return { ...base, state: 'off', last: null };
    const line = (merged.curves || []).find((c) => c.tone === tone);
    const v = line?.values || [];
    const pair = (ok: (x: unknown) => boolean) => v.some((x, i) => i > 0 && ok(x) && ok(v[i - 1]));
    if (!pair(fin)) return { ...base, state: 'short', last: null };
    const last = emaLastNumber(line);
    return { ...base, state: pair((x) => fin(x) && x >= d.lo && x <= d.hi) ? 'drawn' : 'scale', last };
  });
}

/** The one plain sentence under the legend, or null when there is nothing to say. `served` = the line comes from the
 *  backend: a short frame, a missing past session and a failed self-check all read the same there. Bars enough and still
 *  no line (a non-finite close) says that same sentence: "needs 50 bars, this chart has 120" would be false. */
export function emaNote(s: EmaState, frame: string, served: boolean): string | null {
  const name = `${frame} EMA ${s.period}`;
  if (s.state === 'scale') return `${name} (${pxText(s.last)}) is outside this chart's price range`;
  if (s.state !== 'short') return null;
  if (served || s.have > s.period) return `${name}: not enough history stored for this chart`;
  if (s.have === s.period) return `${name}: starts on the next bar`;
  return `${name}: needs ${s.period} bars, this chart has ${s.have}`;
}

/* ── the remembered choice, per scope ────────────────────────────────────────────────────────────────────────────── */

let memRaw: string | null = null;   // set only when the browser store refused a write (private window: this visit only)
let snaps: Partial<Record<EmaScope, { raw: string | null; on: ReadonlySet<EmaPeriod> }>> = {};
const listeners = new Set<() => void>();

function readRaw(): string | null {
  if (memRaw !== null) return memRaw;
  try { return window.localStorage.getItem(EMA_OVERLAY_KEY); } catch { return null; }
}

function parse(raw: string | null): Record<string, unknown> {
  try {
    const o = JSON.parse(raw || '{}');
    return o && typeof o === 'object' && !Array.isArray(o) ? o : {};
  } catch { return {}; }
}

/** A stored list → his periods; not a list, or a list with an unknown member, is junk → null (the scope's default). */
function clean(v: unknown): EmaPeriod[] | null {
  if (!Array.isArray(v) || !v.every((p) => (ALL as ReadonlyArray<unknown>).includes(p))) return null;
  return ALL.filter((p) => v.includes(p));
}

function get(scope: EmaScope): ReadonlySet<EmaPeriod> {
  const raw = readRaw();
  const old = snaps[scope];
  if (old && old.raw === raw) return old.on;
  const now = clean(parse(raw)[scope]) ?? EMA_SCOPE_DEFAULT[scope];
  const same = old && old.on.size === now.length && now.every((p) => old.on.has(p));   // another scope moved, not this one
  const on = same ? old.on : new Set(now);
  snaps[scope] = { raw, on };
  return on;
}

/** `get` keeps one identity per scope until that scope's own choice changes (useSyncExternalStore needs that). */
export const emaOverlayStore = {
  get,
  toggle(scope: EmaScope, period: EmaPeriod): void {
    const cur = get(scope);
    const next = ALL.filter((p) => (p === period ? !cur.has(p) : cur.has(p)));
    const raw = JSON.stringify({ ...parse(readRaw()), [scope]: next });
    try {
      window.localStorage.setItem(EMA_OVERLAY_KEY, raw);
      memRaw = null;
    } catch {
      memRaw = raw;
    }
    listeners.forEach((cb) => cb());
  },
  subscribe(cb: () => void): () => void {
    listeners.add(cb);
    const onStorage = (e: StorageEvent) => { if (e.key == null || e.key === EMA_OVERLAY_KEY) cb(); };
    if (typeof window !== 'undefined') window.addEventListener('storage', onStorage);
    return () => {
      listeners.delete(cb);
      if (typeof window !== 'undefined') window.removeEventListener('storage', onStorage);
    };
  },
  /** Forgets what this module remembers; the browser store itself is the test's to clear. */
  resetForTests(): void { memRaw = null; snaps = {}; listeners.clear(); },
};
