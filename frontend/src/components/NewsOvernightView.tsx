/* 🌙 NewsOvernightView — the Overnight news view inside the 📰 News tab (2026-12-20, spec §3.5).
 *
 * Ajay 2026-12-20: "I need you to look in to Alejandro lopez lira research he is a Finance Phd from Floria and writted
 * new around over night new and reaction.. I need you to tell me bullish and bearish news related workflow on how other
 * are using it and create a tab for me or add it to the existing news tab and share me the link"
 *
 * ONE fetch: GET /chart-maps/news/overnight (+ ?session= when the address carries one), on mount, on a session step and
 * on 🔄. A late answer for another session is dropped. 404 → "Not available." (the owner-only stealth gate).
 * The server labels, scores, orders and settles; this view prints the two columns in SERVED order (never re-sorts),
 * each row a button that opens its headlines. Every served value reaches the DOM through a no* helper, so an object,
 * a list or a boolean never renders raw. Symbols are plain text: no house chip, no lane link, no trade or push control.
 * The ⓘ fold (closed by default) holds the method lines, the prompt, the citation, the counts and the last run.
 * 2026-12-20 (news-cron spec §3.9): a StockTwits-linked headline carries the served mark after its publisher; the fold
 * also prints the served link line, the excluded line and a closed "Not labelled" list (opinion pages and listed
 * outlets — plain links, never a label). Nothing new outside the fold.
 * UNMEASURED, display only. Gates nothing, pushes nothing, sizes nothing. Not advice. */
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { API } from '../lib/apiBase';
import { GgFoldBody, GgFoldToggle } from './GgFold';
import NewsOvernightTrack from './NewsOvernightTrack';
import {
  NO_COL_BEAR, NO_COL_BULL, NO_FOLD_KEY, NO_PATH, NO_SESSION_PARAM, NO_UNAVAILABLE,
  noBadge, noCount, noEtTime, noFeedMark, noFilterLine, noFmtScore, noHeadlines, noLabelTone, noLinkLine, noObj,
  noReaction, noRows, noSafeUrl, noSessionParams, noText, noUnlabelled,
  type NoPayload, type NoPlain, type NoRow,
} from '../lib/newsOvernight';
import '../styles/newsOvernight.css';

type Got =
  | { key: string; kind: 'ok'; data: NoPayload }
  | { key: string; kind: 'unavailable' }
  | { key: string; kind: 'error'; err: string };

function scoreTone(v: unknown): string {
  return typeof v === 'number' && Number.isFinite(v) && v !== 0 ? (v > 0 ? ' no-score--pos' : ' no-score--neg') : '';
}

function Row({ row, side, i }: { row: NoRow; side: 'bull' | 'bear'; i: number }) {
  const [open, setOpen] = useState(false);
  const sym = noText(row.symbol);
  const name = noText(row.name);
  const r = noReaction(row);
  const heads = noHeadlines(row.headlines);
  const id = `no-heads-${side}-${i}`;
  return (
    <li className="no-row" data-testid={`no-row-${side}`}>
      <button type="button" className="no-row-btn" aria-expanded={open} aria-controls={id}
              data-testid={`no-row-btn-${side}-${i}`} onClick={() => setOpen((o) => !o)}>
        <span className="no-sym" data-testid="no-sym">{sym}</span>
        {name && name !== sym ? <span className="no-name">{name}</span> : null}
        <span className={'no-score' + scoreTone(row.score)} data-testid="no-score">{noFmtScore(row.score)}</span>
        <span className="no-n" data-testid="no-n">n {noCount(row.n)}</span>
        <span className="no-rx" data-testid="no-gap">gap {r.gap}</span>
        <span className="no-rx" data-testid="no-oc">open→close {r.oc}</span>
      </button>
      {open ? (
        <ul className="no-heads" id={id} data-testid="no-heads">
          {heads.map((h, j) => {
            const url = noSafeUrl(h.url);
            const title = noText(h.title);
            const label = noText(h.label);
            const mark = noFeedMark(h.feed);
            return (
              <li key={j} className="no-head-line" data-testid="no-headline">
                <span className="no-time">{noEtTime(h.published_iso)}</span>
                {' · '}
                <span className="no-pub">{noText(h.publisher)}</span>
                {mark ? <>{' '}<span className="nt-muted no-feed" data-testid="no-feed">{mark}</span></> : null}
                {' · '}
                {url ? (
                  <a className="no-title" href={url} target="_blank" rel="noopener noreferrer"
                     data-testid="no-headline-link">{title}</a>
                ) : (
                  <span className="no-title" data-testid="no-headline-text">{title}</span>
                )}
                {' · '}
                <span className={`no-label no-label--${noLabelTone(h.label)}`} data-testid="no-label">{label}</span>
              </li>
            );
          })}
        </ul>
      ) : null}
    </li>
  );
}

