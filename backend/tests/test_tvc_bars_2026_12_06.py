"""⇄ TV-style chart bars — chart_maps/tvc_bars.py (spec tvchart rev 2 §3.2, WP be-bars, 2026-12-06).

Ajay 2026-12-06 (as relayed): "Since we have full night trading enabled.. Can you actually use Traderview charts please.
Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our massive data in to
trader view."

Every outside call is injected (`fetch_fn`, `splits_fn`, `clock`, `now`); the conftest refuser on
`daytrading.data._http_get` stays in place — a test that reaches it is a bug. NEGATIVE cases throughout.

Mutation checks run by hand (purge __pycache__ first), each one turned this file red:
  * flip adjusted_check's comparison (`<` → `>`)        → test_split_adjusted_read_is_checked_true_and_keyed fails
  * hand basis_of the frame's window (served rows only)  → test_ONE_BASIS_the_same_on_all_five_frames fails
  * drop the `s != "on"` test in view_cut                → test_live_sunday_evening_5m_starts_at_fridays_first_bar fails
"""
from __future__ import annotations

import json
import math
import threading
import time as _time
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from fastapi import Query

from catalysts.medical import reaction as RX
from catalysts.medical.reaction import add_market_days, is_market_day
from chart_maps import tvc_bars as T
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as C
from daytrading import data as D

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
SRC = Path(T.__file__).read_text()


def et(y, m, d, hh=12, mm=0, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=ET)


def wall(x):
    return datetime.utcfromtimestamp(x)


def xs(y, m, d, hh, mm=0):
    import calendar
    return calendar.timegm(datetime(y, m, d, hh, mm).timetuple())


# ── a synthetic Massive tape ─────────────────────────────────────────────────────────────────────────────────────────
def intraday_starts(frm, to, sec, until, overnight=True):
    out = []
    d = frm
    while d <= to:
        if is_market_day(d):
            t = datetime.combine(d, dtime(4, 0), ET)
            while t < datetime.combine(d, dtime(20, 0), ET):
                out.append(t)
                t = (t.astimezone(UTC) + timedelta(seconds=sec)).astimezone(ET)
        if overnight and is_market_day(d + timedelta(days=1)):
            t = datetime.combine(d, dtime(20, 0), ET)
            while t < datetime.combine(d + timedelta(days=1), dtime(4, 0), ET):
                out.append(t)
                t = (t.astimezone(UTC) + timedelta(seconds=sec)).astimezone(ET)
        d += timedelta(days=1)
    return [s for s in out if s.astimezone(UTC) < until.astimezone(UTC)]          # the forming bar too, as Massive serves it


def daily_starts(frm, to, until):
    out = []
    d = frm
    while d <= to:
        if is_market_day(d) and (d < until.date() or (d == until.date() and until.time() >= dtime(4, 0))):
            out.append(datetime.combine(d, dtime(0, 0), ET))
        d += timedelta(days=1)
    return out


def frame_of(starts, *, split=None, applied=True, adjusted=True, base=1.0, vol=100.0):
    idx = pd.DatetimeIndex([s.astimezone(UTC).replace(tzinfo=None) for s in starts])
    px = []
    for s in starts:
        p = base
        if split is not None and s.date() < split[0]:
            p = base / split[1] * (split[1] if (adjusted and applied) else 1.0)
        px.append(p)
    return pd.DataFrame({"open": px, "high": [p * 1.01 for p in px], "low": [p * 0.99 for p in px], "close": px,
                         "volume": [vol] * len(px)}, index=idx)


class Fetch:
    """`fetch_fn` fake: records every call; serves the synthetic tape up to `now`."""

    def __init__(self, now, *, overnight=True, split=None, applied=True, fail=False, exc=None, empty=False,
                 daily_fail=False, min_frm=None, only=None, hook=None):
        self.now, self.overnight, self.split, self.applied = now, overnight, split, applied
        self.fail, self.exc, self.empty, self.daily_fail = fail, exc, empty, daily_fail
        self.min_frm, self.only, self.hook = min_frm, only, hook
        self.calls = []

    def __call__(self, msym, frm, to, cb=None, multiplier=1, timespan="minute", adjusted=True):
        self.calls.append({"msym": msym, "frm": frm, "to": to, "cb": cb, "m": multiplier, "ts": timespan,
                           "adjusted": adjusted})
        if self.hook is not None:
            self.hook(self)
        if self.exc is not None:
            raise self.exc
        if self.fail or (timespan == "day" and self.daily_fail):
            return D._provider_failed()
        if self.empty:
            return None
        if self.min_frm is not None and frm > self.min_frm:
            return None
        if timespan == "day":
            st = daily_starts(frm, to, self.now)
        else:
            st = intraday_starts(frm, to, multiplier * 60, self.now, self.overnight)
        if self.only is not None:
            st = [s for s in st if self.only(s)]
        if not st:
            return None
        return frame_of(st, split=self.split, applied=self.applied, adjusted=adjusted)

    def checks(self):
        return [c for c in self.calls if c["ts"] == "day" and c["adjusted"] is False]


def none_splits(sym, since):
    return []


def split_of(day, frm, to):
    def fn(sym, since):
        return [{"execution_date": day, "split_from": frm, "split_to": to}]
    return fn


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def run(now, tf="5m", **kw):
    f = kw.pop("fetch", None) or Fetch(now)
    kw.setdefault("splits_fn", none_splits)
    out = T.build(kw.pop("symbol", "MU"), now, tf=tf, fetch_fn=f, **kw)
    return out, f


@pytest.fixture(autouse=True)
def _clean():
    T.reset()
    D.clear_fetch_failed()
    yield
    T.reset()
    D.clear_fetch_failed()


