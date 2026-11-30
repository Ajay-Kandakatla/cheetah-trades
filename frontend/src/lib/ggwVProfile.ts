/* ggwVProfile — 👀 Gajjala's Watch: the 📊 volume profile on every Watch chart (2026-11-29, spec vprofile rev 2 §3.5,
 * WP fe). Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous
 * day market open to current please? Like the one on Trading view". Then, the same day: "Ignore the delta..I have to
 * learn that concept for now I will stick with Gajjals.. Just do the volume profile" — one bar per row, sized by the
 * row's total volume, one neutral colour (GGW_VP_FILL). An older block (rows of four numbers) is read as volume only.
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
/** MINE — HIS CALL: a row's bar inside the value area (the value the brighter half of a row used, 2026-11-29). */
export const GGW_VP_OPACITY = 0.5;
/** MINE — rows outside the value area × this opacity. */
export const GGW_VP_OUT_VA_DIM = 0.6;
/** MINE — viewBox units between rows. */
export const GGW_VP_ROW_GAP = 0.6;
/** MINE — a flat (lo == hi) or tiny row still draws. */
export const GGW_VP_MIN_ROW_H = 1;
/** The chart's existing gold (PatternChart's confirmed marker). */
export const GGW_VP_POC_COLOR = 'var(--gold, #c9a227)';
export const GGW_VP_VA_COLOR = 'var(--text-muted, #94a3b8)';
/** Every row's ONE fill (2026-11-29, "Just do the volume profile"): the chart's existing neutral — PatternChart's
 *  BAND_FILL.neutral / the tile's --text-muted grey, the colour it gives a range "neither a floor nor a lid". */
export const GGW_VP_FILL = 'var(--text-muted, #94a3b8)';
export const GGW_VPROFILE_WORDS = {
  label: '📊 Volume profile',
  title: 'Volume profile on every Watch chart — remembered in this browser',
} as const;

/** TRANSPORT — the stored keys every served block carries (== backend gajjala_watch/vprofile.STORED_KEYS; pinned by
 *  ggwVProfile.test.ts against the backend source). A block missing any of them is junk (the backend `served` rule). */
export const GGW_VP_STORED_KEYS = [
  'rows', 'poc_i', 'val_i', 'vah_i', 'poc', 'val', 'vah', 'lo', 'hi', 'bars',
  'from_et', 'to_et', 'prev_session', 'prev_missing', 'px_dp', 'method',
] as const;
/** TRANSPORT — a served row: [lo, hi, volume] (== backend vprofile.ROW_LEN); an older block's row carries four numbers
 *  (== LEGACY_ROW_LEN) and is read as [lo, hi, the two parts added]. */
export const GGW_VP_ROW_LEN = 3;
export const GGW_VP_LEGACY_ROW_LEN = 4;
/** TRANSPORT — the decimals a served block may carry: 2, or si_poc.PX_DP under $1 (== backend served(); pinned by the
 *  test against backend/chart_maps/gajjala/si_poc.py). */
export const GGW_VP_PX_DPS: ReadonlyArray<number> = [2, 4];
/** TRANSPORT — the most rows a block may carry (== backend orderflow/tape.PROFILE_BUCKETS; pinned by the test against
 *  backend/orderflow/tape.py). */
export const GGW_VP_MAX_ROWS = 40;

export type GgwVpRow = { lo: number; hi: number; vol: number };
export type GgwVProfile = {
  rows: GgwVpRow[]; poc_i: number; val_i: number; vah_i: number; poc: number; val: number; vah: number;
  lo: number; hi: number; bars: number; from_et: string | null; to_et: string | null;
  prev_session: string | null; prev_missing: boolean; px_dp: number; as_of: string | null; stale: boolean; title: string;
  row_text: string | null; poc_text: string | null; off_text: { above: string | null; below: string | null };
};

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);

/** The served block, or null for junk — the backend `served()` junk list: not an object, a stored key missing, rows not
 *  a list of 1..GGW_VP_MAX_ROWS lists of GGW_VP_ROW_LEN (or, an older block, GGW_VP_LEGACY_ROW_LEN) finite numbers, a
 *  non-finite number, lo > hi in a row, a negative volume,
 *  rows DECREASING (equal neighbouring edges are allowed — non-decreasing, C7: the cents feed's 2-dp rounding
 *  duplicates edges on a tiny range), an index outside [0, rows), px_dp not in GGW_VP_PX_DPS. */
export function parseGgwVProfile(v: unknown): GgwVProfile | null {
  if (!isObj(v)) return null;
  for (const k of GGW_VP_STORED_KEYS) if (!(k in v)) return null;
  const raw = v.rows;
  if (!Array.isArray(raw) || raw.length < 1 || raw.length > GGW_VP_MAX_ROWS) return null;
  const rows: GgwVpRow[] = [];
  for (const r of raw) {
    if (!Array.isArray(r) || (r.length !== GGW_VP_ROW_LEN && r.length !== GGW_VP_LEGACY_ROW_LEN) || !r.every(fin)) return null;
    const [lo, hi, ...parts] = r as number[];
    if (lo > hi || parts.some((x) => x < 0)) return null;
    const prev = rows[rows.length - 1];
    if (prev && (lo < prev.lo || hi < prev.hi)) return null;
    rows.push({ lo, hi, vol: parts.reduce((s, x) => s + x, 0) });
  }
  const nums = ['poc_i', 'val_i', 'vah_i', 'poc', 'val', 'vah', 'lo', 'hi', 'bars', 'px_dp'] as const;
  for (const k of nums) if (!fin(v[k])) return null;
  const n = rows.length;
  const idx = (x: number) => Number.isInteger(x) && x >= 0 && x < n;
  const poc_i = v.poc_i as number; const val_i = v.val_i as number; const vah_i = v.vah_i as number;
  if (!idx(poc_i) || !idx(val_i) || !idx(vah_i)) return null;
  if ((v.lo as number) > (v.hi as number)) return null;
  const px_dp = v.px_dp as number;
  if (!GGW_VP_PX_DPS.includes(px_dp)) return null;
  const off = isObj(v.off_text) ? v.off_text : {};
  return {
    rows, poc_i, val_i, vah_i,
    poc: v.poc as number, val: v.val as number, vah: v.vah as number, lo: v.lo as number, hi: v.hi as number,
    bars: v.bars as number,
    from_et: str(v.from_et), to_et: str(v.to_et), prev_session: str(v.prev_session), prev_missing: v.prev_missing === true,
    px_dp, as_of: str(v.as_of), stale: v.stale === true, title: str(v.title) ?? '',
    row_text: str(v.row_text), poc_text: str(v.poc_text),
    off_text: { above: str(off.above), below: str(off.below) },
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
    total += fin(r.vol) ? r.vol : 0;
  }
  return total > 0 && fin(lo) && fin(hi) ? { lo, hi } : null;
}

