"""👀 Gajjala's Watch — ✅ All rules met: a name leaves when it breaks the rules (spec rulesbroke rev 2 2026-12-09
§3.1–§3.5, WP-A engine).

Ajay 2026-12-09, verbatim: "Also can you clean up the all rules met ones the break the rules"

His two answers, 2026-12-09 ~11:00 ET, verbatim: G0 "Next morning" · G1 "Leave Watch entirely".

Pins: a ✅ name STAYS ALL DAY on any session it met the rules (G0) — an entry is judged only when its last_met_session
is EARLIER than the current session, and only a qualifier record of an EARLIER session (the back-fill) is skipped as
broken; both through ONE helper, `allrules._judged` (strict <). A judged ✅ entry of kind armed / aplus is judged by
the name's NEWEST STORED BOARD READ inside the window (today's read doc first, an older session's only while the name
has no read since). It still meets when any setup of that read is trigger armed or an all-rules-met break
(entry_marks.BREAK_STATES) and the read is not an ADDED ⛔🔒 read. Otherwise it leaves ("rules_broken", ONE record per
name and session) — G1: none goes back to ⛔🩳🔒 (C.RULES_BROKEN_TO_SISSR False; the kept switch's demotion path is
still pinned with it monkeypatched on). Unknown never removes; ⛔🩳🔒 entries are never judged; a board read fault
writes nothing; nothing to judge → no read. NEGATIVES are the point.

Seating helpers seat on the PREVIOUS session (PREV) so today's steps (S) judge the entry — the "next morning" case.
"""
from __future__ import annotations

import ast
import copy
import inspect
import json
import re
from datetime import date, timedelta

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import entry_marks as EM
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import si_ssr_names as SSN
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import allrules as R
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import sections as SEC
from tests.test_gajjala_store import FakeColl
from tests.test_gajjala_watch_allrules_2026_11_24 import (armed, flags, path_e, rstep, rules_doc, snap, window,
                                                          world)
from tests.test_gajjala_watch_auto_2026_11_17 import (T0, auto_doc, entry, fake_db, flat, pot, rdoc, scan, tracker,
                                                       utc)
from tests.test_gajjala_watch_build_2026_11_15 import PREV, S, at
from tests.test_gajjala_watch_si_ssr_2026_11_24 import _addread, stamp, stamped

ISO = S.isoformat()
PISO = PREV.isoformat()
RB = C.RULES_REASONS[3]
RBK = C.RULES_SKIPPED_KEYS[5]
STATE_WORDS = ("aplus", "triggered", "graveyard", "partial", "invalid", "stopped", "none", "forming", "armed",
               "building")


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


@pytest.fixture
def sissr_on(monkeypatch):
    """The KEPT switch on (G1 answered False) — pins the demotion path that stays in the code."""
    monkeypatch.setattr(C, "RULES_BROKEN_TO_SISSR", True)


# ── builders ─────────────────────────────────────────────────────────────────────────────────────────────────────
class RColl(FakeColl):
    """The READS collection with a record of every find filter; `fail_dates` = the sessions whose find raises."""
    def __init__(self, docs=None, fail=False, fail_dates=()):
        super().__init__(docs, fail)
        self.finds, self.fail_dates = [], set(fail_dates)

    def find(self, q=None, projection=None):
        self.finds.append(copy.deepcopy(q))
        if (q or {}).get("date") in self.fail_dates:
            raise RuntimeError("mongo down")
        return super().find(q, projection)


def reads_on(st, docs=(), key=V.GG5.key, *, fail_dates=()) -> RColl:
    c = RColl(list(docs), fail_dates=fail_dates)
    st[key]._injected[ST.READS] = c
    return c


def later(m):
    return T0 + timedelta(minutes=m)


DEAD = {"building": lambda: pot(ready=False), "partial": lambda: flat(state="partial"),
        "invalid": lambda: flat(state="invalid"), "none": lambda: flat(state="none"),
        "stopped": lambda: flat(state="stopped"), "forming_no_kind": lambda: pot(variant="long_flag")}


def dead(name="invalid", setup="bull_flag"):
    r = DEAD[name]()
    r["setup"] = setup
    return {setup: r}


def broke_read(state, setup="reversal_squeeze"):
    return {setup: flat(setup=setup, state=state)}


def armed_read(setup="bull_flag"):
    return {setup: pot(setup=setup)}


def seat(sym="AAA", *, st=None, db=None, **kw):
    """Seat `sym` on the PREVIOUS session from an armed-turn tracker of PREV with NO board read (unknown → kept). The
    returned world holds PREV's tracker only, so no record of today refreshes it: today's steps JUDGE it (G0)."""
    db = db if db is not None else fake_db(manual=[])
    st = st if st is not None else world([armed(sym, d=PREV, **kw)], [scan(sym, 2e6, d=PREV)])
    reads_on(st)
    res = rstep(db, st, at(PREV, 10, 1), session=PREV)
    assert res["added"] == [sym], res
    assert entry_of(db, sym)["last_met_session"] == PISO
    return db, st


def seat_today(sym="AAA", *, read=None):
    """Seat `sym` TODAY from an armed-turn tracker of today; `read` = today's board read setups (None = no read)."""
    db = fake_db(manual=[])
    st = world([armed(sym)], [scan(sym, 2e6)])
    reads_on(st, [rdoc(sym, setups=read)] if read is not None else [])
    res = rstep(db, st)
    assert res["added"] == [sym], res
    assert entry_of(db, sym)["last_met_session"] == ISO
    return db, st


def entry_of(db, sym):
    return next((e for e in rules_doc(db)["entries"] if e["symbol"] == sym), None)


def broken_recs(db):
    return [r for r in rules_doc(db).get("removed") or [] if r.get("reason") == C.RULES_REASONS[3]]


# ── 1. read_meets ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("setups", [armed_read()] + [broke_read(s) for s in EM.BREAK_STATES]
                         + [dict(dead("invalid", "kiss_fly"), **armed_read())])
def test_read_meets_true(setups):
    assert R.read_meets(rdoc("AAA", setups=setups)) is True


def _vcp_one():
    m = GC.vcp_list_min_cycles()
    if m is None:
        pytest.skip("no 🌀 listing rule")
    return {"intraday_vcp": pot(setup="intraday_vcp", cycles=m - 1)}


