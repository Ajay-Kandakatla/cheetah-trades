"""🅿️ Premarket volume vs float — chart_maps/gg_tags/pm.py + backend/scripts/pm_rotation_quick_2026_12_10.py
(spec tapetags §3.3 / §4 be-pm, 2026-12-10).

Pins: the measured JSON == measure() re-run on the committed CSVs, field for field; the acceptance numbers once by value;
every ⓘ number comes from the JSON (none typed in pm.py); the population words [C6]; the volume sources (pass row, then
the Watch tile's "pre" bars of the session); the float through the card's own policy; the pm_text bands. NEGATIVES
throughout: no float, bad float, suspect float, wrong-date rows, after-hours bars, zero / NaN / inf volume, a missing
or malformed measured file, "0%" from any input.
"""
from __future__ import annotations

import copy
import json
import math
import pickle
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import pm as PM
from daytrading import data as DD
from scripts import pm_rotation_quick_2026_12_10 as Q

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
DAY = "2026-12-10"
NOW = datetime(2026, 12, 10, 10, 5, tzinfo=ET)
PASS_AT = datetime(2026, 12, 10, 15, 1, tzinfo=UTC)
TILE_AT = datetime(2026, 12, 10, 15, 2, tzinfo=UTC)
FLOAT = {"shares": 3_000_000, "src": "float", "text": "Float 3.0M", "as_of": "2026-12-09", "status": "ok",
         "refined": False, "suspect": False, "suspect_text": None}


@pytest.fixture(autouse=True)
def _fresh():
    PM.measured.cache_clear()
    yield
    PM.measured.cache_clear()


def _js() -> dict:
    return json.loads(Path(Q.OUT_JSON).read_text(encoding="utf-8"))


def _point(monkeypatch, tmp_path, obj) -> None:
    p = tmp_path / "pm_measured.json"
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")
    monkeypatch.setattr(PM, "MEASURED_PATH", p)
    PM.measured.cache_clear()


def _pass(sym="CODX", vol=1_200_000.0, et_date=DAY):
    return {"at": PASS_AT, "premarket": {"pm_levels": {sym: {"high": 1.3, "low": 1.0, "volume": vol,
                                                              "et_date": et_date, "bars": 120, "last": 1.2}}}}


def _bar(t, v, s="pre"):
    b = {"t": t, "o": 1.0, "h": 1.1, "l": 0.9, "c": 1.0, "v": v}
    if s is not None:
        b["s"] = s
    return b


def _tile(bars, session=DAY):
    return {"symbol": "CODX", "session": session, "loaded_at": TILE_AT, "frames": {"1m": {"bars": bars}}}


# ── the measured JSON ────────────────────────────────────────────────────────────────────────────────────────────────
def test_json_is_measure_rerun_on_the_committed_csvs_field_for_field():
    js = _js()
    m = Q.measure(*Q.read_rows(), seed=js["seed"], n_boot=js["n_boot"], n_perm=js["n_perm"])
    assert set(js) == set(m) | set(Q.META_KEYS)
    for k, v in m.items():
        assert js[k] == v, k
    assert js["by_cut"] == m["by_cut"] and js["win15"]["placebo_p"] == m["win15"]["placebo_p"]
    assert js["dip"]["placebo_p"] == m["dip"]["placebo_p"]
    assert js["notes"] == Q.notes(m)
    assert js["study"] == Q.STUDY and js["script"] == Q.SCRIPT


def test_acceptance_numbers_by_value_once():
    js = _js()
    w, d, t = js["win15"], js["dip"], js["trade"]
    assert (w["hi_rate"], w["lo_rate"], w["diff"], w["n_hi"], w["n_lo"]) == (31.1, 19.4, 11.7, 366, 644)
    assert (d["all"]["stop_first_pct"], d["all"]["median_dip_pct"], d["all"]["n"]) == (44.7, -4.1, 237)
    assert (d["hi"]["stop_first_pct"], d["hi"]["median_dip_pct"], d["hi"]["n"]) == (48.2, -5.9, 110)
    assert (d["lo"]["stop_first_pct"], d["lo"]["median_dip_pct"], d["lo"]["n"]) == (41.4, -2.7, 116)
    assert (t["won_pct"], t["mean_r"], t["n"]) == (46.2, -0.08, 301)
    assert Q.acceptance(js) == []


