"""Same-time relative volume (rvol_obs.intraday), 2026-12-30 — spec_rvol B1. Hand-made tables, no random numbers.

The module is wired to nothing; the last test pins that.
"""
from __future__ import annotations

import ast
import inspect
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from chart_maps import bnf_dip_tab as BT
from rvol_obs import engine as EN
from rvol_obs import intraday as ID
from supply_demand.timeframes import HALF_DAYS

BACKEND = Path(__file__).resolve().parents[1]
SESSION = date(2026, 12, 30)
DAYS, SKIPPED = EN.full_days(BT.session_days(SESSION - timedelta(days=1), 30)[::-1], HALF_DAYS, 20)
DAYS = [d.isoformat() for d in DAYS]


def at(day, hh, mm, ss=0):
    return datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=ID.ET)


def bars(day, vols, *, iso=True, start=0):
    """1-minute bars from 09:30 ET, stamped as the store stamps them: the bar's start, naive UTC. None = no bar."""
    day = date.fromisoformat(day) if isinstance(day, str) else day
    out = []
    for i, v in enumerate(vols):
        if v is None:
            continue
        ts = (at(day, 9, 30) + timedelta(minutes=start + i)).astimezone(timezone.utc).replace(tzinfo=None)
        out.append({"ts_utc": ts.isoformat() if iso else ts, "volume": v})
    return out


def table(vols, days=None):
    return {d: bars(d, vols) for d in (days or DAYS)}


def read(today, stored, *, minutes=3, **kw):
    a = dict(session=SESSION, now=at(SESSION, 9, 30) + timedelta(minutes=minutes), days=DAYS,
             half_days=frozenset(HALF_DAYS), skipped_half_days=SKIPPED)
    a.update(kw)
    return ID.intraday_read(bars(SESSION, today) if isinstance(today, list) and not (
        today and isinstance(today[0], dict)) else today, stored, **a)


# ── the numbers, by hand ─────────────────────────────────────────────────────────────────────────────────────────
def test_three_slots_by_hand():
    """10 sessions of (100, 200, 300) and 10 of (300, 200, 100): means 200, 200, 200; so far 600; today 300+300+600."""
    stored = table([100, 200, 300], DAYS[:10])
    stored.update(table([300, 200, 100], DAYS[10:]))
    r = read([300, 300, 600], stored)
    assert r["state"] == "ok" and r["reason"] is None
    assert (r["cum_vol"], r["base_cum"], r["cum_rvol"]) == (1200.0, 600.0, 2.0)
    assert (r["bar_vol"], r["base_bar"], r["bar_rvol"]) == (600.0, 200.0, 3.0)
    assert (r["slot"], r["elapsed_min"], r["through_et"], r["have"], r["need"], r["bar_min"]) == (2, 3, "09:33", 20, 20, 1)
    assert r["excluded"] == {"not_stored": 0, "missing_minutes": 0, "half_day": SKIPPED} and SKIPPED == 1


def test_five_minute_bars_are_five_completed_minutes():
    """Baseline 10 a minute: 50 a bar. Today 10 x 5 then 20 x 5. Eleven minutes gone: two bars, the third is forming."""
    today = [10] * 5 + [20] * 5 + [9999]
    r = read(today, table([10] * 15), minutes=11, bar_min=5)
    assert (r["cum_vol"], r["base_cum"], r["cum_rvol"]) == (150.0, 100.0, 1.5)
    assert (r["bar_vol"], r["base_bar"], r["bar_rvol"]) == (100.0, 50.0, 2.0)
    assert (r["slot"], r["elapsed_min"], r["through_et"]) == (1, 10, "09:40")
    r = read(today, table([10] * 15), minutes=4, bar_min=5)
    assert r["reason"] == "no_bar_yet"
    assert read(today, table([10] * 15), minutes=5, bar_min=5)["cum_rvol"] == 1.0


def test_seasonality_a_heavy_open_against_heavy_opens_is_1():
    shape = [900, 500, 300, 100, 50, 40, 30, 20, 10, 10]
    for m in range(1, 11):
        r = read(shape, table(shape), minutes=m)
        assert r["cum_rvol"] == 1.0 and r["bar_rvol"] == 1.0


def test_part_of_a_day_is_never_compared_with_a_whole_one():
    quiet_rest, heavy_rest = [10] * 10 + [10] * 380, [10] * 10 + [1000] * 380
    a, b = (read([20] * 10, table(v), minutes=10) for v in (quiet_rest, heavy_rest))
    assert a == b and a["cum_rvol"] == 2.0 and a["elapsed_min"] == 10
    names = list(inspect.signature(ID.intraday_read).parameters)
    assert not [n for n in names if re.search(r"daily|avg|average|frac|full_day", n)], names


