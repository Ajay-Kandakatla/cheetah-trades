/* 📌 CatalystContext — the curated catalyst panel and its header chip (2026-12-31).
 *
 * Ajay 2026-12-31: "Catalyst panel should show dated sourced company and sector catalysts separately, distinguish confirmed
 * event from proposal/rumor, no auto bullish override. ... missing news must not mean no catalyst."
 *
 * Reads lib/curatedCatalysts only. One muted tone for every row and for the chip: a catalyst never colours anything good or
 * bad here, and nothing else reads it. Empty → the coverage-limited wording, never "no catalyst". */
import { Link, useInRouterContext } from 'react-router-dom';
import {
  CATALYST_EMPTY_TEXT, CATALYST_FOLD_NOTE, CATALYST_SCOPE_LABEL, CATALYST_STATUS_LABEL,
  catalystChipText, catalystsFor, type CatalystScope, type CuratedCatalyst,
} from '../lib/curatedCatalysts';
import '../styles/catalystContext.css';

function Row({ r }: { r: CuratedCatalyst }) {
  return (
    <li className="catctx-row" data-testid={`catctx-row-${r.id}`} data-status={r.status}>
      <div className="catctx-row-head">
        <span className="catctx-date">{r.date}</span>
        <span className={`catctx-status catctx-status--${r.status}`}>{CATALYST_STATUS_LABEL[r.status]}</span>
        {r.sector ? <span className="catctx-sector">{r.sector}</span> : null}
      </div>
      <div className="catctx-title">{r.title}</div>
      <div className="catctx-detail">{r.detail}</div>
      <div className="catctx-source">
        Source:{' '}
        <a href={r.source.url} target="_blank" rel="noopener noreferrer">{r.source.name}</a>
        {' · published '}{r.source.published}{' · read '}{r.readOn}
      </div>
    </li>
  );
}

function Section({ scope, rows }: { scope: CatalystScope; rows: CuratedCatalyst[] }) {
  return (
    <div className="catctx-section" data-testid={`catctx-${scope}`}>
      <div className="catctx-section-tag">{CATALYST_SCOPE_LABEL[scope]}</div>
      {rows.length
        ? <ul className="catctx-list">{rows.map((r) => <Row key={r.id} r={r} />)}</ul>
        : <div className="catctx-empty" data-testid={`catctx-${scope}-empty`}>{CATALYST_EMPTY_TEXT}</div>}
    </div>
  );
}

/** The panel: Company and Sector apart, each row dated, sourced and marked confirmed / proposal / rumor. */
export function CatalystContextPanel({ symbol }: { symbol: string }) {
  const set = catalystsFor(symbol);
  return (
    <div className="catctx" data-testid="catctx-panel">
      <div className="catctx-head">
        <span className="catctx-h">📌 Catalyst context</span>
        <details className="catctx-fold">
          <summary aria-label="About catalyst context">ⓘ</summary>
          <p>{CATALYST_FOLD_NOTE}</p>
        </details>
      </div>
      <Section scope="company" rows={set.company} />
      <Section scope="sector" rows={set.sector} />
    </div>
  );
}

/** The header chip: counts only, always muted, opens the ticker's SEPA Catalyst tab. */
export function CatalystContextChip({ symbol, className = 'cm-badge' }: { symbol: string; className?: string }) {
  const inRouter = useInRouterContext();
  const sym = (symbol || '').trim().toUpperCase();
  if (!sym) return null;
  const text = catalystChipText(catalystsFor(sym));
  const to = `/sepa/${encodeURIComponent(sym)}?tab=catalyst`;
  const props = {
    className: `${className} catctx-chip`, 'data-testid': 'catctx-chip',
    title: `${text}. Context only: it changes no score, verdict or alert. Opens the Catalyst tab.`,
  };
  /* A plain anchor outside a router (the tab is also mounted bare in tests and embeds): same target, never a throw. */
  return inRouter ? <Link to={to} {...props}>{text}</Link> : <a href={to} {...props}>{text}</a>;
}
