/* 👀 Common Watch: the page's types, its one parser and the clock rule (2026-12-26, common_watch build contract §2, §6).
 *
 * Ajay (relayed 2026-12-26 12:04 CT): "get the repurposed Gajjala's Watch / Common Watch deployed for him to review" ·
 * "at most one qualified daily top pick per source, and max five cards per strategy, grouped by Intraday vs Swing" ·
 * "Never promote prior-session triggered/stopped cards ... into confirmed A+" · "Do not count no_data as no signal."
 *
 * GET /chart-maps/common-watch serves everything the page prints. This file only checks the shape, reads the clock and
 * fails closed: a row it cannot read is dropped, and a confirmed row whose time has passed is no longer confirmed.
 * Pure but for the two things this browser remembers (`cw.view`, `cw.open`). Display only: nothing here writes, sends or
 * trades. */
import { CARD_LIVE_MS } from './cardLive';

export const CW_PATH = '/chart-maps/common-watch';
/** The page asks charts from its own chart route only (the other kinds go through their own components). */
export const CW_CHART_PREFIX = `${CW_PATH}/chart/`;
export const CW_HOME = '/chart-maps?tab=gajjala_watch';
/** The page's visible name (Ajay 2026-12-26: "rename … to 'Watch List' (not the separate personal /watchlist)"), == backend
 *  CC.TITLE, the tab's label and the ⌘K row (contracts). */
export const CW_TITLE = '👀 Watch List';
/** `?view=gg` = the old Watch board. */
export const CW_VIEW_PARAM = 'view';
export const CW_VIEW_GG = 'gg';
/** `?cw=swing` = the Swing subview (2026-12-26 layout L1). Absent or unknown = the first one, Intraday. Never stored: opening
 *  the page always starts on Intraday. */
export const CW_SUB_PARAM = 'cw';
/** `view` and `focus` pick the board at this route and mean something else on other tabs (🏁's toggle, a growth name), and
 *  `cw` means nothing there: dropped crossing into or out of the Watch (chartMaps.tabSearch), or coming back would open the
 *  old board, or Swing, again. */
export const CW_OWN_PARAMS: ReadonlyArray<string> = [CW_VIEW_PARAM, 'focus', CW_SUB_PARAM];
/** An answer slower than one card poll is no answer. */
export const CW_TIMEOUT_MS = CARD_LIVE_MS;
/** His ask: "max five cards per strategy" (== backend CC.CARDS_MAX). */
export const CW_CARDS_MAX = 5;
/** The two keys this page keeps: Cards or Rows, and the sections he opened or closed himself. */
export const CW_VIEW_KEY = 'cw.view';
export const CW_OPEN_KEY = 'cw.open';

export type CwState = 'confirmed' | 'armed' | 'observed' | 'watching' | 'missed' | 'invalidated';
export type CwStatus = 'live' | 'last_session' | 'stale' | 'no_data' | 'building' | 'not_running' | 'error';
const STATES: ReadonlyArray<string> = ['confirmed', 'armed', 'observed', 'watching', 'missed', 'invalidated'];
/** The closed set of status words. Each is its own word: "no data" is never "no setup". */
export const CW_STATUS_WORDS: Record<CwStatus, string> = {
  live: 'live', last_session: 'last session', stale: 'stale', no_data: 'no data', building: 'still building',
  not_running: 'not running', error: 'error',
};
/** Only a source that was really read may say "No qualified setup". */
export const cwWasRead = (s: CwStatus): boolean => s === 'live' || s === 'last_session';

export const CW_WORDS = {
  loading: 'Loading…', none: 'No qualified setup', passed: 'the window passed', failedPoll: 'last refresh failed',
  listOnly: 'List only', back: 'Back to 👀 Watch List', blurb: 'Every strategy in one place: Intraday, Swing and Long Term.', cards: 'Cards', rows: 'Rows', missedLabel: 'missed: the window passed',
  chartLoading: 'Loading the chart…', chartFailed: 'This chart could not be read', chartNone: 'No chart for this row',
  about: 'What the words mean', chartWords: 'Chart notes', topPick: 'top pick', subviews: 'Intraday, Swing or Long Term',
} as const;

