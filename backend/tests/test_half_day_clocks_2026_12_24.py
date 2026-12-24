"""Half days end at 13:00 ET — backend clocks + reminder (WP-B, 2026-12-24).

On 2026-12-24 15:40 ET `timeframes.live_state` and `prices.trade_session` both
said 'rth' and the 15:45 reminder pinged "Market closes in 15 min", 2 h 45 after
the 13:00 early close. The fix: on a `HALF_DAYS` date the regular session ends
at 13:00 and the extended one at 17:00. Nothing else moves — every minute of an
ordinary full day equals a frozen copy of the base-commit function.
"""
from __future__ import annotations

import itertools
import logging
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from market_hours import reminder, session_hours as SH
from sepa import prices
from supply_demand import timeframes

ET = ZoneInfo("America/New_York")


def _et(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi, tzinfo=ET)


# --- frozen copies of the base-commit (6f553bb8) functions --------------------

def _old_trade_session(et) -> str:
    if et.weekday() >= 5:
        return "closed"
    m = et.hour * 60 + et.minute
    if 240 <= m < 570:
        return "premarket"
    if 570 <= m < 960:
        return "rth"
    if 960 <= m < 1200:
        return "afterhours"
    return "closed"


def _old_live_state(now) -> dict:
    ts = pd.Timestamp(now)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    et = ts.tz_convert("America/New_York")
    state = "closed"
    if et.weekday() < 5 and not timeframes._is_holiday(et):
        from daytrading.data import _classify_session
        state = _classify_session(ts)
        if state != "closed" and timeframes._is_half_day(et) and et.hour >= 17:
            state = "closed"
    return {"state": state,
            "refresh_sec": timeframes.LIVE_REFRESH_SEC if state != "closed" else 0,
            "as_of": et.strftime("%Y-%m-%d %H:%M:%S ET")}


# --- session_hours ------------------------------------------------------------

def test_session_hours_reads_the_one_list():
    assert SH.is_half_day(date(2026, 12, 24))
    assert SH.is_half_day(date(2026, 11, 27))
    assert not SH.is_half_day(date(2026, 12, 23))
    assert not SH.is_half_day(date(2026, 12, 25))
    assert SH.regular_close(date(2026, 12, 24)) == time(13, 0)
    assert SH.regular_close(date(2026, 12, 23)) == time(16, 0)
    assert SH.extended_close(date(2026, 12, 24)) == time(17, 0)
    assert SH.extended_close(date(2026, 12, 23)) == time(20, 0)
    assert SH.session_minutes(date(2026, 12, 24)) == 210
    assert SH.session_minutes(date(2026, 12, 23)) == 390


def test_session_hours_has_no_list_of_its_own():
    import re
    src = open(SH.__file__).read()
    assert not re.search(r"[\"']\d{4}-\d{2}-\d{2}[\"']", src)
    assert "HALF_DAYS =" not in src


def test_half_day_ext_close_equals_gajjala_constant():
    from chart_maps.gajjala import alerts
    assert SH.HALF_DAY_EXT_CLOSE == alerts.HALF_DAY_AH_CLOSE


def test_regular_close_reuses_reaction_engine(monkeypatch):
    from catalysts.medical import reaction
    monkeypatch.setattr(reaction, "rth_close_time", lambda d: time(11, 11))
    assert SH.regular_close(date(2026, 12, 23)) == time(11, 11)


# --- the half-day tables --------------------------------------------------------

HALF_DAY_TABLE = [
    ((9, 29), "premarket", "premarket"),
    ((9, 30), "rth", "rth"),
    ((12, 59), "rth", "rth"),
    ((13, 0), "afterhours", "afterhours"),
    ((15, 40), "afterhours", "afterhours"),
    ((16, 59), "afterhours", "afterhours"),
    ((17, 0), "closed", "closed"),
    ((19, 59), "closed", "closed"),
]


@pytest.mark.parametrize("ymd", [(2026, 12, 24), (2026, 11, 27)])
@pytest.mark.parametrize("hm,live,trade", HALF_DAY_TABLE)
def test_half_day_both_functions(ymd, hm, live, trade):
    t = _et(*ymd, *hm)
    st = timeframes.live_state(t)
    assert st["state"] == live
    assert st["refresh_sec"] == (timeframes.LIVE_REFRESH_SEC if live != "closed" else 0)
    assert prices.trade_session(t) == trade


def test_half_day_1540_is_not_rth():
    t = _et(2026, 12, 24, 15, 40)
    assert timeframes.live_state(t)["state"] != "rth"
    assert prices.trade_session(t) != "rth"


# --- negatives ---------------------------------------------------------------------

@pytest.mark.parametrize("ymd", [(2026, 11, 26), (2026, 12, 25)])
def test_full_holiday_live_state_closed_trade_session_keeps_contract(ymd):
    t = _et(*ymd, 11, 0)
    assert timeframes.live_state(t)["state"] == "closed"
    assert prices.trade_session(t) == "rth"         # callers apply the holiday calendar


