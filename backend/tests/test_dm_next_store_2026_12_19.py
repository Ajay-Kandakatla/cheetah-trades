"""⏭️ Next in line (2026-12-19, Ajay: "for 2 Yes") — chart_maps/dm_next_store.py, the sessions ledger.

The doc's day = the modal last-bar day of the RANKED names' cached frames (never a benchmark frame — the
16:30 scan does not refresh it); an open session is never recorded; a smaller universe never replaces a
session's doc; the count = recorded closes in a row from ONE find, walked on the house calendar, and the live
build adds nothing (no double count). Hermetic: an in-memory collection, frames built here, `now` injected.
Positive AND negative.
"""
from __future__ import annotations

import ast
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps import dm_next as DN
from chart_maps import dm_next_store as S
from sepa import dual_momentum as DM
from sepa import prices

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
FRI = "2026-12-18"
THU = "2026-12-17"
WED = "2026-12-16"
SAT_10 = datetime(2026, 12, 19, 10, 0, tzinfo=ET)
MON = "2026-12-21"
TUE_10 = datetime(2026, 12, 22, 10, 0, tzinfo=ET)


class FakeColl:
    def __init__(self):
        self.docs = {}
        self.finds = 0
        self.writes = 0

    @staticmethod
    def _match(doc, flt):
        for k, cond in flt.items():
            v = doc.get(k)
            if isinstance(cond, dict) and "$in" in cond:
                if v not in cond["$in"]:
                    return False
            elif v != cond:
                return False
        return True

    def find(self, flt, proj=None):
        self.finds += 1
        return [dict(d) for d in self.docs.values() if self._match(d, flt)]

    def find_one(self, flt, proj=None):
        for d in self.docs.values():
            if self._match(d, flt):
                return dict(d)
        return None

    def replace_one(self, flt, doc, upsert=False):
        self.writes += 1
        self.docs[flt["_id"]] = dict(doc)


class BrokenColl(FakeColl):
    def find(self, *a, **k):
        raise RuntimeError("mongo down")

    def find_one(self, *a, **k):
        raise RuntimeError("mongo down")

    def replace_one(self, *a, **k):
        raise RuntimeError("mongo down")


def _frame(last_day: str, *, n=40, tz_et=False):
    end = pd.Timestamp(last_day)
    days = pd.bdate_range(end=end, periods=n)
    if tz_et:
        idx = pd.DatetimeIndex(days).tz_localize(ET)
    else:
        idx = pd.DatetimeIndex(days) + pd.Timedelta(hours=2)          # Massive: naive 02:00 UTC
    return pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}, index=idx)


def _p(sym, rank):
    return {"symbol": sym, "name": sym, "rank": rank, "return_12m": 10.0}


def _res(n, *, universe=1830, error=None):
    picks = [_p(f"S{i:03d}", i) for i in range(1, n + 1)]
    r = {"rows": [dict(p) for p in picks] or [{"symbol": "X"}], "picks": picks,
         "universe_size": universe, "scan_generated_at": 1766100000}
    if error:
        r["error"] = error
    return r


def _doc(coll, day, syms, lo=80, hi=240, universe=1830):
    coll.docs[day] = {"_id": day, "session": day, "lo": lo, "hi": hi, "symbols": list(syms),
                      "n": len(syms), "universe_size": universe}


# ── session_of ───────────────────────────────────────────────────────────────────────────────────────
def test_session_of_modal_day():
    frames = {**{f"A{i}": _frame(FRI) for i in range(200)}, **{f"B{i}": _frame(THU) for i in range(40)}}
    assert S.session_of(list(frames), frames_fn=lambda syms: frames) == FRI


def test_session_of_benchmark_behind_is_never_read():
    seen = []
    names = [f"A{i}" for i in range(5)]
    world = {**{s: _frame(FRI) for s in names}, "SPY": _frame(THU), "QQQ": _frame(THU)}

    def spy(syms):
        seen.append(list(syms))
        return {s: world[s] for s in syms if s in world}

    assert S.session_of(names, frames_fn=spy) == FRI
    assert seen == [names] and "SPY" not in seen[0]


def test_session_of_tie_newest_and_stamp_styles():
    frames = {"A": _frame(FRI), "B": _frame(THU)}
    assert S.session_of(["A", "B"], frames_fn=lambda s: frames) == FRI
    assert S.session_of(["A"], frames_fn=lambda s: {"A": _frame(FRI, tz_et=True)}) == FRI
    assert S.session_of(["A"], frames_fn=lambda s: {"A": _frame(FRI)}) == FRI


