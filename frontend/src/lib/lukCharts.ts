/* 🥇 Luk strategy charts — the pure half (2026-12-23, spec lukcharts rev 2 §3.5, WP fe-luk-charts).
 *
 * Ajay 2026-12-23, verbatim: "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the
 * trend", then "I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that too with the
 * correct moving averages on the charts".
 *
 * Every 🥇 card draws through the 👀 Watch tile the 🚩 cards use. The board serves ONE tile key `chart` (the embedded
 * 5-minute frame's extra lines, axis, legend and the menu's options); the other frames come from ONE read-only GET per
 * card (`frames_path`) asking only for the frames it draws. This module parses both, builds the frames the tile draws,
 * keeps Luk's OWN remembered choice (luk.* keys — never a Gajjala key) and runs the one-at-a-time load queue.
 *
 * Pure but for the store (localStorage, inside try/catch) and the queue (timers). Every word is served; this file types
 * no sentence, no number and no side word. Display only — no rule, gate, alert, count or order reads anything here. */
import type { CmBand, CmLine, CmMarker, CmTile } from './chartMaps';
import { parseFrame, type GgwFrame, type GgwRow } from './gajjalaWatch';
import { ggcFramesFor, ggwFramesOn, ggwToggleFrame, GGW_FRAMES_EVERY, type GgcDraw } from './ggwFrames';
import { CARD_LIVE_MS } from './cardLive';
import { LUK_BASE, type LukTile } from './luk';

/** The board face's remembered frames (one choice for every 🥇 card, HIS CALL 12). */
export const LUK_FRAMES_KEY = 'luk.frames';
/** The ⤢ view's remembered frames. */
export const LUK_STRETCH_FRAMES_KEY = 'luk.stretchFrames';
/** Only '1' → the average-volume line on; absent → OFF (the 🚩 / 👀 default, HIS CALL 16). */
export const LUK_VOL_AVG_KEY = 'luk.volAvg';
/** Derived [C11]: an answer slower than one card poll is dropped. */
export const LUK_FRAMES_TIMEOUT_MS = CARD_LIVE_MS;

export type LukLegendItem = { key: string; tone: string | null; text: string; dist_text: string | null; role: string | null };
export type LukChartBlock = {
  tf: string; label: string; default_tf: string; own_title: string | null;
  options: { tf: string; label: string }[]; order: string[]; live_tfs: string[];
  axis: unknown; curve_labels: Record<string, string>; level_src: string | null;
  lines: CmLine[]; bands: CmBand[]; markers: CmMarker[];
  legend: LukLegendItem[]; as_of_text: string | null; frames_path: string | null;
};
export type LukFramesLoad =
  | { state: 'ok'; frames: GgwFrame[]; legend: LukLegendItem[]; tfs: string[]; bar_t5: string | null;
      embedded_lines: CmLine[] | null; embedded_axis: unknown | null; as_of_et: string | null }
  | { state: 'error' | 'no_read'; reason: string | null };

const isObj = (v: unknown): v is Record<string, any> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string' && !!x) : []);
const objs = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v.filter(isObj) as unknown as T[]) : []);
const posNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v > 0;
const uniq = (xs: ReadonlyArray<string>): string[] => xs.filter((x, i) => xs.indexOf(x) === i);

function parseLines(v: unknown): CmLine[] {
  return objs<CmLine>(v).filter((l) => posNum(l.price) && typeof l.label === 'string' && typeof l.tone === 'string');
}

function parseLegend(v: unknown): LukLegendItem[] {
  return objs<Record<string, unknown>>(v)
    .filter((i) => str(i.key) && typeof i.text === 'string')
    .map((i) => ({
      key: i.key as string, tone: str(i.tone), text: i.text as string, dist_text: str(i.dist_text), role: str(i.role),
    }));
}

/** The frames GET's own prefix — a served `frames_path` outside it is refused [C18]. */
const FRAMES_PREFIX = `${LUK_BASE}/frames/`;

