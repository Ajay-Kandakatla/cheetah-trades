/* 🧱 OrderFlowTab — the 🧱 Order Flow tab on Chart Maps (2026-12-07, orderflow-tab spec rev 2 §3.4 / §3.5, WP-C rank-fe).
 *
 * Ajay 2026-12-07: "Research the best way others are using order flow and create a new tab for order flow for strategy
 * to pick stock give me the top list of 5 based on most monstrous order book.. Looks for other traders who use this
 * concept and how they use it and create the strategy".
 * His calls 2026-12-07: Q1 ONE rank, this tab only · Q2 build it (🔴 outside Gajjala, UNMEASURED) · Q3 untouched $ by
 * default (served, never typed here) with the % from mid always beside the $ · Q4 the 👀 Watch names only = the board's
 * served `symbols` (his own names, `GET /chart-maps/gajjala-watch/symbols`, capped by the board's `max_symbols` = GG_WATCH_N
 * 18), never the board's 🤖 / 🎯 / 📅 / ✅ / 🌆 seat rows (86 live on 12-07, over MAX_SYMBOLS_HARD 60) · Q6 (a) only the
 * depth slots his ⤢ books do not hold · Q7 sampled only while this tab is open · Q10 a row tap → 👀 Watch focus.
 *
 * Head: the UNMEASURED chip, the served FAKE banner when the feed is fake, "one pass ≈ N min · slots: S sampler / M
 * yours", the order selector (the SERVED `by_options`), the served state text, the served bait note when a shown row
 * was sampled outside the regular session (spec §3.2 default, his Q8), and the ⓘ fold (every served note + the §3.4
 * "How traders use it" lines). Body: the top rows of the LATEST completed pass (served), each with its untouched wall
 * (side · price · sh · $ · % from mid, always together), book $, signed imbalance, age and a 📖 yours tag; the rest in a
 * fold with their ages; the not-ranked names greyed. Served words only; never an empty table. Display only: no alert,
 * gate, push, size, lane or 🚩 column reads anything here. */
import { useState, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useCurrentUser } from '../hooks/useUser';
import { useDepthRank } from '../hooks/useDepthRank';
import { useGgwList } from '../lib/ggWatchList';
import {
  OF_HOW_TRADERS, OF_NOTE_KEYS, OF_UI, anyOutsideRth, fmtAge, fmtSignedPct, fmtUsd, ofFocusHref, passLine, splitTop,
  wallText, type DepthRank, type DepthRankRow,
} from '../lib/depthRank';
import '../styles/orderFlow.css';

function Row({ r, pos }: { r: DepthRankRow; pos: number | null }) {
  const nav = useNavigate();
  const href = ofFocusHref(r.symbol);
  const go = (e: MouseEvent<HTMLLIElement>) => {
    if ((e.target as HTMLElement | null)?.closest?.('a')) return;     // the symbol link navigates by itself
    nav(href);
  };
  const key = (e: KeyboardEvent<HTMLLIElement>) => { if (e.key === 'Enter') nav(href); };
  const age = r.session && r.session !== 'rth' ? `${fmtAge(r.age_s)} · ${r.session}` : fmtAge(r.age_s);
  return (
    <li className="of-row" data-testid="of-row" role="link" tabIndex={0} onClick={go} onKeyDown={key}>
      <span className="of-c of-rank" data-label={OF_UI.colRank}>{pos ?? r.rank ?? ''}</span>
      <span className="of-c of-sym" data-label={OF_UI.colSymbol}>
        <Link to={href} data-testid="of-sym">{r.symbol}</Link>
        {r.yours ? <span className="of-yours" data-testid="of-yours">{OF_UI.yours}</span> : null}
      </span>
      <span className="of-c of-wall" data-label={OF_UI.colWall} data-testid="of-wall">{wallText(r.wall)}</span>
      <span className="of-c of-book" data-label={OF_UI.colBook}>{fmtUsd(r.book_usd)}</span>
      <span className="of-c of-imb" data-label={OF_UI.colImb}>{fmtSignedPct(r.imbalance_pct)}</span>
      <span className="of-c of-age" data-label={OF_UI.colAge} data-testid="of-age">{age}</span>
    </li>
  );
}

