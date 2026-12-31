/* 🥇 Luk's — the Chart Maps tab's FE plumbing (2026-11-01, luk spec §3.13 / WP-E).
 *
 * Ajay 2026-11-01: "look at other winners of US stocks champion ship and pic the next best one like Gajjala.
 * Implement their strategy please if they have online resources." and "I need something like Gajjlala that is
 * exposed".
 *
 * Martin Luk's published pullback / opening-range method, built from his own words. The board is ONE read-only GET
 * (GET /chart-maps/luk, backend chart_maps/luk/tab.py) the Luk pass fills; this module holds the route names, the
 * payload TYPES, and the URL helpers. Every word and every number the board prints is SERVED — nothing here types a
 * rule, a level, a threshold or a sentence. Pushes: every 🥇 A+ rings his phone since 2026-11-01 by his call ("Lets
 * make it live. also alerts too."); shadow = recorded, never sent.
 * UNMEASURED.
 *
 * Takes only TYPES from ./chartMaps (which imports the param names from here for its border rule), so there is no
 * runtime cycle. */
import type { CmBar, CmCurve, CmEmaBlink, CmTile } from './chartMaps';
import type { ServedVolAvg } from './volumePane';
import type { GgTapePayload } from '../components/GgEntryTape';
import type { GgBoard, GgScan, GgTrAplus, GgTrCategory, GgTrCell, GgTrRow, GgTrSort, GgTrViews } from './gajjala';
import type { DayRead } from './dayRead';
import type { CardLiveAnswer, CardLiveLevel, CardLiveLevels, CardLiveQuote } from './cardLive';
import { ggScanAdvanced } from './gajjala';

/** The tab id (== backend chart_maps/luk/constants.LUK_TAB). */
export const LUK_TAB = 'luk';
/** The board route (== backend chart_maps/luk/variant.LUK.api_base — contract-pinned by the main session). */
export const LUK_BASE = '/chart-maps/luk';
/** The params 🥇 Luk's reads with its OWN meanings — dropped crossing into or out of the tab (chartMaps.tabSearch). */
export const LUK_SUB_PARAM = 'sub';
export const LUK_SPAN_PARAM = 'span';
/** 🏁 2026-11-02 (Ajay: "Can you make Luk's track record similar to Gajjal's") — the ✅ / ❌ category chip and the ✅ wins
 *  first chip (== backend gajjala/ledger.CATEGORY_PARAM / SORT_PARAM, served on the 🥇 block as `category_param` /
 *  `sort_param`). FE-only: never on the GET (lukQuery carries sub / span / focus only); the served first chip / the
 *  served `sort_default` ride no param. Dropped crossing into or out of the tab (LUK_OWN_PARAMS). */
export const LUK_CAT_PARAM = 'cat';
export const LUK_SORT_PARAM = 'sort';
/** 🥇 ↓ 2026-12-22 (Ajay: "i think he is also shorting stocks now not just bullish"; his answer 5: "close above the 9") —
 *  the 🏁 side picker (== backend luk/ledger.served_block `side_param`; the served `sides` chips set it). Sent on the GET
 *  on the 🏁 sub ONLY (LukBoard); an unknown value serves the default side. Dropped crossing tabs (LUK_OWN_PARAMS). */
export const LUK_SIDE_PARAM = 'side';
/** The house focus param (lib/growthArrivals FOCUS_PARAM) — a deep link to one name; the server picks its sub. */
export const LUK_FOCUS_PARAM = 'focus';
/** The 🏁 entry-tape route — the SAME payload shape as 🚩's (gajjala.tape.PAYLOAD_KEYS), drawn by GgEntryTape. */
export const LUK_TAPE_PATH = `${LUK_BASE}/entry-tape`;
/** 🔄 2026-11-11, Ajay: "Can you put an ondeman scan button for Luk' scans too" — the owner's scan-now POST (== the
 *  api route string, backend chart_maps/api.py `chart_maps_luk_scan`; contract-pinned by the main session). A BUTTON
 *  only: LukBoard never POSTs on mount (scan on open = HIS CALL H5). */
