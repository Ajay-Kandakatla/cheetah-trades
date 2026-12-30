"""ATR9 / ADR9 (sepa/daily_range.py, 2026-12-30): the math, the sessions, the splits, today's range, the one reader.
Invented bars only; sockets refused; the switch is turned on here (tests/conftest.py holds it off for the older files)."""
from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from sepa import daily_range as DR
from sepa.short_term import bars as SB

BACKEND = Path(__file__).resolve().parents[1]
GOLDEN = BACKEND.parent / "frontend" / "src" / "test" / "fixtures" / "daily_range.json"
ET = ZoneInfo("America/New_York")
HAND = """12-01 10.40 9.90 10.10
12-02 10.60 10.00 10.50
12-03 11.00 10.40 10.80
12-04 10.90 10.20 10.30
12-07 10.50 9.80 10.00
12-08 12.40 11.60 12.00
12-09 12.60 11.90 12.50
12-10 12.55 12.05 12.10
12-11 12.30 11.50 11.60
12-14 11.90 11.30 11.80
12-15 12.20 11.70 12.10
12-16 12.50 12.00 12.40"""
ROWS = [(f"2026-{d}", float(h), float(l), float(c)) for d, h, l, c in (r.split() for r in HAND.splitlines())]
D16, D17, D18 = date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 18)
REC = {"rows": [], "status": "ok", "since": "2024-01-01", "read_at": "2026-12-30T01:00:00Z"}


def et(*a):
    return datetime(*a, tzinfo=ET)


LATE = et(2026, 12, 30, 1, 0).timestamp()


def frame(rows=ROWS, stamp="", scale=None):
    """`scale` = (index, factor): the bars before `index` are multiplied by `factor` (a history not adjusted)."""
    df = pd.DataFrame([(c, h, l, c, 1e6) for _d, h, l, c in rows], columns=["open", "high", "low", "close", "volume"],
                      index=pd.to_datetime([f"{r[0]}{stamp}" for r in rows]))
    if scale:
        df.iloc[:scale[0], :4] = df.iloc[:scale[0], :4] * scale[1]
    return df


def meta(df=None, at=LATE):
    return {"frame": frame() if df is None else df, "cached_at": at}


def split(day, a=10, b=1, **kw):
    return {**REC, "rows": [{"execution_date": day, "split_from": a, "split_to": b}], **kw}


def one(m=None, session=D17, expected=D16, rec=REC, prints=None):
    block, pending = DR.read(meta() if m is None else m, session, rec, expected=expected)
    return DR.settle(block, pending, prints)


def flat(n, end, price=20.0, rng=0.5):
    """`n` market days up to `end`, the same bar every day."""
    days = [d for d in SB.market_days(date(2025, 1, 2), end)][-n:]
    return [(d.isoformat(), price + rng, price - rng, price) for d in days]


class Store:
    """`bars.load`- and `load_records`-shaped readers that count."""

    def __init__(self, metas=None, recs=None):
        self.metas, self.recs = metas or {}, recs or {}
        self.bars_calls, self.rec_calls, self.down, self.rec_down = [], [], False, False

    def bars(self, syms):
        self.bars_calls.append(list(syms))
        if self.down:
            raise SB.BarsUnavailable("x")
        return {s: self.metas[s] for s in syms if s in self.metas}

    def records(self, syms):
        self.rec_calls.append(list(syms))
        if self.rec_down:
            raise RuntimeError("x")
        return {s: self.recs[s] for s in syms if s in self.recs}

    def get(self, syms, now=et(2026, 12, 17, 11, 0), **kw):
        kw.setdefault("clock", lambda: now)
        return DR.blocks(syms, now, bars_fn=self.bars, records_fn=self.records, **kw)


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("no network here")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", True)
    DR.reset()
    yield
    DR.reset()


# ── the math ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_true_range_of_the_hand_table_and_the_gap_day():
    trs = DR.true_ranges(*([r[i] for r in ROWS] for i in (1, 2, 3)))
    assert trs == pytest.approx([0.6, 0.6, 0.7, 0.7, 2.4, 0.7, 0.5, 0.8, 0.6, 0.5, 0.5])
    assert trs[4] == pytest.approx(2.4) and ROWS[5][1] - ROWS[5][2] == pytest.approx(0.8)


