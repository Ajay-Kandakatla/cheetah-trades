/* 🚀 Explosive Growth — the 100%/100% screen.
 *
 * Ajay 2026-09-11: "tell me which new ones are blowing up? in Sales by 100% or
 * more and 100 growth Quarter over Quarter ... I wanna know when ever these are
 * in demand, separately just trackers ... this is outside of regular supply and
 * demand" · "remove the 700M rule for this page" · "I want real growing stocks
 * like AXTI and SABR with genuine sales".
 *
 * THIS BOARD HAS NO CAP FLOOR — his explicit call. The trading engine still
 * has one ($2 a share, $700M known cap, trading/safety_floor.py), so a row can
 * legitimately appear here and be unbuyable there. That is never silent: the
 * backend hands every row a `warnings` list and this table prints it, with ⛔
 * for "the engine will refuse this" and ⚠️ for "look before you size it".
 *
 * The backend owns every number (growth/tracker.py). Nothing here re-screens.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { balanceRead, passesDebtFilter,
         type DebtTier } from '../lib/balanceRead';
import { API } from '../lib/apiBase';
import { TickerLink } from './TickerLink';
import {
  DEFAULT_SORT, DEFAULT_DIR, SORT_LABEL, arrow, initialDir, sortRows,
} from '../lib/growthSort';
import type { GrowthSortKey, SortDir } from '../lib/growthSort';
import { SignalWatchButton } from './SignalWatchButton';
import { PromoOriginChip } from './PromoOriginChip';
import { ShortInterestChip } from './ShortInterestChip';
import { AnalystTargetChip } from './AnalystTargetChip';
import { ExplosiveChip } from './ExplosiveChip';
import { EnterableChip } from './EnterableChip';
import { BandStructureChip } from './BandStructureChip';
import { EarningsFreshChip, type EarningsFresh } from './EarningsFreshChip';
import { HiddenCount } from './HiddenCount';
import { useEnterableFilter, useEnterablePartition } from '../hooks/useEnterableFilter';
import { ExplosiveFirstToggle } from './ExplosiveFirstToggle';
import { useBounceRoom } from '../hooks/useBounceRoom';
import { useExplosiveOrder } from '../hooks/useExplosiveOrder';
import { metricCells } from '../lib/boardMetrics';
import { SINCE_REPORT_HEAD, sinceReportCell, sinceReportCoverage,
         type SinceReport, type SinceReportSummary } from '../lib/sinceReport';
import { CapitalQualityChips, CapitalQualityHidden, CapitalQualityNote } from './CapitalQualityChips';
import { FOCUS_PARAM, STAGE_LABEL, hiddenArrivals, newOnlyHiddenLine, newRowCounts, parseFocus,
         type GrowthArrival, type HideStage, type StageCode } from '../lib/growthArrivals';
import { newestFirstSeen } from '../lib/growthArrivalsFresh';
import { StudyNote } from './StudyNote';
import { RvolCells, RvolCrossedLine, RvolFoldLines, RvolHeadCells, RvolNote } from './RvolObsCells';
import { RVOL_COLS, rvolBlock, rvolFault } from '../lib/rvolObs';
import { QUALITY_HEAD, componentKeys, componentStats, gradeCell, partitionCapital,
         readOf as capitalReadOf, visibleComponentCounts, visibleCounts,
         type CapitalQuality, type CapitalQualitySummary } from '../lib/capitalQuality';

export type GrowthZone = {
  missing?: boolean; in_band?: boolean; intact?: boolean | null;
  order_block?: boolean; zone_date?: string | null;
  band?: { lo: number; hi: number; touches?: number | null } | null;
};
export type GrowthRow = {
  symbol: string; name?: string | null;
  sector?: string | null; industry?: string | null;
  price?: number | null; market_cap?: number | null;
  avg_dollar_vol?: number | null; liquid?: boolean;
  promo_tagged?: boolean;
  sales_growth_pct?: number | null; sales_prior_pct?: number | null;
  sales_tier?: string | null; sales_accelerating?: boolean | null;
  consecutive_growth_q?: number | null;
  q_eps_growth_pct?: number | null; eps_prior_pct?: number | null;
  npm_latest_pct?: number | null; npm_expanding?: boolean | null;
  inst_ownership_pct?: number | null;
  // The CPA columns (Ajay 2026-09-13). Backend sepa/board_metrics.py attaches
  // these at READ time, not build time — this board rebuilds weekly and the
  // balance-sheet cache refreshes every 36h.
  shares_yoy_pct?: number | null;
  shares_yoy_reason?: string | null;
  shares_yoy_period?: string | null;
  cash?: number | null; debt?: number | null;
  cash_minus_debt?: number | null;
  ev_sales?: number | null; fcf_yield?: number | null;
  balance_meaningful?: boolean | null;
  zone?: GrowthZone; warnings?: string[];
  /* "just reported" (Ajay 2026-09-17). A CALENDAR FACT attached at READ time by
   * growth/earnings_fresh.py — it orders, filters and gates nothing. `known:
   * false` means NO REPORT DATE ON FILE, which is not the same as "did not
   * report": 16 of the 21 live rows were in that state the day this shipped. */
  earnings_fresh?: EarningsFresh;
  /* 📅 "since the report" (Ajay 2026-09-21). The return from the close of the
   * first session the market could trade on the latest reported quarter to
   * the latest cached close. A FACT between two dates — attached at READ time
   * by sepa/since_report.py; it sorts, filters and gates nothing. */
  since_report?: SinceReport;
  /* 💎 "very less capital and hi ROI" (Ajay 2026-09-22). The balance-sheet
   * read attached at READ time by growth/capital_quality.py — it sorts nothing,
   * gates nothing and is NOT measured. A chip below can hide rows that FAIL one
   * of its questions; nothing hides a row it could not answer. */
  capital_quality?: CapitalQuality;
  as_of?: string | null;
  // The PERIOD the growth legs are measured on (2026-09-14 review fixes).
  // `period` is the fiscal quarter at slot 0 of the cached series ("FY2026
  // Q2"); the age and the stale verdict exist only when the backend could
  // date the quarter end, and are null otherwise — never guessed.
  period?: string | null;
  period_end?: string | null;
  period_age_days?: number | null;
  period_stale?: boolean | null;
  // Set on the legs themselves: the pair of quarters is not a year apart, or
  // the year-ago revenue base was <= 0. Neither row qualifies for the board;
  // if one is ever rendered it must not look clean.
  period_mismatch?: boolean;
  base_negative?: boolean;
  /* ✨ Arrivals (Ajay 2026-10-12: "special emphasis wiht a tag ... also in the
   * explosive growth too"). SERVED by growth/arrivals.py off the one
   * `growth_seen` ledger — a LIST EVENT, never a signal; it sorts, filters and
   * gates nothing. The tag renders only when both are present. */
  is_new?: boolean;
  first_seen?: string | null;
};
export type GrowthIndustry = {
  group: string; n: number;
  median_sales_growth_pct?: number | null;
  median_eps_growth_pct?: number | null;
  symbols: string[];
};
export type GrowthGroup = {
  group: string; n: number;
  /** how many SCANNED names sit in this sector — the denominator that turns
   *  "9 names" into "9 of 493", which is the point of the grouping */
  n_scanned?: number | null;
  hit_rate_pct?: number | null;
  median_sales_growth_pct?: number | null;
  median_eps_growth_pct?: number | null;
  industries: GrowthIndustry[];
  symbols: string[];
};
export type GrowthPayload = {
  rows: GrowthRow[]; n: number; built_at?: string | null;
  /* The screen's own row cap, and whether this build hit it. At the cap the
   * list is the SALES-GROWTH top N, so a demand sort ranks within that cut and
   * an intact name past it is ABSENT, not merely low. Never true today (29 of
   * 300) — carried anyway, because a cap the reader cannot see is exactly how a
   * truncated list reads as a complete one. */
  max_rows?: number; capped?: boolean;
  groups?: GrowthGroup[];
  screen?: {
    min_sales_growth_pct?: number; min_eps_growth_pct?: number;
    min_prior_sales_pct?: number; cap_floor?: number | null;
    universe_mode?: string;
  };
  /* The board's OWN just-reported read. Never another board's verdict banner. */
  earnings_fresh_summary?: {
    window_days?: number; n?: number; n_fresh?: number;
    n_known?: number; n_unknown?: number; as_of?: string | null;
    most_recent?: { symbol: string; reported_on: string; days_ago: number } | null;
    source?: string;
  } | null;
  /* 📅 Coverage + the board's own honesty line for the since-the-report
   * column. Served whole — no number in it is composed here. */
  since_report_summary?: SinceReportSummary | null;
  /* 💎 The quality read's own coverage, per-question hide counts and its
     NOT-MEASURED sentence. Served whole — no number and no clause of that
     sentence is composed here. */
  capital_quality_summary?: CapitalQualitySummary | null;
  /* ✨ The arrivals read, served whole (growth/arrivals.summary): the list in
   * board order, its count, the window and the measured honesty line. No
   * number in that line is composed here. */
  arrivals?: GrowthArrival[];
  arrivals_n?: number;
  arrivals_note?: string | null;
  new_days?: number | null;
  disclaimer?: string;
  /* MEASURED 2026-09-21 (his #1 "yes"): the 100/100 screen's own forward
   * record, SERVED whole by growth/screen_measured.py — headline above the
   * fold, the numbers under it. Not one number of it is typed in this file. */
  screen_measured?: { headline: string; body: string } | null;
  /* Relative volume beside the rows (Ajay 2026-12-30: "include ALL current
   * Explosive Growth board stocks"). SERVED whole; lib/rvolObs.ts reads it. It
   * sorts, filters and gates nothing. Absent on an older API. */
  rvol?: unknown;
};

