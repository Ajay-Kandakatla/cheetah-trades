/* 📝 Surge and breakout notes on the 🏎️ Dual Momentum charts (2026-12-20, spec dm_surge §3.6).
 *
 * Ajay 2026-12-20: "Add notes on the charts with pointers on when the bursts happened and why when there are huge
 * surges of 20 to 30% in a month or sometimes a week". The backend (chart_maps/dm_surges.tile_block / board_block)
 * finds the surges, the breakouts and what was on file around them, and builds EVERY sentence and label. This module
 * only checks the served shape, looks rows up by date, joins served lines for a hover, and lays the chart notes out.
 * It formats no number and authors no sentence. Display only, UNMEASURED: it changes no gate, filter, sort or alert.
 *
 * Markers on the tile carry exactly `{date, kind}`; everything the chart prints is read from `tile.dm_surges` by date.
 */
import { textWidth } from './chartMaps';

export const DM_SURGE_KIND = 'dm_surge';
export const DM_EVENT_KIND = 'dm_event';
export const DM_BREAKOUT_KIND = 'dm_breakout';

/** The two families' colours (chartOverlays swatch = the chart's ink). Not used by any other family. */
export const DM_SURGE_COLOR = 'var(--cm-dm-surge, #a3e635)';
export const DM_BREAKOUT_COLOR = 'var(--cm-dm-breakout, #fb923c)';

/** Chart-note geometry, in viewBox units (PatternChart draws with the same values). */
export const DM_NOTE_FS = 8;
export const DM_NOTE_LINE_H = 9;
export const DM_NOTE_LEADER = 6;
export const DM_NOTE_GAP = 2;
export const DM_NOTE_X_PAD = 2;

export type DmSurgeRole = 'start' | 'during' | 'after';
export const DM_SURGE_ROLES: DmSurgeRole[] = ['start', 'during', 'after'];

export type DmSurgeItem = {
  role: DmSurgeRole;
  kind: string;
  date: string;
  text: string;
  url: string | null;
  mark?: string;
  word?: string;
};

export type DmSurgeRun = {
  date: string;
  high_date: string;
  pct: number;
  sessions: number | null;
  open: boolean;
  in_window: boolean;
  label: string;
  word: string;
  theme_note: string;
  start_kind: string | null;
  head: string;
  /* full detail (in_window) only */
  start_line?: string;
  during_line?: string;
  items?: DmSurgeItem[];
  items_more?: { start: number; during: number; after: number };
  group_line?: string;
  gaps_line?: string;
};

export type DmBreakout = { date: string; in_window: boolean; text: string };

export type DmSurgeBlock = {
  as_of: string | null;
  lookback_bars: number | null;
  runs: DmSurgeRun[];
  breakouts: DmBreakout[];
  runs_line: string | null;
  breakouts_line: string | null;
  window_note: string | null;
  caveat: string;
};

export type DmSurgeBoardNote = {
  headline: string;
  lines: string[];
  sources_line: string | null;
  counts_line: string | null;
  as_of: string | null;
};

const isObj = (x: unknown): x is Record<string, unknown> =>
  typeof x === 'object' && x !== null && !Array.isArray(x);
const str = (x: unknown): string => (typeof x === 'string' ? x : '');
const textOrNull = (x: unknown): string | null => (typeof x === 'string' && x.trim() !== '' ? x : null);
const fin = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);
const count = (x: unknown): number => {
  const n = fin(x);
  return n != null && n > 0 ? n : 0;
};

function parseItem(x: unknown): DmSurgeItem | null {
  if (!isObj(x)) return null;
  const role = x.role;
  if (role !== 'start' && role !== 'during' && role !== 'after') return null;
  const text = textOrNull(x.text);
  if (!text) return null;
  const out: DmSurgeItem = {
    role, kind: str(x.kind), date: str(x.date), text, url: textOrNull(x.url),
  };
  const mark = textOrNull(x.mark);
  if (mark) {
    out.mark = mark;
    out.word = str(x.word);
  }
  return out;
}

function parseRun(x: unknown): DmSurgeRun | null {
  if (!isObj(x)) return null;
  const date = textOrNull(x.date);
  const pct = fin(x.pct);
  if (!date || pct == null) return null;
  const run: DmSurgeRun = {
    date,
    high_date: str(x.high_date),
    pct,
    sessions: fin(x.sessions),
    open: x.open === true,
    in_window: x.in_window === true,
    label: str(x.label),
    word: str(x.word),
    theme_note: str(x.theme_note),
    start_kind: textOrNull(x.start_kind),
    head: str(x.head),
  };
  if (run.in_window) {
    run.start_line = str(x.start_line);
    run.during_line = str(x.during_line);
    run.items = (Array.isArray(x.items) ? x.items : []).map(parseItem).filter((i): i is DmSurgeItem => !!i);
    const more = isObj(x.items_more) ? x.items_more : {};
    run.items_more = { start: count(more.start), during: count(more.during), after: count(more.after) };
    run.group_line = str(x.group_line);
    run.gaps_line = str(x.gaps_line);
  }
  return run;
}

