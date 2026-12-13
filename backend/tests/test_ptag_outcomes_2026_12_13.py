"""🅿️ tag study — ptag_outcomes (design §3.5; WP-O, 2026-12-13). Hermetic: no Mongo, no network."""
from __future__ import annotations

import ast
import os
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from chart_maps.gajjala import divergence as DV
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala_watch import runseat as RSEAT
from scripts import pm_rotation_quick_2026_12_10 as PQ
from scripts import ptag_cohort as CO
from scripts import ptag_const as K
from scripts import ptag_outcomes as OC
from scripts import ptag_study as PS
from tests import ptag_fixture_2026_12_13 as FX

UTC = timezone.utc
ET = L.ET
CAL = CO.calendar(date(2026, 11, 2), date(2026, 12, 31))
IDX = CO.cal_index(CAL)


def test_net_pct_split_equals_house_costs_when_unsplit():
    for e in (0.5, 1.0, 2.37, 15.0):
        for X in (0.45, 1.2, 2.5, 30.0):
            assert OC.net_pct_split(e, X, X) == pytest.approx(DV.net_pct(X, e), abs=1e-12)


def test_factor_reverse_and_forward_split():
    rs = [{"execution_date": "2026-12-01", "split_from": 40, "split_to": 1}]
    assert OC.factor(rs, "2026-11-30") == pytest.approx(1 / 40)          # raw = adj / 40 before the split
    assert OC.factor(rs, "2026-12-01") == 1.0
    fw = [{"execution_date": "2026-12-01", "split_from": 1, "split_to": 2}]
    assert OC.factor(fw, "2026-11-30") == 2.0


def _panel(days, closes, highs=None, lows=None, opens=None):
    return {"d": list(days), "c": list(closes), "h": list(highs or closes), "l": list(lows or closes),
            "o": list(opens or closes), "v": [1.0] * len(days)}


def test_forward_returns_split_and_holiday():
    days = CAL[:8]
    P = {"A": _panel(days, [4.0, 4.4, 4.0, 4.8, 5.2, 4.0, 4.0, 4.4])}
    sp = {"A": {"splits": [{"execution_date": days[2], "split_from": 40, "split_to": 1}]}}
    nos = {"A": {"splits": []}}
    a = days[0]
    f = OC.forward(P, sp, "A", a, (1, 2, 5), days[-1], cal=CAL, cidx=IDX)
    g = OC.forward(P, nos, "A", a, (1, 2, 5), days[-1], cal=CAL, cidx=IDX)
    assert f[5]["ret_gross"] == g[5]["ret_gross"] == pytest.approx(0.0)
    assert f[5]["ret_net"] != g[5]["ret_net"]                # the exit side is priced as traded (after the split)
    assert f[2]["ret_gross"] == pytest.approx(0.0) and f[1]["ret_gross"] == pytest.approx(10.0)
    assert f[5]["runup"] == pytest.approx(30.0) and f[5]["dd"] == pytest.approx(0.0)
    assert f[5]["peak_day"] == days[4]
    th = CO.add_days(CAL, IDX, "2026-11-25", 1)
    assert th == "2026-11-27"                                  # a_k skips Thanksgiving


def test_forward_survivorship_and_not_due():
    days = CAL[:4]
    P = {"A": _panel(days[:2], [2.0, 2.2]), "B": _panel(days[:1], [2.0])}
    nos = {"A": {}, "B": {}}
    f = OC.forward(P, nos, "A", days[0], (1, 2, 5), days[3], cal=CAL, cidx=IDX)
    assert f[2]["fate"] == "stale_mark" and f[2]["ret_gross"] == pytest.approx(10.0)
    assert f[5]["due"] is False and f[5]["ret_gross"] is None and f[5]["ret_net"] is None
    g = OC.forward(P, nos, "B", days[0], (1,), days[3], cal=CAL, cidx=IDX)
    assert g[1]["fate"] == "gone" and g[1]["ret_gross"] == 0.0 and g[1]["ret_floor"] == -100.0
    h = OC.forward(P, nos, "A", days[3], (1,), days[3], cal=CAL, cidx=IDX)
    assert h["no_daily_anchor"] is True and h[1]["ret_gross"] is None
    for k in (1, 2):
        assert (f[k]["runup"] is None) == (f[k]["dd"] is None)


