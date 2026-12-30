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
 * 2026-12-29: a closed row is cells: the 12-month return, a bar from zero to it with a mark at SPY's, the served difference, the
 * stop and how far it is, and whether the holdings are verified. Teal = ahead of SPY, violet = behind. The full served line is in
 * the opened row. With no row and a fund whose bars were not read, the section says so instead of "No industry in trend.".
 * One key line above the rows says what the mark and the two colours are, in the words of the Trending funds key.
 */
import { Fragment, useState } from 'react';
import { AntonacciChart } from './AntonacciCard';
import { ANT_TONE_ICON, AntBar, AntPill } from './AntonacciParts';
import { ANT_CHART_GO, ANT_HOLDINGS_OK } from './AntonacciFunds';
import { SymbolLink } from './SymbolLink';
import {
  ANT_FIT, ANT_FUND_WORDS, ANT_WORDS, dollars, inTrendWords, pct, pctPts, px, type AntChart, type AntIndustry,
} from '../lib/antonacci';
import { barScale, leadOf, type AntScale } from '../lib/antonacciView';
import '../styles/antonacciLists.css';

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

function Row({ r, chart, scale, unverified = false }: { r: AntIndustry; chart: AntChart | null | undefined; scale: AntScale | null; unverified?: boolean }) {
  const [open, setOpen] = useState(false);
  const lead = leadOf(r.vs_spy, 0);                              // the sign of the served difference
  const verified = !unverified && r.qualified === true;
  return (
    <li data-testid={`ant-ind-${r.etf}`} style={{ ...ANT_FIT, borderBottom: '1px solid var(--hairline,#2a2a2a)', padding: '0.3rem 0' }}>
      <div data-testid={`ant-ind-line-${r.etf}`} className="ant-row" style={{ ...ANT_FIT, fontSize: '0.8rem' }}>
        <span className="ant-row-name"><button type="button" aria-expanded={open} aria-label={`${r.etf} chart`} onClick={() => setOpen((o) => !o)} data-testid={`ant-ind-toggle-${r.etf}`}
                className="sym-go" data-word="chart" style={ANT_CHART_GO}>
          {open ? '▾' : '▸'} <span className="mono">{labelsOf(r)}</span>
        </button>
        {' '}<span className="mono"><SymbolLink symbol={r.etf} testid={`ant-fund-link-${r.etf}`} tap /></span></span>
        {' '}<span className="ant-num ant-row-ret">12m {pct(r.ret_12m)}</span>
        {' '}<span className="ant-row-bar">{lead !== 'unknown' && leadOf(r.ret_12m, r.spy_12m) !== 'unknown'
          && <AntBar value={r.ret_12m} bench={r.spy_12m} scale={scale} what="12-month" />}</span>
        {' '}<span className="ant-row-facts">
          <span className="ant-num ant-lead" data-lead={lead}>vs SPY {pct(r.vs_spy)}</span>{' '}
          <span className="ant-num">stop {px(r.state?.stop_next_session)}</span>{' '}
          <span className="ant-num">{pctPts(r.dist_to_stop_pct)} away</span>{' '}
          <AntPill text={verified ? ANT_HOLDINGS_OK : ANT_FUND_WORDS.unverified} tone="none" icon={verified ? '✓' : undefined} dashed={!verified}
                   testid={verified ? undefined : `ant-ind-unverified-${r.etf}`} />
        </span>
      </div>
      {open && <div data-testid={`ant-ind-facts-${r.etf}`} className="ant-small ant-row-open" style={ANT_FIT}>{industryLine(r).slice(`${labelsOf(r)} · ${r.etf} · `.length)}</div>}
      {open && <AntonacciChart chart={chart} testid={`ant-ind-chart-${r.etf}`} />}
    </li>
  );
}

export function AntonacciIndustries({ rows, charts, qualifyingN, unverified = [], unverifiedN, gap }: {
  rows: AntIndustry[]; charts: Record<string, AntChart>; qualifyingN?: number;
  unverified?: AntIndustry[]; unverifiedN?: number;
  /** What the reply says was not read about the industry funds. Only an empty section prints it. */ gap?: string | null;
}) {
  const nUnv = typeof unverifiedN === 'number' ? unverifiedN : unverified.length;
  const scale = barScale([...rows, ...unverified].flatMap((r) => [r.ret_12m, r.spy_12m]));
  const spy = [...rows, ...unverified][0]?.spy_12m;
  const notes = [...new Set(unverified.map((r) => r.note || ANT_WORDS.unverified_row))];
  return (
    <section data-testid="ant-industries" style={{ ...ANT_FIT, marginTop: '0.8rem' }}>
      <h3 style={{ margin: '0 0 0.1rem', fontSize: '1rem' }}>
        {ANT_WORDS.industries} <span className="mono ant-count">({rows.length}{typeof qualifyingN === 'number' && qualifyingN > rows.length ? ` of ${qualifyingN} in trend` : ''})</span>
      </h3>
      {rows.length + unverified.length > 0 && (
        <div data-testid="ant-ind-key" className="ant-small" style={ANT_FIT}>
          {typeof spy === 'number' && Number.isFinite(spy) ? `SPY 12-month ${pct(spy)}: the mark on each bar.` : 'SPY 12-month not known.'} Teal: ahead of SPY. Violet: behind. Not a buy signal.
        </div>
      )}
      {rows.length === 0 && nUnv === 0
        && <div data-testid="ant-ind-empty" className="ant-note" data-ant-tone={gap ? 'warn' : 'none'} data-icon={ANT_TONE_ICON[gap ? 'warn' : 'none']} style={ANT_FIT}>{gap ? `Not known: ${gap}.` : ANT_WORDS.no_industry}</div>}
      {rows.length > 0
        && <ul style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: 0 }}>{rows.map((r) => <Row key={r.etf} r={r} chart={charts[r.etf]} scale={scale} />)}</ul>}
      {nUnv > 0 && (
        <div data-testid="ant-ind-unverified" style={{ ...ANT_FIT, marginTop: rows.length ? '0.3rem' : 0 }}>
          <div data-testid="ant-ind-unverified-line" style={{ ...ANT_FIT, fontSize: '0.8rem' }}>
            {nUnv} {ANT_WORDS.unverified_in_trend}{unverified.map((r, i) => <Fragment key={r.etf}>{i ? ', ' : ': '}<SymbolLink symbol={r.etf} /></Fragment>)}
          </div>
          {notes.length > 0 && <div data-testid="ant-ind-unverified-note" className="ant-small" style={ANT_FIT}>{notes.map((n) => <div key={n} style={ANT_FIT}>{n}</div>)}</div>}
          <ul style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: 0 }}>
            {unverified.map((r) => <Row key={r.etf} r={r} chart={charts[r.etf]} scale={scale} unverified />)}
          </ul>
        </div>
      )}
    </section>
  );
}

export default AntonacciIndustries;
