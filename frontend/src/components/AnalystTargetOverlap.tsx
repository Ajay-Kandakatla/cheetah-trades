/* AnalystTargetOverlap — the 📏 High ADR overlap pieces of the 🔭 Analyst Targets tab (2026-12-27, follow-up spec §3.4).
 *
 * A research filter on stored numbers, not a setup and not measured. The SERVER judges every limit; this file prints the
 * served state, words, source and day of each one and never compares a value with a limit. A missing value reads unknown.
 * The split record never reads as passed: it is "no split on record, not proven", or unknown.
 *
 * The form only sends the limits he changed. A limit the server could not use is named, never silently applied. */
import { useEffect, useId, useState, type FormEvent } from 'react';
import {
  attFin, attIsoDay, attLegMark, attStr, type AttAsk, type AttLeg, type AttLimit, type AttOverlap, type AttOverlapAction,
  type AttOverlapHead, type AttParams,
} from '../lib/analystTargetsTab';

const TARGET_LEG = 'target';

/** One firm's latest action, beside the target it does not date. */
function ActionLine({ action }: { action?: AttOverlapAction | null }) {
  const text = attStr(action?.text) ? action.text : 'latest single-firm action unknown';
  return (
    <span className="att-block">
      <span className={action?.old === true ? 'att-flag' : undefined} data-tone={action?.old === true ? 'warn' : undefined}
            data-action-old={action?.old === true ? 'true' : undefined}>{text}</span>
    </span>
  );
}

function Leg({ leg, action }: { leg: AttLeg; action?: AttOverlapAction | null }) {
  const m = attLegMark(leg);
  const said = [leg.text, leg.value].find((v) => attStr(v) || attFin(v)) as string | number | undefined;
  const from = [leg.source, attIsoDay(leg.as_of) ?? (attStr(leg.as_of) ? leg.as_of : 'no day on file')].filter(attStr).join(' · ');
  return (
    <li data-leg={leg.key ?? undefined} data-state={m.state}>
      <span className="att-leg-mark" aria-hidden="true">{m.mark}</span>
      <span className="sr-only">{m.words}: </span>
      <span className="att-leg-body">
        {attStr(leg.label) ? <strong>{leg.label}: </strong> : null}{said ?? 'unknown'}
        {attStr(leg.why) ? <span className="att-block">{leg.why}</span> : null}
        <small className="att-muted att-block" title={attStr(leg.as_of) ? leg.as_of : undefined}>{from}</small>
        {leg.key === TARGET_LEG ? <ActionLine action={action} /> : null}
      </span>
    </li>
  );
}

/** Every limit of one name, as judged by the server, and what is missing. */
export function AttLegs({ overlap }: { overlap?: AttOverlap }) {
  const legs = (Array.isArray(overlap?.legs) ? overlap.legs : []).filter((l) => l != null && typeof l === 'object');
  const missing = (Array.isArray(overlap?.missing) ? overlap.missing : []).filter(attStr);
  if (legs.length === 0) return <span className="att-muted">limits unknown</span>;
  return (
    <div className="att-overlap" data-group={overlap?.group ?? undefined}>
      <ul className="att-legs" aria-label="Limits judged">
        {legs.map((l, i) => <Leg key={`${l.key ?? ''}-${i}`} leg={l} action={overlap?.action} />)}
      </ul>
      {missing.length > 0 ? <p className="att-fold-line" data-missing="">Missing: {missing.join(', ')}</p> : null}
    </div>
  );
}

const shown = (l: AttLimit): string => (attFin(l.value) ? String(l.value) : '');
const typedFrom = (head: AttOverlapHead): Record<string, string> =>
  Object.fromEntries(head.limits.map((l) => [l.param, shown(l)]));

/** What the overlap view shows in place of the band, rating, sales and sort controls. */
export function OverlapControls({ head, params, onChange }: {
  head: AttOverlapHead; params: AttParams; onChange: (c: AttAsk) => void;
}) {
  const [typed, setTyped] = useState(() => typedFrom(head));
  const [target, setTarget] = useState(head.target_field ?? '');
  const id = useId();
  /* A new answer puts its own limits in the form. */
  const served = JSON.stringify([typedFrom(head), head.target_field]);
  const refill = () => { setTyped(typedFrom(head)); setTarget(head.target_field ?? ''); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(refill, [served]);

  /* A limit left at its default is not sent; one left as it is keeps what the answer on screen was asked with. */
  const next = (l: AttLimit): string | undefined => {
    const t = (typed[l.param] ?? '').trim();
    if (!t) return undefined;
    if (t === shown(l)) return params[l.param as keyof AttParams];
    return attFin(l.default) && Number(t) === l.default ? undefined : t;
  };
  const apply = (e: FormEvent) => {
    e.preventDefault();
    onChange({
      ...Object.fromEntries(head.limits.map((l) => [l.param, next(l)])),
      ov_target: target === (head.target_field ?? '') ? params.ov_target : target,
    });
  };
  const defaults = () => {
    refill();
    onChange({ ...Object.fromEntries(head.limits.map((l) => [l.param, undefined])), ov_target: undefined });
  };

  return (
    <div className="att-overlap-head" data-testid="att-overlap-head">
      {head.line ? <p data-testid="att-overlap-line">{head.line}</p> : null}
      {head.honesty ? <p className="att-muted" data-testid="att-overlap-honesty">{head.honesty}</p> : null}
      {head.ignored.length > 0 ? (
        <p className="att-notice" data-testid="att-overlap-ignored">not used: {head.ignored.join(', ')}</p>
      ) : null}
      <details className="att-limits" data-testid="att-limits">
        <summary>Change the limits</summary>
        <form onSubmit={apply} aria-label="Change the limits">
          {head.limits.map((l) => (
            <span key={l.key} className="att-field">
              <label htmlFor={`${id}-${l.param}`}>{l.label}</label>
              <input id={`${id}-${l.param}`} type="number" step="any" inputMode="decimal" value={typed[l.param] ?? ''}
                     onChange={(e) => { const t = e.target.value; setTyped((x) => ({ ...x, [l.param]: t })); }} />
              {l.text ? <small className="att-muted">{l.text}</small> : null}
            </span>
          ))}
          <span className="att-field">
            <label htmlFor={`${id}-target`}>Target used</label>
            <select id={`${id}-target`} value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="mean">mean</option>
              <option value="median">median</option>
            </select>
          </span>
          <span className="att-chips">
            <button type="submit" className="att-btn">Apply</button>
            <button type="button" className="att-btn" onClick={defaults}>Back to the defaults</button>
          </span>
        </form>
      </details>
    </div>
  );
}
