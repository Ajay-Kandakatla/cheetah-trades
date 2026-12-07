/* ⇄ TV-style chart on our Massive bars — the bars lib (2026-12-06, spec tvchart rev 2 §3.4, package fe-lib).
 *
 * Ajay 2026-12-06: "Since we have full night trading enabled.. Can you actually use Traderview charts please.
 * Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our massive data in to
 * trader view."
 *
 * The server (backend chart_maps/tvc_bars.py) reads Massive's native aggregates and serves the bars stamped at their
 * START: `t` = real epoch seconds, `x` = the ET wall clock written as-if-UTC (so every date / hour read here uses the
 * UTC getters, never local time). This file parses that payload, picks the display stamp, merges a live read and a
 * history page into the held bars, folds a live print into the forming candle, and caps the GETs in flight. It composes
 * no sentence about a stock — notes, split lines, empty / error words are served. Display only: nothing here rings,
 * gates, sorts or adds a name. UNMEASURED.
 *
 * Refix 2026-12-07 (display only, no rule / gate touched):
 *  - tvcApplyTick no longer invents a NEW bar from a print unless the whole new bucket ends at or before the served
 *    `tick_until` — only then is its session provably the last bar's. Before, a 1h 08:00 'pre' bar + a 09:05 print
 *    drew a 09:00 bar tagged 'pre' (the read tags it regular) for up to 60 s. Moving the forming bar is unchanged.
 *  - tvcTradeDate: a bar at/after the 20:00 roll belongs to the NEXT MARKET DAY (weekends + marketSession's
 *    US_MARKET_HOLIDAYS skipped), not the next calendar day — a Fri 20:00 bar was labelled Saturday.
 *
 * Refix 2026-12-07 #2 (display only): tvcPosToX — a bar POSITION → x. On pounce (REKR 5m, ~02:50 ET) every shade, the
 * dashed day line and its "Mon 12-07" label drew at x ≈ 0: lightweight-charts 4.2.3's `logicalToCoordinate` answers 0
 * for ANY non-integer logical (`indexToCoordinate`: `!isInteger(index) → return 0`), and the marks ask for half-bar
 * edges (113.5). Only WHOLE bars are now asked of the engine; the half is added in bar spacings here.
 *
 * 2026-12-07 (spec tvdefault rev 2 §3.3, fe-lib) — Ajay 2026-12-07: "Can you default trading view on the top not the
 * button on the chart itself the house button but on the top. Also make it available on all Gajjals tabs and hide the
 * gajjals audited tab.. Not using it". TVC_WORDS: `allTitle` removed (the per-card "all" button is gone); eight words
 * added for the ONE top switch and a card's House fall-back. */
import { pxText } from './chartMaps';
import { US_MARKET_HOLIDAYS } from './marketSession';
import { vol } from './zoneChart';

/** == backend `tvc_bars.API_PATH` minus '/{symbol}' — the contract pins the equality. */
export const TVC_BARS_PATH = '/chart-maps/tvc/bars';
/** HIS CALL #1 — 'end' = the house rule (a bar is marked with the time it CLOSES). */
export const TVC_STAMP: 'end' | 'start' = 'end';
export const TVC_TFS = ['1m', '5m', '15m', '1h', '1D'] as const;
export type TvcTf = typeof TVC_TFS[number];
export const TVC_DEFAULT_TF: TvcTf = '5m';
export const TVC_MAX_BARS = 20000;                        // TRANSPORT — MINE
export const TVC_HISTORY_TRIGGER_BARS = 50;               // TRANSPORT — MINE
export const TVC_MAX_INFLIGHT = 4;                        // TRANSPORT — MINE
export const TVC_CLIENT_CACHE_MAX = 24;                   // TRANSPORT — MINE

