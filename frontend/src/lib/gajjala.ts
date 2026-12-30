/* 🚩 Gajjala's tab — the payload types and a few pure helpers (2026-10-13).
 *
 * Ajay 2026-10-13: "Name the Tab Gajjala's he has multiple strategies..around
 * this. He is volume and price action based traded with short squeeze. He also
 * has premarket and post market analysis." and "Implement his full stategy do
 * not assume anything."
 *
 * The board is scanned, read, counted and ORDERED on the server
 * (backend/chart_maps/gajjala/tab.py, filled by the 5-minute cron pass). Every
 * sentence on the tab is SERVED — the state labels, the strip, the chips, the
 * criteria, the Playbook quotes. This module types the payload contract and
 * the URL plumbing; it types no threshold and no rule number. The one list it
 * carries, GG_SUBS, is the FALLBACK strip before the first response lands and
 * is pinned key / emoji / label against backend constants.SUBS by the
 * contracts, so the two can never drift. Display only: nothing here gates,
 * pushes or trades. UNMEASURED.
 *
 * 🧠 Potential + 📈 Track (2026-10-15). Ajay: "In Gajjalas setup I wanna find
 * potential stocks this shows me what has happened I am trying to setup for
 * this tab to act like Gajjalas brain. So create a potential category in this
 * section." then "In all the sub tab and add a track and alert to show me new
 * potential is added everyday." The server decides what a potential is (the
 * detectors' own forming read, potential.py) and words every row, title, tell
 * and timeline entry; this module only types that payload (BUILD_SPEC4 §3.9)
 * and adds the ninth fallback sub, LAST. No threshold, no rule word.
 *
 * 🔄 Scan on open + 🎯 A+ line (2026-10-15, BUILD_SPEC5 §3.8). Ajay: "When ever
 * I open Gajjala's intiate a new scan of stocks.  In that moment and if there
 * are any enterable stocks on the top which I see in potential i guess". The
 * board POSTs GG_SCAN_PATH once per open (owner only); the server answers at
 * once and sets the poll plan (eta / poll / wait-max seconds) — ggScanPlan only
 * reads those served numbers, no number typed here. The `scan` and `enterable`
 * blocks are SERVED sentences (the as-of line, the scanning line, the A+ rows,
 * the quiet empty line, the note); this module types them and adds nothing. An
 * open rings no device — both push gates run dry on it. UNMEASURED.
 *
 * 🏁 Track record (2026-10-16, BUILD_SPEC9 §3.11). Ajay: "also can you track
 * all Gajjals stocks and keep a new tab to show wins vs losses. To see a
 * percentage and the ticker." and "We are not looking for winners just in time
 * but when they got in to our alerts if they made it or not. Like XLAB today
 * was a winner I made good money on it". The tenth sub, LAST: every alert that
 * rang, graded on the server by GG's trade math (backend chart_maps/gajjala/
 * ledger.py). This module types that payload and adds the `span` param (the
 * day picker); every string SERVED; no number typed. A ledger of the alerts
 * as sent, not a study. UNMEASURED.
 *
 * 🕰️ Entries timeline (2026-10-16, DECISIONS11 D3). Ajay: "We have a Promo Circuit tab in Catalyst tab. Can you use
 * the graph component from  that to show what happened to Entries alert of Gajjala with all the 100% criteria
 * satisfier. One you alert it from the alert system you built please". The 🏁 block gains the SERVED `views` (the
 * toggle labels, the kinds the timeline lists, its empty line, the Tape head and the 📈 title); this module types it,
 * adds the `view` param (FE-only — it never rides the GET: ggQuery is unchanged) and ggTimelineOn. UNMEASURED.
 *
 * ⏪ Replayed line + ✅ / ❌ categories (2026-10-16 night, DECISIONS11 D4–D5 / D11–D12, AMENDMENTS11 F7 / F13). Ajay:
 * "Would you be able to back test for the past week from his alerts any way to do so? build a pre historic timeline or
 * so?" and "I want winners and losers category in his track record and would like us to study the losers". The 🏁
 * block gains the SERVED `replayed_text` / `replayed_note` (the ⏪ line, never in a %), the served chips
 * `categories` / `categories_timeline` (ROW counts inside the served text, never a %), the served
 * `category_empty_text`; each row its served `bucket` / `bucket_text` / `loss_text` / `replay_text`. This module types
 * them, adds the `cat` param (FE-only — it never rides the GET: ggQuery is unchanged) and ggCatOn / ggCatDays (a
 * client-side filter by the SERVED bucket; "all" = the first served chip key — no key typed here). UNMEASURED.
 *
 * 🚫 Broker tag (2026-10-17, DECISIONS12 D1–D9, AMENDMENTS12). Ajay: "ok then avoid showing me names that are not
 * eligible in Fidelity then." and "Or just add a tag that not eligible on Fidelity". A TAG, never a filter: every row /
 * tile type gains the SERVED `broker_text` (tab.BROKER_FLAG_TEXT on a name on his own list, else null) and the board the
 * SERVED owner block `broker_flags` (null for anyone but the primary owner). GG_BROKER_PATH is the owner's add / remove
 * route (POST / DELETE; the board GET carries the list, so the FE never GETs it). Every word is served by tab.py — this
 * module types no word and never the broker's name. ggQuery is unchanged.
 *
 * 📌 Trader tag (2026-10-27, BUILD_SPEC26 §3.4). Ajay: "Add them to Gajjals, they are pretty good". The names a tracked
 * trader flagged for this tab posted join the scan as candidates; every row / tile type gains the SERVED `trader_text`
 * (tab / ledger via trader_names.text_for — served to EVERY viewer, null when untagged) and the strip the SERVED
 * `trader_text` / `trader_skip_text` lines. A TAG: nothing hides, filters or counts a row here. This module types no
 * word and no trader's name. UNMEASURED.
 *
 * 🎪 Promo names on Gajjala's scan (2026-10-29, BUILD_SPEC32 D4). Ajay: "should we pull stocks from PROMO circuit by
 * default every day". The day's Promo-circuit names join the scan as candidates (a WATCHLIST feed for GG's rules, never
 * an edge: Promo first-tags read INVERTED); every row / tile type gains the SERVED `promo` / `promo_text` (absent when
 * untagged). A TAG: nothing hides, filters or counts a row here. This module types no word. UNMEASURED.
 *
 * 🚩 Gajjala's 1-minute page (2026-10-27, BUILD_SPEC27 §3.8). Ajay: "Can you create a new page, I would like you to do
 * the same logic of Gajjalas but on 1 min candles please." and "do everything and also add the track record for it from
 * today..". The same board, its own endpoint (components/ggVariant.ts GG_VARIANT_BASE): GgTf gains '1m', GgBoard.tab
 * 'gajjala_1m', and the 1-minute board serves a `variant` block (its title, its honesty line, its frames — every word
 * and every frame SERVED by variant.served_block); parseGgTf takes the allowed frames (the served `variant.tfs`, else
 * GG_TFS — a '1m' never reaches the 5-minute board). Every alert there is recorded in shadow. UNMEASURED.
 *
 * 🧪 Gajjala · Audited (2026-11-01, gg-audited spec §3.8). Ajay: "I would like you to create a new tab for Gajjals when
 * you modifiy with audit of End of day.." "Gajjals-Audited" "So we can keep track of improvements on this tab".
 * GgBoard.tab gains 'gajjala_audited'; the audited board serves `audited` (the 🧪 strip), `held` (A+ held by the
 * audit — listed, never hidden), `audited_compare` (the 🏁 side by side) and a per-tile `gajjala.audit`. A held tile's
 * state is the served 'aplus_held' (GgState stays — an unknown state is a string). The FE types every key below and
 * no rule, number or sentence: all of it is served. `floor_reached` is a COUNT flag, never printed as a verdict.
 * Shadow only. UNMEASURED.
 */
import type { CmAxis, CmEmaBlink, CmTile } from './chartMaps';
import type { ServedVolAvg } from './volumePane';
import type { GgEntryMarks, GgNewMark } from './ggEntryMarks';
import type { GgTapePayload } from '../components/GgEntryTape';
import type { DayRead } from './dayRead';
import type { GgPocBlock } from './ggPoc';

export type GgSetup = 'bull_flag' | 'kiss_fly' | 'horizontal_fade' | 'intraday_vcp' | 'reversal_squeeze';
export type GgSub = 'all_strategies' | GgSetup | 'divergence' | 'diverging' | 'high_si' | 'poc' | 'premarket' | 'postmarket' | 'playbook' | 'potential' | 'track_record'
  /* 🅰️ 2026-12-13 (spec ptag §3.3): the past-A+ page's sub — OFF the 🚩 strip (never in GG_SUBS / SUB_KEYS, so parseGgSub
   * still lands it on the default sub); only the 🅰️ tab asks for it, through GajjalaBoard's lockSub. */
  | 'past_aplus'
  /* 🎓 2026-12-13 (spec stockfessor §3.8 WP-6): the Stock Fessor page's sub — OFF the 🚩 strip like 🅰️ (never in GG_SUBS /
   * SUB_KEYS, so `?tab=gajjala&sub=stockfessor` still lands on the default sub); only the 🎓 tab asks for it (lockSub). */
  | 'stockfessor';
export type GgTf = '1m' | '5m' | '15m';
export type GgState = 'aplus' | 'triggered' | 'stopped' | 'forming' | 'partial' | 'invalid' | 'none';

/** URL params. `focus` is the house FOCUS_PARAM (lib/growthArrivals). */
export const GG_SUB_PARAM = 'sub';
export const GG_TF_PARAM = 'tf';
export const GG_SORT_PARAM = 'sort';
/** 🏁 the Track record day picker (the served `spans` keys) — rides only when set. */
export const GG_SPAN_PARAM = 'span';
/** 🕰️ the 🏁 view toggle (the served `views.items` keys) — FE-only, never sent on the GET (DECISIONS11 D3). */
export const GG_VIEW_PARAM = 'view';
/** The served `views.items` key of the 🕰️ entries timeline (tape.VIEWS[1][0]) — the default view rides no param. */
export const GG_VIEW_TIMELINE = 'timeline';
/** ✅ / ❌ the 🏁 category chips (the served `categories[].key`, == ledger.CATEGORY_PARAM) — FE-only, never sent on the GET
 *  (DECISIONS11 D11); the first served key (ledger.CATEGORY_KEYS[0], "all") rides no param. */
export const GG_CAT_PARAM = 'cat';
/** 🎯 the 🏁 A+ filter chip (the served `kinds[].key`, == ledger.KIND_PARAM) — FE-only, never sent on the GET (ggQuery has
 *  no kind; BUILD_SPEC25 §3.4); the first served key (ledger.KIND_KEYS[0], "all") rides no param. */
export const GG_KIND_PARAM = 'kind';
export const GG_DEFAULT_SUB: GgSub = 'bull_flag';
export const GG_TFS: ReadonlyArray<GgTf> = ['5m', '15m'];
/** Every frame a GgTf can name (the type's members) — a served `variant.tfs` entry outside it is dropped.
 *  2026-10-27 (critic finding 5): exported as GG_TF_ALL so a variant page parses its `tf` deep link before its
 *  first board lands (the server ignores a tf outside its own v.tfs). */
export const GG_TF_ALL: ReadonlyArray<GgTf> = ['1m', '5m', '15m'];
const GG_TF_KEYS: ReadonlySet<string> = new Set<string>(GG_TF_ALL);

/** The fallback sub strip — == backend chart_maps/gajjala/constants.SUBS
 *  (DECISIONS order), contract-pinned. The SERVED `subs` (with counts) wins. */
export const GG_SUBS: ReadonlyArray<{ key: GgSub; emoji: string; label: string }> = [
  /* 📋 2026-11-13 Ajay "Call all strategies" — the table sub, FIRST (== constants.SUBS[0], GG5 only; the 1-min / 🧪 / 🥇
   * fallback strips filter it off — GajjalaBoard). */
  { key: 'all_strategies', emoji: '\u{1F4CB}', label: 'All strategies' },
  { key: 'bull_flag', emoji: '\u{1F6A9}', label: 'Bull Flag' },
  { key: 'kiss_fly', emoji: '\u{1F48B}', label: 'EMA Kiss & Fly' },
  { key: 'horizontal_fade', emoji: '➖', label: 'Horizontal Fade' },
  { key: 'intraday_vcp', emoji: '\u{1F300}', label: 'Intraday VCP' },
  { key: 'reversal_squeeze', emoji: '\u{1F3BE}', label: 'Reversal Squeeze' },
  /* 🧨 2026-11-18 Ajay "Can you add a tab for in in Gajjals 5 min please" — the Divergence record sub, right after 🎾
   * (== constants.SUBS, GG5 only; the 1-min / 🧪 / 🥇 fallback strips filter it off — GajjalaBoard). */
  { key: 'divergence', emoji: '\u{1F9E8}', label: 'Divergence' },
  /* 🌱 2026-11-18 Ajay "For the divergence thing create a separate tab that are potentially diverging with uptrend and volume
   * breakout." — the forming read sub, right after 🧨 (== constants.SUBS, GG5 only; the 1-min / 🧪 / 🥇 fallback strips
   * filter it off — GajjalaBoard). */
  { key: 'diverging', emoji: '\u{1F331}', label: 'Diverging' },
  /* 🩳 2026-11-23 Ajay "Can you create a tab similarly like Divergent with high charging tested, SHO tag, and low floats
   * similar to what we've done in Divergent tab under Gazilla?" [voice typing: "high charging tested" = high short interest,
   * "Gazilla" = Gajjala] — the High SI sub, right after 🌱 (== constants.SUBS, GG5 only; the 1-min / 🧪 / 🥇 fallback strips
   * filter it off — GajjalaBoard). */
  { key: 'high_si', emoji: '\u{1FA73}', label: 'High SI' },
  /* 🎯 2026-11-28 Ajay "Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track
   * them on the SI tab stocks only.." — the POC tracker sub, right after 🩳 (== constants.SUBS, GG5 only; the 1-min / 🧪 /
   * 🥇 fallback strips filter it off — GajjalaBoard). */
  { key: 'poc', emoji: '\u{1F3AF}', label: 'POC' },
  { key: 'premarket', emoji: '☀️', label: 'Premarket' },
  { key: 'postmarket', emoji: '\u{1F319}', label: 'Post-market' },
  { key: 'playbook', emoji: '\u{1F4D3}', label: 'Playbook' },
  { key: 'potential', emoji: '\u{1F9E0}', label: 'Potential' },
  { key: 'track_record', emoji: '\u{1F3C1}', label: 'Track record' },
];
const SUB_KEYS = new Set<string>(GG_SUBS.map((s) => s.key));
/** 📋 the All strategies table sub (== backend constants.TABLE_SUB = SUBS[0][0]) — the ONE FE spelling. */
export const GG_TABLE_SUB: GgSub = 'all_strategies';
/** 🧨 the Divergence record sub (== backend constants.DIVERGENCE_SUB, 2026-11-18) — the ONE FE spelling. GG5 only. */
export const GG_DIVERGENCE_SUB: GgSub = 'divergence';
/** 🌱 the Diverging forming-read sub (== backend constants.DIVERGING_SUB, 2026-11-18) — the ONE FE spelling. GG5 only. */
export const GG_DIVERGING_SUB: GgSub = 'diverging';
/** 🩳 the High SI sub (== backend constants.HIGH_SI_SUB, 2026-11-23) — the ONE FE spelling. GG5 only. */
export const GG_HIGH_SI_SUB: GgSub = 'high_si';
/** 🎯 the POC tracker sub (== backend constants.POC_SUB, 2026-11-28) — the ONE FE spelling. GG5 only. */
export const GG_POC_SUB: GgSub = 'poc';
/** 🅰️ the past-A+ page's sub (== backend constants.PAST_APLUS_SUB, 2026-12-13) — the ONE FE spelling. GG5 only, OFF the strip:
 *  not in GG_SUBS, so `?tab=gajjala&sub=past_aplus` still resolves to the default sub (the 🅰️ tab locks the board to it). */