def test_acceptance_gate_catches_a_mismatch_negative():
    bad = copy.deepcopy(_js())
    bad["trade"]["won_pct"] = 46.7                       # the README's hand-pooled whole-premarket figure
    bad["trade"]["mean_r"] = -0.07
    got = {p for p, _, _ in Q.acceptance(bad)}
    assert got == {"trade.won_pct", "trade.mean_r"}


def test_json_population_fields_and_the_trade_basis_note():
    js = _js()
    assert js["population"] == "alerts with a trigger (win15, by_cut, dip); graded alerts only (trade)"   # review 2026-12-10
    assert js["pm_basis"] == "before_alert"
    assert js["float_basis"] == "today"
    assert js["cut_pct"] == Q.CUT_PCT and js["win_pct"] == Q.WIN_PCT
    note = " ".join(js["notes"])
    assert "BEFORE the alert" in note and "hand-pooled" in note and "WHOLE-premarket" in note


def test_ci_and_placebo_exist_for_both_differences():
    js = _js()
    for blk in (js["win15"], js["dip"]):
        for k in ("diff", "ci_lo", "ci_hi", "placebo_p"):
            assert isinstance(blk[k], (int, float)) and math.isfinite(blk[k]), k
        assert blk["ci_lo"] <= blk["diff"] <= blk["ci_hi"]
        assert 0 < blk["placebo_p"] <= 1


def test_by_cut_holds_exactly_the_two_neighbour_cuts():
    js = _js()
    assert set(js["by_cut"]) == {Q.cut_key(Q.CUT_PCT / 2), Q.cut_key(Q.CUT_PCT * 2)}
    for v in js["by_cut"].values():
        assert set(v) == {"hi_rate", "lo_rate", "diff", "ci_lo", "ci_hi", "n_hi", "n_lo", "placebo_p"}


def test_script_constants_equal_the_house_constants():
    assert Q.WIN_PCT == WC.RUNNERS_SEAT_APLUS_PCT              # the house +15% winner
    assert Q.PM_OPEN == DD.ET_PREMARKET_OPEN and Q.PM_CLOSE == DD.ET_RTH_OPEN
    assert Path(Q.OUT_JSON) == PM.MEASURED_PATH == Path(PM.BACKEND) / C.MEASURED_PM
    assert Q.SCRIPT.endswith(Path(Q.__file__).name)


def test_placebo_is_null_on_shuffled_labels_negative():
    rng = np.random.default_rng(1)
    ok = list(rng.integers(0, 2, 400).astype(float))
    hi = list(rng.integers(0, 2, 400).astype(bool))
    syms = [f"S{i}" for i in range(400)]                  # one row per name → the name-level shuffle = a row shuffle
    assert Q._placebo_p(syms, ok, hi, 3, 500) > 0.05
    ok2 = [1.0 if h else 0.0 for h in hi]                 # labels = outcome → the placebo never matches it
    assert Q._placebo_p(syms, ok2, hi, 3, 500) == pytest.approx(1 / 501, abs=1e-4)


def test_NEGATIVE_placebo_keeps_name_clustering_review_2026_12_10():
    """Review 2026-12-10: 20 names × 20 rows, label and outcome both constant WITHIN a name and unrelated across names.
    The row shuffle treats 400 rows as 400 independent draws and reads near the floor; the name-level shuffle sees only
    20 independent names and must read an order of magnitude weaker."""
    rng = np.random.default_rng(5)
    name_hi = rng.integers(0, 2, 20).astype(bool)
    name_ok = rng.integers(0, 2, 20).astype(float)
    syms, ok, hi = [], [], []
    for i in range(20):
        for _ in range(20):
            syms.append(f"N{i}"); ok.append(name_ok[i]); hi.append(bool(name_hi[i]))
    p_rows = Q._placebo_p([f"R{j}" for j in range(len(ok))], ok, hi, 3, 500)
    p_names = Q._placebo_p(syms, ok, hi, 3, 500)
    assert p_rows <= 2 / 501 and p_names >= 10 * p_rows


