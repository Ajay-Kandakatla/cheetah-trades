/* Antonacci tab — the page at /sepa?view=antonacci (spec antonacci 2026-12-24 §3.1, WP-J). The switch button and the
 * route line are WP-K's; this file is the view only.
 *
 * Dashboard 2026-12-29 (spec antonacci-dash rev 2). Ajay: "Its hard to comprehend what to read and what to expect... no
 * color which is good which is bad." Same single reply, same rows, same rules; status first, then the list, then the evidence.
 *
 * Layout, top to bottom:
 *  1. Title, subtitle, the served header ("Research. Unmeasured. No proven edge."), as-of, basis and read time, and the
 *     paper caveat (the ETF version 7.7% a year against SPY 10.0%, p25): visible in every state, loading, error and off too.
 *     The short line stands only for the exact served text it shortens; the full text is in the info fold.
 *  2. Three status cards: absolute momentum, house market, candidates. Green only on a decided pass or a served card; a
 *     missing input is amber, never green. Then the colour key.
 *  3. With at least one served card: "Qualified swing candidates", 0 to 5 cards, never padded, above the Top 10. With none:
 *     ONE status line instead (`ant-empty`) that says why, and the Top 10 leads. Building, an old session, a failed list,
 *     missing inputs and a finished zero read differently (`antBoardState`), and what was not read is named (`antGaps`).
 *  4. "Top 10 to watch": the served watch-only list; a row opens its daily chart, read only then. A reply with no
 *     `top_watch` key (an older server) draws no section.
 *  5. "Needs a deal check (n)": VISIBLE and open whenever it has a name (his answer: unknown deal status belongs here,
 *     never on a card); gone when empty. Then "Blocked only by the market (n)", then the pool gate by gate, both closed.
 *  6. "Trending funds" (display only; no stock, card, gate or fold reads it), then "Leading industries".
 *  7. ⓘ: the served rules, paper scope, volume and Stockbee words, the full caveat.
 *  8. Last, closed: "n names checked for the cards (reference, A to Z)".
 * A failed load is an ERROR with a retry, never an empty board. No order, alert or size control anywhere.
 */
import type { ReactNode } from 'react';
import { AntonacciCard } from './AntonacciCard';
import { AntonacciFunds, LazyChart } from './AntonacciFunds';
import { AntonacciIndustries } from './AntonacciIndustries';
import { ANT_TONE_ICON, AntStatusCard, type AntStatusLine } from './AntonacciParts';
import { AntonacciTop10 } from './AntonacciTop10';
import { AntonacciUniverse } from './AntonacciUniverse';
import { SstSymbolLink } from './BrokenTrendSection';
import { useAntStock, useAntonacci } from '../hooks/useAntonacci';
import { SST_WARM_MAX_TRIES, SST_WARM_RETRY_MS } from '../hooks/useSepaShortTerm';
import {
  ANT_FIT, ANT_LOAD_ERROR, ANT_OFF_WORDS, ANT_STOCK_ERROR, ANT_WORDS, ANTONACCI_HEADER_FALLBACK,
  ANTONACCI_SUBTITLE, ANTONACCI_TITLE, antFunds, houseMarketLine, pct, px, spyBillLine, type AntFoldRow, type AntReply,
} from '../lib/antonacci';
import {
  ANT_STATE, antBoardState, antGaps, antWait, caveatLine, gapText, gateRows, houseTone, marketFoldTone, sameWords, spyBillTone,
  type AntBoardState, type AntGap, type AntTone,
} from '../lib/antonacciView';
import { etClock, hasTimePart } from '../lib/sepaAsOf';
import '../styles/antonacciPage.css';

const grid = { display: 'grid', gap: '0.5rem', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 26rem), 1fr))' } as const;
/** How long the page asks again by itself while the Short Term list is building: the hook's own two numbers. */
const AGAIN_MIN = Math.round((SST_WARM_RETRY_MS * SST_WARM_MAX_TRIES) / 60000);
const KEY: readonly [AntTone, string][] = [
  ['good', 'Green: qualified card, or a market check passed (not a signal)'],
  ['setup', 'Blue: setup ready, watch only'],
  ['warn', 'Amber: watch, or not known yet'],
  ['bad', 'Red: blocked or failed'],
  ['none', 'Grey: no data, or nothing found'],
];