export const GG_PAST_APLUS_SUB: GgSub = 'past_aplus';
/** 🎓 the Stock Fessor page's sub (== backend constants.STOCKFESSOR_SUB == stockfessor.rules.SF_SUB, 2026-12-13) — the ONE FE
 *  spelling. GG5 only, OFF the strip: not in GG_SUBS, so `?tab=gajjala&sub=stockfessor` resolves to the default sub (the 🎓 tab
 *  locks the board to it). Shadow — nothing rings. UNMEASURED. */
export const GG_STOCKFESSOR_SUB: GgSub = 'stockfessor';

/** The five setup subs (== backend constants.SETUPS, test-pinned) — the only
 *  subs that carry a 🧠 strip (☀️ / 🌙 / 📓 / 🧠 never do, BUILD_SPEC4 §3.9 (c)). */
export const GG_SETUPS: ReadonlyArray<GgSetup> = ['bull_flag', 'kiss_fly', 'horizontal_fade', 'intraday_vcp', 'reversal_squeeze'];
const SETUP_KEYS = new Set<string>(GG_SETUPS);
export const isGgSetup = (s: unknown): s is GgSetup => typeof s === 'string' && SETUP_KEYS.has(s);

/** 📋 The chips the card's head row prints, so PatternChart skips its own
 *  copies (the EmaFramesBoard precedent — no chip printed twice). */
export const GG_OUTER_CHIPS = ['growth', 'short', 'explosive', 'enterable', 'analyst'] as const;

/** Ajay's own words for the three "listed, never A+, never pushed" reads
 *  (DECISIONS 2026-10-13: K4a "long flag", K5a "near-kiss", VCP "B — imperfect").
 *  FALLBACK ONLY — the served `variant_label` / `grade_label` wins. */
export const GG_VARIANT_LABEL: Readonly<Record<string, string>> = {
  // long_flag: band empty since 2026-10-18 (DECISIONS13 D1/D4, K4_BF_LONG_FLAG_MAX = None) — a fallback word for older payloads; HIS CALL Q3 to drop.
  long_flag: 'long flag', near_kiss: 'near-kiss',
};
export const GG_GRADE_LABEL: Readonly<Record<string, string>> = { B: 'B — imperfect' };

export type GgCriterion = { key: string; label: string; ok: boolean | null; value?: string | null; need?: string | null };

/** A chip as the server sends it: its text, or an object carrying `text`
 *  (the context FloatRead does), or null when there is nothing to say. */
export type GgChipValue = string | { text?: string | null } | null | undefined;

export type GgChips = {
  float?: GgChipValue;
  rotation?: GgChipValue;
  halts?: GgChipValue;
  psych?: GgChipValue[] | null;
  squeeze_history?: GgChipValue;
  change_pct?: number | string | null;
  volume?: number | string | null;
  vol_src?: string | null;
  session_badge?: GgChipValue;
  first15?: boolean | string | null;
  /** DECISIONS R2-5: more than 3 red closes = he waits — a chip, never a gate. */
  red_closes?: GgChipValue;
  /** DECISIONS R2-6: this setup on this name was stopped earlier today. */
  stopped_earlier?: GgChipValue;
  /** 🔄 2026-10-15 (W7): "read at the HH:MM ET pass" — this card's read is older than the latest pass. */
  read_at?: GgChipValue;
  /** DECISIONS: a listing with no reference type yet is labelled "type unknown". */
  instrument?: GgChipValue;
  /** Outside regular hours: his limit-orders / less-size line (S8 1:16:35). */
  outside_rth?: GgChipValue;
  float_suspect?: GgChipValue;
  flag_k?: GgChipValue;
  /** 💧 2026-11-11 (entry spec §3.6, proposal #4): the served 💧 marker (tab.VOL_DRIED_TEXT, the k3_vol row met) — present only
   *  when the read's k3_vol row is met on a live state; absent → no pill. An indicator: no order, no gate, no push. */
  vol_dried?: GgChipValue;
  /** 🕐 2026-11-27 (spec sicheck §3.6 D4, K-3): the served `{"text": "as of HH:MM"}` — the row did not qualify on the
   *  shown pass, so its volume is that old. ABSENT when the row is the shown pass's own → no chip. */
  row_asof?: GgChipValue;
};

export type GgRead = {
  setup: GgSub;
  state: GgState | string;
  state_label: string;
  frame?: GgTf | string;
  ready?: boolean;
  broke?: boolean;
  trigger?: number | null;
  stop?: number | null;
  risk_pct?: number | null;
  /** ⚡ 2026-11-11 (entry spec §3.2, DECISION B): the card's plan line, SERVED by tab.plan_text — "Entry above T · stop S ·
   *  risk r%" on an entry read, "trigger T · stop S · risk r%" otherwise; null / absent → no plan line. The FE composes none. */
  plan_text?: string | null;
  entry_bar_t?: string | null;
  criteria?: GgCriterion[];
  missed?: string[];
  unjudged?: string[];
  grade?: string | null;
  grade_label?: string | null;
  variant?: string | null;
  variant_label?: string | null;
  chips?: GgChips;
  listed?: { since?: string | null; last_qualified?: string | null; day_n?: number | null; text?: string | null } | null;
  premarket?: { text?: string | null; carry_text?: string | null; off_pm_high_text?: string | null } | null;
  postmarket?: { text?: string | null; checked_text?: string | null; exhaustion_text?: string | null } | null;
  /** 🧠 sub tiles only: why this card is on the roll-up (§3.9 (b), W12). */
  potential?: GgPotentialTile | null;
  /** 🧪 2026-11-01: the audit block — the audited board only (absent on 🚩 Gajjala's / 1-min). Served; the FE composes none. */
  audit?: GgAudit | null;
  /** 🧭 2026-11-11: the setups this stock passed through (backend stages.by_symbol / for_tile) — absent when none. */
  stages?: GgStages | null;
  /** ⏸ 2026-11-12: the served no-breakout / breakout line (backend breakout_state.block) — absent when no line. */
  breakout?: GgBreakout | null;
  /** 🔀 2026-11-15: the served 9 / 21 EMA cross words of the card's drawn frame (backend tab.ema_cross_block, ➖ Fade
   *  cards only) — absent when the frame has no cross. The chart marks come as `markers` (kind ema_cross_up / _dn). */
  ema_cross?: GgEmaCross | null;
  /** 📶 2026-11-15 (Ajay: "There is a concept of 3 bases and climax run can you bake that in to the app please" · "I need
   *  that tracked in to Gajjala's"): the served base-count block (backend run_bases.card_block — GG verified rule E6, the
   *  definition is Cheetah's, UNMEASURED, information only). Absent / null when the current run has no base. The FE prints
   *  `text` verbatim with `title` on hover; it composes no word. */
  run_bases?: GgRunBases | null;
  /** 🧘 2026-11-27 (spec gglike §3.8): the served GG-like block of this card (gg_like.served — incl. `keep`); parsed by
   *  lib/ggLike.parseGgLike, never read raw. Absent when the card is not judged. */
  gg_like?: unknown;
};

/* ---- 📶 Base count (2026-11-15) — every word SERVED; the FE types none. ---- */
/** The card block: the current run's base number `n`, its `state` (forming / broke / stalled), the served line `text`,
 *  the served hover `title` (GG's quotes + the definition) and the counted `frame`. */
export type GgRunBases = { n?: number | null; state?: string | null; text?: string | null; title?: string | null;
  frame?: string | null };

/** 📶 The card line of a served base-count block: its `text` and `title` (both trimmed). No block / no text → null
 *  (nothing printed); a missing / blank title → "" (no hover). Any other served key is ignored. */
export function ggRunBasesLine(x: GgRunBases | null | undefined): { text: string; title: string } | null {
  const text = x && typeof x.text === 'string' ? x.text.trim() : '';
  if (!text) return null;
  const title = typeof x?.title === 'string' ? x.title.trim() : '';
  return { text, title };
}

/* ---- 🔀 9 / 21 EMA cross (2026-11-15) — every word SERVED; the FE types none. ---- */
/** One cross of the drawn frame: its bar stamp, direction ("up" | "down") and the served sentence. */
export type GgEmaCrossItem = { t?: string | null; dir?: string | null; text?: string | null };
/** The card block: the LATEST cross on top-level (`dir`, `text`) + every cross of the session (`crosses`). */
export type GgEmaCross = { tf?: string | null; dir?: string | null; text?: string | null; crosses?: GgEmaCrossItem[] | null };

/** 🔀 The card line of a served cross block: its `text` (trimmed) and a tone class from its `dir` ("up" → up, "down"
 *  → down, anything else → no tone). No block / no text → null (nothing printed). */
export function ggEmaCrossLine(x: GgEmaCross | null | undefined): { text: string; tone: 'up' | 'down' | null } | null {
  const text = x && typeof x.text === 'string' ? x.text.trim() : '';
  if (!text) return null;
  const tone = x?.dir === 'up' ? 'up' : x?.dir === 'down' ? 'down' : null;
  return { text, tone };
}

/* ---- ⏸ No-breakout line (2026-11-12, no-breakout spec §3.3) — every word SERVED; the FE types none. ---- */
/** The served block: `head` (bold), `detail` (" · …" parts), `text` = head + detail, `hint` (definitions, on hover). */
export type GgBreakout = { state?: string | null; head?: string | null; detail?: string | null; text?: string | null; hint?: string | null };

/* ---- 🧭 Setup stages (2026-11-11, stages spec §3.4) — every word SERVED; the FE types none. ---- */
/** One step inside a tag: the served word and its ET pass clock (null when the session is not today). */
export type GgStageStep = { stage?: string | null; word?: string | null; at_et?: string | null };
/** One setup the stock passed through in one session; `here` = this card's own setup in the board session. */
export type GgStageTag = {
  setup?: string | null;
  emoji?: string | null;
  label?: string | null;
  here?: boolean | null;
  steps?: GgStageStep[] | null;
  text?: string | null;
};
/** One session's tags, oldest first; `clock` = the steps carry their ET clock (today only). */
export type GgStageGroup = {
  date?: string | null;
  label?: string | null;
  clock?: boolean | null;
  tags?: GgStageTag[] | null;
};
/** The per-card block: served title, hint, the arrow between tags, the groups and the whole chain as one text. */
export type GgStages = {
  title?: string | null;
  hint?: string | null;
  sep?: string | null;
  groups?: GgStageGroup[] | null;
  text?: string | null;
};

/* ---- 🧪 Gajjala · Audited (2026-11-01, gg-audited spec §3.6 / §3.8) — every string and number SERVED. ---- */
/** One rule a read failed: its id and the served why. */
export type GgAuditFail = { id: string; why?: string | null };
/** The per-tile audit block (backend audited_rules.judge, copied by audited_tab.overlay_reads). */
export type GgAudit = {
  aplus?: boolean | null;
  original_aplus?: boolean | null;
  rules?: string[] | null;
  passed?: string[] | null;
  failed?: GgAuditFail[] | null;
  /** The frame the rules were judged on (the read's own). */
  frame?: string | null;
  values?: Record<string, Record<string, unknown> | null> | null;
  text?: string | null;
  version?: number | null;
  /** 🧪 K3S (2026-11-09): the admit rule's id when THIS tab admitted a read 🚩 reads 'broke — not A+'; null otherwise. */
  admit?: string | null;
};
/** One served registry row of the 🧪 strip (audited_rules.registry_rows) — words only. */
export type GgAuditedRegistryRow = {
  id: string;
  name?: string | null;
  rule?: string | null;
  params_text?: string | null;
  source_text?: string | null;
  since?: string | null;
  status?: string | null;
  status_text?: string | null;
  verdict?: string | null;
  verdict_text?: string | null;
  changes_text?: string | null;
  applies?: boolean | null;
  note?: string | null;
  /** "filter" | "exit" | "admit" (audited_rules.KINDS, 2026-11-01; "admit" 2026-11-09) — a word, never printed as a number. */
  kind?: string | null;
};
/** The 🧪 strip block (audited_tab.audited_block). */
export type GgAuditedBlock = {
  title?: string | null;
  registry?: GgAuditedRegistryRow[] | null;
  on_ids?: string[] | null;
  lane_only_text?: string | null;
  unmeasured_text?: string | null;
  process_text?: string | null;
  pass?: {
    at_et?: string | null; ok?: boolean | null; n_read?: number | null; n_aplus_original?: number | null;
    n_aplus_audited?: number | null; n_held?: number | null; text?: string | null;
  } | null;
  stale?: boolean | null;
  stale_text?: string | null;
  unaudited?: { n?: number | null; text?: string | null } | null;
  /** 🧪 K3S (2026-11-09, audited_tab.audited_block from state.k3s_session): today's admit pass counts as served; the FE
   *  prints ONLY `text` (null when nothing was a candidate or the key is absent). */
  admitted?: {
    n?: number | null; rang?: number | null; held?: number | null; candidates?: number | null;
    k11_refused?: number | null; placebo_a?: number | null; text?: string | null;
  } | null;
};
/** A held row = the 🎯 A+ row shape + the rules that held it (audited_tab.held_block). */
export type GgHeldRow = GgAplusRow & { held_by?: GgAuditFail[] | null; audit_text?: string | null; admit?: string | null };
/** The held section (audited_tab.held_block). */
export type GgHeldBlock = { title?: string | null; rows?: GgHeldRow[] | null; empty_text?: string | null; note?: string | null };
/** One side of the 🏁 compare (original / audited). */
export type GgAuditedSide = {
  key: string; label?: string | null; n?: number | null; filled?: number | null; win?: number | null; loss?: number | null;
  open_flat?: number | null; unfilled?: number | null; mean_r?: number | null; win_pct?: number | null; text?: string | null;
};
export type GgAuditedTally = { n?: number | null; win?: number | null; loss?: number | null };
/** One side of a 🧪 per-rule row (audited_tab._per_rule): `with` the rule, or `other` = held by it / GG's math on the
 *  same rows. Every number is a COUNT as served; `text` is the served sentence and the ONLY thing the FE prints. */
