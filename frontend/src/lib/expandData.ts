/* ⤢ expandData — what is STORED for one stock, re-shaped for the TV-style chart of the shared expanded view (2026-12-29, spec
 * shared-expand rev 2 §3.7 / §4.2, package E). Pure: no request, no timer, no storage.
 *
 * Ajay 2026-12-29 (relayed): "no duplicate websocket or provider load", "stale/unavailable state", "do not fabricate order
 * flow". So the view reads what the app already stored, asks no price feed, and says in words what is not on file. No bar,
 * average, VWAP or volume profile is ever made up here: a frame that cannot be placed exactly is words, never a guess.
 *
 * Three answers feed it:
 *   daily  GET /chart-maps/card-charts?symbols=SYM&live=0     closed daily bars; echoes `"live": false`
 *   watch  GET /chart-maps/gajjala-watch?symbols=SYM          the old 👀 board's stored tile of this ONE name
 *   frames GET /chart-maps/gajjala/frames/SYM?stored=1        the stored 🚩 reads; echoes `"stored": true`
 * An api from before `live=0` ignores it: then `frames` is never asked (it would fetch), a daily bar dated today is dropped,
 * and an empty minute frame is never called "not stored". Display only, UNMEASURED. */
import type { CmBand, CmCurve, CmLine } from './chartMaps';
import { GGC_PATH, parseGgc, type GgcPayload } from './gajjalaCardView';
import { GGW_PATH, parseGgw, type GgwFrame, type GgwRow } from './gajjalaWatch';
import { validServedTile, type ServedCardTile } from './sepaCardChart';
import type { TvcBar, TvcNote, TvcPayload, TvcTf } from './tvcBars';
import type { TvcServedTone, TvcStored } from './tvcView';

/** The read of the old 👀 board's stored tile (spec §4.2 request 1b). It is stored docs only: with `symbols=` the route
 *  starts no overnight or refresh child (backend/tests/test_gajjala_watch_night_wire_2026_12_06.py, "the only poll"). */
export const EXPAND_WATCH_READ: boolean = true;

const q = (sym: string): string => encodeURIComponent(sym);
export const expandDailyPath = (sym: string): string => `/chart-maps/card-charts?symbols=${q(sym)}&live=0`;
export const expandWatchPath = (sym: string): string => `${GGW_PATH}?symbols=${q(sym)}`;
export const expandFramesPath = (sym: string): string => `${GGC_PATH}/${q(sym)}?stored=1`;

export type ExpandMinTf = '1m' | '5m' | '15m';
export const EXPAND_MIN_TFS: ReadonlyArray<ExpandMinTf> = ['1m', '5m', '15m'];
type ExpandStoredTf = ExpandMinTf | '1D';
export const EXPAND_TFS: ReadonlyArray<ExpandStoredTf> = [...EXPAND_MIN_TFS, '1D'];
const FRAMES: TvcPayload['frames'] = EXPAND_TFS.map((key) => ({ key, label: key }));
const FRAME_WORD: Readonly<Record<ExpandStoredTf, string>> = { '1m': '1-minute', '5m': '5-minute', '15m': '15-minute', '1D': 'daily' };

/** == backend gajjala_watch/constants.RUNCHART_RIGHT_GAP_BARS. */
export const EXPAND_RIGHT_GAP_BARS = 12;
/** == the hour of backend overnight/session.SESSION_OPEN_ET. */
export const EXPAND_ROLL_HOUR = 20;
/** == backend chart_maps/tvc_bars.VIEW['1D']. */
export const EXPAND_DAILY_VIEW_BARS = 126;
const DAY_SEC = 86400;

export const EXPAND_WORDS = {
  unread: 'The stored bars could not be read.',
  oldApi: 'The stored bars for this frame cannot be read until the app server is updated.',
  minuteNote: 'Stored bars, one session only. Lines you add start later here: MACD needs 26 bars, its signal 34.',
  minuteSource: 'Stored bars',
  dailySource: 'Stored daily bars, closed sessions only',
  zones: 'Supply / demand, key levels',
  vp: '📊 Volume profile',
  vpNone: '📊 Volume profile (none stored)',
} as const;
export const expandNone = (tf: ExpandStoredTf, sym: string): string =>
  `No ${FRAME_WORD[tf]} bars are stored for ${sym}. This view does not ask the price feed for them.`;