/** The chart's own words (about the chart, never about a stock). */
export const TVC_WORDS: {
  loading: string; failed: string; retry: string; forming: string; stampEnd: string; stampStart: string;
  stampTitle: string; historyWait: string; historyEnd: string; oldBasis: string; fault: string; subHidden: string;
  topLabel: string; topTv: string; topHouse: string; topTvTitle: string; topHouseTitle: string; topStretchOnly: string;
  houseCard: string; houseCardTitle: string;
} = {
  loading: 'Loading the TV-style chart…',
  failed: 'The TV-style chart could not be loaded.',
  retry: '↻ try again',
  forming: 'forming',
  stampEnd: 'bar time = close · ET',
  stampStart: 'bar time = open · ET',
  stampTitle: 'Each bar is marked with the time it CLOSES, like the cards: the 5-minute bar marked 09:35 covers '
    + '09:30–09:35. TradingView and thinkorswim mark the START. Hover a bar for its exact range.',
  historyWait: 'Earlier bars did not line up with these — scroll back again to retry.',
  historyEnd: 'No earlier bars.',
  oldBasis: 'The share count changed — the chart was re-read on the new one; scroll back to load earlier bars again.',
  fault: 'The TV-style chart could not be drawn.',
  subHidden: 'not drawn at this size — open ⤢',
  /* 2026-12-07 (spec tvdefault §3.3): the ONE switch at the top + a card's own fall-back. No word names a "Gajjala trigger"
   * (a 🧨 card's line is that sub's entry; High SI / diverging cards serve none) — [fixed: C5]. */
  topLabel: 'Chart',
  topTv: 'TV',
  topHouse: 'House',
  topTvTitle: 'TradingView-style chart on our own Massive bars, on every card and in ⤢ — a card\'s served entry / trigger and '
    + 'stop lines are drawn on it. Remembered in this browser.',
  topHouseTitle: 'The House chart on every card and in ⤢ — its lines, zone marks and frame chips. Remembered in this browser.',
  topStretchOnly: 'Small cards keep the House chart — this pick shows in ⤢ only.',
  houseCard: 'House chart',
  houseCardTitle: 'Show the House chart on this card. Tap TV at the top to try the TV-style chart again.',
};

export type TvcBar = { t: number; x: number; o: number; h: number; l: number; c: number; v: number; s: 'on' | 'pre' | 'ah' | null };
export type TvcSplit = { date: string; from: number; to: number; adjusted: boolean | null; text: string };
export type TvcNote = { kind: string; text: string };
export type TvcPayload = {
  state: 'ok' | 'empty' | 'error' | 'busy' | 'bad_symbol' | 'owner_only' | 'off'; symbol: string; tf: TvcTf;
  bar_sec: number; frames: { key: TvcTf; label: string }[]; bars: TvcBar[]; has_more: boolean; forming: boolean; view_bars: number;
  right_gap_bars: number; roll_hour: number; tick_until: number | null; session_words: Record<string, string>; splits: TvcSplit[];
  basis: string | null; notes: TvcNote[]; as_of_et: string | null; refresh_sec: number; retry_sec: number | null; source: string | null;
  text: string | null;
};

const STATES: ReadonlyArray<TvcPayload['state']> = ['ok', 'empty', 'error', 'busy', 'bad_symbol', 'owner_only', 'off'];
const SESS: ReadonlyArray<string> = ['on', 'pre', 'ah'];

const fin = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);
const strOr = (x: unknown): string | null => (typeof x === 'string' ? x : null);
const isTf = (x: unknown): x is TvcTf => typeof x === 'string' && (TVC_TFS as ReadonlyArray<string>).includes(x);
const two = (n: number): string => String(n).padStart(2, '0');
const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

/** The GET path of one read: the live window, or a history page ending at `before` (the oldest held bar's START). */
export function tvcPath(symbol: string, tf: TvcTf, before?: number | null): string {
  const q = `?tf=${encodeURIComponent(tf)}`;
  const b = fin(before) && before > 0 ? `&before=${Math.floor(before)}` : '';
  return `${TVC_BARS_PATH}/${encodeURIComponent(symbol.trim())}${q}${b}`;
}

/** The served column arrays → bars. A bar with a non-finite or ≤ 0 price, a non-finite `t` / `x`, or a `t` OR an `x`
 *  not above the previous KEPT bar's is dropped (the engine throws on a time that does not rise). A bad `v` → 0, an
 *  unknown `s` → null. Ragged columns: a missing cell is a non-finite value → that bar is dropped. */
function parseBars(raw: unknown): TvcBar[] {
  if (!raw || typeof raw !== 'object') return [];
  const o = raw as Record<string, unknown>;
  const col = (k: string): unknown[] => (Array.isArray(o[k]) ? o[k] as unknown[] : []);
  const t = col('t'), x = col('x'), op = col('o'), hi = col('h'), lo = col('l'), cl = col('c'), v = col('v'), s = col('s');
  const n = Math.max(t.length, x.length, op.length, hi.length, lo.length, cl.length);
  const out: TvcBar[] = [];
  for (let i = 0; i < n; i++) {
    const ti = t[i], xi = x[i], oi = op[i], hi_ = hi[i], li = lo[i], ci = cl[i];
    if (!fin(ti) || !fin(xi)) continue;
    if (!fin(oi) || !fin(hi_) || !fin(li) || !fin(ci) || oi <= 0 || hi_ <= 0 || li <= 0 || ci <= 0) continue;
    const prev = out.length ? out[out.length - 1] : null;
    if (prev && (ti <= prev.t || xi <= prev.x)) continue;
    const vi = v[i];
    const si = s[i];
    out.push({ t: ti, x: xi, o: oi, h: hi_, l: li, c: ci, v: fin(vi) && vi >= 0 ? vi : 0,
      s: typeof si === 'string' && SESS.includes(si) ? si as TvcBar['s'] : null });
  }
  return out;
}