def test_NEG_session_of_nothing():
    assert S.session_of(["A"], frames_fn=lambda s: {}) is None

    def boom(s):
        raise RuntimeError("x")

    assert S.session_of(["A"], frames_fn=boom) is None
    assert S.session_of(["A"], frames_fn=lambda s: {"A": _frame(FRI).iloc[0:0]}) is None
    assert S.session_of(["A"], frames_fn=lambda s: None) is None


# ── session_open / calendar ──────────────────────────────────────────────────────────────────────────
def test_session_open():
    assert S.session_open(FRI, now=datetime(2026, 12, 18, 11, 0, tzinfo=ET)) is True
    assert S.session_open(FRI, now=datetime(2026, 12, 18, 7, 0, tzinfo=ET)) is True
    assert S.session_open(FRI, now=datetime(2026, 12, 18, 16, 30, tzinfo=ET)) is False
    assert S.session_open(THU, now=datetime(2026, 12, 18, 10, 0, tzinfo=ET)) is False
    assert S.session_open(FRI, now=SAT_10) is False


def test_calendar_days():
    d = S.calendar_days(SAT_10)
    assert d[0] == FRI and d[1] == THU and len(d) == S.READ_SESSIONS + 1
    assert S.calendar_days(datetime(2026, 12, 17, 9, 0, tzinfo=ET))[0] == THU
    d = S.calendar_days(datetime(2026, 12, 28, 10, 0, tzinfo=ET))
    assert d[:3] == ["2026-12-28", "2026-12-24", "2026-12-23"]          # weekend + Christmas skipped
    assert len(S.calendar_days(SAT_10, n=5)) == 5


# ── record ───────────────────────────────────────────────────────────────────────────────────────────
def test_record_shape_and_last_wins():
    c = FakeColl()
    r = S.record(FRI, ["aaa", "BBB", "aaa"], lo=80, hi=240, universe_size=1830, scan_generated_at=1.0,
                 by="fast-scan", coll=c)
    assert r == {"written": True, "reason": None}
    d = c.docs[FRI]
    assert d["symbols"] == ["AAA", "BBB"] and d["n"] == 2 and d["universe_size"] == 1830
    assert (d["_id"], d["session"], d["lo"], d["hi"], d["by"]) == (FRI, FRI, 80, 240, "fast-scan")
    assert d["scan_generated_at"] == 1.0 and d["built_at"].endswith("+00:00")
    assert S.record(FRI, ["CCC"], lo=80, hi=240, universe_size=1830, coll=c)["written"] is True
    assert list(c.docs) == [FRI] and c.docs[FRI]["symbols"] == ["CCC"]


def test_NEG_record_refusals():
    c = FakeColl()
    for bad in ("", "2026-13-01", "12/18/2026", None, 20261218):
        assert S.record(bad, ["A"], lo=80, hi=240, universe_size=1, coll=c)["reason"] == "bad_session"
    assert S.record("2026-12-19", ["A"], lo=80, hi=240, universe_size=1,
                    coll=c)["reason"] == "not_a_market_day"
    assert S.record("2026-12-25", ["A"], lo=80, hi=240, universe_size=1,
                    coll=c)["reason"] == "not_a_market_day"
    assert c.docs == {}
    _doc(c, FRI, ["KEEP"], universe=1830)
    r = S.record(FRI, ["A", "B"], lo=80, hi=240, universe_size=2, coll=c)
    assert r == {"written": False, "reason": "smaller_universe"}
    assert c.docs[FRI]["symbols"] == ["KEEP"]
    assert S.record(FRI, ["A"], lo=80, hi=240, universe_size=None, coll=c)["reason"] == "smaller_universe"
    assert S.record(FRI, ["EQ"], lo=80, hi=240, universe_size=1830, coll=c)["written"] is True
    assert S.record(FRI, ["BIG"], lo=80, hi=240, universe_size=1900, coll=c)["written"] is True
    assert c.docs[FRI]["symbols"] == ["BIG"]
    assert S.record(FRI, ["A"], lo=80, hi=240, universe_size=1, coll=BrokenColl()) == \
        {"written": False, "reason": "write_failed"}


def test_NEG_record_store_unavailable(monkeypatch):
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    assert S.record(FRI, ["A"], lo=80, hi=240, universe_size=1)["reason"] == "store_unavailable"


