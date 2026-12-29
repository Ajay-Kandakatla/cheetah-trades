/* 📐 SEPA Short Term rule charts — the served chart, parsed and turned into PatternChart inputs (P6, 2026-12-25).
 *
 * Ajay 2026-12-25: "I am hoping our app charts can also show this detailed i love these" · "I need each strategy only
 * have the the required emas of tha straegy" · "also please honor the time frames of the strategies..".
 *
 * GET /sepa/short-term/chart/{rule}/{symbol} serves ONE row's chart: the bars of the rule's own frame (weekly for 5W,
 * monthly for MO, daily otherwise; an unfinished week / month `dev: true`), only the lines that rule's picks name, the
 * row's pivot / stop / boxes / marks by DATE. This file computes no average, level or date: it validates the reply and
 * maps served dates to bar indexes. The line set and every label are the server's (backend sepa/short_term/charts.py).
 * EMA 9 / 21 / 50 of these candles (2026-12-28) ride beside `lines` on their own key; SstRuleChart draws them under the lines.
 */
import type { CmBar, CmCurve, CmLineTone, CmTile } from './chartMaps';
import type { PcMark, PcMarkShape, PcOverlay, PcSeg, PcSpan } from '../components/PatternChart';
import type { ServedVolAvg } from './volumePane';
import { alignEmaOverlay } from './emaNumbers';

export const SST_CHART_PATH = '/sepa/short-term/chart';

export function sstChartPath(rule: string, symbol: string): string {
  return `${SST_CHART_PATH}/${encodeURIComponent((rule || '').trim().toUpperCase())}/`
    + `${encodeURIComponent((symbol || '').trim().toUpperCase())}`;
}

export type SstChartBar = { t: string; t1: string; o: number; h: number; l: number; c: number; v: number | null; dev?: boolean };
export type SstChartLine = {
  id: string; label: string; short: string; role: string; kind: string; n?: number; pct?: number;
  values: (number | null)[];
};
export type SstChartBox = { id: string; t0: string; t1: string; lo: number | null; hi: number | null; label: string; kind: string; tone: string };
export type SstChartLevel = { id: string; price: number; t0: string; t1: string; label: string };
export type SstChartMark = { id: string; t: string; on: string; shape: string; text: string; title: string; place: string };
export type SstChartFact = { label: string; value: string };
/** The last EMA 9 / 21 of this chart's own candles, computed on the server from every completed period it holds, with the
 *  as-of and the count the chips print (2026-12-28). No EMA is ever in `lines`. */
export type SstEmaRead = {
  frame: string; unit: 'day' | 'week' | 'month'; ema9: number | null; ema21: number | null; n: number; as_of: string | null; why: string | null;
};
export type SstChart = {
  v: number; strategy: string; symbol: string; rule: string; title: string; frame: 'D' | 'W' | 'M';
  frame_text: string; as_of: string | null;
  bars: SstChartBar[]; lines: SstChartLine[];
  volume_avg: { n: number; label: string; values: (number | null)[] } | null;
  boxes: SstChartBox[]; levels: SstChartLevel[]; marks: SstChartMark[]; bar_labels: { t: string; text: string }[];
  facts: SstChartFact[]; notes: string[]; missing: string[]; ema_read: SstEmaRead | null;
  /** EMA 9 / 21 / 50, one value per bar. [] = tried, none could be computed; absent = not served. */
  ema_overlay?: CmCurve[];
};
export type SstChartParsed =
  | { phase: 'ready'; chart: SstChart; reason: null }
  | { phase: 'missing'; chart: null; reason: string }
  | { phase: 'warming'; chart: null; reason: string | null }
  | { phase: 'error'; chart: null; reason: string };

const isObj = (v: unknown): v is Record<string, unknown> => v != null && typeof v === 'object' && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const str = (v: unknown): v is string => typeof v === 'string';
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const numOrNull = (v: unknown): number | null => (fin(v) ? v : null);

export const BAD_REPLY = 'the chart reply did not parse';

