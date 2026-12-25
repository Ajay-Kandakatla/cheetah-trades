"""Review R1 (2026-12-25, relayed by Dot): the true-ATR research form must never fall back to the paper width.

Before the fix `_atr_widths` returned (None, None) for an incomplete high/low window and `_bands_from` then computed
the paper close-change width in its place, so the research form silently mixed methods. Now an incomplete true-range
window makes that ATR band UNKNOWN (None): it fires no entry and moves no stop. The paper form is unchanged, pinned
below by golden digests of every fixture ETF taken BEFORE the fix."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from sepa.antonacci import channel as C
from sepa.short_term import bars as B

FX = Path(__file__).parent / "fixtures" / "antonacci"
BARS = json.loads((FX / "etf_bars_2026_12_24.json").read_text())["symbols"]
SESSIONS_2026 = B.market_days(date(2026, 1, 2), date(2026, 12, 24))
BAND_KEYS = ("ema20", "ema40", "keltner_up", "donchian_up", "upper", "keltner_dn", "donchian_dn", "lower")
NAN = float("nan")

# sha256 of every paper-form bar and event per fixture ETF, computed on tip 11bc90a2 BEFORE the R1 fix
PAPER_GOLDEN = {
    "GDX": "4d9c5be72d898ebe62f94beb013494f5c7a44743bc314f97bc2360e5fe2b72cc",
    "KRE": "0dd722d8f88bdf71d8890aa55b2a4473698ab0ce9968d492e5eafd28c6af5fbb",
    "MLPX": "6eaead946d0de2e70f3912d94c037de42091da8d65d545edeaa3ec8ffa9f938e",
    "SMH": "3455f26971be7cda09aa790b91bb7bc812ab1d62a8feeadd470f3f03f8051cf5",
    "SPY": "194dce00bdd98191961847009a828923e40e2f434ed28c51ec4c4841d8d150e0",
    "XBI": "ba7155550b5edb5c5f93017ac1a83064b5ad729680ea68549a1e0f1677b72603",
    "XOP": "c13f1da63d913481c15cd33efc123bb51eb8515b842075c1c0985003939afa7a",
}
DOT_PAPER_KELTNER_UP = 100.322764672521       # Dot's number: the last paper keltner_up of his fixture


def fixture_frame(sym):
    return B.closed(B.frame_from_doc(BARS[sym]))["closed"]


def ohlc(closes, spread=8.0, start="2020-01-01"):
    days = pd.bdate_range(start, periods=len(closes))
    df = pd.DataFrame({"close": [float(c) for c in closes]}, index=days)
    df["open"] = df["close"]
    df["high"] = df["close"] + spread
    df["low"] = df["close"] - spread
    return df


def dot_frame(nan_high=True):
    df = ohlc([100.0] * 50 + [101.0] + [100.0] * 8)
    if nan_high:
        df.iloc[-2, df.columns.get_loc("high")] = NAN          # the penultimate high
    return df


def digest(res):
    rows = [[str(b["date"]), repr(b["close"]), b["in_trend"], repr(b["stop"])] + [repr(b[k]) for k in BAND_KEYS]
            for b in res["bars"]]
    ev = [[e["kind"], str(e["date"]), repr(e["level"]), str(e["fill_date"]), repr(e["fill_open"])]
          for e in res["events"]]
    return hashlib.sha256(json.dumps([rows, ev]).encode()).hexdigest()


def ref_atr_widths(df):
    """Independent pandas Wilder TR, simple mean over n, x K_MULT; NaN anywhere in the window -> NaN."""
    h, lo, c = df["high"].astype(float), df["low"].astype(float), df["close"].astype(float)
    pc = c.shift(1)
    tr = pd.concat([h, pc], axis=1).max(axis=1, skipna=False) - pd.concat([lo, pc], axis=1).min(axis=1, skipna=False)
    tr[c.isna()] = float("nan")
    return C.K_MULT * tr.rolling(C.ENTRY_N).mean(), C.K_MULT * tr.rolling(C.EXIT_N).mean()


# ── the paper form is byte-for-byte unchanged ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sym", sorted(PAPER_GOLDEN))
def test_paper_form_golden_unchanged(sym):
    assert digest(C.run(fixture_frame(sym))) == PAPER_GOLDEN[sym]


def test_paper_form_on_dots_fixture_still_reads_dots_number():
    for nan_high in (True, False):                              # highs never enter the paper form
        assert C.run(dot_frame(nan_high), warmup=0)["bars"][-1]["keltner_up"] == DOT_PAPER_KELTNER_UP


# ── Dot's fixture: failing before the fix, passing after ───────────────────────────────────────────────────────
def test_dot_fixture_true_atr_band_is_unknown_not_the_paper_value():
    b = C.bands_true_atr(dot_frame(), warmup=0)["bars"][-1]
    assert b["keltner_up"] is None and b["upper"] is None       # was 100.322764672521 (the paper value)
    assert b["keltner_dn"] is None and b["lower"] is None       # the NaN high sits in the 40-row window too
    assert b["donchian_up"] == 101.0 and b["donchian_dn"] == 100.0   # close-only Donchian stays a known fact


def test_complete_window_true_atr_is_finite_and_differs_from_paper():
    df = dot_frame(nan_high=False)
    a = C.bands_true_atr(df, warmup=0)["bars"][-1]
    p = C.run(df, warmup=0)["bars"][-1]
    w20, w40 = ref_atr_widths(df)
    assert a["keltner_up"] == pytest.approx(a["ema20"] + w20.iloc[-1], abs=1e-12)
    assert a["keltner_dn"] == pytest.approx(a["ema40"] - w40.iloc[-1], abs=1e-12)
    assert w20.iloc[-1] == pytest.approx(2.0 * 16.0)            # every TR = 16 on this fixture
    assert a["keltner_up"] != pytest.approx(p["keltner_up"], abs=1e-6)
    assert a["upper"] is not None and a["lower"] is not None


def test_true_atr_widths_match_independent_reference_on_real_bars():
    df = fixture_frame("XBI")
    res = C.bands_true_atr(df)
    w20, w40 = ref_atr_widths(df)
    by_day = {b["date"]: b for b in res["bars"]}
    checked = 0
    for i, d in enumerate(df.index):
        b = by_day.get(d.date())
        if b is None:
            continue
        if pd.isna(w20.iloc[i]):
            assert b["keltner_up"] is None
        else:
            assert b["keltner_up"] == pytest.approx(b["ema20"] + w20.iloc[i], abs=1e-9)
            checked += 1
        if pd.isna(w40.iloc[i]):
            assert b["keltner_dn"] is None
        else:
            assert b["keltner_dn"] == pytest.approx(b["ema40"] - w40.iloc[i], abs=1e-9)
    assert checked > 100


# ── negatives: every kind of incomplete window is unknown ──────────────────────────────────────────────────────
def _widths_at(df, i):
    return C._atr_widths(df)[i]


def test_nan_low_in_window_is_unknown():
    df = ohlc([100.0] * 60)
    assert all(w is not None for w in _widths_at(df, 59))
    df.iloc[45, df.columns.get_loc("low")] = NAN
    w20, w40 = _widths_at(df, 59)
    assert w20 is None and w40 is None
    assert _widths_at(df, 44)[0] is not None                  # row 44: its 20-row window ends before the NaN


def test_none_high_in_window_is_unknown():
    df = ohlc([100.0] * 60)
    df["high"] = df["high"].astype(object)
    df.iloc[50, df.columns.get_loc("high")] = None
    w20, w40 = _widths_at(df, 55)
    assert w20 is None and w40 is None
    assert C.bands_true_atr(df, warmup=0)["bars"][55]["upper"] is None


def test_missing_first_bar_previous_close_is_unknown_not_high_minus_low():
    df = ohlc([100.0] * 45)
    ws = C._atr_widths(df)
    assert ws[C.ENTRY_N - 1][0] is None          # rows 0..19: row 0 has no previous close
    assert ws[C.ENTRY_N][0] == pytest.approx(2.0 * 16.0)
    assert ws[C.EXIT_N - 1][1] is None
    assert ws[C.EXIT_N][1] == pytest.approx(2.0 * 16.0)


def test_missing_previous_close_mid_series_is_unknown():
    df = ohlc([100.0] * 60)
    df.iloc[30, df.columns.get_loc("close")] = NAN         # no close = no bar; its row and the next lack a close
    ws = C._atr_widths(df)
    for i in range(30, 30 + C.ENTRY_N + 1):
        assert ws[i][0] is None, i
    assert ws[30 + C.ENTRY_N + 1][0] is not None


def test_window_shorter_than_n_is_unknown():
    ws = C._atr_widths(ohlc([100.0] * 15))
    assert all(w20 is None and w40 is None for w20, w40 in ws)
    res = C.bands_true_atr(ohlc([100.0] * 15), warmup=0)
    assert all(b["upper"] is None and b["lower"] is None and b["keltner_up"] is None for b in res["bars"])
    assert not res["events"]


# ── an unknown band never fires an entry and never moves the stop ──────────────────────────────────────────────
JUMP_BAR = 45                    # decisions start at the jump bar: flat closes would otherwise touch the band early


def _jump_frame(nan_prev_high):
    df = ohlc([100.0] * 45 + [110.0], spread=0.1)
    if nan_prev_high:
        df.iloc[44, df.columns.get_loc("high")] = NAN
    return df


def test_unknown_upper_band_fires_no_entry():
    complete = C.bands_true_atr(_jump_frame(False), warmup=JUMP_BAR)
    assert [e["kind"] for e in complete["events"]] == [C.ENTRY]          # discriminator: a complete window fires
    assert complete["events"][0]["bar"] == JUMP_BAR
    gap = C.bands_true_atr(_jump_frame(True), warmup=JUMP_BAR)
    assert gap["bars"][44]["upper"] is None
    assert gap["events"] == [] and not any(b["in_trend"] for b in gap["bars"])
    # the paper form, which never reads highs, still enters on the same bar
    assert [e["kind"] for e in C.run(_jump_frame(True), warmup=JUMP_BAR)["events"]] == [C.ENTRY]


def test_unknown_lower_band_never_moves_the_stop():
    closes = [100.0] * 45 + [110.0 + i for i in range(30)]
    df = ohlc(closes, spread=0.1)
    df.iloc[50, df.columns.get_loc("low")] = NAN
    res = C.bands_true_atr(df, warmup=JUMP_BAR)
    assert [e["kind"] for e in res["events"]] == [C.ENTRY] and res["events"][0]["bar"] == JUMP_BAR
    bars = res["bars"]
    assert bars[49]["lower"] is not None and bars[50]["lower"] is None
    frozen = bars[50]["stop"]
    assert frozen is not None
    for i in range(51, len(bars)):
        assert bars[i - 1]["lower"] is None
        assert bars[i]["stop"] == frozen, i                               # never raised from an unknown band
    paper = C.run(df, warmup=JUMP_BAR)["bars"]
    assert len({paper[i]["stop"] for i in range(51, len(paper))}) > 1    # the paper stop does move here


def test_unknown_lower_band_on_entry_day_refuses_the_entry_no_paper_stop():
    closes = [100.0] * 45 + [110.0, 111.0, 112.0]
    df = ohlc(closes, spread=0.1)
    df.iloc[24, df.columns.get_loc("low")] = NAN          # in every 40-row window through row 63, no 20-row at 44
    res = C.bands_true_atr(df, warmup=JUMP_BAR)
    # until 2026-12-25 (package A) this entered with no stop; an entry now needs a known stop
    assert res["events"] == [] and not any(b["in_trend"] for b in res["bars"])
    assert [x["reason"] for x in res["refused"]] == [C.REFUSED_NO_STOP] * 3
    assert all(b["lower"] is None for b in res["bars"][24:])
    assert all(b["stop"] is None for b in res["bars"][46:])
    assert C.run(df, warmup=JUMP_BAR)["bars"][-1]["stop"] is not None    # the paper form has one


@pytest.mark.parametrize("sym", sorted(PAPER_GOLDEN))
def test_no_entry_ever_from_an_unknown_band_on_real_bars(sym):
    df = fixture_frame(sym).copy()
    hi = df.columns.get_loc("high")
    for k in range(25, len(df), 37):                      # holes scattered through the series
        df.iloc[k, hi] = NAN
    res = C.bands_true_atr(df)
    by_date = {b["date"]: i for i, b in enumerate(res["bars"])}
    for e in res["events"]:
        if e["kind"] != C.ENTRY:
            continue
        prev = res["bars"][by_date[e["date"]] - 1]
        assert prev["upper"] is not None and e["level"] == prev["upper"]
    for i in range(1, len(res["bars"])):
        b, p = res["bars"][i], res["bars"][i - 1]
        if b["in_trend"] and not p["in_trend"]:
            assert p["upper"] is not None
        if b["in_trend"] and p["in_trend"] and p["lower"] is None:
            assert b["stop"] == p["stop"] or (p["stop"] is None and b["stop"] is None)


# ── live_state is the paper form only: holes in highs or lows cannot change it ─────────────────────────────────
def test_live_state_is_paper_only_and_ignores_incomplete_ohlc():
    df = fixture_frame("SMH")
    base = C.live_state("SMH", df, sessions=SESSIONS_2026)
    holed = df.copy()
    holed.iloc[-2, holed.columns.get_loc("high")] = NAN
    holed.iloc[-5, holed.columns.get_loc("low")] = NAN
    other = C.live_state("SMH", holed, sessions=SESSIONS_2026)
    assert base["form"] == C.FORM_PAPER and other["form"] == C.FORM_PAPER
    assert base == other
