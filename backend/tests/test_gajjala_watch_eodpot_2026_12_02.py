"""🌙 EOD potentials — the list engine (spec eodpot rev 2 2026-12-02 §3.1–3.2, WP be-engine).

Ajay 2026-12-02 ~17:45 ET, verbatim: "Can you add a tag or make the potentials to watch list EOD automatically..
Use this space".

Pins: a LIST, not a seat (no `symbols` key, no current_symbols / row_block); the doc's OWN-session path through
`newpot.live_kind` (a seat-day 🪦 step never un-marks); all five GC.SETUPS; the 🌆 `intact` pin; levels printed only for a
trigger-armed potential with `ledger.plan_of` "ok" [C2]; the floor OFF by default and `auto.volume_of` when ON [C4];
🚫 / ⛔🩳🔒 / his × out, his own names kept; every × recorded [C5]; date / datetime / ISO [C3]; judged once; next session
only. NEGATIVES are the point.
"""
from __future__ import annotations

import ast
import copy
import inspect
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import stages as SG
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import auto as A
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import eodpot as P
from chart_maps.gajjala_watch import eodwatch as EW
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch.store import _CAS_TRIES
from tests.test_gajjala_store import FakeColl

ET = ZoneInfo("America/New_York")
B = date(2026, 12, 2)              # Wed — the judged session
S = date(2026, 12, 3)              # Thu — the mark session
S2 = date(2026, 12, 4)             # Fri
SAT = date(2026, 12, 5)
BI, SI, S2I = B.isoformat(), S.isoformat(), S2.isoformat()
POT = GC.POTENTIAL_STATE
ARMED, BUILDING = GC.POTENTIAL_KINDS
MOD = Path(P.__file__)
CONST = Path(C.__file__)


def et(d, h, m, s=0):
    return datetime(d.year, d.month, d.day, h, m, s, tzinfo=ET)


def z(t):
    return t.astimezone(timezone.utc)


NOW = z(et(S, 4, 1, 30))


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────
class Counting(FakeColl):
    def __init__(self, docs=None, fail=False):
        super().__init__(docs, fail)
        self.finds = []

    def find(self, q=None, projection=None):
        self.finds.append((copy.deepcopy(q), copy.deepcopy(projection)))
        return super().find(q, projection)


class ListColl(FakeColl):
    def __init__(self, docs=None, fail=False):
        super().__init__(docs, fail)
        self.reads, self.updates = [], []

    def find_one(self, q=None, projection=None):
        self.reads.append((copy.deepcopy(q), copy.deepcopy(projection)))
        return super().find_one(q)

    def update_one(self, q, upd, upsert=False):
        self.updates.append(copy.deepcopy(q))
        return super().update_one(q, upd, upsert)


def edb(manual=("OMH",), doc=None, *, fail=False):
    docs = [{"_id": C.LIST_DOC_ID, "symbols": list(manual)}]
    if doc is not None:
        docs.append(dict(doc, _id=C.EODPOT_DOC_ID))
    return {C.COLL_LIST: ListColl(docs, fail=fail), C.COLL_TILES: FakeColl(), C.COLL_ALERTS: FakeColl(),
            C.COLL_STATE: FakeColl()}


def pdoc(db):
    return db[C.COLL_LIST].docs.get(C.EODPOT_DOC_ID)


def preads(db):
    return [q for q, _p in db[C.COLL_LIST].reads if q == {"_id": C.EODPOT_DOC_ID}]


def sp(d, hh, mm, state=POT, kind=ARMED):
    """One state_path step as potential.py writes it (`at` = UTC ISO, `at_et` = HH:MM)."""
    return {"at": z(et(d, hh, mm)).isoformat(), "at_et": f"{hh:02d}:{mm:02d}", "state": state, "kind": kind,
            "bar_t": None}


def tdoc(sym, setup, path, d=B, *, trigger=2.09, stop=2.0224, vol=None, **extra):
    last = {"trigger": trigger, "stop": stop, "at": z(et(d, 19, 55))}
    if vol is not None:
        last["session_volume"] = vol
    return dict({"_id": ST.potential_key(d, sym, setup), "date": d.isoformat(), "symbol": sym, "setup": setup,
                 "state_path": path, "last": last}, **extra)


def armed(sym, setup="intraday_vcp", d=B, hh=16, mm=58, **kw):
    return tdoc(sym, setup, [sp(d, 9, 40, kind=BUILDING), sp(d, hh, mm)], d, **kw)


def building(sym, setup="horizontal_fade", d=B, hh=19, mm=46, **kw):
    return tdoc(sym, setup, [sp(d, 10, 5, kind=BUILDING), sp(d, 15, 0, "invalid", None),
                             sp(d, hh, mm, kind=BUILDING)], d, **kw)


def scan(sym, d=B, vol=None):
    last = {} if vol is None else {"volume": vol}
    return {"_id": f"{d.isoformat()}|{sym}", "date": d.isoformat(), "symbol": sym, "last": last}


def world(trackers=(), *, scans=(), flagged=(), fail=()):
    g5 = ST.GajjalaStore(colls={
        ST.SCAN: Counting(list(scans), fail="scan" in fail),
        ST.POTENTIALS: Counting(list(trackers), fail="trackers" in fail),
        ST.STATE: FakeColl([{"_id": ST.BROKER_STATE_ID, "added": list(flagged)}], fail="broker" in fail)})
    g1 = ST.GajjalaStore(colls={ST.POTENTIALS: Counting([])}, variant=V.GG1)
    return {V.GG5.key: g5, V.GG1.key: g1}