def _strict(b):
    def _refuse(tok):
        raise ValueError(f"non-JSON constant {tok}")
    return json.loads(b, parse_constant=_refuse)


# ── constants / payload shape ────────────────────────────────────────────────────────────────────────────────────────
def test_constants_are_the_named_house_values():
    assert T.API_PATH == "/chart-maps/tvc/bars/{symbol}"
    assert T.READERS == T.READERS_OWNER == "owner"
    assert T.DEFAULT_TF == GC.RUN_BASE_FRAME == "5m"
    assert T.LIVE_TTL_SEC == C.RUNCHART_MEMO_SEC - C.RUNCHART_MEMO_SLACK_SEC == 55
    assert T.SESSION_WORDS == {"on": "🌙 overnight", "pre": C.RUNCHART_WORDS["pre"], "ah": C.RUNCHART_WORDS["ah"]}
    assert [f[0] for f in T.FRAMES] == ["1m", "5m", "15m", "1h", "1D"]


def test_ok_payload_carries_exactly_the_spec_keys():
    out, _f = run(et(2026, 12, 8, 12))
    assert set(out) == {"state", "symbol", "tf", "bar_sec", "frames", "bars", "has_more", "forming", "view_bars",
                        "right_gap_bars", "roll_hour", "tick_until", "session_words", "splits", "basis", "notes",
                        "as_of_et", "refresh_sec", "source", "text"}
    assert out["state"] == "ok" and out["symbol"] == "MU" and out["tf"] == "5m" and out["bar_sec"] == 300
    assert out["frames"] == [{"key": k, "label": k} for k in ("1m", "5m", "15m", "1h", "1D")]
    assert set(out["bars"]) == {"t", "x", "o", "h", "l", "c", "v", "s"}
    assert out["roll_hour"] == 20 and out["right_gap_bars"] == C.RUNCHART_RIGHT_GAP_BARS
    assert out["as_of_et"] == "12:00:00" and out["source"] == T.SOURCE_TEXT and out["text"] is None
    assert out["basis"] == "" and out["splits"] == []


# ── frames ───────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("tf, m, ts, sec", [(k, m, ts, sec) for k, m, ts, sec in T.FRAMES])
def test_each_frame_asks_the_right_multiplier_and_timespan(tf, m, ts, sec):
    out, f = run(et(2026, 12, 8, 12), tf)
    assert out["state"] == "ok" and out["tf"] == tf and out["bar_sec"] == sec
    c = f.calls[0]
    assert (c["m"], c["ts"], c["adjusted"]) == (m, ts, True) and c["msym"] == "MU"
    assert isinstance(c["cb"], dict) and c["cb"] is not D._CB


@pytest.mark.parametrize("raw", ["3m", "", None, 5, "5M", Query(None), "1d"])
def test_NEGATIVE_junk_tf_is_the_default(raw):
    assert T.tf_of(raw) == "5m"
    out, f = run(et(2026, 12, 8, 12), raw)
    assert out["tf"] == "5m" and f.calls[0]["m"] == 5


def test_span_days_reads_the_house_specs():
    from sepa.prices import PERIOD_DAYS
    from supply_demand.timeframes import H1, M15, tf_spec
    assert T.span_days("1m") == 3 and T.span_days("5m") == 7
    assert T.span_days("15m") == tf_spec(M15)["days"] and T.span_days("1h") == tf_spec(H1)["days"]
    assert T.span_days("1D") == PERIOD_DAYS["2y"]


# ── sessions ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("start, sec, want", [
    (et(2026, 12, 6, 21, 0), 300, "on"),
    (et(2026, 12, 4, 19, 55), 300, "ah"),
    (et(2026, 12, 7, 20, 0), 300, "on"),
    (et(2026, 12, 8, 3, 55), 300, "on"),
    (et(2026, 12, 8, 4, 0), 300, "pre"),
    (et(2026, 12, 8, 9, 25), 300, "pre"),
    (et(2026, 12, 8, 9, 30), 300, None),
    (et(2026, 12, 8, 15, 55), 300, None),
    (et(2026, 12, 8, 16, 0), 300, "ah"),
    (et(2026, 11, 27, 13, 0), 300, "ah"),          # half day
    (et(2026, 11, 27, 12, 55), 300, None),
    (et(2026, 12, 8, 9, 0), 3600, None),           # 1h 09:00 bucket = regular (last minute 09:59)
    (et(2026, 12, 8, 16, 0), 3600, "ah"),
    (et(2026, 12, 7, 20, 0), 3600, "on"),
    (et(2026, 12, 8, 3, 0), 3600, "on"),
    (et(2026, 12, 8, 4, 0), 3600, "pre"),
    (et(2026, 12, 8, 9, 29), 60, "pre"),
    (et(2026, 12, 8, 15, 59), 60, None),
])
def test_session_code(start, sec, want):
    assert T.session_code(start, sec) == want


def test_trade_date_rolls_at_the_overnight_open():
    assert T.trade_date(et(2026, 12, 6, 21, 0).replace(tzinfo=None)) == date(2026, 12, 7)
    assert T.trade_date(et(2026, 12, 7, 19, 55).replace(tzinfo=None)) == date(2026, 12, 7)
    assert T.trade_date(et(2026, 12, 8, 3, 55).replace(tzinfo=None)) == date(2026, 12, 8)


def test_columns_tag_sessions_and_sunday_evening_is_monday():
    st = [et(2026, 12, 6, 21, 0), et(2026, 12, 7, 4, 0), et(2026, 12, 7, 9, 30), et(2026, 12, 7, 16, 0)]
    got = T.columns(frame_of(st), "5m")
    b = got["bars"]
    assert b["s"] == ["on", "pre", None, "ah"] and got["dropped"] == 0
    assert b["x"] == [xs(2026, 12, 6, 21), xs(2026, 12, 7, 4), xs(2026, 12, 7, 9, 30), xs(2026, 12, 7, 16)]
    assert b["t"][0] == int(st[0].timestamp())
    assert T._td_of_x(b["x"][0], "5m") == date(2026, 12, 7)


