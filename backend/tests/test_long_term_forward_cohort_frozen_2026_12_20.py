"""📅 Long Term — the weekly re-read on Pankaj's CURRENT zones, the forward study's cohort FROZEN (2026-12-20 spec
§3.7, wp-weekly).

Ajay 2026-12-20, verbatim: "match pankaj's new zones please from his app" · "this is his website"
(https://zonestrader.com).

What is pinned here:
- The forward study (`weekly._forward`) still reads the FROZEN 11-12 seed: base = the 109 saved names, headline = the
  74 screened names, the 🧭 group = the 40. No ZonesTrader-only name ever enters the base, a point, or an event.
- The weekly 🧭 zone line reads the CURRENT zones (`zonestrader.current`, cohort only): NVDA in C1 at 145–155, no Agg.
  Close and close date still come from the facts' 🧭 lookup (`facts.py` is frozen — [P2]).
- [C9] A zones-file fault does NOT fail the week: zone lines skipped, `sources.zones_file` recorded, the stage / sales
  digest and the forward point identical to a healthy week. A FROZEN-seed fault still fails the week.
"""
from __future__ import annotations

import ast
import inspect
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from long_term_list import constants as C
from long_term_list import forward as FW
from long_term_list import notices as N
from long_term_list import seed as SD
from long_term_list import store as ST
from long_term_list import weekly as WK
from long_term_list import words as W
from long_term_list import zonestrader as ZT
from rotation import backtest as RB
from tests.test_long_term_list_store import FakeColl
from tests.test_long_term_list_weekly import _pool, make_facts

ET = ZoneInfo("America/New_York")
PKG = Path(WK.__file__).resolve().parent
SEED_DOC = SD.load()
SAVED = SD.unique_names(SEED_DOC)
COHORT = list(SD.pankaj_entries(SEED_DOC))
FRI46 = datetime(2026, 11, 13, 16, 40, tzinfo=ET)
FRI47 = datetime(2026, 11, 20, 16, 40, tzinfo=ET)
FRI48 = datetime(2026, 11, 27, 16, 40, tzinfo=ET)
ZT_ONLY_PROBES = ("MU", "GLD", "ENPH")                                  # ZonesTrader names, never saved on 11-12


def _zt_only() -> set:
    return set(ZT.zone_entries(ZT.load(), SEED_DOC)) - set(SAVED)


def _one_row_file() -> dict:
    real = ZT.load()
    return {**real, "rows": list(real["rows"][:1])}


def _db():
    return {C.RUNS_COLL: FakeColl(C.RUNS_COLL), C.FORWARD_COLL: FakeColl(C.FORWARD_COLL),
            C.CLAIMS_COLL: FakeColl(C.CLAIMS_COLL)}


def _frame(days, open_px, close_px):
    return pd.DataFrame({"open": open_px, "close": close_px}, index=pd.to_datetime(days))


def _days(last):
    return [d for d in pd.bdate_range("2026-11-12", last).strftime("%Y-%m-%d") if d != "2026-11-26"]


def _frames(last, extra=()):
    """Benchmarks + three saved names + NVDA + the ZonesTrader-only probes (a frame for a name the study must NOT
    pick up)."""
    days = _days(last)
    n = len(days)
    fr = {C.BENCHMARK: _frame(days, [100.0] * n, [100.0 + i for i in range(n)]),
          C.BENCHMARK_ALT: _frame(days, [500.0] * n, [500.0] * n)}
    for i, s in enumerate(list(SAVED[:3]) + ["NVDA"] + list(extra)):
        fr[s] = _frame(days, [10.0 + i] * n, [11.0 + 2 * i] * n)
    return fr


def _facts(session, closes=None, stages=None):
    """The weekly suite's hand-built facts, with a close on chosen 🧭 names. The lookup still carries the 11-12 zones
    (as the frozen `facts.py` does) — a reader that took them would fail the NVDA pins below."""
    f = make_facts(session, stages=stages)
    lk = f["categories"][C.PANKAJ_KEY]["lookup"]
    for sym, px in (closes or {}).items():
        lk[sym]["values"]["close"] = px
        lk[sym]["values"]["close_date"] = session
    return f


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv(C.ENV_SWITCH, raising=False)
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    from long_term_list import push as PUSH
    monkeypatch.setattr(PUSH, "_wall_et", lambda: datetime(2026, 11, 13, 17, 0, tzinfo=ET))
    monkeypatch.setattr(PUSH, "_hook", lambda: None)

    def _no_sources(*a, **k):
        raise AssertionError("sources.load_all reached in a unit test")
    monkeypatch.setattr(WK, "_load_sources", _no_sources)


