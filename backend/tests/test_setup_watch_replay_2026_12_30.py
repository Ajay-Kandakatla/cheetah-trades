"""🔔 The setup watch — deterministic replays (spec W5, 2026-12-30): the real Luk detectors over synthetic minutes, pass by
pass, through the real runner. Sockets refused, clocks injected, tickers made up. NEGATIVES throughout."""
from __future__ import annotations

import copy
import socket
from datetime import datetime, timedelta, timezone

import pytest

from chart_maps.gajjala import store as GS
from chart_maps.luk import constants as LC
from chart_maps.setup_watch import classify as CL
from chart_maps.setup_watch import constants as WC
from chart_maps.setup_watch import run as SWR
from chart_maps.setup_watch import view as V
from tests.setup_watch_replay import SocketRefused, World, refuse, replay
from tests.test_luk_detectors import D

FIRST = {"09:31": (100.0, 100.0, 99.0, 99.5)}                          # high 100, low 99, flat under the high after


def breaks(*at_hm) -> dict:
    """The first candle, then a take-out of its high in the minute closing at each stamp."""
    return dict(FIRST, **{hm: (99.5, 100.4, 99.4, 99.6) for hm in at_hm})


def oid(sym, state) -> str:
    return f"ORH:{D}|{sym}|opening_range_high|{state}"


def mem(sym) -> str:
    return f"MEM:{D}|{sym}|list|new"


GG_OLD = {"GGA": "2026-11-02"}
PRE = "09:31:07"


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "shadow")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


def world(names, *, mode="shadow", **kw) -> World:
    w = World(mode=mode, **kw)
    replay(w, PRE, names, gg_since=GG_OLD)
    return w


def day(w: World) -> World:
    """A small day: a 1-minute break, a 5-minute break, a name that only forms, a new name, a Gajjala potential."""
    names = {"AAA": breaks("09:33"), "BBB": breaks("09:42"), "CCC": FIRST}
    for hms in ("09:31:07", "09:36:07", "09:41:07", "09:46:07", "09:51:07", "10:26:07", "10:31:07"):
        pots = []
        if hms >= "09:46":
            names, pots = dict(names, NEW=FIRST), [("GGA", "kiss_fly", "building")]
        replay(w, hms, names, gg_since=GG_OLD, pots=pots,
               quotes={"AAA": (100.2, "09:36:03"), "BBB": (100.2, "09:46:03")})
    return w


# ── determinism ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_two_runs_give_the_same_ids_and_the_same_docs():
    a, b = day(World()), day(World())
    assert len(a.events()) >= 8 and a.coll.docs == b.coll.docs
    assert {k.split("|")[1] for k in a.events()} == {"AAA", "BBB", "CCC", "NEW", "GGA"}


def test_a_replayed_tick_adds_nothing():
    w = day(World())
    before = copy.deepcopy(w.coll.docs)
    replay(w, "10:31:07", {"AAA": breaks("09:33"), "BBB": breaks("09:42"), "CCC": FIRST, "NEW": FIRST}, gg_since=GG_OLD)
    assert w.coll.docs == before and w.last["why"] == "this pass is already recorded"


def test_a_tick_whose_run_doc_was_lost_adds_no_second_event():
    w = day(World())
    before = copy.deepcopy(w.events())
    w.coll.docs.pop(f"run|{D}")
    replay(w, "10:31:07", {"AAA": breaks("09:33"), "BBB": breaks("09:42"), "CCC": FIRST}, gg_since=GG_OLD)
    assert w.events() == before


# ── the opening range through the day ────────────────────────────────────────────────────────────────────────────
def test_the_0936_pass_confirms_every_1_minute_break_with_its_real_age():
    names = {f"S{m}": breaks(f"09:{m}") for m in (32, 33, 34, 35)}
    w = world(names)
    replay(w, "09:36:07", names, gg_since=GG_OLD)
    evs = [w.events()[oid(s, "confirmed_aplus")] for s in names]
    assert [e["lag_sec"] for e in evs] == [259.0, 199.0, 139.0, 79.0]
    assert all(60 <= e["lag_sec"] <= 260 and e["frame"] == "1m" and e["timing"] == "unverified" for e in evs)


