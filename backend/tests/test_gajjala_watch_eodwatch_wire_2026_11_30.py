"""🌆 End-of-session names → 🤖 seats on the 👀 Watch — the WIRING (spec onwatch rev 2 §3.4, WP-B be-wire, 2026-11-30).

Ajay 2026-11-30, verbatim: "Don't add it as a separate tab but bake them in to watch list.. Its just a criteraia..".

The engine (`chart_maps.gajjala_watch.eodwatch`, WP-A) is reached ONLY through `importlib.import_module(C.EOD_MODULE)`
by loop / levels / payload / sections / api, so most tests here put a recording stub in sys.modules; the served-words
tests use the REAL engine's `row_block` / `when_block` / `board_block` / `rules_line` with only `read` stubbed.

NEGATIVES: no "eod" section key anywhere (the rows sit in 🤖 "auto"); his / 🤖 names win over 🌆 and 🌆 wins over ✅ (one
row per name); the 🤖 `auto.n` / title never count a 🌆 seat; a 🌆 cross is held under every push switch; a raising
step / read / when / dismiss leaves every other answer intact; out of the window with only 🌆 names the loop still runs
(the early exit does not fire) and with none it does; EOD_ON False → no step read, no `eod` key, the payload byte-equal;
NaN never served (through the GET serializer); the `latest` state doc gains no key; the stub (--dry-run --symbols) skips
the step.
"""
from __future__ import annotations

import importlib
import json
import math
import sys
import types
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps.gajjala_watch import allrules as R
from chart_maps.gajjala_watch import api as API
from chart_maps.gajjala_watch import auto as A
from chart_maps.gajjala_watch import build as BLD
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import levels as LV
from chart_maps.gajjala_watch import loop as L
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import sections as SE
from tests.test_gajjala_watch_api_2026_11_15 import FRI_IN, SESSION, RecColl, _doc
from tests.test_gajjala_watch_auto_2026_11_17 import auto_doc, entry, fake_db
from tests.test_gajjala_watch_build_2026_11_15 import S, at
from tests.test_gajjala_watch_cross_2026_11_15 import frames_stub, up_at
from tests.test_gajjala_watch_newest_2026_11_19 import _db, _syms, board  # noqa: F401 — `board` is a fixture
from tests.test_gajjala_watch_sections_2026_11_22 import SESS, _auto, _u, spies  # noqa: F401 — `spies` too

ISO = S.isoformat()
OWNER = "owner@example.com"


# ── a recording stub of the engine (the seams WP-B codes against) ──────────────────────────────────────────────────
class StubEod:
    def __init__(self, *, served=(), step_syms=None, entries=(), state="ok", read_boom=False, step_boom=False,
                 when_boom=False, dismiss_ans=None, dismiss_boom=False):
        self.served = list(served)
        self.step_syms = list(served) if step_syms is None else list(step_syms)
        self.entries = list(entries)
        self.state = state
        self.read_boom, self.step_boom, self.when_boom = read_boom, step_boom, when_boom
        self.dismiss_ans, self.dismiss_boom = dismiss_ans, dismiss_boom
        self.calls: list = []

    def current_symbols(self, cs, session):
        self.calls.append(("current", session))
        return list(self.served)

    def step(self, now, session, *, db=None, manual=None, dry=False):
        self.calls.append(("step", {"manual": list(manual or []), "dry": dry}))
        if self.step_boom:
            raise RuntimeError("eod step down")
        out = {"symbols": list(self.step_syms), "n": len(self.step_syms), "judged": "2026-11-12",
               "seated": list(self.step_syms), "removed": [], "reason": None, "changed": True}
        if dry:
            out["writes"] = [{"_id": C.EOD_DOC_ID}]
        return out

    def read(self, cs, taken, session):
        self.calls.append(("read", list(taken), session))
        if self.read_boom:
            raise RuntimeError("eod doc down")
        return self.state, [dict(e) for e in self.entries]

    def row_block(self, e, now, session):
        pct = e.get("pct")
        rt = "🌆 " + ("—" if pct is None or (isinstance(pct, float) and math.isnan(pct)) else f"+{pct:.1f}%")
        return {"tag": C.AUTO_TAG, "sources": [], "source_words": [], "text": "🤖 auto · 🌆 end of session",
                "reason_text": rt, "title": "T " + e["symbol"], "volume_text": None, "volume_source": None,
                "added_et": e.get("seated_et"), "added_text": "seated", "leaving_text": None,
                "remove_title": "Remove " + e["symbol"], "why": C.EOD_WHY, "pct": pct}

    def board_block(self, state, n):
        return {"state": state, "n": n, "keep_sessions": C.EOD_KEEP_SESSIONS,
                "text": C.EOD_UNREADABLE_TEXT if state == C.EOD_STATES[1] else None}

    def when_block(self, e, session):
        if self.when_boom:
            raise RuntimeError("when down")
        return {"bucket": None, "verb": None, "at_et": e.get("seated_et"), "date": "2026-11-13",
                "text": self.row_block(e, None, session)["reason_text"], "title": "W " + e["symbol"]}

    def rules_line(self):
        return "EOD-LINE"

    def dismiss(self, symbol, *, by, db=None, now=None):
        self.calls.append(("dismiss", symbol, by))
        if self.dismiss_boom:
            raise RuntimeError("eod dismiss down")
        if self.dismiss_ans is not None:
            return dict(self.dismiss_ans, symbol=symbol.upper())
        return {"state": "absent", "symbols": [], "symbol": symbol.upper(), "text": "absent"}


