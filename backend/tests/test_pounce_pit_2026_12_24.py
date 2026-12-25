"""Pounce pit.py — the point-in-time checks alone (spec_CDE rev 4 §D3b), for the eq slices landing 2026-12-24.

LANDED 2026-12-24 (eq slices, spec common_watch §9, slice 3): these six tests are copied verbatim from the source tree's
tests/test_pounce_replay_pit_2026_12_23.py, which also drives scripts/pounce_replay.py, trading/pounce/enablement.py and
the planner test builders — none of which land. `_quote` is copied from tests/test_pounce_planner_2026_12_23.py:233.
Pure: no clock, no I/O, no Mongo, no network. Negatives sit beside each positive."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from trading.pounce import exits as EX
from trading.pounce import pit
from trading.pounce import session as SS

UTC = timezone.utc
ET = SS.ET
TUE = date(2026, 12, 22)


def et(d: date, hh: int, mm: int, ss: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=ET).astimezone(UTC)


def dd(x) -> Decimal:
    return Decimal(str(x))


def _quote(bid, ask, t, *, bs=500, as_=500, basis="live_nbbo"):
    return {"bid": Decimal(str(bid)), "ask": Decimal(str(ask)), "bid_size": bs, "ask_size": as_, "quote_t": t,
            "source": "test", "basis": basis}


# ═════════════════════════════════════════════ pit
def test_pit_future_bar_raises():
    now = et(TUE, 10, 0, 30)
    closed = {"bars": [(et(TUE, 9, 59), 1, 1, 1, 1, 1)], "through_t": et(TUE, 10, 0)}
    pit.assert_closed_by(closed, now, 30, 1)                       # 09:59 closes 10:00, settled 10:00:30: ok
    with pytest.raises(pit.FutureBar):
        pit.assert_closed_by({"bars": [(et(TUE, 10, 0), 1, 1, 1, 1, 1)], "through_t": None}, now, 30, 1)
    with pytest.raises(pit.FutureBar):                             # a 5-min bar 09:55 closes 10:00 + 30 s settle
        pit.assert_closed_by({"bars": [(et(TUE, 9, 55), 1, 1, 1, 1, 1)]}, now - timedelta(seconds=1), 30, 5)
    with pytest.raises(pit.FutureBar):
        pit.assert_closed_by({"bars": [], "through_t": now + timedelta(seconds=1)}, now, 30, 1)


def test_NEGATIVE_pit_refuses_naive_time_and_a_missing_frame():
    with pytest.raises(ValueError):
        pit.assert_closed_by({"bars": []}, datetime(2026, 12, 22, 10, 0), 30, 1)
    for bad in (0, None, True, 1.0):
        with pytest.raises(ValueError):
            pit.assert_closed_by({"bars": []}, et(TUE, 10, 0), 30, bad)


def test_pit_closed_only_cut_always_passes_its_own_assert():
    rows = [(et(TUE, 9, 30) + timedelta(minutes=i), 1, 1, 1, 1, 1) for i in range(60)]
    for now in (et(TUE, 9, 45, 29), et(TUE, 9, 45, 31), et(TUE, 10, 40)):
        cut = pit.closed_only(rows, now, 30, 1, through_t=et(TUE, 16, 0))
        pit.assert_closed_by(cut, now, 30, 1)
        assert all(b[0] + timedelta(minutes=1, seconds=30) <= now for b in cut["bars"])
        assert cut["through_t"] <= now - timedelta(seconds=30)
    assert pit.closed_only(rows, et(TUE, 9, 45), 30, 1, through_t=et(TUE, 9, 40))["through_t"] == et(TUE, 9, 40)


@pytest.mark.parametrize("start,now,minutes", [
    (et(TUE, 9, 59), et(TUE, 10, 0, 30), 1), (et(TUE, 9, 59), et(TUE, 10, 0, 29), 1),
    (et(TUE, 9, 55), et(TUE, 10, 0, 30), 5), (et(TUE, 9, 55), et(TUE, 10, 0, 29), 5)])
def test_pit_parity_with_the_exits_local_copy(start, now, minutes):
    """spec_CDE M9: exits/__init__.py carries a local copy until merge — both must agree."""
    bars = {"bars": [(start, 1, 1, 1, 1, 1)], "through_t": None}
    a = b = None
    try:
        pit.assert_closed_by(bars, now, 30, minutes)
    except pit.FutureBar:
        a = "raise"
    try:
        EX.assert_closed_by(bars, now, 30, minutes)
    except EX.FutureBar:
        b = "raise"
    assert a == b


def test_pit_quote_at_never_returns_a_later_quote():
    t = et(TUE, 10, 0)
    qs = [_quote("1", "1.01", t - timedelta(seconds=10)), _quote("2", "2.01", t),
          _quote("3", "3.01", t + timedelta(seconds=1))]
    assert pit.quote_at(qs, t)["bid"] == dd("2")
    assert pit.quote_at(qs, t - timedelta(seconds=1))["bid"] == dd("1")
    assert pit.quote_at(qs, t - timedelta(seconds=11)) is None
    with pytest.raises(pit.FutureQuote):
        pit.assert_quote_by(qs[2], t)
    assert [q["bid"] for q in pit.quotes_between(qs, t, t + timedelta(seconds=1))] == [dd("2")]


def test_NEGATIVE_a_1m_bar_closing_after_decide_t_raises_in_pit():
    decide = SS.luk_decide_t(TUE)
    with pytest.raises(pit.FutureBar):
        pit.assert_closed_by({"bars": [(decide, 1, 1, 1, 1, 1)]}, decide + timedelta(seconds=30), 30, 1)
