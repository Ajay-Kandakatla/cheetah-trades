"""Package A (Dot review, 2026-12-25): the true-ATR RESEARCH form of the Antonacci channel.

1. An entry needs a KNOWN stop. The first stop is the entry day's LowerBand; if that band is unknown the entry is
   REFUSED: no event, not in trend, one row in the separate `refused` list.
2. An impossible price is unknown, like a missing one.
3. Parity: true range, its simple mean over 20 and 40, both bands and the whole walk are recomputed here by an
   independent implementation (plain Python, nothing imported from the engine's helpers, constants typed from the
   paper) and compared bar by bar, None for None.

The paper close-change form stays the served rule; its golden digests live in test_antonacci_channel_atr_2026_12_25.py.
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from sepa.antonacci import channel as C
from sepa.short_term import bars as B

FX = Path(__file__).parent / "fixtures" / "antonacci"
BARS = json.loads((FX / "etf_bars_2026_12_24.json").read_text())["symbols"]
SYMS = sorted(BARS)
NAN = float("nan")
INF = float("inf")
JUMP = 45           # decisions start at the jump bar: flat closes would otherwise touch the band early


def real(sym):
    return B.closed(B.frame_from_doc(BARS[sym]))["closed"][["open", "high", "low", "close"]].astype(float)


def ohlc(closes, spread=0.1):
    df = pd.DataFrame({"close": [float(c) for c in closes]}, index=pd.bdate_range("2020-01-01", periods=len(closes)))
    df["open"], df["high"], df["low"] = df["close"], df["close"] + spread, df["close"] - spread
    return df


def put(df, row, **vals):
    df = df.copy()
    for col, v in vals.items():
        df.iloc[row, df.columns.get_loc(col)] = v
    return df


# ── the independent implementation ─────────────────────────────────────────────────────────────────────────────
def ref_clean(df):
    """Rows of (o, h, l, c) with every missing or impossible price as None."""
    def num(x):
        return float(x) if x is not None and math.isfinite(x) and x > 0 else None
    rows = []
    for o, h, lo, c in zip(df["open"], df["high"], df["low"], df["close"]):
        o, h, lo, c = num(o), num(h), num(lo), num(c)
        if h is not None and lo is not None and h < lo:
            rows.append((None, None, None, None))
            continue
        top = INF if h is None else h + 0.005          # half a cent
        bot = -INF if lo is None else lo - 0.005
        rows.append((o if o is not None and bot <= o <= top else None, h, lo,
                     c if c is not None and bot <= c <= top else None))
    return rows


def ref_true_range(rows):
    out = [None]
    for (_, _, _, pc), row in zip(rows, rows[1:]):
        if pc is None or None in row:
            out.append(None)
        else:
            _, h, lo, _ = row
            out.append(max(h - lo, abs(h - pc), abs(lo - pc)))
    return out


def ref_mean(tr, i, n):
    """Simple mean of the n true ranges ending at row i. NOT Wilder's smoothing."""
    seg = tr[max(0, i - n + 1):i + 1]
    return None if len(seg) < n or None in seg else math.fsum(seg) / n


def ref_walk(df, warmup):
    """The whole research rule: bands per bar, entries, exits, refusals."""
    rows, days = ref_clean(df), [t.date() for t in df.index]
    tr = ref_true_range(rows)
    e20 = e40 = None
    closes, bars, events, refused = [], [], [], []
    trend, stop, upper, lower = False, None, None, None         # upper / lower = yesterday's bands
    for i, row in enumerate(rows):
        c = row[3]
        if c is None:
            continue
        want, exited, lvl = False, False, None
        if trend:
            stop = max(x for x in (stop, lower) if x is not None)
            if c < stop:
                events.append(("exit", days[i], stop))
                trend, stop, exited = False, None, True
        elif len(closes) >= warmup and upper is not None and c >= upper:
            want, lvl = True, upper
        e20 = c if e20 is None else c * 2 / 21 + e20 * 19 / 21
        e40 = c if e40 is None else c * 2 / 41 + e40 * 39 / 41
        closes.append(c)
        m20, m40 = ref_mean(tr, i, 20), ref_mean(tr, i, 40)
        kup = None if m20 is None or len(closes) < 20 else e20 + 2 * m20
        kdn = None if m40 is None or len(closes) < 40 else e40 - 2 * m40
        upper = None if kup is None else min(kup, max(closes[-20:]))
        lower = None if kdn is None else max(kdn, min(closes[-40:]))
        if want and lower is None:
            refused.append((days[i], c, lvl))
        elif want:
            events.append(("entry", days[i], lvl))
            trend, stop = True, None
        bars.append({"date": days[i], "keltner_up": kup, "keltner_dn": kdn, "upper": upper, "lower": lower,
                     "in_trend": trend, "exited": exited})
    return {"tr": tr, "m20": [ref_mean(tr, i, 20) for i in range(len(rows))],
            "m40": [ref_mean(tr, i, 40) for i in range(len(rows))], "bars": bars, "events": events,
            "refused": refused}


