"""🔔 The setup watch — the route and its view (spec W3, 2026-12-30). The shared frontend fixture is rebuilt field by field
from stored docs; then one row per name through every way a waiting row can end. NEGATIVES throughout."""
from __future__ import annotations

import copy
import json
from datetime import timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps import api as API
from chart_maps.gajjala import store as GS
from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as DT
from chart_maps.setup_watch import classify as CL
from chart_maps.setup_watch import compose as CO
from chart_maps.setup_watch import constants as WC
from chart_maps.setup_watch import store as SWS
from chart_maps.setup_watch import view as V
from tests.setup_watch_replay import mk_luk
from tests.test_gajjala_store import FakeColl, fake_store
from tests.test_setup_watch_compose_2026_12_30 import (DAY, FIXTURE, _plan, aaa, bbb, ccc, clock, ddd, eee, fff, ggb, iii,
                                                       luk_pot)

SESSION = clock("09:46:00").date()
PASS, GG_PASS, NOW = clock("09:46:09"), clock("09:46:02"), clock("09:46:40")


@pytest.fixture(autouse=True)
def _shadow(monkeypatch):
    monkeypatch.setattr(WC, "LUK_ORH_NOTIFY_MODE", "shadow")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


def stored(ev: dict, *, on_gajjala=False, now=None) -> dict:
    """The doc as run.py claims it."""
    from datetime import datetime
    at = datetime.fromisoformat(ev["pass_at"])
    ev = dict(ev, why_not=CL.why_not(ev, now=now or at, wall=at, session=SESSION, elapsed_sec=12.0,
                                     on_gajjala=on_gajjala, sent=[]), push=None, at=CL.utc(at))
    ev["draft"] = CO.compose(ev)
    return ev


def run_doc(**over) -> dict:
    def feed(at, **kw):
        return dict({"last_at": CL.utc(at), "baseline_at": CL.utc(clock("04:01:09")), "baseline_why": "first_run",
                     "seen": []}, **kw)
    return dict({"_id": f"run|{DAY}", "rec": "run", "schema": 1, "date": DAY, "at": CL.utc(PASS), "mode": "shadow",
                 "boot": "box:1", "bars_through_et": "09:45", "problems": [], "wall_ms": 140,
                 "counts": {"not_aplus": {"chase": 4, "stop_too_wide": 3, "not_judged": 0, "no_first_candle": 5}},
                 "feeds": {"luk_setups": feed(PASS), "gg_list": feed(GG_PASS), "gg_potentials": feed(GG_PASS),
                           "luk_list": feed(PASS, unscreened=[f"U{i}" for i in range(268)])}}, **over)


def read(setup, state, plan, **over) -> dict:
    return dict({"setup": setup, "state": state, "listed_why": None, "reason": ""}, **dict(plan, **over))


def luk_store(reads: dict, *, at=PASS, t5="09:45") -> object:
    st = mk_luk()
    for sym, setups in reads.items():
        st.upsert_read(SESSION, sym, {"setups": {r["setup"]: r for r in setups}, "facts": {},
                                      "as_of_bar_t5": f"{DAY} {t5}"}, now=at)
    return st


ORH = WC.ORH_SETUP
P_AAA, P_BBB = _plan(41.2, 40.6, 1.4563, 0.6), CL.plan_from(18.40, 18.02)
P_CCC, P_DDD = _plan(12.10, 11.90, 1.6529, 0.2), CL.plan_from(9.85, 9.60)


def gg_store(kind="building", at=GG_PASS, state="forming", trigger=3.40, stop=3.28):
    gg = fake_store()
    gg.coll(GS.POTENTIALS).docs["x"] = {"_id": "x", "date": DAY, "symbol": "GGB", "setup": "kiss_fly", "last": {
        "at": at, "state": state, "kind": kind, "trigger": trigger, "stop": stop, "bar_t": f"{DAY} 09:45", "reason": None}}
    return gg


