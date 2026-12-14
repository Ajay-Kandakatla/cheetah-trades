"""⇄ TV-style chart 1D bars — dated by the stamp's UTC date (fix 2026-12-13).

Massive moved a day aggregate's `t` at the 12-07 bar: through Fri 12-04 it was 05:00 UTC (00:00 ET); from Mon 12-07 it
is 02:00 UTC (Sun 21:00 ET, the overnight open of the trade date). `columns` took the ET date of the stamp, so every 1D
bar from 12-07 was drawn one day early (Monday at Sunday). The fix dates a 1D bar by the UTC date of its stamp; the
intraday frames keep the ET wall clock of the START, byte for byte.

Every outside call is injected; NEGATIVE cases throughout.

Mutation checks run by hand (purge __pycache__ first), each one turned this file red:
  * revert the 1D line to the ET date (`s.date() for s in starts`) → the 02:00 UTC tests fail
  * date the intraday frames by UTC too                                → the intraday byte-identity tests fail
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps import tvc_bars as T
from daytrading import data as D

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")


def utc(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=UTC)


def midnight_x(d: date) -> int:
    return calendar.timegm(datetime(d.year, d.month, d.day).timetuple())


def wall_x(start) -> int:
    """The pre-fix intraday x, computed independently: the ET wall clock of the START written as-if-UTC."""
    return calendar.timegm(start.astimezone(ET).replace(tzinfo=None).timetuple())


def frame(starts, *, aware=False):
    idx = pd.DatetimeIndex([s.astimezone(UTC) for s in starts])
    if not aware:
        idx = idx.tz_localize(None)
    n = len(starts)
    px = [10.0 + i for i in range(n)]
    return pd.DataFrame({"open": px, "high": [p * 1.01 for p in px], "low": [p * 0.99 for p in px], "close": px,
                         "volume": [100.0] * n}, index=idx)


def x_dates(cols):
    return [datetime.utcfromtimestamp(x).date() for x in cols["bars"]["x"]]


@pytest.fixture(autouse=True)
def _clean():
    T.reset()
    D.clear_fetch_failed()
    yield
    T.reset()
    D.clear_fetch_failed()


# ── the trade-date week the stamp changed (Fri 12-04 old 05:00 UTC, Mon 12-07 … Fri 12-11 new 02:00 UTC) ─────────
OLD = [utc(2026, 12, d, 5) for d in (1, 2, 3, 4)]
NEW = [utc(2026, 12, d, 2) for d in (7, 8, 9, 10, 11)]
TRADE = [date(2026, 12, d) for d in (1, 2, 3, 4, 7, 8, 9, 10, 11)]


def test_old_05utc_daily_stamps_plot_on_the_trade_date():
    got = T.columns(frame(OLD), "1D")
    assert x_dates(got) == TRADE[:4]
    assert got["bars"]["x"] == [midnight_x(d) for d in TRADE[:4]] and got["dropped"] == 0


def test_new_02utc_daily_stamps_plot_on_the_trade_date_not_the_evening_before():
    got = T.columns(frame(NEW), "1D")
    assert x_dates(got) == TRADE[4:]
    assert got["bars"]["x"] == [midnight_x(d) for d in TRADE[4:]]
    assert date(2026, 12, 6) not in x_dates(got)                                   # NEG: Monday is not drawn on Sunday


def test_mixed_week_across_the_stamp_change_is_every_trade_date_once_and_t_is_untouched():
    st = OLD + NEW
    got = T.columns(frame(st), "1D")
    assert x_dates(got) == TRADE and got["dropped"] == 0
    assert got["bars"]["t"] == [int(s.timestamp()) for s in st]                    # t stays the provider START
    assert got["bars"]["s"] == [None] * len(st)
    assert all(x % 86400 == 0 for x in got["bars"]["x"])


def test_no_weekend_x_on_a_weekday_bar_naive_and_aware_index():
    for aware in (False, True):
        got = T.columns(frame(OLD + NEW, aware=aware), "1D")
        assert all(d.weekday() < 5 for d in x_dates(got)), aware                   # NEG: no Sat / Sun x


def test_daylight_time_02utc_and_04utc_stamps_also_land_on_the_trade_date():
    st = [utc(2026, 7, 14, 4), utc(2026, 7, 15, 1)]                                # EDT midnight / EDT 21:00 eve
    assert x_dates(T.columns(frame(st), "1D")) == [date(2026, 7, 14), date(2026, 7, 15)]


def test_negative_the_et_date_of_a_02utc_stamp_is_the_day_before():
    # pins the root cause: the old line would have drawn Mon 12-07 on Sun 12-06
    assert NEW[0].astimezone(ET).date() == date(2026, 12, 6)
    assert T.columns(frame(NEW[:1]), "1D")["bars"]["x"] != [midnight_x(date(2026, 12, 6))]


# ── intraday frames: x unchanged, byte for byte ─────────────────────────────────────────────────────────────────────
def _intraday_starts(sec):
    """Sun 20:00 ET overnight open (the same 02:00 UTC that now stamps a day bar is a 21:00 ET 🌙 bar here), RTH, and
    both clock changes."""
    out = [utc(2026, 12, 7, 1) + timedelta(seconds=sec * i) for i in range(6)]
    out += [utc(2026, 12, 7, 14, 30) + timedelta(seconds=sec * i) for i in range(4)]
    out += [utc(2026, 11, 1, 4) + timedelta(hours=h) for h in range(0, 8, 2)] if sec >= 3600 else []
    out += [utc(2026, 3, 8, 6) + timedelta(seconds=sec * i) for i in range(3)]
    return sorted(set(out))


@pytest.mark.parametrize("tf,sec", [("1m", 60), ("5m", 300), ("15m", 900), ("1h", 3600)])
def test_intraday_x_is_the_et_wall_clock_unchanged(tf, sec):
    st = _intraday_starts(sec)
    got = T.columns(frame(st), tf)
    exp = [wall_x(s) for s in st]
    keep = [x for i, x in enumerate(exp) if i == 0 or x > max(exp[:i])]
    assert got["bars"]["x"] == keep
    assert got["bars"]["t"][:1] == [int(st[0].timestamp())]


@pytest.mark.parametrize("tf", ["1m", "5m", "15m", "1h"])
def test_negative_intraday_02utc_bar_stays_on_sunday_21et_not_monday(tf):
    got = T.columns(frame([utc(2026, 12, 7, 2)]), tf)
    assert got["bars"]["x"] == [calendar.timegm(datetime(2026, 12, 6, 21, 0).timetuple())]
    assert got["bars"]["x"] != [midnight_x(date(2026, 12, 7))]
    assert got["bars"]["s"] == ["on"]
    assert T._td_of_x(got["bars"]["x"][0], tf) == date(2026, 12, 7)


# ── through build(): the 1D note and `forming` read the corrected date ──────────────────────────────────────────────
class DayFetch:
    def __init__(self, starts):
        self.starts = starts

    def __call__(self, msym, frm, to, cb=None, multiplier=1, timespan="minute", adjusted=True):
        if timespan != "day":
            return None
        st = [s for s in self.starts if frm <= s.date() <= to]
        return frame(st) if st else None


def test_build_tuesday_02utc_bars_no_spurious_daily_today_note_and_forming():
    st = OLD + [utc(2026, 12, 7, 2), utc(2026, 12, 8, 2)]
    out = T.build("MU", datetime(2026, 12, 8, 12, tzinfo=ET), tf="1D", fetch_fn=DayFetch(st),
                  splits_fn=lambda s, since: [])
    assert out["state"] == "ok"
    assert datetime.utcfromtimestamp(out["bars"]["x"][-1]).date() == date(2026, 12, 8)
    assert not any(n["kind"] == "daily_today" for n in out["notes"])              # NEG: not "12-08 not printed yet"
    assert out["forming"] is True
    assert all(datetime.utcfromtimestamp(x).weekday() < 5 for x in out["bars"]["x"])


def test_build_tuesday_without_tuesdays_bar_still_gets_the_note():
    st = OLD + [utc(2026, 12, 7, 2)]
    out = T.build("MU", datetime(2026, 12, 8, 12, tzinfo=ET), tf="1D", fetch_fn=DayFetch(st),
                  splits_fn=lambda s, since: [])
    assert {"kind": "daily_today",
            "text": T.DAILY_TODAY_TEXT.format(day="2026-12-08", last="2026-12-07")} in out["notes"]
    assert out["forming"] is False
