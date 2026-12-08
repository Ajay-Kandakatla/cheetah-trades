/* 🚦 QQQ flow — the owner-only read in the 👀 Watch head (2026-12-07, spec qqqflow rev 2 §3.8, WP fe-chip).
 *
 * Ajay 2026-12-07: "Also can you tell where the order book is moving to? today is it going to be bullish toward to qqq
 * or bearish? bake this automation please" · "But QQQ is based on tech you need to look at major AI and Chip and tech
 * related to stocks to constitute that".
 *
 * Types for the two SERVED payloads (backend orderflow/qqq_flow.py `build_read` / `empty_read`, and
 * orderflow/qqq_flow_ledger.py `payload`), the two paths, and the poll fallback. NO word, colour rule or number is
 * computed here or anywhere on the frontend: the chip prints `chip.text` verbatim and paints by the served `chip.tone`.
 * 🔴 Outside Gajjala's playbook — display only, UNMEASURED; nothing reads it. */

export const QQQ_FLOW_READ_PATH = '/orderflow/qqq-flow/read';
export const QQQ_FLOW_LEDGER_PATH = '/orderflow/qqq-flow/ledger';
/** Seconds to the next GET when a response carries no usable `refresh_s` (spec §3.10 — MINE, ops only). */
export const QQQ_FLOW_REFRESH_FALLBACK_S = 300;

/** Mirror of backend `qqq_flow.PAYLOAD_KEYS` (top-level keys, served order). */
export const QQQ_FLOW_KEYS = [
  'ok', 'kind', 'rule_rev', 'label', 'state', 'day', 'as_of', 'as_of_iso', 'served_at',
  'session', 'stale', 'refresh_s', 'pass',
  'chip', 'basket', 'groups', 'split', 'qqq', 'agreement', 'names', 'gaps', 'weights', 'book', 'fine_print',
] as const;

export type QqqFlowReadState = 'live' | 'last_pass' | 'last_session' | 'no_data';
export type QqqFlowTone = 'buy' | 'sell' | 'mixed' | 'none' | 'stale';
export type QqqFlowNameState = 'ok' | 'behind' | 'missing' | 'no_prints' | 'bad';
type Num = number | null;

export type QqqFlowBlocks = { n?: Num; buy_usd?: Num; sell_usd?: Num; net_usd?: Num; unsided_usd?: Num };

export type QqqFlowBreadth = {
  n_pos?: Num; n_neg?: Num; n_flat?: Num; weight_pos_pct?: Num; n_above_vwap?: Num; weight_above_vwap_pct?: Num;
  n_both?: Num; weight_both_pct?: Num; n_above_prev_close?: Num; text?: string | null;
};

export type QqqFlowMover = {
  symbol: string; group?: string | null; weight_pct?: Num; contrib?: Num; delta_pct?: Num; word?: string | null;
  text?: string | null;
};

export type QqqFlowBasket = {
  word: string | null; session?: string | null; late?: string | null; turning?: boolean | null;
  weighted_delta_pct: Num; late_weighted_delta_pct: Num; n: Num; n_ok: Num; weight_pct: Num; weight_ok_pct: Num;
  buy_usd: Num; sell_usd: Num; delta_usd: Num; blocks?: QqqFlowBlocks | null; breadth?: QqqFlowBreadth | null;
  leaders?: QqqFlowMover[] | null; laggards?: QqqFlowMover[] | null; text: string | null;
};

export type QqqFlowGroup = {
  key: string; label: string; n: Num; n_ok: Num; weight_pct: Num; word: string | null;
  weighted_delta_pct: Num; late_weighted_delta_pct: Num; delta_usd: Num; breadth?: QqqFlowBreadth | null;
  text: string | null;
};

/** One per-symbol row (`names[]`, and the `qqq` row beside them). */
export type QqqFlowName = {
  symbol: string; group?: string | null; weight_pct?: Num; w?: Num; contrib?: Num;
  state: QqqFlowNameState; behind_s?: Num; word: string | null; session?: string | null; late?: string | null;
  buy_usd: Num; sell_usd: Num; delta_usd: Num; delta_sh?: Num; volume_sh?: Num; delta_pct: Num;
  late_delta_sh?: Num; blocks?: QqqFlowBlocks | null; price?: Num; vwap?: Num; vs_vwap_pct: Num;
  above_vwap?: boolean | null; prev_close?: Num; vs_prev_close_pct: Num; coverage_pct?: Num; method?: string | null;
};

export type QqqFlowRead = {
  ok: boolean; kind: string; rule_rev: number; label: string; state: QqqFlowReadState;
  day: string | null; as_of: string | null; as_of_iso: string | null; served_at: string | null;
  session: string | null; stale: boolean; refresh_s: number | null;
  pass: { target: string | null; finished_at: string | null } | null;
  chip: { mark: string; word: string | null; tone: QqqFlowTone; text: string };
  basket: QqqFlowBasket | null;
  groups: QqqFlowGroup[] | null;
  split: { platforms?: string | null; chips?: string | null; text: string | null } | null;
  qqq: QqqFlowName | null;
  agreement: { state: string | null; text: string | null } | null;
  names: QqqFlowName[] | null;
  gaps: { n_behind: number; names?: string[] | string | null; max_behind_s?: Num; weight_behind_pct?: Num; text: string | null } | null;
  weights: {
    as_of?: string | null; source?: string | null; note?: string | null; fresh?: boolean | null; lookahead?: boolean | null;
    sessions_old?: Num; n?: Num; covered_weight_pct?: Num; left_out?: { symbol: string; weight_pct: Num }[] | null;
    text: string | null;
  } | null;
  book: { state: string; text: string | null } | null;
  fine_print: string[] | null;
};

/** The ledger payload (`qqq_flow_ledger.payload()`); the panel prints `lines` only, `lines[0]` = the primary cell. */
export type QqqFlowLedger = {
  ok: boolean; kind: string; label?: string | null; slots?: string[]; arms?: string[]; horizons?: string[];
  min_graded?: number; n_cells?: number; primary?: { slot: string; arm: string; horizon: string } | null;
  as_of?: string | null; live?: unknown; replay?: unknown; versus?: unknown; edge?: unknown; recent?: unknown[];
  lines: string[]; fine_print?: string[] | null;
};
