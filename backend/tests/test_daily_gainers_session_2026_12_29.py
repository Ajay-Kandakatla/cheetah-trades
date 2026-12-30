"""Daily Gainers: which session, until when, and the one-doc store."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from daily_gainers import constants as C
from daily_gainers import session as SS
from daily_gainers import store as ST
from tests._daily_gainers_fakes import ET, S, S_ISO, Db, no_net, utc  # noqa: F401


def et(*a):
    return datetime(*a, tzinfo=ET)


@pytest.mark.parametrize("now, want", [
    (et(2026, 12, 29, 16, 0, 29), date(2026, 12, 28)),
    (et(2026, 12, 29, 16, 0, 30), S),
    (et(2026, 12, 24, 13, 0, 29), date(2026, 12, 23)),                     # half day
    (et(2026, 12, 24, 13, 0, 30), date(2026, 12, 24)),
    (et(2026, 12, 25, 18, 0), date(2026, 12, 24)),                         # holiday
    (et(2026, 12, 26, 12, 0), date(2026, 12, 24)),                         # Saturday after it
    (et(2026, 12, 28, 9, 0), date(2026, 12, 24)),                          # Monday before the open
    (datetime(2026, 12, 29, 21, 0, 29), date(2026, 12, 28)),               # naive = UTC
    (datetime(2026, 12, 29, 21, 0, 30), S),
    (utc(2026, 7, 15, 20, 0, 30), date(2026, 7, 15)),                      # summer: 16:00:30 EDT
    (utc(2026, 7, 15, 20, 0, 29), date(2026, 7, 14)),
])
def test_last_completed(now, want):
    assert SS.last_completed(now) == want


def test_build_from_due_at_and_current_until():
    assert SS.build_from(S) == et(2026, 12, 29, 20, 0)
    assert SS.due_at(S) == et(2026, 12, 30, 4, 0)
    assert SS.current_until(S) == et(2026, 12, 30, 16, 0, 30)
    assert SS.due_at(date(2026, 12, 24)) == et(2026, 12, 28, 4, 0)         # over the holiday and the weekend
    assert SS.current_until(date(2026, 12, 23)) == et(2026, 12, 24, 13, 0, 30)
    assert SS.build_from(date(2026, 7, 15)).utcoffset() == timedelta(hours=-4)


def test_sessions_between_and_day_of():
    assert SS.sessions_between(date(2026, 12, 21), S) == 5                 # 12-25 is not a session
    assert SS.sessions_between(S, S) == 0
    assert SS.day_of("2026-12-29T05:00:00") == S
    assert SS.day_of(None) is None and SS.day_of("junk") is None


# ── the store ────────────────────────────────────────────────────────────────────────────────────────────────────
def doc(closed, day=S_ISO, **kw):
    return {"_id": day, "complete": True, "coverage": {"closed": closed}, "tiles": [{"symbol": "AA.B", "tile": {"n": 1}}], **kw}


def test_put_written_then_have_and_the_stored_doc_stays():
    db = Db()
    assert ST.put(db, doc(10)) == "written"
    assert ST.put(db, doc(99)) == "have"
    assert db.data[C.COLL][0]["coverage"]["closed"] == 10 and db.writes == [C.COLL]


@pytest.mark.parametrize("closed, state, kept", [(9, "thinner", 10), (10, "written", 10), (11, "written", 11)])
def test_a_rebuild_never_replaces_a_list_with_more_confirmed_closes(closed, state, kept):
    db = Db({C.COLL: [doc(10)]})
    assert ST.put(db, doc(closed, mark="new"), rebuild=True) == state
    assert db.data[C.COLL][0]["coverage"]["closed"] == kept
    assert ("mark" in db.data[C.COLL][0]) is (state == "written")


def test_put_replaces_an_incomplete_doc_and_touches_no_other():
    db = Db({C.COLL: [doc(5, "2026-12-28"), {"_id": S_ISO, "complete": False}]})
    assert ST.put(db, doc(7)) == "written"
    assert db.data[C.COLL][0] == doc(5, "2026-12-28") and db.data[C.COLL][1] == doc(7)


def test_newest_get_and_tile():
    db = Db({C.COLL: [doc(1, "2026-12-24"), doc(2, "2026-12-28"), {**doc(3), "complete": False}]})
    ok, got = ST.newest(db, S)
    assert ok and got["_id"] == "2026-12-28" and "tiles" not in got
    assert ST.newest(db, date(2026, 12, 23)) == (True, None)
    assert "tiles" not in ST.get(db, S)[1]
    assert ST.tile(db, "2026-12-28", "AA.B") == (True, {"n": 1})           # a dotted symbol
    assert ST.tile(db, "2026-12-28", "ZZZZ") == (True, None)


def test_NEGATIVE_an_unreadable_store_is_not_an_empty_one():
    db = Db({C.COLL: [doc(1)]})
    db.fail.add(C.COLL)
    assert ST.newest(db, S) == ST.get(db, S) == ST.tile(db, S_ISO, "AA.B") == (False, None)
    db.fail_write.add(C.COLL)
    with pytest.raises(RuntimeError):
        ST.put(db, doc(1))
