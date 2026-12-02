"""📊 Gajjala's Watch — recompute ONE name's volume profile on demand (2026-12-01, spec vpbtn rev 2 §3.1–§3.5, §4 WP be).

Ajay, verbatim (2026-12-01): "The new build you are doing can you make it on demand to re calculate for newly added
Stock from Zeonddo live.. So I can refresh it if the volume profile is stale like the rules button give me a volume
profile button. at the bottom"

Display only, 🔴 outside Gajjala's playbook, UNMEASURED. NEGATIVES (spec §4 a–r): a non-owner, a bad / unlisted name,
both kill switches, the process lock (C3), no prints / no bars / a provider failure, a None block, the prior-day guard
(C2), a newer loop write (C4b), a raising write, an unreadable list / no database, no build child, an api fault, NaN, the
payload's `vprofile_to` check (C4a), the source guard, and the mutation proofs (r) noted on the tests they bite.
"""
from __future__ import annotations

import asyncio
import copy
import json
import logging
import re
import sys
import threading
import types
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps.gajjala import run as RUN
from chart_maps.gajjala_watch import api as API
from chart_maps.gajjala_watch import build as BLD
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import run_rules as RR
from chart_maps.gajjala_watch import vp_refresh as VR
from chart_maps.gajjala_watch import vprofile as VP
from daytrading import data as dt_data
from tests.test_gajjala_watch_api_2026_11_15 import FRI_IN, _db, _doc
from tests.test_gajjala_watch_build_2026_11_15 import NOW as BNOW
from tests.test_gajjala_watch_build_2026_11_15 import PREV as BPREV
from tests.test_gajjala_watch_build_2026_11_15 import S as BS
from tests.test_gajjala_watch_build_2026_11_15 import fixture_raws, raw_day

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
VR_SRC = (BACKEND / "chart_maps" / "gajjala_watch" / "vp_refresh.py").read_text(encoding="utf-8")
OWNER = "owner@example.com"
OTHER = "doug@example.com"
OLD_LOADED = datetime(2026, 11, 13, 15, 30)                      # naive = UTC (Mongo read-back) = 10:30 ET, before BNOW
NEWER_LOADED = datetime(2026, 11, 13, 15, 45)                    # 10:45 ET — after the tap at BNOW (10:40:10 ET)
SAT = datetime(2026, 11, 14, 10, 0, tzinfo=ET)                   # Saturday — out of window
LATE = datetime(2026, 11, 13, 23, 30, tzinfo=ET)                 # a market day, 23:30 ET — out of window


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────
class FakeTiles:
    """find_one + update_one; update_one evaluates EXACTLY store_filter's shape (`_id` equality, `loaded_at` absent or
    ≤ the filter's stamp) and records every call. No mongomock in the venv."""

    def __init__(self, docs=None, fail_write=False):
        self.docs = {d["_id"]: copy.deepcopy(d) for d in docs or []}
        self.reads, self.updates = [], []
        self.fail_write = fail_write

    def find_one(self, q=None, projection=None):
        self.reads.append((q, projection))
        d = self.docs.get((q or {}).get("_id"))
        return copy.deepcopy(d) if d is not None else None

    def update_one(self, q, upd, upsert=False):
        self.updates.append((copy.deepcopy(q), copy.deepcopy(upd), upsert))
        if self.fail_write:
            raise RuntimeError("mongo down")
        d = self.docs.get(q.get("_id"))
        ok = d is not None
        if ok and "loaded_at" in q:
            gt = q["loaded_at"]["$not"]["$gt"]
            la = d.get("loaded_at")
            ok = la is None or not (PL._to_et(la) > PL._to_et(gt))
        if not ok:
            return SimpleNamespace(matched_count=0, upserted_id=None)
        for k, v in upd["$set"].items():
            d[k] = copy.deepcopy(v)
        return SimpleNamespace(matched_count=1, upserted_id=None)


def _vdb(docs=None, fail_write=False):
    tiles = FakeTiles(docs, fail_write=fail_write)
    return {C.COLL_LIST: FakeTiles(), C.COLL_TILES: tiles, C.COLL_ALERTS: FakeTiles(), C.COLL_STATE: FakeTiles()}, tiles


