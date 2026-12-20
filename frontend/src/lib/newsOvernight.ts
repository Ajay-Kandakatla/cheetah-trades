/* 🌙 newsOvernight — pure helpers for the Overnight news view inside the 📰 News tab (2026-12-20, spec §3.5).
 *
 * Ajay 2026-12-20: "I need you to look in to Alejandro lopez lira research he is a Finance Phd from Floria and writted
 * new around over night new and reaction.. I need you to tell me bullish and bearish news related workflow on how other
 * are using it and create a tab for me or add it to the existing news tab and share me the link"
 *
 * Backend: backend/chart_maps/news_overnight.py — GET /chart-maps/news/overnight[?session=YYYY-MM-DD], owner only
 * (stealth 404). Each overnight single-ticker headline is labelled YES / NO / UNKNOWN by the local model with the
 * Lopez-Lira & Tang prompt; the SERVER computes the score, the order, the reaction and every line. This file types no
 * number, no threshold and no order: every served value reaches JSX through a no* helper, so an object, a list or a
 * boolean never renders raw. UNMEASURED, display only. Not advice.
 *
 * Imports nothing from newsFud.ts or chartMaps.ts (newsFud.ts imports the view key from here). */

export const NO_VIEW = 'overnight';
export const NO_VIEW_LABEL = '\u{1F319} Overnight news';                  // H17
export const NO_OWNER_ONLY: boolean = true;                             // == news_overnight_core.READERS == "owner" (H15)
export const NO_PATH = '/chart-maps/news/overnight';
export const NO_SESSION_PARAM = 'session';
export const NO_FOLD_KEY = 'news_overnight';                            // localStorage gg-fold:news_overnight
export const NO_BADGE_UNMEASURED = 'UNMEASURED';
export const NO_UNAVAILABLE = 'Not available.';
export const NO_COL_BULL = '\u{1F7E2} Bullish';
export const NO_COL_BEAR = '\u{1F534} Bearish';
export const NO_STATE_WORDS: Readonly<Record<string, string>> = { pending: 'pending', no_bars: 'no bars' };

/** The left-out steps printed by noFilterLine, in the chain's order (served keys → words). Opinion pieces first
 *  (2026-12-20, news-cron spec §3.9: "Drop the Motley Fool and other opinion pieces from labelling"). */
const NO_FILTER_PARTS: ReadonlyArray<readonly [string, string]> = [
  ['opinion', 'opinion pieces'],
  ['solicitation', 'law-firm notices'],
  ['mover', 'price-move recaps'],
  ['not_attributed', 'not naming the company'],
  ['dup', 'repeats'],
];

/** The StockTwits-linked chain's left-out steps printed by noLinkLine, in chain order (served keys → words). */
const NO_LINK_PARTS: ReadonlyArray<readonly [string, string]> = [
  ['link_stale', 'older than the window'],
  ['link_opinion', 'opinion pieces'],
  ['link_solicitation', 'law-firm notices'],
  ['link_mover', 'price-move recaps'],
  ['link_multi_ticker', 'about several tickers'],
  ['link_not_attributed', 'not naming the company'],
  ['link_dup', 'repeats'],
  ['link_held', 'held until the news feed loads'],
  ['link_listed', 'listed without a label'],
];

/** The mark printed after the publisher of a headline that came through a StockTwits post's link. */
export const NO_FEED_MARK = 'via StockTwits link';
const NO_FEED_ST = 'stocktwits';                                        // == news_overnight_core.NO_FEED_ST

// ── served shapes: EVERY field optional and unknown ──

export type NoHeadline = {
  published_iso?: unknown;
  publisher?: unknown;
  title?: unknown;
  url?: unknown;
  label?: unknown;
  feed?: unknown;
};

/** One served row of the unlabelled list (opinion pages, listed outlets): never carries a label. */
export type NoPlain = {
  symbol?: unknown;
  published_iso?: unknown;
  publisher?: unknown;
  title?: unknown;
  url?: unknown;
  why?: unknown;
  why_label?: unknown;
  feed?: unknown;
};

export type NoRow = {
  symbol?: unknown;
  name?: unknown;
  score?: unknown;
  n?: unknown;
  gap_pct?: unknown;
  oc_pct?: unknown;
  reaction_state?: unknown;
  headlines?: unknown;
};

