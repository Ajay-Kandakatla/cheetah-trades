"""Common Watch, the exit words of the day strategies (contract 3.4, 2026-12-26)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.stockfessor import rules as SFR
from common_watch import exits as X

LANE = Path(__file__).resolve().parents[1] / "trading" / "gajjala_entry.py"


def lane_numbers() -> dict:
    """Read out of the lane's source: importing it opens a broker."""
    out = {}
    for node in ast.parse(LANE.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant):
            out[node.targets[0].id] = node.value.value
    return out


@pytest.mark.parametrize("name", ["GAJJALA_MISSED_R", "GAJJALA_FLATTEN_BEFORE_CLOSE_MIN"])
def test_the_two_copies_equal_the_lane(name):
    assert getattr(X, name) == lane_numbers()[name]


def test_gajjala_trails_the_slow_average_on_kiss_and_fly_only():
    assert X.gajjala("kiss_fly", "4.02") == "Stop 4.02. Half into strength, trail the 21 EMA. Flat 5 min before the close."
    assert all("trail the 9 EMA" in X.gajjala(s, "4.02") for s in GC.SETUPS if s != "kiss_fly")


def test_luk_has_no_same_day_exit_and_none_is_invented():
    for side in ("long", "short"):
        assert X.luk(side, "30.90") == "Stop 30.90. No same-day exit of his on file."


def test_the_overnight_plan_is_words_from_his_constants(monkeypatch):
    long_, short = X.luk_overnight("long"), X.luk_overnight("short")
    assert "under the 9 EMA" in long_ and "3R / 5R" in long_ and "9, 21, 50 EMA" in long_
    assert "over the 9 EMA" in short and "your 12-22 rule" in short
    assert all("not authorised for paper" in t for t in (long_, short, X.LUK_PLAN_NOTE))
    monkeypatch.setattr(LC, "LUK_EXIT_RULE", "first_daily_close_below_ema21")
    assert "under the 21 EMA" in X.luk_overnight("long")


def test_stockfessor_partials_and_clock_come_from_his_rules(monkeypatch):
    assert X.stockfessor("9.20") == "Stop 9.20. ⅓ at +10%, 40% at +20%, the rest by 10:30 ET."
    monkeypatch.setattr(SFR, "SF_REST_EXIT_ET", "11:00")
    assert X.stockfessor("9.20").endswith("the rest by 11:00 ET.")


def test_a_missing_stop_is_said_never_zero():
    for t in (X.gajjala("kiss_fly", None), X.luk("long", None), X.stockfessor(None)):
        assert t.startswith("Stop no level on file.") and "None" not in t


def test_no_size_no_promise_and_no_b_word():
    src = Path(X.__file__).read_text(encoding="utf-8")
    assert not re.search("b" + "ounc|shares|guarantee|\\bedge\\b", src, re.I)
