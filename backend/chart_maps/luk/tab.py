"""🥇 Luk's tab — the served board (BUILD SPEC luk-tab §3.10, WP-C, 2026-11-01). Reads Mongo ONLY (the `luk_*`
collections the Luk pass writes); the route adds the ONE live fan-out for the shown tiles.

Ajay 2026-11-01: "look at other winners of US stocks champion ship and pic the next best one like Gajjala. Implement
their strategy please if they have online resources. ... I need something like Gajjlala that is exposed".

Every served sentence is composed HERE or in the module that owns it (ledger.py's 🏁 words, screens.py's screen titles,
playbook.py's Playbook, market_state.py's index words, detectors.py's listing reasons) — the FE prints what it is given.
Every number in a template is a constants name read at call time (chart_maps.luk.constants, or GC's cadence through the
LUK variant). The word is "reversal", never the b-word; the word "edge" is never served. Every 🥇 A+ rings his phone
since LC.LUK_LIVE_SINCE by his word (Ajay 2026-11-01: "Lets make it live. also alerts too."); the push / honesty words
follow luk.variant.push_mode() at call time (anything but "live" serves the shadow words: recorded, never sent).
UNMEASURED: nothing here trades, sizes or enters a lane.

2026-11-11 (Ajay ~15:35 ET, verbatim: "It still show HQ as the first ticker for me"): every card carries `not_reread`
/ `not_reread_text` (its stored read is older than the latest pass's `at`), and of the cards shown the ones the latest
pass re-read come first — ORDER_VARIANT A (cut first, then the stable partition: the same cards as before), chosen by
the main session as the set-preserving default; variant B (re-read first, then the cut) = HIS CALL, not built. Display
only: the names read, the gates, the pushes and the counts are unchanged.

2026-11-12 (Ajay, verbatim: "Luks scan is not realtime I see all dated values can you make it realtime"): the pass
re-reads every card the board shows (+ today's 🥇 alert cards) AFTER the push gate (luk.run step 13b, display only —
a re-read rings nothing). Served here: the pass-line tail "{read} of {board} board cards re-read", the cost clause
(at most LUK_REREAD_MAX; the last pass's re-read COUNT, never a name list — each card not re-read already says so on
its own card), the push tail, `pass.next_read_sec` (the board re-GETs right after the next cron pass is due; once that
pass is overdue by more than one cadence it falls back to the cadence), and per card `live_level` (the levels the
house 30 s card poll compares against — none on a stopped card) and `not_rung_text` (a board re-read A+ whose gate
claim ids are both absent — the pass writes `not_rung`). Every number a constants name read at call time.

Reused by import (one engine per concept): gajjala.tab's formatters (`_px`, `_pct`, `_hhmm`, `_et`, `_plain`, `_f`),
its `_session_block` (minus GG's first-15-minutes keys — Luk trades the first candle), `_pass_block` (as_of / stale /
warming over the LUK variant's cadence), `_tile_lines` and `_on_bars` (the PatternChart BUY / TRIGGER / STOP lines and
markers); chart_maps.board `_href`; luk.ledger.served_block (🏁), luk.playbook.playbook (📓), luk.screens titles,
luk.market_state.block (🧭). Never gajjala.variant.served_block / word (they read GG's constants).
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, time as dtime, timedelta
from typing import Optional

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V

from . import charts as LCH            # 🥇 2026-12-23 — the card's strategy chart block (display only)
from . import constants as LC
from . import market_state as MS
from . import tiers as TI
from . import variant as VL
from .variant import LUK

log = logging.getLogger("chart_maps.luk.tab")

# ── the board's own words (every number a constants name, formatted at call time) ──────────────────────────────────
TITLE = ("🥇 Luk's — Martin Luk's published pullback / opening-range method, built from his own words · UNMEASURED")
_HONESTY = ("2025 US Investing Championship winner (+969.8%, $20k+ stock division; 2026 leader +785.8% through Sep "
            "30). He sells no product — no paid subscription or service (his X bio) — and trades both directions; "
            "every rule here is his own words in free sources, cited line by line on the 📓 Playbook; his selling "
            "and exposure are discretionary by his own admission, so what is computed here is the entry, the stop "
            "and one exit he stated. {mode} Nothing here is measured, trades, sizes or enters a lane.")
HONESTY_LIVE = _HONESTY.replace("{mode}", "Every alert here rings your phone since {since} by your call (\"{words}\").")
HONESTY_SHADOW = _HONESTY.replace("{mode}", "Every alert is recorded in shadow, never sent.")
FAULT_TEXT = "🥇 The board could not be read this time — the next re-read tries again."
PASS_TEXT = ("pass {hhmm} ET · bars through {through} · {n_read} read of {shortlist} shortlisted · {screened} screened "
             "· {not_screened} not screened yet")
PASS_TEXT_ON_DEMAND = ("🔄 on-demand pass {hhmm} ET · bars through {through} · {n_read} read of {shortlist} "
                       "shortlisted · {screened} screened · {not_screened} not screened yet")      # 2026-11-11 scan now
PASS_NONE_TEXT = "no 🥇 pass on file for this session yet — it runs every {cad} minutes, {open}–{close} ET"
THROUGH_NONE = "—"
# RE-PINNED 2026-11-25 (Ajay: "Kill the alerts on 1 min time frame they are not reliable"): mode-neutral words — was "still rings" / "rings as always", false while shadow
LATENCY_TEXT = ("a {one}-minute trigger is read on the next {cad}-minute pass — up to {cad} minutes after its bar closed — "
                "and is still an A+ when no later bar touched the stop")
PUSH_TEXT_LIVE = ("📲 Every 🥇 A+ rings your phone since {since} by your call (\"{words}\") — once per name, setup and "
                  "session, only when the entry bar is inside the regular session; a 1-minute trigger can ring up to "
                  "{cad} minutes after its bar closed. UNMEASURED.")
PUSH_TEXT_SHADOW = "📵 Every 🥇 A+ is recorded in shadow, never sent, until you say so. UNMEASURED."
RECORD_TEXT = ("🏁 The Track record starts {from_}: every 🥇 A+ recorded here is graded by Luk's trade math — the stop "
               "or the first daily close below the {ema} EMA.")
EXTERNAL_TEXT = ("External backtests of his entry (rootchunhe/martin-luk-backtesting; zongfan2/TradingAgents) are quoted "
                 "verbatim with their links on the 📓 Playbook — EXTERNAL, not re-run here.")
COST_TEXT = ("Per pass, every {cad} minutes {open}–{close} ET: one whole-market snapshot, at most {daily} daily fetches, "
             "at most {shortlist} names' minute bars (prior sessions loaded once per name, up to {hourly} each), at "
             "most {grade} 🏁 grade loads.")
COST_LAST_TEXT = " Last pass: {calls}."
CALL_WORDS = (("snapshot", "snapshot"), ("daily_fetch", "daily"), ("minute_today", "minute today"),
              ("minute_prior", "minute prior"), ("index", "index"), ("caps", "caps"))
COUNTS_TEXT = ("{aplus} A+ · {triggered} triggered earlier · {forming} forming · {listed} listed · {stopped} stopped — "
               "over {shortlist} shortlisted of {screened} screened")
COUNTS_LEGEND = (
    ("aplus", "A+", "every rule of the setup met and the trigger bar traded through and closed — on the 1-minute frame "
                    "closed since the previous pass with no stop touch since, on the 5-minute frame the latest closed "
                    "bar"),
    ("triggered", "triggered earlier", "the trigger traded earlier today and no later bar touched the stop"),
    ("forming", "forming", "the context is met and the level is armed; no bar has taken it out yet"),
    ("listed", "listed", "broke, but one of his listing rules says not A+ — the reason is on the card"),
    ("stopped", "stopped", "broke, then a later closed bar traded at or under the stop"),
    ("none", "no setup", "no context for the setup today — never carded"),
)
STATE_ORDER_TEXT = "A+ first, then triggered earlier, forming, listed, stopped — the newest break first within a state"
REREAD_ORDER_TEXT = ("of the cards shown: the ones the latest pass re-read first, the ones it did not re-read after "
                     "them")                                            # 2026-11-11 ORDER_VARIANT A (cut first)
ORDER_NOTE = REREAD_ORDER_TEXT + " · in each group: " + STATE_ORDER_TEXT
STATE_LABEL = {
    "aplus": "A+ — every rule met, the trigger bar traded through and closed",
    "triggered": "triggered earlier",
    "forming": "forming — {level_text} armed",
    "listed": "listed — {listed_why}",
    "stopped": "stopped",
}
LEVEL_TEXT = "trigger {px}"
TRIGGER_TEXT = "trigger {px}"
TRIGGER_BROKE_TEXT = "trigger {px} · broke on the {frame_text} closing {hhmm} ET"
STOP_TEXT = "stop {stop} (−{pct:.1f}%) · R ${r}"
STOP_SWITCH_TAIL = " · stop = the {five}-minute entry candle low (entry-to-LOD > {pct:g}%)"
FRAME_TEXT = {"1m": "1-minute candle", "5m": "5-minute candle"}
ADR_OVER_TEXT = ">{pref:g}% ADR ({adr:.1f}%) — his preference, not a hard rule"
ADR_UNDER_TEXT = "ADR {adr:.1f}% — under his {pref:g}% preference (not a rule)"
FLUSH_TEXT = "flushed {d:.1f}% below the hourly {ema} EMA at {hhmm}"
FLUSH_TOUCH_TEXT = "touched the hourly {ema} EMA at {hhmm}"
FLUSH_NONE_TEXT = "no touch of the hourly {ema} EMA today"
READ_AT_TEXT = "read at {hhmm} ET"
NOT_REREAD_TEXT = "not re-read since {hhmm} ET"                 # 2026-11-11: the card's OWN read time, ET
# ── 2026-11-12 realtime cards (Ajay: "Luks scan is not realtime I see all dated values can you make it realtime") ──
PASS_REREAD_TAIL = " · {read} of {board} board cards re-read"
COST_REREAD_TEXT = (" Then, after the push gate, every card the board shows (at most {most}) and every card a 🥇 alert "
                    "opened today is re-read with the pass budget left — a re-read rings nothing.")
COST_REREAD_LAST_TEXT = " Re-read last pass: {read} of {asked}{missed}."
COST_MISSED_TEXT = " — {n} not re-read (each says so on its card)"          # critique C6: a count, never a name list
PUSH_REREAD_TAIL = " A card re-read only for the board rings nothing — its A+ says so on the card."
NOT_RUNG_TEXT = "A+ on a board re-read — it did not ring (pushes come from the pass's shortlisted names)"
LIVE_LEVEL_STATES = ("aplus", "triggered", "forming", "listed")    # a stopped card gets no live words (critique)
SCREENS_RANK_TEXT = "{emoji} #{rank}"
SCREEN_SORTED_BY = {"premarket": "sorted by pre-market % change", "leader": "sorted by 1-month % change",
                    "potent": "sorted by % change"}
NOT_SCREENED_TEXT = ("{not_screened} names not screened yet — their daily facts are pending (at most {daily} new daily "
                     "fetches per pass); {screened} screened on the last pass")
NOT_SCREENED_NONE_TEXT = "no 🥇 pass on file for this session yet — nothing screened"
CONSIDERATIONS_TEXT = ("He is considering a $100M dollar-volume floor and filtering biotechs and buyouts/mergers out "
                       "(iMBI3ZcQ6sU 1:17:58–1:18:43) — listed, not applied: HIS CALL")
SCREENS_HONESTY = ("His settings applied to the house snapshot and the cached daily bars; the 1-week, 1-month and ADR "
                   "formulas are Cheetah's (HIS CALL #10) and a cap the house cache lacks is kept, not filtered (HIS "
                   "CALL #12). A screen lists names — it is not a buy list. UNMEASURED.")
SCREEN_HEADS = {
    "premarket": (("rank", "#"), ("symbol", "Symbol"), ("price_text", "Price"), ("pm_chg_text", "Pre-market %"),
                  ("cap_text", "Cap"), ("avg_vol_text", "10-day avg vol"), ("px_vol_text", "Price × vol"),
                  ("vol_1w_text", "1-week volatility"), ("tier_text", "Tier"), ("adr_text", "ADR")),
    "leader": (("rank", "#"), ("symbol", "Symbol"), ("price_text", "Price"), ("perf_1m_text", "1-month %"),
               ("cap_text", "Cap"), ("avg_vol_text", "10-day avg vol"), ("px_vol_1w_text", "1-week price × vol"),
               ("tier_text", "Tier"), ("adr_text", "ADR")),
    "potent": (("rank", "#"), ("symbol", "Symbol"), ("price_text", "Price"), ("chg_text", "% change"),
               ("chg_from_open_text", "From open"), ("cap_text", "Cap"), ("px_vol_text", "Price × vol"),
               ("vol_1w_text", "1-week volatility"), ("tier_text", "Tier"), ("adr_text", "ADR")),
}

TILE_STATES = ("aplus", "triggered", "forming", "listed", "stopped")       # `none` is never carded
COUNT_STATES = ("aplus", "triggered", "forming", "listed", "stopped", "none")
SETUP_SUBS = tuple(LC.SETUPS)
SCREEN_SUBS = ("premarket", "leader", "potent")
PLAYBOOK_SUB = "playbook"
TRACK_SUB = "track_record"
SHORT_SUB = LC.LUK_SHORT_SUB          # 2026-12-22 ↓ shorts — served by luk.short_cards (display only, never sent)
SUB_KEYS = tuple(k for k, _e, _l in LC.SUBS)
SUB_META = {k: (e, label) for k, e, label in LC.SUBS}
PAYLOAD_KEYS = ("tab", "label", "title", "honesty", "variant", "session", "pass", "strip", "subs", "sub", "counts",
                "counts_text", "counts_legend", "tiles", "order_note", "screens", "playbook", "track_record", "focus",
                "fault", "fault_text", "scan",                                    # + "scan" 2026-11-11 (🔄 scan now)
                "day_read",                                                       # + "day_read" 2026-11-15 (🌫️ owner only)
                "counts_scope", "watch",                                          # 2026-12-25 whose counts · watch ended
                "ended")                                                          # + "ended" 2026-11-12 (🏁 fold)
UNIT_SEC_PER_MIN = 60                                                       # a unit, not a rule

# ── 🔄 scan now (Ajay 2026-11-11, verbatim: "Can you put an ondeman scan button for Luk' scans too") ─────────────────
# The served `scan` block (scan_block below) — the keys of 🚩's gajjala.tab.scan_block so the FE reuses one type; every
# word Luk's own, every number a constants name formatted at call time. The block is served to EVERY reader (🚩 parity,
# HIS CALL H8); only the button is owner-only (the FE's is_admin, the POST's stealth 404).
SCAN_AS_OF_CLOSED = "outside 🥇 Luk's pass window — last pass {hhmm} ET {date}"                                  # LS3
SCAN_AS_OF_CLOSED_NONE = "outside 🥇 Luk's pass window — no pass on file"                                        # LS3
SCAN_AS_OF_ON_DEMAND = "🔄 scanned on demand {hhmm} ET{bars}"                                                     # LS1
SCAN_AS_OF_CRON = "last pass {hhmm} ET{bars}"                                                                     # LS2
SCAN_AS_OF_OTHER = "last pass {date} {hhmm} ET — none yet this session"                                           # LS2b
SCAN_AS_OF_NONE = "no pass on file yet"                                                                           # LS2b
SCAN_BARS_TAIL = " · bars through {through}"
SCAN_SCANNING_ON_DEMAND = "scanning… an on-demand pass started{when} — {tail}"                                    # LS4
SCAN_SCANNING_CRON = "scanning… the {cad}-minute 🥇 pass started{when} — {tail}"                                  # LS5
SCAN_WHEN = " at {started} ET"
SCAN_TAIL = "the board below is the {shown} ET read until it lands"
SCAN_TAIL_NONE = "the board fills when it lands"
RESCAN_TITLE = ("Run one 🥇 pass now — its push gate runs dry, so it rings no device; the {cad}-minute pass's push gate "
                "runs as always: {latency}. A pass that finished under {reuse} s ago is reused; a scan starts only after this "
                "slot's {cad}-minute pass landed (or skipped itself) and when it can end {margin} s before the next "
                "one")                                                                                            # LS9

# ── 🏁 2026-11-12 ended cards fold (Ajay: "Is this still good ro enter? From Luks" → "I shouldn't be seeing this" →
# "I want it to be realtime") — SPEC lukend §3.2. A card whose Luk trade is OVER (the engine's own answers: the read
# says `stopped`, or the 🏁 graded the exit) leaves the live list for ONE served fold line under the cards; the house
# 30 s card poll folds it the moment its live price trades at or under the stop (`live_fold`, the FE latches). Display
# only: nothing here changes what rings, the A+ rule, the 🏁 grading, a gate, a threshold or a push.
CARD_CLOSE_EXIT_ON = False   # HIS CALL #1 (spec lukend §7) — OFF until his word: the card's 15:55–16:00 bar is not the
                             # official close (59 pairs, 12 equal, 1 opposite answer in 36 — ARRY 2026-11-10)
ENDED_EMOJI = "🏁"
ENDED_HEAD_TEXT = "ended {when} — stopped or closed below the daily {ema} EMA (Luk's exit)"   # {ema} = LC.LUK_PULLBACK_DAILY_EMA
ENDED_WHEN_TODAY = "today"
ENDED_WHEN_DAY = "on {md}"                                   # a past session shown before 04:00 ET (mm-dd)
ENDED_TOGGLE_TEXT = "open"
ENDED_NOTE_TEXT = ("Folded, never deleted — each card says how its trade ended; every 🥇 A+ among them is graded on the "
                   "🏁 Track record.")
ENDED_MORE_TEXT = "+{n} more ended — the count covers all {total}"
ENDED_SUB_TAIL = " · {n} ended — folded under the cards"   # appended to the served sub title
ENDED_STOP_READ_TEXT = "🏁 ended — a closed bar after the trigger traded at or under the stop {stop} (Luk's exit)"
ENDED_LEDGER_TEXT = "🏁 ended — {exit} (Luk's exit, as graded on the 🏁 Track record)"
ENDED_LEDGER_TAIL = " · 🏁 {exit}"
ENDED_CLOSE_TEXT = ("🏁 ended — the {bar} ET bar closed {close} under the daily {n} EMA ({ema} at the prior close; the "
                    "official close can differ) — Luk's exit")          # [C1] served only when CARD_CLOSE_EXIT_ON
LIVE_FOLD_TEXT = ("🏁 ended — the live price traded at or under the stop {stop} (Luk's exit) · the next pass reads it "
                  "on the closed bar")
LIVE_FOLD_SESSION = "rth"          # MINE — = zone_edge.session_state's regular-session word (a test pins equality)
WINDOW_CLOSED_TEXT = "entry window closed {hhmm} ET — not an entry"
OPEN_TRADE_TEXT = "open trade since {hhmm} ET, not a new entry"
TRADE_STATES = ("aplus", "triggered")   # the trigger traded and no closed bar touched the stop since
FOLD_KEYS = ("ended", "ended_why", "ended_text", "trade_text", "live_fold")
ENDED_KEYS = ("n", "emoji", "head_text", "toggle_text", "note_text", "more_text", "open", "tiles")
WINDOW_CRIT_KEY = "in_window"      # the detectors' criterion key — served ONLY for setups with his candle window

# ── 2026-12-25 the watch block (Dot review, the 2026-12-24 13:00 ET close: Z 13:15, CBUS / ZG 13:05) ────────────────
# "watch ended" = his entry window or the session is over. It is NEVER a trade exit: an exit has its own words (the 🏁
# fold above). A card says the exit is not known only where that is so (`_exit_not_known`): the ↓ shorts, whose 🏁 this
# board does not read, and a long A+ the 🏁 recorded and has not graded. Display only: nothing here changes a read, a
# gate, a push or the cards the pass picks.
WATCH_KEYS = ("ended", "ended_text", "exit_text", "history_only", "history_text")
WATCH_SESSION_TEXT = "watch ended — the {md} session closed {hhmm} ET"
WATCH_WINDOW_TEXT = "watch ended — entry window closed {hhmm} ET"
WATCH_EXIT_TEXT = "paper trade exit not known here — a watch that ended is not a trade exit"
WATCH_NOTE_TEXT = "The watch ending is not a trade exit."
WATCH_NOTE_SHORT_TEXT = "The watch ending is not a trade exit: this board does not know whether a paper trade was closed."
TRADE_NOT_GRADED = "pending"                                        # luk.ledger.state_of's word (pinned equal in the tests)
WATCH_AFTER_CLOSE_TEXT = "after the {hhmm} ET close, history only"
WATCH_BEFORE_OPEN_TEXT = "started before the {hhmm} ET open, history only"
WATCH_UNREADABLE_TEXT = "entry bar time not readable, history only"

_STATE_RANK = {s: i for i, s in enumerate(TILE_STATES)}


# ── small helpers ──────────────────────────────────────────────────────────────────────────────────────────────────
def _cad_min() -> int:
    """The Luk pass cadence in minutes — the LUK variant's cadence constant (GC.PASS_CADENCE_SEC), never typed."""
    return int(V.cadence_sec(LUK)) // UNIT_SEC_PER_MIN


