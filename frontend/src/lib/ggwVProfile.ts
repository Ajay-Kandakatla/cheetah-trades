/* ggwVProfile — 👀 Gajjala's Watch: the 📊 volume profile with buy / sell delta on every Watch chart (2026-11-29, spec
 * vprofile rev 2 §3.5, WP fe). Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in
 * watch list from Previous day market open to current please? Like the one on Trading view".
 *
 * PURE. The profile is computed and stored by the backend (chart_maps/gajjala_watch/vprofile.py, the ONE engine
 * orderflow/tape.volume_profile_delta) and served per row as `vprofile`; this file only parses it, holds the toggle key
 * and maps it onto the chart with the chart's OWN price mapping (lib/chartMaps.yFor) — no second mapping, no binning.
 * Every sentence is served (`title`, `row_text`, `poc_text`, `off_text`); the FE fills only numbers into them.
 *
 * Display only, UNMEASURED: no alert, rule, sort, filter or trade reads it. 🔴 Outside Gajjala's playbook. */
import { shortVol, yFor, type Domain } from './chartMaps';

/** '0' = off; absent / anything else = ON (his ask). Its own key — lib/ggwFrames' four keys are pinned. */
export const GGW_VPROFILE_KEY = 'ggw.vprofile';
/** MINE — HIS CALL: the longest row's share of the plot width. */
export const GGW_VP_WIDTH_FRAC = 0.3;
/** MINE — HIS CALL: a row's minority side. */
export const GGW_VP_OPACITY = 0.28;
/** MINE — HIS CALL: a row's dominant side (delta readable at a glance). */
export const GGW_VP_OPACITY_DOM = 0.5;
/** MINE — rows outside the value area × this opacity. */
export const GGW_VP_OUT_VA_DIM = 0.6;
/** MINE — viewBox units between rows. */
export const GGW_VP_ROW_GAP = 0.6;
/** MINE — a flat (lo == hi) or tiny row still draws. */
export const GGW_VP_MIN_ROW_H = 1;
/** The chart's existing gold (PatternChart's confirmed marker). */
export const GGW_VP_POC_COLOR = 'var(--gold, #c9a227)';
export const GGW_VP_VA_COLOR = 'var(--text-muted, #94a3b8)';
export const GGW_VPROFILE_WORDS = {
  label: '📊 Volume profile',
  title: 'Volume profile on every Watch chart — remembered in this browser',
} as const;

/** TRANSPORT — the stored keys every served block carries (== backend gajjala_watch/vprofile.STORED_KEYS; pinned by
 *  ggwVProfile.test.ts against the backend source). A block missing any of them is junk (the backend `served` rule). */
export const GGW_VP_STORED_KEYS = [
  'rows', 'poc_i', 'val_i', 'vah_i', 'poc', 'val', 'vah', 'lo', 'hi', 'buy', 'sell', 'bars',
  'from_et', 'to_et', 'prev_session', 'prev_missing', 'px_dp', 'method',
] as const;
/** TRANSPORT — the decimals a served block may carry: 2, or si_poc.PX_DP under $1 (== backend served(); pinned by the
 *  test against backend/chart_maps/gajjala/si_poc.py). */
export const GGW_VP_PX_DPS: ReadonlyArray<number> = [2, 4];
/** TRANSPORT — the most rows a block may carry (== backend orderflow/tape.PROFILE_BUCKETS; pinned by the test against
 *  backend/orderflow/tape.py). */
export const GGW_VP_MAX_ROWS = 40;

export type GgwVpRow = { lo: number; hi: number; buy: number; sell: number };
export type GgwVProfile = {
  rows: GgwVpRow[]; poc_i: number; val_i: number; vah_i: number; poc: number; val: number; vah: number;
  lo: number; hi: number; buy: number; sell: number; delta: number; bars: number; from_et: string | null; to_et: string | null;
  prev_session: string | null; prev_missing: boolean; px_dp: number; as_of: string | null; stale: boolean; title: string;
  row_text: string | null; poc_text: string | null; off_text: { above: string | null; below: string | null };
  /** The served key of how buy / sell was split (== vprofile.METHOD); 2026-12-29, read by the shared ⤢'s legend only. */
  method?: string | null;
};

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);

