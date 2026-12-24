/* 📐 SEPA Short Term — the page's reads (spec sepa_short_term v2.1 §7 WP-5).
 *
 *   useSepaShortTerm(switches)  GET /sepa/short-term with the visibility switches as query parameters. The server
 *                               builds the list in a background thread: `warming` re-asks on a short timer, bounded;
 *                               a failed read or a reply that does not parse is `error`, never an empty list.
 *   useSstRules()               GET /sepa/short-term/rules — the Rules / Playbook panel's only source.
 *   useSstDeals()               GET /sepa/short-term/deals — the strict cards' warning chip, read ONCE per page load
 *                               and shared. The strict scan response is never touched: the chip is joined here.
 * All three are reads. Nothing here writes, pushes or trades.
 */
import { useCallback, useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import {
  SST_DEALS_PATH, SST_PATH, SST_RULES_PATH, parseDeals, parseRules, parseShortTerm, switchQuery,
  type SstDealChip, type SstParsed, type SstRules, type Switches,
} from '../lib/sepaShortTerm';

/** Re-ask while the server is still building (UI timing, not a rule). */
export const SST_WARM_RETRY_MS = 4000;
export const SST_WARM_MAX_TRIES = 30;

export type SstState = SstParsed & { reload: () => void };

export function sstUrl(sw: Partial<Switches>): string {
  return `${API}${SST_PATH}${switchQuery(sw)}`;
}

export function useSepaShortTerm(sw: Partial<Switches>): SstState {
  const [st, setSt] = useState<SstParsed>({ phase: 'loading', reply: null, reason: null, header: null });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const url = sstUrl(sw);

  useEffect(() => {
    const ctl = new AbortController();
    let alive = true;
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | null = null;
    setSt((s) => ({ ...s, phase: s.reply ? s.phase : 'loading' }));
    const go = () => {
      tries += 1;
      fetch(url, { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
        .then((raw: unknown) => {
          if (!alive) return;
          const p = parseShortTerm(raw);
          if (p.phase === 'warming') {
            if (tries >= SST_WARM_MAX_TRIES) {
              setSt({ phase: 'error', reply: null, reason: 'the list is still building — try again shortly', header: p.header });
              return;
            }
            setSt({ ...p });
            timer = setTimeout(go, SST_WARM_RETRY_MS);
            return;
          }
          setSt(p);
        })
        .catch((e: unknown) => {
          if (!alive || ctl.signal.aborted) return;
          setSt({ phase: 'error', reply: null, reason: e instanceof Error ? e.message : 'the read failed', header: null });
        });
    };
    go();
    return () => { alive = false; ctl.abort(); if (timer) clearTimeout(timer); };
  }, [url, tick]);

  return { ...st, reload };
}

export function useSstRules(): { rules: SstRules | null; error: boolean } {
  const [st, setSt] = useState<{ rules: SstRules | null; error: boolean }>({ rules: null, error: false });
  useEffect(() => {
    const ctl = new AbortController();
    let alive = true;
    fetch(`${API}${SST_RULES_PATH}`, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((raw: unknown) => { if (alive) { const rules = parseRules(raw); setSt({ rules, error: !rules }); } })
      .catch(() => { if (alive && !ctl.signal.aborted) setSt({ rules: null, error: true }); });
    return () => { alive = false; ctl.abort(); };
  }, []);
  return st;
}

// ── the strict cards' deal chip: one shared read per page load ─────────────────────────────────────────────────
let _deals: Map<string, SstDealChip> | null = null;
let _dealsInflight: Promise<Map<string, SstDealChip>> | null = null;
const _dealListeners = new Set<() => void>();

function loadDeals(): Promise<Map<string, SstDealChip>> {
  if (_deals) return Promise.resolve(_deals);
  if (_dealsInflight) return _dealsInflight;
  _dealsInflight = fetch(`${API}${SST_DEALS_PATH}`)
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
    .then((raw: unknown) => parseDeals(raw))
    .catch(() => new Map<string, SstDealChip>())
    .then((m) => { _deals = m; _dealsInflight = null; _dealListeners.forEach((f) => f()); return m; });
  return _dealsInflight;
}

/** Tests only. */
export function _resetSstDeals(): void { _deals = null; _dealsInflight = null; _dealListeners.clear(); }

const EMPTY = new Map<string, SstDealChip>();
export function useSstDeals(): Map<string, SstDealChip> {
  const [, bump] = useState(0);
  useEffect(() => {
    const f = () => bump((n) => n + 1);
    _dealListeners.add(f);
    void loadDeals();
    return () => { _dealListeners.delete(f); };
  }, []);
  return _deals ?? EMPTY;
}