/** The served bars: rising unique days, finite OHLC; a bad bar rejects the whole chart (never a partial drawing). */
function parseBars(raw: unknown): SstChartBar[] | null {
  if (!Array.isArray(raw) || !raw.length) return null;
  const out: SstChartBar[] = [];
  let prev = '';
  for (const b of raw) {
    if (!isObj(b) || !str(b.t) || !DAY.test(b.t) || !(b.t > prev)) return null;
    if (!fin(b.o) || !fin(b.h) || !fin(b.l) || !fin(b.c)) return null;
    const t1 = str(b.t1) && DAY.test(b.t1) ? b.t1 : b.t;
    out.push({ t: b.t, t1, o: b.o, h: b.h, l: b.l, c: b.c, v: numOrNull(b.v), dev: b.dev === true });
    prev = b.t;
  }
  return out;
}

const EMA_READ_OF = { D: ['Daily', 'day'], W: ['Weekly', 'week'], M: ['Monthly', 'month'] } as const;

/** Served `ema_read`; an unknown shape, or a frame word that is not its unit's → null (never a guessed number). */
export function parseSstEmaRead(raw: unknown): SstEmaRead | null {
  if (!isObj(raw)) return null;
  const own = Object.values(EMA_READ_OF).find(([frame, unit]) => raw.frame === frame && raw.unit === unit);
  const num = (v: unknown) => v === null || fin(v);
  if (!own || !num(raw.ema9) || !num(raw.ema21) || !fin(raw.n)) return null;
  return { frame: own[0], unit: own[1], ema9: numOrNull(raw.ema9), ema21: numOrNull(raw.ema21), n: raw.n,
           as_of: str(raw.as_of) && DAY.test(raw.as_of) ? raw.as_of : null, why: str(raw.why) && raw.why ? raw.why : null };
}

/** The word of a chart's own frame. */
export const sstFrameWord = (frame: SstChart['frame']): string => EMA_READ_OF[frame][0];

function parseChart(raw: unknown): SstChart | null {
  if (!isObj(raw)) return null;
  const bars = parseBars(raw.bars);
  if (!bars) return null;
  const n = bars.length;
  const frame = raw.frame === 'W' || raw.frame === 'M' ? raw.frame : raw.frame === 'D' ? 'D' : null;
  if (!frame || !str(raw.rule) || !str(raw.symbol)) return null;
  const lines: SstChartLine[] = [];
  for (const l of Array.isArray(raw.lines) ? raw.lines : []) {
    if (!isObj(l) || !str(l.id) || !Array.isArray(l.values) || l.values.length !== n) return null;
    lines.push({ id: l.id, label: str(l.label) ? l.label : l.id, short: str(l.short) ? l.short : l.id,
                 role: str(l.role) ? l.role : '', kind: str(l.kind) ? l.kind : '', n: fin(l.n) ? l.n : undefined,
                 pct: fin(l.pct) ? l.pct : undefined, values: l.values.map(numOrNull) });
  }
  let volume_avg: SstChart['volume_avg'] = null;
  if (isObj(raw.volume_avg) && fin(raw.volume_avg.n) && Array.isArray(raw.volume_avg.values)
      && raw.volume_avg.values.length === n) {
    volume_avg = { n: raw.volume_avg.n, label: str(raw.volume_avg.label) ? raw.volume_avg.label : '',
                   values: raw.volume_avg.values.map(numOrNull) };
  }
  const arr = (v: unknown) => (Array.isArray(v) ? v.filter(isObj) : []);
  const boxes = arr(raw.boxes).filter((b) => str(b.t0) && str(b.t1)).map((b) => ({
    id: String(b.id ?? ''), t0: b.t0 as string, t1: b.t1 as string, lo: numOrNull(b.lo), hi: numOrNull(b.hi),
    label: str(b.label) ? b.label : '', kind: str(b.kind) ? b.kind : 'window', tone: str(b.tone) ? b.tone : '',
  }));
  const levels = arr(raw.levels).filter((l) => fin(l.price) && str(l.t0) && str(l.t1)).map((l) => ({
    id: String(l.id ?? ''), price: l.price as number, t0: l.t0 as string, t1: l.t1 as string,
    label: str(l.label) ? l.label : '',
  }));
  const marks = arr(raw.marks).filter((m) => str(m.t) && str(m.shape)).map((m) => ({
    id: String(m.id ?? ''), t: m.t as string, on: str(m.on) ? m.on : (m.t as string), shape: m.shape as string,
    text: str(m.text) ? m.text : '', title: str(m.title) ? m.title : '', place: m.place === 'above' ? 'above' : 'below',
  }));
  const bar_labels = arr(raw.bar_labels).filter((x) => str(x.t) && str(x.text))
    .map((x) => ({ t: x.t as string, text: x.text as string }));
  const facts = arr(raw.facts).filter((f) => str(f.label) && str(f.value))
    .map((f) => ({ label: f.label as string, value: f.value as string }));
  const read = parseSstEmaRead(raw.ema_read);
  const emas = alignEmaOverlay(raw.ema_overlay, n);
  const strs = (v: unknown) => (Array.isArray(v) ? v.filter(str) : []);
  return {
    v: fin(raw.v) ? raw.v : 1, strategy: str(raw.strategy) ? raw.strategy : 'sst', symbol: raw.symbol, rule: raw.rule,
    title: str(raw.title) ? raw.title : raw.rule, frame, frame_text: str(raw.frame_text) ? raw.frame_text : '',
    as_of: str(raw.as_of) ? raw.as_of : null, bars, lines, volume_avg, boxes, levels, marks, bar_labels, facts,
    notes: strs(raw.notes), missing: strs(raw.missing), ema_read: read?.frame === sstFrameWord(frame) ? read : null,
    ...(emas ? { ema_overlay: emas } : {}),
  };
}