def test_forming_then_confirmed_on_a_5_minute_bar():
    names = {"BBB": breaks("09:42")}
    w = world(names)
    replay(w, "09:36:07", names, gg_since=GG_OLD, quotes={"BBB": (99.6, "09:36:03")})
    replay(w, "09:41:07", names, gg_since=GG_OLD)
    assert set(w.events()) == {oid("BBB", "forming")} and w.events()[oid("BBB", "forming")]["timing"] == "no_limit"
    replay(w, "09:46:07", names, gg_since=GG_OLD, quotes={"BBB": (100.2, "09:46:03")})
    e = w.events()[oid("BBB", "confirmed_aplus")]
    assert e["frame"] == "5m" and e["bar_t"] == f"{D} 09:45" and e["lag_sec"] == 79.0 and e["quote"]["state"] == "confirmed"
    replay(w, "09:51:07", names, gg_since=GG_OLD)
    assert len(w.events()) == 2                                       # NEGATIVE: nothing after the confirmed one


def test_a_name_that_joins_late_with_an_old_break_broke_before_we_saw_it():
    w = world({"AAA": FIRST})
    for hms in ("09:56:07", "10:01:07"):
        replay(w, hms, {"AAA": FIRST}, gg_since=GG_OLD)
    replay(w, "10:06:07", {"AAA": FIRST, "OLD": breaks("09:33")}, gg_since=GG_OLD, quotes={"OLD": (100.2, "10:06:03")})
    e = w.events()[oid("OLD", "triggered_earlier")]
    assert e["timing"] == "late" and e["bar_t"] == f"{D} 09:33" and oid("OLD", "confirmed_aplus") not in w.events()


def test_a_bar_served_one_pass_late_is_late_and_never_upgraded():
    names = {"AAA": breaks("09:33"), "BBB": FIRST}
    w = world(names, mode="notify", limit=120)
    replay(w, "09:36:07", names, gg_since=GG_OLD, hide={"AAA": ("09:33",)})
    replay(w, "09:41:07", names, gg_since=GG_OLD, quotes={"AAA": (100.2, "09:41:03")})
    e = copy.deepcopy(w.events()[oid("AAA", "triggered_earlier")])
    assert e["timing"] == "late" and "late" in e["why_not"]
    replay(w, "09:46:07", names, gg_since=GG_OLD, quotes={"AAA": (100.2, "09:46:03")})
    assert w.events()[oid("AAA", "triggered_earlier")] == e and oid("AAA", "confirmed_aplus") not in w.events()
    assert w.sends == []


def test_a_thin_names_break_bar_seen_a_pass_late_broke_before_we_saw_it():
    names = {"THIN": breaks("09:38")}
    w = world(names, mode="notify", limit=300)
    replay(w, "09:36:07", names, gg_since=GG_OLD)
    replay(w, "09:41:07", names, gg_since=GG_OLD, hide={"THIN": ("09:36", "09:37", "09:38", "09:39", "09:40")})
    replay(w, "09:46:07", names, gg_since=GG_OLD, until={"THIN": "09:40"}, quotes={"THIN": (100.2, "09:46:03")})
    e = w.events()[oid("THIN", "triggered_earlier")]                  # the engine still says aplus: it is its latest bar
    assert e["engine_state"] == "aplus" and e["lag_sec"] == 379.0 and e["timing"] == "late" and w.sends == []
    assert oid("THIN", "confirmed_aplus") not in w.events()


def thin_after_a_gap(first_seen: str, *, mode="notify", limit=900) -> World:
    """A name that broke on the 5-minute candle closing 10:05 and never traded again, first read at `first_seen`, one
    pass after a gap in the passes (the shape measured on 28 Dec; made-up ticker and prices)."""
    w = world({"AAA": FIRST}, mode=mode, limit=limit)
    gap_end = (w.at(first_seen) - timedelta(minutes=5)).strftime("%H:%M:%S")
    replay(w, gap_end, {"AAA": FIRST}, gg_since=GG_OLD)
    names = {"AAA": FIRST, "THIN": breaks("10:03")}
    replay(w, first_seen, names, gg_since=GG_OLD, until={"THIN": "10:05"}, quotes={"THIN": (100.2, first_seen)})
    return w


