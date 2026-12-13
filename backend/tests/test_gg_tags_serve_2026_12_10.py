"""🏷 GG tape + premarket tags — serve.py + api.py (spec tapetags §3.6; tapetap rev 2 §3.4, package be-on-tap,
2026-12-10).

Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags". His pick 2026-12-10:
"🅿️ now, tape on tap" — the batched body is 🅿️ ONLY; the tape tags are built by `read_body` / `tape_block` from a read
made on tap (on_tap.py, tested in test_gg_tags_on_tap_2026_12_10.py).

The store (be-pass) and the 🅿️ words (be-pm) are FAKED through their §3 signatures (sys.modules); `runner.enabled` and
`tape_read.QF` are the real ones when they are on the branch, else a stub of the same one line. conftest ASSIGNS the
switch "off" for the session, so this file sets it "on" itself (autouse). Nothing here reads Mongo or fetches.

Golden: tests/fixtures/gg_tags/tape_tags_payload_2026_12_10.json (🅿️ only, the same eight symbols) — rewrite it ONLY
on purpose with GG_TAGS_GOLDEN_WRITE=1. The stored docs below still hold old tape state (read / cursor / fails) on
purpose: none of it may reach a served row.
"""
from __future__ import annotations

import asyncio
import copy
import json
import math
import os
import re
import sys
import types
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import serve as SV
from orderflow import tape as TP

ET = ZoneInfo("America/New_York")
GOLDEN = Path(__file__).resolve().parent / "fixtures" / "gg_tags" / "tape_tags_payload_2026_12_10.json"
PKG = "chart_maps.gg_tags."
BWORD = re.compile("bo" + "un" + "ce", re.I)
MEASURED = ["MEASURED LINE ONE (test fake)", "MEASURED LINE TWO (test fake)"]


def et(y, mo, d, h, mi, s=0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=ET).astimezone(timezone.utc)


NOW_LIVE = et(2026, 12, 10, 10, 7)


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _real_or_stub(name: str, stub):
    try:
        __import__(PKG + name)
        return sys.modules[PKG + name]
    except ImportError:
        return stub


def _runner_stub():
    m = types.ModuleType(PKG + "runner")
    m.enabled = lambda: os.environ.get(C.ENV_SWITCH, "on").strip().lower() != "off"
    return m


def _tape_read_stub():
    from orderflow import qqq_flow
    m = types.ModuleType(PKG + "tape_read")
    m.QF = qqq_flow
    return m


def _pm_fake():
    """pm_text per spec §3.3 (the edges), measured_lines fixed — the golden never moves with be-pm's JSON."""
    m = types.ModuleType(PKG + "pm")

    def pm_text(pct):
        p = float(pct)
        if not math.isfinite(p) or p < 0:
            raise ValueError("pct")
        g = C.GLYPH["pm"]
        if p >= 99.5:
            return f"{g} ×{p / 100:.1f}"
        if p >= 9.95:
            return f"{g} {p:.0f}%"
        if p >= 0.05:
            return f"{g} {p:.1f}%"
        return f"{g} <0.1%"

    m.pm_text = pm_text
    m.measured_lines = lambda: list(MEASURED)
    return m


class FakeStore(types.ModuleType):
    def __init__(self, docs: dict, pass_doc, raise_on=None):
        super().__init__(PKG + "store")
        self.docs, self.pass_doc, self.raise_on = docs, pass_doc, raise_on
        self.calls = []

    def served(self, db, session_iso, names):
        self.calls.append(("served", session_iso, list(names)))
        if self.raise_on == "served":
            raise RuntimeError("store down")
        return {s.upper(): copy.deepcopy(self.docs[s.upper()]) for s in names if s.upper() in self.docs}

    def read_pass(self, db):
        self.calls.append(("read_pass",))
        if self.raise_on == "read_pass":
            raise RuntimeError("store down")
        return copy.deepcopy(self.pass_doc)


DB = object()


@pytest.fixture(autouse=True)
def _switch_on(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "on")


@pytest.fixture
def install(monkeypatch):
    monkeypatch.setitem(sys.modules, PKG + "pm", _pm_fake())
    monkeypatch.setitem(sys.modules, PKG + "runner", _real_or_stub("runner", _runner_stub()))
    monkeypatch.setitem(sys.modules, PKG + "tape_read", _real_or_stub("tape_read", _tape_read_stub()))

    def go(docs, pass_doc, raise_on=None):
        st = FakeStore(docs, pass_doc, raise_on)
        monkeypatch.setitem(sys.modules, PKG + "store", st)
        return st
    return go


