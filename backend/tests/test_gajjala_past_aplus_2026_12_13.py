"""🅰️ Past A+ — the off-strip GG5 sub `past_aplus` on the ONE board engine (SPEC ptag rev 2 §3.0, §3.1, §4.1, WP be-page,
2026-12-13).

Ajay 2026-12-13, verbatim: "Can you add an A+ page in Gajjalas like SI.. Also can you check if our P tag has any good
results? Add P tag to SI and Past A+ too.. Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was
on our list for quite sometime I entered and exited that trade butit made good money at the end" · "Next to Gajjala's
watch gajjala A+ and need to sort it by activity again on previous day..".

Hermetic: FakeColl stores only (conftest refuses MongoClient). The rings are REAL claim docs read through
runseat.aplus_rings / ledger.alert_of; the % from trigger is a REAL win30 ledger note read through runtrack._notes.
The 🅿️ seam is exercised ONLY through a fake of the frozen §3.0 shape (`ptags=` or a monkeypatched `_ptags_default`) —
this file never imports the tags package.

Golden: tests/fixtures/gajjala/past_aplus_board_2026_12_13.json = the real `tab.build("past_aplus", owner=True)` over
the fake store below, the seam monkeypatched; the FE fixture
frontend/src/components/__fixtures__/gajjala_past_aplus_2026_12_13.json holds the SAME bytes. Regen (only after a
deliberate wording / rule change, say why in the commit):
  PAST_APLUS_GOLDEN_REGEN=1 .venv/bin/python -m pytest tests/test_gajjala_past_aplus_2026_12_13.py -k golden -p no:cacheprovider
"""
from __future__ import annotations

import ast
import copy
import inspect
import json
import math
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala import past_aplus as PA
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import runners as RN
from chart_maps.gajjala_watch import runseat as RS
from chart_maps.gajjala_watch import runtrack as RT
from tests.test_gajjala_store import FakeColl, fake_store

ET = ZoneInfo("America/New_York")
MON = date(2026, 12, 14)                      # the board session (a market Monday, in the pass window at 10:00)
FRI = date(2026, 12, 11)                      # the previous session — the activity day
THU, WED, TUE = date(2026, 12, 10), date(2026, 12, 9), date(2026, 12, 8)
D04, D01 = date(2026, 12, 4), date(2026, 12, 1)
NOW = datetime(2026, 12, 14, 10, 0, tzinfo=ET)
RSQ = "reversal_squeeze"
BACKEND = Path(__file__).resolve().parents[1]
GOLDEN = BACKEND / "tests" / "fixtures" / "gajjala" / "past_aplus_board_2026_12_13.json"
FE_FIXTURE = BACKEND.parent / "frontend" / "src" / "components" / "__fixtures__" / "gajjala_past_aplus_2026_12_13.json"
REGEN_ENV = "PAST_APLUS_GOLDEN_REGEN"
SRC = Path(PA.__file__).read_text(encoding="utf-8")
TAB_SRC = Path(GT.__file__).read_text(encoding="utf-8")
B_WORD = re.compile("b" + "ounc", re.I)
TAGS_PKG = "gg" + "_tags"                     # spelled in two pieces: this file never names the package in one literal
TAG_COLLS = ("gajjala_" + "tape_" + "tags", "gajjala_" + "tape_" + "tags_state")


@pytest.fixture(autouse=True)
def _no_override(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


# ── builders ────────────────────────────────────────────────────────────────────────────────────────────────────
def _at(d, hh, mm):
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=ET).astimezone(timezone.utc).isoformat()


def claim(sym, d, hh, mm, trig=2.0, *, setup=RSQ, shadow=False):
    """A REAL A+ claim doc as the pass writes it (live `GG:` pushed, or `SHADOW:` shadow)."""
    return {"_id": (AL.shadow_key if shadow else AL.claim_key)(d, sym, setup), "state": "shadow" if shadow else "pushed",
            "symbol": sym, "setup": setup, "date": d.isoformat(), "at": _at(d, hh, mm), "trigger": trig,
            "stop": round(trig * 0.9, 4)}


def note(sym, d, run, *, setup=RSQ, trig=2.0, **over):
    w = {"measured": True, "passed": run >= WC.RUNNERS_SEAT_APLUS_PCT, "trigger": trig, "from_et": "09:45",
         "to_et": "20:00", "high_px": round(trig * (1 + run / 100.0), 4), "high_et": "11:02", "run_pct": run, "why": ""}
    w.update(over)
    return {"_id": L.ledger_id(d.isoformat(), sym, setup, "aplus"), "date": d.isoformat(), "win30": w}


def bars(d, n=12):
    return [{"t": f"{d.isoformat()} {9 + (30 + 5 * k) // 60:02d}:{(30 + 5 * k) % 60:02d}", "o": 2.0, "h": 2.1,
             "l": 1.9, "c": 2.05, "v": 1000.0 + k} for k in range(n)]


def read(sym, d, *, rvol=None, gain=None, tile="bars", basis="actual"):
    ctx = {}
    if rvol is not None:
        ctx["rvol"] = {"rvol": rvol, "basis": basis, "session_pct": 100}
    if gain is not None:
        ctx["reg_gain_pct"] = gain
    doc = {"_id": f"{d.isoformat()}|{sym}", "date": d.isoformat(), "symbol": sym, "setups": {}, "ctx": ctx,
           "at": NOW, "updated_at": NOW}
    if tile == "bars":
        doc["tile"] = {"bars5": bars(d), "curves5": [], "bars15": [], "curves15": []}
    elif tile == "empty":
        doc["tile"] = {"bars5": [], "curves5": [], "bars15": [], "curves15": []}
    elif tile is not None:
        doc["tile"] = tile
    return doc


class Empty:
    """The 1-minute page's store — no rings, no notes."""

    def potential_pushes(self, sessions):
        return []

    def alert_rows(self, sessions):
        return []

    def ledger_docs(self, sessions):
        return []


def store(claims=(), notes=(), reads=(), *, extra=None):
    colls = {ST.ALERTS: FakeColl(list(claims)), ST.LEDGER: FakeColl(list(notes)), ST.READS: FakeColl(list(reads))}
    colls.update(extra or {})
    return fake_store(**colls)


def stores_of(st):
    return {V.GG5.key: st, V.GG1.key: Empty()}