def tfinds(st):
    return len(st[V.GG5.key].coll(ST.POTENTIALS).finds)


def run(db, st, now=NOW, *, session=S, dry=False):
    return P.step(now, session, db=db, dry=dry, stores=st)


BASE = [armed("LVWR", hh=16, mm=58), armed("BFRG", "reversal_squeeze", hh=17, mm=30),
        building("LGHL", hh=19, mm=46), armed("VRAX", "reversal_squeeze", hh=18, mm=10),
        tdoc("DEAD", "intraday_vcp", [sp(B, 10, 0), sp(B, 12, 0, "stopped", None)])]


# ── constants ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_constants_are_the_named_ones_and_the_tuples_unpack():
    assert C.EODPOT_DOC_ID not in (C.LIST_DOC_ID, C.AUTO_DOC_ID, C.RULES_DOC_ID, C.NEWPOT_DOC_ID, C.EOD_DOC_ID,
                                   C.RUNNERS_DOC_ID, C.STATE_LATEST_ID)
    assert C.EODPOT_MODULE == P.__name__ and C.EODPOT_KEEP_SESSIONS == 1 and C.EODPOT_ON is True
    assert C.EODPOT_READINGS[:3] == ("live_at_cut", "after_close", "every")
    assert C.EODPOT_READING == C.EODPOT_READINGS[0] and set(C.EODPOT_READING_WORDS) == set(C.EODPOT_READINGS)
    assert (P._R_DISMISSED, P._R_NOT_ELIGIBLE, P._R_AGED) == C.EODPOT_REASONS
    assert (P._SK_DISMISSED, P._SK_NOT_ELIGIBLE, P._SK_SI_SSR, P._SK_VOL_UNKNOWN, P._SK_UNDER_FLOOR) == \
        C.EODPOT_SKIP_KEYS == tuple(C.EODPOT_SKIPPED_PART)
    assert (P._OFF, P._LIST_UNREADABLE, P._BROKER_UNREADABLE, P._BOARDS_UNREADABLE, P._WRITE_FAILED) == \
        C.EODPOT_STEP_REASONS
    assert (P._ST_OK, P._ST_UNREADABLE, P._ST_OFF) == C.EODPOT_STATES
    assert C.EODPOT_OUT_KEYS == ("n", "judged", "kept", "removed", "reason")
    assert C.EOD_KINDS[2] == "intact"                                       # the rules_line seats test reads it by index


def test_the_floor_source_line_is_None_never_a_typed_number():
    src = CONST.read_text()
    assert re.search(r"^EODPOT_MIN_VOLUME = None\b", src, re.M)
    assert C.EODPOT_MIN_VOLUME is None and P._floor() is None
    assert re.search(r"^EODPOT_READING = EODPOT_READINGS\[0\]", src, re.M)


_BASE = "9f92de71"                                                 # main just before the 🌙 build


def _head(path: str):
    root = Path(__file__).resolve().parents[2]
    try:
        out = subprocess.run(["git", "-C", str(root), "show", f"{_BASE}:{path}"], capture_output=True, text=True,
                             timeout=20)
    except Exception:                                            # noqa: BLE001
        return None
    return out.stdout if out.returncode == 0 else None


def test_the_block_is_APPENDED_no_existing_line_edited_and_sections_untouched():
    head = _head("backend/chart_maps/gajjala_watch/constants.py")
    if head is None:
        pytest.skip("no git HEAD here")
    assert "EODPOT_" not in head and "EODPOT_" in CONST.read_text()
    ns: dict = {}
    exec(compile(head, "head_constants", "exec"), ns)                      # noqa: S102 — our own file at HEAD
    # RE-PINNED 2026-12-09 (spec rulesbroke) — SECTION_HINTS["rules"] differs from the base by ONE replaced sentence
    # (a ✅ name leaves when its newest read breaks the rules); every other key and section constant equals the base.
    # RE-PINNED 2026-12-09 again (his G0 "Next morning") — the replacement now says it stays all day on a session it
    # met them and leaves from the next session.
    for name in ("SECTION_KEYS", "SECTION_WORDS", "SECTIONS_FOLDED_DEFAULT"):
        assert getattr(C, name) == ns[name], name
    base = ns["SECTION_HINTS"]
    old = "It stays until {keep} sessions pass without it meeting them again, or your ×."
    new = ("It stays all day on any session it meets them. From the next session it leaves once its newest read is no "
           "longer trigger armed or A+; it also leaves once {keep} sessions pass without it meeting them again, or on "
           "your ×.")
    assert set(C.SECTION_HINTS) == set(base)
    for k in base:
        if k != "rules":
            assert C.SECTION_HINTS[k] == base[k], k
    assert old in base["rules"] and C.SECTION_HINTS["rules"] == base["rules"].replace(old, new)
    assert "eodpot" not in C.SECTION_KEYS


