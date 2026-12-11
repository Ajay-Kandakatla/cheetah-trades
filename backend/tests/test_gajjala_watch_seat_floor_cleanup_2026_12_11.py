"""👀 the one-time seat floor cleanup (scripts/gajjala_watch_seat_floor_cleanup.py) — spec seat50 rev 2 §3–§4, WP
be-cleanup, 2026-12-11.

Ajay 2026-12-10 picked "Yes, 50¢ everywhere (Recommended)" — no automatic Watch seat for a name under $0.50; his own adds
stay. Ajay 2026-12-11 picked "Clear all 35 now (Recommended)" — reading A, the scanner's last stored price, one cleanup.

Hermetic (FakeColl / fake_store). NEGATIVES are the point: his own list is never written, held / no-price / no-doc
names are never cleared, the dry run writes nothing, a second --apply is a no-op, no engine re-seats a cleared name.
"""
from __future__ import annotations

import ast
import copy
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import promo_names as PN
from chart_maps.gajjala import scanner as SC
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import trader_names as TN
from chart_maps.gajjala_watch import allrules as RULES
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import eodwatch as EOD
from chart_maps.gajjala_watch import runseat as RS
from chart_maps.gajjala_watch import runtrack as RT
from chart_maps.gajjala_watch.store import _CAS_TRIES
from scripts import gajjala_watch_seat_floor_cleanup as M
from tests.test_gajjala_store import FakeColl, fake_store
from tests.test_gajjala_watch_runtrack_2026_11_26 import (RUN, WIN, Coll, day_run, frame, full_bars, run_night,
                                                           seams)  # noqa: F401  (seams: a fixture)

UTC = timezone.utc
SRC = Path(M.__file__).read_text()
NOW = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)            # Thu 10:00 ET — inside the 🚩 pass window
OUT = datetime(2026, 12, 10, 8, 30, tzinfo=UTC)            # 03:30 ET — before the window opens
SISO = "2026-12-10"
W = M.window(SISO)
D0, D1, D2 = W[-1], W[-2], W[-3]
B_ISO = D1                                                 # the eod engine's B (the market session before SISO)
T0 = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


# ── builders ─────────────────────────────────────────────────────────────────────────────────────────────────────
def scan(sym, iso, price, held=False):
    d = {"_id": f"{iso}|{sym}", "symbol": sym, "date": iso, "last": {} if price is None else {"price": price}}
    if held:
        d["held"] = True
    return d


def rules_e(sym, kind="si_ssr"):
    return {"symbol": sym, "kind": kind, "first_met_at": T0, "first_met_session": SISO, "last_met_at": T0,
            "last_met_session": SISO, "sessions": [SISO], "added_at": T0}


def eod_e(sym, session=SISO):
    return {"symbol": sym, "session": session, "seated_at": T0, "seated_et": "15:00", "kinds": ["demand"]}


def run_e(sym, run_day=D1):
    return {"symbol": sym, "rule": "day", "run_day": run_day, "first_run_day": run_day,
            "runs": [{"date": run_day, "rule": "day", "run_pct": 80.0}], "added_at": T0, "seated_session": SISO,
            "reading": RS.reading()}


def track(sym, rows, state="open"):
    return {"_id": f"{D2}|{sym}", "symbol": sym, "state": state,
            "sessions": [{"date": d, "close": c} for d, c in rows]}


RUNNERS = ["LOW", "NB", "MTEN", "FAMI", "AIFC", "HISN", "NOPX", "NODOC", "BRK.B", "OLDER", "NEWER", "HELDD", "OVER",
           "MID", "HIGH", "BONLY"]


