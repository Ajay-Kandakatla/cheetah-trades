/* 🧾 newsFud — pure helpers for the FUD check view inside the 📰 News tab (2026-12-04, spec §3.4).
 *
 * Ajay 2026-12-04 03:30 ET: "Push this to our app and share the link with me on the app.. I wanna check it out the
 * new time to time on the app"
 *
 * Backend: backend/chart_maps/news_fud.py — GET /chart-maps/news/fud (the list) and /chart-maps/news/fud/{run_id}
 * (one report). Every report is one run of the News FUD check, loaded as it was written: this file types no number,
 * no threshold and no label word. Every served value is printed through nfText / nfFmtX / nfFmtPct / nfLabelText /
 * nfStrList, every markdown string through nfMd — the volume block drifts between runs (three shapes already), so a
 * served cell can be a dict, a list or a bool, and none of those may reach JSX raw (critique C3).
 *
 * Imports nothing from chartMaps.ts at runtime (chartMaps.ts imports NEWS_OWN_PARAMS from here). Not advice. */
import { NO_OWNER_ONLY, NO_SESSION_PARAM, NO_VIEW, NO_VIEW_LABEL } from './newsOvernight';

export const NEWS_VIEW_PARAM = 'view';
export const NEWS_RUN_PARAM = 'run';
export const NEWS_VIEW_FUD = 'fud';
// 🌙 2026-12-20: the Overnight view's `session` is the third own param (dropped when leaving News, chartMaps.tabSearch).
export const NEWS_OWN_PARAMS: ReadonlyArray<string> = [NEWS_VIEW_PARAM, NEWS_RUN_PARAM, NO_SESSION_PARAM];
export type NewsView = 'market' | 'fud' | 'overnight';
export const NEWS_VIEWS: ReadonlyArray<{ key: NewsView; label: string }> =
  [{ key: 'market', label: '\u{1F4F0} News' }, { key: 'fud', label: '\u{1F9FE} FUD check' },
    { key: 'overnight', label: NO_VIEW_LABEL }];
export const NF_OWNER_ONLY: boolean = true;                               // == news_fud.READERS == "owner" (HIS CALL §7.1)   [C7]
export const NF_LIST_PATH = '/chart-maps/news/fud';
export const NF_FOLD_KEY = 'news_fud';                                    // localStorage gg-fold:news_fud
export type NfTone = 'fud' | 'mixed' | 'real' | 'neutral';
export const NF_LABEL_TONE: Readonly<Record<string, NfTone>> =
  { FUD: 'fud', MOSTLY_FUD: 'fud', MIXED: 'mixed', MOSTLY_REAL: 'real', REAL: 'real' };
// Keys == the private desk page's columns (news_desk.html:300-304). The words are NOT its words: a report is read on
// later days, so the run's own day is "Report day" and the three prior-day windows say so (critique C4).
export const NF_VOL_COLS: ReadonlyArray<readonly [string, string]> = [
  ['symbol', 'Symbol'], ['group', 'Group'], ['prev_chg_pct', 'Prior day %'], ['prev_rvol', 'Prior day ×'],
  ['prev_last_hour_x', 'Prior day last hour ×'], ['prev_ah_x', 'Prior day after hours ×'],
  ['today_pm_x', 'Report day premarket ×'], ['today_so_far_x', 'Report day so far ×'],
  ['today_chg_pct', 'Report day %'], ['word', 'Word']];
export const NF_VOL_NO_STAMP = 'Volume as-of: not recorded as a field in this run.';      // [C4]
export const NF_UNAVAILABLE = 'Not available.';

/** The NF_VOL_COLS keys printed as a percent (nfFmtPct) and as a multiple of the average (nfFmtX). The rest are words. */
export const NF_VOL_PCT_KEYS: ReadonlyArray<string> = ['prev_chg_pct', 'today_chg_pct'];
export const NF_VOL_X_KEYS: ReadonlyArray<string> =
  ['prev_rvol', 'prev_last_hour_x', 'prev_ah_x', 'today_pm_x', 'today_so_far_x'];