# ── stored docs (the be-pass shapes, §3.4) ───────────────────────────────────────────────────────────────────────────
def _read(as_of, buy_share, delta, late, word_i, **kw):
    from orderflow import qqq_flow as QF
    ctl = TP.control_read(delta, late, 100.0 * delta / 2_410_900, TP.LATE_WINDOW_MIN, n_trades=24640)
    r = {"state": "ok", "as_of": as_of, "n": 24640, "rule": C.RULE, "buy_share": buy_share, "delta_sh": delta,
         "delta_pct": round(100.0 * delta / 2_410_900, 2), "volume_sh": 2_410_900, "late_delta_sh": late,
         "late_basis": "5-minute buckets", "word": QF.READ_WORDS[word_i], "headline": ctl["headline"],
         "detail": ctl["detail"],
         "blocks": {"n": 0, "buy_usd": 0, "sell_usd": 0, "net_usd": 0, "unsided_usd": 0},
         "dark_pct": None, "retail_pct": None, "retail_prints": 0,
         "bursts": {"buy": 0, "sell": 0, "last": None}, "price": 2.41, "low": 2.05}
    r.update(kw)
    return r


def _pm(pct, final=True, as_of=None):
    return {"pct": pct, "x": pct / 100 if pct >= 99.5 else None, "volume": 1_206_000, "of": "float",
            "float_text": "Float 3.0M", "float_as_of": "2026-12-10", "src": "pass",
            "as_of": as_of or et(2026, 12, 10, 10, 6), "final": final}


def _doc(sym, cursor, read=None, pm=None, pm_why=None, fails=None, read_at=None):
    d = {"symbol": sym, "cursor": cursor, "fails": fails or {"n": 0}, "pm_at": et(2026, 12, 10, 10, 6)}
    if read is not None:
        d["read"] = read
        d["read_at"] = read_at or et(2026, 12, 10, 10, 1, 30)
    if pm is not None:
        d["pm"] = pm
    if pm_why is not None:
        d["pm_why"] = pm_why
    return d


def live_docs() -> dict:
    burst_last = {"date_et": "2026-12-10", "time_et": "09:52:10", "side": "buy", "dollars": 284200.0, "volume": 118000,
                  "n_trades": 41, "price": 2.41}
    return {
        "CODX": _doc("CODX", "10:00", pm=_pm(40.2), read=_read(
            "10:00", 46.2, -152_400, -12_100, 1,
            blocks={"n": 12, "buy_usd": 412_000, "sell_usd": 380_500, "net_usd": 31_500, "unsided_usd": 96_000},
            dark_pct=58.2, retail_pct=9.1, retail_prints=2140,
            bursts={"buy": 2, "sell": 1, "last": burst_last})),
        "PMONLY": _doc("PMONLY", "10:00", pm=_pm(6.6), read={"state": "no_prints"}),
        "TAPEONLY": _doc("TAPEONLY", "10:00", pm_why="no_float",
                         read=_read("10:00", 61.0, 220_500, 8_000, 0, dark_pct=58.2)),
        "STALE": _doc("STALE", "09:55", pm=_pm(12.0), read=_read("09:55", 52.0, 4_000, -900, 2, dark_pct=58.2),
                      read_at=et(2026, 12, 10, 9, 56)),
        "PENNY": _doc("PENNY", "10:00", pm=_pm(250.0), read=_read(
            "10:00", 49.0, -31_000, 2_200, 2, price=0.62, low=0.58, dark_pct=67.9, retail_why="under_1",
            blocks={"n": 2775, "buy_usd": 1_204_000, "sell_usd": 1_188_000, "net_usd": 16_000, "unsided_usd": 7_000})),
        "CATCH": _doc("CATCH", "07:30", pm=_pm(3.1)),
        "FAILED": _doc("FAILED", "09:30", pm_why="no_volume", fails={"n": 1, "last_at": et(2026, 12, 10, 10, 6),
                                                                     "last_why": "rate_limited"}),
        "THIN": _doc("THIN", "10:00", pm=_pm(0.04), read={"state": "thin", "n": 12}),
    }


def live_pass() -> dict:
    return {"_id": C.PASS_DOC_ID, "at": et(2026, 12, 10, 10, 6), "session": "2026-12-10", "target": "10:00",
            "state": "ok", "names": 97, "capped": 0, "behind": 3,
            "faults": {"rate_limited": 1, "truncated": 0, "error": 0, "bad": 0, "lost": 0}, "wall_s": 11.24}


LIVE_SYMS = "CODX,PMONLY,TAPEONLY,STALE,PENNY,CATCH,FAILED,THIN"