export type GgAuditedPerRuleSide = {
  label?: string | null; n?: number | null; win?: number | null; loss?: number | null; unfilled?: number | null;
  open_flat?: number | null; pending?: number | null; no_original?: number | null; mean_r?: number | null;
  text?: string | null;
};
/** One 🧪 per-rule row (audited_tab._per_rule, 2026-11-01). `fired_alone` (T4 only) and `tie_held` (T1 only) are
 *  already inside the served `other.text` — never recomposed by the FE. */
export type GgAuditedPerRuleRow = {
  key: string; id?: string | null; name?: string | null; kind?: string | null; label?: string | null;
  with?: GgAuditedPerRuleSide | null; other?: GgAuditedPerRuleSide | null; not_judged?: number | null;
  fired_alone?: number | null; tie_held?: number | null; delta_text?: string | null; text?: string | null;
};
/** The 🏁 compare block (audited_tab.compare_block). `floor_reached` is a COUNT flag (entry weeks ≥ the lab's floor) —
 *  never a verdict, never printed; `unmeasured_text` is ALWAYS the served words. */
export type GgAuditedCompare = {
  title?: string | null;
  honesty?: string | null;
  span?: string | null;
  sides?: GgAuditedSide[] | null;
  held?: {
    n?: number | null; win?: number | null; loss?: number | null; open_flat?: number | null; unfilled?: number | null;
    no_original?: number | null; mean_r?: number | null; text?: string | null;
    rows?: { date?: string | null; symbol: string; setup?: string | null; setup_label?: string | null; held_by?: string[] | null;
             outcome?: string | null; outcome_text?: string | null; text?: string | null }[] | null;
  } | null;
  recon?: {
    original_only?: number | null; audited_only?: number | null; both?: number | null;
    /** 🧪 K3S (2026-11-09): admitted rang ids with NO 🚩 row — a COUNT, never printed by the FE. */
    admitted?: number | null; text?: string | null;
  } | null;
  /** 🧪 K3S (2026-11-09, audited_tab.compare_block): A+ this tab admitted that 🚩 read 'broke — not A+'. The FE prints
   *  `title`, `text`, `held_by_text` and each row's `text` verbatim — `mean_r` and every count are never formatted here. */
  admitted?: {
    title?: string | null; n?: number | null; rang?: number | null; held?: number | null; filled?: number | null;
    win?: number | null; loss?: number | null; unfilled?: number | null; pending?: number | null; mean_r?: number | null;
    same_day_original?: number | null; held_by_counts?: Record<string, number> | null; held_by_text?: string | null;
    text?: string | null;
    rows?: {
      date?: string | null; symbol: string; setup?: string | null; setup_label?: string | null; rule?: string | null;
      kind?: string | null; held_by?: string[] | null; outcome?: string | null; outcome_text?: string | null;
      dup_of?: string | null; original_same_day?: boolean | null; text?: string | null;
    }[] | null;
  } | null;
  /** 🧪 Rule by rule (2026-11-01, replaces the held-only `by_rule`): ONE row per ON rule, every sentence served. */
  per_rule?: GgAuditedPerRuleRow[] | null;
  per_rule_title?: string | null;
  by_rule_note?: string | null;
  by_day?: { date: string; label?: string | null; original?: GgAuditedTally | null; audited?: GgAuditedTally | null;
             held?: GgAuditedTally | null; text?: string | null }[] | null;
  entry_weeks?: number | null;
  floor_weeks?: number | null;
  floor_reached?: boolean | null;
  unmeasured_text?: string | null;
};

/* ---- 🧠 Potential + 📈 Track (2026-10-15, BUILD_SPEC4 §3.9) — every string SERVED. ---- */
export type GgPotentialKind = 'armed' | 'building';
/** One of GG's tells — a badge, never a gate; `cite` = his timestamped words. */
export type GgTell = { key: string; text: string; cite?: string | null };
/** One row of a setup sub's 🧠 strip; `text` is the whole served line (W9). */
export type GgPotentialRow = {
  symbol: string;
  setup: GgSetup | string;
  kind: GgPotentialKind | string;
  kind_label: string;
  trigger?: number | null;
  stop?: number | null;
  risk_pct?: number | null;
  reason?: string | null;
  first_seen_et?: string | null;
  again?: boolean;
  tells?: GgTell[];
  href?: string | null;
  text: string;
  /** 🚫 the served tag (tab.BROKER_FLAG_TEXT) when the name is on his list — owner only; null / absent → no chip. */
  broker_text?: string | null;
  /** 📌 the served trader tag (trader_names.text_for) — every viewer; null / absent → no chip. */
  trader_text?: string | null;
  /** 🎪 2026-10-29: the served Promo-circuit tag (promo_names) — every viewer; absent → no chip. */
  promo?: boolean | null;
  promo_text?: string | null;
};
export type GgPotentialStrip = {
  title: string;
  text?: string | null;
  counts?: { armed?: number; building?: number; today?: number } | null;
  rows: GgPotentialRow[];
  empty_text?: string | null;
};
export type GgPotentialTile = {
  kind: GgPotentialKind | string;
  kind_label: string;
  setup: GgSetup | string;
  setup_label?: string | null;
  first_seen_et?: string | null;
  again?: boolean;
  tells?: GgTell[];
  also?: { setup: string; label: string }[];
  text: string;
};
export type GgTrackRow = {
  symbol: string;
  setup: GgSetup | string;
  setup_label?: string | null;
  first_seen_et?: string | null;
  first_kind?: GgPotentialKind | string | null;
  first_kind_label?: string | null;
  first_px?: number | null;
  first_trigger?: number | null;
  first_stop?: number | null;
  last_state?: string | null;
  last_state_text?: string | null;
  last_px?: number | null;
  move_pct?: number | null;
  move_text?: string | null;
  vs_trigger_pct?: number | null;
  vs_trigger_text?: string | null;
  /** "📲 sent 09:21 ET" / "held: …" — incl. AMENDMENTS4 D9's "held: joined mid-session: tracking, not ringing". */
  push_text?: string | null;
  /** "🎯 entry sent 10:36 ET" — 🎯 served by tab._track_row — the FE composes none (2026-10-16, DECISIONS10 D4);
   *  null when no live A+ entry rang for this (symbol, setup, session). */
  entry_text?: string | null;
  /** ⚡ 2026-11-11 (entry spec §3.1): "⚡ break rang HH:MM:SS ET" / "… (shadow)" — SERVED by tab._track_row
   *  (break_watch.track_text); null / absent → nothing. */
  brk_text?: string | null;
  /** ⏸ 2026-11-12: the served breakout word for today's row (backend breakout_state.row_block) — absent → nothing. */
  breakout?: GgBreakout | null;
  graveyard_on?: string | null;
  timeline?: { at_et?: string | null; text: string }[];
  text: string;
  href?: string | null;
  /** 🚫 the served tag — owner only; null / absent → no chip. */
  broker_text?: string | null;
  /** 📌 the served trader tag (trader_names.text_for) — every viewer; null / absent → no chip. */
  trader_text?: string | null;
  /** 🎪 2026-10-29: the served Promo-circuit tag (promo_names) — every viewer; absent → no chip. */
  promo?: boolean | null;
  promo_text?: string | null;
};
export type GgTrackBlock = { date?: string; label?: string; title?: string | null; n?: number;
                             armed_n?: number; building_n?: number; pushed_n?: number;
                             rows: GgTrackRow[]; more_n?: number | null };
export type GgTrack = {
  title: string;
  unmeasured?: string | null;
  empty_today?: string | null;
  today?: GgTrackBlock | null;
  yesterday?: GgTrackBlock | null;
};
/** 👀 ☀️ / 🌙 names with no potential in any setup — display only, never pushed. */
export type GgWatch = { text: string; symbols: { symbol: string; href: string; broker_text?: string | null;
  /** 📌 the served trader tag — every viewer; null / absent → no chip. */
  trader_text?: string | null;
  /** 🎪 2026-10-29: the served Promo-circuit tag — every viewer; absent → no chip. */
  promo?: boolean | null; promo_text?: string | null }[] };

/* ---- 🏁 Track record (2026-10-16, BUILD_SPEC9 §3.8 / §3.11) — every string SERVED; `state` is a CSS hook only. ---- */
/** `no_risk` = trigger equal to the stop on the alert (AMENDMENTS9 E4) — listed, never counted. `no_time` = no
 *  alert time on the row (E3) — listed, never graded. */
export type GgTrState = 'win' | 'loss' | 'open' | 'flat' | 'no_entry' | 'no_plan' | 'no_risk' | 'no_time' | 'pending' | 'split';
export type GgTrCell = { state: GgTrState | string; text: string; sub_text?: string | null; provisional?: boolean };
export type GgTrRow = { key: string; id?: string; date: string; symbol: string; setup: string; setup_label: string;
  kind: string; line: 'live' | 'shadow' | string; kind_text: string; at_et?: string | null; at_text: string;
  /** E1 served session chip ("rang pre" / "rang RTH" / "rang AH"); E4 served "thin R" chip — null when none. */
  rang_text?: string | null; thin_text?: string | null;
  trigger?: number | null; stop?: number | null; fill_px?: number | null; plan_text: string; note?: string | null;
  href?: string | null; same: GgTrCell; next: GgTrCell;
  /** ✅ / ❌ the row's served category (ledger.bucket_of — one of ledger.BUCKETS) and its served words (DECISIONS11 D11).
   *  `bucket` is also the row's tint hook (ggTrRowClass); `bucket_text` feeds the category chips. */
  bucket?: string | null; bucket_text?: string | null;
  /** ✅ / ❌ 2026-10-27 (HIS CALL Q11 answered by his word — F13 reversed): the served flag DRAWN in the Ticker cell on
   *  win / loss rows (ledger.FLAG_BUCKETS); null / absent on every other row → no chip. */
  flag_text?: string | null;
  /** D12 the served loss facts (ledger.loss_text) — a string on bucket "loss" rows only, else null. */
  loss_text?: string | null;
  /** ⏪ the served replayed chip (ledger.REPLAY_CHIP / REPLAY_CHIP_UNGATED) — null on the live / shadow lines. */
  replay_text?: string | null;
  /** 🚫 the served tag (ledger.served_block via the tab's callable) — owner only; null / absent → no chip. */
  broker_text?: string | null;
  /** 📌 the served trader tag (ledger served row, trader_names.text_for) — null on an untagged or replayed row. */
  trader_text?: string | null;
  /** 🎪 2026-10-29: the served Promo-circuit tag (ledger served row) — absent on an untagged row. */
  promo?: boolean | null; promo_text?: string | null;
  /** 🧪 (2026-11-05, gg-track-parity) the served audit call on this 🚩 A+ row — served by audited_tab.track_block on the
   *  🧪 Gajjala · Audited 🏁 only, under the served head key "audit"; drawn by TrRowCells' default branch (TrCell).
   *  `state` (passed / held / not_judged / not_read) is a CSS hook only; absent on 🚩 / 1-min rows. */
  audit?: GgTrCell | null;
  /** 📶 2026-11-15: the served base-count chip of the claim at its entry bar (ledger BASE_TEXT "📶 base n" /
   *  BASE_FORMING_TEXT "📶 base n forming") — absent when the claim carries no count or n is 0 and not forming. */
  base_text?: string | null;
  /** 🧘 2026-11-27 (spec gglike §3.8): the served row chip (gg_like.row_chip — verdict / chip / tone / title / source);
   *  absent when the row carries no block. */
  gg_like?: unknown;
  /** 🔁 One count per stock per day (2026-11-02, Ajay: "make sure you are not accounting for duplicates of the same stock
   *  as winner unless it did the same pattern again and met all the criteria on the same day"): `dup_of` = the id of the
   *  counted row this one duplicates (ledger.dedupe_trades), `dup_text` = its served 🔁 chip; null / absent on a counted
   *  row. A duplicate is listed, never counted; it serves no ✅ / ❌ flag. */
  dup_of?: string | null; dup_text?: string | null };
/** ✅ / ❌ one served chip: `text` carries the ROW count (and " +r ⏪" when replayed rows share the bucket — F13);
 *  `n` / `n_replayed` are the served numbers (the FE prints `text` only, never composes a count). */
