/* Antonacci tab — the page's one read (spec antonacci 2026-12-24 §3, WP-J).
 *
 *   useAntonacci({ industryFilter })   GET /sepa/antonacci. A failed request, a non-2xx status, a served error or a reply
 *                                      of the wrong shape is `error` (with the reason), never an empty board.
 *                                      `{"state":"off"}` is `off`. `industry_filter` rides the query only when on (the
 *                                      server's default is off).
 *   useAntTiming(symbol, enabled, { industryFilter })   P5 2026-12-25: GET /sepa/antonacci/timing/{symbol}, a swing card's "Timing
 *                                      (5-min)" tab. Asks NOTHING until `enabled` (the tab is open); asks once per
 *                                      symbol while it stays open. Same failure rule: a failed read is `error`.
 *                                      `industryFilter` = the board's, so a card shown with it on finds its own timing.
 *   useAntFund(symbol, enabled)        2026-12-25: GET /sepa/antonacci/fund/{symbol}, one fund's daily chart from the
 *                                      display-only "Trending funds" list. Asks NOTHING until its row is open.
 * A read. Nothing here writes, pushes or trades.
 */
import { useCallback, useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import {
  ANTONACCI_PATH, antonacciFundPath, antonacciTimingPath, parseAntFund, parseAntTiming, parseAntonacci, type AntFundParsed,
  type AntParsed, type AntTimingParsed,
} from '../lib/antonacci';

export type AntState = AntParsed & { reload: () => void };

export function antonacciUrl(opts?: { industryFilter?: boolean }): string {
  return `${API}${ANTONACCI_PATH}${opts?.industryFilter ? '?industry_filter=true' : ''}`;
}

export function useAntonacci(opts?: { industryFilter?: boolean }): AntState {
  const [st, setSt] = useState<AntParsed>({ phase: 'loading', reply: null, reason: null });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const url = antonacciUrl(opts);

  useEffect(() => {
    const ctl = new AbortController();
    let alive = true;
    setSt({ phase: 'loading', reply: null, reason: null });
    fetch(url, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((raw: unknown) => { if (alive) setSt(parseAntonacci(raw)); })
      .catch((e: unknown) => {
        if (!alive || ctl.signal.aborted) return;
        setSt({ phase: 'error', reply: null, reason: e instanceof Error ? e.message : 'the read failed' });
      });
    return () => { alive = false; ctl.abort(); };
  }, [url, tick]);

  return { ...st, reload };
}

export function antonacciTimingUrl(symbol: string, opts?: { industryFilter?: boolean }): string {
  return `${API}${antonacciTimingPath(symbol, opts)}`;
}

export function useAntTiming(symbol: string, enabled: boolean, opts?: { industryFilter?: boolean }): AntTimingParsed & { reload: () => void } {
  const [st, setSt] = useState<AntTimingParsed>({ phase: 'idle', reply: null, text: null });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const url = antonacciTimingUrl(symbol, opts);

  useEffect(() => {
    if (!enabled) return undefined;
    const ctl = new AbortController();
    let alive = true;
    setSt({ phase: 'loading', reply: null, text: null });
    fetch(url, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((raw: unknown) => { if (alive) setSt(parseAntTiming(raw)); })
      .catch((e: unknown) => {
        if (!alive || ctl.signal.aborted) return;
        setSt({ phase: 'error', reply: null, text: e instanceof Error ? e.message : 'the read failed' });
      });
    return () => { alive = false; ctl.abort(); };
  }, [url, enabled, tick]);

  return { ...st, reload };
}

export function useAntFund(symbol: string, enabled: boolean): AntFundParsed & { reload: () => void } {
  const [st, setSt] = useState<AntFundParsed>({ phase: 'idle', chart: null, text: null });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const url = `${API}${antonacciFundPath(symbol)}`;

  useEffect(() => {
    if (!enabled) return undefined;
    const ctl = new AbortController();
    let alive = true;
    setSt({ phase: 'loading', chart: null, text: null });
    fetch(url, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((raw: unknown) => { if (alive) setSt(parseAntFund(raw)); })
      .catch((e: unknown) => {
        if (!alive || ctl.signal.aborted) return;
        setSt({ phase: 'error', chart: null, text: e instanceof Error ? e.message : 'the read failed' });
      });
    return () => { alive = false; ctl.abort(); };
  }, [url, enabled, tick]);

  return { ...st, reload };
}