// ── served shapes: EVERY field optional / nullable, every volume cell unknown (the block drifts between runs) ──

export type NfListRow = {
  run_id?: string | null;
  date?: string | null;
  title?: string | null;
  label_counts?: Record<string, number> | null;
  n_claims?: number | null;
  written_at_iso?: string | null;
  written_at_label?: string | null;
  ingested_at_iso?: string | null;
  ingested_at_label?: string | null;
};

export type NfList = {
  ok?: boolean | null;
  reason?: string | null;
  reports?: NfListRow[] | null;
  count?: number | null;
  note?: string | null;
  measured?: boolean | null;
  generated_at_iso?: string | null;
};

export type NfExposed = { symbol?: unknown; direction?: unknown; mechanism?: unknown };

export type NfClaim = {
  id?: unknown;
  order?: unknown;
  title?: unknown;
  label?: unknown;
  verdict?: unknown;
  md?: unknown;
  exposed?: NfExposed[] | unknown;
  cut?: unknown;
};

export type NfVolume = {
  asof?: unknown;
  last_bar_cutoff?: unknown;
  base_days?: unknown;
  prior3_days?: unknown;
  rows?: Array<Record<string, unknown>> | unknown;
  intro_md?: unknown;
  legend_md?: unknown;
  groups_md?: unknown;
  per_stock_md?: unknown;
};

export type NfDay = {
  preamble_md?: unknown;
  answer_md?: unknown;
  mstr_md?: unknown;
  dropped_md?: unknown;
  caveats_md?: unknown;
  volume?: NfVolume | unknown;
  report_file?: unknown;
  gg?: unknown;
};

export type NfReport = {
  run_id?: unknown;
  schema?: unknown;
  date?: unknown;
  title?: unknown;
  label_counts?: unknown;
  n_claims?: unknown;
  bytes?: unknown;
  written_at_iso?: unknown;
  written_at_label?: unknown;
  written_at_source?: unknown;
  created_at_label?: unknown;
  ingested_at_iso?: unknown;
  ingested_at_label?: unknown;
  measured?: unknown;
  day?: NfDay | unknown;
  claims?: NfClaim[] | unknown;
};

// ── small guards ──

const isObj = (v: unknown): v is Record<string, unknown> =>
  typeof v === 'object' && v !== null && !Array.isArray(v);
const isFiniteNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const isServedText = (v: unknown): v is string => typeof v === 'string' && v.trim() !== '';

/** A plain object's own fields, or {} for anything else (a list, a string, null…). */
export function nfObj(v: unknown): Record<string, unknown> {
  return isObj(v) ? v : {};
}

// ── the address ──

/** trim + lowercase === 'fud' → 'fud'; === 'overnight' → 'overnight'; anything else (🚩's `timeline` included) →
 *  'market'. */
export function parseNewsView(raw: string | null | undefined): NewsView {
  const v = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  if (v === NEWS_VIEW_FUD) return 'fud';
  if (v === NO_VIEW) return 'overnight';
  return 'market';
}

/** fud: set `view`, delete `session`; overnight: set `view`, delete `run`; market: delete `view`, `run` AND
 *  `session`. Never mutates `prev` (React Router's live object). */
export function newsViewParams(prev: URLSearchParams, v: NewsView): URLSearchParams {
  const next = new URLSearchParams(prev);
  if (v === 'fud') {
    next.set(NEWS_VIEW_PARAM, NEWS_VIEW_FUD);
    next.delete(NO_SESSION_PARAM);
  } else if (v === 'overnight') {
    next.set(NEWS_VIEW_PARAM, NO_VIEW);
    next.delete(NEWS_RUN_PARAM);
  } else {
    next.delete(NEWS_VIEW_PARAM);
    next.delete(NEWS_RUN_PARAM);
    next.delete(NO_SESSION_PARAM);
  }
  return next;
}

/** The view chips to draw. market always; fud when `!NF_OWNER_ONLY || isOwner || view === 'fud'`; overnight when
 *  `!NO_OWNER_ONLY || isOwner || view === 'overnight'`. Only market left → [] (no chip row). The server is the gate
 *  (stealth 404); this only hides a chip. */