/** The served `chart` block, or null (junk / no tf / no options) → the card draws exactly today's chart. */
export function parseLukChart(v: unknown): LukChartBlock | null {
  if (!isObj(v)) return null;
  const tf = str(v.tf);
  if (!tf) return null;
  const options = objs<Record<string, unknown>>(v.options)
    .filter((o) => str(o.tf))
    .map((o) => ({ tf: o.tf as string, label: str(o.label) ?? (o.tf as string) }));
  if (!options.length) return null;
  const order = uniq(strs(v.order));
  const labels: Record<string, string> = {};
  if (isObj(v.curve_labels)) for (const [k, x] of Object.entries(v.curve_labels)) if (str(x)) labels[k] = x as string;
  const fp = typeof v.frames_path === 'string' && v.frames_path.startsWith(FRAMES_PREFIX) ? v.frames_path : null;
  return {
    tf, label: str(v.label) ?? tf, default_tf: str(v.default_tf) ?? tf, own_title: str(v.own_title),
    options, order: order.length ? order : options.map((o) => o.tf), live_tfs: uniq(strs(v.live_tfs)),
    axis: isObj(v.axis) ? v.axis : null, curve_labels: labels, level_src: str(v.level_src),
    lines: parseLines(v.lines), bands: objs<CmBand>(v.bands), markers: objs<CmMarker>(v.markers),
    legend: parseLegend(v.legend), as_of_text: str(v.as_of_text), frames_path: fp,
  };
}

/** The frames GET's answer (frames through the Watch's own parseFrame), or null for junk. */
export function parseLukFramesPayload(j: unknown, symbol: string): LukFramesLoad | null {
  if (!isObj(j)) return null;
  if (j.state === 'error' || j.state === 'no_read') return { state: j.state, reason: str(j.reason) };
  if (j.state !== 'ok') return null;
  const frames = (Array.isArray(j.frames) ? j.frames : [])
    .map((f: unknown) => parseFrame(f, symbol))
    .filter((f: GgwFrame | null): f is GgwFrame => !!f);
  return {
    state: 'ok', frames, legend: parseLegend(j.legend), tfs: uniq(strs(j.tfs)), bar_t5: str(j.bar_t5),
    embedded_lines: Array.isArray(j.embedded_lines) ? parseLines(j.embedded_lines) : null,
    embedded_axis: isObj(j.embedded_axis) ? j.embedded_axis : null, as_of_et: str(j.as_of_et),
  };
}

/** The board's own frame (b.tf): the card's live-patched tile + the block's lines / bands / marks, curves relabelled by
 *  tone (values untouched), the board's axis. The card's lines come FIRST (the order the scale guard judges). */
export function lukEmbeddedFrame(t: LukTile, chartTile: CmTile, b: LukChartBlock): GgwFrame | null {
  if (!Array.isArray(chartTile.bars) || !chartTile.bars.length) return null;
  const curves = (chartTile.curves ?? []).map((c) => (b.curve_labels[c.tone] ? { ...c, label: b.curve_labels[c.tone] } : c));
  return parseFrame({
    tf: b.tf, label: b.label,
    tile: {
      ...chartTile, curves,
      lines: [...(chartTile.lines ?? []), ...b.lines],
      bands: b.bands,
      markers: [...(chartTile.markers ?? []), ...b.markers],
    },
    axis: b.axis, ema_blink: t.ema_blink ?? null,
  }, t.symbol);
}

/** A frame with a served axis swapped in (parsed by parseFrame's own axis reader); junk → the frame unchanged. */
function withAxis(f: GgwFrame, raw: unknown): GgwFrame {
  const p = parseFrame({ tf: f.tf, label: f.label, tile: { bars: [] }, axis: raw }, f.tile.symbol);
  return p?.axis ? { ...f, axis: p.axis } : f;
}

/** The frames the tile may draw, in b.order. b.tf is ALWAYS the embedded frame (served `embedded_lines` replace its
 *  `level_src` lines; a served `embedded_axis` of the same bar count replaces its axis [C17]). Every other frame is a
 *  loaded one: the live now LINE replaces its served now line (bars never touched [C9]); a minute frame older than the
 *  board's read stamp is flagged stale [C5]. */
