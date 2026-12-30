/* 📖 depthBook — the IBKR order book (Level 2) panel's paths, chrome words, parsers and the heat store (2026-11-29,
 * spec l2book rev 2 §3.11, WP fe-book).
 *
 * Ajay 2026-11-29: "Do we have any live order book to render something like this" · his pick: "Buy a Level 2 feed and
 * build a live order book" · "Let's do IBKR with API please".
 *
 * 🔴 OUTSIDE Gajjala's playbook (GG reads volume bars, not the book) — Ajay chose it anyway. DISPLAY ONLY: nothing
 * rings, gates, sorts or sizes on depth. UNMEASURED: no study says the book predicts price. READ-ONLY: the depth client
 * never sends an order. Every sentence about the FEED is served by backend/orderflow/depth.py; this file types only
 * control chrome (DEPTH_UI) and the three sentences about the browser's own link (failed / gaveUp / reconnecting).
 *
 * The heat store [fixed: C4]: 15-second columns UPSERTED from the history route (depthUpsertCols — same t replaced,
 * newer t appended, oldest cut above DEPTH_COLS_MAX), clocked by the served col_seq (hooks/useDepthBook). A whole
 * 04:00-20:00 day is 3,840 columns and fits. Pure: no fetch, no timer, no storage.
 *
 * 2026-12-08 (spec booklean rev 2, WP fe-lean): `book_lean` = the served Book lean strip, parsed by lib/depthLean
 * (🔴 outside Gajjala, DISPLAY ONLY, UNMEASURED); null when absent or junk.
 *
 * 2026-12-29 (spec shared-expand rev 2 §3.9, package B): `stale_as_of_et` is parsed (served since day one, dropped here
 * until now), the source line, and the slot-release route — built but OFF (DEPTH_RELEASE_ON). */
import { tfBarMin } from './chartMaps';
import type { GgwRow } from './gajjalaWatch';
import type { GgwLiveSym } from './ggwLive';
import { parseDepthLean, type DepthBookLean } from './depthLean';

export const DEPTH_STATUS_PATH = '/orderflow/depth/status';
export const depthSubscribePath = (sym: string) => `/orderflow/depth/${encodeURIComponent(sym)}/subscribe`;
export const depthBookPath = (sym: string) => `/orderflow/depth/${encodeURIComponent(sym)}/book`;
/** `?since=` / `step=` only when finite. */
export const depthHistoryPath = (sym: string, since?: number | null, step?: number | null): string => {
  const q: string[] = [];
  if (typeof since === 'number' && Number.isFinite(since)) q.push(`since=${since}`);
  if (typeof step === 'number' && Number.isFinite(step)) q.push(`step=${step}`);
  return `/orderflow/depth/${encodeURIComponent(sym)}/history${q.length ? `?${q.join('&')}` : ''}`;
};
export const depthStreamPath = (sym: string) => `/orderflow/depth/${encodeURIComponent(sym)}/stream`;
export const depthReleasePath = (sym: string) => `/orderflow/depth/${encodeURIComponent(sym)}/release`;

/** 🔒 OFF until Ajay decides (spec shared-expand §7 HIS CALL 3): freeing an IBKR slot when the shared ⤢ closes needs a new
 *  route in the `depth` container, which is not built. While false: no release request is ever sent and every subscribe
 *  body is today's. Turn it on only after that route is served. */
export const DEPTH_RELEASE_ON: boolean = false;
export const DEPTH_OPENER_SHARED = 'shared';

export const DEPTH_UI = {
  glyph: '📖', label: 'Book', openTitle: 'Open the order book', closeTitle: 'Close the order book',
  close: '✕', failed: 'The book could not be read.', gaveUp: 'The book could not be read — close and reopen 📖 Book.',
  reconnecting: 'Reconnecting…', ownerOnly: 'The order book is shown to the account owner only.',
  source: 'Source', sourceIbkr: 'IBKR depth', price: 'Price', size: 'Size', cum: 'Cum', spread: 'Spread', imbalance: 'Imbalance',
  last: 'last', heat: 'heat', added: 'added', left: 'left', largest: 'largest', venues: 'venues',
  top: 'top', bid: 'bid', ask: 'ask', levels: 'levels', thin: 'one level a side, not full depth',
} as const;
export const DEPTH_FOLD_KEY = 'book';
export const DEPTH_HEAT_LS = 'depth.heat';          // '0' = off; anything else / blocked storage = on
export const DEPTH_LADDER_ROWS = 12;
export const DEPTH_LADDER_ROWS_PHONE = 8;
export const DEPTH_STORE_STEP_S = 15;               // [fixed: C4] the heat store's bucket: 57,600 s (04:00-20:00) / 15 = 3,840 columns
export const DEPTH_COLS_MAX = 4000;                 // [fixed: C4] more than one whole chart day at the store step
export const DEPTH_RETRY_DELAYS_MS = [3000, 5000, 10000, 20000, 30000] as const;   // [fixed: C3] five tries, 68 s in all
export const DEPTH_RESUB_MS = 10000;                // [fixed: C3] at most one re-subscribe per this on `not_subscribed`
export const DEPTH_STALL_MS = 40000;                // [fixed: C3] no `book` and no `hb` for this long = a dead stream (server heartbeat every 15 s)
export const DEPTH_STALL_CHECK_MS = 5000;
export const DEPTH_HB_EVENT = 'hb';                 // [fixed: C3] equals depth.py STREAM_HB_EVENT (pinned by guard G11)