def body(by=None, *, on_file=("2026-12-11",), note_=None, state="ok"):
    """A fake of the frozen §3.0 page_history shape."""
    return {"state": state, "keep": WC.RUNNERS_KEEP_SESSIONS, "on_file": list(on_file), "note": note_,
            "by": dict(by or {})}


def prow(days=None, count=None, count_text=None, summary=None):
    return {"days": dict(days or {}), "count": count if count is not None else len(days or {}),
            "count_text": count_text, "summary": summary}


class Spy:
    def __init__(self, answer=None, boom=False):
        self.calls, self.answer, self.boom = [], answer, boom

    def __call__(self, session, names):
        self.calls.append((session, list(names)))
        if self.boom:
            raise RuntimeError("seam down")
        return copy.deepcopy(self.answer)


def blk(st, *, owner=False, ptags=None, reads_by=None, now=NOW, session=MON, tf="5m", scan=None, others=None):
    # 2026-12-14 (spec lukaplus §4 be-page): no other A+ system registered unless given — this page as main serves it
    return PA.block(st, session=session, now=now, is_today=True, in_window=True, tf=tf,
                    reads_by=reads_by if reads_by is not None else {d["symbol"]: d for d in st.reads(session)},
                    scan_row=lambda s: dict((scan or {}).get(s) or {}), sess={}, halts_by={}, listed={},
                    pass_at=None, v=V.GG5, owner=owner, stores=stores_of(st), ptags=ptags,
                    others=others if others is not None else (lambda win: []))


def board(st, sub=GC.PAST_APLUS_SUB, *, owner=True, monkeypatch, seam=None, others=None, **kw):
    monkeypatch.setattr(RT, "_default_stores", lambda: stores_of(st))
    monkeypatch.setattr(PA, "_others_default", others if others is not None else (lambda win: []))   # 2026-12-14
    if seam is not None:
        monkeypatch.setattr(PA, "_ptags_default", seam)
    return GT.build(sub, now=kw.pop("now", NOW), store=st, owner=owner, **kw)


# the 12-11-shaped day: the activity order's top (RVOL 73.96 › 11.99 › 9.83 › 4.79 …) on Fri; the charts on Mon
def day_store():
    claims = [claim("CABO", D04, 15, 56, 2.175), claim("SFIX", FRI, 10, 5), claim("ELPW", THU, 11, 0),
              claim("AXG", WED, 10, 30), claim("EH", TUE, 14, 0), claim("LAES", FRI, 12, 31, shadow=True),
              claim("EVRL", D01, 10, 0), claim("EVRL", WED, 10, 0), claim("EVRL", WED, 13, 0, setup="kiss_fly"),
              claim("NOREAD", THU, 9, 50), claim("OLDNEW", MON, 9, 45)]
    notes = [note("CABO", D04, 28.6, trig=2.175), note("SFIX", FRI, 55.0), note("ELPW", THU, 9.0),
             note("AXG", WED, 18.0), note("EH", TUE, 2.0), note("EVRL", D01, 31.0), note("EVRL", WED, 4.0),
             note("NOREAD", THU, 40.0)]
    reads = [read("CABO", FRI, rvol=73.96, gain=168.71), read("SFIX", FRI, rvol=11.99, gain=55.41),
             read("ELPW", FRI, rvol=9.83, gain=33.33), read("AXG", FRI, rvol=4.79, gain=23.89),
             read("EH", FRI, rvol=2.06, gain=-1.09), read("LAES", FRI, rvol=1.52, gain=-0.59),
             read("EVRL", FRI, gain=12.0),
             read("CABO", MON), read("SFIX", MON), read("ELPW", MON), read("AXG", MON), read("EVRL", MON),
             read("LAES", MON), read("NOREAD", MON), read("OLDNEW", MON), read("EH", MON, tile="empty")]
    return store(claims, notes, reads)


DAY_ORDER = ["CABO", "SFIX", "ELPW", "AXG", "EH", "LAES", "EVRL", "OLDNEW", "NOREAD"]


def order_of(b):
    return [t["symbol"] for t in b["_tiles"]] + [q["symbol"] for q in b["quiet"]]


# ── window / previous day ───────────────────────────────────────────────────────────────────────────────────────
def test_window_is_the_runners_keep_window_by_name():
    w = PA.window(MON)
    assert w == RS.keep_window(MON) and len(w) == WC.RUNNERS_KEEP_SESSIONS and w[-1] == MON and w == sorted(w)


@pytest.mark.parametrize("now,want", [
    (datetime(2026, 12, 14, 10, 0, tzinfo=ET), FRI),        # Monday in the pass window → Friday
    (datetime(2026, 12, 13, 12, 0, tzinfo=ET), FRI),        # Sunday → Friday (the last completed session)
    (datetime(2026, 12, 14, 3, 0, tzinfo=ET), FRI),         # Monday before the pass window → Friday
])
def test_previous_day_is_runner_day(now, want):
    assert PA.previous_day(now) == want == RN.runner_day(now)[0]


# ── members ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_members_one_row_per_symbol_newest_ring_first():
    st = day_store()
    m = PA.members(PA.window(MON), stores=stores_of(st))
    assert set(m) == set(DAY_ORDER)
    ev = m["EVRL"]
    assert [(r["date"], r["setup"]) for r in ev] == [(WED.isoformat(), "kiss_fly"), (WED.isoformat(), RSQ),
                                                      (D01.isoformat(), RSQ)]
    assert m["LAES"][0]["page"] == V.GG5.key                                   # the shadow line counts


def test_NEGATIVE_a_ring_one_session_outside_the_window_is_not_a_member():
    w = PA.window(MON)
    before = date(2026, 11, 30)
    assert before < w[0]
    st = store([claim("OLD", before, 10, 0), claim("IN", w[0], 10, 0)])
    assert set(PA.members(w, stores=stores_of(st))) == {"IN"}


def test_NEGATIVE_a_potential_row_and_a_replayed_line_are_not_members():
    pot = {"_id": "pot1", "date": FRI.isoformat(), "symbol": "POTX", "setup": RSQ,
           "push": {"state": "pushed", "at": _at(FRI, 10, 0), "trigger": 2.0, "stop": 1.8}}
    rep = {"_id": L.replay_id(FRI.isoformat(), "REPX", RSQ), "state": L.REPLAY_STATE, "kind": "aplus",
           "date": FRI.isoformat(), "symbol": "REPX", "setup": RSQ, "alert": {"at": _at(FRI, 10, 0), "trigger": 2.0}}
    refused = dict(claim("REFX", FRI, 10, 0), _id=AL.claim_key(FRI, "REFX", RSQ) + "#refused")
    st = store([claim("REAL", FRI, 10, 0), refused],
               extra={ST.POTENTIALS: FakeColl([pot]), ST.REPLAY: FakeColl([rep])})
    assert set(PA.members(PA.window(MON), stores=stores_of(st))) == {"REAL"}