/** A tone's mark before words that stay in ink: amber is too pale for text on the light page. */
function Flag({ tone, children }: { tone: AntTone; children: ReactNode }) {
  return <span className="ant-flag" data-ant-tone={tone} data-icon={ANT_TONE_ICON[tone]}>{children}</span>;
}

function FoldRow({ r, kind }: { r: AntFoldRow; kind: 'market' | 'deal' }) {
  const deal = r.deal?.text ?? 'deal not checked';
  return (
    <li data-testid={`ant-${kind}-${r.symbol}`} className="ant-fold-row" style={ANT_FIT}>
      <SstSymbolLink symbol={r.symbol} />
      <span className="mono"> · {r.rule ?? 'no setup'} · pivot {px(r.pivot)} · stop {px(r.stop)} · {r.state_if_clear === 'buy_ready' ? 'Buy-ready' : 'Ready'} if clear</span>
      {kind === 'market' && (r.blocked_by || []).length > 0 && <span> · stopped by: {(r.blocked_by || []).join('; ')}</span>}
      <span data-testid="ant-deal-text"> · {r.deal?.ok === true ? deal : <Flag tone="warn">{deal}</Flag>}</span>
    </li>
  );
}

/** Mounted only while its Top 10 row is open, so nothing is read before the tap. */
function StockChart({ symbol }: { symbol: string }) {
  return <LazyChart f={useAntStock(symbol, true)} id={`ant-stock-chart-${symbol}`} error={ANT_STOCK_ERROR} />;
}

const notRead = (gaps: readonly AntGap[]) => `Not read: ${gaps.map((g) => g.text).join('; ')}`;

function Status({ reply, state, gaps }: { reply: AntReply; state: AntBoardState; gaps: readonly AntGap[] }) {
  const spy = reply.reads.spy_vs_bill;
  const house = reply.reads.house_market;
  const spyTone = spyBillTone(spy);
  const houseT = houseTone(house);
  const n = reply.cards.length;
  const qualifiedN = Math.max(n, Number.isFinite(reply.qualified_n) ? Number(reply.qualified_n) : 0);
  const sstDay = reply.sst?.as_of;
  const pool = reply.universe.n;

  const spyLines: AntStatusLine[] = [{ text: `SPY 12-1 ${pct(spy.spy)} · bill ${pct(spy.bill)}` }];
  if (spyTone === 'warn') spyLines.push({ text: 'No card can qualify until this is known.' });
  if (spyTone === 'bad') spyLines.push({ text: 'No card can qualify while SPY is below the bill.' });
  const houseLines: AntStatusLine[] = [];
  if (houseT === 'warn') houseLines.push({ text: 'No card can qualify until this is read.' });
  if (houseT === 'bad') houseLines.push({ text: 'No card can qualify in a correction.' });
  const boardLines: AntStatusLine[] = [
    sstDay ? { text: `Short Term list as of ${sstDay}`, tone: reply.as_of && sstDay < reply.as_of ? 'warn' : undefined }
      : { text: 'Short Term list date: not served', tone: 'none' },
    Number.isFinite(pool) ? { text: `Pool: ${pool} stocks (its size, not progress)` } : { text: 'Pool size: not served', tone: 'none' },
    { text: 'Scan coverage: not served here', tone: 'none' },
  ];
  if (n > 0 && gaps.length > 0) boardLines.push({ text: notRead(gaps), tone: 'warn' });

  return (
    <div className="ant-status" data-testid="ant-status" role="group" aria-label="Status" style={ANT_FIT}>
      <AntStatusCard testid="ant-status-spy" tone={spyTone} title="Absolute momentum" sub="SPY vs T-bill"
                     value={spyBillLine(spy)} valueTestid="ant-read-spy" lines={spyLines} />
      <AntStatusCard testid="ant-status-house" tone={houseT} title="House market"
                     value={houseMarketLine(house)} valueTestid="ant-read-house" lines={houseLines} />
      <AntStatusCard testid="ant-status-board" tone={ANT_STATE[state].tone} title="Candidates"
                     value={state === 'qualified' ? `${qualifiedN} ${ANT_STATE.qualified.word}` : ANT_STATE[state].word}
                     valueTestid="ant-board-state" lines={boardLines} />
    </div>
  );
}

