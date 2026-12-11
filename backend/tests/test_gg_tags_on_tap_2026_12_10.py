"""🏷 GG tape tags ON TAP — on_tap.read + the owner-only read route (spec tapetap rev 2 §3.5 / §3.6, package be-on-tap,
2026-12-10).

His pick 2026-12-10: "🅿️ now, tape on tap" — the tape tags are read for ONE name when he opens its ⓘ / ⋯.

Every test: the switch on (conftest assigns "off" for the session), `on_tap.reset()` before and after, BaseException
refusers on `orderflow.tape.fetch_trades` and `requests.get` (nothing reaches Massive unless a test says so), and
`portfolio.store._get_db` → a raiser that records a hit (no Mongo). `tape_read.read_day` belongs to be-tape-read: the
unit tests hand a fake `Deps.tr` (the REAL module's QF / target_m / FAULTS, a scripted `read_day`); the ONE end-to-end
test (T4) skips while the real module has no `read_day`.

Golden: tests/fixtures/gg_tags/tape_read_2026_12_10.json — EIGHT cases; rewrite it ONLY on purpose with
GG_TAGS_GOLDEN_WRITE=1.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import re
import sys
import threading
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import on_tap as OT
from chart_maps.gg_tags import serve as SV
from chart_maps.gg_tags import tape_read as REAL_TR
from orderflow import tape as TP

ET = ZoneInfo("America/New_York")
PKG = "chart_maps.gg_tags."
GOLDEN = Path(__file__).resolve().parent / "fixtures" / "gg_tags" / "tape_read_2026_12_10.json"
BATCHED_GOLDEN = Path(__file__).resolve().parent / "fixtures" / "gg_tags" / "tape_tags_payload_2026_12_10.json"
BWORD = re.compile("bo" + "un" + "ce", re.I)
REAL_FETCH = TP.fetch_trades
CASES = ("ok", "penny", "final", "thin", "none", "failed", "truncated", "busy")
QF = REAL_TR.QF


def et(y, mo, d, h, mi, s=0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=ET).astimezone(timezone.utc)


NOW_LIVE = et(2026, 12, 10, 10, 7)
NOW_CLOSE = et(2026, 12, 10, 20, 10)
SATURDAY = et(2026, 12, 12, 10, 0)


class Refused(BaseException):
    """A BaseException: no `except Exception` in the code under test can swallow a call that must never happen."""


def _refuser(what):
    def f(*a, **k):
        raise Refused(what)
    return f


def _runner_stub():
    m = types.ModuleType(PKG + "runner")
    m.enabled = lambda: os.environ.get(C.ENV_SWITCH, "on").strip().lower() != "off"
    return m


def _real_or_stub_runner():
    try:
        __import__(PKG + "runner")
        return sys.modules[PKG + "runner"]
    except ImportError:
        return _runner_stub()


@pytest.fixture(autouse=True)
def _fence(monkeypatch):
    import requests
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    monkeypatch.setitem(sys.modules, PKG + "runner", _real_or_stub_runner())
    monkeypatch.setattr(TP, "fetch_trades", _refuser("orderflow.tape.fetch_trades"))
    monkeypatch.setattr(requests, "get", _refuser("requests.get"))
    hits = []
    db = types.ModuleType("portfolio.store")

    def _get_db(*a, **k):
        hits.append(1)
        raise RuntimeError("no Mongo in on-tap tests")
    db._get_db = _get_db
    monkeypatch.setitem(sys.modules, "portfolio.store", db)
    OT.reset()
    yield hits
    OT.reset()


# ── the fake tape_read (the real names, a scripted read_day) ────────────────────────────────────────────────────────
DAY_STATES = getattr(REAL_TR, "DAY_STATES", ("ok", "no_prints", "thin", "failed"))   # spec §3.2 until be-tape-read lands


def ok_read(end_m, *, sym="CODX", **kw) -> dict:
    """The shape `read_of` returns for an ok read (numbers fixed, the house words from the real engine)."""
    delta, late, vol = -152_400, -12_100, 2_410_900
    ctl = TP.control_read(delta, late, 100.0 * delta / vol, TP.LATE_WINDOW_MIN, n_trades=24640)
    r = {"state": "ok", "as_of": QF._hm_s(end_m), "n": 24640, "rule": C.RULE, "buy_share": 46.2, "delta_sh": delta,
         "delta_pct": round(100.0 * delta / vol, 2), "volume_sh": vol, "late_delta_sh": late,
         "late_basis": REAL_TR.LATE_BASIS, "word": QF.READ_WORDS[1], "headline": ctl["headline"],
         "detail": ctl["detail"],
         "blocks": {"n": 12, "buy_usd": 412_000, "sell_usd": 380_500, "net_usd": 31_500, "unsided_usd": 96_000},
         "dark_pct": 58.2, "retail_pct": 9.1, "retail_prints": 2140,
         "bursts": {"buy": 2, "sell": 1, "last": {"date_et": "2026-12-10", "time_et": "09:52:10", "side": "buy",
                                                  "dollars": 284200.0, "volume": 118000, "n_trades": 41,
                                                  "price": 2.41}},
         "price": 2.41, "low": 2.05}
    r.update(kw)
    return r


def penny_read(end_m) -> dict:
    return ok_read(end_m, buy_share=49.0, word=QF.READ_WORDS[2], price=0.62, low=0.58, dark_pct=67.9,
                   retail_pct=None, retail_prints=0, retail_why="under_1", bursts={"buy": 0, "sell": 0, "last": None},
                   blocks={"n": 2775, "buy_usd": 1_204_000, "sell_usd": 1_188_000, "net_usd": 16_000,
                           "unsided_usd": 7_000})


class FakeTR(types.ModuleType):
    """The real QF / target_m / FAULTS / STATES; `read_day` answers from `script` (a dict, or a callable of
    (sym, day, end_m) → dict) and records every call."""

    def __init__(self, script=None):
        super().__init__(PKG + "tape_read")
        self.QF, self.target_m = REAL_TR.QF, REAL_TR.target_m
        self.FAULTS, self.STATES, self.DAY_STATES = REAL_TR.FAULTS, REAL_TR.STATES, DAY_STATES
        self.script = script if script is not None else (lambda sym, day, end_m: ok_read(end_m, sym=sym))
        self.calls = []

    def read_day(self, sym, day, end_m, *, fetch=None):
        self.calls.append((sym, day, end_m, fetch))
        s = self.script
        out = s(sym, day, end_m) if callable(s) else s
        return dict(out) if isinstance(out, dict) else out


def deps(tr) -> OT.Deps:
    return OT.Deps(tr=tr, clock=lambda: 0.0)


def strings(o) -> list:
    return list(SV.iter_strings(o))


TAPE_KEYS6 = {"as_of_et", "read_at", "n", "final", "notes", "tags"}
TOP_OK = ["state", "symbol", "session", "live", "served_at_et", "stale_after_sec", "rule", "read", "cached", "tape"]
TOP_UNREAD = TOP_OK[:-1] + ["why"]


# ── T1 an ok read, then a cache hit ──────────────────────────────────────────────────────────────────────────────────
def test_t1_ok_read_exact_keys_then_a_cache_hit():
    tr = FakeTR()
    b = OT.read("CODX", NOW_LIVE, deps=deps(tr))
    assert list(b) == TOP_OK
    assert b["state"] == "ok" and b["symbol"] == "CODX" and b["session"] == "2026-12-10" and b["live"] is True
    assert b["read"] == "ok" and b["cached"] is False and b["served_at_et"] == "10:07"
    assert b["stale_after_sec"] == C.STALE_SEC and b["rule"] == C.RULE
    tape = b["tape"]
    assert set(tape) == TAPE_KEYS6 and tape["as_of_et"] == "10:05" and tape["final"] is False
    assert tape["read_at"] == int(NOW_LIVE.timestamp())
    assert [t["key"] for t in tape["tags"]] == list(C.TAPE_KEYS)
    for t in tape["tags"]:
        assert t["testing"] is True and t["lines"][-1] == SV.TESTING_LINE
    b2 = OT.read("codx", NOW_LIVE + timedelta(seconds=40), deps=deps(tr))
    assert b2["cached"] is True and b2["tape"]["read_at"] == tape["read_at"] and b2["tape"]["tags"] == tape["tags"]
    assert b2["served_at_et"] == "10:07"
    assert len(tr.calls) == 1
    assert tr.calls[0][:3] == ("CODX", NOW_LIVE.astimezone(ET).date(), QF._min("10:05"))


def test_t1_read_at_is_now_plus_the_elapsed_clock():
    tr = FakeTR()
    ticks = iter([100.0, 103.4])
    b = OT.read("CODX", NOW_LIVE, deps=OT.Deps(tr=tr, clock=lambda: next(ticks)))
    assert b["tape"]["read_at"] == int((NOW_LIVE + timedelta(seconds=3.4)).timestamp())


# ── T2 the bucket rolls ──────────────────────────────────────────────────────────────────────────────────────────────
def test_t2_a_new_bucket_reads_again_and_drops_the_old_key():
    tr = FakeTR()
    OT.read("CODX", NOW_LIVE, deps=deps(tr))
    old = set(OT._CACHE)
    b = OT.read("CODX", NOW_LIVE + timedelta(seconds=C.CADENCE_SEC), deps=deps(tr))
    assert len(tr.calls) == 2 and b["cached"] is False and b["tape"]["as_of_et"] == "10:10"
    assert not (old & set(OT._CACHE)) and len(OT._CACHE) == 1


def test_t2_negative_another_name_in_the_same_bucket_keeps_both():
    tr = FakeTR()
    OT.read("CODX", NOW_LIVE, deps=deps(tr))
    OT.read("PENNY", NOW_LIVE, deps=deps(tr))
    assert len(OT._CACHE) == 2


# ── T3 a transport failure is never kept ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("why", ["error", "rate_limited", "bad"])
def test_t3_negative_a_failed_read_is_unread_and_never_kept(why):
    tr = FakeTR({"state": "failed", "why": why})
    b = OT.read("FAIL", NOW_LIVE, deps=deps(tr))
    assert list(b) == TOP_UNREAD and b["read"] == "unread" and b["why"] == f"read failed — {why}"
    assert "tape" not in b and b["cached"] is False
    words = strings(b)
    assert not [s for s in words if "0%" in s or "no prints" in s or s in QF.READ_WORDS]
    assert OT._CACHE == {} and OT._FLIGHT == {}
    OT.read("FAIL", NOW_LIVE, deps=deps(tr))
    assert len(tr.calls) == 2


# ── T4 end to end: the REAL engine over a refused transport ─────────────────────────────────────────────────────────
def test_t4_negative_real_engine_over_a_refused_connection(monkeypatch):
    if not hasattr(REAL_TR, "read_day"):
        pytest.skip("read_day lands with be-tape-read")
    import massive_keys
    import requests
    from orderflow import massive_pages as MP
    calls = []

    def refused(*a, **k):
        calls.append(a[0] if a else k.get("url"))
        raise requests.ConnectionError(ConnectionRefusedError(111, "Connection refused"))
    monkeypatch.setattr(TP, "fetch_trades", REAL_FETCH)
    monkeypatch.setattr(requests, "get", refused)
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: "k")
    monkeypatch.setattr(MP.time, "sleep", lambda s: None)
    b = OT.read("CODX", NOW_LIVE, deps=OT.Deps(clock=lambda: 0.0))
    assert calls, "the real fetch ran"
    assert b["read"] == "unread" and b["why"] == "read failed — error" and "tape" not in b
    assert not [s for s in strings(b) if "no prints" in s or "buy_share" in s]
    assert OT._CACHE == {} and OT._FLIGHT == {}


# ── T5 thin / no prints are facts of the window: kept ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("outcome,want", [({"state": "thin", "n": 12}, "thin tape — 12 prints"),
                                          ({"state": "no_prints"}, "no prints yet")])
def test_t5_thin_and_no_prints_are_unread_and_kept(outcome, want):
    tr = FakeTR(outcome)
    b = OT.read("THIN", NOW_LIVE, deps=deps(tr))
    assert b["read"] == "unread" and b["why"] == want and b["cached"] is False and "tape" not in b
    b2 = OT.read("THIN", NOW_LIVE, deps=deps(tr))
    assert b2["why"] == want and b2["cached"] is True and len(tr.calls) == 1


# ── T5b a truncated window is kept for the bucket [C4] ──────────────────────────────────────────────────────────────
def test_t5b_truncated_is_kept_for_the_bucket_and_error_is_not():
    tr = FakeTR({"state": "failed", "why": REAL_TR.FAULTS[1]})
    a = OT.read("TRUNC", NOW_LIVE, deps=deps(tr))
    b = OT.read("TRUNC", NOW_LIVE, deps=deps(tr))
    assert len(tr.calls) == 1
    for x in (a, b):
        assert x["read"] == "unread" and x["why"] == "read failed — truncated" and "tape" not in x
        assert not [s for s in strings(x) if "0%" in s]
    assert a["cached"] is False and b["cached"] is True
    OT.read("TRUNC", NOW_LIVE + timedelta(seconds=C.CADENCE_SEC), deps=deps(tr))
    assert len(tr.calls) == 2
    err = FakeTR({"state": "failed", "why": REAL_TR.FAULTS[2]})
    OT.read("ERR", NOW_LIVE, deps=deps(err))
    OT.read("ERR", NOW_LIVE, deps=deps(err))
    assert len(err.calls) == 2


@pytest.mark.parametrize("outcome,kept", [
    ({"state": "ok"}, True), ({"state": "thin", "n": 3}, True), ({"state": "no_prints"}, True),
    ({"state": "failed", "why": "truncated"}, True),
    ({"state": "failed", "why": "error"}, False), ({"state": "failed", "why": "rate_limited"}, False),
    ({"state": "failed", "why": "bad"}, False), ({"state": "failed"}, False), ({"state": "busy"}, False),
    ({"state": "behind"}, False), ({}, False), (None, False), ("ok", False),
])
def test_t5b_keeps_truth_table(outcome, kept):
    assert OT._keeps(outcome, FakeTR()) is kept


# ── T6 one ON-TAP name at a time ─────────────────────────────────────────────────────────────────────────────────────
class Slow:
    """A read_day script that holds the reader until `release` is set."""

    def __init__(self, outcome=None, raise_exc=None):
        self.started, self.release = threading.Event(), threading.Event()
        self.outcome, self.raise_exc = outcome, raise_exc

    def __call__(self, sym, day, end_m):
        self.started.set()
        assert self.release.wait(10), "never released"
        if self.raise_exc is not None:
            raise self.raise_exc
        return self.outcome if self.outcome is not None else ok_read(end_m, sym=sym)


def _start_reader(sym, tr, out):
    th = threading.Thread(target=lambda: out.append(OT.read(sym, NOW_LIVE, deps=deps(tr))), daemon=True)
    th.start()
    return th


def test_t6_negative_another_name_is_busy_at_once_and_reads_after():
    slow = Slow()
    tr = FakeTR(slow)
    out = []
    th = _start_reader("AAA", tr, out)
    assert slow.started.wait(5)
    b = OT.read("BBB", NOW_LIVE, deps=deps(tr), wait_sec=5)
    assert th.is_alive() and out == []                              # B answered while A is still held
    assert b["read"] == "unread" and b["why"] == SV.WHY_BUSY and b["cached"] is False and "tape" not in b
    assert [c[0] for c in tr.calls] == ["AAA"]
    assert len(OT._FLIGHT) == 1
    slow.release.set()
    th.join(5)
    assert out[0]["read"] == "ok" and OT._FLIGHT == {}
    after = OT.read("BBB", NOW_LIVE, deps=deps(tr))
    assert after["read"] == "ok" and [c[0] for c in tr.calls] == ["AAA", "BBB"]


def test_t6_negative_busy_is_never_kept():
    slow = Slow()
    tr = FakeTR(slow)
    out = []
    th = _start_reader("AAA", tr, out)
    assert slow.started.wait(5)
    OT.read("BBB", NOW_LIVE, deps=deps(tr))
    assert [k[2] for k in OT._CACHE] == []
    slow.release.set()
    th.join(5)
    assert [k[2] for k in OT._CACHE] == ["AAA"]


# ── T7 the same name joins the read in flight [C5] ──────────────────────────────────────────────────────────────────
class WaitSpy(threading.Event):
    def __init__(self):
        super().__init__()
        self.waiting = threading.Event()

    def wait(self, timeout=None):
        self.waiting.set()
        return super().wait(timeout)


def _join_same(slow, tr, *, wait_sec=5):
    """A reads AAA (held); B asks AAA and is seen WAITING on A's flight before A is released. → (A body, B body)."""
    a_out, b_out = [], []
    th_a = _start_reader("AAA", tr, a_out)
    assert slow.started.wait(5)
    (flight,) = OT._FLIGHT.values()
    spy = WaitSpy()
    flight.event = spy
    th_b = threading.Thread(target=lambda: b_out.append(OT.read("AAA", NOW_LIVE, deps=deps(tr), wait_sec=wait_sec)),
                            daemon=True)
    th_b.start()
    assert spy.waiting.wait(5), "B never joined"
    slow.release.set()
    th_a.join(5)
    th_b.join(5)
    return a_out[0], b_out[0]