# ── own path / cut kind ──────────────────────────────────────────────────────────────────────────────────────────
def test_own_path_keeps_B_steps_only_and_an_unreadable_at_is_not_own():
    d = armed("X")
    d["state_path"] += [sp(S, 4, 1, "graveyard", None), {"at": "junk", "state": POT, "kind": ARMED},
                        {"state": POT, "kind": ARMED}, "junk"]
    own = P.own_path(d, BI)
    assert [s["at_et"] for s in own] == ["09:40", "16:58"]
    assert P.own_path(d, "junk") == [] and P.own_path(None, BI) == []


def test_a_UTC_evening_step_is_still_Bs_by_its_ET_date():
    d = tdoc("X", "intraday_vcp", [sp(B, 19, 59)])                        # 00:59 UTC on S
    assert P.cut_kind(d, BI) == ARMED and P.own_path(d, S) == []


@pytest.mark.parametrize("state", ["stopped", "invalid", "partial", "none", "aplus", "triggered"])
def test_NEGATIVE_a_dead_last_own_step_is_not_kept(state):
    d = tdoc("X", "intraday_vcp", [sp(B, 10, 0), sp(B, 19, 0, state, None)])
    assert P.cut_kind(d, BI) is None and not P.qualifies(d, BI, "live_at_cut", close_at=None)
    c, _ = P.candidates({"gajjala": [d]}, B)
    assert c == {}


def test_NEGATIVE_forming_with_no_kind_is_not_live():
    d = tdoc("X", "intraday_vcp", [sp(B, 10, 0, POT, None)])
    assert P.cut_kind(d, BI) is None


def test_a_seat_day_or_later_graveyard_step_never_unmarks():
    d = armed("LGHL")
    d["state_path"].append(sp(S, 4, 1, "graveyard", None))
    d["graveyard_on"] = SI
    assert P.cut_kind(d, BI) == ARMED
    d2 = armed("LGHL")
    d2["state_path"].append(sp(S2, 4, 1, "graveyard", None))
    assert P.cut_kind(d2, BI) == ARMED


def test_NEGATIVE_graveyarded_ON_B_is_never_kept_under_any_reading():
    d = armed("X", graveyard_on=BI)
    for r in C.EODPOT_READINGS:
        assert not P.qualifies(d, BI, r, close_at=P.close_at(B)), r
    assert P.cut_kind(d, BI) is None


def test_all_five_setups_kept_and_NEGATIVE_a_setup_outside_GC_SETUPS():
    docs = [armed(f"N{i}", s) for i, s in enumerate(GC.SETUPS)] + [armed("OUT", "divergence")]
    c, stats = P.candidates({"gajjala": docs}, B)
    assert sorted(c) == [f"N{i}" for i in range(len(GC.SETUPS))]
    assert {x["setup"] for x in c.values()} == set(GC.SETUPS) and "bull_flag" in GC.SETUPS and "kiss_fly" in GC.SETUPS
    assert stats == {"reading": "live_at_cut", "n_docs": 6, "n_names": 6}


# ── the 🌆 pin [C1] ───────────────────────────────────────────────────────────────────────────────────────────────
def _pin_docs():
    seat_day = armed("RACE", "horizontal_fade")
    seat_day["state_path"].append(sp(S, 4, 1, "graveyard", None))
    return [armed("A1", "intraday_vcp"), building("A2", "horizontal_fade"), armed("A3", "reversal_squeeze"),
            armed("BF", "bull_flag"), armed("KF", "kiss_fly"), armed("SIA", "intraday_vcp", si_ssr_add=True),
            armed("GRV", "intraday_vcp", graveyard_on=BI), tdoc("DD", "intraday_vcp", [sp(B, 10, 0),
                                                                                          sp(B, 11, 0, "stopped", None)]),
            armed("OLD", "intraday_vcp", d=date(2026, 12, 1)), seat_day]


def test_C1_the_moon_list_restricted_to_the_intact_setups_equals_eodwatch_intact_names():
    docs = {"gajjala": _pin_docs()}
    adds = A._si_ssr_adds(None, docs)
    moon = {CO.fold(d["symbol"]) for d in docs["gajjala"]
            if d["setup"] in C.EOD_INTACT_SETUPS and P.cut_kind(d, BI) is not None} - adds
    pit = {k: [dict(d, state_path=P.own_path(d, BI)) for d in v if d.get("graveyard_on") != BI]
           for k, v in docs.items()}
    assert moon == set(EW.intact_names(pit)[0]) == {"A1", "A2", "A3", "RACE"}


def test_NEGATIVE_a_bull_flag_live_at_the_cut_is_in_moon_and_not_in_intact_names():
    docs = {"gajjala": _pin_docs()}
    c, _ = P.candidates(docs, B)
    assert "BF" in c and "KF" in c and "BF" not in EW.intact_names(docs)[0]


def test_NEGATIVE_the_raw_seat_day_graveyard_step_drops_the_name_from_intact_names_not_from_moon():
    """Documents HIS CALL §7.4 (the 🪦 race in the LIVE 🌆 engine) — asserts NO fix: eodwatch reads the raw last step."""
    docs = {"gajjala": _pin_docs()}
    c, _ = P.candidates(docs, B)
    assert "RACE" in c and "RACE" not in EW.intact_names(docs)[0]


# ── levels [C2] ──────────────────────────────────────────────────────────────────────────────────────────────────
def _item_of(doc, monkeypatch=None):
    c, _ = P.candidates({"gajjala": [doc]}, B)
    (cand,) = c.values()
    e = P._entry_of(cand, SI, NOW)
    return e, P.item(e)