def test_daily_columns_have_no_session_and_every_x_is_a_midnight():
    st = daily_starts(date(2026, 11, 2), date(2026, 12, 4), et(2026, 12, 5))
    got = T.columns(frame_of(st), "1D")
    assert got["bars"]["s"] == [None] * len(st) and len(st) > 20
    assert all(x % 86400 == 0 for x in got["bars"]["x"])
    assert wall(got["bars"]["x"][-1]).date() == date(2026, 12, 4)


def test_x_strictly_rises_across_both_clock_changes_and_a_repeat_is_dropped_and_counted():
    fall = [datetime(2026, 11, 1, 4, 0, tzinfo=UTC) + timedelta(hours=h) for h in range(8)]      # 00:00 … 03:00 ET, 01:00 twice
    spring = [datetime(2026, 3, 8, 5, 0, tzinfo=UTC) + timedelta(hours=h) for h in range(6)]     # 00:00, 01:00, 03:00 …
    got = T.columns(frame_of([s.astimezone(ET) for s in fall + spring]), "1h")
    x = got["bars"]["x"]
    assert all(b > a for a, b in zip(x, x[1:]))
    assert got["dropped"] == 1 and len(x) == len(fall) + len(spring) - 1


def test_overnight_gap_is_two_bars_nothing_invented():
    got = T.columns(frame_of([et(2026, 12, 8, 19, 55), et(2026, 12, 9, 4, 0)]), "5m")
    assert len(got["bars"]["t"]) == 2 and got["bars"]["s"] == ["ah", "pre"]


def test_NEGATIVE_nan_inf_zero_negative_prices_dropped_and_nan_volume_is_zero():
    st = [et(2026, 12, 8, 10, m) for m in range(0, 30, 5)]
    df = frame_of(st)
    df.iloc[1, df.columns.get_loc("close")] = float("nan")
    df.iloc[2, df.columns.get_loc("open")] = float("inf")
    df.iloc[3, df.columns.get_loc("low")] = 0.0
    df.iloc[4, df.columns.get_loc("high")] = -1.0
    df.iloc[5, df.columns.get_loc("volume")] = float("nan")
    got = T.columns(df, "5m")
    assert got["dropped"] == 4 and len(got["bars"]["t"]) == 2 and got["bars"]["v"][-1] == 0.0
    f = Fetch(et(2026, 12, 8, 12))
    orig = f.__call__

    def bad(msym, frm, to, **kw):
        d = orig(msym, frm, to, **kw)
        d.iloc[-3, d.columns.get_loc("close")] = float("nan")
        d.iloc[-2, d.columns.get_loc("volume")] = float("nan")
        return d
    out = T.build("MU", et(2026, 12, 8, 12), tf="5m", fetch_fn=bad, splits_fn=none_splits)
    assert {"kind": "dropped", "text": T.DROPPED_TEXT.format(n=1)} in out["notes"]
    body = T.body("MU", "5m", None, et(2026, 12, 8, 12), fetch_fn=bad, splits_fn=none_splits)
    j = _strict(body)
    json.dumps(j, allow_nan=False)
    assert 0.0 in j["bars"]["v"]


def test_prices_and_volume_are_rounded():
    st = [et(2026, 12, 8, 10, 0)]
    df = frame_of(st, base=1.234567891, vol=12.34567)
    b = T.columns(df, "5m")["bars"]
    assert b["c"] == [round(1.234567891, T.PX_DP)] and b["v"] == [round(12.34567, T.VOL_DP)]


# ── live window + first view [C2, C8] ────────────────────────────────────────────────────────────────────────────────
def _assert_live_is_the_cut(out, f, tf):
    """A live answer NEVER carries a bar before view_cut of what was read."""
    c = f.calls[0]
    full = T.columns(f.__class__(f.now, overnight=f.overnight)(c["msym"], c["frm"], c["to"], multiplier=c["m"],
                                                                 timespan=c["ts"]), tf)["bars"]
    cut = T.view_cut(full, tf)
    assert out["bars"]["t"] == full["t"][cut:]
    assert out["view_bars"] == len(out["bars"]["t"])


def test_live_tuesday_noon_5m_reads_from_sunday_serves_from_monday_evening():
    now = et(2026, 12, 8, 12)
    out, f = run(now)
    assert f.calls[0]["frm"] == date(2026, 12, 6) and f.calls[0]["to"] == date(2026, 12, 9)
    assert wall(out["bars"]["x"][0]) == datetime(2026, 12, 7, 20, 0)
    assert out["has_more"] is True and out["refresh_sec"] == 60
    _assert_live_is_the_cut(out, f, "5m")


def test_live_sunday_evening_5m_starts_at_fridays_first_bar():
    now = et(2026, 12, 6, 20, 5)
    out, f = run(now)
    assert f.calls[0]["frm"] == date(2026, 12, 2)
    b = out["bars"]
    assert wall(b["x"][0]) == datetime(2026, 12, 3, 20, 0)          # Friday's first bar = Thu 20:00
    assert wall(b["x"][-1]) == datetime(2026, 12, 6, 20, 0) and b["s"][-1] == "on"
    assert out["view_bars"] == len(b["t"])
    _assert_live_is_the_cut(out, f, "5m")