@pytest.mark.parametrize("hm,want", [((15, 59), "rth"), ((16, 0), "afterhours"),
                                     ((20, 0), "closed")])
def test_friday_full_day_unchanged(hm, want):
    t = _et(2026, 12, 18, *hm)
    assert prices.trade_session(t) == want
    assert timeframes.live_state(t)["state"] == want


@pytest.mark.parametrize("hm,want", [((12, 59), "rth"), ((13, 0), "rth"), ((15, 59), "rth"),
                                     ((16, 0), "afterhours"), ((19, 59), "afterhours")])
def test_day_before_half_day_runs_to_1600(hm, want):
    t = _et(2026, 12, 23, *hm)
    assert prices.trade_session(t) == want
    assert timeframes.live_state(t)["state"] == want


def test_saturday_closed():
    t = _et(2026, 12, 26, 11, 0)
    assert prices.trade_session(t) == "closed"
    assert timeframes.live_state(t)["state"] == "closed"


@pytest.mark.parametrize("ymd", [(2026, 12, 22), (2026, 7, 14)])
def test_full_day_every_minute_equals_frozen(ymd):
    t = _et(*ymd, 0, 0)
    end = t + timedelta(days=1)
    while t < end:
        assert prices.trade_session(t) == _old_trade_session(t), t
        assert timeframes.live_state(t) == _old_live_state(t), t
        t += timedelta(minutes=1)


def test_half_day_differs_from_frozen_only_13_to_20():
    t = _et(2026, 12, 24, 0, 0)
    end = t + timedelta(days=1)
    while t < end:
        m = t.hour * 60 + t.minute
        if m < 780 or m >= 1200:
            assert prices.trade_session(t) == _old_trade_session(t), t
        t += timedelta(minutes=1)


# --- DST -----------------------------------------------------------------------------

def test_dst_july_half_day_passed_as_utc():
    assert timeframes.live_state("2025-07-03T16:59:00Z")["state"] == "rth"
    assert timeframes.live_state("2025-07-03T17:00:00Z")["state"] == "afterhours"
    assert timeframes.live_state("2025-07-03T21:00:00Z")["state"] == "closed"
    u = datetime(2025, 7, 3, 17, 0, tzinfo=timezone.utc).astimezone(ET)
    assert prices.trade_session(u) == "afterhours"
    u = datetime(2025, 7, 3, 21, 0, tzinfo=timezone.utc).astimezone(ET)
    assert prices.trade_session(u) == "closed"


@pytest.mark.parametrize("open_utc", ["2026-03-09T13:30:00Z", "2026-11-02T14:30:00Z"])
def test_mondays_after_clock_change_open_0930_et(open_utc):
    ts = pd.Timestamp(open_utc)
    before = ts - pd.Timedelta(minutes=1)
    assert timeframes.live_state(ts)["state"] == "rth"
    assert timeframes.live_state(before)["state"] == "premarket"
    assert prices.trade_session(ts.tz_convert(ET).to_pydatetime()) == "rth"
    assert prices.trade_session(before.tz_convert(ET).to_pydatetime()) == "premarket"


# --- calendar fault --------------------------------------------------------------------

def _boom(*_a, **_k):
    raise RuntimeError("calendar down")


def test_trade_session_calendar_fault_ordinary_hours(monkeypatch, caplog):
    monkeypatch.setattr(SH, "is_half_day", _boom)
    with caplog.at_level(logging.WARNING, logger="sepa.prices"):
        assert prices.trade_session(_et(2026, 12, 24, 15, 40)) == "rth"
    assert len([r for r in caplog.records if r.name == "sepa.prices"]) == 1


def test_trade_session_reads_calendar_only_from_1300(monkeypatch):
    monkeypatch.setattr(SH, "is_half_day", _boom)
    assert prices.trade_session(_et(2026, 12, 24, 12, 59)) == "rth"     # no read, no fault


def test_live_state_calendar_fault_ordinary_hours(monkeypatch, caplog):
    monkeypatch.setattr(SH, "extended_close", _boom)
    with caplog.at_level(logging.WARNING):
        st = timeframes.live_state(_et(2026, 12, 24, 15, 40))
    assert st["state"] == "rth"
    assert len([r for r in caplog.records if "half-day hours unavailable" in r.getMessage()]) == 1


# --- the callers that already cut the half day: frozen from the base commit ------------------

def _rle(seq):
    return [(k, len(list(g))) for k, g in itertools.groupby(seq)]


def _minutes_1127():
    t = _et(2026, 11, 27, 12, 55)
    while t <= _et(2026, 11, 27, 17, 10):
        yield t
        t += timedelta(minutes=1)


def test_pass_tape_session_1127_frozen():
    from chart_maps.gajjala import scanner
    got = _rle([scanner.pass_tape_session(t) for t in _minutes_1127()])
    # base 6f553bb8: 12:55–12:59 rth, 13:00–17:05 afterhours (17:00–17:05 = the last pass), then closed
    assert got == [("rth", 5), ("afterhours", 246), ("closed", 5)]


