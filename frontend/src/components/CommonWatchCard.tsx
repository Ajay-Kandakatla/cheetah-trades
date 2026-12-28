/* 👀 Common Watch: one card, and the one-line row the Rows view and the folds share (2026-12-26, common_watch build
 * contract §6). The green A+ look belongs to a row that is confirmed on the clock right now and to nothing else. Every
 * word but the few in lib/commonWatch CW_WORDS is served. The ticker opens its SEPA page (2026-12-26). No button here adds, removes, sends or orders anything. */
import { memo, useId, useState } from 'react';
import { CommonWatchChart } from './CommonWatchChart';
import { SymbolLink } from './SymbolLink';
import { WATCH_LIST_LABEL } from '../lib/cardLinks';
import { CW_WORDS, cwArrow, cwAsOfText, cwCardId, cwPx, type CwRow } from '../lib/commonWatch';

const stampOf = (r: CwRow): string => `${r.setup_key}|${r.as_of ?? ''}`;
const dealBad = (r: CwRow): boolean => !!r.deal_status && /pending|completed/.test(r.deal_status);

const Sym = ({ r }: { r: CwRow }) => (
  <b className="cw-sym"><SymbolLink symbol={r.symbol} fromLabel={WATCH_LIST_LABEL} tap /></b>
);

function Setup({ r }: { r: CwRow }) {
  return (
    <>
      {r.playbook !== 'long_term' ? <span className="cw-side" role="img" aria-label={r.side}>{cwArrow(r.side)}</span> : null}
      {r.setup_words ? <span className="cw-setup">{r.setup_words}</span> : null}
      <span className="cw-state" data-state={r.state}>{r.state_label}</span>
    </>
  );
}

function Plan({ r }: { r: CwRow }) {
  if (r.trigger == null && r.stop == null) return null;      // a dip with no signal has no levels: no dashes for it
  return (
    <span className="cw-plan mono">
      {r.trigger_word} <b>{cwPx(r.trigger)}</b> · {r.stop_word} <b>{cwPx(r.stop)}</b>
      {r.risk_pct != null ? ` (${r.risk_pct.toFixed(1)}%)` : ''}
      {r.zone ? ` · zone ${cwPx(r.zone.lo)}–${cwPx(r.zone.hi)}` : ''}
    </span>
  );
}

const MARK = (ok: boolean | null): string => (ok === true ? '✓' : ok === false ? '✗' : '·');

export const CommonWatchCard = memo(function CommonWatchCard({ row: r, source, focused }: {
  row: CwRow; source: string; focused: boolean;
}) {
  const [open, setOpen] = useState(false);
  const more = useId();
  const asOf = cwAsOfText(r);
  const has = r.evidence.length || r.missing.length || r.unknown.length || r.also_setups.length || r.zone?.rule || r.plan_note;
  return (
    <article className="cw-card" id={cwCardId(source, r.symbol)} tabIndex={-1} data-testid={`cw-card-${source}-${r.symbol}`}
             data-state={r.state} data-top={r.is_top ? '1' : undefined} data-focus={focused ? '1' : undefined}
             aria-label={`${r.symbol} ${r.state_label}`}>
      <header className="cw-card-head">
        <Sym r={r} />
        <Setup r={r} />
        {r.is_top ? <span className="cw-chip">{CW_WORDS.topPick}</span> : null}
        {r.deal_text ? <span className={`cw-chip${dealBad(r) ? ' cw-warn' : ''}`}>{r.deal_text}</span> : null}
        {r.also.length ? <span className="cw-chip">also: {r.also.join(', ')}</span> : null}
        {has ? (
          <button type="button" className="cw-btn cw-more" aria-expanded={open} aria-controls={more}
                  aria-label={`${r.symbol} details`} onClick={() => setOpen((o) => !o)}>⋯</button>
        ) : null}
      </header>
      <CommonWatchChart chart={r.chart} symbol={r.symbol} stamp={stampOf(r)} state={r.state} />
      <div className="cw-lines">
        {r.trigger != null || r.stop != null ? <p><Plan r={r} /></p> : null}
        {r.exit_text ? <p>{r.exit_text}</p> : null}
        {r.why_not.length ? <p className="cw-muted" data-testid="cw-why">Not a top pick: {r.why_not.join(' · ')}</p> : null}
        {asOf ? <p className="cw-muted">as of {asOf}</p> : null}
      </div>
      {has ? (
        <div id={more} className="cw-lines cw-drawer" hidden={!open} data-testid="cw-drawer">
          {r.met != null && r.checks != null ? <p>{r.met} of {r.checks} checks met</p> : null}
          {r.evidence.length ? (
            <ul>{r.evidence.map((e) => <li key={e.key}>{MARK(e.ok)} {e.label}{e.value ? `: ${e.value}` : ''}</li>)}</ul>
          ) : null}
          {r.missing.length ? <p>Still needed: {r.missing.join(' · ')}</p> : null}
          {r.unknown.length ? <p className="cw-warn">Not known: {r.unknown.join(' · ')}</p> : null}
          {r.zone?.rule ? <p>Zone: {r.zone.rule}</p> : null}
          {r.also_setups.length ? <p>Other setups here: {r.also_setups.join(', ')}</p> : null}
          {r.plan_note ? <p>{r.plan_note}</p> : null}
        </div>
      ) : null}
    </article>
  );
});

/** One line. The ticker opens its SEPA page; the rest of a swing row with a chart opens the chart, every other row is text. */
export const CommonWatchRow = memo(function CommonWatchRow({ row: r, source, id, focused }: {
  row: CwRow; source: string; id?: string; focused?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const line = (
    <>
      <Setup r={r} />
      <Plan r={r} />
      {r.why_not.length ? <span className="cw-muted">{r.why_not.join(' · ')}</span> : null}
    </>
  );
  const opens = r.playbook !== 'day' && !!r.chart;
  return (
    <li className="cw-row" id={id} tabIndex={id ? -1 : undefined} data-testid={`cw-row-${source}-${r.symbol}`} data-state={r.state}
        data-focus={focused ? '1' : undefined}>
      <div className="cw-row-line">
        <Sym r={r} />
        {opens ? (
          <button type="button" className="cw-row-open" aria-expanded={open} onClick={() => setOpen((o) => !o)}
                  aria-label={`${r.symbol} chart: ${[r.setup_words, r.state_label].filter(Boolean).join(', ')}`}>{line}</button>
        ) : line}
      </div>
      {opens && open ? <CommonWatchChart chart={r.chart} symbol={r.symbol} stamp={stampOf(r)} state={r.state} /> : null}
    </li>
  );
});
