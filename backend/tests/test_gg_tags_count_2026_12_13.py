"""🅿️ on the 🩳 / 🅰️ names + the 🅿️ # + the 🅰️ page history (spec ptag rev 2 §3.0 / §3.2 / §4.2, package be-ptag,
2026-12-13).

Ajay 2026-12-13: "Can you add an A+ page in Gajjalas like SI.. Also can you check if our P tag has any good results?
Add P tag to SI and Past A+ too.. Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our
list for quite sometime I entered and exited that trade butit made good money at the end".

INFO ONLY — the # is never a sort, filter, gate, push, lane or Auto-Pilot input, and it is UNMEASURED.

Hermetic: every store is the package's own dict-backed `store.MemColl` (through a counting subclass); the real
`runner._real_db` / `serve._db`, `requests` and `orderflow.tape.fetch_trades` are BaseException refusers; the measured
🅿️ file is FROZEN here (`pm.measured` patched) so the golden never moves with the study's JSON. conftest assigns the
switch "off"; this file sets it "on" itself (one test turns it off on purpose).

Golden: tests/fixtures/gg_tags/tape_tags_count_payload_2026_12_13.json == the FE fixture
frontend/src/components/__fixtures__/gg_tape_tags_count_2026_12_13.json byte for byte — rewrite both ONLY on purpose
with GG_TAGS_GOLDEN_WRITE=1.
"""
from __future__ import annotations

import ast
import copy
import dataclasses
import inspect
import json
import logging
import math
import os
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
import requests

from chart_maps.gajjala import store as GST
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import pm as PM
from chart_maps.gg_tags import runner as R
from chart_maps.gg_tags import serve as SV
from chart_maps.gg_tags import store as S
from orderflow import tape as TP

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
GOLDEN = BACKEND / "tests" / "fixtures" / "gg_tags" / "tape_tags_count_payload_2026_12_13.json"
FE_FIXTURE = BACKEND.parent / "frontend" / "src" / "components" / "__fixtures__" / "gg_tape_tags_count_2026_12_13.json"
OLD_GOLDEN = BACKEND / "tests" / "fixtures" / "gg_tags" / "tape_tags_payload_2026_12_10.json"
OLD_FE = BACKEND.parent / "frontend" / "src" / "components" / "__fixtures__" / "gg_tape_tags_2026_12_10.json"
SERVE_SRC = Path(SV.__file__).read_text(encoding="utf-8")
RUNNER_SRC = Path(R.__file__).read_text(encoding="utf-8")

DAY = date(2026, 12, 11)                         # Fri — the 12-11 board session of the spec's probes
SISO = DAY.isoformat()
WIN = ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08",
       "2026-12-09", "2026-12-10", "2026-12-11"]
OUT_OF_WINDOW = "2026-11-27"                     # the 11th session back

# The quick read's JSON as of 2026-12-13 (backend/scripts/pm_rotation_quick_measured.json), FROZEN for the golden.
FROZEN = {"cut_pct": 25.0, "win_pct": 15.0, "window": {"from": "2026-10-15", "to": "2026-12-08"},
          "win15": {"hi_rate": 31.1, "lo_rate": 19.4, "diff": 11.7, "ci_lo": 5.7, "ci_hi": 17.5, "n_hi": 366,
                    "n_lo": 644, "placebo_p": 0.0285},
          "trade": {"won_pct": 46.2, "mean_r": -0.08},
          "dip": {"hi": {"median_dip_pct": -5.9, "stop_first_pct": 48.2},
                  "lo": {"median_dip_pct": -2.7, "stop_first_pct": 41.4},
                  "all": {"median_dip_pct": -4.1, "stop_first_pct": 44.7},
                  "diff": 6.8, "ci_lo": -4.6, "ci_hi": 20.1, "placebo_p": 0.3583}}


def et(h, m, day=DAY) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, tzinfo=ET)


NOW = et(10, 7)


class Refused(BaseException):
    """BaseException ON PURPOSE: no `except Exception` can swallow a live call."""


def _refuser(name):
    def f(*a, **k):
        raise Refused(f"{name} is refused in this test file")
    return f


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    monkeypatch.setattr(PM, "measured", lambda: copy.deepcopy(FROZEN))
    monkeypatch.setattr(R, "_real_db", _refuser("runner._real_db"))
    monkeypatch.setattr(R, "_store", lambda: SimpleNamespace(name="gg5-store-stub"))
    monkeypatch.setattr(SV, "_db", _refuser("serve._db"))
    monkeypatch.setattr(TP, "fetch_trades", _refuser("tape.fetch_trades"))
    monkeypatch.setattr(requests, "get", _refuser("requests.get"))
    monkeypatch.setattr(requests.Session, "request", _refuser("requests.Session.request"))
    from chart_maps.gajjala import run_1m
    monkeypatch.setattr(run_1m, "_popen", _refuser("run_1m._popen"))
    yield


# ── the counting store (the package's own MemColl) ──────────────────────────────────────────────────────────────────
class CountColl(S.MemColl):
    def __init__(self, raise_find_n=None, raise_distinct=False):
        super().__init__()
        self.calls: list = []
        self.raise_find_n, self.raise_distinct = raise_find_n, raise_distinct

    def find(self, q=None, projection=None):
        self.calls.append(("find", copy.deepcopy(q), dict(projection or {})))
        if self.raise_find_n is not None and sum(1 for c in self.calls if c[0] == "find") == self.raise_find_n:
            raise RuntimeError("find down")
        return super().find(q, projection)

    def find_one(self, q=None, projection=None):
        self.calls.append(("find_one", copy.deepcopy(q), None))
        return super().find_one(q, projection)

    def distinct(self, key, q=None):
        self.calls.append(("distinct", key, copy.deepcopy(q)))
        if self.raise_distinct:
            raise RuntimeError("distinct down")
        return super().distinct(key, q)


