"""🅰️ × 🅿️ — the JOINT test of the one seam between the A+ page (be-page) and the tags (be-ptag), spec ptag rev 2 §3.0 /
§4.6 (the main session's), 2026-12-13.

Ajay 2026-12-13, verbatim: "Can you add an A+ page in Gajjalas like SI.. Also can you check if our P tag has any good
results? Add P tag to SI and Past A+ too.. Give a # to Ptag to if its was more than one for a stocks.." · "Next to
Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..".

be-page tested the page against a FAKE of `serve.page_history`; be-ptag built the REAL one. This file proves they are the
same shape and say the same words:
  (a) the REAL page_history over the package's own MemColl, switch ON, fed to past_aplus.block(owner=True): the words
      equal the hand-built ones and the key set equals be-page's fake;
  (b) the switch OFF: the default seam yields no 🅿️ word and no note (and reads nothing);
  (c) runner._aplus_names(session) == set(past_aplus.members(past_aplus.window(session))) on the same fake stores;
  (d) G1 is green on the real tree (past_aplus imports serve ONLY).

Hermetic: the fake stores of the two package test files (imported, never re-typed); the real `serve._db` and
`runner._real_db` are BaseException refusers; the measured 🅿️ file is FROZEN (`pm.measured` patched).
INFO ONLY — nothing here orders, filters, gates, pushes or trades.
"""
from __future__ import annotations

import copy
import json
from datetime import date

import pytest

from chart_maps.gajjala import past_aplus as PA
from chart_maps.gajjala_watch import runseat as RS
from chart_maps.gajjala_watch import runtrack as RT
from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import pm as PM
from chart_maps.gg_tags import runner as R
from chart_maps.gg_tags import serve as SV
from tests import test_gajjala_past_aplus_2026_12_13 as PT           # be-page's fake stores + its fake of the seam
from tests import test_gg_tags_count_2026_12_13 as TC                 # be-ptag's MemColl db + its 🅿️ doc builders
from tests import test_gg_tags_guards_2026_12_10 as G                 # the G1 fence

MON, FRI, TUE, D04 = PT.MON, PT.FRI, PT.TUE, PT.D04                  # board session Mon 12-14; window 12-01 … 12-14
GLYPH = C.GLYPH["pm"]


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setenv(C.ENV_SWITCH, "on")                            # conftest assigns "off"; (b) turns it off again
    monkeypatch.setattr(PM, "measured", lambda: copy.deepcopy(TC.FROZEN))
    monkeypatch.setattr(SV, "_db", TC._refuser("serve._db"))
    monkeypatch.setattr(R, "_real_db", TC._refuser("runner._real_db"))
    yield


def tag_db() -> TC.CountDB:
    """Stored 🅿️ docs for the day_store members, inside the 📅 window of MON: on file = 12-04, 12-08, 12-11."""
    db = TC.CountDB()
    TC.put(db, D04.isoformat(), "CABO", TC.pmb(1.1))                  # CABO: his A+ day 12-04 and 12-11 → # 2
    TC.put(db, FRI.isoformat(), "CABO", TC.pmb(0.26))
    TC.put(db, TUE.isoformat(), "EH", TC.pmb(12.0))
    TC.put(db, FRI.isoformat(), "EH", TC.pmb(38.0))                   # one of EH's two at or over the 25% cut
    TC.put(db, FRI.isoformat(), "SFIX", pm_why="no_float")            # session on file, no print → "no 🅿️"
    TC.put(db, FRI.isoformat(), "LAES", TC.pmb(120.0))                # "×1.2"
    return db


def real_seam(db):
    calls = []

    def seam(session, names):
        calls.append((session, list(names)))
        return SV.page_history(session, names, db=db)
    seam.calls = calls
    return seam


def dw(d: date) -> str:
    return RS._dayword(d)


def ptag_free(b: dict) -> dict:
    return PT._ptag_free(b)


# ── (a) the REAL page_history through the page ─────────────────────────────────────────────────────────────────
def test_a_real_page_history_has_exactly_the_key_set_of_be_page_fake():
    h = SV.page_history(MON, PT.DAY_ORDER, db=tag_db())
    fake = PT.body({"X": PT.prow({"2026-12-11": "1%"})})
    assert h["state"] == "ok"
    assert set(h) == set(fake) == set(SV.PAGE_KEYS)
    assert set(h["by"]) == set(PT.DAY_ORDER)                          # state ok → EVERY asked name is a key
    for row in h["by"].values():
        assert set(row) == set(fake["by"]["X"]) == set(SV.PAGE_ROW_KEYS)
    assert h["keep"] == len(PA.window(MON))
    assert h["on_file"] == [D04.isoformat(), TUE.isoformat(), FRI.isoformat()]


