"""🎬 Replays — constants (replays spec §3.1, WP-BE, 2026-11-17).

Ajay 2026-11-17 ~22:30 ET, verbatim: "Can you store the videos in to the app please".
His standing 11-16 rule: "Remove all the videos that are not till 8pm I only wanna see ones from 4 AM to 8 pm please"
→ only sidecars whose `window == FULL_DAY_WINDOW` are ever listed.

Every string the frontend prints lives here or in `store.py`; the frontend types none. Setup words come from the 🚩
`SUBS` triples and page words from 👀 Watch's `FRAME_WORDS` — never retyped. No rule, gate, threshold, push or trade.
A replay is for his eyes, not a signal. UNMEASURED.
"""
from __future__ import annotations

import re

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as WC

TAB = "replays"
TAB_LABEL = "🎬 Replays"                                   # MINE — HIS CALL #2
TITLE = TAB_LABEL
API_PATH = "/chart-maps/replays"
API_VIDEO_PATH = API_PATH + "/video/{day}/{name}"
ROOT_ENV = "REPLAYS_DIR"
ROOT_DEFAULT = "/data/replays"                             # the container side of the compose binds (WP-OPS pins equality)
VIDEOS_SUB, RS_SUB, LEDGER_FILE = "videos", "rs_potentials", "ledger.csv"
FULL_DAY_WINDOW = "04:00-20:00 ET"                         # his 11-16 rule; == replay_video.py:1263 after_hours literal
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$", re.ASCII)     # used with fullmatch (no trailing-newline slip, ASCII digits)
FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.mp4$")   # no '/', no leading '.', .mp4 only
RS_WORD = "🎾 Reversal Squeeze potential"                   # == replay_video.py:67 (pipeline-owned; test pins the literal)
MOVER_WHY_PREFIX = "biggest mover of"                      # == replay_video.py:1199 words — the ONLY marker the pipeline writes
APLUS_SUFFIX = "|aplus"                                    # ring_id tail of an A+ ring
GROUPS = (("aplus_winners", "🏁 A+ winners"), ("aplus_losers", "A+ losers"),
          ("rs_potentials", "🎾 Reversal Squeeze potentials"), ("biggest_mover", "biggest mover"),
          ("other", "other"))                               # the ask's words, in the ask's order
