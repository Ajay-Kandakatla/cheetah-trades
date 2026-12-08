/* 🚦 QQQ flow — the read's poll and the ledger's lazy GET (2026-12-07, spec qqqflow rev 2 §3.8 [C3], WP fe-chip).
 *
 * `useQqqFlow(enabled)`: one GET on mount; the NEXT GET is armed after EACH response from THAT response's `refresh_s`
 * (a setTimeout chain, never a fixed setInterval) — the server aims it just after the next pass is due, so the poll is
 * never phase-locked to whenever the tab loaded. A missing / non-positive `refresh_s` → QQQ_FLOW_REFRESH_FALLBACK_S.
 * Paused while the page is hidden (the due GET runs when it is shown again); aborted on unmount. `enabled === false`
 * → NO request at all. 401 / 403 / 404 → null and the chain stops (not the owner); a network error, another non-2xx
 * or `ok !== true` → null and the chain re-arms at the fallback.
 *
 * `useQqqFlowLedger(open)`: GETs the ledger only while the panel is open (one GET per opening). */
import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import {
  QQQ_FLOW_LEDGER_PATH, QQQ_FLOW_READ_PATH, QQQ_FLOW_REFRESH_FALLBACK_S, type QqqFlowLedger, type QqqFlowRead,
} from '../lib/qqqFlow';

const INIT: RequestInit = { credentials: 'include', cache: 'no-store' };
const STOP_STATUSES = new Set([401, 403, 404]);

/** Seconds until the next GET: the served `refresh_s` when it is a positive finite number, else the fallback. */
export function qqqFlowNextSec(refreshS: unknown): number {
  return typeof refreshS === 'number' && Number.isFinite(refreshS) && refreshS > 0 ? refreshS : QQQ_FLOW_REFRESH_FALLBACK_S;
}

function pageHidden(): boolean {
  return typeof document !== 'undefined' && document.hidden === true;
}

export function useQqqFlow(enabled: boolean): QqqFlowRead | null {
  const [data, setData] = useState<QqqFlowRead | null>(null);

  useEffect(() => {
    if (!enabled) { setData(null); return; }
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let inFlight = false;
    let due = false;                 // a GET came due while the page was hidden
    const ctl = new AbortController();

    const arm = (sec: number) => {
      if (!alive) return;
      timer = setTimeout(() => { timer = null; tick(); }, sec * 1000);
    };

    const tick = () => {
      if (!alive) return;
      if (pageHidden()) { due = true; return; }
      due = false;
      inFlight = true;
      fetch(`${API}${QQQ_FLOW_READ_PATH}`, { ...INIT, signal: ctl.signal })
        .then(async (r) => {
          if (!alive) return;
          if (!r.ok) {
            setData(null);
            if (!STOP_STATUSES.has(r.status)) arm(QQQ_FLOW_REFRESH_FALLBACK_S);
            return;
          }
          const j = (await r.json()) as QqqFlowRead | null;
          if (!alive) return;
          const good = !!j && j.ok === true && !!j.chip && typeof j.chip.text === 'string';
          setData(good ? j : null);
          arm(qqqFlowNextSec(good ? j!.refresh_s : null));
        })
        .catch(() => {
          if (!alive) return;
          setData(null);
          arm(QQQ_FLOW_REFRESH_FALLBACK_S);
        })
        .finally(() => { inFlight = false; });
    };

    const onVisible = () => {
      if (!pageHidden() && due && !inFlight && timer === null) tick();
    };

    document.addEventListener('visibilitychange', onVisible);
    tick();
    return () => {
      alive = false;
      if (timer !== null) clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
      ctl.abort();
    };
  }, [enabled]);

  return data;
}

export function useQqqFlowLedger(open: boolean): QqqFlowLedger | null {
  const [data, setData] = useState<QqqFlowLedger | null>(null);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    const ctl = new AbortController();
    fetch(`${API}${QQQ_FLOW_LEDGER_PATH}`, { ...INIT, signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((j: QqqFlowLedger | null) => {
        if (alive) setData(j && j.ok === true && Array.isArray(j.lines) ? j : null);
      })
      .catch(() => { if (alive) setData(null); });
    return () => { alive = false; ctl.abort(); };
  }, [open]);

  return open ? data : null;
}
