"""🆕 New potentials strip on the 👀 Watch (2026-11-30, SPEC loudmac REV 2 §3.4 / §4 WP-2).

Ajay 2026-11-30, verbatim: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi
for example.. I need special attention on such stocks... But the timing is very short for such stocks" · "I think you are
already adding a new tag for new potential in watch right ?" · "I might be missing them focused on my list already".

Pins: VESI 11-27 replayed (armed → 🎯 broke 16:56 → still at 17:11 → gone at 17:12); one engine per word — "rang" ==
alerts.potential_rang_at, "broke" == pot_all._broke_at (stages.steps), "A+ rang" = ONE tab._entry_times read.
NEGATIVES: BAK 11-24 (partial → stopped, no A+) is never a break; a triggered-only path with no rang A+ is not listed; an
A+ step before the ring is not a break; AAOI / PLAG (a refused A+) never shows 🎯; an A+ entry before the ring is not
"rang"; horizontal_fade / reversal_squeeze never listed; not rang / died / graveyard / 🚫 not listed; a ✓ of another
session is ignored; a ✓ on the broke chip keeps it hidden; the same-minute race (✓ 16:56:50 on a chip still live, A+
broke 16:56) never hides the 🎯 (review fix 11-30); a malformed ✓ body is a 422 with nothing written; a doc with no url
gets potential.deep_link; a non-owner ✓ is a 404 with nothing written; the `only` poll and
another session serve no block; a tracker fault is "unreadable", never empty; NaN → null.
"""
from __future__ import annotations

import copy
import json
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import pot_all as PA
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import store as GST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala_watch import api as API
from chart_maps.gajjala_watch import auto as AUTO
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import newpot as NP
from chart_maps.gajjala_watch import payload as PL
from scripts import gajjala_watch_newpot_probe_2026_11_30 as PR
from tests.test_gajjala_store import FakeColl, fake_store

ET = ZoneInfo("America/New_York")
ISO = "2026-11-27"
VESI_E = {(ISO, "VESI", "intraday_vcp"): "16:55"}
OWNER = "owner@example.com"
OTHER = "doug@example.com"


def t(hh, mm, iso=ISO):
    y, m, d = map(int, iso.split("-"))
    return datetime(y, m, d, hh, mm, tzinfo=ET)


def pe(at_et, state, kind=None):
    return {"at_et": at_et, "state": state, "kind": kind}


def tdoc(sym, setup, rang, path, *, iso=ISO, push_state="pushed", trigger=2.0, stop=1.8, last=None, **over):
    h, m = map(int, rang.split(":"))
    at = t(h, m, iso).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    d = {"_id": f"{iso}|{sym}|{setup}", "symbol": sym, "setup": setup, "date": iso, "state_path": list(path),
         "last": last if last is not None else {"state": path[-1]["state"] if path else None, "trigger": trigger,
                                                "stop": stop},
         "url": f"/chart-maps?tab=gajjala&sub={setup}&focus={sym}"}
    if push_state is not None:
        d["push"] = {"state": push_state, "at": at, "at_et": rang, "kind_at_push": "armed", "trigger": trigger,
                     "stop": stop}
    d.update(over)
    return d


VESI_PATH = [pe("16:46", "forming", "building"), pe("16:51", "forming", "armed"), pe("16:56", "aplus"),
             pe("17:01", "triggered")]


def vesi(upto="17:01", **over):
    """The live 11-27 doc (spec §1.5) as the pass knew it at `upto`."""
    path = [e for e in VESI_PATH if e["at_et"] <= upto]
    return tdoc("VESI", "intraday_vcp", "16:51", path, trigger=1.4, stop=1.28, **over)


def one(doc, now, entries=None):
    return NP.item(doc, now, entries=entries)


def test_the_three_setups_are_his_pick_and_real_setups():
    assert set(GC.ATTENTION_SETUPS) <= set(GC.SETUPS)
    assert {s for s in GC.SETUPS if s not in GC.ATTENTION_SETUPS} == {"horizontal_fade", "reversal_squeeze"}


