"""🔔 The setup watch — classify.py (spec W1, 2026-12-30). Every opening-range read here comes from the REAL detector over
synthetic minute bars (tests/test_luk_detectors.py's frames), never a hand-typed state. NEGATIVES throughout."""
from __future__ import annotations

import ast
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as DA
from chart_maps.luk import detectors as DT
from chart_maps.luk.variant import LUK
from chart_maps.setup_watch import classify as CL
from chart_maps.setup_watch import compose as CO
from chart_maps.setup_watch import constants as WC
from tests.test_luk_detectors import D, FACTS, ORH_32, frames
from tests.test_setup_watch_compose_2026_12_30 import aaa, bbb, clock, fff

ET = ZoneInfo("America/New_York")
SETUP = WC.ORH_SETUP
FIRST = {"09:31": (100.0, 100.0, 99.0, 99.5)}                         # high 100, low 99, then flat under the high
STOPPED = dict(ORH_32, **{"09:34": (100.3, 100.3, 98.9, 99.2)})
LATE_BREAK = dict(FIRST, **{"10:33": (99.5, 100.5, 99.5, 100.4)})
CHASE = {"09:31": (100.0, 104.0, 100.0, 103.0), "09:32": (103.0, 104.5, 103.0, 104.2)}


def t(hms: str, day: str = D) -> datetime:
    return datetime.strptime(f"{day} {hms}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=ET)


def orh(bars, hms, *, facts=FACTS, prev=None):
    return DT.opening_range_high(frames(bars, hms), facts, D, prev_through_1m=prev)


def state(read, hms, *, known=(), on_file=False, baseline=False, t5="auto"):
    bar = CL.settled_t5(t(hms)) if t5 == "auto" else t5
    return CL.orh_state(read, known=set(known), forming_on_file=on_file, baseline=baseline, as_of_bar_t5=bar, now=t(hms))


def _aplus():
    r = orh(ORH_32, "09:36:07")
    assert r["state"] == "aplus"
    return r


def _triggered():
    r = orh(ORH_32, "09:41:07", prev=f"{D} 09:35")
    assert r["state"] == "triggered"
    return r


def _stopped():
    r = orh(STOPPED, "09:36:07")
    assert r["state"] == "stopped"
    return r


def _forming(hms="09:41:07"):
    r = orh(FIRST, hms)
    assert r["state"] == "forming"
    return r


# ── the ORH table, every cell ────────────────────────────────────────────────────────────────────────────────────
def test_the_engine_aplus_is_confirmed_on_a_normal_run_and_earlier_on_a_baseline():
    assert state(_aplus(), "09:36:07") == "confirmed_aplus"
    assert state(_aplus(), "09:36:07", known={"forming"}, on_file=True) == "confirmed_aplus"
    assert state(_aplus(), "09:36:07", baseline=True) == "triggered_earlier"


@pytest.mark.parametrize("make,hms", [(_triggered, "09:41:07"), (_stopped, "09:36:07")])
def test_triggered_and_stopped_are_a_break_before_we_saw_it(make, hms):
    assert state(make(), hms) == "triggered_earlier" and state(make(), hms, baseline=True) == "triggered_earlier"
    assert state(make(), hms, known={"confirmed_aplus"}) is None      # NEGATIVE: never downgrades a confirmed one


def test_forming_is_recorded_once_the_window_is_open_and_never_on_a_baseline():
    assert state(_forming(), "09:41:07") == "forming"
    assert state(_forming(), "09:41:07", baseline=True) is None


def test_forming_after_the_window_expires_only_a_forming_event_on_file():
    r = _forming("10:31:07")                                          # the engine still says forming: it does all day
    assert state(r, "10:31:07", known={"forming"}, on_file=True) == "expired"
    assert state(r, "10:31:07", known={"forming"}, on_file=False) is None      # NEGATIVE: baseline-only forming
    assert state(r, "10:31:07", known={"forming"}, on_file=True, baseline=True) is None


def test_a_break_after_the_window_expires_the_same_way():
    r = orh(LATE_BREAK, "10:36:07")
    assert r["state"] == "listed" and r["listed_why"] == DT.window_why()
    assert state(r, "10:36:07", known={"forming"}, on_file=True) == "expired"
    assert state(r, "10:36:07") is None and CL.not_aplus_reason(r) is None


def test_NEGATIVE_listed_and_none_reads_are_no_event_and_say_why():
    chased = orh(CHASE, "09:36:07")
    wide = orh(ORH_32, "09:36:07", facts=dict(FACTS, adr20_pct=1.8))
    early = orh(ORH_32, "09:31:10")
    assert (chased["state"], wide["state"], early["state"]) == ("listed", "listed", "none")
    for r, why in ((chased, "chase"), (wide, "stop_too_wide"), (early, "no_first_candle")):
        assert state(r, "09:36:07") is None and state(r, "09:36:07", baseline=True) is None
        assert CL.not_aplus_reason(r) == why
    assert early["reason"] == CL.NO_FIRST_CANDLE_REASON               # the detector's own words, read off it


def test_NEGATIVE_a_detector_that_failed_is_not_judged_not_a_missing_candle(monkeypatch):
    def boom(*_a, **_k):
        raise ValueError("x")
    monkeypatch.setitem(DT.DETECTORS, SETUP, boom)
    r = DT.read_all(frames(ORH_32, "09:36:07"), FACTS, D)[SETUP]
    assert r["state"] == "none" and CL.not_aplus_reason(r) == "not_judged"
    assert CL.orh_state(None, known=set(), forming_on_file=False, baseline=False, as_of_bar_t5=None, now=t("09:36:07")) is None


@pytest.mark.parametrize("known", ["confirmed_aplus", "triggered_earlier"])
def test_NEGATIVE_nothing_follows_a_terminal_state(known):
    for r, hms in ((_aplus(), "09:36:07"), (_triggered(), "09:41:07"), (_forming(), "09:41:07")):
        assert state(r, hms, known={known}, on_file=True) is None


def test_NEGATIVE_confirmed_comes_from_the_engine_aplus_only():
    others = [_triggered(), _stopped(), _forming(), orh(CHASE, "09:36:07"), orh(ORH_32, "09:31:10")]
    assert {r["state"] for r in others} == {"triggered", "stopped", "forming", "listed", "none"}
    assert all(state(r, "09:41:07") != "confirmed_aplus" for r in others)


# ── B1: an A+ first seen past the engine's own age limit ─────────────────────────────────────────────────────────
def _aged(read, sec, *, at=None, **over):
    now = GA.bar_close_et(read["entry_bar_t"]) + timedelta(seconds=sec)
    kw = dict({"known": set(), "forming_on_file": False, "baseline": False, "as_of_bar_t5": CL.settled_t5(now)}, **over)
    return CL.orh_state(read, now=now, at=None if at is None else now + timedelta(seconds=at), **kw)


def test_an_aplus_is_confirmed_up_to_the_engine_age_limit_and_broke_earlier_past_it():
    limit = GA.max_entry_age_sec(LUK)
    assert _aged(_aplus(), 60) == _aged(_aplus(), limit) == "confirmed_aplus"
    assert _aged(_aplus(), limit + 1) == _aged(_aplus(), 6 * 3600) == "triggered_earlier"
    assert _aged(_aplus(), limit + 1, known={"forming"}, forming_on_file=True) == "triggered_earlier"


def test_the_age_is_read_on_the_clock_the_event_is_stored_with():
    limit = GA.max_entry_age_sec(LUK)
    assert _aged(_aplus(), limit - 5, at=5) == "confirmed_aplus" and _aged(_aplus(), limit - 5, at=6) == "triggered_earlier"


def test_the_age_limit_is_the_engines_never_a_copy(monkeypatch):
    monkeypatch.setattr(GA, "max_entry_age_sec", lambda variant=None: 100 if variant is LUK else 1)
    assert _aged(_aplus(), 100) == "confirmed_aplus" and _aged(_aplus(), 101) == "triggered_earlier"


def test_NEGATIVE_the_age_rule_moves_no_other_state_and_never_touches_a_known_one():
    old = GA.max_entry_age_sec(LUK) + 1
    assert _aged(_aplus(), old, known={"confirmed_aplus"}) is None and _aged(_aplus(), old, known={"triggered_earlier"}) is None
    r = _forming("10:21:07")
    assert state(r, "10:21:07") == "forming"
    assert state(orh(CHASE, "09:36:07"), "15:56:07") is None          # not an A+: age makes it no event
    assert CL.lag_of(None, t("09:36:07")) is None and CL.lag_of(f"{D} 09:35", None) is None


# ── the window ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("bar,now,over", [("10:25", "10:26:07", False), ("10:30", "10:31:07", True),
                                          ("09:35", "11:26:07", True), ("09:35", "10:26:07", False)])
