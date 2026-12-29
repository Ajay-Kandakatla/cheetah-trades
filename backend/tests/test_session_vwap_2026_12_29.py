"""One regular-session VWAP (`daytrading/session_vwap.py`, header-live spec rev 2 §2 and §5.1, 2026-12-29).

What must hold: volume × average trade price since 9:30, over volume, the same from trades and from provider minutes; only
the trades the provider's own minute bars count; a minute is whole only when nothing could have been lost from it; a trade
that cannot be used is never added and always leaves a hole. Invented prices on an invented December 2037, no network.
"""
from __future__ import annotations

import ast
import json
import math
import random
import socket
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path

import pandas as pd
import pytest

from daytrading import session_vwap as SV
from tests.test_index_header_2026_12_28 import _refuse, invented_year

ET = SV.ET
M = SV.MINUTE_MS
TUE22, THU24, FRI25, SAT26, FRI27 = date(2037, 12, 22), date(2037, 12, 24), date(2037, 12, 25), date(2037, 12, 26), date(2037, 11, 27)
SETTLE = 30_000
FIXTURE = Path(__file__).parent / "fixtures/massive_sale_conditions_2026_09_27.json"


@pytest.fixture(autouse=True)
def _sealed(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    with invented_year():
        yield


def ms(hh, mm, ss=0.0, day=TUE22):
    return int(round((datetime.combine(day, dtime(hh, mm), ET) + timedelta(seconds=ss)).timestamp() * 1000))


OPEN, CLOSE = ms(9, 30), ms(16, 0)


class Tape:
    """A book and a running sequence number; a trade arrives 50 ms after its own time unless `now` says otherwise."""

    def __init__(self, open_ms=OPEN, close_ms=CLOSE):
        self.book, self.q = SV.Book(open_ms, close_ms, SETTLE), 0

    def __call__(self, t, price, size=100, conds=(), *, q=None, now=None):
        if q is None:
            self.q = q = self.q + 1
        self.now = now if now is not None else t + 50
        return self.book.trade(self.now, t, price, size, list(conds) if isinstance(conds, tuple) else conds, q)


def started(minutes=0, price=500.0, size=100):
    """A tape running since before the open, with one trade a minute for `minutes` minutes."""
    tape = Tape()
    tape(ms(9, 29, 59.9), 499.0, 1000, [12])
    for i in range(minutes):
        tape(OPEN + i * M + 500, price, size)
    return tape


# ── A. one minute, by hand ───────────────────────────────────────────────────────────────────────────────────────
ONE_MINUTE = [(ms(9, 29, 59.9), 499.00, 1000, [12]), (ms(9, 30, 0.1), 500.00, 100, []), (ms(9, 30, 10), 500.10, 200, [14]),
              (ms(9, 30, 20), 500.20, 300, [37]), (ms(9, 30, 30), 490.00, 1000, [53]), (ms(9, 30, 40), 500.30, 400, [15]),
              (ms(9, 30, 50), 500.40, 100, [12]), (ms(9, 30, 55), 500.60, 50, [22])]


def test_one_minute_by_hand_then_a_repeat_a_late_trade_and_one_too_old():
    tape = Tape()
    for row in ONE_MINUTE:
        tape(*row)
    book, first = tape.book, tape.book.minutes[OPEN]
    assert (first.v, first.pv) == (1600, pytest.approx(790080)) and book.vwap() == pytest.approx(493.80, abs=1e-9)
    assert (first.o, first.h, first.l, first.c) == (500.00, 500.10, 500.00, 500.10) and list(book.minutes) == [OPEN]
    assert (first.h + first.l + first.c) / 3 == pytest.approx(500.066667, abs=1e-6)      # what the charts' formula would say
    assert book.completed() == [] and book.holes(ms(9, 30, 56)) == []

    assert tape(ms(9, 31, 0.05), 500.00, 100, [], q=90) == "minute" and book.vwap() == pytest.approx(494.164706, abs=1e-6)
    assert [(s, m is first) for s, m, _v in book.completed()] == [(OPEN, True)]
    assert tape(ms(9, 31, 0.05), 500.00, 100, [], q=90) == "dup" and book.vwap() == pytest.approx(494.164706, abs=1e-6)
    assert first.rev == 0 and tape(ms(9, 30, 58), 500.40, 200, [], q=91, now=ms(9, 31, 1)) == "late"
    assert (first.c, first.rev) == (500.40, 1) and book.vwap() == pytest.approx(494.821053, abs=1e-6)
    assert tape(ms(9, 30, 5), 500.90, 1, [], q=92, now=ms(9, 31, 1)) == "late" and first.c == 500.40   # late, but not the newest

    tape(ms(9, 32, 1), 500.0)
    before = book.vwap()
    assert tape(ms(9, 30, 59), 510.0, 9000, now=ms(9, 32, 2)) == "gap"
    assert book.vwap() == before and book.holes(ms(9, 32, 2)) == [OPEN] and book.completed() == []


def test_the_close_goes_by_trade_time_and_key_not_by_arrival():
    tape = started()
    tape(ms(9, 30, 5), 500.0, q=7)
    tape(ms(9, 30, 5), 501.0, q=9)
    tape(ms(9, 30, 5), 502.0, q=8)
    tape(ms(9, 30, 1), 503.0, q=6)
    m = tape.book.minutes[OPEN]
    assert (m.o, m.h, m.l, m.c, m.v) == (503.0, 503.0, 500.0, 501.0, 400)
    tape(ms(9, 30, 5), 504.0, q=("a", None, 1, 504.0, 100))        # a trade without a sequence number never raises here
    assert m.v == 500


# ── B, C. crosses ────────────────────────────────────────────────────────────────────────────────────────────────
def after(prices):
    tape = started()
    for i, p in enumerate(prices):
        tape(OPEN + i * M + 1000, p)
    tape(OPEN + len(prices) * M + 5, 500.0)
    return tape.book.completed()


def crossed(c):
    return c and (c["dir"], datetime.fromtimestamp(c["bar_ms"] / 1000, ET).strftime("%H:%M"), c["close"], round(c["vwap"], 6))


PRICES = [500.00, 499.90, 499.80, 500.40, 500.30, 500.10, 499.70, 500.10]


@pytest.mark.parametrize("n,want", [(1, None), (3, None), (4, ("up", "09:34", 500.40, 500.025)), (6, ("up", "09:34", 500.40, 500.025)),
                                    (7, ("down", "09:37", 499.70, 500.028571)), (8, ("up", "09:38", 500.10, 500.0375))])
def test_crosses(n, want):
    assert crossed(SV.last_cross(after(PRICES[:n]))) == want


def hand(pairs):
    return [(OPEN + i * M, SV.Minute(c=c, v=1.0), v) for i, (c, v) in enumerate(pairs)]


def test_a_close_at_the_vwap_by_the_printed_cent_keeps_the_side_before_it():
    at, above, below = (505.32, 505.319216), (505.40, 505.319216), (505.30, 505.319216)
    assert SV.last_cross(hand([below, at])) is None and SV.last_cross(hand([above, at, above])) is None
    got = SV.last_cross(hand([below, at, above]))
    assert (got["dir"], got["bar_ms"]) == ("up", OPEN + 3 * M)
    assert SV.last_cross(hand([at, above, at])) is None              # the first `at` starts no side
    assert SV.last_cross(hand([below, (None, 505.0), (505.4, None), above]))["bar_ms"] == OPEN + 4 * M
    assert SV.last_cross([]) is None


# ── D. against the charts' formula ───────────────────────────────────────────────────────────────────────────────
def provider_day(day, tweak=None):
    from tests.test_index_intraday_2026_12_29 import DAY_START, minutes
    df = minutes(day, DAY_START, end=dtime(17))
    if tweak:
        tweak(df)
    return df


def block(df):
    ts = pd.Timestamp(ms(10, 2), unit="ms")
    df.loc[ts, ["volume", "vwap_bar"]] = [100000.0, 480.0]


@pytest.mark.parametrize("day,hhmm,tweak,canonical,hlc3", [
    (TUE22, (9, 35), None, 505.242354, 505.231601), (TUE22, (10, 35), None, 505.326065, 505.319216),
    (TUE22, (16, 0), None, 505.969215, 505.962478), (THU24, (13, 0), None, 505.605077, 505.598310),
    (TUE22, (10, 2), block, 505.258456, 505.251573), (TUE22, (10, 3), block, 488.219562, 505.252761),
    (TUE22, (10, 35), block, 492.426693, 505.286095)])
def test_known_answers_and_the_charts_formula(day, hhmm, tweak, canonical, hlc3):
    from chart_maps.gajjala_watch.vwap import minute_vwap
    df, (lo, hi), upto = provider_day(day, tweak), SV.window(day), ms(*hhmm, day=day)
    book = SV.Book(lo, hi, SETTLE)
    book.fill(SV.rows_of(df, lo, hi + 60 * M), upto)
    assert book.vwap() == pytest.approx(canonical, abs=1e-6)
    assert book.completed()[-1][0] == upto - M and book.completed()[-1][2] == pytest.approx(canonical, abs=1e-6)
    line = SV.series(df, lo, hi)
    assert line[pd.Timestamp(upto - M, unit="ms")] == pytest.approx(canonical, abs=1e-6) and len(line) == (hi - lo) // M
    chart = minute_vwap(df, day.isoformat(), rth_close=pd.Timestamp(hi, unit="ms"))
    assert chart[pd.Timestamp(upto - M, unit="ms")] == pytest.approx(hlc3, abs=1e-6)


def test_NEGATIVE_the_series_ends_at_a_row_it_cannot_use():
    df = provider_day(TUE22)
    df.loc[pd.Timestamp(ms(9, 40), unit="ms"), "vwap_bar"] = math.nan
    line = SV.series(df, OPEN, CLOSE)
    assert line.notna().sum() == 10 and line.iloc[10:].isna().all()
    assert len(SV.series(None, OPEN, CLOSE)) == 0


# ── E. trades = minutes, against a list typed out of the provider's condition table ──────────────────────────────
IN_BAR = [([], True), ([14], True), ([37], True), ([14, 37], True), ([41], True), ([2], True), ([53], True), ([10], True), ([8], True),
          ([17], True), ([25], True), ([12], False), ([12, 37], False), ([13], False), ([22], False), ([15], False), ([16], False),
          ([38], False), ([14, 12], False), ([7], True)]


@pytest.mark.parametrize("shuffled", [False, True])
def test_a_day_of_trades_equals_the_minutes_they_make(shuffled):
    rnd = random.Random(7)
    tape, pv, v, q = started(), 0.0, 0.0, 1000
    for i in range(390):
        trades = []
        for _ in range(40):
            q += 1
            conds, in_bar = rnd.choice(IN_BAR)
            price, size = round(500 + 0.004 * i + rnd.uniform(-0.2, 0.2), 4), rnd.choice([1, 10, 100, 250.5, 1000])
            trades.append((OPEN + i * M + rnd.randrange(M), price, size, conds, q))
            if in_bar:
                pv, v = pv + price * size, v + size
        rnd.shuffle(trades) if shuffled else trades.sort()
        for t, price, size, conds, key in trades:
            assert tape(t, price, size, conds, q=key, now=OPEN + (i + 1) * M - 1) in (None, "minute")
        assert tape.book.vwap() == pytest.approx(pv / v, abs=1e-9)
    tape(CLOSE + 10, 500.0, 5, [12])
    done = tape.book.completed()
    assert len(done) == 390 and done[-1][2] == pytest.approx(pv / v, abs=1e-9) and tape.book.holes(CLOSE + M) == []


# ── F. which trades count ────────────────────────────────────────────────────────────────────────────────────────
def test_every_condition_against_the_providers_own_table():
    rows = json.loads(FIXTURE.read_text())["results"]
    assert len(rows) == 40
    for r in rows:
        rule = r["consolidated"]
        volume = rule["updates_volume"] and r["id"] not in (12, 13, 22)
        assert SV.counts([r["id"]]) is volume, r["name"]
        assert SV.sets_price([r["id"]]) is bool(volume and rule["updates_open_close"]), r["name"]
    for code in (15, 16, 38):
        assert not SV.counts([code]) and not SV.sets_price([code])
    assert SV.counts(None) and SV.sets_price(None) and SV.counts([]) and SV.sets_price([])
    assert not SV.counts("x") and not SV.counts([{}]) and not SV.counts([None])


def test_NEGATIVE_an_unreadable_list_never_changes_the_rule_for_a_good_one():
    SV._RULES.clear()
    assert not SV.counts([14.0]) and SV.counts([14]) and not SV.counts(["14"])


# ── G. the session ───────────────────────────────────────────────────────────────────────────────────────────────
def test_the_window():
    assert SV.window(TUE22) == (OPEN, CLOSE)
    for day in (THU24, FRI27):
        assert SV.window(day) == (ms(9, 30, day=day), ms(13, 0, day=day))
    assert SV.window(FRI25) is None and SV.window(SAT26) is None
    assert SV.window(date(2028, 1, 3)) is None                       # a Monday, but no holiday row for 2028


# ── H. empty and missing minutes ─────────────────────────────────────────────────────────────────────────────────
def rows(upto, skip=(), start=OPEN):
    return [(t, 500.0, 500.0, 500.0, 500.0, 100.0, 500.0) for t in range(start, upto, M) if t not in skip]


def test_an_empty_minute_is_a_fact_only_inside_a_run():
    tape = started(3)
    tape(OPEN + 5 * M + 100, 500.0)                                  # nothing traded at 9:33 and 9:34
    assert tape.book.holes(OPEN + 5 * M + 200) == [] and len(tape.book.completed()) == 5
    tape.book.restart(OPEN + 5 * M + 300)
    tape(OPEN + 7 * M + 100, 500.0)                                  # the run starts at 9:38
    tape(OPEN + 9 * M + 100, 500.0)
    assert tape.book.holes(OPEN + 9 * M + 200) == [OPEN + k * M for k in (5, 6, 7)]
    assert len(tape.book.completed()) == 5


def test_a_run_opens_at_the_next_minute_by_the_later_of_the_two_clocks():
    tape = Tape()
    tape(ms(10, 2, 59.9), 500.0, now=ms(10, 3, 0.2))                 # printed at 10:02, received at 10:03: 10:03 has begun
    tape(ms(10, 5, 1), 500.0)
    assert not tape.book.confirmed(ms(10, 3)) and tape.book.confirmed(ms(10, 4))
    assert tape.book.vwap() is None                                  # nothing held for 9:30


def test_a_fill_confirms_an_empty_minute_only_with_a_later_row_and_no_trade_held():
    book, gone = SV.Book(OPEN, CLOSE, SETTLE), OPEN + 4 * M
    book.fill(rows(OPEN + 10 * M, skip=(gone, OPEN + 9 * M)), OPEN + 10 * M)
    assert book.holes(OPEN + 10 * M) == [OPEN + 9 * M, OPEN + 10 * M]   # 9:34 is empty, 9:39 may only be late
    assert len(book.completed()) == 9

    tape = Tape()
    tape(gone + 500, 500.0, now=gone + 600)                          # connected in the middle of 9:34
    tape.book.fill(rows(OPEN + 10 * M, skip=(gone,)), OPEN + 10 * M)
    assert tape.book.holes(OPEN + 9 * M) == [gone] and len(tape.book.completed()) == 4


def test_NEGATIVE_volume_without_an_average_price_is_no_row_and_no_empty_minute():
    df = provider_day(TUE22)
    df.loc[pd.Timestamp(ms(9, 40), unit="ms"), "vwap_bar"] = math.nan
    df.loc[pd.Timestamp(ms(9, 41), unit="ms"), "volume"] = -5.0
    df.loc[pd.Timestamp(ms(9, 42), unit="ms"), "volume"] = math.nan
    book = SV.Book(OPEN, CLOSE, SETTLE)
    got = SV.rows_of(df, OPEN, CLOSE)
    assert [r[0] for r in got if r[5] is None] == [ms(9, 40), ms(9, 41), ms(9, 42)] and len(got) == 390
    book.fill(got, ms(10, 0))
    assert [h for h in book.holes(ms(9, 59))] == [ms(9, 40), ms(9, 41), ms(9, 42)] and len(book.completed()) == 10
    assert all(r[6] is None for r in SV.rows_of(df.drop(columns="vwap_bar"), OPEN, CLOSE))
    assert SV.rows_of(None, OPEN, CLOSE) == [] == SV.rows_of(df.iloc[:0], OPEN, CLOSE)


def test_a_fill_never_touches_a_minute_that_had_not_ended():
    tape = started(6)
    tape.book.fill([(t, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0) for t in range(OPEN, CLOSE, M)], OPEN + 3 * M)
    assert [m.src for _t, m in sorted(tape.book.minutes.items())] == ["P"] * 3 + ["T"] * 3


def test_the_check_compares_only_minutes_the_trades_had_whole():
    tape = started(3)
    tape.book.restart(OPEN + 2 * M + 600)                            # 9:32 is in doubt: its difference says nothing
    got = tape.book.fill([(OPEN + k * M, 500.0, 500.0, 500.0, 500.0, 100.0, vw) for k, vw in enumerate((500.0, 500.02, 400.0))], OPEN + 3 * M)
    assert got == {"minutes": 2, "max_vwap_diff": pytest.approx(0.02)}
    assert tape.book.fill(rows(OPEN + 3 * M), OPEN + 3 * M) == {"minutes": 0, "max_vwap_diff": None}   # provider against provider


def test_a_revision_is_counted_only_when_the_minute_changes():
    book = SV.Book(OPEN, CLOSE, SETTLE)
    for vw, rev in ((500.0, 0), (500.0, 0), (500.1, 1)):
        book.fill([(OPEN, 500.0, 500.0, 500.0, 500.0, 100.0, vw)], OPEN + M)
        assert book.minutes[OPEN].rev == rev


def test_keys_are_kept_for_two_minutes_at_most():
    tape = started()
    for i in range(50):
        for k in range(5):
            tape(OPEN + i * M + 100 * k + 1, 500.0)
        assert len(tape.book._keys) <= 2 and sum(map(len, tape.book._keys.values())) <= 10


# ── I. a trade that may be lost ──────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_stamp_from_the_future_is_refused_and_does_not_freeze_the_book():
    tape = started(30)
    now = OPEN + 30 * M + 100
    assert tape(OPEN + 40 * M + 500, 500.0, now=now) == "gap"
    for i in range(30, 39):
        assert tape(OPEN + i * M + 500, 510.0, 1000) in (None, "minute")
    book = tape.book
    assert book.vwap() == pytest.approx(507.50, abs=1e-9)            # rev 1 of the design froze at 500.00
    assert book.holes(OPEN + 38 * M + 600) == [OPEN + 30 * M] and len(book.completed()) == 30
    assert book.holes(OPEN + 40 * M + 600)[-1] == OPEN + 40 * M      # its own minute too: our clock may be the late one


def test_a_stamp_a_little_ahead_is_taken_and_the_minute_it_ended_stays_open_to_late_trades():
    tape = started(1)
    assert tape(ms(9, 31, 14), 501.0, now=ms(9, 30, 45)) == "minute"
    assert tape(ms(9, 30, 46), 502.0) == "late" and tape.book.minutes[OPEN].c == 502.0
    assert tape(ms(9, 31, 30.2), 501.0, now=ms(9, 31, 0)) == "gap"


class Evil(float):
    """Reads as a price, fails when it is weighed."""

    def __mul__(self, other):
        raise RuntimeError("between volume and value")


BAD = {"size x": dict(size="x"), "size nan": dict(size=math.nan), "size negative": dict(size=-1), "size none": dict(size=None),
       "price nan": dict(price=math.nan), "price zero": dict(price=0), "price none": dict(price=None), "conds text": dict(conds="12"),
       "conds item": dict(conds=[None]), "no time": dict(t=None), "time text": dict(t="x")}


@pytest.mark.parametrize("name", list(BAD))
def test_NEGATIVE_an_unreadable_trade_is_not_added_and_leaves_a_hole_that_only_a_fill_closes(name):
    tape = started(5)
    before, now = tape.book.vwap(), OPEN + 4 * M + 700
    e = {"t": OPEN + 4 * M + 600, "price": 510.0, "size": 9000, "conds": [], **BAD[name]}
    assert tape.book.trade(now, e["t"], e["price"], e["size"], e["conds"], 999) == "gap"
    assert tape.book.vwap() == before and tape.book.holes(now) == [OPEN + 4 * M]
    tape(OPEN + 5 * M + 100, 500.0)
    tape(OPEN + 6 * M + 100, 500.0)
    assert tape.book.holes(OPEN + 6 * M + 200) == [OPEN + 4 * M] and len(tape.book.completed()) == 4   # trades never heal it
    tape.book.fill([(t, 501.0, 501.0, 501.0, 501.0, 200.0, 501.0) for t in range(OPEN, OPEN + 5 * M, M)], OPEN + 5 * M)
    assert tape.book.holes(OPEN + 6 * M + 200) == [] and tape.book.vwap() == pytest.approx((5 * 200 * 501 + 200 * 500) / 1200)


def test_NEGATIVE_an_unreadable_trade_is_a_hole_in_its_own_minute_also_when_it_arrives_in_the_next():
    tape = started(1)
    assert tape(ms(9, 30, 59.9), 510.0, 9000, "junk", now=ms(9, 31, 0.1)) == "gap"
    tape(ms(9, 31, 1), 500.0)
    tape(ms(9, 32, 1), 500.0)
    assert not tape.book.confirmed(OPEN) and tape.book.completed() == []
    assert tape.book.holes(ms(9, 32, 2)) == [OPEN, OPEN + M]         # and the minute of receipt, as before
    for t in (OPEN - 1, CLOSE + 5, None, "x", math.nan):             # no minute of the session: only the one of receipt
        late = started(3)
        assert late.book.trade(OPEN + 2 * M + 700, t, 510.0, 9000, "junk", 999) == "gap"
        assert late.book.holes(OPEN + 2 * M + 800) == [OPEN + 2 * M]


def test_NEGATIVE_a_fault_half_way_changes_no_sum():
    tape = started(5)
    m = tape.book.minutes[OPEN + 4 * M]
    held = (m.v, m.pv, m.c, m.rev)
    with pytest.raises(RuntimeError):
        tape(OPEN + 4 * M + 600, Evil(510.0), 9000)
    assert (m.v, m.pv, m.c, m.rev) == held


@pytest.mark.parametrize("bad", [dict(size="x"), dict(price=None), dict(t=None), dict(t=ms(15, 0))])
def test_NEGATIVE_an_unreadable_trade_that_would_not_count_makes_no_hole(bad):
    tape = started(5)
    e = {"t": OPEN + 4 * M + 600, "price": 510.0, "size": 9000, **bad}
    assert tape.book.trade(OPEN + 4 * M + 700, e["t"], e["price"], e["size"], [15], 999) is None
    assert tape.book.holes(OPEN + 4 * M + 800) == []


def test_NEGATIVE_a_trade_into_a_provider_minute_is_never_added_twice():
    tape = started(5)
    tape.book.fill(rows(OPEN + 4 * M), OPEN + 4 * M)
    v = sum(m.v for m in tape.book.minutes.values())
    assert tape(OPEN + 3 * M + 500, 500.0, q=5, now=OPEN + 4 * M + 900) == "dup"
    assert tape(OPEN + 3 * M + 900, 500.0, now=OPEN + 4 * M + 950) == "gap"
    assert sum(m.v for m in tape.book.minutes.values()) == v and tape.book.holes(OPEN + 4 * M + 960) == [OPEN + 3 * M]


def test_a_restart_ends_the_run_and_a_silent_stream_is_a_hole_after_the_settle_time():
    tape = started(5)
    now = OPEN + 4 * M
    assert tape.book.holes(now + M + SETTLE - 1) == [] and tape.book.holes(now + M + SETTLE) == [now]
    tape(OPEN + 6 * M + 100, 500.0)                                  # they came after all, on the same connection
    assert tape.book.holes(OPEN + 6 * M + 200) == []
    tape.book.restart(OPEN + 6 * M + 300)
    assert not tape.book.running and tape.book.holes(OPEN + 7 * M) == [OPEN + 6 * M, OPEN + 7 * M]


def test_a_stream_that_breaks_after_the_minute_ended_leaves_that_minute_a_hole():
    tape = started(5)
    tape.book.restart(OPEN + 5 * M + 10)                             # no trade of 9:35 had shown 9:34 to be over
    assert tape.book.holes(OPEN + 5 * M + 20) == [OPEN + 4 * M, OPEN + 5 * M]


def test_a_restart_takes_back_a_minute_that_a_trade_stamped_ahead_had_ended():
    tape = started(1)
    tape(ms(9, 31, 5), 500.0, now=ms(9, 30, 40))
    assert tape.book.confirmed(OPEN)
    tape.book.restart(ms(9, 30, 45))                                 # whatever printed in 9:30's last 15 s is lost
    assert tape.book.holes(ms(9, 30, 45)) == [OPEN] and tape.book.completed() == []


def test_nothing_outside_the_session_is_in_it():
    early = Tape()
    early(OPEN - 1, 900.0, 10 ** 6)                                  # an ordinary trade a millisecond before the open
    assert early.book.minutes == {}
    tape = started(1)
    tape(CLOSE - 1, 500.0)
    v = sum(m.v for m in tape.book.minutes.values())
    assert tape(CLOSE, 900.0, 10 ** 6, [8]) == "minute" and tape(CLOSE + 5 * M, 900.0) is None
    assert sum(m.v for m in tape.book.minutes.values()) == v
    assert tape.book.holes(CLOSE + 10 * M) == [] and len(tape.book.completed()) == 390


# ── the hand-run check (never run against the provider here) ──────────────────────────────────────────────────────
def test_the_check_script_adds_up_the_minute_and_says_what_it_asked(monkeypatch, capsys):
    from daytrading import data as D
    from scripts import session_vwap_check as CHECK
    stored = [{"price": 500.0, "size": 100, "conditions": [14]}, {"price": 500.2, "size": 1, "decimal_size": "0.5"},
              {"price": 490.0, "size": 1000, "conditions": [53]}, {"price": 510.0, "size": 9000, "conditions": [15]}]
    pages = [{"results": [{"v": 1}]}, {"results": stored[:2], "next_url": "more"}, {"results": stored[2:]}]
    asked = []

    class Answer:
        status_code = 200

        def __init__(self, body):
            self.json = lambda: body
    monkeypatch.setattr(D, "_http_get", lambda url, **k: asked.append(url) or Answer(pages[len(asked) - 1]))
    monkeypatch.setattr("massive_keys.stocks_key", lambda: "not-a-key")
    assert CHECK.main(["spy", "2037-12-22", "09:30"]) == 0 and len(asked) == 3 and f"/{OPEN}/{OPEN}" in asked[0]
    said = capsys.readouterr().out
    assert "4 stored trades, 3 GETs" in said and "not-a-key" not in said
    assert CHECK.summary(stored) == {"v": 1100.5, "vw": round((50000 + 250.1 + 490000) / 1100.5, 4), "o": 500.0, "c": 500.2, "n": 3}


# ── the module ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_module_is_pure():
    src = Path(SV.__file__).read_text()
    tree = ast.parse(src)
    top = {(n.module if isinstance(n, ast.ImportFrom) else n.names[0].name) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))}
    assert top == {"__future__", "math", "datetime", "typing", "zoneinfo"}
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not [m for m in mods if m.startswith(("sepa", "trading", "live_"))]
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {"now", "time", "monotonic", "utcnow", "requests", "open", "_fetch_massive_minute"} - {"now"}
    assert "datetime.now" not in src and "time.time" not in src