# ── VESI 11-27 replayed ──────────────────────────────────────────────────────────────────────────────────────────
def test_vesi_armed_then_broke_then_linger_boundary():
    it = one(vesi("16:52"), t(16, 52), {})                      # the A+ had not rung yet at 16:52
    assert it["state"] == "armed" and it["rang_et"] == "16:51" and it["broke_et"] is None
    assert it["text"] == "🧠 16:51 · trigger 1.40 · stop 1.28 · trigger armed"
    assert it["text"] == C.NEWPOT_TEXT_LIVE.format(rang="16:51", trigger="1.40", stop="1.28",
                                                   state=PT.KIND_LABEL["armed"])
    assert (it["emoji"], it["label"], it["setup"]) == ("🌀", "Intraday VCP", "intraday_vcp")
    it = one(vesi("16:57"), t(16, 57), VESI_E)
    assert it["state"] == "aplus" and it["broke_et"] == "16:56" and it["aplus_rang"] is True
    assert it["text"] == "🎯 broke 16:56 · trigger 1.40 · stop 1.28"
    assert one(vesi(), t(17, 11), VESI_E)["broke_et"] == "16:56"            # 15 min exactly — still listed
    assert one(vesi(), t(17, 12), VESI_E) is None                           # NEG: past the linger
    assert set(it) == {"symbol", "setup", "emoji", "label", "state", "aplus_rang", "trigger", "stop", "rang_et",
                       "broke_et", "text", "url"}


def test_newest_ring_first_then_symbol():
    a = tdoc("AAA", "bull_flag", "10:00", [pe("10:00", "forming", "armed")])
    b = tdoc("BBB", "kiss_fly", "10:05", [pe("10:05", "forming", "building")])
    c = tdoc("CCC", "bull_flag", "10:05", [pe("10:05", "forming", "armed")])
    got = NP.items([a, b, c], now=t(10, 10), seen={}, blocked=frozenset(), entries={})
    assert [i["symbol"] for i in got] == ["BBB", "CCC", "AAA"]


def test_one_chip_per_fold_the_newest_ring():
    a = tdoc("AAA", "bull_flag", "10:00", [pe("10:00", "forming", "armed")])
    b = tdoc("AAA", "kiss_fly", "10:20", [pe("10:20", "forming", "building")])
    got = NP.items([a, b], now=t(10, 30), seen={}, blocked=frozenset(), entries={})
    assert [(i["symbol"], i["setup"]) for i in got] == [("AAA", "kiss_fly")]


# ── the broke rule [fixed: C2] ───────────────────────────────────────────────────────────────────────────────────
BAK = tdoc("BAK", "kiss_fly", "09:46", [pe("09:46", "forming", "armed"), pe("09:56", "partial"),
                                       pe("13:11", "stopped")], iso="2026-11-24")
TRIG_ONLY = tdoc("TRG", "bull_flag", "10:30", [pe("10:30", "forming", "armed"), pe("10:46", "triggered")])
PRE_RING = tdoc("PRE", "bull_flag", "11:00", [pe("09:46", "aplus"), pe("10:30", "triggered"),
                                              pe("11:00", "forming", "armed")])
AAOI = tdoc("AAOI", "bull_flag", "07:56", [pe("07:56", "forming", "armed"), pe("08:01", "aplus")])


def test_NEGATIVE_bak_partial_then_stopped_is_never_a_break():
    e = {("2026-11-24", "OTHER", "kiss_fly"): "10:00"}
    assert NP.broke_at(BAK) is None
    assert one(BAK, t(13, 15, "2026-11-24"), e) is None                     # never "broke 13:10/13:11"


def test_NEGATIVE_triggered_only_without_a_rang_aplus_is_not_listed():
    assert NP.broke_at(TRIG_ONLY) is None
    assert one(TRIG_ONLY, t(10, 50), {}) is None
    assert one(TRIG_ONLY, t(10, 50), None) is None


def test_triggered_only_with_a_rang_aplus_breaks_at_the_alert_clock():
    e = {(ISO, "TRG", "bull_flag"): "10:41"}
    it = one(TRIG_ONLY, t(10, 50), e)
    assert it["broke_et"] == "10:41" and it["aplus_rang"] is True and it["text"].startswith("🎯 broke 10:41")


def test_NEGATIVE_an_aplus_step_before_the_ring_is_not_a_break():
    e = {(ISO, "PRE", "bull_flag"): "09:46"}
    it = one(PRE_RING, t(11, 5), e)
    assert it["state"] == "armed" and it["broke_et"] is None and it["aplus_rang"] is False


@pytest.mark.parametrize("doc,entry", [(vesi(), "16:55"), (vesi("16:52"), None), (TRIG_ONLY, "10:41"),
                                       (TRIG_ONLY, None), (BAK, None), (AAOI, None), (AAOI, "08:00")])
def test_broke_at_is_pot_all_broke_at_when_the_ring_precedes_every_step(doc, entry):
    sym, setup, iso = doc["symbol"], doc["setup"], doc["date"]
    # the ring precedes every A+ / triggered / stopped step (a potential step before it is fine: never a break)
    assert all(e["at_et"] >= doc["push"]["at_et"] for e in doc["state_path"] if e["state"] != GC.POTENTIAL_STATE)
    ents = {(iso, sym, setup): entry} if entry else {}
    ok, at = PA._broke_at({(sym, setup): doc}, ents, iso, sym, setup)
    assert NP.broke_at(doc, entry_at=entry) == (at if ok else None)


