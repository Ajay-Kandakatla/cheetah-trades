/* ResearchWatchCard — one pin on the 🔬 Research Watch List tab, and the pieces its table row shares (2026-12-28, spec §4).
 *
 * Every value and sentence is served; this file lays them out and computes nothing. The market facts are drawn by the
 * 🔭 Analyst Targets pieces (components/AnalystTargetCard, AnalystTargetOverlap, AnalystTargetRisk, AnalystTargetChart),
 * never by a second version. Three things stay apart: what was true on the origin scan's day, the "now" label with its own
 * days, and the strict filter. The label is always muted, says "unknown" when it is not known, and orders nothing.
 * Business-risk facts and news claims are two separate folds; the news fold is drawn only when it was served.
 * Research / watch only: the one link on a card opens the ticker's own page. ⤢ (owner only) opens the shared chart, Daily. */
import type { ReactNode } from 'react';
import {
  attAdrText, attCopyText, attFin, attIsoDay, attPriceParts, attScore, attStr, attUsd, type AttRiskLegend, type AttRow,
} from '../lib/analystTargetsTab';
import { RW_BACK_LABEL, RW_UNKNOWN, rwNowMark, rwPartMark, type RwNow, type RwRow } from '../lib/researchWatch';
import { AttBasisText, AttSalesCheck, attCapText, attCoverage, attPriceTitle, attTargetTitle } from './AnalystTargetCard';
import { AnalystTargetChart } from './AnalystTargetChart';
import { AttLegs } from './AnalystTargetOverlap';
import { AttNews, AttRiskFacts, NEWS_TITLE } from './AnalystTargetRisk';
import { ExpandButton } from './ExpandButton';
import { TickerLink } from './TickerLink';

const join = (...parts: (string | null | undefined | false)[]): string => parts.filter(attStr).join(' · ');
const NO_DAY = 'day not on file';

/** The ticker, opening its own page. */
export function RwTicker({ symbol }: { symbol: string }) {
  return <TickerLink ticker={symbol} fromLabel={RW_BACK_LABEL} showWatchlist={false} className="att-ticker" />;
}

/** The last stored close and its day. */
export function RwPrice({ facts }: { facts: AttRow }) {
  const p = facts.price;
  /* A served sentence that opens with the dollar value ends with its own day. */
  if (attStr(p.text) && p.text.startsWith('$')) return <strong>{p.text}</strong>;
  if (!attFin(p.value)) return <>price unknown{attStr(p.text) ? <small className="att-muted"> {p.text}</small> : null}</>;
  const x = attPriceParts(p);
  return <><strong>{x.value}</strong><small className="att-muted"> {x.note ?? attIsoDay(p.as_of) ?? NO_DAY}</small></>;
}

