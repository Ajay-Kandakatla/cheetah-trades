/* 🥇 Luk tier boxes (Ajay via Dot 2026-12-28): "three visual boxes on the Luk page and Luk section of the shared Watch List:
 * Leading / Mediocre / Lagging, organized by sector/theme (sector ETF context alongside its member stocks)".
 * DISPLAY ONLY. One GET on mount, and this file opens no poll and no stream. Off or unreadable → nothing is drawn and nothing else on the page
 * changes. A box is the server's tier (daily close against the 50 and 150 EMA); the sector ETF's tier is printed beside the
 * sector and never moves a stock. Every ticker is a link to its SEPA page; a sector shows its first names and the rest
 * are one tap away, never dropped. Names with no provable tier are listed apart with the reason.
 * 2026-12-30 (Ajay via Dot): the daily close is history and carries its date; the price of today sits on its own dated lines
 * under the row (<LukTierNow>, words from lib/lukTierNow through useLukTierNow). It never changes a box, an order or a count. */
import { memo, useEffect, useId, useMemo, useState } from 'react';
import { EmaFourReads } from './EmaFourReads';
import { LukTierNow } from './LukTierNow';
import { SymbolLink } from './SymbolLink';
import { useLukTierNow, type NowStamped } from '../hooks/useLukTierNow';
import { API } from '../lib/apiBase';
import {
  LTB_LIST_WORD, LUK_TIER_BOXES_PATH, ltbClose, ltbDay, ltbEtfDaily, ltbEtfLine, ltbPct, ltbPrior, ltbRows, parseTierBoxes, type LtbBox,
  type LtbPayload, type LtbRow, type LtbSector,
} from '../lib/lukTierBoxes';
import type { NowView } from '../lib/lukTierNow';
import '../styles/lukTierBoxes.css';

type Views = ReadonlyMap<string, NowView>;
const NO_ROWS: readonly LtbRow[] = Object.freeze([]);

const Row = memo(function Row({ r, v, fromLabel }: { r: LtbRow; v?: NowView; fromLabel?: string }) {
  const prior = ltbPrior(r);
  const lists = r.lists.map((l) => LTB_LIST_WORD[l] ?? l).join(', ');
  return (
    <li className="ltb-row" data-testid={`ltb-row-${r.symbol}`}>
      <span className="ltb-sym"><SymbolLink symbol={r.symbol} fromLabel={fromLabel} tap testid={`ltb-link-${r.symbol}`} /></span>
      <span className="ltb-nums">
        <span data-testid={`ltb-close-${r.symbol}`}>{ltbClose(r)}</span>
        <span title="daily close against the 50 EMA">50: {ltbPct(r.vs50_pct)}</span>
        <span title="daily close against the 150 EMA">150: {ltbPct(r.vs150_pct)}</span>
      </span>
      <span className="ltb-notes">
        {r.boundary ? <span className="ltb-chip ltb-warn" data-testid={`ltb-boundary-${r.symbol}`}>{r.boundary}</span> : null}
        {prior ? <span className={r.direction === 'same' ? 'ltb-chip ltb-faint' : 'ltb-chip ltb-moved'} data-testid={`ltb-prior-${r.symbol}`}>{prior}</span> : null}
        {r.theme ? <span className="ltb-chip">theme: {r.theme}</span> : null}
        {lists ? <span className="ltb-chip ltb-faint">{lists}</span> : null}
        {r.reason_text ? <span className="ltb-chip ltb-warn">{r.reason_text}</span> : null}
        {r.tier === null && r.as_of ? <span className="ltb-chip ltb-faint">bar of {ltbDay(r.as_of)}</span> : null}
      </span>
      {r.reads ? <span className="ltb-reads"><EmaFourReads reads={r.reads} id={`ltb-reads-${r.symbol}`} label={r.symbol} /></span> : null}
      {v ? <LukTierNow v={v} id={r.symbol} /> : null}
    </li>
  );
});