def test_a_real_seam_words_on_the_page_equal_the_hand_built_ones():
    db = tag_db()
    seam = real_seam(db)
    b = PT.blk(PT.day_store(), owner=True, ptags=seam)
    assert len(seam.calls) == 1 and seam.calls[0][0] == MON and sorted(seam.calls[0][1]) == sorted(PT.DAY_ORDER)
    assert db.kinds() == ["find", "distinct"]                         # ONE find + ONE distinct for the whole page
    t = {x["symbol"]: x for x in b["_tiles"]}
    q = {x["symbol"]: x for x in b["quiet"]}
    P, cab, fri, tue = GLYPH, dw(D04), dw(FRI), dw(TUE)
    cut = "; {k} of the {n} at or over the \u24d8's 25% cut"
    cabo = f"A+ day {cab}: {P} 1.1% · {P} #2 — printed on 2 of the 3 sessions on file: {cab} 1.1%, {fri} 0.3%"
    assert t["CABO"]["gajjala"]["criteria"][-1] == {"key": "ptag", "label": PA.PTAG_LABEL, "need": "", "ok": None,
                                                    "value": cabo + cut.format(k=0, n=2)}
    assert t["CABO"]["gajjala"]["past_aplus"]["ptag"] == {"count": 2, "count_text": "#2"}
    laes = f"A+ day {fri}: {P} ×1.2 · {P} printed on 1 of the 3 sessions on file: {fri} ×1.2"
    assert t["LAES"]["gajjala"]["criteria"][-1]["value"] == laes + cut.format(k=1, n=1)
    assert t["LAES"]["gajjala"]["past_aplus"]["ptag"] == {"count": 1, "count_text": None}   # one session → no #
    assert t["SFIX"]["gajjala"]["criteria"][-1]["value"] == f"A+ day {fri}: no {P} · no {P} on the 3 sessions on file"
    eh = f"A+ day {tue}: {P} 12% · {P} #2 — printed on 2 of the 3 sessions on file: {tue} 12%, {fri} 38%"
    assert q["EH"]["ptag_text"] == eh + cut.format(k=1, n=2)          # EH has no Mon chart → a list row
    assert b["ptag_note"] == SV.PAGE_SINCE.format(m=3, keep=len(PA.window(MON)), first=dw(D04))


def test_a_real_seam_and_be_page_fake_fed_the_same_body_build_the_same_page():
    db = tag_db()
    real = PT.blk(PT.day_store(), owner=True, ptags=real_seam(db))
    body = SV.page_history(MON, PT.DAY_ORDER, db=tag_db())
    fake = PT.blk(PT.day_store(), owner=True, ptags=PT.Spy(body))
    assert json.dumps(real, sort_keys=True, default=str) == json.dumps(fake, sort_keys=True, default=str)


def test_NEGATIVE_a_real_seam_never_orders_or_splits_and_owner_minus_tags_equals_non_owner():
    own = PT.blk(PT.day_store(), owner=True, ptags=real_seam(tag_db()))
    other = PT.blk(PT.day_store(), owner=False, ptags=PT.Spy(boom=True))
    assert PT.order_of(own) == PT.order_of(other)
    assert [x['symbol'] for x in own['_tiles']] == [x['symbol'] for x in other['_tiles']]
    assert json.dumps(ptag_free(own), sort_keys=True, default=str) == json.dumps(other, sort_keys=True, default=str)
    assert GLYPH not in json.dumps(other, ensure_ascii=False, default=str)


def test_NEGATIVE_a_real_seam_with_a_dead_store_is_the_fault_line_and_no_word():
    b = PT.blk(PT.day_store(), owner=True, ptags=real_seam(TC.CountDB(raise_find_n=1)))
    assert SV.PAGE_FAULT == PA.PTAG_FAULT_TEXT                        # the two packages say the same fault words
    assert b["ptag_note"] == SV.PAGE_FAULT
    assert all(c["key"] != "ptag" for x in b["_tiles"] for c in x["gajjala"]["criteria"])
    assert all("ptag" not in x["gajjala"]["past_aplus"] for x in b["_tiles"])
    assert all(x["ptag_text"] is None for x in b["quiet"])


