/* 🧾 NewsOvernightTrack — the Track record fold inside the 🌙 Overnight news view (2026-12-20, spec §3.5).
 *
 * Ajay 2026-12-20: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and
 * also maintaing a track record... of if the reaction is actual winrate"
 *
 * A native <details>, CLOSED by default. Nothing is fetched on mount (the view's one-GET pin): the FIRST open makes
 * ONE GET of /chart-maps/news/overnight/track; re-opening does not re-fetch, 🔄 does. 404 → "Not available." (the
 * owner-only stealth gate). Every line is SERVED and printed verbatim; the table prints the cumulative blocks first
 * (scored before the open, then scored after the open, dimmed — never pooled), the price sub-rows only when both
 * buckets hold names, then the sessions in SERVED order. No interval text in any cell: the interval prints only inside
 * the served excess lines. An empty side prints a dash, never 0%. No trade, order, push or alert control.
 * 2026-12-20 (news-cron spec §3.9): when the served `links` record has a session row, the StockTwits-linked record
 * prints under the news feed's — its served heading and lines and a second table built by the same row components.
 * Display only. Not advice. */
import { useEffect, useRef, useState, type ReactNode, type SyntheticEvent } from 'react';
import { API } from '../lib/apiBase';
import { NO_UNAVAILABLE, noObj, noSafeUrl, noText } from '../lib/newsOvernight';
import {
  NTR_BLANK, NTR_PATH, NTR_TITLE, ntrBase, ntrBlocks, ntrCount, ntrLines, ntrLinks, ntrPct, ntrRate, ntrRows,
  ntrScoredWord, ntrSession, ntrStateWord,
} from '../lib/newsOvernightTrack';
import '../styles/newsOvernightTrack.css';

type Got =
  | { kind: 'ok'; data: Record<string, unknown> }
  | { kind: 'unavailable' }
  | { kind: 'error'; err: string };

type Obj = Record<string, unknown>;
type Side = 'bull' | 'bear';

/** The four cells of one side: names, win open→close, mean, win gap. `blank` forces NTR_BLANK in the rate cells. */
function SideCells({ side, s, names, gap, blank }: { side: Side; s: Obj; names: string; gap: boolean; blank: boolean }) {
  const win = blank ? NTR_BLANK : ntrRate(s.win_rate_pct, s.wins, s.final);
  const mean = blank ? NTR_BLANK : ntrPct(s.mean_pct);
  const gw = blank || !gap ? NTR_BLANK : ntrRate(s.gap_win_rate_pct, s.gap_wins, s.gap_final);
  return (
    <>
      <td className="ntr-num" data-testid={`ntr-c-${side}-names`}>{names}</td>
      <td className="ntr-num" data-testid={`ntr-c-${side}-win`}>{win}</td>
      <td className="ntr-num" data-testid={`ntr-c-${side}-mean`}>{mean}</td>
      <td className="ntr-num" data-testid={`ntr-c-${side}-gap`}>{gw}</td>
    </>
  );
}

function BlockRows({ block }: { block: Obj }) {
  const kind = noText(block.kind);
  const bull = noObj(block.bull);
  const bear = noObj(block.bear);
  const cls = ['ntr-cum', block.too_small === true ? 'ntr-cum--too-small' : '', kind === 'late' ? 'ntr-cum--late' : '']
    .filter(Boolean).join(' ');
  const price = noObj(block.price);
  const buckets = [noObj(price.le), noObj(price.gt)];
  const showPrice = buckets.every((b) => ntrCount(noObj(b.base).final) > 0);
  return (
    <>
      <tr className={cls} data-testid={`ntr-cum-${kind}`}>
        <th scope="row" className="ntr-first" data-testid="ntr-c-label">{noText(block.label)}</th>
        <SideCells side="bull" s={bull} names={String(ntrCount(bull.final))} gap blank={false} />
        <SideCells side="bear" s={bear} names={String(ntrCount(bear.final))} gap blank={false} />
        <td className="ntr-num" data-testid="ntr-c-base">{ntrBase(block.base)}</td>
        <td data-testid="ntr-c-state" />
      </tr>
      {showPrice ? buckets.map((b, i) => {
        const pb = noObj(b.bull);
        const pr = noObj(b.bear);
        return (
          <tr key={i} className={`ntr-sub${kind === 'late' ? ' ntr-cum--late' : ''}`} data-testid="ntr-price">
            <th scope="row" className="ntr-first" data-testid="ntr-c-label">{noText(b.label)}</th>
            <SideCells side="bull" s={pb} names={String(ntrCount(pb.final))} gap={false} blank={false} />
            <SideCells side="bear" s={pr} names={String(ntrCount(pr.final))} gap={false} blank={false} />
            <td className="ntr-num" data-testid="ntr-c-base">{ntrBase(b.base)}</td>
            <td data-testid="ntr-c-state" />
          </tr>
        );
      }) : null}
    </>
  );
}

