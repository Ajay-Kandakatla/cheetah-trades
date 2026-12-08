/* 🧱 depthRank — the 🧱 Order Flow tab's path, parser, formatters and chrome words (2026-12-07, orderflow-tab spec rev 2
 * §3.3 / §3.5, WP-C rank-fe).
 *
 * Ajay 2026-12-07: "Research the best way others are using order flow and create a new tab for order flow for strategy
 * to pick stock give me the top list of 5 based on most monstrous order book.. Looks for other traders who use this
 * concept and how they use it and create the strategy".
 *
 * 🔴 OUTSIDE Gajjala's playbook (T2 "I don't use level2 at all") — his calls Q1/Q2 2026-12-07: build it, ONE rank, on
 * this tab only. UNMEASURED: no study says a big book picks a winner. Nothing here alerts, gates, pushes or sizes a
 * trade. READ-ONLY: the only request is the rank POST (hooks/useDepthRank). Every word about the BOOK is served by
 * backend/orderflow/depth_rank.py (`notes`, `text`, `banner`, `by_options`); this file types only control chrome
 * (OF_UI) and the cited "How traders use it" lines of spec §3.4 (OF_HOW_TRADERS).
 *
 * The parser never throws: a row with no symbol, a non-finite `book_usd` or a non-finite `age_s` is DROPPED (a row is
 * never shown without its age, spec §6); a wall missing its side, price, untouched size, untouched $ or % from mid is
 * null (the untouched cell never shows $ alone, spec §3.5); string numbers are never accepted. No default order key is
 * typed here: the key sent is the user's pick or the SERVED `by` (his Q3 answer lives in depth_rank.RANK_BY_DEFAULT). */
import { CARD_LIVE_MS } from './cardLive';
import { depthPriceText, depthSizeText } from './depthBook';
import { GGW_FOCUS_PARAM, GGW_TAB } from './gajjalaWatch';

export const DEPTH_RANK_PATH = '/orderflow/depth/rank';

export type DepthRankSide = 'bid' | 'ask';
export type DepthRankWall = {
  side: DepthRankSide; price: number; untouched_sh: number; untouched_usd: number; peak_sh: number | null; dist_pct: number;
};
export type DepthRankWallNow = { side: DepthRankSide; price: number; sh: number; usd: number; held_s: number | null };
export type DepthRankRow = {
  symbol: string; rank: number | null; pass_id: number | null; session: string | null; sampled_et: string | null;
  age_s: number; dwell_s: number | null; n_s: number | null; yours: boolean;
  book_usd: number; bid_usd: number | null; ask_usd: number | null; bid_sh: number | null; ask_sh: number | null;
  imbalance_pct: number | null; wall: DepthRankWall | null; wall_now: DepthRankWallNow | null;
  added_bid: number | null; pulled_bid: number | null; added_ask: number | null; pulled_ask: number | null;
  spread_pct: number | null; mid: number | null; venues_seen: string[]; sane: boolean | null;
};
export type DepthRankNotRanked = { symbol: string; state: string | null; text: string | null };
export type DepthRankNotes = {
  unmeasured: string | null; gg: string | null; depth: string | null; bait: string | null; venue: string | null;
  price: string | null; nulls: string | null; honesty: string | null; coverage: string | null; pulled: string | null;
};
export type DepthRank = {
  rev: string | null; rank_rev: string | null; fake: boolean; banner: string | null; state: string; text: string | null;
  as_of_et: string | null; by: string | null; by_options: { key: string; label: string }[]; top_n: number | null;
  dwell_s: number | null; poll_ms: number | null; pass_id: number | null; pass_done_et: string | null;
  last_pass_s: number | null; slots: { max: number | null; sampler: number | null; books_open: string[] };
  universe_n: number | null; sampled_n: number | null; rows: DepthRankRow[]; rest: DepthRankRow[];
  not_ranked: DepthRankNotRanked[]; notes: DepthRankNotes;
};

