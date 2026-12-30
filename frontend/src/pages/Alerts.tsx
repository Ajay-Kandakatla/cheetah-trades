/* Alerts — the dedicated "what actually pushed to my phone" page.
 *
 * Ajay 2026-09-05: "Do we have the same logic in back end demand for the ones
 * that I get alerts. Would it be the same list of stocks.. Also can I go to a
 * dedicated page to see the list of alerts? May be add it to recent alerts or
 * something?"
 *
 * The honest answer to the first question is NO, and this page is built to
 * make that visible rather than paper over it:
 *   - the Demand board is a closed-bar scan over the full universe with an
 *     R:R floor; the phone gets LIVE names at or above the cap floor, once
 *     per band per day, through alert_gates.py (room ≥ 5% to the first band
 *     overhead, print ≤ 1% above the demand band). Different lists by design.
 *     The cap floor is SERVED (`gate.min_cap_txt`, from demand_alerts.
 *     MIN_CAP_USD through the backend's one formatter) and never typed here —
 *     review 2026-09-14 F5: this page still printed the OLD floor four days
 *     after it moved; a figure typed in the FE drifts from the constant.
 *   - the status strip says, per pass, when it last ran, what it found
 *     (`reason`: store empty / board warming / snapshot failed) and how many
 *     names it SKIPPED at the gate — so a quiet phone reads "14 skipped:
 *     room < 5%", not "nothing happened".
 *   - `in_session` is the CLOCK, not proof the crons are alive (review
 *     2026-09-05: a cron dead since 10:02 read as "passes running" at 14:30).
 *     Each pass's stamp is measured against its own cadence and called STALE
 *     when overdue; the header only says "reported within cadence" when all
 *     three did.
 *   - a 🔔 chip on the Demand board / zone-edge rows (AlertedTodayChip) marks
 *     the overlap; it links here with ?ticker=&days=1.
 *
 * Every time on this page is ET (push_history.ts is a UTC epoch; formatted in
 * America/New_York). Rows carry the FULL body — the lock screen clips it —
 * and their delivery line: a row with no device targeted is shown as NOT
 * delivered (muted kind / no subscription), never as an alert that rang.
 *
 * Data: GET /notifications/recent?kinds=&since=&ticker=&limit= (push_history
 * + sepa_breakouts, 90-day TTL, recorded since 2026-05-21) and
 * GET /alerts/status (zone_edge_latest + alert_pass_latest docs).
 *
 * Supply & Demand scope only — configured price-structure alerts, not advice.
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { AlertChartButton } from '../components/AlertChartButton';
import { TickerChips } from '../components/TickerChips';
import { AlertItems, splitAtSymbol, type AlertItem } from '../components/AlertItems';
import { API } from '../lib/apiBase';
import { useAlertHistory, foldedCount, MAX_LIMIT, type AlertRow } from '../hooks/useAlertHistory';
import {
  GAJJALA_CROSS_PUSH_OFF_SINCE, ZONE_KINDS, etDayHeading, etDayKey, etFromIso, etFromTs, kindLabel, kindText, startOfEtDay,
  todayEtKey,
} from '../lib/alertKinds';
import { RulesInfo } from '../components/RulesInfo';
import { EnterableChip } from '../components/EnterableChip';
/* 🎪 2026-10-29 (BUILD_SPEC32 D4): the board's ONE source-tag chip, reused — it prints the served promo_text only. */
import { GgTraderChip } from '../components/GgTraderChip';

/* ── status (GET /alerts/status) ─────────────────────────────────────────── */

type PassCounts = Record<string, number | null | undefined>;
export type PassStatus = {
  as_of: string | null;
  date: string | null;
  counts: PassCounts;
  /** Why a pass that ran read nothing: "zone store empty for today", "board
   *  empty or warming", "snapshot failed: …". Rendered, never swallowed. */
  reason?: string | null;
  /** The cron's schedule in seconds (backend alert_status.CADENCE_SEC). An
   *  older API omits it → the PASSES fallback below. */
  cadence_sec?: number | null;
  /** Words, not seconds: a once-a-day pass has no cadence (the backend sends
   *  `cadence_sec: null` and a `schedule` string like "17:42 ET, trading
   *  days"). An older API omits it → 'once a trading day'. */
  schedule?: string | null;
  /** 🚩 gajjala_setup only (2026-10-13 E3): today's shadow A+ records, newest
   *  first (backend alert_status.read_gajjala_shadow). An older API omits it. */
  shadow_items?: GgShadowItem[] | null;
  /** 🧠 gajjala_potential only (2026-10-15): today's tracker docs, newest first
   *  (backend alert_status.read_gajjala_potentials). An older API omits it. */
  potential_items?: GgPotentialItem[] | null;
  /** 🧠 gajjala_potential only (📌 2026-10-27, critic F2): the `trader_held`
   *  counter's words — backend trader_names.TRADER_HOLD_TEXT, served only when
   *  the latest pass counted one. Printed, never typed here. */
  trader_held_text?: string | null;
  /** 🧠 gajjala_potential only (🎪 2026-10-29, critic F3): the `promo_held`
   *  counter's words — backend promo_names.PROMO_HOLD_TEXT, served only when
   *  the latest pass counted one. Printed, never typed here. */
  promo_held_text?: string | null;
  /** 🧠 gajjala_potential only (⚡ 2026-11-11, entry spec §3.1 [C7]): the ⚡ line — backend
   *  break_watch.summary_text over today's rows' `brk_state`, served only when some row has one. Printed verbatim,
   *  never composed here. An older API omits it. */
  brk_summary?: string | null;
  /** 🎢 🗺️ the two tape-burst passes only (2026-10-14): the clock their cron
   *  arm self-gates on, "HH:MM" ET, built from trade_flash.WATCH_OPEN_ET /
   *  WATCH_CLOSE_ET. An older API omits it → the pass is never judged stale. */
  window?: { open?: string | null; close?: string | null } | null;
  /** 🎚️ tape_control only (2026-10-16): one row per pinned name, served by
   *  backend alert_status.read_tape_control (tape_control.status_block). Each
   *  `text` is the backend's own sentence — printed, never recomposed. An older
   *  API omits it. */
  pins?: TapeControlPin[] | null;
  /** 🎚️ tape_control only (2026-10-16): the pass note (UNMEASURED + the
   *  tick-rule sentence), served by alert_status.read_tape_control. An older
   *  API omits it. */
  note?: string | null;
};
/** One 🎚️ pinned name as tape_control.status_block serves it. `state` picks
 *  the tone only; `text` is the words; `url` the Tape tab deep link. */
export type TapeControlPin = {
  symbol: string; date: string; until: string | null; active: boolean;
  state: 'waiting' | 'no_read' | 'in_control' | 'not_in_control' | 'expired';
  text: string; url: string | null; rang: string[];
};
/** One shadow A+ as the ledger recorded it. `text` is the push's own item
 *  line (alerts.compose) — printed, never recomposed; `url` is the deep link
 *  the push would have opened; `at` is when the shadow claim was written (ET). */
export type GgShadowItem = {
  date: string | null; symbol: string | null; setup?: string | null; at?: string | null;
  entry_bar_t?: string | null; frame?: string | null; trigger?: number | null; stop?: number | null;
  risk_pct?: number | null; text?: string | null; url?: string | null; note?: string | null;
  /** 🎪 2026-10-29: the served Promo-circuit tag (promo_names) — absent on an untagged row. */
  promo?: boolean | null; promo_text?: string | null;
};
/** One 🧠 potential as the tracker recorded it (alert_status PotItem). `text`
 *  is the push's own line (potential.line) — printed, never recomposed; `url`
 *  the tab deep link; `at` the first sighting (ET ISO); `push_state` what the
 *  claim settled to (null = never claimed); `held` the LAST hold reason. */
export type GgPotentialItem = {
  date: string | null; symbol: string | null; setup?: string | null; at?: string | null;
  kind?: string | null; text?: string | null; url?: string | null;
  push_state?: string | null; push_at?: string | null; held?: string | null;
  /** 📌 2026-10-27 (critic F2): a 📌 trader hold's served words
   *  (trader_names.TRADER_HOLD_TEXT) — present only on such a row. */
  held_text?: string | null;
  /** 🎪 2026-10-29: the served Promo-circuit tag (promo_names) — absent on an untagged row. */
  promo?: boolean | null; promo_text?: string | null;
  /** ⚡ 2026-11-11 (entry spec §3.1 [C7]): the doc's `brk.state` (alert_status BRK_STATES) and its served words
   *  (break_watch.track_text) — present only on a doc an armed-plan break was recorded on. Printed verbatim. */
  brk_state?: string | null; brk_text?: string | null;
};
export type AlertsGate = {
  min_room_pct: number;
  max_above_demand_pct: number;
  /** The cap floor (demand_alerts.MIN_CAP_USD) as a number and as the words
   *  the backend's cap_floor_txt makes of it. An older API omits both → the
   *  phrase falls back to "cap-floored" and never types a figure. */
  min_cap_usd?: number | null;
  min_cap_txt?: string | null;
};
export type AlertsStatus = {
  in_session: boolean;
  now_et: string;
  gate: AlertsGate;
  passes: Record<string, PassStatus | undefined>;
  disclaimer?: string;
};

/** The served cap-floor words plus "+", else "cap-floored" — the FE never
 *  types the figure (review 2026-09-14 F5). */
export function capFloorPhrase(gate: Partial<AlertsGate> | null | undefined): string {
  const txt = typeof gate?.min_cap_txt === 'string' ? gate.min_cap_txt.trim() : '';
  return txt ? `${txt}+` : 'cap-floored';
}

/* Order + wording of the intraday passes. The cadence fallbacks mirror
 * backend/crontab (zone_edge every minute in session; the two 5-minute
 * checks) and are used only when the API sends no cadence_sec.
 * 🔑 key_level_alert (2026-09-25) rides zone_edge's every-minute crontab line
 * (backend CADENCE_SEC derives it from zone_edge's), so it is judged on the
 * same minute clock. Its KIND ships OFF; the pass still runs and records its
 * counters, so a quiet close reads as quiet-with-a-reason. */
export const PASSES: { key: string; label: string; fallbackCadenceSec: number }[] = [
  { key: 'zone_edge',         label: '🚀 🧲 Zone edge',             fallbackCadenceSec: 60 },
  { key: 'zone_bounce_alert', label: '🪃 Intraday demand turn',   fallbackCadenceSec: 300 },
  { key: 'demand_alert',      label: '🧲 Reversal at demand',      fallbackCadenceSec: 300 },
  { key: 'key_level_alert',   label: '🔑 Key levels',              fallbackCadenceSec: 60 },
  /* 🧬 med_catalyst (2026-09-29) rides promo_live's every-5-minutes crontab
   * line (04:00–19:55 ET on trading days); backend CADENCE_SEC says 300. */
  { key: 'med_catalyst',      label: '🧬 Medical catalysts',       fallbackCadenceSec: 300 },
  /* 🚩 gajjala_setup (2026-10-13) — its own every-5-minutes crontab line
   * (04:01–20:01 ET on trading days); backend CADENCE_SEC says 300. It ships in
   * SHADOW: the row says "shadow — not sent" (gajjalaChipText below). */
  { key: 'gajjala_setup',     label: '🚩 Gajjala A+ setups',       fallbackCadenceSec: 300 },
  /* 🧠 gajjala_potential (2026-10-15). Ajay: "Give me an alert all continous
   * tracker on these specifically when I get alert I will jump on to ride the
   * wave". It rides the 🚩 pass's 5-minute line (chart_maps/gajjala/run.py →
   * potential.run_pass) and records its OWN pass doc — the key_level precedent:
   * rides another pass, own row, so the header reads "all 7 passes". LIVE: this
   * row never says shadow (ggPotentialChipText below). */
  { key: 'gajjala_potential', label: '🧠 Gajjala potentials',      fallbackCadenceSec: 300 },
];

