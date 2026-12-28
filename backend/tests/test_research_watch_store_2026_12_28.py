"""🔬 Research Watch List: the roster store (build spec 2026-12-28 §3.1, §3.2, R1).

Ajay 2026-12-28, relayed: "Pins survive daily ranking or filter changes until explicitly archived", "never create positions or
entries", "No new access permissions or production writes; use test fixtures".

The store is the house in-memory fake. `WRITES_ON` is patched for the edits and is False as committed. All tickers are made up.
"""
from __future__ import annotations

import ast
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pymongo.errors import DuplicateKeyError

from analyst_targets import read as R
from mcp_rs.tools import SYMBOL_RE
from research_watch import store
from sepa import prices
from tests._mcp_rs_fakes import FakeDb, RecColl

T0 = datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc)
PIN = "sensors|ZZAB"


class Coll(RecColl):
    """The house fake, a hook that runs just before one write, and no write but `update_one`."""

    def __init__(self, docs=None, fail=False):
        super().__init__(docs, fail=fail)
        self.before: list = []
        self.asked: list = []

    def update_one(self, q, upd, upsert=False):
        self.asked.append((q, upd, upsert))
        if self.before:
            self.before.pop(0)(self)
        return super().update_one(q, upd, upsert=upsert)


class Db(FakeDb):
    def __getitem__(self, name):
        if name not in self.colls:
            self.colls[name] = Coll(fail=name in self.fail_names)
        return self.colls[name]

    @property
    def pins(self):
        return self[store.PINS_COLL].docs

    @property
    def groups(self):
        return self[store.GROUPS_COLL].docs

    def calls(self) -> int:
        return sum(len(c.read_calls) + len(c.write_calls) for c in self.colls.values())


@pytest.fixture(autouse=True)
def _closed(monkeypatch):
    """No network and no real handle: a call that gets there is recorded, swallowed or not."""
    import socket
    seen: list = []

    def refuse(name):
        def _r(*a, **k):
            seen.append(name)
            raise AssertionError(f"forbidden call: {name}")
        return _r
    monkeypatch.setattr(socket.socket, "connect", refuse("connect"))
    monkeypatch.setattr(prices, "_get_mongo", refuse("_get_mongo"))
    monkeypatch.setattr(R, "handle", refuse("handle"))
    yield seen
    assert seen == []


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(store, "WRITES_ON", True)
    d = Db()
    for key, label, order in (("sensors", "Sensors", 10), ("motors", "Motors", 20)):
        d.groups[key] = store.new_group(key, label, kind="theme", order=order, now=T0, by="owner")
    yield d
    assert {w for _, w in d.write_calls()} <= {"update_one"}, "one kind of write only"
    assert set(d.colls) <= {store.PINS_COLL, store.GROUPS_COLL}, "two collections only"
    for doc in [*d.pins.values(), *d.groups.values()]:
        assert "@" not in json.dumps(doc, default=str)


def go(db, act, symbol="ZZAB", group="sensors", *, now=T0, **more):
    body = {"act": act, "symbol": symbol, "group": group, **more}
    if act == "add":
        body.setdefault("reason", "a made-up reason")
    out = store.act(body, now=now, db=db)
    assert set(out) == {"state", "text", "symbol", "group"} and out["text"] and "@" not in out["text"]
    return out


def later(n=1):
    return T0 + timedelta(hours=n)


def fill(db, n, *, group="motors", status="active"):
    for i in range(n):
        p = store.new_pin(group, f"ZZ{i:04d}", reason="r", now=T0, by="owner")
        db.pins[p["_id"]] = dict(p, status=status)


# ───────────────────────────────────────────── as committed
def test_NEG_writing_is_off_as_committed():
    assert store.WRITES_ON is False
    code = Path(store.__file__).read_text(encoding="utf-8")
    assert re.findall(r"^WRITES_ON = (\S+)", code, re.M) == ["False"]
    assert (store.SYMBOLS_MAX, store.GROUPS_MAX, store.DOCS_MAX) == (200, 40, 2000)
    assert (store.REASON_MAX, store.NOTE_MAX, store.LABEL_MAX, store.HISTORY_MAX) == (280, 500, 60, 50)
    assert store.ACTS == ("add", "archive", "review", "reason", "add_group")


