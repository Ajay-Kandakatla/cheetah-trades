/* 🎯 ggPoc — the served shape of the POC tracker sub on 🚩 Gajjala's 5-min page (2026-11-28, spec sipoc §3.4 / §3.6,
 * WP fe). Types only — nothing here is computed, sorted or formatted.
 *
 * Ajay 2026-11-28: "Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track
 * them on the SI tab stocks only.."
 *
 * Mirrors backend chart_maps/gajjala/si_poc_tab.block (BLOCK_KEYS / CARD_KEYS). Every field is optional and nullable: an
 * older API, a read fault or a half-written doc must never crash the panel (GgPoc.tsx guards every string with
 * servedText). Display + record only — no push, no alert, no gate, no sort. UNMEASURED. */
import type { CmAxis, CmTile } from './chartMaps';

/** A served `[key, label]` head pair (score_heads / state_heads / heads). */
export type GgPocHead = [string, string];

/** One scoreboard row (METRICS order, served): the cells by head key; `verdicts` carries the word's key for CSS only. */
export type GgPocScoreRow = {
  key?: string | null;
  cells?: Record<string, string | null | undefined> | null;
  verdicts?: Record<string, string | null | undefined> | null;
};

/** One state-table row (`va` / `side` / `result`): the cells by head key. */
export type GgPocStateRow = {
  key?: string | null;
  cells?: Record<string, string | null | undefined> | null;
};

/** One card chip: the served text; `tone` (good | warn | muted) is a CSS hook only. */
export type GgPocChip = { key?: string | null; text?: string | null; tone?: string | null };

/** One served day line under a card (`D+{k} {MM-DD}` and its state words). */
export type GgPocDayLine = { label?: string | null; text?: string | null };

/** One served chart day of the day picker — `key` rides the existing `span` query; `on` = the day the cards show. */
export type GgPocDayPick = { key?: string | null; label?: string | null; n?: number | null; live?: boolean | null; on?: boolean | null };

/** The card's chart: the CmTile PatternChart takes, plus the served frame and clock axis (as GgTile carries them). */
export type GgPocTile = CmTile & { tf?: string | null; axis?: CmAxis | null };

/** One card (CARD_KEYS): one name-day of the picked chart day. A card with no tile / no bars is never drawn. */
export type GgPocCard = {
  symbol?: string | null;
  href?: string | null;
  date?: string | null;
  next?: string | null;
  head_text?: string | null;
  chips?: GgPocChip[] | null;
  days?: GgPocDayLine[] | null;
  other_text?: string | null;
  arm_text?: string | null;
  live?: boolean | null;
  live_text?: string | null;
  tile?: GgPocTile | null;
};

/** One row of the unit table (every name-day): the symbol, its in-app link and the cells by head key. */
export type GgPocTableRow = { symbol?: string | null; href?: string | null; cells?: Record<string, string | null | undefined> | null };

/** One listing day of the unit table, newest first (served order). */
export type GgPocTableDay = { date?: string | null; label?: string | null; rows?: GgPocTableRow[] | null };

/** The 🎯 block (`board.poc`, the poc sub only). */
export type GgPocBlock = {
  title?: string | null;
  ask_text?: string | null;
  summary_text?: string | null;
  asof_text?: string | null;
  score_heads?: GgPocHead[] | null;
  score_rows?: GgPocScoreRow[] | null;
  looks_text?: string | null;
  held_text?: string | null;
  window_text?: string | null;
  split_text?: string | null;
  arm_text?: string | null;
  stop_text?: string | null;
  state_heads?: GgPocHead[] | null;
  state_rows?: GgPocStateRow[] | null;
  heads?: GgPocHead[] | null;
  days?: GgPocTableDay[] | null;
  card_days?: GgPocDayPick[] | null;
  card_day?: string | null;
  cards?: GgPocCard[] | null;
  rest_text?: string | null;
  shown_text?: string | null;
  excluded_text?: string | null;
  rule_label?: string | null;
  rule_text?: string | null;
  honesty?: string | null;
  empty_text?: string | null;
  fault_text?: string | null;
  faults_text?: string | null;
  n?: number | null;
  n_names?: number | null;
  n_days?: number | null;
};
