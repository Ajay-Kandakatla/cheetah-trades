"""🅰️ Past A+ with another A+ system on the page — the `others=` seam of `chart_maps.gajjala.past_aplus` (SPEC lukaplus
rev 2 §3.3, §4 be-page, 2026-12-14).

Ajay 2026-12-14, verbatim: "did the A+ scans finish are we adding tags now if the A+ is based on  Gajjals vs Stock fessor
and also can you pull A+ from Luks also please" · "Add Luks".

Hermetic: the 🚩 part is the 12-13 file's REAL fake store (`day_store()`, real claims / notes / reads); the other system
answers through a FAKE source read of the frozen §3.0 shape (`others=` or a monkeypatched `_others_default`) — no
dependency on the Luk adapter, except the JOINT test at the end (`pytest.importorskip`), which runs the REAL adapter over
`test_luk_ledger.make_store` through the REAL `tab.build`.

Golden: tests/fixtures/gajjala/past_aplus_luk_board_2026_12_14.json = the real `tab.build("past_aplus", owner=True)` over
`day_store()` + the fake read below; the FE fixture frontend/src/components/__fixtures__/gajjala_past_aplus_luk_2026_12_14.json
holds the SAME bytes. Regen (only after a deliberate wording / rule change):
  PAST_APLUS_LUK_GOLDEN_REGEN=1 .venv/bin/python -m pytest tests/test_gajjala_past_aplus_luk_2026_12_14.py -k golden -p no:cacheprovider
"""
from __future__ import annotations

import ast
import copy
import inspect
import itertools
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import past_aplus as PA
from chart_maps.gajjala import store as ST
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import runners as RN
from chart_maps.gajjala_watch import runseat as RS
from tests import test_gajjala_past_aplus_2026_12_13 as PT
from tests.test_gajjala_store import FakeColl  # noqa: F401  (the store's fake, via PT.store)
from tests.test_luk_ledger import cache  # noqa: F401  (the 🥇 grader's house-cache stub, for the JOINT test)

MON, FRI, THU, WED, TUE, D04, D01 = PT.MON, PT.FRI, PT.THU, PT.WED, PT.TUE, PT.D04, PT.D01
NOW = PT.NOW
BACKEND = Path(__file__).resolve().parents[1]
GOLDEN = BACKEND / "tests" / "fixtures" / "gajjala" / "past_aplus_luk_board_2026_12_14.json"
FE_FIXTURE = BACKEND.parent / "frontend" / "src" / "components" / "__fixtures__" / "gajjala_past_aplus_luk_2026_12_14.json"
REGEN_ENV = "PAST_APLUS_LUK_GOLDEN_REGEN"
SRC = Path(PA.__file__).read_text(encoding="utf-8")
B_WORD = re.compile("b" + "ounc", re.I)
GG_CRIT = re.compile(r"^(aplus_\d+|activity|ptag)$")
GG_NAMES = set(PT.DAY_ORDER)
FROM_APLUS = "from A+"
SPAN = "regular session only, from the fill to the exit"