@pytest.mark.parametrize("value", [False, None, 1, "True"])
def test_NEG_off_opens_and_reads_nothing(monkeypatch, value):
    monkeypatch.setattr(store, "WRITES_ON", value)
    d = Db()
    for body in [{"act": a, "symbol": "ZZAB", "group": "sensors", "reason": "r", "label": "New"} for a in store.ACTS] + [None, {}, "x"]:
        for handle in (d, None):
            assert store.act(body, now=T0, db=handle) == {"state": "off", "text": store.OFF_TEXT, "symbol": None, "group": None}
    assert d.colls == {} and d.calls() == 0
    with pytest.raises(PermissionError):
        store._write_db()


def test_the_write_handle_is_the_apps_own_database(monkeypatch):
    monkeypatch.setattr(store, "WRITES_ON", True)
    d = Db()
    monkeypatch.setattr(prices, "_get_mongo", lambda: type("C", (), {"database": d})())
    assert store._write_db() is d
    d.groups["sensors"] = store.new_group("sensors", "Sensors", kind="theme", order=10, now=T0, by="owner")
    assert go(None, "add")["state"] == "added" and list(d.pins) == [PIN]


def test_NEG_no_database_is_an_error_and_never_added(monkeypatch):
    monkeypatch.setattr(store, "WRITES_ON", True)
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    assert go(None, "add")["state"] == "error"


# ───────────────────────────────────────────── the ticker
@pytest.mark.parametrize("raw, want", [
    ("ZZAB", "ZZAB"), (" zzab ", "ZZAB"), ("ZZM.A", "ZZM-A"), ("zzm.b", "ZZM-B"), ("ZZM.C", "ZZM-C"), ("ZZM-A", "ZZM-A"),
    ("ZZU.U", "ZZU.U"), ("ZZC.WS", "ZZC.WS"), ("ZZM.D", "ZZM.D"), ("Z", "Z"), ("ZZABCDEFGH", "ZZABCDEFGH")])
def test_normalize_keeps_our_stores_spelling(raw, want):
    assert store.normalize(raw) == want and store.normalize(want) == want and SYMBOL_RE.match(want)


@pytest.mark.parametrize("raw", ["ZZ-", "ZZ..A", "-ZZ", "ZZ.", ".ZZ", "ZZ.A.B", "ZZ-A-B", "1ZZ", "", " ", "ZZ AB", "ZZ|AB", "ZZ/A", "ZZ$", "ZZ\nAB",
                                 "ZZABCDEFGHI", "ZZß", "ＺＺ", "$ZZ", None, 5, True, ["ZZAB"], {"a": 1}, b"ZZAB"])
def test_NEG_normalize_refuses_junk(raw):
    assert store.normalize(raw) is None


# ───────────────────────────────────────────── add
def test_add_writes_one_whole_document(db):
    out = go(db, "add", " zzab ", reason="  sensor demand  ")
    assert out == {"state": "added", "text": out["text"], "symbol": "ZZAB", "group": "sensors"}
    assert db.pins == {PIN: {
        "_id": PIN, "group": "sensors", "symbol": "ZZAB", "status": "active", "rank": None, "reason": "sensor demand", "asked": None,
        "listing_note": None, "flags": [], "origin": None, "added_at": T0, "added_by": "owner", "repinned_at": None,
        "archived_at": None, "archive_note": None, "review": None, "updated_at": T0, "rev": 1, "history": []}}
    (q, upd, upsert), = db[store.PINS_COLL].asked
    assert q == {"_id": PIN} and list(upd) == ["$setOnInsert"] and upsert is True and "_id" not in upd["$setOnInsert"]


def test_add_keeps_what_he_typed_when_the_ticker_is_spelled_another_way(db):
    assert go(db, "add", "zzm.a")["symbol"] == "ZZM-A"
    assert db.pins["sensors|ZZM-A"]["asked"] == "zzm.a"