@pytest.mark.parametrize("make", [lambda: dead("building"), lambda: dead("partial"), lambda: dead("invalid"),
                                  lambda: dead("none"), lambda: dead("stopped"), lambda: dead("forming_no_kind"),
                                  _vcp_one])
def test_NEGATIVE_read_meets_false(make):
    assert R.read_meets(rdoc("AAA", setups=make())) is False


@pytest.mark.parametrize("doc", [None, "junk", 7, {"symbol": "AAA"}, {"setups": "junk"}, rdoc("AAA", setups={}),
                                 rdoc("AAA", setups={"bull_flag": "junk"}),
                                 rdoc("AAA", setups={"bull_flag": dict(flat(), state=None)}),
                                 rdoc("AAA", setups={"bull_flag": dict(flat(), state="")}),
                                 rdoc("AAA", setups={"not_a_setup": pot()})])
def test_NEGATIVE_read_meets_unknown_is_none(doc):
    assert R.read_meets(doc) is None


# ── 2. add reads [C8] ────────────────────────────────────────────────────────────────────────────────────────────
def test_C8_an_added_read_never_meets():
    assert R.read_meets(_addread("ADD")) is False
    d = _addread("ADD")
    d["setups"] = dead("partial")
    assert R.read_meets(d) is False
    assert R.read_meets(_addread("CTL", add=False)) is True                    # control


def test_C8_NEGATIVE_the_add_test_raising_is_unknown_for_a_meeting_read_only(monkeypatch):
    monkeypatch.setattr(SSN, "is_add", lambda d: 1 / 0)
    monkeypatch.setattr(R, "_is_add_doc", lambda d: pytest.fail("never the fail-closed add test here"))
    assert R.read_meets(rdoc("AAA")) is None
    assert R.read_meets(rdoc("AAA", setups=dead("partial"))) is False


# ── 3. constants ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_constants_are_appended_and_named():
    assert C.RULES_REASONS[:3] == ("aged", "dismissed", "not_eligible") and C.RULES_REASONS[-1] == "rules_broken"
    assert len(C.RULES_REASONS) == 4 and C.RULES_REASONS[3] == "rules_broken"
    assert C.RULES_SKIPPED_KEYS[:5] == ("yours", "dismissed", "not_eligible", "under_floor", "volume_unknown")
    assert C.RULES_SKIPPED_KEYS[5] == C.RULES_SKIPPED_KEYS[-1] == "rules_broken"
    assert C.RULES_BROKEN_KINDS == C.RULES_KINDS[:2] and C.RULES_KINDS[2] not in C.RULES_BROKEN_KINDS
    assert C.RULES_BROKEN_TO_SISSR is False                                     # G1 "Leave Watch entirely"
    assert C.RULES_OUT_KEYS == ("n", "added", "removed", "skipped", "reason", "not_eligible", "backfilled",
                                "not_eligible_sissr")
    assert EM.BREAK_STATES == ("aplus", "triggered")
    for name in ("read_meets", "rule_reads", "rules_broken"):
        assert name in R.__all__


# ── 4. rule_reads ────────────────────────────────────────────────────────────────────────────────────────────────
def test_rule_reads_newest_session_wins_and_words_are_house_words():
    rr = R.rule_reads({ISO: {V.GG5.key: [rdoc("AAA", setups=dict(dead("partial"), **dead("none", "kiss_fly")))]},
                       PISO: {V.GG5.key: [rdoc("AAA", setups=armed_read(), d=PREV),
                                          rdoc("BBB", setups=armed_read(), d=PREV)]}})
    assert rr["AAA"]["session"] == ISO and rr["AAA"]["meets"] is False
    assert rr["AAA"]["words"] == [f"{PT._setup_meta('bull_flag')[0]} {PT.state_word('partial', None)}"]
    assert rr["BBB"] == {"session": PISO, "meets": True,
                         "words": [f"{PT._setup_meta('bull_flag')[0]} {PT.KIND_LABEL[GC.POTENTIAL_KINDS[0]]}"]}
    alone = R.rule_reads({ISO: {V.GG5.key: [rdoc("CCC", setups=dead("none"))]}})
    assert alone["CCC"]["words"] == [PT.state_word(None, None)] and alone["CCC"]["meets"] is False


def test_rule_reads_two_read_sources_merge_one_meets(monkeypatch):
    monkeypatch.setattr(GC, "GAJJALA_1M_ENABLED", True)
    rr = R.rule_reads({ISO: {V.GG5.key: [rdoc("AAA", setups=dead("invalid"))],
                             V.GG1.key: [rdoc("AAA", setups=armed_read())]}})
    assert rr["AAA"]["meets"] is True and len(rr["AAA"]["words"]) == 2
    monkeypatch.setattr(GC, "GAJJALA_1M_ENABLED", False)                       # NEGATIVE: a source not read
    rr = R.rule_reads({ISO: {V.GG5.key: [rdoc("AAA", setups=dead("invalid"))],
                             V.GG1.key: [rdoc("AAA", setups=armed_read())]}})
    assert rr["AAA"]["meets"] is False


def test_NEGATIVE_an_unreadable_newest_read_is_unknown_and_the_older_one_is_not_used():
    rr = R.rule_reads({ISO: {V.GG5.key: [rdoc("AAA", setups={})]},
                       PISO: {V.GG5.key: [rdoc("AAA", setups=dead("invalid"), d=PREV)]}})
    assert rr["AAA"]["session"] == ISO and rr["AAA"]["meets"] is None
    assert R.rules_broken("AAA", ISO, rr) is None
    assert R.rule_reads(None) == {} and R.rule_reads({ISO: None}) == {}


# ── 5. a dead read removes an entry seated on an EARLIER session ─────────────────────────────────────────────────
@pytest.mark.parametrize("name", list(DEAD))
def test_each_dead_read_removes_an_entry_seated_last_session_once(name):
    db, st = seat()
    rev = rules_doc(db)["rev"]
    read = dead(name)
    reads_on(st, [rdoc("AAA", setups=read)])
    res = rstep(db, st, later(1))
    assert res["added"] == [] and res["symbols"] == [] and res["changed"] is True
    assert [r["reason"] for r in res["removed"]] == [RB]
    r0 = read["bull_flag"]
    assert PT.state_word(r0["state"], PT.potential_kind(r0)) in res["removed"][0]["text"]
    assert res["skipped"][RBK] == 0                                            # no record today: nothing to skip
    recs = broken_recs(db)
    assert len(recs) == 1 and recs[0]["session"] == ISO and rules_doc(db)["rev"] == rev + 1
    res2 = rstep(db, st, later(2))
    assert res2["changed"] is False and rules_doc(db)["rev"] == rev + 1


