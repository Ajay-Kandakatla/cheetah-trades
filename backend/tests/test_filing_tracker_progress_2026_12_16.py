"""📑 Filings tab — WP-B `filing_tracker.progress` (spec `filings` rev 2 §3.3, §4 WP-B).

Hermetic: posts come from a monkeypatched `P._posts`, bars from a fake `fetch`, failures from a fake `fetch_failed`,
the store is an in-memory stand-in. The real minute fetch, the real snapshot and Mongo are never reached. WP-A's
fixture is not imported.
"""
from __future__ import annotations

import ast
import copy
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from daytrading import data as DD
from filing_tracker import progress as P

BACKEND = Path(__file__).resolve().parents[1]
ET = P.ET


def et(y, mo, d, h=0, mi=0, s=0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=ET)


def ep(*a) -> float:
    return et(*a).timestamp()


# ───────────────────────────────────────────── fakes
def frame(bars) -> pd.DataFrame:
    """bars: [(et datetime of the bar START, close[, high, low[, session]])] -> the `_fetch_massive_minute` shape."""
    idx, rows = [], []
    for b in bars:
        start, c = b[0], b[1]
        h = b[2] if len(b) > 2 else c
        lo = b[3] if len(b) > 3 else c
        ts = pd.Timestamp(start).tz_convert("UTC").tz_localize(None)
        sess = b[4] if len(b) > 4 else DD._classify_session(ts)
        idx.append(ts)
        rows.append({"open": c, "high": h, "low": lo, "close": c, "volume": 100, "session": sess})
    df = pd.DataFrame(rows, index=pd.DatetimeIndex(idx, name="ts_utc"))
    return df


class FakeColl:
    def __init__(self, docs=None):
        self.docs = {d["_id"]: copy.deepcopy(d) for d in (docs or [])}
        self.writes = 0

    def find_one(self, q):
        d = self.docs.get(q.get("_id"))
        return copy.deepcopy(d) if d else None

    def find(self, q, proj=None):
        out = []
        for d in self.docs.values():
            ok = True
            for k, cond in q.items():
                if isinstance(cond, dict) and "$in" in cond:
                    ok = ok and d.get(k) in cond["$in"]
                else:
                    ok = ok and d.get(k) == cond
            if ok:
                out.append(copy.deepcopy(d))
        return out

    def replace_one(self, q, doc, upsert=False):
        self.writes += 1
        self.docs[q["_id"]] = copy.deepcopy(doc)

    def update_one(self, q, upd, upsert=False):
        self.writes += 1
        d = self.docs.setdefault(q["_id"], {"_id": q["_id"]})
        d.update(copy.deepcopy(upd.get("$set") or {}))


class FakeDB(dict):
    def __init__(self, docs=None):
        super().__init__()
        self[P.PROGRESS_COLL] = FakeColl(docs)

    @property
    def coll(self) -> FakeColl:
        return self[P.PROGRESS_COLL]


def post(mid, epoch, symbol=None, symbols=None, **kw):
    d = {"_id": mid, "msg_id": mid, "posted_epoch": float(epoch), "symbol": symbol,
         "symbols": symbols if symbols is not None else ([symbol] if symbol else []),
         "day_et": datetime.fromtimestamp(epoch, ET).strftime("%Y-%m-%d"), "kind": "insider_buy"}
    d.update(kw)
    return d


@pytest.fixture
def posts(monkeypatch):
    held = {"rows": [], "after": []}

    def _fake(db, after_epoch=None):
        held["after"].append(after_epoch)
        return [p for p in held["rows"] if after_epoch is None or p["posted_epoch"] > after_epoch]
    monkeypatch.setattr(P, "_posts", _fake)
    return held


class Fetch:
    def __init__(self, frames=None, failed=()):
        self.frames = frames or {}
        self.failed_syms = set(failed)
        self.calls = []
        self._last_failed = False

    def __call__(self, sym, from_day, to_day, cb=None):
        self.calls.append((sym, from_day, to_day))
        self._last_failed = sym in self.failed_syms
        if self._last_failed:
            return None
        f = self.frames.get(sym)
        return f(from_day, to_day) if callable(f) else f

    def failed(self):
        return self._last_failed