def list_docs():
    return [
        {"_id": C.LIST_DOC_ID, "symbols": ["HISN", "OMH"], "added": {"HISN": T0}},
        {"_id": C.AUTO_DOC_ID, "session": SISO, "entries": [{"symbol": "NB"}], "rev": 3},
        {"_id": C.RULES_DOC_ID, "rev": 5, "entries": [rules_e("LOW"), rules_e("NB", "armed"), rules_e("INV")],
         "removed": [], "dismissed": [], RULES.BACKFILLED_KEY: [D1], "note": {"keep": [1, 2]}},
        {"_id": C.EOD_DOC_ID, "rev": 2, "entries": [eod_e("INV"), eod_e("INV", D1), eod_e("NB")], "removed": [],
         "dismissed": [], "judged": {B_ISO: {"at": T0, "n": 3}}},
        {"_id": C.RUNNERS_DOC_ID, "rev": 7, "entries": [run_e(s) for s in RUNNERS], "removed": [], "dismissed": [],
         "processed": {D1: {"reading": RS.reading(), "at": T0}}, "pending": [], "answers": {}, "not_seated": []},
    ]


def scan_docs():
    return [scan("LOW", D0, 0.49), scan("NB", D0, 1.20), scan("INV", D0, 0.11645), scan("MTEN", D2, 0.33),
            scan("FAMI", D0, 0.26), scan("AIFC", D2, 0.11), scan("HISN", D0, 0.20), scan("NOPX", D0, None),
            scan("BRK-B", D0, 0.20), scan("OLDER", D2, 0.80), scan("OLDER", D0, 0.30), scan("NEWER", D2, 0.30),
            scan("NEWER", D0, 0.80), scan("HELDD", D2, 0.80), scan("HELDD", D0, 0.20, held=True),
            scan("OVER", D0, 100.01), scan("MID", D0, 0.50), scan("HIGH", D0, 100.0), scan("BONLY", D2, 0.60)]


def track_docs():
    return [track("MTEN", [(D2, 0.31), (D1, 0.97)]),               # the MTEN shape: a newer close in band
            track("FAMI", [(D2, 0.38), (D1, 2.25)]),               # the FAMI shape: an in-band close OLDER than the scan
            track("AIFC", [(D1, 0.069)]),
            track("LOW", [(D1, float("nan"))]),                    # no finite close → no close
            {**track("LOW", [(D1, 0.90)], state="closed"), "_id": "old|LOW"},   # a closed record is never read
            track("BONLY", [(D1, 0.40)])]


class World:
    def __init__(self, lst=None, store=None, rt=None):
        self.lst = lst if lst is not None else FakeColl(list_docs())
        self.scan = FakeColl(scan_docs())
        self.store = store if store is not None else fake_store(**{ST.SCAN: self.scan})
        self.rt = rt if rt is not None else FakeColl(track_docs())
        self.db = {C.COLL_LIST: self.lst, C.COLL_TILES: FakeColl(), C.COLL_ALERTS: FakeColl(),
                   C.COLL_STATE: FakeColl(), C.COLL_RUNTRACK: self.rt}

    def run(self, now=NOW, **kw):
        return M.execute(now, db=self.db, store=self.store, track=self.rt, **kw)

    def writes(self) -> int:
        colls = [self.lst, self.rt] + [self.db[k] for k in (C.COLL_TILES, C.COLL_ALERTS, C.COLL_STATE)]
        colls += [c for c in getattr(self.store, "_injected", {}).values() if isinstance(c, FakeColl)]
        return sum(c.writes for c in colls)

    def doc(self, doc_id):
        return copy.deepcopy(self.lst.docs.get(doc_id))


def syms(entries):
    return sorted(e["symbol"] for e in entries)


def row(res, sym):
    return next(r for r in res["rows"] if r["symbol"] == sym)


# ── verdict edges ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("price,want", [(0.49, "clear"), (0.50, "in"), (100.0, "in"), (100.01, "clear")])
def test_verdict_edges_and_NEGATIVE_the_floor_itself_is_in(price, want):
    assert M.verdict(scan("X", D0, price), None) == want


@pytest.mark.parametrize("price", [0.0, 0.01, 0.1, 0.4999, 0.5, 0.5001, 1.0, 50.0, 99.99, 100.0, 100.0001, 500.0])
def test_verdict_in_equals_stored_in_band_on_a_grid(price):
    d = scan("X", D0, price)
    assert (M.verdict(d, None) == "in") == SC.stored_in_band(d)
    assert M.in_band(price) == SC.stored_in_band(d)