export const LUK_SCAN_PATH = `${LUK_BASE}/scan`;
/** The two sub keys whose body is not a card grid or a scan table (backend constants.SUBS keys). */
export const LUK_PLAYBOOK_SUB = 'playbook';
export const LUK_TRACK_SUB = 'track_record';
/** The re-read cadence when the server serves none (spec §3.13: "else 60 s"). */
export const LUK_REFRESH_FALLBACK_MS = 60_000;

// ── payload types (tab.build, spec §3.10) ────────────────────────────────────────────────────────────────────────

export type LukCriterion = { key: string; label: string; ok: boolean | null; value?: string | null; need?: string | null };
export type LukMarketRow = { symbol: string; text: string; dist_text?: string | null };
export type LukMarketState = { title: string; rows: LukMarketRow[]; note?: string | null };
export type LukStrip = {
  folded?: boolean | null;
  market_state?: LukMarketState | null;
  push_text?: string | null; record_text?: string | null; external_text?: string | null;
  cost_text?: string | null; latency_text?: string | null;
};
export type LukSubEntry = { key: string; emoji?: string | null; label: string; n?: number | null; title?: string | null };
export type LukChips = {
  tier_text?: string | null; adr_text?: string | null; cap_text?: string | null; small_cap_text?: string | null;
  confluence_text?: string | null; flush_text?: string | null; window_text?: string | null; screens_text?: string | null;
  /** 2026-12-22 (luk shorts spec §3.8): the served $-volume chip (long and short cards) and the short card's served
   *  chips — gap up, the multiple over the weekly EMA, failed breakout, parabolic, the rally, his vehicle and the
   *  inverse-ETF sentence. Every word is served (backend luk/short_cards.chips); this file types none. */
  px_vol_text?: string | null; gap_text?: string | null; ext_text?: string | null; fb9_text?: string | null;
  parabolic_text?: string | null; rally_text?: string | null; vehicle_text?: string | null; inverse_text?: string | null;
};
/** The chip keys in the order the card prints them (the spec's §3.10 order; the 2026-12-22 keys after them). */
export const LUK_CHIP_KEYS: ReadonlyArray<keyof LukChips> = [
  'tier_text', 'adr_text', 'cap_text', 'small_cap_text', 'confluence_text', 'flush_text', 'window_text', 'screens_text',
  'px_vol_text', 'gap_text', 'ext_text', 'fb9_text', 'parabolic_text', 'rally_text', 'vehicle_text', 'inverse_text',
];
export type LukTile = {
  symbol: string; href?: string | null; setup: string; state: string; state_label: string;
  frame_text?: string | null; trigger_text?: string | null; stop_text?: string | null; listed_why?: string | null;
  criteria?: LukCriterion[] | null; chips?: LukChips | null;
  bars5?: CmBar[] | null; curves5?: CmCurve[] | null; vol_avg5?: ServedVolAvg | null;
  /** A tile served in the house CmTile keys instead (bars / curves / vol_avg / lines / markers) is drawn as served. */
  bars?: CmBar[] | null; curves?: CmCurve[] | null; vol_avg?: ServedVolAvg | null;
  lines?: CmTile['lines'] | null; markers?: CmTile['markers'] | null;
  /** 2026-12-28 (ema-overlay spec §3.7): the EMA 9 / 21 / 50 lines the 5-minute curves lack (the 50), served beside them. */
  ema_overlay?: CmCurve[] | null;
  as_of_bar_t5?: string | number | null; read_at_text?: string | null;
  /** 2026-11-11 — served: the card's read predates the latest pass (stamps compared server-side) + its served sentence. */
  not_reread?: boolean | null; not_reread_text?: string | null;
  gajjala?: { setup: string; state: string } | null;
  /** 🔴 2026-11-12 (realtime cards, spec §3.3 / §3.5 — Ajay: "Luks scan is not realtime I see all dated values can you
   *  make it realtime"): the served plan numbers, the served `live_level` {trigger, stop, tf} the live POST carries for
   *  this card (null on a stopped card → no live words), and the served "did not ring" sentence of a board re-read A+. */
  trigger?: number | null; stop?: number | null; tf?: string | null;
  live_level?: CardLiveLevel | null;
  not_rung_text?: string | null;
  /** 🏁 2026-11-12 (ended cards fold, lukend spec §3.5 / §3.9): the served fold keys — `ended` (a trade the Luk engine
   *  says is over), `ended_why` ("stop" | "ema9_close"), its served sentence, the served window / open-trade words of a
   *  live trade card, and the served `live_fold` rule the 30 s card poll is judged by. `ended_vs_text` is FE-only: the
   *  served `vs.text` kept when a live answer latched the card into the fold. */
  ended?: boolean | null; ended_why?: string | null; ended_text?: string | null; trade_text?: string | null;
  live_fold?: LukLiveFold | null;
  ended_vs_text?: string | null;
  /** 🔀 2026-11-15 (SPEC blinker §3.6): the served 9/21 EMA cross blinker of the card's 5-minute frame (curves5). */
  ema_blink?: CmEmaBlink | null;
  /** 🥇 ↓ 2026-12-22 (luk shorts spec §3.7 / §3.8): the served side key (a short card serves it; a long card may not),
   *  its served pill words and the served setup label. Display only — a short card serves no live_level / live_fold. */
  side?: string | null; side_text?: string | null; setup_label?: string | null;
  /** 🥇 2026-12-23 (luk charts spec §3.5): the served chart block (backend luk/charts.board_block) — read ONLY through
   *  lib/lukCharts.parseLukChart; absent / junk → the card draws exactly the chart it drew before. */
  chart?: unknown;
  /** 2026-12-25: the served watch block (backend luk/tab.watch_of) — the watch ending, and an entry bar outside the
   *  session, each in served words. Never a trade exit (that is `ended` above). */
  watch?: LukWatch | null;
  /** 2026-12-30 (spec atr9-adr9 §3.2): the served ATR9 / ADR9 block, read through lib/dailyRange.parseDailyRange; absent →
   *  nothing. Display only. */
  daily_range?: unknown;
};
/** 2026-12-25 the served watch block of one card: `ended` null = not judged; every *_text is served, null = none. */
export type LukWatch = {
  ended?: boolean | null; ended_text?: string | null; exit_text?: string | null;
  history_only?: boolean | null; history_text?: string | null;
};
/** 🏁 the served live-fold rule of one trade card (tab.fold_of rule 4): fold when a FRESH poll answer's `vs.kind` equals
 *  `kind`, the answer's session equals `session` and its `as_of_epoch` is before `until_epoch`. `text` = the served
 *  sentence the folded card prints. */
