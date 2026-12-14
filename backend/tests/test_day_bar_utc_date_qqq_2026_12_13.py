"""2026-12-13 — a Massive day agg is dated by its UTC calendar date, never by an ET conversion.

Massive /v2/aggs day bars changed their `t` stamp at the 2026-12-07 bar: through Fri 12-04 t = 05:00 UTC (00:00 ET);
from Mon 12-07 t = 02:00 UTC (Sun 21:00 ET, the open of Massive's overnight session). OHLC unchanged (RTH). The UTC
calendar date is the trade date under BOTH stamps; the ET date of the new stamp is the day BEFORE. Two readers dated
by ET and went blind from 12-07:
  - qqq_flow_ledger._daily_bar → day d-1 → grade_row rejects it → close / next_open pending forever;
  - qqq_flow.ensure_prev_close → bd = pmd-1 → early return → prev_close None on 12-08..12-11.
Every fetch here is a fake; nothing touches Mongo or the network.
"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from daytrading import data as DD
from orderflow import qqq_flow as QF
from orderflow import qqq_flow_ledger as L

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
FRI = date(2026, 12, 4)
SAT = date(2026, 12, 5)
SUN = date(2026, 12, 6)
MON = date(2026, 12, 7)
TUE = date(2026, 12, 8)


def old_stamp(d: date) -> datetime:
    """Through 2026-12-04: 05:00 UTC = 00:00 ET of the trade date (EST)."""
    return datetime(d.year, d.month, d.day, 5, 0)


def new_stamp(d: date) -> datetime:
    """From 2026-12-07: 02:00 UTC = 21:00 ET of the calendar day BEFORE the trade date."""
    return datetime(d.year, d.month, d.day, 2, 0)


def day_frame(stamps, o=100.0, c=101.0, *, aware=None) -> pd.DataFrame:
    idx = pd.DatetimeIndex(stamps, name="ts_utc")
    if aware is not None:
        idx = idx.tz_localize("UTC").tz_convert(aware)
    n = len(stamps)
    return pd.DataFrame({"open": [o] * n, "close": [c] * n}, index=idx)


def fake_fetch(frames, calls=None):
    def fetch(symbol, d0, d1, cb=None, *, multiplier=1, timespan="minute", adjusted=True):
        if calls is not None:
            calls.append((symbol, d0, d1, timespan, adjusted))
        assert timespan == "day", "only the day agg is asked for here"
        return frames.get(d0)
    return fetch


def test_the_new_stamp_really_is_the_day_before_in_et():
    """Guards the fixtures: without this the 02:00 UTC cases would not exercise the regression."""
    t = pd.Timestamp(new_stamp(MON)).tz_localize("UTC")
    assert t.tz_convert(ET).date() == SUN and t.date() == MON
    t = pd.Timestamp(old_stamp(FRI)).tz_localize("UTC")
    assert t.tz_convert(ET).date() == FRI and t.date() == FRI


# ── qqq_flow_ledger._daily_bar ───────────────────────────────────────────────
def test_daily_bar_old_0500_utc_stamp_keeps_the_trade_date(monkeypatch):
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({FRI: day_frame([old_stamp(FRI)], 640.0, 642.5)}))
    assert L._daily_bar("QQQ", FRI) == {"day": "2026-12-04", "open": 640.0, "close": 642.5}


@pytest.mark.parametrize("d", [MON, TUE, date(2026, 12, 11)])
def test_daily_bar_new_0200_utc_stamp_gives_the_trade_date_not_the_day_before(monkeypatch, d):
    calls = []
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({d: day_frame([new_stamp(d)], 646.74, 644.16)}, calls))
    assert L._daily_bar("QQQ", d) == {"day": d.isoformat(), "open": 646.74, "close": 644.16}
    assert calls == [("QQQ", d, d, "day", True)]


def test_daily_bar_tz_aware_et_index_at_sunday_2100_is_monday(monkeypatch):
    """A tz-aware index (ET) holding the new stamp is still dated by its UTC date."""
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: day_frame([new_stamp(MON)], aware=ET)}))
    assert L._daily_bar("QQQ", MON)["day"] == "2026-12-07"


def test_daily_bar_picks_the_asked_day_from_a_mixed_old_new_frame(monkeypatch):
    frame = pd.concat([day_frame([old_stamp(FRI)], 1.0, 2.0), day_frame([new_stamp(MON)], 3.0, 4.0)])
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: frame, FRI: frame}))
    assert L._daily_bar("QQQ", MON) == {"day": "2026-12-07", "open": 3.0, "close": 4.0}
    assert L._daily_bar("QQQ", FRI) == {"day": "2026-12-04", "open": 1.0, "close": 2.0}


def test_NEGATIVE_daily_bar_of_another_day_keeps_its_own_date(monkeypatch):
    """A weekend-dated bar asked for Monday comes back dated Saturday — never relabelled as the asked day."""
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: day_frame([new_stamp(SAT)])}))
    assert L._daily_bar("QQQ", MON)["day"] == "2026-12-05"


def test_NEGATIVE_daily_bar_empty_or_none_is_none(monkeypatch):
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: day_frame([])}))
    assert L._daily_bar("QQQ", MON) is None
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({}))
    assert L._daily_bar("QQQ", MON) is None


# ── the caller check (grade_row, qqq_flow_ledger.py "str(bar.get('day')) != want") ─────────────────────────────
def _row():
    entry_at = datetime(2026, 12, 7, 10, 3, tzinfo=ET).isoformat()
    return {"day": "2026-12-07", "qqq": {"px": 640.0},
            "grade": {"entry": {"at": entry_at, "px": 642.0},
                      "close": {"state": "pending"}, "next_open": {"state": "pending"}}}


def _bar(monkeypatch, d, stamp, o, c):
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({d: day_frame([stamp], o, c)}))
    return L._daily_bar("QQQ", d)


def test_grade_row_grades_close_and_next_open_from_new_stamp_bars(monkeypatch):
    close_bar = _bar(monkeypatch, MON, new_stamp(MON), 646.74, 644.16)
    next_bar = _bar(monkeypatch, TUE, new_stamp(TUE), 645.0, 650.0)
    g = L.grade_row(_row(), None, close_bar, next_bar, datetime(2026, 12, 8, 20, 30, tzinfo=ET))
    assert g["close"]["state"] == "graded" and g["close"]["px"] == 644.16
    assert g["next_open"]["state"] == "graded" and g["next_open"]["px"] == 645.0
    assert g["next_open"]["day"] == "2026-12-08"


def test_grade_row_still_grades_from_an_old_stamp_bar(monkeypatch):
    close_bar = _bar(monkeypatch, MON, old_stamp(MON), 646.74, 644.16)
    g = L.grade_row(_row(), None, close_bar, None, datetime(2026, 12, 7, 20, 30, tzinfo=ET))
    assert g["close"]["state"] == "graded" and g["close"]["px"] == 644.16


@pytest.mark.parametrize("stamp", [new_stamp(SUN), old_stamp(SUN), new_stamp(SAT), new_stamp(FRI), old_stamp(TUE)])
def test_NEGATIVE_grade_row_rejects_a_weekend_or_wrong_day_close_bar(monkeypatch, stamp):
    close_bar = _bar(monkeypatch, MON, stamp, 1.0, 999.0)
    assert close_bar["day"] != "2026-12-07"
    g = L.grade_row(_row(), None, close_bar, None, datetime(2026, 12, 7, 20, 30, tzinfo=ET))
    assert g["close"] == {"state": "pending"}


def test_NEGATIVE_grade_row_rejects_a_next_open_bar_of_the_row_day_itself(monkeypatch):
    next_bar = _bar(monkeypatch, TUE, new_stamp(MON), 1.0, 2.0)
    g = L.grade_row(_row(), None, None, next_bar, datetime(2026, 12, 8, 20, 30, tzinfo=ET))
    assert g["next_open"] == {"state": "pending"}


# ── qqq_flow.ensure_prev_close ───────────────────────────────────────────────
class _Coll:
    def __init__(self):
        self.sets = []

    def update_one(self, flt, upd, upsert=False):
        self.sets.append((flt["_id"], dict(upd.get("$set") or {})))


@pytest.fixture()
def coll(monkeypatch):
    c = _Coll()
    monkeypatch.setattr(QF, "_coll", lambda: c)
    return c


def test_prev_close_from_a_new_0200_utc_stamp(monkeypatch, coll):
    calls = []
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: day_frame([new_stamp(MON)], c=91.5)}, calls))
    QF.ensure_prev_close(TUE, "NVDA")
    assert calls == [("NVDA", MON, MON, "day", True)]
    assert coll.sets == [(QF.state_id(TUE, "NVDA", "live"), {"prev_close": 91.5, "prev_close_day": "2026-12-07"})]


def test_prev_close_from_an_old_0500_utc_stamp(monkeypatch, coll):
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({FRI: day_frame([old_stamp(FRI)], c=90.25)}))
    QF.ensure_prev_close(MON, "NVDA")
    assert coll.sets == [(QF.state_id(MON, "NVDA", "live"), {"prev_close": 90.25, "prev_close_day": "2026-12-04"})]


def test_prev_close_from_a_tz_aware_et_index(monkeypatch, coll):
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: day_frame([new_stamp(MON)], c=7.0, aware=ET)}))
    QF.ensure_prev_close(TUE, "NVDA")
    assert coll.sets == [(QF.state_id(TUE, "NVDA", "live"), {"prev_close": 7.0, "prev_close_day": "2026-12-07"})]


@pytest.mark.parametrize("stamp", [new_stamp(FRI), old_stamp(SUN), new_stamp(SAT), new_stamp(TUE)])
def test_NEGATIVE_prev_close_from_a_wrong_day_or_weekend_bar_is_never_written(monkeypatch, coll, stamp):
    """Asked for Tuesday's prev close (= Monday): Friday, a weekend day, or Tuesday itself never count."""
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: day_frame([stamp], c=50.0)}))
    QF.ensure_prev_close(TUE, "NVDA")
    assert coll.sets == []


def test_NEGATIVE_prev_close_zero_or_missing_close_is_never_written(monkeypatch, coll):
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: day_frame([new_stamp(MON)], c=0.0)}))
    QF.ensure_prev_close(TUE, "NVDA")
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_fetch({MON: day_frame([])}))
    QF.ensure_prev_close(TUE, "NVDA")
    assert coll.sets == []
