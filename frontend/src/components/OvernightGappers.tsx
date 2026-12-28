/* OvernightGappers — session-aware pre-market / overnight movers.
 *
 * Tracks who's in play using Massive realtime extended-hours data:
 *   • premarket  → live gaps vs the prior close
 *   • afterhours → live reactions vs today's close
 *   • closed     → last regular session + after-hours drift (overnight)
 *   • regular    → live intraday gaps
 * Ranked by move × relative-volume, enriched (top names) with premarket H/L,
 * 10-day RelVol, and earnings-ahead. Reads /day/gappers. Educational, not advice.
 */
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useGappers, type DayProfile } from '../hooks/useDayTrading';
import { useSort } from '../lib/useSort';
import { TickerName } from './TickerCell';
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

const SESSION_META: Record<string, { title: string; badge: string; cls: string }> = {
  premarket:  { title: 'Premarket Movers · live',        badge: 'PREMARKET',     cls: 'og-sess--pm' },
  afterhours: { title: 'After-hours Movers · live',      badge: 'AFTER-HOURS',   cls: 'og-sess--ah' },
  closed:     { title: 'Overnight Movers',               badge: 'MARKET CLOSED', cls: 'og-sess--cl' },
  regular:    { title: 'Intraday Gappers · live',        badge: 'OPEN',          cls: 'og-sess--rg' },
};

function ledeFor(session: string): string {
  switch (session) {
    case 'premarket':  return 'Live premarket gaps vs the prior close — who repositioned overnight.';
    case 'afterhours': return 'Live after-hours reactions vs today’s close.';
    case 'closed':     return 'Tracked overnight from Massive realtime extended-hours data — last regular session plus after-hours drift. Premarket gaps fill in from 4:00 ET.';
    default:           return 'Live intraday gaps vs the prior close.';
  }
}