class CountDB:
    def __init__(self, **kw):
        self.colls = {C.COLL: CountColl(**kw), C.COLL_STATE: CountColl()}

    def __getitem__(self, name):
        if name not in self.colls:
            raise Refused(f"collection {name} is not this package's")
        return self.colls[name]

    def kinds(self, name=C.COLL) -> list:
        return [c[0] for c in self.colls[name].calls]


class NoDB:
    """Every read RAISES a BaseException — 'nothing is read' is proved, not assumed."""

    def __getitem__(self, name):
        raise Refused("db read")


def pmb(pct, volume=1_206_000.0, of="float", final=True, as_of=None):
    return {"pct": pct, "x": (pct / 100.0 if isinstance(pct, float) and math.isfinite(pct) and pct >= 99.5 else None),
            "volume": volume, "of": of, "float_text": "Float 3.0M", "float_as_of": "2026-12-11", "src": "pass",
            "as_of": as_of or et(9, 29), "final": final}


def put(db, iso, sym, pm=None, pm_why=None):
    d = {"_id": GST.key(iso, sym), "session": iso, "symbol": sym, "at": et(4, 1),
         "pm_at": et(9, 30), "on_board": True, "watch": False}
    if pm is not None:
        d["pm"] = pm
    if pm_why is not None:
        d["pm_why"] = pm_why
    db[C.COLL].docs[d["_id"]] = d


def pass_doc(db):
    db[C.COLL_STATE].docs[C.PASS_DOC_ID] = {"_id": C.PASS_DOC_ID, "at": et(10, 5), "session": SISO, "state": "ok",
                                            "names": 118, "capped": 0, "wall_s": 3.2}


def golden_db() -> CountDB:
    db = CountDB()
    for iso, pct in ((SISO, 0.26), ("2026-12-04", 1.1), ("2026-12-08", 3.4)):
        put(db, iso, "CABO", pmb(pct))                              # # 3, none at or over the cut — his CABO
    for iso, pct in ((SISO, 42.0), ("2026-12-09", 120.0)):
        put(db, iso, "AEHL", pmb(pct))                              # # 2, both at or over the cut
    put(db, SISO, "FEIM", pmb(12.0))                                # one session → no #
    put(db, SISO, "WHYONLY", pm_why="no_float")                     # no 🅿️ today → no # whatever the past
    for iso in ("2026-12-08", "2026-12-09", "2026-12-10"):
        put(db, iso, "WHYONLY", pmb(30.0))
    put(db, SISO, "BADPAST", pmb(30.0))                             # earlier docs the chip would NOT have printed
    put(db, "2026-12-10", "BADPAST", pmb(float("nan")))
    put(db, "2026-12-09", "BADPAST", pmb(30.0, volume=0.0))
    put(db, "2026-12-08", "BADPAST", pmb(30.0, of=""))
    put(db, "2026-12-07", "BADPAST", pm_why="no_volume")
    put(db, SISO, "OLDONE", pmb(5.0))                               # the other print is outside the window
    put(db, OUT_OF_WINDOW, "OLDONE", pmb(50.0))
    put(db, SISO, "XPAST", pmb(120.0))                              # "🅿️ ×1.2 #2"
    put(db, "2026-12-01", "XPAST", pmb(8.0))
    pass_doc(db)
    return db


GOLDEN_SYMS = "CABO,AEHL,FEIM,WHYONLY,BADPAST,OLDONE,XPAST,NODOC"


def build_golden() -> dict:
    return SV.payload(GOLDEN_SYMS, now=NOW, db=golden_db())


def served_strings(o) -> list:
    return list(SV.iter_strings(o))


# ── golden + parity ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_golden_count_payload():
    got = build_golden()
    text = json.dumps(got, ensure_ascii=False, indent=1) + "\n"
    if os.environ.get("GG_TAGS_GOLDEN_WRITE") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(text, encoding="utf-8")
        FE_FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FE_FIXTURE.write_text(text, encoding="utf-8")
    assert json.loads(json.dumps(got, allow_nan=False)) == json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_fe_fixture_is_the_backend_golden_byte_for_byte():
    assert FE_FIXTURE.read_bytes() == GOLDEN.read_bytes()


def test_the_12_10_golden_and_fe_fixture_are_unchanged_byte_for_byte():
    import hashlib
    assert hashlib.sha1(OLD_GOLDEN.read_bytes()).hexdigest() == OLD_SHA1
    assert hashlib.sha1(OLD_FE.read_bytes()).hexdigest() == OLD_FE_SHA1


OLD_SHA1 = "14a63512e79f1d936c97fb998312bad59f1c3366"        # base 706388e5 — must never move
OLD_FE_SHA1 = "8a5f429a808c578ea4ef4245b741cb041963940e"     # base 706388e5 — must never move


def test_golden_rows_read_as_designed():
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    rows = g["rows"]
    assert list(rows) == ["CABO", "AEHL", "FEIM", "WHYONLY", "BADPAST", "OLDONE", "XPAST"]   # NODOC: no doc, no row
    assert rows["CABO"]["pm"]["text"] == "🅿️ 0.3% #3" and rows["CABO"]["pm"]["count_over"] == 0
    assert rows["AEHL"]["pm"]["text"] == "🅿️ 42% #2" and rows["AEHL"]["pm"]["count_over"] == 2
    assert rows["XPAST"]["pm"]["text"] == "🅿️ ×1.2 #2"
    for sym in ("FEIM", "BADPAST", "OLDONE"):
        assert "#" not in rows[sym]["pm"]["text"] and not set(SV.COUNT_KEYS) & set(rows[sym]["pm"]), sym
    assert rows["WHYONLY"] == {"pm_why": SV.PM_WHY["no_float"]}