def _use_facts(monkeypatch, queue):
    box = list(queue)

    def _fake(src, saved, seed):                                         # the 3-positional shape every suite fakes
        return box.pop(0) if len(box) > 1 else box[0]
    monkeypatch.setattr(WK, "_build_facts", _fake)


def _build(monkeypatch, facts, now=FRI46, session="2026-11-13", week="2026-W46", db=None, frames=None):
    _use_facts(monkeypatch, [facts])
    src = {"frames": {"ok": True, "frames": frames}} if frames is not None else {}
    return WK._build(now, session, week, ST.colls(db or _db()), src, "test", lambda n: _pool(session))


def _ring_view(run):
    ev = [e for e in run["events"] if e["kind"] != "zone"]
    d = run["digest"]
    ringing = [i for i in d["items"] if i["kind"] in C.RING_KINDS]
    return ev, d["rings"], d["n_ring"], ringing


def _s2_name():
    return next(s for s in SAVED if (SD.load_baseline().get("flags") or {}).get(s, {}).get("last_stage2_on"))


# ── the forward study's cohort is the frozen 11-12 seed ──────────────────────────────────────────────────────────
def test_frozen_base_is_the_109_saved_names_and_no_zonestrader_name():
    assert set(ZT_ONLY_PROBES) <= _zt_only()                             # the probes ARE ZonesTrader-only names
    src = {"frames": {"ok": True, "frames": _frames("2026-11-20", extra=ZT_ONLY_PROBES)}}
    base, points, _ = WK._forward(src, SEED_DOC, [], "2026-11-20", "2026-W47", FRI47,
                                  lambda n: _pool("2026-11-20"))
    assert base is not None and base["session"] == "2026-11-13"
    held = list(base["prices"]) + list(base["no_base"])
    assert sorted(held) == sorted(SAVED) and len(held) == len(set(held)) == 109
    assert "NVDA" in base["prices"]
    zt_only = _zt_only()
    assert not zt_only & set(base["prices"])                              # NEG
    assert not zt_only & set(base["no_base"])                             # NEG
    assert [p["_id"] for p in points] == ["2026-W46", "2026-W47"]
    for p in points:
        assert not zt_only & set(p["per_symbol"])                         # NEG
        assert set(p["per_symbol"]) <= set(SAVED)


def test_headline_is_the_74_screened_and_the_pankaj_group_is_the_40(monkeypatch):
    seen = []
    real = FW.point

    def _spy(*a, **k):
        seen.append(k)
        return real(*a, **k)
    monkeypatch.setattr(FW, "point", _spy)
    src = {"frames": {"ok": True, "frames": _frames("2026-11-13", extra=ZT_ONLY_PROBES)}}
    _, points, _ = WK._forward(src, SEED_DOC, [], "2026-11-13", "2026-W46", FRI46,
                               lambda n: _pool("2026-11-13"))
    assert seen and points
    k = seen[0]
    assert list(k["headline"]) == SD.screened_names(SEED_DOC) and len(k["headline"]) == 74
    assert list(k["groups"][C.PANKAJ_KEY]) == COHORT and len(COHORT) == 40
    assert not set(k["groups"][C.PANKAJ_KEY]) & _zt_only()                # NEG
    p = points[0]
    want = [p["per_symbol"][s]["pct"] for s in COHORT if s in p["per_symbol"]]
    assert want and p["per_category"][C.PANKAJ_KEY] == pytest.approx(sum(want) / len(want))


def _stored_base():
    return {"_id": ST.BASE_ID, "session": "2026-11-13", "kind": C.FORWARD_BASE_KIND,
            "prices": {s: 10.0 for s in SAVED}, "no_base": [], "pool_prices": {}, "pool_no_base": []}