def run(db, now, fetch, **kw):
    return P.run(now, db=db, fetch=fetch, fetch_failed=fetch.failed, **kw)


def pb(row, prog, snap, now):
    """price_block + the [C1] invariant on EVERY call of this file: a number in % means lo <= now <= hi."""
    px = P.price_block(row, prog, snap, now)
    if px["pct"] is not None:
        assert px["lo"] is not None and px["hi"] is not None
        assert px["lo"] <= px["now"] <= px["hi"], px
    return px


def snap(price=None, ts=None, close=None, prev=None):
    return {"close": close, "last_trade_price": price,
            "last_trade_ts_ms": None if ts is None else int(ts * 1000), "prev_day_close": prev}


# ───────────────────────────────────────────── calendar
def test_first_session_day_of_a_2010_post_is_the_next_market_day():
    assert P.first_session_day(ep(2026, 12, 16, 20, 10)) == date(2026, 12, 17)
    assert P.first_session_day(ep(2026, 12, 16, 19, 59)) == date(2026, 12, 16)
    assert P.first_session_day(ep(2026, 12, 18, 20, 30)) == date(2026, 12, 21)     # Friday night -> Monday


def test_window_end_day_skips_a_weekend_and_a_house_holiday():
    # 12-16 (1) 17 18 | 21 22 23 24 | 12-25 holiday | 28 29 30 (10)
    assert P.KEEP_SESSIONS == 10
    assert P.window_end_day(ep(2026, 12, 16, 15, 0)) == date(2026, 12, 30)
    assert P.end_epoch(ep(2026, 12, 16, 15, 0)) == ep(2026, 12, 30, 20, 0)
    assert date(2026, 12, 25) not in P.session_days(date(2026, 12, 30), 10)
    assert P.session_days(date(2026, 12, 27), 2) == [date(2026, 12, 23), date(2026, 12, 24)]


def test_session_open_and_floor():
    assert P.session_open(et(2026, 12, 17, 4, 0)) and not P.session_open(et(2026, 12, 17, 20, 0))
    assert not P.session_open(et(2026, 12, 19, 11, 0))                                   # Saturday
    assert P.floor_day(et(2026, 12, 17, 19, 59)) == date(2026, 12, 16)
    assert P.floor_day(et(2026, 12, 17, 20, 0)) == date(2026, 12, 17)
    assert P.session_floor(et(2026, 12, 20, 9, 0)) == ep(2026, 12, 18, 20, 0)


# ───────────────────────────────────────────── frames
POST = ep(2026, 12, 16, 15, 0, 30)          # mid-bar: the 15:00 bar straddles it


def test_base_is_the_last_bar_ending_at_or_before_the_post_and_the_leg_starts_at_or_after():
    f = frame([(et(2026, 12, 16, 14, 58), 9.8), (et(2026, 12, 16, 14, 59), 10.0),
               (et(2026, 12, 16, 15, 0), 55.0),                                          # straddles: in neither set
               (et(2026, 12, 16, 15, 1), 10.2, 10.5, 10.1), (et(2026, 12, 16, 15, 2), 10.3, 10.4, 9.9)])
    b = P.base_from_frame(f, POST)
    assert b == {"price": 10.0, "bar_end_epoch": ep(2026, 12, 16, 15, 0), "age_sec": 30}
    leg = P.leg_from_frame(f, POST, P.end_epoch(POST))
    assert leg["hi"] == 10.5 and leg["lo"] == 9.9 and leg["last"] == 10.3
    assert leg["last_epoch"] == ep(2026, 12, 16, 15, 3) and leg["days"] == ["2026-12-16"]
    assert 55.0 not in (leg["hi"], leg["lo"], leg["last"], b["price"])


def test_a_bar_ending_exactly_at_the_post_is_the_base():
    f = frame([(et(2026, 12, 16, 14, 59), 10.0), (et(2026, 12, 16, 15, 0), 11.0)])
    assert P.base_from_frame(f, ep(2026, 12, 16, 15, 0))["price"] == 10.0
    assert P.leg_from_frame(f, ep(2026, 12, 16, 15, 0), P.end_epoch(POST))["last"] == 11.0


