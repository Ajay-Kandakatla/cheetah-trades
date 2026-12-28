import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BW_LINK_LABEL, BW_ROUTE } from '../lib/bigWinners';
import { InfoButton } from '../components/InfoButton';
import { AnalystTargetChip } from '../components/AnalystTargetChip';
import { API } from '../lib/apiBase';

/* v2 (spec 2026-12-24 §5.1, WP-C): every v2 element below renders only when the payload says
 * `served_version: 'v2'` (the backend's DM_V2_ON, off). An absent `served_version` reads as v1 and the page's DOM is
 * byte-identical to before (pinned by DualMomentum.v2.test.tsx against a DOM captured from the untouched page). Status,
 * reasons and tags are the engine's (`sepa.eligibility.judge`); this page prints them, it never recomputes them. */


type DmStatus = 'eligible' | 'needs_deal_check' | 'blocked' | 'unknown';

type DualMomentumRow = {
  symbol: string;
  name?: string | null;
  return_1m: number | null;
  return_3m: number | null;
  return_6m: number | null;
  return_12m: number | null;
  return_gate: number | null;
  abs_mom_pass: boolean;
  beats_spy: boolean;
  rs_rank: number | null;
  stage: number | null;
  score: number | null;
  is_sepa_candidate: boolean;
  entry_setup: { type: string; pivot: number; stop: number } | null;
  rank?: number;
  // v2 only
  status?: DmStatus | string;
  reasons?: string[];
  tags?: string[];
  tbill_hurdle?: { state?: string | null; pass?: boolean | null; value?: number | null; stock?: number | null } | null;
  spy_benchmark?: { value?: number | null; beats?: boolean | null } | null;
  rank_12_1?: number | null;
  return_12_1?: number | null;
};

type DualMomentumPayload = {
  generated_at: number;
  generated_at_iso: string;
  duration_sec: number;
  regime: {
    spy_return_12m: number | null; risk_on: boolean; label: string;
    // v2 only
    state?: string; spy_return_gate?: number | null; bill_return_gate?: number | null; lookback_label?: string;
  };
  gate_lookback_days: number;
  rows: DualMomentumRow[];
  picks: DualMomentumRow[];
  universe_size: number;
  scan_generated_at?: number;
  error?: string;
  // v2 only
  served_version?: string;
  gate_label?: string;
  order_note?: string;
  rank_12_1_note?: string;
  research?: DualMomentumRow[];
  research_header?: string | null;
  needs_deal_check?: DualMomentumRow[];
  needs_deal_check_count?: number;
  bill?: { loaded?: boolean; text?: string | null; covered_to?: string | null } | null;
};

const PageInfo = (
  <>
    <p>
      <strong>Dual Momentum</strong> is Gary Antonacci's two-gate ranking from
      his 2014 book <em>Dual Momentum Investing</em>.
    </p>
    <ul>
      <li>
        <strong>Absolute momentum</strong> — the trend filter. The asset's own
        12-month total return must be positive. We approximate the risk-free
        hurdle with the S&amp;P 500 ETF (SPY)'s 12-month return. A negative SPY
        12-month return signals a "defensive" regime — the canonical strategy
        rotates to bonds or cash in that regime.
      </li>
      <li>
        <strong>Relative momentum</strong> — the winner filter. Among names
        that pass absolute momentum, rank by 12-month return and own the top
        performers.
      </li>
    </ul>
    <p>
      <strong>How this complements SEPA:</strong> SEPA (Specific Entry Point
      Analysis) tells you when a leader has a tradable entry (tight base + a
      defined pivot price). Dual Momentum tells you which leaders the market
      is already paying for. A name that shows up on both lists is a high-
      conviction candidate.
    </p>
    <p>
      <strong>Acronyms used on this page:</strong> SPY = the SPDR S&amp;P 500
      Exchange-Traded Fund (ETF) · RS = Relative Strength (rank 1–99) · YTD =
      Year-to-Date · ETF = Exchange-Traded Fund (a basket of stocks that
      trades like one share).
    </p>
    <p>
      <em>The universe + RS rank are reused from the latest /sepa/scan — run a
      SEPA scan first if you've never scanned.</em>
    </p>
  </>
);

