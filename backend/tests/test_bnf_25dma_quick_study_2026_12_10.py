"""The shipped BNF 25-day-dip study (scripts/bnf_25dma_quick_study.py), 2026-12-10 — spec bnftab §4.2 S1-S14.

Synthetic frames only (never the real caches; `--dump` / `--frames` on real data is the main session's, §5).
"""
from __future__ import annotations

import inspect
import json
import pickle
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import chart_maps.bnf_dip as BD_MOD
from chart_maps import bnf_dip_tab as BT
from scripts import bnf_25dma_quick_study as S
from supply_demand import key_levels as KL

BACKEND = Path(__file__).resolve().parents[1]
RESULTS = BACKEND / "scripts" / "bnf_25dma_quick_results_2026_12_09.txt"
MEASURED = BACKEND / "scripts" / "bnf_25dma_measured.json"
RERUN_JSON = BACKEND / "scripts" / "bnf_25dma_rerun.json"
RERUN_TXT = BACKEND / "scripts" / "bnf_25dma_rerun_results.txt"
RESEARCH = Path("/Users/ajay/clinet-test/eod-audits/research/2026-12-09_bnf_25dma_quick/results.txt")
SESSION = date(2026, 12, 10)
PREV = KL.prev_market_day(SESSION)


# ---------------------------------------------------------------------------
# synthetic inputs: crash / recover cycles that the detector reads as signals
# ---------------------------------------------------------------------------
def _frame(rows, dates):
    o, h, lo, c, v = (list(x) for x in zip(*rows))
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "volume": v},
                        index=pd.DatetimeIndex([pd.Timestamp(d) for d in dates]))


def _cycle_rows(seed, n_cycles=6, lead=30):
    rng = np.random.default_rng(seed)
    rows = []

    def flat(k, px=100.0):
        rows.extend([(px, px * 1.01, px * 0.99, px, 1e6)] * k)

    flat(lead)
    for _ in range(n_cycles):
        c = 65.0 * (1 + 0.04 * rng.random())
        r = 0.1 * c
        lo = c - (0.55 + 0.4 * rng.random()) * r
        rows.append((c, lo + r, lo, c, 3e6))                              # the signal candle
        c1 = c * 1.01
        rows.append((c1, c1 * 1.005, c1 * 0.995, c1, 1e6))                # still deep, no candle
        if rng.random() < 0.35:                                           # a loser: gap through the stop
            px = lo * 0.95
            for k in range(3):
                rows.append((px, px * 1.01, px * 0.98, px, 1e6))
            c1 = px
        else:                                                             # a shake: stops tighter than 7% go
            rows.append((c1, c1 * 1.005, c1 * 0.93, c1, 1e6))
        for k in range(1, 9):
            px = c1 + (100 - c1) * k / 8
            rows.append((px, px * 1.01, px * 0.995, px, 1e6))
        flat(10)
    return rows


def _frames_ending(end):
    return {f"S{k:02d}": _cycle_frame(k, end=end) for k in range(8)}


def _cycle_frame(seed, end=PREV, drop=None):
    rows = _cycle_rows(seed)
    dates = BT.session_days(end, len(rows))
    f = _frame(rows, dates)
    if drop is not None:
        f = f.drop(f.index[drop])
    return f


FRAMES = {f"S{k:02d}": _cycle_frame(k) for k in range(8)}
FACTS = {"run_date": "2026-12-10", "end": PREV.isoformat(), "universe_n": 9}


@pytest.fixture(scope="module")
def report_text():
    return S.report(FRAMES, FACTS)


# ---------------------------------------------------------------------------
# S1-S3
# ---------------------------------------------------------------------------
def test_S1_json_is_parsed_not_typed():
    got = S.parse_results(RESULTS.read_text(encoding="utf-8"), S.RUN_2026_12_09)
    want = json.loads(MEASURED.read_text(encoding="utf-8"))
    assert got == want
    assert list(got) == list(want)
    assert got["diff_placebo_avg_pct"] == round(got["primary"]["avg_pct"] - got["diff_vs_matched_pct"], 2)
    assert got["diff_vs_printed_placebo_pct"] == round(
        got["primary"]["avg_pct"] - got["placebo_matched_stop"]["avg_pct"], 2)
    assert all("placebo_avg_pct" in d for d in got["depth_ladder"])
    assert got["path_check"] is None and got["multi_seed"] is None and got["diff_single_draw"] is True
    assert got["cost_pct"] == S.COST * 100 and got["max_hold_sessions"] == S.MAX_HOLD
    assert got["min_rows"] == S.MIN_ROWS and got["variants_looked_at"] == len(S.VARIANTS)
    assert got["source_video"] == BD_MOD.SOURCE_URL


