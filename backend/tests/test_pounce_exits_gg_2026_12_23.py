"""Pounce C5 — GG_LONG exit engine (spec_CDE rev 4 §C5 gg.py; HIS-A5, HIS-A7). Negatives first where they pair.

Bars are (t_start aware, o, h, l, c, v) on the 5-minute frame; `now` is always after the last bar's close + 30 s."""
from __future__ import annotations

import ast
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import constants as GC
from trading.pounce import params as P
from trading.pounce import exits as X
from trading.pounce.exits import gap as G
from trading.pounce.exits import gg

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]


def et(y, m, d, h, mi, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=ET)


def q(t, bid, ask, bs=100, as_=100, basis="live_nbbo"):
    return {"bid": Decimal(bid), "ask": Decimal(ask), "bid_size": bs, "ask_size": as_, "quote_t": t,
            "source": "test", "basis": basis}


class Poison:
    """An open print nobody may read: any use raises."""

    def _boom(self, *a, **k):
        raise AssertionError("the open print was read")

    __eq__ = __ne__ = __lt__ = __le__ = __gt__ = __ge__ = _boom
    __float__ = __int__ = __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = _boom
    __bool__ = _boom
    __hash__ = None


def bars_rising(day=(2026, 12, 22), kiss_close=None, last=True, poison_open=False):
    """Flat 10.00 from 07:00, entry bar 09:45, then 10.02, 10.03, the breakeven bar 10:00 (close 10.10), a bar with
    an intrabar low of 9.50 but a close of 10.12, then a close of `kiss_close` (under the 9 EMA, over the 21) and,
    with `last`, a close of 9.95 (under both)."""
    y, m, d = day
    cur, out = et(y, m, d, 7, 0), []
    o = Poison() if poison_open else Decimal("10")
    while cur < et(y, m, d, 9, 45):
        out.append((cur, o, Decimal("10.01"), Decimal("9.99"), Decimal("10.00"), 1000))
        cur += timedelta(minutes=5)
    seq = [("10.01", "9.99", "10.00"), ("10.03", "10.00", "10.02"), ("10.04", "10.01", "10.03"),
           ("10.11", "10.02", "10.10"), ("10.13", "9.50", "10.12")]
    if kiss_close is not None:
        seq.append(("10.13", "10.00", kiss_close))
    if last:
        seq.append(("10.06", "9.90", "9.95"))
    for h, lo, c in seq:
        out.append((cur, Decimal("10") if not poison_open else Poison(), Decimal(h), Decimal(lo), Decimal(c), 1000))
        cur += timedelta(minutes=5)
    return out


def upto(bars, close_t):
    """The bars closed by close_t (5-min frame)."""
    return [b for b in bars if b[0] + timedelta(minutes=5) <= close_t]


def B(bars, through=None):
    return {"5m": {"bars": bars, "through_t": through}}


def pos(**kw):
    p = {"exit_profile": "gg", "strategy": "GG_LONG", "side": "long", "symbol": "ABCD", "session": "2026-12-22",
         "qty": 100, "entry_qty": 100, "fill_px": Decimal("10.00"), "fill_t": et(2026, 12, 22, 9, 47),
         "trigger": Decimal("10.00"), "stop_px": Decimal("9.80"),
         "stop": {"px": Decimal("9.80"), "qty": 100, "active": True}, "setup": "bull_flag", "partials": {},
         "add": {}, "add_leg": None}
    p.update(kw)
    return p


def dos(actions):
    return [a["do"] for a in actions]


def whys(actions):
    return [a["why"] for a in actions]


# ═════════════════════════════════════════════ parity with the GG lane (tests may read it; Pounce never imports it)
def _lane_assigns() -> dict:
    src = (BACKEND / "trading" / "gajjala_entry.py").read_text()
    out = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            out[n.targets[0].id] = n.value
    return out


def test_parity_with_gajjala_lane_management_numbers():
    lane = _lane_assigns()
    for name in ("GG_BE_AFTER_BARS", "GG_PARTIAL_FRAC", "GG_PARTIAL_AFTER", "GG_PARTIAL_STRENGTH"):
        assert ast.literal_eval(lane[name]) == getattr(gg, name), name
    assert ast.unparse(lane["GG_TRAIL_EMA"]) == "GC.EMA_FAST" and gg.GG_TRAIL_EMA == GC.EMA_FAST == 9
    assert ast.unparse(lane["GG_TRAIL_EMA_KF"]) == "GC.EMA_SLOW" and gg.GG_TRAIL_EMA_KF == GC.EMA_SLOW == 21
    assert gg.KISS_FLY == "kiss_fly"