/** The route's reply → one of four phases. `missing` = a plain served reason (no row, no bars, bars changed). */
export function parseSstChartReply(raw: unknown): SstChartParsed {
  if (!isObj(raw)) return { phase: 'error', chart: null, reason: BAD_REPLY };
  if (raw.state === 'warming') return { phase: 'warming', chart: null, reason: str(raw.missing) ? raw.missing : null };
  if (raw.state === 'error') return { phase: 'error', chart: null, reason: str(raw.reason) ? raw.reason : 'the list could not be read' };
  if (raw.state !== 'ready') return { phase: 'error', chart: null, reason: BAD_REPLY };
  if (raw.chart == null) {
    return str(raw.missing) && raw.missing
      ? { phase: 'missing', chart: null, reason: raw.missing }
      : { phase: 'error', chart: null, reason: BAD_REPLY };
  }
  const chart = parseChart(raw.chart);
  return chart ? { phase: 'ready', chart, reason: null } : { phase: 'error', chart: null, reason: BAD_REPLY };
}

/* ── colours: existing app variables only (no new hex), one per served line id ──────────────────────────────── */
export const SST_LINE_COLOR: Record<string, string> = {
  ma20: 'var(--cm-mint, #6ee7b7)',
  ma35: 'var(--cm-teal, #14b8a6)',
  ma50: 'var(--cm-vcp, #2563eb)',
  ma150: 'var(--cm-pink, #ec4899)',
  ma200: 'var(--gold, #c9a227)',
  under50_tag: 'var(--cm-slate, #64748b)',
  under50_max: 'var(--cm-slate, #64748b)',
};
const LINE_TONE: Record<string, CmLineTone> = { ma20: 'sma20', ma50: 'sma50', ma200: 'sma200', under50_tag: 'va', under50_max: 'va' };
const LINE_DASH: Record<string, string> = { ma35: '4,2', under50_tag: '3,3', under50_max: '6,3' };
export const PIVOT_COLOR = 'var(--positive, #22c55e)';
export const STOP_COLOR = 'var(--negative, #ef4444)';
export const PRIOR_COLOR = 'var(--text-muted, #94a3b8)';
const STRIP_COLOR: Record<string, string> = {
  stage1: 'var(--text-muted, #94a3b8)', stage2: 'var(--positive, #22c55e)',
  stage3: 'var(--warn, #e8a33d)', stage4: 'var(--negative, #ef4444)',
};
const SHAPES: ReadonlySet<string> = new Set(['up', 'up_old', 'x', 'lost', 'stop', 'text']);