def test_C2_armed_with_a_usable_plan_prints_the_levels():
    e, it = _item_of(armed("LVWR"))
    assert e["plan"] == LG.PLANS[0] and (e["trigger"], e["stop"]) == (2.09, 2.0224)
    assert it["text"] == C.EODPOT_TEXT_LEVELS.format(glyph=C.EODPOT_GLYPH, md="12-02", at="16:58",
                                                    trigger=GT._px(2.09), stop=GT._px(2.0224),
                                                    state=PT.KIND_LABEL[ARMED])
    assert (it["trigger"], it["stop"]) == (2.09, 2.0224)


@pytest.mark.parametrize("trig,stop,plan", [(0.7304, 0.7304, "no_risk"), (2.0, 2.5, "no_plan"),
                                            (None, 2.0, "no_plan"), (float("nan"), 2.0, "no_plan"),
                                            (float("inf"), 2.0, "no_plan"), ("junk", 2.0, "no_plan")])
def test_C2_NEGATIVE_no_usable_plan_is_level_free_but_stored(trig, stop, plan):
    e, it = _item_of(armed("X", trigger=trig, stop=stop))
    assert e["plan"] == plan and e["stop"] == stop
    assert it["text"] == C.EODPOT_TEXT_STATE.format(glyph=C.EODPOT_GLYPH, md="12-02", at="16:58",
                                                   state=PT.KIND_LABEL[ARMED])
    assert it["trigger"] is None and it["stop"] is None and "stop" not in it["text"]


def test_C2_NEGATIVE_a_building_potential_with_a_clean_pair_is_level_free():
    e, it = _item_of(building("LGHL", trigger=3.57, stop=3.23))
    assert e["plan"] == "ok" and e["kind"] == BUILDING
    assert it["text"] == "🌙 12-02 19:46 · building" and it["trigger"] is None and it["stop"] is None


def test_C2_the_gate_is_ledger_plan_of(monkeypatch):
    monkeypatch.setattr(LG, "plan_of", lambda t, s: (LG.PLANS[1], None))
    e, it = _item_of(armed("LVWR"))
    assert e["plan"] == LG.PLANS[1] and it["trigger"] is None and "stop" not in it["text"]


def test_levels_fall_back_to_push_when_last_has_none():
    d = armed("X", trigger=None, stop=None)
    d["push"] = {"trigger": 3.57, "stop": 3.23}
    assert P.levels_of(d) == (3.57, 3.23, "ok")
    assert P.shows_levels(ARMED, "ok") and not P.shows_levels(BUILDING, "ok") and not P.shows_levels(ARMED, None)


# ── the step: kept, order, fields ────────────────────────────────────────────────────────────────────────────────
def test_the_first_minute_judges_B_once_and_stores_the_fields_in_order():
    db, st = edb(manual=["LVWR"]), world(BASE)
    res = run(db, st)
    assert set(res) == {"n", "judged", "kept", "removed", "reason", "changed"} and "symbols" not in res
    assert res["judged"] == BI and res["reason"] is None and res["changed"] is True
    assert res["kept"] == ["VRAX", "BFRG", "LVWR", "LGHL"] and res["n"] == 4      # armed newest first, then building
    d = pdoc(db)
    assert d["rev"] == 1 and d["by"] == A.BY_LOOP and [e["symbol"] for e in d["entries"]] == res["kept"]
    lv = next(e for e in d["entries"] if e["symbol"] == "LVWR")
    assert set(lv) == {"symbol", "session", "base_date", "setup", "setups", "kind", "live", "at_et", "trigger",
                       "stop", "plan", "url", "source", "added_at"}
    assert (lv["session"], lv["base_date"], lv["kind"], lv["live"], lv["at_et"]) == (SI, BI, ARMED, True, "16:58")
    assert lv["url"] == PT.deep_link("LVWR", "intraday_vcp") and lv["source"] == "gajjala"
    assert lv["added_at"] == EW._u(NOW)
    j = d["judged"][BI]
    assert set(j) == {"at", "reading", "floor", "n_docs", "n_names", "n_kept", "skipped"}
    assert (j["reading"], j["floor"], j["n_docs"], j["n_names"], j["n_kept"]) == ("live_at_cut", None, 5, 5, 4)
    assert j["skipped"] == {k: [] for k in C.EODPOT_SKIP_KEYS}


def test_his_own_name_is_KEPT_the_step_takes_no_manual():
    assert "manual" not in inspect.signature(P.step).parameters
    db = edb(manual=["LVWR"])
    assert "LVWR" in run(db, world(BASE))["kept"]


def test_judged_once_the_second_minute_reads_no_tracker_and_writes_nothing():
    db, st = edb(), world(BASE)
    run(db, st)
    assert tfinds(st) == 1
    rev = pdoc(db)["rev"]
    res = run(db, st, NOW + timedelta(minutes=1))
    assert res["judged"] is None and res["changed"] is False and res["n"] == 4 and tfinds(st) == 1
    assert pdoc(db)["rev"] == rev and len(db[C.COLL_LIST].updates) == 1


def test_NEGATIVE_trackers_None_is_boards_unreadable_no_write_judged_again(monkeypatch):
    db, st = edb(), world(BASE)
    real = A._tracker_docs
    monkeypatch.setattr(A, "_tracker_docs", lambda *a, **k: None)
    res = run(db, st)
    assert res["reason"] == "boards_unreadable" and pdoc(db) is None and db[C.COLL_LIST].updates == []
    monkeypatch.setattr(A, "_tracker_docs", real)
    assert run(db, st, NOW + timedelta(minutes=1))["judged"] == BI