def test_NEGATIVE_parity_reader_sees_a_changed_lane_number():
    lane = _lane_assigns()
    assert ast.literal_eval(lane["GG_BE_AFTER_BARS"]) != gg.GG_BE_AFTER_BARS + 1


# ═════════════════════════════════════════════ flatten (HIS-A5): actual close − 5, half days, never a fixed 15:55
def test_flatten_1555_on_2026_12_22():
    bars = upto(bars_rising(), et(2026, 12, 22, 10, 0))
    before = gg.step(pos(), B(bars), None, et(2026, 12, 22, 15, 54, 59))
    assert "exit_all" not in dos(before)
    at = gg.step(pos(), B(bars), None, et(2026, 12, 22, 15, 55))
    assert dos(at) == ["exit_all"] and at[0]["why"] == gg.WHY_FLATTEN and at[0]["side"] == "sell"


def test_flatten_half_day_1255():
    p = pos(session="2026-11-27", fill_t=et(2026, 11, 27, 9, 47))
    bars = upto(bars_rising((2026, 11, 27)), et(2026, 11, 27, 9, 50))
    assert "exit_all" not in dos(gg.step(p, B(bars), None, et(2026, 11, 27, 12, 54, 59)))
    a = gg.step(p, B(bars), None, et(2026, 11, 27, 12, 55))
    assert dos(a) == ["exit_all"] and a[0]["why"] == gg.WHY_FLATTEN


def test_NEGATIVE_never_1555_on_a_half_day():
    p = pos(session="2026-12-24", fill_t=et(2026, 12, 24, 9, 47))
    a = gg.step(p, B([]), None, et(2026, 12, 24, 15, 55))
    assert "exit_all" not in dos(a)
    assert whys(a) == [gg.WHY_CARRIED] and a[0]["flag"] == gg.WHY_CARRIED   # past the 13:00 close: an incident


def test_halted_flatten_blocked_then_carried_then_first_bid_next_session():
    p = pos(session="2026-11-27", fill_t=et(2026, 11, 27, 9, 47))
    halted = {"halt": {"halted": True, "resume_t": None}}
    a = gg.step(p, B([]), None, et(2026, 11, 27, 12, 55), halted)
    assert "exit_all" not in dos(a) and whys(a)[-1] == X.WHY_FLATTEN_BLOCKED
    a2 = gg.step(p, B([]), None, et(2026, 11, 27, 12, 58), halted)
    assert whys(a2)[-1] == X.WHY_FLATTEN_BLOCKED                         # retried each tick
    a3 = gg.step(p, B([]), None, et(2026, 11, 27, 13, 0), halted)
    assert whys(a3)[-1] == gg.WHY_CARRIED and a3[-1]["flag"] == gg.WHY_CARRIED
    pre = gg.step(p, B([]), None, et(2026, 11, 30, 9, 0), {"quotes": [q(et(2026, 11, 30, 8, 0), "9.10", "9.12")]})
    assert "exit_all" not in dos(pre) and whys(pre)[-1] == gg.WHY_CARRIED
    open_bars = {"5m": {"bars": [(et(2026, 11, 30, 9, 30), Poison(), Decimal("9.5"), Decimal("9.0"),
                                  Decimal("9.2"), 10)], "through_t": None}}
    quotes = [q(et(2026, 11, 30, 9, 30, 1), "9.30", "9.20"),          # crossed: skipped
              q(et(2026, 11, 30, 9, 30, 2), "9.25", "9.27")]
    out = gg.step(p, open_bars, None, et(2026, 11, 30, 9, 36), {"quotes": quotes})
    ex = [a for a in out if a["do"] == "exit_all"]
    assert len(ex) == 1 and ex[0]["why"] == gg.WHY_CARRIED
    assert ex[0]["px"] == Decimal("9.2407")                             # 9.25 × (1 − 0.1/100), down to 4 dp
    assert ex[0]["px"] == G.adverse(Decimal("9.25"), "long", P.POUNCE_GAP_SLIPPAGE_PCT)
    assert ex[0]["quote_t"] == et(2026, 11, 30, 9, 30, 2)


def test_NEGATIVE_carried_no_quote_is_held_flagged():
    p = pos(session="2026-11-27", fill_t=et(2026, 11, 27, 9, 47))
    out = gg.step(p, B([]), None, et(2026, 11, 30, 9, 40), {"quotes": []})
    assert "exit_all" not in dos(out) and out[-1]["why"] == G.GAP_NO_QUOTE and out[-1]["flag"] == G.GAP_NO_QUOTE


