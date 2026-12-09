"""👀 Gajjala's Watch — constants (2026-11-15). Ajay, verbatim: "I need dashboard to add tickers to Gajjalas watch
dashboard. I wanna be able to remove and add remove tickers from the dashboard. When I add a ticker I need 1 min 3 min
and 5 min charts... Not the SEPA and I need clear distinction or may be a brighter and thicker 21 EMA and 9 EMA, from
the videos I notice that when ever 9 EMA crosses over 21 EMA on uptrend is where the bullish momentum started I need
alerts on these from 1 min to I can be ready... I think the cross over is slow but once it picks up its very rapid.."
Every number is the NAME of an existing constant or MINE with its HIS CALL number. UNMEASURED."""
from __future__ import annotations
import sys
from chart_maps.gajjala import constants as GC

TAB = "gajjala_watch"
TAB_LABEL = "👀 Gajjala's Watch"                      # MINE — HIS CALL #9
API_PATH = "/chart-maps/gajjala-watch"
API_SYMBOL_PATH = API_PATH + "/symbols/{symbol}"
API_TOP_PATH = API_SYMBOL_PATH + "/top"   # ⬆ 2026-11-29 — POST only, owner (== FE lib/ggwMoveTop.ggwMoveTopPath; contract — main session)
API_LIST_PATH = API_PATH + "/symbols"                     # ➕/➖ card button: the owner's names only (2026-11-15)
API_LIVE_PATH = API_PATH + "/live"                       # 👀 LIVE (2026-11-16): the owner registers the board's live interest (== FE GGW_LIVE_PATH)
# 2026-11-23 (Ajay, verbatim: "Can you remove 3 mins just add 15 mins instead.. So 1 min, 5 and 15 accross board"): was
# 1 / 3 / 5 since 11-15 ("1 min 3 min and 5 min charts") — order = served order (1m on top, the 5m + 15m pair)
FRAMES = (("1m", "1min"), ("5m", "5min"), ("15m", "15min"))
FRAME_WORDS = {"1m": "1-min", "5m": "5-min", "15m": "15-min"}
AXIS_FRAME = "1m"                                      # the frame whose bars set the tile's axis end (C1.7)
MAX_SYMBOLS = GC.GG_WATCH_N                            # HIS CALL 2026-11-18 "18 (Recommended)": GG "watches 18 stocks simultaneously" (was 12 = MINE, = signal_lab)
PUSH_FRAMES = ("1m",)                                  # his words "I need alerts on these from 1 min" — 5m / 15m = HIS CALL #2
# 📈 VWAP + 📐 daily zones (2026-11-23, spec vwapzones rev 2 — Ajay, verbatim: "can you add vwap and supply demand zone in
# the daily time frame on the watch list please" · "Add vwap and supply demand too"). DISPLAY ONLY — nothing gates, sorts,
# rings or caps on any of this. UNMEASURED.
VWAP_ON = True                      # his word (asked twice)
# HIS CALL #1 answered 2026-11-23: all hours. Ajay, verbatim: "Why is VWAP not showing up in AH?" · then, told it was
# regular-hours only and offered the full day: "Please extend them to all hours..". = vwap.SESSION_SETS[2] — 04:00 → 20:00
# ET, today's rows only (was ("rth",) = vwap_session's own default argument, 2026-11-23 morning). Must stay one of
# vwap.SESSION_SETS; anything else → VWAP off + one warning.
VWAP_SESSIONS = ("premarket", "rth", "afterhours")
VWAP_TONE, VWAP_LABEL = "vwap", "VWAP"
VWAP_DP = 6                         # = bars._masked_ema's rounding
ZONES_ON = True                     # his word
ZONES_PER_SIDE = None               # None = price_zones.MAX_ZONES_PER_SIDE read BY NAME at call time; an int = HIS CALL #3
ZONES_MAX_NEW = GC.DAILY_MAX_NEW_PER_PASS   # daily reads per 5-minute slot, retries included (the 🎾 chip's cap)
ZONES_PERIOD = "2y"                 # = zone_store.warm's loader period (zone_store.py:312) = index_zones.py:803 — a source-read test pins both [C5]
ZONE_KINDS = ("demand", "supply")   # == price_zones band kinds
ZONE_BAND_KIND = {"demand": "board_demand", "supply": "board_supply"}   # the SERVED CmBand kind = the house look of the board's bands [C9]
LEVELS_STATES = ("ok", "none", "retry", "pending")
LEVELS_MODULE = "chart_maps.gajjala_watch.levels"   # imported LAZILY by payload.py and loop.py (loop.py does not import payload)
PUSH_MODES = GC.FADE_CROSS_PUSH_MODES                  # ("off", "live")
PUSH_MODE = "off"                                      # Ajay 2026-11-24 "ok remove EMA entry alerts and divergence alerts. Keep Gajjals clean entries when we find new potentials with all the rules getting satisfied.." — the 👀 1-min cross never rings (drawn, held "off"); "live" 2026-11-15…24 (his words "I need alerts on these"); "live" again = his word (HIS CALL #1: BENF / ONFO rang 🔀 first)
PUSH_KIND = GC.FADE_CROSS_PUSH_KIND                    # HIS CALL #7 — the 🧠 kind (gajjala_potential); no new OWNER_KEEP_SET kind
LATCHES = ("session", "cross")
LATCH = "session"                                      # MINE — HIS CALL #3: once per ticker / frame / session
UPTREND_FILTERS = (None, "k5_cross_frame", "k5_5m")
UPTREND_FILTER = None                                  # HIS CALL #4 — he said "on uptrend"; None = no filter, K5 shown + recorded
HELD_REASONS = ("off", "missed_fetch", "suppressed_closed", "suppressed_premarket", "suppressed_first15",
                "suppressed_window", "under_floor", "not_uptrend", "no_store", "no_target", "failed",
                "suppressed_auto")                      # 🤖 2026-11-17 — appended LAST (= AUTO_HELD_REASON, auto.hold_crosses)
ENABLED = True
ENV_ENABLED = "GAJJALA_WATCH_ENABLED"                  # "0" lowers it (tests/conftest assigns "0")
CLAIM_PREFIX = "GGW"                                   # never "GG:" — the 🏁 reads GG: claims
COLL_LIST, COLL_TILES, COLL_ALERTS, COLL_STATE = ("gajjala_watch_list", "gajjala_watch_tiles",
                                                  "gajjala_watch_alerts", "gajjala_watch_state")
LIST_DOC_ID, STATE_LATEST_ID, LOOP_STATE_ID = "owner", "latest", "loop"   # the lease doc id is store.LEASE_ID
# 🤖 auto section (2026-11-17 — Ajay: "add more stocks in to watch list … portentials from Gajjals's 1 min and regular and
# also Audited potentials with good volume to Watchlist on an interval.. Remove as they are not progressing"). auto.py is
# the ONE engine; every number below is the NAME of an existing constant or MINE with its HIS CALL number. UNMEASURED.
AUTO_DOC_ID = "auto"                               # the SECOND doc of COLL_LIST (never the owner doc)
AUTO_MAX_SYMBOLS = GC.GG_WATCH_N                   # MINE to reuse (HIS CALL #1): GG "watches 18 stocks simultaneously"
AUTO_SOURCES = ("gajjala", "gajjala_1m", "gga")    # == (V.GG5.key, V.GG1.key, V.GGA.key) — a test pins equality
AUTO_SOURCE_WORDS = {"gajjala": "🚩 5-min", "gajjala_1m": "🚩 1-min", "gga": "🧪"}
AUTO_READ_SOURCES = ("gajjala", "gajjala_1m")      # the two STORED read sets; "gga" borrows GG5's (variant.GGA.borrows)
AUTO_MIN_VOLUME = GC.K11_MIN_SESSION_VOLUME        # GG's floor, the SAME number cross_alerts holds the push under (HIS CALL #2)
AUTO_VOLUME_SOURCES = ("scan", "tracker")          # [C2] the scan row, else GG5's tracker last.session_volume (K11's number)
AUTO_REMOVE_STATES = ("back_under", "stop_printed")            # [C1] breakout_state.STATES — "not progressing" (HIS CALL #3)
AUTO_KEEP_STATES = ("waiting", "broke_vol", "broke_quiet", "broke_unjudged")  # [C1] ⏸ = holding above the trigger → kept
AUTO_DROP_GRACE_SEC = GC.PASS_CADENCE_SEC          # [C3] SUPERSEDED 2026-11-17 12:55 (accumulate): NOTHING reads it for removal
                                                   # now — a lapsed name stays; kept for the old docs / tests only
