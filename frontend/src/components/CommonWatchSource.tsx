/* 👀 Common Watch: one strategy's section (2026-12-26, common_watch build contract §6; expandable since layout L3). The header
 * is the button and always prints the status, the trade date of the data, when it was read, what was checked and the counts.
 * Its top pick sits beside the button, open or closed, because the ticker is a link to its SEPA page.
 * The body is mounted only while it is open, so a closed strategy asks for no chart. "No qualified setup" is printed only for
 * a source that was really read: no data, still building, not running, stale or failed prints its own served words. */
import { useId, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { CommonWatchCard, CommonWatchRow } from './CommonWatchCard';
import { LukTierBoxes } from './LukTierBoxes';
import { SymbolLink } from './SymbolLink';
import { WATCH_LIST_LABEL } from '../lib/cardLinks';
import {
  CW_STATUS_WORDS, CW_WORDS, cwArrow, cwCardId, cwCounts, cwDay, cwPx, cwSlot, cwWasRead, cwWhen, type CwHistory, type CwSource,
  type CwView,
} from '../lib/commonWatch';

/** A closed fold; its rows are drawn only once it is opened. */
export function CwFoldBox({ title, count, testid, children }: { title: string; count?: number; testid: string; children: () => ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className="cw-fold" data-testid={testid}>
      <button type="button" className="cw-fold-head" aria-expanded={open} aria-controls={id} onClick={() => setOpen((o) => !o)}>
        <span aria-hidden>{open ? '▾' : '▸'}</span> {title}{count != null ? ` (${count})` : ''}
      </button>
      <div id={id} hidden={!open}>{open ? children() : null}</div>
    </div>
  );
}

const Cut = ({ shown, total }: { shown: number; total: number }) => (
  shown < total ? <p className="cw-muted">{shown} of {total} shown. The rest are on its tab.</p> : null
);

/** Rows of a session that is over: plain text, no state colour, no chart. */
function History({ h, source }: { h: CwHistory; source: string }) {
  return (
    <CwFoldBox title={h.title} count={h.total} testid={`cw-history-${source}`}>
      {() => (
        <>
          <ul className="cw-rows">
            {h.rows.map((r, i) => (
              <li key={`${r.symbol}-${i}`} className="cw-row cw-row-line cw-muted">
                <b><SymbolLink symbol={r.symbol} fromLabel={WATCH_LIST_LABEL} tap /></b> <span role="img" aria-label={r.side}>{cwArrow(r.side)}</span>
                {r.setup_words ? <span>{r.setup_words}</span> : null}
                <span>{r.label}</span>
                <span className="mono">trigger {cwPx(r.trigger)} · stop {cwPx(r.stop)}</span>
                {r.at ? <span>{cwWhen(r.at)}</span> : null}
              </li>
            ))}
          </ul>
          <Cut shown={h.rows.length} total={h.total} />
        </>
      )}
    </CwFoldBox>
  );
}

/** What an open section holds: up to five cards or rows, the rest on its tab, the closed folds and the closed history. */
function Body({ s, view, focusId }: { s: CwSource; view: CwView; focusId: string | null }) {
  const more = s.list_total - s.cards.length;
  const empty = !s.cards.length && cwWasRead(s.status) ? s.empty_text : null;
  const nothing = !empty && !s.cards.length && !s.folds.length && !s.history;
  return (
    <>
      {s.key === 'luk' ? <LukTierBoxes fromLabel={WATCH_LIST_LABEL} /> : null}
      {empty ? <p className="cw-muted" data-testid={`cw-empty-${s.key}`}>{empty}</p> : null}
      {nothing ? <p className="cw-muted">{s.status_text ?? CW_STATUS_WORDS[s.status]}</p> : null}
      {s.cards.length ? (
        view === 'rows' ? (
          <ul className="cw-rows">
            {s.cards.map((r) => {
              const id = cwCardId(s.key, r.symbol);
              return <CommonWatchRow key={r.setup_key} row={r} source={s.key} sourceName={s.name} id={id} focused={focusId === id} rich />;
            })}
          </ul>
        ) : (
          <div className="cw-grid">
            {s.cards.map((r) => (
              <CommonWatchCard key={r.setup_key} row={r} source={s.key} sourceName={s.name} focused={focusId === cwCardId(s.key, r.symbol)} />
            ))}
          </div>
        )
      ) : null}
      {s.playbook === 'long_term' ? s.notes.map((note, i) => <p key={i} className="cw-muted">{note}</p>) : null}
      {more > 0 && s.tab ? <p><Link className="cw-link" to={s.tab.to}>+{more} more on its tab</Link></p> : null}
      {s.folds.map((f) => (
        <CwFoldBox key={f.key} title={f.title} count={f.total} testid={`cw-fold-${s.key}-${f.key}`}>
          {() => (
            <>
              <ul className="cw-rows">
                {f.rows.map((r, i) => <CommonWatchRow key={`${r.setup_key}-${i}`} row={r} source={s.key} />)}
              </ul>
              <Cut shown={f.rows.length} total={f.total} />
            </>
          )}
        </CwFoldBox>
      ))}
      {s.history ? <History h={s.history} source={s.key} /> : null}
    </>
  );
}

export function CommonWatchSource({ s, view, focusId, open, onToggle }: {
  s: CwSource; view: CwView; focusId: string | null; open: boolean; onToggle: () => void;
}) {
  const id = useId();
  const word = CW_STATUS_WORDS[s.status];
  /* the served sentence usually starts with the status word: then it is printed once */
  const said = s.status_text?.toLowerCase().startsWith(word) ? s.status_text : null;
  const read = cwWhen(s.read_at);
  /* a source nobody read says so once, in its own words */
  const when = read ? `read ${read}` : s.coverage?.startsWith('not read') ? null : 'not read';
  const counts = cwCounts(s);
  const top = cwSlot(s).row;
  return (
    <section className="cw-source" data-testid={`cw-source-${s.key}`} data-status={s.status} aria-label={s.name}>
      <header className="cw-source-top">
        <h3>
          <button type="button" className="cw-source-head" aria-expanded={open} aria-controls={`${id}-body`} aria-labelledby={`${id}-name`}
                  aria-describedby={top ? `${id}-pick ${id}-facts` : `${id}-facts`} data-testid={`cw-toggle-${s.key}`} onClick={onToggle}>
            <span className="cw-source-name" id={`${id}-name`}><span aria-hidden>{open ? '▾' : '▸'} </span>{s.name}</span>
            <span className="cw-facts" id={`${id}-facts`}>
              <span className="cw-status" data-status={s.status}>{said ?? word}</span>
              {!said && s.status_text ? <span className="cw-meta">{s.status_text}</span> : null}
              {counts ? <span className="cw-counts" data-testid={`cw-counts-${s.key}`}>{counts}</span> : null}
              <span className="cw-meta" data-testid={`cw-meta-${s.key}`}>
                {[`${s.playbook === 'long_term' ? 'Source date' : 'Trade date'} ${cwDay(s.trade_date) ?? 'none'}`, when, s.coverage].filter(Boolean).join(' · ')}
              </span>
            </span>
          </button>
        </h3>
        {top ? (
          <span id={`${id}-pick`} className="cw-state cw-source-pick" data-state={top.state} data-testid={`cw-pick-${s.key}`}>
            {CW_WORDS.topPick} <SymbolLink symbol={top.symbol} fromLabel={WATCH_LIST_LABEL} tap />
          </span>
        ) : null}
        {s.tab ? <Link className="cw-link" to={s.tab.to}>{s.tab.label}</Link> : null}
      </header>
      <div id={`${id}-body`} className="cw-body" hidden={!open}>{open ? <Body s={s} view={view} focusId={focusId} /> : null}</div>
    </section>
  );
}