def fixture_world():
    pre = [dict(eee(), _id=f"MEM:{DAY}|P{i}|list|new", symbol=f"P{i}", phase="pre") for i in range(41)]
    docs = [stored(e) for e in (aaa(), bbb(), ggb(), ccc(), ddd(), eee())] + [stored(fff(), on_gajjala=True)] + pre
    st = luk_store({"AAA": [read(ORH, "triggered", P_AAA)], "BBB": [read(ORH, "forming", P_BBB)],
                    "CCC": [read(ORH, "triggered", P_CCC)],
                    "DDD": [read(ORH, "listed", CL.plan_from(9.85, 9.50), listed_why=DT.chase_why())]})
    return FakeColl(docs + [run_doc()]), st, gg_store()


def build(coll, st=None, gg=None, *, now=NOW, **kw) -> dict:
    return V.build(now, coll=coll, st=st or mk_luk(), gg=gg or fake_store(), **kw)


def group(p, key) -> dict:
    return next(g for g in p["groups"] if g["key"] == key)


def only_row(p, sym) -> tuple:
    hits = [(g["key"], r) for g in p["groups"] for r in g["rows"] if r["symbol"] == sym]
    assert len(hits) == 1, [k for k, _r in hits]
    return hits[0]


# ── the frozen payload ───────────────────────────────────────────────────────────────────────────────────────────
def test_the_shared_fixture_is_rebuilt_field_by_field():
    coll, st, gg = fixture_world()
    p = json.loads(json.dumps(build(coll, st, gg)))
    assert set(p) == set(FIXTURE)
    for k in FIXTURE:
        if k != "groups":
            assert p[k] == FIXTURE[k], k
    assert [g["key"] for g in p["groups"]] == [g["key"] for g in FIXTURE["groups"]]
    for got, want in zip(p["groups"], FIXTURE["groups"]):
        assert {k: v for k, v in got.items() if k != "rows"} == {k: v for k, v in want.items() if k != "rows"}
        for r, w in zip(got["rows"], want["rows"]):
            assert set(r) == set(w)
            for k in w:
                assert r[k] == w[k], (w["symbol"], k)
    assert p == FIXTURE


