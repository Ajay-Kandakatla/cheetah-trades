/* Antonacci tab — Trending funds (2026-12-25). DISPLAY ONLY: no stock, card, gate or fold reads this list.
 *
 * Why: BUG, HACK, CIBR, the REIT funds and the cloud funds trend in the research, and the tab follows only the funds
 * mapped to a house industry label. One line per theme (its best fund); the theme's other funds sit behind "+n more".
 * Order and every number are served (backend `fund_ranking`); nothing is ranked or computed here. A tap opens the
 * fund's daily chart, read lazily (useAntFund), in the same chart block the industry rows use. No reply = no section.
 * 2026-12-26: the ticker opens its SEPA page; the arrow and the theme name open the chart.
 */
import { useState } from 'react';
import { AntonacciChart } from './AntonacciCard';
import { SymbolLink, SymbolText } from './SymbolLink';
import { useAntFund, type AntLazyChart } from '../hooks/useAntonacci';
import { ANT_FIT, ANT_FUND_WORDS, ANT_OFF_WORDS, fundGroups, fundLine, type AntFundRow, type AntFunds } from '../lib/antonacci';

const plain = { background: 'transparent', border: 'none', color: 'inherit', cursor: 'pointer', padding: 0, textAlign: 'left' } as const;
const small = { ...ANT_FIT, fontSize: '0.74rem', opacity: 0.8 } as const;

/** The chart button of a fund or industry line: `SymbolGo`'s look, at the line's own size, with the arrow and the name in it. */
export const ANT_CHART_GO = { ...ANT_FIT, flexWrap: 'wrap', gap: '0.3em', color: 'inherit', fontSize: 'inherit', textAlign: 'left' } as const;

/** The body of a row's lazily read chart: loading, error with a retry, the served sentence, or the chart. */
export function LazyChart({ f, id, error }: { f: AntLazyChart; id: string; error: string }) {
  if (f.phase === 'ready') return <AntonacciChart chart={f.chart} testid={id} />;
  if (f.phase === 'error') {
    return (
      <div role="alert" data-testid={`${id}-error`} style={{ ...ANT_FIT, fontSize: '0.74rem' }}>
        {error} ({f.text}){' '}
        <button type="button" onClick={f.reload} style={{ fontSize: '0.72rem' }}>Try again</button>
      </div>
    );
  }
  if (f.phase === 'none' || f.phase === 'off') return <div data-testid={`${id}-none`} style={small}>{f.text ?? ANT_OFF_WORDS}</div>;
  return <div data-testid={`${id}-loading`} style={small}>{ANT_FUND_WORDS.loading}</div>;
}

/** Mounted only while its row is open, so nothing is read before the tap. */
function FundChart({ symbol }: { symbol: string }) {
  return <LazyChart f={useAntFund(symbol, true)} id={`ant-fund-chart-${symbol}`} error={ANT_FUND_WORDS.error} />;
}

function Fund({ r, name }: { r: AntFundRow; name?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div data-testid={`ant-fund-${r.symbol}`} style={ANT_FIT}>
      <div data-testid={`ant-fund-line-${r.symbol}`} style={{ ...ANT_FIT, fontSize: '0.8rem' }}>
        <button type="button" aria-expanded={open} aria-label={`${r.symbol} chart`} onClick={() => setOpen((o) => !o)}
                className="sym-go" data-word="chart" data-testid={`ant-fund-toggle-${r.symbol}`} style={ANT_CHART_GO}>
          {open ? '▾' : '▸'}{name && <b> {name}</b>}
        </button>
        {name ? <b> · </b> : ' '}
        <span className="mono"><SymbolLink symbol={r.symbol} testid={`ant-fund-link-${r.symbol}`} tap />{fundLine(r).slice(r.symbol.length)}</span>
      </div>
      {open && <FundChart symbol={r.symbol} />}
    </div>
  );
}

function Theme({ g }: { g: ReturnType<typeof fundGroups>[number] }) {
  const [all, setAll] = useState(false);
  return (
    <li data-testid={`ant-fund-group-${g.group}`} style={{ ...ANT_FIT, borderBottom: '1px solid var(--hairline,#2a2a2a)', padding: '0.3rem 0' }}>
      <Fund r={g.lead} name={g.name} />
      {g.more.length > 0 && (
        <button type="button" aria-expanded={all} onClick={() => setAll((a) => !a)} data-testid={`ant-fund-more-${g.group}`}
                style={{ ...ANT_FIT, ...plain, fontSize: '0.72rem', opacity: 0.8, textDecoration: 'underline', paddingLeft: '1rem' }}>
          {all ? 'show less' : `+${g.more.length} more`}
        </button>
      )}
      {all && <div style={{ ...ANT_FIT, paddingLeft: '1rem' }}>{g.more.map((r) => <Fund key={r.symbol} r={r} />)}</div>}
    </li>
  );
}

export function AntonacciFunds({ funds }: { funds: AntFunds | null }) {
  if (!funds) return null;
  const groups = fundGroups(funds.rows);
  const out = [
    ...(funds.stale ?? []).map((s) => ({ symbol: s.symbol, text: `${s.symbol}: ${s.reason || s.state || 'not current'}` })),
    ...(funds.not_in_cache ?? []).map((s) => ({ symbol: s, text: `${s}: no bars on file` })),
  ];
  return (
    <section data-testid="ant-funds" style={{ ...ANT_FIT, marginTop: '0.8rem' }}>
      <h3 style={{ margin: '0 0 0.1rem', fontSize: '1rem' }}>
        {ANT_FUND_WORDS.title} <span className="mono" style={{ opacity: 0.6, fontSize: '0.8rem' }}>({funds.rows.length})</span>
      </h3>
      <div data-testid="ant-funds-only" style={small}>{funds.text || ANT_FUND_WORDS.only}</div>
      {groups.length === 0 && (
        <div data-testid="ant-funds-empty" style={{ ...ANT_FIT, fontSize: '0.8rem' }}>{funds.reason ? `No ranking: ${funds.reason}` : ANT_FUND_WORDS.none}</div>
      )}
      {groups.length > 0 && <ul style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: 0 }}>{groups.map((g) => <Theme key={g.group} g={g} />)}</ul>}
      {out.length > 0 && (
        <details data-testid="ant-funds-out" style={{ ...ANT_FIT, marginTop: '0.2rem', fontSize: '0.72rem', opacity: 0.8 }}>
          <summary style={{ cursor: 'pointer' }}>{ANT_FUND_WORDS.not_ranked} ({out.length})</summary>
          <ul style={{ ...ANT_FIT, margin: 0, paddingLeft: '1rem' }}>{out.map((o) => <li key={o.text} style={ANT_FIT}><SymbolText {...o} linkTestid={`ant-fund-link-${o.symbol}`} /></li>)}</ul>
        </details>
      )}
    </section>
  );
}

export default AntonacciFunds;
