/* AnalystTargetsTab — 🔭 Analyst Targets on Chart Maps (2026-12-27, spec §3.7).
 *
 * Ajay: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet? create a tab for me
 * in chart maps like Gajjala". 🔴 OUTSIDE Gajjala's playbook. Research / watch only, not measured.
 * Display only: no alert, no lane, no order.
 *
 * ONE read-only GET (GET /chart-maps/analyst-targets, backend analyst_targets/tab.py) on mount and one per
 * change of view, list, page, band, rating, sales view, sort, limit or ticker lookup. Nothing is polled and nothing is
 * written. The first GET carries no parameter: the server's own defaults decide what the tab opens on, and the controls show
 * the served `params`. A tap builds on the last params ASKED, so a tap during a pending read keeps the one before it.
 *
 * The answer carries ONE list and ONE page of it. The lists are the served `sections`, drawn as chips with their counts; the
 * page after replaces the page before. The second view is the 📏 High ADR overlap (components/AnalystTargetOverlap): the
 * server judges every limit, and a missing value is unknown.
 *
 * No house chips on this tab, and no 🧨 ordering toggle: the served order orders this list, inside the served sections. No
 * client sort and no arithmetic on a served number: every ratio, percentage, midpoint, band, count, label, warning and
 * sentence is served. Cards or table is local state only; no URL parameter.
 *
 * The Bonde sales check mark, its score, its views and which view the tab opens on are the server's; nothing is decided
 * here, and the check gates, ranks and alerts nothing. The news-claims column exists only when the payload carries `fud`
 * (the reports' own readers): the report's own words and links, never a filter, a sort or a tone. Not advice. */
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { API } from '../lib/apiBase';
import { signedPct } from '../lib/boardMetrics';
import {
  AT_TAB_PATH, attActionText, attAdrText, attCopyText, attCounts, attDay, attFin, attFirm, attInt, attPair,
  attPageText, attPayload, attPriceParts, attQuery, attRatio, attScore, attSectionCount, attSplit, attStr, attUsd,
  type AttAsk, type AttHeld, type AttNamed, type AttPage, type AttParams, type AttPayload, type AttRiskLegend, type AttRow,
  type AttSalesView, type AttSection, type AttView,
} from '../lib/analystTargetsTab';
import {
  AnalystTargetCard, AttActionList, AttBasisText, AttFlags, AttRatingText, AttRevisions, AttSalesCheck,
  AttSalesQuarter, AttShares, AttTicker, attCapText, attConsensusDate, attCoverage, attPriceTitle, attTargetTitle, attVolText,
} from './AnalystTargetCard';
import { AttLegs, OverlapControls } from './AnalystTargetOverlap';
import { AttNews, AttRiskFacts, NEWS_TITLE, RISK_TITLE } from './AnalystTargetRisk';
import { StudyNote } from './StudyNote';
import '../styles/analystTargets.css';

type View = 'cards' | 'table';
type Col = {
  key: string; label: string; sort?: string; num?: boolean; cell: (r: AttRow, legend: AttRiskLegend) => ReactNode;
  title?: (r: AttRow) => string | undefined;
};

