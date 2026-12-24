"""Auto-Pilot volume pace on a half day (WP-C, 2026-12-24) — TRADE PATH.

`sepa.live_gate.session_fraction` ran to 16:00 on a half day, so at 13:00 the
session read 54% done and the intraday projection assumed too little of the
day's volume was in. It now ends at `market_hours.session_hours.regular_close`.

The owner's 120-minute projection floor stays in MINUTES: on a half day
`_vol_confirm_min_frac` is VOL_CONFIRM_MIN_FRAC * 390 / 210, unrounded. The
safety property pinned below: on a half day the new code never confirms a buy
the old code refused, at any minute, volume or first-clear minute.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import trading.auto_entry as AE
from market_hours import session_hours as SH
from sepa import intraday_volume as IV
from sepa import live_gate as LG
from tests.test_auto_entry import _row, env  # noqa: F401  (env is a fixture)

ET = ZoneInfo("America/New_York")
ORIG_SESSION_FRACTION = AE._session_fraction
ORIG_VOL_CONFIRM_MIN_FRAC = AE._vol_confirm_min_frac


def _et(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi, tzinfo=ET)


# frozen base-commit (6f553bb8) copies
def _old_session_fraction(now) -> float:
    mins = now.hour * 60 + now.minute
    open_m, close_m = 9 * 60 + 30, 16 * 60
    if mins <= open_m:
        return 0.0
    if mins >= close_m:
        return 1.0
    return (mins - open_m) / (close_m - open_m)


def _old_volume_confirmed(frac, vol_live):
    proj = vol_live.get("projected_relvol")
    today = vol_live.get("today_volume")
    avg50 = vol_live.get("avg_vol_50")
    actual = None
    try:
        if today and avg50 and float(avg50) > 0:
            actual = round(float(today) / float(avg50), 2)
    except (TypeError, ValueError):
        actual = None
    detail = {"projected_relvol": proj, "actual_relvol": actual,
              "session_frac": round(float(frac), 4), "min_frac": AE.VOL_CONFIRM_MIN_FRAC}
    if actual is not None and actual >= AE.AUTO_RELVOL_MIN:
        detail["basis"] = "actual"
        return True, detail
    if float(frac) >= AE.VOL_CONFIRM_MIN_FRAC and proj is not None and float(proj) >= AE.AUTO_RELVOL_MIN:
        detail["basis"] = "projected"
        return True, detail
    detail["basis"] = ("too_early_to_project" if float(frac) < AE.VOL_CONFIRM_MIN_FRAC
                       else "insufficient_volume")
    return False, detail


def _vol(today, avg, frac):
    return {"today_volume": today, "avg_vol_50": avg,
            "projected_relvol": IV.projected_relvol(today, avg, frac)}


AVG = 1_000_000.0
VOLUME_GRID = [0, 50_000, 150_000, 300_000, 500_000, 700_000, 900_000, 1_200_000,
               1_490_000, 1_500_000, 2_500_000, 5_000_000]


# --- constants untouched -------------------------------------------------------

def test_constants_unchanged():
    assert AE.VOL_CONFIRM_MIN_FRAC == round(120.0 / 390.0, 4)
    assert AE.FIRST_HALF_FRACTION == 0.5


# --- full days: identical ----------------------------------------------------------

@pytest.mark.parametrize("ymd", [(2026, 12, 23), (2026, 7, 14)])
def test_full_day_session_fraction_identical_every_minute(ymd):
    t = _et(*ymd, 0, 0)
    for _ in range(24 * 60):
        assert LG.session_fraction(t) == _old_session_fraction(t), t
        t += timedelta(minutes=1)


@pytest.mark.parametrize("ymd", [(2026, 12, 23), (2026, 7, 14)])
def test_full_day_volume_confirmed_identical(ymd):
    t = _et(*ymd, 9, 31)
    mf = AE._vol_confirm_min_frac(t)
    assert mf is AE.VOL_CONFIRM_MIN_FRAC
    while t <= _et(*ymd, 16, 0):
        f = LG.session_fraction(t)
        for v in VOLUME_GRID:
            vl = _vol(v, AVG, f)
            assert AE.volume_confirmed(f, vl, min_frac=mf) == _old_volume_confirmed(f, vl)
            assert AE.volume_confirmed(f, vl) == _old_volume_confirmed(f, vl)
        t += timedelta(minutes=1)


# --- half day ---------------------------------------------------------------------

def test_half_day_floor_is_120_minutes_unrounded():
    mf = AE._vol_confirm_min_frac(_et(2026, 12, 24, 10, 0))
    assert mf == AE.VOL_CONFIRM_MIN_FRAC * 390 / 210
    assert mf > 120 / 210                       # 11:30 refused, as on a full day
    assert LG.session_fraction(_et(2026, 12, 24, 11, 30)) < mf
    assert LG.session_fraction(_et(2026, 12, 24, 11, 31)) >= mf


def test_half_day_session_fraction_ends_1300():
    assert LG.session_fraction(_et(2026, 12, 24, 9, 30)) == 0.0
    assert LG.session_fraction(_et(2026, 12, 24, 11, 15)) == pytest.approx(105 / 210)
    assert LG.session_fraction(_et(2026, 12, 24, 13, 0)) == 1.0
    assert LG.session_fraction(_et(2026, 12, 24, 15, 40)) == 1.0
    assert LG.session_fraction(_et(2026, 11, 27, 12, 0)) == pytest.approx(150 / 210)


def test_half_day_never_looser_every_minute_volume_and_clear():
    """New confirm => old confirm; new first-half => old first-half (minutes 1-390)."""
    violations = []
    mf = AE._vol_confirm_min_frac(_et(2026, 12, 24, 10, 0))
    for m in range(1, 391):
        t = _et(2026, 12, 24, 9, 30) + timedelta(minutes=m)
        fn, fo = LG.session_fraction(t), _old_session_fraction(t)
        for v in VOLUME_GRID:
            new_ok, _ = AE.volume_confirmed(fn, _vol(v, AVG, fn), min_frac=mf)
            old_ok, _ = _old_volume_confirmed(fo, _vol(v, AVG, fo))
            if new_ok and not old_ok:
                violations.append(("vol", m, v))
        for c in range(1, m + 1):
            tc = _et(2026, 12, 24, 9, 30) + timedelta(minutes=c)
            new_fh = LG.session_fraction(tc) <= AE.FIRST_HALF_FRACTION
            old_fh = _old_session_fraction(tc) <= AE.FIRST_HALF_FRACTION
            if new_fh and not old_fh:
                violations.append(("first_half", m, c))
    assert violations == []


def test_first_half_ends_1115_on_a_half_day():
    assert LG.session_fraction(_et(2026, 12, 24, 11, 15)) <= AE.FIRST_HALF_FRACTION
    assert LG.session_fraction(_et(2026, 12, 24, 11, 16)) > AE.FIRST_HALF_FRACTION


def test_1035_high_projection_refused_too_early():
    t = _et(2026, 12, 24, 10, 35)
    f = LG.session_fraction(t)
    vl = {"projected_relvol": 5.0, "today_volume": 400_000, "avg_vol_50": AVG}
    ok, d = AE.volume_confirmed(f, vl, min_frac=AE._vol_confirm_min_frac(t))
    assert ok is False and d["basis"] == "too_early_to_project"


@pytest.mark.parametrize("hm", [(9, 31), (10, 0), (12, 59), (14, 0)])
def test_actual_volume_passes_any_time(hm):
    t = _et(2026, 12, 24, *hm)
    f = LG.session_fraction(t)
    vl = {"projected_relvol": None, "today_volume": 1.5 * AVG, "avg_vol_50": AVG}
    ok, d = AE.volume_confirmed(f, vl, min_frac=AE._vol_confirm_min_frac(t))
    assert ok is True and d["basis"] == "actual"


@pytest.mark.parametrize("hm", [(13, 0), (14, 30), (16, 59)])
def test_after_1300_fraction_one_projection_equals_actual(hm):
    t = _et(2026, 12, 24, *hm)
    f = LG.session_fraction(t)
    assert f == 1.0
    assert IV.projected_relvol(1_234_000, AVG, f) == round(1_234_000 / AVG, 2)


# --- negatives -------------------------------------------------------------------

def test_missing_volume_fails_closed():
    t = _et(2026, 12, 24, 12, 0)
    f = LG.session_fraction(t)
    ok, d = AE.volume_confirmed(f, {}, min_frac=AE._vol_confirm_min_frac(t))
    assert ok is False and d["basis"] == "insufficient_volume"


def _boom(*_a, **_k):
    raise RuntimeError("calendar down")


def test_helper_fault_gives_one(monkeypatch, caplog):
    monkeypatch.setattr(SH, "session_minutes", _boom)
    with caplog.at_level(logging.WARNING):
        assert AE._vol_confirm_min_frac(_et(2026, 12, 23, 12, 0)) == 1.0
    assert any("no projection trusted" in r.getMessage() for r in caplog.records)
    t = _et(2026, 12, 23, 12, 0)
    ok, d = AE.volume_confirmed(LG.session_fraction(t), {"projected_relvol": 9.0},
                                min_frac=AE._vol_confirm_min_frac(t))
    assert ok is False and d["basis"] == "too_early_to_project"


def test_session_fraction_calendar_fault_reads_1600(monkeypatch, caplog):
    monkeypatch.setattr(SH, "regular_close", _boom)
    with caplog.at_level(logging.WARNING, logger="sepa.live_gate"):
        t = _et(2026, 12, 24, 12, 0)
        assert LG.session_fraction(t) == _old_session_fraction(t)
    assert len([r for r in caplog.records if r.name == "sepa.live_gate"]) == 1


@pytest.mark.parametrize("ymd", [(2026, 12, 23), (2026, 11, 26)])
def test_neighbours_are_not_half_days(ymd):
    t = _et(*ymd, 12, 0)
    assert AE._vol_confirm_min_frac(t) is AE.VOL_CONFIRM_MIN_FRAC
    assert LG.session_fraction(t) == _old_session_fraction(t)


def test_july_half_day_edt():
    t = _et(2025, 7, 3, 11, 30)
    assert LG.session_fraction(t) == pytest.approx(120 / 210)
    assert AE._vol_confirm_min_frac(t) == AE.VOL_CONFIRM_MIN_FRAC * 390 / 210
    assert LG.session_fraction(_et(2025, 7, 3, 13, 0)) == 1.0


def test_tick_passes_the_helper_floor():
    import inspect
    src = inspect.getsource(AE.run)
    assert "min_frac=_vol_confirm_min_frac()" in src


# --- one full tick on 12-24, the buy recorded by a stub ------------------------------------

class _NoBroker:
    """Any attribute read means the tick reached a broker — fail."""
    def __getattr__(self, name):
        raise AssertionError(f"broker touched: {name}")


def _tick_at(monkeypatch, env, t, relvol, enter_calls_box):
    monkeypatch.setattr(LG, "_now_et", lambda: t)
    monkeypatch.setattr(AE, "_session_fraction", ORIG_SESSION_FRACTION)
    monkeypatch.setattr(AE, "_vol_confirm_min_frac", ORIG_VOL_CONFIRM_MIN_FRAC)
    monkeypatch.setattr(AE, "_volume_live",
                        lambda sym: {"projected_relvol": relvol,
                                     "today_volume": None, "avg_vol_50": None})


def test_full_tick_half_day(env, monkeypatch):
    fake, db, enter_calls, pushes = env(
        rows=[_row("AAA", pivot=100.0, stop=95.0)],
        quotes={"AAA": {"price": 101.0, "prev_day_close": 98.0}},
        relvols={"AAA": 5.0})
    monkeypatch.setattr(AE, "_et_day", lambda: "2026-12-24")
    # 10:35 — cleared in the first half, projection high, but too early: refused.
    _tick_at(monkeypatch, env, _et(2026, 12, 24, 10, 35), 5.0, enter_calls)
    out = AE.run(broker=fake)
    assert enter_calls == []
    st = db.auto_entry_state.find_one({"symbol": "AAA"}) or {}
    assert st.get("cleared_at_frac") == round(65 / 210, 4)
    chk = (st.get("last_eval") or {}).get("checks") or {}
    vc = chk.get("volume_confirmed") or {}
    assert vc.get("pass") is False
    assert (vc.get("value") or {}).get("basis") == "too_early_to_project"
    assert out.get("errors") == []
    # 11:31 — 120 minutes in, cleared at 10:35 (first half): the stub records ONE buy.
    _tick_at(monkeypatch, env, _et(2026, 12, 24, 11, 31), 5.0, enter_calls)
    AE.run(broker=fake)
    assert [c["symbol"] for c in enter_calls] == ["AAA"]


def test_full_tick_never_reaches_a_broker_submit(env, monkeypatch):
    """The entry goes through entries.enter (the stub); FakeBroker has no
    submit method, and the real entries module is never called."""
    fake, db, enter_calls, _ = env(
        rows=[_row("AAA", pivot=100.0, stop=95.0)],
        quotes={"AAA": {"price": 101.0, "prev_day_close": 98.0}},
        relvols={"AAA": 5.0})
    monkeypatch.setattr(AE, "_et_day", lambda: "2026-12-24")
    _tick_at(monkeypatch, env, _et(2026, 12, 24, 11, 0), 5.0, enter_calls)
    AE.run(broker=fake)                         # 11:00: clears, too early
    assert enter_calls == []
    assert not any(hasattr(fake, n) for n in ("submit_order", "submit_bracket"))