def close_docs() -> dict:
    return {
        "CODX": _doc("CODX", "20:00", pm=_pm(40.2), read=_read("20:00", 47.9, -98_000, 1_500, 2, dark_pct=61.0),
                     read_at=et(2026, 12, 10, 20, 1)),
        "LATE": _doc("LATE", "19:40", pm=_pm(14.0), read=_read("19:40", 55.0, 12_000, 600, 0, dark_pct=44.4),
                     read_at=et(2026, 12, 10, 19, 41)),
    }


def close_pass() -> dict:
    p = live_pass()
    p.update({"at": et(2026, 12, 10, 20, 1), "target": "20:00", "behind": 1})
    return p


def build_golden(install) -> dict:
    install(live_docs(), live_pass())
    live = SV.payload(LIVE_SYMS, now=NOW_LIVE, db=DB)
    install(close_docs(), close_pass())
    after = SV.payload("CODX,LATE", now=et(2026, 12, 10, 21, 0), db=DB)
    return {"live": live, "after_close": after}


def strings(o) -> list:
    return list(SV.iter_strings(o))


# ── golden (🅿️ only) ────────────────────────────────────────────────────────────────────────────────────────────────
def test_golden_payload(install):
    got = build_golden(install)
    if os.environ.get("GG_TAGS_GOLDEN_WRITE") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(json.dumps(got, allow_nan=False)) == json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_golden_holds_the_eight_symbols_pm_only():
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert list(g["live"]["rows"]) == LIVE_SYMS.split(",")
    for p in g.values():
        for row in p["rows"].values():
            assert set(row) in ({"pm"}, {"pm_why"})


def test_payload_top_keys_exact_and_values(install):
    install(live_docs(), live_pass())
    p = SV.payload(LIVE_SYMS, now=NOW_LIVE, db=DB)
    assert list(p) == ["state", "session", "live", "served_at_et", "max_symbols", "ttl_sec", "pass", "legend", "rows"]
    assert p["state"] == "ok" and p["session"] == "2026-12-10" and p["live"] is True and p["served_at_et"] == "10:07"
    assert p["max_symbols"] == C.MAX_SYMBOLS and p["ttl_sec"] == C.CADENCE_SEC
    assert p["pass"] == {"at_et": "10:06", "names": 97, "wall_s": 11.2, "busy_at_et": None}
    assert [x["key"] for x in p["legend"]] == list(C.KEYS)
    assert p["legend"][0] == {"key": "pm", "glyph": "🅿️", "name": "Premarket volume vs float", "testing": False,
                              "note": None}
    assert all(x["testing"] and x["note"] == C.TESTING_TEXT for x in p["legend"][1:])


def test_negative_removed_top_and_pass_keys_are_gone(install):
    """`stale_after_sec` / `rule` left the batched body; the pass block carries no tape counter, even from a pass doc
    that still holds target / behind / faults."""
    install(live_docs(), live_pass())
    p = SV.payload(LIVE_SYMS, now=NOW_LIVE, db=DB)
    assert not {"stale_after_sec", "rule"} & set(p)
    assert not {"target_et", "behind", "faults"} & set(p["pass"])
    assert set(live_pass()) >= {"target", "behind", "faults"}          # the premise: the stored doc still holds them


def test_pm_row(install):
    install(live_docs(), live_pass())
    row = SV.payload("CODX", now=NOW_LIVE, db=DB)["rows"]["CODX"]
    assert set(row) == {"pm"}
    assert row["pm"]["text"] == "🅿️ 40%" and row["pm"]["of"] == "float" and row["pm"]["final"] is True
    assert row["pm"]["lines"][:2] == ["Premarket volume 1.2M = 40% of float (Float 3.0M)",
                                      "Premarket 04:00–09:30 ET, final"]
    assert row["pm"]["lines"][2:] == MEASURED


def test_pm_text_while_premarket_is_live(install):
    docs = {"PMX": _doc("PMX", "08:00", pm=_pm(25.0, final=False, as_of=et(2026, 12, 10, 8, 1)))}
    install(docs, live_pass())
    row = SV.payload("PMX", now=et(2026, 12, 10, 8, 3), db=DB)["rows"]["PMX"]
    assert row["pm"]["final"] is False and row["pm"]["as_of_et"] == "08:01"
    assert row["pm"]["lines"][1] == "Premarket so far, as of 08:01 ET"