def test_points_from_a_stored_base_do_not_read_the_zones_file(monkeypatch):
    src = {"frames": {"ok": True, "frames": _frames("2026-11-27", extra=ZT_ONLY_PROBES)}}

    def _go():
        return WK._forward(src, SEED_DOC, [_stored_base()], "2026-11-27", "2026-W48", FRI48,
                           lambda n: _pool("2026-11-27"))
    nb, real_points, _ = _go()
    assert nb is None and len(real_points) == 3
    assert all(len(p["per_symbol"]) == 109 for p in real_points)
    one = _one_row_file()
    monkeypatch.setattr(ZT, "load", lambda *a, **k: one)
    assert _go()[1] == real_points                                        # one-row zones file: identical points

    def _boom(*a, **k):
        raise ZT.ZtSeedChanged("zones file unreadable (test)")
    monkeypatch.setattr(ZT, "load", _boom)
    assert _go()[1] == real_points                                        # NEG: a broken zones file never touches it


# ── the weekly zone line reads the CURRENT zones ─────────────────────────────────────────────────────────────────
def test_current_zones_are_the_cohort_only_with_his_new_nvda_ladder():
    pk, order, fault = WK._current_zones(SEED_DOC)
    assert fault is None
    assert sorted(pk) == sorted(COHORT) and len(pk) == 40
    assert not set(pk) & _zt_only()                                       # NEG: no ZonesTrader-only name
    z = pk["NVDA"]["zones"]
    assert tuple(z["C1"]) == (145.0, 155.0) and tuple(z["C2"]) == (110.0, 120.0) and tuple(z["C3"]) == (80.0, 90.0)
    assert tuple(z.get("Agg") or (None, None)) == (None, None)            # [C2] the replaced ladder's Agg is gone
    assert tuple(order) == tuple(ZT.zone_order(SEED_DOC))


def test_run_doc_nvda_zone_read_uses_145_155_and_no_agg(monkeypatch):
    out = _build(monkeypatch, _facts("2026-11-13", closes={"NVDA": 150.0}))["run"]
    assert len(out["names"]) == 109 and sorted(out["names"]) == sorted(SAVED)
    zr = out["names"]["NVDA"]["zone_read"]
    assert zr["in"] == ["C1"] and zr["close"] == 150.0
    assert zr["zones"]["C1"] == [145.0, 155.0]
    assert "Agg" not in zr["zones"]                                       # [C2]
    ev = [e for e in out["events"] if e["symbol"] == "NVDA" and e["kind"] == "zone"]
    assert len(ev) == 1 and "145–155" in ev[0]["text"] and "C1" in ev[0]["text"]
    assert ev[0]["rings"] is False
    assert "zones_file" not in out["sources"]                             # NEG: a healthy week adds no source line


@pytest.mark.parametrize("px", [192.0, 207.0])
def test_NEGATIVE_nvda_old_ladder_prices_read_in_no_zone(monkeypatch, px):
    out = _build(monkeypatch, _facts("2026-11-13", closes={"NVDA": px}))["run"]
    zr = out["names"]["NVDA"]["zone_read"]
    assert zr["in"] == []                                                 # 192 sat in the old C1, 207 in the old Agg
    assert set(zr["zones"]) == {"C1", "C2", "C3"}
    assert not [e for e in out["events"] if e["symbol"] == "NVDA" and e["kind"] == "zone"]


def test_a_relabelled_band_yields_at_most_a_neutral_zone_line():
    facts = _facts("2026-11-20", closes={"NVDA": 150.0})
    prev = {"names": {"NVDA": {"in": ["scan", "frames"], "legs": {},
                               "flags": {**(SD.load_baseline()["flags"]["NVDA"]), "zone_in": ["C3"]}}}}
    _, events = WK._names_and_events(facts, SEED_DOC, SD.load_baseline(), prev, "2026-11-20")
    nv = [e for e in events if e["symbol"] == "NVDA"]
    assert len(nv) <= 1 and all(e["kind"] == "zone" and e["rings"] is False for e in nv)
    d = N.digest(nv, {}, "2026-11-20")
    assert d["rings"] is False and d["n_ring"] == 0                       # NEG: never enters the digest's rings
    assert "zone" not in C.RING_KINDS


