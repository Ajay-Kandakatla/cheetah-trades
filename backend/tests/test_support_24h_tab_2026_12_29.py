"""Support tab, "Last 24 hours" read — what the page SAYS about its own read.

Ajay, 2026-12-29, on the Support tab at `tf=24h`: "Our calculation is wrong can
make sure our logic is right please on 24 hour time frame.."

This build moves no box, no level and no stop. It pins that the counts, the
sentences, the touch stamps and the printed stop say what the code does:

  B1  drawn-vs-found counts what was FOUND, breaks and sweeps as LEVELS
  B2  the "what feeds this read" words, silent on the daily fallback
  B3  a touch is stamped with the bar it happened on
  B4  a support reclaimed from below is not a support that held
  B7  a stop that would print ON the band edge prints to four decimals
  V23 the last minute printed, as a number, never now()

Prices are synthetic. docs/supply_demand/support_24h_read_2026_12_29.md
"""
from __future__ import annotations

import copy
import inspect
import json
import os
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps import support as S
from supply_demand import mood as mood_mod
from supply_demand import patterns as P
from supply_demand import smc
from supply_demand import timeframes as TF

INTRADAY_KEYS = (TF.M1_TODAY, TF.M5_TODAY, TF.H24, TF.M15, TF.H1)
AS_OF = "2026-09-23 12:15:00"
BAR_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
DAY_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}$")
THIN_TAPE = ("Extended-hours prints are thin — a touch here is a print, "
             "not a defended level.")


# ── frames ───────────────────────────────────────────────────────────────────

def _saw(low: float, high: float, leg: int, n: int) -> np.ndarray:
    one = np.concatenate([np.linspace(low, high, leg, endpoint=False),
                          np.linspace(high, low, leg, endpoint=False)])
    return np.resize(one, n)


def _frame(closes, index, half: float = 0.05) -> pd.DataFrame:
    c = np.asarray(closes, dtype=float)
    return pd.DataFrame({"open": c, "high": c + half, "low": c - half,
                         "close": c, "volume": np.full(len(c), 1e6)}, index=index)


def _daily() -> pd.DataFrame:
    """300 daily bars, 80-92 — disjoint from every intraday price here."""
    return _frame(_saw(80.0, 92.0, 10, 300),
                  pd.bdate_range("2025-06-02", periods=300))


def _utc5(n: int) -> pd.DatetimeIndex:
    """`n` five-minute stamps, naive UTC, the way `frame_for` indexes."""
    return pd.date_range("2026-09-22 08:00", periods=n, freq="5min")


def _ext_index(n: int) -> pd.DatetimeIndex:
    """The last `n` end-stamped bars of two 04:00-20:00 ET days, naive UTC.
    The closing bar of a day is 20:00 ET = 00:00 UTC on the NEXT date."""
    days = [pd.date_range(f"{d} 04:05", f"{d} 20:00", freq="5min",
                          tz="America/New_York")
            for d in ("2026-09-21", "2026-09-22")]
    return days[0].append(days[1]).tz_convert("UTC").tz_localize(None)[-n:]


def _with_session(df: pd.DataFrame) -> pd.DataFrame:
    et = df.index.tz_localize("UTC").tz_convert("America/New_York")
    hm = [t.strftime("%H:%M") for t in et]
    return df.assign(session=["premarket" if t <= "09:30" else
                              "rth" if t <= "16:00" else "afterhours"
                              for t in hm])


def _wire(monkeypatch, intra: pd.DataFrame, meta: dict | None = None):
    from sepa import prices
    monkeypatch.setattr(prices, "load_prices", lambda sym, *a, **k: _daily())
    monkeypatch.setattr(TF, "intraday_raw", lambda sym, key=None: None)
    monkeypatch.setattr(TF, "frame_for",
                        lambda sym, key, **k: (intra.copy(),
                                               {"tf": key, **(meta or {})}))
    monkeypatch.setattr(P, "opening_range", lambda sym, minutes: None)
    return S


def _get(tf: str, window: str = "6m") -> dict:
    out = S.for_symbol("TEST", window, tf=tf)
    assert not out.get("error"), out.get("error")
    return out


@pytest.fixture
def tab(monkeypatch):
    """The plain pattern: no `as_of`, no `session` column."""
    return _wire(monkeypatch, _frame(_saw(100.0, 104.0, 10, 340), _utc5(340)))