function namesCell(s: Obj): string {
  const names = ntrCount(s.names);
  const final = ntrCount(s.final);
  return final !== names ? `${final} of ${names}` : String(names);
}

function SessionRow({ row, onStep }: { row: Obj; onStep: (session: string) => void }) {
  const session = ntrSession(row.session);
  const bull = noObj(row.bull);
  const bear = noObj(row.bear);
  const base = noObj(row.base);
  const blank = row.state === 'pending' || row.state === 'open';
  const pending = ntrCount(base.pending);
  const noBars = ntrCount(base.no_bars);
  const state = [
    ntrStateWord(row.state),
    ntrScoredWord(row.scored, base.final, base.live),
    pending > 0 ? `${pending} pending` : '',
    noBars > 0 ? `${noBars} no bars` : '',
  ].filter((t) => t !== '').join(' \u00b7 ');
  return (
    <tr className={`ntr-row${row.scored === 'after_open' ? ' ntr-row--late' : ''}`} data-testid="ntr-row">
      <th scope="row" className="ntr-first">
        {session ? (
          <button type="button" className="ntr-session" data-testid="ntr-session-btn" onClick={() => onStep(session)}>
            {session}
          </button>
        ) : null}
      </th>
      <SideCells side="bull" s={bull} names={namesCell(bull)} gap blank={blank} />
      <SideCells side="bear" s={bear} names={namesCell(bear)} gap blank={blank} />
      <td className="ntr-num" data-testid="ntr-c-base">{blank ? NTR_BLANK : ntrBase(base)}</td>
      <td data-testid="ntr-c-state">{state}</td>
    </tr>
  );
}

function Line({ text, testid }: { text: string; testid: string }) {
  return text ? <p className="nt-muted ntr-line" data-testid={testid}>{text}</p> : null;
}

/** The record table: cumulative blocks first, then the sessions in SERVED order. One component for both records (the
 *  news feed's and the StockTwits-linked one) so their rows are built the same way; nothing when both lists are empty. */
function RecordTable({ blocks, rows, onStep, scrollId, tableId }: {
  blocks: Obj[]; rows: Obj[]; onStep: (session: string) => void; scrollId: string; tableId: string;
}) {
  if (!blocks.length && !rows.length) return null;
  return (
    <div className="ntr-scroll" data-testid={scrollId}>
      <table className="ntr-table" data-testid={tableId}>
        <thead>
          <tr>
            <th scope="col" className="ntr-first">Session</th>
            <th scope="col">{'\u{1F7E2} names'}</th>
            <th scope="col">{'\u{1F7E2} win open\u2192close'}</th>
            <th scope="col">{'\u{1F7E2} mean'}</th>
            <th scope="col">{'\u{1F7E2} win gap'}</th>
            <th scope="col">{'\u{1F534} names'}</th>
            <th scope="col">{'\u{1F534} win open\u2192close'}</th>
            <th scope="col">{'\u{1F534} mean'}</th>
            <th scope="col">{'\u{1F534} win gap'}</th>
            <th scope="col">{'Base \u2191 / \u2193'}</th>
            <th scope="col">State</th>
          </tr>
        </thead>
        <tbody>
          {blocks.map((b, i) => <BlockRows key={`cum-${i}`} block={b} />)}
          {rows.map((r, i) => <SessionRow key={`row-${i}`} row={r} onStep={onStep} />)}
        </tbody>
      </table>
    </div>
  );
}

/** The StockTwits-linked record under the news feed's: served heading and lines, then its own table. Never pooled. */
function LinksRecord({ links, onStep }: { links: Obj; onStep: (session: string) => void }) {
  return (
    <section className="ntr-links" data-testid="ntr-links">
      <h4 className="nt-head ntr-links-head" data-testid="ntr-links-head">{noText(links.label)}</h4>
      <Line text={noText(links.apart_line)} testid="ntr-links-apart" />
      <Line text={noText(links.state_line)} testid="ntr-links-state-line" />
      <Line text={noText(links.late_line)} testid="ntr-links-late-line" />
      <Line text={noText(links.pending_line)} testid="ntr-links-pending-line" />
      <RecordTable blocks={ntrBlocks(links.cumulative)} rows={ntrRows(links.sessions)} onStep={onStep}
                   scrollId="ntr-links-scroll" tableId="ntr-links-table" />
    </section>
  );
}

