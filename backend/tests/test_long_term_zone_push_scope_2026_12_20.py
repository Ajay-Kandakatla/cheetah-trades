"""📅 Long Term 🔔 — the zone pass on Pankaj's ZonesTrader zones: reads ALL listed names, rings only the 40 (spec §3.6).

Ajay 2026-12-20, verbatim: "match pankaj's new zones please from his app". The pass READS and LOGS every listed name
(136); it LATCHES and SENDS only for `zonestrader.push_symbols` (`C.ZONE_PUSH_SCOPE = "cohort"` = the 40 names saved
🧭 on 2026-11-12). The scope check sits BEFORE the latch. An out-of-scope reach is logged with
`push_reason == "scope"` whatever the pass reason, plus `pass_reason` — the forward measurement for HIS CALL #3,
read by `scripts/long_term_zone_reach_rate.py --from-log` (display gate `C.FORWARD_MIN_SESSIONS`, by name).
NEGATIVES throughout: every one of the 96 new names, every zone — no latch, no send; a mutation guard with scope
"all"; NVDA at 192 (old C1) and at 207 (old Agg) does not reach.
"""
from __future__ import annotations

import ast
import inspect
import re
from pathlib import Path

import pytest

from long_term_list import constants as C
from long_term_list import payload as P
from long_term_list import push as PUSH
from long_term_list import seed as SD
from long_term_list import store as ST
from long_term_list import words as W
from long_term_list import zone_watch as ZW
from long_term_list import zonestrader as ZT
from scripts import long_term_zone_reach_rate as RR
from tests.test_long_term_zone_watch_2026_11_12 import (FAR, MON_PREV, OWNER, TUE, FakeLatch, FakeState, Sender,
                                                         Snaps, at, snap)

SEED = SD.load()
ZTD = ZT.load()
PK, ORDER = ZT.current(SEED, ZTD)
RING = ZT.push_symbols(SEED, PK)
NEW = [s for s in PK if s not in RING]
BANNED = re.compile(r"\b(buy|buying|bought|sell|selling|sold|entry|entries|exit|exits)\b", re.I)
REBOUND = re.compile("bou" + "nce", re.I)
ROOT = Path(__file__).resolve().parents[1]


def _pairs(sym, pk=None):
    """[(zone, lo, hi)] of the readable zones of `sym`."""
    out = []
    for zk, pair in ((pk or PK)[sym].get("zones") or {}).items():
        lo, hi = (list(pair or (None, None)) + [None, None])[:2]
        if lo is not None and hi is not None:
            out.append((zk, float(lo), float(hi)))
    return out


NO_ZONE = [s for s in NEW if not _pairs(s)]


class Closes:
    """Counting pankaj_closes fake over EVERY listed name (the 11-12 file's fake serves the 40 only)."""

    def __init__(self, closes=None, date=MON_PREV, default=FAR):
        self.calls = []
        self.closes = {s: {"close": default, "date": date} for s in PK}
        for s, v in (closes or {}).items():
            if v is None:
                self.closes.pop(s, None)
            else:
                self.closes[s] = v

    def __call__(self, symbols, now=None, *, before=None):
        self.calls.append({"symbols": list(symbols), "now": now, "before": before})
        return {k: dict(v) for k, v in self.closes.items()}


def mkdb():
    return {C.ZONE_LATCH_COLL: FakeLatch(), C.ZONE_STATE_COLL: FakeState()}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from push import sender as SENDER, subs
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(subs, "_owner_email", lambda: OWNER)
    real = subs.default_prefs
    monkeypatch.setattr(subs, "default_prefs", lambda: {**real(), C.KIND: False})        # registered

    def _never(*a, **k):
        raise AssertionError("send_to_all reached")
    monkeypatch.setattr(SENDER, "send_to_all", _never)
    monkeypatch.setattr(PUSH, "_hook", lambda: None)


def run(now, *, db, snaps, closes=None, send=None, **kw):
    return ZW.run_pass(now, seed=SEED, zt=ZTD, snap_fn=snaps, closes_fn=closes or Closes(), db=db, send=send, **kw)


def one(sym, price, when=None):
    return Snaps({sym: snap(price, when or at(9, 59))})


