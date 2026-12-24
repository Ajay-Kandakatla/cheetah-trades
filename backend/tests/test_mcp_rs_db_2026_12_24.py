"""🔌 Read-only MCP — the accessor and its wrappers (BUILD SPEC mcp 2026-12-24 §4.2 / §4.8 `test_mcp_rs_db`).

`effective_url` precedence; the factory spy receives the URL and the spec's client kwargs; the ping-failure codes with
no exception message in the logs; ReadColl refusals (each recorded); the cursor inventory (none — `find` is a list);
C10 — `bind` routes faults / refusals to the bound log, two calls get disjoint logs, the orphan log stops at 50.
No real Mongo anywhere (tests/conftest.py refuses pymongo.MongoClient for the session).
"""
from __future__ import annotations

import logging

import pytest

from mcp_rs import db as D
from tests import _mcp_rs_fakes as F

SECRET = "s3cr3t-pw-test"


# ── effective_url / db_name ───────────────────────────────────────────────────────────────────────────────────────
def test_mcp_mongo_url_wins_over_mongo_url(monkeypatch):
    monkeypatch.setenv("MCP_MONGO_URL", "mongodb://ro.example.test:27017")
    monkeypatch.setenv("MONGO_URL", "mongodb://rw.example.test:27017")
    assert D.effective_url() == "mongodb://ro.example.test:27017"


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_NEGATIVE_a_blank_mcp_mongo_url_falls_through_to_mongo_url(monkeypatch, blank):
    monkeypatch.setenv("MCP_MONGO_URL", blank)
    monkeypatch.setenv("MONGO_URL", "mongodb://rw.example.test:27017")
    assert D.effective_url() == "mongodb://rw.example.test:27017"


def test_neither_set_is_the_compose_default(monkeypatch):
    monkeypatch.delenv("MCP_MONGO_URL", raising=False)
    monkeypatch.delenv("MONGO_URL", raising=False)
    assert D.effective_url() == "mongodb://mongo:27017"


def test_the_url_is_read_at_call_time(monkeypatch):
    monkeypatch.delenv("MCP_MONGO_URL", raising=False)
    monkeypatch.setenv("MONGO_URL", "mongodb://a.example.test:1")
    first = D.effective_url()
    monkeypatch.setenv("MONGO_URL", "mongodb://b.example.test:2")
    assert (first, D.effective_url()) == ("mongodb://a.example.test:1", "mongodb://b.example.test:2")


def test_db_name_default_and_env(monkeypatch):
    monkeypatch.delenv("MONGO_DB", raising=False)
    assert D.db_name() == "cheetah"
    monkeypatch.setenv("MONGO_DB", "other_db_test")
    assert D.db_name() == "other_db_test"


def test_the_factory_receives_the_effective_url_and_the_spec_kwargs(monkeypatch):
    monkeypatch.setenv("MCP_MONGO_URL", "mongodb://ro.example.test:27017")
    fac = F.Factory()
    acc = D.Accessor(factory=fac)
    assert acc.ping() is None
    assert acc.ping() is None
    assert len(fac.made) == 1                                       # ONE client per accessor
    url, kw = fac.made[0]
    assert url == "mongodb://ro.example.test:27017"
    assert kw == {"serverSelectionTimeoutMS": 2000, "connectTimeoutMS": 2000, "socketTimeoutMS": 15000,
                  "maxPoolSize": 2, "retryWrites": False, "appname": "pounce-mcp-ro"}
    assert fac.client.commands == ["ping", "ping"]


def test_the_default_factory_uses_the_pinned_class_not_an_import(monkeypatch):
    made = []

    class Pinned:
        def __init__(self, url, **kw):
            made.append((url, kw))
            self.admin = self

        def command(self, name):
            return {"ok": 1}

    monkeypatch.setenv("MONGO_URL", "mongodb://pinned.example.test:1")
    monkeypatch.delenv("MCP_MONGO_URL", raising=False)
    acc = D.Accessor()
    acc.pin_client_class(Pinned)
    assert acc.ping() is None and made[0][0] == "mongodb://pinned.example.test:1"