def test_t7_same_name_waits_and_answers_the_readers_read():
    slow = Slow()
    tr = FakeTR(slow)
    a, b = _join_same(slow, tr)
    assert a["read"] == "ok" and a["cached"] is False
    assert b["read"] == "ok" and b["cached"] is True and b["tape"] == a["tape"]
    assert len(tr.calls) == 1 and OT._FLIGHT == {}


def test_t7_negative_wait_zero_is_busy_and_still_one_read():
    slow = Slow()
    tr = FakeTR(slow)
    out = []
    th = _start_reader("AAA", tr, out)
    assert slow.started.wait(5)
    b = OT.read("AAA", NOW_LIVE, deps=deps(tr), wait_sec=0)
    assert b["read"] == "unread" and b["why"] == SV.WHY_BUSY
    slow.release.set()
    th.join(5)
    assert len(tr.calls) == 1


def test_t7_negative_a_failed_read_is_the_joiners_answer_never_busy():
    slow = Slow(outcome={"state": "failed", "why": "error"})
    tr = FakeTR(slow)
    a, b = _join_same(slow, tr)
    assert a["why"] == b["why"] == "read failed — error"
    assert b["why"] != SV.WHY_BUSY and b["cached"] is False and "tape" not in b
    assert len(tr.calls) == 1 and OT._CACHE == {} and OT._FLIGHT == {}


