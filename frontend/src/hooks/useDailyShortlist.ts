/* Daily Shortlist: its one read (2026-12-30). GET once on mount, once more when the page is shown again or focused, never on a
 * timer. One request at a time; no answer inside CW_TIMEOUT_MS is a failed one. 401, 404 and `off` = `hidden`: a page without the
 * backend, or for anyone but the owner, draws nothing. A failed read keeps the last answer and sets `failed`. GET only. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { CW_TIMEOUT_MS } from '../lib/commonWatch';
import { DS_PATH, parseDs, type DsShown } from '../lib/dailyShortlist';

export type DsPhase = 'loading' | 'ok' | 'failed' | 'hidden';
/** `pick(id)` shows one stored report, `pick(null)` the latest. */
export type DsRead = { phase: DsPhase; data: DsShown | null; pick: (id: string | null) => void };

export function useDailyShortlist(): DsRead {
  const [st, setSt] = useState<{ phase: DsPhase; data: DsShown | null }>({ phase: 'loading', data: null });
  const want = useRef<string | null>(null);
  const busy = useRef<AbortController | null>(null);

  const read = useCallback(() => {
    busy.current?.abort();
    const mine = new AbortController();
    busy.current = mine;
    const query = want.current == null ? '' : `?report=${encodeURIComponent(want.current)}`;
    const kill = setTimeout(() => mine.abort(), CW_TIMEOUT_MS);
    const gone = new Promise<never>((_, no) => { mine.signal.addEventListener('abort', () => no(new Error('no answer'))); });
    const ask = async (): Promise<DsShown | 'hidden'> => {
      const r = await fetch(`${API}${DS_PATH}${query}`, { credentials: 'include', cache: 'no-store', signal: mine.signal });
      if (r.status === 401 || r.status === 404) return 'hidden';
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const d = parseDs(await r.json());
      if (d?.state === 'off') return 'hidden';
      if (!d || d.state === 'error') throw new Error('not an answer');
      return d;
    };
    Promise.race([ask(), gone])
      .then((got) => got, () => null)
      .then((got) => {
        clearTimeout(kill);
        if (busy.current !== mine) return;                        // a later read, or the page is gone
        busy.current = null;
        if (got === 'hidden') setSt({ phase: 'hidden', data: null });
        else if (got) setSt({ phase: 'ok', data: got });
        else setSt((was) => ({ phase: 'failed', data: was.data }));
      });
  }, []);

  const pick = useCallback((id: string | null) => { want.current = id; read(); }, [read]);

  useEffect(() => {
    /* coming back fires both events: the second finds the first one's read still running */
    const again = () => { if (!document.hidden && !busy.current) read(); };
    read();
    document.addEventListener('visibilitychange', again);
    window.addEventListener('focus', again);
    return () => {
      document.removeEventListener('visibilitychange', again);
      window.removeEventListener('focus', again);
      const last = busy.current;
      busy.current = null;
      last?.abort();
    };
  }, [read]);

  return { ...st, pick };
}