export type GgTrCategory = { key: string; text: string; n: number; n_replayed?: number | null };
export type GgTrDay = { date: string; label: string; rows: GgTrRow[]; more_n?: number | null };
export type GgTrackRecord = { title: string; rule_label?: string | null; rule_text?: string | null; honesty?: string | null; span: string;
  spans: { key: string; label: string }[]; heads: { key: string; label: string }[];
  /** 🧠 the served count lines — null on the 🧪 🏁 (2026-11-05: no 🧠 row on that tab, HIS CALL #29 default). */
  counts_text?: { same: string; next: string } | null; shadow_text?: string | null;
  /** 🎯 the live A+ entries' own line (ledger.served_block, AMENDMENTS10 F3 — never pooled with the 🧠 %); served,
   *  null when no live A+ entry is on the span (2026-10-16). */
  entries_text?: string | null; today_text?: string | null;
  days: GgTrDay[]; more_text?: string | null; empty_text?: string | null; grade_at_et?: string | null;
  /** 🕰️ the served view toggle (tape.views_block(), DECISIONS11 D3); absent on an older API → no toggle. */
  views?: GgTrViews | null;
  /** ✅ / ❌ the served chips over the rows shown (ledger.served_block, DECISIONS11 D11 / AMENDMENTS11 F6) — the list
   *  view's and the 🕰️ timeline's own (its kinds only); absent on an older API → no chip row, every row. */
  categories?: GgTrCategory[] | null; categories_timeline?: GgTrCategory[] | null;
  category_param?: string | null; category_empty_text?: string | null;
  /** ⏪ the served replayed line + its caveat line (DECISIONS11 D5) — null when no replayed row is on the span. */
  replayed_text?: string | null; replayed_note?: string | null;
  /** 🎯 the served A+ filter chips (ledger._kinds — ROW counts inside the served text, never a %), the param name and the
   *  served empty line; absent on an older API → no chip row, every row (BUILD_SPEC25 §3.4). */
  kinds?: GgTrKind[] | null; kind_param?: string | null; kind_empty_text?: string | null;
  /** 🎯 the ✅ / ❌ chips over the A+ rows only (ledger._categories(aplus rows)) — the chips while 🎯 is on. */
  categories_aplus?: GgTrCategory[] | null;
  /** 🎯 the served A+ block (ledger.aplus_block): its own capped rows, pooled counts, sentences and the three charts. */
  aplus?: GgTrAplus | null;
  /** ✅ wins first (2026-10-27): the served sort chips (ledger._sorts), the param name, the served default key and the
   *  served bucket order the FE sorts by (ledger.BUCKETS); absent on an older API → no chips, the served order. */
  sorts?: GgTrSort[] | null; sort_param?: string | null; sort_default?: string | null;
  /** 🔁 (2026-11-02) the served duplicate counts per count line (ledger.served_block) — absent on an older API. */
  dup_counts?: Record<string, number> | null;
  /** 🧘 2026-11-27 (spec gglike §3.7): the served GG-like-vs-not counts fold (gg_like_track.split_block) — GG5 only; null on
   *  a fault, absent on an older API → no fold. */
  gg_like_split?: { label?: string | null; title?: string | null; lines?: string[] | null; note?: string | null } | null;
  bucket_order?: string[] | null };
/** ✅ one served sort chip: `bucket_sort` says whether it orders the rows by the served `bucket_order` (a boolean —
 *  the FE types no sort key); false / absent = the served order. */
export type GgTrSort = { key: string; label: string; bucket_sort?: boolean | null };
/** 🎯 one served A+ filter chip (`track_record.kinds[]` — NOT `views.kinds`, which is a list of row kinds). */
export type GgTrKind = { key: string; text: string; n: number; n_replayed?: number | null };
/** 🎯 one served chart item (ledger._aplus_cell items): `key` is a CSS hook, `label` / `text` are served words. */
export type GgTrApItem = { key: string; label: string; n: number; text: string };
/** 🎯 one served chart cell (ledger._aplus_cell): every number and sentence served; the FE draws geometry only. */
export type GgTrApCell = { total: number; decided: number; pct: number | null; loss_pct: number | null; pct_text: string;
  text: string; short_text: string; items: GgTrApItem[] };
/** 🎯 one served by-setup row / by-day column — a cell per horizon. 🥇 (2026-11-02): Luk's block serves its one
 *  horizon under its own key (`exit`), so the cell keys are the SERVED horizon keys (GajjalaAplusCharts reads by key). */
export type GgTrApGroup = { key: string; label: string; same?: GgTrApCell; next?: GgTrApCell; [h: string]: unknown };
export type GgTrApChart =
  | { key: 'outcomes'; title: string; bars: (GgTrApCell & { key: string; label: string })[] }
  | { key: 'by_setup'; title: string; rows: GgTrApGroup[] }
  | { key: 'by_day'; title: string; cols: GgTrApGroup[] };
/** 🎯 ledger.aplus_block — always served beside the 🏁 list; `days` = its OWN capped A+ rows (the built row dicts). */
export type GgTrAplus = { title: string; total: number; n_sent: number; n_shadow: number;
  /** 🔁 (2026-11-02) the duplicates left out of the block's counts; 🥇 / 🚩 counts + lines are keyed by the SERVED
   *  horizon keys (🚩 same / next, 🥇 exit) — the FE prints a line per served horizon key only. */
  n_dup?: number | null;
  counts: Record<string, Record<string, number | null>>;
  counts_text: Record<string, string | null> | null; split_text?: string | null; replayed_note?: string | null;
  more_text?: string | null; empty_text?: string | null; honesty: string; horizons: { key: string; label: string }[];
  horizon_default: string; charts: GgTrApChart[]; days: GgTrDay[] };
/** 🕰️ tape.views_block() — every label SERVED; `kinds` = the row kinds the timeline lists (the FE picks none itself). */
export type GgTrViews = { param: string; default: string; items: { key: string; label: string }[]; kinds: string[];
  empty_text: string; tape_head: string; tape_toggle: string; tape_toggle_title: string };

/** 🕰️ The timeline view is on: the served toggle offers it AND the URL asks for it (an older API → never). */
export function ggTimelineOn(tr: GgTrackRecord | null | undefined, view: string | null | undefined): boolean {
  return !!tr?.views?.items?.some((i) => i.key === GG_VIEW_TIMELINE) && view === GG_VIEW_TIMELINE;
}

/** ✅ / ❌ a category filter is on: `cat` is a SERVED chip key other than the first (the first = ledger.CATEGORY_KEYS[0],
 *  "all"). No served chips (an older API), a null / unknown `cat` → off (every row). */
export function ggCatOn(cat: string | null | undefined, cats: GgTrCategory[] | null | undefined): boolean {
  const keys = (cats || []).map((c) => (c && typeof c.key === 'string' ? c.key : null));
  return !!cat && keys.length > 1 && keys.indexOf(cat) > 0;
}

/** ✅ / ❌ the served days filtered client-side by the SERVED row `bucket` (DECISIONS11 D11): only rows with
 *  `bucket === cat`, a day left empty is dropped; filter off (ggCatOn false: null / "all" = the first served key /
 *  unknown / no served chips) → the days unchanged (the same array). 🔁 (2026-11-02): a duplicate row (served
 *  `dup_of`) is never under a bucket chip — it is not counted there; "📋 all" still lists it. */
export function ggCatDays(days: GgTrDay[], cat: string | null | undefined,
                          cats?: GgTrCategory[] | null): GgTrDay[] {
  if (!ggCatOn(cat, cats)) return days;
  return (days || [])
    .map((d) => ({ ...d, rows: (d.rows || []).filter((r) => !!r && r.bucket === cat && !ggTrIsDup(r)) }))
    .filter((d) => d.rows.length > 0);
}

/** 🎯 the A+ filter is on: `kind` is a SERVED chip key other than the first (ggCatOn's rule — the first =
 *  ledger.KIND_KEYS[0], "all"). No served chips (an older API), a null / unknown `kind` → off (every row). */
export function ggKindOn(kind: string | null | undefined, kinds: GgTrKind[] | null | undefined): boolean {
  const keys = (kinds || []).map((k) => (k && typeof k.key === 'string' ? k.key : null));
  return !!kind && keys.length > 1 && keys.indexOf(kind) > 0;
}

/** 🎯 the rows the list shows: filter off → `days` unchanged (the same array); on → the served `aplus.days` (its OWN
 *  capped A+ rows — the 400-row cap of `days` never cuts them), or none when the block is not served. */
export function ggKindDays(days: GgTrDay[], kind: string | null | undefined, kinds: GgTrKind[] | null | undefined,
                           aplus: GgTrAplus | null | undefined): GgTrDay[] {
  if (!ggKindOn(kind, kinds)) return days;
  return Array.isArray(aplus?.days) ? aplus!.days : [];
}

/** ✅ wins first (2026-10-27): the served sort chip in force — the URL `sort` when it is a served key, else the chip
 *  whose key is the served default; no served chips (an older API) → null = the served order. No key typed here. */
export function ggTrSort(sort: string | null | undefined,
                         tr: Pick<GgTrackRecord, 'sorts' | 'sort_default'> | null | undefined): GgTrSort | null {
  const items = (tr?.sorts || []).filter((s): s is GgTrSort => !!s && typeof s.key === 'string' && s.key !== '');
  if (!items.length) return null;
  const picked = sort ? items.find((s) => s.key === sort) : undefined;
  return picked || items.find((s) => s.key === tr?.sort_default) || null;
}

/** 🔁 (2026-11-02) the row is a served duplicate: `dup_of` is a non-empty string. */
export function ggTrIsDup(r: Pick<GgTrRow, 'dup_of'> | null | undefined): boolean {
  return !!r && typeof r.dup_of === 'string' && r.dup_of.trim() !== '';
}

/** The rows of one served day in the order the chip asks: a bucket sort = a STABLE sort by the row's served `bucket`
 *  position in the served `bucket_order` (a missing / unknown bucket sinks last, served order kept inside a bucket);
 *  any other chip, no chip, or no served order → the rows exactly as served (the same array). 🔁 (2026-11-02): a
 *  duplicate row (served `dup_of`) sinks last under a bucket sort, the served order kept among the duplicates. */
export function ggSortRows(rows: GgTrRow[], item: GgTrSort | null | undefined,
                           order: readonly string[] | null | undefined): GgTrRow[] {
  if (!item || !item.bucket_sort || !Array.isArray(order) || !order.length) return rows;
  const rank = (r: GgTrRow): number => {
    if (ggTrIsDup(r)) return order.length;
    const i = typeof r.bucket === 'string' ? order.indexOf(r.bucket) : -1;
    return i < 0 ? order.length : i;
  };
  return rows.map((r, i) => ({ r, i })).sort((a, b) => rank(a.r) - rank(b.r) || a.i - b.i).map((x) => x.r);
}

/** The row's tint hook (2026-10-27): `gg-tr-row` plus `gg-tr-row-<bucket>` when the row serves a bucket string — a CSS
 *  hook only (gajjala.css tints win / loss); no bucket → the bare class. 🔁 (2026-11-02): plus `gg-tr-row-dup` on a
 *  served duplicate (gajjala.css drops its tint). */
export function ggTrRowClass(r: Pick<GgTrRow, 'bucket' | 'dup_of'> | null | undefined): string {
  const b = r && typeof r.bucket === 'string' ? r.bucket.trim() : '';
  const base = b ? `gg-tr-row gg-tr-row-${b}` : 'gg-tr-row';
  return ggTrIsDup(r) ? `${base} gg-tr-row-dup` : base;
}

/* ---- 🧨 Divergence record (2026-11-18, divergence spec §3.7 / §3.8). Ajay: "yes should do a track recird fir the divergence
 * aftger EMA 9 Cross over bullish". Every word and number is SERVED by divergence_tab.py; the FE types none. A RECORD,
 * never a signal: no alert, no gate, no trade. UNMEASURED. ---- */
/** One served in-sample line: `text` is printed verbatim; the numbers beside it are served for the record only. */
export type GgDivergenceIsLine = { text: string; [k: string]: unknown };
/** A listing with no stored chart (or whose card could not be built) — served as a plain line above the cards. */
export type GgDivergenceChartless = { symbol: string; at_text?: string | null; state_label?: string | null; href?: string | null };
/** 🏁 the Divergence fold — the 🏁 shape on the GgTr* pieces, with its own two count lines (RTH / after hours) and the
 *  OOS words: `oos_progress_text` while the read is sealed, `oos_counts_text` after — whichever is served, printed as
 *  handed. Rows carry their grade cells (entry / exit / gross / net) as served GgTrCells. */
export type GgDivergenceTrack = Omit<GgTrackRecord, 'counts_text'> & {
  counts_text?: { rth?: string | null; ah?: string | null } | null;
  oos_progress_text?: string | null; oos_counts_text?: string | null; is_text?: string | null;
};
export type GgDivergenceBlock = {
  title?: string | null; ask_text?: string | null; rule_label?: string | null; rule_text?: string | null;
  honesty?: string | null;
  is_line?: { rth?: GgDivergenceIsLine | null; ah?: GgDivergenceIsLine | null } | null;
  oos_text?: string | null; oos_sessions?: string[] | null; oos_spec_sha256?: string | null; oos_done_n?: number | null;
  oos_sealed?: boolean | null; oos_seal_et?: string | null;
  cohort_text?: string | null; window_text?: string | null;
  n_today?: number | null; n_open?: number | null; n_exited?: number | null;
  empty_text?: string | null; order_note?: string | null;
  chartless?: GgDivergenceChartless[] | null; faults_text?: string | null;
  track_record?: GgDivergenceTrack | null; track_record_fault_text?: string | null;
};
/** 🌱 the Diverging panel (diverging_tab.block, 2026-11-18) — a forming read, never an entry: no record, no push, no gate.
 *  Every line is served and printed as handed; `bars_text` is served only when the stored tiles sit on different last bars
 *  (null on a clean pass). The listed names come as ordinary served tiles (the house card path). UNMEASURED. */
export type GgDivergingBlock = {
  title?: string | null; ask_text?: string | null; pick_texts?: string[] | null;
  rule_label?: string | null; rule_text?: string | null; honesty?: string | null;
  cohort_text?: string | null; window_text?: string | null; bars_text?: string | null; order_note?: string | null;
  n?: number | null; n_read?: number | null; faults_text?: string | null; empty_text?: string | null;
  chartless?: GgDivergenceChartless[] | null;
};
/** 🅰️ one row of the past-A+ list under the cards (past_aplus QUIET_KEYS, 2026-12-13): a name with no chart this session or
 *  past the card cut. `text` = the name's own pill + activity words; `ptag_text` = the owner's served 🅿️ sentence (null for
 *  anyone else); `why` ∈ "no_chart" | "over_limit" | "card_fault". Every field served; the FE composes none. */
