"""Quality + low-vol — the 12-12 audit repairs (defects 1-5, 7, 9 of the study audit).

1 share-count suspects counted, printed and a `run` stop · 2 no key_levels import · 3 the bar's session is
its UTC calendar date · 4 a case-proof px file name · 5 the §5.3 block printed before `run` · 7 the
`run` gate · 9 the variants counter counts what `report()` prints. Negative cases are test_NEG_*.
Synthetic data only; nothing reaches the network or Mongo.
"""
from __future__ import annotations

import ast
import copy
import json
import pickle
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from chart_maps import resiliency_tab as RES
from scripts import quality_lowvol_data as QD
from scripts import quality_lowvol_study as QS
from tests.test_quality_lowvol_study_2026_12_11 import NIGHT, _f_at, _spread_files, make_panel

BACKEND = Path(__file__).resolve().parents[1]


def _ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp() * 1000)


# ── 3. the session of a daily bar ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("stamp,day", [
    ("2026-12-07T02:00:00", "2026-12-07"),       # the week of 12-07, listed names
    ("2026-12-11T02:00:00", "2026-12-11"),
    ("2026-12-04T05:00:00", "2026-12-04"),       # normal EST stamp (00:00 ET)
    ("2026-07-06T04:00:00", "2026-07-06"),       # normal EDT stamp (00:00 ET)
    ("2026-12-11T13:00:00", "2026-12-11"),       # OTC
])
def test_day_of_ms_is_the_utc_calendar_date(stamp, day):
    assert QD._day_of_ms(_ms(stamp)) == day


def test_NEG_the_week_of_12_07_has_no_sunday_and_keeps_the_12_11_close():
    days = ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"]
    closes = [700.0, 701.0, 702.0, 703.0, 705.29]

    def get(path, params):
        return 200, {"results": [{"t": _ms(d + "T02:00:00"), "o": c, "c": c, "v": 1e6} for d, c in zip(days, closes)]}
    df = QD.fetch_bars("SPY", False, start="2026-12-01", end="2026-12-11", get=get)
    assert df["date"].tolist() == days and "2026-12-06" not in df["date"].tolist()
    assert float(df.loc[df["date"] == "2026-12-11", "close"].iloc[0]) == 705.29


# ── 4. one file per ticker on a case-insensitive mount ───────────────────────────────────────────
PAIRS = (("ACIW", "ACIw"), ("ADSW", "ADSw"), ("AAP", "AAp"), ("LOW", "LOw"))


def test_safe_stems_never_collide_case_insensitively():
    for up, lo in PAIRS:
        assert QD._safe(up) == up
        assert QD._safe(up).lower() != QD._safe(lo).lower()
        assert QD._npz_path("/o", up).name.lower() != QD._npz_path("/o", lo).name.lower()
    assert QD._safe("BRK/A") == "BRK_A"                    # the old rule for '/' and ' ' is unchanged


def _rec(t, n=3):
    return {"ticker": t, "dates": [f"2012-06-0{i + 1}" for i in range(n)], "ou": [5.0] * n, "cu": [5.0] * n,
            "vu": [9.0] * n, "ca": [5.0] * n, "divs": [], "splits": [], "stretches": [], "cuts": [], "types": {}}


def test_both_tickers_of_a_case_pair_keep_their_own_file(tmp_path):
    QD.save_ticker(tmp_path, _rec("ACIW", 3))
    QD.save_ticker(tmp_path, _rec("ACIw", 1))
    assert len(QD.load_ticker(tmp_path, "ACIW")["dates"]) == 3
    assert len(QD.load_ticker(tmp_path, "ACIw")["dates"]) == 1


def test_NEG_a_file_holding_another_ticker_is_never_read_or_skipped(tmp_path):
    QD.save_ticker(tmp_path, _rec("ACIw", 1))
    # the old name scheme on a case-insensitive mount: ACIW.npz holds ACIw
    shutil.copy(QD._npz_path(tmp_path, "ACIw"), QD._npz_path(tmp_path, "ACIW"))
    assert QD.load_ticker(tmp_path, "ACIW") is None
    assert QD._stored_ticker(QD._npz_path(tmp_path, "ACIW")) == "ACIw"
    fund = {"0000935036": {"sic": [], "name": "ACI", "fy": [("2012-03-01", "2011-12-31", None, 1.0, "tag", 2.0)],
                           "shares": [], "claims": [("2012-03-01", ("ACIW",))]}}

    def get(path, params):
        if "/v2/aggs/" in path:
            return 200, {"results": [{"t": _ms("2012-06-01T04:00:00"), "o": 5, "c": 5, "v": 9}]}
        return 200, {"results": []}
    ident = QD.fetch_all(fund, tmp_path, end="2012-06-04", get=get, workers=1)
    assert "ACIW" in ident["failed"] and "ACIw" in ident["failed_reasons"]["ACIW"]
    assert ident["skipped_on_disk"] == 0