AUTO_REMOVED_SHOWN = AUTO_MAX_SYMBOLS              # [C3] the newest removals served (every event stays in the doc)
AUTO_PUSH_MODES = GC.FADE_CROSS_PUSH_MODES         # ("off", "live")
AUTO_PUSH_MODE = "off"                             # HIS CALL #4 — auto names never ring the 1-min cross push; "live" = his word
AUTO_HELD_REASON = "suppressed_auto"               # == HELD_REASONS[-1] (a test pins it)
AUTO_TAG = "🤖"
# 🎯 A+ seats (2026-11-17 ~17:20 ET, spec ggwaplus2 WP-1 — Ajay, verbatim: "Push new Apluses immediately in to watch list
# and an alert for me please Missed AKAN and GP"). A name in tab.MARKED_STATES on any of the three boards (the 🎯 tag's
# ONE classifier) takes a seat at the next loop minute. No new number. UNMEASURED.
AUTO_APLUS_WHY = "aplus"        # the entry's `why` (absent = a 🧠 potential entry; old docs carry none)
AUTO_APLUS_EVICTS = True        # HIS CALL #1 — an A+ name takes a seat ahead of potentials (lapsed first, then oldest-added); False = free seats only
AUTO_APLUS_STAYS = True         # HIS CALL #2 — ↩️/✖️ never remove an A+ name (the 🎯 chip says "A+, then stopped"); only his ×
# 🚫 his broker list on the Watch (2026-11-19, spec watchfid — Ajay, verbatim: "Add a button to say not in fidelity, AZI and
# CHSN are not in fidelity don't add them to watch list"). auto.broker_gate reads THE list (gajjala.store.broker_flags). UNMEASURED.
AUTO_SKIP_NOT_ELIGIBLE = True             # his word 2026-11-19 — a name on his 🚫 list never takes a NEW 🤖 / 🎯 seat
AUTO_NOT_ELIGIBLE_REMOVES = True          # HIS CALL #2 (spec watchfid) — a seated 🧠 potential that joins his list leaves next minute
AUTO_NOT_ELIGIBLE_REMOVES_APLUS = False   # HIS CALL #3 — False keeps his 11-17 call: an A+ seat leaves only on his ×
ARGV_LOOP = (sys.executable, "-m", "chart_maps.gajjala_watch.loop", "--loop")    # = ops/docker_watchdog CRON_DETACHED_CHILD_ARGS entry
ARGV_BUILD = (sys.executable, "-m", "chart_maps.gajjala_watch.loop", "--build")  # the API's add-time child; builds every pending name
# 2026-11-19: the in-window add-time child — only names with no tile doc, or added after their tile doc's last write
ARGV_BUILD_NEW = ARGV_BUILD + ("--new-only",)
PROC_NAME_LOOP, PROC_NAME_BUILD = "gajjala-watch-loop", "gajjala-watch-build"


def live_audience() -> frozenset:
    """👀 LIVE (2026-11-16, Ajay: "Can you make the watch list charts live please"): the ONE audience of the watch's
    `gajjala.update` batches — the primary owner's lower-cased email, the SAME identity `api._is_owner` gates the board
    with (ollama_chat.api.PRIMARY_ADMIN_EMAIL). Imported LAZILY so this module's top keeps importing only `sys` + `GC`
    (the cron child's import graph is unchanged). Broadcasting to the household instead = HIS CALL #2."""
    from ollama_chat.api import PRIMARY_ADMIN_EMAIL
    return frozenset({PRIMARY_ADMIN_EMAIL.strip().lower()})

# ── 🗂 sections · 📅 ran last session · 📅 previous-day runners strip (2026-11-22, spec watch_org rev 4) ── Ajay 2026-11-22:
# "Manual ones I add them need to be on top then auto intraday.. every month I want previous say winners sorted and  remove
# hot sectors mess from Gajjalas top view I need a new thing there.. use that space between the parent tab of Gajjala and
# watch tab to be for previous day runners but remove them if they don’t run the current day". LAYOUT + served labels + a
# display strip: no gate, push, cap, eviction or add rule reads any of this. Descriptive, UNMEASURED. "every month" is read
# as "every morning" (the strip refreshes every session) — nothing monthly is built.
SECTIONS_ON = True                                   # MINE — HIS CALL #9: False = the 11-21 payload byte for byte
SECTION_KEYS = ("yours", "aplus", "auto", "rules",  # his 11-22 order (👤 first, then the 🤖 names) [D3: autoadd_spec APPENDS "ran"]
                "sissr")                             # ✅ "rules" appended LAST 2026-11-24 (spec watchall §3.1 — HIS CALL #5)
                                                     # ⛔🩳🔒 "sissr" appended after "rules" 2026-11-24 (spec sissr §3.6 — HIS CALL #8)
SECTION_ORDER = SECTION_KEYS
RAN_MIN_PCT = 40.0                                   # HIS answer 11-22 "+40% vs prior close" (11-21 "around 40 to 100%")
RAN_PCT_ROUND = 4                                    # = the scanner's change_pct rounding — EVERY compare (+40 and +25) at this [D5]
PCT_SHOW_PLACES = 1                                  # a % printed beside its bar is FLOORED to this, never rounded across it [D5]
BAR_PRE, BAR_AH = "pre", "ah"                        # bars5 `s` values; absent = regular (bars.py / support.py)
BAR_MIN = 5                                          # bars5 are 5-minute, RIGHT-labelled (bars.py:4-5); a test pins = the frame
RUNNERS_STRIP_ON = True                              # MINE — HIS CALL #9
RUNNERS_LEAVE_PCT = GC.SCAN_MIN_CHANGE_PCT           # GG S8 19:51 "at least minimum 25% change" — "runs today" (HIS CALL #3)
RUNNERS_STALE_SEC = 2 * GC.PASS_CADENCE_SEC          # MINE — HIS CALL #3 [D6]: a today read older than two passes judges nothing
RUNNERS_FOLD_AT = 8                                  # MINE — HIS CALL #5 (desktop; the rest behind "+n more")
RUNNERS_FOLD_AT_PHONE = 3                            # MINE — HIS CALL #5 [D7]: the phone's folded line = count + top 3 (SYM + gain)
RUNNERS_PAST_WORDS = "🏆"                             # the strip's short prefix handed to replays.past_wins_before
RUNNERS_SCAN_FIELDS = {"symbol": 1, "date": 1, "held": 1, "last.prev_close": 1, "last.day_c": 1, "last.tape_session": 1}
RUNNERS_READ_FIELDS = {"symbol": 1, "date": 1, "at": 1, "tile.bars5": 1, "ctx.float": 1}   # `at` = the pass stamp [D6]
API_RUNNERS_PATH = API_PATH + "/runners"             # == FE GG_RUNNERS_PATH (contract)
SCAN_SESSION_AFTER = "afterhours"                    # `last.tape_session` once the day bar is frozen (scanner.py:189-190)
ORG_NOTE = "descriptive — UNMEASURED; a label, never a gate, push, cap or add rule"
# words — every one MINE (HIS CALL #7); `{open}` / `{end}` / `{cut}` / `{stale_min}` are BUILT at format time
# (runners.clock_words: daytrading.data ET_RTH_OPEN / ET_AFTERHOURS_CLOSE, potential._mute_end_hhmm, RUNNERS_STALE_SEC)
SECTION_WORDS = {"yours": "👤 Your names", "aplus": "🎯 A+", "auto": "🤖 Added today",
                 "rules": "✅ All rules met",        # ✅ 2026-11-24 (spec watchall) — MINE, HIS CALL #11
                 "sissr": "⛔🩳🔒 potentials"}      # ⛔🩳🔒 2026-11-24 (spec sissr §3.6) — MINE, HIS CALL #9