def _store(store):
    if store is not None:
        return store
    from . import store as LS
    return LS.default()


def _soft(what: str, fn, *a, default=None, **kw):
    """One block's fault never takes the board down: logged, the default served."""
    try:
        return fn(*a, **kw)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("luk tab: %s failed: %s", what, type(exc).__name__)
        return default


def _hm(stamp) -> Optional[str]:
    return GT._hhmm(stamp)


def _is_market_day(d: date) -> bool:
    from catalysts.medical.reaction import is_market_day
    return is_market_day(d)


def _prev_market_day(d: date) -> date:
    from catalysts.medical.reaction import prev_market_day
    return prev_market_day(d)


def session_for(now: Optional[datetime] = None) -> tuple:
    """(session, is_today, in_window) on LUK's window (LUK_PASS_OPEN_ET–LUK_PASS_CLOSE_ET): today from the first pass
    time on a market day; before it, or on a closed day, the last market day."""
    et = GT._et(now)
    today = et.date()
    if _is_market_day(today) and et.time() >= dtime.fromisoformat(LC.LUK_PASS_OPEN_ET):
        return today, True, et.time() <= dtime.fromisoformat(LC.LUK_PASS_CLOSE_ET)
    return _prev_market_day(today), False, False


# ── blocks ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def variant_block() -> dict:
    return {"key": LUK.key, "tab": LUK.tab, "label": LUK.label, "api_base": LUK.api_base,
            "record_from": LC.LUK_RECORD_FROM, "push_mode": VL.push_mode(), "tfs": list(LUK.tfs),
            "primary": LUK.primary}