# ── the port (rows_from_dump) on a tiny synthetic dump ───────────────────────────────────────────────────────────────
def _frame(rows):
    idx = pd.DatetimeIndex([pd.Timestamp(t) for t, *_ in rows], name="ts_utc")
    return pd.DataFrame([dict(open=o, high=h, low=lo, close=c, volume=v) for _, o, h, lo, c, v in rows], index=idx)


def test_rows_from_dump_counts_premarket_before_the_alert_only(tmp_path):
    # 2026-12-08 is EST: 04:00 ET = 09:00 UTC, 09:30 ET = 14:30 UTC. Alert at 13:00 UTC (08:00 ET).
    f = _frame([
        ("2026-12-08 08:59", 1.0, 1.0, 1.0, 1.0, 999),       # 03:59 ET — before the premarket window
        ("2026-12-08 09:00", 1.0, 1.0, 1.0, 1.0, 100),       # 04:00 ET — counted
        ("2026-12-08 12:59", 1.0, 1.0, 1.0, 1.0, 200),       # 07:59 ET — counted
        ("2026-12-08 13:00", 1.0, 1.05, 0.95, 1.0, 5000),    # the alert minute — NOT counted (et < at)
        ("2026-12-08 14:00", 1.0, 1.25, 0.85, 1.2, 7000),    # premarket after the alert — NOT counted
        ("2026-12-08 15:00", 1.2, 1.30, 1.10, 1.2, 9000),    # RTH
    ])
    rows = [
        {"symbol": "AAA", "date": "2026-12-08", "kind": "aplus", "at_utc": "2026-12-08T13:00:00+00:00",
         "trigger": 1.0, "stop": 0.9, "result": "win"},
        {"symbol": "AAA", "date": "2026-12-08", "kind": "aplus", "at_utc": "2026-12-08T13:00:00+00:00",
         "trigger": 2.0, "stop": 1.8, "result": None},        # a worse run on the same name-day: the best is kept
        {"symbol": "AAA", "date": "2026-12-08", "kind": "aplus", "at_utc": None, "trigger": 1.0, "stop": 0.9,
         "result": "loss"},                                    # NEGATIVE no alert time → no row anywhere
        {"symbol": "BBB", "date": "2026-12-08", "kind": "aplus", "at_utc": "2026-12-08T13:00:00+00:00",
         "trigger": 1.0, "stop": 0.9, "result": "loss"},       # NEGATIVE no frame → no row
    ]
    dump, floats = tmp_path / "dump.pkl", tmp_path / "floats.pkl"
    dump.write_bytes(pickle.dumps({"rows": rows, "frames": {"AAA|2026-12-08": f}}))
    floats.write_bytes(pickle.dumps({"AAA": {"float_shares": 1000}}))
    win, dip, trade = Q.rows_from_dump(dump, floats)
    assert len(win) == 1 and win[0]["pmv"] == 300.0 and win[0]["pmf"] == pytest.approx(0.3)
    assert win[0]["best"] == pytest.approx(30.0)
    assert len(dip) == 1 and dip[0]["stopped_first"] is True and dip[0]["peak"] == pytest.approx(30.0)
    assert [t["win"] for t in trade] == [True] and trade[0]["pmb"] == 300.0


