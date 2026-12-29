/* 🎯 GgPocPanel — the POC tracker sub on 🚩 Gajjala's 5-min page (2026-11-28, spec sipoc §3.6, WP fe).
 *
 * Ajay 2026-11-28: "Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track
 * them on the SI tab stocks only.."
 *
 * 🔴 outside Gajjala's playbook (GG never uses POC) — display + record only: no push, no alert, no gate, no sort, no lane.
 * Drawn from the SERVED block only (chart_maps/gajjala/si_poc_tab.block → board.poc). This file types no word and formats
 * no number or date: every string passes the servedText guard (a NaN / undefined / null / number / empty string prints
 * nothing); it never sorts, counts or fetches.
 *
 *  1. null / absent block → the served `emptyNote` line only.
 *  2. Always visible: the summary · the as-of · the ⓘ toggle (the sub's key from GgSubFoldContext) · the fault / faults /
 *     empty lines (never folded) · the scoreboard (served heads × served rows; `data-verdict` on a word cell only when its
 *     served verdict is a string) · the day picker · ONE chart day of cards · the served rest line · the shown line.
 *  3. The day picker: the house markup (cm-phase / cm-phase-btn / cm-phase-on, role tab, aria-selected from the served
 *     `on`), one button per served `card_days` entry with a string key and a served label; a click hands the served key
 *     to `onDay` (the board puts it on the existing `span` query). Fewer than two entries → no picker.
 *  4. In the ⓘ fold (GgFoldBody): title, his words, the looks / held / window / split / arm / stop / excluded lines, the
 *     state table, a nested closed <details> for the unit table (its body mounts only while open), the rule, honesty.
 *  5. A card: the head (ticker link through ggHref, the served head line, the live line), the chips, the REAL chart
 *     (PatternChart chartOnly, the served axis, the bar size from the served `tf`), the day lines, the other / hold lines.
 *     A card whose tile is null or holds no bars is SKIPPED. React key `${symbol}-${date}` (a symbol repeats across days).
 * UNMEASURED. Not advice. */
import { useState } from 'react';
import { ServedLink } from './SymbolLink';
import { ggHref } from '../lib/gajjala';
import { tfBarMin } from '../lib/chartMaps';
import type {
  GgPocBlock, GgPocCard, GgPocChip, GgPocDayLine, GgPocDayPick, GgPocHead, GgPocScoreRow, GgPocStateRow, GgPocTableDay,
  GgPocTableRow, GgPocTile,
} from '../lib/ggPoc';
import { ExpandButton } from './ExpandButton';
import { PatternChart } from './PatternChart';
import { GgFoldBody, GgFoldToggle } from './GgFold';
import '../styles/gajjala.css';
import '../styles/ggPoc.css';

/** A served line prints only when it is a non-empty string — NaN / undefined / null / a number prints nothing. */
function servedText(v: unknown): v is string {
  return typeof v === 'string' && v.trim() !== '';
}

const isObj = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object' && !Array.isArray(x);

/** The chip tones the CSS knows (served `tone`, a hook only); anything else gets no tone class. */
const CHIP_TONES: ReadonlySet<string> = new Set(['good', 'warn', 'muted']);
/** The served verdict keys the CSS knows (separates | null | inverted | too_small) — any string is carried as served. */
const WORD_SUFFIX = '_word';

function Line({ v, testid, className = 'gg-dv-line gg-muted' }: { v: unknown; testid: string; className?: string }) {
  if (!servedText(v)) return null;
  return <p className={className} data-testid={testid}>{v}</p>;
}

/** The served-shape guard for a head list: `[key, label]` pairs of served strings, in the SERVED order. */
function headsOf(v: unknown): GgPocHead[] {
  if (!Array.isArray(v)) return [];
  return v.filter((h): h is GgPocHead => Array.isArray(h) && servedText(h[0]) && servedText(h[1]));
}

/** A row's served cell of one head key: from `cells` when served, else the row's own field of that name. */
function cellOf(row: Record<string, unknown>, key: string): unknown {
  return isObj(row.cells) ? row.cells[key] : row[key];
}

