/* Antonacci tab — Trending funds (2026-12-25). DISPLAY ONLY: no stock, card, gate or fold reads this list.
 *
 * Why: BUG, HACK, CIBR, the REIT funds and the cloud funds trend in the research, and the tab follows only the funds
 * mapped to a house industry label. One line per theme (its best fund); the theme's other funds sit behind "+n more".
 * Order and every number are served (backend `fund_ranking`); nothing is ranked or computed here. A tap opens the
 * fund's daily chart, read lazily (useAntFund), in the same chart block the industry rows use. No reply = no section.
 * 2026-12-26: the ticker opens its SEPA page; the arrow and the theme name open the chart.
 * 2026-12-29: a closed row is cells: the 12-1, a bar from zero to it with a mark at SPY's, the stop and how far it is. Teal =
 * ahead of SPY, violet = behind, never green or red: a rising fund is not a buy signal. The full served line is in the opened row.
 */
import { useState, type ReactNode } from 'react';
import { AntonacciChart } from './AntonacciCard';
import { ANT_TONE_ICON, AntBar, AntPill } from './AntonacciParts';
import { SymbolLink, SymbolText } from './SymbolLink';
import { useAntFund, type AntLazyChart } from '../hooks/useAntonacci';
import {
  ANT_FIT, ANT_FUND_WORDS, ANT_OFF_WORDS, fundGroups, fundLine, pct, pctPts, px, type AntFundRow, type AntFunds,
} from '../lib/antonacci';
import { barScale, leadOf, type AntScale, type AntTone } from '../lib/antonacciView';
import '../styles/antonacciLists.css';

const plain = { background: 'transparent', border: 'none', color: 'inherit', cursor: 'pointer', padding: 0, textAlign: 'left' } as const;
const small = { ...ANT_FIT, fontSize: '0.74rem', opacity: 0.8 } as const;

/** The chart button of a fund or industry line: `SymbolGo`'s look, at the line's own size, with the arrow and the name in it. */
export const ANT_CHART_GO = { ...ANT_FIT, flexWrap: 'wrap', gap: '0.3em', color: 'inherit', fontSize: 'inherit', textAlign: 'left' } as const;

/** The badge both lists use. Dashed = the holdings of this fund were not checked. */
export const ANT_HOLDINGS_OK = 'holdings verified';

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

function Fund({ r, name, scale, more }: { r: AntFundRow; name?: string; scale: AntScale | null; more?: ReactNode }) {
  const [open, setOpen] = useState(false);
  const lead = leadOf(r.mom_12_1, r.spy_12_1);
  const verified = r.holdings === 'verified';
  return (
    <div data-testid={`ant-fund-${r.symbol}`} style={ANT_FIT}>
      <div data-testid={`ant-fund-line-${r.symbol}`} className="ant-row" style={{ ...ANT_FIT, fontSize: '0.8rem' }}>
        <span className="ant-row-name"><button type="button" aria-expanded={open} aria-label={`${r.symbol} chart`} onClick={() => setOpen((o) => !o)}
                className="sym-go" data-word="chart" data-testid={`ant-fund-toggle-${r.symbol}`} style={ANT_CHART_GO}>
          {open ? '▾' : '▸'}{name && <b> {name}</b>}
        </button>
        {' '}<span className="mono"><SymbolLink symbol={r.symbol} testid={`ant-fund-link-${r.symbol}`} tap /></span>
        {' '}<span className="ant-small">{r.scope}</span></span>
        {' '}<span className="ant-num ant-lead ant-row-ret" data-lead={lead}>{pct(r.mom_12_1)}</span>
        {' '}<span className="ant-row-bar">{lead !== 'unknown' && <AntBar value={r.mom_12_1} bench={r.spy_12_1} scale={scale} what="12-1" />}</span>
        {' '}<span className="ant-row-facts">
          <span className="ant-num">stop {px(r.stop)}</span>{' '}
          <span className="ant-num">{pctPts(r.dist_to_stop_pct)} away</span>{' '}
          <AntPill text={verified ? ANT_HOLDINGS_OK : ANT_FUND_WORDS.unverified} tone="none" icon={verified ? '✓' : undefined} dashed={!verified} />
          {more && <>{' '}{more}</>}
        </span>
      </div>
      {open && <div data-testid={`ant-fund-facts-${r.symbol}`} className="ant-small ant-row-open" style={ANT_FIT}>{fundLine(r).slice(`${r.symbol} · `.length)}</div>}
      {open && <FundChart symbol={r.symbol} />}
    </div>
  );
}

