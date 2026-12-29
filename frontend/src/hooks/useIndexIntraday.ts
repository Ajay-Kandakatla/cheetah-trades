/* useIndexIntraday — the ONE store behind the 5-minute read in the page header (2026-12-29).
 *
 * However many components read it: one GET, one timer, one `visibilitychange` listener, no subscription. The server says
 * when asking again can change the answer (`next_ms`, about 30 s after a bar closes), so nothing polls and no trade causes
 * a request. A failed ask keeps the last good read; its own bar time makes it Stale. All rules live in lib/indexIntraday.ts. */
import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { delayMs, parseIntraday, type IntradayRead } from '../lib/indexIntraday';

const TTL = 5 * 60 * 1000;                                      // = useIndexHeader's TTL (pinned by the test)

/** `failed` = the last ask failed; `offsetMs` = server clock minus this device's clock. */
export type IndexIntraday = { read: IntradayRead | null; failed: boolean; offsetMs: number };

let snapshot: IndexIntraday = { read: null, failed: false, offsetMs: 0 };
let failedInARow = 0;
let fetching = false;
/** When the next ask is due, on this device's clock. Outlives the last reader, like the read. */
let dueAt: number | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
let stop: (() => void) | null = null;
const listeners = new Set<() => void>();

/** One timer for the held due time. A device clock set back must not stretch the wait past the TTL. */
function arm() {
  clearTimeout(timer);
  if (stop && dueAt !== null) timer = setTimeout(() => { void ask(); }, Math.min(Math.max(0, dueAt - Date.now()), TTL));
}

async function ask(): Promise<void> {
  if (fetching) return;
  fetching = true;
  clearTimeout(timer);
  let next: IntradayRead | null = null;
  try {
    const r = await fetch(`${API}/market/index-intraday`, { cache: 'no-store' });
    next = r.ok ? parseIntraday(await r.json()) : null;
  } catch { /* the last good read stays */ }
  fetching = false;
  failedInARow = next ? 0 : failedInARow + 1;
  snapshot = next
    ? { read: next, failed: false, offsetMs: next.server_ms - Date.now() }
    : { ...snapshot, failed: true };
  dueAt = Date.now() + delayMs(snapshot.read, Date.now() + snapshot.offsetMs, failedInARow, TTL);
  arm();
  listeners.forEach((fn) => fn());
}

/** A sleeping tab's timer can be late: ask at once when the page is shown and the time has passed. */
function onVisible() {
  if (!document.hidden && !fetching && dueAt !== null && Date.now() >= dueAt) void ask();
}

function start() {
  document.addEventListener('visibilitychange', onVisible);
  stop = () => { document.removeEventListener('visibilitychange', onVisible); clearTimeout(timer); };
  if (dueAt === null || Date.now() >= dueAt) void ask();        // while one is in flight this asks nothing; its answer arms the timer
  else arm();
}

export function useIndexIntraday(): IndexIntraday {
  const [, setTick] = useState(0);
  useEffect(() => {
    const fn = () => setTick((t) => t + 1);
    listeners.add(fn);
    if (!stop) start();
    return () => {
      listeners.delete(fn);
      if (listeners.size === 0 && stop) { stop(); stop = null; }
    };
  }, []);
  return snapshot;
}
