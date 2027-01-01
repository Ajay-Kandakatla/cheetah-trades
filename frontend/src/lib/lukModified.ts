/* lukModified — the pure half of the LUK-MODIFIED research tab (2026-12-31, spec §1 contract, §3 WP-B).
 *
 * The server owns every state, gap, slope and level (backend/chart_maps/luk_modified). This file holds the contract types,
 * the words, the list order and filters, and turns a served chart into the tile PatternChart draws. It decides nothing
 * about a stock. An absent value prints "unknown", never 0. */
import type { CmBar, CmCurve, CmLine, CmMarker, CmTile } from './chartMaps';
import { pxText } from './chartMaps';
import { EMA_TRIO } from './emaTrio';

export const LKM_PATH = '/chart-maps/luk-modified';
export const LKM_FEATURE_ID = 'luk-modified-2026-12-31';
/** The most symbols one intraday check may carry (contract §1). */
export const LKM_INTRADAY_MAX = 20;
/** The most chart requests open at once. */
export const LKM_CHARTS_IN_FLIGHT = 4;
export const LKM_ZOOM_BARS = 80;
export const LKM_POLL_MS = 5000;

export type LkmVariant = 'ND' | 'S' | 'W' | 'N' | 'D';
export type LkmState = 'watch' | 'bull_early' | 'bull_conf' | 'bear_early' | 'bear_conf';
export type LkmKind = 'merge' | 'pass_through';
export type LkmStatus = 'not_run' | 'running' | 'complete' | 'partial' | 'failed';
type Num = number | null;
type Curves = Record<'ema9' | 'ema21' | 'ema50', Num[]>;
export type LkmSlopes = { e9: Record<'1' | '3' | '5', Num>; e21: Record<'1' | '3' | '5', Num>; e50: Record<'5', Num> };
export type LkmContext = {
  e50_side: 'above_rising' | 'above_falling' | 'below_rising' | 'below_falling' | null;
  rs_qqq_21: Num; vol_ratio_3_50: Num; former_runner: boolean | null; avg_dollar_vol_50: Num; sector: string | null;
};
export type LkmRow = {
  symbol: string; state: LkmState; kind: LkmKind | null; fresh: boolean; bar_date: string; stale: boolean;
  close: Num; e9: Num; e21: Num; e50: Num; atr14: Num;
  gap_pct: Num; gap_pct_5ago: Num; gap_atr: Num; gap_atr_5ago: Num; dwell: Num;
  slopes: LkmSlopes; merge_date: string | null; turn_date: string | null; invalidation: Num; context: LkmContext;
};
/** The run the rows were read in: the last one that finished, also while a newer one runs or after it failed. */
export type LkmListRun = { run_id: string | null; status: LkmStatus; finished_at: string | null; as_of: string | null };
export type LkmScan = {
  variant: LkmVariant; run_id: string | null; status: LkmStatus; started_at: string | null; finished_at: string | null;
  as_of: string | null; total: Num; done: Num;
  coverage: Partial<Record<'universe' | 'read' | 'short_history' | 'stale' | 'no_bars' | 'failed', number>>;
  list?: LkmListRun | null;
  tau: Num; tau_source: string | null; counts: Partial<Record<LkmState, number>>; rows: LkmRow[]; unavailable?: string | null;
};
export type LkmMarkerKind = 'merge' | 'turn_bull' | 'turn_bear' | 'invalidated';
export type LkmChart = {
  symbol: string; bars: CmBar[]; curves: Curves;
  markers: { date: string; kind: LkmMarkerKind }[]; as_of: string | null; stale: boolean | null; after?: CmBar[]; curves_after?: Curves;
};
export type LkmChartAnswer = LkmChart | { unavailable: string };
export type LkmEvent = {
  event_id: string; symbol: string; state: LkmState; kind: LkmKind | null; variant: LkmVariant;
  bar_date: string; logged_at: string; close: Num; invalidation: Num;
};
export type LkmBucket = 'worst' | 'best' | 'random';
export type LkmCase = {
  symbol: string; signal_date: string; entry_date: string | null; entry: Num; stop: Num;
  exit_date: string | null; exit: Num; r_net: Num; bucket: LkmBucket; arm: string;
  /** The saved bars hold the signal date, so its chart can be drawn. null = the store could not be asked. */
  stored: boolean | null;
};
export type LkmStudy = { available: boolean; measured: Record<string, unknown> | null; cases: LkmCase[] };
/** null = the frame was read and is in no state; "unknown" = it could not be read (too few completed bars, or no frame). */
export type LkmFrame = LkmState | 'unknown' | null;
export type LkmIntradayRow = {
  symbol: string; frame_1m: LkmFrame; frame_5m: LkmFrame; bar_as_of: string | null;
  volume_ratio: Num; invalidation: Num; unavailable?: string | null;
};
export type LkmIntraday = { label: string; rows: LkmIntradayRow[] };

