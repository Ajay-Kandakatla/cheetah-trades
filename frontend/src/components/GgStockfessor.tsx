/* GgStockfessor — the 🎓 Stock Fessor page's own words (2026-12-13, spec stockfessor rev 5 §3.6 / §3.8, WP-6 sf-fe-tab).
 *
 * Ajay 2026-12-13 (HIS Q1 "Own nightly list", Q9 "Everywhere"): his day-2 continuation on ANY previous-session runner of our
 * own nightly list — the names that held half on day 1, the first push over yesterday's high that fails, the reclaim.
 *
 * The page is the 🚩 board (GajjalaBoard) locked to the off-strip `stockfessor` sub; the cards are the board's own served
 * tiles in the served order (the house card path — the served state_label is the pill, whatever the state). This file draws
 * the served block the cards do not carry (models: GgPastAplus.tsx, GgHighSi.tsx):
 *
 * GgStockfessorPanel — on the landing, ABOVE the cards: the served title is the ONE line outside a fold (few words on
 * landing — STANDING declutter); then the served read-state line (GgStockfessorState) when `read_state` is not "ok" (or an ok
 * pass that counted no runner); then three <details>, all CLOSED by default: ⓘ (day, counts, his rule, sources, the honesty
 * words), 🏁 (the served head; rows = served words only, no %), and the quiet list (names with no card, served words).
 *
 * GgStockfessorState — the ONE served read-state line: `read_state` picks the served text (unread → unread_text, fault →
 * fault_text, off → off_text, no_list → no_list_text, ok → empty_text). An unknown read state prints nothing new. "No
 * runner" can only come from `empty_text`, so an unread / no_list read never says it.
 *
 * This file types no word and no number except the fold fallback marks; every string passes the servedText guard (a NaN /
 * undefined / null / number / empty string prints nothing). Display only — nothing here orders, filters, gates or pushes.
 * Shadow: nothing rings your phone. UNMEASURED. */
import { Link } from 'react-router-dom';
import { SymbolLink } from './SymbolLink';
import {
  ggHref, GG_SF_TRACK_ROW_KEYS,
  type GgStockfessorBlock, type GgStockfessorQuiet, type GgStockfessorTrack, type GgStockfessorTrackRow,
} from '../lib/gajjala';
import { withSource } from '../lib/navSource';
import '../styles/gajjala.css';

/** The house servedText guard (copied per file): a non-empty string, else nothing prints. */
function servedText(v: unknown): v is string {
  return typeof v === 'string' && v.trim() !== '';
}

/** The fold fallbacks — structural marks, no word (the served label / head / summary wins). */
const RULE_FALLBACK = 'ⓘ';
const TRACK_FALLBACK = '\u{1F3C1}';
const LIST_FALLBACK = '…';

/** read_state → the served key that carries its words (spec §3.6 read-state words). ok → empty_text (only an ok pass that
 *  counted 0 runners is served one). Any other value → no key → nothing. */
const READ_STATE_KEY: Readonly<Record<string, keyof GgStockfessorBlock>> = {
  ok: 'empty_text', unread: 'unread_text', fault: 'fault_text', off: 'off_text', no_list: 'no_list_text',
};

/** One served line on the gg-dv classes; nothing when the value is not a served string. */
function Line({ v, testid, cls = 'gg-dv-line gg-muted' }: { v: unknown; testid: string; cls?: string }) {
  if (!servedText(v)) return null;
  return <p className={cls} data-testid={testid}>{v}</p>;
}

const isBlock = (b: unknown): b is GgStockfessorBlock => !!b && typeof b === 'object' && !Array.isArray(b);

/** The served quiet rows that can print: an object with a served symbol. */
export function ggSfQuietRows(block: GgStockfessorBlock | null | undefined): GgStockfessorQuiet[] {
  const rows = isBlock(block) && Array.isArray(block.quiet) ? block.quiet : [];
  return rows.filter((r): r is GgStockfessorQuiet => !!r && typeof r === 'object' && servedText(r.symbol));
}

/** The served 🏁 rows that can print: an object. */
export function ggSfTrackRows(track: GgStockfessorTrack | null | undefined): GgStockfessorTrackRow[] {
  const rows = track && typeof track === 'object' && Array.isArray(track.rows) ? track.rows : [];
  return rows.filter((r): r is GgStockfessorTrackRow => !!r && typeof r === 'object' && !Array.isArray(r));
}

/** 🎓 the ONE served read-state line. A null / absent block draws nothing (the board's own gg-empty prints the served
 *  empty_note — the fault words — then). */
