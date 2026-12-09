"""✅ the "breaks the rules" container probe (scripts/gajjala_watch_allrules_broke_probe.py) == the engine (spec
rulesbroke rev 2 §4 WP-B).

Ajay 2026-12-09, verbatim: "Also can you clean up the all rules met ones the break the rules"; his answers the same
day, verbatim: G0 "Next morning" · G1 "Leave Watch entirely".

The container runs main (no `read_meets` / `rule_reads` / `rules_broken` / `_judged`), so the probe re-implements them
and the ⛔🩳🔒 demotion test; these pins make that copy the engine's rule: the four functions agree on a table of read
docs / sessions, `judge` agrees with `allrules.step(dry=True)` on one fixture (kept, met today, removed — and, with the
kept switch on, sent back to ⛔🩳🔒), the two constant copies equal the engine's. NEGATIVES: the probe writes nothing,
a drifted probe rule (read test, day boundary, switch) is caught, an unreadable ✅ doc or read set raises, the dump
round-trips through json.
"""
from __future__ import annotations

import json
from datetime import date

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import entry_marks as EM
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import allrules as R
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from scripts import gajjala_watch_allrules_broke_probe as P
from tests.test_gajjala_store import FakeColl
from tests.test_gajjala_watch_allrules_2026_11_24 import ISO, PISO, rstep, rules_doc, window, world
from tests.test_gajjala_watch_allrules_2026_11_24 import _on  # noqa: F401  (autouse: the Watch switch on)
from tests.test_gajjala_watch_auto_2026_11_17 import auto_doc, fake_db, flat, pot, rdoc, utc
from tests.test_gajjala_watch_build_2026_11_15 import PREV, S, at
from tests.test_gajjala_watch_si_ssr_2026_11_24 import stamp


# ── the read-doc table ───────────────────────────────────────────────────────────────────────────────────────────
def _add(d):
    d["ctx"] = {"si_ssr": {"keys": ["ssr_today"], "lead": "⛔ SSR 11/13 · day 1", "add": True}}
    return d


def _table():
    """(id, read doc, expected read_meets) — the expected column keeps the equality honest (both copies wrong alike
    would still fail)."""
    rows = [("armed", rdoc("A"), True),
            ("two_setups_one_armed", rdoc("A", setups={"bull_flag": flat(), "kiss_fly": pot("kiss_fly")}), True),
            ("building", rdoc("A", setups={"bull_flag": pot(ready=False)}), False),
            ("partial", rdoc("A", setups={"bull_flag": flat(state="partial")}), False),
            ("invalid", rdoc("A", setups={"bull_flag": flat(state="invalid")}), False),
            ("none", rdoc("A", setups={"bull_flag": flat(state="none")}), False),
            ("stopped", rdoc("A", setups={"bull_flag": flat(state="stopped")}), False),
            ("forming_variant", rdoc("A", setups={"bull_flag": pot(variant="long_flag")}), False),
            ("not_a_dict", "A", None), ("no_setups", {"symbol": "A"}, None), ("empty", {}, None),
            ("setups_not_dicts", rdoc("A", setups={"bull_flag": "armed"}), None),
            ("state_none", rdoc("A", setups={"bull_flag": dict(flat(), state=None)}), None),
            ("state_blank", rdoc("A", setups={"bull_flag": dict(flat(), state="")}), None),
            ("add_armed", _add(rdoc("A")), False),
            ("add_dead", _add(rdoc("A", setups={"bull_flag": flat(state="invalid")})), False)]
    rows += [(f"break_{s}", rdoc("A", setups={"bull_flag": flat(state=s)}), True) for s in EM.BREAK_STATES]
    m = GC.vcp_list_min_cycles()
    if m is not None:
        rows.append(("vcp_one_cycle", rdoc("A", setups={"intraday_vcp": pot("intraday_vcp", cycles=m - 1)}), False))
    return rows


TABLE = _table()


def test_the_two_constant_copies_are_the_engines():
    assert P.BROKEN_KINDS == C.RULES_BROKEN_KINDS == C.RULES_KINDS[:2]
    assert P.TO_SISSR is C.RULES_BROKEN_TO_SISSR
    assert C.RULES_KINDS[2] not in P.BROKEN_KINDS


@pytest.mark.parametrize("name,doc,want", TABLE, ids=[r[0] for r in TABLE])
def test_read_meets_equals_the_engine(name, doc, want):
    assert P.read_meets(doc) == R.read_meets(doc) == want