# Ajay 2026-11-18, verbatim: "Also on the videos categorize winners and losers as categories and then remove 1 mins from
# them". (1) A carried after-close A+ ring (rang after the close, graded on the next session) now files under 🏁 A+
# winners / A+ losers by its grade, like any A+ ring (it used to sit under "other" — HIS CALL #3 of 11-17, answered);
# "other" keeps only an ungraded ring. (2) The 🚩 1-minute page retired 2026-11-18 ("stop 1 min tab"): its reels and its
# 🎾 tracker rows are never listed (they stay on disk).
# Ajay 2026-11-26, verbatim: "Unless there are 30% uptrend don't call them winners from our A+ trigger.." · "You can call
# them losers.." · then, on this tab: "Don't think videos are up to date these are still in Winner". The replay pipeline
# (eod-audits/replays/replay_win30.py, the ONE home of the bar) writes `win30` into each A+ sidecar: label winner | loser |
# not final. An A+ reel files by that label; only a sidecar WITHOUT a usable label (older reels, "not final") files by
# the Track record grade as before. The grade itself is unchanged and still printed on the card.
# Ajay 2026-11-29, verbatim: "Ok lets change that rule now I think even 15% is a win.. I am getting better with entries
# now.." · "Its just takes patience with right setup". The bar is the pipeline's (WIN_MIN_RUN_FROM_TRIGGER_PCT, 15 since
# 2026-11-29; 30 from 11-26); the app never re-judges a reel — it files by the label the pipeline wrote, whatever
# `min_pct` the block carries (spec win15 §3.5).
WIN30_KEY = "win30"                                        # == replay_win30.KEY (pipeline-owned; test pins the literal)
WIN30_GROUP = {"winner": "aplus_winners", "loser": "aplus_losers"}   # == replay_win30 WINNER / LOSER words
EXCLUDED_PAGES = ("gajjala_1m",)
GROUP_KEYS = tuple(k for k, _ in GROUPS)
PAGE_WORDS = {"gajjala": WC.FRAME_WORDS["5m"], "gajjala_1m": WC.FRAME_WORDS["1m"]}
SETUP_TEXT = {k: f"{e} {l}" for k, e, l in GC.SUBS if k in GC.SETUPS}
WINDOW_NOTE = f"Only replays that run {FULL_DAY_WINDOW} are listed."
EMPTY_DAY_TEXT = f"No {FULL_DAY_WINDOW} replays for this session."
NO_FOLDER_TEXT = "The replay folder is not mounted on this server."
RS_TITLE = "🎾 Reversal Squeeze potentials — tracker"
RS_NOTE = "descriptive — UNMEASURED, not an edge; no placebo, so no average or median return is printed"   # == rs_potentials/<date>.md line 11
RS_EMPTY_TEXT = "No 🎾 tracker rows for this session."
RS_EMPTY_CELL = "—"
RS_COLUMNS = (("symbol", "Symbol"), ("page", "Page"), ("first_seen_et", "First stored"), ("first_kind", "Kind"),
              ("first_trigger", "Trigger"), ("first_stop", "Stop"), ("push_et", "🧠 push"), ("push_grade", "🧠 grade"),
              ("went_aplus_et", "A+ this page"), ("aplus_setup", "A+ setup"), ("other_page_aplus_et", "A+ other page"),
              ("triggered_et", "Triggered"), ("stop_before_trigger", "Stop first"),
              ("high_before_stop_pct", "High before stop %"), ("high_after_pct", "High after %"),
              ("close_2000_pct", "20:00 %"), ("video", "Video"))   # the .md table's set — HIS CALL #6
VIDEO_HEADERS = {"Content-Encoding": "identity",           # GZipMiddleware trap (spec §1.3) — pinned by contracts
                 "Cache-Control": "private, no-transform", # Cloudflare edge never caches `private` (spec §1.3) — pinned by contracts
                 "Accept-Ranges": "bytes"}
LISTING_HEADERS = {"Cache-Control": "no-store"}
CARD_ERRORS = (TypeError, ValueError, IndexError, KeyError, AttributeError)   # one bad sidecar → skipped_bad, never a 500

# ── 🏆 Past winners (spec pastwinners §3.5, WP-APP, 2026-11-18) ───────────────────────────────────────────────────────
# Ajay 2026-11-18 ~21:45 ET, verbatim: "can you work on todays videos and also..  Winners in general from the past".
# Two more folders under videos/ (already inside the :ro bind): `winners/` (market-wide single-day winner reels, one
# session 04:00-20:00 ET at 45x) and `multiday/` (the 15 multi-day runner reels). The KIND comes from the FOLDER, never
# from sidecar text; every served word is composed here from these constants + sidecar NUMBERS (no sidecar free text).
# Hand-picked winners (survivorship): descriptive, UNMEASURED, not a signal.
WINNERS_API_PATH = API_PATH + "/winners"
WINNERS_VIDEO_PATH = WINNERS_API_PATH + "/video/{sub}/{name}"
WINNER_SUBS = (("winners", "single_day", "single-day"), ("multiday", "multi_day", "multi-day"))   # folder, kind, chip
WINNER_SUB_KEYS = tuple(s for s, _k, _t in WINNER_SUBS)
MULTI_WINDOW_PREFIX = FULL_DAY_WINDOW + " x "              # replay_multiday.py:413 "04:00-20:00 ET x N sessions (...)"
NON_SIDECAR_JSON = ("jobs.json", "runners.json", "winners.json")
WINNERS_TITLE = "🏆 Past winners"                            # MINE — == FE RP_WINNERS_TITLE (contract-pinned)
WINNERS_NOTE = (f"Market-wide stocks whose high reached +{GC.SA_BIG_RUNNER_PCT:g}% or more over the prior close in one "
                f"session (volume {GC.SCAN_MIN_VOLUME:,}+, prior close ${GC.SCAN_MIN_PRICE:g}–${GC.SCAN_MAX_PRICE:g}), "
                "rung by us or not, plus the multi-day runners. Hand-picked winners (survivorship): descriptive, "
                "UNMEASURED, not a signal. Gains are quoted on the close.")