export type CwChartRef = { kind: string; url: string; frame: string; frame_label: string; params: Record<string, unknown> };
export type CwEvidence = { key: string; label: string; ok: boolean | null; value: string | null };
export type CwRow = {
  setup_key: string; symbol: string; side: 'long' | 'short'; playbook: 'day' | 'swing' | 'long_term'; setup_words: string | null;
  state: CwState; state_label: string; fold: string | null; fresh_until: string | null; as_of: string | null; is_top: boolean;
  trigger: number | null; trigger_word: string; stop: number | null; stop_word: string; risk_pct: number | null;
  zone: { lo: number; hi: number; rule: string | null } | null;
  exit_text: string | null; plan_note: string | null; evidence: CwEvidence[]; met: number | null; checks: number | null;
  missing: string[]; why_not: string[]; unknown: string[]; deal_text: string | null; deal_status: string | null;
  also: string[]; also_setups: string[]; chart: CwChartRef | null;
};
export type CwFold = { key: string; title: string; total: number; rows: CwRow[] };
export type CwHistoryRow = {
  symbol: string; side: 'long' | 'short'; setup_words: string | null; label: string; trigger: number | null; stop: number | null;
  at: string | null;
};
export type CwHistory = { title: string; total: number; rows: CwHistoryRow[] };
export type CwLink = { label: string; to: string };
export type CwSource = {
  key: string; name: string; playbook: 'day' | 'swing' | 'long_term'; status: CwStatus; status_text: string | null; trade_date: string | null;
  read_at: string | null; coverage: string | null; tab: CwLink | null;
  top: { can_hold: boolean; setup_key: string | null; reason: string | null };
  /** Rows only the market blocks: drawn as watch-only cards when nothing is ready (Ajay 2026-12-26). 0 = none drawn. */
  blocked_total: number;
  list_total: number; cards: CwRow[]; empty_text: string | null; folds: CwFold[]; history: CwHistory | null; notes: string[];
};
export type CwBlock = { key: string; title: string; sources: CwSource[] };
export type CwData = {
  title: string; server_ms: number; snapshot_id: string | null;
  head: { trade_date: string | null; next_session: string | null; session: string | null };
  honesty: string | null; order_note: string | null; poll_ms: number; gg_watch: CwLink | null; blocks: CwBlock[];
};

const isObj = (v: unknown): v is Record<string, any> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string' && !!x.trim()) : []);
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const got = <T,>(v: T | null): v is T => v != null;
const side = (v: unknown): 'long' | 'short' => (v === 'short' ? 'short' : 'long');
const book = (v: unknown): 'day' | 'swing' | 'long_term' => (v === 'swing' || v === 'long_term' ? v : 'day');
/** A path inside this app, or null. */
const path = (v: unknown): string | null => { const s = str(v); return s && s.startsWith('/') && !s.startsWith('//') ? s : null; };

function parseLink(v: unknown): CwLink | null {
  if (!isObj(v)) return null;
  const to = path(v.to), label = str(v.label);
  return to && label ? { to, label } : null;
}

function parseChart(v: unknown): CwChartRef | null {
  if (!isObj(v)) return null;
  const kind = str(v.kind), url = path(v.url);
  if (!kind || !url) return null;
  return { kind, url, frame: str(v.frame) ?? '', frame_label: str(v.frame_label) ?? '', params: isObj(v.params) ? v.params : {} };
}

export const cwArrow = (s: 'long' | 'short'): string => (s === 'short' ? '↓' : '↑');

/** "also" badges: a served string as it is, or `{name | strategy | source, setup_words, side}`. */
function parseAlso(v: unknown): string[] {
  return list(v).map((x) => {
    if (typeof x === 'string') return str(x);
    if (!isObj(x)) return null;
    const word = str(x.name) ?? str(x.setup_words) ?? str(x.strategy) ?? str(x.source) ?? str(x.setup);
    return word ? `${word} ${cwArrow(side(x.side))}` : null;
  }).filter(got);
}

/** "A+" in a served word. */
export const hasAplus = (s: string): boolean => /A\+/.test(s);

