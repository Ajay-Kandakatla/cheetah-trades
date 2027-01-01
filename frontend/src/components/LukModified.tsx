/* LukModified — the LUK-MODIFIED research tab on Chart Maps (2026-12-31, for Ajay via Dot: "Implement research tab and direct
 * Scanners links now, with event logging/shadow only, no automatic orders or live activation without review").
 *
 * The 9 and the 21 EMA merging, then turning, on completed daily bars. Research only: outside Gajjala's playbook and outside
 * Luk's own rules. Display only: no alert, no lane, no order. Every state, gap, slope and level is served by
 * backend/chart_maps/luk_modified; this file lists them and draws the charts. The look follows the chartbook he sent: a list
 * that flips one big chart, or a grid of small ones.
 *
 * No house chips on this tab. No 🧨 ordering either: his own sort pick orders this list.
 *
 * Requests: GETs on open (the scan; the chart on screen). The scan and the intraday check are POSTs, each sent by its own
 * button and by nothing else. While a scan runs the same GET is asked again every few seconds. The live view never prints
 * what a stock did after its signal: that exists only in the Study cases view, behind Reveal. */
import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { SymbolLink } from './SymbolLink';
import { GgwLayoutPick, GgwPager, useGgwFitRows } from './GajjalaWatchLayout';
import { usePhone } from './GajjalaWatchTile';
import { ChartNote, LkmBigChart, LkmMiniChart, MarksButton, useLkmChart, useLkmMarks } from './LukModifiedChart';
import { EventsFold, IntradayPanel, KindTag, RulesFold, StateChip, when } from './LukModifiedFolds';
import { LukModifiedStudy } from './LukModifiedStudy';
import { useFlipKeys } from '../hooks/useFlipKeys';
import { GGW_LAYOUTS, ggwClampPage, ggwPageCount, type GgwLayout } from '../lib/gajjalaWatch';
import {
  dollars, fixed, isLkmChart, LKM_KINDS, LKM_POLL_MS, LKM_SORTS, LKM_STATES, LKM_UNKNOWN, LKM_VARIANTS, lkmFilter, lkmIntradayWindow,
  lkmSort, price, readLkmLayout, saveLkmLayout, sideWord, signed, yesNo,
  type LkmFilter, type LkmIntraday, type LkmLayout, type LkmRow, type LkmScan, type LkmVariant,
} from '../lib/lukModified';
import { lkmCharts, lkmRequest } from '../lib/lukModifiedApi';
import '../styles/gajjalaWatch.css';
import '../styles/lukModified.css';

/** The marks on a chart depend on the variant, so it is asked for in the one its row was read in. */
const chartPath = (sym: string, variant: string) => `/chart/${encodeURIComponent(sym)}${variant ? `?variant=${variant}` : ''}`;
/** The run the rows belong to. Not always the last run: see `list` in lib/lukModified. */
const listId = (s: LkmScan | null) => s?.list?.run_id ?? s?.run_id ?? '';
/** True when the rows are of an earlier run than the one `status` tells of. */
const isOlderList = (s: LkmScan) => !!s.list && s.list.run_id !== s.run_id;
const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

export default function LukModified() {
  const [view, setView] = useState<'live' | 'study'>('live');
  return (
    <section className="lkm" aria-label="LUK-MODIFIED research scanner">
      <div className="lkm-line" role="group" aria-label="View">
        <button type="button" className={`ggw-btn${view === 'live' ? ' is-on' : ''}`} aria-pressed={view === 'live'} onClick={() => setView('live')}>Scan</button>
        <button type="button" className={`ggw-btn${view === 'study' ? ' is-on' : ''}`} aria-pressed={view === 'study'} onClick={() => setView('study')}>Study cases</button>
      </div>
      {view === 'live' ? <LiveScan /> : <LukModifiedStudy />}
    </section>
  );
}

