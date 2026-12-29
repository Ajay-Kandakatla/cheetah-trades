/* useIndexHeader — the ONE store behind SPY / QQQ in the page header (2026-12-28, header spec rev 2 §3.6).
 *
 * However many components read it: one symbol registration, one `quote.update` handler on the tab's existing stream, one
 * seed GET per TTL, however often the readers unmount and mount again (a phone / desktop layout flip). Nothing is fetched
 * on a tick, and nothing here re-opens or repairs the stream. When it opens and no seed is held yet, the seed is asked again. All rules live in lib/indexHeader.ts. */
import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { busReadyState, onBusOpen, registerSymbolInterest, subscribe } from '../lib/eventBus';
import {
  HEADER_SYMBOLS, acceptTick, buildRow, linkState, mergeSeed, parseSeed, parseTick,
  type HeaderRow, type LinkState, type Quotes, type Seed,
} from '../lib/indexHeader';

const TTL = 5 * 60 * 1000;                                      // = useMarketGauge's TTL (pinned by the test)
const CLOCK_MS = 30_000;                                        // = MarketClockStrip's repaint

export type IndexHeader = { rows: HeaderRow[] | null; failed: boolean };

let seed: Seed | null = null;
/** Server clock minus this device's clock, taken when a seed arrives. */
let offsetMs = 0;
let quotes: Record<string, Quotes> = {};
let everOpen = false;
let failed = false;
let fetching = false;
/** When the seed was last asked for, answered or not. Outlives the last reader, like the seed. */
let askedAt: number | null = null;
let snapshot: IndexHeader = { rows: null, failed: false };
let stop: (() => void) | null = null;
const listeners = new Set<() => void>();

function readLink(): LinkState {
  const ready = busReadyState();
  if (ready === 1) everOpen = true;
  return linkState(ready, everOpen);
}

function publish() {
  const link = readLink();
  const now = Date.now() + offsetMs;
  const held = seed;
  snapshot = {
    rows: held && HEADER_SYMBOLS.map((s) => buildRow(s, held, quotes[s] ?? { last: null, reg: null }, link, now)),
    failed: failed && !held,
  };
  listeners.forEach((fn) => fn());
}

async function loadSeed(): Promise<void> {
  if (fetching) return;
  fetching = true;
  askedAt = Date.now();
  try {
    const r = await fetch(`${API}/market/index-ema`, { cache: 'no-store' });
    const next = r.ok ? parseSeed(await r.json()) : null;
    if (next) {
      offsetMs = next.server_ms - Date.now();
      seed = mergeSeed(seed, next);
    }
    failed = !next;
  } catch {
    failed = true;                                              // the last good seed stays
  } finally {
    fetching = false;
  }
  publish();
}

function onFrame(payload: unknown) {
  // Before the first seed there is no session to place a trade in. The server repeats the last trade, so none is lost.
  if (!seed) return;
  const tick = parseTick(payload);
  if (!tick || !(HEADER_SYMBOLS as readonly string[]).includes(tick.symbol)) return;
  const held = quotes[tick.symbol] ?? { last: null, reg: null };
  const next = acceptTick(held, tick, seed.sessions);
  if (next === held) return;
  quotes = { ...quotes, [tick.symbol]: next };
  publish();
}

function start(): () => void {
  registerSymbolInterest([...HEADER_SYMBOLS]);
  const off = subscribe('quote.update', (evt) => onFrame(evt.payload));
  const offOpen = onBusOpen(() => { if (!seed) void loadSeed(); });   // a page loaded while the api restarts: no 5-minute wait
  let seedTimer: ReturnType<typeof setTimeout>;
  const refresh = () => { void loadSeed(); seedTimer = setTimeout(refresh, TTL); };
  const age = askedAt === null ? TTL : Date.now() - askedAt;
  if (age >= 0 && age < TTL) {                                  // a remount: the held seed, and the refresh it was due
    seedTimer = setTimeout(refresh, TTL - age);
    publish();
  } else refresh();
  const clockTimer = setInterval(publish, CLOCK_MS);
  return () => { off(); offOpen(); clearTimeout(seedTimer); clearInterval(clockTimer); };
}

/** `rows` is null until the first seed; `failed` is true only while there is none and the last try failed. */
export function useIndexHeader(): IndexHeader {
  const [, setTick] = useState(0);
  useEffect(() => {
    const fn = () => setTick((t) => t + 1);
    listeners.add(fn);
    if (!stop) stop = start();
    return () => {
      listeners.delete(fn);
      if (listeners.size === 0 && stop) { stop(); stop = null; }
    };
  }, []);
  return snapshot;
}