# ── the count on the chip ───────────────────────────────────────────────────────────────────────────────────────────
def test_count_three_of_four_sessions_on_file_today_last():
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    put(db, "2026-12-03", "AAA", pmb(12.0))
    put(db, "2026-12-08", "AAA", pmb(0.3))
    put(db, "2026-12-01", "ZZZ", pmb(5.0))                          # another name's doc puts 12-01 on file
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert blk["text"].endswith(" #3") and blk["text"] == "🅿️ 42% #3"
    assert blk["count"] == 3 and blk["count_text"] == "#3" and blk["count_of"] == 4
    assert blk["sessions"] == [{"date": "2026-12-03", "text": "12%"}, {"date": "2026-12-08", "text": "0.3%"},
                               {"date": SISO, "text": "42%"}]
    for s in (blk["title"], blk["lines"][-1]):
        assert "printed on 3 of the 4 sessions on file" in s
        assert "Thu 12-03 12%" in s and "Tue 12-08 0.3%" in s and "Fri 12-11 42%" in s
    assert blk["title"].startswith("Premarket volume 1.2M = 42% of float (Float 3.0M) · 🅿️ printed on 3 of the 4")


def test_the_count_line_is_last_and_the_pinned_lines_hold():
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    put(db, "2026-12-03", "AAA", pmb(12.0))
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    plain = SV._pm_block(pmb(42.0))
    assert blk["lines"][:-1] == plain["lines"]                       # head, second, the five measured lines
    assert blk["lines"][2:-1] == PM.measured_lines() and len(PM.measured_lines()) == 5
    assert blk["lines"][-1].startswith("🅿️ printed on 2 of the 2 sessions on file: Thu 12-03 12%, Fri 12-11 42%")
    assert blk["lines"][-1].endswith("Looked at: the last 10 sessions. " + C.TESTING_TEXT + " — the count is not measured.")
    assert "# counts every session the chip printed a number, whatever its size." in blk["lines"][-1]


def test_times_float_today_plus_one_earlier_is_x12_hash_2():
    db = CountDB()
    put(db, SISO, "BIG", pmb(120.0))
    put(db, "2026-12-02", "BIG", pmb(30.0))
    blk = SV.payload("BIG", now=NOW, db=db)["rows"]["BIG"]["pm"]
    assert blk["text"] == "🅿️ ×1.2 #2" and blk["sessions"][-1] == {"date": SISO, "text": "×1.2"}


def test_over_the_cut_reads_the_measured_cut_by_name(monkeypatch):
    db = CountDB()
    for iso, pct in (("2026-12-02", 0.3), ("2026-12-04", 12.0), (SISO, 42.0)):
        put(db, iso, "AAA", pmb(pct))
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert blk["count_over"] == 1
    for s in (blk["title"], blk["lines"][-1]):
        assert "; 1 of the 3 at or over the ⓘ's 25% cut" in s
    monkeypatch.setattr(PM, "measured", lambda: dict(FROZEN, cut_pct=10.0))
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert blk["count_over"] == 2 and "; 2 of the 3 at or over the ⓘ's 10% cut" in blk["title"]


def test_payload_reads_served_pass_one_history_find_one_distinct_whatever_the_names():
    for n in (1, 7, 40):
        db = CountDB()
        for i in range(n):
            put(db, SISO, f"N{i:02d}", pmb(10.0 + i))
            put(db, "2026-12-09", f"N{i:02d}", pmb(5.0))
        p = SV.payload(",".join(f"N{i:02d}" for i in range(n)), now=NOW, db=db)
        assert len(p["rows"]) == n and all(r["pm"]["count"] == 2 for r in p["rows"].values())
        assert db.kinds() == ["find", "find", "distinct"], n          # served, history, distinct
        assert db.kinds(C.COLL_STATE) == ["find_one"]                   # read_pass
        hist_q = db.colls[C.COLL].calls[1][1]["_id"]["$in"]
        assert not [i for i in hist_q if i.startswith(SISO)]            # today comes from the served doc
        assert db.colls[C.COLL].calls[1][2] == S.HISTORY_FIELDS
        assert db.colls[C.COLL].calls[2][2] == {"session": {"$in": WIN}}


# ── NEGATIVES on the chip ────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_pm_today_means_no_block_and_no_count_even_with_three_earlier_prints():
    db = golden_db()
    row = SV.payload("WHYONLY", now=NOW, db=db)["rows"]["WHYONLY"]
    assert row == {"pm_why": SV.PM_WHY["no_float"]} and "#" not in json.dumps(row, ensure_ascii=False)
    h = SV.page_history(DAY, ["WHYONLY"], db=golden_db())         # the page's count is anchored on the window
    assert h["by"]["WHYONLY"]["count"] == 3 and h["by"]["WHYONLY"]["count_text"] == "#3"


def test_NEGATIVE_earlier_pm_why_only_sessions_are_not_counted():
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    for iso in ("2026-12-02", "2026-12-03", "2026-12-04"):
        put(db, iso, "AAA", pm_why="no_float")
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert "#" not in blk["text"] and "count" not in blk


def test_NEGATIVE_one_session_serves_no_count_key_and_no_hash():
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert not set(SV.COUNT_KEYS) & set(blk) and "#" not in blk["text"]
    assert blk == SV._pm_block(pmb(42.0))                           # byte-for-byte today's block
    assert list(blk) == ["key", "text", "pct", "of", "final", "as_of_et", "title", "lines"]


def test_NEGATIVE_outside_the_window_or_another_symbol_is_not_counted():
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    put(db, OUT_OF_WINDOW, "AAA", pmb(50.0))                        # the 11th session back
    put(db, "2026-12-03", "AAB", pmb(50.0))                         # another symbol
    put(db, "2026-12-03", "aaa ", pmb(50.0))                        # not the stored spelling → another _id
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert "count" not in blk and "#" not in blk["text"]


@pytest.mark.parametrize("bad", [dict(pct=float("nan")), dict(pct=float("inf")), dict(pct=0.0), dict(pct=-3.0),
                                 dict(volume=0.0), dict(volume=float("nan")), dict(volume=None), dict(of=""),
                                 dict(of="  "), dict(of=None), dict(pct=True), dict(pct=None)])