# ── 🎯 only when the A+ alert rang [fixed: C3] ──────────────────────────────────────────────────────────────────
def test_refused_aplus_says_no_alert_rang_never_target():
    it = one(AAOI, t(8, 5), {})
    assert it["aplus_rang"] is False and it["broke_et"] == "08:01"
    assert it["text"] == f"broke 08:01 · {GT.NO_RING_TEXT} · trigger 2.00 · stop 1.80" and "🎯" not in it["text"]
    plag = tdoc("PLAG", "kiss_fly", "09:10", [pe("09:10", "forming", "armed"), pe("09:16", "aplus")])
    it = one(plag, t(9, 20), {(ISO, "OTHER", "kiss_fly"): "09:16"})
    assert it["aplus_rang"] is False and GT.NO_RING_TEXT in it["text"] and "🎯" not in it["text"]


def test_unknown_aplus_read_says_neither():
    it = one(AAOI, t(8, 5), None)
    assert it["aplus_rang"] is None and it["text"] == "broke 08:01 · trigger 2.00 · stop 1.80"
    assert "🎯" not in it["text"] and GT.NO_RING_TEXT not in it["text"]


def test_NEGATIVE_an_aplus_entry_before_the_ring_is_not_rang():
    it = one(AAOI, t(8, 5), {(ISO, "AAOI", "bull_flag"): "07:50"})
    assert it["aplus_rang"] is False and "🎯" not in it["text"]


# ── negatives ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("setup", ["horizontal_fade", "reversal_squeeze", "nope"])
def test_NEGATIVE_other_setups_never_listed(setup):
    assert one(tdoc("XX", setup, "10:00", [pe("10:00", "forming", "armed")]), t(10, 5), {}) is None


@pytest.mark.parametrize("push_state", [None, "claimed", "shadow", "no_target", "failed"])
def test_NEGATIVE_not_rang_never_listed(push_state):
    assert one(tdoc("XX", "bull_flag", "10:00", [pe("10:00", "forming", "armed")], push_state=push_state),
               t(10, 5), {}) is None


@pytest.mark.parametrize("last", [pe("10:05", "partial"), pe("10:05", "invalid"), pe("10:05", "none"),
                                  pe("10:05", "forming", None)])
def test_NEGATIVE_died_never_listed(last):
    d = tdoc("XX", "bull_flag", "10:00", [pe("10:00", "forming", "armed"), last])
    assert NP.live_kind(d) is None and one(d, t(10, 10), {}) is None


def test_NEGATIVE_graveyard_never_listed():
    assert one(tdoc("XX", "bull_flag", "10:00", [pe("10:00", "forming", "armed")], graveyard_on="2026-11-27"),
               t(10, 5), {}) is None


def test_nan_trigger_is_null_and_strict_json_passes():
    d = tdoc("XX", "bull_flag", "10:00", [pe("10:00", "forming", "armed")], trigger=float("nan"),
             last={"trigger": float("nan"), "stop": 1.5})
    it = one(d, t(10, 5), {})
    assert it["trigger"] is None and it["stop"] == 1.5 and "trigger — ·" in it["text"]
    json.dumps(it, allow_nan=False)


def test_rang_at_et_is_alerts_potential_rang_at():
    class _St:
        def __init__(self, doc):
            self.doc = doc

        def get_potential(self, *_a):
            return self.doc
    docs = [vesi(), tdoc("A", "bull_flag", "10:00", [], push_state="shadow"), tdoc("B", "bull_flag", "9:5", []),
            tdoc("C", "kiss_fly", "10:00", [], push_state=None), {"symbol": "D"}]
    docs[2]["push"]["at_et"] = "9:5"
    for d in docs:
        assert NP.rang_at_et(d) == AL.potential_rang_at(_St(d), ISO, d.get("symbol"), d.get("setup"))
    assert NP.rang_at_et(vesi()) == "16:51" and NP.rang_at_et(docs[1]) is None and NP.rang_at_et(docs[2]) is None


# ── the section (reads) ──────────────────────────────────────────────────────────────────────────────────────────
def _world(docs, *, claims=(), flagged=(), pot_fail=False):
    pots = FakeColl(docs, fail=pot_fail)
    alerts = FakeColl(list(claims))
    state = FakeColl([{"_id": GST.BROKER_STATE_ID, "added": list(flagged)}] if flagged else [])
    return fake_store(gajjala_potentials=pots, gajjala_alerts=alerts, gajjala_state=state)