export function GgStockfessorState({ block }: { block: GgStockfessorBlock | null | undefined }) {
  if (!isBlock(block)) return null;
  const rs = typeof block.read_state === 'string' ? block.read_state : '';
  const key = Object.prototype.hasOwnProperty.call(READ_STATE_KEY, rs) ? READ_STATE_KEY[rs] : null;
  const v = key ? block[key] : null;
  if (!servedText(v)) return null;
  return <div className="cm-note" data-testid="gg-sf-read" data-read-state={rs}>{v}</div>;
}

/** 🏁 the served rows — every TRACK_ROW_KEYS cell is a served string printed as handed; no other key of a row is read. */
function TrackTable({ rows }: { rows: GgStockfessorTrackRow[] }) {
  return (
    <table className="gg-tr-table" data-testid="gg-sf-track-table">
      <tbody>
        {rows.map((r, i) => (
          <tr key={`${i}-${servedText(r.date) ? r.date : ''}-${servedText(r.symbol) ? r.symbol : ''}`}
              data-testid={`gg-sf-track-row-${i}`}>
            {GG_SF_TRACK_ROW_KEYS.map((k) => (
              <td key={k} data-testid={`gg-sf-track-${k}-${i}`}>{servedText(r[k]) ? (k === 'symbol' ? <SymbolLink symbol={r[k]!} /> : r[k]) : null}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** 🎓 the panel — the title on the landing, the rest in closed folds. A null / absent block (an older API, or a read fault —
 *  the board's served empty note says so) draws nothing. */
export function GgStockfessorPanel({ block, search = '', back = '/chart-maps' }: {
  block: GgStockfessorBlock | null | undefined; search?: string; back?: string;
}) {
  if (!isBlock(block)) return null;
  const track = block.track && typeof block.track === 'object' && !Array.isArray(block.track) ? block.track : null;
  const trRows = ggSfTrackRows(track);
  const quiet = ggSfQuietRows(block);
  const info = [block.day_text, block.counts_text, block.rule_text, block.sources_text, block.honesty_text].some(servedText);
  return (
    <section className="gg-dv gg-sf-panel" data-testid="gg-sf">
      {servedText(block.title) ? <h3 className="gg-dv-title" data-testid="gg-sf-title">{block.title}</h3> : null}
      <GgStockfessorState block={block} />
      {info ? (
        <details className="gg-dv-rule" data-testid="gg-sf-info">
          <summary data-testid="gg-sf-info-summary">{servedText(block.rule_label) ? block.rule_label : RULE_FALLBACK}</summary>
          <Line v={block.day_text} testid="gg-sf-day" />
          <Line v={block.counts_text} testid="gg-sf-counts" />
          <Line v={block.rule_text} testid="gg-sf-rule-text" cls="gg-dv-line" />
          <Line v={block.sources_text} testid="gg-sf-sources" />
          <Line v={block.honesty_text} testid="gg-sf-honesty" />
        </details>
      ) : null}
      {track ? (
        <details className="gg-dv-rule gg-sf-track" data-testid="gg-sf-track">
          <summary className="gg-dv-tr-summary" data-testid="gg-sf-track-head">
            {servedText(track.head_text) ? track.head_text : TRACK_FALLBACK}
          </summary>
          <Line v={track.summary_text} testid="gg-sf-track-summary" />
          <Line v={track.span_text} testid="gg-sf-track-span" />
          <Line v={track.rule_text} testid="gg-sf-track-rule" />
          {trRows.length ? <TrackTable rows={trRows} /> : <Line v={track.empty_text} testid="gg-sf-track-empty" />}
        </details>
      ) : null}
      {quiet.length ? (
        <details className="gg-potall gg-sf-quiet" data-testid="gg-sf-quiet">
          <summary className="gg-dv-tr-summary" data-testid="gg-sf-quiet-summary">
            {servedText(block.quiet_summary) ? block.quiet_summary : LIST_FALLBACK}
          </summary>
          <ul className="gg-potall-rows" data-testid="gg-sf-rows">
            {quiet.map((r, i) => {
              const sym = r.symbol as string;
              const href = ggHref(r.href);
              return (
                <li key={`${sym}-${i}`} className="gg-potall-row" data-testid={`gg-sf-row-${sym}`}
                    data-why={servedText(r.why) ? r.why : undefined}>
                  {href ? (
                    <Link to={withSource(href, 'chart-maps', search)} state={{ from: back, label: 'Chart Maps' }}
                          data-testid={`gg-sf-link-${sym}`}><strong>{sym}</strong></Link>
                  ) : <strong data-testid={`gg-sf-plain-${sym}`}>{sym}</strong>}
                  {servedText(r.text) ? <span className="gg-potall-text" data-testid={`gg-sf-text-${sym}`}>{r.text}</span> : null}
                </li>
              );
            })}
          </ul>
        </details>
      ) : null}
    </section>
  );
}
