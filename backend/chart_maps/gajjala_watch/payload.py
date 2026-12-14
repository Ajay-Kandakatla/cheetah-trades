"""👀 Gajjala's Watch — the owner's GET payload and every served word (spec §3.7, WP-A, 2026-11-15).

Ajay 2026-11-23, verbatim: "Can you remove 3 mins just add 15 mins instead.. So 1 min, 5 and 15 accross board" · "Add
vwap and supply demand too" (frames 1 / 5 / 15, the 📈 VWAP curve, the 📐 daily zones — display only, UNMEASURED).
Ajay 2026-11-15, verbatim: "When I add a ticker I need 1 min 3 min and 5 min charts... Not the SEPA and I need clear
distinction or may be a brighter and thicker 21 EMA and 9 EMA" · "I have a 27 inch monitor I wanna fit 3x3 tikers on
watch at any given time on this tashboard" · "Any chart I view make sure you are showing me from 4 AM for historical
behaviour and also the right side with gaps to see where it might go".

READS STORED DOCS ONLY — never a bar fetch, never a snapshot (the minute loop / the build child write the tile docs):
  * the list (`colls.owner_doc(strict=True)`, one find_one — unreadable → `error`, never an empty watch; its `symbols`
    AND its `added` times, 2026-11-19);
  * the tile docs of the listed names (ONE `find({_id: {$in: names}})`; an unlisted `only` name is never read);
  * the loop state doc (ONE find_one `_id = C.STATE_LATEST_ID`);
  * today's pushed claims (ONE `find({date: session, state: "cross_pushed"})`).
  * 🎯 (2026-11-17, spec ggwaplus): the Gajjala boards' reads of the served names — ONE projected find per read
    store (GG5, GG1) + the 🧪 board's own overlay call (`aplus_section`); display only, never a fetch.
  * 🔢 (2026-11-21, spec watchfloat): the float of the served names (`float_read.section`) — the 🏷️ tags chip of a
    carded name, else the 7-day `shares_cache` row (one engine read per name on the store's long-lived handle), else
    ONE projected `_id $in` find on the 🚩 pass's `gajjala_daily` memo; never a network call, never a new client.

Rows: HIS names NEWEST ADDED FIRST (the list doc's `added`, 2026-11-19 — Ajay, verbatim: "When I add a new ticket they
are gettinf added in to que but not active"; earlier "When ever I push something to watch it make it active by default and
also on top"); a name with no time follows in his list order; then the 🤖 rows in the STORED entry order (never
re-sorted). Every row serves `added_at` (ISO UTC or null); a pending row serves `late_text`. A doc with `frames` is `ok` (stale + the status sentence when
its last read was not `loaded`: the last good charts stay, C1.2); a doc without frames serves its status; no doc =
`pending`. The `held` chip of a frame is served only when it names that frame's latest drawn UP cross (C4.4). The rule
sentences (`info`) are served ONCE, never per chart (C4.6). Every word below is a constant; every number in a word is a
`{}` field filled from its constant at CALL time. UNMEASURED — a cross is information, not an entry.

🤖 auto section (2026-11-17, spec ggwauto §3.4, WP-B — Ajay, verbatim: "Can you add more stocks in to watch list basically I
need portentials from Gajjals's 1 min and regular and also Audited potentials with good volume to Watchlist on an
interval.. Remove as they are not progressing"): ONE more stored read — the auto doc (`auto.read_doc`, `_id =
C.AUTO_DOC_ID` in the list collection; a read fault → `auto.state "unreadable"` + his rows intact, never `error`, never
an empty board). Rows = HIS rows (newest added first, 2026-11-19), then the auto rows in the STORED entry order (the add
order — the server never re-sorts them at serve); a fold-duplicate of his name is his. An auto doc of another session serves no auto row.
`symbols` / `full` stay HIS list (the ➕ cap is his). Each row carries `auto` (None for his names); the board carries
`auto` (cap, count, the newest `C.AUTO_REMOVED_SHOWN` removals newest first with `text_full`, `removed_total`).
`auto` is imported LAZILY through sys.modules (`importlib`), so a missing / raising engine never breaks the board.

🏷️ (2026-11-18, spec wtags WP-A): the 🚩 card's own tags for a name carded on today's GG5 board — tags.section, stored
docs by symbol, _build's own clock. Every row carries `tags` (None = not carded on today's 🚩 board, or the read
faulted — never an invented tag). Imported lazily (`importlib`), any fault → {} (the board answers). Display only.

🔢 (2026-11-21, spec watchfloat — Ajay, verbatim: "can you add the current float value also to the tickers on the watch
list."): every row carries `float` — `float_read.section` with `_build`'s own session / now and the tags block above:
the carded name's 🏷️ chip (`read_from "pass"`), else the 7-day `shares_cache` row (`"cache"`, through
`sepa.volume_movers.shares_status(fetch off, coll=the store's handle)` — no new Mongo client), else the 🚩 pass's daily
memo (`"memo"`), else None (no float read on file — never invented). Each chip serves a `title` ("not realtime" + the
source + the read time). Imported lazily (`importlib`), any fault → every row None (the board answers). Display only,
UNMEASURED, not a signal.

✅ (2026-11-24, spec watchall rev 2 §3.5 — Ajay, verbatim: "Anytime stocks qualify all his rules should be auto added to
the Watch list so I can keep tracking them later"): ONE more stored read — the ✅ doc (`allrules.read_doc` +
`entries_in_window`, imported lazily through sys.modules). Its names are served LAST, one row per name: 👤 his > 🎯 / 🤖
today's seat > ✅ (a name that leaves 🤖 is served in ✅). A ✅ row's block sits under `row["auto"]` in the 🤖 shape with
`why` "rules"; the board carries `rules` {state, n, keep_sessions, text, not_seated_n} (absent while C.RULES_ON is False;
a read fault → `unreadable`, the other rows intact, never `error`). Display only — the list rings nothing. UNMEASURED.

⛔🩳🔒 (2026-11-24, spec sissr rev 2 §3.6 — Ajay, verbatim: "Then potentials to be alerts sooner - add them to watch list
and give them a time stamp of the day"): a ✅-doc entry of kind C.RULES_KINDS[2] rides the SAME read and the SAME
`row["auto"]` block (no new chip [C11]) with `why` "sissr", `tag` = its stamp's glyphs, `text` = C.SISSR_WHEN and
`title` = C.SISSR_WHEN_TITLE (sections.sissr_words — the STORED stamp, never `now`). The board's `rules` block counts ✅
rows in `n` and gains `sissr_n` / `sissr_not_eligible_n` [C5]. Display only. UNMEASURED.

🆕 (2026-11-30, SPEC loudmac REV 2 §3.4 — Ajay, verbatim: "I might be missing them focused on my list already"): the full
board (never the `only` poll) carries `newpot` — newpot.section (imported LAZILY, C.NEWPOT_MODULE): this session's 🧠 of
GC.ATTENTION_SETUPS that rang and are still a potential, or whose A+ broke within C.NEWPOT_APLUS_LINGER_MIN. Absent when
nothing qualifies, off today's session or the switch is off; a tracker fault → `state "unreadable"`; any other fault →
no key + one log. `info.newpot_text` = newpot.rules_line(). Display only. UNMEASURED.
"""
from __future__ import annotations

import importlib
import logging
import math
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC

from . import colls as CO
from . import constants as C
from . import pb_lines as PBL
from . import vprofile as VP
from . import vwap as VW

EMA_TAIL_KEYS = ("ema9", "ema21")                        # = build.ema_tail_keys / bars.EMA_TONES tones (👀 LIVE 2026-11-16)
log = logging.getLogger("chart_maps.gajjala_watch.payload")
ET = ZoneInfo("America/New_York")

# ── words (every number a {} field) ──────────────────────────────────────────────────────────────────────────────
TITLE_TEXT = "{label} — your tickers on {minutes}-minute bars from {open} ET"
OWNER_ONLY_TEXT = "{label} is private — shown to the account owner only."
ERROR_TEXT = "The watch could not be built: {why}"
LIST_UNREADABLE_WHY = "your ticker list could not be read — try again"          # never "Your watch is empty" (fix 2026-11-15)
HONESTY_TEXT = ("A {fast}-over-{slow} cross is information, not an entry. UNMEASURED: nothing has measured what follows a "
                "cross on these frames.")
LEGEND_TEXT = "{period} EMA"
ADD_LABEL = "Add"
ADD_PLACEHOLDER = "Ticker, e.g. OMH"
REMOVE_LABEL = "Remove"
EMPTY_TEXT = "Your watch is empty — add a ticker to see its {minutes}-minute charts"
FULL_TEXT = "Your watch holds {max} tickers — remove one to add another"   # 2026-11-18: the all-🎯 A+ refusal only
# 🔁 2026-11-18 — Ajay, verbatim: "For watch list when I add new ones remove the ones that are not active in the watch
# list"; asked what "not active" means, he picked "Oldest added" — "Remove the one you added longest ago, whatever it is
# doing." At the cap an add REPLACES the oldest name he added that is not 🎯 A+ (store.add → "replaced").
# 2026-11-19: was 'the oldest you added' — a ➕ again now puts a name FIRST, so 'oldest you added' would name the top tile
# (HIS CALL #2). The cap ORDER is unchanged (list order = the first add).
FULL_REPLACES_TEXT = "Your watch holds {max} — adding one replaces the one on your watch the longest (never a 🎯 A+)"
REPLACED_TEXT = "{sym} added — your watch was full, so {old} (on your watch the longest) made room"
REPLACED_PAST_APLUS_TEXT = ("{sym} added — your watch was full, so {old} (on your watch the longest that is not 🎯 A+) "
                            "made room")
# 2026-11-19 (Ajay, verbatim: "charts are not loading I amhaving to click on the chips again"): the in-window pending words
# carry NO time number (unmeasured) and no {sym} (a pin compares the constant unformatted).
PENDING_TEXT = {True: "⏳ reading now — this tile fills in by itself when the read lands",
                False: "⏳ reading {sym}'s last session"}
# 2026-11-19: a row still pending past the board's pending-poll cap — served on EVERY pending row as `late_text` (the FE
# prints it after `pending_wait_max_sec`); {sec} = GC.GG1M_CADENCE_SEC at call time.
PENDING_LATE_TEXT = {True: "⏳ still reading — not read yet; this tile checks again every {sec} s",
                     False: "⏳ still reading {sym}'s last session — this tile checks again every {sec} s"}
NO_PRINTS_TEXT = {True: "No prints yet today for {sym} — the chart starts at its first print",
                  False: "No prints for {sym} on {session}"}
NO_BARS_TEXT = "No minute bars for {sym} on {session} or the session before — check the ticker"
FAILED_TEXT = "The minute bars could not be read — the next minute tries again"
FAILED_STALE_TEXT = "⚠️ the {hhmm} read failed — showing the {as_of} bars"
OVER_BUDGET_TEXT = "Not read this minute (time budget) — the next minute tries again"
OVER_BUDGET_STALE_TEXT = "⚠️ not read this minute (time budget) — showing the {as_of} bars"
PASS_TEXT = "🕐 minute read {at_et} ET · {n_read} of {n_names} tickers read"
PASS_BARE_TEXT = "🕐 minute read {at_et} ET"
PASS_REASON_TEXT = "{text} · {reason}"
RANG_TEXT = "🔔 {frame} {fast}/{slow} cross rang {at_et} ET"
HELD_TEXT = {
    "off": "🔕 not sent — the watch push is off",
    "missed_fetch": "🔕 not sent — the minute read failed at the cross (never sent late)",
    "suppressed_closed": "🔕 held — market closed",
    "suppressed_premarket": "🔕 held — pre-market",
    "suppressed_first15": "🔕 held — first {first} minutes",
    "suppressed_window": "🔕 held — after the extended close",
    "under_floor": "🔕 held — under GG's {floor:,} session-volume floor",
    "not_uptrend": "🔕 held — not a K5 uptrend",
    "no_store": "🔕 not sent — the alert store was down",
    "no_target": "🔕 no device to ring",
    "failed": "🔕 the send failed",
    "suppressed_auto": "🔕 held — an auto-added name does not ring (your names do)",    # 🤖 2026-11-17 (C.AUTO_HELD_REASON)
}
STORE_TEXT = {
    "added": "👀 {sym} added to your watch",
    "already": "{sym} is already on your watch",
    "full": FULL_TEXT,
    "replaced": REPLACED_TEXT,                                                      # 🔁 2026-11-18 (store.add at the cap)
    "bad_symbol": "Not a ticker — letters only, like OMH or BRK.B",
    "error": "The watch list could not be saved — try again",
    "removed": "{sym} removed from your watch",
    "absent": "{sym} is not on your watch",
    "dismissed": "🤖 {sym} removed — not added again today",                         # 🤖 2026-11-17 (auto.dismiss)
    "moved": "⬆ {sym} is first in your names",                                        # ⬆ 2026-11-29 (store.move_top) — MINE
}
STORE_NO_SYMBOL = "That ticker"