export function lukFrames(embedded: GgwFrame | null, load: LukFramesLoad | null, b: LukChartBlock,
                          nowLine: CmLine | null, asOfBarT5: string | null): GgwFrame[] {
  const ok = load && load.state === 'ok' ? load : null;
  const out: GgwFrame[] = [];
  for (const tf of b.order) {
    if (tf === b.tf) {
      if (!embedded) continue;
      let f = embedded;
      if (ok?.embedded_lines && b.level_src != null) {
        const src = b.level_src;
        f = { ...f, tile: { ...f.tile, lines: [...f.tile.lines.filter((l) => l.src !== src), ...ok.embedded_lines] } };
      }
      const ax = ok?.embedded_axis;
      if (isObj(ax) && Array.isArray(ax.x) && ax.x.length === f.tile.bars.length) f = withAxis(f, ax);
      out.push(f);
      continue;
    }
    const got = ok?.frames.find((x) => x.tf === tf);
    if (!got) continue;
    let f = got;
    if (nowLine) f = { ...f, tile: { ...f.tile, lines: [...f.tile.lines.filter((l) => l.tone !== 'now'), nowLine] } };
    if (b.live_tfs.includes(tf) && typeof ok?.bar_t5 === 'string' && typeof asOfBarT5 === 'string' && asOfBarT5 > ok.bar_t5) {
      f = { ...f, stale: true };
    }
    out.push(f);
  }
  return out;
}

/** [C5] The board block's legend (refreshed every pass) with each item whose key an `extra` item carries replaced by it;
 *  nothing added, nothing dropped. */
export function lukLegend(base: ReadonlyArray<LukLegendItem>, extra: ReadonlyArray<LukLegendItem>): LukLegendItem[] {
  return base.map((i) => extra.find((e) => e.key === i.key) ?? i);
}

/** The Watch row the tile draws (no served row words — the card prints its own under the chart). */
export function lukRow(symbol: string, state: string, frames: GgwFrame[]): GgwRow {
  return { symbol, state, text: null, from_session: null, as_of_et: null, stale: false, frames, rang: [] };
}

/** [C2] The choice the menu ticks: the stored one, else the embedded frame — never saved. */
export function lukOn(stored: ReadonlyArray<string>, embeddedTf: string): string[] {
  return stored.length ? [...stored] : [embeddedTf];
}

/** The ⤢ choice: the stored one, else every frame. */
export function lukStretchOn(stored: ReadonlyArray<string>): string[] {
  return stored.length ? [...stored] : [GGW_FRAMES_EVERY];
}

/** What ONE card draws — the 🚩 rule A over the card's own frame (b.default_tf): a card read on another frame draws it
 *  in addition once it has bars; that frame never enters the stored choice. */
export function lukDraw(frames: ReadonlyArray<GgwFrame>, stored: ReadonlyArray<string>, b: LukChartBlock): GgcDraw {
  return ggcFramesFor(frames, lukOn(stored, b.tf), b.default_tf);
}

/** The frames this card wants on its face: the ticked options + its own frame, in b.order. */
export function lukWanted(stored: ReadonlyArray<string>, b: LukChartBlock): string[] {
  const on = ggwFramesOn(b.options.map((o) => o.tf), lukOn(stored, b.tf));
  return b.order.filter((tf) => on.includes(tf) || tf === b.default_tf);
}

/** The frames to ask the GET for: `wanted` minus the embedded frame, in b.order. */
export function lukAsk(wanted: ReadonlyArray<string>, b: LukChartBlock): string[] {
  return b.order.filter((tf) => tf !== b.tf && wanted.includes(tf));
}

/** [C5] One load per key: symbol · setup · the asked frames · the board's read stamp (only when a minute frame is asked)
 *  · the ⤢ open count. */
export function lukLoadKey(symbol: string, setup: string, ask: ReadonlyArray<string>, b: LukChartBlock,
                           asOfBarT5: string | null, opens: number): string {
  const live = ask.some((tf) => b.live_tfs.includes(tf));
  return [symbol, setup, ask.join(','), live ? (asOfBarT5 ?? '') : '', String(opens)].join('|');
}

const LIST_TOKEN = /^[0-9a-z*]{1,6}$/;

/** A stored comma list: tokens /^[0-9a-z*]{1,6}$/, de-duplicated in order; anything else → []. */
export function parseLukFrameList(v: unknown): string[] {
  if (typeof v !== 'string') return [];
  const out: string[] = [];
  for (const raw of v.split(',')) {
    const t = raw.trim();
    if (LIST_TOKEN.test(t) && !out.includes(t)) out.push(t);
  }
  return out;
}