def _stub(monkeypatch, **kw) -> StubEod:
    eng = StubEod(**kw)
    monkeypatch.setitem(sys.modules, C.EOD_MODULE, eng)
    return eng


def _eod_entry(sym, h=4, m=1, *, pct=9.98, day=SESS, kinds=("demand", "top")):
    """One stored 🌆 entry (spec §3.2) seated at h:m ET on `day` (naive UTC, the Mongo read-back)."""
    return {"symbol": sym, "session": day.isoformat(), "base_date": "2026-11-12", "kinds": list(kinds), "setups": [],
            "pct": pct, "price": 14.1876, "close": 12.9, "close_et": "16:00", "last_et": "19:55", "src": "reads",
            "rank": 7, "n": 65, "k": 7,
            "k10": {"close_pos": 0.95, "ah_volume": 400_000, "ah_gain_pct": pct, "pass_et": "19:56"},
            "seated_at": _u(h, m, day), "seated_et": f"{h:02d}:{m:02d}"}


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(C, "EOD_ON", True)


# ── the constants this package codes against (WP-A owns them) ──────────────────────────────────────────────────────
def test_the_seams_are_the_named_constants():
    assert C.EOD_WHY == "eod" and C.EOD_MODULE == "chart_maps.gajjala_watch.eodwatch"
    assert C.EOD_WHY not in C.SECTION_KEYS and "eod" not in C.SECTION_KEYS
    assert C.SECTION_KEYS == ("yours", "aplus", "auto", "rules", "sissr")
    assert set(C.EOD_OUT_KEYS) >= {"n", "judged", "seated", "removed", "reason"}
    real = importlib.import_module(C.EOD_MODULE)
    for fn in ("step", "current_symbols", "read", "row_block", "when_block", "board_block", "rules_line", "dismiss"):
        assert callable(getattr(real, fn)), fn


# ── the loop ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _loop_env(monkeypatch, *, auto_syms=("XA1",), rules_syms=("XR",)):
    frames = {s: frames_stub(up_at(10, 6)) for s in ("OMH", "XA1", "XR", "XE", "XE2", "XE3")}
    calls, pushed, order = [], [], []
    monkeypatch.setattr(BLD, "frames", lambda symbols, *a, **k: (calls.append(list(symbols)),
                                                                   {s: frames[s] for s in symbols if s in frames})[1])

    def push(F, *a, **k):
        pushed.append(list(F))
        return {"names": len(F)}
    monkeypatch.setattr(L.XA, "run", push)

    def astep(*a, **k):
        order.append("auto")
        return {"symbols": list(auto_syms), "n": len(auto_syms), "added": [], "removed": [], "leaving": [],
                "skipped": {}, "reason": None, "aplus_now": []}
    monkeypatch.setattr(L.AUTO, "step", astep)

    def rs(*a, **k):
        order.append("rules")
        return {"symbols": list(rules_syms), "n": len(rules_syms), "added": [], "removed": [], "skipped": {},
                "reason": None, "not_eligible": [], "backfilled": [], "changed": False}
    monkeypatch.setattr(L.RULES, "step", rs)
    monkeypatch.setattr(L, "_seat", lambda *a, **k: None)              # 📅 out of scope here
    monkeypatch.setattr(L, "_si_entry", lambda *a, **k: None)          # 🩳 out of scope here
    return calls, pushed, order