# ── NEGATIVES: a batched row is 🅿️ only ──────────────────────────────────────────────────────────────────────────────
def test_negative_a_batched_row_never_carries_tape_even_from_an_old_doc(install):
    docs = live_docs()
    assert all("cursor" in d and "fails" in d for d in docs.values()) and "read" in docs["CODX"]
    install(docs, live_pass())
    p = SV.payload(LIVE_SYMS, now=NOW_LIVE, db=DB)
    assert list(p["rows"]) == LIVE_SYMS.split(",")
    for sym, row in p["rows"].items():
        assert set(row) in ({"pm"}, {"pm_why"}), sym
        assert "tape" not in row and "tape_why" not in row
    words = strings(p)
    assert not [s for s in words if s.startswith(("read failed", "catching up", "thin tape", "no prints yet",
                                                  "last read failed"))]
    assert not [s for s in strings(p["rows"]) if s.startswith(("⚖️", "⚡", "🧱", "🌑", "🛒"))]


def test_negative_row_of_takes_the_doc_only():
    import inspect
    # Re-pinned 2026-12-13 (spec ptag rev 2 §3.2 `row_of(doc, count=None)`) — Ajay: "Give a # to Ptag to if its was
    # more than one for a stocks..". Still the doc only: `count` is the served #, never a tape input; default None.
    assert list(inspect.signature(SV.row_of).parameters) == ["doc", "count"]
    assert inspect.signature(SV.row_of).parameters["count"].default is None
    assert not hasattr(SV, "WHY_BEHIND") and not hasattr(SV, "NOTE_FAILED") and not hasattr(SV, "_cursor_m")


def test_negative_no_float_no_pm_key_reason_and_no_zero_percent(install):
    install(live_docs(), live_pass())
    row = SV.payload("TAPEONLY", now=NOW_LIVE, db=DB)["rows"]["TAPEONLY"]
    assert row == {"pm_why": "no float on file"}
    assert not any("0%" in s for s in strings(row))


@pytest.mark.parametrize("why,text", [("no_float", "no float on file"),
                                      ("float_suspect", "float looks wrong — not used"),
                                      ("no_volume", "no premarket volume")])
def test_pm_why_words(install, why, text):
    install({"X": _doc("X", "10:00", pm_why=why)}, live_pass())
    assert SV.payload("X", now=NOW_LIVE, db=DB)["rows"]["X"]["pm_why"] == text


def test_negative_unknown_pm_why_is_the_default(install):
    install({"X": _doc("X", "10:00", pm_why="junk")}, live_pass())
    assert SV.payload("X", now=NOW_LIVE, db=DB)["rows"]["X"] == {"pm_why": "no premarket volume"}


def test_negative_payload_never_imports_on_tap(install, monkeypatch):
    import ast
    tree = ast.parse(Path(SV.__file__).read_text(encoding="utf-8"))
    named = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            named.add(n.module or "")
            named.update(a.name for a in n.names)
        elif isinstance(n, ast.Import):
            named.update(a.name for a in n.names)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.strip() == "on_tap":
            named.add("on_tap")
    assert not [m for m in named if "on_tap" in m]
    monkeypatch.delitem(sys.modules, PKG + "on_tap", raising=False)
    install(live_docs(), live_pass())
    assert SV.payload(LIVE_SYMS, now=NOW_LIVE, db=DB)["state"] == "ok"
    assert PKG + "on_tap" not in sys.modules


# ── NaN never served (the batched 🅿️) ────────────────────────────────────────────────────────────────────────────────
def test_negative_non_finite_pm_is_dropped_with_the_reason(install):
    docs = live_docs()
    docs["CODX"]["pm"]["pct"] = float("nan")
    docs["PMONLY"]["pm"]["volume"] = float("inf")
    install(docs, live_pass())
    p = SV.payload(LIVE_SYMS, now=NOW_LIVE, db=DB)
    assert p["rows"]["CODX"] == {"pm_why": "no premarket volume"}
    assert p["rows"]["PMONLY"] == {"pm_why": "no premarket volume"}
    json.dumps(p, allow_nan=False)


# ── the on-tap body: read_body / tape_block (the tag tests, moved off the batched row) ──────────────────────────────
READ_AT = et(2026, 12, 10, 10, 6, 30)


def ok_body(read, *, live=True, now=NOW_LIVE, final=False, cached=False, sym="CODX") -> dict:
    return SV.read_body(sym, "2026-12-10", live=live, now=now, outcome=read, read_at=READ_AT, final=final,
                        cached=cached)


def codx_read() -> dict:
    return live_docs()["CODX"]["read"]