def test_t7_negative_a_kept_truncated_read_is_the_joiners_answer_cached():
    slow = Slow(outcome={"state": "failed", "why": "truncated"})
    tr = FakeTR(slow)
    a, b = _join_same(slow, tr)
    assert a["why"] == b["why"] == "read failed — truncated" and a["cached"] is False and b["cached"] is True


def test_t7_negative_a_raising_reader_fails_the_joiner_and_frees_the_gate():
    slow = Slow(raise_exc=RuntimeError("boom"))
    tr = FakeTR(slow)
    a, b = _join_same(slow, tr)
    assert a == {"state": "error", "reason": "RuntimeError"}
    assert b["read"] == "unread" and b["why"] == "read failed — error" and b["cached"] is False
    assert OT._FLIGHT == {} and OT._CACHE == {}


# ── T8 a raising reader never leaves the gate held ──────────────────────────────────────────────────────────────────
def test_t8_negative_runtime_error_is_state_error_and_the_gate_is_free():
    def boom(sym, day, end_m):
        raise RuntimeError("x")
    assert OT.read("CODX", NOW_LIVE, deps=deps(FakeTR(boom))) == {"state": "error", "reason": "RuntimeError"}
    assert OT._FLIGHT == {} and OT._CACHE == {}
    assert OT.read("CODX", NOW_LIVE, deps=deps(FakeTR()))["read"] == "ok"