# ── ring_read / pill words ──────────────────────────────────────────────────────────────────────────────────────
def test_pill_measured_floors_the_whole_percent_and_counts_several_rings():
    b = blk(day_store())
    t = {x["symbol"]: x for x in b["_tiles"]}
    assert t["CABO"]["gajjala"]["state_label"] == "%s · %s" % (
        WC.RUNNERS_SEAT_CHIP_APLUS.format(pct=RN.pct_show(28.6, 0)), RS._dayword(D04))
    assert RN.pct_show(28.6, 0) == "+28%"                                       # floored, never rounded across
    assert t["EVRL"]["gajjala"]["state_label"].endswith(PA.STATE_MORE.format(n=3))
    assert t["EVRL"]["gajjala"]["past_aplus"]["n_rings"] == 3


def test_NEGATIVE_unmeasured_split_and_nan_notes():
    r = {"id": "x", "date": FRI.isoformat(), "at_et": "10:00", "setup": RSQ, "trigger": 2.0,
         "play_day": FRI.isoformat(), "symbol": "X"}
    assert PA.ring_read(r, None)["measured"] is False
    sp = PA.ring_read(r, {"measured": False, "why": "split", "passed": False})
    assert sp["measured"] is False and sp["run_pct"] is None and sp["why"] == "split"
    assert PA.state_label({"rings": [sp]}) == PA.STATE_SPLIT.format(date=RS._dayword(FRI))
    nan = PA.ring_read(r, note("X", FRI, 20.0, run_pct=float("nan"))["win30"])
    assert nan["measured"] is False and nan["run_pct"] is None and nan["passed"] is None
    nan2 = PA.ring_read(r, note("X", FRI, 20.0, high_px=float("inf"))["win30"])
    assert nan2["measured"] is False
    assert PA.state_label({"rings": [PA.ring_read(r, None)]}) == PA.STATE_UNMEASURED.format(date=RS._dayword(FRI))
    assert PA.ring_text(PA.ring_read(dict(r, trigger=None), None)).endswith("at — — not measured yet")
    json.dumps([sp, nan, nan2], allow_nan=False)


def test_NEGATIVE_win30_missing_reads_not_measured_yet_on_the_page():
    b = blk(day_store())
    q = {x["symbol"]: x for x in b["_tiles"]}
    assert q["LAES"]["gajjala"]["state_label"] == PA.STATE_UNMEASURED.format(date=RS._dayword(FRI))
    assert q["LAES"]["gajjala"]["criteria"][0]["value"].endswith("— not measured yet")


# ── the order ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_order_rvol_then_gain_then_no_rvol_then_no_read_newest_first():
    b = blk(day_store())
    assert order_of(b) == ["CABO", "SFIX", "ELPW", "AXG", "LAES", "EVRL", "OLDNEW", "NOREAD", "EH"]
    # the list keeps order_key's order; EH (no bars) is the only list row
    assert [q["symbol"] for q in b["quiet"]] == ["EH"] and b["quiet"][0]["why"] == "no_chart"
    keys = sorted(({"symbol": s, "act": a, "rings": [{"date": d}]} for s, a, d in (
        ("CABO", {"rvol": 73.96, "gain": 168.71}, "2026-12-04"), ("EH", {"rvol": 2.06, "gain": -1.09}, "2026-12-08"),
        ("EVRL", {"rvol": None, "gain": 12.0}, "2026-12-09"), ("OLDNEW", None, "2026-12-14"),
        ("NOREAD", None, "2026-12-10"))), key=PA.order_key)
    assert [k["symbol"] for k in keys] == ["CABO", "EH", "EVRL", "OLDNEW", "NOREAD"]


def test_order_equal_rvol_higher_gain_first_then_a_to_z():
    rows = [{"symbol": "B", "act": {"rvol": 5.0, "gain": 10.0}}, {"symbol": "A", "act": {"rvol": 5.0, "gain": 10.0}},
            {"symbol": "C", "act": {"rvol": 5.0, "gain": 30.0}}, {"symbol": "D", "act": {"rvol": 5.0, "gain": None}}]
    assert [r["symbol"] for r in sorted(rows, key=PA.order_key)] == ["C", "A", "B", "D"]


def test_NEGATIVE_no_previous_day_read_sorts_after_every_read_whatever_its_percent():
    st = store([claim("WIN", MON, 9, 45), claim("DULL", D01, 10, 0)], [note("WIN", MON, 300.0)],
               [read("DULL", FRI, gain=-9.0), read("WIN", MON), read("DULL", MON)])
    assert order_of(blk(st)) == ["DULL", "WIN"]


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 0.0, -2.0, None, "7", True])
def test_NEGATIVE_a_bad_rvol_is_unknown_never_a_rank(bad):
    st = store([claim("BAD", FRI, 10, 0), claim("OK", FRI, 11, 0), claim("NOR", FRI, 12, 0)], [],
               [read("BAD", FRI, rvol=bad, gain=500.0), read("OK", FRI, rvol=1.01, gain=-50.0),
                read("NOR", FRI, gain=900.0)])
    acts = PA.activity(st, FRI, ["BAD", "OK", "NOR"])
    assert acts["BAD"]["rvol"] is None
    assert order_of(blk(st, reads_by={})) == ["OK", "NOR", "BAD"]                # gain ↓ inside "no RVOL"


def test_activity_is_one_projected_find_and_a_missing_doc_is_not_a_key():
    st = day_store()
    calls = []
    c = st.coll(ST.READS)
    real = c.find

    def spy(q=None, projection=None):
        calls.append((q, projection))
        return real(q, projection)
    c.find = spy
    got = PA.activity(st, FRI, ["CABO", "NOREAD"])
    assert set(got) == {"CABO"} and got["CABO"]["rvol"] == 73.96 and got["CABO"]["gain"] == 168.71
    assert calls == [({"date": FRI.isoformat(), "symbol": {"$in": ["CABO", "NOREAD"]}},
                      {"symbol": 1, "ctx.rvol": 1, "ctx.reg_gain_pct": 1})]