@pytest.mark.parametrize("first_seen,lag", [("11:31:07", 5179.0), ("15:56:07", 21079.0)])
def test_an_aplus_first_seen_long_after_its_break_is_never_an_aplus_entry(first_seen, lag):
    w = thin_after_a_gap(first_seen)
    assert w.run_doc()["feeds"]["luk_setups"]["baseline_why"] == "gap"
    assert w.run_doc()["feeds"]["luk_setups"]["baseline_at"] < w.at(first_seen)      # this read is not the starting list
    e = w.events()[oid("THIN", "triggered_earlier")]
    assert e["engine_state"] == "aplus" and e["bar_t"] == f"{D} 10:05" and e["lag_sec"] == lag
    assert oid("THIN", "confirmed_aplus") not in w.events()
    assert e["draft"]["title"] == "THIN · broke the opening range earlier, 10:05" and "A+" not in e["draft"]["title"]
    assert {"state_not_chosen", "no_channel", "late"} <= set(e["why_not"]) and e["push"] is None and w.sends == []
    before = copy.deepcopy(e)
    later = (w.at(first_seen) + timedelta(minutes=5)).strftime("%H:%M:%S")
    replay(w, later, {"AAA": FIRST, "THIN": breaks("10:03")}, gg_since=GG_OLD, until={"THIN": "10:05"})
    assert w.events()[oid("THIN", "triggered_earlier")] == before and oid("THIN", "confirmed_aplus") not in w.events()


def test_that_row_sits_in_the_closed_earlier_group_not_under_aplus():
    w = thin_after_a_gap("11:31:07")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(WC, "LUK_ORH_NOTIFY_MODE", "shadow")
        p = V.build(w.at("11:31:40"), coll=w.coll, st=w.luk, gg=w.gg)
    g = {x["key"]: x for x in p["groups"]}
    assert g["aplus"]["n"] == 0 and [r["symbol"] for r in g["earlier"]["rows"]] == ["THIN"] and g["earlier"]["closed"] is True
    assert "A+" not in (p["summary_text"] or "") and "5-minute none yet" in p["latency_text"]


def test_NEGATIVE_the_same_break_seen_on_time_is_still_confirmed_and_may_ring():
    names = {"THIN": breaks("10:03")}
    w = world(names, mode="notify", limit=120)
    replay(w, "10:01:07", names, gg_since=GG_OLD)
    replay(w, "10:06:07", names, gg_since=GG_OLD, until={"THIN": "10:05"}, quotes={"THIN": (100.2, "10:06:03")})
    e = w.events()[oid("THIN", "confirmed_aplus")]                    # 10:01 opened after a gap; 10:06 is a normal pass
    assert e["bar_t"] == f"{D} 10:05" and e["lag_sec"] == 79.0 and e["timing"] == "within_limit" and e["why_not"] == []
    assert len(w.sends) == 1 and oid("THIN", "triggered_earlier") not in w.events()


def test_a_missing_first_candle_is_counted_and_makes_no_event():
    w = world({"AAA": FIRST})
    replay(w, "09:36:07", {"AAA": FIRST, "NOC": breaks("09:33")}, gg_since=GG_OLD, hide={"NOC": ("09:31",)})
    assert w.run_doc()["counts"]["not_aplus"]["no_first_candle"] == 1
    assert not [k for k in w.events() if k.startswith("ORH") and "|NOC|" in k]


def test_a_missing_last_trade_is_unverified():
    names = {"AAA": breaks("09:35")}
    w = world(names, mode="notify", limit=120)
    replay(w, "09:36:07", names, gg_since=GG_OLD)
    e = w.events()[oid("AAA", "confirmed_aplus")]
    assert e["quote"] == {"px": None, "at": None, "state": "missing"} and e["why_not"] == ["unverified"] and w.sends == []


@pytest.mark.parametrize("until", [None, "09:35"])
def test_forming_expires_once_after_the_window_even_on_a_name_with_an_old_bar(until):
    names = {"CCC": FIRST}
    cut = {"CCC": until}
    w = world(names)
    for hms in ("09:36:07", "09:41:07", "10:21:07", "10:26:07"):
        replay(w, hms, names, gg_since=GG_OLD, until=cut)
    assert set(w.events()) == {oid("CCC", "forming")}                 # NEGATIVE: not before his 60 minutes are over
    for hms in ("10:31:07", "10:36:07", "10:41:07"):
        replay(w, hms, names, gg_since=GG_OLD, until=cut)
    assert set(w.events()) == {oid("CCC", "forming"), oid("CCC", "expired")}
    assert w.events()[oid("CCC", "expired")]["pass_at"].startswith(f"{D}T10:31")


# ── gaps, restarts, a late start ─────────────────────────────────────────────────────────────────────────────────
def test_a_missed_pass_is_a_new_starting_list_but_its_breaks_are_still_recorded():
    w = world({"AAA": FIRST})
    replay(w, "09:36:07", {"AAA": FIRST}, gg_since=GG_OLD)
    names = {"AAA": breaks("09:43"), "NEW": FIRST}
    replay(w, "09:46:07", names, gg_since=dict(GG_OLD, NEW=D), quotes={"AAA": (100.2, "09:46:03")})   # the 09:41 pass never ran
    assert {b["baseline_why"] for b in w.run_doc()["feeds"].values()} == {"gap"}
    assert oid("AAA", "triggered_earlier") in w.events() and oid("AAA", "confirmed_aplus") not in w.events()
    assert not [k for k in w.events() if "|NEW|" in k]
    replay(w, "09:51:07", names, gg_since=dict(GG_OLD, NEW=D))
    assert mem("NEW") not in w.events()


