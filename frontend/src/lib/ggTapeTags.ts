/* 🏷 GG tape + premarket tags — types and the served-payload reader (2026-12-10, spec tapetags §3.7, WP fe-tags).
 *
 * Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags".
 *
 * INFO ONLY: no comparator, no filter export — nothing here sorts, hides, gates or pushes. Every chip text, title, line
 * and reason is served by GET /chart-maps/gajjala/tape-tags (backend chart_maps/gg_tags/serve.py); this file types the
 * keys of the served order and the fold's as-of line (spec §3.6 words) only. */

export const GG_TAPE_PATH = '/chart-maps/gajjala/tape-tags';

/** The served order (backend gg_tags/constants.py KEYS) and the two chips outside the fold (VISIBLE). */
export const GG_TAPE_KEYS = ['pm', 'buyers', 'bursts', 'blocks', 'dark', 'retail'] as const;
export const GG_TAPE_VISIBLE: ReadonlyArray<string> = ['pm', 'buyers'];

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
};

export type GgTapeRead = {
  as_of_et: string | null;
  read_at: number | null;
  n: number | null;
  stale: boolean;
  final: boolean;
  notes: string[];
  tags: GgTapeTag[];
};

export type GgTapeRow = {
  pm: GgTapePm | null;
  pm_why: string | null;
  tape: GgTapeRead | null;
  tape_why: string | null;
};

export type GgTapePayload = {
  state: 'ok';
  session: string | null;
  live: boolean;
  max_symbols: number | null;
  ttl_sec: number | null;
  stale_after_sec: number | null;
  rows: Record<string, GgTapeRow>;
};

/** What the reader makes of a body: an ok payload, a LATCH (owner_only / off — ask no more this page life), or junk. */
export type GgTapeParsed = { kind: 'ok'; payload: GgTapePayload } | { kind: 'latch'; state: string } | { kind: 'bad' };

/** One chip on screen: the pm block or a tape tag, in the served order. */
export type GgTapeChip = { key: string; text: string; title: string | null; tone: GgTapeTone; tape: boolean };

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x);
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() !== '' ? x : null);
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);
const strs = (x: unknown): string[] => (Array.isArray(x) ? x.filter((s): s is string => str(s) != null) : []);
const tone = (x: unknown): GgTapeTone => (x === 'buy' || x === 'sell' ? x : 'flat');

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
           title: str(p.title), lines: strs(p.lines) };
}

function readTape(t: unknown): GgTapeRead | null {
  if (!isObj(t) || !Array.isArray(t.tags)) return null;
  const tags = t.tags.map(readTag).filter((x): x is GgTapeTag => x != null);
  return { as_of_et: str(t.as_of_et), read_at: num(t.read_at), n: num(t.n), stale: t.stale === true, final: t.final === true,
           notes: strs(t.notes), tags };
}

function readRow(r: unknown): GgTapeRow | null {
  if (!isObj(r)) return null;
  const row: GgTapeRow = { pm: readPm(r.pm), pm_why: str(r.pm_why), tape: readTape(r.tape), tape_why: str(r.tape_why) };
  if (!row.pm && !row.pm_why && !row.tape && !row.tape_why) return null;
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
               ttl_sec: num(j.ttl_sec), stale_after_sec: num(j.stale_after_sec), rows },
  };
}

/** `"{n}m"` when the read is live AND older than the served stale_after_sec; null otherwise (never while not live). */
export function ggTapeAgeText(readAt: number | null, nowSec: number, staleAfterSec: number | null, live: boolean): string | null {
  if (!live || readAt == null || staleAfterSec == null) return null;
  if (!Number.isFinite(readAt) || !Number.isFinite(nowSec) || !Number.isFinite(staleAfterSec)) return null;
  const age = nowSec - readAt;
  if (!(age > staleAfterSec)) return null;
  return `${Math.floor(age / 60)}m`;
}

/** The chips of `row` whose key is in `keys`, in the served order (🅿️ first, then the tape tags as served). */
export function ggTapeVisible(row: GgTapeRow | null, keys: ReadonlyArray<string>): GgTapeChip[] {
  if (!row) return [];
  const out: GgTapeChip[] = [];
  if (row.pm && keys.includes('pm')) out.push({ key: 'pm', text: row.pm.text, title: row.pm.title, tone: 'flat', tape: false });
  for (const t of row.tape?.tags ?? []) {
    if (keys.includes(t.key)) out.push({ key: t.key, text: t.text, title: t.title, tone: t.tone, tape: true });
  }
  return out;
}

/** The fold's as-of line (spec §3.6): live → "as of HH:MM ET"; final → "Final — read through HH:MM ET"; else
 *  "Read through HH:MM ET". No served time → null. */
export function ggTapeAsOfLine(tape: GgTapeRead | null, live: boolean): string | null {
  if (!tape?.as_of_et) return null;
  if (live) return `as of ${tape.as_of_et} ET`;
  if (tape.final) return `Final — read through ${tape.as_of_et} ET`;
  return `Read through ${tape.as_of_et} ET`;
}