export type LukLiveFold = { kind: string; session: string; until_epoch: number; text: string };
/** 🏁 the served ended block of a setup sub (tab.ended_block): the count of every ended card, the fold line's served
 *  words, whether it opens on mount (a focus among them), and the ended cards cut to the limit. */
export type LukEnded = {
  n: number; emoji?: string | null; head_text?: string | null; toggle_text?: string | null;
  note_text?: string | null; more_text?: string | null; open?: boolean | null; tiles?: LukTile[] | null;
};
/** 🏁 one card latched into the fold by the live poll: the served live_fold text + the served vs text of that answer. */
export type LukLatch = { text: string; vs: string | null };
export type LukScreenHead = string | { key: string; label: string };
export type LukScreenRow = {
  rank: number; symbol: string; href?: string | null; price_text?: string | null;
  pm_chg_text?: string | null; chg_text?: string | null; perf_1m_text?: string | null;
  cap_text?: string | null; avg_vol_text?: string | null; px_vol_text?: string | null; vol_1w_text?: string | null;
  tier_text?: string | null; adr_text?: string | null; criteria?: LukCriterion[] | null;
  [k: string]: unknown;
};
/** The row fields in the spec's §3.10 order — the cells under served STRING heads, zipped in this order (an absent
 *  change field is skipped: a screen serves one of pm_chg / chg / perf_1m). Object heads name their own key. */
