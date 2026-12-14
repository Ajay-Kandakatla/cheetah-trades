"""Quality + low-vol — the 12-13 critic fixes to the first-filed swap (Ajay's pick "Use first-filed").

HIGH only a fact filed on or before the vX filing date can replace a vX value (AZZ 2013, MARA 2022 shapes);
     an Assets value with SEC facts only after it is kept, "vx_unverifiable" · MEDIUM the W / G rows the swap
     moves are counted and printed (`wg_diff`) · LOW the revenues - cost check takes the earliest-filed fact
     over every tag (CIK 0001094285 2012 shape), not the first tag in order. Negative cases are test_NEG_*.
Synthetic data only; nothing reaches the network or Mongo.
"""
from __future__ import annotations

import copy
import json
import pickle

import pandas as pd
import pytest

from scripts import quality_lowvol_data as QD
from scripts import quality_lowvol_study as QS
from tests.test_quality_lowvol_study_2026_12_11 import NIGHT, make_panel


def _f(end, filed, val, form="10-K", start=None):
    return (start, end, filed, form, val)


# ── HIGH: a fact filed after vX's own filing never replaces vX ──────────────────────────────────────
AZZ_S, AZZ_E, AZZ_FD = "2012-03-01", "2013-02-28", "2013-04-29"
AZZ_VX = 570_594_238.0 - 406_421_677.0                                           # 164,172,561 = the original 10-K


def _azz():
    return {"Assets": [_f(AZZ_E, AZZ_FD, 900.0)],
            "GrossProfit": [_f(AZZ_E, "2015-04-22", 164_173_000.0, start=AZZ_S)],       # a later 10-K's comparative
            "SalesRevenueNet": [_f(AZZ_E, AZZ_FD, 570_594_238.0, start=AZZ_S)],
            "CostOfGoodsSold": [_f(AZZ_E, AZZ_FD, 406_421_677.0, start=AZZ_S)]}


def test_azz_shape_a_later_grossprofit_comparative_never_replaces_the_original_filing():
    row = (AZZ_FD, AZZ_E, AZZ_S, AZZ_VX, "tag", 900.0)
    new, pv = QS.swap_fy_row(row, _azz())
    assert new == row                                                             # value AND date kept
    assert pv["gp"] == "vx_firstfiled" and pv["gp_cov"] == "gp_checked" and pv["gp_tag_after_vx"]
    assert pv["gp_ff"] == [AZZ_VX, AZZ_FD, "SalesRevenueNet-CostOfGoodsSold"]


def test_NEG_azz_shape_with_the_grossprofit_fact_filed_by_the_vx_date_still_swaps():
    f = _azz()
    f["GrossProfit"] = [_f(AZZ_E, "2013-04-01", 164_173_000.0, start=AZZ_S)]
    new, pv = QS.swap_fy_row((AZZ_FD, AZZ_E, AZZ_S, AZZ_VX, "tag", 900.0), f)
    assert pv["gp"] == "swapped_to_firstfiled" and pv["gp_cov"] is None and new[3] == 164_173_000.0
    assert new[0] == AZZ_FD                                                       # the Assets value keeps the vX date


def test_mara_shape_an_amendment_filed_years_later_never_wins():
    s, e, fd = "2022-01-01", "2022-12-31", "2023-03-16"
    facts = {"Assets": [_f(e, fd, 50.0)],
             "GrossProfit": [_f(e, "2024-05-24", -33_671_000.0, "10-K/A", start=s)],
             "Revenues": [_f(e, fd, 117_753_000.0, start=s)],
             "CostOfRevenue": [_f(e, fd, 151_426_000.0, start=s)]}
    row = (fd, e, s, -33_673_000.0, "tag", 50.0)
    new, pv = QS.swap_fy_row(row, facts)
    assert new == row and pv["gp_cov"] == "gp_checked" and pv["gp"] == "vx_firstfiled"