/* v2: the corrected text (spec §5.1: SPY is not the bill hurdle). Shown only when the page serves v2. */
const PageInfoV2 = (
  <>
    <p>
      <strong>Dual Momentum</strong> is Gary Antonacci's two-gate ranking from
      his 2014 book <em>Dual Momentum Investing</em>.
    </p>
    <ul>
      <li>
        <strong>Absolute momentum</strong> — the trend filter. A stock's own
        return over the lookback must beat the Treasury bill over the same
        dates. A price return at or below the bill reads "not known", because
        dividends are not counted yet; a missing bill is never a pass.
      </li>
      <li>
        <strong>Market state</strong> — SPY's return over the same dates minus
        the Treasury bill. Above the bill = risk-on. Otherwise the names are
        shown as research only, never as picks.
      </li>
      <li>
        <strong>SPY</strong> is shown beside each name as a benchmark. It is
        not a gate.
      </li>
      <li>
        <strong>Order</strong> — the old 50/25/15/10 blend of the 12, 6, 3 and
        1-month returns, unproven. The 12-minus-1 rank sits beside it for
        testing and orders nothing.
      </li>
      <li>
        <strong>Eligibility</strong> — ETFs, pending deals, price-pinned names,
        split errors, short or stale history and names under the liquidity
        floor are blocked. A name nobody has checked for a pending deal waits
        under <em>Needs a deal check</em>.
      </li>
    </ul>
    <p>
      <strong>Acronyms used on this page:</strong> SPY = the SPDR S&amp;P 500
      Exchange-Traded Fund (ETF) · RS = Relative Strength (rank 1–99) · ETF =
      Exchange-Traded Fund (a basket of stocks that trades like one share).
    </p>
    <p>
      <em>The universe + RS rank are reused from the latest /sepa/scan — run a
      SEPA scan first if you've never scanned.</em>
    </p>
  </>
);

const STATUS_WORD: Record<string, string> = {
  eligible: 'eligible',
  needs_deal_check: 'needs a deal check',
  blocked: 'blocked',
  unknown: 'not known',
};

/** v2: the engine's status and reason codes, printed as served (codes joined, never recomputed). */
export function dmStatusText(row: { status?: string; reasons?: string[] }): string {
  const word = (row.status && STATUS_WORD[row.status]) || row.status || '—';
  const why = Array.isArray(row.reasons) ? row.reasons.filter((r) => typeof r === 'string' && r) : [];
  return why.length && row.status !== 'needs_deal_check' ? `${word}: ${why.join(', ')}` : word;
}

const LookbackOptions = [
  { label: '3 months', days: 63 },
  { label: '6 months', days: 126 },
  { label: '9 months', days: 189 },
  { label: '12 months (Antonacci)', days: 252 },
];

function pctClass(v: number | null | undefined): string {
  if (v == null) return 'dm-pct dm-pct--na';
  if (v > 20) return 'dm-pct dm-pct--strong';
  if (v > 0) return 'dm-pct dm-pct--good';
  if (v > -10) return 'dm-pct dm-pct--bad';
  return 'dm-pct dm-pct--worst';
}

function fmtPct(v: number | null | undefined): string {
  if (v == null) return '—';
  return `${v > 0 ? '+' : ''}${v.toFixed(1)}%`;
}