@pytest.mark.parametrize("n,atr", [(10, 7.6 / 9), (11, 0.806173), (12, 0.772154)])
def test_the_seed_is_the_plain_mean_and_then_wilder(n, atr):
    days = [date.fromisoformat(r[0]) for r in ROWS]
    b = one(meta(frame(ROWS[:n])), session=SB.market_days(days[n - 1] + timedelta(days=1), date(2026, 12, 18))[0],
            expected=days[n - 1])
    assert b["state"] == "ok" and b["atr9"] == pytest.approx(atr, abs=1e-6) and b["bars"] == n


def test_adr_in_dollars_and_of_the_prior_close():
    b = one(meta(frame(ROWS[:10])), session=date(2026, 12, 15), expected=date(2026, 12, 14))
    assert (b["adr9"], b["adr9_pct"]) == (0.666667, 6.061088)
    b = one()
    assert (b["atr9"], b["adr9"], b["adr9_pct"], b["prev_close"]) == (0.772154, 0.644444, 5.696048, 12.4)


def test_NEGATIVE_it_is_not_keltners_atr_and_not_the_sepa_adr():
    from sepa.adr import adr_pct
    from supply_demand import keltner
    got = float(pd.Series(keltner._atr(frame(), 9)).iloc[-1])
    assert got == pytest.approx(0.674333, abs=1e-6)
    b = one()
    assert abs(b["atr9"] - got) > 0.05
    assert adr_pct(frame(), 9) is not None and abs(b["adr9_pct"] - adr_pct(frame(), 9)) > 1e-3


def test_NEGATIVE_the_helpers_never_shorten_the_period():
    assert DR.wilder([1.0] * 8) is None and DR.wilder([1.0] * 9) == 1.0
    assert DR.adr([2.0] * 8, [1.0] * 8) is None
    assert DR.adr_pct_prior_close([2.0] * 9, [1.0] * 9, [1.0] * 9) is None


def test_NEGATIVE_nine_bars_and_no_bars():
    b = one(meta(frame(ROWS[3:])))
    assert (b["state"], b["code"], b["text"]) == ("unavailable", "short", "9 of 10 completed daily sessions on file")
    for m in (None, {}, meta(frame([]))):
        block, pend = DR.read(m, D17, REC, expected=D16)
        assert (block["code"], pend) == ("no_bars", None)
        assert [block[k] for k in DR._NUMBERS] == [None] * 4 and block["bars"] == 0
    assert [b[k] for k in DR._NUMBERS] == [None] * 4


@pytest.mark.parametrize("col,val", [("high", float("nan")), ("low", float("inf")), ("close", 0.0), ("low", -1.0),
                                     ("high", 1.0), ("close", float("nan"))])
def test_NEGATIVE_a_bar_that_cannot_be_used_names_its_day(col, val):
    df = frame()
    df.iloc[7, df.columns.get_loc(col)] = val
    b = one(meta(df))
    assert (b["code"], b["text"]) == ("bad_bar", "a stored daily bar cannot be used (2026-12-10)") and b["atr9"] is None


def test_a_bad_bar_before_a_scale_break_does_not_blank_the_read():
    rows = flat(30, D16)
    df = frame(rows, scale=(15, 0.05))
    df.iloc[3, df.columns.get_loc("high")] = float("nan")
    b = one(meta(df))
    assert (b["state"], b["since"], b["bars"]) == ("ok", rows[15][0], 15)


def test_a_session_with_no_range_is_a_real_zero():
    rows = [*ROWS[:-1], ("2026-12-16", 12.1, 12.1, 12.1)]
    b = one(meta(frame(rows)))
    assert b["state"] == "ok" and b["adr9"] == pytest.approx(0.644444 - 0.5 / 9, abs=2e-6)


# ── sessions ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_unfinished_bar_is_dropped_when_it_is_the_charts_own_session():
    m = meta(frame([*ROWS, ("2026-12-17", 99.0, 1.0, 50.0)]), et(2026, 12, 17, 11, 0).timestamp())
    assert one(m) == one()