@pytest.fixture
def tab_asof(monkeypatch):
    return _wire(monkeypatch, _frame(_saw(100.0, 104.0, 10, 340), _utc5(340)),
                 {"as_of": AS_OF})


@pytest.fixture
def tab_ext(monkeypatch):
    """An extended-hours frame that holds its own levels. 353 bars put a saw
    TROUGH on the first day's 20:00 ET bar."""
    df = _with_session(_frame(_saw(100.0, 104.0, 10, 353), _ext_index(353)))
    return _wire(monkeypatch, df)


@pytest.fixture
def gapped_ext(monkeypatch):
    """A ramp: no swing, no level — the named daily fallback, WITH an
    overnight read beside it."""
    df = _with_session(_frame(np.linspace(100.0, 140.0, 200), _ext_index(200)))
    return _wire(monkeypatch, df)


# ── B1: found vs drawn ───────────────────────────────────────────────────────

def _with_blocks(at: list) -> pd.DataFrame:
    """The saw, with a down candle at each index and a displacement up-candle
    after it. Without these the frame has open == close: no order block."""
    df = _frame(_saw(100.0, 104.0, 10, 340), _utc5(340))
    o, h, l, c = (df.columns.get_loc(k) for k in ("open", "high", "low", "close"))
    for i in at:
        df.iloc[i, o] = df.iloc[i, c] + 0.03
        df.iloc[i + 1, o] = df.iloc[i + 1, c] - 0.30
        df.iloc[i + 1, h] = df.iloc[i + 1, c] + 0.45
        df.iloc[i + 1, l] = df.iloc[i + 1, c] - 0.45
    return df


# newest first. The 5th newest (300) is the one nearest the last price.
BLOCKS_AT = [330, 326, 312, 307, 300, 293]


def _drawn_blocks(out: dict) -> list:
    return [(b["lo"], b["hi"]) for b in out["tile"]["bands"]
            if b["kind"] == "order_block"]


def test_the_two_literals_have_names_and_kept_their_values():
    assert S.SMC_SERVED_NEWEST == 4 and S.OVERLAY_NEAREST == 2


def test_six_blocks_found_four_served_two_drawn_and_it_says_so(monkeypatch):
    df = _with_blocks(BLOCKS_AT)
    assert [b["idx"] for b in smc.order_blocks(df)] == BLOCKS_AT, "fixture"
    _wire(monkeypatch, df)
    out = _get(TF.H24)
    assert len(out["smc"]["order_blocks"]) == 4
    assert out["smc"]["found"]["order_block"] == 6
    assert out["overlay"]["found"]["order_block"] == 6
    assert out["overlay"]["drawn"]["order_block"] == 2
    note = out["overlay"]["note"]
    assert "order blocks 2 of 6" in note
    assert f"newest {S.SMC_SERVED_NEWEST}" in note
    assert "nearest two of each kind" not in json.dumps(out, default=str)


def test_NEGATIVE_the_drawing_rule_did_not_move(monkeypatch):
    """The nearest block of all is the 5th newest: cut before the pick, so it
    is NOT drawn. Which boxes to draw is his call, not this build's."""
    df = _with_blocks(BLOCKS_AT)
    _wire(monkeypatch, df)
    out = _get(TF.H24)
    last = out["last_price"]
    blocks = smc.order_blocks(df.tail(TF.tf_spec(TF.H24)["bars"]))

    def far(b):
        return abs((b["lo"] + b["hi"]) / 2 - last)
    nearest = min(blocks, key=far)
    assert blocks.index(nearest) == 4, "fixture: the 5th newest is nearest"
    drawn = _drawn_blocks(out)
    assert (nearest["lo"], nearest["hi"]) not in drawn
    assert drawn == [(b["lo"], b["hi"]) for b in sorted(blocks[:4], key=far)[:2]]


