"""chart_maps/stockfessor/setup.py — the pure detector (spec rev 5 §3.3, WP-1).

The YSXT golden runs on REAL fixtures: the 12-11 1-minute day (one read-only Massive fetch) → GB.build_frames reproduces
GG's stored 5-min tile, and his trade reads push 09:35 → fail 09:40 → reclaim 10:05 → entry at the first minute ≥
10:05:30, under every hold reading, both round-lift settings and every push-fail option. The cohort rows (the p11
nightly logic, dumped read-only) pin the held counts. Every D1 negative runs on synthetic frames.
"""
from __future__ import annotations

import itertools
import json
import pathlib
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup as SU
from daytrading import data as DD
from supply_demand import key_levels as KL

FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "stockfessor"
ET = ZoneInfo("America/New_York")
UTC = timezone.utc
D2 = date(2026, 12, 11)


# ── real fixtures ─────────────────────────────────────────────────────────────────────────────────────────────────
def _raw_minutes() -> pd.DataFrame:
    rows = json.loads((FIX / "ysxt_2026_12_11_bars1.json").read_text())["bars"]
    df = pd.DataFrame(rows)
    df["ts_utc"] = pd.to_datetime(df["ts_utc"])
    df = df.set_index("ts_utc")
    return DD._filter_sessions(df, True, True)                 # what load_intraday(include_premarket, include_afterhours) keeps


def _daily() -> pd.DataFrame:
    rows = json.loads((FIX / "ysxt_2026_12_10_daily.json").read_text())["rows"]
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")


def _cohort(day: str) -> list:
    return json.loads((FIX / "cohort_rows_2026_12_10_11.json").read_text())["days"][day]


def _row(day: str, sym: str) -> dict:
    return next(r for r in _cohort(day) if r["symbol"] == sym)


RAW = _raw_minutes()
BARS1 = LG.bars_from_frame(RAW)
FRAMES = GB.build_frames("YSXT", D2, pd.Timestamp("2026-12-12 06:00", tz="UTC"), None, RAW,
                         rules=((SFR.SF_FRAME, GB.RULE_OF[SFR.SF_FRAME]),))
F5 = FRAMES.frame(SFR.SF_FRAME)


def _ysxt_day1():
    d, why = SU.day1_from(_daily(), D2, _row("2026-12-10", "YSXT"))
    assert why is None
    return d


def test_one_minute_fixture_reproduces_the_stored_tile():
    stored = {b["t"]: b for b in json.loads((FIX / "ysxt_2026_12_11_bars5.json").read_text())["bars"]}
    mine = {F5.t[i]: i for i in F5.today}
    assert set(mine) == set(stored) and len(stored) > 100
    for t, i in mine.items():
        for k, col in (("o", F5.o), ("h", F5.h), ("l", F5.l), ("c", F5.c)):
            assert abs(col[i] - stored[t][k]) <= 1e-4, (t, k)


def test_the_0930_label_bucket_is_premarket_and_0935_is_the_first_rth_bar():
    by = {F5.t[i]: F5.session[i] for i in F5.today}
    assert by["2026-12-11 09:30"] == "premarket"
    assert by["2026-12-11 09:35"] == "rth"
    assert "2026-12-11 09:45" not in by and "2026-12-11 10:00" not in by        # the two halts


def test_ysxt_day1_from_the_real_daily_frame():
    d = _ysxt_day1()
    assert (d.day1, d.o, d.h, d.l, d.c, d.pdh) == ("2026-12-10", 0.59, 4.6, 0.5599, 3.34, 4.6)
    assert d.w52_high == 4.6 and d.w52_set_on == "2026-12-10" and SU.w52_stack(d) is True
    assert d.n_daily >= SFR.SF_W52_BARS and d.run_pct == pytest.approx(768.0883)
    assert SU.round_above(d.pdh) == 5.0 and SU.level_of(d) == 4.6
    assert SU.skip_px(d) == 6.68


def _entry_minute():
    settle = datetime(2026, 12, 11, 10, 5, tzinfo=ET).astimezone(UTC) + timedelta(seconds=GC.BAR_SETTLE_SEC)
    return next(b for b in BARS1 if b[0] >= settle)