def test_rows_round_trip_through_the_csv(tmp_path):
    rows = [{"sym": "A", "date": DAY, "kind": None, "win": True, "pmb": 12.5, "flt": None, "pmf": None},
            {"sym": "B", "date": DAY, "kind": "aplus", "win": False, "pmb": 0.1 + 0.2, "flt": 3.0, "pmf": 0.1}]
    p = tmp_path / "t.csv"
    Q.write_rows(p, rows, Q.TRADE_FIELDS)
    assert Q.read_rows_csv(p) == rows


# ── measured_lines ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_lines_follow_the_json_and_pm_py_types_no_measured_digit(monkeypatch, tmp_path):
    src = Path(PM.__file__).read_text(encoding="utf-8")
    for digits in ("31.1", "19.4", "11.7", "46.2", "44.7", "48.2", "41.4"):
        assert digits not in src, digits
    real = PM.measured_lines()
    assert len(real) == 5 and "31.1%" in real[0] and "46.2% won" in real[1]
    mut = copy.deepcopy(_js())
    mut["win15"].update(hi_rate=77.7, lo_rate=11.1, diff=66.6, ci_lo=55.5, ci_hi=88.8, placebo_p=0.0123, n_hi=9, n_lo=8)
    mut["trade"].update(won_pct=12.3, mean_r=-0.45)
    mut["dip"]["hi"]["median_dip_pct"] = -9.8
    mut["dip"]["lo"]["median_dip_pct"] = -1.2
    mut["dip"].update(diff=-3.3, ci_lo=-7.7, ci_hi=2.2, placebo_p=0.4321)
    mut["dip"]["all"]["stop_first_pct"] = 33.3
    mut["cut_pct"] = 40
    mut["window"] = {"from": "2026-01-02", "to": "2026-03-04"}
    _point(monkeypatch, tmp_path, mut)
    got = PM.measured_lines()
    assert got != real and len(got) == 5
    assert all(x in got[0] for x in ("77.7%", "11.1%", "+66.6 pts", "CI +55.5 to +88.8", "placebo p 0.0123",
                                     "9 vs 8 name-days", "2026-01-02 → 2026-03-04", "≥ 40% of float"))
    assert "12.3% won" in got[1] and "-0.45R" in got[1]
    assert "-9.8%" in got[2] and "-1.2%" in got[2] and "under 40%" in got[2]
    assert all(x in got[3] for x in ("33.3%", "-3.3 pts", "CI -7.7 to +2.2", "placebo p 0.4321"))


def test_c6_wording():
    js = _js()
    lines = PM.measured_lines()
    assert "Of alerted names" in lines[0] and "BEFORE the alert" in lines[0] and "placebo p" in lines[0]
    assert str(js["dip"]["hi"]["median_dip_pct"]) in lines[2] and str(js["dip"]["lo"]["median_dip_pct"]) in lines[2]
    d = js["dip"]
    for v in (d["all"]["stop_first_pct"], d["hi"]["stop_first_pct"], d["lo"]["stop_first_pct"], d["placebo_p"]):
        assert str(v) in lines[3]
    assert f"{d['diff']:+}" in lines[3] and f"CI {d['ci_lo']:+} to {d['ci_hi']:+}" in lines[3]
    assert "alerted names" in lines[4] and "premarket counted before the alert" in lines[4]
    assert "today's float" in lines[4] and "Not the frozen study" in lines[4]
    joined = "\n".join(lines)
    assert "Nothing measured predicts it" not in joined                     # NEGATIVE
    for v in js["by_cut"].values():                                         # NEGATIVE the neighbour cuts print nowhere
        assert f"{v['hi_rate']}%" not in joined and f"{v['lo_rate']}%" not in joined


def test_lines_empty_when_the_file_is_missing_but_the_block_still_prints(monkeypatch, tmp_path):
    monkeypatch.setattr(PM, "MEASURED_PATH", tmp_path / "absent.json")
    PM.measured.cache_clear()
    assert PM.measured() == {} and PM.measured_lines() == []
    blk, why = PM.block("CODX", {"volume": 1_200_000.0, "src": "pass", "as_of": PASS_AT}, FLOAT, NOW)
    assert why is None and blk["pct"] == pytest.approx(40.0)


