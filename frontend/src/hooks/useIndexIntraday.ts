/* useIndexIntraday — the ONE store behind the intraday line in the page header (2026-12-29).
 *
 * The state arrives on the tab's existing stream (`index.intraday`, each frame whole). However many components read it: one
 * subscription, one GET when the first one mounts, and one more only where frames can have been missed: the stream opened
 * again (or for the first time while nothing is held), or the page is shown after 30 quiet seconds. No loop, no request on a
 * frame or a trade. A GET without an answer is given up after 30 s. It reads the server's memory; it never causes a provider
 * read. All rules live in lib/indexIntraday.ts. */
import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { CARD_LIVE_MS } from '../lib/cardLive';
import { onBusOpen, subscribe } from '../lib/eventBus';
import { applyFrame, parseIntraday, type IntradayRead, type IntradaySnapshot } from '../lib/indexIntraday';

const TTL = 5 * 60 * 1000;                                      // = useIndexHeader's TTL (pinned by the test)
const QUIET_MS = 30_000;
/** An answer slower than this is no answer: the limit of the app's other card reads (CW_TIMEOUT_MS, LUK_FRAMES_TIMEOUT_MS). */
const ASK_TIMEOUT_MS = CARD_LIVE_MS;

export type IndexIntraday = IntradaySnapshot;

let snapshot: IndexIntraday = { read: null, failed: false, offsetMs: 0, checking: false };
let fetching = false;
/** The last frame or answer, on this device's clock. Outlives the last reader, like the read. */
let heardAt: number | null = null;
/** Set only while nothing is held and the last ask failed. */
let retryAt: number | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
let stop: (() => void) | null = null;
const listeners = new Set<() => void>();

function put(next: Partial<IndexIntraday>) {
  snapshot = { ...snapshot, ...next };
  listeners.forEach((fn) => fn());
}

function quiet(): boolean {
  const age = heardAt === null ? QUIET_MS : Date.now() - heardAt;
  return age >= QUIET_MS || age < 0;                            // < 0: the device clock was set back
}

/** One timer, for the one retry. A device clock set back must not stretch the wait past the TTL. */
function arm() {
  clearTimeout(timer);
  if (stop && retryAt !== null) timer = setTimeout(() => { void ask(); }, Math.min(Math.max(0, retryAt - Date.now()), TTL));
}

async function ask(): Promise<void> {
  if (fetching) return;
  fetching = true;
  retryAt = null;
  clearTimeout(timer);
  put({ checking: true });
  let next: IntradayRead | null = null;
  const ctl = new AbortController();
  const kill = setTimeout(() => ctl.abort(), ASK_TIMEOUT_MS);   // unanswered, it would hold back Stale and every later ask
  try {
    const r = await fetch(`${API}/market/index-intraday`, { cache: 'no-store', signal: ctl.signal });
    next = r.ok ? parseIntraday(await r.json()) : null;
  } catch { /* the last good read stays */ }
  clearTimeout(kill);
  fetching = false;
  heardAt = Date.now();
  if (!next && !snapshot.read) { retryAt = heardAt + TTL; arm(); }
  put(next
    ? { read: applyFrame(snapshot.read, next), failed: false, offsetMs: next.server_ms - heardAt, checking: false }
    : { failed: true, checking: false });
}

function onFrame(payload: unknown) {
  const frame = parseIntraday(payload);
  if (!frame) return;
  heardAt = Date.now();
  const read = applyFrame(snapshot.read, frame);
  if (read !== snapshot.read) put({ read });
}

function onVisible() {
  if (!document.hidden && quiet()) void ask();
}

function start() {
  const offFrames = subscribe('index.intraday', (evt) => onFrame(evt.payload));
  // The first open counts too while nothing is held: a page loaded while the api restarts.
  const offOpen = onBusOpen((opens) => { if (opens > 1 || !snapshot.read) void ask(); });
  document.addEventListener('visibilitychange', onVisible);
  stop = () => { offFrames(); offOpen(); document.removeEventListener('visibilitychange', onVisible); clearTimeout(timer); };
  if (retryAt !== null) arm();
  else if (quiet()) void ask();                                 // the first mount, or frames missed while nobody listened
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
