"""🏆 Big winners — job + store tests (spec 3.4 / 3.5, WP-2, 2026-12-18).

No network, no Mongo, no real clock: every outside call of `sepa.big_winners_job.run` is a parameter and these tests
pass fakes (frame_fn, universe_fn, replay_fn, live_rows_fn, clock, db). The pure core `sepa.big_winners` is another
package's module (WP-1): when it is not importable yet, a minimal stand-in with the spec 3.2 semantics of the few
functions the job calls is installed for this test session only (it never replaces a real module). `build_payload`
is always replaced by a spy here; the one test that needs the real one skips on the stand-in.
"""
from __future__ import annotations

import json
import logging
import math
import sys
import types
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

ET = ZoneInfo("America/New_York")


# ---------------------------------------------------------------------------
# the WP-1 stand-in (installed only when the real module is missing)
# ---------------------------------------------------------------------------
def _stub_bw():
    m = types.ModuleType("sepa.big_winners")
    m.__stub__ = True
    m.REPLAY_VERSION = 1
    m.LISTS = ("s2", "dm")
    m.FRAME_PERIOD = "3y"
    m.UNIVERSE_MODE = "broad"
    m.FIRST_YEAR = 2026
    m.API_NONE = "No big-winners record is built yet."
    m.API_NO_YEAR = "No record for {year}."

    def _days(df):
        from sepa import prices
        return prices._day_index(df)

    def cut_dark_head(df):
        from sepa import prices
        if df is None or len(df) < 2:
            return df, None
        d = _days(df)
        c = df["close"].to_numpy(float)
        o = df["open"].to_numpy(float)
        for k in range(len(df) - 2, -1, -1):
            gap = (d[k + 1] - d[k]).days
            if gap <= prices.SPLICE_MAX_GAP_DAYS:
                continue
            ck, ok = c[k], o[k + 1]
            if not (math.isfinite(ck) and math.isfinite(ok) and ck > 0 and ok > 0):
                continue
            r = max(ok / ck, ck / ok)
            if r > prices.SPLICE_MAX_JUMP_RATIO:
                return df.iloc[k + 1:], {"last_old": d[k].date().isoformat(), "first_new": d[k + 1].date().isoformat(),
                                         "gap_days": int(gap), "ratio": round(float(r), 4), "old_bars": k + 1,
                                         "new_bars": len(df) - k - 1}
        return df, None

    def sessions_of(bench_df, year, through):
        t = through.isoformat() if hasattr(through, "isoformat") else str(through)
        return [x.strftime("%Y-%m-%d") for x in _days(bench_df) if x.year == year and x.strftime("%Y-%m-%d") <= t]

    def carry_session(bench_df, year):
        before = [x.strftime("%Y-%m-%d") for x in _days(bench_df) if x.year < year]
        return before[-1] if before else None

    def recorded_from(day_docs):
        docs = sorted(day_docs or [], key=lambda d: d["date"])
        if not docs or docs[-1].get("by") != "nightly":
            return None
        i = len(docs) - 1
        while i > 0 and docs[i - 1].get("by") == "nightly":
            i -= 1
        return docs[i]["date"]

    def scrub(o):
        if isinstance(o, dict):
            return {k: scrub(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [scrub(v) for v in o]
        if isinstance(o, float):
            return None if (o != o or math.isinf(o)) else o
        return o

    def winners_view(payload):
        out = dict(payload)
        rows = [r for r in payload.get("rows") or [] if r.get("winner")]
        out["rows"] = rows
        out["rows_scope"] = "winners"
        out["counts"] = {**(payload.get("counts") or {}), "rows": len(rows)}
        return out

    def _refuse(*a, **k):
        raise RuntimeError("stand-in: the real sepa.big_winners is not importable yet")

    m.cut_dark_head, m.sessions_of, m.carry_session = cut_dark_head, sessions_of, carry_session
    m.recorded_from, m.scrub, m.winners_view = recorded_from, scrub, winners_view
    m.replay = m.build_payload = _refuse
    return m


try:
    from sepa import big_winners as BW                         # the real WP-1 module
except ImportError:                                             # pragma: no cover — only before WP-1 lands
    import sepa
    BW = _stub_bw()
    sys.modules["sepa.big_winners"] = BW
    sepa.big_winners = BW

BW_IS_STUB = bool(getattr(BW, "__stub__", False))

from sepa import big_winners_job as JOB                         # noqa: E402
from sepa import big_winners_store as BWS                       # noqa: E402
from sepa import prices, symbols                                # noqa: E402


# ---------------------------------------------------------------------------
# fakes
# ---------------------------------------------------------------------------
def _match(doc, flt):
    return all(doc.get(k) == v for k, v in (flt or {}).items())


class FakeColl:
    def __init__(self, name, log):
        self.name, self.log, self.docs = name, log, {}

    def find(self, flt=None, proj=None):
        self.log.append(("find", self.name))
        out = []
        for d in self.docs.values():
            if _match(d, flt):
                out.append({k: v for k, v in d.items() if (not proj or k in proj or k == "_id")})
        return out

    def find_one(self, flt=None, proj=None):
        self.log.append(("find_one", self.name))
        for d in self.docs.values():
            if _match(d, flt):
                return json.loads(json.dumps(d))
        return None

    def replace_one(self, flt, doc, upsert=False):
        self.log.append(("replace_one", self.name))
        json.dumps(doc)                                         # a real store would refuse what JSON refuses
        self.docs[flt["_id"]] = json.loads(json.dumps(doc))


class FakeDB:
    def __init__(self):
        self.log, self.colls = [], {}

    def __getitem__(self, name):
        self.log.append(("getitem", name))
        return self.colls.setdefault(name, FakeColl(name, self.log))

    def methods(self):
        return [e for e in self.log if e[0] != "getitem"]

    def writes(self):
        return [e for e in self.log if e[0] == "replace_one"]


def et(y, m, d, hh=21, mm=40):
    return datetime(y, m, d, hh, mm, tzinfo=ET)


class Clock:
    """A mutable ET clock: `clock()` reads it, a fake flips it."""

    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


HOLIDAYS = {"2025-11-27", "2025-12-25", "2026-01-01"}


def bdays(start, end):
    return [d.strftime("%Y-%m-%d") for d in pd.bdate_range(start, end) if d.strftime("%Y-%m-%d") not in HOLIDAYS]


def bars(days, close=10.0, opens=None):
    idx = pd.DatetimeIndex(pd.to_datetime(list(days)))
    c = np.asarray(close, float) if np.ndim(close) else np.full(len(idx), float(close))
    o = c.copy() if opens is None else np.asarray(opens, float)
    return pd.DataFrame({"open": o, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6}, index=idx)


UNI = ["AAA", "BBB", "CCC"]


def world(end="2026-01-09", start="2025-10-01", extra=None, missing=(), stale=(), raise_for=()):
    """A frame_fn over UNI + benchmarks (through `end`) + every DELISTED name (ended 2025-10-10)."""
    live = bars(bdays(start, end))
    old = bars(bdays(start, "2025-10-10"))
    behind = bars(bdays(start, end)[:-1])
    extra = dict(extra or {})

    def fn(s):
        if s in raise_for:
            raise RuntimeError("https://api.example.invalid/v2/aggs?apiKey=SECRET123 boom")
        if s in missing:
            return None
        if s in extra:
            return extra[s]
        if s in stale:
            return behind
        if s in symbols.DELISTED:
            return old
        return live
    return fn


def doc(d, s2=("AAA",), dm=("BBB",), v=None, by=None):
    out = {"date": d, "s2": list(s2), "dm": list(dm), "row_syms": ["AAA", "BBB", "CCC"], "pool": 3, "rows": 3,
           "ranked": 3, "cand": 1, "spy_12m": 10.0, "v": BW.REPLAY_VERSION if v is None else v}
    if by:
        out = BWS.stamped(out, by=by, built_at=1.0)
    return out


class FakeReplay:
    def __init__(self, log=None, flip=None):
        self.calls, self.log, self.flip = [], log, flip

    def __call__(self, frames, sessions, *, procs=1, pool_n=None, stop=None):
        self.calls.append({"sessions": list(sessions), "procs": procs})
        out = []
        for d in sessions:
            if self.flip is not None:
                self.flip()
            if stop is not None and stop():
                return None
            out.append(doc(d))
        if self.log is not None:
            self.log.append(("replay_done", len(out)))
        return out


class BuildSpy:
    def __init__(self):
        self.calls = []

    def __call__(self, day_docs, frames, **kw):
        self.calls.append({"day_docs": day_docs, "frames": frames, **kw})
        return {"state": "ok", "year": kw["year"], "asof": kw["asof"], "built_at": kw["built_at"],
                "v": BW.REPLAY_VERSION, "base": {"any": {"members": 2, "x2": 1}},
                "counts": {"members": 2, "winners": 1, "rows": 2}, "rows_scope": "all",
                "rows": [{"symbol": "AAA", "winner": True}, {"symbol": "BBB", "winner": False}]}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    BWS._VIEWS.clear()
    BWS._LIVE_FROM.clear()
    yield
    BWS._VIEWS.clear()
    BWS._LIVE_FROM.clear()


@pytest.fixture
def spy(monkeypatch):
    s = BuildSpy()
    monkeypatch.setattr(BW, "build_payload", s)
    return s


def _raiser(*a, **k):
    raise AssertionError("must not be called")


def go(db, clock, *, fn=None, replay=None, **kw):
    kw.setdefault("universe_fn", lambda mode: list(UNI))
    kw.setdefault("splits_fn", lambda *a, **k: [])
    kw.setdefault("adjusted_fn", lambda *a, **k: (True, 1.0))
    kw.setdefault("live_rows_fn", lambda: None)
    return JOB.run(clock=clock, frame_fn=fn or world(), replay_fn=replay or FakeReplay(), db=db, **kw)


SESS = bdays("2026-01-02", "2026-01-09")             # 01-02, 01-05 .. 01-09
CARRY = "2025-12-31"


def _stored(db, year=2026):
    return BWS.load_sessions(year, db=db)


# ---------------------------------------------------------------------------
# the window [C12b]
# ---------------------------------------------------------------------------
def test_refused_at_10am_on_a_market_day_no_fetch_no_write(spy):
    db = FakeDB()
    out = go(db, Clock(et(2026, 1, 7, 10, 0)), fn=_raiser, replay=_raiser)
    assert out["state"] == "refused_rth" and out["at"] == "start"
    assert db.log == [] and spy.calls == []


def test_1604_refused_1605_runs(spy):
    db = FakeDB()
    assert go(db, Clock(et(2026, 1, 9, 16, 4)), fn=_raiser)["state"] == "refused_rth"
    assert db.log == []
    out = go(db, Clock(et(2026, 1, 9, 16, 5)))
    assert out["state"] == "written" and out["asof"] == "2026-01-09"


def test_saturday_11am_runs_asof_friday(spy):
    out = go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)))
    assert out["state"] == "written" and out["asof"] == "2026-01-09"