def test_NEGATIVE_a_bar_written_during_yesterdays_session_is_not_counted():
    b = one(meta(at=et(2026, 12, 16, 11, 0).timestamp()))
    assert (b["as_of"], b["bars"], b["prev_close"]) == ("2026-12-15", 11, None)
    assert b["atr9"] == 0.806173
    assert b["notes"] == [{"code": "behind", "text": "stored daily bars end 12-15, 12-16 is missing"}]


def test_RECORDED_LIMIT_a_half_bar_under_a_later_bar_passes_as_closed():
    """Known limit (docs page): the closed-bar rule proves only the LAST bar."""
    half = [*ROWS[:-1], ("2026-12-16", 12.15, 12.05, 12.1), ("2026-12-17", 12.5, 12.0, 12.4)]
    b = one(meta(frame(half), et(2026, 12, 17, 11, 0).timestamp()))
    assert (b["state"], b["as_of"], b["notes"]) == ("ok", "2026-12-16", []) and b["adr9"] < one()["adr9"]


@pytest.mark.parametrize("stamp", [" 00:00", " 02:00", " 04:00", " 05:00"])
def test_a_bars_day_is_the_date_part_of_its_stamp(stamp):
    assert one(meta(frame(stamp=stamp))) == one()


@pytest.mark.parametrize("now,session,as_of,close", [
    (et(2026, 12, 17, 3, 59), "2026-12-16", "2026-12-15", "16:00"),        # before 04:00: the last session
    (et(2026, 12, 17, 4, 0), "2026-12-17", "2026-12-16", "16:00"),
    (et(2026, 12, 19, 12, 0), "2026-12-18", "2026-12-17", "16:00"),        # a Saturday
    (et(2026, 12, 28, 10, 0), "2026-12-28", "2026-12-24", "16:00"),        # after a weekend and Christmas
    (et(2026, 12, 24, 10, 0), "2026-12-24", "2026-12-23", "13:00"),        # a half day
])
def test_the_session_and_the_last_day_used(now, session, as_of, close):
    st = Store({"AAA": meta(frame(flat(40, date(2026, 12, 29))))}, {"AAA": REC})
    b = st.get(["AAA"], now)["AAA"]
    assert (b["session"], b["as_of"], b["rth"]) == (session, as_of, ["09:30", close])
    assert b["state"] == "ok" and b["notes"] == [] and b["is_today"] is (session == now.date().isoformat())


def test_the_same_number_all_day_and_after_the_close():
    got = []
    for hh, mm in ((10, 0), (16, 1), (20, 30)):
        DR.reset()
        rows = [*ROWS, ("2026-12-17", 13.1, 12.6, 13.0)]
        at = et(2026, 12, 17, hh, mm)
        got.append(Store({"AAA": meta(frame(rows), at.timestamp())}, {"AAA": REC}).get(["AAA"], at)["AAA"])
    assert got[0] == got[1] == got[2] and got[0]["atr9"] == 0.772154


def test_one_session_behind_shows_a_value_and_withholds_the_prior_close():
    b = one(session=D18, expected=D17)
    assert (b["state"], b["atr9"], b["prev_close"]) == ("ok", 0.772154, None)
    assert [n["code"] for n in b["notes"]] == ["behind"]


def test_NEGATIVE_two_sessions_behind_is_stale():
    b = one(session=date(2026, 12, 21), expected=D18)
    assert (b["code"], b["text"]) == ("stale", "stored daily bars end 12-16, 2 sessions missing") and b["atr9"] is None


def test_a_weekend_and_a_holiday_are_not_behind():
    m = meta(frame(flat(20, date(2026, 12, 24))))
    b = one(m, session=date(2026, 12, 28), expected=date(2026, 12, 24))
    assert (b["state"], b["notes"], b["as_of"]) == ("ok", [], "2026-12-24")


def test_NEGATIVE_a_missing_market_day_inside_the_last_ten():
    b = one(meta(frame([r for r in flat(20, D16) if r[0] != "2026-12-10"])))
    assert (b["code"], b["atr9"]) == ("gap", None)
    assert b["text"] == "1 market days have no stored bar between 2026-12-02 and 2026-12-16"