function Sector({ s, box, focusN, views, fromLabel }: { s: LtbSector; box: LtbBox; focusN: number; views: Views; fromLabel?: string }) {
  const [all, setAll] = useState(false);
  const id = useId();
  const shown = all ? s.names : s.names.slice(0, focusN);
  const hidden = s.names.length - focusN;
  const etf = ltbEtfLine(s);
  const daily = ltbEtfDaily(s);
  return (
    <div className="ltb-sec" data-testid={`ltb-sec-${box.tier}-${s.sector}`} data-mismatch={s.mismatch ? '1' : '0'}>
      <div className="ltb-sec-head">
        <span className="ltb-sec-name">{s.sector}</span>
        <span className="ltb-count">{s.n}</span>
        {etf ? (
          <span className="ltb-etf" data-etf-tier={s.etf_tier ?? 'unknown'} data-testid={`ltb-etf-${box.tier}-${s.sector}`}>
            <span className="ltb-faint">sector ETF </span>{etf}{daily ? ` · ${daily}` : ''}
          </span>
        ) : null}
      </div>
      {s.etf && s.etf_reads ? <EmaFourReads reads={s.etf_reads} id={`ltb-etf-reads-${box.tier}-${s.sector}`} label={`sector ETF ${s.etf}`} /> : null}
      <ul className="ltb-rows" id={id}>
        {shown.map((r) => <Row key={r.symbol} r={r} v={views.get(r.symbol)} fromLabel={fromLabel} />)}
      </ul>
      {hidden > 0 ? (
        <button type="button" className="ltb-more" aria-expanded={all} aria-controls={id} onClick={() => setAll((v) => !v)}
                data-testid={`ltb-more-${box.tier}-${s.sector}`}>
          {all ? `Show first ${focusN}` : `Show all ${s.names.length} (${hidden} more)`}
        </button>
      ) : null}
    </div>
  );
}

function Box({ box, focusN, views, fromLabel }: { box: LtbBox; focusN: number; views: Views; fromLabel?: string }) {
  const id = useId();
  return (
    <section className="ltb-box" data-tier={box.tier} data-testid={`ltb-box-${box.tier}`} aria-labelledby={id}>
      <h3 className="ltb-box-head" id={id}>
        <span>{box.label}</span> <span className="ltb-count" data-testid={`ltb-n-${box.tier}`}>{box.n}</span>
      </h3>
      {box.text ? <p className="ltb-faint ltb-box-text">{box.text}</p> : null}
      {box.sectors.length
        ? box.sectors.map((s) => <Sector key={s.sector} s={s} box={box} focusN={focusN} views={views} fromLabel={fromLabel} />)
        : <p className="ltb-faint" data-testid={`ltb-empty-${box.tier}`}>No name in this box.</p>}
    </section>
  );
}

export function LukTierBoxes({ fromLabel }: { fromLabel?: string }): JSX.Element | null {
  const [data, setData] = useState<LtbPayload | null>(null);
  const [own, setOwn] = useState<NowStamped | null>(null);
  useEffect(() => {
    let alive = true;
    fetch(`${API}${LUK_TIER_BOXES_PATH}`, { credentials: 'include', cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (!alive) return;
        setData(parseTierBoxes(j));
        setOwn(j?.now ? { raw: j.now, at: Date.now() } : null);
      })
      .catch(() => { if (alive) setData(null); });
    return () => { alive = false; };
  }, []);
  const rows = useMemo(() => (data ? ltbRows(data) : NO_ROWS), [data]);
  const { views, counts } = useLukTierNow(own, rows);
  if (!data) return null;
  return (
    <section className="ltb" data-testid="luk-tier-boxes" data-state={data.state} aria-label={data.title}>
      <header className="ltb-head">
        <h2 className="ltb-title">{data.title}</h2>
        {data.as_of ? <span className="ltb-faint" data-testid="ltb-asof">closed bars as of {data.as_of}</span> : null}
      </header>
      {data.coverage_text ? <p className="ltb-line" data-testid="ltb-coverage">{data.coverage_text}</p> : null}
      {data.source_text ? <p className="ltb-line ltb-faint" data-testid="ltb-source">Source: {data.source_text}</p> : null}
      {data.roster_text ? <p className="ltb-line ltb-faint" data-testid="ltb-roster">{data.roster_text}</p> : null}
      {counts ? <p className="ltb-line" data-testid="ltb-now-counts">{counts}</p> : null}
      {data.fault_text ? <p className="ltb-line ltb-warn" role="status" data-testid="ltb-fault">{data.fault_text}</p> : null}
      <details className="ltb-info">
        <summary>How a name gets its box</summary>
        {[data.rule_text, data.timing_note, data.order_note].filter(Boolean).map((t) => <p key={t} className="ltb-faint">{t}</p>)}
        <p className="ltb-faint" data-testid="ltb-sector-daily">Sector tiers are daily. No intraday sector momentum is stored, so none is shown.</p>
      </details>
      {data.state === 'ok' ? (
        <>
          <div className="ltb-cols" data-testid="ltb-cols">
            {data.boxes.map((b) => <Box key={b.tier} box={b} focusN={data.focus_n} views={views} fromLabel={fromLabel} />)}
          </div>
          {data.not_placed.length ? (
            <details className="ltb-out" data-testid="ltb-not-placed">
              <summary>Not placed: {data.not_placed.length} (no box is guessed)</summary>
              <ul className="ltb-rows">{data.not_placed.map((r) => <Row key={r.symbol} r={r} v={views.get(r.symbol)} fromLabel={fromLabel} />)}</ul>
            </details>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