def test_t8_negative_a_base_exception_passes_through_and_the_gate_is_free():
    with pytest.raises(Refused):
        OT.read("CODX", NOW_LIVE, deps=deps(FakeTR(_refuser("stop"))))
    assert OT._FLIGHT == {}


# ── T9 switch off ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("val", ["off", " OFF "])
def test_t9_negative_switch_off_reads_nothing(monkeypatch, val):
    monkeypatch.setenv(C.ENV_SWITCH, val)
    tr = FakeTR()
    assert OT.read("CODX", NOW_LIVE, deps=deps(tr)) == {"state": "off"}
    assert tr.calls == [] and OT._FLIGHT == {} and OT._CACHE == {}


# ── T10 only ONE listed-ticker shape is read [C3] ───────────────────────────────────────────────────────────────────
BAD = ["", " ", "A,B", "AAPL,MSFT", None, 5, ["AAPL"], "AAPL?x", "AAPL?limit=1&x", "../X", "A/B", "$AAPL", "TOOLONG",
       "AA PL", "A..B"]


@pytest.mark.parametrize("raw", BAD)
def test_t10_negative_not_one_ticker_is_bad_symbol_and_nothing_is_read(raw):
    tr = FakeTR()
    assert OT.read(raw, NOW_LIVE, deps=deps(tr)) == {"state": "error", "reason": "bad_symbol"}
    assert tr.calls == [] and OT._FLIGHT == {} and OT._CACHE == {}