/* ── words ──────────────────────────────────────────────────────────────── */

export const LKM_VARIANTS: ReadonlyArray<{ key: LkmVariant; label: string }> = [
  { key: 'ND', label: 'ND · preferred' }, { key: 'S', label: 'S' }, { key: 'W', label: 'W' }, { key: 'N', label: 'N' },
  { key: 'D', label: 'D' },
];
/** The variant an arm of the study was read in, from the first word of its name; null for an arm of none of the five. */
export const lkmArmVariant = (arm: string): LkmVariant | null => LKM_VARIANTS.find((v) => v.key === arm.split('_')[0])?.key ?? null;
/** In list order. `tone` only picks the colour; the word is always printed with it. */
export const LKM_STATES: ReadonlyArray<{ key: LkmState; label: string; tone: 'bull' | 'bear' | 'watch' }> = [
  { key: 'bull_conf', label: 'Bull confirmed', tone: 'bull' },
  { key: 'bull_early', label: 'Bull early', tone: 'bull' },
  { key: 'watch', label: 'Watch', tone: 'watch' },
  { key: 'bear_early', label: 'Bear early', tone: 'bear' },
  { key: 'bear_conf', label: 'Bear confirmed', tone: 'bear' },
];
export const LKM_KINDS: ReadonlyArray<{ key: LkmKind; label: string }> = [
  { key: 'merge', label: 'Merge' }, { key: 'pass_through', label: 'Pass-through' },
];
/** Failures first. */
export const LKM_BUCKETS: ReadonlyArray<{ key: LkmBucket; label: string }> = [
  { key: 'worst', label: 'Worst' }, { key: 'best', label: 'Best' }, { key: 'random', label: 'Random' },
];
const SIDE: Record<string, string> = {
  above_rising: 'Above, 50 EMA rising', above_falling: 'Above, 50 EMA falling',
  below_rising: 'Below, 50 EMA rising', below_falling: 'Below, 50 EMA falling',
};
const MARK: Record<LkmMarkerKind, string> = {
  merge: 'Merge', turn_bull: 'Bull turn', turn_bear: 'Bear turn', invalidated: 'Invalidated',
};
export const LKM_UNKNOWN = 'unknown';
export const LKM_INTRADAY_LABEL = 'Intraday thresholds not validated';
export const stateOf = (s: LkmState) => LKM_STATES.find((x) => x.key === s) ?? { key: s, label: s, tone: 'watch' as const };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
export const fixed = (v: unknown, dp = 2, unit = ''): string => (num(v) ? `${v.toFixed(dp)}${unit}` : LKM_UNKNOWN);
export const signed = (v: unknown, dp = 2, unit = ''): string => (num(v) ? `${v > 0 ? '+' : ''}${v.toFixed(dp)}${unit}` : LKM_UNKNOWN);
export const price = (v: unknown): string => pxText(v) ?? LKM_UNKNOWN;
export const dollars = (v: unknown): string => {
  if (!num(v)) return LKM_UNKNOWN;
  return v >= 1e9 ? `$${(v / 1e9).toFixed(1)}B` : v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : `$${Math.round(v / 1e3)}K`;
};
export const sideWord = (s: string | null | undefined): string => (s && SIDE[s]) || LKM_UNKNOWN;
export const yesNo = (v: unknown): string => (v === true ? 'yes' : v === false ? 'no' : LKM_UNKNOWN);

/* ── list: filter and order ─────────────────────────────────────────────── */

export type LkmFilter = { state: LkmState | null; kind: LkmKind | null; find: string };
export function lkmFilter(rows: ReadonlyArray<LkmRow>, f: LkmFilter): LkmRow[] {
  const q = f.find.trim().toUpperCase();
  return rows.filter((r) => (!f.state || r.state === f.state) && (!f.kind || r.kind === f.kind) && (!q || r.symbol.includes(q)));
}

