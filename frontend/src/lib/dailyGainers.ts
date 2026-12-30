/* Daily Gainers · previous session: the paths, the shapes and the two parsers (2026-12-29). Ajay (relayed 12-29): "Do this
 * everyday please and add it to Ajay Watch list section with Orderblock value and Volume profile charts.. remove them the next
 * day." PURE. Backend backend/daily_gainers/ builds and words everything; this file only checks shapes: a junk row is dropped,
 * a missing number stays missing (never 0), and rows are kept apart from the last good list. The profile goes through the one
 * 📊 parser (lib/ggwVProfile). Display only. Docs docs/common_watch/daily_gainers_2026_12_29.md. */
import { parseFrame, type GgwFrame } from './gajjalaWatch';
import { parseGgwVProfile, type GgwVProfile } from './ggwVProfile';
import { cwSameName } from './commonWatch';
import type { PcSpan } from '../components/PatternChart';

/** == backend daily_gainers.constants API_PATH / CHART_PATH / TITLE (scripts/contracts.mjs pins the three). */
export const DG_PATH = '/chart-maps/daily-gainers';
export const DG_CHART_PREFIX = '/chart-maps/daily-gainers/chart/';
export const DG_TITLE = 'Daily Gainers · previous session';
export const dgChartPath = (symbol: string): string => `${DG_CHART_PREFIX}${encodeURIComponent(symbol)}`;

/** The browser's own words. Every word about a stock, a date or a status is served. */
export const DG_WORDS = {
  loading: 'Loading…', listFailed: 'Could not load the list.', chartFailed: 'Could not load this chart.', again: 'Try again',
  charts: 'Charts', how: 'How this list works', estimate: 'How the volume is estimated', broken: 'Broken', estimated: 'estimated',
} as const;

const STATES = ['ready', 'pending', 'stale', 'never', 'off', 'owner_only', 'error'] as const;
export type DgState = (typeof STATES)[number];
export type DgChip = { key: string; text: string; tone: 'warn' | 'muted'; title: string | null };
export type DgText = { state: string; text: string };
export type DgRow = {
  rank: number; symbol: string; close: number | null; chg_pct: number | null; dollar_vol: number | null; chips: DgChip[];
  zone_line: { status: string; text: string } | null; profile_line: string | null;
};
export type DgHeld = { symbol: string; close: number | null; chg_pct: number | null; reason_text: string | null; chips: DgChip[] };
export type DgGroup = { key: string; title: string; note: string | null; total: number; rows: DgHeld[] };
/** What one list draws: the current one, or the last good one inside its own fold. */
export type DgPart = { session: string | null; coverage: DgText | null; finality: DgText | null; rows: DgRow[]; groups: DgGroup[] };
export type DgData = DgPart & {
  state: DgState; status_text: string | null; empty_text: string | null; built_at: string | null;
  server_ms: number | null; until_ms: number | null; last_good: DgPart | null; notes: string[]; method_text: string | null;
};

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const ms = (v: unknown): number | null => { const t = Date.parse(str(v) ?? ''); return Number.isFinite(t) ? t : null; };
/** Every item of a served list that parses; anything else is dropped. */
const each = <T>(v: unknown, f: (x: Record<string, unknown>) => T | null): T[] => (
  (Array.isArray(v) ? v : []).flatMap((x) => { const got = isObj(x) ? f(x) : null; return got == null ? [] : [got]; })
);
const words = (v: unknown): DgText | null => {
  const text = isObj(v) ? str(v.text) : null;
  return isObj(v) && text ? { state: str(v.state) ?? '', text } : null;
};
const chips = (v: unknown): DgChip[] => each(v, (c) => {
  const text = str(c.text);
  return text ? { key: str(c.key) ?? text, text, tone: c.tone === 'warn' ? 'warn' : 'muted', title: str(c.title) } : null;
});

function row(r: Record<string, unknown>): DgRow | null {
  const symbol = str(r.symbol), rank = num(r.rank), zone = isObj(r.zone_line) ? r.zone_line : {};
  const text = str(zone.text);
  if (!symbol || rank == null) return null;
  return {
    rank, symbol, close: num(r.close), chg_pct: num(r.chg_pct), dollar_vol: num(r.dollar_vol), chips: chips(r.chips),
    zone_line: text ? { status: str(zone.status) ?? '', text } : null, profile_line: str(r.profile_line),
  };
}
const held = (r: Record<string, unknown>): DgHeld | null => {
  const symbol = str(r.symbol);
  return symbol ? { symbol, close: num(r.close), chg_pct: num(r.chg_pct), reason_text: str(r.reason_text), chips: chips(r.chips) } : null;
};
const part = (v: Record<string, unknown>): DgPart => ({
  session: str(v.session), coverage: words(v.coverage), finality: words(v.finality), rows: each(v.rows, row),
  groups: each(v.groups, (g) => {
    const title = str(g.title), rows = each(g.rows, held);
    return title ? { key: str(g.key) ?? title, title, note: str(g.note), total: num(g.total) ?? rows.length, rows } : null;
  }),
});

/** The list answer, or null for anything that is not one. Only `ready` carries rows of its own; only `pending` and `stale`
 *  carry a last good list, so an old list can never be drawn as the current one. */
export function parseDg(v: unknown): DgData | null {
  if (!isObj(v)) return null;
  const state = STATES.find((s) => s === v.state);
  if (!state) return null;
  const own = part(v);
  const old = (state === 'pending' || state === 'stale') && isObj(v.last_good) ? part(v.last_good) : null;
  return {
    ...own, ...(state === 'ready' ? {} : { rows: [], groups: [] }),
    state, status_text: str(v.status_text), empty_text: str(v.empty_text),
    built_at: isObj(v.last_success) ? str(v.last_success.built_at) : null,
    server_ms: ms(v.server_now), until_ms: ms(v.current_until), last_good: old,
    notes: (Array.isArray(v.notes) ? v.notes : []).flatMap((n) => str(n) ?? []), method_text: str(v.method_text),
  };
}