def test_weekday_holiday_11am_runs_asof_prior_session(spy):
    db = FakeDB()
    out = go(db, Clock(et(2026, 1, 1, 11, 0)), fn=world(end="2025-12-31"))
    assert out["state"] == "written" and out["asof"] == "2025-12-31" and out["year"] == 2025


def test_busy_window_and_last_closed_session_units():
    assert JOB.busy_window(et(2026, 1, 7, 9, 30)) is True
    assert JOB.busy_window(et(2026, 1, 7, 9, 29)) is False
    assert JOB.busy_window(et(2026, 1, 10, 11, 0)) is False             # Saturday
    assert JOB.busy_window(et(2026, 11, 26, 11, 0)) is False            # Thanksgiving
    assert JOB.last_closed_session(et(2026, 1, 9, 21, 40)) == date(2026, 1, 9)
    assert JOB.last_closed_session(et(2026, 1, 9, 8, 0)) == date(2026, 1, 8)
    assert JOB.last_closed_session(et(2026, 1, 5, 8, 0)) == date(2026, 1, 2)    # Monday morning -> Friday
    assert JOB.last_closed_session(et(2026, 11, 26, 11, 0)) == date(2026, 11, 25)


def test_clock_trips_during_fetch_writes_nothing(spy):
    clk = Clock(et(2026, 1, 7, 9, 25))
    base = world(end="2026-01-06")

    def fn(s):
        clk.t = et(2026, 1, 7, 9, 31)
        return base(s)
    db = FakeDB()
    out = go(db, clk, fn=fn, replay=_raiser)
    assert out["state"] == "refused_rth" and out["at"] == "fetch"
    assert db.log == [] and spy.calls == []


