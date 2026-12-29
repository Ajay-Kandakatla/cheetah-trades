/* 👀 Watch List: the page's ONE reader of the old Watch board's stored tiles (2026-12-29, watch_mine spec rev 2 §3.4).
 *
 * Every open box of a name on his list wants the same kind of answer, so the names asked for together go out as one GET
 * (`?symbols=A,B`), at most one a tick, only while a box is on screen. It reads stored documents and changes nothing. A failed
 * read keeps the last good row. The module store follows lib/ggWatchList. */
import { useCallback, useEffect, useSyncExternalStore } from 'react';
import { API } from './apiBase';
import { CW_TIMEOUT_MS } from './commonWatch';
import { ggwRowsPath, parseGgw, type GgwRow } from './gajjalaWatch';
import { ggwFold } from './ggWatchList';

export type CwTile = { phase: 'idle' | 'loading' | 'ok' | 'failed'; row: GgwRow | null };

const IDLE: CwTile = Object.freeze({ phase: 'idle', row: null });
type Entry = {
  tile: CwTile;
  /** Stamps with an answer, and stamps whose read is out: neither is asked again. */
  held: Set<string>; asking: Set<string>;
  /** Requests still out, the newest one whose rows it took, and whether the last one to end was a fault. */
  out: number; took: number; bad: boolean;
};
let entries = new Map<string, Entry>();
let pending = new Map<string, string>();                      // folded name → the name as asked
let timer: ReturnType<typeof setTimeout> | null = null;
let seq = 0;
let life = 0;                                                 // a reset drops every answer still out
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((fn) => fn());
const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; };

/** Test hook: back to a fresh page. */
export function resetCwWatchTiles(): void {
  if (timer != null) clearTimeout(timer);
  timer = null; entries = new Map(); pending = new Map(); seq = 0; life += 1;
  emit();
}

function entryOf(key: string): Entry {
  let e = entries.get(key);
  if (!e) { e = { tile: IDLE, held: new Set(), asking: new Set(), out: 0, took: 0, bad: false }; entries.set(key, e); }
  return e;
}

function ask(symbol: string, stamp: string, again: boolean): void {
  const key = ggwFold(symbol);
  if (!key) return;
  const e = entryOf(key);
  if (!again && (e.held.has(stamp) || e.asking.has(stamp))) return;
  e.asking.add(stamp);
  pending.set(key, symbol.trim());
  if (e.tile.phase !== 'loading') { e.tile = { phase: 'loading', row: e.tile.row }; emit(); }
  if (timer == null) timer = setTimeout(flush, 0);
}

function flush(): void {
  timer = null;
  const names = pending;
  pending = new Map();
  const my = ++seq, born = life;
  /* the stamps this request answers: a later ask of the same name belongs to a later request */
  const asked = [...names.keys()].map((key) => { const e = entryOf(key); e.out += 1; return { key, e, stamps: [...e.asking] }; });
  const ctl = new AbortController();
  const kill = setTimeout(() => ctl.abort(), CW_TIMEOUT_MS);
  const settle = (rows: GgwRow[] | null) => {
    if (born !== life) return;
    for (const { key, e, stamps } of asked) {
      e.out -= 1;
      stamps.forEach((x) => e.asking.delete(x));
      let row = e.tile.row;
      if (my > e.took) {                                      // an older answer never overwrites a newer one
        e.bad = !rows;
        if (rows) {
          e.took = my;
          stamps.forEach((x) => e.held.add(x));
          row = rows.find((r) => ggwFold(r.symbol) === key) ?? null;
        }
      }
      e.tile = { phase: e.out > 0 || pending.has(key) ? 'loading' : e.bad ? 'failed' : 'ok', row };
    }
    emit();
  };
  Promise.resolve()
    .then(() => fetch(`${API}${ggwRowsPath([...names.values()])}`, { credentials: 'include', cache: 'no-store', signal: ctl.signal }))
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
    .then((j: unknown) => { const p = parseGgw(j); return p?.state === 'ok' ? p.rows : null; })
    .catch(() => null)
    .then(settle)
    .finally(() => clearTimeout(kill));
}

/** One name's stored tile. `want` false asks nothing and returns the last one. `stamp` = the page's tick: a new one is one more
 *  read. `reload` asks for this name now. */
export function useCwWatchTile(symbol: string, want: boolean, stamp: string): CwTile & { reload: () => void } {
  const read = useCallback(() => entries.get(ggwFold(symbol))?.tile ?? IDLE, [symbol]);
  const tile = useSyncExternalStore(subscribe, read, read);
  useEffect(() => { if (want) ask(symbol, stamp, false); }, [symbol, want, stamp]);
  const reload = useCallback(() => ask(symbol, stamp, true), [symbol, stamp]);
  return { ...tile, reload };
}
