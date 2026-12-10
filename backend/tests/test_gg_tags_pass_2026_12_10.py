"""🏷 GG tape + premarket tags — the cron child (spec tapetags §3.4, package be-pass, 2026-12-10).

Ajay 2026-12-10 ~07:00 ET: "Yes please dd these love it" — then "May be add tags". INFO ONLY.

Hermetic: Mongo is an in-memory fake handed in as `db` (the real accessor `runner._real_db` RAISES a BaseException);
`tape_read` / `pm` are faked through `runner.Deps` (tr= / pm=); every reader is a counting fake; `run_1m._popen` is
replaced (no real child is ever spawned); no Massive fetch (Deps.fetch is a refuser and the fake pull never calls it).
Every fake pull is recorded and an autouse fixture asserts on EVERY test that no pull spans more than QF.HOP_MAX_MIN
minutes and every hop sits on 5-minute edges [C7]. conftest assigns the switch "off"; this file sets it "on" itself.
NEGATIVES marked.
"""
from __future__ import annotations

import copy
import io
import json
import logging
import math
import sys
import threading
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import runner as R
from chart_maps.gg_tags import store as S
from orderflow import qqq_flow as QF
from orderflow import tape as TP

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 9)                         # a Wednesday, market day
SISO = DAY.isoformat()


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
        self.before_update = None                # hook(q, upd) — a race between load and apply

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
            elif op == "$push":
                for k, spec in fields.items():
                    cur, _ = _get(doc, k)
                    arr = list(cur or []) + list(spec["$each"])
                    arr = arr[spec["$slice"]:] if spec.get("$slice") else arr
                    _set(doc, k, arr)
            else:
                raise NotImplementedError(op)

    def update_one(self, q, upd, upsert=False):
        with self.lock:
            if self.before_update is not None:
                self.before_update(self, q, upd)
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


# ── fakes of tape_read / pm and the readers ──────────────────────────────────────────────────────────────────────
_ALL_TR: list = []


class FakeTR:
    """Prints = {SYM: [(minute, price, size)]}. sum_hop is PATH-INDEPENDENT (per 5-minute bucket sums)."""

    def __init__(self, prints=None, faults=None, on_pull=None):
        self.prints = prints or {}
        self.faults = faults or {}               # {(SYM, nth pull of SYM): why}
        self.on_pull = on_pull
        self.calls: list = []
        self.reads: list = []
        self.lock = threading.Lock()
        _ALL_TR.append(self)

    def target_m(self, now_et):
        return QF._min(QF.target_hm(now_et))

    def pull(self, sym, day, start_m, end_m, *, fine=False, fetch=None):
        with self.lock:
            self.calls.append((sym, start_m, end_m, fine))
            nth = sum(1 for c in self.calls if c[0] == sym)
        if self.on_pull:
            self.on_pull(sym, start_m, end_m)
        why = self.faults.get((sym, nth))
        if why:
            return {"ok": False, "why": why, "trades": None, "retried": False}
        t = [p for p in self.prints.get(sym, []) if start_m <= p[0] < end_m]
        return {"ok": True, "why": None, "trades": t or None, "retried": False}

    @staticmethod
    def whole(trades):
        rows: dict = {}
        for m, px, sz in trades or []:
            r = rows.setdefault(QF._key(m - m % 5), {"n": 0, "bs": 0.0, "px": None})
            r["n"] += 1
            r["bs"] += sz
            r["px"] = px
        return rows

    def sum_hop(self, trades, carry, day):
        if any(t[1] == _SUM_RAISE_PRICE for t in trades or []):
            raise ValueError("non_finite")
        rows = self.whole(trades)
        new = {"px": trades[-1][1], "dir": 0} if trades else carry
        bursts = [{"t": QF._hm_s(trades[-1][0]), "side": "buy"}] if trades else []
        return rows, new, bursts

    def read_of(self, sym, doc, as_of_m):
        self.reads.append((sym, as_of_m))
        n = sum(r["n"] for k, r in doc["b"].items() if QF._min(k) < as_of_m)
        return {"state": "ok" if n else "no_prints", "n": n, "as_of": QF._hm_s(as_of_m)}


