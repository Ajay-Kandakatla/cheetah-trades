"""🇸🇪 Qullamaggie study — audit fixes (prereg amendment 2026-12-13). Hermetic: no network, no Mongo, no clock.

Defect 1: E / S0 come from 1-minute bars while the walker exits and costs on the split-adjusted daily store. The bars
are put on the store's basis (Panel.factor_of — the walker's own cost factor) or refused `scale_mismatch` when they
agree with neither the adjusted nor the printed basis within drop10_tab.PREV_CLOSE_TOL_PCT — read on the RTH
open / high / low since the §14 round-2 fix (tests/test_qullamaggie_basis_ohl_2026_12_13.py).
Defect 4: a provider failure is a `fail`, never cached as `missing`.
Defect 5: the tab prints win / stop-out with one decimal.
"""
from __future__ import annotations

import gzip
import json

import numpy as np
import pytest

from chart_maps import drop10_tab as D10
from chart_maps import qulla_tab as QT
from daytrading import data as DD
from scripts import qulla_study_sim as SIM
from scripts import qullamaggie_study as Q
from scripts import resil_traits_data as RD
from tests.test_qulla_tab_2026_12_13 import _fam, _measured
from tests.test_qullamaggie_study_2026_12_13 import make_world, synthetic_minutes


@pytest.fixture(scope="module")
def world():
    return make_world()


def _arrays(P, sym, i):
    return SIM.minute_arrays(synthetic_minutes(P)(sym, P.days[i]))


def _scaled(a, px, vol=1.0):
    out = dict(a)
    for k in ("o", "h", "l", "c"):
        out[k] = a[k] * px
    out["v"] = a["v"] * vol
    return out


class _Loader:
    """A MinuteCache loader that returns the synthetic day with its prices x px (volume / px)."""

    def __init__(self, P, px):
        self.base, self.px = synthetic_minutes(P), px

    def __call__(self, sym, day):
        f = self.base(sym, day)
        if f is None:
            return None
        f = f.copy()
        for k in ("open", "high", "low", "close"):
            f[k] = f[k] * self.px
        f["volume"] = f["volume"] / self.px
        return f


def _rs(P, info):
    r = P.row_of("RS")
    i = info["split_day"] - 10                         # before the 1:10 execution -> factor 0.1
    assert P.factor_of(r)(i) == pytest.approx(0.1)
    return r, i


def _filler(P):
    r = P.row_of("F00")
    assert P.factor_of(r)(200) == 1.0
    return r, 200


# ── the tolerance is the store's own, reused ────────────────────────────────────────────────────────────────────
def test_scale_tolerance_is_the_store_cache_tolerance():
    assert Q.SCALE_TOL_PCT == RD.CACHE_TOL_PCT == D10.PREV_CLOSE_TOL_PCT


# ── a split name ────────────────────────────────────────────────────────────────────────────────────────────────
def test_split_name_adjusted_minutes_pass_unchanged(world):
    P, info = world
    r, i = _rs(P, info)
    a = _arrays(P, "RS", i)
    got, why = Q.on_store_basis(P, r, i, a)
    assert why is None and got is a


def test_split_name_printed_minutes_are_rescaled_to_the_store(world):
    P, info = world
    r, i = _rs(P, info)
    a = _arrays(P, "RS", i)
    printed = _scaled(a, 0.1, 1 / 0.1)                 # printed = adjusted x factor; shares = adjusted / factor
    got, why = Q.on_store_basis(P, r, i, printed)
    assert why is None
    for k in ("o", "h", "l", "c", "v"):
        np.testing.assert_allclose(got[k], a[k], rtol=1e-12)
    np.testing.assert_array_equal(got["t"], a["t"])


def test_split_name_on_neither_basis_is_refused(world):
    P, info = world
    r, i = _rs(P, info)
    got, why = Q.on_store_basis(P, r, i, _scaled(_arrays(P, "RS", i), 3.0))
    assert got is None and why == Q.SCALE_MISMATCH


def test_split_name_trade_printed_equals_adjusted_and_mismatch_is_a_counted_skip(world, tmp_path):
    P, info = world
    r, i = _rs(P, info)
    adj = Q.ep_placebo_trade(P, r, i, _warm(tmp_path / "a", P, "RS", i, 1.0))
    prt = Q.ep_placebo_trade(P, r, i, _warm(tmp_path / "p", P, "RS", i, 0.1))
    assert adj.get("skip") != Q.SCALE_MISMATCH
    assert prt.get("skip") == adj.get("skip")
    if adj.get("skip") is None:
        assert prt["E"] == pytest.approx(adj["E"], rel=1e-12) and prt["S0"] == pytest.approx(adj["S0"], rel=1e-12)
        assert prt["r"] == pytest.approx(adj["r"], rel=1e-9)
    bad = Q.ep_placebo_trade(P, r, i, _warm(tmp_path / "b", P, "RS", i, 3.0))
    assert bad == {"skip": Q.SCALE_MISMATCH}


# ── a no-split name ─────────────────────────────────────────────────────────────────────────────────────────────
def test_no_split_name_adjusted_minutes_pass(world):
    P, _info = world
    r, i = _filler(P)
    a = _arrays(P, "F00", i)
    got, why = Q.on_store_basis(P, r, i, a)
    assert why is None and got is a


