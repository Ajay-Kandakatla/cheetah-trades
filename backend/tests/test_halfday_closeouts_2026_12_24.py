"""Same-day close-outs follow the EXCHANGE close (2026-12-24, track closeouts).

His words: "correct exchange-based close-outs". On an NYSE half day (13:00 ET
close, `supply_demand.timeframes.HALF_DAYS`) every same-day flatten / entry
cut-off on an order path keeps its minutes before the close, read through
`market_hours.session_hours.before_close`:

  zone_edge_entry  QB_EOD_FLATTEN_ET 15:55 -> 12:55   LAST_ENTRY_ET 15:45 -> 12:45
                   (catalyst_entry + options_lane reuse the zone-edge cut-off)
  zero_dte_lane    FLATTEN_ET 15:45 -> 12:45           LAST_ENTRY_ET 14:30 -> 11:30
  broker_sim.clock is_open until 13:00
  demand_reentry._session_fraction: a 210-minute session (volume pace)

Every full trading day of 2026-2027 is pinned equal to a frozen copy of the
base behaviour. No constant moves; no lane is switched on or off.
NEGATIVES marked NEG.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

import pytest

from market_hours import session_hours as SH
from market_hours.reminder import ALL_HOLIDAYS
from supply_demand import demand_reentry as DR
from supply_demand import index_zones as IZ
from supply_demand.timeframes import HALF_DAYS
from trading import broker_sim as BS
from trading import catalyst_entry as CE
from trading import options_lane as OL
from trading import zero_dte_lane as ZD
from trading import zone_edge_entry as ZE

ET = ZoneInfo("America/New_York")
HALF = date(2026, 12, 24)
HALF_2027 = date(2027, 11, 26)
FULL = date(2026, 12, 23)


def _full_days():
    d, end = date(2026, 1, 1), date(2027, 12, 31)
    while d <= end:
        iso = d.isoformat()
        if d.weekday() < 5 and iso not in ALL_HOLIDAYS and iso not in HALF_DAYS:
            yield d
        d += timedelta(days=1)


FULL_DAYS = list(_full_days())


def _at(d, h, m):
    return datetime.combine(d, dtime(h, m), tzinfo=ET)


# --- frozen copies of the base-commit (52082e50) behaviour --------------------

def _old_session_fraction(now):
    mins = (now.hour - 9) * 60 + now.minute - 30
    if mins <= 0:
        return 0.0
    return min(1.0, mins / 390)


def _old_zd_in_window(t):
    return dtime(9, 45) <= t < dtime(14, 30)


def _old_zd_past_flatten(t):
    return t >= dtime(15, 45)


# --- before_close -------------------------------------------------------------

def test_full_day_sweep_returns_the_constant_itself():
    """Every 2026-2027 full trading day: the same object back, so nothing moves."""
    assert len(FULL_DAYS) > 490
    for d in FULL_DAYS:
        assert SH.before_close(d, ZE.QB_EOD_FLATTEN_ET) is ZE.QB_EOD_FLATTEN_ET
        assert ZE.qb_eod_flatten_et(d) is ZE.QB_EOD_FLATTEN_ET
        assert ZE.last_entry_et(d) is ZE.LAST_ENTRY_ET
        assert ZD.flatten_et(d) is ZD.FLATTEN_ET
        assert ZD.last_entry_et(d) is ZD.LAST_ENTRY_ET


@pytest.mark.parametrize("d", [HALF, HALF_2027, date(2026, 11, 27)])
def test_half_day_keeps_each_offset_before_the_13_00_close(d):
    assert ZE.qb_eod_flatten_et(d) == dtime(12, 55)
    assert ZE.last_entry_et(d) == dtime(12, 45)
    assert ZD.flatten_et(d) == dtime(12, 45)
    assert ZD.last_entry_et(d) == dtime(11, 30)
    assert SH.before_close(d, dtime(16, 0)) == dtime(13, 0)


def test_constants_unchanged():
    assert (ZE.QB_EOD_FLATTEN_ET, ZE.LAST_ENTRY_ET) == (dtime(15, 55), dtime(15, 45))
    assert (ZD.ENTRY_OPEN_ET, ZD.LAST_ENTRY_ET, ZD.FLATTEN_ET) == (dtime(9, 45), dtime(14, 30), dtime(15, 45))
    assert CE.LAST_ENTRY_ET is ZE.LAST_ENTRY_ET and OL.LAST_ENTRY_ET is ZE.LAST_ENTRY_ET


def test_none_and_datetime_inputs():
    assert SH.before_close(None, dtime(15, 55)) == dtime(15, 55)
    assert SH.before_close(_at(HALF, 9, 0), dtime(15, 55)) == dtime(12, 55)   # a datetime reads its date
    assert ZE.last_entry_et() is ZE.LAST_ENTRY_ET and ZD.flatten_et() is ZD.FLATTEN_ET


def test_2027_12_23_is_a_full_day_for_the_close_outs():
    """NEG: removed from HALF_DAYS (his word) — 15:55 / 15:45 stand that day."""
    d = date(2027, 12, 23)
    assert ZE.qb_eod_flatten_et(d) is ZE.QB_EOD_FLATTEN_ET
    assert ZD.flatten_et(d) is ZD.FLATTEN_ET


def test_neg_time_after_the_close_is_refused():
    with pytest.raises(ValueError):
        SH.before_close(HALF, dtime(16, 5))


def test_neg_calendar_fault_reads_ordinary_hours_and_warns(monkeypatch, caplog):
    def boom(d):
        raise RuntimeError("calendar down")
    monkeypatch.setattr(SH, "regular_close", boom)
    with caplog.at_level(logging.WARNING, logger="market_hours.session_hours"):
        assert SH.before_close(HALF, dtime(15, 55)) == dtime(15, 55)
    assert "ordinary hours" in caplog.text


# --- zone_edge_entry: quick_bounce same-day flatten ---------------------------

class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def find(self, q):
        return [r for r in self.rows if r.get("day") == q.get("day")]


class _Brk:
    def __init__(self, held):
        self.held = held

    def positions(self):
        return [{"symbol": s} for s in self.held]


@pytest.fixture
def qb(monkeypatch):
    from trading import exit_engine as EE
    flattened, states = [], []

    def build(day):
        rows = [{"key": "AAA:k", "day": day.isoformat(), "entered": True,
                 "strategy": ZE.QB_STRATEGY, "symbol": "AAA"}]
        monkeypatch.setattr(ZE, "_coll", lambda name: _Rows(rows))
        monkeypatch.setattr(ZE, "_set_state", lambda key, **f: states.append((key, f)) or True)
        monkeypatch.setattr(EE, "flatten", lambda sym, reason: flattened.append((sym, reason)) or {})
        return flattened, states
    return build


def _qb(now):
    return ZE.quick_bounce_eod(broker=_Brk({"AAA"}), cfg={"quick_bounce_eod_flatten": True},
                               now_et=now, day=now.date().isoformat())


def test_half_day_flattens_at_12_55(qb):
    flattened, _ = qb(HALF)
    out = _qb(_at(HALF, 12, 55))
    assert out["ran"] is True and [s for s, _ in flattened] == ["AAA"]
    assert flattened[0][1] == "quick_bounce day-trade close at 12:55 ET"


def test_neg_half_day_12_54_does_not_flatten(qb):
    flattened, states = qb(HALF)
    out = _qb(_at(HALF, 12, 54))
    assert out["ran"] is False and flattened == [] and states == []


def test_neg_full_day_12_55_does_not_flatten_and_15_55_does(qb):
    flattened, _ = qb(FULL)
    assert _qb(_at(FULL, 12, 55))["ran"] is False and flattened == []
    assert _qb(_at(FULL, 15, 54))["ran"] is False and flattened == []
    _qb(_at(FULL, 15, 55))
    assert flattened == [("AAA", "quick_bounce day-trade close at 15:55 ET")]


def test_neg_switch_off_still_never_flattens_on_a_half_day(qb):
    flattened, _ = qb(HALF)
    out = ZE.quick_bounce_eod(broker=_Brk({"AAA"}), cfg={"quick_bounce_eod_flatten": False},
                              now_et=_at(HALF, 12, 58), day=HALF.isoformat())
    assert out["enabled"] is False and flattened == []


# --- zone_edge_entry / catalyst_entry / options_lane: entry cut-off ------------

class _OpenBrk:
    def configured(self):
        return True

    def clock(self):
        return {"is_open": True}


def _ze_run(monkeypatch, now):
    monkeypatch.setattr(ZE, "_now_et", lambda: now)
    monkeypatch.setattr(ZE, "_latest_doc", lambda: {})
    monkeypatch.setattr(ZE, "signal_state", lambda latest, now_et, day: {"fresh": True})
    monkeypatch.setattr(ZE, "_quick_bounce_names", lambda: set())
    monkeypatch.setattr(ZE, "reconcile_race", lambda **k: {})
    monkeypatch.setattr(ZE, "read_candidates", lambda latest, rules: ([], []))
    return ZE.run(broker=_OpenBrk(), cfg={"armed": True, "zone_edge_entry": True})


def test_zone_edge_half_day_entry_cutoff_12_45(monkeypatch):
    assert _ze_run(monkeypatch, _at(HALF, 12, 45))["reason"] == "after_last_entry_time"
    out = _ze_run(monkeypatch, _at(HALF, 12, 44))
    assert out.get("reason") != "after_last_entry_time" and "rules" in out      # NEG: 12:44 passes the clock


def test_neg_zone_edge_full_day_12_45_is_not_the_cutoff(monkeypatch):
    assert _ze_run(monkeypatch, _at(FULL, 12, 45)).get("reason") != "after_last_entry_time"
    assert _ze_run(monkeypatch, _at(FULL, 15, 44)).get("reason") != "after_last_entry_time"
    assert _ze_run(monkeypatch, _at(FULL, 15, 45))["reason"] == "after_last_entry_time"


def _ce_run(monkeypatch, now):
    monkeypatch.setattr(CE, "_now_et", lambda: now)
    monkeypatch.setattr(CE, "_cached_scan", lambda: None)
    return CE.run(broker=_OpenBrk(), cfg={"armed": True, "catalyst_entry": True})


def test_catalyst_half_day_entry_cutoff_12_45(monkeypatch):
    assert _ce_run(monkeypatch, _at(HALF, 12, 45))["reason"] == "after_last_entry_time"
    assert _ce_run(monkeypatch, _at(HALF, 12, 44))["reason"] == "no cached catalyst scan"


def test_neg_catalyst_full_day_unchanged(monkeypatch):
    assert _ce_run(monkeypatch, _at(FULL, 12, 45))["reason"] == "no cached catalyst scan"
    assert _ce_run(monkeypatch, _at(FULL, 15, 44))["reason"] == "no cached catalyst scan"
    assert _ce_run(monkeypatch, _at(FULL, 15, 45))["reason"] == "after_last_entry_time"


def _ol_try(monkeypatch, now):
    monkeypatch.setattr(OL, "_latest", lambda: {})
    monkeypatch.setattr(OL.ZEE, "signal_state", lambda latest, now_et, day: {"fresh": True})
    monkeypatch.setattr(OL, "_attempts_today", lambda day: None)
    out = {"errors": [], "ok": True}
    OL._try_entries(None, {}, out, now, now.date().isoformat(), [], 100000.0)
    return out["entry_reason"]


def test_options_half_day_entry_cutoff_12_45(monkeypatch):
    assert _ol_try(monkeypatch, _at(HALF, 12, 45)) == "after_last_entry_time"
    assert _ol_try(monkeypatch, _at(HALF, 12, 44)) == "state_unavailable"


def test_neg_options_full_day_unchanged(monkeypatch):
    assert _ol_try(monkeypatch, _at(FULL, 12, 45)) == "state_unavailable"
    assert _ol_try(monkeypatch, _at(FULL, 15, 45)) == "after_last_entry_time"


# --- zero_dte_lane ------------------------------------------------------------

def test_zero_dte_half_day_window_and_flatten():
    assert ZD.in_entry_window(_at(HALF, 11, 29)) and not ZD.in_entry_window(_at(HALF, 11, 30))
    assert ZD.past_flatten(_at(HALF, 12, 45)) and not ZD.past_flatten(_at(HALF, 12, 44))
    why = ZD.exit_reason({"signal": {}, "side": "call"}, None, None, _at(HALF, 12, 45))
    assert why == "flatten 12:45 ET (0DTE never held into the last 15 minutes)"
    assert ZD.exit_reason({"signal": {}, "side": "call"}, None, None, _at(HALF, 12, 44)) is None   # NEG


def test_neg_zero_dte_bare_time_is_a_full_session():
    assert ZD.in_entry_window(dtime(14, 29)) and not ZD.in_entry_window(dtime(14, 30))
    assert ZD.past_flatten(dtime(15, 45)) and not ZD.past_flatten(dtime(15, 44))


def test_zero_dte_full_days_equal_the_base_at_every_minute():
    """Every 2026-2027 full day, 09:00-16:30 each minute: identical answers."""
    for d in FULL_DAYS:
        for m in range(9 * 60, 16 * 60 + 31):
            now = _at(d, m // 60, m % 60)
            t = now.time()
            assert ZD.in_entry_window(now) == _old_zd_in_window(t)
            assert ZD.past_flatten(now) == _old_zd_past_flatten(t)


def test_zero_dte_full_day_exit_text_unchanged():
    why = ZD.exit_reason({"signal": {}, "side": "put"}, None, None, _at(FULL, 15, 45))
    assert why == "flatten 15:45 ET (0DTE never held into the last 15 minutes)"


# --- broker_sim.clock ---------------------------------------------------------

def _sim_open(monkeypatch, now):
    monkeypatch.setattr(BS, "_now_et", lambda: now)
    return BS.clock()["is_open"]


def test_sim_clock_closes_13_00_on_a_half_day(monkeypatch):
    assert _sim_open(monkeypatch, _at(HALF, 12, 59)) is True
    assert _sim_open(monkeypatch, _at(HALF, 13, 0)) is False


def test_neg_sim_clock_full_days_unchanged(monkeypatch):
    for d in FULL_DAYS:
        for (h, m), want in (((9, 29), False), ((9, 30), True), ((13, 0), True),
                             ((15, 59), True), ((16, 0), False)):
            assert _sim_open(monkeypatch, _at(d, h, m)) is want


def test_neg_sim_clock_calendar_fault_reads_16_00(monkeypatch, caplog):
    def boom(d):
        raise RuntimeError("calendar down")
    monkeypatch.setattr(SH, "regular_close", boom)
    with caplog.at_level(logging.WARNING, logger="trading.broker_sim"):
        assert _sim_open(monkeypatch, _at(HALF, 14, 0)) is True
    assert "16:00 close" in caplog.text


# --- demand_reentry._session_fraction (volume pace) ---------------------------

def test_session_fraction_half_day_is_a_210_minute_session():
    assert DR._session_fraction(_at(HALF, 9, 30)) == 0.0
    assert DR._session_fraction(_at(HALF, 12, 0)) == 150 / 210
    assert DR._session_fraction(_at(HALF, 13, 0)) == 1.0
    assert DR._session_fraction(_at(HALF, 15, 0)) == 1.0


def test_session_fraction_full_days_equal_the_base_at_every_minute():
    for d in FULL_DAYS:
        for m in range(9 * 60, 16 * 60 + 31):
            now = _at(d, m // 60, m % 60)
            assert DR._session_fraction(now) == _old_session_fraction(now)


def test_neg_session_fraction_calendar_fault_reads_390(monkeypatch, caplog):
    def boom(d):
        raise RuntimeError("calendar down")
    monkeypatch.setattr(SH, "session_minutes", boom)
    with caplog.at_level(logging.WARNING, logger="supply_demand.demand_reentry"):
        assert DR._session_fraction(_at(HALF, 12, 0)) == 150 / 390
    assert "390-minute session" in caplog.text


def test_half_day_bar_closes_at_13_00_for_index_zones():
    assert IZ._bar_closed(HALF, _at(HALF, 13, 0)) is True
    assert IZ._bar_closed(HALF, _at(HALF, 12, 59)) is False                   # NEG
    assert IZ._bar_closed(FULL, _at(FULL, 13, 0)) is False                   # NEG: full day waits for 16:00
    assert IZ._bar_closed(FULL, _at(FULL, 16, 0)) is True
