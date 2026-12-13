"""🏷 GG premarket tag — the 🅿️-only cron child (spec tapetap §3.1 / §3.3, package be-pass, 2026-12-10).

Ajay 2026-12-10 ~07:00 ET: "Yes please dd these love it" — then "May be add tags"; his pick: "🅿️ now, tape on tap".
INFO ONLY. The child computes the premarket tag and NEVER pulls tape (the tape tags are read on tap, on_tap.py).

Hermetic: Mongo is an in-memory fake handed in as `db` (the real accessor `runner._real_db` RAISES a BaseException);
`pm` is faked through `runner.Deps(pm=)` except where the real pm module is named; every reader is a counting fake;
`run_1m._popen` is replaced (no real child is ever spawned); `orderflow.tape.fetch_trades`, `requests.get` and
`requests.Session.request` are BaseException refusers on EVERY test (no `except Exception` can swallow a live call).
conftest assigns the switch "off"; this file sets it "on" itself. NEGATIVES marked (N1–N7 = spec §4 be-pass).
"""
from __future__ import annotations

import ast
import copy
import dataclasses
import io
import json
import logging
import math
import sys
import threading
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
import requests

from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import runner as R
from chart_maps.gg_tags import store as S
from orderflow import tape as TP

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 9)                         # a Wednesday, market day
SISO = DAY.isoformat()
RUNNER_SRC = Path(R.__file__).read_text(encoding="utf-8")


def et(h, m, s=0, day=DAY) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, s, tzinfo=ET)


class Refused(BaseException):
    """BaseException ON PURPOSE: no `except Exception` in the runner can swallow a live call."""


def _refuser(name):
    def f(*a, **k):
        raise Refused(f"{name} is refused in this test file")
    return f


# ── in-memory Mongo (independent of store.MemColl) ───────────────────────────────────────────────────────────────
def _get(doc, path):
    cur = doc
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None, False
        cur = cur[p]
    return cur, True


def _cmp(a, b):
    if isinstance(a, datetime) and isinstance(b, datetime):
        a = a if a.tzinfo else a.replace(tzinfo=timezone.utc)
        b = b if b.tzinfo else b.replace(tzinfo=timezone.utc)
    return a, b


def _match_val(v, cond, present):
    if isinstance(cond, dict) and cond and all(k.startswith("$") for k in cond):
        for op, arg in cond.items():
            if op == "$in" and v not in arg:
                return False
            if op == "$ne" and v == arg:
                return False
            if op == "$exists" and bool(present) != bool(arg):
                return False
            if op == "$lte":
                if v is None:
                    return False
                a, b = _cmp(v, arg)
                if not a <= b:
                    return False
        return True
    return v == cond


def match(doc, q):
    for k, cond in (q or {}).items():
        if k == "$or":
            if not any(match(doc, s) for s in cond):
                return False
        elif k == "$and":
            if not all(match(doc, s) for s in cond):
                return False
        else:
            v, present = _get(doc, k)
            if not _match_val(v, cond, present):
                return False
    return True


def _set(doc, path, value):
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = copy.deepcopy(value)


class FakeColl:
    def __init__(self, docs=None):
        self.docs = {d["_id"]: copy.deepcopy(d) for d in docs or []}
        self.indexes = []
        self.writes = 0
        self.updates = []
        self.finds = []
        self.lock = threading.Lock()

    def _project(self, d, proj):
        if not proj:
            return copy.deepcopy(d)
        out = {"_id": d["_id"]}
        for p in proj:
            top = p.split(".")[0]
            if top in d:
                out[top] = copy.deepcopy(d[top])
        return out

    def find(self, q=None, projection=None):
        self.finds.append((q, projection))
        return [self._project(d, projection) for d in list(self.docs.values()) if match(d, q or {})]

    def find_one(self, q=None, projection=None):
        for d in list(self.docs.values()):
            if match(d, q or {}):
                return self._project(d, projection)
        return None

    def _apply(self, doc, upd, inserting):
        for op, fields in upd.items():
            if op == "$set" or (op == "$setOnInsert" and inserting):
                for k, v in fields.items():
                    _set(doc, k, v)
            elif op == "$setOnInsert":
                continue
            elif op == "$inc":
                for k, v in fields.items():
                    cur, _ = _get(doc, k)
                    _set(doc, k, (cur or 0) + v)
            elif op == "$unset":
                for k in fields:
                    doc.pop(k, None)
            else:
                raise NotImplementedError(op)

    def update_one(self, q, upd, upsert=False):
        with self.lock:
            self.writes += 1
            self.updates.append((copy.deepcopy(q), copy.deepcopy(upd)))
            for d in self.docs.values():
                if match(d, q):
                    self._apply(d, upd, False)
                    return SimpleNamespace(matched_count=1, upserted_id=None)
            if not upsert:
                return SimpleNamespace(matched_count=0, upserted_id=None)
            new = {k: v for k, v in q.items() if not k.startswith("$") and not isinstance(v, dict)}
            self._apply(new, upd, True)
            self.docs[new["_id"]] = new
            return SimpleNamespace(matched_count=0, upserted_id=new["_id"])

    def replace_one(self, q, doc, upsert=False):
        self.writes += 1
        self.docs[q["_id"]] = copy.deepcopy(dict(doc, _id=q["_id"]))

    def find_one_and_update(self, q, upd, upsert=False):
        self.writes += 1
        for d in self.docs.values():
            if match(d, q):
                before = copy.deepcopy(d)
                self._apply(d, upd, False)
                return before
        if upsert:
            from pymongo.errors import DuplicateKeyError
            if q.get("_id") in self.docs:
                raise DuplicateKeyError("dup")
            new = {"_id": q["_id"]}
            self._apply(new, upd, True)
            self.docs[new["_id"]] = new
        return None

    def create_index(self, spec, **kw):
        self.writes += 1
        self.indexes.append((tuple(spec), kw))


