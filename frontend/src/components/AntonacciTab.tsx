/* Antonacci tab — the page at /sepa?view=antonacci (spec antonacci 2026-12-24 §3.1, WP-J). The switch button and the
 * route line are WP-K's; this file is the view only.
 *
 * Layout (§3.1), top to bottom:
 *  1. Title, the subtitle "Pounce stock-selection adaptation — not Antonacci's original ETF strategy", the served header
 *     ("Research. Unmeasured. No proven edge."), as-of, basis, BOTH market reads by name ("SPY vs bill: …", "House market
 *     state: …"), and the paper caveat (the ETF version 7.7% a year against SPY 10.0%, p25) — visible, not drawer-only,
 *     in every state including loading, error and off.
 *     Right under the reads line: "Top 10 to watch" (2026-12-25), the served watch-only list; a row opens its daily chart,
 *     read only then. A reply with no `top_watch` key (an older server) draws no section.
 *  2. Top Swing Candidates: 0 to 5 served cards, never padded; "n of n are {sector}" lines and the one-sector warning.
 *     Empty = the served "No qualified setup." and its ONE reason with counts.
 *     Then "Trending funds" (2026-12-25): a display-only fund list; no stock, card, gate or fold reads it.
 *  3. Leading industries: rows; a tap opens the ETF chart.
 *  4. Fold "Blocked only by the market (n)": one-line rows naming which market read stops each.
 *  5. "Needs a deal check (n)": VISIBLE and open whenever it has a name (his answer: unknown deal status belongs here,
 *     never on a card); gone when empty (§3.6).
 *  6. ⓘ: the served rules, paper scope, volume and Stockbee words, the caveat again.
 *  7. Last, closed: "n names checked for the cards (reference, A to Z)".
 * A failed load is an ERROR with a retry, never an empty board. No order, alert or size control anywhere.
 */
import { AntonacciCard } from './AntonacciCard';
import { AntonacciFunds, LazyChart } from './AntonacciFunds';
import { AntonacciIndustries } from './AntonacciIndustries';
import { AntonacciTop10 } from './AntonacciTop10';
import { AntonacciUniverse } from './AntonacciUniverse';
import { SstSymbolLink } from './BrokenTrendSection';
import { useAntStock, useAntonacci } from '../hooks/useAntonacci';
import {
  ANT_FIT, ANT_LOAD_ERROR, ANT_OFF_WORDS, ANT_STOCK_ERROR, ANT_WORDS, ANTONACCI_CAVEAT_FALLBACK, ANTONACCI_HEADER_FALLBACK,
  ANTONACCI_SUBTITLE, ANTONACCI_TITLE, antFunds, houseMarketLine, px, spyBillLine, type AntFoldRow, type AntReply,
} from '../lib/antonacci';

const grid = { display: 'grid', gap: '0.5rem', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 26rem), 1fr))' } as const;

function Caveat({ text }: { text: string }) {
  return (
    <div data-testid="ant-caveat" role="note"
         style={{ ...ANT_FIT, margin: '0.3rem 0', padding: '0.35rem 0.6rem', borderRadius: 8, fontSize: '0.76rem',
                  border: '1px solid rgba(245,158,11,0.45)', background: 'rgba(245,158,11,0.08)' }}>
      {text}
    </div>
  );
}

function FoldRow({ r, kind }: { r: AntFoldRow; kind: 'market' | 'deal' }) {
  return (
    <li data-testid={`ant-${kind}-${r.symbol}`} style={{ ...ANT_FIT, fontSize: '0.78rem', padding: '0.15rem 0' }}>
      <SstSymbolLink symbol={r.symbol} />
      <span className="mono"> · {r.rule ?? 'no setup'} · pivot {px(r.pivot)} · stop {px(r.stop)} · {r.state_if_clear === 'buy_ready' ? 'Buy-ready' : 'Ready'} if clear</span>
      {kind === 'market' && (r.blocked_by || []).length > 0 && <span> · stopped by: {(r.blocked_by || []).join('; ')}</span>}
      <span data-testid="ant-deal-text" style={{ color: r.deal && !r.deal.ok ? 'var(--warn, #e8a33d)' : undefined }}> · {r.deal?.text ?? 'deal not checked'}</span>
    </li>
  );
}

