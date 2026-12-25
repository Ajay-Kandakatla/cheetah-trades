/* 📐 SEPA Short Term — the Rules / Playbook panel (spec sepa_short_term v2.1 §4). Closed by default.
 * Every rule, number, label and source comes from GET /sepa/short-term/rules — no rule text or number lives in the
 * frontend. Each number prints its label; an UNMEASURED one says so in words. */
import { Fragment, useState } from 'react';
import { UNMEASURED_WORD, paramValue, sourceHref, sourceText, type SstRules, type SstSource } from '../lib/sepaShortTerm';

const LABEL_TONE: Record<string, string> = {
  BOOK: 'var(--cm-green, #22c55e)', VIDEO: 'var(--cm-sky, #38bdf8)', HOUSE: 'var(--cm-slate, #94a3b8)',
  [UNMEASURED_WORD]: 'var(--cm-amber, #f59e0b)',
};

/** One source: its text, linked to the served URL (a video opens at its start; the caption basis is the title). */
function Source({ s }: { s: SstSource }) {
  const href = sourceHref(s);
  const text = sourceText(s);
  if (!href) return <>{text}</>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" title={s.basis ?? undefined} data-testid="sst-source-link"
       style={{ color: 'inherit', overflowWrap: 'anywhere' }}>{text}</a>
  );
}

export function SstRulesPanel({ rules, error }: { rules: SstRules | null; error: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="sst-rules" data-testid="sst-rules" style={{ margin: '0.5rem 0', border: '1px solid var(--hairline,#2a2a2a)', borderRadius: 8 }}>
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} data-testid="sst-rules-toggle"
              style={{ width: '100%', textAlign: 'left', padding: '0.45rem 0.7rem', background: 'transparent', border: 'none',
                       color: 'var(--cm-slate, #94a3b8)', cursor: 'pointer', fontSize: '0.8rem' }}>
        {open ? '▾' : '▸'} ⓘ Rules / Playbook
        {rules && <span className="mono" style={{ marginLeft: '0.5rem', opacity: 0.8 }}>{rules.ruleset_version} · {rules.rules_sha.slice(0, 12)}</span>}
      </button>
      {open && error && <div role="alert" style={{ padding: '0 0.7rem 0.6rem', color: '#fca5a5' }}>The rules did not load — this is an error, not an empty ruleset.</div>}
      {open && !error && !rules && <div style={{ padding: '0 0.7rem 0.6rem' }}>Loading the rules…</div>}
      {open && rules && (
        <div style={{ padding: '0 0.7rem 0.7rem', display: 'grid', gap: '0.7rem' }}>
          {rules.rules.map((r) => (
            <article key={r.id} data-testid={`sst-rule-${r.id}`} style={{ minWidth: 0, maxWidth: '100%', overflowWrap: 'anywhere', borderTop: '1px solid var(--hairline,#2a2a2a)', paddingTop: '0.5rem' }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem', alignItems: 'baseline' }}>
                <strong>{r.title}</strong>
                <span className="mono" style={{ fontSize: '0.72rem', opacity: 0.75 }}>{r.id}@{r.version}</span>
                <span className="sepa-tag sepa-tag-muted" style={{ fontSize: '0.68rem' }}>{r.status}</span>
              </div>
              <p style={{ margin: '0.3rem 0', fontSize: '0.8rem' }}>{r.text}</p>
              {r.entry && <div style={{ fontSize: '0.76rem' }}><b>Entry:</b> {r.entry}</div>}
              {r.invalidation && <div style={{ fontSize: '0.76rem' }}><b>Invalidation:</b> {r.invalidation}</div>}
              {Object.keys(r.params ?? {}).length > 0 && (
                <ul style={{ margin: '0.3rem 0 0', paddingLeft: '1rem', fontSize: '0.74rem' }}>
                  {Object.entries(r.params).map(([k, p]) => (
                    <li key={k} data-testid={`sst-param-${r.id}-${k}`} data-label={p.label}>
                      <span className="mono">{k}</span> = {paramValue(p)}{' '}
                      <span style={{ color: LABEL_TONE[p.label] ?? 'inherit', fontWeight: 700 }}>
                        {p.label === UNMEASURED_WORD ? `${UNMEASURED_WORD} — printed in no source` : p.label}
                      </span>
                      {p.source && <span style={{ opacity: 0.75 }}> · <Source s={p.source} /></span>}
                      {p.note && <span style={{ opacity: 0.75 }}> · {p.note}</span>}
                    </li>
                  ))}
                </ul>
              )}
              {(r.sources ?? []).length > 0 && (
                <div style={{ fontSize: '0.7rem', opacity: 0.75, marginTop: '0.25rem' }}>
                  Sources: {(r.sources ?? []).map((x, i) => <Fragment key={i}>{i > 0 && ' · '}<Source s={x} /></Fragment>)}
                </div>
              )}
              {(r.notes ?? []).length > 0 && (
                <ul style={{ margin: '0.25rem 0 0', paddingLeft: '1rem', fontSize: '0.72rem', opacity: 0.85 }}>
                  {(r.notes ?? []).map((n, i) => <li key={i}>{n}</li>)}
                </ul>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
