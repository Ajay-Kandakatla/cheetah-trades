"""scripts/stockfessor_study.py — the pre-registered 🎓 study (spec stockfessor rev 5 §3.10, WP-8 sf-study, 2026-12-13).

SYNTHETIC and outcome-blind: no network, no Mongo (every fetcher is a fake; `_mongo_put_day` raises), never run on real
outcomes here. YSXT's REAL 12-10 daily / 12-11 minute fixtures are used only where said. NEGATIVES marked NEG.
"""
from __future__ import annotations

import ast
import inspect
import json
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import ledger as LG
from chart_maps.stockfessor import nightly as N
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup as SU
from daytrading import data as dt_data
from scripts import stockfessor_study as S
from scripts.doji_sweep_study import holm

ET = ZoneInfo("America/New_York")
SRC = Path(S.__file__).read_text(encoding="utf-8")
TREE = ast.parse(SRC)
DAY2 = date(2026, 3, 10)                                        # a Tuesday — synthetic
L = 10.0


@pytest.fixture(autouse=True)
def _guards(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("_mongo_put_day must never be called by the study")
    monkeypatch.setattr(dt_data, "_mongo_put_day", boom)
    monkeypatch.setattr(dt_data, "_mongo_get_day", boom)
    monkeypatch.setattr(S, "_refused_now", lambda now_et=None: False)
    monkeypatch.delenv(SFR.SF_ENV_SWITCH, raising=False)


# ── synthetic day 2 (SYNTHETIC) ───────────────────────────────────────────────────────────────────────────────────
def _bar(hm: str, *, reclaim: bool, under: bool):
    """The D2 shape: premarket 9.5 · 09:30–09:34 the push (09:31 opens 10.05; bucket 09:35 closes 10.6 > L, green) · 09:35–09:44 flat 10.6 ·
    09:45–09:49 the fail (bucket 09:50 red, close 9.8 ≤ L) · then 9.8 — or, `reclaim`, 10:00–10:04 a body close 10.4 over
    L and 10.6 after. `under` → every minute 9.5 (never over L)."""
    if under:
        return 9.5, 9.5, 9.5, 9.5
    if hm < "09:30":
        return 9.5, 9.5, 9.5, 9.5
    if hm < "09:35":
        k = int(hm[3:]) - 30
        o = 9.9 + 0.15 * k
        c = o + 0.1
        return o, c + 0.05, o, c
    if hm < "09:45":
        return 10.6, 10.6, 10.6, 10.6
    if hm < "09:50":
        k = int(hm[3:]) - 45
        o = 10.6 - 0.16 * k
        return o, o, o - 0.16, o - 0.16
    if reclaim and "10:00" <= hm < "10:05":
        k = int(hm[3:])
        o = 9.8 + 0.12 * k
        return o, o + 0.12, o, o + 0.12
    if reclaim and hm >= "10:05":
        return 10.6, 10.7, 10.5, 10.6
    return 9.8, 9.8, 9.8, 9.8


def _day(session=DAY2, *, reclaim=False, under=False) -> pd.DataFrame:
    idx, rows = [], []
    t = datetime(session.year, session.month, session.day, 9, 0, tzinfo=ET)
    end = t.replace(hour=12, minute=0)
    while t < end:
        o, h, l, c = _bar(t.strftime("%H:%M"), reclaim=reclaim, under=under)
        ts = pd.Timestamp(t.astimezone(timezone.utc).replace(tzinfo=None))
        idx.append(ts)
        rows.append({"open": o, "high": h, "low": l, "close": c, "volume": 1e5, "session": dt_data._classify_session(ts)})
        t += timedelta(minutes=1)
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx))


def _frames(raw, session=DAY2):
    return GB.build_frames("SYN", session, datetime.combine(session, datetime.min.time(), tzinfo=ET) + timedelta(hours=23),
                           None, raw, rules=((SFR.SF_FRAME, GB.RULE_OF[SFR.SF_FRAME]),))


def _d1(*, held=True) -> SU.Day1:
    return SU.Day1(day1="2026-03-09", o=5.0, h=L, l=5.0, c=(9.0 if held else 7.0), prev_close=5.0, run_pct=100.0,
                   pdh=L, w52_high=None, w52_set_on=None, n_daily=260)