/** Ajay 2026-12-30, on GTLB's empty 5-minute frame: "May be give me live please". A minute frame with NOTHING stored is
 *  read from the owner's existing TV bars route (backend chart_maps/tvc_bars: one cached read, then its own 60 s poll)
 *  while that frame is open. A stored frame, Daily, a failed or unfinished read never go live. false → the words above. */
export const EXPAND_LIVE_FILL: boolean = true;
export const EXPAND_LIVE_NOTE = 'Not stored: these bars are read from the price feed while this chart is open.';
/** True only when every stored place was read and had no bar of this minute frame (expandMinuteWords' last answer). */
export function expandLiveFill(stored: Pick<TvcStored, 'words'>, tf: TvcTf, sym: string, on: boolean = EXPAND_LIVE_FILL): boolean {
  if (!on || !EXPAND_MIN_TFS.some((k) => k === tf)) return false;
  return stored.words === expandNone(tf as ExpandMinTf, sym);
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const pos = (v: unknown): v is number => fin(v) && v > 0;

/* ── the three answers ── */

export type ExpandDaily = {
  /** The answer echoed `"live": false`: this api knows the stored modes. */
  stored: boolean;
  tile: ServedCardTile | null;
  /** The server says no closed daily bar is on file. */
  none: boolean;
};
/** null = the answer cannot be used (junk, or this name failed). `today` = the ET date, read only for an older api. */
export function parseExpandDaily(raw: unknown, sym: string, today: string): ExpandDaily | null {
  if (!isObj(raw)) return null;
  const stored = raw.live === false;
  const tiles = isObj(raw.tiles) ? raw.tiles : {};
  const missing = Array.isArray(raw.missing) && raw.missing.some((s) => typeof s === 'string' && s.toUpperCase() === sym);
  const full = validServedTile(tiles[sym]);
  const tile = full && !stored ? expandDropFrom(full, today) : full;
  if (tile && tile.bars.length) return { stored, tile, none: false };
  /* a name whose only bar is today's unfinished one has no closed history */
  if (missing || (full && !tile?.bars.length)) return { stored, tile: null, none: true };
  return { stored, tile: null, none: false };
}

/** An older api can end its daily tile on today's unfinished bar: every bar dated `day` or later goes. */
export function expandDropFrom(tile: ServedCardTile, day: string): ServedCardTile {
  const n = tile.bars.findIndex((b) => b.t.slice(0, 10) >= day);
  return n < 0 ? tile : { ...tile, bars: tile.bars.slice(0, n) };
}

/** The 👀 board's row of this name; null = it is not on that board; undefined = the answer cannot be used. */
export function parseExpandWatch(raw: unknown, sym: string): GgwRow | null | undefined {
  const p = parseGgw(raw);
  if (!p || p.state !== 'ok') return undefined;
  return p.rows.find((r) => r.symbol.toUpperCase() === sym) ?? null;
}

/** Only an answer that says `"stored": true` counts. */
export function parseExpandFrames(raw: unknown): GgcPayload | null {
  if (!isObj(raw) || raw.stored !== true) return null;
  const p = parseGgc(raw);
  return p && p.state === 'ok' ? p : null;
}

/* ── stored bars → the TV chart's payload ── */

function payload(tf: TvcTf, symbol: string, o: Partial<TvcPayload> = {}): TvcPayload {
  const bars = o.bars ?? [];
  return {
    state: 'busy', symbol, tf, bar_sec: 0, frames: FRAMES, bars, has_more: false, forming: false, view_bars: bars.length,
    right_gap_bars: EXPAND_RIGHT_GAP_BARS, roll_hour: EXPAND_ROLL_HOUR, tick_until: null, session_words: {}, splits: [], basis: null,
    notes: [], as_of_et: null, refresh_sec: 0, retry_sec: null, source: null, text: null, ...o,
  };
}
/** No chart: `words` in its message box, or the chart's own "loading" while `words` is null. The frames stay offered. */
export function expandNoBars(tf: TvcTf, symbol: string, words: string | null, retry: (() => void) | null = null): TvcStored {
  return { p: payload(tf, symbol), served: tf === '1D' ? null : {}, words, retry: words === null ? null : retry };
}

const STAMP_RE = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/;
const DATE_RE = /^(\d{4})-(\d{2})-(\d{2})/;
/** An ET wall clock written as if UTC, in seconds. */
function wall(t: unknown, re: RegExp): number | null {
  const m = typeof t === 'string' ? re.exec(t) : null;
  return m ? Date.UTC(+m[1], +m[2] - 1, +m[3], +(m[4] ?? 0), +(m[5] ?? 0)) / 1000 : null;
}
const SESSIONS: ReadonlyArray<string> = ['on', 'pre', 'ah'];

const TONES: ReadonlyArray<TvcServedTone> = ['ema9', 'ema21', 'ema50', 'vwap'];
const TONE_WORD: Readonly<Record<TvcServedTone, string>> = { ema9: 'EMA 9', ema21: 'EMA 21', ema50: 'EMA 50', vwap: 'VWAP' };

/** The server's own lines, 1:1 with the bars; a tone it did not send, or not 1:1, is left out and named in a note. */
function servedOf(tile: GgwFrame['tile'], n: number): Pick<TvcStored, 'served' | 'last'> & { notes: TvcNote[] } {
  const served: Partial<Record<TvcServedTone, (number | null)[]>> = {};
  const last: Partial<Record<TvcServedTone, number | null>> = {};
  const notes: TvcNote[] = [];
  const all: CmCurve[] = [...(tile.curves ?? []), ...(Array.isArray(tile.ema_overlay) ? tile.ema_overlay : [])];
  for (const tone of TONES) {
    const c = all.find((x) => x?.tone === tone && Array.isArray(x.values) && x.values.length === n && x.values.some(fin));
    if (!c) { notes.push({ kind: `missing_${tone}`, text: `${TONE_WORD[tone]} is not stored for this frame.` }); continue; }
    served[tone] = c.values.map((v) => (fin(v) ? v : null));
    if (fin(c.last)) last[tone] = c.last;
  }
  return { served, last, notes };
}

/** One stored 1 / 5 / 15-minute frame. A stored bar's label is the ET clock at its CLOSE; the chart wants its START. Any bar
 *  that cannot be placed exactly (no axis, ragged lengths, a bad price or label, time not rising) → words. */
export function storedTvc(f: GgwFrame, symbol: string, rowAsOf: string | null = null, retry: (() => void) | null = null): TvcStored {
  const tf = f.tf as ExpandMinTf;
  const bad = (): TvcStored => expandNoBars(tf, symbol, EXPAND_WORDS.unread, retry);
  const src = f.tile.bars, ax = f.axis;
  if (!ax || ax.start_epoch == null || ax.frame_min == null || !src.length || ax.x.length !== src.length) return bad();
  const sec = ax.frame_min * 60;
  const bars: TvcBar[] = [];
  let zone: number | null = null;
  for (let i = 0; i < src.length; i += 1) {
    const b = src[i];
    const end = wall(b?.t, STAMP_RE);
    if (end === null || !pos(b.o) || !pos(b.h) || !pos(b.l) || !pos(b.c)) return bad();
    const t = ax.start_epoch + ax.x[i] * sec, x = end - sec;
    if (zone === null) zone = t - x;
    if (t - x !== zone || (i > 0 && t <= bars[i - 1].t)) return bad();        // the label and the slot must agree on every bar
    bars.push({ t, x, o: b.o, h: b.h, l: b.l, c: b.c, v: fin(b.v) && b.v >= 0 ? b.v : 0,
      s: b.s && SESSIONS.includes(b.s) ? b.s as TvcBar['s'] : null });
  }
  const { served, last, notes } = servedOf(f.tile, bars.length);
  return {
    p: payload(tf, symbol, {
      state: 'ok', bar_sec: sec, bars, source: EXPAND_WORDS.minuteSource, as_of_et: f.as_of_et ?? rowAsOf,
      notes: [{ kind: 'stored', text: EXPAND_WORDS.minuteNote }, ...notes],
    }),
    served, last, words: null, retry: null,
  };
}

/** The stored closed daily bars. Its averages are the browser's own (`served` null), as on the live chart. */
export function dailyTvc(tile: ServedCardTile, symbol: string, retry: (() => void) | null = null): TvcStored {
  const bars: TvcBar[] = [];
  for (const b of tile.bars) {
    const t = wall(b.t, DATE_RE);
    if (t === null || !pos(b.o) || !pos(b.h) || !pos(b.l) || !pos(b.c) || (bars.length && t <= bars[bars.length - 1].t)) {
      return expandNoBars('1D', symbol, EXPAND_WORDS.unread, retry);
    }
    bars.push({ t, x: t, o: b.o, h: b.h, l: b.l, c: b.c, v: fin(b.v) && b.v >= 0 ? b.v : 0, s: null });
  }
  if (!bars.length) return expandNoBars('1D', symbol, expandNone('1D', symbol));
  const through = `Daily closes through ${tile.bars[tile.bars.length - 1].t.slice(5, 10)}`;
  return {
    p: payload('1D', symbol, {
      state: 'ok', bar_sec: DAY_SEC, bars, view_bars: EXPAND_DAILY_VIEW_BARS, source: EXPAND_WORDS.dailySource, as_of_et: through,
      notes: [{ kind: 'daily_through', text: `${through}.` }],
    }),
    served: null, words: null, retry: null,
  };
}

/* ── one stock ── */

export type ExpandAnswer<T> = { at: 'loading' } | { at: 'failed' } | { at: 'ok'; v: T };
export type ExpandState = {
  daily: ExpandAnswer<ExpandDaily>;
  watch: ExpandAnswer<GgwRow | null>;
  frames: ExpandAnswer<GgcPayload>;
};
export const EXPAND_LOADING: ExpandState = { daily: { at: 'loading' }, watch: { at: 'loading' }, frames: { at: 'loading' } };

/** What the head shows beside the ticker: the stamp of the bars on screen, never another frame's. */
type Head = Pick<GgwRow, 'from_session' | 'as_of_et' | 'stale'>;
const NO_HEAD: Head = { from_session: null, as_of_et: null, stale: false };
export type ExpandFrameView = { stored: TvcStored; head: Head };
export type ExpandData = {
  byTf: Readonly<Record<ExpandStoredTf, ExpandFrameView>>;
  /** The stored minute frames with bars: their zones, and the served entry / stop lines of today's session. */
  frames: GgwFrame[];
  daily: { bands: ReadonlyArray<CmBand>; lines: ReadonlyArray<CmLine> } | null;
  profile: NonNullable<GgwRow['vprofile']> | null;
  /** Null while a profile is stored, or while still reading. */
  noProfile: string | null;
  /** Those of today's session only: the order book's own price check reads its last price from them. */
  today: GgwFrame[];
};

type Found = { f: GgwFrame; head: Head; rowAsOf: string | null };
const usable = (f: GgwFrame | undefined): f is GgwFrame => !!f && f.tile.bars.length > 0;
const fromWatch = (st: ExpandState, tf: ExpandMinTf): Found | null => {
  const r = st.watch.at === 'ok' ? st.watch.v : null;
  const f = r?.frames.find((x) => x.tf === tf);
  if (!r || !usable(f)) return null;
  return { f, rowAsOf: r.as_of_et, head: { from_session: r.from_session, as_of_et: f.as_of_et ?? r.as_of_et, stale: f.stale ?? r.stale } };
};
const fromFrames = (st: ExpandState, tf: ExpandMinTf): Found | null => {
  const p = st.frames.at === 'ok' ? st.frames.v : null;
  const f = p?.frames.find((x) => x.tf === tf);
  if (!p || !usable(f)) return null;
  return { f, rowAsOf: p.as_of_et, head: { from_session: p.is_today ? null : p.session, as_of_et: f.as_of_et ?? p.as_of_et, stale: f.stale ?? p.stale } };
};

/** Request 2 goes out only when a minute frame is still empty AND this api said it knows the stored modes. */
export function expandNeedsFrames(st: Pick<ExpandState, 'daily' | 'watch'>): boolean {
  if (st.daily.at !== 'ok' || !st.daily.v.stored || st.watch.at === 'loading') return false;
  const cur: ExpandState = { ...st, frames: { at: 'loading' } };
  return EXPAND_MIN_TFS.some((tf) => fromWatch(cur, tf) === null);
}

/** Why a minute frame has no bars. "None are stored" is said only when every place was read and had none; a 503 or any
 *  failed read is "could not be read". null = still reading. */
export function expandMinuteWords(st: ExpandState, tf: ExpandMinTf, sym: string): { words: string | null; again: boolean } {
  if (st.watch.at === 'loading' || st.daily.at === 'loading') return { words: null, again: false };
  if (st.daily.at === 'failed') return { words: EXPAND_WORDS.unread, again: true };
  if (!st.daily.v.stored) return { words: EXPAND_WORDS.oldApi, again: false };
  if (st.frames.at === 'loading') return { words: null, again: false };
  if (st.frames.at === 'failed' || st.watch.at === 'failed') return { words: EXPAND_WORDS.unread, again: true };
  return { words: expandNone(tf, sym), again: false };
}

export function expandDataOf(st: ExpandState, sym: string, retry: () => void): ExpandData {
  const byTf = {} as Record<ExpandStoredTf, ExpandFrameView>;
  const frames: GgwFrame[] = [];
  const today: GgwFrame[] = [];
  for (const tf of EXPAND_MIN_TFS) {
    const hit = fromWatch(st, tf) ?? fromFrames(st, tf);
    if (!hit) {
      const w = expandMinuteWords(st, tf, sym);
      byTf[tf] = { stored: expandNoBars(tf, sym, w.words, w.again ? retry : null), head: NO_HEAD };
      continue;
    }
    byTf[tf] = { stored: storedTvc(hit.f, sym, hit.rowAsOf, retry), head: hit.head };
    /* an earlier session's entry / stop lines are not today's plan (tvcLevelsOf's own rule) */
    frames.push(hit.head.from_session === null ? hit.f : { ...hit.f, tile: { ...hit.f.tile, lines: [] } });
    if (hit.head.from_session === null) today.push(hit.f);
  }

  const d = st.daily;
  const tile = d.at === 'ok' ? d.v.tile : null;
  let day: TvcStored;
  if (d.at === 'loading') day = expandNoBars('1D', sym, null);
  else if (tile) day = dailyTvc(tile, sym, retry);
  else if (d.at === 'ok' && d.v.none) day = expandNoBars('1D', sym, expandNone('1D', sym));
  else day = expandNoBars('1D', sym, EXPAND_WORDS.unread, retry);
  byTf['1D'] = { stored: day, head: NO_HEAD };

  const profile = (st.watch.at === 'ok' ? st.watch.v?.vprofile : null) ?? (st.frames.at === 'ok' ? st.frames.v.vprofile : null) ?? null;
  return {
    byTf, frames, today, profile,
    daily: tile ? { bands: tile.bands ?? [], lines: tile.lines ?? [] } : null,
    noProfile: profile ? null : noProfileWords(byTf['1m'].stored, sym),
  };
}

function noProfileWords(one: TvcStored, sym: string): string | null {
  if (one.p.state === 'ok') return `No volume profile is stored for ${sym}.`;
  if (one.words === null) return null;
  return one.words === expandNone('1m', sym)
    ? `No volume profile: it is built from 1-minute bars, and none are stored for ${sym}.`
    : one.words;
}