SECTION_TEXT = "{title} · {n}"
SECTION_HINTS = {
    "yours": "Names you added, newest first. Names added before 11-19 carry no time.",
    "aplus": ("🤖 added these because a Gajjala board read them A+ this session (or promoted a 🧠 potential when it went "
              "A+). They stay all session, a stop included. Your own A+ names stay in 👤 with their 🎯 chip."),
    "auto": ("🤖 adds this session, newest first — each tile says when it was added. 📅 on a tile = it ran last session "
             "({date}); a label, not why it was added."),
    # ✅ 2026-11-24 (spec watchall §3.1 [C9]) — MINE, HIS CALL #11. Formatted by sections.sections_block with boards=,
    # floor= (C.RULES_MIN_VOLUME), keep= (C.RULES_KEEP_SESSIONS) and not_seated= (RULES_NOT_SEATED or "").
    "rules": ("Every name that met all of Gajjala's rules on the {boards} board (trigger armed — only the break missing "
              "— with the day's volume at or over {floor:,}) and every 🎯 A+, newest first. It stays all day on any session "
              "it meets them. From the next session it leaves once its newest read is no longer trigger armed or A+; "
              "it also leaves once {keep} sessions pass without it meeting them again, or on your ×. "
              "This list never rings; the board's pushes are unchanged. UNMEASURED.{not_seated}"),
    # 2026-12-09 (spec rulesbroke §3.1) — ONE sentence replaced: "It stays until {keep} sessions pass without it
    # meeting them again, or your ×." → the stay / leave sentence above (Ajay: "clean up the all rules met ones the
    # break the rules"; HIS CALL G0 answered 2026-12-09: "Next morning" — a name stays all day on a session it met them).
    # ⛔🩳🔒 2026-11-24 (spec sissr §3.6) — MINE, HIS CALL #9; ⓘ fold only. Formatted by sections.sections_block with
    # floor= (C.RULES_MIN_VOLUME), keep= (C.RULES_KEEP_SESSIONS) and not_seated= (SISSR_NOT_SEATED or "").
    "sissr": ("Every name tagged 🩳 High SI, ⛔ SSR or 🔒 past its Reg SHO close-out at the pass where it first became "
              "a 🧠 potential (day volume at or over {floor:,}), stamped with that day and time, newest first. A name "
              "that later met all of Gajjala's rules moves to ✅. It stays until {keep} sessions pass without it "
              "being tagged a potential again, or your ×. This list never rings. SI, SSR and Reg SHO are not "
              "Gajjala's playbook — UNMEASURED.{not_seated}"),
}
WHEN_TEXT = {"premarket": "{verb} premarket {at}", "intraday": "{verb} {at}", "after_hours": "{verb} after hours {at}"}
WHEN_VERBS = ("added", "re-added")
WHEN_TITLE = "{verb} {date} {at} ET by 🤖 — {where}"
WHEN_WHERE = {"premarket": "before the open", "intraday": "during the regular session", "after_hours": "after the close"}
WHEN_READD_TITLE = " · removed earlier this session at {rm_at} ET, then added again"
WHEN_HIS_TEXT = "👤 added {at}"                      # today
WHEN_HIS_DAY_TEXT = "👤 added {md}"                  # an earlier day, MM-DD
WHEN_HIS_UNDATED = "👤 yours"
RAN_TEXT = "📅 ran {day} {pct} ({timing} peak)"      # pct f"{x:+.0f}%" — safe: counts ⇒ run_pct ≥ 40 ⇒ prints ≥ +40
RAN_TEXT_NO_TIMING = "📅 ran {day} {pct}"            # a replays fault (no 🎬 bucket) — the chip prints without the parenthesis
RAN_TITLE = ("{date} on Gajjala's scanner: {open}–{end} high {high} = {pct} vs the prior close {pc}, in the 5-minute bar "
             "from {at} ET; premarket high {pm}. 📅 = +{bar:g}% or more printed {open}–{end} ET with the day's peak not "
             "premarket (your 11-21 rule).")                         # {pct} / {pm} via runners.pct_show (floored)
RAN_PM_PEAK_TITLE = ("{date}: the day's peak was premarket ({pm}), above the {open}–{end} high ({pct}) — not counted "
                     "(your 11-21 rule: “pumped pre market and got dumped pre market” is not a winner).")
RAN_UNDER_TITLE = "{date}: {open}–{end} high {pct} vs the prior close — under +{bar:g}%."   # 39.96 prints +39.9%
RAN_NONE = "none premarket"
RUNNERS_TITLE = "📅 Previous day runners — {day} {md}"
RUNNERS_COUNT_ALL = "{n}"
RUNNERS_COUNT_CUT = "{k} running today of {n}"       # k = today_state "running" ONLY [D4]
RUNNERS_COUNT_NOT_READ = " · {u} not read yet"       # appended when u > 0 [D4]
RUNNERS_STALE_TEXT = " · today's read is from {at} ET — nothing removed"     # appended when stale [D6]
RUNNERS_HINT = ("Ran {day}: a {open}–{end} high of +{bar:g}% or more vs the prior close on Gajjala's scanner, the day's "
                "peak not premarket (your 11-21 rule). Biggest gain first; 🚫 names last, never dropped. From {cut} ET a "
                "name leaves while today's high since {open} ET is under +{leave:g}% vs its {day} close (GG's scanner "
                "floor) and comes back when it gets there — never on a read older than {stale_min} minutes. "
                "Descriptive — UNMEASURED.")
RUNNERS_REMOVED_TEXT = "{n} not running today (under +{leave:g}% since {open} ET)"
RUNNERS_TODAY_TEXT = "today {pct} since {open}"     # pct via pct_show (floored) — the chip's title line only, after the cut
RUNNERS_NOT_READ_TEXT = "today not read yet — kept"
RUNNERS_EMPTY_TEXT = "No name on Gajjala's scanner {day} reached +{bar:g}% {open}–{end} with its peak after the open."
RUNNERS_ERROR_TEXT = "Last session's runners could not be read — Gajjala's scanner store did not answer."
RUNNERS_MORE_TEXT = "+{n} more"
RUNNERS_LESS_TEXT = "show less"
RUNNERS_STATES = ("ok", "empty", "error", "off", "owner_only")
TODAY_STATES = ("running", "not_running", "not_read")
# 🔌 REST resilience (2026-11-23, spec ggconn rev 2 §3.4, WP-3 — Ajay, verbatim: "Can you clean up some connection I am
# seeing delays price update for AKAN on the watch chart.." · "I would like us to focus on connections of Gajjala more for
# the rest of the tabs."). Transport only: no rule, gate, threshold or ring condition reads any of this. UNMEASURED.
REST_OWN_BREAKER_ON = True       # the Watch loader's OWN breaker, a new closed one before every read; False = the module breaker as before
REST_REREAD_ON = False           # HIS CALL (spec ggconn §7 C) — one re-read of a minute's failed names. Built, OFF until his word
REST_RETRY_PAUSE_SEC = 2.0       # MINE (read only when REST_REREAD_ON) — = the minute fetch's own 429 pause (daytrading/data.py `time.sleep(2)`)
REST_COUNT_ID_PREFIX = "rest:"   # the per-session counter doc `rest:{session}` in COLL_STATE
REST_SKIPS = ("off", "no_time")  # why a failed minute was not re-read
# ▶ run Gajjala's rules on ONE Watch name (2026-11-24, spec ggrun rev 2 §3.3 — Ajay, verbatim: "On the Watch list I need
# a run button to run against Gajjalas rules of a stock to see for patterns of 5 patterns he has especially reversal
# squeeze.. so can check for patterns mid day when I can add a small slide in in the chart window for giving verbatim of
# passed rules and failed rules of that stock like you do in other tabs.."). run_rules.py is the ONE engine. DISPLAY
# ONLY — nothing gates, sorts, rings, adds or stores on any of this. UNMEASURED.
API_RUN_PATH = API_PATH + "/run/{symbol}"          # == FE lib/ggwRun.ggwRunPath
RUN_RULES_ON = True                                # MINE — the kill switch: False → every POST answers `off`, nothing fetched
RUN_REUSE_SEC = GC.ON_DEMAND_REUSE_SEC             # MINE to reuse (HIS CALL 4): his K4 "a pass under 60 s old is not re-run";
                                                   # a newly closable 5-min bar ends the reuse at once (run_rules.closable_t5)