function fmtVol(v: number): string {
  if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`;
  if (v >= 1e6) return `$${(v / 1e6).toFixed(0)}M`;
  return `$${(v / 1e3).toFixed(0)}K`;
}

export function OvernightGappers({ profile, onPick }: {
  profile: DayProfile;
  onPick?: (symbol: string) => void;
}) {
  const data = useGappers(profile);
  const sort = useSort<any>(data?.gappers || [], {
    symbol: (g) => g.symbol,
    move: (g) => Math.abs(g.move_pct ?? 0) * ((g.direction === 'up' ? 1 : -1)),
    last: (g) => g.last,
    adr: (g) => g.adr_pct,
    relvol: (g) => g.rel_vol_10d ?? g.rel_vol,
    dvol: (g) => g.dollar_vol,
  }, 'move');
  /* 🧨 One bounce-room POST for the movers on screen (the page's only one);
   * the chip and the opt-in ordering read that single map. Hooks run before the
   * early return below. */
  const rowSymbols = useMemo(
    () => (data?.gappers || []).map((g: { symbol: string }) => g.symbol).filter(Boolean),
    [data]);
  const room = useBounceRoom(rowSymbols);
  const [explosiveFirst, setExplosiveFirst] = useState(false);
  const ordered = useExplosiveOrder<any>(sort.sorted, (g) => g?.symbol, room.map, explosiveFirst);
  /* 🎯 The enterable cut over the movers' own sort (2026-09-15) — hooks run
   * before the early return below. */
  const { enterableOnly, kind, setEnterableOnly, ignoreReasons, toggleReason } = useEnterableFilter();
  const part = useEnterablePartition<any>(ordered, (g) => g?.symbol, room.map, enterableOnly);
  if (!data) return null;

  const elevated = data.rel_vol_elevated;
  const sm = SESSION_META[data.session] || SESSION_META.closed;
  const H = ({ k, label, dir = 'desc' as const }: { k: string; label: string; dir?: 'asc' | 'desc' }) => (
    <button type="button" onClick={() => sort.toggle(k, dir)} title={`Sort by ${label}`}
            style={{ background: 'transparent', border: 'none', color: 'inherit', cursor: 'pointer',
                     padding: '6px 4px', font: 'inherit', fontWeight: sort.key === k ? 700 : 400 }}>
      {label}{sort.arrow(k)}
    </button>
  );

  return (
    <section className="day-section og">
      <h2 className="day-section__h">
        {sm.title}
        <span className={`og-sess ${sm.cls}`}>{sm.badge}</span>
        <span className="day-section__as-of mono"> · {data.n_gappers} moving ≥{data.gap_min_pct}%</span>
      </h2>
      <p className="og__lede">
        {ledeFor(data.session)}{' '}
        <strong>RelVol ≥{elevated}×</strong> = elevated interest;{' '}
        <strong>&lt;1×</strong> = thin tape, slippage will hurt.
      </p>
      <ExplosiveFirstToggle checked={explosiveFirst} onChange={setExplosiveFirst} />

      {data.gappers.length === 0 ? (
        <div className="day-empty">No {data.gap_min_pct}%+ movers right now.</div>
      ) : (
        <div className="og__wrap">
          {enterableOnly && kind !== 'n/a' ? (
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
          <table className="og__table">
            <thead>
              <tr>
                <th><H k="symbol" label="Symbol" dir="asc" /></th>
                <th className="og__num"><H k="move" label="Move" /></th>
                <th className="og__num" title="Live extended-hours drift vs the most recent regular close — the actual overnight tape">O/N drift</th>
                <th className="og__num"><H k="last" label="Last" /></th>
                <th className="og__num"><H k="adr" label="ADR" /></th>
                <th className="og__num"><H k="relvol" label="RelVol" /></th>
                <th className="og__num" title="50-day AVERAGE daily $ volume — liquidity context, not tonight's tape"><H k="dvol" label="$ Vol avg" /></th>
                <th className="og__num" title="Actual $ traded in tonight's extended session (top names only)">O/N $ Vol</th>
                <th className="og__num">PM High</th>
                <th className="og__num">PM Low</th>
                <th>Earnings</th>
              </tr>
            </thead>
            <tbody>
              {part.rows.map((g: any) => {
                const rv = g.rel_vol_10d ?? g.rel_vol;
                const rvCls = rv == null ? '' : rv >= elevated ? 'og__hot' : rv < 1 ? 'og__cold' : '';
                const sgn = (n: number) => (n >= 0 ? '+' : '') + n.toFixed(1) + '%';
                const moveTitle = [
                  g.gap_pct != null ? `Regular session ${sgn(g.gap_pct)}` : null,
                  g.ext_move_pct != null ? `${g.ext_label} ${sgn(g.ext_move_pct)}` : null,
                ].filter(Boolean).join(' · ');
                return (
                  <tr
                    key={g.symbol}
                    className={onPick ? 'og__row--click' : ''}
                    onClick={() => onPick?.(g.symbol)}
                    title={onPick ? `Chart ${g.symbol}` : undefined}
                  >
                    <td className="og__sym">
                      <Link
                        to={`/sepa/${g.symbol}`}
                        className="og__symlink"
                        onClick={(e) => e.stopPropagation()}
                        title={`${g.symbol} — open details`}
                      >
                        {g.symbol}
                        <TickerName symbol={g.symbol} width={16} />
                      </Link>
                      <GrowthChip symbol={g.symbol} className="cm-badge" />
                      <PromoOriginChip symbol={g.symbol} className="cm-badge" />
                      <ShortInterestChip symbol={g.symbol} className="cm-badge" />
                      <AnalystTargetChip symbol={g.symbol} className="cm-badge" compact />
                      <ExplosiveChip className="cm-badge" study={room.payload?.explosive_study}
                                     read={room.map.get(String(g.symbol).toUpperCase())?.explosive} />
                      <EnterableChip className="cm-badge"
                                     read={room.map.get(String(g.symbol).toUpperCase())?.enterable} />
                      {/* 🪜 Ajay 2026-09-16 "in all chartmaps tabs" — the row's own
                          served ceiling/floor read. */}
                      <BandStructureChip className="cm-badge" study={room.payload?.band_structure_study}
                                         read={room.map.get(String(g.symbol).toUpperCase())?.band_structure} />
                    </td>
                    <td className={`og__num ${g.direction === 'up' ? 'og__up' : 'og__dn'}`} title={moveTitle}>
                      {/* The chip follows the NUMBER: it marks the headline move as
                          extended-hours ONLY when it is one. SNDK read "+4.4% O/N" on a
                          night it drifted -1.1% after hours (Ajay 2026-09-01) — that
                          +4.4% was Monday's regular session. */}
                      {g.direction === 'up' ? '▲' : '▼'} {Math.abs(g.move_pct).toFixed(1)}%
                      {g.move_is_ext && g.ext_label
                        ? <span className="og__extlbl">{g.ext_label}</span>
                        : null}
                    </td>
                    <td className="og__num mono"
                        title={g.ext_label ? `${g.ext_label} drift vs last regular close` : undefined}>
                      {g.ext_move_pct != null && !g.move_is_ext
                        ? <span className={g.ext_move_pct >= 0 ? 'og__up' : 'og__dn'}>{sgn(g.ext_move_pct)}</span>
                        : g.move_is_ext ? '=' : '—'}
                    </td>
                    <td className="og__num mono">{g.last != null ? `$${g.last.toFixed(2)}` : '—'}</td>
                    <td className="og__num">
                      {g.adr_pct != null
                        ? <span className={`og-adr${g.adr_pct >= 6 ? ' og-adr--hi' : ''}`} title="Average daily range — typical intraday volatility">{g.adr_pct.toFixed(1)}%</span>
                        : '—'}
                    </td>
                    <td className={`og__num ${rvCls}`}>{rv != null ? `${rv.toFixed(1)}×` : '—'}</td>
                    <td className="og__num mono" title="Average daily $ volume (liquidity)">{g.dollar_vol != null ? fmtVol(g.dollar_vol) : '—'}</td>
                    <td className="og__num mono" title="Actual $ traded in tonight's extended session">{g.on_dollar_vol != null ? fmtVol(g.on_dollar_vol) : '—'}</td>
                    <td className="og__num mono">{g.pm_high != null ? `$${g.pm_high}` : '—'}</td>
                    <td className="og__num mono">{g.pm_low != null ? `$${g.pm_low}` : '—'}</td>
                    <td>
                      {g.earnings_soon ? (
                        <>
                          <span className="og__earn" title={`Earnings ${g.earnings_date} — don't day-trade through it`}>⚠ soon</span>
                          {g.earnings_date && <span className="og__earn-ok mono"> {g.earnings_date}</span>}
                        </>
                      ) : g.earnings_date ? (
                        <span className="og__earn-ok mono" title="Next earnings date">{g.earnings_date}</span>
                      ) : '—'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="og__disc mono">{data.disclaimer}</p>
    </section>
  );
}