class FakeDB:
    def __init__(self):
        self.colls: dict = {}

    def __getitem__(self, name):
        if name not in self.colls:
            self.colls[name] = FakeColl()
        return self.colls[name]

    def writes(self) -> int:
        return sum(c.writes for c in self.colls.values())


# ── fakes of pm and the readers ─────────────────────────────────────────────────────────────────────────────────
class FakePM:
    def __init__(self, pass_vols=None, tile_vols=None, floats=None):
        self.pass_vols = pass_vols or {}
        self.tile_vols = tile_vols or {}
        self.calls = 0

    def pm_volume(self, sym, session_iso, pass_doc, tile_doc):
        self.calls += 1
        if sym in self.pass_vols:
            return {"volume": self.pass_vols[sym], "src": "pass", "as_of": "x"}
        if tile_doc is not None and sym in self.tile_vols:
            return {"volume": self.tile_vols[sym], "src": "tile", "as_of": "y"}
        return None

    def block(self, sym, vol, float_block, now_et):
        if vol is None:
            return None, "no_volume"
        if not float_block:
            return None, "no_float"
        if float_block.get("suspect"):
            return None, "float_suspect"
        return {"pct": 100.0 * vol["volume"] / float_block["shares"], "src": vol["src"]}, None


class Readers:
    """The counting reader fakes handed to Deps."""

    def __init__(self, watch=(), carded=(), floats=None, tiles=None, watch_raises=False, carded_raises=False,
                 pass_body=None):
        self.n = {"watch_names": 0, "carded": 0, "tags": 0, "floats": 0, "pass_doc": 0, "tiles": 0}
        self.watch, self.carded_docs = list(watch), list(carded)
        self.float_map = floats or {}
        self.tile_map = tiles or {}
        self.watch_raises, self.carded_raises = watch_raises, carded_raises
        self.tiles_asked: list = []
        self.pass_body = pass_body if pass_body is not None else {"premarket": {"pm_levels": {}}}

    def watch_names(self, db, now):
        self.n["watch_names"] += 1
        if self.watch_raises:
            raise RuntimeError("watch down")
        return list(self.watch)

    def carded(self, st, session):
        self.n["carded"] += 1
        if self.carded_raises:
            raise RuntimeError("reads down")
        return copy.deepcopy(self.carded_docs)

    def tags(self, names, session, is_today):
        self.n["tags"] += 1
        return {}

    def floats(self, names, session, now, tags_by):
        self.n["floats"] += 1
        return dict(self.float_map)

    def pass_doc(self, st):
        self.n["pass_doc"] += 1
        return copy.deepcopy(self.pass_body)

    def tiles(self, db, names):
        self.n["tiles"] += 1
        self.tiles_asked.append(list(names))
        return {s: (self.tile_map[s] if isinstance(self.tile_map[s], dict) else {"_id": s})
                for s in names if s in self.tile_map}

    def total(self) -> int:
        return sum(self.n.values())


class Clock:
    def __init__(self, step=0.0):
        self.t = 1000.0
        self.step = step
        self.lock = threading.Lock()
        self.jumps: dict = {}                   # {call number: seconds to add}
        self.k = 0

    def __call__(self):
        with self.lock:
            self.k += 1
            self.t += self.step + self.jumps.get(self.k, 0.0)
            return self.t


def deps_of(rd: Readers, pm=None, clock=None, real_pm=False) -> R.Deps:
    # 2026-12-13 (spec ptag rev 2 §4.2, Ajay: "Add P tag to SI and Past A+ too..") — the two new readers are faked
    # empty here so no 12-10 test reads a real store; the 🩳 / 🅰️ lists are tested in test_gg_tags_count_2026_12_13.py.
    return R.Deps(clock=clock or Clock(), carded=rd.carded, watch_names=rd.watch_names, tags=rd.tags,
                  floats=rd.floats, pass_doc=rd.pass_doc, tiles=rd.tiles,
                  pm=None if real_pm else (pm or FakePM()),
                  listed=lambda st, s: [], aplus=lambda s: set())