function LiveScan() {
  /** null = the server's own default, which it names in the answer. */
  const [variant, setVariant] = useState<LkmVariant | null>(null);
  const [scan, setScan] = useState<LkmScan | null>(null);
  const [error, setError] = useState('');
  const [starting, setStarting] = useState(false);
  const [reload, setReload] = useState(0);
  const [filter, setFilter] = useState<LkmFilter>({ state: null, kind: null, find: '' });
  const [sort, setSort] = useState('state');
  const [flip, setFlip] = useState(false);
  const [layout, setLayout] = useState<LkmLayout>(readLkmLayout);
  const [sel, setSel] = useState<string | null>(null);
  const [intraday, setIntraday] = useState<LkmIntraday | null>(null);
  const [intradayError, setIntradayError] = useState('');
  const [checking, setChecking] = useState(false);
  /** A scan was running when last heard of: a failed read then does not end the asking. */
  const going = useRef(false);

  useEffect(() => {
    let active = true;
    let timer: number | undefined;
    const get = async () => {
      try {
        const s = await lkmRequest<LkmScan>(variant ? `?variant=${variant}` : '');
        if (!active) return;
        lkmCharts().keep(`live|${listId(s)}|`);
        setScan(s); setError('');
        going.current = s.status === 'running';
      } catch (e) {
        if (!active) return;
        setError(msg(e));
      }
      if (going.current) timer = window.setTimeout(get, LKM_POLL_MS);
    };
    get();
    return () => { active = false; window.clearTimeout(timer); };
  }, [variant, reload]);

  const startScan = async () => {
    setStarting(true); setError('');
    try { await lkmRequest('/scan', { method: 'POST' }); going.current = true; setReload((n) => n + 1); } catch (e) { setError(msg(e)); } finally { setStarting(false); }
  };
  const checkIntraday = async (symbols: string[]) => {
    setChecking(true); setIntraday(null); setIntradayError('');
    try {
      setIntraday(await lkmRequest<LkmIntraday>('/intraday', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ symbols: lkmIntradayWindow(symbols, null) }),
      }));
    } catch (e) { setIntradayError(msg(e)); } finally { setChecking(false); }
  };

  const rows = scan?.rows;
  const list = useMemo(() => lkmSort(lkmFilter(rows ?? [], filter), sort, flip), [rows, filter, sort, flip]);
  const pickLayout = (l: LkmLayout) => { setLayout(l); saveLkmLayout(l); };
  const open = (sym: string) => { setSel(sym); setLayout('book'); };
  const lit = variant ?? scan?.variant ?? null;
  const drawn = scan?.variant ?? '';
  const runKey = `live|${listId(scan)}|${drawn}|`;
  const running = scan?.status === 'running';
  const kindCount = (k: string) => (rows ?? []).filter((r) => r.kind === k).length;

  return (
    <>
      <div className="lkm-line">
        <button type="button" className="ggw-btn lkm-go" onClick={startScan} disabled={starting || running}>
          {starting ? 'Starting…' : running ? 'Scanning all stocks…' : 'Scan all stocks'}
        </button>
        <span className="lkm-set" role="group" aria-label="Rule variant">
          {LKM_VARIANTS.map((v) => (
            <button key={v.key} type="button" className={`ggw-btn${lit === v.key ? ' is-on' : ''}`} aria-pressed={lit === v.key}
                    onClick={() => { if (v.key !== lit) { setScan(null); setVariant(v.key); } }}>{v.label}</button>
          ))}
        </span>
        <span className="lkm-set" role="group" aria-label="Layout">
          {(['book', 'grid'] as const).map((l) => (
            <button key={l} type="button" className={`ggw-btn${layout === l ? ' is-on' : ''}`} aria-pressed={layout === l}
                    onClick={() => pickLayout(l)}>{l === 'book' ? 'Book' : 'Grid'}</button>
          ))}
        </span>
      </div>
      {error ? <p role="alert">{error}</p> : null}
      <ScanStatus scan={scan} waiting={!error} />
      <div className="lkm-line">
        <span className="lkm-set" role="group" aria-label="State">
          {LKM_STATES.map((s) => (
            <button key={s.key} type="button" className={`ggw-btn lkm-${s.tone}${filter.state === s.key ? ' is-on' : ''}`} aria-pressed={filter.state === s.key}
                    onClick={() => setFilter((f) => ({ ...f, state: f.state === s.key ? null : s.key }))}>
              {s.label} {scan?.counts?.[s.key] ?? '—'}
            </button>
          ))}
        </span>
        <span className="lkm-set" role="group" aria-label="Kind">
          {LKM_KINDS.map((k) => (
            <button key={k.key} type="button" className={`ggw-btn${filter.kind === k.key ? ' is-on' : ''}`} aria-pressed={filter.kind === k.key}
                    onClick={() => setFilter((f) => ({ ...f, kind: f.kind === k.key ? null : k.key }))}>{k.label} {rows ? kindCount(k.key) : '—'}</button>
          ))}
        </span>
      </div>
      <div className="lkm-line">
        <input className="lkm-find" type="search" placeholder="Find a symbol" aria-label="Find a symbol" value={filter.find}
               onChange={(e) => setFilter((f) => ({ ...f, find: e.target.value }))} />
        <select className="lkm-sort" aria-label="Sort by" value={sort} onChange={(e) => { setSort(e.target.value); setFlip(false); }}>
          {LKM_SORTS.map((g) => <optgroup key={g.group} label={g.group}>{g.items.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</optgroup>)}
        </select>
        <button type="button" className={`ggw-btn${flip ? ' is-on' : ''}`} aria-pressed={flip} onClick={() => setFlip((v) => !v)}>Reverse order</button>
        {rows ? <span className="lkm-dim" data-testid="lkm-shown">{list.length} of {rows.length} shown</span> : null}
      </div>
      <IntradayPanel data={intraday} error={intradayError} onClose={() => { setIntraday(null); setIntradayError(''); }} />
      {scan && !scan.unavailable && rows && !rows.length && scan.status !== 'not_run' ? (
        <p data-testid="lkm-zero">{isOlderList(scan) ? 'No names were in any state in that scan.' : running ? 'Still scanning. No names in a state yet.' : scan.status === 'failed' ? 'No rows were stored.'
          : 'No names are in any state in the bars read. Check the coverage above.'}</p>
      ) : null}
      {rows?.length && !list.length ? <p>No rows match these filters.</p> : null}
      {list.length ? (layout === 'book'
        ? <Book list={list} sel={sel} onSel={setSel} runKey={runKey} variant={drawn} checking={checking} onIntraday={checkIntraday} />
        : <Grid list={list} onOpen={open} runKey={runKey} variant={drawn} checking={checking} onIntraday={checkIntraday} />) : null}
      <EventsFold />
      <RulesFold scan={scan} />
    </>
  );
}