/* 🚩 / 🧠 Gajjala's 1-min page (2026-10-27, BUILD_SPEC27). Both ride the 🚩 line through the 1-minute loop its pass
 * spawns (chart_maps/gajjala/run_1m.py) — about once a minute, so backend CADENCE_SEC says 60 and a stamp older than
 * staleAfterSec(60) reads stale. Shadow 2026-10-27 to 10-28; LIVE since 2026-10-29 by his call (BUILD_SPEC29 D2 —
 * "Only give me Gajjalas chart notifications from both tabs,"). The labels carry no mode word: the 🚩 row's chips are
 * gajjalaChipText's (its shadow words stay for a shadow count) and the 🧠 row's ggPotentialChipText's, with the same
 * headline as the 5-minute rows (`pushed`). HIS CALL #12: keep or drop these rows.
 * 2026-10-27 (critic finding 1/2): their OWN strip, the TAPE_PASSES precedent — inside PASSES they turned the header
 * into "⚠ 2 of 9 passes" whenever the 1-minute page is switched off (GAJJALA_1M_ENABLED), and the "all 7 passes" line
 * speaks for the passes that can ring the phone. */
export const GG1M_PASSES: { key: string; label: string; fallbackCadenceSec: number }[] = [
  { key: 'gajjala_1m_setup',     label: '🚩 Gajjala 1-min A+ setups',  fallbackCadenceSec: 60 },
  { key: 'gajjala_1m_potential', label: '🧠 Gajjala 1-min potentials', fallbackCadenceSec: 60 },
];

/* 🧪 Gajjala · Audited (2026-11-01, gg-audited spec §3.8 [C4]). Ajay: "I would like you to create a new tab for Gajjals
 * when you modifiy with audit of End of day.." "Gajjals-Audited" "So we can keep track of improvements on this tab".
 * The audit overlay rides the 🚩 5-minute pass (backend CADENCE 300) and records every audited A+ in SHADOW — it never
 * rings. So it gets its OWN strip under its own "never sent" eyebrow, after the 1-minute block: never under "they ring
 * your phone", never in PASSES (the header count speaks for the passes that can ring), never a /notifications toggle
 * (not a pref kind). Its counters are the 🚩 A+ gate's (one pipeline) and print with the 🚩 chip words. HIS CALL #11:
 * keep or drop this row. */
export const GGA_PASSES: { key: string; label: string; fallbackCadenceSec: number }[] = [
  { key: 'gajjala_audited_setup', label: '🧪 Gajjala · Audited A+ (shadow — recorded, never sent)', fallbackCadenceSec: 300 },
];

/* 🥇 Luk's pass (2026-11-01, luk-tab spec §3.12 / WP-D). Ajay: "pic the next best one like Gajjala … Implement their
 * strategy". Luk's pass is a detached child of the 🚩 5-minute pass (backend CADENCE derived = 300). LIVE since
 * 2026-11-01 by his call — Ajay 2026-11-01: "Lets make it live. also alerts too." (backend luk/constants.LUK_PUSH_MODE
 * "live"; anything else = shadow, recorded and never sent). A pref kind since that day: alertKinds.ts,
 * useNotificationPrefs.ts and the /notifications row (off in default_prefs, in the owner keep-set). Its OWN strip
 * right after the 🚩 1-minute block and before the 🧪 strip; its counters print with the 🚩 A+ chip words (one
 * pipeline). Never in PASSES — the header count is HIS CALL — and never in GG1M_PASSES / TAPE_PASSES / DAILY_PASSES.
 * The label carries no mode word (the 1-minute rule above); renaming it = HIS CALL #9. */
export const LUK_PASSES: { key: string; label: string; fallbackCadenceSec: number }[] = [
  { key: 'luk_setup', label: '🥇 Luk\'s pass', fallbackCadenceSec: 300 },
];

/* 🩳 The High SI 9/21 EMA cross pass (2026-11-23, high-SI spec §3.9). Ajay 2026-11-23: "And also add alerts for these
 * talks when they are crossing EMA, 9 EMA over 21 EMA." The step rides the 🚩 5-minute pass (backend
 * chart_maps/gajjala/high_si_cross.run_step; cadence 300) and rang his phone from GAJJALA_SI_CROSS_LIVE_SINCE (the ONE
 * typed date, lib/alertKinds); switched off since GAJJALA_CROSS_PUSH_OFF_SINCE (Ajay 24 Nov 2026: "ok remove EMA entry
 * alerts and divergence alerts." — clean-alerts spec §3.4): the pass still runs and counts, nothing is sent. Its OWN strip right after the 🥇 Luk block and before the 🧪 strip — the Luk precedent:
 * never in PASSES (the header count is HIS CALL #16), never in GG1M_PASSES / LUK_PASSES / GGA_PASSES / TAPE_PASSES.
 * Its counters print with ggSiCrossChipText; the not-listed reasons (floats_disagree among them) stay in the hover. */
export const GGS_PASSES: { key: string; label: string; fallbackCadenceSec: number }[] = [
  { key: 'gajjala_si_cross', label: '🩳 High SI 9/21 EMA crosses', fallbackCadenceSec: 300 },
];

/* 🎢 🗺️ The two tape-burst passes (2026-10-14). Ajay: "I need a tape burst
 * notification specific for High Beta stocks from the reselinet separately and
 * also other tape bursts from the Chart Maps page". Both ride the
 * trade-flash-watch crontab line (every 5 minutes), whose arm self-gates to
 * 09:32–16:00 ET — so they get their OWN strip: inside PASSES they would read
 * "⚠ 2 of 8 passes" every pre-market and after 16:05 on zone_edge's 04:00–20:00
 * clock, and the "all N passes" line would vouch for a window they never run
 * in. They are judged stale only while `now_et` sits inside the SERVED window.
 * Both kinds are LIVE: nothing on these rows says shadow. */
export const TAPE_PASSES: { key: string; label: string; fallbackCadenceSec: number }[] = [
  { key: 'tape_burst_highbeta',  label: '🎢 High-Beta tape bursts',  fallbackCadenceSec: 300 },
  { key: 'tape_burst_chartmaps', label: '🗺️ Chart Maps tape bursts', fallbackCadenceSec: 300 },
];
const TAPE_KEYS_SET = new Set(TAPE_PASSES.map((m) => m.key));
/* 🎚️ tape_control (2026-10-16). Ajay: "I wwant you to alert me when the
 * Buyers are winning in tape for IREN today." It rides the same trade-flash
 * line (every 5 minutes) and is judged only inside the SERVED window, like the
 * two tape-burst rows. LIVE — this row never says shadow. NOT in PASSES: the
 * header's "all 7 passes" speaks for the intraday zone/setup passes only. Its
 * own row sits under the 🎢 🗺️ strip, with one line per pinned name. */
export const TAPE_CONTROL_PASS = { key: 'tape_control', label: '🎚️ Buyers in control — pinned names', fallbackCadenceSec: 300 };

/** Where a tape pass's own clock stands: the served window and whether the
 *  SERVER's now (`now_et`, an ET ISO stamp — its HH:MM is the ET wall clock)
 *  sits inside it on a session day. No window served → `inside: false`, so an
 *  older API never paints a stale row it cannot judge. */
export function tapeWindow(pass: PassStatus | undefined, status: Pick<AlertsStatus, 'in_session' | 'now_et'> | null):
    { open: string | null; close: string | null; inside: boolean } {
  const hhmm = (x: unknown) => (typeof x === 'string' && /^\d\d:\d\d$/.test(x.trim()) ? x.trim() : null);
  const open = hhmm(pass?.window?.open);
  const close = hhmm(pass?.window?.close);
  const now = typeof status?.now_et === 'string' ? status.now_et.slice(11, 16) : '';
  const inside = !!(status?.in_session && open && close && /^\d\d:\d\d$/.test(now) && now >= open && now < close);
  return { open, close, inside };
}

/* The once-a-day passes (2026-09-20). They are NOT part of the three-pass
 * cadence health read above — `sessionLine` still speaks for the intraday
 * gate only, and a daily pass that has not run at 10:00 is not late. They get
 * their own strip so a silent morning still has a stamp and a reason. */
const DAILY_PASSES: { key: string; label: string }[] = [
  { key: 'earnings_reaction',    label: '📣 Earnings beat, institutions bought' },
  { key: 'board_arrival:bonde',  label: '✨ New on 📈 Bonde' },
  { key: 'board_arrival:growth', label: '✨ New on 🚀 Explosive Growth' },
  /* 💎 growth/quality_alerts.py (2026-09-22). The one daily pass whose KIND
   * ships OFF — it is here anyway, because "why was my phone quiet" is exactly
   * the question the day he switches it on. Its counters name their own
   * reasons (no_capital_period, baseline, same_period, no_upgrade), so a
   * legitimately silent evening reads as silent-with-a-reason, not as a dead
   * cron. */
  { key: 'capital_quality_upgrade', label: '💎 Capital quality improved' },
  /* 🌙 overnight/push.py (2026-10-19). Ajay: "Can you do an over night scan for
   * all the stocks they are all growing over night". One pass per trading
   * morning; its kind ships OFF (his call) — carried for the 💎 reason. */
  { key: 'overnight_movers', label: '🌙 Overnight movers' },
];
/* An older API sends no `schedule`; the page says how often, never WHEN — a
 * slot typed here would drift from the crontab the way the cap floor did. */
const DAILY_SCHEDULE_FALLBACK = 'once a trading day';

export function cadenceOf(pass: PassStatus | undefined, meta: (typeof PASSES)[number]): number {
  const n = Number(pass?.cadence_sec);
  return Number.isFinite(n) && n > 0 ? n : meta.fallbackCadenceSec;
}

export function cadenceText(sec: number): string {
  if (sec === 60) return 'every minute';
  if (sec % 60 === 0) return `every ${sec / 60} min`;
  return `every ${sec} s`;
}

/** A same-day stamp older than this while the session is open is a stalled
 *  cron, not a quiet tape: 5 min for the minute pass, 15 min (three missed
 *  slots) for the 5-minute passes. */
export function staleAfterSec(cadenceSec: number): number {
  return Math.max(300, 3 * cadenceSec);
}

export type PassHealth = 'fresh' | 'stale' | 'other_day' | 'ran_unstamped' | 'none';

/* The ET day a pass belongs to: its own `date` when written, else the day of
 * its stamp. Used to decide "today" for the skip note under an empty list. */