def test_a_leg_over_two_days_lists_both_days():
    f = frame([(et(2026, 12, 16, 14, 59), 10.0), (et(2026, 12, 16, 16, 0), 10.4),
               (et(2026, 12, 17, 10, 30), 12.0)])
    leg = P.leg_from_frame(f, POST, P.end_epoch(POST))
    assert leg["days"] == ["2026-12-16", "2026-12-17"] and leg["hi"] == 12.0


def test_NEG_closed_session_bars_nan_and_zero_closes_and_bars_after_the_end_are_ignored():
    end = P.end_epoch(POST)
    f = frame([(et(2026, 12, 16, 14, 59), 10.0),
               (et(2026, 12, 16, 15, 0), 3.0, 3.0, 3.0, "closed"),                       # a closed-session bar
               (et(2026, 12, 16, 20, 30), 99.0),                                         # overnight -> "closed"
               (et(2026, 12, 17, 10, 0), float("nan")),
               (et(2026, 12, 17, 10, 1), 0.0),
               (et(2026, 12, 17, 10, 2), 11.0),
               (et(2026, 12, 30, 19, 59), 11.5),                                         # the last bar inside
               (et(2026, 12, 31, 10, 0), 50.0)])                                         # after end_epoch
    assert P.base_from_frame(frame([(et(2026, 12, 16, 14, 59), 3.0, 3, 3, "closed")]), POST) is None
    leg = P.leg_from_frame(f, POST, end)
    assert leg["hi"] == 11.5 and leg["lo"] == 11.0 and leg["last"] == 11.5
    assert leg["last_epoch"] == end and "2026-12-31" not in leg["days"]


# ───────────────────────────────────────────── needs_read [C1]
def test_NEG_needs_read():
    assert P.needs_read(None, et(2026, 12, 17, 11, 0))
    assert P.needs_read({"_id": "1:A"}, et(2026, 12, 17, 11, 0))
    ended = {"read_epoch": ep(2026, 12, 1), "tracking": "ended"}
    for h in (3, 11, 19, 21):
        assert P.needs_read(ended, et(2026, 12, 17, h, 0)) is False
    live = {"read_epoch": ep(2026, 12, 17, 10, 59), "tracking": "live"}
    assert P.needs_read(live, et(2026, 12, 17, 11, 0)) is True                          # read a minute ago, open
    assert P.needs_read({"read_epoch": ep(2026, 12, 17, 19, 50), "tracking": "live"}, et(2026, 12, 17, 21, 0))
    assert not P.needs_read({"read_epoch": ep(2026, 12, 17, 20, 5), "tracking": "live"}, et(2026, 12, 17, 21, 0))
    assert not P.needs_read({"read_epoch": ep(2026, 12, 18, 20, 5), "tracking": "live"}, et(2026, 12, 20, 12, 0))


# ───────────────────────────────────────────── run
DAY1 = [(et(2026, 12, 16, 14, 59), 10.0), (et(2026, 12, 16, 15, 30), 10.5, 10.5, 10.2)]


def test_NEG_day_two_re_reads_from_scratch_and_high_moves(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "AAA")]
    db = FakeDB()
    f1 = Fetch({"AAA": frame(DAY1)})
    out = run(db, et(2026, 12, 16, 15, 45), f1)
    d1 = db.coll.docs["1:AAA"]
    assert out["written"] == 1 and d1["hi"] == 10.5 and d1["base"]["price"] == 10.0 and d1["tracking"] == "live"
    assert d1["through"] is None                                    # its first session has not ended
    f2 = Fetch({"AAA": frame(DAY1 + [(et(2026, 12, 17, 10, 30), 12.0, 12.0, 11.8)])})
    run(db, et(2026, 12, 17, 11, 0), f2)
    d2 = db.coll.docs["1:AAA"]
    assert d2["hi"] == 12.0 and d2["days"] == ["2026-12-16", "2026-12-17"] and d2["last"] == 12.0
    assert d2["through"] == "2026-12-16"
    assert f2.calls == [("AAA", date(2026, 12, 11), date(2026, 12, 17))]
    px = pb({"symbol": "AAA", "posted_epoch": ep(2026, 12, 16, 15, 0)}, d2, None, et(2026, 12, 17, 11, 0))
    assert px["now_kind"] == "last_bar" and px["pct"] == 20.0 and px["sessions"] == 2