def session_block(now, session: date, is_today: bool, in_window: bool) -> dict:
    """gajjala.tab._session_block over the LUK variant, minus GG's first-15-minutes keys (GG doesn't trade the first
    15 minutes; Luk trades the first candle — serving GG's quote here would be wrong)."""
    out = GT._session_block(now, session, is_today, in_window, v=LUK)
    out.pop("first15", None)
    out.pop("first15_text", None)
    return out


def honesty() -> str:
    """The board's honesty line of the mode (luk.variant.push_mode(), read at call time)."""
    if VL.push_mode() == "live":
        return HONESTY_LIVE.format(since=LC.LUK_LIVE_SINCE, words=LC.LUK_LIVE_WORDS)
    return HONESTY_SHADOW


def push_text() -> str:
    """The strip's push line of the mode; {cad} = the served pass cadence (_cad_min), never a typed number."""
    if VL.push_mode() == "live":
        txt = PUSH_TEXT_LIVE.format(since=LC.LUK_LIVE_SINCE, words=LC.LUK_LIVE_WORDS, cad=_cad_min())
        return txt + PUSH_REREAD_TAIL if LC.LUK_REREAD_SHOWN else txt      # 2026-11-12: live mode only
    return PUSH_TEXT_SHADOW


def latency_text() -> str:
    return LATENCY_TEXT.format(one=V.frame_minutes("1m", LUK), cad=_cad_min())


def _refresh_of(doc) -> Optional[dict]:
    """The pass doc's `refresh` block (luk.run step 13b, 2026-11-12) when it re-read (`on` True), else None (absent on
    docs written before that build, or the re-read was off / skipped)."""
    r = doc.get("refresh") if isinstance(doc, dict) else None
    return r if isinstance(r, dict) and r.get("on") is True else None


def next_read_sec(cron: Optional[dict], now, session: date, in_window: bool) -> Optional[int]:
    """2026-11-12 (critique C3): seconds until the board should re-GET. None outside the window or with no CRON pass of
    this session. Due = the cron pass `at` + the cadence + its `wall_s`; `over` = now − due. Overdue by more than one
    cadence (passes stopped — a skipped pass writes no doc) → the cadence; else min(cadence, max(LUK_NEXT_READ_SEC,
    ceil(−over) + LUK_NEXT_READ_SEC)). So a tab makes at most cadence / LUK_NEXT_READ_SEC extra GETs per late pass."""
    if not in_window or not isinstance(cron, dict) or cron.get("date") != session.isoformat():
        return None
    c_at = GT._at_utc(cron)
    if c_at is None:
        return None
    cadence = int(V.cadence_sec(LUK))
    due = c_at + timedelta(seconds=cadence + (GT._f(cron.get("wall_s")) or 0.0))
    over = (GT._et(now) - due).total_seconds()
    if over > cadence:
        return cadence
    return int(min(cadence, max(LC.LUK_NEXT_READ_SEC, math.ceil(-over) + LC.LUK_NEXT_READ_SEC)))


def pass_stale(latest: Optional[dict], cron: Optional[dict], now) -> bool:
    """The Luk board's own `pass.stale` at `now` — gajjala.tab._pass_block on Luk's `session_for(now)` and the LUK
    variant, exactly what `pass_block` serves (no new rule). The read-only MCP re-asks it on a later snapshot page."""
    session, _is_today, in_window = session_for(now)
    return bool(GT._pass_block(latest, now, session, in_window, cron=cron, v=LUK).get("stale"))


def pass_block(latest: Optional[dict], cron: Optional[dict], now, session: date, in_window: bool) -> dict:
    """gajjala.tab._pass_block (as_of / stale / warming on the LUK variant's cadence and stale numbers) + the Luk
    pass's own facts: bars through, wall, the read / shortlist / screened counts and the latency fact [C1].
    2026-11-12: the board re-read tail (a doc whose `refresh.on`) and `next_read_sec` (the CRON pass — `cron`, or a
    non-on-demand `latest` when `cron` is None: gajjala.tab._pass_block's own pre-split rule)."""
    out = GT._pass_block(latest, now, session, in_window, cron=cron, v=LUK)
    ref = cron if cron is not None else (latest if isinstance(latest, dict) and not latest.get("on_demand") else None)
    out["next_read_sec"] = next_read_sec(ref, now, session, in_window)
    this = isinstance(latest, dict) and latest.get("date") == session.isoformat()
    bt = (latest or {}).get("bars_through") if this else None
    bt = bt if isinstance(bt, dict) else {}
    through = bt.get("t1_et") or bt.get("t5_et") or THROUGH_NONE
    out.update(bars_through_et=(bt.get("t1_et") or bt.get("t5_et")) if this else None,
               wall_s=GT._f((latest or {}).get("wall_s")) if this else None,
               latency_text=latency_text())
    if this:
        scr = latest.get("screens") if isinstance(latest.get("screens"), dict) else {}
        sl = latest.get("shortlist") if isinstance(latest.get("shortlist"), dict) else {}
        at = GT._at_utc(latest)
        tpl = PASS_TEXT_ON_DEMAND if latest.get("on_demand") else PASS_TEXT     # 2026-11-11: an on-demand pass says so
        out["text"] = tpl.format(hhmm=GT._et(at).strftime("%H:%M") if at else THROUGH_NONE, through=through,
                                       n_read=int(latest.get("n_read") or 0), shortlist=int(sl.get("n") or 0),
                                       screened=int(scr.get("screened_n") or 0),
                                       not_screened=int(scr.get("not_screened_n") or 0))
        rf = _refresh_of(latest)
        if rf is not None:                                                     # 2026-11-12 the board re-read
            out["text"] += PASS_REREAD_TAIL.format(read=int(rf.get("board_read_n") or 0),
                                                   board=int(rf.get("board_n") or 0))
    else:
        out["text"] = PASS_NONE_TEXT.format(cad=_cad_min(), open=LC.LUK_PASS_OPEN_ET, close=LC.LUK_PASS_CLOSE_ET)
    return out


def rescan_title() -> str:
    """LS9 — the button's title: the cadence, the reuse window and the slot margin are constants names read at call
    time, and the latency fact is `latency_text()` spliced in verbatim (never retyped — critique C6)."""
    cad = _cad_min()
    return RESCAN_TITLE.format(cad=cad, latency=latency_text(), reuse=GC.ON_DEMAND_REUSE_SEC,
                               margin=LC.LUK_SLOT_MARGIN_SEC)