function passDay(p: PassStatus | undefined): string | null {
  if (!p) return null;
  if (p.date) return p.date;
  if (p.as_of) {
    const t = Date.parse(p.as_of);
    if (Number.isFinite(t)) return etDayKey(t / 1000);
  }
  return null;
}

/** Where a pass stands against its own schedule, judged on the SERVER clock
 *  (`now_et`) so a browser with a wrong clock cannot fake a stall. */
export function passHealth(
  pass: PassStatus | undefined, status: Pick<AlertsStatus, 'in_session' | 'now_et'>, today: string, cadenceSec: number,
): { health: PassHealth; ageSec: number | null } {
  if (!pass) return { health: 'none', ageSec: null };
  const day = passDay(pass);
  if (!pass.as_of) {
    // A pre-2026-09-05 zone_edge doc from a cold store: it ran (there is a
    // reason and a date) but stamped no time. Never "no pass yet today".
    return { health: pass.reason && day === today ? 'ran_unstamped' : 'none', ageSec: null };
  }
  if (day !== today) return { health: 'other_day', ageSec: null };
  const t = Date.parse(pass.as_of);
  const serverNow = Date.parse(status.now_et);
  const n = Number.isFinite(serverNow) ? serverNow : Date.now();
  const ageSec = Number.isFinite(t) ? Math.round((n - t) / 1000) : null;
  if (status.in_session && ageSec != null && ageSec > staleAfterSec(cadenceSec)) return { health: 'stale', ageSec };
  return { health: 'fresh', ageSec };
}

/** The header line. "Session open" is the clock; "reported within cadence" is
 *  evidence — it is only said when every pass has a fresh stamp. */
export function sessionLine(status: AlertsStatus, today: string): string {
  if (!status.in_session) return 'Outside the session — nothing runs until the next open.';
  const late = PASSES.filter((m) => {
    const p = status.passes?.[m.key];
    return passHealth(p, status, today, cadenceOf(p, m)).health !== 'fresh';
  }).length;
  // Counted from PASSES, never a typed word (critic 2 #8): "all three" went
  // stale the day the 🔑 pass joined.
  if (late === 0) return `Session open — all ${PASSES.length} passes reported within cadence.`;
  return `Session open (clock) — ⚠ ${late} of ${PASSES.length} passes not reporting on cadence, see below.`;
}

/* Skip counters → chip text. Anything not listed still shows, as "N <key>",
 * so a counter the backend adds later is never silently dropped. */
function skipChipText(key: string, n: number, gate: AlertsStatus['gate']): string | null {
  switch (key) {
    case 'skipped_room':      return `${n} skipped: room < ${gate.min_room_pct}%`;
    case 'skipped_proximity': return `${n} skipped: > ${gate.max_above_demand_pct}% above band`;
    case 'skipped_cap':       return `${n} skipped: cap`;
    case 'unknown_cap':       return `${n} skipped: cap unknown`;
    case 'stale_print':       return `${n} stale print`;
    case 'unknown_prev':      return `${n} no prev close`;
    case 'unknown_room':      return `${n} no room read`;
    /* Ajay 2026-09-09, after CASY. The direction counter shipped that morning
     * and was never listed here, so the quietest gate of the three was the one
     * the page could not explain. */
    case 'skipped_direction': return `${n} skipped: no reversal off demand`;
    case 'skipped_knife':     return `${n} skipped: falling knife`;
    case 'skipped_mood':      return `${n} skipped: turn not bullish`;
    case 'skipped_floor':     return `${n} skipped: band floor was pierced`;
    /* 🎯 2026-09-15. A divergence guard, not a gate: every demand push has
     * already passed the same room, proximity and floor reads the ENTERABLE
     * verdict is built from, so a BLOCKED read at this point means the two
     * engines disagree. The label says so, because a counter nobody can
     * interpret is how a quiet phone gets blamed on the wrong thing. */
    case 'skipped_not_enterable':
      return `${n} skipped: not enterable (BLOCKED read — should be 0; a non-zero count is a bug to report)`;
    /* ── the once-a-day passes (2026-09-20) ──────────────────────────────
     * These counters explain a silent daily pass the way the zone counters
     * explain a quiet phone. `first_pass` is a flag, not a count: the very
     * first run of a board ledger records the cohort it finds as the
     * baseline and pushes nothing — otherwise the first pass would ring for
     * every name already on the board. */
    case 'first_pass':        return 'first pass — baseline recorded, nothing pushed';
    case 'since_tracking':    return `${n} arrived since tracking began`;
    /* `fresh` is counted BEFORE the sends (board_arrival.run: the candidates
     * whose (board, symbol) key is not in the ledger yet). On a WET pass those
     * are the names the pass then rang — so "not yet pushed" read backwards,
     * naming the pushed set as the un-pushed one. "new this pass" is true of
     * both runs: a dry run reports what it would ring, a wet run what it did. */
    case 'fresh':             return `${n} new this pass`;
    case 'claimed_elsewhere': return `${n} claimed by another pass`;
    case 'skipped_timing_unknown': return `${n} skipped: report timing unknown`;
    case 'fetch_failed':      return `${n} surprise fetches failed`;
    case 'dropped_not_last_bar': return `${n} reacted on an older bar`;
    /* 🧬 fix round 3 (2026-09-29): the medical kind ships in SHADOW — the pass
     * runs the full gate and records what WOULD have pushed, but sends nothing
     * until the backend switch (catalysts/medical/alerts.SHADOW) is flipped. The
     * flag chip explains a silent phone; the count chip says what it held back. */
    case 'shadow_mode':       return '🧬 shadow — nothing is sent';
    case 'shadow':            return `🧬 shadow — ${n} would have pushed this pass`;
    /* fix round 4 (critic #5): the pass doc is replaced every 5 minutes, so the
     * per-pass count is gone one pass later — this one is counted from the
     * stored events (push.state = "shadow") of the session, and it stays. */
    case 'shadow_session':    return `🧬 shadow — ${n} would have pushed this session`;
    /* 🌙 overnight_movers (2026-10-19): the push gate's skip counters, in
     * words — no floor typed here (the figures live in overnight/push.py). */
    case 'skipped_thin':        return `${n} skipped: thin overnight $ volume`;
    case 'skipped_leveraged':   return `${n} skipped: leveraged / inverse ETF`;
    case 'skipped_lev_unknown': return `${n} skipped: leverage unknown`;
    case 'skipped_not_up':      return `${n} not up overnight`;
    case 'skipped_price':       return `${n} skipped: under the share-price floor`;
    default: return null;
  }
}
/* 🚩 gajjala_setup (2026-10-13) reuses the medical shadow counters
 * (`shadow_mode` / `shadow` / `shadow_session`) — the words are its own, so a
 * 🚩 row never wears the 🧬 emoji. Its refusals name why an A+ stayed quiet:
 * pre-market, his first 15 minutes, outside his push windows (no typed times:
 * a half day ends 17:00, not 20:00), a closed day, an A+ found late (its entry
 * bar closed more than one pass ago), or one already recorded today. */
function gajjalaChipText(key: string, n: number): string | null {
  switch (key) {
    /* 2026-10-15 W20: narrowed to A+ — the 🧠 row right under it rings live. */
    case 'shadow_mode':          return '🚩 shadow — not sent (no A+ reaches your phone yet)';
    case 'shadow':               return `🚩 shadow — not sent: ${n} A+ recorded this pass`;
    case 'shadow_session':       return `🚩 shadow — not sent: ${n} A+ recorded today`;
    case 'suppressed_premarket': return `${n} A+ held: pre-market`;
    case 'suppressed_first15':   return `${n} A+ held: first 15 minutes`;
    case 'suppressed_window':    return `${n} A+ held: outside his push windows`;
    case 'suppressed_closed':    return `${n} A+ held: market closed`;
    case 'suppressed_halt':      return `${n} A+ held: just resumed from a halt`;
    case 'suppressed_exhausted': return `${n} A+ held: after-hours, regular session too extended`;
    case 'late':                 return `${n} A+ found late (bar older than one pass), not sent`;
    case 'claimed_before':       return `${n} A+ already recorded today`;
    case 'not_aplus_variant':    return `${n} listed variant, never sent`;
    /* 2026-10-20 (the MMA finding): an A+ whose trigger is not above its stop —
     * a one-print reference bar — is refused at the gate (the detectors refuse
     * it first) and recorded, never rung. */
    case 'no_risk':              return `${n} A+ held: trigger = stop (no risk), never sent`;
    default: return null;
  }
}
/* 🎢 🗺️ tape-burst counters (orderflow/tape_burst_kinds._served) → words. Every
 * count is a FRESH burst (AMENDMENTS A3); the ⚡ zone kind is muted on his phone
 * since 2026-09-08, so a burst it recorded is "recorded", never "sent" (A4). A
 * High-Beta name's burst AT a zone rings as 🎢 (A5) — `at_zone` says so. The
 * re-sighting counters (`dup_same`, `dup_earlier`) are not fresh and never show
 * on these rows, not even in the hover title (TAPE_HIDDEN_KEYS). */
export function tapeBurstChipText(key: string, n: number): string | null {
  switch (key) {
    case 'dup_trade_flash': return `${n} recorded as ⚡ trade flash (muted on your phone)`;
    case 'at_zone':         return `${n} at a zone — sent as 🎢 (not ⚡)`;
    case 'dup_kind':        return `${n} already sent by the other tape kind`;
    case 'no_tape':         return `${n} names with no regular prints in the window`;
    case 'under_floor':     return `${n} names under the house share-price floor — not read`;
    case 'skipped_budget':  return `${n} names not read (poll time budget)`;
    case 'tabs_old':        return `${n} Chart Maps tabs not opened since the last session — not watched`;
    default: return null;
  }
}
const TAPE_CHIP_KEYS = ['dup_trade_flash', 'at_zone', 'dup_kind', 'no_tape', 'under_floor', 'skipped_budget', 'tabs_old'];
const TAPE_HIDDEN_KEYS = ['dup_same', 'dup_earlier'];
/* 🧠 gajjala_potential counters (potential.COUNT_KEYS, 2026-10-15) → words
 * (BUILD_SPEC4 W19). The kind is LIVE: no word here says shadow. `pushed` is a
 * send that reached at least one device (sent > 0) — the headline says
 * "pushes delivered"; a send no device took is its own `no_target` chip.
 * `claimed_before` counts only a re-read doc that already carries a push.
 * `potential` (= armed + building) and `dry` stay in the hover title. */