@pytest.mark.parametrize("how", ["restart", "switched_on"])
def test_a_restart_or_a_late_start_calls_nothing_new(how):
    names = {"AAA": breaks("09:33"), "BBB": FIRST}
    w = World()
    if how == "restart":
        for hms in ("10:51:07", "10:56:07"):
            replay(w, hms, {"AAA": breaks("09:33")}, gg_since=GG_OLD)
        w.boot = "box:2"
    replay(w, "11:01:07", names, gg_since=dict(GG_OLD, NEW=D), pots=[("GGA", "kiss_fly", "building")])
    replay(w, "11:06:07", names, gg_since=dict(GG_OLD, NEW=D), pots=[("GGA", "kiss_fly", "building")])
    assert set(w.events()) == {oid("AAA", "triggered_earlier")}
    assert w.run_doc()["feeds"]["luk_list"]["baseline_why"] == ("restart" if how == "restart" else "first_run")


def test_gajjala_down_on_the_first_pass_is_no_false_new():
    w = World()
    board = {f"G{i}": D for i in range(40)}
    replay(w, "10:01:07", {"AAA": FIRST}, gg_ran=False)
    replay(w, "10:06:07", {"AAA": FIRST}, gg_since=board)
    replay(w, "10:11:07", {"AAA": FIRST}, gg_since=dict(board, GNEW=D))
    assert [k for k in w.events() if k.startswith("MEM")] == [mem("GNEW")]


def test_yesterdays_docs_are_nothing():
    w = World()
    yesterday = w.session - timedelta(days=1)
    before = w.at("09:36:07") - timedelta(days=1)
    w.luk.upsert_read(yesterday, "AAA", {"setups": w.waiting("AAA"), "facts": {}}, now=before)
    w.luk.upsert_screens(yesterday, before, {"leader": [{"symbol": "AAA", "daily_pending": False}]})
    w.gg.upsert_read(yesterday, "GGA", {"listed": {"since": "2026-11-02"}, "setups": {}}, now=before)
    w.gg.record_pass(yesterday, before, {"status": "ok"})
    w.tick("09:36:07", write=False)
    assert w.events() == {} and w.run_doc()["feeds"] == {} and w.run_doc()["problems"]


# ── Gajjala's first 15 minutes, both boards, one send a name ─────────────────────────────────────────────────────
def test_gajjala_potentials_wait_for_his_first_15_minutes():
    w = world({"AAA": FIRST}, mode="shadow")
    pots = [("GGB", "kiss_fly", "building")]
    for hms in ("09:36:07", "09:41:07"):
        replay(w, hms, {"AAA": FIRST}, gg_since=GG_OLD, pots=pots)
        assert w.run_doc()["counts"]["muted"] == 1 and not [k for k in w.events() if k.startswith("POT")]
    replay(w, "09:46:07", {"AAA": FIRST}, gg_since=GG_OLD, pots=pots)
    e = w.events()[f"POT:{D}|GGB|kiss_fly|building"]
    assert e["own_route"]["first_seen_et"] == "09:36" and e["pass_at"].startswith(f"{D}T09:46")


def test_a_name_on_both_boards_never_rings_as_luk_before_0945():
    names = {"AAA": breaks("09:35"), "BBB": breaks("09:42")}
    both = {"AAA": "2026-11-02", "BBB": "2026-11-02"}
    w = World(mode="notify", limit=120)
    replay(w, PRE, names, gg_since=both)
    replay(w, "09:36:07", names, gg_since=both, quotes={"AAA": (100.2, "09:36:03")})
    assert w.sends == [] and w.events()[oid("AAA", "confirmed_aplus")]["why_not"] == ["gajjala_first_15"]
    replay(w, "09:41:07", names, gg_since=both)
    replay(w, "09:46:07", names, gg_since=both, quotes={"BBB": (100.2, "09:46:03")})
    assert [p["ticker"] for _o, p, _r in w.sends] == ["BBB"]
    assert set(w.events()[oid("BBB", "confirmed_aplus")]["lists"]) == {"luk_leader", "gajjala"}


