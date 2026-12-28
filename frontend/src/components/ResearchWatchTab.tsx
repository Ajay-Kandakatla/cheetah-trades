/* ResearchWatchTab — 🔬 Research Watch List on Chart Maps (2026-12-28, spec §4).
 *
 * Ajay asked for a place he can reference, add to and revisit, "not another transient shortlist". 🔴 OUTSIDE Gajjala's
 * playbook. Research / watch only, not measured. Display only: no alert, no lane, no order.
 *
 * ONE read on mount (GET /chart-maps/research-watch, backend research_watch/tab.py) with no parameter, so the server decides
 * which group is open. Opening another group, a page, Active / Archived and Find send one read each; groups already open stay
 * open. Nothing is polled. An edit is one POST per act, then the open groups are read again, one after the other.
 *
 * No house chips on this tab, and no 🧨 ordering toggle: the served order orders this list. No client sort, filter or
 * arithmetic on a served number: every count, label, day and sentence is served. A pin never leaves because a rule fails.
 *
 * What cannot be read is never shown as empty, and an account without access reads one neutral line. Cards or table is local
 * state only. The only address parameters are those of a filled-in link; they fill the add form and send nothing. */
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { API } from '../lib/apiBase';
import { attInt, attPageText, attStr, type AttRiskLegend } from '../lib/analystTargetsTab';
import {
  RW_EDIT_PATH, RW_NO_ANSWER, RW_OWN_PARAMS, RW_PATH, RW_TURNED_AWAY, rwAnswer, rwLink, rwPayload, rwQuery,
  type RwAnswer, type RwAsk, type RwBody, type RwGroup, type RwList, type RwLookup, type RwPage, type RwPayload, type RwRow, type RwStatus,
} from '../lib/researchWatch';
import {
  ResearchWatchCard, RW_LINES, RwDates, RwListingText, RwNowLabel, RwOrigin, RwPrice, RwStrict, RwTicker, rwAlsoIn,
} from './ResearchWatchCard';
import { RwAddForm, RwPinMenu } from './ResearchWatchEdit';
import { AttNews, AttRiskFacts, NEWS_TITLE, RISK_TITLE } from './AnalystTargetRisk';
import { StudyNote } from './StudyNote';
import '../styles/analystTargets.css';
import '../styles/researchWatch.css';

type View = 'cards' | 'table';
type Menu = (row: RwRow) => ReactNode;

const GONE_TEXT = 'Nothing to show here.';
const LOAD_TEXT = 'Could not load this tab.';
const EMPTY_TEXT = 'Nothing is pinned yet.';
/** What Find shows when the server did not take the text as a ticker. */
const NOT_LOOKED_UP = 'not_looked_up';