export function ggPotentialChipText(key: string, n: number, traderHeldText?: string | null,
                                    promoHeldText?: string | null): string | null {
  switch (key) {
    case 'tracked_today':     return `🧠 ${n} potentials today`;
    case 'new':               return `${n} new this pass`;
    case 'armed':             return `${n} trigger armed`;
    case 'building':          return `${n} building`;
    case 'muted':             return `${n} held: his first 15 minutes`;
    case 'outside_hours':     return `${n} held: outside the push hours`;
    case 'closed_day':        return `${n} held: market closed`;
    case 'stale_tape':        return `${n} waiting: no print in the last bar`;
    /* AMENDMENTS4 D9 (a Cheetah default, not his): a potential first seen by
     * a join pass is tracked, never rung. The counter is potential.COUNT_KEYS'
     * `joined` (the held REASON is `joined_midsession`, a row word below). */
    case 'joined':            return `${n} joined mid-session: tracking, not ringing`;
    case 'claimed_before':    return `${n} already claimed this session`;
    case 'no_target':         return `${n} no device took it (toggle off, quiet hours or none registered)`;
    case 'failed':            return `${n} send failed`;
    case 'graveyard':         return `${n} moved to the graveyard`;
    /* 📌 2026-10-27 (critic F2): BUILD_SPEC26 A2's hold. Its words are SERVED
     * (pass.trader_held_text); an older API without them keeps the page's
     * generic counter words (the key, de-underscored). */
    case 'trader_held':       return traderHeldText && traderHeldText.trim() ? `${n} ${traderHeldText}` : `${n} trader held`;
    /* 🎪 2026-10-29 (critic F3): the 🎪 add's hold, the 📌 rule — its words
     * are SERVED (pass.promo_held_text); an older API without them keeps the
     * generic counter words (the key, de-underscored). */
    case 'promo_held':        return promoHeldText && promoHeldText.trim() ? `${n} ${promoHeldText}` : `${n} promo held`;
    /* 2026-11-11 (entry spec §3.3 / §3.4, Ajay "Also apply your proposal too."): proposal #1 holds a building doc until
     * it arms; proposal #2 holds a second 🧠 of a name that already rang today (potential.COUNT_KEYS). */
    case 'building_held':     return `${n} held until armed`;
    case 'name_held':         return `${n} held: the name already rang`;
    default: return null;
  }
}
export const GAJJALA_POTENTIAL_KEYS = ['tracked_today', 'new', 'armed', 'building', 'muted', 'outside_hours',
                                       'closed_day', 'stale_tape', 'joined', 'claimed_before',
                                       'no_target', 'failed', 'graveyard', 'trader_held', 'promo_held',
                                       'building_held', 'name_held'];
/* 🩳 gajjala_si_cross counters (backend high_si_cross.COUNT_KEYS, 2026-11-23, high-SI spec §3.9) → words. LIVE: no word
 * here says shadow. `pushed` rides the headline ("pushes delivered", HEADLINE_POTENTIAL). `muted` is the candle-START
 * rule [C4] — a candle that started in his first minutes after the open — and types no digit. `late` also counts a
 * cross held on its own bar and no longer the latest candle on a later pass [C11]: "older crosses", never "found late".
 * Every other counter (names, no_si, stale, no_tier, not_high, floats_disagree, float_unknown, float_over,
 * si_float_over, dry) stays in the hover "Also counted". */
export function ggSiCrossChipText(key: string, n: number): string | null {
  switch (key) {
    case 'listed':         return `🩳 ${n} names listed`;
    case 'cross':          return `${n} up crosses seen`;
    case 'muted':          return `${n} held: the candle started in his first minutes after the open`;
    case 'outside_hours':  return `${n} held: outside the push hours`;
    case 'closed_day':     return `${n} held: market closed`;
    case 'under_floor':    return `${n} held: under GG's session floor`;
    case 'late':           return `${n} older crosses — not the latest candle, never sent late`;
    case 'claimed_before': return `${n} already rang for this cross`;
    case 'off':            return `${n} held: the push is switched off`;
    case 'si_unread':      return 'short interest could not be read — nothing rang';
    case 'no_store':       return `${n} held: store error`;
    case 'no_target':      return `${n} no device took it (toggle off, quiet hours or none registered)`;
    case 'failed':         return `${n} send failed`;
    default: return null;
  }
}
export const GAJJALA_SI_CROSS_KEYS = ['listed', 'cross', 'muted', 'outside_hours', 'closed_day', 'under_floor', 'late',
                                      'claimed_before', 'off', 'si_unread', 'no_store', 'no_target', 'failed'];
/* Every `held` reason of backend potential.HELD_WORDS (RULE_HELD + STORE_HELD)
 * plus D9's `joined_midsession` → the 🧠 list row's status word. A reason this
 * page does not know still prints, as "held: <its words>" — never dropped. */
export const GG_POTENTIAL_HELD_ROW: Record<string, string> = {
  muted:             'held: his first 15 minutes',
  outside_hours:     'held: outside the push hours',
  closed_day:        'held: market closed',
  stale_tape:        'held: no print in the last 5-minute bar',
  claim_error:       'held: store error — retrying next pass',
  joined_midsession: 'joined mid-session: tracking, not ringing',
  /* 2026-11-11 (entry spec §3.3 / §3.4): potential.HELD_WORDS "building" (#1) and "name_rang" (#2). */
  building:          'held: building — rings once when the trigger arms',
  name_rang:         'held: this name already rang today',
};
const GAJJALA_KEYS = ['shadow_mode', 'shadow', 'shadow_session', 'suppressed_premarket', 'suppressed_first15',
                      'suppressed_window', 'suppressed_closed', 'suppressed_halt', 'suppressed_exhausted', 'late',
                      'claimed_before', 'not_aplus_variant', 'no_risk'];
const SKIP_KEYS = ['skipped_room', 'skipped_proximity', 'skipped_direction', 'skipped_knife',
                   'skipped_mood', 'skipped_floor', 'skipped_not_enterable', 'skipped_cap', 'unknown_cap',
                   'stale_print', 'unknown_prev', 'unknown_room',
                   'first_pass', 'since_tracking', 'fresh', 'claimed_elsewhere',
                   'skipped_timing_unknown', 'fetch_failed', 'dropped_not_last_bar', 'shadow_mode', 'shadow',
                   'shadow_session',
                   /* 🌙 overnight_movers (2026-10-19) */
                   'skipped_thin', 'skipped_leveraged', 'skipped_lev_unknown', 'skipped_not_up', 'skipped_price'];
/* `pushed` on the backend counts send CALLS that terminated — delivered, or
 * nobody targeted (a muted kind still counts, demand_alerts._terminal). So the
 * chip says "push calls", and each row's delivery line says what landed. */
const HEADLINE: { key: string; label: string; title?: string }[] = [
  { key: 'candidates', label: 'candidates' },
  { key: 'pushed', label: 'push calls',
    title: 'Sends the pass made: delivered, or nobody targeted (a muted kind still counts). Each row below says how many devices it reached.' },
];
const HEADLINE_KEYS = HEADLINE.map((h) => h.key);
/* 🎢 🗺️ On the tape rows `pushed` is NOT a call count: it is 1 when the poll's
 * one push reached at least one device (trade_flash.record_and_push → sender
 * `sent` > 0). A muted or unregistered phone reads 0 while the push row (and
 * every burst on it) is still listed below — so the label says "delivered". */
const HEADLINE_TAPE: { key: string; label: string; title?: string }[] = [
  { key: 'candidates', label: 'candidates' },
  { key: 'pushed', label: 'pushes delivered',
    title: 'Pushes that reached at least one device. A push that reached none (phone muted or not registered) is still listed below with every burst.' },
];

/* 🧠 On the potential row `pushed` is a send that reached a device (§3.6:
 * sent > 0 → pushed; total_targets 0 → no_target, its own chip). */
const HEADLINE_POTENTIAL: { key: string; label: string; title?: string }[] = [
  { key: 'pushed', label: 'pushes delivered',
    title: 'Pushes that reached at least one device. A push no device took (toggle off, quiet hours or none registered) has its own chip; every potential is listed below.' },
];

/* No cap floor in the fallback on purpose: the figure is served, never typed. */
const GATE_FALLBACK: AlertsGate = { min_room_pct: 5.0, max_above_demand_pct: 1.0 };

function useAlertsStatus(nonce: number) {
  const [status, setStatus] = useState<AlertsStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    fetch(`${API}/alerts/status`, { credentials: 'include' })
      .then(async (r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((j) => { if (alive) { setStatus(j && typeof j === 'object' ? j : null); setError(null); } })
      .catch((e) => { if (alive) setError(String((e as Error).message || e)); });
    return () => { alive = false; };
  }, [nonce]);
  return { status, error };
}

/* 📡 The live-feed line (GG LIVE 2026-11-09, spec §3.1): the SERVED `word` from /live/feed-status, plus the
 * SERVED `admin_word` when the server sends it (admins only). Fetched with the page's status load; a failed read
 * prints nothing. The page composes no feed sentence of its own. */
export type FeedWords = { word: string | null; adminWord: string | null };
const NO_FEED: FeedWords = { word: null, adminWord: null };