def _iter(db, **kw):
    return L.run_iteration(at(S, 10, 6, 30), db=db, deps=L.Deps(load_day=lambda *a, **k: None), **kw)


def test_loop_eod_names_join_the_frames_last_and_are_held(monkeypatch):
    calls, pushed, order = _loop_env(monkeypatch)
    eng = _stub(monkeypatch, served=("XE",))
    orig = eng.step

    def step(*a, **k):
        order.append("eod")
        return orig(*a, **k)
    eng.step = step
    db = fake_db(manual=["OMH"])
    out = _iter(db)
    assert calls == [["OMH", "XA1", "XR", "XE"]]                       # 🌆 LAST — the minute budget falls on it first
    assert pushed == [["OMH"]]                                         # XA.run never given the 🌆 frames
    assert order == ["auto", "rules", "eod"]                           # the step runs right after ✅
    assert db[C.COLL_TILES].docs["XE"]["held"]["1m"]["reason"] == C.AUTO_HELD_REASON
    assert ("step", {"manual": ["OMH"], "dry": False}) in eng.calls
    assert set(out["eod"]) == set(C.EOD_OUT_KEYS) and out["eod"]["n"] == 1 and out["eod"]["seated"] == ["XE"]
    st = db[C.COLL_STATE].docs[C.STATE_LATEST_ID]
    assert "eod" not in st and st["n_names"] == 4 and st["alerts"][C.AUTO_HELD_REASON] == 3


def test_NEGATIVE_eod_is_held_even_with_both_push_switches_live(monkeypatch):
    _c, pushed, _o = _loop_env(monkeypatch)
    _stub(monkeypatch, served=("XE",))
    monkeypatch.setattr(C, "AUTO_PUSH_MODE", C.AUTO_PUSH_MODES[1])
    monkeypatch.setattr(C, "RULES_PUSH_MODE", C.AUTO_PUSH_MODES[1])
    db = fake_db(manual=["OMH"])
    _iter(db)
    assert pushed == [["OMH", "XA1", "XR"]]                            # 🌆 never rung — no switch for it
    assert db[C.COLL_TILES].docs["XE"]["held"]["1m"]["reason"] == C.AUTO_HELD_REASON


def test_NEGATIVE_an_eod_name_that_is_his_auto_or_rules_is_read_once(monkeypatch):
    calls, pushed, _o = _loop_env(monkeypatch)
    _stub(monkeypatch, step_syms=("omh", "xa1", "XR", "XE", "XE"))
    out = _iter(fake_db(manual=["OMH"]))
    assert calls == [["OMH", "XA1", "XR", "XE"]] and pushed == [["OMH"]] and out["eod"]["n"] == 1


def test_NEGATIVE_a_raising_eod_step_leaves_the_minute_intact(monkeypatch):
    calls, pushed, _o = _loop_env(monkeypatch)
    _stub(monkeypatch, served=("XE2",), step_boom=True)
    db = fake_db(manual=["OMH"])
    out = _iter(db)
    assert out["ran"] and calls == [["OMH", "XA1", "XR", "XE2"]]       # the last served 🌆 names stay read
    assert out["eod"]["reason"] == "error" and out["eod"]["n"] == 1
    assert out["auto"]["n"] == 1 and out["rules"]["n"] == 1 and pushed == [["OMH"]]
    assert db[C.COLL_TILES].docs["XE2"]["held"]["1m"]["reason"] == C.AUTO_HELD_REASON


def test_NEGATIVE_a_missing_engine_leaves_the_minute_intact(monkeypatch):
    calls, _p, _o = _loop_env(monkeypatch)
    monkeypatch.setitem(sys.modules, C.EOD_MODULE, types.SimpleNamespace())
    out = _iter(fake_db(manual=["OMH"]))
    assert out["ran"] and calls == [["OMH", "XA1", "XR"]] and out["eod"]["reason"] == "error"


def test_out_of_window_with_only_eod_names_the_loop_keeps_running(monkeypatch):
    calls, _p, _o = _loop_env(monkeypatch, auto_syms=(), rules_syms=())
    _stub(monkeypatch, served=("XE",))
    monkeypatch.setattr(L.RULES, "current_symbols", lambda cs, s: [])
    monkeypatch.setattr(L.RUN, "in_window", lambda now: False)
    out = _iter(fake_db(manual=[]))
    assert out["ran"] and calls == [["XE"]]                            # NEGATIVE: the early exit did not fire


