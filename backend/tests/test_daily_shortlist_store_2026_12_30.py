"""Daily Shortlist: the store. Insert only, one `update_one` per report; a stored report never changes and never leaves."""
from __future__ import annotations

import copy
from datetime import timedelta

import pytest
from pymongo.errors import DuplicateKeyError

from daily_shortlist import constants as C
from daily_shortlist import store as T
from sepa import prices
from tests._mcp_rs_fakes import FakeDb
from tests.test_daily_shortlist_check_2026_12_30 import LEVELS, NOW, SAMPLE, no_net, post  # noqa: F401

SID, LID = SAMPLE["doc"]["_id"], LEVELS["doc"]["_id"]


class Handle:
    """What `sepa.prices._get_mongo` gives: a collection with its `.database`. Counts how often it is asked for."""

    def __init__(self, db):
        self.db, self.opened = db, 0

    def __call__(self):
        self.opened += 1
        return None if self.db is None else type("Coll", (), {"database": self.db})()


@pytest.fixture
def handle(monkeypatch):
    h = Handle(FakeDb())
    monkeypatch.setattr(prices, "_get_mongo", h)
    return h


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(C, "WRITES_ON", True)


def docs(db) -> dict:
    return db[C.COLL].docs


def test_stored_then_already_then_conflict(on, handle):
    said = T.put(post(), NOW)
    assert said == {"state": "stored", "text": C.STORED_TEXT, "id": SID}
    first = copy.deepcopy(docs(handle.db))
    assert first == {SID: dict(SAMPLE["doc"], received_at="2026-12-30T13:15:00Z")}
    assert T.put(post(), NOW + timedelta(minutes=5)) == {"state": "already", "text": C.ALREADY_TEXT, "id": SID}
    assert T.put(post(source="another chat"), NOW) == {"state": "conflict", "text": "A different report has this time. Nothing was changed.", "id": SID}
    assert docs(handle.db) == first and list(handle.db.colls) == [C.COLL]
    assert {w for _, w in handle.db.write_calls()} == {"update_one"} and len(handle.db.write_calls()) == 3


def test_three_reports_all_stay(on, handle):
    assert [T.put(b, NOW)["state"] for b in (post(LEVELS), post(), post(reported_at="2026-12-30T08:11:00-05:00"))] == ["stored"] * 3
    ok, (rows, total) = T.history(handle.db)
    assert ok and total == 3 and [d["_id"] for d in rows] == ["2026-12-30T13:11:00Z", SID, LID]
    assert T.latest(handle.db)[1]["_id"] == "2026-12-30T13:11:00Z"
    assert T.get(handle.db, LID) == (True, dict(LEVELS["doc"], received_at="2026-12-30T13:15:00Z"))


def test_an_older_report_sent_later_does_not_go_on_top(on, handle):
    T.put(post(), NOW)
    T.put(post(LEVELS), NOW)
    assert T.latest(handle.db)[1]["_id"] == SID


def test_the_list_is_the_newest_sixty_and_the_true_total():
    db = FakeDb()
    for i in range(65):
        db[C.COLL].insert_one({"_id": f"2026-10-01T00:{i // 60:02d}:{i % 60:02d}Z"})
    ok, (rows, total) = T.history(db)
    assert ok and len(rows) == C.HISTORY_LIST_MAX == 60 and total == 65 and rows[0]["_id"] == "2026-10-01T00:01:04Z"


def test_an_empty_store_is_an_answer():
    db = FakeDb()
    assert (T.latest(db), T.get(db, SID), T.history(db)) == ((True, None), (True, None), (True, ([], 0)))


def test_two_sends_that_meet_read_the_same_way(on, monkeypatch):
    db = FakeDb()
    T.put(post(), NOW, db)

    def meets(*a, **k):
        raise DuplicateKeyError("a message with a host")
    monkeypatch.setattr(db[C.COLL], "update_one", meets)
    assert T.put(post(), NOW, db)["state"] == "already" and T.put(post(source="x"), NOW, db)["state"] == "conflict"


# ───────────────────────────────────────────── off, down, refused
@pytest.mark.parametrize("value", [False, None, 1, "yes"])
@pytest.mark.parametrize("body", [post(), None, {"x": 1}])
def test_NEG_off_answers_before_anything_is_opened(handle, monkeypatch, value, body):
    monkeypatch.setattr(C, "WRITES_ON", value)
    db = FakeDb()
    want = {"state": "off", "text": "Saving is off. Nothing was saved.", "id": None}
    assert T.put(body, NOW) == want and T.put(body, NOW, db) == want
    assert handle.opened == 0 and db.colls == {} and handle.db.colls == {}
    with pytest.raises(PermissionError):
        T._write_db()
    assert handle.opened == 0


def test_NEG_a_refused_report_opens_nothing(on, handle):
    said = T.put(post(v=2), NOW)
    assert (said["state"], said["id"]) == ("bad_shape", None) and said["text"].endswith("Nothing was saved.") and handle.opened == 0


def test_NEG_a_store_that_is_down_is_an_error_never_no_report(on, monkeypatch):
    down = FakeDb(fail_names=[C.COLL])
    for db in (down, None):
        assert (T.latest(db), T.get(db, SID), T.history(db)) == ((False, None),) * 3
    assert T.put(post(), NOW, down) == {"state": "error", "text": C.UNCONFIRMED_TEXT, "id": None}
    monkeypatch.setattr(prices, "_get_mongo", Handle(None))
    assert T.read_db() is None and T.put(post(), NOW)["state"] == "error"