def test_NEGATIVE_a_tracker_read_fault_is_boards_unreadable():
    db = edb()
    assert run(db, world(BASE, fail=("trackers",)))["reason"] == "boards_unreadable" and pdoc(db) is None


def test_dry_returns_writes_and_writes_nothing():
    db = edb()
    res = run(db, world(BASE), dry=True)
    assert [e["symbol"] for e in res["writes"]["entries"]] == ["VRAX", "BFRG", "LVWR", "LGHL"]
    assert pdoc(db) is None and db[C.COLL_LIST].updates == []


def test_NEGATIVE_a_lost_compare_and_set_is_write_failed(monkeypatch):
    db = edb()
    tries = []
    monkeypatch.setattr(A, "_cas", lambda *a, **k: tries.append(1) or False)
    res = run(db, world(BASE))
    assert res["reason"] == "write_failed" and len(tries) == _CAS_TRIES and pdoc(db) is None


def test_NEGATIVE_a_list_read_fault_is_list_unreadable():
    db = edb(fail=True)
    assert run(db, world(BASE))["reason"] == "list_unreadable"


# ── 🚫 / ⛔🩳🔒 ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_broker_name_is_not_eligible_and_a_kept_one_leaves_next_step():
    db = edb()
    res = run(db, world(BASE, flagged=["BFRG"]))
    assert "BFRG" not in res["kept"] and pdoc(db)["judged"][BI]["skipped"]["not_eligible"] == ["BFRG"]
    res = run(db, world(BASE, flagged=["BFRG", "LVWR"]), NOW + timedelta(minutes=1))
    assert res["removed"] == ["LVWR"] and res["n"] == 2
    r = pdoc(db)["removed"][-1]
    assert (r["symbol"], r["reason"], r["text"], r["session"]) == ("LVWR", "not_eligible", GT.BROKER_FLAG_TEXT, SI)


def test_NEGATIVE_a_broker_fault_judges_nothing_writes_nothing():
    db, st = edb(), world(BASE, fail=("broker",))
    res = run(db, st)
    assert res["reason"] == "broker_unreadable" and pdoc(db) is None and tfinds(st) == 0


def test_NEGATIVE_an_si_ssr_add_is_left_out_and_the_switch_keeps_it(monkeypatch):
    docs = BASE + [armed("SIAD", si_ssr_add=True)]
    db = edb()
    assert "SIAD" not in run(db, world(docs))["kept"]
    assert pdoc(db)["judged"][BI]["skipped"]["si_ssr"] == ["SIAD"]
    monkeypatch.setattr(C, "EODPOT_SKIP_SI_SSR", False)
    assert "SIAD" in run(edb(), world(docs))["kept"]


# ── the floor (OFF by default; ON = auto.volume_of) [C4] ─────────────────────────────────────────────────────────
def test_floor_OFF_keeps_a_100_share_name_never_reads_volume(monkeypatch):
    calls = []
    real = A.shared_sets
    monkeypatch.setattr(A, "shared_sets", lambda *a, **k: calls.append(1) or real(*a, **k))
    db = edb()
    res = run(db, world([armed("TINY", vol=100)], scans=[scan("TINY", vol=100)]))
    assert res["kept"] == ["TINY"] and calls == [] and pdoc(db)["judged"][BI]["floor"] is None
    assert "volume" not in pdoc(db)["entries"][0] and "volume" not in P.rules_line()


def test_floor_ON_under_unknown_exact_and_the_scan_row_first(monkeypatch):
    monkeypatch.setattr(C, "EODPOT_MIN_VOLUME", C.AUTO_MIN_VOLUME)
    f = C.AUTO_MIN_VOLUME
    calls = []
    real = A.shared_sets
    monkeypatch.setattr(A, "shared_sets", lambda *a, **k: calls.append(1) or real(*a, **k))
    docs = [armed("UNDR"), armed("UNKN"), armed("EXCT"), armed("FLIP", vol=f * 10), armed("TRKR", vol=f)]
    scans = [scan("UNDR", vol=f - 1), scan("EXCT", vol=f), scan("FLIP", vol=f - 1), scan("TRKR")]
    db = edb()
    res = run(db, world(docs, scans=scans))
    assert sorted(res["kept"]) == ["EXCT", "TRKR"] and calls == [1]
    sk = pdoc(db)["judged"][BI]["skipped"]
    assert sk["under_floor"] == ["FLIP", "UNDR"] and sk["volume_unknown"] == ["UNKN"]
    ex = next(e for e in pdoc(db)["entries"] if e["symbol"] == "EXCT")
    tr = next(e for e in pdoc(db)["entries"] if e["symbol"] == "TRKR")
    assert (ex["volume"], ex["volume_source"]) == (f, C.AUTO_VOLUME_SOURCES[0])
    assert (tr["volume"], tr["volume_source"]) == (f, C.AUTO_VOLUME_SOURCES[1])
    assert pdoc(db)["judged"][BI]["floor"] == f
    assert C.EODPOT_RULE_FLOOR.format(floor=int(f)) in P.rules_line() and f"{int(f):,}" in P.rules_line()