def _breaks_frame(peaks: list) -> pd.DataFrame:
    """Chop with wicks to 100 / 102 (closes at 101, so nothing breaks), then
    one wave per extra peak, then closes past the last one."""
    rows = []                                                # (high, low, close)
    for k in range(270):
        rows.append((102.0 if k % 12 == 5 else 101.05,
                     100.0 if k % 12 == 11 else 100.95, 101.0))
    rows += [(101.05, 100.95, 101.0)] * 3 + [(peaks[0], 100.95, 101.0)] \
        + [(101.05, 100.95, 101.0)] * 3
    for top, nxt in zip(peaks, peaks[1:] + [None]):
        if nxt is None:
            rows += [(top + 0.15 + 0.1 * k, top + 0.05 + 0.1 * k,
                      top + 0.1 + 0.1 * k) for k in range(5)]
        else:
            rows += [(top + 0.3, top + 0.1, top + 0.2), (nxt, top + 0.2, top + 0.4)]
            rows += [(top + 0.35 - 0.05 * k, top + 0.25 - 0.05 * k,
                      top + 0.3 - 0.05 * k) for k in range(3)]
    a = np.array(rows, dtype=float)
    return pd.DataFrame({"open": a[:, 2], "high": a[:, 0], "low": a[:, 1],
                         "close": a[:, 2], "volume": 1e6}, index=_utc5(len(a)))


def _sweeps_frame(pokes: list) -> pd.DataFrame:
    """Chop far back (the bands), a swing-free ramp, three rising dips at
    101.0 / 101.5 / 102.0, then bars that wick to each poke and close at 103."""
    rows = [(102.0 if k % 12 == 5 else 101.05,
             100.0 if k % 12 == 11 else 100.95, 101.0) for k in range(168)]
    ramp = np.linspace(102.2, 102.9, 115)
    rows += [(c + 0.05, c - 0.05, c) for c in ramp]
    for at, low in ((248, 101.0), (258, 101.5), (268, 102.0)):
        h, _l, c = rows[at]
        rows[at] = (h, low, c)
    rows += [(103.05, low, 103.0) for low in pokes]
    a = np.array(rows, dtype=float)
    return pd.DataFrame({"open": a[:, 2], "high": a[:, 0], "low": a[:, 1],
                         "close": a[:, 2], "volume": 1e6}, index=_utc5(len(a)))


def test_one_swing_closed_past_five_times_is_ONE_level(monkeypatch):
    df = _breaks_frame([102.0])
    events = smc.structure_breaks(df.tail(TF.tf_spec(TF.H24)["bars"]))
    assert len(events) == 5, "fixture: the engine repeats the event per close"
    _wire(monkeypatch, df)
    out = _get(TF.H24)
    assert out["smc"]["found"]["bos"] == 1
    assert out["overlay"]["found"]["bos"] == 1
    assert out["overlay"]["drawn"]["bos"] == 1
    note = out["overlay"]["note"] or ""
    assert "structure-break" not in note and "of 5" not in note


def test_three_swings_broken_say_1_of_3(monkeypatch):
    df = _breaks_frame([102.0, 103.0, 104.0])
    events = smc.structure_breaks(df.tail(TF.tf_spec(TF.H24)["bars"]))
    assert len(events) > 3, "fixture: more events than levels"
    _wire(monkeypatch, df)
    out = _get(TF.H24)
    assert out["smc"]["found"]["bos"] == 3
    assert ("structure-break levels 1 of 3 — the one broken most recently"
            in out["overlay"]["note"])


def test_one_swing_low_swept_five_times_is_ONE_level(monkeypatch):
    df = _sweeps_frame([101.8] * 5)
    events = smc.liquidity_sweeps(df.tail(TF.tf_spec(TF.H24)["bars"]))
    assert len(events) == 5, "fixture"
    _wire(monkeypatch, df)
    out = _get(TF.H24)
    assert out["smc"]["found"]["sweep"] == 1
    assert out["overlay"]["found"]["sweep"] == 1
    note = out["overlay"]["note"] or ""
    assert "swept levels" not in note and "of 5" not in note


def test_three_swing_lows_swept_say_1_of_3(monkeypatch):
    df = _sweeps_frame([101.8, 101.8, 101.3, 100.9])
    assert len(smc.liquidity_sweeps(df)) == 4, "fixture"
    _wire(monkeypatch, df)
    out = _get(TF.H24)
    assert out["smc"]["found"]["sweep"] == 3
    assert ("swept levels 1 of 3 — the one swept most recently"
            in out["overlay"]["note"])


def test_level_count():
    ev = [{"level_idx": i, "direction": d}
          for i, d in ((7, "bullish"), (7, "bullish"), (3, "bearish"), (3, "bearish"))]
    assert S._level_count(ev, "direction") == 2
    # one swing index broken both ways is two levels, not one
    assert S._level_count([ev[0], {**ev[0], "direction": "bearish"}], "direction") == 2
    # NEGATIVE: an event without level_idx counts as itself
    assert S._level_count(ev + [{"direction": "bullish"}], "direction") == 5
    assert S._level_count(None, "direction") == 0
    assert S._level_count([], "direction") == 0


