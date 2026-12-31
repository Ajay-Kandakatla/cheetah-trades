import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { PatternChart } from './PatternChart';
import type { CmTile } from '../lib/chartMaps';
import type { ServedVolAvg } from '../lib/volumePane';

const SETUPS = [
  ['horizontal_fade', 'Horizontal Fade'],
  ['intraday_vcp', 'Intraday VCP'],
  ['reversal_squeeze', 'Reversal Squeeze'],
] as const;
type Setup = typeof SETUPS[number][0];
type Row = {
  symbol: string; status: string; frame: string; bar_as_of: string; price: number | null;
  trigger: number | null; stop: number | null; risk_pct: number | null; volume: number | null;
  cycles: number | null; entry_bar_t?: string; reason?: string; coverage?: string;
  criteria: { key: string; label: string; ok: boolean | null }[];
};
type Result = {
  run_id?: string; status: string; as_of?: string; session?: string; total?: number; done?: number;
  coverage?: Record<string, number>; counts?: Record<string, number>;
  matched: number; results: Row[]; error?: string;
};
type Charts = Record<string, Pick<CmTile, 'bars' | 'curves'> & { vol_avg?: ServedVolAvg | null }>;
const PAGE = 50;
const px = (v: number | null) => v == null ? '—' : '$' + v.toLocaleString(undefined, { maximumFractionDigits: 4 });
const fmt = (v: number | null) => v == null ? '—' : v.toLocaleString();
const color = (s: string) =>
  s === 'breakout' ? 'var(--positive, #22c55e)' : s === 'ready' ? '#22d3ee' :
  s === 'forming' ? '#fbbf24' : s === 'partial' ? '#94a3b8' : 'var(--negative, #ef4444)';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(API + path, { credentials: 'include', cache: 'no-store', ...options });
  if (!res.ok) throw new Error('Screener request failed (' + res.status + ')');
  return await res.json() as T;
}

function Expanded({ row, runId }: { row: Row; runId: string }) {
  const [charts, setCharts] = useState<Charts | null>(null);
  const [error, setError] = useState('');
  const [tf, setTf] = useState(row.frame);
  useEffect(() => {
    let active = true;
    setCharts(null); setError(''); setTf(row.frame);
    request<Charts>('/patterns/intraday/chart/' + encodeURIComponent(row.symbol) + '?run_id=' + encodeURIComponent(runId))
      .then(r => { if (active) setCharts(r); })
      .catch(e => { if (active) setError(String(e)); });
    return () => { active = false; };
  }, [row.symbol, row.frame, runId]);
  const chart = charts?.[tf];
  const lines: CmTile['lines'] = [];
  if (row.trigger != null) lines.push({ price: row.trigger, label: 'TRIGGER ' + px(row.trigger), tone: 'buy' });
  if (row.stop != null) lines.push({ price: row.stop, label: 'INVALIDATION ' + px(row.stop), tone: 'stop' });
  const tile: (CmTile & { vol_avg?: ServedVolAvg | null }) | undefined = chart ? {
    ...chart, symbol: row.symbol, href: '/sepa/' + encodeURIComponent(row.symbol),
    bands: [], lines, markers: [], stats: [], why: row.reason || '',
  } : undefined;
  return <div style={{ padding: 12 }}>
    <div role="group" aria-label="Chart timeframe">
      {['1m', '5m', '15m'].map(t => <button key={t} type="button" onClick={() => setTf(t)}
        aria-pressed={tf === t} disabled={!!charts && !charts[t]}>{t}</button>)}
      <span style={{ marginLeft: 12 }}>Pattern evaluated on {row.frame}; closed bars only</span>
    </div>
    {error && <p role="alert">{error}</p>}
    {!charts && !error && <p>Loading chart…</p>}
    {tile && <PatternChart tile={tile} height={340} chartOnly />}
    {charts && !tile && <p>No stored bars for this timeframe.</p>}
    <p>{row.reason}</p>
    <ul>{row.criteria.map(c => <li key={c.key} style={{ color: c.ok === true ? color('breakout') :
      c.ok === false ? color('stopped') : color('forming') }}>{c.ok === true ? '✓' : c.ok === false ? '✗' : '…'} {c.label}</li>)}</ul>
  </div>;
}

