/* Daily Gainers: one ranked row, and one name that could not be ranked (2026-12-29). The ticker is the link to its SEPA page;
 * "Charts" is the only other control. Green and red mark a block as intact or broken and nothing else, always beside the served
 * words; amber is unknown or flagged. A missing number is left out. */
import { useId, useState } from 'react';
import { SymbolLink } from './SymbolLink';
import { DailyGainersChart } from './DailyGainersChart';
import { WATCH_LIST_LABEL } from '../lib/cardLinks';
import { shortVol } from '../lib/chartMaps';
import { DG_WORDS, dgMark, dgPct, dgPx, type DgChip, type DgHeld, type DgRow } from '../lib/dailyGainers';

const Ticker = ({ symbol }: { symbol: string }) => <b className="cw-sym"><SymbolLink symbol={symbol} fromLabel={WATCH_LIST_LABEL} tap /></b>;
const Chips = ({ chips }: { chips: DgChip[] }) => (
  <>{chips.map((c) => <span key={c.key} className={`dg-chip${c.tone === 'warn' ? ' cw-warn' : ''}`} title={c.title ?? undefined}>{c.text}</span>)}</>
);

export function DailyGainersRow({ r }: { r: DgRow }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const mark = r.zone_line ? dgMark(r.zone_line.status) : null;
  return (
    <li className="cw-row dg-row" data-testid={`dg-row-${r.symbol}`}>
      <div className="cw-row-line">
        <span className="dg-rank">{r.rank}</span>
        <Ticker symbol={r.symbol} />
        {r.chg_pct != null ? <b className="dg-num">{dgPct(r.chg_pct)}</b> : null}
        {r.close != null ? <span className="dg-num">${dgPx(r.close)}</span> : null}
        {r.dollar_vol != null ? <span className="dg-num">${shortVol(r.dollar_vol)}</span> : null}
        <Chips chips={r.chips} />
        <button type="button" className="cw-btn dg-charts" aria-expanded={open} aria-controls={id} aria-label={`${r.symbol} ${DG_WORDS.charts}`}
                onClick={() => setOpen((o) => !o)}>{DG_WORDS.charts}</button>
      </div>
      {r.zone_line ? (
        <p className="dg-zone" data-status={r.zone_line.status} title={r.zone_line.text} data-testid={`dg-zone-${r.symbol}`}>
          {mark ? <span className="dg-mark" aria-hidden>{mark} </span> : null}{r.zone_line.text}
        </p>
      ) : null}
      {r.profile_line ? <p className="cw-meta dg-num">{r.profile_line}</p> : null}
      <div id={id} hidden={!open}>{open ? <DailyGainersChart symbol={r.symbol} /> : null}</div>
    </li>
  );
}

export function DailyGainersHeld({ r }: { r: DgHeld }) {
  return (
    <li className="cw-row cw-row-line" data-testid={`dg-held-${r.symbol}`}>
      <Ticker symbol={r.symbol} />
      {r.close != null ? <span className="dg-num">${dgPx(r.close)}</span> : null}
      {r.chg_pct != null ? <span className="dg-num">{dgPct(r.chg_pct)}</span> : null}
      {r.reason_text ? <span className="cw-muted">{r.reason_text}</span> : null}
      <Chips chips={r.chips} />
    </li>
  );
}