def test_read_body_ok_exact_keys_and_tags(install):
    b = ok_body(codx_read())
    assert list(b) == ["state", "symbol", "session", "live", "served_at_et", "stale_after_sec", "rule", "read",
                       "cached", "tape"]
    assert b["state"] == "ok" and b["symbol"] == "CODX" and b["session"] == "2026-12-10" and b["live"] is True
    assert b["served_at_et"] == "10:07" and b["stale_after_sec"] == C.STALE_SEC and b["rule"] == C.RULE == "tick rule"
    assert b["read"] == "ok" and b["cached"] is False
    tape = b["tape"]
    assert list(tape) == ["as_of_et", "read_at", "n", "final", "notes", "tags"]
    assert tape["as_of_et"] == "10:00" and tape["n"] == 24640 and tape["notes"] == [] and tape["final"] is False
    assert tape["read_at"] == int(READ_AT.timestamp())
    tags = tape["tags"]
    assert [t["key"] for t in tags] == ["buyers", "bursts", "blocks", "dark", "retail"]
    assert [t["text"] for t in tags] == ["⚖️ 46%", "⚡ 3", "🧱 12", "🌑 58%", "🛒 9%"]
    assert tags[0]["tone"] == "sell" and tags[1]["tone"] == "flat"
    json.dumps(b, allow_nan=False)


def test_tape_block_has_exactly_six_keys_and_no_stale(install):
    for final in (False, True):
        blk = SV.tape_block(codx_read(), read_at=READ_AT, final=final)
        assert set(blk) == {"as_of_et", "read_at", "n", "final", "notes", "tags"}
        assert "stale" not in blk and blk["final"] is final


@pytest.mark.parametrize("outcome,want", [
    ({"state": "failed", "why": "error"}, "read failed — error"),
    ({"state": "failed", "why": "rate_limited"}, "read failed — rate_limited"),
    ({"state": "failed", "why": "truncated"}, "read failed — truncated"),
    ({"state": "failed", "why": "bad"}, "read failed — bad"),
    ({"state": "failed"}, "read failed — error"),
    ({"state": "failed", "why": "  "}, "read failed — error"),
    ({"state": "thin", "n": 12}, "thin tape — 12 prints"),
    ({"state": "no_prints"}, "no prints yet"),
    ({"state": "busy"}, "another tape read is running — open again in a moment"),
    ({"state": "behind"}, "read failed — error"),
    ({}, "read failed — error"),
    (None, "read failed — error"),
])
def test_unread_why_exactly_one_reason(install, outcome, want):
    assert SV.unread_why(outcome) == want
    b = SV.read_body("X", "2026-12-10", live=True, now=NOW_LIVE, outcome=outcome)
    assert b["read"] == "unread" and b["why"] == want and "tape" not in b
    assert list(b) == ["state", "symbol", "session", "live", "served_at_et", "stale_after_sec", "rule", "read",
                       "cached", "why"]
    assert not any("0%" in s for s in strings(b))


def test_negative_a_failed_read_never_names_a_side_or_a_zero(install):
    b = SV.read_body("X", "2026-12-10", live=True, now=NOW_LIVE, outcome={"state": "failed", "why": "error"})
    words = strings(b)
    assert not [s for s in words if re.search("buyer|seller|no prints|0%", s, re.I)]
    rw = SV._qf().READ_WORDS
    assert not [s for s in words if s in rw]


def test_negative_no_prints_names_no_seller_word(install):
    b = SV.read_body("X", "2026-12-10", live=True, now=NOW_LIVE, outcome={"state": "no_prints"})
    assert b["why"] == "no prints yet" and "tape" not in b
    assert not any(re.search("sell", s, re.I) for s in strings(b))


def test_cached_and_final_ride_through(install):
    b = ok_body(codx_read(), live=False, now=et(2026, 12, 10, 21, 0), final=True, cached=True)
    assert b["cached"] is True and b["live"] is False and b["tape"]["final"] is True
    u = SV.read_body("X", "2026-12-10", live=True, now=NOW_LIVE, outcome={"state": "failed", "why": "truncated"},
                     cached=True)
    assert u["cached"] is True and u["why"] == "read failed — truncated"


@pytest.mark.parametrize("field,val,gone", [
    ("buy_share", float("nan"), "buyers"), ("dark_pct", float("inf"), "dark"),
    ("retail_pct", float("-inf"), "retail"), ("delta_sh", float("nan"), "buyers"),
])
def test_negative_non_finite_drops_that_tag_only(install, field, val, gone):
    read = codx_read()
    read[field] = val
    b = _scrub(ok_body(read))
    keys = [t["key"] for t in b["tape"]["tags"]]
    assert gone not in keys and len(keys) == 4
    json.dumps(b, allow_nan=False)