def _tile(sym="OMH", loaded_at=OLD_LOADED, block=None, **extra):
    d = {"_id": sym, "symbol": sym, "status": "loaded", "at": loaded_at}
    if loaded_at is not None:
        d["loaded_at"] = loaded_at
    if block is not None:
        d[VP.TILE_KEY] = block
    d.update(extra)
    return d


class Loader:
    """The minute loader's signature; records every call. today / prev: a frame, None, or "fail" (a provider failure)."""

    def __init__(self, today="default", prev="default", session=BS):
        p, t = fixture_raws()
        self.today = t if isinstance(today, str) and today == "default" else today
        self.prev = p if isinstance(prev, str) and prev == "default" else prev
        self.session = session
        self.calls = []

    def __call__(self, sym, day, force=False, include_premarket=True, include_afterhours=False):
        self.calls.append((sym, day, force))
        v = self.today if day == self.session else self.prev
        if isinstance(v, str) and v == "fail":
            return dt_data._provider_failed()
        if isinstance(v, str) and v == "raise":
            raise RuntimeError("boom")
        return v


@pytest.fixture(autouse=True)
def listed(monkeypatch):
    """His Watch = OMH + NVDA (run_rules.watch_names stubbed — its own tests live in the ▶ file)."""
    monkeypatch.setattr(RR, "watch_names", lambda db=None, now=None: ["OMH", "NVDA"])
    if VR._RUN.locked():                                        # a failed test never leaks the process lock
        VR._RUN.release()
    yield


def _full_block():
    p, t = fixture_raws()
    return VP.compute(pd.concat([p, t]).sort_index(), BS, BNOW)


def _ref_block(load, now=BNOW):
    session = BLD.session_of(now)[0]
    F = BLD.frames(["OMH"], session, now, load_day=load, budget_sec=C.RUN_BUDGET_SEC, stats={}, per_name={})
    return VP.tile_block(F.get("OMH"), session, now)


def _no_write(tiles, before):
    assert tiles.updates == []
    assert tiles.docs == before


# ── positive ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_1_ok_writes_exactly_the_three_keys_the_loop_engine_on_the_same_frames():
    db, tiles = _vdb([_tile()])
    load = Loader()
    out = VR.refresh("omh", BNOW, db=db, load=load)
    assert tuple(out) == VR.ANSWER_KEYS == C.VP_REFRESH_ANSWER_KEYS
    assert out["state"] == "ok" and out["symbol"] == "OMH" and out["stored"] is True
    at = RUN._utc(BNOW)
    assert out["at_et"] == PL._clock(at, BNOW) == "10:40"
    assert out["text"] == VR.OK_TEXT.format(at="10:40")
    assert tuple(out["vprofile"]) == VP.SERVED_KEYS
    ref = _ref_block(Loader())                                   # ONE engine: tile_block on the same frames
    assert ref is not None
    assert {k: out["vprofile"][k] for k in VP.STORED_KEYS} == ref
    assert out["vprofile"]["as_of"] == "10:40" and out["vprofile"]["stale"] is False
    (q, upd, upsert), = tiles.updates
    assert q == VR.store_filter("OMH", at) and upsert is False
    assert set(upd) == {"$set"} and set(upd["$set"]) == {VP.TILE_KEY, VP.AT_KEY, VP.TO_KEY}
    assert upd["$set"][VP.TILE_KEY] == ref and upd["$set"][VP.AT_KEY] == at
    assert upd["$set"][VP.TO_KEY] == ref["to_et"]
    doc = tiles.docs["OMH"]
    assert doc["loaded_at"] == OLD_LOADED and doc["status"] == "loaded" and "frames" not in doc
    assert {c[1] for c in load.calls} == {BS, BPREV}


def test_2_a_stored_three_long_block_is_replaced_by_a_servable_one():
    old = _full_block()
    old["rows"] = [r[:3] for r in old["rows"]]                   # the volume-only cron line (C1)
    db, tiles = _vdb([_tile(block=old)])
    assert VP.served(tiles.docs["OMH"], as_of=None, stale=False) is None
    out = VR.refresh("OMH", BNOW, db=db, load=Loader())
    assert out["state"] == "ok" and out["stored"] is True
    assert isinstance(VP.served(tiles.docs["OMH"], as_of=None, stale=False), dict)
    assert all(len(r) == 4 for r in tiles.docs["OMH"][VP.TILE_KEY]["rows"])


