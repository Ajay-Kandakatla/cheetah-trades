"""🌙 EOD potentials on the 👀 Watch — the WIRING (spec eodpot rev 2 §3.3 / §3.4, WP be-wire, 2026-12-02).

Ajay 2026-12-02, verbatim: "Can you add a tag or make the potentials to watch list EOD automatically..".

The engine (`chart_maps.gajjala_watch.eodpot`, WP be-engine) is reached ONLY through
`importlib.import_module(C.EODPOT_MODULE)` by loop / payload / api / rules_info, so every test here puts a recording stub
in sys.modules — except ONE [C3] test through the REAL engine (fake colls), with the session as a date and as its ISO
string, and the rules-panel test.

A LIST, not a seat. NEGATIVES: no 🌙 doc → zero keys move (deep-equal against the switch off); a 🌙 name on no section
creates NO row; a 🌙 name already served keeps its one row, its `auto`, `org.group`, `added_at` and position; the `only`
poll serves the row tag and nothing else; a raising read → the unreadable block, no tag, no ⓘ line; the loop's names,
frames, crosses and `latest` doc are byte-equal with the 🌙 step on and off; a raising 🌙 step leaves 🤖 / ✅ / 🌆 intact; the
× answer is byte-equal whatever the 🌙 dismiss answers (or raises); switch off → never called.
"""
from __future__ import annotations

import copy
import importlib
import inspect
import json
import sys
import types
from datetime import date, datetime

import pytest

from chart_maps.gajjala_watch import api as API
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import loop as L
from chart_maps.gajjala_watch import payload as PL
from tests.test_gajjala_watch_api_2026_11_15 import FRI_IN, SESSION
from tests.test_gajjala_watch_auto_2026_11_17 import auto_doc, entry, fake_db
from tests.test_gajjala_watch_build_2026_11_15 import S, at
from tests.test_gajjala_watch_eodwatch_wire_2026_11_30 import (OWNER, StubEod, _board_db, _client, _del, _dumps,
                                                               _eod_entry, _loop_env, _quiet_broker, _rows, _rule)
from tests.test_gajjala_watch_newest_2026_11_19 import _syms, board  # noqa: F401 — `board` is a fixture
from tests.test_gajjala_watch_sections_2026_11_22 import SESS, _auto, spies  # noqa: F401 — `spies` too

B_ISO = "2026-11-12"                                            # the session before FRI_IN's (Thu)


# ── a recording stub of the 🌙 engine (the seams be-wire codes against, spec §3.2) ──────────────────────────────────
class StubPot:
    def __init__(self, *, entries=(), state=None, judged=None, base=B_ISO, read_boom=False, step_boom=False,
                 tag_boom=False, dismiss_ans=None, dismiss_boom=False, line="POT-LINE"):
        self.entries = [dict(e) for e in entries]
        self.state = C.EODPOT_STATES[0] if state is None else state
        self.judged, self.base = judged, base
        self.read_boom, self.step_boom, self.tag_boom = read_boom, step_boom, tag_boom
        self.dismiss_ans, self.dismiss_boom, self.line = dismiss_ans, dismiss_boom, line
        self.calls: list = []

    def read(self, cs, session):
        self.calls.append(("read", session))
        if self.read_boom:
            raise RuntimeError("eodpot doc down")
        if self.state != C.EODPOT_STATES[0]:
            return self.state, [], None, None
        return self.state, [dict(e) for e in self.entries], self.judged, self.base

    def tag_block(self, e):
        if self.tag_boom:
            raise RuntimeError("tag down")
        return {"text": "🌙 11-12", "title": "T " + e["symbol"], "live": bool(e.get("live"))}

    def board_block(self, state, entries, judged, base_iso):
        if state == C.EODPOT_STATES[2]:
            return None
        if state == C.EODPOT_STATES[1]:
            return {"state": C.EODPOT_STATES[1], "text": C.EODPOT_UNREADABLE_TEXT}
        if judged is None and not entries:
            return None
        sk = (judged or {}).get(base_iso, {}).get("skipped") or {}
        return {"state": C.EODPOT_STATES[0], "base": base_iso, "lead": C.EODPOT_GLYPH, "title": "🌙 · %d" % len(entries),
                "n": len(entries), "items": [{"symbol": e["symbol"]} for e in entries],
                "skipped_text": ("Not shown: " + ", ".join(sum(sk.values(), []))) if any(sk.values()) else None}

    def rules_line(self):
        return self.line

    def step(self, now, session, *, db=None, dry=False):
        self.calls.append(("step", {"session": session, "dry": dry}))
        if self.step_boom:
            raise RuntimeError("eodpot step down")
        out = {"n": len(self.entries), "judged": B_ISO, "kept": [e["symbol"] for e in self.entries], "removed": [],
               "reason": None, "changed": True}
        if dry:
            out["writes"] = [{"_id": C.EODPOT_DOC_ID}]
        return out

    def dismiss(self, symbol, *, by, db=None, now=None):
        self.calls.append(("dismiss", symbol, by))
        if self.dismiss_boom:
            raise RuntimeError("eodpot dismiss down")
        if self.dismiss_ans is not None:
            return dict(self.dismiss_ans, symbol=symbol.upper())
        return {"state": "absent", "symbol": symbol.upper()}


