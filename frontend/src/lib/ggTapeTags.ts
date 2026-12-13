/* 🏷 GG tape + premarket tags — types and the served-body readers (2026-12-10, spec tapetags §3.7 + spec tapetap
 * §3.7 rev 2, WP fe-tags).
 *
 * Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags".
 *
 * INFO ONLY: no comparator, no filter export — nothing here sorts, hides, gates or pushes. Every chip text, title, line
 * and reason is served: the 🅿️ rows by the batched GET /chart-maps/gajjala/tape-tags, the five tape tags by ONE name's
 * on-tap GET /chart-maps/gajjala/tape-tags/read (backend chart_maps/gg_tags/serve.py). This file types the keys of the
 * served order, the fold's as-of line and the three GG_TAPE_WORDS that print before anything is served. */

export const GG_TAPE_PATH = '/chart-maps/gajjala/tape-tags';
/** == backend gg_tags/api.py PATH_READ (contract). */
export const GG_TAPE_READ_PATH = '/chart-maps/gajjala/tape-tags/read';

/** The served order (backend gg_tags/constants.py KEYS) and the ONE chip outside the fold (VISIBLE): 🅿️. */
export const GG_TAPE_KEYS = ['pm', 'buyers', 'bursts', 'blocks', 'dark', 'retail'] as const;
export const GG_TAPE_VISIBLE: ReadonlyArray<string> = ['pm'];

/** The ONLY FE-typed words: nothing is served yet when they print (spec tapetap §3.7, HIS CALL 23). */
export const GG_TAPE_WORDS = {
  loading: 'reading the tape…',
  read: 'Read tape',
  failed: 'tape not read — the request failed',
} as const;

export type GgTapeTone = 'buy' | 'sell' | 'flat';

export type GgTapeTag = {
  key: string;
  text: string;
  value: number | null;
  tone: GgTapeTone;
  testing: boolean;
  title: string | null;
  lines: string[];
};

export type GgTapePm = {
  key: 'pm';
  text: string;
  pct: number | null;
  of: string | null;
  final: boolean;
  as_of_et: string | null;
  title: string | null;
  lines: string[];
  /** 🅿️ # (2026-12-13, spec ptag §3.4): the served count of sessions the chip printed — a served integer >= 2, else
   *  null. The served `text` already carries "#n"; the FE joins nothing. */
  count: number | null;
  count_text: string | null;
};

export type GgTapeRead = {
  as_of_et: string | null;
  read_at: number | null;
  n: number | null;
  final: boolean;
  notes: string[];
  tags: GgTapeTag[];
};

/** One batched row: 🅿️ only (the tape is read on tap, never batched). */
export type GgTapeRow = {
  pm: GgTapePm | null;
  pm_why: string | null;
};

export type GgTapePayload = {
  state: 'ok';
  session: string | null;
  live: boolean;
  max_symbols: number | null;
  ttl_sec: number | null;
  rows: Record<string, GgTapeRow>;
};

/** What the reader makes of a body: an ok payload, a LATCH (owner_only / off — ask no more this page life), or junk. */
export type GgTapeParsed = { kind: 'ok'; payload: GgTapePayload } | { kind: 'latch'; state: string } | { kind: 'bad' };

/** What the on-tap reader makes of ONE name's body: a read, the served reason it was not read, a LATCH, or junk.
 *  `session` = the body's own session: the page draws a read only while it equals the batched session [C2]. */
export type GgTapeReadParsed =
  | { kind: 'ok'; tape: GgTapeRead; session: string | null; live: boolean; staleAfterSec: number | null }
  | { kind: 'unread'; why: string; session: string | null }
  | { kind: 'latch'; state: string }
  | { kind: 'bad' };

/** One chip on screen: the pm block or a tape tag, in the served order. `count` only on a 🅿️ chip with a served # (≥ 2). */
export type GgTapeChip = { key: string; text: string; title: string | null; tone: GgTapeTone; tape: boolean; count?: number };

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x);
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() !== '' ? x : null);
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);
const strs = (x: unknown): string[] => (Array.isArray(x) ? x.filter((s): s is string => str(s) != null) : []);
const tone = (x: unknown): GgTapeTone => (x === 'buy' || x === 'sell' ? x : 'flat');
/** == backend gg_tags/serve.py COUNT_FROM (his "more than one", 2026-12-13): the server sends `count` only from here. */
const PM_COUNT_FROM = 2;
/** A served whole number >= PM_COUNT_FROM, else null — 1, 0, 2.5, "3", NaN, Infinity → null. */
const count = (x: unknown): number | null =>
  (typeof x === 'number' && Number.isInteger(x) && x >= PM_COUNT_FROM ? x : null);

function readTag(t: unknown): GgTapeTag | null {
  if (!isObj(t)) return null;
  const key = str(t.key);
  const text = str(t.text);
  if (!key || !text) return null;
  return { key, text, value: num(t.value), tone: tone(t.tone), testing: t.testing === true, title: str(t.title), lines: strs(t.lines) };
}