# ═════════════════════════════════════════════ breakeven: after 3 CLOSED bars, never the live bar
def test_breakeven_after_three_closed_bars():
    full = bars_rising()
    two = upto(full, et(2026, 12, 22, 10, 0))                           # 09:50 and 09:55 bars close above the fill
    assert "move_stop" not in dos(gg.step(pos(), B(two), None, et(2026, 12, 22, 10, 0, 30)))
    three = upto(full, et(2026, 12, 22, 10, 5))
    a = gg.step(pos(), B(three), None, et(2026, 12, 22, 10, 5, 30))
    mv = [x for x in a if x["do"] == "move_stop"]
    assert len(mv) == 1 and mv[0]["px"] == Decimal("10.00") and mv[0]["qty"] == 100


def test_NEGATIVE_breakeven_never_on_the_live_bar():
    three = upto(bars_rising(), et(2026, 12, 22, 10, 5))
    with pytest.raises(X.FutureBar):
        gg.step(pos(), B(three), None, et(2026, 12, 22, 10, 5, 10))      # the 10:00 bar is not settled yet
    with pytest.raises(X.FutureBar):
        gg.step(pos(), B(upto(bars_rising(), et(2026, 12, 22, 10, 0)), through=et(2026, 12, 22, 10, 9)), None,
                et(2026, 12, 22, 10, 5, 30))


def test_breakeven_stop_rounds_down_and_never_under_s():
    three = upto(bars_rising(), et(2026, 12, 22, 10, 5))
    a = gg.step(pos(fill_px=Decimal("10.004")), B(three), None, et(2026, 12, 22, 10, 5, 30))
    assert [x["px"] for x in a if x["do"] == "move_stop"] == [Decimal("10.00")]


def test_NEGATIVE_breakeven_needs_a_close_above_the_fill():
    three = upto(bars_rising(), et(2026, 12, 22, 10, 5))
    a = gg.step(pos(fill_px=Decimal("10.20")), B(three), None, et(2026, 12, 22, 10, 5, 30))
    assert "move_stop" not in dos(a)


# ═════════════════════════════════════════════ trail on a CLOSE under the 9 EMA (21 on Kiss & Fly)
def _be_done(**kw):
    kw.setdefault("stop", {"px": Decimal("10.00"), "qty": 100, "active": True})
    return pos(**kw)


def test_trail_exit_on_close_under_9ema():
    bars = bars_rising(kiss_close="10.03", last=False)
    a = gg.step(_be_done(), B(bars), None, et(2026, 12, 22, 10, 15, 30))
    assert dos(a) == ["exit_all"] and a[0]["why"] == gg.WHY_TRAIL


def test_NEGATIVE_trail_never_on_an_intrabar_low():
    bars = upto(bars_rising(), et(2026, 12, 22, 10, 10))                # the 10:05 bar: low 9.50, close 10.12
    assert bars[-1][3] == Decimal("9.50")
    assert "exit_all" not in dos(gg.step(_be_done(), B(bars), None, et(2026, 12, 22, 10, 10, 30)))


def test_kiss_fly_trails_the_21():
    bars = bars_rising(kiss_close="10.03", last=False)                  # under the 9, over the 21
    assert "exit_all" not in dos(gg.step(_be_done(setup="kiss_fly"), B(bars), None, et(2026, 12, 22, 10, 15, 30)))
    bars2 = bars_rising(kiss_close="10.03", last=True)                  # then a 9.95 close: under the 21 too
    a = gg.step(_be_done(setup="kiss_fly"), B(bars2), None, et(2026, 12, 22, 10, 20, 30))
    assert dos(a) == ["exit_all"] and a[0]["why"] == gg.WHY_TRAIL


def test_NEGATIVE_no_trail_before_breakeven():
    bars = bars_rising(kiss_close="10.03", last=True)
    a = gg.step(pos(fill_px=Decimal("10.20")), B(bars), None, et(2026, 12, 22, 10, 20, 30))
    assert "exit_all" not in dos(a)


# ═════════════════════════════════════════════ partial: none without an add; after the add, into strength
def _strength_bars():
    return upto(bars_rising(), et(2026, 12, 22, 10, 10))                # 10:05 bar closes 10.12 > every high to 10.11


def test_no_partial_without_an_add():
    a = gg.step(_be_done(), B(_strength_bars()), None, et(2026, 12, 22, 10, 10, 30))
    assert "sell_partial" not in dos(a)