def test_S2_the_artefact_is_the_one_he_was_shown():
    raw = RESULTS.read_bytes()
    text = raw.decode("utf-8")
    prim = [ln for ln in text.splitlines() if ln.startswith("  BNF signal (wick + volume)")][0]
    assert "n=  238" in prim and "avg/trade=+3.06%" in prim and "[week-clustered +0.90,+5.73]" in prim
    last = text.rstrip("\n").splitlines()[-1]
    assert "+1.94%" in last and "[+0.25, +3.90]" in last
    if RESEARCH.exists():
        assert raw == RESEARCH.read_bytes()


def test_S3_one_detector():
    assert S.BD is BD_MOD
    src = Path(S.__file__).read_text(encoding="utf-8")
    for bad in ("rolling(", "dropna(", "load_latest_shared", "key_levels"):
        assert bad not in src, bad


# ---------------------------------------------------------------------------
# S4-S5 the trade
# ---------------------------------------------------------------------------
def _pf(rows, sma):
    """A prepped-shaped frame: rows of (open, high, low, close) + an sma column."""
    o, h, lo, c = (list(x) for x in zip(*rows))
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "sma": sma},
                        index=pd.DatetimeIndex([pd.Timestamp(d) for d in BT.session_days(PREV, len(rows))]))


def _quiet(n, px=50.0):
    return [(px, px * 1.001, px * 0.999, px)] * n


def test_S4_trade_rules():
    # stop with a gap through: exits at the open, not the stop
    rows = [(50, 51, 45, 50)] + [(42, 43, 41, 42)] + _quiet(25)
    f = _pf(rows, [80.0] * len(rows))
    ret, R, why, held = S.trade(f, 0, 45.0)
    assert why == "stop" and held == 1 and ret == pytest.approx(42 / 50 - 1 - S.COST)
    # stop touched intraday: exits at the stop
    rows = [(50, 51, 45, 50), (49, 50, 44, 49)] + _quiet(25)
    assert S.trade(_pf(rows, [80.0] * len(rows)), 0, 45.0)[:3] == pytest.approx((45 / 50 - 1 - S.COST, -1.0, "stop"))
    # target: the PRIOR day's average; a gap over it exits at the open
    rows = [(50, 51, 45, 50), (50, 50.5, 49, 50), (60, 61, 59.5, 60)] + _quiet(25)
    sma = [70.0, 55.0] + [90.0] * (len(rows) - 2)
    ret, R, why, held = S.trade(_pf(rows, sma), 0, 45.0)
    assert why == "target" and held == 2 and ret == pytest.approx(60 / 50 - 1 - S.COST)
    rows = [(50, 51, 45, 50), (50, 50.5, 49, 50), (52, 56, 51.5, 53)] + _quiet(25)
    ret, _, why, _ = S.trade(_pf(rows, sma), 0, 45.0)
    assert why == "target" and ret == pytest.approx(55 / 50 - 1 - S.COST)
    # both on one day -> the stop (worst case)
    rows = [(50, 51, 45, 50), (50, 60, 44, 50)] + _quiet(25)
    assert S.trade(_pf(rows, [55.0] * len(rows)), 0, 45.0)[2] == "stop"
    # nothing hit -> the close after MAX_HOLD
    rows = [(50, 51, 45, 50)] + _quiet(S.MAX_HOLD - 1, 51.0) + [(51, 52.1, 50.9, 52.0)] + _quiet(3)
    ret, _, why, held = S.trade(_pf(rows, [80.0] * len(rows)), 0, 45.0)
    assert why == "time" and held == S.MAX_HOLD and ret == pytest.approx(52 / 50 - 1 - S.COST)
    # too few forward bars -> None
    rows = [(50, 51, 45, 50)] + _quiet(S.MAX_HOLD - 1, 51.0)
    assert S.trade(_pf(rows, [80.0] * len(rows)), 0, 45.0) is None
    # NEGATIVE: a non-finite bar on the path, entry <= stop
    rows = [(50, 51, 45, 50), (np.nan, 50, 49, 50)] + _quiet(25)
    assert S.trade(_pf(rows, [80.0] * len(rows)), 0, 45.0) is None
    rows = [(50, 51, 45, 50)] + _quiet(25)
    assert S.trade(_pf(rows, [80.0] * len(rows)), 0, 50.0) is None