def _brk(level_idx=None, **kw) -> dict:
    out = {"kind": "BOS", "direction": "bullish", "level": 105.0, **kw}
    return out if level_idx is None else {**out, "level_idx": level_idx}


def _overlay(smc_read, gaps=()):
    return S._draw_overlay({"bands": [], "lines": []}, list(gaps), smc_read,
                           None, 100.0)


def test_draw_overlay_counts_levels_from_the_list_when_found_is_absent():
    four = [_brk(9), _brk(9), _brk(4), _brk(4)]
    assert _overlay({"breaks": four})["found"]["bos"] == 2


@pytest.mark.parametrize("given, want", [
    (0, 1),            # never below what is drawn
    (15, 15),
    (True, 2),         # a bool is not a count
    ("15", 2), (None, 2), (1.0, 2),
])
def test_NEGATIVE_draw_overlay_only_trusts_an_int_and_never_undercuts_drawn(given, want):
    out = _overlay({"breaks": [_brk(9), _brk(4)], "found": {"bos": given}})
    assert out["drawn"]["bos"] == 1
    assert out["found"]["bos"] == want


def test_draw_overlay_old_call_shape_and_nothing_left_out():
    """Events without `level_idx` (the direct callers) still count, and when
    everything found is drawn there is no note."""
    out = _overlay({"order_blocks": [{"lo": 97, "hi": 98, "displacement_atr": 2.1}],
                    "breaks": [_brk()],
                    "sweeps": [{"side": "sell_side", "level": 89.0}]})
    assert out["found"] == {"fvg": 0, "order_block": 1, "bos": 1, "sweep": 1}
    assert out["note"] is None
    assert _overlay(None)["note"] is None


def test_the_gap_clause():
    gaps = [{"kind": "demand", "lo": 95 - k, "hi": 96 - k} for k in range(3)]
    assert _overlay(None, gaps)["note"] == (
        "not everything found is drawn: gaps 2 of 3 — the 2 nearest the last price")


def test_real_bars_evidence_NOT_a_gate(monkeypatch):
    """The saved day he asked about. Runs on this Mac only (the file is not in
    the repo); the synthetic tests above are the gate."""
    path = (Path.home() / "clinet-test/eod-audits/research"
            / "2026-12-29_crml_order_block_24h/crml_24h_app_bars.json")
    if not path.exists():
        pytest.skip("saved bars not on this machine")
    raw = json.loads(path.read_text())
    names = {"pre": "premarket", "rth": "rth", "ah": "afterhours"}
    idx = (pd.DatetimeIndex([pd.Timestamp(r["t"]) for r in raw])
           .tz_localize("America/New_York").tz_convert("UTC").tz_localize(None))
    df = pd.DataFrame({"open": [r["o"] for r in raw], "high": [r["h"] for r in raw],
                       "low": [r["l"] for r in raw], "close": [r["c"] for r in raw],
                       "volume": [r["v"] for r in raw],
                       "session": [names[r["s"]] for r in raw]}, index=idx)
    _wire(monkeypatch, df)
    out = _get(TF.H24)
    assert sorted(_drawn_blocks(out)) == sorted(
        (raw[i]["l"], raw[i]["h"]) for i in (182, 169))
    assert out["smc"]["found"] == {"order_block": 10, "bos": 15, "sweep": 10}
    assert out["overlay"]["drawn"]["order_block"] == 2
    assert len(out["smc"]["order_blocks"]) == 4


# ── B2: what feeds the read ──────────────────────────────────────────────────

def _default(fn, name):
    return inspect.signature(fn).parameters[name].default


def test_read_basis_names_what_the_engine_is_bound_to(tab_ext):
    text = _get(TF.H24)["read_basis"]
    assert f"last {_default(smc.order_blocks, 'lookback')} bars only" in text
    assert f"last {_default(P.atr, 'period')} closed bars" in text
    assert TF.ext_session_span() in text
    assert "every 5-minute bar in the frame" in text