@pytest.mark.parametrize("now", [SAT, LATE])
def test_3_out_of_window_reads_the_boards_session(now):
    session = BLD.session_of(now)[0]
    assert session == BS
    full = raw_day(BS)
    db, tiles = _vdb([_tile()])
    load = Loader(today=full)
    out = VR.refresh("OMH", now, db=db, load=load)
    assert out["state"] == "ok" and out["stored"] is True
    assert out["vprofile"]["to_et"] == "2026-11-13 20:00"
    assert {c[1] for c in load.calls} == {BS, BPREV}
    assert {k: out["vprofile"][k] for k in VP.STORED_KEYS} == _ref_block(Loader(today=full), now)


def test_5_no_chart_yet_starts_the_build_child_and_fetches_nothing():
    for docs in ([], [_tile(loaded_at=None)]):                   # no doc · a no_prints first read (no loaded_at)
        for b in ("spawned", "running"):
            db, tiles = _vdb(docs)
            load, asked = Loader(), []
            out = VR.refresh("OMH", BNOW, db=db, load=load, build=lambda b=b: asked.append(1) or b)
            assert out["state"] == "building" and out["text"] == VR.BUILDING_TEXT.format(sym="OMH")
            assert asked == [1] and load.calls == [] and tiles.updates == []
            assert out["stored"] is False and out["vprofile"] is None


def test_8_rules_line_carries_the_refresh_sentence():
    line = VP.rules_line()
    assert VP.REFRESH_TEXT in line and line.endswith(VP.PLAYBOOK_TEXT)
    assert line.index(VP.REFRESH_TEXT) < line.index(VP.METHOD_TEXT)


# ── the payload (§3.5) ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def pl_stubs(monkeypatch):
    monkeypatch.setitem(sys.modules, "chart_maps.gajjala_watch.cross_alerts",
                        types.SimpleNamespace(rules_line=lambda: "STUB-PUSH"))
    monkeypatch.setitem(sys.modules, "chart_maps.gajjala_watch.auto",
                        types.SimpleNamespace(read_doc=lambda cs: {}, rules_line=lambda: "STUB-AUTO",
                                              dismiss=lambda symbol, by=None: {"state": "absent"}))
    monkeypatch.setitem(sys.modules, C.LEVELS_MODULE,
                        types.SimpleNamespace(section=lambda *a, **k: {}, legend=lambda: [],
                                              rules_line=lambda: "STUB-ZONES"))


def _pdb(status="loaded", **extra):
    db = _db(["OMH", "NVDA"])
    d = _doc("OMH", status=status)
    d[VP.TILE_KEY] = _full_block()
    d.update(extra)
    db[C.COLL_TILES].docs["OMH"] = d
    return db


def _row(db):
    return {r["symbol"]: r for r in PL.build(FRI_IN, db=db)["rows"]}["OMH"]


def test_4_payload_serves_the_tap_stamp_when_newer_and_still_the_tapped_block(pl_stubs):
    blk = _full_block()
    tap = datetime(2026, 11, 13, 15, 35)                         # 10:35 ET > loaded_at 10:30 ET
    r = _row(_pdb(status="failed", **{VP.AT_KEY: tap, VP.TO_KEY: blk["to_et"]}))
    assert r["stale"] is True                                    # the chart row stays stale …
    assert r[VP.TILE_KEY]["as_of"] == "10:35" and r[VP.TILE_KEY]["stale"] is False   # … the tapped profile is not
    assert PL._vp_stamp({"loaded_at": OLD_LOADED, VP.AT_KEY: tap, VP.TO_KEY: blk["to_et"], VP.TILE_KEY: blk}) == \
        (tap, True)


@pytest.mark.parametrize("tap", [datetime(2026, 11, 13, 15, 30), datetime(2026, 11, 13, 15, 20)])
def test_4_NEGATIVE_an_older_or_equal_tap_is_byte_identical_to_the_board(pl_stubs, tap):
    blk = _full_block()
    plain = _row(_pdb(status="failed"))
    tapped = _row(_pdb(status="failed", **{VP.AT_KEY: tap, VP.TO_KEY: blk["to_et"]}))
    assert tapped[VP.TILE_KEY] == plain[VP.TILE_KEY]
    assert tapped[VP.TILE_KEY]["as_of"] == "10:30" and tapped[VP.TILE_KEY]["stale"] is True


