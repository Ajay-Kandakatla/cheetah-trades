"""🇸🇪 Qullamaggie tab — every Δ line on % net only (2026-12-13, audit round 3 defect 1, MEDIUM).

The "By half of the dates" and "Without its best trades" lines were built from the per-event Δ R
(qulla_study_stats.family_numbers) and served as plain "R", beside the matched-entry line that says Δ R is his call.
They now carry qulla_tab.DELTA_R_NOT_SERVED; their numbers are still parsed strictly and never served.

Ajay 2026-12-13: "I need his setup with scanners and watch list and find stocks like he does and find other pages
where his strategies are mentioned"
"""
from __future__ import annotations

import json
import re

from chart_maps import qulla_tab as QT
from tests.test_qulla_tab_2026_12_13 import _fam, _measured

R_NUMBER = re.compile(r"\d\s*R\b")             # a number followed by an R unit, e.g. "+0.10R"
DELTA_HEADS = ("Against matched entries", "By half of the dates", "Without its best trades")


def _fam_distinct(word="LEAD"):
    f = _fam(word)
    f["delta"] = {"mean": 0.37, "ci_week": [0.31, 0.43], "ci_symbol": [0.29, 0.47]}
    f["delta_pct"] = {"mean": 0.55, "ci_week": [0.05, 0.95]}
    f["halves"] = [{"half": "H1", "n": 51, "mean": 0.61, "ci": [0.62, 0.63]},
                   {"half": "H2", "n": 49, "mean": 0.71, "ci": [0.72, 0.73]}]
    f["minus_top"] = [{"k": 5, "mean": 0.81, "ci": [0.82, 0.83]}, {"k": 10, "mean": 0.91, "ci": [0.92, 0.93]}]
    return f


def _lines(fam):
    m = _measured()
    m["families"]["breakout"] = fam
    got = QT.measured_block(m)
    assert got["verdict"] is not None
    return got, got["verdict"]["breakout"]["lines"]


def test_halves_and_best_trades_lines_carry_the_his_call_marker():
    _got, lines = _lines(_fam_distinct())
    assert f"By half of the dates: {QT.DELTA_R_NOT_SERVED}." in lines
    assert f"Without its best trades: {QT.DELTA_R_NOT_SERVED}." in lines
    assert ("Against matched entries with the same rules: +0.55% (by week +0.05 to +0.95); "
            f"{QT.DELTA_R_NOT_SERVED}.") in lines


def test_neg_no_r_number_on_any_delta_line():
    got, lines = _lines(_fam_distinct())
    delta_lines = [x for x in lines if x.startswith(DELTA_HEADS)]
    assert len(delta_lines) == 3
    for x in delta_lines:
        assert not R_NUMBER.search(x), x
    blob = json.dumps(got, ensure_ascii=False)
    for n in ("0.37", "0.31", "0.43", "0.29", "0.47", "0.61", "0.62", "0.63", "0.71", "0.72", "0.73",
              "0.81", "0.82", "0.83", "0.91", "0.92", "0.93", "n 51", "n 49", "10 out", "5 out"):
        assert n not in blob, n
    assert any("+0.12R a trade" in x for x in lines)               # the events' own R net is still served


def test_neg_the_only_r_number_served_is_the_events_r_net():
    _got, lines = _lines(_fam_distinct())
    with_r = [x for x in lines if R_NUMBER.search(x)]
    assert len(with_r) == 1 and with_r[0].startswith("Breakouts: LEAD") and "R a trade" in with_r[0]


def test_neg_halves_and_best_trades_still_parsed_strictly():
    for damage in (lambda f: f["halves"][1].update({"ci": None}),
                   lambda f: f["halves"][0].pop("n"),
                   lambda f: f["halves"][0].update({"mean": float("nan")}),
                   lambda f: f["minus_top"][0].update({"k": 5.5}),
                   lambda f: f["minus_top"][1].pop("ci"),
                   lambda f: f.pop("halves")):
        fam = _fam_distinct()
        damage(fam)
        m = _measured()
        m["families"]["breakout"] = fam
        got = QT.measured_block(m)
        assert got["verdict"] is None and got["headline"] == QT.HEADLINE_NOT_AVAILABLE


def test_neg_empty_halves_and_best_trades_serve_no_line():
    fam = _fam_distinct()
    fam["halves"], fam["minus_top"] = [], []
    _got, lines = _lines(fam)
    assert not any(x.startswith(("By half of the dates", "Without its best trades")) for x in lines)


def test_neg_too_small_family_serves_no_halves_or_best_trades_line():
    m = _measured()
    m["families"]["ep"] = _fam_distinct("TOO_SMALL")
    lines = QT.measured_block(m)["verdict"]["ep"]["lines"]
    assert not any(x.startswith(DELTA_HEADS) for x in lines)