def _claim(sym, setup, hh, mm, iso=ISO):
    at = t(hh, mm, iso).astimezone(timezone.utc).isoformat()
    return {"_id": AL.claim_key(iso, sym, setup), "symbol": sym, "setup": setup, "date": iso, "state": "pushed",
            "at": at, "trigger": 1.4, "stop": 1.28}


def _cs(newpot_doc=None, fail=False):
    return {"list": FakeColl([newpot_doc] if newpot_doc else [], fail=fail)}


def test_section_reads_the_aplus_once_and_serves_the_rang_alert(monkeypatch):
    st = _world([vesi()], claims=[_claim("VESI", "intraday_vcp", 16, 55)])
    calls = []
    real = GT._entry_times
    monkeypatch.setattr(GT, "_entry_times", lambda *a, **k: calls.append(a) or real(*a, **k))
    blk = NP.section(_cs(), ISO, t(16, 58), is_today=True, store=st)
    assert len(calls) == 1
    assert blk["state"] == "ok" and blk["lead"] == C.NEWPOT_LEAD and blk["seen_label"] == C.NEWPOT_SEEN_LABEL
    assert blk["seen_title"] == C.NEWPOT_SEEN_TITLE
    assert [(i["symbol"], i["broke_et"], i["aplus_rang"]) for i in blk["items"]] == [("VESI", "16:56", True)]


def test_NEGATIVE_no_candidate_reads_no_aplus_and_serves_no_block(monkeypatch):
    st = _world([tdoc("XX", "horizontal_fade", "10:00", [pe("10:00", "forming", "armed")])])
    monkeypatch.setattr(GT, "_entry_times", lambda *a, **k: pytest.fail("read"))
    assert NP.section(_cs(), ISO, t(10, 5), is_today=True, store=st) is None
    assert NP.section(_cs(), ISO, t(10, 5), is_today=True, store=_world([])) is None


def test_NEGATIVE_off_today_or_switch_off_serves_none(monkeypatch):
    st = _world([vesi("16:52")])
    assert NP.section(_cs(), ISO, t(16, 52), is_today=False, store=st) is None
    monkeypatch.setattr(C, "NEWPOT_ON", False)
    assert NP.section(_cs(), ISO, t(16, 52), is_today=True, store=st) is None


def test_tracker_fault_is_unreadable_never_empty():
    blk = NP.section(_cs(), ISO, t(16, 52), is_today=True, store=_world([], pot_fail=True))
    assert blk == {"state": "unreadable", "text": C.NEWPOT_UNREADABLE, "items": []}


def test_NEGATIVE_broker_name_hidden_and_a_broker_fault_fails_open(monkeypatch):
    docs = [vesi("16:52"), tdoc("AZI", "bull_flag", "16:40", [pe("16:40", "forming", "armed")])]
    blk = NP.section(_cs(), ISO, t(16, 52), is_today=True, store=_world(docs, flagged=["AZI"]))
    assert [i["symbol"] for i in blk["items"]] == ["VESI"]

    def _boom(*_a, **_k):
        raise RuntimeError("down")
    monkeypatch.setattr(GST, "broker_flags", _boom)
    blk = NP.section(_cs(), ISO, t(16, 52), is_today=True, store=_world(docs, flagged=["AZI"]))
    assert sorted(i["symbol"] for i in blk["items"]) == ["AZI", "VESI"]


def test_entry_read_fault_is_unknown_not_nothing(monkeypatch):
    def _boom(*_a, **_k):
        raise RuntimeError("down")
    monkeypatch.setattr(GT, "_entry_times", _boom)
    blk = NP.section(_cs(), ISO, t(16, 58), is_today=True, store=_world([vesi()]))
    assert blk["items"][0]["aplus_rang"] is None and "🎯" not in blk["items"][0]["text"]


# ── his ✓ [fixed: C7] ────────────────────────────────────────────────────────────────────────────────────────────
def _db():
    return {C.COLL_LIST: FakeColl(), C.COLL_TILES: FakeColl(), C.COLL_ALERTS: FakeColl(), C.COLL_STATE: FakeColl()}


def _utc(hh, mm):
    return t(hh, mm).astimezone(timezone.utc).isoformat()