def card(sym, state="triggered"):
    return {"_id": ST.key(SISO, sym), "symbol": sym, "date": SISO, "setups": {"bull_flag": {"state": state}}}


def tdoc(db, sym):
    return db[C.COLL].docs.get(ST.key(SISO, sym))


def seed(db, sym, **extra):
    db[C.COLL].docs[ST.key(SISO, sym)] = dict({"_id": ST.key(SISO, sym), "symbol": sym, "session": SISO}, **extra)


LIVE_CALLS = []


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    monkeypatch.setattr(R, "_real_db", _refuser("runner._real_db"))
    monkeypatch.setattr(R, "_store", lambda: SimpleNamespace(name="gg5-store-stub"))
    LIVE_CALLS.clear()

    def refuse(name):
        def f(*a, **k):
            LIVE_CALLS.append(name)
            raise Refused(f"{name} is refused in this test file")
        return f
    monkeypatch.setattr(TP, "fetch_trades", refuse("tape.fetch_trades"))
    monkeypatch.setattr(requests, "get", refuse("requests.get"))
    monkeypatch.setattr(requests.Session, "request", refuse("requests.Session.request"))
    from chart_maps.gajjala import run_1m
    monkeypatch.setattr(run_1m, "_popen", _refuser("run_1m._popen"))
    yield


# ── N1 — the runner never names the tape ────────────────────────────────────────────────────────────────────────
BANNED_TEXT = ("fetch_trades", "ThreadPoolExecutor", "_tape_step", "HOP_MAX_MIN")
BANNED_MODULES = ("tape_read", "on_tap")


def runner_offenders(src: str) -> list:
    """Every import of orderflow / tape_read / on_tap (any form, at any depth) + every banned text."""
    out = []
    for node in ast.walk(ast.parse(src)):
        mods = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            mods = [base] + [f"{base}.{a.name}" if base else a.name for a in node.names]
        elif isinstance(node, ast.Call) and getattr(node.func, "id", None) == "__import__" and node.args \
                and isinstance(node.args[0], ast.Constant):
            mods = [str(node.args[0].value)]
        for m in mods:
            parts = m.split(".")
            if parts[0] == "orderflow" or any(b in parts for b in BANNED_MODULES):
                out.append(m)
    out += [t for t in BANNED_TEXT if t in src]
    return out


def test_N1_NEGATIVE_runner_imports_nothing_from_orderflow_and_never_tape_read_or_on_tap():
    assert runner_offenders(RUNNER_SRC) == []


@pytest.mark.parametrize("planted", [
    "from orderflow import tape\n",
    "import orderflow.tape as TP\n",
    "def f():\n    from orderflow import qqq_flow as QF\n",
    "def f():\n    from . import tape_read\n",
    "from chart_maps.gg_tags import on_tap as OT\n",
    "x = __import__('orderflow.tape')\n",
    "def f(TP):\n    return TP.fetch_trades('A', None)\n",
    "from concurrent.futures import ThreadPoolExecutor\n",
])
def test_N1_NEGATIVE_a_planted_tape_import_or_name_bites(planted):
    assert runner_offenders(RUNNER_SRC + "\n" + planted) != []


# ── N2 — a whole pass with every live door refused ends ok ──────────────────────────────────────────────────────
def test_N2_NEGATIVE_a_whole_pass_with_fetch_trades_and_requests_refused_ends_ok_with_its_pm_counts():
    assert TP.fetch_trades.__name__ == "f" and requests.get.__name__ == "f"      # the refusers are installed
    db = FakeDB()
    pass_body = {"at": datetime(2026, 12, 9, 15, 1, tzinfo=timezone.utc),
                 "premarket": {"pm_levels": {"AAA": {"volume": 400_000.0, "et_date": SISO}}}}
    tile = {"_id": "BBB", "session": SISO, "loaded_at": datetime(2026, 12, 9, 15, 2, tzinfo=timezone.utc),
            "frames": {"1m": {"bars": [{"t": f"{SISO}T09:0{i}:00-05:00", "v": 100_000, "s": "pre"} for i in range(5)]}}}
    rd = Readers(watch=["AAA", "BBB"], carded=[card("CCC")],
                 floats={"AAA": {"shares": 1_000_000, "src": "float", "text": "Float 1.0M"},
                         "BBB": {"shares": 2_000_000, "src": "float", "text": "Float 2.0M"}},
                 tiles={"BBB": tile}, pass_body=pass_body)
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, real_pm=True))
    assert out["state"] == "ok" and out["names"] == 3
    assert out["pm"] == {"tagged": 2, "no_float": 0, "float_suspect": 0, "no_volume": 1}
    assert LIVE_CALLS == []
    assert tdoc(db, "AAA")["pm"]["pct"] == pytest.approx(40.0) and tdoc(db, "AAA")["pm"]["src"] == "pass"
    assert tdoc(db, "BBB")["pm"]["pct"] == pytest.approx(25.0) and tdoc(db, "BBB")["pm"]["src"] == "tile"
    assert tdoc(db, "CCC")["pm_why"] == "no_volume"
    assert db[C.COLL_STATE].docs["lease"]["status"] == "done"


