"""🅿️ tag study — ptag_cohort (design §3.3, §3.4, §3.4.1; WP-C, 2026-12-13). Hermetic: no Mongo, no network."""
from __future__ import annotations

import gzip
import json
import os
from datetime import date, datetime, time as dtime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps.gajjala import ledger as L
from chart_maps.gajjala_watch import runseat as RSEAT
from chart_maps.gg_tags import pm as PM
from daytrading import data as DT
from daytrading import indicators as IND
from scripts import ptag_cohort as CO
from scripts import ptag_const as K
from scripts import ptag_study as PS
from tests import ptag_fixture_2026_12_13 as FX

UTC = timezone.utc
ET = L.ET
D = date(2026, 12, 1)


def _bars(day, spec):
    """spec = [(hh, mm, volume)] → a minute-day dict (premarket / rth by the house clock)."""
    t, s = [], []
    for hh, mm, _v in spec:
        ts = pd.Timestamp(datetime.combine(day, dtime(hh, mm), tzinfo=ET)).tz_convert("UTC").tz_localize(None)
        t.append(ts.value)
        s.append(DT._classify_session(ts))
    n = len(spec)
    return {"t_ns": np.asarray(t, dtype=np.int64), "o": np.full(n, 2.0), "h": np.full(n, 2.1), "l": np.full(n, 1.9),
            "c": np.full(n, 2.0), "v": np.asarray([v for *_x, v in spec], dtype=float),
            "session": np.asarray(s, dtype=str)}


SPEC = [(4, 0, 100.0), (7, 30, 200.0), (8, 0, 300.0), (9, 29, 400.0), (9, 30, 5000.0), (10, 0, 6000.0)]


def test_pm_final_is_the_chips_engine_and_the_quick_mask():
    b = _bars(D, SPEC)
    got = CO.pm_final(b, D)
    assert got == IND.premarket_levels(CO.frame_of(b))["volume"] == 1000.0
    f = CO.frame_of(b)
    et = f.index.tz_localize("UTC").tz_convert("America/New_York")
    mask = (et.time >= DT.ET_PREMARKET_OPEN) & (et.time < DT.ET_RTH_OPEN)
    assert got == float(f["volume"][mask].sum())


def test_pm_asof_reads_only_closed_bars_before_T():
    b = _bars(D, SPEC)
    T = datetime.combine(D, dtime(8, 0, 30), tzinfo=ET)
    assert CO.pm_asof(b, D, T) == 300.0                     # 04:00 + 07:30; the 08:00 bar is not closed at 08:00:30
    poisoned = dict(b)
    poisoned["v"] = b["v"].copy()
    poisoned["v"][2] = 1e12                                 # the bar AT T
    assert CO.pm_asof(poisoned, D, T) == 300.0


def test_pct_of_equals_pm_block():
    pct, why = CO.pct_of("AAA", 500.0, 1000.0, D)
    blk, _ = PM.block("AAA", {"volume": 500.0, "src": "x", "as_of": None},
                      {"shares": 1000.0, "src": "float", "suspect": False, "text": None, "as_of": None},
                      datetime.combine(D, DT.ET_RTH_OPEN, tzinfo=ET))
    assert pct == blk["pct"] == 50.0 and why is None


@pytest.mark.parametrize("fl", [None, 0, -5, "x"])
def test_bad_float_is_no_float_never_a_zero_tag(fl):
    pct, why = CO.pct_of("AAA", 500.0, fl, D)
    assert pct is None and why == "no_float"


def test_no_premarket_is_no_volume():
    b = _bars(D, [(9, 30, 5000.0), (10, 0, 100.0)])
    assert CO.pm_final(b, D) is None
    pct, why = CO.pct_of("AAA", CO.pm_final(b, D), 1000.0, D)
    assert pct is None and why == "no_volume"