def test_seen_normalizes_stores_updates_and_resets_on_a_new_session():
    db = _db()
    out = NP.seen("vesi ", None, by=OWNER, db=db, now=t(16, 53))
    assert out == {"state": "seen", "symbol": "VESI", "text": None}
    doc = db[C.COLL_LIST].docs[C.NEWPOT_DOC_ID]
    assert doc["session"] == ISO and doc["seen"] == {"VESI": {"broke_et": None, "at": _utc(16, 53)}}   # PIN MOVED 11-30
    NP.seen("VESI", "16:56", by=OWNER, db=db, now=t(16, 58))
    NP.seen("AAA", None, by=OWNER, db=db, now=t(16, 59))
    doc = db[C.COLL_LIST].docs[C.NEWPOT_DOC_ID]
    assert doc["seen"]["VESI"] == {"broke_et": "16:56", "at": _utc(16, 58)} and set(doc["seen"]) == {"VESI", "AAA"}
    NP.seen("BBB", None, by=OWNER, db=db, now=datetime(2026, 11, 30, 9, 40, tzinfo=ET))
    doc = db[C.COLL_LIST].docs[C.NEWPOT_DOC_ID]
    assert doc["session"] == "2026-11-30" and set(doc["seen"]) == {"BBB"}


def test_seen_brk_b_is_a_dashed_key_never_a_dotted_path():
    db = _db()
    assert NP.seen("BRK.B", None, by=OWNER, db=db, now=t(10, 0))["symbol"] == "BRK.B"
    assert set(db[C.COLL_LIST].docs[C.NEWPOT_DOC_ID]["seen"]) == {"BRK-B"}


def test_NEGATIVE_seen_store_fault_and_bad_symbol_are_errors():
    db = _db()
    db[C.COLL_LIST].fail = True
    assert NP.seen("VESI", None, by=OWNER, db=db, now=t(10, 0)) == {"state": "error", "symbol": "VESI",
                                                                    "text": C.NEWPOT_SEEN_ERROR}
    assert NP.seen("!!", None, by=OWNER, db=_db())["state"] == "error"


def _seen_at(sym, hh, mm, broke_et=None, ss=0):
    """His ✓ at hh:mm:ss on the chip whose broke_et is `broke_et` (None = the live chip)."""
    db = _db()
    assert NP.seen(sym, broke_et, by=OWNER, db=db, now=t(hh, mm) + timedelta(seconds=ss))["state"] == "seen"
    return NP.read_seen({"list": db[C.COLL_LIST]}, ISO)


def test_seen_hides_the_live_chip_and_a_later_break_shows_it_again():
    seen = _seen_at("VESI", 16, 53)
    assert NP.items([vesi("16:54")], now=t(16, 54), seen=seen, blocked=frozenset(), entries={}) == []
    got = NP.items([vesi("16:57")], now=t(16, 57), seen=seen, blocked=frozenset(), entries=VESI_E)
    assert [(i["symbol"], i["broke_et"]) for i in got] == [("VESI", "16:56")]
    seen = _seen_at("VESI", 16, 58, "16:56")
    assert NP.items([vesi()], now=t(17, 0), seen=seen, blocked=frozenset(), entries=VESI_E) == []


def test_NEGATIVE_a_seen_on_the_broke_chip_keeps_it_hidden():
    seen = _seen_at("VESI", 16, 57, "16:56")
    assert NP.items([vesi("16:57")], now=t(16, 57), seen=seen, blocked=frozenset(), entries=VESI_E) == []


def test_NEGATIVE_the_same_minute_race_a_live_seen_never_hides_the_break():
    """Review fix 2026-11-30: the A+ broke 16:56 (minute clock); his ✓ landed 16:56:50 on a chip his board still showed
    live (broke_et null). The old wall-clock `seen_at` > break-minute rule hid the 🎯 all day; the exact-pair rule shows
    it."""
    seen = _seen_at("VESI", 16, 56, None, ss=50)
    got = NP.items([vesi("16:57")], now=t(16, 57), seen=seen, blocked=frozenset(), entries=VESI_E)
    assert [(i["symbol"], i["broke_et"], i["aplus_rang"]) for i in got] == [("VESI", "16:56", True)]
    assert NP.items([vesi("16:54")], now=t(16, 54), seen=seen, blocked=frozenset(), entries={}) == []   # live: hidden


def test_NEGATIVE_a_seen_of_another_break_clock_never_hides_this_one():
    seen = _seen_at("VESI", 16, 58, "16:41")
    got = NP.items([vesi()], now=t(17, 0), seen=seen, blocked=frozenset(), entries=VESI_E)
    assert [i["broke_et"] for i in got] == ["16:56"]