def scan_block(latest: Optional[dict], lease: dict, now, session: date, in_window: bool) -> dict:
    """🔄 the served scan line (2026-11-11, every sub, every reader). Keys = 🚩's gajjala.tab.scan_block. state "closed"
    outside Luk's pass window, "scanning" while the Luk lease is held (`lease_state`'s `held` — a holder that claimed
    ≥ LUK_LEASE_SEC ago is not held, so a crashed holder never shows "scanning" forever), else "idle". Composed from
    gajjala.tab's formatters; `bars_through_et` = this session's pass doc `bars_through.t1_et or t5_et`; `note` None.
    Reads its arguments only."""
    lease = lease if isinstance(lease, dict) else {}
    latest = latest if isinstance(latest, dict) else None
    at = GT._at_utc(latest)
    this = bool(latest) and latest.get("date") == session.isoformat() and at is not None
    on_demand = bool((latest or {}).get("on_demand"))
    bt = (latest or {}).get("bars_through") if this else None
    bt = bt if isinstance(bt, dict) else {}
    through = bt.get("t1_et") or bt.get("t5_et") or None
    through = through if isinstance(through, str) and through else None
    hhmm = GT._et(at).strftime("%H:%M") if at is not None else None
    bars = SCAN_BARS_TAIL.format(through=through) if through else ""
    if not in_window:
        state = "closed"
        as_of = (SCAN_AS_OF_CLOSED.format(hhmm=hhmm, date=GT._et(at).date().isoformat()) if at is not None
                 else SCAN_AS_OF_CLOSED_NONE)
    else:
        state = "scanning" if lease.get("held") else "idle"
        if this and on_demand:
            as_of = SCAN_AS_OF_ON_DEMAND.format(hhmm=hhmm, bars=bars)
        elif this:
            as_of = SCAN_AS_OF_CRON.format(hhmm=hhmm, bars=bars)
        elif at is not None:
            as_of = SCAN_AS_OF_OTHER.format(date=GT._et(at).date().isoformat(), hhmm=hhmm)
        else:
            as_of = SCAN_AS_OF_NONE
    scanning_text = None
    started = None
    if state == "scanning":
        hstart = GT._stamp_utc(lease.get("holder_started_at")) or GT._stamp_utc(lease.get("claimed_at"))
        started = GT._when(hstart, session, sec=True)
        shown = GT._when(at, session)
        tail = SCAN_TAIL.format(shown=shown) if shown else SCAN_TAIL_NONE
        when = SCAN_WHEN.format(started=started) if started else ""
        if lease.get("held_by") == "on_demand":
            scanning_text = SCAN_SCANNING_ON_DEMAND.format(when=when, tail=tail)
        else:
            scanning_text = SCAN_SCANNING_CRON.format(cad=_cad_min(), when=when, tail=tail)
    elif at is not None:
        started = GT._when(at, session)
    return {"state": state, "on_demand": on_demand, "started_at_et": started, "bars_through_et": through,
            "as_of_text": as_of, "scanning_text": scanning_text,
            "text": scanning_text if scanning_text else as_of, "note": None,
            "rescan_label": GT.RESCAN_LABEL, "rescan_title": rescan_title()}


def cost_text(latest: Optional[dict] = None) -> str:
    txt = COST_TEXT.format(cad=_cad_min(), open=LC.LUK_PASS_OPEN_ET, close=LC.LUK_PASS_CLOSE_ET,
                           daily=LC.LUK_DAILY_MAX_NEW_PER_PASS, shortlist=LC.LUK_SHORTLIST_MAX,
                           hourly=LC.LUK_HOURLY_SESSIONS, grade=LC.LUK_GRADE_MAX_LOADS)
    if LC.LUK_REREAD_SHOWN:                                                   # 2026-11-12 the board re-read
        txt += COST_REREAD_TEXT.format(most=LC.LUK_REREAD_MAX)
    calls = (latest or {}).get("calls") if isinstance(latest, dict) else None
    if isinstance(calls, dict) and calls:
        parts = [f"{word} {int(calls.get(k) or 0)}" for k, word in CALL_WORDS if k in calls]
        if parts:
            txt += COST_LAST_TEXT.format(calls=" · ".join(parts))
    rf = _refresh_of(latest)
    if LC.LUK_REREAD_SHOWN and rf is not None:
        nr = rf.get("not_read") if isinstance(rf.get("not_read"), list) else []
        missed = COST_MISSED_TEXT.format(n=len(nr)) if nr else ""          # critique C6: the COUNT, never the names
        txt += COST_REREAD_LAST_TEXT.format(read=int(rf.get("read_n") or 0), asked=int(rf.get("asked_n") or 0),
                                            missed=missed)
    return txt


def strip_block(latest: Optional[dict], session: date) -> dict:
    """Folded by default: the 🧭 index words (the pass's market_state block; none on file → every row WORD_NONE), the
    push / record / external / cost / latency lines."""
    this = isinstance(latest, dict) and latest.get("date") == session.isoformat()
    ms = (latest or {}).get("market_state") if this else None
    if not (isinstance(ms, dict) and isinstance(ms.get("rows"), list)):
        ms = MS.block({})
    return {"folded": True, "market_state": ms, "push_text": push_text(),
            "record_text": RECORD_TEXT.format(from_=LC.LUK_RECORD_FROM, ema=LC.LUK_PULLBACK_DAILY_EMA),
            "external_text": EXTERNAL_TEXT, "cost_text": cost_text(latest if this else None),
            "latency_text": latency_text()}


def _listed_kind(why) -> Optional[str]:
    """chase | window | stop_wide — by the detector's own served reason (detectors.chase_why / window_why; every other
    listing reason is the stop-width rule)."""
    if not isinstance(why, str) or not why:
        return None
    from . import detectors as DT
    if why == DT.chase_why():
        return "chase"
    if why == DT.window_why():
        return "window"
    return "stop_wide"


def counts_scope(side: str, setups, null_words: Optional[dict] = None) -> dict:
    """Whose numbers `counts` holds (2026-12-25): the side, its setups and one word per count that side has no number
    for (that count is None, never the other side's number)."""
    return {"side": side, "setups": list(setups), "null_words": dict(null_words or {})}


def counts_block(reads: list, latest: Optional[dict], session: date) -> tuple:
    """(counts, counts_text) over every LONG setup read of the session's reads (each setup counted once per symbol; an
    A+ whose entry bar is outside the session counts as `served_state` serves it). The ↓ shorts sub serves its own
    (luk.short_cards.counts_block)."""
    c = {k: 0 for k in COUNT_STATES}
    c.update(listed_chase=0, listed_stop_wide=0, listed_window=0)
    for doc in reads:
        for setup in SETUP_SUBS:
            r = ((doc.get("setups") or {}) if isinstance(doc, dict) else {}).get(setup)
            st = served_state(r, session) if isinstance(r, dict) else None
            if st in c:
                c[st] += 1
            if st == "listed":
                k = _listed_kind(r.get("listed_why"))
                if k:
                    c[f"listed_{k}"] += 1
    this = isinstance(latest, dict) and latest.get("date") == session.isoformat()
    scr = (latest.get("screens") if this and isinstance(latest.get("screens"), dict) else {}) or {}
    sl = (latest.get("shortlist") if this and isinstance(latest.get("shortlist"), dict) else {}) or {}
    c["screened"] = int(scr.get("screened_n") or 0)
    c["shortlist"] = int(sl.get("n") or 0)
    return c, COUNTS_TEXT.format(**c)


def counts_legend() -> list:
    return [{"key": k, "word": w, "text": t} for k, w, t in COUNTS_LEGEND]


# ── one card ───────────────────────────────────────────────────────────────────────────────────────────────────────
def state_label(read: dict) -> Optional[str]:
    st = read.get("state")
    tpl = STATE_LABEL.get(st)
    if tpl is None:
        return None
    return tpl.format(level_text=LEVEL_TEXT.format(px=GT._px(read.get("trigger"))),
                      listed_why=read.get("listed_why") or "")


def trigger_text(read: dict) -> Optional[str]:
    if GT._f(read.get("trigger")) is None:
        return None
    px = GT._px(read["trigger"])
    hhmm = _hm(read.get("entry_bar_t"))
    if read.get("state") in ("aplus", "triggered", "stopped", "listed") and hhmm:
        return TRIGGER_BROKE_TEXT.format(px=px, frame_text=FRAME_TEXT.get(read.get("frame"), FRAME_TEXT["5m"]),
                                         hhmm=hhmm)
    return TRIGGER_TEXT.format(px=px)


def stop_text(read: dict) -> Optional[str]:
    stop, risk, r = GT._f(read.get("stop")), GT._f(read.get("risk_pct")), GT._f(read.get("r_usd"))
    if stop is None or risk is None or r is None:
        return None
    from . import detectors as DT
    txt = STOP_TEXT.format(stop=GT._px(stop), pct=risk, r=f"{r:.2f}")
    if read.get("stop_src") == DT.SRC_ENTRY_5M:
        txt += STOP_SWITCH_TAIL.format(five=V.frame_minutes("5m", LUK), pct=LC.LUK_LOD_SWITCH_PCT)
    return txt


def adr_text(adr) -> Optional[str]:
    a = GT._f(adr)
    if a is None:
        return None
    pref = LC.LUK_ADR_PREF_PCT
    return (ADR_OVER_TEXT if a > pref else ADR_UNDER_TEXT).format(pref=pref, adr=a)


def flush_text(setup: str, read: dict) -> Optional[str]:
    if setup != "pullback_reversal":
        return None
    ema = LC.LUK_HOURLY_EMAS[0]
    f = read.get("facts") if isinstance(read.get("facts"), dict) else {}
    d, t = GT._f(f.get("flush_depth_pct")), _hm(f.get("touch_bar_t"))
    if t is None:
        return FLUSH_NONE_TEXT.format(ema=ema)
    if d is None:
        return FLUSH_TOUCH_TEXT.format(ema=ema, hhmm=t)
    return FLUSH_TEXT.format(d=d, ema=ema, hhmm=t)


def screens_text(rank: dict) -> Optional[str]:
    if not isinstance(rank, dict):
        return None
    parts = [SCREENS_RANK_TEXT.format(emoji=SUB_META[k][0], rank=rank[k]) for k in SCREEN_SUBS
             if isinstance(rank.get(k), int) and not isinstance(rank.get(k), bool)]
    return " · ".join(parts) or None


def _crit(c: dict) -> dict:
    """One criterion in the served shape {key, label, ok, value, need} (the screens module's `value_text` /
    `need_text` folded onto the detectors' names)."""
    return {"key": c.get("key"), "label": c.get("label"), "ok": c.get("ok"),
            "value": c.get("value", c.get("value_text")), "need": c.get("need", c.get("need_text"))}


def not_reread(read_at: Optional[datetime], latest_at: Optional[datetime]) -> bool:
    """True only when BOTH raw stamps exist and the card's stored read is OLDER than the latest pass (`<`, never
    `!=`: a read written by a pass that did not move "latest" is newer than it and is never tagged)."""
    return isinstance(read_at, datetime) and isinstance(latest_at, datetime) and read_at < latest_at


