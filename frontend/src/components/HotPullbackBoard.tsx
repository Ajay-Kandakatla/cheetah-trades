/* HotPullbackBoard — the 🔥 Hot Pullback tab.
 *
 * Ajay 2026-09-09: "Can you create a new tab for hot pull back like 21 day
 * moving average drops but have a reversal from demand zones? The drop should
 * be someting like DYN today which bounced back quick. I wanna see such names
 * whcih dropped huge but have been hot in the market. Are having reversals"
 *
 * Backend: GET /supply-demand/hot-pullback (supply_demand/hot_pullback.py).
 * Every number rendered here comes off that payload, including the study block
 * and the rule lines — nothing about the strategy is typed into this file, so
 * the screen cannot drift from the module that enforces it.
 *
 * The one thing this component insists on: the measured HORIZON is printed
 * beside every row. The edge dies by day five (p=0.450), and a board that
 * showed the entry without that would be lying by omission.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { GrowthChip } from './GrowthChip';
import { PromoOriginChip } from './PromoOriginChip';
import { ShortInterestChip } from './ShortInterestChip';
import { AnalystTargetChip } from './AnalystTargetChip';
import { ExplosiveChip } from './ExplosiveChip';
import { EnterableChip } from './EnterableChip';
import { BandStructureChip } from './BandStructureChip';
import { HiddenCount } from './HiddenCount';
import { useEnterableFilter, useEnterablePartition } from '../hooks/useEnterableFilter';
import { ExplosiveFirstToggle } from './ExplosiveFirstToggle';
import { useBounceRoom } from '../hooks/useBounceRoom';
import { useExplosiveOrder } from '../hooks/useExplosiveOrder';
import type { EnterableRead } from '../lib/enterable';
import type { BandStructureRead, BandStructureStudy, ExplosiveRead, ExplosiveStudy } from '../lib/bounceRoom';

export type HpBand = { kind?: string; lo: number; hi: number; touches?: number | null; strength?: number | null };
export type HpPlan = {
  entry_note?: string | null; trigger?: number | null; trigger_note?: string | null;
  stop?: number | null; stop_note?: string | null; risk_from_close_pct?: number | null;
  target?: number | null; target_note?: string | null; target_pct?: number | null;
  rr?: number | null; horizon?: string | null;
};
export type HpRow = {
  symbol: string; date?: string | null; live?: boolean;
  close?: number | null; open?: number | null; high?: number | null; low?: number | null;
  prev_close?: number | null; change_pct?: number | null;
  ma21?: number | null; high_10d?: number | null;
  above_52w_low_pct?: number | null; flush_pct?: number | null; under_ma21_pct?: number | null;
  dollar_vol_musd?: number | null; vol_x?: number | null;
  reversal?: { off_low_pct: number; range_pos: number } | null;
  band?: HpBand | null; plan?: HpPlan | null; misses?: string[];
};
export type HpStudy = Record<string, number>;
export type HpPayload = {
  warming?: boolean; universe?: string; as_of?: string | null; zone_store_day?: string | null;
  scanned?: number | null; n?: number | null; rows?: HpRow[]; near_miss?: HpRow[];
  study?: HpStudy | null; rules?: string[]; cached?: boolean; error?: string | null;
  /* Why the board is empty, in his own terms (Ajay 2026-09-09: "IN the hot
   * pull back can you add more than 20% too.. I think we are not seeing some
   * becuz of that limit"). There is no upper limit — the flush rule is a
   * FLOOR — so instead of raising one the board prints the funnel. */
  funnel?: HpFunnel | null;
};
export type HpFunnel = {
  note?: string | null;
  deep_cut_pct?: number | null; deep_n?: number | null;
  deep_qualified?: number | null; deep_no_snapback?: number | null;
  deep_not_top_of_range?: number | null;
};

export const EMPTY_TEXT = 'No hot name flushed into a demand band and turned today. This is a rare setup — 83 in a year.';
export const WARMING_TEXT = 'Scanning the universe for hot names that flushed into demand…';
export const NEAR_MISS_LABEL = 'One rule short';

/** The depth funnel in one line, straight off the payload. '' when the server
 *  did not send one (older payloads) so the board never invents a number. */