def _pot(monkeypatch, **kw) -> StubPot:
    eng = StubPot(**kw)
    monkeypatch.setitem(sys.modules, C.EODPOT_MODULE, eng)
    return eng


def _pe(sym, *, live=True):
    """One stored 🌙 entry of SESSION (spec §3.2.6 fields the wire reads: symbol, live)."""
    return {"symbol": sym, "session": SESSION, "base_date": B_ISO, "setup": "kiss_fly", "setups": ["kiss_fly"],
            "kind": "armed" if live else None, "live": live, "at_et": "19:56", "trigger": 2.0, "stop": 1.5,
            "plan": "ok", "url": None, "source": "gajjala", "added_at": datetime(2026, 11, 13, 9, 1)}


def _judged(**skipped):
    return {B_ISO: {"at": datetime(2026, 11, 13, 9, 1), "reading": C.EODPOT_READING, "floor": None, "n_docs": 3,
                    "n_names": 3, "n_kept": 0, "skipped": dict(skipped)}}


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(C, "EOD_ON", True)
    monkeypatch.setattr(C, "EODPOT_ON", True)


@pytest.fixture()
def quiet(monkeypatch, board, spies):
    monkeypatch.setattr(PL, "_tags_section", lambda names, s, t: {})
    monkeypatch.setattr(PL, "_float_section", lambda names, s, now, tags: {})
    monkeypatch.setattr(PL, "_levels_section", lambda *a, **k: {})
    monkeypatch.setattr(PL, "_broker_section", _quiet_broker)
    return board


def _strip_pot(out):
    """The payload with every 🌙 key removed (the row tag, the board block, the ⓘ line) and the clocked `pass` dropped."""
    o = copy.deepcopy(out)
    o.pop("pass", None)
    o.pop("eodpot", None)
    o["info"].pop("eodpot_text", None)
    for r in o.get("rows") or []:
        r.pop("eodpot", None)
    return o


# ── the seams ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_seams_are_the_named_constants():
    assert C.EODPOT_MODULE == "chart_maps.gajjala_watch.eodpot" and C.EODPOT_DOC_ID == "eodpot"
    assert set(C.EODPOT_OUT_KEYS) == {"n", "judged", "kept", "removed", "reason"}
    assert C.EODPOT_STATES == ("ok", "unreadable", "off")
    assert C.SECTION_KEYS == ("yours", "aplus", "auto", "rules", "sissr")     # NO 🌙 section