def test_NEGATIVE_an_earlier_doc_the_chip_would_not_print_is_not_counted(bad):
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    p = pmb(30.0)
    p.update(bad)
    put(db, "2026-12-04", "AAA", p)
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert "count" not in blk and "#" not in blk["text"]
    assert SV._printable(p) is None and SV._pm_block(p) is None and SV.day_text(p) is None   # ONE print rule


def test_NEGATIVE_denominator_one_session_on_file_never_ten():
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    c = SV.count_of([{"date": SISO, "text": "42%", "pct": 42.0}], [SISO], 10)
    assert "printed on 1 of the 1 session on file" in c["head"] and "10 sessions on file" not in c["line"]
    assert c["count_text"] is None and c["m"] == 1
    h = SV.page_history(DAY, ["AAA"], db=db)
    assert h["on_file"] == [SISO] and h["by"]["AAA"]["summary"].startswith("🅿️ printed on 1 of the 1 session on file")
    assert "of the 10" not in h["by"]["AAA"]["summary"]


def test_NEGATIVE_a_window_session_with_no_doc_is_not_on_file_but_another_names_doc_puts_it_there():
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    put(db, "2026-12-09", "AAA", pmb(42.0))
    put(db, "2026-12-03", "OTHER", pmb(1.0))                        # 12-03: on file for every name
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert blk["count_of"] == 3                                     # 12-03, 12-09, 12-11 — never 10
    h = SV.page_history(DAY, ["AAA", "NONE"], db=db)
    assert h["on_file"] == ["2026-12-03", "2026-12-09", SISO]
    assert "2026-12-02" not in h["on_file"]
    assert h["by"]["NONE"] == {"days": {}, "count": 0, "count_text": None,
                               "summary": "no 🅿️ on the 3 sessions on file"}


@pytest.mark.parametrize("body", [{}, {"cut_pct": None}, {"cut_pct": float("nan")}, {"cut_pct": 0}, {"cut_pct": "x"},
                                  {"win_pct": 15.0}])
def test_NEGATIVE_no_measured_cut_drops_the_clause_and_the_count_still_prints(monkeypatch, body):
    monkeypatch.setattr(PM, "measured", lambda: dict(body))
    db = CountDB()
    put(db, SISO, "AAA", pmb(42.0))
    put(db, "2026-12-04", "AAA", pmb(30.0))
    blk = SV.payload("AAA", now=NOW, db=db)["rows"]["AAA"]["pm"]
    assert blk["text"] == "🅿️ 42% #2" and blk["count_over"] is None
    assert "at or over" not in blk["title"] and "at or over" not in blk["lines"][-1]


def test_NEGATIVE_a_raising_measured_read_drops_the_clause(monkeypatch):
    def boom():
        raise OSError("gone")
    monkeypatch.setattr(PM, "measured", boom)
    c = SV.count_of([{"date": SISO, "text": "42%", "pct": 42.0}, {"date": "2026-12-04", "text": "30%", "pct": 30.0}],
                    [SISO, "2026-12-04"], 10)
    assert c["over"] is None and c["over_text"] == "" and c["count_text"] == "#2"


def test_NEGATIVE_no_literal_cut_or_window_number_in_serve():
    nums = {n.value for n in ast.walk(ast.parse(SERVE_SRC)) if isinstance(n, ast.Constant)
            and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)}
    assert 25 not in nums and 25.0 not in nums
    assert "RUNNERS_KEEP_SESSIONS" in SERVE_SRC and "cut_pct" in SERVE_SRC


@pytest.mark.parametrize("which", ["find", "distinct"])
def test_NEGATIVE_a_raising_history_read_serves_rows_without_counts_with_one_log_line(caplog, which):
    db = CountDB(raise_find_n=2) if which == "find" else CountDB(raise_distinct=True)
    put(db, SISO, "AAA", pmb(42.0))
    put(db, "2026-12-04", "AAA", pmb(30.0))
    pass_doc(db)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gg_tags.serve"):
        p = SV.payload("AAA", now=NOW, db=db)
    assert p["state"] == "ok" and p["rows"]["AAA"]["pm"] == SV._pm_block(pmb(42.0))
    assert [r.getMessage() for r in caplog.records] == ["gg tape tags: pm count unavailable: RuntimeError"]


def test_NEGATIVE_no_name_with_a_pm_means_no_history_find_and_no_distinct():
    db = CountDB()
    put(db, SISO, "AAA", pm_why="no_float")
    put(db, SISO, "BBB", pmb(float("nan")))
    put(db, "2026-12-04", "AAA", pmb(30.0))
    p = SV.payload("AAA,BBB,CCC", now=NOW, db=db)
    assert set(p["rows"]) == {"AAA", "BBB"}
    assert db.kinds() == ["find"]                                   # the served find only


def test_NEGATIVE_served_bodies_are_strict_json_with_no_nan_none_words():
    p = build_golden()
    json.dumps(p, allow_nan=False)
    h = SV.page_history(DAY, ["CABO", "AEHL", "BADPAST", "WHYONLY", "NODOC"], db=golden_db())
    json.dumps(h, allow_nan=False)
    for s in served_strings(p) + served_strings(h):
        assert "NaN" not in s and "nan" not in s.split() and "None" not in s and "null" not in s, s


def test_NEGATIVE_the_count_is_info_only_serve_exports_no_sort_or_filter():
    names = [n for n, _ in inspect.getmembers(SV, inspect.isfunction) if n.startswith(("sort", "filter", "rank"))]
    assert names == []
    for word in ("sort_key", "def sort", "def filter", "def rank"):
        assert word not in SERVE_SRC


# ── page_history (the §3.0 seam) ────────────────────────────────────────────────────────────────────────────────────
SEAM_TOP = {"state", "keep", "on_file", "note", "by"}
SEAM_ROW = {"days", "count", "count_text", "summary"}


