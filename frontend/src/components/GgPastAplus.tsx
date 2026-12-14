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
 * the served premarket span (gg-pa-ptag) — the served `sf_text`, hover = the served `sf_title`; a row without it draws exactly today's DOM. */
import { Link } from 'react-router-dom';
import { ggHref, type GgPastAplusBlock, type GgPastAplusQuiet } from '../lib/gajjala';
import { withSource } from '../lib/navSource';
import { GgWatchButton } from './GgWatchButton';
import { GgSfChip } from './GgSfChip';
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

/** 🅰️ the list UNDER the cards — one <details>, open only on a served boolean `true`. No row → nothing. */
export function GgPastAplusState({ block, search = '', back = '/chart-maps' }: {
  block: GgPastAplusBlock | null | undefined; search?: string; back?: string;
}) {
  if (!block || typeof block !== 'object') return null;
  const rows = ggPastAplusRows(block);
  if (!rows.length) return null;
  return (
    <details className="gg-potall gg-pa-quiet" data-testid="gg-pa-quiet" open={block.quiet_open === true}>
      <summary className="gg-dv-tr-summary" data-testid="gg-pa-quiet-summary">
        {servedText(block.quiet_summary) ? block.quiet_summary : LIST_FALLBACK}
      </summary>
      <ul className="gg-potall-rows" data-testid="gg-pa-rows">
        {rows.map((r, i) => {
          const sym = r.symbol as string;
          const href = ggHref(r.href);
          return (
            <li key={`${sym}-${i}`} className="gg-potall-row" data-testid={`gg-pa-row-${sym}`}
                data-why={servedText(r.why) ? r.why : undefined}>
              {href ? (
                <Link to={withSource(href, 'chart-maps', search)} state={{ from: back, label: 'Chart Maps' }}
                      data-testid={`gg-pa-link-${sym}`}><strong>{sym}</strong></Link>
              ) : <strong data-testid={`gg-pa-plain-${sym}`}>{sym}</strong>}
              {servedText(r.text) ? <span className="gg-potall-text" data-testid={`gg-pa-text-${sym}`}>{r.text}</span> : null}
              {servedText(r.ptag_text) ? (
                <span className="gg-potall-text gg-muted" data-testid={`gg-pa-ptag-${sym}`}>{r.ptag_text}</span>
              ) : null}
              {/* 🎓 2026-12-13 (stockfessor §3.8): the served Stock Fessor tag after the premarket span; no served key → nothing. */}
              <GgSfChip row={r} testid={`gg-sf-pa-${sym}`} />
              <GgWatchButton symbol={sym} />
            </li>
          );
        })}
      </ul>
    </details>
  );
}