def test_clock_trips_during_replay_writes_nothing(spy):
    clk = Clock(et(2026, 1, 7, 9, 0))
    db = FakeDB()

    def flip():
        clk.t = et(2026, 1, 7, 9, 31)
    out = go(db, clk, fn=world(end="2026-01-06"), replay=FakeReplay(flip=flip))
    assert out["state"] == "refused_rth" and out["at"] == "replay"
    assert db.writes() == [] and spy.calls == []


def test_clock_trips_during_forked_replay_writes_nothing(spy):
    clk = Clock(et(2026, 1, 7, 9, 0))
    db = FakeDB()

    def flip():
        clk.t = et(2026, 1, 7, 9, 31)
    out = go(db, clk, fn=world(end="2026-01-06"), replay=FakeReplay(flip=flip), rebuild=True, procs=2)
    assert out["state"] == "refused_rth" and out["at"] == "replay"
    assert db.log == []


def test_clock_trips_before_the_write_writes_nothing(spy):
    clk = Clock(et(2026, 1, 7, 9, 0))
    db = FakeDB()
    rep = FakeReplay()
    inner = rep.__call__

    def replay(frames, sessions, **kw):
        out = inner(frames, sessions, **kw)
        clk.t = et(2026, 1, 7, 9, 31)
        return out
    out = go(db, clk, fn=world(end="2026-01-06"), replay=replay)
    assert out["state"] == "refused_rth" and out["at"] == "write"
    assert db.writes() == [] and spy.calls == []


# ---------------------------------------------------------------------------
# fetch [C1] + health [C6]
# ---------------------------------------------------------------------------
def test_fetch_frames_default_reads_fresh_closed_frames(monkeypatch):
    seen = []

    def fake(symbol, *, now=None, period="1y", use_cache=True):
        seen.append({"symbol": symbol, "now": now, "period": period, "use_cache": use_cache})
        return bars(bdays("2026-01-02", "2026-01-09"))
    monkeypatch.setattr(prices, "closed_daily_frame", fake)
    frames, cuts = JOB.fetch_frames(["AAA", "BBB"], asof=date(2026, 1, 9), workers=2)
    assert set(frames) == {"AAA", "BBB"} and cuts == {}
    assert len(seen) == 2
    for c in seen:
        assert pd.Timestamp(c["now"]) == pd.Timestamp("2026-01-10")
        assert c["period"] == BW.FRAME_PERIOD and c["use_cache"] is False


def _holed():
    old = bdays("2023-12-01", "2024-07-12")[-140:]
    new = bdays("2025-03-01", "2026-01-09")[-190:]
    return bars(old + new, close=[2.0] * 140 + [24.0] * 190, opens=[2.0] * 140 + [24.0] * 190)


def test_fetch_frames_cuts_another_companys_head():
    df = _holed()
    frames, cuts = JOB.fetch_frames(["JAN", "AAA"], asof=date(2026, 1, 9), frame_fn=world(extra={"JAN": df}))
    assert len(frames["JAN"]) == 190
    assert list(frames["JAN"].index) == list(df.index[140:])
    hole = (df.index[140] - df.index[139]).days
    assert set(cuts) == {"JAN"} and cuts["JAN"]["gap_days"] == hole > prices.SPLICE_MAX_GAP_DAYS
    assert cuts["JAN"]["ratio"] > 10
    assert frames["AAA"] is not None and "AAA" not in cuts