def test_window_over_is_judged_on_the_later_of_the_bar_and_the_settled_mark(bar, now, over):
    assert CL.window_over(f"{D} {bar}", t(now)) is over


def test_an_unreadable_bar_is_over():
    for bad in (None, "", "junk", 7):
        assert CL.window_over(bad, t("09:41:07")) is True


def test_the_window_moves_with_the_engine_constant(monkeypatch):
    monkeypatch.setattr(LC, "LUK_TRIGGER_WINDOW_END_MIN", 30)
    assert CL.window_over(f"{D} 09:55", t("09:56:07")) is False
    assert CL.window_over(f"{D} 10:00", t("10:01:07")) is True


def test_settled_t5_waits_the_house_settle_time():
    assert CL.settled_t5(t("09:41:07")) == f"{D} 09:40"
    assert CL.settled_t5(t("09:40:29")) == f"{D} 09:35" and CL.settled_t5(t("09:40:30")) == f"{D} 09:40"


def test_same_pass_floors_to_the_millisecond_and_reads_a_naive_clock_as_utc():
    now = datetime(2026, 12, 30, 14, 36, 9, 123987, tzinfo=timezone.utc)
    assert CL.same_pass(datetime(2026, 12, 30, 14, 36, 9, 123000), now)
    assert not CL.same_pass(now + timedelta(milliseconds=1), now)     # NEGATIVE
    assert not CL.same_pass(None, now) and not CL.same_pass("x", now)


