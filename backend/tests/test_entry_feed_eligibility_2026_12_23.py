"""🧭 Entry feed B1 — THE signal rule (build.signal_ok), at publish and at serve (spec 2026-12-23 §5 B1).

Acceptance map: "A prior A+ / stopped setup never becomes a new entry" (test_previous_and_stopped_never_ok) and "A
missing quote / failed scan can't become a pass" (test_failed_or_stale_pass_not_ok, test_on_demand_never_published).
Every missing input reads NOT ok.
"""
from __future__ import annotations

import copy
from datetime import timedelta

import pytest

from chart_maps.entry_feed import build as B
from chart_maps.entry_feed import constants as EC
from chart_maps.entry_feed import publish as PB
from chart_maps.entry_feed import schema as SC
from chart_maps.gajjala import store as GS
from tests.test_entry_feed_normalize_2026_12_23 import (GG_NOW, GG_WALL, HALTS_OK, ISO, FakeDb, build_gg, build_luk,
                                                        by, et, gg_doc, gg_pass, gg_read, gg_store, luk_doc,
                                                        luk_pass, luk_read, luk_store)


def _ok_row():
    st, _ = gg_store([gg_doc()])
    c = by(build_gg(st, extra=HALTS_OK)["candidates"]["long"], setup="bull_flag")[0]
    assert c["signal_ok"]["ok"] is True                         # the positive control every negative breaks
    return c


def test_current_aplus_is_ok_at_publish():
    c = _ok_row()
    assert B.signal_ok(c, GG_WALL) == {"ok": True, "why_not": []}


def test_previous_and_stopped_never_ok():
    setups = {"bull_flag": gg_read("triggered"), "kiss_fly": gg_read("stopped", setup="kiss_fly"),
              "horizontal_fade": gg_read("aplus", setup="horizontal_fade", entry_bar_t=f"{ISO} 10:00")}
    st, _ = gg_store([gg_doc(setups=setups)])
    rows = build_gg(st, extra=HALTS_OK)["candidates"]["long"]
    assert {c["setup"]: c["state"] for c in rows} == {"bull_flag": "previous_aplus", "kiss_fly": "stopped",
                                                      "horizontal_fade": "previous_aplus"}
    for c in rows:
        assert c["signal_ok"]["ok"] is False
        assert B.signal_ok(c, GG_WALL)["ok"] is False
    lk, _ = luk_store([luk_doc(setups={"pullback_reversal": luk_read("triggered"),
                                       "opening_range_high": luk_read("listed", setup="opening_range_high",
                                                                      listed_why="x"),
                                       "inside_day_pdh": luk_read("stopped", setup="inside_day_pdh")})])
    for c in build_luk(lk)["candidates"]["long"]:
        assert c["state"] in ("previous_aplus", "invalidated", "stopped") and c["signal_ok"]["ok"] is False


@pytest.mark.parametrize("state", [s for s in SC.FEED_STATES if s != "current_aplus"])
def test_every_other_state_is_never_ok(state):
    c = dict(_ok_row(), state=state)
    out = B.signal_ok(c, GG_WALL)
    assert out["ok"] is False and f"state:{state}" in out["why_not"]


def test_failed_or_stale_pass_not_ok():
    for p, want in [(gg_pass(status="failed"), "missing_data"), (gg_pass(errors=["alerts"]), "missing_data"),
                    (gg_pass(at=et(9, 40)), "stale"), (gg_pass(date="2026-12-21"), "stale"), (None, "missing_data")]:
        st, _ = gg_store([gg_doc()], pass_doc=p)
        c = by(build_gg(st, extra=HALTS_OK)["candidates"]["long"], setup="bull_flag")[0]
        assert c["coverage"]["reason"] == want, p
        assert c["signal_ok"]["ok"] is False and f"coverage:{want}" in c["signal_ok"]["why_not"]


def test_halts_fault_alone_is_not_a_failed_pass_but_reads_unknown():
    st, _ = gg_store([gg_doc()], pass_doc=gg_pass(errors=["halts"]))
    c = by(build_gg(st, extra={"halts": {"read_ok": False}})["candidates"]["long"], setup="bull_flag")[0]
    assert c["coverage"]["reason"] is None and c["coverage"]["halts"]["read_ok"] is False


def test_the_hooks_own_pass_block_wins_over_latest_cron():
    st, _ = gg_store([gg_doc()], pass_doc=gg_pass(status="failed"))
    extra = dict(HALTS_OK, **{"pass": {"date": ISO, "at": GG_NOW, "status": "ok", "errors": []}})
    c = by(build_gg(st, extra=extra)["candidates"]["long"], setup="bull_flag")[0]
    assert c["coverage"]["reason"] is None and c["signal_ok"]["ok"] is True


def test_read_not_rewritten_by_this_pass_is_not_reread():
    st, _ = gg_store([gg_doc(updated=et(10, 1))])
    c = by(build_gg(st, extra=HALTS_OK)["candidates"]["long"], setup="bull_flag")[0]
    assert c["coverage"]["reason"] == "not_reread" and c["signal_ok"]["ok"] is False


def test_bar_close_10s_in_the_future_not_ok():
    c = _ok_row()
    out = B.signal_ok(c, B.aware(c["bar_close_t"]) - timedelta(seconds=10))
    assert out["ok"] is False and "future_bar" in out["why_not"]