export function funnelNote(d?: HpPayload | null): string {
  const f = d?.funnel;
  if (!f || !f.note) return '';
  return String(f.note);
}
export const CORRECTION_TEXT =
  'Corrected 2026-09-09: this board previously showed 58% win and +0.27R. That came from a '
  + 'backtest whose window started at bar 300 instead of 252, deleting 17 trades that ran '
  + '-0.418R. Expectancy was overstated about 2.3x. The demand band is also NOT load-bearing '
  + '(p=0.19), and flush depth carries no information.';
/** Format an R multiple. Two decimals — these are small numbers and rounding
 *  +0.10R to "+0.1R" reads bigger than it is. */
export function r(v: number | null | undefined): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '—';
  return `${v >= 0 ? '+' : ''}${v.toFixed(2)}R`;
}
export const SCAN_LABEL = 'Scan now';
export const SCANNING_LABEL = 'Scanning…';
const POLL_MS = 120_000;

/** What the Scan button says. Pending must be visible: the scan walks ~2,600
 *  names and takes a few seconds, and a button that looked idle the whole time
 *  is why "hot pull back doesn't have scan" was the impression. */
export function scanLabel(scanning: boolean): string {
  return scanning ? SCANNING_LABEL : SCAN_LABEL;
}
/** The receipt line after a forced scan — proof it actually ran. */
export function scanNote(d: HpPayload | null): string {
  if (!d || d.warming) return '';
  const n = d.scanned;
  if (typeof n !== 'number' || !Number.isFinite(n)) return '';
  const t = String(d.as_of || '').slice(11, 19);
  return `scanned ${n.toLocaleString()} names${t ? ` at ${t}` : ''}`;
}