@pytest.mark.parametrize("bad", [10, "16:5", "16:56:50", "", "x", True, ["16:56"], {"b": 1}])
def test_NEGATIVE_a_malformed_broke_et_is_refused_and_nothing_written(bad):
    db = _db()
    assert NP.seen("VESI", bad, by=OWNER, db=db, now=t(16, 57)) == {"state": "error", "symbol": "VESI",
                                                                    "text": C.NEWPOT_SEEN_ERROR}
    assert db[C.COLL_LIST].docs == {} and db[C.COLL_LIST].writes == 0
    assert NP.seen("VESI", by=OWNER, db=db, now=t(16, 57))["state"] == "error"          # no broke_et at all
    assert db[C.COLL_LIST].docs == {}


def test_NEGATIVE_a_seen_of_another_session_is_ignored():
    db = _db()
    NP.seen("VESI", by=OWNER, db=db, now=datetime(2026, 11, 25, 16, 53, tzinfo=ET))
    assert NP.read_seen({"list": db[C.COLL_LIST]}, ISO) == {}
    assert NP.read_seen({"list": FakeColl(fail=True)}, ISO) == {}
    assert NP.read_seen({"list": FakeColl([{"_id": C.NEWPOT_DOC_ID, "session": ISO,
                                             "seen": {"A": "junk", "B": 3, "C": "2026-11-27T21:00:00+00:00",
                                                      "D": {"at": "x"}, "E": {"broke_et": "16:5"},
                                                      "F": {"broke_et": None, "at": "x"},
                                                      "G": {"broke_et": "16:56"}}}])},
                        ISO) == {"F": None, "G": "16:56"}


@pytest.fixture()
def client(monkeypatch):
    import ollama_chat.api as OA
    db = _db()
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)
    monkeypatch.setattr(CO, "_db", lambda: db)
    app = FastAPI()
    app.include_router(API.router)
    c = TestClient(app)
    c.db = db
    return c


def test_owner_seen_route_writes_the_doc(client):
    r = client.post(C.API_PATH + "/new/vesi/seen", headers={"X-User-Email": OWNER}, json={"broke_et": None})
    assert r.status_code == 200 and r.json() == {"state": "seen", "symbol": "VESI", "text": None}
    assert client.db[C.COLL_LIST].docs[C.NEWPOT_DOC_ID]["seen"]["VESI"]["broke_et"] is None
    r = client.post(C.API_PATH + "/new/AZI/seen", headers={"X-User-Email": OWNER}, json={"broke_et": "10:40"})
    assert r.status_code == 200 and client.db[C.COLL_LIST].docs[C.NEWPOT_DOC_ID]["seen"]["AZI"]["broke_et"] == "10:40"
    assert C.API_NEWPOT_SEEN_PATH == C.API_PATH + "/new/{symbol}/seen"


@pytest.mark.parametrize("payload", [{"json": {"broke_et": None}}, {"content": b"{not json"}, {}])
@pytest.mark.parametrize("headers", [{"X-User-Email": OTHER}, {}])
def test_NEGATIVE_non_owner_seen_is_refused_and_nothing_written(client, headers, payload):
    r = client.post(C.API_PATH + "/new/VESI/seen", headers=headers, **payload)   # never a 422 before the owner gate
    assert r.status_code in (401, 404) and r.status_code != 200
    if headers:
        assert r.status_code == 404
    assert client.db[C.COLL_LIST].docs == {} and client.db[C.COLL_LIST].writes == 0



@pytest.mark.parametrize("payload", [{}, {"content": b"{not json"}, {"json": []}, {"json": "16:56"}, {"json": {}},
                                     {"json": {"broke": None}}, {"json": {"broke_et": "16:5"}},
                                     {"json": {"broke_et": "16:56:50"}}, {"json": {"broke_et": 1656}}])
def test_NEGATIVE_owner_seen_with_a_malformed_body_is_rejected_and_nothing_written(client, payload):
    r = client.post(C.API_PATH + "/new/vesi/seen", headers={"X-User-Email": OWNER}, **payload)
    assert r.status_code == 422
    assert r.json() == {"state": "error", "symbol": "VESI", "text": C.NEWPOT_SEEN_ERROR}
    assert client.db[C.COLL_LIST].docs == {} and client.db[C.COLL_LIST].writes == 0


def test_the_race_end_to_end_through_the_route(client):
    """✓ POSTed at 16:56:50 from a chip still live (broke_et null) → the 16:56 🎯 chip is still served."""
    from unittest import mock
    with mock.patch.object(NP, "datetime", wraps=datetime) as dt:
        dt.now.return_value = (t(16, 56) + timedelta(seconds=50)).astimezone(timezone.utc)
        r = client.post(C.API_PATH + "/new/VESI/seen", headers={"X-User-Email": OWNER}, json={"broke_et": None})
    assert r.json()["state"] == "seen"
    seen = NP.read_seen({"list": client.db[C.COLL_LIST]}, ISO)
    assert seen == {"VESI": None}
    got = NP.items([vesi("16:57")], now=t(16, 57), seen=seen, blocked=frozenset(), entries=VESI_E)
    assert [(i["symbol"], i["broke_et"]) for i in got] == [("VESI", "16:56")]


