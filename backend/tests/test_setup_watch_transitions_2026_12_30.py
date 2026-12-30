"""🔔 The setup watch — transitions.py (spec W2, 2026-12-30): per-feed baselines, new names, potentials. Pure functions over
synthetic docs; the multi-feed fault cases run through run.after_pass over in-memory stores (made-up tickers).
NEGATIVES throughout."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as GS
from chart_maps.setup_watch import classify as CL
from chart_maps.setup_watch import constants as WC
from chart_maps.setup_watch import transitions as TR

ET = ZoneInfo("America/New_York")
DAY = "2026-12-30"


def at(hms: str, day: str = DAY) -> datetime:
    return datetime.fromisoformat(f"{day}T{hms}").replace(tzinfo=ET)


def screens(leader=(), potent=(), pending=()):
    def row(s):
        return {"symbol": s, "daily_pending": s in pending}
    return {"premarket": [], "leader": [row(s) for s in leader], "potent": [row(s) for s in potent]}


def gg_reads(**since):
    return [{"symbol": s, "listed": {"since": d}} for s, d in since.items()]


class Lists:
    """The list feeds over several passes, the way run.py drives the pure functions."""

    def __init__(self):
        self.blocks, self.on_file, self.fired = {}, {}, []

    def step(self, hms, *, luk=None, gg=None, boot=False, land=True):
        now = at(hms)
        luk_m, gg_m = (TR.luk_members(luk) if luk else None), (TR.gg_members(gg, DAY) if gg else None)
        reasons = {f: TR.feed_reason(self.blocks.get(f), src_at=now, boot_changed=boot)
                   for f, m in (("luk_list", luk_m), ("gg_list", gg_m)) if m}
        evs, adds = TR.member_events(luk_m, gg_m, self.blocks, reasons, self.on_file, session_iso=DAY, now=now,
                                     at=now + timedelta(seconds=12), snapshot_at=now)
        for e in evs:
            self.on_file[e["_id"]] = e
        for _id, tag in adds:
            self.on_file[_id]["lists"][tag] = hms[:5]
        if luk_m:
            r = reasons["luk_list"]
            self.blocks["luk_list"] = TR.next_block(self.blocks.get("luk_list"), src_at=now, now=now, reason=r,
                                                    present=set(luk_m[0]) | (luk_m[1] if r else set()), unscreened=luk_m[1])
        if gg_m:
            self.blocks["gg_list"] = TR.next_block(self.blocks.get("gg_list"), src_at=now, now=now,
                                                   reason=reasons["gg_list"], present=gg_m[0])
        got = [e["symbol"] for e in evs]
        self.fired += got
        return evs, adds


# ── new names ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_first_list_is_the_starting_list_and_the_same_list_again_adds_nothing():
    w = Lists()
    assert w.step("09:36:09", luk=screens(["AAA", "BBB"]))[0] == []
    assert w.step("09:41:09", luk=screens(["AAA", "BBB"]))[0] == [] and w.fired == []


def test_one_new_screened_name_is_one_event_and_a_return_is_none():
    w = Lists()
    w.step("09:36:09", luk=screens(["AAA"]))
    evs, _ = w.step("09:41:09", luk=screens(["AAA", "NEW"]))
    assert [e["_id"] for e in evs] == ["MEM:2026-12-30|NEW|list|new"] and evs[0]["lists"] == {"luk_leader": "09:41"}
    w.step("09:46:09", luk=screens(["AAA"]))
    assert w.step("09:51:09", luk=screens(["AAA", "NEW"]))[0] == []   # NEGATIVE: left and came back
    assert w.fired == ["NEW"]


def test_two_lists_at_once_are_one_event_with_two_tags():
    w = Lists()
    w.step("09:36:09", luk=screens(["AAA"]))
    evs, _ = w.step("09:41:09", luk=screens(["AAA", "NEW"], ["NEW"]))
    assert len(evs) == 1 and set(evs[0]["lists"]) == {"luk_leader", "luk_potent"} and evs[0]["new_on"] == ["luk"]


def test_a_second_board_later_only_adds_its_tag():
    w = Lists()
    w.step("09:36:09", luk=screens(["AAA"]), gg=gg_reads(GGA="2026-12-28"))
    w.step("09:41:09", luk=screens(["AAA", "NEW"]), gg=gg_reads(GGA="2026-12-28"))
    evs, adds = w.step("09:46:09", luk=screens(["AAA", "NEW"]), gg=gg_reads(GGA="2026-12-28", NEW=DAY))
    assert evs == [] and adds == [("MEM:2026-12-30|NEW|list|new", "gajjala")] and w.fired == ["NEW"]
    assert w.step("09:51:09", luk=screens(["AAA", "NEW"]), gg=gg_reads(GGA="2026-12-28", NEW=DAY)) == ([], [])


def test_new_on_both_boards_in_one_pass_is_one_event():
    w = Lists()
    w.step("09:36:09", luk=screens(["AAA"]), gg=gg_reads(GGA="2026-12-28"))
    evs, _ = w.step("09:41:09", luk=screens(["AAA", "NEW"]), gg=gg_reads(GGA="2026-12-28", NEW=DAY))
    assert len(evs) == 1 and evs[0]["new_on"] == ["luk", "gajjala"] and set(evs[0]["lists"]) == {"luk_leader", "gajjala"}


def test_a_gajjala_baseline_name_that_joins_luk_is_one_event():
    w = Lists()
    w.step("09:36:09", luk=screens(["AAA"]), gg=gg_reads(GGA=DAY))
    evs, _ = w.step("09:41:09", luk=screens(["AAA", "GGA"]), gg=gg_reads(GGA=DAY))
    assert [(e["symbol"], e["new_on"]) for e in evs] == [("GGA", ["luk"])]
    assert set(evs[0]["lists"]) == {"luk_leader", "gajjala"}


def test_gajjala_needs_listed_since_today():
    w = Lists()
    w.step("09:36:09", gg=gg_reads(GGA=DAY))
    evs, _ = w.step("09:41:09", gg=gg_reads(GGA=DAY, OLD="2026-12-29", NEW=DAY))
    assert [e["symbol"] for e in evs] == ["NEW"]                      # NEGATIVE: OLD was listed on an earlier day
    assert TR.gg_members([{"symbol": "X"}, {"listed": {"since": DAY}}, None], DAY) == (set(), set())


# ── C1: names nobody screened ────────────────────────────────────────────────────────────────────────────────────
def test_an_unscreened_row_is_counted_once_and_fires_on_the_pass_that_screens_it():
    w = Lists()
    w.step("09:36:09", luk=screens(["AAA"]))
    for hms in ("09:41:09", "09:46:09"):
        assert w.step(hms, luk=screens(["AAA", "ZZZ"], pending=("ZZZ",)))[0] == []
        assert w.blocks["luk_list"]["unscreened"] == ["ZZZ"] and "ZZZ" not in w.blocks["luk_list"]["seen"]
    evs, _ = w.step("09:51:09", luk=screens(["AAA", "ZZZ"]))
    assert [e["symbol"] for e in evs] == ["ZZZ"] and w.blocks["luk_list"]["unscreened"] == []


def test_an_unscreened_name_that_left_stays_counted():
    w = Lists()
    w.step("09:36:09", luk=screens(["AAA"]))
    w.step("09:41:09", luk=screens(["AAA", "ZZZ"], pending=("ZZZ",)))
    w.step("09:46:09", luk=screens(["AAA"]))
    assert w.blocks["luk_list"]["unscreened"] == ["ZZZ"]


def test_NEGATIVE_a_name_waiting_at_the_baseline_never_fires():
    w = Lists()
    w.step("09:36:09", luk=screens(["AAA", "ZZZ"], pending=("ZZZ",)))
    assert w.step("09:41:09", luk=screens(["AAA", "ZZZ"]))[0] == []


def test_NEGATIVE_a_row_that_does_not_say_it_was_screened_was_not():
    doc = {"leader": [{"symbol": "AAA"}, {"symbol": "BBB", "daily_pending": None}, {"symbol": "CCC", "daily_pending": False}]}
    assert TR.luk_members(doc) == ({"CCC": ["luk_leader"]}, {"AAA", "BBB"})
    assert set(TR.luk_tags(doc)) == {"AAA", "BBB", "CCC"} and TR.luk_members(None) == ({}, set())


# ── the baselines ────────────────────────────────────────────────────────────────────────────────────────────────
def test_feed_reason():
    last = at("09:36:09")
    block = {"last_at": last}
    assert WC.CONTINUITY_SEC == 580
    assert TR.feed_reason(None, src_at=last, boot_changed=False) == "first_run"
    assert TR.feed_reason({}, src_at=last, boot_changed=True) == "first_run"
    assert TR.feed_reason(block, src_at=last + timedelta(seconds=580), boot_changed=False) is None
    assert TR.feed_reason(block, src_at=last + timedelta(seconds=581), boot_changed=False) == "gap"
    assert TR.feed_reason(block, src_at=last + timedelta(seconds=300), boot_changed=True) == "restart"


def test_NEGATIVE_names_found_after_a_gap_or_a_restart_never_fire_later():
    for boot, hms in ((False, "09:46:20"), (True, "09:41:09")):
        w = Lists()
        w.step("09:36:09", luk=screens(["AAA"]))
        assert w.step(hms, luk=screens(["AAA", "GAP"]), boot=boot)[0] == []
        assert w.blocks["luk_list"]["baseline_why"] == ("restart" if boot else "gap")
        assert w.step("09:51:09", luk=screens(["AAA", "GAP"]))[0] == []
        assert [e["symbol"] for e in w.step("09:56:09", luk=screens(["AAA", "GAP", "NEW"]))[0]] == ["NEW"]


def test_next_block_keeps_the_baseline_stamp_of_a_normal_read():
    b0 = TR.next_block(None, src_at=at("09:36:09"), now=at("09:36:09"), reason="first_run", present={"A"})
    b1 = TR.next_block(b0, src_at=at("09:41:09"), now=at("09:41:09"), reason=None, present={"B"})
    assert b1["baseline_at"] == b0["baseline_at"] and b1["baseline_why"] == "first_run" and b1["seen"] == ["A", "B"]
    assert b1["last_at"] > b0["last_at"] and "unscreened" not in b1


# ── Luk's other setups ───────────────────────────────────────────────────────────────────────────────────────────
def luk_doc(sym, setup, state, **over):
    read = {"setup": setup, "state": state, "frame": "5m", "trigger": 20.0, "stop": 19.6, "stop_src": "lod",
            "risk_pct": 2.0, "r_usd": 0.4, "lod": 19.6, "entry_bar_t": None, "as_of_bar_t": f"{DAY} 10:05",
            "criteria": []}
    return dict({"symbol": sym, "setups": {setup: read}, "facts": {"adr20_pct": 8.0}, "as_of_bar_t5": f"{DAY} 10:05"},
                **over)


KW = {"session_iso": DAY, "quotes": lambda s: CL.NO_QUOTE, "lists": {}}


def _lp(docs, on_file=(), seen=()):
    return TR.luk_potentials(docs, now=at("10:06:09"), at=at("10:06:21"), on_file={i: {} for i in on_file},
                             seen=set(seen), **KW)


def test_a_luk_potential_is_recorded_once():
    assert _lp([luk_doc("AAA", "pullback_reversal", "none")]) == ([], set())
    docs = [luk_doc("AAA", "pullback_reversal", "forming"), luk_doc("BBB", "inside_day_pdh", "forming")]
    evs, ids = _lp(docs)
    assert [e["_id"] for e in evs] == ["POT:2026-12-30|AAA|pullback_reversal|forming", "POT:2026-12-30|BBB|inside_day_pdh|forming"]
    assert _lp(docs, on_file=ids) == ([], ids) and _lp(docs, seen=ids) == ([], ids)


def test_NEGATIVE_an_opening_range_is_not_a_potential_and_an_aplus_is_not_one_either():
    assert _lp([luk_doc("AAA", "opening_range_high", "forming"), luk_doc("BBB", "pullback_reversal", "aplus")]) == ([], set())


def test_one_unreadable_name_never_stops_the_rest():
    def quotes(sym):
        if sym == "BAD":
            raise ValueError("x")
        return CL.NO_QUOTE
    docs = [None, {"symbol": "NOSETUPS"}, luk_doc("BAD", "pullback_reversal", "forming"),
            luk_doc("OKK", "pullback_reversal", "forming")]
    evs, _ids = TR.luk_potentials(docs, now=at("10:06:09"), at=at("10:06:21"), on_file={}, seen=set(),
                                  **dict(KW, quotes=quotes))
    assert [e["symbol"] for e in evs] == ["OKK"]
    orh = [luk_doc("BAD", "opening_range_high", "forming"), luk_doc("OKK", "opening_range_high", "forming")]
    evs, counts, present = TR.orh_events(orh, now=at("10:06:09"), at=at("10:06:21"), on_file={}, seen=set(),
                                         baseline=False, **dict(KW, quotes=quotes))
    assert [e["symbol"] for e in evs] == ["OKK"] and counts["dup"] == 0 and len(present) == 2


# ── Gajjala's potentials ─────────────────────────────────────────────────────────────────────────────────────────
def pot(sym="GGA", kind="building", when="09:46:02", **over):
    return dict({"date": DAY, "symbol": sym, "setup": "kiss_fly", "frame": "5m", "first_seen_et": "09:36",
                 "first_seen_mode": "normal",
                 "last": {"at": at(when), "state": "forming", "kind": kind, "trigger": 3.4, "stop": 3.28,
                          "bar_t": f"{DAY} 09:45"}}, **over)


def _gg(pots, *, now="09:46:02", muted=False, on_file=(), seen=()):
    return TR.gg_potentials(pots, [], now=at(now), at=at("09:46:21"), on_file={i: {} for i in on_file}, seen=set(seen),
                            muted=muted, **KW)


def test_building_then_armed_are_two_events():
    evs, ids, _n = _gg([pot()])
    assert [e["_id"] for e in evs] == ["POT:2026-12-30|GGA|kiss_fly|building"]
    evs2, _i, _n = _gg([pot(kind="armed", when="09:51:02")], now="09:51:02", on_file=ids)
    assert [e["_id"] for e in evs2] == ["POT:2026-12-30|GGA|kiss_fly|armed"]
    assert _gg([pot()], on_file=ids)[0] == []


def test_NEGATIVE_a_joined_name_never_fires():
    evs, ids, n = _gg([pot(first_seen_mode=GS.JOINED_MODE)])
    assert evs == [] and ids == set() and n == {"joined": 1, "muted": 0}


def test_the_first_15_minutes_record_nothing_and_a_standing_one_fires_after_them():
    for hms in ("09:31:02", "09:36:02", "09:41:02"):
        evs, ids, n = _gg([pot(when=hms)], now=hms, muted=True)
        assert evs == [] and ids == set() and n["muted"] == 1
    evs, _ids, _n = _gg([pot()])
    assert len(evs) == 1 and evs[0]["own_route"]["first_seen_et"] == "09:36" and evs[0]["read_src"] == "gajjala"


def test_NEGATIVE_gone_stale_or_yesterdays_potentials_are_none():
    gone = pot()
    gone["last"].update(state="invalid", kind=None)
    assert _gg([gone])[0] == []
    assert _gg([pot(when="09:41:02")])[0] == []                       # not read by this pass
    assert _gg([pot(date="2026-12-29")])[0] == []
    assert _gg([pot(setup="not_a_setup")])[0] == [] and _gg(None) == ([], set(), {"joined": 0, "muted": 0})


def test_own_route_reads_what_gajjalas_alerts_did():
    rang = pot(push={"state": "pushed", "at_et": "10:31"}, held=[{"reason": "muted"}, {"reason": "building"}])
    assert TR.own_route(rang) == {"push_state": "pushed", "at_et": "10:31", "held": "building", "first_seen_et": "09:36"}
    assert TR.own_route(pot(push={"state": "claimed", "at_et": "10:31"}))["push_state"] is None
    assert GC.POTENTIAL_KINDS == ("armed", "building")


# ── C3: every feed, through the real runner ──────────────────────────────────────────────────────────────────────
from tests.setup_watch_replay import World  # noqa: E402 — the test-only harness (spec W5)

FEED_CASES = ("luk_setups", "luk_list", "gg_list", "gg_potentials")


def _tick(w: World, hms: str, feed: str, how: str, *, extra=False):
    """One pass where `feed` is healthy, faulted or empty; `extra` = one more thing on that feed than the first pass."""
    names = ["AAA", "NEW"] if extra else ["AAA"]
    kw = {"luk_reads": {s: w.waiting(s) for s in names}, "leader": names, "gg_since": {s: DAY for s in ["GGA"] + names[1:]},
          "pots": [("GGA", "kiss_fly", "building")] + ([("NEW", "kiss_fly", "building")] if extra else [])}
    return w.tick(hms, faults={feed} if how == "fault" else set(), empty={feed} if how == "empty" else set(), **kw)


@pytest.mark.parametrize("feed,how", [(f, h) for f in FEED_CASES for h in ("fault", "empty")
                                      if (f, h) != ("gg_potentials", "empty")])      # an empty tracker is a real answer
def test_NEGATIVE_a_feed_missing_on_the_first_pass_never_floods_the_second(feed, how):
    w = World(DAY)
    _tick(w, "10:01:07", feed, how)
    assert w.events() == {} and feed not in w.run_doc()["feeds"]
    _tick(w, "10:06:07", feed, "ok")
    assert w.events() == {} and w.run_doc()["feeds"][feed]["baseline_why"] == "first_run"


@pytest.mark.parametrize("feed", FEED_CASES)
def test_a_feed_faulted_mid_session_keeps_its_old_list_and_the_others_still_emit(feed):
    w = World(DAY)
    _tick(w, "10:01:07", feed, "ok")
    before = w.run_doc()["feeds"][feed]
    _tick(w, "10:06:07", feed, "fault", extra=True)
    assert w.run_doc()["feeds"][feed] == before                       # not read: the block is as it was
    others = {k.split(":")[0] for k in w.events()}
    assert others, "the feeds that were read still emit"
    _tick(w, "10:10:47", feed, "ok", extra=True)                      # 580 s after its last good read: no gap
    got = set(w.events())
    want = {"luk_setups": "ORH:2026-12-30|NEW|opening_range_high|forming", "luk_list": "MEM:2026-12-30|NEW|list|new",
            "gg_list": "MEM:2026-12-30|NEW|list|new", "gg_potentials": "POT:2026-12-30|NEW|kiss_fly|building"}[feed]
    assert want in got and not any("|AAA|" in k or "|GGA|" in k for k in got)


def test_an_empty_tracker_is_a_real_none_yet():
    w = World(DAY)
    _tick(w, "10:01:07", "gg_potentials", "empty")
    assert w.run_doc()["feeds"]["gg_potentials"]["seen"] == []
    _tick(w, "10:06:07", "gg_potentials", "ok")
    assert "POT:2026-12-30|GGA|kiss_fly|building" in w.events()
