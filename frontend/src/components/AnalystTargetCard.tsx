/* AnalystTargetCard — one name on the 🔭 Analyst Targets tab, and the pieces its table row shares (2026-12-27, §3.7).
 *
 * Every value and sentence is served; this file lays them out and computes nothing. The analyst RATING and the numeric
 * TARGET sit in separate labelled lines. So do the three dates: "Our copy" is when we read the target, "Consensus date" is
 * what the provider gives (nothing), "Latest single-firm action" is when ONE firm last acted; they are never merged.
 * The Bonde sales check mark and the Sales Confidence score are the server's; nothing is decided here. The business-risk
 * facts and the news claims are two separate blocks (components/AnalystTargetRisk), always muted; the news block is drawn
 * only for the reports' own readers. In the overlap view the card also prints every limit (components/AnalystTargetOverlap).
 * Unknown values say so. Research / watch only: no alert, no lane, no order, and no control on the card but the ticker link,
 * the fold of the facts, for its readers the links of the news reports and, for the owner, ⤢ (the shared chart, Daily). */
import type { ReactNode } from 'react';
import { compactUsd, dilutionCell, signedPct } from '../lib/boardMetrics';
import {
  AT_ACTIONS_SHOWN, attActionText, attAdrText, attCopyText, attDay, attFin, attFirm, attGrades, attInt, attPriceParts,
  attRatingCounts, attRatio, attRevisionText, attSalesMark, attSalesState, attScore, attSplit, attStr, attTargetMove, attUsd,
  type AttActions, type AttBasis, type AttContext, type AttFlag, type AttRating, type AttRiskLegend, type AttRow,
  type AttSales, type AttTarget,
} from '../lib/analystTargetsTab';
import { AnalystTargetChart } from './AnalystTargetChart';
import { AttLegs } from './AnalystTargetOverlap';
import { AttNews, AttRiskFacts } from './AnalystTargetRisk';
import { ExpandButton } from './ExpandButton';
import { TickerLink } from './TickerLink';

const join = (...parts: (string | null | undefined | false)[]): string => parts.filter(attStr).join(' · ');
const NOT_ON_FILE = 'not on file';

/** The ticker, opening its own Analysis tab. */
export function AttTicker({ symbol, title }: { symbol: string; title?: string | null }) {
  return (
    <TickerLink ticker={symbol} tab="analysis" fromLabel="Analyst Targets" showWatchlist={false} className="att-ticker"
                title={title ?? undefined} />
  );
}

export function AttFlags({ flags }: { flags: AttFlag[] }) {
  if (flags.length === 0) return null;
  return (
    <ul className="att-flags" aria-label="Warnings">
      {flags.map((f) => (
        <li key={f.key} className="att-flag" data-flag={f.key} data-tone={f.tone === 'warn' ? 'warn' : 'muted'}
            title={f.title ?? undefined}>{f.text}</li>
      ))}
    </ul>
  );
}

/** The consensus rating: the served label and firm counts, or the served words for unknown. */
export function AttRatingText({ rating }: { rating: AttRating }) {
  const known = rating.state === 'known' && attStr(rating.label);
  const title = join(rating.text, rating.source, attFin(rating.period_age_days) && `rating month ${attInt(rating.period_age_days)} days old`,
    attStr(rating.read_at) && `read ${rating.read_at}`) || undefined;
  if (!known) return <span title={title}>{attStr(rating.text) ? rating.text : 'rating unknown'}</span>;
  const prev = rating.prev;
  const more = join(
    attFin(rating.score_0_10) && `${rating.score_0_10}/10`,
    attFin(rating.bullish_pct) && `${rating.bullish_pct}% bullish`,
    attFin(rating.firms) && `${attInt(rating.firms)} ${rating.firms === 1 ? 'firm' : 'firms'}`,
    attStr(rating.period) && `month ${rating.period.slice(0, 7)}`,
  );
  const second = join(
    attRatingCounts(rating.counts),
    !!prev && attFin(prev.score) && `was ${prev.score}/10${attStr(prev.period) ? ` in ${prev.period.slice(0, 7)}` : ''}`,
  );
  return (
    <span title={title} data-old={rating.old === true ? 'true' : undefined}>
      <strong>{rating.label}</strong>{more ? ` · ${more}` : ''}
      {second ? <small className="att-muted att-block">{second}</small> : null}
    </span>
  );
}

const targetTitle = (t: AttTarget): string | undefined => join(
  t.source, attStr(t.fetched_day) && `our copy ${t.fetched_day}`,
  attStr(t.provider_as_of) ? `provider date ${t.provider_as_of}` : 'Yahoo gives no date for the target',
) || undefined;

/** Target coverage in its served words, never the bare EPS-estimate count; missing is "coverage unknown", never 0. */
export function attCoverage(t: AttTarget): string {
  return attStr(t.coverage?.text) ? t.coverage.text : 'coverage unknown';
}

/** What the provider says about the consensus target's own date. */
export const attConsensusDate = (t: AttTarget): string => (attStr(t.provider_as_of_text) ? t.provider_as_of_text : 'unknown');

