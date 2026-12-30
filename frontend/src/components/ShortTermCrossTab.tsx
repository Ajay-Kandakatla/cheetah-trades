/* ShortTermCrossTab — ✂️ Short-Term Cross on Chart Maps (2026-12-30, spec st_cross rev 2 §3.9). Ajay via Dot: a "research-only
 * Short-Term Cross view using cached closed daily EMA9 crossing EMA30 (primary), EMA9/21 earlier comparator".
 *
 * 🔴 OUTSIDE Gajjala's playbook. RESEARCH, NOT MEASURED, and the server ships it off. Display only: no alert, no lane, no order.
 * ONE read on mount (GET /chart-maps/short-term-cross); nothing is polled, "Check again" is a tap. Every cross, line and rule is
 * the server's; the page filters and sorts served values. All filters start off and are kept nowhere.
 *
 * The banner has no close button and is there in every state but `off`. A missing value reads "unknown". One tone for every
 * value: nothing here is coloured as good or bad. */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { API } from '../lib/apiBase';
import {
  STC_BANNER, STC_DROP_WORD, STC_NO_FILTERS, STC_PAIR_WORD, STC_PATH, STC_SPANS, STC_TEST_WORD, STC_TOGGLES, STC_UNKNOWN, stcAgo, stcDay,
  stcDollars, stcFilter, stcNextSort, stcNum, stcPayload, stcSigned, stcSort, stcSpreadMax, stcYesNo,
  type StcFilters, type StcPair, type StcPayload, type StcRow, type StcSort, type StcSortKey, type StcStamp, type StcToggle,
} from '../lib/shortTermCross';
import { TickerLink } from './TickerLink';
import '../styles/shortTermCross.css';

const PAIRS: StcPair[] = ['x930', 'x921'];
const Ticker = ({ symbol }: { symbol: string }) => <TickerLink ticker={symbol} fromLabel="Short-Term Cross" showWatchlist={false} className="stc-sym" />;
const Sub = ({ children }: { children: ReactNode }) => <small className="stc-sub">{children}</small>;

function Cross({ at }: { at: StcStamp | null }) {
  return at ? <>{stcDay(at.date)}<Sub>{stcAgo(at.ago)}</Sub></> : <span className="stc-muted">none recent</span>;
}

function Pullback({ r }: { r: StcRow }) {
  const p = r.pullback;
  if (p.state === 'signal') return <>{stcDay(p.date)}<Sub>{stcAgo(p.ago)}</Sub></>;
  if (p.state === 'cross_lost') return <>cross lost</>;
  if (p.state !== 'none_yet') return <>{STC_UNKNOWN}</>;
  return p.failing.length === 0 ? <>not yet</> : (
    <details className="stc-wait">
      <summary aria-label={`${r.symbol}: healthy pullback not yet, what is missing`}>not yet</summary>
      <ul>{p.failing.map((f) => <li key={f}>{STC_TEST_WORD[f] ?? f}</li>)}</ul>
    </details>
  );
}

function Spread({ r }: { r: StcRow }) {
  const a = r.at_cross;
  const word = { narrowing: 'shrinking', widening: 'widening', same: 'unchanged' }[a.spread_state];
  return <>{stcNum(a.spread_pct, 2, '%')}<Sub>{word ? `${word}, was ${stcNum(a.spread_back_pct, 2, '%')}` : STC_UNKNOWN}</Sub></>;
}

const steep = (v: boolean | null): string => (v === null ? 'steep: cut-off not set' : v ? 'steep' : 'not steep');