# ── his × [C5] ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_C5_x_of_an_entry_removes_it_and_records_the_pair():
    db = edb()
    run(db, world(BASE))
    out = P.dismiss("bfrg", by="o@x", db=db, now=z(et(S, 10, 0)))
    assert out == {"state": A.STATES_DISMISS[0], "symbol": "BFRG"}
    d = pdoc(db)
    assert "BFRG" not in [e["symbol"] for e in d["entries"]] and d["removed"][-1]["reason"] == "dismissed"
    assert d["dismissed"][-1] == {"symbol": "BFRG", "session": SI, "at": EW._u(z(et(S, 10, 0))),
                                  "via": C.EODPOT_VIA}
    assert d["by"] == "o@x"


def test_C5_NEGATIVE_x_of_a_non_entry_still_records_and_the_judge_after_skips_it():
    db = edb()
    out = P.dismiss("LVWR", by="o", db=db, now=z(et(S, 10, 0)))     # BEFORE the judge of S (a mid-session deploy)
    assert out["state"] == A.STATES_DISMISS[1] and len(db[C.COLL_LIST].updates) == 1
    assert [r["symbol"] for r in pdoc(db)["dismissed"]] == ["LVWR"]
    again = P.dismiss("LVWR", by="o", db=db, now=z(et(S, 10, 5)))
    assert again["state"] == A.STATES_DISMISS[1] and len(db[C.COLL_LIST].updates) == 1      # ZERO writes
    res = run(db, world(BASE), z(et(S, 10, 6)))
    assert "LVWR" not in res["kept"] and pdoc(db)["judged"][BI]["skipped"]["dismissed"] == ["LVWR"]


def test_C5_a_x_on_B_blocks_on_S_and_no_longer_on_S_plus_1():
    db = edb()
    P.dismiss("LVWR", by="o", db=db, now=z(et(B, 15, 0)))
    assert "LVWR" not in run(db, world(BASE))["kept"]
    st2 = world([armed("LVWR", d=S)])
    res = run(db, st2, z(et(S2, 4, 1)), session=S2)
    assert res["judged"] == SI and res["kept"] == ["LVWR"]
    assert pdoc(db)["dismissed"] == []                                      # pruned to {S2, S}


def test_C5_NEGATIVE_a_non_ticker_is_absent_with_zero_reads():
    db = edb()
    assert P.dismiss("<script>", by="o", db=db) == {"state": A.STATES_DISMISS[1], "symbol": None}
    assert db[C.COLL_LIST].reads == [] and pdoc(db) is None


def test_C5_NEGATIVE_lost_compare_and_set_is_error(monkeypatch):
    db = edb()
    tries = []
    monkeypatch.setattr(A, "_cas", lambda *a, **k: tries.append(1) or False)
    assert P.dismiss("LVWR", by="o", db=db, now=z(et(S, 10, 0)))["state"] == A.STATES_DISMISS[2]
    assert len(tries) == _CAS_TRIES


def test_C5_NEGATIVE_a_read_fault_is_error():
    assert P.dismiss("LVWR", by="o", db=edb(fail=True), now=NOW)["state"] == A.STATES_DISMISS[2]


# ── session types [C3] ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sess", [S, et(S, 4, 1), SI])
def test_C3_date_datetime_and_iso_answer_the_same(sess):
    db = edb()
    res = P.step(NOW, sess, db=db, stores=world(BASE), dry=True)
    ref = P.step(NOW, S, db=edb(), stores=world(BASE), dry=True)
    assert res == ref and res["judged"] == BI
    run(db, world(BASE))
    cs = CO.colls(db)
    assert P.read(cs, sess) == P.read(cs, S) and P.read(cs, sess)[3] == BI and len(P.read(cs, sess)[1]) == 4
    assert P.entries_of(pdoc(db), sess) == P.entries_of(pdoc(db), S) and P.keep_window(sess) == [S]
    assert P.judge(sess, stores=world(BASE))[0].keys() == P.judge(S, stores=world(BASE))[0].keys()


@pytest.mark.parametrize("junk", [None, "", "x", 5])
def test_C3_NEGATIVE_junk_sessions_answer_empty_never_raise(junk):
    db = edb()
    assert P.step(NOW, junk, db=db, stores=world(BASE))["reason"] == "list_unreadable" and pdoc(db) is None
    assert P.read(CO.colls(db), junk) == ("unreadable", [], None, None)
    assert P.entries_of({"entries": []}, junk) == [] and P.keep_window(junk) == []
    with pytest.raises(EW._Unreadable):
        P.judge(junk, stores=world(BASE))


# ── closed days / keep ───────────────────────────────────────────────────────────────────────────────────────────
def test_closed_days_monday_judges_friday_after_a_holiday_the_last_market_day():
    st = world([armed("FRI", d=date(2026, 11, 27))])
    res = run(edb(), st, z(et(date(2026, 11, 30), 4, 1)), session=date(2026, 11, 30))
    assert res["judged"] == "2026-11-27" and res["kept"] == ["FRI"]
    assert st[V.GG5.key].coll(ST.POTENTIALS).finds[0][0] == {"date": "2026-11-27"}
    st2 = world([armed("WED", d=date(2026, 11, 25))])
    res = run(edb(), st2, z(et(date(2026, 11, 27), 4, 1)), session=date(2026, 11, 27))   # Thanksgiving skipped
    assert res["judged"] == "2026-11-25" and res["kept"] == ["WED"]