export type GgPastAplusQuiet = {
  symbol?: string | null; href?: string | null; text?: string | null; ptag_text?: string | null; why?: string | null;
  /** 2026-12-14 (spec lukaplus §3.3 SRC_QUIET_KEYS / §3.4) — served only when another A+ system is registered: `section` =
   *  the fold the row belongs to (the 🚩 key, or the served key of another system's fold); `src_text` / `src_title` = the
   *  served source chip and its hover; `other_text` = a both-name's other-system pill (null otherwise). The FE composes none. */
  section?: string | null; src_text?: string | null; src_title?: string | null; other_text?: string | null;
};
/** 2026-12-14 (spec lukaplus §3.3 OTHER_KEYS): one other A+ system's served entry on the past-A+ page, in served order.
 *  `state` ∈ "ok" | "fault"; `fault_text` (fault only), `empty_text` (ok and no name only), `partial_text` (ok and rows the
 *  server could not read) and `summary` are printed as handed; `open` opens its fold on the boolean true only. Counts are
 *  never printed (the served words carry them). Display only. UNMEASURED. */
export type GgPastAplusOther = {
  key?: string | null; tag?: string | null; name?: string | null; state?: string | null;
  n?: number | null; n_only?: number | null; n_both?: number | null; n_cards?: number | null; n_rows?: number | null;
  n_over?: number | null; summary?: string | null; open?: boolean | null;
  fault_text?: string | null; empty_text?: string | null; partial_text?: string | null;
};
/** 🅰️ the past-A+ page block (past_aplus BLOCK_KEYS, 2026-12-13, spec ptag §3.1) — every line served and printed as handed;
 *  the cards come as ordinary served tiles (the house card path). Display only. UNMEASURED. */
export type GgPastAplusBlock = {
  title?: string | null; window_text?: string | null; day_text?: string | null; counts_text?: string | null;
  order_note?: string | null; rule_label?: string | null; rule_text?: string | null; shown_text?: string | null;
  notes_fault_text?: string | null; ptag_note?: string | null; empty_text?: string | null; quiet_summary?: string | null;
  quiet_open?: boolean | null; quiet?: GgPastAplusQuiet[] | null;
  n?: number | null; n_cards?: number | null; n_over?: number | null; day?: string | null;
  window_from?: string | null; window_to?: string | null;
  /** 2026-12-14 (spec lukaplus §3.3 SRC_BLOCK_KEYS) — served only when another A+ system is registered. */
  others?: GgPastAplusOther[] | null; src_counts_text?: string | null; src_note?: string | null; n_gg?: number | null;
};
/** 🎓 2026-12-13 (spec stockfessor §3.6, frozen — == backend chart_maps/stockfessor/board.py): the served key tuples, typed
 *  ONCE here; the block types below are built from them. READ_STATES is APPEND only. Every word is served and printed as
 *  handed — the FE composes none. Shadow (nothing rings your phone). UNMEASURED. */
export const GG_SF_BLOCK_KEYS = [
  'title', 'day_text', 'counts_text', 'honesty_text', 'rule_label', 'rule_text', 'sources_text', 'empty_text',
  'fault_text', 'quiet_summary', 'quiet', 'track', 'n', 'n_held', 'n_cards', 'day1', 'session', 'read_state',
  'unread_text', 'off_text', 'no_list_text',
] as const;
export const GG_SF_READ_STATES = ['ok', 'unread', 'fault', 'off', 'no_list'] as const;
export const GG_SF_QUIET_KEYS = ['symbol', 'href', 'text', 'why'] as const;
export const GG_SF_TRACK_KEYS = ['head_text', 'summary_text', 'rows', 'empty_text', 'span_text', 'rule_text'] as const;
export const GG_SF_TRACK_ROW_KEYS = ['date', 'symbol', 'in_text', 'out_text', 'result_text', 'metric_text', 'seen_text'] as const;
export type GgSfReadState = typeof GG_SF_READ_STATES[number];
/** 🎓 one quiet row (board.QUIET_KEYS): a runner with no card — `why` ∈ not_held | split | split_unchecked | no_facts |
 *  bars_disagree | no_bars | over_limit | card_fault | float_over (2026-12-14); `text` = the served words. */
export type GgStockfessorQuiet = { [K in typeof GG_SF_QUIET_KEYS[number]]?: string | null };
/** 🎓 one 🏁 row (board.TRACK_ROW_KEYS) — served words only, no % (C9). */
export type GgStockfessorTrackRow = { [K in typeof GG_SF_TRACK_ROW_KEYS[number]]?: string | null };
/** 🎓 the 🏁 block (board.TRACK_KEYS) — counts only, graded by his exit. */
export type GgStockfessorTrack = {
  head_text?: string | null; summary_text?: string | null; rows?: GgStockfessorTrackRow[] | null;
  empty_text?: string | null; span_text?: string | null; rule_text?: string | null;
};
/** 🎓 the Stock Fessor page block (board.BLOCK_KEYS). `read_state` ∈ GG_SF_READ_STATES (a newer value prints nothing new). */
export type GgStockfessorBlock = {
  title?: string | null; day_text?: string | null; counts_text?: string | null; honesty_text?: string | null;
  rule_label?: string | null; rule_text?: string | null; sources_text?: string | null; empty_text?: string | null;
  fault_text?: string | null; quiet_summary?: string | null; quiet?: GgStockfessorQuiet[] | null;
  track?: GgStockfessorTrack | null; n?: number | null; n_held?: number | null; n_cards?: number | null;
  day1?: string | null; session?: string | null; read_state?: GgSfReadState | string | null;
  unread_text?: string | null; off_text?: string | null; no_list_text?: string | null;
};
/** 🩳 the High SI panel (high_si.block, 2026-11-23) — his scanner's names with short interest High / EXTREME on BOTH float
 *  reads and a float at or under the 🎾 cap. Every line is served and printed as handed (the push sentence too — the panel
 *  knows nothing of the push mode). The listed names come as ordinary served tiles (the house card path). UNMEASURED. */
export type GgHighSiBlock = {
  title?: string | null; ask_text?: string | null; rule_label?: string | null; rule_text?: string | null;
  honesty?: string | null; cohort_text?: string | null; counts_text?: string | null; adds_text?: string | null;
  asof_text?: string | null; sho_text?: string | null; push_text?: string | null; order_note?: string | null;
  shown_text?: string | null; excluded_text?: string | null; disagree_text?: string | null;
  no_tier_text?: string | null; n?: number | null; n_read?: number | null; faults_text?: string | null;
  empty_text?: string | null; chartless?: GgHighSiChartless[] | null;
  /** ⛔ 2026-11-24 (spec ssrlist §3.4): the names newly under SSR in the session shown — served by high_si.ssr_new_block;
   *  absent on an older API (no section). */
  ssr_new?: GgSsrNewBlock | null;
  /** 🩳 2026-11-24 (spec sidilute §3.6): the served line naming the names High / EXTREME on the float on file whose float is
   *  stale or across a split (not tiered, so not listed); null when none, absent on an older API. */
  basis_text?: string | null;
  /** 🏁 2026-11-26 (spec sitrack §3.7 B, [OC1]): the 🩳 SI track record — served by si_track.served_block in its own try;
   *  absent on an older API, null when not served (no section). Drawn INSIDE the panel, so it lives in the sub's ⓘ fold. */
  si_track?: GgSiTrackBlock | null;
  /** 🧮 2026-11-26 (spec floatguard §3.6 / §3.9): the nightly float and share-count source audit — served by
   *  source_audit.served_block in its own try (a raise → `{fault_text}`); absent on an older API, null when not served (no
   *  section). Drawn INSIDE the panel after the 🏁, so it lives in the sub's ⓘ fold. */
  si_audit?: GgSiAuditBlock | null;
};
/** 🧮 one served row of the source audit table (source_audit.served_block, 2026-11-26), in the SERVED order. `cells` is
 *  keyed by the served head keys; `contested` true = the second float puts an EXTREME name under the cut; `held` true =
 *  the word was changed. Every leaf is printed as handed — no number is formatted here. */
export type GgSiAuditRow = { symbol?: string | null; href?: string | null; contested?: boolean | null;
  held?: boolean | null; differ?: boolean | null; cells?: Record<string, string | null> | null };
/** 🧮 the served source audit block (the `BLOCK_KEYS` of source_audit.py). What two data providers say — display only,
 *  never a gate, sort, push or lane input. UNMEASURED. `n` / `n_differ` / `n_contested` / `n_window` are never printed
 *  (the served summary carries them). */
export type GgSiAuditBlock = {
  title?: string | null; summary_text?: string | null; asof_text?: string | null; heads?: GgSiTrackHead[] | null;
  rows?: GgSiAuditRow[] | null; shown_text?: string | null; rule_label?: string | null; rule_text?: string | null;
  honesty?: string | null; fault_text?: string | null; empty_text?: string | null; n?: number | null;
  n_differ?: number | null; n_contested?: number | null; n_window?: number | null;
};
/** 🏁 one served column head, `[key, label]` (`pattern_heads` / `heads`); the label is printed, the key picks the cell. */
export type GgSiTrackHead = [string, string];
/** 🏁 one row of the pattern table, in the SERVED order — every piece served and printed as handed (no number formatted
 *  here). `title` is the row's hover. */
export type GgSiTrackPattern = { key?: string | null; label?: string | null; known_text?: string | null;
  with_text?: string | null; without_text?: string | null; diff_text?: string | null; shuffle_text?: string | null;
  word?: string | null; unknown_text?: string | null; title?: string | null };
/** 🏁 one name-day of a day table. `counted` true = on the list before the day (in the rates); any other value is drawn
 *  under the day's served `new_label`. `cells` is keyed by the served head keys; `win` is the served ✅ (or ''). */
export type GgSiTrackRow = { symbol?: string | null; href?: string | null; win?: string | null; counted?: boolean | null;
  group?: string | null; cells?: Record<string, string | null> | null; chips?: string[] | null; title?: string | null };
/** 🏁 one served session, newest first; `new_label` heads the rows first listed that day (not counted); `other_label`
 *  (2026-11-26 refix) heads the rows served with `group` "other" — on the list before the day but not graded, or with no
 *  listing day on file — so they are never drawn under `new_label`. */
export type GgSiTrackDay = { date?: string | null; label?: string | null; rows?: GgSiTrackRow[] | null;
  new_label?: string | null; other_label?: string | null };
/** 🏁 one served day-shape count line: the label, the winners' count, the rest's count. */
export type GgSiTrackShape = { label?: string | null; win_text?: string | null; rest_text?: string | null };
/** 🏁 the 🩳 SI track record block (si_track.served_block, 2026-11-26). A descriptive ledger, UNMEASURED: never a gate, a
 *  sort outside its own table, a push or a lane input. Every word and number is SERVED; `n` / `n_days` are never printed. */
export type GgSiTrackBlock = {
  title?: string | null; summary_text?: string | null; base_text?: string | null; new_today_text?: string | null;
  pattern_heads?: GgSiTrackHead[] | null; patterns?: GgSiTrackPattern[] | null; where_text?: string | null;
  shape_rows?: GgSiTrackShape[] | null; heads?: GgSiTrackHead[] | null; days?: GgSiTrackDay[] | null;
  shown_text?: string | null; pending_text?: string | null; asof_text?: string | null; rule_label?: string | null;
  rule_text?: string | null; honesty?: string | null; fault_text?: string | null; empty_text?: string | null;
  n?: number | null; n_days?: number | null;
  /** 🏁 2026-11-26 (spec sishares §3.5 / §3.6): the served follow-up of the 🩳 list's names — None on a fault, absent on an
   *  older API (no fold). Drawn as ONE nested closed fold inside the 🏁 body. */
  follow?: GgSiFollowBlock | null;
};
/** 🏁 one served row of the follow's names / pinned table — `cells` keyed by the served head keys; `href` guarded with
 *  ggHref (a junk href → plain text). A row with no served symbol is dropped. */
export type GgSiFollowName = { symbol?: string | null; href?: string | null; cells?: Record<string, string | null> | null };
/** 🏁 the served follow block (si_follow.served, 2026-11-26). Ajay: "lets track them in our list of SI. and maintain a track
 *  record of our stocks". A record of what happened next, UNMEASURED, no comparison group: never a gate, sort, push or lane
 *  input. Every word and number is SERVED, in the served order. */
export type GgSiFollowBlock = {
  summary_text?: string | null; title?: string | null; caveat?: string | null; asof_text?: string | null;
  base_lines?: string[] | null; names_heads?: GgSiTrackHead[] | null; names?: GgSiFollowName[] | null;
  pinned_label?: string | null; pinned_heads?: GgSiTrackHead[] | null; pinned?: GgSiFollowName[] | null;
  pinned_empty_text?: string | null; shown_text?: string | null; pending_text?: string | null;
  rule_label?: string | null; rule_text?: string | null; empty_text?: string | null;
};
/** ⛔ one row of the new-SSR list — every piece served and printed as handed (no number formatted here). */
export type GgSsrNewRow = { symbol?: string | null; href?: string | null; at_text?: string | null; drop_text?: string | null;
  source_text?: string | null; mark_text?: string | null; si_text?: string | null };
/** ⛔ one served fold of the new-SSR list, in the served order; `count` is never printed (the summary carries it). */
export type GgSsrNewGroup = { key?: string | null; summary?: string | null; count?: number | null; open?: boolean | null;
  rows?: GgSsrNewRow[] | null };
/** ⛔ the new-SSR block (high_si.ssr_new_block, 2026-11-24). `tier_note` + `n_untiered` [C2]: the count of names with no
 *  current short interest % of float on file — `n` and `n_untiered` are never printed. Display only. UNMEASURED. */
export type GgSsrNewBlock = { title?: string | null; counts_text?: string | null; tier_note?: string | null;
  window_text?: string | null; asof_text?: string | null; status_text?: string | null; partial_text?: string | null;
  si_note?: string | null; list_note?: string | null; faults_text?: string | null; fault_text?: string | null;
  empty_text?: string | null; order_note?: string | null; rule_label?: string | null; rule_text?: string | null;
  note_text?: string | null; withheld_text?: string | null; n?: number | null; n_untiered?: number | null;
  groups?: GgSsrNewGroup[] | null };