type Col = { key: string; label: string; sort?: StcSortKey; num?: boolean; cell: (r: StcRow) => ReactNode };
const COLS: Col[] = [
  { key: 'x930', label: '9×30 cross', sort: 'x930', cell: (r) => <Cross at={r.crosses.x930} /> },
  { key: 'x921', label: '9×21 cross', sort: 'x921', cell: (r) => <Cross at={r.crosses.x921} /> },
  { key: 'pullback', label: 'Healthy pullback', sort: 'pullback', cell: (r) => <Pullback r={r} /> },
  {
    key: 'slope', label: 'EMA9 slope, % a session', sort: 'slope', num: true, cell: (r) => (
      <>{stcSigned(r.at_cross.slope['9'])}<Sub>{steep(r.aggressive)}</Sub></>
    ),
  },
  {
    key: 'slopes', label: 'EMA21, 30, 50 slope', num: true, cell: (r) => (
      <>{STC_SPANS.slice(1).map((s) => <span key={s} className="stc-each">{s}: {stcSigned(r.at_cross.slope[s])}</span>)}</>
    ),
  },
  {
    key: 'rising', label: 'Rising', cell: (r) => (
      <>
        <span className="stc-each">{r.at_cross.pair ? STC_PAIR_WORD[r.at_cross.pair] : 'both'}: {stcYesNo(r.at_cross.both_rising)}</span>
        <span className="stc-each">9, 21, 50: {stcYesNo(r.at_cross.all_rising)}</span>
      </>
    ),
  },
  { key: 'spread', label: '9/21/50 spread', sort: 'spread', num: true, cell: (r) => <Spread r={r} /> },
  { key: 'macd', label: 'MACD line', sort: 'macd', num: true, cell: (r) => stcSigned(r.at_cross.macd_line) },
  { key: 'vs_qqq', label: 'Over QQQ, points', sort: 'vs_qqq', num: true, cell: (r) => stcSigned(r.at_cross.vs_qqq, 1) },
  { key: 'vs_industry', label: 'Over its industry, points', sort: 'vs_industry', num: true, cell: (r) => stcSigned(r.at_cross.vs_industry, 1) },
  { key: 'industry', label: 'Industry', sort: 'industry', cell: (r) => (r.industry ? `SIC ${r.industry}` : 'no industry') },
  { key: 'close', label: 'Last close', sort: 'close', num: true, cell: (r) => (r.close === null ? STC_UNKNOWN : `$${stcNum(r.close)}`) },
  { key: 'adv50', label: 'Traded a day', sort: 'adv50', num: true, cell: (r) => stcDollars(r.adv50) },
  { key: 'adr20', label: 'Daily range', sort: 'adr20', num: true, cell: (r) => stcNum(r.adr20, 2, '%') },
];

function Head({ label, sort, cur, num, onSort }: {
  label: string; sort?: StcSortKey; cur: StcSort | null; num?: boolean; onSort: (k: StcSortKey) => void;
}) {
  const on = sort !== undefined && cur?.key === sort ? cur.dir : null;
  return (
    <th scope="col" className={num ? 'stc-num' : undefined} aria-sort={sort ? (on === 'asc' ? 'ascending' : on === 'desc' ? 'descending' : 'none') : undefined}>
      {sort ? (
        <button type="button" className="stc-th" onClick={() => onSort(sort)}>{label}{on ? (on === 'asc' ? ' ▲' : ' ▼') : ''}</button>
      ) : label}
    </th>
  );
}

function Fold({ p }: { p: Exclude<StcPayload, { status: 'off' }> }) {
  const n = (v: number | null) => v ?? STC_UNKNOWN;
  const dropped = Object.entries(p.counts?.dropped ?? {}).filter(([, k]) => k > 0);
  return (
    <details className="stc-fold" data-testid="stc-fold">
      <summary>How this is read</summary>
      <p>A name is here when its EMA{n(p.params.fast)} closed over its EMA{n(p.params.slow)} or its EMA{n(p.params.slow_alt)}, or had its first
        healthy pullback after a {STC_PAIR_WORD.x930} cross, in the last {n(p.params.window)} closed sessions.</p>
      <p>Slope, rising, spread, MACD and strength are of the CROSS day, on the {STC_PAIR_WORD.x930} cross when there is one. Last close, traded a
        day, daily range and the pullback are of the last closed session. Who counts (type, price, dollars
        traded, enough bars) is read at the last close, not on the cross day.</p>
      <p>Slopes and the spread look back {n(p.params.k)} sessions. Strength is the {n(p.params.rs_sessions)}-session return minus that
        of <Ticker symbol="QQQ" />, and minus the middle name of the same industry (first two SIC digits).</p>
      <p>The healthy pullback is our own move of Kell&apos;s pullback test to the 9 and 30 EMAs. It is read on the {STC_PAIR_WORD.x930} cross only.</p>
      {dropped.length > 0 ? (
        <><p>Left out:</p><ul data-testid="stc-dropped">{dropped.map(([k, c]) => <li key={k}>{c.toLocaleString('en-US')}: {STC_DROP_WORD[k] ?? k}</li>)}</ul></>
      ) : null}
    </details>
  );
}

function Filters({ f, set }: { f: StcFilters; set: (f: StcFilters) => void }) {
  const flip = (k: StcToggle) => {
    const on = new Set(f.on);
    if (!on.delete(k)) on.add(k);
    set({ ...f, on });
  };
  const bad = stcSpreadMax(f.spread).bad;
  return (
    <div className="stc-filters" role="group" aria-label="Filters" data-testid="stc-filters">
      {PAIRS.map((k) => (
        <button key={k} type="button" className="stc-chip" aria-pressed={f.pair === k} onClick={() => set({ ...f, pair: f.pair === k ? null : k })}>
          {STC_PAIR_WORD[k]} only
        </button>
      ))}
      {STC_TOGGLES.map((t) => (
        <button key={t.key} type="button" className="stc-chip" aria-pressed={f.on.has(t.key)} onClick={() => flip(t.key)}>{t.label}</button>
      ))}
      <label className="stc-box">
        9/21/50 spread at most
        <input type="text" inputMode="decimal" size={5} value={f.spread} aria-invalid={bad} onChange={(e) => set({ ...f, spread: e.target.value })} /> %
      </label>
      {bad ? <span className="stc-warn" role="status">Not a number, so the spread is not filtered.</span> : null}
    </div>
  );
}

