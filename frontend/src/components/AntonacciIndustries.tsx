/* Antonacci tab — Leading industries (spec antonacci 2026-12-24 §3.2, WP-J).
 *
 * 0 to 5 one-line rows, in the served order (12-month return vs SPY, OURS / UNMEASURED, HC-5). One ETF covering two
 * labels is ONE row naming both. Row: label(s), ETF, "in trend since {date}", upper band, stop, distance to stop,
 * 12-month vs SPY, 14-day volatility, ETF dollar volume (HC-17: no minimum, the number is shown). The Rotation chip is
 * not served yet (WP-I: "not joined"), so nothing is drawn for it. Tapping a row opens the ETF's chart with the
 * channel lines (the served chart; the chart draws, it computes nothing). Industries are rows, not cards (§3.6).
 *
 * Refix 2026-12-25: an ETF in trend whose map row is not holdings-verified is NOT a qualifying industry (his answer:
 * "closest fund only after holdings verification") but it is not "no industry in trend" either. When none qualifies
 * and some are in trend unverified, the section says "{n} in trend, holdings not verified" and names them (same row,
 * same chart, marked "holdings not verified: not a qualifying industry"). "No industry in trend." only when none is.
 * 2026-12-26: the ETF's ticker opens its SEPA page; the arrow and the industry name open the chart.
 */
import { Fragment, useState } from 'react';
import { AntonacciChart } from './AntonacciCard';
import { ANT_CHART_GO } from './AntonacciFunds';
import { SymbolLink } from './SymbolLink';
import {
  ANT_FIT, ANT_WORDS, dollars, inTrendWords, pct, pctPts, px, type AntChart, type AntIndustry,
} from '../lib/antonacci';

const labelsOf = (r: AntIndustry): string => (r.labels || []).join(' / ');

export function industryLine(r: AntIndustry): string {
  const st = r.state || {};
  return [
    `${labelsOf(r)} · ${r.etf}`,
    inTrendWords(st.state, st.entry_date, st.entry_on_or_before),
    `upper ${px(st.upper_band)}`,
    `stop ${px(st.stop_next_session)} (${pctPts(r.dist_to_stop_pct)} away)`,
    `12m ${pct(r.ret_12m)} vs SPY ${pct(r.spy_12m)}`,
    `vol14 ${pct(r.vol_14, 2)}`,
    `${dollars(r.dollar_vol)}/day`,
  ].join(' · ');
}

function Row({ r, chart, unverified = false }: { r: AntIndustry; chart: AntChart | null | undefined; unverified?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <li data-testid={`ant-ind-${r.etf}`} style={{ ...ANT_FIT, borderBottom: '1px solid var(--hairline,#2a2a2a)', padding: '0.3rem 0' }}>
      <div data-testid={`ant-ind-line-${r.etf}`} style={{ ...ANT_FIT, fontSize: '0.8rem' }}>
        <button type="button" aria-expanded={open} aria-label={`${r.etf} chart`} onClick={() => setOpen((o) => !o)} data-testid={`ant-ind-toggle-${r.etf}`}
                className="sym-go" data-word="chart" style={ANT_CHART_GO}>
          {open ? '▾' : '▸'} <span className="mono">{labelsOf(r)}</span>
        </button>
        <span className="mono"> · <SymbolLink symbol={r.etf} testid={`ant-fund-link-${r.etf}`} tap />{industryLine(r).slice(`${labelsOf(r)} · ${r.etf}`.length)}</span>
        {unverified && <span data-testid={`ant-ind-unverified-${r.etf}`} style={{ opacity: 0.75 }}> · {r.note || ANT_WORDS.unverified_row}</span>}
      </div>
      {open && <AntonacciChart chart={chart} testid={`ant-ind-chart-${r.etf}`} />}
    </li>
  );
}

export function AntonacciIndustries({ rows, charts, qualifyingN, unverified = [], unverifiedN }: {
  rows: AntIndustry[]; charts: Record<string, AntChart>; qualifyingN?: number;
  unverified?: AntIndustry[]; unverifiedN?: number;
}) {
  const nUnv = typeof unverifiedN === 'number' ? unverifiedN : unverified.length;
  return (
    <section data-testid="ant-industries" style={{ ...ANT_FIT, marginTop: '0.8rem' }}>
      <h3 style={{ margin: '0 0 0.1rem', fontSize: '1rem' }}>
        {ANT_WORDS.industries} <span className="mono" style={{ opacity: 0.6, fontSize: '0.8rem' }}>({rows.length}{typeof qualifyingN === 'number' && qualifyingN > rows.length ? ` of ${qualifyingN} in trend` : ''})</span>
      </h3>
      {rows.length === 0 && nUnv === 0
        && <div data-testid="ant-ind-empty" style={{ ...ANT_FIT, fontSize: '0.8rem', opacity: 0.8 }}>{ANT_WORDS.no_industry}</div>}
      {rows.length > 0
        && <ul style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: 0 }}>{rows.map((r) => <Row key={r.etf} r={r} chart={charts[r.etf]} />)}</ul>}
      {nUnv > 0 && (
        <div data-testid="ant-ind-unverified" style={{ ...ANT_FIT, marginTop: rows.length ? '0.3rem' : 0 }}>
          <div data-testid="ant-ind-unverified-line" style={{ ...ANT_FIT, fontSize: '0.8rem', opacity: 0.85 }}>
            {nUnv} {ANT_WORDS.unverified_in_trend}{unverified.map((r, i) => <Fragment key={r.etf}>{i ? ', ' : ': '}<SymbolLink symbol={r.etf} /></Fragment>)}
          </div>
          <ul style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: 0 }}>
            {unverified.map((r) => <Row key={r.etf} r={r} chart={charts[r.etf]} unverified />)}
          </ul>
        </div>
      )}
    </section>
  );
}

export default AntonacciIndustries;