export const LUK_SCREEN_CELLS: ReadonlyArray<string> = [
  'rank', 'symbol', 'price_text', 'pm_chg_text', 'chg_text', 'perf_1m_text', 'cap_text', 'avg_vol_text',
  'px_vol_text', 'vol_1w_text', 'tier_text', 'adr_text',
];
export type LukScreen = {
  key: string; title: string; sorted_by_text?: string | null; heads?: LukScreenHead[] | null; rows: LukScreenRow[];
  not_screened_text?: string | null; considerations_text?: string | null; honesty?: string | null;
};
export type LukPlaybookItem = { text: string; cite_text?: string | null; url?: string | null; kind?: string | null };
export type LukPlaybookSection = { key: string; title: string; items: LukPlaybookItem[] };
export type LukPlaybook = { title: string; sections: LukPlaybookSection[] };
/** 🏁 one served row (2026-11-02: the 🚩 row shape — GgTrRow — so the SHARED 🏁 table draws it): every 🚩 key the
 *  table reads (key, setup_label, kind_text, at_text, rang_text, plan_text, bucket, flag_text, dup_of / dup_text …)
 *  plus Luk's own served cells under its served heads (`fill`, `exit` — drawn by the shared generic cell) and the
 *  served Luk texts. Luk serves no `same` / `next` horizon cell (its one horizon is its own exit). */
export type LukTrRow = GgTrRow & {
  fill?: GgTrCell | null; exit?: GgTrCell | null; state?: string | null;
  r?: number | null; r_now?: number | null; best_r?: number | null; sessions?: number | null;
  reached_3r?: boolean | null; reached_5r?: boolean | null;
  url?: string | null; fill_text?: string | null; exit_text?: string | null; flags_text?: string | null;
  tape_id?: string | null;
};
export type LukTrDay = { date: string; label?: string | null; rows: LukTrRow[] };
export type LukSpan = string | { key: string; label: string };
/** 🏁 the served block (backend luk/ledger.served_block). Since 2026-11-02 it serves 🚩's keys too — heads, views (the
 *  Tape head / toggle; no 🕰️ item), categories, sorts, bucket_order, the GajjalaAplusCharts-shaped `charts` block, the
 *  cap's `more_text` and `counts.dup` (one count per stock per day). An older block without them still renders. */