RUN_BUDGET_SEC = GC.ON_DEMAND_BUDGET_SEC           # TRANSPORT — the one name's bar budget AND the same-name lock wait (the on-open pass's)
RUN_MODULE = "chart_maps.gajjala_watch.run_rules"  # imported LAZILY by api.py
RUN_ANSWER_KEYS = ("state", "symbol", "title", "text", "as_of", "reused_text", "scanner", "float_text",
                   "volume_text", "note", "setups")
RUN_TITLE_TEXT = "▶ Gajjala's rules"                                                       # the bare title (no symbol)
RUN_NOTE_TEXT = "Display only — this run rings nothing and records nothing. UNMEASURED."   # no claim about who rings
RUN_ERROR_TEXT = "Gajjala's rules could not be run this time — tap ▶ again."               # api.py's import-fault fallback only
# 📊 on-demand volume profile (2026-12-01, spec vpbtn — Ajay, verbatim: "The new build you are doing can you make it on
# demand to re calculate for newly added Stock from Zeonddo live.. So I can refresh it if the volume profile is stale like
# the rules button give me a volume profile button. at the bottom"). vp_refresh.py is the ONE on-demand writer. DISPLAY
# ONLY — rings nothing, changes no rule. 🔴 Outside Gajjala's playbook. UNMEASURED.
API_VP_REFRESH_PATH = API_PATH + "/vprofile/{symbol}"   # == FE lib/ggwVProfile GGW_VP_REFRESH_PATH + "/{symbol}"
VP_REFRESH_ON = True                                    # MINE — kill switch: False → every POST answers `off`, nothing fetched
VP_REFRESH_MODULE = "chart_maps.gajjala_watch.vp_refresh"   # imported LAZILY by api.py
VP_REFRESH_ANSWER_KEYS = ("state", "symbol", "text", "at_et", "stored", "vprofile")
VP_REFRESH_ERROR_TEXT = "The volume profile could not be recomputed this time — tap 📊 again."   # api.py's fallback only
# ── ✅ All rules met → 👀 Watch, kept across sessions (2026-11-24, spec watchall rev 2 §3.1) ── Ajay 2026-11-24, verbatim:
# "Anytime stocks qualify all his rules should be auto added to the Watch list so I can keep tracking them later".
# allrules.py is the ONE engine: a THIRD doc of COLL_LIST, uncapped, multi-session, never a push. Every number below is
# the NAME of an existing constant or MINE with its HIS CALL number. Display / tracking only. UNMEASURED.
RULES_ON = True                                   # MINE — kill switch: False → no step, no section, the 11-24 payload
RULES_DOC_ID = "rules"                            # the THIRD doc of COLL_LIST (never "owner", never "auto")
RULES_KEEP_SESSIONS = GC.LEDGER_SPAN_SESSIONS     # HIS CALL #1 — kept while met within the last N sessions, today included
RULES_MIN_VOLUME = AUTO_MIN_VOLUME                # = GC.K11_MIN_SESSION_VOLUME — GG's K11 floor (HIS CALL #3)
RULES_PUSH_MODE = AUTO_PUSH_MODES[0]              # "off" — HIS CALL #8; ✅ names never ring the 1-min cross; NOT tied to AUTO_PUSH_MODE
RULES_KINDS = ("armed", "aplus",                  # "armed" == GC.POTENTIAL_KINDS[0] (a test pins); "aplus" = a 🎯 seat or A+ read
               "si_ssr")                          # ⛔🩳🔒 2026-11-24 (spec sissr §3.6): a stamped 🧠 tracker (potential.track's
                                                  # one-time `si_ssr` stamp) — APPENDED; precedence aplus > armed > si_ssr
RULES_TRACKER_FIELDS = {"symbol": 1, "setup": 1, "date": 1, "first_seen": 1, "state_path": 1, "last.at": 1,
                        "last.session_volume": 1,  # the ONE projected 🧠 tracker find per store per session read
                        "si_ssr": 1, "si_ssr_add": 1}   # ⛔🩳🔒 2026-11-24 — the stamp + the insert-only add marker
RULES_REASONS = ("aged", "dismissed", "not_eligible",             # stored removal reasons — APPEND only
                 "rules_broken")                  # 2026-12-09 — APPENDED: the newest board read no longer meets the rules
RULES_STEP_REASONS = ("off", "closed", "list_unreadable", "boards_unreadable", "broker_unreadable",
                      "auto_unreadable", "write_failed")
RULES_SKIPPED_KEYS = ("yours", "dismissed", "not_eligible", "under_floor", "volume_unknown",
                      "rules_broken")             # 2026-12-09 — APPENDED: a qualifier record of a rules-broken name
# ── ✅ a name leaves when it breaks the rules (2026-12-09, spec rulesbroke rev 2 §3.1) ── Ajay 2026-12-09, verbatim:
# "Also can you clean up the all rules met ones the break the rules". Judged by the name's newest stored board read in
# the keep window (allrules.rule_reads) — only from the session AFTER it last met them (HIS CALL G0 answered 2026-12-09,
# verbatim: "Next morning"; allrules._judged). Display / tracking only — never a push. UNMEASURED.
RULES_BROKEN_KINDS = (RULES_KINDS[0], RULES_KINDS[1])   # the ✅ kinds the rule judges; RULES_KINDS[2] (⛔🩳🔒) NEVER
RULES_BROKEN_TO_SISSR = False                     # HIS CALL G1 answered 2026-12-09, verbatim: "Leave Watch entirely" — a
                                                  # rules-broken ✅ entry leaves ("rules_broken"); none goes back to
                                                  # ⛔🩳🔒. True (kept switch) = one whose ⛔🩳🔒 stamp is inside the window
                                                  # goes back to ⛔🩳🔒 in place (allrules._to_sissr)
RULES_BROKEN_TEXT = "no longer meets Gajjala's rules — newest board read {md}: {words}"   # stored removal text (not served)
RULES_BROKEN_SEP = " · "
RULES_OUT_KEYS = ("n", "added", "removed", "skipped", "reason", "not_eligible", "backfilled",
                  "not_eligible_sissr")            # ⛔🩳🔒 2026-11-24 — the 🚫 names that would have sat in "sissr" (APPENDED)   # the state doc's `rules` block