def mid(sym, zk):
    lo, hi = next((lo, hi) for z, lo, hi in _pairs(sym) if z == zk)
    return round((lo + hi) / 2.0, 2)


def alert_for(db, now, session=TUE):
    day = db[C.ZONE_STATE_COLL].docs.get(session)
    return P.build_payload(SEED, {}, [], [], {}, now=now, owner=True, zone_live=ZW.serve_state(day, now),
                           zone_day=day, log_session=session)["zones"]["alert"]


# ── the shape the tests rely on ─────────────────────────────────────────────────────────────────────────────────
def test_the_listed_names_the_ring_set_and_the_new_names():
    assert len(PK) == 136 and len(RING) == 40 and len(NEW) == 96
    assert RING == frozenset(SD.pankaj_entries(SEED)) & frozenset(PK)
    assert C.ZONE_PUSH_SCOPE == "cohort"
    assert len(NO_ZONE) == 28                                                   # + FSLR, ODFL, EOG on the 40 = 31
    assert {s for s in RING if not _pairs(s)} == {"FSLR", "ODFL", "EOG"}


# ── ONE snapshot, ONE closes call, every listed name ────────────────────────────────────────────────────────────
def test_one_snapshot_and_one_closes_call_carry_every_listed_name():
    sn, cl = one("TSM", 405.0), Closes({"TSM": {"close": 430.0, "date": MON_PREV}})
    run(at(10, 0), db=mkdb(), snaps=sn, closes=cl, send=Sender())
    assert len(sn.calls) == 1 and sorted(sn.calls[0]) == sorted(PK) and len(sn.calls[0]) == 136
    assert len(cl.calls) == 1 and sorted(cl.calls[0]["symbols"]) == sorted(PK) and cl.calls[0]["before"] == TUE


# ── NEGATIVE: pushes not widened — every new name, every zone ───────────────────────────────────────────────────
def test_NEGATIVE_every_new_name_every_zone_logs_scope_never_latches_never_sends():
    seen, n_zones = set(), 0
    for sym in NEW:
        seen.add(sym)
        if not _pairs(sym):
            for px in (0.5, 5.0, 50.0, 500.0, 5000.0):
                out = run(at(10, 0), db=mkdb(), snaps=one(sym, px), send=Sender())
                assert not [r for r in out["reached"] if f"|{sym}|" in r], (sym, px)
            continue
        for zk, lo, hi in _pairs(sym):
            n_zones += 1
            db, s = mkdb(), Sender()
            out = run(at(10, 0), db=db, snaps=one(sym, mid(sym, zk)), send=s)
            lid = ZW.latch_id(TUE, sym, zk)
            assert lid in out["reached"], (sym, zk)
            rec = db[C.ZONE_STATE_COLL].docs[TUE]["reaches"][ZW.reach_key(sym, zk)]
            assert rec["push_reason"] == ZW.R_SCOPE and rec["pass_reason"] is None, (sym, zk)
            assert rec["lo"] == lo and rec["hi"] == hi
            assert db[C.ZONE_LATCH_COLL].calls == [], (sym, zk)                 # NO latch call
            assert s.calls == [], (sym, zk)                                      # NO send
            assert out["pushed"] == 0 and out["results"] == [] and out["reason"] is None
            assert lid in out["out_of_scope"]
            assert "results" not in db[C.ZONE_STATE_COLL].docs[TUE]              # NO result write
    assert seen == set(NEW) and len(seen) == 96                                 # all 96, not a sample
    assert n_zones > 0


def test_mutation_guard_scope_all_latches_and_sends(monkeypatch):
    monkeypatch.setattr(C, "ZONE_PUSH_SCOPE", "all")
    db, s = mkdb(), Sender()
    out = run(at(10, 0), db=db, snaps=one("ENPH", mid("ENPH", "C1")), send=s)
    assert db[C.ZONE_LATCH_COLL].calls == ["insert_one"] and len(s.calls) == 1 and out["pushed"] == 1
    assert out["out_of_scope"] == [] and out["scope"] == "all"
    rec = db[C.ZONE_STATE_COLL].docs[TUE]["reaches"]["ENPH|C1"]
    assert rec["push_reason"] is None and "pass_reason" not in rec