const passWord = (v: unknown): string => (v === true ? 'pass' : v === false ? 'fail' : 'pending');

/** The served mark, its reason and its note. Where the mark was read, and the second read when the two differ, are in the title. */
export function AttSalesCheck({ sales }: { sales: AttSales }) {
  const other = sales.other;
  const title = join(
    sales.source_text,
    attStr(sales.source_day) && `mark dated ${sales.source_day}`,
    attStr(sales.source) && sales.source !== 'none'
      && (attStr(sales.fundamentals_read_day) ? `fundamentals read ${sales.fundamentals_read_day}` : 'fundamentals read day not on file'),
    other && attStr(other.source) && `other read, ${other.source} ${other.day ?? 'not dated'}: ${passWord(other.passed)}`,
  ) || undefined;
  return (
    <span className="att-sales" data-sales={attSalesState(sales)} title={title}>
      <strong className="att-mark">{attSalesMark(sales)}</strong>{attStr(sales.reason) ? ` · ${sales.reason}` : ''}
      {attStr(sales.note) ? <small className="att-muted att-block">{sales.note}</small> : null}
    </span>
  );
}

/** The latest quarter's revenue against a year earlier, its tier, the quarter's own end day and the filing day we do not have. */
export function AttSalesQuarter({ sales }: { sales: AttSales }) {
  const { yoy, quarter } = sales;
  const text = [yoy?.text, attFin(yoy?.pct) ? signedPct(yoy!.pct!) : null, yoy?.why].find(attStr) ?? 'unknown';
  const end = attDay(quarter?.end_day);
  const title = join(
    quarter?.label, attStr(quarter?.end_day) && `quarter end ${quarter!.end_day}`,
    attFin(quarter?.age_days) && `${attInt(quarter!.age_days)} days ago`,
    sales.accelerating === true && 'accelerating',
    attFin(sales.consecutive_growth_q) && `${attInt(sales.consecutive_growth_q)} growth quarters in a row`,
  ) || undefined;
  return (
    <span title={title}>
      {join(text, attStr(sales.tier) && `tier ${sales.tier}`)}
      <small className="att-muted att-block">
        {join(end ? `quarter ended ${end}` : 'quarter end unknown', attStr(quarter?.filed_text) ? quarter!.filed_text : 'filing date unknown')}
      </small>
    </span>
  );
}

/** Up to three dated broker actions, newest first, as served. */
export function AttActionList({ actions }: { actions: AttActions }) {
  const rows = (Array.isArray(actions.rows) ? actions.rows : []).slice(0, AT_ACTIONS_SHOWN);
  if (rows.length === 0) return null;
  return (
    <ul className="att-actions" aria-label="Dated analyst actions">
      {rows.map((a, i) => {
        const move = attTargetMove(a.dir, a.prior, a.new, a.split);
        return (
          <li key={`${a.day ?? ''}-${a.firm ?? ''}-${i}`} data-change={a.dir ?? undefined}>
            {join(attDay(a.day) ?? 'no date', attFirm(a.firm), a.action, attGrades(a))}
            {move ? <> · <span className="att-move">{move}{attFin(a.pct) ? ` (${signedPct(a.pct)})` : ''}</span></> : null}
          </li>
        );
      })}
    </ul>
  );
}

/** Cuts and raises, the grade changes, and the newest target change. */
export function AttRevisions({ actions }: { actions: AttActions }) {
  const text = attRevisionText(actions);
  if (!text) return <>{'—'}</>;
  const c = actions.latest_change;
  const move = c ? attTargetMove(c.dir, c.prior, c.new) : null;
  const title = join(
    attFin(actions.n) && `${attInt(actions.n)} ${actions.n === 1 ? 'action' : 'actions'} on file`,
    attFin(actions.net) && `net ${actions.net}`,
    attFin(actions.upgrades) && `${attInt(actions.upgrades)} upgrades`,
    attFin(actions.downgrades) && `${attInt(actions.downgrades)} downgrades`,
  ) || undefined;
  return (
    <span title={title}>
      {text}
      {move ? (
        <small className="att-muted att-block">
          {join(`last change ${attDay(c?.day) ?? 'undated'}`, c?.firm, move)}{attFin(c?.pct) ? ` (${signedPct(c!.pct!)})` : ''}
        </small>
      ) : null}
    </span>
  );
}

export function AttBasisText({ basis }: { basis: AttBasis }) {
  const title = join(basis.reason, attSplit(basis.split),
    attStr(basis.record_read_day) && `split record read ${basis.record_read_day}`) || undefined;
  return <span title={title} data-basis={basis.state ?? 'unknown'}>{attStr(basis.text) ? basis.text : 'split record unknown'}</span>;
}

const dated = (day: unknown): string => { const d = attDay(day); return d ? ` (${d})` : ''; };
export const attCapText = (c: AttContext): string =>
  (attFin(c.market_cap) ? `${compactUsd(c.market_cap)}${dated(c.market_cap_as_of)}` : NOT_ON_FILE);