@pytest.fixture(autouse=True)
def _no_override(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


# ── the fake source read (frozen §3.0 shape) ────────────────────────────────────────────────────────────────────
def oring(d, *, sym="X", at="10:05", setup="pullback_reversal", result="stopped −1.0R", best_pct=3.0, sessions=1,
          graded=True, trigger=2.0, detail="filled 2.00 at 10:06 · stopped 11:00", state="stopped", **over):
    r = {"id": "%s|%s|%s|aplus" % (d.isoformat(), sym, setup), "date": d.isoformat(), "at_et": at, "setup": setup,
         "setup_label": "Pullback reversal", "trigger": trigger, "line": "shadow", "rang_text": "rang %s ET" % at,
         "state": state, "graded": graded, "result": result, "detail": detail, "best_pct": best_pct, "best_r": 1.2,
         "sessions": sessions}
    r.update(over)
    return r


def src(names, **over) -> dict:
    e = {"key": "luk", "tag": "🥇", "name": "Luk", "state": "ok", "fault_text": "",
         "empty_text": "No 🥇 Luk A+ recorded in these sessions.", "tag_title": "🥇 = a Luk A+ (served hover words).",
         "rule_text": "🥇 rows are served rule words.", "best_span": SPAN, "names": names}
    e.update(over)
    return e


def seam(*entries):
    def f(win):
        f.calls.append(list(win))
        return copy.deepcopy(list(entries))
    f.calls = []
    return f


def names_main() -> dict:
    return {
        "LCARD": [oring(THU, sym="LCARD", result="stopped −2.6R", best_pct=34.2, sessions=5)],
        "LACT": [oring(D01, sym="LACT", result="no entry", best_pct=None, sessions=None, state="no_entry")],
        "LROW2": [oring(FRI, sym="LROW2", result="not graded yet", graded=False, best_pct=None, sessions=None,
                        state="pending", detail="not graded yet")],
        "LROWZ": [oring(FRI, sym="LROWZ", at="09:31", result="no entry", best_pct=None, state="no_entry")],
        "LROWA": [oring(FRI, sym="LROWA", at="15:50", result="closed −0.4R", best_pct=2.0, sessions=0)],
        "LOLD": [oring(D04, sym="LOLD", result="open +1.0R", best_pct=12.5, sessions=1, state="open"),
                 oring(D01, sym="LOLD", result="stopped −1.0R")],
        "SFIX": [oring(FRI, sym="SFIX", result="open +3.7R", best_pct=46.1, sessions=4, state="open")],
        "EH": [oring(TUE, sym="EH", result="closed −11.7R", best_pct=15.2, sessions=1, state="ema9_close")],
    }


OTHER_ONLY = ["LCARD", "LACT", "LROW2", "LROWA", "LROWZ", "LOLD"]
OTHER_ROWS = ["LACT", "LROW2", "LROWA", "LROWZ", "LOLD"]


def lstore():
    """The 12-13 day + the other system's names: LCARD has a 5-minute chart on the board session and a read on the
    activity day; LACT a read on the activity day, no chart; the rest neither."""
    st = PT.day_store()
    c = st.coll(ST.READS)
    for d in (PT.read("LCARD", FRI, rvol=3.0, gain=5.0), PT.read("LCARD", MON), PT.read("LACT", FRI, rvol=2.0, gain=1.0)):
        c.docs[d["_id"]] = copy.deepcopy(d)
    return st


def blk(st=None, entries=None, **kw):
    st = st if st is not None else lstore()
    others = kw.pop("others", None)
    if others is None:
        others = seam(*(entries if entries is not None else [src(names_main())]))
    return PT.blk(st, others=others, **kw)


def base(st=None, **kw):
    return PT.blk(st if st is not None else lstore(), **kw)


def gg_part(b, names=GG_NAMES):
    tiles, quiet = [], []
    for t in b["_tiles"]:
        if t["symbol"] not in names:
            continue
        t = copy.deepcopy(t)
        for k in PA.SRC_TILE_KEYS:
            t.pop(k, None)
        g = t["gajjala"]
        g["criteria"] = [c for c in g["criteria"] if GG_CRIT.match(c["key"])]
        for k in PA.SRC_PA_KEYS:
            g["past_aplus"].pop(k, None)
        tiles.append(t)
    for q in b["quiet"]:
        if q["symbol"] in names:
            quiet.append({k: v for k, v in q.items() if k not in PA.SRC_QUIET_KEYS})
    return tiles, quiet


def syms(b):
    return [t["symbol"] for t in b["_tiles"]], [q["symbol"] for q in b["quiet"]]


def served_strings(b) -> list:
    out = [b.get(k) for k in ("title", "counts_text", "order_note", "rule_text", "shown_text", "empty_text",
                              "quiet_summary", "src_counts_text", "src_note")]
    for o in b.get("others") or []:
        out += [o.get(k) for k in ("summary", "fault_text", "empty_text", "partial_text")]
    return [s for s in out if isinstance(s, str)]


def identities(b, n_gg_cards, n_gg_rows, n_gg_over):
    others = b["others"]
    assert b["n"] == b["n_gg"] + sum(o["n_only"] for o in others)
    assert b["n_cards"] + len(b["quiet"]) == b["n"]
    assert b["n_cards"] == n_gg_cards + sum(o["n_cards"] for o in others) == len(b["_tiles"])
    assert len(b["quiet"]) == n_gg_rows + sum(o["n_rows"] for o in others)
    assert b["n_over"] == n_gg_over + sum(o["n_over"] for o in others)
    for s in served_strings(b):
        assert not re.search(r"(?<!\d)[-−]\d", s), s


# ── none registered = main's block ──────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_none_registered_is_mains_block_and_nothing_is_imported(monkeypatch):
    calls = []
    monkeypatch.setattr(PA, "_plan_others", lambda *a: calls.append("plan"))
    monkeypatch.setattr(PA, "_apply_others", lambda *a: calls.append("apply"))
    monkeypatch.delitem(sys.modules, "chart_maps.aplus_sources", raising=False)
    before = set(sys.modules)
    b = PT.blk(PT.day_store(), owner=True, ptags=PT.Spy(PT.PBODY))
    assert calls == [] and "chart_maps.aplus_sources" not in sys.modules
    assert {m for m in set(sys.modules) - before if "aplus_sources" in m} == set()
    s = json.dumps(b, ensure_ascii=False, default=str)
    for k in PA.SRC_BLOCK_KEYS + PA.SRC_QUIET_KEYS + PA.SRC_PA_KEYS:
        assert '"%s"' % k not in s, k
    assert set(b) == set(PA.BLOCK_KEYS) | {"_tiles"}


def test_NEGATIVE_none_registered_the_12_13_golden_is_byte_identical(monkeypatch):
    assert PT.golden_text(monkeypatch) == PT.GOLDEN.read_text(encoding="utf-8")


def test_NEGATIVE_none_registered_returns_the_same_object(monkeypatch):
    seen = {}
    real = PA._with_others

    def spy(out, ctx, others):
        seen["in"] = out
        seen["out"] = real(out, ctx, others)
        return seen["out"]
    monkeypatch.setattr(PA, "_with_others", spy)
    PT.blk(PT.day_store())
    assert seen["out"] is seen["in"]


# ── other-only names ────────────────────────────────────────────────────────────────────────────────────────────
def test_other_only_names_sit_in_their_own_section_after_every_gg_name():
    b = blk()
    tiles, rows = syms(b)
    assert tiles == [t for t in syms(base())[0]] + ["LCARD"]                     # a card on a free seat, after 🚩's
    assert rows == ["EH"] + OTHER_ROWS
    q = {x["symbol"]: x for x in b["quiet"]}
    assert q["EH"]["section"] == PA.SRC_GG and all(q[s]["section"] == "luk" for s in OTHER_ROWS)
    assert all(q[s]["src_text"] == "🥇" and q[s]["other_text"] is None and q[s]["ptag_text"] is None
               for s in OTHER_ROWS)
    assert all(set(x) == set(PA.QUIET_KEYS) | set(PA.SRC_QUIET_KEYS) for x in b["quiet"])
    lc = b["_tiles"][-1]
    assert lc["src_text"] == "🥇" and lc["gajjala"]["past_aplus"]["sources"] == ["luk"]
    assert lc["src_title"] == "🥇 Luk A+ · %s" % RS._dayword(THU)
    assert [c["key"] for c in lc["gajjala"]["criteria"]] == ["luk_aplus_1", "activity"]
    assert lc["gajjala"]["criteria"][0]["label"] == "🥇 A+" and lc["gajjala"]["criteria"][0]["ok"] is None
    assert lc["gajjala"]["state_label"] == "🥇 A+ · %s · stopped −2.6R · best high +34%% in 5 sessions" % RS._dayword(THU)
    assert lc["gajjala"]["past_aplus"]["rings"] == [] and lc["gajjala"]["past_aplus"]["n_rings"] == 0
    oth = lc["gajjala"]["past_aplus"]["others"]["luk"]
    assert oth["n_rings"] == 1 and "id" not in oth["rings"][0]
    assert set(lc) == set(base()["_tiles"][0]) | set(PA.SRC_TILE_KEYS)


def test_other_only_order_read_first_then_newest_day_then_a_to_z_whatever_the_alert_time():
    b = blk()
    rows = [q["symbol"] for q in b["quiet"] if q["section"] == "luk"]
    assert rows == ["LACT", "LROW2", "LROWA", "LROWZ", "LOLD"]
    # LROWZ rang 09:31, LROWA 15:50 on the same day — A–Z, never the alert time [C7]
    keys = sorted(({"symbol": s, "rings": [], "act": None, "orings": [{"date": d, "at_et": a}]} for s, d, a in (
        ("ZZ", FRI.isoformat(), "09:30"), ("AA", FRI.isoformat(), "15:59"), ("MM", MON.isoformat(), "04:00"))),
        key=PA.order_key)
    assert [k["symbol"] for k in keys] == ["MM", "AA", "ZZ"]


def test_order_key_gains_only_the_orings_date_fallback():
    gg = {"symbol": "A", "rings": [{"date": FRI.isoformat()}], "act": None}
    oo = {"symbol": "A", "rings": [], "act": None, "orings": [{"date": FRI.isoformat()}]}
    assert PA.order_key(gg) == PA.order_key(oo)
    assert PA.order_key({"symbol": "A", "rings": [], "act": None}) == (2, 0, 0, 0.0, "A")


def test_both_name_once_in_gg_place_with_gg_pill_and_other_rows_after_every_existing_row():
    st = lstore()
    b0 = base(st, owner=True, ptags=PT.Spy(PT.PBODY))
    b = blk(st, owner=True, ptags=PT.Spy(PT.PBODY))
    assert syms(b)[0][:len(b0["_tiles"])] == syms(b0)[0]
    t0 = {x["symbol"]: x for x in b0["_tiles"]}
    t = {x["symbol"]: x for x in b["_tiles"]}
    sf = t["SFIX"]
    assert sf["src_text"] == "🚩 🥇" and sf["gajjala"]["past_aplus"]["sources"] == ["gg", "luk"]
    assert sf["src_title"] == "🚩 Gajjala A+ · %s · 🥇 Luk A+ · %s" % (RS._dayword(FRI), RS._dayword(FRI))
    assert sf["gajjala"]["state_label"] == t0["SFIX"]["gajjala"]["state_label"]
    n0 = len(t0["SFIX"]["gajjala"]["criteria"])
    assert sf["gajjala"]["criteria"][:n0] == t0["SFIX"]["gajjala"]["criteria"]
    assert [c["key"] for c in sf["gajjala"]["criteria"][n0:]] == ["luk_aplus_1"]
    assert [c["key"] for c in t0["SFIX"]["gajjala"]["criteria"]][-1] == "ptag"   # after the 🅿️ row too
    eh = {q["symbol"]: q for q in b["quiet"]}["EH"]
    eh0 = {q["symbol"]: q for q in b0["quiet"]}["EH"]
    assert eh["text"] == eh0["text"] and eh["ptag_text"] == eh0["ptag_text"] and eh["why"] == eh0["why"]
    assert eh["other_text"] == "🥇 A+ · %s · closed −11.7R · best high +15%% in 1 session" % RS._dayword(TUE)
    assert eh["src_text"] == "🚩 🥇" and eh["section"] == "gg"
    o = b["others"][0]
    assert o["n_both"] == 2 and o["n"] == len(names_main()) == 8 and o["n_only"] == len(OTHER_ONLY)
    assert b["n"] == len(GG_NAMES) + len(OTHER_ONLY) == 15
    assert sorted(syms(b)[0] + syms(b)[1]) == sorted(GG_NAMES | set(OTHER_ONLY))     # every name exactly once
    assert b["ptag_note"] == b0["ptag_note"]


def test_gg_only_names_carry_the_gg_tag_and_an_empty_others_map():
    b = blk()
    for t in b["_tiles"]:
        if t["symbol"] in GG_NAMES - {"SFIX"}:
            assert t["src_text"] == "🚩" and t["gajjala"]["past_aplus"]["sources"] == ["gg"]
            assert t["gajjala"]["past_aplus"]["others"] == {}
    evrl = {t["symbol"]: t for t in b["_tiles"]}["EVRL"]
    assert evrl["src_title"] == "🚩 Gajjala A+ · %s%s" % (RS._dayword(WED), PA.STATE_MORE.format(n=3))


def test_gg_only_with_the_system_registered_and_empty():
    b = blk(entries=[src({})])
    assert all(t["src_text"] == "🚩" for t in b["_tiles"]) and all(q["src_text"] == "🚩" for q in b["quiet"])
    assert all(q["section"] == "gg" for q in b["quiet"])
    o = b["others"][0]
    assert o["n"] == o["n_only"] == o["n_rows"] == 0 and o["summary"] is None and o["open"] is False
    assert o["empty_text"] == "No 🥇 Luk A+ recorded in these sessions." and o["fault_text"] is None
    assert b["empty_text"] is None
    assert b["title"] == "🅰️ Past A+ · 9 names · 🚩 9 Gajjala · 🥇 0 Luk · last %d sessions" % WC.RUNNERS_KEEP_SESSIONS
    assert b["src_counts_text"] == "🚩 9 Gajjala · 🥇 0 Luk · 0 in both"
    empty = blk(PT.store(), entries=[src({})])
    assert empty["empty_text"] == (PA.EMPTY_TEXT.format(keep=WC.RUNNERS_KEEP_SESSIONS) + " "
                                   + "No 🥇 Luk A+ recorded in these sessions.")


def test_block_words_title_counts_note_rule_order():
    b = blk()
    keep = WC.RUNNERS_KEEP_SESSIONS
    assert b["title"] == "🅰️ Past A+ · 15 names · 🚩 9 Gajjala · 🥇 8 Luk · last %d sessions" % keep
    assert b["src_counts_text"] == "🚩 9 Gajjala · 🥇 8 Luk · 2 in both"
    assert b["src_note"] == "🚩 = a Gajjala A+ alert. 🥇 = a Luk A+ (served hover words). " + PA.SRC_NOTE_BOTH
    b0 = base()
    dw = RS._dayword(FRI)
    tail = PA.ORDER_SRC_TAIL.format(tag="🥇", name="Luk", day=dw)
    assert b["order_note"] == b0["order_note"] + tail
    assert b["rule_text"] == ("Two systems' A+ on one page — 🚩 Gajjala and 🥇 Luk. " + b0["rule_text"]
                              + " 🥇 rows are served rule words." + tail + " " + PA.SRC_NOTE_BOTH)
    assert "newest A+ day first, then A–Z" in b["rule_text"]
    assert b["counts_text"] == PA.COUNTS_TEXT_SRC.format(cards=9, quiet=6)
    assert b["quiet_summary"] == PA.GG_FOLD_TAG + b0["quiet_summary"] and b["quiet_open"] is b0["quiet_open"]
    o = b["others"][0]
    assert o["summary"] == "🥇 5 more Luk A+ names — no chart this session" and o["open"] is False
    assert set(o) == set(PA.OTHER_KEYS) and o["partial_text"] is None and o["fault_text"] is None
    assert set(b) == set(PA.BLOCK_KEYS) | set(PA.SRC_BLOCK_KEYS) | {"_tiles"}
    identities(b, 8, 1, 0)


def test_the_activity_finds_gg_first_unchanged_then_one_for_other_only_names(monkeypatch):
    calls = []
    real = PA.activity

    def spy(st, day, names):
        calls.append((day, list(names)))
        return real(st, day, names)
    monkeypatch.setattr(PA, "activity", spy)
    blk()
    assert calls == [(FRI, sorted(GG_NAMES)), (FRI, sorted(OTHER_ONLY))]
    calls.clear()
    blk(entries=[src({"SFIX": names_main()["SFIX"]})])
    assert calls == [(FRI, sorted(GG_NAMES))]                                   # no other-only name → no second find


# ── the pill words [C4] ─────────────────────────────────────────────────────────────────────────────────────────
S = src({})


@pytest.mark.parametrize("ring,want", [
    (oring(D04, result="stopped −2.6R", best_pct=34.9, sessions=5), "stopped −2.6R · best high +34% in 5 sessions"),
    (oring(MON, result="closed −11.7R", best_pct=15.2, sessions=1), "closed −11.7R · best high +15% in 1 session"),
    (oring(MON, result="open +3.7R", best_pct=46.0, sessions=0), "open +3.7R · best high +46%"),
    (oring(MON, result="open +3.7R", best_pct=46.0, sessions=None), "open +3.7R · best high +46%"),
    (oring(MON, result="no entry", best_pct=None, sessions=3), "no entry"),
    (oring(MON, result="not graded yet", best_pct=None, sessions=None, graded=False), "not graded yet"),
    (oring(MON, result="stopped −1.0R", best_pct=-4.2, sessions=1), "stopped −1.0R · best high -5% in 1 session"),   # RN.pct_show floors
])
def test_other_state_leads_with_the_systems_own_result(ring, want):
    got = PA.other_state(S, [ring])
    assert got == "🥇 A+ · %s · %s" % (RS._dayword(date.fromisoformat(ring["date"])), want)
    assert FROM_APLUS not in got
    two = PA.other_state(S, [ring, oring(D01)])
    assert two == got + PA.STATE_MORE.format(n=2)


def test_other_ring_text_words():
    r = oring(D04, result="stopped −2.6R", best_pct=34.25, sessions=5, trigger=2.175)
    got = PA.other_ring_text(S, r)
    assert got == ("Pullback reversal · %s: rang 10:05 ET · trigger %s · filled 2.00 at 10:06 · stopped 11:00"
                   " · best high %s above the trigger in 5 sessions (%s)" % (
                       RS._dayword(D04), RS._px(2.175), RN.pct_show(34.25), SPAN))
    full = PA.OTHER_RING_TEXT.format(setup="Pullback reversal", ring_date=RS._dayword(D04), rang="rang 10:05 ET",
                                     trigger=RS._px(2.175), detail="filled 2.00 at 10:06 · stopped 11:00")
    assert got.startswith(full)
    bare = PA.other_ring_text(src({}, best_span=""), oring(D04, setup_label="", rang_text="", trigger=None, detail="",
                                                           best_pct=5.0, sessions=None))
    assert bare == RS._dayword(D04) + " · best high %s above the trigger" % RN.pct_show(5.0)
    assert FROM_APLUS not in got and FROM_APLUS not in bare


def test_NEGATIVE_from_a_plus_only_on_gg_pills():
    b = blk(owner=True, ptags=PT.Spy(PT.PBODY))
    for q in b["quiet"]:
        if q["section"] != "gg":
            assert FROM_APLUS not in q["text"], q
        assert FROM_APLUS not in (q["other_text"] or "")
    for t in b["_tiles"]:
        for c in t["gajjala"]["criteria"]:
            if c["key"].startswith("luk_"):
                assert FROM_APLUS not in c["value"] and FROM_APLUS not in c["label"]
        if t["symbol"] not in GG_NAMES:
            assert FROM_APLUS not in t["gajjala"]["state_label"]
    for s in (b["title"], b["src_counts_text"], b["src_note"]):
        assert FROM_APLUS not in s
    assert any(FROM_APLUS in t["gajjala"]["state_label"] for t in b["_tiles"] if t["symbol"] in GG_NAMES)
    for name in ("OTHER_STATE", "OTHER_BEST", "OTHER_BEST_IN", "OTHER_STATE_PLAIN", "OTHER_RING_TEXT",
                 "OTHER_RING_BEST", "OTHER_QUIET_TEXT", "OTHER_SUMMARY", "OTHER_SUMMARY_OVER", "TITLE_SRC"):
        assert FROM_APLUS not in getattr(PA, name), name
    for fn in (PA.other_state, PA.other_ring_text, PA.other_ring_row):
        assert "RUNNERS_SEAT_CHIP_APLUS" not in inspect.getsource(fn)


def test_other_row_text_pill_plus_activity_only_with_a_read():
    q = {x["symbol"]: x for x in blk()["quiet"]}
    assert q["LACT"]["text"].startswith("🥇 A+ · %s · no entry · " % RS._dayword(D01))
    assert q["LROW2"]["text"] == "🥇 A+ · %s · not graded yet" % RS._dayword(FRI)
    assert q["LOLD"]["text"] == ("🥇 A+ · %s · open +1.0R · best high +12%% in 1 session%s"
                                 % (RS._dayword(D04), PA.STATE_MORE.format(n=2)))
    assert q["LOLD"]["src_title"] == "🥇 Luk A+ · %s%s" % (RS._dayword(D04), PA.STATE_MORE.format(n=2))


# ── bad rings [C2] ──────────────────────────────────────────────────────────────────────────────────────────────
BAD = {
    "all_none": {k: None for k in oring(FRI)},
    "date_only": {"date": "2026-12-14"},
    "result_5": oring(FRI, result=5), "result_list": oring(FRI, result=[]), "result_empty": oring(FRI, result=""),
    "detail_dict": oring(FRI, detail={}), "setup_label_7": oring(FRI, setup_label=7),
    "best_x": oring(FRI, best_pct="x"), "best_nan": oring(FRI, best_pct=float("nan")),
    "best_inf": oring(FRI, best_pct=float("inf")), "best_true": oring(FRI, best_pct=True),
    "sess_neg": oring(FRI, sessions=-1), "sess_str": oring(FRI, sessions="3"), "sess_true": oring(FRI, sessions=True),
    "date_int": oring(FRI, date=20261214), "date_soon": oring(FRI, date="soon"), "not_dict": "junk",
}
UNDATED = {"all_none", "date_int", "date_soon", "not_dict"}
NO_RESULT = {"result_5", "result_list", "result_empty", "date_only"}


@pytest.mark.parametrize("case", sorted(BAD))
@pytest.mark.parametrize("who", ["LBAD", "SFIX"], ids=["other_only", "both"])
def test_NEGATIVE_bad_rings_never_touch_the_gg_part(case, who):
    st = lstore()
    b0 = base(st, owner=True, ptags=PT.Spy(PT.PBODY))
    b = blk(st, [src({who: [BAD[case]], "LGOOD": [oring(FRI)]})], owner=True, ptags=PT.Spy(PT.PBODY))
    assert gg_part(b) == gg_part(b0)
    assert syms(b)[0][:len(b0["_tiles"])] == syms(b0)[0]
    assert "SFIX" in syms(b)[0]                                                 # never card_fault
    o = b["others"][0]
    assert o["state"] == "ok"
    if case in UNDATED:
        assert o["partial_text"] == "1 🥇 Luk A+ row could not be read and is not listed."
        assert who not in syms(b)[1] or who == "SFIX"
        if who == "SFIX":
            assert {t["symbol"]: t for t in b["_tiles"]}["SFIX"]["src_text"] == "🚩"
    else:
        assert o["partial_text"] is None
        if who == "LBAD":
            row = {q["symbol"]: q for q in b["quiet"]}["LBAD"]
            assert row["section"] == "luk" and row["src_text"] == "🥇"
            if case in NO_RESULT:
                assert PA.OTHER_STATE.format(tag="🥇", date=RS._dayword(date(2026, 12, 14) if case == "date_only"
                                                                      else FRI), result="result not readable") \
                    == row["text"]
        else:
            sf = {t["symbol"]: t for t in b["_tiles"]}["SFIX"]
            assert sf["src_text"] == "🚩 🥇" and sf["gajjala"]["criteria"][-1]["key"] == "luk_aplus_1"
            if case in NO_RESULT:
                assert "result not readable" not in sf["gajjala"]["state_label"]
    s = json.dumps(b, ensure_ascii=False, allow_nan=False, default=str)
    assert "NaN" not in s and "Infinity" not in s


def test_NEGATIVE_names_a_list_or_a_bad_symbol_key():
    st = lstore()
    b0 = base(st)
    b = blk(st, [src(["LCARD"])])
    assert b["others"][0]["state"] == "fault" and b["others"][0]["fault_text"]
    assert gg_part(b) == gg_part(b0) and syms(b) == syms(b0)
    b2 = blk(st, [src({5: [oring(FRI)], "OK": [oring(FRI)]})])
    assert b2["others"][0]["partial_text"] == "1 🥇 Luk A+ row could not be read and is not listed."
    assert "OK" in syms(b2)[1]


# ── the fences [C2] ─────────────────────────────────────────────────────────────────────────────────────────────
def _assert_down(b, b0):
    assert b["others"] == [PA.others_down_entry()]
    assert gg_part(b) == gg_part(b0) and syms(b) == syms(b0)
    assert not any(q.get("section") not in (None, "gg") for q in b["quiet"])
    assert b["title"].endswith("· another system not read · last %d sessions" % WC.RUNNERS_KEEP_SESSIONS)
    assert b["src_counts_text"] == "🚩 9 Gajjala · another system not read"
    assert b["others"][0]["fault_text"] == PA.OTHERS_DOWN_TEXT


def test_NEGATIVE_F2_other_only_raising(monkeypatch, caplog):
    st = lstore()
    b0 = base(st)
    monkeypatch.setattr(PA, "other_only", lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
    with caplog.at_level("WARNING"):
        b = blk(st)
    _assert_down(b, b0)
    assert all(t["src_text"] == "🚩" for t in b["_tiles"])
    assert sum("plan failed: RuntimeError" in r.getMessage() for r in caplog.records) == 1


def test_NEGATIVE_F2_the_second_activity_find_raising(monkeypatch):
    st = lstore()
    b0 = base(st)
    real = PA.activity

    def act(s, day, names):
        if set(names) & set(OTHER_ONLY):
            raise RuntimeError("second find down")
        return real(s, day, names)
    monkeypatch.setattr(PA, "activity", act)
    _assert_down(blk(st), b0)


def test_NEGATIVE_one_other_ring_row_raising_leaves_only_that_row_out(monkeypatch):
    st = lstore()
    real = PA.other_ring_text

    def ort(s, r):
        if r.get("result") == "BOOM":
            raise RuntimeError("one ring")
        return real(s, r)
    monkeypatch.setattr(PA, "other_ring_text", ort)
    names = {"SFIX": [oring(FRI, result="open +1R"), oring(THU, result="BOOM"), oring(WED, result="stopped −1R")]}
    b = blk(st, [src(names)])
    sf = {t["symbol"]: t for t in b["_tiles"]}["SFIX"]
    assert [c["key"] for c in sf["gajjala"]["criteria"] if c["key"].startswith("luk_")] == ["luk_aplus_1", "luk_aplus_3"]
    assert sf["src_text"] == "🚩 🥇"


def test_NEGATIVE_other_state_raising_for_one_name_lists_it_plain(monkeypatch):
    real = PA.other_state

    def ost(s, rings):
        if rings[0]["id"].split("|")[1] in ("LROW2", "LCARD"):
            raise RuntimeError("words")
        return real(s, rings)
    monkeypatch.setattr(PA, "other_state", ost)
    b = blk()
    q = {x["symbol"]: x for x in b["quiet"]}
    assert q["LROW2"]["text"] == "🥇 A+" and q["LROW2"]["section"] == "luk"
    assert q["LCARD"]["text"] == "🥇 A+" and q["LCARD"]["why"] == "card_fault"      # its card raised → listed
    assert sorted(syms(b)[0] + syms(b)[1]) == sorted(GG_NAMES | set(OTHER_ONLY))


def test_NEGATIVE_F3_plan_raising_on_every_call(monkeypatch):
    st = lstore()
    b0 = base(st)
    monkeypatch.setattr(PA, "_plan_others", lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
    b = blk(st)
    assert b == dict(b0, others=[PA.others_down_entry()])


@pytest.mark.parametrize("bad", ["raise", "junk_type", "junk_list", "none"])
def test_NEGATIVE_the_seam_raising_or_answering_junk(bad):
    st = lstore()
    b0 = base(st)

    def boom(win):
        raise RuntimeError("seam down")
    others = {"raise": boom, "junk_type": lambda w: {"x": 1}, "junk_list": lambda w: [1, None, "x", {"key": 5}],
              "none": lambda w: None}[bad]
    _assert_down(blk(st, others=others), b0)


def test_NEGATIVE_the_normaliser_unimportable(monkeypatch):
    st = lstore()
    b0 = base(st)
    import chart_maps
    monkeypatch.setitem(sys.modules, "chart_maps.aplus_sources", None)
    monkeypatch.delattr(chart_maps, "aplus_sources", raising=False)
    _assert_down(blk(st), b0)                                                   # an injected seam, the normaliser gone
    _assert_down(PT.blk(st, others=PA._others_default), b0)                    # the default seam, its import gone


def test_NEGATIVE_plan_never_mutates_out_tiles_or_rows(monkeypatch):
    st = lstore()
    captured = {}

    def grab(out, ctx, others):
        captured["out"], captured["ctx"] = out, ctx
        return out
    monkeypatch.setattr(PA, "_with_others", grab)
    base(st, owner=True, ptags=PT.Spy(PT.PBODY))
    monkeypatch.undo()
    out, ctx = captured["out"], captured["ctx"]
    before = copy.deepcopy((out, ctx["tiles"], ctx["quiet"], ctx["rows"], ctx["by"]))
    srcs = PA.other_reads(ctx["win"], seam(src(names_main())))
    plan = PA._plan_others(out, ctx, srcs)
    assert copy.deepcopy((out, ctx["tiles"], ctx["quiet"], ctx["rows"], ctx["by"])) == before
    assert len(plan["new_tiles"]) == 1 and len(plan["new_quiet"]) == len(OTHER_ROWS)


def test_NEGATIVE_other_reads_dedupes_keys_and_refuses_the_gg_key():
    got = PA.other_reads(["x"], seam(src({}), src({}), src({}, key="gg")))
    assert [s["key"] for s in got] == ["luk"]
    assert PA.other_reads(["x"], seam()) == []


# ── a system fault ──────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_system_fault_keeps_the_gg_page_and_says_not_read():
    st = lstore()
    b0 = base(st, owner=True, ptags=PT.Spy(PT.PBODY))
    fault = src({}, state="fault", fault_text="🥇 Luk's A+ could not be read this time — served.")
    b = blk(st, [fault], owner=True, ptags=PT.Spy(PT.PBODY))
    assert gg_part(b) == gg_part(b0) and syms(b) == syms(b0)
    assert [t["gajjala"]["state_label"] for t in b["_tiles"]] == [t["gajjala"]["state_label"] for t in b0["_tiles"]]
    o = b["others"][0]
    assert o["state"] == "fault" and o["fault_text"] == fault["fault_text"] and o["n"] == 0
    assert "🥇 Luk not read" in b["title"] and b["src_counts_text"] == "🚩 9 Gajjala · 🥇 Luk not read"
    for s in (b["title"], b["src_counts_text"]):
        assert "none" not in s.lower() and "0 Luk" not in s
    assert b["ptag_note"] == b0["ptag_note"]


# ── seats, 🅿️, the card shape ──────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_an_other_card_never_takes_a_gg_seat(monkeypatch):
    monkeypatch.setattr(GC, "TILE_LIMIT_MAX", 8)                               # exactly the 🚩 cards
    b = blk()
    assert syms(b)[0] == syms(base())[0] and "LCARD" not in syms(b)[0]
    lc = {q["symbol"]: q for q in b["quiet"]}["LCARD"]
    assert lc["why"] == "over_limit" and lc["text"].endswith(" · past the first 8 cards")
    assert b["others"][0]["n_over"] == 1 and b["n_over"] == 1
    identities(b, 8, 1, 0)


def test_NEGATIVE_ptag_seam_called_with_gg_names_only_and_never_for_a_non_owner():
    spy = PT.Spy(PT.PBODY)
    b = blk(owner=True, ptags=spy)
    assert len(spy.calls) == 1 and sorted(spy.calls[0][1]) == sorted(GG_NAMES)
    for q in b["quiet"]:
        if q["section"] == "luk":
            assert q["ptag_text"] is None
    lc = {t["symbol"]: t for t in b["_tiles"]}["LCARD"]
    assert "ptag" not in lc["gajjala"]["past_aplus"] and all(c["key"] != "ptag" for c in lc["gajjala"]["criteria"])
    never = PT.Spy(boom=True)
    blk(owner=False, ptags=never)
    assert never.calls == []


def test_card_top_level_keys_unchanged():
    pa = PA.card({"tile": {"bars5": PT.bars(MON)}}, {"symbol": "X", "rings": []}, tf="5m", scan_row={}, sess={},
                 halt_doc=None, listed_info=None, pass_at=None, v=None)
    assert set(pa) == set(base()["_tiles"][0])
    oo = PA.card({"tile": {"bars5": PT.bars(MON)}}, {"symbol": "X", "rings": [], "orings": [oring(FRI)],
                                                     "osrc": S}, tf="5m", scan_row={}, sess={}, halt_doc=None,
                 listed_info=None, pass_at=None, v=None)
    assert set(oo) == set(pa) and set(oo["gajjala"]) == set(pa["gajjala"])


# ── counts [C3] ─────────────────────────────────────────────────────────────────────────────────────────────────
def _sweep_store(gc, gr, oc, orr, ov, who):
    """gc 🚩 names with a chart, gr 🚩 names without; oc other names with a chart, orr without; ov more names with a
    chart past the cut, on `who`'s side."""
    claims, reads, names = [], [], {}
    g_chart = ["G%d" % i for i in range(gc + (ov if who == "gg" else 0))]
    g_row = ["H%d" % i for i in range(gr)]
    o_chart = ["O%d" % i for i in range(oc + (ov if who == "other" else 0))]
    o_row = ["P%d" % i for i in range(orr)]
    for i, s in enumerate(g_chart + g_row):
        claims.append(PT.claim(s, FRI, 10, i))
    for s in g_chart + o_chart:
        reads.append(PT.read(s, MON))
    for s in o_chart + o_row:
        names[s] = [oring(FRI, sym=s, result="not graded yet", best_pct=None, sessions=None, graded=False)]
    return PT.store(claims, [], reads), names


def test_counts_the_critiques_case_per_section(monkeypatch):
    monkeypatch.setattr(GC, "TILE_LIMIT_MAX", 3)
    st, names = _sweep_store(4, 0, 1, 0, 0, "gg")
    b = blk(st, [src(names)])
    assert b["quiet_summary"] == "🚩 1 more past A+ name — 0 with no chart this session, 1 past the first 3 cards"
    assert b["others"][0]["summary"] == "🥇 1 Luk A+ name — 0 with no chart this session, 1 past the first 3 cards"
    assert b["shown_text"] == "Showing the first 3 of 5 cards — the other 2 are in the lists under the cards."
    identities(b, 3, 1, 1)


def test_counts_sweep_every_identity_holds(monkeypatch):
    for gc, gr, oc, orr, ov in itertools.product(range(3), repeat=5):
        for who in ("gg", "other"):
            monkeypatch.setattr(GC, "TILE_LIMIT_MAX", gc + oc)
            st, names = _sweep_store(gc, gr, oc, orr, ov, who)
            b = blk(st, [src(names)])
            a = base(st)
            identities(b, a["n_cards"], len(a["quiet"]), a["n_over"])
            assert b["n_cards"] <= gc + oc
            o = b["others"][0]
            if o["summary"]:
                assert ("more " in o["summary"]) == (o["n_cards"] > 0)
            if o["open"]:
                assert b["n_cards"] == 0 and not a["quiet"]


def test_the_other_fold_opens_only_when_nothing_else_is_on_the_page():
    st = PT.store()
    b = blk(st, [src({"ONE": [oring(FRI, sym="ONE")]})])
    assert b["others"][0]["open"] is True and b["n_cards"] == 0
    assert b["empty_text"] == PA.NO_CARDS_TEXT.format(n=1, names="name")
    b2 = blk(PT.store([PT.claim("G1", FRI, 10, 0)]), [src({"ONE": [oring(FRI, sym="ONE")]})], reads_by={})
    assert b2["others"][0]["open"] is False                                     # the 🚩 fold has a row


# ── source guards ───────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_source_guards_on_past_aplus():
    assert "luk" not in SRC.lower()
    tree = ast.parse(SRC)
    nums = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))
            and not isinstance(n.value, bool)}
    assert not nums & {10, 15, 80, 24, 25}, nums
    assert not B_WORD.search(SRC)

    def _reads(alias):
        return sorted({n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                       and isinstance(n.value, ast.Name) and n.value.id == alias})
    assert _reads("RN") == ["pct_show", "runner_day"]
    assert _reads("RS") == ["_as_date", "_dayword", "_px", "aplus_rings", "keep_window"]
    assert _reads("RT") == ["_default_stores", "_notes"]
    assert _reads("WC") == ["RUNNERS_KEEP_SESSIONS", "RUNNERS_SEAT_APLUS_PCT", "RUNNERS_SEAT_CHIP_APLUS"]
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not any("aplus_sources" in ast.dump(n) for n in top)                # lazily, inside the seam only
    holders = {f.name for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
               and any(isinstance(n, ast.ImportFrom) and any(a.name == "aplus_sources" for a in n.names)
                       for n in ast.walk(f))}
    assert holders == {"_others_default", "other_reads"}