WINNERS_WINDOW_NOTE = f"Only replays that run {FULL_DAY_WINDOW} (every session) are listed."
WINNERS_EMPTY_TEXT = "No past-winner replays yet."
GAIN_WORDS = {"single_day": "on the close", "multi_day": "best close vs the day before"}
HIGH_WORDS = {"single_day": "high", "multi_day": "run high"}
SPIKE_WORDS = "⚠ high more than {x:g}× the close — a spike print?"         # x = the sidecar's spike_x
TODAY_TOP_WORDS = "top {n} mover of its day (high under +{pct:g}%)"         # pct = GC.SA_BIG_RUNNER_PCT
FORCED_WORDS = "your example — not a +{pct:g}% run"
WINNER_PICKS = ("plus100", "today_top")                     # the finder's two `pick` values (spec §3.1 select)

# ── 🏆 past-winner tag (2026-11-22) ─────────────────────────────────────────────────────────────────────────────────
# Ajay 2026-11-22, verbatim: "MEDS was a part winner that went up after hours.. Please actually add a past winner tag in
# our new ones looks for past winnings please if found again.." A day-folder card (and a 🏆 card) whose symbol has an
# accepted 🏆 reel that ENDED strictly before the card's own session carries a served `past_winner` list (newest first,
# at most PAST_WIN_MAX) + `past_winner_count`. No look-ahead: a multi-day run counts only from its LAST session. A tag,
# not a gate: no push, no rank, no filter. Descriptive, UNMEASURED.
PAST_WIN_MAX = 3                                             # "at most 3" — the ask's number (spec), not a rule
PAST_WIN_DAY_WORDS = "🏆 past winner"                        # the day-folder chip: "🏆 past winner 09-16 +275%"
PAST_WIN_BEFORE_WORDS = "🏆 won before"                      # on a 🏆 card: an EARLIER win of the same symbol
PAST_WIN_MORE_WORDS = "+{n} more"                            # n = past_winner_count − the entries served

# ── 🏆 setup + timing on the single-day winners (2026-11-22) ────────────────────────────────────────────────────────
# Ajay 2026-11-22, verbatim: "can you categorize past winners like some are kiss and fly based and some might be VCP
# based some might be horizontal faded.. Do we have those metrics? also reversal squeeze is mainly what I look for." →
# "yes please" (group / filter the 🏆 list by setup, 🎾 first). On the first-hour runners: "dont't remove but add a tag
# but sort by EOD and Intraday ones on the top". The LABELLER (eod-audits/research/2026-11-22_winner_setup_labels/
# label_winners.py + the time-of-day study) writes `setups` + `timing` into each single-day sidecar; the server only
# READS them (one engine — no setup or bucket is computed here). An unknown key / class / bucket → treated as absent and
# counted in `skipped_label`. A LABEL — descriptive, UNMEASURED; no gate, no push, no rank of setups.
WIN_SETUP_ORDER = ("reversal_squeeze", "intraday_vcp", "kiss_fly", "bull_flag", "horizontal_fade")   # the ask's order (🎾 first)
WIN_SETUP_NONE = "none"                                      # a labelled reel with no Gajjala primary (float-gated / none / no peak)
WIN_SETUP_WORDS = {**{k: SETUP_TEXT[k] for k in WIN_SETUP_ORDER},   # the 🚩 SUBS words (emoji + label), never retyped
                   WIN_SETUP_NONE: "no Gajjala setup"}