@pytest.mark.parametrize("px", [0.1, 10.0, 1.05, 0.95])
def test_no_split_name_off_scale_is_refused_never_rescaled(world, px):
    P, _info = world
    r, i = _filler(P)
    got, why = Q.on_store_basis(P, r, i, _scaled(_arrays(P, "F00", i), px))
    assert got is None and why == Q.SCALE_MISMATCH


def test_no_split_name_trade_off_scale_skips_scale_mismatch(world, tmp_path):
    P, _info = world
    r, i = _filler(P)
    ok = Q.ep_placebo_trade(P, r, i, _warm(tmp_path / "a", P, "F00", i, 1.0))
    assert ok.get("skip") != Q.SCALE_MISMATCH
    assert Q.ep_placebo_trade(P, r, i, _warm(tmp_path / "b", P, "F00", i, 0.1)) == {"skip": Q.SCALE_MISMATCH}
    bo = Q.breakout_trade(P, r, i, 1.0, 5.0, _warm(tmp_path / "c", P, "F00", i, 0.1))
    assert bo == {"skip": Q.SCALE_MISMATCH}


def test_tolerance_edge_at_and_past(world):
    P, _info = world
    r, i = _filler(P)
    a = _exact_ohl(P, r, i, _arrays(P, "F00", i))      # §14: the basis is read on O/H/L (pin moved with the rule)
    tol = Q.SCALE_TOL_PCT / 100.0
    assert Q.on_store_basis(P, r, i, _scaled(a, 1 + 0.999 * tol))[1] is None
    assert Q.on_store_basis(P, r, i, _scaled(a, 1 + 1.001 * tol))[1] == Q.SCALE_MISMATCH
    assert Q.on_store_basis(P, r, i, _scaled(a, 1 - 1.001 * tol))[1] == Q.SCALE_MISMATCH


def test_no_rth_bar_is_left_to_the_entry_finder(world):
    P, _info = world
    r, i = _filler(P)
    a = _arrays(P, "F00", i)
    b = SIM.bounds_ms(P.days[i])
    pre = a["t"] < b["open"]
    only_pre = {k: v[pre] for k, v in a.items()}
    got, why = Q.on_store_basis(P, r, i, only_pre)
    assert why is None and got is only_pre
    assert Q.minute_rth_ohl(only_pre, P.days[i]) is None
    assert Q.minute_rth_ohl(a, P.days[i])[0] == pytest.approx(float(P.row(r)["o"][Q.kpos(P.row(r), i)]))


def _exact_ohl(P, r, i, a):
    """The synthetic bars with their RTH high / low clipped to the store's (the synthetic wicks are +/- 0.01%)."""
    k = Q.kpos(P.row(r), i)
    out = dict(a)
    out["h"] = np.minimum(a["h"], float(P.row(r)["h"][k]))
    out["l"] = np.maximum(a["l"], float(P.row(r)["l"][k]))
    return out


def _warm(out, P, sym, i, px):
    mc = Q.MinuteCache(out, _Loader(P, px))
    assert mc.get(sym, P.days[i]) is not None
    return mc


# ── defect 4: a provider failure is a fail, never cached ────────────────────────────────────────────────────────
def test_provider_timeout_counts_fail_and_writes_no_cache(monkeypatch, tmp_path):
    def boom(sym, d0, d1, *a, **k):
        DD._LAST_FETCH.failed = True
        return None
    monkeypatch.setattr(DD, "_fetch_massive_minute", boom)
    mc = Q.MinuteCache(tmp_path)
    assert mc.get("EVER", "2026-05-05") is None
    assert mc.stats["fail"] == 1 and mc.stats["missing"] == 0 and mc.stats["fetch"] == 0
    assert not mc.has("EVER", "2026-05-05")
    DD.clear_fetch_failed()


def test_empty_200_is_still_missing_and_cached(monkeypatch, tmp_path):
    def empty(sym, d0, d1, *a, **k):
        DD._LAST_FETCH.failed = False
        return None
    monkeypatch.setattr(DD, "_fetch_massive_minute", empty)
    mc = Q.MinuteCache(tmp_path)
    assert mc.get("EVER", "2026-05-05") is None
    assert mc.stats["missing"] == 1 and mc.stats["fail"] == 0
    assert mc.has("EVER", "2026-05-05")
    with gzip.open(mc._p("EVER", "2026-05-05"), "rt") as fh:
        assert json.load(fh) == {"missing": True}


# ── defect 5: one decimal on win / stop-out ─────────────────────────────────────────────────────────────────────
def test_tab_prints_win_and_stop_with_one_decimal():
    m = _measured()
    m["families"]["breakout"] = dict(_fam("LEAD"), win_pct=38.123456789, stop_pct=51.0)
    lines = QT.measured_block(m)["verdict"]["breakout"]["lines"]
    blob = " ".join(lines)
    assert "Won 38.1%, stopped 51.0%" in blob
    assert "38.123456789" not in blob and "Won 38.123" not in blob and "stopped 51%" not in blob