def _unit(sym="SYN", session=DAY2, *, held=True) -> dict:
    return {"symbol": sym, "day2": session.isoformat(), "holds": {r: held for r in SFR.SF_HOLD_RULES}}


def _seed_for(minute: str) -> str:
    clock = S._clock(S.P1_FROM_ET, SFR.SF_WINDOW_TO_ET)
    return next(f"s{k}" for k in range(100_000) if random.Random(f"s{k}").choice(clock) == minute)


# ── frozen design ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_primary_is_the_live_rules():
    assert S.PRIMARY == (SFR.SF_COHORT, SFR.SF_HOLD_RULE, SFR.SF_EXIT_RULE) == ("nightly_runners", "open_high", "s3_partials")
    assert S.STAGES == ("nominate", "precount", "freeze", "outcomes", "render")
    assert S.ENGINE_FILES == ("rules.py", "setup.py", "ledger.py", "nightly.py")
    assert all((S.engine_dir() / f).exists() for f in S.ENGINE_FILES)


def test_p1_draw_signature_is_pinned_and_carries_no_A_output():
    assert list(inspect.signature(S.p1_draw).parameters) == ["bars1", "frames", "L", "session", "seed"]


# ── stages: order, the regular session, the freeze ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("stage", ["precount", "freeze", "outcomes", "render"])
def test_NEGATIVE_a_stage_out_of_order_is_refused(tmp_path, stage):
    with pytest.raises(S.StageRefused):
        S.require(tmp_path, stage)


def test_NEGATIVE_every_stage_is_refused_inside_the_regular_session(monkeypatch, tmp_path):
    from scripts.gajjala_study import refused_window
    assert refused_window(datetime(2026, 12, 14, 10, 0, tzinfo=ET)) is True
    assert refused_window(datetime(2026, 12, 14, 20, 0, tzinfo=ET)) is False
    monkeypatch.setattr(S, "_refused_now", lambda now_et=None: True)
    for st in S.STAGES:
        assert S.main([st, "--out", str(tmp_path), "--to", "2026-03-09"]) == 2
    assert list(tmp_path.iterdir()) == []                                         # NEG: nothing written


# ── nomination: ONE rule (nightly.runners_of), D4 floors, splits, SF_EXCLUDE ──────────────────────────────────────
TYPES = {"AAA": "CS", "BBB": "CS", "CCC": "CS", "DDD": "CS", "YSXT": "CS"}


def _cache(tmp_path, grouped, **kw):
    return S.Cache(tmp_path / "cache", grouped=lambda day, adjusted: grouped(day, adjusted), today=lambda: date(2026, 12, 13),
                   **kw)


def test_nomination_calls_nightly_runners_of_once_per_day(monkeypatch, tmp_path):
    n = {"calls": 0}
    real = N.runners_of

    def counting(*a, **k):
        n["calls"] += 1
        return real(*a, **k)
    monkeypatch.setattr(N, "runners_of", counting)
    bars = {"AAA": (1.0, 1.5, 1.0, 1.4, 2e6)}
    prev = {"AAA": (1.0, 1.0, 1.0, 1.0, 2e6)}
    c = _cache(tmp_path, lambda day, adj: bars if day.day in (3, 4) else prev, splits=lambda s, since: [])
    man = S.nominate(c, tmp_path, start=date(2026, 3, 3), end=date(2026, 3, 4), types=TYPES, dated_types=False)
    assert n["calls"] == 2 and len(man["per_day"]) == 2
    assert c.calls["grouped"] == 2 * 3 - 1                                       # THREE reads a date (prior 03-03 cached)


def test_plus_40_is_nominated_plus_39_99_is_not(tmp_path):
    day1 = date(2026, 3, 9)
    prev = {"AAA": (2.0, 2.0, 2.0, 2.0, 2e6), "BBB": (2.0, 2.0, 2.0, 2.0, 2e6)}
    rows = {"AAA": (2.0, 2.8, 2.0, 2.7, 2e6), "BBB": (2.0, 2.7998, 2.0, 2.7, 2e6)}
    c = _cache(tmp_path, lambda day, adj: rows if day == day1 else prev)
    units, counts = S.nominate_day(c, day1, TYPES, dated_types=False)
    assert [u["symbol"] for u in units] == ["AAA"]                                # NEG: BBB +39.99% is not a runner
    assert units[0]["row"]["run_pct"] == 40.0 and counts["ran"] == 1
    assert units[0]["day2"] == "2026-03-10" and units[0]["prev_day"] == "2026-03-06"