def test_counts_use_market_sessions_across_a_holiday():
    cal = CO.calendar(date(2026, 11, 16), date(2026, 12, 10))
    assert "2026-11-26" not in cal                           # Thanksgiving
    idx = CO.cal_index(cal)
    u = [{"symbol": "A", "date": "2026-11-16", "p_any": True, "p_hi": True, "unknown": False},
         {"symbol": "A", "date": "2026-11-30", "p_any": True, "p_hi": True, "unknown": False},
         {"symbol": "A", "date": "2026-12-01", "p_any": True, "p_hi": False, "unknown": False}]
    CO.counts(u, idx, K.LOOKBACK)
    assert idx["2026-11-30"] - idx["2026-11-16"] == K.LOOKBACK - 1      # 9 SESSIONS apart, 14 calendar days
    assert u[1]["n_hi"] == 2 and u[1]["n_list"] == 2
    assert u[2]["n_hi"] == 1 and u[2]["n_list"] == 2               # 11-16 is 10 sessions back from 12-01: outside
    assert u[0]["burn_in"] and not u[2]["burn_in"]


def test_first_lookback_minus_one_sessions_are_burn_in():
    cal = CO.calendar(date(2026, 10, 15), date(2026, 12, 10))
    idx = CO.cal_index(cal)
    us = [{"symbol": "A", "date": d, "p_any": False, "p_hi": False, "unknown": False} for d in cal[:K.LOOKBACK + 1]]
    CO.counts(us, idx, K.LOOKBACK)
    assert [u["burn_in"] for u in us] == [True] * (K.LOOKBACK - 1) + [False, False]


def test_unknown_prior_and_known_prior_hi():
    cal = CO.calendar(date(2026, 11, 2), date(2026, 11, 20))
    idx = CO.cal_index(cal)
    us = [{"symbol": "A", "date": cal[0], "p_any": False, "p_hi": False, "unknown": True},
          {"symbol": "A", "date": cal[1], "p_any": True, "p_hi": True, "unknown": False},
          {"symbol": "A", "date": cal[2], "p_any": True, "p_hi": True, "unknown": False}]
    CO.counts(us, idx, K.LOOKBACK)
    assert us[2]["unknown_prior"] == 1 and us[2]["known_prior_hi"] == 1 and us[2]["n_hi"] == 2


def test_play_day_after_close_is_next_market_day_half_day_included():
    seen = datetime(2026, 11, 27, 13, 30, tzinfo=ET)        # the day after Thanksgiving closes at 13:00
    assert RSEAT.play_day("2026-11-27", seen) == date(2026, 11, 30)
    assert RSEAT.play_day("2026-11-27", datetime(2026, 11, 27, 12, 0, tzinfo=ET)) == date(2026, 11, 27)


def test_scale_guard():
    now = datetime(2026, 12, 13, 22, 0, tzinfo=UTC)
    stamp = datetime(2026, 12, 2, 14, 0, tzinfo=UTC).isoformat()          # fetched 12-02
    rec = {"ok": True, "splits": [{"execution_date": "2026-12-02", "split_from": 40, "split_to": 1}]}
    assert CO.scale_of("2026-12-01", stamp, rec, now) == "split_rescaled"
    assert CO.scale_of("2026-12-02", stamp, rec, now) == "ok"             # ON the day
    later = {"ok": True, "splits": [{"execution_date": "2026-12-05", "split_from": 40, "split_to": 1}]}
    assert CO.scale_of("2026-12-01", stamp, later, now) == "ok"           # after fetched_on
    assert CO.scale_of("2026-12-01", None, later, now) == "split_rescaled"   # no stamp → widest window
    assert CO.scale_of("2026-12-01", stamp, {"ok": False, "splits": []}, now) == "split_unchecked"
    assert CO.scale_of("2026-12-01", stamp, None, now) == "split_unchecked"


def test_stride_is_never_the_first_n():
    syms = [f"S{i:03d}" for i in range(100)]
    got = CO.stride_symbols(syms, 10)
    assert len(got) == 10 and got != syms[:10] and got[1] == syms[10]
    assert CO.stride_symbols(syms, None) == syms