def test_NEG_price_block_folds_a_print_after_the_post_into_high_low():
    prog = {"base": {"price": 10.0, "bar_end_epoch": ep(2026, 12, 16, 15, 0), "age_sec": 0}, "base_first": 10.0,
            "hi": 10.5, "hi_epoch": ep(2026, 12, 16, 15, 30), "lo": 10.2, "lo_epoch": ep(2026, 12, 16, 15, 30),
            "last": 10.3, "last_epoch": ep(2026, 12, 16, 15, 31), "days": ["2026-12-16"],
            "read_epoch": ep(2026, 12, 16, 15, 45), "tracking": "live"}
    row = {"symbol": "AAA", "posted_epoch": ep(2026, 12, 16, 15, 0)}
    px = pb(row, prog, snap(12.0, ep(2026, 12, 17, 9, 45)), et(2026, 12, 17, 9, 46))
    assert px["hi"] == 12.0 and px["hi_pct"] == 20.0 and px["hi_on"] == "2026-12-17" and px["lo"] == 10.2
    assert px["now"] == 12.0 and px["now_kind"] == "rth" and px["pct"] == 20.0
    low = pb(row, prog, snap(9.0, ep(2026, 12, 17, 7, 0)), et(2026, 12, 17, 7, 1))
    assert low["lo"] == 9.0 and low["lo_pct"] == -10.0 and low["now_kind"] == "premarket" and low["hi"] == 10.5
    # nothing stored after the post: both = the print
    only = dict(prog, hi=None, hi_epoch=None, lo=None, lo_epoch=None, last=None, last_epoch=None, days=[])
    px = pb(row, only, snap(11.0, ep(2026, 12, 16, 17, 0)), et(2026, 12, 16, 17, 1))
    assert px["hi"] == px["lo"] == 11.0 and px["now_kind"] == "afterhours" and px["pct"] == 10.0


BASE_ONLY = {"base": {"price": 10.0, "bar_end_epoch": ep(2026, 12, 16, 15, 0), "age_sec": 12}, "base_first": 10.0,
             "hi": None, "lo": None, "last": None, "last_epoch": None, "days": [],
             "read_epoch": ep(2026, 12, 16, 15, 1), "tracking": "live"}


def test_NEG_a_print_before_the_post_is_shown_but_gives_no_pct():
    row = {"symbol": "AAA", "posted_epoch": ep(2026, 12, 16, 15, 12)}
    px = pb(row, BASE_ONLY, snap(10.4, ep(2026, 12, 16, 15, 0)), et(2026, 12, 16, 15, 13))
    assert px["pct"] is None and px["pct_reason"] == "no_trade_since_post"
    assert px["now"] == 10.4 and px["now_at_text"] == "12-16 15:00 ET" and px["hi"] is None


def test_NEG_an_unstamped_close_is_never_now_and_prev_close_never_gives_a_pct():
    row = {"symbol": "AAA", "posted_epoch": ep(2026, 12, 16, 15, 0)}
    px = pb(row, BASE_ONLY, snap(close=11.0), et(2026, 12, 16, 15, 30))
    assert px["now"] is None and px["now_reason"] == "no_price" and px["pct_reason"] == "no_price"
    overnight = {"close": 0, "last_trade_price": 0, "last_trade_ts_ms": 0, "prev_day_close": 10.7}
    px = pb(row, BASE_ONLY, overnight, et(2026, 12, 16, 21, 0))
    assert px["now"] == 10.7 and px["now_kind"] == "last_close"
    assert px["pct"] is None and px["pct"] != 0 and px["pct_reason"] == "no_trade_since_post"