def test_NEGATIVE_out_of_window_with_no_name_at_all_exits_early(monkeypatch):
    calls, _p, _o = _loop_env(monkeypatch, auto_syms=(), rules_syms=())
    eng = _stub(monkeypatch, served=())
    monkeypatch.setattr(L.RULES, "current_symbols", lambda cs, s: [])
    monkeypatch.setattr(L.RUN, "in_window", lambda now: False)
    out = _iter(fake_db(manual=[]))
    assert out["reason"] == L.NO_TICKERS and calls == [] and not any(c[0] == "step" for c in eng.calls)


def test_NEGATIVE_the_stub_symbols_run_skips_the_eod_step(monkeypatch):
    calls, _p, _o = _loop_env(monkeypatch)
    eng = _stub(monkeypatch, served=("XE",))
    out = L.run_iteration(at(S, 10, 6, 30), db=fake_db(), deps=L.dry_deps(), dry=True, symbols=["OMH"])
    assert calls == [["OMH"]] and out["eod"]["reason"] == "stub" and eng.calls == []


def test_dry_carries_the_eod_writes(monkeypatch):
    _loop_env(monkeypatch)
    eng = _stub(monkeypatch, served=("XE",))
    out = L.run_iteration(at(S, 10, 6, 30), db=fake_db(manual=["OMH"]), deps=L.dry_deps(), dry=True)
    assert out["eod"]["writes"] == [{"_id": C.EOD_DOC_ID}] and ("step", {"manual": ["OMH"], "dry": True}) in eng.calls


# ── levels listing ───────────────────────────────────────────────────────────────────────────────────────────────
def test_levels_lists_eod_names_last_and_survives_a_fault(monkeypatch):
    db = fake_db(manual=["OMH"], auto=auto_doc([entry("AUT")]))
    db[C.COLL_LIST].docs[C.RULES_DOC_ID] = {"_id": C.RULES_DOC_ID, "rev": 1, "entries": [
        {"symbol": "RUL", "last_met_session": ISO}]}
    eng = _stub(monkeypatch, served=("omh", "XE", "rul"))
    assert LV._listed(CO.colls(db), db, ISO) == ["OMH", "AUT", "RUL", "XE"]
    assert ("current", S) in eng.calls                                # the session as a date
    eng.current_symbols = lambda cs, s: 1 / 0
    assert LV._listed(CO.colls(db), db, ISO) == ["OMH", "AUT", "RUL"]
    monkeypatch.setattr(C, "EOD_ON", False)
    eng.current_symbols = lambda cs, s: pytest.fail("off → never read")
    assert LV._listed(CO.colls(db), db, ISO) == ["OMH", "AUT", "RUL"]


# ── the payload ──────────────────────────────────────────────────────────────────────────────────────────────────
def _quiet_broker(out, state_doc, siso):
    for r in out.get("rows") or []:
        r["broker_text"] = None
    out["broker"] = None


@pytest.fixture()
def quiet(monkeypatch, board, spies):
    monkeypatch.setattr(PL, "_tags_section", lambda names, s, t: {})
    monkeypatch.setattr(PL, "_float_section", lambda names, s, now, tags: {})
    monkeypatch.setattr(PL, "_levels_section", lambda *a, **k: {})
    monkeypatch.setattr(PL, "_broker_section", _quiet_broker)
    return board


def _board_db(rules=(), *, autos=None, his=("OMH", "NVDA")):
    autos = autos if autos is not None else [_auto("ZZT", 7, 12), _auto("MMM", 10, 42)]
    db = _db(list(his), {"OMH": datetime(2026, 11, 13, 13, 15), "NVDA": datetime(2026, 11, 11, 15, 0)}, entries=autos)
    db[C.COLL_LIST].docs[C.RULES_DOC_ID] = {"_id": C.RULES_DOC_ID, "rev": 1, "entries": list(rules), "dismissed": [],
                                            "removed": []}
    return db


def _rule(sym, h=10, m=0):
    return {"symbol": sym, "kind": "armed", "setup": "kiss_fly", "setups": ["kiss_fly"], "sources": ["gajjala"],
            "volume": 2e6, "volume_source": "tracker", "first_met_at": _u(h, m), "first_met_session": SESSION,
            "last_met_at": _u(h, m), "last_met_session": SESSION, "sessions": [SESSION], "added_at": _u(h, m)}


def _rows(out):
    return {r["symbol"]: r for r in out["rows"]}