def same(a, b, where):
    if a is None or b is None:
        assert a is None and b is None, (where, a, b)
    else:
        assert a == pytest.approx(b, abs=1e-9), where


def assert_parity(df, warmup=60):
    ref, got = ref_walk(df, warmup), C.bands_true_atr(df, warmup=warmup)
    widths = C._atr_widths(df)
    tr = C._true_ranges(C._clean_ohlc(df))
    assert len(widths) == len(tr) == len(df)
    for i in range(len(df)):
        same(tr[i], ref["tr"][i], ("tr", i))
        for w, m, n in zip(widths[i], (ref["m20"][i], ref["m40"][i]), (20, 40)):
            same(w, None if m is None else 2 * m, (f"mean{n}", i))
    assert [b["date"] for b in got["bars"]] == [b["date"] for b in ref["bars"]]
    for g, r in zip(got["bars"], ref["bars"]):
        for k in ("keltner_up", "keltner_dn", "upper", "lower"):
            same(g[k], r[k], (k, r["date"]))
        assert g["in_trend"] == r["in_trend"], r["date"]
    assert [(e["kind"], e["date"]) for e in got["events"]] == [e[:2] for e in ref["events"]]
    for e, r in zip(got["events"], ref["events"]):
        same(e["level"], r[2], r)
    assert [(x["date"], x["close"]) for x in got["refused"]] == [x[:2] for x in ref["refused"]]
    for x, r in zip(got["refused"], ref["refused"]):
        same(x["level"], r[2], r)
    return ref, got


# ── 3. parity: complete, missing, invalid ──────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sym", SYMS)
def test_parity_complete_history(sym):
    df = real(sym)
    ref, got = assert_parity(df)
    assert ref["tr"][0] is None and None not in ref["tr"][1:]       # only the first row lacks a previous close
    assert got["events"] and got["refused"] == []
    assert next(i for i, w in enumerate(C._atr_widths(df)) if w[0] is not None) == 20
    assert next(i for i, w in enumerate(C._atr_widths(df)) if w[1] is not None) == 40


@pytest.mark.parametrize("sym", SYMS)
@pytest.mark.parametrize("col", ["open", "high", "low", "close"])
def test_parity_missing_values(sym, col):
    df = real(sym)
    for k in range(70, len(df), 53):
        df = put(df, k, **{col: NAN})
    ref, _ = assert_parity(df)
    assert ref["tr"][70] is None
    assert (ref["tr"][71] is None) == (col == "close")              # only a missing close spoils the next row


def test_parity_missing_first_close():
    df = put(real("XBI"), 0, close=NAN)
    ref, _ = assert_parity(df)
    assert ref["tr"][1] is None and ref["tr"][2] is not None


BAD_ROWS = {                                                        # (row -> values, does it spoil the close?)
    "zero_high": (lambda r: {"high": 0.0}, False),
    "negative_low": (lambda r: {"low": -1.0}, False),
    "inf_high": (lambda r: {"high": INF}, False),
    "zero_open": (lambda r: {"open": 0.0}, False),
    "open_above_high": (lambda r: {"open": r["high"] + 0.02}, False),
    "open_below_low": (lambda r: {"open": r["low"] - 0.02}, False),
    "zero_close": (lambda r: {"close": 0.0}, True),
    "negative_close": (lambda r: {"close": -r["close"]}, True),
    "inf_close": (lambda r: {"close": INF}, True),
    "close_above_high": (lambda r: {"close": r["high"] + 0.02}, True),
    "close_below_low": (lambda r: {"close": r["low"] - 0.02}, True),
    "high_below_low": (lambda r: {"high": r["low"], "low": r["high"]}, True),
}