def test_NEG_an_overnight_print_is_ignored_and_the_stored_bar_is_now():
    prog = dict(BASE_ONLY, hi=10.6, hi_epoch=ep(2026, 12, 16, 16, 0), lo=10.1, lo_epoch=ep(2026, 12, 16, 16, 0),
                last=10.5, last_epoch=ep(2026, 12, 16, 19, 0), days=["2026-12-16"],
                read_epoch=ep(2026, 12, 16, 20, 5))
    row = {"symbol": "ABSI", "posted_epoch": ep(2026, 12, 16, 15, 0)}
    px = pb(row, prog, snap(7.98, ep(2026, 12, 16, 21, 16, 45)), et(2026, 12, 16, 21, 17))
    assert px["now"] == 10.5 and px["now_kind"] == "last_bar" and px["pct"] == 5.0 and px["hi"] == 10.6


# ───────────────────────────────────────────── failures [C4]
def test_NEG_a_failed_fetch_writes_nothing_and_a_good_doc_stays_byte_identical(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "AAA")]
    db = FakeDB()
    run(db, et(2026, 12, 16, 15, 45), Fetch({"AAA": frame(DAY1)}))
    before = copy.deepcopy(db.coll.docs["1:AAA"])
    writes = db.coll.writes
    f = Fetch(failed={"AAA"})
    out = run(db, et(2026, 12, 17, 11, 0), f)
    assert out["failed"] == 1 and out["written"] == 0 and db.coll.docs["1:AAA"] == before
    assert db.coll.writes == writes                                   # not even the state doc moved


def test_NEG_an_answered_empty_read_is_no_bars(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "AMAC")]
    db = FakeDB()
    out = run(db, et(2026, 12, 16, 15, 45), Fetch({"AMAC": None}))
    d = db.coll.docs["1:AMAC"]
    assert out["failed"] == 0 and d["base"] is None and d["base_reason"] == "no_bars" and d["last"] is None
    px = pb({"symbol": "AMAC", "posted_epoch": ep(2026, 12, 16, 15, 0)}, d, None, et(2026, 12, 16, 15, 46))
    assert px["post"] is None and px["post_reason"] == "no_bars" and px["pct_reason"] == "no_price_at_post"


def test_NEG_an_open_breaker_after_a_failure_stops_the_pass(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "AAA"), post(2, ep(2026, 12, 16, 15, 1), "BBB")]
    db = FakeDB()
    cb = {"fails": 3, "open_until": 4e9}
    f = Fetch({"BBB": frame(DAY1)}, failed={"AAA", "BBB"})
    out = run(db, et(2026, 12, 16, 15, 45), f, cb=cb)
    assert len(f.calls) == 1 and out["failed"] == 1 and out["written"] == 0


def test_NEG_a_raising_fetch_counts_as_failed_and_never_raises(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "AAA")]

    def boom(*a, **k):
        raise RuntimeError("x")
    out = P.run(et(2026, 12, 16, 15, 45), db=FakeDB(), fetch=boom, fetch_failed=lambda: False)
    assert out["failed"] == 1 and out["written"] == 0


# ───────────────────────────────────────────── splits and the end [C5, C7]
def test_NEG_a_split_re_bases_everything_but_pct_and_base_first(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "AAA")]
    db = FakeDB()
    run(db, et(2026, 12, 16, 15, 45), Fetch({"AAA": frame(DAY1)}))
    d1 = copy.deepcopy(db.coll.docs["1:AAA"])
    x20 = [(b[0], b[1] * 20, *(v * 20 for v in b[2:4])) for b in DAY1]
    run(db, et(2026, 12, 17, 11, 0), Fetch({"AAA": frame(x20)}))
    d2 = db.coll.docs["1:AAA"]
    for k in ("hi", "lo", "last"):
        assert d2[k] == pytest.approx(d1[k] * 20)
    assert d2["base"]["price"] == pytest.approx(200.0) and d2["base_first"] == 10.0
    row = {"symbol": "AAA", "posted_epoch": ep(2026, 12, 16, 15, 0)}
    p1 = pb(row, d1, None, et(2026, 12, 16, 15, 46))
    p2 = pb(row, d2, None, et(2026, 12, 17, 11, 1))
    assert p1["pct"] == p2["pct"] == 5.0 and p2["post_first"] == 10.0 and p2["post_first"] != p2["post"]