/** The card's fields as columns; the first one stays in place while the rest scroll. */
function PinTable({ label, rows, legend, news, menu }: {
  label: string; rows: RwRow[]; legend: AttRiskLegend; news: boolean; menu: Menu | null;
}) {
  const cols: { key: string; label: string; cell: (r: RwRow) => ReactNode }[] = [
    { key: 'price', label: 'Price', cell: (r) => <RwPrice facts={r.facts} /> },
    { key: 'now', label: 'Now', cell: (r) => <RwNowLabel now={r.now} /> },
    { key: 'reason', label: 'Reason', cell: (r) => r.pin.reason ?? 'reason unknown' },
    { key: 'dates', label: 'Added, reviewed', cell: (r) => <RwDates row={r} /> },
    { key: 'origin', label: 'Origin', cell: (r) => <><RwOrigin row={r} />{rwAlsoIn(r)}</> },
    ...RW_LINES.map((l) => ({ key: l.key, label: l.label, cell: (r: RwRow) => <span title={l.title?.(r.facts)}>{l.cell(r.facts)}</span> })),
    { key: 'chart', label: 'Chart context', cell: (r) => r.chart.text },
    { key: 'strict', label: 'Strict filter', cell: (r) => <RwStrict row={r} bare /> },
    { key: 'risk', label: RISK_TITLE, cell: (r) => <AttRiskFacts risk={r.facts.risk} legend={legend} bare /> },
    ...(news ? [{ key: 'fud', label: NEWS_TITLE, cell: (r: RwRow) => (r.facts.fud ? <AttNews fud={r.facts.fud} bare /> : 'unknown') }] : []),
    ...(menu ? [{ key: 'menu', label: 'Change', cell: menu }] : []),
  ];
  return (
    <div className="att-table-wrap" role="region" tabIndex={0} aria-label={`${label}, table`}>
      <table className="att-table rw-table">
        <thead><tr><th scope="col">Symbol</th>{cols.map((c) => <th key={c.key} scope="col">{c.label}</th>)}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.symbol} data-testid={`rw-row-${r.symbol}`}>
              <th scope="row" className="att-sym">
                <RwTicker symbol={r.symbol} />
                {r.name ? <small className="att-muted att-block">{r.name}</small> : null}
                <RwListingText row={r} />
              </th>
              {cols.map((c) => <td key={c.key} data-col={c.key}>{c.cell(r)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Previous and next of one group, one read each. Nothing when it has one page. */
function Pager({ label, page, busy, onPage }: { label: string; page: RwPage; busy: boolean; onPage: (n: number) => void }) {
  if (page.pages <= 1) return null;
  return (
    <nav className="att-pager" aria-label={`Pages of ${label}`}>
      <button type="button" className="att-btn" disabled={busy || page.number <= 1} onClick={() => onPage(page.number - 1)}>‹ Previous</button>
      <span data-testid="rw-page-text">{attPageText(page)}</span>
      <button type="button" className="att-btn" disabled={busy || page.number >= page.pages} onClick={() => onPage(page.number + 1)}>Next ›</button>
    </nav>
  );
}

function GroupBody({ group, status, list, busy, view, legend, news, menu, onPage }: {
  group: RwGroup; status: RwStatus; list: RwList | undefined; busy: boolean; view: View; legend: AttRiskLegend; news: boolean;
  menu: Menu | null; onPage: (n: number) => void;
}) {
  if (!list) {
    return busy ? <p className="att-muted" role="status">Loading…</p>
      : <p className="att-error" data-testid={`rw-unread-${group.key}`}>Could not load this group.</p>;
  }
  return (
    <>
      {list.unreadable ? <p className="att-notice">Some rows of this answer could not be read.</p> : null}
      {list.rows.length > 0 ? null : (
        <p className="att-muted" data-testid={`rw-empty-${group.key}`}>
          {list.page?.total === 0 && !list.unreadable ? `No ${status} pin in this group.` : 'This answer carries no pin of this group.'}
        </p>
      )}
      {list.rows.length > 0 && view === 'table' ? <PinTable label={group.label} rows={list.rows} legend={legend} news={news} menu={menu} /> : null}
      {list.rows.length > 0 && view === 'cards' ? (
        <div className="att-cards">
          {list.rows.map((r) => <ResearchWatchCard key={r.symbol} row={r} legend={legend} menu={menu?.(r)} />)}
        </div>
      ) : null}
      {list.page ? <Pager label={group.label} page={list.page} busy={busy} onPage={onPage} /> : null}
    </>
  );
}

export default function ResearchWatchTab() {
  const [p, setP] = useState<RwPayload | null>(null);
  const [gone, setGone] = useState(false);
  const [fault, setFault] = useState<string | null>(null);
  const [status, setStatus] = useState<RwStatus>('active');
  /* The page on screen of every group read so far, and the groups that are open. */
  const [lists, setLists] = useState<Record<string, RwList>>({});
  const [open, setOpen] = useState<string[]>([]);
  const [lookup, setLookup] = useState<RwLookup | null>(null);
  /* Reads still out, each under the group it asked for ('' = none named). */
  const [reads, setReads] = useState<{ id: number; group: string }[]>([]);
  const [view, setView] = useState<View>('cards');
  const [typed, setTyped] = useState('');
  const [adding, setAdding] = useState(false);
  /* The words of an act whose card or form has left the screen. `group` null = beside the Add button. */
  const [note, setNote] = useState<{ group: string | null; text: string } | null>(null);
  const [focus, setFocus] = useState<{ group: string } | null>(null);
  const [params, setParams] = useSearchParams();

  const live = useRef(true);
  const seq = useRef(0);
  /* An answer older than `epoch` belongs to the other status and is dropped; older than its group's own mark, it is stale. */
  const epoch = useRef(0);
  const marks = useRef(new Map<string, number>());
  const headMark = useRef(0);
  const lookMark = useRef(0);
  const screen = useRef({ open, lists, status, lookup });
  screen.current = { open, lists, status, lookup };
  const heads = useRef(new Map<string, HTMLButtonElement>());
  const addButton = useRef<HTMLButtonElement>(null);
  const addNote = useRef<HTMLParagraphElement>(null);
  const findId = useId();
  const bodyId = useId();

  /** ONE read. A failure keeps what is on screen and says so. `fresh` = the first read and a change of status: the answer
   *  replaces every group. Returns the answer that was put on screen. */
  const ask = async (a: RwAsk, fresh = false): Promise<RwPayload | null> => {
    seq.current += 1;
    const me = seq.current;
    if (fresh) epoch.current = me;
    const born = epoch.current;
    const slot = a.group ?? '';
    marks.current.set(slot, me);
    if (a.symbol) lookMark.current = me;
    setReads((r) => [...r, { id: me, group: slot }]);
    let next: RwPayload | null = null;
    let hidden = false;
    try {
      const r = await fetch(`${API}${RW_PATH}${rwQuery(a)}`, { credentials: 'include', cache: 'no-store' });
      hidden = r.status === 404;
      next = r.ok ? rwPayload(await r.json()) : null;
    } catch {
      next = null;
    }
    if (!live.current) return null;
    setReads((r) => r.filter((x) => x.id !== me));
    if (born !== epoch.current) return null;
    if (hidden) { setGone(true); return null; }
    if (!next || next.status !== 'ready') {
      setFault(next ? `Could not read the pins.${next.reason ? ` ${next.reason}` : ''}` : LOAD_TEXT);
      return null;
    }
    setFault(null);
    if (me > headMark.current) { headMark.current = me; setP(next); }
    const got = next.list;
    if (fresh) {
      setStatus(next.params.status ?? got?.status ?? a.status ?? 'active');
      setLists(got ? { [got.group]: got } : {});
      setOpen(got ? [got.group] : []);
    } else if (got && (marks.current.get(got.group) ?? 0) <= me) {
      setLists((l) => ({ ...l, [got.group]: got }));
    }
    if (a.symbol && lookMark.current === me) {
      setLookup(next.lookup ?? { symbol: a.symbol, state: NOT_LOOKED_UP, text: 'could not be looked up as a ticker', row: null });
    }
    return next;
  };

  useEffect(() => {
    live.current = true;
    void ask({}, true);
    return () => { live.current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { if (focus) heads.current.get(focus.group)?.focus(); }, [focus]);
  useEffect(() => { if (note && note.group === null) addNote.current?.focus(); }, [note]);

  /** Every open group again, at the page it is on; the head alone when none is open. The name in Find goes with the first. */
  const reread = async (): Promise<RwList[]> => {
    const now = screen.current;
    const born = epoch.current;
    const out: RwList[] = [];
    let symbol = now.lookup?.symbol;
    for (const group of now.open.length > 0 ? now.open : [undefined]) {
      const got = await ask({ group, status: now.status, page: group ? now.lists[group]?.page?.number : undefined, symbol });
      symbol = undefined;
      if (!live.current || born !== epoch.current) break;
      if (got?.list) out.push(got.list);
    }
    return out;
  };

  const post = async (body: RwBody): Promise<RwAnswer> => {
    setNote(null);
    try {
      const r = await fetch(`${API}${RW_EDIT_PATH}`, {
        method: 'POST', credentials: 'include', cache: 'no-store', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      });
      if (String(r.status).startsWith('4')) return RW_TURNED_AWAY;
      return r.ok ? rwAnswer(await r.json()) : RW_NO_ANSWER;
    } catch {
      return RW_NO_ANSWER;
    }
  };

  if (gone) return <div className="att-board rw-board" data-state="gone"><p className="att-muted" role="status">{GONE_TEXT}</p></div>;

  const faultLine = fault ? (
    <p className="att-error" role="alert" data-testid="rw-error">{fault}{p ? ' What is below is the answer before it.' : ''}</p>
  ) : null;
  const busy = reads.length > 0;
  if (!p) {
    return (
      <div className="att-board rw-board" data-state={fault ? 'error' : 'loading'} aria-busy={busy}>
        {faultLine ?? <p className="att-muted" role="status">Loading…</p>}
      </div>
    );
  }

  const writes = p.writes.on;
  const link = writes ? rwLink(params, p.limits) : null;
  const formOpen = writes && (adding || link !== null);
  const dropLink = () => {
    if (!RW_OWN_PARAMS.some((k) => params.has(k))) return;
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      for (const k of RW_OWN_PARAMS) next.delete(k);
      return next;
    }, { replace: true });
  };
  const closeForm = () => { setAdding(false); dropLink(); };
  const cancelForm = () => { closeForm(); addButton.current?.focus(); };

  const toggle = (key: string) => {
    if (open.includes(key)) { setOpen(open.filter((k) => k !== key)); return; }
    setOpen([...open, key]);
    void ask({ group: key, status, page: lists[key]?.page?.number });
  };
  const toPage = async (key: string, page: number) => {
    if (await ask({ group: key, status, page })) setFocus({ group: key });
  };
  const toStatus = (s: RwStatus) => {
    if (s === status) return;
    setNote(null);
    void ask({ status: s }, true);
  };
  const find = (e: FormEvent) => {
    e.preventDefault();
    const symbol = typed.trim();
    if (symbol) void ask({ group: open[0], status, page: open[0] ? lists[open[0]]?.page?.number : undefined, symbol });
  };
  const clear = () => { seq.current += 1; lookMark.current = seq.current; setTyped(''); setLookup(null); };

  const afterAct = async (a: RwAnswer, row: RwRow, inFind: boolean) => {
    if (!a.reread) return;
    const now = await reread();
    /* The card in Find stays, and its words with it. */
    const mine = inFind ? undefined : now.find((l) => l.group === row.group);
    /* A card that left its group took the served words with it: say them at the group, and leave the focus there. */
    if (live.current && mine && !mine.rows.some((r) => r.symbol === row.symbol)) {
      setNote({ group: row.group, text: `${row.symbol}: ${a.text}` });
      setFocus({ group: row.group });
    }
  };
  const afterAdd = (r: { text: string; pinned: boolean; reread: boolean }) => {
    if (!live.current) return;
    if (r.pinned) { closeForm(); setNote({ group: null, text: r.text }); }
    if (r.reread) void reread();
  };

  const labelOf = (key: string) => p.groups.find((g) => g.key === key)?.label ?? key;
  const menuOf = (inFind: boolean): Menu | null => (writes ? (r) => (
    <RwPinMenu row={r} limits={p.limits} groupLabel={labelOf(r.group)} onPost={post} onAfter={(a, row) => void afterAct(a, row, inFind)} />
  ) : null);
  const menu = menuOf(false);

  return (
    <div className="att-board rw-board" data-state="ready" aria-busy={busy}>
      <StudyNote id="research-watch-note" testId="rw-note" className="att-note" glyph="ⓘ" headline={p.headline}>
        <div data-testid="rw-fold">
          {p.lines.map((l, i) => <p key={i} className="att-fold-line" data-line={l.key}>{l.text}</p>)}
          {p.fud && attStr(p.fud.text) ? <p className="att-fold-line" data-testid="rw-fud-head">{p.fud.text}</p> : null}
          <p className="att-muted att-fold-line" data-testid="rw-built">
            {[p.session_close && `last session close ${p.session_close}`, p.scan_at && `scan ${p.scan_at}`,
              p.generated_at && `served ${p.generated_at}`].filter(attStr).join(' · ')}
          </p>
        </div>
      </StudyNote>

      {faultLine}
      {p.counts.line ? <p className="att-head" data-testid="rw-count-line">{p.counts.line}</p> : null}

      <div className="att-controls" data-testid="rw-controls">
        <div className="att-chips" role="group" aria-label="View">
          <button type="button" className="att-btn" aria-pressed={view === 'cards'} onClick={() => setView('cards')}>Cards</button>
          <button type="button" className="att-btn" aria-pressed={view === 'table'} onClick={() => setView('table')}>Table</button>
        </div>
        <div className="att-chips" role="group" aria-label="Pins shown">
          <button type="button" className="att-btn" aria-pressed={status === 'active'} onClick={() => toStatus('active')}>Active</button>
          <button type="button" className="att-btn" aria-pressed={status === 'archived'} onClick={() => toStatus('archived')}>
            Archived ({attInt(p.counts.archived)})
          </button>
        </div>
        <form className="att-field" role="search" onSubmit={find}>
          <label htmlFor={findId}>Ticker</label>
          <input id={findId} type="text" value={typed} autoCapitalize="characters" autoComplete="off" spellCheck={false}
                 onChange={(e) => setTyped(e.target.value)} />
          <button type="submit" className="att-btn">Find</button>
          {lookup ? <button type="button" className="att-btn" onClick={clear}>Clear</button> : null}
        </form>
        {writes ? (
          <button ref={addButton} type="button" className="att-btn" aria-expanded={formOpen}
                  onClick={() => { if (formOpen) closeForm(); else { setNote(null); setAdding(true); } }}>＋ Add</button>
        ) : <span className="att-muted" data-testid="rw-read-only">{p.writes.text ?? 'Read only for now'}</span>}
      </div>
      {note && note.group === null ? <p ref={addNote} tabIndex={-1} role="status" className="rw-said" data-testid="rw-add-said">{note.text}</p> : null}
      {formOpen ? (
        <RwAddForm key={link ? JSON.stringify(link) : 'typed'} groups={p.groups} limits={p.limits} link={link} onPost={post}
                   onAfter={afterAdd} onClose={cancelForm} />
      ) : null}

      {lookup ? (
        <section className="att-lookup" data-testid="rw-lookup" data-state={lookup.state} aria-label={`Find ${lookup.symbol}`}>
          <p role="status">{lookup.state === NOT_LOOKED_UP ? lookup.symbol : <RwTicker symbol={lookup.symbol} />}{` — ${lookup.text ?? 'unknown'}`}</p>
          {lookup.row ? <ResearchWatchCard row={lookup.row} legend={p.risk_legend} menu={menuOf(true)?.(lookup.row)} /> : null}
        </section>
      ) : null}

      {p.groups.length === 0 && p.counts.line !== EMPTY_TEXT ? <p className="att-muted" data-testid="rw-empty">{EMPTY_TEXT}</p> : null}
      {p.groups.map((g) => {
        const on = open.includes(g.key);
        return (
          <section key={g.key} className="att-section" data-testid={`rw-group-${g.key}`}>
            <h4 className="rw-group-head">
              <button type="button" className="rw-group-btn" aria-expanded={on} aria-controls={`${bodyId}-${g.key}`}
                      ref={(el) => { if (el) heads.current.set(g.key, el); else heads.current.delete(g.key); }} onClick={() => toggle(g.key)}>
                <span aria-hidden="true">{on ? '▾' : '▸'}</span>
                <span>{g.label} ({attInt(status === 'archived' ? g.archived : g.active)})</span>
                {/* The served line counts active pins, so it is left out of the archived view. */}
                {g.line && status === 'active' ? <small className="att-muted">{g.line}</small> : null}
              </button>
            </h4>
            {note?.group === g.key ? <p role="status" className="rw-said" data-testid="rw-group-said">{note.text}</p> : null}
            <div id={`${bodyId}-${g.key}`} className="rw-group-body" hidden={!on}>
              {on && g.note ? <p className="att-muted">{g.note}</p> : null}
              {on ? (
                <GroupBody group={g} status={status} list={lists[g.key]} busy={reads.some((r) => r.group === g.key)} view={view}
                           legend={p.risk_legend} news={p.fud !== null} menu={menu} onPage={(n) => void toPage(g.key, n)} />
              ) : null}
            </div>
          </section>
        );
      })}
    </div>
  );
}