RULES_TAG = "✅"
SECTIONS_FOLDED_DEFAULT = ("rules", "sissr")     # ⛔🩳🔒 "sissr" appended 2026-11-24 (spec sissr §3.6)              # MINE — HIS CALL #7: the phone shows these folded until he opens them
RULES_WHEN_TODAY = "✅ all rules {at}"            # MINE — HIS CALL #11 (every word below too)
RULES_WHEN_DAY = "✅ all rules {md}"
RULES_WHEN_MULTI = " · {k} sessions"
RULES_WHEN_TITLE = "met all of Gajjala's rules first {first} ({kind}) — {setup}; last met {last}"
RULES_NOT_SEATED = " {n} more met them but are on your 🚫 list — not seated."
# ── ⛔🩳🔒 SI / SSR / Reg SHO potentials → 👀 Watch with a day stamp (2026-11-24, spec sissr rev 2 §3.6) ── Ajay
# 2026-11-24, verbatim: "Then potentials to be alerts sooner - add them to watch list and give them a time stamp of the
# day" · "Days past little bit like AKAN is what I am mainly looking for". The ✅ engine (allrules.py) seats them as kind
# RULES_KINDS[2] in its OWN section "sissr"; the text is built from the STORED stamp (never `now`). Every word MINE
# (HIS CALL #9); every number a {} field. Display / tracking only — never a push. UNMEASURED.
SISSR_KEY = "sissr"                                # == SECTION_KEYS[4] and the row's `auto.why` (a test pins both)
SISSR_WHEN = "{glyphs} {md} {at} ET · {setup}"     # "⛔ 11-24 14:31 ET · ➖ Horizontal Fade" — md = %m-%d, the Watch's own
SISSR_WHEN_TITLE = "{lead} — tagged and a 🧠 potential at {md} {at} ET ({kind})"
SISSR_WHEN_SINCE = "; 🧠 since {pot_at} ET"        # [C4] printed ONLY when the tracker's first 🧠 time differs
SISSR_NOT_SEATED = " {n} more were tagged potentials but are on your 🚫 list — not seated."
# ── 📅 Runners on one continuous chart (2026-11-26, spec runcharts rev 2 §3.1) ── Ajay, verbatim: "I want you to have
# continous charts for previous day runners … I wanna able to horizontal scroll tp check continuity like he does").
# runchart.py is the ONE engine. DISPLAY ONLY — nothing gates, sorts, rings or adds a name on any of this. UNMEASURED.
API_RUNCHART_PATH = API_RUNNERS_PATH + "/chart/{symbol}"   # == FE lib/ggRunChart.GG_RUNCHART_PATH + "/{symbol}"
RUNCHART_ON = True
RUNCHART_FRAMES = FRAMES                     # the Watch's own 1m / 5m / 15m rules, by name — no rule typed here
RUNCHART_DEFAULT_TF = GC.RUN_BASE_FRAME      # "5m" — GG T1 "I concluded on the five minute"; his charts are 5-minute
RUNCHART_SESSIONS = 5                        # HIS CALL #1 — his thinkorswim header reads "5 D 5m"; 11-23 "duration to 5 days". No query parameter moves it.
RUNCHART_SEED_SESSIONS = 1                   # MINE (HIS CALL #11) — sessions loaded before the first drawn one, EMA / volume-average warm-up only (the replay's rule)
RUNCHART_MAX_BARS = 5000                     # TRANSPORT — MINE: above it the OLDEST whole sessions are not drawn (5 × 960 one-minute bars = 4800 fits)
RUNCHART_BUDGET_SEC = 12                     # TRANSPORT — MINE: wall budget of ONE build's day loads, newest day first
RUNCHART_MEMO_SEC = 60                       # TRANSPORT — MINE: the live day is re-read at most this often; ALSO the chart's refresh while the market is open, on every frame
RUNCHART_MEMO_SLACK_SEC = 5                  # TRANSPORT — MINE: a live-day read is reused only while younger than MEMO − SLACK, so a 60 s timer always gets a new read
RUNCHART_MEMO_MAX = 24                       # TRANSPORT — MINE: names whose days are held at once (the least recently opened goes)
RUNCHART_BUILT_MAX = 6                       # TRANSPORT — MINE: served payloads held (a 1-minute one is 684 KB of JSON, measured)
RUNCHART_WAIT_SEC = 4                        # TRANSPORT — MINE: a request waits this long for the SAME name's read already in flight, then answers `busy`
RUNCHART_BUSY_RETRY_SEC = 2                  # TRANSPORT — MINE: served on `busy`; the chart asks again after it
RUNCHART_SPLIT_RETRY_SEC = RUNCHART_MEMO_SEC # TRANSPORT — after a split check that did not answer, NO name asks again for this long (its timeout is 15 s)
RUNCHART_SPLIT_SAME_DAY_OK = False           # HIS CALL #7 — a day saved ON a split's execution date counts as NOT proven on the new share count (not drawn)
RUNCHART_VIEW_SESSIONS = 2                   # DRAWING — MINE (HIS CALL #8): sessions on screen when the chart opens
RUNCHART_VIEW_SESSIONS_PHONE = 1             # DRAWING — MINE (HIS CALL #8)
RUNCHART_RIGHT_GAP_BARS = 12                 # DRAWING — MINE (HIS CALL #8): empty bars right of the last candle (his 11-15 "right side with gaps")
RUNCHART_VWAP_ON = False                     # HIS CALL #2 — GG's chart has no VWAP; True draws the Watch's VWAP, restarted every session
RUNCHART_STATES = ("ok", "empty", "error", "busy", "off", "bad_symbol", "owner_only")
RUNCHART_NOTE_KINDS = ("split", "split_adjusted", "split_unchecked", "failed", "budget", "bar_cap")
RUNCHART_WORDS = {"pre": "pre-market", "ah": "after-hours", "regular": "regular hours"}
RUNCHART_TITLE = "📅 {sym} · {frame} · {first} → {last}"
RUNCHART_TITLE_ONE = "📅 {sym} · {frame} · {first}"
RUNCHART_ASOF_TEXT = "last bar closed {bar} ET · read {at} ET"
RUNCHART_EMPTY_TEXT = "No bars for {sym} in the last {n} sessions ({first} → {last})."
RUNCHART_ERROR_TEXT = "The bars for {sym} could not be read — the 1-minute feed did not answer."
RUNCHART_FAULT_TEXT = "The chart for {sym} could not be built."
RUNCHART_BUSY_TEXT = "Still reading {sym} — asking again in {sec} s."
RUNCHART_BAD_SYMBOL_TEXT = "Not a ticker"
RUNCHART_SPLIT_TEXT = "🔀 {to:g}-for-{frm:g} split on {day} — {days} were saved before it and may be on the old share count: not drawn"
RUNCHART_SPLIT_ADJUSTED_TEXT = "🔀 {to:g}-for-{frm:g} split on {day} — the sessions before it were read after it and are drawn on the new share count"
RUNCHART_SPLIT_UNCHECKED_TEXT = "split check did not answer — a split inside these sessions would not be flagged"
RUNCHART_FAILED_TEXT = "{days} could not be read — not drawn; reopen to try again"
RUNCHART_BUDGET_TEXT = "{days} not loaded yet (the read ran out of time) — reopen to load"
RUNCHART_BAR_CAP_TEXT = "{frame}: the newest {k} of {n} sessions drawn (bar limit {cap})"
RUNCHART_HINT = ("Every closed {frame} bar of the last {n} sessions, {open}–{end} ET, on one chart: pre-market and after-hours "
                 "are shaded, the overnight and closed days are skipped, and a dashed line with the date starts each session. "
                 "9 and 21 EMA: the same EMA the cards use, run over every loaded bar in time order — extended hours "
                 "included, never restarted at a session — and warmed on {seed} earlier session that is loaded but not "
                 "drawn; with fewer than {slow} bars the 21 starts late. Volume with its {vol}-bar average. A time here is "
                 "the START of its bar; the cards and the 👀 Watch stamp a bar when it CLOSES, one bar later. Drag to move "
                 "across days, scroll or pinch to zoom, ← → to step. Closed bars only; while the market is open the "
                 "chart is re-read every {memo} s. Display only — nothing here rings, gates, sorts or adds a name. UNMEASURED.")