# ── the chip url falls back to potential.deep_link (the loud.py rule) ─────────────────────────────────────────────
@pytest.mark.parametrize("url", [None, "", 3])
def test_NEGATIVE_a_doc_with_no_url_still_gets_the_deep_link(url):
    d = vesi("16:52", url=url)
    it = one(d, t(16, 52), {})
    assert it["url"] == PT.deep_link("VESI", "intraday_vcp") and it["url"]


def test_a_served_url_is_kept():
    assert one(vesi("16:52"), t(16, 52), {})["url"] == "/chart-maps?tab=gajjala&sub=intraday_vcp&focus=VESI"


def test_the_fallback_is_the_loud_feeds_own_function_not_a_copy():
    import inspect
    from chart_maps.gajjala import loud as LOUD
    src = inspect.getsource(NP.item)
    assert "PT.deep_link(sym, setup)" in src and "def deep_link" not in inspect.getsource(NP)
    lsrc = inspect.getsource(LOUD)
    assert "from .potential import KIND_LABEL, deep_link" in lsrc and "else deep_link(sym, setup)" in lsrc

# ── the build ────────────────────────────────────────────────────────────────────────────────────────────────────
def _board_db():
    db = _db()
    db[C.COLL_LIST].docs[C.LIST_DOC_ID] = {"_id": C.LIST_DOC_ID, "symbols": ["OMH"]}
    return db


def test_build_serves_the_block_only_with_items_and_the_info_line(monkeypatch):
    monkeypatch.setattr(NP, "_store", lambda: _world([vesi("16:52")]))
    out = PL.build(t(16, 52), db=_board_db())
    assert out["state"] == "ok" and out["newpot"]["state"] == "ok"
    assert [i["symbol"] for i in out["newpot"]["items"]] == ["VESI"]
    assert out["info"]["newpot_text"] == NP.rules_line()
    monkeypatch.setattr(NP, "_store", lambda: _world([]))
    out = PL.build(t(16, 52), db=_board_db())
    assert "newpot" not in out and out["info"]["newpot_text"] == NP.rules_line()


def test_NEGATIVE_the_only_poll_and_a_raising_engine_serve_no_key(monkeypatch):
    monkeypatch.setattr(NP, "_store", lambda: _world([vesi("16:52")]))
    assert "newpot" not in PL.build(t(16, 52), db=_board_db(), only=["OMH"])

    def _boom(*_a, **_k):
        raise RuntimeError("x")
    monkeypatch.setattr(NP, "section", _boom)
    out = PL.build(t(16, 52), db=_board_db())
    assert out["state"] == "ok" and "newpot" not in out


def test_NEGATIVE_switch_off_serves_no_block_and_no_info_line(monkeypatch):
    monkeypatch.setattr(NP, "_store", lambda: _world([vesi("16:52")]))
    monkeypatch.setattr(C, "NEWPOT_ON", False)
    out = PL.build(t(16, 52), db=_board_db())
    assert "newpot" not in out and out["info"]["newpot_text"] is None


def test_rules_line_is_built_from_the_constants_and_no_served_word_says_bounce():
    line = NP.rules_line()
    for k, e, label in GC.SUBS:
        if k in GC.ATTENTION_SETUPS:
            assert f"{e} {label}" in line
    assert f"{C.NEWPOT_APLUS_LINGER_MIN} min" in line and "{" not in line
    words = [line, C.NEWPOT_UNREADABLE, C.NEWPOT_SEEN_ERROR, C.NEWPOT_SEEN_TITLE, C.NEWPOT_TEXT_LIVE,
             C.NEWPOT_TEXT_BROKE, C.NEWPOT_TEXT_BROKE_NORING, C.NEWPOT_TEXT_BROKE_UNKNOWN]
    assert not any("bounce" in w.lower() for w in words)