def test_NEGATIVE_an_unknown_scope_rings_nothing(monkeypatch):
    monkeypatch.setattr(C, "ZONE_PUSH_SCOPE", "everything")
    db, s = mkdb(), Sender()
    out = run(at(10, 0), db=db, snaps=one("TSM", 405.0), closes=Closes({"TSM": {"close": 430.0, "date": MON_PREV}}),
              send=s)
    assert out == {"ran": False, "reason": ZW.R_SEED}                            # fail closed
    assert s.calls == [] and db[C.ZONE_LATCH_COLL].calls == [] and db[C.ZONE_STATE_COLL].calls == []


# ── a cohort name still rings; NVDA on his NEW ladder only ──────────────────────────────────────────────────────
def test_cohort_names_still_ring_and_nvda_rings_on_his_new_c1():
    db, s = mkdb(), Sender()
    out = run(at(10, 0), db=db, snaps=one("TSM", 405.0), closes=Closes({"TSM": {"close": 430.0, "date": MON_PREV}}),
              send=s)
    assert out["reached"] == [f"{TUE}|TSM|Agg"] and out["pushed"] == 1 and len(s.calls) == 1
    nv = Closes({"NVDA": {"close": 141.22, "date": MON_PREV}})
    db, s = mkdb(), Sender()
    out = run(at(10, 0), db=db, snaps=one("NVDA", 150.0), closes=nv, send=s)
    assert out["reached"] == [f"{TUE}|NVDA|C1"] and out["pushed"] == 1
    _, p = s.calls[0]
    assert p["title"] == "🔔 NVDA reached Pankaj's C1 zone" and "145–155" in p["body"]
    again = run(at(10, 5), db=db, snaps=one("NVDA", 151.0, at(10, 4)), closes=nv, send=s)
    assert again["dup"] == 1 and len(s.calls) == 1                              # NEG: no second send


@pytest.mark.parametrize("px", [192.0, 207.0])
def test_NEGATIVE_nvda_on_the_old_c1_or_the_old_agg_does_not_reach(px):
    db, s = mkdb(), Sender()
    out = run(at(10, 0), db=db, snaps=one("NVDA", px), closes=Closes({"NVDA": {"close": 141.22, "date": MON_PREV}}),
              send=s)
    assert out["reached"] == [] and out["reads"]["NVDA"]["in"] == []
    assert db[C.ZONE_LATCH_COLL].calls == [] and s.calls == []
    assert "reaches" not in db[C.ZONE_STATE_COLL].docs[TUE]


def test_the_agg_mode_decides_nvda_207_not_an_accident(monkeypatch):
    monkeypatch.setattr(C, "PANKAJ_AGG_MODE", "keep_cohort")
    db, s = mkdb(), Sender()
    out = run(at(10, 0), db=db, snaps=one("NVDA", 207.0), closes=Closes({"NVDA": {"close": 141.22, "date": MON_PREV}}),
              send=s)
    assert out["reached"] == [f"{TUE}|NVDA|Agg"] and out["pushed"] == 1 and len(s.calls) == 1


# ── GLD, no-zone names, the mixed pass ──────────────────────────────────────────────────────────────────────────
def test_gld_inside_c1_logs_only():
    db, s = mkdb(), Sender()
    out = run(at(10, 0), db=db, snaps=one("GLD", 325.0), send=s)
    assert out["reached"] == [f"{TUE}|GLD|C1"] and out["out_of_scope"] == [f"{TUE}|GLD|C1"]
    assert db[C.ZONE_STATE_COLL].docs[TUE]["reaches"]["GLD|C1"]["push_reason"] == ZW.R_SCOPE
    assert s.calls == [] and db[C.ZONE_LATCH_COLL].calls == []


