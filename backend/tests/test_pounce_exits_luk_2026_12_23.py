"""Pounce C5 — Luk exit engine, long and short mirror (spec_CDE rev 4 §C5 luk.py; HIS-A5 swing, [C16], HIS-A7)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from zoneinfo import ZoneInfo

import pytest

from chart_maps.luk import constants as LC
from chart_maps.luk import daily as LD
from trading.pounce import params as P
from trading.pounce import exits as X
from trading.pounce.exits import gap as G
from trading.pounce.exits import luk

ET = ZoneInfo("America/New_York")


def et(y, m, d, h, mi, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=ET)


def q(t, bid, ask, bs=100, as_=100, basis="live_nbbo"):
    return {"bid": Decimal(bid), "ask": Decimal(ask), "bid_size": bs, "ask_size": as_, "quote_t": t,
            "source": "test", "basis": basis}


class Poison:
    def _boom(self, *a, **k):
        raise AssertionError("the session's daily close / an open print was read")

    __eq__ = __ne__ = __lt__ = __le__ = __gt__ = __ge__ = _boom
    __float__ = __int__ = __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = _boom
    __bool__ = __str__ = _boom
    __hash__ = None


def long_pos(**kw):
    p = {"exit_profile": "luk_long", "strategy": "LUK_LONG", "side": "long", "symbol": "LUKA", "session": "2026-12-21",
         "qty": 100, "entry_qty": 100, "fill_px": Decimal("10.05"), "fill_t": et(2026, 12, 21, 10, 0),
         "trigger": Decimal("10.00"), "stop_px": Decimal("9.80"),
         "stop": {"px": Decimal("9.80"), "qty": 100, "active": True},
         "partials": {1: {"status": "working"}, 2: {"status": "working"}}, "mgmt": {"gap_checked": "2026-12-22"}}
    p.update(kw)
    return p


def short_pos(**kw):
    p = {"exit_profile": "luk_short", "strategy": "LUK_SHORT", "side": "short", "symbol": "LUKS",
         "session": "2026-12-21", "qty": 100, "entry_qty": 100, "fill_px": Decimal("20.00"),
         "fill_t": et(2026, 12, 21, 10, 0), "trigger": Decimal("20.05"), "stop_px": Decimal("20.50"),
         "stop": {"px": Decimal("20.50"), "qty": 100, "active": True}, "partials": {},
         "mgmt": {"gap_checked": "2026-12-22"}}
    p.update(kw)
    return p


FACTS = {"ema9": "10.00", "as_of": "2026-12-21", "close": Poison()}
SFACTS = {"ema9": "20.20", "as_of": "2026-12-21", "close": Poison()}


def dos(a):
    return [x["do"] for x in a]


def whys(a):
    return [x["why"] for x in a]


def test_house_numbers_by_name():
    assert P.POUNCE_LUK_PARTIALS == ((3, Fraction(15, 100)), (5, Fraction(15, 100)))
    assert tuple(r for r, _ in P.POUNCE_LUK_PARTIALS) == LC.LUK_PARTIAL_R and LC.LUK_TRIM_PCT == 15
    assert P.POUNCE_LUK_EXIT == LC.LUK_EXIT_RULE and P.POUNCE_LUK_SHORT_EXIT == LC.LUK_SHORT_EXIT_RULE
    assert luk.ALPHA == Decimal(2) / Decimal(10) and P.POUNCE_LUK_TRAIL_EMA == 9
    assert P.POUNCE_LUK_SHORT_PARTIALS is None and P.POUNCE_LUK_MAX_HOLD_SESSIONS is None


# ═════════════════════════════════════════════ no flatten, ever (HIS-A5)
@pytest.mark.parametrize("now", [et(2026, 12, 22, 15, 55), et(2026, 11, 27, 15, 55), et(2026, 12, 24, 15, 55),
                                 et(2026, 12, 22, 15, 59)])
def test_no_flatten_at_1555_any_day(now):
    p = long_pos(session="2026-11-25", fill_t=et(2026, 11, 25, 10, 0), mgmt={"gap_checked": now.date().isoformat()})
    a = luk.step(p, None, q(now, "10.30", "10.32"), now, {"facts": dict(FACTS, as_of="x")})
    assert "exit_all" not in dos(a) and "sell_partial" not in dos(a)


def test_NEGATIVE_no_ema_decision_before_decide_t():
    a = luk.step(long_pos(), None, q(et(2026, 12, 22, 15, 54), "9.00", "9.02"), et(2026, 12, 22, 15, 54, 59),
                 {"facts": FACTS})
    assert a == []


# ═════════════════════════════════════════════ provisional EMA9 exit at decide_t
def test_price_under_provisional_ema9_exits():
    now = et(2026, 12, 22, 15, 55)
    assert luk.provisional_ema9(Decimal("9.90"), Decimal("10.00")) == Decimal("9.98")
    a = luk.step(long_pos(), None, q(now, "9.90", "9.92"), now, {"facts": FACTS})
    assert dos(a) == ["exit_all"] and a[0]["why"] == luk.WHY_EMA_EXIT and a[0]["side"] == "sell"
    assert a[0]["px"] is None and a[0]["ema9"] == Decimal("9.98")             # live: the bounded exit, D2 prices it


def test_price_over_provisional_ema9_holds_overnight():
    now = et(2026, 12, 22, 15, 55)
    a = luk.step(long_pos(), None, q(now, "10.10", "10.12"), now, {"facts": FACTS})
    assert dos(a) == ["hold"] and a[0]["why"] == luk.WHY_EMA_HOLD and a[0]["decided_session"] == "2026-12-22"
    later = luk.step(long_pos(mgmt={"gap_checked": "2026-12-22", "ema_decided": "2026-12-22"}), None,
                     q(et(2026, 12, 22, 15, 58), "9.00", "9.02"), et(2026, 12, 22, 15, 58), {"facts": FACTS})
    assert later == []                                                        # decided once per session


def test_NEGATIVE_facts_missing_stale_or_quote_stale_never_exit():
    now = et(2026, 12, 22, 15, 55)
    qt = q(now, "9.00", "9.02")
    assert whys(luk.step(long_pos(), None, qt, now, {})) == [luk.WHY_EMA_FACTS_MISSING]
    assert whys(luk.step(long_pos(), None, qt, now, {"facts": dict(FACTS, as_of="2026-12-22")})) == \
        [luk.WHY_EMA_FACTS_STALE]                                             # includes today: not rows before
    assert whys(luk.step(long_pos(), None, q(now - timedelta(seconds=31), "9.00", "9.02"), now,
                         {"facts": FACTS})) == [luk.WHY_EMA_PRICE_MISSING]
    assert whys(luk.step(long_pos(), None, q(now, "9.00", "9.02", bs=0), now, {"facts": FACTS})) == \
        [luk.WHY_EMA_PRICE_MISSING]
    assert whys(luk.step(long_pos(), None, None, now, {"facts": FACTS})) == [luk.WHY_EMA_PRICE_MISSING]


def test_half_day_decide_t_1255():
    p = long_pos(session="2026-11-25", fill_t=et(2026, 11, 25, 10, 0), mgmt={"gap_checked": "2026-11-27"})
    f = dict(FACTS, as_of="2026-11-25")
    assert luk.step(p, None, q(et(2026, 11, 27, 12, 54), "9.0", "9.02"), et(2026, 11, 27, 12, 54, 59),
                    {"facts": f}) == []
    a = luk.step(p, None, q(et(2026, 11, 27, 12, 55), "9.90", "9.92"), et(2026, 11, 27, 12, 55), {"facts": f})
    assert dos(a) == ["exit_all"]


# ═════════════════════════════════════════════ partials 3R / 5R from the ACTUAL fill, 15 % each, floor
def test_partials_3r_5r_from_actual_fill_15pct_floor():
    p = long_pos(partials={})
    a = luk.step(p, None, None, et(2026, 12, 22, 11, 0), {})
    sp = [x for x in a if x["do"] == "sell_partial"]
    assert [(x["k"], x["px"], x["qty"], x["tif"]) for x in sp] == [(1, Decimal("10.80"), 15, "gtc"),
                                                                  (2, Decimal("11.30"), 15, "gtc")]
    a7 = luk.step(long_pos(partials={}, qty=7, entry_qty=7, stop={"px": Decimal("9.80"), "qty": 7, "active": True}),
                  None, None, et(2026, 12, 22, 11, 0), {})
    assert [x["qty"] for x in a7 if x["do"] == "sell_partial"] == [1, 1]        # floor(7 × 0.15) = 1


def test_NEGATIVE_partials_not_from_trigger_and_zero_skipped():
    p = long_pos(partials={}, fill_px=Decimal("10.20"))                        # R = 0.40, not trigger − S = 0.20
    px = [x["px"] for x in luk.step(p, None, None, et(2026, 12, 22, 11, 0), {}) if x["do"] == "sell_partial"]
    assert px == [Decimal("11.40"), Decimal("12.20")]
    p6 = long_pos(partials={}, qty=6, entry_qty=6, stop={"px": Decimal("9.80"), "qty": 6, "active": True})
    a = luk.step(p6, None, None, et(2026, 12, 22, 11, 0), {})
    assert "sell_partial" not in dos(a) and whys(a) == [luk.WHY_PARTIAL_ZERO] * 2


# ═════════════════════════════════════════════ short mirror
def test_short_exits_on_provisional_close_above_ema9():
    now = et(2026, 12, 22, 15, 55)
    a = luk.step(short_pos(), None, q(now, "20.38", "20.40"), now, {"facts": SFACTS})
    assert dos(a) == ["exit_all"] and a[0]["side"] == "buy_to_cover"
    b = luk.step(short_pos(), None, q(now, "20.08", "20.10"), now, {"facts": SFACTS})
    assert dos(b) == ["hold"] and b[0]["why"] == luk.WHY_EMA_HOLD


def test_short_has_no_partials_by_default():
    a = luk.step(short_pos(), None, None, et(2026, 12, 22, 11, 0), {})
    assert a == []


def test_short_stop_above_entry_is_the_protected_cover():
    a = luk.step(short_pos(stop=None), None, None, et(2026, 12, 22, 11, 0), {})
    assert a[0]["do"] == "place_stop" and a[0]["px"] == Decimal("20.50") and a[0]["side"] == "buy_to_cover"


def test_short_partials_mirror_only_when_his_call_sets_them(monkeypatch):
    monkeypatch.setattr(P, "POUNCE_LUK_SHORT_PARTIALS", P.POUNCE_LUK_PARTIALS)
    a = luk.step(short_pos(), None, None, et(2026, 12, 22, 11, 0), {})
    assert [(x["px"], x["side"]) for x in a if x["do"] == "sell_partial"] == [(Decimal("18.50"), "buy_to_cover"),
                                                                             (Decimal("17.50"), "buy_to_cover")]


# ═════════════════════════════════════════════ corporate actions (HC-C24)
def test_corp_action_frozen():
    a = luk.step(long_pos(), None, None, et(2026, 12, 22, 15, 55), {"corp_action": {"split": True}, "facts": FACTS})
    assert whys(a) == [luk.WHY_FROZEN] and a[0]["flag"] == luk.WHY_FROZEN
    b = luk.step(short_pos(), None, None, et(2026, 12, 22, 11, 0),
                 {"corp_action": {"ex_dividend": True, "dividend_ps": Decimal("0.25")}})
    assert whys(b) == [luk.WHY_FROZEN] and b[0]["dividend_owed_usd"] == Decimal("25.00")
    c = luk.step(short_pos(), None, None, et(2026, 12, 22, 11, 0), {"corp_action": {"ex_dividend": True}})
    assert c[0]["dividend_text"] == luk.DIVIDEND_NOT_MODELED and "dividend_owed_usd" not in c[0]


def test_NEGATIVE_long_ex_dividend_is_not_frozen_and_frozen_still_protects():
    a = luk.step(long_pos(partials={}), None, None, et(2026, 12, 22, 11, 0), {"corp_action": {"ex_dividend": True}})
    assert luk.WHY_FROZEN not in whys(a) and "sell_partial" in dos(a)
    b = luk.step(long_pos(stop=None), None, None, et(2026, 12, 22, 11, 0), {"corp_action": {"split": True}})
    assert dos(b) == ["place_stop", "hold"]


# ═════════════════════════════════════════════ next_open mode (HC-C14): trusted close, first bid at the next open
def _trusted(d: date) -> float:
    return LD.close_epoch(d) + float(LC.LUK_DAILY_TRUST_AFTER_SEC) + 1


def test_next_open_mode_exits_first_bid_less_gap_slippage():
    p = long_pos(session="2026-12-21", mgmt={})
    f = {"as_of": "2026-12-22", "close": "9.90", "ema9": "10.00", "daily_cached_at": _trusted(date(2026, 12, 22))}
    quotes = [q(et(2026, 12, 23, 9, 29, 59), "9.10", "9.12"), q(et(2026, 12, 23, 9, 30, 2), "9.85", "9.87")]
    a = luk.step(p, None, None, et(2026, 12, 23, 9, 31), {"luk_exit_exec": "next_open", "facts": f, "quotes": quotes})
    ex = [x for x in a if x["do"] == "exit_all"]
    assert len(ex) == 1 and ex[0]["why"] == luk.WHY_NEXT_OPEN_EXIT and ex[0]["px"] == Decimal("9.8401")
    assert ex[0]["quote_t"] == et(2026, 12, 23, 9, 30, 2)


def test_NEGATIVE_next_open_untrusted_close_or_no_quote():
    p = long_pos(session="2026-12-21", mgmt={})
    f = {"as_of": "2026-12-22", "close": "9.90", "ema9": "10.00",
         "daily_cached_at": LD.close_epoch(date(2026, 12, 22)) - 5}
    quotes = [q(et(2026, 12, 23, 9, 30, 2), "9.85", "9.87")]
    a = luk.step(p, None, None, et(2026, 12, 23, 9, 31), {"luk_exit_exec": "next_open", "facts": f, "quotes": quotes})
    assert "exit_all" not in dos(a) and luk.WHY_EMA_FACTS_STALE in whys(a)
    f2 = dict(f, daily_cached_at=_trusted(date(2026, 12, 22)))
    b = luk.step(p, None, None, et(2026, 12, 23, 9, 31), {"luk_exit_exec": "next_open", "facts": f2, "quotes": []})
    assert "exit_all" not in dos(b) and b[-1]["why"] == G.GAP_NO_QUOTE
    with pytest.raises(ValueError):
        luk.step(p, None, None, et(2026, 12, 23, 9, 31), {"luk_exit_exec": "fixed_1555"})


# ═════════════════════════════════════════════ [C16] replay pre_close_provisional
def _replay_bars(extra_after=False):
    bars = [(et(2026, 12, 22, 15, 53), Decimal("10"), Decimal("10"), Decimal("9.9"), Decimal("9.95"), 10),
            (et(2026, 12, 22, 15, 54), Poison(), Decimal("10"), Decimal("9.85"), Decimal("9.90"), 10)]
    if extra_after:
        bars.append((et(2026, 12, 22, 15, 55), Decimal("9.9"), Decimal("9.9"), Decimal("9.8"), Decimal("9.85"), 10))
    return {"1m": {"bars": bars, "through_t": et(2026, 12, 22, 15, 55)}}


def test_replay_decision_bar_close_fill_first_quote_less_intraday_slippage():
    now = et(2026, 12, 22, 15, 55, 30)
    quotes = [q(et(2026, 12, 22, 15, 55, 10), "9.95", "9.97", basis="massive_v3_quotes"),   # before the decision
              q(et(2026, 12, 22, 15, 55, 31), "9.88", "9.90", basis="massive_v3_quotes")]
    a = luk.step(long_pos(), _replay_bars(), None, now, {"facts": FACTS, "mode": "replay", "quotes": quotes})
    assert dos(a) == ["exit_all"] and a[0]["price"] == Decimal("9.90")
    assert a[0]["px"] == Decimal("9.8701") and a[0]["quote_t"] == et(2026, 12, 22, 15, 55, 31)


def test_luk_replay_never_reads_daily_close():
    now = et(2026, 12, 22, 15, 55, 30)
    f = {"ema9": "10.00", "as_of": "2026-12-21", "close": Poison(), "daily_close_2026_12_22": Poison()}
    quotes = [q(et(2026, 12, 22, 15, 55, 31), "9.88", "9.90", basis="massive_v3_quotes")]
    a = luk.step(long_pos(), _replay_bars(), None, now, {"facts": f, "mode": "replay", "quotes": quotes})
    assert dos(a) == ["exit_all"]


def test_NEGATIVE_replay_bar_after_decide_t_raises_and_unsettled_holds():
    with pytest.raises(X.FutureBar):
        luk.step(long_pos(), _replay_bars(extra_after=True), None, et(2026, 12, 22, 15, 55, 30),
                 {"facts": FACTS, "mode": "replay"})
    a = luk.step(long_pos(), {"1m": {"bars": [], "through_t": None}}, None, et(2026, 12, 22, 15, 55, 10),
                 {"facts": FACTS, "mode": "replay"})
    assert whys(a) == [luk.WHY_EMA_BAR_UNSETTLED]
    b = luk.step(long_pos(), {"1m": {"bars": [], "through_t": None}}, None, et(2026, 12, 22, 15, 55, 30),
                 {"facts": FACTS, "mode": "replay"})
    assert whys(b) == [luk.WHY_EMA_PRICE_MISSING]


def test_replay_bar_synth_fill_labelled_next_bar_open():
    now = et(2026, 12, 22, 15, 55, 30)
    a = luk.step(long_pos(), _replay_bars(), None, now, {"facts": FACTS, "mode": "replay", "basis": "bar_synth"})
    assert dos(a) == ["exit_all"] and a[0]["px"] is None and a[0]["basis"] == "bar_synth"
    nxt = (et(2026, 12, 22, 15, 55), Decimal("9.86"), Decimal("9.9"), Decimal("9.8"), Decimal("9.85"), 10)
    f = luk.bar_synth_fill(nxt, "long")
    assert f["px"] == Decimal("9.8501") and f["basis"] == "bar_synth"


def test_NEGATIVE_replay_no_quote_after_decision_held():
    now = et(2026, 12, 22, 15, 55, 30)
    a = luk.step(long_pos(), _replay_bars(), None, now, {"facts": FACTS, "mode": "replay", "quotes": []})
    assert "exit_all" not in dos(a) and a[0]["why"] == G.GAP_NO_QUOTE


# ═════════════════════════════════════════════ held overnight: gap at the open, ah breach, weekends
def test_held_overnight_open_not_through_records_checked_session():
    p = long_pos(mgmt={})
    a = luk.step(p, None, None, et(2026, 12, 22, 9, 31), {"quotes": [q(et(2026, 12, 22, 9, 30, 1), "9.95", "9.97")]})
    assert whys(a) == [G.OPEN_NOT_THROUGH] and a[0]["checked_session"] == "2026-12-22"


def test_weekend_is_held_not_market_day():
    p = long_pos(session="2026-12-18", fill_t=et(2026, 12, 18, 10, 0))
    a = luk.step(p, None, None, et(2026, 12, 19, 12, 0), {})
    assert whys(a) == [X.WHY_NOT_MARKET_DAY]


def test_calendar_unknown_luk_held_protect_only():
    p = long_pos(session="2027-12-31", fill_t=et(2027, 12, 31, 10, 0), stop=None)
    a = luk.step(p, None, None, et(2028, 1, 3, 15, 55), {"facts": FACTS})
    assert dos(a) == ["place_stop", "hold"] and a[1]["why"] == X.WHY_CALENDAR_UNKNOWN