# ── 2. no key_levels import; the window is still the house year ──────────────────────────────────
def test_NEG_study_never_imports_key_levels():
    tree = ast.parse((BACKEND / "scripts" / "quality_lowvol_study.py").read_text())
    mods = [(n.module or "") + ":" + ",".join(a.name for a in n.names) for n in ast.walk(tree)
            if isinstance(n, ast.ImportFrom)] + [a.name for n in ast.walk(tree) if isinstance(n, ast.Import)
                                                 for a in n.names]
    assert not [m for m in mods if "key_levels" in m]
    assert QS.LV_WINDOW is RES.KL.YEAR_BARS and QS.LV_WINDOW == 252


# ── 1. share-count suspects ──────────────────────────────────────────────────────────────────────
def test_share_suspects_flag_both_sides_at_the_constant():
    r = QS.SHARE_SUSPECT_RATIO
    fund = {"A": {"shares": [("2012-03-01", "2011-12-31", 1e8), ("2013-03-01", "2012-12-31", 1e8),
                             ("2014-03-01", "2013-12-31", 1e8 / r), ("2015-03-01", "2014-12-31", 1e8 * r),
                             ("2016-03-01", "2015-12-31", 1e8)]}}
    s = QS.share_suspects(fund)
    assert s[("A", "2014-03-01", "2013-12-31")]["side"] == "low"
    assert s[("A", "2015-03-01", "2014-12-31")]["side"] == "high"
    assert len(s) == 2


def test_NEG_share_suspects_leave_ordinary_moves_and_single_rows():
    r = QS.SHARE_SUSPECT_RATIO
    fund = {"A": {"shares": [("2012-03-01", "2011-12-31", 1e8), ("2013-03-01", "2012-12-31", 1e8 / r * 1.01),
                             ("2014-03-01", "2013-12-31", 1e8 * r * 0.99), ("2015-03-01", "2014-12-31", 1e8)]},
            "B": {"shares": [("2012-03-01", "2011-12-31", 7.0)]}}
    assert QS.share_suspects(fund) == {}


def _suspect_panel():
    p = make_panel(n=16, seed=4)
    lo, hi = p["cik"][0], p["cik"][1]
    p["fund"][lo]["shares"] = [(a, b, 1e8 / 100 if a == "2012-03-01" else v) for a, b, v in p["fund"][lo]["shares"]]
    p["fund"][hi]["shares"] = [(a, b, 1e8 * 100 if a == "2012-03-01" else v) for a, b, v in p["fund"][hi]["shares"]]
    return p, lo, hi


def test_suspect_months_count_e8_low_and_w_high(monkeypatch):
    p, lo, hi = _suspect_panel()
    monkeypatch.setattr(QS, "EXCLUDE_SHARE_SUSPECT", False)     # the x100 row straddles the NEW 1e-4 bound: keep it in W
    forms = QS.formation_days(p["days"], first="2012-01-01", last="2013-10-31")
    feats = [QS.features(p, f) for f in forms]
    f = forms.index(_f_at(p, "2012-06"))
    assert feats[f].loc[lo, "reason"] == "E8" and feats[f].loc[hi, "in_w"]
    sm = QS.suspect_months(p, feats, forms)
    n12 = sum(1 for x in forms if "2012-03-01" <= p["days"][x] < "2013-03-01")
    assert sm["e8_low_months"] == n12 and sm["e8_low_ciks"] == 1
    assert sm["w_months"] == n12 and sm["w_ciks"] == 1
    lines = QS.sanity_feats(p, feats, forms)
    old_line = [x for x in lines if x.startswith("share-count suspects OLD test")]
    assert len(old_line) == 1 and "STOP" not in old_line[0]          # the OLD test is printed only, never a stop
    assert any(x.startswith("share-count suspects NEW test") and "STOP" in x for x in lines)  # rule off: a stop