# ── 6. a meeting read keeps ──────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("setups", [armed_read()] + [broke_read(s) for s in EM.BREAK_STATES])
def test_NEGATIVE_a_meeting_read_keeps_and_writes_nothing(setups):
    db, st = seat()
    rev = rules_doc(db)["rev"]
    reads_on(st, [rdoc("AAA", setups=setups)])
    for m in (1, 2):
        res = rstep(db, st, later(m))
        assert res["symbols"] == ["AAA"] and res["removed"] == [] and res["changed"] is False
    assert rules_doc(db)["rev"] == rev and broken_recs(db) == []


# ── 7. the newest session decides ────────────────────────────────────────────────────────────────────────────────
def test_the_newest_session_decides():
    db, st = seat()
    reads_on(st, [rdoc("AAA", setups=armed_read(), d=PREV), rdoc("AAA", setups=dead("invalid"))])
    assert rstep(db, st, later(1))["symbols"] == []
    db, st = seat()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"), d=PREV), rdoc("AAA", setups=armed_read())])
    res = rstep(db, st, later(1))
    assert res["symbols"] == ["AAA"] and res["removed"] == []


# ── 8. no board read: the tracker does not judge ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("state", [None, "partial", "graveyard"])
def test_NEGATIVE_no_board_read_keeps_whatever_the_tracker_says(state):
    path = [path_e(at(PREV, 9, 41))] + ([path_e(at(PREV, 9, 55), state=state, kind=None)] if state else [])
    db, st = seat(path=path)
    for m in (1, 2, 3):
        res = rstep(db, st, later(m))
        assert res["symbols"] == ["AAA"] and res["removed"] == [] and res["changed"] is False


# ── 9. [C3, C4] the board read judges, not the tracker ──────────────────────────────────────────────────────────
def test_C3_an_aplus_with_no_tracker_doc_is_kept_while_its_read_is_triggered():
    db = fake_db(manual=[])
    st = world()
    reads_on(st, [rdoc("XX", setups=broke_read("triggered"), d=PREV)])
    res = rstep(db, st, at(PREV, 10, 1), session=PREV, aplus=["XX"])
    assert res["added"] == ["XX"] and entry_of(db, "XX")["kind"] == C.RULES_KINDS[1]
    st2 = world([armed("XX", setup="bull_flag", path=[path_e(at(S, 9, 50), state="partial", kind=None)])],
                [scan("XX", 2e6)])                                              # JEM class: today's tracker dead
    reads_on(st2, [rdoc("XX", setups=broke_read("triggered"))])
    res2 = rstep(db, st2, later(1))
    assert res2["symbols"] == ["XX"] and res2["removed"] == []
    assert entry_of(db, "XX")["last_met_session"] == PISO                       # judged (not refreshed) — and kept