def test_run_reports_the_cut_and_passes_cut_n(spy):
    out = go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)), fn=world(extra={"JAN": _holed()}),
             universe_fn=lambda m: UNI + ["JAN"])
    assert out["cut"] == {"n": 1, "names": ["JAN"]}
    assert spy.calls[0]["cut_n"] == 1
    assert len(spy.calls[0]["frames"]["JAN"]) == 190


def test_fetch_frames_stop_returns_none():
    assert JOB.fetch_frames(["AAA", "BBB"], asof=date(2026, 1, 9), frame_fn=world(), stop=lambda: True) is None


def test_fetch_frames_a_raising_or_empty_fetch_is_absent():
    fn = world(missing=("BBB",), raise_for=("CCC",), extra={"DDD": bars([])})
    frames, _ = JOB.fetch_frames(["AAA", "BBB", "CCC", "DDD"], asof=date(2026, 1, 9), frame_fn=fn)
    assert set(frames) == {"AAA"}


@pytest.mark.parametrize("kw, why", [
    ({"fn": world(missing=("SPY",))}, "no_benchmark"),
    ({"fn": world(end="2026-01-08")}, "benchmark_not_asof"),
    ({"universe_fn": lambda m: UNI + [f"M{i}" for i in range(20)], "fn": world(missing=tuple(f"M{i}" for i in range(20)))},
     "thin"),
])
def test_fetch_health_refusals_write_nothing(spy, kw, why):
    db = FakeDB()
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), replay=_raiser, **kw)
    assert out["state"] == "fetch_failed" and out["why"] == why and out["health"]["ok"] is False
    assert db.log == [] and spy.calls == []


def test_fetch_health_not_fresh_refuses(spy):
    names = [f"N{i}" for i in range(100)]
    db = FakeDB()
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), universe_fn=lambda m: names,
             fn=world(stale=tuple(names[:40])), replay=_raiser)
    assert out["state"] == "fetch_failed" and out["why"] == "not_fresh"
    assert out["health"]["fresh_frac"] < JOB.FETCH_MIN_OK_FRAC
    assert db.log == []


def test_fetch_health_positive_ended_names_are_not_stale_fetches():
    asof = date(2026, 1, 9)
    live = bars(bdays("2025-12-01", "2026-01-09"))
    ended = bars(bdays("2025-10-01", "2025-11-14"))
    names = [f"N{i}" for i in range(3804)] + ["SPY"] + [f"D{i}" for i in range(56)]
    frames = {s: live for s in names[:-56]}
    frames.update({f"D{i}": ended for i in range(56)})
    del frames["N7"]                                            # 1 of 3,804 missing
    h = JOB.fetch_health(frames, names, asof=asof)
    assert h["ok"] is True and h["why"] is None
    assert h["alive"] == 3804 and h["fresh"] == 3804           # the 56 ended names are not alive
    assert h["got_frac"] > 0.999


def test_fetch_health_threshold_is_the_named_floor():
    asof = date(2026, 1, 9)
    live = bars(bdays("2025-12-01", "2026-01-09"))
    behind = bars(bdays("2025-12-01", "2026-01-08"))
    names = ["SPY"] + [f"N{i}" for i in range(99)]
    frames = {s: live for s in names}
    for i in range(10):                                         # 90 of 100 fresh -> exactly the floor -> passes
        frames[f"N{i}"] = behind
    assert JOB.fetch_health(frames, names, asof=asof)["ok"] is True
    frames["N10"] = behind                                      # 89 of 100 -> under
    assert JOB.fetch_health(frames, names, asof=asof)["why"] == "not_fresh"


def test_fetch_health_no_alive_names_refuses():
    asof = date(2026, 1, 9)
    spy_only = bars(["2026-01-09"])
    h = JOB.fetch_health({"SPY": spy_only}, ["SPY"], asof=asof)
    assert h["ok"] is False and h["why"] == "not_fresh"


# ---------------------------------------------------------------------------
# stamps [C5]
# ---------------------------------------------------------------------------
def test_stamp_unit():
    a = date(2026, 1, 9)
    assert JOB.stamp("2026-01-09", asof=a, run_date=a, mode="nightly") == "nightly"
    assert JOB.stamp("2026-01-08", asof=a, run_date=a, mode="nightly") == "rebuild"
    assert JOB.stamp("2026-01-09", asof=a, run_date=date(2026, 1, 10), mode="nightly") == "rebuild"
    assert JOB.stamp("2026-01-09", asof=a, run_date=a, mode="rebuild") == "rebuild"


def test_stamps_a_nightly_with_nothing_stored(spy):
    db = FakeDB()
    rep = FakeReplay()
    out = go(db, Clock(et(2026, 1, 9, 21, 40)), replay=rep)
    assert out["state"] == "written" and out["mode"] == "nightly"
    assert rep.calls == [{"sessions": [CARRY] + SESS, "procs": 1}]
    docs = _stored(db)
    assert [d["date"] for d in docs] == SESS
    assert {d["date"]: d["by"] for d in docs if d["by"] == "nightly"} == {"2026-01-09": "nightly"}
    assert BWS.load_session(CARRY, db=db)["by"] == "rebuild"
    assert BW.recorded_from(docs) == "2026-01-09"