def test_mixed_pass_sends_only_the_cohort_name():
    snaps = Snaps({"TSM": snap(405.0, at(9, 59)), "ENPH": snap(mid("ENPH", "C1"), at(9, 59))})
    db, s = mkdb(), Sender()
    out = run(at(10, 0), db=db, snaps=snaps, closes=Closes({"TSM": {"close": 430.0, "date": MON_PREV}}), send=s)
    assert len(s.calls) == 1 and s.calls[0][1]["ticker"] == "TSM"
    doc = db[C.ZONE_STATE_COLL].docs[TUE]
    assert list(doc["results"]) == ["TSM|Agg"]
    assert set(doc["reaches"]) == {"TSM|Agg", "ENPH|C1"}
    assert out["out_of_scope"] == [f"{TUE}|ENPH|C1"]
    assert [r["id"] for r in out["results"]] == [f"{TUE}|TSM|Agg"]
    assert list(db[C.ZONE_LATCH_COLL].docs) == [f"{TUE}|TSM|Agg"]
    assert out["reason"] is None and doc["reason"] is None                       # the PASS reason stays None
    assert doc["reaches"]["TSM|Agg"]["push_reason"] is None and "pass_reason" not in doc["reaches"]["TSM|Agg"]
    assert ZW.R_SCOPE not in (ZW.R_OVERRIDE, ZW.R_SEED, ZW.R_NO_SNAPSHOT, ZW.R_WINDOW, ZW.R_OFF, ZW.R_KIND,
                              ZW.R_NO_HOOK, ZW.R_NO_STORE, ZW.R_DRY)
    line = ZW.summary(out)
    assert "listed=136" in line and "scope=cohort" in line and "skipped=1" in line and "names=40" in line


# ── [C11] scope wins whatever the pass reason; the pass reason is kept beside it ────────────────────────────────
def _blocked(monkeypatch, why):
    """(pass time, print time, sender) for a pass whose own reason is `why`."""
    if why == "off":
        monkeypatch.setattr(C, "ZONE_PUSH_MODE", "off")
        return at(10, 0), at(9, 59), Sender()
    if why == "window":
        return at(20, 30), at(19, 55), Sender()
    return at(10, 0), at(9, 59), None                                            # no_hook: PUSH._hook → None


@pytest.mark.parametrize("why", ["window", "off", "no_hook"])
def test_C11_out_of_scope_first_logged_at_a_blocked_pass(monkeypatch, why):
    now, when, s = _blocked(monkeypatch, why)
    snaps = Snaps({"TSM": snap(405.0, when), "ENPH": snap(mid("ENPH", "C1"), when)})
    db = mkdb()
    out = run(now, db=db, snaps=snaps, closes=Closes({"TSM": {"close": 430.0, "date": MON_PREV}}), send=s)
    assert out["reason"] == why
    doc = db[C.ZONE_STATE_COLL].docs[TUE]
    rec = doc["reaches"]["ENPH|C1"]
    assert rec["push_reason"] == ZW.R_SCOPE and rec["pass_reason"] == why
    coh = doc["reaches"]["TSM|Agg"]
    assert coh["push_reason"] == why and "pass_reason" not in coh                # NEG: cohort keeps the pass reason
    assert W.zone_log_push_text(None, rec["push_reason"]) == W.ZONE_LOG_NOT_SENT["scope"]
    assert db[C.ZONE_LATCH_COLL].calls == []
    rows = {r.get("symbol"): r for r in alert_for(db, now)["log"]}
    assert rows["ENPH"]["push_text"] == W.ZONE_LOG_NOT_SENT["scope"]
    assert rows["ENPH"]["push_text"] != "rang your phone"
    assert rows["ENPH"]["push_text"] != "not sent — outside the app's push hours"


def test_NEGATIVE_reach_rec_signature_is_unchanged():
    assert tuple(inspect.signature(ZW.reach_rec).parameters) == (
        "sym", "ent", "zone", "read", "at_iso", "at_hhmm", "tape_session", "push_reason")


# ── [C3] counts are over the names that can ring ────────────────────────────────────────────────────────────────
def test_C3_counts_default_scope():
    out = run(at(10, 0), db=mkdb(), snaps=one("TSM", 430.0), send=Sender())
    assert out["n_names"] == 40 and out["n_listed"] == 136 and out["n_stale"] == 0 and out["n_stale_listed"] == 0


def test_C3_every_close_stale():
    db = mkdb()
    out = run(at(10, 0), db=db, snaps=one("TSM", 405.0), closes=Closes(date="2026-11-13"), send=Sender())
    assert out["n_stale"] == 40 and out["n_stale_listed"] == 136 and out["reached"] == []
    assert alert_for(db, at(10, 1))["stale_text"] == \
        "40 of 40 names have no cached close from 11-16 — they cannot ring this session."


