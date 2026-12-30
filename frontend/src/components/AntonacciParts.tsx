/* Antonacci tab, the three small parts every section shares (spec antonacci-dash rev 2, 2026-12-29): a status pill, a bar
 * that sets a served return against SPY's, and a status card.
 *
 * Colour is never the only signal: each pill and card has a word and its own mark. The mark is drawn by the stylesheet
 * (`data-icon`), so an element's text is exactly the words given. They draw what they are handed and compute no number. */
import type { CSSProperties, ReactNode } from 'react';
import { pct } from '../lib/antonacci';
import { barAt, leadOf, type AntLead, type AntScale, type AntTone } from '../lib/antonacciView';
import '../styles/antonacci.css';

/** The mark of each tone; a pill may name its own. */
export const ANT_TONE_ICON: Readonly<Record<AntTone, string>> = {
  good: '✓', setup: '◆', clear: '•', warn: '◐', bad: '✕', none: '–',
};

/** `solid` is for a green pill only: on the light page the amber ground is too pale for its text. */
export function AntPill({ text, tone, solid, dashed, icon, testid }: {
  text: string; tone: AntTone; solid?: boolean; dashed?: boolean; icon?: string; testid?: string;
}) {
  return (
    <span className="ant-pill" data-testid={testid} data-ant-tone={tone} data-icon={icon ?? ANT_TONE_ICON[tone]}
          data-solid={solid ? '' : undefined} data-dashed={dashed ? '' : undefined}>{text}</span>
  );
}

const LEAD_WORDS: Readonly<Record<AntLead, string>> = {
  ahead: 'ahead of SPY', behind: 'behind SPY', level: 'level with SPY', unknown: 'not known',
};

/** `what` names the return ("12-1", "12-month"); `bench` is SPY's over the same window. A missing number draws an empty track. */
export function AntBar({ value, bench, scale, what }: { value: unknown; bench: unknown; scale: AntScale | null; what: string }) {
  const lead = leadOf(value, bench);
  const at = barAt(value, bench, scale);
  const said = (v: unknown) => pct(typeof v === 'number' ? v : null);
  return (
    <span className="ant-bar" role="img" data-lead={lead} aria-label={`${what} ${said(value)}, SPY ${said(bench)}: ${LEAD_WORDS[lead]}`}
          style={at ? { '--ant-from': `${at.from}%`, '--ant-to': `${at.to}%`, '--ant-tick': `${at.tick}%` } as CSSProperties : undefined}>
      {at && <><span className="ant-bar-fill" /><span className="ant-bar-tick" /></>}
    </span>
  );
}

export type AntStatusLine = { text: ReactNode; tone?: AntTone };

export function AntStatusCard({ testid, tone, title, sub, value, valueTestid, lines }: {
  testid: string; tone: AntTone; title: string; sub?: string; value: ReactNode; valueTestid?: string; lines: AntStatusLine[];
}) {
  return (
    <div className="ant-status-card" data-testid={testid} data-ant-tone={tone}>
      <div className="ant-status-title">{title}{sub && <span className="ant-status-sub"> {sub}</span>}</div>
      <div className="ant-status-value" data-icon={ANT_TONE_ICON[tone]}><span data-testid={valueTestid}>{value}</span></div>
      {lines.map((l, i) => (
        <div key={i} className="ant-status-line" data-ant-tone={l.tone} data-icon={l.tone && ANT_TONE_ICON[l.tone]}>{l.text}</div>
      ))}
    </div>
  );
}