/** The served payload → a typed one; junk, an unknown state, an unknown `tf` → null. A non-`ok` answer may carry no
 *  `tf` (the owner-only answer carries `state` + `text` only) → the default frame; an `ok` answer must carry its `tf`,
 *  a positive `bar_sec` and an hour `roll_hour`, else null. `basis` not a string → null (unknown); "" (no split) and a
 *  key are kept apart. */
export function parseTvc(j: unknown): TvcPayload | null {
  if (!j || typeof j !== 'object' || Array.isArray(j)) return null;
  const o = j as Record<string, unknown>;
  const state = o.state;
  if (typeof state !== 'string' || !(STATES as ReadonlyArray<string>).includes(state)) return null;
  const st = state as TvcPayload['state'];
  let tf: TvcTf;
  if (isTf(o.tf)) tf = o.tf;
  else if (o.tf == null && st !== 'ok') tf = TVC_DEFAULT_TF;
  else return null;
  const ok = st === 'ok';
  const barSec = fin(o.bar_sec) && o.bar_sec > 0 ? o.bar_sec : null;
  const roll = fin(o.roll_hour) && Number.isInteger(o.roll_hour) && o.roll_hour >= 0 && o.roll_hour <= 23 ? o.roll_hour : null;
  if (ok && (barSec == null || roll == null)) return null;
  const frames = (Array.isArray(o.frames) ? o.frames : [])
    .filter((f): f is { key: TvcTf; label: string } => !!f && typeof f === 'object'
      && isTf((f as Record<string, unknown>).key) && typeof (f as Record<string, unknown>).label === 'string')
    .map((f) => ({ key: f.key, label: f.label }));
  const words: Record<string, string> = {};
  if (o.session_words && typeof o.session_words === 'object') {
    for (const [k, w] of Object.entries(o.session_words as Record<string, unknown>)) if (typeof w === 'string') words[k] = w;
  }
  const splits: TvcSplit[] = (Array.isArray(o.splits) ? o.splits : []).flatMap((r) => {
    if (!r || typeof r !== 'object') return [];
    const q = r as Record<string, unknown>;
    if (typeof q.date !== 'string' || !fin(q.from) || !fin(q.to) || typeof q.text !== 'string') return [];
    const adjusted = typeof q.adjusted === 'boolean' ? q.adjusted : null;
    return [{ date: q.date, from: q.from, to: q.to, adjusted, text: q.text }];
  });
  const notes: TvcNote[] = (Array.isArray(o.notes) ? o.notes : []).flatMap((r) => {
    if (!r || typeof r !== 'object') return [];
    const q = r as Record<string, unknown>;
    return typeof q.kind === 'string' && typeof q.text === 'string' ? [{ kind: q.kind, text: q.text }] : [];
  });
  const nonNeg = (x: unknown): number => (fin(x) && x >= 0 ? x : 0);
  return {
    state: st,
    symbol: typeof o.symbol === 'string' ? o.symbol : '',
    tf,
    bar_sec: barSec ?? 0,
    frames,
    bars: parseBars(o.bars),
    has_more: o.has_more === true,
    forming: o.forming === true,
    view_bars: Math.floor(nonNeg(o.view_bars)),
    right_gap_bars: nonNeg(o.right_gap_bars),
    roll_hour: roll ?? 0,
    tick_until: fin(o.tick_until) ? o.tick_until : null,
    session_words: words,
    splits,
    basis: typeof o.basis === 'string' ? o.basis : null,
    notes,
    as_of_et: strOr(o.as_of_et),
    refresh_sec: nonNeg(o.refresh_sec),
    retry_sec: fin(o.retry_sec) && o.retry_sec > 0 ? o.retry_sec : null,
    source: strOr(o.source),
    text: strOr(o.text),
  };
}