def test_NEG_mara_shape_with_no_original_rev_cost_is_unverifiable_never_swapped():
    s, e, fd = "2022-01-01", "2022-12-31", "2023-03-16"
    facts = {"Assets": [_f(e, fd, 50.0)], "GrossProfit": [_f(e, "2024-05-24", -33_671_000.0, "10-K/A", start=s)]}
    row = (fd, e, s, -33_673_000.0, "tag", 50.0)
    new, pv = QS.swap_fy_row(row, facts)
    assert new == row and pv["gp"] == "gp_unverifiable" and pv["gp_why"] == "filed_after_vx"
    facts["Revenues"] = [_f(e, "2024-05-24", 1.0, start=s)]                       # rev / cost only later too
    facts["CostOfRevenue"] = [_f(e, "2024-05-24", 1.0, start=s)]
    new, pv = QS.swap_fy_row(row, facts)
    assert new == row and pv["gp_why"] == "filed_after_vx"
    new, pv = QS.swap_fy_row(row, {"Assets": [_f(e, fd, 50.0)]})                   # NEG: no SEC fact at all
    assert new == row and pv["gp_cov"] == "gp_no_sec_fact" and pv["gp"] == "vx_no_sec_fact"


@pytest.mark.parametrize("facts", [
    [_f("2019-12-31", "2020-05-11", 2.0, "10-Q")],                                 # a later 10-Q comparative (Cryoport)
    [_f("2019-12-31", "2020-05-11", 2.0, "10-Q"), _f("2019-12-31", "2021-03-01", 3.0)],
])
def test_assets_with_sec_facts_only_after_the_vx_date_are_kept_unverifiable(facts):
    row = ("2020-03-10", "2019-12-31", "2019-01-01", None, None, 412.0)
    new, pv = QS.swap_fy_row(row, {"Assets": facts})
    assert new == row and pv["assets"] == "vx_unverifiable" and pv["assets_ff"][1] == "2020-05-11"


def test_NEG_assets_fact_on_the_vx_date_swaps_and_the_date_never_moves_later():
    row = ("2020-03-10", "2019-12-31", "2019-01-01", None, None, 412.0)
    for filed in ("2020-03-10", "2020-02-01"):
        new, pv = QS.swap_fy_row(row, {"Assets": [_f("2019-12-31", filed, 400.0), _f("2019-12-31", "2021-01-01", 9.0)]})
        assert pv["assets"] == "swapped_to_firstfiled" and new[5] == 400.0 and new[0] == filed <= row[0]


def test_swap_counts_unverifiable_assets_and_row_dates():
    fund = {"1": {"name": "A", "claims": [("2020-01-01", ("AA",))],
                  "fy": [("2020-03-10", "2019-12-31", "2019-01-01", None, None, 412.0),
                         ("2019-03-10", "2018-12-31", "2018-01-01", None, None, 300.0)]}}
    facts = {"Assets": [_f("2019-12-31", "2020-05-11", 2.0, "10-Q"), _f("2018-12-31", "2019-03-01", 299.0)]}
    summ = QS.firstfiled_swap(fund, ["1"], fetch=lambda cik, c: facts.get(c, []))
    assert summ["assets"]["vx_unverifiable"] == 1 and summ["assets"]["swapped_to_firstfiled"] == 1
    assert summ["row_dates"] == {"same": 1, "earlier": 1, "later": 0}
    assert summ["assets_unverifiable_rows"][0]["ticker"] == "AA" and summ["assets_unverifiable_rows"][0]["vx"] == 412.0
    assert set(QS.FF_LISTS) <= set(summ)


# ── LOW: filing date beats tag order in revenues - cost ──────────────────────────────────────────
S12, E12, FD12 = "2011-01-02", "2012-01-01", "2012-02-29"


def _cik1094285():
    return {"Assets": [_f(E12, FD12, 10.0)], "GrossProfit": [],
            "Revenues": [_f(E12, "2014-02-25", 690.0, start=S12)],                   # the first tag, a later filing
            "SalesRevenueNet": [_f(E12, FD12, 1_941.9, start=S12)],
            "CostOfGoodsSold": [_f(E12, FD12, 1_290.7, start=S12), _f(E12, "2014-02-25", 1_290.8, start=S12)]}