export function DualMomentumPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<DualMomentumPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [topN, setTopN] = useState(15);
  const [lookback, setLookback] = useState(252);
  const [minRs, setMinRs] = useState(0);
  const [showAll, setShowAll] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      // Build the query string manually so this works whether API is an
      // absolute URL (production: http://api:8000) or empty / relative
      // (Vite dev server, served from the same origin). `new URL()` chokes
      // on relative paths without a base.
      const params = new URLSearchParams({
        top_n: String(topN),
        lookback_days: String(lookback),
        min_rs_rank: String(minRs),
      });
      const r = await fetch(`${API}/sepa/dual-momentum?${params.toString()}`);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const j: DualMomentumPayload = await r.json();
      setData(j);
      setError(null);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, [topN, lookback, minRs]);

  useEffect(() => {
    load();
  }, [load]);

  const display = useMemo(() => {
    if (!data) return [];
    return showAll ? data.rows : data.picks;
  }, [data, showAll]);

  const noScan = data?.error === 'no_scan';
  const v2 = data?.served_version === 'v2';

  const renderRow = (row: DualMomentumRow, idx: number) => (
    <tr
      key={row.symbol}
      className={`dm-row ${row.abs_mom_pass ? 'dm-row--pass' : 'dm-row--fail'} ${row.is_sepa_candidate ? 'dm-row--sepa' : ''}`}
      onClick={(e) => {
        const url = `/sepa/${encodeURIComponent(row.symbol)}`;
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1) {
          window.open(url, '_blank', 'noopener,noreferrer');
          return;
        }
        navigate(url, { state: { from: '/dual-momentum', label: 'Dual Momentum' } });
      }}
      title="Cmd/Ctrl-click to open in new tab"
    >
      <td className="mono">{v2 ? (row.rank ?? '—') : (row.rank ?? idx + 1)}</td>
      <td className="mono dm-sym">
        <strong>{row.symbol}</strong>
      </td>
      <td className="dm-name" title={row.name ?? ''}>{row.name ?? '—'}</td>
      <td className={`num ${pctClass(row.return_12m)}`}>{fmtPct(row.return_12m)}</td>
      <td className={`num ${pctClass(row.return_6m)}`}>{fmtPct(row.return_6m)}</td>
      <td className={`num ${pctClass(row.return_3m)}`}>{fmtPct(row.return_3m)}</td>
      <td className={`num ${pctClass(row.return_1m)}`}>{fmtPct(row.return_1m)}</td>
      <td className="num mono">{row.rs_rank ?? '—'}</td>
      <td>
        {row.stage != null && (
          <span className={`sepa-stage sepa-stage--${row.stage}`}>S{row.stage}</span>
        )}
      </td>
      <td className="dm-flags">
        {!v2 && row.abs_mom_pass && <span className="dm-flag dm-flag--good" title="12m return positive">abs</span>}
        {!v2 && row.beats_spy && <span className="dm-flag dm-flag--good" title="Beats SPY 12m return">vs SPY</span>}
        {v2 && row.tbill_hurdle?.pass === true && (
          <span className="dm-flag dm-flag--good" title="Above the Treasury bill over the same dates">bill</span>
        )}
        {v2 && row.beats_spy === true && (
          <span className="dm-flag dm-flag--neutral" title="Beats SPY over the same dates (shown, not a gate)">vs SPY</span>
        )}
        {row.is_sepa_candidate && <span className="dm-flag dm-flag--sepa" title="Also a SEPA candidate">SEPA</span>}
        {row.entry_setup && (
          <span className="dm-flag dm-flag--neutral" title="SEPA entry setup">{row.entry_setup.type}</span>
        )}
        <AnalystTargetChip symbol={row.symbol} compact link />
      </td>
      {v2 && (
        <td className="dm-status" data-testid={`dm-status-${row.symbol}`}
            title={(row.tags ?? []).join(' · ') || undefined}>
          {dmStatusText(row)}
        </td>
      )}
    </tr>
  );

  return (
    <div className="sepa-page dm-page">
      <div className="sepa-page__title">
        <InfoButton title="Dual Momentum">{v2 ? PageInfoV2 : PageInfo}</InfoButton>
        <div>
          <div className="eyebrow">Methodology</div>
          <h1 className="display sepa-page__h1">Dual Momentum</h1>
          <p className="lede">
            Antonacci's two-gate ranking — absolute momentum (regime filter) +
            relative momentum (winner ranking). Reuses the SEPA scan universe.
            {' '}
            {/* 🏆 Big winners (2026-12-18, spec big winners §3.9). */}
            <Link to={BW_ROUTE} data-testid="dm-big-winners-link">{BW_LINK_LABEL}</Link>
          </p>
        </div>
      </div>

      {/* Regime banner */}
      <section className={`dm-regime ${data?.regime.risk_on ? 'dm-regime--on' : 'dm-regime--off'}`}>
        <div>
          <div className="eyebrow">Market regime</div>
          <div className="dm-regime__label">{data?.regime.label ?? 'Loading…'}</div>
        </div>
        {!v2 && (
          <div className="dm-regime__metric">
            <div className="eyebrow">SPY · 12m</div>
            <div className={pctClass(data?.regime.spy_return_12m ?? null) + ' dm-regime__pct'}>
              {fmtPct(data?.regime.spy_return_12m ?? null)}
            </div>
          </div>
        )}
        {v2 && data && (
          <>
            <div className="dm-regime__metric" data-testid="dm-v2-spy">
              <div className="eyebrow">SPY · {data.gate_label ?? `${data.gate_lookback_days}d`}</div>
              <div className={pctClass(data.regime.spy_return_gate ?? null) + ' dm-regime__pct'}>
                {fmtPct(data.regime.spy_return_gate ?? null)}
              </div>
            </div>
            <div className="dm-regime__metric" data-testid="dm-v2-bill">
              <div className="eyebrow">Treasury bill · same dates</div>
              <div className="dm-pct dm-regime__pct">
                {data.regime.bill_return_gate == null ? 'not loaded' : fmtPct(data.regime.bill_return_gate)}
              </div>
            </div>
          </>
        )}
      </section>

      {/* Controls */}
      <section className="dm-controls">
        <label>
          <span className="eyebrow">Top N</span>
          <select value={topN} onChange={(e) => setTopN(Number(e.target.value))}>
            {[5, 10, 15, 20, 30].map((n) => (
              <option key={n} value={n}>{n}</option>
            ))}
          </select>
        </label>
        <label>
          <span className="eyebrow">Lookback</span>
          <select value={lookback} onChange={(e) => setLookback(Number(e.target.value))}>
            {LookbackOptions.map((o) => (
              <option key={o.days} value={o.days}>{o.label}</option>
            ))}
          </select>
        </label>
        <label>
          <span className="eyebrow">Min RS</span>
          <input
            type="number"
            min={0}
            max={99}
            value={minRs}
            onChange={(e) => setMinRs(Number(e.target.value || 0))}
          />
        </label>
        <label className="dm-controls__toggle">
          <input
            type="checkbox"
            checked={showAll}
            onChange={(e) => setShowAll(e.target.checked)}
          />
          <span>Show full universe</span>
        </label>
        <button type="button" className="dm-refresh" onClick={load} disabled={loading}>
          {loading ? 'Loading…' : 'Refresh'}
        </button>
      </section>

      {error && (
        <div className="sepa-empty-card">
          <div className="eyebrow">Error</div>
          <p>{error}</p>
        </div>
      )}

      {noScan && (
        <div className="sepa-empty-card">
          <div className="eyebrow">No scan data</div>
          <p>
            Dual Momentum reuses the latest <code>/sepa/scan</code> for its
            universe and price cache. Open the <strong>SEPA</strong> tab and
            click <strong>Scan</strong> first.
          </p>
        </div>
      )}

      {!noScan && data && (
        <section className="dm-results">
          <div className="dm-results__head">
            <div className="eyebrow">
              {showAll ? `Universe (${data.universe_size})` : `Top ${data.picks.length} picks`}
            </div>
            <div className="dm-results__sub mono">
              gate {data.gate_lookback_days}d · {data.duration_sec}s
            </div>
          </div>
          {v2 && data.order_note && (
            <p className="dm-results__note" data-testid="dm-v2-order-note">{data.order_note}</p>
          )}

          <div className="dm-table-wrap">
            <table className="dm-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Symbol</th>
                  <th>Company</th>
                  <th className="num">12m</th>
                  <th className="num">6m</th>
                  <th className="num">3m</th>
                  <th className="num">1m</th>
                  <th className="num">RS</th>
                  <th>Stage</th>
                  <th>Flags</th>
                  {v2 && <th>Status</th>}
                </tr>
              </thead>
              <tbody>
                {display.map((row, idx) => renderRow(row, idx))}
              </tbody>
            </table>
          </div>

          {!v2 && !showAll && data.picks.length === 0 && (
            <div className="sepa-empty-card">
              <div className="eyebrow">No picks</div>
              <p>
                No symbols passed the absolute momentum gate at this lookback.
                {!data.regime.risk_on && ' SPY 12m return is negative — defensive regime.'}
              </p>
            </div>
          )}

          {v2 && !showAll && data.picks.length === 0 && (
            <div className="sepa-empty-card" data-testid="dm-v2-no-picks">
              <div className="eyebrow">No picks</div>
              <p>
                {data.regime.risk_on
                  ? 'No name passes every check at this lookback.'
                  : (data.research_header ?? data.regime.label)}
                {data.bill && data.bill.loaded === false && data.bill.text ? ` ${data.bill.text}.` : ''}
              </p>
            </div>
          )}

          {v2 && !showAll && (data.research?.length ?? 0) > 0 && (
            <section className="dm-v2-section" data-testid="dm-v2-research">
              <div className="eyebrow">{data.research_header ?? 'Research only'}</div>
              <div className="dm-table-wrap">
                <table className="dm-table">
                  <tbody>{(data.research ?? []).map((row, idx) => renderRow(row, idx))}</tbody>
                </table>
              </div>
            </section>
          )}

          {v2 && !showAll && (data.needs_deal_check_count ?? 0) > 0 && (
            <section className="dm-v2-section" data-testid="dm-v2-needs-deal-check">
              <div className="eyebrow">
                Needs a deal check ({data.needs_deal_check_count})
              </div>
              <p className="dm-results__note">
                These pass every other check, but nobody has checked them for a pending deal. They are never picks.
              </p>
              <div className="dm-table-wrap">
                <table className="dm-table">
                  <tbody>{(data.needs_deal_check ?? []).map((row, idx) => renderRow(row, idx))}</tbody>
                </table>
              </div>
            </section>
          )}
        </section>
      )}
    </div>
  );
}
