/**
 * ⏰ useGgTimeWindows (2026-11-24, clock strip 2026-12-09) — GET /chart-maps/gajjala/time-windows once on mount and
 * once more when the ET date rolls over; the ET date is re-checked every TICK_MS locally (no fetch per tick).
 *
 * 2026-12-09 [C3]: a FAILED GET (rejected fetch, non-ok status, a body that is not JSON) keeps the PREVIOUS block on
 * screen and the same TICK_MS interval re-GETs until one parses — no new timer. A parsed body of the wrong shape (`{}`,
 * a board) is not a failure: block → null, no retry (the unmocked board tests answer `{}`).
 * 2026-12-09 [C3 refix]: a parsed block whose `date` is not the browser's ET date (the server clock behind the browser
 * at the ET midnight roll) is shown, rendered as stale, AND marked failed — the same TICK_MS beat re-GETs until the
 * served date matches. While the two clocks disagree the success path is one GET per TICK_MS, not one GET.
 * [C8, tick part]: while a block is served, `now` ticks every CLOCK_TICK_MS, started on the second boundary; with no
 * block there is no 1 s timer and no timeout. The browser clock is trusted — no server offset (his call).
 * Returns the block, the served window `now` sits in (or null), and `now`. Display only.
 */
import { useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { dateKeyET } from '../lib/marketSession';
import {
  GG_TIME_WINDOWS_PATH, activeWindow, asTimeWindows, type GgTimeWindow, type GgTimeWindows,
} from '../lib/ggTimeWindows';

export const TICK_MS = 30_000;        // the ET-date roll check, and the retry beat after a failed GET
export const CLOCK_TICK_MS = 1_000;   // the visible clock

export function useGgTimeWindows(enabled = true): { block: GgTimeWindows | null; active: GgTimeWindow | null; now: Date } {
  const [block, setBlock] = useState<GgTimeWindows | null>(null);
  const [now, setNow] = useState<Date>(() => new Date());
  const [day, setDay] = useState<string>(() => dateKeyET(new Date()));
  const [retry, setRetry] = useState(0);
  const failed = useRef(false);

  useEffect(() => {
    if (!enabled) return undefined;
    const id = setInterval(() => {
      const d = new Date();
      setNow(d);
      setDay(dateKeyET(d));
      if (failed.current) setRetry((n) => n + 1);
    }, TICK_MS);
    return () => clearInterval(id);
  }, [enabled]);

  useEffect(() => {
    if (!enabled) return undefined;
    let alive = true;
    fetch(`${API}${GG_TIME_WINDOWS_PATH}`, { credentials: 'include', cache: 'no-store' })
      .then((r) => { if (!r || !r.ok) throw new Error(String(r?.status)); return r.json(); })
      .then((j) => {
        if (!alive) return;
        const b = asTimeWindows(j);
        const d = new Date();
        failed.current = b !== null && b.date !== dateKeyET(d);
        setBlock(b);
        setNow(d);
      })
      .catch(() => { if (alive) failed.current = true; });
    return () => { alive = false; };
  }, [enabled, day, retry]);

  const served = block !== null;
  useEffect(() => {
    if (!enabled || !served) return undefined;
    let id: ReturnType<typeof setInterval> | undefined;
    const kick = setTimeout(() => {
      setNow(new Date());
      id = setInterval(() => setNow(new Date()), CLOCK_TICK_MS);
    }, CLOCK_TICK_MS - (Date.now() % CLOCK_TICK_MS));
    return () => { clearTimeout(kick); if (id !== undefined) clearInterval(id); };
  }, [enabled, served]);

  return { block, active: enabled ? activeWindow(block, now) : null, now };
}

export default useGgTimeWindows;