def test_vx_equal_only_to_a_later_derivation_is_swapped_to_the_original_filing():
    row = (FD12, E12, S12, 690.0 - 1_290.8, "tag", 10.0)                          # -600.8 = the 2014 derivation
    new, pv = QS.swap_fy_row(row, _cik1094285())
    assert pv["gp_cov"] == "gp_swapped" and pv["gp"] == "swapped_to_firstfiled"
    assert new[3] == pytest.approx(1_941.9 - 1_290.7) and new[0] == FD12
    assert pv["gp_ff"][1:] == [FD12, "SalesRevenueNet-CostOfGoodsSold"]


def test_NEG_vx_equal_to_the_original_filing_derivation_is_checked_whatever_the_tag_order():
    row = (FD12, E12, S12, 1_941.9 - 1_290.7, "tag", 10.0)
    new, pv = QS.swap_fy_row(row, _cik1094285())
    assert new == row and pv["gp_cov"] == "gp_checked"
    row = (FD12, E12, S12, 12_345.0, "tag", 10.0)                                 # NEG: vX equals nothing -> kept
    new, pv = QS.swap_fy_row(row, _cik1094285())
    assert new == row and pv["gp_cov"] == "gp_unverifiable" and pv["gp_why"] == "no_match"


def test_a_same_filing_tie_across_tags_counts_both_and_the_ask_order_picks_the_swap_value():
    f = _cik1094285()
    f["Revenues"] = [_f(E12, FD12, 2_000.0, start=S12)]                           # same filing as SalesRevenueNet
    assert QS.swap_fy_row((FD12, E12, S12, 1_941.9 - 1_290.7, "tag", 10.0), f)[1]["gp_cov"] == "gp_checked"
    new, pv = QS.swap_fy_row((FD12, E12, S12, 1_941.9 - 1_290.8, "tag", 10.0), f)
    assert pv["gp_cov"] == "gp_swapped" and new[3] == pytest.approx(2_000.0 - 1_290.7)
    assert pv["gp_ff"][2] == "Revenues-CostOfGoodsSold"


def test_fetch_facts_asks_every_revenue_tag_when_the_grossprofit_fact_is_later():
    asked = []
    facts = {"GrossProfit": [_f(AZZ_E, "2015-04-22", 1.0, start=AZZ_S)],
             "Revenues": [_f(AZZ_E, AZZ_FD, 5.0, start=AZZ_S)]}
    rows = [(AZZ_FD, AZZ_E, AZZ_S, 4.0, "tag", 9.0)]
    out = QS.fetch_facts("1", rows, lambda cik, c: asked.append(c) or facts.get(c, []))
    assert asked == ["Assets", "GrossProfit"] + list(QS.GP_REV_TAGS) + list(QS.GP_COST_TAGS)
    assert set(out) == set(asked)


def test_NEG_fetch_facts_reads_no_rev_cost_when_the_grossprofit_fact_is_filed_by_the_vx_date():
    asked = []
    facts = {"GrossProfit": [_f(AZZ_E, AZZ_FD, 1.0, start=AZZ_S)]}
    QS.fetch_facts("1", [(AZZ_FD, AZZ_E, AZZ_S, 4.0, "tag", 9.0)], lambda cik, c: asked.append(c) or facts.get(c, []))
    assert asked == ["Assets", "GrossProfit"]
    assert QS.fetch_facts("1", [(AZZ_FD, AZZ_E, AZZ_S, 4.0, "tag", 9.0)],
                          lambda cik, c: None if c == "SalesRevenueNet" else []) is None   # NEG: a failed read


# ── MEDIUM: the W / G rows the swap moves ───────────────────────────────────────────────────────
def _ft(w, g):
    idx = sorted(set(w) | set(g) | {"Z"})
    return pd.DataFrame({"in_w": [c in w for c in idx], "in_g": [c in g for c in idx]}, index=idx)


def _wg_panel():
    fy_vx = [("2019-03-01", "2018-12-31", "2018-01-01", 5.0, "tag", 10.0),
             ("2020-03-01", "2019-12-31", "2019-01-01", 5.0, "tag", 10.0)]
    fy = [fy_vx[0], ("2020-09-01",) + fy_vx[1][1:]]                                # the 2019 row dated later
    return {"days": ["2020-04-01", "2020-10-01"],
            "fund": {"A": {"fy_vx": fy_vx, "fy": fy, "claims": [("2019-01-01", ("AAA",))]},
                     "B": {"fy_vx": fy_vx, "fy": list(fy_vx), "claims": [("2019-01-01", ("BBB",))]}}}