def test_verdict_follows_the_scan_min_price_when_monkeypatched(monkeypatch):
    assert M.verdict(scan("X", D0, 0.55), None) == "in"
    monkeypatch.setattr(GC, "SCAN_MIN_PRICE", 0.60)
    assert M.verdict(scan("X", D0, 0.55), None) == "clear"


def test_NEGATIVE_no_price_and_no_doc_verdicts():
    assert M.verdict(scan("X", D0, None), None) == "no_price"
    assert M.verdict({"symbol": "X", "date": D0}, (D1, 0.1)) == "no_price"
    assert M.verdict(None, (D1, 0.1)) == "no_doc"


# ── the reads ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_window_ends_at_the_session_and_follows_either_constant(monkeypatch):
    assert W[-1] == SISO and len(W) == C.RUNNERS_KEEP_SESSIONS + GC.STAY_LISTED_SESSIONS and W == sorted(W)
    monkeypatch.setattr(C, "RUNNERS_KEEP_SESSIONS", 3)
    assert len(M.window(SISO)) == 3 + GC.STAY_LISTED_SESSIONS and M.window(SISO)[-1] == SISO
    monkeypatch.setattr(GC, "STAY_LISTED_SESSIONS", 0)
    assert len(M.window(SISO)) == 3


class _Spy(FakeColl):
    def __init__(self, docs):
        super().__init__(docs)
        self.calls = []

    def find(self, q=None, projection=None):
        self.calls.append((copy.deepcopy(q), projection))
        return super().find(q, projection)


def test_exactly_one_projected_scan_find_and_one_runtrack_find():
    sp, rt = _Spy(scan_docs()), _Spy(track_docs())
    w = World(store=fake_store(**{ST.SCAN: sp}), rt=rt)
    w.run()
    assert len(sp.calls) == 1 and sp.calls[0][1] == M.SCAN_FIELDS and sp.calls[0][0] == {"date": {"$in": W}}
    assert len(rt.calls) == 1 and rt.calls[0][1] == M.TRACK_FIELDS and rt.calls[0][0] == {"state": RT.STATES[0]}


def test_newest_doc_wins_held_doc_ignored_and_fold():
    res = World().run()
    assert row(res, "OLDER")["verdict"] == "clear" and row(res, "OLDER")["date"] == D0
    assert row(res, "NEWER")["verdict"] == "in"                  # NEGATIVE: older under + newer in band → in
    assert row(res, "HELDD")["verdict"] == "in" and row(res, "HELDD")["date"] == D2   # the held doc is not read
    assert row(res, "BRK.B")["verdict"] == "clear" and row(res, "BRK.B")["price"] == 0.20   # BRK.B == BRK-B


def test_last_closes_reads_open_records_only_finite_closes_newest_row():
    lc = M.last_closes(FakeColl(track_docs()))
    assert lc["MTEN"] == (D1, 0.97) and lc["FAMI"] == (D1, 2.25) and "LOW" not in lc


# ── the plan ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_dry_run_table_and_NEGATIVE_it_writes_nothing():
    w = World()
    before = {k: w.doc(k) for k in w.lst.docs}
    res = w.run()
    assert res["error"] is None and res["applied"] is False and w.writes() == 0
    assert all(d["landed"] is None and d["removed"] == [] for d in res["docs"].values())
    assert {k: w.doc(k) for k in w.lst.docs} == before
    assert res["clear"] == ["AIFC", "BRK.B", "HISN", "INV", "LOW", "OLDER", "OVER"]
    assert res["held"] == ["FAMI", "MTEN"] and res["kept"] == []
    assert res["no_price"] == ["NOPX"] and res["no_doc"] == ["NODOC"] and res["auto_out"] == []
    assert res["b_only"] == ["BONLY"]                            # a newer close under the floor — NOT cleared
    assert res["seats"] == {C.AUTO_DOC_ID: 1, C.RULES_DOC_ID: 3, C.EOD_DOC_ID: 3, C.RUNNERS_DOC_ID: len(RUNNERS),
                            C.LIST_DOC_ID: 2}
    assert row(res, "INV")["docs"] == [C.RULES_DOC_ID, C.EOD_DOC_ID]
    assert M.EXIT[res["error"]] == 0
    txt = M.render(res)
    assert "DRY RUN" in txt and "CLEAR — leave (7)" in txt and "HELD" in txt and "bounce" not in txt.lower()