_SUM_RAISE_PRICE = 666.0                     # a print at this price makes the fake sum_hop raise ValueError


def minutes(sym_price, start=(4, 0), end=(10, 15), size=100):
    a, b = QF._min(start), QF._min(end)
    return [(m, sym_price, size) for m in range(a, b)]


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

    def __init__(self, watch=(), carded=(), floats=None, tiles=None, watch_raises=False, carded_raises=False):
        self.n = {"watch_names": 0, "carded": 0, "tags": 0, "floats": 0, "pass_doc": 0, "tiles": 0, "fetch": 0}
        self.watch, self.carded_docs = list(watch), list(carded)
        self.float_map = floats or {}
        self.tile_map = tiles or {}
        self.watch_raises, self.carded_raises = watch_raises, carded_raises
        self.tiles_asked: list = []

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
        return {"premarket": {"pm_levels": {}}}

    def tiles(self, db, names):
        self.n["tiles"] += 1
        self.tiles_asked.append(list(names))
        return {s: {"_id": s} for s in names if s in self.tile_map}

    def fetch(self, *a, **k):
        self.n["fetch"] += 1
        raise Refused("fetch")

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


def deps_of(rd: Readers, tr: FakeTR, pm: FakePM = None, clock=None) -> R.Deps:
    return R.Deps(fetch=rd.fetch, clock=clock or Clock(), carded=rd.carded, watch_names=rd.watch_names, tags=rd.tags,
                  floats=rd.floats, pass_doc=rd.pass_doc, tiles=rd.tiles, tr=tr, pm=pm or FakePM())


def card(sym, state="triggered"):
    return {"_id": ST.key(SISO, sym), "symbol": sym, "date": SISO, "setups": {"bull_flag": {"state": state}}}


def tdoc(db, sym):
    return db[C.COLL].docs.get(ST.key(SISO, sym))


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    monkeypatch.setattr(R, "_real_db", _refuser("runner._real_db"))
    monkeypatch.setattr(R, "_store", lambda: SimpleNamespace(name="gg5-store-stub"))
    monkeypatch.setattr(TP, "fetch_trades", _refuser("tape.fetch_trades"))
    from chart_maps.gajjala import run_1m
    monkeypatch.setattr(run_1m, "_popen", _refuser("run_1m._popen"))
    _ALL_TR.clear()
    yield
    for tr in _ALL_TR:                                         # NEGATIVE [C7], on every test
        for sym, a, b, _fine in tr.calls:
            assert 0 < b - a <= QF.HOP_MAX_MIN, (sym, a, b)
            assert a % 5 == 0 and b % 5 == 0, (sym, a, b)


# ── the catch-up and the steady state [C7] ──────────────────────────────────────────────────────────────────────
def test_two_passes_catch_up_in_hops_then_one_hop_totals_equal_one_whole_day_sum():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    prints = {"AAA": minutes(2.0)}
    tr = FakeTR(prints)
    out1 = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert out1["state"] == "ok" and out1["target"] == "10:00"
    assert out1["hops"] == 12 and out1["rounds"] == 12 and out1["behind"] == 0
    assert [(a, b) for _s, a, b, _f in tr.calls] == [(240 + 30 * i, 270 + 30 * i) for i in range(12)]
    cas = [q for q, _u in db[C.COLL].updates if "cursor" in q]
    assert len(cas) == 12                                       # each hop its own compare-and-set
    assert [q["cursor"] for q in cas] == [QF._hm_s(240 + 30 * i) for i in range(12)]
    d = tdoc(db, "AAA")
    assert d["cursor"] == "10:00" and d["read"]["as_of"] == "10:00" and d["read"]["n"] == 360
    assert tr.reads == [("AAA", 600)]                           # read_of ONLY on the hop reaching the target

    out2 = R.run_pass(et(10, 10), db=db, deps=deps_of(rd, tr))
    assert out2["hops"] == 1 and out2["rounds"] == 1 and out2["target"] == "10:05"
    assert tr.calls[-1][1:3] == (600, 605)
    d = tdoc(db, "AAA")
    whole = FakeTR.whole([p for p in prints["AAA"] if p[0] < 605])
    assert {k: {f: v[f] for f in ("n", "bs")} for k, v in d["b"].items()} == \
        {k: {f: v[f] for f in ("n", "bs")} for k, v in whole.items()}   # no bucket counted twice
    assert d["read"]["n"] == 365 and d["cursor"] == "10:05"
    assert len(d["bursts"]) <= TP.BURSTS_MAX