def test_an_add_test_that_raises_is_unknown_for_a_meeting_read_false_for_a_dead_one(monkeypatch):
    from chart_maps.gajjala import si_ssr_names as SSN

    def boom(_d):
        raise RuntimeError("add test down")
    monkeypatch.setattr(SSN, "is_add", boom)
    live, dead = rdoc("A"), rdoc("A", setups={"bull_flag": flat(state="invalid")})
    assert P.read_meets(live) is R.read_meets(live) is None
    assert P.read_meets(dead) is R.read_meets(dead) is False


def _rset():
    """{iso: {source: docs}} — today beats PREV, a PREV-only name keeps PREV's, an unreadable newest read is unknown."""
    today = [rdoc("NEW", setups={"bull_flag": flat(state="invalid")}),
             rdoc("UP", d=S), rdoc("UNK", setups={}),
             rdoc("TWO", setups={"bull_flag": flat(state="partial"), "kiss_fly": flat("kiss_fly", "stopped")})]
    prev = [rdoc("NEW", d=PREV), rdoc("UP", setups={"bull_flag": flat(state="invalid")}, d=PREV),
            rdoc("UNK", d=PREV), rdoc("OLDX", setups={"bull_flag": flat(state="none")}, d=PREV)]
    key = V.GG5.key
    return {ISO: {key: today}, PISO: {key: prev}}


def test_rule_reads_equals_the_engine():
    rs = _rset()
    got = P.rule_reads(rs)
    assert got == R.rule_reads(rs)
    assert got["NEW"]["session"] == ISO and got["NEW"]["meets"] is False
    assert got["UP"]["meets"] is True and got["OLDX"]["session"] == PISO and got["OLDX"]["meets"] is False
    assert got["UNK"]["session"] == ISO and got["UNK"]["meets"] is None      # the older readable doc is NOT used
    assert len(got["TWO"]["words"]) == 2


@pytest.mark.parametrize("since", [None, 5, date(2026, 11, 13), PISO, ISO, "2099-01-01"])
def test_rules_broken_equals_the_engine(since):
    reads = R.rule_reads(_rset())
    for k in ("NEW", "UP", "UNK", "OLDX", "NOPE"):
        assert P.rules_broken(k, since, reads) == R.rules_broken(k, since, reads)
    assert P.rules_broken("NEW", since, None) is R.rules_broken("NEW", since, None) is None


# ── judge == the engine's dry step on one fixture ────────────────────────────────────────────────────────────────
def _entry(sym, kind="armed", *, d=S, si=None):
    t = utc(at(d, 9, 41))
    e = {"symbol": sym, "kind": kind, "setup": "bull_flag", "setups": ["bull_flag"], "sources": ["gajjala"],
         "first_met_at": t, "last_met_at": t, "first_met_session": d.isoformat(), "last_met_session": d.isoformat(),
         "sessions": [d.isoformat()], "added_at": t}
    if si is not None:
        e["si_ssr"] = si
    return e


W0 = date.fromisoformat(window()[0])                                            # the window's oldest session


def _fixture():
    """Every ✅ entry but TODAY last met PREV (so a step of today JUDGES it — G0): KEEP read armed today · BRK A+ read
    stopped today · DEM read dead today, with a PREV ⛔🩳🔒 stamp · PRV read dead on PREV · OLD no read · UNK unreadable
    read today · LATE newest read dead on W0 (older than its met day) · TODAY met today, read dead today (stays) ·
    SIS a ⛔🩳🔒 entry read dead."""
    ents = [_entry("KEEP", d=PREV), _entry("BRK", "aplus", d=PREV),
            _entry("DEM", d=PREV, si=stamp(at(PREV, 14, 31), d=PREV)), _entry("PRV", d=PREV), _entry("OLD", d=PREV),
            _entry("UNK", d=PREV), _entry("LATE", d=PREV), _entry("TODAY"),
            _entry("SIS", C.RULES_KINDS[2], d=PREV, si=stamp(at(PREV, 14, 31), d=PREV))]
    dead = {"bull_flag": flat(state="invalid")}
    reads = [rdoc("KEEP"), rdoc("BRK", setups={"bull_flag": flat(state="stopped")}), rdoc("DEM", setups=dead),
             rdoc("PRV", setups=dead, d=PREV), rdoc("UNK", setups={}), rdoc("LATE", setups=dead, d=W0),
             rdoc("TODAY", setups=dead), rdoc("SIS", setups=dead)]
    db = fake_db(manual=[], auto=auto_doc())
    db[C.COLL_LIST].docs[C.RULES_DOC_ID] = {"_id": C.RULES_DOC_ID, "rev": 1, "entries": ents, "dismissed": [],
                                            "removed": []}
    return db, world(gg5=reads)