COMBOS = list(itertools.product((False, True), SFR.SF_HOLD_RULES, SFR.SF_PUSH_FAILS))


@pytest.mark.parametrize("lift,hold,fail", COMBOS)
def test_ysxt_golden_every_combination(monkeypatch, lift, hold, fail):
    monkeypatch.setattr(SFR, "SF_ROUND_LIFTS_TRIGGER", lift)
    monkeypatch.setattr(SFR, "SF_HOLD_RULE", hold)
    monkeypatch.setattr(SFR, "SF_PUSH_FAIL", fail)
    d = _ysxt_day1()
    rd = SU.read(d, F5, BARS1)
    em = _entry_minute()
    assert tuple(rd) == SU.READ_KEYS
    assert rd["state"] == "triggered"
    assert rd["push_t"] == "2026-12-11 09:35" and rd["fail_t"] == "2026-12-11 09:40" and rd["push_high"] == 4.9699
    assert rd["reclaim_t"] == "2026-12-11 10:05"
    assert rd["level"] == (5.0 if lift else 4.6)
    assert rd["entry_t"] == LG._iso_t(em[0]) and rd["entry_px"] == em[1]
    assert em[0].astimezone(ET).strftime("%H:%M") == "10:09" and em[1] == 5.24       # off the 10:05–10:09 halt


def test_ysxt_gain_is_the_gain_at_entry_never_at_the_level():
    d = _ysxt_day1()
    rd = SU.read(d, F5, BARS1)
    assert rd["gain_pct"] == pytest.approx(56.886, abs=1e-3)
    assert rd["gain_pct"] != pytest.approx((4.6 / 3.34 - 1) * 100, abs=0.5)        # +37.7% at the level
    ck = SU.checks(d, rd, float_shares=9_412_574, spx_pct=None, price=rd["entry_px"])
    assert ck["up_pct"] == rd["gain_pct"]
    assert (ck["float_ok"], ck["cap_s3_ok"], ck["cap_s8_ok"], ck["cap_t_ok"], ck["price_ok"], ck["spx_ok"]) == \
        (True, False, False, True, True, None)


# ── the cohort rows (the nightly list of §1.4) ────────────────────────────────────────────────────────────────────
def test_12_11_ten_of_eighteen_held_open_high():
    rows = _cohort("2026-12-11")
    held = [r["symbol"] for r in rows if SU.holds_bar(r)["open_high"]]
    assert len(rows) == 18
    assert held == ["CABO", "AIIO", "ZSQR", "PASW", "GVH", "PMEC", "XTLB", "SFIX", "FISN", "AUC"]


def test_12_10_thirteen_of_seventeen_held_open_high():
    rows = _cohort("2026-12-10")
    held = {r["symbol"] for r in rows if SU.holds_bar(r)["open_high"]}
    assert len(rows) == 17
    assert held == {"YSXT", "CNEY", "TOPP", "JUNS", "AURE", "YDKG", "JZ", "YXT", "NXL", "APUS", "LICN", "SPWR", "AXG"}


def test_neg_ysxt_12_11_not_held_under_every_reading():
    assert SU.holds_bar(_row("2026-12-11", "YSXT")) == {r: False for r in SFR.SF_HOLD_RULES}


def test_neg_nxl_12_11_not_held_and_fisn_12_11_held():
    assert SU.holds_bar(_row("2026-12-11", "NXL"))["open_high"] is False
    fisn = _row("2026-12-11", "FISN")
    assert SU.holds_bar(fisn)["open_high"] is True and fisn["c"] == 5.1
    assert SU.half_px(fisn["o"], fisn["h"], fisn["l"], "open_high") == 4.21


def test_ysxt_12_10_half_prices_fraction_exact():
    r = _row("2026-12-10", "YSXT")
    got = {k: Fraction(repr(SU.half_px(r["o"], r["h"], r["l"], k))) for k in SFR.SF_HOLD_RULES}
    assert got == {"open_high": Fraction("2.595"), "mid_range": Fraction("2.57995"), "half_high": Fraction("2.30")}