WIN_SETUP_FILTER_KEYS = WIN_SETUP_ORDER + (WIN_SETUP_NONE,)  # the filter row after 'All'
WIN_SETUP_ALL = "all"
WIN_SETUP_ALL_WORDS = "All"
# The labeller's classes (label_winners.CLASSES). A class WITH a primary setup vs one WITHOUT — a label that mixes them
# (e.g. a 🎾 primary on a "🎾 float-gated" reel) is malformed: absent + skipped_label. 🎾 float-gated is NEVER a 🎾 count.
WIN_CLASSES_WITH_SETUP = ("A+ before peak", "armed only", "after the peak")
WIN_CLASSES_NO_SETUP = ("🎾 float-gated", "none", "no peak")
# 2026-11-22 review fix (b): the label's peak is the 09:30–20:00 PEAK MINUTE, not the card's "+X% high" chip (that one is
# the 09:30–16:00 day bar and differs on 63 cards) — so every label word says "peak", never "high".
WIN_CLASS_WORDS = {"A+ before peak": "🎯 A+ before the peak", "armed only": "armed before the peak, no A+",
                   "after the peak": "read only after the peak", "🎾 float-gated": "🎾 float-gated — not a 🎾 label",
                   "none": None, "no peak": "no 09:30–20:00 peak"}   # "none" → the setup words already say it
WIN_STOPPED_WORDS = "⛔ stopped before the peak"
# 2026-11-22 review fix (a): a reel whose labeller `chips` (every setup armed / A+ that day) carry 🎾 beside another
# primary also passes the 🎾 filter (16 reels on 11-22). Only 🎾 — the ask's "reversal squeeze is mainly what I look for".
# A no-setup class (🎾 float-gated / none / no peak) must carry NO chip, so a float-gated reel never counts as 🎾.
WIN_CHIP_MATCH = ("reversal_squeeze",)
WIN_CHIP_WORDS = "also {words}"                              # a secondary chip: "also 🎾 Reversal Squeeze" — MINE
# timing buckets of the 09:30–20:00 peak minute, written by the labeller (eod-audits/research/2026-11-22_winner_time_of_day)
WIN_TIMING_ORDER = ("eod", "intraday", "first_hour")         # his "sort by EOD and Intraday ones on the top"; unknown LAST
WIN_TIMING_WORDS = {"eod": "🌙 end of day", "intraday": "☀️ intraday", "first_hour": "🌅 first hour"}
WIN_TIMING_TEXT = "{words} (peak {t})"                       # t = the labeller's peak minute HH:MM (ET)
# == label_winners.TIMING_BUCKETS (lower bound inclusive, upper exclusive; a test pins equality with the labeller's
# source). Review fix (c): a served bucket that disagrees with its own peak minute is a bad label (skipped_label).
WIN_TIMING_BUCKETS = (("first_hour", "09:30", "10:30"), ("intraday", "10:30", "15:00"), ("eod", "15:00", "20:00"))
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$", re.ASCII)

# ── 🏆 one row per stock (2026-11-22) ───────────────────────────────────────────────────────────────────────────────
# Ajay 2026-11-22, verbatim: "Just AKAN can you please bring its past winner session to like from MAY multiday when ever
# a stock has multiday group it in the same role for past winners please." · "CLRO another example add all the videos
# may be click them together". The 🏆 block is ONE ROW PER SYMBOL holding every accepted reel of that symbol (single-day
# and multi-day). A win is counted by the past-winner index's one-per-run rule (a multi-day run absorbs the single-day
# reels on its days). Rows order: the newest single-day reel's timing (eod → intraday → first_hour → unknown), then the
# newest win desc, then the best close gain desc, then the symbol. Words only — no gate, no rank of setups.
WIN_ROW_WINS_WORDS = ("{n} win", "{n} wins")                 # singular, plural — MINE
WIN_ROW_NEWEST_WORDS = "newest {d}"                          # d = "Thu 2026-11-12" — MINE

