/* Daily Shortlist, at the top of the 👀 Watch List (2026-12-30). Ajay: "Daily Shortlist at top of Common Watch, non-evicting: mirror
 * actual timestamped chat report, not latest scan or fabricated tickers, grouped Luk Watch/Buy/Short, Gajjala Watch/A+, Antonacci
 * strict vs legacy, Minervini Short Term, previous runners."
 *
 * The stored report as it was sent, in the order it was sent. Every group is always drawn: an empty one says "none". The server
 * cannot see a name left out or put in the wrong group, so "Report as sent" holds the full text to compare. Nothing here is
 * scanned, priced, ranked or added; no list, seat or alert is touched. Docs docs/common_watch/daily_shortlist_2026_12_30.md. */
import { useId, useState, type ReactNode } from 'react';
import { CwFoldBox } from './CommonWatchSource';
import { SymbolLink } from './SymbolLink';
import { TickerLink } from './TickerLink';
import { useDailyShortlist } from '../hooks/useDailyShortlist';
import { WATCH_LIST_LABEL } from '../lib/cardLinks';
import { CW_WORDS } from '../lib/commonWatch';
import {
  DS_FAILED, DS_TITLE, dsSplit, dsSymbols, readDsOpen, saveDsOpen, type DsGroup, type DsReport, type DsRow, type DsShown, type DsWords,
} from '../lib/dailyShortlist';
import { isTickerSymbol } from '../lib/tickerSymbol';
import '../styles/dailyShortlist.css';

/** Words of the report, unchanged; a ticker the report has as a row is a link. */
function Said({ text, symbols }: { text: string; symbols: string[] }) {
  return (
    <>
      {dsSplit(text, symbols).map((p, i) => (
        p.symbol ? <SymbolLink key={i} symbol={p.symbol} fromLabel={WATCH_LIST_LABEL} tap /> : <span key={i}>{p.text}</span>
      ))}
    </>
  );
}

function Row({ r, group, words, symbols }: { r: DsRow; group: string; words: DsWords; symbols: string[] }) {
  return (
    <li className="ds-row" data-testid={`ds-row-${group}-${r.symbol}`}>
      <b><SymbolLink symbol={r.symbol} fromLabel={WATCH_LIST_LABEL} tap /></b>
      {r.words != null ? <span data-f="words"><Said text={r.words} symbols={symbols} /></span> : null}
      {(['trigger', 'stop', 'target'] as const).map((k) => (
        r[k] != null ? <span key={k} className="ds-level" data-f={k}>{words[k]} {r[k]}</span> : null
      ))}
      {isTickerSymbol(r.symbol) ? (
        <TickerLink ticker={r.symbol} tab="chart" showWatchlist={false} fromLabel={WATCH_LIST_LABEL} className="cw-btn ds-chart" ariaLabel={`${r.symbol} chart`}>
          {words.chart}
        </TickerLink>
      ) : null}
    </li>
  );
}

function Group({ g, words, symbols }: { g: DsGroup; words: DsWords; symbols: string[] }) {
  return (
    <div className="ds-group" data-testid={`ds-group-${g.key}`}>
      <div className="ds-group-head">
        {g.label != null ? <h5>{g.label}</h5> : null}
        {g.note != null ? <span data-f="note"><Said text={g.note} symbols={symbols} /></span> : null}
        {g.source != null ? <span className="cw-meta" data-f="source">{g.source}</span> : null}
        {g.as_of != null ? <span className="cw-meta" data-f="as_of">{words.as_of} {g.as_of}</span> : null}
        {g.rows.length ? null : <span data-f="none">{words.none}</span>}
        {g.stated ? null : <span className="cw-muted" data-f="not_stated">{words.not_stated}</span>}
      </div>
      {g.rows.length ? (
        <ul className="ds-rows">
          {g.rows.map((r, i) => <Row key={`${r.symbol}-${i}`} r={r} group={g.key} words={words} symbols={symbols} />)}
        </ul>
      ) : null}
    </div>
  );
}

function Report({ r, words }: { r: DsReport; words: DsWords }) {
  const symbols = dsSymbols(r);
  return (
    <>
      <div className="ds-sections">
        {r.sections.map((s) => (
          <section key={s.key} className="ds-part" aria-label={s.title}>
            <h4>{s.title}</h4>
            {s.groups.map((g) => <Group key={g.key} g={g} words={words} symbols={symbols} />)}
          </section>
        ))}
      </div>
      <CwFoldBox key={r.id} title={words.raw} testid="ds-raw">
        {() => <div className="ds-text"><Said text={r.raw_text} symbols={symbols} /></div>}
      </CwFoldBox>
    </>
  );
}

function History({ d, pick }: { d: DsShown; pick: (id: string | null) => void }) {
  return (
    <CwFoldBox title={d.words.history} count={d.history_total} testid="ds-history">
      {() => (
        <>
          <ul className="ds-past">
            {d.history.map((h) => (
              <li key={h.id}>
                <button type="button" className="cw-btn" aria-pressed={h.id === d.report?.id} onClick={() => pick(h.id)}>{h.when} · {h.source}</button>
              </li>
            ))}
          </ul>
          {d.history.length < d.history_total ? <p className="cw-muted">{d.history.length} of {d.history_total} shown.</p> : null}
        </>
      )}
    </CwFoldBox>
  );
}

export function DailyShortlist({ startClosed = false }: { startClosed?: boolean }): JSX.Element | null {
  const { phase, data: d, pick } = useDailyShortlist();
  const [open, setOpen] = useState(() => !startClosed && readDsOpen());
  const id = useId();
  if (phase === 'hidden') return null;
  const toggle = () => { setOpen(!open); saveDsOpen(!open); };
  const r = d?.report ?? null;
  const line = (kids: ReactNode, warn = false) => <p className={warn ? 'cw-warn' : 'cw-meta'}>{kids}</p>;
  return (
    <section className="ds" aria-label={d?.title ?? DS_TITLE} data-testid="ds-section">
      <header className="ds-head">
        <h3>
          <button type="button" className="ds-toggle" aria-expanded={open} aria-controls={id} data-testid="ds-toggle" onClick={toggle}>
            <span aria-hidden>{open ? '▾' : '▸'} </span>{d?.title ?? DS_TITLE}
          </button>
        </h3>
        {r ? <span className="cw-meta" data-testid="ds-when">{r.when} · {r.source}</span> : null}
        {r?.day_text ? <span className="cw-warn" data-testid="ds-day">{r.day_text}</span> : null}
      </header>
      {r && d ? (
        <p className="cw-meta" data-testid="ds-fresh">
          <span>{r.data_as_of == null ? d.words.data_time_missing : `${d.words.data_time} ${r.data_as_of}`}</span> · <span>{d.words.received} {r.received}</span>
        </p>
      ) : null}
      {phase === 'loading' ? line(CW_WORDS.loading) : null}
      {phase === 'failed' ? line(d ? CW_WORDS.failedPoll : DS_FAILED, true) : null}
      {d?.text ? line(d.text) : null}
      <div id={id} className="ds-body" hidden={!open}>
        {open && d ? (
          <>
            {r ? <Report r={r} words={d.words} /> : null}
            {(r && !r.is_latest) || d.state === 'not_found' ? (
              <button type="button" className="cw-btn ds-latest" onClick={() => pick(null)}>{d.words.latest}</button>
            ) : null}
            {d.history_total ? <History d={d} pick={pick} /> : null}
            <p className="cw-muted" data-testid="ds-info">{d.words.info}</p>
          </>
        ) : null}
      </div>
    </section>
  );
}
