"""🚩 GG5 byte identity across the 1-minute variant build (BUILD_SPEC27 §4 WP-A step 0, 2026-10-27).

Ajay 2026-10-27: "Can you create a new page, I would like you to do the same logic of Gajjalas but on 1 min candles
please." The 1-minute page parametrizes the SAME pipeline by a `Variant`; today's 🚩 Gajjala's tab (GG5) must keep
every stored and served byte. This file was written and its fixtures captured on the UNTOUCHED tree (origin/main
4744b1b5) BEFORE any variant edit:

  tests/fixtures/gajjala/gg5_writes_2026_10_27.json — every write two real `run.run_pass` make on a recording fake
      store (collection, op, _id, body; datetimes ISO; the lease's uuid token and pid masked, and so is a stamp the
      code takes off the WALL clock — the A+ claim's `claimed_at`, the daily doc's `at` — "<wall>"), in LIVE and SHADOW mode,
      plus every payload the injected senders were handed and every /alerts row the recorders got.
  tests/fixtures/gajjala/gg5_board_2026_10_27.json — `tab.build` of all ten subs (owner=True) over each store.

The day: the tests/test_gajjala_run.py fixture — GGA forming a Bull Flag at 10:31 (one 🧠 potential), the same flag
broken at 10:41 (one A+); GGB truncated before its break bar (forming, its last bar old); NOPE never qualifies.

A moved GG5 byte is a BUG, never a regen. Recipe (the untouched tree only; a dated regen below, each for a 🚩 change
by his word, is the only exception):
  GG_WRITE_GOLDEN=1 python -m pytest tests/test_gajjala_variant_gg5_identity.py
Only ever regen through pytest (2026-11-16, 🩳). The golden carries NO short-interest text: the hermetic build has no
Mongo handle (conftest refuses MongoClient), so every si key is None and si_fault_text is the fault sentence. A regen
that ever reaches a real store writes GGB's live FINRA chip (a wall-clock-dependent string — 'stale' flips on FINRA's
calendar) and the NEGATIVE in test_gg5_board_is_byte_identical fails before the byte pin drifts.

Dated regens (each a 🚩 change by his word, the diff verified key-for-key; the WRITES golden moved ONCE, 2026-11-10,
wording only; every other entry is the BOARD golden alone):
  2026-11-09 ~10:30 ET — Ajay "Ok sort any stocks by volume on all Gajjala's charts" / "The ones I am reporting they are
  not on Fidelity put them at the bottom": `broker_flags.order_text` on every owner board + `order_note` on every setup sub
  and the 🧠 sub (tab.VOL_ORDER_TEXT / RS / HF / POT). No tile moved (the fixture day has one card per sub).
  2026-11-10 — Ajay "please use common vocabuluary like volume dried" / "not jus k3 please up date what he means in
  simple terms acroos k1 to k10": plain words on every rule row, reason and knob. BOARD and, for the first time,
  WRITES regenerated (WRITES alone, with `-k test_gg5_writes_are_byte_identical`); wording only. Every differing leaf
  is a string under label / value / need / reason / why / first_reason / state_label / grade_label / text / body,
  plus the 🧠 sub's title at subs/<n>/title (BOARD only); `_recipe` byte-equal. WRITES = 302 leaves (label 96,
  need 100, value 80, reason 20, first_reason 4, body 2), byte-equal to a scratch render made before the regen. His
  word covers the WORDS; the WRITES regen itself was not put to him as a question
  (docs/gajjala/plain_words_2026_11_10.md: Goldens, Open HIS CALLs #1).
  2026-11-11 — Ajay "Also apply your proposal too." / "…show me stages with time stamps" / "Here is how he enters please
  tell me to enter based on this": BOARD and, for the second time, WRITES regenerated (by BEHAVIOUR this time).
  BOARD = 790 leaves: added `stages`, `plan_text`, `chips.vol_dried`, `push_break` {mode, text}, 🧠 row `brk_text`,
  ☀️ `day2` (null on the fixture day); changed `push_potential.text`, 🧠 `pushed_n` 3 -> 1 and two rows' `push_text`
  "sent" -> "held: this name already rang today" (one 🧠 ring per name); the two GGA 🧠 🏁 rows that were 🔁
  duplicates are gone (they no longer ring), so categories/kinds 4 -> 2 and dup_counts 2 -> 0. WRITES = 228 leaves:
  added counts `building_held` / `name_held`, `last.session_volume` on every tracker upsert and two `name_rang` holds
  per mode; removed those two ids' claim + settle + send; `potential.pushed` 3 -> 1. Full key-for-key diff was checked
  before the regen was kept; the WRITES move is flagged to him (docs/gajjala/proposals_applied_2026_11_11.md).
  2026-11-11 (later) — Ajay "Sort by relative volume, and closer to the EMA." / "This filter is needed for EMA Kiss
  atleast": BOARD only (WRITES byte-identical — the fixture loader has no 50-session average, so no ctx `rvol` is
  written). BOARD = 8 leaves, all on the 💋 sub, both modes: `kiss_fly/order_note` VOL_ORDER_TEXT -> tab.KF_ORDER_TEXT
  ["rvol_first"] (2 changed); `kiss_fly/kiss_filter` = tab.kiss_filter_block() (2 added); `kiss_now` false on each of
  the two 💋 tiles (4 added). No tile reordered, no "Rel volume" stat, `list_note` still null, every other sub
  byte-equal (docs/gajjala/kiss_rvol_sort_2026_11_11.md).
  2026-11-12 — Ajay "Most of our potentials are not having breakout, please write that on them": BOARD only (WRITES
  byte-identical — breakout_state.tag runs in tab.build, never in the pass). BOARD = 20 leaves, all ADDED, all the one
  key `breakout` (state no_break_yet on all 20; 0 changed, 0 removed): per mode `gajjala.breakout` on 6 tiles (🧠 2,
  ➖ 2, 🚩 Bull Flag 1, 💋 1 — the forming GGB / GGA reads) and `breakout` on 4 of the 🧠 sub's today 📈 rows. NEGATIVE: the
  GGA A+ card (break bar = the latest bar) and the 💋 GGA partial carry no key. Same check on the FE fixtures by their
  own `-k golden` recipes: 1m board 7, potential 16 (no_break_yet 15, no_break 1), on_open 2 — `breakout` only
  (docs/gajjala/no_breakout_2026_11_12.md).
  2026-11-12 — Ajay "Can you show me green on these tabs some indicators to show be which ones have best potential
  entries right now … an Indicator or new tickers with in last 30 mins like blinkers or something would be nice":
  BOARD only (WRITES byte-identical — display only, nothing written). BOARD = 310 leaves, ALL ADDED, none changed or
  removed: `entry_marks` on all 20 boards (12 leaves each: subs.bull_flag + subs.potential, green {n, label, title} +
  new {n, until, title}) and `new_mark` {kind, at_et, until, text, title} on 14 tiles (🚩 GGA aplus 10:40 / GGB ready
  10:41, 🧠 GGB armed 10:41, ➖ / 💋 GGA + GGB "listed" — card only) in each mode. plan_text, subs, counts and tile
  order byte-equal (docs/gajjala/entry_marks_2026_11_12.md).
  2026-11-15 — Ajay "yes" to "do you want a 'choppy day' label on the Gajjala tab now, just as information?": BOARD
  only (WRITES byte-identical — the day read is GG5's ONE state doc, written by its own pass step, never a WRITES
  scenario; the fixture stores carry no such doc). BOARD = 374 leaves, ALL ADDED, none changed or removed: the one
  key `day_read` on all 22 boards (both modes), each the `absent` block of chart_maps/gajjala/day_read.served_block
  (no doc on file). Same check on the FE fixtures by their own `-k golden` recipes: 1m board 51 (3 absent), on_open 51
  (3), potential 34 (2), track_record 51 (3); Luk golden 3 (`day_read: null` — the test build is not the owner)
  (docs/chart_maps/gajjala_day_read_2026_11_15.md).
  2026-11-15 — Ajay "There is a concept of 3 bases and climax run can you bake that in to the app please" / "I need
  that tracked in to Gajjala's"; the WRITES move put to him (HIS CALL #12) and answered "Yes, record it". BOARD and,
  for the third time, WRITES regenerated (WRITES alone with `-k test_gg5_writes_are_byte_identical`, BOARD alone with
  `-k test_gg5_board_is_byte_identical`). ALL ADDED, 0 changed, 0 removed. WRITES 5595 -> 5689 leaves (+94):
  `run_bases` {version, frame, from, until, restart, depth_floor, as_of_bar_t, runs, n, forming, state} on the three
  read docs per mode (90 leaves; n 0, state running on the fixture day) and `run_base_n` 0 + `run_base_forming` false
  on the A+ claim's $setOnInsert per mode (4). BOARD 12361 -> 12375 leaves (+14): the ONE 📓 Not built item appended
  last (section 13, item 12) per mode — no card carries `run_bases` / `ellipses` (no base on the fixture day). Same
  check on the on_open FE fixture by its `-k golden` recipe: 2128 -> 2135 (+7, the 📓 item)
  (docs/gajjala/run_bases_2026_11_15.md).
  2026-11-15 — Ajay "On All of the charts and also the tabs I need a new blinker to show me EMA uptrends 9 crossing over
  21 EMA please.." / "Or atleast closing in on other tabs for me" (🔀 blinker, SPEC blinker §3.4 WP-B): BOARD only (WRITES
  byte-identical — the block is read at serve time off the stored curves, nothing written). BOARD 12375 -> 12687 leaves
  (+312), ALL ADDED, 0 changed, 0 removed: `ema_blink` on every card (240 leaves — 16 cards, crossed_up on all 16 on the
  fixture day) and, on the five setup subs + 🧠 per mode, `sorts` (48), `sort` "default" (12) and `ema_blink_info` (12).
  No tile reordered, no `order_note` moved (the blink sort is opt-in). Same check on the FE fixtures by their own
  `-k golden` recipes: 1m board 2119 -> 2191 (+72), on_open 2135 -> 2177 (+42), potential 3355 -> 3378 (+23, 11 cards
  `ema_blink: null` — no finite 9 EMA on that fixture), track_record unchanged (🏁 carries no card)
  (docs/chart_maps/ema_blink_2026_11_15.md).
  2026-11-16 — Ajay (screenshot of the 📋 table) "Add a short interest colume fo this table when available": BOARD only
  (WRITES byte-identical, sha1 6093b1ab… — the table is build-only, never run_pass). BOARD = 56 leaves, ALL ADDED, 0
  changed, 0 removed, every one under <mode>/all_strategies/table: the head {key si, label "Short interest"} LAST (2),
  si_text / si_title / si_stale / si_asof = null on all 6 rows (24), si_head_title + si_fault_text (2) — per mode. The 1-minute
  golden does not move (it builds no table) (docs/gajjala/all_table_short_interest_2026_11_16.md).
  2026-11-17 — Ajay "Also the graphs in the videos are so clear like I can easily identify the trend" / "Why aren't our
  regular ones like that", then "Yes to all defaults" (the 04:00 → close clock axis on EVERY 🚩 5-min and 🧪 card, reusing
  gajjala_watch.build.axis — tab.card_axis): BOARD only (WRITES byte-identical, sha1 6093b1ab… — display only, nothing
  written; the 1-minute golden byte-identical, sha1 b22927f7… — GG1 serves no axis). BOARD 12831 -> 13487 leaves (+656),
  ALL ADDED, 0 changed, 0 removed, every one under …/tiles/<n>/axis: the one key `axis` (41 leaves, slots 144, to_et
  16:00) on the 16 setup / 🧠 tiles — 2 per sub on bull_flag, horizontal_fade, kiss_fly and potential, both modes (the
  spec's "8" counted sub boards, not tiles). The golden's reversal_squeeze / premarket / postmarket subs hold 0 tiles, so
  ☀️ 🌙 🎾 are covered by tests/test_gajjala_card_axis_2026_11_17.py, not by this golden. No tile reordered; order_key,
  counts and sorts byte-equal (the same file builds the board with card_axis off and pins equality minus `axis`). Same
  check on the FE fixtures by their own `-k golden` recipes, `axis` ADDED only: on_open 2177 -> 2261 (+84, 2 tiles),
  potential 3378 -> 3884 (+506, 11 tiles) (docs/gajjala/video_view_2026_11_17.md).
  2026-11-17 (later) — Ajay "Push new Apluses immediately in to watch list and an alert for me please Missed AKAN and GP":
  the A+ push title leads 🎯 A+ and its url opens the 👀 Watch (alerts.compose TITLE_TEXT / ENTRY_URL). WRITES alone
  regenerated (`-k test_gg5_writes_are_byte_identical`), for the fourth time, WORDING ONLY: 5492 leaves before and after,
  4 CHANGED, 0 added, 0 removed — the A+ payload's `title` ("🚩 GGA · Bull Flag A+ entry" -> "🎯 A+ · GGA · 🚩 Bull Flag")
  and `url` ("/chart-maps?tab=gajjala&sub=bull_flag&focus=GGA" -> "/chart-maps?tab=gajjala_watch&focus=GGA") at
  live/sent/1/0/1 (the payload the live sender was handed) and at the shadow claim's $setOnInsert/would_push (writes/29);
  body / items / tag / kind byte-equal. sha1 6093b1ab… -> 7d857dc9…. BOARD byte-identical (the board serves no compose
  title) (docs/gajjala/aplus_push_title_watch_2026_11_17.md).
  2026-11-18 — Ajay "Do we still capture divergence alerts? Can you add a tab for in in Gajjals 5 min please" / "yes
  should do a track recird fir the divergence aftger EMA 9 Cross over bullish" (🧨 Divergence sub, SPEC REV 2 §4 WP-B):
  BOARD only, by `-k test_gg5_board_is_byte_identical` (WRITES byte-identical, sha1 7d857dc9… — the pass hook is
  Deps-gated and make_deps passes none; the 1-minute golden byte-identical — GG1's strip omits 🧨). BOARD 13487 -> 14351
  leaves: 864 ADDED, 440 CHANGED, 0 removed, every one under `subs` or the new board: ("divergence", "🧨", "Divergence")
  inserted at subs/6 on every board (count 0 — no record on the fixture store), so the old subs/6..10 shift to 7..11 (the
  440 changed leaves are that shift, key / emoji / label / count / title) and subs/11 is new; plus each mode's new
  `divergence` board (its `divergence` block = the empty shape: n_today 0, no tile, no chartless, the 🏁 fold with 0
  rows; `tiles` []). Dropping `subs` and the new board, the old and new files are IDENTICAL (checked by script). Same
  check on the FE fixtures by their own `-k golden` recipes, `subs` ONLY (the 🧨 entry at index 6): on_open 2261 -> 2276
  (+15, 60 shifted), potential 3884 -> 3894 (+10, 44 shifted), track_record 2877 -> 2892 (+15, 57 shifted)
  (docs/gajjala/divergence_sub_2026_11_18.md).
  2026-11-24 — Ajay "I need a common place to see all the potnetials from all tabs" / "I mean all Gajjala's tabs" (🧠 from
  every tab, SPEC potall REV 2 §4 WP be-potall step 5): BOARD only, by `-k test_gg5_board_is_byte_identical` in the
  hermetic container (WRITES byte-identical — pot_all is build-only, nothing written). BOARD 15289 -> 15349 leaves, 60
  ADDED, 0 changed, 0 removed, every one under <mode>/potential/all_potentials (30 per mode: one row, GGA 🚩 "✅ broke
  10:41" off its tracker A+ step, carded → href; title / order_text / rule_text / live true / as_of_text / counts). No
  other sub, tile, track or watch byte moved (docs/gajjala/potentials_all_tabs_2026_11_24.md).
  2026-11-27 — Ajay "Can you update them please.. find calmer and better setups.." / "I want to make sure we are finding
  similar setups to Gajjala" (🧘 GG-like calm check, SPEC gglike §4 WP main-session; the regen is the spec's HIS CALL #14
  default, ADDED leaves only): BOARD and, for the fifth time, WRITES regenerated (`-k "test_gg5_writes_are_byte_identical
  or test_gg5_board_is_byte_identical"`, hermetic conftest). ALL ADDED, 0 changed, 0 removed — every added leaf under a
  `gg_like` / `gg_like_split` key (diffed leaf-for-leaf against the pre-regen files before keeping them). WRITES 5689 ->
  6337 leaves (+648): `gg_like` on the three gajjala_reads replace_one docs per mode (278), on the A+ claim's
  $setOnInsert (23) and on the 🧠 tracker's $set.push (23) per mode. BOARD 15625 -> 16393 leaves (+768): `gajjala.gg_like`
  on the 16 card tiles (bull_flag / horizontal_fade / kiss_fly / potential × 2 tiles × 2 modes; 61-62 leaves each), the
  board `gg_like` on the six setup + 🧠 subs per mode (19 each), `gg_like` on the 🏁 track_record day rows (12) and A+ rows
  (6) and the 🏁 `gg_like_split` (5) per mode. Same check on the FE fixtures by their own `-k golden` recipes, `gg_like` /
  `gg_like_split` ADDED only: 1m board 2206 -> 2207 (+1, `gg_like_split` null — GG1 serves no split), on_open 2326 -> 2425
  (+99), potential 3967 -> 4351 (+384), track_record 2928 -> 2943 (+15) (docs/gajjala/gg_like_2026_11_27.md).
  2026-11-28 — Ajay "Create a new tab for POC and track it please.. Track them on the SI tab stocks only.." (🎯 POC tracker,
  SPEC sipoc §5.4): BOARD only, by `-k test_gg5_board_is_byte_identical` (WRITES byte-identical, sha1 a3fd897e…). BOARD
  16393 -> 17123 leaves: 730 ADDED, 588 CHANGED, 0 removed — 728 under `subs` (("poc", "🎯", "POC") at subs/9, count None;
  the old subs/9.. shift) and 590 = each mode's new `poc` board (the empty block: no record on the fixture store, no
  clock string). Dropping `subs` and `poc`, the old and new files are IDENTICAL (checked by script). FE fixtures by their
  own `-k golden` recipes, `subs` ONLY: on_open 2425 -> 2440, potential 4362 -> 4372, track_record 2943 -> 2958
  (docs/gajjala/poc_tracker_2026_11_28.md).
  2026-11-30 — Ajay "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for
  example.. I need special attention on such stocks..." (🔊 loud Mac alerts, SPEC loudmac REV 2 §4 WP-1): WRITES alone
  regenerated, for the sixth time (`-k test_gg5_writes_are_byte_identical`), DELIVERY ONLY. PIN MOVED 2026-11-30: 3
  ADDED, 0 changed, 0 removed — `requireInteraction: true` at live/sent/1/0/1, live/sent_potential/0/0/1 and
  shadow/sent_potential/0/0/1 (the payloads the injected senders were handed; GGA is a Bull Flag). Every `writes` leaf
  byte-identical — the flag is added at the send call, never in compose, so the shadow claim's `would_push` keeps its
  bytes. sha1 a3fd897e… → c9822f65…. BOARD byte-identical. RECIPE unchanged (docs/gajjala/loud_mac_alerts_2026_11_30.md).
  2026-12-10 — Ajay "Gajjalas has a minium of 50c limit" (GG S8 19:12; SCAN_MIN_PRICE 0.10 → 0.50): BOARD ONLY
  regenerated (`GG_WRITE_GOLDEN=1`). 17113 leaves before and after; 6 changed, all strings: the Scanner knob text
  "$0.10–$100" → "$0.50–$100" and its provenance, and U2's contradicted text, in live and shadow. WRITES byte-identical
  (docs/gajjala/scan_floor_50c_2026_12_10.md).
"""
from __future__ import annotations