def test_S5_one_open_position_per_symbol():
    f = _cycle_frame(3)
    p = S.prep(f)
    sig = BD_MOD.signal_mask(p).to_numpy(bool)
    i0 = int(np.flatnonzero(sig & S.usable(p))[0])
    f2 = f.copy()
    j = f2.columns.get_loc
    c = float(f2["close"].iloc[i0 + 1])
    f2.iloc[i0 + 1, j("volume")] = 4e6                                   # the next bar becomes a signal candle too
    f2.iloc[i0 + 1, j("low")] = c - 0.8 * 0.1 * c
    f2.iloc[i0 + 1, j("high")] = f2.iloc[i0 + 1, j("low")] + 0.1 * c
    p2 = S.prep(f2)
    assert bool(BD_MOD.signal_mask(p2).iloc[i0 + 1]) is True
    ev, _ = S.run({"X": f2}, *S.PRIMARY)
    ev1, _ = S.run({"X": f}, *S.PRIMARY)
    assert len(ev) == len(ev1) and p2.index[i0 + 1] not in set(ev.d)


# ---------------------------------------------------------------------------
# S6-S9 report, CLI, refusal, damage
# ---------------------------------------------------------------------------
def test_S6_report_round_trip(report_text):
    js = S.parse_results(report_text)
    want = set(json.loads(MEASURED.read_text(encoding="utf-8")))
    assert set(js) == want
    assert js["frames_read"] == len(FRAMES) and js["eligible_names"] == len(FRAMES) and js["end"] == PREV.isoformat()
    assert js["universe_n"] == 9 and js["run_date"] == "2026-12-10"
    assert isinstance(js["path_check"], dict) and isinstance(js["multi_seed"], dict)
    assert js["diff_single_draw"] is False and js["study"] == "bnf_25dma_quick_rerun" and js["verdict"] is None
    assert js["multi_seed"]["seeds"] == S.MATCH_SEED_N
    lines = report_text.splitlines()
    checks = lines[lines.index([ln for ln in lines if ln.startswith("signal stop distance")][0]):]
    nonblank = [ln for ln in checks if ln.strip()]
    assert len(nonblank) == len(set(nonblank)), "the checks block is printed once"
    assert sum(ln.startswith("signal stop distance") for ln in lines) == 1
    assert sum(ln.startswith("top 10 trades") for ln in lines) == 1


def test_S7_end_cuts_every_frame_before_prep(monkeypatch, tmp_path):
    cut = BT.session_days(PREV, 15)[0]
    assert all(d <= cut for f in S.cut_to(FRAMES, cut).values() for d in BT.bar_dates(f))
    assert S.cut_to(FRAMES, None)["S00"].equals(FRAMES["S00"])
    pk = tmp_path / "daily.pkl"
    pk.write_bytes(pickle.dumps({"frames": FRAMES, "universe_n": 9}))
    seen = {}
    monkeypatch.setattr(S, "_refused", lambda: False)

    def _rep(frames, facts):
        seen["max"] = max(d for f in frames.values() for d in BT.bar_dates(f))
        seen["facts"] = facts
        return "x\n"
    monkeypatch.setattr(S, "report", _rep)
    out = tmp_path / "r.txt"
    assert S.main(["--frames", str(pk), "--end", cut.isoformat(), "--out", str(out)]) == 0
    assert seen["max"] == cut and seen["facts"]["end"] == cut.isoformat() and seen["facts"]["universe_n"] == 9


def test_S8_NEGATIVE_refuses_market_hours(monkeypatch, tmp_path):
    monkeypatch.setattr(S, "_now_et", lambda: datetime(2026, 12, 10, 10, 0, tzinfo=S.ET))
    called = []
    monkeypatch.setattr(S, "report", lambda *a: called.append(a) or "x\n")
    monkeypatch.setattr(S, "dump", lambda *a: called.append(a))
    out = tmp_path / "r.txt"
    missing = tmp_path / "nope.pkl"                                    # reading it would raise
    assert S.main(["--frames", str(missing), "--out", str(out)]) != 0
    assert S.main(["--dump", str(tmp_path / "d.pkl")]) != 0
    assert called == [] and not out.exists()
    # after the close the same call proceeds
    monkeypatch.setattr(S, "_now_et", lambda: datetime(2026, 12, 10, 17, 0, tzinfo=S.ET))
    pk = tmp_path / "daily.pkl"
    pk.write_bytes(pickle.dumps({"frames": {}, "universe_n": 0}))
    assert S.main(["--frames", str(pk), "--out", str(out)]) == 0 and out.exists()