/** The card's fields as columns. `sort` names the served sort the header asks the server for. */
const COLS: Col[] = [
  { key: 'price', label: 'Price', num: true, title: attPriceTitle, cell: (r) => {
    const x = attPriceParts(r.price);
    return <>{x.value}{x.note ? <small className="att-muted att-block">{x.note}</small> : null}</>;
  } },
  { key: 'flags', label: 'Warnings', cell: (r) => <AttFlags flags={r.flags} /> },
  { key: 'sales_score', label: 'Sales Confidence', sort: 'sales_score', num: true, cell: (r) => attScore(r.sales.score) },
  { key: 'sales_check', label: 'Bonde sales check', cell: (r) => <AttSalesCheck sales={r.sales} /> },
  { key: 'sales_quarter', label: "Latest quarter's revenue, YoY", cell: (r) => <AttSalesQuarter sales={r.sales} /> },
  { key: 'rating', label: 'Analyst rating', cell: (r) => <AttRatingText rating={r.rating} /> },
  { key: 'target', label: 'Mean target', num: true, title: (r) => attTargetTitle(r.target), cell: (r) => attUsd(r.target.mean) },
  { key: 'discount', label: 'Against target', sort: 'discount', num: true,
    cell: (r) => (attStr(r.math.discount_text) ? r.math.discount_text : '—') },
  { key: 'ratio', label: 'P/T', num: true, cell: (r) => attRatio(r.math.ratio) },
  { key: 'upside', label: 'Upside to target', num: true,
    cell: (r) => (attFin(r.math.upside_pct) ? signedPct(r.math.upside_pct) : '—') },
  { key: 'midpoint', label: 'Midpoint', num: true, cell: (r) => attUsd(r.math.midpoint) },
  { key: 'median', label: 'Median', num: true, cell: (r) => attUsd(r.target.median) },
  { key: 'low', label: 'Low', num: true, cell: (r) => attUsd(r.target.low) },
  { key: 'high', label: 'High', num: true, cell: (r) => attUsd(r.target.high) },
  { key: 'copy', label: 'Our copy', title: (r) => r.target.fetched_day ?? undefined, cell: (r) => attCopyText(r.target) },
  { key: 'consensus_date', label: 'Consensus date', cell: (r) => attConsensusDate(r.target) },
  { key: 'action', label: 'Latest single-firm action', sort: 'action_date', title: (r) => r.actions.latest_single_firm_day ?? undefined,
    cell: (r) => attActionText(r.actions, r.target.fetched_day) },
  { key: 'revisions', label: 'Single-firm target changes', sort: 'revision', cell: (r) => <AttRevisions actions={r.actions} /> },
  { key: 'coverage', label: 'EPS-estimate count', sort: 'eps_count', cell: (r) => attCoverage(r.target) },
  { key: 'actions', label: 'Dated actions', cell: (r) => <AttActionList actions={r.actions} /> },
  { key: 'basis', label: 'Split record', cell: (r) => <AttBasisText basis={r.basis} /> },
  { key: 'cap', label: 'Market cap', num: true, cell: (r) => attCapText(r.context) },
  { key: 'vol', label: 'Avg $ volume', num: true, cell: (r) => attVolText(r.context) },
  { key: 'shares', label: 'Share count, 1 year', num: true, cell: (r) => <AttShares context={r.context} /> },
  { key: 'adr', label: 'ADR, 20 days', cell: (r) => attAdrText(r.context) },
  { key: 'risk', label: RISK_TITLE, cell: (r, legend) => <AttRiskFacts risk={r.risk} legend={legend} bare /> },
];
/** The first column of the overlap view. */
const LEGS_COL: Col = { key: 'legs', label: 'Limits', cell: (r) => <AttLegs overlap={r.overlap} /> };
/** The last column, only when the payload carries `fud`. */
const FUD_COL: Col = { key: 'fud', label: NEWS_TITLE, cell: (r) => (r.fud ? <AttNews fud={r.fud} bare /> : '—') };

type ListProps = {
  section: AttSection; rows: AttRow[]; params: AttParams; sorts: ReadonlySet<string>; fud: boolean; overlapView: boolean;
  legend: AttRiskLegend; onSort: (key: string) => void;
};