def test_live_monday_0400_with_one_premarket_bar_starts_sunday_evening():
    now = et(2026, 12, 7, 4, 5)
    out, f = run(now)
    b = out["bars"]
    assert wall(b["x"][0]) == datetime(2026, 12, 6, 20, 0) and b["s"][-1] == "pre"
    _assert_live_is_the_cut(out, f, "5m")


def test_live_15m_sunday_evening_two_counted_dates_plus_the_moon_bars():
    now = et(2026, 12, 6, 20, 5)
    f = Fetch(now)
    out, f = run(now, "15m", fetch=f)
    assert f.calls[0]["frm"] == date(2026, 12, 1)
    b = out["bars"]
    assert wall(b["x"][0]) == datetime(2026, 12, 2, 20, 0)          # Thursday's first bar
    assert {T._td_of_x(x, "15m") for x, s in zip(b["x"], b["s"]) if s != "on"} == {date(2026, 12, 3), date(2026, 12, 4)}
    assert b["s"][-1] == "on"
    _assert_live_is_the_cut(out, f, "15m")


def test_live_1m_is_the_newest_240_of_the_read():
    now = et(2026, 12, 8, 12)
    out, f = run(now, "1m")
    assert f.calls[0]["frm"] == date(2026, 12, 6)
    assert len(out["bars"]["t"]) == 240 == out["view_bars"]
    _assert_live_is_the_cut(out, f, "1m")


def test_live_1d_reads_126_market_days_back_serves_the_newest_126():
    now = et(2026, 12, 8, 12)
    out, f = run(now, "1D")
    assert f.calls[0]["frm"] == add_market_days(date(2026, 12, 8), -126)
    assert len(out["bars"]["t"]) == 126 and wall(out["bars"]["x"][-1]).date() == date(2026, 12, 8)
    assert out["tick_until"] is None and out["forming"] is True


def test_NEGATIVE_only_moon_bars_read_serves_every_bar():
    now = et(2026, 12, 6, 20, 20)
    f = Fetch(now, only=lambda s: s >= et(2026, 12, 6, 20, 0))
    out, f = run(now, fetch=f)
    assert len(out["bars"]["t"]) == 4 and set(out["bars"]["s"]) == {"on"}
    assert T.view_cut(out["bars"], "5m") == 0


def test_NEGATIVE_holiday_monday_reads_from_friday():
    now = et(2027, 1, 18, 12)                                       # MLK day
    out, f = run(now)
    assert f.calls[0]["frm"] == date(2027, 1, 13)                   # Fri 01-15 → Thu 01-14 − 1 day


def test_NEGATIVE_a_raising_calendar_helper_reads_span_days_back_still_ok(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("calendar down")
    monkeypatch.setattr(RX, "add_market_days", boom)
    now = et(2026, 12, 8, 12)
    out, f = run(now)
    assert f.calls[0]["frm"] == date(2026, 12, 8) - timedelta(days=T.span_days("5m"))
    assert out["state"] == "ok"


def test_NEGATIVE_a_history_page_is_never_cut():
    now = et(2026, 12, 8, 12)
    live, _ = run(now)
    before = live["bars"]["t"][0]
    out, f = run(now, before=before)
    assert len({T._td_of_x(x, "5m") for x in out["bars"]["x"]}) > 2
    assert out["bars"]["t"][-1] == before


# ── no data / errors ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_an_empty_200_is_empty_and_held_live_ttl():
    now = et(2026, 12, 8, 12)
    f, clk = Fetch(now, empty=True), Clock()
    j = _strict(T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits, clock=clk))
    assert j["state"] == "empty" and j["text"] == T.EMPTY_TEXT.format(frame="5m", sym="MU", n=3)
    clk.t += T.LIVE_TTL_SEC - 1
    T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    assert len(f.calls) == 1
    clk.t += 2
    T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    assert len(f.calls) == 2


@pytest.mark.parametrize("raw", ["", "  ", "$$$", "ABCDEFGHIJKL", None, Query(None), 7])
def test_NEGATIVE_bad_symbol_reads_nothing(raw):
    f = Fetch(et(2026, 12, 8, 12))
    out = T.build(raw, et(2026, 12, 8, 12), fetch_fn=f, splits_fn=none_splits)
    assert out["state"] == "bad_symbol" and out["text"] == C.RUNCHART_BAD_SYMBOL_TEXT
    j = _strict(T.body(raw, None, None, et(2026, 12, 8, 12), fetch_fn=f, splits_fn=none_splits))
    assert j["state"] == "bad_symbol"
    assert f.calls == []


def test_NEGATIVE_a_provider_failure_is_error_and_never_held():
    now = et(2026, 12, 8, 12)
    f = Fetch(now, fail=True)
    j = _strict(T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits))
    assert j == {"state": "error", "symbol": "MU", "tf": "5m", "text": T.ERROR_TEXT.format(sym="MU")}
    T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits)
    assert len(f.calls) == 2


def test_NEGATIVE_a_raising_fetch_is_error_never_a_raise():
    out, _ = run(et(2026, 12, 8, 12), fetch=Fetch(et(2026, 12, 8, 12), exc=RuntimeError("boom")))
    assert out["state"] == "error" and out["text"] == T.ERROR_TEXT.format(sym="MU")


def test_NEGATIVE_the_module_breaker_is_its_own(monkeypatch):
    from tests.test_daytrading_data_et_today import _R
    monkeypatch.setattr(D, "stocks_key", lambda: "k")
    monkeypatch.setattr(D, "_http_get", lambda url, **kw: _R(500, {}))
    D._CB["fails"], D._CB["open_until"] = 0, 0.0
    for _ in range(D._CB_TRIP_AFTER):
        df, st = T.read("MU", "5m", date(2026, 12, 7), date(2026, 12, 8))
        assert df is None and st == "failed"
    assert T._BREAKER["fails"] == D._CB_TRIP_AFTER and T._BREAKER["open_until"] > 0
    assert D._CB == {"fails": 0, "open_until": 0.0}