def test_NEG_clean_shares_print_no_stop():
    p = make_panel(n=12, seed=4)
    forms = QS.formation_days(p["days"], first="2012-01-01", last="2013-10-31")
    feats = [QS.features(p, f) for f in forms]
    sm = QS.suspect_months(p, feats, forms)
    assert sm["rows_n"] == 0 and sm["e8_low_months"] == 0 and sm["w_months"] == 0
    assert not any("STOP" in x for x in QS.sanity_feats(p, feats, forms))


# ── 7. the run gate ──────────────────────────────────────────────────────────────────────────────
def _ready(out: Path, p, *, asf=None, today=True):
    (out / "panel.pkl").write_bytes(pickle.dumps(p))
    _spread_files(out, p)
    if asf is not False:
        (out / "asfiled.json").write_text(json.dumps(asf or {"vx_later_examples": [], "stopped": None,
                                                             "ciks": 3, "sampled": 3}))
    if today:
        (out / "today.json").write_text(json.dumps({"top": [], "as_of": p["meta"].get("as_of")}))


RUN = ["--stage", "run", "--prereg-commit", "abc123", "--run-date", "2026-12-12", "--baskets", "4", "--draws", "10"]


@pytest.mark.parametrize("case", ["no_asfiled", "no_today", "vx_later", "stopped", "short_panel", "suspects"])
def test_NEG_run_refuses_on_each_missing_prerequisite(tmp_path, case, capsys, monkeypatch):
    p = make_panel(n=12, seed=6)
    asf, today = None, True
    if case == "no_asfiled":
        asf = False
    elif case == "no_today":
        today = False
    elif case == "vx_later":
        asf = {"vx_later_examples": [{"cik": "1"}], "stopped": None}
    elif case == "stopped":
        asf = {"vx_later_examples": [], "stopped": "sec.gov 429"}
    elif case == "short_panel":
        p["meta"]["as_of"] = "2026-12-11"
    elif case == "suspects":
        p, _, _ = _suspect_panel()
        monkeypatch.setattr(QS, "EXCLUDE_SHARE_SUSPECT", False)  # excluded suspects are not read; kept ones are
    _ready(tmp_path, p, asf=asf, today=today)
    assert QS.main(RUN + ["--out", str(tmp_path)], now=NIGHT) == 2
    assert "REFUSED: run's prerequisites" in capsys.readouterr().err
    assert not (tmp_path / "run.done").exists() and not (tmp_path / "runs.jsonl").exists()


def test_run_gate_is_empty_when_every_prerequisite_holds(tmp_path):
    p = make_panel(n=12, seed=6)
    _ready(tmp_path, p)
    forms = QS._forms_for(p)
    assert QS.run_gate(tmp_path, p, [QS.features(p, f) for f in forms], forms) == []


def test_NEG_smoke_is_not_gated(tmp_path):
    p, _, _ = _suspect_panel()
    p["meta"]["limit"] = 200
    (tmp_path / "panel.pkl").write_bytes(pickle.dumps(p))
    assert QS.main(["--stage", "run", "--out", str(tmp_path), "--baskets", "4", "--draws", "10"], now=NIGHT) == 0
    art = json.loads((tmp_path / "quality_lowvol_smoke.json").read_text())
    assert art["status"] == "smoke" and any("share-count suspects" in x for x in art["panel_sanity"])


# ── 5. the §5.3 block ────────────────────────────────────────────────────────────────────────────
def _identity_panel(*, hans=True, aapl_vol=15051433.0, gap=True, rename=True):
    p = make_panel(n=8, seed=9, start="2011-01-03", end="2016-12-30", newest="2016-10-31")
    d = p["days"].index("2012-01-09")
    p["ticker_at"][0] = ([(0, "HANS")] if hans else []) + [(d, "MNST")]
    a = np.asarray(p["adjc"], np.float64)
    a[d, 0] = a[d - 1, 0] * 95.92 / 95.38
    p["adjc"] = a.astype(np.float32)
    from tests.test_quality_lowvol_study_2026_12_11 import rebuild_returns
    rebuild_returns(p)
    d2 = p["days"].index("2012-06-29")
    p["ticker_at"][1] = [(0, "AAPL")]
    p["vol"][d2, 1] = aapl_vol
    p["ticker_at"][2] = [(0, "ABT")]
    p["ticker_at"][3] = [(0, "HPQ")]
    if gap:
        p["gap_days"][2] = [p["days"].index("2013-01-02")]
        p["gap_days"][3] = [p["days"].index("2015-11-02")]
    if rename:
        p["meta"]["rename_breaks"] = [{"cik": "x", "from": "PCS", "to": "TMUS", "last": "2013-04-30", "first": "2013-05-01"}]
    p["cik"][4] = "0000004281"
    return p