# ── the criteria ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_precheck_prints_the_two_labels_a_real_break_prints_and_keeps_the_engine_entries():
    real = {c["key"]: c["label"] for c in _aplus()["criteria"]}
    r = _forming()
    out = CL.precheck(r, FACTS)
    assert out[:len(r["criteria"])] == r["criteria"]
    assert [c["key"] for c in out[len(r["criteria"]):]] == ["no_chase", "stop_width"]
    assert all(c["label"] == real[c["key"]] and c["ok"] is True for c in out[-2:])
    assert CL.precheck(_aplus(), FACTS) == _aplus()["criteria"]       # any other state: the engine's list as it is


def test_a_forming_range_too_far_above_its_low_misses_the_chase_rule():
    r = orh({"09:31": (100.0, 104.0, 100.0, 103.0)}, "09:41:07")
    assert r["state"] == "forming"
    met, missing = CL.words_of(CL.precheck(r, FACTS), FACTS)
    assert "within 3% of the low of day" in missing and "within 3% of the low of day" not in met


HALF = "stop within 5% · half-ADR not judged"
FULL = "stop within 5% and half the 20-day ADR"


@pytest.mark.parametrize("make", [_forming, _aplus])
def test_words_of_the_four_cases(make):
    r = make()
    met, missing = CL.words_of(CL.precheck(r, FACTS), FACTS)
    assert FULL in met and CL.DAILY_MISSING not in missing
    no_adr = {k: v for k, v in FACTS.items() if k != "adr20_pct"}
    met, missing = CL.words_of(CL.precheck(r, no_adr), no_adr)
    assert HALF in met and FULL not in met + missing and CL.DAILY_MISSING not in missing
    for none in ({}, None, DA.pending(), {"pending": True}):
        met, missing = CL.words_of(CL.precheck(r, none), none)
        assert HALF in met and CL.DAILY_MISSING in missing
    no_stop = [dict(c, ok=None) if c["key"] == "stop_width" else c for c in CL.precheck(r, FACTS)]
    met, missing = CL.words_of(no_stop, FACTS)
    assert FULL in missing and FULL not in met


def test_precheck_without_a_stop_is_not_judged():
    r = dict(_forming(), lod=None)
    assert [c["ok"] for c in CL.precheck(r, FACTS)[-2:]] == [None, None]


# ── the price ────────────────────────────────────────────────────────────────────────────────────────────────────
def _q(px, hms="09:36:08"):
    return CL.Quote(px, t(hms))