def test_read_basis_follows_the_ENGINE_not_the_constant(tab_ext, monkeypatch):
    bound = _default(smc.order_blocks, "lookback")
    # NEGATIVE: moving the module constant alone does not move the engine
    monkeypatch.setattr(smc, "SWEEP_LOOKBACK", 77)
    assert f"last {bound} bars only" in S._read_basis(TF.tf_spec(TF.H24))
    monkeypatch.setitem(smc.order_blocks.__kwdefaults__, "lookback", 77)
    assert "last 77 bars only" in _get(TF.H24)["read_basis"]


@pytest.mark.parametrize("tf, window", [
    ("daily", "6m"), (TF.WEEKLY, "1y"), (TF.M15, "6m"), (TF.H1, "6m")])
def test_NEGATIVE_no_read_basis_off_the_extended_frames(tab_ext, tf, window):
    assert _get(tf, window)["read_basis"] is None


def test_NEGATIVE_the_daily_fallback_makes_no_own_bars_claim(gapped_ext):
    out = _get(TF.H24)
    assert out["levels_fallback"], "fixture: this must be the fallback"
    assert out["read_basis"] is None
    assert out["overnight"], "fixture: the overnight read is served here too"
    assert out["overnight"]["note"] == THIN_TAPE
    note = out["trade_levels_note"]
    assert note, "fixture: the daily bands carry a plan"
    assert "the daily ATR of" in note
    assert "5-minute ATR" not in note and "this frame" not in note


def test_NEGATIVE_read_basis_is_silent_when_it_cannot_be_built():
    assert S._read_basis({}) is None


def test_the_own_bars_frame_says_so(tab_ext):
    out = _get(TF.H24)
    assert out["levels_fallback"] is None
    assert "read from every bar" in out["overnight"]["note"]
    assert "the 5-minute ATR of" in out["trade_levels_note"]


# ── B4 + the overnight note ──────────────────────────────────────────────────

BAND = [{"lo": 100.0, "hi": 101.0}]
LID = [{"lo": 104.0, "hi": 105.0}]


def _overnight(rth_close, after, **kw):
    """`after` = (low, high, close) per after-hours bar."""
    rows = [(rth_close - 0.1, rth_close + 0.1, rth_close)] * 3 + list(after)
    a = np.array(rows, dtype=float)
    df = pd.DataFrame({"open": a[:, 2], "high": a[:, 1], "low": a[:, 0],
                       "close": a[:, 2],
                       "session": ["rth"] * 3 + ["afterhours"] * len(after)},
                      index=pd.date_range("2026-09-22 19:50", periods=len(a),
                                          freq="5min"))
    return S.overnight_read(df, BAND, LID, **kw)


def test_the_overnight_note_claims_own_bars_only_when_told():
    after = [(100.6, 102.0, 101.8)]
    plain = _overnight(102.0, after)["note"]
    own = _overnight(102.0, after, levels_from_frame=True)["note"]
    assert plain == THIN_TAPE
    assert own.startswith(THIN_TAPE)
    assert own.endswith("pre-market and after-hours included.")
    for text in (plain, own):
        assert "regular" not in text


def test_a_band_price_came_up_through_is_from_below():
    read = _overnight(99.0, [(98.9, 100.5, 100.4), (100.4, 101.9, 101.8)])
    t, = [x for x in read["touches"] if x["side"] == "support"]
    assert t["held"] is True and t["from_below"] is True


@pytest.mark.parametrize("close", [100.5, 100.0, 102.0])   # inside, on the low, above
def test_NEGATIVE_a_close_inside_or_above_is_not_from_below(close):
    read = _overnight(close, [(100.3, 101.5, 101.2), (101.1, 102.0, 101.9)])
    t, = [x for x in read["touches"] if x["side"] == "support"]
    assert t["held"] is True and t["from_below"] is False


def test_NEGATIVE_overhead_carries_no_from_below_and_the_word_is_gone():
    read = _overnight(102.0, [(101.9, 104.5, 103.0)])
    t, = [x for x in read["touches"] if x["side"] == "overhead"]
    assert "from_below" not in t
    assert "bounce" not in json.dumps(read).lower()


# ── B3: a touch names its bar ────────────────────────────────────────────────

def _touches(out: dict) -> list:
    return [m["date"] for m in out["tile"]["markers"]
            if m["kind"] in (S.TOUCH_LOW_KIND, S.TOUCH_HIGH_KIND)]


