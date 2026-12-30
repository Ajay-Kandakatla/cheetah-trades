/* Antonacci tab — the reference fold "n names checked for the cards (reference, A to Z)" (spec antonacci 2026-12-24 §3.1 #6, WP-J;
 * 2026-12-25 S2-1: last on the page, closed, sorted by ticker so the title is true).
 *
 * Every ranked and blocked name with its outcome and the FIRST gate it fails (served), plus every mapped industry ETF
 * with its state, and the industries with no ETF. A table in its own horizontal scroll (430 px). No chart data here:
 * the universe is a large list (chart matrix: "no chart data in large list").
 *
 * 2026-12-29 (dashboard): a dot in the Outcome cell, beside its word. `market` = the tone of "blocked only by the market"
 * (red on a decided block, else amber). A plain `blocked` is grey: most of those names were never read. The dot is an empty
 * span; columns, order and scroll boxes are as before.
 */
import { SstSymbolLink } from './BrokenTrendSection';
import { SymbolLink } from './SymbolLink';
import {
  ANT_FIT, GATE_WORDS, OUTCOME_WORDS, dollars, pct, universeTitle, type AntReply,
} from '../lib/antonacci';
import { outcomeTone, type AntTone } from '../lib/antonacciView';

const cell = { ...ANT_FIT, padding: '2px 6px', borderBottom: '1px solid var(--hairline,#2a2a2a)', textAlign: 'left' as const, verticalAlign: 'top' as const };

export function AntonacciUniverse({ universe, market = 'warn' }: { universe: AntReply['universe']; market?: AntTone }) {
  const rows = [...(universe.rows || [])].sort((a, b) => (a.symbol < b.symbol ? -1 : a.symbol > b.symbol ? 1 : 0));
  const inds = universe.industries_all || [];
  const noEtf = universe.no_etf_industries || [];
  return (
    <details data-testid="ant-universe" style={{ ...ANT_FIT, marginTop: '0.6rem' }}>
      <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: '0.86rem' }}>{universeTitle(universe.n ?? rows.length)}</summary>
      <div style={{ ...ANT_FIT, overflowX: 'auto', maxHeight: '28rem', overflowY: 'auto' }}>
        <table data-testid="ant-universe-table" className="mono" style={{ borderCollapse: 'collapse', fontSize: '0.72rem' }}>
          <thead>
            <tr>{['Symbol', 'Industry', 'ETF', 'Outcome', 'First failing gate', '12-1', 'vs bill', 'vs SPY', 'Eligibility', 'SST'].map((h) => <th key={h} style={cell}>{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.symbol} data-testid={`ant-u-${r.symbol}`} data-outcome={r.outcome}>
                <td style={cell}><SstSymbolLink symbol={r.symbol} /></td>
                <td style={cell}>{r.industry ?? '—'}</td>
                <td style={cell}>{r.etf ? <SymbolLink symbol={r.etf} /> : '—'}</td>
                <td style={cell}><span className="ant-dot" aria-hidden="true" data-ant-tone={outcomeTone(r.outcome, market)} />{OUTCOME_WORDS[r.outcome] ?? r.outcome}</td>
                <td style={cell}>{r.first_fail ? `${GATE_WORDS[r.first_fail] ?? r.first_fail}: ${r.reason ?? ''}` : '—'}</td>
                <td style={cell}>{pct(r.mom_12_1)}</td>
                <td style={cell}>{r.vs_bill ?? '—'}</td>
                <td style={cell}>{r.vs_spy ?? '—'}</td>
                <td style={cell}>{r.eligibility?.status ?? '—'}</td>
                <td style={cell}>{r.sst ? `${r.sst.rule ?? ''} ${r.sst.state ?? ''}` : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div style={{ ...ANT_FIT, fontWeight: 700, fontSize: '0.8rem', marginTop: '0.5rem' }}>Industry ETFs ({inds.length})</div>
      <div style={{ ...ANT_FIT, overflowX: 'auto' }}>
        <table data-testid="ant-universe-etfs" className="mono" style={{ borderCollapse: 'collapse', fontSize: '0.72rem' }}>
          <thead><tr>{['ETF', 'Industry', 'State', 'Since', '12m vs SPY', '$/day', 'Names', 'Why not'].map((h) => <th key={h} style={cell}>{h}</th>)}</tr></thead>
          <tbody>
            {inds.map((r) => (
              <tr key={r.etf} data-testid={`ant-u-etf-${r.etf}`}>
                <td style={cell}><SymbolLink symbol={r.etf} /></td>
                <td style={cell}>{(r.labels || []).join(' / ')}</td>
                <td style={cell}>{r.state ?? '—'}</td>
                <td style={cell}>{r.entry_date ?? '—'}</td>
                <td style={cell}>{pct(r.vs_spy)}</td>
                <td style={cell}>{dollars(r.dollar_vol)}</td>
                <td style={cell}>{r.members_n ?? 0}</td>
                <td style={cell}>{r.qualified ? '—' : (r.reason ?? '—')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div data-testid="ant-universe-no-etf" style={{ ...ANT_FIT, fontSize: '0.72rem', opacity: 0.8, marginTop: '0.4rem' }}>
        Industries with no ETF (do not qualify): {noEtf.length ? noEtf.map((x) => `${x.label} (${x.n})`).join(', ') : 'none'}
        {typeof universe.no_label_n === 'number' && universe.no_label_n > 0 ? ` · ${universe.no_label_n} name(s) with no industry label` : ''}
      </div>
    </details>
  );
}

export default AntonacciUniverse;
