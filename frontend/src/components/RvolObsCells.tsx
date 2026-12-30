/* The relative-volume columns and lines, one set for BNF, Oversold and Explosive Growth (spec_rvol §3.7, 2026-12-30).
 * Display only: no sort, no chip, no control, no fetch of its own. Every word and level is served; lib/rvolObs.ts reads the
 * block. A board whose payload has no block mounts none of this. */
import { Fragment } from 'react';
import { TickerLink } from './TickerLink';
import { haDollars } from './HighAdrTab';
import { RVOL_NA, rvolCellView, rvolCrossed, rvolRead, type RvolBlock } from '../lib/rvolObs';
import '../styles/rvolObs.css';

/** The section key a board without sections is served under. */
export const RVOL_ALL = 'all';

export function RvolHeadCells({ block }: { block: RvolBlock }) {
  const c = block.columns;
  return (
    <>
      <th className="rvo-h" data-testid="rvo-th-rvol">{c.rvol}</th>
      <th className="rvo-h rvo-num" data-testid="rvo-th-turnover">{c.turnover}</th>
      <th className="rvo-h" data-testid="rvo-th-context">{c.context}</th>
      <th className="rvo-h rvo-num" data-testid="rvo-th-base">{c.base}</th>
    </>
  );
}

export function RvolCells({ block, symbol }: { block: RvolBlock; symbol: string }) {
  const r = rvolRead(block, symbol);
  const v = rvolCellView(r);
  const hover = v.hover ?? undefined;
  const context = r?.context_text ?? RVOL_NA;
  const base = r?.minute_text ?? RVOL_NA;
  return (
    <>
      <td className="rvo-cell rvo-vol" title={hover} data-testid={`rvo-vol-${symbol}`} data-state={v.ok ? 'ok' : RVOL_NA}>
        {v.ok ? (
          <>
            <span className="rvo-nums">
              <span className={v.priorMissing ? 'rvo-warn' : undefined}>{v.prior}</span>
              {' → '}<strong>{v.now}</strong>{v.delta ? ` ${v.delta}` : ''}
            </span>
            {v.mark ? <>{' · '}<strong className="rvo-mark">{v.mark}</strong></> : null}
            {v.notFinal ? <>{' · '}<span className="rvo-warn">{v.notFinal}</span></> : null}
            {v.half ? <>{' · '}<span className="rvo-warn">{v.half}</span></> : null}
          </>
        ) : <span className="rvo-warn">{v.naText}</span>}
        {(!v.ok || v.priorMissing) && v.hover ? <span className="sr-only"> {v.hover}</span> : null}
      </td>
      <td className="rvo-cell rvo-num" title={hover} data-testid={`rvo-turnover-${symbol}`}>
        {haDollars(v.ok ? r?.dollar_turnover : null)}
      </td>
      <td className="rvo-cell rvo-context" title={hover} data-testid={`rvo-context-${symbol}`}>
        <span className={context === RVOL_NA ? 'rvo-warn' : undefined}>{context}</span>
      </td>
      <td className="rvo-cell rvo-num" title={hover} data-testid={`rvo-base-${symbol}`}>
        <span className={base === RVOL_NA ? 'rvo-warn' : undefined}>{base}</span>
      </td>
    </>
  );
}

/** "Crossed … — down day, closed near the high: AAA · …" for one table; nothing when no shown name crossed. */
export function RvolCrossedLine({ block, section = RVOL_ALL, shown, fromLabel }: {
  block: RvolBlock; section?: string; shown: readonly string[]; fromLabel: string;
}) {
  const groups = rvolCrossed(block, section, shown);
  if (!groups.length) return null;
  return (
    <p className="rvo-line rvo-crossed" data-testid={`rvo-crossed-${section}`}>
      {block.crossedText ? <><strong>{block.crossedText}</strong>{' — '}</> : null}
      {groups.map((g, i) => (
        <Fragment key={`${g.context ?? ''}-${g.label}`}>
          {i > 0 ? ' · ' : ''}{g.label}:{' '}
          {g.symbols.map((s, j) => (
            <Fragment key={s}>
              {j > 0 ? ', ' : ''}
              <TickerLink ticker={s} fromLabel={fromLabel} showWatchlist={false} />
            </Fragment>
          ))}
        </Fragment>
      ))}
    </p>
  );
}

/** The board's one-line notes: what is not final yet, and why there is no same-time read. Or the served fault, alone. */
export function RvolNote({ block, fault }: { block: RvolBlock | null; fault: string | null }) {
  if (fault) return <p className="rvo-line rvo-dim" data-testid="rvo-fault">{fault}</p>;
  if (!block) return null;
  return (
    <>
      {block.settleText ? <p className="rvo-line rvo-warn" data-testid="rvo-settle">{block.settleText}</p> : null}
      {block.intradayText ? <p className="rvo-line rvo-dim" data-testid="rvo-intraday">{block.intradayText}</p> : null}
    </>
  );
}

/** The served method lines, for the board's own fold. */
export function RvolFoldLines({ block }: { block: RvolBlock }) {
  if (!block.lines.length) return null;
  return (
    <div data-testid="rvo-fold">
      {block.lines.map((t, i) => <p key={i} className="rvo-fold-line">{t}</p>)}
    </div>
  );
}