import copy
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import run as RUN
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from tests.test_gajjala_run import NOW, PREV, PRIOR_1M, S, TODAY_1M, T1, at, make_deps, snap_row
from tests.gg_feed_pin import feed_pinned
from tests.test_gajjala_store import FakeColl

FIX = Path(__file__).resolve().parent / "fixtures" / "gajjala"
WRITES = FIX / "gg5_writes_2026_10_27.json"
BOARD = FIX / "gg5_board_2026_10_27.json"
RECIPE = "GG_WRITE_GOLDEN=1 python -m pytest tests/test_gajjala_variant_gg5_identity.py (untouched tree only)"
MASK = {"token": "<token>", "pid": "<pid>"}
MODES = ("live", "shadow")
WALL_WINDOW = timedelta(hours=1)                                # the fixture day is 2026-10-13 — never inside it
SUB_KEYS = tuple(k for k, _e, _l in GC.SUBS)


@pytest.fixture(autouse=True)
def _no_override(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


class RecColl(FakeColl):
    """A FakeColl that logs every write (before applying it) into a shared list."""

    def __init__(self, name, log_):
        super().__init__()
        self.name, self.log = name, log_

    def _rec(self, op, **body):
        self.log.append({"coll": self.name, "op": op, "body": copy.deepcopy(body)})

    def update_one(self, q, upd, upsert=False):
        self._rec("update_one", q=q, upd=upd, upsert=upsert)
        return super().update_one(q, upd, upsert=upsert)

    def replace_one(self, q, doc, upsert=False):
        self._rec("replace_one", q=q, doc=doc, upsert=upsert)
        return super().replace_one(q, doc, upsert=upsert)

    def find_one_and_update(self, q, upd, upsert=False):
        self._rec("find_one_and_update", q=q, upd=upd, upsert=upsert)
        return super().find_one_and_update(q, upd, upsert=upsert)

    def create_index(self, spec, **kw):
        self._rec("create_index", spec=list(spec), kw=kw)
        return super().create_index(spec, **kw)


def _plain(o):
    if isinstance(o, dict):
        return {str(k): (MASK[k] if k in MASK else _plain(v)) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_plain(v) for v in o]
    if isinstance(o, (set, frozenset)):
        return sorted(_plain(v) for v in o)
    if isinstance(o, datetime):
        aware = o if o.tzinfo else o.replace(tzinfo=timezone.utc)
        if abs(aware - datetime.now(timezone.utc)) < WALL_WINDOW:   # a wall-clock stamp, not the fixture's clock
            return "<wall>"
        return o.isoformat()
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, float) and o != o:
        return "NaN"
    if isinstance(o, str) and len(o) >= 19 and o[4:5] == "-" and o[10:11] == "T":
        try:
            return _plain(datetime.fromisoformat(o))                # an ISO stamp stored as a string (the A+ claim)
        except ValueError:
            return o
    if o is None or isinstance(o, (str, int, float, bool)):
        return o
    return repr(o)