/** The one line that stands where the cards would be: what state the board is in, the served reason, what was not read. */
function EmptyLine({ reply, state, gaps, reload }: { reply: AntReply; state: AntBoardState; gaps: readonly AntGap[]; reload: () => void }) {
  const er = reply.empty_reason;
  const { tone, headline } = ANT_STATE[state];
  const waiting = antWait(state) !== undefined;
  const head = headline ?? er?.headline ?? 'No qualified setup.';
  const reason = er?.text || 'Reason not served';
  return (
    <div className="ant-empty" data-testid="ant-empty" data-ant-tone={tone} data-ant-state={state} role={waiting ? 'status' : undefined} style={ANT_FIT}>
      <b className="ant-empty-head" data-testid="ant-empty-head" data-icon={ANT_TONE_ICON[tone]}>{head}</b>
      {!sameWords(head, reason) && <>{' '}<span data-testid="ant-empty-reason">{reason}</span>{/[.!?]$/.test(reason) ? '' : '.'}</>}
      {gaps.length > 0 && <>{' '}<span data-testid="ant-empty-gaps">{notRead(gaps)}.</span></>}
      {state === 'building' && <>{' '}<span data-testid="ant-empty-again">This page asks again by itself for about {AGAIN_MIN} minutes. After that, tap Try again.</span></>}
      {waiting && <>{' '}<button type="button" className="ant-again" onClick={reload}>Try again</button></>}
    </div>
  );
}

function Board({ reply, reload }: { reply: AntReply; reload: () => void }) {
  const cards = reply.cards;
  const mkt = reply.folds.blocked_by_market;
  const deal = reply.folds.needs_deal_check;
  const conc = reply.concentration || {};
  const info = reply.info || {};
  const state = antBoardState(reply);
  const gaps = antGaps(reply);
  const gates = gateRows(reply, state);
  const marketTone = marketFoldTone(reply.reads);
  const mktTone = mkt.length > 0 ? marketTone : 'none';
  return (
    <>
      <Status reply={reply} state={state} gaps={gaps} />
      {cards.length === 0 && <EmptyLine reply={reply} state={state} gaps={gaps} reload={reload} />}
      <div className="ant-key" data-testid="ant-key" style={ANT_FIT}>
        {KEY.map(([tone, words], i) => (
          <span key={tone}>{i > 0 && ' · '}<span className="ant-key-word" data-ant-tone={tone} data-icon={ANT_TONE_ICON[tone]}>{words}</span></span>
        ))}
      </div>

      {cards.length > 0 && (
        <section data-testid="ant-cards" className="ant-block" style={ANT_FIT}>
          <h3 style={{ margin: '0 0 0.2rem', fontSize: '1rem' }}>{ANT_WORDS.cards} <span className="mono ant-count">({cards.length})</span></h3>
          {(conc.lines || []).map((l) => <div key={l} data-testid="ant-concentration" className="ant-line" style={ANT_FIT}>{l}</div>)}
          {conc.warning && <div data-testid="ant-concentration-warning" role="status" className="ant-line" style={ANT_FIT}><Flag tone="warn">{conc.warning}</Flag></div>}
          <div style={grid}>
            {cards.map((c) => (
              <div key={c.symbol} style={ANT_FIT}><AntonacciCard card={c} chart={reply.charts[c.symbol]} /></div>
            ))}
          </div>
          {(reply.not_shown_over_max ?? 0) > 0 && (
            <div className="ant-note" style={ANT_FIT}>{reply.not_shown_over_max} more qualified, not shown (five at most): see the A to Z list at the bottom.</div>
          )}
        </section>
      )}

      {reply.top_watch !== undefined && (
        <AntonacciTop10 top={reply.top_watch} onOpen={(s) => <StockChart symbol={s} />}
                        onRetry={reply.sst && reply.sst.state !== 'ready' ? reload : undefined}
                        wait={antWait(state)} gap={gapText(gaps, 'sst_bars')} />
      )}

      {deal.length > 0 && (
        <details open data-testid="ant-deal-fold" className="ant-tile ant-block" data-ant-tone="warn" style={ANT_FIT}>
          <summary className="ant-fold-head" data-icon={ANT_TONE_ICON.warn}>{ANT_WORDS.deal_fold} ({deal.length})</summary>
          <div className="ant-note" style={ANT_FIT}>{ANT_WORDS.deal_fold_line}</div>
          <ul className="ant-list" style={ANT_FIT}>{deal.map((r) => <FoldRow key={r.symbol} r={r} kind="deal" />)}</ul>
        </details>
      )}

      <details data-testid="ant-market-fold" className="ant-block" data-ant-tone={mktTone} style={ANT_FIT}>
        <summary className="ant-fold-head" data-icon={ANT_TONE_ICON[mktTone]}>{ANT_WORDS.market_fold} ({mkt.length})</summary>
        <ul className="ant-list" style={ANT_FIT}>{mkt.map((r) => <FoldRow key={r.symbol} r={r} kind="market" />)}</ul>
      </details>

      {gates.length > 0 && (
        <details data-testid="ant-gates" className="ant-block" style={ANT_FIT}>
          <summary className="ant-fold-head">Why: the pool, gate by gate</summary>
          <ul className="ant-list" style={ANT_FIT}>
            {gates.map((g) => (
              <li key={g.key} data-testid={`ant-gate-${g.key}`} className="ant-gate-row"><span>{g.label}</span>{' '}<b className="ant-num">{g.text}</b></li>
            ))}
          </ul>
        </details>
      )}

      <AntonacciFunds funds={antFunds(reply)} />

      <AntonacciIndustries rows={reply.industries} charts={reply.charts} qualifyingN={reply.industries_qualifying_n}
                           unverified={reply.industries_unverified_in_trend ?? []}
                           unverifiedN={reply.industries_unverified_in_trend_n} gap={gapText(gaps, 'funds')} />

      <details data-testid="ant-info" className="ant-block" style={ANT_FIT}>
        <summary className="ant-fold-head">{ANT_WORDS.info}</summary>
        <ul className="ant-info-list" style={ANT_FIT}>
          {['rules', 'paper_scope', 'caveat', 'volume', 'stockbee', 'industry_filter'].filter((k) => typeof info[k] === 'string').map((k) => (
            <li key={k} style={ANT_FIT}>{info[k]}</li>
          ))}
          {reply.basis_text && <li style={ANT_FIT}>Basis: {reply.basis_text}</li>}
          {reply.rules_version && <li className="mono" style={ANT_FIT}>{reply.rules_version}</li>}
        </ul>
      </details>

      <AntonacciUniverse universe={reply.universe} market={marketTone} />
    </>
  );
}