def test_burst_session_1127_frozen():
    from chart_maps.gajjala import scanner
    from supply_demand import momentum_burst as MB
    got = _rle(["%s/%s" % MB.burst_session(scanner.pass_tape_session(t), t)
                for t in _minutes_1127()])
    assert got == [("rth/True", 5), ("afterhours/True", 246), ("closed/True", 5)]


def test_key_levels_after_hours_print_half_day():
    from supply_demand import key_levels as KL

    def row(t):
        return {"last_trade_price": 10.0, "last_trade_ts_ms": int(t.timestamp() * 1000)}
    s = date(2026, 11, 27)
    assert not KL._is_after_hours_print(row(_et(2026, 11, 27, 12, 59)), s)
    assert KL._is_after_hours_print(row(_et(2026, 11, 27, 13, 5)), s)
    assert KL._is_after_hours_print(row(_et(2026, 11, 27, 15, 40)), s)
    assert KL._is_after_hours_print(row(_et(2026, 11, 27, 17, 30)), s)
    # full day: 16:02 already counted as after hours; 15:59 not
    s2 = date(2026, 12, 18)
    assert KL._is_after_hours_print(row(_et(2026, 12, 18, 16, 2)), s2)
    assert not KL._is_after_hours_print(row(_et(2026, 12, 18, 15, 59)), s2)


# --- reminder ---------------------------------------------------------------------------

@pytest.fixture
def sent(monkeypatch):
    out = []
    from push import sender

    def _send(payload, kind=None, **_k):
        out.append((payload, kind))
        return {"sent": 1, "failed": 0}
    monkeypatch.setattr(sender, "send_to_all", _send)
    return out


def _at(monkeypatch, t):
    monkeypatch.setattr(reminder, "_now_et", lambda: t)


def test_close_reminder_silent_after_half_day_close(monkeypatch, sent):
    _at(monkeypatch, _et(2026, 12, 24, 15, 45))
    r = reminder.fire_close_reminder()
    assert r == {"ok": False, "reason": "early close 13:00 ET", "date": "2026-12-24"}
    assert sent == []


def test_close_reminder_ordinary_day_unchanged(monkeypatch, sent):
    _at(monkeypatch, _et(2026, 12, 23, 15, 45))
    r = reminder.fire_close_reminder()
    assert r["ok"] is True and r["kind"] == "close"
    payload, kind = sent[0]
    assert kind == "market_hours_reminder"
    assert payload == {
        "title": "🔔 Market closes in 15 min",
        "body": ("Final 15 minutes. Review open positions, manage stops at "
                 "today's close, flatten any ORB intraday positions per the "
                 "no-overnight discipline, set tomorrow's PEG / Inside-Day "
                 "buy-stops at Fidelity before bed."),
        "tag": "market-close-2026-12-23",
        "url": "/sepa",
        "kind": "market_hours_reminder",
    }


def test_close_reminder_manual_run_any_hour_ordinary_day(monkeypatch, sent):
    _at(monkeypatch, _et(2026, 12, 23, 21, 0))
    assert reminder.fire_close_reminder()["ok"] is True


def test_close_reminder_half_day_before_1300_still_sends(monkeypatch, sent):
    _at(monkeypatch, _et(2026, 12, 24, 12, 30))
    assert reminder.fire_close_reminder()["ok"] is True


def test_close_early_sends_on_half_day_1245(monkeypatch, sent):
    _at(monkeypatch, _et(2026, 12, 24, 12, 45))
    r = reminder.fire_early_close_reminder()
    assert r["ok"] is True
    payload, kind = sent[0]
    assert kind == "market_hours_reminder"
    assert payload["body"].startswith("Early close today, 13:00 ET.")
    assert payload["tag"] == "market-close-2026-12-24"
    assert payload["url"] == "/sepa"
    assert payload["kind"] == "market_hours_reminder"


@pytest.mark.parametrize("t,reason", [
    (_et(2026, 12, 23, 12, 45), "not a half day"),
    (_et(2026, 12, 25, 12, 45), "not a half day"),
    (_et(2026, 12, 26, 12, 45), "not a half day"),
])
def test_close_early_silent_other_days(monkeypatch, sent, t, reason):
    _at(monkeypatch, t)
    r = reminder.fire_early_close_reminder()
    assert r["ok"] is False and r["reason"] == reason
    assert sent == []


def test_close_early_silent_at_or_after_1300(monkeypatch, sent):
    _at(monkeypatch, _et(2026, 12, 24, 13, 0))
    r = reminder.fire_early_close_reminder()
    assert r["ok"] is False
    assert sent == []


def test_now_et_is_a_real_zone():
    n = reminder._now_et()
    assert n.tzinfo is not None
    assert str(n.tzinfo) == "America/New_York"
    july = datetime(2026, 7, 2, 16, 45, tzinfo=timezone.utc).astimezone(n.tzinfo)
    assert july.hour == 12                       # EDT, not a fixed -5 h


def test_cli_word_close_early():
    src = open(reminder.__file__).read()
    assert 'arg == "close-early"' in src and "fire_early_close_reminder()" in src