@pytest.mark.parametrize("cooldown,sends", [(None, 1), (601, 1), (600, 2)])
def test_the_cooldown_when_a_second_state_can_ring(cooldown, sends):
    key = "ORH:forming"
    settings = {"COOLDOWN_SEC": cooldown, "NOTIFY_STATES": (WC.CONFIRMED, key),
                "CHANNELS": dict(WC.CHANNELS, **{key: LC.LUK_KIND})}
    names = {"BBB": breaks("09:42")}
    w = World(mode="notify", limit=120, settings=settings)
    replay(w, PRE, names, gg_since=GG_OLD)
    replay(w, "09:36:07", names, gg_since=GG_OLD, quotes={"BBB": (99.6, "09:36:03")})
    replay(w, "09:41:07", names, gg_since=GG_OLD)
    replay(w, "09:46:07", names, gg_since=GG_OLD, quotes={"BBB": (100.2, "09:46:03")})
    assert len(w.sends) == sends
    assert ("cooldown" in w.events()[oid("BBB", "confirmed_aplus")]["why_not"]) is (sends == 1)


def test_NEGATIVE_a_replay_of_an_old_day_with_the_real_sender_wired_sends_nothing(monkeypatch):
    from push import hooks

    def boom(**_k):
        raise AssertionError("the real sender was reached")
    monkeypatch.setattr(hooks, "notify_luk_setup", boom)
    names = {"AAA": breaks("09:35")}
    w = World(mode="notify", limit=120)
    w.sender = None
    wall = datetime.now(timezone.utc)
    for hms in (PRE, "09:36:07"):
        replay(w, hms, names, gg_since=GG_OLD, quotes={"AAA": (100.2, "09:36:03")}, wall=wall)
    e = w.events()[oid("AAA", "confirmed_aplus")]
    assert e["why_not"] == ["replayed_clock"] and e["push"] is None


# ── off, and the harness itself ──────────────────────────────────────────────────────────────────────────────────
def test_off_writes_nothing_anywhere():
    w = World(mode="off")
    names = {"AAA": breaks("09:35")}
    for hms in (PRE, "09:36:07"):
        replay(w, hms, names, gg_since=GG_OLD, quotes={"AAA": (100.2, "09:36:03")})
        colls = [w.luk.coll(n) for n in (GS.READS, GS.ALERTS, GS.STATE, GS.PASSES)] + [w.luk.screens, w.gg.coll(GS.READS)]
        before = [(c.writes, copy.deepcopy(c.docs)) for c in colls]
        w.tick(hms, write=False)
        assert [(c.writes, c.docs) for c in colls] == before
    assert w.coll.docs == {} and w.coll.writes == 0 and w.sends == [] and w.last == {"ran": False, "why": "off"}


def test_the_watch_writes_only_its_own_collection():
    w = World()
    names = {"AAA": breaks("09:35")}
    replay(w, PRE, names, gg_since=GG_OLD)
    replay(w, "09:36:07", names, gg_since=GG_OLD)
    colls = [w.luk.coll(n) for n in (GS.READS, GS.ALERTS, GS.STATE, GS.PASSES, GS.LEDGER)] + [w.luk.screens] + [
        w.gg.coll(n) for n in GS.ALL]
    n, docs = [c.writes for c in colls], [copy.deepcopy(c.docs) for c in colls]
    w.coll.docs.clear()
    w.tick("09:36:07", write=False)                                   # the same stored docs, an empty record
    assert w.events() and [c.writes for c in colls] == n and [c.docs for c in colls] == docs


def test_the_replayed_day_reads_as_one_row_per_name():
    w = day(World())
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(WC, "LUK_ORH_NOTIFY_MODE", "shadow")
        p = V.build(w.at("10:31:40"), coll=w.coll, st=w.luk, gg=w.gg)
    rows = {g["key"]: [r["symbol"] for r in g["rows"]] for g in p["groups"]}
    assert rows["aplus"] == ["BBB", "AAA"] and rows["forming"] == [] and rows["ended"] == ["CCC", "NEW"]
    assert rows["potential"] == ["GGA"] and rows["new"] == ["NEW"]
    assert p["latency_text"] == "Today, A+ candle to seen: 1-minute 199 s (1) · 5-minute 79 s (1)"


def test_NEGATIVE_a_socket_in_a_tick_fails_the_replay(monkeypatch):
    monkeypatch.setattr(SWR.SRC, "luk_docs", lambda *_a: socket.socket())
    with pytest.raises(SocketRefused):
        World().tick("09:36:07")
    with pytest.raises(SocketRefused):
        refuse()
    assert CL.SCHEMA == 1