function parseBreakout(x: unknown): DmBreakout | null {
  if (!isObj(x)) return null;
  const date = textOrNull(x.date);
  if (!date) return null;
  return { date, in_window: x.in_window === true, text: str(x.text) };
}

/** The served tile block, checked. Rows with a missing date or a non-finite pct are dropped; null when no surge
 *  and no breakout is left (or the value is not a block at all). */
export function parseDmSurges(v: unknown): DmSurgeBlock | null {
  if (!isObj(v)) return null;
  const runs = (Array.isArray(v.runs) ? v.runs : []).map(parseRun).filter((r): r is DmSurgeRun => !!r);
  const breakouts = (Array.isArray(v.breakouts) ? v.breakouts : [])
    .map(parseBreakout).filter((b): b is DmBreakout => !!b);
  if (!runs.length && !breakouts.length) return null;
  return {
    as_of: textOrNull(v.as_of),
    lookback_bars: fin(v.lookback_bars),
    runs,
    breakouts,
    runs_line: textOrNull(v.runs_line),
    breakouts_line: textOrNull(v.breakouts_line),
    window_note: textOrNull(v.window_note),
    caveat: str(v.caveat),
  };
}

/** The served board block (`dual_momentum_board.surge_notes`), checked; null without a headline and a line. */
export function parseDmSurgeBoard(v: unknown): DmSurgeBoardNote | null {
  if (!isObj(v)) return null;
  const headline = textOrNull(v.headline);
  const lines = (Array.isArray(v.lines) ? v.lines : []).map(textOrNull).filter((l): l is string => !!l);
  if (!headline || !lines.length) return null;
  return {
    headline, lines,
    sources_line: textOrNull(v.sources_line),
    counts_line: textOrNull(v.counts_line),
    as_of: textOrNull(v.as_of),
  };
}

/** One check box governs the drawing AND the words (the key_levels precedent). Identity when neither is hidden;
 *  hiding surges empties `runs` (and their lines), hiding breakouts empties `breakouts`; both → null. */
export function filterDmSurges<T>(block: T, hideSurges: boolean, hideBreakouts: boolean): T | null {
  if (!hideSurges && !hideBreakouts) return block;
  if (!isObj(block)) return block ?? null;
  if (hideSurges && hideBreakouts) return null;
  const b = block as unknown as Record<string, unknown>;
  if (hideSurges) return { ...b, runs: [], runs_line: null, window_note: null } as unknown as T;
  return { ...b, breakouts: [], breakouts_line: null } as unknown as T;
}

const runsOf = (block: DmSurgeBlock | null | undefined): DmSurgeRun[] =>
  (block && Array.isArray(block.runs) ? block.runs : []);

/** The surge whose note sits on `date` (its first session), or null. */
export function runAt(block: DmSurgeBlock | null | undefined, date: string): DmSurgeRun | null {
  if (!date) return null;
  return runsOf(block).find((r) => r && r.date === date) ?? null;
}

/** The served items marked on `date` (a later-inside item's reaction bar), across every run; null when none. */
export function eventAt(
  block: DmSurgeBlock | null | undefined, date: string,
): { word: string; texts: string[] } | null {
  if (!date) return null;
  const hits: DmSurgeItem[] = [];
  for (const r of runsOf(block)) {
    for (const it of (r && Array.isArray(r.items) ? r.items : [])) {
      if (it && it.mark === date) hits.push(it);
    }
  }
  if (!hits.length) return null;
  return { word: str(hits[0].word), texts: hits.map((h) => h.text).filter((t) => !!t) };
}

/** The breakout served on `date`, or null. */
export function breakoutAt(block: DmSurgeBlock | null | undefined, date: string): DmBreakout | null {
  if (!date || !block || !Array.isArray(block.breakouts)) return null;
  return block.breakouts.find((b) => b && b.date === date) ?? null;
}

const joinLines = (parts: Array<string | null | undefined>): string =>
  parts.filter((p): p is string => typeof p === 'string' && p.trim() !== '').join('\n');

/** A surge note's hover: the served lines, the empty ones skipped, joined by a newline. */
export function surgeTitle(run: DmSurgeRun, caveat: string): string {
  const starts = (run.items || []).filter((it) => it.role === 'start').map((it) => it.text);
  return joinLines([run.head, run.start_line, ...starts, run.during_line, run.group_line, run.gaps_line, caveat]);
}

/** A later mark's hover: the served item texts, then the caveat. */
export function eventTitle(ev: { texts: string[] }, caveat: string): string {
  return joinLines([...(ev.texts || []), caveat]);
}

/* ── chart-note layout ─────────────────────────────────────────────────────── */

export type DmNoteIn = {
  key: string;
  /** 0 = a surge note, 1 = a later mark. */
  rank: 0 | 1;
  x: number;
  yLow: number;
  yHigh: number;
  label: string;
  word?: string;
  theme?: string;
};