export function MarketwideIntradayPatterns() {
  const [setup, setSetup] = useState<Setup>('horizontal_fade');
  const [page, setPage] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [starting, setStarting] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true, timer: number | undefined;
    const get = async () => {
      try {
        const r = await request<Result>('/patterns/intraday/results?setup=' + setup + '&offset=' + page * PAGE + '&limit=' + PAGE);
        if (!active) return;
        setResult(r); setError('');
        if (r.status === 'running') timer = window.setTimeout(get, 5000);
      } catch (e) { if (active) setError(String(e)); }
    };
    get();
    return () => { active = false; if (timer != null) window.clearTimeout(timer); };
  }, [setup, page, reload]);
  const start = async () => {
    setStarting(true); setError('');
    try {
      await request('/patterns/intraday/scan', { method: 'POST' });
      setPage(0); setExpanded(null); setResult(null); setReload(n => n + 1);
    } catch (e) { setError(String(e)); }
    finally { setStarting(false); }
  };
  return <section aria-label="Market-wide intraday pattern screener">
    <h1>Intraday Patterns</h1>
    <p>All classified US common stocks and ADRs. No price, gap, minimum session volume, float, or Gajjala watchlist filter.
      Pattern geometry only; not Gajjala A+ signals. No trades or alerts.</p>
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
      <button onClick={start} disabled={starting || result?.status === 'running'}>{starting ? 'Starting…' :
        result?.status === 'running' ? 'Scanning all stocks…' : 'Scan all stocks'}</button>
      <button onClick={() => setReload(n => n + 1)}>Refresh results</button>
      {SETUPS.map(([key, name]) => <button key={key} aria-pressed={setup === key} onClick={() => {
        if (key !== setup) { setSetup(key); setPage(0); setExpanded(null); setResult(null); }
      }}>{name} ({result?.counts?.[key] ?? 0})</button>)}
    </div>
    {error && <p role="alert">{error}</p>}
    {result?.error && <p role="alert">{result.error}</p>}
    {result && result.status !== 'not_run' && <>
      <p><strong>{result.status.toUpperCase()}</strong> · {result.done ?? 0} / {result.total ?? '—'} attempted ·
        {' '}{result.session} session · scan cutoff {result.as_of ? new Date(result.as_of).toLocaleString('en-US', { timeZone: 'America/Chicago' }) + ' CT' : '—'}</p>
      <p>Read: {result.coverage?.read ?? 0} · No prior history: {result.coverage?.no_prior ?? 0} · No bars:
        {' '}{(result.coverage?.no_bars ?? 0) + (result.coverage?.no_closed_bars ?? 0)} · Failed: {result.coverage?.failed ?? 0}.
        {' '}Results are snapshots, not live execution quotes.</p>
    </>}
    {!result && !error && <p>Loading scan status…</p>}
    {result?.status === 'not_run' && <p>No scan yet. Select Scan all stocks to start a background market-wide sweep.</p>}
    {result && result.status !== 'not_run' && <div style={{ overflowX: 'auto' }}>
      <table style={{ width: '100%', textAlign: 'left', borderCollapse: 'collapse' }}>
        <thead><tr>{['Stock', 'Pattern state', 'Frame', 'Price', 'Trigger', 'Invalidation', 'Risk', 'Volume', 'Closed bar (ET)', 'Chart'].map(h =>
          <th key={h} style={{ padding: 8 }}>{h}</th>)}</tr></thead>
        <tbody>
          {result.results.map(row => <PatternRow key={row.symbol} row={row} runId={result.run_id || ''}
            expanded={expanded === row.symbol} toggle={() => setExpanded(expanded === row.symbol ? null : row.symbol)} />)}
        </tbody>
      </table>
      {!result.results.length && <p>{result.status === 'running' ? 'Still scanning. No matching rows yet.' :
        'No matching patterns in the bars read. Check the coverage above.'}</p>}
      <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
        <button disabled={page === 0} onClick={() => { setPage(p => p - 1); setExpanded(null); setResult(null); }}>Previous</button>
        <span>{result.matched} matches · page {page + 1}</span>
        <button disabled={(page + 1) * PAGE >= result.matched} onClick={() => { setPage(p => p + 1); setExpanded(null); setResult(null); }}>Next</button>
      </div>
    </div>}
  </section>;
}

function PatternRow({ row, expanded, toggle, runId }: { row: Row; expanded: boolean; toggle: () => void; runId: string }) {
  const cell = { padding: 8, borderBottom: '1px solid var(--border, #293141)' };
  return <>
    <tr>
      <td style={cell}><strong>{row.symbol}</strong></td>
      <td style={{ ...cell, color: color(row.status) }}>{row.status}{row.cycles != null ? ' · ' + row.cycles + ' contractions' : ''}{row.entry_bar_t && <small style={{ display: 'block' }}>Broke {row.entry_bar_t} ET</small>}{row.coverage === 'no_prior' && <small style={{ display: 'block' }}>Prior history missing</small>}</td>
      <td style={cell}>{row.frame}</td><td style={cell}>{px(row.price)}</td>
      <td style={cell}>{px(row.trigger)}</td><td style={cell}>{px(row.stop)}</td>
      <td style={cell}>{row.risk_pct == null ? '—' : row.risk_pct.toFixed(2) + '%'}</td>
      <td style={cell}>{fmt(row.volume)}</td><td style={cell}>{row.bar_as_of}</td>
      <td style={cell}><button aria-label={'Chart ' + row.symbol} aria-expanded={expanded} onClick={toggle}>{expanded ? 'Collapse' : 'Expand'}</button></td>
    </tr>
    {expanded && <tr><td colSpan={10}><Expanded row={row} runId={runId} /></td></tr>}
  </>;
}