function Head() {
  return (
    <li className="of-row of-headrow" aria-hidden="true">
      <span className="of-c">{OF_UI.colRank}</span><span className="of-c">{OF_UI.colSymbol}</span>
      <span className="of-c">{OF_UI.colWall}</span><span className="of-c">{OF_UI.colBook}</span>
      <span className="of-c">{OF_UI.colImb}</span><span className="of-c">{OF_UI.colAge}</span>
    </li>
  );
}

function Fold({ rank }: { rank: DepthRank | null }) {
  const notes = rank ? OF_NOTE_KEYS.map((k) => rank.notes[k]).filter((t): t is string => !!t) : [];
  return (
    <details className="of-fold" data-testid="of-fold">
      <summary>{OF_UI.foldSummary}</summary>
      {notes.map((t, i) => <p key={i} className="of-note">{t}</p>)}
      <p className="of-how-title">{OF_UI.howTitle}</p>
      <ol className="of-how">{OF_HOW_TRADERS.map((t, i) => <li key={i}>{t}</li>)}</ol>
    </details>
  );
}

export default function OrderFlowTab() {
  const { user, loading } = useCurrentUser();
  const owner = !loading && !!user?.is_primary_admin;
  const list = useGgwList();
  const symbols = owner && list.phase === 'ok' ? list.symbols : [];
  const [pick, setPick] = useState<string | null>(null);
  const { phase, rank } = useDepthRank(symbols, owner, pick);

  if (!loading && !owner) return null;                     // the page hides the tab too; the route answers 404
  const listReady = list.phase === 'ok' || list.phase === 'hidden';
  const split = rank ? splitTop(rank) : { top: [], rest: [] };
  const by = pick ?? rank?.by ?? '';

  let body: ReactNode = null;
  if (loading || !listReady) body = <p className="of-msg">{OF_UI.loading}</p>;
  else if (!symbols.length) body = <p className="of-msg" data-testid="of-empty-watch">{OF_UI.emptyWatch}</p>;
  else if (phase === 'forbidden') body = null;
  else if (!rank) body = <p className="of-msg">{phase === 'failed' ? OF_UI.failed : OF_UI.loading}</p>;
  else {
    body = (
      <>
        {split.top.length ? (
          <ol className="of-rows" data-testid="of-rows"><Head />
            {split.top.map((r, i) => <Row key={r.symbol} r={r} pos={i + 1} />)}
          </ol>
        ) : <p className="of-msg" data-testid="of-norows">{rank.text ?? OF_UI.noRows}</p>}
        {split.rest.length ? (
          <details className="of-rest" data-testid="of-rest">
            <summary>{OF_UI.restSummary(split.rest.length)}</summary>
            <ol className="of-rows">{split.rest.map((r) => <Row key={`rest-${r.symbol}-${r.pass_id ?? ''}`} r={r} pos={null} />)}</ol>
          </details>
        ) : null}
        {rank.not_ranked.length ? (
          <details className="of-notranked" data-testid="of-notranked">
            <summary>{OF_UI.notRankedSummary(rank.not_ranked.length)}</summary>
            <ul>{rank.not_ranked.map((n) => (
              <li key={n.symbol} className="of-grey">{n.symbol}{n.text ? ` — ${n.text}` : ''}</li>
            ))}</ul>
          </details>
        ) : null}
        {phase === 'failed' ? <p className="of-msg of-grey">{OF_UI.failed}</p> : null}
      </>
    );
  }

  return (
    <section className="of-tab" data-testid="of-tab">
      <div className="of-head">
        <span className="of-chip" data-testid="of-unmeasured">{OF_UI.unmeasured}</span>
        {rank?.fake ? <span className="of-fake" data-testid="of-fake">{rank.banner ?? OF_UI.fakeFallback}</span> : null}
        {rank ? <span className="of-pass" data-testid="of-pass">{passLine(rank)}</span> : null}
        {rank && rank.by_options.length ? (
          <label className="of-by">{OF_UI.byLabel}{' '}
            <select value={by} onChange={(e) => setPick(e.target.value)} data-testid="of-by">
              {rank.by_options.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
            </select>
          </label>
        ) : null}
      </div>
      {rank && rank.state !== 'ok' && rank.text && split.top.length ? (
        <p className="of-msg" data-testid="of-state">{rank.text}</p>
      ) : null}
      {rank && anyOutsideRth(rank) && rank.notes.bait ? (
        <p className="of-bait" data-testid="of-bait">{rank.notes.bait}</p>
      ) : null}
      <Fold rank={rank} />
      {body}
    </section>
  );
}