# ── record_after_scan ────────────────────────────────────────────────────────────────────────────────
def _frames_for(syms, day=FRI):
    return {s: _frame(day) for s in syms}


def test_record_after_scan_records_the_band():
    c = FakeColl()
    calls, fcalls = [], []

    def compute(**kw):
        calls.append(kw)
        return _res(300)

    def frames(syms):
        fcalls.append(list(syms))
        return _frames_for(syms)

    out = S.record_after_scan("fast-scan", compute_fn=compute, frames_fn=frames, coll=c, now=SAT_10)
    assert calls == [{"top_n": 240}]
    assert len(fcalls) == 1 and fcalls[0] == [f"S{i:03d}" for i in range(1, 241)]
    assert out["session"] == FRI and out["n"] == 160 and out["written"] is True and out["reason"] is None
    assert out["universe_size"] == 1830 and isinstance(out["sec"], float)
    d = c.docs[FRI]
    assert d["symbols"] == [f"S{i:03d}" for i in range(81, 241)] and d["by"] == "fast-scan"
    assert (d["lo"], d["hi"]) == DN.band(80)


def test_NEG_record_after_scan(monkeypatch):
    calls = []

    def compute(**kw):
        calls.append(kw)
        return _res(300)

    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    assert S.record_after_scan("scan", compute_fn=compute, frames_fn=_frames_for) is None
    assert calls == []                                           # store down -> engine never called
    c = FakeColl()
    assert S.record_after_scan("scan", compute_fn=lambda **k: _res(0, error="no_scan"),
                               frames_fn=_frames_for, coll=c, now=SAT_10) is None
    out = S.record_after_scan("scan", compute_fn=lambda **k: _res(300), frames_fn=lambda s: {},
                              coll=c, now=SAT_10)
    assert out["reason"] == "no_session" and out["written"] is False
    out = S.record_after_scan("scan", compute_fn=lambda **k: _res(300), frames_fn=_frames_for, coll=c,
                              now=datetime(2026, 12, 18, 13, 0, tzinfo=ET))
    assert out["reason"] == "session_open" and out["written"] is False
    out = S.record_after_scan("scan", compute_fn=lambda **k: _res(300), frames_fn=_frames_for, coll=c,
                              now=SAT_10, write=False)
    assert out["reason"] == "dry_run" and out["session"] == FRI and out["n"] == 160
    assert c.docs == {} and c.writes == 0

    def boom(**k):
        raise RuntimeError("engine down")

    assert S.record_after_scan("scan", compute_fn=boom, frames_fn=_frames_for, coll=c) is None
    out = S.record_after_scan("scan", compute_fn=lambda **k: _res(80), frames_fn=_frames_for, coll=c,
                              now=SAT_10)
    assert out["written"] is True and out["n"] == 0 and c.docs[FRI]["symbols"] == []


# ── streaks ──────────────────────────────────────────────────────────────────────────────────────────
def _st(c, syms, now):
    return S.streaks(syms, lo=80, hi=240, coll=c, now=now)


def test_streaks_counts_from_friday_read_saturday():
    c = FakeColl()
    _doc(c, FRI, ["A", "B", "C"])
    _doc(c, THU, ["A", "C"])
    _doc(c, WED, ["A"])
    s = _st(c, ["A", "B", "C", "D"], SAT_10)
    assert s["available"] is True and s["reason"] is None
    assert s["sessions"] == {"A": 3, "B": 1, "C": 2, "D": 0}
    assert s["asof"] == FRI and s["since"] == WED and s["capped"] == []
    assert c.finds == 1


def test_streaks_a_hole_ends_the_run():
    c = FakeColl()
    _doc(c, FRI, ["A"])
    _doc(c, WED, ["A"])                                           # no Thursday doc
    s = _st(c, ["A"], SAT_10)
    assert s["sessions"] == {"A": 1} and s["since"] == FRI


def test_streaks_capped():
    c = FakeColl()
    for d in S.calendar_days(SAT_10):
        _doc(c, d, ["A", "B"])
    c.docs.pop(S.calendar_days(SAT_10)[10])
    _doc(c, S.calendar_days(SAT_10)[10], ["A"])
    s = _st(c, ["A", "B"], SAT_10)
    assert s["sessions"] == {"A": S.READ_SESSIONS, "B": 10} and s["capped"] == ["A"]