# 🤖 auto section words (2026-11-17, spec ggwauto §3.4) — every number a {} field filled from its constant at call time.
AUTO_TITLE_TEXT = "🤖 {n} of {cap} auto from the Gajjala boards"
AUTO_HINT_TEXT = ("Added once a minute in the pass window: every name that came into a 🧠 potential on the {boards} "
                  "boards at any time today with today's volume at or over {floor:,} shares (GG's K11 floor — the scan "
                  "row, else the pass's own stored number), up to {cap}. A current potential goes first; today's earlier "
                  "ones follow newest first, into free seats only, and one that already read ↩️ back under or ✖️ stop "
                  "printed is not added. A name stays all session; it leaves when every board reads ↩️ back under or ✖️ "
                  "stop printed, or on your ×; ⏸ waiting above its trigger stays. At {cap} the oldest name whose "
                  "potential lapsed makes room for a current potential. The {gga} tag means the {gga} board shows this "
                  "{gg5} potential (it borrows them). A name that becomes {aplus} on any of these boards today takes a seat "
                  "at once, ahead of the potentials — at {cap} it displaces the oldest name whose potential lapsed, "
                  "then the oldest-added potential, never another A+ or your own name — and stays all session; ↩️ "
                  "back under or ✖️ stop printed never remove it (the {aplus} chip says so). Your own names are never "
                  "touched. {push_word} × removes a name until tomorrow. UNMEASURED.")
# 2026-11-17 12:55 accumulate; order words = Amendment A; the 🎯 A+ sentence = spec ggwaplus2 WP-1 (17:20 ET)
AUTO_EMPTY_TEXT = "No 🧠 potential with volume at or over {floor:,} on the boards right now"
AUTO_PUSH_WORDS = {"off": "Auto names do not ring the {push_frames} cross.",           # by auto.push_mode()
                   "live": "Auto names ring the {push_frames} cross like yours."}
AUTO_ROW_TEXT = "{tag} auto · {sources} · {setup} · {kind}"
AUTO_VOL_TEXT = {"scan": "vol {vol}", "tracker": "vol {vol} (pass number)"}          # [C2] by the entry's volume_source
AUTO_ADDED_TEXT = "added {at_et} ET"
AUTO_LEAVING_TEXT = "potential lapsed {since_et} ET — first out when a new one comes in"   # only while dropped_since is set (12:55)
AUTO_REMOVED_TEXT = "{symbol} · {at_et} ET · {text}"                                # → each removal's `text_full`
AUTO_DROPPED_TEXT = "no longer a 🧠 potential on any Gajjala board for {grace_min} min — {word}"   # OLD docs only (12:55)
AUTO_MADE_ROOM_TEXT = "made room for {new} — potential lapsed {since_et} ET"       # auto.step "made_room" (12:55)
AUTO_ON_LIST_TEXT = "➕ now on your list"
AUTO_DISMISSED_TEXT = "× removed by you — not added again today"
AUTO_REMOVE_TITLE = "Remove {sym} (auto — not added again today)"
AUTO_UNREADABLE_TEXT = "🤖 the auto list could not be read — showing your names only"
AUTO_REMOVED_TITLE = "🤖 removed today · {n}"                                         # n = removed_total (every event)
AUTO_NO_WORD = "—"
AUTO_STATES = ("ok", "unreadable")
# 🎯 A+ seats (2026-11-17 ~17:20 ET, spec ggwaplus2 WP-1 — Ajay: "Push new Apluses immediately in to watch list and an
# alert for me please Missed AKAN and GP"). Two clocks, both named: the A+ clock and the seat clock (HIS CALL #20).
AUTO_APLUS_ADDED_TEXT = "{tag} A+ {at_et} ET ({source} {setup}) · seated {added_et} ET"
AUTO_APLUS_ADDED_NO_TIME_TEXT = "{tag} A+ ({source} {setup}) · seated {added_et} ET"
AUTO_APLUS_KEPT_TEXT = "{tag} A+ {at_et} ET ({source} {setup}) · seated {added_et} ET as a potential"
AUTO_APLUS_KEPT_NO_TIME_TEXT = "{tag} A+ ({source} {setup}) · seated {added_et} ET as a potential"
AUTO_MADE_ROOM_APLUS_TEXT = "made room for the A+ {new}"                            # auto.step "made_room_aplus"
AUTO_MADE_ROOM_APLUS_LAPSED_TEXT = "made room for the A+ {new} — potential lapsed {since_et} ET"
AUTO_APLUS_SKIPPED_TEXT = "{tag} A+ not seated — every seat holds an A+ or your own name: {names}"
AUTO_APLUS_REMOVE_TITLE = "Remove {sym} (auto A+ — not added again today)"
AUTO_WHY_WORDS = {"aplus": C.AUTO_APLUS_WHY, "potential": "potential"}               # the served `why` values
AUTO_MODULE = "chart_maps.gajjala_watch.auto"
TAGS_MODULE = "chart_maps.gajjala_watch.tags"                                         # 🏷️ 2026-11-18 (spec wtags)
BROKER_MODULE = "chart_maps.gajjala_watch.broker"                                     # 🚫 2026-11-19 (spec watchfid)
FLOAT_MODULE = "chart_maps.gajjala_watch.float_read"                                  # 🔢 2026-11-21 (spec watchfloat)
SECTIONS_MODULE = "chart_maps.gajjala_watch.sections"                                 # 🗂 2026-11-22 (spec watch_org)
# ✅ all rules met (2026-11-24, spec watchall rev 2 §3.5 — Ajay, verbatim: "Anytime stocks qualify all his rules should be
# auto added to the Watch list so I can keep tracking them later"). Every word MINE (HIS CALL #11); every number a {} field.
RUNSEAT_MODULE = C.RUNSEAT_MODULE                                                      # 📅 2026-11-26 — imported LAZILY
RULES_MODULE = "chart_maps.gajjala_watch.allrules"                                    # imported LAZILY (sys.modules)
RULES_ROW_TEXT = "{tag} all rules · {sources} · {setup}"
RULES_ADDED_TEXT = "first met {first} · last met {last}"
RULES_REMOVE_TITLE = "Remove {sym} (✅ all rules — not added again this session)"
RULES_UNREADABLE_TEXT = "✅ the all-rules list could not be read — showing the rest"
RULES_STATES = ("ok", "unreadable", "off")
RULES_WHY = "rules"                                   # the ✅ row's `auto.why` (== C.SECTION_KEYS[3]; the FE reads it)
SISSR_WHY = C.SISSR_KEY                               # ⛔🩳🔒 2026-11-24 — the "sissr" row's `auto.why` (== C.SECTION_KEYS[4])
SISSR_REMOVE_TITLE = "Remove {sym} (⛔🩳🔒 potential — not added again this session)"   # MINE — HIS CALL #9

# 📈📐 2026-11-23 (spec vwapzones rev 2 §3.4 — Ajay: "Can you remove 3 mins just add 15 mins instead.. So 1 min, 5 and 15
# accross board" · "Add vwap and supply demand too"): a frame missing from a stored doc (an old 1m/3m/5m doc has no 15m)
# or with no closed bar yet serves WORDS, never a blank box. The VWAP words are vwap.legend_label() / vwap.rules_line();
# the zones words live in the levels module (C.LEVELS_MODULE, imported lazily) — neither is retyped here.
FRAME_PENDING_TEXT = {True: "⏳ {frame} chart: reading now — it fills in by itself",
                      False: "⏳ {frame} chart: not built yet — it fills at the next read ({open} ET on the next session)"}
FRAME_NO_BARS_TEXT = "No closed {frame} bar yet today — the first one appears when its {minutes} minutes close"
LEVELS_KEYS = ("state", "text", "title", "as_of")                               # the row's served `levels` block
# 🎯 2026-12-02 (spec ggentry rev 2 §3.5 — Ajay, verbatim: "Show me GG based entry atleast So I stay away"): GG's own
# stored trigger / stop on the Watch chart + one served row block. Display only, UNMEASURED; no alert, order or sort.
GG_ENTRY_MODULE = "chart_maps.gajjala_watch.gg_entry"   # 🎯 2026-12-02 — imported LAZILY (sys.modules), display only
GG_ENTRY_KEY = "gg_entry"                                # == gg_entry.ROW_KEY (the seam test pins it)
# 🌙 2026-12-06 (spec overnight_fix rev 2 §3.3 — Ajay, verbatim: "I am talking about Gajjala's watch list" · "fix
# those bugs.."): the overnight strip — chips, the tinted band and the board stamp, served at GET time only; display only.
NIGHT_MODULE = "chart_maps.gajjala_watch.night"        # 🌙 2026-12-06 — imported LAZILY (sys.modules) by payload / api

ROW_STATES = ("ok", "pending", "no_prints", "no_bars", "failed", "over_budget")
DOC_STATUSES = ("loaded", "no_prints", "no_bars", "failed", "over_budget")      # build.status_of (WP-B)
PUSHED_STATE = "cross_pushed"                                                    # = alerts.FADE_CROSS_STATES[1] (test pins)
HELD_PUSHED = "pushed"