export type DmNoteOut = {
  key: string;
  x: number;
  side: 'below' | 'above';
  anchor: 'start' | 'end';
  /** Where the leader leaves the bar. */
  tipY: number;
  /** The first line's baseline (= tipY when there is no text). */
  textY: number;
  lines: string[];
};

type Box = { x0: number; x1: number; y0: number; y1: number };

/** The text levels a mark tries, most text first; consecutive duplicates removed. */
export function dmNoteLevels(m: Pick<DmNoteIn, 'rank' | 'label' | 'word' | 'theme'>): string[][] {
  const word = m.word || '';
  const theme = m.theme || '';
  const levels: string[][] = [];
  if (m.rank === 1) {
    if (word) levels.push([word]);
  } else {
    const label = m.label || '';
    const two = [word, theme].filter(Boolean).join(' · ');
    levels.push(two ? [label, two] : [label]);
    if (word && theme) levels.push([label, word]);
    levels.push(word ? [word] : [label]);
  }
  levels.push([]);
  const out: string[][] = [];
  for (const l of levels) {
    const prev = out[out.length - 1];
    if (prev && prev.length === l.length && prev.every((s, i) => s === l[i])) continue;
    out.push(l);
  }
  return out;
}

/** The box a placed note's text covers, or null when it has no text. */
export function dmNoteTextBox(o: Pick<DmNoteOut, 'x' | 'anchor' | 'textY' | 'lines'>): Box | null {
  if (!o.lines.length) return null;
  const w = o.lines.reduce((mx, l) => Math.max(mx, textWidth(l, DM_NOTE_FS)), 0);
  const y0 = o.textY - DM_NOTE_FS;
  const y1 = y0 + o.lines.length * DM_NOTE_LINE_H;
  return o.anchor === 'start'
    ? { x0: o.x + DM_NOTE_X_PAD, x1: o.x + DM_NOTE_X_PAD + w, y0, y1 }
    : { x0: o.x - DM_NOTE_X_PAD - w, x1: o.x - DM_NOTE_X_PAD, y0, y1 };
}

const overlaps = (a: Box, b: Box) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

function place(
  m: DmNoteIn, lines: string[], side: 'below' | 'above',
  box: { plotW: number; top: number; bottom: number },
): DmNoteOut | null {
  const tipY = side === 'below' ? m.yLow + DM_NOTE_GAP : m.yHigh - DM_NOTE_GAP;
  const h = lines.length * DM_NOTE_LINE_H;
  const y0 = side === 'below' ? tipY + DM_NOTE_LEADER : tipY - DM_NOTE_LEADER - h;
  if (y0 < box.top || y0 + h > box.bottom) return null;
  const w = lines.reduce((mx, l) => Math.max(mx, textWidth(l, DM_NOTE_FS)), 0);
  let anchor: 'start' | 'end' = 'start';
  if (m.x + DM_NOTE_X_PAD + w > box.plotW) {
    anchor = 'end';
    if (m.x - DM_NOTE_X_PAD - w < 0) return null;
  }
  return { key: m.key, x: m.x, side, anchor, tipY, textY: y0 + DM_NOTE_FS, lines };
}

/** Lay the 📝 notes out on one chart. Surge notes before later marks; inside a rank the newest (rightmost) first.
 *  Each mark tries its text levels in order and, for EACH level, below the bar's low first, then above its high,
 *  before it gives up any text. No two texts overlap (2-D boxes), nothing leaves the box; same input → same output.
 *  Returned in input order. */
export function layoutDmNotes(
  marks: DmNoteIn[], box: { plotW: number; top: number; bottom: number },
): DmNoteOut[] {
  const order = marks.map((m, idx) => ({ m, idx })).sort((a, b) => (
    a.m.rank - b.m.rank || b.m.x - a.m.x || (a.m.key < b.m.key ? -1 : a.m.key > b.m.key ? 1 : 0) || a.idx - b.idx));
  const placed: Box[] = [];
  const res: Array<DmNoteOut | null> = marks.map(() => null);
  for (const { m, idx } of order) {
    let got: DmNoteOut | null = null;
    for (const lines of dmNoteLevels(m)) {
      if (!lines.length) break;
      for (const side of ['below', 'above'] as const) {
        const o = place(m, lines, side, box);
        if (!o) continue;
        const b = dmNoteTextBox(o)!;
        if (placed.some((p) => overlaps(p, b))) continue;
        got = o;
        placed.push(b);
        break;
      }
      if (got) break;
    }
    if (!got) {
      const below = m.yLow + DM_NOTE_GAP <= box.bottom;
      const tip = Math.min(box.bottom, Math.max(box.top, below ? m.yLow + DM_NOTE_GAP : m.yHigh - DM_NOTE_GAP));
      got = { key: m.key, x: m.x, side: below ? 'below' : 'above', anchor: 'start', tipY: tip, textY: tip, lines: [] };
    }
    res[idx] = got;
  }
  return res as DmNoteOut[];
}