def _reread_first(tiles: list, focus: str) -> list:
    """STABLE partition: the focused card stays first, then the cards the latest pass re-read, then the cards it
    did not — each group in the order it came in. Where it runs (before / after the cut) is the ONE line in `build`."""
    f = (focus or "").strip().upper() if isinstance(focus, str) else ""
    head = [t for t in tiles if f and t.get("symbol") == f]
    rest = [t for t in tiles if not (f and t.get("symbol") == f)]
    return (head + [t for t in rest if t.get("not_reread") is not True]
            + [t for t in rest if t.get("not_reread") is True])


def not_rung_text(doc: dict, setup: str, state) -> Optional[str]:
    """2026-11-12 (critique C2): NOT_RUNG_TEXT only on a board re-read doc (`refresh_only` True) whose `not_rung` list
    (written by the pass only when the gate's own claim ids are both absent) names this setup AND that reads `aplus`;
    else None (a ring read, a re-read that rang, a doc without `not_rung`, another setup, a later state)."""
    nr = doc.get("not_rung")
    if doc.get("refresh_only") is True and isinstance(nr, (list, tuple)) and setup in nr and state == "aplus":
        return NOT_RUNG_TEXT
    return None


def live_level(read: dict) -> Optional[dict]:
    """2026-11-12: the levels the house 30 s card poll compares the live price against ({trigger, stop, tf} — the
    `levels` body of POST /chart-maps/live), for an aplus / triggered / forming / listed card with a finite trigger or
    stop; None otherwise (a stopped card gets no live words: VS_TEXT's "the read moves when the bar closes" is untrue
    for a stopped Luk read)."""
    trig, stop = GT._f(read.get("trigger")), GT._f(read.get("stop"))
    if read.get("state") not in LIVE_LEVEL_STATES or (trig is None and stop is None):
        return None
    return {"trigger": trig, "stop": stop, "tf": LUK.primary}


# ── 2026-12-25 the watch block ─────────────────────────────────────────────────────────────────────────────────────
def history_text(read: dict, session) -> Optional[str]:
    """Why this card's entry bar is history only, or None. The rule is `luk.alerts.outside_rth` (the alert gate's own;
    no second close rule here) — only the words are picked here, from the house calendar. A card with no entry bar yet
    (forming, or a listing with none) has nothing to refuse; a TRADE_STATES / stopped card without one fails closed."""
    from chart_maps.gajjala import alerts as GA
    from daytrading.data import ET_RTH_OPEN
    from . import alerts as AL
    bar = read.get("entry_bar_t")
    if not bar and read.get("state") not in TRADE_STATES + ("stopped",):
        return None
    try:
        if not AL.outside_rth(bar, session, read.get("frame") or LUK.primary):
            return None
        label = GA.bar_close_et(bar)
        close = GA._closes(session)[0]
        if label is None:
            return WATCH_UNREADABLE_TEXT
        if label.time() > close:
            return WATCH_AFTER_CLOSE_TEXT.format(hhmm=close.strftime("%H:%M"))
        return WATCH_BEFORE_OPEN_TEXT.format(hhmm=ET_RTH_OPEN.strftime("%H:%M"))
    except Exception:                                               # noqa: BLE001 — an unjudged bar is history
        return WATCH_UNREADABLE_TEXT


def served_state(read: dict, session) -> Optional[str]:
    """The state a card serves: the read's own, except that an A+ whose entry bar is outside the session is served as
    `triggered` — history, never an A+. The stored read is never touched."""
    st = read.get("state")
    return TRADE_STATES[1] if st == TRADE_STATES[0] and history_text(read, session) else st


def _served_read(read: dict, ctx: Optional[dict]) -> dict:
    """`read` with its served state. No ctx (the pass's own card list, luk.run._board_names) → unchanged."""
    if not isinstance(ctx, dict) or not isinstance(ctx.get("session"), date):
        return read
    return dict(read, state=served_state(read, ctx["session"]))


def session_ended_text(ctx: Optional[dict]) -> Optional[str]:
    """The session's own "watch ended" words once its regular close (the house calendar) has passed, else None."""
    if not isinstance(ctx, dict) or not isinstance(ctx.get("session"), date):
        return None
    from . import ledger as LG
    d = ctx["session"]
    close = LG.close_utc(d)
    if GT._et(ctx.get("now")) < close:
        return None
    return WATCH_SESSION_TEXT.format(md=f"{d:%m-%d}", hhmm=GT._et(close).strftime("%H:%M"))


def _window_ended_text(setup: str, ctx: dict) -> Optional[str]:
    """His entry window of THIS setup (entry_feed.normalize_luk.window_end — the one per-setup window, long and short)
    when it has passed (strictly: a break closing at the end is inside), else None."""
    from chart_maps.entry_feed import build as EFB, normalize_luk as NLK          # lazy: that module reads luk.*
    end = EFB.aware(NLK.window_end(setup, ctx["session"]))
    if end is None or GT._et(ctx.get("now")) <= end:
        return None
    return WATCH_WINDOW_TEXT.format(hhmm=GT._et(end).strftime("%H:%M"))


def _exit_not_known(doc: dict, setup: str, ctx: dict) -> bool:
    """Does this board NOT know how this card's paper trade ended? A ↓ short: yes, `ctx["trades"]` holds the long 🏁
    rows only. A long card: only when the 🏁 recorded its A+ and has not graded it yet. An open or graded row is known
    (fold_of words it), a row with no fill had no trade, and no row = no paper trade was recorded."""
    if setup not in SETUP_SUBS:
        return True
    trades = ctx.get("trades") if isinstance(ctx.get("trades"), dict) else {}
    trade = trades.get((str(doc.get("symbol") or "").upper(), setup))
    return isinstance(trade, dict) and trade.get("state") == TRADE_NOT_GRADED


def watch_of(doc: dict, setup: str, read: dict, ctx: Optional[dict], *, exited: bool) -> dict:
    """WATCH_KEYS of one card, long or short. `ended` None = not judged (no ctx). `exit_text` only on a card whose
    trigger traded, whose watch ended, which carries no exit of its own (`exited`) and whose exit this board cannot
    know (`_exit_not_known`)."""
    has = isinstance(ctx, dict) and isinstance(ctx.get("session"), date)
    hist = history_text(read, ctx["session"] if has else doc.get("date"))
    text = (session_ended_text(ctx) or _window_ended_text(setup, ctx)) if has else None
    return {"ended": bool(text) if has else None, "ended_text": text,
            "exit_text": (WATCH_EXIT_TEXT if text and not exited and read.get("state") in TRADE_STATES
                          and _exit_not_known(doc, setup, ctx) else None),
            "history_only": hist is not None, "history_text": hist}


def board_watch(ctx: dict, *, note: str = WATCH_NOTE_TEXT) -> dict:
    """The board's own line: the session's close only (each card says its own window). `note` = WATCH_NOTE_SHORT_TEXT
    on the ↓ shorts sub, whose 🏁 this board does not read."""
    text = session_ended_text(ctx)
    return {"ended": text is not None, "ended_text": text, "note_text": note if text else None}


def tile_of(doc: dict, setup: str, *, caps: dict, latest_at: Optional[datetime] = None,
            ctx: Optional[dict] = None) -> dict:
    """One card in the tile shape PatternChart draws off a 🚩 tile (symbol, href, tf, bars, curves, vol_avg, lines,
    markers, bands, badges, stats, why) + Luk's own read in words. `bars5/curves5/vol_avg5` are the stored names.
    `latest_at` (2026-11-11) = the latest pass's raw `at` (aware UTC): a card whose read is older is tagged.
    `ctx` (2026-11-12, 🏁 fold) = build's {trades, now, session, is_today}; None (the pass's re-read names) → only the
    read's own `stopped` folds (fold_of) and the state is the stored one (_served_read)."""
    from chart_maps import board as board_mod
    read = _served_read(dict((doc.get("setups") or {}).get(setup) or {}), ctx)
    fold = fold_of(doc, setup, read, ctx)
    sym = str(doc.get("symbol") or "").upper()
    tile = doc.get("tile") if isinstance(doc.get("tile"), dict) else {}
    bars = list(tile.get("bars5") or [])
    curves = list(tile.get("curves5") or [])
    vol_avg = tile.get("vol_avg5") if isinstance(tile.get("vol_avg5"), dict) else None
    st = read.get("state")
    markers = GT._on_bars([{"date": read.get("entry_bar_t"), "kind": "buy", "label": "A+"}]
                          if st in ("aplus", "triggered", "stopped") and read.get("entry_bar_t") else [], bars)
    facts = doc.get("facts") if isinstance(doc.get("facts"), dict) else {}
    rf = read.get("facts") if isinstance(read.get("facts"), dict) else {}
    cap = caps.get(sym)
    at = GT._stamp_utc(doc.get("updated_at") or doc.get("at"))
    old = not_reread(at, latest_at)
    chips = {"tier_text": TI.tier_text(doc.get("tier") or facts.get("tier")),
             "adr_text": adr_text(facts.get("adr20_pct")),
             "cap_text": doc.get("cap_text"),
             "small_cap_text": TI.small_cap_text(cap),
             "confluence_text": rf.get("confluence_text"),
             "flush_text": flush_text(setup, read),
             "window_text": rf.get("window_text"),
             "screens_text": screens_text(doc.get("screens_rank")),
             "px_vol_text": TI.px_vol_text(facts.get("px_vol"))}                # 2026-12-22 his $-volume split chip
    return {"symbol": sym, "name": doc.get("name"), "href": board_mod._href(sym), "tf": LUK.primary,
            "bars": bars, "curves": curves, "vol_avg": vol_avg, "bands": [], "badges": [], "stats": [],
            "lines": GT._tile_lines(read), "markers": markers,
            "why": read.get("listed_why") or read.get("reason") or None,
            "setup": setup, "state": st, "state_label": state_label(read),
            "frame_text": FRAME_TEXT.get(read.get("frame")),
            "trigger": GT._f(read.get("trigger")), "stop": GT._f(read.get("stop")),
            "risk_pct": GT._f(read.get("risk_pct")), "r_usd": GT._f(read.get("r_usd")),
            "trigger_text": trigger_text(read), "stop_text": stop_text(read),
            "listed_why": read.get("listed_why"),
            "criteria": [_crit(c) for c in read.get("criteria") or [] if isinstance(c, dict)],
            "chips": chips,
            "bars5": bars, "curves5": curves, "vol_avg5": vol_avg,
            "as_of_bar_t5": doc.get("as_of_bar_t5"), "entry_bar_t": read.get("entry_bar_t"),
            "read_at_text": READ_AT_TEXT.format(hhmm=GT._et(at).strftime("%H:%M")) if at else None,
            "not_reread": old,
            "not_reread_text": NOT_REREAD_TEXT.format(hhmm=GT._et(at).strftime("%H:%M")) if old else None,
            "live_level": live_level(read),                                     # 2026-11-12 realtime cards
            "not_rung_text": not_rung_text(doc, setup, st),                     # 2026-11-12 (critique C2)
            **fold,                                                             # 2026-11-12 🏁 ended cards fold
            "watch": watch_of(doc, setup, read, ctx, exited=fold["ended"]),     # 2026-12-25 watch ended ≠ trade exit
            "ema_blink": _ema_blink(curves, bars),                              # 2026-11-15 🔀 blinker (§3.6)
            "chart": LCH.board_block(doc, setup, read, bars),                   # 2026-12-23 🥇 strategy charts (§3.2)
            "gajjala": {"setup": setup, "state": st}}