# ── words filled at call time ────────────────────────────────────────────────────────────────────────────────────
def _frame_minutes() -> list:
    import pandas as pd
    return [int(pd.Timedelta(rule).total_seconds() // 60) for _tf, rule in C.FRAMES]


def _minutes_words() -> str:
    """"1-, 5- and 15" from C.FRAMES (the rules' minutes), never typed."""
    mins = [str(m) for m in _frame_minutes()]
    return (", ".join(m + "-" for m in mins[:-1]) + " and " + mins[-1]) if len(mins) > 1 else "".join(mins)


def title() -> str:
    return TITLE_TEXT.format(label=C.TAB_LABEL, minutes=_minutes_words(), open=GC.PASS_OPEN_ET)


def empty_text() -> str:
    return EMPTY_TEXT.format(minutes=_minutes_words())


def owner_only_payload() -> dict:
    return {"state": "owner_only", "reason": OWNER_ONLY_TEXT.format(label=C.TAB_LABEL), "title": title()}


def error_payload(why: str) -> dict:
    return {"state": "error", "reason": ERROR_TEXT.format(why=why), "title": title()}


# ➕/➖ Watch on every card (Ajay 2026-11-15: "can you add an add to watch list button on all the stocks to move them and
# also remove button from watch list too."). The served button words; the FE composes none.
CARD_ADD_LABEL = "➕ Watch"
CARD_REMOVE_LABEL = "➖ Watch"
CARD_ADD_TITLE = "Add {sym} to 👀 Gajjala's Watch"
CARD_REMOVE_TITLE = "Remove {sym} from 👀 Gajjala's Watch"


def list_payload(symbols: list) -> dict:
    """The owner's names for the card buttons — {state, symbols, max, full, full_text, labels}. Never a chart."""
    syms = [s for s in symbols if isinstance(s, str)]
    return {"state": "ok", "symbols": syms, "max": C.MAX_SYMBOLS, "full": len(syms) >= C.MAX_SYMBOLS,
            "full_text": full_hint(),                    # 🔁 2026-11-18: ➕ at the cap replaces — never disabled
            "labels": {"add": CARD_ADD_LABEL, "remove": CARD_REMOVE_LABEL,
                       "add_title": CARD_ADD_TITLE, "remove_title": CARD_REMOVE_TITLE}}


def full_text() -> str:
    """The all-🎯 A+ refusal (store.add "full") — every name on his list is A+, so nothing can make room."""
    return FULL_TEXT.format(max=C.MAX_SYMBOLS)


def full_hint() -> str:
    """🔁 2026-11-18: the served `full_text` while ➕ still works at the cap (it replaces the oldest he added)."""
    return FULL_REPLACES_TEXT.format(max=C.MAX_SYMBOLS)


def honesty() -> str:
    return HONESTY_TEXT.format(fast=GC.EMA_FAST, slow=GC.EMA_SLOW)


def held_text(reason) -> Optional[str]:
    # Ajay 2026-11-24 "ok remove EMA entry alerts…": with the watch push off "(your names do)" is false — an
    # auto-added name's chip reads the "off" words (display only; auto.py / loop.py still hold it as suppressed_auto).
    if reason == C.AUTO_HELD_REASON and push_mode() == C.PUSH_MODES[0]:
        return held_text(C.PUSH_MODES[0])
    t = HELD_TEXT.get(reason) if isinstance(reason, str) else None
    return t.format(first=GC.NO_TRADE_AFTER_OPEN_MIN, floor=int(GC.K11_MIN_SESSION_VOLUME)) if t else None


def store_text(state: str, symbol: Optional[str], *, old: Optional[str] = None, past_aplus: bool = False) -> str:
    """The served answer sentence. `old` / `past_aplus` fill the 🔁 "replaced" words (2026-11-18): `past_aplus` = an
    older 🎯 A+ name was kept and the next oldest made room."""
    t = STORE_TEXT.get(state, STORE_TEXT["error"])
    if state == "replaced" and past_aplus:
        t = REPLACED_PAST_APLUS_TEXT
    return t.format(sym=symbol or STORE_NO_SYMBOL, max=C.MAX_SYMBOLS, old=old or STORE_NO_SYMBOL)


def push_mode() -> str:
    m = C.PUSH_MODE
    return m if isinstance(m, str) and m in C.PUSH_MODES else C.PUSH_MODES[0]


def _vwap_on() -> bool:
    return bool(C.VWAP_ON) and VW.sessions() is not None


def _levels_legend() -> list:
    """📐 2026-11-23: the levels module's legend entries (lazy through sys.modules); a fault / junk → []."""
    if not C.ZONES_ON:
        return []
    try:
        got = importlib.import_module(C.LEVELS_MODULE).legend()
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: zones legend unavailable: %s", type(exc).__name__)
        return []
    return [e for e in (got if isinstance(got, (list, tuple)) else [])
            if isinstance(e, dict) and isinstance(e.get("tone"), str) and isinstance(e.get("label"), str)]


def legend() -> list:
    """The two EMA entries (byte-identical since 11-15), then 📈 VWAP {tone, label, title} when it is on, then the 📐
    daily-zone entries of the levels module when C.ZONES_ON (2026-11-23)."""
    from chart_maps.gajjala import bars as B
    out = [{"tone": tone, "label": LEGEND_TEXT.format(period=period)} for tone, _l, period in B.EMA_TONES]
    if _vwap_on():
        out.append({"tone": C.VWAP_TONE, "label": VW.legend_label(), "title": VW.rules_line()})
    return out + _levels_legend()


def _lazy_call(module: str, fn: str) -> Optional[str]:
    """WP-B's sentence (`build.uptrend_rule` / `cross_alerts.rules_line`), imported lazily through sys.modules; any
    failure → None (the board still answers)."""
    try:
        out = getattr(importlib.import_module(module), fn)()
        return out if isinstance(out, str) else None
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: %s.%s unavailable: %s", module, fn, exc)
        return None


def _tags_section(names: list, session, is_today: bool) -> dict:
    """🏷️ 2026-11-18 — {SYM: tags block} from `tags.section` (imported lazily through sys.modules, the auto / build
    pattern) with `_build`'s own session / is_today (ONE clock, spec wtags C5); any failure → {} (every row serves null,
    the board still answers)."""
    try:
        out = importlib.import_module(TAGS_MODULE).section(names, session, is_today)
        return out if isinstance(out, dict) else {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: tags section unavailable: %s", type(exc).__name__)
        return {}


def _float_section(names: list, session, now: datetime, tags_by: dict) -> dict:
    """🔢 2026-11-21 (spec watchfloat) — {SYM: float block} from `float_read.section` (imported lazily through
    sys.modules, the tags pattern) with `_build`'s own session / now and the tags block; a non-dict or any failure → {}
    (every row serves None, the board still answers)."""
    try:
        out = importlib.import_module(FLOAT_MODULE).section(names, session, now, tags_by)
        return out if isinstance(out, dict) else {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: float section unavailable: %s", type(exc).__name__)
        return {}


def _broker_section(out, state_doc, siso) -> None:
    """🚫 2026-11-19 (spec watchfid) — `broker.apply` (imported lazily through sys.modules): every row's `broker_text`, the
    board's `broker` block, the 🤖 hint's sentence. Any failure → every row None, `broker` None (the board answers)."""
    try:
        importlib.import_module(BROKER_MODULE).apply(out, state_doc=state_doc, siso=siso)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: broker section unavailable: %s", type(exc).__name__)
        for r in out.get("rows") or []:
            if isinstance(r, dict):
                r["broker_text"] = None
        out["broker"] = None


def _night_section(rows: list, db, now: datetime, siso: str, in_window: bool) -> dict:
    """🌙 2026-12-06 (spec overnight_fix §3.3) — `night.apply` (imported lazily through sys.modules, the broker pattern):
    {} | {"night", "night_text"} | {"night_opens_sec"}. Any failure or a non-dict answer → {} and ONE log line (the
    board answers); `apply` builds everything first and assigns last, so a raise leaves every row as served."""
    try:
        out = importlib.import_module(NIGHT_MODULE).apply(rows, db, now, siso, in_window)
        if not isinstance(out, dict):
            raise TypeError("not an answer")
        return out
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: night section unavailable: %s", type(exc).__name__)
        return {}


def _sections(rows: list, raw: dict, added: dict, session, rules: Optional[dict] = None) -> tuple:
    """🗂 2026-11-22 (spec watch_org §3.3) — `sections.apply` (imported lazily through sys.modules, the tags pattern):
    (rows in section order with `org`, `sections`). Any failure → (the rows unchanged, every `org` None; None) and ONE
    log line — the board answers. ✅ 2026-11-24: `rules` (rules_section's raw) is passed ONLY when given."""
    try:
        sess = session if isinstance(session, date) else date.fromisoformat(str(session)[:10])
        kw = {"rules": rules} if rules is not None else {}
        out = importlib.import_module(SECTIONS_MODULE).apply(
            rows, entries=raw.get("entries") or {}, removed=raw.get("removed") or [], his_added=added, session=sess,
            **kw)
        new_rows, sections = out
        if not isinstance(new_rows, list) or len(new_rows) != len(rows):
            raise ValueError("rows changed")
        return new_rows, sections
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: sections unavailable: %s", type(exc).__name__)
        for r in rows:
            r["org"] = None
        return rows, None


def info() -> dict:
    return {"honesty": honesty(),
            "push_text": _lazy_call("chart_maps.gajjala_watch.cross_alerts", "rules_line"),
            "uptrend_rule": _lazy_call("chart_maps.gajjala_watch.build", "uptrend_rule"),
            "push_mode": push_mode(), "push_frames": list(C.PUSH_FRAMES),
            "auto_text": _lazy_call(AUTO_MODULE, "rules_line"),                 # 🤖 2026-11-17 — served once
            "vwap_text": VW.rules_line() or None,                               # 📈 2026-11-23 — served once
            "zones_text": (_lazy_call(C.LEVELS_MODULE, "rules_line") or None) if C.ZONES_ON else None,   # 📐
            "vprofile_text": VP.rules_line() if VP.VPROFILE_ON else None,                                   # 📊 2026-11-29
            "newpot_text": _lazy_call(C.NEWPOT_MODULE, "rules_line") if C.NEWPOT_ON else None,             # 🆕 2026-11-30
            "eod_text": _lazy_call(C.EOD_MODULE, "rules_line") if C.EOD_ON else None}                       # 🌆 2026-11-30


# ── clocks ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _now(now: Optional[datetime]) -> datetime:
    if now is None:
        return datetime.now(ET)
    return now.replace(tzinfo=ET) if now.tzinfo is None else now.astimezone(ET)


def _to_et(v) -> Optional[datetime]:
    """A stored stamp (datetime — naive = UTC, the Mongo read-back — or an ISO string) in ET; else None."""
    try:
        if isinstance(v, str) and v:
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if isinstance(v, datetime):
            return (v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v).astimezone(ET)
    except Exception:                                          # noqa: BLE001
        return None
    return None


def _clock(v, now: datetime) -> Optional[str]:
    """"HH:MM" for a stamp of today (ET), "YYYY-MM-DD HH:MM" for an older one, None when unreadable."""
    et = _to_et(v)
    if et is None:
        return None
    return et.strftime("%H:%M") if et.date() == now.date() else et.strftime("%Y-%m-%d %H:%M")


def _vp_stamp(doc) -> tuple:
    """📊 2026-12-01 (spec vpbtn §3.5, C4a) — (stamp, refreshed): the doc's VP.AT_KEY when readable, NEWER than its
    `loaded_at`, AND the stored block is still the tapped one (doc[VP.TILE_KEY].to_et == doc[VP.TO_KEY]) → (it, True);
    else (loaded_at, False) — byte-identical to the 11-29 board. Stamps compared through `_to_et`. Never raises."""
    d = doc if isinstance(doc, dict) else {}
    base = d.get("loaded_at")
    try:
        tap, loaded = _to_et(d.get(VP.AT_KEY)), _to_et(base)
        blk, to = d.get(VP.TILE_KEY), d.get(VP.TO_KEY)
        if (tap is not None and loaded is not None and tap > loaded and isinstance(blk, dict)
                and isinstance(to, str) and blk.get("to_et") == to):
            return d.get(VP.AT_KEY), True
    except Exception:                                          # noqa: BLE001
        pass
    return base, False


def next_window_sec(now: datetime, in_window: bool) -> Optional[int]:
    """[C2.7] Out of window: seconds to the next pass open (GC.PASS_OPEN_ET) on a market day — today's when it is a
    market day still before the open, else `reaction.next_market_day`'s. In window: None."""
    if in_window:
        return None
    from catalysts.medical import reaction as RX
    open_t = dtime.fromisoformat(GC.PASS_OPEN_ET)
    today = now.date()
    day = today if (RX.is_market_day(today) and now.time() < open_t) else RX.next_market_day(today)
    return max(0, int((datetime.combine(day, open_t, tzinfo=ET) - now).total_seconds()))


def pass_block(doc, now: datetime, in_window: bool) -> Optional[dict]:
    if not isinstance(doc, dict):
        return None
    at = _to_et(doc.get("at"))
    at_et = _clock(doc.get("at"), now)
    if at is None or at_et is None:
        return None
    n_read, n_names = doc.get("n_read"), doc.get("n_names")
    if isinstance(n_read, int) and isinstance(n_names, int) and not isinstance(n_read, bool):
        text = PASS_TEXT.format(at_et=at_et, n_read=n_read, n_names=n_names)
    else:
        text = PASS_BARE_TEXT.format(at_et=at_et)
    reason = doc.get("reason")
    if isinstance(reason, str) and reason.strip() and reason.strip() != "ok":
        text = PASS_REASON_TEXT.format(text=text, reason=reason.strip())
    stale = bool(in_window and (now - at) > timedelta(seconds=GC.GG1M_STALE_AFTER_SEC))
    return {"at_et": at_et, "text": text, "stale": stale}


# ── rows ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _latest_up_t(blk) -> Optional[str]:
    """The stamp of the frame's latest drawn UP cross (the stored `ema_cross.crosses` — the diamonds on the chart)."""
    from chart_maps.gajjala import ema_cross as EX
    xs = blk.get("crosses") if isinstance(blk, dict) else None
    ups = [x for x in (xs if isinstance(xs, list) else []) if isinstance(x, dict) and x.get("dir") == EX.UP]
    t = ups[-1].get("t") if ups else None
    return t if isinstance(t, str) and t else None


def _held(blk, h) -> Optional[dict]:
    if not isinstance(h, dict):
        return None
    reason, bar_t = h.get("reason"), h.get("bar_t")
    if reason == HELD_PUSHED or not isinstance(bar_t, str) or bar_t != _latest_up_t(blk):
        return None
    text = held_text(reason)
    return {"text": text} if text else None


def _list(v) -> list:
    return list(v) if isinstance(v, (list, tuple)) else []


def _frame_words(tf: str) -> str:
    return C.FRAME_WORDS.get(tf, tf)


def _rule_minutes(tf: str) -> int:
    import pandas as pd
    return int(pd.Timedelta(dict(C.FRAMES)[tf]).total_seconds() // 60)


def vwap_curve(t: dict, n_bars: int) -> list:
    """📈 2026-11-23: [{"tone": C.VWAP_TONE, "label": C.VWAP_LABEL, "values": […]}] from the stored `vwap` of the frame
    (cleaned — a stored NaN is served as None) when VWAP is on and the values line up with the bars; else []."""
    if not _vwap_on():
        return []
    vals = VW.curve_values(t, n_bars)
    return [{"tone": C.VWAP_TONE, "label": C.VWAP_LABEL, "values": vals}] if isinstance(vals, list) else []


def frame_pending(sym: str, tf: str, in_window) -> dict:
    """📐📈 2026-11-23: a frame of C.FRAMES the stored doc does not hold yet (an old 1m/3m/5m doc has no 15m) — the
    served words in place of a blank box; every chart key present and empty."""
    return {"tf": tf, "label": _frame_words(tf),
            "tile": {"symbol": sym, "href": "", "bars": [], "curves": [], "markers": [], "lines": [], "bands": [],
                     "stats": [], "why": "", "vol_avg": None},
            "axis": None, "ema_cross": None, "uptrend": None, "held": None, "ema_blink": None, "ema_tail": None,
            "empty_text": FRAME_PENDING_TEXT[bool(in_window)].format(frame=_frame_words(tf), open=GC.PASS_OPEN_ET)}


def frame_block(sym: str, tf: str, t: dict, held_doc) -> dict:
    blk = t.get("ema_cross") if isinstance(t.get("ema_cross"), dict) else None
    if blk is not None:
        blk = {k: v for k, v in blk.items() if not str(k).startswith("_")}       # `_marks` never served
    up = t.get("uptrend") if isinstance(t.get("uptrend"), dict) else {}
    bars = _list(t.get("bars"))
    out = {"tf": tf, "label": t.get("label") or C.FRAME_WORDS.get(tf, tf),
           "tile": {"symbol": sym, "href": "", "bars": bars, "curves": _list(t.get("curves")) + vwap_curve(t, len(bars)),
                    "markers": _list(t.get("markers")), "lines": [], "bands": [], "stats": [], "why": "",
                    "vol_avg": t.get("vol_avg") if isinstance(t.get("vol_avg"), dict) else None},
           "axis": t.get("axis") if isinstance(t.get("axis"), dict) else None,
           "ema_cross": blk,
           "uptrend": {"ok": up.get("ok"), "short": up.get("short")},
           "held": _held(blk, (held_doc or {}).get(tf) if isinstance(held_doc, dict) else None),
           "ema_blink": _ema_blink(tf, t),
           "ema_tail": _ema_tail(t)}
    out.update(_run_bases(tf, t))
    if not bars:                                                # 2026-11-23: words, never a blank box
        out["empty_text"] = FRAME_NO_BARS_TEXT.format(frame=_frame_words(tf), minutes=_rule_minutes(tf))
    return out


def _ema_tail(t: dict) -> Optional[dict]:
    """👀 LIVE (2026-11-16): the stored UNROUNDED 9 / 21 EMA tail (build.ema_tail_keys) as a FRAME sibling — never inside
    `tile`. Served only when both values are finite floats; anything else → None (an old doc lacks it until the next
    minute read rewrites it)."""
    raw = t.get("ema_tail")
    if not isinstance(raw, dict):
        return None
    out = {}
    for key in EMA_TAIL_KEYS:
        v = raw.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            return None
        out[key] = float(v)
    return out


def _ema_blink(tf: str, t: dict) -> Optional[dict]:
    """🔀 2026-11-15 (SPEC blinker §3.5): the frame's 9/21 blinker block, read by THE engine (chart_maps.ema_blink →
    ema_cross.blink_read) off this frame's STORED curves + bars — no fetch (the module docstring holds). A frame
    sibling of `ema_cross`, never inside `tile`. Missing / ragged curves → None; any failure → None (the row stays ok)."""
    try:
        from chart_maps import ema_blink as EB
        return EB.block_from_curves(t.get("curves"), t.get("bars"), tf=tf)
    except Exception as exc:                                   # noqa: BLE001
        log.debug("gajjala_watch: ema_blink %s unavailable: %s", tf, exc)
        return None


def _run_bases(tf: str, t: dict) -> dict:
    """📶 2026-11-15 (spec ggbase WP-E): the stored base-count line (`run_bases`, build.run_bases_keys → the ONE engine's
    `card_block`) and its marks (`ellipses`) of the counting frame (GC.RUN_BASE_FRAME) passed through as stored — each
    key only when present and usable; any other frame → {} (a stray key on the 1-/3-min frame is never served)."""
    if tf != GC.RUN_BASE_FRAME:
        return {}
    out: dict = {}
    rb = t.get("run_bases")
    if isinstance(rb, dict) and isinstance(rb.get("text"), str) and rb["text"].strip():
        out["run_bases"] = rb
    marks = [e for e in _list(t.get("ellipses")) if isinstance(e, dict)]
    if marks:
        out["ellipses"] = marks
    return out


def status_text(status, sym: str, *, has_frames: bool, doc: dict, session: str, is_today: bool,
                now: datetime) -> Optional[str]:
    as_of = _clock(doc.get("loaded_at"), now) or "last"
    if status == "no_prints":
        return NO_PRINTS_TEXT[bool(is_today)].format(sym=sym, session=session)
    if status == "no_bars":
        return NO_BARS_TEXT.format(sym=sym, session=session)
    if status == "over_budget":
        return OVER_BUDGET_STALE_TEXT.format(as_of=as_of) if has_frames else OVER_BUDGET_TEXT
    if has_frames:
        return FAILED_STALE_TEXT.format(hhmm=_clock(doc.get("at"), now) or "last", as_of=as_of)
    return FAILED_TEXT


def _rang(claims: list, now: datetime) -> list:
    out = []
    for c in sorted(claims, key=lambda c: str(c.get("at") or "")):
        tf = c.get("frame")
        at_et = _clock(c.get("at"), now)
        words = C.FRAME_WORDS.get(tf, tf if isinstance(tf, str) else "")
        out.append({"frame": tf, "at_et": at_et,
                    "text": RANG_TEXT.format(frame=words, fast=GC.EMA_FAST, slow=GC.EMA_SLOW, at_et=at_et or "—")})
    return out


def late_text(sym: str, in_window) -> str:
    """2026-11-19 — a pending row's "still reading" words (PENDING_LATE_TEXT, {sec} = GC.GG1M_CADENCE_SEC)."""
    return PENDING_LATE_TEXT[bool(in_window)].format(sym=sym, sec=GC.GG1M_CADENCE_SEC)


def row(sym: str, doc, *, session: str, is_today: bool, in_window: bool, now: datetime, claims: list) -> dict:
    out = {"symbol": sym, "state": "pending", "text": None, "from_session": None, "as_of_et": None, "stale": False,
           "frames": [], "rang": _rang(claims, now), "late_text": None}
    if not isinstance(doc, dict):
        out["text"] = PENDING_TEXT[bool(in_window)].format(sym=sym)
        out["late_text"] = late_text(sym, in_window)
        return out
    status = doc.get("status")
    fr = doc.get("frames") if isinstance(doc.get("frames"), dict) else {}
    # 2026-11-23: one block per C.FRAMES tf in order once ANY of them is stored — a missing tf (an old 1m/3m/5m doc has
    # no 15m) serves its placeholder words; a stored tf outside C.FRAMES ("3m") is never served.
    frames = ([frame_block(sym, tf, fr[tf], doc.get("held")) if isinstance(fr.get(tf), dict)
               else frame_pending(sym, tf, in_window) for tf, _r in C.FRAMES]
              if any(isinstance(fr.get(tf), dict) for tf, _r in C.FRAMES) else [])
    kw = dict(doc=doc, session=session, is_today=is_today, now=now)
    if frames:
        dsess = doc.get("session")
        out.update(state="ok", frames=frames, as_of_et=_clock(doc.get("loaded_at"), now),
                   from_session=(dsess if isinstance(dsess, str) and dsess and dsess != session else None))
        if status != "loaded":
            out.update(stale=True, text=status_text(status, sym, has_frames=True, **kw))
        return out
    if status in (None, "loaded"):
        out["text"] = PENDING_TEXT[bool(in_window)].format(sym=sym)
        out["late_text"] = late_text(sym, in_window)
        return out
    state = status if status in ROW_STATES else "failed"
    out.update(state=state, text=status_text(state, sym, has_frames=False, **kw))
    return out


# ── 🤖 auto section (2026-11-17, spec ggwauto §3.4) ─────────────────────────────────────────────────────────────────
def _and(words: list) -> str:
    """"a, b and c" — the served join of a word list."""
    words = [w for w in words if isinstance(w, str) and w]
    return (", ".join(words[:-1]) + " and " + words[-1]) if len(words) > 1 else "".join(words)


def _auto_mod():
    """The auto engine, imported LAZILY through sys.modules (tests inject a stub there)."""
    return importlib.import_module(AUTO_MODULE)


def _active_sources() -> tuple:
    """The engine's ACTIVE source tags (`auto.sources()` — 2026-11-18: the retired 1-minute page drops out while its
    switch is off); an engine without it (a test stub) → the registry C.AUTO_SOURCES."""
    try:
        return tuple(_auto_mod().sources())
    except Exception:                                  # noqa: BLE001 — no engine / a stub without sources()
        return tuple(C.AUTO_SOURCES)


def auto_hint() -> str:
    gg5, _gg1, gga = C.AUTO_SOURCES                    # == (V.GG5.key, V.GG1.key, V.GGA.key) — WP-A's test pins it
    words = C.AUTO_SOURCE_WORDS
    frames = _and([C.FRAME_WORDS.get(tf, tf) for tf in C.PUSH_FRAMES])
    try:
        mode = _auto_mod().push_mode()
    except Exception:                                  # no engine → the fail-closed word
        mode = C.AUTO_PUSH_MODES[0]
    push_word = AUTO_PUSH_WORDS.get(mode, AUTO_PUSH_WORDS[C.AUTO_PUSH_MODES[0]]).format(push_frames=frames)
    return AUTO_HINT_TEXT.format(boards=_and([words.get(k) for k in _active_sources()]),
                                 floor=int(C.AUTO_MIN_VOLUME), cap=C.AUTO_MAX_SYMBOLS,
                                 gga=words.get(gga), gg5=words.get(gg5),
                                 push_word=push_word, aplus=APLUS_TEXT)


def auto_title(n: int) -> str:
    return AUTO_TITLE_TEXT.format(n=n, cap=C.AUTO_MAX_SYMBOLS)


def _setup_word(setup) -> Optional[str]:
    for key, emoji, label in GC.SUBS:
        if key == setup:
            return f"{emoji} {label}"
    return None


def _kind_word(kind) -> Optional[str]:
    from chart_maps.gajjala import potential as PT
    w = PT.KIND_LABEL.get(kind) if isinstance(kind, str) else None
    return w if isinstance(w, str) and w else None


def auto_volume_text(volume, source) -> Optional[str]:
    """[C2] The volume words by the entry's `volume_source` (scan row vs the pass's stored number); an unknown source or
    an unreadable volume → None."""
    t = AUTO_VOL_TEXT.get(source) if isinstance(source, str) else None
    if t is None:
        return None
    from chart_maps.gajjala import tab
    vol = tab._compact(volume)
    return t.format(vol=vol) if vol else None


def _word_or_none(v) -> Optional[str]:
    return v if isinstance(v, str) and v.strip() else None


def auto_aplus_added_text(entry: dict, added_et: Optional[str]) -> Optional[str]:
    """🎯 2026-11-17 (spec ggwaplus2 §3.2): an A+ entry's `added_text` — the A+ clock AND the seat clock (C9). KEPT words
    when the entry was a 🧠 potential first (`promoted`), ADDED words otherwise; the NO_TIME pair when the A+ block has no
    clock. None without a seat clock."""
    if not added_et:
        return None
    ap = entry.get("aplus") if isinstance(entry.get("aplus"), dict) else {}
    at_et = _word_or_none(ap.get("at_et"))
    kw = dict(tag=APLUS_TAG, source=_word_or_none(ap.get("source_word")) or AUTO_NO_WORD,
              setup=_word_or_none(ap.get("setup_label")) or AUTO_NO_WORD, added_et=added_et)
    if entry.get("promoted") is True:
        return (AUTO_APLUS_KEPT_TEXT.format(at_et=at_et, **kw) if at_et
                else AUTO_APLUS_KEPT_NO_TIME_TEXT.format(**kw))
    return AUTO_APLUS_ADDED_TEXT.format(at_et=at_et, **kw) if at_et else AUTO_APLUS_ADDED_NO_TIME_TEXT.format(**kw)


def auto_row_block(entry: dict, now: datetime) -> dict:
    """The `auto` block of one auto row — every word served, the FE composes none. 🎯 2026-11-17 (spec ggwaplus2): `why`
    ("aplus" for an A+ seat, else "potential"); an A+ row's kind slot = the A+ word of its state, its `added_text` names
    both clocks, it never serves `leaving_text`, its remove title says "auto A+"."""
    sym = entry.get("symbol") if isinstance(entry.get("symbol"), str) else ""
    sources = [s for s in _list(entry.get("sources")) if isinstance(s, str) and s in C.AUTO_SOURCES]
    source_words = [C.AUTO_SOURCE_WORDS[s] for s in sources if isinstance(C.AUTO_SOURCE_WORDS.get(s), str)]
    vsrc = entry.get("volume_source")
    added_et = entry.get("added_et") if isinstance(entry.get("added_et"), str) and entry.get("added_et") else None
    added_et = added_et or _clock(entry.get("added_at"), now)
    is_aplus = entry.get("why") == C.AUTO_APLUS_WHY
    if is_aplus:
        ap = entry.get("aplus") if isinstance(entry.get("aplus"), dict) else {}
        kind = APLUS_WORDS.get(ap.get("state")) if isinstance(ap.get("state"), str) else None
        added_text = auto_aplus_added_text(entry, added_et)
        since_et = None
    else:
        kind = _kind_word(entry.get("kind"))
        added_text = AUTO_ADDED_TEXT.format(at_et=added_et) if added_et else None
        since_et = _clock(entry.get("dropped_since"), now) if entry.get("dropped_since") else None
    return {"tag": C.AUTO_TAG, "sources": sources, "source_words": source_words,
            "text": AUTO_ROW_TEXT.format(tag=C.AUTO_TAG, sources=" · ".join(source_words) or AUTO_NO_WORD,
                                         setup=_setup_word(entry.get("setup")) or AUTO_NO_WORD,
                                         kind=kind or AUTO_NO_WORD),
            "volume_text": auto_volume_text(entry.get("volume"), vsrc),
            "volume_source": vsrc if isinstance(vsrc, str) and vsrc in AUTO_VOL_TEXT else None,
            "added_et": added_et,
            "added_text": added_text,
            "leaving_text": AUTO_LEAVING_TEXT.format(since_et=since_et) if since_et else None,
            "remove_title": (AUTO_APLUS_REMOVE_TITLE if is_aplus else AUTO_REMOVE_TITLE).format(sym=sym),
            "why": AUTO_WHY_WORDS["aplus"] if is_aplus else AUTO_WHY_WORDS["potential"]}


_REMOVED_FALLBACK = {"on_your_list": AUTO_ON_LIST_TEXT, "dismissed": AUTO_DISMISSED_TEXT}


def auto_removed_item(r: dict, now: datetime) -> dict:
    sym = r.get("symbol") if isinstance(r.get("symbol"), str) else ""
    at_et = r.get("at_et") if isinstance(r.get("at_et"), str) and r.get("at_et") else _clock(r.get("at"), now)
    reason = r.get("reason") if isinstance(r.get("reason"), str) else None
    text = r.get("text") if isinstance(r.get("text"), str) and r.get("text").strip() else None
    text = text or _REMOVED_FALLBACK.get(reason) or reason or AUTO_NO_WORD
    state = r.get("state") if isinstance(r.get("state"), str) else None
    return {"symbol": sym, "at_et": at_et, "reason": reason, "state": state, "text": text,
            "text_full": AUTO_REMOVED_TEXT.format(symbol=sym, at_et=at_et or AUTO_NO_WORD, text=text)}


def auto_read(cs: dict, symbols: list, siso: str) -> tuple:
    """(state, entries in STORED order, removed events of THIS session) — the ONE auto doc read. A fault / a missing
    engine → ("unreadable", [], []); another session's doc → ("ok", [], []). A fold-duplicate of his name is dropped
    (his). Never raises."""
    try:
        adoc = _auto_mod().read_doc(cs)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: auto doc unavailable: %s", exc)
        adoc = None
    if adoc is None:
        return AUTO_STATES[1], [], []
    if not isinstance(adoc, dict) or adoc.get("session") != siso:
        return AUTO_STATES[0], [], []
    mine = {CO.fold(s) for s in symbols}
    entries, keys = [], set()
    for e in _list(adoc.get("entries")):
        sym = e.get("symbol") if isinstance(e, dict) else None
        if not isinstance(sym, str) or not sym.strip():
            continue
        k = CO.fold(sym)
        if k in mine or k in keys:
            continue
        keys.add(k)
        entries.append(dict(e, symbol=CO.house(sym)))
    removed = [r for r in _list(adoc.get("removed")) if isinstance(r, dict)]
    return AUTO_STATES[0], entries, removed


def auto_skipped_text(state: str, state_doc, siso: Optional[str]) -> Optional[str]:
    """🎯 2026-11-17 (spec ggwaplus2 §3.2): the board's `skipped_text` — only when the auto block is ok, the loop state
    doc is of THIS session and its `auto.aplus_skipped` (the LAST step's, never history) is a non-empty list of str."""
    if state != AUTO_STATES[0] or not isinstance(state_doc, dict) or not siso or state_doc.get("session") != siso:
        return None
    blk = state_doc.get("auto")
    names = blk.get("aplus_skipped") if isinstance(blk, dict) else None
    if not isinstance(names, list):
        return None
    names = [n for n in names if isinstance(n, str) and n.strip()]
    return AUTO_APLUS_SKIPPED_TEXT.format(tag=APLUS_TAG, names=", ".join(names)) if names else None


def auto_board(state: str, entries: list, removed: list, *, in_window: bool, now: datetime, state_doc=None,
               siso: Optional[str] = None) -> dict:
    """The board's `auto` block: [C3] `removed` = the newest C.AUTO_REMOVED_SHOWN (stored newest LAST → served newest
    first), `removed_total` = every event of the session. 🎯 `skipped_text` (2026-11-17) from the loop state doc of
    THIS session (`siso`; None → the session of `now`)."""
    if siso is None and isinstance(state_doc, dict):
        try:
            sess = _session_of(now)[0]
            siso = sess.isoformat()[:10] if isinstance(sess, (date, datetime)) else str(sess)[:10]
        except Exception:                                      # noqa: BLE001 — no session → no words
            siso = None
    n = len(entries) if state == AUTO_STATES[0] else 0
    newest = list(reversed(removed))[:max(0, int(C.AUTO_REMOVED_SHOWN))]
    return {"state": state, "cap": C.AUTO_MAX_SYMBOLS, "n": n, "symbols": [e["symbol"] for e in entries],
            "title": auto_title(n), "hint": auto_hint(),
            "empty_text": (AUTO_EMPTY_TEXT.format(floor=int(C.AUTO_MIN_VOLUME))
                           if (n == 0 and in_window and state == AUTO_STATES[0]) else None),
            "text": AUTO_UNREADABLE_TEXT if state == AUTO_STATES[1] else None,
            "removed": [auto_removed_item(r, now) for r in newest], "removed_total": len(removed),
            "removed_title": AUTO_REMOVED_TITLE.format(n=len(removed)), "push_mode": C.AUTO_PUSH_MODE,
            "skipped_text": auto_skipped_text(state, state_doc, siso)}


def auto_section(cs: dict, symbols: list, siso: str, *, in_window: bool, now: datetime, state_doc=None,
                 raw_out: Optional[dict] = None) -> tuple:
    """({SYM: row auto block} in the STORED order, the board's `auto` block, {SYM: the entry's `added_at` as ISO UTC or
    None} — 2026-11-19). Any failure composing the words → the auto names are left out and the block says `unreadable`
    (None when even that cannot be composed) — his rows and the board always answer. `state_doc` = the loop state doc
    (🎯 `skipped_text`, 2026-11-17). 🗂 2026-11-22 (spec watch_org): `raw_out`, when a dict, is filled from the SAME
    `auto_read` with {"entries": {SYM: raw entry}, "removed": [...]} — the sections' only auto input; the tuple is
    unchanged."""
    try:
        state, entries, removed = auto_read(cs, symbols, siso)
        if isinstance(raw_out, dict):
            raw_out["entries"] = {e["symbol"]: e for e in entries}
            raw_out["removed"] = list(removed)
        blocks = {e["symbol"]: auto_row_block(e, now) for e in entries}
        at_by = {e["symbol"]: CO.added_iso(e.get("added_at")) for e in entries}
        return blocks, auto_board(state, entries, removed, in_window=in_window, now=now, state_doc=state_doc,
                                  siso=siso), at_by
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: auto section failed: %s", exc)
    try:
        return {}, auto_board(AUTO_STATES[1], [], [], in_window=in_window, now=now, siso=siso), {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: auto block unavailable: %s", exc)
        return {}, None, {}


# ── ✅ all rules met (2026-11-24, spec watchall rev 2 §3.5) ────────────────────────────────────────────────────────
def _rules_mod():
    """The ✅ engine, imported LAZILY through sys.modules (tests inject a stub there)."""
    return importlib.import_module(RULES_MODULE)


def _int_or_zero(v) -> int:
    """A served count through potential._num — NaN / inf / junk / negative → 0."""
    from chart_maps.gajjala import potential as PT
    x = PT._num(v)
    return int(x) if x is not None and x >= 0 else 0


def rules_read(cs: dict, symbols: list, session) -> tuple:
    """(state, ✅ entries in the window in STORED order) — the ONE ✅ doc read (`allrules.read_doc` +
    `entries_in_window`). A fault / a missing engine → ("unreadable", []); a missing doc → ("ok", []). A fold-duplicate
    of `symbols` (his names AND today's 🤖 / 🎯 seats — one row per name, the seat wins) is dropped. Never raises."""
    try:
        mod = _rules_mod()
        doc = mod.read_doc(cs)
        ents = None if doc is None else (mod.entries_in_window(doc, session) if doc else [])
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: all-rules doc unavailable: %s", type(exc).__name__)
        ents = None
    if not isinstance(ents, list):
        return RULES_STATES[1], []
    taken = {CO.fold(s) for s in symbols}
    out, keys = [], set()
    for e in ents:
        sym = e.get("symbol") if isinstance(e, dict) else None
        if not isinstance(sym, str) or not sym.strip():
            continue
        k = CO.fold(sym)
        if k in taken or k in keys:
            continue
        keys.add(k)
        out.append(dict(e, symbol=CO.house(sym)))
    return RULES_STATES[0], out


def _sissr_words(entry: dict) -> Optional[dict]:
    """⛔🩳🔒 sections.sissr_words (imported lazily through sys.modules) — None on a fault / no stamp."""
    try:
        return importlib.import_module(SECTIONS_MODULE).sissr_words(entry)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: ⛔🩳🔒 words unavailable: %s", type(exc).__name__)
        return None


def sissr_row_block(entry: dict, now: datetime) -> dict:
    """⛔🩳🔒 2026-11-24 (spec sissr §3.6) — a si_ssr entry's block, the ✅ block's shape with `why` "sissr", `tag` = the
    stamp's glyphs, `text` / `title` from the STORED stamp (no stamp → the no-word, never invented)."""
    blk = rules_row_block(dict(entry, kind=C.RULES_KINDS[0]), now)      # the ✅ shape (sources / volume / clocks)
    w = _sissr_words(entry)
    sym = entry.get("symbol") if isinstance(entry.get("symbol"), str) else ""
    blk.update(tag=(w or {}).get("glyphs") or AUTO_NO_WORD, text=(w or {}).get("text") or AUTO_NO_WORD,
               title=(w or {}).get("title"), added_text=None, remove_title=SISSR_REMOVE_TITLE.format(sym=sym),
               why=SISSR_WHY)
    return blk


def rules_row_block(entry: dict, now: datetime) -> dict:
    """The ✅ row's block, served under `row["auto"]` in the 🤖 shape (the FE treats it as machine-added, `why` "rules").
    The volume goes through potential._num first (a stored NaN serves no volume words). ⛔🩳🔒 2026-11-24: an entry of
    kind C.RULES_KINDS[2] → `sissr_row_block`."""
    from chart_maps.gajjala import potential as PT
    if entry.get("kind") == C.RULES_KINDS[2]:
        return sissr_row_block(entry, now)
    sym = entry.get("symbol") if isinstance(entry.get("symbol"), str) else ""
    sources = [s for s in _list(entry.get("sources")) if isinstance(s, str) and s in C.AUTO_SOURCES]
    source_words = [C.AUTO_SOURCE_WORDS[s] for s in sources if isinstance(C.AUTO_SOURCE_WORDS.get(s), str)]
    vsrc = entry.get("volume_source")
    added_et = _clock(entry.get("added_at"), now)
    first, last = _clock(entry.get("first_met_at"), now), _clock(entry.get("last_met_at"), now)
    return {"tag": C.RULES_TAG, "sources": sources, "source_words": source_words,
            "text": RULES_ROW_TEXT.format(tag=C.RULES_TAG, sources=" · ".join(source_words) or AUTO_NO_WORD,
                                          setup=_setup_word(entry.get("setup")) or AUTO_NO_WORD),
            "volume_text": auto_volume_text(PT._num(entry.get("volume")), vsrc),
            "volume_source": vsrc if isinstance(vsrc, str) and vsrc in AUTO_VOL_TEXT else None,
            "added_et": added_et,
            "added_text": (RULES_ADDED_TEXT.format(first=first or AUTO_NO_WORD, last=last or AUTO_NO_WORD)
                           if (first or last) else None),
            "leaving_text": None,
            "remove_title": RULES_REMOVE_TITLE.format(sym=sym),
            "why": RULES_WHY}


def rules_not_seated(state_doc, siso: Optional[str], key: str = "not_eligible") -> int:
    """The 🚫 count of the loop's LAST ✅ step of THIS session (state doc `rules.not_eligible` — a list of names or a
    count); another session's / no state doc → 0. ⛔🩳🔒 2026-11-24: `key` "not_eligible_sissr" → the "sissr" count."""
    if not isinstance(state_doc, dict) or not siso or state_doc.get("session") != siso:
        return 0
    blk = state_doc.get("rules")
    v = blk.get(key) if isinstance(blk, dict) else None
    if isinstance(v, list):
        return len({CO.fold(x) for x in v if isinstance(x, str) and x.strip()})
    return _int_or_zero(v)


def rules_board(state: str, n: int, not_seated_n: int, sissr_n: int = 0, sissr_not_seated_n: int = 0) -> dict:
    """The board's `rules` block — `text` only when unreadable; every number an int. ⛔🩳🔒 2026-11-24 [C5]: `n` counts
    the ✅ rows; `sissr_n` the "sissr" rows; `sissr_not_eligible_n` the 🚫 names of kind si_ssr only."""
    ok = state == RULES_STATES[0]
    return {"state": state, "n": _int_or_zero(n) if ok else 0,
            "keep_sessions": _int_or_zero(C.RULES_KEEP_SESSIONS),
            "text": RULES_UNREADABLE_TEXT if state == RULES_STATES[1] else None,
            "not_seated_n": _int_or_zero(not_seated_n),
            "sissr_n": _int_or_zero(sissr_n) if ok else 0,
            "sissr_not_eligible_n": _int_or_zero(sissr_not_seated_n)}


def rules_section(cs: dict, symbols: list, siso: str, session, now: datetime, *, state_doc=None) -> tuple:
    """({SYM: ✅ row block} newest-met order as stored, the board's `rules` block, {SYM: `added_at` ISO UTC or None},
    raw {"entries": {SYM: entry}, "boards", "not_seated"} for sections.apply). `symbols` = every name already served
    (his + 🤖/🎯 seats) — dropped here. Any failure → no ✅ row and `state "unreadable"` (None when even that cannot be
    composed); the other rows and the board always answer."""
    try:
        sess = session if isinstance(session, date) else date.fromisoformat(str(session)[:10])
        if isinstance(sess, datetime):
            sess = sess.date()
        state, entries = rules_read(cs, symbols, sess)
        ns = rules_not_seated(state_doc, siso)
        ns2 = rules_not_seated(state_doc, siso, "not_eligible_sissr")          # ⛔🩳🔒 [C5]
        blocks = {e["symbol"]: rules_row_block(e, now) for e in entries}
        at_by = {e["symbol"]: CO.added_iso(e.get("added_at")) for e in entries}
        raw = {"entries": {e["symbol"]: e for e in entries},
               "boards": _and([C.AUTO_SOURCE_WORDS.get(k) for k in _active_sources()]),
               "not_seated": C.RULES_NOT_SEATED.format(n=ns) if ns else "",
               "not_seated_sissr": C.SISSR_NOT_SEATED.format(n=ns2) if ns2 else ""}
        n_ss = sum(1 for e in entries if e.get("kind") == C.RULES_KINDS[2])
        return blocks, rules_board(state, len(entries) - n_ss, ns, n_ss, ns2), at_by, raw
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: all-rules section failed: %s", type(exc).__name__)
    try:
        return {}, rules_board(RULES_STATES[1], 0, 0), {}, None
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: all-rules block unavailable: %s", type(exc).__name__)
        return {}, None, {}, None


# ── 🌆 End-of-session names → 🤖 seats (2026-11-30, spec onwatch rev 2 §3.4) ───────────────────────────────────────
def eod_section(cs, taken: list, siso: str, session, now: datetime) -> tuple:
    """({SYM: 🌆 row block — the 🤖 shape, `why` C.EOD_WHY}, the board's `eod` block, {SYM: `seated_at` ISO UTC or None},
    {SYM: raw entry} for sections.apply) — `eodwatch.read` / `row_block` / `board_block`, imported LAZILY through
    sys.modules (C.EOD_MODULE). `taken` = every name already served (his + 🎯 / 🤖 seats) — dropped by the engine (one row
    per name: 👤 > 🎯/🤖 > 🌆 > ✅). Any fault → no 🌆 row and `state "unreadable"` (None when even that cannot be
    composed); the other rows and the board always answer. Display only."""
    try:
        EOD = importlib.import_module(C.EOD_MODULE)
        sess = session if isinstance(session, date) else date.fromisoformat(str(session)[:10])
        if isinstance(sess, datetime):
            sess = sess.date()
        state, entries = EOD.read(cs, list(taken), sess)
        keys = {CO.fold(s) for s in taken if isinstance(s, str)}
        blocks, at_by, raw = {}, {}, {}
        for e in entries or []:
            sym = e.get("symbol") if isinstance(e, dict) else None
            if not isinstance(sym, str) or not sym.strip() or CO.fold(sym) in keys:
                continue
            keys.add(CO.fold(sym))
            sym = CO.house(sym)
            blocks[sym] = EOD.row_block(e, now, sess)
            at_by[sym] = CO.added_iso(e.get("seated_at"))
            raw[sym] = dict(e, symbol=sym)
        return blocks, EOD.board_block(state, len(blocks)), at_by, raw
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: end-of-session section failed: %s", type(exc).__name__)
    try:
        return {}, importlib.import_module(C.EOD_MODULE).board_block(C.EOD_STATES[1], 0), {}, {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: end-of-session block unavailable: %s", type(exc).__name__)
        return {}, None, {}, {}


# ── 🌙 EOD potentials — a MARK, not a seat (2026-12-02, spec eodpot rev 2 §3.3) ─────────────────────────────────────
def eodpot_section(cs, session, now: datetime) -> tuple:
    """({FOLD: 🌙 row tag}, the board's `eodpot` block | None) — `eodpot.read` / `tag_block` / `board_block`, imported
    LAZILY through sys.modules (C.EODPOT_MODULE). The 🌙 list owns NO row: the tag lands only on a row another section
    already serves; a name on no section shows in the block's items only. Any fault → no tag and the `unreadable` block
    (None when even that cannot be composed). Never raises. Display only."""
    try:
        E = importlib.import_module(C.EODPOT_MODULE)
        state, entries, judged, b = E.read(cs, session)
        tag_by: dict = {}
        for e in entries or []:
            sym = e.get("symbol") if isinstance(e, dict) else None
            if not isinstance(sym, str) or not sym.strip():
                continue
            t = E.tag_block(e)
            if t is not None:
                tag_by.setdefault(CO.fold(sym), t)
        return tag_by, E.board_block(state, list(entries or []), judged, b)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: EOD potentials section failed: %s", type(exc).__name__)
    try:
        return {}, importlib.import_module(C.EODPOT_MODULE).board_block(C.EODPOT_STATES[1], [], None, None)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: EOD potentials block unavailable: %s", type(exc).__name__)
        return {}, None


def _eodpot_rules_line() -> Optional[str]:
    """🌙 the ⓘ rule line (eodpot.rules_line, imported lazily) — None on a fault. Never raises."""
    try:
        return importlib.import_module(C.EODPOT_MODULE).rules_line()
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: EOD potentials rule line failed: %s", type(exc).__name__)
        return None


# ── 📅 Runners kept two weeks (2026-11-26, spec watchrun §3.3) ─────────────────────────────────────────────────────
def newpot_section(cs, siso: str, now: datetime, is_today) -> Optional[dict]:
    """🆕 2026-11-30 (SPEC loudmac REV 2 §3.4) — the board's `newpot` block from `newpot.section` (imported LAZILY through
    sys.modules, C.NEWPOT_MODULE — the tags / sections pattern) with `_build`'s own session / now / is_today. None = no
    key on the board; any fault → None and ONE log line (the board answers). Display only."""
    if not C.NEWPOT_ON:
        return None
    try:
        blk = importlib.import_module(C.NEWPOT_MODULE).section(cs, siso, now, is_today=bool(is_today))
        return blk if isinstance(blk, dict) else None
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: new potentials unavailable: %s", type(exc).__name__)
        return None


def runners_section(cs, session, now: datetime, names: list) -> tuple:
    """(the board's `runners` roster block or None, {FOLD: the row's `runner` tag}) — runseat (imported LAZILY,
    C.RUNSEAT_MODULE) reads its one doc. None roster = no key on the board. Any fault → (None, {}) and ONE log line;
    the board answers. Display only — nothing gates, rings or adds a tile on any of this."""
    if not C.RUNNERS_SEAT_ON:
        return None, {}
    try:
        RS = importlib.import_module(RUNSEAT_MODULE)
        sess = session if isinstance(session, date) else date.fromisoformat(str(session)[:10])
        if isinstance(sess, datetime):
            sess = sess.date()
        roster = RS.roster(cs, sess, now, on_watch=list(names))
        tag_by = RS.tags_for(cs, sess) if roster is not None and roster.get("state") == "ok" else {}
        return roster, tag_by
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: runners roster unavailable: %s", type(exc).__name__)
        return None, {}


# 🧘 GG-like row chip on the 📅 roster (2026-11-27, spec gglike §3.8, WP be-serve-watch). The roster prints what the 🚩
# pass STORED (`gajjala_reads[...].gg_like`), never computes: ONE projected find of today's reads of the roster symbols
# (never the tile bars), per row the 🎾 read first when it is carded (sections.RS_SETUP), else the first carded setup
# (tags.carded_setups — the board's own card rule). Not carded today / no valid stored block → no key on that row.
ROSTER_GG_LIKE_FIELDS = {"symbol": 1, "setups": 1, "gg_like": 1}      # never the tile bars


def _roster_gg_like(roster, siso) -> None:
    """Adds `row["gg_like"] = {setup, label, **gg_like.row_chip(blk, source="read")}` to the roster rows whose read is
    carded on today's 🚩 board AND carries a stored block of that setup. Every chip is computed FIRST, then assigned —
    a fault adds no key on any row (the roster is served as before) and logs ONE line. Display only: no filter, no
    sort, nothing rings."""
    rows = roster.get("rows") if isinstance(roster, dict) else None
    if not isinstance(rows, list) or not rows:
        return
    try:
        from chart_maps.gajjala import gg_like as GL
        from chart_maps.gajjala import store as ST
        from chart_maps.gajjala import tab
        TG = importlib.import_module(TAGS_MODULE)
        SEC = importlib.import_module(SECTIONS_MODULE)
        syms = [r["symbol"] for r in rows if isinstance(r, dict) and isinstance(r.get("symbol"), str) and r["symbol"]]
        if not syms:
            return
        docs = TG._find_reads(TG._store(), [ST.key(siso, s) for s in syms], fields=ROSTER_GG_LIKE_FIELDS)
        add: dict = {}
        for i, r in enumerate(rows):
            if not (isinstance(r, dict) and isinstance(r.get("symbol"), str)):
                continue
            doc = docs.get(r["symbol"].upper())
            carded = TG.carded_setups(doc)
            if not carded:
                continue
            k = SEC.RS_SETUP if SEC.RS_SETUP in carded else carded[0]
            stored = doc.get("gg_like") if isinstance(doc.get("gg_like"), dict) else {}
            blk = GL.from_stamp(stored.get(k))
            if not isinstance(blk, dict) or blk.get("setup") != k:
                continue
            chip = GL.row_chip(blk, source="read")
            if not isinstance(chip, dict):
                continue
            add[i] = {"setup": k, "label": tab._setup_label(k), **chip}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: roster gg_like unavailable: %s", type(exc).__name__)
        return
    for i, v in add.items():
        rows[i]["gg_like"] = v


# ── 🎯 A+ tag (2026-11-17, spec ggwaplus) ───────────────────────────────────────────────────────────────────────────
# Ajay 2026-11-17 ~12:58 ET, verbatim: "Also add an A+ tag on watch list as they become A+". Every row (his AND 🤖) carries
# `aplus` when ANY Gajjala board's stored read of that name THIS session has a setup in tab.MARKED_STATES. Display only:
# no push, no ring, no claim, no gate, nothing written. UNMEASURED. Reads: ONE projected find per read store (🚩 5-min =
# GG5's `gajjala_reads`, 🚩 1-min = GG1's) by `_id $in [ST.key(session, SYM)]` — never the tile bars, never a fetch — and
# 🧪 = THE 🧪 board's own overlay (`audited_tab.overlay_reads`, the call tab.py makes on GG5's reads; it reads the 🧪
# overlay docs once) — a 🚩 A+ the audit holds serves `aplus_held` there (no 🧪 item), a K3S admit can be a 🧪-only A+.
APLUS_TAG = "🎯"
APLUS_TEXT = "🎯 A+"
APLUS_TEXT_AT = "{text} {at_et}"                                    # the first item's clock, served INSIDE `text`
# = tab.recap's inline word map (chart_maps/gajjala/tab.py:1796 — a dict literal there, not a constant): defined ONCE here;
# its keys == tab.MARKED_STATES (a test pins both).
APLUS_WORDS = {"aplus": "A+", "triggered": "A+ (triggered)", "stopped": "A+, then stopped"}
APLUS_ITEM_TEXT = "{source} {setup} {word} at {at_et} ET"
APLUS_ITEM_NO_TIME_TEXT = "{source} {setup} {word}"
APLUS_TITLE_TEXT = "{text} on the Gajjala boards this session: {items} — display only, nothing rings · UNMEASURED"
APLUS_ITEM_SEP = " · "
APLUS_READ_FIELDS = {"symbol": 1, "setups": 1, "updated_at": 1}   # updated_at: the 🧪 overlay's freshness check (3)


def _aplus_stores() -> dict:
    """{source key: its real store} — GG5 → store.default(), GG1 / 🧪 → store.for_variant (🧪 borrows GG5's reads and
    owns its overlay). Tests replace this function. 2026-11-18: an enabled variant only (the retired 1-minute page's
    store is not opened while its switch is off)."""
    from chart_maps.gajjala import store as ST
    from chart_maps.gajjala import variant as V
    return {v.key: (ST.default() if V.is_gg5(v) else ST.for_variant(v)) for v in V.VARIANTS if V.enabled(v)}


def _aplus_find(st, ids: list) -> dict:
    """{SYM: read doc} — the ONE projected find of a store's reads. Raises on a fault / a missing handle (the caller
    serves null — an unknown read is never "no A+")."""
    from chart_maps.gajjala import store as ST
    c = st.coll(ST.READS) if st is not None else None
    if c is None:
        raise LookupError("no reads handle")
    want = set(ids)
    out: dict = {}
    for d in c.find({"_id": {"$in": list(ids)}}, APLUS_READ_FIELDS):
        if isinstance(d, dict) and d.get("_id") in want and isinstance(d.get("symbol"), str):
            out[d["symbol"].upper()] = d
    return out


def aplus_items(reads_by: dict, source: str) -> dict:
    """{SYM: [item]} of one board's (served) reads — every setup whose state is in tab.MARKED_STATES."""
    from chart_maps.gajjala import alerts as AL
    from chart_maps.gajjala import tab
    out: dict = {}
    for sym, doc in (reads_by or {}).items():
        setups = doc.get("setups") if isinstance(doc, dict) and isinstance(doc.get("setups"), dict) else {}
        for setup in GC.SETUPS:
            r = setups.get(setup)
            st = r.get("state") if isinstance(r, dict) else None
            if st not in tab.MARKED_STATES:
                continue
            close = AL.bar_close_et(r.get("entry_bar_t"))
            out.setdefault(sym, []).append({
                "source": source, "source_word": C.AUTO_SOURCE_WORDS[source], "setup": setup,
                "setup_label": tab._setup_label(setup), "state": st, "word": APLUS_WORDS[st],
                "at_et": close.strftime("%H:%M") if close is not None else None})
    return out


def _aplus_item_text(it: dict) -> str:
    kw = dict(source=it["source_word"], setup=it["setup_label"], word=it["word"])
    return (APLUS_ITEM_TEXT.format(at_et=it["at_et"], **kw) if it.get("at_et")
            else APLUS_ITEM_NO_TIME_TEXT.format(**kw))


def aplus_row_block(items: list) -> Optional[dict]:
    """The row's `aplus` block — items ordered by at_et (a missing clock last), then GC.SETUPS order, then the source
    (C.AUTO_SOURCES order); None when no item."""
    if not items:
        return None
    items = sorted(items, key=lambda it: (it.get("at_et") is None, it.get("at_et") or "",
                                          GC.SETUPS.index(it["setup"]), C.AUTO_SOURCES.index(it["source"])))
    first = items[0].get("at_et")
    text = APLUS_TEXT_AT.format(text=APLUS_TEXT, at_et=first) if first else APLUS_TEXT
    return {"tag": APLUS_TAG, "text": text, "items": items,
            "title": APLUS_TITLE_TEXT.format(text=APLUS_TEXT,
                                             items=APLUS_ITEM_SEP.join(_aplus_item_text(it) for it in items))}


def aplus_by_symbol(gg5: dict, gg1: dict, gga: dict) -> dict:
    """{SYM: [item]} — THE classifier of the 🎯 tag (2026-11-17, factored out for spec ggwaplus2 so the 🤖 auto engine
    seats A+ names by the SAME call): `aplus_items` over the 🚩 5-min reads, the 🚩 1-min reads and the 🧪 overlaid
    reads (`audited_tab.overlay_reads` on the 5-min reads), merged in that source order."""
    from chart_maps.gajjala import variant as V
    by: dict = {}
    for source, reads in ((V.GG5.key, gg5), (V.GG1.key, gg1), (V.GGA.key, gga)):
        for sym, its in aplus_items(reads, source).items():
            by.setdefault(sym, []).extend(its)
    return by


def aplus_blocks(names: list, siso: str, *, stores: Optional[dict] = None) -> dict:
    """{SYM: aplus block} for `names` (only tagged names are keys) — RAISES on any fault (unknown is never "no A+").
    The strict core of `aplus_section`, also read by store.add (🔁 2026-11-18: an A+ name never makes room)."""
    if not names:
        return {}
    from chart_maps.gajjala import store as ST
    from chart_maps.gajjala import variant as V
    stores = stores if stores is not None else _aplus_stores()
    ids = [ST.key(siso, s) for s in names]
    gg5 = _aplus_find(stores[V.GG5.key], ids)
    gg1 = _aplus_find(stores[V.GG1.key], ids) if V.GG1.key in stores else {}   # 2026-11-18: retired → absent
    from chart_maps.gajjala import audited_tab as AT
    gga, _stats = AT.overlay_reads(gg5, stores[V.GGA.key], siso)       # THE 🧪 board's call (tab.py), reused
    by = aplus_by_symbol(gg5, gg1, gga)
    out = {}
    for s in names:
        blk = aplus_row_block(by.get(str(s).upper(), []))
        if blk is not None:
            out[s] = blk
    return out


def aplus_section(names: list, siso: str, *, stores: Optional[dict] = None) -> dict:
    """{SYM: aplus block} for `names` (only tagged names are keys). ONE projected read find per read store (GG5, GG1 —
    GG1 only when `stores` carries it, i.e. while the 1-minute page is on, 2026-11-18)
    plus the 🧪 board's own overlay call on GG5's reads. ANY fault → {} (every row serves null; the board answers)."""
    if not names:
        return {}
    try:
        return aplus_blocks(names, siso, stores=stores)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: A+ tag unavailable: %s", type(exc).__name__)
        return {}


# ── 📐 daily zones (2026-11-23, spec vwapzones §3.4 / §3.6) ──────────────────────────────────────────────────────────
def _levels_section(names: list, tiles: dict, siso: str, now: datetime, in_window) -> dict:
    """{SYM: levels block} from the levels module's `section` (imported LAZILY through sys.modules — C.LEVELS_MODULE)
    over the tile docs `_build` already read (no other read); off, a non-dict or any fault → {} + ONE log line."""
    if not C.ZONES_ON or not names:
        return {}
    try:
        out = importlib.import_module(C.LEVELS_MODULE).section(names, tiles, siso, now, bool(in_window))
        return out if isinstance(out, dict) else {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: zones section unavailable: %s", type(exc).__name__)
        return {}


def _apply_levels(r: dict, blk) -> None:
    """The row's `levels` {state, text, title, as_of} (None without a block); the block's `bands` go into
    `tile.bands` of every frame that has bars (a placeholder frame draws nothing)."""
    if not isinstance(blk, dict):
        r["levels"] = None
        return
    r["levels"] = {k: blk.get(k) for k in LEVELS_KEYS}
    bands = [b for b in _list(blk.get("bands")) if isinstance(b, dict)]
    if not bands:
        return
    for f in r.get("frames") or []:
        tile = f.get("tile") if isinstance(f, dict) else None
        if isinstance(tile, dict) and tile.get("bars"):
            tile["bands"] = [dict(b) for b in bands]


# ── 🎯 GG's own entry (2026-12-02, spec ggentry rev 2 §3.5) ─────────────────────────────────────────────────────────
def _gg_entry_section(rows: list, tiles: dict, siso: str, now: datetime, in_window, tags_by: dict) -> dict:
    """{SYM: block} from the GG-entry module's `section` (imported LAZILY through sys.modules — GG_ENTRY_MODULE) over
    the tile docs `_build` already read; only rows that are `ok` with `from_session is None` (the row's OWN session
    rule) are handed over, with the stale set and the tags blocks. Off, no eligible row, a non-dict or any fault → {}
    + ONE log line. payload.py adds no read of its own — the one new read is the module's."""
    try:
        mod = importlib.import_module(GG_ENTRY_MODULE)
        if not getattr(mod, "ON", False):
            return {}
        names = [r["symbol"] for r in rows if isinstance(r, dict) and r.get("state") == "ok"
                 and r.get("from_session") is None]
        if not names:
            return {}
        stale = frozenset(r["symbol"] for r in rows if isinstance(r, dict) and r.get("stale"))
        out = mod.section(names, tiles, siso, now, bool(in_window), stale,
                          tags_by if isinstance(tags_by, dict) else {})
        return out if isinstance(out, dict) else {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: GG entry section unavailable: %s", type(exc).__name__)
        return {}


def _gg_line_ok(ln) -> bool:
    """A served line: a dict whose `price` is a finite real number > 0 — never a bool, None, NaN or text."""
    if not isinstance(ln, dict):
        return False
    p = ln.get("price")
    return not isinstance(p, bool) and isinstance(p, (int, float)) and math.isfinite(p) and p > 0


def _apply_gg_entry(r: dict, blk) -> None:
    """No block / row not `ok` / another session's tile (from_session is not None) → the row is left untouched.
    Else r[GG_ENTRY_KEY] = the block without "lines"; the lines (dict, price a real number > 0 — never a bool)
    are APPENDED as copies to tile["lines"] of every frame that has bars (a placeholder frame keeps [])."""
    if not isinstance(blk, dict) or r.get("state") != "ok" or r.get("from_session") is not None:
        return
    r[GG_ENTRY_KEY] = {k: v for k, v in blk.items() if k != "lines"}
    lines = [ln for ln in _list(blk.get("lines")) if _gg_line_ok(ln)]
    if not lines:
        return
    for f in r.get("frames") or []:
        tile = f.get("tile") if isinstance(f, dict) else None
        if isinstance(tile, dict) and tile.get("bars"):
            tile["lines"] = _list(tile.get("lines")) + [dict(ln) for ln in lines]


# ── 📍 Pullback lines (2026-12-02, spec pblines rev 5 §3.2) — display only, UNMEASURED ─────────────────────────────
def _pb_lines_section(rows: list, tiles: dict, pass_out, is_today) -> tuple:
    """📍 2026-12-02 — ({SYM: served block}, board words) over the tile docs `_build` already read (NO read of its
    own). The board words are built FIRST: a fault there → NOTHING 📍 is served (a line never shows without its ▾
    checkbox and ⓘ rule). A row that is stale, not `ok` or from another session gets nothing; a board that is not
    today's session, or whose loop is stale (pass.stale), serves none. Off / any fault → ({}, {}) + ONE log line.
    Display only."""
    try:
        if not PBL.ON:
            return {}, {}
        words = PBL.board_words()                              # [C6] raises when unusable → the except below
        if not words:
            return {}, {}
        dead = (not is_today) or (isinstance(pass_out, dict) and bool(pass_out.get("stale")))   # [C10] today only
        out: dict = {}
        for r in rows:
            if not isinstance(r, dict):
                continue
            blk = PBL.served(tiles.get(r["symbol"]),
                             stale=(dead or bool(r.get("stale")) or r.get("from_session") is not None
                                    or r.get("state") != "ok"))
            if blk is not None:
                out[r["symbol"]] = blk
        return out, words
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: pullback lines section unavailable: %s", type(exc).__name__)
        return {}, {}


def _apply_pb_lines(r: dict, blk) -> None:
    """📍 2026-12-02 — no block / no drawable line → the row is left untouched (NO key). Else the lines (the
    `_gg_line_ok` rule) are APPENDED as copies, AFTER whatever is there (GG's lines first), to tile["lines"] of every
    frame that has bars and whose tf is in PBL.WATCH_DRAW_FRAMES; r[PBL.TILE_KEY] = the block without "lines" —
    set ONLY when at least one frame received the lines (spec §4.2: frames with no bars → no key, no 📍 rows)."""
    if not isinstance(blk, dict):
        return
    lines = [ln for ln in _list(blk.get("lines")) if _gg_line_ok(ln)]
    if not lines:
        return
    drew = False
    for f in r.get("frames") or []:
        tile = f.get("tile") if isinstance(f, dict) else None
        if isinstance(tile, dict) and tile.get("bars") and f.get("tf") in PBL.WATCH_DRAW_FRAMES:
            tile["lines"] = _list(tile.get("lines")) + [dict(ln) for ln in lines]
            drew = True
    if drew:
        r[PBL.TILE_KEY] = {k: v for k, v in blk.items() if k != "lines"}


SF_TAGGING_MOD = "chart_maps.stockfessor.tagging"        # 🎓 2026-12-13 — lazy, by name (spec stockfessor §3.7, WP-4)


def _sf_tags(rows: list, siso: str) -> int:
    """🎓 2026-12-13 (HIS Q9 "Everywhere") — a LABEL on the 🎯 A+ rows: stockfessor.tagging.tag_watch (plan-then-apply,
    keys only when tagged). Never orders, drops, seats, gates or pushes. Fenced: a raise → one warning with the type
    name only (no text — a fetcher's text can carry a key) and every row keeps every byte."""
    try:
        return importlib.import_module(SF_TAGGING_MOD).tag_watch(rows, siso)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: stockfessor tags failed: %s", type(exc).__name__)
        return 0


# ── the payload ──────────────────────────────────────────────────────────────────────────────────────────────────
def _session_of(now: datetime) -> tuple:
    from chart_maps.gajjala import tab
    return tab.session_for(now)


def session_iso(now: Optional[datetime] = None) -> str:
    """The board's session as YYYY-MM-DD — the SAME rule `_build` applies (store.add reads the 🎯 A+ set of it)."""
    session, _t, _w = _session_of(_now(now))
    return session.isoformat()[:10] if isinstance(session, (date, datetime)) else str(session)[:10]


def build(now: Optional[datetime] = None, db=None, only=None) -> dict:
    """The owner's board. `only` = the names to serve rows for (the pending poll); an unlisted name is dropped and
    never read. Never raises (state "error" + reason)."""
    now = _now(now)
    try:
        return _build(now, db, only)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: payload failed: %s", exc)
        return error_payload(type(exc).__name__)


def _build(now: datetime, db, only) -> dict:
    session, is_today, in_window = _session_of(now)
    siso = session.isoformat()[:10] if isinstance(session, (date, datetime)) else str(session)[:10]
    cs = CO.colls(db)
    # fix 2026-11-15: no database / an unreadable list → `error` with the served reason — never `ok` + [] + the empty
    # words over his names (the loop / build child keep the fail-soft reader).
    if cs is None:
        return error_payload(LIST_UNREADABLE_WHY)
    try:
        ldoc = CO.owner_doc(db, strict=True)                   # 2026-11-19: ONE read — `symbols` AND `added`
    except Exception:                                          # noqa: BLE001 — logged by the reader
        return error_payload(LIST_UNREADABLE_WHY)
    symbols = CO.symbols_of(ldoc)
    added = CO.added_of(ldoc)
    moved = CO.moved_of(ldoc)                                # ⬆ 2026-11-29 (Variant B) — his ⬆ marks, same read
    # 🎯 2026-11-17 (spec ggwaplus2): the loop state doc is read FIRST (one read, the same handle) — the auto block's
    # `skipped_text` comes from its `auto.aplus_skipped`.
    state_doc = None
    try:
        state_doc = cs["state"].find_one({"_id": C.STATE_LATEST_ID})
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch: state doc unreadable: %s", exc)
    pass_out = pass_block(state_doc, now, bool(in_window))    # 📍 2026-12-02 — ONE call; served below as "pass"
    # 🤖 2026-11-17: the auto doc (one more stored read); his names first, then the auto names in the STORED order.
    raw: dict = {}                                           # 🗂 2026-11-22: the sections' auto input (same read)
    auto_by, auto_out, at_by = auto_section(cs, symbols, siso, in_window=bool(in_window), now=now,
                                            state_doc=state_doc, raw_out=raw)
    # ✅ 2026-11-24 (spec watchall §3.5): the all-rules names LAST — one row per name: 👤 his > 🎯 / 🤖 today's seat > ✅.
    # 🌆 2026-11-30 (spec onwatch §3.4): the end-of-session seats AFTER 🎯 / 🤖, BEFORE ✅ — 👤 > 🎯/🤖 > 🌆 > ✅.
    eod_by, eod_out, eod_at, eod_raw = {}, None, {}, {}
    if C.EOD_ON:
        eod_by, eod_out, eod_at, eod_raw = eod_section(cs, list(symbols) + list(auto_by), siso, session, now)
    rules_by, rules_out, rules_at, rules_raw = {}, None, {}, None
    if C.RULES_ON:
        rules_by, rules_out, rules_at, rules_raw = rules_section(cs, list(symbols) + list(auto_by) + list(eod_by), siso,
                                                                 session, now, state_doc=state_doc)
    ep_tags, ep_out = {}, None                               # 🌙 2026-12-02 — a MARK on served rows; adds NO row
    if C.EODPOT_ON:
        ep_tags, ep_out = eodpot_section(cs, session, now)
    # ⬆️ 2026-11-19: HIS names newest added first (undated after, in his order), then the 🤖 names in the stored order.
    # ⬆ 2026-11-29 (Variant B, his pick): ordered by the NEWER of his ➕ time and his ⬆ mark (colls.top_stamps) — `added`
    # itself (the tile's "👤 added …" word) is never changed by a ⬆.
    every = CO.newest_first(symbols, CO.top_stamps(added, moved)) + list(auto_by) + list(eod_by) + list(rules_by)
    if only is None:
        names = every
    else:
        wanted = {s for s in only if isinstance(s, str)}
        names = [s for s in every if s in wanted]
    tiles, claims = {}, []
    if cs is not None:
        if names:
            try:
                tiles = {d.get("_id"): d for d in cs["tiles"].find({"_id": {"$in": names}}) if isinstance(d, dict)}
            except Exception as exc:                           # noqa: BLE001
                log.warning("gajjala_watch: tile docs unreadable: %s", exc)
            try:
                claims = [d for d in cs["alerts"].find({"date": siso, "state": PUSHED_STATE}) if isinstance(d, dict)]
            except Exception as exc:                           # noqa: BLE001
                log.warning("gajjala_watch: claims unreadable: %s", exc)
    rows = [row(s, tiles.get(s), session=siso, is_today=is_today, in_window=in_window, now=now,
                claims=[c for c in claims if c.get("symbol") == s and c.get("state") == PUSHED_STATE])
            for s in names]
    aplus_by = aplus_section(names, siso)                    # 🎯 2026-11-17 (spec ggwaplus) — display only
    tags_by = _tags_section(names, session, is_today)        # 🏷️ 2026-11-18 — display only; _build's own clock (C5)
    float_by = _float_section(names, session, now, tags_by)  # 🔢 2026-11-21 — display only; never a network call
    levels_by = _levels_section(names, tiles, siso, now, in_window)   # 📐 2026-11-23 — display only; stored docs only
    gg_by = _gg_entry_section(rows, tiles, siso, now, in_window, tags_by)   # 🎯 2026-12-02 — display only
    pb_by, pb_words = _pb_lines_section(rows, tiles, pass_out, is_today)   # 📍 2026-12-02 — display only; stored blocks only
    for r in rows:
        _apply_levels(r, levels_by.get(r["symbol"]))
        _apply_gg_entry(r, gg_by.get(r["symbol"]))             # 🎯 2026-12-02 — key ABSENT without a block
        _apply_pb_lines(r, pb_by.get(r["symbol"]))             # 📍 2026-12-02 — key ABSENT without a block
        r["auto"] = auto_by.get(r["symbol"])
        is_eod = r["auto"] is None and r["symbol"] in eod_by
        if is_eod:
            r["auto"] = eod_by[r["symbol"]]                    # 🌆 2026-11-30 — the 🤖 shape, `why` C.EOD_WHY
        is_rule = r["auto"] is None and r["symbol"] in rules_by
        if is_rule:
            r["auto"] = rules_by[r["symbol"]]                  # ✅ 2026-11-24 — the 🤖 shape, `why` "rules"
        r["aplus"] = aplus_by.get(r["symbol"])
        r["tags"] = tags_by.get(r["symbol"])                   # None = not carded on today's 🚩 board — never invented
        r["float"] = float_by.get(r["symbol"])                 # None = no float read on file — never invented
        r["added_at"] = (rules_at.get(r["symbol"]) if is_rule
                         else eod_at.get(r["symbol"]) if is_eod                    # 🌆 the seat time, ISO UTC or None
                         else at_by.get(r["symbol"]) if r["auto"] is not None      # ⬆️ 2026-11-19 — ISO UTC or None
                         else CO.added_iso(added.get(CO.fold(r["symbol"]))))
        if VP.VPROFILE_ON:                                     # 📊 2026-11-29 — the stored block; display only
            stamp, refreshed = _vp_stamp(tiles.get(r["symbol"]))      # 📊 2026-12-01 (spec vpbtn §3.5) — a tap's stamp
            r[VP.TILE_KEY] = VP.served(tiles.get(r["symbol"]), as_of=_clock(stamp, now),
                                       stale=bool(r.get("stale")) and not refreshed)
        if r["auto"] is None and moved.get(CO.fold(r["symbol"])) is not None:
            r["moved_at"] = CO.added_iso(moved[CO.fold(r["symbol"])])   # ⬆ 2026-11-29 — ABSENT on every other row
    _sf_tags(rows, siso)                                     # 🎓 2026-12-13 (HIS Q9) — a label on A+ rows; full AND `only`
    pb_any = any(PBL.TILE_KEY in r for r in rows)            # 📍 2026-12-02 — before `_sections` can reorder rows
    # 🗂 2026-11-22 (spec watch_org): his order — 👤 your names → 🎯 A+ → 🤖 added today; every row's `org`. The `only`
    # pending poll reads nothing new and serves `org` None [C11]. OFF → no `org` / `sections` keys, the 11-21 order.
    sections = None
    if eod_raw:                                              # 🌆 grouped "auto", ordered by the seat time (sections.order)
        ents = dict(raw.get("entries") or {})
        for sym, e in eod_raw.items():
            if sym not in ents:
                ents[sym] = dict(e, why=C.EOD_WHY, added_at=e.get("seated_at"))
        raw = dict(raw, entries=ents)
    if C.SECTIONS_ON:
        if only is None:
            rows, sections = _sections(rows, raw, added, session, rules_raw)
        else:
            for r in rows:
                r["org"] = None
    runners_roster = None                                    # 📅 2026-11-26 — the full board only (never the `only` poll)
    if only is None and C.RUNNERS_SEAT_ON:
        runners_roster, tag_by = runners_section(cs, session, now, names)
        _roster_gg_like(runners_roster, siso)                 # 🧘 2026-11-27 — a row chip on carded runners only
        for r in rows:
            t = tag_by.get(CO.fold(r["symbol"]))
            if t is not None:
                r["runner"] = t                                # the key is ABSENT on every other row
    for r in rows:                                           # 🌙 2026-12-02 — full board AND the pending poll
        t = ep_tags.get(CO.fold(r["symbol"]))
        if t is not None:
            r["eodpot"] = t                                    # the key is ABSENT on every other row
    full = len(symbols) >= C.MAX_SYMBOLS                     # HIS cap only — auto names never fill his ➕ (2026-11-17)
    # 🔁 2026-11-18: at the cap ➕ replaces the oldest he added that is not 🎯 A+; only when EVERY one of his names is A+
    # (by THIS board's own tag read — the full board only, never a pending poll) is the add refused → `full_blocked`.
    blocked = bool(full and only is None and symbols and all(s in aplus_by for s in symbols))
    out = {"state": "ok", "title": title(), "session": siso, "is_today": bool(is_today), "in_window": bool(in_window),
           "refresh_sec": GC.GG1M_CADENCE_SEC if in_window else 0,
           "next_window_sec": next_window_sec(now, bool(in_window)),
           "max_symbols": C.MAX_SYMBOLS, "symbols": list(symbols), "full": full, "full_blocked": blocked,
           "full_text": full_text() if blocked else full_hint(), "add_label": ADD_LABEL, "add_placeholder": ADD_PLACEHOLDER,
           "remove_label": REMOVE_LABEL, "empty_text": empty_text(),
           "pass": pass_out,
           "info": info(), "legend": legend(), "rows": rows,
           "auto": auto_out}
    if pb_any:
        out["info"].update(pb_words)                         # 📍 2026-12-02 — only while a card carries a line
    if C.SECTIONS_ON:
        out["sections"] = sections                           # 🗂 2026-11-22 — None on the poll / a fault
    if C.RULES_ON:
        out["rules"] = rules_out                             # ✅ 2026-11-24 — absent while C.RULES_ON is False
    if C.EOD_ON:
        out["eod"] = eod_out                                 # 🌆 2026-11-30 — absent while C.EOD_ON is False
    _broker_section(out, state_doc, siso)   # 🚫 2026-11-19
    if runners_roster is not None:
        out["runners"] = runners_roster                       # 📅 2026-11-26 — absent when nothing is seated
    if only is None and C.NEWPOT_ON:                         # 🆕 2026-11-30 — the full board only (never the `only` poll)
        blk = newpot_section(cs, siso, now, is_today)
        if blk is not None:
            out["newpot"] = blk                                # absent when nothing rang / not today / switch off
    if only is None and C.EODPOT_ON and ep_out is not None:  # 🌙 2026-12-02 — the full board only
        out["eodpot"] = ep_out
        if ep_out.get("state") == C.EODPOT_STATES[0]:
            line = _eodpot_rules_line()
            if line:
                out["info"]["eodpot_text"] = line              # only while the block is served "ok"
    extra = _night_section(rows, db, now, siso, bool(in_window))   # 🌙 2026-12-06 — full board AND the `only` poll
    line = extra.pop("night_text", None)
    out.update(extra)            # "night" (night open, board out of window) OR "night_opens_sec" (night closed) OR nothing
    if line:
        out["info"]["night_text"] = line
    if any(r["state"] == "pending" for r in rows):
        out["pending_poll_sec"] = GC.ON_DEMAND_POLL_SEC
        out["pending_wait_max_sec"] = GC.ON_DEMAND_WAIT_MAX_SEC
        out["pending_late_poll_sec"] = GC.GG1M_CADENCE_SEC       # 2026-11-19: the poll after the cap (FE: out of window)
    return out
