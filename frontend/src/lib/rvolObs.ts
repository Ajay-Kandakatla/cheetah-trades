/* Relative-volume observations beside the BNF, Oversold and Explosive Growth rows (spec_rvol §3.4 / §3.7, 2026-12-30).
 *
 * Ajay 2026-12-30: "show current RVOL, prior session RVOL and delta, threshold cross and turnover, with reversal vs
 * selling context" · "Missing/insufficient data = unavailable, not zero".
 *
 * Every level, count and sentence is SERVED (backend rvol_obs). This file reads the block and formats numbers: it types no
 * volume level and no session count, decides no mark, and never turns a missing value into a zero. Display only.
 * One word is added to a served sentence: "bar saved 10:26" gets the date of the served `written_at` (2026-12-30). */

export type RvolRead = {
  state: string; reason: string | null; text: string | null; as_of: string | null; written_at: string | null; settled: boolean;
  asof_text: string | null; rvol: number | null; prior_rvol: number | null; delta: number | null;
  mark_text: string | null; half_text: string | null; dollar_turnover: number | null;
  context: string | null; context_text: string | null; minute_text: string | null; title: string | null;
};
export type RvolGroup = { context: string | null; label: string; symbols: string[] };
export type RvolSection = { section: string; groups: RvolGroup[] };
export type RvolColumns = { rvol: string; turnover: string; context: string; base: string };
export type RvolBlock = {
  columns: RvolColumns; crossedText: string | null; settleText: string | null; intradayText: string | null;
  crossed: RvolSection[]; lines: string[]; reads: Record<string, unknown>;
};

/** The word for anything that could not be read. */
export const RVOL_NA = 'unavailable';
/** How many columns the block adds to a table. */
export const RVOL_COLS = 4;

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);

function sections(v: unknown): RvolSection[] {
  const out: RvolSection[] = [];
  for (const s of arr(v)) {
    if (!isObj(s)) continue;
    const key = str(s.section);
    if (!key) continue;
    const groups: RvolGroup[] = [];
    for (const g of arr(s.groups)) {
      if (!isObj(g)) continue;
      const label = str(g.label);
      const symbols = arr(g.symbols).map(str).filter((x): x is string => x !== null);
      if (label && symbols.length) groups.push({ context: str(g.context), label, symbols });
    }
    if (groups.length) out.push({ section: key, groups });
  }
  return out;
}

/** The served block, or null unless an object with `status: "ready"` and an object `reads`. Junk never throws. */
export function rvolBlock(v: unknown): RvolBlock | null {
  if (!isObj(v) || v.status !== 'ready' || !isObj(v.reads)) return null;
  const c = isObj(v.columns) ? v.columns : {};
  return {
    columns: {
      rvol: str(c.rvol) ?? 'Rel. volume', turnover: str(c.turnover) ?? '$ traded',
      context: str(c.context) ?? 'Volume context', base: str(c.base) ?? 'Same-time base',
    },
    crossedText: str(v.crossed_text),
    settleText: str(v.settle_text),
    intradayText: isObj(v.intraday) ? str(v.intraday.text) : null,
    crossed: sections(v.crossed),
    lines: arr(v.lines).map(str).filter((x): x is string => x !== null),
    reads: v.reads,
  };
}

/** The served sentence of an error block; null for anything else (a ready block, no block, junk). */
export function rvolFault(v: unknown): string | null {
  if (!isObj(v) || v.status !== 'error') return null;
  return str(v.text) ?? 'Relative volume could not be read.';
}

/** One name's served read, junk fields as null; null when the block holds none for it. */
export function rvolRead(block: RvolBlock, symbol: string): RvolRead | null {
  const r = Object.prototype.hasOwnProperty.call(block.reads, symbol) ? block.reads[symbol] : null;
  if (!isObj(r)) return null;
  return {
    state: str(r.state) ?? RVOL_NA, reason: str(r.reason), text: str(r.text), as_of: str(r.as_of),
    written_at: str(r.written_at), settled: r.settled === true,
    asof_text: str(r.asof_text), rvol: num(r.rvol), prior_rvol: num(r.prior_rvol), delta: num(r.delta),
    mark_text: str(r.mark_text), half_text: str(r.half_text), dollar_turnover: num(r.dollar_turnover),
    context: str(r.context), context_text: str(r.context_text), minute_text: str(r.minute_text), title: str(r.title),
  };
}

/** "2.35×"; a missing value reads "unavailable", never a zero. */
export const rvolTimes = (v: number | null): string => (v === null ? RVOL_NA : `${v.toFixed(2)}×`);
/** "+1.25" / "-0.30"; null when there is nothing to compare. */
export const rvolDelta = (v: number | null): string | null => (v === null ? null : `${v > 0 ? '+' : ''}${v.toFixed(2)}`);

export type RvolCellView = {
  ok: boolean; prior: string; priorMissing: boolean; now: string; delta: string | null;
  mark: string | null; notFinal: string | null; half: string | null; naText: string; hover: string | null;
};

/** The served "… bar saved 10:26" with its date, "… bar saved 12-29 10:26", from the same read's `written_at`. The served text
 *  unchanged for any other reason, a missing or malformed `written_at`, or a time that is not the one in the text. */
function naWords(r: RvolRead): string | null {
  if (r.reason !== 'partial_bar' || r.text === null) return r.text;
  const [, day, time] = /^\d+-(\d\d-\d\d)T(\d\d:\d\d)$/.exec(r.written_at ?? '') ?? [];
  const tail = `bar saved ${time}`;
  return day && r.text.endsWith(tail) ? `${r.text.slice(0, -tail.length)}bar saved ${day} ${time}` : r.text;
}

/** What the first cell prints. "Not final" and the half-day words stand beside a mark only; on an unmarked row the
 *  hover carries them, so a table of unsettled bars does not repeat one sentence on every line. */
export function rvolCellView(r: RvolRead | null): RvolCellView {
  const ok = r !== null && r.state === 'ok' && r.rvol !== null;
  const mark = ok ? r.mark_text : null;
  const half = ok ? r.half_text : null;
  const extra = half && !mark && !(r?.title ?? '').includes(half) ? half : null;
  return {
    ok, prior: rvolTimes(ok ? r.prior_rvol : null), priorMissing: ok && r.prior_rvol === null,
    now: rvolTimes(ok ? r.rvol : null), delta: rvolDelta(ok ? r.delta : null), mark,
    notFinal: mark ? (r?.asof_text ?? null) : null, half: mark ? half : null,
    naText: (r ? naWords(r) : null) ?? RVOL_NA, hover: [r?.title, extra].filter(Boolean).join(' ') || null,
  };
}

/** The crossed groups of one section, cut to the names drawn in that table; empty groups dropped. */
export function rvolCrossed(block: RvolBlock, section: string, drawn: readonly string[]): RvolGroup[] {
  const shown = new Set(drawn);
  return block.crossed.filter((s) => s.section === section).flatMap((s) => s.groups)
    .map((g) => ({ ...g, symbols: g.symbols.filter((x) => shown.has(x)) }))
    .filter((g) => g.symbols.length > 0);
}