def _ema_blink(curves: list, bars: list) -> Optional[dict]:
    """🔀 2026-11-15 (SPEC blinker §3.6): the card's 9/21 blinker block on the frame it DRAWS (`curves5` / `bars5`,
    LUK.primary) through THE engine (chart_maps.ema_blink → ema_cross.blink_read) — display only: no Luk sort, gate,
    push or `_order_key` reads it. Missing curves → None; any failure → None (the card still serves)."""
    try:
        from chart_maps import ema_blink as EB
        return EB.block_from_curves(curves, bars, tf=LUK.primary)
    except Exception as exc:                                   # noqa: BLE001
        log.debug("luk tab: ema_blink unavailable: %s", exc)
        return None


# ── 🏁 2026-11-12 ended cards fold (SPEC lukend §3.3) ─────────────────────────────────────────────────────────────
def window_end(read: dict, session: date) -> dtime:
    """His entry window's end for THIS card: its read carries the detectors' `in_window` criterion (only setups with his
    candle window serve it) → detectors._open_plus(LC.LUK_TRIGGER_WINDOW_END_MIN); else (📦 inside day,
    LC.LUK_PDH_WINDOW) → rth_close_time(session)."""
    crits = read.get("criteria") if isinstance(read, dict) else None
    if any(isinstance(c, dict) and c.get("key") == WINDOW_CRIT_KEY for c in crits or []):
        from . import detectors as DT
        return DT._open_plus(LC.LUK_TRIGGER_WINDOW_END_MIN)
    from catalysts.medical.reaction import rth_close_time
    return rth_close_time(session)


def window_closed_hhmm(read: dict, ctx: Optional[dict]) -> Optional[str]:
    """"HH:MM" of window_end when it has passed: not ctx["is_today"] (a past session), or ET now.time() > the end
    (STRICT — a break closing at the end is inside); else None. ctx None → None."""
    if not isinstance(ctx, dict) or not isinstance(ctx.get("session"), date):
        return None
    end = window_end(read, ctx["session"])
    if ctx.get("is_today") is not True:
        return end.strftime("%H:%M")
    now = GT._et(ctx.get("now"))
    return end.strftime("%H:%M") if now.time() > end else None


def _close_bar_words(session: date) -> str:
    """"HH:MM–HH:MM" of the 5-minute bar that closes AT the regular close (frames are right-labelled; the width is the
    LUK variant's 5-minute frame, never typed) — 15:55–16:00, 12:55–13:00 on a half day."""
    from catalysts.medical.reaction import rth_close_time
    c = datetime.combine(session, rth_close_time(session))
    return f"{(c - timedelta(minutes=V.frame_minutes('5m', LUK))):%H:%M}–{c:%H:%M}"


def close_exit(doc: dict, session: date) -> Optional[dict]:
    """{"close", "ema", "bar"} when judgeable, else None. ema = the read doc's daily facts[f"ema{LUK_PULLBACK_DAILY_EMA}"]
    (finite, facts not a Pending) with facts["as_of"] == the prior market day of `session`; close = the tile.bars5 bar
    stamped at the regular close of `session` with NO `s` flag (the bar that closed AT the regular close — a read written
    before the close is never judged), close > 0; bar = the bar's words (_close_bar_words)."""
    from catalysts.medical.reaction import rth_close_time
    from . import daily as DL
    facts = doc.get("facts") if isinstance(doc, dict) else None
    if not isinstance(facts, dict) or DL.is_pending(facts) or facts.get("pending") is True:
        return None
    if facts.get("as_of") != _prev_market_day(session).isoformat():
        return None
    ema = GT._f(facts.get(f"ema{LC.LUK_PULLBACK_DAILY_EMA}"))
    if ema is None or ema <= 0:
        return None
    tile = doc.get("tile") if isinstance(doc.get("tile"), dict) else {}
    want = f"{session.isoformat()} {rth_close_time(session):%H:%M}"
    bar = next((b for b in tile.get("bars5") or [] if isinstance(b, dict) and b.get("t") == want), None)
    if bar is None or bar.get("s"):
        return None
    close = GT._f(bar.get("c"))
    if close is None or close <= 0:
        return None
    return {"close": close, "ema": ema, "bar": _close_bar_words(session)}


def _px_apart(a: float, b: float) -> tuple:
    """(GT._px(a), GT._px(b)) unless the two print the same; then both at the first k from
    price_decimals(round_price(a)) + 1 up to sys.float_info.dig where they differ (ARRY: "4.7250", "4.7251"); repr() of
    both if none differs. Words only — the compare is always the raw Decimal one."""
    import sys
    from trading.broker import price_decimals, round_price
    pa, pb = GT._px(a), GT._px(b)
    if pa != pb:
        return pa, pb
    for k in range(price_decimals(round_price(a)) + 1, sys.float_info.dig + 1):
        sa, sb = f"{a:.{k}f}", f"{b:.{k}f}"
        if sa != sb:
            return sa, sb
    return repr(float(a)), repr(float(b))


def _not_ended() -> dict:
    return {"ended": False, "ended_why": None, "ended_text": None, "trade_text": None, "live_fold": None}


def _ended(why: str, text: str) -> dict:
    return {"ended": True, "ended_why": why, "ended_text": text, "trade_text": None, "live_fold": None}


def fold_of(doc: dict, setup: str, read: dict, ctx: Optional[dict]) -> dict:
    """FOLD_KEYS of one card (first match wins): (1) the read says `stopped`; (2) ctx given, the read is a trade
    (TRADE_STATES) and the 🏁 graded its exit (stop / first daily close below the daily 9 EMA); (3) only when
    CARD_CLOSE_EXIT_ON (HIS CALL #1, OFF): the card's close bar under the prior close's daily 9 EMA after the close +
    settle, unless the 🏁 already walked the official close of this session open; (4) else not ended, with `live_fold`
    (the rule the FE's 30 s poll folds by) and `trade_text` (after his window, a triggered card only). ctx None
    (run._board_names) → only rule 1, and NO live_card import (C6)."""
    from . import ledger as LG
    st = read.get("state") if isinstance(read, dict) else None
    stop = read.get("stop") if isinstance(read, dict) else None
    sym = str(doc.get("symbol") or "").upper() if isinstance(doc, dict) else ""
    has_ctx = isinstance(ctx, dict)
    trades = ctx.get("trades") if has_ctx and isinstance(ctx.get("trades"), dict) else {}
    trade = trades.get((sym, setup))
    trade = trade if isinstance(trade, dict) else {}
    graded = trade.get("state") in ("stopped", LG.EXITS[1])
    exit_txt = trade.get("exit_text") if isinstance(trade.get("exit_text"), str) else ""
    if st == "stopped":                                                               # 1
        text = ENDED_STOP_READ_TEXT.format(stop=GT._px(stop))
        if graded and exit_txt.strip():
            text += ENDED_LEDGER_TAIL.format(exit=exit_txt)
        return _ended(LG.EXITS[0], text)
    if not has_ctx:
        return _not_ended()
    session = ctx.get("session")
    now = GT._et(ctx.get("now"))
    if st in TRADE_STATES and graded:                                                 # 2 [C5]
        why = LG.EXITS[0] if trade.get("state") == "stopped" else LG.EXITS[1]
        return _ended(why, ENDED_LEDGER_TEXT.format(exit=exit_txt))
    if (CARD_CLOSE_EXIT_ON and st in TRADE_STATES and isinstance(session, date)          # 3 [C1] HIS CALL #1
            and now >= LG.close_utc(session) + timedelta(seconds=GC.BAR_SETTLE_SEC)
            and not (trade.get("state") == LG.OPEN and trade.get("through_date") == session.isoformat())):
        ce = close_exit(doc, session)
        if ce is not None:
            from chart_maps.gajjala.ledger import _D
            if _D(ce["close"]) < _D(ce["ema"]):
                pc, pe = _px_apart(ce["close"], ce["ema"])
                return _ended(LG.EXITS[1], ENDED_CLOSE_TEXT.format(bar=ce["bar"], close=pc,
                                                                   n=LC.LUK_PULLBACK_DAILY_EMA, ema=pe))
    out = _not_ended()                                                                # 4
    s = GT._f(stop)
    if (ctx.get("is_today") is True and isinstance(session, date) and st in TRADE_STATES and s is not None
            and s > 0 and now < LG.close_utc(session)):
        from chart_maps import live_card as LCARD                    # [C6] ONLY here — never at module / function top
        out["live_fold"] = {"kind": LCARD.VS_KINDS[1], "session": LIVE_FOLD_SESSION,
                            "until_epoch": LG.close_utc(session).timestamp(),
                            "text": LIVE_FOLD_TEXT.format(stop=GT._px(s))}
    if st == "triggered":
        wc = window_closed_hhmm(read, ctx)
        if wc is not None:
            ft = LG._parse_at(trade.get("fill_t")) if trade.get("state") == LG.OPEN else None
            out["trade_text"] = (OPEN_TRADE_TEXT.format(hhmm=GT._et(ft).strftime("%H:%M")) if ft is not None
                                 else WINDOW_CLOSED_TEXT.format(hhmm=wc))
    return out