def test_D4_floors_read_the_as_traded_bar_and_volume(tmp_path):
    """A later 1:20 reverse split: adjusted = as-traded × 20 (prices), ÷ 20 (volume)."""
    day1 = date(2026, 3, 9)
    raw = {"AAA": (0.07, 0.10, 0.07, 0.10, 2e6),                  # $0.10 as traded → under the 50¢ floor
           "BBB": (0.40, 0.60, 0.40, 0.60, 2e6)}                  # $0.60 as traded → in
    adj = {k: (o * 20, h * 20, l * 20, c * 20, v / 20) for k, (o, h, l, c, v) in raw.items()}
    prev = {"AAA": (1.4, 1.4, 1.4, 1.4, 1e6), "BBB": (8.0, 8.0, 8.0, 8.0, 1e6)}
    c = _cache(tmp_path, lambda day, adjusted: (adj if adjusted else raw) if day == day1 else prev)
    units, _ = S.nominate_day(c, day1, TYPES, dated_types=False)
    assert [u["symbol"] for u in units] == ["BBB"]                                # NEG: AAA's adjusted $2 does not lift it
    assert units[0]["row"]["v"] == adj["BBB"][4] < SFR.SF_LIST_MIN_VOLUME        # listed on the AS-TRADED 2M shares
    units_adj_only, _ = N.runners_of(adj, prev, TYPES)
    assert {r["symbol"] for r in units_adj_only} == set()                         # adjusted volume alone would drop BBB


@pytest.mark.parametrize("ex_date,why", [("2026-03-07", "split"), ("2026-03-09", "split"), ("2026-03-10", "split"),
                                         ("2026-03-06", None), ("2026-03-11", None)])
def test_a_split_in_prev_day2_is_excluded_and_counted(ex_date, why):
    u = {"symbol": "AAA", "prev_day": "2026-03-06", "day1": "2026-03-09", "day2": "2026-03-10", "excluded": None}
    n = S.exclude([u], {"AAA": [{"execution_date": ex_date}]})
    assert u["excluded"] == why and n.get("split", 0) == (1 if why else 0)       # NEG: outside (prev, day 2] kept


def test_NEGATIVE_an_unreadable_split_list_is_excluded_not_kept():
    u = {"symbol": "AAA", "prev_day": "2026-03-06", "day1": "2026-03-09", "day2": "2026-03-10", "excluded": None}
    assert S.exclude([u], {"AAA": None})["split_unchecked"] == 1 and u["excluded"] == "split_unchecked"


def test_ysxt_12_11_is_never_a_unit():
    u = {"symbol": "YSXT", "prev_day": "2026-12-09", "day1": "2026-12-10", "day2": "2026-12-11", "excluded": None}
    other = dict(u, day2="2026-12-12", day1="2026-12-11")
    S.exclude([u, other], {"YSXT": []})
    assert u["excluded"] == "sf_exclude" and other["excluded"] is None            # NEG: only (YSXT, 12-11)