def test_a_missing_market_day_before_the_last_ten_is_not_a_gap():
    rows = flat(25, D16)
    b = one(meta(frame([r for r in rows if r[0] != rows[4][0]])))
    assert (b["state"], b["bars"]) == ("ok", 24)


def test_NEGATIVE_a_bar_on_a_closed_day_is_said_in_the_house_words():
    b = one(meta(frame(sorted([*flat(20, D16), ("2026-12-12", 20.5, 19.5, 20.0)]))))
    assert b["code"] == "gap" and "closed day 2026-12-12" in b["text"] and b["atr9"] is None


def test_NEGATIVE_the_calendar_and_a_bad_write_stamp():
    b = one(meta(at=0))
    assert (b["code"], b["text"]) == ("marked_bad", "stored daily bars are marked for a re-read")
    assert one(meta(at=None))["code"] == "marked_bad"
    rows = [((date(2029, 3, 5) + timedelta(days=i)).isoformat(), 2.0, 1.0, 1.5) for i in range(12)]
    m = meta(frame(rows), et(2029, 4, 1).timestamp())
    assert one(m, session=date(2029, 3, 19), expected=date(2029, 3, 18))["code"] == "no_calendar"


def test_is_today_is_the_wall_clocks_not_the_date_handed_in():
    st = Store({"AAA": meta()}, {"AAA": REC})
    now = et(2026, 12, 17, 12, 0)
    assert st.get(["AAA"], now)["AAA"]["is_today"] is True
    late = st.get(["AAA"], now, clock=lambda: et(2026, 12, 18, 12, 0))["AAA"]
    assert (late["is_today"], late["session"], late["atr9"]) == (False, "2026-12-17", 0.772154)


# ── splits ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_an_adjusted_split_inside_the_window_cuts_nothing():
    assert one(rec=split("2026-12-10")) == one() and one()["since"] is None


def test_NEGATIVE_the_same_split_with_the_jump_in_the_closes():
    b = one(meta(frame(scale=(10, 0.1))), rec=split("2026-12-15"))
    assert (b["code"], b["since"], b["bars"], b["atr9"]) == ("scale_changed", "2026-12-15", 2, None)
    assert b["text"].startswith("price scale breaks inside the window (") and b["text"].endswith("2 of 10 sessions since")


def test_a_small_unadjusted_split_on_file_is_seen_too():
    b = one(meta(frame(scale=(10, 0.5))), rec=split("2026-12-15", 2, 1))
    assert b["code"] == "scale_changed" and "split on file on 2026-12-15" in b["text"]


def test_a_break_twenty_sessions_back_restarts_the_history():
    rows = [(d, 20 + i * 0.1 + 0.4, 20 + i * 0.1 - 0.3, 20 + i * 0.1) for i, (d, *_x) in enumerate(flat(40, D16))]
    got = one(meta(frame(rows, scale=(20, 0.1))), rec=split(rows[20][0]))
    cut = one(meta(frame(rows[20:])))
    assert (got["state"], got["since"], got["bars"]) == ("ok", rows[20][0], 20)
    assert {**got, "since": None} == cut


@pytest.mark.parametrize("jump,cut", [(5.0, True), (4.9, False)])
def test_a_jump_with_no_split_on_file_is_cut_at_the_house_line(jump, cut):
    rows = [(d, 1.01, 0.99, 1.0) for d, *_x in flat(30, D16)]
    rows[15:] = [(d, jump * 1.01, jump * 0.99, jump) for d, *_x in rows[15:]]
    b = one(meta(frame(rows)))
    assert b["state"] == "ok" and b["since"] == (rows[15][0] if cut else None)


@pytest.mark.parametrize("prints,code", [
    (None, "split_unproven"), ([], "split_unproven"),
    ([("2026-12-16", 12.4)], "split_unproven"),                            # before the split day
    ([("2026-12-18", 12.4)], "split_unproven"),                            # after the chart's session
    ([("2026-12-17", 12.9)], None), ([("2026-12-17", 129.0)], "split_today"),
    ([("2026-12-16", 124.0), ("2026-12-17", 12.9), ("2026-12-17", 129.0)], None),
])
def test_a_split_on_the_charts_session_waits_for_its_first_price(prints, code):
    b = one(rec=split("2026-12-17"), prints=prints)
    assert b["code"] == code and (b["atr9"] == 0.772154) is (code is None)
    if code:
        assert b["state"] == "unavailable" and b["text"].startswith("1-for-10 split on 2026-12-17: ")
        assert [b[k] for k in DR._NUMBERS] == [None] * 4 and b["from"] is None