function Body({ p, onStep }: { p: Obj; onStep: (session: string) => void }) {
  if (p.ok !== true) return <Line text={noText(p.reason)} testid="ntr-reason" />;
  const blocks = ntrBlocks(p.cumulative);
  const rows = ntrRows(p.sessions);
  const cost = noObj(p.cost);
  const citeUrl = noSafeUrl(cost.citation_url);
  const citeLabel = noText(cost.citation_label);
  const excess = blocks.flatMap((b) => ntrLines(b.excess_lines));
  const links = ntrLinks(p.links);
  return (
    <>
      <Line text={noText(p.state_line)} testid="ntr-state-line" />
      <Line text={noText(p.verdict_line)} testid="ntr-verdict-line" />
      <Line text={noText(p.late_line)} testid="ntr-late-line" />
      <Line text={noText(p.pending_line)} testid="ntr-pending-line" />
      <RecordTable blocks={blocks} rows={rows} onStep={onStep} scrollId="ntr-scroll" tableId="ntr-table" />
      {excess.map((t, i) => <p key={i} className="nt-muted ntr-line" data-testid="ntr-excess-line">{t}</p>)}
      <Line text={noText(cost.line)} testid="ntr-cost-line" />
      <Line text={noText(cost.paper_line)} testid="ntr-paper-line" />
      {citeUrl ? (
        <p className="nt-muted ntr-line">
          <a href={citeUrl} target="_blank" rel="noopener noreferrer" data-testid="ntr-citation">
            {citeLabel || citeUrl}
          </a>
        </p>
      ) : null}
      <Line text={noText(p.left_out_line)} testid="ntr-left-out" />
      <Line text={noText(p.note)} testid="ntr-note" />
      {links ? <LinksRecord links={links} onStep={onStep} /> : null}
    </>
  );
}

export default function NewsOvernightTrack({ onStep }: { onStep: (session: string) => void }) {
  const [got, setGot] = useState<Got | null>(null);
  const [opened, setOpened] = useState(false);
  const started = useRef(false);
  const seq = useRef(0);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  const load = () => {
    const my = ++seq.current;
    const ok = () => alive.current && my === seq.current;
    setGot(null);
    fetch(`${API}${NTR_PATH}`, { credentials: 'include', cache: 'no-store' })
      .then(async (r) => {
        if (r.status === 404) {
          if (ok()) setGot({ kind: 'unavailable' });
          return;
        }
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const d = await r.json();
        if (ok()) setGot({ kind: 'ok', data: noObj(d) });
      })
      .catch((e) => { if (ok()) setGot({ kind: 'error', err: noText(String(e?.message ?? e)) }); });
  };

  const onToggle = (e: SyntheticEvent<HTMLDetailsElement>) => {
    if (e.currentTarget.open && !started.current) {
      started.current = true;
      setOpened(true);
      load();
    }
  };

  const refresh = (
    <button type="button" className="nt-chip ntr-refresh" data-testid="ntr-refresh" title="Reload" aria-label="Reload"
            onClick={load}>
      {'\u{1F504}'}
    </button>
  );

  let body: ReactNode = null;
  if (opened) {
    if (got === null) body = <p className="nt-muted ntr-line" data-testid="ntr-loading">Loading…</p>;
    else if (got.kind === 'unavailable') body = <p className="nt-muted ntr-line" data-testid="ntr-unavailable">{NO_UNAVAILABLE}</p>;
    else if (got.kind === 'error') {
      body = (
        <>
          <div className="ntr-headrow">{refresh}</div>
          <p className="nt-error ntr-line" data-testid="ntr-error">Could not load the track record — {got.err}</p>
        </>
      );
    } else {
      body = (
        <>
          <div className="ntr-headrow">{refresh}</div>
          <Body p={got.data} onStep={onStep} />
        </>
      );
    }
  }

  return (
    <details className="ntr" data-testid="ntr" onToggle={onToggle}>
      <summary data-testid="ntr-summary">{NTR_TITLE}</summary>
      <div className="ntr-body" data-testid="ntr-body">{body}</div>
    </details>
  );
}
