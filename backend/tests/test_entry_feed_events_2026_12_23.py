"""🧭 Entry feed B1 — the publisher, the event log, the seq counter, the status doc (spec 2026-12-23 §5 B1, C5).

Acceptance map: "Concurrent workers / timeout-retry can't duplicate" → test_concurrent_publish_idempotent,
test_interleaved_publishers_whole_session_read.
"""
from __future__ import annotations

import copy
import threading
from datetime import timedelta

import pytest

from chart_maps.entry_feed import build as B
from chart_maps.entry_feed import constants as EC
from chart_maps.entry_feed import events as EV
from chart_maps.entry_feed import publish as PB
from chart_maps.entry_feed import readonly as RO
from chart_maps.gajjala import store as GS
from tests.test_entry_feed_normalize_2026_12_23 import (GG_NOW, GG_WALL, HALTS_OK, ISO, LUK_NOW, LUK_WALL, FakeColl,
                                                        FakeDb, et, gg_doc, gg_pass, gg_read, gg_store, luk_doc,
                                                        luk_short_doc, luk_store, sf_db, sf_doc)


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(EC, "ENTRY_FEED_PUBLISH_ON", True)
    PB._INDEXED.clear()


def _pub(st, db, now=GG_NOW, wall=GG_WALL, strategy=EC.GG, extra=None):
    return PB.after_gate(strategy, st, ISO, now, cron=True, extra=extra if extra is not None else HALTS_OK, db=db,
                         wall=lambda: wall)


def _events(db):
    return sorted(db[EC.EVENTS].docs.values(), key=lambda d: d["seq"])


def test_publish_writes_snapshot_events_status_and_only_feed_collections():
    st, colls = gg_store([gg_doc()])
    db = FakeDb()
    out = _pub(st, db)
    assert out == {"published": True, "why": "published", "strategy": EC.GG, "n": 2, "events": 2}
    assert set(db) <= set(EC.WRITE_COLLS)
    snap = db[EC.SNAPSHOT].docs[f"{ISO}|{EC.GG}|long"]
    assert snap["n"] == 2 and snap["schema"] == EC.FEED_SCHEMA and len(snap["candidates"]) == 2
    assert snap["coverage"]["pass_stale"] is False
    evs = _events(db)
    assert [e["seq"] for e in evs] == [1, 2] and {e["prev_state"] for e in evs} == {None}
    assert {e["_id"] for e in evs} == {f"{c['id']}|{c['state']}" for c in snap["candidates"]}
    status = db[EC.STATUS].docs[EC.GG]
    assert status["published_n"] == 2 and status["last_ok_at"] == GG_WALL and status["last_publish_lag_s"] == 100.0
    assert all(not c.writes for c in colls.values())             # the GG stores are read, never written
    assert any(spec == (("published_at", 1),) and kw.get("expireAfterSeconds") == EC.FEED_EVENTS_TTL_DAYS * 86400
               for spec, kw in db[EC.EVENTS].indexes)


def test_republish_same_states_adds_no_event_and_a_transition_adds_one():
    st, colls = gg_store([gg_doc()])
    db = FakeDb()
    _pub(st, db)
    assert _pub(st, db)["events"] == 0
    colls[GS.READS].docs[f"{ISO}|AKAN"]["setups"]["bull_flag"]["state"] = "triggered"
    out = _pub(st, db)
    assert out["events"] == 1
    last = _events(db)[-1]
    assert last["state"] == "previous_aplus" and last["prev_state"] == "current_aplus" and last["seq"] == 3


def test_concurrent_publish_idempotent():
    """Two workers race the same pass: both read the prior snapshot before either writes (simulated by an events
    pre-check that never sees the other's write). The insert's DuplicateKey keeps ONE event per transition."""
    st, _ = gg_store([gg_doc()])
    db = FakeDb()

    class Racing(FakeColl):
        def find_one(self, q=None, projection=None, sort=None):
            return None                                         # the pre-check never sees the other worker
    db[EC.EVENTS] = Racing()
    db[EC.SNAPSHOT] = Racing()                                  # … nor the other worker's snapshot
    a, b = _pub(st, db), _pub(st, db)
    assert a["events"] == 2 and b["events"] == 0
    assert a["published"] and b["published"]
    ids = [e["_id"] for e in db[EC.EVENTS].docs.values()]
    assert len(ids) == len(set(ids)) == 2
    assert db[EC.STATE].docs[EC.SEQ_ID]["n"] == 4               # the loser spent seqs; they are never used