/** One drawn legend entry; only what is drawn is listed. */
export type SstLegendItem = { key: string; label: string; color: string; kind: 'line' | 'dash' | 'box' | 'glyph' | 'text' };

const MARK_LEGEND: Record<string, string> = {
  up: '▲ first close above the pivot', up_old: '△ earlier break', x: '✕ earlier break failed',
  lost: '○ closed back under the pivot', stop: '■ stop hit',
};

export type SstPlot = { tile: CmTile; overlay: PcOverlay; legend: SstLegendItem[]; volAvg: boolean };

/** Bar index of a served bar stamp `t` (marks / labels / box edges are served on a bar's own `t`). */
function indexer(bars: SstChartBar[]): (t: string) => number {
  const at = new Map<string, number>();
  bars.forEach((b, i) => at.set(b.t, i));
  return (t: string) => at.get(t) ?? -1;
}

/** The served chart → PatternChart's tile + opt-in overlay + legend. Draws only what was served. */
export function toPlot(ch: SstChart): SstPlot {
  const ix = indexer(ch.bars);
  const n = ch.bars.length;
  const bars: CmBar[] = ch.bars.map((b) => ({ t: b.t, o: b.o, h: b.h, l: b.l, c: b.c, v: b.v == null ? NaN : b.v }));
  const colors: Record<string, string> = {};
  const curves: CmCurve[] = [];
  const legend: SstLegendItem[] = [];
  for (const l of ch.lines) {
    if (!l.values.some((v) => v != null)) continue;
    const color = SST_LINE_COLOR[l.id] || 'var(--text-muted, #94a3b8)';
    colors[l.short] = color;
    const c: CmCurve = { tone: LINE_TONE[l.id] || 'neutral', label: l.short, values: l.values };
    if (LINE_DASH[l.id]) c.dash = LINE_DASH[l.id];
    curves.push(c);
    legend.push({ key: l.id, label: l.label, color, kind: LINE_DASH[l.id] ? 'dash' : 'line' });
  }
  const segs: PcSeg[] = [];
  for (const lv of ch.levels) {
    const i0 = ix(lv.t0);
    const i1 = ix(lv.t1);
    if (i0 < 0 || i1 < i0) continue;
    if (lv.id === 'pivot' || lv.id === 'stop') {
      const vals: (number | null)[] = Array.from({ length: n }, (_, i) => (i >= i0 && i <= i1 ? lv.price : null));
      if (i0 === i1) continue;
      const label = lv.id;
      colors[label] = lv.id === 'pivot' ? PIVOT_COLOR : STOP_COLOR;
      curves.push({ tone: lv.id === 'pivot' ? 'buy' : 'stop', label, values: vals, ...(lv.id === 'stop' ? { dash: '6,3' } : {}) });
      legend.push({ key: lv.id, label: lv.label || label, color: colors[label], kind: lv.id === 'stop' ? 'dash' : 'line' });
    } else {
      segs.push({ i0, i1, price: lv.price, color: PRIOR_COLOR, dash: '2,3', title: lv.label });
    }
  }
  if (segs.length) legend.push({ key: 'prior_pivot', label: 'earlier pivot (history only)', color: PRIOR_COLOR, kind: 'dash' });
  const spans: PcSpan[] = [];
  const kinds = new Set<string>();
  for (const b of ch.boxes) {
    const i0 = ix(b.t0);
    const i1 = ix(b.t1);
    if (i0 < 0 || i1 < i0) continue;
    const kind: PcSpan['kind'] = b.kind === 'base' ? 'base' : b.kind === 'strip' ? 'strip' : 'window';
    spans.push({ i0, i1, kind, lo: b.lo, hi: b.hi, label: kind === 'strip' ? undefined : b.label, title: b.label,
                 color: kind === 'strip' ? STRIP_COLOR[b.tone] : undefined });
    kinds.add(kind);
  }
  if (kinds.has('base')) legend.push({ key: 'base', label: ch.rule === 'SST-PP' ? 'run' : 'base', color: 'var(--text-muted, #94a3b8)', kind: 'box' });
  if (kinds.has('window')) legend.push({ key: 'window', label: ch.rule === 'SST-PP' ? 'flag' : ch.rule.startsWith('SST-CH') ? 'pause' : 'window', color: 'var(--info, #38bdf8)', kind: 'box' });
  if (kinds.has('strip')) legend.push({ key: 'strip', label: 'stage path (1 grey · 2 green · 3 amber · 4 red)', color: STRIP_COLOR.stage2, kind: 'box' });
  const hollow = ch.bars.map((b, i) => (b.dev ? i : -1)).filter((i) => i >= 0);
  const marks: PcMark[] = [];
  const shapes = new Set<string>();
  for (const m of ch.marks) {
    const i = ix(m.t);
    if (i < 0 || !SHAPES.has(m.shape) || hollow.includes(i)) continue;   // never a mark on an unfinished bar
    marks.push({ i, shape: m.shape as PcMarkShape, text: m.text, title: m.title, place: m.place === 'above' ? 'above' : 'below' });
    shapes.add(m.shape === 'text' ? `text:${m.text.replace(/\d+/g, '')}` : m.shape);
  }
  for (const s of ['up', 'up_old', 'x', 'lost', 'stop']) {
    if (shapes.has(s)) legend.push({ key: `mark_${s}`, label: MARK_LEGEND[s], color: PC_MARK_LEGEND_COLOR[s], kind: 'glyph' });
  }
  if (shapes.has('text:R')) legend.push({ key: 'mark_R', label: 'R35 / R50 close back above that average', color: PRIOR_COLOR, kind: 'text' });
  if (shapes.has('text:E')) legend.push({ key: 'mark_E', label: 'E earnings', color: PRIOR_COLOR, kind: 'text' });
  const barLabels = ch.bar_labels.map((x) => ({ i: ix(x.t), text: x.text })).filter((x) => x.i >= 0 && !hollow.includes(x.i));
  if (hollow.length) legend.push({ key: 'hollow', label: 'hollow candle = unfinished period, never a signal', color: PRIOR_COLOR, kind: 'text' });
  let vol: ServedVolAvg | null = null;
  if (ch.volume_avg) {
    vol = { period: ch.volume_avg.n, label: ch.volume_avg.label, values: ch.volume_avg.values };
    legend.push({ key: 'vol_avg', label: ch.volume_avg.label, color: 'var(--text-muted, #94a3b8)', kind: 'line' });
  }
  const frameWord = ch.frame === 'W' ? 'weekly' : ch.frame === 'M' ? 'monthly' : 'daily';
  const tile = {
    symbol: ch.symbol, href: '', bars, bands: [], lines: [], markers: [], stats: [], why: '', curves,
    ...(vol ? { vol_avg: vol } : {}), ...(ch.ema_overlay ? { ema_overlay: ch.ema_overlay } : {}),
  } as CmTile & { vol_avg?: ServedVolAvg };
  const overlay: PcOverlay = { hollow, spans, segs, marks, barLabels, colors,
                               aria: `${ch.symbol} ${ch.rule} ${frameWord} chart, ${n} bars` };
  return { tile, overlay, legend, volAvg: !!vol };
}

const PC_MARK_LEGEND_COLOR: Record<string, string> = {
  up: 'var(--positive, #22c55e)', up_old: 'var(--text-muted, #94a3b8)', x: 'var(--negative, #ef4444)',
  lost: 'var(--negative, #ef4444)', stop: 'var(--negative, #ef4444)',
};

/** Plain words for the four non-chart states. "No bars" and "could not be read" never read alike. */
export const SST_CHART_LOADING = 'Loading the chart…';
export const SST_CHART_WARMING = 'The list is still building — the chart follows when it is ready.';
export function sstChartMissingText(reason: string): string {
  return `No chart: ${reason}.`;
}
export function sstChartErrorText(reason: string): string {
  return `The chart could not be read (${reason}).`;
}
