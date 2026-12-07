/* ⇄ TV-style chart — what is remembered (2026-12-06, spec tvchart rev 2 §3.4, package fe-lib).
 *
 * The toggle (per symbol + the all-cards switch — ONE memory for 👀 Watch, 🚩 cards and ⤢), the indicators (global),
 * the drawings (per symbol) and the last-used frame. Kept in THIS browser (localStorage, HIS CALL #3); every read and
 * write is in try / catch, so a private window keeps the choice for the visit. A module store + useSyncExternalStore,
 * the lib/ggWatchList.ts shape. No email, no server call, nothing about the owner in here. */
import { useCallback, useSyncExternalStore } from 'react';
import { ggwFold } from './ggWatchList';
import { TVC_DEFAULT_TF, TVC_TFS, type TvcTf } from './tvcBars';
import { tvcCleanInds, tvcEditInd, tvcNewInd, type TvcInd, type TvcIndKind } from './tvcIndicators';
import {
  TVC_DRAW_SYMS_MAX, tvcAddDrawing, tvcCleanDrawSet, tvcClearDrawings, tvcRemoveDrawing, type TvcDrawSet, type TvcDrawing,
} from './tvcDrawings';

export const TVC_MODE_KEY = 'tvc.mode';
export const TVC_IND_KEY = 'tvc.indicators';
export const TVC_DRAW_KEY = 'tvc.drawings';
export const TVC_TF_KEY = 'tvc.tf';
export const TVC_MODE_MAX = 200;
/** [C6b] == backend tvc_bars.READERS (contract-pinned); HIS CALL #2 moves BOTH. */
export const TVC_AUDIENCE: 'owner' | 'signed_in' = 'owner';

export type TvcMode = { all: boolean; on: string[]; off: string[] };

const has = (list: ReadonlyArray<string>, sym: string): boolean => list.includes(ggwFold(sym));

/** all ? not in `off` : in `on` (symbols folded: BRK.B == BRK-B). */
export function tvcIsOn(m: TvcMode, sym: string): boolean {
  return m.all ? !has(m.off, sym) : has(m.on, sym);
}

const toggled = (list: ReadonlyArray<string>, k: string): string[] =>
  (list.includes(k) ? list.filter((s) => s !== k) : list.concat([k]).slice(-TVC_MODE_MAX));

/** Flip one card: under "all" it moves in / out of `off`, else in / out of `on`; the newest TVC_MODE_MAX kept. */
export function tvcFlip(m: TvcMode, sym: string): TvcMode {
  const k = ggwFold(sym);
  if (!k) return m;
  return m.all ? { ...m, off: toggled(m.off, k) } : { ...m, on: toggled(m.on, k) };
}

/** The all-cards switch; clears both lists. */
export function tvcSetAll(_m: TvcMode, all: boolean): TvcMode {
  return { all: !!all, on: [], off: [] };
}

const cleanList = (raw: unknown): string[] => {
  if (!Array.isArray(raw)) return [];
  const out: string[] = [];
  for (const s of raw) {
    if (typeof s !== 'string') continue;
    const k = ggwFold(s);
    if (k && !out.includes(k)) out.push(k);
  }
  return out.slice(-TVC_MODE_MAX);
};

export function tvcCleanMode(raw: unknown): TvcMode {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return { all: false, on: [], off: [] };
  const q = raw as Record<string, unknown>;
  return { all: q.all === true, on: cleanList(q.on), off: cleanList(q.off) };
}

/* ── the module store ─────────────────────────────────────────────────── */

type St = { mode: TvcMode; denied: boolean; inds: TvcInd[]; draws: Record<string, TvcDrawSet>; tf: TvcTf };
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
  return {
    mode: tvcCleanMode(readKey(TVC_MODE_KEY)),
    denied: false,
    inds: tvcCleanInds(readKey(TVC_IND_KEY)),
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

function setMode(mode: TvcMode): void { set({ mode }); writeKey(TVC_MODE_KEY, mode); }
function setInds(inds: TvcInd[]): void { set({ inds }); writeKey(TVC_IND_KEY, inds); }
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

/** Test hook: forget the in-memory state (and a denial); the next read loads localStorage again. Storage untouched. */
export function resetTvcStoreForTests(): void {
  _st = null;
  listeners.forEach((fn) => fn());
}

const useSt = (): St => useSyncExternalStore(subscribe, getSnapshot, getSnapshot);

export function useTvcOn(symbol: string): { on: boolean; all: boolean; denied: boolean; flip: () => void; setAll: (all: boolean) => void } {
  const st = useSt();
  const flip = useCallback(() => setMode(tvcFlip(getSnapshot().mode, symbol)), [symbol]);
  const setAll = useCallback((all: boolean) => setMode(tvcSetAll(getSnapshot().mode, all)), []);
  return { on: tvcIsOn(st.mode, symbol), all: st.mode.all, denied: st.denied, flip, setAll };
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