def test_streaks_anchor_by_time_of_day():
    c = FakeColl()
    _doc(c, FRI, ["A"])
    s = _st(c, ["A"], datetime(2026, 12, 21, 10, 0, tzinfo=ET))
    assert s["available"] is True and s["asof"] == FRI and s["sessions"] == {"A": 1}
    _doc(c, MON, ["A"])
    s = _st(c, ["A"], datetime(2026, 12, 21, 17, 0, tzinfo=ET))
    assert s["asof"] == MON and s["sessions"] == {"A": 2}


def test_streaks_no_double_count_across_the_write():
    c = FakeColl()
    _doc(c, THU, ["A", "B"])
    _doc(c, FRI, ["A", "B", "C"])
    now = datetime(2026, 12, 21, 17, 0, tzinfo=ET)
    before = _st(c, ["A", "B", "C", "D"], now)
    assert before["asof"] == FRI and before["sessions"] == {"A": 2, "B": 2, "C": 1, "D": 0}
    again = _st(c, ["A", "B", "C", "D"], now)
    assert again["sessions"] == before["sessions"]                # a re-read never adds
    S.record(MON, ["A", "C", "D"], lo=80, hi=240, universe_size=1830, coll=c)
    after = _st(c, ["A", "B", "C", "D"], now)
    assert after["asof"] == MON and after["sessions"] == {"A": 3, "B": 0, "C": 2, "D": 1}
    for k in before["sessions"]:
        assert after["sessions"][k] - before["sessions"][k] <= 1


def test_streaks_ignore_another_band():
    c = FakeColl()
    _doc(c, FRI, ["A"], lo=60, hi=180)
    s = _st(c, ["A"], SAT_10)
    assert s["available"] is False and s["reason"] == "no_record"


def test_NEG_streaks_unavailable(monkeypatch):
    c = FakeColl()
    s = _st(c, ["A"], SAT_10)
    assert s == {"available": False, "reason": "no_record", "sessions": {}, "capped": [], "asof": None,
                 "since": None}
    _doc(c, THU, ["A"])
    _doc(c, WED, ["A"])
    s = _st(c, ["A"], SAT_10)
    assert s["reason"] == "missed" and s["asof"] == THU and s["sessions"] == {}
    c2 = FakeColl()
    _doc(c2, FRI, ["A"])
    s = _st(c2, ["A"], TUE_10)                                   # no Monday doc
    assert s["reason"] == "missed" and s["asof"] == FRI
    assert _st(BrokenColl(), ["A"], SAT_10)["reason"] == "read_failed"
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    assert S.streaks(["A"], lo=80, hi=240, now=SAT_10)["reason"] == "store_unavailable"


# ── constants and guards ─────────────────────────────────────────────────────────────────────────────
def test_constants():
    assert S.READ_SESSIONS == DM.LOOKBACKS["return_12m"]
    words = set()
    t = datetime(2026, 12, 14, 0, 0, tzinfo=ET)
    for i in range(0, 7 * 24 * 4):
        words.add(prices.trade_session(t + timedelta(minutes=15 * i)))
    assert set(S.OPEN_SESSIONS) < words
    assert S.COLL == "dm_next_sessions"


def _code_files():
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND).as_posix()
        if rel.startswith((".venv/", "tests/")) or "/site-packages/" in rel:
            continue
        yield rel, p


def test_SOURCE_GUARD_who_writes():
    hits = {rel for rel, p in _code_files()
            if "record_after_scan(" in p.read_text(encoding="utf-8", errors="ignore")}
    assert hits == {"sepa/context_refresh.py", "chart_maps/dm_next_store.py"}
    src = (BACKEND / "chart_maps" / "dm_next_store.py").read_text(encoding="utf-8")
    assert src.count("record_after_scan(") == 2                  # the def + its own __main__
    assert "SPY" not in src and "_benchmark_return" not in src


BANNED_PARTS = ("push", "alerts", "alert", "alert_gates", "trading", "notify", "notifications")


@pytest.mark.parametrize("name", ["dm_next.py", "dm_next_store.py"])
def test_SOURCE_GUARD_no_push_or_alert_import(name):
    tree = ast.parse((BACKEND / "chart_maps" / name).read_text(encoding="utf-8"))
    mods = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            mods += [f"{base}.{a.name}" for a in node.names]
    assert mods
    for m in mods:
        assert not set(m.split(".")) & set(BANNED_PARTS), m