def test_floor_row_and_judge():
    units = [{"date": "d1", "cell": 0, "label": True, "symbol": "A"},
             {"date": "d1", "cell": 0, "label": False, "symbol": "B"},
             {"date": "d2", "cell": 0, "label": True, "symbol": "C"}]           # d2 holds one arm only
    assert CO.floor_row(units) == {"n1": 1, "n0": 1, "names1": 1, "names0": 1, "dates_contrib": 1}
    full = {"n1": K.MIN_N, "n0": K.MIN_N, "names1": K.MIN_N, "names0": K.MIN_N, "dates_contrib": K.MIN_DATES}
    cal = CO.calendar(date(2026, 11, 2), date(2027, 1, 30))
    idx = CO.cal_index(cal)
    assert CO.judge({"H1": full, "H2": full, "ALL": full}, "2026-12-11", cal, idx)["alive"]
    short = dict(full, dates_contrib=K.MIN_DATES - 1)
    j = CO.judge({"H1": full, "H2": full, "ALL": short}, "2026-12-11", cal, idx)
    assert not j["alive"] and j["failed"] == ["ALL.dates_contrib"] and j["testable_from"] == "2026-12-14"
    j2 = CO.judge({"H1": dict(full, names1=K.MIN_N - 1), "H2": full, "ALL": full}, "2026-12-11", cal, idx)
    assert not j2["alive"] and j2["testable_from"] is None and j2["short_by"] == {"H1.names1": 1}


def test_testable_from_skips_a_holiday():
    full = {"n1": K.MIN_N, "n0": K.MIN_N, "names1": K.MIN_N, "names0": K.MIN_N, "dates_contrib": K.MIN_DATES}
    cal = CO.calendar(date(2026, 11, 2), date(2027, 1, 30))
    j = CO.judge({"H1": full, "H2": full, "ALL": dict(full, dates_contrib=K.MIN_DATES - 1)}, "2026-11-25", cal,
                 CO.cal_index(cal))
    assert j["testable_from"] == "2026-11-27"


def test_g4_no_collection_literal():
    for f in K.PTAG_FILES:
        p = Path(CO.__file__).parent / f
        if p.exists():
            assert '"gajjala_tape_tags"' not in p.read_text(encoding="utf-8") and \
                "'gajjala_tape_tags'" not in p.read_text(encoding="utf-8")


# ── on the synthetic world ───────────────────────────────────────────────────────────────────────────────────────
NOW = datetime(2026, 12, 13, 22, 0, tzinfo=UTC)


def _blind(tmp_path, monkeypatch, w=None):
    w = w or FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    fx = {"splits": lambda s, since: w.splits[s], "minutes": FX.fake_minutes(w.bars), "daily": lambda s, p: w.daily[s]}
    for st in ("cohort", "splits", "fill", "daily", "features", "floors"):
        assert PS.main(["--stage", st, "--out", out], now=NOW, db_factory=lambda: w.db, fetchers=fx,
                       pacer=FX.NoPacer()) == K.EXIT_OK, st
    return out, w


def test_blind_stages_never_open_the_grades(tmp_path, monkeypatch):
    out, _w = _blind(tmp_path, monkeypatch)
    with open(os.path.join(out, "grades.json.gz"), "wb") as fh:
        fh.write(b"poison")
    CO.features(out, now=NOW)
    fl = CO.floors(out)
    assert fl["family_k"] == len(fl["live"])


def test_blind_stages_refuse_after_outcomes(tmp_path, monkeypatch):
    out, _w = _blind(tmp_path, monkeypatch)
    Path(out, "outcomes.jsonl").write_text("{}\n")
    with pytest.raises(CO.FreezeError):
        CO.features(out, now=NOW)
    with pytest.raises(CO.FreezeError):
        CO.floors(out)
    assert PS.main(["--stage", "features", "--out", out], now=NOW) == K.EXIT_FREEZE