export type LukTrackRecord = {
  title: string; rule_text?: string | null; honesty?: string | null; counts_text?: string | null;
  counts?: ({ dup?: number | null; n?: number | null } & Record<string, number | null>) | null;
  spans?: LukSpan[] | null; span?: string | null; days?: LukTrDay[] | null; empty_text?: string | null;
  n_rows?: number | null; fault?: boolean | null; fault_text?: string | null; record_from?: string | null;
  heads?: { key: string; label: string }[] | null;
  views?: GgTrViews | null;
  categories?: GgTrCategory[] | null; category_param?: string | null; category_empty_text?: string | null;
  sorts?: GgTrSort[] | null; sort_param?: string | null; sort_default?: string | null; bucket_order?: string[] | null;
  charts?: GgTrAplus | null;
  more_text?: string | null;
  /** 🥇 ↓ 2026-12-22 (luk shorts spec §3.6): the served side of this block, its served param name, the served side chips
   *  (two ledgers, never pooled — `n` null = that side's rows could not be read) and the served side note. A short block
   *  serves `views: null`, so the shared table draws no Tape column. An older block without them still renders. */
  side?: string | null; side_param?: string | null;
  sides?: Array<{ key: string; label: string; n?: number | null }> | null;
  side_note?: string | null;
};
export type LukPass = {
  as_of_et?: string | null; bars_through_et?: string | null; stale?: boolean | null; stale_text?: string | null;
  wall_s?: number | null; status?: string | null; text?: string | null;
  /** 🔄 2026-11-11: the latest pass's clock (gajjala.tab.pass_stamp) — the stamp the scan POST's `latest_at` is
   *  compared to; and whether that pass was the owner's on-demand pass. */
  at?: string | null; on_demand?: boolean | null;
  /** 🔴 2026-11-12: seconds until the board should re-read (the next cron pass is due, + the served margin); null /
   *  absent (closed, no cron pass) → the served cadence interval as before. */
  next_read_sec?: number | null;
};
export type LukLegend = Record<string, string> | Array<{ key: string; label?: string | null; text: string }>;
export type LukBoard = {
  tab: string; label?: string | null; title: string; honesty?: string | null;
  variant?: { key?: string; tab?: string; label?: string; api_base?: string; record_from?: string; push_mode?: string;
    tfs?: string[]; primary?: string } | null;
  session?: { badge?: string | null; refresh_sec?: number | null; [k: string]: unknown } | null;
  pass?: LukPass | null;
  strip?: LukStrip | null;
  subs?: LukSubEntry[] | null; sub?: string | null;
  counts?: Record<string, number | null> | null; counts_text?: string | null; counts_legend?: LukLegend | null;
  tiles?: LukTile[] | null; order_note?: string | null;
  screens?: LukScreen | null;
  playbook?: LukPlaybook | null;
  track_record?: LukTrackRecord | null;
  /** 🔄 2026-11-11: the served scan block (luk/tab.scan_block) — 🚩's keys, so the 🚩 type carries it. Every reader
   *  gets it; the FE prints the button for the owner only. */
  scan?: GgScan | null;
  /** 🏁 2026-11-12: the served ended block — on every setup sub (n 0 included), null on screens / 📓 / 🏁. */
  ended?: LukEnded | null;
  /** 🌫️ 2026-11-15: the served day read (🚩 GG5's ONE state doc, day_read.served_block) — the primary owner only; null
   *  for anyone else; absent on an older API. Information only; printed by DayReadLine. */
  day_read?: DayRead | null;
  /** 2026-12-25: whose numbers `counts` holds (a null count has its word in `null_words`), and the board's served watch
   *  line once the session's own close has passed. */
  counts_scope?: { side: string; setups: string[]; null_words: Record<string, string> } | null;
  watch?: { ended?: boolean | null; ended_text?: string | null; note_text?: string | null } | null;
  tier_now?: unknown;   // 2026-12-30: the stored prices beside the 🥇 tier boxes (luk/tier_now.block), parsed by lib/lukTierNow
};
export type LukTapePayload = GgTapePayload;

// ── helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────

const SUB_RE = /^[a-z][a-z0-9_]{0,39}$/;

/** The sub the URL asks for: one of the SERVED sub keys once a board landed; before that any well-formed key (the
 *  server coerces an unknown one to its default and serves the sub it chose). null = none / malformed. */
export function parseLukSub(raw: string | null | undefined, servedSubs?: ReadonlyArray<{ key: string }> | null): string | null {
  const s = (raw ?? '').trim().toLowerCase();
  if (!s || !SUB_RE.test(s)) return null;
  if (servedSubs && servedSubs.length) return servedSubs.some((x) => x.key === s) ? s : null;
  return s;
}

/** The address of one sub (and optionally one name on it): `/chart-maps?tab=luk&sub=…[&focus=…]`. */
export function lukHref(sub: string, focus?: string | null): string {
  const p = new URLSearchParams();
  p.set('tab', LUK_TAB);
  if (sub) p.set(LUK_SUB_PARAM, sub);
  if (focus) p.set(LUK_FOCUS_PARAM, focus);
  return `/chart-maps?${p.toString()}`;
}