def test_C4_a_tracker_frozen_on_triggered_with_a_dead_read_is_removed():
    path = [path_e(at(PREV, 9, 41)), path_e(at(PREV, 9, 50), state="triggered", kind=None)]
    db, st = seat("POLA", path=path)
    reads_on(st, [rdoc("POLA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["symbols"] == [] and res["removed"][0]["reason"] == RB


# ── 10. G0: the day it met them it stays; the next session it leaves ONCE, no churn ─────────────────────────────
def test_G0_a_sticky_aplus_whose_read_stops_stays_that_day_then_leaves_once_and_never_rewrites():
    db = fake_db(manual=[])
    st = world()
    reads_on(st, [rdoc("XX", setups=broke_read("triggered"), d=PREV)])
    assert rstep(db, st, at(PREV, 10, 1), session=PREV, aplus=["XX"])["added"] == ["XX"]
    reads_on(st, [rdoc("XX", setups=broke_read("stopped"), d=PREV)])
    rev = rules_doc(db)["rev"]
    for m in range(2, 12):                                                      # NEGATIVE: the stop day — stays
        r = rstep(db, st, at(PREV, 10, m), session=PREV, aplus=["XX"])
        assert r["symbols"] == ["XX"] and r["removed"] == [] and r["changed"] is False and r["skipped"][RBK] == 0
    assert rules_doc(db)["rev"] == rev and broken_recs(db) == []
    res = rstep(db, st, later(1))                                               # next session: no A+ today
    assert res["symbols"] == [] and [r["reason"] for r in res["removed"]] == [RB]
    rev, w = rules_doc(db)["rev"], db[C.COLL_LIST].writes
    for m in range(2, 52):
        r = rstep(db, st, later(m))
        assert r["changed"] is False and r["added"] == [] and r["removed"] == []
    assert rules_doc(db)["rev"] == rev and db[C.COLL_LIST].writes == w and len(broken_recs(db)) == 1


# ── 11. G0 (a)–(d): today never judged; an earlier session is ────────────────────────────────────────────────────
@pytest.mark.parametrize("name", list(DEAD))
def test_G0_a_NEGATIVE_a_name_that_met_today_and_reads_broken_today_STAYS(name):
    """(a) not removed, not skipped, nothing written — whatever today's later reads say."""
    db, st = seat_today(read=armed_read())
    rev = rules_doc(db)["rev"]
    reads_on(st, [rdoc("AAA", setups=dead(name))])
    for m in (1, 2, 3):
        r = rstep(db, st, later(m))
        assert r["symbols"] == ["AAA"] and r["removed"] == [] and r["changed"] is False and r["skipped"][RBK] == 0
    assert rules_doc(db)["rev"] == rev and broken_recs(db) == []


def test_G0_a_NEGATIVE_an_aplus_seated_today_with_no_record_left_still_stays_today():
    db = fake_db(manual=[])
    st = world()
    reads_on(st, [rdoc("XX", setups=broke_read("triggered"))])
    assert rstep(db, st, aplus=["XX"])["added"] == ["XX"]
    reads_on(st, [rdoc("XX", setups=broke_read("stopped"))])
    r = rstep(db, st, later(1))                                                 # no A+ record now; met today
    assert r["symbols"] == ["XX"] and r["removed"] == [] and r["changed"] is False


def test_G0_b_the_same_entry_next_session_with_a_broken_read_LEAVES():
    """(b) met on PREV with PREV's read dead → stays all PREV; the next session's first in-window step (04:00 ET)
    judges it by that newest read and it leaves as rules_broken."""
    db = fake_db(manual=[])
    st = world([armed("AAA", d=PREV)], [scan("AAA", 2e6, d=PREV)])
    reads_on(st, [rdoc("AAA", setups=dead("invalid"), d=PREV)])
    assert rstep(db, st, at(PREV, 10, 1), session=PREV)["added"] == ["AAA"]
    late = rstep(db, st, at(PREV, 19, 59), session=PREV)
    assert late["symbols"] == ["AAA"] and late["removed"] == []
    res = rstep(db, st, at(S, 4, 0))
    assert res["reason"] is None and res["symbols"] == [] and [r["reason"] for r in res["removed"]] == [RB]
    assert PISO[5:] in res["removed"][0]["text"]
    recs = broken_recs(db)
    assert len(recs) == 1 and recs[0]["session"] == ISO


def test_G0_c_a_today_record_with_a_broken_read_still_SEATS():
    db = fake_db(manual=[])
    st = world([armed("AAA")], [scan("AAA", 2e6)])
    reads_on(st, [rdoc("AAA", setups=dead("building"))])
    res = rstep(db, st)
    assert res["added"] == ["AAA"] and res["skipped"][RBK] == 0 and entry_of(db, "AAA")["kind"] == C.RULES_KINDS[0]
    assert broken_recs(db) == []


def test_G0_c_a_today_record_of_a_broken_name_on_the_broker_list_counts_as_not_eligible():
    db = fake_db(manual=[])
    st = world([armed("AAA")], [scan("AAA", 2e6)], flagged=["AAA"])
    reads_on(st, [rdoc("AAA", setups=dead("building"))])
    res = rstep(db, st)
    assert res["not_eligible"] == ["AAA"] and res["skipped"][RBK] == 0 and res["added"] == []


def test_G0_d_the_back_fill_record_of_the_previous_session_with_a_broken_newest_read_is_skipped():
    db = fake_db(manual=[])
    st = world([armed("AAA", d=PREV)], [scan("AAA", 2e6, d=PREV)])
    reads_on(st, [rdoc("AAA", setups=armed_read(), d=PREV), rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, auto_prior=auto_doc(session=PISO))
    assert res["backfilled"] == [PISO] and res["added"] == [] and res["skipped"][RBK] == 1
    assert entry_of(db, "AAA") is None and broken_recs(db) == []


def test_G0_d_NEGATIVE_today_record_seats_while_the_back_fill_record_of_the_same_name_is_skipped():
    db = fake_db(manual=[])
    st = world([armed("AAA", d=PREV), armed("AAA")], [scan("AAA", 2e6, d=PREV), scan("AAA", 2e6)])
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, auto_prior=auto_doc(session=PISO))
    assert res["backfilled"] == [PISO] and res["added"] == ["AAA"] and res["skipped"][RBK] == 1
    e = entry_of(db, "AAA")
    assert e["last_met_session"] == ISO and e["sessions"] == [ISO]


def test_a_back_fill_record_of_a_broken_name_on_the_broker_list_counts_as_broken_not_as_not_eligible():
    db = fake_db(manual=[])
    st = world([armed("AAA", d=PREV)], [scan("AAA", 2e6, d=PREV)], flagged=["AAA"])
    reads_on(st, [rdoc("AAA", setups=dead("building"), d=PREV)])
    res = rstep(db, st, auto_prior=auto_doc(session=PISO))
    assert res["skipped"][RBK] == 1 and res["skipped"][C.RULES_SKIPPED_KEYS[2]] == 0
    assert res["not_eligible"] == []
    db2 = fake_db(manual=[])                                                    # control: meets → 🚫 counts it
    reads_on(st, [rdoc("AAA", setups=armed_read(), d=PREV)])
    assert rstep(db2, st, auto_prior=auto_doc(session=PISO))["not_eligible"] == ["AAA"]


# ── 12. G0 (f): ONE named boundary, strict ──────────────────────────────────────────────────────────────────────
def test_G0_f_the_boundary_is_one_named_helper_and_strict():
    assert R._judged(PISO, ISO) is True and R._judged(window()[0], ISO) is True
    assert R._judged(ISO, ISO) is False                                          # strict: today is never judged
    assert R._judged("2099-01-01", ISO) is False
    for bad in (None, 7, S, PREV, b"2026-11-12"):
        assert R._judged(bad, ISO) is False
    assert R._judged(PISO, None) is False and R._judged(PISO, S) is False
    src = inspect.getsource(R._judged)
    assert "since < iso" in src and "<=" not in src
    comp = inspect.getsource(R._compute)
    assert comp.count("_judged(") == 2
    for typed in ("< iso", "<= iso", "!= iso", "== iso"):
        assert typed not in comp, typed                                         # never a retyped comparison


def test_G0_f_mutation_a_non_strict_boundary_removes_a_name_that_met_today(monkeypatch):
    db, st = seat_today(read=armed_read())
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    assert rstep(db, st, later(1))["symbols"] == ["AAA"]                        # control
    monkeypatch.setattr(R, "_judged", lambda since, iso: isinstance(since, str) and since <= iso)
    r = rstep(db, st, later(2))
    assert r["symbols"] == [] and [x["reason"] for x in r["removed"]] == [RB]  # the (a) pin bites the mutant


def test_G0_f_mutation_never_judged_keeps_a_name_from_last_session(monkeypatch):
    monkeypatch.setattr(R, "_judged", lambda since, iso: False)
    db, st = seat()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    assert rstep(db, st, later(1))["symbols"] == ["AAA"]                        # the (b) pin bites this mutant


# ── 12b. [C7] rules_broken ──────────────────────────────────────────────────────────────────────────────────────
def test_C7_rules_broken_judges_only_a_str_since_not_newer_than_the_read():
    rr = {"AAA": {"session": ISO, "meets": False, "words": ["x"]}}
    for since in (None, 7, S, PREV, b"2026-11-13"):
        assert R.rules_broken("AAA", since, rr) is None
    assert R.rules_broken("AAA", ISO, None) is None and R.rules_broken("AAA", ISO, "junk") is None
    assert R.rules_broken("BBB", ISO, rr) is None
    assert R.rules_broken("AAA", "2026-11-16", rr) is None                     # read older than the evidence
    assert R.rules_broken("AAA", ISO, rr) is rr["AAA"] and R.rules_broken("AAA", PISO, rr) is rr["AAA"]
    for meets in (True, None):
        assert R.rules_broken("AAA", ISO, {"AAA": dict(rr["AAA"], meets=meets)}) is None


def test_C7_NEGATIVE_an_aplus_today_with_only_an_older_dead_read_is_kept():
    db = fake_db(manual=[])
    st = world()
    reads_on(st, [rdoc("GP", setups=dead("invalid"), d=PREV)])
    ap = dict(entry("GP", volume=None), why=C.AUTO_APLUS_WHY, aplus_at=utc(at(S, 9, 55)), setup="reversal_squeeze")
    res = rstep(db, st, auto_prior=auto_doc([ap]))
    assert res["added"] == ["GP"]
    res2 = rstep(db, st, later(1), auto_prior=auto_doc([ap]))
    assert res2["symbols"] == ["GP"] and res2["removed"] == [] and res2["changed"] is False


def test_C7_NEGATIVE_an_entry_last_met_after_its_newest_read_is_kept_next_session():
    db, st = seat()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"), d=date.fromisoformat(window()[0]))])
    res = rstep(db, st, later(1))
    assert res["symbols"] == ["AAA"] and res["removed"] == []


# ── 13. a board read fault writes nothing ───────────────────────────────────────────────────────────────────────
def test_a_board_read_fault_today_writes_nothing():
    db, st = seat()
    before = snap(db, C.RULES_DOC_ID)
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))], fail_dates={ISO})
    res = rstep(db, st, later(1))
    assert res["reason"] == C.RULES_STEP_REASONS[3] and res["changed"] is False and res["symbols"] == ["AAA"]
    assert snap(db, C.RULES_DOC_ID) == before


