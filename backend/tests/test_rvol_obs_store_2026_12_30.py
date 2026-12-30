"""rvol_obs.events / rvol_obs.store (2026-12-30) — spec_rvol B2. An in-memory collection; no Mongo."""
from __future__ import annotations

import copy
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from mcp_rs import bars_ro as BR
from rvol_obs import constants as C
from rvol_obs import events as EV
from rvol_obs import sources as SRC
from rvol_obs import store as ST
from tests.test_rvol_obs_serve_2026_12_30 import _match

EVENT_KEYS = {"_id", "v", "session", "symbol", "kind", "cohorts", "threshold", "rvol", "prior_session", "prior_rvol",
              "delta", "volume", "dollar_turnover", "context", "close_loc_pct", "half_day", "settled", "bar_written_at",
              "mode", "observation_only", "claimed_at"}
D0, D1 = "2026-12-28", "2026-12-29"
AT = datetime(2026, 12, 29, 20, 41, 7, tzinfo=BR.ET)


class EventColl:
    """update_one ($setOnInsert / $addToSet, upsert) and find, over a dict. `mode`: ok | raise | landed (written, then the
    answer is lost) | silent (a result that reports neither)."""

    def __init__(self):
        self.docs, self.mode, self.calls = {}, "ok", []

    def update_one(self, q, u, upsert=False):
        self.calls.append("update_one")
        assert upsert is True and set(u) == {"$setOnInsert", "$addToSet"} and "cohorts" not in u["$setOnInsert"]
        if self.mode == "raise":
            raise RuntimeError("down")
        key = q["_id"]
        if self.mode == "silent":
            return SimpleNamespace(upserted_id=None, matched_count=0)
        new = key not in self.docs
        if new:
            self.docs[key] = dict(copy.deepcopy(u["$setOnInsert"]), cohorts=[])
        tag = u["$addToSet"]["cohorts"]
        if tag not in self.docs[key]["cohorts"]:
            self.docs[key]["cohorts"].append(tag)
        if self.mode == "landed":
            raise RuntimeError("the answer was lost")
        return SimpleNamespace(upserted_id=key if new else None, matched_count=0 if new else 1)

    def find(self, q=None, proj=None):
        self.calls.append("find")
        if self.mode == "raise":
            raise RuntimeError("down")
        return [copy.deepcopy(d) for d in self.docs.values() if _match(d, q or {})]


class Untouchable:
    def __getattr__(self, name):
        raise AssertionError(f"the collection was touched: {name}")


@pytest.fixture
def shadow(monkeypatch):
    monkeypatch.setattr(C, "MODE", "shadow")


def rd(session=D0, **over):
    r = {"state": "ok", "settled": True, "as_of": session, "crossed": True, "accelerated": None, "rvol": 2.05,
         "prior_as_of": "2026-12-24", "prior_rvol": 0.9, "delta": 1.15, "volume": 2050000.0, "dollar_turnover": 39000000.0,
         "context": "up_high", "close_loc_pct": 91.0, "half_day": {"now": False, "prior": True},
         "written_at": "2026-12-29T16:30"}
    r.update(over)
    return r


def ev(sym="CCC", tag="bnf:recovered", session=D0, **over):
    return EV.events_for({sym: rd(session, **over)}, tags={sym: tag}, session=session)


# ── which reads are observations ─────────────────────────────────────────────────────────────────────────────────
def test_the_event_document_is_the_frozen_shape(shadow):
    coll = EventColl()
    assert ST.record(ev() + ev(tag="growth"), coll=coll, now=AT) == {"recorded": 1, "dup": 1, "failed": 0}
    (doc,) = coll.docs.values()
    assert set(doc) == EVENT_KEYS and json.loads(json.dumps(doc, allow_nan=False)) == {
        "_id": "RV:2026-12-28|CCC|cross", "v": 1, "session": "2026-12-28", "symbol": "CCC", "kind": "cross",
        "cohorts": ["bnf:recovered", "growth"], "threshold": 2.0, "rvol": 2.05, "prior_session": "2026-12-24",
        "prior_rvol": 0.9, "delta": 1.15, "volume": 2050000.0, "dollar_turnover": 39000000.0, "context": "up_high",
        "close_loc_pct": 91.0, "half_day": {"now": False, "prior": True}, "settled": True,
        "bar_written_at": "2026-12-29T16:30", "mode": "shadow", "observation_only": True,
        "claimed_at": "2026-12-29T20:41:07-05:00"}
    assert not [b for b in ("bnf", "oversold", "growth") if b in doc["_id"]]


@pytest.mark.parametrize("over", [{"settled": False}, {"state": "unavailable"}, {"crossed": False}, {"crossed": None},
                                  {"as_of": D1}])
def test_NEGATIVE_what_is_not_an_observation(shadow, over):
    r = rd()
    r.update(over)
    assert EV.events_for({"A": r}, tags={"A": "growth"}, session=D0) == []


def test_NEGATIVE_no_tag_no_event_and_acceleration_needs_its_level(shadow, monkeypatch):
    assert EV.events_for({"A": rd()}, tags={}, session=D0) == []
    assert [e["kind"] for e in ev(accelerated=True)] == ["cross"]                        # no level is set
    monkeypatch.setattr(C, "ACCEL_DELTA_MIN", 1.0)
    both = ev(accelerated=True)
    assert [(e["kind"], e["threshold"]) for e in both] == [("cross", 2.0), ("accel", 1.0)]
    assert len({e["_id"] for e in both}) == 2 and {e["kind"] for e in both} == set(C.KINDS)