def test_S9_NEGATIVE_a_damaged_results_file():
    text = RESULTS.read_text(encoding="utf-8")
    for label in ("  BNF minus its 10 best trades", "BNF − matched placebo", "signal stop distance",
                  "    BNF second half of dates", "=== 30% under SMA25"):
        damaged = "\n".join(ln for ln in text.splitlines() if not ln.startswith(label))
        with pytest.raises(ValueError):
            S.parse_results(damaged, S.RUN_2026_12_09)
    js = S.parse_results(text)                                         # optional lines absent: no raise
    assert js["path_check"] is None and js["multi_seed"] is None and js["frames_read"] is None


# ---------------------------------------------------------------------------
# S10 one generator, fixed order
# ---------------------------------------------------------------------------
def test_S10_one_generator_fixed_order(monkeypatch):
    real_rng = np.random.default_rng
    seeds = []

    def _spy_rng(seed=None):
        seeds.append(seed)
        return real_rng(seed)
    monkeypatch.setattr(S.np.random, "default_rng", _spy_rng)
    monkeypatch.setattr(S, "many_draws", lambda *a: {"seeds": S.MATCH_SEED_N, "first_seed": S.MATCH_SEED,
                                                     "last_seed": S.MATCH_SEEDS[-1], "diffs": [], "mean": 0.0,
                                                     "min": 0.0, "max": 0.0, "above_zero": 0})
    real_pm = S.placebo_matched
    calls = []

    def _spy_pm(prepped, risk, kind, rng):
        out = real_pm(prepped, risk, kind, rng)
        calls.append((kind, rng, out))
        return out
    monkeypatch.setattr(S, "placebo_matched", _spy_pm)
    text = S.report(FRAMES, FACTS)
    assert seeds.count(S.MATCH_SEED) == 1
    assert [c[0] for c in calls] == ["any", "volume_only", "wick_only", "any"]
    assert all(c[1] is calls[0][1] for c in calls)
    ev, _ = S.run(FRAMES, *S.PRIMARY)
    d1, d4 = calls[0][2], calls[3][2]
    assert round(100 * d1.ret.mean(), 2) != round(100 * d4.ret.mean(), 2), "the fixture must tell the draws apart"
    got = S.parse_results(text)["diff_vs_matched_pct"]
    assert got == round(100 * (ev.ret.mean() - d4.ret.mean()), 2)
    assert got != round(100 * (ev.ret.mean() - d1.ret.mean()), 2)
    assert any(ln.lstrip().startswith(S.L_DRAW4) for ln in text.splitlines())


# ---------------------------------------------------------------------------
# S11 path check
# ---------------------------------------------------------------------------
def test_S11_path_check(report_text):
    f = FRAMES["S05"]
    ev, _ = S.run({"X": f}, *S.PRIMARY)
    win = ev[ev.why == "target"].iloc[0]
    i = list(f.index).index(win.d)
    drop = i + 2                                                       # a session inside that trade's path
    g = f.drop(f.index[drop])
    ev2, _ = S.run({"X": g}, *S.PRIMARY)
    hit = ev2[ev2.d == win.d].iloc[0]
    assert bool(hit.hole) is True
    frames = {**{k: v for k, v in FRAMES.items() if k != "S05"}, "X": g}
    text = S.report(frames, FACTS)
    pc = S.parse_results(text)["path_check"]
    assert pc["crosses_hole_n"] == sum(1 for h in ev2.hole if h is not None and bool(h)) >= 1
    assert ("X", str(win.d)[:10]) in [(t[0], t[1]) for t in pc["trades"]]
    hole_line = [ln for ln in text.splitlines() if ln.lstrip().startswith(S.L_HOLE)][0]
    assert f"n={pc['crosses_hole_n']}" in hole_line.replace(" ", "")
    allev, _ = S.run(frames, *S.PRIMARY)
    assert pc["clean"]["n"] + pc["crosses_hole_n"] + pc["unchecked_n"] == len(allev)
    assert pc["calendar_from"] == BT.calendar_from().isoformat()
    # NEGATIVES: no removed bar -> 0; a path before the house calendar -> not checked, in neither line
    clean = S.parse_results(report_text)["path_check"]
    assert clean["crosses_hole_n"] == 0 and clean["trades"] == [] and clean["unchecked_n"] == 0
    old = _frames_ending(date(2024, 11, 29))
    evo, _ = S.run(old, *S.PRIMARY)
    assert len(evo) and all(h is None for h in evo.hole)
    po = S.parse_results(S.report(old, FACTS))["path_check"]
    assert po["unchecked_n"] == len(evo) and po["crosses_hole_n"] == 0 and po["clean"]["n"] == 0