@pytest.mark.parametrize("tf", INTRADAY_KEYS)
def test_every_intraday_touch_joins_a_drawn_bar(tab, tf):
    out = _get(tf)
    dates = _touches(out)
    assert dates, "no marker at all"
    assert len(out["tile"]["markers"]) <= S.MAX_TOUCH_MARKERS
    bars = {b["t"] for b in out["tile"]["bars"]}
    for d in dates:
        assert BAR_STAMP.match(d) and d in bars, d


def test_the_20_00_ET_bar_keeps_the_ET_date(tab_ext):
    """That bar is 00:00 UTC on the next day."""
    dates = _touches(_get(TF.H24))
    assert "2026-09-21 20:00" in dates
    assert not [d for d in dates if d.startswith("2026-09-22 00:0")]


@pytest.mark.parametrize("tf, window", [("daily", "6m"), (TF.WEEKLY, "1y")])
def test_NEGATIVE_daily_and_weekly_touches_stay_dates(tab, tf, window):
    dates = _touches(_get(tf, window))
    assert dates
    assert all(DAY_STAMP.match(d) for d in dates), dates


def test_NEGATIVE_the_daily_fallback_touches_stay_dates(gapped_ext):
    out = _get(TF.H24)
    assert out["levels_fallback"]
    dates = _touches(out)
    assert dates and all(DAY_STAMP.match(d) for d in dates), dates


# ── V23: the last minute printed ─────────────────────────────────────────────

def test_the_last_minute_is_served_as_a_number(tab_asof):
    out = _get(TF.H24)
    assert out["as_of"] == AS_OF, "the string stays what it was"
    assert out["last_minute_epoch"] == pd.Timestamp(AS_OF, tz="UTC").timestamp()


def test_NEGATIVE_no_as_of_no_number(tab):
    assert _get(TF.H24)["last_minute_epoch"] is None


def test_NEGATIVE_daily_keeps_its_fetch_epoch(tab, monkeypatch):
    monkeypatch.setattr(S, "_shared_frame_as_of", lambda sym: 1787760000.0)
    S._deep_cache.clear()
    out = _get("daily")
    assert out["as_of"] == 1787760000.0
    assert out["last_minute_epoch"] is None


@pytest.mark.parametrize("bad", ["garbage", "NaT", "", "  ", None, 0, 1.7e9, True])
def test_NEGATIVE_an_unreadable_stamp_is_None(bad):
    assert S._naive_utc_epoch(bad) is None


def test_the_epoch_is_the_same_moment_in_any_zone_and_never_now():
    want = pd.Timestamp(AS_OF, tz="UTC").timestamp()
    for text in (AS_OF, "2026-09-23 12:15:00+00:00", "2026-09-23 08:15:00-04:00"):
        assert S._naive_utc_epoch(text) == want
    assert abs(S._naive_utc_epoch("2020-01-02 15:00:00") - time.time()) > 60


# ── B7: the stop as it prints ────────────────────────────────────────────────

DEMAND = {"kind": "demand", "lo": 2.14, "hi": 2.21}
SUPPLY = {"kind": "supply", "lo": 2.32, "hi": 2.38}
QUIET, NORMAL = 0.0197, 0.0584                                   # ATR
DISPLAY_KEYS = {"stop_exact", "stop_shown"}


def _strip(rows: list) -> list:
    return [{**r, "trade": ({k: v for k, v in r["trade"].items()
                             if k not in DISPLAY_KEYS} if r.get("trade") else None)}
            for r in rows]


def test_a_stop_that_would_print_on_the_edge_gains_decimals():
    rows = P.attach_levels([DEMAND, SUPPLY], 2.31, QUIET)
    assert [r["trade"]["stop"] for r in rows] == [2.14, 2.38], "fixture: ON the edge"
    assert rows[0]["trade"]["stop_buffer"] == 0.0049
    long_, short = (r["trade"] for r in S._with_stop_shown(rows))
    assert (long_["stop_exact"], long_["stop_shown"]) == (2.1351, "$2.1351")
    assert (short["stop_exact"], short["stop_shown"]) == (2.3849, "$2.3849")


@pytest.mark.parametrize("last, atr, basis", [
    (2.31, NORMAL, "ATR"), (12.31, QUIET, "floor")])
