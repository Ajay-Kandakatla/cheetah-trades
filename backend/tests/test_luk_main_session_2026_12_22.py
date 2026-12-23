"""🥇 Luk ↓ shorts — main-session pin (BUILD SPEC luk-shorts §5 control 1, 2026-12-22).

The count script `scripts/luk_short_frequency.py` re-derives the parabolic size itself (it runs over past sessions the
stored facts do not hold). Its printed GLD numbers (10.68 on 2026-01-28, 11.22 on 2025-10-16) are only his gold trade
if the script's multiple IS the built `ext_w9_adr` fact. This file pins that equality on small fixture frames, with the
negatives that prove the pin can fail.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps.luk import constants as LC
from chart_maps.luk import daily as DA

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "luk_short_frequency.py"
_spec = importlib.util.spec_from_file_location("luk_short_frequency_ms", SCRIPT)
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)


def _frame(closes, *, start="2025-06-02", rng=None, tz=None, hour=0):
    idx = pd.bdate_range(start, periods=len(closes)) + pd.Timedelta(hours=hour)
    if tz:
        idx = idx.tz_localize(tz)
    c = np.array(closes, float)
    if rng is None:                                        # a range that varies day to day (an ADR window matters)
        rng = 0.006 + 0.012 * np.abs(np.random.default_rng(len(c)).standard_normal(len(c)))
    return pd.DataFrame({"open": c * 0.998, "high": c * (1 + rng), "low": c * (1 - rng), "close": c,
                         "volume": 2e6}, index=idx)


def _walk(n, seed, drift=0.0005, vol=0.012, base=180.0):
    r = np.random.default_rng(seed)
    return list(base * np.cumprod(1 + drift + vol * r.standard_normal(n)))


def _parabolic():
    """A GLD-shaped year: a slow grind, then a three-week vertical run (the multiple crosses the mark)."""
    grind = _walk(230, 7, drift=0.0008, vol=0.008)
    return grind + [grind[-1] * 1.03 ** k for k in range(1, 16)]


FIXTURES = {
    "walk_a": _frame(_walk(260, 1)),
    "walk_b": _frame(_walk(140, 2, drift=-0.001)),
    "parabolic": _frame(_parabolic()),
    "utc_aware": _frame(_walk(250, 3), tz="UTC"),
    "utc_02h": _frame(_walk(250, 4), tz="UTC", hour=2),       # the Massive day-bar stamp shape (02:00 UTC)
    "et_aware": _frame(_walk(250, 5), tz="America/New_York"),
}


def _both(df):
    return F.ext_mult(df, F.params()), DA.facts_from_frame(df)["ext_w9_adr"]


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_script_multiple_equals_the_built_fact_at_every_row(name):
    """Every third prefix (and the last) of every fixture frame — the script walks prefixes the same way: equal."""
    df = FIXTURES[name]
    seen = 0
    for k in sorted(set(range(30, len(df) + 1, 3)) | {len(df)}):
        s, f = _both(df.iloc[:k])
        assert s == f, (name, k, s, f)
        seen += 1 if f is not None else 0
    assert seen > 0, name                                  # the fixture reached a computable multiple


def test_the_parabolic_fixture_crosses_the_mark_on_both():
    s, f = _both(FIXTURES["parabolic"])
    assert s == f and f >= LC.LUK_PARABOLIC_ADR_MULT


def test_script_reads_the_mark_and_spans_from_the_constants():
    p = F.params()
    assert p["mult"] == LC.LUK_PARABOLIC_ADR_MULT
    assert p["weekly_ema"] == LC.LUK_WEEKLY_EMA and p["adr_n"] == LC.LUK_ADR_SESSIONS


# ── negatives: the pin can fail, and both sides refuse the same frames ─────────────────────────────────────────────
def test_both_none_on_a_frame_under_the_weekly_span():
    s, f = _both(_frame(_walk(5 * int(LC.LUK_WEEKLY_EMA) - 10, 9)))
    assert s is None and f is None


def test_both_none_when_the_adr_is_zero():
    s, f = _both(_frame([100.0] * 120, rng=0))
    assert s is None and f is None


def test_a_different_weekly_span_breaks_the_equality():
    """A script fed a weekly span other than the constant no longer equals the fact — the pin is not vacuous."""
    df = FIXTURES["walk_a"]
    p = dict(F.params(), weekly_ema=int(LC.LUK_WEEKLY_EMA) + 1)
    assert F.ext_mult(df, p) != DA.facts_from_frame(df)["ext_w9_adr"]


def test_a_different_adr_window_breaks_the_equality():
    df = FIXTURES["walk_a"]
    p = dict(F.params(), adr_n=int(LC.LUK_ADR_SESSIONS) + 5)
    assert F.ext_mult(df, p) != DA.facts_from_frame(df)["ext_w9_adr"]


def test_the_constant_moves_both_sides_together(monkeypatch):
    """Patch the weekly span: the built fact and the script's params() (read by name) move together, still equal."""
    df = FIXTURES["walk_a"]
    before = DA.facts_from_frame(df)["ext_w9_adr"]
    monkeypatch.setattr(LC, "LUK_WEEKLY_EMA", int(LC.LUK_WEEKLY_EMA) + 1)
    s, f = _both(df)
    assert s == f and f != before