def test_p_NEGATIVE_payload_a_loop_overwrite_after_the_tap_falls_back_to_loaded_at(pl_stubs):
    # MUTATION-PROVEN 2026-12-01 (r): a `_vp_stamp` that ignores VP.TO_KEY makes this fail.
    tap = datetime(2026, 11, 13, 15, 35)
    for status, stale in (("loaded", False), ("failed", True)):
        r = _row(_pdb(status=status, **{VP.AT_KEY: tap, VP.TO_KEY: "2026-11-13 09:00"}))
        assert r[VP.TILE_KEY]["as_of"] == "10:30" and r[VP.TILE_KEY]["stale"] is stale is r["stale"]


@pytest.mark.parametrize("doc", [None, {}, {"loaded_at": "junk", VP.AT_KEY: datetime(2026, 11, 13, 16)},
                                 {"loaded_at": OLD_LOADED, VP.AT_KEY: "junk", VP.TO_KEY: "x"},
                                 {"loaded_at": OLD_LOADED, VP.AT_KEY: datetime(2026, 11, 13, 16), VP.TO_KEY: 5,
                                  VP.TILE_KEY: {"to_et": 5}},
                                 {"loaded_at": OLD_LOADED, VP.AT_KEY: datetime(2026, 11, 13, 16),
                                  VP.TO_KEY: "a", VP.TILE_KEY: "junk"}])
def test_NEGATIVE_vp_stamp_unreadable_is_loaded_at(doc):
    want = (doc or {}).get("loaded_at")
    assert PL._vp_stamp(doc) == (want, False)


# ── api (§3.4) ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_6_vp_build_is_the_add_routes_exact_call(monkeypatch):
    seen = []
    monkeypatch.setattr(API, "_request_build", lambda new_only=False: seen.append(new_only) or "spawned")
    monkeypatch.setattr(CO, "enabled", lambda: True)
    for soon in (True, False):
        monkeypatch.setattr(CO, "loop_reads_soon", lambda now, s=soon: s)
        assert API._vp_build(BNOW) == "spawned"
    assert seen == [True, False]


def test_m_NEGATIVE_no_build_child_means_failed_and_no_spawn(monkeypatch):
    seen = []
    monkeypatch.setattr(API, "_request_build", lambda new_only=False: seen.append(new_only) or "spawned")
    monkeypatch.setattr(CO, "enabled", lambda: False)
    assert API._vp_build(BNOW) == "error" and seen == []
    for build in (lambda: "error", None, lambda: API._vp_build(BNOW)):
        db, tiles = _vdb([])
        load = Loader()
        out = VR.refresh("OMH", BNOW, db=db, load=load, build=build)
        assert out["state"] == "failed" and out["text"] == VR.FAILED_TEXT
        assert load.calls == [] and tiles.updates == []
    assert seen == []


@pytest.fixture()
def wired(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)
    calls = []

    def _fake(symbol, now, build=None):
        calls.append((symbol, now, build))
        out = VR.answer("ok", "OMH", text="x", at_et="10:40", stored=True)
        out["vprofile"] = {"poc": float("nan")}
        return out
    monkeypatch.setattr(VR, "refresh", _fake)
    app = FastAPI()
    app.include_router(API.router)
    c = TestClient(app)
    c.calls = calls
    return c


def _strict(txt):
    def _refuse(tok):
        raise ValueError(f"non-JSON constant {tok}")
    return json.loads(txt, parse_constant=_refuse)