/** 🩳 a listed name that drew no card (2026-11-23 refix): the served `text` ("🩳 SYM listed · chart not stored", the ONE
 *  line that names the ticker) is printed; the served `state_label` carries the tier only and is the fallback. */
export type GgHighSiChartless = GgDivergenceChartless & { text?: string | null };

/** One type for one concept: the served 📊 volume average (lib/volumePane). */
export type GgVolAvg = ServedVolAvg;
/** `tf` = the frame this card actually drew (tab.tile_tf / the empty-frame fallback) — it can differ from the
 *  board's `tf` (a ➖ Fade read that fell back to 5-minute bars). */
export type GgTile = CmTile & { tf?: GgTf | string | null; vol_avg?: GgVolAvg | null; gajjala?: GgRead | null;
  /** 🚫 the served tag — owner only; null / absent → no chip. */
  broker_text?: string | null;
  /** 📌 the served trader tag — every viewer; null / absent → no chip. */
  trader_text?: string | null;
  /** 🎪 2026-10-29: the served Promo-circuit tag — every viewer; absent → no chip. */
  promo?: boolean | null; promo_text?: string | null;
  /** 🔝 2026-11-11 (entry spec §3.8, proposal #9): true on the first FOCUS_N cards of the served order (🚫 names skipped) —
   *  display only; every card is still listed. */
  focus?: boolean | null;
  /** 💋 2026-11-11 (kiss rvol spec addendum): the served "lifting off the 9 EMA now" flag — the 💋 sub only. true = A+ /
   *  triggered (flew) or forming-ready (kissing the 9 EMA on the latest closed bar, the existing K5 read); false = neither;
   *  null / absent = unknown (NEVER treated as false — the 💋 toggle never hides it). Display only. */
  kiss_now?: boolean | null;
  /** ✨ 2026-11-12 (entry marks §3.5): the served card blinker — drawn until its served `until`; absent → nothing. */
  new_mark?: GgNewMark | null;
  /** 🔀 2026-11-15 (SPEC blinker §3.4): the served 9/21 EMA cross blinker of the DRAWN frame — PatternChart prints it. */
  ema_blink?: CmEmaBlink | null;
  /** 📺 2026-11-17: the served pre-market-to-close clock axis (tab.card_axis — the Watch's build.axis); absent on GG1 and 🎾 tail
   *  cards. The board hands it to PatternChart on every card, 📺 on or off (his call #2). */
  axis?: CmAxis | null;
  /** 📍 2026-12-02 (spec pblines §3.3/§3.4): the served Pullback-lines block (gajjala_watch/pb_lines.tile_block) — parsed by
   *  lib/ggwPbLines.parseGgwPbLines in ggcRow; absent → nothing new renders. Display only. UNMEASURED. */
  pb_lines?: unknown;
  /** 2026-12-14 (spec lukaplus §3.3 SRC_TILE_KEYS): the served source chip of a past-A+ card and its hover — printed by
   *  GgSrcChip as handed; absent → no chip. */
  src_text?: string | null; src_title?: string | null;
  /** 2026-12-30 (spec atr9-adr9 §3.2): the served ATR9 / ADR9 block, read through lib/dailyRange.parseDailyRange; absent →
   *  nothing. Display only. UNMEASURED. */
  daily_range?: unknown };

/** 💋 2026-11-11 (kiss rvol spec addendum): the served toggle block — the 💋 sub only. Every word SERVED (the FE types
 *  none): `label` = the chip, `hint` = its native title, `hidden_text_template` = the line printed under the chip while it
 *  is ON, with `{shown}` / `{hidden}` / `{unknown}` filled by the FE's own counts of the cards it drew. */
export type GgKissFilter = { label?: string | null; hint?: string | null; hidden_text_template?: string | null };

/** 🔝 2026-11-11: the served Focus block (tab.py, GG5 setup subs + 🧠 only, when the board has more than `n` cards). */
export type GgFocusBlock = { n?: number | null; text?: string | null };
/** 🌅 2026-11-11 (entry spec §3.7, proposal #8): one served Day-2 row — `href` SERVED (guarded with ggHref). */
export type GgDay2Row = { symbol: string; text: string; href?: string | null };
/** 🌅 the served Day-2 block — GG5 ☀️ pre-market sub only; a list, never a push. Every word served. */
export type GgDay2Block = { title?: string | null; note?: string | null; rows?: GgDay2Row[] | null; empty_text?: string | null };
/** ⚡ 2026-11-11 (entry spec §3.1): the served break-push status (break_watch.status()) — the FE prints `text` only. */
export type GgPushBreak = { mode?: string | null; text?: string | null };

export type GgPlaybookItem = string | {
  text: string;
  ts?: string | null;
  source?: string | null;
  verbatim?: boolean;
  status?: string | null;
  status_label?: string | null;
  sources?: { key?: string | null; url?: string | null; ts?: string | null }[];
};
export type GgPlaybook = {
  title?: string | null;
  note?: string | null;
  sections?: { title: string; items: GgPlaybookItem[] }[];
  avoids?: GgPlaybookItem[];
  management?: GgPlaybookItem[];
  contradicted?: GgPlaybookItem[];
  knobs?: { key: string; text?: string | null; value?: string | number | null; provenance?: string | null }[];
  sources?: { key?: string | null; title: string; url: string; date?: string | null; kind?: string | null;
              first_hand?: boolean; note?: string | null }[];
};

/** 🚩 2026-10-27: the served variant block (backend chart_maps/gajjala/variant.served_block) — the 1-minute page only;
 *  absent on 🚩 Gajjala's. `title` / `honesty` are printed verbatim, `tfs` drives the bar-size toggle. The FE types none. */
export type GgVariantBlock = {
  key: string; tab: string; label?: string | null; title?: string | null; honesty?: string | null;
  tfs?: string[] | null; primary?: string | null; slow?: string | null; api_base?: string | null; record_from?: string | null;
  /** ⏹ 2026-11-18: present only while the 1-minute page is retired (variant.served_block) — `on` = the retire date, `text` = the served sentence. */
  retired?: { on?: string | null; text?: string | null } | null;
};

export type GgBoard = {
  tab: 'gajjala' | 'gajjala_1m' | 'gajjala_audited';
  /** 🚩 2026-10-27: the 1-minute page's served block; absent on 🚩 Gajjala's (and on an older API). */
  variant?: GgVariantBlock | null;
  sub: GgSub;
  sub_resolved_from?: string;
  tf: GgTf;
  /** ℹ️ 2026-10-18 (DECISIONS15 D1): `title` = the served legend text for the 🧠 sub (tab.count_legend's potential row);
   *  null on every other sub, absent on an older API. Printed as the button's native title; the FE types none. */
  subs: { key: GgSub; emoji: string; label: string; count?: number | null; title?: string | null }[];
  session?: {
    date?: string; label?: string; tape?: string; badge?: string | null;
    first15?: boolean; first15_text?: string | null; refresh_sec?: number | null;
  };
  pass?: {
    as_of_et?: string | null; stale?: boolean; stale_after_sec?: number; warming?: boolean;
    stale_text?: string | null; warming_text?: string | null;
    /** 🔄 2026-10-15: the latest pass's clock (ISO, UTC) — the stamp the scan POST's `latest_at` is compared to. */
    at?: string | null;
    /** 🔄 2026-10-15: the latest pass was an on-open pass. */
    on_demand?: boolean;
  };
  strip?: { runners_100?: number; runners_80?: number; best_change_pct?: number | null;
            best_symbol?: string | null; quiet?: boolean; text?: string | null;
            /** 📌 2026-10-27: the SERVED trader lines (trader_names.strip_text / skip_text) — null when nothing to say. */
            trader_text?: string | null; trader_skip_text?: string | null };
  counts?: Partial<Record<GgState | 'awaiting_answer' | 'listed', number>>;
  counts_text?: string | null;
  /** ℹ️ 2026-10-18 (DECISIONS15 D1): the ONE served legend (tab.count_legend) — one {key, word, text} per word on the
   *  counts line, the 🧠 sub's number and the 📈 Track's number, in served order; absent on an older API (nothing new renders). */
  counts_legend?: { key: string; word: string; text: string }[] | null;
  tiles: GgTile[];
  graveyard_today?: string[];
  graveyard_text?: string | null;
  note?: string | null;
  empty_note?: string | null;
  rules_section?: string;
  awaiting?: { setup: string; his_call: string; text: string }[];
  sorts?: { key: string; label: string }[];
  sort?: string | null;
  /** 🔀 2026-11-15 (SPEC blinker §3.4, C8): the blinker's long explanation, served ONCE on the five setup subs + 🧠;
   *  absent on an older API. */
  ema_blink_info?: string | null;
  /** 📍 2026-12-02 (spec pblines §3.3): the served board words — present only while ≥1 card carries a 📍 block. `pb_text` =
   *  the UNMEASURED note (the card fold), `pb_toggle` = the ▾ checkbox words (parsed by lib/ggwPbLines.parseGgwPbToggle). */
  pb_text?: string | null;
  pb_toggle?: unknown;
  /** 🎾 2026-10-18 (DECISIONS13 D3): the served ordering word (tab.RS_ORDER_TEXT) — the squeeze sub; ➖ 2026-11-08: the fade
   *  sub serves its own (tab.HF_ORDER_TEXT, "closest to merged on top"); null on every other sub, absent on an older API.
   *  Printed verbatim; the FE types none. */
  order_note?: string | null;
  /** 🌀 2026-10-20 (BUILD_SPEC18 D3/D6): the served "counted, not listed" line (tab.build `list_note`) — the 🌀 Intraday VCP
   *  sub only, when reads with fewer than K4_VCP_MIN_CYCLES contractions were counted but not carded; null on every other
   *  sub, absent on an older API. Printed verbatim; the FE types none. */
  list_note?: string | null;
  push?: { mode?: string | null; text?: string | null } | null;
  postmarket?: {
    unchecked_n?: number; unchecked_text?: string | null;
    /** 🌙 A+ recap rows — `href` SERVED by tab.recap (= potential.deep_link, the setup card; 2026-10-16, DECISIONS10 D7);
     *  absent on an older API. The FE guards it with ggHref and composes none. */
    recap?: { title?: string | null; rows?: { symbol: string; setup?: string | null; text: string; href?: string | null;
                                             broker_text?: string | null; trader_text?: string | null;
                                             promo?: boolean | null; promo_text?: string | null }[] } | null;
  } | null;
  playbook?: GgPlaybook | null;
  /** 🧠 strip — setup subs only; absent on ☀️ / 🌙 / 📓 / 🧠 and on an older API. */
  potential?: GgPotentialStrip | null;
  /** 📈 Track + 👀 watch line — the 🧠 sub only. */
  track?: GgTrack | null;
  watch?: GgWatch | null;
  /** The LIVE 🧠 push line, printed under the A+ `push` line (LIVE since 2026-10-16). */
  push_potential?: { mode?: string | null; text?: string | null } | null;
  /** ⚡ 2026-11-11: the served break-push line, printed under `push_potential` (GG5 boards); absent elsewhere. */
  push_break?: GgPushBreak | null;
  /** 💧 2026-11-24 (voldry spec §3.9): the served Volume-dried count line (vol_dried.count_block(), via tab.push_vol_dried_block), printed verbatim inside the
   *  ⓘ fold right after ⚡ (GG5 boards); absent elsewhere → no node. */
  push_vol_dried?: GgPushBreak | null;
  /** 🔝 2026-11-11: the served Focus header (GG5 setup subs + 🧠, more than FOCUS_N cards); absent otherwise. */
  focus?: GgFocusBlock | null;
  /** 🌅 2026-11-11: the served Day-2 list (GG5 ☀️ pre-market sub only); absent otherwise. */
  day2?: GgDay2Block | null;
  /** 💋 2026-11-11: the served "lifting off the 9 EMA" toggle block (the 💋 sub only); absent elsewhere → no toggle. */
  kiss_filter?: GgKissFilter | null;
  /** 🧘 2026-11-27 (spec gglike §3.5): the served GG-like filter block (gg_like.board_block — GG5 setup subs + 🧠); parsed
   *  by lib/ggLike.parseGgLikeBoard. Absent elsewhere → no toggle. */
  gg_like?: unknown;
  /** 🟢 ✨ 2026-11-12 (entry marks §3.5): the served per-sub green count + chip blinker; absent on an older API → no mark. */
  entry_marks?: GgEntryMarks | null;
  /** 🔄 the served as-of / scanning line (every sub); absent on an older API. */
  scan?: GgScan | null;
  /** 🎯 the served A+ line (every sub); absent on an older API. */
  enterable?: GgEnterable | null;
  /** 🏁 the Track record — the track_record sub only; absent on another sub and on an older API. */
  track_record?: GgTrackRecord | null;
  /** 🧨 2026-11-18: the Divergence block (divergence_tab.block) — the GG5 divergence sub only; null when the record could
   *  not be read (the served `empty_note` says so), absent elsewhere and on an older API. */
  divergence?: GgDivergenceBlock | null;
  /** 🌱 2026-11-18: the Diverging block (diverging_tab.block) — the GG5 diverging sub only; null when the read could not be
   *  made (the served `empty_note` says so), absent elsewhere and on an older API. */
  diverging?: GgDivergingBlock | null;
  /** 🩳 2026-11-23: the High SI block (high_si.block) — the GG5 high_si sub only; null when the short-interest read could
   *  not be made (the served `empty_note` says so), absent elsewhere and on an older API. */
  high_si?: GgHighSiBlock | null;
  /** 🎯 2026-11-28: the POC tracker block (si_poc_tab.block) — the GG5 poc sub only; null when the record could not be
   *  read (the served `empty_note` says so), absent elsewhere and on an older API. */
  poc?: GgPocBlock | null;
  /** 🅰️ 2026-12-13: the past-A+ block (past_aplus.block) — the GG5 past_aplus sub only; null when the A+ list could not be
   *  read (the served `empty_note` says so), absent elsewhere and on an older API. */
  past_aplus?: GgPastAplusBlock | null;
  /** 🎓 2026-12-13: the Stock Fessor block (stockfessor.board.block) — the GG5 stockfessor sub only; null when it could not be
   *  read (the served `empty_note` carries the fault words), absent elsewhere and on an older API. */
  stockfessor?: GgStockfessorBlock | null;
  /** 🚫 the owner's list block (tab.broker_block) — the primary owner only; null for anyone else, absent on an older API. */
  broker_flags?: GgBrokerFlags | null;
  /** 🚫 the served graveyard tag line (present iff graveyard_text) — owner only; null when no graveyard name is listed. */
  graveyard_broker_text?: string | null;
  /** 🧪 2026-11-01: the audited board only (absent elsewhere) — the 🧪 strip, the held section, the 🏁 compare. */
  audited?: GgAuditedBlock | null;
  held?: GgHeldBlock | null;
  audited_compare?: GgAuditedCompare | null;
  /** 📋 2026-11-13: the All strategies table (backend chart_maps/gajjala/all_table.block) — the GG5 table sub only;
   *  null when the build faulted (the served `empty_note` says so), absent elsewhere and on an older API. */
  table?: GgTableBlock | null;
  /** 🧠 2026-11-24 (potall spec §3.3): every Gajjala sub's forming names the 🧠 cards do not show + ✅ broke today
   *  (backend chart_maps/gajjala/pot_all.block) — the GG5 🧠 sub only; null when the build faulted, absent elsewhere and
   *  on an older API (today's DOM). Every word served; the FE types none. */
  all_potentials?: GgPotAllBlock | null;
  /** 🌫️ 2026-11-15: the served day read (day_read.served_block) — the primary owner only; null for anyone else and on
   *  🧪 audited; absent on an older API. Information only; printed by DayReadLine, never read by any rule here. */
  day_read?: DayRead | null;
};