function readPm(p: unknown): GgTapePm | null {
  if (!isObj(p)) return null;
  const text = str(p.text);
  if (!text) return null;
  return { key: 'pm', text, pct: num(p.pct), of: str(p.of), final: p.final === true, as_of_et: str(p.as_of_et),
           title: str(p.title), lines: strs(p.lines), count: count(p.count), count_text: str(p.count_text) };
}

function readTape(t: unknown): GgTapeRead | null {
  if (!isObj(t) || !Array.isArray(t.tags)) return null;
  const tags = t.tags.map(readTag).filter((x): x is GgTapeTag => x != null);
  return { as_of_et: str(t.as_of_et), read_at: num(t.read_at), n: num(t.n), final: t.final === true,
           notes: strs(t.notes), tags };
}

function readRow(r: unknown): GgTapeRow | null {
  if (!isObj(r)) return null;
  const row: GgTapeRow = { pm: readPm(r.pm), pm_why: str(r.pm_why) };
  if (!row.pm && !row.pm_why) return null;
  return row;
}

/** The served body → ok / latch / bad. Any odd shape is `bad` (the hook fails quiet: no rows). */
export function parseGgTapeTags(j: unknown): GgTapeParsed {
  if (!isObj(j)) return { kind: 'bad' };
  if (j.state === 'owner_only' || j.state === 'off') return { kind: 'latch', state: j.state };
  if (j.state !== 'ok' || !isObj(j.rows)) return { kind: 'bad' };
  const rows: Record<string, GgTapeRow> = {};
  for (const [sym, r] of Object.entries(j.rows)) {
    if (!sym || sym === '__proto__') continue;
    const row = readRow(r);
    if (row) rows[sym.toUpperCase()] = row;
  }
  return {
    kind: 'ok',
    payload: { state: 'ok', session: str(j.session), live: j.live === true, max_symbols: num(j.max_symbols),
               ttl_sec: num(j.ttl_sec), rows },
  };
}

/** ONE name's on-tap body → ok / unread / latch / bad. `owner_only` / `off` latch; any other state is bad
 *  (`bad_symbol` included); `read: "ok"` needs a parsable tape; `read: "unread"` needs a non-empty why. */
export function parseGgTapeRead(j: unknown): GgTapeReadParsed {
  if (!isObj(j)) return { kind: 'bad' };
  if (j.state === 'owner_only' || j.state === 'off') return { kind: 'latch', state: j.state };
  if (j.state !== 'ok') return { kind: 'bad' };
  const session = str(j.session);
  if (j.read === 'ok') {
    const tape = readTape(j.tape);
    if (!tape) return { kind: 'bad' };
    return { kind: 'ok', tape, session, live: j.live === true, staleAfterSec: num(j.stale_after_sec) };
  }
  if (j.read === 'unread') {
    const why = str(j.why);
    if (!why) return { kind: 'bad' };
    return { kind: 'unread', why, session };
  }
  return { kind: 'bad' };
}

/** `"{n}m"` when the read is live AND older than the served stale_after_sec; null otherwise (never while not live). */
export function ggTapeAgeText(readAt: number | null, nowSec: number, staleAfterSec: number | null, live: boolean): string | null {
  if (!live || readAt == null || staleAfterSec == null) return null;
  if (!Number.isFinite(readAt) || !Number.isFinite(nowSec) || !Number.isFinite(staleAfterSec)) return null;
  const age = nowSec - readAt;
  if (!(age > staleAfterSec)) return null;
  return `${Math.floor(age / 60)}m`;
}

/** The 🅿️ chip of a batched row, or null (no row / no served pm). The text is the SERVED text verbatim (its "#n"
 *  included); no served title → the title is the text (2026-12-13); `count` rides along only when served (≥ 2). */
export function ggTapePmChip(row: GgTapeRow | null): GgTapeChip | null {
  if (!row?.pm) return null;
  const chip: GgTapeChip = { key: 'pm', text: row.pm.text, title: row.pm.title ?? row.pm.text, tone: 'flat', tape: false };
  if (row.pm.count != null) chip.count = row.pm.count;
  return chip;
}

/** The tape chips of ONE on-tap read, in the served order; null read → []. */
export function ggTapeChips(tape: GgTapeRead | null): GgTapeChip[] {
  return (tape?.tags ?? []).map((t) => ({ key: t.key, text: t.text, title: t.title, tone: t.tone, tape: true }));
}

/** The fold's as-of line (spec tapetags §3.6): live → "as of HH:MM ET"; final → "Final — read through HH:MM ET"; else
 *  "Read through HH:MM ET". No served time → null. */
export function ggTapeAsOfLine(tape: GgTapeRead | null, live: boolean): string | null {
  if (!tape?.as_of_et) return null;
  if (live) return `as of ${tape.as_of_et} ET`;
  if (tape.final) return `Final — read through ${tape.as_of_et} ET`;
  return `Read through ${tape.as_of_et} ET`;
}