def test_NEGATIVE_a_stop_already_past_the_edge_prints_as_before(last, atr, basis):
    row, = S._with_stop_shown(P.attach_levels([DEMAND], last, atr))
    assert row["trade"]["buffer_basis"] == basis
    assert row["trade"]["stop"] == 2.13
    assert row["trade"]["stop_shown"] == "$2.13"


def test_NEGATIVE_no_display_key_without_a_plan_or_a_buffer():
    inside, = S._with_stop_shown(P.attach_levels([SUPPLY], 2.35, QUIET))
    assert inside["trade"] is None and not DISPLAY_KEYS & set(inside)
    trade = P.trade_levels(DEMAND, 2.31, QUIET)
    bare = {k: v for k, v in trade.items() if k != "stop_buffer"}
    row, = S._with_stop_shown([{**DEMAND, "trade": bare}])
    assert row["trade"] == bare
    assert S._with_stop_shown([]) == []


def test_NEGATIVE_a_number_that_disagrees_with_the_engine_is_never_printed():
    trade = P.trade_levels(DEMAND, 2.31, QUIET)
    assert S._stop_shown(DEMAND, {**trade, "stop": 2.12}) == {}
    assert S._stop_shown(DEMAND, {**trade, "side": "flat"}) == {}
    assert S._stop_shown(DEMAND, {**trade, "stop_buffer": 0.0}) == {}
    assert S._stop_shown(None, trade) == {} and S._stop_shown(DEMAND, None) == {}


def _signal(atr: float) -> dict:
    sig = mood_mod.signal(None, [DEMAND], {"score": 60, "label": "test"},
                          last_price=2.20, atr_value=atr)
    assert sig["action"] == "BUY", sig
    return sig


def test_the_buy_card_bullet_follows_the_plan_line():
    sig = _signal(QUIET)
    before = copy.deepcopy(sig)
    out = S._signal_with_stop_shown(sig)
    assert sig == before, "the engine's own dict was mutated"
    assert out["trade"]["stop_shown"] == "$2.1351"
    old, = [r for r in sig["reasons"] if r.startswith("stop 2.14 = ")]
    new, = [r for r in out["reasons"] if r.startswith("stop 2.1351 = ")]
    assert new[len("stop 2.1351 = "):] == old[len("stop 2.14 = "):]
    assert not [r for r in out["reasons"] if r.startswith("stop 2.14 = ")]
    assert [r for r in out["reasons"] if r != new] == \
        [r for r in sig["reasons"] if r != old]


def test_NEGATIVE_the_bullet_is_left_alone_when_two_decimals_are_right():
    sig = _signal(NORMAL)
    out = S._signal_with_stop_shown(sig)
    assert out["trade"]["stop_shown"] == "$2.13"
    assert out["reasons"] == sig["reasons"]


@pytest.mark.parametrize("reasons", [
    ["mood 60 (test)"],
    ["stop 2.14 = a", "stop 2.14 = b"],
    ["stop 2.145 = a"], []])
def test_NEGATIVE_the_bullet_must_be_found_exactly_once(reasons):
    sig = {**_signal(QUIET), "reasons": list(reasons)}
    assert S._signal_with_stop_shown(sig)["reasons"] == reasons


def test_NEGATIVE_no_signal_and_a_WAIT_pass_straight_through():
    assert S._signal_with_stop_shown(None) is None
    wait = mood_mod.signal(None, [DEMAND], {"score": 0, "label": "test"},
                           last_price=2.20, atr_value=QUIET)
    assert wait["action"] == "WAIT"
    assert S._signal_with_stop_shown(wait) is wait


# ── B7: proof that nothing but the print moved ───────────────────────────────

ENGINE_KEYS = {"side", "entry", "stop", "target1", "target_basis",
               "risk_per_share", "risk_pct", "rr", "distance_pct",
               "stop_buffer", "buffer_basis"}


def test_the_engine_dicts_carry_no_display_key():
    assert set(P.trade_levels(DEMAND, 2.31, QUIET)) == ENGINE_KEYS
    assert set(_signal(QUIET)["trade"]) == ENGINE_KEYS


def test_with_stop_shown_returns_new_rows_and_leaves_the_old_ones():
    rows = P.attach_levels([DEMAND, SUPPLY], 2.31, QUIET)
    before = copy.deepcopy(rows)
    out = S._with_stop_shown(rows)
    assert rows == before and out is not rows
    for a, b in zip(rows, out):
        assert a is not b and a["trade"] is not b["trade"]