/** The chart's time for a bar (seconds, as-if-UTC, so the axis prints ET with no timezone code). END stamp → the bar's
 *  close (x + barSec); 1D is never shifted. */
export function tvcDisplayTime(b: TvcBar, barSec: number, tf: TvcTf, stamp: 'end' | 'start' = TVC_STAMP): number {
  return stamp === 'end' && tf !== '1D' ? b.x + barSec : b.x;
}

const hm = (x: number): string => {
  const d = new Date(x * 1000);
  return `${two(d.getUTCHours())}:${two(d.getUTCMinutes())}`;
};
/** "Mon 12-07" from an as-if-UTC time. */
const dayLabel = (x: number): string => {
  const d = new Date(x * 1000);
  return `${DOW[d.getUTCDay()]} ${two(d.getUTCMonth() + 1)}-${two(d.getUTCDate())}`;
};

/** The bar's exact range: intraday "09:30–09:35" (start–close, ET), 1D "Mon 12-07". */
export function tvcBarRange(b: TvcBar, barSec: number, tf: TvcTf): string {
  if (tf === '1D') return dayLabel(b.x);
  return `${hm(b.x)}–${hm(b.x + barSec)}`;
}

/** "09:30–09:35 ET · O 1.23 H 1.30 L 1.20 C 1.28 · V 12K · 🌙 overnight · forming". The range is ALWAYS printed, so the
 *  readout is right under either stamp; the session word is the served one; "forming" when the caller says the bar is
 *  the forming last bar. Prices by the card's own rule (pxText), volume compact (zoneChart.vol). */
export function tvcReadout(b: TvcBar | null, p: Pick<TvcPayload, 'tf' | 'bar_sec' | 'session_words'>, forming: boolean): string {
  if (!b) return '';
  const range = tvcBarRange(b, p.bar_sec, p.tf);
  const parts = [p.tf === '1D' ? range : `${range} ET`,
    `O ${pxText(b.o) ?? '—'} H ${pxText(b.h) ?? '—'} L ${pxText(b.l) ?? '—'} C ${pxText(b.c) ?? '—'}`,
    `V ${vol(b.v)}`];
  const word = b.s ? p.session_words[b.s] : undefined;
  if (word) parts.push(word);
  if (forming) parts.push(TVC_WORDS.forming);
  return parts.join(' · ');
}

export type TvcMerge = { bars: TvcBar[]; reset: boolean; why: 'gap' | 'basis' | null; added: number; rejected: boolean };

const newerThan = (bars: ReadonlyArray<TvcBar>, t: number | null): number =>
  (t == null ? bars.length : bars.filter((b) => b.t > t).length);

/** A live read into the held bars — the split-seam guard, no threshold. Empty `fresh` → held unchanged. No bar of
 *  `fresh` in `held` (by `t`) → `fresh` alone, reset 'gap' (a hole is never spliced across). Otherwise the COMPARED bars
 *  are the overlap EXCEPT held's last bar (it may have been forming when held): none → splice; EVERY compared close
 *  differs → `fresh` alone, reset 'basis' (a split moves every price; a late print moves one); else splice = held bars
 *  before `fresh[0]` + `fresh` (fresh wins), capped to the newest TVC_MAX_BARS. `added` = bars newer than held's last. */
export function tvcMergeLive(held: ReadonlyArray<TvcBar>, fresh: ReadonlyArray<TvcBar>): TvcMerge {
  if (!fresh.length) return { bars: held.slice(), reset: false, why: null, added: 0, rejected: false };
  const lastT = held.length ? held[held.length - 1].t : null;
  const added = newerThan(fresh, lastT);
  const byT = new Map<number, TvcBar>();
  for (const b of held) byT.set(b.t, b);
  const overlap = fresh.filter((b) => byT.has(b.t));
  if (!overlap.length) return { bars: fresh.slice(-TVC_MAX_BARS), reset: true, why: 'gap', added, rejected: false };
  const compared = overlap.filter((b) => b.t !== lastT);
  if (compared.length && compared.every((b) => (byT.get(b.t) as TvcBar).c !== b.c)) {
    return { bars: fresh.slice(-TVC_MAX_BARS), reset: true, why: 'basis', added, rejected: false };
  }
  const first = fresh[0];
  const keep = held.filter((b) => b.t < first.t && b.x < first.x);
  return { bars: keep.concat(fresh).slice(-TVC_MAX_BARS), reset: false, why: null, added, rejected: false };
}