def test_page_history_shape_and_words():
    db = golden_db()
    h = SV.page_history(DAY, ["CABO", "AEHL", "FEIM", "WHYONLY", "BADPAST", "OLDONE", "NODOC"], db=db)
    assert set(h) == SEAM_TOP and tuple(SV.PAGE_KEYS) == ("state", "keep", "on_file", "note", "by")
    assert h["state"] == "ok" and h["keep"] == WC.RUNNERS_KEEP_SESSIONS == len(WIN)
    assert h["on_file"] == ["2026-12-01", "2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", SISO]
    assert h["note"] == ("🅿️ is on file for 7 of the last 10 sessions (since Tue 12-01) — an A+ day before that shows "
                         "\"not on file\".")
    assert set(h["by"]) == {"CABO", "AEHL", "FEIM", "WHYONLY", "BADPAST", "OLDONE", "NODOC"}
    for row in h["by"].values():
        assert set(row) == SEAM_ROW == set(SV.PAGE_ROW_KEYS)
    cabo = h["by"]["CABO"]
    assert cabo["days"] == {"2026-12-04": "1.1%", "2026-12-08": "3.4%", SISO: "0.3%"}
    assert cabo["count"] == 3 and cabo["count_text"] == "#3"
    assert cabo["summary"] == ("🅿️ #3 — printed on 3 of the 7 sessions on file: Fri 12-04 1.1%, Tue 12-08 3.4%, "
                               "Fri 12-11 0.3%; 0 of the 3 at or over the ⓘ's 25% cut")
    assert h["by"]["FEIM"]["count_text"] is None and h["by"]["FEIM"]["count"] == 1
    assert h["by"]["FEIM"]["summary"] == ("🅿️ printed on 1 of the 7 sessions on file: Fri 12-11 12%; 0 of the 1 at or "
                                          "over the ⓘ's 25% cut")
    assert h["by"]["AEHL"]["summary"].startswith("🅿️ #2 — printed on 2 of the 7") and \
        h["by"]["AEHL"]["summary"].endswith("; 2 of the 2 at or over the ⓘ's 25% cut")
    assert h["by"]["BADPAST"]["days"] == {SISO: "30%"} and h["by"]["BADPAST"]["count"] == 1
    assert h["by"]["OLDONE"]["days"] == {SISO: "5.0%"}              # the 11-27 print is outside the window
    assert h["by"]["NODOC"] == {"days": {}, "count": 0, "count_text": None,
                                "summary": "no 🅿️ on the 7 sessions on file"}


def test_page_history_reads_one_find_and_one_distinct_and_no_today_split():
    db = golden_db()
    SV.page_history(DAY, ["CABO", "AEHL", "FEIM"] * 30, db=db)
    assert db.kinds() == ["find", "distinct"] and db.kinds(C.COLL_STATE) == []
    ids = db.colls[C.COLL].calls[0][1]["_id"]["$in"]
    assert len(ids) == 3 * len(WIN) and GST.key(SISO, "CABO") in ids   # every window session from the store


def test_page_history_note_none_when_every_window_session_is_on_file():
    db = CountDB()
    for iso in WIN:
        put(db, iso, "ALL", pmb(2.0))
    h = SV.page_history(DAY, ["ALL"], db=db)
    assert h["note"] is None and h["by"]["ALL"]["count"] == 10 and h["by"]["ALL"]["count_text"] == "#10"


def test_NEGATIVE_page_history_switch_off_reads_nothing(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "off")
    monkeypatch.setattr(S, "pm_history", _refuser("store.pm_history"))
    monkeypatch.setattr(S, "sessions_on_file", _refuser("store.sessions_on_file"))
    monkeypatch.setattr(SV, "window_isos", _refuser("serve.window_isos"))
    for db in (NoDB(), None):
        h = SV.page_history(DAY, ["CABO"], db=db)
        assert h == {"state": "off", "keep": WC.RUNNERS_KEEP_SESSIONS, "on_file": [], "note": None, "by": {}}


@pytest.mark.parametrize("case", ["find_raises", "distinct_raises", "no_db", "broken"])
def test_NEGATIVE_page_history_a_raising_store_is_state_error_never_an_exception(caplog, monkeypatch, case):
    db = None                                                       # each case builds its own store: no state shared across runs
    if case == "broken":
        db = SimpleNamespace()                                      # not subscriptable → TypeError
    elif case == "no_db":
        def no_db():
            raise RuntimeError("no database")                       # the real accessor's answer when Mongo is down
        monkeypatch.setattr(SV, "_db", no_db)
    else:
        db = CountDB(raise_find_n=1) if case == "find_raises" else CountDB(raise_distinct=True)
        put(db, SISO, "CABO", pmb(1.0))
    with caplog.at_level(logging.WARNING, logger="chart_maps.gg_tags.serve"):
        h = SV.page_history(DAY, ["CABO"], db=db)
    assert h == {"state": "error", "keep": WC.RUNNERS_KEEP_SESSIONS, "on_file": [], "note": SV.PAGE_FAULT, "by": {}}
    assert len([r for r in caplog.records if "page history failed" in r.getMessage()]) == 1


def test_NEGATIVE_page_history_nothing_on_file_is_unfiled_and_every_summary_none():
    db = CountDB()
    put(db, OUT_OF_WINDOW, "CABO", pmb(30.0))
    h = SV.page_history(DAY, ["CABO", "AEHL"], db=db)
    assert h["state"] == "ok" and h["on_file"] == [] and h["note"] == "🅿️ is not on file for any of the last 10 sessions."
    assert all(r["summary"] is None and r["count"] == 0 and r["days"] == {} for r in h["by"].values())


def test_NEGATIVE_page_history_no_names_is_no_find():
    db = golden_db()
    h = SV.page_history(DAY, [], db=db)
    assert h["state"] == "ok" and h["by"] == {} and "find" not in db.kinds()
    h = SV.page_history(DAY, [None, 3, "  "], db=db)
    assert h["by"] == {} and "find" not in db.kinds()