def test_NEGATIVE_no_price_and_no_doc_are_never_dropped():
    w = World()
    res = w.run(apply=True)
    left = syms(RS._entries(w.doc(C.RUNNERS_DOC_ID)))
    assert "NOPX" in left and "NODOC" in left and res["error"] is None


def test_held_names_stay_and_clear_drops_them():
    w = World()
    w.run(apply=True)
    left = syms(RS._entries(w.doc(C.RUNNERS_DOC_ID)))
    assert "MTEN" in left and "FAMI" in left                    # the MTEN and the FAMI shape
    w2 = World()
    res = w2.run(apply=True, clear=["MTEN"])
    left2 = syms(RS._entries(w2.doc(C.RUNNERS_DOC_ID)))
    assert "MTEN" not in left2 and "FAMI" in left2 and "MTEN" in res["clear"] and res["held"] == ["FAMI"]


@pytest.mark.parametrize("name", ["NB", "NOPX", "NODOC", "ZZZZ"])
def test_NEGATIVE_clear_of_an_in_band_or_unknown_name_is_bad_clear_and_writes_nothing(name):
    w = World()
    before = {k: w.doc(k) for k in w.lst.docs}
    res = w.run(apply=True, clear=["MTEN", name])
    assert res["error"] == "bad_clear" and M.EXIT[res["error"]] == 2 and w.writes() == 0
    assert res["applied"] is False and {k: w.doc(k) for k in w.lst.docs} == before


def test_keep_leaves_a_clear_name_untouched():
    w = World()
    res = w.run(apply=True, keep=["AIFC"])
    assert "AIFC" in syms(RS._entries(w.doc(C.RUNNERS_DOC_ID))) and res["kept"] == ["AIFC"]
    assert "AIFC" not in res["clear"]


def test_his_name_loses_the_automatic_entry_and_NEGATIVE_his_list_is_never_written():
    w = World()
    owner = w.doc(C.LIST_DOC_ID)
    res = w.run(apply=True)
    assert "HISN" not in syms(RS._entries(w.doc(C.RUNNERS_DOC_ID))) and row(res, "HISN")["his"] is True
    assert w.doc(C.LIST_DOC_ID) == owner
    w2 = World()
    res2 = w2.run(apply=True, keep_his=True)
    assert "HISN" in syms(RS._entries(w2.doc(C.RUNNERS_DOC_ID))) and res2["kept"] == ["HISN"]


# ── --apply ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_apply_drops_exactly_the_cleared_entries_and_stores_one_record_each(capsys):
    w = World()
    before = {k: w.doc(k) for k in w.lst.docs}
    res = w.run(apply=True)
    assert res["error"] is None and res["applied"] is True
    assert all(d["landed"] is True for d in res["docs"].values())
    rows = {r["symbol"]: r for r in res["rows"]}
    want = {C.RULES_DOC_ID: ["INV", "LOW"], C.EOD_DOC_ID: ["INV"],
            C.RUNNERS_DOC_ID: ["AIFC", "BRK.B", "HISN", "LOW", "OLDER", "OVER"]}
    engines = {C.RULES_DOC_ID: RULES._entries, C.EOD_DOC_ID: EOD._entries, C.RUNNERS_DOC_ID: RS._entries}
    for doc_id, gone in want.items():
        b, a = before[doc_id], w.doc(doc_id)
        assert sorted(res["docs"][doc_id]["removed"]) == gone
        assert syms(engines[doc_id](a)) == sorted(s for s in syms(engines[doc_id](b)) if s not in gone)
        recs = a["removed"]
        assert sorted(r["symbol"] for r in recs) == gone                      # ONE record per name
        for r in recs:
            assert r["reason"] == M.REASON and r["text"] == M.removal_text(rows[r["symbol"]])
            assert r["session"] == SISO
        assert a["rev"] == b["rev"] + 1 and a["by"] == M.BY
        rest = {"entries", "removed", "updated_at", "by", "rev"}
        assert {k: v for k, v in a.items() if k not in rest} == {k: v for k, v in b.items() if k not in rest}
    for r in w.doc(C.RUNNERS_DOC_ID)["removed"]:                 # the 📅 record keeps a deep copy of the entry
        pre = next(e for e in RS._entries(before[C.RUNNERS_DOC_ID]) if e["symbol"] == r["symbol"])
        assert r["entry"] == pre
    eod_rec = w.doc(C.EOD_DOC_ID)["removed"][0]
    assert eod_rec["at"] != SISO and eod_rec["session"] == SISO   # (sym, session, now, …) — never a date in `at`
    out = capsys.readouterr().out
    assert out.count("PREIMAGE ") == 2 + 2 + 6                    # every entry about to go (eod: both INV entries)
    for doc_id in (C.AUTO_DOC_ID, C.LIST_DOC_ID):
        assert w.doc(doc_id) == before[doc_id]                   # NEGATIVE: never written
    assert w.rt.writes == 0 and w.scan.writes == 0


