/* Daily Gainers: its two reads (2026-12-29). Each starts when its component mounts, so a closed section asks for nothing and a
 * section opened again reads the list again. One request at a time, dropped on unmount and after CW_TIMEOUT_MS. What is on
 * screen stays until a new answer lands; a failed read only sets `failed`. GET only. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { CW_TIMEOUT_MS } from '../lib/commonWatch';
import { DG_PATH, dgChartPath, parseDg, parseDgChart, type DgChartAnswer, type DgData } from '../lib/dailyGainers';

export type DgRead<T> = { data: T | null; at: number; loading: boolean; failed: boolean; reload: () => void };

function useDgRead<T>(path: string, parse: (v: unknown) => T | null): DgRead<T> {
  const [st, setSt] = useState<{ data: T | null; at: number; loading: boolean; failed: boolean }>({ data: null, at: 0, loading: true, failed: false });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  useEffect(() => {
    const ctl = new AbortController();
    let alive = true;
    const kill = setTimeout(() => ctl.abort(), CW_TIMEOUT_MS);
    setSt((p) => ({ ...p, loading: true }));
    fetch(`${API}${path}`, { credentials: 'include', cache: 'no-store', signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j: unknown) => {
        const data = parse(j);
        if (data == null) throw new Error('not an answer');
        if (alive) setSt({ data, at: Date.now(), loading: false, failed: false });
      })
      .catch(() => { if (alive) setSt((p) => ({ ...p, loading: false, failed: true })); })
      .finally(() => clearTimeout(kill));
    return () => { alive = false; clearTimeout(kill); ctl.abort(); };
  }, [path, parse, tick]);
  return { ...st, reload };
}

/** The longest wait setTimeout takes; a longer one is waited in steps. */
const TIMER_MAX = 2 ** 31 - 1;

/** The list, read again once when its session stops being the current one (`current_until`, on the server's clock). */
export function useDailyGainers(): DgRead<DgData> {
  const got = useDgRead(DG_PATH, parseDg);
  const { data, at, reload } = got;
  const done = useRef<number | null>(null);          // one more read per `current_until`, even when the answer keeps the same one
  useEffect(() => {
    if (!data || data.until_ms == null || data.server_ms == null || done.current === data.until_ms) return undefined;
    const end = at + (data.until_ms - data.server_ms);
    let timer: ReturnType<typeof setTimeout>;
    const wait = () => {
      const left = end - Date.now();
      if (left > 0) timer = setTimeout(wait, Math.min(left, TIMER_MAX));
      else { done.current = data.until_ms; reload(); }
    };
    wait();
    return () => clearTimeout(timer);
  }, [data, at, reload]);
  return got;
}

/** One name's charts, all frames in one answer. */
export function useDailyGainersChart(symbol: string): DgRead<DgChartAnswer> {
  const parse = useCallback((v: unknown) => parseDgChart(v, symbol), [symbol]);
  return useDgRead(dgChartPath(symbol), parse);
}