def test_add_twice_is_one_document_and_no_second_write(db):
    go(db, "add", reason="first")
    before = json.dumps(db.pins, default=str)
    out = go(db, "add", reason="second", now=later())
    assert out["state"] == "already"
    assert out["text"] == "Already pinned in this group. Your reason was not saved; use Edit reason."
    assert json.dumps(db.pins, default=str) == before and len(db[store.PINS_COLL].write_calls) == 1


def test_one_ticker_in_two_groups_is_two_pins(db):
    go(db, "add")
    go(db, "add", group="motors")
    assert go(db, "archive")["state"] == "archived"
    assert {k: p["status"] for k, p in db.pins.items()} == {PIN: "archived", "motors|ZZAB": "active"}


def test_a_ticker_no_store_knows_is_accepted(db):
    assert go(db, "add", "ZZNONE")["state"] == "added"


@pytest.mark.parametrize("symbol", ["ZZ-", "ZZ..A", "-ZZ", "", None, 7, ["ZZAB"], {"$ne": 1}])
def test_NEG_add_refuses_a_bad_symbol(db, symbol):
    out = go(db, "add", symbol)
    assert (out["state"], out["symbol"]) == ("bad_symbol", None) and db.pins == {} and db.calls() == 0


@pytest.mark.parametrize("group", ["nowhere", "", None, 7, ["sensors"], {"$ne": 1}, "sensors|x", "Sensors", "s" * 61, "\ud800"])
def test_NEG_add_refuses_a_bad_group(db, group):
    assert go(db, "add", group=group)["state"] == "bad_group" and db.pins == {}


@pytest.mark.parametrize("reason", [None, "", "   ", 7, ["r"], "r" * 281])
def test_NEG_add_refuses_a_bad_reason(db, reason):
    assert go(db, "add", reason=reason)["state"] == "bad_reason" and db.pins == {}
    assert store.act({"act": "add", "symbol": "ZZAB", "group": "sensors"}, now=T0, db=db)["state"] == "bad_reason"


def test_a_reason_at_the_limit_is_kept_whole(db):
    assert go(db, "add", reason="r" * 280)["state"] == "added" and len(db.pins[PIN]["reason"]) == 280


def test_the_limit_counts_active_names_not_pins(db):
    fill(db, 199)
    assert go(db, "add")["state"] == "added", "the 200th name"
    out = go(db, "add", "ZZNEW")
    assert out["state"] == "full" and "200" in out["text"] and "sensors|ZZNEW" not in db.pins
    assert go(db, "add", "ZZ0000")["state"] == "added", "a second group for a pinned name still fits"
    go(db, "archive")
    assert go(db, "add", "ZZNEW")["state"] == "added", "archiving makes room"
    assert go(db, "add")["state"] == "full" and db.pins[PIN]["status"] == "archived", "a re-pin is a new active name"


def test_NEG_archived_documents_count_toward_the_document_limit(db, monkeypatch):
    fill(db, store.DOCS_MAX, status="archived")
    out = go(db, "add")
    assert out["state"] == "full" and "2000" in out["text"] and len(db.pins) == store.DOCS_MAX
    assert go(db, "add", "ZZ0000", "motors")["state"] == "repinned", "no new document is needed"


# ───────────────────────────────────────────── archive and re-pin
def test_archive_twice(db):
    go(db, "add")
    assert go(db, "archive", now=later(1), note=" done ")["state"] == "archived"
    p = dict(db.pins[PIN])
    assert (p["status"], p["archived_at"], p["archive_note"], p["rev"], p["updated_at"]) == ("archived", later(1), "done", 2, later(1))
    assert p["history"] == [{"at": later(1), "act": "archive", "by": "owner", "text": "done"}]
    assert go(db, "archive", now=later(2), note="again")["state"] == "already_archived" and db.pins[PIN] == p