/** The note keys, in the order the ⓘ fold prints them (spec §3.3 `notes`). */
export const OF_NOTE_KEYS: ReadonlyArray<keyof DepthRankNotes> =
  ['unmeasured', 'gg', 'depth', 'bait', 'venue', 'price', 'nulls', 'honesty', 'coverage', 'pulled'];

/** Control chrome only — never a sentence about a book. */
export const OF_UI = {
  unmeasured: 'UNMEASURED',
  fakeFallback: 'FAKE FEED',
  foldSummary: 'ⓘ How to read this',
  howTitle: 'How traders use it (each line UNMEASURED here)',
  byLabel: 'Order by',
  colRank: '#', colSymbol: 'Stock', colWall: 'Untouched wall', colBook: 'Book $', colImb: 'Imbalance', colAge: 'Age',
  yours: '\u{1F4D6} yours',
  restSummary: (n: number) => `${n} more · with their age`,
  notRankedSummary: (n: number) => `${n} not ranked`,
  loading: 'Reading the rank…',
  failed: 'The rank could not be read.',
  emptyWatch: 'Your \u{1F440} Watch has no names — this tab samples only the names on it.',
  noRows: 'No ranked names yet.',
  fromMid: 'from mid',
  sh: 'sh',
} as const;

/** Spec §3.4 — what practitioners do with the book, each line cited, UNMEASURED here; the display rule after the dash. */
export const OF_HOW_TRADERS: ReadonlyArray<string> = [
  'Pick from the scanner, read the book second (Warrior Trading; SMB Capital "Stocks in Play"; Humbled Trader) — so this tab reads only your \u{1F440} Watch names.',
  'A wall marks a level, not a direction (Kavajecz-Odders-White 2004) — read its price and % from mid on the ⤢ chart. Our own level studies (resting liquidity, demand zones) found no edge or no verdict.',
  'Real vs fake: a fake wall disappears before price reaches it (Bookmap) — this tab CANNOT run that test, because a fill and a cancel look the same here. Read it live on ⤢ \u{1F4D6} Book.',
  'Eaten-through: a big seller chewed through can be a breakout entry, and the same seller can scare you out (Warrior Trading, Ross Cameron) — that needs the tape; watch it live on ⤢ \u{1F4D6} Book. This tab cannot see fills.',
  'Absorption / hidden size: trades hit a level that does not move (Jigsaw: "fading all absorption will fail"; BBT) — that needs the tape, and our bar version tested INVERTED.',
  'Horizon: seconds to about an hour (Jigsaw 3-4 min; SMB ~1 h; Cont-Kukanov-Stoikov 2014) — every row shows its age, and the top 5 comes from one pass only.',
];

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const num = (v: unknown): number | null => (fin(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() !== '' ? v : null);
const side = (v: unknown): DepthRankSide | null => (v === 'bid' || v === 'ask' ? v : null);
const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string' && x !== '') : []);

function parseWall(raw: unknown): DepthRankWall | null {
  if (!isObj(raw)) return null;
  const s = side(raw.side);
  if (!s || !fin(raw.price) || !fin(raw.untouched_sh) || !fin(raw.untouched_usd) || !fin(raw.dist_pct)) return null;
  return { side: s, price: raw.price, untouched_sh: raw.untouched_sh, untouched_usd: raw.untouched_usd,
    peak_sh: num(raw.peak_sh), dist_pct: raw.dist_pct };
}

function parseWallNow(raw: unknown): DepthRankWallNow | null {
  if (!isObj(raw)) return null;
  const s = side(raw.side);
  if (!s || !fin(raw.price) || !fin(raw.sh) || !fin(raw.usd)) return null;
  return { side: s, price: raw.price, sh: raw.sh, usd: raw.usd, held_s: num(raw.held_s) };
}

/** One served row, or null (dropped) without a symbol, a finite `book_usd` and a finite `age_s`. */
export function parseDepthRankRow(raw: unknown): DepthRankRow | null {
  if (!isObj(raw)) return null;
  const symbol = str(raw.symbol);
  if (!symbol || !fin(raw.book_usd) || !fin(raw.age_s)) return null;
  return {
    symbol, rank: num(raw.rank), pass_id: num(raw.pass_id), session: str(raw.session), sampled_et: str(raw.sampled_et),
    age_s: raw.age_s, dwell_s: num(raw.dwell_s), n_s: num(raw.n_s), yours: raw.yours === true,
    book_usd: raw.book_usd, bid_usd: num(raw.bid_usd), ask_usd: num(raw.ask_usd), bid_sh: num(raw.bid_sh),
    ask_sh: num(raw.ask_sh), imbalance_pct: num(raw.imbalance_pct), wall: parseWall(raw.wall),
    wall_now: parseWallNow(raw.wall_now), added_bid: num(raw.added_bid), pulled_bid: num(raw.pulled_bid),
    added_ask: num(raw.added_ask), pulled_ask: num(raw.pulled_ask), spread_pct: num(raw.spread_pct), mid: num(raw.mid),
    venues_seen: strs(raw.venues_seen), sane: typeof raw.sane === 'boolean' ? raw.sane : null,
  };
}

const parseRows = (raw: unknown): DepthRankRow[] => {
  if (!Array.isArray(raw)) return [];
  const out: DepthRankRow[] = [];
  for (const r of raw) { const p = parseDepthRankRow(r); if (p) out.push(p); }
  return out;
};

function parseNotes(raw: unknown): DepthRankNotes {
  const o = isObj(raw) ? raw : {};
  return {
    unmeasured: str(o.unmeasured), gg: str(o.gg), depth: str(o.depth), bait: str(o.bait), venue: str(o.venue),
    price: str(o.price), nulls: str(o.nulls), honesty: str(o.honesty), coverage: str(o.coverage), pulled: str(o.pulled),
  };
}

/** The served rank, or null unless it is an object with a string `state`. The api's service-down answer
 *  ({state, text, rows: [], rest: [], not_ranked: []}) parses with every other field empty. Never throws. */
export function parseDepthRank(raw: unknown): DepthRank | null {
  if (!isObj(raw) || typeof raw.state !== 'string' || raw.state === '') return null;
  const slots = isObj(raw.slots) ? raw.slots : {};
  const byOptions: { key: string; label: string }[] = [];
  if (Array.isArray(raw.by_options)) {
    for (const o of raw.by_options) {
      if (isObj(o) && str(o.key) && str(o.label)) byOptions.push({ key: o.key as string, label: o.label as string });
    }
  }
  const notRanked: DepthRankNotRanked[] = [];
  if (Array.isArray(raw.not_ranked)) {
    for (const n of raw.not_ranked) {
      const s = isObj(n) ? str(n.symbol) : null;
      if (s && isObj(n)) notRanked.push({ symbol: s, state: str(n.state), text: str(n.text) });
    }
  }
  return {
    rev: str(raw.rev), rank_rev: str(raw.rank_rev), fake: raw.fake === true, banner: str(raw.banner), state: raw.state,
    text: str(raw.text), as_of_et: str(raw.as_of_et), by: str(raw.by), by_options: byOptions, top_n: num(raw.top_n),
    dwell_s: num(raw.dwell_s), poll_ms: num(raw.poll_ms), pass_id: num(raw.pass_id), pass_done_et: str(raw.pass_done_et),
    last_pass_s: num(raw.last_pass_s),
    slots: { max: num(slots.max), sampler: num(slots.sampler), books_open: strs(slots.books_open) },
    universe_n: num(raw.universe_n), sampled_n: num(raw.sampled_n), rows: parseRows(raw.rows), rest: parseRows(raw.rest),
    not_ranked: notRanked, notes: parseNotes(raw.notes),
  };
}

/** The poll period: the served `poll_ms` (= min(dwell, lease / 2) on the service), never above CARD_LIVE_MS — the lease
 *  pattern's half-TTL (RANK_LEASE_TTL_S = live_hub.INTEREST_TTL_SEC = 2 × CARD_LIVE_SEC), so the lease never lapses
 *  while the tab is open. Junk / missing / non-positive → CARD_LIVE_MS. */
export function rankPollMs(rank: DepthRank | null): number {
  const p = rank?.poll_ms;
  return fin(p) && p > 0 ? Math.min(p, CARD_LIVE_MS) : CARD_LIVE_MS;
}

/** The served top_n split: the first `top_n` rows; any served overflow leads the fold. A junk top_n keeps every row. */
export function splitTop(rank: DepthRank): { top: DepthRankRow[]; rest: DepthRankRow[] } {
  const n = fin(rank.top_n) && rank.top_n >= 0 ? Math.floor(rank.top_n) : rank.rows.length;
  return { top: rank.rows.slice(0, n), rest: [...rank.rows.slice(n), ...rank.rest] };
}

/** True when any shown row was sampled outside the regular session — the head then carries the served bait note
 *  (spec §3.2 sessions: the default, his Q8). */
export function anyOutsideRth(rank: DepthRank): boolean {
  return [...rank.rows, ...rank.rest].some((r) => r.session !== null && r.session !== 'rth');
}

/** "$1.23B" / "$4.5M" / "$12.3K" / "$950"; junk → "—". */
export function fmtUsd(n: number | null | undefined): string {
  if (!fin(n)) return '—';
  const a = Math.abs(n);
  const sign = n < 0 ? '-' : '';
  if (a >= 1e9) return `${sign}$${(a / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `${sign}$${(a / 1e3).toFixed(1)}K`;
  return `${sign}$${Math.round(a)}`;
}

/** "45s" / "3m 05s" / "1h 04m"; junk or negative → "—". */
export function fmtAge(s: number | null | undefined): string {
  if (!fin(s) || s < 0) return '—';
  const t = Math.floor(s);
  if (t < 60) return `${t}s`;
  if (t < 3600) return `${Math.floor(t / 60)}m ${String(t % 60).padStart(2, '0')}s`;
  return `${Math.floor(t / 3600)}h ${String(Math.floor((t % 3600) / 60)).padStart(2, '0')}m`;
}

/** Signed percent, 2 dp: "+1.25%" / "-0.40%" / "0.00%"; junk → "—". */
export function fmtSignedPct(n: number | null | undefined): string {
  if (!fin(n)) return '—';
  const v = Math.abs(n) < 0.005 ? 0 : n;
  return `${v > 0 ? '+' : ''}${v.toFixed(2)}%`;
}

/** The untouched-wall cell: side · price · untouched shares · untouched $ · % from mid — ALWAYS together; no wall →
 *  "—" (never the $ alone). */
export function wallText(w: DepthRankWall | null): string {
  if (!w) return '—';
  return [w.side, depthPriceText(w.price), `${depthSizeText(w.untouched_sh)} ${OF_UI.sh}`, fmtUsd(w.untouched_usd),
    `${fmtSignedPct(w.dist_pct)} ${OF_UI.fromMid}`].join(' · ');
}

/** "one pass ≈ N min · slots: S sampler / M yours" from SERVED numbers only; the pass part only after a pass closed. */
export function passLine(rank: DepthRank): string {
  const parts: string[] = [];
  if (fin(rank.last_pass_s) && rank.last_pass_s > 0) parts.push(`one pass ≈ ${(rank.last_pass_s / 60).toFixed(1)} min`);
  const sampler = fin(rank.slots.sampler) ? rank.slots.sampler : 0;
  parts.push(`slots: ${sampler} sampler / ${rank.slots.books_open.length} yours`);
  return parts.join(' · ');
}

/** Row tap → 👀 Watch focused on the name (his Q10): /chart-maps?tab=gajjala_watch&focus=SYM. */
export function ofFocusHref(sym: string): string {
  return `/chart-maps?tab=${GGW_TAB}&${GGW_FOCUS_PARAM}=${encodeURIComponent(sym)}`;
}
