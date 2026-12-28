/* HighAdrTab — 📏 High ADR tab on Chart Maps (2026-12-07).
 *
 * Ajay 2026-12-07 (on the SEPA "Average Daily Range (ADR)" drill for NLST): "Can you create me a tab with high ADR next
 * to Gajjala and gajjala watch.." · "Sort by highest ADR" · "Ignore the board cards" · "I need a new tab for high ADR.,
 * do they have a real edge?"
 *
 * TABLE ONLY — no tiles, no cards. ONE read-only GET (GET /chart-maps/high-adr, backend chart_maps/high_adr_tab.py) on
 * mount and again when the ETF toggle flips (?etfs=1); no polling — the rows change only when a SEPA scan is written.
 * Every number is served: the rows (adr_pct ≥ the served `min_adr` = sepa.adr.ADR_LEADER_MIN), the strong ADR tone
 * (≥ the served `momentum_min` = sepa.adr.ADR_MOMENTUM_MIN), the counts and the note. The FE only formats and sorts.
 *
 * Sort: ADR % widest first by default (the served order). Every header taps to sort; a second tap on the same header
 * flips it; a missing value sorts last both ways; ties go symbol A→Z. Client-side only.
 * No house chips on this tab — a table only (his "Ignore the board cards"); the ADR sort orders this table, so there is
 * no 🧨 ordering toggle either.
 * One exception: the 🔭 analyst chip, his ask 2026-12-27.
 * MEASURED 2026-12-07: no edge (the served note says it, backend high_adr_tab.NOTE). Display only. Not advice. */
import { useEffect, useMemo, useState } from 'react';
import { API } from '../lib/apiBase';
import { TickerLink } from './TickerLink';
import { AnalystTargetChip } from './AnalystTargetChip';
import '../styles/highAdr.css';

export const HIGH_ADR_PATH = '/chart-maps/high-adr';

export type HaRow = {
  symbol: string;
  name: string | null;
  last_close: number | null;
  day_change_pct: number | null;
  adr_pct: number | null;
  liquid: boolean | null;
  avg_dollar_vol: number | null;
  stage: number | null;
  rs_rank: number | null;
  sector?: string | null;
  industry?: string | null;
  is_etf?: boolean;
};

export type HaPayload = {
  status: 'ready' | 'no_scan';
  as_of: string | null;
  scan_rows: number;
  rated: number;
  min_adr: number;
  momentum_min: number;
  hidden_etfs: number;
  count: number;
  rows: HaRow[];
  note: string;
};

export type HaSortKey = 'symbol' | 'last_close' | 'adr_pct' | 'day_change_pct' | 'avg_dollar_vol' | 'stage' | 'rs_rank';
export type HaSort = { key: HaSortKey; dir: 'asc' | 'desc' };
export const HA_DEFAULT_SORT: HaSort = { key: 'adr_pct', dir: 'desc' };

const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** Sort a copy of the rows. Missing (null / non-finite / empty) values go LAST in both directions; ties symbol A→Z. */
export function haSortRows(rows: HaRow[], sort: HaSort): HaRow[] {
  const sign = sort.dir === 'asc' ? 1 : -1;
  const val = (r: HaRow): number | string | null => {
    const v = r[sort.key];
    if (sort.key === 'symbol') return typeof v === 'string' && v ? v : null;
    return fin(v) ? v : null;
  };
  return rows.slice().sort((a, b) => {
    const va = val(a);
    const vb = val(b);
    if (va === null && vb === null) return a.symbol.localeCompare(b.symbol);
    if (va === null) return 1;
    if (vb === null) return -1;
    const c = typeof va === 'string' ? va.localeCompare(vb as string) : (va as number) - (vb as number);
    return c !== 0 ? sign * c : a.symbol.localeCompare(b.symbol);
  });
}

/** The next sort after a header tap: the same header flips; a new header starts desc (symbol starts A→Z). */
export function haNextSort(cur: HaSort, key: HaSortKey): HaSort {
  if (cur.key === key) return { key, dir: cur.dir === 'desc' ? 'asc' : 'desc' };
  return { key, dir: key === 'symbol' ? 'asc' : 'desc' };
}

