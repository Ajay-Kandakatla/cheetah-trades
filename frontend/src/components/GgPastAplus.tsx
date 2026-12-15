/* GgPastAplus — the 🅰️ Gajjala's A+ page's own words (2026-12-13, ptag spec §3.3, WP fe-page).
 *
 * Ajay 2026-12-13: "Can you add an A+ page in Gajjalas like SI.." · asked which list, "Next to Gajjala's watch gajjala A+
 * and need to sort it by activity again on previous day..".
 *
 * The page is the 🚩 board (GajjalaBoard) locked to the off-strip `past_aplus` sub; the cards are the board's own served
 * tiles in the served order. This file draws the two served pieces the cards do not carry (model: GgHighSi.tsx):
 *
 * GgPastAplusPanel — mounted ONLY inside the sub's closed ⓘ fold (never on the landing): the served title, window, activity
 * day, counts, order note, shown line, the 🎯 notes fault line, the owner's served premarket note (`ptag_note`), then the
 * served rule in its own <details>.
 *
 * GgPastAplusState — mounted UNDER the card grid (the GgPotAll "(6a) under the cards" pattern): ONE <details> listing the
 * names with no card this session (or past the card cut), in the served order. It opens only when the server says so
 * (`quiet_open === true` — no card at all); a served `"true"` / 1 / null keeps it closed. One line per served row: the
 * symbol as a link, the served text, the owner's served premarket sentence (`ptag_text`) in its own span, ➕ Watch.
 * No row → nothing; the "no card" line is the board's own gg-empty (the served empty_note).
 *
 * This file types no word and no number except the two fold fallback summaries; every string passes the servedText guard
 * (a NaN / undefined / null / number / empty string prints nothing). The premarket words are the SERVER's: this file
 * composes none and does not import the tape-tag chip. Display only — nothing here orders, filters, gates or pushes.
 * UNMEASURED.
 *
 * 🎓 2026-12-13 (stockfessor spec §3.8, WP-7): each list row carries the ONE served Stock Fessor chip (GgSfChip) right after
 * the served premarket span (gg-pa-ptag) — the served `sf_text`, hover = the served `sf_title`; a row without it draws exactly today's DOM.
 *
 * 2026-12-14 (spec lukaplus §3.4, WP fe-page) — the page may hold another A+ system's names too. Every word stays served:
 * - Panel: two more served lines after the counts — `src_counts_text` (gg-pa-src-counts) and `src_note` (gg-pa-src-note).
 * - State: the rows are split by the served `section`. A row whose `section` equals a served `others[i].key` goes to that
 *   system's own fold; every other row (absent / unknown section) stays in today's fold, drawn as today. Per system, in
 *   served order: a served `fault_text` line when its `state` is "fault" (drawn even with no row on the page), a served
 *   `partial_text` line, then its rows in one <details> with the served `summary`, open only on the boolean true.
 * - Each row of either fold: the served source chip (GgSrcChip) right after the symbol, today's text span, a both-name's
 *   served `other_text` in its own span (its `text` is never touched), the premarket span, the Stock Fessor chip, Watch.
 * - No served `others` and no served `src_text` → today's DOM, node for node. This file types no system word and no tag. */
import { Fragment } from 'react';
import { Link } from 'react-router-dom';
import { ggHref, type GgPastAplusBlock, type GgPastAplusOther, type GgPastAplusQuiet } from '../lib/gajjala';
import { withSource } from '../lib/navSource';
import { GgWatchButton } from './GgWatchButton';
import { GgSfChip } from './GgSfChip';
import { GgSrcChip } from './GgSrcChip';
import '../styles/gajjala.css';

/** The house servedText guard (copied per file): a non-empty string, else nothing prints. */
function servedText(v: unknown): v is string {
  return typeof v === 'string' && v.trim() !== '';
}