def test_a_board_read_fault_on_one_older_session_writes_nothing():
    db, st = seat()
    before = snap(db, C.RULES_DOC_ID)
    reads_on(st, [], fail_dates={window()[0]})                                 # never read → walks back to it
    res = rstep(db, st, later(1))
    assert res["reason"] == C.RULES_STEP_REASONS[3] and snap(db, C.RULES_DOC_ID) == before


def test_NEGATIVE_nothing_to_judge_reads_no_board():
    db = fake_db(manual=[])
    st = world()
    c = reads_on(st, fail_dates=set(window()))
    res = rstep(db, st)
    assert res["reason"] is None and c.finds == []
    db2, st2 = fake_db(manual=[]), world([stamped("SSA", d=S, hm=(9, 50))], [scan("SSA", 2e6)])
    c2 = reads_on(st2, fail_dates=set(window()))                               # a ⛔🩳🔒 record only
    res2 = rstep(db2, st2)
    assert res2["added"] == ["SSA"] and c2.finds == []


# ── 14. reads are lazy ───────────────────────────────────────────────────────────────────────────────────────────
def test_reads_are_lazy_one_find_per_source_when_read_today(monkeypatch):
    monkeypatch.setattr(GC, "GAJJALA_1M_ENABLED", True)
    db, st = seat()
    c5 = reads_on(st, [rdoc("AAA", setups=armed_read())])
    c1 = reads_on(st, [], key=V.GG1.key)
    tf = []
    pc = st[V.GG5.key].coll(ST.POTENTIALS)
    real = pc.find
    pc.find = lambda q=None, projection=None: (tf.append(q), real(q))[1]
    rstep(db, st, later(1))
    assert c5.finds == [{"date": ISO}] and c1.finds == [{"date": ISO}]
    assert tf == [{"date": ISO}]                                                 # the tracker finds are unchanged


def test_reads_walk_back_only_while_a_name_has_no_read():
    db, st = seat()
    c = reads_on(st, [rdoc("AAA", setups=armed_read(), d=PREV)])
    rstep(db, st, later(1))
    assert c.finds == [{"date": ISO}, {"date": PISO}]
    c = reads_on(st, [])
    rstep(db, st, later(2))
    assert [q["date"] for q in c.finds] == sorted(window(), reverse=True)    # never a date outside the window
    assert set(q["date"] for q in c.finds) <= set(window())


# ── 15. ⛔🩳🔒 entries are never judged ─────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_sissr_entry_with_a_dead_read_is_untouched():
    """Both seated last session; BBB (✅, meeting read) makes the step load today's reads, so SSA's dead read IS in
    `reads` — SSA (⛔🩳🔒) is still untouched."""
    db = fake_db(manual=[])
    st = world([stamped("SSA", d=PREV, hm=(9, 50)), armed("BBB", d=PREV)],
               [scan("SSA", 2e6, d=PREV), scan("BBB", 2e6, d=PREV)])
    reads_on(st)
    assert sorted(rstep(db, st, at(PREV, 10, 1), session=PREV)["added"]) == ["BBB", "SSA"]
    assert entry_of(db, "SSA")["kind"] == C.RULES_KINDS[2]
    before = snap(db, C.RULES_DOC_ID)
    c = reads_on(st, [rdoc("SSA", setups=dead("invalid")), rdoc("BBB", setups=armed_read())])
    res = rstep(db, st, later(1))
    assert c.finds, "the board reads must be loaded for this pin to bite"
    assert res["removed"] == [] and res["changed"] is False and sorted(res["symbols"]) == ["BBB", "SSA"]
    assert snap(db, C.RULES_DOC_ID) == before