function Theme({ g, scale }: { g: ReturnType<typeof fundGroups>[number]; scale: AntScale | null }) {
  const [all, setAll] = useState(false);
  const more = g.more.length > 0 && (
    <button type="button" aria-expanded={all} onClick={() => setAll((a) => !a)} data-testid={`ant-fund-more-${g.group}`}
            className="ant-more" style={{ ...ANT_FIT, ...plain, fontSize: '0.75rem', textDecoration: 'underline' }}>
      {all ? 'show less' : `+${g.more.length} more`}
    </button>
  );
  return (
    <li data-testid={`ant-fund-group-${g.group}`} style={{ ...ANT_FIT, borderBottom: '1px solid var(--hairline,#2a2a2a)', padding: '0.3rem 0' }}>
      <Fund r={g.lead} name={g.name} scale={scale} more={more} />
      {all && <div className="ant-row-more" style={ANT_FIT}>{g.more.map((r) => <Fund key={r.symbol} r={r} scale={scale} />)}</div>}
    </li>
  );
}

const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
/** "26 of 91 funds in trend · 26 ahead of SPY", or null unless all three counts are served. */
function countsLine(f: AntFunds): string | null {
  return fin(f.n) && fin(f.in_trend_n) && fin(f.beat_spy_n) ? `${f.in_trend_n} of ${f.n} funds in trend · ${f.beat_spy_n} ahead of SPY` : null;
}

export function AntonacciFunds({ funds }: { funds: AntFunds | null }) {
  if (!funds) return null;
  const groups = fundGroups(funds.rows);
  const out = [
    ...(funds.stale ?? []).map((s) => ({ symbol: s.symbol, text: `${s.symbol}: ${s.reason || s.state || 'not current'}` })),
    ...(funds.not_in_cache ?? []).map((s) => ({ symbol: s, text: `${s}: no bars on file` })),
  ];
  const scale = barScale(funds.rows.flatMap((r) => [r.mom_12_1, r.spy_12_1]));
  const spy = funds.rows[0]?.spy_12_1;
  const counts = countsLine(funds);
  const unread = !funds.reason && out.length > 0;                // an empty list with a fund not read is not a finished zero
  const emptyTone: AntTone = funds.reason || unread ? 'warn' : 'none';
  return (
    <section data-testid="ant-funds" style={{ ...ANT_FIT, marginTop: '0.8rem' }}>
      <h3 style={{ margin: '0 0 0.1rem', fontSize: '1rem' }}>
        {ANT_FUND_WORDS.title} <span className="mono ant-count">({funds.rows.length})</span>
      </h3>
      <div data-testid="ant-funds-only" className="ant-small" style={ANT_FIT}>{funds.text || ANT_FUND_WORDS.only}</div>
      {counts && <div data-testid="ant-funds-counts" className="ant-small" style={ANT_FIT}>{counts}</div>}
      {groups.length > 0 && (
        <div data-testid="ant-funds-key" className="ant-small" style={ANT_FIT}>
          {fin(spy) ? `SPY 12-1 ${pct(spy)}: the mark on each bar.` : 'SPY 12-1 not known.'} Teal: ahead of SPY. Violet: behind. Not a buy signal.
        </div>
      )}
      {groups.length === 0 && (
        <div className="ant-note" data-ant-tone={emptyTone} data-icon={ANT_TONE_ICON[emptyTone]} style={ANT_FIT}>
          <span data-testid="ant-funds-empty">{funds.reason ? `No ranking: ${funds.reason}` : ANT_FUND_WORDS.none}</span>
          {unread && <>{' '}<span data-testid="ant-funds-gap">{out.length} funds not read</span></>}
        </div>
      )}
      {groups.length > 0 && <ul style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: 0 }}>{groups.map((g) => <Theme key={g.group} g={g} scale={scale} />)}</ul>}
      {out.length > 0 && (
        <details data-testid="ant-funds-out" className="ant-small" style={{ ...ANT_FIT, marginTop: '0.2rem' }}>
          <summary style={{ cursor: 'pointer' }}>{ANT_FUND_WORDS.not_ranked} ({out.length})</summary>
          <ul style={{ ...ANT_FIT, margin: 0, paddingLeft: '1rem' }}>{out.map((o) => <li key={o.text} style={ANT_FIT}><SymbolText {...o} linkTestid={`ant-fund-link-${o.symbol}`} /></li>)}</ul>
        </details>
      )}
    </section>
  );
}

export default AntonacciFunds;