def test_NEGATIVE_a_fault_on_hop_k_keeps_hops_before_it_and_the_next_pass_resumes_there():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    tr = FakeTR({"AAA": minutes(2.0)}, faults={("AAA", 5): "rate_limited"})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert out["faults"]["rate_limited"] == 1 and out["behind"] == 1 and out["hops"] == 5
    assert len(tr.calls) == 5                                   # not retried in the same pass
    d = tdoc(db, "AAA")
    assert d["cursor"] == "06:00"                               # hop 5 started at 06:00
    assert d["fails"]["n"] == 1 and d["fails"]["last_why"] == "rate_limited"
    assert "read" not in d and "read_at" not in d               # the target was never reached
    assert sum(r["n"] for r in d["b"].values()) == 120          # hops 1..4 stay applied
    R.run_pass(et(10, 10), db=db, deps=deps_of(rd, tr))
    assert tr.calls[5][1] == 360                                # resumes at the stored cursor
    d = tdoc(db, "AAA")
    assert d["cursor"] == "10:05" and d["fails"]["n"] == 0 and d["read"]["n"] == 365


def test_fine_after_a_truncated_fault_and_an_applied_hop_resets_n_but_keeps_last_why():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    db[C.COLL].docs[ST.key(SISO, "AAA")] = {"_id": ST.key(SISO, "AAA"), "symbol": "AAA", "session": SISO,
                                            "cursor": "09:55", "carry": None, "b": {}, "bursts": [],
                                            "fails": {"n": 2, "last_at": None, "last_why": "truncated"}}
    tr = FakeTR({"AAA": minutes(2.0)})
    R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert tr.calls[0][3] is True                               # first pull in minute edges
    d = tdoc(db, "AAA")
    assert d["fails"]["n"] == 0 and d["fails"]["last_why"] == "truncated"


def test_NEGATIVE_no_fine_pull_when_the_last_fault_was_not_truncated():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    db[C.COLL].docs[ST.key(SISO, "AAA")] = {"_id": ST.key(SISO, "AAA"), "symbol": "AAA", "session": SISO,
                                            "cursor": "09:55", "carry": None, "b": {}, "bursts": [],
                                            "fails": {"n": 1, "last_at": None, "last_why": "rate_limited"}}
    tr = FakeTR({"AAA": minutes(2.0)})
    R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert tr.calls[0][3] is False


def test_read_written_only_by_the_hop_reaching_the_target_a_budget_cut_leaves_the_old_read():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    old_at = datetime(2026, 12, 9, 13, 0, tzinfo=timezone.utc)
    db[C.COLL].docs[ST.key(SISO, "AAA")] = {"_id": ST.key(SISO, "AAA"), "symbol": "AAA", "session": SISO,
                                            "cursor": "04:00", "carry": None, "b": {}, "bursts": [],
                                            "fails": {"n": 0, "last_at": None, "last_why": None},
                                            "read": {"state": "ok", "n": 7}, "read_at": old_at}
    tr = FakeTR({"AAA": minutes(2.0)})
    clock = Clock(step=0.0)

    def jump(sym, a, b):                                        # past the budget after the third pull
        if len(tr.calls) == 3:
            clock.t += C.START_BY_SEC + 1
    tr.on_pull = jump
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr, clock=clock))
    assert out["state"] == "budget" and out["behind"] == 1 and out["hops"] == 3
    d = tdoc(db, "AAA")
    assert d["cursor"] == "05:30"                               # the cursor advanced …
    assert d["read"] == {"state": "ok", "n": 7} and d["read_at"] == old_at   # … the read did not
    assert tr.reads == []