/** A row's printed state. Only a confirmed row may carry "A+": on any other row the plain state word is printed. */
function labelOf(state: CwState, raw: unknown): string {
  const s = str(raw) ?? state;
  return state !== 'confirmed' && hasAplus(s) ? state : s;
}

function parseRow(v: unknown, playbook: 'day' | 'swing' | 'long_term', i: number): CwRow | null {
  if (!isObj(v)) return null;
  const symbol = str(v.symbol);
  if (!symbol || typeof v.state !== 'string' || !STATES.includes(v.state)) return null;
  const state = v.state as CwState;
  const z = isObj(v.zone) ? v.zone : null;
  const lo = num(z?.lo), hi = num(z?.hi);
  const deal = isObj(v.deal) ? v.deal : null;
  return {
    setup_key: str(v.setup_key) ?? `${symbol}|${str(v.setup_words) ?? ''}|${side(v.side)}|${i}`, symbol, side: side(v.side),
    playbook: str(v.playbook) ? book(v.playbook) : playbook, setup_words: str(v.setup_words), state,
    state_label: labelOf(state, v.state_label), fold: str(v.fold), fresh_until: str(v.fresh_until), as_of: str(v.as_of),
    is_top: v.is_top === true, trigger: num(v.trigger), trigger_word: str(v.trigger_word) ?? 'trigger', stop: num(v.stop),
    stop_word: str(v.stop_word) ?? 'stop', risk_pct: num(v.risk_pct),
    zone: lo != null && hi != null ? { lo, hi, rule: str(z?.rule) } : null,
    exit_text: str(v.exit_text), plan_note: str(v.plan_note),
    evidence: list(v.evidence).filter(isObj).filter((e) => str(e.label)).map((e, n) => ({
      key: str(e.key) ?? String(n), label: e.label as string, ok: typeof e.ok === 'boolean' ? e.ok : null,
      value: str(e.value) ?? (num(e.value) != null ? String(e.value) : null),
    })),
    met: num(v.met), checks: num(v.checks), missing: strs(v.missing), why_not: strs(v.why_not), unknown: strs(v.unknown),
    deal_text: str(deal?.text), deal_status: str(deal?.status), also: parseAlso(v.also), also_setups: parseAlso(v.also_setups),
    chart: parseChart(v.chart),
  };
}

function parseHistory(v: unknown): CwHistory | null {
  if (!isObj(v) || !str(v.title)) return null;
  const rows = list(v.rows).filter(isObj).filter((r) => str(r.symbol)).map((r) => {
    const raw = str(r.state_label) ?? 'session ended';
    return {
      symbol: r.symbol as string, side: side(r.side), setup_words: str(r.setup_words), label: hasAplus(raw) ? 'session ended' : raw,
      trigger: num(r.trigger), stop: num(r.stop), at: str(r.at),
    };
  });
  return { title: v.title as string, total: num(v.total) ?? rows.length, rows };
}

function parseSource(v: unknown): CwSource | null {
  if (!isObj(v)) return null;
  const key = str(v.key), name = str(v.name);
  if (!key || !name) return null;
  const pb = book(v.playbook);
  const rows = (xs: unknown) => list(xs).map((r, i) => parseRow(r, pb, i)).filter(got);
  const top = isObj(v.top) ? v.top : {};
  const all = rows(v.cards);
  const blocked_total = all.length ? Math.max(num(v.blocked_total) ?? 0, 0) : 0;
  return {
    key, name, playbook: pb,
    status: typeof v.status === 'string' && v.status in CW_STATUS_WORDS ? (v.status as CwStatus) : 'error',
    status_text: str(v.status_text), trade_date: str(v.trade_date), read_at: str(v.read_at),
    coverage: isObj(v.coverage) ? str(v.coverage.text) : null, tab: parseLink(v.tab),
    top: { can_hold: top.can_hold === true, setup_key: str(top.setup_key), reason: str(top.reason) },
    blocked_total, list_total: blocked_total ? num(v.list_total) ?? 0 : Math.max(num(v.list_total) ?? 0, all.length), cards: all.slice(0, CW_CARDS_MAX), empty_text: str(v.empty_text),
    folds: list(v.folds).filter(isObj).filter((f) => str(f.key) && str(f.title)).map((f) => {
      const rs = rows(f.rows);
      return { key: f.key as string, title: f.title as string, total: num(f.total) ?? rs.length, rows: rs };
    }).filter((f) => f.total > 0),
    history: parseHistory(v.history), notes: strs(v.notes),
  };
}