# ── the payload ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_eodpot_doc_moves_zero_keys(monkeypatch, quiet):
    _stub = StubEod(entries=[_eod_entry("XE")])
    monkeypatch.setitem(sys.modules, C.EOD_MODULE, _stub)
    eng = _pot(monkeypatch)                                                  # ok, nothing judged, no entry
    on = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    assert ("read", PL._session_of(FRI_IN)[0]) in eng.calls
    assert "eodpot" not in on and "eodpot_text" not in on["info"]
    assert not any("eodpot" in r for r in on["rows"])
    monkeypatch.setattr(C, "EODPOT_ON", False)
    monkeypatch.setattr(PL, "eodpot_section", lambda *a, **k: pytest.fail("off → never called"))
    off = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    for o in (on, off):
        o.pop("pass", None)
    assert _dumps(on) == _dumps(off)                                        # the golden diff is ZERO keys


def _six_db():
    """👤 OMH · 🎯 APL (A+ seat) · 🤖 MMM · ✅ RON · ⛔🩳🔒 RSI — and 🌆 XE through the 🌆 stub."""
    db = _board_db([_rule("RON"), dict(_rule("RSI", 9, 40), kind=C.RULES_KINDS[2])],
                   autos=[_auto("MMM", 10, 42), _auto("APL", 9, 31, why=C.AUTO_APLUS_WHY)], his=("OMH",))
    return db


def test_a_served_name_keeps_its_one_row_and_gains_only_the_tag(monkeypatch, quiet):
    monkeypatch.setitem(sys.modules, C.EOD_MODULE, StubEod(entries=[_eod_entry("XE")]))
    _pot(monkeypatch)
    plain = PL.build(FRI_IN, db=_six_db())
    names = ["omh", "APL", "MMM", "XE", "RON", "RSI"]
    _pot(monkeypatch, entries=[_pe(s) for s in names], judged=_judged())
    out = PL.build(FRI_IN, db=_six_db())
    assert _syms(out) == _syms(plain) and len(_syms(out)) == len(set(_syms(out)))
    groups = {r["symbol"]: (r.get("org") or {}).get("group") for r in out["rows"]}
    assert {groups[s] for s in ("OMH", "APL", "MMM", "XE", "RON", "RSI")} == {"yours", "aplus", "auto", "rules", "sissr"}
    rows, prow = _rows(out), _rows(plain)
    for s in ("OMH", "APL", "MMM", "XE", "RON", "RSI"):
        assert rows[s]["eodpot"] == {"text": "🌙 11-12", "title": "T " + s.lower() if s == "OMH" else "T " + s,
                                     "live": True}
        assert rows[s]["auto"] == prow[s]["auto"] and rows[s]["org"] == prow[s]["org"]
        assert rows[s]["added_at"] == prow[s]["added_at"]
    assert _dumps(_strip_pot(out)) == _dumps(_strip_pot(plain))
    assert out["eodpot"]["n"] == 6 and out["info"]["eodpot_text"] == "POT-LINE"
    assert "eodpot" not in plain and not any("eodpot" in r for r in plain["rows"])


@pytest.mark.parametrize("n", [1, 30])
def test_NEGATIVE_a_name_on_no_section_creates_no_row(monkeypatch, quiet, n):
    _pot(monkeypatch)
    plain = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    names = ["ZQ%02d" % i for i in range(n)]
    _pot(monkeypatch, entries=[_pe(s) for s in names], judged=_judged())
    out = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    assert _syms(out) == _syms(plain) and not set(names) & set(_syms(out))
    assert [i["symbol"] for i in out["eodpot"]["items"]] == names            # the strip only
    assert out["sections"] == plain["sections"] and out["auto"] == plain["auto"] and out["rules"] == plain["rules"]
    assert not any("eodpot" in r for r in out["rows"])
    assert _dumps(_strip_pot(out)) == _dumps(_strip_pot(plain))


def test_the_only_poll_tags_the_row_and_serves_no_block(monkeypatch, quiet):
    _pot(monkeypatch, entries=[_pe("OMH"), _pe("ZQ1")], judged=_judged())
    out = PL.build(FRI_IN, db=_board_db(), only=["OMH", "NVDA"])
    assert "eodpot" not in out and "eodpot_text" not in out["info"]
    rows = _rows(out)
    assert rows["OMH"]["eodpot"]["text"] == "🌙 11-12" and "eodpot" not in rows["NVDA"]
    assert _syms(out) == ["OMH", "NVDA"]