def _seed(db, bys, *, carry=True, v=None):
    for d in SESS:
        if d in bys or bys.get("*"):
            b = bys.get(d, bys.get("*"))
            vv = (v or {}).get(d)
            BWS.save_session(doc(d, v=vv), by=b, db=db)
    if carry:
        BWS.save_session(doc(CARRY), by="rebuild", db=db)
    db.log.clear()


def test_stamps_b_from_skips_nightly_and_force_replaces(spy):
    db = FakeDB()
    _seed(db, {"*": "rebuild", "2026-01-07": "nightly", "2026-01-08": "nightly", "2026-01-09": "nightly"})
    assert BW.recorded_from(_stored(db)) == "2026-01-07"
    rep = FakeReplay()
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), replay=rep, since="2026-01-06")
    assert out["mode"] == "rebuild" and out["skipped_nightly"] == 3 and out["recordings_replaced"] == 0
    assert rep.calls == [{"sessions": ["2026-01-06"], "procs": 1}]
    by = {d["date"]: d["by"] for d in _stored(db)}
    assert by["2026-01-06"] == "rebuild" and by["2026-01-07"] == by["2026-01-08"] == by["2026-01-09"] == "nightly"
    assert BW.recorded_from(_stored(db)) == "2026-01-07"

    rep2 = FakeReplay()
    out2 = go(db, Clock(et(2026, 1, 10, 11, 0)), replay=rep2, since="2026-01-06", force=True)
    assert rep2.calls[0]["sessions"] == ["2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
    assert out2["skipped_nightly"] == 0 and out2["recordings_replaced"] == 3
    assert all(d["by"] == "rebuild" for d in _stored(db))
    assert BW.recorded_from(_stored(db)) is None


def test_stamps_c_a_caught_up_night_is_a_rebuild(spy):
    db = FakeDB()
    out = go(db, Clock(et(2026, 1, 10, 0, 30)))
    assert out["asof"] == "2026-01-09" and out["mode"] == "nightly"
    assert all(d["by"] == "rebuild" for d in _stored(db))
    assert BW.recorded_from(_stored(db)) is None


def test_stamps_d_rebuild_keeps_current_nightly_replays_old_v(spy):
    db = FakeDB()
    _seed(db, {"*": "rebuild", "2026-01-07": "nightly", "2026-01-05": "nightly"}, v={"2026-01-05": 0})
    rep = FakeReplay()
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), replay=rep, rebuild=True)
    assert out["mode"] == "rebuild"
    assert rep.calls[0]["sessions"] == [CARRY] + [d for d in SESS if d != "2026-01-07"]
    assert out["skipped_nightly"] == 1 and out["recordings_replaced"] == 1
    by = {d["date"]: (d["by"], d["v"]) for d in _stored(db)}
    assert by["2026-01-07"] == ("nightly", BW.REPLAY_VERSION)
    assert by["2026-01-05"] == ("rebuild", BW.REPLAY_VERSION)


# ---------------------------------------------------------------------------
# increment, carry [C4], bad --from
# ---------------------------------------------------------------------------
def test_increment_replays_only_the_missing_session(spy):
    db = FakeDB()
    _seed(db, {d: "rebuild" for d in SESS[:-1]})
    rep = FakeReplay()
    out = go(db, Clock(et(2026, 1, 9, 21, 40)), replay=rep, procs=4)
    assert rep.calls == [{"sessions": ["2026-01-09"], "procs": 1}]
    assert out["replayed"] == 1 and out["sessions"] == len(SESS)
    assert [d["date"] for d in spy.calls[0]["day_docs"]] == SESS
    assert spy.calls[0]["carry_doc"]["date"] == CARRY


def test_missing_carry_doc_is_replayed_once_and_saved_under_its_date(spy):
    db = FakeDB()
    _seed(db, {"*": "rebuild"}, carry=False)
    rep = FakeReplay()
    out = go(db, Clock(et(2026, 1, 9, 21, 40)), replay=rep)
    assert rep.calls == [{"sessions": [CARRY], "procs": 1}]
    assert out["carry_session"] == CARRY
    c = BWS.load_session(CARRY, db=db)
    assert c["_id"] == CARRY and c["year"] == 2025 and c["by"] == "rebuild"
    assert CARRY not in [d["date"] for d in _stored(db)]
    assert spy.calls[0]["carry_doc"]["date"] == CARRY
    assert CARRY not in [d["date"] for d in spy.calls[0]["day_docs"]]


@pytest.mark.parametrize("since", ["2026-01-12", "not-a-date"])
def test_from_in_the_future_or_garbled_is_bad_from(spy, since):
    db = FakeDB()
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), fn=_raiser, replay=_raiser, since=since)
    assert out["state"] == "bad_from"
    assert db.log == [] and spy.calls == []


# ---------------------------------------------------------------------------
# order of calls [C12a]
# ---------------------------------------------------------------------------
def test_rebuild_forks_before_any_store_read(spy):
    db = FakeDB()
    _seed(db, {"*": "rebuild"})
    rep = FakeReplay(log=db.log)
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), replay=rep, rebuild=True, procs=2)
    assert out["state"] == "written"
    assert db.log[0] == ("replay_done", len(SESS) + 1)
    assert rep.calls == [{"sessions": [CARRY] + SESS, "procs": 2}]


