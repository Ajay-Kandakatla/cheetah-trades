/* ⇄ TV-style chart — the bars of one (symbol, frame) (2026-12-06, spec tvchart rev 2 §3.5, package fe-chart).
 *
 * Ajay 2026-12-06: "Can you actually use Traderview charts please. Give me a toggle for traderview.. I will add the
 * indicators manually. but I want you to hook up our massive data in to trader view."
 *
 * Transport only — every rule is the lib's (lib/tvcBars.ts):
 *   - a LIVE read carries the first view only; ONE timer of the served `refresh_sec` re-reads it (> 0 on every live
 *     answer: 60 s while a session is open, the seconds to the next open while closed), only while enabled AND the
 *     page is visible; back to visible after longer than that → one read at once;
 *   - a live answer is spliced onto what is held (`tvcMergeLive`): a 'basis' reset (a split moved every price) drops the
 *     scroll-back and says so; a 'gap' reset drops it with NO words;
 *   - history = `loadMore()` (his scroll, through the chart) and, when `warm`, ONE page right after the first live answer;
 *   - every GET goes through `tvcQueue`, aborted on unmount / symbol / frame change, newest wins.
 * Display only — nothing here rings, gates, sorts or adds a name. UNMEASURED. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { GGRC_BUSY_TRIES } from '../lib/ggRunChart';
import {
  TVC_CLIENT_CACHE_MAX, TVC_MAX_BARS, TVC_WORDS,
  parseTvc, tvcMergeLive, tvcMergePage, tvcPath, tvcQueue,
  type TvcBar, type TvcPayload, type TvcTf,
} from '../lib/tvcBars';
import { tvcDeny } from '../lib/tvcStore';

export type TvcBarsState = {
  phase: 'idle' | 'loading' | 'ok' | 'text'; p: TvcPayload | null; bars: TvcBar[]; text: string | null;
  canRetry: boolean; loadingMore: boolean; notice: string | null; added: number;
};

/** setTimeout's own ceiling (a signed 32-bit millisecond count). */
const TIMER_MAX_MS = 2 ** 31 - 1;

const IDLE: TvcBarsState = {
  phase: 'idle', p: null, bars: [], text: null, canRetry: false, loadingMore: false, notice: null, added: 0,
};

/* ── module LRU: the last `ok` state per (symbol, frame), so a re-mounted card draws at once, then refreshes ──
 * `paged` = the warm page of this (symbol, frame) was already asked, so a re-mount (the card scrolled back into the
 * window) or a frame flip back does NOT ask another — ONE warm page per (symbol, frame), not per mount (§3.5, §5.5).
 * REFIX 2026-12-07: the mark is taken back when the page that set it is ABORTED in flight (unmount / frame flip /
 * symbol change) — §3.5 says "no page was LOADED yet"; an aborted ask loaded nothing, so the next mount (or the return
 * to that frame) asks it once. An answer, a refused answer or a real failure keeps the mark (no loop). */
type Held = { p: TvcPayload; bars: TvcBar[]; more: boolean; paged: boolean };
const LRU = new Map<string, Held>();
const keyOf = (symbol: string, tf: TvcTf) => `${symbol.toUpperCase()}|${tf}`;
function lruGet(k: string): Held | null {
  const v = LRU.get(k);
  if (!v) return null;
  LRU.delete(k);
  LRU.set(k, v);
  return v;
}
function lruPut(k: string, v: Held): void {
  LRU.delete(k);
  LRU.set(k, v);
  while (LRU.size > TVC_CLIENT_CACHE_MAX) {
    const first = LRU.keys().next().value as string | undefined;
    if (first === undefined) break;
    LRU.delete(first);
  }
}
function lruMarkPaged(k: string, on = true): void {
  const v = LRU.get(k);
  if (v) v.paged = on;
}
/** Tests only. */
export function resetTvcBarsCacheForTests(): void { LRU.clear(); }

const visible = () => typeof document === 'undefined' || document.visibilityState === 'visible';

function fetchTvc(path: string, signal: AbortSignal): Promise<TvcPayload | null> {
  return tvcQueue(() => fetch(`${API}${path}`, { credentials: 'include', cache: 'no-store', signal })
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
    .then((j: unknown) => parseTvc(j)));
}

/** 2026-12-18 (spec big winners §3.7): `opts.poll === false` → the first read (+ a busy retry, the warm page, his
 *  scroll-back) as today, but no timed re-read: neither `keepPolling` nor the visibility return arms anything.
 *  Absent → unchanged. */