def test_NEGATIVE_a_sissr_record_with_a_dead_read_is_never_skipped_as_rules_broken():
    """§3.4.1: a ⛔🩳🔒 record (kind RULES_KINDS[2]) is never skipped by the rules-broken check — pins the
    `r["kind"] in C.RULES_BROKEN_KINDS` guard of allrules._compute on the back-fill records (an EARLIER session, so
    `_judged` alone would let it through). The armed AAA (meeting read) makes the step load the board reads."""
    db = fake_db(manual=[])
    st = world([stamped("SSB", d=PREV, hm=(9, 50)), armed("AAA", d=PREV)],
               [scan("SSB", 2e6, d=PREV), scan("AAA", 2e6, d=PREV)])
    c = reads_on(st, [rdoc("SSB", setups=dead("invalid"), d=PREV), rdoc("AAA", setups=armed_read(), d=PREV)])
    res = rstep(db, st, auto_prior=auto_doc(session=PISO))
    assert c.finds, "the board reads must be loaded for this pin to bite"
    assert res["backfilled"] == [PISO] and sorted(res["added"]) == ["AAA", "SSB"]
    assert entry_of(db, "SSB")["kind"] == C.RULES_KINDS[2] and entry_of(db, "AAA")["kind"] == C.RULES_KINDS[0]
    assert res["skipped"][RBK] == 0 and broken_recs(db) == []


# ── 16. G1 (e): the broken ✅ name leaves Watch — and the kept switch's demotion path ─────────────────────────────
def _stamped_seat(sym="AAA", **kw):
    """A ⛔🩳🔒-stamped tracker of PREV that armed on PREV → a ✅ armed entry last met PREV, stamp of PREV."""
    db = fake_db(manual=[])
    st = world([stamped(sym, d=PREV, hm=(9, 35), arms=[at(PREV, 9, 41)], **kw)], [scan(sym, 2e6, d=PREV)])
    reads_on(st)
    assert rstep(db, st, at(PREV, 10, 1), session=PREV)["added"] == [sym]
    e = entry_of(db, sym)
    assert e["kind"] == C.RULES_KINDS[0] and e["last_met_session"] == PISO
    return db, st


def test_G1_e_default_switch_off_a_stamped_broken_entry_leaves_watch_not_sissr():
    assert C.RULES_BROKEN_TO_SISSR is False
    db, st = _stamped_seat()
    e0 = copy.deepcopy(entry_of(db, "AAA"))
    assert e0["si_ssr"]["session"] in window()                                 # a stamp the switch WOULD use
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["symbols"] == [] and [r["reason"] for r in res["removed"]] == [RB]
    assert rules_doc(db)["entries"] == [] and len(broken_recs(db)) == 1
    assert not any(e.get("kind") == C.RULES_KINDS[2] for e in rules_doc(db)["entries"])
    e = copy.deepcopy(e0)
    assert R._to_sissr(e, set(window()), e0["si_ssr"]) is False and e == e0    # kind unchanged, nothing moved


def test_C6_NEGATIVE_the_switch_off_leaves(monkeypatch):
    monkeypatch.setattr(C, "RULES_BROKEN_TO_SISSR", False)
    db, st = _stamped_seat()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["symbols"] == [] and res["removed"][0]["reason"] == RB


def test_C6_switch_on_a_stamped_broken_entry_goes_back_to_sissr_in_place(sissr_on):
    db, st = _stamped_seat()
    st0 = copy.deepcopy(entry_of(db, "AAA")["si_ssr"])
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["removed"] == [] and res["symbols"] == ["AAA"] and broken_recs(db) == []
    e = entry_of(db, "AAA")
    assert e["kind"] == C.RULES_KINDS[2] and e["si_ssr"] == st0
    assert e["first_met_session"] == e["last_met_session"] == st0["session"] == PISO and e["sessions"] == [PISO]
    assert e["first_met_at"] == e["last_met_at"] == st0["first_at"]
    assert SEC.sissr_words(e) is not None
    rev = rules_doc(db)["rev"]
    res2 = rstep(db, st, later(2))
    assert res2["changed"] is False and rules_doc(db)["rev"] == rev
    st2 = world([armed("AAA")], [scan("AAA", 2e6)])                            # re-armed today → ✅ again
    reads_on(st2, [rdoc("AAA", setups=armed_read())])
    rstep(db, st2, later(3))
    assert entry_of(db, "AAA")["kind"] == C.RULES_KINDS[0]


def test_C6_NEGATIVE_a_stamp_outside_the_window_leaves(sissr_on):
    old = date.fromisoformat(window()[0]) - timedelta(days=7)
    db, st = _stamped_seat(st=stamp(at(old, 9, 35), d=old))
    assert entry_of(db, "AAA")["si_ssr"]["session"] == old.isoformat()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["symbols"] == [] and res["removed"][0]["reason"] == RB


def test_C6_NEGATIVE_no_stamp_leaves(sissr_on):
    db, st = seat()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    assert rstep(db, st, later(1))["removed"][0]["reason"] == RB


def test_C6_NEGATIVE_a_stamp_without_a_readable_first_at_leaves(sissr_on):
    db, st = seat()
    st0 = stamp(at(PREV, 9, 35), d=PREV)
    st0["first_at"] = "junk"
    db[C.COLL_LIST].docs[C.RULES_DOC_ID]["entries"][0]["si_ssr"] = st0
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    assert rstep(db, st, later(1))["removed"][0]["reason"] == RB
    e = {"si_ssr": stamp(at(S, 9, 35), d=S), "kind": "armed"}
    assert R._to_sissr(dict(e, si_ssr=dict(e["si_ssr"], first_at=None)), set(window())) is False
    assert R._to_sissr(dict(e, si_ssr="junk"), set(window())) is False
    assert R._to_sissr(dict(e, si_ssr=dict(e["si_ssr"], session=None)), set(window())) is False


def _old_stored_stamp(db):
    """The stored (EARLIEST) stamp moved 7 days before the window; today's tracker keeps its in-window stamp."""
    old = date.fromisoformat(window()[0]) - timedelta(days=7)
    st_old = stamp(at(old, 9, 35), d=old)
    db[C.COLL_LIST].docs[C.RULES_DOC_ID]["entries"][0]["si_ssr"] = st_old
    return st_old


def _today_stamped_world(sym="AAA"):
    """Today's tracker is ⛔🩳🔒-stamped but NOT armed → a si_ssr record only (it never refreshes a ✅ entry)."""
    return world([stamped(sym, d=S, hm=(9, 35))], [scan(sym, 2e6)])