function Table({ rows, sort, onSort }: { rows: StcRow[]; sort: StcSort | null; onSort: (k: StcSortKey) => void }) {
  return (
    <div className="stc-wrap" role="region" tabIndex={0} aria-label="Short-Term Cross, table">
      <table className="stc-table">
        <thead>
          <tr>
            <Head label="Symbol" sort="symbol" cur={sort} onSort={onSort} />
            {COLS.map((c) => <Head key={c.key} label={c.label} sort={c.sort} num={c.num} cur={sort} onSort={onSort} />)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.symbol} data-testid={`stc-row-${r.symbol}`}>
              <th scope="row"><Ticker symbol={r.symbol} /><Sub>{r.name ?? 'name unknown'}</Sub></th>
              {COLS.map((c) => <td key={c.key} data-col={c.key} className={c.num ? 'stc-num' : undefined}>{c.cell(r)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ShortTermCrossTab() {
  const [p, setP] = useState<StcPayload | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(true);
  const [filters, setFilters] = useState<StcFilters>(STC_NO_FILTERS);
  const [sort, setSort] = useState<StcSort | null>(null);
  const live = useRef(true);

  const ask = useCallback(async () => {
    setBusy(true);
    let got: StcPayload | null = null;
    try {
      const r = await fetch(`${API}${STC_PATH}`, { credentials: 'include', cache: 'no-store' });
      got = r.ok ? stcPayload(await r.json()) : null;
    } catch {
      got = null;
    }
    if (!live.current) return;
    if (got) setP(got);
    setFailed(got === null);
    setBusy(false);
  }, []);
  useEffect(() => {
    live.current = true;
    void ask();
    return () => { live.current = false; };
  }, [ask]);

  const all = p && p.status === 'ready' ? p.rows : null;
  const shown = useMemo(() => stcSort(stcFilter(all ?? [], filters), sort), [all, filters, sort]);
  const again = <button type="button" className="stc-chip" disabled={busy} onClick={() => void ask()}>Check again</button>;

  if (p?.status === 'off') return <div className="stc-board" data-state="off"><p className="stc-muted" role="status">This view is off.</p></div>;

  const banner = <p className="stc-banner" role="note" data-testid="stc-banner">{p ? p.banner : STC_BANNER}</p>;
  if (!p || p.status !== 'ready') {
    const state = failed || p?.status === 'error' ? 'error' : p ? 'building' : 'loading';
    return (
      <div className="stc-board" data-state={state} aria-busy={busy}>
        {banner}
        {state === 'loading' ? <p className="stc-muted" role="status">Loading…</p> : null}
        {state === 'building' ? <p className="stc-line" role="status">The list is being built from the saved closes. {again}</p> : null}
        {state === 'error' ? <p className="stc-line stc-warn" role="alert">The list could not be read. It is not known which names crossed. {again}</p> : null}
      </div>
    );
  }

  const total = p.rows.length;
  const late = p.expected_as_of !== null && p.as_of !== p.expected_as_of;
  return (
    <div className="stc-board" data-state="ready" aria-busy={busy}>
      {banner}
      <p className="stc-line" data-testid="stc-as-of">Closed daily bars through {stcDay(p.as_of)}.</p>
      {late ? <p className="stc-line stc-warn" role="status" data-testid="stc-late">The last closed session is {stcDay(p.expected_as_of)}. This list is older. {again}</p> : null}
      {failed ? <p className="stc-line stc-warn" role="alert" data-testid="stc-unread">The new read failed. This is the answer before it.</p> : null}
      <Fold p={p} />
      <Filters f={filters} set={setFilters} />
      <p className="stc-line" role="status" data-testid="stc-shown">{shown.length} of {total} shown, {total - shown.length} hidden by the filters.</p>
      <p className="stc-line stc-muted" data-testid="stc-order">
        {sort ? 'Your sort. A missing value is last.' : 'Newest cross first, then the steeper EMA9.'} The order is not measured.
      </p>
      {total === 0 ? <p className="stc-line">No name crossed in this window.</p>
        : shown.length === 0 ? <p className="stc-line">The filters hide every name.</p>
          : <Table rows={shown} sort={sort} onSort={(k) => setSort((s) => stcNextSort(s, k))} />}
    </div>
  );
}