def live_tiles(tiles: list) -> list:
    """THE split (build AND run._board_names): every card whose `ended` is not True, in the order given."""
    return [t for t in tiles if t.get("ended") is not True]


def ended_block(ended: list, focus: str, limit: int, *, is_today: bool, session: date) -> dict:
    """ENDED_KEYS: n = len(ended) (all); tiles = _clip_focus(ended, focus, limit) when ended else []; open = the focus
    symbol among them; head_text = ENDED_HEAD_TEXT (when = today / on mm-dd, ema = LC.LUK_PULLBACK_DAILY_EMA);
    more_text = ENDED_MORE_TEXT when n > len(tiles) else None. Served on every SETUP sub, n 0 included (the FE needs the
    head words for a live fold); None on screens / 📓 / 🏁 (build)."""
    ended = list(ended or [])
    tiles = _clip_focus(ended, focus, limit) if ended else []
    f = (focus or "").strip().upper() if isinstance(focus, str) else ""
    n = len(ended)
    when = ENDED_WHEN_TODAY if is_today else ENDED_WHEN_DAY.format(md=f"{session:%m-%d}")
    return {"n": n, "emoji": ENDED_EMOJI,
            "head_text": ENDED_HEAD_TEXT.format(when=when, ema=LC.LUK_PULLBACK_DAILY_EMA),
            "toggle_text": ENDED_TOGGLE_TEXT, "note_text": ENDED_NOTE_TEXT,
            "more_text": ENDED_MORE_TEXT.format(n=n - len(tiles), total=n) if n > len(tiles) else None,
            "open": bool(f) and any(t.get("symbol") == f for t in ended), "tiles": tiles}


def _order_key(t: dict) -> tuple:
    digits = "".join(ch for ch in str(t.get("entry_bar_t") or "") if ch.isdigit())
    newest = -float(digits) if digits else float("inf")
    return (_STATE_RANK.get(t.get("state"), len(TILE_STATES)),
            newest if t.get("state") != "forming" else 0.0, t.get("symbol") or "")


def tiles_for(reads: list, setup: str, *, caps: dict, latest_at: Optional[datetime] = None,
              ctx: Optional[dict] = None) -> list:
    """Every card of one setup: reads in a TILE_STATE (a `none` read is never carded), in the served order. `ctx`
    (2026-11-12) is passed to every tile_of (fold_of's context; None = only the read's own `stopped` folds)."""
    out = []
    for doc in reads:
        r = ((doc.get("setups") or {}) if isinstance(doc, dict) else {}).get(setup)
        if isinstance(r, dict) and r.get("state") in TILE_STATES and doc.get("symbol"):
            out.append(tile_of(doc, setup, caps=caps, latest_at=latest_at, ctx=ctx))
    out.sort(key=_order_key)
    return out


# ── the three screens ──────────────────────────────────────────────────────────────────────────────────────────────
def _pct_text(v) -> Optional[str]:
    return GT._pct(v)


def screen_row(r: dict) -> dict:
    from chart_maps import board as board_mod
    from . import screens as SC
    sym = str(r.get("symbol") or "").upper()
    return {"rank": r.get("rank"), "symbol": sym, "href": board_mod._href(sym),
            "price_text": GT._px(r.get("price")) if GT._f(r.get("price")) is not None else None,
            "pm_chg_text": _pct_text(r.get("pm_chg_pct")), "chg_text": _pct_text(r.get("chg_pct")),
            "perf_1m_text": _pct_text(r.get("perf_1m_pct")),
            "chg_from_open_text": _pct_text(r.get("chg_from_open_pct")),
            "cap_text": r.get("cap_text") or SC.CAP_UNKNOWN_TEXT,
            "avg_vol_text": SC.count(r.get("avg_vol_10d")), "px_vol_text": SC.money(r.get("px_vol")),
            "px_vol_1w_text": SC.money(r.get("px_vol_1w")), "vol_1w_text": SC.pct(r.get("vol_1w_pct")),
            "tier_text": r.get("tier_text") or TI.tier_text(r.get("tier")),
            "adr_text": adr_text(r.get("adr20_pct")),
            "small_cap_text": r.get("small_cap_text"),
            "pending_text": r.get("pending_text"),
            "criteria": [_crit(c) for c in r.get("criteria") or [] if isinstance(c, dict)]}


def screen_block(key: str, screens_doc: Optional[dict], latest: Optional[dict], session: date) -> dict:
    from . import screens as SC
    rows = (screens_doc or {}).get(key) if isinstance(screens_doc, dict) else None
    rows = [screen_row(r) for r in rows or [] if isinstance(r, dict)]
    this = isinstance(latest, dict) and latest.get("date") == session.isoformat()
    scr = (latest.get("screens") if this and isinstance(latest.get("screens"), dict) else None)
    if scr is None and isinstance(screens_doc, dict) and isinstance(screens_doc.get("counts"), dict):
        scr = screens_doc["counts"]
    if isinstance(scr, dict):
        nst = NOT_SCREENED_TEXT.format(not_screened=int(scr.get("not_screened_n") or 0),
                                       daily=LC.LUK_DAILY_MAX_NEW_PER_PASS,
                                       screened=int(scr.get("screened_n") or 0))
    else:
        nst = NOT_SCREENED_NONE_TEXT
    return {"key": key, "title": SC.title(key), "sorted_by_text": SCREEN_SORTED_BY[key],
            "heads": [{"key": k, "label": lab} for k, lab in SCREEN_HEADS[key]], "rows": rows,
            "not_screened_text": nst, "considerations_text": CONSIDERATIONS_TEXT, "honesty": SCREENS_HONESTY}


def _caps_from(screens_doc: Optional[dict]) -> dict:
    """{SYM: cap} from the session's screen rows (the read doc carries only the cap's text)."""
    out = {}
    for key in SCREEN_SUBS:
        for r in ((screens_doc or {}).get(key) or []) if isinstance(screens_doc, dict) else []:
            if isinstance(r, dict) and r.get("symbol") and GT._f(r.get("cap")) is not None:
                out[str(r["symbol"]).upper()] = GT._f(r.get("cap"))
    return out


# ── the sub ────────────────────────────────────────────────────────────────────────────────────────────────────────
def resolve_sub(sub: str, focus: str, *, tiles_by: dict, screens_doc: Optional[dict],
                short_tiles: Optional[list] = None) -> str:
    """A known sub → it. Empty with a `focus` symbol → the setup sub where that symbol's card has the best state, else
    (2026-12-22) the ↓ shorts sub when it has a short card, else the first screen listing it. Anything else →
    DEFAULT_SUB."""
    s = (sub or "").strip().lower() if isinstance(sub, str) else ""
    if s in SUB_KEYS:
        return s
    f = (focus or "").strip().upper() if isinstance(focus, str) else ""
    if not s and f:
        best = None
        for setup in SETUP_SUBS:
            for t in tiles_by.get(setup) or []:
                if t["symbol"] == f:
                    k = (_STATE_RANK.get(t.get("state"), len(TILE_STATES)), SETUP_SUBS.index(setup))
                    if best is None or k < best[0]:
                        best = (k, setup)
        if best:
            return best[1]
        if any(t.get("symbol") == f for t in short_tiles or []):
            return SHORT_SUB
        for key in SCREEN_SUBS:
            if any(isinstance(r, dict) and str(r.get("symbol") or "").upper() == f
                   for r in ((screens_doc or {}).get(key) or [])):
                return key
    return LC.DEFAULT_SUB


def sub_title(key: str) -> str:
    emoji, label = SUB_META[key]
    if key in SETUP_SUBS:
        from . import alerts as AL
        return f"{emoji} {label} — {AL.ENTRY_WORDS[key]}"
    if key in SCREEN_SUBS:
        from . import screens as SC
        return SC.title(key)
    if key == PLAYBOOK_SUB:
        from . import playbook as PB
        return PB.TITLE
    if key == SHORT_SUB:
        from . import short_cards as SCD
        return SCD.TITLE
    from . import ledger as LG
    return LG.title_text()


def _clip_focus(tiles: list, focus: str, limit: int) -> list:
    """The focused symbol's card first, then the served order, cut to `limit` (the focus is never cut)."""
    f = (focus or "").strip().upper() if isinstance(focus, str) else ""
    if f:
        head = [t for t in tiles if t["symbol"] == f]
        tiles = head + [t for t in tiles if t["symbol"] != f]
    return tiles[:max(1, int(limit))]


def fault_payload(sub: str = "") -> dict:
    """The board when building it raised: 200 with the fault note (the route never 500s)."""
    s = (sub or "").strip().lower() if isinstance(sub, str) else ""
    return {"tab": LC.LUK_TAB, "label": LC.LUK_TAB_LABEL, "title": TITLE, "honesty": honesty(),
            "variant": variant_block(), "session": None, "pass": None, "strip": None, "subs": [],
            "sub": s if s in SUB_KEYS else LC.DEFAULT_SUB, "counts": None, "counts_text": None,
            "counts_legend": counts_legend(), "tiles": [], "order_note": ORDER_NOTE, "screens": None,
            "playbook": None, "track_record": None, "focus": None, "fault": True, "fault_text": FAULT_TEXT,
            "day_read": None,                                                # + "day_read" 2026-11-15 (🌫️)
            "counts_scope": None, "watch": None,                             # 2026-12-25
            "scan": None, "ended": None}                                     # + "ended" 2026-11-12 [C4]