def test_naive_mongo_clocks_read_the_same():
    coll, st, gg = fixture_world()

    def naive(x):
        if isinstance(x, dict):
            return {k: naive(v) for k, v in x.items()}
        if hasattr(x, "tzinfo"):
            x = x.astimezone(timezone.utc).replace(tzinfo=None)
            return x.replace(microsecond=x.microsecond // 1000 * 1000)
        return x
    for c in (coll, st.coll(GS.READS), gg.coll(GS.POTENTIALS)):
        c.docs = {k: naive(d) for k, d in c.docs.items()}
    assert json.loads(json.dumps(build(coll, st, gg))) == FIXTURE


def test_the_two_past_groups_are_closed_and_the_live_ones_never_are():
    coll, st, gg = fixture_world()
    assert {g["key"]: g["closed"] for g in build(coll, st, gg)["groups"]} == {
        "aplus": False, "forming": False, "potential": False, "earlier": True, "ended": True, "new": False}
    assert group(build(coll, st, gg), "earlier")["n"] == 1            # closed, still counted in its head
    assert [ln for ln in V.fold() if ln.endswith("so this group is hindsight.")] == [V.fold()[2]]


# ── C2: one row per name, whatever happened next ─────────────────────────────────────────────────────────────────
def one(ev_list, reads, **kw):
    p = build(FakeColl([stored(e) for e in ev_list] + [run_doc(**kw.pop("run", {}))]), luk_store(reads, **kw))
    return p, only_row(p, ev_list[0]["symbol"])


def test_forming_then_not_aplus():
    p, (key, r) = one([bbb()], {"BBB": [read(ORH, "listed", P_BBB, listed_why=DT.chase_why())]})
    assert key == "ended" and r["state_label"] == "was forming"
    assert r["end_text"] == f"broke, not A+: {DT.chase_why()}" and r["now_text"] is None
    assert p["summary_text"] == V.NOTHING_STANDING


def test_forming_then_no_setup():
    _p, (key, r) = one([bbb()], {"BBB": [read(ORH, "none", {}, reason="read failed: X")]})
    assert key == "ended" and r["end_text"] == "no longer set up: read failed: X" and r["now"] is None


def test_forming_then_left_the_list():
    _p, (key, r) = one([bbb()], {"BBB": [read(ORH, "forming", P_BBB)]}, at=clock("09:41:09"))
    assert key == "ended" and r["end_text"] == "not read since 09:41"
    _p, (key, r) = one([bbb()], {})
    assert key == "ended" and r["end_text"] == "not read since 09:41"   # no read doc: the event's own pass


def test_forming_then_expired_is_one_row():
    b, i = bbb(), dict(iii(), symbol="BBB", _id=f"ORH:{DAY}|BBB|{ORH}|expired")
    late = {"run": {"at": CL.utc(clock("10:31:09")), "feeds": {"luk_setups": {"last_at": CL.utc(clock("10:31:09"))}}}}
    _p, (key, r) = one([b, i], {"BBB": [read(ORH, "forming", P_BBB)]}, at=clock("10:31:09"), t5="10:30", **late)
    assert key == "ended" and r["state"] == "expired" and r["state_label"] == "window over"
    assert r["end_text"] == "his first 60 minutes ended without a break"


def test_a_window_that_ended_without_an_expired_event_is_not_still_forming():
    late = {"run": {"at": CL.utc(clock("10:31:09")), "feeds": {"luk_setups": {"last_at": CL.utc(clock("10:31:09"))}}}}
    p, (key, r) = one([bbb()], {"BBB": [read(ORH, "forming", P_BBB)]}, at=clock("10:31:09"), t5="10:30", **late)
    assert key == "ended" and r["end_text"].startswith("his first 60 minutes ended") and "forming" not in p["summary_text"]


def test_forming_then_confirmed_is_one_row_under_aplus():
    conf = dict(aaa(), symbol="BBB", _id=f"ORH:{DAY}|BBB|{ORH}|confirmed_aplus")
    p, (key, r) = one([bbb(), conf], {"BBB": [read(ORH, "aplus", P_AAA)]})
    assert key == "aplus" and r["state_label"] == "A+" and p["summary_text"] == "1 A+ above its stop"


def test_a_confirmed_row_that_traded_its_stop_or_was_not_read_leaves_the_summary():
    p, (key, r) = one([aaa()], {"AAA": [read(ORH, "stopped", P_AAA)]})
    assert key == "aplus" and r["now_text"] == "09:46: traded its stop" and p["summary_text"] == V.NOTHING_STANDING
    p, (_k, r) = one([aaa()], {"AAA": [read(ORH, "triggered", P_AAA)]}, at=clock("09:41:09"))
    assert r["now_text"] == "not read since 09:41" and p["summary_text"] == V.NOTHING_STANDING


def test_a_pullback_whose_trigger_moved_shows_both_sets_of_numbers():
    late = {"at": CL.utc(clock("10:11:09")), "feeds": {"luk_setups": {"last_at": CL.utc(clock("10:11:09"))}}}
    moved = read("pullback_reversal", "forming", _plan(19.8, 19.5, 1.51, 0.3))
    p, (key, r) = one([luk_pot()], {"LPB": [moved]}, at=clock("10:11:09"), t5="10:10", run=late)
    assert key == "potential" and r["then"]["trigger"] == "20.00" and r["then"]["at_et"] == "10:06"
    assert r["now"] == {"at_et": "10:11", "trigger": "19.80", "stop": "19.50 (−1.5%)", "r": "$0.30"}
    assert r["now_text"] == "10:11: still forming" and p["summary_text"] == "1 other setup forming"
    p, (key, r) = one([luk_pot()], {"LPB": [dict(moved, state="aplus")]}, at=clock("10:11:09"), t5="10:10", run=late)
    assert key == "ended" and r["end_text"] == "the engine now calls it A+: see its card"
    _p, (_k, r) = one([luk_pot()], {"LPB": [dict(moved, state="stopped")]}, at=clock("10:11:09"), t5="10:10", run=late)
    assert r["end_text"] == "broke as A+, then traded its stop"


def test_a_gajjala_potential_that_ended_uses_its_own_words():
    coll = FakeColl([stored(ggb()), run_doc()])
    p = build(coll, gg=gg_store(kind=None, state="invalid"))
    key, r = only_row(p, "GGB")
    assert key == "ended" and r["end_text"] == "invalid — the structure died" and r["state_label"] == "was building"
    key, r = only_row(build(coll, gg=gg_store(at=clock("09:41:02"))), "GGB")
    assert key == "ended" and r["end_text"] == "not read since 09:41"
    both = FakeColl([stored(ggb()), stored(ggb(kind="armed")), run_doc()])
    key, r = only_row(build(both, gg=gg_store(kind="armed")), "GGB")
    assert key == "potential" and r["state"] == "armed" and r["now_text"] == "09:46: trigger armed"


def test_a_luk_read_newer_than_the_last_run_is_current():
    """His own scan at 09:49, before the next recorded pass: the name is still forming, on the newer read's clock."""
    p, (key, r) = one([bbb()], {"BBB": [read(ORH, "forming", P_BBB)]}, at=clock("09:49:30"))
    assert key == "forming" and r["now_text"] == "09:49: still forming" and r["end_text"] is None
    assert p["summary_text"] == "1 opening range forming"
    _p, (key, r) = one([bbb()], {"BBB": [read(ORH, "listed", P_BBB, listed_why=DT.chase_why())]}, at=clock("09:49:30"))
    assert key == "ended" and r["end_text"] == f"broke, not A+: {DT.chase_why()}"      # NEGATIVE: newer is not "still"


def test_a_gajjala_read_newer_than_the_last_run_is_current():
    """After 16:05 no Luk pass records, while Gajjala's pass keeps reading until 20:01."""
    coll = FakeColl([stored(ggb()), run_doc()])
    key, r = only_row(build(coll, gg=gg_store(at=clock("20:01:02")), now=clock("20:06:00")), "GGB")
    assert key == "potential" and r["now_text"] == "20:01: building" and r["end_text"] is None
    key, r = only_row(build(coll, gg=gg_store(kind=None, state="invalid", at=clock("20:01:02")), now=clock("20:06:00")), "GGB")
    assert key == "ended" and r["end_text"] == "invalid — the structure died"          # NEGATIVE: the newer read ended it


def test_NEGATIVE_a_missing_clock_or_an_older_read_is_not_current():
    assert V._is_current(PASS, PASS) and not V._is_current(PASS - timedelta(milliseconds=1), PASS)
    assert not V._is_current(None, PASS) and not V._is_current(PASS, None) and not V._is_current("x", PASS)


def test_what_a_send_did_is_said():
    base = stored(aaa())
    for state, words in V.PUSH_TEXT.items():
        coll = FakeColl([dict(base, why_not=[], push={"state": state, "at": "x"}), run_doc()])
        assert only_row(build(coll), "AAA")[1]["send_text"] == words
    coll = FakeColl([dict(base, why_not=[], push={"state": "held", "reason": "held: too old at send (139 s)"}), run_doc()])
    assert only_row(build(coll), "AAA")[1]["send_text"] == "Not sent: held: too old at send (139 s)"
    rang = ggb(own={"push_state": "pushed", "at_et": "09:46", "held": "building", "first_seen_et": "09:36"})
    r = only_row(build(FakeColl([stored(rang), run_doc()])), "GGB")[1]
    assert r["send_text"] == "Gajjala's own alerts cover this one (rang 09:46)"


# ── sizes and counts ─────────────────────────────────────────────────────────────────────────────────────────────
class Cursor:
    def __init__(self, docs, spy):
        self.docs, self.spy = docs, spy

    def sort(self, spec):
        for k, way in reversed(spec):
            self.docs.sort(key=lambda d: str(d.get(k)), reverse=way < 0)
        return self

    def limit(self, n):
        self.docs = self.docs[:n]
        return self

    def __iter__(self):
        self.spy.append(len(self.docs))
        return iter(self.docs)


class MongoLike(FakeColl):
    """find() → a lazy cursor that logs how many docs were loaded; count_documents(); every write refuses."""

    def __init__(self, docs):
        super().__init__(docs)
        self.loaded = []

    def find(self, q=None, projection=None):
        return Cursor(super().find(q, projection), self.loaded)

    def count_documents(self, q):
        return len(super().find(q))

    def _no(self, *_a, **_k):
        raise AssertionError("the route wrote")
    update_one = replace_one = find_one_and_update = create_index = _no


def _many(n=600):
    return [dict(stored(eee()), _id=f"MEM:{DAY}|N{i:03d}|list|new", symbol=f"N{i:03d}",
                 seen_at=(clock("09:36:00") + timedelta(seconds=i)).isoformat()) for i in range(n)]


def test_the_count_comes_from_the_count_query_and_only_the_shown_rows_are_loaded():
    coll = MongoLike(_many() + [run_doc()])
    p = build(coll)
    g = group(p, "new")
    assert g["n"] == 600 and len(g["rows"]) == WC.ROWS_SHOWN and g["more_n"] == 600 - WC.ROWS_SHOWN
    assert g["rows"][0]["symbol"] == "N599" and max(coll.loaded) == WC.ROWS_SHOWN
    assert p["summary_text"] == "600 new names since 9:30"
    assert len(group(build(coll, full=True), "new")["rows"]) == 600


def test_the_route_only_reads():
    coll, st, gg = fixture_world()
    strict = MongoLike(list(coll.docs.values()))
    before = (copy.deepcopy(st.coll(GS.READS).docs), st.coll(GS.READS).writes)
    assert json.loads(json.dumps(build(strict, st, gg))) == FIXTURE
    assert (st.coll(GS.READS).docs, st.coll(GS.READS).writes) == before


# ── the recorder never ran, the store is down ────────────────────────────────────────────────────────────────────
def test_the_recorder_never_ran_but_the_pass_did():
    st = mk_luk()
    st.record_pass(SESSION, PASS, {"status": "ok"})
    p = build(FakeColl(), st)
    assert p["state"] == "ok" and p["run"] is None and p["summary_text"] is None and p["fault_text"] is None
    assert [(g["key"], g["n"], g["rows"]) for g in p["groups"]] == [(k, 0, []) for k, *_x in V.GROUPS]
    assert p["empty_text"] == ("No record yet: the 5-minute pass is not running this version. It needs its own rebuild.")
    assert set(p) == set(FIXTURE)


def test_no_pass_yet_today_and_nothing_recorded_yet():
    assert build(FakeColl())["empty_text"] == "Starts with today's first pass."
    st = mk_luk()
    st.record_pass(SESSION - timedelta(days=1), PASS - timedelta(days=1), {"status": "ok"})
    assert build(FakeColl(), st)["empty_text"] == "Starts with today's first pass."      # NEGATIVE: yesterday's pass
    p = build(FakeColl([run_doc()]))
    assert p["empty_text"] == "Nothing recorded yet today." and p["run"]["at_et"] == "09:46"


def test_NEGATIVE_a_store_fault_is_never_an_empty_board(monkeypatch):
    p = build(FakeColl(fail=True))
    assert p["state"] == "unavailable" and p["groups"] == [] and p["fault_text"] == V.FAULT_TEXT
    assert p["empty_text"] is None and set(p) == set(FIXTURE)
    monkeypatch.setattr(SWS, "handle", lambda: None)
    assert V.build(NOW, st=mk_luk(), gg=fake_store())["state"] == "unavailable"


def test_a_failed_enrichment_keeps_the_rows():
    coll, st, gg = fixture_world()
    gg.coll(GS.POTENTIALS).fail = True
    key, r = only_row(build(coll, st, gg), "GGB")
    assert key == "ended" and r["end_text"] is None and r["now_text"] is None and r["then"]["trigger"] == "3.40"
    st.coll(GS.READS).fail = True
    p = build(coll, st, gg)
    assert only_row(p, "AAA")[0] == "aplus" and only_row(p, "AAA")[1]["now_text"] is None
    assert p["state"] == "ok" and p["summary_text"] == "2 new names since 9:30"           # nothing unread is counted

    class NoCount(FakeColl):
        def count_documents(self, q):
            raise RuntimeError("down")
    p = build(NoCount(list(coll.docs.values())), st, gg)
    assert p["pre_new_n"] is None and p["pre_new_text"] is None and group(p, "new")["n"] == 2


def test_a_run_of_another_mode_or_with_a_problem_says_so():
    p = build(FakeColl([run_doc(mode="notify", problems=["Luk's lists not read"])]))
    assert p["run"]["problem_text"] == ("the pass ran in notify mode, this page is set to shadow · Luk's lists not read")
    old = build(FakeColl([run_doc()]), now=PASS + timedelta(hours=1))
    assert old["run"]["stale"] is True


def test_the_limit_and_the_fold_come_from_the_constants(monkeypatch):
    monkeypatch.setattr(WC, "FRESH_LIMIT_SEC", 120)
    monkeypatch.setattr(WC, "LUK_ORH_NOTIFY_MODE", "notify")
    p = build(FakeColl())
    assert p["limit_text"] == "Age limit for a send: 120 s" and p["mode"] == "notify" and "Nothing is sent" not in p["mode_text"]
    monkeypatch.setattr(LC, "LUK_NO_CHASE_PCT", 4.0)
    monkeypatch.setattr(WC, "REQUIRE_DAILY", False)
    monkeypatch.setattr(WC, "HOLD_GAJJALA_FIRST_15", False)
    f = V.fold()
    assert "within 4%" in f[5] and "daily bars" not in f[5] and "both boards" not in f[7] and len(f) == 9


# ── the route ────────────────────────────────────────────────────────────────────────────────────────────────────
PATH = "/chart-maps/setup-watch"
OWNER, OTHER = {"X-User-Email": "owner@example.com"}, {"X-User-Email": "other@example.com"}


@pytest.fixture
def client(monkeypatch):
    from ollama_chat import api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == "owner@example.com")
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


