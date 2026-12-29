"""SPY / QQQ in the header off the live trade stream (`supply_demand/index_intraday.py`, header-live spec rev 2 §3 and §5.2,
2026-12-29).

What must hold: the VWAP is the regular session's own and says so only when nothing is missing from it; a drop, a lost trade
or a late start is a counted hole until one provider read closes it; at most one read per symbol per 5-minute slot, never
two, never outside the session's slots, never because of a page; the averages are the 5-minute chart's; nothing is written;
and every other reader of the socket sees exactly what it saw before. Invented prices on an invented December 2037 (the
weekdays of 2026), sockets blocked, the provider a counting stand-in.
"""
from __future__ import annotations

import ast
import asyncio
import contextlib
import json
import logging
import math
import socket
import sys
import time
from bisect import bisect_right
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd
import pytest

import live_feed
import live_hub
from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import constants as GC
from daytrading import data as D
from daytrading import session_vwap as SV
from supply_demand import bounce_room as BR
from supply_demand import index_header as IH
from supply_demand import index_intraday as II
from tests import test_quote_cache_persist_2026_11_09 as QC
from tests.test_index_header_2026_12_28 import MAIN_SRC, TREE, _gate, _refuse, et, invented_year, ms

ET = IH.ET
UTC = "UTC"
VWAP_KEYS = {"state", "value", "as_of_ms", "minutes", "unconfirmed", "since_ms", "next_read_ms", "read_failed", "silent_since_ms"}
M5_KEYS = {"ok", "reason", "id", "bar_ms", "due_ms", "vwap", "closes", "curves", "bars", "ema_reason"}
TOP_KEYS = {"server_ms", "boot", "frame", "bar_sec", "settle_sec", "stale_print_sec", "session", "reason", "rows"}
MON21, TUE22, WED23, THU24, MON28 = (date(2037, 12, d) for d in (21, 22, 23, 24, 28))
DAY_START = 960                             # the day's first minute (04:00) in the price formula; the prior day starts at 0
BOTH = list(II.INDEXES)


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
            rows.append((naive(t), c - 0.01, c + 0.05, c - 0.07, c, float(v), round(c + 0.01 * (((3 * i) % 7) - 3), 4)))
        t, i = t + timedelta(minutes=1), i + 1
    df = pd.DataFrame(rows, columns=["ts_utc", "open", "high", "low", "close", "volume", "vwap_bar"]).set_index("ts_utc")
    df["session"] = [D._classify_session(x) for x in df.index]
    return df


@pytest.fixture(scope="module")
def days():
    with invented_year():
        return {"mon": minutes(MON21, 0), "tue": minutes(TUE22, DAY_START), "wed": minutes(WED23, 0),
                "half": minutes(THU24, 0, end=dtime(13)), "thu": minutes(THU24, DAY_START, end=dtime(17)),
                "mon28": minutes(MON28, DAY_START)}


def without(df, *hhmm):
    return df[~df.index.tz_localize(UTC).tz_convert(ET).strftime("%H:%M").isin(hhmm)]


def mirrored(df):
    return df.assign(open=1000 - df["open"], high=1000 - df["low"], low=1000 - df["high"], close=1000 - df["close"],
                     vwap_bar=1000 - df["vwap_bar"])


def at(hh, mm, ss=0.0, day=TUE22):
    """Epoch seconds of an ET wall time."""
    return (datetime.combine(day, dtime(hh, mm), ET) + timedelta(seconds=ss)).timestamp()


def clock(ms_):
    return None if ms_ is None else datetime.fromtimestamp(ms_ / 1000, ET).strftime("%H:%M:%S")


# ── the socket, the provider and the clock ───────────────────────────────────────────────────────────────────────
def trades_of(df, day, offsets=(0.2, 45, 59)):
    """Three trades a regular minute that make exactly the provider's minute (its volume, average price and close), and one
    Form T trade a minute from 9:20 to the open and for 12 minutes after the close."""
    lo, hi = SV.window(day)
    out, q = [], 0
    for start, _o, _h, _l, c, v, vw in SV.rows_of(df, lo - 10 * 60_000, hi + 12 * 60_000):
        regular = lo <= start < hi
        for off, p, size in zip(offsets, (round(2 * vw - c, 4), c, c), (v / 2, v / 4, v / 4)) if regular else ((offsets[0], c, v),):
            q += 1
            out.append({"ev": "T", "q": q, "p": p, "s": size, "t": int(start + off * 1000), "c": [14] if regular else [12, 37]})
    return out


class World:
    """One API process: `up` = the socket's authed spells [(from, to)], `live` = what the provider would answer per day."""

    def __init__(self, monkeypatch):
        self.now, self.live, self.calls, self.events, self.up, self.down, self.silent = 0.0, {}, [], [], [], False, {}
        self.tapes, self.waiting, self.truth, self.check = {}, [], {}, None
        monkeypatch.setattr(D, "_fetch_massive_minute", self.fetch)
        monkeypatch.setattr(live_feed, "authed_since", self.link)
        monkeypatch.setattr("events.publish", lambda type_, payload=None, **kw: self.events.append((self.now, type_, payload)))

    def link(self):
        return next((a for a, b in self.up if a <= self.now < b), None)

    def fetch(self, sym, a, b, cb=None, **kw):
        assert cb is not None and cb is not D._CB and not kw and a <= b
        self.calls.append((sym, self.now, a, b))
        D.clear_fetch_failed()
        if self.down:
            return D._provider_failed()
        got = [self.live.get((sym, d), self.live.get(d)) for d in sorted({a, b})]
        got = [g for g in got if g is not None]
        if not got:
            return None
        df = pd.concat(got)
        df = df[df.index < pd.Timestamp(self.now, unit="s")].sort_index()     # as the loader does
        if len(df):                                                   # the minute still printing: must never be seen
            df.iloc[-1, [df.columns.get_loc(k) for k in ("close", "vwap_bar")]] = 999.0
        return df

    def tape(self, day, df=None, **kw):
        for s in BOTH:
            self.tapes[s] = [{**e, "sym": s} for e in trades_of(self.live[day] if df is None else df, day, **kw)]
            pv = v = 0.0
            sums = []
            for e in self.tapes[s]:
                if 12 not in e["c"]:
                    pv, v = pv + e["p"] * e["s"], v + e["s"]
                sums.append(pv / v if v else None)
            self.truth[s] = ([e["t"] for e in self.tapes[s]], sums)

    def tick(self, now):
        self.now = now
        while self.waiting and self.waiting[0][0] <= now:
            _t, job, answer = self.waiting.pop(0)
            II._apply(job, answer, now)
        for job in II._tick(now):
            self.waiting.append((now + 1, job, II._pull(job)))

    def play(self, start, end, *, phase=0.4, asleep=None):
        """Every second: the trades of that second while the socket is up, then the tick."""
        at_ = {s: bisect_right([e["t"] for e in t], start * 1000) for s, t in self.tapes.items()}
        t = float(int(start))
        while t < end:
            if not (asleep and asleep[0] <= t < asleep[1]):
                todo = []
                for s, tape in self.tapes.items():
                    while at_[s] < len(tape) and tape[at_[s]]["t"] < (t + 1) * 1000:
                        todo.append(tape[at_[s]])
                        at_[s] += 1
                ticked = False
                for e in sorted(todo, key=lambda e: e["t"]):
                    when = e["t"] / 1000 + 0.05
                    if when > t + phase and not ticked:
                        self.tick(t + phase)
                        ticked = True
                    self.now = when
                    lo, hi = self.silent.get(e["sym"], (0, 0))
                    if self.link() is not None and not lo <= when < hi and when >= start:
                        II.on_trade(e, when)
                if not ticked:
                    self.tick(t + phase)
            t += 1
        return self

    def row(self, sym="SPY", now=None):
        self.now = self.now if now is None else now
        return II.read(self.now)["rows"][sym]

    def reads(self, sym="SPY"):
        return [clock(t * 1000) for s, t, *_x in self.calls if s == sym]

    def served(self, sym="SPY"):
        return [(t, p["rows"][sym]) for t, _type, p in self.events if sym in p["rows"]]

    def honest(self):
        """Every event of the day: a VWAP called live or final IS the sum over every trade so far, a bar's VWAP is the one at
        that bar, and an older bar is never left standing without `due_ms`."""
        open_ms, close_ms = II._S.window
        for sym in BOTH:
            times, sums = self.truth[sym]
            for t, r in self.served(sym):
                v, m5 = r["vwap"], r["m5"]
                assert (v["unconfirmed"] > 0) == (v["since_ms"] is not None)
                if v["state"] in ("live", "final"):
                    assert v["unconfirmed"] == 0 and v["value"] == pytest.approx(sums[bisect_right(times, v["as_of_ms"]) - 1], abs=2e-6)
                if m5["ok"]:
                    assert m5["vwap"] == pytest.approx(sums[bisect_right(times, m5["bar_ms"]) - 1], abs=2e-6)
                mark = open_ms + (min(int(t * 1000) - 30_000, close_ms) - open_ms) // 300_000 * 300_000
                if mark > max(open_ms, m5["bar_ms"] or 0):
                    assert m5["due_ms"] == mark or any(0 <= t - c <= 1.01 for s, c, *_x in self.calls if s == sym)