def _qs(kind, q, *, trigger=100.0, lod=99.0, bar=f"{D} 09:35"):
    return CL.quote_state(kind, trigger=trigger, lod=lod, bar_t=bar, quote=q)


def test_quote_state_of_a_break():
    assert _qs("break", _q(100.0)) == "not_above_trigger"             # at the trigger is not above it
    assert _qs("break", _q(100.01)) == "confirmed"
    assert _qs("break", _q(101.97)) == "confirmed"                    # exactly 3% above the low is allowed
    assert _qs("break", _q(101.98)) == "past_no_chase"


def test_quote_state_of_a_waiting_read():
    assert _qs("forming", _q(99.9)) == _qs("forming", _q(100.0)) == "confirmed"
    assert _qs("forming", _q(100.01)) == "already_through"
    assert _qs("forming", _q(5.0), trigger=None) == "not_applicable"


def test_NEGATIVE_a_trade_older_than_the_candle_or_no_trade_proves_nothing():
    assert _qs("break", _q(100.5, "09:34:59")) == "older_than_bar" and _qs("break", _q(100.5, "09:35:00")) == "confirmed"
    assert _qs("break", _q(100.5), bar=None) == "older_than_bar"
    for px in (None, float("nan"), 0, -1, "x"):
        assert _qs("break", _q(px)) == "missing"
    assert _qs("break", CL.Quote(100.5, None)) == "missing" and _qs("break", None) == "missing"


# ── the age ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _tm(lag, qs="confirmed", st="confirmed_aplus"):
    return CL.timing_of(st, lag_sec=lag, qstate=qs)


def test_timing_at_the_engine_own_age_with_no_limit_chosen():
    assert _tm(330) == "no_limit" and _tm(331) == "late" and _tm(-0.1) == "late" and _tm(None) == "late"
    assert _tm(81, "not_applicable") == "no_limit" and _tm(81, "missing") == "unverified"


def test_timing_with_a_limit(monkeypatch):
    monkeypatch.setattr(WC, "FRESH_LIMIT_SEC", 120)
    assert _tm(120) == "within_limit" and _tm(121) == "late"
    monkeypatch.setattr(WC, "FRESH_LIMIT_SEC", 900)
    assert _tm(331) == "late"                                         # NEGATIVE: never looser than the engine's own


def test_timing_of_the_record_states():
    assert _tm(10, st="triggered_earlier") == "late"
    assert _tm(10, st="expired") == _tm(None, st="new") == "record_only"


# ── why_not: one test per code and its negative ──────────────────────────────────────────────────────────────────
@pytest.fixture
def ready(monkeypatch):
    """Every gate open: notify, a limit, a market day."""
    monkeypatch.setattr(WC, "LUK_ORH_NOTIFY_MODE", "notify")
    monkeypatch.setattr(WC, "FRESH_LIMIT_SEC", 120)
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "shadow")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    return monkeypatch


def why(ev, *, now=None, wall=None, elapsed=12.0, on_gajjala=False, sent=()):
    now = now or clock("09:36:09")
    return CL.why_not(ev, now=now, wall=wall or now, session=clock("09:36:09").date(), elapsed_sec=elapsed,
                      on_gajjala=on_gajjala, sent=list(sent))


def test_the_open_gates_let_the_confirmed_aplus_through(ready):
    assert why(aaa()) == []


def test_the_shipped_settings_give_exactly_the_spec_list():
    assert why(aaa()) == ["mode_shadow", "limit_not_chosen"]


def test_why_codes_are_the_spec_order(ready):
    ready.setattr(WC, "LUK_ORH_NOTIFY_MODE", "shadow")
    ready.setattr(WC, "FRESH_LIMIT_SEC", None)
    got = why(bbb(), on_gajjala=True)
    assert got == [c for c in CL.WHY_CODES if c in got] and got[0] == "mode_shadow" and "no_channel" in got


@pytest.mark.parametrize("mode", ["off", "shadow", "Notify", None, True])
def test_mode_shadow_unless_exactly_notify(ready, mode):
    ready.setattr(WC, "LUK_ORH_NOTIFY_MODE", mode)
    assert why(aaa()) == ["mode_shadow"]


def test_config(ready):
    ready.setattr(WC, "COOLDOWN_SEC", -5)
    assert why(aaa()) == ["config"]
    ready.setattr(WC, "COOLDOWN_SEC", 600)
    assert why(aaa()) == []


