"""Pounce C3 — short P&L and borrow accrual (spec_CDE rev 4 §C3; HIS-A2 "correct short P&L"). Pure helpers in costs.py:
sign, fees on the SHORT SALE (the sell side), calendar-day borrow (Fri→Mon, across a holiday), realized R from the one
side-aware risk helper, and no cap on a gap loss. Negatives first."""
from __future__ import annotations

from datetime import date
from decimal import Decimal as D

import pytest

from scalping import costs as SC
from trading.pounce import costs as C
from trading.pounce import shortability as SH
from trading.pounce import sizing as Z

FRI, SAT, SUN, MON = date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 20), date(2026, 12, 21)


# ═════════════════════════════════════════════ negatives first
def test_NEGATIVE_cover_more_than_sold_or_no_entry_raises():
    with pytest.raises(ValueError):
        C.pnl_short([{"qty": 10, "px": D("10")}], [{"qty": 11, "px": D("9")}], [])
    with pytest.raises(ValueError):
        C.pnl_short([], [], [])


def test_NEGATIVE_borrow_with_no_rate_or_no_close_is_unknown_never_zero():
    with pytest.raises(C.BorrowUnknown):
        C.accrue_borrow(100, {FRI: D("10")}, {SAT: D("5")}, FRI, MON, days_per_year=365)
    with pytest.raises(C.BorrowUnknown):
        C.accrue_borrow(100, {SAT: D("10")}, D("5"), FRI, MON, days_per_year=365)
    with pytest.raises(ValueError):
        C.accrue_borrow(100, D("10"), D("5"), MON, FRI, days_per_year=365)
    with pytest.raises(ValueError):
        C.accrue_borrow(-1, D("10"), D("5"), FRI, MON, days_per_year=365)


def test_NEGATIVE_realized_r_never_guessed():
    assert C.realized_r(D("5"), D("0")) is None
    assert C.realized_r(D("5"), D("-3")) is None
    assert C.realized_r(D("5"), None) is None and C.realized_r(None, D("10")) is None


# ═════════════════════════════════════════════ sign
def test_profit_when_cover_under_entry():
    r = C.pnl_short([{"qty": 100, "px": D("10.00")}], [{"qty": 100, "px": D("9.50")}], [], fees=D("0"))
    assert r["gross_usd"] == D("50.00") and r["pnl_usd"] == D("50.00") and r["open_qty"] == 0


def test_loss_when_cover_over_entry():
    r = C.pnl_short([{"qty": 100, "px": D("10.00")}], [{"qty": 100, "px": D("10.40")}], [], fees=D("0"))
    assert r["gross_usd"] == D("-40.00") and r["pnl_usd"] < 0


def test_partial_cover_realizes_only_the_covered_shares():
    r = C.pnl_short([{"qty": 60, "px": D("10")}, {"qty": 40, "px": D("11")}], [{"qty": 50, "px": D("9")}], [],
                    fees=D("0"))
    assert r["avg_entry"] == D("10.4") and r["gross_usd"] == D("50") * (D("10.4") - D("9")) and r["open_qty"] == 50


# ═════════════════════════════════════════════ fees on the short sale (the sell side, scalping/costs.py:27-30)
def test_sec_and_finra_on_the_short_sale():
    r = C.pnl_short([{"qty": 100, "px": D("10.00")}], [{"qty": 100, "px": D("9.00")}], [])
    fp = r["fee_parts"]
    assert fp["sec_usd"] == D("1000.00") * D(repr(SC.SEC_FEE_PCT_SELL)) / 100
    assert fp["taf_usd"] == D(repr(SC.FINRA_TAF_PER_SHARE_SELL)) * 100
    assert fp["commission_usd"] == D(repr(SC.COMMISSION_PER_SHARE)) * 200
    assert r["fees_usd"] == fp["sec_usd"] + fp["taf_usd"] + fp["commission_usd"]
    assert r["pnl_usd"] == D("100.00") - r["fees_usd"]