export function newsViewsShown(view: NewsView, isOwner: boolean): ReadonlyArray<{ key: NewsView; label: string }> {
  const shown = NEWS_VIEWS.filter((v) => v.key === 'market'
    || (v.key === 'fud' && (!NF_OWNER_ONLY || isOwner || view === 'fud'))
    || (v.key === 'overnight' && (!NO_OWNER_ONLY || isOwner || view === 'overnight')));
  return shown.length > 1 ? shown : [];
}

/** The newest report → no `run` (the link stays "always the newest"); any other → `run=<id>`. Never mutates `prev`. */
export function newsRunParams(prev: URLSearchParams, runId: string, newestId: string | null): URLSearchParams {
  const next = new URLSearchParams(prev);
  if (runId === newestId) next.delete(NEWS_RUN_PARAM);
  else next.set(NEWS_RUN_PARAM, runId);
  return next;
}

/** The served rows that carry a run id, in SERVED order (the server sorts; this never re-sorts). */
export function nfRows(rows: unknown): NfListRow[] {
  if (!Array.isArray(rows)) return [];
  return rows.filter((r): r is NfListRow => isObj(r) && isServedText(r.run_id));
}

/** `param` found in the served rows → it; else the newest (rows[0]) with `missing` true when a param was given;
 *  no rows → null. A run id is only ever one the server listed. */
export function nfPickRun(rows: NfListRow[] | null | undefined, param: string | null):
  { runId: string | null; missing: boolean } {
  const kept = nfRows(rows);
  if (!kept.length) return { runId: null, missing: false };
  const given = typeof param === 'string' && param !== '';
  if (given && kept.some((r) => r.run_id === param)) return { runId: param, missing: false };
  return { runId: kept[0].run_id as string, missing: given };
}

// ── printing ──

/** A non-blank string → it; a finite number → String(v); ANYTHING else → '—'.   [C3] */
export function nfText(v: unknown): string {
  if (isServedText(v)) return v;
  if (isFiniteNum(v)) return String(v);
  return '—';
}

/** A string → it; anything else → '' (MarkdownLite gets a string, always).   [C3] */
export function nfMd(v: unknown): string {
  return typeof v === 'string' ? v : '';
}

/** An array → its string members; anything else → [].   [C3] */
export function nfStrList(v: unknown): string[] {
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
}

/** The tone of a served label — the EXACT key after trim; anything else → 'neutral'. */
export function nfLabelTone(label: unknown): NfTone {
  if (typeof label !== 'string') return 'neutral';
  const k = label.trim();
  return Object.prototype.hasOwnProperty.call(NF_LABEL_TONE, k) ? NF_LABEL_TONE[k] : 'neutral';
}

/** '_' → ' '; null / '' / non-string → 'UNLABELLED' (== news_fud.UNLABELLED). */
export function nfLabelText(label: unknown): string {
  if (!isServedText(label)) return 'UNLABELLED';
  return label.replace(/_/g, ' ');
}

/** The FIRST word of a served direction, case-insensitive: "hit (small, indirect)" → hit, "lifted (weak link)" →
 *  lifted; "named only", "hitherto", anything else → other.   [P1] */
export function nfDirKind(direction: unknown): 'hit' | 'lifted' | 'other' {
  if (typeof direction !== 'string') return 'other';
  if (/^\s*hit\b/i.test(direction)) return 'hit';
  if (/^\s*lifted\b/i.test(direction)) return 'lifted';
  return 'other';
}

/** hit → '▼', lifted → '▲', other → ''. */
export function nfDirGlyph(direction: unknown): string {
  const k = nfDirKind(direction);
  return k === 'hit' ? '▼' : k === 'lifted' ? '▲' : '';
}

const objRows = (rows: unknown): Record<string, unknown>[] =>
  (Array.isArray(rows) ? rows.filter(isObj) : []);

const printable = (v: unknown): boolean => typeof v === 'string' || isFiniteNum(v);