def test_archive_then_add_brings_the_same_document_back(db):
    go(db, "add", reason="first")
    db.pins[PIN].update(rank=3, flags=["weak_base"], origin={"seed_id": "s"}, listing_note="n")
    go(db, "archive", now=later(1), note="done")
    assert go(db, "add", reason="second", now=later(2))["state"] == "repinned"
    p = db.pins[PIN]
    assert len(db.pins) == 1 and p["status"] == "active" and p["reason"] == "second" and p["rev"] == 3
    assert (p["added_at"], p["repinned_at"], p["archived_at"], p["archive_note"]) == (T0, later(2), None, None)
    assert (p["rank"], p["flags"], p["origin"], p["listing_note"]) == (3, ["weak_base"], {"seed_id": "s"}, "n")
    assert [(h["act"], h["text"]) for h in p["history"]] == [("archive", "done"), ("add", "first")]


# ───────────────────────────────────────────── review and reason
def test_review_and_reason_change_only_their_own_fields(db):
    go(db, "add", reason="first")
    assert go(db, "review", now=later(1), note="read the filing")["state"] == "reviewed"
    assert db.pins[PIN]["review"] == {"at": later(1), "note": "read the filing"}
    assert go(db, "review", now=later(2))["state"] == "reviewed" and db.pins[PIN]["review"] == {"at": later(2), "note": None}
    assert go(db, "reason", now=later(3), reason="second")["state"] == "saved"
    p = db.pins[PIN]
    assert (p["reason"], p["rev"], p["added_at"], p["updated_at"], p["status"]) == ("second", 4, T0, later(3), "active")
    assert [(h["act"], h["text"], h["by"]) for h in p["history"]] == [
        ("review", "read the filing", "owner"), ("review", None, "owner"), ("reason", "first", "owner")]
    assert all(list(u) == ["$set"] and set(q) == {"_id", "rev"} and not up for q, u, up in db[store.PINS_COLL].asked[1:])


@pytest.mark.parametrize("act, more", [("review", {}), ("review", {"note": "n"}), ("reason", {"reason": "r2"})])
def test_NEG_an_archived_pin_is_not_edited(db, act, more):
    go(db, "add")
    go(db, "archive")
    before, writes = dict(db.pins[PIN]), len(db[store.PINS_COLL].write_calls)
    out = go(db, act, now=later(), **more)
    assert (out["state"], out["text"]) == ("is_archived", "This pin is archived. Re-pin it first.")
    assert db.pins[PIN] == before and len(db[store.PINS_COLL].write_calls) == writes


@pytest.mark.parametrize("act, more", [("archive", {}), ("review", {}), ("reason", {"reason": "r"})])
@pytest.mark.parametrize("symbol, group", [("ZZGONE", "sensors"), ("ZZAB", "motors"), ("ZZ-", "sensors"), ("ZZAB", None), (None, "sensors"),
                                           ("ZZAB", {"$ne": 1})])
def test_NEG_absent(db, act, more, symbol, group):
    go(db, "add")
    before = dict(db.pins[PIN])
    assert go(db, act, symbol, group, **more)["state"] == "absent" and db.pins == {PIN: before}


@pytest.mark.parametrize("act", ["archive", "review"])
def test_a_note_at_the_limit_and_one_over(db, act):
    go(db, "add")
    before = dict(db.pins[PIN])
    for note in ("n" * 501, 7, ["n"]):
        out = go(db, act, note=note)
        assert out["state"] == "bad_act" and "500" in out["text"] and db.pins[PIN] == before
    assert go(db, act, note="n" * 500)["state"] in ("archived", "reviewed")
    assert len(db.pins[PIN]["history"][-1]["text"]) == 500


@pytest.mark.parametrize("reason", [None, "", "r" * 281])
def test_NEG_an_edited_reason_follows_the_same_limit(db, reason):
    go(db, "add", reason="first")
    assert go(db, "reason", reason=reason)["state"] == "bad_reason" and db.pins[PIN]["reason"] == "first"


def test_history_is_cut_to_the_last_50(db):
    go(db, "add")
    for i in range(53):
        go(db, "review", note=f"n{i}", now=later(i))
    assert [h["text"] for h in db.pins[PIN]["history"]] == [f"n{i}" for i in range(3, 53)] and db.pins[PIN]["rev"] == 54


