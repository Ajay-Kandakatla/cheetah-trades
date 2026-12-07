"""🌙 Gajjala's Watch — the overnight strip: the WIRING (payload.py's one fenced block, api.py's single-flight child) —
spec overnight_fix rev 2 §3.3 / §4.2, 2026-12-06.

Ajay 2026-12-06, verbatim: "I am talking about Gajjala's watch list" · "fix those bugs..".

Pins: at night only `night`, `info.night_text`, `rows[*].night` and the merged frame blocks move — every other board key
is equal to the build without the night doc, and the switch off is byte-identical to today; by day the night collection is
never read; the `only` poll merges too; a raising engine → the board answers, one log line; `_broker_section` stays once
and before the pending check with the night block between; `night_opens_sec` while the night window is closed [C1]; the
20:00–20:05 overlap serves nothing night-related [C6]; the GET spawns the child single-flight, never on the poll, never
for a non-owner, never when it is not due.
"""
from __future__ import annotations

import copy
import json
import logging
import sys
import types
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import on_demand as OD
from chart_maps.gajjala_watch import api as API
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import night as N
from chart_maps.gajjala_watch import payload as PL
from tests.test_gajjala_watch_night_2026_12_06 import (FRI, FRI_ISO, MON, NIGHT, SUN, Fetch, anchor_row, at, fake_db,
                                                        massive, night_minutes, ok_fetch, tile_doc)

OWNER = "owner@example.com"
NIGHT_KEYS = ("night", "night_opens_sec")
SAME_KEYS = ("state", "in_window", "refresh_sec", "session", "is_today", "pass", "next_window_sec", "auto", "sections",
             "rules", "eod", "newpot", "eodpot", "runners", "symbols", "title", "legend", "broker")


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    """The display-only sidecars that read OTHER stores → their documented fault values (the fixture-script pattern)."""
    def broker_off(out, state_doc, siso):
        for r in out.get("rows") or []:
            r["broker_text"] = None
        out["broker"] = None
    monkeypatch.setattr(PL, "aplus_section", lambda names, siso, **k: {})
    monkeypatch.setattr(PL, "_tags_section", lambda names, session, is_today: {})
    monkeypatch.setattr(PL, "_float_section", lambda names, session, now, tags_by: {})
    monkeypatch.setattr(PL, "_broker_section", broker_off)


def _dumps(out) -> str:
    return json.dumps(out, ensure_ascii=False, sort_keys=True, default=str)


def _today(monkeypatch):
    """The board as it is served TODAY (no night block wired)."""
    monkeypatch.setattr(PL, "_night_section", lambda *a, **k: {})


def _night_db(td=None, now=NIGHT, fx=None):
    td = td or tile_doc()
    db = fake_db([td])
    N.run_pass(now, db=db, fetch_fn=fx or Fetch({td["_id"]: ok_fetch(td)}))
    return td, db


