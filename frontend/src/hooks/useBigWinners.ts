/* 🏆 Big winners — the page's one read of GET /sepa/big-winners (2026-12-18, spec big winners rev 1 §3.8, WP-4).
 * One fetch per (all, year), aborted on unmount / a param change; no timer (the record moves once a night). The served
 * `state: "none"` is its own phase with the served words; a failed read or a payload that does not parse is `error`. */
import { useCallback, useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { BW_PATH, parseBigWinners, type BwPayload } from '../lib/bigWinners';

export type BwPhase = 'loading' | 'ok' | 'none' | 'error';
export type BwState = { phase: BwPhase; data: BwPayload | null; text: string | null; reload: () => void };

export function bwUrl(all: boolean, year?: number): string {
  const y = typeof year === 'number' && Number.isFinite(year) ? `&year=${Math.trunc(year)}` : '';
  return `${API}${BW_PATH}?all=${all ? 1 : 0}${y}`;
}

export function useBigWinners(all: boolean, year?: number): BwState {
  const [st, setSt] = useState<{ phase: BwPhase; data: BwPayload | null; text: string | null }>(
    { phase: 'loading', data: null, text: null });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    const ctl = new AbortController();
    let alive = true;
    setSt((s) => ({ phase: 'loading', data: s.data, text: null }));
    fetch(bwUrl(all, year), { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((raw: unknown) => {
        if (!alive) return;
        const o = raw && typeof raw === 'object' && !Array.isArray(raw) ? raw as Record<string, unknown> : null;
        const text = o && typeof o.text === 'string' ? o.text : null;
        if (o && o.state === 'none') { setSt({ phase: 'none', data: null, text }); return; }
        const data = parseBigWinners(raw);
        if (data) setSt({ phase: 'ok', data, text: null });
        else setSt({ phase: 'error', data: null, text });
      })
      .catch(() => {
        if (!alive || ctl.signal.aborted) return;
        setSt({ phase: 'error', data: null, text: null });
      });
    return () => { alive = false; ctl.abort(); };
  }, [all, year, tick]);

  return { ...st, reload };
}