def test_NEG_a_read_after_the_window_ends_freezes_the_row_for_good(posts):
    pe = ep(2026, 12, 16, 15, 0)
    posts["rows"] = [post(1, pe, "AAA")]
    db = FakeDB()
    bars = DAY1 + [(et(2026, 12, 30, 19, 59), 11.0, 11.2, 10.9), (et(2026, 12, 31, 10, 0), 30.0)]
    f = Fetch({"AAA": frame(bars)})
    out = run(db, et(2026, 12, 31, 11, 0), f)
    d = db.coll.docs["1:AAA"]
    assert out["ended"] == 1 and d["tracking"] == "ended" and d["through"] == "2026-12-30"
    assert f.calls[0][2] == date(2026, 12, 30) and d["last"] == 11.0 and d["hi"] == 11.2
    f2 = Fetch({"AAA": frame(bars)})
    assert run(db, et(2027, 1, 4, 11, 0), f2)["fetched"] == 0 and f2.calls == []
    row = {"symbol": "AAA", "posted_epoch": pe}
    late = snap(30.0, ep(2027, 1, 4, 10, 59))
    a = pb(row, d, late, et(2027, 1, 4, 21, 0))
    b = pb(row, d, late, et(2027, 1, 5, 11, 0))
    assert a == b and a["now_kind"] == "tracking_ended" and a["now"] == 11.0 and a["pct"] == 10.0
    assert a["hi"] == 11.2 and a["through_text"] == "tracked to 12-30, 10 sessions" and a["now_at_text"] == "12-30 20:00 ET"


def _live_bar(read_epoch):
    return dict(BASE_ONLY, hi=10.8, hi_epoch=ep(2026, 12, 16, 16, 0), lo=10.1, lo_epoch=ep(2026, 12, 16, 16, 0),
                last=10.5, last_epoch=ep(2026, 12, 16, 19, 0), days=["2026-12-16"], read_epoch=read_epoch)


def test_NEG_an_old_bar_read_before_the_last_session_ended_is_not_recent():
    row = {"symbol": "AAA", "posted_epoch": ep(2026, 12, 16, 15, 0)}
    px = pb(row, _live_bar(ep(2026, 12, 17, 8, 0)), None, et(2026, 12, 18, 11, 0))
    assert px["pct"] is None and px["pct_reason"] == "no_recent_price" and px["now_at_text"] == "12-16 19:00 ET"


def test_NEG_the_same_old_bar_read_after_the_session_ended_is_served():
    row = {"symbol": "AAA", "posted_epoch": ep(2026, 12, 16, 15, 0)}
    px = pb(row, _live_bar(ep(2026, 12, 17, 20, 30)), None, et(2026, 12, 18, 11, 0))
    assert px["pct"] == 5.0 and px["now_kind"] == "last_bar"


def test_NEG_a_bar_from_the_floor_day_read_before_the_floor_is_served():
    prog = dict(_live_bar(ep(2026, 12, 17, 19, 50)), last=10.6, last_epoch=ep(2026, 12, 17, 19, 50),
                days=["2026-12-16", "2026-12-17"])
    px = pb({"symbol": "AAA", "posted_epoch": ep(2026, 12, 16, 15, 0)}, prog, None, et(2026, 12, 17, 20, 1))
    assert px["pct"] == 6.0 and px["through_text"] == "read 12-17 19:50 ET"


# ───────────────────────────────────────────── one fetch per symbol [C11e, C14, C3]
def test_NEG_one_fetch_per_symbol_per_pass_and_the_range_is_post_day_minus_lookback(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "AAA"), post(2, ep(2026, 12, 17, 6, 0), "AAA")]
    db = FakeDB()
    bars = [(et(2026, 12, 15, 19, 0), 9.0), (et(2026, 12, 16, 14, 59), 10.0), (et(2026, 12, 17, 9, 45), 10.4)]
    f = Fetch({"AAA": frame(bars)})
    run(db, et(2026, 12, 17, 10, 0), f)
    assert f.calls == [("AAA", date(2026, 12, 16) - timedelta(days=P.LOOKBACK_DAYS), date(2026, 12, 17))]
    # the 06:00 post has no earlier bar that day: its base is the prior session's, from the same frame
    assert db.coll.docs["2:AAA"]["base"]["price"] == 10.0 and db.coll.docs["1:AAA"]["base"]["price"] == 10.0