/** "$24M" / "$1.2B" / "$480K"; '—' when missing. */
export function haDollars(v: unknown): string {
  if (!fin(v) || v < 0) return '—';
  if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`;
  if (v >= 1e7) return `$${Math.round(v / 1e6)}M`;
  if (v >= 1e6) return `$${(v / 1e6).toFixed(1)}M`;
  if (v >= 1e3) return `$${Math.round(v / 1e3)}K`;
  return `$${Math.round(v)}`;
}

const pct = (v: unknown, signed = false): string =>
  fin(v) ? `${signed && v > 0 ? '+' : ''}${v.toFixed(2)}%` : '—';
const num = (v: unknown, dp = 2): string => (fin(v) ? v.toFixed(dp) : '—');
const int = (v: unknown): string => (fin(v) ? String(Math.round(v)) : '—');

/** The scan time in ET, e.g. "Dec 7, 4:31 PM ET"; null when unreadable. */
export function haAsOf(iso: unknown): string | null {
  if (typeof iso !== 'string' || !iso) return null;
  const d = new Date(iso);
  if (!Number.isFinite(d.getTime())) return null;
  return `${d.toLocaleString('en-US', {
    timeZone: 'America/New_York', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
  })} ET`;
}

type Load = { phase: 'loading' } | { phase: 'failed' } | { phase: 'loaded'; p: HaPayload };

const COLS: { key: HaSortKey; label: string; cls?: string }[] = [
  { key: 'symbol', label: 'Symbol' },
  { key: 'last_close', label: 'Last', cls: 'ha-num' },
  { key: 'adr_pct', label: 'ADR %', cls: 'ha-num' },
  { key: 'day_change_pct', label: 'Today %', cls: 'ha-num' },
  { key: 'avg_dollar_vol', label: 'Liquid ($ vol 50d)', cls: 'ha-num' },
  { key: 'stage', label: 'Stage', cls: 'ha-num' },
  { key: 'rs_rank', label: 'RS', cls: 'ha-num' },
];

export default function HighAdrTab() {
  const [etfs, setEtfs] = useState(false);
  const [load, setLoad] = useState<Load>({ phase: 'loading' });
  const [sort, setSort] = useState<HaSort>(HA_DEFAULT_SORT);

  useEffect(() => {
    let alive = true;
    setLoad({ phase: 'loading' });
    fetch(`${API}${HIGH_ADR_PATH}?etfs=${etfs ? 1 : 0}`, { credentials: 'include', cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j) => {
        if (!alive) return;
        const ok = j && typeof j === 'object' && (j.status === 'ready' || j.status === 'no_scan');
        setLoad(ok ? { phase: 'loaded', p: { ...j, rows: Array.isArray(j.rows) ? j.rows : [] } } : { phase: 'failed' });
      })
      .catch(() => { if (alive) setLoad({ phase: 'failed' }); });
    return () => { alive = false; };
  }, [etfs]);

  const p = load.phase === 'loaded' ? load.p : null;
  const rows = useMemo(() => (p ? haSortRows(p.rows, sort) : []), [p, sort]);

  if (load.phase === 'loading') {
    return <div className="ha-board" data-state="loading"><p className="ha-muted">Loading the High ADR table…</p></div>;
  }
  if (load.phase === 'failed' || !p) {
    return <div className="ha-board" data-state="error"><p className="ha-error">Could not load the High ADR table.</p></div>;
  }
  if (p.status === 'no_scan') {
    return (
      <div className="ha-board" data-state="no_scan">
        <p className="ha-muted">No SEPA scan on file yet — the table fills from the next scan.</p>
      </div>
    );
  }

  const asOf = haAsOf(p.as_of);
  const strong = fin(p.momentum_min) ? p.momentum_min : null;
  const hidden = fin(p.hidden_etfs) ? p.hidden_etfs : 0;
  return (
    <div className="ha-board" data-state="ready">
      <div className="ha-head" data-testid="ha-head">
        <span>{int(p.count)} names</span>
        <span> · ADR ≥ {num(p.min_adr, 0)}%</span>
        {asOf ? <span> · scan as of {asOf}</span> : null}
        {etfs ? (
          <span> · ETFs shown <button type="button" className="ha-link" data-testid="ha-etf-toggle"
                                      onClick={() => setEtfs(false)}>[hide]</button></span>
        ) : hidden > 0 ? (
          <span> · {hidden} ETFs hidden <button type="button" className="ha-link" data-testid="ha-etf-toggle"
                                                onClick={() => setEtfs(true)}>[show]</button></span>
        ) : null}
      </div>
      {p.note ? <p className="ha-note" data-testid="ha-note">{p.note}</p> : null}
      <div className="ha-table-wrap">
        <table className="ha-table">
          <thead>
            <tr>
              {COLS.map((c) => {
                const on = sort.key === c.key;
                return (
                  <th key={c.key} className={c.cls} aria-sort={on ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
                    <button type="button" className="ha-th" data-testid={`ha-th-${c.key}`}
                            onClick={() => setSort((s) => haNextSort(s, c.key))}>
                      {c.label}{on ? (sort.dir === 'desc' ? ' ▼' : ' ▲') : ''}
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const adrCls = fin(r.adr_pct) && strong !== null && r.adr_pct >= strong ? 'ha-adr-strong' : 'ha-adr';
              const chg = fin(r.day_change_pct) ? r.day_change_pct : null;
              return (
                <tr key={r.symbol} data-testid={`ha-row-${r.symbol}`}>
                  <td className="ha-sym">
                    <TickerLink ticker={r.symbol} fromLabel="High ADR" showWatchlist={false}
                                title={r.name || undefined} />
                    {r.is_etf ? <span className="ha-muted"> ETF</span> : null}
                    <AnalystTargetChip symbol={r.symbol} className="at-chip--cell" compact link />
                  </td>
                  <td className="ha-num">{num(r.last_close)}</td>
                  <td className={`ha-num ${adrCls}`} data-testid={`ha-adr-${r.symbol}`}>{pct(r.adr_pct)}</td>
                  <td className={`ha-num ${chg === null ? '' : chg > 0 ? 'ha-pos' : chg < 0 ? 'ha-neg' : ''}`}>
                    {pct(r.day_change_pct, true)}
                  </td>
                  <td className="ha-num">
                    {haDollars(r.avg_dollar_vol)}
                    {r.liquid === false ? <span className="ha-thin" data-testid={`ha-thin-${r.symbol}`}> thin</span> : null}
                  </td>
                  <td className="ha-num">{int(r.stage)}</td>
                  <td className="ha-num">{int(r.rs_rank)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