export type DepthVenue = { mm: string; size: number };
export type DepthLevel = { price: number; size: number; cum: number; venues: DepthVenue[] };
export type DepthCol = { t: number; dt: number; bp: number[]; bs: number[]; ap: number[]; as: number[] };
export type DepthAgg = {
  levels: number; bid_total: number | null; ask_total: number | null; imbalance_pct: number | null;
  largest_bid: { price: number; size: number }[]; largest_ask: { price: number; size: number }[];
  added_bid: number | null; pulled_bid: number | null; added_ask: number | null; pulled_ask: number | null; note: string | null;
};
export type DepthBook = {
  symbol: string; state: string; text: string | null; provider: string | null; fake: boolean;
  banner: string | null; seq: number; as_of_et: string | null; stale_as_of_et: string | null; bids: DepthLevel[]; asks: DepthLevel[];
  best_bid: number | null; best_ask: number | null; mid: number | null; spread: number | null; spread_pct: number | null;
  crossed: boolean; agg: DepthAgg | null; book_lean: DepthBookLean | null; col_seq: number; venues_seen: string[]; venues_note: string | null;
  sanity_note: string | null; ib_text: string | null; honesty: string | null; coverage: string | null;
};

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const num = (v: unknown): number | null => (fin(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() !== '' ? v : null);

function parseVenues(raw: unknown): DepthVenue[] {
  if (!Array.isArray(raw)) return [];
  const out: DepthVenue[] = [];
  for (const v of raw) {
    if (isObj(v) && typeof v.mm === 'string' && v.mm !== '' && fin(v.size)) out.push({ mm: v.mm, size: v.size });
  }
  return out;
}

/** Levels in SERVED order; a level whose price, size or cum is not a finite number is dropped. */
function parseLevels(raw: unknown): DepthLevel[] {
  if (!Array.isArray(raw)) return [];
  const out: DepthLevel[] = [];
  for (const l of raw) {
    if (!isObj(l) || !fin(l.price) || !fin(l.size) || !fin(l.cum)) continue;
    out.push({ price: l.price, size: l.size, cum: l.cum, venues: parseVenues(l.venues) });
  }
  return out;
}

function parsePriceSizes(raw: unknown): { price: number; size: number }[] {
  if (!Array.isArray(raw)) return [];
  const out: { price: number; size: number }[] = [];
  for (const x of raw) if (isObj(x) && fin(x.price) && fin(x.size)) out.push({ price: x.price, size: x.size });
  return out;
}

function parseAgg(raw: unknown): DepthAgg | null {
  if (!isObj(raw)) return null;
  return {
    levels: num(raw.levels) ?? 0,
    bid_total: num(raw.bid_total), ask_total: num(raw.ask_total), imbalance_pct: num(raw.imbalance_pct),
    largest_bid: parsePriceSizes(raw.largest_bid), largest_ask: parsePriceSizes(raw.largest_ask),
    added_bid: num(raw.added_bid), pulled_bid: num(raw.pulled_bid),
    added_ask: num(raw.added_ask), pulled_ask: num(raw.pulled_ask),
    note: str(raw.note),
  };
}

/** The feed's own clock stamp, `HH:MM:SS ET` (depth.py et_stamp); anything else → null. */
const STAMP_RE = /^\d{2}:\d{2}:\d{2} ET$/;
const stamp = (v: unknown): string | null => (typeof v === 'string' && STAMP_RE.test(v) ? v : null);

/** `Source: IBKR depth` only for the real IBKR feed — never for the fake one, an unknown or a missing provider. */
export function depthSourceText(book: Pick<DepthBook, 'provider' | 'fake'> | null): string | null {
  return book && book.provider === 'ibkr' && !book.fake ? `${DEPTH_UI.source}: ${DEPTH_UI.sourceIbkr}` : null;
}

/** At or under this many price levels on a side, the panel says the book is not full depth (Ajay's UI fix list, 2026-12-30). */
export const DEPTH_THIN_LEVELS = 1;

/** `3 bid · 2 ask levels` — the price levels actually received (before the ladder cuts its rows); null with none at all. */
export function depthLevelsText(book: Pick<DepthBook, 'bids' | 'asks'> | null): string | null {
  if (!book || (!book.bids.length && !book.asks.length)) return null;
  return `${book.bids.length} ${DEPTH_UI.bid} · ${book.asks.length} ${DEPTH_UI.ask} ${DEPTH_UI.levels}`;
}

/** The amber words when either side of a drawn book is one level or less; null for deeper books and for an empty one
 *  (that one prints the served reason instead). */
export function depthThinText(book: Pick<DepthBook, 'bids' | 'asks'> | null): string | null {
  if (!depthLevelsText(book)) return null;
  return Math.min(book!.bids.length, book!.asks.length) <= DEPTH_THIN_LEVELS ? DEPTH_UI.thin : null;
}

/** `Last book 10:31:02 ET, not live` — only when the served book is withheld (no live stamp beside it). */
export function depthStaleText(book: Pick<DepthBook, 'as_of_et' | 'stale_as_of_et'> | null): string | null {
  return book && book.stale_as_of_et && !book.as_of_et ? `Last book ${book.stale_as_of_et}, not live` : null;
}

/** The served book, or null unless `symbol` and `state` are strings. Non-finite numbers → null; a level with a
 *  non-finite price / size / cum is dropped; string numbers are never accepted; `venues_seen` keeps strings only. */
export function parseDepthBook(raw: unknown): DepthBook | null {
  if (!isObj(raw) || typeof raw.symbol !== 'string' || typeof raw.state !== 'string') return null;
  return {
    symbol: raw.symbol, state: raw.state, text: str(raw.text), provider: str(raw.provider), fake: raw.fake === true,
    banner: str(raw.banner), seq: num(raw.seq) ?? 0, as_of_et: str(raw.as_of_et), stale_as_of_et: stamp(raw.stale_as_of_et),
    bids: parseLevels(raw.bids), asks: parseLevels(raw.asks),
    best_bid: num(raw.best_bid), best_ask: num(raw.best_ask), mid: num(raw.mid),
    spread: num(raw.spread), spread_pct: num(raw.spread_pct), crossed: raw.crossed === true,
    agg: parseAgg(raw.agg), book_lean: parseDepthLean(raw.book_lean), col_seq: num(raw.col_seq) ?? 0,
    venues_seen: Array.isArray(raw.venues_seen) ? raw.venues_seen.filter((v): v is string => typeof v === 'string' && v !== '') : [],
    venues_note: str(raw.venues_note), sanity_note: str(raw.sanity_note), ib_text: str(raw.ib_text),
    honesty: str(raw.honesty), coverage: str(raw.coverage),
  };
}

function finArr(v: unknown): v is number[] {
  return Array.isArray(v) && v.every(fin);
}

/** [fixed: C4] The history answer: `step` = the served `step_s` (DEPTH_STORE_STEP_S when junk / missing), columns
 *  with a junk t / dt or mismatched arrays dropped, `t` ascending. */
export function parseDepthHistory(raw: unknown): { step: number; cols: DepthCol[] } {
  const o = isObj(raw) ? raw : {};
  const step = fin(o.step_s) && o.step_s > 0 ? o.step_s : DEPTH_STORE_STEP_S;
  const cols: DepthCol[] = [];
  if (Array.isArray(o.cols)) {
    for (const c of o.cols) {
      if (!isObj(c) || !fin(c.t) || !fin(c.dt) || c.dt <= 0) continue;
      if (!finArr(c.bp) || !finArr(c.bs) || !finArr(c.ap) || !finArr(c.as)) continue;
      if (c.bp.length !== c.bs.length || c.ap.length !== c.as.length) continue;
      cols.push({ t: c.t, dt: c.dt, bp: c.bp, bs: c.bs, ap: c.ap, as: c.as });
    }
  }
  cols.sort((a, b) => a.t - b.t);
  return { step, cols };
}

/** The subscribe answer `{ok, symbol, evicted, notice, book}`; null for junk. An api that could not reach the service
 *  answers the service-down BOOK shape instead — it parses as that book with no notice. */
export function parseDepthSubscribe(raw: unknown): { book: DepthBook | null; notice: string | null; evicted: string | null } | null {
  if (!isObj(raw)) return null;
  const book = parseDepthBook(isObj(raw.book) ? raw.book : raw);
  return { book, notice: str(raw.notice), evicted: str(raw.evicted) };
}

/** [fixed: C4] Upsert history columns into the store: same t → REPLACED (the partial bucket becomes whole), newer t →
 *  appended, t ascending whatever the order of `fresh`; above `max` the OLDEST go. Empty `fresh` → the SAME array. */
export function depthUpsertCols(store: ReadonlyArray<DepthCol>, fresh: ReadonlyArray<DepthCol>, max: number = DEPTH_COLS_MAX): DepthCol[] {
  if (!fresh.length) return store as DepthCol[];
  const byT = new Map<number, DepthCol>();
  for (const c of store) byT.set(c.t, c);
  for (const c of fresh) byT.set(c.t, c);
  const out = Array.from(byT.values()).sort((a, b) => a.t - b.t);
  const cap = fin(max) && max > 0 ? Math.floor(max) : DEPTH_COLS_MAX;
  return out.length > cap ? out.slice(out.length - cap) : out;
}

/** `last.t - 1` (the last, possibly partial, bucket is served again whole); null when empty. */
export function depthHistorySince(store: ReadonlyArray<DepthCol>): number | null {
  return store.length ? store[store.length - 1].t - 1 : null;
}

/** 0..100; 0 on junk or a non-positive max. */
export function depthBarPct(size: number, max: number): number {
  if (!fin(size) || !fin(max) || max <= 0 || size <= 0) return 0;
  return Math.min(100, (100 * size) / max);
}

/** 2 dp at or above 1.00, 4 dp below. */
export function depthPriceText(p: number): string {
  if (!fin(p)) return '—';
  return Math.abs(p) >= 1 ? p.toFixed(2) : p.toFixed(4);
}

/** A whole number with thousands separators. */
export function depthSizeText(n: number): string {
  if (!fin(n)) return '—';
  return Math.round(n).toLocaleString('en-US');
}

const near = (rows: DepthLevel[], last: number): number => {
  let best = 0;
  for (let i = 1; i < rows.length; i += 1) {
    if (Math.abs(rows[i].price - last) < Math.abs(rows[best].price - last)) best = i;
  }
  return best;
};

/** Where the last price sits on the drawn ladder: strictly inside the spread → the middle row; at or above the best ask
 *  → the nearest drawn ask (index best first); at or below the best bid → the nearest drawn bid; beyond the drawn rows,
 *  a missing side, or a junk last → null. */
export function depthLastMark(book: DepthBook, last: number | null, rows: number): { where: 'ask' | 'bid' | 'mid'; index: number } | null {
  if (!fin(last) || !book) return null;
  const n = fin(rows) && rows > 0 ? Math.floor(rows) : 0;
  const asks = book.asks.slice(0, n);
  const bids = book.bids.slice(0, n);
  const ba = asks.length ? asks[0].price : null;
  const bb = bids.length ? bids[0].price : null;
  if (ba != null && bb != null && last > bb && last < ba) return { where: 'mid', index: 0 };
  if (ba != null && last >= ba) {
    if (last > asks[asks.length - 1].price) return null;
    return { where: 'ask', index: near(asks, last) };
  }
  if (bb != null && last <= bb) {
    if (last < bids[bids.length - 1].price) return null;
    return { where: 'bid', index: near(bids, last) };
  }
  return null;
}

/** The ladder's "last" mark: the newest live bar close, else the last stored close of the smallest frame, else null. */
export function depthLastPrice(row: GgwRow, live?: GgwLiveSym): number | null {
  let best: { c: number; at: number } | null = null;
  const by = live && isObj(live.by) ? live.by : null;
  if (by) {
    for (const bars of Object.values(by)) {
      if (!Array.isArray(bars)) continue;
      for (const b of bars) {
        if (!b || !fin(b.c)) continue;
        const at = fin(b.as_of) ? b.as_of : -Infinity;
        if (!best || at > best.at) best = { c: b.c, at };
      }
    }
  }
  if (best) return best.c;
  const frames = Array.isArray(row?.frames) ? row.frames : [];
  let pick: { c: number; min: number } | null = null;
  for (const f of frames) {
    const bars = f?.tile?.bars;
    if (!Array.isArray(bars) || !bars.length) continue;
    const c = bars[bars.length - 1]?.c;
    if (!fin(c)) continue;
    const min = num(f.axis?.frame_min) ?? tfBarMin(f.tf) ?? Infinity;
    if (!pick || min < pick.min) pick = { c, min };
  }
  return pick ? pick.c : null;
}
