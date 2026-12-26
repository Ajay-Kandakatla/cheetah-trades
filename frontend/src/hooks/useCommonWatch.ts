/* 👀 Common Watch: the page's one read (2026-12-26, common_watch build contract §6).
 *
 *   useCommonWatch(live)   GET /chart-maps/common-watch, one request at a time. `phase` is `loading` until the FIRST answer, then `on`
 *                          or `off` for good: off, owner only, a bad shape, a non-2xx, a network error or no answer inside
 *                          one card poll all read `off`, and the gate draws the old board. After an `on` answer a failed
 *                          read keeps what is on screen and sets `failed`. The next read waits the served `poll_sec`;
 *                          nothing is asked while the tab is hidden, while `live` is false, or after unmount.
 *
 * The clock: the answer's `server_now` plus the time since the REQUEST was sent (never since it landed), so a slow answer
 * makes a row run out early, never late. A 1 s timer re-reads the cards on that clock and redraws only when one has run
 * out, so a confirmed row stops saying so with no new answer. Reads only. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { CW_PATH, CW_TIMEOUT_MS, cwAsOf, cwExpiredKeys, parseCommonWatch, type CwData } from '../lib/commonWatch';

type Held = { data: CwData; sentAt: number };
export type CwRead = { phase: 'loading' | 'off'; data: null; failed: false } | { phase: 'on'; data: CwData; failed: boolean };

const nowOf = (h: Held): number => h.data.server_ms + Math.max(0, Date.now() - h.sentAt);

export function useCommonWatch(live: boolean): CwRead {
  const [phase, setPhase] = useState<'loading' | 'off' | 'on'>('loading');
  const [held, setHeld] = useState<Held | null>(null);
  const [failed, setFailed] = useState(false);
  const [, setGone] = useState('');
  const first = useRef(true);          // the first answer is always asked for; later ones only while `live`
  const heldRef = useRef<Held | null>(null);

  const wanted = phase === 'loading' || (phase === 'on' && live);
  useEffect(() => {
    if (!wanted) return undefined;
    let alive = true;
    let ctl: AbortController | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const hidden = () => typeof document !== 'undefined' && document.hidden;
    const next = () => { if (alive && !hidden()) timer = setTimeout(go, heldRef.current?.data.poll_ms ?? CW_TIMEOUT_MS); };
    const go = () => {
      timer = null;
      const mine = new AbortController();
      ctl = mine;
      const sentAt = Date.now();
      const kill = setTimeout(() => mine.abort(), CW_TIMEOUT_MS);
      const gone = new Promise<never>((_, no) => { mine.signal.addEventListener('abort', () => no(new Error('no answer'))); });
      Promise.race([
        fetch(`${API}${CW_PATH}`, { credentials: 'include', cache: 'no-store', signal: mine.signal })
          .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)))),
        gone,
      ])
        .then((raw: unknown) => parseCommonWatch(raw), () => null)
        .then((d) => {
          clearTimeout(kill);
          if (!alive || ctl !== mine) return;
          ctl = null;
          if (d) {
            const was = heldRef.current?.data;
            /* the same snapshot keeps the same rows, so no card or chart is drawn again */
            const same = was && d.snapshot_id != null && was.snapshot_id === d.snapshot_id;
            const h = { data: same ? { ...d, blocks: was.blocks } : d, sentAt };
            heldRef.current = h;
            setHeld(h);
            setFailed(false);
            setPhase('on');
          } else if (first.current) setPhase('off');
          else setFailed(true);
          first.current = false;
          if (heldRef.current) next();
        });
    };
    const onVis = () => {
      if (hidden()) { if (timer) clearTimeout(timer); timer = null; } else if (!timer && !ctl) go();
    };
    document.addEventListener('visibilitychange', onVis);
    /* coming back from the old board (`?view=gg`): an answer younger than one poll is not asked for again */
    const h = heldRef.current;
    if (h && Date.now() - h.sentAt < h.data.poll_ms) next(); else if (first.current || !hidden()) go();
    return () => {
      alive = false;
      document.removeEventListener('visibilitychange', onVis);
      if (timer) clearTimeout(timer);
      ctl?.abort();
    };
  }, [wanted]);

  useEffect(() => {
    if (!held || !live) return undefined;
    const t = setInterval(() => setGone(cwExpiredKeys(held.data, nowOf(held))), 1000);
    return () => clearInterval(t);
  }, [held, live]);

  const keys = held ? cwExpiredKeys(held.data, nowOf(held)) : '';
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const data = useMemo(() => (held ? cwAsOf(held.data, nowOf(held)) : null), [held, keys]);
  if (phase === 'on' && data) return { phase, data, failed };
  return { phase: phase === 'off' ? 'off' : 'loading', data: null, failed: false };
}
