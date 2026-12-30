/* Daily Shortlist: the path, the shapes, the one parser and the text splitter (2026-12-30). Ajay: "mirror actual timestamped chat
 * report, not latest scan or fabricated tickers". Backend backend/daily_shortlist/ stores the report and words everything; this
 * file only checks shapes. One bad row or group, or no raw text, fails the WHOLE answer: a shorter list is never drawn. Numbers
 * stay the text he wrote (28.60 is not 28.6). Display only. Docs docs/common_watch/daily_shortlist_2026_12_30.md. */

/** == backend daily_shortlist.constants API_PATH / TITLE (scripts/contracts.mjs pins both). */
export const DS_PATH = '/chart-maps/daily-shortlist';
export const DS_TITLE = 'Daily Shortlist';
/** The one key this section keeps: '1' open, '0' closed, by his own tap. */
export const DS_OPEN_KEY = 'cw.shortlistOpen';
/** The browser's own words, for when no answer could be read. Every other word is served. */
export const DS_FAILED = 'The report could not be read.';

export type DsRow = { symbol: string; words: string | null; trigger: string | null; stop: string | null; target: string | null };
export type DsGroup = {
  key: string; label: string | null; stated: boolean; note: string | null; source: string | null; as_of: string | null; rows: DsRow[];
};
export type DsSection = { key: string; title: string; groups: DsGroup[] };
export type DsReport = {
  id: string; when: string; source: string; data_as_of: string | null; received: string; is_latest: boolean; today: boolean;
  day_text: string | null; raw_text: string; sections: DsSection[];
};
/** `names` counts rows: a ticker in two groups counts twice. */
export type DsPast = { id: string; when: string; source: string; names: number };
const WORDS = [
  'none', 'not_stated', 'chart', 'history', 'latest', 'raw', 'data_time', 'data_time_missing', 'received', 'as_of', 'trigger', 'stop',
  'target', 'info',
] as const;
export type DsWords = Record<(typeof WORDS)[number], string>;
export type DsShown = {
  state: 'ready' | 'empty' | 'not_found'; title: string; words: DsWords; text: string | null; report: DsReport | null; history: DsPast[];
  history_total: number;
};
/** `off` and `error` carry nothing to draw. */
export type DsData = DsShown | { state: 'off' } | { state: 'error' };

type Obj = Record<string, unknown>;
/** Thrown inside `parseDs` only: whatever is wrong, the answer is not one. */
class Bad extends Error {}
const obj = (v: unknown): Obj => { if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Bad(); return v as Obj; };
const str = (v: unknown): string => { if (typeof v !== 'string' || !v.trim()) throw new Bad(); return v; };
const strOrNull = (v: unknown): string | null => (v === null ? null : str(v));
const bool = (v: unknown): boolean => { if (typeof v !== 'boolean') throw new Bad(); return v; };
const count = (v: unknown): number => { if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) throw new Bad(); return v; };
const all = <T>(v: unknown, f: (x: Obj) => T): T[] => { if (!Array.isArray(v)) throw new Bad(); return v.map((x) => f(obj(x))); };

const row = (r: Obj): DsRow => ({
  symbol: str(r.symbol), words: strOrNull(r.words), trigger: strOrNull(r.trigger), stop: strOrNull(r.stop), target: strOrNull(r.target),
});
function group(g: Obj): DsGroup {
  const stated = bool(g.stated), rows = all(g.rows, row);
  if (!stated && rows.length) throw new Bad();                    // "not mentioned" with names in it: the server refuses it too
  return { key: str(g.key), label: strOrNull(g.label), stated, note: strOrNull(g.note), source: strOrNull(g.source), as_of: strOrNull(g.as_of), rows };
}
function report(r: Obj): DsReport {
  const sections = all(r.sections, (s) => ({ key: str(s.key), title: str(s.title), groups: all(s.groups, group) }));
  if (!sections.length || sections.some((s) => !s.groups.length)) throw new Bad();
  return {
    id: str(r.id), when: str(r.when), source: str(r.source), data_as_of: strOrNull(r.data_as_of), received: str(r.received),
    is_latest: bool(r.is_latest), today: bool(r.today), day_text: strOrNull(r.day_text), raw_text: str(r.raw_text), sections,
  };
}

/** The whole answer, or null. Nothing is dropped, trimmed, reordered or turned into a number. */
export function parseDs(raw: unknown): DsData | null {
  try {
    const v = obj(raw);
    if (v.state === 'off' || v.state === 'error') return { state: v.state };
    if (v.state !== 'ready' && v.state !== 'empty' && v.state !== 'not_found') return null;
    const w = obj(v.words);
    const words = Object.fromEntries(WORDS.map((k) => [k, str(w[k])])) as DsWords;
    const ready = v.state === 'ready';
    if (!ready && v.report !== null) return null;
    return {
      state: v.state, title: str(v.title), words, text: ready ? strOrNull(v.text) : str(v.text), report: ready ? report(obj(v.report)) : null,
      history: all(v.history, (h) => ({ id: str(h.id), when: str(h.when), source: str(h.source), names: count(h.names) })),
      history_total: count(v.history_total),
    };
  } catch (e) {
    if (e instanceof Bad) return null;
    throw e;
  }
}

/** Every ticker the report has as a row, once each. */
export const dsSymbols = (r: DsReport): string[] => (
  [...new Set(r.sections.flatMap((s) => s.groups.flatMap((g) => g.rows.map((x) => x.symbol))))]
);

export type DsPiece = { text: string; symbol?: string };
const escaped = (s: string): string => s.replace(/[.*+?^${}()|[\]\\-]/g, '\\$&');

/** `text` cut at every one of `symbols`; the pieces joined are the text. Same symbol test as the server (check.py): a digit may
 *  follow, because he writes `TSEM130.83`. The longest name is tried first. A word in no row stays plain text. */
export function dsSplit(text: string, symbols: ReadonlyArray<string>): DsPiece[] {
  const names = [...new Set(symbols)].filter(Boolean).sort((a, b) => b.length - a.length);
  if (!names.length) return [{ text }];
  const at = new RegExp(`(?<![A-Za-z0-9.\\-])(?:${names.map(escaped).join('|')})(?![A-Za-z]|[.\\-][A-Za-z])`, 'g');
  const out: DsPiece[] = [];
  let from = 0;
  for (const m of text.matchAll(at)) {
    if (m.index! > from) out.push({ text: text.slice(from, m.index) });
    out.push({ text: m[0], symbol: m[0] });
    from = m.index! + m[0].length;
  }
  if (from < text.length || !out.length) out.push({ text: text.slice(from) });
  return out;
}

/** Open unless he closed it. */
export function readDsOpen(): boolean {
  try { return localStorage.getItem(DS_OPEN_KEY) !== '0'; } catch { return true; }
}
export function saveDsOpen(open: boolean): void {
  try { localStorage.setItem(DS_OPEN_KEY, open ? '1' : '0'); } catch { /* private mode: this visit only */ }
}