/** The NF_VOL_COLS entries with at least one PRINTABLE value (a string or a finite number), in that order. */
export function nfVolCols(rows: unknown): ReadonlyArray<readonly [string, string]> {
  const rs = objRows(rows);
  if (!rs.length) return [];
  return NF_VOL_COLS.filter(([k]) => rs.some((r) => printable(r[k])));
}

/** The distinct non-blank STRING `group` values, sorted. */
export function nfVolGroups(rows: unknown): string[] {
  const out = new Set<string>();
  for (const r of objRows(rows)) if (isServedText(r.group)) out.add(r.group);
  return [...out].sort();
}

/** Cells under an NF_VOL_COLS key that are not null / undefined and not a string / finite number.   [C3] */
export function nfOddCells(rows: unknown): number {
  let n = 0;
  for (const r of objRows(rows)) {
    for (const [k] of NF_VOL_COLS) {
      const v = r[k];
      if (v === null || v === undefined) continue;
      if (!printable(v)) n += 1;
    }
  }
  return n;
}

/** A finite number → '1.23×'; else '—'. */
export function nfFmtX(v: unknown): string {
  return isFiniteNum(v) ? `${v.toFixed(2)}×` : '—';
}

/** A finite number → '+1.23%' / '-1.23%'; else '—'. */
export function nfFmtPct(v: unknown): string {
  if (!isFiniteNum(v)) return '—';
  return `${v > 0 ? '+' : ''}${v.toFixed(2)}%`;
}

/** One volume cell: a % column → nfFmtPct, a × column → nfFmtX (when the cell is a number), everything else nfText. */
export function nfVolCell(key: string, v: unknown): string {
  if (isFiniteNum(v)) {
    if (NF_VOL_PCT_KEYS.includes(key)) return nfFmtPct(v);
    if (NF_VOL_X_KEYS.includes(key)) return nfFmtX(v);
  }
  return nfText(v);
}

/** 'up' / 'down' for a finite % cell (the sign), '' for anything else — volume itself is never toned. */
export function nfPctTone(v: unknown): 'up' | 'down' | '' {
  if (!isFiniteNum(v) || v === 0) return '';
  return v > 0 ? 'up' : 'down';
}

/** The served volume stamp, parts joined by ' · ': `run clock {asof}`, `last bar {last_bar_cutoff} ET`,
 *  `average over {n} sessions {first} … {last}`, `prior three {a}, {b}, {c}`. null when neither `asof` nor
 *  `last_bar_cutoff` is a string (the view then prints NF_VOL_NO_STAMP).   [C4] */
export function nfVolStamp(volume: unknown): string | null {
  const v = nfObj(volume);
  const asof = isServedText(v.asof) ? v.asof : null;
  const cut = isServedText(v.last_bar_cutoff) ? v.last_bar_cutoff : null;
  if (asof === null && cut === null) return null;
  const parts: string[] = [];
  if (asof !== null) parts.push(`run clock ${asof}`);
  if (cut !== null) parts.push(`last bar ${cut} ET`);
  const base = nfStrList(v.base_days);
  if (base.length) {
    parts.push(base.length > 1
      ? `average over ${base.length} sessions ${base[0]} … ${base[base.length - 1]}`
      : `average over ${base.length} sessions ${base[0]}`);
  }
  const prior = nfStrList(v.prior3_days);
  if (prior.length) parts.push(`prior three ${prior.join(', ')}`);
  return parts.join(' · ');
}

/** The report's as-of line, served STRING parts only, joined by ' · ': `{date}`, `written {written_at_label}`,
 *  `volume to {last_bar_cutoff} ET`, `loaded {ingested_at_label}`.   [C4] */
export function nfAsofLine(report: unknown): string {
  const r = nfObj(report);
  const vol = nfObj(nfObj(r.day).volume);
  const parts: string[] = [];
  if (isServedText(r.date)) parts.push(r.date);
  if (isServedText(r.written_at_label)) parts.push(`written ${r.written_at_label}`);
  if (isServedText(vol.last_bar_cutoff)) parts.push(`volume to ${vol.last_bar_cutoff} ET`);
  if (isServedText(r.ingested_at_label)) parts.push(`loaded ${r.ingested_at_label}`);
  return parts.join(' · ');
}