def test_page_history_signature_is_the_frozen_seam():
    assert list(inspect.signature(SV.page_history).parameters) == ["session", "names", "db"]
    assert inspect.signature(SV.page_history).parameters["db"].default is None


def test_count_of_keys_and_none_when_empty():
    assert SV.count_of([], [SISO], 10) is None and SV.count_of(None, [], 10) is None
    c = SV.count_of([{"date": SISO, "text": "42%", "pct": 42.0}, {"date": "2026-12-04", "text": "3.0%", "pct": 3.0}],
                    [SISO, "2026-12-04"], 10)
    assert set(c) == {"n", "m", "over", "count_text", "head", "over_text", "line", "sessions"}
    assert c["sessions"] == [{"date": "2026-12-04", "text": "3.0%"}, {"date": SISO, "text": "42%"}]
    assert SV.COUNT_FROM == 2 and SV.COUNT_TEXT.format(n=3) == "#3" and "×" not in SV.COUNT_TEXT


# ── store readers ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_memcoll_distinct_with_and_without_a_query():
    c = S.MemColl()
    for i, (sess, sym) in enumerate([("a", "X"), ("b", "X"), ("a", "Y"), ("c", "Z")]):
        c.docs[i] = {"_id": i, "session": sess, "symbol": sym}
    c.docs[9] = {"_id": 9, "symbol": "NOSESS"}
    assert c.distinct("session") == ["a", "b", "c"]
    assert c.distinct("session", {"symbol": "X"}) == ["a", "b"]
    assert c.distinct("session", {"session": {"$in": ["b", "c", "q"]}}) == ["b", "c"]
    assert c.distinct("session", {"symbol": "NONE"}) == []


def test_sessions_on_file_on_memcoll_and_through_read_only_coll():
    db = CountDB()
    put(db, "2026-12-04", "A", pmb(1.0))
    put(db, OUT_OF_WINDOW, "A", pmb(1.0))
    put(db, SISO, "B", pm_why="no_float")                           # a pm_why-only doc still puts a session on file
    assert S.sessions_on_file(db, WIN) == ["2026-12-04", SISO]
    ro = S.ReadOnlyColl(db[C.COLL])
    assert ro.distinct("session", {"session": {"$in": WIN}}) == ["2026-12-04", SISO] or \
        sorted(ro.distinct("session", {"session": {"$in": WIN}})) == ["2026-12-04", SISO]
    with pytest.raises(PermissionError):
        ro.update_one({}, {})

    class Dict(dict):
        pass
    d = Dict({C.COLL: ro})
    assert S.sessions_on_file(d, WIN) == ["2026-12-04", SISO]
    calls = len(db.colls[C.COLL].calls)
    assert S.sessions_on_file(db, []) == [] and len(db.colls[C.COLL].calls) == calls     # no isos → no read


def test_pm_history_one_find_skips_pm_why_only_and_no_ids_is_no_find():
    db = golden_db()
    got = S.pm_history(db, ["2026-12-08", "2026-12-09", "2026-12-10"], ["WHYONLY", "BADPAST", "CABO"])
    assert db.kinds() == ["find"]
    assert set(got["WHYONLY"]) == {"2026-12-08", "2026-12-09", "2026-12-10"}
    assert set(got["BADPAST"]) == {"2026-12-08", "2026-12-09", "2026-12-10"}   # raw; the print test is serve's
    assert set(got["CABO"]) == {"2026-12-08"}
    assert db.colls[C.COLL].calls[0][2] == S.HISTORY_FIELDS
    n = len(db.kinds())
    assert S.pm_history(db, [], ["CABO"]) == {} and S.pm_history(db, [SISO], []) == {} and len(db.kinds()) == n
    got = S.pm_history(db, ["2026-12-07"], ["BADPAST"])             # pm_why only → skipped
    assert got == {}


def test_NEGATIVE_store_readers_raise_on_a_fault():
    with pytest.raises(RuntimeError):
        S.pm_history(CountDB(raise_find_n=1), [SISO], ["A"])
    with pytest.raises(RuntimeError):
        S.sessions_on_file(CountDB(raise_distinct=True), [SISO])


class FakeStore:
    def __init__(self, docs=None, none=False):
        self.c = CountColl()
        for d in docs or []:
            self.c.docs[d["_id"]] = d
        self.none = none

    def coll(self, name):
        assert name == GST.READS
        return None if self.none else self.c


def rdoc(sym, hsi=None, day=SISO):
    d = {"_id": GST.key(day, sym), "symbol": sym, "date": day, "ctx": {"rvol": {"rvol": 3.0}}}
    if hsi is not None:
        d["ctx"]["si_ssr"] = {"hsi_text": hsi, "lead": "x"}
    return d


def test_listed_today_is_one_projected_find_with_the_stored_hsi_flag():
    st = FakeStore([rdoc("AEHL", "🩳 SI 31% of float"), rdoc("FEIM", "🩳 x"), rdoc("PLAIN"), rdoc("BLANK", "  "),
                    rdoc("NUM", 3), rdoc("OLD", "🩳", day="2026-12-10"), {"_id": "bad", "date": SISO, "symbol": 5}])
    got = S.listed_today(st, DAY)
    assert sorted((d["symbol"], d["hsi"]) for d in got) == [("AEHL", True), ("BLANK", False), ("FEIM", True),
                                                           ("NUM", False), ("PLAIN", False)]
    assert [c[0] for c in st.c.calls] == ["find"] and st.c.calls[0][1] == {"date": SISO}
    assert st.c.calls[0][2] == S.LISTED_FIELDS == {"symbol": 1, "ctx.si_ssr.hsi_text": 1}


def test_NEGATIVE_listed_today_raises_on_no_handle():
    with pytest.raises(LookupError):
        S.listed_today(None, DAY)
    with pytest.raises(LookupError):
        S.listed_today(FakeStore(none=True), DAY)