@pytest.mark.parametrize("kw", [{}, {"since": "2026-01-08"}])
def test_nightly_and_from_never_fork(spy, kw):
    db = FakeDB()
    _seed(db, {d: "rebuild" for d in SESS[:-1]})
    rep = FakeReplay(log=db.log)
    go(db, Clock(et(2026, 1, 10, 11, 0)), replay=rep, procs=4, **kw)
    assert rep.calls and all(c["procs"] == 1 for c in rep.calls)
    first = db.log.index(("replay_done", len(rep.calls[0]["sessions"])))
    assert any(e[0] in ("find", "find_one") for e in db.log[:first])    # in-process: after the store read


# ---------------------------------------------------------------------------
# the second fetch, prior, live rows, dry, logs
# ---------------------------------------------------------------------------
def test_a_name_only_in_stored_docs_is_fetched_in_the_second_fetch(spy):
    db = FakeDB()
    BWS.save_session(doc("2026-01-02", s2=("AAA", "GONE")), by="rebuild", db=db)
    gone = bars(bdays("2025-10-01", "2026-01-05"))
    asked = []
    base = world(extra={"GONE": gone})

    def fn(s):
        asked.append(s)
        return base(s)
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), fn=fn)
    assert out["state"] == "written"
    assert asked.count("GONE") == 1
    assert spy.calls[0]["frames"]["GONE"] is gone


def test_the_second_fetch_failing_does_not_fail_the_run(spy):
    db = FakeDB()
    BWS.save_session(doc("2026-01-02", s2=("AAA", "GONE")), by="rebuild", db=db)
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), fn=world(raise_for=("GONE",)))
    assert out["state"] == "written"
    assert "GONE" not in spy.calls[0]["frames"]


def test_prior_payload_reaches_build_payload(spy):
    db = FakeDB()
    prior = {"year": 2026, "v": BW.REPLAY_VERSION, "asof": "2026-01-08", "built_at": 5,
             "counts": {"winners": 0}, "rows": [{"symbol": "AAA", "state": "ok"}]}
    assert BWS.save_built(2026, prior, db=db)
    go(db, Clock(et(2026, 1, 10, 11, 0)))
    assert spy.calls[0]["prior"] == prior


def _scan_at(y, m, d, hh, mm, n):
    return {"generated_at": int(datetime(y, m, d, hh, mm, tzinfo=ET).timestamp()), "all_results": [{}] * n}


def test_live_rows_n_only_when_the_scan_is_of_asof(spy):
    go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)), live_rows_fn=lambda: _scan_at(2026, 1, 9, 16, 40, 1830))
    go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)), live_rows_fn=lambda: _scan_at(2026, 1, 8, 16, 40, 1700))
    go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)), live_rows_fn=lambda: None)
    go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)), live_rows_fn=_raiser)
    assert [c["live_rows_n"] for c in spy.calls] == [1830, None, None, None]


def test_build_payload_gets_the_house_inputs(spy):
    go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)))
    kw = spy.calls[0]
    from sepa.etf_universe import ETF_UNIVERSE
    assert kw["year"] == 2026 and kw["asof"] == "2026-01-09"
    assert kw["etfs"] == set(ETF_UNIVERSE) and kw["delisted_n"] == len(symbols.DELISTED)
    assert callable(kw["splits_fn"]) and callable(kw["adjusted_fn"])


def test_dry_writes_nothing_and_still_reports(spy):
    db = FakeDB()
    out = go(db, Clock(et(2026, 1, 10, 11, 0)), dry=True, show=("aaa", "ZZZ"),
             fn=world(extra={"JAN": _holed()}), universe_fn=lambda m: UNI + ["JAN"])
    assert out["state"] == "dry" and db.writes() == []
    for k in ("base", "show", "health", "cut", "drift", "timings", "peak_rss_mb"):
        assert k in out
    assert out["show"] == {"AAA": {"symbol": "AAA", "winner": True}, "ZZZ": None}
    assert out["health"]["got_frac"] == 1.0 and out["health"]["fresh_frac"] == 1.0
    assert set(out["timings"]) == {"fetch", "replay", "build", "splits", "total"}
    assert set(out["peak_rss_mb"]) == {"self", "children"} and out["peak_rss_mb"]["self"] > 0
    assert set(out["drift"]) == {"pool", "rows", "pool_prev", "rows_prev"} and out["drift"]["rows"] == 3


def test_writes_touch_only_the_two_collections(spy):
    db = FakeDB()
    go(db, Clock(et(2026, 1, 10, 11, 0)))
    assert {e[1] for e in db.writes()} == {BWS.COLL_SESSIONS, BWS.COLL_BUILT}
    built = db.colls[BWS.COLL_BUILT].docs[2026]
    assert built["winners"] == 1 and built["payload"]["counts"]["winners"] == 1


def test_job_source_names_no_shared_collection():
    import inspect
    src = inspect.getsource(JOB) + inspect.getsource(BWS)
    for name in ("price_cache", "candidate_snapshots", "chart_maps_membership", "save_latest", "write_scan"):
        assert name not in src.replace("`price_cache`", "").replace("`candidate_snapshots`", "").replace(
            "`chart_maps_membership`", "")