def test_saturday_S_still_friday_no_judge_the_entries_still_read():
    db = edb()
    st = world([armed("THU", d=S)])
    run(db, st, z(et(S2, 4, 1)), session=S2)
    n = tfinds(st)
    res = run(db, st, z(et(SAT, 11, 0)), session=S2)
    assert res["judged"] is None and tfinds(st) == n and res["n"] == 1
    assert [e["symbol"] for e in P.read(CO.colls(db), S2)[1]] == ["THU"]


def test_NEGATIVE_it_leaves_after_the_session_aged():
    db = edb()
    run(db, world(BASE))
    res = run(db, world([]), z(et(S2, 4, 1)), session=S2)
    assert sorted(res["removed"]) == ["BFRG", "LGHL", "LVWR", "VRAX"] and res["n"] == 0
    assert {r["reason"] for r in pdoc(db)["removed"]} == {"aged"}
    assert P.read(CO.colls(db), S2)[1] == [] and list(pdoc(db)["judged"]) == [SI]


def test_keep_sessions_is_the_rule(monkeypatch):
    db = edb()
    run(db, world(BASE))
    monkeypatch.setattr(C, "EODPOT_KEEP_SESSIONS", 2)
    assert len(P.read(CO.colls(db), S2)[1]) == 4 and P.keep_window(S2) == [S, S2]


# ── readings ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _readings_docs(d=B, close=(16, 0)):
    ch, cm = close
    late = tdoc("LATE", "intraday_vcp", [sp(d, 16, 30), sp(d, 19, 56, "invalid", None)], d)
    held = tdoc("HELD", "intraday_vcp", [sp(d, ch - 1, 0), sp(d, ch, cm + 10, "invalid", None)], d)
    morn = tdoc("MORN", "intraday_vcp", [sp(d, 10, 0), sp(d, 11, 0, "invalid", None)], d)
    return [late, held, morn]


def test_readings_after_close_and_every():
    docs = {"gajjala": _readings_docs()}
    assert P.candidates(docs, B)[0] == {}
    ac, st = P.candidates(docs, B, reading="after_close")
    assert sorted(ac) == ["HELD", "LATE"] and st["reading"] == "after_close"
    ev, _ = P.candidates(docs, B, reading="every")
    assert sorted(ev) == ["HELD", "LATE", "MORN"]
    m = P._entry_of(ev["MORN"], SI, NOW)
    assert m["live"] is False and m["kind"] is None and m["steps"] == [{"stage": "potential", "at_et": "10:00"}]
    assert P.item(m)["text"] == C.EODPOT_TEXT_GONE.format(glyph=C.EODPOT_GLYPH, md="12-02",
                                                         steps=SG.STAGE_WORDS["potential"] + " 10:00")
    assert P.item(m)["trigger"] is None
    assert P.candidates(docs, B, reading="junk")[0] == {} and P._reading(None) == C.EODPOT_READINGS[0]


def test_after_close_on_a_half_day_reads_13_00():
    hd = date(2026, 11, 27)
    assert P.close_at(hd) == et(hd, 13, 0) and P.close_at(B) == et(B, 16, 0)
    docs = {"gajjala": _readings_docs(hd, close=(13, 0))}
    ac, _ = P.candidates(docs, hd, reading="after_close")
    assert sorted(ac) == ["HELD", "LATE"]
    assert P.was_potential(docs["gajjala"][2], hd) and not P.was_potential(docs["gajjala"][2], hd,
                                                                         since=P.close_at(hd))


def test_one_entry_per_fold_across_setups_and_sources_by_the_pick_key():
    docs = {"gajjala": [building("BRK-B", "horizontal_fade", hh=19, mm=50), armed("BRK.B", "bull_flag", hh=15, mm=0),
                        armed("BRK.B", "intraday_vcp", hh=17, mm=0)],
            "gajjala_1m": [armed("brk.b", "reversal_squeeze", hh=17, mm=0)]}
    c, st = P.candidates(docs, B)
    assert list(c) == ["BRK-B"] and st["n_names"] == 1 and st["n_docs"] == 4
    x = c["BRK-B"]
    assert x["symbol"] == "BRK.B" and x["setup"] == "intraday_vcp" and x["source"] == "gajjala"   # armed, newest, rank
    assert x["setups"] == ["intraday_vcp", "reversal_squeeze", "bull_flag", "horizontal_fade"]


# ── off / look-alikes ────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("how", ["const", "env"])
def test_NEGATIVE_kill_switch_off_reads_nothing(monkeypatch, how):
    if how == "const":
        monkeypatch.setattr(C, "EODPOT_ON", False)
    else:
        monkeypatch.setenv(C.ENV_ENABLED, "0")
    db, st = edb(), world(BASE)
    assert run(db, st) == {"n": 0, "judged": None, "kept": [], "removed": [], "reason": "off", "changed": False}
    assert db[C.COLL_LIST].reads == [] and tfinds(st) == 0
    assert P.read(CO.colls(db), S) == ("off", [], None, None) and P.board_block("off", [], None, None) is None