/** The served answer when Common Watch is on and readable; null for everything else (off, owner only, junk). */
export function parseCommonWatch(raw: unknown): CwData | null {
  if (!isObj(raw) || raw.state !== 'on' || !isObj(raw.head)) return null;
  const server_ms = Date.parse(str(raw.server_now) ?? '');
  if (!Number.isFinite(server_ms)) return null;
  const blocks = list(raw.blocks).filter(isObj).filter((b) => str(b.key) && str(b.title)).map((b) => ({
    key: b.key as string, title: b.title as string, sources: list(b.sources).map(parseSource).filter(got),
  })).filter((b) => b.sources.length);
  if (!blocks.length) return null;
  const h = raw.head;
  const sec = num(raw.poll_sec);
  return {
    title: str(raw.title) ?? CW_TITLE, server_ms, snapshot_id: str(raw.snapshot_id),
    head: {
      trade_date: str(h.trade_date_text) ?? str(h.trade_date), next_session: str(h.next_session_text) ?? str(h.next_session),
      session: str(h.session_text),
    },
    honesty: str(raw.honesty), order_note: str(raw.order_note), poll_ms: sec != null && sec > 0 ? sec * 1000 : CARD_LIVE_MS,
    gg_watch: parseLink(raw.gg_watch), blocks,
  };
}

/* ── the clock (contract §2.4: the same rule as backend common_watch/states.state_now) ─────────────────────────── */

type Clocked = { state: string; fresh_until: string | null };

/** Has this row's time passed? A confirmed row with no clock, or a clock nobody can read, fails closed. */
export function cwExpired(row: Clocked, nowMs: number): boolean {
  if (row.state !== 'confirmed' && row.state !== 'armed') return false;
  if (row.fresh_until == null) return row.state === 'confirmed';
  const until = Date.parse(row.fresh_until);
  return !Number.isFinite(until) || until < nowMs;
}

/** The row as of `nowMs`; the SAME object when nothing changed. */
export function cwStateNow<T extends Clocked>(row: T, nowMs: number): T {
  return cwExpired(row, nowMs)
    ? { ...row, state: 'missed', state_label: CW_WORDS.missedLabel, fold: 'stale', is_top: false } : row;
}

/** Every card re-read on the clock. A flipped card keeps its place until the next answer re-sorts the list. */
export function cwAsOf(d: CwData, nowMs: number): CwData {
  let moved = false;
  const blocks = d.blocks.map((b) => ({
    ...b, sources: b.sources.map((s) => {
      const cards = s.cards.map((r) => cwStateNow(r, nowMs));
      if (cards.every((r, i) => r === s.cards[i])) return s;
      moved = true;
      return { ...s, cards };
    }),
  }));
  return moved ? { ...d, blocks } : d;
}

/** Which cards have run out by `nowMs`: the page redraws only when this changes. */
export function cwExpiredKeys(d: CwData, nowMs: number): string {
  return d.blocks.flatMap((b) => b.sources).flatMap((s) => s.cards.filter((r) => cwExpired(r, nowMs)).map((r) => `${s.key}:${r.setup_key}`)).join(' ');
}

/** The top slot: the served pick, only while its own card still says confirmed or armed; else the words for "empty". */
export function cwSlot(s: CwSource): { row: CwRow | null; text: string } {
  const row = s.top.can_hold && s.top.setup_key ? s.cards.find((r) => r.setup_key === s.top.setup_key) ?? null : null;
  if (row && cwWasRead(s.status)) {
    if (row.is_top && (row.state === 'confirmed' || row.state === 'armed')) return { row, text: '' };
    if (row.state === 'missed') return { row: null, text: `${CW_WORDS.none}: ${CW_WORDS.passed}` };
  }
  if (!cwWasRead(s.status)) return { row: null, text: s.top.reason ?? CW_STATUS_WORDS[s.status] };
  return { row: null, text: s.top.reason ? `${CW_WORDS.none}: ${s.top.reason}` : CW_WORDS.none };
}