/* ---- 📋 All strategies table (2026-11-13, spec §3.2 / §3.5). Ajay: "build be a table like track record on Gajjals landing
 * page.. Call all strategies ... A+'s on top and potental next and others close to strategies next". Every word and number
 * below is SERVED by all_table.py; the FE types none and never sorts (the served `rank` order is authoritative). ---- */
export type GgTableRow = {
  rank: number; tier: number; symbol: string; setup: string;
  tier_key?: string | null; tier_label?: string | null; name?: string | null;
  setup_emoji?: string | null; setup_label?: string | null;
  state?: string | null; state_word?: string | null; state_label?: string | null; category_text?: string | null;
  kind?: string | null; kind_label?: string | null;
  href?: string | null; card_href?: string | null; tf?: string | null;
  price?: number | null; price_text?: string | null; change_pct?: number | null; change_text?: string | null;
  volume?: number | null; volume_text?: string | null; rvol_text?: string | null; float_text?: string | null;
  trigger?: number | null; stop?: number | null; risk_pct?: number | null; plan_text?: string | null;
  dist_pct?: number | null; dist_text?: string | null; entry_plan?: boolean | null; in_watch?: boolean | null;
  vol_dried?: string | null;
  /** 2026-11-16 — the card frame's latest closed-bar 9 EMA, price vs it (+ above / − under) and the hover words. */
  ema9?: number | null; ema9_text?: string | null; ema9_gap_pct?: number | null; ema9_gap_text?: string | null;
  ema9_title?: string | null;
  /** 2026-11-16 — the SECOND served order: nearest the trigger, then nearest the 9 EMA, 🚫 last (all_table.near_order). */
  near_rank?: number | null;
  /** 📊 2026-12-02 — the THIRD served order: most shares since the 09:30 open first (all_table.vol_order, 🚫 last), the
   *  shares themselves (the card's closed regular-session 5-minute bars — pre-market not counted; null = no bar since
   *  the open yet, never 0) and their served words ("5.2M since 09:30"). Absent on an older API. */
  vol_rank?: number | null; rth_volume?: number | null; rth_volume_text?: string | null;
  /** the preset lite tape for GgEntryMiniTape (tape.LITE_KEYS shape) — zero per-row fetches. */
  spark?: GgTapePayload | null;
  /** the route's live fan-out (all_table.attach_live) — served texts only. */
  live_price?: number | null; live_price_text?: string | null;
  broker_text?: string | null; trader_text?: string | null; promo_text?: string | null;
  new_mark?: GgNewMark | null;
  /** 🩳 2026-11-16 — Ajay: "Add a short interest colume fo this table when available". The house 🩳 chip text verbatim
   *  (all_table.si_cell over short_interest.read.si_block), its hover sentence (opens with the FINRA settlement date),
   *  the stale flag (a class hook only — the text carries the word) and the settlement date. All null = no record on
   *  file → an empty cell, never 0. Absent on an older API. Display only. */
  si_text?: string | null; si_title?: string | null; si_stale?: boolean | null; si_asof?: string | null;
};
export type GgTableBlock = {
  title?: string | null;
  heads?: { key: string; label: string }[] | null;
  order_text?: string | null;
  watch?: { n?: number | null; rows?: number | null; text?: string | null } | null;
  rows?: GgTableRow[] | null;
  n?: number | null; more_n?: number | null; more_text?: string | null;
  faults_n?: number | null; fault_text?: string | null;
  empty_text?: string | null; honesty?: string | null; tape_head?: string | null;
  /** 2026-11-16 — the served sort words: `default` (GG's), the options' keys + labels, and the near order's line. */
  sorts?: { default?: string | null;
    /** 📊 2026-12-02 — each option also serves the row field its order lives in (`rank_key`) and its order line. */
    options?: { key: string; label: string; rank_key?: string | null; text?: string | null }[] | null;
    near_text?: string | null; vol_text?: string | null } | null;
  /** 🩳 2026-11-16 — the served hover on the Short interest head, and the sentence served when no short-interest store
   *  was reachable this build (the column is blank, not zero); null when read. Absent on an older API. */
  si_head_title?: string | null; si_fault_text?: string | null;
  /** 📋 2026-12-03 — Ajay: "Like it was in Bull, then in EMA then in Horizintal Fade and then Tennis ball and such but just
   *  need one with time stamp.. Its burying others". The served per-NAME fold (all_table.names_block) beside the unchanged
   *  per-card `rows`; null / absent / invalid → the per-card layout. `names_fault_text` = the served sentence when the
   *  fold raised this build. Display only, UNMEASURED. */
  names?: GgTableNames | null; names_fault_text?: string | null;
};
/** 📋 2026-12-03 — one setup the name was on today: every string served (the FE prints `sep` + `text` verbatim). */
export type GgTableTrailStep = {
  setup: string; text: string;
  emoji?: string | null; label?: string | null; at_et?: string | null; at_src?: string | null;
  mark?: string | null; mark_at?: string | null; state?: string | null; carded?: boolean | null;
  sep?: string | null; tags_text?: string | null; title?: string | null; card_href?: string | null;
};
/** 📋 2026-12-03 — one served name row: its three served positions, the setup of its lead card per order, the trail. */
export type GgTableName = {
  symbol: string; rank: number; near_rank?: number | null; vol_rank?: number | null; cards_n?: number | null;
  lead: { rank: string; near_rank?: string | null; vol_rank?: string | null };
  in_watch?: boolean | null; rvol_text?: string | null;
  trail?: GgTableTrailStep[] | null; trail_text?: string | null; trail_prefix?: string | null;
};
/** 📋 2026-12-03 — the served names block: rows in GG's order, the count / more / divider words, the trail legend. */
export type GgTableNames = {
  rows?: GgTableName[] | null; n?: number | null; cards_n?: number | null; count_text?: string | null;
  more_n?: number | null; more_cards_n?: number | null; more_text?: string | null;
  watch_text?: string | null; trail_title?: string | null;
};

/* ---- 🧠 from every tab (2026-11-24, potall spec §3.1 / §3.3). Ajay: "I need a common place to see all the potnetials
 * from all tabs" · "I mean all Gajjala's tabs". Every word below is SERVED by pot_all.py (rows in SERVED order — the FE
 * never sorts); `title` / `order_text` / `rule_text` / `as_of_text` print only inside the 🧠 ⓘ fold. Display only. ---- */
export type GgPotAllRow = {
  symbol: string; setup: string;
  tier?: 'potential' | 'forming' | 'broke' | string | null;
  state?: string | null; kind?: string | null;
  emoji?: string | null; label?: string | null;
  also?: { key: string; emoji?: string | null; label?: string | null }[] | null;
  state_word?: string | null; state_label?: string | null;
  broke_at?: string | null; broke_text?: string | null;
  alert_text?: string | null; read_at_text?: string | null;
  href?: string | null; text: string;
  /** the house tag walks (tab.py) — 🚫 owner only, 📌 / 🎪 every viewer. */
  broker_text?: string | null; trader_text?: string | null; promo?: boolean | null; promo_text?: string | null;
};
export type GgPotAllBlock = {
  title?: string | null; order_text?: string | null; rule_text?: string | null;
  live?: boolean | null; as_of_text?: string | null;
  rows?: GgPotAllRow[] | null;
  n?: number | null; more_n?: number | null; more_text?: string | null;
  counts?: { potential?: number | null; forming?: number | null; broke?: number | null } | null;
  faults_n?: number | null; fault_text?: string | null;
};

/** `?sub=` → a sub. null when ABSENT (so a `focus` deep link can let the
 *  server resolve it); an unknown value lands on the default sub. */
export function parseGgSub(raw: string | null | undefined): GgSub | null {
  if (raw == null) return null;
  const s = String(raw).trim().toLowerCase();
  if (!s) return null;
  return SUB_KEYS.has(s) ? (s as GgSub) : GG_DEFAULT_SUB;
}

/** `?tf=` → a frame in `allowed` (default GG_TFS — 🚩 Gajjala's 5m | 15m; the 1-minute board passes its served
 *  `variant.tfs`), else null. A value that is not a GgTf is null whatever `allowed` says. */
export function parseGgTf(raw: string | null | undefined, allowed: ReadonlyArray<string> = GG_TFS): GgTf | null {
  const s = (raw || '').trim().toLowerCase();
  return GG_TF_KEYS.has(s) && allowed.includes(s) ? (s as GgTf) : null;
}

/** The bar-size toggle's frames: the served `variant.tfs` (GgTf members only, served order) when the board serves a
 *  non-empty list, else GG_TFS. */
export function ggTfs(board: Pick<GgBoard, 'variant'> | null | undefined): ReadonlyArray<GgTf> {
  const served = board?.variant?.tfs;
  if (!Array.isArray(served)) return GG_TFS;
  const tfs = served.filter((t): t is GgTf => typeof t === 'string' && GG_TF_KEYS.has(t));
  return tfs.length ? tfs : GG_TFS;
}

/** The endpoint query. `sub` / `tf` / `focus` / `sort` / `span` ride only when
 *  set: an absent `sub` with a `focus` is how the server picks the sub a push
 *  meant (spec §3.4.1); an absent `span` is the server's default span. */
export function ggQuery(q: { sub?: GgSub | null; tf?: GgTf | null; focus?: string | null;
                             sort?: string | null; span?: string | null; limit?: number | null }): string {
  const p = new URLSearchParams();
  if (q.sub) p.set('sub', q.sub);
  if (q.tf) p.set('tf', q.tf);
  if (q.focus) p.set('focus', q.focus);
  if (q.sort) p.set('sort', q.sort);
  if (q.span) p.set(GG_SPAN_PARAM, q.span);
  if (typeof q.limit === 'number' && Number.isFinite(q.limit) && q.limit > 0) p.set('limit', String(Math.floor(q.limit)));
  return p.toString();
}

/** The re-read cadence the SERVER sets (`session.refresh_sec`, 300 inside the
 *  4 AM–8 PM ET window, 0 when closed). null = no timer. */
export function ggRefreshMs(board: unknown): number | null {
  const s = (board as GgBoard | null | undefined)?.session?.refresh_sec;
  return typeof s === 'number' && Number.isFinite(s) && s > 0 ? s * 1000 : null;
}

/** A served chip's text, or null (nothing printed). Never "undefined". */
export function chipText(v: GgChipValue): string | null {
  if (typeof v === 'string') return v.trim() ? v : null;
  if (v && typeof v === 'object' && typeof v.text === 'string' && v.text.trim()) return v.text;
  return null;
}

/** "✓ label — value (need)"; `·` = not judgeable (an EMA still warming up). */
export function criteriaText(c: GgCriterion): string {
  const mark = c.ok === true ? '✓' : c.ok === false ? '✗' : '·';
  const value = typeof c.value === 'string' && c.value.trim() ? ` — ${c.value}` : '';
  const need = typeof c.need === 'string' && c.need.trim() ? ` (${c.need})` : '';
  return `${mark} ${c.label}${value}${need}`;
}

/** The served variant / grade label, else Ajay's word for the key; null when none. */
export function variantText(r: GgRead | null | undefined): string | null {
  if (!r) return null;
  if (typeof r.variant_label === 'string' && r.variant_label.trim()) return r.variant_label;
  return r.variant ? GG_VARIANT_LABEL[r.variant] ?? null : null;
}
export function gradeText(r: GgRead | null | undefined): string | null {
  if (!r) return null;
  if (typeof r.grade_label === 'string' && r.grade_label.trim()) return r.grade_label;
  return r.grade ? GG_GRADE_LABEL[r.grade] ?? null : null;
}

const fin = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);

/** A served number printed, never computed: "+31.2%". null when not finite. */
export function changeText(v: unknown): string | null {
  if (typeof v === 'string') return v.trim() ? v : null;
  if (!fin(v)) return null;
  return `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`;
}

/** "risk 4.2%" from the served `risk_pct`; null when not finite. */
export function riskText(v: unknown): string | null {
  return fin(v) ? `${v.toFixed(1)}%` : null;
}