def test_NEGATIVE_activity_with_no_handle_raises_lookup():
    class NoHandle:
        def coll(self, name):
            return None
    with pytest.raises(LookupError):
        PA.activity(NoHandle(), FRI, ["X"])
    with pytest.raises(LookupError):
        PA.activity(None, FRI, ["X"])


# ── the split, the cut, the list ────────────────────────────────────────────────────────────────────────────────
def test_every_member_is_in_exactly_one_of_tiles_or_list_and_the_keys_are_exact():
    b = blk(day_store())
    syms = order_of(b)
    assert sorted(syms) == sorted(DAY_ORDER) and len(syms) == len(set(syms))
    assert set(b) == set(PA.BLOCK_KEYS) | {"_tiles"}
    assert all(set(q) == set(PA.QUIET_KEYS) for q in b["quiet"])
    assert b["n"] == 9 and b["n_cards"] == 8 and b["n_over"] == 0 and b["shown_text"] is None
    assert b["quiet_summary"] == PA.QUIET_SUMMARY.format(k=1, names="name") and b["quiet_open"] is False
    assert b["quiet_summary"].startswith("1 more past A+ name — ")
    assert b["empty_text"] is None


def test_over_the_card_limit_the_rest_go_to_the_list(monkeypatch):
    monkeypatch.setattr(GC, "TILE_LIMIT_MAX", 3)
    names = ["N%02d" % i for i in range(6)]
    st = store([claim(s, FRI, 10, i) for i, s in enumerate(names)], [],
               [read(s, FRI, rvol=10.0 - i) for i, s in enumerate(names)] + [read(s, MON) for s in names])
    b = blk(st)
    assert [t["symbol"] for t in b["_tiles"]] == names[:3]
    assert [q["symbol"] for q in b["quiet"]] == names[3:] and {q["why"] for q in b["quiet"]} == {"over_limit"}
    assert b["n_over"] == 3 and b["n_cards"] == 3
    assert b["shown_text"] == PA.SHOWN_TEXT.format(lim=3, n=6, b=3)
    assert b["quiet_summary"] == PA.QUIET_SUMMARY_OVER.format(k=3, names="names", a=0, b=3, lim=3)
    assert b["quiet"][0]["text"].endswith(" · past the first 3 cards")
    assert len(b["_tiles"]) <= GC.TILE_LIMIT_MAX


def test_no_card_at_all_the_list_is_served_open_with_a_line():
    st = day_store()
    b = blk(st, reads_by={})
    assert b["n_cards"] == 0 and len(b["quiet"]) == b["n"] == 9
    assert b["empty_text"] == PA.NO_CARDS_TEXT.format(n=9, names="names") and b["quiet_open"] is True
    assert b["quiet_summary"] == PA.QUIET_SUMMARY_ONLY.format(k=9, names="names") and "more" not in b["quiet_summary"]
    assert {q["why"] for q in b["quiet"]} == {"no_chart"}


def test_NEGATIVE_no_member_serves_the_empty_line_and_a_closed_empty_list():
    b = blk(store())
    assert b["n"] == 0 and b["quiet"] == [] and b["quiet_open"] is False and b["quiet_summary"] is None
    assert b["empty_text"] == PA.EMPTY_TEXT.format(keep=WC.RUNNERS_KEEP_SESSIONS)


def test_NEGATIVE_a_raising_card_is_a_list_row_card_fault_never_dropped(caplog):
    st = day_store()
    rb = {d["symbol"]: d for d in st.reads(MON)}
    rb["SFIX"] = dict(rb["SFIX"], tile={"bars5": "junk"})
    rb["ELPW"] = dict(rb["ELPW"], tile="junk")
    with caplog.at_level("WARNING"):
        b = blk(st, reads_by=rb)
    rows = {q["symbol"]: q for q in b["quiet"]}
    assert rows["SFIX"]["why"] == rows["ELPW"]["why"] == "card_fault"
    assert sum("card SFIX failed" in r.getMessage() for r in caplog.records) == 1
    assert sorted(order_of(b)) == sorted(DAY_ORDER)


# ── the card ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_card_with_three_rings_has_unique_keys_and_info_rows_carry_ok_none():
    b = blk(day_store())
    g = {t["symbol"]: t for t in b["_tiles"]}["EVRL"]["gajjala"]
    keys = [c["key"] for c in g["criteria"]]
    assert keys == ["aplus_1", "aplus_2", "aplus_3", "activity"] and len(set(keys)) == len(keys)
    assert [c["ok"] for c in g["criteria"]] == [True, True, True, None]
    assert g["setup"] == GC.PAST_APLUS_SUB and g["state"] == PA.STATE and g["plan_text"] is None
    assert g["missed"] == [] and g["unjudged"] == []
    assert g["criteria"][0]["value"].startswith("💋 EMA Kiss & Fly rang ")
    assert g["criteria"][3]["value"] == "+12.0% on the day"                   # a missing RVOL half is dropped
    assert all("id" not in r for r in g["past_aplus"]["rings"])
    cabo = {t["symbol"]: t for t in b["_tiles"]}["CABO"]
    assert cabo["markers"] == [] and cabo["bands"] == [] and cabo["lines"] == []
    assert cabo["gajjala"]["criteria"][0]["value"] == PA.RING_TEXT.format(
        setup="🎾 Reversal Squeeze", ring_date=RS._dayword(D04), ring_at="15:56", trigger=RS._px(2.175),
        high=RS._px(round(2.175 * 1.286, 4)), at="11:02", date=RS._dayword(D04), pct=RN.pct_show(28.6),
        frm="09:45", to="20:00")
    act = cabo["gajjala"]["criteria"][-1]
    assert act["label"] == PA.ACT_LABEL.format(day=RS._dayword(FRI)) and act["value"].endswith(" · +168.7% on the day")


def test_card_draws_the_other_frame_when_the_asked_one_has_no_bars():
    st = store([claim("F15", FRI, 10, 0)], [], [read("F15", MON, tile={"bars5": [], "bars15": bars(MON, 4)})])
    b = blk(st)
    assert b["_tiles"][0]["tf"] == "15m" and len(b["_tiles"][0]["bars"]) == 4