/** The GET query — `sub` / `span` / `focus` / `side` ONLY (nothing else on the Chart Maps URL rides to this route).
 *  `side` is sent only when non-empty (LukBoard hands it in on the 🏁 sub only), so every other GET is today's bytes. */
export function lukQuery(q: { sub?: string | null; span?: string | null; focus?: string | null; side?: string | null }): string {
  const p = new URLSearchParams();
  const sub = (q.sub ?? '').trim();
  const span = (q.span ?? '').trim();
  const focus = (q.focus ?? '').trim();
  const side = (q.side ?? '').trim();
  if (sub) p.set(LUK_SUB_PARAM, sub);
  if (span) p.set(LUK_SPAN_PARAM, span);
  if (focus) p.set(LUK_FOCUS_PARAM, focus);
  if (side) p.set(LUK_SIDE_PARAM, side);
  return p.toString();
}

/** 🥇 ↓ 2026-12-22 — a short card: the SERVED side key equals the backend's short side key (luk/constants
 *  LUK_LEDGER_SIDES[1]). A served value compared, never a word printed; a tile with no side is a long card. */
export function lukIsShort(t: Pick<LukTile, 'side'> | null | undefined): boolean {
  return t?.side === 'short';
}

/** The re-read cadence: the SERVED `session.refresh_sec` when it is a positive number, else 60 s. */
export function lukRefreshMs(board: unknown): number {
  const s = (board as LukBoard | null | undefined)?.session?.refresh_sec;
  return typeof s === 'number' && Number.isFinite(s) && s > 0 ? s * 1000 : LUK_REFRESH_FALLBACK_MS;
}

/** 🔄 The pass a scan POST waited for has landed — ONE rule, 🚩's `ggScanAdvanced`, on the board's served `pass.at` and
 *  `scan.state` (pass.at a string ≠ latestAt, and no pass running). */
export function lukScanLanded(board: LukBoard | null | undefined, latestAt: string | null | undefined): boolean {
  if (!board) return false;
  const shaped = { pass: { at: board.pass?.at ?? null }, scan: board.scan ? { state: board.scan.state } : null };
  return ggScanAdvanced(shaped as unknown as GgBoard, latestAt);
}

/** A served string worth printing (non-blank), else null — never "undefined" / "null" on screen. */
export function lukText(v: unknown): string | null {
  return typeof v === 'string' && v.trim() ? v : null;
}

/** The criterion mark: ✓ met, ✗ not met, · not judged (ok null — e.g. "cap unknown — not filtered"). */
export function lukMark(ok: boolean | null | undefined): string {
  return ok === true ? '✓' : ok === false ? '✗' : '·';
}

/** One span chip: a served `{key,label}` or a bare served key (its own label). */
export function lukSpan(s: LukSpan): { key: string; label: string } {
  return typeof s === 'string' ? { key: s, label: s } : { key: s.key, label: s.label };
}

/** The served legend as rows (a dict or a list — both shapes print the same). */
export function lukLegendRows(l: LukLegend | null | undefined): Array<{ key: string; text: string }> {
  if (!l) return [];
  if (Array.isArray(l)) return l.filter((x) => lukText(x?.text)).map((x) => ({ key: x.key, text: x.text }));
  return Object.entries(l).filter(([, v]) => lukText(v)).map(([k, v]) => ({ key: k, text: v }));
}

/** The served heads of a scan table as {key, label} cells. Object heads carry their row key; string heads are zipped
 *  with the row fields this screen's first row carries, in LUK_SCREEN_CELLS order. */
export function lukScreenCols(screen: LukScreen): Array<{ key: string; label: string }> {
  const heads = screen.heads ?? [];
  if (!heads.length) return [];
  if (heads.every((h) => typeof h !== 'string')) return (heads as Array<{ key: string; label: string }>).map((h) => ({ key: h.key, label: h.label }));
  const first = screen.rows?.[0] ?? null;
  const present = LUK_SCREEN_CELLS.filter((k) => !first || first[k] !== undefined);
  return heads.map((h, i) => (typeof h === 'string' ? { key: present[i] ?? `col${i}`, label: h } : { key: h.key, label: h.label }));
}