type Sort = { key: string; label: string; asc?: boolean; of: (r: LkmRow) => number | string | null };
/** Every slope and both gap units are offered: the list never picks one for him. `asc` = the order it starts in. */
export const LKM_SORTS: ReadonlyArray<{ group: string; items: ReadonlyArray<Sort> }> = [
  { group: 'State and gap', items: [
    { key: 'state', label: 'State', asc: true, of: (r) => LKM_STATES.findIndex((s) => s.key === r.state) },
    { key: 'gap_pct', label: 'Gap %', asc: true, of: (r) => r.gap_pct },
    { key: 'gap_atr', label: 'Gap in ranges', asc: true, of: (r) => r.gap_atr },
    { key: 'dwell', label: 'Dwell', of: (r) => r.dwell },
  ] },
  { group: 'Slope, % a bar', items: [
    ...(['e9', 'e21'] as const).flatMap((e) => (['1', '3', '5'] as const).map((n) => ({
      key: `slope_${e}_${n}`, label: `${e.slice(1)} EMA slope, ${n} bar${n === '1' ? '' : 's'}`, of: (r: LkmRow) => r.slopes?.[e]?.[n] ?? null,
    }))),
    { key: 'slope_e50_5', label: '50 EMA slope, 5 bars', of: (r) => r.slopes?.e50?.['5'] ?? null },
  ] },
  { group: 'Context', items: [
    { key: 'rs', label: 'Strength vs QQQ', of: (r) => r.context?.rs_qqq_21 ?? null },
    { key: 'volume', label: 'Volume, 3 vs 50 bars', of: (r) => r.context?.vol_ratio_3_50 ?? null },
    { key: 'dollar_volume', label: 'Dollar volume', of: (r) => r.context?.avg_dollar_vol_50 ?? null },
    { key: 'symbol', label: 'Symbol', asc: true, of: (r) => r.symbol },
  ] },
];
/** Ordered copy; `flip` turns the sort's own direction round. An unknown value is last either way; ties go by symbol. */
export function lkmSort(rows: ReadonlyArray<LkmRow>, key: string, flip = false): LkmRow[] {
  const s = LKM_SORTS.flatMap((g) => g.items).find((x) => x.key === key) ?? LKM_SORTS[0].items[0];
  const dir = (s.asc ? 1 : -1) * (flip ? -1 : 1);
  return [...rows].sort((a, b) => {
    const [x, y] = [s.of(a), s.of(b)];
    const [nx, ny] = [x == null || Number.isNaN(x), y == null || Number.isNaN(y)];
    if (nx !== ny) return nx ? 1 : -1;
    const d = nx ? 0 : typeof x === 'string' ? x.localeCompare(String(y)) : (x as number) - (y as number);
    return d ? d * dir : a.symbol.localeCompare(b.symbol);
  });
}

/** The ≤ 20 names one intraday check asks about: the run of 20 in the list that holds the name on the chart. */
export function lkmIntradayWindow(symbols: ReadonlyArray<string>, selected: string | null): string[] {
  const i = Math.max(0, selected ? symbols.indexOf(selected) : 0);
  const from = Math.floor(i / LKM_INTRADAY_MAX) * LKM_INTRADAY_MAX;
  return symbols.slice(from, from + LKM_INTRADAY_MAX);
}

/** Bucket by bucket; inside one, the cases that can be drawn first, otherwise in the study's own order. */
export function lkmCasesInOrder(cases: ReadonlyArray<LkmCase>): LkmCase[] {
  const late = (c: LkmCase) => (c.stored === false ? 1 : 0);
  return LKM_BUCKETS.flatMap((b) => cases.filter((c) => c.bucket === b.key).sort((x, y) => late(x) - late(y)));
}
/** The one line above the case lists: how many can be drawn, or that this is not known. */
export function lkmStoredWords(cases: ReadonlyArray<LkmCase>): string {
  const m = cases.length;
  if (cases.some((c) => typeof c.stored !== 'boolean')) return `How many of ${m} can be drawn is unknown: stored bars could not be read.`;
  const n = cases.filter((c) => c.stored).length;
  return `${n} of ${m} can be drawn${n < m ? '; older ones have no stored bars' : ''}`;
}

/* ── chart ──────────────────────────────────────────────────────────────── */

export const isLkmChart = (x: unknown): x is LkmChart =>
  !!x && typeof x === 'object' && Array.isArray((x as LkmChart).bars) && (x as LkmChart).bars.length > 0;

/** A rough width of a marker word in viewBox units at PatternChart's 9 px label. */
const wordW = (s: string) => s.length * 4.9 + 6;
/** The chart's dashed date lines. `ma_cross` is PatternChart's dashed line whose word sits at the foot of the price pane on
 *  the side with room: a fresh turn is at the right edge. Lines whose words would run into each other share one word list
 *  on the newest of them, and a word that still has no room is left off (the line stays; the dates are in the read-out). */