def test_NEGATIVE_a_split_dated_on_the_last_day_used_waits_for_nothing():
    """Its own bar is in the history already: `split_read` has judged it."""
    assert DR.split_after(D16, D17, split("2026-12-16")["rows"]) is None
    assert one(rec=split("2026-12-16")) == one()


def test_NEGATIVE_a_split_dated_after_the_session_or_unreadable_is_ignored():
    assert one(rec=split("2026-12-18")) == one()
    for bad in (split("2026-12-17", 1, 1), split("junk"), split("2026-12-17", 0, 1), split("2026-12-17", None, 1)):
        assert one(rec=bad) == one()
    assert one(rec={**REC, "rows": [None, {}, "x"]})["state"] in ("ok", "unavailable")


def test_a_price_in_the_same_stored_frame_wins_over_the_payloads():
    m = meta(frame([*ROWS, ("2026-12-17", 13.1, 12.6, 12.9)]), et(2026, 12, 17, 11, 0).timestamp())
    assert one(m, rec=split("2026-12-17"), prints=[("2026-12-17", 129.0)])["state"] == "ok"


def test_a_waiting_split_is_never_remembered():
    st, asked, now = Store({"AAA": meta()}, {"AAA": split("2026-12-17")}), [], et(2026, 12, 17, 9, 0)

    def prints(price):
        return lambda s: asked.append(s) or price
    assert st.get(["AAA"], now, prints_fn=prints([]))["AAA"]["code"] == "split_unproven"
    assert st.get(["AAA"], now, prints_fn=prints([("2026-12-17", 12.8)]))["AAA"]["state"] == "ok"
    assert st.get(["AAA"], now, prints_fn=prints([]))["AAA"]["code"] == "split_unproven"
    assert len(st.bars_calls) == 1 and asked == ["AAA"] * 3
    plain = Store({"AAA": meta()}, {"AAA": REC})
    DR.reset()
    plain.get(["AAA"], now, prints_fn=lambda s: pytest.fail("no split waits: nothing to ask"))


@pytest.mark.parametrize("rec", [None, {**REC, "status": "failed"}, {**REC, "since": "2026-12-04"},
                                 {**REC, "since": None}, {**REC, "read_at": "2026-12-15T23:00:00Z"},
                                 {**REC, "read_at": None}, {**REC, "read_at": "junk"},
                                 {**REC, "read_at": "2026-12-16T02:00:00Z"}])       # 21:00 ET on 12-15
def test_NEGATIVE_a_split_list_that_proves_nothing_is_said_and_the_value_stands(rec):
    b = one(rec=rec)
    assert (b["state"], b["atr9"], b["split_checked"]) == ("ok", 0.772154, False)
    assert b["notes"] == [{"code": "split_unchecked", "text": "split not checked"}]


@pytest.mark.parametrize("at", ["2026-12-16", "2026-12-16T21:30:00Z", datetime(2026, 12, 16, 21, 30, tzinfo=timezone.utc),
                                et(2026, 12, 16, 17, 0).timestamp()])
def test_a_split_list_read_on_the_last_day_used_is_checked(at):
    assert one(rec={**REC, "read_at": at, "since": "2026-12-03"})["split_checked"] is True


# ── today's range off a live row ─────────────────────────────────────────────────────────────────────────────────
def live(at, hi=13.1, lo=12.6, px=12.9):
    return {"price": px, "high": hi, "low": lo, "last_trade_ts_ms": at.timestamp() * 1000}


def test_the_live_rows_high_and_low_with_its_clock():
    now = et(2026, 12, 17, 14, 5)
    assert DR.day_of_live(live(now), one(), now) == (
        {"hi": 13.1, "lo": 12.6, "last": 12.9, "from": "09:30", "to": "14:05"}, "served")
    late = et(2026, 12, 17, 18, 0)
    assert DR.day_of_live(live(late), one(), late)[0]["to"] == "16:00"
    sat = et(2026, 12, 19, 12, 0)
    fri = one(session=D18, expected=D17)
    assert DR.day_of_live(live(et(2026, 12, 18, 19, 0)), fri, sat)[0]["to"] == "16:00"