# ── N3 — the pass doc ───────────────────────────────────────────────────────────────────────────────────────────
def _finite(v) -> bool:
    if isinstance(v, dict):
        return all(_finite(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return all(_finite(x) for x in v)
    if isinstance(v, float):
        return math.isfinite(v)
    return True


GONE_PASS_KEYS = ("hops", "rounds", "retried", "prints", "behind", "faults", "errors", "target", "pull_s", "sum_s",
                  "max_hop_s")


def test_N3_NEGATIVE_pass_doc_keys_are_PASS_KEYS_exactly_and_every_number_is_finite():
    assert R.PASS_KEYS == ("_id", "at", "session", "state", "names", "capped", "pm", "wall_s", "max_rss_mb")
    db, rd = FakeDB(), Readers(watch=["AAA"])
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, clock=Clock(step=0.5)))
    assert set(out) == set(R.PASS_KEYS)
    p = db[C.COLL_STATE].docs[C.PASS_DOC_ID]
    assert set(p) == set(R.PASS_KEYS)
    assert not (set(GONE_PASS_KEYS) & set(p)) and not (set(GONE_PASS_KEYS) & set(out))
    assert set(p["pm"]) == set(R.PM_KEYS)
    assert _finite(p) and p["session"] == SISO and p["state"] == "ok" and p["wall_s"] > 0
    assert isinstance(p["max_rss_mb"], float)
    assert S.read_pass(db)["names"] == 1


def test_NEGATIVE_a_non_finite_clock_never_reaches_the_pass_doc():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    clock = Clock()
    clock.jumps = {2: float("nan")}
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, clock=clock))
    assert _finite(out) and out["wall_s"] == 0.0


def test_the_ok_log_line_names_the_counts(caplog):
    db, rd = FakeDB(), Readers(watch=["AAA"], floats={"AAA": {"shares": 1_000_000}})
    with caplog.at_level(logging.INFO, logger="chart_maps.gg_tags.runner"):
        R.run_pass(et(10, 5), db=db, deps=deps_of(rd, FakePM(pass_vols={"AAA": 10})))
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("gg tape tags: ok — ")]
    assert len(lines) == 1 and "1 names, 1 🅿️" in lines[0]


# ── N4 — the removed names are gone ─────────────────────────────────────────────────────────────────────────────
def test_N4_NEGATIVE_removed_names_raise():
    with pytest.raises(TypeError):
        R.Deps(fetch=lambda *a, **k: None)
    with pytest.raises(TypeError):
        R.Deps(tr=object())
    # Re-pinned 2026-12-13 (spec ptag rev 2 F3) — + listed / aplus, Ajay: "Add P tag to SI and Past A+ too..".
    assert {f.name for f in dataclasses.fields(R.Deps)} == {"clock", "carded", "watch_names", "tags", "floats",
                                                           "pass_doc", "tiles", "pm", "listed", "aplus"}
    for name in ("load", "apply_hop", "note_fail", "LOAD_FIELDS"):
        assert not hasattr(S, name), name
    for name in ("START_BY_SEC", "WORKERS"):
        assert not hasattr(C, name), name
        with pytest.raises(AttributeError):
            getattr(C, name)
    for name in ("workers", "err_class", "ENV_WORKERS", "ERROR_KEYS", "FAULT_KEYS", "_tape_step", "_tr", "_chain"):
        assert not hasattr(R, name), name


# ── N5 — the stored doc holds no tape state ─────────────────────────────────────────────────────────────────────
TAPE_STATE = ("cursor", "carry", "b", "bursts", "fails", "read", "read_at")


def test_N5_NEGATIVE_ensure_inserts_exactly_the_six_keys_and_set_pm_adds_no_tape_state():
    db = FakeDB()
    now = datetime(2026, 12, 9, 15, tzinfo=timezone.utc)
    S.ensure(db, SISO, "aaa", now)
    d = tdoc(db, "AAA")
    assert set(d) == {"_id", "session", "symbol", "created_at", "updated_at", "at"} and d["symbol"] == "AAA"
    (_q, upd), = db[C.COLL].updates
    assert list(upd) == ["$setOnInsert"]
    S.set_pm(db, SISO, "AAA", {"pct": 4.0}, None, {"watch": True}, now)
    S.set_pm(db, SISO, "AAA", None, "no_float", {}, now)
    assert not (set(TAPE_STATE) & set(tdoc(db, "AAA")))