def test_NEGATIVE_no_split_ratio_is_read():
    names = {n.value for n in ast.walk(TREE) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    attrs = {n.attr for n in ast.walk(TREE) if isinstance(n, ast.Attribute)}
    assert not ({"split_from", "split_to"} & (names | attrs))


# ── precount + matching cells (outcome-blind) ─────────────────────────────────────────────────────────────────────
def _man_unit(sym, run, c, held, month="2026-03"):
    return {"symbol": sym, "day1": f"{month}-09", "day2": f"{month}-10", "prev_day": f"{month}-06",
            "row": {"symbol": sym, "run_pct": run, "c": c, "o": 1.0, "h": 2.0, "l": 1.0}, "type": "CS",
            "holds": {r: held for r in SFR.SF_HOLD_RULES}, "month": month, "band": S._band(c), "excluded": None}


def test_precount_counts_only_and_freezes_the_tercile_cuts(tmp_path):
    units = [_man_unit(f"S{i}", 40.0 + i, 0.8 if i % 2 else 3.0, i % 3 != 0) for i in range(30)]
    units[0]["excluded"] = "split"
    S._write(tmp_path / "manifest.json", {"units": units, "per_day": {"2026-03-09": {}}, "grouped_failed": [],
                                          "excluded": {"split": 1}})
    pc = S.precount(tmp_path)
    assert pc["kept"] == 29 and pc["held"] + pc["not_held"] == 29
    assert len(pc["tercile_cuts"]) == 2 and pc["tercile_cuts"][0] < pc["tercile_cuts"][1]
    assert sum(v["held"] + v["not_held"] for v in pc["cells"].values()) == 29
    assert pc["planned_fetches"] == {"daily": 29, "minutes": 29}
    assert not any(k in json.dumps(pc) for k in ('"net"', '"gross"', '"walks"'))


def test_NEGATIVE_an_outcome_column_at_matching_time_raises():
    u = _man_unit("AAA", 50.0, 2.0, True)
    assert S.cell_of(u, [45.0, 60.0]) == "2026-03|ge1|t1"
    for k in ("net", "walks", "read"):
        with pytest.raises(ValueError):
            S.cell_of(dict(u, **{k: 1.0}), [45.0, 60.0])


# ── the arms on the SAME engine ───────────────────────────────────────────────────────────────────────────────────
def test_N_is_the_same_read_with_only_the_hold_step_skipped():
    raw = _day(reclaim=True)
    F, bars1 = _frames(raw), LG.bars_from_frame(raw)
    a_held = S.read_a(_d1(held=True), F, bars1)
    a_not = S.read_a(_d1(held=False), F, bars1)
    n_not = S.read_n(_d1(held=False), F, bars1)
    assert a_not["state"] == "not_held"                                            # NEG: A never reads a not-held day
    assert n_not["state"] == a_held["state"] == "triggered"
    assert (n_not["reclaim_t"], n_not["entry_t"], n_not["entry_px"]) == (a_held["reclaim_t"], a_held["entry_t"],
                                                                         a_held["entry_px"])
    assert SU.holds(_d1(held=False))[SFR.SF_HOLD_RULE] is False                    # the patch is undone


def test_NEGATIVE_no_second_detector_in_the_study():
    defs = {n.name for n in ast.walk(TREE) if isinstance(n, ast.FunctionDef)}
    assert "read" not in defs and "_fail_index" not in defs
    used = {n.attr for n in ast.walk(TREE) if isinstance(n, ast.Attribute)}
    assert not ({"_fail_index", "_red_at_or_under"} & used)
    rn = next(n for n in ast.walk(TREE) if isinstance(n, ast.FunctionDef) and n.name == "read_n")
    calls = [c.func for c in ast.walk(rn) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)]
    assert any(f.attr == "read" and isinstance(f.value, ast.Name) and f.value.id == "SU" for f in calls)


def test_D2_case_p1_may_enter_at_0936_before_A_fails_at_0950():
    raw = _day(reclaim=False)
    F, bars1 = _frames(raw), LG.bars_from_frame(raw)
    rd = S.read_a(_d1(), F, bars1)
    assert rd["push_t"].endswith("09:35") and rd["fail_t"].endswith("09:50") and rd["entry_t"] is None
    got = S.p1_draw(bars1, F, L, DAY2, _seed_for("09:36"))
    assert got is not None and got[0].astimezone(ET).strftime("%H:%M") == "09:36" and got[1] == 10.6


def test_NEGATIVE_p1_needs_the_open_AND_the_last_closed_bucket_over_L():
    raw = _day(reclaim=False)
    F, bars1 = _frames(raw), LG.bars_from_frame(raw)
    assert float(raw.loc[raw.index[31], "open"]) > L                               # 09:31 opens over L …
    assert S.p1_draw(bars1, F, L, DAY2, _seed_for("09:31")) is None               # … the 09:30 bucket closed 9.5
    assert S.p1_draw(bars1, F, L, DAY2, _seed_for("10:10")) is None               # open 9.8 ≤ L