def test_C3_only_a_new_name_stale_is_not_counted():
    db = mkdb()
    out = run(at(10, 0), db=db, snaps=one("TSM", 430.0), closes=Closes({"MU": {"close": FAR, "date": "2026-11-13"}}),
              send=Sender())
    assert out["n_stale"] == 0 and out["n_stale_listed"] == 1
    doc = db[C.ZONE_STATE_COLL].docs[TUE]
    assert doc["n_stale"] == 0 and doc["n_stale_listed"] == 1 and doc["n_names"] == 40 and doc["n_listed"] == 136
    assert alert_for(db, at(10, 1))["stale_text"] is None


def test_C3_scope_all_counts_every_listed_name(monkeypatch):
    monkeypatch.setattr(C, "ZONE_PUSH_SCOPE", "all")
    db = mkdb()
    out = run(at(10, 0), db=db, snaps=one("TSM", 430.0), closes=Closes({"MU": {"close": FAR, "date": "2026-11-13"}}),
              send=Sender())
    assert out["n_names"] == 136 and out["n_stale"] == 1
    assert alert_for(db, at(10, 1))["stale_text"].startswith("1 of 136 names ")


# ── the state doc carries the zones id; serve_state refuses another id ──────────────────────────────────────────
def test_state_doc_carries_zones_id_and_serve_state_pairs_only_todays_id():
    db = mkdb()
    run(at(10, 0), db=db, snaps=one("TSM", 430.0), send=Sender())
    doc = db[C.ZONE_STATE_COLL].docs[TUE]
    assert doc["zones_id"] == ZT.zones_id() and doc["scope"] == "cohort"
    assert doc["n_listed"] == 136 and doc["n_stale_listed"] == 0
    assert ZW.serve_state(doc, at(10, 1)) == doc
    no_id = {k: v for k, v in doc.items() if k != "zones_id"}
    assert ZW.serve_state(no_id, at(10, 1)) is None                             # NEG: an old cron build
    old = {"session": TUE, "zones_id": "seed_2026_11_12.json:74ecc4e3aaaa:keep_cohort", "n_names": 40,
           "rows": {"NVDA": {"in": ["C3"], "basis": "live", "price": 150.0}}}
    assert ZW.serve_state(old, at(10, 1)) is None                               # NEG: another zones file


def test_NEGATIVE_serve_state_is_fenced(monkeypatch):
    def _boom():
        raise RuntimeError("zones file gone")
    monkeypatch.setattr(ZT, "zones_id", _boom)
    assert ZW.serve_state({"session": TUE, "zones_id": "x"}, at(10, 1)) is None


# ── the push body tail ──────────────────────────────────────────────────────────────────────────────────────────
def test_push_body_tail_by_zone_and_no_banned_word():
    db, s = mkdb(), Sender()
    run(at(10, 0), db=db, snaps=one("TSM", 405.0), closes=Closes({"TSM": {"close": 430.0, "date": MON_PREV}}), send=s)
    run(at(10, 0), db=mkdb(), snaps=one("NVDA", 150.0), closes=Closes({"NVDA": {"close": 141.22, "date": MON_PREV}}),
        send=s)
    (_, agg), (_, c1) = s.calls
    assert agg["body"].endswith("\n" + W.zone_push_tail("Agg"))
    assert c1["body"].endswith("\n" + W.zone_push_tail("C1"))
    for p in (agg, c1):
        text = p["title"] + "\n" + p["body"]
        assert "not advice" in text
        assert not BANNED.search(text) and not REBOUND.search(text)             # NEG
        assert "educational" not in text.lower()                                # NEG [C4]


# ── the replay script: select_entries ───────────────────────────────────────────────────────────────────────────
def test_select_entries():
    pk = ZT.current(SEED)[0]
    ring = ZT.push_symbols(SEED, pk)
    push = RR.select_entries("current", "push", seed=SEED)
    assert push == {s: e for s, e in pk.items() if s in ring} and len(push) == 40
    new = RR.select_entries("current", "new", seed=SEED)
    assert not set(new) & set(push) and len(new) == 96                          # NEG: disjoint
    assert RR.select_entries("current", "all", seed=SEED) == dict(pk) and len(pk) == 136
    for scope in RR.SCOPE_CHOICES:
        assert RR.select_entries("cohort", scope, seed=SEED) == SD.pankaj_entries(SD.load())
    assert RR.select_entries(seed=SEED) == push                                 # the default measures what can ring
    with pytest.raises(ValueError):
        RR.select_entries("sheet", "push", seed=SEED)
    with pytest.raises(ValueError):
        RR.select_entries("current", "widened", seed=SEED)