export function useTvcBars(symbol: string, tf: TvcTf, enabled: boolean, warm?: boolean, opts?: { poll?: boolean }):
  TvcBarsState & { loadMore: () => void; reload: () => void } {
  const key = keyOf(symbol, tf);
  const [st, setSt] = useState<TvcBarsState>(() => {
    const h = enabled ? lruGet(key) : null;
    return h ? { ...IDLE, phase: 'ok', p: { ...h.p, has_more: h.more }, bars: h.bars } : IDLE;
  });

  /* Everything the async paths read lives in refs (one key's lifetime = one effect run). */
  const stRef = useRef(st);
  const put = useCallback((next: TvcBarsState) => { stRef.current = next; setSt(next); }, []);
  const ctrlRef = useRef<AbortController | null>(null);
  const seqRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const triesRef = useRef(0);
  const lastAtRef = useRef(0);
  const refreshMsRef = useRef(0);
  const moreRef = useRef(false);
  const pageAskedRef = useRef(false);
  const inFlightPageRef = useRef(false);
  const pageSetMarkRef = useRef(false);   // the page in flight is the one that set this (symbol, frame)'s `paged` mark
  const warmRef = useRef(!!warm);
  warmRef.current = !!warm;
  const pollRef = useRef(opts?.poll !== false);
  pollRef.current = opts?.poll !== false;
  const liveRef = useRef<(() => void) | null>(null);
  const pageRef = useRef<(() => void) | null>(null);

  const clearTimer = () => {
    if (timerRef.current) { clearTimeout(timerRef.current); timerRef.current = null; }
  };

  useEffect(() => {
    if (!enabled) {
      put(IDLE);
      return undefined;
    }
    const my = ++seqRef.current;
    const ctrl = new AbortController();
    ctrlRef.current = ctrl;
    const mine = () => my === seqRef.current && !ctrl.signal.aborted;
    triesRef.current = 0;
    inFlightPageRef.current = false;
    pageSetMarkRef.current = false;
    refreshMsRef.current = 0;
    lastAtRef.current = 0;

    const held = lruGet(key);
    pageAskedRef.current = held ? held.paged : false;   // the warm page is ONE per (symbol, frame), not per mount
    moreRef.current = held ? held.more : false;
    put(held
      ? { ...IDLE, phase: 'ok', p: { ...held.p, has_more: held.more }, bars: held.bars }
      : { ...IDLE, phase: 'loading' });

    const okOnScreen = () => stRef.current.phase === 'ok' && stRef.current.bars.length > 0;

    const arm = (ms: number) => {
      clearTimer();
      if (!(ms > 0)) return;
      timerRef.current = setTimeout(() => {
        timerRef.current = null;
        if (!mine()) return;
        if (visible()) read();                       // hidden: the visibility listener reads on return
      }, Math.min(ms, TIMER_MAX_MS));
    };

    const keepPolling = () => arm(refreshMsRef.current);

    const page = () => {
      const cur = stRef.current;
      if (!mine() || inFlightPageRef.current || cur.phase !== 'ok' || !cur.bars.length) return;
      if (!moreRef.current || cur.bars.length >= TVC_MAX_BARS) return;
      inFlightPageRef.current = true;
      pageSetMarkRef.current = !pageAskedRef.current;
      pageAskedRef.current = true;
      lruMarkPaged(key);                               // asked counts, even if the answer fails or is refused —
                                                       // NOT if it is aborted before any answer (the cleanup below)
      put({ ...cur, loadingMore: true });
      fetchTvc(tvcPath(symbol, tf, cur.bars[0].t), ctrl.signal)
        .then((pg) => {
          if (!mine()) return;
          inFlightPageRef.current = false;
          const now = stRef.current;
          if (!pg || pg.state !== 'ok') { put({ ...now, loadingMore: false }); return; }
          const m = tvcMergePage(now.bars, pg.bars);
          if (m.rejected) {
            put({ ...now, loadingMore: false, notice: TVC_WORDS.historyWait, added: 0 });
            return;
          }
          moreRef.current = pg.has_more && m.bars.length < TVC_MAX_BARS;
          const p = now.p ? { ...now.p, has_more: moreRef.current } : now.p;
          put({
            ...now, p, bars: m.bars, loadingMore: false, added: m.added,
            notice: moreRef.current ? null : TVC_WORDS.historyEnd,
          });
          if (p) lruPut(key, { p, bars: m.bars, more: moreRef.current, paged: true });
        })
        .catch(() => {
          if (!mine()) return;
          inFlightPageRef.current = false;
          put({ ...stRef.current, loadingMore: false });
        });
    };

    const read = () => {
      clearTimer();
      lastAtRef.current = Date.now();
      fetchTvc(tvcPath(symbol, tf), ctrl.signal)
        .then((p) => {
          if (!mine()) return;
          if (!p) throw new Error('unparsed');
          if (p.state === 'busy') {
            triesRef.current += 1;
            const ms = p.retry_sec != null && p.retry_sec > 0 ? p.retry_sec * 1000 : null;
            if (ms !== null && triesRef.current < GGRC_BUSY_TRIES) {
              if (!okOnScreen()) put({ ...IDLE, phase: 'loading', text: p.text });
              arm(ms);
              return;
            }
            triesRef.current = 0;
            if (okOnScreen()) { keepPolling(); return; }
            put({ ...IDLE, phase: 'text', text: p.text ?? TVC_WORDS.failed, canRetry: true });
            return;
          }
          triesRef.current = 0;
          if (p.state === 'owner_only') {
            tvcDeny();
            put({ ...IDLE, phase: 'text', text: p.text });
            return;
          }
          if (p.state === 'error') {
            if (okOnScreen()) { keepPolling(); return; }   // a failed RE-read keeps the chart
            put({ ...IDLE, phase: 'text', text: p.text ?? TVC_WORDS.failed, canRetry: true });
            return;
          }
          if (p.state !== 'ok') {                          // off / bad_symbol / empty → the served words, no poll
            put({ ...IDLE, phase: 'text', text: p.text });
            return;
          }
          const cur = stRef.current;
          let bars = p.bars;
          let notice = cur.notice;
          if (cur.phase === 'ok' && cur.bars.length) {
            const m = tvcMergeLive(cur.bars, p.bars);
            bars = m.bars;
            if (m.reset) {
              moreRef.current = p.has_more;   // the warm page stays the ONE of this (symbol, frame); his scroll loads more
              notice = m.why === 'basis' ? TVC_WORDS.oldBasis : null;
            }
          } else {
            moreRef.current = p.has_more;
          }
          const shown = { ...p, has_more: moreRef.current };
          put({ ...IDLE, phase: 'ok', p: shown, bars, notice, added: 0 });
          lruPut(key, { p: shown, bars, more: moreRef.current, paged: pageAskedRef.current });
          refreshMsRef.current = pollRef.current && p.refresh_sec > 0 ? p.refresh_sec * 1000 : 0;   // no poll → 0 arms nothing
          keepPolling();
          if (warmRef.current && !pageAskedRef.current) page();
        })
        .catch(() => {
          if (!mine()) return;
          triesRef.current = 0;
          if (okOnScreen()) { keepPolling(); return; }
          put({ ...IDLE, phase: 'text', text: TVC_WORDS.failed, canRetry: true });
        });
    };

    liveRef.current = read;
    pageRef.current = page;

    const onVis = () => {
      if (!mine()) return;
      if (!visible()) { clearTimer(); return; }        // the poll runs only while the page is visible
      if (lastAtRef.current === 0) { read(); return; } // hidden at mount: the first read happens on return
      const ms = refreshMsRef.current;
      if (!(ms > 0)) return;
      const left = ms - (Date.now() - lastAtRef.current);
      if (left <= 0) read();                           // back after longer than the served wait → one read at once
      else arm(left);
    };
    document.addEventListener('visibilitychange', onVis);

    if (visible()) read();

    return () => {
      document.removeEventListener('visibilitychange', onVis);
      clearTimer();
      if (inFlightPageRef.current && pageSetMarkRef.current) lruMarkPaged(key, false);   // aborted = never loaded
      inFlightPageRef.current = false;
      ctrl.abort();
      liveRef.current = null;
      pageRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled]);

  /* `warm` turning true later, with no page asked yet for this (symbol, frame) → ONE page. */
  useEffect(() => {
    if (warm && enabled && !pageAskedRef.current && stRef.current.phase === 'ok') pageRef.current?.();
  }, [warm, enabled]);

  const loadMore = useCallback(() => { pageRef.current?.(); }, []);
  const reload = useCallback(() => {
    triesRef.current = 0;
    if (stRef.current.phase !== 'ok') put({ ...IDLE, phase: 'loading' });
    liveRef.current?.();
  }, [put]);

  return { ...st, loadMore, reload };
}