# ───────────────────────────────────────────── two edits at once
def test_two_edits_on_one_rev_both_land(db):
    go(db, "add", reason="first")
    db[store.PINS_COLL].before = [lambda c: go(db, "review", note="the other one")]
    assert go(db, "reason", reason="second")["state"] == "saved"
    p = db.pins[PIN]
    assert p["reason"] == "second" and p["review"]["note"] == "the other one" and p["rev"] == 3
    assert [h["act"] for h in p["history"]] == ["review", "reason"]


def test_NEG_an_edit_that_loses_every_try_is_an_error(db):
    go(db, "add", reason="first")

    def bump(c):
        c.docs[PIN]["rev"] += 1
    db[store.PINS_COLL].before = [bump] * store.TRIES
    assert go(db, "reason", reason="second")["state"] == "error" and db.pins[PIN]["reason"] == "first"
    assert len(db[store.PINS_COLL].asked) == 1 + store.TRIES


@pytest.mark.parametrize("raises", [True, False])
def test_two_first_adds_at_once_are_one_document(db, raises):
    def other(c):
        c.docs[PIN] = store.new_pin("sensors", "ZZAB", reason="the other one", now=T0, by="owner")
        if raises:
            raise DuplicateKeyError("dup")
    db[store.PINS_COLL].before = [other]
    out = go(db, "add", reason="mine")
    assert out["state"] == "already" and "not saved" in out["text"]
    assert list(db.pins) == [PIN] and db.pins[PIN]["reason"] == "the other one"


# ───────────────────────────────────────────── themes
def test_add_group_makes_a_key_and_goes_last(db):
    out = store.act({"act": "add_group", "label": " Motor & Motions 2 "}, now=T0, db=db)
    assert out["state"] == "added" and out["group"] == "motor_motions_2" and out["symbol"] is None
    assert db.groups["motor_motions_2"] == {"_id": "motor_motions_2", "label": "Motor & Motions 2", "kind": "theme", "order": 30,
                                            "note": None, "created_at": T0, "by": "owner"}
    assert go(db, "add", group="motor_motions_2")["state"] == "added"


def test_add_group_with_the_same_key_is_already(db):
    before = dict(db.groups)
    assert store.act({"act": "add_group", "label": "SENSORS!"}, now=T0, db=db)["state"] == "already"
    assert db.groups == before and db.write_calls() == []


def test_two_first_groups_at_once(db):
    def other(c):
        raise DuplicateKeyError("dup")
    db[store.GROUPS_COLL].before = [other]
    assert store.act({"act": "add_group", "label": "New"}, now=T0, db=db)["state"] == "already"


def test_group_limit(db):
    for i in range(37):
        db.groups[f"g{i}"] = store.new_group(f"g{i}", f"G {i}", kind="theme", order=100 + i, now=T0, by="owner")
    assert store.act({"act": "add_group", "label": "Last"}, now=T0, db=db)["state"] == "added"
    assert store.act({"act": "add_group", "label": "One more"}, now=T0, db=db)["state"] == "full" and len(db.groups) == 40
    assert store.act({"act": "add_group", "label": "Last"}, now=T0, db=db)["state"] == "already"


@pytest.mark.parametrize("label", [None, "", "  ", "&&", "__", 7, ["x"], "x" * 61])
def test_NEG_bad_label(db, label):
    out = store.act({"act": "add_group", "label": label}, now=T0, db=db)
    assert out["state"] == "bad_label" and out["group"] is None and db.calls() == 0


def test_a_label_at_the_limit(db):
    assert store.act({"act": "add_group", "label": "x" * 60}, now=T0, db=db)["state"] == "added"


# ───────────────────────────────────────────── junk and faults
@pytest.mark.parametrize("body", [
    None, [], "add", 7, {}, {"act": None}, {"act": "delete"}, {"act": ["add"]}, {"act": {"$ne": 1}}, {"act": "ADD"},
    {"act": "add", "symbol": "ZZAB", "group": "sensors", "reason": "r", "price": 1},
    {"act": "add", "symbol": "ZZAB", "group": "sensors", "reason": "r", "by": "someone"},
    {"act": "add", "symbol": "ZZAB", "group": "sensors", "reason": "r", "note": "n"},
    {"act": "archive", "symbol": "ZZAB", "group": "sensors", "reason": "r"},
    {"act": "add_group", "label": "New", "kind": "cohort"}, {"act": "add_group", "label": "New", 7: 1}])