def test_the_stored_text_builds_the_price_with_tab_px():
    w = World()
    w.run(apply=True)
    rec = next(r for r in w.doc(C.RULES_DOC_ID)["removed"] if r["symbol"] == "INV")
    want = M.TEXT.format(px=GT._px(0.11645), md=D0[5:], band=PN.SKIP_WORDS[M.REASON])
    assert rec["text"] == want and GT._px(0.11645) in rec["text"]


def test_NEGATIVE_a_second_apply_drops_nothing_and_writes_nothing():
    w = World()
    w.run(apply=True)
    after = {k: w.doc(k) for k in w.lst.docs}
    n = w.writes()
    res = w.run(apply=True)
    assert res["error"] is None and all(d["removed"] == [] and d["landed"] is True for d in res["docs"].values())
    assert w.writes() == n and {k: w.doc(k) for k in w.lst.docs} == after
    assert res["clear"] == []


class _Race(FakeColl):
    """Another writer lands between the tool's read and its compare-and-set on `doc_id`, `times` times."""

    def __init__(self, docs, doc_id, times):
        super().__init__(docs)
        self.doc_id, self.times = doc_id, times

    def update_one(self, q, upd, upsert=False):
        if q.get("_id") == self.doc_id and self.times > 0:
            self.times -= 1
            d = self.docs[self.doc_id]
            d["rev"] = d.get("rev", 0) + 1
            d["entries"].append(rules_e(f"NEW{self.times}", "armed"))
        return super().update_one(q, upd, upsert)


def test_compare_and_set_a_racing_write_is_reread_and_lands():
    w = World(lst=_Race(list_docs(), C.RULES_DOC_ID, 1))
    res = w.run(apply=True)
    a = w.doc(C.RULES_DOC_ID)
    assert res["docs"][C.RULES_DOC_ID]["landed"] is True and res["error"] is None
    assert syms(RULES._entries(a)) == ["NB", "NEW0"] and a["rev"] == 5 + 1 + 1


def test_NEGATIVE_lost_every_try_is_write_failed_exit_4_and_the_other_docs_still_land():
    w = World(lst=_Race(list_docs(), C.RULES_DOC_ID, _CAS_TRIES))
    res = w.run(apply=True)
    assert res["docs"][C.RULES_DOC_ID]["landed"] is False and res["error"] == "write_failed"
    assert M.EXIT[res["error"]] == 4
    assert res["docs"][C.EOD_DOC_ID]["landed"] is True and res["docs"][C.RUNNERS_DOC_ID]["landed"] is True
    assert "LOW" in syms(RULES._entries(w.doc(C.RULES_DOC_ID)))
    assert "LOW" not in syms(RS._entries(w.doc(C.RUNNERS_DOC_ID)))