def test_t10_negative_a_list_never_reads_its_first_name():
    tr = FakeTR()
    OT.read("CODX,PENNY", NOW_LIVE, deps=deps(tr))
    assert tr.calls == []


def test_t10_the_class_separator_folds_to_one_key():
    tr = FakeTR()
    a = OT.read("brk-b", NOW_LIVE, deps=deps(tr))
    b = OT.read("BRK.B", NOW_LIVE, deps=deps(tr))
    assert a["symbol"] == b["symbol"] == "BRK.B" and a["read"] == "ok" and b["cached"] is True
    assert [c[0] for c in tr.calls] == ["BRK.B"] and len(OT._CACHE) == 1


def test_t10_ticker_shaped_golden_symbols_are_accepted_and_the_test_names_are_not():
    """Every ticker-shaped symbol of the batched golden reads; the golden's three test-only names (6–8 letters, not a
    listed-ticker shape) are bad_symbol — pinned so a widened shape is noticed."""
    from chart_maps.gajjala_watch import store as WST
    syms = list(json.loads(BATCHED_GOLDEN.read_text(encoding="utf-8"))["live"]["rows"])
    assert len(syms) == 8
    good = [s for s in syms if WST.normalize(s)]
    assert sorted(set(syms) - set(good)) == ["FAILED", "PMONLY", "TAPEONLY"]
    for s in good:
        OT.reset()
        assert OT.read(s, NOW_LIVE, deps=deps(FakeTR()))["state"] == "ok", s
    for s in set(syms) - set(good):
        assert OT.read(s, NOW_LIVE, deps=deps(FakeTR()))["reason"] == "bad_symbol"