/** The served block, or null for junk — the backend `served()` junk list: not an object, a stored key missing, rows not
 *  a list of 1..GGW_VP_MAX_ROWS lists of 4 finite numbers, a non-finite number, lo > hi in a row, a negative volume,
 *  rows DECREASING (equal neighbouring edges are allowed — non-decreasing, C7: the cents feed's 2-dp rounding
 *  duplicates edges on a tiny range), an index outside [0, rows), px_dp not in GGW_VP_PX_DPS. */
export function parseGgwVProfile(v: unknown): GgwVProfile | null {
  if (!isObj(v)) return null;
  for (const k of GGW_VP_STORED_KEYS) if (!(k in v)) return null;
  const raw = v.rows;
  if (!Array.isArray(raw) || raw.length < 1 || raw.length > GGW_VP_MAX_ROWS) return null;
  const rows: GgwVpRow[] = [];
  for (const r of raw) {
    if (!Array.isArray(r) || r.length !== 4 || !r.every(fin)) return null;
    const [lo, hi, buy, sell] = r as number[];
    if (lo > hi || buy < 0 || sell < 0) return null;
    const prev = rows[rows.length - 1];
    if (prev && (lo < prev.lo || hi < prev.hi)) return null;
    rows.push({ lo, hi, buy, sell });
  }
  const nums = ['poc_i', 'val_i', 'vah_i', 'poc', 'val', 'vah', 'lo', 'hi', 'buy', 'sell', 'bars', 'px_dp'] as const;
  for (const k of nums) if (!fin(v[k])) return null;
  const n = rows.length;
  const idx = (x: number) => Number.isInteger(x) && x >= 0 && x < n;
  const poc_i = v.poc_i as number; const val_i = v.val_i as number; const vah_i = v.vah_i as number;
  if (!idx(poc_i) || !idx(val_i) || !idx(vah_i)) return null;
  const buy = v.buy as number; const sell = v.sell as number;
  if (buy < 0 || sell < 0) return null;
  if ((v.lo as number) > (v.hi as number)) return null;
  const px_dp = v.px_dp as number;
  if (!GGW_VP_PX_DPS.includes(px_dp)) return null;
  if ('delta' in v && v.delta != null && !fin(v.delta)) return null;
  const off = isObj(v.off_text) ? v.off_text : {};
  return {
    rows, poc_i, val_i, vah_i,
    poc: v.poc as number, val: v.val as number, vah: v.vah as number, lo: v.lo as number, hi: v.hi as number,
    buy, sell, delta: fin(v.delta) ? v.delta : buy - sell, bars: v.bars as number,
    from_et: str(v.from_et), to_et: str(v.to_et), prev_session: str(v.prev_session), prev_missing: v.prev_missing === true,
    px_dp, as_of: str(v.as_of), stale: v.stale === true, title: str(v.title) ?? '',
    row_text: str(v.row_text), poc_text: str(v.poc_text),
    off_text: { above: str(off.above), below: str(off.below) },
    method: str(v.method),
  };
}

/** Only '0' is off — absent / junk / an unreadable store read ON (his ask). */
export function readGgwVProfile(): boolean {
  try { return window.localStorage.getItem(GGW_VPROFILE_KEY) !== '0'; } catch { return true; }
}
/** on → the key removed (the default); off → '0'. A private window keeps the choice for this visit only. */
export function saveGgwVProfile(on: boolean): void {
  try {
    if (on) window.localStorage.removeItem(GGW_VPROFILE_KEY);
    else window.localStorage.setItem(GGW_VPROFILE_KEY, '0');
  } catch { /* private window: the choice lasts this visit */ }
}

/** symbol → its served block (rows with no block are left out). */
export function ggwVpBySymbol(
  rows: ReadonlyArray<{ symbol: string; vprofile?: GgwVProfile | null }>,
): Record<string, GgwVProfile> {
  const out: Record<string, GgwVProfile> = {};
  for (const r of rows || []) if (r && r.vprofile) out[r.symbol] = r.vprofile;
  return out;
}