def test_NEGATIVE_a_build_fault_is_the_fault_text(monkeypatch):
    monkeypatch.setattr(T, "columns", lambda *a, **k: 1 / 0)
    out, _ = run(et(2026, 12, 8, 12))
    assert out == {"state": "error", "symbol": "MU", "tf": "5m", "text": T.FAULT_TEXT.format(sym="MU")}


def test_off_reads_nothing(monkeypatch):
    monkeypatch.setattr(T, "ON", False)
    out, f = run(et(2026, 12, 8, 12))
    assert out == {"state": "off"} and f.calls == []


# ── splits [C1, C4] ──────────────────────────────────────────────────────────────────────────────────────────────────
SPLIT_DAY = date(2026, 12, 7)


def test_split_adjusted_read_is_checked_true_and_keyed():
    now = et(2026, 12, 7, 10)
    f = Fetch(now, split=(SPLIT_DAY, 22.0), applied=True)
    out, f = run(now, fetch=f, splits_fn=split_of("2026-12-07", 22, 1), symbol="ABTS")
    assert out["basis"] == "2026-12-07:22:1"
    assert len(out["splits"]) == 1
    row = out["splits"][0]
    assert row["adjusted"] is True and row["date"] == "2026-12-07" and row["from"] == 22 and row["to"] == 1
    assert row["text"] == T.SPLIT_ADJUSTED_TEXT.format(to=1.0, frm=22.0, day="2026-12-07", ratio=22.0)
    assert "×22" in row["text"] and "1-for-22" in row["text"]
    assert {"kind": "split", "text": row["text"]} in out["notes"]
    chk = f.checks()
    assert len(chk) == 1 and chk[0]["frm"] == SPLIT_DAY - timedelta(days=T.SPLIT_CHECK_DAYS)
    assert chk[0]["to"] == SPLIT_DAY - timedelta(days=1)


def test_NEGATIVE_split_not_adjusted_is_false_basis_empty_and_rechecked_after_live_ttl():
    now = et(2026, 12, 7, 10)
    clk = Clock()
    f = Fetch(now, split=(SPLIT_DAY, 22.0), applied=False)
    calls = []

    def sp(sym, since):
        calls.append(since)
        return [{"execution_date": "2026-12-07", "split_from": 22, "split_to": 1}]
    out = T.build("ABTS", now, tf="5m", fetch_fn=f, splits_fn=sp, clock=clk)
    assert out["basis"] == "" and out["splits"][0]["adjusted"] is False
    assert out["splits"][0]["text"] == T.SPLIT_UNADJUSTED_TEXT.format(to=1.0, frm=22.0, day="2026-12-07")
    assert {"kind": "split_unadjusted", "text": out["splits"][0]["text"]} in out["notes"]
    assert len(f.checks()) == 1
    clk.t += T.LIVE_TTL_SEC - 1
    T.build("ABTS", now, tf="5m", fetch_fn=f, splits_fn=sp, clock=clk)
    assert len(f.checks()) == 1
    clk.t += 2
    T.build("ABTS", now, tf="5m", fetch_fn=f, splits_fn=sp, clock=clk)
    assert len(f.checks()) == 2
    assert len(calls) == 1                                          # the split list itself held SPLITS_TTL_SEC
    from sepa.prices import PERIOD_DAYS
    assert calls[0] == (date(2026, 12, 7) - timedelta(days=PERIOD_DAYS["2y"])).isoformat()


def test_split_15_for_1_cigl():
    now = et(2026, 12, 7, 10)
    f = Fetch(now, split=(SPLIT_DAY, 15.0), applied=True)
    out, _ = run(now, fetch=f, splits_fn=split_of("2026-12-07", 15, 1), symbol="CIGL")
    assert out["basis"] == "2026-12-07:15:1" and "×15" in out["splits"][0]["text"]


def test_ONE_BASIS_the_same_on_all_five_frames():
    now = et(2026, 12, 16, 12)
    got = {}
    for tf in ("1m", "5m", "15m", "1h", "1D"):
        f = Fetch(now, split=(SPLIT_DAY, 22.0), applied=True)
        out, _ = run(now, tf, fetch=f, splits_fn=split_of("2026-12-07", 22, 1), symbol="ABTS")
        assert out["state"] == "ok"
        got[tf] = out
    assert {o["basis"] for o in got.values()} == {"2026-12-07:22:1"}
    assert got["1m"]["splits"] == [] and got["5m"]["splits"] == []
    assert [r["date"] for r in got["1D"]["splits"]] == ["2026-12-07"]


def test_basis_of_is_handed_no_bar_and_no_frame():
    import inspect
    assert list(inspect.signature(T.basis_of).parameters) == ["splits", "checked", "today"]


def test_horizon_saturday_reaches_mondays_split():
    now = et(2026, 12, 5, 12)
    f = Fetch(now, split=(SPLIT_DAY, 22.0), applied=True)
    out, f = run(now, fetch=f, splits_fn=split_of("2026-12-07", 22, 1), symbol="ABTS")
    assert T.horizon(date(2026, 12, 5)) == date(2026, 12, 7)
    assert out["basis"] == "2026-12-07:22:1" and len(f.checks()) == 1
    assert [r["date"] for r in out["splits"]] == ["2026-12-07"]


def test_horizon_the_sunday_before_a_monday_holiday_reaches_tuesday():
    now = et(2027, 1, 17, 12)
    f = Fetch(now, split=(date(2027, 1, 19), 10.0), applied=True)
    out, _ = run(now, fetch=f, splits_fn=split_of("2027-01-19", 10, 1), symbol="ABTS")
    assert T.horizon(date(2027, 1, 17)) == date(2027, 1, 19)
    assert out["basis"] == "2027-01-19:10:1"


