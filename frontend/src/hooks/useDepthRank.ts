/* 🧱 useDepthRank — the 🧱 Order Flow tab's ONE request: POST /orderflow/depth/rank (2026-12-07, orderflow-tab spec rev 2
 * §3.5, WP-C rank-fe).
 *
 * Ajay 2026-12-07: "create a new tab for order flow for strategy to pick stock give me the top list of 5 based on most
 * monstrous order book". His calls: Q4 the 👀 Watch names only · Q7 sample ONLY while the tab is open (the lease).
 * 🔴 OUTSIDE Gajjala's playbook, UNMEASURED, READ-ONLY (the POST carries names and an order key, never an order).
 *
 * OWNER ONLY: nothing is sent unless `owner` is true (a loading or non-owner user sends nothing). An empty Watch sends
 * nothing. Each POST renews the service's lease (RANK_LEASE_TTL_S); the next one goes after rankPollMs (the served
 * poll_ms, never above CARD_LIVE_MS = half the lease). Hidden page → the timer stops (the lease lapses within its TTL);
 * visible again → one POST at once. Unmount → nothing more is sent. 401 / 403 / 404 → `forbidden`, nothing more ever.
 * The `by` sent is the caller's pick, else the SERVED `by` of the last answer, else null — no key is typed here (his Q3
 * default lives on the service). A late answer of a retired run prints nothing (the run token). */
import { useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { CARD_LIVE_MS } from '../lib/cardLive';
import { DEPTH_RANK_PATH, parseDepthRank, rankPollMs, type DepthRank } from '../lib/depthRank';

export type DepthRankPhase = 'idle' | 'loading' | 'ok' | 'failed' | 'forbidden';

export function useDepthRank(symbols: ReadonlyArray<string>, owner: boolean, by: string | null): {
  phase: DepthRankPhase; rank: DepthRank | null;
} {
  const [phase, setPhase] = useState<DepthRankPhase>('idle');
  const [rank, setRank] = useState<DepthRank | null>(null);
  const servedBy = useRef<string | null>(null);
  const forbidden = useRef(false);
  const key = symbols.join(',');

  useEffect(() => {
    if (!owner) { setRank(null); setPhase('idle'); return undefined; }
    if (forbidden.current) { setPhase('forbidden'); return undefined; }
    const syms = key ? key.split(',') : [];
    if (!syms.length) { setPhase('idle'); return undefined; }

    let alive = true;
    let busy = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const ctrls = new Set<AbortController>();
    const hidden = () => typeof document !== 'undefined' && document.hidden === true;
    const clear = () => { if (timer != null) { clearTimeout(timer); timer = null; } };
    const schedule = (ms: number) => {
      clear();
      if (!alive || hidden()) return;
      timer = setTimeout(() => { timer = null; void tick(); }, ms);
    };

    async function tick() {
      if (!alive || busy || hidden()) return;
      busy = true;
      setPhase((p) => (p === 'ok' || p === 'failed' ? p : 'loading'));
      const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
      if (ctrl) ctrls.add(ctrl);
      let r: Response | null = null;
      let body: unknown = null;
      try {
        r = await fetch(`${API}${DEPTH_RANK_PATH}`, {
          method: 'POST', credentials: 'include', cache: 'no-store', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ symbols: syms, by: by ?? servedBy.current ?? null }), signal: ctrl?.signal,
        });
        if (r.ok) { try { body = await r.json(); } catch { body = null; } }
      } catch {
        r = null;
      } finally {
        if (ctrl) ctrls.delete(ctrl);
        busy = false;
      }
      if (!alive) return;
      if (r && (r.status === 401 || r.status === 403 || r.status === 404)) {
        forbidden.current = true;
        clear();
        setRank(null);
        setPhase('forbidden');
        return;
      }
      const parsed = r && r.ok ? parseDepthRank(body) : null;
      if (!parsed) { setPhase('failed'); schedule(CARD_LIVE_MS); return; }   // the last good rank stays on screen
      servedBy.current = parsed.by;
      setRank(parsed);
      setPhase('ok');
      schedule(rankPollMs(parsed));
    }

    const onVis = () => {
      if (hidden()) { clear(); return; }
      if (timer == null && !busy) void tick();
    };
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onVis);
    void tick();
    return () => {
      alive = false;
      clear();
      ctrls.forEach((c) => c.abort());
      ctrls.clear();
      if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onVis);
    };
  }, [owner, key, by]);

  return { phase, rank };
}