def _ring(**kw):
    r = {"id": "x", "date": "2026-12-01", "symbol": "A", "kind": "potential", "setup": "bf",
         "at_utc": datetime(2026, 12, 1, 10, 0, tzinfo=ET).astimezone(UTC).isoformat(), "trigger": 2.0,
         "stop": 1.9, "r_pct": 5.0, "plan": "ok", "thin": False}
    r.update(kw)
    return r


def _bars_tuples(day, rows):
    out = []
    for hh, mm, o, h, lo, c in rows:
        t = datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(UTC)
        out.append((t, o, h, lo, c))
    return out


BARS = _bars_tuples(date(2026, 12, 1), [(9, 50, 2.0, 2.05, 1.98, 2.02), (10, 5, 2.02, 2.31, 2.0, 2.3),
                                        (10, 6, 2.3, 2.35, 2.2, 2.25)])


def test_win15_is_the_run_engine():
    ro = OC.ring_outcome(_ring(), None, BARS)
    w = RSEAT.from_trigger(BARS, date(2026, 12, 1), OC.CO.aware(_ring()["at_utc"]), 2.0)
    assert ro["win15"] == w["passed"] is True and ro["triggered"] and not ro["graded"]


def test_r_on_a_stored_win_and_a_gap_stop():
    win = {"entry": "filled", "fill_px": 2.0, "target_px": 2.1, "outcome": "win", "close_pct": 1.0}
    ro = OC.ring_outcome(_ring(), win, BARS)
    assert ro["r_gross"] == pytest.approx(K.R_MULT)
    assert ro["r_net"] == pytest.approx(DV.net_pct(2.1, 2.0) / 100 * 2.0 / 0.1)
    assert ro["r_net"] < ro["r_gross"]
    gap = {"entry": "filled", "fill_px": 2.05, "target_px": 2.15, "outcome": "loss", "close_pct": -5.0}
    rl = OC.ring_outcome(_ring(), gap, BARS)
    assert rl["r_gross"] < -1 and rl["stop_out"] is True


def test_smaller_trades_trap_is_a_fact():
    """Same price, a tighter stop → the same cents cost more R (C5)."""
    gaps = []
    for stop, tgt in ((1.8, 2.2), (1.95, 2.05)):
        g = {"entry": "filled", "fill_px": 2.0, "target_px": tgt, "outcome": "win", "close_pct": 0.0}
        ro = OC.ring_outcome(_ring(stop=stop), g, BARS)
        gaps.append(ro["r_gross"] - ro["r_net"])
    assert gaps[1] > gaps[0]


def test_split_grade_and_unfilled_have_no_r():
    assert OC.ring_outcome(_ring(), {"reason": "split", "entry": None}, BARS)["split_grade"] is True
    ro = OC.ring_outcome(_ring(), {"reason": "split", "entry": None}, BARS)
    assert ro["r_net"] is None and ro["r_gross"] is None
    nf = OC.ring_outcome(_ring(), {"entry": "no_entry", "reason": "no_entry"}, BARS)
    assert nf["r_net"] is None and nf["filled"] is False
    assert OC.hold_arms(_ring(), nf, BARS, {}, {}, (1,), CAL[-1], cal=CAL, cidx=IDX) == {}


def test_hold_zero_is_the_stored_close():
    g = {"entry": "filled", "fill_px": 2.0, "target_px": 2.1, "outcome": "open", "close_pct": 3.5,
         "fill_t": datetime(2026, 12, 1, 10, 5, tzinfo=ET).astimezone(UTC).isoformat()}
    ro = OC.ring_outcome(_ring(stop=1.5), g, BARS)
    P = {"A": _panel(["2026-12-01", "2026-12-02"], [2.07, 2.2], lows=[2.0, 2.1])}
    ha = OC.hold_arms(_ring(stop=1.5), ro, BARS, P, {"A": {}}, (1,), "2026-12-02", cal=CAL, cidx=IDX)
    assert ha[0]["hold_gross"] == pytest.approx(3.5)
    assert ha[1]["hold_gross"] == pytest.approx((1.035 * 2.2 / 2.07 - 1) * 100)
    assert ha[1]["delta"] == pytest.approx(ha[1]["hold_net"] - ro["house_net"])