/** 📐 Y-axis "stretch to fit" (Ajay 2026-11-29, his pick on HIS CALL #8 / D5): the profile's whole price range —
 *  the lowest row's lo to the highest row's hi — that PatternChart folds into its price domain while 📊 is on, so every
 *  row and the POC sit on the chart (like TradingView). null for junk (no rows, a non-finite edge, lo > hi in a row) or
 *  a profile with no volume (ggwVpGeom draws nothing then) — the chart's domain is then exactly today's. */
export function ggwVpPriceRange(p: GgwVProfile | null | undefined): { lo: number; hi: number } | null {
  if (!p || !Array.isArray(p.rows) || !p.rows.length) return null;
  let lo = Infinity;
  let hi = -Infinity;
  let total = 0;
  for (const r of p.rows) {
    if (!r || !fin(r.lo) || !fin(r.hi) || r.lo > r.hi) return null;
    if (r.lo < lo) lo = r.lo;
    if (r.hi > hi) hi = r.hi;
    total += (fin(r.buy) ? r.buy : 0) + (fin(r.sell) ? r.sell : 0);
  }
  return total > 0 && fin(lo) && fin(hi) ? { lo, hi } : null;
}

export type GgwVpRect = {
  i: number; y: number; h: number; x: number; buyW: number; sellW: number; inVa: boolean; poc: boolean;
  buyOp: number; sellOp: number; title: string;
};
export type GgwVpGeom = {
  rects: GgwVpRect[]; maxW: number; pocY: number | null; vahY: number | null; valY: number | null;
  pocTitle: string; above: { y: number; title: string } | null; below: { y: number; title: string } | null;
};

const signed = (d: number) => `${d < 0 ? '−' : '+'}${shortVol(Math.abs(d))}`;
const joinTitle = (head: string | null, tail: string) => (head ? (tail ? `${head}\n${tail}` : head) : tail);

/** A row's hover: the served row_text with its numbers filled, then the served title. */
function rowTitle(p: GgwVProfile, r: GgwVpRow): string {
  const head = p.row_text
    ? p.row_text
      .split('{lo}').join(r.lo.toFixed(p.px_dp))
      .split('{hi}').join(r.hi.toFixed(p.px_dp))
      .split('{buy}').join(shortVol(r.buy))
      .split('{sell}').join(shortVol(r.sell))
      .split('{delta}').join(signed(r.buy - r.sell))
    : null;
  return joinTitle(head, p.title);
}

/** The share of the profile's volume off the chart on one side: '<1' when some but it rounds to 0. */
function offPct(off: number, total: number): string {
  const pct = Math.round((100 * off) / total);
  return pct === 0 ? '<1' : String(pct);
}

/** == the House marker offsets (were the literals padY + 7 / H - padY - 2 in ggwVpGeom). */
export const GGW_VP_MARK_TOP = 7;
export const GGW_VP_MARK_BOTTOM = 2;
/** The scale a profile is laid on (2026-12-07, spec tvvp §3.1): the price window [lo, hi] shown, price → y (null /
 *  non-finite = not placeable), and the ▲ / ▼ marker y's. House: yFor over the domain; TV: the candle series' own
 *  priceToCoordinate (lib/tvcVProfile.ts). */
export type GgwVpScale = { lo: number; hi: number; y: (v: number) => number | null; top: number; bottom: number };

/** The profile on THIS chart's price scale (spec §3.5): rows anchored at the plot's RIGHT end, the longest row
 *  frac × plotW wide, each row clipped to the domain; rows wholly off the chart are summed per side into the ▲ / ▼
 *  markers (PatternChart widens its domain by ggwVpPriceRange — his pick 2026-11-29 — so there they never show); the POC line at the POC row's mid, the VAH / VAL lines at the value
 *  area's OUTER row edges (C5). null when nothing traded. A thin wrapper over ggwVpGeomOn with the House mapping (yFor)
 *  — output byte-identical to before 2026-12-07 (golden lib/__fixtures__/ggwVpGeom_house_2026_12_07.golden.json). */