def test_NEG_an_unknown_act_or_key_is_refused_before_the_store(db, body):
    assert store.act(body, now=T0, db=db)["state"] == "bad_act" and db.calls() == 0


@pytest.mark.parametrize("name", [store.PINS_COLL, store.GROUPS_COLL])
@pytest.mark.parametrize("act, more", [("add", {}), ("archive", {}), ("review", {}), ("reason", {"reason": "r"})])
def test_NEG_a_store_that_raises_is_an_error(db, name, act, more):
    db[name].fail = True
    out = go(db, act, **more)
    assert out["state"] == ("absent" if name == store.GROUPS_COLL and act != "add" else "error") and db.pins == {}
    assert store.act({"act": "add_group", "label": "New"}, now=T0, db=db)["state"] == ("error" if name == store.GROUPS_COLL else "added")


def test_NEG_a_write_that_fails_is_never_added(db):
    def boom(c):
        raise RuntimeError("mongodb://secret-host timed out")
    db[store.PINS_COLL].before = [boom]
    out = go(db, "add")
    assert out["state"] == "error" and "secret" not in out["text"] and db.pins == {}


def test_NEG_a_clock_that_is_not_a_time_is_an_error(db):
    assert go(db, "add", now=None)["state"] == "error" and db.pins == {}


# ───────────────────────────────────────────── read
def test_read_gives_everything_in_order_without_history(db):
    for sym, rank, hours in (("ZZLATE", None, 5), ("ZZB", None, 1), ("ZZA", None, 1), ("ZZTWO", 2, 9), ("ZZONE", 1, 9)):
        p = store.new_pin("sensors", sym, reason="r", now=later(hours), by="owner", rank=rank)
        db.pins[p["_id"]] = p
    db.pins["sensors|ZZA"]["added_at"] = later(1).astimezone(timezone.utc).replace(tzinfo=None)      # as Mongo hands it back
    go(db, "archive", "ZZTWO")
    db.groups["first"] = store.new_group("first", "First", kind="named", order=1, now=T0, by="owner")
    n = db.calls()
    out = store.read(db)
    assert set(out) == {"groups", "pins"} and db.calls() - n == 2
    assert [g["_id"] for g in out["groups"]] == ["first", "sensors", "motors"]
    assert [p["symbol"] for p in out["pins"]] == ["ZZONE", "ZZTWO", "ZZA", "ZZB", "ZZLATE"]
    assert out["pins"][1]["status"] == "archived" and all("history" not in p for p in out["pins"])
    assert db.pins["sensors|ZZTWO"]["history"], "the store keeps it"


def test_read_works_while_writing_is_off_and_an_empty_store_is_empty(monkeypatch):
    d = Db()
    monkeypatch.setattr(R, "handle", lambda: d)
    assert store.WRITES_ON is False and store.read() == {"groups": [], "pins": []} and d.write_calls() == []


@pytest.mark.parametrize("name", [store.PINS_COLL, store.GROUPS_COLL])
def test_NEG_read_on_a_dead_store_raises(name):
    with pytest.raises(R.StoreDown):
        store.read(Db(fail_names=[name]))


def test_NEG_read_without_a_handle_raises(monkeypatch):
    def down():
        raise RuntimeError("mongodb://secret-host")
    monkeypatch.setattr(R, "handle", down)
    with pytest.raises(R.StoreDown) as e:
        store.read()
    assert "secret" not in str(e.value)


# ───────────────────────────────────────────── the source
def test_NEG_the_source_holds_one_write_call_and_no_way_to_remove(db):
    tree = ast.parse(Path(store.__file__).read_text(encoding="utf-8"))
    called = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    from tests._mcp_rs_fakes import WRITE_NAMES
    assert called & set(WRITE_NAMES) == {"update_one"}