def test_C6_an_old_stored_stamp_falls_back_to_todays_stamp_in_ONE_write(sissr_on):
    """REFIX 12-09: stored stamp outside the window + today's tracker stamped → demoted in place on the SAME pass —
    no rules_broken record, no remove-then-re-add, kind si_ssr, the EARLIEST stamp kept, met times = today's stamp."""
    db, _st = _stamped_seat()
    st_old = _old_stored_stamp(db)
    st = _today_stamped_world()
    today = stamp(at(S, 9, 35), d=S)
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["removed"] == [] and res["added"] == [] and res["symbols"] == ["AAA"] and broken_recs(db) == []
    e = entry_of(db, "AAA")
    assert e["kind"] == C.RULES_KINDS[2] and e["si_ssr"]["session"] == st_old["session"]
    assert e["first_met_session"] == e["last_met_session"] == today["session"] == ISO and e["sessions"] == [ISO]
    assert R._u(e["first_met_at"]) == R._u(e["last_met_at"]) == R._u(today["first_at"])
    rev = rules_doc(db)["rev"]
    res2 = rstep(db, st, later(2))
    assert res2["changed"] is False and res2["removed"] == [] and res2["added"] == [] and rules_doc(db)["rev"] == rev


def test_C6_NEGATIVE_the_fallback_needs_this_steps_si_ssr_record(sissr_on):
    """No si_ssr record this step (tracker unstamped) → the old stored stamp alone → leaves as rules_broken."""
    db, st = seat()
    _old_stored_stamp(db)
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["symbols"] == [] and [r["reason"] for r in res["removed"]] == [RB]


def test_C6_NEGATIVE_the_fallback_is_off_with_the_switch():
    assert C.RULES_BROKEN_TO_SISSR is False
    db, _st = _stamped_seat()
    _old_stored_stamp(db)
    st = _today_stamped_world()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["symbols"] == [] and [r["reason"] for r in res["removed"]] == [RB]


@pytest.mark.parametrize("on", [True, False])
def test_an_under_floor_stamp_today_never_demotes_and_never_ping_pongs(monkeypatch, on):
    """Verifier 12-09 (scratch verify2/test_v2c.py, adapted to G0/G1): today's stamped tracker is UNDER the floor, so
    its records are skipped — no fallback stamp; the entry (last met PREV) leaves once and stays out. With the switch
    off (G1) the "never demotes" half is moot; the no-ping-pong half holds either way."""
    monkeypatch.setattr(C, "RULES_BROKEN_TO_SISSR", on)
    db, _st = _stamped_seat()
    _old_stored_stamp(db)
    st = world([stamped("AAA", vol=10, d=S, hm=(9, 35), arms=[at(S, 9, 41)])], [scan("AAA", 10)])
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    r = rstep(db, st, later(1))
    assert r["symbols"] == [] and [x["reason"] for x in r["removed"]] == [RB], r
    r2 = rstep(db, st, later(2))
    assert r2["changed"] is False and r2["symbols"] == []


def test_to_sissr_prefers_the_stored_stamp_and_rejects_a_bad_fallback(sissr_on):
    w = set(window())
    old = date.fromisoformat(window()[0]) - timedelta(days=7)
    st_s, st_t, st_o = stamp(at(S, 9, 35), d=S), stamp(at(S, 10, 5), d=S), stamp(at(old, 9, 35), d=old)
    e = {"si_ssr": st_s, "kind": "armed"}
    assert R._to_sissr(e, w, st_t) is True and e["first_met_at"] == R._u(st_s["first_at"])      # stored wins
    e = {"si_ssr": st_o, "kind": "armed"}
    assert R._to_sissr(e, w, st_t) is True and e["first_met_at"] == R._u(st_t["first_at"]) and e["si_ssr"] is st_o
    for bad in (None, "junk", st_o, dict(st_t, first_at=None), dict(st_t, session=None), dict(st_t, first_at="junk")):
        e = {"si_ssr": st_o, "kind": "armed"}
        assert R._to_sissr(e, w, bad) is False and e == {"si_ssr": st_o, "kind": "armed"}          # NEGATIVE


def test_C6_NEGATIVE_broker_and_aged_win_over_broken():
    db, st = _stamped_seat()
    flags(st, ["AAA"])
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    assert [r["reason"] for r in rstep(db, st, later(1))["removed"]] == [C.RULES_REASONS[2]]
    db = fake_db(manual=[])
    old = (date.fromisoformat(window()[0]) - timedelta(days=7)).isoformat()
    db[C.COLL_LIST].docs[C.RULES_DOC_ID] = {"_id": C.RULES_DOC_ID, "rev": 1, "entries": [
        {"symbol": "OLD", "kind": "armed", "last_met_session": old, "first_met_session": old, "sessions": [old]}]}
    st = world()
    reads_on(st, [rdoc("OLD", setups=dead("invalid"))])
    assert [r["reason"] for r in rstep(db, st)["removed"]] == [C.RULES_REASONS[0]]


# ── 18 / 19. one record per (name, session); a re-arm seats again and stays that day ────────────────────────────
def test_one_rules_broken_record_per_name_and_session_and_a_re_arm_seats_again_for_the_day():
    db, st = seat()
    for reason in C.RULES_REASONS:                                              # a stored record of each reason, today
        db[C.COLL_LIST].docs[C.RULES_DOC_ID].setdefault("removed", []).append(
            {"symbol": "AAA", "at": utc(at(S, 9, 0)), "at_et": "09:00", "session": ISO, "reason": reason, "text": None})
    rev = rules_doc(db)["rev"]
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    rstep(db, st, later(1))
    recs = broken_recs(db)
    assert rules_doc(db)["rev"] == rev + 1 and len(recs) == 1 and recs[0]["at"] == R._u(later(1))
    st2 = world([armed("AAA")], [scan("AAA", 2e6)])
    reads_on(st2, [rdoc("AAA", setups=armed_read())])
    res = rstep(db, st2, later(2))
    assert res["added"] == ["AAA"]                                              # 19. re-armed → seated again
    reads_on(st2, [rdoc("AAA", setups=dead("partial"))])
    res = rstep(db, st2, later(3))
    assert res["symbols"] == ["AAA"] and res["removed"] == []                  # G0: met today → stays the day
    assert len(broken_recs(db)) == 1
    others = [r["reason"] for r in rules_doc(db)["removed"] if r["reason"] != RB]
    assert sorted(others) == sorted(C.RULES_REASONS[:3])                        # NEGATIVE: never replaced