@pytest.mark.parametrize("since,iso", [(PISO, ISO), (ISO, ISO), ("2099-01-01", ISO), (window()[0], ISO), (None, ISO),
                                       (7, ISO), (PREV, ISO), (PISO, None), (PISO, S), (b"2026-11-12", ISO)])
def test_judged_equals_the_engine(since, iso):
    assert P.judged(since, iso) is R._judged(since, iso)
    assert P.judged(since, iso) is (since in (PISO, window()[0]) and iso == ISO)     # strict: today never judged


def _dry(db, st):
    res = rstep(db, st, auto_prior=auto_doc(), dry=True)
    assert res["reason"] is None
    return res, {e["symbol"]: e for e in res["writes"]["entries"]}


def test_judge_equals_the_engines_dry_step():
    assert P.TO_SISSR is C.RULES_BROKEN_TO_SISSR is False                       # G1 "Leave Watch entirely"
    db, st = _fixture()
    j = P.run(ISO, db=db, stores=st, n=0)
    res, w = _dry(db, st)
    gone = sorted(r["symbol"] for r in res["removed"] if r["reason"] == C.RULES_REASONS[3])
    assert sorted(r["symbol"] for r in j["rules_broken"]) == gone == ["BRK", "DEM", "PRV"]
    assert j["to_sissr"] == [] and [s for s, e in w.items() if e["kind"] == C.RULES_KINDS[2]] == ["SIS"]
    assert sorted(j["kept"] + j["unknown"] + j["met_today"]) == sorted(
        s for s, e in w.items() if e["kind"] in C.RULES_BROKEN_KINDS)
    assert j["kept"] == ["KEEP"] and sorted(j["unknown"]) == ["LATE", "OLD", "UNK"] and j["met_today"] == ["TODAY"]
    assert j["out_of_scope"] == ["SIS"] and w["SIS"] == R._entries(rules_doc(db))[-1]
    assert j["counts"] == {k: len(j[k]) for k in P.OUT_KEYS} and j["entries"] == j["entries_in_doc"] == 9
    assert j["win"] == window() and all(r["words"] for r in j["rules_broken"])


def test_judge_equals_the_engines_dry_step_with_the_kept_switch_on(monkeypatch):
    monkeypatch.setattr(C, "RULES_BROKEN_TO_SISSR", True)
    monkeypatch.setattr(P, "TO_SISSR", True)
    db, st = _fixture()
    j = P.run(ISO, db=db, stores=st, n=0)
    res, w = _dry(db, st)
    gone = sorted(r["symbol"] for r in res["removed"] if r["reason"] == C.RULES_REASONS[3])
    assert sorted(r["symbol"] for r in j["rules_broken"]) == gone == ["BRK", "PRV"]
    back = sorted(s for s, e in w.items() if e["kind"] == C.RULES_KINDS[2] and s != "SIS")
    assert sorted(r["symbol"] for r in j["to_sissr"]) == back == ["DEM"]
    assert j["to_sissr"][0]["stamp_session"] == w["DEM"]["last_met_session"] == PISO
    assert j["met_today"] == ["TODAY"] and w["TODAY"]["kind"] == C.RULES_KINDS[0]


def test_the_next_session_judges_todays_names_on_the_reads_so_far():
    """`--next` = the next session's first step: TODAY (met today, read dead today) leaves then; nothing met it."""
    db, st = _fixture()
    nxt = P.next_session(ISO)
    assert nxt > ISO
    j = P.run(nxt, db=db, stores=st, n=0)
    assert "TODAY" in [r["symbol"] for r in j["rules_broken"]] and j["met_today"] == []
    res = rstep(db, st, at(date.fromisoformat(nxt), 4, 1), session=date.fromisoformat(nxt), auto_prior=auto_doc(),
                dry=True)
    gone = sorted(r["symbol"] for r in res["removed"] if r["reason"] == C.RULES_REASONS[3])
    assert sorted(r["symbol"] for r in j["rules_broken"]) == gone


def test_NEGATIVE_judge_never_mutates_and_ignores_out_of_window_entries():
    db, st = _fixture()
    inp = P.read(ISO, db=db, stores=st)
    ents = R._entries(inp["doc"]) + [_entry("AGED", d=date(2026, 10, 1))]
    before = json.dumps(ents, default=str, sort_keys=True)
    j = P.judge(ents, inp["rdocs_by_iso"], inp["win"], ISO)
    assert json.dumps(ents, default=str, sort_keys=True) == before
    assert "AGED" in j["out_of_scope"] and "AGED" not in [r["symbol"] for r in j["rules_broken"]]