export function ggwVpGeom(
  p: GgwVProfile, domain: Domain, H: number, padY: number, plotW: number, frac: number = GGW_VP_WIDTH_FRAC,
): GgwVpGeom | null {
  if (![domain?.lo, domain?.hi, H, padY].every(fin)) return null;
  return ggwVpGeomOn(p, {
    lo: domain.lo, hi: domain.hi, y: (v: number) => yFor(v, domain, H, padY),
    top: padY + GGW_VP_MARK_TOP, bottom: H - padY - GGW_VP_MARK_BOTTOM,
  }, plotW, frac);
}

/** ggwVpGeom on any scale (2026-12-07, spec tvvp §3.1) — the y-agnostic body. null: no rows, a non-finite
 *  lo / hi / top / bottom / plotW / frac, `y` not a function, or nothing traded. The ONE rule the House never meets
 *  (yFor is always finite): a row whose clipped top or bottom edge maps to a non-finite / null y is skipped, and the
 *  POC / VAH / VAL y is null when the scale cannot place it. */
export function ggwVpGeomOn(
  p: GgwVProfile, s: GgwVpScale, plotW: number, frac: number = GGW_VP_WIDTH_FRAC,
): GgwVpGeom | null {
  if (!p || !Array.isArray(p.rows) || !p.rows.length) return null;
  if (!s || typeof s.y !== 'function') return null;
  if (![s.lo, s.hi, s.top, s.bottom, plotW, frac].every(fin)) return null;
  let maxTotal = 0;
  let total = 0;
  for (const r of p.rows) {
    const t = r.buy + r.sell;
    if (t > maxTotal) maxTotal = t;
    total += t;
  }
  if (!(maxTotal > 0) || !fin(total)) return null;
  const maxW = frac * plotW;
  const yOf = (v: number): number | null => {
    const out = s.y(v);
    return fin(out) ? out : null;
  };
  const rects: GgwVpRect[] = [];
  let offAbove = 0;
  let offBelow = 0;
  p.rows.forEach((r, i) => {
    const t = r.buy + r.sell;
    if (!(t > 0)) return;
    if (r.lo > s.hi) { offAbove += t; return; }
    if (r.hi < s.lo) { offBelow += t; return; }
    const yTop = yOf(Math.min(r.hi, s.hi));
    const yBot = yOf(Math.max(r.lo, s.lo));
    if (yTop == null || yBot == null) return;
    const h = Math.max(yBot - yTop - GGW_VP_ROW_GAP, GGW_VP_MIN_ROW_H);
    const buyW = (r.buy / maxTotal) * maxW;
    const sellW = (r.sell / maxTotal) * maxW;
    const inVa = p.val_i <= i && i <= p.vah_i;
    const dim = inVa ? 1 : GGW_VP_OUT_VA_DIM;
    const buyOp = (r.buy > r.sell ? GGW_VP_OPACITY_DOM : GGW_VP_OPACITY) * dim;
    const sellOp = (r.sell > r.buy ? GGW_VP_OPACITY_DOM : GGW_VP_OPACITY) * dim;
    rects.push({
      i, y: (yTop + yBot) / 2 - h / 2, h, x: plotW - buyW - sellW, buyW, sellW, inVa, poc: i === p.poc_i,
      buyOp, sellOp, title: rowTitle(p, r),
    });
  });
  const inDom = (v: number) => fin(v) && s.lo <= v && v <= s.hi;
  const vahPx = p.rows[p.vah_i]?.hi;
  const valPx = p.rows[p.val_i]?.lo;
  const marker = (off: number, text: string | null, at: number) =>
    (off > 0 && text ? { y: at, title: text.split('{pct}').join(offPct(off, total)) } : null);
  return {
    rects, maxW,
    pocY: inDom(p.poc) ? yOf(p.poc) : null,
    vahY: vahPx != null && inDom(vahPx) ? yOf(vahPx) : null,
    valY: valPx != null && inDom(valPx) ? yOf(valPx) : null,
    pocTitle: joinTitle(p.poc_text, p.title),
    above: marker(offAbove, p.off_text?.above ?? null, s.top),
    below: marker(offBelow, p.off_text?.below ?? null, s.bottom),
  };
}

