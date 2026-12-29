/* 👀 Watch List: the read behind "Ajay's Watch List" (2026-12-29, watch_mine spec §3.3).
 *
 * The section's own GET starts on mount, beside the owner store's list read; neither waits for the other. `phase` is
 * `loading` until both have settled, and for CW_TIMEOUT_MS at most (the list read has no limit of its own), so the rows are
 * drawn once, in their final order. It never goes back to `loading`. A change of the list asks again for the order and the
 * dates; the newer read replaces the older one, and a failed one keeps the last good answer. Coming back to the page (the tab
 * shown again, the window focused) reads the list once more, for a name added or removed on another device: never on a timer,
 * so it is not live. Reads only. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { CW_TIMEOUT_MS } from '../lib/commonWatch';
import { CW_MINE_PATH, cwMineRows, parseCwMine, type CwMine, type CwMineRow } from '../lib/cwMine';
import { refreshGgwList, useGgwList, type GgwListState } from '../lib/ggWatchList';

export type CwMineRead = { phase: 'loading' | 'ok' | 'failed'; mine: CwMine | null; rows: CwMineRow[]; list: GgwListState };

export function useCwMine(): CwMineRead {
  const list = useGgwList();
  const [mine, setMine] = useState<CwMine | null>(null);
  const [answered, setAnswered] = useState(false);
  const [listSettled, setListSettled] = useState(false);
  const [late, setLate] = useState(false);
  const [turn, setTurn] = useState(0);

  useEffect(() => {
    const focused = () => { void refreshGgwList(); };
    const shown = () => { if (document.visibilityState === 'visible') focused(); };
    document.addEventListener('visibilitychange', shown);
    window.addEventListener('focus', focused);
    return () => {
      document.removeEventListener('visibilitychange', shown);
      window.removeEventListener('focus', focused);
    };
  }, []);

  /* The first list read is the starting point: only a change after it asks again. */
  const names = list.phase === 'ok' ? list.symbols.join(',') : null;
  const asked = useRef<string | null>(null);
  useEffect(() => {
    if (names == null) return;
    if (asked.current != null && asked.current !== names) setTurn((t) => t + 1);
    asked.current = names;
  }, [names]);

  useEffect(() => {
    const ctl = new AbortController();
    let over = false;
    const settle = (m: CwMine | null) => {
      if (over) return;
      over = true;
      clearTimeout(kill);
      if (m) setMine(m);
      setAnswered(true);
    };
    const kill = setTimeout(() => { settle(null); ctl.abort(); }, CW_TIMEOUT_MS);
    Promise.resolve()
      .then(() => fetch(`${API}${CW_MINE_PATH}`, { credentials: 'include', cache: 'no-store', signal: ctl.signal }))
      .then((r) => (r.ok ? r.json() : null))
      .then((raw: unknown) => settle(parseCwMine(raw)), () => settle(null));
    return () => { over = true; clearTimeout(kill); ctl.abort(); };
  }, [turn]);

  useEffect(() => {
    const t = setTimeout(() => setLate(true), CW_TIMEOUT_MS);
    return () => clearTimeout(t);
  }, []);

  const listDone = list.phase === 'ok' || list.phase === 'hidden';
  useEffect(() => { if (listDone) setListSettled(true); }, [listDone]);

  const loading = !late && !(answered && (listDone || listSettled));
  const phase = loading ? 'loading' : mine && list.phase === 'ok' ? 'ok' : 'failed';
  const rows = useMemo(
    () => (phase === 'loading' || list.phase !== 'ok' ? [] : cwMineRows(phase === 'ok' && mine ? mine.rows : [], list.symbols)),
    [phase, mine, list.phase, list.symbols],
  );
  return { phase, mine, rows, list };
}