def test_a_half_day_ends_at_13():
    now = et(2026, 12, 24, 14, 0)
    b = one(meta(frame(flat(20, date(2026, 12, 23)))), session=date(2026, 12, 24), expected=date(2026, 12, 23))
    assert DR.day_of_live(live(now), b, now)[0]["to"] == "13:00"


@pytest.mark.parametrize("row,state", [
    (None, "unread"), ({}, "unread"), ("x", "unread"),
    (live(et(2026, 12, 17, 11, 0), hi=0, lo=0), "none"), (live(et(2026, 12, 17, 11, 0), hi=12.0, lo=13.0), "none"),
    (live(et(2026, 12, 17, 11, 0), hi=None), "none"), (live(et(2026, 12, 17, 11, 0), lo=float("nan")), "none"),
    (live(et(2026, 12, 16, 19, 0)), "none"), ({**live(et(2026, 12, 17, 11, 0)), "last_trade_ts_ms": None}, "none"),
])
def test_NEGATIVE_a_row_with_no_range_of_that_session(row, state):
    assert DR.day_of_live(row, one(), et(2026, 12, 17, 11, 0)) == (None, state)


def test_NEGATIVE_before_the_open_there_is_no_range():
    now = et(2026, 12, 17, 9, 29)
    assert DR.day_of_live(live(now), one(), now) == (None, "none")


# ── one read for many names ──────────────────────────────────────────────────────────────────────────────────────
class Coll:
    def __init__(self, docs, database=None):
        self.docs, self.database, self.finds = docs, database, []

    def find(self, q, projection=None):
        self.finds.append(q)
        return iter(self.docs)

    def __getattr__(self, name):
        raise AssertionError(f"store call {name}")


def store_docs(syms):
    bars = [{"date": f"{d}T00:00:00", "open": c, "high": h, "low": l, "close": c, "volume": 1e6} for d, h, l, c in ROWS]
    return [{"symbol": s, "cached_at": LATE, "bars": bars} for s in syms]


def test_sixty_names_are_two_finds_and_nothing_else(monkeypatch):
    from sepa import prices
    syms = [f"S{i}" for i in range(60)]
    splits = Coll([{"_id": s, "splits": REC} for s in syms])
    coll = Coll(store_docs(syms), {"si_share_basis": splits})
    monkeypatch.setattr(prices, "_get_mongo", lambda: coll)
    for name in ("load_prices", "_fetch", "bulk_snapshot", "closed_daily_frame"):
        monkeypatch.setattr(prices, name, lambda *a, **k: pytest.fail("a fetching path"), raising=False)
    now = et(2026, 12, 17, 11, 0)
    got = DR.blocks(syms + ["s1", " s2 ", None, ""], now, clock=lambda: now)
    assert list(got) == syms and {b["atr9"] for b in got.values()} == {0.772154}
    assert all(b["split_checked"] for b in got.values())
    assert len(coll.finds) == len(splits.finds) == 1
    assert DR.blocks([], now) == {} and DR.blocks([None, " "], now) == {} and len(coll.finds) == 1


def test_NEGATIVE_a_dead_bar_store_is_asked_once_in_the_retry_time():
    from chart_maps.drop10_tab import FAIL_RETRY_SEC
    st, now = Store({"AAA": meta()}, {"AAA": REC}), et(2026, 12, 17, 11, 0)
    st.get(["AAA"], now)
    st.down = True
    got = st.get(["AAA", "BBB"], now)
    assert got["AAA"]["state"] == "ok" and got["BBB"]["code"] == "store_down"       # a remembered name is still served
    assert got["BBB"]["text"] == "daily bars could not be read" and len(st.bars_calls) == 2
    st.down = False
    st.metas["BBB"] = meta()
    for sec in (0, 1, FAIL_RETRY_SEC - 1):
        assert st.get(["BBB", "CCC"], now + timedelta(seconds=sec))["BBB"]["code"] == "store_down"
    assert len(st.bars_calls) == 2 and len(st.rec_calls) == 1                       # no find at all meanwhile
    assert st.get(["BBB"], now + timedelta(seconds=FAIL_RETRY_SEC))["BBB"]["atr9"] == 0.772154
    assert len(st.bars_calls) == 3