def test_NEGATIVE_no_event_for_a_zonestrader_only_name_and_rings_identical(monkeypatch):
    s2 = _s2_name()
    real = _build(monkeypatch, _facts("2026-11-13", closes={"NVDA": 150.0}, stages={s2: 3}))["run"]
    assert real["digest"]["rings"] is True                                # the stage_drop rings
    zt_only = _zt_only()
    assert {e["symbol"] for e in real["events"]} <= set(SAVED)
    assert not {e["symbol"] for e in real["events"]} & zt_only
    assert set(real["names"]) == set(SAVED)
    one = _one_row_file()
    monkeypatch.setattr(ZT, "load", lambda *a, **k: one)
    other = _build(monkeypatch, _facts("2026-11-13", closes={"NVDA": 150.0}, stages={s2: 3}))["run"]
    assert not {e["symbol"] for e in other["events"]} & zt_only
    _, r1, n1, i1 = _ring_view(real)
    _, r2, n2, i2 = _ring_view(other)
    assert (r1, n1, i1) == (r2, n2, i2)


# ── [C9] a zones-file fault does not fail the week ───────────────────────────────────────────────────────────────
def _fault_by_raise(monkeypatch):
    def _boom(*a, **k):
        raise ZT.ZtSeedChanged("zones file unreadable (test)")
    monkeypatch.setattr(ZT, "load", _boom)


def _fault_by_sha(monkeypatch):
    monkeypatch.setattr(C, "ZT_SEED_SHA256", "0" * 64)


@pytest.mark.parametrize("fault", [_fault_by_raise, _fault_by_sha], ids=["load_raises", "sha_mismatch"])
def test_a_zones_file_fault_skips_zone_lines_and_keeps_the_week(monkeypatch, fault):
    s2 = _s2_name()
    mk = lambda: _facts("2026-11-13", closes={"NVDA": 150.0}, stages={s2: 3})   # noqa: E731
    healthy = _build(monkeypatch, mk(), frames=_frames("2026-11-13"))
    assert any(e["kind"] == "zone" for e in healthy["run"]["events"])     # the healthy week has a zone line
    fault(monkeypatch)
    pk, order, why = WK._current_zones(SEED_DOC)
    assert pk == {} and tuple(order) == () and isinstance(why, str)
    bad = _build(monkeypatch, mk(), frames=_frames("2026-11-13"))
    run = bad["run"]
    assert len(run["names"]) == 109
    assert all(run["names"][s]["zone_read"] is None for s in COHORT)
    assert not [e for e in run["events"] if e["kind"] == "zone"]
    assert run["sources"]["zones_file"] == {"ok": False, "reason": W.ZONES_FILE_FAULT, "as_of": None, "n": 0}
    assert {k: v for k, v in run["sources"].items() if k != "zones_file"} == healthy["run"]["sources"]
    assert _ring_view(run) == _ring_view(healthy["run"])
    assert any(e["kind"] == "stage_drop" for e in run["events"])
    assert run["digest"]["n_zone"] == 0                                   # §6 #2: the title's zone count reads 0
    assert bad["points"] == healthy["points"] and bad["points"]           # the forward point is identical
    assert bad["base"] == healthy["base"]


def test_the_week_after_a_fault_week_carries_zone_in(monkeypatch):
    db, sent = _db(), []
    _use_facts(monkeypatch, [_facts(d, closes={"NVDA": 150.0}) for d in ("2026-11-13", "2026-11-20", "2026-11-27")])
    send = lambda **k: sent.append(k) or {"sent": 1, "failed": 0, "total_targets": 1}   # noqa: E731
    kw = {"db": db, "sources": {}, "pool_loader": lambda n: {}, "send": send}
    assert WK.run(FRI46, **kw)["ran"] is True
    w46 = db[C.RUNS_COLL].docs["2026-W46"]
    assert any(e["symbol"] == "NVDA" and e["kind"] == "zone" for e in w46["events"])
    assert w46["names"]["NVDA"]["flags"]["zone_in"] == ["C1"]
    with monkeypatch.context() as m:
        _fault_by_raise(m)
        assert WK.run(FRI47, **kw)["ran"] is True                          # the fault week RUNS
    w47 = db[C.RUNS_COLL].docs["2026-W47"]
    assert w47["names"]["NVDA"]["zone_read"] is None
    assert w47["names"]["NVDA"]["flags"]["zone_in"] == ["C1"]             # carried, not cleared
    assert "zones_file" in w47["sources"]
    assert WK.run(FRI48, **kw)["ran"] is True
    w48 = db[C.RUNS_COLL].docs["2026-W48"]
    assert w48["names"]["NVDA"]["zone_read"]["in"] == ["C1"]
    assert not [e for e in w48["events"] if e["kind"] == "zone"]          # NEG: no artefact after the fault week
    assert "zones_file" not in w48["sources"]