/** What the last scan is, in words: each status reads differently, and a rule that cannot run says so. */
function ScanStatus({ scan, waiting }: { scan: LkmScan | null; waiting: boolean }) {
  if (!scan) return waiting ? <p>Loading scan status…</p> : null;
  const c = scan.coverage ?? {};
  const n = (k: keyof LkmScan['coverage']) => c[k] ?? LKM_UNKNOWN;
  return (
    <div data-testid="lkm-status">
      {scan.status === 'not_run' ? <p>No scan yet. Select Scan all stocks to start one.</p> : (
        <>
          <p className="lkm-line">
            <b>{{ running: 'Scan running', complete: 'Scan complete', partial: 'Scan partial: some names were not read', failed: 'Scan failed' }[scan.status] ?? scan.status}</b>
            <span>{scan.done ?? LKM_UNKNOWN} / {scan.total ?? LKM_UNKNOWN} attempted</span>
            <span>Bars through {scan.as_of ?? LKM_UNKNOWN}</span>
            {scan.finished_at ? <span>Finished {when(scan.finished_at)}</span> : scan.started_at ? <span>Started {when(scan.started_at)}</span> : null}
          </p>
          <p className="lkm-dim" data-testid="lkm-coverage">
            Read {n('read')} of {n('universe')} · Short history {n('short_history')} · Stale {n('stale')} · No bars {n('no_bars')} · Failed {n('failed')}
          </p>
          {isOlderList(scan) ? (
            <p data-testid="lkm-list-from">List from the last finished scan{scan.list!.status === 'partial' ? ', a partial one' : ''}: bars through {scan.list!.as_of ?? LKM_UNKNOWN}, finished {when(scan.list!.finished_at)}</p>
          ) : null}
        </>
      )}
      {scan.unavailable ? <p role="status" data-testid="lkm-unavailable">{scan.variant} cannot be read: {scan.unavailable}.</p> : null}
    </div>
  );
}

function Tags({ r }: { r: LkmRow }) {
  return (
    <>
      <StateChip state={r.state} /><KindTag kind={r.kind} />
      {r.fresh ? <span className="lkm-chip">Fresh</span> : null}
      {r.stale ? <span className="lkm-chip lkm-stale">Stale, {r.bar_date}</span> : null}
    </>
  );
}

type ListProps = { list: LkmRow[]; runKey: string; variant: string; checking: boolean; onIntraday: (symbols: string[]) => void };