def test_NEG_no_bar_before_the_post_in_the_frame_is_no_print_before_post(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 6, 15), "BZUN")]
    db = FakeDB()
    f = Fetch({"BZUN": frame([(et(2026, 12, 16, 9, 30), 5.0)])})
    run(db, et(2026, 12, 16, 10, 0), f)
    d = db.coll.docs["1:BZUN"]
    assert len(f.calls) == 1 and d["base"] is None and d["base_reason"] == "no_print_before_post"
    assert d["last"] == 5.0


def test_NEG_a_newer_pair_whose_window_the_frame_does_not_cover_waits(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "AAA"), post(2, ep(2026, 12, 31, 10, 0), "AAA")]
    db = FakeDB()
    f = Fetch({"AAA": frame(DAY1)})
    run(db, et(2027, 1, 5, 11, 0), f)
    assert f.calls[0][2] == date(2026, 12, 30)
    assert "1:AAA" in db.coll.docs and "2:AAA" not in db.coll.docs
    f2 = Fetch({"AAA": frame(DAY1)})
    run(db, et(2027, 1, 5, 11, 5), f2)
    assert f2.calls == [("AAA", date(2026, 12, 31) - timedelta(days=P.LOOKBACK_DAYS), date(2027, 1, 5))]
    assert "2:AAA" in db.coll.docs


def test_NEG_the_fetch_is_asked_in_the_massive_spelling(posts):
    posts["rows"] = [post(1, ep(2026, 12, 16, 15, 0), "BRK-B")]
    db = FakeDB()
    f = Fetch({"BRK.B": frame(DAY1)})
    run(db, et(2026, 12, 16, 15, 45), f)
    assert f.calls[0][0] == "BRK.B" and db.coll.docs["1:BRK-B"]["symbol"] == "BRK-B"


def test_NEG_a_three_symbol_post_is_three_docs_and_a_no_symbol_post_none(posts):
    posts["rows"] = [post(7, ep(2026, 12, 16, 15, 0), None, ["HOOD", "SYM", "TDW"]),
                     post(8, ep(2026, 12, 16, 15, 5), None, [])]
    db = FakeDB()
    f = Fetch({s: frame(DAY1) for s in ("HOOD", "SYM", "TDW")})
    run(db, et(2026, 12, 16, 15, 45), f)
    assert sorted(k for k in db.coll.docs if k != P.PROGRESS_STATE_ID) == ["7:HOOD", "7:SYM", "7:TDW"]
    assert len(f.calls) == 3


# ───────────────────────────────────────────── budget and done_through
def test_NEG_budget_cut_leaves_the_rest_for_the_next_pass(posts):
    posts["rows"] = [post(i, ep(2026, 12, 16, 15, i), s) for i, s in enumerate(("AAA", "BBB", "CCC"), 1)]
    db = FakeDB()
    ticks = iter([0.0, 0.0, 1.0, 100.0, 100.0, 100.0])
    f = Fetch({s: frame(DAY1) for s in ("AAA", "BBB", "CCC")})
    out = run(db, et(2026, 12, 16, 15, 45), f, budget_sec=60, clock=lambda: next(ticks))
    assert out["cut"] is True and [c[0] for c in f.calls] == ["AAA", "BBB"] and "3:CCC" not in db.coll.docs
    f2 = Fetch({s: frame(DAY1) for s in ("AAA", "BBB", "CCC")})
    run(db, et(2026, 12, 16, 15, 46), f2, budget_sec=60, clock=lambda: 0.0)
    assert f2.calls[0][0] == "CCC"                                   # never-read first