# ── 🏆 chip → jump to that win's replay at its peak (2026-11-22) ───────────────────────────────────────────────────
# Ajay 2026-11-22, verbatim: "New feature when I click on this past winner tag take me to that video so change the date
# and focus me on that video at that. time". Navigation only: no gate, no push, no rank, no label change. UNMEASURED.
WINDOW_T0, WINDOW_T1 = FULL_DAY_WINDOW[:5], FULL_DAY_WINDOW[6:11]      # "04:00", "20:00" — never retyped
SEEK_SESSION_SEC = ((int(WINDOW_T1[:2]) * 60 + int(WINDOW_T1[3:])) - (int(WINDOW_T0[:2]) * 60 + int(WINDOW_T0[3:]))) * 60   # 57600
SEEK_HOLD_SEC = 3.0                # == eod-audits/replays/replay_gif.py HOLD_MS / 1000 — the END hold of every reel (a test pins the source)
SEEK_EPS = 1e-6                    # float-compare tolerance in SECONDS — arithmetic hygiene, no market meaning. The renderer adds the
                                   # frame offset to an epoch ≈ 1.8e9 (one float step there = 2.4e-7 s), so an offset within 1e-6 s
                                   # of a minute start IS that minute start. MINE.
SEEK_WORDS = "⏩ opens at the peak minute, {t} ET"                       # t = the labeller's peak minute HH:MM — MINE
SEEK_NONE_WORDS = "no peak time on this replay — it opens at the start"  # MINE
JUMP_MISSING_WORDS = "That replay is no longer listed."                  # MINE
assert HHMM_RE.fullmatch(WINDOW_T0) and HHMM_RE.fullmatch(WINDOW_T1)

# ── 📚 Playbook learning (spec playbook videos §3.3, WP-be, 2026-11-27) ─────────────────────────────────────────────
# Ajay 2026-11-27 ~02:15 ET, verbatim: "I loved the video can you move them under our replay tab with a PLaybook learning
# and also add it to the playbook tab too with videos". The narrated setups film, published by the host script
# eod-audits/research/2026-11-27_gg_film/engine/publish.py into videos/playbook/<film-slug>/ (inside the existing :ro
# bind) with one sidecar per mp4. NEVER under a date folder, never a `window` key: the nightly and 🏆 lists cannot see
# it. Owner-only (third-party teaching charts). Display only — no rule, gate, threshold, push or trade. UNMEASURED.
PLAYBOOK_SUB = "playbook"                                   # videos/playbook/<film-slug>/ — == publish.py DEST_SUB
PLAYBOOK_KIND = "playbook"                                  # == publish.py KIND
PLAYBOOK_SCHEMA = 1                                         # == publish.py SCHEMA
PLAYBOOK_API_PATH = API_PATH + "/playbook"
PLAYBOOK_VIDEO_PATH = PLAYBOOK_API_PATH + "/video/{film}/{name}"
PLAYBOOK_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$", re.ASCII)          # fullmatch ONLY (the DATE_RE rule above)
PLAYBOOK_CHAPTER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_]{0,63}$", re.ASCII)         # fullmatch ONLY
PLAYBOOK_ROLES = ("chapter", "full")
PLAYBOOK_VARIANTS = (("phone", "📱 phone"), ("desktop", "🖥 desktop"))    # key, switch label — the served order
PLAYBOOK_VARIANT_KEYS = tuple(k for k, _ in PLAYBOOK_VARIANTS)
PLAYBOOK_NN_MAX = 99
PLAYBOOK_TITLE_MAX, PLAYBOOK_SUBTITLE_MAX, PLAYBOOK_DESCRIPTION_MAX = 120, 200, 300   # text hygiene — MINE, == publish.py
PLAYBOOK_TITLE = "📚 Playbook learning"                      # his words — == FE PBV_WHERE.replays.title (contract-pinned)
PLAYBOOK_NOTE = ("Study films — hand-picked teaching charts: they show what he looks for, not how often it works. "
                 "Descriptive, UNMEASURED, not a signal.")   # the film's own content rule (FILM/SPEC.md, selection bias)