def test_NEGATIVE_an_all_under_L_day_never_trades():
    raw = _day(under=True)
    F, bars1 = _frames(raw), LG.bars_from_frame(raw)
    assert all(S.p1_draw(bars1, F, L, DAY2, k) is None for k in range(S.P1_DRAWS))
    assert S.p2_entry(bars1, F, L, DAY2) is None


def test_p1_and_p2_draw_on_a_held_name_day_where_A_never_triggered():
    raw = _day(reclaim=False)
    F, bars1 = _frames(raw), LG.bars_from_frame(raw)
    rows = S.unit_arms(_unit(), _d1(), F, bars1, draws=S.P1_DRAWS)
    arms = {r["arm"] for r in rows}
    assert "A" not in arms and "P1r" not in arms                                  # A never triggered → no P1r
    assert {"P1", "P2", "P3"} <= arms                                              # NEG-guard: placebos still drawn on E
    assert all(r["rule"] in SFR.SF_EXIT_RULES for r in rows)


def test_not_held_name_day_is_N_only():
    raw = _day(reclaim=True)
    F, bars1 = _frames(raw), LG.bars_from_frame(raw)
    rows = S.unit_arms(_unit(held=False), _d1(held=False), F, bars1, draws=5)
    assert {r["arm"] for r in rows} == {"N"}                                       # NEG: no placebo off E


def test_placebo_is_reproducible_with_the_seed():
    raw = _day(reclaim=True)
    F, bars1 = _frames(raw), LG.bars_from_frame(raw)
    a = S.unit_arms(_unit(), _d1(), F, bars1, draws=40, seed=7)
    b = S.unit_arms(_unit(), _d1(), F, bars1, draws=40, seed=7)
    assert a == b
    picks = lambda seed: [S.p1_draw(bars1, F, L, DAY2, f"{seed}|{k}") for k in range(40)]   # noqa: E731
    assert picks(1) == picks(1) and picks(1) != picks(2)


def test_p1r_is_never_before_As_entry_on_real_ysxt():
    """REAL YSXT 12-10 daily + 12-11 minutes (WP-1 fixtures); SF_EXCLUDE plays no part in the draw itself."""
    from tests.test_stockfessor_integration import D1, D2, _runners, _ysxt_daily, _ysxt_minutes
    row = next(r for r in _runners(D1) if r["symbol"] == "YSXT")
    d1, why = SU.day1_from(_ysxt_daily(), D2, row)
    assert why is None
    raw = _ysxt_minutes()
    F, bars1 = _frames(raw, D2), LG.bars_from_frame(raw)
    rd = S.read_a(d1, F, bars1)
    a_t = datetime.fromisoformat(rd["entry_t"])
    got = [S.p1r_draw(bars1, F, d1.pdh, D2, k, a_t) for k in range(S.P1_DRAWS)]
    got = [g for g in got if g is not None]
    assert got and all(g[0] >= a_t for g in got)


def test_costs_lower_net_and_R_is_net_over_the_stop():
    raw = _day(reclaim=True)
    bars1 = LG.bars_from_frame(raw)
    ent = S.p3_entry(bars1, DAY2)
    assert ent[0].astimezone(ET).strftime("%H:%M") == "09:30"
    g = S.grade(ent[1], ent[0], bars1, DAY2, SFR.SF_EXIT_RULE)
    assert g["net"] < g["gross"] and g["r"] == pytest.approx(g["net"] / SFR.SF_STOP_PCT)


# ── stats: planted effect, null, Holm, TOO SMALL ──────────────────────────────────────────────────────────────────
def _rows(arm, n, mean, rng, *, cell="2026-03|ge1|t0", rule=SFR.SF_EXIT_RULE, prefix=None, draws=1):
    out = []
    for i in range(n):
        for k in range(draws):
            out.append({"arm": arm, "rule": rule, "variant": None, "draw": (k if draws > 1 else None),
                        "symbol": f"{prefix or arm}{i}", "day2": f"2026-{1 + i % 12:02d}-{1 + i % 27:02d}",
                        "cell": cell, "net": float(mean + rng.normal(0, 3)), "stopped": bool(rng.random() < 0.3),
                        "c1": 2.0, "type": "CS"})
    return out