def test_N5_NEGATIVE_a_whole_pass_leaves_no_tape_state_on_any_doc():
    db, rd = FakeDB(), Readers(watch=["AAA", "BBB"], floats={"AAA": {"shares": 10}})
    R.run_pass(et(10, 5), db=db, deps=deps_of(rd, FakePM(pass_vols={"AAA": 1})))
    assert len(db[C.COLL].docs) == 2
    for d in db[C.COLL].docs.values():
        assert not (set(TAPE_STATE) & set(d)), d


class NoProjection(FakeColl):
    """A driver that ignores the projection: `served` must still cut the doc itself."""

    def find(self, q=None, projection=None):
        self.finds.append((q, projection))
        return [copy.deepcopy(d) for d in self.docs.values() if match(d, q or {})]


@pytest.mark.parametrize("coll", [FakeColl, NoProjection])
def test_N5_NEGATIVE_served_returns_id_and_SERVED_FIELDS_only_even_from_an_old_doc_with_a_read(coll):
    assert S.SERVED_FIELDS == {"symbol": 1, "pm": 1, "pm_why": 1, "pm_at": 1}
    db = FakeDB()
    db.colls[C.COLL] = coll()
    seed(db, "AAA", pm={"pct": 4.0}, pm_at=1, cursor="10:00", carry={"px": 1}, b={"0955": {}}, bursts=[1],
         fails={"n": 0}, read={"state": "ok"}, read_at=2, on_board=True, watch=False, at=3, created_at=4)
    got = S.served(db, SISO, ["AAA", "NOPE"])
    assert list(got) == ["AAA"]
    assert set(got["AAA"]) == {"_id", "symbol", "pm", "pm_at"}
    assert db[C.COLL].finds[-1][1] == S.SERVED_FIELDS


def test_served_with_no_names_makes_no_find_and_the_ttl_index_is_on_at():
    db = FakeDB()
    assert S.served(db, SISO, []) == {} and db[C.COLL].finds == []
    S.ensure_indexes(db)
    ttl = [kw for spec, kw in db[C.COLL].indexes if spec == (("at", 1),)]
    assert ttl and ttl[0]["expireAfterSeconds"] == C.TTL_DAYS * 86400
    assert any(spec == (("session", 1),) for spec, _kw in db[C.COLL].indexes)


def test_NEGATIVE_served_and_read_pass_raise_on_a_fault():
    class Down(FakeDB):
        def __getitem__(self, name):
            raise RuntimeError("mongo down")
    with pytest.raises(RuntimeError):
        S.served(Down(), SISO, ["AAA"])
    with pytest.raises(RuntimeError):
        S.read_pass(Down())


# ── N6 — MemColl has no $push ───────────────────────────────────────────────────────────────────────────────────
def test_N6_NEGATIVE_memcoll_refuses_push_and_keeps_the_lease_operators():
    m = S.MemColl()
    m.update_one({"_id": "k"}, {"$set": {"a": 1}, "$inc": {"n": 2}}, upsert=True)
    with pytest.raises(NotImplementedError):
        m.update_one({"_id": "k"}, {"$push": {"bursts": {"$each": [1], "$slice": -5}}})
    with pytest.raises(NotImplementedError):
        m.update_one({"_id": "k"}, {"$push": {"bursts": 1}})
    m.update_one({"_id": "k"}, {"$unset": {"a": ""}, "$setOnInsert": {"z": 1}})
    assert m.find_one({"_id": "k"}) == {"_id": "k", "n": 2}
    before = m.find_one_and_update({"_id": "k"}, {"$set": {"s": "running"}})
    assert before == {"_id": "k", "n": 2} and m.find_one({"_id": "k"})["s"] == "running"


# ── N7 — the visible set ────────────────────────────────────────────────────────────────────────────────────────
def test_N7_NEGATIVE_visible_is_pm_only_and_testing_is_untouched():
    assert C.VISIBLE == ("pm",)
    assert "buyers" not in C.VISIBLE
    assert C.TESTING == frozenset(C.TAPE_KEYS)
    assert C.KEYS == ("pm", "buyers", "bursts", "blocks", "dark", "retail") and C.TAPE_KEYS == C.KEYS[1:]
    src = Path(C.__file__).read_text(encoding="utf-8")
    assert any(line.startswith('VISIBLE = ("pm",)') for line in src.splitlines())   # the contracts.mjs regex