def test_NEGATIVE_the_probe_writes_nothing():
    db, st = _fixture()
    before = {k: json.dumps(v.docs, default=str, sort_keys=True) for k, v in db.items()}
    P.run(ISO, db=db, stores=st, n=2)
    P.dump(db)
    assert {k: json.dumps(v.docs, default=str, sort_keys=True) for k, v in db.items()} == before
    assert db[C.COLL_LIST].updates == [] and all(v.writes == 0 for v in db.values())
    assert all(c.writes == 0 for s in st.values() for c in s._injected.values() if isinstance(c, FakeColl))


def test_NEGATIVE_a_drifted_probe_read_meets_is_caught(monkeypatch):
    monkeypatch.setattr(P, "read_meets", lambda d: True)
    assert any(P.read_meets(doc) != R.read_meets(doc) for _n, doc, _w in TABLE)
    db, st = _fixture()
    assert P.run(ISO, db=db, stores=st, n=0)["rules_broken"] == []          # the dry step removes three


def test_NEGATIVE_a_drifted_day_boundary_is_caught(monkeypatch):
    monkeypatch.setattr(P, "judged", lambda since, iso: isinstance(since, str) and since <= iso)
    assert P.judged(ISO, ISO) is not R._judged(ISO, ISO)
    db, st = _fixture()
    j = P.run(ISO, db=db, stores=st, n=0)
    _res, w = _dry(db, st)
    assert "TODAY" in [r["symbol"] for r in j["rules_broken"]] and "TODAY" in w     # the engine keeps it today


def test_NEGATIVE_a_drifted_demotion_switch_is_caught(monkeypatch):
    monkeypatch.setattr(P, "TO_SISSR", True)
    assert P.TO_SISSR is not C.RULES_BROKEN_TO_SISSR
    db, st = _fixture()
    j = P.run(ISO, db=db, stores=st, n=0)
    assert "DEM" in [r["symbol"] for r in j["to_sissr"]] and "DEM" not in [r["symbol"] for r in j["rules_broken"]]


class _DateFail(FakeColl):
    def __init__(self, docs, bad):
        super().__init__(docs)
        self.bad = bad

    def find(self, q=None, projection=None):
        if (q or {}).get("date") == self.bad:
            raise RuntimeError("mongo down")
        return super().find(q, projection)


def test_NEGATIVE_an_unreadable_rules_doc_or_read_set_raises_never_guesses():
    db, st = _fixture()
    with pytest.raises(RuntimeError):
        P.read(ISO, db=fake_db(manual=[], list_fail=True), stores=st)
    with pytest.raises(RuntimeError):
        P.read(ISO, db=db, stores=world(gg5_fail=True))
    one = world()
    one[V.GG5.key]._injected[ST.READS] = _DateFail([rdoc("KEEP")], PISO)     # ONE older session only
    with pytest.raises(RuntimeError):
        P.read(ISO, db=db, stores=one)
    with pytest.raises(RuntimeError):
        P.timing(ISO, 2, stores=one)
    with pytest.raises(RuntimeError):
        P.dump(fake_db(manual=[], list_fail=True))


def test_dump_round_trips_through_json_stamps_as_iso_strings():
    db, _st = _fixture()
    d = P.dump(db)
    assert json.loads(json.dumps(d)) == d
    e = d["entries"][0]
    assert isinstance(e["first_met_at"], str) and e["first_met_at"] == utc(at(PREV, 9, 41)).isoformat()
    assert isinstance(d["entries"][2]["si_ssr"]["first_at"], str)
    assert [x["symbol"] for x in d["entries"]] == [x["symbol"] for x in rules_doc(db)["entries"]]


def test_the_dump_flag_prints_only_the_doc(monkeypatch, capsys):
    db, _st = _fixture()
    monkeypatch.setattr(P, "dump", lambda db=None, _d=db: P._safe(rules_doc(_d)))
    assert P.main(["--dump"]) == 0
    out = capsys.readouterr().out
    assert json.loads(out)["_id"] == C.RULES_DOC_ID


def test_timing_reports_median_min_max_and_docs_per_session():
    db, st = _fixture()
    t = P.timing(ISO, 3, stores=st)
    assert t["n"] == 3 and set(t["docs"]) == set(window())
    assert t["docs"][ISO] == 6 and t["docs"][PISO] == 1 and t["docs"][W0.isoformat()] == 1
    for k in ("today_ms", "window_ms"):
        assert t[k]["min"] <= t[k]["median"] <= t[k]["max"]