def _dump(obj) -> str:
    return json.dumps(_plain(obj), indent=1, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"


def _load(sym, day):
    if day == PREV:
        return PRIOR_1M.copy()
    if sym == "GGB":                                            # truncated before the break bucket (10:30 ET)
        cut = datetime(2026, 10, 13, 14, 30)                    # naive UTC = 10:30 ET
        return TODAY_1M[TODAY_1M.index < cut].copy()
    return TODAY_1M.copy()


def scenario(mode: str, monkeypatch):
    """Two real passes on one recording store: 10:31 (GGA forming → 🧠) and 10:41 (GGA A+, GGB forming)."""
    monkeypatch.setattr(GC, "GAJJALA_PUSH_MODE", mode)
    log_: list = []
    st = ST.GajjalaStore(colls={n: RecColl(n, log_) for n in ST.ALL})
    assert st.upsert_potential(ST.potential_key(S, "SEED", "kiss_fly"),          # the D9 join rule stays out
                               {"date": S.isoformat(), "symbol": "SEED", "setup": "kiss_fly"}, {"at": at(4, 6)})
    out = {"passes": [], "sent": [], "sent_potential": [], "status": [], "status_potential": []}
    for now, rows in ((T1, {"GGA": snap_row(11.2, 8.0, when=at(10, 30))}),
                      (NOW, {"GGA": snap_row(11.2, 8.0), "GGB": snap_row(11.0, 8.0), "NOPE": snap_row(1.0, 0.95)})):
        deps, _snap, send, status = make_deps(rows=rows, load=_load)
        res = RUN.run_pass(now, store=st, deps=deps)
        out["passes"].append(res)
        out["sent"].append([list(a) for a, _k in send.calls])
        out["sent_potential"].append([list(a) for a, _k in deps.send_potential.calls])
        out["status"].append([list(a) for a, _k in status.calls])
        out["status_potential"].append([list(a) for a, _k in deps.record_potential_status.calls])
    out["writes"] = log_
    return st, out


def writes_text(monkeypatch) -> tuple:
    stores, doc = {}, {"_recipe": RECIPE}
    for mode in MODES:
        st, out = scenario(mode, monkeypatch)
        stores[mode] = st
        doc[mode] = out
    return stores, _dump(doc)


def board_text(stores) -> str:
    now = at(10, 42)
    doc = {"_recipe": RECIPE}
    with feed_pinned():                     # 2026-11-11: push_break's feed word is env / socket dependent — pinned
        for mode, st in stores.items():
            doc[mode] = {k: GT.build(k, now=now, store=st, owner=True) for k in SUB_KEYS}
    return _dump(doc)


def _check(path: Path, text: str) -> None:
    if os.environ.get("GG_WRITE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert path.exists(), f"missing {path.name} — run: {RECIPE}"
    assert path.read_text(encoding="utf-8") == text, f"a GG5 byte moved in {path.name} — a BUG, never a regen"


def test_gg5_writes_are_byte_identical(monkeypatch):
    stores, text = writes_text(monkeypatch)
    _check(WRITES, text)
    doc = json.loads(text)
    live = doc["live"]
    assert any(w["coll"] == ST.ALERTS for w in live["writes"])                   # the A+ claim was exercised
    assert any(w["coll"] == ST.POTENTIALS for w in live["writes"])               # and the 🧠 tracker
    assert live["sent"][1] and live["sent_potential"][0]                          # LIVE rang both kinds
    assert doc["shadow"]["sent"] == [[], []]                                      # NEGATIVE: shadow never rang an A+
    # NEGATIVE: GG5 never writes a 1-minute collection. 2026-10-27 (critic finding 6): RecColl is injected under the
    # LOGICAL name, so the `writes` filter alone could never fail — the PHYSICAL name each logical name resolves to on
    # the scenario stores (and on a bare GG5 store) is what proves it.
    for m, st in stores.items():
        assert st.variant is V.GG5, m
        for n in ST.ALL:
            assert st.physical(n) == n, (m, n)
            assert not st.physical(n).startswith("gajjala_1m"), (m, n)
    bare = ST.GajjalaStore(colls={})
    assert [bare.physical(n) for n in ST.ALL] == list(ST.ALL)
    # the check can fail: the 1-minute store resolves its OWN names under its prefix
    assert all(ST.GajjalaStore(colls={}, variant=V.GG1).physical(n).startswith("gajjala_1m") for n in ST.OWN)
    assert not [w for m in MODES for w in doc[m]["writes"] if w["coll"].startswith("gajjala_1m")]


def test_gg5_board_is_byte_identical(monkeypatch):
    """REGENERATED 2026-11-13 (📋 All strategies, SPEC REV 2 §4 WP-A step 5, the recipe): the key-for-key diff = every
    board's `subs` gains the 📋 entry FIRST (count = the five setup subs' cards, 6 on this fixture day) and each mode
    gains the `all_strategies` board (its `table`, 6 rows). Dropping those two, the old and new files are IDENTICAL —
    no tile byte moved. The WRITES golden is byte-identical (sha1 54ab4af3…, unchanged by the regen).
    REGENERATED 2026-11-16 (🩳 Short interest column, SPEC REV 2 §4 WP-A step 3): 56 leaves ADDED under
    <mode>/all_strategies/table only (the `si` head LAST, the four si keys null on every row, si_head_title,
    si_fault_text), 0 changed, 0 removed; WRITES byte-identical. The golden carries NO
    short-interest text: the hermetic build has no Mongo handle (conftest refuses MongoClient), so every si key is None
    and si_fault_text is the fault sentence. A regen that ever reaches a real store writes GGB's live FINRA chip (a
    wall-clock-dependent string — 'stale' flips on FINRA's calendar) and this NEGATIVE fails before the byte pin
    drifts.
    REGENERATED 2026-11-18 (🌱 Diverging after 🧨, docs/gajjala/diverging_sub_2026_11_18.md, SPEC §4 WP-A step 5):
    584 leaves ADDED (464 = each mode's new `diverging` board — count 0 on this fixture day, `bars_text` served since
    the two stored tiles end on different bars; 120 = the 🌱 chip in every other board's `subs`), 480 CHANGED (the
    `subs` entries from index 7 on shift one slot), 0 removed. Dropping every `subs` and every `<mode>/diverging`, the
    old and new files are IDENTICAL — no tile byte moved. WRITES byte-identical (sha1 7d857dc9…, no regen).
    REGENERATED 2026-11-23 (🩳 High SI after 🌱, docs/gajjala/high_si_sub_2026_11_23.md, SPEC highsi §4 WP be-sub; Ajay
    "Can you create a tab similarly like Divergent with high charging tested, SHO tag, and low floats similar to what
    we've done in Divergent tab under Gazilla?"): BOARD 14935 -> 15507 leaves, 572 ADDED, 546 CHANGED, 0 removed — 840
    under `subs` (the 🩳 chip inserted at subs/8 on every board, count None: the hermetic build has no Mongo handle, so the
    ONE short-interest read faults; the old subs/8.. shift one slot) and 278 = each mode's new `high_si` board (its
    `high_si` block None, `tiles` [], empty_note = high_si.FAULT_TEXT). Dropping every `subs` and every `<mode>/high_si`,
    the old and new files are IDENTICAL (checked by script). WRITES byte-identical (sha1 7d857dc9…, no regen). The mode
    flip (HIGH_SI_CROSS_PUSH_MODE) moves NO leaf here: the hermetic 🩳 block is the fault shape (no title / push_text).
    REGENERATED 2026-11-24 (💧 Armed, volume dried — Ajay "Can you send me notification of volume dried please.."; SPEC voldry REV 2 §4 WP be-engine step 5, by the
    RECIPE `-k test_gg5_board_is_byte_identical`): BOARD 15233 -> 15289 leaves, 56 ADDED, 0 changed, 0 removed — the
    one key `push_vol_dried` on all 28 boards (both modes) = {mode "live", text "💧 Volume dried: none in the last 10
    sessions · UNMEASURED"}: the recording fake's alerts coll ANSWERS the find (no GGD record on file), so the block is
    the "none" text, not null. WRITES byte-identical (sha1 7d857dc9…, no regen — run.Deps().vol_dried is None).
    REGENERATED 2026-12-03 (📋 one row per name — Ajay "Like it was in Bull, then in EMA then in Horizintal Fade and then
    Tennis ball and such but just need one with time stamp.. Its burying others"; SPEC allone REV 2 §4 WP be-names, by the
    RECIPE `-k test_gg5_board_is_byte_identical`): BOARD 17177 -> 17411 leaves, 234 ADDED, 0 changed, 0 removed — every
    added leaf under <mode>/all_strategies/table/names (2 names · 6 cards: GGA lead 🚩 under GG / volume and ➖ under
    nearest, GGB 🚩 under all three) or <mode>/all_strategies/table/names_fault_text (null). `rows` equal to the HEAD
    rows key for key (checked by script against `git show HEAD:`). WRITES byte-identical (no regen). The body-close
    board (gg5_board_body_close_2026_12_01.json) took the same 234 added leaves by its own recipe."""
    stores, _t = writes_text(monkeypatch)
    text = board_text(stores)
    _check(BOARD, text)
    doc = json.loads(text)
    for mode in MODES:
        assert set(doc[mode]) == set(SUB_KEYS) and len(SUB_KEYS) == 15           # WIDENED 2026-11-13 — 📋 first; 2026-11-18 — 🧨 after 🎾; WIDENED 2026-11-18 — 🌱 Diverging after 🧨; WIDENED 2026-11-23 — 🩳 High SI after 🌱; WIDENED 2026-11-28 — 🎯 POC after 🩳
        for k, b in doc[mode].items():
            assert b["tab"] == "gajjala", k
            assert "variant" not in b, k                                          # NEGATIVE: GG5 serves no variant block
    assert "gajjala_1m" not in text and "tab=gajjala_1m" not in text              # NEGATIVE
    # NEGATIVE 2026-11-16 (🩳): the golden carries no short-interest text — no SI handle in the hermetic build
    from chart_maps.gajjala import all_table as TBL
    for mode in MODES:
        table = doc[mode]["all_strategies"]["table"]
        assert table["rows"], mode
        for r in table["rows"]:
            assert all(r[k] is None for k in TBL.SI_KEYS), (mode, r["symbol"])
        assert table["si_fault_text"] == TBL.SI_FAULT_TEXT, mode
        assert table["si_head_title"] == TBL.SI_HEAD_TITLE, mode
        assert table["heads"][-1] == {"key": "si", "label": "Short interest"}, mode
    # NEGATIVE 2026-11-23 (🩳 High SI): no SI handle in the hermetic build → the 🩳 board is the fault shape, the chip
    # prints no number, and no other board carries a `high_si` key
    from chart_maps.gajjala import high_si as HS
    for mode in MODES:
        hb = doc[mode][GC.HIGH_SI_SUB]
        assert hb["high_si"] is None and hb["tiles"] == [] and hb["empty_note"] == HS.FAULT_TEXT, mode
        for k, b in doc[mode].items():
            chip = next(s for s in b["subs"] if s["key"] == GC.HIGH_SI_SUB)
            assert chip["count"] is None and chip["emoji"] == "🩳", (mode, k)
            if k != GC.HIGH_SI_SUB:
                assert "high_si" not in b, (mode, k)