def test_partial_after_the_add_filled_into_strength():
    p = _be_done(add={"status": "filled", "fill_qty": 50}, qty=150)
    p["stop"]["qty"] = 150
    a = gg.step(p, B(_strength_bars()), None, et(2026, 12, 22, 10, 10, 30))
    sp = [x for x in a if x["do"] == "sell_partial"]
    assert len(sp) == 1 and sp[0]["qty"] == 75 and sp[0]["k"] == gg.PARTIAL_K


def test_NEGATIVE_partial_once_and_zero_share_skipped():
    p = _be_done(add={"status": "filled", "fill_qty": 1}, partials={1: {"status": "filled"}})
    assert "sell_partial" not in dos(gg.step(p, B(_strength_bars()), None, et(2026, 12, 22, 10, 10, 30)))
    p1 = _be_done(add={"status": "filled", "fill_qty": 1}, qty=1, entry_qty=1,
                  stop={"px": Decimal("10.00"), "qty": 1, "active": True})
    a = gg.step(p1, B(_strength_bars()), None, et(2026, 12, 22, 10, 10, 30))
    assert "sell_partial" not in dos(a) and gg.WHY_PARTIAL_ZERO in whys(a)


# ═════════════════════════════════════════════ [C21] the add waits for the breakeven stop read back
@pytest.fixture
def add_on(monkeypatch):
    monkeypatch.setattr(P, "POUNCE_GG_ADD_ON", True)


def test_NEGATIVE_add_off_by_default_never_emitted():
    assert P.POUNCE_GG_ADD_ON is False
    p = _be_done(add_leg={"qty": 100, "limit": Decimal("10.15")})
    assert "add" not in dos(gg.step(p, B(_strength_bars()), None, et(2026, 12, 22, 10, 10, 30)))


def test_add_waits_for_breakeven_read_back(add_on):
    p = pos(add_leg={"qty": 100, "limit": Decimal("10.15")})            # stop still at S
    three = upto(bars_rising(), et(2026, 12, 22, 10, 5))
    a = gg.step(p, B(three), None, et(2026, 12, 22, 10, 5, 30))
    assert "add" not in dos(a) and gg.WHY_ADD_WAIT in whys(a) and "move_stop" in dos(a)
    p2 = pos(add_leg={"qty": 100, "limit": Decimal("10.15")},
             stop={"px": Decimal("10.00"), "qty": 60, "active": True})   # read back, but not the full entry qty
    a2 = gg.step(p2, B(three), None, et(2026, 12, 22, 10, 5, 30))
    assert "add" not in dos(a2) and gg.WHY_ADD_WAIT in whys(a2)
    p3 = _be_done(add_leg={"qty": 100, "limit": Decimal("10.15")})
    a3 = gg.step(p3, B(three), None, et(2026, 12, 22, 10, 5, 30))
    ad = [x for x in a3 if x["do"] == "add"]
    assert len(ad) == 1 and ad[0]["qty"] == 100 and ad[0]["px"] == Decimal("10.15")


def test_add_skipped_after_entry_cutoff(add_on):
    p = _be_done(add_leg={"qty": 100, "limit": Decimal("10.15")})
    three = upto(bars_rising(), et(2026, 12, 22, 10, 5))
    a = gg.step(p, B(three), None, et(2026, 12, 22, 15, 30))
    assert "add" not in dos(a) and gg.WHY_ADD_SKIP in whys(a)


def test_NEGATIVE_add_without_reservation_refused(add_on):
    three = upto(bars_rising(), et(2026, 12, 22, 10, 5))
    a = gg.step(_be_done(add_leg=None), B(three), None, et(2026, 12, 22, 10, 5, 30))
    assert "add" not in dos(a) and gg.WHY_ADD_NO_RES in whys(a)


# ═════════════════════════════════════════════ HC-C9: a component switched off never emits its action
@pytest.mark.parametrize("off,case", [
    ("stop", "no_stop"), ("breakeven", "be"), ("trail", "trail"), ("partial", "partial"), ("flatten", "flatten"),
])
def test_every_component_switch_off_never_emitted(monkeypatch, off, case):
    def run():
        if case == "no_stop":
            return gg.step(pos(stop=None), B([]), None, et(2026, 12, 22, 9, 50, 30)), "place_stop"
        if case == "be":
            return gg.step(pos(), B(upto(bars_rising(), et(2026, 12, 22, 10, 5))), None,
                           et(2026, 12, 22, 10, 5, 30)), "move_stop"
        if case == "trail":
            return gg.step(_be_done(), B(bars_rising(kiss_close="10.03", last=False)), None,
                           et(2026, 12, 22, 10, 15, 30)), "exit_all"
        if case == "partial":
            p = _be_done(add={"status": "filled", "fill_qty": 50}, qty=150)
            p["stop"]["qty"] = 150
            return gg.step(p, B(_strength_bars()), None, et(2026, 12, 22, 10, 10, 30)), "sell_partial"
        return gg.step(pos(), B([]), None, et(2026, 12, 22, 15, 55)), "exit_all"

    on, action = run()
    assert action in dos(on)                                             # it fires with every component on
    monkeypatch.setattr(P, "POUNCE_GG_MGMT", tuple(c for c in P.POUNCE_GG_MGMT if c != off))
    out, action = run()
    assert action not in dos(out)