def test_budget_no_hop_starts_after_START_BY_SEC_and_behind_is_counted(monkeypatch):
    monkeypatch.setattr(C, "WORKERS", 1)
    db, rd = FakeDB(), Readers(watch=["AAA", "BBB", "CCC"])
    for s in ("AAA", "BBB", "CCC"):
        db[C.COLL].docs[ST.key(SISO, s)] = {"_id": ST.key(SISO, s), "symbol": s, "session": SISO, "cursor": "09:55",
                                            "carry": None, "b": {}, "bursts": [], "fails": {"n": 0}}
    tr = FakeTR({s: minutes(2.0) for s in ("AAA", "BBB", "CCC")})
    clock = Clock()
    tr.on_pull = lambda sym, a, b: setattr(clock, "t", clock.t + C.START_BY_SEC + 1)
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr, clock=clock))
    assert [c[0] for c in tr.calls] == ["AAA"]                 # BBB / CCC never start
    assert out["state"] == "budget" and out["behind"] == 2 and out["hops"] == 1


def test_NEGATIVE_lost_race_drops_the_hop_and_leaves_the_stored_sums():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    tr = FakeTR({"AAA": minutes(2.0)})

    def race(coll, q, upd):                                     # another child moved the cursor first
        if "cursor" in q and q["cursor"] == "04:00":
            coll.docs[ST.key(SISO, "AAA")]["cursor"] = "04:30"
            coll.before_update = None
    db[C.COLL].before_update = race
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert out["faults"]["lost"] == 1 and out["hops"] == 1 and out["behind"] == 1
    d = tdoc(db, "AAA")
    assert d["b"] == {} and d["cursor"] == "04:30" and "read" not in d
    assert len(tr.calls) == 1                                   # the name leaves this pass


def test_NEGATIVE_rate_limited_keeps_cursor_and_the_old_read():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    old_at = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)
    db[C.COLL].docs[ST.key(SISO, "AAA")] = {"_id": ST.key(SISO, "AAA"), "symbol": "AAA", "session": SISO,
                                            "cursor": "10:00", "carry": {"px": 2.0, "dir": 1}, "b": {"0955": {"n": 1}},
                                            "bursts": [], "fails": {"n": 0, "last_why": None},
                                            "read": {"state": "ok", "n": 1}, "read_at": old_at}
    tr = FakeTR({"AAA": minutes(2.0)}, faults={("AAA", 1): "rate_limited"})
    out = R.run_pass(et(10, 10), db=db, deps=deps_of(rd, tr))
    d = tdoc(db, "AAA")
    assert out["faults"]["rate_limited"] == 1
    assert d["cursor"] == "10:00" and d["fails"]["n"] == 1 and d["b"] == {"0955": {"n": 1}}
    assert d["read"] == {"state": "ok", "n": 1} and d["read_at"] == old_at


def test_NEGATIVE_sum_hop_raising_is_fault_bad_and_nothing_is_written():
    db, rd = FakeDB(), Readers(watch=["BAD"])
    tr = FakeTR({"BAD": minutes(_SUM_RAISE_PRICE, start=(9, 55))})
    db[C.COLL].docs[ST.key(SISO, "BAD")] = {"_id": ST.key(SISO, "BAD"), "symbol": "BAD", "session": SISO,
                                            "cursor": "09:55", "carry": None, "b": {}, "bursts": [],
                                            "fails": {"n": 0, "last_why": None}}
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    d = tdoc(db, "BAD")
    assert out["faults"]["bad"] == 1 and out["behind"] == 1
    assert d["cursor"] == "09:55" and d["b"] == {} and "read" not in d and d["bursts"] == []
    assert d["fails"] == {"n": 1, "last_why": "bad", "last_at": d["fails"]["last_at"]}


# ── lease [C8] ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_lease_held_second_child_is_busy_reads_nothing_and_counts_busy(monkeypatch):
    db, rd = FakeDB(), Readers(watch=["AAA"])
    tr = FakeTR({"AAA": minutes(2.0)})
    now = et(10, 5)
    db[C.COLL_STATE].docs["lease"] = {"_id": "lease", "status": "running", "held_by": ST.LEASE_ON_DEMAND,
                                      "token": "x", "claimed_at": now.astimezone(timezone.utc) - timedelta(seconds=10)}
    db[C.COLL_STATE].docs[C.PASS_DOC_ID] = {"_id": C.PASS_DOC_ID, "names": 7, "hops": 3, "state": "ok",
                                            "busy_n": 1}
    out = R.run_pass(now, db=db, deps=deps_of(rd, tr))
    assert out == {"state": "busy"}
    assert rd.total() == 0 and tr.calls == []
    p = db[C.COLL_STATE].docs[C.PASS_DOC_ID]
    assert p["busy_n"] == 2 and p["busy_at"] == now.astimezone(timezone.utc)
    assert (p["names"], p["hops"], p["state"]) == (7, 3, "ok")
    assert db[C.COLL].docs == {}