def test_store_down_writes_nothing(spy, monkeypatch):
    monkeypatch.setattr(BWS, "_db", lambda db=None: None)
    out = JOB.run(clock=Clock(et(2026, 1, 10, 11, 0)), frame_fn=world(), replay_fn=FakeReplay(),
                  universe_fn=lambda m: list(UNI), splits_fn=lambda *a: [], adjusted_fn=lambda *a: (True, 1.0),
                  live_rows_fn=lambda: None)
    assert out["state"] == "store_down" and spy.calls == []


def test_logs_carry_no_url_key_or_exception_text(spy, caplog):
    caplog.set_level(logging.DEBUG)
    go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)), fn=world(raise_for=("CCC",)))
    text = caplog.text
    assert "apiKey" not in text and "SECRET123" not in text and "http" not in text


def test_main_unexpected_exception_exits_1_with_type_name_only(monkeypatch, caplog):
    def boom(**kw):
        raise RuntimeError("https://api.example.invalid/?apiKey=SECRET123")
    monkeypatch.setattr(JOB, "run", boom)
    caplog.set_level(logging.DEBUG)
    assert JOB.main(["--dry"]) == 1
    assert "RuntimeError" in caplog.text and "SECRET123" not in caplog.text and "http" not in caplog.text


def test_main_parses_flags_and_prints_show(monkeypatch, capsys):
    seen = {}

    def fake(**kw):
        seen.update(kw)
        return {"state": "dry", "show": {"MRNA": {"symbol": "MRNA", "x": float("nan")}}}
    monkeypatch.setattr(JOB, "run", fake)
    assert JOB.main(["--rebuild", "--procs", "2", "--dry", "--from", "2026-01-05", "--force", "--year", "2026",
                     "--workers", "4", "--show", "MRNA", "MU"]) == 0
    assert seen == {"year": 2026, "rebuild": True, "since": "2026-01-05", "force": True, "procs": 2, "workers": 4,
                    "dry": True, "show": ("MRNA", "MU")}
    printed = json.loads(capsys.readouterr().out)
    assert printed == {"MRNA": {"symbol": "MRNA", "x": None}}


def test_refusal_states_exit_0(monkeypatch):
    for st in ("refused_rth", "fetch_failed", "bad_from", "written", "dry"):
        monkeypatch.setattr(JOB, "run", lambda st=st, **kw: {"state": st})
        assert JOB.main([]) == 0


@pytest.mark.skipif(BW_IS_STUB, reason="needs the real sepa.big_winners.build_payload (WP-1)")
def test_a_splits_fn_that_always_raises_does_not_fail_the_run():
    days = bdays("2025-10-01", "2026-01-09")
    jump = bars(days, close=[10.0] * (len(days) - 3) + [20.0, 21.0, 22.0])

    def boom(*a, **k):
        raise RuntimeError("provider down")
    db = FakeDB()
    out = JOB.run(clock=Clock(et(2026, 1, 10, 11, 0)), frame_fn=world(extra={"AAA": jump}), replay_fn=FakeReplay(),
                  universe_fn=lambda m: list(UNI), splits_fn=boom, adjusted_fn=boom, live_rows_fn=lambda: None,
                  db=db)
    assert out["state"] == "written"
    payload = BWS.load_built(2026, db=db)
    aaa = next(r for r in payload["rows"] if r["symbol"] == "AAA")
    assert aaa["split_check"] == "unchecked"


# ---------------------------------------------------------------------------
# store units
# ---------------------------------------------------------------------------
def test_stamped_is_a_copy_with_id_year_by():
    d = doc("2025-12-31")
    d["pool"] = np.int64(7)
    s = BWS.stamped(d, by="nightly", built_at=3.0)
    assert s["_id"] == "2025-12-31" and s["year"] == 2025 and s["by"] == "nightly" and s["built_at"] == 3.0
    assert type(s["pool"]) is int and "_id" not in d
    with pytest.raises(ValueError):
        BWS.stamped(d, by="live")


def test_store_reads_survive_mongo_down(monkeypatch):
    monkeypatch.setattr(BWS, "_db", lambda db=None: None)
    assert BWS.load_sessions(2026) == [] and BWS.load_session("2026-01-02") is None
    assert BWS.load_built(2026) is None and BWS.save_built(2026, {"counts": {"winners": 1}}) is False
    assert BWS.save_session(doc("2026-01-02"), by="rebuild") is False
    assert BWS.years() == [] and BWS.landing_year() is None


def test_save_failure_is_reported_not_raised(spy):
    class Boom(FakeDB):
        def __getitem__(self, name):
            c = super().__getitem__(name)

            def refuse(*a, **k):
                raise RuntimeError("write refused")
            c.replace_one = refuse
            return c
    out = go(Boom(), Clock(et(2026, 1, 10, 11, 0)))
    assert out["state"] == "write_failed" and out["saved"] == {"sessions": 0, "built": False}


