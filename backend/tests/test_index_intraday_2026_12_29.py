"""SPY / QQQ in the header, the completed 5-minute bar (`supply_demand/index_intraday.py`, header-verdict spec rev 2, 2026-12-29).

What must hold: the VWAP is the regular session's own and the averages are the 5-minute chart's; a forming, missing or
unreadable minute never becomes a number; the prior day seeds an average only when it is whole, half days included; the
provider is asked at most twice per symbol per bar whatever the tabs do, and never while the market is closed; nothing is
written. Invented prices on an invented December 2037 (the weekdays of 2026), as in test_index_header_2026_12_28.py.
"""
from __future__ import annotations

import ast
import asyncio
import heapq
import json
import math
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from chart_maps import earnings_alerts as EA
from chart_maps import tvc_bars as TB
from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as WC
from daytrading import data as D
from supply_demand import bounce_room as BR
from supply_demand import index_header as IH
from supply_demand import index_intraday as II
from tests.test_index_header_2026_12_28 import MAIN_SRC, TREE, Refused, _gate, _refuse, et, invented_year, ms

ET = IH.ET
UTC = "UTC"
ROW_KEYS = {"ok", "reason", "bar_ms", "vwap", "closes", "curves", "bars", "ema_reason"}
TOP_KEYS = {"server_ms", "frame", "bar_sec", "settle_sec", "stale_print_sec", "retry_sec", "session", "reason", "next_ms", "rows"}
MON21, TUE22, WED23, THU24, MON28 = (date(2037, 12, d) for d in (21, 22, 23, 24, 28))
SETTLED = 30
REAL_FETCH = D._fetch_massive_minute
DAY_START = 960                             # the day's first minute (04:00) in the price formula; the prior day starts at 0


# ── invented minutes ─────────────────────────────────────────────────────────────────────────────────────────────
def price(i):
    return round(500 + 0.004 * i + ((7 * i) % 11) * 0.03 - ((5 * i) % 13) * 0.02, 2)


def naive(t):
    return pd.Timestamp(t).tz_convert(UTC).tz_localize(None)


def minutes(day, start, *, end=dtime(20), skip=()):
    """1-minute bars from 04:00 ET, in the provider loader's own shape, tagged by its own `_classify_session`."""
    t, stop, close, rows = datetime.combine(day, dtime(4), ET), datetime.combine(day, end, ET), AL._closes(day)[0], []
    i = start
    while t < stop:
        c = price(i)
        v = 1000 + ((37 * i) % 101) * 10 if dtime(9, 30) <= t.time() < close else 90000
        if t.strftime("%H:%M") not in skip:
            rows.append((naive(t), c - 0.01, c + 0.05, c - 0.07, c, float(v)))
        t, i = t + timedelta(minutes=1), i + 1
    df = pd.DataFrame(rows, columns=["ts_utc", "open", "high", "low", "close", "volume"]).set_index("ts_utc")
    df["session"] = [D._classify_session(x) for x in df.index]
    return df


@pytest.fixture(scope="module")
def days():
    with invented_year():
        half = minutes(THU24, 0, end=dtime(13))
        return {"mon": minutes(MON21, 0), "tue": minutes(TUE22, DAY_START), "wed": minutes(WED23, 0),
                "half": half, "thu": minutes(THU24, DAY_START, end=dtime(17)), "mon28": minutes(MON28, DAY_START)}


def without(df, *hhmm):
    return df[~df.index.tz_localize(UTC).tz_convert(ET).strftime("%H:%M").isin(hhmm)]


def mirrored(df):
    return df.assign(open=1000 - df["open"], high=1000 - df["low"], low=1000 - df["high"], close=1000 - df["close"])


# ── the provider and the store, counted ──────────────────────────────────────────────────────────────────────────
class World:
    """Both sources of minutes and the clock. `live[(sym, day)]` = a frame or f(now) -> frame / None / "down"."""

    def __init__(self):
        self.now, self.live, self.store, self.calls, self.looks = None, {}, {}, [], []

    def _of(self, table, sym, day):
        got = table.get((sym, day), table.get(day))
        return got(self.now) if callable(got) else got

    def fetch(self, sym, a, b, cb=None, **kw):
        assert a == b and cb is not None and cb is not D._CB and not kw
        self.calls.append((sym, a, self.now))
        D.clear_fetch_failed()
        df = self._of(self.live, sym, a)
        if isinstance(df, str):
            return D._provider_failed()
        if df is None:
            return None
        df = df[df.index < naive(self.now)].copy()
        if len(df) and a == self.now.date():        # the minute still printing: a price that must never be seen
            df.iloc[-1, df.columns.get_loc("close")] = 999.0
        return df

    def stored(self, sym, day):
        self.looks.append((sym, day))
        return self._of(self.store, sym, day)

    def read(self, now, **kw):
        self.now = now
        return II.read(now, clock=now.timestamp, **kw)

    def count(self, sym=None, day=None):
        return sum(1 for s, d, _t in self.calls if sym in (None, s) and day in (None, d))


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    monkeypatch.setattr("pymongo.MongoClient", _refuse)
    for name in ("_http_get", "_mongo_put_day", "load_intraday"):
        monkeypatch.setattr(D, name, _refuse)
    w = World()
    monkeypatch.setattr(D, "_fetch_massive_minute", w.fetch)
    monkeypatch.setattr(D, "_mongo_get_day", w.stored)
    II.reset()
    with invented_year():
        yield w
    II.reset()