# ── T11 the target ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now,session,end,live,final", [
    (NOW_LIVE, "2026-12-10", "10:05", True, False),
    (et(2026, 12, 10, 4, 0, 10), "2026-12-10", "04:00", True, False),
    (NOW_CLOSE, "2026-12-10", "20:00", False, True),
    (SATURDAY, "2026-12-11", "20:00", False, True),
])
def test_t11_the_target_bucket(now, session, end, live, final):
    tr = FakeTR()
    b = OT.read("CODX", now, deps=deps(tr))
    assert b["session"] == session and b["live"] is live and b["tape"]["final"] is final
    assert b["tape"]["as_of_et"] == end
    sym, day, end_m, fetch = tr.calls[0]
    assert day.isoformat() == session and end_m == QF._min(end) and fetch is None


def test_t11_negative_a_live_read_at_the_tape_end_is_not_final():
    tr = FakeTR()
    b = OT.read("CODX", et(2026, 12, 10, 20, 3), deps=deps(tr))
    assert b["live"] is True and b["tape"]["as_of_et"] == "20:00" and b["tape"]["final"] is False


def test_t11_the_fetch_dep_rides_to_read_day():
    tr = FakeTR()
    f = object()
    OT.read("CODX", NOW_LIVE, deps=OT.Deps(tr=tr, fetch=f, clock=lambda: 0.0))
    assert tr.calls[0][3] is f