def _cheap(monkeypatch):
    """The saw at 1/50 scale: about $2, where the buffer is under half a cent.
    338 bars leave the last price just above the support band."""
    df = _frame(_saw(100.0, 104.0, 10, 338) / 50.0, _utc5(338), half=0.001)
    return _wire(monkeypatch, df)


def test_the_payload_rows_are_the_engine_rows_plus_two_keys(monkeypatch):
    _cheap(monkeypatch)
    real, calls = P.attach_levels, []
    monkeypatch.setattr(P, "attach_levels",
                        lambda *a, **k: calls.append((a, k)) or real(*a, **k))
    out = _get(TF.H24)
    args, kw = calls[-1]
    assert out["trade_levels"], "fixture"
    assert any(DISPLAY_KEYS <= set(r["trade"] or {}) for r in out["trade_levels"])
    assert _strip(out["trade_levels"]) == real(*args, **kw)


def test_the_ledger_receives_the_engines_own_signal(monkeypatch):
    _cheap(monkeypatch)
    monkeypatch.setattr(mood_mod, "mood",
                        lambda df: {"score": 60, "label": "test"})
    seen = []
    monkeypatch.setattr(S, "_record_signal",
                        lambda sym, tf, sig, px: seen.append(copy.deepcopy(sig)))
    out = _get(TF.M15)
    sig, = seen
    assert sig["action"] == "BUY"
    assert set(sig["trade"]) == ENGINE_KEYS
    assert [r for r in sig["reasons"]
            if r.startswith(f"stop {sig['trade']['stop']} = ")]
    # …while the tab's copy prints the four-decimal form
    shown = out["signal"]["trade"]
    assert shown["stop"] == sig["trade"]["stop"]
    assert shown["stop_shown"] == f"${shown['stop_exact']:.4f}"
    assert [r for r in out["signal"]["reasons"]
            if r.startswith(f"stop {shown['stop_exact']:.4f} = ")]


def test_NEGATIVE_no_other_backend_file_knows_the_display_keys():
    root = Path(S.__file__).resolve().parents[1]
    skip = {".venv", "tests", "__pycache__", "node_modules"}
    hits = set()
    for here, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            if not name.endswith(".py"):
                continue
            path = Path(here) / name
            text = path.read_text(encoding="utf-8", errors="ignore")
            if any(t in text for t in ("stop_shown", "stop_exact", "trade_levels_note")):
                hits.add(str(path.relative_to(root)))
    assert hits == {"chart_maps/support.py"}


# ── the sentence under the entry / stop table ────────────────────────────────

def test_trade_levels_note_prints_the_buffer_the_rows_carry():
    rows = P.attach_levels([DEMAND, SUPPLY], 2.31, QUIET)
    note = S._trade_levels_note(rows, QUIET, "5-minute")
    mult = f"{_default(P.trade_levels, 'buffer_atr'):g}"
    assert f"a buffer of $0.0049 ({mult} × the 5-minute ATR of 0.0197)" in note
    # NEGATIVE: the ATR is never named as the buffer, and no tick rule (7.5)
    assert "buffer of $0.0197" not in note
    assert "cent" not in note and "broker" not in note


def test_NEGATIVE_the_floor_basis_names_the_floor_not_an_ATR():
    rows = P.attach_levels([DEMAND], 12.31, QUIET)
    note = S._trade_levels_note(rows, QUIET, "5-minute")
    assert f"the {P.MIN_STOP_BUFFER_PCT:g}% of price floor" in note
    assert "ATR" not in note


def test_NEGATIVE_no_rows_or_no_shared_buffer_no_note():
    assert S._trade_levels_note([], QUIET, "5-minute") is None
    assert S._trade_levels_note(None, QUIET, "5-minute") is None
    no_plan = P.attach_levels([SUPPLY], 2.35, QUIET)
    assert S._trade_levels_note(no_plan, QUIET, "5-minute") is None
    mixed = (P.attach_levels([DEMAND], 2.31, QUIET)
             + P.attach_levels([DEMAND], 2.31, NORMAL))
    assert S._trade_levels_note(mixed, QUIET, "5-minute") is None


def test_without_a_bar_size_the_note_names_none():
    rows = P.attach_levels([DEMAND], 2.31, QUIET)
    assert "× the ATR of 0.0197" in S._trade_levels_note(rows, QUIET, None)