def test_NEGATIVE_a_record_of_another_session_is_kept():
    db, st = seat()
    db[C.COLL_LIST].docs[C.RULES_DOC_ID].setdefault("removed", []).append(
        {"symbol": "AAA", "at": utc(at(PREV, 11, 0)), "at_et": "11:00", "session": PISO, "reason": RB, "text": "x"})
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    rstep(db, st, later(1))
    assert sorted(r["session"] for r in broken_recs(db)) == [PISO, ISO]


# ── 20. back-fill ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("read, seated", [(lambda: dead("partial"), False), (armed_read, True)])
def test_back_fill_is_judged_by_its_own_session_read(read, seated):
    db = fake_db(manual=[])
    st = world([armed("AAA", d=PREV)], [scan("AAA", 2e6, d=PREV)])
    reads_on(st, [rdoc("AAA", setups=read(), d=PREV)])
    res = rstep(db, st, auto_prior=auto_doc(session=PISO))
    assert res["backfilled"] == [PISO]
    assert (res["added"] == ["AAA"]) is seated
    assert res["skipped"][RBK] == (0 if seated else 1)


# ── 21. [C9] other docs untouched ────────────────────────────────────────────────────────────────────────────────
def test_C9_a_removing_step_writes_only_the_rules_doc():
    db = fake_db(manual=["OMH"], auto=auto_doc())
    st = world([armed("AAA", d=PREV)], [scan("AAA", 2e6, d=PREV)])
    reads_on(st)
    assert rstep(db, st, at(PREV, 10, 1), session=PREV)["added"] == ["AAA"]
    owner, auto = snap(db, C.LIST_DOC_ID), snap(db, C.AUTO_DOC_ID)
    db[C.COLL_LIST].updates.clear()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    assert rstep(db, st, later(1))["removed"][0]["reason"] == RB
    assert snap(db, C.LIST_DOC_ID) == owner and snap(db, C.AUTO_DOC_ID) == auto
    assert db[C.COLL_LIST].updates and all(q.get("_id") == C.RULES_DOC_ID for q in db[C.COLL_LIST].updates)
    for name in (C.COLL_TILES, C.COLL_ALERTS, C.COLL_STATE):
        assert db[name].writes == 0


# ── 22. words ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_served_words_say_it_stays_all_day_then_leaves_from_the_next_session(monkeypatch):
    h = C.SECTION_HINTS["rules"]
    out = h.format(boards="🚩 5-min", floor=C.RULES_MIN_VOLUME, keep=C.RULES_KEEP_SESSIONS, not_seated="")
    assert "It stays all day on any session it meets them." in out
    assert "From the next session it leaves once its newest read is no longer trigger armed or A+" in out
    assert "stays until" not in out and "bounce" not in out.lower()
    assert f"{C.RULES_KEEP_SESSIONS} sessions" in out
    line = R.rules_line()
    assert "it stays all day on any session it meets them" in line
    assert "from the next session it leaves once its newest board read" in line
    assert f"{C.RULES_KEEP_SESSIONS} sessions" in line
    assert "never rings" in line and "never remove it" not in line and "bounce" not in line.lower()
    assert C.SECTION_WORDS[C.SISSR_KEY] not in line and "goes back" not in line   # G1: none goes back there
    monkeypatch.setattr(C, "RULES_BROKEN_TO_SISSR", True)                         # the kept switch's words
    assert C.SECTION_WORDS[C.SISSR_KEY] in R.rules_line()


def test_NEGATIVE_the_sissr_hint_is_untouched_and_never_says_a_broken_name_comes_back():
    h = C.SECTION_HINTS["sissr"]
    assert "It stays until {keep} sessions pass without it being tagged a potential again" in h
    assert "goes back" not in h and "back to" not in h


# ── 23. source guard ─────────────────────────────────────────────────────────────────────────────────────────────
def _consts(fn) -> list:
    tree = ast.parse(inspect.getsource(fn).lstrip())
    f = tree.body[0]
    doc = f.body[0].value if f.body and isinstance(f.body[0], ast.Expr) else None
    return [n.value for n in ast.walk(f) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n is not doc]


def test_source_guard_no_typed_state_word_and_the_named_tests():
    for fn in (R.read_meets, R.rule_reads, R.rules_broken, R._read_words, R._to_sissr, R._broken_text, R._judged):
        for s in _consts(fn):
            for w in STATE_WORDS:
                assert not re.search(rf"\b{w}\b", s), (fn.__name__, s)
    src = inspect.getsource(R.read_meets)
    assert "potential_kind" in src and "BREAK_STATES" in src and "_is_add_doc" not in src
    full = inspect.getsource(R)
    for bad in ("notify", "send(", "claim_key", "load_day", "hooks", "cross_alerts", "frames_for"):
        assert bad not in full, bad


# ── 24. mutation controls ────────────────────────────────────────────────────────────────────────────────────────
def test_mutation_read_meets_always_true_keeps(monkeypatch):
    monkeypatch.setattr(R, "read_meets", lambda d: True)
    db, st = seat()
    reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    assert rstep(db, st, later(1))["symbols"] == ["AAA"]


def test_mutation_break_states_without_triggered_breaks_a_triggered_read(monkeypatch):
    db = fake_db(manual=[])
    st = world()
    reads_on(st, [rdoc("XX", setups=broke_read("triggered"), d=PREV)])
    assert rstep(db, st, at(PREV, 10, 1), session=PREV, aplus=["XX"])["added"] == ["XX"]
    assert rstep(db, st, later(1))["symbols"] == ["XX"]                         # control: triggered meets
    monkeypatch.setattr(EM, "BREAK_STATES", ("aplus",))
    res = rstep(db, st, later(2))
    assert res["symbols"] == [] and [r["reason"] for r in res["removed"]] == [RB]


def test_mutation_no_judged_kinds_removes_nothing(monkeypatch):
    monkeypatch.setattr(C, "RULES_BROKEN_KINDS", ())
    db, st = seat()
    c = reads_on(st, [rdoc("AAA", setups=dead("invalid"))])
    res = rstep(db, st, later(1))
    assert res["symbols"] == ["AAA"] and res["removed"] == [] and c.finds == []


def test_the_stored_text_is_built_from_the_constants():
    rd = {"session": ISO, "meets": False, "words": ["a", "b"]}
    assert R._broken_text(rd) == C.RULES_BROKEN_TEXT.format(md=ISO[5:], words=C.RULES_BROKEN_SEP.join(["a", "b"]))
    assert json.dumps(rd)