def test_negative_non_finite_in_blocks_bursts_and_n(install):
    read = codx_read()
    read["blocks"]["buy_usd"] = float("nan")
    read["bursts"]["buy"] = float("inf")
    read["n"] = float("nan")
    b = _scrub(ok_body(read))
    assert [t["key"] for t in b["tape"]["tags"]] == ["buyers", "dark", "retail"]
    assert b["tape"]["n"] is None
    json.dumps(b, allow_nan=False)


def _scrub(o):
    from rotation.api import _scrub as scrub
    return scrub(o)


def test_negative_zero_bursts_zero_blocks_no_rows(install):
    read = _read("10:00", 61.0, 220_500, 8_000, 0, dark_pct=58.2)
    assert [t["key"] for t in ok_body(read)["tape"]["tags"]] == ["buyers", "dark"]


def test_negative_under_one_dollar_no_retail_tag_and_the_note(install):
    read = live_docs()["PENNY"]["read"]
    tape = ok_body(read, sym="PENNY")["tape"]
    assert [t["key"] for t in tape["tags"]] == ["buyers", "blocks", "dark"]
    assert tape["notes"] == ["🛒 not read under $1 — sub-penny prices are ordinary quotes there"]
    assert tape["tags"][1]["text"] == "🧱 2.8K"


def test_negative_zero_sided_shares_no_buyers_tag(install):
    read = _read("10:00", None, 0, 0, 2, dark_pct=40.0)
    assert [t["key"] for t in ok_body(read)["tape"]["tags"]] == ["dark"]


def test_tag_order_is_the_served_order(install):
    for read in (codx_read(), live_docs()["PENNY"]["read"], live_docs()["TAPEONLY"]["read"]):
        keys = [t["key"] for t in ok_body(read)["tape"]["tags"]]
        assert keys == [k for k in C.KEYS if k in keys]


@pytest.mark.parametrize("buy,sell,tone", [(3, 0, "buy"), (0, 2, "sell"), (1, 1, "flat")])
def test_bursts_tone_only_when_all_one_side(buy, sell, tone, install):
    install({}, None)
    read = _read("10:00", 50.0, 1, 1, 2, bursts={"buy": buy, "sell": sell, "last": None})
    t = [x for x in SV.tag_rows(read) if x["key"] == "bursts"][0]
    assert t["tone"] == tone and t["text"] == f"⚡ {buy + sell}"


@pytest.mark.parametrize("i,tone", [(0, "buy"), (1, "sell"), (2, "flat"), (3, "flat"), (4, "flat")])
def test_buyers_tone_from_the_house_word(i, tone, install):
    install({}, None)
    t = SV.tag_rows(_read("10:00", 50.0, 1, 1, i))[0]
    assert t["key"] == "buyers" and t["tone"] == tone


def test_buyer_and_seller_shares_always_sum_to_100(install):
    install({}, None)
    for b in (0.4, 46.5, 53.5, 99.6, 50.0):
        head = SV.tag_rows(_read("10:00", b, 1, 1, 2))[0]["lines"][0]
        nums = [int(x) for x in re.findall(r"(\d+)%", head)]
        assert sum(nums) == 100, head


# ── testing flag ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_tape_tag_is_testing_with_the_last_line(install):
    for read in (codx_read(), live_docs()["PENNY"]["read"]):
        for t in ok_body(read)["tape"]["tags"]:
            assert t["key"] in C.TESTING and t["testing"] is True
            assert t["lines"][-1] == "🧪 being tested — no measured read yet"
            assert t["title"].endswith(" · 🧪 being tested")


def test_verdict_text_is_none_while_testing():
    assert all(SV.verdict_text(k) is None for k in C.TAPE_KEYS)


def test_negative_a_key_out_of_testing_with_no_measured_file_raises_and_stays_testing(install, monkeypatch, tmp_path):
    monkeypatch.setattr(C, "TESTING", frozenset(set(C.TAPE_KEYS) - {"dark"}))
    monkeypatch.setattr(SV, "BACKEND", tmp_path)
    with pytest.raises(FileNotFoundError):
        SV.verdict_text("dark")
    dark = [t for t in ok_body(codx_read())["tape"]["tags"] if t["key"] == "dark"][0]
    assert dark["testing"] is True and dark["lines"][-1] == SV.TESTING_LINE
    install(live_docs(), live_pass())
    p = SV.payload("CODX", now=NOW_LIVE, db=DB)
    assert [x for x in p["legend"] if x["key"] == "dark"][0]["testing"] is True


