/**
 * SEPA v2 — V1 chrome + filters with V2's clean sortable table.
 *
 * Promotion plan:
 *   - V1 (1000-line /sepa) keeps working for fallback during validation.
 *   - V2 (this) inherits V1's hero / market-regime / filter bar so every
 *     chip Ajay used to use still functions: rating tier, RS slider, setup
 *     filter, stage filter, moat tier, Dual Momentum, Pioneer, type, Hide
 *     Distributing, full sort menu, ticker search.
 *   - The candidate display is V2's clean table — readable at a glance,
 *     sortable by clicking column headers, qualifier-default so 0-buyable
 *     days still show ~230 watchlist names.
 *   - Clicking any ticker → existing /sepa/:symbol detail page (unchanged).
 */
import { Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import type { SepaCandidate, Rating, SepaScan } from '../hooks/useSepa';
import { API } from '../lib/apiBase';
import { AnalystPulseChip } from '../components/AnalystPulseChip';
import { useAnalystMap, type AnalystMapEntry } from '../hooks/useAnalystMap';
import { MarketGaugeBanner } from '../components/MarketGaugeBanner';
import { MarketClockStrip } from '../components/MarketClockStrip';
import { SepaBriefBanner } from '../components/SepaBriefBanner';
import { SepaHero } from '../components/SepaHero';
import { SepaFilterBar, type SepaFilters } from '../components/SepaFilterBar';
import { SepaSetupTabs, TAB_TO_KIND, type SepaTab } from '../components/SepaSetupTabs';
import { SepaScanProgress } from '../components/SepaScanProgress';
import { useSepaScanStream } from '../hooks/useSepaScanStream';
import { lazyWithReload } from '../lib/lazyWithReload';
import { isNewStage2, newStage2Counts, newStage2State, validRule } from '../lib/stageTurn';
import { StageTurnTag } from '../components/StageTurnTag';
import { NewStage2Line } from '../components/NewStage2Line';

// Lazy — the analyst drill only loads when a 📊 chip is tapped.
const AnalystPulseModal = lazyWithReload(() =>
  import('../components/AnalystPulseModal').then((m) => ({ default: m.AnalystPulseModal })),
);

// Shape of /sepa/card-enrichment/{symbol} response — duplicated here to
// avoid importing the IntersectionObserver-coupled hook (the table
// fetches in batch instead of per-row-on-viewport-entry).
type Enrich = {
  symbol: string;
  insider:   { cluster_buy?: boolean; unique_insiders_30d?: number; form4_count_30d?: number };
  valuation: { signal?: 'undervalued' | 'fair' | 'overvalued' | null; label?: string | null; score?: number | null; pe?: number | null; forward_pe?: number | null; peg?: number | null };
};

type SortKey =
  | 'symbol' | 'score' | 'rs' | 'trend' | 'stage' | 'price' | 'day'
  | 'pct52w' | 'vsMa50' | 'vsMa200' | 'base' | 'setup' | 'adr' | 'vol'
  | 'flow' | 'dm12m' | 'plan' | 'valuation' | 'insider';
type SortDir = 'asc' | 'desc';

const VOL_RANK: Record<string, number> = {
  strong: 4, accumulating: 3, neutral: 2, distributing: 1,
};

const DEFAULT_FILTERS: SepaFilters = {
  rating: 'ALL',
  setup: 'ALL',
  rsMin: 70,
  search: '',
  showAll: false,
  dmEligibleOnly: false,
  volX15Only: false,
  hideEarningsSoon: false,
  type: 'all',
  pioneerOnly: false,
  stage: 'ALL',
  moatMin: 0,
  hideDistributing: false,
  whalesAccumOnly: false,
  hedgeFundTopBuyer: false,
  potusFamilyOnly: false,
  usGovOnly: false,
  insiderClusterBuy: false,
  momentumLeaderOnly: false,
  bounceDemandOnly: false,
  weekly21SmaPass: false,
  atrPctMax: 0,
  adxMin: 0,
  sortBy: 'score',
};

function isQualifier(row: SepaCandidate): boolean {
  if ((row as any).qualifier !== undefined) return Boolean((row as any).qualifier);
  return Boolean(row.trend?.pass_all && row.liquidity?.liquid);
}

function ratingClass(r: Rating | string | undefined): string {
  switch (r) {
    case 'STRONG_BUY': return 'rv2 rv2-strong';
    case 'BUY':        return 'rv2 rv2-buy';
    case 'WATCH':      return 'rv2 rv2-watch';
    case 'NEUTRAL':    return 'rv2 rv2-neutral';
    case 'AVOID':      return 'rv2 rv2-avoid';
    default:           return 'rv2 rv2-neutral';
  }
}

function stageClass(stage: number | undefined): string {
  return ({ 2: 'sv2-2', 3: 'sv2-3', 4: 'sv2-4' } as any)[stage ?? 0] || 'sv2-1';
}

function volClass(strength: string | null | undefined): string {
  switch (strength) {
    case 'strong':       return 'vv2-strong';
    case 'accumulating': return 'vv2-up';
    case 'distributing': return 'vv2-down';
    default:             return 'vv2-mute';
  }
}

// Coerce to a finite number or return null. JSON from the backend can
// hand back numbers as strings ("12.34") for some fields, especially
// fundamentals from yfinance. Calling .toFixed() on a string crashes
// the row render — caught in prod 2026-05-28 ("u.toFixed is not a function").
function asNum(n: any): number | null {
  if (n === null || n === undefined) return null;
  const v = typeof n === 'number' ? n : Number(n);
  return Number.isFinite(v) ? v : null;
}
function fmt(n: any, prec = 2, fallback = '—'): string {
  const v = asNum(n);
  return v === null ? fallback : v.toFixed(prec);
}
function fmtPct(n: any, prec = 2, withSign = false): string {
  const v = asNum(n);
  if (v === null) return '—';
  const sign = withSign && v >= 0 ? '+' : '';
  return `${sign}${v.toFixed(prec)}%`;
}

// ── Filter / sort logic matching V1 SepaFilterBar behaviour ───────────
export function applyFilters(rows: SepaCandidate[], f: SepaFilters, showQualifiersOnly: boolean): SepaCandidate[] {
  let out = rows;

  if (showQualifiersOnly && !f.showAll) {
    out = out.filter(isQualifier);
  }

  if (f.search.trim()) {
    const q = f.search.trim().toUpperCase();
    out = out.filter(r => (r.symbol || '').includes(q));
  }

  if (f.rsMin > 0) out = out.filter(r => (r.rs_rank ?? 0) >= f.rsMin);

  if (f.rating !== 'ALL') {
    out = out.filter(r => r.rating === f.rating);
  }

  if (f.setup === 'VCP') {
    out = out.filter(r => r.entry_setup?.type === 'VCP');
  } else if (f.setup === 'POWER_PLAY') {
    out = out.filter(r => r.entry_setup?.type === 'POWER_PLAY');
  }

  if (f.stage !== 'ALL') {
    out = out.filter(r => r.stage?.stage === f.stage);
  }

  // 🆕 New Stage 2 (Ajay 2026-12-18) — the same isNewStage2 the /sepa gate
  // uses. Undefined = off.
  if (f.newStage2Only) out = out.filter(isNewStage2);

  if (f.type === 'equity') {
    out = out.filter(r => !(r as any).is_etf);
  } else if (f.type === 'etf') {
    out = out.filter(r => (r as any).is_etf);
  }

  if (f.pioneerOnly) {
    out = out.filter(r => (r as any).is_pioneer);
  }

  if (f.dmEligibleOnly) {
    out = out.filter(r => {
      const dm = (r as any).dual_momentum;
      return dm && dm.abs_mom_pass && dm.beats_spy;
    });
  }

  if (f.moatMin > 0) {
    out = out.filter(r => {
      const moat = (r as any).moat;
      const tier = moat?.tier_rank ?? 0;
      return tier >= f.moatMin;
    });
  }

  if (f.hideDistributing) {
    out = out.filter(r => {
      const v = (r as any).volume ?? {};
      return v.accumulation_strength !== 'distributing' && v.cmf_signal !== 'outflow';
    });
  }

  return out;
}

function applySortFromFilters(rows: SepaCandidate[], sortBy: SepaFilters['sortBy']): SepaCandidate[] {
  const dir = -1; // SepaFilterBar default direction is "desc" for most sorts
  const out = [...rows];
  const get = (r: SepaCandidate, k: SepaFilters['sortBy']): any => {
    const dm = (r as any).dual_momentum ?? {};
    const moat = (r as any).moat ?? {};
    const themes = (r as any).pioneer_themes ?? [];
    const vol = (r as any).volume ?? {};
    switch (k) {
      case 'score':       return r.score ?? -1;
      case 'rs':          return r.rs_rank ?? -1;
      case 'symbol':      return r.symbol;
      case 'day_change':  return r.day_change_pct ?? -999;
      case 'day_change_abs': return Math.abs(r.day_change_pct ?? 0);
      case 'dm_12m':      return dm.return_12m ?? -999;
      case 'dm_6m':       return dm.return_6m  ?? -999;
      case 'dm_3m':       return dm.return_3m  ?? -999;
      case 'dm_1m':       return dm.return_1m  ?? -999;
      case 'dm_score':    return dm.dm_score   ?? -999;
      case 'moat':        return moat.tier_rank ?? 0;
      case 'pioneer':     return themes.length ?? 0;
      case 'price_asc':   return -(r.last_close ?? 0);
      case 'price_desc':  return r.last_close ?? 0;
      case 'vol_vcp':     return (vol.up_down_vol_ratio ?? 0) + (r.entry_setup ? 5 : 0);
      case 'vol_ratio':   return vol.up_down_vol_ratio ?? 0;
      case 'vcp_first':   return r.entry_setup ? (r.score ?? 0) + 100 : (r.score ?? 0);
    }
  };
  out.sort((a, b) => {
    const va = get(a, sortBy);
    const vb = get(b, sortBy);
    if (va === vb) return 0;
    if (va === null || va === undefined) return 1;
    if (vb === null || vb === undefined) return -1;
    if (typeof va === 'string') return va < vb ? 1 : -1;
    return va < vb ? -1 * dir : 1 * dir;
  });
  // Ascending sorts (already negated above for price_asc); ticker is asc
  if (sortBy === 'symbol') out.reverse();
  return out;
}

export function SepaV2Page() {
  const [data, setData] = useState<SepaScan | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // Real-time scan progress via SSE. Wraps EventSource against
  // /sepa/scan/stream and pushes per-ticker activity, phase changes,
  // candidate hits, retries, and failures into a stream object the
  // SepaScanProgress component renders as a live log.
  const stream = useSepaScanStream();
  const scanning = stream.scanning;
  const [filters, setFilters] = useState<SepaFilters>(DEFAULT_FILTERS);
  // Column-click sort is a SECONDARY axis — when set, it overrides filter
  // bar's sortBy. Click a column header to use it; switch the SepaFilterBar
  // sort dropdown to go back to a named sort.
  const [colSort, setColSort] = useState<{ key: SortKey; dir: SortDir } | null>(null);

  // ── Setup tabs (Bull Flag / Cheat / PEG / etc.) ───────────────────
  // Each tab corresponds to a Minervini setup pattern detected by the
  // backend setups/ scanners. Counts + symbol sets come from /setups/{kind}.
  // 'all' = no filter (default); 'vcp' = client-side filter on entry_setup.
  const [activeTab, setActiveTab] = useState<SepaTab>('all');
  const [tabCounts, setTabCounts] = useState<Partial<Record<SepaTab, number | null>>>({});
  const [setupSymbols, setSetupSymbols] = useState<Partial<Record<SepaTab, Set<string>>>>({});

  // Card enrichment (valuation + insider buy) — fetched in batches for
  // the top-N rows whenever the filtered universe changes. /sepa/card-
  // enrichment/{symbol} is 24h-cached server-side so repeat queries are
  // effectively free; the batching here just keeps us from firing 230
  // parallel requests on first paint.
  const [enrichment, setEnrichment] = useState<Map<string, Enrich>>(new Map());

  // 📊 Analyst Pulse — bulk map for the visible (sorted) rows, capped at
  // 200 like the enrichment batch. One modal instance for the whole
  // table; rows pass the clicked symbol up via onAnalystOpen.
  const [analystSym, setAnalystSym] = useState<string | null>(null);

  // Fetch counts + symbol lists for all api-backed tabs in parallel on mount.
  // /setups/{kind}?only_pending=true returns {kind, count, setups: [{symbol,...}]}.
  useEffect(() => {
    const kinds: Array<[SepaTab, string]> = Object.entries(TAB_TO_KIND)
      .filter(([, kind]) => kind !== null)
      .map(([tab, kind]) => [tab as SepaTab, kind as string]);
    Promise.all(kinds.map(async ([tab, kind]) => {
      try {
        const r = await fetch(`${API}/setups/${kind}?only_pending=true&limit=200`, { credentials: 'include' });
        if (!r.ok) return [tab, 0, new Set<string>()] as const;
        const j = await r.json();
        const syms = new Set<string>((j.setups || []).map((s: any) => String(s.symbol || '').toUpperCase()));
        return [tab, j.count ?? syms.size, syms] as const;
      } catch {
        return [tab, 0, new Set<string>()] as const;
      }
    })).then(results => {
      const counts: Partial<Record<SepaTab, number | null>> = {};
      const syms: Partial<Record<SepaTab, Set<string>>> = {};
      for (const [tab, count, set] of results) {
        counts[tab] = count;
        syms[tab] = set;
      }
      setTabCounts(counts);
      setSetupSymbols(syms);
    });
  }, []);

  // ── Direct fetch (bypass useSepaScan slim/full lifecycle) ──────────
  const reload = useCallback(async () => {
    setLoading(true);
    try {
      const r = await fetch(`${API}/sepa/scan`, { credentials: 'include' });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const j = await r.json();
      setData(j as SepaScan);
      setError(null);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  // Trigger an SSE-streamed scan via the useSepaScanStream hook. As
  // each phase + ticker comes in, the SepaScanProgress component
  // updates live. When the stream emits its final `done` event, we
  // refresh `data` from the persisted scan so the table picks up the
  // fresh universe + qualifier_count.
  const runScan = useCallback((withCatalyst: boolean, opts?: { fast?: boolean; mode?: string }) => {
    stream.start({
      fast:          opts?.fast,
      mode:          opts?.mode,
      with_catalyst: withCatalyst,
    });
  }, [stream]);

  // When the SSE stream finishes successfully, pull the latest scan
  // payload to repopulate the qualifier/buyable counts + the table.
  useEffect(() => {
    if (stream.result && !stream.scanning) {
      // Stream gave us the result inline — use it directly to avoid a
      // second round-trip.
      setData(stream.result as SepaScan);
    }
  }, [stream.result, stream.scanning]);

  useEffect(() => { reload(); }, [reload]);

  const allRows: SepaCandidate[] = (data?.all_results ?? data?.candidates ?? []) as any;

  // Apply V1-style filters; toggle "show all" through SepaFilterBar's showAll
  // (when on, we DON'T pre-filter to qualifiers). After filtering, narrow
  // further by the active setup tab if it's not 'all'.
  const filtered = useMemo(() => {
    let out = applyFilters(allRows, filters, true);
    if (activeTab !== 'all') {
      if (activeTab === 'vcp') {
        out = out.filter(r => r.entry_setup?.type === 'VCP');
      } else {
        const allow = setupSymbols[activeTab];
        if (allow && allow.size > 0) {
          out = out.filter(r => allow.has((r.symbol || '').toUpperCase()));
        } else {
          out = [];
        }
      }
    }
    return out;
  }, [allRows, filters, activeTab, setupSymbols]);

  // Make the "all" tab count == the count of qualifiers currently shown.
  const tabCountsForUI = useMemo(() => ({
    ...tabCounts,
    all: filtered.length,
    // vcp is client-side — count VCP setups in current filtered view
    vcp: allRows.filter(r => r.entry_setup?.type === 'VCP').length,
  }), [tabCounts, filtered.length, allRows]);

  const sorted = useMemo(() => {
    if (colSort) {
      // Column-header click overrides filter sort
      const dir = colSort.dir === 'desc' ? -1 : 1;
      return [...filtered].sort((a, b) => {
        const va = colSortVal(a, colSort.key, enrichment);
        const vb = colSortVal(b, colSort.key, enrichment);
        if (va === vb) return 0;
        if (va === null || va === undefined) return 1;
        if (vb === null || vb === undefined) return -1;
        return va < vb ? -1 * dir : 1 * dir;
      });
    }
    return applySortFromFilters(filtered, filters.sortBy);
  }, [filtered, filters.sortBy, colSort, enrichment]);

  const analystSymbols = useMemo(() => sorted.slice(0, 200).map((r) => r.symbol), [sorted]);
  const analystMap = useAnalystMap(analystSymbols);

  const qualifierCount = (data as any)?.qualifier_count ?? allRows.filter(isQualifier).length;
  const buyableCount = data?.candidate_count ?? allRows.filter(r => r.is_candidate).length;

  // Batch-fetch enrichment for the top 100 visible rows. We re-fetch when
  // the SORTED list changes, but skip symbols we already have. Concurrency
  // is capped at 6 by chunking + Promise.all per chunk.
  useEffect(() => {
    if (!data) return;
    const all = (data.all_results ?? data.candidates ?? []) as SepaCandidate[];
    const symbols = all
      .filter(r => isQualifier(r))
      .slice(0, 200)
      .map(r => r.symbol)
      .filter(s => !enrichment.has(s));
    if (symbols.length === 0) return;
    let cancelled = false;
    (async () => {
      const CHUNK = 6;
      for (let i = 0; i < symbols.length; i += CHUNK) {
        if (cancelled) return;
        const slice = symbols.slice(i, i + CHUNK);
        const results = await Promise.all(slice.map(async (sym) => {
          try {
            const r = await fetch(`${API}/sepa/card-enrichment/${sym}`, { credentials: 'include' });
            if (!r.ok) return null;
            return await r.json() as Enrich;
          } catch { return null; }
        }));
        if (cancelled) return;
        setEnrichment(prev => {
          const next = new Map(prev);
          for (const e of results) if (e) next.set(e.symbol, e);
          return next;
        });
      }
    })();
    return () => { cancelled = true; };
  }, [data]);

  function toggleColSort(k: SortKey) {
    setColSort(prev => {
      if (prev?.key === k) return { key: k, dir: prev.dir === 'asc' ? 'desc' : 'asc' };
      return { key: k, dir: 'desc' };
    });
  }

  return (
    <div className="sepav2-page">
      <style>{CSS}</style>

      <MarketGaugeBanner />
      <MarketClockStrip />
      <SepaBriefBanner />

      <SepaHero
        data={data}
        scanning={scanning}
        onScan={runScan}
      />

      {/* View toggle (#6) — back to the card view. */}
      <div style={{ display: 'inline-flex', margin: '0.2rem 0 0.4rem', border: '1px solid var(--hairline,#2a2a2a)',
                    borderRadius: 8, overflow: 'hidden' }}>
        <Link to="/sepa" onClick={() => { try { localStorage.setItem('sepa_view', 'cards'); } catch { /* ignore */ } }}
              title="Switch to the card view"
              style={{ padding: '4px 12px', fontSize: '0.76rem', textDecoration: 'none',
                       background: 'transparent', color: 'var(--cm-slate, #94a3b8)' }}>
          ▤ Cards
        </Link>
        <span title="Table view (current)"
              style={{ padding: '4px 12px', fontSize: '0.76rem',
                       background: 'var(--gold-faint, rgba(201,162,39,0.14))', color: 'var(--gold, #c9a227)', fontWeight: 700 }}>
          ▦ Table
        </span>
      </div>

      {(stream.scanning || stream.phase === 'error') && (
        <SepaScanProgress {...stream} />
      )}

      <div className="sepav2-counts">
        <span><b>{qualifierCount}</b> qualifiers</span>
        <span><b>{buyableCount}</b> buyable ★</span>
        <span><b>{data?.analyzed ?? 0}</b> analyzed</span>
        <span><b>{data?.universe_size ?? 0}</b> universe</span>
        {colSort && (
          <span className="sepav2-counts__reset">
            sorting by <b>{colSort.key} {colSort.dir}</b> (click again or use filter dropdown to reset)
          </span>
        )}
      </div>

      {loading && <div className="sepav2-msg">Loading scan…</div>}
      {error && <div className="sepav2-msg sepav2-err">Error: {error}</div>}

      <SepaSetupTabs
        activeTab={activeTab}
        onTabChange={setActiveTab}
        tabCounts={tabCountsForUI}
      />

      <SepaFilterBar
        filters={filters}
        onChange={setFilters}
        total={allRows.length}
        shown={sorted.length}
      />

      {/* 🆕 New Stage 2 line — only while the chip is on; no widen here.
        * Counts on the 'all' tab only (single-row form of applyFilters). */}
      {filters.newStage2Only && (() => {
        const ns2State = newStage2State({
          hasData: data != null,
          revalidating: loading,
          historical: false,
          rule: (data as any)?.stage_turn_rule,
          rows: allRows,
        });
        const ns2Counts = activeTab === 'all' && ns2State === 'ok'
          ? newStage2Counts(
              allRows,
              (r) => applyFilters([r], { ...filters, newStage2Only: false }, true).length === 1,
            )
          : null;
        return (
          <NewStage2Line
            state={ns2State}
            counts={ns2Counts}
            rule={validRule((data as any)?.stage_turn_rule)}
          />
        );
      })()}

      <div className="sepav2-tablewrap">
        <table className="sepav2-table">
          <thead>
            <tr>
              <Th k="symbol"  cs={colSort} onClick={toggleColSort}>Symbol</Th>
              <Th k="score"   cs={colSort} onClick={toggleColSort}>Score</Th>
              <Th k="trend"   cs={colSort} onClick={toggleColSort}>Trend</Th>
              <Th k="rs"      cs={colSort} onClick={toggleColSort}>RS</Th>
              <Th k="stage"   cs={colSort} onClick={toggleColSort}>Stage</Th>
              <Th k="price"   cs={colSort} onClick={toggleColSort}>Price</Th>
              <Th k="day"     cs={colSort} onClick={toggleColSort}>Day %</Th>
              <Th k="pct52w"  cs={colSort} onClick={toggleColSort}>52w hi/lo</Th>
              <Th k="vsMa50"  cs={colSort} onClick={toggleColSort}>vs 50DMA</Th>
              <Th k="vsMa200" cs={colSort} onClick={toggleColSort}>vs 200DMA</Th>
              <Th k="base"    cs={colSort} onClick={toggleColSort}>Base#</Th>
              <Th k="setup"   cs={colSort} onClick={toggleColSort}>Setup</Th>
              <Th k="plan"    cs={colSort} onClick={toggleColSort}>Plan (buy → stop)</Th>
              <Th k="adr"     cs={colSort} onClick={toggleColSort}>ADR%</Th>
              <Th k="vol"     cs={colSort} onClick={toggleColSort}>Vol</Th>
              <Th k="flow"    cs={colSort} onClick={toggleColSort}>Flow</Th>
              <Th k="dm12m"   cs={colSort} onClick={toggleColSort}>12m</Th>
              <Th k="valuation" cs={colSort} onClick={toggleColSort}>Valuation</Th>
              <Th k="insider"   cs={colSort} onClick={toggleColSort}>Insider</Th>
              {/* Analyst Pulse — not sortable (map fills in async; chip
                  renders from /sepa/analyst-map verdicts) */}
              <th className="sepav2-th" title="Analyst Pulse — estimate revisions (TLSW pp.124-125) + target context">Analyst</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map(r => (
              <Row
                key={r.symbol}
                row={r}
                enrich={enrichment.get(r.symbol)}
                analyst={analystMap.get((r.symbol || '').toUpperCase())}
                onAnalystOpen={setAnalystSym}
              />
            ))}
            {sorted.length === 0 && !loading && (
              <tr><td colSpan={20} className="sepav2-empty">
                No rows match. Try lowering RS, switching Rating to ALL,
                turning off Hide Distributing, or toggling "Show all analyzed".
              </td></tr>
            )}
          </tbody>
        </table>
      </div>

      {analystSym && (
        <Suspense fallback={null}>
          <AnalystPulseModal symbol={analystSym} onClose={() => setAnalystSym(null)} />
        </Suspense>
      )}
    </div>
  );
}

function Th({ children, k, cs, onClick }: {
  children: any; k: SortKey; cs: { key: SortKey; dir: SortDir } | null; onClick: (k: SortKey) => void;
}) {
  const active = cs?.key === k;
  return (
    <th
      onClick={() => onClick(k)}
      className={active ? 'sepav2-th sepav2-th--active' : 'sepav2-th'}
      title="Click to sort"
    >
      {children}{active && <span className="sepav2-th__arrow">{cs!.dir === 'desc' ? '↓' : '↑'}</span>}
    </th>
  );
}

function Row({ row, enrich, analyst, onAnalystOpen }: {
  row: SepaCandidate;
  enrich?: Enrich;
  analyst?: AnalystMapEntry;
  onAnalystOpen?: (sym: string) => void;
}) {
  const trend = row.trend ?? {} as any;
  const stage = row.stage ?? {} as any;
  const base = (row as any).base_count ?? {};
  const vol = (row as any).volume ?? {};
  const dm = (row as any).dual_momentum ?? null;
  const last = row.last_close ?? 0;
  const vsMa50  = trend.ma50  ? (last / trend.ma50  - 1) * 100 : null;
  const vsMa200 = trend.ma200 ? (last / trend.ma200 - 1) * 100 : null;
  const setup = row.entry_setup;
  const isBuyable = !!row.is_candidate;

  // Setup pill — V1 styles POWER_PLAY as purple, VCP as cyan
  const setupCls = setup?.type === 'POWER_PLAY' ? 'setup-pill setup-pp'
    : setup?.type === 'VCP' ? 'setup-pill setup-vcp'
    : '';
  const setupLabel = setup?.type === 'POWER_PLAY' ? 'Power Play'
    : setup?.type === 'VCP' ? 'VCP'
    : '—';

  // Trade plan summary — entry → stop with % risk pill
  const planTxt = setup
    ? (() => {
        const pivot = setup.pivot;
        const stop = setup.stop;
        const riskPct = pivot && stop ? ((pivot - stop) / pivot) * 100 : null;
        return (
          <span className="plan-cell">
            <span className="plan-buy">${fmt(pivot, 2)}</span>
            <span className="plan-arrow">→</span>
            <span className="plan-stop">${fmt(stop, 2)}</span>
            {riskPct != null && (
              <span className="plan-risk">{fmtPct(riskPct, 1)}</span>
            )}
          </span>
        );
      })()
    : <span className="plan-empty">—</span>;

  // Flow chip — Distributing (red flag) > Outflow (whale) > Inflow > —
  // Each chip is a Link to the detail page (#volume anchor) so the user
  // can click through to see the full chart + volume detail, matching
  // V1's clickable chip behaviour.
  const accumStr = vol.accumulation_strength;
  const cmfSignal = vol.cmf_signal;
  const flowChips: any[] = [];
  if (accumStr === 'distributing') flowChips.push(
    <Link key="d" to={`/sepa/${row.symbol}#volume`} className="flow-chip flow-distrib" title="Distributing volume — click for chart">🚩 Distributing</Link>
  );
  if (cmfSignal === 'outflow') flowChips.push(
    <Link key="o" to={`/sepa/${row.symbol}#volume`} className="flow-chip flow-outflow" title="CMF outflow (Chaikin Money Flow) — click for chart">🐋 Outflow</Link>
  );
  if (cmfSignal === 'inflow' && accumStr !== 'distributing') flowChips.push(
    <Link key="i" to={`/sepa/${row.symbol}#volume`} className="flow-chip flow-inflow" title="CMF inflow — click for chart">💰 Inflow</Link>
  );

  // 12m return — colored, with checkmark if abs_mom_pass
  const r12 = asNum(dm?.return_12m);
  const beatsSpy = dm?.beats_spy;
  const dm12Class = r12 === null ? 'rv2-neutral' : (r12 >= 100 ? 'rv2-strong' : r12 > 0 ? 'up' : 'down');

  return (
    <tr className={isBuyable ? 'sepav2-row sepav2-row--buyable' : 'sepav2-row'}>
      <td className="sepav2-sym">
        <Link to={`/sepa/${row.symbol}`} className="sepav2-symlink">
          {isBuyable && <span className="sepav2-star">★</span>}{row.symbol}
        </Link>
        <div className="sepav2-name">{(row.name ?? '').slice(0, 30)}</div>
      </td>
      <td>
        {fmt(row.score, 1)}
        <span className={`sepav2-rating-pill ${ratingClass(row.rating)}`}>{row.rating}</span>
      </td>
      <td className={trend.passed === 8 ? 'tp-full' : 'tp-part'}>{trend.passed ?? 0}/8</td>
      <td>{row.rs_rank ?? '—'}</td>
      <td className={stageClass(stage.stage)}>
        S{stage.stage ?? '?'} {stage.label ?? ''}
        <StageTurnTag stage={stage.stage} turn={(row as any).stage_turn} />
      </td>
      <td>{fmt(last, 2)}</td>
      <td className={(row.day_change_pct ?? 0) >= 0 ? 'up' : 'down'}>
        {fmtPct(row.day_change_pct, 2, true)}
      </td>
      <td>{trend.pct_below_high != null && trend.pct_above_low != null
        ? `-${Math.round(trend.pct_below_high)}% / +${Math.round(trend.pct_above_low)}%`
        : '—'}</td>
      <td className={vsMa50 != null && vsMa50 >= 0 ? 'up' : 'down'}>{fmtPct(vsMa50, 1, true)}</td>
      <td className={vsMa200 != null && vsMa200 >= 0 ? 'up' : 'down'}>{fmtPct(vsMa200, 1, true)}</td>
      <td className={base.is_late_stage ? 'rv2-avoid' : (base.is_early_base ? 'rv2-buy' : '')}>
        {base.base_count ?? '—'}
      </td>
      <td>
        {setup
          ? <Link to={`/sepa/${row.symbol}#setup`} className={setupCls} title="Click for setup details">{setupLabel}</Link>
          : <span className="rv2-neutral">—</span>}
      </td>
      <td>
        {setup
          ? <Link to={`/sepa/${row.symbol}#setup`} className="plan-link" title="Click for trade plan">{planTxt}</Link>
          : planTxt}
      </td>
      <td>{fmt(row.adr_pct, 1)}</td>
      <td className={volClass(vol.accumulation_strength)}>
        <Link to={`/sepa/${row.symbol}#volume`} className="vol-link" title="Click for volume chart">
          {vol.accumulation_strength ?? '—'}
        </Link>
      </td>
      <td className="flow-cell">{flowChips.length ? flowChips : <span className="rv2-neutral">—</span>}</td>
      <td>
        <Link to={`/sepa/${row.symbol}#dual-momentum`} className={`dm-link ${dm12Class}`} title="Click for Dual Momentum details">
          {r12 !== null ? `${r12 > 0 ? '+' : ''}${r12.toFixed(1)}%` : '—'}
          {beatsSpy && <span className="dm-check" title="Beats SPY 12m"> ✓</span>}
        </Link>
      </td>
      <td>{renderValuationChip(row.symbol, enrich)}</td>
      <td>{renderInsiderChip(row.symbol, enrich)}</td>
      <td>
        {analyst
          ? (
            <AnalystPulseChip
              symbol={row.symbol}
              entry={analyst}
              onOpenDrill={() => onAnalystOpen?.(row.symbol)}
            />
          )
          : <span className="rv2-neutral">—</span>}
      </td>
    </tr>
  );
}

function renderValuationChip(symbol: string, enrich?: Enrich) {
  if (!enrich || !enrich.valuation || enrich.valuation.signal == null) {
    return <span className="rv2-neutral mono-sm">…</span>;
  }
  const sig = enrich.valuation.signal;
  const label = enrich.valuation.label ?? sig;
  const cls = sig === 'undervalued' ? 'val-under'
    : sig === 'fair'        ? 'val-fair'
    : sig === 'overvalued'  ? 'val-over'
    : '';
  const icon = sig === 'undervalued' ? '💰'
    : sig === 'fair'        ? '⚖️'
    : sig === 'overvalued'  ? '⚠️'
    : '';
  const peNum = asNum(enrich.valuation.forward_pe) ?? asNum(enrich.valuation.pe);
  const pegNum = asNum(enrich.valuation.peg);
  const tooltip = `${label}`
    + (peNum !== null ? ` · fwd P/E ${peNum.toFixed(1)}` : '')
    + (pegNum !== null ? ` · PEG ${pegNum.toFixed(2)}` : '');
  return (
    <Link to={`/sepa/${symbol}#fundamentals`} className={`val-chip ${cls}`} title={tooltip}>
      {icon} {label}
    </Link>
  );
}

function renderInsiderChip(symbol: string, enrich?: Enrich) {
  if (!enrich || !enrich.insider) {
    return <span className="rv2-neutral mono-sm">…</span>;
  }
  const cluster = enrich.insider.cluster_buy;
  const n = enrich.insider.unique_insiders_30d ?? 0;
  if (cluster) {
    return (
      <Link to={`/sepa/${symbol}#insider`} className="ins-chip ins-cluster" title={`${n} unique insiders bought in 30d — cluster buy signal`}>
        🟢 Cluster ({n})
      </Link>
    );
  }
  if (n > 0) {
    return (
      <Link to={`/sepa/${symbol}#insider`} className="ins-chip ins-some" title={`${n} insider${n === 1 ? '' : 's'} bought in 30d`}>
        {n} buyer{n === 1 ? '' : 's'}
      </Link>
    );
  }
  return <span className="rv2-neutral mono-sm">—</span>;
}

function colSortVal(r: SepaCandidate, k: SortKey, enrichment?: Map<string, Enrich>): number | string | null | undefined {
  const trend = r.trend ?? {} as any;
  const stage = r.stage ?? {} as any;
  const base = (r as any).base_count ?? {};
  const vol = (r as any).volume ?? {};
  const dm = (r as any).dual_momentum ?? {};
  const last = r.last_close ?? 0;
  switch (k) {
    case 'symbol':  return r.symbol;
    case 'score':   return r.score ?? -1;
    case 'rs':      return r.rs_rank ?? -1;
    case 'trend':   return trend.passed ?? -1;
    case 'stage':   return stage.stage ?? -1;
    case 'price':   return last;
    case 'day':     return r.day_change_pct ?? -999;
    case 'pct52w':  return trend.pct_below_high ?? 999;
    case 'vsMa50':  return trend.ma50  ? (last / trend.ma50  - 1) * 100 : -999;
    case 'vsMa200': return trend.ma200 ? (last / trend.ma200 - 1) * 100 : -999;
    case 'base':    return base.base_count ?? -1;
    case 'setup':   return r.entry_setup?.type ?? 'z';
    case 'adr':     return r.adr_pct ?? -1;
    case 'vol':     return VOL_RANK[vol.accumulation_strength ?? ''] ?? 0;
    case 'flow':    return (vol.accumulation_strength === 'distributing' ? -2 : 0)
                         + (vol.cmf_signal === 'outflow' ? -1 : vol.cmf_signal === 'inflow' ? 1 : 0);
    case 'dm12m':   return asNum(dm.return_12m) ?? -999;
    case 'plan':    return r.entry_setup ? (asNum(r.entry_setup.pivot) ?? 0) : -1;
    case 'valuation': {
      const e = enrichment?.get(r.symbol);
      if (!e?.valuation) return -1;
      const sig = e.valuation.signal;
      // Undervalued > Fair > Overvalued > unknown
      return sig === 'undervalued' ? 3 : sig === 'fair' ? 2 : sig === 'overvalued' ? 1 : 0;
    }
    case 'insider': {
      const e = enrichment?.get(r.symbol);
      if (!e?.insider) return -1;
      const cluster = e.insider.cluster_buy ? 100 : 0;
      const n = e.insider.unique_insiders_30d ?? 0;
      return cluster + n;
    }
  }
}

const CSS = `
.sepav2-page { padding: 16px 24px 32px; color: var(--text, #e6e7eb); background: var(--bg, #0f1115); min-height: 100vh; font: 13px/1.4 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif; }
.sepav2-counts { display: flex; gap: 28px; padding: 12px 0; color: var(--mute, #8a8f9c); font-size: 13px; }
.sepav2-counts b { color: var(--gold, #d4a85f); font-family: "SF Mono", Menlo, monospace; font-size: 18px; font-weight: 600; }
.sepav2-counts__reset { margin-left: auto; font-size: 12px; color: var(--amber, #e8b25b); }
.sepav2-msg { padding: 12px; color: var(--mute, #8a8f9c); }
.sepav2-err { color: var(--red, #e26b6b); }
.sepav2-tablewrap { overflow-x: auto; margin-top: 8px; }
.sepav2-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.sepav2-th { text-align: left; color: var(--mute, #8a8f9c); font-weight: 500; border-bottom: 1px solid var(--line, #2a2f3a); padding: 8px 10px; font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; cursor: pointer; user-select: none; white-space: nowrap; }
.sepav2-th:hover { color: var(--text, #e6e7eb); }
.sepav2-th--active { color: var(--gold, #d4a85f); }
.sepav2-th__arrow { margin-left: 4px; }
.sepav2-table td { padding: 10px; border-bottom: 1px solid var(--line, #2a2f3a); font-family: "SF Mono", Menlo, monospace; white-space: nowrap; }
.sepav2-row:hover td { background: var(--panel, #161a22); }
.sepav2-row--buyable td { background: rgba(74,210,154,0.06); }
.sepav2-row--buyable:hover td { background: rgba(74,210,154,0.10); }
.sepav2-star { color: var(--green, #4ad29a); margin-right: 4px; }
.sepav2-sym { font-weight: 600; }
.sepav2-symlink { color: var(--gold, #d4a85f); text-decoration: none; }
.sepav2-symlink:hover { text-decoration: underline; }
.sepav2-name { color: var(--mute, #8a8f9c); font-size: 11px; font-family: inherit; font-weight: 400; margin-top: 2px; }
.sepav2-rating-pill { margin-left: 8px; font-size: 10px; font-weight: 600; }
.tp-full { color: var(--green, #4ad29a); font-weight: 600; }
.tp-part { color: var(--amber, #e8b25b); }
.up   { color: var(--green, #4ad29a); }
.down { color: var(--red, #e26b6b); }
.rv2-strong { color: var(--green, #4ad29a); font-weight: 600; }
.rv2-buy { color: var(--green, #4ad29a); }
.rv2-watch { color: var(--amber, #e8b25b); }
.rv2-neutral { color: var(--mute, #8a8f9c); }
.rv2-avoid { color: var(--red, #e26b6b); }
.sv2-2 { color: var(--green, #4ad29a); }
.sv2-3 { color: var(--amber, #e8b25b); }
.sv2-4 { color: var(--red, #e26b6b); }
.sv2-1 { color: var(--mute, #8a8f9c); }
.vv2-strong { color: var(--green, #4ad29a); font-weight: 600; }
.vv2-up { color: var(--green, #4ad29a); }
.vv2-down { color: var(--red, #e26b6b); }
.vv2-mute { color: var(--mute, #8a8f9c); }
.sepav2-empty { padding: 32px; text-align: center; color: var(--mute, #8a8f9c); font-family: inherit; }

/* Setup pills — purple for Power Play, cyan for VCP — match V1 card styling */
.setup-pill { display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; letter-spacing: 0.02em; white-space: nowrap; }
.setup-pp  { background: rgba(168, 85, 247, 0.15); color: #c084fc; border: 1px solid rgba(168, 85, 247, 0.35); }
.setup-vcp { background: rgba(34, 211, 238, 0.15); color: #67e8f9; border: 1px solid rgba(34, 211, 238, 0.35); }

/* Trade plan cell — entry → stop with % risk badge */
.plan-cell { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; }
.plan-buy { color: var(--green, #4ad29a); font-weight: 600; }
.plan-arrow { color: var(--mute, #8a8f9c); }
.plan-stop { color: var(--red, #e26b6b); }
.plan-risk { color: var(--amber, #e8b25b); background: rgba(232, 178, 91, 0.12); padding: 1px 6px; border-radius: 3px; font-size: 11px; }
.plan-empty { color: var(--mute, #8a8f9c); }

/* Flow chips — distributing, outflow (whale), inflow */
.flow-cell { display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }
.flow-chip { display: inline-flex; align-items: center; gap: 3px; padding: 2px 6px; border-radius: 3px; font-size: 11px; font-weight: 500; white-space: nowrap; }
.flow-distrib { background: rgba(226, 107, 107, 0.12); color: #f87171; border: 1px solid rgba(226, 107, 107, 0.3); }
.flow-outflow { background: rgba(245, 158, 11, 0.12); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.3); }
.flow-inflow  { background: rgba(74, 210, 154, 0.12); color: #4ad29a; border: 1px solid rgba(74, 210, 154, 0.3); }

/* Dual-momentum checkmark when beats_spy is true */
.dm-check { color: var(--green, #4ad29a); font-size: 11px; margin-left: 4px; }

/* Clickable chip links — match the existing chip styling but underline on hover */
.plan-link, .vol-link, .dm-link { text-decoration: none; color: inherit; }
.plan-link:hover, .vol-link:hover, .dm-link:hover { text-decoration: underline; opacity: 0.9; }
.flow-chip { text-decoration: none; cursor: pointer; }
.flow-chip:hover { filter: brightness(1.15); }
.setup-pill { cursor: pointer; text-decoration: none; }
.setup-pill:hover { filter: brightness(1.15); }

/* Valuation chip — undervalued (green) / fair (amber) / overvalued (red) */
.val-chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 3px; font-size: 11px; font-weight: 500; text-decoration: none; white-space: nowrap; cursor: pointer; }
.val-chip:hover { filter: brightness(1.15); }
.val-under { background: rgba(74, 210, 154, 0.12); color: #4ad29a; border: 1px solid rgba(74, 210, 154, 0.3); }
.val-fair  { background: rgba(232, 178, 91, 0.12); color: #e8b25b; border: 1px solid rgba(232, 178, 91, 0.3); }
.val-over  { background: rgba(226, 107, 107, 0.12); color: #f87171; border: 1px solid rgba(226, 107, 107, 0.3); }

/* Insider chip — cluster (green, prominent) / some buyers / none */
.ins-chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 3px; font-size: 11px; font-weight: 500; text-decoration: none; white-space: nowrap; cursor: pointer; }
.ins-chip:hover { filter: brightness(1.15); }
.ins-cluster { background: rgba(74, 210, 154, 0.18); color: #4ad29a; border: 1px solid rgba(74, 210, 154, 0.5); font-weight: 600; }
.ins-some    { background: rgba(122, 169, 230, 0.12); color: #7aa9e6; border: 1px solid rgba(122, 169, 230, 0.3); }
.mono-sm { font-size: 11px; font-family: "SF Mono", Menlo, monospace; }
`;

export default SepaV2Page;