@pytest.mark.parametrize("bad", [0, -1, True, "120", float("nan"), float("inf")])
def test_NEGATIVE_a_bad_age_limit_never_sends(ready, bad):
    ready.setattr(WC, "FRESH_LIMIT_SEC", bad)
    assert "config" in why(aaa())


def test_state_not_chosen_and_no_channel(ready):
    assert why(bbb(), now=clock("09:41:09"))[:2] == ["state_not_chosen", "no_channel"]
    ready.setattr(WC, "NOTIFY_STATES", ())
    assert why(aaa()) == ["state_not_chosen"]
    ready.setattr(WC, "NOTIFY_STATES", (WC.CONFIRMED,))
    ready.setattr(WC, "CHANNELS", {})
    assert why(aaa()) == ["config", "no_channel"]


def test_gajjala_own_route(ready):
    assert why(dict(aaa(), board="gajjala")) == ["gajjala_own_route"]
    assert "gajjala_own_route" in why(fff(), now=clock("09:50:09"))


def test_reread_only(ready):
    assert why(dict(aaa(), read_src="reread")) == ["reread_only"]


def test_daily_not_judged_is_released_by_its_own_switch_only(ready):
    ev = aaa(facts={})
    assert ev["daily_judged"] is False and why(ev) == ["daily_not_judged"]
    ready.setattr(WC, "REQUIRE_DAILY", False)
    assert why(ev) == []


def test_limit_not_chosen(ready):
    ready.setattr(WC, "FRESH_LIMIT_SEC", None)
    assert why(aaa()) == ["limit_not_chosen"]


def test_late_and_unverified(ready):
    late = aaa(at="09:37:06")                                         # 126 s after the candle
    assert late["timing"] == "late" and why(late) == ["late"]
    under = aaa(quote=CL.Quote(41.1, clock("09:36:08")))
    assert under["timing"] == "unverified" and why(under) == ["unverified"]


def test_outside_rth(ready):
    assert "outside_rth" in why(dict(aaa(), bar_t="2026-12-30 09:30"))
    assert "outside_rth" in why(dict(aaa(), bar_t=None))


def test_closed_day(ready):
    from chart_maps.gajjala import alerts as GA
    ready.setattr(GA, "_closed_reason", lambda now: "holiday")
    assert why(aaa()) == ["closed_day"]


def test_the_older_route_live_only_ever_blocks(ready):
    ready.setattr(LC, "LUK_PUSH_MODE", "live")
    assert why(aaa()) == ["older_route_live"]
    ready.setattr(WC, "LUK_ORH_NOTIFY_MODE", "shadow")
    assert why(aaa()) == ["mode_shadow", "older_route_live"]          # NEGATIVE: never a permission


@pytest.mark.parametrize("on", [True, None])
def test_a_name_on_both_boards_is_held_in_gajjalas_first_15_minutes(ready, on):
    assert GC.NO_TRADE_AFTER_OPEN_MIN == 15
    assert why(aaa(), now=clock("09:44:59"), on_gajjala=on) == ["gajjala_first_15"]
    assert why(aaa(), now=clock("09:45:00"), on_gajjala=on) == []
    assert why(aaa(), on_gajjala=False) == []
    ready.setattr(WC, "HOLD_GAJJALA_FIRST_15", False)
    assert why(aaa(), now=clock("09:44:59"), on_gajjala=on) == []


def test_cooldown(ready):
    now = clock("09:36:09")
    assert why(aaa(), sent=[(now - timedelta(hours=3)).isoformat()]) == ["cooldown"]     # None = once a session
    ready.setattr(WC, "COOLDOWN_SEC", 600)
    assert why(aaa(), sent=[(now - timedelta(seconds=599)).isoformat()]) == ["cooldown"]
    assert why(aaa(), sent=[(now - timedelta(seconds=600)).isoformat()]) == []
    assert why(aaa(), sent=[None]) == ["cooldown"]                    # NEGATIVE: an unreadable stamp refuses