def test_concurrent_publish_threads_one_event_per_transition():
    st, _ = gg_store([gg_doc("A1"), gg_doc("B2"), gg_doc("C3")])
    db = FakeDb()
    for name in EC.WRITE_COLLS:
        db[name]
    outs = []
    ts = [threading.Thread(target=lambda: outs.append(_pub(st, db))) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert all(o["published"] for o in outs)
    evs = list(db[EC.EVENTS].docs.values())
    assert len(evs) == 6 and len({e["_id"] for e in evs}) == 6
    assert len({e["seq"] for e in evs}) == 6


def test_interleaved_publishers_whole_session_read():
    """Seq is handed out server-side, but commits can land out of seq order: a since-read may miss a late commit
    (documented); the whole-session read sees every event, deduped."""
    db = FakeDb()
    s1, s2 = EV.next_seq(db[EC.STATE]), EV.next_seq(db[EC.STATE])
    assert (s1, s2) == (1, 2)
    late = {"_id": "c1-a|current_aplus", "seq": s1, "session": ISO, "strategy": EC.GG, "state": "current_aplus"}
    early = {"_id": "c1-b|current_aplus", "seq": s2, "session": ISO, "strategy": EC.LUK, "state": "current_aplus"}
    assert EV.insert(db[EC.EVENTS], early) is True
    first = EV.read_since(db[EC.EVENTS], None)
    cur = EV.cursor_of(first, None)
    assert cur == 2
    assert EV.insert(db[EC.EVENTS], late) is True
    assert EV.read_since(db[EC.EVENTS], cur) == []              # the late commit is missed by a since-read …
    whole = EV.read_session(db[EC.EVENTS], ISO)
    assert [e["_id"] for e in whole] == ["c1-a|current_aplus", "c1-b|current_aplus"]   # … the session read sees it
    assert EV.insert(db[EC.EVENTS], late) is False              # a retry is a duplicate, never a second event
    assert "re-read with overlap" in EV.OVERLAP_TEXT


def test_interleaved_strategies_share_one_counter_distinct_seqs():
    db = FakeDb()
    gg, _ = gg_store([gg_doc()])
    lk, _ = luk_store([luk_doc()], [luk_short_doc()])
    _pub(gg, db)
    PB.after_gate(EC.LUK, lk, ISO, LUK_NOW, cron=True, extra={}, db=db, wall=lambda: LUK_WALL)
    PB.after_gate(EC.SF, sf_db([sf_doc()]), ISO, et(9, 56), cron=True, extra={}, db=db, wall=lambda: et(9, 56, 20))
    seqs = [e["seq"] for e in db[EC.EVENTS].docs.values()]
    assert len(seqs) == len(set(seqs)) == len(db[EC.EVENTS].docs) > 4
    assert {f"{ISO}|luk|long", f"{ISO}|luk|short", f"{ISO}|gajjala|long", f"{ISO}|stockfessor|long"} == set(
        db[EC.SNAPSHOT].docs)
    assert set(EV.read_session(db[EC.EVENTS], ISO, strategy=EC.LUK)[0]) >= {"seq", "candidate", "side"}


def test_publish_fault_lands_in_status_never_raises_and_the_pass_doc_is_unchanged():
    st, colls = gg_store([gg_doc()])
    colls[GS.READS].fail["find"] = RuntimeError("mongo down")
    before = copy.deepcopy(colls[GS.PASSES].docs)
    db = FakeDb()
    out = _pub(st, db)
    assert out["published"] is False and out["why"] == "error"
    s = db[EC.STATUS].docs[EC.GG]
    assert s["last_error"] == "CriticalRead" and s["last_error_at"] == GG_WALL
    assert f"{ISO}|{EC.GG}|long" not in db[EC.SNAPSHOT].docs     # the last good list is never wiped
    assert colls[GS.PASSES].docs == before


def test_a_write_fault_keeps_the_last_ok_stamp_and_records_the_error():
    st, _ = gg_store([gg_doc()])
    db = FakeDb()
    _pub(st, db)
    db[EC.SNAPSHOT].fail["replace_one"] = RuntimeError("disk")
    out = _pub(st, db, wall=GG_WALL + timedelta(seconds=300))
    s = db[EC.STATUS].docs[EC.GG]
    assert out["why"] == "error" and s["last_error"] == "RuntimeError" and s["last_ok_at"] == GG_WALL


def test_a_seq_fault_writes_no_event():
    st, _ = gg_store([gg_doc()])
    db = FakeDb()
    db[EC.STATE].fail["find_one_and_update"] = RuntimeError("x")
    assert _pub(st, db)["why"] == "error"
    assert db[EC.EVENTS].docs == {}


def test_no_db_writes_nothing_and_says_so(monkeypatch):
    monkeypatch.setattr(PB, "_db", lambda: None)
    st, colls = gg_store([gg_doc()])
    assert PB.after_gate(EC.GG, st, ISO, GG_NOW, cron=True)["why"] == "no_db"
    assert all(not c.writes for c in colls.values())


def test_unknown_strategy_refused():
    assert PB.after_gate("gg1", None, ISO, GG_NOW, cron=True, db=FakeDb())["why"] == "unknown_strategy"


def test_publish_lag_is_wall_minus_bar_close_not_pass_clock():
    st, _ = gg_store([gg_doc()])
    db = FakeDb()
    _pub(st, db, wall=et(10, 7, 10))
    c = [x for x in db[EC.SNAPSHOT].docs[f"{ISO}|{EC.GG}|long"]["candidates"] if x["setup"] == "bull_flag"][0]
    assert c["publish_lag_s"] == 130.0 and c["published_t"] == B.stamp(et(10, 7, 10))


def test_transitions_helper():
    rows = [{"id": "a", "state": "forming"}, {"id": "b", "state": "current_aplus"}, {"id": None, "state": "x"}]
    assert EV.transitions({"a": "forming"}, rows) == [(rows[1], None)]
    assert EV.transitions({"b": "forming"}, rows[1:2]) == [(rows[1], "forming")]


def test_next_seq_refuses_a_non_number():
    class Bad(FakeColl):
        def find_one_and_update(self, *a, **k):
            return {"_id": "seq", "n": "7"}
    with pytest.raises(RuntimeError):
        EV.next_seq(Bad())


def test_read_feed_recomputes_with_the_request_clock_and_is_read_only():
    st, _ = gg_store([gg_doc()])
    db = FakeDb()
    _pub(st, db)
    log = RO.ReadLog(GG_WALL)
    rdb = RO.read_db(db, log=log)
    now_ok = GG_WALL
    a = EV.read_feed(rdb, now_ok)
    c = [x for x in a["snapshot"] if x["setup"] == "bull_flag"][0]
    assert c["signal_ok"]["ok"] is True and c["age_s"] == 100.0
    later = EV.read_feed(rdb, B.aware(c["bar_close_t"]) + timedelta(seconds=400), session=ISO)
    c2 = [x for x in later["snapshot"] if x["setup"] == "bull_flag"][0]
    assert c2["signal_ok"]["ok"] is False and "not_fresh" in c2["signal_ok"]["why_not"]
    assert a["cursor"] == 2 and EV.read_feed(rdb, now_ok, since=2)["events"] == []
    assert a["status"][EC.GG]["last_ok_at"] == B.stamp(GG_WALL)                # datetimes served as stamps
    assert all(isinstance(e["published_at"], dict) for e in a["events"])
    assert set(a) == {"schema", "as_of", "cursor", "snapshot", "events", "status", "coverage", "note", "serve_keys"}
    assert EV.read_feed(rdb, now_ok, state="watching")["snapshot"][0]["state"] == "watching"
    assert log.refused == []
    with pytest.raises(PermissionError):
        rdb[EC.EVENTS].insert_one({"_id": "x"})


def _luk_side(lk, db, side, wall):
    return PB.after_gate(EC.LUK, lk, ISO, LUK_NOW, cron=True, extra={"sides": (side,)}, db=db, wall=lambda: wall)


def test_refix_luk_short_call_never_clobbers_the_long_count_or_lag():
    """REFIX (B1 status): Luk publishes long then short in two calls; the short call must not overwrite the long
    call's count or its measured lag (the number HIS CALL #12 is sized from)."""
    lk, _ = luk_store([luk_doc()], [luk_short_doc()])
    db = FakeDb()
    long_out = _luk_side(lk, db, "long", LUK_WALL)
    s1 = copy.deepcopy(db[EC.STATUS].docs[EC.LUK])
    assert long_out["n"] > 0 and s1["published_n_by_side"] == {"long": long_out["n"]}
    long_lag = s1["last_publish_lag_s_by_side"].get("long")
    short_out = _luk_side(lk, db, "short", LUK_WALL + timedelta(seconds=5))
    s2 = db[EC.STATUS].docs[EC.LUK]
    assert s2["published_n_by_side"] == {"long": long_out["n"], "short": short_out["n"]}
    assert s2["published_n"] == long_out["n"] + short_out["n"]
    assert s2["last_publish_lag_s_by_side"].get("long") == long_lag            # the long lag survives the short call
    if long_lag is not None:
        assert s2["last_publish_lag_s"] >= long_lag


def test_refix_status_per_side_merge_with_seeded_values():
    """The exact demonstration from the finding: long 40 rows / 212 s, then a short publish of 3 rows / no lag."""
    db = FakeDb()
    PB._status_ok(db, EC.LUK, ISO, LUK_WALL, {"long": (40, 212.0)})
    PB._status_ok(db, EC.LUK, ISO, LUK_WALL + timedelta(seconds=5), {"short": (3, None)})
    s = db[EC.STATUS].docs[EC.LUK]
    assert s["published_n"] == 43 and s["published_n_by_side"] == {"long": 40, "short": 3}
    assert s["last_publish_lag_s"] == 212.0 and s["last_publish_lag_s_by_side"] == {"long": 212.0}
    PB._status_ok(db, EC.LUK, ISO, LUK_WALL + timedelta(seconds=300), {"short": (2, 9.5)})
    s = db[EC.STATUS].docs[EC.LUK]
    assert s["published_n"] == 42 and s["last_publish_lag_s_by_side"] == {"long": 212.0, "short": 9.5}
    assert s["last_publish_lag_s"] == 212.0                                     # the largest last-measured lag


def test_refix_NEGATIVE_a_pass_with_no_current_aplus_never_writes_a_none_lag():
    """GG / SF: a pass with no current A+ (lag None) keeps the last measured lag; None is never stored."""
    db = FakeDb()
    PB._status_ok(db, EC.GG, ISO, GG_WALL, {"long": (2, 100.0)})
    PB._status_ok(db, EC.GG, ISO, GG_WALL + timedelta(seconds=300), {"long": (1, None)})
    s = db[EC.STATUS].docs[EC.GG]
    assert s["last_publish_lag_s"] == 100.0 and s["published_n"] == 1
    assert s["last_ok_at"] == GG_WALL + timedelta(seconds=300)
    fresh = FakeDb()
    PB._status_ok(fresh, EC.SF, ISO, GG_WALL, {"long": (0, None)})
    sf = fresh[EC.STATUS].docs[EC.SF]
    assert "last_publish_lag_s" not in sf and sf["last_publish_lag_s_by_side"] == {} and sf["published_n"] == 0


def test_refix_NEGATIVE_a_new_session_resets_the_per_side_counts_and_junk_is_dropped():
    db = FakeDb()
    PB._status_ok(db, EC.LUK, "2026-12-21", LUK_WALL, {"long": (40, 212.0), "short": (3, None)})
    PB._status_ok(db, EC.LUK, ISO, LUK_WALL, {"long": (5, None)})
    s = db[EC.STATUS].docs[EC.LUK]
    assert s["published_n_by_side"] == {"long": 5} and s["published_n"] == 5 and s["session"] == ISO
    db[EC.STATUS].docs[EC.LUK]["last_publish_lag_s_by_side"] = {"long": "212", "short": True}
    db[EC.STATUS].docs[EC.LUK]["published_n_by_side"] = {"long": "5", "short": None}
    PB._status_ok(db, EC.LUK, ISO, LUK_WALL, {"short": (1, None)})
    s = db[EC.STATUS].docs[EC.LUK]
    assert s["published_n_by_side"] == {"short": 1} and s["last_publish_lag_s_by_side"] == {}


def test_refix_NEGATIVE_a_status_read_fault_still_writes_this_call_and_never_raises():
    db = FakeDb()
    db[EC.STATUS].fail["find_one"] = RuntimeError("x")
    PB._status_ok(db, EC.GG, ISO, GG_WALL, {"long": (2, 100.0)})
    s = db[EC.STATUS].docs[EC.GG]
    assert s["published_n"] == 2 and s["last_publish_lag_s"] == 100.0