def test_NEGATIVE_nothing_on_file_says_unfiled_and_every_ring_not_on_file():
    b = PT.blk(PT.day_store(), owner=True, ptags=real_seam(TC.CountDB()))
    assert b["ptag_note"] == SV.PAGE_UNFILED.format(keep=len(PA.window(MON)))
    cabo = {x["symbol"]: x for x in b["_tiles"]}["CABO"]["gajjala"]["criteria"][-1]["value"]
    assert cabo == "A+ day %s: %s not on file" % (dw(D04), GLYPH)     # no summary when nothing is on file
    words = [c["value"] for x in b["_tiles"] for c in x["gajjala"]["criteria"] if c["key"] == "ptag"]
    words += [x["ptag_text"] for x in b["quiet"] if x["ptag_text"]]
    assert words and not any("#" in w for w in words)                  # no # when nothing is on file
    assert all(x["gajjala"]["past_aplus"]["ptag"]["count_text"] is None for x in b["_tiles"])


# ── (b) the switch OFF ─────────────────────────────────────────────────────────────────────────────────────────
def test_b_switch_off_the_default_seam_yields_no_word_no_note_and_reads_nothing(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "off")
    from chart_maps.gg_tags import store as S
    monkeypatch.setattr(S, "pm_history", TC._refuser("store.pm_history"))
    monkeypatch.setattr(S, "sessions_on_file", TC._refuser("store.sessions_on_file"))
    assert SV.page_history(MON, ["CABO"]) == {"state": "off", "keep": len(PA.window(MON)), "on_file": [],
                                               "note": None, "by": {}}
    own = PT.blk(PT.day_store(), owner=True)                          # ptags=None → the REAL lazy _ptags_default
    other = PT.blk(PT.day_store(), owner=False)
    assert own["ptag_note"] is None
    assert GLYPH not in json.dumps(own, ensure_ascii=False, default=str)
    assert json.dumps(own, sort_keys=True, default=str) == json.dumps(other, sort_keys=True, default=str)


def test_NEGATIVE_b_switch_on_non_owner_never_reaches_the_real_seam(monkeypatch):
    monkeypatch.setattr(SV, "page_history", TC._refuser("serve.page_history"))
    b = PT.blk(PT.day_store(), owner=False)                           # a BaseException would escape any except
    assert b["ptag_note"] is None and GLYPH not in json.dumps(b, ensure_ascii=False, default=str)


# ── (c) one member list for the cron child and the page ───────────────────────────────────────────────────────
def _stores_with_outside():
    st = PT.day_store()
    c = PT.claim("OUTSIDE", date(2026, 11, 28), 10, 0)                # Fri 11-28: one session before the window
    st.coll(PT.ST.ALERTS).docs[c["_id"]] = c
    return st


def test_c_runner_aplus_names_equal_the_page_members(monkeypatch):
    st = PT.day_store()
    monkeypatch.setattr(RT, "_default_stores", lambda: PT.stores_of(st))
    got = R._aplus_names(MON)
    assert got == set(PA.members(PA.window(MON))) == set(PT.DAY_ORDER)


def test_NEGATIVE_c_a_ring_outside_the_window_is_in_neither(monkeypatch):
    st = _stores_with_outside()
    monkeypatch.setattr(RT, "_default_stores", lambda: PT.stores_of(st))
    got = R._aplus_names(MON)
    mem = set(PA.members(PA.window(MON)))
    assert got == mem and "OUTSIDE" not in got and len(got) == len(PT.DAY_ORDER)


def test_NEGATIVE_c_a_raising_ring_read_raises_on_both_sides(monkeypatch):
    def boom(dates, *, stores):
        raise LookupError("ledger down")
    monkeypatch.setattr(RT, "_default_stores", lambda: {})
    monkeypatch.setattr(RS, "aplus_rings", boom)
    with pytest.raises(LookupError):
        R._aplus_names(MON)
    with pytest.raises(LookupError):
        PA.members(PA.window(MON))


# ── (d) G1 on the real tree ───────────────────────────────────────────────────────────────────────────────────
def test_d_g1_green_on_the_real_tree_and_past_aplus_imports_serve_only():
    files = G._sources_with_conftest()
    assert "chart_maps/gajjala/past_aplus.py" in files, "no vacuous pass"
    assert G.importer_offenders(files) == []
    assert G.gg_imports("chart_maps/gajjala/past_aplus.py", files["chart_maps/gajjala/past_aplus.py"]) == {G.M("serve")}


@pytest.mark.parametrize("mod", ["store", "runner", "pm"])
def test_NEGATIVE_d_past_aplus_importing_another_tags_module_bites(mod):
    planted = {"chart_maps/gajjala/past_aplus.py": "def f():\n    from chart_maps.gg_tags import %s\n" % mod}
    assert G.importer_offenders(planted) == [("chart_maps/gajjala/past_aplus.py", G.M(mod))]