/** The tile PatternChart draws: the served 5-minute bars / curves / volume average under the house CmTile keys (the
 *  keys PatternChart reads from a 🚩 tile: bars, curves, vol_avg, lines, markers, symbol, href). Structural only —
 *  no number is made here; the empty lists are "nothing served". */
export function lukChartTile(t: LukTile): CmTile & { vol_avg?: ServedVolAvg | null } {
  return {
    symbol: t.symbol,
    href: t.href ?? `/sepa/${t.symbol}`,
    bars: (t.bars ?? t.bars5 ?? []) as CmBar[],
    curves: (t.curves ?? t.curves5 ?? undefined) as CmCurve[] | undefined,
    vol_avg: t.vol_avg ?? t.vol_avg5 ?? null,
    bands: [], lines: t.lines ?? [], markers: t.markers ?? [], stats: [], why: '',
    ema_blink: t.ema_blink ?? null,
    ...(t.ema_overlay ? { ema_overlay: t.ema_overlay } : {}),
  };
}

/* ── 🔴 2026-11-12 realtime cards (spec §3.5). Ajay, verbatim: "Luks scan is not realtime I see all dated values can you
 * make it realtime". The board rides the house 30 s card poll (useCardLive, poll only — Luk is not in 🚩's stream
 * registry) and re-reads when the server says the next pass has landed. Every number below is SERVED. ── */

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x);

/** The live overlay's window: the SERVED `session.refresh_sec` is a positive number (0 / absent = closed → no POST). */
export function lukInWindow(board: unknown): boolean {
  const s = (board as LukBoard | null | undefined)?.session?.refresh_sec;
  return typeof s === 'number' && Number.isFinite(s) && s > 0;
}

/** The live POST's `levels`: each tile's served `live_level` object copied verbatim, keyed by the upper-cased symbol.
 *  A null / absent / non-object `live_level` (a stopped card) → the symbol is absent. */
export function lukLiveLevels(tiles: ReadonlyArray<LukTile> | null | undefined): CardLiveLevels {
  const out: CardLiveLevels = {};
  for (const t of tiles || []) {
    const sym = typeof t?.symbol === 'string' ? t.symbol.trim().toUpperCase() : '';
    const lv = t?.live_level;
    if (!sym || !isObj(lv)) continue;
    out[sym] = lv;
  }
  return out;
}

/** The served next-read time in ms: `pass.next_read_sec` × 1000 when it is a positive finite number, else null. */
export function lukNextReadMs(board: unknown): number | null {
  const s = (board as LukBoard | null | undefined)?.pass?.next_read_sec;
  return typeof s === 'number' && Number.isFinite(s) && s > 0 ? s * 1000 : null;
}

/** The served percent words on a live-patched tile (`live_vs.pct_text`, present only inside a served `vs` with a
 *  `kind`), else null — the FE computes no percent. */
export function lukLivePct(tile: unknown): string | null {
  const v = isObj(tile) ? tile.live_vs : undefined;
  if (!isObj(v) || typeof v.kind !== 'string' || !v.kind) return null;
  return lukText(v.pct_text);
}

/* ── 🏁 2026-11-12 ended cards fold (lukend spec §3.5). Ajay, verbatim: "Is this still good ro enter? From Luks" → "I
 * shouldn't be seeing this" → "I want it to be realtime". The server folds a card whose Luk trade is over into ONE served
 * ended block; between passes the 30 s card poll latches a trade card into the fold the moment a fresh served answer
 * matches the card's served `live_fold` rule. Pure helpers: they compare served values and copy served words — no word,
 * no level, no threshold is typed here. ── */

const finiteNum = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);