def test_sanity_checks_pass_on_the_design_facts():
    res = {label: ok for label, ok, _ in QS.sanity_checks(_identity_panel())}
    assert res == {"HANS -> MNST": True, "PCS -> TMUS in rename_breaks": True, "AAPL vol 2012-06-29": True,
                   "ABT 2013-01-02 in gap_days": True, "HPQ 2015-11-02 in gap_days": True,
                   "CIK 0000004281 bars": True}


def test_NEG_sanity_checks_fail_when_a_fact_is_missing():
    res = {label: ok for label, ok, _ in QS.sanity_checks(_identity_panel(hans=False, aapl_vol=421440124.0,
                                                                          gap=False, rename=False))}
    assert not any(res[k] for k in ("HANS -> MNST", "PCS -> TMUS in rename_breaks", "AAPL vol 2012-06-29",
                                    "ABT 2013-01-02 in gap_days", "HPQ 2015-11-02 in gap_days"))
    lines = QS.panel_sanity(_identity_panel(hans=False))
    assert any(x.startswith("HANS -> MNST: FAIL") for x in lines)


def test_panel_sanity_prints_the_feature_block():
    p = _identity_panel()
    forms = QS._forms_for(p)
    feats = [QS.features(p, f) for f in forms]
    lines = QS.panel_sanity(p, feats, forms)
    for want in ("share-count suspects", "top 20 W caps 2015-06-30", "eligible W/G by year", "E2 ",
                 "ew_w vs IWB", "ew_w vs RSP", "ew_w vs IWM", "HANS -> MNST: OK", "AAPL vol 2012-06-29: OK"):
        assert any(want in x for x in lines), want
    assert any(x.startswith("top caps 2020-06: no formation") for x in lines)
    assert not any("share-count" in x for x in QS.panel_sanity(p))          # NEG: no feats -> panel lines only


# ── 9. the variants counter ──────────────────────────────────────────────────────────────────────
def _art():
    full = {"n_periods": 10, "random": {"plain": {}, "tier": {}}, "net": {"alpha_at_stress_pct": 1.0},
            "bonferroni_pass": False}
    return {"arms": {"q": {"full": full, "is": {"n_periods": 5, "net": {"alpha_at_stress_pct": 1.0}},
                           "oos": {"n_periods": 0}},
                     "spy": {"full": {"n_periods": 10, "net": {}}}},
            "costs": {"breakeven_mult": {"q": 1.0, "lv": None}},
            "survivorship": {"survivors_only_gap": {"q": {}, "ew_w": {}}, "survivors_only_baskets": {"q_plain": {}},
                             "delist_zero": {"q": {}, "ew_g": {}}, "gap_neutral": {"q": {}}},
            "halves": {"date": [], "cik_even": {}, "cik_odd": {}}, "reference_etfs": {"IWB": {}}}


def test_variants_counter_counts_every_printed_variant():
    # q full 1 + 2 baskets + stress + bonferroni = 5; q is 1 + stress = 2; spy full 1; breakeven 2;
    # survivorship 2 + 1 + 2 + 1 = 6; halves 2; ETF 1
    assert QS.variants_looked_at(_art()) == 5 + 2 + 1 + 2 + 6 + 2 + 1
    txt = QS.report({**_art(), "variants_looked_at": 19})
    assert "survivors-only baskets" in txt and "COMPANY HALVES" in txt and "REFERENCE ETFs" in txt
    assert "net alpha at 2x cost" in txt and "variants looked at: 19" in txt


def test_NEG_variants_counter_skips_empty_splits_and_the_date_half():
    a = _art()
    base = QS.variants_looked_at(a)
    a["arms"]["q"]["oos"] = {"n_periods": 0, "random": {"plain": {}}}
    a["halves"]["date"] = {"x": 1}
    assert QS.variants_looked_at(a) == base
    a["survivorship"]["gap_neutral"]["ew_w"] = {}
    assert QS.variants_looked_at(a) == base + 1