# ── the board (tab.build wiring) ────────────────────────────────────────────────────────────────────────────────
def test_board_serves_the_sub_by_key_in_the_served_order(monkeypatch):
    st = day_store()
    out = board(st, monkeypatch=monkeypatch, seam=Spy(body()))
    assert out["sub"] == GC.PAST_APLUS_SUB and out["sub_resolved_from"] == "param"
    assert set(out["past_aplus"]) == set(PA.BLOCK_KEYS)
    assert [t["symbol"] for t in out["tiles"]] == ["CABO", "SFIX", "ELPW", "AXG", "LAES", "EVRL", "OLDNEW", "NOREAD"]
    assert out["empty_note"] is None
    json.dumps(out, allow_nan=False)


def test_board_broker_names_last_among_the_cards(monkeypatch):
    st = day_store()
    monkeypatch.setattr(ST, "broker_flags", lambda s: (("CABO",), False))
    out = board(st, monkeypatch=monkeypatch, seam=Spy(body()))
    assert [t["symbol"] for t in out["tiles"]][-1] == "CABO" and out["tiles"][0]["symbol"] == "SFIX"


def test_board_default_limit_serves_more_than_24_cards(monkeypatch):
    names = ["M%02d" % i for i in range(GC.TILE_LIMIT_DEFAULT + 3)]
    st = store([claim(s, FRI, 10, i % 60) for i, s in enumerate(names)], [], [read(s, MON) for s in names])
    out = board(st, monkeypatch=monkeypatch, seam=Spy(body()))
    assert len(out["tiles"]) == len(names) > GC.TILE_LIMIT_DEFAULT


def test_board_no_card_serves_the_no_cards_line_as_the_empty_note(monkeypatch):
    st = store([claim("ONE", FRI, 10, 0), claim("TWO", THU, 10, 0)])
    out = board(st, monkeypatch=monkeypatch, seam=Spy(body()))
    assert out["tiles"] == [] and out["empty_note"] == PA.NO_CARDS_TEXT.format(n=2, names="names")
    assert out["past_aplus"]["quiet_open"] is True


def test_NEGATIVE_ring_read_raises_serves_the_fault_never_an_exception(monkeypatch):
    st = day_store()

    def boom(dates, *, stores):
        raise L.LedgerReadError("down")
    monkeypatch.setattr(RS, "aplus_rings", boom)
    out = board(st, monkeypatch=monkeypatch, seam=Spy(body()))
    assert out["past_aplus"] is None and out["tiles"] == [] and out["empty_note"] == PA.FAULT_TEXT


def test_NEGATIVE_activity_with_no_handle_is_the_same_fault_path(monkeypatch):
    st = day_store()
    monkeypatch.setattr(PA, "activity", lambda *a, **k: (_ for _ in ()).throw(LookupError("no handle")))
    out = board(st, monkeypatch=monkeypatch, seam=Spy(body()))
    assert out["past_aplus"] is None and out["tiles"] == [] and out["empty_note"] == PA.FAULT_TEXT


def test_NEGATIVE_notes_unread_still_lists_every_name_not_measured(monkeypatch):
    st = day_store()
    monkeypatch.setattr(RT, "_notes", lambda dates, stores: None)
    b = blk(st)
    assert sorted(order_of(b)) == sorted(DAY_ORDER) and b["notes_fault_text"] == PA.NOTES_FAULT_TEXT
    labels = [t["gajjala"]["state_label"] for t in b["_tiles"]]
    assert all("not measured yet" in s for s in labels)


@pytest.mark.parametrize("variant", [V.GG1, V.GGA], ids=["gg1", "gga"])
def test_NEGATIVE_one_minute_and_audited_fall_to_the_default_sub(variant, monkeypatch):
    st = day_store()
    out = board(st, monkeypatch=monkeypatch, seam=Spy(body()), variant=variant)
    assert out["sub"] == GC.DEFAULT_SUB and out["sub_resolved_from"] == "default" and "past_aplus" not in out
    kw = dict(store=st, session=MON, reads_by={}, listed={}, pm_syms=set(), post_syms=set(), potentials=[])
    assert GT.resolve_sub(GC.PAST_APLUS_SUB, "", v=variant, **kw) == (GC.DEFAULT_SUB, "default")
    assert GT.resolve_sub(GC.PAST_APLUS_SUB, "", **kw) == (GC.PAST_APLUS_SUB, "param")
    assert GT.resolve_sub("no_such_sub", "", **kw) == (GC.DEFAULT_SUB, "default")


def test_NEGATIVE_the_strip_is_untouched(monkeypatch):
    st = day_store()
    pa = board(st, monkeypatch=monkeypatch, seam=Spy(body()))
    bf = board(st, "bull_flag", monkeypatch=monkeypatch, seam=Spy(body()))
    assert GC.PAST_APLUS_SUB not in [s["key"] for s in pa["subs"]] and pa["subs"] == bf["subs"]
    assert GC.PAST_APLUS_SUB not in GT.SUB_KEYS and GC.PAST_APLUS_SUB not in GC.GG5_ONLY_SUBS
    assert len(GC.SUBS) == 15 and GC.DEFAULT_SUB == "bull_flag"
    assert "past_aplus" not in bf


def test_NEGATIVE_no_other_sub_carries_the_key(monkeypatch):
    st = day_store()
    for k, _e, _l in GC.SUBS:
        out = board(st, k, monkeypatch=monkeypatch, seam=Spy(body()))
        assert "past_aplus" not in out, k


# ── 🅿️ (owner only, after the order) ────────────────────────────────────────────────────────────────────────────
PBODY = body({
    "CABO": prow({"2026-12-11": "0.3%"}, summary="🅿️ printed on 1 of the 1 session on file: Fri 12-11 0.3%"),
    "SFIX": prow({}, summary="no 🅿️ on the 1 session on file"),
    "EVRL": prow({}, summary="no 🅿️ on the 1 session on file"),
    "EH": prow({"2026-12-11": "38%", "2026-12-08": "12%"}, count_text="#2",
               summary="🅿️ #2 — printed on 2 of the 2 sessions on file"),
    "LAES": prow({"2026-12-11": "×1.2"}, summary="🅿️ printed on 1 of the 1 session on file: Fri 12-11 ×1.2"),
}, on_file=("2026-12-08", "2026-12-11"), note_="🅿️ is on file for 2 of the last 10 sessions (since Tue 12-08)")