def test_a_planted_held_half_effect_is_recovered_by_H1_and_a_null_spans_0():
    rng = np.random.default_rng(1)
    h1 = S.contrast(_rows("A", 60, 5.0, rng), _rows("N", 60, 0.0, rng), matched=True, draws=2000)
    assert h1["ci_symbol"][0] > 0 and h1["est"] == pytest.approx(5.0, abs=1.5)
    null = S.contrast(_rows("A", 60, 0.0, rng), _rows("N", 60, 0.0, rng), matched=True, draws=2000)
    assert null["ci_symbol"][0] < 0 < null["ci_symbol"][1]                        # NEG: nothing planted, nothing found
    assert S.verdict(60, 60, null["ci_symbol"], 0.5, 0.1) == "NULL"


def test_matching_reweights_N_to_As_cell_mix():
    w, ok = S.match_weights(["x", "x", "y"], ["x", "y", "y", "z"])
    assert w == [2.0, 0.5, 0.5, 0.0] and ok == [True, True, True]
    _, ok2 = S.match_weights(["q"], ["x"])
    assert ok2 == [False]                                                          # NEG: an A cell with no N is unmatched


def test_verdict_words():
    assert S.verdict(29, 100, [1, 2], 0.01, 1.0) == "TOO SMALL"
    assert S.verdict(100, 29, [1, 2], 0.01, 1.0) == "TOO SMALL"
    assert S.verdict(30, 30, [1, 2], 0.01, 1.0) == "EDGE"
    assert S.verdict(30, 30, [1, 2], 0.01, -1.0) == "NOT SHOWN"                    # NEG: OOS sign disagrees
    assert S.verdict(30, 30, [1, 2], 0.2, 1.0) == "NOT SHOWN"                      # NEG: Holm p over ALPHA
    assert S.verdict(30, 30, [-2, -1], 0.01, -1.0) == "INVERTED"
    assert S.verdict(30, 30, [-1, 1], 0.01, 1.0) == "NULL"
    assert set(S.WORDS) == {"EDGE", "NOT SHOWN", "NULL", "INVERTED", "TOO SMALL"}


def _full(rng, n=40):
    rows = []
    for rule in SFR.SF_EXIT_RULES:
        rows += _rows("A", n, 2.0, rng, rule=rule) + _rows("N", n, 0.0, rng, rule=rule)
        rows += _rows("P1", n, 0.0, rng, rule=rule, prefix="A", draws=3) + _rows("P1r", n, 0.5, rng, rule=rule, prefix="A", draws=3)
        rows += _rows("P2", n, 1.0, rng, rule=rule, prefix="A") + _rows("P3", n, -1.0, rng, rule=rule, prefix="A")
    return rows


def test_holm_on_the_secondaries():
    res = S.analyse(_full(np.random.default_rng(3)), draws=500)
    assert res.get("stopped") is None and res["secondary"]
    keys = list(res["secondary"])
    assert {"A-P1r", "A-P2", "A-P3", f"H1|{S.EXIT_SECONDARY[0]}"} <= set(keys)
    assert [res["secondary"][k]["p_holm"] for k in keys] == holm([res["secondary"][k]["p"] for k in keys])
    assert all(v["p_holm"] is None or v["p_holm"] >= v["p"] for v in res["secondary"].values())
    assert [res["H1"]["p_holm"], res["H2"]["p_holm"]] == holm([res["H1"]["p"], res["H2"]["p"]])


def test_NEGATIVE_too_small_stops_no_secondary_headline():
    rng = np.random.default_rng(4)
    rows = _rows("A", 10, 9.0, rng) + _rows("N", 60, 0.0, rng) + _rows("P1", 10, 0.0, rng, prefix="A", draws=3)
    res = S.analyse(rows, draws=300)
    assert res["H1"]["word"] == res["H2"]["word"] == "TOO SMALL"
    assert res["secondary"] is None and res["sensitivity"] is None and "STOP" in res["stopped"]
    md = S.render_md(res, {"kept": 1, "held": 1, "not_held": 0, "excluded": {}})
    assert "## Secondary" not in md and "TOO SMALL" in md


def test_the_render_says_what_was_not_computed():
    md = S.render_md(S.analyse(_full(np.random.default_rng(5)), draws=300), {"kept": 1, "held": 1, "not_held": 0,
                                                                            "excluded": {}})
    assert all(k in md for k in S.NOT_COMPUTED) and "win rate" in md and "stop rate" in md
    assert "bounce" not in md.lower()