def test_holds_of_day1_equals_holds_bar_of_its_row():
    d = _ysxt_day1()
    assert SU.holds(d) == SU.holds_bar(_row("2026-12-10", "YSXT"))


def test_neg_holds_bar_refuses_a_junk_row():
    for bad in ({"o": 1, "h": float("nan"), "l": 1, "c": 1}, {"o": 1, "h": 2, "l": 0, "c": 1}, {"o": 1, "h": 2, "l": 1}):
        with pytest.raises((ValueError, KeyError)):
            SU.holds_bar(bad)


def test_held_exactly_at_the_middle_counts():
    assert SU.holds_bar({"o": 1.0, "h": 3.0, "l": 1.0, "c": 2.0})["open_high"] is True
    assert SU.holds_bar({"o": 1.0, "h": 3.0, "l": 1.0, "c": 1.9999})["open_high"] is False


# ── day1_from negatives ───────────────────────────────────────────────────────────────────────────────────────────
def _synthetic_daily(last_day: str, n: int, last: dict) -> pd.DataFrame:
    idx = pd.bdate_range(end=pd.Timestamp(last_day), periods=n)
    df = pd.DataFrame({"open": 1.0, "high": 1.5, "low": 0.9, "close": 1.2, "volume": 1e6}, index=idx)
    for k, v in last.items():
        df.loc[idx[-1], k] = v
    return df


FISN_ROW = {"symbol": "FISN", "o": 3.32, "h": 5.1, "l": 3.31, "c": 5.1, "prev_close": 3.36, "run_pct": 51.7857}


def test_neg_day1_from_tile_type_high_mismatch_is_bars_disagree():
    df = _synthetic_daily("2026-12-11", 300, {"open": 3.32, "high": 4.10, "low": 3.31, "close": 5.1})
    assert SU.day1_from(df, date(2026, 12, 14), FISN_ROW) == (None, "bars_disagree")


def test_neg_day1_from_close_mismatch_is_bars_disagree():
    df = _synthetic_daily("2026-12-11", 300, {"open": 3.32, "high": 5.1, "low": 3.31, "close": 4.9})
    assert SU.day1_from(df, date(2026, 12, 14), FISN_ROW) == (None, "bars_disagree")


def test_day1_from_agrees_to_the_cent():
    df = _synthetic_daily("2026-12-11", 300, {"open": 3.32, "high": 5.104, "low": 3.31, "close": 5.096})
    d, why = SU.day1_from(df, date(2026, 12, 14), FISN_ROW)
    assert why is None and d.h == 5.1 and d.pdh == 5.104


def test_neg_day1_from_pdh_as_of_not_day1():
    df = _synthetic_daily("2026-12-10", 300, {"high": 5.1, "close": 5.1})
    assert SU.day1_from(df, date(2026, 12, 14), FISN_ROW) == (None, "as_of")


def test_neg_day1_from_empty_or_none_frame():
    assert SU.day1_from(None, date(2026, 12, 14), FISN_ROW) == (None, "no_daily")
    assert SU.day1_from(pd.DataFrame(columns=["open", "high", "low", "close"]), date(2026, 12, 14), FISN_ROW) == \
        (None, "no_daily")


def test_neg_day1_from_cuts_rows_of_the_session_itself():
    df = _synthetic_daily("2026-12-14", 300, {"high": 9.0, "close": 9.0})     # a partial day-2 bar must never be "day 1"
    df.loc[pd.Timestamp("2026-12-11"), ["open", "high", "low", "close"]] = [3.32, 5.1, 3.31, 5.1]
    d, why = SU.day1_from(df, date(2026, 12, 14), FISN_ROW)
    assert why is None and d.pdh == 5.1 and d.n_daily == 299


def test_neg_under_252_rows_no_52_week_read():
    df = _daily().tail(SFR.SF_W52_BARS - 1)
    d, why = SU.day1_from(df, D2, _row("2026-12-10", "YSXT"))
    assert why is None and d.w52_high is None and d.w52_set_on is None and SU.w52_stack(d) is None