@pytest.mark.parametrize("body", ["{not json", "[1, 2]", json.dumps({"win15": {}})])
def test_lines_empty_on_a_malformed_file_negative(monkeypatch, tmp_path, body):
    _point(monkeypatch, tmp_path, body)
    assert PM.measured_lines() == []


# ── pm_volume ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_volume_from_the_pass_row_first():
    tile = _tile([_bar(f"{DAY} 08:00", 5.0)])
    got = PM.pm_volume("codx", DAY, _pass(), tile)
    assert got == {"volume": 1_200_000.0, "src": "pass", "as_of": PASS_AT}


def test_volume_from_the_tile_when_no_pass_row():
    bars = [_bar(f"{DAY} 04:00", 100.0), _bar(f"{DAY} 09:29", 250.0),
            _bar(f"{DAY} 09:30", 9e6, s=None),                    # NEGATIVE RTH bar (no s) — not counted
            _bar(f"{DAY} 16:01", 7e6, s="ah"),                    # NEGATIVE after hours — not counted
            _bar("2026-12-09 08:00", 8e6),                        # NEGATIVE another date — not counted
            _bar(f"{DAY} 08:01", float("nan")),                   # NEGATIVE a NaN bar adds nothing
            _bar(f"{DAY} 08:02", None)]
    got = PM.pm_volume("CODX", DAY, {"at": PASS_AT, "premarket": {"pm_levels": {}}}, _tile(bars))
    assert got == {"volume": 350.0, "src": "tile", "as_of": TILE_AT}


def test_pass_row_of_another_date_is_ignored_negative():
    assert PM.pm_volume("CODX", DAY, _pass(et_date="2026-12-09"), None) is None
    got = PM.pm_volume("CODX", DAY, _pass(et_date="2026-12-09"), _tile([_bar(f"{DAY} 07:00", 42.0)]))
    assert got["src"] == "tile" and got["volume"] == 42.0


def test_tile_of_another_session_is_ignored_negative():
    assert PM.pm_volume("CODX", DAY, None, _tile([_bar(f"{DAY} 07:00", 42.0)], session="2026-12-09")) is None


@pytest.mark.parametrize("vol", [0, 0.0, -5, float("nan"), float("inf"), None, "x", True])
def test_bad_volume_is_no_volume_negative(vol):
    assert PM.pm_volume("CODX", DAY, _pass(vol=vol), None) is None
    assert PM.pm_volume("CODX", DAY, None, _tile([_bar(f"{DAY} 07:00", vol)])) is None
    assert PM.block("CODX", {"volume": vol, "src": "pass", "as_of": PASS_AT}, FLOAT, NOW) == (None, "no_volume")


def test_no_row_and_no_tile_is_no_volume_negative():
    assert PM.pm_volume("CODX", DAY, None, None) is None
    assert PM.pm_volume("CODX", DAY, {"at": PASS_AT}, {"frames": {}}) is None
    assert PM.block("CODX", None, FLOAT, NOW) == (None, "no_volume")


# ── block ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_block_shape():
    vol = PM.pm_volume("CODX", DAY, _pass(), None)
    blk, why = PM.block("CODX", vol, FLOAT, NOW)
    assert why is None
    assert blk == {"pct": pytest.approx(40.0), "x": None, "volume": 1_200_000.0, "of": "float",
                   "float_text": "Float 3.0M", "float_as_of": "2026-12-09", "src": "pass", "as_of": PASS_AT,
                   "final": True}
    big, _ = PM.block("CODX", {"volume": 7.5e6, "src": "tile", "as_of": TILE_AT}, FLOAT, NOW)
    assert big["x"] == pytest.approx(2.5) and PM.pm_text(big["pct"]) == "🅿️ ×2.5"


@pytest.mark.parametrize("fr", [None, {}, {"shares": None, "src": "float"}, {"shares": 0, "src": "float"},
                                {"shares": -10, "src": "float"}, {"shares": float("nan"), "src": "float"}, "Float 3M"])