export type GgwVpRect = {
  i: number; y: number; h: number; x: number; w: number; inVa: boolean; poc: boolean; op: number; title: string;
};
export type GgwVpGeom = {
  rects: GgwVpRect[]; maxW: number; pocY: number | null; vahY: number | null; valY: number | null;
  pocTitle: string; above: { y: number; title: string } | null; below: { y: number; title: string } | null;
};

const joinTitle = (head: string | null, tail: string) => (head ? (tail ? `${head}\n${tail}` : head) : tail);

/** A row's hover: the served row_text with its numbers filled, then the served title. */
function rowTitle(p: GgwVProfile, r: GgwVpRow): string {
  const head = p.row_text
    ? p.row_text
      .split('{lo}').join(r.lo.toFixed(p.px_dp))
      .split('{hi}').join(r.hi.toFixed(p.px_dp))
      .split('{vol}').join(shortVol(r.vol))
    : null;
  return joinTitle(head, p.title);
}

/** The share of the profile's volume off the chart on one side: '<1' when some but it rounds to 0. */
function offPct(off: number, total: number): string {
  const pct = Math.round((100 * off) / total);
  return pct === 0 ? '<1' : String(pct);
}

/** The profile on THIS chart's price scale (spec §3.5): one bar per row, anchored at the plot's RIGHT end, the
 *  longest row frac × plotW wide, every bar GGW_VP_OPACITY (× GGW_VP_OUT_VA_DIM outside the value area), each row clipped to the domain; rows wholly off the chart are summed per side into the ▲ / ▼
 *  markers (PatternChart widens its domain by ggwVpPriceRange — his pick 2026-11-29 — so there they never show); the POC line at the POC row's mid, the VAH / VAL lines at the value
 *  area's OUTER row edges (C5). null when nothing traded. */
export function ggwVpGeom(
  p: GgwVProfile, domain: Domain, H: number, padY: number, plotW: number, frac: number = GGW_VP_WIDTH_FRAC,
): GgwVpGeom | null {
  if (!p || !Array.isArray(p.rows) || !p.rows.length) return null;
  if (![domain?.lo, domain?.hi, H, padY, plotW, frac].every(fin)) return null;
  let maxTotal = 0;
  let total = 0;
  for (const r of p.rows) {
    const t = fin(r.vol) ? r.vol : 0;
    if (t > maxTotal) maxTotal = t;
    total += t;
  }
  if (!(maxTotal > 0) || !fin(total)) return null;
  const maxW = frac * plotW;
  const y = (v: number) => yFor(v, domain, H, padY);
  const rects: GgwVpRect[] = [];
  let offAbove = 0;
  let offBelow = 0;
  p.rows.forEach((r, i) => {
    const t = fin(r.vol) ? r.vol : 0;
    if (!(t > 0)) return;
    if (r.lo > domain.hi) { offAbove += t; return; }
    if (r.hi < domain.lo) { offBelow += t; return; }
    const yTop = y(Math.min(r.hi, domain.hi));
    const yBot = y(Math.max(r.lo, domain.lo));
    const h = Math.max(yBot - yTop - GGW_VP_ROW_GAP, GGW_VP_MIN_ROW_H);
    const w = (t / maxTotal) * maxW;
    const inVa = p.val_i <= i && i <= p.vah_i;
    rects.push({
      i, y: (yTop + yBot) / 2 - h / 2, h, x: plotW - w, w, inVa, poc: i === p.poc_i,
      op: GGW_VP_OPACITY * (inVa ? 1 : GGW_VP_OUT_VA_DIM), title: rowTitle(p, r),
    });
  });
  const inDom = (v: number) => fin(v) && domain.lo <= v && v <= domain.hi;
  const vahPx = p.rows[p.vah_i]?.hi;
  const valPx = p.rows[p.val_i]?.lo;
  const marker = (off: number, text: string | null, at: number) =>
    (off > 0 && text ? { y: at, title: text.split('{pct}').join(offPct(off, total)) } : null);
  return {
    rects, maxW,
    pocY: inDom(p.poc) ? y(p.poc) : null,
    vahY: vahPx != null && inDom(vahPx) ? y(vahPx) : null,
    valY: valPx != null && inDom(valPx) ? y(valPx) : null,
    pocTitle: joinTitle(p.poc_text, p.title),
    above: marker(offAbove, p.off_text?.above ?? null, padY + 7),
    below: marker(offBelow, p.off_text?.below ?? null, H - padY - 2),
  };
}