/* 🚫 One price grid (2026-10-20, the MMA finding: an A+ push rang with the
 * stop printed at the trigger). The card prints a served trigger / stop the
 * way the push, the 🏁 Track record and the 🚩 lane print it — on the
 * broker's own grid: four decimals under the sub-dollar line, two at or over
 * it (backend/trading/broker_alpaca.py SUB_DOLLAR_LINE / SUB_DOLLAR_DECIMALS /
 * DOLLAR_DECIMALS, mirrored here and pinned by scripts/contracts.mjs "🚫
 * Gajjala no-risk A+ · one price grid (2026-10-20)"), half-up on the number's
 * own decimal text (the backend quantizes Decimal(repr(x)); String(x) is the
 * same shortest round-trip text), trailing zeros dropped under a dollar
 * ("0.31", "0.3101", "0.295"), two decimals always kept at or over ("4.46",
 * "1.00"). `null` for anything not a finite number — the caller drops the
 * item. The house pxText (three decimals under a dollar, the S&D card ladder)
 * is untouched: a different surface, HIS call. */
export const GG_PX_GRID = { line: 1.0, under: 4, atOrOver: 2 } as const;

function quantizeHalfUp(text: string, places: number): string {
  const [ip, fp = ''] = text.split('.');
  if (fp.length <= places) return `${ip}.${fp.padEnd(places, '0')}`;
  const digits = (ip + fp.slice(0, places)).split('').map((d) => d.charCodeAt(0) - 48);
  if (fp.charCodeAt(places) - 48 >= 5) {
    let i = digits.length - 1;
    while (i >= 0 && digits[i] === 9) { digits[i] = 0; i -= 1; }
    if (i < 0) digits.unshift(1); else digits[i] += 1;
  }
  const s = digits.join('');
  const cut = s.length - places;
  return `${s.slice(0, cut) || '0'}.${s.slice(cut)}`;
}

export function ggPx(p: unknown): string | null {
  if (typeof p !== 'number' || !Number.isFinite(p)) return null;
  const abs = Math.abs(p);
  const text = String(abs);
  if (/e/i.test(text)) return null;
  let places: number = abs < GG_PX_GRID.line ? GG_PX_GRID.under : GG_PX_GRID.atOrOver;
  let q = quantizeHalfUp(text, places);
  if (places === GG_PX_GRID.under && Number(q) >= GG_PX_GRID.line) {
    places = GG_PX_GRID.atOrOver;                       // a sub-dollar price that rounds onto the line re-grids at two
    q = quantizeHalfUp(q, places);
  }
  if (places === GG_PX_GRID.under) q = q.replace(/0+$/, '').replace(/\.$/, '') || '0';
  return `${p < 0 ? '-' : ''}${q}`;
}

/** A playbook item's text, timestamp tag ("S8 14:41") and status pill (the
 *  SERVED label, else the raw served code — never a guessed pill). */
export function playbookItem(it: GgPlaybookItem): { text: string; tag: string | null; pill: string | null } {
  if (typeof it === 'string') return { text: it, tag: null, pill: null };
  const tags: string[] = [];
  if (it.source || it.ts) tags.push([it.source, it.ts].filter(Boolean).join(' '));
  for (const s of it.sources || []) {
    const t = [s?.key, s?.ts].filter(Boolean).join(' ');
    if (t && !tags.includes(t)) tags.push(t);
  }
  const pill = (typeof it.status_label === 'string' && it.status_label.trim()) ? it.status_label
    : (typeof it.status === 'string' && it.status.trim()) ? it.status : null;
  return { text: it.text, tag: tags.length ? tags.join(' · ') : null, pill };
}

/** A served in-app link, or null — only a same-origin path ("/…", never "//…"). */
export function ggHref(v: unknown): string | null {
  return typeof v === 'string' && v.startsWith('/') && !v.startsWith('//') ? v : null;
}

/** The 👀 watch line split so its trailing served names become links: when the
 *  served text ends with ": " + the served symbols joined by ", ", `lead` is the
 *  text before them; else `lead` is the whole text (the names are not cut). */
export function watchParts(w: GgWatch | null | undefined): { lead: string; trailing: boolean } | null {
  if (!w || typeof w.text !== 'string' || !w.text.trim()) return null;
  const syms = (w.symbols || []).map((s) => s?.symbol).filter((s): s is string => typeof s === 'string' && !!s);
  const tail = syms.length ? `: ${syms.join(', ')}` : '';
  if (tail && w.text.endsWith(tail)) return { lead: `${w.text.slice(0, w.text.length - tail.length)}: `, trailing: true };
  return { lead: w.text, trailing: false };
}

/* ---- 🔄 scan on open + 🎯 A+ line (2026-10-15, BUILD_SPEC5 §3.6 / §3.8) — every string SERVED. ---- */
export const GG_SCAN_PATH = '/chart-maps/gajjala/scan';
export type GgScanState = 'scanning' | 'idle' | 'closed';
export type GgScan = {
  state: GgScanState | string;
  on_demand?: boolean;
  started_at_et?: string | null;
  bars_through_et?: string | null;
  as_of_text?: string | null;
  scanning_text?: string | null;
  text?: string | null;
  note?: string | null;
  rescan_label?: string | null;
  rescan_title?: string | null;
};
/** One 🎯 row — `text` is the whole served line (W16); the FE prints it as is. */
export type GgAplusRow = {
  symbol: string;
  setup: GgSetup | string;
  setup_label?: string | null;
  frame?: string | null;
  trigger?: number | null;
  stop?: number | null;
  risk_pct?: number | null;
  since_et?: string | null;
  variant_label?: string | null;
  grade_label?: string | null;
  href?: string | null;
  text: string;
  /** 🚫 the served tag — owner only; null / absent → no chip. */
  broker_text?: string | null;
  /** 📌 the served trader tag (trader_names.text_for) — every viewer; null / absent → no chip. */
  trader_text?: string | null;
  /** 🎪 2026-10-29: the served Promo-circuit tag (promo_names) — every viewer; absent → no chip. */
  promo?: boolean | null;
  promo_text?: string | null;
};
export type GgEnterable = { title?: string | null; rows: GgAplusRow[]; empty_text?: string | null; note?: string | null };
export type GgScanResponse = {
  state: 'started' | 'reused' | 'waiting' | 'closed' | 'refused' | string;
  latest_at?: string | null;
  eta_sec?: number | null;
  poll_sec?: number | null;
  wait_max_sec?: number | null;
  text?: string | null;
};

const posFin = (x: unknown): x is number => fin(x) && x > 0;

/** The poll plan the SERVER sets: started / waiting with finite positive poll_sec + wait_max_sec → { firstMs =
 *  clamp(eta_sec ?? poll_sec, poll_sec, wait_max_sec) * 1000, everyMs = poll_sec * 1000, untilMs = wait_max_sec * 1000 };
 *  anything else (reused / closed / refused / a bad number) → null. Fractions allowed (tests serve small ones). */
export function ggScanPlan(r: GgScanResponse | null | undefined): { firstMs: number; everyMs: number; untilMs: number } | null {
  if (!r || (r.state !== 'started' && r.state !== 'waiting')) return null;
  const poll = r.poll_sec;
  const max = r.wait_max_sec;
  if (!posFin(poll) || !posFin(max) || max < poll) return null;
  const eta = r.eta_sec == null ? poll : r.eta_sec;
  if (!fin(eta)) return null;
  const first = Math.min(Math.max(eta, poll), max);
  return { firstMs: first * 1000, everyMs: poll * 1000, untilMs: max * 1000 };
}

/** The pass the POST waited for has landed: the served pass.at is a string, differs from the POST's latest_at, and no
 *  pass is running (scan.state !== 'scanning'). */
export function ggScanAdvanced(board: GgBoard | null | undefined, latestAt: string | null | undefined): boolean {
  const at = board?.pass?.at;
  if (typeof at !== 'string' || !at) return false;
  if (at === latestAt) return false;
  return board?.scan?.state !== 'scanning';
}

/* ---- 🚫 broker tag (2026-10-17, BUILD_SPEC12 §3.9, AMENDMENTS12 F2 / F5) — every word SERVED by tab.py. ---- */
/** The owner's add (POST {symbol}) / remove (DELETE /{symbol}) route — == the api route string (contracts check 7). */
export const GG_BROKER_PATH = '/chart-maps/gajjala/broker-flags';
/** tab.broker_block — `editable` false + `fault_text` when his list could not be read (F5: the add box hides, the
 *  served fault line shows; `empty_text` is never served then). */
export type GgBrokerFlags = {
  editable: boolean;
  symbols: string[];
  text: string;
  broker: string;
  toggle: string;
  empty_text?: string | null;
  add_label: string;
  add_placeholder: string;
  remove_title: string;
  fault_text?: string | null;
  /** 2026-11-09 (Ajay: "The ones I am reporting they are not on Fidelity put them at the bottom") — the served word for
   *  his names sitting at the END of every card board (tab.BROKER_BOTTOM_TEXT); absent on an older API, printed verbatim. */
  order_text?: string | null;
  /** 2026-11-25 (spec fidsec; his words are in lib/ggBrokerSection.ts) — the served 🧠 bottom-section block, RAW: parsed
   *  only by lib/ggBrokerSection.parseGgBrokerSection (the 👀 Watch section shape). Absent at 0 names / an older API. */
  section?: unknown;
};

/* ---- 💋 EMA Kiss & Fly "lifting off the 9 EMA" toggle (2026-11-11, kiss rvol spec addendum) ----
 * Ajay 2026-11-11: "Sort by relative volume, and closer to the EMA." and "This filter is needed for EMA Kiss atleast".
 * The server orders the 💋 cards and serves, per card, `kiss_now` (true / false / null) plus the `kiss_filter` words.
 * The toggle is a per-viewer view filter, default OFF: ON hides ONLY `kiss_now === false`; an unknown card stays and is
 * counted. It never reorders the cards it keeps, never changes a count, gate or push. UNMEASURED. */

/** The served block when this sub may show the toggle — the 💋 sub AND a served non-blank label; else null. */
export function ggKissFilterBlock(board: GgBoard | null | undefined, sub: GgSub | null | undefined): GgKissFilter | null {
  if (sub !== 'kiss_fly') return null;
  const b = board?.kiss_filter;
  if (!b || typeof b !== 'object') return null;
  return typeof b.label === 'string' && b.label.trim() ? b : null;
}

export type GgKissFilterSplit<T> = { visible: T[]; shown: number; hidden: number; unknown: number };

/** OFF → every card, in the served order. ON → drop `kiss_now === false` only (null / absent / anything else stays),
 *  the kept cards in the served order. `unknown` counts the kept cards whose flag is not a boolean. */
export function ggKissFilterSplit<T extends { kiss_now?: boolean | null }>(tiles: T[], on: boolean): GgKissFilterSplit<T> {
  const visible = on ? tiles.filter((t) => t?.kiss_now !== false) : tiles.slice();
  const unknown = visible.filter((t) => typeof t?.kiss_now !== 'boolean').length;
  return { visible, shown: visible.length, hidden: tiles.length - visible.length, unknown };
}

/** The served template with the three counts filled in; a missing / blank template → null (the FE types no word). */
export function ggKissFilterLine(block: GgKissFilter | null | undefined,
                                 n: { shown: number; hidden: number; unknown: number }): string | null {
  const tpl = block?.hidden_text_template;
  if (typeof tpl !== 'string' || !tpl.trim()) return null;
  return tpl.split('{shown}').join(String(n.shown))
    .split('{hidden}').join(String(n.hidden))
    .split('{unknown}').join(String(n.unknown));
}

/** Per-viewer convenience only (the emaFrames precedent): both directions in try/catch — a blocked store reads OFF. */
export const GG_KISS_FILTER_LS = 'gg-kiss-filter';
export function loadGgKissFilter(): boolean {
  try {
    return window.localStorage.getItem(GG_KISS_FILTER_LS) === '1';
  } catch {
    return false;
  }
}
export function saveGgKissFilter(on: boolean): void {
  try {
    window.localStorage.setItem(GG_KISS_FILTER_LS, on ? '1' : '0');
  } catch {
    /* losing it must cost nothing */
  }
}

/** 📺 2026-11-17 — Ajay 11-16: "the graphs in the videos are so clear like I can easily identify the trend / Why aren't our regular
 *  ones like that"; 11-17 "Yes to all defaults" → ON by default. Stored '1' = ON, '0' = OFF; absent or a blocked store = the default
 *  (ON); ANY other value = OFF — strict, so a future value never reads as ON. Key in the gg-kiss-filter style.
 *  Per viewer, per device (the 💋 precedent). Display only — no GET, no query param, no fetch reads it. */
export const GG_LOOK_LS = 'gg-video-look';
export const GG_LOOK_DEFAULT_ON = true;
export function loadGgLook(): boolean {
  try {
    const v = window.localStorage.getItem(GG_LOOK_LS);
    return v === null ? GG_LOOK_DEFAULT_ON : v === '1';
  } catch {
    return GG_LOOK_DEFAULT_ON;
  }
}
export function saveGgLook(on: boolean): void {
  try {
    window.localStorage.setItem(GG_LOOK_LS, on ? '1' : '0');
  } catch {
    /* losing it must cost nothing */
  }
}
/** The boards that offer 📺 (his call #3): the 🚩 5-min tab and 🧪 Audited; the 1-minute page later. */
export const GG_VIDEO_LOOK_VKEYS: ReadonlyArray<string> = ['gajjala', 'gajjala_audited'];
export const GG_LOOK_VIDEO_LABEL = '📺 Video view';
/** Says "4 AM", never the clock literal — the main-session contract greps this file for a second axis engine.
 *  Names the 🎾 exception — 138 of 141 read docs carry a prior tail, so the 🎾 sub he reads most does NOT get the clock axis or the
 *  taller chart. */
export const GG_LOOK_VIDEO_TITLE = 'Draw the cards like the replay videos: from the 4 AM pre-market open to the close with room on the right, 9 / 21 EMA over the candles, trigger and stop only, dark ground, taller chart. The 🎾 Reversal Squeeze card keeps its prior-session tail and its height, one slot per bar as today. Display only — no rule, alert or ring changes. Tap to turn off.';
/** 📍 2026-12-02 (spec pblines rev 5 §3.4, C10): GG_LOOK_VIDEO_TITLE is NOT edited (🧪 Audited shows it and never draws a 📍
 *  line). Control words only: the 📺 title gains this + the SERVED `pb_toggle.label`, only on a board that serves 📍 and in the
 *  👀 Watch layout that draws it. */
export const GG_LOOK_VIDEO_PB_JOIN = ' Also drawn while ticked: ';