export function useFeedWord(nonce: number): FeedWords {
  const [feed, setFeed] = useState<FeedWords>(NO_FEED);
  useEffect(() => {
    let alive = true;
    fetch(`${API}/live/feed-status`, { credentials: 'include' })
      .then(async (r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((j) => {
        if (!alive) return;
        const word = j && typeof j.word === 'string' && j.word ? j.word : null;
        const adminWord = word && typeof j.admin_word === 'string' && j.admin_word ? j.admin_word : null;
        setFeed({ word, adminWord });
      })
      .catch(() => { if (alive) setFeed(NO_FEED); });
    return () => { alive = false; };
  }, [nonce]);
  return feed;
}

export function skipsToday(status: AlertsStatus | null, today: string):
    { room: number; proximity: number; direction: number; knife: number; mood: number; floor: number } {
  const out = { room: 0, proximity: 0, direction: 0, knife: 0, mood: 0, floor: 0 };
  if (!status?.passes) return out;
  for (const p of Object.values(status.passes)) {
    if (!p || passDay(p) !== today) continue;
    out.room += Number(p.counts?.skipped_room) || 0;
    out.proximity += Number(p.counts?.skipped_proximity) || 0;
    out.direction += Number(p.counts?.skipped_direction) || 0;
    out.knife += Number(p.counts?.skipped_knife) || 0;
    out.mood += Number(p.counts?.skipped_mood) || 0;
    out.floor += Number(p.counts?.skipped_floor) || 0;
  }
  return out;
}

/* ── filters in the URL (?kinds=&days=&ticker=) ─────────────────────────── */

/* `days` is the picker's id in the URL (the board chip deep-links days=1).
 * `sinceOffset` is the ET day the fetch starts at; `untilOffset`, when set,
 * is the ET midnight the list stops BEFORE — "Yesterday" means yesterday only
 * (review 2026-09-05: a two-day window under a one-day label). The endpoint
 * has no `until`, so that cut is made here on the ≤ 500 rows fetched. */
const DAY_CHOICES: { days: number; label: string; window: string; sinceOffset: number; untilOffset?: number }[] = [
  { days: 1,  label: 'Today',     window: 'today',               sinceOffset: 0 },
  { days: 2,  label: 'Yesterday', window: 'yesterday',           sinceOffset: 1, untilOffset: 0 },
  { days: 5,  label: '5 days',    window: 'in the last 5 days',  sinceOffset: 4 },
  { days: 30, label: '30 days',   window: 'in the last 30 days', sinceOffset: 29 },
];
/* 2026-11-23 (high-SI spec §3.9): + 🩳 gajjala_si_cross right after 🧠 gajjala_potential (its label from alertKinds). */
export const KIND_CHIPS: string[] = [...ZONE_KINDS, 'trade_flash', 'tape_burst_highbeta', 'tape_burst_chartmaps', 'gajjala_potential', 'gajjala_si_cross', 'tape_control', 'overnight_movers', 'position_alert', 'autopilot', 'pivot_alert', 'promo_alert', 'todo_reminder'];
const ALL = 'all';
/** Typing "AVGO" is one query, not four (review 2026-09-05). Enter / blur commit at once. */
export const TICKER_DEBOUNCE_MS = 300;

const sameSet = (a: readonly string[], b: readonly string[]) =>
  a.length === b.length && [...a].sort().join(',') === [...b].sort().join(',');

/** Ajay 2026-09-08: "The alerts I am getting on the phone are not the same as
 *  the ones on alerts page" — the page opened on the three zone kinds while
 *  the phone also rang with trade flashes, promo movers and Auto-Pilot
 *  fills. It now opens on EVERYTHING that pushed (no kinds param = the
 *  endpoint's full feed); the chips narrow from there. */
export function parseKinds(raw: string | null): string[] | 'all' {
  if (raw == null || raw === '') return 'all';
  if (raw === ALL) return 'all';
  const ks = raw.split(',').map((s) => s.trim()).filter(Boolean);
  return ks.length ? ks : 'all';
}

export function parseDays(raw: string | null): number {
  const n = Number(raw);
  return DAY_CHOICES.some((c) => c.days === n) ? n : 1;
}

/* ── the list ────────────────────────────────────────────────────────────── */

const GOLD = '#d4af37';
const MUTED = '#9a9aa3';
const DIM = '#6a6a72';
const AMBER = '#f59e0b';

const CARD: CSSProperties = {
  padding: '0.7rem 0.85rem',
  background: 'rgba(20,20,22,0.5)',
  border: `1px solid rgba(212,175,55,0.18)`,
  borderRadius: 8,
  marginBottom: '1rem',
  color: '#e6e6e6',
};
const EYEBROW: CSSProperties = { color: GOLD, fontSize: '0.62rem', letterSpacing: '0.1em', fontWeight: 700, textTransform: 'uppercase' };
const ROW: CSSProperties = {
  padding: '0.55rem 0.7rem',
  background: 'rgba(20,20,22,0.55)',
  border: '1px solid rgba(255,255,255,0.06)',
  borderRadius: 6,
  marginBottom: '0.4rem',
};
const SMALL_CHIP: CSSProperties = {
  fontSize: '0.64rem', padding: '1px 8px', borderRadius: 999,
  background: 'rgba(148,163,184,0.14)', color: '#cfcfd4', whiteSpace: 'nowrap',
};
const SKIP_CHIP: CSSProperties = { ...SMALL_CHIP, background: 'rgba(217,119,6,0.14)', color: AMBER };
const REASON_CHIP: CSSProperties = { ...SKIP_CHIP, whiteSpace: 'normal' };
/* ⚡ 2026-11-11: the served break words are long (the strip line ~150 chars) — they wrap on a 430 px phone. */
const BRK_CHIP: CSSProperties = { ...SMALL_CHIP, whiteSpace: 'normal', minWidth: 0 };

/* The delivery line. `total` is devices targeted, `sent` devices reached. A
 * row with nobody targeted is a muted kind or a dead subscription — the cron
 * fired, the phone did not ring — and must never read as delivered. */
function deliveryText(row: AlertRow): { text: string; tone: string } {
  const total = Number(row.total) || 0;
  const sent = Number(row.sent) || 0;
  if (total === 0) return { text: 'not delivered — no device targeted (muted kind or no subscription)', tone: AMBER };
  if (sent === 0) return { text: `not delivered — 0/${total} device${total === 1 ? '' : 's'} reached`, tone: AMBER };
  return { text: `delivered to ${sent}/${total} device${total === 1 ? '' : 's'}`, tone: DIM };
}

/* 2026-09-20: a digest push carries every name it listed (push/recent
 * derive_tickers), so the row can link them all. Declared here rather than on
 * `AlertRow` because the field is additive and optional — the hook's type is
 * shared with callers that never render chips, and an older API sends
 * neither key. */
/* 2026-09-29: a consolidated push ("CRWV +7 more") serves EVERY entry as
 * `items` (push/recent served_items) — Ajay: "I am unable to see the other
 * that are hiddedn her … make all the tickers clicable individually". */
type AlertRowT = AlertRow & {
  tickers?: string[] | null;
  items?: AlertItem[] | null;
  items_not_stored?: number | null;
};

function AlertRowCard({ row }: { row: AlertRowT }) {
  const isInternal = !!row.url && row.url.startsWith('/') && !row.url.startsWith('//');
  const delivery = deliveryText(row);
  // Served entries replace the raw body; every ticker inside them is its own
  // link, so the header chip strip would only repeat them.
  const items = Array.isArray(row.items) && row.items.length ? row.items : null;
  return (
    <div style={ROW} data-testid="alert-row">
      <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', flexWrap: 'wrap' }}>
        <span className="mono" style={{ fontSize: '0.74rem', color: GOLD, fontWeight: 700, whiteSpace: 'nowrap' }}>
          {etFromTs(row.ts)}
        </span>
        <span style={{ ...EYEBROW, letterSpacing: '0.06em', color: MUTED }}>{kindLabel(row.kind)}</span>
        {/* 🎯 The verdict AT PUSH TIME, persisted with the row — not a re-read.
            Legacy rows carry none and wear no chip. */}
        <EnterableChip read={row.enterable} className="cm-badge" />
        {/* Every name in the push, each its own real <a href> — a digest used
            to link at most one of them (2026-09-20). ⌘-click opens a tab.
            The ⤢ beside it (2026-12-30) is a separate control: the chart. */}
        {!items ? (
          <TickerChips tickers={row.tickers} ticker={row.ticker} tab="supply"
                       fromLabel="Alerts" fromKey="alerts" testIdPrefix="alert-tk"
                       after={(s) => <AlertChartButton symbol={s} kind={row.kind} url={row.url} from="Alerts" />} />
        ) : null}
        <span style={{ fontSize: '0.86rem', fontWeight: 600, lineHeight: 1.35, flex: '1 1 12rem' }}>{row.title}</span>
      </div>
      {/* FULL body — the lock screen shows ~180 chars; this is the rest. */}
      {items ? (
        <AlertItems items={items} notStored={row.items_not_stored} kind={row.kind} ticker={row.ticker} url={row.url} />
      ) : row.body ? (
        <div style={{ fontSize: '0.82rem', lineHeight: 1.5, color: '#cfcfd4', whiteSpace: 'pre-wrap', wordBreak: 'break-word', marginTop: 3 }}>
          {row.body}
        </div>
      ) : null}
      <div style={{ marginTop: 5, fontSize: '0.62rem', color: DIM, display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        {row.source === 'breakout' ? (
          <span style={{ color: row.dismissed ? DIM : GOLD }}>breakout · {row.dismissed ? 'dismissed' : 'active'}</span>
        ) : (
          <>
            <span style={{ color: delivery.tone }}>{delivery.text}</span>
            {row.failed > 0 ? <span style={{ color: '#fca5a5' }}>{row.failed} failed</span> : null}
            {/* 📬 What the DEVICES reported (2026-10-21, push/receipts.shown_on) —
                "delivered" above is the push service accepting the message;
                this is the screen. Printed EXACTLY as served; amber while a
                targeted device has not reported, dim once every one has. A
                row from before receipts carries null and prints nothing. */}
            {row.shown_on?.text ? (
              <span data-testid="alert-shown-on"
                    style={{ color: row.shown_on.shown < row.shown_on.total ? AMBER : DIM }}>
                {row.shown_on.text}
              </span>
            ) : null}
          </>
        )}
        {/* 🔁 The fold line, 2026-09-21 — printed EXACTLY as the server composed
            it (push/recent repeat_line). The page never recomposes the
            sentence, never formats a stamp from first_ts / last_ts and never
            reads a clock for it: one wording engine, on the side that owns the
            ET day labeller. */}
        {row.repeat?.line ? (
          <span data-testid="alert-repeat" style={{ color: DIM }}>{row.repeat.line}</span>
        ) : null}
        {isInternal ? (
          <Link to={row.url!} style={{ color: '#9aa8c8', textDecoration: 'none' }}>open the push's page →</Link>
        ) : null}
      </div>
    </div>
  );
}

function PassStrip({ pass, meta, status, gate, today }: {
  pass: PassStatus | undefined; meta: (typeof PASSES)[number]; status: AlertsStatus | null;
  gate: AlertsStatus['gate']; today: string;
}) {
  const counts = pass?.counts ?? {};
  const stamp = etFromIso(pass?.as_of);
  const day = passDay(pass);
  const cadence = cadenceOf(pass, meta);
  // 🎢 🗺️ a tape pass is judged on its OWN window, never zone_edge's clock.
  const tc = meta.key === TAPE_CONTROL_PASS.key;
  const tape = TAPE_KEYS_SET.has(meta.key) || tc;
  const win = tape ? tapeWindow(pass, status) : null;
  const judgeOn = status && win ? { ...status, in_session: win.inside } : status;
  const { health } = judgeOn ? passHealth(pass, judgeOn, today, cadence) : { health: 'none' as PassHealth };
  let when: string;
  let tone = MUTED;
  switch (health) {
    case 'ran_unstamped':
      when = 'ran today — no pass time recorded';
      break;
    case 'other_day':
      when = `last pass ${day} ${stamp} — no pass yet today`;
      tone = AMBER;
      break;
    case 'stale':
      when = `stale — last pass ${stamp}, expected ${cadenceText(cadence)}`;
      tone = AMBER;
      break;
    case 'fresh':
      when = `last pass ${stamp}`;
      break;
    default:
      when = 'no pass yet today';
  }
  if (win && !win.inside) {
    // Outside its window a missing or old stamp is the schedule, not a stall.
    tone = MUTED;
    if (win.open && win.close) when = `${when} — outside its ${win.open}–${win.close} ET window`;
  }
  /* 2026-10-29 (BUILD_SPEC29 D6): the 1-minute rows read the SAME counters (one pipeline, alerts.COUNT_KEYS /
   * potential.COUNT_KEYS), so they print them the way the 5-minute rows do; the per-item lists stay 5-minute only
   * (alert_status serves shadow_items / potential_items on those two passes alone). */
  const ggp = meta.key === 'gajjala_potential' || meta.key === 'gajjala_1m_potential';
  /* 🩳 2026-11-23 (high-SI spec §3.9): `pushed` = a send that reached a device → the 🧠 headline; its own chip words. */
  const ggs = meta.key === 'gajjala_si_cross';
  // 🎚️ no counter chip on its row: every counter rides the hover "Also counted".
  const headlineDefs: { key: string; label: string; title?: string }[] = tc ? [] : tape ? HEADLINE_TAPE : (ggp || ggs) ? HEADLINE_POTENTIAL : HEADLINE;
  const headline = headlineDefs
    .filter((h) => counts[h.key] != null)
    .map((h) => ({ ...h, text: `${h.label} ${Number(counts[h.key]) || 0}` }));
  const headlineKeys = headlineDefs.map((h) => h.key);
  /* 2026-11-01 (luk-live spec §3.7): 🥇 luk_setup reads the same COUNT_KEYS (Luk's gate imports GA's) → the 🚩 A+ words. */
  const gg = meta.key === 'gajjala_setup' || meta.key === 'gajjala_1m_setup' || meta.key === 'gajjala_audited_setup'
    || meta.key === 'luk_setup';
  const chipKeys: string[] = tc ? [] : gg ? GAJJALA_KEYS : ggp ? GAJJALA_POTENTIAL_KEYS : ggs ? GAJJALA_SI_CROSS_KEYS
    : tape ? TAPE_CHIP_KEYS : SKIP_KEYS;
  const skips = chipKeys
    .map((k) => [k, Number(counts[k]) || 0] as const)
    .filter(([, n]) => n > 0);
  const extra = Object.entries(counts)
    .filter(([k, v]) => v != null && !headlineKeys.includes(k) && !chipKeys.includes(k)
      && !(tape && TAPE_HIDDEN_KEYS.includes(k)))
    .map(([k, v]) => `${k.replace(/_/g, ' ')} ${v}`)
    .join(' · ');
  return (
    <>
    <div data-testid={`pass-${meta.key}`} style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', flexWrap: 'wrap', padding: '0.3rem 0' }}
         title={extra ? `Also counted: ${extra}` : undefined}>
      <span style={{ fontSize: '0.8rem', fontWeight: 600, minWidth: '11rem' }}>{meta.label}</span>
      <span className="mono" style={{ fontSize: '0.7rem', color: tone }}>{when}</span>
      <span className="mono" style={{ fontSize: '0.66rem', color: DIM }}>· {cadenceText(cadence)}</span>
      {/* A reason belongs to the pass that wrote it: yesterday's "store empty"
          under today's "no pass yet" would read as today's fact. */}
      {pass?.reason && day === today ? <span className="mono" style={REASON_CHIP} data-testid="pass-reason">⚠ {pass.reason}</span> : null}
      {headline.map((h) => <span key={h.key} className="mono" style={SMALL_CHIP} title={h.title}>{h.text}</span>)}
      {/* ⚡ 2026-11-11 [C7]: the served break line, verbatim — the ⚡ pushes ride the 🧠 toggle, so the phone's 🧠
          count = the 🧠 pushes + this line's. Today's pass only (the reason precedent). */}
      {meta.key === 'gajjala_potential' && day === today && typeof pass?.brk_summary === 'string' && pass.brk_summary.trim()
        ? <span className="mono" style={BRK_CHIP} data-testid="gg-pot-brk-summary">{pass.brk_summary}</span> : null}
      {skips.map(([k, n]) => (
        <span key={k} className="mono" style={SKIP_CHIP}>{(gg ? gajjalaChipText(k, n) : ggp ? ggPotentialChipText(k, n, pass?.trader_held_text, pass?.promo_held_text) : ggs ? ggSiCrossChipText(k, n) : tape ? tapeBurstChipText(k, n) : skipChipText(k, n, gate)) ?? `${n} ${k.replace(/_/g, ' ')}`}</span>
      ))}
    </div>
    {/* 🚩 only: the per-item shadow list sits under its own strip. */}
    {meta.key === 'gajjala_setup' ? <GajjalaShadowList items={pass?.shadow_items} today={today} /> : null}
    {/* 🧠 only: today's potentials, each with what its push did. */}
    {meta.key === 'gajjala_potential' ? <GgPotentialList items={pass?.potential_items} today={today} /> : null}
    {/* 🎚️ only: one served line per pinned name, then the served note. */}
    {tc ? <TapeControlPins pins={pass?.pins} note={pass?.note} today={today} /> : null}
    </>
  );
}

/* 🚩 Today's shadow A+ list (2026-10-13 E3). Ajay round A: "every A+ is
 * RECORDED to the alerts ledger and shown on /alerts as shadow — not sent".
 * The pass strip above it only counts; this lists each record: ET time ·
 * the push's own line (symbol · setup · trigger · stop) · "shadow — not
 * sent". The symbol links to the tile the push would have opened
 * (/chart-maps?tab=gajjala&sub=<setup>&focus=<SYM>). Only rows of `today`
 * (the ET day) — the server already serves today only; this is the second
 * lock, so a page left open past midnight never shows yesterday as today.
 * Nothing here sends: it reads what the shadow pass recorded. */
const GG_SHADOW_NOTE_FALLBACK = 'shadow — not sent';

function ggShadowTime(it: GgShadowItem): string {
  const t = etFromIso(it.at);
  if (t) return t;
  const bar = typeof it.entry_bar_t === 'string' ? it.entry_bar_t.slice(11, 16) : '';
  return /^\d\d:\d\d$/.test(bar) ? `${bar} ET` : '—';
}

function GgShadowLine({ it }: { it: GgShadowItem }) {
  const sym = (it.symbol || '').trim();
  const text = (typeof it.text === 'string' && it.text.trim()) ? it.text
    : [sym, it.trigger != null ? `trigger ${it.trigger}` : '', it.stop != null ? `stop ${it.stop}` : '']
      .filter(Boolean).join(' · ');
  const url = typeof it.url === 'string' && it.url.startsWith('/') && !it.url.startsWith('//') ? it.url : null;
  if (!sym || !url) return <span>{text}</span>;
  const link = <Link to={url} className="tk-link alert-tk" data-testid={`gg-shadow-tk-${sym}`}>{sym}</Link>;
  const parts = splitAtSymbol(text, sym);
  return <span>{parts ? <>{parts[0]}{link}{parts[2]}</> : <>{link}{' '}{text}</>}</span>;
}

export function GajjalaShadowList({ items, today }: { items: GgShadowItem[] | null | undefined; today: string }) {
  const rows = (Array.isArray(items) ? items : []).filter((it) => it && it.date === today);
  if (!rows.length) return null;
  return (
    <div data-testid="gg-shadow-list" style={{ margin: '0 0 0.35rem 0.6rem', paddingLeft: '0.6rem', borderLeft: '2px solid rgba(217,119,6,0.3)' }}>
      <div className="mono" style={{ fontSize: '0.62rem', color: DIM, marginBottom: 2 }}>
        🚩 A+ today · recorded, not sent · {rows.length}
      </div>
      {rows.map((it, i) => (
        <div key={`${it.symbol}-${it.setup}-${i}`} data-testid="gg-shadow-row"
             style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', flexWrap: 'wrap', fontSize: '0.76rem', lineHeight: 1.45 }}>
          <span className="mono" style={{ color: GOLD, fontWeight: 700, whiteSpace: 'nowrap' }}>{ggShadowTime(it)}</span>
          <GgShadowLine it={it} />
          <GgTraderChip promoText={it.promo_text} promoTestid={`gg-alert-promo-shadow-${it.symbol}-${it.setup ?? ''}`} />
          <span className="mono" style={SKIP_CHIP}>{(typeof it.note === 'string' && it.note.trim()) || GG_SHADOW_NOTE_FALLBACK}</span>
        </div>
      ))}
    </div>
  );
}

/* 🧠 Today's potentials (2026-10-15). Ajay: "In all the sub tab and add a
 * track and alert to show me new potential is added everyday." The strip above
 * counts; this lists each tracker doc as alert_status serves it: first-seen
 * time (ET) · the push's own line (symbol · setup · kind · trigger · stop) ·
 * what its push did. The symbol links to the tab's tile (doc.url, only a
 * same-site "/" path, never "//"). Only rows of `today` (the ET day) — the
 * server serves today only; this is the second lock. Nothing here sends.
 * Never "shadow": the kind rings live. */
export function ggPotentialRowWord(it: GgPotentialItem): string {
  switch (it.push_state) {
    case 'pushed':    return '📲 sent';
    case 'no_target': return 'no device took it';
    case 'failed':    return 'send failed';
    case 'claimed':   return 'sending';
    default: break;
  }
  // 📌 2026-10-27 (critic F2): a hold whose words the backend serves prints them verbatim.
  if (typeof it.held_text === 'string' && it.held_text.trim()) return it.held_text;
  const r = typeof it.held === 'string' ? it.held.trim() : '';
  if (r) return GG_POTENTIAL_HELD_ROW[r] ?? `held: ${r.replace(/_/g, ' ')}`;
  return 'not sent yet';
}

function GgPotentialLine({ it }: { it: GgPotentialItem }) {
  const sym = (it.symbol || '').trim();
  const text = (typeof it.text === 'string' && it.text.trim()) ? it.text : sym;
  const url = typeof it.url === 'string' && it.url.startsWith('/') && !it.url.startsWith('//') ? it.url : null;
  if (!sym || !url) return <span>{text}</span>;
  const link = <Link to={url} className="tk-link alert-tk" data-testid={`gg-pot-tk-${sym}`}>{sym}</Link>;
  const parts = splitAtSymbol(text, sym);
  return <span>{parts ? <>{parts[0]}{link}{parts[2]}</> : <>{link}{' '}{text}</>}</span>;
}

export function GgPotentialList({ items, today }: { items: GgPotentialItem[] | null | undefined; today: string }) {
  const rows = (Array.isArray(items) ? items : []).filter((it) => it && it.date === today);
  if (!rows.length) return null;
  return (
    <div data-testid="gg-pot-list" style={{ margin: '0 0 0.35rem 0.6rem', paddingLeft: '0.6rem', borderLeft: '2px solid rgba(212,175,55,0.3)' }}>
      <div className="mono" style={{ fontSize: '0.62rem', color: DIM, marginBottom: 2 }}>
        🧠 Potentials today · {rows.length}
      </div>
      {rows.map((it, i) => (
        <div key={`${it.symbol}-${it.setup}-${i}`} data-testid="gg-pot-row"
             style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', flexWrap: 'wrap', fontSize: '0.76rem', lineHeight: 1.45 }}>
          <span className="mono" style={{ color: GOLD, fontWeight: 700, whiteSpace: 'nowrap' }}>{etFromIso(it.at) || '—'}</span>
          <GgPotentialLine it={it} />
          <GgTraderChip promoText={it.promo_text} promoTestid={`gg-alert-promo-pot-${it.symbol}-${it.setup ?? ''}`} />
          <span className="mono" style={it.push_state === 'pushed' ? SMALL_CHIP : SKIP_CHIP}>{ggPotentialRowWord(it)}</span>
          {typeof it.brk_text === 'string' && it.brk_text.trim()
            ? <span className="mono" style={BRK_CHIP} data-testid={`gg-pot-brk-${it.symbol}-${it.setup ?? ''}`}>{it.brk_text}</span> : null}
        </div>
      ))}
    </div>
  );
}

/* 🎚️ The pinned names under the tape_control row (2026-10-16). Every word is
 * the backend's (tape_control.pin_text / UNMEASURED_NOTE + RULE_NOTE via
 * alert_status.read_tape_control): this prints `text` and `note` as served and
 * types no sentence of its own. `state` picks the tone only. The symbol is a
 * link only to a same-site "/" path (never "//", never http). Only rows of
 * `today` (the ET day) — the second lock, so a page left open past midnight
 * never shows yesterday's read as today's. */
const TC_LIVE_STATE: TapeControlPin['state'] = 'in_control';
const TC_LIVE_TONE = '#10b981';   // the ON green of /notifications

export function TapeControlPins({ pins, note, today }: {
  pins: TapeControlPin[] | null | undefined; note: string | null | undefined; today: string;
}) {
  const rows = (Array.isArray(pins) ? pins : []).filter((p) =>
    !!p && typeof p === 'object' && typeof p.text === 'string' && p.text.trim() !== '' && p.date === today);
  const noteText = typeof note === 'string' ? note.trim() : '';
  if (!rows.length && !noteText) return null;
  return (
    <div style={{ margin: '0 0 0.35rem 0.6rem', paddingLeft: '0.6rem', borderLeft: '2px solid rgba(212,175,55,0.3)' }}>
      {rows.map((p, i) => {
        const sym = typeof p.symbol === 'string' ? p.symbol : '';
        const url = typeof p.url === 'string' && p.url.startsWith('/') && !p.url.startsWith('//') ? p.url : null;
        return (
          <div key={`${sym}-${i}`} data-testid={`tape-control-pin-${sym}`}
               style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', flexWrap: 'wrap', fontSize: '0.76rem', lineHeight: 1.45,
                        color: p.state === TC_LIVE_STATE ? TC_LIVE_TONE : MUTED }}>
            {url
              ? <Link to={url} className="tk-link alert-tk mono" data-testid="tape-control-pin-link" style={{ fontWeight: 700 }}>{sym}</Link>
              : <span className="mono" style={{ fontWeight: 700 }}>{sym}</span>}
            <span data-testid="tape-control-pin-text">{p.text}</span>
          </div>
        );
      })}
      {noteText ? <div data-testid="tape-control-note" style={{ fontSize: '0.64rem', color: DIM, marginTop: 2 }}>{note}</div> : null}
    </div>
  );
}

/* A once-a-day pass. No cadence health: a daily pass has one slot, so
 * "stale" is meaningless before that slot and the only honest reads are
 * "ran, here is when and what it found" or "no pass recorded". */
function DailyPassStrip({ pass, meta, gate, today }: {
  pass: PassStatus | undefined; meta: (typeof DAILY_PASSES)[number];
  gate: AlertsStatus['gate']; today: string;
}) {
  const counts = pass?.counts ?? {};
  const stamp = etFromIso(pass?.as_of);
  const day = passDay(pass);
  const schedule = (typeof pass?.schedule === 'string' && pass.schedule.trim())
    ? pass.schedule.trim() : DAILY_SCHEDULE_FALLBACK;
  const when = !pass?.as_of
    ? 'no pass recorded'
    : day && day !== today ? `last pass ${day} ${stamp}` : `last pass ${stamp}`;
  const headline = HEADLINE
    .filter((h) => counts[h.key] != null)
    .map((h) => ({ ...h, text: `${h.label} ${Number(counts[h.key]) || 0}` }));
  const skips = SKIP_KEYS
    .map((k) => [k, Number(counts[k]) || 0] as const)
    .filter(([, n]) => n > 0);
  const extra = Object.entries(counts)
    .filter(([k, v]) => v != null && !HEADLINE_KEYS.includes(k) && !SKIP_KEYS.includes(k))
    .map(([k, v]) => `${k.replace(/_/g, ' ')} ${v}`)
    .join(' · ');
  return (
    <div data-testid={`pass-${meta.key}`} style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', flexWrap: 'wrap', padding: '0.3rem 0' }}
         title={extra ? `Also counted: ${extra}` : undefined}>
      <span style={{ fontSize: '0.8rem', fontWeight: 600, minWidth: '11rem' }}>{meta.label}</span>
      <span className="mono" style={{ fontSize: '0.7rem', color: pass?.as_of ? MUTED : AMBER }}>{when}</span>
      <span className="mono" style={{ fontSize: '0.66rem', color: DIM }}>· {schedule}</span>
      {pass?.reason ? <span className="mono" style={REASON_CHIP} data-testid={`daily-reason-${meta.key}`}>⚠ {pass.reason}</span> : null}
      {headline.map((h) => <span key={h.key} className="mono" style={SMALL_CHIP} title={h.title}>{h.text}</span>)}
      {skips.map(([k, n]) => (
        <span key={k} className="mono" style={SKIP_CHIP}>{skipChipText(k, n, gate) ?? `${n} ${k.replace(/_/g, ' ')}`}</span>
      ))}
    </div>
  );
}

/* ── the page ────────────────────────────────────────────────────────────── */

export function AlertsPage() {
  const [params, setParams] = useSearchParams();
  const kinds = parseKinds(params.get('kinds'));
  const allMode = kinds === 'all';
  const kindList: string[] = allMode ? [] : kinds;
  const days = parseDays(params.get('days'));
  const choice = DAY_CHOICES.find((c) => c.days === days) ?? DAY_CHOICES[0];
  const ticker = (params.get('ticker') ?? '').trim().toUpperCase();
  const [reloadNonce, setReloadNonce] = useState(0);

  // `since` is 00:00 ET of the first day in the window; `until` (Yesterday
  // only) is the ET midnight the list stops before. Recomputed on every
  // render; they only change at ET midnight or when the picker moves.
  const sinceTs = startOfEtDay(choice.sinceOffset);
  const untilTs = choice.untilOffset != null ? startOfEtDay(choice.untilOffset) : null;
  const today = todayEtKey();

  const { rows, rawTruncated, loading, error, reload } = useAlertHistory({ kinds: kindList, sinceTs, ticker, limit: MAX_LIMIT });
  const { status, error: statusErr } = useAlertsStatus(reloadNonce);
  const feed = useFeedWord(reloadNonce);
  const gate = status?.gate ?? GATE_FALLBACK;

  const write = (mut: (p: URLSearchParams) => void) => {
    const next = new URLSearchParams(params);
    mut(next);
    setParams(next, { replace: true });
  };
  const writeKinds = (ks: string[] | 'all') => write((p) => {
    if (ks === 'all') p.set('kinds', ALL);
    // Ajay 2026-09-10: "These selections are not working proper sometime it
    // selects all if I click on Breaking resistance". There used to be a
    // `sameSet(ks, ZONE_KINDS) -> p.delete('kinds')` branch here, from back
    // when an absent param MEANT the three zone kinds. It does not any more —
    // parseKinds(null) returns 'all' — so selecting exactly those three wrote
    // an empty param and the page read it back as ALL PUSHES. Breaking
    // Resistance is the third zone kind, so it was the click that completed
    // the set and tripped it. The selection is now always written out.
    else p.set('kinds', ks.join(','));
  });
  const toggleKind = (k: string) => {
    if (allMode) { writeKinds([k]); return; }
    if (kindList.includes(k)) {
      // The last chip stays on: an empty filter would silently mean "all".
      if (kindList.length === 1) return;
      writeKinds(kindList.filter((x) => x !== k));
    } else {
      writeKinds([...kindList, k]);
    }
  };
  const setDays = (d: number) => write((p) => { if (d === 1) p.delete('days'); else p.set('days', String(d)); });
  const setTicker = (t: string) => write((p) => {
    const v = t.trim().toUpperCase();
    if (v) p.set('ticker', v); else p.delete('ticker');
  });

  // The ticker box edits a DRAFT; the URL (and so the query) follows after a
  // short pause, or at once on Enter / blur. The URL stays the source of
  // truth: a deep link or the ✕ button resets the draft.
  const [tickerDraft, setTickerDraft] = useState(ticker);
  useEffect(() => { setTickerDraft(ticker); }, [ticker]);
  const commitRef = useRef<(v: string) => void>(() => {});
  commitRef.current = (v: string) => { if (v.trim().toUpperCase() !== ticker) setTicker(v); };
  useEffect(() => {
    const v = tickerDraft.trim().toUpperCase();
    if (v === ticker) return undefined;
    const h = setTimeout(() => commitRef.current(v), TICKER_DEBOUNCE_MS);
    return () => clearTimeout(h);
  }, [tickerDraft, ticker]);

  // Yesterday only: drop today's rows client-side (see DAY_CHOICES).
  const visible = useMemo(
    () => (rows ? rows.filter((r) => untilTs == null || (Number(r.ts) || 0) < untilTs) : null),
    [rows, untilTs],
  );

  const groups = useMemo(() => {
    const m = new Map<string, AlertRow[]>();
    for (const r of [...(visible ?? [])].sort((a, b) => (b.ts || 0) - (a.ts || 0))) {
      const k = etDayKey(r.ts) || 'unknown day';
      if (!m.has(k)) m.set(k, []);
      m.get(k)!.push(r);
    }
    return [...m.entries()];
  }, [visible]);

  /* **[C2]** How many rows the server folded away UNDER what is on screen.
   * The header used to print "N alerts" over N rows; once the feed folds, N
   * rows can stand for more alerts than that, and a server-wide total would
   * not match this view (the Yesterday cut is client-side, just above). So the
   * pair is computed over `visible` — exact under any filter. The only
   * arithmetic anyone does on `repeat.count`. */
  const folded = useMemo(() => foldedCount(visible ?? []), [visible]);

  const windowText = choice.window;
  const kindsText = allMode
    ? ''
    : sameSet(kindList, ZONE_KINDS)
      ? 'zone '
      : `${kindList.map((k) => kindText(k).replace(/ alert$/i, '').toLowerCase()).join(' / ')} `;
  const skips = skipsToday(status, today);
  // The gate's skips are today's; only the Today window may claim them. Only
  // the reasons that actually fired are named — after 2026-09-09 there are five
  // of them, and "0 (falling knife) / 0 (turn not bullish)" on a quiet day is
  // noise, not an explanation.
  const skipParts = ([
    [skips.room, 'room'], [skips.proximity, 'proximity'], [skips.direction, 'no reversal off demand'],
    [skips.knife, 'falling knife'], [skips.mood, 'turn not bullish'],
    [skips.floor, 'band floor pierced'],
  ] as [number, string][]).filter(([n]) => n > 0).map(([n, label]) => `${n} (${label})`);
  const skipNote = choice.untilOffset == null && skipParts.length
    ? ` — the gate skipped ${skipParts.join(' / ')} today`
    : '';

  return (
    <div className="cm-page" style={{ padding: '1.2rem 1.4rem', maxWidth: 920, margin: '0 auto' }}>
      <header className="cm-pagehead" style={{ marginBottom: '1rem' }}>
        <div className="cm-pagehead__col">
          <div className="eyebrow">Alerts · what pushed to your phone</div>
          <h1 className="display cm-pagehead__title" style={{ margin: '0.25rem 0 0' }}>🔔 Alerts</h1>
          <p className="lede">
            What actually pushed to your phone, in ET. The Demand board is a different list
            (closed-bar scan, full universe, R:R floor); a 🔔 on a board row means it also alerted today.
          </p>
          {/* ℹ️ Rules — what pages the phone, from GET /supply-demand/rules
            * (Ajay 2026-09-06). */}
          <div style={{ marginTop: '0.5rem' }}>
            <RulesInfo section="alerts" />
          </div>
        </div>
      </header>

      {/* ── status strip ── */}
      <section style={CARD} aria-label="Alert passes">
        {feed.word ? (
          <div data-testid="live-feed-word" style={{ fontSize: '0.72rem', color: MUTED, marginBottom: '0.35rem', minWidth: 0, overflowWrap: 'anywhere' }}>
            {feed.word}
            {feed.adminWord ? <div data-testid="live-feed-admin-word" style={{ fontSize: '0.64rem', color: DIM, marginTop: 1 }}>{feed.adminWord}</div> : null}
          </div>
        ) : null}
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.4rem' }}>
          <div>
            <div style={EYEBROW}>⚙️ Every-minute passes · the phone gate covers the three zone passes</div>
            <div style={{ fontSize: '0.72rem', color: MUTED, marginTop: 1 }}>
              {status
                ? <span data-testid="session-line" style={{ color: status.in_session && sessionLine(status, today).includes('⚠') ? AMBER : MUTED }}>{sessionLine(status, today)}</span>
                : statusErr ? `status unavailable — ${statusErr}` : 'loading status…'}
              {' '}Gate: room ≥ {gate.min_room_pct}% to the first band overhead · print ≤ {gate.max_above_demand_pct}% above the demand band.
              {' '}🔑 Key levels do not go through this gate: they push on a close through a level.
              {' '}The boards list every name; the phone gets {capFloorPhrase(gate)} names that pass, once per band per day.
            </div>
          </div>
          <button type="button" onClick={() => { reload(); setReloadNonce((n) => n + 1); }} title="Reload"
                  style={{ background: 'transparent', border: '1px solid rgba(255,255,255,0.12)', color: MUTED,
                           padding: '3px 9px', borderRadius: 4, fontSize: '0.7rem', fontFamily: 'inherit', cursor: 'pointer' }}>
            ↻ refresh
          </button>
        </div>
        {PASSES.map((meta) => (
          <PassStrip key={meta.key} meta={meta} pass={status?.passes?.[meta.key]} status={status} gate={gate} today={today} />
        ))}
        {/* ── 🎢 🗺️ the two tape-burst passes (2026-10-14) — own strip, own window ── */}
        <div style={{ ...EYEBROW, marginTop: '0.55rem' }} data-testid="tape-passes-head">🎢 🗺️ Tape-burst passes · they ring your phone · judged only inside their own window</div>
        <div data-testid="tape-passes">
          {TAPE_PASSES.map((meta) => (
            <PassStrip key={meta.key} meta={meta} pass={status?.passes?.[meta.key]} status={status} gate={gate} today={today} />
          ))}
        </div>
        {/* ── 🎚️ buyers in control on the pinned names (2026-10-16) — own row, the tape window ── */}
        <div data-testid="tape-control">
          <PassStrip meta={TAPE_CONTROL_PASS} pass={status?.passes?.[TAPE_CONTROL_PASS.key]} status={status} gate={gate} today={today} />
        </div>
        {/* ── 🚩 🧠 the two 1-minute page passes (2026-10-27) — own strip, outside the header count; live since 2026-10-29 ── */}
        <div style={{ ...EYEBROW, marginTop: '0.55rem' }} data-testid="gg1m-passes-head">🚩 🧠 Gajjala 1-min passes · they ring your phone since 2026-10-29 · not counted in the header</div>
        <div data-testid="gg1m-passes">
          {GG1M_PASSES.map((meta) => (
            <PassStrip key={meta.key} meta={meta} pass={status?.passes?.[meta.key]} status={status} gate={gate} today={today} />
          ))}
        </div>
        {/* ── 🥇 Luk's pass (2026-11-01) — own strip, outside the header count; LIVE 2026-11-01 by his call ("Lets make it live. also alerts too."), SHADOW again by his later word ("Kill the alerts on 1 min time frame they are not reliable"); right after the 1-minute block, before the 🧪 strip ── */}
        <div style={{ ...EYEBROW, marginTop: '0.55rem' }} data-testid="luk-passes-head">🥇 Luk's pass · recorded in shadow, never sent (your word: off) · not counted in the header</div>
        <div data-testid="luk-passes">
          {LUK_PASSES.map((meta) => (
            <PassStrip key={meta.key} meta={meta} pass={status?.passes?.[meta.key]} status={status} gate={gate} today={today} />
          ))}
        </div>
        {/* ── 🩳 the High SI 9/21 EMA cross pass (2026-11-23) — own strip, outside the header count; right after 🥇 Luk, before the 🧪 strip; switched off since GAJJALA_CROSS_PUSH_OFF_SINCE (clean-alerts spec §3.4) ── */}
        <div style={{ ...EYEBROW, marginTop: '0.55rem' }} data-testid="ggs-passes-head">{`🩳 High SI cross pass · switched off since ${GAJJALA_CROSS_PUSH_OFF_SINCE} — counted, never sent · not counted in the header`}</div>
        <div data-testid="ggs-passes">
          {GGS_PASSES.map((meta) => (
            <PassStrip key={meta.key} meta={meta} pass={status?.passes?.[meta.key]} status={status} gate={gate} today={today} />
          ))}
        </div>
        {/* ── 🧪 the audited pass (2026-11-01) — own strip: it never rings; never under the 1-minute "they ring your phone" eyebrow ── */}
        <div style={{ ...EYEBROW, marginTop: '0.55rem' }} data-testid="gga-passes-head">🧪 Gajjala · Audited pass · recorded in shadow, never sent · not counted in the header</div>
        <div data-testid="gga-passes">
          {GGA_PASSES.map((meta) => (
            <PassStrip key={meta.key} meta={meta} pass={status?.passes?.[meta.key]} status={status} gate={gate} today={today} />
          ))}
        </div>
        {/* ── the once-a-day passes ── */}
        <div style={{ ...EYEBROW, marginTop: '0.55rem' }}>🗓️ Daily passes</div>
        {DAILY_PASSES.map((meta) => (
          <DailyPassStrip key={meta.key} meta={meta} pass={status?.passes?.[meta.key]} gate={gate} today={today} />
        ))}
        {status?.disclaimer ? <div style={{ fontSize: '0.64rem', color: DIM, marginTop: '0.3rem' }}>{status.disclaimer}</div> : null}
      </section>

      {/* ── filters ── */}
      <section style={{ ...CARD, paddingBottom: '0.5rem' }} aria-label="Filters">
        <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', alignItems: 'center' }} role="group" aria-label="Kind filters">
          {KIND_CHIPS.map((k) => {
            const on = allMode || kindList.includes(k);
            return (
              <button key={k} type="button" onClick={() => toggleKind(k)} aria-pressed={on}
                      className={`sepa-chip ${on ? 'is-active' : ''} ${allMode ? 'sepa-chip--passive' : ''}`}
                      title={allMode ? `Show only ${kindLabel(k)}` : on ? `Hide ${kindLabel(k)}` : `Add ${kindLabel(k)}`}>
                {kindLabel(k)}
              </button>
            );
          })}
          <button type="button" onClick={() => writeKinds(allMode ? [...ZONE_KINDS] : 'all')} aria-pressed={allMode}
                  className={`sepa-chip ${allMode ? 'is-active' : ''}`}
                  title="Every push kind, including flash cards, reminders and breakouts">
            📣 all pushes
          </button>
        </div>
        <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', alignItems: 'center', marginTop: '0.5rem' }}>
          <span role="group" aria-label="Window" style={{ display: 'inline-flex', gap: '0.35rem', flexWrap: 'wrap' }}>
            {DAY_CHOICES.map((c) => (
              <button key={c.days} type="button" onClick={() => setDays(c.days)} aria-pressed={days === c.days}
                      className={`sepa-chip ${days === c.days ? 'is-active' : ''}`}
                      title={c.untilOffset != null ? 'That ET day only' : `Since 00:00 ET ${c.window}`}>
                {c.label}
              </button>
            ))}
          </span>
          <input
            aria-label="Ticker"
            className="sepa-select"
            placeholder="ticker"
            value={tickerDraft}
            onChange={(e) => setTickerDraft(e.target.value.toUpperCase())}
            onKeyDown={(e) => { if (e.key === 'Enter') commitRef.current(tickerDraft); }}
            onBlur={() => commitRef.current(tickerDraft)}
            style={{ fontSize: '0.78rem', padding: '0.3rem 0.5rem', width: '7rem', textTransform: 'uppercase' }}
          />
          {ticker ? (
            <button type="button" className="sepa-chip" onClick={() => setTicker('')} title="Clear the ticker filter">✕ {ticker}</button>
          ) : null}
          <Link to="/notifications" style={{ marginLeft: 'auto', fontSize: '0.7rem', color: '#9aa8c8', textDecoration: 'none' }}>
            mute / enable kinds at Notifications →
          </Link>
        </div>
      </section>

      {/* ── the list ── */}
      <section style={CARD} aria-label="Alerts list">
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.5rem' }}>
          <div style={EYEBROW}>🗂️ Pushed {windowText}{ticker ? ` · ${ticker}` : ''}</div>
          <div className="mono" style={{ fontSize: '0.66rem', color: DIM }}>
            {visible
              ? (folded > 0
                  ? `${visible.length} rows · ${visible.length + folded} alerts`
                  : `${visible.length} alert${visible.length === 1 ? '' : 's'}`)
              : ''}
            {/* **[C2]** `rawTruncated` is the SERVER's cut on the raw push fetch:
                a folded answer serves fewer rows than it read, so the old
                rows.length test went quiet exactly when the page was least
                complete. The length test stays for a flat / older answer. */}
            {rawTruncated || (rows && rows.length >= MAX_LIMIT) ? ` · newest ${MAX_LIMIT} only — narrow the window` : ''}
            {' '}· times in ET · history keeps 90 days (recorded since 2026-05-21)
          </div>
        </div>

        {error ? (
          <div style={{ padding: '0.4rem 0.6rem', background: 'rgba(239,68,68,0.06)', border: '1px solid rgba(239,68,68,0.2)',
                        borderRadius: 4, fontSize: '0.76rem', color: '#fca5a5', marginBottom: '0.4rem' }}>
            could not load alerts — {error}
          </div>
        ) : null}

        {visible === null && !error ? (
          <div style={{ color: MUTED, fontSize: '0.8rem', padding: '0.5rem 0' }}>loading…</div>
        ) : null}

        {visible && visible.length === 0 ? (
          <div data-testid="alerts-empty" style={{ padding: '0.7rem 0.9rem', background: 'rgba(20,20,22,0.5)', border: '1px dashed rgba(255,255,255,0.1)',
                        borderRadius: 6, fontSize: '0.78rem', color: MUTED, lineHeight: 1.5 }}>
            No {kindsText}alerts{ticker ? ` for ${ticker}` : ''} {windowText}.{skipNote}
          </div>
        ) : null}

        {groups.map(([day, list]) => (
          <div key={day} style={{ marginBottom: '0.6rem' }}>
            <div className="mono" style={{ fontSize: '0.66rem', color: MUTED, letterSpacing: '0.06em', textTransform: 'uppercase', margin: '0.4rem 0 0.3rem' }}>
              {etDayHeading(day)} · {list.length}
            </div>
            {list.map((r) => <AlertRowCard key={r._id} row={r} />)}
          </div>
        ))}

        {loading && visible ? <div style={{ color: DIM, fontSize: '0.7rem' }}>refreshing…</div> : null}
      </section>

      <p style={{ fontSize: '0.68rem', opacity: 0.55 }}>
        Supply & Demand alerts are a configured price-structure read (owner settings), not advice.
        A name on the phone is not a buy; a name missing from the phone may still be on the board.
      </p>
    </div>
  );
}

export default AlertsPage;
