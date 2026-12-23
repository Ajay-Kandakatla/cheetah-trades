"""🥇 Luk strategy charts — the level-guard probe reads `luk.charts`' table (refix 2026-12-23).

The probe (backend/scripts/luk_charts_level_guard_probe.py) was written before charts.py existed and carried its own
copy of the `rule_mas` / `levels` table. It now uses `luk.charts.rule_mas` whenever that module imports and keeps the
copy only as the fallback for a container still on the old origin/main. These cases pin the copy equal to
`luk.charts` (5-minute face: hourly rows dropped), pin the probe's levels equal to `luk.charts.levels` on the 5-min
frame, and show the pin bites on a drifted table.
"""
from __future__ import annotations

import importlib.util
import sys
from datetime import datetime
from pathlib import Path

import pytest

from chart_maps.luk import bars as LB
from chart_maps.luk import charts as LCH
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as LD

PROBE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "luk_charts_level_guard_probe.py"
ALL_SETUPS = tuple(LC.SETUPS) + tuple(LC.LUK_SHORT_SETUPS)
SPANS = tuple(LD.EMA_SPANS)
FACTS = {"close": 10.0, "ema9": 10.8, "ema21": 11.2, "ema50": 11.3, "ema150": 12.0, "weekly_ema9": 9.0}


def _load_probe():
    spec = importlib.util.spec_from_file_location("luk_charts_level_guard_probe_t", PROBE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load_probe()


def _five_min_rows(setup):
    words = {LCH.DAILY_TF: P.DAILY, LCH.WEEKLY_TF: P.WEEKLY}
    return tuple((words[f], p) for f, p in LCH.rule_mas(setup) if f != LB.HOURLY)


@pytest.mark.parametrize("setup", ALL_SETUPS)
def test_the_fallback_copy_equals_luk_charts_on_the_5min_face(setup):
    assert P.rule_mas_copy(setup, LC) == _five_min_rows(setup)


@pytest.mark.parametrize("setup", ALL_SETUPS)
def test_the_imported_table_is_luk_charts_with_hourly_rows_dropped(setup):
    assert P.rule_mas(setup, LC, LCH) == _five_min_rows(setup)
    assert all(f in (P.DAILY, P.WEEKLY) for f, _p in P.rule_mas(setup, LC, LCH))


def test_charts_imports_here_so_the_probe_uses_it():
    assert P._charts() is LCH


@pytest.mark.parametrize("setup", ALL_SETUPS)
@pytest.mark.parametrize("ref_close", [None, 10.0, 11.25])
def test_probe_levels_equal_luk_charts_levels_on_the_5min_frame(setup, ref_close):
    want = [ln["price"] for ln in LCH.levels(setup, FACTS, tf=LB.FIVE_MIN, ref_close=ref_close)]
    for lch in (LCH, None):
        got = [v for _k, v in P.rule_levels(setup, FACTS, LC, SPANS, ref_close=ref_close, LCH=lch)]
        assert got == want


def test_pullback_short_reads_the_daily_50_and_the_pullback_emas_by_constant():
    rows = P.rule_mas(LC.LUK_SHORT_SETUPS[0], LC, LCH)
    assert rows[0] == (P.DAILY, LC.LUK_SHORT_BREAK_EMA)
    assert rows[1:] == tuple((P.DAILY, p) for p in LC.LUK_SHORT_PULLBACK_EMAS)


def test_NEGATIVE_a_failed_import_falls_back_to_the_copy(monkeypatch):
    import chart_maps.luk as luk_pkg
    monkeypatch.setitem(sys.modules, "chart_maps.luk.charts", None)
    monkeypatch.delattr(luk_pkg, "charts", raising=False)
    assert P._charts() is None
    for setup in ALL_SETUPS:
        assert P.rule_mas(setup, LC, None) == P.rule_mas_copy(setup, LC)


def test_NEGATIVE_the_pin_bites_on_a_drifted_table():
    class Drifted:
        DAILY_TF, WEEKLY_TF = LCH.DAILY_TF, LCH.WEEKLY_TF

        @staticmethod
        def rule_mas(setup):
            return LCH.rule_mas(setup) + ((LCH.DAILY_TF, max(SPANS)),)

    for setup in ALL_SETUPS:
        assert P.rule_mas(setup, LC, Drifted) != P.rule_mas_copy(setup, LC)


def test_NEGATIVE_an_unknown_frame_or_setup_draws_no_level():
    class Odd:
        DAILY_TF, WEEKLY_TF = LCH.DAILY_TF, LCH.WEEKLY_TF

        @staticmethod
        def rule_mas(setup):
            return ((LB.HOURLY, 9), ("2h", 21))

    assert P.rule_mas("pullback_reversal", LC, Odd) == ()
    assert P.rule_mas("no_such_setup", LC, LCH) == ()
    assert P.rule_mas_copy("no_such_setup", LC) == ()
    assert P.rule_levels("no_such_setup", FACTS, LC, SPANS, ref_close=10.0, LCH=LCH) == []


def test_NEGATIVE_refuses_on_a_weekday_before_the_close(capsys):
    assert P.main(datetime(2026, 12, 23, 15, 59, tzinfo=P.ET)) == 2
    assert "refused" in capsys.readouterr().out
