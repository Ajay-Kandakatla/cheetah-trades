/* 🏷 useGgTapeRead — ONE name's tape tags, read on tap: GET /chart-maps/gajjala/tape-tags/read?symbol=SYM
 * (2026-12-10, spec tapetap §3.7 rev 2, WP fe-tags).
 *
 * Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags".
 *
 * Module state: one entry per symbol ({phase, session, tape, why, live, staleAfterSec}), the symbols in flight, a latch.
 * - Mounting asks NOTHING. `ask()` sends ONE GET at once, whatever else is in flight [C6]: there is NO page queue. The
 *   api reads one on-tap name at a time and answers any other name `unread` + its busy sentence at once, so no name
 *   prints "reading the tape…" while nothing is being read for it.
 * - The symbol already in flight → `ask()` does nothing (one GET per name in flight).
 * - [C2] An entry is drawn only while its `session` equals the batched session the caller passes; any other session
 *   answers `idle` (tape null, why null), and `ask()` REMOVES it first — yesterday's read is never drawn, in any form.
 * - A bad body / an HTTP error / a rejected fetch → `unread` with GG_TAPE_WORDS.failed. Nothing throws.
 * - LATCH: a served `owner_only` / `off` → entries cleared, nothing is asked again for the page life.
 * - No timer, no retry: nothing is asked again by itself. Display only — no sort, no filter. */
import { useCallback, useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { GG_TAPE_READ_PATH, GG_TAPE_WORDS, parseGgTapeRead, type GgTapeRead } from '../lib/ggTapeTags';

export type GgTapeReadPhase = 'idle' | 'loading' | 'ok' | 'unread';

type Entry = {
  phase: 'loading' | 'ok' | 'unread';
  session: string;
  tape: GgTapeRead | null;
  why: string | null;
  live: boolean;
  staleAfterSec: number | null;
};

export type GgTapeReadHit = {
  phase: GgTapeReadPhase;
  tape: GgTapeRead | null;
  why: string | null;
  live: boolean;
  staleAfterSec: number | null;
  ask: () => void;
};

const entries = new Map<string, Entry>();
const inflight = new Set<string>();
const listeners = new Set<() => void>();
let latched = false;
let gen = 0;

function notifyAll() {
  listeners.forEach((fn) => fn());
}

/** Tests only — the module state (and the latch) outlive a test's render. */
export function _resetGgTapeReadCache(): void {
  gen += 1;
  entries.clear();
  inflight.clear();
  latched = false;
}

function failed(session: string): Entry {
  return { phase: 'unread', session, tape: null, why: GG_TAPE_WORDS.failed, live: false, staleAfterSec: null };
}

function askOne(sym: string, session: string) {
  if (latched || !sym || !session || inflight.has(sym)) return;
  const held = entries.get(sym);
  const same = held && held.session === session ? held : null;
  /* an entry of another session is replaced here, its tape dropped: never kept under "reading the tape…" [C2] */
  entries.set(sym, {
    phase: 'loading', session, tape: same?.tape ?? null, why: null,
    live: same?.live ?? false, staleAfterSec: same?.staleAfterSec ?? null,
  });
  inflight.add(sym);
  notifyAll();
  const mine = gen;
  new Promise<Response>((res) => { res(fetch(`${API}${GG_TAPE_READ_PATH}?symbol=${encodeURIComponent(sym)}`)); })
    .then((r) => (r && r.ok ? r.json() : Promise.reject(new Error(String(r?.status)))))
    .then((j: unknown) => {
      if (mine !== gen) return;
      const p = parseGgTapeRead(j);
      if (p.kind === 'latch') {
        latched = true;
        entries.clear();
        return;
      }
      if (p.kind === 'ok') {
        entries.set(sym, { phase: 'ok', session: p.session ?? session, tape: p.tape, why: null, live: p.live,
                           staleAfterSec: p.staleAfterSec });
        return;
      }
      if (p.kind === 'unread') {
        entries.set(sym, { phase: 'unread', session: p.session ?? session, tape: null, why: p.why, live: false,
                           staleAfterSec: null });
        return;
      }
      entries.set(sym, failed(session));
    })
    .catch(() => {
      if (mine !== gen) return;
      entries.set(sym, failed(session));
    })
    .finally(() => {
      if (mine !== gen) return;
      inflight.delete(sym);
      notifyAll();
    });
}

function useTick() {
  const [, setTick] = useState(0);
  useEffect(() => {
    const onUpdate = () => setTick((t) => t + 1);
    listeners.add(onUpdate);
    return () => { listeners.delete(onUpdate); };
  }, []);
}

/** ONE name's on-tap read, as held for the batched `session`. `phase` idle = nothing asked (or a read of another
 *  session, never drawn). `ask()` = the tap. */
export function useGgTapeRead(symbol: string, session: string | null): GgTapeReadHit {
  const sym = (symbol || '').trim().toUpperCase();
  useTick();
  const ask = useCallback(() => {
    if (session == null) return;
    askOne(sym, session);
  }, [sym, session]);

  const e = sym && session != null && !latched ? entries.get(sym) : undefined;
  if (!e || e.session !== session) {
    return { phase: 'idle', tape: null, why: null, live: false, staleAfterSec: null, ask };
  }
  return { phase: e.phase, tape: e.tape, why: e.why, live: e.live, staleAfterSec: e.staleAfterSec, ask };
}
