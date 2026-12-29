/* ⇄ TV-style chart — what is remembered (2026-12-06, spec tvchart rev 2 §3.4, package fe-lib).
 *
 * 2026-12-07 (spec tvdefault rev 2 §3.1, fe-lib) — Ajay 2026-12-07: "Can you default trading view on the top not the
 * button on the chart itself the house button but on the top. Also make it available on all Gajjals tabs and hide the
 * gajjals audited tab.. Not using it". The per-symbol + "all" memory (`tvc.mode`) is gone: ONE pick `tv | house`
 * (default `tv`) under `tvc.chart`, read by every card on the Watch, Gajjala's and Audited tabs and both ⤢ views. The old
 * `tvc.mode` key is never read, never written, never deleted. Where the chart may draw is the PAGE's call
 * (TvcScopeContext — no provider = nowhere). A card whose chart failed may fall back to the House chart for this page
 * visit only (`fell`, never stored); the top switch clears every fall-back.
 *
 * The indicators (global), the drawings (per symbol) and the last-used frame are unchanged. Kept in THIS browser
 * (localStorage, HIS CALL #3); every read and write is in try / catch, so a private window keeps the choice for the
 * visit. A module store + useSyncExternalStore, the lib/ggWatchList.ts shape. No email, no server call, nothing about the
 * owner in here. */
import { createContext, useCallback, useSyncExternalStore } from 'react';
import { ggwFold } from './ggWatchList';
import { TVC_DEFAULT_TF, TVC_TFS, type TvcTf } from './tvcBars';
import { tvcCleanInds, tvcEditInd, tvcNewInd, tvcSeedEma50, type TvcInd, type TvcIndKind } from './tvcIndicators';
import {
  TVC_DRAW_SYMS_MAX, tvcAddDrawing, tvcCleanDrawSet, tvcClearDrawings, tvcRemoveDrawing, type TvcDrawSet, type TvcDrawing,
} from './tvcDrawings';

export const TVC_CHART_KEY = 'tvc.chart';
export const TVC_IND_KEY = 'tvc.indicators';
/** Present = this browser's saved list has had its one-time 50 EMA, or was edited since (2026-12-28). Written with the list,
 *  so a 50 he removes never comes back. */
export const TVC_EMA50_KEY = 'tvc.ema50.v1';
export const TVC_DRAW_KEY = 'tvc.drawings';
export const TVC_TF_KEY = 'tvc.tf';
/** [C6b] == backend tvc_bars.READERS (contract-pinned); HIS CALL #2 moves BOTH. */
export const TVC_AUDIENCE: 'owner' | 'signed_in' = 'owner';

export type TvcChartPick = 'tv' | 'house';
/** 2026-12-07 — "Can you default trading view on the top…". */
export const TVC_CHART_DEFAULT: TvcChartPick = 'tv';

/** Exactly 'tv' or 'house'; anything else (absent, junk, an old object) → TVC_CHART_DEFAULT. */
export function tvcCleanChart(raw: unknown): TvcChartPick {
  return raw === 'tv' || raw === 'house' ? raw : TVC_CHART_DEFAULT;
}

/** Where the TV-style chart may draw — set by the page, read by the mount. No provider = nowhere (fails closed). */
export type TvcScopeValue = {
  on: boolean; watch: boolean; owner: boolean;
  /** 2026-12-29 (shared ⤢ view): draw the TV chart whatever the saved pick is and whatever card fell back. It reads past
   *  the pick only: `on`, the audience and a denial still decide. Never writes the pick. Absent → the pick, as before. */
  force?: boolean;
};
export const TvcScopeContext = createContext<TvcScopeValue | null>(null);

/* ── the module store ─────────────────────────────────────────────────── */

type St = { chart: TvcChartPick; fell: ReadonlyArray<string>; denied: boolean; inds: TvcInd[]; draws: Record<string, TvcDrawSet>; tf: TvcTf };
let _st: St | null = null;
const listeners = new Set<() => void>();
const EMPTY_SET: TvcDrawSet = { basis: null, items: [] };

function readKey(k: string): unknown {
  try {
    const s = window.localStorage.getItem(k);
    return s == null ? undefined : JSON.parse(s);
  } catch { return undefined; }
}
function writeKey(k: string, v: unknown): void {
  try { window.localStorage.setItem(k, JSON.stringify(v)); } catch { /* private window: kept for the visit */ }
}

function cleanDraws(raw: unknown): Record<string, TvcDrawSet> {
  const out: Record<string, TvcDrawSet> = {};
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return out;
  for (const [sym, set] of Object.entries(raw as Record<string, unknown>)) {
    const k = ggwFold(sym);
    if (!k) continue;
    const s = tvcCleanDrawSet(set);
    if (s.items.length) { delete out[k]; out[k] = s; }
  }
  const keys = Object.keys(out);
  for (const k of keys.slice(0, Math.max(0, keys.length - TVC_DRAW_SYMS_MAX))) delete out[k];
  return out;
}