function Book({ list, sel, onSel, runKey, variant, checking, onIntraday }: ListProps & { sel: string | null; onSel: (s: string) => void }) {
  const [zoom, setZoom] = useState(false);
  const [allMarks, flipMarks] = useLkmMarks();
  const cur = list.find((r) => r.symbol === sel) ?? list[0];
  const at = list.indexOf(cur);
  const scroll = useRef<HTMLDivElement>(null);
  useFlipKeys((d) => { const n = list[at + d]; if (n) onSel(n.symbol); }, true);
  useEffect(() => {
    const row = scroll.current?.querySelector<HTMLElement>('[data-on="1"]');
    const box = scroll.current;
    if (!row || !box) return;
    /* the list scrolls, never the page */
    if (row.offsetTop < box.scrollTop) box.scrollTop = row.offsetTop;
    else if (row.offsetTop + row.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTop = row.offsetTop + row.offsetHeight - box.clientHeight;
  }, [cur.symbol]);
  const { data, error, again } = useLkmChart(runKey + cur.symbol, chartPath(cur.symbol, variant));
  const chart = isLkmChart(data) ? data : null;
  const line = useMemo(() => ({ price: cur.invalidation, label: 'INVALIDATION' }), [cur.invalidation]);
  const episode = useMemo(() => ({ merge_date: cur.merge_date, turn_date: cur.turn_date }), [cur.merge_date, cur.turn_date]);
  const names = lkmIntradayWindow(list.map((r) => r.symbol), cur.symbol);
  return (
    <div className="lkm-book" data-testid="lkm-book">
      <section className="lkm-pane" aria-label="Names">
        <div className="lkm-list" ref={scroll} data-testid="lkm-list">
          {list.map((r) => (
            <div key={r.symbol} className={`lkm-row${r === cur ? ' is-on' : ''}`} data-on={r === cur ? '1' : undefined} data-testid={`lkm-row-${r.symbol}`}>
              <b><SymbolLink symbol={r.symbol} tap /></b>
              <button type="button" className="lkm-pick" aria-pressed={r === cur} aria-label={`Show the ${r.symbol} chart`} onClick={() => onSel(r.symbol)}>
                <span className="lkm-tags"><Tags r={r} /></span>
                <span>Gap {fixed(r.gap_pct, 2, '%')} · {fixed(r.gap_atr)} ranges · dwell {r.dwell ?? LKM_UNKNOWN}</span>
              </button>
            </div>
          ))}
        </div>
      </section>
      <section className="lkm-pane" aria-label="Chart">
        <h2 className="lkm-title"><SymbolLink symbol={cur.symbol} /> <Tags r={cur} /></h2>
        <div className="lkm-line">
          <span className="lkm-set" role="group" aria-label="Chart view">
            <button type="button" className={`ggw-btn${zoom ? '' : ' is-on'}`} aria-pressed={!zoom} onClick={() => setZoom(false)}>1Y · D</button>
            <button type="button" className={`ggw-btn${zoom ? ' is-on' : ''}`} aria-pressed={zoom} onClick={() => setZoom(true)}>Zoom 80</button>
            <MarksButton on={allMarks} onToggle={flipMarks} />
          </span>
          <button type="button" className="ggw-btn" disabled={at <= 0} onClick={() => onSel(list[at - 1].symbol)}>Previous</button>
          <button type="button" className="ggw-btn" disabled={at >= list.length - 1} onClick={() => onSel(list[at + 1].symbol)}>Next</button>
          <IntradayButton names={names} checking={checking} onIntraday={onIntraday} />
        </div>
        {chart ? <LkmBigChart key={cur.symbol} chart={chart} zoom={zoom} line={line} episode={episode} allMarks={allMarks} /> : <ChartNote data={data} error={error} onAgain={again} />}
        <ReadOut r={cur} />
      </section>
    </div>
  );
}

function IntradayButton({ names, checking, onIntraday }: { names: string[]; checking: boolean; onIntraday: (symbols: string[]) => void }) {
  return (
    <button type="button" className="ggw-btn" disabled={checking || !names.length} title={names.join(', ')} onClick={() => onIntraday(names)}>
      {checking ? 'Checking…' : `Intraday check, ${names.length} name${names.length === 1 ? '' : 's'}`}
    </button>
  );
}

function ReadOut({ r }: { r: LkmRow }) {
  const c = r.context ?? {};
  const facts: [string, string][] = [
    ['Gap now', `${fixed(r.gap_pct, 2, '%')} · ${fixed(r.gap_atr)} ranges`],
    ['Gap 5 bars ago', `${fixed(r.gap_pct_5ago, 2, '%')} · ${fixed(r.gap_atr_5ago)} ranges`],
    ['Dwell', r.dwell == null ? LKM_UNKNOWN : `${r.dwell} of 5 bars`],
    ['Close', price(r.close)],
    ['Invalidation', r.state === 'watch' ? 'none while on watch' : price(r.invalidation)],
    ['Bar', `${r.bar_date}${r.stale ? ' (stale)' : ''}`],
    ['Merge since', r.merge_date ?? LKM_UNKNOWN],
    ['Turn since', r.state === 'watch' ? 'no turn yet' : r.turn_date ?? LKM_UNKNOWN],
    ['Price and 50 EMA', sideWord(c.e50_side)],
    ['21 sessions vs QQQ', signed(c.rs_qqq_21, 1, '%')],
    ['Volume, 3 vs 50 bars', fixed(c.vol_ratio_3_50, 2, '×')],
    ['Former runner', yesNo(c.former_runner)],
    ['Dollar volume, 50 bars', dollars(c.avg_dollar_vol_50)],
    ['Sector', c.sector ?? LKM_UNKNOWN],
  ];
  const slopes = [['9 EMA', r.slopes?.e9, ['1', '3', '5']], ['21 EMA', r.slopes?.e21, ['1', '3', '5']], ['50 EMA', r.slopes?.e50, ['5']]] as const;
  return (
    <div className="lkm-read" data-testid="lkm-read">
      <dl>{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <table className="lkm-table" aria-label="Slopes, % a bar">
        <thead><tr><th>Slope, % a bar</th><th>1 bar</th><th>3 bars</th><th>5 bars</th></tr></thead>
        <tbody>{slopes.map(([name, s, served]) => (
          <tr key={name}><th scope="row">{name}</th>{(['1', '3', '5'] as const).map((n) => (
            <td key={n}>{(served as readonly string[]).includes(n) ? signed((s as Record<string, number | null> | undefined)?.[n]) : '·'}</td>
          ))}</tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function Grid({ list, onOpen, runKey, variant, checking, onIntraday }: ListProps & { onOpen: (s: string) => void }) {
  const [per, setPer] = useState<GgwLayout>(9);
  const [want, setPage] = useState(0);
  const phone = usePhone();
  const head = useRef<HTMLDivElement>(null);
  const grid = useRef<HTMLDivElement>(null);
  const pages = ggwPageCount(list.length, per);
  const page = ggwClampPage(want, list.length, per);
  const shown = list.slice(page * per, page * per + per);
  const rowH = useGgwFitRows(grid, head, phone, `${per}|${shown.length}`, GGW_LAYOUTS[per].rows);
  const style = { '--lkm-cols': GGW_LAYOUTS[per].cols, ...(rowH ? { '--lkm-row-h': `${rowH}px` } : {}) } as CSSProperties;
  return (
    <div className="ggw-board" data-testid="lkm-gridview">
      <div className="lkm-line" ref={head}>
        {phone ? null : <GgwLayoutPick layout={per} onPick={(l) => { setPer(l); setPage(0); }} testidPrefix="lkm-per" />}
        <IntradayButton names={shown.map((r) => r.symbol)} checking={checking} onIntraday={onIntraday} />
      </div>
      <GgwPager rows={shown} onPage={() => false} paged={pages > 1} cur={page} pages={pages} usePick={false} busy={false} removeLabel={null}
                onToggle={onOpen} onPrev={() => setPage(page - 1)} onNext={() => setPage(page + 1)} testidPrefix="lkm-pager" />
      <div className={`lkm-grid${rowH ? ' lkm-grid--fit' : ''}`} ref={grid} style={style} data-testid="lkm-grid">
        {shown.map((r) => (
          <article key={r.symbol} className="lkm-card" data-testid={`lkm-card-${r.symbol}`} onClick={() => onOpen(r.symbol)}>
            <p className="lkm-tags">
              <b><SymbolLink symbol={r.symbol} tap /></b> <Tags r={r} />
              <button type="button" className="ggw-btn lkm-open" onClick={(e) => { e.stopPropagation(); onOpen(r.symbol); }} aria-label={`Open ${r.symbol} in the book`}>Open</button>
            </p>
            <LkmMiniChart chartKey={runKey + r.symbol} path={chartPath(r.symbol, variant)} invalidation={r.invalidation}
                          mergeDate={r.merge_date} turnDate={r.turn_date} />
            <p className="lkm-dim">Gap {fixed(r.gap_pct, 2, '%')} · {fixed(r.gap_atr)} ranges · dwell {r.dwell ?? LKM_UNKNOWN} · close {price(r.close)}</p>
          </article>
        ))}
      </div>
    </div>
  );
}