def test_ptag_words_owner_reads_every_a_plus_day():
    spy = Spy(PBODY)
    b = blk(day_store(), owner=True, ptags=spy)
    assert len(spy.calls) == 1 and spy.calls[0][0] == MON and sorted(spy.calls[0][1]) == sorted(DAY_ORDER)
    t = {x["symbol"]: x for x in b["_tiles"]}
    cabo = t["CABO"]["gajjala"]["criteria"][-1]
    assert cabo == {"key": "ptag", "label": PA.PTAG_LABEL, "ok": None, "need": "",
                    "value": "A+ day %s: 🅿️ not on file · %s" % (RS._dayword(D04), PBODY["by"]["CABO"]["summary"])}
    laes = t["LAES"]["gajjala"]["criteria"][-1]["value"]
    assert laes.startswith("A+ day %s: 🅿️ ×1.2 · " % RS._dayword(FRI))
    sfix = t["SFIX"]["gajjala"]["criteria"][-1]["value"]
    assert sfix.startswith("A+ day %s: 🅿️ not on file" % RS._dayword(FRI)) is False
    assert sfix.startswith("A+ day %s: no 🅿️" % RS._dayword(FRI))
    evrl = t["EVRL"]["gajjala"]["criteria"]
    assert evrl[-1]["value"] == ("A+ day %s: 🅿️ not on file · A+ day %s: 🅿️ not on file · no 🅿️ on the 1 session "
                                 "on file" % (RS._dayword(WED), RS._dayword(D01)))   # two rings on one date → ONE part
    assert [c["key"] for c in evrl] == ["aplus_1", "aplus_2", "aplus_3", "activity", "ptag"]
    eh = {q["symbol"]: q for q in b["quiet"]}["EH"]
    assert eh["ptag_text"] == "A+ day %s: 🅿️ 12%% · %s" % (RS._dayword(TUE), PBODY["by"]["EH"]["summary"])
    assert b["ptag_note"] == PBODY["note"]
    assert t["CABO"]["gajjala"]["past_aplus"]["ptag"] == {"count": 1, "count_text": None}
    assert t["AXG"]["gajjala"]["past_aplus"]["ptag"] == {"count": None, "count_text": None}   # a name the body lacks
    assert t["AXG"]["gajjala"]["criteria"][-1] == {"key": "ptag", "label": PA.PTAG_LABEL, "need": "", "ok": None,
                                                   "value": "A+ day %s: 🅿️ not on file" % RS._dayword(WED)}
    for x in b["_tiles"]:                                                       # the pill never carries a 🅿️ word
        assert "🅿" not in x["gajjala"]["state_label"]


def _ptag_free(b):
    b = copy.deepcopy(b)
    for t in b["_tiles"]:
        t["gajjala"]["criteria"] = [c for c in t["gajjala"]["criteria"] if c["key"] != "ptag"]
        t["gajjala"]["past_aplus"].pop("ptag", None)
    for q in b["quiet"]:
        q["ptag_text"] = None
    b["ptag_note"] = None
    return b


@pytest.mark.parametrize("owner", [False, None, "yes", 1, object()], ids=["false", "none", "str", "one", "obj"])
def test_NEGATIVE_owner_gate_the_seam_is_never_called(owner):
    spy = Spy(boom=True)
    b = blk(day_store(), owner=owner, ptags=spy)
    assert spy.calls == [] and b["ptag_note"] is None
    assert all(q["ptag_text"] is None for q in b["quiet"])
    for t in b["_tiles"]:
        assert "ptag" not in t["gajjala"]["past_aplus"]
        assert all(c["key"] != "ptag" for c in t["gajjala"]["criteria"])
    assert "🅿" not in json.dumps(b["quiet"], ensure_ascii=False) + json.dumps(
        [t["gajjala"] for t in b["_tiles"]], ensure_ascii=False)


def test_NEGATIVE_owner_payload_minus_the_tags_equals_the_non_owner_payload(monkeypatch):
    st = day_store()
    seam = Spy(PBODY)
    own = board(st, monkeypatch=monkeypatch, seam=seam, owner=True)
    other = board(st, monkeypatch=monkeypatch, seam=Spy(boom=True), owner=False)
    assert len(seam.calls) == 1

    def strip(o):
        o = copy.deepcopy(o)
        for k in ("broker_flags", "day_read"):                                  # the existing owner-only keys
            o.pop(k, None)
        for t in o["tiles"]:
            t["gajjala"]["criteria"] = [c for c in t["gajjala"]["criteria"] if c["key"] != "ptag"]
            t["gajjala"]["past_aplus"].pop("ptag", None)
        for q in o["past_aplus"]["quiet"]:
            q["ptag_text"] = None
        o["past_aplus"]["ptag_note"] = None
        return o
    assert strip(own) == strip(other)
    assert own != other                                                         # the owner did get words


SEAMS = {
    "none": lambda s, n: None,
    "off": lambda s, n: body(state="off", on_file=()),
    "zero": lambda s, n: body({x: prow({}, count=0, summary="no 🅿️") for x in n}),
    "adversarial": lambda s, n: body({n[-1]: prow({"2026-12-11": "99%"}, count=9, count_text="#9",
                                                   summary="#9 #9 #9")}),
}


@pytest.mark.parametrize("name", sorted(SEAMS))
def test_NEGATIVE_ptag_never_orders_or_splits(name):
    st = day_store()
    base = blk(st, owner=False)
    got = blk(st, owner=True, ptags=SEAMS[name])
    assert order_of(got) == order_of(base)
    assert [q["why"] for q in got["quiet"]] == [q["why"] for q in base["quiet"]]
    assert [t["symbol"] for t in got["_tiles"]] == [t["symbol"] for t in base["_tiles"]]
    assert _ptag_free(got) == _ptag_free(base)