def test_NEG_done_through_moves_past_ended_pairs_only_and_a_failing_symbol_holds_it(posts):
    p1, p2, p3 = ep(2026, 12, 16, 15, 0), ep(2026, 12, 31, 10, 0), ep(2027, 1, 4, 10, 0)
    posts["rows"] = [post(1, p1, "AAA"), post(2, p2, "BBB"), post(3, p3, "CCC")]
    db = FakeDB()
    f = Fetch({"AAA": frame(DAY1), "CCC": frame(DAY1)}, failed={"BBB"})
    run(db, et(2027, 1, 5, 11, 0), f)
    assert db.coll.docs["1:AAA"]["tracking"] == "ended" and "2:BBB" not in db.coll.docs
    assert db.coll.docs[P.PROGRESS_STATE_ID]["done_through_epoch"] == p1
    run(db, et(2027, 1, 5, 11, 5), Fetch({}, failed={"BBB"}))
    assert posts["after"][-1] == p1                                   # the archive below it is not re-read
    assert db.coll.docs[P.PROGRESS_STATE_ID]["done_through_epoch"] == p1


def test_NEG_done_through_moves_forward_from_a_stored_value_and_a_live_pass_writes_no_state(posts):
    p1 = ep(2026, 12, 16, 15, 0)
    db = FakeDB([{"_id": P.PROGRESS_STATE_ID, "done_through_epoch": ep(2026, 12, 10)}])
    posts["rows"] = [post(1, p1, "AAA")]
    run(db, et(2026, 12, 16, 15, 45), Fetch({"AAA": frame(DAY1)}))
    assert db.coll.docs[P.PROGRESS_STATE_ID]["done_through_epoch"] == ep(2026, 12, 10)      # live: held
    run(db, et(2027, 1, 5, 11, 0), Fetch({"AAA": frame(DAY1)}))
    assert db.coll.docs[P.PROGRESS_STATE_ID]["done_through_epoch"] == p1                    # ended: moved


def test_NEG_no_db_and_no_posts_never_raise(posts):
    out = P.run(et(2026, 12, 16, 15, 45), db=None, fetch=Fetch(), fetch_failed=lambda: False)
    assert out["written"] == 0
    assert run(FakeDB(), et(2026, 12, 16, 15, 45), Fetch())["fetched"] == 0


# ───────────────────────────────────────────── names, not numbers
def test_NEG_constants_are_the_named_ones():
    from chart_maps.gajjala_watch import constants as WC
    from orderflow import tape
    from short_interest import borrow
    assert P.LOOKBACK_DAYS is tape.MAX_TAPE_LOOKBACK_DAYS and P.KEEP_SESSIONS is WC.RUNNERS_KEEP_SESSIONS
    assert P.PASS_BUDGET_SEC == borrow.BR_FETCH_BUDGET_SEC
    assert P.SESSION_START is DD.ET_PREMARKET_OPEN and P.SESSION_END is DD.ET_AFTERHOURS_CLOSE


_BANNED = ("push", "notif", "alert", "autopilot", "trading", "lane", "seat", "key_levels")
_WATCH_LINE = "from chart_maps.gajjala_watch.constants import RUNNERS_KEEP_SESSIONS as KEEP_SESSIONS"


def _banned_part(part) -> bool:
    """Spec §4: a part CONTAINING a banned word is banned; the one named exception is the part `daytrading`."""
    low = (part or "").lower()
    return low != "daytrading" and any(w in low for w in _BANNED)


def _import_parts(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name.split(".") + ([a.asname] if a.asname else [])
        elif isinstance(node, ast.ImportFrom):
            yield node.lineno, (node.module or "").split(".") + [n.name for n in node.names]


def test_NEG_source_scan_of_the_board_modules():
    for name in ("progress.py", "attributes.py", "board.py"):
        src = (BACKEND / "filing_tracker" / name).read_text(encoding="utf-8")
        assert ("load_latest" + "_shared") not in src, name
        for ln, parts in _import_parts(ast.parse(src)):
            for part in parts:
                assert not _banned_part(part), (name, ln, part)
        lines = [ln for ln in src.splitlines() if "gajjala_watch" in ln]
        assert lines == ([_WATCH_LINE] if name == "progress.py" else []), (name, lines)
    assert "filing_tracker_progress" not in (BACKEND / "filing_tracker" / "board.py").read_text()


def test_NEG_board_source_scan_bans_a_part_that_only_contains_a_word():
    for part in ("price_alerts", "send_push", "swim_lanes", "paper_trading", "seats"):
        assert _banned_part(part), part
    for part in ("daytrading", "DD", "RUNNERS_KEEP_SESSIONS", "is_market_day"):
        assert not _banned_part(part), part