# ── 📅 Runners kept on the 👀 Watch for two weeks + tracked (2026-11-26, spec watchrun rev 2 §3.1) ── Ajay 2026-11-26
# ~21:40 ET, verbatim: "Ok then add them to our watch list and track them please.. I know he tracks them for two weeks
# sometimes.. before he discards them.. Can you do that please" · ~21:50 ET (asked whether A+ names belong in the section
# too): "Make it 30% please after A+". runseat.py is the ONE seating engine (a FOURTH doc of COLL_LIST), runtrack.py the
# nightly record. Uncapped, never rings, display / tracking only. The only new numbers are his 10 and his 30 (30 until 2026-11-29);
# RUNNERS_SEAT_PROVIDER_MAX is transport. UNMEASURED.
# 2026-11-29 ~ Ajay, verbatim: "Ok lets change that rule now I think even 15% is a win.. I am getting better with entries now.." · "Its just takes patience with right setup" — the A+ cut is 15; sessions already judged are not re-read (processed is keyed by reading). The only new numbers are his 10 and his 15.
RUNNERS_SEAT_ON = True                              # MINE — kill switch: False → no step, no roster, no chip
RUNNERS_DOC_ID = "runners"                          # the FOURTH doc of COLL_LIST
RUNNERS_STATE_ID = "runners"                        # COLL_STATE doc: the step's last result (the `latest` doc gains no key)
RUNNERS_KEEP_SESSIONS = 10                          # HIS number 2026-11-26 — "two weeks" = 10 market sessions, the run day included; not GG's number
RUNNERS_SEAT_DAY_PCT = RAN_MIN_PCT                  # +40% vs prior close, peak not premarket — his 11-22 answer (a name with no A+)
RUNNERS_SEAT_APLUS_PCT = 15                         # Ajay 2026-11-29 "I think even 15% is a win" (was 30, his 11-26 "Make it 30% please after A+") == replay_win30.WIN_MIN_RUN_FROM_TRIGGER_PCT (a test pins it)
RUNNERS_SEAT_READINGS = ("after_aplus", "seat_cut", "either")   # APPEND only [fixed: C3]
RUNNERS_SEAT_READING = RUNNERS_SEAT_READINGS[0]     # HIS CALL #1 — THE one line
#   "after_aplus": no A+ that session → the day rule; a name with an A+ → ONLY +RUNNERS_SEAT_APLUS_PCT above its trigger
#   "seat_cut":    every name at +RUNNERS_SEAT_APLUS_PCT vs prior close, A+ or not; the A+ rule is off
#   "either":      the day rule for EVERY name, AND an A+ name also seats at +RUNNERS_SEAT_APLUS_PCT above its trigger
RUNNERS_SEAT_RULES = ("day", "aplus")
RUNNERS_SEAT_PAGES = ("gajjala", "gajjala_1m")      # == replay_gif.PAGES keys == (V.GG5.key, V.GG1.key) — tests pin both
RUNNERS_SEAT_RESTART = True                         # HIS CALL #4 — a new qualifying day restarts the 10-session count
RUNNERS_PUSH_MODE = AUTO_PUSH_MODES[0]              # "off" — its own switch; nothing reads frames for these names
RUNNERS_SEAT_PROVIDER_MAX = GC.DAILY_MAX_NEW_PER_PASS   # MINE — TRANSPORT only, not GG's, not his, not a rule [fixed: C9]: provider reads (1-minute day loads + split checks) STARTED per minute step. Borrowed BY NAME from the 5-minute pass's daily-bar cap (8): a different read on a different clock
RUNNERS_SEAT_REASONS = ("aged", "dismissed", "blocked")   # stored removal reasons — APPEND only; "blocked" = never listed, his × that day [fixed: C5]
RUNNERS_SEAT_STEP_REASONS = ("off", "closed", "list_unreadable", "boards_unreadable", "ledger_unreadable", "dismissed_unreadable", "write_failed")
RUNNERS_SEAT_SKIPS = ("dismissed", "under_day", "premarket_peak", "no_bars", "aplus_under", "aplus_pending", "aplus_no_trigger", "aplus_no_time", "aplus_no_bars",
                      "aplus_split", "aplus_split_unchecked", "split_day", "split_unchecked", "no_prior_bar", "prior_unknown")   # APPEND only [fixed: C1, C2]
RUNNERS_SEAT_PENDING_WHYS = ("aplus_pending", "aplus_split_unchecked", "split_unchecked")   # the session stays open; the item is asked again
RUNNERS_SEAT_OUT_KEYS = ("n", "added", "removed", "restarted", "processed", "partial", "pending", "skipped", "not_seated", "blocked", "provider", "reason")
RUNNERS_SEAT_VIA = "runners"
API_RUNSEAT_PATH = API_RUNNERS_PATH + "/seat/{symbol}"  # DELETE only — the roster's own × [fixed: C4] == FE GGW_RUNSEAT_PATH + "/{symbol}" (contract — main session)
API_RUNTRACK_PATH = API_RUNNERS_PATH + "/track"     # == FE GGW_RUNTRACK_PATH (contract — main session)
RUNSEAT_MODULE = "chart_maps.gajjala_watch.runseat"     # imported LAZILY by api.py and payload.py
RUNTRACK_MODULE = "chart_maps.gajjala_watch.runtrack"   # imported LAZILY by api.py
COLL_RUNTRACK = "gajjala_watch_runtrack"            # one doc per (run day, symbol); kept, no TTL
# words — all MINE (HIS CALL #15); every number a `{}` field, clocks from runners.clock_words()
RUNNERS_SEAT_TITLE = "📅 Runners"
RUNNERS_SEAT_HEAD = "{title} · {n}"
RUNNERS_SEAT_DAY_CHIP = "📅 day {n} of {keep}"
RUNNERS_SEAT_CHIP_DAY = "{pct} day"                  # "+176% day" — pct = runners._run_text (only printed at/over the cut)
RUNNERS_SEAT_CHIP_APLUS = "🎯 {pct} from A+"         # "🎯 +34% from A+" — pct floored to a whole %
RUNNERS_SEAT_TITLE_DAY = "Ran {date}: {open}–{end} ET high {pct} vs the prior close, peak {at} ET, not premarket. Kept {keep} sessions, through {last}."
RUNNERS_SEAT_TITLE_APLUS = "🎯 A+ rang {ring_date} {ring_at} ET at {trigger}: high {high} at {at} ET on {date} = {pct} above the trigger ({frm}–{to} ET). Kept {keep} sessions, through {last}."
RUNNERS_SEAT_ON_WATCH = "on your Watch above"
RUNNERS_SEAT_REMOVE_TITLE = "Remove {sym} from 📅 Runners (not added again for this run or this session; a tile above is not touched)"
RUNNERS_SEAT_X_TEXT = {"dismissed": "{sym} removed from 📅 Runners", "absent": "{sym} is not on 📅 Runners", "error": "📅 Runners could not be changed — try again"}
RUNNERS_SEAT_UNREADABLE = "📅 the runners list could not be read — showing the rest"
RUNNERS_SEAT_HINT_RULE = {                           # ONE sentence per reading — the hint always states the rule that is live
    "after_aplus": "With no 🚩 A+ that session: a {open}–{end} ET high of +{day:g}% or more vs the prior close, the peak not premarket. With a 🚩 A+: a high of +{ap:g}% or more above the A+ trigger after it rang, same session to {end} ET.",
    "seat_cut": "A {open}–{end} ET high of +{ap:g}% or more vs the prior close, the peak not premarket, A+ or not.",
    "either": "A {open}–{end} ET high of +{day:g}% or more vs the prior close, the peak not premarket — or, for a 🚩 A+ name, a high of +{ap:g}% or more above the A+ trigger after it rang, same session to {end} ET."}
RUNNERS_SEAT_HINT = ("Every name on Gajjala's scanner that ran. {rule} Seated the next session, kept {keep} sessions from the run day; a new "
    "qualifying day restarts the count. 🚫 names last. It leaves after day {keep} or on its own ×. Tap a name for its chart, ➕ to "
    "watch it live. This list never rings. UNMEASURED.{not_seated}{pending}{partial}")