# ── lease ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_lease_held_second_child_is_busy_reads_nothing_and_counts_busy():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    now = et(10, 5)
    db[C.COLL_STATE].docs["lease"] = {"_id": "lease", "status": "running", "held_by": ST.LEASE_ON_DEMAND,
                                      "token": "x", "claimed_at": now.astimezone(timezone.utc) - timedelta(seconds=10)}
    db[C.COLL_STATE].docs[C.PASS_DOC_ID] = {"_id": C.PASS_DOC_ID, "names": 7, "state": "ok", "busy_n": 1}
    out = R.run_pass(now, db=db, deps=deps_of(rd))
    assert out == {"state": "busy"}
    assert rd.total() == 0
    p = db[C.COLL_STATE].docs[C.PASS_DOC_ID]
    assert p["busy_n"] == 2 and p["busy_at"] == now.astimezone(timezone.utc)
    assert (p["names"], p["state"]) == (7, "ok")
    assert db[C.COLL].docs == {}


def test_NEGATIVE_old_gap_a_child_231s_after_a_released_one_is_claimed_and_runs(monkeypatch):
    seen = []
    real = ST.GajjalaStore.claim_lease

    def spy(self, now, source=ST.LEASE_CRON, **kw):
        seen.append(source)
        return real(self, now, source, **kw)
    monkeypatch.setattr(ST.GajjalaStore, "claim_lease", spy)
    db, rd = FakeDB(), Readers(watch=["AAA"])
    assert R.run_pass(et(10, 5), db=db, deps=deps_of(rd))["state"] == "ok"
    assert db[C.COLL_STATE].docs["lease"]["status"] == "done"
    out = R.run_pass(et(10, 5) + timedelta(seconds=231), db=db, deps=deps_of(rd))
    assert out["state"] == "ok"
    assert seen == [ST.LEASE_ON_DEMAND, ST.LEASE_ON_DEMAND]
    assert db[C.COLL_STATE].docs["lease"]["held_by"] == ST.LEASE_ON_DEMAND


def test_NEGATIVE_a_pm_step_that_raises_still_releases_the_lease(monkeypatch):
    db, rd = FakeDB(), Readers(watch=["AAA"])
    monkeypatch.setattr(R, "_pm_step", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        R.run_pass(et(10, 5), db=db, deps=deps_of(rd))
    assert db[C.COLL_STATE].docs["lease"]["status"] == "done"
    assert C.PASS_DOC_ID not in db[C.COLL_STATE].docs


# ── switch / window ─────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_switch_off_reads_and_writes_nothing(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "off")
    db, rd = FakeDB(), Readers(watch=["AAA"])
    assert R.run_pass(et(10, 5), db=db, deps=deps_of(rd)) == {"state": "off"}
    assert rd.total() == 0 and db.writes() == 0
    monkeypatch.setenv(C.ENV_SWITCH, " OFF ")
    assert R.enabled() is False


def test_enabled_default_is_on_when_the_switch_is_absent(monkeypatch):
    monkeypatch.delenv(C.ENV_SWITCH)
    assert R.enabled() is True
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    assert R.enabled() is True


@pytest.mark.parametrize("when", [et(3, 59), et(20, 6), et(10, 5, day=date(2026, 12, 12)),
                                  et(10, 5, day=date(2026, 12, 25))])
def test_NEGATIVE_closed_day_or_outside_the_pass_window_is_closed_with_no_reads(when):
    db, rd = FakeDB(), Readers(watch=["AAA"])
    assert R.run_pass(when, db=db, deps=deps_of(rd)) == {"state": "closed"}
    assert rd.total() == 0 and db.writes() == 0


# ── names ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_names_watch_first_then_carded_by_state_then_symbol_capped_and_deduplicated():
    watch = [f"W{i:03d}" for i in range(100)]
    carded = [card("W000", "aplus")] + [card(f"C{i:03d}", "forming" if i % 2 else "aplus") for i in range(51)]
    rd = Readers(watch=watch, carded=carded)
    names, n_cut, flags = R.names_for(FakeDB(), None, DAY, et(10, 5), deps_of(rd))
    assert len(names) == C.MAX_NAMES == 150 and n_cut == 1
    assert names[:100] == watch                                 # his Watch names first, in order
    rest = names[100:]
    aplus = sorted(f"C{i:03d}" for i in range(51) if i % 2 == 0)
    forming = sorted(f"C{i:03d}" for i in range(51) if i % 2)
    assert rest == (aplus + forming)[:50]
    assert names.count("W000") == 1
    assert flags["W000"] == {"on_board": True, "watch": True}
    assert flags["W001"] == {"on_board": False, "watch": True}
    assert flags[rest[0]] == {"on_board": True, "watch": False}


def test_names_in_a_pass_are_read_once_each_and_capped_is_in_the_pass_doc():
    db = FakeDB()
    rd = Readers(watch=["AAA", "BBB"], carded=[card("AAA"), card("CCC")])
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd))
    assert sorted(db[C.COLL].docs) == sorted(ST.key(SISO, s) for s in ("AAA", "BBB", "CCC"))
    assert out["names"] == 3 and out["capped"] == 0
    assert rd.n["watch_names"] == 1 and rd.n["carded"] == 1