def test_NEGATIVE_order_key_members_activity_still_reference_no_other_seam_name():
    banned = {"others", "_others_default", "other_reads", "_plan_others", "aplus_sources"}
    for fn in (PA.order_key, PA.members, PA.activity):
        tree = ast.parse(inspect.getsource(fn))
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
                {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        assert not (names & banned), (fn.__name__, names & banned)


def test_apply_only_assigns():
    src_ = inspect.getsource(PA._apply_others)
    assert ".format(" not in src_ and "%" not in src_


# ── the golden (the real tab.build, owner, both seams faked) ────────────────────────────────────────────────────
def golden_entries() -> list:
    return [src(names_main(), tag_title="🥇 = a Luk A+ — recorded in shadow, never sent to your phone.",
                rule_text="🥇 rows are Luk's A+, graded by Luk's own trade math (served rule words).")]


def golden_text(monkeypatch) -> str:
    out = PT.board(lstore(), monkeypatch=monkeypatch, seam=lambda s, n: copy.deepcopy(PT.GOLDEN_BODY), owner=True,
                   others=seam(*golden_entries()))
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
    pa = g["past_aplus"]
    assert g["sub"] == GC.PAST_APLUS_SUB and set(pa) == set(PA.BLOCK_KEYS) | set(PA.SRC_BLOCK_KEYS)
    tiles = {t["symbol"]: t for t in g["tiles"]}
    assert tiles["LCARD"]["src_text"] == "🥇" and tiles["SFIX"]["src_text"] == "🚩 🥇"
    assert tiles["CABO"]["src_text"] == "🚩"
    q = {x["symbol"]: x for x in pa["quiet"]}
    assert q["LROW2"]["text"].endswith("not graded yet") and q["EH"]["other_text"]
    assert "stopped −2.6R · best high +34% in 5 sessions" in tiles["LCARD"]["gajjala"]["state_label"]
    assert pa["others"][0]["key"] == "luk" and pa["n"] == 15


def test_golden_fe_fixture_is_the_same_bytes():
    assert FE_FIXTURE.exists() and GOLDEN.exists()
    assert FE_FIXTURE.read_bytes() == GOLDEN.read_bytes()


def test_golden_is_deterministic(monkeypatch):
    assert golden_text(monkeypatch) == golden_text(monkeypatch)


# ── JOINT: the REAL adapter through the REAL build ──────────────────────────────────────────────────────────────
def test_JOINT_the_real_adapter_through_the_real_build(monkeypatch, cache):
    LR = pytest.importorskip("chart_maps.luk.aplus_rows")
    from chart_maps import aplus_sources as AS
    from chart_maps.luk import constants as LC
    from chart_maps.luk import ledger as LL
    from chart_maps.luk import store as LS
    from tests import test_luk_ledger as TL
    assert tuple(LR.READ_KEYS) == AS.READ_KEYS and tuple(LR.RING_KEYS) == AS.RING_KEYS
    assert LR.FAULT_TEXT == AS.FAULT_TEXT.format(tag=LR.TAG, name=LR.NAME)
    monkeypatch.setattr(LR, "KEEP_SESSIONS", 99)   # the full window here; the 2026-12-15 trim has its own test file
    win = PA.window(MON)
    before = date(2026, 11, 30)
    assert before < win[0]
    lst = TL.make_store([TL.alert_doc("JNT", d=TUE), TL.alert_doc("SFIX", d=FRI), TL.alert_doc("OUTW", d=before),
                         TL.alert_doc("PREX", d=TL.PRE)])
    bars = TL.merge(TL._filled_day_bars(TUE), [TL.bar(TUE, 11, 0, 9.8, 9.8, 9.4, 9.5)])
    LL.grade_step(lst, TL.et(TUE, 20, 0), load_day=TL.Loader({TUE: bars}), fetch_daily=TL.Fetch(), clock=lambda: 0.0)
    colls = [lst.coll(n) for n in (ST.ALERTS, ST.LEDGER)]
    w0 = [c.writes for c in colls]

    raw = LR.read(win, store=lst)
    shaped = AS.shape(raw)
    assert shaped[AS.DROPPED] == 0 and {k: shaped[k] for k in AS.READ_KEYS} == raw     # every real ring unchanged
    assert set(raw["names"]) == {"JNT", "SFIX"}                                       # window + record-from negatives
    jnt = raw["names"]["JNT"][0]
    assert jnt["graded"] is True and jnt["result"].startswith("stopped")
    assert raw["names"]["SFIX"][0]["result"] == LL.PENDING_TEXT

    real_default = PA._others_default
    monkeypatch.setattr(LS, "default", lambda: lst)
    out = PT.board(lstore(), monkeypatch=monkeypatch, seam=PT.Spy(PT.body()), owner=True, others=real_default)
    pa = out["past_aplus"]
    assert pa["others"][0]["key"] == "luk" and pa["others"][0]["state"] == "ok"
    q = {x["symbol"]: x for x in pa["quiet"]}
    assert q["JNT"]["section"] == "luk" and q["JNT"]["text"].startswith("🥇 A+ · %s · stopped" % RS._dayword(TUE))
    assert "OUTW" not in json.dumps(out) and "PREX" not in json.dumps(out)
    sf = {t["symbol"]: t for t in out["tiles"]}["SFIX"]
    assert sf["src_text"] == "🚩 🥇"
    assert [c.writes for c in colls] == w0                                            # zero writes
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert set(pa) == set(golden["past_aplus"])
    assert {frozenset(x) for x in pa["quiet"]} == {frozenset(x) for x in golden["past_aplus"]["quiet"]}
    assert set(pa["others"][0]) == set(golden["past_aplus"]["others"][0])
    assert set(sf) == set({t["symbol"]: t for t in golden["tiles"]}["SFIX"])

    monkeypatch.setattr(LC, "LUK_RECORD_FROM", "2026-12-09")                         # record-from inside the window
    late = AS.shape(LR.read(win, store=lst))
    assert set(late["names"]) == {"SFIX"}
    assert [c.writes for c in colls] == w0
