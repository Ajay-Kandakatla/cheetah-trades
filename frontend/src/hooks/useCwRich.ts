/* 👀 Watch List: one box's 5-min chart data (2026-12-29, watch_mine spec rev 2 §3.4). One hook over the two served answers: the
 * page's chart route, and the old board's stored tile (lib/cwWatchTiles batches those). `want` false asks nothing and keeps what
 * is held. A read that ends in a fault never takes a chart off the screen; `failed` says so. Reads only. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { CW_TIMEOUT_MS } from '../lib/commonWatch';
import { CW_RICH_FAULT, cwRichFromRoute, cwRichFromWatch, cwRichLoader, cwRichUrl, type CwRichData } from '../lib/cwRich';
import { useCwWatchTile } from '../lib/cwWatchTiles';

type Held = { id: string; data: CwRichData | null; loading: boolean; failed: boolean };
type Run = { key: string; ctl: AbortController };
const blank = (id: string): Held => ({ id, data: null, loading: false, failed: false });

export function useCwRich(
  a: { source: string; symbol: string; chartUrl: string | null; stamp: string; onMine: boolean }, want: boolean,
): { data: CwRichData | null; loading: boolean; failed: boolean; reload: () => void } {
  const { source, symbol, stamp } = a;
  const url = cwRichUrl(symbol, a.chartUrl);
  const route = cwRichLoader(source, a.onMine) === 'route';
  const id = `${symbol}|${url}`;                              // another name or another setup never shows this one's chart
  const [st, setSt] = useState<Held>(() => blank(id));
  const [tick, setTick] = useState(0);

  const take = useCallback((d: CwRichData) => setSt((p) => {
    const held = p.id === id ? p.data : null;
    const failed = d.state === 'error';
    return { id, data: failed && held?.state === 'ok' ? held : d, loading: false, failed };
  }), [id]);

  /* the chart route: one GET per address, stamp and reload; a scroll away and back asks nothing again */
  const run = useRef<Run | null>(null);
  const done = useRef<string | null>(null);
  useEffect(() => () => { run.current?.ctl.abort(); run.current = null; }, []);
  useEffect(() => {
    if (!route) { run.current?.ctl.abort(); run.current = null; return; }
    const key = `${id}|${stamp}|${tick}`;
    if (!want || done.current === key || run.current?.key === key) return;
    run.current?.ctl.abort();
    const me: Run = { key, ctl: new AbortController() };
    run.current = me;
    const kill = setTimeout(() => me.ctl.abort(), CW_TIMEOUT_MS);
    const end = (d: CwRichData) => {
      if (run.current !== me) return;                         // a newer read, or the box is gone
      run.current = null;
      done.current = key;
      take(d);
    };
    setSt((p) => ({ ...(p.id === id ? p : blank(id)), loading: true }));
    Promise.resolve()
      .then(() => fetch(`${API}${url}`, { credentials: 'include', cache: 'no-store', signal: me.ctl.signal }))
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j: unknown) => end(cwRichFromRoute(j, symbol)))
      .catch(() => end(CW_RICH_FAULT))
      .finally(() => clearTimeout(kill));
  }, [route, want, id, url, symbol, stamp, tick, take]);

  /* the old board's stored tile */
  const { phase, row, reload: reloadTile } = useCwWatchTile(symbol, want && !route, stamp);
  useEffect(() => {
    if (route || !want) return;
    if (phase === 'ok') take(cwRichFromWatch(row, symbol, source));
    else if (phase === 'failed') take(CW_RICH_FAULT);
    else if (row) setSt((p) => (p.id === id && p.data ? p : { ...blank(id), data: cwRichFromWatch(row, symbol, source) }));
  }, [route, want, phase, row, symbol, source, id, take]);

  const reload = useCallback(() => {
    setSt((p) => ({ ...(p.id === id ? p : blank(id)), failed: false }));   // he asked again: the fault line waits for the answer
    if (route) setTick((n) => n + 1); else reloadTile();
  }, [id, route, reloadTile]);

  const now = st.id === id ? st : blank(id);
  return { data: now.data, loading: route ? now.loading : phase === 'loading', failed: now.failed, reload };
}
