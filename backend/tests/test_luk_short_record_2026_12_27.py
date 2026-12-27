"""🔬 The at-trigger recorder (short research spec §3.8): one insert per claim and rule set, never an edit, never a cost to
the pass. Every name and price here is invented."""
from __future__ import annotations

import ast
import copy
import json
from contextlib import nullcontext
from datetime import timedelta
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from catalysts.medical.reaction import prev_market_day
from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import run as GR
from chart_maps.luk import daily as DL
from chart_maps.luk import run as LR
from chart_maps.luk import store as LS
from chart_maps.luk.short_research import flags as SF
from chart_maps.luk.short_research import inputs as IN
from chart_maps.luk.short_research import params as SP
from chart_maps.luk.short_research import record as RC
from tests.test_gajjala_store import FakeColl
from tests.test_luk_run import at

DAY = "2026-12-22"                                                  # a Tuesday
PULL = "pullback_short"
OUT = {"ran": True, "session": DAY, "status": "ok"}


class Db(dict):
    def __missing__(self, name):
        self[name] = FakeColl()
        return self[name]


def daily(n=260, start=80.0, step=-0.1):
    """A slow, steady slide that ends the session before DAY."""
    days, d = [], prev_market_day(pd.Timestamp(DAY).date())
    for _ in range(n):
        days.append(d)
        d = prev_market_day(d)
    c = [start + step * i for i in range(n)]
    return pd.DataFrame({"open": [x + 0.05 for x in c], "high": [x + 0.6 for x in c], "low": [x - 0.6 for x in c],
                         "close": c, "volume": 5e6}, index=pd.DatetimeIndex(sorted(days)))


FRAME = daily()


def bar(t, px):
    return {"t": f"{DAY} {t}", "o": px, "h": px + 0.1, "l": px - 0.1, "c": px, "v": 10.0}


def alert(sym, when="10:01", **k):
    return dict({"_id": f"SHADOW:LUK:{DAY}|{sym}|{PULL}", "date": DAY, "symbol": sym, "setup": PULL, "state": "shadow",
                 "trigger": 54.0, "stop": 54.6, "at": at(when, day=DAY).isoformat()}, **k)


def read(sym, **k):
    r = {"state": "aplus", "trigger": 54.0, "stop": 54.6, "entry_bar_t": f"{DAY} 10:00",
         "facts": {"touch_bar_t": f"{DAY} 09:50"}, "criteria": [{"key": "rally", "ok": True, "value": "a", "need": "b"},
                                                               {"key": "trigger_break", "ok": True, "value": "c", "need": "d"}]}
    return dict({"_id": f"{DAY}|{sym}", "date": DAY, "symbol": sym, "facts": DL.facts_from_frame(FRAME),
                 "updated_at": at("10:01", day=DAY).replace(tzinfo=None), "setups": {PULL: r},
                 "tile": {"bars5": [bar(t, 54.2) for t in ("09:50", "09:55", "10:00", "10:05", "10:10")]}}, **k)


def world(*syms, **over):
    syms = syms or ("ZZTA",)
    db = Db(luk_short_alerts=FakeColl([alert(s) for s in syms]), luk_short_reads=FakeColl([read(s) for s in syms]))
    db.update(over)
    return db


@pytest.fixture(autouse=True)
def frames(monkeypatch):
    asked = []
    monkeypatch.setattr(IN, "daily_frame_or_raise", lambda s: asked.append(s) or (FRAME, 1797900000.0))
    monkeypatch.setattr(IN, "daily_frame", lambda s: pytest.fail("the recorder used the reader that hides a failed read"))
    return asked


class St:
    dry = False


def go(db, when="10:02", **k):
    return RC.after_pass(St(), OUT, at(when, day=DAY), db=db, **k)


def docs(db):
    return db[RC.COLL].docs


# ── what is stored ───────────────────────────────────────────────────────────────────────────────────────────────
def test_a_new_claim_gets_one_whole_doc():
    db = world()
    assert go(db) == {"claims": 1, "on_file": 0, "recorded": 1, "late": 0, "failed": 0, "over_budget": 0}
    (key, d), = docs(db).items()
    fp = SP.fingerprint("context")
    assert key == f"{DAY}|ZZTA|{PULL}|{fp}" and d["fingerprint"] == fp == d["context"]["fingerprint"]
    assert d["claim_id"] == f"{DAY}|ZZTA|{PULL}|aplus" and d["lag_sec"] == 60.0 and d["late"] is False
    assert d["context"]["frame_state"] == "ok" and d["context"]["verdict"] in ("qualified", "rejected", "unknown")
    assert set(d) == {"_id", "date", "symbol", "setup", "claim_id", "claim_at", "recorded_at", "lag_sec", "late",
                      "fingerprint", "context", "facts", "evidence", "price_cached_at", "sources"}
    json.dumps(d, allow_nan=False)
    from bson import BSON
    BSON.encode(d)