def test_NEGATIVE_a_split_two_market_days_ahead_is_out_of_horizon():
    now = et(2026, 12, 5, 12)
    f = Fetch(now, split=(date(2026, 12, 8), 22.0), applied=True)
    out, f = run(now, fetch=f, splits_fn=split_of("2026-12-08", 22, 1), symbol="ABTS")
    assert out["basis"] == "" and out["splits"] == [] and f.checks() == []


def test_NEGATIVE_older_applied_plus_newer_unadjusted_keys_the_older():
    now = et(2026, 12, 7, 10)
    f = Fetch(now, split=(SPLIT_DAY, 22.0), applied=False)

    def sp(sym, since):
        return [{"execution_date": "2026-06-01", "split_from": 1, "split_to": 2},
                {"execution_date": "2026-12-07", "split_from": 22, "split_to": 1}]
    out, _ = run(now, fetch=f, splits_fn=sp, symbol="ABTS")
    assert out["basis"] == "2026-06-01:1:2"


def test_NEGATIVE_a_raising_split_check_is_unchecked_ok_basis_none_and_waits_to_retry():
    now = et(2026, 12, 8, 12)
    clk = Clock()
    n = []

    def boom(sym, since):
        n.append(1)
        raise RuntimeError("splits down")
    out = T.build("MU", now, fetch_fn=Fetch(now), splits_fn=boom, clock=clk)
    assert out["state"] == "ok" and out["basis"] is None
    assert {"kind": "split_unchecked", "text": C.RUNCHART_SPLIT_UNCHECKED_TEXT} in out["notes"]
    T.build("MU", now, fetch_fn=Fetch(now), splits_fn=boom, clock=clk)
    assert len(n) == 1
    clk.t += C.RUNCHART_SPLIT_RETRY_SEC + 1
    T.build("MU", now, fetch_fn=Fetch(now), splits_fn=boom, clock=clk)
    assert len(n) == 2


def test_NEGATIVE_the_two_daily_reads_fail_basis_none():
    now = et(2026, 12, 7, 10)
    f = Fetch(now, split=(SPLIT_DAY, 22.0), daily_fail=True)
    out, _ = run(now, fetch=f, splits_fn=split_of("2026-12-07", 22, 1), symbol="ABTS")
    assert out["state"] == "ok" and out["basis"] is None
    assert out["splits"][0]["adjusted"] is None
    assert out["splits"][0]["text"] == T.SPLIT_LISTED_TEXT.format(to=1.0, frm=22.0, day="2026-12-07")


def test_a_split_18_months_back_lists_no_row_on_5m_but_keys_the_basis():
    now = et(2026, 12, 16, 12)
    f = Fetch(now, split=(date(2025, 6, 2), 22.0), applied=True)
    out, _ = run(now, fetch=f, splits_fn=split_of("2025-06-02", 22, 1), symbol="ABTS")
    assert out["splits"] == [] and out["basis"] == "2025-06-02:22:1"


def test_adjusted_check_answers():
    split = {"execution_date": "2026-12-07", "split_from": 22.0, "split_to": 1.0}
    now = et(2026, 12, 7, 10)
    assert T.adjusted_check("ABTS", split, fetch_fn=Fetch(now, split=(SPLIT_DAY, 22.0)))[0] is True
    a, r = T.adjusted_check("ABTS", split, fetch_fn=Fetch(now, split=(SPLIT_DAY, 22.0)))
    assert math.isclose(r, 22.0)
    assert T.adjusted_check("ABTS", split, fetch_fn=Fetch(now, split=(SPLIT_DAY, 22.0), applied=False)) == (False, 1.0)
    f = Fetch(now)
    assert T.adjusted_check("ABTS", dict(split, split_from=1.0), fetch_fn=f) == (None, None) and f.calls == []
    assert T.adjusted_check("ABTS", split, fetch_fn=Fetch(now, empty=True)) == (None, None)


def test_basis_of_rules():
    sp = [{"execution_date": "2026-06-01", "split_from": 1, "split_to": 2},
          {"execution_date": "2026-12-07", "split_from": 22, "split_to": 1}]
    today = date(2026, 12, 7)
    assert T.basis_of(None, True, today) is None
    assert T.basis_of([], None, today) == ""
    assert T.basis_of(sp, True, today) == "2026-12-07:22:1"
    assert T.basis_of(sp, None, today) is None
    assert T.basis_of(sp, False, today) == "2026-06-01:1:2"
    assert T.basis_of(sp[1:], False, today) == ""
    same_day = [{"execution_date": "2026-12-07", "split_from": 1, "split_to": 2},
                {"execution_date": "2026-12-08", "split_from": 22, "split_to": 1}]
    assert T.basis_of(same_day, False, today) is None               # the one before it is not past yet


# ── paging ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_paging_keeps_the_boundary_bar_and_zeroes_the_live_fields():
    now = et(2026, 12, 8, 12)
    live, _ = run(now)
    before = live["bars"]["t"][0]
    out, f = run(now, before=str(before))
    assert out["bars"]["t"][-1] == before and all(t <= before for t in out["bars"]["t"])
    assert out["refresh_sec"] == 0 and out["view_bars"] == 0 and out["tick_until"] is None
    assert out["forming"] is False and out["has_more"] is True
    assert f.calls[0]["to"] == date(2026, 12, 8) and f.calls[0]["frm"] == date(2026, 12, 8) - timedelta(days=8)