def test_quick_dump_round_trips_through_pq(tmp_path):
    out = str(tmp_path)
    d = date(2026, 12, 1)
    import pandas as pd
    from daytrading import data as DT
    idx = pd.DatetimeIndex([pd.Timestamp(datetime(2026, 12, 1, h, m, tzinfo=ET)).tz_convert("UTC").tz_localize(None)
                            for h, m in ((8, 0), (9, 31), (10, 30))])
    df = pd.DataFrame({"open": [1.0, 2.0, 2.0], "high": [1.0, 2.1, 2.5], "low": [1.0, 1.9, 2.0],
                       "close": [1.0, 2.0, 2.4], "volume": [500.0, 10.0, 10.0]}, index=idx)
    df["session"] = [DT._classify_session(t) for t in idx]
    CO.save_bars(out, "A", d.isoformat(), df)
    rings = [_ring(id="r1"), _ring(id="r2", setup="k"), _ring(id="r3", symbol="B")]
    grades = {"r1": {"same": {"outcome": "win"}}, "r2": {"same": {"outcome": "loss"}}, "r3": {"same": {}}}
    dp, fp = OC.quick_dump(out, rings, grades, {"A": 1000.0})
    wr, dr, tr = PQ.rows_from_dump(dp, fp)
    assert len(wr) == 1 and wr[0]["pmv"] == 500.0 and wr[0]["pmf"] == pytest.approx(0.5)
    assert len(tr) == 2 and {r["win"] for r in tr} == {True, False}


def test_outcomes_refuse_without_freeze_or_prereg(tmp_path):
    with pytest.raises(CO.FreezeError):
        OC.outcomes(str(tmp_path), "abc")
    Path(tmp_path, "freeze1.json").write_text("{}")
    with pytest.raises(CO.FreezeError):
        OC.outcomes(str(tmp_path), None)


def test_check_writes_integers_only_and_no_outcomes(tmp_path, monkeypatch):
    w = FX.world(n_sess=24, n_names=8)
    FX.install(w, monkeypatch)
    out = str(tmp_path)
    now = datetime(2026, 12, 13, 22, 0, tzinfo=UTC)
    fx = {"splits": lambda s, since: w.splits[s], "minutes": FX.fake_minutes(w.bars), "daily": lambda s, p: w.daily[s]}
    for st in ("cohort", "splits", "fill", "daily", "features", "floors"):
        assert PS.main(["--stage", st, "--out", out], now=now, db_factory=lambda: w.db, fetchers=fx,
                       pacer=FX.NoPacer()) == 0
    assert PS.main(["--stage", "outcomes", "--check", "--out", out], now=now) == 0
    assert not os.path.exists(os.path.join(out, "outcomes.jsonl"))
    body = CO.jload(os.path.join(out, "outcomes_check.json"))

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        else:
            assert isinstance(x, int) and not isinstance(x, bool), x
    walk(body)
    assert set(body["drops"]) == set(K.DROPS)
    assert PS.main(["--stage", "outcomes", "--prereg-commit", "h", "--out", out], now=now) == K.EXIT_FREEZE


def test_module_never_fetches():
    src = Path(OC.__file__).read_text(encoding="utf-8")
    names = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            names.add(n.module or "")
    assert not any(x.split(".")[0] in ("requests", "pymongo", "urllib3", "httpx") for x in names)
    assert "_fetch_massive" not in src and "fetch_splits_strict" not in src and "fetch_minutes" not in src
    assert np.isfinite(OC.net_pct_split(1.0, 1.0, 1.0))