# ── the pass list (names_for) ───────────────────────────────────────────────────────────────────────────────────────
def card(sym, state="triggered"):
    return {"_id": GST.key(SISO, sym), "symbol": sym, "date": SISO, "setups": {"bull_flag": {"state": state}}}


class Readers:
    def __init__(self, watch=(), carded=(), listed=(), aplus=(), listed_raises=False, aplus_raises=False,
                 floats=None, pass_body=None):
        self.watch, self.carded_docs = list(watch), list(carded)
        self.listed_docs, self.aplus_set = list(listed), set(aplus)
        self.listed_raises, self.aplus_raises = listed_raises, aplus_raises
        self.n = {"listed": 0, "aplus": 0}
        self.float_map = floats or {}
        self.pass_body = pass_body or {"premarket": {"pm_levels": {}}}

    def deps(self, pm=None) -> R.Deps:
        return R.Deps(clock=lambda: 1000.0, carded=lambda st, s: copy.deepcopy(self.carded_docs),
                      watch_names=lambda db, now: list(self.watch), tags=lambda *a: {},
                      floats=lambda *a: dict(self.float_map), pass_doc=lambda st: copy.deepcopy(self.pass_body),
                      tiles=lambda db, names: {}, pm=pm, listed=self.listed, aplus=self.aplus)

    def listed(self, st, session):
        self.n["listed"] += 1
        if self.listed_raises:
            raise RuntimeError("reads down")
        return copy.deepcopy(self.listed_docs)

    def aplus(self, session):
        self.n["aplus"] += 1
        if self.aplus_raises:
            raise RuntimeError("ledger down")
        return set(self.aplus_set)


def L(sym, hsi=False):
    return {"symbol": sym, "hsi": hsi}


def test_names_watch_carded_then_hsi_reads_then_past_aplus_reads_with_flags():
    rd = Readers(watch=["W1", "W2"], carded=[card("C2"), card("C1", "aplus")],
                 listed=[L("ZZH", True), L("AAH", True), L("C1", True), L("W1", True), L("RONLY"), L("PA2"),
                         L("PA1"), L("C2")],
                 aplus={"PA1", "PA2", "C2", "NOREAD", "AAH"})
    names, n_cut, flags = R.names_for(S.DryDB(), None, DAY, NOW, rd.deps())
    assert names == ["W1", "W2", "C1", "C2", "AAH", "ZZH", "PA1", "PA2"] and n_cut == 0
    for s in ("AAH", "ZZH", "PA1", "PA2"):
        assert flags[s] == {"on_board": False, "watch": False}
    assert flags["C1"] == {"on_board": True, "watch": False} and flags["W1"] == {"on_board": False, "watch": True}


def test_the_12_11_shape_116_plus_aehl_and_feim_is_118():
    carded = [card(f"C{i:03d}") for i in range(116)]
    listed = [L(f"C{i:03d}", i < 11) for i in range(116)] + [L("AEHL", True), L("FEIM", True)] + \
        [L(f"R{i:02d}") for i in range(45)]                       # read names that are neither 🩳 nor 🅰️
    rd = Readers(carded=carded, listed=listed, aplus={f"C{i:03d}" for i in range(100, 115)} | {"GONE1", "GONE2"})
    names, n_cut, _ = R.names_for(S.DryDB(), None, DAY, NOW, rd.deps())
    assert len(names) == 118 and n_cut == 0 and names[-2:] == ["AEHL", "FEIM"]
    assert not [s for s in names if s.startswith("R") or s.startswith("GONE")]


def test_NEGATIVE_a_read_name_neither_hsi_nor_past_aplus_is_not_added_nor_a_past_aplus_with_no_read():
    rd = Readers(listed=[L("PLAIN"), L("PA")], aplus={"PA", "NOREAD"})
    names, _n, _f = R.names_for(S.DryDB(), None, DAY, NOW, rd.deps())
    assert names == ["PA"]


def test_NEGATIVE_over_the_cap_the_added_names_are_cut_first(monkeypatch):
    monkeypatch.setattr(C, "MAX_NAMES", 4)
    rd = Readers(watch=["W1", "W2"], carded=[card("C1"), card("C2")], listed=[L("H1", True), L("PA")], aplus={"PA"})
    names, n_cut, _ = R.names_for(S.DryDB(), None, DAY, NOW, rd.deps())
    assert names == ["W1", "W2", "C1", "C2"] and n_cut == 2


def test_NEGATIVE_the_cap_is_unchanged():
    assert C.MAX_NAMES == 150 and "MAX_NAMES = TBK.CHARTMAPS_MAX_SYMBOLS" in \
        (Path(C.__file__).read_text(encoding="utf-8"))


def test_NEGATIVE_listed_raising_keeps_the_old_two_lists_one_log_line_and_never_calls_aplus(caplog):
    rd = Readers(watch=["W1"], carded=[card("C1")], listed_raises=True, aplus={"PA"})
    with caplog.at_level(logging.WARNING, logger="chart_maps.gg_tags.runner"):
        names, _n, _f = R.names_for(S.DryDB(), None, DAY, NOW, rd.deps())
    assert names == ["W1", "C1"] and rd.n == {"listed": 1, "aplus": 0}
    assert [r.getMessage() for r in caplog.records] == ["gg tape tags: listed names unavailable: RuntimeError"]


def test_NEGATIVE_listed_answering_nothing_never_calls_aplus():
    rd = Readers(watch=["W1"], listed=[], aplus={"PA"})
    names, _n, _f = R.names_for(S.DryDB(), None, DAY, NOW, rd.deps())
    assert names == ["W1"] and rd.n["aplus"] == 0


def test_NEGATIVE_aplus_raising_still_adds_the_hsi_names_with_one_log_line(caplog):
    rd = Readers(watch=["W1"], listed=[L("H1", True), L("PA")], aplus_raises=True)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gg_tags.runner"):
        names, _n, _f = R.names_for(S.DryDB(), None, DAY, NOW, rd.deps())
    assert names == ["W1", "H1"]
    assert [r.getMessage() for r in caplog.records] == ["gg tape tags: past A+ names unavailable: RuntimeError"]