def _dumps(out):
    return json.dumps(out, ensure_ascii=False, allow_nan=False, default=str)


def _all_keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _all_keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _all_keys(v)


def test_eod_rows_sit_in_auto_by_seat_time_with_the_when_line(monkeypatch, quiet):
    _stub(monkeypatch, entries=[_eod_entry("XE", 4, 1), _eod_entry("XF", 8, 30, pct=12.5)])
    out = PL.build(FRI_IN, db=_board_db())
    assert out["state"] == "ok"
    assert _syms(out) == ["OMH", "NVDA", "MMM", "XF", "ZZT", "XE"]     # 🤖 newest first, 🌆 by seated_at among them
    assert [s["key"] for s in out["sections"]] == ["yours", "auto"]
    rows = _rows(out)
    for s in ("XE", "XF"):
        assert rows[s]["auto"]["why"] == C.EOD_WHY and rows[s]["org"]["group"] == "auto"
        assert rows[s]["org"]["when"]["text"] == rows[s]["auto"]["reason_text"]
    assert rows["XE"]["added_at"] == CO.added_iso(_u(4, 1))
    assert out["eod"] == {"state": "ok", "n": 2, "keep_sessions": C.EOD_KEEP_SESSIONS, "text": None}
    assert out["symbols"] == ["OMH", "NVDA"] and out["full"] is False   # his list / cap untouched
    assert out["auto"]["n"] == 2 and out["auto"]["symbols"] == ["ZZT", "MMM"]   # the 🤖 head never counts 🌆
    _dumps(out)


def test_NEGATIVE_no_eod_section_key_anywhere(monkeypatch, quiet):
    _stub(monkeypatch, entries=[_eod_entry("XE")])
    out = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    keys = [s["key"] for s in out["sections"]]
    assert set(keys) <= set(C.SECTION_KEYS) and "eod" not in keys and C.EOD_WHY not in keys
    assert all(r["org"]["group"] in C.SECTION_KEYS for r in out["rows"])


def test_NEGATIVE_one_row_per_name_his_and_auto_win_over_eod_which_wins_over_rules(monkeypatch, quiet):
    eng = _stub(monkeypatch, entries=[_eod_entry("omh"), _eod_entry("MMM"), _eod_entry("RON"), _eod_entry("XE")])
    with monkeypatch.context() as m:
        m.setattr(C, "EOD_ON", False)
        plain = PL.build(FRI_IN, db=_board_db([_rule("RON"), _rule("RTW")]))
    out = PL.build(FRI_IN, db=_board_db([_rule("RON"), _rule("RTW")]))
    syms = _syms(out)
    assert len(syms) == len(set(syms)) and syms.count("OMH") == 1 and syms.count("MMM") == 1
    rows = _rows(out)
    assert rows["OMH"]["auto"] is None and rows["OMH"]["org"]["group"] == "yours"
    assert rows["MMM"]["auto"]["why"] == "potential"                    # 🤖 seat wins
    assert rows["RON"]["auto"]["why"] == C.EOD_WHY and rows["RON"]["org"]["group"] == "auto"   # 🌆 wins over ✅
    assert rows["RTW"]["auto"]["why"] == "rules" and out["rules"]["n"] == 1
    assert out["eod"]["n"] == 2                                         # RON + XE
    read = [c for c in eng.calls if c[0] == "read"][-1]
    assert read[1] == ["OMH", "NVDA", "ZZT", "MMM"] and read[2] == SESS  # taken = his + 🤖, the session a date
    assert plain["auto"] == out["auto"]                                 # 🤖 n / title unchanged by 🌆 seats


def test_info_eod_text_on_and_off(monkeypatch, quiet):
    _stub(monkeypatch)
    assert PL.info()["eod_text"] == "EOD-LINE"
    monkeypatch.setattr(C, "EOD_ON", False)
    assert PL.info()["eod_text"] is None


def test_NEGATIVE_eod_off_is_the_11_30_payload_byte_for_byte(monkeypatch, quiet):
    _stub(monkeypatch)                                                  # nothing seated
    base = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    assert base["eod"]["n"] == 0
    base.pop("eod")
    monkeypatch.setattr(C, "EOD_ON", False)
    monkeypatch.setattr(PL, "eod_section", lambda *a, **k: pytest.fail("off → never called"))
    eng = _stub(monkeypatch, entries=[_eod_entry("XE")])
    off = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    assert "eod" not in off and "XE" not in _syms(off) and eng.calls == []
    assert off["info"]["eod_text"] is None and base["info"]["eod_text"] == "EOD-LINE"
    for o in (off, base):
        o.pop("pass", None)
        o["info"].pop("eod_text")
    assert _dumps(off) == _dumps(base)