/* ── the two subviews and their sections (2026-12-26 layout L1-L5) ─────────────────────────────────────────────── */

/** The subview `?cw=` asks for; anything else is the first one served (Intraday). */
export const cwBlockOf = (d: CwData, key: string | null): CwBlock => d.blocks.find((b) => b.key === key) ?? d.blocks[0];
/** "Swing · 1 pick": a pick in the subview he is not looking at is always said on its button. */
export function cwTabText(b: CwBlock, on: boolean): string {
  const n = on ? 0 : b.sources.filter((s) => cwSlot(s).row).length;
  return n ? `${b.title} · ${n} pick${n === 1 ? '' : 's'}` : b.title;
}
/** "5 of 27 listed · 622 in folds · history 5", from the served totals; "0 ready · 5 of 27 blocked shown" when the cards are
 *  the ones only the market blocks. A source nobody read has no zeros to show. */
export function cwCounts(s: CwSource): string | null {
  const folded = s.folds.reduce((n, f) => n + f.total, 0);
  const text = [
    s.blocked_total ? `0 ready · ${s.cards.length} of ${s.blocked_total} blocked shown`
      : s.list_total ? `${s.cards.length} of ${s.list_total} listed` : cwWasRead(s.status) ? '0 listed' : null,
    folded ? `${folded} in folds` : null, s.history ? `history ${s.history.total}` : null,
  ].filter(Boolean).join(' · ');
  return text || null;
}

/** What the page itself decided about a section: open or not, and the last top pick it saw there. */
export type CwAuto = Record<string, { open: boolean; pick: string | null }>;
/**
 * The default for every section he has not touched: one that holds a top pick is open; a subview with no pick opens its first
 * strategy with cards. Decided once per page load, the first time the strategy was really read (a list still building is
 * decided when it arrives; with no pick, the ones after it wait too, so the order is the page's and not which list came in
 * first). After that only a NEW top pick opens one, and nothing here ever closes one.
 * `now` is left out on page load. On a poll it is what is on screen: a section above an open one stays closed there, so the
 * card he is reading is not pushed away (the strip and the closed header already name the pick).
 * Returns the SAME object when nothing changed.
 */
export function cwAutoOpen(was: CwAuto, d: CwData, now?: { block: string; isOpen: (source: string) => boolean }): CwAuto {
  let next = was;
  for (const b of d.blocks) {
    const calm = !b.sources.some((s) => cwSlot(s).row) && !b.sources.some((s) => was[s.key]?.open);
    const first = calm ? b.sources.find((s) => !was[s.key] && (s.status === 'building' || (cwWasRead(s.status) && s.cards.length))) : undefined;
    const known = first?.status === 'building' ? b.sources.slice(0, b.sources.indexOf(first)) : b.sources;
    for (const s of known) {
      const old = was[s.key];
      const pick = cwSlot(s).row?.setup_key ?? null;
      if (old ? pick == null || pick === old.pick : !cwWasRead(s.status)) continue;
      const pushes = now?.block === b.key && b.sources.slice(b.sources.indexOf(s) + 1).some((x) => now.isOpen(x.key));
      next = { ...next, [s.key]: { open: old?.open || ((pick != null || s === first) && !pushes), pick } };
    }
  }
  return next;
}