/** The two fold fallbacks — structural marks, no word (the served label / summary wins). */
const RULE_FALLBACK = 'ⓘ';
const LIST_FALLBACK = '…';

/** One served line on the gg-dv classes; nothing when the value is not a served string. */
function Line({ v, testid, cls = 'gg-dv-line gg-muted' }: { v: unknown; testid: string; cls?: string }) {
  if (!servedText(v)) return null;
  return <p className={cls} data-testid={testid}>{v}</p>;
}

/** The served list rows that can print: an object with a served symbol. */
export function ggPastAplusRows(block: GgPastAplusBlock | null | undefined): GgPastAplusQuiet[] {
  const rows = block && typeof block === 'object' && Array.isArray(block.quiet) ? block.quiet : [];
  return rows.filter((r): r is GgPastAplusQuiet => !!r && typeof r === 'object' && servedText(r.symbol));
}

/** The served other systems that can print: an object with a served `key`, in served order; a repeated key keeps its first
 *  entry (so no row is ever drawn twice). `others` absent / not an array → []. */
export function ggPastAplusOthers(block: GgPastAplusBlock | null | undefined): GgPastAplusOther[] {
  const raw: unknown = block && typeof block === 'object' ? block.others : null;
  if (!Array.isArray(raw)) return [];
  const seen = new Set<string>();
  const out: GgPastAplusOther[] = [];
  for (const o of raw) {
    if (!o || typeof o !== 'object') continue;
    const key = (o as GgPastAplusOther).key;
    if (!servedText(key) || seen.has(key)) continue;
    seen.add(key);
    out.push(o as GgPastAplusOther);
  }
  return out;
}

/** 🅰️ the panel — inside the sub's ⓘ fold only. A null / absent block (an older API, or a read fault — the board's served
 *  empty note says so) draws nothing. */
export function GgPastAplusPanel({ block }: { block: GgPastAplusBlock | null | undefined }) {
  if (!block || typeof block !== 'object') return null;
  return (
    <section className="gg-dv" data-testid="gg-pa">
      {servedText(block.title) ? <h3 className="gg-dv-title" data-testid="gg-pa-title">{block.title}</h3> : null}
      <Line v={block.window_text} testid="gg-pa-window" />
      <Line v={block.day_text} testid="gg-pa-day" />
      <Line v={block.counts_text} testid="gg-pa-counts" />
      <Line v={block.src_counts_text} testid="gg-pa-src-counts" />
      <Line v={block.src_note} testid="gg-pa-src-note" />
      <Line v={block.order_note} testid="gg-pa-order" />
      <Line v={block.shown_text} testid="gg-pa-shown" />
      <Line v={block.notes_fault_text} testid="gg-pa-notes-fault" cls="gg-dv-line cm-note" />
      <Line v={block.ptag_note} testid="gg-pa-ptag-note" />
      {servedText(block.rule_text) ? (
        <details className="gg-dv-rule" data-testid="gg-pa-rule">
          <summary>{servedText(block.rule_label) ? block.rule_label : RULE_FALLBACK}</summary>
          <p className="gg-dv-line" data-testid="gg-pa-rule-text">{block.rule_text}</p>
        </details>
      ) : null}
    </section>
  );
}

