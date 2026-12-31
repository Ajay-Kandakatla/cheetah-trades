/* Screeners → Day Trading → Intraday Patterns: the market-wide scan on the 👀 Watch's cards (2026-12-31).
 *
 * Ajay 2026-12-31 (relayed): "redesign the newly deployed ... Intraday Patterns page ... to match the Gajjala Watch list
 * visually and functionally ... Keep all three independent tabs and full-market detection unfiltered by Gajjala eligibility."
 *
 * Reads only the scan's stored results and stored bars. A scan starts only from its button. The results are re-read every
 * 5 seconds only while a scan runs. TvcScopeContext is null here, so every chart is the House chart on the stored bars and
 * no TV chart (which would read a price feed) can mount. docs/patterns/intraday_patterns_watch_look_2026_12_31.md */
import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { useIpCharts } from '../hooks/useIpCharts';
import { GGW_DENSE, GGW_DENSE_ORDER, ggwDenseMaxCols, type GgwDense } from '../lib/ggwFrames';
import {
  IP_DASH, IP_SETUPS, ipPages, ipRunState, readIpLayout, saveIpLayout, type IpResult, type IpRow, type IpSetup,
} from '../lib/intradayPatterns';
import { ipResults, ipScan } from '../lib/intradayPatternsApi';
import { TvcScopeContext } from '../lib/tvcStore';
import { GgwLayoutPick, useGgwFitRows } from './GajjalaWatchLayout';
import { usePhone } from './GajjalaWatchTile';
import { IpCard } from './IpCard';
import { IP_RUN_WORD, IpCoverageStrip, IpStateBlock } from './IpStatus';
import { IpStretch } from './IpStretch';
import '../styles/ggwFrames.css';
import '../styles/intradayPatterns.css';

const NO_ROWS: IpRow[] = [];
/** The cards' ages move on this clock. It asks for nothing. */
const AGE_TICK_MS = 30_000;

/** The grid's width → how many readable columns fit (lib/ggwFrames owns the floor); null = no cap (not laid out). */
function useMaxCols(grid: React.RefObject<HTMLDivElement>, shown: boolean): number | null {
  const [cols, setCols] = useState<number | null>(null);
  useEffect(() => {
    const el = grid.current;
    if (!shown || !el) return;
    const measure = () => setCols(ggwDenseMaxCols(el.getBoundingClientRect().width, parseFloat(getComputedStyle(el).columnGap) || 0));
    measure();
    window.addEventListener('resize', measure);
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null;
    ro?.observe(el);
    return () => { window.removeEventListener('resize', measure); ro?.disconnect(); };
  }, [grid, shown]);
  return cols;
}