class Watching(dict):
    """A db dict that records every collection asked for."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.asked: list = []

    def __getitem__(self, k):
        self.asked.append(k)
        return super().__getitem__(k)


class Raising:
    def __getattr__(self, name):
        raise AssertionError(f"the night collection was touched: {name}")


# ── payload ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_at_night_only_the_night_keys_and_the_merged_frames_move():
    td, db = _night_db()
    with_doc = PL.build(NIGHT, db=db)
    bare = PL.build(NIGHT, db=fake_db([td]))
    assert with_doc["state"] == bare["state"] == "ok"
    assert with_doc["in_window"] is False and with_doc["refresh_sec"] == 0 and with_doc["session"] == FRI_ISO
    for k in SAME_KEYS:
        assert with_doc.get(k) == bare.get(k), k
    assert {k for k in with_doc["info"] if with_doc["info"][k] != bare["info"].get(k)} == set()
    assert with_doc["info"]["night_text"] == N.rules_line()
    assert with_doc["night"]["state"] == "ok" and bare["night"]["state"] == "reading"
    r, r0 = with_doc["rows"][0], bare["rows"][0]
    assert "night" in r and "night" not in r0
    assert set(r) == set(r0) | {"night"}
    for k in r0:
        if k != "frames":
            assert r[k] == r0[k], k
    assert [f["axis"]["slots"] for f in r["frames"]] == [960 + 480, 192 + 96, 64 + 32]
    assert N.OPENS_KEY not in with_doc


def test_switch_off_is_byte_identical_to_today(monkeypatch):
    td, db = _night_db()
    monkeypatch.setattr(N, "NIGHT_ON", False)
    off = _dumps(PL.build(NIGHT, db=copy.deepcopy(db)))
    before = _dumps(PL.build(at(SUN, 19, 30), db=copy.deepcopy(db)))
    _today(monkeypatch)
    assert off == _dumps(PL.build(NIGHT, db=copy.deepcopy(db)))
    assert before == _dumps(PL.build(at(SUN, 19, 30), db=copy.deepcopy(db)))


def test_NEGATIVE_by_day_no_night_key_anywhere_and_the_night_collection_is_never_read():
    td = tile_doc()
    db = Watching(fake_db([td]))
    db[N.COLL_NIGHT] = Raising()
    db.asked.clear()
    out = PL.build(at(MON, 10, 0), db=db)
    assert out["state"] == "ok" and out["in_window"] is True
    txt = _dumps(out)
    assert '"night"' not in txt and '"night_text"' not in txt and '"night_opens_sec"' not in txt
    assert N.COLL_NIGHT not in db.asked


def test_the_only_poll_merges_too():
    td, db = _night_db()
    out = PL.build(NIGHT, db=db, only=["JEM"])
    r = out["rows"][0]
    assert r["night"]["state"] == "ok" and r["frames"][0]["axis"]["slots"] == 960 + 480
    assert out["night"]["state"] == "ok" and out["info"]["night_text"]


def test_NEGATIVE_a_raising_engine_leaves_the_board_answering_and_logs_once(monkeypatch, caplog):
    td, db = _night_db()
    real = PL._night_section
    _today(monkeypatch)
    today = _dumps(PL.build(NIGHT, db=copy.deepcopy(db)))
    monkeypatch.setattr(PL, "_night_section", real)

    def boom(*a, **k):
        raise RuntimeError("night down")
    monkeypatch.setitem(sys.modules, PL.NIGHT_MODULE, types.SimpleNamespace(apply=boom))
    with caplog.at_level(logging.WARNING, logger="chart_maps.gajjala_watch.payload"):
        out = PL.build(NIGHT, db=copy.deepcopy(db))
    assert out["state"] == "ok" and _dumps(out) == today
    assert sum("night section unavailable" in m for m in caplog.messages) == 1
    monkeypatch.setitem(sys.modules, PL.NIGHT_MODULE, types.SimpleNamespace(apply=lambda *a, **k: ["not", "a dict"]))
    assert _dumps(PL.build(NIGHT, db=copy.deepcopy(db))) == today


def test_NEGATIVE_a_raise_inside_apply_after_the_reads_leaves_every_row_as_served(monkeypatch):
    td, db = _night_db()
    monkeypatch.setattr(N, "rules_line", lambda: (_ for _ in ()).throw(RuntimeError("late")))
    out = PL.build(NIGHT, db=db)
    assert "night" not in out and all("night" not in r for r in out["rows"])
    assert out["rows"][0]["frames"][0]["axis"]["slots"] == 960


def test_source_pin_broker_once_before_pending_and_the_night_block_between():
    import pathlib
    src = pathlib.Path(PL.__file__).read_text(encoding="utf-8")
    call = "\n    _broker_section(out, state_doc, siso)"
    night = "\n    extra = _night_section(rows, db, now, siso, bool(in_window))"
    pend = 'if any(r["state"] == "pending"'
    assert src.count(call) == 1 and src.count(night) == 1 and src.count("def _night_section(") == 1
    assert src.index(call) < src.index(night) < src.index(pend)
    assert src.count('NIGHT_MODULE = "chart_maps.gajjala_watch.night"') == 1


# ── night_opens_sec [C1] ─────────────────────────────────────────────────────────────────────────────────────────
def test_night_opens_sec_before_the_open_and_nothing_else_moves(monkeypatch):
    td, db = _night_db()
    now = at(SUN, 19, 30)
    out = PL.build(now, db=copy.deepcopy(db))
    assert out[N.OPENS_KEY] == 1800 and "night" not in out and "night_text" not in out["info"]
    assert out["next_window_sec"] == int((at(MON, 4, 0) - now).total_seconds()) == 30600
    _today(monkeypatch)
    off = PL.build(now, db=copy.deepcopy(db))
    assert out["rows"] == off["rows"] and out["next_window_sec"] == off["next_window_sec"]
    assert {k: v for k, v in out.items() if k != N.OPENS_KEY} == off


def test_night_opens_sec_on_friday_evening_and_saturday():
    td = tile_doc()
    fri = PL.build(at(FRI, 20, 6), db=fake_db([td]))
    sat = PL.build(at(SUN - timedelta(days=1), 12, 0), db=fake_db([td]))
    assert fri[N.OPENS_KEY] == int((at(SUN, 20, 0) - at(FRI, 20, 6)).total_seconds())
    assert sat[N.OPENS_KEY] == int((at(SUN, 20, 0) - at(SUN - timedelta(days=1), 12, 0)).total_seconds())


def test_NEGATIVE_night_opens_sec_absent_in_window_at_night_and_switch_off(monkeypatch):
    td, db = _night_db()
    day = PL.build(at(MON, 10, 0), db=copy.deepcopy(db))
    assert N.OPENS_KEY not in day and "night" not in day
    night = PL.build(NIGHT, db=copy.deepcopy(db))
    assert "night" in night and N.OPENS_KEY not in night
    monkeypatch.setattr(N, "NIGHT_ON", False)
    for now in (at(SUN, 19, 30), NIGHT):
        out = PL.build(now, db=copy.deepcopy(db))
        assert N.OPENS_KEY not in out and "night" not in out


def test_NEGATIVE_a_raising_opens_sec_leaves_the_board_answering(monkeypatch):
    monkeypatch.setattr(N, "opens_sec", lambda now: (_ for _ in ()).throw(RuntimeError("clock down")))
    out = PL.build(at(SUN, 19, 30), db=fake_db([tile_doc()]))
    assert out["state"] == "ok" and N.OPENS_KEY not in out and out["next_window_sec"] == 30600


# ── the 20:00–20:05 overlap [C6] ─────────────────────────────────────────────────────────────────────────────────
def _mon_night_db(now):
    mon = tile_doc(session=MON, prev=FRI)
    db = fake_db([mon])
    fx = Fetch({"JEM": massive([anchor_row(mon)] + night_minutes(at(MON, 20, 0), at(MON, 20, 5)))})
    win = N.window(at(MON, 20, 6, 10))
    db[N.COLL_NIGHT].docs["JEM"] = N.read_one("JEM", mon, win, at(MON, 20, 6, 10), fetch_fn=fx)
    db[N.COLL_NIGHT].docs[N.STATE_ID] = {"_id": N.STATE_ID, "trade_date": win["trade_date"].isoformat(),
                                         "at": at(MON, 20, 6, 10), "ok_at": at(MON, 20, 6, 10),
                                         "started_at": at(MON, 20, 6, 10)}
    assert db[N.COLL_NIGHT].docs["JEM"]["status"] == "ok"
    return mon, db


def test_NEGATIVE_the_monday_20_02_overlap_serves_nothing_night_related(monkeypatch):
    now = at(MON, 20, 2, 10)
    mon, db = _mon_night_db(now)
    out = PL.build(now, db=copy.deepcopy(db))
    assert out["in_window"] is True and out["refresh_sec"] == GC.GG1M_CADENCE_SEC
    assert "night" not in out and N.OPENS_KEY not in out and "night_text" not in out["info"]
    spawns = _spy_spawn(monkeypatch)
    monkeypatch.setattr(N, "due", lambda now, db=None: True)
    assert API._night_kick(now, out) is None and spawns == []
    _today(monkeypatch)
    assert _dumps(PL.build(now, db=copy.deepcopy(db))) == _dumps(out)


def test_at_20_06_the_block_is_served_and_the_merge_runs():
    now = at(MON, 20, 6, 40)
    mon, db = _mon_night_db(now)
    out = PL.build(now, db=db)
    assert out["in_window"] is False and out["night"]["state"] == "ok"
    assert out["rows"][0]["night"]["state"] == "ok" and out["rows"][0]["frames"][0]["axis"]["slots"] == 960 + 480


# ── api ──────────────────────────────────────────────────────────────────────────────────────────────────────────
class Proc:
    def __init__(self):
        self.alive = True

    def poll(self):
        return None if self.alive else 0


def _spy_spawn(monkeypatch, raise_=None):
    calls = []

    def fake(argv, name):
        calls.append((list(argv), name))
        if raise_:
            raise raise_
        return Proc()
    monkeypatch.setattr(OD, "_spawn", fake)
    monkeypatch.setitem(API._NIGHT, "proc", None)
    return calls


def _board_out():
    td, db = _night_db()
    return PL.build(NIGHT, db=db)


def test_kick_spawns_once_when_due_and_then_reports_running(monkeypatch):
    out = _board_out()
    calls = _spy_spawn(monkeypatch)
    monkeypatch.setattr(N, "due", lambda now, db=None: True)
    assert API._night_kick(NIGHT, out) == "spawned"
    assert calls == [(list(N.ARGV_PASS) + ["--symbols", "JEM"], N.PROC_NAME)]
    assert API._night_kick(NIGHT, out) == "running" and len(calls) == 1          # alive → single-flight
    API._NIGHT["proc"].alive = False
    assert API._night_kick(NIGHT, out) == "spawned" and len(calls) == 2


@pytest.mark.parametrize("case", ["not_due", "switch_off", "window_closed", "no_ok_row", "not_ok"])
def test_NEGATIVE_kick_spawns_nothing(monkeypatch, case):
    out = _board_out()
    calls = _spy_spawn(monkeypatch)
    monkeypatch.setattr(N, "due", lambda now, db=None: case != "not_due")
    if case == "switch_off":
        monkeypatch.setattr(N, "NIGHT_ON", False)
    elif case == "window_closed":
        out = PL.build(at(SUN, 19, 30), db=fake_db([tile_doc()]))
    elif case == "no_ok_row":
        for r in out["rows"]:
            r["state"] = "pending"
    elif case == "not_ok":
        out = dict(out, state="error")
    assert API._night_kick(NIGHT, out) is None and calls == []


def test_NEGATIVE_the_only_poll_never_kicks_and_a_raising_spawn_still_answers(monkeypatch):
    td, db = _night_db()
    monkeypatch.setattr(CO, "_db", lambda: db)
    kicks = []
    real = API._night_kick
    monkeypatch.setattr(API, "_night_kick", lambda now, out: kicks.append(now) or real(now, out))
    calls = _spy_spawn(monkeypatch, raise_=OSError("no fork"))
    monkeypatch.setattr(N, "due", lambda now, db=None: True)
    body, gz = API._body(NIGHT, ["JEM"])
    assert kicks == [] and calls == [] and json.loads(body)["night"]["state"] == "ok"
    body, gz = API._body(NIGHT, None)
    assert len(kicks) == 1 and len(calls) == 1 and json.loads(body)["state"] == "ok"


def test_NEGATIVE_a_raising_due_still_answers(monkeypatch):
    td, db = _night_db()
    monkeypatch.setattr(CO, "_db", lambda: db)
    calls = _spy_spawn(monkeypatch)
    monkeypatch.setattr(N, "due", lambda now, db=None: (_ for _ in ()).throw(RuntimeError("mongo down")))
    body, _gz = API._body(NIGHT, None)
    assert json.loads(body)["state"] == "ok" and calls == []


def _client(monkeypatch, db):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)
    monkeypatch.setattr(CO, "_db", lambda: db)
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


def test_NEGATIVE_the_non_owner_path_never_reaches_the_kick(monkeypatch):
    td, db = _night_db()
    kicks = []
    monkeypatch.setattr(API, "_night_kick", lambda now, out: kicks.append(now))
    served = _board_out()
    monkeypatch.setattr(PL, "build", lambda now=None, db=None, only=None: copy.deepcopy(served))
    c = _client(monkeypatch, db)
    assert c.get(C.API_PATH, headers={"X-User-Email": "else@example.com"}).json()["state"] == "owner_only"
    assert c.get(C.API_PATH).json()["state"] == "owner_only"
    assert kicks == []
    assert c.get(C.API_PATH, headers={"X-User-Email": OWNER}).json()["state"] == "ok" and len(kicks) == 1


def test_due_against_the_real_collection_dedupes_the_kick(monkeypatch):
    td, db = _night_db()
    monkeypatch.setattr(CO, "_db", lambda: db)
    calls = _spy_spawn(monkeypatch)
    out = PL.build(NIGHT, db=db)
    assert API._night_kick(NIGHT + timedelta(seconds=5), out) is None and calls == []       # a pass just started
    assert API._night_kick(NIGHT + timedelta(seconds=N.NIGHT_REFRESH_SEC), out) == "spawned" and len(calls) == 1