def test_capped_counts_the_names_past_the_cap(monkeypatch):
    monkeypatch.setattr(C, "MAX_NAMES", 2)
    db, rd = FakeDB(), Readers(watch=["AAA", "BBB", "CCC", "DDD"])
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd))
    assert out["names"] == 2 and out["capped"] == 2 and len(db[C.COLL].docs) == 2


def test_NEGATIVE_watch_names_raising_gives_carded_only_with_one_log_line(caplog):
    rd = Readers(watch=["AAA"], carded=[card("CCC")], watch_raises=True)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gg_tags.runner"):
        names, n_cut, _f = R.names_for(FakeDB(), None, DAY, et(10, 5), deps_of(rd))
    assert names == ["CCC"] and n_cut == 0
    assert len([r for r in caplog.records if "watch names unavailable" in r.getMessage()]) == 1


def test_NEGATIVE_carded_fault_gives_watch_names_only(caplog):
    rd = Readers(watch=["AAA"], carded=[card("CCC")], carded_raises=True)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gg_tags.runner"):
        names, _n, _f = R.names_for(FakeDB(), None, DAY, et(10, 5), deps_of(rd))
    assert names == ["AAA"]
    assert len([r for r in caplog.records if "carded names unavailable" in r.getMessage()]) == 1


def test_carded_today_is_one_projected_find_kept_by_the_board_rule():
    from chart_maps.gajjala_watch import tags as WT
    reads = FakeColl([card("AAA", "triggered"), card("BBB", "none"), dict(card("ZZZ"), date="2026-12-08")])
    st = SimpleNamespace(coll=lambda name: reads if name == ST.READS else None)
    out = S.carded_today(st, DAY)
    assert [d["symbol"] for d in out] == ["AAA"]
    assert reads.finds == [({"date": SISO}, dict(WT.TAGS_READ_FIELDS))]
    with pytest.raises(LookupError):                            # NEGATIVE no handle → raises (names_for logs it)
        S.carded_today(SimpleNamespace(coll=lambda name: None), DAY)


# ── 🅿️ step ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_pm_step_writes_the_block_or_unsets_it_with_the_reason():
    db = FakeDB()
    rd = Readers(watch=["AAA", "BBB", "CCC", "DDD"],
                 floats={"AAA": {"shares": 1_000_000}, "BBB": {"shares": 2_000_000}, "DDD": {"shares": 5, "suspect": True}},
                 tiles={"BBB": True})
    seed(db, "CCC", pm={"pct": 9.0})                            # an old block that must be unset
    pm = FakePM(pass_vols={"AAA": 400_000}, tile_vols={"BBB": 500_000})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, pm))
    assert rd.tiles_asked == [["BBB", "CCC", "DDD"]]           # ONE tiles find, only names with no pass volume
    a, b, c, d = (tdoc(db, s) for s in ("AAA", "BBB", "CCC", "DDD"))
    assert a["pm"] == {"pct": 40.0, "src": "pass"} and "pm_why" not in a and a["watch"] is True
    assert b["pm"] == {"pct": 25.0, "src": "tile"}
    assert "pm" not in c and c["pm_why"] == "no_volume"
    assert "pm" not in d and d["pm_why"] == "no_volume"
    assert out["pm"] == {"tagged": 2, "no_float": 0, "float_suspect": 0, "no_volume": 2}
    assert LIVE_CALLS == []


def test_NEGATIVE_pm_no_float_and_suspect_float_are_reasons_not_blocks():
    db = FakeDB()
    rd = Readers(watch=["AAA", "BBB"], floats={"BBB": {"shares": 5, "suspect": True}})
    pm = FakePM(pass_vols={"AAA": 1, "BBB": 1})
    out = R.run_pass(et(4, 1), db=db, deps=deps_of(rd, pm))
    assert tdoc(db, "AAA")["pm_why"] == "no_float" and tdoc(db, "BBB")["pm_why"] == "float_suspect"
    assert out["pm"] == {"tagged": 0, "no_float": 1, "float_suspect": 1, "no_volume": 0}
    assert rd.n["tiles"] == 0                                   # every name had a pass volume