export function MarketwideIntradayPatterns() {
  const [setup, setSetup] = useState<IpSetup>('horizontal_fade');
  const [page, setPage] = useState(0);
  const [per, setPer] = useState<GgwDense>(readIpLayout);
  /* the last answer and the last failure, each with the view (tab, page, size) it belongs to */
  const [answer, setAnswer] = useState<{ view: string; setup: IpSetup; result: IpResult } | null>(null);
  const [failure, setFailure] = useState<{ view: string; text: string } | null>(null);
  const [scanError, setScanError] = useState('');
  const [starting, setStarting] = useState(false);
  const [reload, setReload] = useState(0);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [stretched, setStretched] = useState<string | null>(null);
  /* a Refresh is waiting for its answer: a good one also takes the old "could not be started" line away */
  const refreshing = useRef(false);
  const view = `${setup}|${page}|${per}`;

  useEffect(() => {
    let active = true, timer: number | undefined;
    const get = async () => {
      try {
        const result = await ipResults(setup, page * per, per);
        if (!active) return;
        setAnswer({ view, setup, result }); setFailure(null); setNowMs(Date.now());
        if (refreshing.current) { refreshing.current = false; setScanError(''); }
        /* a new run can hold fewer pages than the one he is on: go to its last page, which asks again */
        const last = ipPages(result.matched, per) - 1;
        if (page > last) { setPage(last); return; }
        if (result.status === 'running') timer = window.setTimeout(get, 5000);
      } catch (e) { if (active) setFailure({ view, text: String(e) }); }
    };
    get();
    return () => { active = false; if (timer != null) window.clearTimeout(timer); };
  }, [setup, page, per, view, reload]);

  useEffect(() => {
    const t = window.setInterval(() => setNowMs(Date.now()), AGE_TICK_MS);
    return () => window.clearInterval(t);
  }, []);

  const start = async () => {
    setStarting(true); setScanError('');
    try {
      await ipScan();
      setPage(0); setStretched(null); setAnswer(null); setFailure(null); setReload((n) => n + 1);
    } catch (e) { refreshing.current = false; setScanError(String(e)); }
    finally { setStarting(false); }
  };

  const run = answer?.result ?? null;                                   // the scan: the same for every tab
  const result = answer?.view === view ? answer.result : null;          // the rows: this tab, page and size only
  const error = failure?.view === view ? failure.text : '';
  const { state, zeroHits } = ipRunState(result, error);
  const ran = !!run && run.status !== 'not_run';
  const running = run?.status === 'running';
  const rows = result && result.status !== 'not_run' && Array.isArray(result.results) ? result.results : NO_ROWS;
  const lastGood = state === 'unavailable';
  /* the pager stays up while the next page of the same tab loads, so it keeps the keyboard */
  const matched = answer?.setup === setup ? answer.result.matched : null;
  const pages = ipPages(matched, per);

  const phone = usePhone();
  const gridRef = useRef<HTMLDivElement>(null);
  const headRef = useRef<HTMLDivElement>(null);
  const maxCols = useMaxCols(gridRef, rows.length > 0);
  const shape = GGW_DENSE[per];
  const cols = Math.min(shape.cols, maxCols ?? shape.cols);
  const fitKey = useMemo(() => ({ answer, failure }), [answer, failure]);
  const rowH = useGgwFitRows(gridRef, headRef, phone, fitKey, shape.rows);
  const fit = rowH != null;

  const symbols = useMemo(() => rows.map((r) => r.symbol), [rows]);
  const charts = useIpCharts(result?.run_id ?? '', symbols, gridRef);
  const { want } = charts;
  /* ⤢ stays open until he closes it: a stock a re-read moved off this page keeps the last row it was served with */
  const onPage = stretched ? rows.find((r) => r.symbol === stretched) ?? null : null;
  const lastRow = useRef<IpRow | null>(null);
  if (onPage) lastRow.current = onPage;
  const open = onPage ?? (stretched && lastRow.current?.symbol === stretched ? lastRow.current : null);
  const openSym = open?.symbol ?? null;
  /* asked for again on every answer (a no-op once known): a new run starts with no charts, and a stock that left the page
   * was dropped from the queue */
  useEffect(() => { if (openSym) want(openSym, true); }, [openSym, want, result?.run_id, symbols]);

  const go = (next: { setup?: IpSetup; page?: number; per?: GgwDense }) => {
    setStretched(null);
    if (next.setup) setSetup(next.setup);
    if (next.per) setPer(next.per);
    if (next.page != null) setPage(next.page);
  };
  const pagerRef = useRef<HTMLElement>(null);
  const turned = useRef<-1 | 0 | 1>(0);
  const turn = (d: -1 | 1) => { turned.current = d; go({ page: page + d }); };
  /* the button he used greys out on the first and the last page: the keyboard moves to the other one, not to <body> */
  useEffect(() => {
    const d = turned.current;
    turned.current = 0;
    const [prev, next] = Array.from(pagerRef.current?.querySelectorAll('button') ?? []);
    if (d === 1 && next?.disabled) prev.focus();
    if (d === -1 && prev?.disabled) next.focus();
  }, [page]);
  const step = useCallback((d: -1 | 1) => setStretched((cur) => {
    const i = symbols.indexOf(cur ?? '');
    if (cur == null) return cur;
    if (i < 0) return symbols[d === 1 ? 0 : symbols.length - 1] ?? cur;      // it left the page: walk in from the page's end
    return symbols[(i + d + symbols.length) % symbols.length];
  }), [symbols]);
  const close = useCallback(() => {
    setStretched(null);
    const cards = Array.from(gridRef.current?.querySelectorAll<HTMLElement>('[data-ip-symbol]') ?? []);
    cards.find((c) => c.dataset.ipSymbol === openSym)?.querySelector<HTMLElement>('.ggw-stretch-btn')?.focus();
  }, [openSym]);

  return (
    <TvcScopeContext.Provider value={null}>
      <section className="ggw-board ggw-dark ip-board" aria-label="Market-wide intraday pattern screener">
        <div className="ggw-head" ref={headRef}>
          <h1 className="ggw-title">Intraday Patterns</h1>
          <div className="ip-tabs" role="group" aria-label="Pattern">
            {IP_SETUPS.map(([key, name]) => (
              <button key={key} type="button" className={`ggw-btn ggw-layout-btn${key === setup ? ' is-on' : ''}`} aria-pressed={key === setup}
                      onClick={() => { if (key !== setup) go({ setup: key, page: 0 }); }}>
                {`${name} (${ran && run.counts ? run.counts[key] ?? 0 : IP_DASH})`}
              </button>
            ))}
          </div>
          <button type="button" className="ggw-btn" onClick={start} disabled={starting || running}>
            {starting ? 'Starting…' : running ? 'Scanning all stocks…' : 'Scan all stocks'}
          </button>
          <button type="button" className="ggw-btn" onClick={() => { refreshing.current = true; setReload((n) => n + 1); }}>Refresh</button>
          <GgwLayoutPick<GgwDense> layout={per} options={GGW_DENSE_ORDER} testidPrefix="ip-layout"
                                   onPick={(d) => { if (d !== per) { saveIpLayout(d); go({ per: d, page: Math.floor((page * per) / d) }); } }} />
          <details className="ggw-info">
            <summary aria-label="About this screener">ⓘ</summary>
            <p>All classified US common stocks and ADRs. No price, gap, minimum session volume, float, or Gajjala watchlist filter.</p>
            <p>Pattern geometry only; not Gajjala A+ signals. No trades or alerts.</p>
            <p>EMA 9, 21 and 50 and the volume columns are drawn on the bars the scan stored. Day gain and RVOL are not in the scan data.</p>
          </details>
        </div>
        {ran ? <IpCoverageStrip run={run} word={IP_RUN_WORD[ipRunState(run).state]} /> : null}
        {scanError ? <p className="ip-state" role="alert" data-state="scan_error">{`The scan could not be started. ${scanError}`}</p> : null}
        {run?.error ? <p className="ip-state" role="alert" data-state="run_error">{run.error}</p> : null}
        <IpStateBlock state={state} zeroHits={zeroHits} setup={setup} result={result} error={error} cards={rows.length} stopped={!!error && running} />
        {matched != null && ran && (matched > 0 || page > 0) ? (
          <nav className="ggw-pager" aria-label="Pages of matches" ref={pagerRef}>
            <button type="button" className="ggw-btn ggw-pager-btn" disabled={page === 0} onClick={() => turn(-1)}>Prev</button>
            <span className="ggw-pager-at" data-testid="ip-pager-at">{`page ${page + 1} of ${pages} · ${matched} matches`}</span>
            <button type="button" className="ggw-btn ggw-pager-btn" disabled={page + 1 >= pages} onClick={() => turn(1)}>Next</button>
          </nav>
        ) : null}
        {rows.length ? (
          <div className={`ggw-grid ggw-grid--cols${cols}${fit ? ' ggw-grid--fit' : ''}`} ref={gridRef} data-testid="ip-grid"
               data-stale={lastGood ? '1' : undefined} style={fit ? ({ '--ggw-row-h': `${rowH}px` } as CSSProperties) : undefined}>
            {rows.map((r) => (
              <IpCard key={r.symbol} row={r} entry={charts.get(r.symbol)} phone={phone} fit={fit} asOf={result?.as_of} nowMs={nowMs}
                      lastGood={lastGood} onStretch={setStretched} onRetry={charts.retry} />
            ))}
          </div>
        ) : null}
        {open ? (
          <IpStretch row={open} entry={charts.get(open.symbol)} asOf={result?.as_of} nowMs={nowMs} lastGood={lastGood}
                     onClose={close} onStep={rows.length > (onPage ? 1 : 0) ? step : null} onRetry={charts.retry} />
        ) : null}
      </section>
    </TvcScopeContext.Provider>
  );
}