PLAYBOOK_EMPTY_TEXT = "No playbook videos yet."
PLAYBOOK_FULL_TITLE = "Full film"
PLAYBOOK_FULL_SUB_WORDS = ("{n} chapter", "{n} chapters back to back")            # singular, plural — the concat can join ONE chapter
PLAYBOOK_SUMMARY_PARTIAL = "{n} of {total} chapters · {m} min so far"
PLAYBOOK_SUMMARY_ALL = ("{n} chapter · {m} min", "{n} chapters · {m} min")      # singular, plural

# ── 📑 Playbook cheat sheet (spec vpa cheat sheet §3.3, WP-be, 2026-11-29) ───────────────────────────────────────────
# Ajay 2026-11-29 (Sun), verbatim: "Also Can you create a cheat sheet off sell off and Buying and put the images on next
# to the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too" · then:
# "So on thie table I wanna see what the Candle is like and volume is like". The film's two tables (chapter 03 selling,
# chapter 04 buying), one row per sign with a SKETCH (a drawing) and a REAL EXAMPLE (5-min bars we already store, picked
# by the film's own engine). Published by the host script eod-audits/research/2026-11-28_vpa_film/engine/publish_sheet.py
# into videos/playbook/<film-slug>/cheatsheet/ (inside the existing :ro bind), one sidecar per PNG; every file name carries
# its build id and only the newest COMPLETE build is served (C6). Owner-only, like the films (third-party teaching
# material). Display only — no rule, gate, threshold, push or trade. UNMEASURED.
PLAYBOOK_SHEET_SUB = "cheatsheet"                          # == publish_sheet.SHEET_SUB
PLAYBOOK_SHEET_KIND = "playbook_sheet"                     # == build_cheatsheet.KIND == publish_sheet.KIND
PLAYBOOK_SHEET_SCHEMA = 1                                  # == build_cheatsheet.SCHEMA == publish_sheet.SCHEMA
PLAYBOOK_SHEET_PATH = PLAYBOOK_API_PATH + "/sheet/{film}/{name}"
PLAYBOOK_SHEET_FILE_RE = re.compile(r"^[a-z0-9][a-z0-9_]{0,99}\.png$", re.ASCII)      # fullmatch ONLY
PLAYBOOK_SHEET_NAME_FMT = "b{build}_{side}_{nn:02d}_{image}.png"     # build = build_id.lower(); == build / publisher NAME_FMT (C6)
PLAYBOOK_SHEET_TABLE_NAME_FMT = "b{build}_{side}_table_wide.png"     # == build / publisher TABLE_NAME_FMT (C6)
PLAYBOOK_SHEET_BUILD_RE = re.compile(r"^\d{8}T\d{6}$", re.ASCII)                     # fullmatch ONLY
PLAYBOOK_SHEET_RULE_RE = re.compile(r"^(?:[SBN]-[a-z]{2,16}|V[+-])$", re.ASCII)      # the engine's rule ids (detect_vpa.LABELS keys)
PLAYBOOK_SHEET_TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.]{0,9}$", re.ASCII)
PLAYBOOK_SHEET_IMAGES = ("sketch", "example", "table_wide")          # (C1: no row / phone-table images)
PLAYBOOK_SHEET_SIDES = ("selling", "buying")               # the film's order; a build is complete only with both (C6)
PLAYBOOK_SHEET_TFS = (WC.FRAME_WORDS["5m"],)               # == build_cheatsheet.TF (the N_5M frame only); never retyped (store pin)
PLAYBOOK_SHEET_SOURCE_WORDS = {"film_data": "the film's AKAN day", "bars_day": "🎬 replay day",
                               "bars_winners": "🏆 winner day", "bars_multiday": "multi-day runner"}   # keys == build SOURCE_RANK (C5)