def test_NEGATIVE_the_unpinned_default_factory_hits_the_session_refuser():
    """conftest replaces pymongo.MongoClient: an unpinned accessor's default factory gets it → unreachable code."""
    assert D.Accessor().ping() == D.ERR_UNREACHABLE


# ── ping failure codes; never str(exc) in the logs ────────────────────────────────────────────────────────────────
class ServerSelectionTimeoutError(Exception):
    pass


class OperationFailure(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


class AuthenticationFailed(Exception):
    pass


class ConfigurationError(Exception):
    pass


class InvalidURI(ConfigurationError):
    pass


@pytest.mark.parametrize("exc,code", [
    (ServerSelectionTimeoutError(f"h.invalid:27017 mongodb://u:{SECRET}@h"), D.ERR_UNREACHABLE),
    (ConnectionRefusedError("refused"), D.ERR_UNREACHABLE),
    (OperationFailure(f"Authentication failed {SECRET}", code=18), D.ERR_AUTH),
    (AuthenticationFailed(f"bad {SECRET}"), D.ERR_AUTH),
    (InvalidURI(f"mongodb://u:{SECRET}@bad"), D.ERR_CONFIG),
    (ConfigurationError(f"x {SECRET}"), D.ERR_CONFIG),
    (OperationFailure("other", code=2), D.ERR_UNREACHABLE),
])
def test_ping_failure_codes_and_no_message_in_the_logs(exc, code, caplog):
    caplog.set_level(logging.DEBUG)
    acc = D.Accessor(factory=F.Factory(ping_error=exc))
    assert acc.ping() == code
    text = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in text and "mongodb://" not in text
    assert type(exc).__name__ in text


def test_a_factory_that_raises_is_a_code_and_the_next_call_retries(caplog):
    caplog.set_level(logging.DEBUG)
    fac = F.Factory(raise_on_make=InvalidURI(f"mongodb://u:{SECRET}@bad"))
    acc = D.Accessor(factory=fac)
    assert acc.ping() == D.ERR_CONFIG
    fac.raise_on_make = None
    assert acc.ping() is None and len(fac.made) == 2
    assert SECRET not in " ".join(r.getMessage() for r in caplog.records)


def test_has_collections_is_a_read_of_the_names():
    acc = D.Accessor(factory=F.Factory(db=F.fake_db({"luk_reads": [{"_id": 1}]})))
    assert acc.has_collections(["luk_reads", "entry_feed_events"]) == {"luk_reads": True,
                                                                       "entry_feed_events": False}


# ── ReadColl / ReadDb refusals ────────────────────────────────────────────────────────────────────────────────────
def _rdb(db=None):
    return D.ReadDb(db if db is not None else F.FakeDb(), D.LogSlot())


@pytest.mark.parametrize("op", ["create_index", "insert_one", "update_one", "drop", "find_one_and_update",
                                "delete_many", "bulk_write", "aggregate", "watch"])
def test_NEGATIVE_readcoll_refuses_every_non_read_and_records_it(op):
    fake = F.FakeDb()
    rdb = _rdb(fake)
    lg = D.ReadLog()
    rdb.bind(lg)
    with pytest.raises(PermissionError):
        getattr(rdb["luk_reads"], op)({})
    assert lg.refused == [{"coll": "luk_reads", "op": op}]
    assert fake.write_calls() == []


def test_NEGATIVE_setting_an_attribute_is_refused():
    rdb = _rdb()
    lg = D.ReadLog()
    rdb.bind(lg)
    with pytest.raises(PermissionError):
        rdb["x"].foo = 1
    with pytest.raises(PermissionError):
        rdb.command("dropDatabase")
    assert lg.refused == [{"coll": "x", "op": "foo"}, {"coll": "db", "op": "command"}]


def test_the_four_reads_pass_and_find_is_a_list():
    db = F.fake_db({"c": [{"_id": 1, "a": 1}, {"_id": 2, "a": 2}]})
    rdb = _rdb(db)
    lg = D.ReadLog()
    rdb.bind(lg)
    c = rdb.get_collection("c")
    got = c.find({"a": 1})
    assert isinstance(got, list) and got == [{"_id": 1, "a": 1}]
    assert c.find_one({"_id": 2}) == {"_id": 2, "a": 2}
    assert c.count_documents({}) == 2
    assert c.distinct("a") == [1, 2]
    assert lg.n_reads == 4 and lg.faults == [] and lg.refused == []


@pytest.mark.parametrize("chain", ["limit", "skip"])
def test_NEGATIVE_no_cursor_chain_a_find_list_has_no_limit_or_skip(chain):
    """The inventory found no chained cursor call: `find` is a plain list (a pymongo chain would raise here; a
    `.sort("_id", 1)` would be a TypeError — list.sort takes no positional key)."""
    rdb = _rdb(F.fake_db({"c": [{"_id": 1}]}))
    with pytest.raises(AttributeError):
        getattr(rdb["c"].find({}), chain)(1)


def test_a_read_raise_is_a_fault_by_class_name_and_re_raised():
    rdb = _rdb(F.FakeDb(fail_names=("c",)))
    lg = D.ReadLog()
    rdb.bind(lg)
    with pytest.raises(RuntimeError):
        rdb["c"].find({})
    assert lg.faults == [{"coll": "c", "op": "find", "error_class": "RuntimeError"}]


def test_NEGATIVE_no_database_is_a_no_handle_fault_never_a_crash():
    def boom():
        raise ConnectionRefusedError("down")
    rdb = D.ReadDb(None, D.LogSlot(), resolver=boom)
    lg = D.ReadLog()
    rdb.bind(lg)
    c = rdb["luk_reads"]
    with pytest.raises(LookupError):
        c.find_one({})
    assert lg.faults == [{"coll": "luk_reads", "op": "handle", "error_class": "ConnectionRefusedError"},
                         {"coll": "luk_reads", "op": "find_one", "error_class": "NoHandle"}]


# ── C10: one log per call ─────────────────────────────────────────────────────────────────────────────────────────
def test_bind_routes_to_the_bound_log_and_two_calls_get_disjoint_logs():
    rdb = _rdb(F.FakeDb(fail_names=("bad",)))
    a, b = D.ReadLog(), D.ReadLog()
    rdb.bind(a)
    with pytest.raises(PermissionError):
        rdb["x"].insert_one({})
    rdb.unbind()
    rdb.bind(b)
    with pytest.raises(RuntimeError):
        rdb["bad"].find({})
    rdb.unbind()
    assert (a.refused, a.faults) == ([{"coll": "x", "op": "insert_one"}], [])
    assert (b.refused, b.faults) == ([], [{"coll": "bad", "op": "find", "error_class": "RuntimeError"}])


def test_a_collection_handed_out_before_the_bind_still_writes_to_the_current_log():
    """The injected stores hold ReadColl handles for life: they follow the SLOT, not the log of their birth."""
    rdb = _rdb()
    c = rdb["x"]
    first = D.ReadLog()
    rdb.bind(first)
    with pytest.raises(PermissionError):
        c.drop()
    second = D.ReadLog()
    rdb.bind(second)
    with pytest.raises(PermissionError):
        c.create_index("a")
    assert [r["op"] for r in first.refused] == ["drop"]
    assert [r["op"] for r in second.refused] == ["create_index"]


def test_the_orphan_log_stops_at_50_entries_and_counts_the_rest():
    rdb = _rdb()
    for i in range(D.ORPHAN_CAP + 7):
        with pytest.raises(PermissionError):
            getattr(rdb[f"c{i}"], "insert_one")({})
    orphan = rdb.current_log()
    assert orphan.cap == D.ORPHAN_CAP == 50
    assert len(orphan.refused) == 50 and orphan.dropped == 7


def test_NEGATIVE_a_calls_own_log_is_unbounded():
    lg = D.ReadLog()
    for i in range(D.ORPHAN_CAP + 5):
        lg.fault("c", "find", "X")
    assert len(lg.faults) == D.ORPHAN_CAP + 5 and lg.dropped == 0


def test_the_accessor_hands_out_one_readdb_with_one_slot():
    acc = D.Accessor(factory=F.Factory())
    r1, r2 = acc.read_db(), acc.read_db()
    assert r1 is r2
    lg = D.ReadLog()
    acc.read_db(lg)
    assert r1.current_log() is lg


# ── the read stores ───────────────────────────────────────────────────────────────────────────────────────────────
def test_read_store_gg_wraps_every_gs_all_name_and_never_ensures_indexes():
    from chart_maps.gajjala import store as GS
    fake = F.FakeDb()
    rdb = _rdb(fake)
    lg = D.ReadLog()
    st = D.read_store_gg(rdb, lg)
    assert all(isinstance(st.coll(n), D.ReadColl) for n in GS.ALL)
    st.ensure_indexes()                                             # a builder that tried: every index refused
    assert fake.write_calls() == []
    assert lg.refused and {r["op"] for r in lg.refused} == {"create_index"}


def test_read_store_luk_keeps_the_refused_names_refused():
    from chart_maps.luk import store as LS
    fake = F.FakeDb()
    rdb = _rdb(fake)
    st = D.read_store_luk(rdb, D.ReadLog())
    for n in LS.LOGICAL:
        assert isinstance(st.coll(n), D.ReadColl) and st.coll(n).name == LS.LOGICAL[n]
    assert isinstance(st.screens, D.ReadColl) and st.screens.name == LS.SCREENS
    assert st.short_reads_coll().name == LS.SHORT_READS and st.short_alerts_coll().name == LS.SHORT_ALERTS
    for n in LS.REFUSED:
        with pytest.raises(RuntimeError):
            st.coll(n)


# ── SPEC v2 mcp-ctx 2026-12-24 (package db) ───────────────────────────────────────────────────────────────────────
def test_the_egress_log_counts_toward_the_orphan_cap():
    lg = D.ReadLog(cap=3)
    lg.egress_attempt("requests")
    lg.refuse("c", "drop")
    lg.stray_client()
    lg.egress_attempt("requests")
    assert lg.egress == [{"kind": "requests"}] and lg.dropped == 1


def test_a_calls_egress_log_is_kind_only():
    lg = D.ReadLog()
    lg.egress_attempt(D.EGRESS_FETCH)
    assert lg.egress == [{"kind": "sepa.prices._fetch_one"}]


def test_lazy_read_coll_opens_no_client_until_a_read():
    fac = F.Factory(db=F.fake_db({"price_cache": [{"_id": 1, "symbol": "AAA"}]}))
    acc = D.Accessor(factory=fac)
    c = D.LazyReadColl("price_cache", acc.read_db())
    assert fac.made == []
    lg = D.ReadLog()
    acc.read_db(lg)
    assert c.find_one({"symbol": "AAA"}) == {"_id": 1, "symbol": "AAA"}
    assert len(fac.made) == 1 and lg.n_reads == 1


@pytest.mark.parametrize("op", ["update_one", "create_index", "drop", "aggregate"])
def test_NEGATIVE_lazy_read_coll_refuses_like_read_coll(op):
    fac = F.Factory()
    acc = D.Accessor(factory=fac)
    c = D.LazyReadColl("price_cache", acc.read_db())
    lg = D.ReadLog()
    acc.read_db(lg)
    with pytest.raises(PermissionError):
        getattr(c, op)({})
    with pytest.raises(PermissionError):
        c.anything = 1
    assert lg.refused == [{"coll": "price_cache", "op": op}, {"coll": "price_cache", "op": "anything"}]
    assert fac.db.write_calls() == []


def test_NEGATIVE_lazy_read_coll_with_no_database_is_a_fault_and_retries():
    fac = F.Factory(raise_on_make=ConnectionRefusedError("down"))
    acc = D.Accessor(factory=fac)
    c = D.LazyReadColl("price_cache", acc.read_db())
    lg = D.ReadLog()
    acc.read_db(lg)
    with pytest.raises(LookupError):
        c.find_one({})
    assert lg.faults == [{"coll": "price_cache", "op": "handle", "error_class": "ConnectionRefusedError"},
                         {"coll": "price_cache", "op": "find_one", "error_class": "NoHandle"}]
    fac.raise_on_make = None
    assert c.find_one({}) is None and lg.n_reads == 1


# ── the fakes take pymongo's sort= / limit= (spec v2 §6 frozen interface, C28) ───────────────────────────────────
def _coll(docs):
    return F.fake_db({"c": docs})["c"]


DOCS = [{"_id": 1, "a": 2, "b": "x"}, {"_id": 2, "a": 1, "b": "y"}, {"_id": 3, "b": "x"},
        {"_id": 4, "a": 3, "b": "y"}, {"_id": 5, "a": None, "b": "x"}]


def test_fake_find_sorts_ascending_with_missing_and_none_first():
    assert [d["_id"] for d in _coll(DOCS).find({}, sort=[("a", 1)])] == [3, 5, 2, 1, 4]


def test_fake_find_sorts_descending_and_limits():
    assert [d["_id"] for d in _coll(DOCS).find({}, sort=[("a", -1)], limit=2)] == [4, 1]


def test_fake_find_multi_key_mixed_directions():
    got = [d["_id"] for d in _coll(DOCS).find({}, sort=[("b", 1), ("a", -1)])]
    assert got == [1, 3, 5, 4, 2] or got == [1, 5, 3, 4, 2]
    assert got[0] == 1 and got[3:] == [4, 2]


def test_fake_find_sort_by_a_dotted_path_and_datetimes_with_mixed_offsets():
    from datetime import datetime, timedelta, timezone
    et = timezone(timedelta(hours=-5))
    docs = [{"_id": "a", "s": {"t": datetime(2026, 12, 24, 11, 0, tzinfo=et)}},      # 16:00Z
            {"_id": "b", "s": {"t": datetime(2026, 12, 24, 15, 30, tzinfo=timezone.utc)}},
            {"_id": "c", "s": {"t": datetime(2026, 12, 24, 15, 45)}}]                # naive = UTC
    assert [d["_id"] for d in _coll(docs).find(sort=[("s.t", 1)])] == ["b", "c", "a"]


def test_fake_find_one_takes_sort():
    c = _coll(DOCS)
    assert c.find_one({"b": "y"}, sort=[("a", -1)])["_id"] == 4
    assert c.find_one({"b": "y"}, sort=[("a", 1)])["_id"] == 2
    assert c.find_one({"b": "z"}, sort=[("a", 1)]) is None


def test_fake_find_without_sort_or_limit_is_unchanged():
    assert [d["_id"] for d in _coll(DOCS).find({"b": "x"})] == [1, 3, 5]
    assert [d["_id"] for d in _coll(DOCS).find({}, limit=0)] == [1, 2, 3, 4, 5]
    assert [d["_id"] for d in _coll(DOCS).find({}, limit=-2)] == [1, 2]


def test_fake_find_accepts_a_bare_key_and_a_single_pair():
    assert [d["_id"] for d in _coll(DOCS).find({}, sort="a")][:2] == [3, 5]
    assert [d["_id"] for d in _coll(DOCS).find({}, sort=("a", -1))][0] == 4


@pytest.mark.parametrize("bad", [[("a", 0)], [("a", "asc")]])
def test_NEGATIVE_fake_find_rejects_a_bad_sort_direction(bad):
    with pytest.raises(ValueError):
        _coll(DOCS).find({}, sort=bad)


def test_NEGATIVE_fake_find_rejects_an_unknown_keyword():
    with pytest.raises(TypeError):
        _coll(DOCS).find({}, skip=1)


def test_fake_sort_and_limit_pass_through_read_coll():
    rdb = _rdb(F.fake_db({"c": DOCS}))
    lg = D.ReadLog()
    rdb.bind(lg)
    assert [d["_id"] for d in rdb["c"].find({}, sort=[("a", -1)], limit=1)] == [4]
    assert rdb["c"].find_one({}, sort=[("a", 1)])["_id"] == 3
    assert lg.n_reads == 2