def test_main_replay_flags_select_the_names(monkeypatch, capsys):
    from sepa import prices
    calls = []
    monkeypatch.setattr(prices, "bulk_cached_frames", lambda syms: calls.append(sorted(syms)) or {})
    assert RR.main(["--boot", "50", "--zones", "current", "--scope", "new"]) == 0
    assert calls == [sorted(NEW)]
    assert RR.NEW_NAMES_CAVEAT in capsys.readouterr().out
    assert RR.main(["--boot", "50"]) == 0
    assert calls[-1] == sorted(RING) and len(calls) == 2
    assert RR.NEW_NAMES_CAVEAT not in capsys.readouterr().out                   # NEG: not on the push set


# ── the replay script: from_log (pure) and --from-log ───────────────────────────────────────────────────────────
ZID = "seed_2026_12_20_zonestrader.json:abcdefabcdef:keep_unchanged"


def _docs():
    return [
        {"_id": "2026-12-21", "zones_id": ZID, "scope": "cohort",
         "reaches": {"TSM|Agg": {"push_reason": None}, "NVDA|C1": {"push_reason": None},
                     "MU|C1": {"push_reason": "scope", "pass_reason": None}},
         "results": {"TSM|Agg": {"state": "pushed"}, "NVDA|C1": {"state": "failed"}}},
        {"_id": "2026-12-22", "zones_id": ZID, "scope": "cohort",
         "reaches": {"ENPH|C1": {"push_reason": "scope", "pass_reason": "window"},
                     "TSM|C1": {"push_reason": "window"}}},
        {"_id": "2026-12-23", "zones_id": ZID, "scope": "cohort"},
        {"_id": "2026-12-18", "zones_id": "seed_2026_12_20_zonestrader.json:000000000000:drop",
         "reaches": {"TSM|Agg": {"push_reason": None}, "MU|C1": {"push_reason": "scope", "pass_reason": None}},
         "results": {"TSM|Agg": {"state": "pushed"}}},
        {"_id": "2026-12-17", "reaches": {"TSM|Agg": {"push_reason": None}}, "results": {"TSM|Agg": {"state": "pushed"}}},
    ]


def test_from_log_counts_per_session():
    out = RR.from_log(_docs(), zones_id=ZID, boot=200, seed=7, min_sessions=3)
    assert out["n_sessions"] == 3 and out["first"] == "2026-12-21" and out["last"] == "2026-12-23"
    assert out["n_docs_ignored"] == 2                                           # NEG: other id + no id ignored
    r = out["rows"]
    assert r["in_scope_logged"]["mean"] == 1.0 and r["in_scope_logged"]["max_day"] == 2
    assert r["in_scope_rang"]["mean"] == round(1 / 3, 3) and r["in_scope_rang"]["zero_days"] == 2
    assert r["out_logged"]["mean"] == round(2 / 3, 3) and r["out_logged"]["zero_days"] == 1
    assert r["out_could_ring"]["mean"] == round(1 / 3, 3)                       # NEG: the "window" one excluded
    assert out["too_small"] is False and "no placebo" in out["caveat"] and "too narrow" in out["caveat"]
    assert out["caveat"] == RR.LOG_CAVEAT
    assert RR.from_log(_docs(), zones_id=ZID, boot=200, seed=7, min_sessions=4)["too_small"] is True