# ── synthetic day 2 (D1 negatives) ────────────────────────────────────────────────────────────────────────────────
S = "2026-12-14"


def frame(rows) -> GB.Frame:
    """rows: (HH:MM label, o, h, l, c[, session]) — the RIGHT label; session defaults by the house rule (label ≤ 09:30
    premarket, after 16:00 afterhours)."""
    o, h, l, c, t, ss = [], [], [], [], [], []                  # noqa: E741
    for r in rows:
        hm, oo, hh, ll, cc = r[:5]
        sess = r[5] if len(r) > 5 else ("premarket" if hm <= "09:30" else ("rth" if hm <= "16:00" else "afterhours"))
        o.append(oo), h.append(hh), l.append(ll), c.append(cc), t.append(f"{S} {hm}"), ss.append(sess)
    n = len(t)
    return GB.Frame(o=o, h=h, l=l, c=c, v=[0.0] * n, t=t, session=ss, ema9=[None] * n, ema21=[None] * n,
                    today=range(n), df=pd.DataFrame())


def minutes(*rows) -> list:
    """(HH:MM, open) → LG.bars_from_frame-shaped minute bars."""
    out = []
    for hm, px in rows:
        hh, mm = (int(x) for x in hm.split(":"))
        t = datetime(2026, 12, 14, hh, mm, tzinfo=ET).astimezone(UTC)
        out.append((t, px, px, px, px))
    return out


def day1(c=3.5, pdh=4.6) -> SU.Day1:
    return SU.Day1(day1="2026-12-11", o=1.0, h=pdh, l=0.9, c=c, prev_close=1.0, run_pct=360.0, pdh=pdh,
                   w52_high=None, w52_set_on=None, n_daily=300)


def test_not_held_is_terminal_whatever_day_2_does():
    rd = SU.read(day1(c=2.7), frame([("09:35", 4.5, 5.0, 4.4, 4.9)]), minutes(("09:36", 4.9)))
    assert rd["state"] == "not_held" and rd["push_t"] is None


def test_no_rth_bucket_is_waiting():
    assert SU.read(day1(), frame([]), [])["state"] == "waiting"


def test_neg_premarket_over_p_starts_nothing():
    F = frame([("09:20", 4.7, 5.2, 4.5, 4.5), ("09:30", 4.7, 5.0, 4.4, 4.4)])     # PM high 5.20, red ≤ P — premarket
    rd = SU.read(day1(), F, minutes(("09:31", 4.4)))
    assert rd["state"] == "waiting" and rd["push_t"] is None and rd["fail_t"] is None


def test_neg_the_0930_label_bucket_never_pushes():
    F = frame([("09:30", 4.5, 4.9, 4.4, 4.4), ("09:35", 4.4, 4.5, 4.3, 4.5)])
    rd = SU.read(day1(), F, [])
    assert rd["push_t"] is None and rd["state"] == "waiting"


def test_neg_no_wick_over_then_green_over_first_push_default_but_triggered_under_red_close(monkeypatch):
    F = frame([("09:35", 4.5, 4.55, 4.3, 4.4), ("09:40", 4.4, 4.8, 4.4, 4.75)])
    m = minutes(("09:41", 4.76))
    assert SU.read(day1(), F, m)["state"] == "first_push"
    monkeypatch.setattr(SFR, "SF_PUSH_FAIL", "red_close_at_or_under")
    rd = SU.read(day1(), F, m)
    assert rd["state"] == "triggered" and rd["fail_t"] == f"{S} 09:35" and rd["reclaim_t"] == f"{S} 09:40"


def test_a_wick_over_closing_red_under_is_push_and_fail_in_one_bucket(monkeypatch):
    F = frame([("09:35", 4.55, 4.7, 4.3, 4.4)])
    rd = SU.read(day1(), F, [])
    assert rd["state"] == "push_failed" and rd["push_t"] == rd["fail_t"] == f"{S} 09:35" and rd["push_high"] == 4.7
    monkeypatch.setattr(SFR, "SF_PUSH_WICK_IN_FAIL_BAR", False)
    rd = SU.read(day1(), F, [])
    assert rd["state"] == "first_push" and rd["fail_t"] is None