@pytest.mark.parametrize("how", ["raises", "missing_engine"])
def test_NEGATIVE_a_read_fault_serves_unreadable_and_keeps_every_other_row(monkeypatch, quiet, how):
    if how == "raises":
        _stub(monkeypatch, entries=[_eod_entry("XE")], read_boom=True)
    else:
        monkeypatch.setitem(sys.modules, C.EOD_MODULE, types.SimpleNamespace())
    out = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    assert out["state"] == "ok" and _syms(out) == ["OMH", "NVDA", "MMM", "ZZT", "RON"]
    if how == "raises":
        assert out["eod"] == {"state": C.EOD_STATES[1], "n": 0, "keep_sessions": C.EOD_KEEP_SESSIONS,
                              "text": C.EOD_UNREADABLE_TEXT}
    else:
        assert out["eod"] is None                                       # not even the block → None, the board answers
    if how == "missing_engine":
        assert out["info"]["eod_text"] is None                          # the ⓘ line fails soft too
    _dumps(out)


def test_NEGATIVE_a_when_fault_keeps_the_row_in_auto(monkeypatch, quiet):
    _stub(monkeypatch, entries=[_eod_entry("XE")], when_boom=True)
    r = _rows(PL.build(FRI_IN, db=_board_db()))["XE"]
    assert r["org"]["group"] == "auto" and r["org"]["when"] is None and r["auto"]["why"] == C.EOD_WHY


def test_the_only_poll_carries_eod_rows(monkeypatch, quiet):
    _stub(monkeypatch, entries=[_eod_entry("XE")])
    out = PL.build(FRI_IN, db=_board_db(), only=["XE", "OMH", "NOPE"])
    assert _syms(out) == ["OMH", "XE"] and out["sections"] is None
    assert _rows(out)["XE"]["auto"]["why"] == C.EOD_WHY and _rows(out)["XE"]["org"] is None


def test_NEGATIVE_the_payload_is_nan_free_through_the_get_serializer(monkeypatch, quiet):
    _stub(monkeypatch, entries=[_eod_entry("XN", pct=float("nan")), _eod_entry("XI", pct=float("inf"))])
    db = _board_db()
    monkeypatch.setattr(CO, "_db", lambda: db)
    body, _gz = API._body(FRI_IN, None)

    def no_const(c):
        raise AssertionError("non-finite served: " + c)
    served = json.loads(body, parse_constant=no_const)
    rows = {r["symbol"]: r for r in served["rows"]}
    assert rows["XN"]["auto"]["why"] == C.EOD_WHY and rows["XN"]["auto"]["pct"] is None


def test_the_real_engine_words_serve_nan_free_and_the_when_line_is_the_chip(monkeypatch, quiet):
    real = importlib.import_module(C.EOD_MODULE)
    monkeypatch.setattr(real, "read", lambda cs, taken, session: (C.EOD_STATES[0],
                                                                  [_eod_entry("XE"), _eod_entry("XN", pct=float("nan"))]))
    out = PL.build(FRI_IN, db=_board_db())
    s = _dumps(out)
    assert "NaN" not in s and "Infinity" not in s
    rows = _rows(out)
    for sym in ("XE", "XN"):
        a = rows[sym]["auto"]
        assert a["why"] == C.EOD_WHY and rows[sym]["org"]["group"] == "auto"
        assert rows[sym]["org"]["when"]["text"] == a["reason_text"]
    assert out["info"]["eod_text"] == real.rules_line() and out["eod"]["state"] == "ok"
    assert "eod" not in [k["key"] for k in out["sections"]]
    assert C.EOD_WHY not in set(_all_keys(out["sections"]))


# ── sections.apply ───────────────────────────────────────────────────────────────────────────────────────────────
def test_sections_apply_uses_the_engine_when_line_and_groups_auto(monkeypatch, spies):
    _stub(monkeypatch)
    e = dict(_eod_entry("XE"), why=C.EOD_WHY, added_at=_u(4, 1))
    rows, secs = SE.apply([{"symbol": "XE"}], entries={"XE": e}, removed=[], his_added={}, session=SESS)
    assert rows[0]["org"]["group"] == "auto" and rows[0]["org"]["when"]["title"] == "W XE"
    assert [s["key"] for s in secs] == ["auto"]
    assert SE.group_of(e) == "auto"