def test_NEGATIVE_old_gap_a_child_231s_after_a_released_one_is_claimed_and_runs(monkeypatch):
    seen = []
    real = ST.GajjalaStore.claim_lease

    def spy(self, now, source=ST.LEASE_CRON, **kw):
        seen.append(source)
        return real(self, now, source, **kw)
    monkeypatch.setattr(ST.GajjalaStore, "claim_lease", spy)
    db, rd = FakeDB(), Readers(watch=["AAA"])
    tr = FakeTR({"AAA": minutes(2.0)})
    assert R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))["state"] == "ok"
    assert db[C.COLL_STATE].docs["lease"]["status"] == "done"
    out = R.run_pass(et(10, 5) + timedelta(seconds=231), db=db, deps=deps_of(rd, tr))
    assert out["state"] == "ok"
    assert seen == [ST.LEASE_ON_DEMAND, ST.LEASE_ON_DEMAND]
    assert db[C.COLL_STATE].docs["lease"]["held_by"] == ST.LEASE_ON_DEMAND


# ── switch / window ─────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_switch_off_reads_and_writes_nothing(monkeypatch):
    monkeypatch.delenv(C.ENV_SWITCH)
    monkeypatch.setenv(C.ENV_SWITCH, "off")
    db, rd = FakeDB(), Readers(watch=["AAA"])
    tr = FakeTR({"AAA": minutes(2.0)})
    assert R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr)) == {"state": "off"}
    assert rd.total() == 0 and tr.calls == [] and db.writes() == 0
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
    tr = FakeTR({"AAA": minutes(2.0)})
    assert R.run_pass(when, db=db, deps=deps_of(rd, tr)) == {"state": "closed"}
    assert rd.total() == 0 and tr.calls == [] and db.writes() == 0


# ── names ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_names_watch_first_then_carded_by_state_then_symbol_capped_and_deduplicated():
    watch = [f"W{i:03d}" for i in range(100)]
    carded = [card("W000", "aplus")] + [card(f"C{i:03d}", "forming" if i % 2 else "aplus") for i in range(51)]
    rd = Readers(watch=watch, carded=carded)
    names, n_cut, flags = R.names_for(FakeDB(), None, DAY, et(10, 5), deps_of(rd, FakeTR()))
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


def test_names_in_a_pass_are_read_once_and_capped_is_in_the_pass_doc():
    db = FakeDB()
    rd = Readers(watch=["AAA", "BBB"], carded=[card("AAA"), card("CCC")])
    tr = FakeTR({s: minutes(2.0, start=(9, 55)) for s in ("AAA", "BBB", "CCC")})
    for s in ("AAA", "BBB", "CCC"):
        db[C.COLL].docs[ST.key(SISO, s)] = {"_id": ST.key(SISO, s), "symbol": s, "session": SISO, "cursor": "09:55",
                                            "carry": None, "b": {}, "bursts": [], "fails": {"n": 0}}
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert sorted(c[0] for c in tr.calls) == ["AAA", "BBB", "CCC"] and out["names"] == 3 and out["capped"] == 0


def test_NEGATIVE_watch_names_raising_gives_carded_only_with_one_log_line(caplog):
    rd = Readers(watch=["AAA"], carded=[card("CCC")], watch_raises=True)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gg_tags.runner"):
        names, n_cut, _f = R.names_for(FakeDB(), None, DAY, et(10, 5), deps_of(rd, FakeTR()))
    assert names == ["CCC"] and n_cut == 0
    assert len([r for r in caplog.records if "watch names unavailable" in r.getMessage()]) == 1