def test_NEGATIVE_a_read_fault_serves_unreadable_no_tag_no_line(monkeypatch, quiet):
    _pot(monkeypatch)
    plain = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    _pot(monkeypatch, entries=[_pe("OMH")], judged=_judged(), read_boom=True)
    out = PL.build(FRI_IN, db=_board_db([_rule("RON")]))
    assert out["state"] == "ok" and out["eodpot"] == {"state": C.EODPOT_STATES[1], "text": C.EODPOT_UNREADABLE_TEXT}
    assert "eodpot_text" not in out["info"] and not any("eodpot" in r for r in out["rows"])
    assert _dumps(_strip_pot(out)) == _dumps(_strip_pot(plain))


def test_NEGATIVE_a_tag_fault_drops_every_tag_and_serves_unreadable(monkeypatch, quiet):
    _pot(monkeypatch, entries=[_pe("OMH")], judged=_judged(), tag_boom=True)
    out = PL.build(FRI_IN, db=_board_db())
    assert out["eodpot"]["state"] == C.EODPOT_STATES[1] and not any("eodpot" in r for r in out["rows"])


def test_NEGATIVE_an_import_fault_answers_without_the_key(monkeypatch, quiet):
    _pot(monkeypatch)
    plain = PL.build(FRI_IN, db=_board_db())
    monkeypatch.setitem(sys.modules, C.EODPOT_MODULE, types.SimpleNamespace())
    out = PL.build(FRI_IN, db=_board_db())
    assert out["state"] == "ok" and "eodpot" not in out and "eodpot_text" not in out["info"]
    assert _dumps(_strip_pot(out)) == _dumps(_strip_pot(plain))


def test_judged_with_zero_entries_serves_the_block_and_the_line(monkeypatch, quiet):
    _pot(monkeypatch, judged=_judged(not_eligible=["MRM"]))
    out = PL.build(FRI_IN, db=_board_db())
    assert out["eodpot"]["items"] == [] and out["eodpot"]["skipped_text"] == "Not shown: MRM"
    assert out["info"]["eodpot_text"] == "POT-LINE" and not any("eodpot" in r for r in out["rows"])


def test_NEGATIVE_a_rule_line_fault_keeps_the_block_and_drops_only_the_line(monkeypatch, quiet):
    eng = _pot(monkeypatch, entries=[_pe("OMH")], judged=_judged())
    eng.rules_line = lambda: 1 / 0
    out = PL.build(FRI_IN, db=_board_db())
    assert out["eodpot"]["n"] == 1 and "eodpot_text" not in out["info"] and "eodpot" in _rows(out)["OMH"]


def test_NEGATIVE_info_gains_no_always_present_key(monkeypatch):
    _pot(monkeypatch)
    assert not any("eodpot" in k for k in PL.info())


def test_NEGATIVE_payload_never_assigns_auto_from_a_pot_value():
    src = inspect.getsource(PL._build)
    assert 'r["eodpot"] = t' in src
    for bad in ('r["auto"] = ep_', 'r["auto"] = t', "ep_tags[", 'every = ' + "ep_"):
        assert bad not in src, bad
    assert "ep_" not in src.split("every = ", 1)[1].split("\n", 1)[0]       # `every` never takes a 🌙 name


