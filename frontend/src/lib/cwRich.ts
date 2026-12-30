/* 👀 Watch List: the 5-min chart with everything on it (2026-12-29, watch_mine spec rev 2 §3.4).
 *
 * Ajay 2026-12-29: "expandable Charts with Order book, and also Volume profile and 9, 21 and 50 EMA and VWAP please on a 5 min
 * time frame by default".
 *
 * Pure: which view a box opens on, which stored answer it reads, and that answer as one shape. Two served answers are read and
 * no other: the page's own chart route with `?rich=1`, and the old Watch board's stored tile. Nothing is computed here. A
 * strategy card never shows the old board's own lines or marks. Display only. */
import { parseGgc } from './gajjalaCardView';
import type { GgwFrame, GgwLevels, GgwRow } from './gajjalaWatch';
import type { GgwVProfile } from './ggwVProfile';
import { CW_CHART_PREFIX, CW_FOCUS_SOURCE, cwSameName } from './commonWatch';

/** == backend common_watch.constants.RICH_PARAM. */
export const CW_RICH_PARAM = 'rich';
/** The source key of his own section's boxes. */
export const CW_MINE_SOURCE = 'mine';
/** false → no 📖 on this page, no depth request, no stream. Off since 2026-12-29: the book returns with the shared expanded chart. */
export const CW_BOOK_ON = false;
export const CW_RICH_WORDS = {
  rich: '5-min', own: 'Strategy', view: 'Chart view', refresh: '↻', refreshTitle: 'Read this chart again',
  failed: 'The 5-min chart could not be read.', retry: 'Try again',
  seatHint: '➕ Watch adds it to your list; the watch then stores its 1-, 5- and 15-minute bars.',
} as const;

/** What the 5-min view is drawn from. No provider is named: the stored bars do not record one. */
export const CW_RICH_SOURCE = 'stored minute bars';
export const CW_RICH_VP_NOTE = 'Volume profile: up / down volume estimated from 1-minute bars. Not institutional flow.';
/** The muted line under the chart: the frame, the source, and the served as-of only when there is one. */
export function cwRichSource(frame: string, asOf: string | null): string {
  return [frame, CW_RICH_SOURCE, ...(asOf ? [`as of ${asOf}`] : [])].join(' · ');
}
/** A profile with no volume draws nothing (lib/ggwVProfile), so it gets no line either. */
export function cwRichVpDrawn(p: GgwVProfile | null): boolean {
  return p?.rows.some((r) => r.buy + r.sell > 0) ?? false;
}

export type CwRichData = {
  state: 'ok' | 'empty' | 'error'; text: string | null; frames: GgwFrame[];
  levels: GgwLevels | null; vprofile: GgwVProfile | null;
  /** The served stamps: `fromSession` is set only when the bars are from another session. */
  asOf: string | null; stale: boolean; fromSession: string | null;
};

const none = (state: 'empty' | 'error', text: string | null): CwRichData => ({
  state, text, frames: [], levels: null, vprofile: null, asOf: null, stale: false, fromSession: null,
});
/** A read that ended in a fault (HTTP, a throw, a timeout): no served words. */
export const CW_RICH_FAULT: CwRichData = Object.freeze(none('error', null));

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const hasBars = (f: GgwFrame): boolean => f.tile.bars.length > 0;

/** By SOURCE only, never by his list: the list can land after the first paint, and the view would flip under him. */
export function cwRichStart(source: string): 'rich' | 'own' {
  return source === CW_MINE_SOURCE || source === CW_FOCUS_SOURCE ? 'rich' : 'own';
}

/** A Gajjala row keeps its own address (its `?setup=` picks his lines); every other name asks the same route with no setup. */
export function cwRichUrl(symbol: string, chartUrl: string | null): string {
  const base = `${CW_CHART_PREFIX}${CW_FOCUS_SOURCE}/`;
  const url = chartUrl?.startsWith(base) ? chartUrl : `${base}${encodeURIComponent(symbol)}`;
  return `${url}${url.includes('?') ? '&' : '?'}${CW_RICH_PARAM}=1`;
}

/** A Gajjala row always takes the route: its lines follow the row's own state there. */
export function cwRichLoader(source: string, onMine: boolean): 'watch' | 'route' {
  if (source === CW_FOCUS_SOURCE) return 'route';
  return source === CW_MINE_SOURCE || onMine ? 'watch' : 'route';
}

/** The chart route's answer, `{state, symbol, payload, reason}`. */
export function cwRichFromRoute(raw: unknown, symbol: string): CwRichData {
  if (!isObj(raw)) return none('error', null);
  if (raw.state === 'empty') return none('empty', str(raw.reason));
  if (raw.state !== 'ok') return none('error', str(raw.reason));
  if (typeof raw.symbol !== 'string' || !cwSameName(raw.symbol, symbol)) return none('error', null);
  const p = parseGgc(raw.payload);
  if (!p || p.state !== 'ok' || !cwSameName(p.symbol, symbol)) return none('error', null);
  if (!p.frames.some(hasBars)) return none('empty', p.text);
  return {
    state: 'ok', text: p.text, frames: p.frames, levels: p.levels ?? null, vprofile: p.vprofile ?? null,
    asOf: p.as_of_et, stale: p.stale, fromSession: p.is_today ? null : p.session,
  };
}

/** The old Watch board's stored tile. Its lines and marks (trigger, stop, crosses) belong to his own section: under a
 *  strategy's card they would read as that strategy's, so they are left out. */
export function cwRichFromWatch(row: GgwRow | null, symbol: string, source: string): CwRichData {
  if (row == null) return none('empty', null);
  if (!cwSameName(row.symbol, symbol)) return none('error', null);
  if (!row.frames.some(hasBars)) return none('empty', row.late_text ?? row.text);
  return {
    state: 'ok', text: row.text,
    frames: source === CW_MINE_SOURCE ? row.frames : row.frames.map((f) => ({ ...f, tile: { ...f.tile, lines: [], markers: [] } })),
    levels: row.levels ?? null, vprofile: row.vprofile ?? null,
    asOf: row.as_of_et, stale: row.stale, fromSession: row.from_session,
  };
}

/** The frame on screen: his pick; else 5-min when it has bars; else the first of `order` that has; else the 5-min frame, whose
 *  served words say why it is empty. */
export function cwRichFrame(frames: ReadonlyArray<GgwFrame>, pick: string | null, order: ReadonlyArray<string>): GgwFrame | null {
  const at = (tf: string | null) => frames.find((f) => f.tf === tf) ?? null;
  const picked = at(pick);
  if (picked) return picked;
  const five = at('5m');
  if (five && hasBars(five)) return five;
  for (const tf of order) { const f = at(tf); if (f && hasBars(f)) return f; }
  return five ?? frames[0] ?? null;
}