function Column({ side, title, rows }: { side: 'bull' | 'bear'; title: string; rows: NoRow[] }) {
  return (
    <section className="no-col" data-testid={`no-col-${side}`}>
      <h3 className={`nt-head no-col-head no-col-head--${side}`} data-testid={`no-col-head-${side}`}>
        {title} ({rows.length})
      </h3>
      {rows.length ? (
        <ul className="no-rows">
          {rows.map((row, i) => <Row key={`${noText(row.symbol)}-${i}`} row={row} side={side} i={i} />)}
        </ul>
      ) : (
        <p className="nt-muted" data-testid={`no-none-${side}`}>none</p>
      )}
    </section>
  );
}

/** The unlabelled list (opinion pages, listed outlets): a CLOSED <details>, the served note first, then one line per
 *  served row — time · publisher · symbol · title · the served why_label. No label element on these lines. */
function Unlabelled({ p }: { p: NoPayload }) {
  const count = noCount(p.unlabelled_count);
  if (count <= 0 || !Array.isArray(p.unlabelled)) return null;
  const rows = noUnlabelled(p.unlabelled);
  const note = noText(p.unlabelled_note);
  return (
    <details className="no-unlabelled" data-testid="no-unlabelled">
      <summary className="nt-muted no-line" data-testid="no-unlabelled-summary">{`Not labelled · ${count}`}</summary>
      {note ? <p className="nt-muted no-line" data-testid="no-unlabelled-note">{note}</p> : null}
      <ul className="no-heads">
        {rows.map((r: NoPlain, i) => {
          const url = noSafeUrl(r.url);
          const title = noText(r.title);
          return (
            <li key={i} className="no-head-line" data-testid="no-unlabelled-row">
              <span className="no-time">{noEtTime(r.published_iso)}</span>
              {' · '}
              <span className="no-pub">{noText(r.publisher)}</span>
              {' · '}
              <span className="no-sym" data-testid="no-unlabelled-sym">{noText(r.symbol)}</span>
              {' · '}
              {url ? (
                <a className="no-title" href={url} target="_blank" rel="noopener noreferrer"
                   data-testid="no-unlabelled-link">{title}</a>
              ) : (
                <span className="no-title" data-testid="no-unlabelled-text">{title}</span>
              )}
              {' · '}
              <span className="nt-muted" data-testid="no-unlabelled-why">{noText(r.why_label)}</span>
            </li>
          );
        })}
      </ul>
    </details>
  );
}

function Fold({ p }: { p: NoPayload }) {
  const info = noObj(p.info);
  const lines = Array.isArray(info.lines) ? info.lines.map(noText).filter((t) => t !== '') : [];
  const prompt = noText(info.prompt);
  const citeUrl = noSafeUrl(info.citation_url);
  const citeLabel = noText(info.citation_label);
  const filterLine = noFilterLine(p.filter_counts);
  const linkLine = noLinkLine(p.link_counts);
  const excludedLine = typeof p.excluded_line === 'string' ? noText(p.excluded_line) : '';
  const unscored = noText(p.unscored) !== '' ? ` · Unscored: ${noCount(p.unscored)}` : '';
  const lr = noObj(p.last_run);
  const stopped = noText(lr.stopped);
  const ended = noEtTime(lr.ended_at_iso);
  const failKind = noText(lr.fail_kind);
  const model = noText(p.model);
  const pv = noText(p.prompt_version);
  const note = noText(p.note);
  return (
    <GgFoldBody k={NO_FOLD_KEY} id="no-fold-body" testid="no-fold-body">
      <div className="no-fold">
        {lines.map((t, i) => <p key={i} className="nt-muted no-line" data-testid="no-info-line">{t}</p>)}
        {prompt ? <pre className="no-prompt" data-testid="no-prompt">{prompt}</pre> : null}
        {citeUrl ? (
          <p className="nt-muted no-line">
            <a href={citeUrl} target="_blank" rel="noopener noreferrer" data-testid="no-citation">
              {citeLabel || citeUrl}
            </a>
          </p>
        ) : null}
        <p className="nt-muted no-line" data-testid="no-counts">
          {`No read: ${noCount(p.no_read_count)} names · Refused: ${noCount(p.refused_count)} headlines · `
            + `Scored: ${noCount(p.scored)}${unscored}`}
        </p>
        {filterLine ? <p className="nt-muted no-line" data-testid="no-filter-line">{filterLine}</p> : null}
        {linkLine ? <p className="nt-muted no-line" data-testid="no-link-line">{linkLine}</p> : null}
        {excludedLine ? <p className="nt-muted no-line" data-testid="no-excluded-line">{excludedLine}</p> : null}
        <Unlabelled p={p} />
        {stopped ? (
          <p className="nt-muted no-line" data-testid="no-last-run">
            {`Last run: ${stopped}${ended ? ` · ${ended}` : ''}${failKind ? ` · ${failKind}` : ''}`}
          </p>
        ) : null}
        {model || pv ? (
          <p className="nt-muted no-line" data-testid="no-model">
            {[model ? `Model ${model}` : '', pv ? `prompt ${pv}` : ''].filter(Boolean).join(' · ')}
          </p>
        ) : null}
        {note ? <p className="nt-muted no-line" data-testid="no-note">{note}</p> : null}
      </div>
    </GgFoldBody>
  );
}