# ── read faults / the window ─────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_scan_find_raises_or_no_handle_exit_3_zero_writes():
    w = World(store=fake_store(**{ST.SCAN: FakeColl(fail=True)}))
    res = w.run(apply=True)
    assert res["error"] == "scan_unreadable" and M.EXIT[res["error"]] == 3 and w.writes() == 0
    w2 = World(store=SimpleNamespace(coll=lambda name: None))
    res2 = w2.run(apply=True)
    assert res2["error"] == "scan_unreadable" and w2.writes() == 0


def test_NEGATIVE_runtrack_find_raises_or_no_handle_exit_3_zero_writes():
    w = World(rt=FakeColl(fail=True))
    res = w.run(apply=True)
    assert res["error"] == "record_unreadable" and M.EXIT[res["error"]] == 3 and w.writes() == 0
    w2 = World()
    del w2.db[C.COLL_RUNTRACK]
    res2 = M.execute(NOW, db=w2.db, store=w2.store, apply=True)
    assert res2["error"] == "record_unreadable" and w2.writes() == 0


def test_NEGATIVE_list_find_raises_exit_3():
    w = World(lst=FakeColl(fail=True))
    res = w.run(apply=True)
    assert res["error"] == "list_unreadable" and M.EXIT[res["error"]] == 3 and w.lst.writes == 0


def test_NEGATIVE_apply_outside_the_pass_window_exit_5_and_off_hours_lets_it_through():
    w = World()
    res = w.run(now=OUT, apply=True)
    assert res["error"] == "outside_window" and M.EXIT[res["error"]] == 5 and w.writes() == 0
    res2 = w.run(now=OUT, apply=True, off_hours=True)
    assert res2["error"] is None and res2["applied"] is True and w.writes() > 0


def test_main_exit_codes_and_flags(monkeypatch, capsys):
    w = World()
    real = M.execute
    monkeypatch.setattr(M, "execute", lambda now, **kw: real(NOW, db=w.db, store=w.store, track=w.rt, **kw))
    assert M.main([]) == 0 and w.writes() == 0                   # the default is a dry run
    assert M.main(["--apply", "--clear", "NB"]) == 2 and w.writes() == 0
    assert M.main(["--apply", "--keep", "AIFC,BRK-B", "--keep-his"]) == 0
    left = syms(RS._entries(w.doc(C.RUNNERS_DOC_ID)))
    assert {"AIFC", "BRK.B", "HISN"} <= set(left) and "LOW" not in left
    assert "error: None" in capsys.readouterr().out


def test_the_script_runs_piped():
    backend = Path(M.__file__).resolve().parents[1]
    with open(M.__file__, "rb") as fh:
        p = subprocess.run([sys.executable, "-", "--help"], stdin=fh, cwd=backend, capture_output=True, timeout=120,
                           env={"PATH": "/usr/bin:/bin", "MONGO_URL": "mongodb://mongo.disabled-in-tests.invalid:1",
                                "PYTHONDONTWRITEBYTECODE": "1"})
    assert p.returncode == 0, p.stderr.decode()[-800:]
    assert b"--apply" in p.stdout and b"--off-hours" in p.stdout


# ── the cleanup holds: the real engines do not bring a dropped name back ─────────────────────────────────────────
def test_NEGATIVE_no_engine_reseats_a_dropped_name_and_the_neighbour_stays():
    w = World()
    w.run(apply=True)
    cs = CO.colls(w.db)
    now = RULES._u(NOW)
    rdoc = w.doc(C.RULES_DOC_ID)
    _res, new = RULES._compute(rdoc, now, SISO, [], [], set(), {})
    assert syms(new["entries"]) == ["NB"]
    assert any(r["reason"] == M.REASON for r in new["removed"])  # the engine keeps the stored record
    edoc = w.doc(C.EOD_DOC_ID)
    _res, new = EOD._compute(edoc, now, SISO, B_ISO, None, set(), set())
    assert syms(new["entries"]) == ["NB"]
    sdoc = w.doc(C.RUNNERS_DOC_ID)
    _res, new = RS._apply(sdoc, now, SISO, {}, set(), [], RS._win_isos(SISO), {})
    left = syms(new["entries"])
    assert "LOW" not in left and "INV" not in left and "NB" in left and "MTEN" in left
    assert sum(r["reason"] == M.REASON for r in new["removed"]) == 6
    assert RULES.current_symbols(cs, SISO) == ["NB"]
    assert EOD.current_symbols(cs, SISO) == ["NB"]
    rs_now = RS.current_symbols(cs, SISO)
    assert "LOW" not in rs_now and "NB" in rs_now