def test_NEGATIVE_from_log_never_crosses_scope_or_zones_files():
    only_in = [{"_id": "2026-12-21", "zones_id": ZID, "reaches": {"TSM|Agg": {"push_reason": None}}}]
    r = RR.from_log(only_in, zones_id=ZID, boot=100, seed=7, min_sessions=1)["rows"]
    assert r["in_scope_logged"]["mean"] == 1.0
    assert r["out_logged"]["mean"] == 0.0 and r["out_could_ring"]["mean"] == 0.0
    only_out = [{"_id": "2026-12-21", "zones_id": ZID, "reaches": {"MU|C1": {"push_reason": "scope",
                                                                             "pass_reason": None}}}]
    r = RR.from_log(only_out, zones_id=ZID, boot=100, seed=7, min_sessions=1)["rows"]
    assert r["in_scope_logged"]["mean"] == 0.0 and r["in_scope_rang"]["mean"] == 0.0
    other = RR.from_log(_docs(), zones_id="another", boot=100, seed=7, min_sessions=1)
    assert other["n_sessions"] == 0 and other["n_docs_ignored"] == 5


def test_from_log_empty_log():
    out = RR.from_log([], zones_id=ZID, boot=100, seed=7, min_sessions=C.FORWARD_MIN_SESSIONS)
    assert out["n_sessions"] == 0 and out["too_small"] is True
    assert all(v is None for v in out["rows"].values()) and set(out["rows"]) == {k for k, _ in RR.LOG_ROWS}
    assert "| in scope — logged | — |" in RR.log_table(out)


class FindOnly:
    """A state collection that answers ONE kind of call: find. Any write raises."""

    def __init__(self, docs):
        self.docs, self.calls = docs, []

    def find(self, flt=None, proj=None):
        self.calls.append(("find", flt, proj))
        return [d for d in self.docs if not flt or all(d.get(k) == v for k, v in flt.items())]

    def __getattr__(self, name):
        def _refuse(*a, **k):
            raise AssertionError(f"state collection saw {name}")
        return _refuse


@pytest.mark.parametrize("n_logged", [0, 1])
def test_main_from_log_one_find_no_frame_read(monkeypatch, capsys, n_logged):
    from sepa import prices
    zid = ZT.zones_id()
    docs = [{"_id": "2026-12-21", "zones_id": zid, "reaches": {"TSM|Agg": {"push_reason": None}}}][:n_logged]
    docs.append({"_id": "2026-12-18", "zones_id": "old", "reaches": {"TSM|Agg": {"push_reason": None}}})
    coll = FindOnly(docs)
    monkeypatch.setattr(ST, "zone_colls", lambda db=None: {"state": coll, "latch": None})

    def _no_frames(*a, **k):
        raise AssertionError("bulk_cached_frames called by --from-log")
    monkeypatch.setattr(prices, "bulk_cached_frames", _no_frames)
    assert RR.main(["--from-log", "--boot", "50"]) == 0
    assert len(coll.calls) == 1 and coll.calls[0][0] == "find"
    assert set(coll.calls[0][2]) == {"reaches", "results", "zones_id", "scope"}
    out = capsys.readouterr().out
    assert f"too early — {n_logged} of {C.FORWARD_MIN_SESSIONS} sessions" in out
    assert RR.LOG_CAVEAT in out


def test_NEGATIVE_the_script_types_no_session_threshold():
    tree = ast.parse(Path(RR.__file__).read_text(encoding="utf-8"))
    kws = [k for n in ast.walk(tree) if isinstance(n, ast.Call) for k in n.keywords if k.arg == "min_sessions"]
    assert kws, "from_log is called with min_sessions="
    for k in kws:
        assert isinstance(k.value, ast.Attribute) and ast.unparse(k.value) == "C.FORWARD_MIN_SESSIONS"
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "from_log")
    assert not [d for d in fn.args.kw_defaults if d is not None]                # no default threshold either


# ── source pins ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_broadcast_and_the_push_mode_line_untouched():
    tree = ast.parse((ROOT / "long_term_list" / "zone_watch.py").read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    names |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert "send_to_all" not in names
    src = (ROOT / "long_term_list" / "constants.py").read_text(encoding="utf-8")
    assert re.search(r'^ZONE_PUSH_MODE = "live"  # Ajay 2026-11-12: "add an alert list', src, re.M)


def test_the_scope_check_sits_before_the_latch_in_the_push_loop():
    src = inspect.getsource(ZW._run)
    i_loop = src.index("if reason is None:")
    i_scope = src.index("if sym not in can_ring:", i_loop)
    assert i_scope < src.index("ST.latch(", i_loop) < src.index("sender(", i_loop)