RUNNERS_SEAT_NOT_SEATED = " {n} ran but are not seated — tap for why."        # the count of `not_seated`
RUNNERS_SEAT_PENDING = " {n} not checked yet."
RUNNERS_SEAT_PARTIAL = " {date}: {n} of {of} scanner names had no stored bars left — that session is partial."   # [fixed: C9]
RUNNERS_SEAT_WHY = {                                 # one served sentence per skip that names a stock
    "aplus_under": "{sym} {date}: 🚩 A+ at {trigger}, high after it {pct} — under +{ap:g}% above the trigger.",
    "aplus_no_trigger": "{sym} {date}: the 🚩 A+ has no trigger price on file — not measured.",
    "aplus_no_time": "{sym} {date}: the 🚩 A+ has no ring time on file — not measured.",
    "aplus_no_bars": "{sym} {date}: no 1-minute bars after the 🚩 A+ — not measured.",
    "aplus_pending": "{sym} {date}: the run after its 🚩 A+ is not measured yet.",
    "aplus_split": "{sym}: a split on {on} sits between its 🚩 A+ ({date}) and the day its 1-minute bars were read — the trigger and the bars are on different share counts. Not measured.",
    "aplus_split_unchecked": "{sym} {date}: the split check for its 🚩 A+ did not answer yet.",
    "split_day": "{sym} {date}: a split executed that day — the jump vs the prior close is the share count, not a run.",
    "split_unchecked": "{sym} {date}: the split check did not answer yet.",
    "no_prior_bar": "{sym} {date}: no daily bar before that session (a first session under this ticker) — the prior close is not a traded close.",
    "prior_unknown": "{sym} {date}: the scanner's daily record of that session is missing — the prior close could not be checked."}
# ── 🆕 New potentials strip on the 👀 Watch (2026-11-30, SPEC loudmac REV 2 §3.4, WP-2) ── Ajay 2026-11-30 ~00:30 ET,
# verbatim: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for example..
# I need special attention on such stocks... But the timing is very short for such stocks" · "I think you are already
# adding a new tag for new potential in watch right ?" · "I might be missing them focused on my list already".
# newpot.py is the ONE builder: this session's 🧠 of GC.ATTENTION_SETUPS that RANG (alerts.potential_rang_at's rule), still
# a potential, or whose A+ broke (stages.steps — the 🧠 tab's "✅ broke" engine) within NEWPOT_APLUS_LINGER_MIN. 🎯 only
# when the A+ alert rang (tab._entry_times). A FIFTH doc of COLL_LIST holds his ✓ per name. Display only. UNMEASURED.
NEWPOT_ON = True                          # MINE — kill switch: False → no block, no info line, the 11-29 payload
NEWPOT_DOC_ID = "newpot"                  # the FIFTH doc of COLL_LIST {_id, session, seen: {FOLD: {broke_et, at}}, updated_at, by} [fixed: C7, review 11-30]
API_NEWPOT_SEEN_PATH = API_PATH + "/new/{symbol}/seen"   # POST only, owner, body {"broke_et": null | "HH:MM"} (== FE lib/ggwNewPot.ggwNewPotSeenPath / ggwNewPotSeenBody)
NEWPOT_APLUS_LINGER_MIN = 15              # HIS CALL #4 — a break stays this long after its A+ step clock
NEWPOT_LEAD = "🆕"
NEWPOT_SEEN_LABEL = "✓"
NEWPOT_SEEN_TITLE = "Seen — hide it from 🆕 today (it comes back if its A+ breaks later)"
NEWPOT_TEXT_LIVE = "🧠 {rang} · trigger {trigger} · stop {stop} · {state}"
NEWPOT_TEXT_BROKE = "🎯 broke {broke} · trigger {trigger} · stop {stop}"              # the A+ alert RANG [fixed: C3]
NEWPOT_TEXT_BROKE_NORING = "broke {broke} · {no_ring} · trigger {trigger} · stop {stop}"   # no_ring = tab.NO_RING_TEXT at call time
NEWPOT_TEXT_BROKE_UNKNOWN = "broke {broke} · trigger {trigger} · stop {stop}"         # the A+ read faulted (D10: unknown ≠ nothing)
NEWPOT_UNREADABLE = "🆕 new potentials could not be read — the 🧠 pushes still ring"
NEWPOT_SEEN_ERROR = "✓ could not be saved — try again"
NEWPOT_RULE = ("🆕 = this session's 🧠 potentials of {setups} that rang — newest first. A name leaves when it stops being "
               "a potential, {linger} min after its A+ breaks, or on your ✓ (today; a later A+ break shows it again). "
               "🎯 = its A+ alert rang. Display only — UNMEASURED.")
NEWPOT_TRACKER_FIELDS = {"symbol": 1, "setup": 1, "date": 1, "state_path": 1, "push.state": 1, "push.at": 1,
                         "push.at_et": 1, "push.trigger": 1, "push.stop": 1, "last.trigger": 1, "last.stop": 1,
                         "graveyard_on": 1, "url": 1}
NEWPOT_SEEN_STATES = ("seen", "error")
NEWPOT_MODULE = "chart_maps.gajjala_watch.newpot"   # imported LAZILY by payload.py (the sections / runseat pattern)
# ── 🌆 End-of-session names → 🤖 seats on the 👀 Watch (2026-11-30, spec onwatch rev 2) ── Ajay 2026-11-30, verbatim:
# "From toda, I would like you to add EOD high demand ones in to watch list... Which has a very good price acction at the
# end of session, Like AEHL was yesterday.." · "Over night it pumped, I need similar ones to my watch list in the
# monring" · "Don't add it as a separate tab but bake them in to watch list.. Its just a criteraia..". His answers: "Top
# 10% and also stable going in to morning. Like VCP intacts and Horizontal fades and reversal Squeezes intact should be
# considered" · "Include both" · "2 sessions". ONE more 🤖 seat criterion — no section key, no tab, no list block. Reads
# GG's STORED docs of the last session only (never a bar fetch, never a snapshot, no cron line). Display only: never a
# push, alert, gate or trigger. UNMEASURED.
EOD_ON = True                                    # MINE — kill switch: False → no step, no read, no row, no info line (the 11-30 payload)
EOD_DOC_ID = "eod"                               # the SIXTH doc of COLL_LIST (never owner / auto / rules / runners / newpot)
EOD_MODULE = "chart_maps.gajjala_watch.eodwatch" # imported LAZILY by loop.py, levels.py, payload.py, sections.py, api.py
EOD_WHY = "eod"                                  # the row's `auto.why` — the row groups in SECTION_KEYS[2] "auto"
EOD_KINDS = ("demand", "top", "intact")          # APPEND only; this order = the chip / title order
EOD_KINDS_ON = EOD_KINDS                         # HIS CALL #1 — the groups that seat (drop one to turn it off)
#   "demand": Ajay K10 🌙 rows of the session's LAST after-hours pass (GC.K10_CLOSE_TOP_FRAC / K10_AH_MIN_VOLUME / K10_AH_MIN_GAIN_PCT)
#   "top":    the top EOD_TOP_PCT % of the session's Gajjala scanner names by the last after-hours read, above the close
#   "intact": a 🧠 potential of EOD_INTACT_SETUPS still live at the session's end (newpot.live_kind)
EOD_TOP_PCT = 10.0                               # his "Top 10%" — k = ceil(n × EOD_TOP_PCT / 100) on Decimals — HIS CALL #1
EOD_MIN_PCT = 0.0                                # MINE — a "top" name's last after-hours read must be ABOVE the close (strictly) — HIS CALL #2
EOD_INTACT_SETUPS = ("intraday_vcp", "horizontal_fade", "reversal_squeeze")   # his words; each a GC.SETUPS member (a test pins)
EOD_KEEP_SESSIONS = 2                            # HIS number 2026-11-30 "2 sessions" — the seat session + the next market session
EOD_MAX_SEATS = AUTO_MAX_SYMBOLS                 # MINE — a guard per judged session, BESIDE the 🤖 18 (never counted, never evicts) — HIS CALL #9
EOD_PASS_TAPE = "afterhours"                     # == scanner.pass_tape_session's after-hours word (a test pins it)
EOD_PASS_FIELDS = {"at": 1, "tape_session": 1, "postmarket": 1}
EOD_TRACKER_FIELDS = {"symbol": 1, "setup": 1, "date": 1, "state_path": 1, "si_ssr_add": 1}
EOD_REASONS = ("dismissed", "not_eligible", "aged")                     # stored removal reasons — APPEND only
EOD_SKIP_KEYS = ("yours", "not_eligible", "dismissed", "si_ssr", "full", "no_close", "no_post", "under_top", "not_up")
EOD_STEP_REASONS = ("off", "list_unreadable", "broker_unreadable", "boards_unreadable", "write_failed")
EOD_STATES = ("ok", "unreadable", "off")
EOD_OUT_KEYS = ("n", "judged", "seated", "removed", "reason")   # the loop's out["eod"] (the `latest` state doc gains NO key)
# The ⓘ caution — eod-audits/research/2026-11-17_ah_runner_next_day (REPORT.md Table 2; out/results.json contrasts.RUN75),
# copied to tests/fixtures/gajjala/ah_runner_2026_11_17_run75.json (a test pins these to the fixture; to results.json on
# the host when present). Population: Gajjala's LISTED names whose after-hours high ran ≥ the q75 line over the close,
# D 10-13 → 11-12. In-sample, PROVISIONAL.
EOD_CAUTION_N = 243
EOD_CAUTION_LINE_PCT = 13.8
EOD_CAUTION_OPEN_LOW = -12.2
EOD_CAUTION_OPEN_LOW_PLACEBO = -7.7
EOD_CAUTION_RETAKE = 24.7
EOD_CAUTION_RETAKE_PLACEBO = 51.5
# words — every one MINE (HIS CALL #12)
EOD_GLYPH = "🌆"
EOD_CHIP_LEAD = "🌆 {pct} after the close"
EOD_CHIP_NO_PCT = "🌆"
EOD_CHIP_KIND = {"demand": "EOD demand", "top": "top {top:g}%", "intact": "{setup} intact"}
EOD_ROW_TEXT = "{tag} auto · 🌆 end of session"
EOD_ADDED_TEXT = "seated {md} {at} ET · session {i} of {keep}"
EOD_TITLE = ("{day} {md}, after the {close_et} ET close {close}: last read {price} at {last_et} ET = {pct}{parts}. "
             "Seated for {seat_day} {seat_md}, kept {keep} sessions. UNMEASURED.")