/** Mounted only while its Top 10 row is open, so nothing is read before the tap. */
function StockChart({ symbol }: { symbol: string }) {
  return <LazyChart f={useAntStock(symbol, true)} id={`ant-stock-chart-${symbol}`} error={ANT_STOCK_ERROR} />;
}

function Board({ reply }: { reply: AntReply }) {
  const cards = reply.cards;
  const mkt = reply.folds.blocked_by_market;
  const deal = reply.folds.needs_deal_check;
  const conc = reply.concentration || {};
  const er = reply.empty_reason;
  const info = reply.info || {};
  return (
    <>
      <section data-testid="ant-cards" style={{ ...ANT_FIT, marginTop: '0.6rem' }}>
        <h3 style={{ margin: '0 0 0.2rem', fontSize: '1rem' }}>{ANT_WORDS.cards} <span className="mono" style={{ opacity: 0.6, fontSize: '0.8rem' }}>({cards.length})</span></h3>
        {(conc.lines || []).map((l) => <div key={l} data-testid="ant-concentration" style={{ ...ANT_FIT, fontSize: '0.76rem' }}>{l}</div>)}
        {conc.warning && <div data-testid="ant-concentration-warning" role="status" style={{ ...ANT_FIT, fontSize: '0.76rem', color: 'var(--warn, #e8a33d)' }}>{conc.warning}</div>}
        {cards.length === 0 ? (
          <div data-testid="ant-empty" style={{ ...ANT_FIT, padding: '0.5rem 0.7rem', border: '1px dashed var(--hairline,#2a2a2a)', borderRadius: 8 }}>
            <b>{er?.headline ?? 'No qualified setup.'}</b> <span data-testid="ant-empty-reason">{er?.text ?? ''}</span>
            {er?.counts && (
              <div className="mono" style={{ ...ANT_FIT, fontSize: '0.7rem', opacity: 0.75 }}>
                names {er.counts.names ?? 0} · industry {er.counts.industry ?? 0} · momentum {er.counts.momentum ?? 0} · eligible {er.counts.eligibility ?? 0} · structure {er.counts.structure ?? 0} · deal checked {er.counts.deal_check ?? 0}
              </div>
            )}
          </div>
        ) : (
          <div style={grid}>
            {cards.map((c) => (
              <div key={c.symbol} style={ANT_FIT}><AntonacciCard card={c} chart={reply.charts[c.symbol]} /></div>
            ))}
          </div>
        )}
        {(reply.not_shown_over_max ?? 0) > 0 && (
          <div style={{ ...ANT_FIT, fontSize: '0.72rem', opacity: 0.8 }}>{reply.not_shown_over_max} more qualified, not shown (five at most): see the A to Z list at the bottom.</div>
        )}
      </section>

      <AntonacciFunds funds={antFunds(reply)} />

      <AntonacciIndustries rows={reply.industries} charts={reply.charts} qualifyingN={reply.industries_qualifying_n}
                           unverified={reply.industries_unverified_in_trend ?? []}
                           unverifiedN={reply.industries_unverified_in_trend_n} />

      <details data-testid="ant-market-fold" style={{ ...ANT_FIT, marginTop: '0.6rem' }}>
        <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: '0.86rem' }}>{ANT_WORDS.market_fold} ({mkt.length})</summary>
        <ul style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: '0.2rem 0 0' }}>{mkt.map((r) => <FoldRow key={r.symbol} r={r} kind="market" />)}</ul>
      </details>

      {deal.length > 0 && (
        <details open data-testid="ant-deal-fold" style={{ ...ANT_FIT, marginTop: '0.6rem', padding: '0.3rem 0.5rem', borderRadius: 8, border: '1px solid rgba(232,163,61,0.45)' }}>
          <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: '0.86rem' }}>{ANT_WORDS.deal_fold} ({deal.length})</summary>
          <div style={{ ...ANT_FIT, fontSize: '0.72rem', opacity: 0.8 }}>{ANT_WORDS.deal_fold_line}</div>
          <ul style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: '0.2rem 0 0' }}>{deal.map((r) => <FoldRow key={r.symbol} r={r} kind="deal" />)}</ul>
        </details>
      )}

      <details data-testid="ant-info" style={{ ...ANT_FIT, marginTop: '0.6rem' }}>
        <summary style={{ cursor: 'pointer', fontSize: '0.8rem' }}>{ANT_WORDS.info}</summary>
        <ul style={{ ...ANT_FIT, fontSize: '0.74rem', paddingLeft: '1rem', margin: '0.2rem 0 0' }}>
          {['rules', 'paper_scope', 'caveat', 'volume', 'stockbee', 'industry_filter'].filter((k) => typeof info[k] === 'string').map((k) => (
            <li key={k} style={ANT_FIT}>{info[k]}</li>
          ))}
          {reply.basis_text && <li style={ANT_FIT}>Basis: {reply.basis_text}</li>}
          {reply.rules_version && <li className="mono" style={ANT_FIT}>{reply.rules_version}</li>}
        </ul>
      </details>

      <AntonacciUniverse universe={reply.universe} />
    </>
  );
}