def test_NEGATIVE_no_database_at_all_is_store_down():
    now = et(2026, 12, 17, 11, 0)
    assert DR.blocks(["AAA"], now, clock=lambda: now)["AAA"]["code"] == "store_down"


def test_NEGATIVE_a_dead_split_store_keeps_the_values_and_is_asked_once_in_the_retry_time():
    from chart_maps.drop10_tab import FAIL_RETRY_SEC
    st, now = Store({"AAA": meta()}, {"AAA": REC}), et(2026, 12, 17, 11, 0)
    st.rec_down = True
    for sec in (0, 1, FAIL_RETRY_SEC - 1):
        b = st.get(["AAA"], now + timedelta(seconds=sec))["AAA"]
        assert b["atr9"] == 0.772154 and [n["code"] for n in b["notes"]] == ["split_unchecked"]
    assert len(st.rec_calls) == 1 and len(st.bars_calls) == 3                       # the unchecked answer is not remembered
    st.rec_down = False
    assert st.get(["AAA"], now + timedelta(seconds=FAIL_RETRY_SEC))["AAA"]["notes"] == [] and len(st.rec_calls) == 2


def test_a_day_stored_twice_is_counted_once_and_its_last_bar_is_kept():
    f = frame()
    for i in (5, len(f) - 1):                                                       # inside the run, and the last session
        wrong = f.iloc[[i]] * 3
        for stamp, twice in ((pd.Timedelta(0), pd.concat([f.iloc[:i], wrong, f.iloc[i:]])),
                             (pd.Timedelta(hours=2), None)):
            if twice is None:                                                       # 00:00Z and 02:00Z of one day
                late = f.iloc[[i]]
                late.index = late.index + stamp
                twice = pd.concat([f.iloc[:i], wrong, late, f.iloc[i + 1:]])
            got = one(meta(twice))
            assert {k: got[k] for k in ("state", "atr9", "adr9", "adr9_pct", "prev_close", "bars")} == {
                k: one()[k] for k in ("state", "atr9", "adr9", "adr9_pct", "prev_close", "bars")}, (i, stamp)


def test_NEGATIVE_a_repeated_day_never_makes_up_the_count():
    f = frame(ROWS[-9:])
    got = one(meta(pd.concat([f.iloc[:4], f.iloc[3:]])))
    assert (got["code"], got["bars"], got["atr9"]) == ("short", 9, None)


def test_a_flat_name_is_a_real_zero_not_unavailable():
    b = one(meta(frame(flat(30, D16, rng=0.0))))
    assert (b["state"], b["atr9"], b["adr9"], b["adr9_pct"], b["prev_close"]) == ("ok", 0.0, 0.0, 0.0, 20.0)


def test_the_memo_lasts_ten_minutes_and_turns_with_the_session():
    from chart_maps.tvc_bars import HIST_TTL_SEC
    st, now = Store({"AAA": meta()}, {"AAA": REC}), et(2026, 12, 17, 11, 0)
    st.get(["AAA"], now)["AAA"]["notes"].append("the caller's own")
    again = st.get(["AAA"], now + timedelta(seconds=HIST_TTL_SEC - 1))["AAA"]
    assert again["notes"] == [] and len(st.bars_calls) == 1
    st.get(["AAA", "BBB"], now + timedelta(seconds=5))
    assert st.bars_calls[1:] == [["BBB"]]                                   # only the cold name is read
    st.get(["AAA"], now + timedelta(seconds=HIST_TTL_SEC))
    assert len(st.bars_calls) == 3
    st.get(["AAA"], et(2026, 12, 18, 4, 0))
    assert len(st.bars_calls) == 4


def test_NEGATIVE_one_broken_name_never_sinks_the_rest():
    st = Store({"AAA": meta(), "BAD": {"frame": 7, "cached_at": LATE}}, {"AAA": REC})
    got = st.get(["AAA", "BAD"])
    assert got["AAA"]["state"] == "ok" and got["BAD"]["code"] == "read_failed"
    assert got["BAD"]["text"].startswith("the daily read failed (")