/* ── the store: Luk's own three keys, one snapshot for every card on the page ─────────────────────────────────────── */

type LukFramesSnap = { board: string[]; stretch: string[]; volAvg: boolean };
type Raw = [string | null, string | null, string | null];
const KEYS = [LUK_FRAMES_KEY, LUK_STRETCH_FRAMES_KEY, LUK_VOL_AVG_KEY] as const;

let memRaw: Raw | null = null;   // set only when the browser store refused a write (private window: this visit only)
let lastRaw: Raw | null = null;
let snap: LukFramesSnap | null = null;
const listeners = new Set<() => void>();

function readRaw(): Raw {
  if (memRaw) return memRaw;
  try {
    const ls = window.localStorage;
    return [ls.getItem(KEYS[0]), ls.getItem(KEYS[1]), ls.getItem(KEYS[2])];
  } catch {
    return [null, null, null];
  }
}

function writeRaw(next: Raw): void {
  try {
    const ls = window.localStorage;
    KEYS.forEach((k, i) => {
      const v = next[i];
      if (v == null) ls.removeItem(k);
      else if (ls.getItem(k) !== v) ls.setItem(k, v);
    });
    memRaw = null;
  } catch {
    memRaw = next;
  }
  listeners.forEach((cb) => cb());
}

function getSnap(): LukFramesSnap {
  const raw = readRaw();
  if (snap && lastRaw && raw.every((x, i) => x === lastRaw![i])) return snap;
  lastRaw = raw;
  snap = { board: parseLukFrameList(raw[0]), stretch: parseLukFrameList(raw[1]), volAvg: raw[2] === '1' };
  return snap;
}

const same = (a: ReadonlyArray<string>, b: ReadonlyArray<string>) => a.length === b.length && a.every((x, i) => x === b[i]);

export const lukFramesStore = {
  get: getSnap,
  subscribe(cb: () => void): () => void {
    listeners.add(cb);
    const onStorage = (e: StorageEvent) => { if (e.key == null || (KEYS as ReadonlyArray<string>).includes(e.key)) cb(); };
    if (typeof window !== 'undefined') window.addEventListener('storage', onStorage);
    return () => {
      listeners.delete(cb);
      if (typeof window !== 'undefined') window.removeEventListener('storage', onStorage);
    };
  },
  toggleBoard(served: ReadonlyArray<string>, tf: string, embeddedTf: string): void {
    const cur = getSnap();
    const from = lukOn(cur.board, embeddedTf);
    const next = ggwToggleFrame(served, from, tf);
    if (!next.length || same(next, ggwFramesOn(served, from))) return;
    writeRaw([next.join(','), lastRaw![1], lastRaw![2]]);
  },
  toggleStretch(served: ReadonlyArray<string>, tf: string): void {
    const cur = getSnap();
    const from = lukStretchOn(cur.stretch);
    const next = ggwToggleFrame(served, from, tf);
    if (!next.length || same(next, ggwFramesOn(served, from))) return;
    writeRaw([lastRaw![0], next.join(','), lastRaw![2]]);
  },
  toggleVolAvg(): void {
    const cur = getSnap();
    writeRaw([lastRaw![0], lastRaw![1], cur.volAvg ? null : '1']);
  },
};

/* ── the load queue [C11]: ONE request in flight; each aborted after LUK_FRAMES_TIMEOUT_MS ───────────────────────── */

let tail: Promise<unknown> = Promise.resolve();

export function lukLoadQueue<T>(job: (signal: AbortSignal) => Promise<T>): Promise<T> {
  const run = (): Promise<T> => {
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | null = null;
    const stop = new Promise<never>((_, reject) => {
      timer = setTimeout(() => { ctrl.abort(); reject(new Error('timeout')); }, LUK_FRAMES_TIMEOUT_MS);
    });
    let p: Promise<T>;
    try { p = Promise.resolve(job(ctrl.signal)); } catch (e) { p = Promise.reject(e); }
    return Promise.race([p, stop]).finally(() => { if (timer) clearTimeout(timer); });
  };
  const out = tail.then(run, run);
  tail = out.catch(() => undefined);
  return out;
}