# ── T12 no served stale [C7] ─────────────────────────────────────────────────────────────────────────────────────────
def _walk_tape_keys(o, out):
    if isinstance(o, dict):
        if isinstance(o.get("tape"), dict):
            out.append(set(o["tape"]))
        for v in o.values():
            _walk_tape_keys(v, out)
    elif isinstance(o, list):
        for v in o:
            _walk_tape_keys(v, out)
    return out


def test_t12_negative_the_tape_block_has_six_keys_and_no_stale():
    tr = FakeTR()
    live = OT.read("CODX", NOW_LIVE, deps=deps(tr))
    hit = OT.read("CODX", NOW_LIVE, deps=deps(tr))
    OT.reset()
    final = OT.read("CODX", NOW_CLOSE, deps=deps(tr))
    for b in (live, hit, final):
        assert set(b["tape"]) == TAPE_KEYS6
        assert b["stale_after_sec"] == C.STALE_SEC
    for path in (GOLDEN, BATCHED_GOLDEN):
        tapes = _walk_tape_keys(json.loads(path.read_text(encoding="utf-8")), [])
        assert all("stale" not in k for k in tapes)
    assert C.STALE_SEC > QF.BUCKET_SEC, "a kept read could outlive the stale line: revisit a served stale flag (F26)"


# ── T13 no Mongo ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_t13_no_mongo(_fence):
    tr = FakeTR()
    OT.read("CODX", NOW_LIVE, deps=deps(tr))
    OT.read("CODX", NOW_LIVE, deps=deps(tr))
    OT.read("THIN", NOW_LIVE, deps=deps(FakeTR({"state": "thin", "n": 2})))
    assert _fence == []


# ── T14 the route ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def owner(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == "owner@example.com")


def test_t14_owner_gets_the_body_no_store(owner, monkeypatch):
    from chart_maps.gg_tags import api as API
    seen = []
    monkeypatch.setattr(OT, "read", lambda s: (seen.append(s), {"state": "ok", "symbol": s, "read": "unread"})[1])
    resp = asyncio.run(API.tape_read_one(symbol="CODX", email="owner@example.com"))
    assert resp.headers["cache-control"] == "no-store"
    assert json.loads(resp.body) == {"state": "ok", "symbol": "CODX", "read": "unread"} and seen == ["CODX"]
    asyncio.run(API.tape_read_one(symbol=None, email="owner@example.com"))
    assert seen[-1] == ""


@pytest.mark.parametrize("email", ["someone@example.com", "", None, "   "])
def test_t14_negative_anyone_else_is_owner_only_and_nothing_is_read(owner, monkeypatch, email):
    from chart_maps.gg_tags import api as API
    seen = []
    monkeypatch.setattr(OT, "read", lambda s: seen.append(s))
    assert asyncio.run(API.tape_read_one(symbol="CODX", email=email)) == {"state": "owner_only", "rows": {}}
    assert seen == []


def test_t14_negative_the_depends_object_is_owner_only_and_on_tap_is_never_imported(owner, monkeypatch):
    from chart_maps.gg_tags import api as API
    monkeypatch.delitem(sys.modules, PKG + "on_tap", raising=False)
    assert asyncio.run(API.tape_read_one()) == {"state": "owner_only", "rows": {}}
    assert asyncio.run(API.tape_read_one(symbol="CODX", email="x@example.com")) == {"state": "owner_only", "rows": {}}
    assert PKG + "on_tap" not in sys.modules


def test_t14_the_paths_and_the_batched_route_still_answers(owner, monkeypatch):
    from chart_maps.gg_tags import api as API
    assert API.PATH_READ == API.PATH + "/read" == "/chart-maps/gajjala/tape-tags/read"
    monkeypatch.setenv(C.ENV_SWITCH, "off")
    resp = asyncio.run(API.tape_tags(symbols="CODX", email="owner@example.com"))
    assert resp.headers["cache-control"] == "no-store" and json.loads(resp.body) == {"state": "off", "rows": {}}