/** The served label with its mark and days; its parts are folded behind it. */
export function RwNowLabel({ now }: { now: RwNow }) {
  const line = (
    <>
      <span className="rw-mark" aria-hidden="true">{rwNowMark(now)}</span> {now.text}
      <small className="att-block">{now.days_text ?? 'days not on file'}</small>
    </>
  );
  const attrs = { className: 'rw-now', 'data-now': now.state, 'data-weak': now.weak_base === true ? 'true' : undefined };
  if (now.parts.length === 0) return <div {...attrs}>{line}</div>;
  return (
    <details {...attrs}>
      <summary>{line}</summary>
      <ul className="att-legs" aria-label="Parts of the label">
        {now.parts.map((p) => (
          <li key={p.key} data-part={p.key} data-state={p.state}>
            <span className="att-leg-mark" aria-hidden="true">{rwPartMark(p)}</span>
            <span className="att-leg-body">
              <span className="sr-only">{p.state}: </span>
              <strong>{p.label}: </strong>{p.text ?? RW_UNKNOWN}
              {p.why ? <span className="att-block">{p.why}</span> : null}
              <small className="att-muted att-block">{p.as_of ?? NO_DAY}</small>
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** What was true on the day of the scan this pin came from. Nothing for a pin that came from no scan. */
export function RwOrigin({ row }: { row: RwRow }) {
  const text = row.pin.origin_text;
  const flags = row.pin.flags.filter((f) => !text?.includes(f.text));    // the served line usually holds them already
  if (!text && flags.length === 0) return null;
  return (
    <div className="rw-origin" data-testid={`rw-origin-${row.symbol}`}>
      {text ? <span>{text}</span> : null}
      {flags.length > 0 ? (
        <ul className="att-flags" aria-label="Noted on the origin scan">
          {flags.map((f) => <li key={f.key} className="att-flag" data-flag={f.key}>{f.text}</li>)}
        </ul>
      ) : null}
    </div>
  );
}

/** Whether our stores know this ticker, what he typed and the note about the listing. */
export function RwListingText({ row }: { row: RwRow }) {
  const { listing, pin } = row;
  const said = listing.state === 'on_file' ? null : listing.text ?? (listing.state === 'not_on_file' ? 'not on file' : 'listing unknown');
  const note = pin.listing_note && !said?.includes(pin.listing_note) ? pin.listing_note : null;
  const asked = pin.asked && pin.asked !== row.symbol && !note?.includes(pin.asked) ? `asked as ${pin.asked}` : null;
  const text = join(said, note, asked);
  return text ? <p className="att-muted" data-testid={`rw-listing-${row.symbol}`} data-listing={listing.state}>{text}</p> : null;
}

export const rwAlsoIn = (row: RwRow): string | null => {
  const others = row.groups.filter((g) => g.key !== row.group).map((g) => g.label);
  return others.length > 0 ? `also in: ${others.join(', ')}` : null;
};

/** When it was pinned, last reviewed and, for an archived pin, archived. */
export function RwDates({ row }: { row: RwRow }) {
  const { pin } = row;
  const note = pin.review_note && !pin.review_text.includes(pin.review_note) ? pin.review_note : null;
  const gone = pin.status === 'archived'
    ? join(pin.archived_day ? `archived ${pin.archived_day}` : 'archived, day unknown', pin.archive_note) : null;
  return (
    <p className="att-muted" data-testid={`rw-dates-${row.symbol}`}>
      {join(pin.added_day ? `Added ${pin.added_day}` : 'Added: day unknown', pin.review_text, note)}
      {gone ? <span className="att-block">{gone}</span> : null}
    </p>
  );
}

/** The market lines of a pin: card lines and table columns read this one list. */
export const RW_LINES: { key: string; label: string; cell: (f: AttRow) => ReactNode; title?: (f: AttRow) => string | undefined }[] = [
  { key: 'sales-check', label: 'Bonde sales check', cell: (f) => <AttSalesCheck sales={f.sales} /> },
  { key: 'sales-score', label: 'Sales Confidence', cell: (f) => attScore(f.sales.score) },
  { key: 'adr', label: 'ADR, 20 days', cell: (f) => attAdrText(f.context) },
  { key: 'cap', label: 'Market cap', cell: (f) => (
    <>{attCapText(f.context)}{attFin(f.context.market_cap) && !attIsoDay(f.context.market_cap_as_of) ? ` (${NO_DAY})` : ''}</>
  ) },
  { key: 'target', label: 'Analyst target', title: (f) => attTargetTitle(f.target), cell: (f) => (
    <>
      {attFin(f.target.mean) ? <>mean {attUsd(f.target.mean)}</> : RW_UNKNOWN}
      <small className="att-muted att-block">our copy: {attCopyText(f.target)}</small>
    </>
  ) },
  { key: 'against', label: 'Against target', cell: (f) => (attStr(f.math.discount_text) ? f.math.discount_text : RW_UNKNOWN) },
  { key: 'coverage', label: 'Target coverage', cell: (f) => attCoverage(f.target) },
  { key: 'basis', label: 'Split record', cell: (f) => <AttBasisText basis={f.basis} /> },
];

/** The strict filter's served words, then its limits when they were judged. */
export function RwStrict({ row, bare = false }: { row: RwRow; bare?: boolean }) {
  const { facts, strict } = row;
  const line = bare ? strict.text : <><strong>Strict filter:</strong> {strict.text}</>;
  const attrs = { 'data-testid': `rw-strict-${row.symbol}`, 'data-strict': strict.group };
  if (!facts.overlap) return <p className="att-fold-line" {...attrs}>{line}</p>;
  return <details className="att-risk" {...attrs}><summary>{line}</summary><AttLegs overlap={facts.overlap} /></details>;
}

export function ResearchWatchCard({ row, legend, menu }: { row: RwRow; legend: AttRiskLegend; menu?: ReactNode }) {
  const { facts, pin } = row;
  const id = (k: string) => `rw-${k}-${row.symbol}`;
  const also = rwAlsoIn(row);
  return (
    <article className="att-card rw-card" data-testid={id('card')} aria-label={join(row.symbol, row.name)}>
      <header className="att-card-head">
        <RwTicker symbol={row.symbol} />
        {row.name || row.listing.exchange ? <span className="att-name">{join(row.name, row.listing.exchange)}</span> : null}
        <span className="att-price" data-testid={id('price')} title={attPriceTitle(facts)}><RwPrice facts={facts} /></span>
        {/* A ticker our stores do not know has no chart on this card, so no ⤢ either. */}
        {row.listing.state === 'not_on_file' ? null : <ExpandButton symbol={row.symbol} tf="daily" from="Research Watch List" />}
      </header>
      <RwListingText row={row} />
      <RwNowLabel now={row.now} />
      <RwOrigin row={row} />
      {also ? <p className="att-muted" data-testid={id('also')}>{also}</p> : null}
      <p className="rw-reason" data-testid={id('reason')}>{pin.reason ?? 'reason unknown'}</p>
      <RwDates row={row} />
      <dl className="att-lines">
        {RW_LINES.map((l) => (
          <div key={l.key} className="att-line" data-testid={id(l.key)} title={l.title?.(facts)}><dt>{l.label}</dt><dd>{l.cell(facts)}</dd></div>
        ))}
      </dl>
      {/* A ticker our stores do not know has no bars to ask for. */}
      {row.listing.state === 'not_on_file' ? null : <AnalystTargetChart row={facts} />}
      <p className="att-muted" data-testid={id('chart-text')}>{row.chart.text}</p>
      <RwStrict row={row} />
      <div data-testid={id('risk')}><AttRiskFacts risk={facts.risk} legend={legend} /></div>
      {facts.fud ? (
        <details className="att-risk" data-testid={id('fud')}><summary><strong>{NEWS_TITLE}</strong></summary><AttNews fud={facts.fud} bare /></details>
      ) : null}
      {menu}
    </article>
  );
}

export default ResearchWatchCard;