# ── [C3] ONE test through the REAL engine (no stub) ──────────────────────────────────────────────────────────────
def test_real_engine_tags_the_row_for_a_date_and_an_iso_session(monkeypatch, quiet):
    real = importlib.import_module(C.EODPOT_MODULE)
    assert not isinstance(real, StubPot)
    db = _board_db()
    nothing = PL.build(FRI_IN, db=db)                                        # no 🌙 doc → zero keys
    assert "eodpot" not in nothing and not any("eodpot" in r for r in nothing["rows"])
    db[C.COLL_LIST].docs[C.EODPOT_DOC_ID] = {"_id": C.EODPOT_DOC_ID, "rev": 1, "entries": [_pe("OMH")],
                                             "judged": _judged(), "removed": [], "dismissed": []}
    cs = CO.colls(db)
    for sess in (SESS, SESSION):                                             # a date AND its ISO string
        tags, blk = PL.eodpot_section(cs, sess, FRI_IN)
        assert set(tags) == {CO.fold("OMH")} and tags[CO.fold("OMH")] == real.tag_block(_pe("OMH")), sess
        assert blk["state"] == C.EODPOT_STATES[0] and [i["symbol"] for i in blk["items"]] == ["OMH"], sess
    assert isinstance(PL._session_of(FRI_IN)[0], (date, str))               # _build's own shape is one of the two
    out = PL.build(FRI_IN, db=db)
    assert _rows(out)["OMH"]["eodpot"] == real.tag_block(_pe("OMH")) and "eodpot" not in _rows(out)["NVDA"]
    assert out["eodpot"]["n"] == 1 and out["info"]["eodpot_text"] == real.rules_line()
    assert _syms(out) == _syms(nothing)
    json.dumps(out, ensure_ascii=False, allow_nan=False, default=str)


# ── the loop ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _loop_run(monkeypatch, *, pot_on=True, **kw):
    calls, pushed, order = _loop_env(monkeypatch)
    eod = StubEod(served=("XE",))
    eod_step = eod.step

    def es(*a, **k):
        order.append("eod")
        return eod_step(*a, **k)
    eod.step = es
    monkeypatch.setitem(sys.modules, C.EOD_MODULE, eod)
    pot = _pot(monkeypatch, entries=[_pe("ZQ1"), _pe("OMH")], **kw)
    pot_step = pot.step

    def ps(*a, **k):
        order.append("eodpot")
        return pot_step(*a, **k)
    pot.step = ps
    monkeypatch.setattr(C, "EODPOT_ON", pot_on)
    db = fake_db(manual=["OMH"])
    out = L.run_iteration(at(S, 10, 6, 30), db=db, deps=L.Deps(load_day=lambda *a, **k: None))
    return out, db, calls, pushed, order, pot


def test_loop_runs_the_pot_step_after_eod_and_serves_its_keys(monkeypatch):
    out, db, calls, pushed, order, pot = _loop_run(monkeypatch)
    assert order == ["auto", "rules", "eod", "eodpot"]
    assert set(out["eodpot"]) == set(C.EODPOT_OUT_KEYS) and out["eodpot"]["kept"] == ["ZQ1", "OMH"]
    assert ("step", {"session": S, "dry": False}) in pot.calls
    assert "eodpot" not in db[C.COLL_STATE].docs[C.STATE_LATEST_ID]
    assert calls == [["OMH", "XA1", "XR", "XE"]]                                # ZQ1 never read


def test_NEGATIVE_the_pot_step_adds_no_name_to_the_minute(monkeypatch):
    on = _loop_run(monkeypatch)
    with monkeypatch.context() as m:
        off = _loop_run(m, pot_on=False)
    o_on, db_on, calls_on, pushed_on, _ord, _p = on
    o_off, db_off, calls_off, pushed_off, ord_off, pot_off = off
    assert calls_on == calls_off and pushed_on == pushed_off
    assert o_on["n_names"] == o_off["n_names"] == 4
    assert db_on[C.COLL_STATE].docs[C.STATE_LATEST_ID] == db_off[C.COLL_STATE].docs[C.STATE_LATEST_ID]
    assert db_on[C.COLL_TILES].docs.keys() == db_off[C.COLL_TILES].docs.keys()
    assert o_on["auto"] == o_off["auto"] and o_on["rules"] == o_off["rules"] and o_on["eod"] == o_off["eod"]
    assert "eodpot" not in ord_off and pot_off.calls == [] and o_off["eodpot"]["reason"] == "off"