# --------------------------------------------------------------------------
# key_levels import guard (refix 2026-12-18): the job is WIDENED in
# tests/test_key_levels.py ALLOWED for the 16:05 clock + prev_market_day ONLY
# --------------------------------------------------------------------------
def test_job_reads_only_the_clock_and_prev_market_day_from_key_levels_lazily():
    import re
    from pathlib import Path
    src = Path(JOB.__file__).read_text(encoding="utf-8")
    assert not re.search(r"^(from|import)\s[^\n]*key_levels", src, re.M)
    names = set()
    for m in re.finditer(r"^\s+from supply_demand\.key_levels import ([^\n]+)$", src, re.M):
        names |= {n.strip() for n in m.group(1).split(",")}
    assert names == {"CLOSE_CONFIRM_AT", "prev_market_day"}
    assert not re.search(r"from supply_demand import key_levels|import supply_demand\.key_levels", src)


def test_job_is_in_the_key_levels_import_allow_list():
    from pathlib import Path
    guard = (Path(__file__).parent / "test_key_levels.py").read_text(encoding="utf-8")
    assert '"sepa/big_winners_job.py"' in guard
    assert '"sepa/big_winners.py"' not in guard and '"sepa/big_winners_store.py"' not in guard


# ---------------------------------------------------------------------------
# refix 2026-12-18: frames keyed by symbols.resolve(), the key the rows use
# ---------------------------------------------------------------------------
@pytest.fixture
def renamed(monkeypatch):
    monkeypatch.setitem(symbols.RENAMES, "OLDX", ("NEWX", "2026-01-05", "test rename"))
    assert symbols.resolve("OLDX") == "NEWX"
    return "OLDX", "NEWX"


def test_fetch_frames_keys_a_renamed_name_by_its_new_symbol(renamed):
    old, new = renamed
    frames, cuts = JOB.fetch_frames([old, "AAA"], asof=date(2026, 1, 9), frame_fn=world())
    assert set(frames) == {new, "AAA"} and old not in frames and cuts == {}


def test_fetch_frames_keys_a_renamed_names_cut_by_its_new_symbol(renamed):
    old, new = renamed
    frames, cuts = JOB.fetch_frames([old], asof=date(2026, 1, 9), frame_fn=world(extra={old: _holed()}))
    assert set(frames) == {new} and set(cuts) == {new} and len(frames[new]) == 190


@pytest.mark.parametrize("order", [("OLDX", "NEWX"), ("NEWX", "OLDX")])
@pytest.mark.parametrize("workers", [1, 4])
def test_fetch_frames_old_and_new_both_back_the_new_symbols_own_frame_wins(renamed, order, workers):
    old, new = renamed
    mine = bars(bdays("2025-10-01", "2026-01-09"), close=33.0)
    fn = world(extra={old: _holed(), new: mine})
    frames, cuts = JOB.fetch_frames(list(order), asof=date(2026, 1, 9), frame_fn=fn, workers=workers)
    assert set(frames) == {new} and frames[new] is mine
    assert cuts == {}                                    # OLDX's cut never sticks to NEWX's own frame


def test_fetch_frames_unrenamed_names_keep_their_key_negative(renamed):
    frames, cuts = JOB.fetch_frames(["AAA", "BBB"], asof=date(2026, 1, 9), frame_fn=world(extra={"BBB": _holed()}))
    assert set(frames) == {"AAA", "BBB"} and set(cuts) == {"BBB"}
    assert "NEWX" not in frames and "OLDX" not in frames


def test_fetch_frames_renamed_name_that_failed_is_absent_under_both_keys_negative(renamed):
    old, new = renamed
    frames, _ = JOB.fetch_frames([old, "AAA"], asof=date(2026, 1, 9), frame_fn=world(raise_for=(old,)))
    assert set(frames) == {"AAA"}


def test_run_passes_the_renamed_frame_under_the_row_key(spy, renamed):
    old, new = renamed
    out = go(FakeDB(), Clock(et(2026, 1, 10, 11, 0)), universe_fn=lambda m: UNI + [old])
    assert out["state"] == "written"
    fr = spy.calls[0]["frames"]
    assert new in fr and old not in fr


@pytest.mark.skipif(BW_IS_STUB, reason="needs the real sepa.big_winners.build_payload (WP-1)")
def test_run_first_replay_of_a_renamed_universe_name_has_bars(renamed):
    """The v1 demonstration: universe holds OLDX, RENAMES OLDX->NEWX, recorded lists name OLDX. Before the refix the
    frame sat under OLDX, the row under NEWX -> `no_bars` on the run that first replayed it."""
    old, new = renamed
    days = bdays("2025-01-02", "2026-01-09")
    rising = bars(days, close=np.linspace(10.0, 40.0, len(days)))

    def replay(frames, sessions, *, procs=1, pool_n=None, stop=None):
        assert new in frames and old not in frames
        return [{**doc(d, s2=(old,), dm=()), "row_syms": [old]} for d in sessions]
    db = FakeDB()
    out = JOB.run(clock=Clock(et(2026, 1, 10, 11, 0)), frame_fn=world(start="2025-01-02", extra={old: rising}),
                  replay_fn=replay, universe_fn=lambda m: UNI + [old], splits_fn=lambda *a, **k: [],
                  adjusted_fn=lambda *a, **k: (True, 1.0), live_rows_fn=lambda: None, db=db)
    assert out["state"] == "written"
    payload = BWS.load_built(2026, db=db)
    row = next(r for r in payload["rows"] if r["symbol"] == new)
    assert row["state"] != "no_bars"
    assert all(r["symbol"] != old for r in payload["rows"])