PLAYBOOK_SHEET_PNG_MAX = 4_000_000                         # bytes — MINE, == publish_sheet.PNG_MAX == build PNG_MAX
PLAYBOOK_SHEET_JSON_MAX = 65_536                           # bytes — MINE, == publish_sheet.JSON_MAX
PLAYBOOK_SHEET_DIM_MAX = 4000                              # px — MINE, == build DIM_MAX
PLAYBOOK_SHEET_ROWS_MAX = 20                               # rows per table — MINE (the film's tables hold 7)
PLAYBOOK_SHEET_FILES_MAX = 1000                            # entries per cheatsheet folder; more → no sheet + one warning (fail closed) — MINE
PLAYBOOK_SHEET_TEXT_MAX = {"sign": 60, "rule_text": 160, "page": 40, "table_heading": 120, "id": 64, "caption": 120,
                           "story": 240}   # text hygiene — MINE ("story" = per field, == build_cheatsheet.STORY_MAX)
# 📑 the row's narrative (2026-11-29). Ajay, verbatim: "Can you add some write up on the left here on what happening here
# with Sellers and Buyers? Like a narrative?" — written in research cheatsheet/stories.json, carried verbatim in each
# row's sidecars; served per row as `story` only when all four fields are clean strings (junk → dropped, row kept).
PLAYBOOK_SHEET_STORY_FIELDS = ("sellers", "buyers", "read", "next")   # == build_cheatsheet.STORY_FIELDS (the FE's four lines, in order)
# "reversal", never the b-word. A compiled pattern, not a str: the 2026-11-27 suite greps every PLAYBOOK_* STRING for the
# b-word (test_NEGATIVE_no_b_word_or_edge_in_any_playbook_string) and a plain ("bounc",) tuple would trip that pin.
PLAYBOOK_SHEET_BANNED = re.compile(r"bounc", re.IGNORECASE | re.ASCII)              # .search() on every sidecar text
PLAYBOOK_SHEET_HONESTY = "sketch = drawing; example picked by our engine; not a signal; UNMEASURED"   # == build HONESTY == publish_sheet.HONESTY
PLAYBOOK_SHEET_NO_EXAMPLE_TEXT = "no clean real example found in the bars searched"                   # == build NO_EXAMPLE_TEXT
PLAYBOOK_SHEET_TITLE = "📑 Cheat sheet"                     # MINE (🧾 is 'log trade' on 🚩) — HIS CALL 6
PLAYBOOK_SHEET_NOTE = ("Sketch = our drawing, not real prices. Real example = 5-min bars we already store — AKAN and past "
                       "replay, winner and multi-day runner days — picked by the film's own engine for a clear picture; "
                       "the picture stops at the firing bar. Rules and numbers are ours; her pages are cited. Coulling's "
                       "book is on Gajjala's reading list, not his rules. Not a signal. UNMEASURED.")        # (C5)
PLAYBOOK_SHEET_LEGEND = ("line = mean volume of the 20 prior bars · vol Nx = volume / that mean · "
                         "ringed = the bars our rule reads")       # first phrase verbatim from vpa_draw.py:405 (C1: legend is HTML)
PLAYBOOK_SHEET_COLUMNS = (("text", "sign · our rule (numbers MINE) · page"), ("sketch", "sketch"),
                          ("example", "real example"))     # the film's three column words in one cell + the two pictures
PLAYBOOK_SHEET_WHOLE_WORDS = "🖼 whole table"
PLAYBOOK_SHEET_EXAMPLE_WORDS = "{ticker} · {wd} {date} · {tf} · {start}–{end} ET · vol {vr}x · {source}"   # (C5)
PLAYBOOK_SHEET_ALT_WORDS = {"sketch": "sketch (a drawing): {sign}", "example": "real example: {sign} — {text}",
                            "table": "{heading} — whole table"}
PLAYBOOK_SHEET_HEADERS = {"Content-Encoding": "identity",   # the GZipMiddleware trap (== VIDEO_HEADERS)
                          "Cache-Control": "private, no-transform",   # Cloudflare never caches `private` (owner gate)
                          "X-Content-Type-Options": "nosniff"}