export function AntonacciTab() {
  const st = useAntonacci();
  const reply = st.phase === 'ready' ? st.reply : null;
  return (
    <div className="ant-view" data-testid="ant-view" style={ANT_FIT}>
      <h2 style={{ margin: '0.2rem 0 0', fontSize: '1.2rem' }}>{ANTONACCI_TITLE}</h2>
      <div data-testid="ant-subtitle" style={{ ...ANT_FIT, fontSize: '0.82rem', opacity: 0.9 }}>{ANTONACCI_SUBTITLE}</div>
      <div data-testid="ant-header" style={{ ...ANT_FIT, fontWeight: 700, fontSize: '0.86rem' }}>{reply?.header ?? ANTONACCI_HEADER_FALLBACK}</div>
      {reply && (
        <div data-testid="ant-reads" className="mono" style={{ ...ANT_FIT, fontSize: '0.72rem', opacity: 0.85 }}>
          As of {reply.as_of ?? '—'} · {reply.basis === 'price' ? 'price return (no dividends)' : (reply.basis ?? 'basis n/a')}
          {' · '}<span data-testid="ant-read-spy">{spyBillLine(reply.reads.spy_vs_bill)}</span>
          {' · '}<span data-testid="ant-read-house">{houseMarketLine(reply.reads.house_market)}</span>
        </div>
      )}
      {reply?.top_watch !== undefined && (
        <AntonacciTop10 top={reply?.top_watch} onOpen={(s) => <StockChart symbol={s} />}
                        onRetry={reply?.sst && reply.sst.state !== 'ready' ? st.reload : undefined} />
      )}
      <Caveat text={reply?.info?.caveat || ANTONACCI_CAVEAT_FALLBACK} />

      {st.phase === 'loading' && <div data-testid="ant-loading" style={{ margin: '0.8rem 0' }}>Loading…</div>}
      {st.phase === 'off' && <div data-testid="ant-off" style={{ margin: '0.8rem 0' }}>{ANT_OFF_WORDS}</div>}
      {st.phase === 'error' && (
        <div role="alert" data-testid="ant-error" style={{ ...ANT_FIT, margin: '0.8rem 0', padding: '0.6rem 0.8rem', border: '1px solid rgba(239,68,68,0.4)', borderRadius: 8, color: 'var(--negative, #ef4444)' }}>
          {ANT_LOAD_ERROR}{st.reason ? ` (${st.reason})` : ''}{' '}
          <button type="button" onClick={st.reload}>Try again</button>
        </div>
      )}
      {reply && <Board reply={reply} />}
    </div>
  );
}

export default AntonacciTab;