/** A missing number prints an em-dash. NEVER a zero — a blank fundamental and
 *  a flat quarter are different facts and must not look alike. */
function pct(v?: number | null, digits = 0): string {
  return v == null || Number.isNaN(v) ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(digits)}%`;
}

/** The fiscal quarter both growth legs are measured on, printed under Sales
 *  YoY so period-vs-cadence can be checked from the surface (2026-09-14).
 *  Blank is an em-dash. The age prints only when the backend could date the
 *  quarter end; ⚠️ means a newer report is past due by the backend's own
 *  period_freshness rule — no day-count is typed here. */
export function periodCell(r: GrowthRow): { text: string; tone: string; title: string } {
  if (!r.period) {
    return { text: '—', tone: 'eg-dim',
             title: 'No fiscal period on file for these growth legs.' };
  }
  const age = typeof r.period_age_days === 'number' && !Number.isNaN(r.period_age_days)
    ? ` · ${Math.round(r.period_age_days)}d` : '';
  if (r.period_stale) {
    return { text: `⚠️ ${r.period}${age}`, tone: 'eg-warn',
             title: `Sales YoY and Q EPS are measured on ${r.period}, and a newer report is past due — these legs may be stale.` };
  }
  return { text: `${r.period}${age}`, tone: 'eg-dim',
           title: `Sales YoY and Q EPS are measured on ${r.period} against the same quarter a year earlier.` };
}

/** Flags the backend sets on the legs themselves (2026-09-14): a year-ago
 *  revenue base at or below zero, and a pair of quarters that are not a year
 *  apart. Such a row does not qualify, so these only appear if one is ever
 *  rendered — and then it must never look clean. */
export function legFlags(r: GrowthRow): string[] {
  const out: string[] = [];
  if (r.base_negative) {
    out.push('⚠️ year-ago revenue base was ≤ 0 — the sales growth % is arithmetic, not growth');
  }
  if (r.period_mismatch) {
    out.push('⚠️ growth legs compare quarters that are not a year apart');
  }
  return out;
}
/** A row's tickers as clickable links, richest sales growth first.
 *
 *  Ajay 2026-09-12: "I need them to be clickable in to tickers and pick the
 *  top 10 in each sector." Capped at 10 by the BACKEND (growth/api.TOP_N_SYMBOLS)
 *  so the payload never balloons; `total` is the true count, so a truncated row
 *  says "+N more" rather than silently under-reporting the sector.
 *
 *  The ★ is suppressed: ten stars in one line is noise, and every name is one
 *  click from its own page where the star lives. */
function SymStrip({ syms, total }: { syms: string[]; total: number }) {
  const more = Math.max(0, total - syms.length);
  if (!syms.length) return <span className="eg-dim">—</span>;
  return (
    <span className="eg-ind-syms">
      {syms.map((sym, i) => (
        <span key={sym}>
          {i > 0 && ', '}
          <TickerLink ticker={sym} fromLabel="Explosive Growth"
                      className="eg-sym" showWatchlist={false} />
        </span>
      ))}
      {more > 0 && <span className="eg-dim"> +{more} more</span>}
    </span>
  );
}

function cap(v?: number | null): string {
  if (v == null || Number.isNaN(v)) return '—';
  if (v >= 1e12) return `$${(v / 1e12).toFixed(2)}T`;
  if (v >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
  return `$${(v / 1e6).toFixed(0)}M`;
}
function money(v?: number | null): string {
  return v == null || Number.isNaN(v) ? '—' : `$${v.toFixed(2)}`;
}

/** READY only when the band floor has never been pierced — the one gate that
 *  measured (+8.6pp over 31,861 events). In-band with a pierced floor is a
 *  different, worse situation and must not read the same. */
function demandCell(z?: GrowthZone): { text: string; tone: string; title: string } {
  if (!z || z.missing) {
    return { text: 'no bands', tone: 'eg-dim',
             title: 'Outside the scan universe, so there is no zone read at all — blank, not empty.' };
  }
  if (!z.in_band) {
    return { text: 'out', tone: 'eg-dim', title: 'Not inside a demand band today.' };
  }
  if (z.intact === true) {
    return { text: '🧲 intact', tone: 'eg-good',
             title: 'Inside a demand band whose floor has never been pierced — the only gate that measured (+8.6pp win over 31,861 events).' };
  }
  if (z.intact === false) {
    return { text: 'in band, pierced', tone: 'eg-warn',
             title: 'Inside the band, but the floor has been pierced in the sweep window. The intact-floor edge does not apply here.' };
  }
  // Surfaced by the 2026-09-12 demand sort: the band is real but the floor
  // gate never answered (it throws and is logged at debug). This used to print
  // as "in band, pierced", which states a fact nobody checked. It is UNKNOWN,
  // and it sorts with the other unknowns — last in both directions.
  return { text: 'in band, floor ?', tone: 'eg-dim',
           title: 'Inside a demand band, but the floor-held check did not answer for this name — unknown, not pierced.' };
}

/* 📈 Bonde's sales tier, on a 🚀 growth row.
 *
 * Ajay 2026-09-20: "Especially this in Bondes. I think bondes and explosive
 * growth are hand in hand." The 📈 Bonde board already renders a 🚀 GrowthChip
 * on every row; this is the leg that was missing.
 *
 * DELIBERATELY NOT "the same number on the Bonde tab". It is the tier off the
 * SAME quarterly series in the SAME research cache this board screens on — but
 * the Bonde tab reads the latest SCAN, and the two populations differ for
 * reasons that have nothing to do with the data: IPI / EVC / FF sit outside the
 * scan's `full` universe (the growth board screens `broad`), and a name the
 * scan has not enriched yet is tier-pending there while this board already has
 * its number. Claiming identity would be a promise the boards cannot keep;
 * claiming the same SOURCE is exactly true.
 *
 * Renders nothing outside Bonde's three published tiers (GrowthChip pattern) —
 * "weak", "declining", "unknown" and null are silence, not a chip.
 */
export type StagedFilterOpts = {
  onlyBuyable: boolean; onlyDemand: boolean;
  sector: string | null; debtTier: DebtTier | null;
  /** ✨ new only (2026-10-12, his #2). Absent = OFF, like every sibling. */
  onlyNew?: boolean;
};
export type StagedFilter = {
  rows: GrowthRow[];
  kept: ReadonlyMap<StageCode, ReadonlySet<string>>;
  /** HOW MANY each ON stage dropped, from the ARRAY lengths before and after
   *  it — never from `kept` set sizes, which undercount a duplicated symbol.
   *  `kept` answers WHICH (attribution); this answers how many. */
  dropped: ReadonlyMap<StageCode, number>;
};

/** The board's four local filters, in the board's own order, each predicate
 *  MOVED verbatim from the old single `sortedRows` memo (2026-10-12 split).
 *  `kept` holds an entry ONLY for a stage that is ON — an OFF stage drops
 *  nothing and must never be blamed for hiding a row. Pure: the input array is
 *  never mutated, and nothing here sorts. */
export function stagedFilter(rows: readonly GrowthRow[], o: StagedFilterOpts): StagedFilter {
  let r = [...rows];
  const kept = new Map<StageCode, ReadonlySet<string>>();
  const dropped = new Map<StageCode, number>();
  let before = r.length;
  if (o.onlyBuyable) {
    before = r.length;
    r = r.filter((x) => !(x.warnings ?? []).some((w) => w.startsWith('⛔')));
    kept.set('refused', new Set(r.map((x) => x.symbol)));
    dropped.set('refused', before - r.length);
  }
  if (o.onlyDemand) {
    before = r.length;
    r = r.filter((x) => x.zone?.in_band && x.zone?.intact);
    kept.set('demand', new Set(r.map((x) => x.symbol)));
    dropped.set('demand', before - r.length);
  }
  if (o.sector) {
    before = r.length;
    r = r.filter((x) => (x.sector || '(unmapped)') === o.sector);
    kept.set('sector', new Set(r.map((x) => x.symbol)));
    dropped.set('sector', before - r.length);
  }
  if (o.debtTier) {
    const tier = o.debtTier;
    before = r.length;
    r = r.filter((x) => passesDebtFilter(x, tier));
    kept.set('debt', new Set(r.map((x) => x.symbol)));
    dropped.set('debt', before - r.length);
  }
  /* ✨ new only — the SERVED flag and nothing else: a row whose `is_new` is
   * missing (an older payload) is NOT new, and the count line says so. */
  if (o.onlyNew) {
    before = r.length;
    r = r.filter((x) => x.is_new === true);
    kept.set('new', new Set(r.map((x) => x.symbol)));
    dropped.set('new', before - r.length);
  }
  return { rows: r, kept, dropped };
}

const BONDE_TIERS = new Set(['explosive', 'strong', 'steady']);

export function BondeTierChip({ tier, className = 'cm-badge' }:
                              { tier?: string | null; className?: string }) {
  const t = String(tier ?? '').toLowerCase();
  if (!BONDE_TIERS.has(t)) return null;
  return (
    <span className={`${className} ${className}-growth`}
          title={"Bonde's sales tier off the same quarterly series this board "
                 + 'screens (research cache) — explosive ≥100% / strong ≥25% / '
                 + 'steady ≥5% (docs/sepa/sales_confidence_methodology.md).'}>
      {`📈 Bonde: ${t}`}
    </span>
  );
}

export function ExplosiveGrowth() {
  const [data, setData] = useState<GrowthPayload | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [onlyBuyable, setOnlyBuyable] = useState(false);
  const [onlyDemand, setOnlyDemand] = useState(false);
  /* ✨ new only (Ajay 2026-10-12, his #2 "yes"). OFF by default and plain
   * state like its siblings — no URL param, no localStorage. It keeps rows the
   * ledger served as new; it sorts nothing and moves no other control. */
  const [onlyNew, setOnlyNew] = useState(false);
  const [explosiveFirst, setExplosiveFirst] = useState(false);
  // Ajay 2026-09-14: "I do not want them to have any debt." The tiers stay
  // relative to the company's own cash (a literal debt===0 filter returns
  // ZERO of 29 rows — see balanceRead.ts). Ajay 2026-10-07: "can you default
  // this to show everything" — so it opens at null (every row) and the debt
  // tiers are a pick, not the default.
  const [debtTier, setDebtTier] = useState<DebtTier | null>(null);
  const [sector, setSector] = useState<string | null>(null);
  /* 💎 Ajay 2026-09-22: "quality like very less capital and hi ROI".
   *
   * EMPTY — every quality chip ships OFF (as `debtTier` above now does too,
   * 2026-10-07). `debtTier` once opened at "net cash" because that tier still
   * held most of the board; here the measurement on the live
   * board 2026-09-22 was that stacking the definitional cuts leaves 2 of 21
   * names (NVDA, TER) and that only 3 of 21 fail nothing at all. Every one of
   * these questions is a real cut, so any default ON hides rows on first paint
   * — and the served `hides_n` on each chip says exactly how many, before he
   * clicks. Nothing is on until he asks for it. */
  const [quality, setQuality] = useState<ReadonlySet<string>>(() => new Set<string>());
  const toggleQuality = useCallback((key: string) => {
    setQuality((prev) => {
      const next = new Set(prev);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  }, []);
  const clearQuality = useCallback(() => setQuality(new Set<string>()), []);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  // Ajay 2026-09-12: "sort this by demand intact". The board OPENS on demand
  // now — the four names at an intact floor were ranked 5th to 20th by sales
  // growth and you had to hunt for them.
  const [sortKey, setSortKey] = useState<GrowthSortKey>(DEFAULT_SORT);
  const [sortDir, setSortDir] = useState<SortDir>(DEFAULT_DIR);
  /* ✨ ?focus=SYM (the Chart Maps strip's chip link) — with the 08:08 push's
   * existing `&symbol=SYM` as the fallback, so that deep link lands on its row
   * too. `focus` wins when both are present. It highlights and scrolls; it
   * never sorts and never changes a filter. When his ON filters would hide the
   * focused row, that ONE row is drawn anyway, on top, marked (his #6 "yes",
   * 2026-10-12) — see the exemption block below. */
  const [params] = useSearchParams();
  const focus = parseFocus(params.get(FOCUS_PARAM) ?? params.get('symbol'));
  const scrolledFor = useRef<string | null>(null);
  useEffect(() => { if (!focus) scrolledFor.current = null; }, [focus]);
  /** Scroll the focused row into view ONCE per focus value — a re-render, a
   *  sort or a filter toggle that remounts the row never scrolls again. jsdom
   *  has no scrollIntoView, hence the optional call. */
  const focusRef = useCallback((el: HTMLTableRowElement | null) => {
    if (!el || !focus || scrolledFor.current === focus) return;
    scrolledFor.current = focus;
    el.scrollIntoView?.({ block: 'center' });
  }, [focus]);

  /** A new column opens at its interesting end; the live column flips. */
  const clickSort = useCallback((k: GrowthSortKey) => {
    setSortKey((prev) => {
      if (prev === k) { setSortDir((d) => (d === 'desc' ? 'asc' : 'desc')); return prev; }
      setSortDir(initialDir(k));
      return k;
    });
  }, []);

  const load = useCallback(async (refresh = false) => {
    refresh ? setBusy(true) : setLoading(true);
    try {
      const res = await fetch(`${API}/growth/${refresh ? 'refresh' : 'board'}`,
                              refresh ? { method: 'POST' } : undefined);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData(await res.json());
      setErr(null);
    } catch (e) {
      setErr(String((e as Error)?.message ?? e));
    } finally {
      setLoading(false); setBusy(false);
    }
  }, []);

  useEffect(() => { void load(false); }, [load]);

  /* The four local filters, staged (2026-10-12): the predicates live in
   * `stagedFilter` above, and each ON stage reports what it kept so the ✨
   * hidden line can say which control dropped a new name — never re-typed. */
  const staged = useMemo(
    () => stagedFilter(data?.rows ?? [], { onlyBuyable, onlyDemand, sector, debtTier, onlyNew }),
    [data, onlyBuyable, onlyDemand, sector, debtTier, onlyNew],
  );
  // Sort LAST, on the filtered set: every row the screen returned is in this
  // payload (29 of a 300 cap), so unlike the 🔥 Hottest board this is a
  // complete ordering and needs no round-trip.
  // (`r` = the FILTERED rows; contracts.mjs pins `sortRows(r, sortKey, sortDir)`.)
  const sortedRows = useMemo(() => {
    const r = staged.rows;
    return sortRows(r, sortKey, sortDir);
  }, [staged.rows, sortKey, sortDir]);

  /* 🧨 This board renders its own table and was skipped by the 🚀 growth
   * contract on purpose (it IS the growth list) — the explosive read is a
   * different question, so the chip and the opt-in ordering mount here like
   * anywhere else. ONE bounce-room POST for the rows on screen. */
  const rowSymbols = useMemo(() => sortedRows.map((r) => r.symbol).filter(Boolean), [sortedRows]);
  const room = useBounceRoom(rowSymbols);
  const rows = useExplosiveOrder(sortedRows, (r) => r.symbol, room.map, explosiveFirst);
  /* 🎯 The enterable cut (2026-09-15). A 100/100 grower sitting nowhere near a
   * demand band is exactly the row he asked to stop seeing on an entry board —
   * and the count line below says how many went, and why. */
  const { enterableOnly, kind, setEnterableOnly, ignoreReasons, toggleReason } = useEnterableFilter();
  const part = useEnterablePartition(rows, (r) => r.symbol, room.map, enterableOnly);

  /* 💎 The quality cut (Ajay 2026-09-22), applied AFTER the enterable
   * partition so that line keeps counting exactly what it counts today — each
   * filter reports its own stage, and neither borrows the other's number.
   *
   * Rule #10: this changes NOTHING about what the board selects. The 100/100
   * screen, its ordering, its cohorts and its gates are untouched; a chip
   * decides what is DRAWN, and only while it is lit. */
  const cqs = data?.capital_quality_summary ?? null;
  const qKeys = useMemo(() => componentKeys(cqs), [cqs]);
  const qpart = useMemo(
    () => partitionCapital(part.rows, (r) => capitalReadOf(r), quality, qKeys),
    [part.rows, quality, qKeys],
  );
  /* ✨ The focus exemption (his #6 "yes", 2026-10-12). When ?focus= names a
   * row his ON filters hide, that ONE row is drawn on top, marked — and no
   * filter is changed or persisted. The counts every line prints come from the
   * SAME two engines run once more over the rows WITHOUT the focus row, so the
   * exempt row is never double-counted and every per-reason / per-key number
   * stays the engine's own (no arithmetic on its output). Hooks are called
   * unconditionally; the second partition is enabled only while a focus row
   * exists, so the no-focus path costs one inert pass. */
  const focusRow = focus ? (data?.rows ?? []).find((r) => r.symbol === focus) ?? null : null;
  const rowsSansFocus = useMemo(
    () => (focusRow ? rows.filter((r) => r.symbol !== focus) : rows),
    [rows, focusRow, focus],
  );
  const partSans = useEnterablePartition(rowsSansFocus, (r) => r.symbol, room.map,
                                         enterableOnly && !!focusRow);
  const qpartSans = useMemo(
    () => partitionCapital(partSans.rows, (r) => capitalReadOf(r), quality, qKeys),
    [partSans.rows, quality, qKeys],
  );
  const focusHidden = !!focusRow && !qpart.rows.some((r) => r.symbol === focus);
  const drawn = focusHidden && focusRow ? [focusRow, ...qpart.rows] : qpart.rows;
  const partShown = focusHidden ? partSans : part;
  const qpartShown = focusHidden ? qpartSans : qpart;
  const qStats = useMemo(() => componentStats(cqs), [cqs]);
  /* 💎 The chip counts are counted over the rows ACTUALLY BEING DRAWN, not off
   * the served whole-board summary. By this line the debt tier (when picked;
   * it opens at show everything since 2026-10-07), the enterable cut, the sector picker and the demand /
   * buyable checkboxes have all already run, and they OVERLAP this read: a
   * picked debt tier takes the levered names, which are the same rows that
   * fail `net_cash`. Served counts would have promised to hide rows that were
   * no longer on the board, and a click would have moved nothing — the
   * `debtTier` lesson at line 285 with a number attached. The verdicts are
   * still entirely the backend's; this only counts them. */
  const qReads = useMemo(() => part.rows.map((r) => capitalReadOf(r)), [part.rows]);
  const qCounts = useMemo(() => visibleComponentCounts(qReads, qKeys), [qReads, qKeys]);
  const qVisible = useMemo(() => visibleCounts(qReads, qKeys), [qReads, qKeys]);

  const groups = data?.groups ?? [];
  const ernote = data?.earnings_fresh_summary ?? null;
  const srs = data?.since_report_summary ?? null;
  const blockedN = (data?.rows ?? []).filter(
    (x) => (x.warnings ?? []).some((w) => w.startsWith('⛔'))).length;
  const demandN = (data?.rows ?? []).filter((x) => x.zone?.in_band && x.zone?.intact).length;
  const debtN = useMemo(() => {
    const rows = data?.rows ?? [];
    const n = (t: DebtTier) => rows.filter((x) => balanceRead(x).tier === t).length;
    return { free: n('debt-free'), netCash: n('net cash'),
             modest: n('modest'), levered: n('levered'), na: n('n/a') };
  }, [data]);

  /* ✨ "N new hidden by …" — each NEW name the drawn table lacks, blamed on the
   * FIRST of his controls that dropped it, in the board's own order. Built from
   * the sets the filters themselves produced (stagedFilter.kept, the enterable
   * partition, the quality partition); no predicate is re-typed. Only stages
   * that are ON appear, so an OFF control is never blamed. */
  const stages: HideStage[] = [...staged.kept].map(([code, kept]) => (
    { code, label: STAGE_LABEL[code], kept }));
  if (enterableOnly && kind !== 'n/a') {
    stages.push({ code: 'enterable', label: STAGE_LABEL.enterable,
                  kept: new Set(part.rows.map((r) => r.symbol)) });
  }
  if (quality.size > 0) {
    stages.push({ code: 'quality', label: STAGE_LABEL.quality,
                  kept: new Set(qpart.rows.map((r) => r.symbol)) });
  }
  const newSymbols = (data?.rows ?? [])
    .filter((r) => r.is_new === true && r.first_seen).map((r) => r.symbol);
  /* The exempt row is DRAWN, so it is not "hidden": the ✨ line leaves it out
   * and the marker line names the control instead. Attribution = the FIRST
   * stage that dropped it, the same rule the ✨ line uses. */
  const hid = hiddenArrivals(newSymbols.filter((x) => !(focusHidden && x === focus)), stages);
  const exempt = focusHidden && focus ? (hiddenArrivals([focus], stages)[0] ?? null) : null;
  const newCounts = newRowCounts(data?.rows ?? []);
  const hidByCode: { code: StageCode; label: string; n: number }[] = [];
  for (const h of hid) {
    const e = hidByCode.find((x) => x.code === h.code);
    if (e) e.n += 1; else hidByCode.push({ code: h.code, label: h.label, n: 1 });
  }
  const clearStage = (code: StageCode) => {
    if (code === 'refused') setOnlyBuyable(false);
    else if (code === 'demand') setOnlyDemand(false);
    else if (code === 'sector') setSector(null);
    else if (code === 'debt') setDebtTier(null);
    else if (code === 'new') setOnlyNew(false);
    else if (code === 'enterable') setEnterableOnly(false);
    else if (code === 'quality') clearQuality();
  };
  const focusMiss = !!focus && !(data?.rows ?? []).some((r) => r.symbol === focus);
  const arrivalsN = typeof data?.arrivals_n === 'number' ? data.arrivals_n : 0;

  if (loading) return <div className="eg-note">loading the growth board…</div>;
  if (err) return <div className="eg-note eg-err">⛔ {err}</div>;

  const s = data?.screen;
  const rv = rvolBlock(data?.rvol);

  return (
    <div className="eg-wrap">
      <div className="eg-head">
        <div>
          <b>🚀 {data?.n ?? 0} names</b> clear sales {pct(s?.min_sales_growth_pct)} AND
          {' '}quarterly EPS {pct(s?.min_eps_growth_pct)} year-over-year, with the prior
          {' '}quarter also growing.
        </div>
        <div className="eg-actions">
          <label className="eg-chk">
            <input type="checkbox" checked={onlyDemand}
                   onChange={(e) => setOnlyDemand(e.target.checked)} />
            at demand, floor intact ({demandN})
          </label>
          <label className="eg-chk">
            <input type="checkbox" checked={onlyBuyable}
                   onChange={(e) => setOnlyBuyable(e.target.checked)} />
            hide what the engine refuses ({blockedN})
          </label>
          {/* Always drawn (spec §0 #2): on an older payload with no arrival read
              it reads (0), and when ON its count line says every row it hid
              carries no arrival read and counts as not new. */}
          <label className="eg-chk"
                 title="Keeps only the names the ledger serves as new arrivals. Sorts nothing and changes no other control.">
            <input type="checkbox" checked={onlyNew} data-testid="growth-new-only"
                   onChange={(e) => setOnlyNew(e.target.checked)} />
            {STAGE_LABEL.new} ({newCounts.newN})
          </label>
          {/* Ajay 2026-09-14: "I do not want them to have any debt." A literal
              zero-debt test empties this board (0 of 29 qualify), so the tiers
              are relative to the company's own cash — see balanceRead.ts. */}
          <label className="eg-sel" title="Debt is graded against the company's own cash. Lenders and mortgage REITs are excluded rather than failed — leverage is how they earn.">
            <span>Debt</span>
            <select value={debtTier ?? 'all'}
                    onChange={(e) => setDebtTier(
                      e.target.value === 'all' ? null : (e.target.value as DebtTier))}>
              <option value="debt-free">no debt ({debtN.free})</option>
              <option value="net cash">no debt + net cash ({debtN.free + debtN.netCash})</option>
              <option value="modest">…through some debt ({debtN.free + debtN.netCash + debtN.modest})</option>
              <option value="all">show everything ({(data?.rows ?? []).length})</option>
            </select>
          </label>
          <ExplosiveFirstToggle checked={explosiveFirst} onChange={setExplosiveFirst} />
          <button className="eg-btn" disabled={busy} onClick={() => void load(true)}>
            {busy ? 'rebuilding…' : 'Rebuild now'}
          </button>
        </div>
      </div>

      {/* 💎 The quality chip row (Ajay 2026-09-22: "I need filter tab in
          explosive growth tab, whcih manage quality like very less capital and
          hi ROI").

          NOT A NEW TAB — the Rule #5 push-back. He asked for a tab; this board
          is 21 rows, and a second tab means the quality read can only be seen
          by leaving the growth numbers behind. It is one wrapping chip row
          directly under the chips already there, plus one column.

          Every chip is OFF, and every chip carries the count of what clicking
          it will actually do to the rows on screen. */}
      <CapitalQualityChips summary={cqs} counts={qCounts}
                           active={quality} onToggle={toggleQuality} />

      <div className="eg-note">
        <b>No market-cap floor on this board</b> — your call. Every other board and the
        trading engine use $700M, so a row marked ⛔ is real on this list and refused at
        the broker. {data?.disclaimer}
        {data?.built_at && <> Built {String(data.built_at).slice(0, 16).replace('T', ' ')} UTC.</>}
      </div>

      {/* MEASURED 2026-09-21 — the 100/100 screen's own forward record (his #1
          "yes"). FOLDED; headline and body are SERVED verbatim. Nothing when
          an older payload carries no read. */}
      {data?.screen_measured?.headline && data.screen_measured.body ? (
        <StudyNote id="growth-screen-measured" testId="growth-screen-measured"
                   headline={data.screen_measured.headline}
                   body={data.screen_measured.body} />
      ) : null}

      {/* ✨ Arrivals (Ajay 2026-10-12). FOLDED: the headline carries only the
          served count and window; the served measured note sits under the
          fold verbatim. Nothing when nothing arrived. */}
      {arrivalsN > 0 && (
        <StudyNote id="growth-arrivals-board" testId="growth-arrivals-line"
                   headline={`✨ ${arrivalsN} arrived in the last ${data?.new_days} days`}
                   body={data?.arrivals_note ?? null}
                   freshKey={newestFirstSeen(data?.arrivals ?? [])} />
      )}

      {/* Relative volume (2026-12-30): the served method lines, folded. */}
      {rv ? (
        <StudyNote id="growth-rvol-note" testId="growth-rvol-note" headline="Relative volume">
          <RvolFoldLines block={rv} />
        </StudyNote>
      ) : null}

      {/* 📣 "Just reported" (Ajay 2026-09-17). THIS BOARD'S OWN honesty line —
          it never borrows, and is never borrowed by, another board's measured
          verdict banner. Rendered ONLY when something is fresh or something is
          unknown: a permanent "0 of 21" strip on a tab this dense is clutter,
          while 16 names with no date on file is the real finding. */}
      {!!ernote && (ernote.n_fresh! > 0 || ernote.n_unknown! > 0) && (
        <div className="eg-note eg-ernote">
          📣 <b>Just reported — {ernote.n_fresh} of {ernote.n}</b> names on this board
          {' '}reported within <b>{ernote.window_days} days</b>
          {ernote.as_of ? ` (calendar read ${ernote.as_of})` : ''}.
          {!!ernote.n_unknown && (
            <> {ernote.n_unknown} names have <b>no report date on file</b> — that is
              {' '}unknown, not "did not report".</>
          )}
          {!!ernote.most_recent && (
            <> Most recent report on this board: <b>{ernote.most_recent.symbol},
              {' '}{ernote.most_recent.reported_on}</b> ({ernote.most_recent.days_ago} days ago).</>
          )}
          {' '}A calendar fact only: it changes no order, no filter and no gate; the
          {' '}100%/100% screen itself was measured 2026-09-21 — see the MEASURED line on
          {' '}this board.
        </div>
      )}

      {/* 📅 "Since the report" (Ajay 2026-09-21, item #3). ALWAYS rendered when
          the summary is served — this is the ask's honesty line, not a badge,
          and the clutter pin above applies to the just-reported strip only.
          Every number in it is SERVED (sepa/since_report.py, pinned to
          docs/research/board_growth_2026_09_21.md); nothing is typed here. */}
      {!!srs && (
        <div className="eg-note eg-since-note" data-testid="eg-since-note">
          📅 {sinceReportCoverage(srs)} — {srs.honesty}
          {' '}<span className="eg-dim">({srs.date_basis_note})</span>
        </div>
      )}

      {/* 💎 The quality read's honesty line. The NOT-MEASURED sentence inside
          it is SERVED (capital_quality.MEASURED_NOTE, pinned to MEASURED =
          False by backend test) and printed verbatim — nothing about what this
          grade predicts is typed on this page, because nobody has measured it.
          It sits with the board's other honesty lines and never borrows the
          measured banner of any board. */}
      <CapitalQualityNote summary={cqs} visible={qVisible} />

      {/* Sectors (Ajay 2026-09-11: "I wanna see the secorts in the growth.. To
          show that only some are growing"). The denominator is the point: 9 of
          493 Technology names is a different statement from "9 names". Same
          GICS axis the 🔥 Hottest tab groups by. Click a sector to filter the
          table; expand it for the industries underneath. */}
      {!!groups.length && (
        <div className="eg-groups">
          <div className="eg-groups-head">
            Sectors — how many of each sector's scanned names clear the screen.
            {' '}Med. sales is a median: at 2 or 3 names it is one name's number,
            not a sector read.
            {sector && (
              <button className="eg-btn eg-clear" onClick={() => setSector(null)}>
                clear filter ({sector})
              </button>
            )}
          </div>
          {/* Ajay 2026-09-12: "What are these nymbers no headers". Every column
              in this tree was unlabelled — "9 of 493 / 1.8% / +144.0%" reads as
              three unrelated numbers without them. */}
          <div className="eg-grp-row eg-grp-cols" aria-hidden="true">
            <span />
            <span>Sector</span>
            <span className="eg-grp-n">Qualified</span>
            <span className="eg-num">Hit rate</span>
            <span className="eg-num">Med. sales</span>
          </div>
          {groups.map((g) => {
            const isOpen = !!open[g.group];
            return (
              <div key={g.group} className="eg-grp">
                <div className={`eg-grp-row${sector === g.group ? ' is-on' : ''}`}>
                  <button className="eg-twist"
                          aria-label={isOpen ? 'collapse' : 'expand'}
                          onClick={() => setOpen((o) => ({ ...o, [g.group]: !isOpen }))}>
                    {isOpen ? '▾' : '▸'}
                  </button>
                  <button className="eg-grp-name"
                          onClick={() => setSector(sector === g.group ? null : g.group)}>
                    {g.group}
                  </button>
                  <span className="eg-grp-n">
                    <b>{g.n}</b>
                    {g.n_scanned ? <span className="eg-dim"> of {g.n_scanned}</span> : null}
                  </span>
                  <span className="eg-num eg-dim">
                    {g.hit_rate_pct == null ? '—' : `${g.hit_rate_pct.toFixed(1)}%`}
                  </span>
                  <span className="eg-num eg-good">{pct(g.median_sales_growth_pct, 1)}</span>
                </div>
                {isOpen && (
                  <div className="eg-inds">
                    <div className="eg-grp-top">
                      <span className="eg-dim">
                        Top {Math.min(g.symbols.length, g.n)} by sales growth
                      </span>
                      <SymStrip syms={g.symbols} total={g.n} />
                    </div>
                    {g.industries.map((i) => (
                      <div key={i.group} className="eg-ind">
                        <span className="eg-ind-name">{i.group}</span>
                        <span className="eg-grp-n"><b>{i.n}</b></span>
                        <span className="eg-num eg-good">{pct(i.median_sales_growth_pct, 1)}</span>
                        <SymStrip syms={i.symbols} total={i.n} />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      <div className="eg-note eg-sortnote">
        Sorted by <b>{SORT_LABEL[sortKey]}</b>,
        {sortDir === 'desc' ? ' best first' : ' worst first'}
        {' — click any header to change it. Rows the board could not measure —'}
        {' no zone read, or a floor check that did not answer — sort to the'}
        {' bottom in either direction. That is unknown, not bad.'}
        {data?.capped && (
          <div className="eg-warn">
            ⚠️ This build hit the {data.max_rows}-row screen cap, and the cap is
            {' '}taken by <b>sales growth</b> — so this sort ranks within that cut.
            {' '}A name at an intact floor ranked past the cap is absent here, not
            {' '}just low.
          </div>
        )}
      </div>

      {enterableOnly && kind !== 'n/a' ? (
        <HiddenCount hidden={partShown.hidden} unread={partShown.unread}
                     hiddenByReason={partShown.hiddenByReason} enabled kind={kind}
                     reasons={partShown.reasons} unhidden={partShown.unhidden}
                     onToggleReason={toggleReason} unhideCount={ignoreReasons.size}
                     onShowAll={() => setEnterableOnly(false)} />
      ) : null}
      {/* ✨ The new names his own controls are hiding, and which control —
          each reason is its one-click un-hide. The verdicts never move. */}
      {hid.length > 0 && (
        <div className="cm-hidden-count" data-testid="growth-new-hidden">
          ✨ {hid.length} new hidden (
          {hidByCode.map((h, i) => (
            <span key={h.code}>
              {i > 0 ? ' · ' : ''}
              <button type="button" className="cm-hidden-reason" data-reason={h.code}
                      onClick={() => clearStage(h.code)}>
                {h.n} {h.label}
              </button>
            </span>
          ))}
          )
        </div>
      )}
      {/* ✨ new only — how many rows it took, ALWAYS while it is on (even at 0),
          from the stage's own array lengths. A row with no arrival read counts
          as not new, and the line says how many. */}
      {onlyNew && (
        <div className="cm-hidden-count" data-testid="growth-new-only-hidden">
          {newOnlyHiddenLine(staged.dropped.get('new') ?? 0, newCounts.unreadN, data?.new_days)}
          {' · '}
          <button type="button" className="cm-hidden-count-btn" onClick={() => setOnlyNew(false)}>
            show all
          </button>
        </div>
      )}
      {focusHidden && (
        <div className="cm-hidden-count" data-testid="growth-focus-exempt">
          ✨ {focus} shown because you opened it from ✨ — hidden by {exempt ? exempt.label : 'a filter'}
        </div>
      )}
      {focusMiss && (
        <div className="cm-hidden-count" data-testid="growth-focus-miss">
          ✨ {focus} is not on this board today.
        </div>
      )}
      {/* 💎 What the quality chips took away — drawn the whole time one is on,
          even at zero hidden, and it always prints how many rows are SHOWING
          so an empty table is a stated count and never a blank board. Each
          entry in the breakdown is the un-hide button for that one question. */}
      <CapitalQualityHidden summary={cqs} shown={qpartShown.rows.length}
                            hidden={qpartShown.hidden} unread={qpartShown.unread}
                            hiddenByKey={qpartShown.hiddenByKey} active={quality}
                            onToggle={toggleQuality} onClear={clearQuality} />
      {/* 🪜 No row on this list came back with a band read — say so once, the
          way the 🎯 n/a tabs do, instead of showing no chip anywhere and
          letting it read as a board where the read silently stopped. The
          sentence is SERVED (bounce_room.BAND_STRUCTURE_NO_READ). */}
      {room.payload?.band_structure_coverage?.note ? (
        <div className="cm-hidden-count" data-testid="band-structure-note">
          🪜 {room.payload.band_structure_coverage.note}
        </div>
      ) : null}

      <RvolNote block={rv} fault={rvolFault(data?.rvol)} />
      {rv ? <RvolCrossedLine block={rv} shown={drawn.map((r) => r.symbol)} fromLabel="Explosive Growth" /> : null}

      <div className="eg-scroll">
        <table className="eg-table">
          <thead>
            {/* Every column sorts (Ajay 2026-09-12: "sort this by demand
                intact"). Click a header to rank on it, click it again to flip.
                A missing value sorts LAST in both directions. */}
            <tr>
              <th
                  aria-sort={sortKey === 'symbol' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('symbol')}>
                  Symbol{arrow('symbol', sortKey, sortDir)}
                </button>
              </th>
              <th className="eg-num"
                  aria-sort={sortKey === 'sales_growth_pct' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('sales_growth_pct')}>
                  Sales YoY{arrow('sales_growth_pct', sortKey, sortDir)}
                </button>
              </th>
              <th className="eg-num"
                  aria-sort={sortKey === 'sales_prior_pct' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('sales_prior_pct')}>
                  Prior Q{arrow('sales_prior_pct', sortKey, sortDir)}
                </button>
              </th>
              <th className="eg-num"
                  aria-sort={sortKey === 'q_eps_growth_pct' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('q_eps_growth_pct')}>
                  Q EPS{arrow('q_eps_growth_pct', sortKey, sortDir)}
                </button>
              </th>
              <th className="eg-num"
                  aria-sort={sortKey === 'npm_latest_pct' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('npm_latest_pct')}>
                  Net margin{arrow('npm_latest_pct', sortKey, sortDir)}
                </button>
              </th>
              <th className="eg-num"
                  aria-sort={sortKey === 'price' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('price')}>
                  Price{arrow('price', sortKey, sortDir)}
                </button>
              </th>
              {/* 📅 Ajay 2026-09-21. NOT a sort key: no eg-sort button and no
                  aria-sort, because the ask is a fact column and a sort on it
                  is a separate ask. growthSort.ts is untouched. */}
              <th className="eg-num eg-since-h" title={SINCE_REPORT_HEAD.title}>
                {SINCE_REPORT_HEAD.text}
              </th>
              <th className="eg-num"
                  aria-sort={sortKey === 'market_cap' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('market_cap')}>
                  Cap{arrow('market_cap', sortKey, sortDir)}
                </button>
              </th>
              <th className="eg-num"
                  aria-sort={sortKey === 'avg_dollar_vol' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('avg_dollar_vol')}>
                  $ vol/day{arrow('avg_dollar_vol', sortKey, sortDir)}
                </button>
              </th>
              {/* Relative volume (2026-12-30), beside the liquidity column. NOT
                  sort keys: no button and no aria-sort. */}
              {rv ? <RvolHeadCells block={rv} /> : null}
              {/* The CPA columns (Ajay 2026-09-13), between liquidity and the
                  demand read: they describe the BUSINESS, so they sit after
                  the price/size block and before the chart-structure one. */}
              {([
                ['shares_yoy_pct', 'Shares YoY', 'Diluted share count vs the same quarter a year earlier. A name doubling revenue while doubling its share count has flat revenue per share.'],
                ['cash_minus_debt', 'Cash − Debt', 'Cash minus total debt. One signed number rather than a ratio, so it cannot explode on a small denominator.'],
                ['ev_sales', 'EV/Sales', 'Enterprise value over trailing revenue — debt already counted. Opens cheapest-first.'],
                ['fcf_yield', 'FCF yield', 'Free cash flow as a percent of market cap. Negative means the business is burning cash.'],
              ] as const).map(([key, label, hint]) => (
                <th key={key} className="eg-num" title={hint}
                    aria-sort={sortKey === key ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                  <button type="button" className="eg-sort" onClick={() => clickSort(key)}>
                    {label}{arrow(key, sortKey, sortDir)}
                  </button>
                </th>
              ))}
              <th
                  aria-sort={sortKey === 'demand' ? (sortDir === 'desc' ? 'descending' : 'ascending') : 'none'}>
                <button type="button" className="eg-sort"
                        onClick={() => clickSort('demand')}>
                  Demand{arrow('demand', sortKey, sortDir)}
                </button>
              </th>
              {/* The indicator Ajay asked for. Sits beside the raw
                  Cash − Debt number rather than replacing it: the number is
                  the evidence, this is the read. */}
              <th title="How the balance sheet reads on debt, graded against the company's own cash. Lenders and mortgage REITs read 'Debt is the business' — for them leverage is the product, not a weakness.">
                Balance
              </th>
              {/* 💎 Ajay 2026-09-22. Beside Balance because both read the same
                  statement — that one grades the debt, this one grades what
                  the business ties up and earns on it. NOT a sort key: no
                  eg-sort button and no aria-sort, the same call the 📅 Since
                  report column made, because the ask is a read and an ordering
                  on it is a separate ask. growthSort.ts is untouched. */}
              <th className="eg-q-h" title={QUALITY_HEAD.title}>
                {QUALITY_HEAD.text}
              </th>
              <th>Flags</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {drawn.map((r) => {
              const d = demandCell(r.zone);
              const warns = [...(r.warnings ?? []), ...legFlags(r)];
              const per = periodCell(r);
              const isExempt = focusHidden && r.symbol === focus;
              return (
                <tr key={r.symbol} data-testid={`growth-row-${r.symbol}`}
                    className={isExempt ? 'cm-row-focus cm-row-exempt'
                               : r.symbol === focus ? 'cm-row-focus' : undefined}
                    data-exempt={isExempt ? 'true' : undefined}
                    ref={r.symbol === focus ? focusRef : undefined}>
                  <td>
                    <TickerLink ticker={r.symbol} fromLabel="Explosive Growth" />
                    {/* ✨ the arrival tag — a LIST EVENT, not an entry. Only
                        when the ledger served both the flag and the date. */}
                    {r.is_new === true && typeof r.first_seen === 'string' && r.first_seen ? (
                      <span className="cm-badge cm-badge-new" data-testid={`growth-new-${r.symbol}`}
                            title={`First appeared on this board ${r.first_seen.slice(0, 10)} — an arrival on a list, not an entry`}>
                        ✨ NEW · {r.first_seen.slice(5, 10)}
                      </span>
                    ) : null}
                    {/* 🎪 the promo-circuit origin label. This board is
                        where a curated promo add is least obvious, so the row
                        says where the name came from. Renders nothing for a
                        name that did not enter through that lane. */}
                    <PromoOriginChip symbol={r.symbol} className="cm-badge" />
                    <ShortInterestChip symbol={r.symbol} className="cm-badge" />
                    {/* 🔭 the served analyst rating (2026-12-27). Changes no order. */}
                    <AnalystTargetChip symbol={r.symbol} className="cm-badge at-chip--cell" compact link />
                    <ExplosiveChip className="eg" study={room.payload?.explosive_study}
                                   read={room.map.get(String(r.symbol).toUpperCase())?.explosive} />
                    <EnterableChip className="eg"
                                   read={room.map.get(String(r.symbol).toUpperCase())?.enterable} />
                    {/* 🪜 Ajay 2026-09-16 "in all chartmaps tabs" — the row's own
                        served ceiling/floor read. `cm-badge` rather than `eg`: the
                        shared pill is the class that ships with the -band tones. */}
                    <BandStructureChip className="cm-badge" study={room.payload?.band_structure_study}
                                       read={room.map.get(String(r.symbol).toUpperCase())?.band_structure} />
                    {/* 📣 Ajay 2026-09-17 — "just reported". A CALENDAR FACT:
                        renders nothing unless the name reported inside the
                        backend's own 7-day window, and changes no order. */}
                    <EarningsFreshChip symbol={r.symbol} read={r.earnings_fresh} />
                    {/* 📈 the cross-link back to Bonde (Ajay 2026-09-20:
                        "bondes and explosive growth are hand in hand"). Bonde
                        already carries a 🚀 chip to this board; this is the
                        return leg. */}
                    <BondeTierChip tier={r.sales_tier} />
                    {r.name && <div className="eg-coname">{r.name}</div>}
                  </td>
                  <td className="eg-num eg-good" title={per.title}>
                    {pct(r.sales_growth_pct, 1)}
                    {/* the quarter BOTH legs are measured on (2026-09-14) */}
                    <div className={`eg-period ${per.tone}`}>{per.text}</div>
                  </td>
                  <td className={`eg-num ${(r.sales_prior_pct ?? 0) > 0 ? 'eg-good' : 'eg-dim'}`}>
                    {pct(r.sales_prior_pct, 1)}
                  </td>
                  <td className="eg-num eg-good" title={per.title}>{pct(r.q_eps_growth_pct, 1)}</td>
                  <td className={`eg-num ${r.npm_expanding ? 'eg-good' : ''}`}>
                    {pct(r.npm_latest_pct, 1)}{r.npm_expanding ? ' ↑' : ''}
                  </td>
                  <td className="eg-num">{money(r.price)}</td>
                  {(() => {
                    const c = sinceReportCell(r.since_report, r.symbol);
                    return (
                      <td className={`eg-num eg-since ${c.tone ? `eg-${c.tone}` : ''}`}
                          title={c.title} data-testid={`growth-since-${r.symbol}`}>
                        {c.text}
                      </td>
                    );
                  })()}
                  <td className="eg-num">{cap(r.market_cap)}</td>
                  <td className="eg-num">
                    {r.avg_dollar_vol == null ? '—' : `$${(r.avg_dollar_vol / 1e6).toFixed(1)}M`}
                  </td>
                  {rv ? <RvolCells block={rv} symbol={r.symbol} /> : null}
                  {metricCells(r).map((c, i) => (
                    <td key={`m${i}`} className={`eg-num ${c.tone ? `eg-${c.tone}` : ''}`}
                        title={c.title}>{c.text}</td>
                  ))}
                  <td className={d.tone} title={d.title}>{d.text}</td>
                  {(() => {
                    const b = balanceRead(r);
                    return (
                      <td className="eg-bal" title={b.hint}>
                        <span className={`eg-bal-chip ${b.cls}`}>
                          {b.label}
                        </span>
                        {b.debtPctOfCash !== null && b.tier !== 'n/a' && (
                          <div className="eg-bal-sub">
                            debt {b.debtPctOfCash < 1 && b.debtPctOfCash > 0
                              ? '<1' : b.debtPctOfCash.toFixed(0)}% of cash
                          </div>
                        )}
                      </td>
                    );
                  })()}
                  {(() => {
                    /* 💎 The grade, in the SERVED word, with the SERVED
                       counts. The page composes no verdict: `gradeCell` joins
                       served strings and picks a class, and an UNKNOWN row
                       renders its own word and its own tone so it can never be
                       read as a failed one. */
                    const q = gradeCell(capitalReadOf(r), qStats);
                    return (
                      <td className="eg-q" title={q.title}
                          data-testid={`growth-quality-${r.symbol}`}
                          data-unknown={q.unknown ? 'true' : 'false'}>
                        <span className={`eg-q-chip ${q.cls}`}>{q.text}</span>
                        {/* Rule #7 — the fiscal quarter the capital figures
                            came from, never the cache age. */}
                        {q.period && (
                          <div className="eg-period eg-dim">{q.period}</div>
                        )}
                      </td>
                    );
                  })()}
                  <td className="eg-flags">
                    {warns.length === 0
                      ? <span className="eg-dim">—</span>
                      : warns.map((w) => (
                          <div key={w} className={w.startsWith('⛔') ? 'eg-err' : 'eg-warn'}>{w}</div>
                        ))}
                  </td>
                  <td><SignalWatchButton symbol={r.symbol} /></td>
                </tr>
              );
            })}
            {/* 💎 2026-09-22: this read `rows.length` — the list BEFORE the
                enterable and quality partitions — so a filter that emptied the
                table rendered no rows AND no message. It reads the list that is
                actually drawn now, so an empty table always says so, with the
                count line above it saying which filter took what. */}
            {drawn.length === 0 && (
              <tr><td colSpan={18 + (rv ? RVOL_COLS : 0)} className="eg-dim">
                nothing matches the current filters.
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