def test_NEGATIVE_a_raising_pot_step_leaves_auto_rules_eod_intact(monkeypatch):
    on = _loop_run(monkeypatch)[0]
    with monkeypatch.context() as m:
        boom, _db, calls, pushed, _o, _p = _loop_run(m, step_boom=True)
    assert boom["ran"] and boom["eodpot"]["reason"] == "error" and set(boom["eodpot"]) == set(C.EODPOT_OUT_KEYS)
    assert boom["auto"] == on["auto"] and boom["rules"] == on["rules"] and boom["eod"] == on["eod"]
    assert calls == [["OMH", "XA1", "XR", "XE"]] and pushed == [["OMH"]]


def test_NEGATIVE_a_missing_pot_engine_leaves_the_minute_intact(monkeypatch):
    calls, _p, _o = _loop_env(monkeypatch)
    monkeypatch.setitem(sys.modules, C.EOD_MODULE, StubEod(served=("XE",)))
    monkeypatch.setitem(sys.modules, C.EODPOT_MODULE, types.SimpleNamespace())
    out = L.run_iteration(at(S, 10, 6, 30), db=fake_db(manual=["OMH"]), deps=L.Deps(load_day=lambda *a, **k: None))
    assert out["ran"] and out["eodpot"]["reason"] == "error" and calls == [["OMH", "XA1", "XR", "XE"]]


def test_NEGATIVE_the_stub_symbols_run_never_calls_the_pot_step(monkeypatch):
    calls, _p, _o = _loop_env(monkeypatch)
    monkeypatch.setitem(sys.modules, C.EOD_MODULE, StubEod(served=("XE",)))
    pot = _pot(monkeypatch, entries=[_pe("ZQ1")])
    out = L.run_iteration(at(S, 10, 6, 30), db=fake_db(), deps=L.dry_deps(), dry=True, symbols=["OMH"])
    assert calls == [["OMH"]] and out["eodpot"]["reason"] == "stub" and pot.calls == []


def test_dry_carries_the_pot_writes(monkeypatch):
    _loop_env(monkeypatch)
    monkeypatch.setitem(sys.modules, C.EOD_MODULE, StubEod(served=("XE",)))
    pot = _pot(monkeypatch, entries=[_pe("ZQ1")])
    out = L.run_iteration(at(S, 10, 6, 30), db=fake_db(manual=["OMH"]), deps=L.dry_deps(), dry=True)
    assert out["eodpot"]["writes"] == [{"_id": C.EODPOT_DOC_ID}] and ("step", {"session": S, "dry": True}) in pot.calls


def test_NEGATIVE_loop_source_keeps_the_hold_line_and_takes_no_pot_names():
    src = inspect.getsource(L)
    assert "hold_k |= {CO.fold(s) for s in eod_syms}" in src
    assert "eodpot_syms" not in src
    assert "_eodpot_mod().current_symbols" not in src and "_eodpot_mod().step" in src
    it = inspect.getsource(L.run_iteration)
    syms_line = [ln for ln in it.splitlines() if ln.strip().startswith("syms = ")]
    assert syms_line and all("eodpot" not in ln and "ep_" not in ln for ln in syms_line)


# ── the × route ──────────────────────────────────────────────────────────────────────────────────────────────────
DISMISSED = {"state": "dismissed", "symbols": ["OMH"], "text": "🌆 dismissed"}


def _scenarios():
    """The 11-30 × precedence cases, each a (setup, [symbols to ×]) on a fresh db."""
    return {
        "eod_only_dismissed": (dict(served=("XE",), dismiss_ans=DISMISSED), lambda: fake_db(manual=["OMH"],
                                                                                             auto=auto_doc()), ["xe"]),
        "his_removed": (dict(dismiss_ans=DISMISSED), lambda: fake_db(manual=["OMH", "NVDA"], auto=auto_doc()), ["OMH"]),
        "eod_boom_served": (dict(served=("XE",), dismiss_boom=True),
                            lambda: fake_db(manual=["OMH"], auto=auto_doc()), ["XE"]),
        "eod_boom_not_served": (dict(served=(), dismiss_boom=True),
                                lambda: fake_db(manual=["OMH"], auto=auto_doc([entry("AUT")])), ["AUT", "OMH"]),
        "auto_wins": (dict(served=("AUT",), dismiss_ans=dict(DISMISSED, text="EOD")),
                      lambda: fake_db(manual=["OMH"], auto=auto_doc([entry("AUT")])), ["AUT", "NOPE"]),
    }