def test_NEGATIVE_carded_fault_gives_watch_names_only(caplog):
    rd = Readers(watch=["AAA"], carded=[card("CCC")], carded_raises=True)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gg_tags.runner"):
        names, _n, _f = R.names_for(FakeDB(), None, DAY, et(10, 5), deps_of(rd, FakeTR()))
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
def test_pm_step_makes_no_tape_read_and_writes_the_block_or_unsets_it_with_the_reason():
    db = FakeDB()
    rd = Readers(watch=["AAA", "BBB", "CCC", "DDD"],
                 floats={"AAA": {"shares": 1_000_000}, "BBB": {"shares": 2_000_000}, "DDD": {"shares": 5, "suspect": True}},
                 tiles={"BBB": True})
    for s in ("AAA", "BBB", "CCC", "DDD"):                     # at the target already → the tape step pulls nothing
        db[C.COLL].docs[ST.key(SISO, s)] = {"_id": ST.key(SISO, s), "symbol": s, "session": SISO, "cursor": "10:00",
                                            "carry": None, "b": {}, "bursts": [], "fails": {"n": 0}}
    db[C.COLL].docs[ST.key(SISO, "CCC")]["pm"] = {"pct": 9.0}  # an old block that must be unset
    tr = FakeTR()
    pm = FakePM(pass_vols={"AAA": 400_000}, tile_vols={"BBB": 500_000})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr, pm))
    assert tr.calls == [] and rd.n["fetch"] == 0
    assert rd.tiles_asked == [["BBB", "CCC", "DDD"]]           # ONE tiles find, only names with no pass volume
    a, b, c, d = (tdoc(db, s) for s in ("AAA", "BBB", "CCC", "DDD"))
    assert a["pm"] == {"pct": 40.0, "src": "pass"} and "pm_why" not in a and a["watch"] is True
    assert b["pm"] == {"pct": 25.0, "src": "tile"}
    assert "pm" not in c and c["pm_why"] == "no_volume"
    assert "pm" not in d and d["pm_why"] == "no_volume"
    assert out["pm"] == {"tagged": 2, "no_float": 0, "float_suspect": 0, "no_volume": 2}


def test_NEGATIVE_pm_no_float_and_suspect_float_are_reasons_not_blocks():
    db = FakeDB()
    rd = Readers(watch=["AAA", "BBB"], floats={"BBB": {"shares": 5, "suspect": True}})
    pm = FakePM(pass_vols={"AAA": 1, "BBB": 1})
    out = R.run_pass(et(4, 1), db=db, deps=deps_of(rd, FakeTR(), pm))
    assert tdoc(db, "AAA")["pm_why"] == "no_float" and tdoc(db, "BBB")["pm_why"] == "float_suspect"
    assert out["pm"] == {"tagged": 0, "no_float": 1, "float_suspect": 1, "no_volume": 0}
    assert rd.n["tiles"] == 0                                   # every name had a pass volume


# ── --dry-run / spawn ───────────────────────────────────────────────────────────────────────────────────────────
def test_dry_run_writes_nothing_real_and_passes_2_prints_two_pass_docs(monkeypatch):
    real = FakeDB()
    real[WC.COLL_TILES].docs["AAA"] = {"_id": "AAA"}
    monkeypatch.setattr(R, "_real_db", lambda: real)
    rd = Readers(watch=["AAA"])
    tr = FakeTR({"AAA": minutes(2.0)})
    monkeypatch.setattr(R, "_default_deps", lambda: deps_of(rd, tr))
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = R.main(["--dry-run", "--json", "--now", "2026-12-09T10:05", "--passes", "2"])
    assert rc == 0
    docs = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
    assert [d["target"] for d in docs] == ["10:00", "10:05"]
    assert [d["hops"] for d in docs] == [12, 1]                 # pass 1 = catch-up, pass 2 = steady state
    assert real.writes() == 0 and set(real.colls) <= {WC.COLL_TILES}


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


