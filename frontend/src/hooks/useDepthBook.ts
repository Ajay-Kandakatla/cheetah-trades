/* 📖 useDepthBook — ONE symbol's live order book over the owner-only depth routes (2026-11-29, spec l2book rev 2 §3.11,
 * WP fe-book).
 *
 * Ajay 2026-11-29: "Do we have any live order book to render something like this" · "Let's do IBKR with API please".
 * 🔴 OUTSIDE Gajjala's playbook — Ajay chose it anyway. DISPLAY ONLY, UNMEASURED, READ-ONLY (nothing here sends an
 * order; the only POSTs are the subscribe and, once it is turned on, the slot release).
 *
 * One RUN: POST subscribe (404 → `forbidden`, nothing else ever) → one GET history at the store step → one EventSource.
 * [fixed: C3] A dead stream is never a live-looking ladder: `onerror` with readyState CLOSED, a non-200 subscribe, or the
 * watchdog (no `book` and no `hb` for DEPTH_STALL_MS) take the RETRY path — `book` null, phase `failed`, a new run after
 * DEPTH_RETRY_DELAYS_MS[n] — and after the fifth retry fails, `gaveUp` (nothing more is sent). readyState CONNECTING =
 * the browser retries by itself: phase `reconnecting`, `book` null. ONE re-subscribe on `not_subscribed` per
 * DEPTH_RESUB_MS, NEVER on `evicted` (two tabs would fight over the three IBKR slots).
 * [fixed: C4] The heat store = 15-s columns upserted from the history route, clocked by the served `col_seq` (no timer
 * of its own); `cols` changes identity only when a history answer brought something. `cols` survives a retry.
 * The request token: a symbol change or unmount retires the run (a late answer prints nothing and schedules nothing) —
 * the GgwRunRules pattern. No unsubscribe call exists (the service's LRU handles turnover).
 *
 * 2026-12-29 (spec shared-expand rev 2 §3.9): `opts.release` = the shared ⤢ asks for its IBKR slot to be freed when its
 * book closes, the symbol changes or the view goes (one POST, keepalive, answer ignored). 🔒 Behind DEPTH_RELEASE_ON,
 * which is OFF: the route is not built. Off, or without `opts`, every request is exactly the one sent before. */
import { useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import {
  DEPTH_HB_EVENT, DEPTH_OPENER_SHARED, DEPTH_RELEASE_ON, DEPTH_RESUB_MS, DEPTH_RETRY_DELAYS_MS, DEPTH_STALL_CHECK_MS,
  DEPTH_STALL_MS, DEPTH_STORE_STEP_S, depthBookPath, depthHistoryPath, depthHistorySince, depthReleasePath, depthStreamPath,
  depthSubscribePath, depthUpsertCols,
  parseDepthBook, parseDepthHistory, parseDepthSubscribe, type DepthBook, type DepthCol,
} from '../lib/depthBook';

export type DepthPhase = 'idle' | 'opening' | 'live' | 'reconnecting' | 'failed' | 'gaveUp' | 'forbidden';

const NO_COLS: ReadonlyArray<DepthCol> = Object.freeze([]) as ReadonlyArray<DepthCol>;
const ES_CLOSED = 2;

export function useDepthBook(sym: string | null, refPrice: number | null, opts?: { release?: boolean }): {
  phase: DepthPhase; book: DepthBook | null; notice: string | null; cols: ReadonlyArray<DepthCol>;
} {
  const [phase, setPhase] = useState<DepthPhase>('idle');
  const [book, setBook] = useState<DepthBook | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [cols, setCols] = useState<ReadonlyArray<DepthCol>>(NO_COLS);
  const refPriceRef = useRef<number | null>(refPrice);
  refPriceRef.current = refPrice;                        // read at subscribe time ONLY — never an effect dependency
  const release = DEPTH_RELEASE_ON && opts?.release === true;

  useEffect(() => {
    setBook(null);
    setNotice(null);
    setCols(NO_COLS);
    if (!sym) { setPhase('idle'); return undefined; }
    const symbol: string = sym;
    setPhase('opening');

    let alive = true;                                    // the run token: false = retired
    let es: EventSource | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let watchdog: ReturnType<typeof setInterval> | null = null;
    let retries = 0;                                     // consecutive failed runs; 0 again on the first `book` event
    let lastHeard = 0;
    let store: ReadonlyArray<DepthCol> = NO_COLS;
    let storeStep = DEPTH_STORE_STEP_S;
    let histBusy = false;
    let histMark: number | null = null;                  // the col_seq known when the last history GET was sent
    let lastColSeq: number | null = null;
    let lastResub = -Infinity;
    let subscribed = false;                              // a subscribe was answered: there is a slot to free
    const ctrls = new Set<AbortController>();

    const req = async (path: string, init?: RequestInit): Promise<Response | null> => {
      const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
      if (ctrl) ctrls.add(ctrl);
      try {
        return await fetch(`${API}${path}`, { credentials: 'include', cache: 'no-store', ...init, signal: ctrl?.signal });
      } catch {
        return null;
      } finally {
        if (ctrl) ctrls.delete(ctrl);
      }
    };
    const json = async (r: Response): Promise<unknown> => { try { return await r.json(); } catch { return null; } };
    const subscribeInit = (): RequestInit => {
      const p = refPriceRef.current;
      return {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ref_price: typeof p === 'number' && Number.isFinite(p) ? p : null,
          ...(release ? { opener: DEPTH_OPENER_SHARED } : {}),
        }),
      };
    };

    const closeStream = () => {
      if (es) { es.close(); es = null; }
      if (watchdog != null) { clearInterval(watchdog); watchdog = null; }
    };
    const forbid = () => {
      alive = false;
      subscribed = false;
      closeStream();
      if (retryTimer != null) { clearTimeout(retryTimer); retryTimer = null; }
      setBook(null);
      setPhase('forbidden');
    };
    const fail = () => {
      if (!alive) return;
      closeStream();
      setBook(null);                                     // a frozen ladder must never look live
      if (retries >= DEPTH_RETRY_DELAYS_MS.length) { setPhase('gaveUp'); return; }
      setPhase('failed');
      const wait = DEPTH_RETRY_DELAYS_MS[retries];
      retries += 1;
      retryTimer = setTimeout(() => { retryTimer = null; void run(); }, wait);
    };

    const history = async () => {
      if (histBusy || !alive) return;
      histBusy = true;
      histMark = lastColSeq;
      const r = await req(depthHistoryPath(symbol, depthHistorySince(store), storeStep));
      if (!alive) return;
      histBusy = false;
      if (!r || !r.ok) return;                           // not fatal: the ladder still works, the next refresh tries again
      const h = parseDepthHistory(await json(r));
      if (!alive) return;
      storeStep = h.step;
      const next = depthUpsertCols(store, h.cols);
      if (next !== store) { store = next; setCols(next); }
    };

    const resubscribe = async () => {
      const r = await req(depthSubscribePath(symbol), subscribeInit());
      if (!alive || !r) return;
      if (r.status === 404) { forbid(); return; }
      if (!r.ok) return;
      const s = parseDepthSubscribe(await json(r));
      if (alive && s) setNotice(s.notice);
    };

    const onBook = (ev: MessageEvent) => {
      if (!alive) return;
      lastHeard = Date.now();
      let raw: unknown = null;
      try { raw = JSON.parse(String(ev.data)); } catch { return; }
      const b = parseDepthBook(raw);
      if (!b) return;
      retries = 0;
      setBook(b);
      setPhase('live');
      if (b.state === 'not_subscribed' && Date.now() - lastResub >= DEPTH_RESUB_MS) {
        lastResub = Date.now();
        void resubscribe();                              // the stream stays open
      }
      const cs = b.col_seq;
      lastColSeq = cs;
      if (histMark === null) { histMark = cs; return; }
      if (!histBusy && (cs - histMark >= storeStep || cs < histMark)) void history();
    };

    const openStream = () => {
      if (typeof EventSource === 'undefined') { void oneBook(); return; }
      const mine = new EventSource(API + depthStreamPath(symbol));
      es = mine;
      lastHeard = Date.now();
      mine.addEventListener('book', onBook as EventListener);
      mine.addEventListener(DEPTH_HB_EVENT, () => { if (alive && es === mine) lastHeard = Date.now(); });
      mine.onerror = () => {
        if (!alive || es !== mine) return;
        if (mine.readyState === ES_CLOSED) { fail(); return; }
        setPhase('reconnecting');
        setBook(null);
      };
      watchdog = setInterval(() => {
        if (alive && es === mine && Date.now() - lastHeard > DEPTH_STALL_MS) fail();
      }, DEPTH_STALL_CHECK_MS);
    };

    const oneBook = async () => {
      const r = await req(depthBookPath(symbol));
      if (!alive) return;
      if (r && r.status === 404) { forbid(); return; }
      if (!r || !r.ok) { fail(); return; }
      const b = parseDepthBook(await json(r));
      if (!alive) return;
      if (!b) { fail(); return; }
      retries = 0;
      setBook(b);
      setPhase('live');
    };

    async function run() {
      if (!alive) return;
      const r = await req(depthSubscribePath(symbol), subscribeInit());
      if (!alive) return;
      if (r && r.status === 404) { forbid(); return; }
      if (!r || !r.ok) { fail(); return; }
      const s = parseDepthSubscribe(await json(r));
      if (!alive) return;
      if (!s) { fail(); return; }
      subscribed = true;
      setNotice(s.notice);
      setBook(s.book);
      setPhase('opening');
      lastColSeq = s.book ? s.book.col_seq : null;
      void history();
      openStream();
    }

    void run();
    return () => {
      alive = false;
      closeStream();
      if (retryTimer != null) { clearTimeout(retryTimer); retryTimer = null; }
      ctrls.forEach((c) => c.abort());
      ctrls.clear();
      if (release && subscribed) {                       // not in `ctrls`: it must outlive this view
        void fetch(`${API}${depthReleasePath(symbol)}`, { method: 'POST', credentials: 'include', cache: 'no-store', keepalive: true })
          .catch(() => { /* the service's own turnover frees the slot */ });
      }
    };
  }, [sym, release]);

  return { phase, book, notice, cols };
}