def test_a_hsi_name_off_watch_and_uncarded_gets_its_stored_block_through_the_pm_step():
    pass_body = {"at": datetime(2026, 12, 11, 14, 31, tzinfo=timezone.utc),
                 "premarket": {"pm_levels": {"AEHL": {"volume": 300_000.0, "et_date": SISO}}}}
    rd = Readers(listed=[L("AEHL", True)], floats={"AEHL": {"shares": 1_000_000, "src": "float", "text": "Float 1.0M"}},
                 pass_body=pass_body)
    db = S.DryDB()
    out = R.run_pass(et(10, 5), db=db, deps=rd.deps())
    assert out["state"] == "ok" and out["names"] == 1 and out["pm"]["tagged"] == 1
    doc = db[C.COLL].docs[GST.key(SISO, "AEHL")]
    assert doc["pm"]["pct"] == pytest.approx(30.0) and doc["pm"]["src"] == "pass"
    assert doc["on_board"] is False and doc["watch"] is False


def test_aplus_names_makes_the_two_runseat_calls(monkeypatch):
    from chart_maps.gajjala_watch import runseat as RS
    from chart_maps.gajjala_watch import runtrack as RT
    seen = {}
    monkeypatch.setattr(RT, "_default_stores", lambda: {"gajjala": "S5"})

    def rings(dates, *, stores):
        seen["dates"], seen["stores"] = [d.isoformat() for d in dates], stores
        return [{"symbol": "CABO"}, {"symbol": "brk-b"}, {"symbol": None}, {"symbol": "CABO"}, "junk"]
    monkeypatch.setattr(RS, "aplus_rings", rings)
    assert R._aplus_names(DAY) == {"CABO", "BRK.B"}
    assert seen == {"dates": WIN, "stores": {"gajjala": "S5"}}


def test_NEGATIVE_aplus_names_raises_on_a_ledger_fault(monkeypatch):
    from chart_maps.gajjala_watch import runseat as RS
    from chart_maps.gajjala_watch import runtrack as RT
    monkeypatch.setattr(RT, "_default_stores", lambda: {})
    monkeypatch.setattr(RS, "aplus_rings", _raise_lookup)
    with pytest.raises(LookupError):
        R._aplus_names(DAY)


def _raise_lookup(*a, **k):
    raise LookupError("ledger")


def test_deps_defaults_are_the_real_readers():
    f = {x.name: x.default for x in dataclasses.fields(R.Deps)}
    assert f["listed"] is S.listed_today and f["aplus"] is R._aplus_names


# ── fences ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_runner_still_names_no_tape():
    for word in ("tape_read", "fetch_trades", "ThreadPoolExecutor", "_tape_step", "from orderflow", "import orderflow"):
        assert word not in RUNNER_SRC, word


def test_NEGATIVE_runseat_is_imported_at_call_time_only():
    for src in (SERVE_SRC, RUNNER_SRC):
        top = [n for n in ast.parse(src).body if isinstance(n, (ast.Import, ast.ImportFrom))]
        mods = {getattr(n, "module", None) or "" for n in top} | {a.name for n in top if isinstance(n, ast.Import)
                                                                   for a in n.names}
        assert not [m for m in mods if "runseat" in m or "runtrack" in m]


def test_NEGATIVE_testing_cap_ttl_and_the_five_measured_lines_are_unchanged():
    assert C.TESTING == frozenset(C.TAPE_KEYS) and "pm" not in C.TESTING
    assert C.TTL_DAYS == 14 and C.MAX_NAMES == 150
    lines = PM.measured_lines()
    assert len(lines) == 5 and lines[-1] == PM.LINE_POPULATION
    assert PM.LINE_POPULATION == ("Quick read on alerted names, today's float, premarket counted before the alert; this "
                                  "chip counts the whole premarket on every carded / Watch name. Not the frozen study.")


# ── the cut edge (review 2026-12-13 refix, HIS CALL) ─────────────────────────────────────────────────────────────────
# Kept: "over" compares the stored pct (2 decimals) with the ⓘ's cut, never the printed day words. At the rounding edge
# two days can both print "25%" with only one counted. Pinned so a switch to "compare what is printed" flips a test.
def test_cut_edge_two_days_print_25_and_only_the_one_at_25_counts():
    db = CountDB()
    put(db, "2026-12-10", "EDGE", pmb(24.6))
    put(db, SISO, "EDGE", pmb(24.996))
    blk = SV.payload("EDGE", now=NOW, db=db)["rows"]["EDGE"]["pm"]
    assert blk["text"] == "🅿️ 25% #2" and blk["count_over"] == 1
    assert "Thu 12-10 25%, Fri 12-11 25%; 1 of the 2 at or over the ⓘ's 25% cut" in blk["title"]


def test_NEGATIVE_cut_edge_under_the_cut_after_2_decimals_never_counts():
    db = CountDB()
    put(db, "2026-12-10", "EDGE", pmb(24.994))
    put(db, SISO, "EDGE", pmb(24.6))
    blk = SV.payload("EDGE", now=NOW, db=db)["rows"]["EDGE"]["pm"]
    assert blk["text"] == "🅿️ 25% #2" and blk["count_over"] == 0
    assert "; 0 of the 2 at or over the ⓘ's 25% cut" in blk["title"]


def test_NEGATIVE_count_of_never_reads_the_printed_words():
    c = SV.count_of([{"date": "2026-12-10", "text": "25%", "pct": 24.99},
                     {"date": SISO, "text": "25%", "pct": None}], [SISO], 10)
    assert c["n"] == 2 and c["over"] == 0
    c = SV.count_of([{"date": "2026-12-10", "text": "<0.1%", "pct": 25.0}, {"date": SISO, "text": "x", "pct": 30.0}],
                    [SISO], 10)
    assert c["over"] == 2