def test_replayed_clock(ready):
    now = clock("09:36:09")
    assert why(aaa(), wall=now + timedelta(seconds=WC.CONTINUITY_SEC)) == []
    assert why(aaa(), wall=now + timedelta(seconds=WC.CONTINUITY_SEC + 1)) == ["replayed_clock"]
    assert why(aaa(), wall=now - timedelta(days=7)) == ["replayed_clock"]


def test_pass_over_budget(ready):
    assert why(aaa(), elapsed=LC.LUK_PASS_BUDGET_SEC - 0.1) == []
    assert why(aaa(), elapsed=LC.LUK_PASS_BUDGET_SEC) == ["pass_over_budget"]
    assert why(aaa(), elapsed=None) == ["pass_over_budget"]


# ── the event doc ────────────────────────────────────────────────────────────────────────────────────────────────
SPEC_EVENT = json.loads(r'''
{"_id": "ORH:2026-12-30|AAA|opening_range_high|confirmed_aplus", "rec": "event", "schema": 1,
 "family": "ORH", "date": "2026-12-30", "symbol": "AAA", "setup": "opening_range_high", "state": "confirmed_aplus",
 "board": "luk", "phase": "rth", "lists": {"luk_leader": "09:36", "luk_potent": "09:36"},
 "engine_state": "aplus", "read_src": "ring", "frame": "1m", "bar_t": "2026-12-30 09:35",
 "trigger": 41.2, "stop": 40.6, "stop_src": "lod", "risk_pct": 1.4563, "r_usd": 0.6, "lod": 40.6,
 "adr_pct": 5.1, "daily_judged": true,
 "met": ["the first 1-minute candle after the open", "took out the opening range high", "inside his candle window (first 60 minutes)", "within 3% of the low of day", "stop within 5% and half the 20-day ADR"],
 "missing": [],
 "pass_at": "2026-12-30T09:36:09-05:00", "seen_at": "2026-12-30T09:36:21-05:00", "lag_sec": 81.0,
 "quote": {"px": 41.36, "at": "2026-12-30T09:36:08-05:00", "state": "confirmed"},
 "sources": {"bars": "Massive 1-minute bars, Luk pass", "quote": "Massive snapshot last trade, same pass"},
 "timing": "no_limit", "own_route": null}''')


def test_the_event_doc_is_the_frozen_one():
    ev = aaa()
    assert {k: v for k, v in ev.items() if k != "criteria"} == SPEC_EVENT
    assert [c["key"] for c in ev["criteria"]] == ["first_candle", "trigger_break", "in_window", "no_chase", "stop_width"]
    assert "🥇" in CO.compose(ev)["title"]


def test_the_member_doc_has_no_level_no_price_and_no_criteria():
    ev = fff()
    assert ev["new_on"] == ["gajjala"] and ev["phase"] == "rth" and ev["timing"] == "record_only"
    assert not {"trigger", "stop", "criteria", "met", "missing", "quote"} & set(ev)
    assert CL.member_event("x", session_iso=D, now=t("09:29:59"), at=t("09:30:05"), lists={}, new_on=["luk"],
                           snapshot_at=t("09:29:59"))["phase"] == "pre"


# ── source guards of the pure modules ────────────────────────────────────────────────────────────────────────────
PURE = ("classify.py", "compose.py", "transitions.py")
BANNED = {"push", "requests", "live_feed", "live_hub", "pymongo", "socket", "websockets"}


def impure(src: str) -> list:
    bad = []
    for n in ast.walk(ast.parse(src)):
        names = []
        if isinstance(n, ast.Import):
            names = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            names = [f"{n.module or ''}.{a.name}" for a in n.names]
        bad += [m for m in names if BANNED & set(m.split("."))]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("now", "today", "utcnow"):
            bad.append(n.func.attr + "()")
    return bad


@pytest.mark.parametrize("name", PURE)
def test_the_pure_modules_have_no_network_sender_or_clock(name):
    src = (Path(CL.__file__).parent / name).read_text(encoding="utf-8")
    assert impure(src) == []
    if name != "transitions.py":                                      # it reads one constant of Gajjala's store module
        assert "store" not in {a.name.split(".")[-1] for n in ast.walk(ast.parse(src))
                               if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}


@pytest.mark.parametrize("src", ["import requests", "from push import hooks", "from chart_maps import live_hub",
                                 "x = datetime.now()", "date.today()"])
def test_NEGATIVE_the_purity_guard_bites(src):
    assert impure(src)