/** The latch key of one card: upper-cased symbol | setup | served stop — a re-GET that moves the stop is a new card. */
export function lukFoldKey(t: LukTile): string {
  const sym = typeof t?.symbol === 'string' ? t.symbol.trim().toUpperCase() : '';
  const stop = finiteNum(t?.stop) ? String(t.stop) : '';
  return `${sym}|${t?.setup ?? ''}|${stop}`;
}

/** The latch of one card, or null: ONLY when the card serves a whole `live_fold` (non-blank kind / session / text, a
 *  finite until_epoch), its quote carries a served vs {kind, text} whose kind equals the rule's kind, and the answer's
 *  session equals the rule's session with its as_of_epoch before until_epoch. A card the server already ended → null. */
export function lukLiveEnd(
  t: LukTile, q: CardLiveQuote | undefined, a: { session: string | null; as_of_epoch: number } | null,
): LukLatch | null {
  if (!t || t.ended === true) return null;
  const lf: unknown = t.live_fold;
  if (!isObj(lf)) return null;
  const kind = lukText(lf.kind);
  const session = lukText(lf.session);
  const text = lukText(lf.text);
  if (!kind || !session || !text || !finiteNum(lf.until_epoch)) return null;
  if (!a || a.session !== session || !finiteNum(a.as_of_epoch) || !(a.as_of_epoch < lf.until_epoch)) return null;
  const vs: unknown = q?.vs;
  if (!isObj(vs) || typeof vs.kind !== 'string' || vs.kind !== kind) return null;
  const vsText = lukText(vs.text);
  if (!vsText) return null;
  return { text, vs: vsText };
}

/** The cards a fresh answer latches that are not latched yet (keyed by lukFoldKey); null = nothing new. */
export function lukNewLiveEnds(
  tiles: ReadonlyArray<LukTile>, answer: CardLiveAnswer | null, latched: Record<string, LukLatch>,
): Record<string, LukLatch> | null {
  if (!answer || !isObj(answer.quotes)) return null;
  const out: Record<string, LukLatch> = {};
  for (const t of tiles || []) {
    const key = lukFoldKey(t);
    if (Object.prototype.hasOwnProperty.call(latched, key) || Object.prototype.hasOwnProperty.call(out, key)) continue;
    const sym = typeof t?.symbol === 'string' ? t.symbol.trim().toUpperCase() : '';
    const q = sym && Object.prototype.hasOwnProperty.call(answer.quotes, sym) ? answer.quotes[sym] : undefined;
    const l = lukLiveEnd(t, q, answer);
    if (l) out[key] = l;
  }
  return Object.keys(out).length ? out : null;
}

/** The served tiles split by the latch: a latched card becomes an ended card by the server's own rule for one (ended
 *  true, the latched served text, trade_text and live_fold null); every other card stays live, in the served order. */
export function lukSplitLive(
  tiles: ReadonlyArray<LukTile>, latched: Record<string, LukLatch>,
): { live: LukTile[]; ended: LukTile[] } {
  const live: LukTile[] = [];
  const ended: LukTile[] = [];
  for (const t of tiles || []) {
    const key = lukFoldKey(t);
    const l = Object.prototype.hasOwnProperty.call(latched, key) ? latched[key] : null;
    if (l) ended.push({ ...t, ended: true, ended_text: l.text, ended_vs_text: l.vs, trade_text: null, live_fold: null });
    else live.push(t);
  }
  return { live, ended };
}

/** The fold line: the served emoji, the count (served n + the cards latched on this page) and the served head words.
 *  null when the count is 0 or the served head is blank. A non-finite / negative served n counts as 0. */
export function lukEndedLine(ended: LukEnded | null | undefined, extra: number): string | null {
  const n = finiteNum(ended?.n) && (ended!.n as number) >= 0 ? (ended!.n as number) : 0;
  const total = n + (finiteNum(extra) && extra > 0 ? extra : 0);
  const head = lukText(ended?.head_text);
  if (total <= 0 || !head) return null;
  const emoji = lukText(ended?.emoji);
  return `${emoji ? `${emoji} ` : ''}${total} ${head}`;
}