def test_NEGATIVE_an_empty_float_answer_is_a_read_fault_and_every_old_block_stays():
    """Review 2026-12-10: float_read.section is fail-soft ({} on a fault). {} for a non-empty list must never unset the
    blocks and write "no float on file" for every name."""
    db = FakeDB()
    rd = Readers(watch=["AAA", "BBB"], floats={})
    for s in ("AAA", "BBB"):
        seed(db, s, pm={"pct": 40.0, "src": "pass"})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, FakePM(pass_vols={"AAA": 1, "BBB": 1})))
    for s in ("AAA", "BBB"):
        d = tdoc(db, s)
        assert d["pm"] == {"pct": 40.0, "src": "pass"} and "pm_why" not in d
    assert out["pm"] == {"tagged": 0, "no_float": 0, "float_suspect": 0, "no_volume": 0}
    assert out["state"] == "ok"


# ── --dry-run / spawn ───────────────────────────────────────────────────────────────────────────────────────────
def test_dry_run_writes_nothing_real_and_passes_2_prints_two_pass_docs(monkeypatch):
    real = FakeDB()
    real[WC.COLL_TILES].docs["AAA"] = {"_id": "AAA"}
    monkeypatch.setattr(R, "_real_db", lambda: real)
    rd = Readers(watch=["AAA"])
    monkeypatch.setattr(R, "_default_deps", lambda: deps_of(rd))
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = R.main(["--dry-run", "--json", "--now", "2026-12-09T10:05", "--passes", "2"])
    assert rc == 0
    docs = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
    assert len(docs) == 2 and all(set(d) == set(R.PASS_KEYS) and d["state"] == "ok" for d in docs)
    ats = [datetime.fromisoformat(d["at"]) for d in docs]
    assert (ats[1] - ats[0]).total_seconds() == C.CADENCE_SEC
    assert real.writes() == 0 and set(real.colls) <= {WC.COLL_TILES}
    assert LIVE_CALLS == []


def test_dry_run_text_line_prints_state_names_pm_and_wall(monkeypatch):
    monkeypatch.setattr(R, "_real_db", lambda: FakeDB())
    rd = Readers(watch=["AAA"], floats={"AAA": {"shares": 100}})
    monkeypatch.setattr(R, "_default_deps", lambda: deps_of(rd, FakePM(pass_vols={"AAA": 1})))
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert R.main(["--dry-run", "--now", "2026-12-09T10:05"]) == 0
    line = buf.getvalue().strip()
    assert line.startswith("pass 1: ok names 1 🅿️ 1 wall ") and "hops" not in line and "behind" not in line


def test_NEGATIVE_dry_db_refuses_every_write_to_a_real_collection():
    real = FakeDB()
    dry = S.DryDB(real)
    with pytest.raises(PermissionError):
        dry[WC.COLL_TILES].update_one({"_id": "AAA"}, {"$set": {"x": 1}})
    with pytest.raises(PermissionError):
        dry["gajjala_reads"].replace_one({"_id": "x"}, {})
    dry[C.COLL].update_one({"_id": "k"}, {"$set": {"a": 1}}, upsert=True)
    assert real.writes() == 0 and dry[C.COLL].find_one({"_id": "k"}) == {"_id": "k", "a": 1}


def test_argv_child_is_exact_and_spawn_never_raises(monkeypatch):
    assert C.ARGV_CHILD == [sys.executable, "-m", "chart_maps.gg_tags.runner", "--child"]
    from chart_maps.gajjala import run_1m

    def boom(argv, name):
        raise OSError("no fork")
    monkeypatch.setattr(run_1m, "_popen", boom)
    assert R.spawn() is False                                   # NEGATIVE: raises inside → False
    got = []
    monkeypatch.setattr(run_1m, "_popen", lambda argv, name: got.append((argv, name)) or SimpleNamespace(pid=1))
    assert R.spawn() is True and got == [(C.ARGV_CHILD, R.PROC_NAME)]
    monkeypatch.setattr(run_1m, "_popen", lambda argv, name: None)
    assert R.spawn() is False


def test_NEGATIVE_child_mode_with_the_switch_off_spawns_and_reads_nothing(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "off")
    assert R.main(["--child"]) == 0                             # _real_db is a refuser: never reached


# ── store shapes ────────────────────────────────────────────────────────────────────────────────────────────────
def test_ensure_never_resets_an_existing_doc():
    db = FakeDB()
    now = datetime(2026, 12, 9, 15, tzinfo=timezone.utc)
    S.ensure(db, SISO, "aaa", now)
    assert tdoc(db, "AAA")["symbol"] == "AAA" and tdoc(db, "AAA")["created_at"] == now
    db[C.COLL].docs[ST.key(SISO, "AAA")]["pm"] = {"pct": 3.0}
    S.ensure(db, SISO, "AAA", now + timedelta(hours=1))
    d = tdoc(db, "AAA")
    assert d["pm"] == {"pct": 3.0} and d["created_at"] == now and d["at"] == now


def test_tile_states_order_is_the_board_order():
    assert tab.TILE_STATES[0] == "aplus"                        # the names order test leans on it