def _quiet(to_hm: str):
    rows, t = [], datetime(2026, 12, 14, 9, 35)
    while t.strftime("%H:%M") <= to_hm:
        rows.append((t.strftime("%H:%M"), 4.3, 4.5, 4.2, 4.4))
        t += timedelta(minutes=SFR.SF_FRAME_MIN)
    return rows


def test_neg_never_over_p_is_waiting_then_no_push():
    assert SU.read(day1(), frame(_quiet("10:25")), [])["state"] == "waiting"
    assert SU.read(day1(), frame(_quiet("10:30")), [])["state"] == "no_push"


def test_neg_round_lift_on_a_push_under_l_still_fails_on_p(monkeypatch):
    monkeypatch.setattr(SFR, "SF_ROUND_LIFTS_TRIGGER", True)
    F = frame([("09:35", 4.5, 4.8, 4.5, 4.7), ("09:40", 4.7, 4.75, 4.4, 4.5), ("09:45", 4.5, 4.95, 4.5, 4.9)])
    rd = SU.read(day1(), F, [])
    assert rd["level"] == 5.0 and rd["fail_t"] == f"{S} 09:40" and rd["state"] == "push_failed"
    F2 = frame([("09:35", 4.5, 4.8, 4.5, 4.7), ("09:40", 4.7, 4.75, 4.4, 4.5), ("09:45", 4.5, 5.2, 4.5, 5.1)])
    assert SU.read(day1(), F2, minutes(("09:46", 5.1)))["state"] == "triggered"


def test_neg_gap_over_p_never_closing_red_under_is_first_push_then_held_over():
    rows = [(hm, 4.9, 5.0, 4.8, 4.95) for hm, *_x in _quiet("10:25")]
    assert SU.read(day1(), frame(rows), [])["state"] == "first_push"
    rows.append(("10:30", 4.9, 5.0, 4.8, 4.95))
    rd = SU.read(day1(), frame(rows), [])
    assert rd["state"] == "held_over" and rd["entry_px"] is None


def test_neg_red_close_over_p_is_not_a_fail():
    rd = SU.read(day1(), frame([("09:35", 4.9, 5.0, 4.65, 4.7)]), [])
    assert rd["state"] == "first_push" and rd["fail_t"] is None


def test_neg_a_wick_over_l_closing_at_or_under_l_is_no_reclaim():
    base = [("09:35", 4.55, 4.7, 4.3, 4.4)]
    assert SU.read(day1(), frame(base + [("09:40", 4.4, 5.0, 4.4, 4.5)]), [])["state"] == "push_failed"
    assert SU.read(day1(), frame(base + [("09:40", 4.4, 5.0, 4.4, 4.6)]), [])["state"] == "push_failed"  # close == L
    assert SU.read(day1(), frame(base + [("09:40", 4.4, 5.0, 4.4, 4.61)]), minutes(("09:41", 4.6)))["state"] == \
        "triggered"


def test_fail_no_reclaim_by_the_window_is_closed():
    rows = [("09:35", 4.55, 4.7, 4.3, 4.4)] + [(hm, 4.3, 4.5, 4.2, 4.4) for hm, *_x in _quiet("10:30")[1:]]
    assert SU.read(day1(), frame(rows), [])["state"] == "closed"


def test_reclaim_with_no_minute_yet_is_triggered_without_an_entry():
    F = frame([("09:35", 4.55, 4.7, 4.3, 4.4), ("09:40", 4.4, 4.9, 4.4, 4.8)])
    rd = SU.read(day1(), F, minutes(("09:40", 4.5)))                                 # only a minute BEFORE the settle
    assert rd["state"] == "triggered" and rd["entry_t"] is None and rd["entry_px"] is None