def test_wg_diff_counts_lost_and_gained_rows_and_the_fy_row_each_lost_row_reads():
    p = _wg_panel()
    d = QS.firstfiled_wg_diff(p, [_ft("AB", "AB"), _ft("AB", "A")], [_ft("B", "B"), _ft("AB", "AB")], [0, 1])
    assert d["w_lost"] == 1 and d["g_lost"] == 1 and d["g_gained"] == 1 and d["w_gained"] == 0
    assert d["g_lost_older_fy_row"] == 1 and d["w_lost_older_fy_row"] == 1     # A at f0 reads 2018 instead of 2019
    assert d["ciks_losing_g"] == 1 and d["top_g_lost"] == [{"cik": "A", "ticker": "AAA", "g_rows": 1}]


def test_NEG_wg_diff_is_zero_on_identical_features_and_absent_without_vx_features():
    p = _wg_panel()
    same = [_ft("AB", "AB"), _ft("AB", "A")]
    d = QS.firstfiled_wg_diff(p, same, copy.deepcopy(same), [0, 1])
    assert d["w_lost"] == d["g_lost"] == d["w_gained"] == d["g_gained"] == d["ciks_losing_g"] == 0
    assert "wg_diff" not in QS.firstfiled_g_shares(p, same, [0, 1])
    assert "W/G rows moved" not in "\n".join(QS.firstfiled_lines({"g_shares": {"g_rows": 3}}))
    line = QS.firstfiled_lines({"g_shares": {"g_rows": 3, "wg_diff": {"w_lost": 7, "g_lost": 4}}})[-1]
    assert "W lost 7" in line and "G lost 4" in line


def _ff_fetch(cik, concept):
    if concept == "Assets":
        return [_f(f"{y}-12-31", f"{y + 1}-02-01", 999.0) for y in range(2008, 2014)]
    return []


def test_stage_rerun_starts_from_the_vx_rows_and_asfiled_carries_the_wg_diff(tmp_path, monkeypatch, capsys):
    p = make_panel(n=12, seed=6)
    (tmp_path / "panel.pkl").write_bytes(pickle.dumps(p))
    (tmp_path / "fund.pkl").write_bytes(pickle.dumps({"fund": copy.deepcopy(p["fund"]), "manifest": {}}))
    monkeypatch.setattr(QD, "sec_concept_cached", lambda cik, c, cache, **k: _ff_fetch(cik, c))
    assert QS.main(["--stage", "firstfiled", "--out", str(tmp_path)], now=NIGHT) == 0
    first = json.loads((tmp_path / "firstfiled.json").read_text())
    assert set(first["g_shares"]["wg_diff"]) >= {"w_lost", "g_lost", "w_gained", "g_gained", "top_g_lost"}
    assert first["row_dates"]["later"] == 0
    pn = QS._load_pickle(tmp_path / "panel.pkl")
    c = p["cik"][0]
    pn["fund"][c]["fy"] = [(r[0], r[1], r[2], -1.0, r[4], -1.0) for r in pn["fund"][c]["fy"]]   # NEG: corrupt it
    (tmp_path / "panel.pkl").write_bytes(pickle.dumps(pn))
    assert QS.main(["--stage", "firstfiled", "--out", str(tmp_path)], now=NIGHT) == 0
    again = json.loads((tmp_path / "firstfiled.json").read_text())
    for k in ("assets", "gross_profit", "gp_cov", "row_dates"):
        assert again[k] == first[k]
    assert again["g_shares"]["wg_diff"] == first["g_shares"]["wg_diff"]
    pn2 = QS._load_pickle(tmp_path / "panel.pkl")
    assert pn2["fund"][c]["fy"][0][5] == 999.0 and pn2["fund"][c]["fy"][0][3] != -1.0
    assert QS.main(["--stage", "asfiled", "--out", str(tmp_path)], now=NIGHT) == 0
    out = capsys.readouterr().out
    asf = json.loads((tmp_path / "asfiled.json").read_text())
    assert asf["firstfiled"]["g_shares"]["wg_diff"] == first["g_shares"]["wg_diff"]
    assert "first-filed W/G rows moved" in out and "row dates vs vX" in out