export function AntonacciTab() {
  const st = useAntonacci();
  const reply = st.phase === 'ready' ? st.reply : null;
  const readAt = hasTimePart(reply?.built_at) ? etClock(reply?.built_at) : null;
  return (
    <div className="ant-view" data-testid="ant-view" style={ANT_FIT}>
      <h2 style={{ margin: '0.2rem 0 0', fontSize: '1.2rem' }}>{ANTONACCI_TITLE}</h2>
      <div data-testid="ant-subtitle" className="ant-subtitle" style={ANT_FIT}>{ANTONACCI_SUBTITLE}</div>
      <div data-testid="ant-header" className="ant-badge" style={ANT_FIT}>{reply?.header ?? ANTONACCI_HEADER_FALLBACK}</div>
      {reply && (
        <div data-testid="ant-reads" className="mono ant-note" style={ANT_FIT}>
          {reply.as_of ? `As of ${reply.as_of}` : <Flag tone="warn">As of not known</Flag>}
          {' · '}{reply.basis === 'price' ? 'price return (no dividends)' : (reply.basis ?? 'basis n/a')}
          {readAt && ` · read ${readAt}`}
        </div>
      )}
      <div data-testid="ant-caveat" role="note" className="ant-caveat" style={ANT_FIT}>{caveatLine(reply?.info?.caveat)}</div>

      {st.phase === 'loading' && (
        <div data-testid="ant-loading" style={{ margin: '0.8rem 0' }}>
          Loading…
          <div className="ant-outlines" aria-hidden="true"><div className="ant-outline" /><div className="ant-outline" /><div className="ant-outline" /></div>
        </div>
      )}
      {st.phase === 'off' && <div data-testid="ant-off" style={{ margin: '0.8rem 0' }}>{ANT_OFF_WORDS}</div>}
      {st.phase === 'error' && (
        <div role="alert" data-testid="ant-error" style={{ ...ANT_FIT, margin: '0.8rem 0', padding: '0.6rem 0.8rem', border: '1px solid rgba(239,68,68,0.4)', borderRadius: 8, color: 'var(--negative, #ef4444)' }}>
          {ANT_LOAD_ERROR}{st.reason ? ` (${st.reason})` : ''}{' '}
          <button type="button" onClick={st.reload}>Try again</button>
        </div>
      )}
      {reply && <Board reply={reply} reload={st.reload} />}
    </div>
  );
}

export default AntonacciTab;