export const cwSources = (d: CwData): CwSource[] => d.blocks.flatMap((b) => b.sources);
/** The class separator '.' and '-' are one ticker (the house fold). */
const fold = (s: string): string => s.trim().toUpperCase().split('.').join('-');
export const cwSameName = (a: string, b: string): boolean => fold(a) === fold(b);
/** `?focus=SYM` comes from a 🚩 Gajjala A+ tap, so only HIS cards answer it (== backend CC.GAJJALA). */
export const CW_FOCUS_SOURCE = 'gajjala';
/** The DOM id of his card on `sym`, or null: another strategy's card on the same name is not what was tapped. */
export function cwFocusId(d: CwData, sym: string): string | null {
  const s = cwSources(d).find((x) => x.key === CW_FOCUS_SOURCE);
  const r = s?.cards.find((x) => cwSameName(x.symbol, sym));
  return r ? cwCardId(CW_FOCUS_SOURCE, r.symbol) : null;
}
export const cwCardId = (source: string, symbol: string): string => `cw-${source}-${symbol}`;

/* ── words ─────────────────────────────────────────────────────────────────────────────────────────────────────── */

/** Half up on the PRINTED number, as the server rounds: 170.795 is 170.80 (`toFixed` alone reads its binary tail: 170.79). */
const halfUp = (v: number, places: number): number => {
  const up = Math.round(Number(`${v}e${places}`));
  return Number.isFinite(up) ? Number(`${up}e-${places}`) : v;
};
/** A price as the server's own sentences print it (backend GT._px): two decimals, up to four under a dollar. */
export function cwPx(v: number | null): string {
  if (v == null) return '—';
  const cents = halfUp(v, 2), fine = halfUp(v, 4);
  return Math.abs(v) >= 1 || Math.abs(fine) >= 1 ? cents.toFixed(2) : fine.toFixed(4).replace(/(\.\d\d\d*?)0+$/, '$1');
}

const ET = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});
function etParts(iso: string): { day: string; clock: string } | null {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return null;
  const p = Object.fromEntries(ET.formatToParts(new Date(ms)).map((x) => [x.type, x.value]));
  return { day: `${p.month}-${p.day}`, clock: `${p.hour}:${p.minute} ET` };
}
/** A calendar date "12-24", never shifted by a time zone. */
const plainDay = (iso: string): string | null => /^\d{4}-(\d{2}-\d{2})$/.exec(iso)?.[1] ?? null;
/** "12-24 20:01 ET". The day is always printed, so an old read never looks like today's. */
export function cwWhen(iso: string | null): string | null {
  if (!iso) return null;
  const d = plainDay(iso);
  if (d) return d;
  const p = etParts(iso);
  return p ? `${p.day} ${p.clock}` : null;
}
/** A row's own stamp: the bar time for a day row, the bar's date for a swing row. */
export function cwAsOfText(r: Pick<CwRow, 'as_of' | 'playbook'>): string | null {
  if (!r.as_of) return null;
  const p = etParts(r.as_of);
  return plainDay(r.as_of) ?? (p ? (r.playbook !== 'day' ? p.day : `${p.day} ${p.clock}`) : null);
}
/** "Thursday 12-24" from a date. */
export function cwDay(iso: string | null): string | null {
  const d = iso ? plainDay(iso) : null;
  if (!iso || !d) return null;
  return `${new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-US', { weekday: 'long', timeZone: 'UTC' })} ${d}`;
}

/* ── what this browser remembers ─────────────────────────────────────────────────────────────────────────────────── */

export type CwView = 'cards' | 'rows';
export function readCwView(): CwView {
  try { return window.localStorage.getItem(CW_VIEW_KEY) === 'rows' ? 'rows' : 'cards'; } catch { return 'cards'; }
}
export function saveCwView(v: CwView): void {
  try { window.localStorage.setItem(CW_VIEW_KEY, v); } catch { /* a private window keeps it for this visit */ }
}

/** Strategy → open or closed, only for the sections he tapped. Anything unreadable is "he never tapped". */
export function readCwOpen(): Record<string, boolean> {
  try {
    const v: unknown = JSON.parse(window.localStorage.getItem(CW_OPEN_KEY) ?? '{}');
    return isObj(v) ? Object.fromEntries(Object.entries(v).filter((e): e is [string, boolean] => typeof e[1] === 'boolean')) : {};
  } catch { return {}; }
}
export function saveCwOpen(v: Record<string, boolean>): void {
  try { window.localStorage.setItem(CW_OPEN_KEY, JSON.stringify(v)); } catch { /* a private window keeps it for this visit */ }
}