def test_paging_two_empty_spans_then_bars_found_on_try_3():
    now = et(2026, 12, 8, 12)
    before = int(et(2026, 12, 7, 10).timestamp())
    f = Fetch(now, min_frm=date(2026, 11, 16))
    out, f = run(now, fetch=f, before=before)
    assert [c["frm"] for c in f.calls[:3]] == [date(2026, 11, 30), date(2026, 11, 23), date(2026, 11, 16)]
    assert out["has_more"] is True and out["bars"]["t"]


def test_NEGATIVE_paging_three_empty_spans_has_more_false():
    now = et(2026, 12, 8, 12)
    out, f = run(now, fetch=Fetch(now, empty=True), before=int(et(2026, 12, 7, 10).timestamp()))
    assert out["state"] == "ok" and out["has_more"] is False and out["bars"]["t"] == []
    assert len(f.calls) == T.PAGE_TRIES


def test_NEGATIVE_paging_a_failed_read_is_error():
    now = et(2026, 12, 8, 12)
    out, _ = run(now, fetch=Fetch(now, fail=True), before=int(et(2026, 12, 7, 10).timestamp()))
    assert out["state"] == "error"


@pytest.mark.parametrize("raw", [0, -5, "x", "0", "-5", "1.5", "", None, Query(None), True])
def test_NEGATIVE_junk_before_is_the_live_window(raw):
    now = et(2026, 12, 8, 12)
    assert T.before_of(raw) is None
    out, f = run(now, before=raw)
    assert f.calls[0]["frm"] == T.live_from("5m", now.date()) and out["refresh_sec"] == 60


# ── cache / gate ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_cache_two_calls_inside_ttl_one_read_after_two():
    now, clk = et(2026, 12, 8, 12), Clock()
    f = Fetch(now)
    a = T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    b = T.body("mu", "5m", None, now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    assert a == b and len(f.calls) == 1
    clk.t += T.LIVE_TTL_SEC + 1
    T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    assert len(f.calls) == 2


def test_history_ttl_is_separate():
    now, clk = et(2026, 12, 8, 12), Clock()
    f = Fetch(now)
    before = int(et(2026, 12, 7, 10).timestamp())
    T.body("MU", "5m", str(before), now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    assert len(f.calls) == 2
    clk.t += T.LIVE_TTL_SEC + 1
    T.body("MU", "5m", str(before), now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    assert len(f.calls) == 3
    clk.t += T.HIST_TTL_SEC
    T.body("MU", "5m", str(before), now, fetch_fn=f, splits_fn=none_splits, clock=clk)
    assert len(f.calls) == 4


def test_over_cache_max_the_nearest_expiry_goes(monkeypatch):
    monkeypatch.setattr(T, "CACHE_MAX", 2)
    now, clk = et(2026, 12, 8, 12), Clock()
    for sym in ("AAA", "BBB"):
        T.body(sym, "5m", None, now, fetch_fn=Fetch(now), splits_fn=none_splits, clock=clk)
        clk.t += 1
    T.body("CCC", "5m", None, now, fetch_fn=Fetch(now), splits_fn=none_splits, clock=clk)
    assert set(T._CACHE) == {("BBB", "5m", None), ("CCC", "5m", None)}


def _blocking_fetch(now):
    entered, go = threading.Event(), threading.Event()

    def hook(_f):
        entered.set()
        go.wait(5)
    return Fetch(now, hook=hook), entered, go


def test_two_threads_on_one_key_one_read():
    now = et(2026, 12, 8, 12)
    f, entered, go = _blocking_fetch(now)
    res = {}
    a = threading.Thread(target=lambda: res.__setitem__("a", T.body("MU", "5m", None, now, fetch_fn=f,
                                                                       splits_fn=none_splits)))
    b = threading.Thread(target=lambda: res.__setitem__("b", T.body("MU", "5m", None, now, fetch_fn=f,
                                                                       splits_fn=none_splits)))
    a.start()
    assert entered.wait(5)
    b.start()
    _time.sleep(0.2)
    go.set()
    a.join(5)
    b.join(5)
    assert len(f.calls) == 1 and res["a"] == res["b"] and _strict(res["a"])["state"] == "ok"


def test_NEGATIVE_a_waiter_past_the_wait_answers_busy_and_is_not_held():
    now = et(2026, 12, 8, 12)
    f, entered, go = _blocking_fetch(now)
    a = threading.Thread(target=lambda: T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits))
    a.start()
    assert entered.wait(5)
    j = _strict(T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits, wait_sec=0.05))
    go.set()
    a.join(5)
    assert j["state"] == "busy" and j["retry_sec"] == C.RUNCHART_BUSY_RETRY_SEC
    assert j["text"] == C.RUNCHART_BUSY_TEXT.format(sym="MU", sec=C.RUNCHART_BUSY_RETRY_SEC)
    assert C.RUNCHART_WAIT_SEC == 4


def test_NEGATIVE_the_lock_is_never_held_during_a_read():
    now = et(2026, 12, 8, 12)
    seen = {}

    def hook(_f):
        seen.setdefault("locked", T._LOCK.locked())
        if "nested" not in seen:
            seen["nested"] = None
            seen["nested"] = T.body("MU", "15m", None, now, fetch_fn=f, splits_fn=none_splits)
    f = Fetch(now, hook=hook)
    j = _strict(T.body("MU", "5m", None, now, fetch_fn=f, splits_fn=none_splits))
    assert j["state"] == "ok" and seen["locked"] is False
    assert _strict(seen["nested"])["state"] == "ok"


# ── refresh_sec [C7] ─────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now, want", [
    (et(2026, 12, 8, 12), 60),
    (et(2026, 12, 8, 21), 60),
    (et(2026, 12, 4, 19, 59), 60),
    (et(2026, 12, 4, 20, 0), 172800),
    (et(2026, 12, 5, 12), 115200),
    (et(2026, 12, 6, 19, 59, 0), 60),
    (et(2026, 12, 6, 20, 0), 60),
    (et(2026, 11, 26, 10, 0), 36000),                               # Thanksgiving; Friday trades
])
def test_refresh_sec(now, want):
    assert T.refresh_sec(now, None) == want