export default function NewsOvernightView() {
  const [params, setParams] = useSearchParams();
  const [tick, setTick] = useState(0);
  const [got, setGot] = useState<Got | null>(null);
  const raw = params.get(NO_SESSION_PARAM);
  const session = typeof raw === 'string' && raw.trim() !== '' ? raw.trim() : null;
  const key = `${session ?? ''}#${tick}`;

  useEffect(() => {
    let alive = true;
    const url = `${API}${NO_PATH}` + (session ? `?${NO_SESSION_PARAM}=${encodeURIComponent(session)}` : '');
    fetch(url, { credentials: 'include', cache: 'no-store' })
      .then(async (r) => {
        if (r.status === 404) {
          if (alive) setGot({ key, kind: 'unavailable' });
          return;
        }
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const d = await r.json();
        if (alive) setGot({ key, kind: 'ok', data: noObj(d) as NoPayload });
      })
      .catch((e) => { if (alive) setGot({ key, kind: 'error', err: noText(String(e?.message ?? e)) }); });
    return () => { alive = false; };
  }, [key, session]);

  const shown = got && got.key === key ? got : null;
  const refresh = (
    <button type="button" className="nt-chip no-refresh" data-testid="no-refresh" title="Reload" aria-label="Reload"
            onClick={() => setTick((n) => n + 1)}>
      {'\u{1F504}'}
    </button>
  );

  if (shown === null) {
    return (
      <div className="no-view" data-testid="news-overnight-view">
        <p className="nt-muted" data-testid="no-loading">Loading…</p>
      </div>
    );
  }
  if (shown.kind === 'unavailable') {
    return (
      <div className="no-view" data-testid="news-overnight-view">
        <p className="nt-muted" data-testid="no-unavailable">{NO_UNAVAILABLE}</p>
      </div>
    );
  }
  if (shown.kind === 'error') {
    return (
      <div className="no-view" data-testid="news-overnight-view">
        <div className="no-headrow">{refresh}</div>
        <p className="nt-error" data-testid="no-error">Could not load the overnight news — {shown.err}</p>
      </div>
    );
  }

  const p = shown.data;
  const prev = noText(p.prev_session);
  const next = noText(p.next_session);
  const step = (s: string) => setParams((cur) => noSessionParams(cur, s), { replace: true });
  const verdictLine = noText(noObj(p.verdict).line);
  const stateLine = noText(p.state_line);
  const reason = p.ok === false ? noText(p.reason) : '';
  const asOf = noEtTime(p.as_of_scored_iso);
  const head = [noText(p.session), noText(p.window_label), asOf ? `as of ${asOf}` : ''].filter((t) => t !== '');
  return (
    <div className="no-view" data-testid="news-overnight-view">
      <div className="no-headrow" data-testid="no-headrow">
        <span className="no-head-text" data-testid="no-head-text">{head.join(' · ')}</span>
        <span className="no-badge" data-testid="no-badge">{noBadge(p)}</span>
        {prev ? (
          <button type="button" className="nt-chip no-step" data-testid="no-prev" title={prev} aria-label={prev}
                  onClick={() => step(prev)}>‹</button>
        ) : null}
        {next ? (
          <button type="button" className="nt-chip no-step" data-testid="no-next" title={next} aria-label={next}
                  onClick={() => step(next)}>›</button>
        ) : null}
        {refresh}
        <GgFoldToggle k={NO_FOLD_KEY} testid="no-fold-toggle" controls="no-fold-body" />
      </div>
      {reason ? <p className="nt-reason" data-testid="no-reason">{reason}</p> : null}
      {verdictLine ? <p className="nt-muted no-line" data-testid="no-verdict">{verdictLine}</p> : null}
      {stateLine ? <p className="nt-muted no-line" data-testid="no-state">{stateLine}</p> : null}
      <Fold p={p} />
      <NewsOvernightTrack onStep={step} />
      <div className="no-cols" data-testid="no-cols">
        <Column side="bull" title={NO_COL_BULL} rows={noRows(p.bullish)} />
        <Column side="bear" title={NO_COL_BEAR} rows={noRows(p.bearish)} />
      </div>
    </div>
  );
}