@pytest.mark.parametrize("kind", sorted(BAD_ROWS))
def test_parity_invalid_rows(kind):
    make, spoils_close = BAD_ROWS[kind]
    df = real("SMH")
    for k in range(70, len(df), 53):
        assert df.iloc[k]["high"] > df.iloc[k]["low"]
        df = put(df, k, **make(df.iloc[k]))
    ref, got = assert_parity(df)
    widths = C._atr_widths(df)
    assert widths[69][0] is not None                               # the row before is complete
    assert widths[70] == (None, None)                              # an invalid row is unknown, not a wide range
    assert (ref["tr"][71] is None) == spoils_close
    assert (df.index[70].date() in {b["date"] for b in got["bars"]}) == (not spoils_close)


def test_half_a_cent_outside_the_range_is_rounding_not_invalid():
    df = ohlc([100.0] * 60)
    ok = put(df, 50, close=100.104, open=99.896)                   # 0.004 outside: inside the CENT tolerance
    assert C._atr_widths(ok)[50][0] is not None
    for col, v in (("close", 100.106), ("open", 99.894)):          # 0.006 outside
        assert C._atr_widths(put(df, 50, **{col: v}))[50] == (None, None)
    assert_parity(ok)


def test_a_high_a_hair_below_its_low_is_still_invalid():
    df = put(ohlc([100.0] * 60), 50, high=99.999, low=100.001)     # the close is inside the rounding, the row is not
    assert C._atr_widths(df)[50] == (None, None)
    assert_parity(df)


def test_one_invalid_row_leaves_the_window_once_it_has_rolled_out():
    df = put(ohlc([100.0] * 130), 50, high=99.0, low=101.0)        # inverted: its close is unknown too
    w = C._atr_widths(df)
    assert all(w[i][0] is None for i in range(50, 71)) and w[71][0] is not None
    assert all(w[i][1] is None for i in range(50, 91)) and w[91][1] is not None


def test_invalid_close_is_no_bar_in_the_research_form_only():
    df = put(ohlc([100.0] * 45 + [110.0 + i for i in range(10)]), 50, close=-5.0)
    atr, paper = C.bands_true_atr(df, warmup=JUMP), C.run(df, warmup=JUMP)
    assert [e["kind"] for e in atr["events"]] == [C.ENTRY]         # a bogus -5 never fires an exit
    assert len(atr["bars"]) == len(df) - 1
    assert len(paper["bars"]) == len(df)                           # the paper form reads what it always read


def test_an_invalid_open_is_never_the_fill_price():
    df = ohlc([100.0] * 45 + [110.0, 111.0, 112.0])
    e = C.bands_true_atr(put(df, 46, open=0.0), warmup=JUMP)["events"][0]
    assert (e["bar"], e["fill_open"], e["fill_date"]) == (JUMP, 112.0, df.index[47].date())
    assert C.bands_true_atr(df, warmup=JUMP)["events"][0]["fill_open"] == 111.0


# ── 1. no entry without a known stop ───────────────────────────────────────────────────────────────────────────
def hole_frame(n_after=3):
    """Row 24 lacks its low: outside every 20-row window from row 44 on, inside every 40-row window through 63.
    So at the jump bar yesterday's upper band is known and the entry day's lower band is not."""
    return put(ohlc([100.0] * 45 + [110.0 + i for i in range(n_after)]), 24, low=NAN)


def test_entry_with_unknown_stop_is_refused():
    df = hole_frame()
    res = C.bands_true_atr(df, warmup=JUMP)
    assert res["bars"][44]["upper"] is not None and res["bars"][45]["lower"] is None
    assert res["events"] == []
    assert not any(b["in_trend"] for b in res["bars"])
    assert res["state"]["in_trend"] is False
    assert all(res["state"][k] is None for k in ("entry_date", "entry_bar", "stop"))
    first = res["refused"][0]
    assert first == {"date": df.index[45].date(), "close": 110.0, "level": res["bars"][44]["upper"],
                     "reason": "stop_not_known"}
    assert C.REFUSED_NO_STOP == "stop_not_known"
    # discriminator: the same bars with row 24 whole do enter, and refuse nothing
    whole = C.bands_true_atr(ohlc([100.0] * 45 + [110.0, 111.0, 112.0]), warmup=JUMP)
    assert [(e["kind"], e["bar"]) for e in whole["events"]] == [(C.ENTRY, JUMP)] and whole["refused"] == []


def test_the_entry_days_own_bad_row_refuses_the_entry():
    """Yesterday's bands are both known; the entry day's own high is missing, so its lower band is not."""
    df = put(ohlc([100.0] * 45 + [110.0]), 45, high=NAN)
    res = C.bands_true_atr(df, warmup=JUMP)
    assert res["bars"][44]["upper"] is not None and res["bars"][44]["lower"] is not None
    assert res["events"] == [] and [x["date"] for x in res["refused"]] == [df.index[45].date()]
    assert C.bands_true_atr(ohlc([100.0] * 45 + [110.0]), warmup=JUMP)["events"]