/** One served list row — the same DOM in every fold. */
function PaRow({ r, search, back }: { r: GgPastAplusQuiet; search: string; back: string }) {
  const sym = r.symbol as string;
  const href = ggHref(r.href);
  return (
    <li className="gg-potall-row" data-testid={`gg-pa-row-${sym}`}
        data-why={servedText(r.why) ? r.why : undefined}>
      {href ? (
        <Link to={withSource(href, 'chart-maps', search)} state={{ from: back, label: 'Chart Maps' }}
              data-testid={`gg-pa-link-${sym}`}><strong>{sym}</strong></Link>
      ) : <strong data-testid={`gg-pa-plain-${sym}`}>{sym}</strong>}
      {/* 2026-12-14 (lukaplus §3.4): the served source tag right after the symbol; no served key → nothing. */}
      <GgSrcChip row={r} testid={`gg-src-pa-${sym}`} />
      {servedText(r.text) ? <span className="gg-potall-text" data-testid={`gg-pa-text-${sym}`}>{r.text}</span> : null}
      {/* 2026-12-14 (lukaplus §3.4): a both-name's served other-system pill in its own span; `text` is untouched. */}
      {servedText(r.other_text) ? (
        <span className="gg-potall-text gg-muted" data-testid={`gg-pa-other-text-${sym}`}>{r.other_text}</span>
      ) : null}
      {servedText(r.ptag_text) ? (
        <span className="gg-potall-text gg-muted" data-testid={`gg-pa-ptag-${sym}`}>{r.ptag_text}</span>
      ) : null}
      {/* 🎓 2026-12-13 (stockfessor §3.8): the served Stock Fessor tag after the premarket span; no served key → nothing. */}
      <GgSfChip row={r} testid={`gg-sf-pa-${sym}`} />
      <GgWatchButton symbol={sym} />
    </li>
  );
}

/** 🅰️ the list UNDER the cards — today's ONE <details> (open only on a served boolean `true`), then, per served other
 *  system, its served fault / partial lines and its own fold. Nothing to draw → nothing. */
export function GgPastAplusState({ block, search = '', back = '/chart-maps' }: {
  block: GgPastAplusBlock | null | undefined; search?: string; back?: string;
}) {
  if (!block || typeof block !== 'object') return null;
  const all = ggPastAplusRows(block);
  const others = ggPastAplusOthers(block);
  const keys = new Set(others.map((o) => o.key as string));
  const rows = all.filter((r) => !(servedText(r.section) && keys.has(r.section)));
  const parts = others.map((o) => {
    const key = o.key as string;
    const mine = all.filter((r) => r.section === key);
    const fault = o.state === 'fault' && servedText(o.fault_text) ? o.fault_text : null;
    const partial = servedText(o.partial_text) ? o.partial_text : null;
    return { o, key, mine, fault, partial };
  }).filter((p) => p.fault !== null || p.partial !== null || p.mine.length > 0);
  if (!rows.length && !parts.length) return null;
  return (
    <>
      {rows.length ? (
        <details className="gg-potall gg-pa-quiet" data-testid="gg-pa-quiet" open={block.quiet_open === true}>
          <summary className="gg-dv-tr-summary" data-testid="gg-pa-quiet-summary">
            {servedText(block.quiet_summary) ? block.quiet_summary : LIST_FALLBACK}
          </summary>
          <ul className="gg-potall-rows" data-testid="gg-pa-rows">
            {rows.map((r, i) => <PaRow key={`${r.symbol}-${i}`} r={r} search={search} back={back} />)}
          </ul>
        </details>
      ) : null}
      {parts.map(({ o, key, mine, fault, partial }) => (
        <Fragment key={key}>
          {fault !== null ? <p className="gg-dv-line cm-note" data-testid={`gg-pa-other-fault-${key}`}>{fault}</p> : null}
          {partial !== null ? <p className="gg-dv-line cm-note" data-testid={`gg-pa-other-partial-${key}`}>{partial}</p> : null}
          {mine.length ? (
            <details className="gg-potall gg-pa-quiet" data-testid={`gg-pa-other-${key}`} open={o.open === true}>
              <summary className="gg-dv-tr-summary" data-testid={`gg-pa-other-summary-${key}`}>
                {servedText(o.summary) ? o.summary : LIST_FALLBACK}
              </summary>
              <ul className="gg-potall-rows" data-testid={`gg-pa-other-rows-${key}`}>
                {mine.map((r, i) => <PaRow key={`${r.symbol}-${i}`} r={r} search={search} back={back} />)}
              </ul>
            </details>
          ) : null}
        </Fragment>
      ))}
    </>
  );
}