function load(): St {
  const tf = readKey(TVC_TF_KEY);
  const saved = readKey(TVC_IND_KEY);
  const inds = tvcCleanInds(saved);
  return {
    chart: tvcCleanChart(readKey(TVC_CHART_KEY)),
    fell: [],
    denied: false,
    inds: Array.isArray(saved) ? tvcSeedEma50(inds, readKey(TVC_EMA50_KEY) !== undefined) : inds,   // in memory only
    draws: cleanDraws(readKey(TVC_DRAW_KEY)),
    tf: typeof tf === 'string' && (TVC_TFS as ReadonlyArray<string>).includes(tf) ? tf as TvcTf : TVC_DEFAULT_TF,
  };
}

function getSnapshot(): St {
  if (!_st) _st = load();
  return _st;
}
function subscribe(fn: () => void) { listeners.add(fn); return () => { listeners.delete(fn); }; }
function set(p: Partial<St>): void {
  _st = { ...getSnapshot(), ...p };
  listeners.forEach((fn) => fn());
}

function setInds(inds: TvcInd[]): void { set({ inds }); writeKey(TVC_EMA50_KEY, 1); writeKey(TVC_IND_KEY, inds); }
function setDraw(sym: string, s: TvcDrawSet): void {
  const k = ggwFold(sym);
  if (!k) return;
  const draws = { ...getSnapshot().draws };
  delete draws[k];                                         // re-inserted last = the newest
  if (s.items.length) draws[k] = s;
  const keys = Object.keys(draws);
  for (const old of keys.slice(0, Math.max(0, keys.length - TVC_DRAW_SYMS_MAX))) delete draws[old];
  set({ draws });
  writeKey(TVC_DRAW_KEY, draws);
}

/** An owner_only answer — this page load only, never stored. */
export function tvcDeny(): void {
  if (!getSnapshot().denied) set({ denied: true });
}

/** Test hook: forget the in-memory state (a denial and every card fall-back too); the next read loads localStorage again.
 *  Storage untouched. */
export function resetTvcStoreForTests(): void {
  _st = null;
  listeners.forEach((fn) => fn());
}

const useSt = (): St => useSyncExternalStore(subscribe, getSnapshot, getSnapshot);

/** The ONE pick. setChart writes TVC_CHART_KEY and clears every card fall-back (also when the pick is unchanged). */
export function useTvcChart(): { chart: TvcChartPick; denied: boolean; setChart: (c: TvcChartPick) => void } {
  const st = useSt();
  const setChart = useCallback((c: TvcChartPick) => {
    if (c !== 'tv' && c !== 'house') return;
    set({ chart: c, fell: [] });
    writeKey(TVC_CHART_KEY, c);
  }, []);
  return { chart: st.chart, denied: st.denied, setChart };
}

const foldOf = (symbol: unknown): string => (typeof symbol === 'string' ? ggwFold(symbol) : '');

/** One card's fall-back to the House chart: this page visit only, never stored; symbols folded (ggwFold). */
export function useTvcCardHouse(symbol: string): { house: boolean; fall: () => void } {
  const st = useSt();
  const k = foldOf(symbol);
  const fall = useCallback(() => {
    if (!k) return;                                        // a junk symbol never enters `fell`
    const cur = getSnapshot().fell;
    if (!cur.includes(k)) set({ fell: cur.concat([k]) });
  }, [k]);
  return { house: !!k && st.fell.includes(k), fall };
}

export function useTvcIndicators(): { list: TvcInd[]; add: (k: TvcIndKind) => void; edit: (id: string, patch: Partial<TvcInd>) => void; remove: (id: string) => void } {
  const st = useSt();
  const add = useCallback((k: TvcIndKind) => {
    const cur = getSnapshot().inds;
    const ind = tvcNewInd(k, cur);
    if (ind) setInds(cur.concat([ind]));
  }, []);
  const edit = useCallback((id: string, patch: Partial<TvcInd>) => setInds(tvcEditInd(getSnapshot().inds, id, patch)), []);
  const remove = useCallback((id: string) => setInds(getSnapshot().inds.filter((i) => i.id !== id)), []);
  return { list: st.inds, add, edit, remove };
}

export function useTvcDrawings(symbol: string): { set: TvcDrawSet; add: (d: TvcDrawing, served: string | null) => void; remove: (id: string) => void; clear: (served: string | null) => void } {
  const st = useSt();
  const cur = (): TvcDrawSet => getSnapshot().draws[ggwFold(symbol)] ?? EMPTY_SET;
  const add = useCallback((d: TvcDrawing, served: string | null) => setDraw(symbol, tvcAddDrawing(cur(), d, served)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [symbol]);
  const remove = useCallback((id: string) => setDraw(symbol, tvcRemoveDrawing(cur(), id)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [symbol]);
  const clear = useCallback((served: string | null) => setDraw(symbol, tvcClearDrawings(served)), [symbol]);
  return { set: st.draws[ggwFold(symbol)] ?? EMPTY_SET, add, remove, clear };
}

/** ONE last-used frame for every card. */
export function useTvcTf(): [TvcTf, (tf: TvcTf) => void] {
  const st = useSt();
  const setTf = useCallback((tf: TvcTf) => {
    if (!(TVC_TFS as ReadonlyArray<string>).includes(tf)) return;
    set({ tf });
    writeKey(TVC_TF_KEY, tf);
  }, []);
  return [st.tf, setTf];
}
