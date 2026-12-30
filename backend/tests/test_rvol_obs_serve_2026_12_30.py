"""rvol_obs.read / sources / serve and the BNF + Oversold routes (2026-12-30) — spec_rvol A2.

Every board payload is built by the board's OWN engine from synthetic frames; the stored collections are an in-memory
stand-in behind the app's own readers. No Mongo, no network, invented symbols only.
Fixture (shared with the frontend): tests/fixtures/rvol_obs_served_2026_12_30.json — rewrite with RVOL_FIXTURE_WRITE=1.
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
import re
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from chart_maps import bnf_dip_tab as BT
from chart_maps import bnf_universe as BU
from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT
from mcp_rs import bars_ro as BR
from rvol_obs import constants as C
from rvol_obs import engine as EN
from rvol_obs import read as RR
from rvol_obs import serve as SV
from rvol_obs import sources as SRC
from sepa import prices
from supply_demand.timeframes import HALF_DAYS
from tests.test_bnf_dip_2026_12_10 import _build as bnf_build, _client, _scan, _strings
from tests.test_oversold_tab_2026_12_09 import _build as os_build, _scan as os_scan, _seed as os_seed, fall

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "rvol_obs_served_2026_12_30.json"
SESSION, AS_OF, PRIOR = date(2026, 12, 30), date(2026, 12, 29), date(2026, 12, 28)
NOW = datetime(2026, 12, 30, 12, 0, tzinfo=BR.ET)
STAMP = "2026-12-30T00:25:00-05:00"
V0 = 1_000_000.0
BLOCK_KEYS = {"status", "v", "board", "as_of", "prior_as_of", "vol_n", "threshold", "columns", "counts", "crossed_text",
              "settle_text", "crossed", "acceleration", "intraday", "events", "lines", "reads"}
READ_KEYS = {"state", "reason", "text", "bars", "bars_need", "as_of", "written_at", "settled", "asof_text", "rvol",
             "prior_as_of", "prior_rvol", "prior_reason", "delta", "above", "crossed", "mark_text", "accelerated",
             "volume", "dollar_turnover", "float_turnover_pct", "float_as_of", "chg_pct", "close_loc_pct",
             "close_vs_open", "context", "context_text", "context_reason", "half_day", "half_text", "window",
             "minute_days", "minute_text", "title"}
COUNT_KEYS = {"listed", "read", "unavailable", "settled", "prior_unavailable", "above", "crossed", "half_day_prior",
              "by_reason"}
BANNED = re.compile("|".join(["b" + "ounc", "fake", "rebound", "poised", "predict", "expected to", "likely to",
                              "institutional", r"\bedge\b"]), re.I)


# ---------------------------------------------------------------------------
# the stored world
# ---------------------------------------------------------------------------
def _match(doc, q):
    for k, want in q.items():
        have = doc.get(k)
        if isinstance(want, dict):
            for op, v in want.items():
                ok = {"$in": lambda: have in v, "$gte": lambda: have is not None and have >= v,
                      "$lt": lambda: have is not None and have < v}[op]()
                if not ok:
                    return False
        elif have != want:
            return False
    return True


class Coll:
    """find / aggregate over a list of dicts; every call is logged on the world."""

    def __init__(self, world, name, docs=()):
        self.world, self.name, self.docs = world, name, list(docs)

    @property
    def database(self):
        return self.world

    def _log(self, op):
        self.world.calls.append((self.name, op))
        if self.name in self.world.down:
            raise RuntimeError(f"{self.name} down")

    def find(self, q=None, proj=None):
        self._log("find:" + ("cached_at" if proj and "cached_at" in proj else "bars" if self.name == "price_cache"
                             else "docs"))
        return [copy.deepcopy(d) for d in self.docs if _match(d, q or {})]

    def aggregate(self, pipe):
        self._log("aggregate")
        n = {}
        for d in self.docs:
            if _match(d, pipe[0]["$match"]):
                n[d["symbol"]] = n.get(d["symbol"], 0) + 1
        return [{"_id": k, "n": v} for k, v in n.items()]


class World(dict):
    def __init__(self):
        super().__init__()
        self.calls, self.down = [], set()
        for n in ("price_cache", "shares_cache", "intraday_cache", C.COLL):
            self[n] = Coll(self, n)

    def put(self, sym, df, saved, *, shares=None, shares_as_of=None, minutes=0, as_of=AS_OF):
        """One stored name. `saved` = the epoch the record was last written (or junk, on purpose)."""
        bars = [] if df is None else [dict(date=ts.isoformat(), **{k: row[k] for k in df.columns})
                                      for ts, row in df.iterrows()]
        pc = self["price_cache"]
        pc.docs = [d for d in pc.docs if d["symbol"] != sym]
        if df is not None:
            pc.docs.append({"symbol": sym, "cached_at": saved, "bars": bars})
        if shares:
            self["shares_cache"].docs.append({"_id": sym, "float_shares": shares, "as_of": shares_as_of})
        newest = BT.session_days(as_of, 30)[::-1]
        for d in EN.full_days(newest, HALF_DAYS, EN.vol_n())[0][::-1][:minutes]:
            self["intraday_cache"].docs.append({"symbol": sym, "date": d.isoformat(), "bars": []})
        return df

    def reads_of(self, kind):
        return self.calls.count(("price_cache", "find:" + kind))


def et(d, hh, mm=0):
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=BR.ET).timestamp()


AT_1630, AT_1026, NEXT_DAY = et(AS_OF, 16, 30), et(AS_OF, 10, 26), et(SESSION, 9)


def mk(edits=None, *, n=60, base=100.0, end=AS_OF, dates=None, hour=0):
    """n flat bars at `base` with V0 volume; `edits` = {position: (open, high, low, close, volume)}."""
    rows = [(base, base * 1.01, base * 0.99, base, V0)] * n
    for i, r in (edits or {}).items():
        rows[i] = r
    o, h, lo, c, v = zip(*rows)
    idx = pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=hour) for d in (dates or BT.session_days(end, n))])
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "volume": v}, index=idx).astype(float)


@pytest.fixture
def world(monkeypatch):
    """The stored world, clean read state, and an event loop: on Python 3.9 `asyncio.run` in an earlier test file leaves
    none, and a module the Oversold build imports makes a semaphore at import."""
    try:
        asyncio.get_event_loop()
        made = None
    except RuntimeError:
        made = asyncio.new_event_loop()
        asyncio.set_event_loop(made)
    yield _world(monkeypatch)
    if made is not None:
        asyncio.set_event_loop(None)
        made.close()


def _world(monkeypatch):
    w = World()
    monkeypatch.setattr(prices, "_get_mongo", lambda: w["price_cache"])
    monkeypatch.setattr(BU, "_client", lambda: None)
    monkeypatch.setattr(BU, "_db", lambda client: w)
    reset(monkeypatch)
    return w


def reset(monkeypatch):
    for k in ("_memo", "_jobs", "_failed"):
        monkeypatch.setattr(SV, k, {})
    monkeypatch.setattr(SV, "READ_WAIT_SEC", 30)          # a loaded machine is not a fault; the fault tests set their own


def bnf_frames():
    """BNF rows of every kind. The last close is far under the average (a dip) unless the name recovered."""
    days = BT.session_days(AS_OF, 61)
    return {
        "SIGHI": (mk({-1: (71, 71.7, 61.7, 70, 3 * V0)}), AT_1630),                        # signal, closed near the high
        "SIGHJ": (mk({-1: (71, 71.7, 61.7, 70, 2.4 * V0)}), AT_1630),
        "WLOW": (mk({-1: (80, 81, 69, 70, 2.5 * V0)}), NEXT_DAY),                          # settled, near the low
        "WMISS": (mk({-1: (70, 75, 65, 70, 2.4 * V0)}, dates=days[:-2] + days[-1:]), AT_1630),
        "WPART": (mk({-1: (72, 73, 69, 70, 5 * V0)}), AT_1026),                            # half an hour of a loud day
        "WQUIET": (mk({-1: (70, 75, 65, 70, 0.5 * V0)}), NEXT_DAY),
        "RUP": (mk({-3: (70, 71, 69, 70, V0), -1: (100, 104, 99, 103.9, 2 * V0)}), AT_1630),
        "RSTILL": (mk({-3: (70, 71, 69, 70, V0), -2: (100, 101, 99, 100, 3 * V0), -1: (100, 101, 99, 100, 6 * V0)}),
                   AT_1630),
    }


def put_all(w, frames, **kw):
    for i, (s, (df, saved)) in enumerate(frames.items()):
        w.put(s, df, saved, minutes=(3 * i) % 21, **kw)
    return {s: df for s, (df, _) in frames.items()}


def bnf_payload(w, frames=None, *, stamp=STAMP, session=SESSION):
    frames = put_all(w, frames if frames is not None else bnf_frames())
    entry = bnf_build(_scan(list(frames)), frames, session=session)
    return dict(BT.view(entry), built_at=stamp)


def os_frames():
    def f(edit=None, volume=V0):
        c = fall()
        df = pd.DataFrame({"open": c, "high": [x * 1.01 for x in c], "low": [x * 0.99 for x in c], "close": c,
                           "volume": [volume] * len(c)},
                          index=pd.DatetimeIndex([pd.Timestamp(d) for d in BT.session_days(AS_OF, len(c))]))
        if edit:
            prev = float(df["close"].iloc[-2])
            df.iloc[-1] = [x * prev for x in edit[:4]] + [edit[4]]
        return df
    return {"OUPLOW": (f((1.04, 1.05, 1.00, 1.005, 2.2 * V0)), AT_1630), "OQUIET": (f(), AT_1630),
            "LTONLY": (f((1.0, 1.0, 0.9, 0.91, 4 * V0)), AT_1630), "ETFX": (f(), NEXT_DAY)}


def os_entry(w):
    frames = put_all(w, os_frames())
    return os_build(os_scan([{"symbol": "OUPLOW"}, {"symbol": "OQUIET"}, {"symbol": "ETFX", "is_etf": True}]), frames,
                    seed=os_seed([("k", "My names", ["LTONLY"])]), session=SESSION, today=SESSION)


def os_payload(entry, **view):
    return dict(OT.view(entry, **view), built_at=STAMP)


def syms(p):
    return [r["symbol"] for r in p["rows"]]


def block(p):
    b = p["rvol"]
    assert b["status"] == "ready", b
    return b


# ---------------------------------------------------------------------------
# the shape
# ---------------------------------------------------------------------------
def check_shape(b):
    assert set(b) == BLOCK_KEYS and set(b["counts"]) == COUNT_KEYS
    for s, r in b["reads"].items():
        assert set(r) == READ_KEYS, (s, set(r) ^ READ_KEYS)
        assert set(r["half_day"]) == {"now", "prior"} and set(r["window"]) == {"missing", "half_days"}
    json.dumps(b, allow_nan=False)
    for s in _strings(b):
        assert not BANNED.search(s), s
        assert "NaN" not in s and "None" not in s and "nan" not in s
    n = b["counts"]
    assert n["read"] + n["unavailable"] == n["listed"] == len(b["reads"])
    assert sum(n["by_reason"].values()) == n["unavailable"]


def test_the_bnf_block(world):
    p = bnf_payload(world)
    assert {r["section"] for r in p["rows"]} == set(BT.DISPLAY_SECTIONS)
    b = block(SV.attach("bnf_dip", p))
    check_shape(b)
    assert (b["board"], b["as_of"], b["prior_as_of"], b["vol_n"], b["threshold"]) == (
        "bnf_dip", "2026-12-29", "2026-12-28", 20, 2.0)
    assert b["columns"] == {"rvol": "Rel. volume 12-28 → 12-29", "turnover": "$ traded 12-29",
                            "context": "Volume context", "base": "Same-time base"}
    assert set(b["reads"]) == set(syms(p))
    assert b["crossed"] == [
        {"section": "signal", "groups": [{"context": "down_high", "label": "down day, closed near the high",
                                          "symbols": ["SIGHI", "SIGHJ"]}]},                 # louder first
        {"section": "watch", "groups": [{"context": "down_low", "label": "down day, closed near the low",
                                         "symbols": ["WLOW"]}]},
        {"section": "recovered", "groups": [{"context": "up_high", "label": "up day, closed near the high",
                                             "symbols": ["RUP"]}]}]
    assert b["counts"] == {"listed": 8, "read": 7, "unavailable": 1, "settled": 2, "prior_unavailable": 1, "above": 6,
                           "crossed": 4, "half_day_prior": 0, "by_reason": {"partial_bar": 1}}
    r = b["reads"]
    assert (r["RUP"]["mark_text"], r["RSTILL"]["mark_text"], r["WMISS"]["mark_text"], r["WQUIET"]["mark_text"]) == (
        "crossed 2×", "still 2× or more", "2× or more", None)
    assert r["RSTILL"]["context"] == "mixed" == r["RSTILL"]["context_text"]
    assert r["WMISS"]["prior_reason"] == "prior_missing" and r["WMISS"]["context_text"] == "unavailable"
    assert b["acceleration"] == {"state": "off", "threshold": None} and b["events"] == SV.OFF
    assert b["intraday"]["state"] == "unavailable" and b["intraday"]["need"] == 20
    assert b["intraday"]["text"].endswith("0 of 8 names have all 20 sessions stored.")


def test_the_words_of_the_hover(world):
    fr = bnf_frames()
    w = world
    w.put("SIGHI", fr["SIGHI"][0], AT_1630, shares=2e8, shares_as_of=datetime(2026, 12, 20, 12).timestamp(), minutes=7)
    for s in ("WLOW", "WMISS", "WPART"):
        w.put(s, *fr[s], minutes=20 if s == "WLOW" else 3)
    frames = {s: fr[s][0] for s in ("SIGHI", "WLOW", "WMISS", "WPART")}
    p = dict(BT.view(bnf_build(_scan(list(frames)), frames, session=SESSION)), built_at=STAMP)
    b = block(SV.attach("bnf_dip", p))
    r = b["reads"]
    assert r["SIGHI"]["title"] == (
        "12-29: 3,000,000 shares, 3.00× the average of the 20 sessions before it. Saved 16:30 ET, not final. "
        "12-28: 1.00×. $210,000,000 traded (close × volume), 1.50% of the stored float (2026-12-20). Close at 83% of the "
        "day's range, -30.00% against the prior close, under the open. Same-time comparison: unavailable, 7 of 20 "
        "sessions stored.")
    assert r["WLOW"]["title"].endswith(
        "12-28: 1.00×. $175,000,000 traded (close × volume). Float turnover unavailable: no stored float. Close at 8.3% of "
        "the day's range, -30.00% against the prior close, under the open. Same-time comparison: unavailable, 20 of 20 "
        "sessions stored, no live minute bars.")
    assert "Saved" not in r["WLOW"]["title"] and r["WLOW"]["asof_text"] is None and r["WLOW"]["settled"] is True
    assert r["WMISS"]["title"] == (
        "12-29: 2,400,000 shares, 2.40× the average of the 20 sessions before it. Saved 16:30 ET, not final. "
        "12-28: unavailable, no bar on that session. 1 of those 20 sessions has no bar, so the average reaches further "
        "back. $168,000,000 traded (close × volume). Float turnover unavailable: no stored float. Same-time comparison: "
        "unavailable, 3 of 20 sessions stored.")
    assert r["WPART"]["title"] == ("Relative volume unavailable: the 12-29 bar was saved at 10:26 ET, before the close. "
                                   "Same-time comparison: unavailable, 3 of 20 sessions stored.")
    assert b["intraday"]["text"].endswith("1 of 4 names has all 20 sessions stored.") and b["intraday"]["full"] == 1


def test_the_lines(world, monkeypatch):
    b = block(SV.attach("bnf_dip", bnf_payload(world)))
    lines = b["lines"]
    assert lines[0].startswith("Relative volume = a completed session's volume ÷ the average of the 20 sessions before it")
    assert "2× is the BNF tab's own volume line, a Cheetah default." in lines[1]
    assert "top 40%" in lines[2] and "bottom 40%" in lines[2] and "Reversal or selling context" in lines[2]
    assert "1 of the 8 names could not be read: 1 whose last bar was saved before the close." in lines
    assert "The average includes 1 half day, as on the BNF tab." in lines
    assert "Acceleration: off. No level is set." in lines and "Observation log: off." in lines
    assert "Unmeasured" in lines[-1] and "No push, no order." in lines[-1]
    # NEGATIVE: nothing unread, no half day in the window -> neither line
    SV._memo.clear()
    end = date(2026, 11, 25)
    fr = {"WX": (mk({-1: (72, 73, 69, 70, V0)}, end=end), et(end, 16, 30))}
    quiet = block(SV.attach("bnf_dip", bnf_payload(world, fr, session=date(2026, 11, 27))))
    assert not [ln for ln in quiet["lines"] if "could not be read" in ln or "half day" in ln]
    assert quiet["crossed"] == [] and quiet["crossed_text"] is None


def test_an_acceleration_level_is_named_once_set(world, monkeypatch):
    monkeypatch.setattr(C, "ACCEL_DELTA_MIN", 1.25)
    b = block(SV.attach("bnf_dip", bnf_payload(world)))
    assert b["acceleration"] == {"state": "on", "threshold": 1.25}
    assert [ln for ln in b["lines"] if ln.startswith("Acceleration: on.") and "1.25" in ln]
    assert b["reads"]["SIGHI"]["accelerated"] is True and b["reads"]["WMISS"]["accelerated"] is None


# ---------------------------------------------------------------------------
# how finished the bar is
# ---------------------------------------------------------------------------
def test_a_partial_bar_is_refused_and_never_crossed(world):
    b = block(SV.attach("bnf_dip", bnf_payload(world)))
    r = b["reads"]["WPART"]
    assert r["reason"] == "partial_bar" and r["text"] == "unavailable · bar saved 10:26" and r["rvol"] is None
    assert r["written_at"] == "2026-12-29T10:26" and b["counts"]["by_reason"] == {"partial_bar": 1}
    assert "WPART" not in json.dumps(b["crossed"])


def test_not_final_words_follow_the_save_time(world):
    p = bnf_payload(world)
    b = block(SV.attach("bnf_dip", p))
    assert b["reads"]["SIGHI"]["asof_text"] == "as of 16:30, not final"
    assert b["crossed_text"] == "Crossed 2× on the 12-29 close, not final"
    assert b["settle_text"] == ("12-29 volume is not final for 5 of the 7 names read. It is corrected at the next day's "
                                "price update.")
    # NEGATIVE: every record saved on a later day -> no such words anywhere
    SV._memo.clear()
    done = {s: (df, NEXT_DAY) for s, (df, _) in bnf_frames().items()}
    b = block(SV.attach("bnf_dip", bnf_payload(world, done)))
    assert b["crossed_text"] == "Crossed 2× on the 12-29 close" and b["settle_text"] is None
    assert "not final" not in json.dumps(b, ensure_ascii=False) and b["counts"]["settled"] == b["counts"]["read"] == 8


@pytest.mark.parametrize("junk", [0, None, "x", float("nan"), -3, 1.7e15])
def test_NEGATIVE_a_bad_save_time_is_undated_never_fine(world, junk):
    fr = {"WX": (mk({-1: (72, 73, 69, 70, 3 * V0)}), junk), "WY": (mk({-1: (72, 73, 69, 70, V0)}), AT_1630)}
    r = block(SV.attach("bnf_dip", bnf_payload(world, fr)))["reads"]
    assert r["WX"]["reason"] == "undated" and r["WX"]["text"] == "unavailable" and r["WX"]["written_at"] is None
    assert "waiting for a refetch" in r["WX"]["title"] and r["WY"]["state"] == "ok"


def test_NEGATIVE_unreadable_save_times_make_every_row_undated_and_are_not_kept(world, monkeypatch):
    p = bnf_payload(world)
    real = SRC.written
    monkeypatch.setattr(SRC, "written", lambda s: {})
    b = block(SV.attach("bnf_dip", p))
    assert b["counts"]["by_reason"] == {"undated": 8} and b["counts"]["read"] == 0
    monkeypatch.setattr(SRC, "written", real)
    n = len(world.calls)
    assert SV.attach("bnf_dip", p)["rvol"] == dict(ERR, board="bnf_dip") and len(world.calls) == n and SV._memo == {}
    _clock(monkeypatch, time.time() + FAL.FAIL_RETRY_SEC)
    assert block(SV.attach("bnf_dip", p))["counts"]["read"] == 7                          # read again after the window


def test_a_save_landing_between_the_two_reads_never_finishes_a_partial_bar(world, monkeypatch):
    p = bnf_payload(world)
    order = []
    real_w, real_f = SRC.written, SRC.frames

    def _written(s):
        order.append("written")
        out = real_w(s)
        world.put("WPART", bnf_frames()["WPART"][0], AT_1630)                    # the 16:30 save lands right here
        return out

    def _frames(board, s):
        order.append("frames")
        return real_f(board, s)
    monkeypatch.setattr(SRC, "written", _written)
    monkeypatch.setattr(SRC, "frames", _frames)
    b = block(SV.attach("bnf_dip", p))
    assert order == ["written", "frames"] and b["reads"]["WPART"]["reason"] == "partial_bar"


def test_a_half_day_close_is_13_00(world):
    half = date(2026, 12, 24)
    for saved, want in ((et(half, 12, 59), "unavailable"), (et(half, 13, 5), "ok")):
        r = RR.read_frame(mk(end=half), written_epoch=saved, cut=date(2026, 12, 28), as_of=half,
                          days=RR.prior_days(half), half_days=frozenset(HALF_DAYS))
        assert r["state"] == want
    assert r["half_day"] == {"now": True, "prior": False} and r["half_text"] == "12-24 was a half day"
    assert r["asof_text"] == "as of 13:05, not final"


# ---------------------------------------------------------------------------
# one frame: dates, the session's own bar, jumps
# ---------------------------------------------------------------------------
def rd(df, saved=AT_1630, **kw):
    a = dict(written_epoch=saved, cut=SESSION, as_of=AS_OF, days=RR.prior_days(AS_OF), half_days=frozenset(HALF_DAYS))
    a.update(kw)
    return RR.finish(RR.read_frame(df, **a), 5, 20)


def test_todays_bar_is_never_read_and_a_02_00_stamp_keeps_its_date():
    today = mk({-1: (100, 101, 99, 100, 9 * V0)}, end=SESSION, n=61)
    r = rd(today, saved=et(SESSION, 11))
    assert r["as_of"] == "2026-12-29" and r["rvol"] == 1.0 and r["settled"] is True and r["bars"] == 60
    two = rd(mk({-1: (100, 101, 99, 100, 3 * V0)}, hour=2))
    assert two["state"] == "ok" and two["rvol"] == 3.0 and two["prior_reason"] is None and two["window"]["missing"] == 0


def test_a_scale_jump_inside_the_window_blanks_the_read_an_older_one_does_not():
    assert FAL.GLITCH_RATIO < 6
    for back, want in ((21, "scale_jump"), (22, None), (40, None)):
        f = mk(n=80)
        f.iloc[-back:, :4] = f.iloc[-back:, :4] * 6
        r = rd(f)
        assert r["reason"] == want, back
    f = mk()
    f.iloc[-3:, :4] = f.iloc[-3:, :4] / 6
    r = rd(f)
    assert r["text"] == "unavailable" and "in one session" in r["title"]


def test_NEGATIVE_no_volume_bad_average_stale_and_short_words():
    f = mk()
    f.iloc[-1, 4] = 0.0
    assert "no volume on the 12-29 bar" in rd(f)["title"] and rd(f)["text"] == "unavailable"
    f = mk()
    f.iloc[-5, 4] = float("nan")
    assert "a volume is missing in the 20 sessions before it" in rd(f)["title"]
    old = rd(mk(end=date(2026, 12, 4)), saved=et(date(2026, 12, 4), 16, 30))
    assert old["text"] == "unavailable · last bar 12-04" and "is 12-04, not 12-29" in old["title"]
    assert rd(mk(n=18))["text"] == "unavailable · 18 of 21 bars" and rd(None)["text"] == "unavailable · 0 of 21 bars"
    assert "21 of 22 bars stored" in rd(mk(n=21))["title"]
    for r in (rd(f), old, rd(None)):
        assert r["volume"] is None and r["delta"] is None and r["dollar_turnover"] is None and r["context"] is None


def test_the_minute_base_words():
    raw = RR.read_frame(mk(), written_epoch=AT_1630, cut=SESSION, as_of=AS_OF, days=RR.prior_days(AS_OF),
                        half_days=frozenset())
    assert RR.finish(raw, None, 20)["minute_text"] == "unavailable"
    assert RR.finish(raw, None, 20)["title"].endswith("Same-time comparison: unavailable.")
    assert RR.finish(raw, 0, 20)["minute_text"] == "0 of 20"
    assert set(RR.finish(raw, 0, 20)) == READ_KEYS and "_raw" in raw


# ---------------------------------------------------------------------------
# sources
# ---------------------------------------------------------------------------
def test_sources_read_stored_documents(world):
    world.put("AA", mk(), AT_1630, shares=5e6, shares_as_of=et(PRIOR, 12), minutes=4)
    world.put("BB", None, None)
    assert SRC.written(["aa", "BB", "AA", ""]) == {"AA": AT_1630}
    assert set(SRC.frames("oversold", ["AA", "BB"])) == {"AA"} == set(SRC.frames("bnf_dip", ["AA", "BB"]))
    assert SRC.floats(["AA", "BB"]) == {"AA": {"shares": 5e6, "as_of": "2026-12-28"}}
    days = EN.full_days(BT.session_days(AS_OF, 30)[::-1], HALF_DAYS, 20)[0]
    assert SRC.minute_days(["AA", "BB"], days) == {"AA": 4} and SRC.minute_days(["AA"], days[-2:]) == {"AA": 2}
    assert SRC.db() is world


def test_NEGATIVE_sources_never_turn_a_fault_into_a_number(world, monkeypatch):
    for bad in (0, -1, None, "x", float("nan")):
        world["shares_cache"].docs = [{"_id": "AA", "float_shares": bad, "as_of": 1}]
        assert SRC.floats(["AA"]) == {}
    world.down |= {"shares_cache", "intraday_cache", "price_cache"}
    assert SRC.floats(["AA"]) == {} and SRC.minute_days(["AA"], [AS_OF]) is None and SRC.written(["AA"]) == {}
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    assert SRC.db() is None and SRC.minute_days(["AA"], [AS_OF]) is None and SRC.floats(["AA"]) == {}


def test_NEGATIVE_unreadable_minute_days_are_unavailable_not_zero(world):
    p = bnf_payload(world)
    world.down.add("intraday_cache")
    b = block(SV.attach("bnf_dip", p))
    assert all(r["minute_days"] is None and r["minute_text"] == "unavailable" for r in b["reads"].values())
    assert b["intraday"]["counted"] == 0 and "could not be read" in b["intraday"]["text"]
    assert "0 of 8" not in b["intraday"]["text"]


# ---------------------------------------------------------------------------
# the boards do not change
# ---------------------------------------------------------------------------
def test_bnf_reads_equal_the_tabs_vol_x_except_for_the_named_reasons(world):
    fr = bnf_frames()
    fr["WZERO"] = (mk({-1: (72, 73, 69, 70, 0.0)}), AT_1630)
    fr["WNOAV"] = (mk({-9: (100, 101, 99, 100, float("nan")), -1: (72, 73, 69, 70, V0)}), AT_1630)
    fr["WUND"] = (mk({-1: (72, 73, 69, 70, V0)}), 0)
    p = bnf_payload(world, fr)
    reads = block(SV.attach("bnf_dip", p))["reads"]
    differ = {}
    for row in p["rows"]:
        r = reads[row["symbol"]]
        if r["rvol"] != row["vol_x"]:
            differ[row["symbol"]] = r["reason"]
    assert differ == {"WPART": "partial_bar", "WZERO": "no_volume", "WUND": "undated"}
    assert reads["WNOAV"]["reason"] == "bad_average" and len(p["rows"]) == 11


def test_the_payload_is_never_mutated_reordered_or_dropped(world):
    p = bnf_payload(world)
    before = copy.deepcopy(p)
    out = SV.attach("bnf_dip", p)
    assert p == before and out is not p and out["rows"] is p["rows"]
    assert {k: v for k, v in out.items() if k != "rvol"} == before


def test_the_scan_buttons_changed_words_do_not_move(world):
    frames = put_all(world, bnf_frames())
    a, b = (bnf_build(_scan(list(frames)), frames, session=SESSION) for _ in range(2))
    plain = BT._delta(copy.deepcopy(a), copy.deepcopy(b))
    SV.attach("bnf_dip", dict(BT.view(a), built_at="1"))
    SV.attach("bnf_dip", dict(BT.view(b), built_at="2"))
    assert {k: v for k, v in BT._delta(a, b).items() if k != "prev_built_ts"} == {
        k: v for k, v in plain.items() if k != "prev_built_ts"}
    assert BT._delta(a, b)["changed"] == []


# ---------------------------------------------------------------------------
# privacy
# ---------------------------------------------------------------------------
def test_a_long_term_name_is_absent_from_the_public_block_and_present_in_the_owners(world):
    entry = os_entry(world)
    owner = block(SV.attach("oversold", os_payload(entry, include_long_term=True)))       # the owner warms the memo first
    assert "LTONLY" in owner["reads"] and "LTONLY" in json.dumps(owner["crossed"])
    p = os_payload(entry)
    pub = block(SV.attach("oversold", p))
    assert "LTONLY" not in json.dumps(pub, ensure_ascii=False) and set(pub["reads"]) == set(syms(p))
    assert pub["counts"]["listed"] == owner["counts"]["listed"] - 1
    SV._memo.clear()
    assert block(SV.attach("oversold", p)) == pub                                         # equals a build that never saw it
    check_shape(owner)
    check_shape(pub)


# ---------------------------------------------------------------------------
# the memo
# ---------------------------------------------------------------------------
def _clock(monkeypatch, t=1000.0):
    c = SimpleNamespace(t=t)
    monkeypatch.setattr(SV, "time", SimpleNamespace(time=lambda: c.t))
    return c


@pytest.mark.parametrize("board", ["bnf_dip", "oversold"])
def test_one_read_per_build_stamp_however_long_the_table_is_held(world, monkeypatch, board):
    c = _clock(monkeypatch)
    p = bnf_payload(world) if board == "bnf_dip" else os_payload(os_entry(world))
    first = SV.attach(board, p)
    assert SV.attach(board, p) == first and world.reads_of("bars") == 1
    c.t += 2 * FAL.MEMO_TTL_SEC
    assert SV.attach(board, p) == first and world.reads_of("bars") == 1
    SV.attach(board, dict(p, built_at="2026-12-30T09:00:00-05:00"))
    assert world.reads_of("bars") == 2 == world.reads_of("cached_at")


def test_the_etf_toggle_reads_only_the_new_names(world, monkeypatch):
    entry = os_entry(world)
    asked = []
    real = SRC.frames
    monkeypatch.setattr(SRC, "frames", lambda b, s: (asked.append(sorted(s)), real(b, s))[1])
    SV.attach("oversold", os_payload(entry))
    out = SV.attach("oversold", os_payload(entry, include_etfs=True))
    assert asked == [["OQUIET", "OUPLOW", "SOXL"], ["ETFX"]]
    assert set(block(out)["reads"]) == {"OQUIET", "OUPLOW", "SOXL", "ETFX"}
    SV.attach("oversold", os_payload(entry))
    assert len(asked) == 2


ERR = {"status": "error", "v": 1, "text": "Relative volume could not be read."}


def crowd(n, board, p):
    """n viewers at the same moment: [(answer, seconds)], and every one of them did answer."""
    gate, out = threading.Barrier(n), []

    def _go():
        gate.wait(5)
        t0 = time.perf_counter()
        a = SV.attach(board, p)
        out.append((a, time.perf_counter() - t0))
    ts = [threading.Thread(target=_go) for _ in range(n)]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    assert len(out) == n
    return out


def test_two_viewers_cause_one_read_and_the_second_never_waits(world, monkeypatch):
    p = bnf_payload(world)
    real, let_go, n = SRC.frames, threading.Event(), []

    def _slow(board, s):
        n.append(1)
        let_go.wait(5)
        return real(board, s)
    monkeypatch.setattr(SRC, "frames", _slow)
    first = []
    t = threading.Thread(target=lambda: first.append(SV.attach("bnf_dip", p)))
    t.start()
    while not n:
        time.sleep(0.005)
    assert SV.attach("bnf_dip", p) is p, "a viewer beside a running read gets the plain board at once"
    let_go.set()
    t.join(10)
    assert len(n) == 1 and first[0]["rvol"]["status"] == "ready" and SV.attach("bnf_dip", p) == first[0] and len(n) == 1


def test_NEGATIVE_five_viewers_on_a_failing_reader_all_answer_at_once(world, monkeypatch):
    p, n = bnf_payload(world), []

    def _fail(board, s):
        n.append(1)
        raise RuntimeError("mongo down")
    monkeypatch.setattr(SRC, "frames", _fail)
    for a, sec in crowd(5, "bnf_dip", p) + crowd(5, "bnf_dip", p):
        assert sec < 3 and a["rows"] == p["rows"] and a.get("rvol") in (None, dict(ERR, board="bnf_dip"))
    assert len(n) == 1, "one read per retry window"


def test_NEGATIVE_a_hung_reader_holds_nobody_and_recovers(world, monkeypatch):
    p, hang = bnf_payload(world), threading.Event()
    real, n = SRC.frames, []

    def _hung(board, s):
        n.append(1)
        hang.wait(10)
        raise RuntimeError("socket closed")
    monkeypatch.setattr(SRC, "frames", _hung)
    monkeypatch.setattr(SV, "READ_WAIT_SEC", 0.1)
    got = crowd(5, "bnf_dip", p)
    assert all(sec < 3 for _, sec in got) and sum(a is p for a, _ in got) == 4
    assert [a["rvol"] for a, _ in got if a is not p] == [dict(ERR, board="bnf_dip")]
    t0 = time.perf_counter()
    assert SV.attach("bnf_dip", p)["rvol"] == dict(ERR, board="bnf_dip") and time.perf_counter() - t0 < 1
    assert SV.attach("oversold", os_payload(os_entry(world)))["rvol"]["status"] == "error" and len(n) == 2
    # the window passes while the first find still hangs: a new read takes over and the old one can store nothing
    monkeypatch.setattr(SRC, "frames", real)
    monkeypatch.setattr(SV, "READ_WAIT_SEC", 5)
    _clock(monkeypatch, time.time() + FAL.FAIL_RETRY_SEC + 1)
    out = SV.attach("bnf_dip", p)
    assert out["rvol"]["status"] == "ready"
    hang.set()
    time.sleep(0.05)
    assert SV.attach("bnf_dip", p) == out and "bnf_dip" not in SV._failed


def test_a_late_answer_is_kept_and_ends_the_pause(world, monkeypatch):
    p, let_go, real = bnf_payload(world), threading.Event(), SRC.frames
    monkeypatch.setattr(SRC, "frames", lambda b, s: (let_go.wait(5), real(b, s))[1])
    monkeypatch.setattr(SV, "READ_WAIT_SEC", 0.05)
    assert SV.attach("bnf_dip", p)["rvol"]["status"] == "error"
    let_go.set()
    end = time.time() + 5
    while SV._jobs and time.time() < end:
        time.sleep(0.01)
    assert SV.attach("bnf_dip", p)["rvol"]["status"] == "ready"


def test_NEGATIVE_a_failed_read_is_not_kept_not_retried_inside_the_window_and_the_table_stands(world, monkeypatch):
    p, c = bnf_payload(world), _clock(monkeypatch)
    real, n = SRC.frames, []
    for bad in (lambda: {}, lambda: (_ for _ in ()).throw(RuntimeError("mongo down"))):
        monkeypatch.setattr(SRC, "frames", lambda b, s: (n.append(1), bad())[1])
        n.clear()
        for _ in range(3):
            out = SV.attach("bnf_dip", p)
            assert out["rvol"] == dict(ERR, board="bnf_dip") and out["rows"] == p["rows"] and SV._memo == {}
        assert len(n) == 1
        c.t += FAL.FAIL_RETRY_SEC - 1
        SV.attach("bnf_dip", p)
        assert len(n) == 1
        c.t += 1
    monkeypatch.setattr(SRC, "frames", real)
    assert SV.attach("bnf_dip", p)["rvol"]["status"] == "ready"


def test_the_waits_are_the_houses_own():
    from mcp_rs import db as MDB
    assert SV.FAIL_RETRY_SEC == FAL.FAIL_RETRY_SEC
    assert SV.READ_WAIT_SEC == MDB.CLIENT_KWARGS["serverSelectionTimeoutMS"] / 1000


def test_NEGATIVE_not_ready_gives_the_same_object_back(world):
    for p in ({"status": "warming", "rows": []}, {"status": "error", "rows": []}, {}):
        assert SV.attach("bnf_dip", p) is p and SV.attach("oversold", p) is p
    assert world.calls == []
    assert SV.attach("bnf_dip", dict(status="ready", rows=[{"symbol": "A"}]))["rvol"] == dict(ERR, board="bnf_dip")
    assert SV.attach("nope", {"status": "ready"})["rvol"]["status"] == "error"


def test_an_empty_board_is_ready_with_nothing_listed(world):
    p = dict(bnf_payload(world, {"FLAT": (mk(), AT_1630)}))
    assert p["rows"] == []
    b = block(SV.attach("bnf_dip", p))
    check_shape(b)
    assert b["reads"] == {} and b["crossed"] == [] and b["settle_text"] is None


# ---------------------------------------------------------------------------
# the observation log hook
# ---------------------------------------------------------------------------
def test_off_never_imports_the_log(world, monkeypatch):
    monkeypatch.delitem(sys.modules, "rvol_obs.log", raising=False)
    p = bnf_payload(world)
    for m in ("off", "live", None):
        monkeypatch.setattr(C, "MODE", m)
        SV._memo.clear()
        assert block(SV.attach("bnf_dip", p))["events"] == {"mode": "off", "state": "off", "items": []}
    assert "rvol_obs.log" not in sys.modules and not [c for c in world.calls if c[0] == C.COLL]


def test_NEGATIVE_shadow_with_the_log_missing_or_failing_leaves_the_block(world, monkeypatch):
    monkeypatch.setattr(C, "MODE", "shadow")
    monkeypatch.setitem(sys.modules, "rvol_obs.log", None)                               # import -> ImportError
    import rvol_obs
    monkeypatch.delattr(rvol_obs, "log", raising=False)
    b = block(SV.attach("bnf_dip", bnf_payload(world)))
    assert b["events"] == {"mode": "shadow", "state": "unreadable", "items": []} and b["counts"]["read"] == 7


def test_the_hook_hands_over_the_fresh_frames_once(world, monkeypatch):
    monkeypatch.setattr(C, "MODE", "shadow")
    seen = []
    import rvol_obs
    fake = SimpleNamespace(run=lambda board, **k: (seen.append((board, k)), {"mode": "shadow", "state": "ready",
                                                                            "items": []})[1])
    monkeypatch.setitem(sys.modules, "rvol_obs.log", fake)
    monkeypatch.setattr(rvol_obs, "log", fake, raising=False)
    p = bnf_payload(world)
    SV.attach("bnf_dip", p)
    SV.attach("bnf_dip", p)
    (b1, k1), (_, k2) = seen
    assert b1 == "bnf_dip" and set(k1) == {"as_of", "rows", "reads", "fresh"} and k1["as_of"] == AS_OF
    assert set(k1["fresh"]) == set(syms(p)) and k1["fresh"]["WPART"][1] == AT_1026 and k2["fresh"] == {}
    assert k1["rows"][0] == (p["rows"][0]["symbol"], p["rows"][0]["section"])


# ---------------------------------------------------------------------------
# the routes
# ---------------------------------------------------------------------------
def test_the_two_chart_maps_routes_carry_the_block(world, monkeypatch):
    from chart_maps import bnf_dip_scan as S
    from long_term_list import api as LTA
    p, entry = bnf_payload(world), None
    entry = os_entry(world)
    monkeypatch.setattr(S, "served", lambda **k: dict(p))
    monkeypatch.setattr(OT, "served", lambda *, include_etfs, include_long_term: os_payload(
        entry, include_etfs=include_etfs, include_long_term=include_long_term))
    monkeypatch.setattr(LTA, "_is_owner", lambda e: e == "owner@example.test")
    c = _client()
    r = c.get("/chart-maps/bnf-dip")
    assert r.status_code == 200 and r.json()["rvol"]["status"] == "ready" and len(r.json()["rows"]) == 8
    pub = c.get("/chart-maps/oversold")
    own = c.get("/chart-maps/oversold?etfs=1", headers={"X-User-Email": "owner@example.test"})
    assert "LTONLY" not in pub.text and "LTONLY" in own.json()["rvol"]["reads"] and "ETFX" in own.json()["rvol"]["reads"]
    # a read that raises: 200, the table intact, one error block
    SV._memo.clear()
    monkeypatch.setattr(SRC, "frames", lambda b, s: (_ for _ in ()).throw(RuntimeError("x")))
    for path, board in (("/chart-maps/bnf-dip", "bnf_dip"), ("/chart-maps/oversold", "oversold")):
        r = c.get(path)
        assert r.status_code == 200 and r.json()["rvol"] == dict(ERR, board=board) and r.json()["rows"]


# ---------------------------------------------------------------------------
# the served fixture (the frontend renders it through the real cells)
# ---------------------------------------------------------------------------
def _slim(p):
    keep = {k: p.get(k) for k in ("status", "session", "expected_as_of", "built_at")}
    return dict(keep, rows=[{k: r[k] for k in ("symbol", "section") if k in r} for r in p["rows"]], rvol=p["rvol"])


def _fixture(world):
    from tests.test_rvol_obs_growth_2026_12_30 import GROWTH_NOW, fixture_board
    bnf = SV.attach("bnf_dip", bnf_payload(world))
    entry = os_entry(world)
    over = SV.attach("oversold", os_payload(entry))
    grow = SV.attach("growth", fixture_board(world), now=GROWTH_NOW)
    return json.loads(json.dumps({"bnf_dip": _slim(bnf), "oversold": _slim(over), "growth": _slim(grow)},
                                 allow_nan=False))


def test_the_served_fixture(world):
    got = _fixture(world)
    if os.environ.get("RVOL_FIXTURE_WRITE") == "1":
        FIXTURE.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    want = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert got == want
    blocks = {k: v["rvol"] for k, v in got.items()}
    for b in blocks.values():
        check_shape(b)
    reads = [r for b in blocks.values() for r in b["reads"].values()]
    assert {r["context"] for r in reads} == set(C.CONTEXTS) | {None}
    assert "prior_missing" in {r["prior_reason"] for r in reads}
    assert {"partial_bar", "short", "stale_bars"} <= {r["reason"] for r in reads}
    assert {True, False} <= {r["settled"] for r in reads if r["state"] == "ok"}
    assert any(r["half_day"]["prior"] and r["crossed"] for r in blocks["growth"]["reads"].values())
    assert "LTONLY" not in FIXTURE.read_text(encoding="utf-8")