# ── the baseline ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_half_day_is_skipped_counted_and_the_20th_full_day_is_used():
    assert "2026-12-24" not in DAYS and len(DAYS) == 20 and DAYS[0] == "2026-11-30"
    cands = [d.isoformat() for d in BT.session_days(SESSION - timedelta(days=1), 21)]
    stored = table([10] * 3, cands)
    stored["2026-12-24"] = bars("2026-12-24", [99999] * 3)
    r = read([10] * 3, stored, days=cands, skipped_half_days=0)
    assert r["state"] == "ok" and r["cum_rvol"] == 1.0 and r["excluded"]["half_day"] == 1
    r = read([10] * 3, stored, session=date(2026, 12, 24), now=at(date(2026, 12, 24), 10, 0))
    assert r["state"] == "unavailable" and r["reason"] == "half_day" and r["cum_rvol"] is None


def test_NEGATIVE_19_of_20_is_unavailable_and_an_older_day_never_stands_in():
    stored = table([10] * 3)
    del stored[DAYS[4]]
    r = read([10] * 3, stored)
    assert (r["state"], r["reason"], r["have"], r["need"]) == ("unavailable", "baseline", 19, 20)
    assert r["excluded"]["not_stored"] == 1
    assert all(r[k] is None for k in ("cum_vol", "base_cum", "cum_rvol", "bar_vol", "base_bar", "bar_rvol"))
    older = "2026-11-24"
    r = read([10] * 3, dict(stored, **table([10] * 3, [older])), days=[older] + DAYS)
    assert r["reason"] == "baseline" and r["have"] == 19
    r = read([10] * 3, stored, need=19, days=[d for d in DAYS if d != DAYS[4]])
    assert r["state"] == "ok" and r["need"] == 19                                          # only when the caller asks


def test_strict_a_missing_minute_so_far_excludes_the_session_a_later_one_does_not():
    stored = table([10] * 6)
    stored[DAYS[3]] = bars(DAYS[3], [10, None, 10, 10, 10, 10])
    r = read([10] * 3, stored)
    assert r["reason"] == "baseline" and r["have"] == 19 and r["excluded"]["missing_minutes"] == 1
    stored[DAYS[3]] = bars(DAYS[3], [10, 10, 10, None, 10, 10])
    assert read([10] * 3, stored)["state"] == "ok"
    assert read([10] * 4, stored, minutes=4)["have"] == 19


def test_zero_keeps_a_stored_session_and_never_an_unstored_one():
    """19 sessions of 30 and one of 20 so far -> mean 29.5; the last slot 10 on all -> 10."""
    stored = table([10] * 3)
    stored[DAYS[3]] = bars(DAYS[3], [10, None, 10])
    r = read([10] * 3, stored, missing_minute="zero")
    assert r["state"] == "ok" and r["have"] == 20 and r["base_cum"] == 29.5 and r["cum_rvol"] == 30 / 29.5
    assert r["base_bar"] == 10.0 and r["missing_minute"] == "zero" and r["excluded"]["missing_minutes"] == 0
    for gone in (None, []):
        stored[DAYS[5]] = gone
        r = read([10] * 3, stored, missing_minute="zero")
        assert r["reason"] == "baseline" and r["excluded"]["not_stored"] == 1 and r["have"] == 19


def test_todays_gap():
    gap = bars(SESSION, [10, None, 10])
    for kw in ({}, {"missing_minute": "zero"}, {"today_whole": True}):
        r = read(gap, table([10] * 3), **kw)
        assert r["reason"] == "today_gap" and r["cum_vol"] is None, kw
    r = read(gap, table([10] * 3), missing_minute="zero", today_whole=True)
    assert r["state"] == "ok" and r["cum_vol"] == 20.0 and r["cum_rvol"] == 20 / 30
    assert read([], table([10] * 3))["reason"] == "today_gap"


@pytest.mark.parametrize("kw", [{"missing_minute": "skip"}, {"missing_minute": None}, {"bar_min": 7}, {"bar_min": 0},
                                {"need": 0}])
def test_NEGATIVE_an_unknown_setting_raises(kw):
    with pytest.raises(ValueError):
        read([10] * 3, table([10] * 3), **kw)


def test_a_split_inside_the_baseline_is_refused():
    r = read([10] * 3, table([10] * 3), scale_break=True)
    assert r["reason"] == "scale_jump" and r["cum_rvol"] is None
    # why the flag exists: a 1:10 reverse split leaves the stored days on ten times the share count
    assert read([10] * 3, table([100] * 3))["cum_rvol"] == pytest.approx(0.1)