/** A history page in front of the held bars. The page's last bar must be `held[0]` (same `t`): any of o/h/l/c differs →
 *  rejected, held unchanged; equal → the page without that bar + held. A page with no boundary bar is accepted. Only
 *  page bars strictly before held[0] (by `t` and `x`) are prepended. `added` = bars prepended. */
export function tvcMergePage(held: ReadonlyArray<TvcBar>, page: ReadonlyArray<TvcBar>): TvcMerge {
  const same = { bars: held.slice(), reset: false, why: null, added: 0, rejected: false } as TvcMerge;
  if (!page.length) return same;
  if (!held.length) return { ...same, bars: page.slice(), added: page.length };
  const h0 = held[0];
  const last = page[page.length - 1];
  if (last.t === h0.t && (last.o !== h0.o || last.h !== h0.h || last.l !== h0.l || last.c !== h0.c)) {
    return { ...same, rejected: true };
  }
  const front = page.filter((b) => b.t < h0.t && b.x < h0.x);
  return { bars: front.concat(held), reset: false, why: null, added: front.length, rejected: false };
}

const ymd = (d: Date): string => `${d.getUTCFullYear()}-${two(d.getUTCMonth() + 1)}-${two(d.getUTCDate())}`;

/** The trade date of an as-if-UTC time: its UTC date; from `rollHour` (the 20:00 overnight open) on, the NEXT MARKET
 *  DAY — Sat / Sun and the house holiday calendar (marketSession.US_MARKET_HOLIDAYS) skipped: Sun 20:00 → Mon,
 *  Thu 20:00 → Fri, Fri 20:00 → Mon (refix 2026-12-07; was + 1 calendar day → a Saturday). */
export function tvcTradeDate(x: number, rollHour: number): string {
  const d = new Date(x * 1000);
  if (d.getUTCHours() >= rollHour) {
    do d.setUTCDate(d.getUTCDate() + 1);
    while (d.getUTCDay() === 0 || d.getUTCDay() === 6 || US_MARKET_HOLIDAYS[ymd(d)] != null);
  }
  return ymd(d);
}

/** A run of bars of one session kind; `from` / `to` are bar INDICES, both inclusive. */
export type TvcShade = { from: number; to: number; kind: 'on' | 'pre' | 'ah' };
/** Runs of equal non-null `s`, by index. 1D (no `s`) → none. */
export function tvcShadeRuns(bars: ReadonlyArray<TvcBar>): TvcShade[] {
  const out: TvcShade[] = [];
  for (let i = 0; i < bars.length; i++) {
    const s = bars[i].s;
    if (!s) continue;
    const prev = out.length ? out[out.length - 1] : null;
    if (prev && prev.kind === s && prev.to === i - 1) prev.to = i;
    else out.push({ from: i, to: i, kind: s });
  }
  return out;
}

/** A day line: `at` = the INDEX of the first bar of a trade date; `label` "Mon 12-07" (the trade date, no 🌙). */
export type TvcDaySep = { at: number; label: string };
/** The first bar of every trade date after the first one in the bars. */
export function tvcDaySeps(bars: ReadonlyArray<TvcBar>, rollHour: number): TvcDaySep[] {
  const out: TvcDaySep[] = [];
  let prev: string | null = null;
  for (let i = 0; i < bars.length; i++) {
    const d = tvcTradeDate(bars[i].x, rollHour);
    if (prev != null && d !== prev) {
      const [y, m, dd] = d.split('-').map(Number);
      out.push({ at: i, label: dayLabel(Date.UTC(y, m - 1, dd) / 1000) });
    }
    prev = d;
  }
  return out;
}

/** The first view, in logical (index) units: the newest `viewBars` bars + the served right gap. n = 0 → null. A
 *  `viewBars` of 0 or more than n shows every bar. */
export function tvcInitialRange(n: number, viewBars: number, gap: number): { from: number; to: number } | null {
  if (!(n > 0)) return null;
  const k = viewBars > 0 && viewBars <= n ? viewBars : n;
  return { from: n - k - 0.5, to: n - 1 + gap };
}

/** After `added` bars were prepended, the same bars stay on screen. */
export function tvcKeepRange(prev: { from: number; to: number } | null, added: number): { from: number; to: number } | null {
  if (!prev) return null;
  return { from: prev.from + added, to: prev.to + added };
}