def test_rule14_a_look_alike_doc_is_empty_and_an_entry_without_bool_live_is_dropped():
    class AnyId(FakeColl):
        def find_one(self, q=None, projection=None):
            return {"_id": C.AUTO_DOC_ID, "entries": [{"symbol": "X", "session": SI, "live": True}]}
    assert P.read_doc({"list": AnyId()}) == {}
    assert P.read({"list": AnyId()}, S)[:2] == ("ok", [])
    doc = {"entries": [{"symbol": "A", "session": SI, "live": True}, {"symbol": "B", "session": SI},
                       {"symbol": "C", "session": SI, "live": "yes"}, {"symbol": "", "session": SI, "live": True}]}
    assert [e["symbol"] for e in P.entries_of(doc, S)] == ["A"]
    assert P.read_doc({}) is None


# ── shapes ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_item_tag_and_board_shapes():
    db = edb()
    run(db, world(BASE, flagged=["DEAD", "OMH"]))
    state, es, judged, b = P.read(CO.colls(db), S)
    it = P.item(es[0])
    assert set(it) == {"symbol", "setup", "emoji", "label", "kind", "live", "trigger", "stop", "at_et", "text", "url"}
    assert (it["emoji"], it["label"]) == ("🎾", "Reversal Squeeze")
    tag = P.tag_block(es[0])
    assert tag == {"text": "🌙 12-02", "title": it["text"], "live": True}
    blk = P.board_block(state, es, judged, b)
    assert set(blk) == {"state", "base", "lead", "title", "n", "items", "skipped_text"}
    assert (blk["state"], blk["base"], blk["lead"], blk["n"]) == ("ok", BI, C.EODPOT_GLYPH, 4)
    assert blk["title"] == C.SECTION_TEXT.format(title=C.EODPOT_TITLE, n=4) and blk["skipped_text"] is None
    assert [i["symbol"] for i in blk["items"]] == ["VRAX", "BFRG", "LVWR", "LGHL"]
    assert P.item({"symbol": None}) is None and P.tag_block({}) is None


def test_judged_with_zero_entries_serves_items_empty_and_the_left_out_line():
    db = edb()
    P.dismiss("LGHL", by="o", db=db, now=z(et(S, 4, 0, 30)))
    run(db, world([armed("BFRG"), building("LGHL"), armed("SIAD", si_ssr_add=True)], flagged=["BFRG"]))
    blk = P.board_block(*P.read(CO.colls(db), S))
    assert blk["items"] == [] and blk["n"] == 0
    assert blk["skipped_text"] == C.EODPOT_SKIPPED_TEXT.format(md="12-02", parts=" · ".join([
        C.EODPOT_SKIPPED_PART["dismissed"].format(names="LGHL"),
        C.EODPOT_SKIPPED_PART["not_eligible"].format(names="BFRG", icon=GT.BROKER_FLAG_ICON),
        C.EODPOT_SKIPPED_PART["si_ssr"].format(names="SIAD")]))


def test_NEGATIVE_not_judged_and_no_entry_is_None_and_a_fault_is_the_unreadable_block():
    assert P.board_block("ok", [], None, BI) is None
    assert P.board_block("unreadable", [], None, None) == {"state": "unreadable", "text": C.EODPOT_UNREADABLE_TEXT}
    assert P.read(CO.colls(edb(fail=True)), S) == ("unreadable", [], None, None)


# ── words / source negatives ─────────────────────────────────────────────────────────────────────────────────────
def test_rules_line_reads_the_constants_and_drops_the_seats_clause(monkeypatch):
    line = P.rules_line()
    assert line.startswith(C.EODPOT_GLYPH) and C.EODPOT_RULE_SEATS in line and C.EODPOT_RULE_SI in line
    assert C.EODPOT_READING_WORDS["live_at_cut"] in line and GT.BROKER_FLAG_ICON in line
    monkeypatch.setattr(C, "EOD_ON", False)
    assert C.EODPOT_RULE_SEATS not in P.rules_line()
    monkeypatch.setattr(C, "EOD_ON", True)
    monkeypatch.setattr(C, "EOD_KINDS_ON", ("demand", "top"))
    assert C.EODPOT_RULE_SEATS not in P.rules_line()
    monkeypatch.setattr(C, "EODPOT_SKIP_SI_SSR", False)
    assert C.EODPOT_RULE_SI not in P.rules_line()


def test_NEGATIVE_no_b_word_no_push_no_seat_functions():
    src = MOD.read_text()
    block = CONST.read_text().split("# ── 🌙 EOD potentials", 1)[1]
    for text in (src, block):
        assert "bounce" not in text.lower()
    assert "current_symbols" not in src and "row_block" not in src and "send(" not in src
    tree = ast.parse(src)
    mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
    for bad in ("push", "notify", "alerts", "twilio", "pushover", "cross_alerts", "requests", "httpx"):
        assert not any(bad in m for m in mods) and bad not in names, bad
    assert not hasattr(P, "current_symbols") and not hasattr(P, "row_block")


def test_every_served_string_comes_from_a_constant():
    db = edb()
    run(db, world(BASE))
    state, es, judged, b = P.read(CO.colls(db), S)
    blk = P.board_block(state, es, judged, b)
    heads = [t.split("{", 1)[0] for t in (C.EODPOT_TEXT_LEVELS, C.EODPOT_TEXT_STATE, C.EODPOT_TEXT_GONE)]
    for it in blk["items"]:
        assert any(it["text"].startswith(h) for h in heads)
        assert it["text"].startswith(C.EODPOT_GLYPH + " 12-02")