# ── shapes ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _finite(v) -> bool:
    if isinstance(v, dict):
        return all(_finite(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return all(_finite(x) for x in v)
    if isinstance(v, float):
        return math.isfinite(v)
    return True


def test_pass_doc_holds_every_key_and_no_non_finite_number():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    R.run_pass(et(10, 5), db=db, deps=deps_of(rd, FakeTR({"AAA": minutes(2.0)})))
    p = db[C.COLL_STATE].docs[C.PASS_DOC_ID]
    assert set(R.PASS_KEYS) <= set(p) and set(p) <= set(R.PASS_KEYS)
    assert set(p["faults"]) == set(R.FAULT_KEYS) and set(p["pm"]) == set(R.PM_KEYS)
    assert _finite(p) and p["session"] == SISO and p["target"] == "10:00"
    assert S.read_pass(db)["hops"] == 12


def test_served_never_returns_engine_state_and_the_ttl_index_is_on_at():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    R.run_pass(et(10, 5), db=db, deps=deps_of(rd, FakeTR({"AAA": minutes(2.0)})))
    got = S.served(db, SISO, ["AAA", "NOPE"])
    assert list(got) == ["AAA"]
    assert not ({"b", "carry", "bursts"} & set(got["AAA"]))
    assert {"read", "read_at", "cursor", "fails"} <= set(got["AAA"])
    ttl = [kw for spec, kw in db[C.COLL].indexes if spec == (("at", 1),)]
    assert ttl and ttl[0]["expireAfterSeconds"] == C.TTL_DAYS * 86400
    assert any(spec == (("session", 1),) for spec, _kw in db[C.COLL].indexes)


def test_NEGATIVE_served_and_load_raise_on_a_fault():
    class Down(FakeDB):
        def __getitem__(self, name):
            raise RuntimeError("mongo down")
    with pytest.raises(RuntimeError):
        S.served(Down(), SISO, ["AAA"])
    with pytest.raises(RuntimeError):
        S.load(Down(), SISO, ["AAA"])


def test_NEGATIVE_apply_hop_with_the_wrong_cursor_matches_nothing_and_writes_no_bucket():
    db = FakeDB()
    S.ensure(db, SISO, "AAA", datetime(2026, 12, 9, 15, tzinfo=timezone.utc))
    ok = S.apply_hop(db, SISO, "AAA", "04:30", "05:00", {"0430": {"n": 1}}, None, [], {"state": "ok"},
                     datetime(2026, 12, 9, 15, tzinfo=timezone.utc))
    d = tdoc(db, "AAA")
    assert ok is False and d["b"] == {} and d["cursor"] == "04:00" and "read" not in d


def test_ensure_never_resets_an_existing_doc():
    db = FakeDB()
    now = datetime(2026, 12, 9, 15, tzinfo=timezone.utc)
    S.ensure(db, SISO, "aaa", now)
    assert tdoc(db, "AAA")["cursor"] == "04:00" and tdoc(db, "AAA")["symbol"] == "AAA"
    db[C.COLL].docs[ST.key(SISO, "AAA")]["cursor"] = "09:00"
    S.ensure(db, SISO, "AAA", now)
    assert tdoc(db, "AAA")["cursor"] == "09:00"


def test_tile_states_order_is_the_board_order():
    assert tab.TILE_STATES[0] == "aplus"                        # the names order test leans on it


def test_NEGATIVE_an_empty_float_answer_is_a_read_fault_and_every_old_block_stays():
    """Review 2026-12-10: float_read.section is fail-soft ({} on a fault). {} for a non-empty list must never unset the
    blocks and write "no float on file" for every name."""
    db = FakeDB()
    rd = Readers(watch=["AAA", "BBB"], floats={})
    for s in ("AAA", "BBB"):
        db[C.COLL].docs[ST.key(SISO, s)] = {"_id": ST.key(SISO, s), "symbol": s, "session": SISO, "cursor": "10:00",
                                            "carry": None, "b": {}, "bursts": [], "fails": {"n": 0},
                                            "pm": {"pct": 40.0, "src": "pass"}}
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, FakeTR(), FakePM(pass_vols={"AAA": 1, "BBB": 1})))
    for s in ("AAA", "BBB"):
        d = tdoc(db, s)
        assert d["pm"] == {"pct": 40.0, "src": "pass"} and "pm_why" not in d
    assert out["pm"] == {"tagged": 0, "no_float": 0, "float_suspect": 0, "no_volume": 0}