# ── 📅 record [C7] ───────────────────────────────────────────────────────────────────────────────────────────────
def _runners_with(entries, removed=()):
    return {"_id": C.RUNNERS_DOC_ID, "rev": 1, "entries": list(entries), "removed": list(removed)}


def test_runtrack_an_out_of_band_record_yields_no_run_an_open_doc_runs_on_and_NEGATIVE_a_closed_doc_is_untouched(seams):
    from tests.test_gajjala_watch_runtrack_2026_11_26 import entry as rt_entry
    seats0 = _runners_with([rt_entry("DROP", day_run()), rt_entry("NB", day_run())])
    rec = Coll([{"_id": "2026-10-01|OLD", "symbol": "OLD", "run_day": "2026-10-01", "state": "closed",
                 "window": [], "sessions": [{"date": "2026-10-01", "close": 1.0}], "seat_end": None}])
    frames = {"DROP": frame(full_bars()), "NB": frame(full_bars())}
    run_night(RUN, rec, seats0, frames)
    closed0 = copy.deepcopy(rec.docs["2026-10-01|OLD"])
    lst = FakeColl([seats0])
    rows = {"DROP": {"price": 0.2, "date": RUN}}
    out = M.apply_doc({"list": lst}, C.RUNNERS_DOC_ID, {"DROP"}, rows, RULES._u(NOW), RUN)
    assert out == {"removed": ["DROP"], "landed": True}
    after = lst.docs[C.RUNNERS_DOC_ID]
    assert [r["reason"] for r in after["removed"]] == [M.REASON]
    runs = RT.seat_runs(after, WIN[1])
    assert [s["symbol"] for s in runs] == ["NB"]                  # no run from an out_of_band record
    assert RT.SEAT_REASONS == ("aged", "dismissed", "blocked")
    run_night(WIN[1], rec, after, frames)
    d = rec.docs[f"{RUN}|DROP"]
    assert d["state"] == "open" and len(d["sessions"]) == 2 and d["seat_end"] is None
    assert rec.docs["2026-10-01|OLD"] == closed0


# ── pins and the source ──────────────────────────────────────────────────────────────────────────────────────────
def test_pins_reason_and_the_reason_tuples():
    assert M.REASON in PN.SKIP_WORDS and M.REASON in TN.SKIP_TEXT
    assert M.REASON != "under_floor"
    assert C.RULES_REASONS == ("aged", "dismissed", "not_eligible", "rules_broken")
    assert C.EOD_REASONS == ("dismissed", "not_eligible", "aged")
    assert C.RUNNERS_SEAT_REASONS == ("aged", "dismissed", "blocked")
    assert M.WRITES == (C.RULES_DOC_ID, C.EOD_DOC_ID, C.RUNNERS_DOC_ID)
    assert set(M.READ_ONLY) == {C.LIST_DOC_ID, C.AUTO_DOC_ID} and not set(M.READ_ONLY) & set(M.WRITES)


def test_source_no_price_literal_one_band_test_no_direct_write_no_push_import_no_bounce():
    floats = [n.value for n in ast.walk(ast.parse(SRC)) if isinstance(n, ast.Constant) and isinstance(n.value, float)]
    assert floats == []                                          # no price is typed: no 0.5, no 100.0, no float at all
    code = "\n".join(l for l in SRC.splitlines() if not l.lstrip().startswith("#"))
    assert "stored_in_band(" in code and "AUTO._cas(" in code
    assert "update_one" not in code and "replace_one" not in code and "insert" not in code
    assert "delete_" not in code
    imports = [l for l in SRC.splitlines() if l.startswith(("import ", "from "))]
    for bad in ("push", "notif", "alert", "prices", "provider", "daytrading", "alpaca", "massive", "broker", "twilio"):
        assert not any(bad in l for l in imports), bad
    assert "bounce" not in SRC.lower()