def test_the_evidence_stops_at_the_entry_candle():
    db = world()
    go(db)
    ev = next(iter(docs(db).values()))["evidence"]
    assert [b["t"][-5:] for b in ev["bars5"]] == ["09:50", "09:55", "10:00"]
    assert (ev["touch_bar_t"], ev["trigger"], ev["stop"], len(ev["criteria"])) == (f"{DAY} 09:50", 54.0, 54.6, 2)
    assert RC.evidence(None, [bar("09:50", 1.0)])["bars5"] == []        # NEGATIVE: no entry candle, no bars


def test_the_stored_context_is_what_a_run_reads_back():
    db = world()
    go(db)
    got = IN.recorded_contexts(IN.ReadOnlyDb(db), [pd.Timestamp(DAY).date()])
    assert list(got) == [f"{DAY}|ZZTA|{PULL}|aplus"]
    lv = got[f"{DAY}|ZZTA|{PULL}|aplus"]["context"]["levels"]
    assert lv["state"] == "ok" and isinstance(lv["levels"], list)


def test_NEGATIVE_a_second_call_leaves_the_first_doc_byte_equal():
    db = world()
    go(db)
    before = json.dumps(docs(db), sort_keys=True)
    db["luk_short_reads"].docs[f"{DAY}|ZZTA"]["facts"] = {"close": 1.0}
    assert go(db, "10:07")["recorded"] == 0
    assert json.dumps(docs(db), sort_keys=True) == before and db[RC.COLL].writes == 1


def test_NEGATIVE_a_race_never_edits_the_doc_that_got_there_first():
    coll = FakeColl([{"_id": "k", "x": 1}])
    assert RC._insert(coll, {"_id": "k", "x": 2}) is False and coll.docs["k"] == {"_id": "k", "x": 1}


def test_NEGATIVE_a_moved_number_under_the_same_version_writes_a_second_doc(monkeypatch):
    db = world()
    go(db)
    first = copy.deepcopy(docs(db))
    monkeypatch.setattr(SP, "ROOM_MIN_R", SP.ROOM_MIN_R + 1)
    assert go(db, "10:07")["recorded"] == 1
    assert len(docs(db)) == 2 and all(docs(db)[k] == v for k, v in first.items())
    assert {d["context"]["version"] for d in docs(db).values()} == {SP.CTX_VERSION}


@pytest.mark.parametrize("extra,late", [(0, False), (1, True)])
def test_late_is_the_house_entry_age(extra, late):
    db = world()
    now = at("10:01", GA.MAX_ENTRY_AGE_SEC + extra, day=DAY)
    got = RC.after_pass(St(), OUT, now, db=db)
    assert next(iter(docs(db).values()))["late"] is late and got["recorded"] == 1 and got["late"] == int(late)


def test_a_cron_run_reads_its_own_clock(monkeypatch):
    monkeypatch.setattr(GR, "_utc", lambda now=None: now or at("10:03", day=DAY))
    db = world()
    RC.after_pass(St(), OUT, None, db=db)
    assert next(iter(docs(db).values()))["lag_sec"] == 120.0


# ── what it may touch ────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_it_writes_no_collection_but_its_own():
    db = world("ZZTA", "ZZTB")
    before = {n: copy.deepcopy(c.docs) for n, c in db.items()}
    go(db)
    assert {n for n, c in db.items() if c.writes} == {RC.COLL}
    assert all(db[n].docs == v for n, v in before.items())
    assert RC.COLL not in LS.PHYSICAL


