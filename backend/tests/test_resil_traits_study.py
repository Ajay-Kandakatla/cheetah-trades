"""resil_traits_study (design 3.12, rt-main): the CLI gates, the --limit
smoke writes no result, an end-to-end run on a synthetic store, import scope.
No network, no Mongo."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from scripts import resil_traits_data as D
from scripts import resil_traits_stats as S
from scripts import resil_traits_study as ST
from scripts import resiliency_study as RS

BACKEND = Path(__file__).resolve().parents[1]
NIGHT = datetime(2026, 12, 7, 21, 0, tzinfo=D.ET)
TEN = datetime(2026, 12, 8, 10, 0, tzinfo=D.ET)
FORBIDDEN = ("raw_pp", "adj_pp", "matched_pp", "slope_pp", "specific_pp", "_ci", "verdict")


def _synthetic(tmp_path, monkeypatch, names=60):
    monkeypatch.setitem(S.SIM_WORLD, "names", names)
    for seed in range(1, 40):
        w = S.zero_alpha_world(seed)
        legs = D.usable(D.selloff_legs(w["days"], w["spy"], D.TIERS[D.PRIMARY_TIER]))
        if len(legs) >= 4:
            break
    tickers = ["SPY"] + [f"N{i:03d}" for i in range(names)]
    st = D.empty_store(tickers, w["days"])
    st.c[0] = w["spy"]
    st.c[1:] = w["px"]
    st.o[:], st.h[:], st.l[:] = st.c, st.c * 1.01, st.c * 0.99
    st.v[:] = 2e6
    types = {t: "CS" for t in tickers[1:]}
    types["SPY"] = "ETF"
    starts = sorted({g["peak"] for x in D.TIERS.values() for g in D.usable(D.selloff_legs(w["days"], w["spy"], x))})
    st.maps = [{"date": d, "types": types, "figi": {}} for d in starts + [w["days"][-1]]]
    D.save_store(st, tmp_path / "bars.npz")
    meta = {"as_of": w["days"][-1], "complete": True, "requests": {"grouped_fetch": 0, "types_calls": 0,
                                                                     "splits_calls": 0},
            "cache_validation": {"gate_ok": True, "disagree": []},
            "split_validation": {"gate_ok": True, "flagged_list": []}, "stitch": {"n_links": 0, "not_linked": {}},
            "cohort": "point_in_time_listed", "screen_universe": tickers[1:31]}
    (tmp_path / "fetch_meta.json").write_text(json.dumps(meta))
    return st


def _kw(tmp_path):
    return {"sector_fn": lambda: {f"N{i:03d}": ("Technology" if i % 2 else "Energy") for i in range(60)},
            "etf_fn": lambda s: set(), "mcap_fn": lambda syms, closes: {s: 1e9 for s in syms[::2]},
            "scan_path": str(tmp_path / "no_scan.json")}


def test_NEG_refuses_inside_the_session(tmp_path):
    assert ST.main(["smoke", "--out", str(tmp_path)], now=TEN, block=False) == 2
    assert ST.main(["analyse", "--out", str(tmp_path), "--prereg-commit", "x"], now=TEN, block=False) == 2


def test_NEG_analyse_needs_prereg_and_fetch_meta(tmp_path):
    assert ST.main(["analyse", "--out", str(tmp_path)], now=NIGHT, block=False) == 2
    assert ST.main(["analyse", "--out", str(tmp_path), "--prereg-commit", "x"], now=NIGHT, block=False) == 2


def test_NEG_analyse_refuses_a_failed_gate(tmp_path):
    (tmp_path / "fetch_meta.json").write_text(json.dumps({"complete": False, "cache_validation": {"gate_ok": True},
                                                          "split_validation": {"gate_ok": True}}))
    assert ST.main(["analyse", "--out", str(tmp_path), "--prereg-commit", "x"], now=NIGHT, block=False) == 2


def test_NEG_fund_without_rows_refuses(tmp_path):
    assert ST.main(["fund", "--out", str(tmp_path), "--prereg-commit", "x"], now=NIGHT, block=False) == 2
    assert ST.main(["fund", "--out", str(tmp_path)], now=NIGHT, block=False) == 2


def test_NEG_limit_run_prints_and_writes_no_result_C10(tmp_path, monkeypatch, capsys):
    _synthetic(tmp_path, monkeypatch)
    rc = ST.main(["analyse", "--out", str(tmp_path), "--limit", "20", "--workers", "1"], now=NIGHT, block=False,
                 **_kw(tmp_path))
    assert rc == 0
    out = capsys.readouterr().out
    assert "stride sample" in out and "S:correction:" in out
    for f in ST.RESULT_FILES:
        assert not (tmp_path / f).exists()
    for f in tmp_path.iterdir():
        if f.suffix in (".json", ".md", ".txt"):
            txt = f.read_text()
            if f.name == "fetch_meta.json":
                continue
            assert not any(k in txt for k in FORBIDDEN), f.name
    assert not any(k in out for k in FORBIDDEN)


def test_end_to_end_on_a_synthetic_store(tmp_path, monkeypatch):
    _synthetic(tmp_path, monkeypatch)
    rc = ST.main(["analyse", "--out", str(tmp_path), "--prereg-commit", "abc123", "--workers", "1",
                  "--sim-seeds", "1"], now=NIGHT, block=False, **_kw(tmp_path))
    assert rc == 0
    art = json.loads((tmp_path / "resil_traits_measured.json").read_text())
    lit = json.loads((tmp_path / "measured_literal.json").read_text())
    assert lit == json.loads(S.dumps(S.measured_literal(art)))
    prim = art["tiers"][D.PRIMARY_TIER]
    assert set(prim["traits"]) == set(art["family"]["keys"])
    assert art["family"]["size"] == len(D.PRICE_TRAITS) + 2 + len(D.FUND_TRAITS)
    for k, t in prim["traits"].items():
        assert t["verdict"] in ("too_small", "selloff_specific", "general_trait", "no_signal")
    for k in D.FUND_TRAITS:
        assert prim["traits"][k]["verdict"] == "too_small"
    assert art["after_low"]["stop_out_rate"] is None
    assert art["after_low_book_p185"]["verdict"] is None
    rep = (tmp_path / "report_tables.md").read_text()
    assert S.banned_words(rep) == [] and "Not advice" in rep
    today = json.loads((tmp_path / "today_names.json").read_text())
    assert {"read_on", "open_leg", "sentence"} <= set(today)
    for tier in D.TIERS:
        if tier != D.PRIMARY_TIER:
            assert all(t.get("verdict") is None for t in art["tiers"][tier]["traits"].values())


_ALLOWED = {
    "__future__.annotations", "argparse", "json", "pickle", "sys", "time", "gzip", "math", "os", "zlib",
    "concurrent.futures.ThreadPoolExecutor", "datetime.datetime", "datetime.date", "pathlib.Path",
    "typing.Optional", "zoneinfo.ZoneInfo", "dataclasses.dataclass", "dataclasses.field",
    "types.SimpleNamespace", "numpy", "pandas", "multiprocessing", "re",
    "catalysts.promo_curate", "catalysts.promo_circuit", "chart_maps.drop10_tab", "chart_maps.high_beta_tab",
    "chart_maps.resiliency_tab", "chart_maps.gajjala.constants", "rotation.tracker", "scripts.high_beta_study",
    "scripts.resiliency_study", "scripts.explosive_study.MIN_BUCKET_N", "sepa.beta", "sepa.massive_fundamentals",
    "sepa.prices", "sepa.symbols", "sepa.rs_rank", "sepa.stage", "sepa.trend_template", "sepa.volume",
    "sepa.universe", "sepa.longterm", "setups.episodic_pivot", "short_interest.ssr_corp",
    "supply_demand.hot_pullback", "supply_demand.demand_reentry", "trading.safety_floor",
    "massive_keys.stocks_key", "scripts.resil_traits_data", "scripts.resil_traits_rows",
    "scripts.resil_traits_stats", "scripts.resiliency_study", "chart_maps.resiliency_tab"}


def test_import_scope():
    for name in ("resil_traits_data.py", "resil_traits_rows.py", "resil_traits_stats.py", "resil_traits_study.py"):
        mods = RS.imported_modules(str(BACKEND / "scripts" / name))
        assert not any("key_levels" in m for m in mods), name
        bad = sorted(m for m in mods if m not in _ALLOWED)
        assert not bad, (name, bad)
