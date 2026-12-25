"""🧭 Entry feed B1 — the read-only layer (spec 2026-12-23 §5 B1; the setups-board pattern, copied, never imported)."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from chart_maps.entry_feed import constants as EC
from chart_maps.entry_feed import publish as PB
from chart_maps.entry_feed import readonly as RO
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import variant as GV
from chart_maps.luk import store as LS
from tests.test_entry_feed_normalize_2026_12_23 import (GG_NOW, GG_WALL, HALTS_OK, ISO, LUK_NOW, LUK_WALL, FakeColl,
                                                        FakeDb, gg_doc, gg_store, luk_doc, luk_short_doc, luk_store,
                                                        sf_db, sf_doc)

WRITES = ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
          "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "bulk_write", "create_index",
          "create_indexes", "drop", "drop_index", "rename", "aggregate")


@pytest.mark.parametrize("op", WRITES)
def test_any_write_or_index_call_raises_and_is_logged(op):
    log = RO.ReadLog()
    c = RO.ReadColl("gajjala_reads", FakeColl(), log)
    with pytest.raises(PermissionError):
        getattr(c, op)({"_id": "x"})
    assert log.refused == [("gajjala_reads", op)]


def test_setattr_on_the_wrapper_raises():
    log = RO.ReadLog()
    c = RO.ReadColl("x", FakeColl(), log)
    with pytest.raises(PermissionError):
        c.name = "y"
    rdb = RO.ReadDb(FakeDb(), log)
    with pytest.raises(PermissionError):
        rdb.drop_collection("x")
    with pytest.raises(PermissionError):
        rdb.client = None


def test_reads_pass_through_and_are_materialized():
    real = FakeColl([{"_id": "a", "date": ISO}, {"_id": "b", "date": "x"}])
    log = RO.ReadLog()
    c = RO.ReadColl("coll", real, log)
    assert [d["_id"] for d in c.find({"date": ISO})] == ["a"]
    assert c.find_one({"_id": "b"})["_id"] == "b"
    assert c.count_documents({}) == 2 and c.distinct("date") == sorted([ISO, "x"])
    assert log.faults == [] and real.writes == []


def test_a_read_fault_is_logged_and_reraised_a_missing_handle_too():
    real = FakeColl()
    real.fail["find"] = RuntimeError("down")
    log = RO.ReadLog()
    with pytest.raises(RuntimeError):
        RO.ReadColl("coll", real, log).find({})
    with pytest.raises(LookupError):
        RO.ReadColl("none", None, log).find_one({})
    assert [(f["coll"], f["op"], f["error"]) for f in log.faults] == [("coll", "find", "RuntimeError"),
                                                                     ("none", "find_one", RO.NO_HANDLE)]
    assert log.faulted("coll") and not log.faulted("other")


def test_read_store_gg_wraps_every_collection_and_refuses_gg1():
    st, colls = gg_store([gg_doc()])
    log = RO.ReadLog()
    ro = RO.read_store_gg(st, log=log)
    assert len(ro.reads(ISO)) == 1
    for n in GS.ALL:
        assert isinstance(ro.coll(n), RO.ReadColl)
    with pytest.raises(PermissionError):
        ro.coll(GS.READS).replace_one({"_id": "x"}, {})
    ro.upsert_read(ISO, "AKAN", {"x": 1})                       # the store softens the refusal (it logs a warning)…
    assert ("gajjala_reads", "replace_one") in log.refused       # … and the wrapper logged it; nothing landed
    ro.ensure_indexes()
    assert any(a == "create_index" for _c, a in log.refused)
    assert all(not c.writes for c in colls.values())
    gg1 = GS.GajjalaStore(colls={n: FakeColl() for n in GS.ALL}, variant=GV.GG1)
    with pytest.raises(RO.NotGG5):
        RO.read_store_gg(gg1, log=RO.ReadLog())


def test_read_store_luk_wraps_long_short_and_keeps_refused_names_refused():
    st, colls = luk_store([luk_doc()], [luk_short_doc()])
    log = RO.ReadLog()
    ro = RO.read_store_luk(st, log=log)
    assert len(ro.reads(ISO)) == 1 and len(ro.short_reads(ISO)) == 1
    assert isinstance(ro.short_alerts_coll(), RO.ReadColl)
    with pytest.raises(RuntimeError):
        ro.coll(GS.HALTS)                                       # Luk never touches a gajjala_* collection
    assert ro.claim_short_alert("k", {"date": ISO}) is None     # refused → "did not land", never counted recorded
    assert all(not c.writes for c in colls.values() if isinstance(c, FakeColl))


def test_publish_never_writes_a_source_store(monkeypatch):
    monkeypatch.setattr(EC, "ENTRY_FEED_PUBLISH_ON", True)
    gg, gcolls = gg_store([gg_doc()])
    lk, lcolls = luk_store([luk_doc()], [luk_short_doc()])
    sdb = sf_db([sf_doc()])
    feed = FakeDb()
    assert PB.after_gate(EC.GG, gg, ISO, GG_NOW, cron=True, extra=HALTS_OK, db=feed, wall=lambda: GG_WALL)["published"]
    assert PB.after_gate(EC.LUK, lk, ISO, LUK_NOW, cron=True, extra={}, db=feed, wall=lambda: LUK_WALL)["published"]
    assert PB.after_gate(EC.SF, sdb, ISO, LUK_NOW, cron=True, extra={}, db=feed, wall=lambda: LUK_WALL)["published"]
    for c in list(gcolls.values()) + list(lcolls.values()) + list(sdb.values()):
        assert not c.writes
    assert set(feed) <= set(EC.WRITE_COLLS)


def test_the_board_is_copied_not_imported():
    src = (Path(__file__).resolve().parents[1] / "chart_maps" / "entry_feed" / "readonly.py").read_text()
    mods = [n.module for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)]
    assert not any("setups_board" in (m or "") for m in mods)
    assert RO.READ_OPS == ("find", "find_one", "count_documents", "distinct")