def test_the_split_records_keep_their_status_and_read_date():
    db = {"si_share_basis": Coll([{"_id": "aaa", "splits": {**REC, "rows": [{"execution_date": "x"}, 3]}}, {"_id": "BBB"}])}
    got = DR.load_records(["AAA", "BBB"], db=db)
    assert got == {"AAA": {**REC, "rows": [{"execution_date": "x"}]}} and DR.load_records([], db=None) == {}


def test_prints_are_closes_by_et_day():
    assert DR.prints_of([{"t": "2026-12-17 04:05", "o": 1, "c": 2.0}, {"time": "2026-12-18", "close": 3},
                         {"ts": "2026-12-18T01:30:00", "c": 4.0}, {"t": "junk", "c": 1}, {"t": "2026-12-18", "c": None},
                         {"t": "2026-12-18", "c": float("nan")}, None, {"c": 5}]) == [
        ("2026-12-17", 2.0), ("2026-12-18", 3.0), ("2026-12-17", 4.0)]
    assert DR.prints_of(None) == []


# ── the golden file, the switch, the module's own bounds ─────────────────────────────────────────────────────────
def test_the_five_golden_blocks():
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))
    st = Store({"OKK": meta(), "CUT": meta(frame(scale=(10, 0.1))), "SPL": meta()},
               {"OKK": REC, "CUT": split("2026-12-15"), "SPL": split("2026-12-17")})
    now = et(2026, 12, 17, 11, 0)
    got = st.get(["OKK", "CUT", "SPL"], now)
    have = {"ok": got["OKK"], "scale_changed": got["CUT"], "split_unproven": got["SPL"]}
    st.recs = {}
    have["behind_unchecked"] = st.get(["OKK"], et(2026, 12, 18, 11, 0))["OKK"]
    st.down = True
    have["store_down"] = st.get(["NEW"], now)["NEW"]
    assert set(have) == set(want)
    for name, block in want.items():
        assert list(have[name]) == list(block), name
        for k, v in block.items():
            assert have[name][k] == v, (name, k)


def test_production_ships_the_switch_on_and_only_the_tests_hold_it_off():
    """A fresh interpreter with no conftest: the shipped default."""
    r = subprocess.run([sys.executable, "-B", "-c", "from sepa import daily_range as D; print(D.DAILY_RANGE_ON, D.N, "
                        "D.MIN_BARS, D.MAX_BEHIND)"], cwd=BACKEND, capture_output=True, text=True)
    assert r.stdout.split() == ["True", "9", "10", "1"], r.stderr[-300:]
    hits = [p.relative_to(BACKEND).as_posix() for p in BACKEND.rglob("*.py")
            if ".venv" not in p.parts and "DAILY_RANGE_ON = False" in p.read_text(encoding="utf-8", errors="ignore")]
    assert sorted(hits) == ["tests/conftest.py", "tests/test_daily_range_2026_12_30.py"]


def test_NEGATIVE_switch_off_reads_nothing(monkeypatch):
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", False)
    st, rows = Store({"AAA": meta()}), [{"symbol": "AAA"}]
    assert st.get(["AAA"]) == {} and st.bars_calls == []
    assert DR.attach_rows(rows, blocks_fn=lambda *a, **k: pytest.fail("off")) == 0 and rows == [{"symbol": "AAA"}]


SRC = Path(DR.__file__).read_text(encoding="utf-8")


def test_the_module_is_read_only_and_imports_project_code_inside_functions():
    tree = ast.parse(SRC)
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {
        n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not {m.split(".")[0] for m in mods} & {"trading", "push", "requests", "httpx", "urllib", "orderflow", "setups"}
    top = {(n.module or "").split(".")[0] for n in tree.body if isinstance(n, ast.ImportFrom)}
    assert top == {"__future__", "collections", "datetime", "typing", "zoneinfo"}
    called = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not called & {"insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one",
                         "delete_many", "bulk_write", "load_prices", "bulk_snapshot", "closed_daily_frame", "ewm"}