@contextlib.contextmanager
def blocked(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    monkeypatch.setattr("pymongo.MongoClient", _refuse)
    for name in ("_http_get", "_mongo_put_day", "_mongo_get_day", "load_intraday"):
        monkeypatch.setattr(D, name, _refuse)
    II.reset()
    with invented_year():
        yield
    II.reset()


@pytest.fixture
def world(monkeypatch):
    with blocked(monkeypatch):
        yield World(monkeypatch)


ALL_DAY = [(at(8, 12), at(23, 0))]


@pytest.fixture
def tuesday(world, days):
    world.live.update({MON21: days["mon"], TUE22: days["tue"]})
    world.up = list(ALL_DAY)
    world.tape(TUE22)
    return world


def one_read(world, hh, mm, day=TUE22):
    """The provider's answer alone, 30 s after a 5-minute mark, with no socket at all."""
    now = at(hh, mm, 30, day)
    world.up = []
    world.tick(now)
    world.tick(now + 1)
    return world.row()


def ema(row, k="last"):
    return {c["tone"]: c[k] for c in row["m5"]["curves"]}


# ── 1. known answers ─────────────────────────────────────────────────────────────────────────────────────────────
TABLE = [
    ("mon", "tue", TUE22, (9, 35), [505.05, 505.15], 505.242354, (505.095983, 504.997201, 504.715176), 259),
    ("mon", "tue", TUE22, (10, 35), [505.33, 505.43], 505.326065, (505.357497, 505.247910, 504.959868), 271),
    ("mon", "tue", TUE22, (16, 0), [506.57, 506.67], 505.969215, (506.644156, 506.542201, 506.257460), 336),
    ("wed", "thu", THU24, (13, 0), [506.06, 506.16], 505.605077, (505.957770, 505.831486, 505.540448), 300),
    ("half", "mon28", MON28, (9, 35), [505.05, 505.15], 505.242354, (505.095982, 504.994360, 504.600253), 175),
    ("half", "mon28", MON28, (10, 35), [505.33, 505.43], 505.326065, (505.357497, 505.247005, 504.888760), 187),
]
PREV = {TUE22: MON21, THU24: WED23, MON28: THU24}


@pytest.mark.parametrize("prior,today,day,hhmm,closes,vwap,now_ema,bars", TABLE)
def test_known_answers_from_the_provider_and_from_the_stream(world, days, prior, today, day, hhmm, closes, vwap, now_ema, bars):
    world.live.update({day: days[today], PREV[day]: days[prior]})
    row = one_read(world, *hhmm, day=day)
    m5, bar = row["m5"], int(at(*hhmm, day=day) * 1000)
    assert set(m5) == M5_KEYS and m5["ok"] is True and (m5["reason"], m5["ema_reason"], m5["due_ms"]) == (None, None, None)
    assert (m5["bar_ms"], m5["closes"], m5["bars"]) == (bar, closes, bars) and m5["vwap"] == pytest.approx(vwap, abs=1e-6)
    assert list(ema(row)) == ["ema9", "ema21", "ema50"] and tuple(ema(row).values()) == pytest.approx(now_ema, abs=1e-6)
    assert m5["id"] == f"SPY|5m|{bar - 300_000}|0" and world.row("QQQ")["m5"] == {**m5, "id": m5["id"].replace("SPY", "QQQ")}
    assert [(s, a, b) for s, _t, a, b in world.calls] == [(s, PREV[day], day) for s in BOTH]
    if hhmm[0] < 11:                                              # the same bar off the stream, out with its first trade
        II.reset()
        world.calls.clear()
        world.tape(day)
        world.up = [(at(8, 12, day=day), at(20, 0, day=day))]
        world.play(at(9, 25, day=day), at(*hhmm, day=day) + 1)
        assert world.row()["m5"] == {**m5, "vwap": world.row()["m5"]["vwap"]} and len(world.calls) == 2
        assert world.row()["m5"]["vwap"] == pytest.approx(vwap, abs=1e-6)


def test_the_mirror(world, days):
    world.live.update({TUE22: mirrored(days["tue"]), MON21: mirrored(days["mon"])})
    row = one_read(world, 10, 35)
    assert row["m5"]["closes"][-1] == 494.57 and row["m5"]["vwap"] == pytest.approx(1000 - 505.326065, abs=1e-6)
    assert [ema(row)[f"ema{n}"] for n in (9, 21, 50)] == pytest.approx([1000 - x for x in TABLE[1][6]], abs=2e-6)


def test_the_averages_are_the_5_minute_charts_own(tuesday, days):
    row = one_read(tuesday, 10, 35)
    fr = GB.build_frames("SPY", TUE22, datetime.fromtimestamp(at(10, 35, 30), ET), days["mon"], days["tue"], rules=(("5m", "5min"),))
    drawn = {c["tone"]: c["values"][-1] for c in GB.tile_payload(fr, "5m")["curves"]}
    assert drawn == {t: ema(row)[t] for t in ("ema9", "ema21")}


def test_NEGATIVE_volume_outside_the_regular_session_moves_no_vwap(tuesday, days):
    want = one_read(tuesday, 10, 35)
    II.reset()
    loud = days["tue"].copy()
    loud.loc[loud["session"] == "premarket", ["volume", "vwap_bar"]] = [9e7, 900.0]
    tuesday.live[TUE22] = loud
    assert one_read(tuesday, 10, 35)["m5"] == want["m5"]


def test_NEGATIVE_a_repeated_and_shuffled_answer_changes_nothing(tuesday, days):
    want = one_read(tuesday, 10, 35)
    II.reset()
    tuesday.live[TUE22] = pd.concat([days["tue"], days["tue"].iloc[300:350]]).sample(frac=1.0, random_state=3)
    assert one_read(tuesday, 10, 35) == want


def test_a_clean_day_is_two_reads_and_never_a_doubt(tuesday):
    tuesday.play(at(9, 25), at(16, 12))
    assert tuesday.reads("SPY") == tuesday.reads("QQQ") == ["09:30:30"]
    assert [(a, b) for _s, _t, a, b in tuesday.calls] == [(MON21, TUE22)] * 2
    tuesday.honest()
    for sym in BOTH:
        served = tuesday.served(sym)
        states = [r["vwap"]["state"] for t, r in served if t >= at(9, 30, 0.2)]
        assert set(states) == {"live", "final"} and states[-1] == "final"
        first = {}
        for t, r in served:
            if r["m5"]["ok"]:
                first.setdefault(clock(r["m5"]["bar_ms"]), round(t - r["m5"]["bar_ms"] / 1000, 2))
        assert len(first) == 78 and set(first.values()) == {0.25}      # out with the first trade after each mark
        assert not [1 for _t, r in served if r["m5"]["due_ms"]] and all(len(r["m5"]["curves"]) == 3 for t, r in served if t > at(9, 35, 1))
    row = tuesday.row()
    assert row["vwap"]["value"] == row["m5"]["vwap"] == pytest.approx(505.969215, abs=1e-6)
    assert (row["vwap"]["minutes"], row["check"]) == (390, {"minutes": 0, "max_vwap_diff": None, "lost": 0})
    # at most one event a second per symbol, plus one per minute close and state change
    assert len(tuesday.served("SPY")) <= 3 * 390 + 20


# ── 2. starts, drops and repairs ─────────────────────────────────────────────────────────────────────────────────
def test_a_start_in_session_fills_the_morning_with_one_read(tuesday):
    tuesday.up = [(at(10, 2, 17), at(20, 0))]
    tuesday.play(at(10, 2, 17), at(10, 3, 29))
    row = tuesday.row()
    assert (row["vwap"]["state"], row["vwap"]["value"], clock(row["vwap"]["since_ms"])) == ("filling", None, "09:30:00")
    assert tuesday.reads() == [] and clock(row["vwap"]["next_read_ms"]) == "10:03:30" and row["m5"]["reason"] == II.UNREAD
    tuesday.play(at(10, 3, 29), at(10, 40))
    assert tuesday.reads() == tuesday.reads("QQQ") == ["10:03:30"]
    row, book = tuesday.row(), II._S.syms["SPY"].book
    assert row["vwap"]["state"] == "live" and row["check"]["minutes"] == 0
    whole = SV.Book(*II._S.window, 30_000)
    for e in tuesday.tapes["SPY"]:
        if e["t"] < tuesday.now * 1000:
            whole.trade(e["t"] + 50, e["t"], e["p"], e["s"], e["c"], e["q"])
    assert book.vwap() == pytest.approx(whole.vwap(), abs=1e-9)
    assert [r["vwap"]["state"] for t, r in tuesday.served() if t > at(10, 3, 32)] and tuesday.honest() is None


def test_one_drop_then_a_second_in_the_same_slot(tuesday):
    tuesday.up = [(at(8, 12), at(11, 20, 5)), (at(11, 20, 40), at(11, 22)), (at(11, 22, 35), at(20, 0))]
    tuesday.play(at(9, 25), at(11, 20, 6))
    row = tuesday.row()
    assert (row["vwap"]["state"], row["vwap"]["unconfirmed"], row["vwap"]["minutes"], clock(row["vwap"]["since_ms"])) == ("approx", 1, 111, "11:20:00")
    assert row["vwap"]["value"] and (clock(row["m5"]["bar_ms"]), row["m5"]["due_ms"], len(row["m5"]["curves"])) == ("11:20:00", None, 3)
    assert clock(row["vwap"]["next_read_ms"]) == "11:25:30"            # the link is down: the next mark is all that is sure
    tuesday.play(at(11, 20, 6), at(11, 21))
    assert clock(tuesday.row()["vwap"]["next_read_ms"]) == "11:21:30"
    tuesday.play(at(11, 21), at(11, 21, 59))
    assert tuesday.reads() == ["09:30:30", "11:21:30"] and tuesday.row()["vwap"]["state"] == "live"
    assert tuesday.row()["check"] == {"minutes": 110, "max_vwap_diff": 0.0, "lost": 0}
    tuesday.play(at(11, 21, 59), at(11, 40))
    assert tuesday.reads() == tuesday.reads("QQQ") == ["09:30:30", "11:21:30", "11:25:30"]
    assert {r["vwap"]["state"] for t, r in tuesday.served() if at(11, 22, 1) < t < at(11, 25, 31)} == {"approx"}
    first = next(t for t, r in tuesday.served() if clock(r["m5"]["bar_ms"]) == "11:25:00")
    assert at(11, 25, 30) < first < at(11, 25, 32) and tuesday.row()["vwap"]["state"] == "live"
    tuesday.honest()


def flapping(start, end, up=80.7, down=30.17):
    out, t = [], start
    while t < end:
        out.append((t, t + up))
        t += up + down
    return out


@pytest.mark.parametrize("phase", [0, 40, 88])
def test_K_a_day_on_the_measured_kick_cycle(tuesday, phase):
    tuesday.up = flapping(at(9, 20) + phase, at(16, 10))
    assert sum(1 for a, b in tuesday.up if at(9, 30) <= b < at(16, 0)) > 200
    tuesday.play(at(9, 20), at(16, 12))
    for sym in BOTH:
        reads = [t for s, t, *_x in tuesday.calls if s == sym]
        slots = [int((t - at(9, 30, 30)) // 300) for t in reads]
        assert len(reads) == 79 and len(set(slots)) == 79 and slots[0] == 0
        served = tuesday.served(sym)
        assert all(r["vwap"]["value"] is not None for t, r in served if t > at(9, 31))
        assert max(r["vwap"]["unconfirmed"] for t, r in served) <= 6
        words = {r["m5"]["bar_ms"] for _t, r in served if r["m5"]["ok"] and len(r["m5"]["curves"]) == 3}
        assert len(words) == 78 and served[-1][1]["vwap"]["state"] == "final"
    tuesday.honest()


def test_a_day_with_one_ping_drop_and_a_host_asleep(tuesday):
    """The shape of the spec's 12-28 row: a drop at 9:35:16 and nothing running from 10:49 to 11:22
    (10:48 is in doubt too: no trade of 10:49 had shown it to be over)."""
    tuesday.up = [(at(8, 12), at(9, 35, 16)), (at(9, 35, 46), at(10, 49)), (at(11, 22), at(20, 0))]
    tuesday.play(at(9, 25), at(16, 12), asleep=(at(10, 49), at(11, 22)))
    assert tuesday.reads() == tuesday.reads("QQQ") == ["09:30:30", "09:36:30", "11:23:30"]
    assert max(r["vwap"]["unconfirmed"] for _t, r in tuesday.served()) == 35 and tuesday.row()["vwap"]["state"] == "final"
    tuesday.honest()


def test_a_socket_that_dies_without_a_word(tuesday):
    tuesday.up = [(at(8, 12), at(13, 1, 28)), (at(13, 1, 58), at(20, 0))]
    tuesday.silent = {s: (at(13, 0, 48), at(13, 1, 58)) for s in BOTH}
    tuesday.play(at(12, 52), at(13, 0, 59))                           # a start at 12:52: its own read is at 12:53:30
    assert tuesday.reads() == ["12:53:30"] and tuesday.row()["vwap"]["state"] == "live"
    tuesday.play(at(13, 0, 59), at(13, 1, 27))
    assert tuesday.row()["vwap"]["state"] == "live" and clock(tuesday.row()["vwap"]["as_of_ms"]) == "13:00:45"   # its age is served
    tuesday.play(at(13, 1, 27), at(13, 1, 31))
    assert (tuesday.row()["vwap"]["state"], clock(tuesday.row()["vwap"]["since_ms"])) == ("approx", "13:00:00")
    tuesday.play(at(13, 1, 31), at(13, 10))
    assert tuesday.reads() == ["12:53:30", "13:02:30"] and tuesday.row()["vwap"]["state"] == "live"


def test_a_socket_that_dies_and_is_never_noticed_is_a_hole_30_s_after_the_minute(tuesday):
    tuesday.silent = {"SPY": (at(13, 0, 48), at(20, 0))}
    tuesday.play(at(12, 52), at(13, 1, 29))
    assert tuesday.row()["vwap"]["state"] == "live"
    tuesday.play(at(13, 1, 29), at(13, 1, 31))
    assert tuesday.row()["vwap"]["state"] == "approx" and tuesday.row("QQQ")["vwap"]["state"] == "live"


def test_a_symbol_that_does_not_come_back(tuesday):
    tuesday.up = [(at(8, 12), at(11, 20, 5)), (at(11, 20, 40), at(20, 0))]
    tuesday.silent = {"SPY": (at(11, 20, 40), at(20, 0))}
    tuesday.play(at(9, 25), at(11, 51))
    assert tuesday.reads("QQQ") == ["09:30:30", "11:21:30"] and tuesday.row("QQQ")["vwap"]["silent_since_ms"] is None
    assert tuesday.reads("SPY") == ["09:30:30"] + [f"11:{m}:30" for m in range(25, 51, 5)]
    after = [r["vwap"] for t, r in tuesday.served() if t > at(11, 20, 41)]
    assert {v["state"] for v in after} == {"approx"} and {clock(v["silent_since_ms"]) for v in after} == {"11:20:40"}


def test_a_drop_across_the_bell(tuesday):
    tuesday.up = [(at(8, 12), at(15, 59, 40)), (at(16, 0, 10), at(20, 0))]
    tuesday.play(at(15, 47), at(16, 0, 29))
    row = tuesday.row()
    assert (row["vwap"]["state"], clock(row["vwap"]["next_read_ms"]), clock(row["m5"]["bar_ms"])) == ("approx", "16:00:30", "15:55:00")
    tuesday.play(at(16, 0, 29), at(16, 12))
    assert tuesday.reads() == ["15:48:30", "16:00:30"]
    row = tuesday.row()
    assert row["vwap"]["state"] == "final" and clock(row["m5"]["bar_ms"]) == "16:00:00"
    assert row["vwap"]["value"] == pytest.approx(505.969215, abs=1e-6) and row["vwap"]["next_read_ms"] is None


def test_a_drop_across_the_bell_with_the_provider_down(tuesday):
    tuesday.up = [(at(8, 12), at(15, 59, 40)), (at(16, 0, 10), at(20, 0))]
    tuesday.play(at(15, 47), at(16, 0))
    tuesday.down = True
    tuesday.play(at(16, 0), at(16, 20))
    assert tuesday.reads() == ["15:48:30", "16:00:30", "16:05:30"]
    v = tuesday.row()["vwap"]
    assert (v["state"], v["next_read_ms"], v["read_failed"], v["unconfirmed"]) == ("approx", None, True, 1) and v["value"]
    assert clock(tuesday.row()["m5"]["due_ms"]) == "16:00:00"


def dues(world, start):
    """(due_ms, last bar) as they changed on the wire since `start`."""
    out = []
    for t, r in world.served():
        was = (clock(r["m5"]["due_ms"]), clock(r["m5"]["bar_ms"]))
        if t >= start and (not out or out[-1] != was):
            out.append(was)
    return out


def test_an_older_bar_does_not_come_back_while_the_read_runs(tuesday):
    """The host sleeps over a mark: the 11:05 bar was already said to be missing when its read starts at 11:07:30."""
    tuesday.up = [(at(8, 12), at(11, 4, 40)), (at(11, 6, 20), at(20, 0))]
    tuesday.play(at(9, 25), at(11, 9), asleep=(at(11, 4, 40), at(11, 6, 20)))
    assert tuesday.reads() == ["09:30:30", "11:07:30"]
    assert dues(tuesday, at(11, 6, 20)) == [("11:05:00", "11:00:00"), (None, "11:05:00")]
    tuesday.honest()


def test_a_failing_provider_does_not_bring_the_older_bar_back_at_each_slot(tuesday):
    tuesday.up = [(at(8, 12), at(11, 4, 40)), (at(11, 5, 10), at(20, 0))]
    tuesday.play(at(9, 25), at(11, 4))
    tuesday.down = True
    tuesday.play(at(11, 4), at(11, 17))
    assert tuesday.reads() == ["09:30:30", "11:05:30", "11:10:30", "11:15:30"]
    assert dues(tuesday, at(11, 5, 32)) == [(f"11:{m}:00", "11:00:00") for m in ("05", "10", "15")]
    tuesday.down = False
    tuesday.play(at(11, 17), at(11, 22))
    assert dues(tuesday, at(11, 17))[-1] == (None, "11:20:00") and II._S.syms["SPY"].due is None


def test_NEGATIVE_a_read_that_starts_at_the_mark_announces_nothing_before_its_answer(tuesday):
    tuesday.up = [(at(8, 12), at(11, 4, 40)), (at(11, 5, 10), at(20, 0))]
    tuesday.play(at(9, 25), at(11, 5, 33))
    assert tuesday.reads() == ["09:30:30", "11:05:30"]
    assert dues(tuesday, at(11, 4, 40)) == [(None, "11:00:00"), (None, "11:05:00")]


@pytest.mark.parametrize("ss,through", [(5, 7), (29, 7), (30, 8)])
def test_a_read_asks_only_for_minutes_that_ended_30_s_ago(tuesday, ss, through):
    """A tick that comes late (the loop was held up) at :05 past a minute: the provider may still be writing the one just over."""
    tuesday.up = [(at(10, 2, 17), at(20, 0))]
    now = at(10, 8, ss)
    for e in tuesday.tapes["SPY"] + tuesday.tapes["QQQ"]:
        if at(10, 2, 17) <= e["t"] / 1000 < now - 1:
            tuesday.now = e["t"] / 1000 + 0.05
            II.on_trade(e, tuesday.now)
    jobs = II._tick(now)
    assert [(j.sym, clock(j.upto)) for j in jobs] == [(s, f"10:{through:02d}:00") for s in BOTH]


def test_an_answer_is_used_although_the_socket_dropped_meanwhile(tuesday):
    tuesday.up = [(at(10, 2, 17), at(10, 3, 31)), (at(10, 30), at(20, 0))]
    tuesday.play(at(10, 2, 17), at(10, 3, 33))
    v = tuesday.row()["vwap"]
    assert tuesday.reads() == ["10:03:30"] and (v["state"], v["unconfirmed"], clock(v["since_ms"])) == ("approx", 1, "10:03:00")
    assert v["value"] and clock(tuesday.row()["m5"]["bar_ms"]) == "10:00:00" and len(tuesday.row()["m5"]["curves"]) == 3


def test_NEGATIVE_a_provider_down_all_day_is_80_reads_and_no_average(tuesday):
    tuesday.down = True
    tuesday.play(at(9, 25), at(16, 30))
    for sym in BOTH:
        reads = tuesday.reads(sym)
        assert len(reads) == 80 and reads[0] == "09:30:30" and reads[-1] == "16:05:30"
    row = tuesday.row()
    assert row["vwap"]["state"] == "final" and row["vwap"]["read_failed"] is True and row["vwap"]["next_read_ms"] is None
    assert row["m5"]["ok"] and (row["m5"]["curves"], row["m5"]["ema_reason"]) == ([], II.NO_PRIOR)
    tuesday.honest()


def test_a_half_day(world, days):
    world.live.update({THU24: days["thu"], WED23: days["wed"]})
    world.tape(THU24)
    world.up = [(at(8, 12, day=THU24), at(20, 0, day=THU24))]
    world.play(at(12, 42, day=THU24), at(13, 12, day=THU24))
    row = world.row()
    assert (row["vwap"]["state"], row["vwap"]["minutes"], clock(row["m5"]["bar_ms"])) == ("final", 210, "13:00:00")
    assert row["vwap"]["value"] == pytest.approx(505.605077, abs=1e-6) and world.reads() == ["12:43:30"]


def test_NEGATIVE_a_half_day_has_44_slots(world, days):
    world.down = True
    world.live.update({THU24: days["thu"], WED23: days["wed"]})
    t = at(9, 0, day=THU24)
    while t < at(20, 0, day=THU24):
        world.tick(t)
        t += 1
    assert len(world.reads()) == len(world.reads("QQQ")) == 44 and world.reads()[-1] == "13:05:30"


def test_NEGATIVE_a_restart_never_buys_more_than_its_own_slot(tuesday):
    starts = [at(9, 40) + 731 * k for k in range(30)]
    tuesday.up = [(a, b) for a, b in zip([at(8, 12)] + starts, starts + [at(20, 0)])]
    tuesday.play(at(9, 25), starts[0])
    for a, b in zip(starts, starts[1:] + [at(16, 12)]):
        II.reset()
        tuesday.waiting.clear()
        tuesday.play(a, b)
    for sym in BOTH:
        reads = [t for s, t, *_x in tuesday.calls if s == sym]
        slots = [int((t - at(9, 30, 30)) // 300) for t in reads]
        # one read per slot, and one more for each start: only the slot it falls in can be asked twice
        assert len(reads) - len(set(slots)) <= 30 and all(slots.count(k) <= 1 + sum((a - at(9, 30, 30)) // 300 == k for a in starts) for k in slots)
        assert len(reads) == 1 + 30 + sum((a - at(9, 30)) % 300 < 35 for a in starts)


@pytest.mark.parametrize("start,reads", [(at(10, 2, 17), ["10:03:30"]), (at(10, 4, 50), ["10:05:30"]), (at(10, 5, 5), ["10:05:30", "10:10:30"]), (at(10, 5, 36), ["10:06:30"])])
def test_what_a_start_in_session_costs(tuesday, start, reads):
    """One read per symbol; two when it falls in the 35 s after a 5-minute mark: the read at the mark is too early for its own minute."""
    tuesday.up = [(start, at(20, 0))]
    tuesday.play(start, at(10, 25))
    assert tuesday.reads() == reads and tuesday.row()["vwap"]["state"] == "live"


@pytest.mark.parametrize("down,up,reads", [
    ((11, 19, 50), (11, 20, 20), ["11:20:30", "11:25:30"]), ((11, 19, 50), (11, 20, 40), ["11:20:30", "11:25:30"]),
    ((11, 19, 40), (11, 19, 55), ["11:20:30"]), ((11, 20, 5), (11, 20, 20), ["11:21:30"]), ((11, 20, 5), (11, 20, 40), ["11:21:30"])])
def test_what_a_drop_near_a_5_minute_mark_costs(tuesday, down, up, reads):
    """The cap is per slot. A drop across a mark is two reads: the one at the mark is too early for the minute the stream came
    back in. On one side of the mark it is one."""
    tuesday.up = [(at(8, 12), at(*down)), (at(*up), at(20, 0))]
    tuesday.play(at(9, 25), at(11, 34))
    assert tuesday.reads() == tuesday.reads("QQQ") == ["09:30:30"] + reads and tuesday.row()["vwap"]["state"] == "live"


@pytest.mark.parametrize("now", [at(3, 0), at(9, 30, 29), at(16, 10, 30), at(20, 0), at(11, 0, day=date(2037, 12, 19)),
                                 at(11, 0, day=date(2037, 12, 25)), at(13, 10, 30, THU24)])
def test_NEGATIVE_no_read_outside_the_slots(tuesday, days, now):
    tuesday.live[THU24] = days["thu"]
    tuesday.up = [(now - 100, now + 100)]
    tuesday.tick(now)
    row = tuesday.row()
    assert tuesday.calls == [] and row["m5"]["ok"] is False and row["vwap"]["value"] is None
    assert row["m5"]["reason"] == (II.FIRST_BAR if now <= at(9, 30, 29) and now > at(0, 0) else II.CLOSED)
    assert row["vwap"]["state"] == ("waiting" if now == at(3, 0) else "filling" if now == at(9, 30, 29) else "approx")


def test_NEGATIVE_the_switch_means_no_read_at_all(tuesday, monkeypatch):
    monkeypatch.setattr(II, "PROVIDER_READS", False)
    monkeypatch.setattr(D, "_fetch_massive_minute", _refuse)
    tuesday.up = flapping(at(9, 20), at(10, 0)) + [(at(10, 0, 30), at(15, 59, 40)), (at(16, 0, 10), at(20, 0))]
    tuesday.play(at(9, 25), at(10, 5))
    tuesday.play(at(15, 58), at(16, 12))
    II.reset()
    tuesday.play(at(10, 2, 17), at(10, 12))
    assert not [1 for _t, r in tuesday.served() if r["vwap"]["next_read_ms"] or r["m5"]["curves"]]
    II.reset()
    tuesday.up = list(ALL_DAY)
    tuesday.play(at(9, 25), at(9, 41))
    row = tuesday.row()
    assert row["vwap"]["state"] == "live" and row["m5"]["ok"] and row["m5"]["ema_reason"] == II.NO_PRIOR


def test_next_read_is_null_unless_something_is_missing(tuesday):
    tuesday.play(at(9, 25), at(9, 30, 20))
    assert clock(tuesday.row()["vwap"]["next_read_ms"]) == "09:30:30"
    tuesday.play(at(9, 30, 20), at(9, 40))
    assert tuesday.row()["vwap"]["next_read_ms"] is None


# ── 3. pages, repeats, faults ────────────────────────────────────────────────────────────────────────────────────
def test_a_thousand_pages_ask_the_provider_nothing_and_get_the_same_answer(tuesday):
    tuesday.play(at(9, 25), at(9, 50))
    calls, first = len(tuesday.calls), II.read(tuesday.now)
    assert all(II.read(tuesday.now) == first for _ in range(1000)) and len(tuesday.calls) == calls


def test_a_page_never_swallows_the_event_of_the_other_pages(tuesday):
    tuesday.play(at(9, 25), at(9, 50))
    tuesday.up = []
    tuesday.now += 1
    page = tuesday.row()                                              # the first to see the drop
    tuesday.events.clear()
    tuesday.tick(tuesday.now)
    assert [r for _t, r in tuesday.served()] == [page] and page["vwap"]["state"] == "approx"


def bits(row):
    return {k: v for k, v in row.items() if k != "seq"}


@pytest.mark.parametrize("change", ["twice", "shuffled"])
def test_repeats_and_order_inside_a_minute_change_nothing(tuesday, change):
    base = int(at(9, 30) * 1000)
    batch = [{"ev": "T", "sym": "SPY", "q": k, "p": round(500 + (k * 7 % 23) / 100, 2), "s": 10 + k % 5, "t": base + k * 200, "c": [14]}
             for k in range(500)]
    end = {"ev": "T", "sym": "SPY", "q": 900, "p": 500.0, "s": 1, "t": base + 120_000, "c": []}

    def play(trades):
        II.reset()
        tuesday.now = at(9, 29, 59)
        II.on_trade({"ev": "T", "sym": "SPY", "q": 0, "p": 1.0, "s": 1, "t": base - 500, "c": [12]}, tuesday.now)
        for e in trades:
            tuesday.now = at(9, 31, 59)
            II.on_trade(e, tuesday.now)
        tuesday.now = at(9, 32, 0.1)
        II.on_trade(end, tuesday.now)
        return bits(tuesday.row())
    want = play(batch)
    if change == "twice":
        assert play(batch + batch) == want
    else:
        first = [e for e in batch if e["t"] < base + 60_000]
        assert play(first[::-1] + batch[len(first):]) == want
    assert want["vwap"]["state"] == "live" and want["m1"]["bar_ms"] == base + 120_000


def test_a_trade_without_a_sequence_number_is_known_by_what_it_is(tuesday):
    tuesday.play(at(9, 25), at(9, 31, 30))
    v = II._S.syms["SPY"].book.minutes[int(at(9, 31) * 1000)].v
    e = {"ev": "T", "sym": "SPY", "i": "77", "x": 4, "p": 505.0, "s": 100, "t": int(at(9, 31, 20) * 1000), "c": []}
    for x in (e, dict(e), {**e, "i": "78"}, {**e, "i": "79", "s": 3, "ds": "3.5"}, {**e, "i": "80", "s": 7, "ds": "x"}):
        II.on_trade(x, at(9, 31, 30))
    assert II._S.syms["SPY"].book.minutes[int(at(9, 31) * 1000)].v == v + 100 + 100 + 3.5 + 7


LOST = {"size": {"s": "x"}, "time": {"t": None}, "price": {"p": math.nan}, "no price": {"p": None}, "conditions": {"c": "14"},
        "ahead": {"t": int(at(9, 44) * 1000)}}


@pytest.mark.parametrize("name", list(LOST) + ["fault", "frame"])
def test_NEGATIVE_a_lost_trade_is_never_called_live(tuesday, name, monkeypatch):
    tuesday.play(at(9, 25), at(9, 36, 50))
    assert tuesday.row()["vwap"]["state"] == "live"
    value, now = tuesday.row()["vwap"]["value"], at(9, 36, 51)
    e = {"ev": "T", "sym": "SPY", "q": 10 ** 6, "p": 500.0, "s": 9000, "t": int(at(9, 36, 50.9) * 1000), "c": [14]}
    tuesday.now = now
    if name == "frame":
        II.on_trade(None, now)
    elif name == "fault":
        monkeypatch.setattr(SV.Book, "trade", lambda *a: 1 / 0)
        II.on_trade(e, now)
        monkeypatch.undo()
        monkeypatch.setattr(live_feed, "authed_since", tuesday.link)
    else:
        II.on_trade({**e, **LOST[name]}, now)
    row = tuesday.row()
    assert (row["vwap"]["state"], row["vwap"]["unconfirmed"], row["vwap"]["value"], row["check"]["lost"]) == ("approx", 1, value, 1)
    assert tuesday.row("QQQ")["vwap"]["state"] == ("approx" if name == "frame" else "live")


def test_NEGATIVE_a_fault_is_a_hole_in_the_trades_own_minute_too(tuesday, monkeypatch):
    tuesday.play(at(9, 25), at(9, 37))
    book, now = II._S.syms["SPY"].book, at(9, 37, 0.1)
    e = {"ev": "T", "sym": "SPY", "q": 10 ** 6, "p": 500.0, "s": 9000, "t": int(at(9, 36, 59.9) * 1000), "c": [14]}
    with monkeypatch.context() as m:
        m.setattr(SV.Book, "trade", lambda *a: 1 / 0)
        II.on_trade(e, now)
        II.on_trade({**e, "t": None}, now)                            # no time to go by: nothing raises
    assert book._marks == {int(at(9, 36) * 1000), int(at(9, 37) * 1000)}
    tuesday.play(at(9, 37), at(9, 37, 20))
    v = tuesday.row()["vwap"]
    assert (v["state"], v["unconfirmed"], clock(v["since_ms"])) == ("approx", 2, "09:36:00")
    assert tuesday.row("QQQ")["vwap"]["state"] == "live"


@pytest.mark.parametrize("junk", [{}, {"sym": None}, {"sym": ["SPY"]}, {"sym": "NVDA", "p": 1.0}, [], "x", 7, {"sym": "SPY", "c": {}}])
def test_NEGATIVE_nothing_raises_out_of_the_listener(tuesday, junk):
    tuesday.play(at(9, 25), at(9, 32))
    II.on_trade(junk, at(9, 32))
    assert json.loads(json.dumps(II.read(at(9, 32)), allow_nan=False))["session"]["date"] == "2037-12-22"


def test_a_late_trade_corrects_the_bar_in_place(tuesday):
    tuesday.play(at(9, 25), at(9, 40, 10))
    row, start = tuesday.row(), int(at(9, 35) * 1000)
    assert row["m5"]["id"] == f"SPY|5m|{start}|0" and row["m1"]["id"].endswith("|0")
    II.on_trade({"ev": "T", "sym": "SPY", "q": 10 ** 6, "p": 509.0, "s": 5000, "t": int(at(9, 39, 59) * 1000), "c": [14]}, at(9, 40, 10.9))
    late = tuesday.row(now=at(9, 40, 11))
    assert late["m5"]["id"] == f"SPY|5m|{start}|1" and late["m5"]["bar_ms"] == row["m5"]["bar_ms"] and late["seq"] > row["seq"]
    assert late["m5"]["closes"][-1] == 509.0 == late["m1"]["close"] and late["vwap"]["state"] == "live"


def test_a_confirmed_minute_that_comes_into_doubt_takes_its_bars_back(tuesday):
    tuesday.play(at(9, 25), at(9, 46, 30))
    assert clock(tuesday.row()["m5"]["bar_ms"]) == "09:45:00"
    II.on_trade({"ev": "T", "sym": "SPY", "q": 10 ** 6, "p": 500.0, "s": 5, "t": int(at(9, 41) * 1000), "c": [14]}, at(9, 46, 30))
    row = tuesday.row()
    assert (row["vwap"]["state"], clock(row["m5"]["bar_ms"]), clock(row["m5"]["due_ms"])) == ("approx", "09:40:00", "09:45:00")
    assert clock(row["m1"]["bar_ms"]) == "09:41:00"
    tuesday.play(at(9, 46, 31), at(9, 46, 40))
    assert tuesday.reads() == ["09:30:30", "09:46:31"] and clock(tuesday.row()["m5"]["bar_ms"]) == "09:45:00"


def test_the_1_minute_part(tuesday):
    II.on_trade({"ev": "T", "sym": "SPY", "q": 0, "p": 1.0, "s": 1, "t": int(at(9, 29) * 1000), "c": [12]}, at(9, 29))
    for i, p in enumerate((500.00, 499.90, 499.80, 500.40, 500.30, 500.10, 499.70, 500.10, 500.10)):
        II.on_trade({"ev": "T", "sym": "SPY", "q": i + 1, "p": p, "s": 100, "t": int(at(9, 30 + i, 1) * 1000), "c": []}, at(9, 30 + i, 1))
    m1 = tuesday.row(now=at(9, 38, 2))["m1"]
    assert m1 == {"id": f"SPY|1m|{int(at(9, 37) * 1000)}|0", "bar_ms": int(at(9, 38) * 1000), "close": 500.10, "vwap": 500.0375,
                  "cross": {"dir": "up", "bar_ms": int(at(9, 38) * 1000), "close": 500.10, "vwap": 500.0375}}


# ── 4. the prior day ─────────────────────────────────────────────────────────────────────────────────────────────
def test_whole_is_counted_by_timestamp_to_that_days_own_close(world, days):
    def when(hh, mm, day):
        return datetime.combine(day, dtime(hh, mm), ET)
    half, full = days["half"], days["mon"]
    assert II._is_whole(half, THU24) and II._is_whole(full, MON21)
    assert not II._is_whole(without(half, "12:30"), THU24)
    first_210 = full[full.index < naive(when(13, 0, MON21))]
    assert II.whole_minutes(first_210, when(9, 30, MON21), when(16, 0, MON21)) == 210 and not II._is_whole(first_210, MON21)
    long_tail = minutes(THU24, 0, end=dtime(17))
    assert (long_tail["session"] == "rth").sum() == 390           # the tag knows no early close
    assert II._is_whole(long_tail, THU24)
    assert II.whole_minutes(None, when(9, 30, TUE22), when(16, 0, TUE22)) == II.whole_minutes(full.iloc[:0], when(9, 30, TUE22), when(16, 0, TUE22)) == 0


@pytest.mark.parametrize("prior", ["stub", "absent"])
def test_NEGATIVE_a_prior_day_that_is_not_whole_gives_no_average_and_is_not_asked_for_again(tuesday, days, prior):
    if prior == "stub":
        tuesday.live[MON21] = without(days["mon"], "12:30")
    else:
        del tuesday.live[MON21]
    tuesday.play(at(9, 25), at(9, 51))
    row = tuesday.row()
    assert tuesday.reads() == ["09:30:30"] and row["m5"]["ok"] and row["vwap"]["state"] == "live"
    assert (row["m5"]["curves"], row["m5"]["ema_reason"]) == ([], II.NO_PRIOR)


def test_a_warm_up_that_failed_is_asked_for_at_the_next_slot(tuesday):
    tuesday.down = True
    tuesday.play(at(9, 25), at(9, 33))
    assert tuesday.row()["vwap"]["read_failed"] is True
    tuesday.down = False
    tuesday.play(at(9, 33), at(9, 41))
    row = tuesday.row()
    assert tuesday.reads() == ["09:30:30", "09:35:30"] and len(row["m5"]["curves"]) == 3 and row["vwap"]["read_failed"] is False


@pytest.mark.parametrize("n,tones,reason", [(49, ["ema9", "ema21"], "EMA 50 needs 50 five-minute bars (49 here)"),
                                            (50, ["ema9", "ema21", "ema50"], None)])
def test_NEGATIVE_49_bars_have_no_50(tuesday, n, tones, reason):
    one_read(tuesday, 9, 35)
    st = II._S.syms["SPY"]
    st.warm, st.dirty = {"closes": st.warm["closes"][-(n - 1):], "reason": None}, True
    m5 = tuesday.row()["m5"]
    assert m5["ok"] is True and m5["bars"] == n and [c["tone"] for c in m5["curves"]] == tones and m5["ema_reason"] == reason


def test_NEGATIVE_a_provider_minute_that_cannot_be_used_freezes_the_bar(tuesday, days):
    df = days["tue"].copy()
    df.loc[naive(datetime.fromtimestamp(at(10, 2), ET)), "vwap_bar"] = math.nan
    tuesday.live[TUE22] = df
    row = one_read(tuesday, 10, 35)
    assert (clock(row["m5"]["bar_ms"]), clock(row["m5"]["due_ms"]), row["vwap"]["state"]) == ("10:00:00", "10:35:00", "approx")
    assert (row["vwap"]["unconfirmed"], clock(row["vwap"]["since_ms"])) == (2, "10:02:00")
    II.reset()
    tuesday.live[TUE22] = days["tue"].assign(volume=0.0)
    row = one_read(tuesday, 10, 35)
    assert (row["m5"]["ok"], row["m5"]["reason"], row["vwap"]["value"], row["m1"]) == (False, II.NO_VOLUME, None, None)


def test_a_fault_in_one_answer_leaves_the_next_slot_free(tuesday, monkeypatch):
    tuesday.play(at(9, 25), at(9, 30, 29))
    monkeypatch.setattr(II, "_pull", lambda job: 1 / 0)

    async def go():
        for job in II._tick(at(9, 30, 30)):
            await II._repair(job)
    asyncio.run(go())
    st = II._S.syms["SPY"]
    assert (st.reading, st.failed, st.slot) == (False, True, 0)


# ── 5. sessions, the calendar, the payload ───────────────────────────────────────────────────────────────────────
def test_a_weekend_and_a_holiday_serve_the_held_last_session_then_a_new_one_begins(world, days):
    world.live.update({THU24: days["thu"], WED23: days["wed"]})
    world.tape(THU24)
    world.up = [(at(8, 12, day=THU24), at(20, 0, day=MON28))]
    world.play(at(12, 50, day=THU24), at(13, 12, day=THU24))
    held, calls, seq = world.row(), len(world.calls), II._S.seq["SPY"]
    for day in (25, 26, 27):
        world.tick(at(11, 0, day=date(2037, 12, day)))
        out = II.read(world.now)
        assert out["rows"]["SPY"] == held and out["session"]["date"] == "2037-12-24" and held["vwap"]["state"] == "final"
        assert out["session"]["next_open_ms"] == ms(2037, 12, 28, 9, 30)
    world.tick(at(8, 0, day=MON28))
    out = II.read(world.now)
    assert out["session"]["date"] == "2037-12-28" and len(world.calls) == calls
    row = out["rows"]["SPY"]
    assert (row["vwap"]["state"], row["m1"], row["m5"]["reason"]) == ("waiting", None, II.FIRST_BAR) and row["seq"] > seq


def test_NEGATIVE_an_answer_for_yesterday_never_lands_in_today(tuesday):
    tuesday.play(at(9, 25), at(9, 30, 29))
    (job, _other) = II._tick(at(9, 30, 30))
    answer = II._pull(job)
    II._tick(at(8, 0, day=WED23))
    II._apply(job, answer, at(8, 0, 1, WED23))
    assert II._S.syms["SPY"].warm is None and II._S.syms["SPY"].book.minutes == {}


def test_the_payload_shape_and_its_limits_by_name(tuesday):
    tuesday.play(at(9, 25), at(9, 40, 10))
    out = II.read(tuesday.now)
    assert set(out) == TOP_KEYS and out["frame"] == "5m" and out["reason"] is None
    assert (out["bar_sec"], out["settle_sec"], out["stale_print_sec"]) == (AL.FRAME_MINUTES["5m"] * 60, GC.BAR_SETTLE_SEC, BR.STALE_PRINT_SEC) == (300, 30, 180)
    assert out["server_ms"] == int(tuesday.now * 1000) and out["boot"] == II._BOOT
    assert out["session"] == {"date": "2037-12-22", "open_ms": ms(2037, 12, 22, 9, 30), "close_ms": ms(2037, 12, 22, 16),
                              "next_open_ms": ms(2037, 12, 23, 9, 30)}
    assert list(out["rows"]) == BOTH
    for row in out["rows"].values():
        assert set(row) == {"seq", "vwap", "m1", "m5", "check"} and set(row["vwap"]) == VWAP_KEYS and set(row["m5"]) == M5_KEYS
        assert set(row["check"]) == {"minutes", "max_vwap_diff", "lost"} and set(row["m1"]) == {"id", "bar_ms", "close", "vwap", "cross"}
        assert all(set(c) == {"tone", "values", "last"} and len(c["values"]) == II.TAIL for c in row["m5"]["curves"])
    assert json.loads(json.dumps(out, allow_nan=False)) == out
    _t, type_, event = tuesday.events[-1]
    assert type_ == "index.intraday" and set(event) == TOP_KEYS and len(event["rows"]) == 1
    assert (II._limits().slot, II._limits().settle, II._limits().mark, II._limits().poll) == (
        GC.PASS_CADENCE_SEC * 1000, GC.BAR_SETTLE_SEC * 1000, live_hub.BAR_CLOCK_LATE_MAX_SEC * 1000, live_hub.HUB_POLL_SEC)


def test_seq_only_rises_and_a_frame_is_sent_only_when_something_changed(tuesday):
    tuesday.play(at(9, 25), at(9, 50))
    for sym in BOTH:
        served = [r for _t, r in tuesday.served(sym)]
        assert all(b["seq"] > a["seq"] and bits(a) != bits(b) for a, b in zip(served, served[1:]))


def test_at_most_one_event_a_second_per_symbol_plus_the_minute_closes(tuesday):
    dense = [{**e, "t": e["t"] + 37 * k, "q": e["q"] * 100 + k, "s": 1} for e in tuesday.tapes["SPY"] for k in range(40)]
    tuesday.tapes = {"SPY": sorted(dense, key=lambda e: e["t"])}
    tuesday.play(at(9, 31), at(9, 41))
    times = [t for t, _r in tuesday.served()]
    minutes_ = 10
    assert sum(1 for a, b in zip(times, times[1:]) if b - a < II.PUBLISH_SEC) <= 2 * minutes_ + 4


def test_NEGATIVE_the_calendar_does_not_know_the_day(world):
    for now in (et(2028, 1, 3, 11).timestamp(),):                     # 2027-12-31 is known; it must not stand in for this day
        world.now = now
        world.tick(now)
        out = II.read(now)
        assert set(out) == TOP_KEYS and (out["session"], out["reason"]) == (None, II.NO_CALENDAR) and world.calls == []
        assert all(r["vwap"]["value"] is None and not r["m5"]["ok"] for r in out["rows"].values())
        II.on_trade({"ev": "T", "sym": "SPY", "p": 1.0, "s": 1, "t": int(now * 1000)}, now)
        json.dumps(out, allow_nan=False)
    out = II.read(et(2027, 12, 31, 18).timestamp())                   # known, but not the session after it
    assert out["session"]["date"] == "2027-12-31" and out["session"]["next_open_ms"] is None


def test_NEGATIVE_a_fault_in_the_calendar_is_not_a_500(world, monkeypatch):
    monkeypatch.setattr(II, "_roll", lambda now_ms: 1 / 0)
    out = II.read(at(10, 35))
    assert set(out) == TOP_KEYS and (out["session"], out["reason"]) == (None, II.UNREAD) and set(out["rows"]) == set(BOTH)


def test_no_feed_in_this_process(world):
    row = II.read(at(10, 35))["rows"]["SPY"]
    assert (row["vwap"]["state"], row["vwap"]["value"], row["m5"]["reason"]) == ("off", None, II.NO_FEED)


def test_NEGATIVE_no_direction_word_is_served(tuesday):
    tuesday.play(at(9, 25), at(9, 41))
    text = " ".join([II.NO_CALENDAR, II.NO_FEED, II.FIRST_BAR, II.UNREAD, II.NO_VOLUME, II.CLOSED, II.NO_PRIOR, II.SHORT,
                     json.dumps(II.read(tuesday.now))]).lower()
    assert not [w for w in ("bullish", "bearish", "mixed", "buy", "sell", "signal", "support", "bounce", "entry") if w in text]


# ── 6. every other reader of the socket sees what it saw ─────────────────────────────────────────────────────────
HUB_KEYS = ["sym", "p", "s", "c", "t_ms", "recv", "trfi"]


def through_the_socket(monkeypatch, listener, *, spy_on_hub):
    """One frame of SPY and NVDA prints mixed, through the real `_handle`: [(who, symbol, payload)] in the order seen."""
    log = []

    class Cache:
        async def update(self, sym, p):
            log.append(("cache", sym, dict(p)))

    class Tracker:
        focus = {"NVDA", "SPY"}

        def in_focus(self, sym):
            return sym in self.focus

        async def on_trade(self, sym, *a, **k):
            log.append(("acc", sym, (a, k)))
    monkeypatch.setattr(live_feed.accumulation, "tracker", Tracker())
    monkeypatch.setattr(live_feed, "_listeners", [lambda pr: log.append(("hub", pr["sym"], dict(pr)))])
    monkeypatch.setitem(live_feed._views, "hub", lambda: {"NVDA", "SPY"} if spy_on_hub else {"NVDA"})
    monkeypatch.setattr(live_feed, "_index_listener", (lambda e, now: log.append(("index", (e or {}).get("sym"), e))) if listener == "on" else listener)
    monkeypatch.setattr(live_feed, "time", NS(time=lambda: at(10, 0)))
    t = int(at(10, 0) * 1000) - 80
    frame = [{"ev": "T", "sym": s, "p": 500.0 + k, "s": 10, "t": t + k, "q": k, "c": [14]} for k, s in
             enumerate(("SPY", "NVDA", "NVDA", "SPY", "QQQ", "NVDA", "SPY"))]
    frame.append({"ev": "T", "sym": "SPY", "s": 10, "t": t})
    asyncio.run(live_feed._handle(json.dumps(frame), Cache(), {"SPY", "QQQ", "NVDA"}))
    asyncio.run(live_feed._handle("not json", Cache(), {"SPY", "QQQ", "NVDA"}))
    return log


@pytest.mark.parametrize("spy_on_hub", [False, True])
def test_the_paper_lanes_hub_and_the_quotes_see_the_same_prints_in_the_same_order(monkeypatch, spy_on_hub):
    def boom(e, now):
        raise RuntimeError("header")
    with blocked(monkeypatch):
        off = through_the_socket(monkeypatch, None, spy_on_hub=spy_on_hub)
        assert [x[1] for x in off if x[0] == "hub"] == (["SPY", "NVDA", "NVDA", "SPY", "NVDA", "SPY"] if spy_on_hub else ["NVDA"] * 3)
        assert all(list(p) == HUB_KEYS for who, _s, p in off if who == "hub") and len([1 for x in off if x[0] == "cache"]) == 7
        assert through_the_socket(monkeypatch, boom, spy_on_hub=spy_on_hub) == off
        assert through_the_socket(monkeypatch, II.on_trade, spy_on_hub=spy_on_hub) == off
        on = through_the_socket(monkeypatch, "on", spy_on_hub=spy_on_hub)
        assert [x for x in on if x[0] != "index"] == off
        index = [x[1] for x in on if x[0] == "index"]
        assert index == ["SPY", "SPY", "QQQ", "SPY", "SPY", None] and "NVDA" not in index        # the last two: no price, no JSON
        first = [x[0] for x in on[:4 if spy_on_hub else 3]]
        assert first == (["hub"] if spy_on_hub else []) + ["cache", "acc", "index"]               # last, after everyone else


def test_NEGATIVE_a_repair_reaches_no_hub_listener_and_no_quote(tuesday, monkeypatch):
    monkeypatch.setattr(live_feed, "_listeners", [_refuse])
    monkeypatch.setattr(live_hub, "on_print", _refuse)
    monkeypatch.setattr("events.publish_throttled", _refuse)
    tuesday.up = [(at(10, 2, 17), at(20, 0))]
    tuesday.play(at(10, 2, 17), at(10, 6))
    assert tuesday.reads() == ["10:03:30"] and tuesday.row()["vwap"]["state"] == "live"
    assert {type_ for _t, type_, _p in tuesday.events} == {"index.intraday"}


@pytest.mark.parametrize("bad", [{"sym": []}, {"sym": ["SPY"]}, {"sym": {}}, {"sym": 7}])
def test_NEGATIVE_a_priceless_print_with_a_broken_symbol_is_still_skipped(monkeypatch, bad):
    monkeypatch.setattr(live_feed, "_index_listener", _refuse)
    asyncio.run(live_feed._handle(json.dumps([{"ev": "T", **bad}]), None, {"SPY"}))


def test_the_cost_of_a_print(tuesday, monkeypatch):
    """Printed, not asserted (spec §1.5)."""
    tuesday.play(at(15, 30), at(15, 32))
    base, now = int(at(15, 32) * 1000), at(15, 32, 30)
    batch = [{"ev": "T", "sym": "SPY", "q": 10 ** 6 + k, "p": 505.0 + k % 9 / 100, "s": 100, "t": base + k, "c": [14, 37]} for k in range(20000)]
    t0 = time.perf_counter()
    for k, e in enumerate(batch):
        II.on_trade(e, now + k / 3311)                                # the busiest second seen, sustained
    each = 1e6 * (time.perf_counter() - t0) / len(batch)
    t0 = time.perf_counter()
    for _ in range(200):
        II._tick(now + 7)
    print(f"\non_trade {each:.2f} us a print; one tick {1e3 * (time.perf_counter() - t0) / 200:.2f} ms")
    assert II._S.syms["SPY"].check["lost"] == 0


# ── 7. the api without it (R8), the module and the route ─────────────────────────────────────────────────────────
def _lifespan(monkeypatch, seen):
    """main.py's own `lifespan`, compiled out of the source with its neighbours stubbed."""
    async def forever(*a, **k):
        await asyncio.Event().wait()

    async def nothing(*a, **k):
        return 0

    async def consumer(cache, tracked, *a):
        seen["tracked"] = set(tracked)
        seen["listener"] = seen.get("set")
        await forever()
    feed = NS(enabled=lambda: True, set_views=lambda *a: None, INDEX_SYMBOLS=live_feed.INDEX_SYMBOLS, MASSIVE_WS_URL="x",
              set_index_listener=lambda fn: seen.update(set=fn), massive_ws_consumer=consumer, massive_snapshot_poller=forever)
    monkeypatch.setitem(sys.modules, "live_hub", NS(run=forever, watched=set))
    monkeypatch.setitem(sys.modules, "push", NS(mac_stream=NS(start_drain_task=lambda: None)))
    fn = next(n for n in TREE.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "lifespan")
    ns = {"asyncio": asyncio, "asynccontextmanager": contextlib.asynccontextmanager, "log": logging.getLogger("t"), "FastAPI": object,
          "cache": NS(hydrate_from_mongo=nothing, persist_drain=forever, flush_persist=nothing), "subscribe_symbols": nothing,
          "DEFAULT_SYMBOLS": ["NVDA"], "live_feed": feed, "tracked_symbols": {"NVDA"}, "_ws_subscribe_queue": None,
          "_ws_q_subscribe_queue": None, "_accumulation_focus_refresher": forever, "_compute_focus_symbols": list,
          "accumulation": NS(tracker=NS(set_focus=lambda s: [], focus=[]))}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "main.py", "exec"), ns)
    return ns["lifespan"]


@pytest.mark.parametrize("fault", [None, "import", "listener", "task"])
def test_R8_the_api_starts_and_quotes_flow_whatever_the_header_read_does(monkeypatch, fault):
    seen = {}

    async def dies():
        raise RuntimeError("task")

    async def go():
        life = _lifespan(monkeypatch, seen)
        if fault == "import":
            monkeypatch.setitem(sys.modules, "supply_demand.index_intraday", None)
            monkeypatch.delattr("supply_demand.index_intraday")
        elif fault == "listener":
            monkeypatch.delattr(II, "on_trade")
        elif fault == "task":
            monkeypatch.setattr(II, "run", dies)
        async with life(None):
            for _ in range(3):
                await asyncio.sleep(0)
            assert seen["tracked"] == {"NVDA", "SPY", "QQQ"}          # subscribed in the first frame, no one-shot call
        pubs = []
        monkeypatch.setattr("events.publish_throttled", lambda type_, key, payload, **k: pubs.append((type_, key, payload["price"])))
        cache = QC._ns(QC._Coll())["QuoteCache"]()
        raw = [{"ev": "T", "sym": s, "p": 500.0, "s": 1, "t": int(at(10, 0) * 1000), "c": [14]} for s in ("SPY", "NVDA")]
        await live_feed._handle(json.dumps(raw), cache, {"SPY", "NVDA"})
        assert pubs == [("quote.update", "SPY", 500.0), ("quote.update", "NVDA", 500.0)]
        assert set(IH.seed(datetime.fromtimestamp(at(10, 0), ET), reader=lambda s: {})["rows"]) == {"SPY", "QQQ"}
    with blocked(monkeypatch):
        asyncio.run(go())
    assert ("listener" in seen and seen["listener"] is not None) == (fault in (None, "task"))


def test_the_task_survives_a_fault_in_a_tick(monkeypatch):
    ticks = []

    async def stop(_sec):
        if len(ticks) >= 3:
            raise asyncio.CancelledError
    monkeypatch.setattr(II, "_load_engines", lambda: 1 / 0)
    monkeypatch.setattr(II, "_tick", lambda now: ticks.append(now) or 1 / 0)

    async def go():
        monkeypatch.setattr(II, "asyncio", NS(to_thread=asyncio.to_thread, sleep=stop, create_task=asyncio.create_task))
        with pytest.raises(asyncio.CancelledError):
            await II.run()
    asyncio.run(go())
    assert len(ticks) == 3


def test_source_pins():
    src = Path(II.__file__).read_text()
    tree = ast.parse(src)
    froms = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    names = ({n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
             | {a.name for n in froms for a in n.names})
    assert not names & {"load_intraday", "_mongo_put_day", "_mongo_get_day", "MongoClient", "find", "find_one", "update_one", "replace_one",
                        "insert", "insert_one", "insert_many", "bulk_write", "delete_one", "delete_many", "ema_reads", "requests", "httpx",
                        "urlopen", "on_print", "publish_throttled", "bulk_snapshot", "add_listener", "watch", "feed_state", "_link"}
    assert not [n.module for n in froms if (n.module or "").startswith(("sepa", "trading", "push"))]
    assert src.count("_fetch_massive_minute(") == 1 and "authed_since()" in src
    for name in ("PASS_CADENCE_SEC", "BAR_SETTLE_SEC", "BAR_CLOCK_LATE_MAX_SEC", "HUB_POLL_SEC", "STALE_PRINT_SEC", "from_closes",
                 "resample_ohlcv", "session_vwap"):
        assert name in src
    top = {(n.module if isinstance(n, ast.ImportFrom) else n.names[0].name) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))}
    assert top == {"__future__", "asyncio", "logging", "math", "time", "datetime", "types", "typing", "daytrading",
                   "supply_demand.index_header", "supply_demand.index_zones"}
    writes = [n for n in ast.walk(tree) if isinstance(n, (ast.Assign, ast.AugAssign)) and "live_feed" in ast.dump(n)
              and not (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "link")]
    assert not writes                                                 # the socket's own state is only read


def test_the_route_runs_on_the_loop_right_after_its_sibling():
    funcs = [n for n in TREE.body if isinstance(n, ast.AsyncFunctionDef)]
    i = next(i for i, n in enumerate(funcs) if n.name == "market_index_intraday_get")
    src = ast.get_source_segment(MAIN_SRC, funcs[i])
    assert funcs[i - 1].name == "market_index_ema_get" and not funcs[i].args.args
    assert MAIN_SRC.count('@app.get("/market/index-intraday")') == 1
    assert "_scrub_nan(index_intraday.read())" in src and "to_thread" not in src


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