/** A bar POSITION (a bar index, a half-bar edge like 113.5, or a fraction between two bars) → x pixels (refix 2026-12-07).
 *  `barX(j)` = the engine's x of WHOLE bar j (the chart maps it by the bar's own time), `spacing` = px per bar (uniform
 *  across the engine's time scale). The in-range bar nearest `pos` is asked, then `pos − j` spacings are added — so a
 *  shade edge, a day line, a 🔀 line or a drawing anchor between / past the bars lands where the candles are. No bars, a
 *  non-finite `pos`, an unknown bar x (a stale mark after a frame switch) or a fraction with no spacing → null (not drawn). */
export function tvcPosToX(pos: number, n: number, barX: (i: number) => number | null, spacing: number | null): number | null {
  if (!fin(pos) || !(n > 0)) return null;
  const j = Math.min(n - 1, Math.max(0, Math.round(pos)));
  const x = barX(j);
  if (!fin(x)) return null;
  if (pos === j) return x;
  return fin(spacing) ? x + (pos - j) * spacing : null;
}

export type TvcTick = { price: number; epoch: number };

/** The newest live print the tile already holds: the `c` of the live bar with the largest `as_of` across every frame,
 *  stamped `last_epoch`. Nothing usable → null (always null 20:00–04:00 ET: the live reducer carries no overnight print). */
export function tvcTickOf(live: { last_epoch: number; by: Record<string, ReadonlyArray<{ c: number; as_of: number }>> } | undefined | null): TvcTick | null {
  if (!live || typeof live !== 'object' || !fin(live.last_epoch) || !live.by || typeof live.by !== 'object') return null;
  let best: { c: number; as_of: number } | null = null;
  for (const list of Object.values(live.by)) {
    if (!Array.isArray(list)) continue;
    for (const b of list) {
      if (!b || !fin(b.c) || b.c <= 0 || !fin(b.as_of)) continue;
      if (!best || b.as_of > best.as_of) best = b;
    }
  }
  return best ? { price: best.c, epoch: live.last_epoch } : null;
}

const utcDate = (x: number): string => new Date(x * 1000).toISOString().slice(0, 10);

/** A live print into the bars — never mutates. No bars / no tick / a bad price → null.
 *  1D: the tick's ET date equals the last bar's → that bar with the close moved; any other day → null (NEVER a
 *  synthetic daily bar). Intraday: k = whole buckets from the last bar's START; k < 0 → null; k = 0 → the last bar with
 *  the close moved, high / low widened, volume untouched; k ≥ 1 → a NEW bar in the tick's OWN bucket ONLY when that
 *  whole bucket ENDS at or before the served `tickUntil` (the first session edge after the last bar's start) — then no
 *  edge lies between the two bars' judged minutes, so the copied `s` is provably right; otherwise null — the chart
 *  waits for the read (refix 2026-12-07: a 1h 09:00 bucket straddles 09:30 → null, not a 'pre' bar). */
export function tvcApplyTick(bars: ReadonlyArray<TvcBar>, tick: TvcTick | null, barSec: number, tf: TvcTf, tickUntil: number | null): TvcBar | null {
  if (!bars.length || !tick || !fin(tick.price) || tick.price <= 0 || !fin(tick.epoch)) return null;
  const last = bars[bars.length - 1];
  const price = tick.price;
  const moved = (): TvcBar => ({ ...last, c: price, h: Math.max(last.h, price), l: Math.min(last.l, price) });
  if (tf === '1D') {
    return utcDate(tick.epoch + (last.x - last.t)) === utcDate(last.x) ? moved() : null;
  }
  if (!fin(barSec) || barSec <= 0) return null;
  const k = Math.floor((tick.epoch - last.t) / barSec);
  if (k < 0) return null;
  if (k === 0) return moved();
  const x = last.x + k * barSec;
  if (tickUntil == null || !fin(tickUntil) || !(x + barSec <= tickUntil)) return null;
  return { t: last.t + k * barSec, x, o: price, h: price, l: price, c: price, v: 0, s: last.s };
}

let _running = 0;
const _waiting: Array<() => void> = [];

/** At most TVC_MAX_INFLIGHT reads running, FIFO; a rejection frees its slot like a success. */
export function tvcQueue<T>(run: () => Promise<T>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const start = (): void => {
      _running += 1;
      let p: Promise<T>;
      try { p = Promise.resolve(run()); } catch (e) { p = Promise.reject(e); }
      p.then(resolve, reject).finally(() => {
        _running -= 1;
        const next = _waiting.shift();
        if (next) next();
      });
    };
    if (_running < TVC_MAX_INFLIGHT) start();
    else _waiting.push(start);
  });
}