def test_yesterdays_bar_not_ok():
    c = _ok_row()
    y = dict(c, bar_close_t=B.stamp(B.aware(c["bar_close_t"]) - timedelta(days=1)))
    out = B.signal_ok(y, GG_WALL)
    assert out["ok"] is False and {"bar_not_in_session", "not_same_session"} <= set(out["why_not"])
    nxt = B.signal_ok(c, B.aware(c["bar_close_t"]) + timedelta(days=1))
    assert nxt["ok"] is False and "not_same_session" in nxt["why_not"]


def test_ok_at_publish_not_ok_400s_later():
    c = _ok_row()
    later = B.recompute(c, B.aware(c["bar_close_t"]) + timedelta(seconds=400))
    assert later["signal_ok"]["ok"] is False and "not_fresh" in later["signal_ok"]["why_not"]
    assert later["age_s"] == 400.0 and list(later) == list(SC.SERVE_KEYS)
    edge = B.recompute(c, B.aware(c["fresh_until"]))
    assert edge["signal_ok"]["ok"] is True                      # the window's own end is still inside it


@pytest.mark.parametrize("mut,why", [
    (lambda c: c["stop"].update(structural=False), "stop_not_structural"),
    (lambda c: c["stop"].update(px=None), "no_stop"),
    (lambda c: c.update(max_entry=None), "no_max_entry"),
    (lambda c: c.update(trigger=None), "no_trigger"),
    (lambda c: c.update(bar_close_t=None), "no_bar_close"),
    (lambda c: c.update(fresh_until=None), "no_fresh_until"),
    (lambda c: c.update(expiry_t=None), "no_expiry"),
    (lambda c: c["coverage"].update(reason="capped"), "coverage:capped"),
    (lambda c: c["coverage"].update(pass_stale=None), "pass_stale"),
    (lambda c: c.update(coverage=None), "no_coverage"),
    (lambda c: c["basis"].update(modeled=True), "modeled"),
    (lambda c: c["basis"].update(modeled=None), "modeled"),
    (lambda c: c["basis"].update(cron=False), "not_cron"),
    (lambda c: c["basis"].update(cron=1), "not_cron"),
    (lambda c: c.update(invalidation={"reason": "chase"}), "invalidated:chase"),
])
def test_each_missing_or_bad_input_fails_closed(mut, why):
    c = copy.deepcopy(_ok_row())
    mut(c)
    out = B.signal_ok(c, GG_WALL)
    assert out["ok"] is False and why in out["why_not"]


def test_no_clock_or_naive_clock_not_ok():
    c = _ok_row()
    for now in (None, "2026-12-22T10:06:40", GG_WALL.replace(tzinfo=None)):
        out = B.signal_ok(c, now)
        assert out["ok"] is False and "no_clock" in out["why_not"]


def test_malformed_rows_never_ok():
    for c in (None, {}, {"state": "current_aplus"}, [], "row"):
        assert B.signal_ok(c, GG_WALL) == {"ok": False, "why_not": ["not_a_candidate"]}


def test_feed_never_applies_the_lane_allow_list_or_age():
    c = _ok_row()
    lag = B.lag_s(GG_WALL, c["bar_close_t"])
    assert lag == 100.0 and B.signal_ok(c, B.aware(c["bar_close_t"]) + timedelta(seconds=200))["ok"] is True


def test_on_demand_never_published(monkeypatch):
    monkeypatch.setattr(EC, "ENTRY_FEED_PUBLISH_ON", True)
    st, colls = gg_store([gg_doc()])
    db = FakeDb()
    for kw in ({"cron": False}, {"cron": True, "extra": {"on_demand": True}}, {"cron": True, "extra": {"dry": True}},
               {"cron": None}, {"cron": "yes"}):
        out = PB.after_gate(EC.GG, st, ISO, GG_NOW, db=db, wall=lambda: GG_WALL, **kw)
        assert out["published"] is False and out["why"] in ("not_cron", "dry")
    assert dict(db) == {} or all(not c.writes for c in db.values())
    assert all(not c.writes for c in colls.values())


def test_switch_off_writes_nothing():
    assert EC.ENTRY_FEED_PUBLISH_ON is False
    st, _ = gg_store([gg_doc()])
    db = FakeDb()
    out = PB.after_gate(EC.GG, st, ISO, GG_NOW, cron=True, db=db, wall=lambda: GG_WALL)
    assert out == {"published": False, "why": "off", "strategy": EC.GG, "n": 0, "events": 0}
    assert dict(db) == {}


def test_luk_pass_failed_short_step_does_not_fail_long_side():
    lk, _ = luk_store([luk_doc()], pass_doc=luk_pass(errors=["shorts", "read:ZZZ"]))
    c = by(build_luk(lk)["candidates"]["long"], setup="pullback_reversal")[0]
    assert c["coverage"]["reason"] is None and c["signal_ok"]["ok"] is True
    lk2, _ = luk_store([luk_doc()], pass_doc=luk_pass(errors=["alerts"]))
    c2 = by(build_luk(lk2)["candidates"]["long"], setup="pullback_reversal")[0]
    assert c2["coverage"]["reason"] == "missing_data" and c2["signal_ok"]["ok"] is False