# ── T15 a non-finite number drops that tag only ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("field,gone", [("dark_pct", "dark"), ("buy_share", "buyers"), ("retail_pct", "retail")])
def test_t15_negative_nan_drops_that_tag_only(field, gone):
    tr = FakeTR(lambda sym, day, end_m: ok_read(end_m, **{field: float("nan"), "low": float("nan")}))
    b = OT.read("CODX", NOW_LIVE, deps=deps(tr))
    keys = [t["key"] for t in b["tape"]["tags"]]
    assert gone not in keys and len(keys) == len(C.TAPE_KEYS) - 1
    json.dumps(b, allow_nan=False)


# ── T16 the read golden ──────────────────────────────────────────────────────────────────────────────────────────────
def build_read_golden() -> dict:
    out = {}

    def one(case, sym, now, script, *, twice=False):
        OT.reset()
        tr = FakeTR(script)
        b = OT.read(sym, now, deps=deps(tr))
        if twice:
            b = OT.read(sym, now, deps=deps(tr))
        out[case] = b

    one("ok", "CODX", NOW_LIVE, None)
    one("penny", "PENNY", NOW_LIVE, lambda sym, day, end_m: penny_read(end_m))
    one("final", "CODX", NOW_CLOSE, None)
    one("thin", "THIN", NOW_LIVE, {"state": "thin", "n": 12})
    one("none", "NONE", NOW_LIVE, {"state": "no_prints"})
    one("failed", "FAIL", NOW_LIVE, {"state": "failed", "why": "error"})
    one("truncated", "TRUNC", NOW_LIVE, {"state": "failed", "why": "truncated"}, twice=True)
    OT.reset()
    OT._FLIGHT[("2026-12-10", "10:05", "OTHER")] = OT.Flight(event=threading.Event())
    out["busy"] = OT.read("BUSY", NOW_LIVE, deps=deps(FakeTR()))
    OT.reset()
    return out


def test_t16_the_read_golden():
    got = build_read_golden()
    if os.environ.get("GG_TAGS_GOLDEN_WRITE") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert tuple(want) == CASES
    assert json.loads(json.dumps(got, allow_nan=False)) == want
    for case, body in want.items():
        assert body["session"] == ("2026-12-10"), case
        assert list(body) == (TOP_OK if case in ("ok", "penny", "final") else TOP_UNREAD), case
    assert want["truncated"]["cached"] is True and want["truncated"]["why"] == "read failed — truncated"
    assert want["busy"]["why"] == SV.WHY_BUSY and want["final"]["tape"]["final"] is True
    assert want["penny"]["tape"]["notes"] == [SV.RETAIL_NOTE]


# ── T17 wording ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_t17_negative_the_b_word_is_in_no_string_of_either_golden():
    for path in (GOLDEN, BATCHED_GOLDEN):
        assert not [s for s in strings(json.loads(path.read_text(encoding="utf-8"))) if BWORD.search(s)]
    assert not [s for s in strings(build_read_golden()) if BWORD.search(s)]


def test_t17_negative_no_failed_case_shows_a_tag_or_a_zero():
    g = build_read_golden()
    for case in ("thin", "none", "failed", "truncated", "busy"):
        assert "tape" not in g[case]
        assert not [s for s in strings(g[case]) if "0%" in s or s.startswith(("⚖️", "⚡", "🧱", "🌑", "🛒"))]


# ── the module shape ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_wait_sec_is_the_house_wait_and_the_flight_holds_one_entry():
    from chart_maps.gajjala_watch import constants as WC
    assert OT.WAIT_SEC == WC.RUNCHART_WAIT_SEC
    assert math.isfinite(OT.WAIT_SEC) and OT.WAIT_SEC > 0
    src = Path(OT.__file__).read_text(encoding="utf-8")
    assert "WAIT_SEC = WC.RUNCHART_WAIT_SEC" in src and ".normalize(" in src