def test_NEGATIVE_sell_side_fees_scale_with_the_short_sale_not_the_cover():
    a = C.pnl_short([{"qty": 100, "px": D("10")}], [{"qty": 100, "px": D("9")}], [])["fee_parts"]
    b = C.pnl_short([{"qty": 100, "px": D("10")}], [{"qty": 100, "px": D("5")}], [])["fee_parts"]
    assert a["sec_usd"] == b["sec_usd"] and a["taf_usd"] == b["taf_usd"]


# ═════════════════════════════════════════════ borrow in calendar days
def test_borrow_fri_to_mon_three_calendar_days():
    rows = C.borrow_rows(100, {FRI: D("10")}, D("3.65"), FRI, MON, days_per_year=365)
    assert [r["date"] for r in rows] == [FRI, SAT, SUN]
    assert [r["px_carried"] for r in rows] == [False, True, True]
    assert all(r["borrow_usd"] == D("100") * D("10") * D("3.65") / 100 / 365 for r in rows)
    total = C.accrue_borrow(100, {FRI: D("10")}, D("3.65"), FRI, MON, days_per_year=365)
    assert total == sum((r["borrow_usd"] for r in rows), D(0)) and total == D("0.3")
    p = C.pnl_short([{"qty": 100, "px": D("10")}], [{"qty": 100, "px": D("10")}], rows, fees=D("0"))
    assert p["borrow_usd"] == D("0.3") and p["pnl_usd"] == D("-0.3")


def test_borrow_across_a_holiday():
    wed, mon = date(2026, 12, 23), date(2026, 12, 28)
    rows = C.borrow_rows(10, {wed: D("20"), date(2026, 12, 24): D("21")}, D("10"), wed, mon, days_per_year=365)
    assert len(rows) == 5 and rows[1]["px_close"] == D("21") and rows[2]["date"] == date(2026, 12, 25)
    assert rows[2]["px_carried"] and rows[2]["px_close"] == D("21")


def test_unknown_rate_day_carries_the_last_rate_flagged_stale():
    rows = C.borrow_rows(100, D("10"), {FRI: D("10"), SUN: D("20")}, FRI, MON, days_per_year=365)
    assert [r["fee_rate_annual"] for r in rows] == [D("10"), D("10"), D("20")]
    assert [r["borrow_rate_stale"] for r in rows] == [False, True, False]


def test_same_day_cover_accrues_nothing_and_day_count_defaults_to_the_house():
    assert C.accrue_borrow(100, D("10"), D("50"), MON, MON) == D(0)
    rows = C.borrow_rows(100, D("10"), D("36.5"), FRI, SAT)
    assert rows[0]["days_per_year"] == SH.days_per_year() == 365


# ═════════════════════════════════════════════ realized R from the one side-aware helper [C10]
def test_realized_r_uses_risk_ps_and_is_positive_risk():
    fill, S, cost, qty = D("10.00"), D("10.50"), D("0.02"), 19
    risk = Z.initial_risk_usd("short", qty, fill, S, cost)
    assert risk == qty * (S - fill + cost) > 0
    p = C.pnl_short([{"qty": qty, "px": fill}], [{"qty": qty, "px": D("9.00")}], [], fees=D("0"))
    assert C.realized_r(p["pnl_usd"], risk) == p["pnl_usd"] / risk > 0


def test_gap_through_the_short_stop_loses_more_than_1r():
    fill, S, cost, qty = D("10.00"), D("10.50"), D("0.02"), 19
    risk = Z.initial_risk_usd("short", qty, fill, S, cost)
    gap_cover = D("12.00")
    p = C.pnl_short([{"qty": qty, "px": fill}], [{"qty": qty, "px": gap_cover}], [])
    rr = C.realized_r(p["pnl_usd"], risk)
    assert rr < D("-1") and p["pnl_usd"] < -risk