export const attVolText = (c: AttContext): string =>
  (attFin(c.avg_dollar_vol) ? `${compactUsd(c.avg_dollar_vol)}${dated(c.liquidity_as_of)}` : NOT_ON_FILE);

/** Share count against a year earlier: the board's own cell (lib/boardMetrics.dilutionCell), its tiers and its reasons. */
export function AttShares({ context }: { context: AttContext }) {
  const cell = dilutionCell(context);
  const title = `${cell.title}${attStr(context.shares_filed) ? ` Filed ${context.shares_filed}.` : ''}`;
  return (
    <span className={cell.tone ? `att-tone-${cell.tone}` : undefined} title={title}>
      {attFin(context.shares_yoy_pct) ? cell.text : NOT_ON_FILE}
    </span>
  );
}

export const attPriceTitle = (r: AttRow): string | undefined => join(
  r.price.source, attStr(r.price.as_of) && `${r.price.as_of_kind ?? 'as of'} ${r.price.as_of}`) || undefined;
export const attTargetTitle = targetTitle;

export function AnalystTargetCard({ row, bandLabel, legend, overlapView = false }: {
  row: AttRow; bandLabel?: string | null; legend?: AttRiskLegend | null; overlapView?: boolean;
}) {
  const id = (k: string) => `att-${k}-${row.symbol}`;
  const line = (k: string, label: string, body: ReactNode, title?: string) => (
    <div className="att-line" data-testid={id(k)} title={title}><dt>{label}</dt><dd>{body}</dd></div>
  );
  const t = row.target;
  const m = row.math;
  const price = attPriceParts(row.price);
  return (
    <article className="att-card" data-testid={id('card')} data-section={row.section} data-band={row.band ?? undefined}
             aria-label={join(row.symbol, row.chip.text)}>
      <header className="att-card-head">
        <AttTicker symbol={row.symbol} title={row.chip.title} />
        {row.name ? <span className="att-name">{row.name}</span> : null}
        <span className="att-price" data-testid={id('price')} title={attPriceTitle(row)}>
          <strong>{price.value}</strong>{price.note ? <small className="att-muted"> {price.note}</small> : null}
        </span>
        <ExpandButton symbol={row.symbol} tf="daily" from="Analyst Targets" />
      </header>
      {bandLabel ? <p className="att-muted att-bandline">{bandLabel}</p> : null}
      <AttFlags flags={row.flags} />
      {overlapView ? <div data-testid={id('legs')}><AttLegs overlap={row.overlap} /></div> : null}
      <dl className="att-lines">
        {line('rating', 'Analyst rating', <AttRatingText rating={row.rating} />)}
        {line('sales-score', 'Sales Confidence', attScore(row.sales.score))}
        {line('sales-check', 'Bonde sales check', <AttSalesCheck sales={row.sales} />)}
        {line('sales-quarter', "Latest quarter's revenue, YoY", <AttSalesQuarter sales={row.sales} />)}
        {line('target', 'Price target', (
          <>
            <strong>mean {attUsd(t.mean)}</strong>
            {` · median ${attUsd(t.median)} · low ${attUsd(t.low)} · high ${attUsd(t.high)}`}
            <small className="att-muted att-block">
              {join(attCoverage(t), t.source, !attStr(t.provider_as_of) && 'Yahoo gives no date for the target')}
            </small>
          </>
        ), targetTitle(t))}
        {line('copy', 'Our copy:', attCopyText(t), t.fetched_day ?? undefined)}
        {line('consensus-date', 'Consensus date:', attConsensusDate(t))}
        {line('action', 'Latest single-firm action:', attActionText(row.actions, t.fetched_day),
          row.actions.latest_single_firm_day ?? undefined)}
        {line('math', 'Price against target', (
          <>
            <strong>{attStr(m.discount_text) ? m.discount_text : '—'}</strong>
            {` · P/T ${attRatio(m.ratio)} · upside to target ${attFin(m.upside_pct) ? signedPct(m.upside_pct) : '—'}`}
            {` · midpoint ${attUsd(m.midpoint)}`}
          </>
        ))}
        {line('revisions', 'Target changes', <AttRevisions actions={row.actions} />)}
        {line('basis', 'Split record', <AttBasisText basis={row.basis} />)}
      </dl>
      <AttActionList actions={row.actions} />
      <dl className="att-context">
        {line('cap', 'Market cap', attCapText(row.context), row.context.market_cap_as_of ?? undefined)}
        {line('vol', 'Avg $ volume', attVolText(row.context), row.context.liquidity_as_of ?? undefined)}
        {line('shares', 'Share count, 1 year', <AttShares context={row.context} />)}
        {line('adr', 'ADR, 20 days:', attAdrText(row.context))}
      </dl>
      <div data-testid={id('risk')}><AttRiskFacts risk={row.risk} legend={legend} open={overlapView} /></div>
      {row.fud ? <div data-testid={id('fud')}><AttNews fud={row.fud} /></div> : null}
      <AnalystTargetChart row={row} />
    </article>
  );
}

export default AnalystTargetCard;