def test_7_route_owner_post_strict_json_inside_to_thread(wired, monkeypatch):
    assert C.API_VP_REFRESH_PATH == "/chart-maps/gajjala-watch/vprofile/{symbol}"
    assert [(r.path, m) for r in API.router.routes for m in getattr(r, "methods", ())
            if r.path == C.API_VP_REFRESH_PATH] == [(C.API_VP_REFRESH_PATH, "POST")]
    seen = []
    real = asyncio.to_thread

    async def _spy(fn, *a, **k):
        seen.append(fn.__name__)
        return await real(fn, *a, **k)
    monkeypatch.setattr(API.asyncio, "to_thread", _spy)
    r = wired.post(C.API_PATH + "/vprofile/omh", headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and seen == ["_vp_body"]
    body = _strict(r.text)
    assert tuple(body) == C.VP_REFRESH_ANSWER_KEYS and body["state"] == "ok" and body["vprofile"] == {"poc": None}
    sym, now, build = wired.calls[0]
    assert sym == "omh" and now.tzinfo is not None and callable(build)


def test_7_path_is_the_fe_literal():
    ts = (REPO / "frontend" / "src" / "lib" / "ggwVProfile.ts").read_text(encoding="utf-8")
    m = re.search(r"GGW_VP_REFRESH_PATH\s*=\s*'([^']+)'", ts)
    assert m, "FE GGW_VP_REFRESH_PATH literal missing"
    assert C.API_VP_REFRESH_PATH == m.group(1) + "/{symbol}"


@pytest.mark.parametrize("headers", [{"X-User-Email": OTHER}])
def test_a_NEGATIVE_a_non_owner_is_404_and_refresh_is_never_called(wired, headers):
    r = wired.post(C.API_PATH + "/vprofile/OMH", headers=headers)
    assert r.status_code == 404 and wired.calls == []
    assert OWNER not in r.text


def test_n_NEGATIVE_a_raising_refresh_is_the_fallback_with_exactly_the_keys(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(VR, "refresh", boom)
    body = _strict(API._vp_body("OMH", BNOW))
    assert tuple(body) == C.VP_REFRESH_ANSWER_KEYS
    assert body["state"] == "error" and body["text"] == C.VP_REFRESH_ERROR_TEXT and body["stored"] is False
    monkeypatch.setattr(VR, "refresh", lambda *a, **k: "not a dict")
    assert _strict(API._vp_body("OMH", BNOW))["state"] == "error"


# ── NEGATIVE (§4 table) ──────────────────────────────────────────────────────────────────────────────────────────
def test_b_NEGATIVE_bad_symbol():
    db, tiles = _vdb([_tile()])
    out = VR.refresh("x/y", BNOW, db=db, load=Loader())
    assert out["state"] == "bad_symbol" and out["symbol"] is None
    assert out["text"] == PL.store_text("bad_symbol", None) and tiles.updates == []


def test_c_NEGATIVE_unlisted_name_reads_nothing():
    db, tiles = _vdb([_tile("AMD")])
    load = Loader()
    out = VR.refresh("AMD", BNOW, db=db, load=load)
    assert out["state"] == "not_listed" and out["text"] == VR.NOT_LISTED_TEXT.format(sym="AMD")
    assert load.calls == [] and tiles.updates == [] and tiles.reads == []


def test_d_NEGATIVE_the_route_kill_switch(monkeypatch):
    monkeypatch.setattr(C, "VP_REFRESH_ON", False)
    db, tiles = _vdb([_tile()])
    load = Loader()
    out = VR.refresh("OMH", BNOW, db=db, load=load)
    assert out["state"] == "off" and out["text"] == VR.OFF_TEXT and load.calls == [] and tiles.updates == []


def test_d_NEGATIVE_the_profile_kill_switch(monkeypatch):
    monkeypatch.setattr(VP, "VPROFILE_ON", False)
    db, tiles = _vdb([_tile()])
    load = Loader()
    out = VR.refresh("OMH", BNOW, db=db, load=load)
    assert out["state"] == "off" and load.calls == [] and tiles.updates == []


def test_e_NEGATIVE_one_refresh_at_a_time_any_name_busy_at_once():
    db, tiles = _vdb([_tile(), _tile("NVDA")])
    load = Loader()
    held = threading.Event()
    done = threading.Event()

    def other():
        with VR._RUN:                                            # another name's refresh in flight
            held.set()
            done.wait(5)
    t = threading.Thread(target=other)
    t.start()
    try:
        assert held.wait(5)
        out = VR.refresh("NVDA", BNOW, db=db, load=load)
        assert out["state"] == "busy" and out["text"] == VR.BUSY_TEXT and out["symbol"] == "NVDA"
        assert load.calls == [] and tiles.updates == [] and tiles.reads == []
    finally:
        done.set()
        t.join(5)
    assert VR.refresh("NVDA", BNOW, db=db, load=Loader())["state"] == "ok"   # released → runs again


@pytest.mark.parametrize("today,prev,state,text", [
    (None, "default", "no_prints", VR.NO_PRINTS_TEXT.format(sym="OMH")),          # f
    (None, None, "no_bars", VR.NO_BARS_TEXT.format(sym="OMH")),                   # f2
    ("fail", "default", "failed", VR.FAILED_TEXT),                                 # f3 — the provider failed
    ("raise", "default", "failed", VR.FAILED_TEXT),                                # f3 — the loader raised
])
def test_f_NEGATIVE_no_frames_leave_the_doc_unchanged(today, prev, state, text):
    blk = _full_block()
    db, tiles = _vdb([_tile(block=blk)])
    before = copy.deepcopy(tiles.docs)
    out = VR.refresh("OMH", BNOW, db=db, load=Loader(today=today, prev=prev))
    assert out["state"] == state and out["text"] == text and out["vprofile"] is None
    _no_write(tiles, before)


def test_g_NEGATIVE_a_None_block_keeps_the_old_block(monkeypatch):
    monkeypatch.setattr(VP, "tile_block", lambda fr, session, now: None)
    db, tiles = _vdb([_tile(block=_full_block())])
    before = copy.deepcopy(tiles.docs)
    out = VR.refresh("OMH", BNOW, db=db, load=Loader())
    assert out["state"] == "failed" and out["text"] == VR.FAILED_TEXT
    _no_write(tiles, before)


def test_h_NEGATIVE_C2_a_prior_day_failure_never_replaces_a_full_profile():
    # MUTATION-PROVEN 2026-12-01 (r): dropping the prior-day guard in vp_refresh._read makes this fail.
    full = _full_block()
    assert full["prev_missing"] is False
    db, tiles = _vdb([_tile(block=full)])
    before = copy.deepcopy(tiles.docs)
    load = Loader(prev="fail")
    out = VR.refresh("OMH", BNOW, db=db, load=load)
    assert out["state"] == "failed" and out["text"] == VR.FAILED_TEXT
    assert {c[1] for c in load.calls} == {BS, BPREV}
    _no_write(tiles, before)


def test_h2_the_guard_only_protects_a_full_profile():
    full = _full_block()
    three = dict(full, rows=[r[:3] for r in full["rows"]])
    today_only = dict(full, prev_missing=True)
    other_prev = dict(full, prev_session="2026-11-11")
    for stored in (three, today_only, other_prev, None):
        db, tiles = _vdb([_tile(block=stored)])
        out = VR.refresh("OMH", BNOW, db=db, load=Loader(prev="fail"))
        assert out["state"] == "ok" and out["stored"] is True
        assert tiles.docs["OMH"][VP.TILE_KEY]["prev_missing"] is True


def test_i_NEGATIVE_C4b_a_newer_loop_write_is_never_overwritten():
    # MUTATION-PROVEN 2026-12-01 (r): dropping `loaded_at` from vp_refresh.store_filter makes this fail.
    blk = _full_block()
    db, tiles = _vdb([_tile(loaded_at=NEWER_LOADED, block=blk)])
    out = VR.refresh("OMH", BNOW, db=db, load=Loader())
    assert out["state"] == "ok" and out["stored"] is False
    assert out["text"] == VR.OK_NEWER_TEXT.format(sym="OMH")
    assert isinstance(out["vprofile"], dict)
    assert len(tiles.updates) == 1
    doc = tiles.docs["OMH"]
    assert doc[VP.TILE_KEY] == blk and VP.AT_KEY not in doc and VP.TO_KEY not in doc


def test_j_NEGATIVE_a_raising_write_is_shown_not_saved_with_one_log_line(caplog):
    db, tiles = _vdb([_tile(block=_full_block())], fail_write=True)
    before = copy.deepcopy(tiles.docs)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gajjala_watch.vp_refresh"):
        out = VR.refresh("OMH", BNOW, db=db, load=Loader())
    assert out["state"] == "ok" and out["stored"] is False
    assert out["text"] == VR.OK_NOT_SAVED_TEXT.format(at="10:40") and isinstance(out["vprofile"], dict)
    assert len([r for r in caplog.records if r.name == "chart_maps.gajjala_watch.vp_refresh"]) == 1
    assert tiles.docs == before


def test_k_NEGATIVE_an_unreadable_watch_list(monkeypatch):
    def boom(db=None, now=None):
        raise RuntimeError("mongo down")
    monkeypatch.setattr(RR, "watch_names", boom)
    db, tiles = _vdb([_tile()])
    load = Loader()
    out = VR.refresh("OMH", BNOW, db=db, load=load)
    assert out["state"] == "error" and out["text"] == VR.ERROR_TEXT.format(why=RR.LIST_ERROR_WHY)
    assert load.calls == [] and tiles.updates == []


def test_l_NEGATIVE_no_database(monkeypatch):
    monkeypatch.setattr(CO, "colls", lambda db=None: None)
    load = Loader()
    out = VR.refresh("OMH", BNOW, load=load)
    assert out["state"] == "error" and out["text"] == VR.ERROR_TEXT.format(why=RR.LIST_ERROR_WHY)
    assert load.calls == []


def test_NEGATIVE_an_unexpected_fault_is_error_and_never_raises(monkeypatch):
    def boom(*a, **k):
        raise KeyError("x")
    monkeypatch.setattr(BLD, "frames", boom)
    db, tiles = _vdb([_tile()])
    out = VR.refresh("OMH", BNOW, db=db, load=Loader())
    assert out["state"] == "error" and out["text"] == VR.ERROR_TEXT.format(why="KeyError")
    assert tiles.updates == [] and not VR._RUN.locked()


def test_o_NEGATIVE_a_NaN_volume_never_reaches_the_set():
    p, t = fixture_raws()
    t = t.copy()
    t.iloc[len(t) // 2, t.columns.get_loc("volume")] = float("nan")
    db, tiles = _vdb([_tile()])
    out = VR.refresh("OMH", BNOW, db=db, load=Loader(today=t, prev=p))
    assert out["state"] in ("ok", "failed")
    for _q, upd, _u in tiles.updates:
        json.dumps(upd["$set"], allow_nan=False, default=str)
    json.dumps(out, allow_nan=False, default=str)


def test_states_and_answers_are_exact():
    assert VR.STATES == ("ok", "bad_symbol", "off", "error", "not_listed", "busy", "no_prints", "no_bars", "failed",
                         "building")
    a = VR.answer("busy", "OMH", text=None, nope=1)
    assert tuple(a) == VR.ANSWER_KEYS and a["text"] == "" and a["stored"] is False and a["vprofile"] is None


# ── the source guard (q) ─────────────────────────────────────────────────────────────────────────────────────────
def _py_code(s):
    s = re.sub(r'"""[\s\S]*?"""', "", s)
    return "\n".join(re.sub(r"#.*$", "", ln) for ln in s.split("\n"))


def test_q_NEGATIVE_source_guard():
    code = _py_code(VR_SRC)
    for bad in ("volume_profile_delta(", "tape.", "PROFILE_BUCKETS", "VALUE_AREA_PCT", "upsert=True", "seen_bar_t",
                '"frames"', '"status"'):
        assert bad not in code, bad
    assert not re.search(r"(?<![\w.])(40|0\.70?)(?![\w.])", code)
    assert not re.search(r"\b(push|alert|send|notify|ring)\w*\s*\(", code, re.I)
    assert not re.search(r"^\s*(from|import)\s.*\b(api|cross_alerts|cross|alerts)\b", code, re.M)
    sets = re.findall(r'"\$set":\s*\{([^}]*)\}', code)
    assert len(sets) == 1
    assert sorted(re.findall(r"(VP\.\w+):", sets[0])) == ["VP.AT_KEY", "VP.TILE_KEY", "VP.TO_KEY"]
    assert "loaded_at" not in sets[0]
    assert re.search(r"^from \. import vprofile as VP$", VR_SRC, re.M)              # C5: its own line
    words = [v for k, v in vars(VR).items() if k.endswith("_TEXT") and isinstance(v, str)]
    words += [VP.REFRESH_TEXT, C.VP_REFRESH_ERROR_TEXT]
    for w in words:
        assert not re.search(r"bounc|\bedges?\b|\bsignal", w, re.I), w
    assert "@" not in "".join(words)