def test_a_later_bar_enters_normally_once_both_bands_are_known():
    df = hole_frame(n_after=30)
    res = C.bands_true_atr(df, warmup=JUMP)
    assert [(e["kind"], e["bar"]) for e in res["events"]] == [(C.ENTRY, 64)]     # row 24 left the 40-row window
    assert [x["date"] for x in res["refused"]] == [d.date() for d in df.index[45:64]]
    assert res["bars"][64]["lower"] is not None and res["bars"][65]["stop"] == res["bars"][64]["lower"]
    assert_parity(df, warmup=JUMP)


def test_unknown_upper_band_is_no_signal_so_nothing_is_refused():
    res = C.bands_true_atr(put(ohlc([100.0] * 45 + [110.0]), 44, high=NAN), warmup=JUMP)
    assert res["events"] == [] and res["refused"] == []


def test_too_short_a_history_refuses_instead_of_entering_without_a_stop():
    """Rows 21-39 know ATR20 but not ATR40: with no warm-up they used to enter with no stop at all."""
    df = ohlc([100.0] * 25 + [110.0] * 5)
    res = C.bands_true_atr(df, warmup=25)
    assert res["events"] == [] and res["refused"][0]["date"] == df.index[25].date()


@pytest.mark.parametrize("sym", SYMS)
@pytest.mark.parametrize("col", ["high", "low", "close"])
def test_every_day_in_trend_has_a_known_stop_on_real_bars_with_holes(sym, col):
    df = real(sym)
    for k in range(70, len(df), 53):
        df = put(df, k, **{col: NAN})
    res = C.bands_true_atr(df, warmup=60)
    i_of = {b["date"]: i for i, b in enumerate(res["bars"])}
    for e in res["events"]:
        if e["kind"] == C.ENTRY:
            assert res["bars"][i_of[e["date"]]]["lower"] is not None
    for p, b in zip(res["bars"], res["bars"][1:]):
        if p["in_trend"]:
            assert b["stop"] is not None
    entered = {e["date"] for e in res["events"]}
    assert res["refused"] and not entered & {x["date"] for x in res["refused"]}
    assert all(not res["bars"][i_of[x["date"]]]["in_trend"] for x in res["refused"])


# ── the averaging form, and two separate labelled outputs ──────────────────────────────────────────────────────
def test_atr_is_the_simple_mean_not_wilder_smoothing():
    df = ohlc([100.0] * 60, spread=1.0)
    df = put(df, 30, high=121.0)                                   # one 22-wide day among 2-wide days
    w = C._atr_widths(df)
    assert w[30][0] == w[49][0] == pytest.approx(2 * (19 * 2 + 22) / 20)     # flat while it is in the window
    assert w[50][0] == pytest.approx(2 * 2.0)                      # and gone the day it leaves (Wilder would decay)


def test_paper_and_atr_outputs_are_separate_and_labelled():
    df = hole_frame()
    paper, atr = C.run(df, warmup=JUMP), C.bands_true_atr(df, warmup=JUMP)
    assert paper["form"] == "paper_close_change" and atr["form"] == "true_atr_research"
    assert "refused" not in paper                                  # the paper result keeps exactly its keys
    assert set(atr) - set(paper) == {"refused"} and set(paper) <= set(atr)
    assert [e["kind"] for e in paper["events"]] == [C.ENTRY]       # the paper rule never reads a low
    clean = C.run(ohlc([100.0] * 45 + [110.0, 111.0, 112.0]), warmup=JUMP)
    assert repr(clean["bars"]) == repr(paper["bars"]) and repr(clean["events"]) == repr(paper["events"])


def test_paper_form_keeps_its_own_early_entry():
    """The refusal belongs to the research form: with no warm-up the paper form behaves as it always did."""
    df = ohlc([100.0] * 25 + [110.0] * 5)
    res = C.run(df, warmup=25)
    assert [(e["kind"], e["bar"]) for e in res["events"]] == [(C.ENTRY, 25)]


def test_served_state_is_the_paper_form_and_carries_no_refusal():
    df = real("SMH")
    ss = B.market_days(date(2026, 1, 2), date(2026, 12, 24))
    s = C.live_state("SMH", df, sessions=ss)
    assert s["form"] == C.FORM_PAPER and "refused" not in s
    assert s == C.live_state("SMH", put(df, len(df) - 3, high=0.0, low=-1.0), sessions=ss)