def test_block_bytes_for_twenty_items_stay_small_and_the_build_cost_is_printed(monkeypatch):
    syms = [f"S{i:02d}" for i in range(20)]
    docs = [tdoc(s, GC.ATTENTION_SETUPS[i % 3], f"16:{10 + i:02d}", [pe(f"16:{10 + i:02d}", "forming", "armed")])
            for i, s in enumerate(syms)]
    blk = NP.section(_cs(), ISO, t(16, 40), is_today=True, store=_world(docs))
    assert len(blk["items"]) == 20
    n = len(json.dumps(blk, allow_nan=False, ensure_ascii=False).encode())
    assert n < 8 * 1024
    monkeypatch.setattr(NP, "_store", lambda: _world(docs))
    t0 = time.perf_counter()
    PL.build(t(16, 40), db=_board_db())
    with_ = time.perf_counter() - t0
    monkeypatch.setattr(C, "NEWPOT_ON", False)
    t0 = time.perf_counter()
    PL.build(t(16, 40), db=_board_db())
    print(f"\n🆕 newpot block {n} B for 20 items · build delta {(with_ - (time.perf_counter() - t0)) * 1000:.1f} ms")


# ── the container probe == the engine ────────────────────────────────────────────────────────────────────────────
def test_probe_constants_are_the_branch_constants():
    assert PR.SETUPS == GC.ATTENTION_SETUPS
    assert PR.LINGER_MIN == C.NEWPOT_APLUS_LINGER_MIN
    assert PR.TRACKER_FIELDS == C.NEWPOT_TRACKER_FIELDS


PROBE_DOCS = [vesi(), BAK, TRIG_ONLY, PRE_RING, AAOI,
              tdoc("FADE", "horizontal_fade", "16:00", [pe("16:00", "forming", "armed")]),
              tdoc("LIVE", "kiss_fly", "16:30", [pe("16:30", "forming", "building")]),
              tdoc("GRV", "bull_flag", "16:31", [pe("16:31", "forming", "armed")], graveyard_on="x"),
              tdoc("AAA", "bull_flag", "10:00", [pe("10:00", "forming", "armed")]),
              tdoc("AAA", "kiss_fly", "10:20", [pe("10:20", "forming", "building")])]


@pytest.mark.parametrize("clock", ["08:05", "10:30", "10:50", "11:05", "16:52", "16:57", "17:11", "17:12"])
@pytest.mark.parametrize("entries", [{}, None, {(ISO, "VESI", "intraday_vcp"): "16:55", (ISO, "TRG", "bull_flag"): "10:41",
                                                (ISO, "AAOI", "bull_flag"): "07:50"}])
def test_probe_strip_equals_the_engine(clock, entries):
    h, m = map(int, clock.split(":"))
    now = t(h, m)
    docs = [PR.replay(copy.deepcopy(d), clock) for d in PROBE_DOCS if d["date"] == ISO]
    ents = PR.entries_at(entries, clock)
    eng = NP.items(docs, now=now, seen={}, blocked=frozenset({"LIVE"}), entries=ents)
    got = PR.strip(docs, ents, now, blocked=frozenset({"LIVE"}))
    assert got == [(i["symbol"], i["setup"], i["state"], i["broke_et"], i["aplus_rang"]) for i in eng]


def test_probe_replay_of_vesi_matches_the_spec_story():
    docs = [vesi()]
    rows = {clk: PR.strip([PR.replay(d, clk) for d in docs], PR.entries_at(VESI_E, clk), t(*map(int, clk.split(":"))))
            for clk in ("16:52", "16:57", "17:11", "17:12")}
    assert rows["16:52"] == [("VESI", "intraday_vcp", "armed", None, False)]
    assert rows["16:57"] == rows["17:11"] == [("VESI", "intraday_vcp", "aplus", "16:56", True)]
    assert rows["17:12"] == []
    assert PR.replay(vesi(), "16:50").get("push") is None                    # NEG: not rung yet at 16:50


def test_NEGATIVE_a_drifted_probe_is_caught(monkeypatch):
    clock, now = "17:12", t(17, 12)
    docs = [PR.replay(vesi(), clock)]
    monkeypatch.setattr(PR, "LINGER_MIN", 16)
    assert PR.strip(docs, VESI_E, now) != [(i["symbol"], i["setup"], i["state"], i["broke_et"], i["aplus_rang"])
                                           for i in NP.items(docs, now=now, seen={}, blocked=frozenset(),
                                                             entries=VESI_E)]


def test_section_uses_the_auto_tracker_reader_with_the_newpot_projection(monkeypatch):
    seen = []
    real = AUTO._tracker_docs
    monkeypatch.setattr(AUTO, "_tracker_docs", lambda st, iso, fields=None: seen.append(fields) or real(st, iso, fields))
    NP.section(_cs(), ISO, t(16, 52), is_today=True, store=_world([vesi("16:52")]))
    assert seen == [C.NEWPOT_TRACKER_FIELDS]
    assert timedelta(minutes=C.NEWPOT_APLUS_LINGER_MIN) == timedelta(minutes=15)