def test_NEGATIVE_a_plain_auto_entry_never_calls_the_eod_when(monkeypatch, spies):
    eng = _stub(monkeypatch, when_boom=True)
    rows, _s = SE.apply([{"symbol": "ZZT"}], entries={"ZZT": _auto("ZZT", 7, 12)}, removed=[], his_added={},
                        session=SESS)
    assert rows[0]["org"]["when"]["text"] == "added premarket 07:12" and eng.calls == []


# ── the × route ──────────────────────────────────────────────────────────────────────────────────────────────────
def _client(monkeypatch, db):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)
    monkeypatch.setattr(CO, "_db", lambda: db)
    monkeypatch.setattr(CO, "loop_reads_soon", lambda now: True)
    monkeypatch.setattr(BLD, "session_of", lambda now: (S, True, True))
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


def _del(c, sym):
    return c.delete(C.API_PATH + "/symbols/" + sym, headers={"X-User-Email": OWNER}).json()


DISMISSED = {"state": "dismissed", "symbols": ["OMH"], "text": "🌆 dismissed"}


def test_delete_an_eod_only_name_answers_the_eod_dismissed(monkeypatch):
    eng = _stub(monkeypatch, served=("XE",), dismiss_ans=DISMISSED)
    c = _client(monkeypatch, fake_db(manual=["OMH"], auto=auto_doc()))
    out = _del(c, "xe")
    assert out == {"state": "dismissed", "symbols": ["OMH"], "symbol": "XE", "text": "🌆 dismissed"}
    assert ("dismiss", "xe", OWNER) in eng.calls


def test_delete_his_name_answers_the_store_and_the_eod_dismiss_still_ran(monkeypatch):
    eng = _stub(monkeypatch, dismiss_ans=DISMISSED)
    out = _del(_client(monkeypatch, fake_db(manual=["OMH", "NVDA"], auto=auto_doc())), "OMH")
    assert out["state"] == "removed" and out["symbols"] == ["NVDA"]
    assert any(c[0] == "dismiss" for c in eng.calls)


def test_NEGATIVE_a_raising_eod_dismiss_with_the_name_still_served_answers_error(monkeypatch):
    _stub(monkeypatch, served=("XE",), dismiss_boom=True)
    out = _del(_client(monkeypatch, fake_db(manual=["OMH"], auto=auto_doc())), "XE")
    assert out["state"] == "error" and out["symbol"] == "XE"
    assert set(out) == {"state", "symbols", "symbol", "text"} and out["text"] == PL.store_text("error", "XE")


def test_NEGATIVE_a_raising_eod_dismiss_on_a_name_not_served_keeps_the_old_answer(monkeypatch):
    _stub(monkeypatch, served=(), dismiss_boom=True)
    c = _client(monkeypatch, fake_db(manual=["OMH"], auto=auto_doc([entry("AUT")])))
    assert _del(c, "AUT")["state"] == "dismissed" and _del(c, "OMH")["state"] == "removed"


def test_precedence_auto_and_rules_dismissed_win_over_eod_dismissed(monkeypatch):
    _stub(monkeypatch, served=("AUT",), dismiss_ans=dict(DISMISSED, text="EOD"))
    db = fake_db(manual=["OMH"], auto=auto_doc([entry("AUT")]))
    c = _client(monkeypatch, db)
    out = _del(c, "AUT")
    assert out["state"] == "dismissed" and out["text"] != "EOD"            # 🤖 dismissed first
    monkeypatch.setattr(R, "dismiss", lambda s, by: {"state": "dismissed", "symbols": ["OMH"], "symbol": "RUL",
                                                     "text": "RULES"})
    assert _del(c, "RUL")["text"] == "RULES"                                # ✅ dismissed before 🌆 dismissed