def test_a_key_out_of_testing_with_its_words_prints_the_verdict(install, monkeypatch, tmp_path):
    monkeypatch.setattr(C, "TESTING", frozenset(set(C.TAPE_KEYS) - {"dark"}))
    monkeypatch.setattr(SV, "BACKEND", tmp_path)
    words = {fid: {o: "NULL" for o in C.STUDY_OUTCOMES} for fid in C.STUDY_FEATURES["dark"]}
    (tmp_path / C.MEASURED_TAPE).parent.mkdir(parents=True)
    (tmp_path / C.MEASURED_TAPE).write_text(json.dumps({"words": words}), encoding="utf-8")
    v = SV.verdict_text("dark")
    assert v.startswith(f"Measured ({C.STUDY_ID}): ") and "trf_share_D: win15 NULL" in v
    dark = [t for t in ok_body(codx_read())["tape"]["tags"] if t["key"] == "dark"][0]
    assert dark["testing"] is False and dark["lines"][-1] == v and C.TESTING_TEXT not in dark["title"]
    del words["trf_share_H"]
    (tmp_path / C.MEASURED_TAPE).write_text(json.dumps({"words": words}), encoding="utf-8")
    with pytest.raises(KeyError):
        SV.verdict_text("dark")


# ── wording ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _all(install) -> list:
    g = build_golden(install)
    bodies = [ok_body(codx_read()), ok_body(live_docs()["PENNY"]["read"], sym="PENNY")]
    bodies += [SV.read_body("X", "2026-12-10", live=True, now=NOW_LIVE, outcome=o)
               for o in ({"state": "failed", "why": "error"}, {"state": "thin", "n": 3}, {"state": "no_prints"},
                         {"state": "busy"})]
    return strings(g) + strings(bodies)


def test_negative_the_b_word_is_in_no_served_string(install):
    assert not [s for s in _all(install) if BWORD.search(s)]


def test_negative_no_tape_check_and_no_check_3(install):
    assert not [s for s in _all(install) if "Tape check" in s or "check 3" in s.lower()]
    assert not [s for s in _all(install) if "✓" in s or "✗" in s]


def test_tick_rule_in_the_buyers_lines(install):
    t = ok_body(codx_read())["tape"]["tags"][0]
    assert t["key"] == "buyers" and any("tick rule" in s for s in t["lines"])
    assert C.RULE_NOTE in t["lines"]
    assert any(s.startswith("Session -152,400 sh · last 30 min -12,100 sh — 5-minute buckets through 10:00 ET")
               for s in t["lines"])


def test_bursts_rule_line_ends_with_the_named_numbers(install):
    from orderflow import qqq_flow as QF
    t = [x for x in ok_body(codx_read())["tape"]["tags"] if x["key"] == "bursts"][0]
    rule = t["lines"][-2]
    assert rule.endswith(f"up to {TP.BURSTS_MAX} per {QF.BUCKET_SEC // 60} min")
    assert rule.startswith(f"A burst = {TP.BURST_WINDOW_SEC} s, ≥ ${TP.BURST_MIN_DOLLARS:,.0f}")
    assert t["lines"][1] == "Last 09:52:10 ET — buy $284,200"


def test_negative_nothing_measured_predicts_it_in_no_pm_line(install):
    g = build_golden(install)
    pm_lines = [s for p in g.values() for r in p["rows"].values() for s in (r.get("pm") or {}).get("lines", [])]
    assert pm_lines and not [s for s in pm_lines if "Nothing measured predicts it" in s]


def test_pm_text_edges_through_the_served_chip(install):
    for pct, text in [(0.04, "🅿️ <0.1%"), (6.6, "🅿️ 6.6%"), (40.2, "🅿️ 40%"), (250.0, "🅿️ ×2.5")]:
        install({"X": _doc("X", "10:00", pm=_pm(pct))}, live_pass())
        assert SV.payload("X", now=NOW_LIVE, db=DB)["rows"]["X"]["pm"]["text"] == text


def test_negative_pm_without_a_basis_label_is_dropped(install):
    pm = _pm(30.0)
    pm["of"] = None
    install({"X": _doc("X", "10:00", pm=pm)}, live_pass())
    row = SV.payload("X", now=NOW_LIVE, db=DB)["rows"]["X"]
    assert "pm" not in row and row["pm_why"] == "no premarket volume"


# ── owner gate ───────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def owner(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == "owner@example.com")


def _db_stub(monkeypatch, db):
    m = types.ModuleType("portfolio.store")
    m._get_db = lambda: db
    monkeypatch.setitem(sys.modules, "portfolio.store", m)