def test_NEGATIVE_the_only_write_call_in_the_file_is_one_insert_if_absent():
    tree = ast.parse(Path(RC.__file__).read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    writes = [c for c in calls if c.func.attr.startswith(("update_", "insert", "replace_", "delete_", "drop", "create_",
                                                           "bulk_", "find_one_and"))]
    assert [c.func.attr for c in writes] == ["update_one"]
    assert "$setOnInsert" in ast.dump(writes[0]) and "$set'" not in ast.dump(writes[0])


@pytest.mark.parametrize("out", [None, {}, {"ran": True}])
def test_NEGATIVE_no_session_means_nothing_is_read(out):
    class Boom(dict):
        def __getitem__(self, name):
            raise AssertionError("read")
    assert RC.after_pass(St(), out, None, db=Boom())["claims"] == 0


def test_NEGATIVE_a_dry_store_and_a_missing_mongo_store_nothing(monkeypatch):
    class Dry:
        dry = True
    db = world()
    assert RC.after_pass(Dry(), OUT, at("10:02", day=DAY), db=db)["claims"] == 0 and docs(db) == {}
    monkeypatch.setattr(RC, "_db", lambda: None)
    assert RC.after_pass(St(), OUT, at("10:02", day=DAY))["claims"] == 0


# ── the budget ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_over_budget_stops_and_the_rest_waits():
    db = world("ZZTA", "ZZTB", "ZZTC")
    ticks = iter([0.0, 0.0, SP.RECORD_BUDGET_SEC])
    got = go(db, clock=lambda: next(ticks))
    assert (got["recorded"], got["over_budget"]) == (1, 2)
    assert go(db, "10:07")["recorded"] == 2


def test_every_read_sits_under_a_deadline(monkeypatch):
    asked = []
    monkeypatch.setattr(RC, "_limit", lambda s: asked.append(s) or nullcontext())
    go(world())
    assert asked[0] == SP.RECORD_BUDGET_SEC and set(asked[1:]) == {SP.RECORD_MAX_TIME_MS / 1000}


def test_the_deadline_is_the_drivers_own():
    from pymongo import _csot
    with RC._limit(2.0):
        assert 0 < _csot.remaining() <= 2.0
    assert _csot.remaining() is None


def test_NEGATIVE_one_bad_name_costs_no_other(monkeypatch):
    real = RC.PL.judge

    def judge(ro, **k):
        if k["symbol"] == "ZZTA":
            raise OSError("down")
        return real(ro, **k)
    monkeypatch.setattr(RC.PL, "judge", judge)
    db = world("ZZTA", "ZZTB")
    got = go(db)
    assert (got["failed"], got["recorded"]) == (1, 1) and [d["symbol"] for d in docs(db).values()] == ["ZZTB"]


class PriceColl:
    """The price cache itself, under the real readers: names in `fail` time out."""

    def __init__(self, *fail):
        self.fail, self.asked = set(fail), []
        self.bars = [dict(date=d.to_pydatetime(), **{k: float(v) for k, v in r.items()}) for d, r in FRAME.iterrows()]

    def find_one(self, q, *a, **k):
        self.asked.append(q["symbol"])
        if q["symbol"] in self.fail:
            raise TimeoutError("operation exceeded time limit")
        return {"symbol": q["symbol"], "cached_at": 1797900000.0, "bars": self.bars}


@pytest.fixture
def cache(monkeypatch):
    from sepa import prices
    monkeypatch.undo()                                              # the real readers, over a collection of ours
    coll = PriceColl()
    monkeypatch.setattr(prices, "_mongo_coll", coll)
    monkeypatch.setattr(prices, "_mongo_disabled", False)
    return coll


SECTOR = {"companies": FakeColl([{"_id": "ZZTA", "symbol": "ZZTA", "industry": "Semiconductors", "sector": "Technology"}])}


@pytest.mark.parametrize("down", ["ZZTA", "QQQ", "SOXX"])
def test_NEGATIVE_a_failed_price_read_stores_nothing_and_the_next_pass_records_it(cache, down):
    healthy = world("ZZTA", **SECTOR)
    go(healthy, "10:07")
    db = world("ZZTA", **SECTOR)
    cache.fail = {down}
    got = go(db)
    assert (got["claims"], got["failed"], got["recorded"]) == (1, 1, 0) and docs(db) == {}
    cache.fail = set()
    got = go(db, "10:07")
    assert (got["failed"], got["recorded"], got["on_file"]) == (0, 1, 0) and docs(db) == docs(healthy)
    assert next(iter(docs(db).values()))["context"]["frame_state"] == "ok"


def test_NEGATIVE_a_failed_market_read_is_asked_again_for_the_next_name(cache):
    real, once = cache.find_one, ["QQQ"]

    def find_one(q, *a, **k):
        if q["symbol"] in once:
            once.remove(q["symbol"])
            raise TimeoutError("operation exceeded time limit")
        return real(q)
    cache.find_one = find_one
    db = world("ZZTA", "ZZTB")
    got = go(db)
    assert (got["failed"], got["recorded"]) == (1, 1)
    d, = docs(db).values()
    assert d["symbol"] == "ZZTB" and next(c for c in d["context"]["criteria"] if c["key"] == "rel_20")["ok"] is not None


def test_a_name_the_cache_does_not_hold_is_recorded_as_not_known(cache):
    cache.find_one = lambda q, *a, **k: None
    db = world("ZZTA")
    assert go(db)["recorded"] == 1
    d, = docs(db).values()
    assert d["context"]["frame_state"] == "no_frame" and d["context"]["verdict"] == "unknown" and d["price_cached_at"] is None


def test_NEGATIVE_the_judge_only_ever_gets_a_handle_that_refuses_writes(monkeypatch):
    seen, real = [], RC.PL.judge
    monkeypatch.setattr(RC.PL, "judge", lambda ro, **k: seen.append(ro) or real(ro, **k))
    go(world())
    assert [type(ro) for ro in seen] == [IN.ReadOnlyDb]
    with pytest.raises(PermissionError):
        seen[0][RC.COLL].update_one({}, {})


def test_plain_stores_only_plain_values():
    got = RC.plain({"a": np.float64("nan"), "b": np.int64(3), "c": Fraction(1, 2), "d": (pd.Timestamp(DAY).date(),),
                    "e": np.bool_(True), 5: None})
    assert got == {"a": None, "b": 3, "c": 0.5, "d": [DAY], "e": True, "5": None} and type(got["b"]) is int


# ── the hook ─────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def cron(monkeypatch):
    """main() around a stubbed pass, the switch on, the recorder a spy."""
    calls = []
    monkeypatch.setattr(SF, "RECORD_ON", True)
    monkeypatch.setattr(RC, "after_pass", lambda st, out, now: calls.append((out, now)))
    res = dict(OUT)
    monkeypatch.setattr(LR, "run_pass", lambda *a, **k: res)
    monkeypatch.setattr(LR, "run_on_demand", lambda *a, **k: res)
    monkeypatch.setattr(LR, "in_window", lambda now=None: True)
    monkeypatch.setattr(LR, "enabled", lambda: True)
    monkeypatch.setattr(LR, "fits", lambda *a: True)
    return calls, res


class Store(St):
    writes = ()

    def ensure_indexes(self):
        pass


@pytest.mark.parametrize("argv", [[], ["--child"]])
def test_the_hook_runs_once_after_a_cron_pass(cron, argv):
    calls, res = cron
    assert LR.main(argv, store=Store(), deps=object()) == 0
    assert calls == [(res, None)] and res == OUT


@pytest.mark.parametrize("argv", [["--dry-run"], ["--on-demand"], ["--on-demand", "--dry-run"], ["--symbols", "ZZTA"]])
def test_NEGATIVE_no_call_on_a_dry_on_demand_or_narrowed_run(cron, argv):
    LR.main(argv, store=Store(), deps=object())
    assert cron[0] == []


def test_NEGATIVE_no_call_when_the_pass_did_not_run_or_the_switch_is_not_true(cron, monkeypatch):
    calls, res = cron
    res["ran"] = False
    LR.main([], store=Store(), deps=object())
    res["ran"] = True
    for v in (False, 1, "yes", None):
        monkeypatch.setattr(SF, "RECORD_ON", v)
        LR.main([], store=Store(), deps=object())
    assert calls == []


@pytest.mark.parametrize("status,code", [("ok", 0), ("error", 1)])
def test_NEGATIVE_a_raising_recorder_changes_neither_output_nor_exit_code(cron, monkeypatch, capsys, status, code):
    res = cron[1]
    res["status"] = status

    def boom(*a):
        raise RuntimeError("down")
    monkeypatch.setattr(RC, "after_pass", boom)
    assert LR.main(["--json"], store=Store(), deps=object()) == code
    got = capsys.readouterr().out
    monkeypatch.setattr(LR, "_short_context_hook", lambda *a: None)
    assert LR.main(["--json"], store=Store(), deps=object()) == code
    assert capsys.readouterr().out == got and json.loads(got) == res


def test_NEGATIVE_mongo_down_with_the_real_recorder_costs_the_pass_nothing(cron, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(SF, "RECORD_ON", True)
    monkeypatch.setattr(RC, "_db", lambda: Db(luk_short_alerts=FakeColl(fail=True)))
    out = dict(OUT)
    LR._short_context_hook(St(), at("10:02", day=DAY), out, None)
    assert out == OUT


def test_a_claim_made_after_the_clock_is_not_seen():
    db = world()
    assert RC.after_pass(St(), OUT, at("10:01", day=DAY) - timedelta(seconds=1), db=db)["claims"] == 0
