/* useGgwVProfile — 👀 Gajjala's Watch: the 📊 volume profile's toggle and its board context (2026-11-29, spec vprofile
 * rev 2 §3.5, WP fe). Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list
 * from Previous day market open to current please? Like the one on Trading view".
 *
 * A NEW hook (useGgwFrames' returned keys are pinned) on its own key `ggw.vprofile` (default ON). The Watch board
 * provides GgwVpCtx; the Watch Frame calls useGgwVpTile on its shown tile, which puts the row's served profile on the
 * tile PatternChart draws. No provider (the 🚩 / 🧪 cards except 🅰️ Past A+, every Chart Maps board), the toggle off, or
 * no profile for the symbol → the SAME tile object back (PatternChart's memo skips the redraw; nothing is drawn). The memo keys on the
 * PROFILE object, never the context value — a board re-render (live ticks) must not redraw every chart. No fetch. */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import {
  GGW_VP_REFRESH, ggwVpRefreshPath, parseGgwVpRefresh, readGgwVProfile, saveGgwVProfile, type GgwVProfile,
} from '../lib/ggwVProfile';

/* 📊🅰️ 2026-12-15 (spec aplusvp §3.3): the 🅰️ Past A+ card board (GajjalaBoard) and its ⤢ (GgCardView) provide this
 * context too — the cards' served blocks under the cards' OWN tick (hooks/useGgcVProfile), never this file's toggle. */
export type GgwVpCtxValue = { on: boolean; by: Readonly<Record<string, GgwVProfile>> };
export const GgwVpCtx = createContext<GgwVpCtxValue | null>(null);

/** The 📊 toggle: starts at readGgwVProfile(); a toggle stores the new choice (this browser only). */
export function useGgwVProfile(): { on: boolean; toggle: () => void } {
  const [on, setOn] = useState<boolean>(() => readGgwVProfile());
  const toggle = useCallback(() => {
    setOn((o) => {
      const next = !o;
      saveGgwVProfile(next);
      return next;
    });
  }, []);
  return { on, toggle };
}

/** This symbol's served profile while a board provides GgwVpCtx AND its 📊 tick is on; otherwise null (2026-12-07, spec
 *  tvvp §3.4 — Ajay: "Also anyway to see volume profile from our Trading view chart?"). The ONE rule both the House tile
 *  and the TV chart read: the same object the board parsed (or the 📊 refresh overlay), never a copy. */
export function useGgwVpOf(symbol: string): GgwVProfile | null {
  const ctx = useContext(GgwVpCtx);
  return ctx?.on ? ctx.by[symbol] ?? null : null;
}

/** The tile with this symbol's served profile on it while the board's toggle is on; otherwise the SAME tile object. */
export function useGgwVpTile<T extends { symbol: string }>(tile: T): T {
  const prof = useGgwVpOf(tile.symbol);
  return useMemo(() => (prof ? { ...tile, vprofile: prof } : tile), [tile, prof]);
}

/* 📊 2026-12-01 (spec vpbtn §3.7, WP fe) — Ajay: "...like the rules button give me a volume profile button. at the
 * bottom". useGgwRun's shape: one token per symbol, a second tap while that name is busy is ignored (a ref — two clicks
 * in one tick make ONE POST), ONE owner-only POST per tap, never the board's load chain (no re-GET). The answered block
 * goes into `fresh` (the board overlays it with ggwVpWithFresh / ggwVpPick by `to_et`). A late answer after unmount is
 * dropped. Display only. */
export type GgwVpRefreshState = { phase: 'busy' } | { phase: 'note' | 'failed'; text: string; asOf: string | null };

/** null = clear the state (404: not his — nothing printed). */
type VpOutcome = { state: GgwVpRefreshState | null; fresh: GgwVProfile | null };

async function vpRefreshOnce(sym: string, asOfNow: string | null): Promise<VpOutcome> {
  const failed = (text: string | null): VpOutcome => (
    { state: { phase: 'failed', text: text ?? GGW_VP_REFRESH.failed, asOf: asOfNow }, fresh: null });
  let r: Response;
  try {
    r = await fetch(`${API}${ggwVpRefreshPath(sym)}`, { method: 'POST', credentials: 'include', cache: 'no-store' });
  } catch {
    return failed(null);
  }
  if (r.status === 404) return { state: null, fresh: null };
  if (!r.ok) return failed(null);
  let raw: unknown = null;
  try { raw = await r.json(); } catch { return failed(null); }
  const a = parseGgwVpRefresh(raw);
  if (!a) return failed(null);
  if (a.state === 'ok') {
    if (!a.vprofile) return { state: null, fresh: null };
    /* An unsaved answer keeps one served line, tied to the ANSWERED block (it hides once a newer one is drawn). */
    const note: GgwVpRefreshState | null = !a.stored && a.text
      ? { phase: 'note', text: a.text, asOf: a.vprofile.to_et } : null;
    return { state: note, fresh: a.vprofile };
  }
  if (a.state === 'building') {
    return { state: a.text ? { phase: 'note', text: a.text, asOf: asOfNow } : null, fresh: null };
  }
  return failed(a.text);
}

/** The board's 📊 refresh state per symbol + the answered blocks. `refresh(sym, asOfNow)`: asOfNow = the footer's current
 *  `to_et` (a note / failure prints only while that block is the one drawn). */
export function useGgwVpRefresh(): {
  stateOf: (sym: string) => GgwVpRefreshState | null;
  fresh: Readonly<Record<string, GgwVProfile>>;
  refresh: (sym: string, asOfNow: string | null) => void;
} {
  const [states, setStates] = useState<Record<string, GgwVpRefreshState>>({});
  const [fresh, setFresh] = useState<Record<string, GgwVProfile>>({});
  const tokens = useRef(new Map<string, number>());
  const seq = useRef(0);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const put = useCallback((sym: string, s: GgwVpRefreshState | null) => {
    setStates((prev) => {
      if (s) return { ...prev, [sym]: s };
      if (!(sym in prev)) return prev;
      const next = { ...prev };
      delete next[sym];
      return next;
    });
  }, []);

  const refresh = useCallback((sym: string, asOfNow: string | null) => {
    if (tokens.current.has(sym)) return;                      // that name is still recomputing — ONE POST
    seq.current += 1;
    const token = seq.current;
    tokens.current.set(sym, token);
    put(sym, { phase: 'busy' });
    void vpRefreshOnce(sym, asOfNow).then((out) => {
      if (tokens.current.get(sym) !== token) return;
      tokens.current.delete(sym);
      if (!mounted.current) return;                           // unmounted — the late answer prints nothing
      if (out.fresh) setFresh((prev) => ({ ...prev, [sym]: out.fresh as GgwVProfile }));
      put(sym, out.state);
    });
  }, [put]);

  const stateOf = (sym: string): GgwVpRefreshState | null => states[sym] ?? null;
  return { stateOf, fresh, refresh };
}