function TargetsTable({ section, rows, params, sorts, fud, overlapView, legend, onSort }: ListProps) {
  const cols = [...(overlapView ? [LEGS_COL] : []), ...COLS, ...(fud ? [FUD_COL] : [])];
  const head = (c: Col) => {
    if (!c.sort || !sorts.has(c.sort)) return <th key={c.key} scope="col" className={c.num ? 'att-num' : undefined}>{c.label}</th>;
    const on = params.sort === c.sort;
    const dir = !on ? 'none' : params.dir === 'asc' ? 'ascending' : 'descending';
    const key = c.sort;
    return (
      <th key={c.key} scope="col" className={c.num ? 'att-num' : undefined} aria-sort={dir}>
        <button type="button" className="att-th" onClick={() => onSort(key)}>
          {c.label}{on ? <span aria-hidden="true">{dir === 'ascending' ? ' ▲' : ' ▼'}</span> : null}
        </button>
      </th>
    );
  };
  return (
    <div className="att-table-wrap" role="region" tabIndex={0} aria-label={`${section.label}, table`}>
      <table className="att-table" data-testid={`att-table-${section.key}`}>
        <thead><tr><th scope="col">Symbol</th>{cols.map(head)}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.symbol} data-testid={`att-row-${r.symbol}`}>
              <th scope="row" className="att-sym">
                <AttTicker symbol={r.symbol} title={r.chip.title} />
                {r.name ? <small className="att-muted att-block">{r.name}</small> : null}
              </th>
              {cols.map((c) => (
                <td key={c.key} className={c.num ? 'att-num' : undefined} data-col={c.key} title={c.title?.(r)}>{c.cell(r, legend)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The rows of the one page in this answer, or why there are none. */
function ListBody({ view, allView, onSales, ...list }: ListProps & {
  view: View; allView: AttSalesView | null; onSales: (key: string) => void;
}) {
  const { section, rows, legend, overlapView } = list;
  if (rows.length === 0) {
    return (
      <>
        <p className="att-muted" data-testid={`att-empty-${section.key}`}>
          {section.count ? 'This answer carries no row of this list.' : (section.empty ?? 'No name here.')}
        </p>
        {!section.count && section.hidden.length > 0 ? (
          <div className="att-chips" data-testid={`att-hidden-${section.key}`}>
            {section.hidden.map((h) => (
              <button key={h.key} type="button" className="att-btn" onClick={() => onSales(h.key)}>
                Show {attInt(h.count)} {h.label.toLowerCase()}
              </button>
            ))}
            {allView ? <button type="button" className="att-btn" onClick={() => onSales(allView.key)}>Show {allView.label.toLowerCase()}</button> : null}
          </div>
        ) : null}
      </>
    );
  }
  if (view === 'table') return <TargetsTable {...list} />;
  return (
    <div className="att-cards">
      {rows.map((r) => <AnalystTargetCard key={r.symbol} row={r} legend={legend} overlapView={overlapView} />)}
    </div>
  );
}

/** Previous and next, one GET each. Nothing when the list has one page. */
function Pager({ page, busy, onPage }: { page: AttPage; busy: boolean; onPage: (n: number) => void }) {
  if (page.pages <= 1) return null;
  return (
    <nav className="att-pager" aria-label="Pages of this list" data-testid="att-pager">
      <button type="button" className="att-btn" disabled={busy || page.number <= 1} onClick={() => onPage(page.number - 1)}>‹ Previous</button>
      <span data-testid="att-page-text">{attPageText(page)}</span>
      <button type="button" className="att-btn" disabled={busy || page.number >= page.pages} onClick={() => onPage(page.number + 1)}>Next ›</button>
    </nav>
  );
}

const viewCounts = (v: AttView): string => {
  const parts = [attFin(v.met) && `${attInt(v.met)} met`, attFin(v.unknown) && `${attInt(v.unknown)} undecided`].filter(attStr);
  return parts.length > 0 ? ` (${parts.join(', ')})` : '';
};

function NameList({ id, title, items, more }: { id: string; title: string; items: { symbol: string; body: ReactNode }[]; more: number }) {
  if (items.length === 0 && more <= 0) return null;
  return (
    <div className="att-names" data-testid={`att-${id}`}>
      <p className="att-fold-line"><strong>{title}</strong></p>
      <ul>
        {items.map((x) => <li key={x.symbol} data-testid={`att-${id}-${x.symbol}`}><AttTicker symbol={x.symbol} />{x.body}</li>)}
      </ul>
      {more > 0 ? <p className="att-muted" data-testid={`att-${id}-more`}>+{attInt(more)} more</p> : null}
    </div>
  );
}

const heldItems = (v: AttHeld[]) => v.map((x) => ({
  symbol: x.symbol,
  body: (
    <span title={x.reason ?? undefined}>
      {x.name ? ` ${x.name}` : ''}{x.text ? ` — ${x.text}` : ''}
      <small className="att-muted att-block">
        {[`mean target ${attUsd(x.mean)}`, `our copy ${attDay(x.fetched_day) ?? 'date unknown'}`,
          attDay(x.latest_single_firm_day)
            ? `latest single-firm action ${attDay(x.latest_single_firm_day)}, ${attFirm(x.latest_single_firm)}`
            : 'latest single-firm action not dated',
          attSplit(x.split)].filter(attStr).join(' · ')}
      </small>
    </span>
  ),
}));
const namedItems = (v: AttNamed[]) => v.map((x) => ({ symbol: x.symbol, body: x.text ? ` — ${x.text}` : null }));

export default function AnalystTargetsTab() {
  const [p, setP] = useState<AttPayload | null>(null);
  const [fault, setFault] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);
  const [view, setView] = useState<View>('cards');
  const [typed, setTyped] = useState('');
  /* Moves on every GET and on unmount: an answer to an older one is dropped. */
  const seq = useRef(0);
  /* The last params asked for, and those of the list on screen. A tap builds on the first; a failed read falls back to the second. */
  const want = useRef<AttAsk>({});
  const onScreen = useRef<AttAsk>({});
  const version = useRef<string | null>(null);
  /* Set by a page tap: its answer moves focus to the list heading and says when prices were read again. */
  const [paged, setPaged] = useState<{ moved: boolean } | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const sortId = useId();
  const lookupId = useId();

  /** ONE GET. A failure keeps the list already on screen and says so. */
  const ask = async (params: AttAsk, paging = false) => {
    want.current = params;
    seq.current += 1;
    const me = seq.current;
    setBusy(true);
    let next: AttPayload | null = null;
    try {
      const r = await fetch(`${API}${AT_TAB_PATH}${attQuery(params)}`, { credentials: 'include', cache: 'no-store' });
      next = r.ok ? attPayload(await r.json()) : null;
    } catch {
      next = null;
    }
    if (me !== seq.current) return;
    setBusy(false);
    if (next && next.status === 'ready') {
      const moved = version.current !== null && next.version !== null && next.version !== version.current;
      onScreen.current = { ...next.params, page: next.page ? String(next.page.number) : undefined };
      want.current = onScreen.current;
      version.current = next.version;
      setP(next);
      setFault(null);
      setPaged(paging ? { moved } : null);
      return;
    }
    want.current = onScreen.current;
    setFault(next ? `Could not build the analyst targets list.${next.reason ? ` ${next.reason}` : ''}`
      : 'Could not load the analyst targets list.');
  };

  useEffect(() => {
    void ask({});
    return () => { seq.current += 1; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { if (paged) heading.current?.focus(); }, [paged]);

  const faultLine = fault ? (
    <p className="att-error" role="alert" data-testid="att-error">{fault}{p ? ' The list below is the one before it.' : ''}</p>
  ) : null;

  if (!p) {
    return (
      <div className="att-board" data-state={fault ? 'error' : 'loading'} aria-busy={busy}>
        {faultLine ?? <p className="att-muted" role="status">Loading the analyst targets list…</p>}
      </div>
    );
  }

  /* Any change starts at page 1; a page tap and a lookup say which page they want. */
  const change = (c: AttAsk) => void ask({ ...want.current, page: undefined, ...c });
  const toPage = (n: number) => void ask({ ...want.current, page: String(n) }, true);
  /* A new sort takes the server's own direction; a second tap on the same header flips the one last asked for. */
  const pickSort = (key: string) => change({ sort: key, dir: undefined });
  const tapSort = (key: string) => (key === want.current.sort && want.current.dir
    ? change({ dir: want.current.dir === 'asc' ? 'desc' : 'asc' }) : pickSort(key));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const symbol = typed.trim().toUpperCase();
    if (symbol) void ask({ ...want.current, symbol });
  };
  const clear = () => { setTyped(''); void ask({ ...want.current, symbol: undefined }); };

  const over = p.overlap;
  /* The overlap has its own fixed order: no header sorts it. */
  const sorts: ReadonlySet<string> = new Set(over ? [] : p.sorts.map((s) => s.key));
  const listKey = p.page?.section ?? p.params.section;
  const list = p.sections.find((s) => s.key === listKey) ?? null;
  const unlisted = p.bands.filter((b) => !b.listed);
  const bandLabel = (key: string | null) => p.bands.find((b) => b.key === key)?.label ?? null;
  const feed = attDay(p.action_feed_through);
  const counts = attCounts(p.counts);
  const look = p.lookup;
  /* The served views end with the one that hides nothing (backend VIEWS = the states, then "all"). */
  const allView = p.sales_views.length > 0 ? p.sales_views[p.sales_views.length - 1] : null;

  return (
    <div className="att-board" data-state="ready" aria-busy={busy}>
      <StudyNote id="analyst-targets-note" testId="att-note" className="att-note" headline={p.headline}>
        <div data-testid="att-fold">
          {p.lines.map((l, i) => <p key={i} className="att-fold-line" data-line={l.key}>{l.text}</p>)}
          {counts.length > 0 ? (
            <ul className="att-counts" data-testid="att-counts">{counts.map((c) => <li key={c.key} data-count={c.key}>{c.text}</li>)}</ul>
          ) : null}
          {p.fud && attStr(p.fud.text) ? <p className="att-fold-line" data-testid="att-fud-head" data-fud={p.fud.state ?? undefined}>{p.fud.text}</p> : null}
          <NameList id="quarantine" title="Held out: split on record" more={p.quarantine_more} items={heldItems(p.quarantine)} />
          <NameList id="scale" title="Held out: price scale unverified" more={p.scale_unverified_more} items={heldItems(p.scale_unverified)} />
          <NameList id="failed" title="Target copy failed" more={p.failed_more} items={namedItems(p.failed)} />
          <NameList id="unpriced" title="No price" more={p.unpriced_more} items={namedItems(p.unpriced)} />
          <p className="att-muted att-fold-line" data-testid="att-built">
            {[p.session_close && `last session close ${p.session_close}`, p.base_built_at && `list built ${p.base_built_at}`,
              p.generated_at && `served ${p.generated_at}`].filter(attStr).join(' · ')}
          </p>
        </div>
      </StudyNote>

      {faultLine}
      {p.stale_build ? (
        <p className="att-notice" data-testid="att-stale-build">The newest build failed. This list is the build before it.</p>
      ) : null}

      <div className="att-head" data-testid="att-head">
        {p.count_line ? <span>{p.count_line}</span> : null}
        {p.sales_line ? <span className="att-head-line" data-testid="att-sales-line">{p.sales_line}</span> : null}
        {p.quotes.text ? (
          <span data-testid="att-quotes" data-quotes={p.quotes.state ?? undefined}
                title={[p.quotes.source, p.quotes.phase, p.quotes.read_at].filter(attStr).join(' · ') || undefined}>{p.quotes.text}</span>
        ) : null}
        {feed ? <span data-testid="att-feed" title={p.action_feed_through ?? undefined}>broker actions on file end {feed}</span> : null}
      </div>

      {p.views.length > 0 ? (
        <div className="att-chips" role="group" aria-label="What the list shows">
          {p.views.map((v) => (
            <button key={v.key} type="button" className="att-btn" data-testid={`att-view-${v.key}`} aria-pressed={p.params.view === v.key}
                    onClick={() => change({ view: v.key, section: undefined })}>
              {v.label}{viewCounts(v)}
            </button>
          ))}
        </div>
      ) : null}
      {over ? <OverlapControls head={over} params={p.params} onChange={change} /> : null}

      <div className="att-controls" data-testid="att-controls">
        {over ? null : (
          <>
            <div className="att-chips" role="group" aria-label="Price against target">
              {p.bands.filter((b) => b.listed).map((b) => (
                <button key={b.key} type="button" className="att-btn" data-testid={`att-band-${b.key}`} aria-pressed={p.params.band === b.key}
                        title={`${attInt(b.both_dates)} with both dates recent · ${attInt(b.action_old)} with an old or missing single-firm action · ${attInt(b.copy_old)} with an old copy · ${attInt(b.split_unverified)} split unverified`}
                        onClick={() => change({ band: b.key })}>
                  {b.label} ({attPair(b.count, b.split_unverified)})
                </button>
              ))}
            </div>
            <div className="att-chips" role="group" aria-label="Analyst rating">
              {p.ratings.map((r) => (
                <button key={r.key} type="button" className="att-btn" data-testid={`att-rating-${r.key}`} aria-pressed={p.params.rating === r.key}
                        onClick={() => change({ rating: r.key })}>
                  {r.label} ({attPair(r.count, r.split_unverified)})
                </button>
              ))}
            </div>
            {p.sales_views.length > 0 ? (
              <div className="att-chips" role="group" aria-label="Bonde sales check">
                <span aria-hidden="true">Bonde sales check</span>
                {p.sales_views.map((s) => (
                  <button key={s.key} type="button" className="att-btn" data-testid={`att-sales-${s.key}`} aria-pressed={p.params.sales === s.key}
                          onClick={() => change({ sales: s.key })}>
                    {s.label} ({attPair(s.count, s.split_unverified)})
                  </button>
                ))}
              </div>
            ) : null}
            <span className="att-field">
              <label htmlFor={sortId}>Sort</label>
              <select id={sortId} value={p.params.sort ?? ''} onChange={(e) => pickSort(e.target.value)}>
                {p.sorts.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
              </select>
            </span>
          </>
        )}
        <div className="att-chips" role="group" aria-label="View">
          <button type="button" className="att-btn" aria-pressed={view === 'cards'} onClick={() => setView('cards')}>Cards</button>
          <button type="button" className="att-btn" aria-pressed={view === 'table'} onClick={() => setView('table')}>Table</button>
        </div>
        <form className="att-field" role="search" onSubmit={submit}>
          <label htmlFor={lookupId}>Ticker lookup</label>
          <input id={lookupId} type="text" value={typed} autoCapitalize="characters" autoComplete="off" spellCheck={false}
                 onChange={(e) => setTyped(e.target.value)} />
          <button type="submit" className="att-btn">Look up</button>
          {look ? <button type="button" className="att-btn" onClick={clear}>Clear lookup</button> : null}
        </form>
      </div>
      {!over && unlisted.length > 0 ? (
        <p className="att-muted" data-testid="att-unlisted">
          Counted, not listed: {unlisted.map((b) => `${b.label} (${attPair(b.count, b.split_unverified)})`).join(' · ')}
        </p>
      ) : null}

      {look ? (
        <section className="att-lookup" data-testid="att-lookup" data-state={look.state} aria-label={`Lookup ${look.symbol}`}>
          <p role="status"><AttTicker symbol={look.symbol} />{look.text ? ` — ${look.text}` : ''}</p>
          {look.state === 'row' && look.row ? (
            <AnalystTargetCard row={look.row} bandLabel={bandLabel(look.band)} legend={p.risk_legend} overlapView={over !== null} />
          ) : null}
        </section>
      ) : null}

      {p.sections.length > 0 ? (
        <div className="att-chips" role="group" aria-label="Lists">
          {p.sections.map((s) => (
            <button key={s.key} type="button" className="att-btn" data-testid={`att-list-${s.key}`} aria-pressed={s.key === listKey}
                    title={s.label} onClick={() => change({ section: s.key })}>
              {s.short} ({attSectionCount(s)})
            </button>
          ))}
        </div>
      ) : null}
      {list ? (
        <section className="att-section" data-testid={`att-section-${list.key}`}>
          <h4 className="att-section-head" ref={heading} tabIndex={-1} data-testid="att-list-heading">{list.label}</h4>
          {paged?.moved ? (
            <p className="att-notice" role="status" data-testid="att-moved">
              Prices were read again since the last page, so a name can have moved.
            </p>
          ) : null}
          <ListBody section={list} rows={p.rows} view={view} params={p.params} sorts={sorts} fud={p.fud !== null}
                    overlapView={over !== null} legend={p.risk_legend} allView={allView} onSort={tapSort}
                    onSales={(key) => change({ sales: key })} />
          {p.page ? <Pager page={p.page} busy={busy} onPage={toPage} /> : null}
        </section>
      ) : null}
    </div>
  );
}