export type DgFrame = { tf: string; label: string; state: string; frame: GgwFrame; empty_text: string | null; source_text: string | null };
export type DgProfile = GgwVProfile & { label: string | null; method_text: string | null };
export type DgBlock = {
  lo: number; hi: number; formed: string; age: number | null; status: string; status_text: string; broken_on: string | null;
  invalidation: number | null;
};
export type DgChart = {
  frames: DgFrame[]; as_of_text: string | null; vwap_text: string | null;
  session: DgProfile | null; session_text: string | null; daily: DgProfile | null; daily_text: string | null;
  heading: string | null; note: string | null; as_of: string | null; blocks: DgBlock[];
};
/** `text` = the server's own reason for having no chart. */
export type DgChartAnswer = { chart: DgChart; text: null } | { chart: null; text: string };

const goodBar = (b: unknown): boolean => isObj(b) && str(b.t) != null && [b.o, b.h, b.l, b.c].every((x) => num(x) != null);
function frame(v: Record<string, unknown>, symbol: string): DgFrame | null {
  const f = parseFrame(v, symbol);
  if (!f || !f.tile.bars.every(goodBar)) return null;
  return { tf: f.tf, label: f.label, state: str(v.state) ?? '', frame: f, empty_text: str(v.empty_text), source_text: str(v.source_text) };
}
const profile = (v: unknown): DgProfile | null => {
  const p = parseGgwVProfile(v);
  return p && isObj(v) ? { ...p, label: str(v.label), method_text: str(v.method_text) } : null;
};
function block(b: Record<string, unknown>): DgBlock | null {
  const lo = num(b.lo), hi = num(b.hi), formed = str(b.formed), status_text = str(b.status_text);
  if (lo == null || hi == null || lo > hi || !formed || !status_text) return null;
  return {
    lo, hi, formed, status_text, status: str(b.status) ?? '', age: num(b.age_sessions), broken_on: str(b.broken_on),
    invalidation: num(b.invalidation),
  };
}

/** The chart answer for `symbol`, or null for anything else (another name's chart included). */
export function parseDgChart(v: unknown, symbol: string): DgChartAnswer | null {
  if (!isObj(v) || !str(v.symbol) || !cwSameName(v.symbol as string, symbol)) return null;
  if (v.state !== 'ok') { const text = str(v.text); return text ? { chart: null, text } : null; }
  const frames = each(v.frames, (f) => frame(f, symbol));
  if (!frames.length) return null;
  const p = isObj(v.profiles) ? v.profiles : {}, b = isObj(v.blocks) ? v.blocks : {};
  return { text: null, chart: {
    frames, as_of_text: str(v.as_of_text), vwap_text: str(v.vwap_text),
    session: profile(p.session), session_text: str(p.session_text), daily: profile(p.daily), daily_text: str(p.daily_text),
    heading: str(b.heading), note: str(b.note), as_of: str(b.as_of), blocks: each(b.items, block),
  } };
}

/** The frame shown first: 5-min, else the first with bars, else Daily. */
export const dgFirstFrame = (frames: ReadonlyArray<DgFrame>): DgFrame | undefined => {
  const drawn = (f: DgFrame) => f.frame.tile.bars.length > 0;
  return frames.find((f) => f.tf === '5m' && drawn(f)) ?? frames.find(drawn) ?? frames.find((f) => f.tf === '1D') ?? frames[0];
};

/* ── numbers ──────────────────────────────────────────────────────────────────────────────────────────────────────── */

/** Same rule as the served words: 4 decimals under $1, else 2. */
export const dgPx = (v: number): string => v.toFixed(Math.abs(v) < 1 ? 4 : 2);
export const dgRange = (b: Pick<DgBlock, 'lo' | 'hi'>): string => `${dgPx(b.lo)}–${dgPx(b.hi)}`;
export const dgPct = (v: number): string => `${v > 0 ? '▲ +' : v < 0 ? '▼ −' : ''}${Math.abs(v).toFixed(1)}%`;
/** '2026-12-29' → '12-29'. */
export const dgDay = (iso: string): string => iso.slice(5, 10);

const MARK: Record<string, string> = { intact: '✓', broken: '✕', unknown: '?' };
export const dgMark = (status: string): string | null => MARK[status] ?? null;
const TONE: Record<string, string> = { intact: 'var(--positive)', broken: 'var(--negative)' };

/** The boxes on the daily chart: from the block's own bar to the bar that broke it, else to the last bar. A bar that is not on
 *  the chart → no box (the table still lists the block). A broken block's box carries no price label: a name with many
 *  broken blocks had the labels overlapping each other and the EMA labels; its numbers are in the Broken fold. */
export function dgSpans(bars: ReadonlyArray<{ t: string }>, blocks: ReadonlyArray<DgBlock>): PcSpan[] {
  const at = (day: string) => bars.findIndex((x) => x.t.slice(0, 10) === day);
  return blocks.flatMap((b) => {
    const i0 = at(b.formed), i1 = b.broken_on ? at(b.broken_on) : bars.length - 1;
    if (i0 < 0 || i1 < i0) return [];
    return [{ kind: 'base' as const, i0, i1, lo: b.lo, hi: b.hi, label: b.status === 'broken' ? '' : dgRange(b), title: b.status_text, color: TONE[b.status] ?? 'var(--warn)' }];
  });
}