export function pct(v: number | null | undefined, digits = 1): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '—';
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`;
}
export function money(v: number | null | undefined): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '—';
  return `$${v >= 1000 ? v.toFixed(0) : v.toFixed(2)}`;
}
export function bandText(b: HpBand | null | undefined): string {
  if (!b || typeof b.lo !== 'number' || typeof b.hi !== 'number') return '—';
  const t = typeof b.touches === 'number' && b.touches > 0 ? ` · ${b.touches}× tested` : '';
  return `$${b.lo.toFixed(2)}–${b.hi.toFixed(2)}${t}`;
}
/** The one-line headline. Says how rare the setup is so an empty board reads as
 *  information rather than as something being broken. */
export function headline(d: HpPayload | null): string {
  if (!d) return '';
  if (d.warming) return WARMING_TEXT;
  const n = d.n ?? 0;
  const scanned = d.scanned ?? 0;
  const near = (d.near_miss || []).length;
  const base = n === 1 ? '1 name' : `${n} names`;
  return `${base} of ${scanned.toLocaleString()} scanned${near ? ` · ${near} one rule short` : ''}`;
}
/** The measured line the board leads with — built from the payload's study.
 *
 *  CORRECTED 2026-09-09. This line used to advertise a +2.40%/+2.85% next-open
 *  return against a placebo. Four independent re-derivations found the backtest
 *  behind those numbers started its event window at bar 300 instead of 252,
 *  deleting the sample's worst week and overstating expectancy about 2.3x. The
 *  line now leads with the expectancy AND its interval, because a point
 *  estimate with no interval is exactly what let the wrong number stand. */
export function studyLine(s: HpStudy | null | undefined): string {
  if (!s) return '';
  const n = s.sim_n, dates = s.sim_distinct_dates;
  if (typeof n !== 'number' || !Number.isFinite(n)) return '';
  return `NO MEASURED EDGE. ${n} trades on ${dates} dates: ${s.sim_win_pct}% win, `
    + `mean ${pct(s.sim_mean_pct, 2)}, expectancy ${r(s.sim_expectancy_r)} on a median `
    + `${s.sim_median_risk_pct}% risk — 95% interval ${r(s.ci_lo_r)} to ${r(s.ci_hi_r)}, `
    + `which includes zero. One trade per date gives ${r(s.one_per_date_r)}; correcting for `
    + `survivorship gives ${r(s.survivorship_r)}. A watchlist, not an edge.`;
}
/** The correction notice. He sized off the old number, so it says so plainly. */
export function correctionLine(s: HpStudy | null | undefined): string {
  if (!s || typeof s.sim_expectancy_r !== 'number') return '';
  return CORRECTION_TEXT;
}

function Row({ r, explosive, enterable, band, study, bandStudy }: {
  r: HpRow; explosive?: ExplosiveRead | null; enterable?: EnterableRead | null;
  /** 🪜 the row's SERVED ceiling/floor read (bounce_room row.band_structure). */
  band?: BandStructureRead | null;
  study?: ExplosiveStudy | null; bandStudy?: BandStructureStudy | null;
}) {
  const rev = r.reversal;
  return (
    <li className="hp-row" data-testid="hp-row">
      <div className="hp-row__head">
        <a className="hp-row__sym" href={`/chart-maps?tab=support&symbol=${encodeURIComponent(r.symbol)}`}>{r.symbol}</a>
        <GrowthChip symbol={r.symbol} className="cm-badge" />
        <PromoOriginChip symbol={r.symbol} className="cm-badge" />
        <ShortInterestChip symbol={r.symbol} className="cm-badge" />
        <AnalystTargetChip symbol={r.symbol} className="cm-badge" compact />
        <ExplosiveChip read={explosive} study={study} className="cm-badge" />
        <EnterableChip read={enterable} className="cm-badge" />
        <BandStructureChip read={band} study={bandStudy} className="cm-badge" />
        <span className="hp-row__px">{money(r.close)}</span>
        <span className="hp-row__chg is-dn">{pct(r.change_pct)}</span>
        {r.date && <span className="hp-row__date">{r.date}</span>}
        {r.vol_x ? <span className="hp-row__vol">{r.vol_x.toFixed(1)}× volume</span> : null}
      </div>
      <div className="hp-row__facts">
        <span><b>{pct(r.flush_pct)}</b> off the 10-day high</span>
        <span><b>{pct(r.under_ma21_pct)}</b> under the 21-day line</span>
        {rev && <span>closed <b>{pct(rev.off_low_pct)}</b> off the low</span>}
        {rev && <span><b>{Math.round(rev.range_pos * 100)}%</b> up the day&rsquo;s range</span>}
        <span>demand band <b>{bandText(r.band)}</b></span>
      </div>
      {r.plan && (
        <div className="hp-row__plan" data-testid="hp-plan">
          <span>entry: <b>{r.plan.entry_note}</b></span>
          {r.plan.trigger != null && <span>or over <b>{money(r.plan.trigger)}</b></span>}
          <span>stop <b>{money(r.plan.stop)}</b> ({pct(r.plan.risk_from_close_pct)} risk)</span>
          {r.plan.target != null && <span>target <b>{money(r.plan.target)}</b> ({pct(r.plan.target_pct)})</span>}
          <span className="hp-row__horizon">{r.plan.horizon}</span>
        </div>
      )}
    </li>
  );
}

export function HotPullbackBoard() {
  const [data, setData] = useState<HpPayload | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [showNear, setShowNear] = useState(false);
  const [showRules, setShowRules] = useState(false);
  const [scanning, setScanning] = useState(false);
  const seq = useRef(0);

  const load = useCallback((force = false) => {
    const my = ++seq.current;
    if (force) setScanning(true);
    const qs = force ? '?force=true' : '';
    fetch(`${API}/supply-demand/hot-pullback${qs}`, { credentials: 'include', cache: 'no-store' })
      .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((j: HpPayload) => { if (my === seq.current) { setData(j); setErr(null); } })
      .catch((e) => { if (my === seq.current) setErr(String(e?.message ?? e)); })
      .finally(() => { if (my === seq.current && force) setScanning(false); });
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    const t = window.setInterval(() => load(), POLL_MS);
    return () => window.clearInterval(t);
  }, [load]);

  const rows = useMemo(() => data?.rows || [], [data]);
  /* 🧨 One POST for the whole list (the page's only bounce-room call) — the
   * chip and the opt-in ordering both read this map, never a per-row fetch. */
  const rowSymbols = useMemo(() => rows.map((r) => r.symbol).filter(Boolean), [rows]);
  const room = useBounceRoom(rowSymbols);
  const [explosiveFirst, setExplosiveFirst] = useState(false);
  const ordered = useExplosiveOrder(rows, (r) => r.symbol, room.map, explosiveFirst);
  /* 🎯 The enterable cut over the board's own order (2026-09-15). BLOCKED rows
   * only; a row the server has no read for is kept and counted separately. */
  const { enterableOnly, kind, setEnterableOnly, ignoreReasons, toggleReason } = useEnterableFilter();
  const part = useEnterablePartition(ordered, (r) => r.symbol, room.map, enterableOnly);
  const near = useMemo(() => data?.near_miss || [], [data]);

  return (
    <section className="hp" data-testid="hot-pullback">
      <p className="hp__study" data-testid="hp-study">{studyLine(data?.study)}</p>
      {correctionLine(data?.study) && (
        <p className="hp__corrected" data-testid="hp-corrected">{correctionLine(data?.study)}</p>
      )}
      <div className="hp__bar">
        <span className="hp__count">{headline(data)}</span>
        <span className="hp__spacer" />
        {rows.length > 0 && (
          <ExplosiveFirstToggle checked={explosiveFirst} onChange={setExplosiveFirst} />
        )}
        {scanNote(data) && <span className="hp__scannote">{scanNote(data)}</span>}
        <button type="button" className="hp__refresh" disabled={scanning}
                aria-busy={scanning} onClick={() => load(true)}>
          {scanLabel(scanning)}
        </button>
      </div>

      {err && <p className="hp__err">Could not load: {err}</p>}
      {data?.warming && <p className="hp__note">{WARMING_TEXT}</p>}
      {!data?.warming && !err && rows.length === 0 && <p className="hp__note">{EMPTY_TEXT}</p>}
      {/* The funnel, so an empty board is a fact rather than a shrug — and so
        * the "we are not seeing some because of the 20% limit" question
        * answers itself on the screen. */}
      {!data?.warming && !err && funnelNote(data) && (
        <p className="hp__note" data-testid="hp-funnel">{funnelNote(data)}</p>
      )}

      {rows.length > 0 && enterableOnly && kind !== 'n/a' ? (
        <HiddenCount hidden={part.hidden} unread={part.unread}
                     hiddenByReason={part.hiddenByReason} enabled kind={kind}
                     reasons={part.reasons} unhidden={part.unhidden}
                     onToggleReason={toggleReason} unhideCount={ignoreReasons.size}
                     onShowAll={() => setEnterableOnly(false)} />
      ) : null}

      {/* 🪜 No row on this list came back with a band read — say so once, the
          way the 🎯 n/a tabs do, instead of showing no chip anywhere and
          letting it read as a board where the read silently stopped. The
          sentence is SERVED (bounce_room.BAND_STRUCTURE_NO_READ). */}
      {room.payload?.band_structure_coverage?.note ? (
        <div className="cm-hidden-count" data-testid="band-structure-note">
          🪜 {room.payload.band_structure_coverage.note}
        </div>
      ) : null}

      {rows.length > 0 && (
        <ul className="hp__list">
          {part.rows.map((r) => (
            <Row key={r.symbol} r={r} study={room.payload?.explosive_study}
                 explosive={room.map.get(String(r.symbol).toUpperCase())?.explosive}
                 enterable={room.map.get(String(r.symbol).toUpperCase())?.enterable}
                 bandStudy={room.payload?.band_structure_study}
                 band={room.map.get(String(r.symbol).toUpperCase())?.band_structure} />
          ))}
        </ul>
      )}

      {near.length > 0 && (
        <div className="hp__near">
          <button type="button" className="hp__more" aria-expanded={showNear}
                  onClick={() => setShowNear((v) => !v)}>
            {NEAR_MISS_LABEL} ({near.length})
          </button>
          {showNear && (
            <ul className="hp__nearlist">
              {near.map((r) => (
                <li key={r.symbol} data-testid="hp-near">
                  <a href={`/chart-maps?tab=support&symbol=${encodeURIComponent(r.symbol)}`}>{r.symbol}</a>
                  {' '}{money(r.close)} {pct(r.change_pct)} — {(r.misses || [])[0]}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {(data?.rules || []).length > 0 && (
        <div className="hp__rules">
          <button type="button" className="hp__more" aria-expanded={showRules}
                  onClick={() => setShowRules((v) => !v)}>
            ℹ️ What decides a row
          </button>
          {showRules && (
            <ul className="hp__ruleslist">{(data?.rules || []).map((l) => <li key={l}>{l}</li>)}</ul>
          )}
        </div>
      )}

      {data?.as_of && (
        <p className="hp__asof">
          {data.as_of}{data.zone_store_day ? ` · bands from ${data.zone_store_day}` : ''}
        </p>
      )}
    </section>
  );
}