# ── the writer ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("mode", ["off", "live", None])
def test_NEGATIVE_off_never_touches_the_collection(monkeypatch, mode):
    monkeypatch.setattr(C, "MODE", "shadow")
    events = ev()
    monkeypatch.setattr(C, "MODE", mode)
    monkeypatch.setattr(SRC, "db", lambda: (_ for _ in ()).throw(AssertionError("the database was asked for")))
    assert ST.record(events, coll=Untouchable()) == {"recorded": 0, "dup": 0, "failed": 0} == ST.record(events)
    assert ST.listing([D0], ["CCC"], coll=Untouchable()) == (True, []) == ST.listing([D0], ["CCC"])


def test_one_document_however_often_it_is_seen(shadow):
    coll = EventColl()
    assert ST.record(ev(), coll=coll)["recorded"] == 1
    for _ in range(3):
        assert ST.record(ev(rvol=9.9), coll=coll) == {"recorded": 0, "dup": 1, "failed": 0}
    (doc,) = coll.docs.values()
    assert doc["rvol"] == 2.05 and doc["cohorts"] == ["bnf:recovered"]                   # the first write stands


def test_NEGATIVE_a_failed_write_is_failed_and_the_next_build_records_once(shadow):
    coll = EventColl()
    coll.mode = "raise"
    assert ST.record(ev(), coll=coll) == {"recorded": 0, "dup": 0, "failed": 1} and coll.docs == {}
    coll.mode = "ok"
    assert ST.record(ev(), coll=coll)["recorded"] == 1 and len(coll.docs) == 1


def test_NEGATIVE_a_write_that_landed_but_lost_its_answer_reads_dup_next_time(shadow):
    coll = EventColl()
    coll.mode = "landed"
    assert ST.record(ev(), coll=coll)["failed"] == 1 and len(coll.docs) == 1
    coll.mode = "ok"
    assert ST.record(ev(), coll=coll) == {"recorded": 0, "dup": 1, "failed": 0} and len(coll.docs) == 1


def test_NEGATIVE_neither_answer_or_no_collection_is_failed(shadow, monkeypatch):
    coll = EventColl()
    coll.mode = "silent"
    assert ST.record(ev(), coll=coll) == {"recorded": 0, "dup": 0, "failed": 1}
    monkeypatch.setattr(SRC, "db", lambda: None)
    assert ST.record(ev()) == {"recorded": 0, "dup": 0, "failed": 1}
    monkeypatch.setattr(SRC, "db", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    assert ST.record(ev())["failed"] == 1 and ST.listing([D0], ["CCC"]) == (False, [])


def test_listing_is_cut_to_the_sessions_and_names(shadow, monkeypatch):
    coll = EventColl()
    for s in ("AAA", "BBB"):
        for d in ("2026-12-24", D0, D1):
            ST.record(ev(s, "growth", d), coll=coll)
    monkeypatch.setattr(SRC, "db", lambda: {C.COLL: coll})
    ok, docs = ST.listing([D0, D1], ["AAA", "ZZZ"])
    assert ok and [(d["session"], d["symbol"]) for d in docs] == [(D1, "AAA"), (D0, "AAA")]
    assert ST.listing([], ["AAA"]) == (True, []) == ST.listing([D0], [])
    coll.mode = "raise"
    assert ST.listing([D0], ["AAA"]) == (False, [])


# ── cooldown ─────────────────────────────────────────────────────────────────────────────────────────────────────
WEEK = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22"]


def test_cooldown_by_hand():
    b = EV.cooldown_blocks
    assert not any(b(last, WEEK[-1], WEEK, None) for last in WEEK)
    assert b(None, WEEK[-1], WEEK, 5) is False and b(WEEK[-1], WEEK[-1], WEEK, 5) is False
    assert b("2026-12-21", "2026-12-22", WEEK, 1) is True and b("2026-12-18", "2026-12-22", WEEK, 1) is False
    assert b("2026-12-15", "2026-12-22", WEEK, 5) is True and b("2026-12-14", "2026-12-22", WEEK, 5) is False
    assert b("2026-11-02", "2026-12-22", WEEK, 5) is False                                # older than every day given
    assert b("2026-12-23", "2026-12-22", WEEK, 5) is False                                # a later one never blocks back


def test_no_cooldown_makes_no_find_and_one_set_holds_a_repeat_back(shadow, monkeypatch):
    coll = EventColl()
    ST.record(ev(session="2026-12-21"), coll=coll)
    ST.record(ev(session="2026-12-22"), coll=coll)
    assert len(coll.docs) == 2 and "find" not in coll.calls
    monkeypatch.setattr(C, "COOLDOWN_SESSIONS", 5)
    assert ST.record(ev(session="2026-12-28"), coll=coll) == {"recorded": 0, "dup": 0, "failed": 0}
    assert coll.calls.count("find") == 1 and len(coll.docs) == 2
    assert ST.record(ev(session="2026-12-22", tag="growth"), coll=coll)["dup"] == 1       # the same close: only a tag
    assert ST.record(ev("DDD", session="2026-12-28"), coll=coll)["recorded"] == 1          # another name
    ST.record(ev(session="2026-12-30"), coll=coll)                                        # the 5th market day after 12-22
    assert len(coll.docs) == 3
    assert ST.record(ev(session="2026-12-31"), coll=coll)["recorded"] == 1                 # the 6th
    coll.mode = "raise"
    assert ST.record(ev("EEE"), coll=coll) == {"recorded": 0, "dup": 0, "failed": 1}