EOD_TITLE_NO_PCT = "{day} {md}: no after-hours read{parts}. Seated for {seat_day} {seat_md}, kept {keep} sessions. UNMEASURED."
EOD_TITLE_DEMAND = ("; 🌙 K10 at the {pass_et} ET pass — close in the top {frac:.0f}% of the day's range, after-hours "
                    "volume {vol}, after-hours {ah}")
EOD_TITLE_TOP = "; #{rank} of {n} Gajjala scanner names by the last after-hours read (top {top:g}% = {k})"
EOD_TITLE_INTACT = "; {setup} still a potential at the end of the session"
EOD_REMOVE_TITLE = "Remove {sym} (🌆 end of session — not seated again for this session or the next)"
EOD_UNREADABLE_TEXT = "🌆 the end-of-session seats could not be read — showing the rest"
# ── 🌙 EOD potentials — a MARK on the 👀 Watch (2026-12-02, spec eodpot rev 2 §3.1) ── Ajay 2026-12-02 ~17:45 ET, verbatim:
# "Can you add a tag or make the potentials to watch list EOD automatically.. Use this space". eodpot.py is the ONE list
# engine (a SEVENTH doc of COLL_LIST): GG's 🧠 potentials still live at the end of the last session, marked for the next
# session only — a card row right of the 🆕 strip and a 🌙 chip on the name's Watch card. It adds NO row, NO seat, NO
# section and NO name to the loop (the 🌆 "intact" kind does the seating). Display only: never a push, alert, gate or
# trigger. The only new number is EODPOT_KEEP_SESSIONS (his relayed pick). UNMEASURED.
EODPOT_ON = True                                  # kill switch: False → no step, no read, no key (the 12-02 payload)
EODPOT_DOC_ID = "eodpot"                          # the SEVENTH doc of COLL_LIST
EODPOT_MODULE = "chart_maps.gajjala_watch.eodpot" # imported LAZILY (importlib) by loop / payload / api / rules_info
EODPOT_READINGS = ("live_at_cut", "after_close", "every")   # APPEND only
EODPOT_READING = EODPOT_READINGS[0]               # HIS CALL #1 — THE one line
EODPOT_MIN_VOLUME = None                          # HIS CALL #2 — None = no floor (the live 🌆 "intact" rule has none);
                                                  # ON = `AUTO_MIN_VOLUME` (GG K11 BY NAME) — never a typed number
EODPOT_KEEP_SESSIONS = 1                          # his relayed pick 2026-12-02: the next session only
EODPOT_SKIP_SI_SSR = True                         # ⛔🩳🔒 adds are left out (the 🌆 intact rule) — HIS CALL #8
EODPOT_VIA = "eodpot"                             # the × pair's `via`
EODPOT_TRACKER_FIELDS = {"symbol": 1, "setup": 1, "date": 1, "state_path": 1, "last.at": 1, "last.at_et": 1,
                         "last.trigger": 1, "last.stop": 1, "last.session_volume": 1, "push.trigger": 1,
                         "push.stop": 1, "graveyard_on": 1, "si_ssr_add": 1, "url": 1}
EODPOT_REASONS = ("dismissed", "not_eligible", "aged")                     # stored removal reasons — APPEND only
EODPOT_SKIP_KEYS = ("dismissed", "not_eligible", "si_ssr", "volume_unknown", "under_floor")   # = select()'s test order
EODPOT_STEP_REASONS = ("off", "list_unreadable", "broker_unreadable", "boards_unreadable", "write_failed")
EODPOT_STATES = ("ok", "unreadable", "off")
EODPOT_OUT_KEYS = ("n", "judged", "kept", "removed", "reason")             # loop out["eodpot"]; the `latest` state doc gains NO key
# words — every one MINE (HIS CALL #11); every served string is built from these, the glyph from ONE constant
EODPOT_GLYPH = "🌙"                               # HIS CALL #7 (🌙 already means K10 Post-market on the 🚩 board, GC.SUBS)
EODPOT_TITLE = EODPOT_GLYPH + " EOD potentials"   # the strip lead's hover / aria (with C.SECTION_TEXT → "… · N")
EODPOT_CHIP_TEXT = "{glyph} {md}"                 # the card chip: "🌙 12-02"
EODPOT_TEXT_LEVELS = "{glyph} {md} {at} · trigger {trigger} · stop {stop} · {state}"   # trigger armed + plan ok ONLY [C2]
EODPOT_TEXT_STATE = "{glyph} {md} {at} · {state}"                                         # building, or no usable plan [C2]
EODPOT_TEXT_GONE = "{glyph} {md} · {steps} · not a potential at the end"                  # readings 2 / 3 only
EODPOT_UNREADABLE_TEXT = EODPOT_GLYPH + " the EOD potentials could not be read — showing the rest"
EODPOT_READING_WORDS = {"live_at_cut": "was still a 🧠 potential when the last session ended, after hours included",
                        "after_close": "was a 🧠 potential at any time after the last session's regular close",
                        "every": "was a 🧠 potential at any time in the last session"}
EODPOT_RULE = ("{glyph} EOD potentials (owner only, display only): every name that {reading}{floor}; names on your "
               "{icon} list{si} and names you × are left out. A mark for the next session only — a card in the top "
               "strip and a {glyph} chip on its Watch card. It adds no name to the Watch{seats}. Trigger and stop are "
               "that session's last stored read, printed for a trigger-armed potential only, not re-read. UNMEASURED.")
EODPOT_RULE_FLOOR = ", with that day's volume at or over {floor:,}"       # only while EODPOT_MIN_VOLUME is a number
EODPOT_RULE_SI = " and ⛔🩳🔒 adds"                                        # only while EODPOT_SKIP_SI_SSR
EODPOT_RULE_SEATS = " (the 🌆 end-of-session seats do)"                   # only while EOD_ON and "intact" in EOD_KINDS_ON
EODPOT_SKIPPED_TEXT = "Not shown from {md}: {parts}"
EODPOT_SKIPPED_PART = {"dismissed": "{names} — your ×", "not_eligible": "{names} — on your {icon} list",
                       "si_ssr": "{names} — ⛔🩳🔒 add", "volume_unknown": "{names} — volume unknown",
                       "under_floor": "{names} — volume under {floor:,}"}