def _answers(monkeypatch, case, pot_kw, *, pot_on):
    kw, mkdb, syms = _scenarios()[case]
    with monkeypatch.context() as m:
        m.setitem(sys.modules, C.EOD_MODULE, StubEod(**kw))
        pot = StubPot(**pot_kw)
        m.setitem(sys.modules, C.EODPOT_MODULE, pot)
        m.setattr(C, "EODPOT_ON", pot_on)
        c = _client(m, mkdb())
        return [_del(c, s) for s in syms], pot


POT_MODES = {"dismissed": dict(dismiss_ans={"state": "dismissed", "symbols": [], "text": "🌙 x"}),
             "absent": dict(dismiss_ans={"state": "absent", "symbols": [], "text": "🌙 a"}),
             "error": dict(dismiss_ans={"state": "error", "symbols": [], "text": "🌙 e"}),
             "raises": dict(dismiss_boom=True)}


@pytest.mark.parametrize("case", list(_scenarios()))
@pytest.mark.parametrize("mode", list(POT_MODES))
def test_NEGATIVE_the_answer_is_byte_equal_whatever_the_pot_dismiss_says(monkeypatch, case, mode):
    base, off_pot = _answers(monkeypatch, case, POT_MODES[mode], pot_on=False)
    got, pot = _answers(monkeypatch, case, POT_MODES[mode], pot_on=True)
    assert json.dumps(got, sort_keys=True) == json.dumps(base, sort_keys=True)
    assert off_pot.calls == []                                                 # switch off → never called
    syms = _scenarios()[case][2]
    assert [c for c in pot.calls if c[0] == "dismiss"] == [("dismiss", s, OWNER) for s in syms]   # once per ×


def test_the_wire_modules_name_the_pot_engine_only_through_the_constant():
    from supply_demand import rules_info as RI
    for mod in (L, PL, API, RI):
        src = inspect.getsource(mod)
        assert "import eodpot" not in src and "from . import eodpot" not in src, mod.__name__
        assert "EODPOT_MODULE" in src, mod.__name__


# ── the ⓘ Rules panel ────────────────────────────────────────────────────────────────────────────────────────────
def test_the_rules_panel_carries_the_pot_clause_after_the_eod_clause(monkeypatch):
    from supply_demand import rules_info as RI
    real = importlib.import_module(C.EODPOT_MODULE)
    line = real.rules_line()
    assert line and RI._gg_watch_eodpot_clause() == " " + line
    note = RI._gajjala_section()["note"]
    assert line in note
    eod = RI._gg_watch_eod_clause().strip()
    if eod:
        assert note.index(eod) < note.index(line)


def test_NEGATIVE_the_pot_clause_is_empty_off_and_on_a_fault(monkeypatch):
    from supply_demand import rules_info as RI
    real = importlib.import_module(C.EODPOT_MODULE)
    line = real.rules_line()
    monkeypatch.setattr(C, "EODPOT_ON", False)
    assert RI._gg_watch_eodpot_clause() == "" and line not in RI._gajjala_section()["note"]
    monkeypatch.setattr(C, "EODPOT_ON", True)
    monkeypatch.setattr(real, "rules_line", lambda: 1 / 0)
    assert RI._gg_watch_eodpot_clause() == ""
    monkeypatch.setitem(sys.modules, C.EODPOT_MODULE, types.SimpleNamespace())
    assert RI._gg_watch_eodpot_clause() == ""