# ---------------------------------------------------------------------------
# S12 no mid-series row is removed
# ---------------------------------------------------------------------------
def _oracle_prep_dropna(f):
    """VERBATIM 12-09 bnf.py:17-27, dropna included."""
    f = f.sort_index().copy()
    f = f[~f.index.duplicated(keep="last")]
    c = f["close"]
    f["sma"] = c.rolling(25).mean()
    f["dev"] = c / f["sma"] - 1
    f["av20"] = f["volume"].rolling(20).mean().shift(1)
    rng = (f["high"] - f["low"]).replace(0, np.nan)
    f["wick"] = (np.minimum(f["open"], c) - f["low"]) / rng
    f["volx"] = f["volume"] / f["av20"]
    return f.dropna(subset=["sma", "av20"])


def test_S12_no_mid_series_row_is_removed():
    rows = [(100.0, 101.0, 99.0, 100.0, 1e6)] * 40
    rows.append((70.0, 72.0, 69.0, 70.0, np.nan))                     # a dip with an unread volume (placebo A day)
    rows.append((66.0, 66.5, 60.0, 62.0, 1e6))                        # the TRUE next bar: through the stop
    for k in range(1, 30):
        px = 62 + 38 * min(k, 8) / 8
        rows.append((px, px * 1.01, px * 0.99, px, 1e6))
    rows[60:66] = [(100.0, 101.0, 99.0, 100.0, 0.0)] * 6               # and a zero-volume stretch
    f = _frame(rows, BT.session_days(PREV, len(rows)))
    p = S.prep(f)
    assert len(p) == len(f)
    u = S.usable(p)
    assert not u[41:61].any() and u[40]
    _, pa = S.run({"X": f}, *S.PRIMARY)
    pos = [list(p.index).index(d) for d in pa.d]
    assert all(u[i] for i in pos)
    i40 = list(p.index).index(f.index[40])
    r = S.trade(p, i40, float(p["low"].iat[i40]))
    assert r[2] == "stop" and r[3] == 1 and r[0] == pytest.approx(66 / 70 - 1 - S.COST)
    old = _oracle_prep_dropna(f)
    j = list(old.index).index(f.index[40])
    assert old.index[j + 1] == f.index[61], "12-09 dropped the 20 rows after the unread volume"
    assert float(old["low"].iat[j + 1]) > 69.0, "so its walk never saw the bar through the stop"


# ---------------------------------------------------------------------------
# S13 many draws
# ---------------------------------------------------------------------------
def test_S13_many_draws(monkeypatch):
    assert len(S.MATCH_SEEDS) == S.MATCH_SEED_N and S.MATCH_SEEDS[0] == S.MATCH_SEED
    src = inspect.getsource(S)
    assert "MINE" in [ln for ln in src.splitlines() if ln.startswith("MATCH_SEED_N")][0]
    P = S.prepped_all(FRAMES)
    ev, _ = S.run(FRAMES, *S.PRIMARY, prepped=P)
    risk = S.signal_risk(P, ev)
    real_pm = S.placebo_matched
    gens, outs = [], []

    def _spy(prepped, rk, kind, rng):
        gens.append(rng)
        assert kind == "any"
        out = real_pm(prepped, rk, kind, rng)
        outs.append(out)
        return out
    monkeypatch.setattr(S, "placebo_matched", _spy)
    md = S.many_draws(P, ev, risk)
    assert len(gens) == S.MATCH_SEED_N and len({id(g) for g in gens}) == S.MATCH_SEED_N
    cis = [S.diff_ci(ev, o) for o in outs]
    diffs = [c[0] for c in cis]
    assert md["diffs"] == diffs
    assert (md["mean"], md["min"], md["max"]) == (float(np.mean(diffs)), min(diffs), max(diffs))
    assert md["above_zero"] == sum(1 for c in cis if c[1] > 0)
    first = real_pm(P, risk, "any", np.random.default_rng(S.MATCH_SEED))
    assert outs[0].equals(first), "each seed is a FRESH generator"


# ---------------------------------------------------------------------------
# S14 the re-run pair, when present
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not RERUN_JSON.exists(), reason="the re-run pair is written by the main session (spec §5)")
def test_S14_the_rerun_pair_when_present():
    js = json.loads(RERUN_JSON.read_text(encoding="utf-8"))
    got = S.parse_results(RERUN_TXT.read_text(encoding="utf-8"))
    assert {k: v for k, v in got.items() if k != "verdict"} == {k: v for k, v in js.items() if k != "verdict"}
    assert js["multi_seed"]["seeds"] == S.MATCH_SEED_N and isinstance(js["path_check"], dict)
    assert js["verdict"] is None or isinstance(js["verdict"], str)
