/* Antonacci tab — the page's one read (spec antonacci 2026-12-24 §3, WP-J).
 *
 *   useAntonacci({ industryFilter })   GET /sepa/antonacci. A failed request, a non-2xx status, a served error or a reply
 *                                      of the wrong shape is `error` (with the reason), never an empty board.
 *                                      `{"state":"off"}` is `off`. `industry_filter` rides the query only when on (the
 *                                      server's default is off).
 * A read. Nothing here writes, pushes or trades.
 */
import { useCallback, useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { ANTONACCI_PATH, parseAntonacci, type AntParsed } from '../lib/antonacci';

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