def test_floors_reproduce_a_hand_count(tmp_path, monkeypatch):
    out, _w = _blind(tmp_path, monkeypatch)
    feats = CO.jsonl_read(os.path.join(out, "features.jsonl"))
    lists = CO.jload(os.path.join(out, "lists.json"))
    cal, idx = lists["cal"], CO.cal_index(lists["cal"])
    fl = CO.jload(os.path.join(out, "floors.json"))
    rs = [f for f in feats if f["type"] == "ring" and f["r1"] and f["pct_asof"] is not None and f["plan"] == "ok"
          and not f["thin"] and f["play_day"] <= lists["window"]["last_graded_same"]]
    by = {}
    for r in rs:
        by.setdefault(r["date"], []).append(r)
    contrib = [r for g in by.values() if any(x["p_hi_asof"] for x in g) and not all(x["p_hi_asof"] for x in g)
               for r in g]
    assert fl["cells"]["q1.trade"]["ALL"]["n1"] == sum(1 for r in contrib if r["p_hi_asof"])
    assert fl["cells"]["q1.trade"]["ALL"]["dates_contrib"] == len({r["date"] for r in contrib})
    assert all(fl["cells"][c]["ALL"]["n1"] == 0 for c in K.COUNT_CELLS)    # hi days never twice in a window
    del cal, idx


def test_split_rescaled_day_is_unknown(tmp_path, monkeypatch):
    w = FX.world(n_sess=24, n_names=8)
    sym = w.names[1]
    w.splits[sym] = [{"execution_date": "2026-10-16", "split_from": 40.0, "split_to": 1.0}]
    out, _ = _blind(tmp_path, monkeypatch, w)
    feats = CO.jsonl_read(os.path.join(out, "features.jsonl"))
    u = next(f for f in feats if f["type"] == "ld" and f["symbol"] == sym and f["date"] == "2026-10-15")
    assert u["scale"] == "split_rescaled" and u["pct"] is None and u["unknown"]
    g = CO.jload(os.path.join(out, "guards.json"))
    assert {"symbol": sym, "date": "2026-10-15"} in g["split_rescaled"]


def test_dropped_unknown_prior_splits_certain_from_undetermined():
    cal = CO.calendar(date(2026, 11, 2), date(2026, 12, 31))
    idx = CO.cal_index(cal)
    base = {"type": "ld", "p_hi": True, "burn_in": False, "anchor": cal[K.LOOKBACK], "symbol": "A"}
    feats = [dict(base, uid="a", unknown_prior=1, known_prior_hi=1),
             dict(base, uid="b", unknown_prior=2, known_prior_hi=0, symbol="B")]
    got = CO.dropped_unknown(feats, "q2.hi.ret", cal, idx, cal[-1], cal[-1])
    assert got == {"repeat_certain": 1, "undetermined": 1, "names": 2}


def test_float_flips_counts_a_planted_flip_in_h1_only(tmp_path):
    out = str(tmp_path)
    cal = CO.calendar(date(2026, 11, 2), date(2026, 11, 13))
    idx = CO.cal_index(cal)
    feats = [{"type": "ld", "symbol": "A", "date": cal[0], "pm_vol": 300.0, "p_any": True, "p_hi": True},
             {"type": "ld", "symbol": "B", "date": cal[-1], "pm_vol": 300.0, "p_any": True, "p_hi": True}]
    CO.jdump(os.path.join(out, "parity.json"), {"floats_today": {"A": 10_000.0, "B": 1000.0}})
    got = CO.float_flips(out, feats, idx)
    assert got["H1"]["flips"] == 1 and got["H1"]["from_hi"] == 1 and got["H2"]["flips"] == 0


def test_grades_round_trip(tmp_path):
    CO.write_grades(str(tmp_path), {"x": {"same": {"outcome": "win"}}})
    with gzip.open(os.path.join(str(tmp_path), "grades.json.gz"), "rt") as fh:
        assert json.load(fh)["x"]["same"]["outcome"] == "win"
    assert CO.read_grades(str(tmp_path))["x"]["same"]["outcome"] == "win"


def test_halves_embargo():
    cal = CO.calendar(date(2026, 11, 2), date(2026, 12, 31))
    idx = CO.cal_index(cal)
    hv = CO.halves_of(cal[:10], K.PRIMARY_K, idx)
    assert len(hv["H1"]) == 5 and hv["cut"] == cal[5]
    assert hv["embargoed"](cal[0])
    assert not CO.halves_of(cal[:10], 0, idx)["embargoed"](cal[4])