function Score({ heads, rows }: { heads: GgPocHead[]; rows: GgPocScoreRow[] }) {
  return (
    <div className="gg-tr-scroll gg-poc-scroll" data-testid="gg-poc-score-box">
      <table className="gg-tr-table gg-poc-table" data-testid="gg-poc-score">
        <thead>
          <tr>{heads.map(([k, label]) => <th key={k}>{label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const id = servedText(r.key) ? r.key : String(i);
            const verdicts = isObj(r.verdicts) ? r.verdicts : {};
            return (
              <tr key={`${id}-${i}`} data-testid={`gg-poc-score-${id}`}>
                {heads.map(([k]) => {
                  const v = cellOf(r as Record<string, unknown>, k);
                  const word = k.endsWith(WORD_SUFFIX);
                  const verdict = word ? verdicts[k.slice(0, -WORD_SUFFIX.length)] : undefined;
                  return (
                    <td key={k} className={word ? 'gg-tr-cell gg-poc-word' : 'gg-tr-cell'}
                        data-verdict={typeof verdict === 'string' && verdict ? verdict : undefined}>
                      {servedText(v) ? v : null}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function StateTable({ heads, rows }: { heads: GgPocHead[]; rows: GgPocStateRow[] }) {
  return (
    <div className="gg-tr-scroll gg-poc-scroll" data-testid="gg-poc-states-box">
      <table className="gg-tr-table gg-poc-table" data-testid="gg-poc-states">
        <thead>
          <tr>{heads.map(([k, label]) => <th key={k}>{label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${servedText(r.key) ? r.key : ''}-${i}`}>
              {heads.map(([k]) => {
                const v = cellOf(r as Record<string, unknown>, k);
                return <td key={k} className="gg-tr-cell">{servedText(v) ? v : null}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The served-shape guard for a day's rows: objects that carry a served symbol, in the SERVED order. */
function rowsOf(d: GgPocTableDay): GgPocTableRow[] {
  return Array.isArray(d.rows) ? d.rows.filter((r): r is GgPocTableRow => isObj(r) && servedText(r.symbol)) : [];
}

function UnitTables({ heads, days }: { heads: GgPocHead[]; days: GgPocTableDay[] }) {
  return (
    <div className="gg-tr-scroll gg-poc-scroll" data-testid="gg-poc-days">
      {days.map((d, i) => {
        const rows = rowsOf(d);
        if (!rows.length) return null;
        const id = servedText(d.date) ? d.date : String(i);
        return (
          <div key={`${id}-${i}`} className="gg-poc-day" data-testid={`gg-poc-unitday-${id}`}>
            <Line v={d.label} testid={`gg-poc-unitday-label-${id}`} className="gg-dv-day" />
            <table className="gg-tr-table gg-poc-table">
              <thead>
                <tr>{heads.map(([k, label]) => <th key={k}>{label}</th>)}</tr>
              </thead>
              <tbody>
                {rows.map((r, j) => {
                  const sym = r.symbol as string;
                  const href = ggHref(r.href);
                  return (
                    <tr key={`${sym}-${j}`} data-testid={`gg-poc-row-${id}-${sym}`}>
                      {heads.map(([k], c) => {
                        if (c) {
                          const v = cellOf(r as Record<string, unknown>, k);
                          return <td key={k} className="gg-tr-cell">{servedText(v) ? v : null}</td>;
                        }
                        return <td key={k} className="gg-tr-cell gg-poc-sym">{href ? <ServedLink href={href}>{sym}</ServedLink> : sym}</td>;
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        );
      })}
    </div>
  );
}

/** The nested unit table: ONE closed <details> under the served rule label's sibling; its body mounts only while open. */
function UnitFold({ b }: { b: GgPocBlock }) {
  const [open, setOpen] = useState(false);
  const heads = headsOf(b.heads);
  const days = heads.length && Array.isArray(b.days) ? b.days.filter((d): d is GgPocTableDay => isObj(d)) : [];
  if (!days.some((d) => rowsOf(d).length)) return null;
  const summary = servedText(b.summary_text) ? b.summary_text : null;
  return (
    <details className="gg-poc-units" data-testid="gg-poc-units" open={open}
             onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary data-testid="gg-poc-units-summary">{summary}</summary>
      {open ? <UnitTables heads={heads} days={days} /> : null}
    </details>
  );
}

/** The served day picker: entries with a served key and label, in the SERVED order; fewer than two → nothing. */
function picksOf(v: unknown): GgPocDayPick[] {
  return Array.isArray(v) ? v.filter((d): d is GgPocDayPick => isObj(d) && servedText(d.key) && servedText(d.label)) : [];
}

function DayPick({ days, onDay }: { days: GgPocDayPick[]; onDay: (key: string) => void }) {
  if (days.length < 2) return null;
  return (
    <div className="cm-phase gg-poc-daypick" role="tablist" data-testid="gg-poc-daypick">
      {days.map((d) => {
        const key = d.key as string;
        const on = d.on === true;
        return (
          <button key={key} type="button" role="tab" aria-selected={on} data-testid={`gg-poc-day-${key}`}
                  data-live={d.live === true ? 'true' : undefined}
                  className={`cm-phase-btn${on ? ' cm-phase-on' : ''}`} onClick={() => onDay(key)}>
            {d.label}
          </button>
        );
      })}
    </div>
  );
}

/** A card is drawn only with a served symbol and a tile that holds bars (the server never sends another; an older
 *  payload must not crash). */
function drawable(c: unknown): c is GgPocCard & { symbol: string; tile: GgPocTile } {
  if (!isObj(c) || !servedText(c.symbol)) return false;
  const t = c.tile;
  return isObj(t) && Array.isArray(t.bars) && t.bars.length > 0;
}

function Chips({ chips }: { chips: unknown }) {
  const kept = Array.isArray(chips) ? chips.filter((c): c is GgPocChip => isObj(c) && servedText(c.text)) : [];
  if (!kept.length) return null;
  return (
    <div className="gg-poc-chips">
      {kept.map((c, i) => {
        const key = servedText(c.key) ? c.key : String(i);
        const tone = typeof c.tone === 'string' && CHIP_TONES.has(c.tone) ? ` gg-poc-chip-${c.tone}` : '';
        return <span key={`${key}-${i}`} className={`gg-poc-chip${tone}`} data-testid={`gg-poc-chip-${key}`}>{c.text}</span>;
      })}
    </div>
  );
}

function Card({ c }: { c: GgPocCard & { symbol: string; tile: GgPocTile } }) {
  const sym = c.symbol;
  const date = servedText(c.date) ? c.date : '';
  const href = ggHref(c.href);
  const tile = c.tile;
  const days = Array.isArray(c.days) ? c.days.filter((d): d is GgPocDayLine => isObj(d) && (servedText(d.label) || servedText(d.text))) : [];
  return (
    <article className={c.live === true ? 'gg-poc-card gg-poc-live' : 'gg-poc-card'} data-testid={`gg-poc-card-${sym}-${date}`}>
      <div className="gg-poc-card-head">
        <span className="gg-poc-sym">{href ? <ServedLink href={href}>{sym}</ServedLink> : sym}</span>
        {servedText(c.head_text) ? <span className="gg-poc-head-text">{c.head_text}</span> : null}
        {servedText(c.live_text) ? <span className="gg-poc-live-text">{c.live_text}</span> : null}
        <ExpandButton symbol={sym} tf={tile.tf} from="POC" />
      </div>
      <Chips chips={c.chips} />
      <PatternChart tile={tile} chartOnly axis={tile.axis ?? null} barMin={tfBarMin(tile.tf) ?? undefined} volAvg={false} />
      {days.length ? (
        <ul className="gg-poc-daylines">
          {days.map((d, i) => (
            <li key={String(i)}>
              {servedText(d.label) ? <span className="gg-poc-daylabel">{d.label}</span> : null}
              {servedText(d.text) ? <span>{d.text}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
      <Line v={c.other_text} testid={`gg-poc-other-${sym}-${date}`} />
      <Line v={c.arm_text} testid={`gg-poc-arm-${sym}-${date}`} className="gg-dv-line" />
    </article>
  );
}

export function GgPocPanel({ block, emptyNote, onDay }: {
  block: GgPocBlock | null | undefined; emptyNote: string | null | undefined; onDay: (key: string) => void;
}) {
  if (!isObj(block)) {
    return servedText(emptyNote) ? <div className="cm-note" data-testid="gg-poc-note">{emptyNote}</div> : null;
  }
  const b = block as GgPocBlock;
  const scoreHeads = headsOf(b.score_heads);
  const scoreRows = scoreHeads.length && Array.isArray(b.score_rows)
    ? b.score_rows.filter((r): r is GgPocScoreRow => isObj(r)) : [];
  const stateHeads = headsOf(b.state_heads);
  const stateRows = stateHeads.length && Array.isArray(b.state_rows)
    ? b.state_rows.filter((r): r is GgPocStateRow => isObj(r)) : [];
  const picks = picksOf(b.card_days);
  const cards = Array.isArray(b.cards) ? b.cards.filter(drawable) : [];
  const rule = servedText(b.rule_label);
  return (
    <section className="gg-poc" data-testid="gg-poc">
      <div className="gg-poc-head">
        <Line v={b.summary_text} testid="gg-poc-summary" className="gg-dv-line gg-poc-summary" />
        <GgFoldToggle testid="gg-poc-toggle" controls="gg-poc-body" />
      </div>
      <Line v={b.asof_text} testid="gg-poc-asof" />
      <GgFoldBody id="gg-poc-body" testid="gg-poc-body">
        <div className="gg-poc-fold">
          {servedText(b.title) ? <h3 className="gg-dv-title" data-testid="gg-poc-title">{b.title}</h3> : null}
          {servedText(b.ask_text) ? <blockquote className="gg-dv-ask gg-muted" data-testid="gg-poc-ask">{b.ask_text}</blockquote> : null}
          <Line v={b.looks_text} testid="gg-poc-looks" className="gg-dv-line" />
          <Line v={b.held_text} testid="gg-poc-held" className="gg-dv-line" />
          <Line v={b.window_text} testid="gg-poc-window" />
          <Line v={b.split_text} testid="gg-poc-split" />
          <Line v={b.arm_text} testid="gg-poc-arm" />
          <Line v={b.stop_text} testid="gg-poc-stop" />
          <Line v={b.excluded_text} testid="gg-poc-excluded" />
          {stateRows.length ? <StateTable heads={stateHeads} rows={stateRows} /> : null}
          <UnitFold b={b} />
          {rule ? <p className="gg-dv-line gg-poc-rule-label" data-testid="gg-poc-rule-label">{b.rule_label}</p> : null}
          <Line v={b.rule_text} testid="gg-poc-rule" className="gg-dv-line" />
          <Line v={b.honesty} testid="gg-poc-honesty" />
        </div>
      </GgFoldBody>
      {servedText(b.fault_text) ? <p className="gg-dv-line cm-note cm-note-err" data-testid="gg-poc-fault">{b.fault_text}</p> : null}
      {servedText(b.faults_text) ? <p className="gg-dv-line cm-note" data-testid="gg-poc-faults">{b.faults_text}</p> : null}
      <Line v={b.empty_text} testid="gg-poc-empty" className="gg-dv-line" />
      {scoreRows.length ? <Score heads={scoreHeads} rows={scoreRows} /> : null}
      <DayPick days={picks} onDay={onDay} />
      {cards.length ? (
        <div className="gg-poc-cards" data-testid="gg-poc-cards">
          {cards.map((c) => <Card key={`${c.symbol}-${servedText(c.date) ? c.date : ''}`} c={c} />)}
        </div>
      ) : null}
      <Line v={b.rest_text} testid="gg-poc-rest" className="gg-dv-line" />
      <Line v={b.shown_text} testid="gg-poc-shown" />
    </section>
  );
}