def test_NEGATIVE_a_frozen_seed_fault_still_fails_the_week(monkeypatch):
    _use_facts(monkeypatch, [_facts("2026-11-13")])

    def _boom(*a, **k):
        raise SD.SeedChanged("frozen seed changed (test)")
    monkeypatch.setattr(SD, "load", _boom)
    db = _db()
    out = WK.run(FRI46, db=db, sources={}, pool_loader=lambda n: {})
    assert out["ran"] is False and "frozen seed changed" in out["reason"]
    assert db[C.CLAIMS_COLL].docs["run:2026-W46"]["state"] == "failed"
    assert db[C.RUNS_COLL].docs == {}


def test_NEGATIVE_current_zones_catches_the_zones_file_fault_only(monkeypatch):
    def _frozen(*a, **k):
        raise SD.SeedChanged("frozen seed fault inside the reader (test)")
    monkeypatch.setattr(ZT, "current", _frozen)
    with pytest.raises(SD.SeedChanged):
        WK._current_zones(SEED_DOC)

    def _other(*a, **k):
        raise RuntimeError("not a zones-file fault")
    monkeypatch.setattr(ZT, "current", _other)
    with pytest.raises(RuntimeError):
        WK._current_zones(SEED_DOC)
    assert issubclass(ZT.ZtSeedChanged, SD.SeedChanged)


# ── [P2] facts.py frozen, the 3-positional _build_facts call, the study never reads the zones file ──────────────
def test_NEGATIVE_facts_py_does_not_read_the_current_zones():
    src = (PKG / "facts.py").read_text(encoding="utf-8")
    assert "zonestrader" not in src.lower() and "ZT." not in src


def _call_args(fn_name, callee):
    tree = ast.parse(inspect.getsource(getattr(WK, fn_name)).lstrip())
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            and n.func.id == callee]


def test_build_calls_build_facts_with_exactly_three_positional_arguments(monkeypatch):
    calls = _call_args("_build", "_build_facts")
    assert len(calls) == 1 and len(calls[0].args) == 3 and calls[0].keywords == []
    assert len(_call_args("_build", "_current_zones")) == 1               # read ONCE per week
    monkeypatch.setattr(WK, "_build_facts", lambda src, saved, seed: make_facts("2026-11-13"))
    out = WK._build(FRI46, "2026-11-13", "2026-W46", ST.colls(_db()), {}, "test", lambda n: {})
    assert len(out["run"]["names"]) == 109


def test_NEGATIVE_the_study_code_never_names_the_zones_file():
    assert "zonestrader" not in (PKG / "forward.py").read_text(encoding="utf-8").lower()
    body = inspect.getsource(WK._forward)
    assert "ZT." not in body and "zonestrader" not in body.lower()


def test_forward_constants_unchanged():
    assert C.FORWARD_BASE_KIND == "open"
    assert C.FORWARD_MIN_SESSIONS == RB.REBALANCE
    assert C.FORWARD_CI_PCT == 95.0
    assert C.FORWARD_BOOT_DRAWS == 2000
    assert C.FORWARD_PLACEBO_DRAWS == 1000
    assert C.FORWARD_RNG_SEED == 20261112
    assert FW.base_session(C.SAVED_ON) == "2026-11-13"
    assert C.SAVED_ON == "2026-11-12" and len(SAVED) == 109 and len(SD.screened_names(SEED_DOC)) == 74