# ═════════════════════════════════════════════ halts, calendar, dispatch
def test_halt_resume_through_stop_first_bid_plus_gap_slippage():
    h = {"halted": False, "resume_t": et(2026, 12, 22, 11, 0)}
    quotes = [q(et(2026, 12, 22, 10, 59), "9.70", "9.72"),               # before the resume: never used
              q(et(2026, 12, 22, 11, 0, 3), "9.60", "9.62", bs=0),       # zero bid size: skipped
              q(et(2026, 12, 22, 11, 0, 4), "9.55", "9.58")]
    a = gg.step(pos(), B([]), None, et(2026, 12, 22, 11, 1), {"halt": h, "quotes": quotes})
    ex = [x for x in a if x["do"] == "exit_all"]
    assert len(ex) == 1 and ex[0]["why"] == G.HALT_RESUME and ex[0]["px"] == Decimal("9.5404")


def test_NEGATIVE_halted_or_unknown_no_fill():
    a = gg.step(pos(), B([]), None, et(2026, 12, 22, 11, 1), {"halt": {"halted": True, "resume_t": None},
                                                             "quotes": [q(et(2026, 12, 22, 11, 0), "9.0", "9.1")]})
    assert "exit_all" not in dos(a) and whys(a) == [X.WHY_HALTED]
    u = gg.step(pos(), B([]), None, et(2026, 12, 22, 11, 1), {"halt": {"halted": None}})
    assert "exit_all" not in dos(u) and X.WHY_HALT_UNKNOWN in whys(u)


def test_calendar_unknown_2028_safe_flatten_1255():
    p = pos(session="2028-01-03", fill_t=et(2028, 1, 3, 9, 47))
    a = gg.step(p, B([]), None, et(2028, 1, 3, 12, 54))
    assert "exit_all" not in dos(a) and whys(a) == [X.WHY_CALENDAR_UNKNOWN]
    b = gg.step(p, B([]), None, et(2028, 1, 3, 12, 55))
    assert dos(b) == ["exit_all"] and b[0]["why"] == gg.WHY_CAL_FLATTEN


def test_NEGATIVE_dispatch_refuses_unknown_profile_and_wrong_side():
    with pytest.raises(ValueError):
        X.step(pos(exit_profile="universal_flatten"), None, None, et(2026, 12, 22, 10, 0))
    with pytest.raises(ValueError):
        X.step(pos(side="short"), None, None, et(2026, 12, 22, 10, 0))
    with pytest.raises(ValueError):
        gg.step(pos(), None, None, datetime(2026, 12, 22, 15, 0))         # naive now refused
    with pytest.raises(ValueError):
        gg.step(pos(), {"1d": {"bars": [], "through_t": None}}, None, et(2026, 12, 22, 10, 0))
    assert X.PROFILES == {"gg", "sf", "luk_long", "luk_short"}
    assert dos(X.step(pos(), None, None, et(2026, 12, 22, 15, 55))) == ["exit_all"]


def test_stop_invariant_first():
    a = gg.step(pos(stop=None), B([]), None, et(2026, 12, 22, 9, 50, 30))
    assert a[0]["do"] == "place_stop" and a[0]["px"] == Decimal("9.80") and a[0]["qty"] == 100
    b = gg.step(pos(qty=60), B([]), None, et(2026, 12, 22, 9, 50, 30))
    assert b[0]["do"] == "move_stop" and b[0]["qty"] == 60 and b[0]["px"] == Decimal("9.80")


def test_NEGATIVE_stop_never_loosened():
    a = gg.step(pos(stop={"px": Decimal("9.95"), "qty": 100, "active": True}), B([]), None,
                et(2026, 12, 22, 9, 50, 30))
    assert a == []


def test_r_ps_is_sizings_one_helper():
    from trading.pounce import sizing
    assert X.r_ps is sizing.r_ps
    assert X.r_ps("long", Decimal("10"), Decimal("9.5")) == Decimal("0.5")
    assert X.r_ps("short", Decimal("9.5"), Decimal("10")) == Decimal("0.5")