def test_precedence_rules_error_wins_over_eod_error(monkeypatch):
    _stub(monkeypatch, served=("RUL",), dismiss_boom=True)
    c = _client(monkeypatch, fake_db(manual=["OMH"], auto=auto_doc()))
    monkeypatch.setattr(R, "dismiss", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(API, "_rules_error", lambda s: {"state": "error", "symbols": [], "symbol": "RUL",
                                                         "text": "RULES-ERR"})
    assert _del(c, "RUL")["text"] == "RULES-ERR"


def test_NEGATIVE_eod_off_never_calls_the_eod_dismiss(monkeypatch):
    eng = _stub(monkeypatch, served=("XE",), dismiss_ans=DISMISSED)
    monkeypatch.setattr(C, "EOD_ON", False)
    c = _client(monkeypatch, fake_db(manual=["OMH"], auto=auto_doc()))
    assert _del(c, "OMH")["state"] == "removed" and _del(c, "XE")["state"] != "dismissed"
    assert eng.calls == []


def test_the_wire_modules_name_the_engine_only_through_the_constant():
    import inspect
    for mod in (L, LV, PL, SE, API):
        src = inspect.getsource(mod)
        assert "import eodwatch" not in src and "from . import eodwatch" not in src, mod.__name__
        assert "C.EOD_MODULE" in src, mod.__name__


# ── ▶ Rules on a 🌆 name (refix 2026-11-30: run_rules.watch_names lists the 🌆 names LAST, while C.EOD_ON) ───────────
from chart_maps.gajjala import context as _RCX                                  # noqa: E402
from chart_maps.gajjala_watch import rest as _RWR                               # noqa: E402
from chart_maps.gajjala_watch import run_rules as RR                            # noqa: E402
from daytrading import data as _rdt                                             # noqa: E402
from sepa import volume_movers as _RVM                                          # noqa: E402
from tests.fixtures.gajjala import detector_frames as _RFX                      # noqa: E402
from tests.test_gajjala_run import NOW as RUN_NOW                               # noqa: E402
from tests.test_gajjala_watch_run_rules_2026_11_24 import SYM as RSYM, World as RunWorld, _read_doc as _run_doc  # noqa: E402


@pytest.fixture()
def run_world(monkeypatch):
    """run_rules' own isolation (memo / locks / breaker reset; no shares, no Massive, no day-cache write)."""
    RR._reset()
    monkeypatch.setattr(_RWR, "_BREAKER", None)
    monkeypatch.setattr(_RCX, "_default_massive_lookup", lambda s: None)
    for mod, fn in ((_RVM, "_shares_coll"), (_RVM, "_fetch_shares_status"), (_rdt, "_mongo_put_day"),
                    (_rdt, "_get_mongo_coll")):
        monkeypatch.setattr(mod, fn, lambda *a, _n=fn, **k: pytest.fail(f"{_n} was reached"))
    yield RunWorld(doc=_run_doc("AEHL", float_read=_RFX.float_read(3_000_000)))
    RR._reset()


def test_run_rules_lists_the_eod_names_last_and_a_eod_only_name_runs(run_world, monkeypatch):
    eng = _stub(monkeypatch, served=("AEHL",))
    assert RR.watch_names(run_world.db, RUN_NOW) == [RSYM, "AEHL"]
    assert ("current", PL.session_iso(RUN_NOW)) in eng.calls
    ans = run_world.run("aehl", now=RUN_NOW)
    assert ans["state"] in ("ok", "no_prints") and ans["state"] != "not_listed" and ans["symbol"] == "AEHL"


def test_run_rules_eod_name_already_his_is_listed_once(run_world, monkeypatch):
    _stub(monkeypatch, served=(RSYM.lower(), "AEHL"))
    assert RR.watch_names(run_world.db, RUN_NOW) == [RSYM, "AEHL"]


def test_NEGATIVE_run_rules_eod_off_keeps_a_eod_only_name_not_listed(run_world, monkeypatch):
    eng = _stub(monkeypatch, served=("AEHL",))
    monkeypatch.setattr(C, "EOD_ON", False)
    assert RR.watch_names(run_world.db, RUN_NOW) == [RSYM]
    ans = run_world.run("AEHL", now=RUN_NOW)
    assert ans["state"] == "not_listed" and ans["text"] == RR.NOT_LISTED_TEXT.format(sym="AEHL")
    assert eng.calls == [] and run_world.load.calls == []


def test_NEGATIVE_run_rules_a_raising_eod_engine_keeps_the_rest(run_world, monkeypatch):
    eng = _stub(monkeypatch, served=("AEHL",))
    eng.current_symbols = lambda cs, s: 1 / 0
    assert RR.watch_names(run_world.db, RUN_NOW) == [RSYM]
    assert run_world.run("AEHL", now=RUN_NOW)["state"] == "not_listed"
    assert run_world.run(RSYM, now=RUN_NOW)["state"] == "ok"