# ── the file cache: stale after a later split; never Mongo ────────────────────────────────────────────────────────
def test_a_cached_day_older_than_a_later_split_is_fetched_again(tmp_path):
    n = {"m": 0}

    def fetch(sym, day):
        n["m"] += 1
        return _day()
    c = S.Cache(tmp_path, minutes=fetch, today=lambda: date(2026, 3, 12))
    assert c.minutes("SYN", DAY2, []) is not None and n["m"] == 1
    assert c.minutes("SYN", DAY2, [{"execution_date": "2026-03-05"}]) is not None and n["m"] == 1   # NEG: older split
    c2 = S.Cache(tmp_path, minutes=fetch, today=lambda: date(2026, 4, 1))
    assert c2.minutes("SYN", DAY2, [{"execution_date": "2026-03-20"}]) is not None and n["m"] == 2
    assert c2.calls["minutes_stale"] == 1
    assert not S.stale("2026-04-01", [{"execution_date": "2026-03-20"}], DAY2)     # NEG: fetched after it


def test_the_real_minute_path_never_touches_mongo(monkeypatch, tmp_path):
    raw = _day()
    raw2 = raw.copy()
    monkeypatch.setattr(dt_data, "_fetch_massive_minute", lambda sym, a, b, *x, **k: raw2)
    c = S.Cache(tmp_path, today=lambda: date(2026, 3, 12))
    got = c.minutes("SYN", DAY2, [])
    assert got is not None and len(got) == len(raw)                               # the autouse guard raises on Mongo


def test_offline_cache_never_fetches(tmp_path):
    def boom(*a, **k):
        raise AssertionError("fetched offline")
    c = S.Cache(tmp_path, offline=True, grouped=boom, splits=boom, daily=boom, minutes=boom, type_dated=boom)
    assert c.grouped(DAY2, True) is None and c.splits("SYN", DAY2) is None and c.minutes("SYN", DAY2, []) is None


# ── end to end on WP-2's grouped fixtures (SYNTHETIC daily frames for the non-YSXT names) ─────────────────────────
def test_end_to_end_stages_refuse_a_changed_freeze_and_keep_ysxt_out(monkeypatch, tmp_path):
    from tests.test_stockfessor_integration import D0, D1, _grouped, _synth_daily, _types, _ysxt_daily, _ysxt_minutes
    rows1 = {r["symbol"]: r for r in N.runners_of(_grouped(D1), _grouped(D0), _types())[0]}

    def daily(sym, now):
        return _ysxt_daily() if sym == "YSXT" else _synth_daily(rows1[sym], D1)
    c = S.Cache(tmp_path / "cache", grouped=lambda day, adj: _grouped(day), splits=lambda s, since: [],
                daily=daily, minutes=lambda sym, day: (_ysxt_minutes() if sym == "YSXT" else None),
                type_dated=lambda s, d: None, today=lambda: date(2026, 12, 13))
    man = S.nominate(c, tmp_path, start=D1, end=D1, types=_types())
    assert len(man["units"]) == 17 and man["excluded"] == {"sf_exclude": 1}
    pc = S.precount(tmp_path)
    assert pc["kept"] == 16 and pc["held"] == 12                                  # 13 held on 12-10, YSXT out
    with pytest.raises(S.StageRefused):
        S.outcomes(c, tmp_path)                                                    # NEG: not frozen yet
    S.freeze(tmp_path)
    oc = S.outcomes(c, tmp_path, draws=5)
    assert all(r["symbol"] != "YSXT" for r in oc["rows"])                          # never in a unit list
    assert {r["symbol"] for r in oc["excluded_line"]} == {"YSXT"}                  # one line with it in
    assert oc["why"].get("no_bars") == 16
    res = S.render(tmp_path, draws=200)
    assert res["H1"]["word"] == "TOO SMALL" and (tmp_path / "results.md").exists()
    m = json.loads((tmp_path / "manifest.json").read_text())
    m["units"] = m["units"][:-1]
    (tmp_path / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(S.StageRefused):
        S.outcomes(c, tmp_path)                                                    # NEG: sha mismatch refuses
