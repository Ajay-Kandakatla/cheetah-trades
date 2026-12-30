/* ⤢ useExpandData — the stored reads of ONE open of the shared expanded view (2026-12-29, spec shared-expand rev 2 §4.2,
 * package E).
 *
 * On open: the daily tile (`live=0`) and the old 👀 board's stored tile (`symbols=`), together. Then, only if a minute frame
 * is still empty AND this api echoed `"live": false`, the stored 🚩 frames (`stored=1`). Each once; closing aborts them and a
 * late answer is dropped. No timer, no stream, no cache, and none of the three asks a price feed: `useCardChart`'s cache is
 * not used (its tile can hold today's unfinished bar) and `useLiveQuote` is not used (it registers the symbol on the feed). */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { todayEtKey } from '../lib/alertKinds';
import { API } from '../lib/apiBase';
import {
  EXPAND_LOADING, EXPAND_WATCH_READ, expandAlertDailyPath, expandDailyPath, expandDataOf, expandFramesPath, expandNeedsFrames, expandWatchPath,
  parseExpandDaily, parseExpandFrames, parseExpandWatch, type ExpandAnswer, type ExpandData, type ExpandState,
} from '../lib/expandData';

const FAILED = { at: 'failed' } as const;

/** `alert` (2026-12-30, spec alert_links §3.5): the same reads; the daily one also asks for the relative-volume block. */
export function useExpandData(symbol: string, alert = false): ExpandData {
  const [st, setSt] = useState<ExpandState>(EXPAND_LOADING);
  const [round, setRound] = useState(0);
  const retry = useCallback(() => setRound((n) => n + 1), []);

  useEffect(() => {
    const ctrl = new AbortController();
    /** null / undefined from `parse` = an answer that cannot be used. */
    const read = async <T,>(path: string, parse: (j: unknown) => T | undefined): Promise<ExpandAnswer<T>> => {
      try {
        const r = await fetch(`${API}${path}`, { credentials: 'include', cache: 'no-store', signal: ctrl.signal });
        if (!r.ok) return FAILED;
        const v = parse(await r.json());
        return v === undefined ? FAILED : { at: 'ok', v };
      } catch {
        return FAILED;
      }
    };
    const put = (part: Partial<ExpandState>) => { if (!ctrl.signal.aborted) setSt((s) => ({ ...s, ...part })); };

    setSt(EXPAND_LOADING);
    void (async () => {
      const dailyRead = read(alert ? expandAlertDailyPath(symbol) : expandDailyPath(symbol), (j) => parseExpandDaily(j, symbol, todayEtKey()) ?? undefined);
      const watchRead: Promise<ExpandState['watch']> = EXPAND_WATCH_READ
        ? read(expandWatchPath(symbol), (j) => parseExpandWatch(j, symbol)) : Promise.resolve(FAILED);
      void dailyRead.then((daily) => put({ daily }));
      void watchRead.then((watch) => put({ watch }));
      const [daily, watch] = await Promise.all([dailyRead, watchRead]);
      if (ctrl.signal.aborted || !expandNeedsFrames({ daily, watch })) return;
      put({ frames: await read(expandFramesPath(symbol), (j) => parseExpandFrames(j) ?? undefined) });
    })();
    return () => ctrl.abort();
  }, [symbol, round, alert]);

  return useMemo(() => expandDataOf(st, symbol, retry), [st, symbol, retry]);
}