export function lkmMarkers(bars: ReadonlyArray<CmBar>, markers: ReadonlyArray<{ date: string; word: string }>, viewW = 620): CmMarker[] {
  const at = markers.map((m) => ({ ...m, i: bars.findIndex((b) => b.t === m.date) })).filter((m) => m.i >= 0)
    .sort((a, b) => b.i - a.i);
  const step = (viewW * 0.9) / Math.max(bars.length, 1);
  const groups: { i: number; date: string; words: string[] }[] = [];
  const out: CmMarker[] = [];
  for (const m of at) {
    const g = groups[groups.length - 1];
    if (g && (g.i - m.i) * step < wordW(m.word)) {
      if (!g.words.includes(m.word)) g.words.unshift(m.word);
      if (m.i !== g.i) out.push({ date: m.date, kind: 'ma_cross', label: '' });
    } else groups.push({ i: m.i, date: m.date, words: [m.word] });
  }
  const taken: [number, number][] = [];
  for (const g of groups) {
    const label = g.words.join(' · ');
    const x = (g.i + 0.5) * step;
    const box: [number, number] = x > (viewW * 0.9) / 2 ? [x - wordW(label), x] : [x, x + wordW(label)];
    const free = taken.every(([a, b]) => box[1] <= a || box[0] >= b);
    if (free) taken.push(box);
    out.push({ date: g.date, kind: 'ma_cross', label: free ? label : '' });
  }
  return out;
}

/** What belongs to the episode a row is in now. */
export type LkmEpisode = { merge_date: string | null; turn_date: string | null };
/** The marks of that episode: its merge, its turn, and the newest invalidation after both. Everything else is history. */
export function lkmEpisodeMarks(markers: LkmChart['markers'], ep: LkmEpisode | null | undefined): LkmChart['markers'] {
  const since = [ep?.merge_date, ep?.turn_date].filter((d): d is string => !!d).sort().at(-1);
  if (!since) return [];
  const ended = markers.filter((m) => m.kind === 'invalidated' && m.date > since).map((m) => m.date).sort().at(-1);
  return markers.filter((m) => (m.kind === 'merge' ? m.date === ep!.merge_date : m.kind === 'invalidated' ? m.date === ended : m.date === ep!.turn_date));
}

export type LkmTileOpts = {
  /** The row's own episode: its marks carry words. `allMarks` adds every other served mark, thin and wordless. */
  episode?: LkmEpisode | null; allMarks?: boolean;
  zoom?: boolean; line?: { price: number | null; label: string } | null; extraLines?: CmLine[];
  /** Study cases only: the served bars after the signal date. Never passed by the live view. */
  after?: ReadonlyArray<CmBar>; curvesAfter?: Curves; extraMarkers?: { date: string; word: string }[]; viewW?: number; mini?: boolean;
};
/** The tile PatternChart draws. A curve that is not one value per bar cannot be lined up, so it is left out. */
export function lkmTile(c: LkmChart, o: LkmTileOpts = {}): CmTile {
  const after = o.after ?? [];
  const from = o.zoom ? Math.max(0, c.bars.length - LKM_ZOOM_BARS) : 0;
  const bars = [...c.bars.slice(from), ...after];
  const curves: CmCurve[] = EMA_TRIO.flatMap((e) => {
    const v = c.curves?.[e.tone];
    if (!Array.isArray(v) || v.length !== c.bars.length) return [];
    const next = o.curvesAfter?.[e.tone];
    const tail = Array.isArray(next) && next.length === after.length ? next : after.map(() => null);
    return [{ tone: e.tone, label: e.curveLabel, values: [...v.slice(from), ...(after.length ? tail : [])], ...(o.mini ? { noLabel: true as const } : { keepLabel: true as const }) }];
  });
  const lines: CmLine[] = [...(o.extraLines ?? [])];
  if (num(o.line?.price)) lines.push({ price: o.line!.price as number, label: `${o.line!.label} ${price(o.line!.price)}`, tone: 'stop' });
  const now = lkmEpisodeMarks(c.markers ?? [], o.episode);
  const marks = [...now.map((m) => ({ date: m.date, word: MARK[m.kind] ?? m.kind })), ...(o.extraMarkers ?? [])];
  const named = lkmMarkers(bars, marks, o.viewW).map((m) => (o.mini ? { ...m, label: '' } : m));
  const old = new Set(o.allMarks && !o.mini ? (c.markers ?? []).map((m) => m.date) : []);
  for (const m of named) old.delete(m.date);
  const markers: CmMarker[] = [...bars.filter((b) => old.has(b.t)).map(({ t: date }) => ({ date, kind: 'ma_cross', label: '', faint: true as const })), ...named];
  return { symbol: c.symbol, href: '', bars, bands: [], lines, markers, curves, stats: [], why: '' };
}

