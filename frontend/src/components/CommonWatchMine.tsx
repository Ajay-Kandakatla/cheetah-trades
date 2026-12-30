/* 👀 Watch List: "Ajay's Watch List", the first section (2026-12-29, watch_mine spec §3.3).
 *
 * Ajay 2026-12-29: "When I am adding this to Watch now where are they going? I need to have a Ajays watch list with removable
 * button when I do the watch plus button please.."
 *
 * The header is drawn at once; the rows come once, when both reads have settled, so nothing under his finger moves. ✕ takes
 * the name off his list and nothing else (removeMineOnly; the ➖ on a card is the older action and also tells the scanner). The
 * row stays until the server's answer takes the name off, and a failure is said on the row. The chart is handed in by the page
 * and asked for only after a tap. The ticker, Chart and ✕ are three separate controls. The title, the ✕ title and the two lines
 * in CW_MINE_WORDS are typed; every other word is served. Display only. */
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { CwFoldBox } from './CommonWatchSource';
import { GgWatchButton } from './GgWatchButton';
import { SymbolLink } from './SymbolLink';
import { useCwMine } from '../hooks/useCwMine';
import { WATCH_LIST_LABEL } from '../lib/cardLinks';
import { cwWhen } from '../lib/commonWatch';
import {
  CW_MINE_REMOVE_TITLE, CW_MINE_TITLE, CW_MINE_WORDS, CW_PLUS_ON, readCwMineOpen, saveCwMineOpen, type CwMineRow,
} from '../lib/cwMine';
import { ggwTitle, removeMineOnly } from '../lib/ggWatchList';
import '../styles/commonWatchMine.css';

/** ➕ / ➖ for any card or row of this page: the same button every Chart Maps card has. */
export function CwPlus({ symbol }: { symbol: string }): JSX.Element | null {
  return CW_PLUS_ON ? <GgWatchButton symbol={symbol} /> : null;
}

function Row({ row, tick, busy, chartLabel, removeLabel, renderChart }: {
  row: CwMineRow; tick: string; busy: boolean; chartLabel: string; removeLabel: string;
  renderChart: (symbol: string, stamp: string) => ReactNode;
}) {
  const sym = row.symbol;
  const [open, setOpen] = useState(false);
  const [said, setSaid] = useState<string | null>(null);
  const id = useId();
  const added = cwWhen(row.added_at);
  const off = ggwTitle(CW_MINE_REMOVE_TITLE, sym);
  const remove = () => {
    setSaid(null);
    void removeMineOnly(sym).then((a) => { if (!a.ok) setSaid(a.text); });
  };
  return (
    <li className="cw-row cw-mine-row" data-testid={`cw-mine-row-${sym}`}>
      <div className="cw-row-line">
        <b className="cw-sym"><SymbolLink symbol={sym} fromLabel={WATCH_LIST_LABEL} tap /></b>
        {added ? <span className="cw-muted">added {added}</span> : null}
        <span className="cw-mine-tools">
          <button type="button" className="cw-btn cw-mine-open" data-testid={`cw-mine-open-${sym}`} aria-expanded={open} aria-controls={id}
                  aria-label={`${sym} chart`} onClick={() => setOpen((o) => !o)}>{chartLabel}</button>
          <button type="button" className="cw-btn cw-mine-remove" data-testid={`cw-mine-remove-${sym}`} disabled={busy}
                  title={off} aria-label={off} onClick={remove}>{removeLabel}</button>
        </span>
      </div>
      {said ? <p className="cw-warn" role="status" data-testid={`cw-mine-msg-${sym}`}>{said}</p> : null}
      <div id={id} hidden={!open}>{open ? renderChart(sym, tick) : null}</div>
    </li>
  );
}

export function CommonWatchMine({ tick, renderChart, onSettled }: {
  tick: string; renderChart: (symbol: string, stamp: string) => ReactNode; onSettled?: () => void;
}): JSX.Element {
  const { phase, mine, rows, list } = useCwMine();
  const [open, setOpen] = useState(readCwMineOpen);
  const id = useId();

  const told = useRef(false);
  useEffect(() => {
    if (phase === 'loading' || told.current) return;
    told.current = true;
    onSettled?.();
  }, [phase, onSettled]);

  const toggle = () => { saveCwMineOpen(!open); setOpen(!open); };
  const words = mine?.words;
  const body = () => {
    if (phase === 'loading') return <p className="cw-muted" role="status">{CW_MINE_WORDS.loading}</p>;
    return (
      <>
        {phase === 'failed' ? <p className="cw-warn" role="status">{CW_MINE_WORDS.readFailed}</p> : null}
        {phase === 'ok' && !rows.length ? <p className="cw-muted" data-testid="cw-mine-empty">{words?.empty}</p> : null}
        {list.full && list.full_text ? <p className="cw-muted" data-testid="cw-mine-full">{list.full_text}</p> : null}
        {rows.length ? (
          <ul className="cw-rows">
            {rows.map((r) => (
              <Row key={r.symbol} row={r} tick={tick} busy={list.busy != null} renderChart={renderChart}
                   chartLabel={words?.chart_label || 'Chart'} removeLabel={words?.remove_label || '✕'} />
            ))}
          </ul>
        ) : null}
        {words?.info.length ? (
          <CwFoldBox title="ⓘ" testid="cw-mine-info">
            {() => <div className="cw-lines">{words.info.map((line, i) => <p key={i} className="cw-muted">{line}</p>)}</div>}
          </CwFoldBox>
        ) : null}
      </>
    );
  };

  return (
    <section className="cw-source cw-mine" data-testid="cw-mine" aria-label={CW_MINE_TITLE}>
      <header className="cw-source-top">
        <h3>
          <button type="button" className="cw-source-head" data-testid="cw-mine-toggle" aria-expanded={open} aria-controls={`${id}-body`}
                  onClick={toggle}>
            <span className="cw-source-name"><span aria-hidden>{open ? '▾' : '▸'} </span>{CW_MINE_TITLE}</span>
            {phase === 'ok' && mine ? (
              <span className="cw-counts" data-testid="cw-mine-count">{mine.max != null ? `${rows.length} of ${mine.max}` : rows.length}</span>
            ) : null}
          </button>
        </h3>
      </header>
      <div id={`${id}-body`} className="cw-body" hidden={!open}>{open ? body() : null}</div>
    </section>
  );
}