def test_owner_gets_the_payload_no_store(install, owner, monkeypatch):
    from chart_maps.gg_tags import api as API
    st = install(live_docs(), live_pass())
    _db_stub(monkeypatch, DB)
    resp = asyncio.run(API.tape_tags(symbols="CODX", email="owner@example.com"))
    assert resp.headers["cache-control"] == "no-store"
    body = json.loads(resp.body)
    assert body["state"] == "ok" and "CODX" in body["rows"]
    assert [c[0] for c in st.calls] == ["served", "read_pass"]


@pytest.mark.parametrize("email", ["someone@example.com", "", None, "   "])
def test_negative_anyone_else_is_owner_only_and_nothing_is_read(install, owner, email):
    from chart_maps.gg_tags import api as API
    st = install(live_docs(), live_pass())
    assert asyncio.run(API.tape_tags(symbols="CODX", email=email)) == {"state": "owner_only", "rows": {}}
    assert st.calls == []


def test_negative_a_direct_call_with_the_depends_object_is_owner_only(install, owner):
    from chart_maps.gg_tags import api as API
    st = install(live_docs(), live_pass())
    assert asyncio.run(API.tape_tags()) == {"state": "owner_only", "rows": {}}
    assert st.calls == []


def test_the_routes_are_the_two_paths():
    from chart_maps.gg_tags import api as API
    assert [getattr(r, "path", None) for r in API.router.routes] == ["/chart-maps/gajjala/tape-tags",
                                                                     "/chart-maps/gajjala/tape-tags/read"]
    assert API.PATH_READ == API.PATH + "/read"


# ── switch / faults ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_negative_switch_off_is_state_off_and_nothing_read(install, monkeypatch):
    st = install(live_docs(), live_pass())
    monkeypatch.setenv(C.ENV_SWITCH, "off")
    assert SV.payload("CODX", now=NOW_LIVE, db=DB) == {"state": "off", "rows": {}}
    monkeypatch.setenv(C.ENV_SWITCH, " OFF ")
    assert SV.payload("CODX", now=NOW_LIVE, db=DB)["state"] == "off"
    assert st.calls == []


def test_switch_unset_is_on(install, monkeypatch):
    install(live_docs(), live_pass())
    monkeypatch.delenv(C.ENV_SWITCH, raising=False)
    assert SV.payload("CODX", now=NOW_LIVE, db=DB)["state"] == "ok"


@pytest.mark.parametrize("where", ["served", "read_pass"])
def test_negative_a_store_raise_is_state_error_never_a_500(install, where):
    install(live_docs(), live_pass(), raise_on=where)
    assert SV.payload("CODX", now=NOW_LIVE, db=DB) == {"state": "error", "reason": "RuntimeError", "rows": {}}


def test_negative_no_database_is_state_error(install, monkeypatch):
    st = install(live_docs(), live_pass())
    _db_stub(monkeypatch, None)
    assert SV.payload("CODX", now=NOW_LIVE) == {"state": "error", "reason": "RuntimeError", "rows": {}}
    assert st.calls == []


def test_negative_the_reader_is_never_called(install, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("fetch_trades called")
    monkeypatch.setattr(TP, "fetch_trades", boom)
    install(live_docs(), live_pass())
    assert SV.payload(LIVE_SYMS, now=NOW_LIVE, db=DB)["state"] == "ok"


# ── symbols ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_more_than_max_symbols_is_cut_in_the_asked_order(install):
    st = install(live_docs(), live_pass())
    asked = [f"S{i:03d}" for i in range(C.MAX_SYMBOLS + 7)]
    SV.payload(",".join(asked), now=NOW_LIVE, db=DB)
    assert st.calls[0][2] == asked[:C.MAX_SYMBOLS]


def test_lower_case_and_duplicates_fold_unknown_is_not_a_key(install):
    st = install(live_docs(), live_pass())
    p = SV.payload(" codx ,CODX,Codx,nope,,PMONLY", now=NOW_LIVE, db=DB)
    assert st.calls[0][2] == ["CODX", "NOPE", "PMONLY"]
    assert list(p["rows"]) == ["CODX", "PMONLY"]


@pytest.mark.parametrize("sym", ["", " , ,", None])
def test_negative_empty_symbols_is_no_rows_and_no_store_read(install, sym):
    st = install(live_docs(), live_pass())
    p = SV.payload(sym, now=NOW_LIVE, db=DB)
    assert p["state"] == "ok" and p["rows"] == {} and st.calls == []