def test_neg_entry_minute_at_1030_is_late():
    F = frame([("09:35", 4.55, 4.7, 4.3, 4.4), ("10:25", 4.4, 4.9, 4.4, 4.8)])
    assert SU.read(day1(), F, minutes(("10:29", 4.8)))["state"] == "triggered"
    rd = SU.read(day1(), F, minutes(("10:25", 4.6), ("10:30", 4.8)))                # halted 10:26–10:29
    assert rd["state"] == "late" and rd["entry_px"] == 4.8


def test_neg_gain_100_00_triggers_100_01_is_too_extended():
    F = frame([("09:35", 4.55, 4.7, 4.3, 4.4), ("09:40", 4.4, 6.1, 4.4, 6.0)])
    assert SU.read(day1(c=3.0), F, minutes(("09:41", 6.0)))["state"] == "triggered"
    rd = SU.read(day1(c=3.0), F, minutes(("09:41", 6.0003)))
    assert rd["state"] == "too_extended" and rd["gain_pct"] == pytest.approx(100.01)


def test_neg_halted_buckets_are_simply_absent():
    F = frame([("09:35", 4.55, 4.7, 4.3, 4.4), ("10:05", 4.65, 5.12, 4.25, 5.12)])     # 09:40–10:00 halted
    rd = SU.read(day1(), F, minutes(("10:09", 5.24)))
    assert rd["state"] == "triggered" and rd["reclaim_t"] == f"{S} 10:05" and rd["entry_px"] == 5.24


def test_neg_checks_never_change_the_read(monkeypatch):
    d = _ysxt_day1()
    before = SU.read(d, F5, BARS1)
    for fl, spx, px in itertools.product((None, 1.0, 5e7), (None, -3.0, 2.0), (None, 0.4, 5.0, 50.0)):
        SU.checks(d, before, float_shares=fl, spx_pct=spx, price=px)
    monkeypatch.setattr(SU, "checks", lambda *a, **k: (_ for _ in ()).throw(AssertionError("read() called checks")))
    assert SU.read(d, F5, BARS1) == before


def test_checks_missing_inputs_are_none_and_flip_with_the_input():
    d = day1()
    ck = SU.checks(d, {}, float_shares=None, spx_pct=None, price=None)
    assert ck == {"float_ok": None, "up_pct": None, "cap_s3_ok": None, "cap_s8_ok": None, "cap_t_ok": None,
                  "price_ok": None, "spx_ok": None}
    assert SU.checks(d, {}, float_shares=19_999_999, spx_pct=-0.5, price=20.0)["float_ok"] is True
    ck = SU.checks(d, {}, float_shares=20_000_000, spx_pct=-0.51, price=20.01)
    assert (ck["float_ok"], ck["spx_ok"], ck["price_ok"]) == (False, False, False)


def test_states_and_final_are_frozen():
    assert SU.STATES == ("no_facts", "split", "not_held", "waiting", "first_push", "push_failed", "triggered", "late",
                         "too_extended", "closed", "held_over", "no_push")
    assert SU.FINAL == ("not_held", "split", "late", "too_extended", "closed", "held_over", "no_push")
    assert set(SU.FINAL) <= set(SU.STATES) and SU.DAY1_WHY == ("no_daily", "as_of", "bars_disagree")
    assert KL._HALF_CENT < 0.01


def test_neg_a_high_exactly_at_p_is_no_push():
    rd = SU.read(day1(), frame([("09:35", 4.5, 4.6, 4.3, 4.4)]), [])
    assert rd["push_t"] is None and rd["state"] == "waiting"


def test_a_red_close_exactly_at_p_is_the_fail():
    rd = SU.read(day1(), frame([("09:35", 4.5, 4.8, 4.5, 4.7), ("09:40", 4.7, 4.75, 4.55, 4.6)]), [])
    assert rd["fail_t"] == f"{S} 09:40" and rd["state"] == "push_failed"


def test_neg_a_doji_at_or_under_p_is_not_red():
    rd = SU.read(day1(), frame([("09:35", 4.5, 4.8, 4.5, 4.7), ("09:40", 4.5, 4.75, 4.4, 4.5)]), [])
    assert rd["fail_t"] is None and rd["state"] == "first_push"