export type LkmBarRead = { bar: CmBar; e9: Num; e21: Num; e50: Num; gap: Num };
/** One bar's numbers off the drawn tile (the hover line). The gap is |EMA 9 − EMA 21| as a share of that bar's close. */
export function lkmBarRead(tile: CmTile, i: number | null): LkmBarRead | null {
  const at = i ?? tile.bars.length - 1;
  const bar = tile.bars[at];
  if (!bar) return null;
  const of = (tone: string): Num => { const v = tile.curves?.find((c) => c.tone === tone)?.values[at]; return num(v) ? v : null; };
  const [e9, e21, e50] = [of('ema9'), of('ema21'), of('ema50')];
  return { bar, e9, e21, e50, gap: e9 != null && e21 != null && bar.c > 0 ? (100 * Math.abs(e9 - e21)) / bar.c : null };
}

/* ── chart loading: at most LKM_CHARTS_IN_FLIGHT at once, each name once a run ─────────────────────────────────── */

type Job<T> = { key: string; run: () => Promise<T>; promise: Promise<T>; ok: (v: T) => void; bad: (e: unknown) => void; waiting: number; started: boolean };
/** A small queue with a memory. `load` answers from memory, joins an open request, or waits its turn. `drop` gives up a
 *  turn nobody waits for any more (a flipped page). A failed load is not remembered, so the next look asks again. */
export class LkmChartQueue<T> {
  private seen = new Map<string, T>();
  private jobs = new Map<string, Job<T>>();
  private line: Job<T>[] = [];
  private open = 0;
  constructor(private readonly max = LKM_CHARTS_IN_FLIGHT) {}

  peek(key: string): T | undefined { return this.seen.get(key); }

  load(key: string, run: () => Promise<T>): Promise<T> {
    const have = this.seen.get(key);
    if (have !== undefined) return Promise.resolve(have);
    let job = this.jobs.get(key);
    if (!job) {
      let ok!: (v: T) => void;
      let bad!: (e: unknown) => void;
      const promise = new Promise<T>((a, b) => { ok = a; bad = b; });
      job = { key, run, promise, ok, bad, waiting: 0, started: false };
      this.jobs.set(key, job);
      this.line.push(job);
    }
    job.waiting += 1;
    this.next();
    return job.promise;
  }

  drop(key: string): void {
    const job = this.jobs.get(key);
    if (!job) return;
    job.waiting -= 1;
    if (job.waiting > 0 || job.started) return;
    this.jobs.delete(key);
    this.line = this.line.filter((j) => j !== job);
  }

  /** A new run: forget the live charts of every other one. Study charts do not depend on a run. */
  keep(prefix: string): void {
    for (const k of [...this.seen.keys()]) if (k.startsWith('live|') && !k.startsWith(prefix)) this.seen.delete(k);
  }

  private next(): void {
    while (this.open < this.max && this.line.length) {
      const job = this.line.shift()!;
      job.started = true;
      this.open += 1;
      job.run().then((v) => { this.seen.set(job.key, v); job.ok(v); }, job.bad).finally(() => {
        this.open -= 1;
        this.jobs.delete(job.key);
        this.next();
      });
    }
  }
}

/* ── saved choices (this browser only) ──────────────────────────────────── */

export type LkmLayout = 'book' | 'grid';
export const LKM_LAYOUT_KEY = 'lkm.layout';
export function readLkmLayout(): LkmLayout {
  try { return window.localStorage.getItem(LKM_LAYOUT_KEY) === 'grid' ? 'grid' : 'book'; } catch { return 'book'; }
}
export function saveLkmLayout(l: LkmLayout): void {
  try { window.localStorage.setItem(LKM_LAYOUT_KEY, l); } catch { /* private window: the choice lasts this visit */ }
}
/** "All marks": off until he turns it on. */
export const LKM_MARKS_KEY = 'lkm.marks';
export function readLkmMarks(): boolean {
  try { return window.localStorage.getItem(LKM_MARKS_KEY) === 'on'; } catch { return false; }
}
export function saveLkmMarks(on: boolean): void {
  try { window.localStorage.setItem(LKM_MARKS_KEY, on ? 'on' : 'off'); } catch { /* as above */ }
}