def test_NEGATIVE_order_key_members_activity_reference_no_seam_name():
    banned = {"ptags", "_ptags_default", "page_history", "ptag_words", "_apply_ptags", "hist", TAGS_PKG}
    for fn in (PA.order_key, PA.members, PA.activity):
        tree = ast.parse(inspect.getsource(fn))
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
                {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        assert not (names & banned), (fn.__name__, names & banned)


def test_NEGATIVE_the_seam_is_called_after_the_order_and_the_split(monkeypatch):
    events = []
    real_card, real_key = PA.card, PA.order_key

    def card_spy(*a, **k):
        events.append("card")
        return real_card(*a, **k)

    def key_spy(row):
        events.append("key")
        return real_key(row)

    def seam(s, n):
        events.append("seam")
        return PBODY
    monkeypatch.setattr(PA, "card", card_spy)
    monkeypatch.setattr(PA, "order_key", key_spy)
    blk(day_store(), owner=True, ptags=seam)
    assert events.count("seam") == 1 and events[-1] == "seam"
    assert "card" in events and "key" in events


def test_NEGATIVE_seam_faults_and_bad_bodies(caplog):
    st = day_store()
    base = _ptag_free(blk(st, owner=False))
    with caplog.at_level("WARNING"):
        b = blk(st, owner=True, ptags=Spy(boom=True))
    assert b["ptag_note"] == PA.PTAG_FAULT_TEXT and _ptag_free(b) == base
    assert all(q["ptag_text"] is None for q in b["quiet"])
    assert all(c["key"] != "ptag" for t in b["_tiles"] for c in t["gajjala"]["criteria"])
    assert sum("🅿️ read failed" in r.getMessage() for r in caplog.records) == 1
    err = blk(st, owner=True, ptags=Spy(body(state="error", note_="the body's own fault line")))
    assert err["ptag_note"] == "the body's own fault line"
    err2 = blk(st, owner=True, ptags=Spy(body(state="error")))
    assert err2["ptag_note"] == PA.PTAG_FAULT_TEXT
    off = blk(st, owner=True, ptags=Spy(body(state="off", on_file=())))
    assert off["ptag_note"] is None and _ptag_free(off) == base
    assert all(c["key"] != "ptag" for t in off["_tiles"] for c in t["gajjala"]["criteria"])
    assert blk(st, owner=True, ptags=lambda s, n: None)["ptag_note"] == PA.PTAG_FAULT_TEXT


def test_NEGATIVE_bad_values_in_the_body_print_no_part_and_never_none_or_nan():
    bad = body({"CABO": {"days": {"2026-12-04": 38.0}, "count": "x", "count_text": 3, "summary": float("nan")},
                "SFIX": {"days": {"2026-12-11": None}, "count": None, "summary": None},
                "ELPW": "junk"}, on_file=("2026-12-11", "2026-12-04"), note_=float("nan"))
    b = blk(day_store(), owner=True, ptags=Spy(bad))
    t = {x["symbol"]: x for x in b["_tiles"]}
    assert all(c["key"] != "ptag" for c in t["CABO"]["gajjala"]["criteria"])   # its only day held a number → no part
    assert all(c["key"] != "ptag" for c in t["SFIX"]["gajjala"]["criteria"])
    assert t["CABO"]["gajjala"]["past_aplus"]["ptag"] == {"count": None, "count_text": None}
    elpw = [c for c in t["ELPW"]["gajjala"]["criteria"] if c["key"] == "ptag"]
    assert elpw and elpw[0]["value"] == "A+ day %s: 🅿️ not on file" % RS._dayword(THU)
    assert b["ptag_note"] is None
    s = json.dumps(b, ensure_ascii=False, allow_nan=False, default=str)
    for w in ("None", "nan", "NaN"):
        assert w not in s.replace("NOREAD", ""), w


def test_ptag_words_unit():
    rings = [{"symbol": "X", "date": "2026-12-11"}, {"symbol": "X", "date": "2026-12-11"},
             {"symbol": "X", "date": "2026-12-04"}]
    h = body({"X": prow({"2026-12-11": "38%"}, summary="S")}, on_file=("2026-12-11",))
    assert PA.ptag_words(rings, h) == "A+ day %s: 🅿️ 38%% · A+ day %s: 🅿️ not on file · S" % (
        RS._dayword(FRI), RS._dayword(D04))
    assert PA.ptag_words([], h) is None and PA.ptag_words(rings, None) is None
    assert PA.ptag_words([{"symbol": "Y", "date": None}], h) is None


# ── source guards ───────────────────────────────────────────────────────────────────────────────────────────────
def _imports(tree):
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(a.name, node) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            out += [((node.module or "") + "." + a.name, node) for a in node.names]
    return out


def test_NEGATIVE_source_guards():
    tree = ast.parse(SRC)
    mods = [m for m, _n in _imports(tree)]
    for bad in ("requests", "httpx", "urllib", "aiohttp", "alpaca", "massive", "polygon", "finnhub", "yfinance"):
        assert not any(bad in m for m in mods), bad
    tag_imports = [(m, n) for m, n in _imports(tree) if TAGS_PKG in m]
    assert [m for m, _n in tag_imports] == ["chart_maps.%s.serve" % TAGS_PKG]
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_ptags_default")
    assert any(n is tag_imports[0][1] for n in ast.walk(fn))                   # lazy, inside _ptags_default only
    for c in TAG_COLLS:
        assert c not in SRC
    nums = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))
            and not isinstance(n.value, bool)}
    assert not nums & {10, 15, 80, 24, 25}, nums & {10, 15, 80, 24, 25}
    assert not B_WORD.search(SRC)
    for w in ("gg_tags", "tape_tags"):
        assert w not in TAB_SRC, w                                              # G5 re-asserted on the two inserts
    assert "PAST_APLUS_SUB" in TAB_SRC


def test_NEGATIVE_no_ptag_word_in_a_key_every_viewer_is_served():
    for w in (PA.RULE_TEXT, PA.TITLE, PA.ORDER_NOTE, PA.STATE_MEASURED, PA.STATE_UNMEASURED, PA.STATE_SPLIT,
              PA.QUIET_TEXT, PA.QUIET_TEXT_OVER, PA.RING_TEXT, PA.RING_UNMEASURED, PA.COUNTS_TEXT, PA.EMPTY_TEXT,
              PA.NO_CARDS_TEXT):
        assert "🅿" not in w, w


def test_constant_and_display_only():
    assert GC.PAST_APLUS_SUB == "past_aplus" == PA.SUB
    assert "UNMEASURED" in PA.RULE_TEXT and "no gate" in PA.RULE_TEXT