export type NoVerdict = {
  verdict?: unknown;
  badge?: unknown;
  line?: unknown;
  as_of_session?: unknown;
  written_at_iso?: unknown;
  look_sessions?: unknown;
  n_sessions?: unknown;
  n_long?: unknown;
  n_short?: unknown;
  ci_lo_pct?: unknown;
  ci_hi_pct?: unknown;
  placebo_p?: unknown;
};

export type NoInfo = {
  lines?: unknown;
  prompt?: unknown;
  citation_label?: unknown;
  citation_url?: unknown;
};

export type NoPayload = {
  ok?: unknown;
  reason?: unknown;
  session?: unknown;
  is_current?: unknown;
  prev_session?: unknown;
  next_session?: unknown;
  window_start_iso?: unknown;
  window_end_iso?: unknown;
  window_label?: unknown;
  window_open?: unknown;
  generated_at_iso?: unknown;
  as_of_scored_iso?: unknown;
  bullish?: unknown;
  bearish?: unknown;
  no_read_count?: unknown;
  refused_count?: unknown;
  scored?: unknown;
  unscored?: unknown;
  filter_counts?: unknown;
  refreshing?: unknown;
  state_line?: unknown;
  last_run?: unknown;
  provider?: unknown;
  model?: unknown;
  prompt_version?: unknown;
  cutoff_unknown?: unknown;
  kill_switch?: unknown;
  verdict?: unknown;
  badge?: unknown;
  measured?: unknown;
  note?: unknown;
  info?: unknown;
  link_counts?: unknown;
  excluded_count?: unknown;
  excluded_line?: unknown;
  unlabelled?: unknown;
  unlabelled_count?: unknown;
  unlabelled_note?: unknown;
  feed_labels?: unknown;
};

// ── small guards ──

const isObj = (v: unknown): v is Record<string, unknown> =>
  typeof v === 'object' && v !== null && !Array.isArray(v);
const isFiniteNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const MINUS = '\u2212';

/** A plain object's own fields, or {} for anything else (a list, a string, null…). */
export function noObj(v: unknown): Record<string, unknown> {
  return isObj(v) ? v : {};
}

/** A non-empty string (as served) or a finite number → its text; anything else (null, NaN, {}, [], true) → ''. */
export function noText(v: unknown): string {
  if (typeof v === 'string') return v.trim() !== '' ? v : '';
  if (isFiniteNum(v)) return String(v);
  return '';
}

/** A finite non-negative integer → it; anything else (a numeric string included) → 0. */
export function noCount(v: unknown): number {
  return isFiniteNum(v) && Number.isInteger(v) && v >= 0 ? v : 0;
}

/** The plain objects of a served array, in SERVED order (never re-sorted); not an array → []. */
export function noRows(v: unknown): NoRow[] {
  return Array.isArray(v) ? v.filter((r): r is NoRow => isObj(r)) : [];
}

/** The plain objects of a row's served headlines, in served order; not an array → []. */
export function noHeadlines(v: unknown): NoHeadline[] {
  return Array.isArray(v) ? v.filter((h): h is NoHeadline => isObj(h)) : [];
}

function signed(v: unknown, suffix: string): string {
  if (!isFiniteNum(v)) return '';
  const abs = Math.abs(v).toFixed(2);
  if (Number(abs) === 0) return `0.00${suffix}`;
  return `${v > 0 ? '+' : MINUS}${abs}${suffix}`;
}

/** '+1.00' / '−0.50' / '0.00'; not a finite number → ''. */
export function noFmtScore(v: unknown): string {
  return signed(v, '');
}

/** '+1.27%' / '−0.40%' / '0.00%'; null, NaN, a string, anything not a finite number → ''. */
export function noFmtPct(v: unknown): string {
  return signed(v, '%');
}

/** A final row → its two served percents; any other row → both cells = the served state's word (unknown → pending). */
export function noReaction(row: NoRow): { gap: string; oc: string; final: boolean } {
  const r = noObj(row);
  const state = r.reaction_state;
  if (state === 'final') return { gap: noFmtPct(r.gap_pct), oc: noFmtPct(r.oc_pct), final: true };
  const word = typeof state === 'string' && Object.prototype.hasOwnProperty.call(NO_STATE_WORDS, state)
    ? NO_STATE_WORDS[state] : NO_STATE_WORDS.pending;
  return { gap: word, oc: word, final: false };
}