def test_NEGATIVE_refresh_never_zero_on_a_live_read_and_zero_on_a_page():
    t = et(2026, 12, 3, 0, 0)
    while t < et(2026, 12, 8, 0, 0):
        assert T.refresh_sec(t, None) >= GC.GG1M_CADENCE_SEC
        t += timedelta(minutes=37)
    assert T.refresh_sec(et(2026, 12, 8, 12), 123) == 0


def test_NEGATIVE_a_raising_session_clock_is_the_cadence(monkeypatch):
    import overnight.session as OS

    def boom(*a, **k):
        raise RuntimeError("clock down")
    monkeypatch.setattr(OS, "session_for", boom)
    assert T.refresh_sec(et(2026, 12, 5, 12), None) == GC.GG1M_CADENCE_SEC


# ── tick_until [C3] ──────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("last, want", [
    ((2026, 12, 8, 9, 25), (2026, 12, 8, 9, 30)),
    ((2026, 12, 8, 15, 55), (2026, 12, 8, 16, 0)),
    ((2026, 11, 27, 12, 55), (2026, 11, 27, 13, 0)),                # half day
    ((2026, 12, 8, 19, 55), (2026, 12, 8, 20, 0)),
    ((2026, 12, 8, 21, 0), (2026, 12, 9, 4, 0)),
    ((2026, 12, 9, 2, 0), (2026, 12, 9, 4, 0)),
])
def test_tick_until(last, want):
    assert T.tick_until({"x": [xs(*last)]}, "5m") == xs(*want)


def test_NEGATIVE_tick_until_none_on_1d_no_bars_and_a_page():
    assert T.tick_until({"x": [xs(2026, 12, 8, 0)]}, "1D") is None
    assert T.tick_until({"x": []}, "5m") is None and T.tick_until({}, "5m") is None
    now = et(2026, 12, 8, 12)
    out, _ = run(now, before=int(et(2026, 12, 7, 10).timestamp()))
    assert out["tick_until"] is None
    live, _ = run(now)
    assert live["tick_until"] == xs(2026, 12, 8, 16)


def test_NEGATIVE_a_raising_closes_is_the_regular_close(monkeypatch):
    from chart_maps.gajjala import alerts as AL

    def boom(*a, **k):
        raise RuntimeError("closes down")
    monkeypatch.setattr(AL, "_closes", boom)
    assert T.tick_until({"x": [xs(2026, 11, 27, 12, 55)]}, "5m") == xs(2026, 11, 27, 16, 0)
    assert T.session_code(et(2026, 11, 27, 13, 0), 300) is None


# ── forming / the 1D note ────────────────────────────────────────────────────────────────────────────────────────────
def test_forming_intraday_and_daily():
    st = [et(2026, 12, 8, 11, 55)]
    b = T.columns(frame_of(st), "5m")["bars"]
    assert T.forming(b, "5m", et(2026, 12, 8, 12, 0, 20)) is True
    assert T.forming(b, "5m", et(2026, 12, 8, 12, 0, GC.BAR_SETTLE_SEC)) is False
    assert T.forming({"t": [], "x": []}, "5m", et(2026, 12, 8, 12)) is False


def test_daily_today_note_sunday_night_and_none_on_a_tuesday():
    out, _ = run(et(2026, 12, 6, 20, 5), "1D")
    assert {"kind": "daily_today", "text": T.DAILY_TODAY_TEXT.format(day="2026-12-07", last="2026-12-04")} in out["notes"]
    out2, _ = run(et(2026, 12, 8, 12), "1D")
    assert not any(n["kind"] == "daily_today" for n in out2["notes"])


# ── reader ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_reader_ok(monkeypatch):
    import ollama_chat.api as OA
    from fastapi import Depends
    from auth import maybe_current_user
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == "owner@example.com")
    assert T.reader_ok("owner@example.com") is True
    assert T.reader_ok("doug@example.com") is False
    for nobody in ("", "   ", None, Depends(maybe_current_user), 5):
        assert T.reader_ok(nobody) is False
    monkeypatch.setattr(T, "READERS", T.READERS_SIGNED_IN)
    assert T.reader_ok("doug@example.com") is True
    assert T.reader_ok(None) is False and T.reader_ok(Depends(maybe_current_user)) is False
    monkeypatch.setattr(T, "READERS", "junk")
    assert T.reader_ok("doug@example.com") is False and T.reader_ok("owner@example.com") is True


def test_NEGATIVE_reader_ok_with_the_real_admin_check_never_raises_on_a_depends_object():
    from fastapi import Depends
    from auth import maybe_current_user
    assert T.reader_ok(Depends(maybe_current_user)) is False


# ── source guards ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_source_guards():
    for bad in ("load_intraday(", "_mongo_put_day", "price_cache", "pymongo", "requests.get", "live_hub", "push",
                "notify", "bounc", "tv_datafeed", "/tv/udf", "intraday_cache", "_get_mongo_coll"):
        assert bad not in SRC, bad
    from ollama_chat.api import PRIMARY_ADMIN_EMAIL
    assert PRIMARY_ADMIN_EMAIL not in SRC and "@gmail" not in SRC
    head = SRC.split("\n# ── constants")[0]
    imports = [l for l in head.splitlines() if l.startswith(("import ", "from "))]
    assert not any("pandas" in l or "daytrading" in l or "runchart" in l or "drop10" in l for l in imports)