def test_NEGATIVE_no_bar_yet_and_a_forming_bar_is_never_summed():
    for now in (at(SESSION, 8, 0), at(SESSION, 9, 30), at(SESSION, 9, 30, 59)):
        assert read([10] * 3, table([10] * 3), now=now)["reason"] == "no_bar_yet"
    r = read([10, 10, 9999], table([10] * 3), now=at(SESSION, 9, 32, 59))
    assert r["cum_vol"] == 20.0 and r["slot"] == 1 and r["through_et"] == "09:32"


def test_premarket_and_after_hours_bars_are_ignored():
    early = bars(SESSION, [5000] * 30, start=-30) + bars(SESSION, [10] * 3) + bars(SESSION, [7000] * 5, start=390)
    stored = {d: bars(d, [8000] * 30, start=-30) + bars(d, [10] * 3) for d in DAYS}
    assert read(early, stored)["cum_rvol"] == 1.0
    full = read([10] * 390 + [7000], table([10] * 390), now=at(SESSION, 18, 0))
    assert full["elapsed_min"] == 390 and full["through_et"] == "16:00" and full["cum_rvol"] == 1.0


def test_a_baseline_across_the_clock_change_lines_up_on_et_time():
    ses = date(2026, 11, 10)
    days = [d.isoformat() for d in EN.full_days(BT.session_days(ses - timedelta(days=1), 30)[::-1], HALF_DAYS, 20)[0]]
    assert days[0] < "2026-11-01" < days[-1]
    shape = [900, 100, 10]
    stored = table(shape, days)
    assert stored[days[0]][0]["ts_utc"].endswith("13:30:00") and stored[days[-1]][0]["ts_utc"].endswith("14:30:00")
    r = ID.intraday_read(bars(ses, shape), stored, session=ses, now=at(ses, 9, 33), days=days)
    assert r["cum_rvol"] == 1.0 and r["bar_rvol"] == 1.0


def test_NEGATIVE_a_zero_baseline_is_not_a_ratio():
    r = read([10] * 3, table([0] * 3))
    assert r["reason"] == "zero_base" and r["cum_rvol"] is None
    r = read([10] * 3, table([10, 10, 0]))
    assert r["state"] == "ok" and r["bar_rvol"] is None and r["cum_rvol"] == 1.5


def test_slots_stamps_and_duplicates():
    assert ID.slot_of("2026-12-30T14:30:00", SESSION, 1) == 0 and ID.slot_of("2026-12-30T14:37:00Z", SESSION, 5) == 1
    assert ID.slot_of(datetime(2026, 12, 30, 20, 59), SESSION, 1) == 389
    assert ID.slot_of(at(SESSION, 9, 31), SESSION, 1) == 1
    for bad in ("2026-12-30T21:00:00", "2026-12-30T14:29:00", "2026-12-29T14:30:00", "x", None, 5):
        assert ID.slot_of(bad, SESSION, 1) is None
    twice = bars(SESSION, [500, 10, 10], iso=False) + bars(SESSION, [10], iso=False)
    assert read(twice, table([10] * 3))["cum_vol"] == 30.0                                # the last one for a minute
    for junk in (float("nan"), None, "x", -4):
        b = bars(SESSION, [10, 10, 10])
        b[1]["volume"] = junk
        assert read(b, table([10] * 3))["reason"] == "today_gap"


def test_the_order_of_the_reasons():
    half = date(2026, 12, 24)
    kw = dict(scale_break=True, now=at(half, 9, 0))
    assert read([], {}, session=half, **kw)["reason"] == "half_day"
    seq = [read([], {}, scale_break=True, now=at(SESSION, 9, 0)), read([], {}, now=at(SESSION, 9, 0)), read([], {}),
           read([10] * 3, {}), read([10] * 3, table([0] * 3))]
    assert ["half_day"] + [r["reason"] for r in seq] == list(ID.REASONS)


def test_it_is_wired_to_nothing():
    hits = []
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND)
        if rel.parts[0] in ("tests", ".venv") or "__pycache__" in rel.parts or rel.as_posix() == "rvol_obs/intraday.py":
            continue
        src = p.read_text(encoding="utf-8", errors="ignore")
        if "rvol_obs" not in src:
            continue
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.ImportFrom) and (node.module == "rvol_obs.intraday" or (
                    node.module == "rvol_obs" and any(a.name == "intraday" for a in node.names))):
                hits.append(rel.as_posix())
            if isinstance(node, ast.Import) and any(a.name == "rvol_obs.intraday" for a in node.names):
                hits.append(rel.as_posix())
    assert hits == []