const ET_FMT = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', weekday: 'short', hour: 'numeric', minute: '2-digit', hour12: true,
});

/** An ISO time → 'Fri 4:05 PM ET' (America/New_York); not an ISO string, or unparseable → ''. */
export function noEtTime(iso: unknown): string {
  if (typeof iso !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(iso.trim())) return '';
  const t = Date.parse(iso.trim());
  if (!Number.isFinite(t)) return '';
  const parts = ET_FMT.formatToParts(new Date(t));
  const get = (k: string) => parts.find((p) => p.type === k)?.value ?? '';
  const wd = get('weekday');
  const hh = get('hour');
  const mm = get('minute');
  const ap = get('dayPeriod').toUpperCase();
  if (!wd || !hh || !mm || !ap) return '';
  return `${wd} ${hh}:${mm} ${ap} ET`;
}

/** http(s) only; anything else (javascript:, data:, relative, not a string) → null. */
export function noSafeUrl(v: unknown): string | null {
  if (typeof v !== 'string') return null;
  const s = v.trim();
  if (!/^https?:\/\//i.test(s)) return null;
  try {
    const u = new URL(s);
    return u.protocol === 'http:' || u.protocol === 'https:' ? s : null;
  } catch {
    return null;
  }
}

/** The served badge, else UNMEASURED. */
export function noBadge(p: NoPayload | null): string {
  const b = noText(noObj(p).badge);
  return b !== '' ? b : NO_BADGE_UNMEASURED;
}

/** The served label word → its tone; anything but YES / NO → 'unknown'. */
export function noLabelTone(v: unknown): 'yes' | 'no' | 'unknown' {
  if (typeof v !== 'string') return 'unknown';
  const w = v.trim().toUpperCase();
  return w === 'YES' ? 'yes' : w === 'NO' ? 'no' : 'unknown';
}

/** 'Left out: law-firm notices 12 · price-move recaps 5 · not naming the company 28 · repeats 1' — a zero part is
 *  skipped; nothing left, or not an object → ''. */
export function noFilterLine(v: unknown): string {
  if (!isObj(v)) return '';
  const parts = NO_FILTER_PARTS
    .map(([k, word]) => [word, noCount(v[k])] as const)
    .filter(([, n]) => n > 0)
    .map(([word, n]) => `${word} ${n}`);
  return parts.length ? `Left out: ${parts.join(' · ')}` : '';
}

/** 'StockTwits-linked: 4 kept of 20 linked articles · opinion pieces 3 · listed without a label 5' — the zero parts
 *  are skipped; not an object, or no positive link_fetched (null, a list, 0) → ''. */
export function noLinkLine(v: unknown): string {
  if (!isObj(v)) return '';
  const fetched = noCount(v.link_fetched);
  if (fetched <= 0) return '';
  const parts = NO_LINK_PARTS
    .map(([k, word]) => [word, noCount(v[k])] as const)
    .filter(([, n]) => n > 0)
    .map(([word, n]) => `${word} ${n}`);
  return [`StockTwits-linked: ${noCount(v.link_eligible)} kept of ${fetched} linked articles`, ...parts].join(' · ');
}

/** The served feed of a headline → NO_FEED_MARK for 'stocktwits'; anything else (missing, 'massive', an object) → ''. */
export function noFeedMark(feed: unknown): string {
  return feed === NO_FEED_ST ? NO_FEED_MARK : '';
}

/** The plain objects of the served unlabelled list, in SERVED order; not a list → []. */
export function noUnlabelled(v: unknown): NoPlain[] {
  return Array.isArray(v) ? v.filter((r): r is NoPlain => isObj(r)) : [];
}

/** A session → `session=<it>`; null / blank → no `session`. Never mutates `prev` (React Router's live object). */
export function noSessionParams(prev: URLSearchParams, session: string | null): URLSearchParams {
  const next = new URLSearchParams(prev);
  if (typeof session === 'string' && session.trim() !== '') next.set(NO_SESSION_PARAM, session.trim());
  else next.delete(NO_SESSION_PARAM);
  return next;
}
