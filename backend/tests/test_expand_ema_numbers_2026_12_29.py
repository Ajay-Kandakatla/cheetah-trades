"""⤢ The server's EMA 9 / 21 / 50 are the right NUMBERS (2026-12-29, the shared expanded view, WP-C, spec §6.1).

The expected column was computed by a separate script, not by the code under test. The browser engine seeds with an SMA and
gives other numbers on purpose (its own test lives beside it); the two EMA 50s are asserted apart here.
"""
from __future__ import annotations

import pandas as pd
import pytest

from chart_maps import ema_overlay as EO
from chart_maps.ema_last import last_pair
from chart_maps.gajjala import bars as GB

TOL = 1e-5
CLOSES = [10 + 0.1 * i + [0.3, -0.2, 0.05][i % 3] for i in range(60)]
SERVER = {"ema9": 15.533608, "ema21": 14.946906, "ema50": 13.750959}
EMA50_AT_50 = 12.875880
BROWSER_EMA50 = 13.499012
TONES = ("ema9", "ema21", "ema50")


def lasts(closes, tones=TONES):
    return {c["tone"]: c["last"] for c in EO.from_closes(closes, 0, len(closes), tones=tones)}


def by_hand(closes, period):
    """The recursion written out: seed = the first close, k = 2 / (period + 1)."""
    k, e = 2 / (period + 1), closes[0]
    for c in closes[1:]:
        e = c * k + e * (1 - k)
    return e


def test_from_closes_gives_the_server_column():
    got = lasts(CLOSES)
    assert list(got) == list(TONES)
    for tone, want in SERVER.items():
        assert got[tone] == pytest.approx(want, abs=TOL), tone
        assert want == pytest.approx(by_hand(CLOSES, int(tone[3:])), abs=TOL), tone


def test_the_stored_9_and_21_path_gives_the_same_numbers():
    for tone, _label, period in GB.EMA_TONES:
        col = GB._masked_ema(pd.Series(CLOSES), period)
        assert col[-1] == pytest.approx(SERVER[tone], abs=TOL)
        assert col[:period - 1] == [None] * (period - 1) and col[period - 1] is not None
    assert last_pair(CLOSES) == {t: pytest.approx(SERVER[t], abs=TOL) for t in ("ema9", "ema21")}


@pytest.mark.parametrize("scale", [1, 2, 3])
def test_each_frame_reads_its_own_closes(scale):
    """1m ×1, 5m ×2, 15m ×3: a value off another frame's closes cannot pass."""
    got = lasts([c * scale for c in CLOSES])
    for tone, want in SERVER.items():
        assert got[tone] == pytest.approx(want * scale, abs=TOL * scale)


def test_the_overlay_on_a_daily_frame_prints_the_same_numbers():
    idx = pd.bdate_range(end="2026-12-28", periods=len(CLOSES))
    df = pd.DataFrame({"open": CLOSES, "high": CLOSES, "low": CLOSES, "close": CLOSES, "volume": 1.0}, index=idx)
    tile = {"bars": [{"t": d.date().isoformat(), "c": c} for d, c in zip(idx, CLOSES)], "curves": []}
    EO.attach(tile, df)
    assert {c["tone"]: c["last"] for c in tile[EO.KEY]} == {t: pytest.approx(v, abs=TOL) for t, v in SERVER.items()}


# ── NEGATIVE ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_49_closes_have_no_ema50_and_50_have_the_first_one():
    assert "ema50" not in lasts(CLOSES[:49])
    got = EO.from_closes(CLOSES[:50], 0, 50, tones=("ema50",))[0]
    assert got["last"] == pytest.approx(EMA50_AT_50, abs=TOL)
    assert got["values"][:49] == [None] * 49 and got["values"][49] is not None


def test_NEGATIVE_the_browser_engines_ema50_is_another_number():
    assert abs(lasts(CLOSES)["ema50"] - BROWSER_EMA50) > 0.2


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf")])
def test_NEGATIVE_a_hole_gives_no_average(bad):
    assert EO.from_closes(CLOSES[:30] + [bad] + CLOSES[31:], 0, 60, tones=TONES) == []


def test_NEGATIVE_no_closes_give_nothing():
    assert EO.from_closes([], 0, 0, tones=TONES) == []
