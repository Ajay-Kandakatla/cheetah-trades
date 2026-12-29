/* 🔥 Hot Sectors drilldown: the four EMA 9 / 21 / 50 reads of the group's names and of its sector ETF (Ajay via Dot
 * 2026-12-28). Drawn BESIDE the existing return windows; it changes no chip, no rank, no colour and no row of the table.
 * ONE request for the whole drilldown (never one per name), sent once when the panel opens. Off, a failed read or an answer
 * that is not this payload draws nothing. Facts only. */
import { useEffect, useState } from 'react';
import { EmaFourReads } from './EmaFourReads';
import { API } from '../lib/apiBase';
import { parseEmaReads, type EmaReads } from '../lib/emaFourReads';
import '../styles/emaFourReads.css';

export const HOT_EMA_READS_PATH = '/rotation/ema-reads';
type Many = {
  as_of: string | null; basis_text: string; asked: number; read: number; not_read: number; etf: string | null; etf_note: string | null;
  split_list_read: boolean; fault_text: string | null; state: 'ok' | 'unavailable'; reads: Record<string, EmaReads>;
};

export function parseManyEmaReads(x: unknown): Many | null {
  if (!x || typeof x !== 'object' || Array.isArray(x)) return null;
  const o = x as Record<string, unknown>;
  if (o.state !== 'ok' && o.state !== 'unavailable') return null;
  const reads: Record<string, EmaReads> = {};
  const raw = o.reads && typeof o.reads === 'object' && !Array.isArray(o.reads) ? (o.reads as Record<string, unknown>) : {};
  for (const [k, v] of Object.entries(raw)) {
    const r = parseEmaReads(v);
    if (r) reads[k] = r;
  }
  const n = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : 0);
  const s = (v: unknown) => (typeof v === 'string' && v.trim() ? v : null);
  return {
    state: o.state, as_of: s(o.as_of), basis_text: s(o.basis_text) ?? 'daily completed bars', asked: n(o.asked), read: n(o.read),
    not_read: Array.isArray(o.not_read) ? o.not_read.length : 0, etf: s(o.etf), etf_note: s(o.etf_note),
    split_list_read: o.split_list_read === true, fault_text: s(o.fault_text), reads,
  };
}

export function HotSectorEmaReads({ symbols, sector }: { symbols: string[]; sector?: string | null }): JSX.Element | null {
  const [data, setData] = useState<Many | null>(null);
  const key = symbols.join(',');
  useEffect(() => {
    let alive = true;
    setData(null);
    if (!key) return () => { alive = false; };
    const q = new URLSearchParams({ symbols: key });
    if (sector) q.set('sector', sector);
    fetch(`${API}${HOT_EMA_READS_PATH}?${q.toString()}`, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => { if (alive) setData(parseManyEmaReads(j)); })
      .catch(() => { if (alive) setData(null); });
    return () => { alive = false; };
  }, [key, sector]);
  if (!data) return null;
  const names = symbols.filter((s) => data.reads[s]);
  return (
    <section className="hser" data-testid="hot-ema-reads" aria-label="EMA 9, 21 and 50 reads">
      <h3 className="hser-title">EMA 9 / 21 / 50 reads</h3>
      <p className="efr-note" data-testid="hot-ema-reads-basis">
        {data.basis_text}{data.as_of ? ` as of ${data.as_of}` : ''} · beside the return windows above, never part of them
        {data.state === 'ok' ? ` · ${data.read} of ${data.asked} names read` : ''}
        {data.not_read ? ` · ${data.not_read} not read (one request is capped)` : ''}
        {data.state === 'ok' && !data.split_list_read ? ' · split list not read' : ''}
      </p>
      {data.fault_text ? <p className="efr-unknown" role="status" data-testid="hot-ema-reads-fault">{data.fault_text}</p> : null}
      {data.etf && data.reads[data.etf] ? (
        <div className="hser-row" data-testid="hot-ema-reads-etf">
          <b>Sector ETF {data.etf}</b>
          <EmaFourReads reads={data.reads[data.etf]} id={`hser-etf-${data.etf}`} label={`sector ETF ${data.etf}`} />
        </div>
      ) : data.etf_note ? <p className="efr-note" data-testid="hot-ema-reads-etf-note">Sector ETF: {data.etf_note}</p> : null}
      {names.length ? (
        <details className="hser-names" data-testid="hot-ema-reads-names">
          <summary>Members: {names.length}</summary>
          <ul className="hser-list">
            {names.map((s) => (
              <li key={s} className="hser-row" data-testid={`hot-ema-reads-${s}`}>
                <b>{s}</b>
                <EmaFourReads reads={data.reads[s]} id={`hser-${s}`} label={s} />
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}