# ── the golden (the real tab.build, owner, the seam faked) ──────────────────────────────────────────────────────
GOLDEN_BODY = body({
    "CABO": prow({"2026-12-11": "0.3%"},
                 summary="🅿️ printed on 1 of the 1 session on file: Fri 12-11 0.3%; 0 of the 1 at or over the ⓘ's "
                         "25% cut"),
    "SFIX": prow({}, summary="no 🅿️ on the 1 session on file"),
    "EH": prow({"2026-12-11": "38%"}, summary="🅿️ printed on 1 of the 1 session on file: Fri 12-11 38%; 1 of the 1 "
                                              "at or over the ⓘ's 25% cut"),
}, on_file=("2026-12-11",), note_="🅿️ is on file for 1 of the last 10 sessions (since Fri 12-11) — an A+ day before "
                                  "that shows \"not on file\".")


def golden_text(monkeypatch) -> str:
    out = board(day_store(), monkeypatch=monkeypatch, seam=lambda s, n: copy.deepcopy(GOLDEN_BODY), owner=True)
    return json.dumps(out, ensure_ascii=False, indent=1, allow_nan=False) + "\n"


def test_golden_board_is_the_real_build(monkeypatch):
    text = golden_text(monkeypatch)
    if os.environ.get(REGEN_ENV) == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(text, encoding="utf-8")
        FE_FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FE_FIXTURE.write_text(text, encoding="utf-8")
    assert GOLDEN.exists(), "regenerate: %s=1" % REGEN_ENV
    assert json.loads(GOLDEN.read_text(encoding="utf-8")) == json.loads(text), "golden stale — regenerate: %s=1" % REGEN_ENV
    g = json.loads(text)
    assert g["sub"] == GC.PAST_APLUS_SUB and [t["symbol"] for t in g["tiles"]][:4] == ["CABO", "SFIX", "ELPW", "AXG"]
    evrl = next(t for t in g["tiles"] if t["symbol"] == "EVRL")
    keys = [c["key"] for c in evrl["gajjala"]["criteria"]]
    assert keys[:3] == ["aplus_1", "aplus_2", "aplus_3"] and len(set(keys)) == len(keys)
    assert g["past_aplus"]["quiet"] and g["past_aplus"]["quiet"][0]["ptag_text"]
    assert g["past_aplus"]["ptag_note"] == GOLDEN_BODY["note"]


def test_golden_fe_fixture_is_the_same_bytes():
    assert FE_FIXTURE.exists() and GOLDEN.exists()
    assert FE_FIXTURE.read_bytes() == GOLDEN.read_bytes()


def test_golden_is_deterministic(monkeypatch):
    assert golden_text(monkeypatch) == golden_text(monkeypatch)


# ── refix 2026-12-13: a stored NaN session_pct never reaches a served line; "1 … name" ────────────────────────────
def _act_row(rv, *, gain=None):
    return {"symbol": "X", "rings": [], "act": {"rv": rv, "rvol": PA._fin((rv or {}).get("rvol")), "gain": gain}}


def test_act_text_keeps_the_rvol_words_on_a_finite_session_pct():
    rv = {"rvol": 5.0, "basis": "actual", "session_pct": 40}
    assert PA.act_text(_act_row(rv), FRI) == "5.00× so far (40% of the session done)"
    assert PA.act_text(_act_row(dict(rv, session_pct=None)), FRI) == "5.00× so far — the session is not over"
    assert PA.act_text(_act_row({"rvol": 5.0, "basis": "actual"}), FRI) == "5.00× so far — the session is not over"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), "nan", True])
def test_NEGATIVE_non_finite_session_pct_drops_the_rvol_words(bad):
    rv = {"rvol": 5.0, "basis": "actual", "session_pct": bad}
    assert PA.act_text(_act_row(rv), FRI) == PA.DASH
    txt = PA.act_text(_act_row(rv, gain=12.5), FRI)
    assert "nan" not in txt.lower() and "inf" not in txt.lower() and "×" not in txt
    assert txt.endswith(" on the day")
    proj = PA.act_text(_act_row(dict(rv, basis="projected")), FRI)
    assert proj == PA.DASH


def test_NEGATIVE_nan_session_pct_on_the_page_card_and_list_row():
    prev = [read("NANP", FRI, rvol=5.0, gain=3.0), read("NANQ", FRI, rvol=4.0)]
    for d in prev:
        d["ctx"]["rvol"]["session_pct"] = float("nan")
    st = store([claim("NANP", FRI, 10, 0), claim("NANQ", FRI, 10, 1)], [],
               prev + [read("NANP", MON), read("NANQ", MON, tile=None)])
    b = blk(st)
    assert [t["symbol"] for t in b["_tiles"]] == ["NANP"] and [q["symbol"] for q in b["quiet"]] == ["NANQ"]
    served = [c["value"] for t in b["_tiles"] for c in t["gajjala"]["criteria"]] + [q["text"] for q in b["quiet"]]
    assert not any("nan" in w.lower() for w in served), served
    act = next(c["value"] for c in b["_tiles"][0]["gajjala"]["criteria"] if c["key"] == "activity")
    assert act == PA.ACT_GAIN_ONLY.format(gain=GT._pct(3.0))
    assert b["quiet"][0]["text"].endswith(" · " + PA.DASH)
    assert b["_tiles"][0]["gajjala"]["past_aplus"]["rvol"] == 5.0               # the order still reads the finite RVOL


def test_names_word_is_singular_only_for_one():
    assert PA.names_word(1) == "name"
    for k in (0, 2, 9):
        assert PA.names_word(k) == "names"
    assert PA.QUIET_SUMMARY.format(k=1, names=PA.names_word(1)) == "1 more past A+ name — no chart this session"
    assert PA.QUIET_SUMMARY_ONLY.format(k=1, names=PA.names_word(1)).startswith("1 past A+ name — ")
    assert PA.NO_CARDS_TEXT.format(n=1, names=PA.names_word(1)).startswith("1 past A+ name — ")
    assert " 1 name · " in PA.TITLE.format(n=1, names=PA.names_word(1), keep=WC.RUNNERS_KEEP_SESSIONS)


def test_NEGATIVE_one_name_with_no_card_never_reads_names():
    b = blk(store([claim("ONE", FRI, 10, 0)]), reads_by={})
    assert b["n"] == 1 and b["n_cards"] == 0
    for w in (b["title"], b["empty_text"], b["quiet_summary"]):
        assert "1 names" not in w, w
    assert " 1 name · " in b["title"]
    assert b["empty_text"].startswith("1 past A+ name — ")
    assert b["quiet_summary"] == "1 past A+ name — no chart this session"