@pytest.fixture
def tuesday(world, days):
    world.live[TUE22], world.store[MON21] = days["tue"], days["mon"]
    return world


def at(hh, mm, ss=0, day=TUE22):
    return datetime.combine(day, dtime(hh, mm, ss), ET)


def due(hh, mm, day=TUE22):
    return at(hh, mm, SETTLED, day)


def stamp(ms_):
    return datetime.fromtimestamp(ms_ / 1000, ET).strftime("%H:%M:%S")


def ema(row, k="last"):
    return {c["tone"]: c[k] for c in row["curves"]}


def bad(row, reason):
    assert set(row) == ROW_KEYS and row["ok"] is False and row["reason"] == reason
    assert (row["bar_ms"], row["vwap"], row["closes"], row["curves"], row["bars"]) == (None, None, [], [], 0)


# ── 1. known answers ─────────────────────────────────────────────────────────────────────────────────────────────
def plain_loop(prior, today, bar, close_at):
    """The independent answer: buckets, averages and the volume-weighted price written out by hand."""
    closes = []
    for df, last in ((prior, None), (today, bar)):
        buckets = {}
        for ts, c in zip(df.index, df["close"]):
            t = ts.tz_localize(UTC).tz_convert(ET).to_pydatetime()
            label = t.replace(minute=t.minute // 5 * 5) + timedelta(minutes=5)
            if last is None or label <= last:
                buckets[label] = c
        closes += [buckets[k] for k in sorted(buckets)]
    averages = {}
    for n in (9, 21, 50):
        before, e = None, closes[0]
        for c in closes[1:]:
            before, e = e, e + 2 / (n + 1) * (c - e)
        averages[n] = (before, e)
    pv = vol = 0.0
    for ts, h, lo, c, v in zip(today.index, today["high"], today["low"], today["close"], today["volume"]):
        t = ts.tz_localize(UTC).tz_convert(ET).to_pydatetime()
        if t.time() >= dtime(9, 30) and t < min(bar, close_at):
            pv, vol = pv + (h + lo + c) / 3 * v, vol + v
    return closes[-2:], pv / vol, averages, len(closes)


TABLE = [
    ("mon", "tue", TUE22, (9, 35), [505.05, 505.15], 505.231601, (505.095983, 504.997201, 504.715176), (505.082478, 504.981921, 504.697428), 259),
    ("mon", "tue", TUE22, (10, 35), [505.33, 505.43], 505.319216, (505.357497, 505.247910, 504.959868), (505.339372, 505.229701, 504.940679), 271),
    ("mon", "tue", TUE22, (16, 0), [506.57, 506.67], 505.962478, (506.644156, 506.542201, 506.257460), (506.637694, 506.529421, 506.240621), 336),
    ("wed", "thu", THU24, (13, 0), [506.06, 506.16], 505.598310, (505.957770, 505.831486, 505.540448), (505.907212, 505.798635, 505.515161), 300),
    ("half", "mon28", MON28, (9, 35), [505.05, 505.15], 505.231601, (505.095982, 504.994360, 504.600253), (505.082478, 504.978796, 504.577814), 175),
    ("half", "mon28", MON28, (10, 35), [505.33, 505.43], 505.319216, (505.357497, 505.247005, 504.888760), (505.339371, 505.228705, 504.866669), 187),
]


@pytest.mark.parametrize("prior,today,day,hhmm,closes,vwap,now_ema,before,bars", TABLE)
def test_known_answers_against_a_plain_loop(world, days, prior, today, day, hhmm, closes, vwap, now_ema, before, bars):
    prev = {TUE22: MON21, THU24: WED23, MON28: THU24}[day]
    world.live[day], world.store[prev] = days[today], days[prior]
    out = world.read(due(*hhmm, day))
    row, bar = out["rows"]["SPY"], at(*hhmm, day=day)
    assert out["rows"]["QQQ"] == row and row["ok"] is True and (row["reason"], row["ema_reason"]) == (None, None)
    assert row["bar_ms"] == int(bar.timestamp() * 1000) and row["closes"] == closes and row["bars"] == bars
    assert row["vwap"] == pytest.approx(vwap, abs=1e-6)
    assert tuple(ema(row).values()) == pytest.approx(now_ema, abs=1e-6) and list(ema(row)) == ["ema9", "ema21", "ema50"]
    loop_closes, loop_vwap, loop_ema, loop_bars = plain_loop(days[prior], days[today], bar, datetime.combine(day, AL._closes(day)[0], ET))
    assert (loop_closes, loop_bars) == (closes, bars) and row["vwap"] == pytest.approx(loop_vwap, abs=1e-6)
    for i, n in enumerate((9, 21, 50)):
        assert loop_ema[n] == pytest.approx((before[i], now_ema[i]), abs=1e-6)
        assert ema(row, "values")[f"ema{n}"] == [round(x, 2) for x in loop_ema[n]]
    assert world.count(day=prev) == 0 and world.count() == 2


def test_the_mirror(world, days):
    world.live[TUE22], world.store[MON21] = mirrored(days["tue"]), mirrored(days["mon"])
    row = world.read(due(10, 35))["rows"]["SPY"]
    assert row["closes"][-1] == 494.57 and row["vwap"] == pytest.approx(494.680784, abs=1e-6)
    assert [ema(row)[f"ema{n}"] for n in (9, 21, 50)] == pytest.approx([1000 - x for x in TABLE[1][6]], abs=2e-6)


def test_the_averages_are_the_5_minute_charts_own(tuesday, days):
    row = tuesday.read(due(10, 35))["rows"]["SPY"]
    fr = GB.build_frames("SPY", TUE22, due(10, 35), days["mon"], days["tue"], rules=(("5m", "5min"),))
    drawn = {c["tone"]: c["values"][-1] for c in GB.tile_payload(fr, "5m")["curves"]}
    assert drawn == {t: ema(row)[t] for t in ("ema9", "ema21")}


# ── 2. what may never move a number ──────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_volume_and_prices_outside_the_regular_session_move_no_vwap(tuesday, days):
    want = tuesday.read(due(10, 35))["rows"]["SPY"]
    assert abs(want["vwap"] - 504.524189) > 0.5                   # from 04:00: the wrong line
    loud = days["tue"].copy()
    loud.loc[loud["session"] == "premarket", "volume"] *= 100
    II.reset()
    tuesday.live[TUE22] = loud
    assert tuesday.read(due(10, 35))["rows"]["SPY"] == want
    night = loud.iloc[:30].copy()
    night.index = night.index - pd.Timedelta(hours=2)             # 02:00 ET
    night["session"] = [D._classify_session(x) for x in night.index]
    night[["open", "high", "low", "close"]] = 900.0
    assert set(night["session"]) == {"closed"}
    II.reset()
    tuesday.live[TUE22] = pd.concat([night, days["tue"]])
    tuesday.store[MON21] = pd.concat([night.set_axis(night.index - pd.Timedelta(days=1)), days["mon"]])
    assert tuesday.read(due(10, 35))["rows"]["SPY"] == want


def test_NEGATIVE_after_hours_bars_move_nothing(tuesday, days):
    want = tuesday.read(due(16, 0))["rows"]["SPY"]
    II.reset()
    assert tuesday.read(at(16, 5, 29))["rows"]["SPY"] == want
    II.reset()
    tuesday.store[TUE22] = days["tue"]                            # the whole stored day, to 20:00
    assert tuesday.read(at(20, 0))["rows"]["SPY"] == want


def test_NEGATIVE_an_early_close_stops_at_13_00(world, days):
    world.live[THU24], world.store[WED23] = days["thu"], days["wed"]
    row = world.read(at(13, 5, 29, THU24))["rows"]["SPY"]
    assert stamp(row["bar_ms"]) == "13:00:00" and row["vwap"] == pytest.approx(505.598310, abs=1e-6)
    assert abs(row["vwap"] - 506.108578) > 0.4                    # run on past the early close: the wrong line


def test_NEGATIVE_a_forming_minute_is_never_in_it(tuesday):
    row = tuesday.read(at(10, 35, 29))["rows"]["SPY"]
    assert stamp(row["bar_ms"]) == "10:30:00"
    row = tuesday.read(due(10, 35))["rows"]["SPY"]
    assert stamp(row["bar_ms"]) == "10:35:00" and row["closes"][-1] == 505.43
    assert max(row["closes"] + [row["vwap"], *ema(row).values()]) < 510


def test_NEGATIVE_shuffled_and_repeated_minutes_change_nothing(tuesday, days):
    want = tuesday.read(due(16, 0))["rows"]["SPY"]
    II.reset()
    tuesday.store[TUE22] = pd.concat([days["tue"], days["tue"].iloc[300:320]]).sample(frac=1.0, random_state=3)
    tuesday.store[MON21] = days["mon"].sample(frac=1.0, random_state=4)
    assert tuesday.read(at(20, 0))["rows"]["SPY"] == want


def test_NEGATIVE_a_gap_freezes_the_bar(tuesday, days):
    tuesday.live[TUE22] = without(days["tue"], "10:02")
    for now in (due(10, 5), due(10, 35), due(16, 0)):
        row = tuesday.read(now)["rows"]["SPY"]
        assert stamp(row["bar_ms"]) == "10:00:00" and row["ok"] is True
    II.reset()
    tuesday.live[TUE22] = without(days["tue"], "09:30")
    bad(tuesday.read(due(10, 35))["rows"]["SPY"], II.UNREAD)


@pytest.mark.filterwarnings("ignore:invalid value:RuntimeWarning")
@pytest.mark.parametrize("volume", [float("nan"), -1.0, float("inf")])
def test_NEGATIVE_one_bad_volume_gives_no_vwap(tuesday, days, volume):
    df = days["tue"].copy()
    df.loc[naive(at(9, 50)), "volume"] = volume
    tuesday.live[TUE22] = df
    assert tuesday.read(due(9, 50))["rows"]["SPY"]["ok"] is True  # the bar before it is still good
    bad(tuesday.read(due(9, 55))["rows"]["SPY"], II.NO_VOLUME)


def test_NEGATIVE_zero_or_missing_volume_gives_no_vwap(tuesday, days):
    tuesday.live[TUE22] = days["tue"].assign(volume=0.0)
    bad(tuesday.read(due(10, 35))["rows"]["SPY"], II.NO_VOLUME)
    II.reset()
    tuesday.live[TUE22], tuesday.store[MON21] = days["tue"].drop(columns="volume"), days["mon"].drop(columns="volume")
    bad(tuesday.read(due(10, 35))["rows"]["SPY"], II.NO_VOLUME)


# ── 3. the prior day ─────────────────────────────────────────────────────────────────────────────────────────────
def test_whole_is_counted_by_timestamp_to_that_days_own_close(world, days):
    half, full = days["half"], days["mon"]
    assert II._is_whole(half, THU24) and II._is_whole(full, MON21)
    assert not II._is_whole(without(half, "12:30"), THU24)
    first_210 = full[full.index < naive(at(13, 0, day=MON21))]
    assert II.whole_minutes(first_210, at(9, 30, day=MON21), at(16, 0, day=MON21)) == 210 and not II._is_whole(first_210, MON21)
    long_tail = minutes(THU24, 0, end=dtime(17))
    assert (long_tail["session"] == "rth").sum() == 390           # the tag knows no early close
    assert II.whole_minutes(long_tail, at(9, 30, day=THU24), at(13, 0, day=THU24)) == 210 and II._is_whole(long_tail, THU24)
    assert II.whole_minutes(None, at(9, 30), at(16, 0)) == II.whole_minutes(full.iloc[:0], at(9, 30), at(16, 0)) == 0


def test_NEGATIVE_a_stub_is_fetched_once_and_kept_in_memory_only(tuesday, days):
    tuesday.store[MON21] = days["mon"].iloc[:31]
    tuesday.live[MON21] = days["mon"]
    row = tuesday.read(due(9, 35))["rows"]["SPY"]
    assert ema(row)["ema50"] == pytest.approx(504.715176, abs=1e-6)
    tuesday.read(due(9, 40))
    tuesday.read(due(9, 45))
    assert [tuesday.count(s, MON21) for s in II.INDEXES] == [1, 1] and tuesday.count("SPY", TUE22) == 3


def test_NEGATIVE_a_prior_day_that_cannot_be_read_blanks_the_averages_and_is_tried_at_the_next_bar(tuesday, days):
    tuesday.store.clear()
    tuesday.live[MON21] = "down"
    row = tuesday.read(due(9, 35))["rows"]["SPY"]
    assert row["ok"] is True and row["vwap"] == pytest.approx(505.231601, abs=1e-6)
    assert (row["curves"], row["ema_reason"]) == ([], II.NO_PRIOR)    # never 504.744588, the 50 without the day before
    for k in range(5):
        tuesday.read(at(9, 36 + k // 2, 30 * (k % 2)))
    assert tuesday.count("SPY", MON21) == 1
    tuesday.live[MON21] = days["mon"]
    row = tuesday.read(due(9, 40))["rows"]["SPY"]
    assert tuesday.count("SPY", MON21) == 2 and len(row["curves"]) == 3 and row["ema_reason"] is None


@pytest.mark.parametrize("answer", [None, "stub"])
def test_NEGATIVE_a_prior_day_the_provider_answered_short_is_not_asked_for_again(tuesday, days, answer):
    tuesday.store.clear()
    tuesday.live[MON21] = without(days["mon"], "12:30") if answer else None
    for m in (35, 40, 45):
        row = tuesday.read(due(9, m))["rows"]["SPY"]
        assert row["ok"] is True and (row["curves"], row["ema_reason"]) == ([], II.NO_PRIOR)
    assert tuesday.count("SPY", MON21) == 1


@pytest.mark.parametrize("n,tones,reason", [(49, ["ema9", "ema21"], "EMA 50 needs 50 five-minute bars (49 here)"),
                                            (50, ["ema9", "ema21", "ema50"], None)])
def test_NEGATIVE_49_bars_have_no_50(world, days, n, tones, reason):
    fr, bar = GB.build_frames("SPY", TUE22, due(9, 35), None, days["tue"], rules=(("5m", "5min"),)), at(9, 35)
    df = fr.frame("5m").df
    hand = NS(raw=fr.raw, frame=lambda tf: NS(df=df[df.index <= naive(bar)].iloc[-n:]))
    row = II.row_of(hand, True, at(9, 30), at(16, 0), bar)
    assert row["ok"] is True and row["bars"] == n and list(ema(row)) == tones and row["ema_reason"] == reason


# ── 4. what is asked of the provider ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def quick(monkeypatch):
    """Whole days are played on the real loader, cap and memo; only the arithmetic of a row is left out."""
    def frames_for(symbols, day, now, *, load_day, rules, per_name):
        out = {}
        for s in symbols:
            before, raw = load_day(s, day - timedelta(days=1)), load_day(s, day, force=True)
            per_name[s] = {"prev": before is not None}
            if raw is not None:
                out[s] = raw
        return out

    def row_of(raw, prev_ok, open_at, close_at, due_at):
        n = II.whole_minutes(raw, open_at, due_at) // 5
        return {**II._no_row(None), "ok": True, "bar_ms": IH._ms(open_at + n * timedelta(minutes=5))} if n else II._no_row(II.UNREAD)
    monkeypatch.setattr(GB, "frames_for", frames_for)
    monkeypatch.setattr(II, "row_of", row_of)


def play(world, tabs, start=at(9, 30, 20), end=at(23, 59, 59)):
    """Tabs that follow `next_ms`, or wait 5 minutes when it is past or further off (the page's own rule)."""
    ttl = 300.0
    queue = [(start + timedelta(seconds=7 * k), k) for k in range(tabs)]
    heapq.heapify(queue)
    log = []
    while queue:
        t, k = heapq.heappop(queue)
        if t > end:
            continue
        out = world.read(t)
        log.append((t, out))
        wait = (out["next_ms"] - out["server_ms"]) / 1000 if out["next_ms"] else ttl
        heapq.heappush(queue, (t + timedelta(seconds=wait if 0 < wait < ttl else ttl), k))
    return log


def per_bar(world, sym, day):
    """{the bar due at the call: reads}."""
    out = {}
    for s, d, t in world.calls:
        if (s, d) == (sym, day):
            k = II.target(t, at(9, 30), at(16, 0))
            out[k] = out.get(k, 0) + 1
    return out


@pytest.mark.parametrize("tabs", [1, 3, 6])
def test_a_clean_day_is_one_read_per_symbol_per_bar(tuesday, quick, tabs):
    log = play(tuesday, tabs)
    assert [tuesday.count(s, TUE22) for s in II.INDEXES] == [78, 78] and tuesday.count(day=MON21) == 0
    assert set(per_bar(tuesday, "SPY", TUE22).values()) == {1}
    assert stamp(log[-1][1]["rows"]["SPY"]["bar_ms"]) == "16:00:00" and max(t for *_x, t in tuesday.calls) < at(16, 1)


@pytest.mark.parametrize("tabs", [1, 3, 6])
def test_NEGATIVE_a_minute_that_never_comes_stays_inside_the_cap(tuesday, days, quick, tabs):
    tuesday.live[TUE22] = without(days["tue"], "10:02")
    play(tuesday, tabs)
    for s in II.INDEXES:
        assert max(per_bar(tuesday, s, TUE22).values()) == 2 == EA.FETCH_RETRIES + 1 and tuesday.count(s, TUE22) == 150
        assert sum(1 for x, _d, t in tuesday.calls if x == s and t >= at(16, 1)) <= 1
    assert not [t for *_x, t in tuesday.calls if t >= at(16, 5, 30)]


def test_NEGATIVE_one_symbols_gap_never_reads_the_other_again(tuesday, days, quick):
    tuesday.live[("SPY", TUE22)] = without(days["tue"], "10:02")
    play(tuesday, 3)
    assert (tuesday.count("SPY", TUE22), tuesday.count("QQQ", TUE22)) == (150, 78)


def test_NEGATIVE_a_provider_down_all_day_stays_inside_the_cap(world, quick):
    world.live[TUE22] = world.live[MON21] = "down"
    log = play(world, 3)
    for s in II.INDEXES:
        assert set(per_bar(world, s, TUE22).values()) == {2} and set(per_bar(world, s, MON21).values()) == {1}
    assert world.count() == 468 and not any(r["ok"] for _t, out in log for r in out["rows"].values())


@pytest.mark.parametrize("now", [at(3, 0), at(9, 35, 29), at(20, 0), et(2037, 12, 19, 11), et(2037, 12, 25, 11), at(13, 5, 30, THU24)])
def test_NEGATIVE_no_provider_read_outside_the_bars_time(world, days, now):
    world.live.update({TUE22: days["tue"], THU24: days["thu"]})
    out = world.read(now)
    world.read(now + timedelta(seconds=0 if now == at(9, 35, 29) else 56))
    assert world.calls == [] and out["session"] is not None
    for row in out["rows"].values():
        bad(row, II.FIRST_BAR if now < at(9, 35, 30) and now.date() == TUE22 else II.CLOSED)


def test_NEGATIVE_no_loader_call_before_the_first_bar(world):
    out = world.read(at(9, 35, 29), load_day=_refuse)
    bad(out["rows"]["SPY"], II.FIRST_BAR)
    assert (world.calls, world.looks) == ([], []) and stamp(out["next_ms"]) == "09:35:30"
    with pytest.raises(Refused):
        world.read(at(9, 35, 30), load_day=_refuse)


def test_the_store_is_looked_at_once_after_a_restart_in_the_evening(world, days):
    for k in range(5):
        bad(world.read(at(18, k))["rows"]["SPY"], II.CLOSED)
    assert world.looks.count(("SPY", TUE22)) == 1 and world.calls == []
    II.reset()
    world.store = {TUE22: days["tue"], MON21: days["mon"]}
    row = world.read(at(18, 0))["rows"]["SPY"]
    assert stamp(row["bar_ms"]) == "16:00:00" and row["vwap"] == pytest.approx(505.962478, abs=1e-6) and world.calls == []
    II.reset()
    world.store[TUE22] = without(days["tue"], "15:59")            # not whole: not trusted
    bad(world.read(at(18, 0))["rows"]["SPY"], II.CLOSED)


# ── 5. a late minute, and the lock ───────────────────────────────────────────────────────────────────────────────
def test_a_late_minute_is_asked_for_once_more(tuesday, days):
    late = without(days["tue"], "10:04")
    tuesday.live[TUE22] = lambda now: days["tue"] if now >= at(10, 6) else late
    first = tuesday.read(due(10, 5))
    assert stamp(first["rows"]["SPY"]["bar_ms"]) == "10:00:00" and stamp(first["next_ms"]) == "10:06:25"
    assert tuesday.read(at(10, 6, 24))["rows"] == first["rows"] and tuesday.count("SPY", TUE22) == 1
    second = tuesday.read(at(10, 6, 25))
    assert stamp(second["rows"]["SPY"]["bar_ms"]) == "10:05:00" and stamp(second["next_ms"]) == "10:10:30"
    assert tuesday.count("SPY", TUE22) == 2


def test_NEGATIVE_a_minute_that_stays_away_has_no_third_read(tuesday, days):
    tuesday.live[TUE22] = without(days["tue"], "10:04")
    tuesday.read(due(10, 5))
    assert stamp(tuesday.read(at(10, 6, 25))["next_ms"]) == "10:10:30"
    for now in (at(10, 7, 20), at(10, 9), at(10, 10, 29)):
        assert stamp(tuesday.read(now)["next_ms"]) == "10:10:30"
    assert tuesday.count("SPY", TUE22) == 2


@pytest.fixture
def wire(tuesday, monkeypatch):
    """The real `_fetch_massive_minute` and its real breaker on the test's clock; only the GET is invented. `up` = the
    provider answers. `gets` = [(symbol, day, when)], the requests that really went out."""
    w = NS(up=True, gets=[])

    def get(url, **_kw):
        sym, day = url.split("/ticker/")[1].split("/")[0], date.fromisoformat(url.rsplit("/", 1)[1])
        w.gets.append((sym, day, tuesday.now))
        if not w.up:
            raise OSError("down")
        df = tuesday.live[day]
        df = df[df.index < naive(tuesday.now)]
        bars = [{"t": int(t.timestamp() * 1000), "o": o, "h": h, "l": lo, "c": c, "v": v} for t, o, h, lo, c, v in
                zip(df.index.tz_localize(UTC), df["open"], df["high"], df["low"], df["close"], df["volume"])]
        return NS(status_code=200, json=lambda: {"results": bars})
    monkeypatch.setattr(D, "_fetch_massive_minute", REAL_FETCH)
    monkeypatch.setattr(D, "_http_get", get)
    monkeypatch.setattr(D, "stocks_key", lambda: "test")
    monkeypatch.setattr(D, "time", NS(time=lambda: tuesday.now.timestamp(), sleep=_refuse))
    w.at = lambda now: sorted(s for s, _d, t in w.gets if t == now)
    return w


def test_the_retry_asks_the_provider_after_failed_reads(tuesday, wire):
    def spy(now, up):
        wire.up = up
        return stamp(tuesday.read(now)["rows"]["SPY"]["bar_ms"])
    both = sorted(II.INDEXES)
    assert spy(due(10, 0), True) == "10:00:00"
    for now in (due(10, 5), at(10, 6, 25), due(10, 10)):
        assert spy(now, False) == "10:00:00" and wire.at(now) == both
    assert spy(at(10, 11, 25), True) == "10:10:00" and wire.at(at(10, 11, 25)) == both     # back before the retry: it reads


def test_the_retry_after_a_restart_with_the_provider_down(tuesday, wire, days):
    tuesday.store, tuesday.live[MON21], wire.up = {}, days["mon"], False
    bad(tuesday.read(due(10, 5))["rows"]["SPY"], II.UNREAD)                                # prior + today, both symbols: tripped
    wire.up = True
    row = tuesday.read(at(10, 6, 25))["rows"]["SPY"]
    assert (stamp(row["bar_ms"]), row["ema_reason"]) == ("10:05:00", II.NO_PRIOR) and wire.at(at(10, 6, 25)) == sorted(II.INDEXES)
    assert [c["tone"] for c in tuesday.read(due(10, 10))["rows"]["SPY"]["curves"]] == ["ema9", "ema21", "ema50"]


def test_NEGATIVE_failed_reads_never_make_a_third_request_for_one_bar(tuesday, wire):
    wire.up = False
    for now in (due(10, 5), at(10, 6, 25), at(10, 7, 20), at(10, 8, 15), at(10, 10, 29)):
        tuesday.read(now)
    assert sorted(s for s, _d, _t in wire.gets) == sorted(II.INDEXES * 2) and {t for *_x, t in wire.gets} == {due(10, 5), at(10, 6, 25)}


def test_the_retry_is_never_asked_for_later_than_the_next_bar(tuesday, days):
    tuesday.live[TUE22] = without(days["tue"], "10:04")
    assert stamp(tuesday.read(at(10, 10))["next_ms"]) == "10:10:30"


@pytest.mark.parametrize("gone", ["09:47", "09:30"])
def test_NEGATIVE_an_answer_that_ends_earlier_never_replaces_a_later_bar(tuesday, days, gone):
    held = tuesday.read(due(10, 5))["rows"]
    tuesday.live[TUE22] = without(days["tue"], gone)
    assert tuesday.read(due(10, 10))["rows"] == held


@pytest.mark.parametrize("winner_at,loser_at,again,reads", [
    (at(10, 10, 30), at(10, 10, 32), "10:11:27", 4),              # the bar's first read is in flight
    (at(10, 6, 25), at(10, 6, 27), "10:07:22", 4),                # its last one is: no read is left, but an answer is coming
])
def test_the_caller_that_loses_the_lock_gets_what_is_held(tuesday, days, monkeypatch, winner_at, loser_at, again, reads):
    monkeypatch.setattr(WC, "RUNCHART_WAIT_SEC", 0.05)
    tuesday.live[TUE22] = without(days["tue"], "10:04")
    held = tuesday.read(due(10, 5))["rows"]
    started, release = threading.Barrier(3), threading.Event()

    def slow(now):
        started.wait(20)                                          # both symbols are being read
        assert release.wait(20)
        return days["tue"]
    tuesday.live[TUE22] = slow
    with ThreadPoolExecutor(1) as pool:
        winner = pool.submit(tuesday.read, winner_at)
        try:
            started.wait(20)
            loser = II.read(loser_at, clock=loser_at.timestamp)
        finally:
            release.set()
        assert winner.result(20)["rows"]["SPY"]["bar_ms"] > held["SPY"]["bar_ms"]
    assert loser["rows"] == held and stamp(loser["next_ms"]) == again and tuesday.count() == reads


def test_fifty_calls_in_twenty_threads_are_one_read_per_symbol(tuesday):
    tuesday.now = due(10, 35)
    with ThreadPoolExecutor(20) as pool:
        outs = list(pool.map(lambda _i: II.read(due(10, 35), clock=due(10, 35).timestamp), range(50)))
    assert all(o == outs[0] for o in outs) and outs[0]["rows"]["SPY"]["ok"] is True
    assert [tuesday.count(s) for s in II.INDEXES] == [1, 1]
    tuesday.read(due(10, 40))
    assert [tuesday.count(s) for s in II.INDEXES] == [2, 2]


@pytest.mark.parametrize("fault", ["down", None])
def test_NEGATIVE_one_symbol_down_keeps_the_other_and_its_own_older_row(tuesday, days, fault):
    first = tuesday.read(due(10, 5))["rows"]
    tuesday.live[("SPY", TUE22)] = lambda now: fault
    rows = tuesday.read(due(10, 10))["rows"]
    assert rows["SPY"] == first["SPY"] and stamp(rows["QQQ"]["bar_ms"]) == "10:10:00"
    II.reset()
    rows = tuesday.read(due(10, 10))["rows"]
    bad(rows["SPY"], II.UNREAD)
    assert rows["QQQ"]["ok"] is True


def test_NEGATIVE_a_fault_in_the_fetch_or_in_one_row_is_not_a_500(tuesday, days):
    tuesday.live[("SPY", TUE22)] = lambda now: 1 / 0
    tuesday.live[("QQQ", TUE22)] = days["tue"].drop(columns="session")
    rows = tuesday.read(due(10, 5))["rows"]
    bad(rows["SPY"], II.UNREAD)
    assert rows["QQQ"]["ok"] is False


# ── 6. sessions, the calendar, the payload ───────────────────────────────────────────────────────────────────────
def test_a_weekend_and_a_holiday_serve_the_held_last_session(world, days):
    world.live[THU24], world.store[WED23] = days["thu"], days["wed"]
    held = world.read(due(13, 0, THU24))
    calls = world.count()
    for now in (et(2037, 12, 25, 11), et(2037, 12, 26, 11), et(2037, 12, 27, 23)):
        out = world.read(now)
        assert out["rows"] == held["rows"] and out["session"] == held["session"]
        assert out["session"]["date"] == "2037-12-24" and out["next_ms"] == ms(2037, 12, 28, 9, 35, 30)
    assert world.count() == calls
    fresh = world.read(et(2037, 12, 28, 8))
    assert fresh["session"]["date"] == "2037-12-28"
    bad(fresh["rows"]["SPY"], II.FIRST_BAR)


def test_next_ms(tuesday):
    assert tuesday.read(at(3, 0))["next_ms"] == ms(2037, 12, 22, 9, 35, 30)
    assert tuesday.read(due(9, 35))["next_ms"] == ms(2037, 12, 22, 9, 40, 30)
    assert tuesday.read(due(15, 55))["next_ms"] == ms(2037, 12, 22, 16, 0, 30)
    assert tuesday.read(due(16, 0))["next_ms"] == ms(2037, 12, 23, 9, 35, 30) == tuesday.read(at(20, 0))["next_ms"]


def test_the_payload_shape_and_its_limits_by_name(tuesday):
    out = tuesday.read(due(10, 35))
    assert set(out) == TOP_KEYS and out["frame"] == "5m" and out["reason"] is None
    assert (out["bar_sec"], out["settle_sec"], out["stale_print_sec"], out["retry_sec"]) == (
        AL.FRAME_MINUTES["5m"] * 60, GC.BAR_SETTLE_SEC, BR.STALE_PRINT_SEC, TB.LIVE_TTL_SEC) == (300, 30, 180, 55)
    assert out["server_ms"] == ms(2037, 12, 22, 10, 35, 30)
    assert out["session"] == {"date": "2037-12-22", "open_ms": ms(2037, 12, 22, 9, 30), "close_ms": ms(2037, 12, 22, 16),
                              "next_open_ms": ms(2037, 12, 23, 9, 30)}
    assert set(out["rows"]) == {"SPY", "QQQ"} and all(set(r) == ROW_KEYS for r in out["rows"].values())
    assert all(set(c) == {"tone", "values", "last"} and len(c["values"]) == II.TAIL for c in out["rows"]["SPY"]["curves"])
    assert json.loads(json.dumps(out, allow_nan=False)) == out


def test_NEGATIVE_the_calendar_does_not_know_the_day(world):
    out = world.read(et(2028, 1, 3, 11))                          # 2027-12-31 is known; it must not stand in for this day
    assert set(out) == TOP_KEYS and (out["session"], out["reason"], out["next_ms"]) == (None, II.NO_CALENDAR, None)
    assert (world.calls, world.looks) == ([], []) and not out["rows"]["SPY"]["ok"]
    json.dumps(out, allow_nan=False)
    out = world.read(et(2027, 12, 31, 18))                        # known, but not the session after it
    assert out["session"]["date"] == "2027-12-31" and (out["session"]["next_open_ms"], out["next_ms"]) == (None, None)


def test_NEGATIVE_a_calendar_fault_says_unknown(world, monkeypatch):
    monkeypatch.setattr(IH, "session_rows", lambda now: 1 / 0)
    out = world.read(due(10, 35))
    assert (out["session"], out["reason"], out["next_ms"]) == (None, II.NO_CALENDAR, None) and world.calls == []


# ── 7. the module and the route ──────────────────────────────────────────────────────────────────────────────────
def test_source_pins():
    src = Path(II.__file__).read_text()
    tree = ast.parse(src)
    froms = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    names = ({n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
             | {a.name for n in froms for a in n.names})
    assert not names & {"load_intraday", "_mongo_put_day", "update_one", "replace_one", "insert", "insert_one", "insert_many",
                        "bulk_write", "delete_one", "delete_many", "ema_reads", "requests", "httpx", "urlopen"}
    assert not [n.module for n in froms if (n.module or "").startswith("sepa")]
    assert [n.module for n in froms if "FETCH_RETRIES" in {a.name for a in n.names}] == ["chart_maps.earnings_alerts"]
    assert src.count("_fetch_massive_minute(") == 1
    top = {(n.module if isinstance(n, ast.ImportFrom) else n.names[0].name) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))}
    assert top == {"__future__", "logging", "math", "threading", "time", "datetime", "typing",
                   "supply_demand.index_header", "supply_demand.index_zones"}


def test_NEGATIVE_no_direction_word_is_served(tuesday):
    text = " ".join([II.NO_CALENDAR, II.FIRST_BAR, II.UNREAD, II.NO_VOLUME, II.CLOSED, II.NO_PRIOR, II.SHORT,
                     json.dumps(tuesday.read(due(10, 35)))]).lower()
    assert not [w for w in ("bullish", "bearish", "mixed", "buy", "sell", "signal", "support", "bounce") if w in text]


def test_the_route_runs_in_a_thread_right_after_its_sibling():
    funcs = [n for n in TREE.body if isinstance(n, ast.AsyncFunctionDef)]
    i = next(i for i, n in enumerate(funcs) if n.name == "market_index_intraday_get")
    src = ast.get_source_segment(MAIN_SRC, funcs[i])
    assert funcs[i - 1].name == "market_index_ema_get" and not funcs[i].args.args
    assert MAIN_SRC.count('@app.get("/market/index-intraday")') == 1
    assert "_scrub_nan(await asyncio.to_thread(index_intraday.read))" in src


@pytest.mark.parametrize("headers,status", [({}, 401), ({"X-User-Email": " "}, 401), ({"X-User-Email": "a@example.test"}, 200)])
def test_NEGATIVE_an_anonymous_request_gets_401(headers, status):
    ns, path = _gate(), "/market/index-intraday"

    async def ok(_req):
        return NS(status_code=200)
    assert path not in ns["_PUBLIC_API_PATHS"] | ns["_PUBLIC_API_PATHS_FINNHUB_V2"]
    assert not any(path.startswith(p) for p in ns["_PUBLIC_API_PREFIXES"])
    req = NS(method="GET", url=NS(path=path), headers=headers, cookies={})
    loop = asyncio.new_event_loop()                               # not asyncio.run: it would leave later tests without a loop
    try:
        assert loop.run_until_complete(ns["require_auth_middleware"](req, ok)).status_code == status
    finally:
        loop.close()


def test_the_clock_edges():
    o, c = at(9, 30), at(16, 0)
    assert II.target(at(9, 35, 29), o, c) is None and II.target(at(9, 35, 30), o, c) == at(9, 35)
    assert II.target(at(15, 59), o, c) == at(15, 55) and II.target(at(23, 0), o, c) == c
    assert [II.may_fetch(t, o, c) for t in (at(9, 35, 29), at(9, 35, 30), at(16, 5, 29), at(16, 5, 30))] == [False, True, True, False]
    assert math.isclose((II._step() + II._settle()).total_seconds(), 330)