/* 📊 2026-12-01 (spec vpbtn §3.6, WP fe) — Ajay: "The new build you are doing can you make it on demand to re calculate
 * for newly added Stock from Zeonddo live.. So I can refresh it if the volume profile is stale like the rules button give
 * me a volume profile button. at the bottom". ONE owner-only POST per tap (backend gajjala_watch/vp_refresh.refresh)
 * recomputes that one name's profile with the same engine; the answered block overlays that card until the board serves
 * an equal-or-newer `to_et`. Every sentence about the stock is served; the FE types only the control chrome below.
 * Display only, 🔴 outside Gajjala's playbook, UNMEASURED. */

/** == backend gajjala_watch/constants.API_VP_REFRESH_PATH minus "/{symbol}". Literal: gajjalaWatch.ts imports this file. */
export const GGW_VP_REFRESH_PATH = '/chart-maps/gajjala-watch/vprofile';
/** The refresh route for one ticker (the server normalizes the symbol and checks it is on his Watch). */
export function ggwVpRefreshPath(sym: string): string {
  return `${GGW_VP_REFRESH_PATH}/${encodeURIComponent(String(sym).trim())}`;
}
/** Control chrome only (no word about a stock): the wait word, the request-failed word, the no-profile dash. */
export const GGW_VP_REFRESH = {
  busy: '📊 Recomputing…', failed: 'Could not recompute the volume profile.', none: '—',
} as const;
export function ggwVpRefreshTitle(sym: string): string { return `Recompute ${sym}'s volume profile now`; }

const END_RE = /^\d{4}-(\d{2}-\d{2} \d{2}:\d{2})/;
/** [C6] The profile's DATA END (`to_et` "YYYY-MM-DD HH:MM") as "MM-DD HH:MM" — a text slice, no clock math. Junk, null or
 *  a missing `to_et` → GGW_VP_REFRESH.none. */
export function ggwVpEndText(p: GgwVProfile | null | undefined): string {
  const t = p && typeof p.to_et === 'string' ? END_RE.exec(p.to_et) : null;
  return t ? t[1] : GGW_VP_REFRESH.none;
}

export type GgwVpRefreshAnswer = {
  state: string; symbol: string | null; text: string | null; at_et: string | null; stored: boolean;
  vprofile: GgwVProfile | null;
};
/** The served answer → its typed shape; null for junk / no string `state`. `vprofile` through parseGgwVProfile (junk →
 *  null); `stored` true only when served exactly true. */
export function parseGgwVpRefresh(raw: unknown): GgwVpRefreshAnswer | null {
  if (!isObj(raw) || typeof raw.state !== 'string' || !raw.state.trim()) return null;
  return {
    state: raw.state, symbol: str(raw.symbol), text: str(raw.text), at_et: str(raw.at_et),
    stored: raw.stored === true, vprofile: parseGgwVProfile(raw.vprofile),
  };
}

/** The block a card draws: the fresh (tapped) one wins only when the board has none or fresh.to_et > board.to_et (text
 *  compare, "YYYY-MM-DD HH:MM"); equal or older → the board's. */
export function ggwVpPick(board: GgwVProfile | undefined, fresh: GgwVProfile | undefined): GgwVProfile | undefined {
  if (!fresh) return board;
  if (!board) return fresh;
  return (fresh.to_et ?? '') > (board.to_et ?? '') ? fresh : board;
}
/** The board's symbol → block map with the tapped blocks overlaid (ggwVpPick per symbol). Returns `by` ITSELF when no
 *  fresh entry wins; otherwise a copy — the board's objects kept by identity (useGgwVpTile memoises on them). */
export function ggwVpWithFresh(
  by: Record<string, GgwVProfile>, fresh: Readonly<Record<string, GgwVProfile>>,
): Record<string, GgwVProfile> {
  let out: Record<string, GgwVProfile> | null = null;
  for (const sym of Object.keys(fresh || {})) {
    const pick = ggwVpPick(by[sym], fresh[sym]);
    if (pick && pick !== by[sym]) {
      if (!out) out = { ...by };
      out[sym] = pick;
    }
  }
  return out ?? by;
}