def build(sub: str = "", *, span: str = "", side: str = "", focus: str = "", limit: int = GC.TILE_LIMIT_DEFAULT,
          now: Optional[datetime] = None, store=None, owner: bool = False, gg5_store=None,
          limit_max: Optional[int] = None, pass_inputs: Optional[dict] = None) -> dict:
    """The served board (Mongo only). `sub` = one of LC.SUBS' keys (unknown → DEFAULT_SUB; empty + `focus` → the
    server picks); `span` = the 🏁 day picker (ignored elsewhere); `focus` = a symbol to put first; `owner` (`is True`
    only — the primary admin) is served the 🌫️ day read (2026-11-15, Ajay "yes", information only), anyone else reads
    None. `gg5_store` = 🚩 GG5's store, whose ONE state doc holds the day read (None → GS.default() on the live route
    only: a call that injects `store=` without `gg5_store` serves None and never reaches Mongo).
    2026-12-22 ↓ shorts (Ajay: "yes" — display only): `side` = the 🏁 side (long default | short; luk.ledger.served_block
    maps anything else to the default). The short cards are read from their OWN collection, built in their own names
    (`short_all` / `short_live`, never inside `all_by` / `tiles_by` / `ended_by`, which feed the long sub pick, the long
    counts and the 🔀 blinker) and served on the short sub by assignment AFTER the `out` dict.
    2026-12-24 (SPEC v2 mcp-ctx §2.7, the read-only MCP only): `limit_max` = the clamp of `limit` (None → GC.TILE_LIMIT_MAX,
    every byte as before); the MCP passes its full-list ceiling to page past 80 cards.
    `pass_inputs` (same day, the MCP only): a dict the build FILLS with the `pass` block's own inputs {latest, cron}
    so a later snapshot page re-asks `pass_stale` on them; None → nothing filled, every byte as before."""
    if gg5_store is not None:
        gg5 = gg5_store
    elif store is None:
        from chart_maps.gajjala import store as GS                   # lazy — the live route's GG5 store
        gg5 = GS.default()
    else:
        gg5 = None
    st = _store(store)
    now = GT._et(now or GT._clock())
    session, is_today, in_window = session_for(now)
    latest = _soft("latest pass", st.latest_pass)
    cron = _soft("latest cron pass", st.latest_cron_pass)
    lease = _soft("lease", st.lease_state, now, default={})              # 2026-11-11 🔄 scan now (Mongo read only)
    reads = [d for d in (_soft("reads", st.reads, session, default=[]) or []) if isinstance(d, dict)]
    screens_doc = _soft("screens", st.latest_screens, session)
    caps = _caps_from(screens_doc)
    latest_at = GT._at_utc(latest)                      # the raw stamp behind the served pass.at (GT.pass_stamp)
    from . import ledger as LG
    # 2026-11-12 🏁 ended cards fold: the 🏁's own answer per card (READ ONLY; fails closed → {} → nothing folds by it)
    trades = _soft("🏁 trades", LG.card_trades, st, session, default={}) or {}
    ctx = {"trades": trades, "now": now, "session": session, "is_today": is_today}
    all_by = {s: tiles_for(reads, s, caps=caps, latest_at=latest_at, ctx=ctx) for s in SETUP_SUBS}
    from . import short_cards as SCD                                  # 2026-12-22 ↓ shorts (own collection, own cards)
    short_raw = _soft("short reads", lambda: st.short_reads(session))              # None = the read raised
    short_reads = [d for d in short_raw or [] if isinstance(d, dict)]
    short_all = _soft("short cards", SCD.tiles_for, short_reads, caps=caps, latest_at=latest_at, ctx=ctx,
                      default=[]) or []
    sub_k = resolve_sub(sub, focus, tiles_by=all_by, screens_doc=screens_doc,
                        short_tiles=short_all)                                     # over ALL cards (ended included)
    lim = limit if isinstance(limit, int) and not isinstance(limit, bool) else GC.TILE_LIMIT_DEFAULT
    lim = max(1, min(lim, GC.TILE_LIMIT_MAX if limit_max is None else int(limit_max)))
    # 2026-11-11 ORDER_VARIANT A (cut first — the same cards as before the change; re-read cards first among them):
    # chosen by the main session as the set-preserving default after his "It still show HQ as the first ticker for
    # me"; re-read first, then the cut = HIS CALL, not built.
    # 2026-11-12 🏁 fold: the live list = live_tiles (THE split); the ended cards ride ONE served `ended` block. The cut
    # and the re-read partition below run on the live cards exactly as before (ORDER_VARIANT A unchanged).
    tiles_by = {s: live_tiles(t) for s, t in all_by.items()}
    ended_by = {s: [t for t in all_by[s] if t.get("ended") is True] for s in SETUP_SUBS}
    short_live = live_tiles(short_all)
    short_ended = [t for t in short_all if t.get("ended") is True]
    short_cut = _reread_first(_clip_focus(short_live, focus, lim), focus)
    shown = {s: _reread_first(_clip_focus(t, focus, lim), focus) for s, t in tiles_by.items()}
    screens_by = {k: screen_block(k, screens_doc, latest, session) for k in SCREEN_SUBS}
    from . import playbook as PB
    pb = _soft("playbook", PB.playbook)
    tr = _soft("track record", LG.served_block, st, session, now, span=span if isinstance(span, str) else "",
               side=side if isinstance(side, str) else "")
    pb_n = sum(len(s.get("items") or []) for s in (pb or {}).get("sections") or [])
    n_of = {**{s: len(shown[s]) for s in SETUP_SUBS}, **{k: len(screens_by[k]["rows"]) for k in SCREEN_SUBS},
            PLAYBOOK_SUB: pb_n, TRACK_SUB: int((tr or {}).get("n_rows") or 0), SHORT_SUB: len(short_cut)}
    subs = [{"key": k, "emoji": e, "label": lab, "n": n_of.get(k, 0), "title": _soft("sub title", sub_title, k,
                                                                                    default=f"{e} {lab}")}
            for k, e, lab in LC.SUBS]
    for s_ in subs:                                                         # 2026-11-12 🏁 fold: the chip's title
        k_end = len(short_ended if s_["key"] == SHORT_SUB else (ended_by.get(s_["key"]) or []))
        if k_end > 0:
            s_["title"] = f"{s_['title']}{ENDED_SUB_TAIL.format(n=k_end)}"
    counts, counts_text = counts_block(reads, latest, session)
    f = (focus or "").strip().upper() if isinstance(focus, str) else ""
    if isinstance(pass_inputs, dict):
        pass_inputs.update(latest=latest, cron=cron)
    out = {"tab": LC.LUK_TAB, "label": LC.LUK_TAB_LABEL, "title": TITLE, "honesty": honesty(),
           "variant": variant_block(), "session": session_block(now, session, is_today, in_window),
           "pass": pass_block(latest, cron, now, session, in_window), "strip": strip_block(latest, session),
           "subs": subs, "sub": sub_k, "counts": counts, "counts_text": counts_text,
           "counts_legend": counts_legend(),
           "counts_scope": counts_scope(LC.LUK_LEDGER_SIDES[0], SETUP_SUBS), "watch": board_watch(ctx),
           "tiles": shown[sub_k] if sub_k in SETUP_SUBS else [], "order_note": ORDER_NOTE,
           "screens": screens_by[sub_k] if sub_k in SCREEN_SUBS else None,
           "playbook": pb if sub_k == PLAYBOOK_SUB else None,
           "track_record": tr if sub_k == TRACK_SUB else None,
           "focus": f or None, "fault": False, "fault_text": None,
           "scan": _soft("scan line", scan_block, latest, lease, now, session, in_window, default=None),
           "ended": (ended_block(ended_by[sub_k], focus, lim, is_today=is_today, session=session)
                     if sub_k in SETUP_SUBS else None)}                       # 2026-11-12 🏁 fold
    if sub_k == SHORT_SUB:                                                  # 2026-12-22 ↓ shorts (display only)
        this = isinstance(latest, dict) and latest.get("date") == session.isoformat()
        shorts = latest.get("shorts") if this else None
        out["tiles"] = short_cut
        out["ended"] = SCD.ended_block(short_ended, focus, lim, is_today=is_today, session=session)
        out["counts"], out["counts_scope"] = SCD.counts_block(short_reads, shorts, session,
                                                              read_ok=short_raw is not None)
        out["watch"] = board_watch(ctx, note=WATCH_NOTE_SHORT_TEXT)
        out["counts_text"] = SCD.counts_text(short_all, shorts)
        out["counts_legend"] = SCD.legend()
        out["order_note"] = SCD.ORDER_NOTE
    # 🌫️ 2026-11-15 — the day read (information only): GG5's ONE state doc; the owner only; never a sort or a count
    out["day_read"] = (_soft("day read", _day_read, gg5, session, now, default=None)
                       if (owner is True and gg5 is not None) else None)
    return GT._plain(out)


def _day_read(gg5, session: date, now: datetime) -> Optional[dict]:
    """🌫️ 2026-11-15 — the served block from 🚩 GG5's ONE state doc (the gajjala tab's own rule, mirrored)."""
    from chart_maps.gajjala import day_read as DR                    # lazy — day_read imports the recorder's probe
    return DR.served_block(DR.load_doc(gg5), session, now)


__all__ = ["TITLE", "HONESTY_LIVE", "HONESTY_SHADOW", "PUSH_TEXT_LIVE", "PUSH_TEXT_SHADOW", "honesty", "push_text",
           "FAULT_TEXT", "PAYLOAD_KEYS", "TILE_STATES", "build", "fault_payload", "session_for",
           "tile_of", "tiles_for", "resolve_sub", "counts_block", "pass_block", "strip_block", "screen_block",
           "latency_text", "cost_text", "scan_block", "rescan_title", "PASS_TEXT_ON_DEMAND", "RESCAN_TITLE",
           "not_reread", "NOT_REREAD_TEXT", "REREAD_ORDER_TEXT", "STATE_ORDER_TEXT",
           "PASS_REREAD_TAIL", "COST_REREAD_TEXT", "COST_REREAD_LAST_TEXT", "COST_MISSED_TEXT", "PUSH_REREAD_TAIL",
           "NOT_RUNG_TEXT", "LIVE_LEVEL_STATES", "next_read_sec", "not_rung_text", "live_level",
           "CARD_CLOSE_EXIT_ON", "FOLD_KEYS", "ENDED_KEYS", "TRADE_STATES", "LIVE_FOLD_SESSION", "window_end",
           "window_closed_hhmm", "close_exit", "fold_of", "live_tiles", "ended_block", "WATCH_KEYS", "history_text",
           "served_state", "watch_of", "board_watch", "counts_scope"]
