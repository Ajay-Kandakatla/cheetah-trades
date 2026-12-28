/* AnalystTargetRisk — two separate blocks on a 🔭 Analyst Targets name (2026-12-27, follow-up spec §3.5).
 *
 * 1. "Business-risk facts on record": what this app already stores about the company (target cuts, share count, SEC filings,
 *    cash flow, debt), each with its own date, source and what was read. Every signed-in user. A fact is never a warning
 *    here: no warning word, colour, score or count, and what is missing reads unknown, never "none".
 * 2. "News claims on file (yours only)": claims of the stored news reports that name the company, with the report's own
 *    verdict, its time and its source links. Drawn only when the payload carries the block, which is for the reports' own
 *    readers. A claim the report confirmed is an event, so it has its own list.
 *
 * The two never mix. Every sentence is served; this file lays them out and computes nothing. Research / watch only. */
import { Link } from 'react-router-dom';
import {
  attFin, attFudHref, attInt, attIsoDay, attStr, attWebUrl, type AttFud, type AttFudClaim, type AttRisk, type AttRiskLegend,
} from '../lib/analystTargetsTab';

export const RISK_TITLE = 'Business-risk facts on record';
export const NEWS_TITLE = 'News claims on file (yours only)';

/** The facts, folded behind their served one-line summary. `bare` = the caller already prints the title (a table column). */
export function AttRiskFacts({ risk, legend, open = false, bare = false }: {
  risk: AttRisk; legend?: AttRiskLegend | null; open?: boolean; bare?: boolean;
}) {
  const line = attStr(risk.line) ? risk.line : 'unknown';
  const facts = (Array.isArray(risk.facts) ? risk.facts : []).filter((f) => f != null && typeof f === 'object');
  const about = (key: unknown) => legend?.facts.find((x) => x.key === key);
  return (
    <details className="att-risk" open={open}>
      <summary>{bare ? line : <><strong>{RISK_TITLE}:</strong> {line}</>}</summary>
      {facts.length > 0 ? (
        <ul className="att-facts">
          {facts.map((f, i) => {
            const x = about(f.key);
            const day = attIsoDay(f.as_of);
            const from = [day, x?.source, x?.read].filter(attStr).join(' · ');
            return (
              <li key={`${f.key ?? ''}-${i}`} data-fact={f.key ?? undefined} data-state={attStr(f.state) ? f.state : 'unknown'}>
                {x ? <strong>{x.label}: </strong> : null}{attStr(f.text) ? f.text : 'unknown'}
                {from ? <small className="att-muted att-block">{from}</small> : null}
              </li>
            );
          })}
        </ul>
      ) : null}
      {legend && attStr(legend.note) ? <p className="att-muted att-fold-line" data-risk-note="">{legend.note}</p> : null}
    </details>
  );
}

function Claim({ c }: { c: AttFudClaim }) {
  const links = (Array.isArray(c.links) ? c.links : []).filter((l) => attStr(l?.host));
  const words = attStr(c.links_text) ? c.links_text : links.length === 0 ? 'source links unknown' : null;
  return (
    <li data-standing={attStr(c.standing) ? c.standing : 'unknown'}>
      <span className="att-claim">{[c.title, c.direction].filter(attStr).join(' · ') || 'claim not titled'}</span>
      <span className="att-block">{[attStr(c.verdict_text) ? c.verdict_text : 'verdict unknown', c.label_text].filter(attStr).join(' · ')}</span>
      {attStr(c.mechanism) ? <span className="att-block">{c.mechanism}</span> : null}
      <small className="att-muted att-block att-sources">
        {words}
        {links.map((l, i) => {
          const url = attWebUrl(l.url);
          return (
            <span key={`${l.url ?? ''}-${i}`}>
              {' '}{url ? <a href={url} target="_blank" rel="noopener noreferrer">{l.host}</a> : l.host}
            </span>
          );
        })}
        {attFin(c.links_more) && c.links_more > 0 ? ` +${attInt(c.links_more)} more in the report` : ''}
      </small>
    </li>
  );
}

function ClaimList({ title, kind, claims }: { title: string; kind: string; claims: AttFudClaim[] }) {
  if (claims.length === 0) return null;
  return (
    <div data-claims={kind}>
      <p className="att-fold-line"><strong>{title}</strong></p>
      <ul className="att-facts">{claims.map((c, i) => <Claim key={i} c={c} />)}</ul>
    </div>
  );
}

/** The report's own words about the claims that name this company, with its day, its writing time and a link to it. */
export function AttNews({ fud, bare = false }: { fud: AttFud; bare?: boolean }) {
  const claims = (Array.isArray(fud.claims) ? fud.claims : []).filter((c) => c != null && typeof c === 'object');
  const confirmed = claims.filter((c) => c.standing === 'confirmed');
  const others = claims.filter((c) => c.standing !== 'confirmed');
  const when = `report of ${attStr(fud.date) ? fud.date : 'an unknown day'}, ${attStr(fud.written) ? `written ${fud.written}` : 'writing time not on file'}`;
  return (
    <div className="att-muted att-news" data-fud={fud.state ?? 'unknown'}>
      {bare ? null : <p className="att-fold-line"><strong>{NEWS_TITLE}</strong></p>}
      <p className="att-fold-line">{attStr(fud.text) ? fud.text : 'news report status unknown'}</p>
      {attStr(fud.run_id) ? <p className="att-fold-line"><Link to={attFudHref(fud.run_id)}>{when}</Link></p> : null}
      <ClaimList title="Confirmed by the report" kind="confirmed" claims={confirmed} />
      <ClaimList title="Not confirmed, or overstated" kind="other" claims={others} />
      {attFin(fud.claims_more) && fud.claims_more > 0 ? <p className="att-fold-line">+{attInt(fud.claims_more)} more in the report</p> : null}
      {attFin(fud.older_reports) && fud.older_reports > 0 ? (
        <p className="att-fold-line">older reports that name it: {attInt(fud.older_reports)}</p>
      ) : null}
    </div>
  );
}