@pytest.fixture
def no_store(monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("a store was asked")
    for obj, name in ((SWS, "handle"), (GS, "_coll"), (GS, "default"), (V.LST, "default"), (V, "build")):
        monkeypatch.setattr(obj, name, boom)
    return monkeypatch


def test_the_route_in_off_mode_is_exactly_the_off_body_with_no_store_call(client, no_store):
    no_store.setattr(WC, "LUK_ORH_NOTIFY_MODE", "off")
    r = client.get(PATH, headers=OWNER)
    assert r.status_code == 200 and r.json() == {"state": "off", "title": "Luk alerts (draft)"}


@pytest.mark.parametrize("mode", ["off", "shadow", "notify"])
def test_NEGATIVE_anyone_else_gets_hidden_before_any_store(client, no_store, mode):
    no_store.setattr(WC, "LUK_ORH_NOTIFY_MODE", mode)
    for headers in (OTHER, {}):
        r = client.get(PATH, headers=headers)
        assert r.status_code == 200 and r.json() == {"state": "hidden"}


def test_build_itself_says_off_before_any_store(monkeypatch):
    monkeypatch.setattr(WC, "LUK_ORH_NOTIFY_MODE", "off")
    monkeypatch.setattr(SWS, "handle", lambda: (_ for _ in ()).throw(AssertionError("asked")))
    assert V.build(NOW) == {"state": "off", "title": "Luk alerts (draft)"}


def test_the_route_serves_the_never_ran_payload_and_never_a_500(client, monkeypatch):
    monkeypatch.setattr(SWS, "handle", lambda: FakeColl())
    monkeypatch.setattr(V.LST, "default", mk_luk)
    monkeypatch.setattr(GS, "default", fake_store)
    r = client.get(PATH, headers=OWNER)
    assert r.status_code == 200 and r.json()["state"] == "ok" and len(r.json()["groups"]) == 6 and r.json()["empty_text"]
    monkeypatch.setattr(SWS, "handle", lambda: None)
    assert client.get(PATH, headers=OWNER).json()["state"] == "unavailable"

    def boom(**_k):
        raise ValueError("x")
    monkeypatch.setattr(V, "build", boom)
    r = client.get(PATH + "?full=1", headers=OWNER)
    assert r.status_code == 200 and r.json()["state"] == "unavailable"


def test_the_route_is_one_get_right_after_the_entry_tape():
    hits = [(r.path, sorted(r.methods)) for r in API.router.routes if getattr(r, "path", "").startswith(PATH)]
    assert hits == [(PATH, ["GET"])]
    paths = [getattr(r, "path", "") for r in API.router.routes]
    assert paths[paths.index(PATH) - 1] == "/chart-maps/luk/entry-tape"