def test_no_float_negative(fr):
    assert PM.block("CODX", {"volume": 1e6, "src": "pass", "as_of": PASS_AT}, fr, NOW) == (None, "no_float")


def test_suspect_float_follows_the_engine_policy(monkeypatch):
    sus = dict(FLOAT, suspect=True, suspect_text="float > shares out")
    vol = {"volume": 1e6, "src": "pass", "as_of": PASS_AT}
    assert GC.FLOAT_SUSPECT_POLICY == "ineligible"
    assert PM.block("CODX", vol, sus, NOW) == (None, "float_suspect")               # NEGATIVE
    monkeypatch.setattr(GC, "FLOAT_SUSPECT_POLICY", "shares_out")
    blk, why = PM.block("CODX", vol, sus, NOW)
    assert why is None and PM.pm_text(blk["pct"]) == "🅿️ 33%"


@pytest.mark.parametrize("src,of", [("float", "float"), ("shares_out_yf", "shares out"),
                                    ("shares_out_massive", "shares out"), (None, "shares out")])
def test_of_label_follows_the_rotation_rule(src, of):
    blk, _ = PM.block("CODX", {"volume": 1e6, "src": "pass", "as_of": PASS_AT}, dict(FLOAT, src=src), NOW)
    assert blk["of"] == of


@pytest.mark.parametrize("hm,final", [((9, 29), False), ((9, 30), True), ((4, 1), False), ((19, 0), True)])
def test_final_from_the_rth_open(hm, final):
    now = datetime(2026, 12, 10, *hm, tzinfo=ET)
    blk, _ = PM.block("CODX", {"volume": 1e6, "src": "pass", "as_of": PASS_AT}, FLOAT, now)
    assert blk["final"] is final
    utc_now = now.astimezone(UTC)                                    # a UTC clock reads the same ET time
    assert PM.block("CODX", {"volume": 1e6, "src": "pass", "as_of": PASS_AT}, FLOAT, utc_now)[0]["final"] is final


# ── pm_text ──────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("pct,text", [(0.049, "🅿️ <0.1%"), (0.05, "🅿️ 0.1%"), (6.6, "🅿️ 6.6%"), (9.95, "🅿️ 10%"),
                                      (40.2, "🅿️ 40%"), (99.4, "🅿️ 99%"), (99.5, "🅿️ ×1.0"), (2576, "🅿️ ×25.8"),
                                      (0.0, "🅿️ <0.1%"), (1e-9, "🅿️ <0.1%")])
def test_pm_text_edges(pct, text):
    assert PM.pm_text(pct) == text


def test_pm_text_never_zero_or_hundred_negative():
    grid = list(np.linspace(0, 0.2, 2001)) + list(np.linspace(9.0, 11.0, 2001)) + list(np.linspace(99.0, 101.0, 2001))
    for p in grid + [0.0449999, 0.0499999, 9.9499999, 99.4999999]:
        t = PM.pm_text(float(p))
        assert t not in ("🅿️ 0%", "🅿️ 0.0%", "🅿️ 100%", "🅿️ 100.0%"), (p, t)
        assert " 0%" not in t and "100%" not in t and "0.0%" not in t


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1.0, None, "x", True])
def test_pm_text_refuses_a_non_percentage_negative(bad):
    with pytest.raises(ValueError):
        PM.pm_text(bad)


def test_no_input_ever_produces_zero_percent():
    zero = re.compile(r"(?<![\d.])0(\.0)?%")
    vol = {"src": "pass", "as_of": PASS_AT}
    for v in (1.0, 10.0, 149.0, 150.0, 1499.0, 1500.0, 3e5, 2_985_000.0, 3e6, 3e9):
        blk, why = PM.block("CODX", dict(vol, volume=v), FLOAT, NOW)
        assert why is None
        t = PM.pm_text(blk["pct"])
        assert not zero.search(t) and "100%" not in t, (v, t)
