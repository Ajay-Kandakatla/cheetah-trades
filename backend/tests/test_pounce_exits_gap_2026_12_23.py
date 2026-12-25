"""Pounce C5 — the gap / halt / overnight fill model (spec_CDE rev 4 §C5 gap.py; HIS-A7 [C1]).

HIS-A7: the first executable bid / ask plus adverse slippage, never the open print; no quote → held and flagged."""
from __future__ import annotations

import ast
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from trading import broker_sim
from trading.pounce import params as P
from trading.pounce import session as S
from trading.pounce.exits import gap as G
from trading.pounce.exits import luk

ET = ZoneInfo("America/New_York")
GAP_SRC = (Path(__file__).resolve().parents[1] / "trading" / "pounce" / "exits" / "gap.py").read_text()


def et(y, m, d, h, mi, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=ET)


def q(t, bid, ask, bs=100, as_=100, basis="massive_v3_quotes"):
    return {"bid": Decimal(bid), "ask": Decimal(ask), "bid_size": bs, "ask_size": as_, "quote_t": t,
            "source": "test", "basis": basis}


class Poison:
    def _boom(self, *a, **k):
        raise AssertionError("the open print was read")

    __eq__ = __ne__ = __lt__ = __le__ = __gt__ = __ge__ = _boom
    __float__ = __int__ = __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = _boom
    __bool__ = _boom
    __hash__ = None


def luk_pos(**kw):
    p = {"exit_profile": "luk_long", "strategy": "LUK_LONG", "side": "long", "symbol": "GAPX", "session": "2026-12-18",
         "qty": 100, "entry_qty": 100, "fill_px": Decimal("10.00"), "fill_t": et(2026, 12, 18, 10, 0),
         "trigger": Decimal("9.98"), "stop_px": Decimal("9.50"),
         "stop": {"px": Decimal("9.50"), "qty": 100, "active": True},
         "partials": {1: {"status": "working"}, 2: {"status": "working"}}, "mgmt": {}}
    p.update(kw)
    return p


def dos(a):
    return [x["do"] for x in a]


# ═════════════════════════════════════════════ slippage numbers (HC-C28)
def test_slippage_parity_with_house_sim():
    assert P.POUNCE_GAP_SLIPPAGE_PCT == broker_sim.SIM_SLIPPAGE_PCT == 0.1
    assert P.POUNCE_INTRADAY_SLIPPAGE_PCT == broker_sim.SIM_SLIPPAGE_PCT


def test_adverse_rounds_against_the_trade():
    assert G.adverse(Decimal("9.00"), "long", 0.1) == Decimal("8.9910")
    assert G.adverse(Decimal("9.0001"), "long", 0.1) == Decimal("8.9910")    # 8.99109999 → down
    assert G.adverse(Decimal("9.0001"), "short", 0.1) == Decimal("9.0092")   # 9.0091001 → up


# ═════════════════════════════════════════════ Friday close → Monday first executable bid
def test_gap_first_executable_bid_plus_slippage():
    mon_open = S.next_rth_open(datetime(2026, 12, 18).date())
    assert mon_open == et(2026, 12, 21, 9, 30)
    quotes = [q(et(2026, 12, 21, 9, 30, 0, ), "9.00", "9.03"), q(et(2026, 12, 21, 9, 30, 1), "8.90", "8.95")]
    r = G.stop_fill("long", Decimal("9.50"), quotes, "gap_open", not_before=mon_open, fill_px=Decimal("10.00"),
                    r_ps=Decimal("0.50"))
    assert r["why"] == G.GAP_OPEN and r["px"] == Decimal("8.9910") and r["quote_t"] == et(2026, 12, 21, 9, 30)
    assert r["gap_r"] < Decimal("-1") and r["gap_r"] == Decimal("-2.0180")
    # through the engine, with the Monday open print poisoned and a distinct open value nobody may fill at
    open_print = Decimal("8.80")
    bars = {"1m": {"bars": [(et(2026, 12, 21, 9, 30), Poison(), Decimal("9.1"), Decimal("8.7"), Decimal("8.9"), 1),
                            (et(2026, 12, 21, 9, 31), open_print, Decimal("9.1"), Decimal("8.7"), Decimal("8.9"), 1)],
                   "through_t": et(2026, 12, 21, 9, 32)}}
    a = luk.step(luk_pos(), bars, None, et(2026, 12, 21, 9, 32, 30), {"quotes": quotes})
    fills = [x for x in a if x["do"] == "exit_all"]
    assert len(fills) == 1 and fills[0]["why"] == G.GAP_OPEN and fills[0]["px"] == Decimal("8.9910")
    open_print_fills = sum(1 for f in fills if f["px"] == open_print)
    assert open_print_fills == 0
    assert fills[0]["gap_r"] < Decimal("-1")


def test_open_print_never_a_fill():
    for fn in ("stop_fill", "market_fill", "limit_fill", "halt_fill", "walk_resting", "first_executable"):
        node = next(n for n in ast.parse(GAP_SRC).body if isinstance(n, ast.FunctionDef) and n.name == fn)
        names = [a.arg for a in node.args.args + node.args.kwonlyargs]
        assert not any(n in ("bar", "bars", "open", "open_px", "o") for n in names), (fn, names)
    assert "open_print" not in GAP_SRC.replace("never the open print", "").replace("the open print", "")


def test_crossed_zero_size_quote_skipped():
    t0 = et(2026, 12, 21, 9, 30)
    quotes = [q(t0, "9.10", "9.00"),                                         # crossed
              q(et(2026, 12, 21, 9, 30, 1), "9.05", "9.07", bs=0),           # zero bid size (a sell needs the bid)
              q(et(2026, 12, 21, 9, 30, 2), "0", "9.07"),                    # zero bid
              dict(q(et(2026, 12, 21, 9, 30, 3), "9.04", "9.06"), quote_t=None),   # no timestamp
              q(et(2026, 12, 21, 9, 30, 4), "9.02", "9.04")]
    r = G.stop_fill("long", Decimal("9.50"), quotes, "gap_open", not_before=t0)
    assert r["quote_t"] == et(2026, 12, 21, 9, 30, 4) and r["px"] == Decimal("9.0109")
    short = [q(t0, "9.00", "9.10", as_=0), q(et(2026, 12, 21, 9, 30, 1), "9.60", "9.62")]
    rs = G.stop_fill("short", Decimal("9.50"), short, "gap_open", not_before=t0)
    assert rs["quote_t"] == et(2026, 12, 21, 9, 30, 1)                       # a cover needs ask size


def test_no_quote_held_flagged_gap_no_quote():
    t0 = et(2026, 12, 21, 9, 30)
    r = G.stop_fill("long", Decimal("9.50"), [], "gap_open", not_before=t0)
    assert r["px"] is None and r["why"] == G.GAP_NO_QUOTE
    a = luk.step(luk_pos(), None, None, et(2026, 12, 21, 9, 31), {"quotes": []})
    assert "exit_all" not in dos(a) and a[-1]["why"] == G.GAP_NO_QUOTE and a[-1]["flag"] == G.GAP_NO_QUOTE
    later = luk.step(luk_pos(), None, None, et(2026, 12, 21, 9, 40), {"quotes": [q(et(2026, 12, 21, 9, 39), "9.2",
                                                                                   "9.22")]})
    ex = [x for x in later if x["do"] == "exit_all"]
    assert ex and ex[0]["px"] == Decimal("9.1908")                           # filled on the first later quote


def test_NEGATIVE_gap_open_needs_the_open_time():
    with pytest.raises(ValueError):
        G.stop_fill("long", Decimal("9.5"), [], "gap_open")
    with pytest.raises(ValueError):
        G.stop_fill("long", Decimal("9.5"), [], "open_print")


def test_holiday_weekend_2026_07_02_to_07_06():
    assert S.next_rth_open(datetime(2026, 7, 2).date()) == et(2026, 7, 6, 9, 30)
    p = luk_pos(session="2026-07-02", fill_t=et(2026, 7, 2, 10, 0))
    assert dos(luk.step(p, None, None, et(2026, 7, 3, 10, 0), {})) == ["hold"]      # July 3: not a market day
    quotes = [q(et(2026, 7, 6, 9, 30, 1), "9.30", "9.32")]
    a = luk.step(p, None, None, et(2026, 7, 6, 9, 31), {"quotes": quotes})
    ex = [x for x in a if x["do"] == "exit_all"]
    assert ex and ex[0]["px"] == Decimal("9.2907") and ex[0]["why"] == G.GAP_OPEN


def test_short_gap_up_first_ask_plus_slippage():
    t0 = et(2026, 12, 21, 9, 30)
    r = G.stop_fill("short", Decimal("20.50"), [q(t0, "21.00", "21.10")], "gap_open", not_before=t0,
                    fill_px=Decimal("20.00"), r_ps=Decimal("0.50"))
    assert r["px"] == Decimal("21.1211") and r["px"] > Decimal("20.50") and r["gap_r"] < Decimal("-1")
    sp = {"exit_profile": "luk_short", "strategy": "LUK_SHORT", "side": "short", "symbol": "S", "session": "2026-12-18",
          "qty": 10, "entry_qty": 10, "fill_px": Decimal("20.00"), "fill_t": et(2026, 12, 18, 10, 0),
          "trigger": Decimal("20.05"), "stop_px": Decimal("20.50"),
          "stop": {"px": Decimal("20.50"), "qty": 10, "active": True}, "partials": {}, "mgmt": {}}
    a = luk.step(sp, None, None, et(2026, 12, 21, 9, 31), {"quotes": [q(et(2026, 12, 21, 9, 30, 1), "21.0", "21.1")]})
    ex = [x for x in a if x["do"] == "exit_all"]
    assert ex and ex[0]["side"] == "buy_to_cover" and ex[0]["px"] == Decimal("21.1211")


def test_NEGATIVE_open_not_through_no_fill():
    t0 = et(2026, 12, 21, 9, 30)
    r = G.stop_fill("long", Decimal("9.50"), [q(t0, "9.80", "9.82"), q(et(2026, 12, 21, 9, 31), "9.0", "9.1")],
                    "gap_open", not_before=t0)
    assert r["px"] is None and r["why"] == G.OPEN_NOT_THROUGH                # only the FIRST executable quote is the gap


def test_halt_no_resume_no_fill_then_resume_first_quote_plus_slippage():
    quotes = [q(et(2026, 12, 21, 11, 0, 1), "9.00", "9.02")]
    assert G.halt_fill("long", Decimal("9.5"), quotes, {"halted": True, "resume_t": None})["why"] == G.HALTED
    assert G.halt_fill("long", Decimal("9.5"), quotes, {"halted": None})["why"] == G.HALT_UNKNOWN
    assert G.halt_fill("long", Decimal("9.5"), quotes, None)["why"] == G.HALT_UNKNOWN
    for st in ({"halted": True, "resume_t": None}, {"halted": None}):
        assert G.halt_fill("long", Decimal("9.5"), quotes, st)["px"] is None
    r = G.halt_fill("long", Decimal("9.5"), quotes, {"halted": False, "resume_t": et(2026, 12, 21, 11, 0)})
    assert r["why"] == G.HALT_RESUME and r["px"] == Decimal("8.9910")
    r2 = G.halt_fill("long", Decimal("9.5"), [q(et(2026, 12, 21, 11, 0, 1), "9.7", "9.72")],
                     {"halted": False, "resume_t": et(2026, 12, 21, 11, 0)})
    assert r2["px"] is None and r2["why"] == G.RESUME_NOT_THROUGH
    a = luk.step(luk_pos(session="2026-12-21", mgmt={}), None, None, et(2026, 12, 21, 11, 1),
                 {"halt": {"halted": True, "resume_t": None}, "quotes": quotes})
    assert "exit_all" not in dos(a)


def test_after_hours_breach_recorded_not_filled():
    pre = [q(et(2026, 12, 21, 8, 0), "9.10", "9.15")]
    a = luk.step(luk_pos(), None, None, et(2026, 12, 21, 8, 1), {"quotes": pre})
    assert "exit_all" not in dos(a) and a[-1]["flag"] == G.AH_BREACH
    assert a[-1]["breaches"][0]["quote_t"] == et(2026, 12, 21, 8, 0)
    r = G.stop_fill("long", Decimal("9.50"), pre + [q(et(2026, 12, 21, 9, 30, 1), "9.70", "9.72")], "gap_open",
                    not_before=et(2026, 12, 21, 9, 30))
    assert r["px"] is None and r["why"] == G.OPEN_NOT_THROUGH and len(r["ah_breaches"]) == 1
    ah = G.stop_fill("long", Decimal("9.50"), [q(et(2026, 12, 21, 16, 30), "9.0", "9.1")], "intraday",
                     rth_window=(et(2026, 12, 21, 9, 30), et(2026, 12, 21, 16, 0)))
    assert ah["px"] is None and ah["why"] == G.NOT_TOUCHED and ah["ah_breaches"][0]["why"] == G.AH_BREACH
    eve = luk.step(luk_pos(session="2026-12-21", mgmt={}), None, None, et(2026, 12, 21, 16, 31),
                   {"quotes": [q(et(2026, 12, 21, 16, 30), "9.0", "9.1")]})
    assert "exit_all" not in dos(eve) and eve[-1]["flag"] == G.AH_BREACH


def test_partial_limit_gap_first_bid_not_open():
    t0 = et(2026, 12, 21, 9, 30)
    quotes = [q(t0, "11.60", "11.50"), q(et(2026, 12, 21, 9, 30, 1), "11.55", "11.57")]
    r = G.limit_fill("long", Decimal("11.00"), quotes, not_before=t0)
    assert r["why"] == G.LIMIT_FILL and r["px"] == Decimal("11.55") and r["px"] >= Decimal("11.00")
    assert r["px"] != Decimal("11.00") and r["gap_r"] is None               # no favourable slippage, the bid itself
    c = G.limit_fill("short", Decimal("18.50"), [q(t0, "18.00", "18.02")], not_before=t0)
    assert c["px"] == Decimal("18.02") and c["px"] <= Decimal("18.50")


def test_NEGATIVE_limit_not_reached_no_fill():
    r = G.limit_fill("long", Decimal("11.00"), [q(et(2026, 12, 21, 9, 30), "10.99", "11.01")])
    assert r["px"] is None and r["why"] == G.LIMIT_NOT_REACHED


def test_bar_synth_basis_every_gap_is_gap_no_quote():
    t0 = et(2026, 12, 21, 9, 30)
    synth = [q(t0, "9.00", "9.00", bs=None, as_=None, basis="bar_synth"),
             q(et(2026, 12, 21, 9, 31), "9.00", "9.00", bs=100, as_=100, basis="bar_synth")]
    assert G.stop_fill("long", Decimal("9.5"), synth, "gap_open", not_before=t0)["why"] == G.GAP_NO_QUOTE
    assert G.market_fill("long", synth, not_before=t0, why="x")["why"] == G.GAP_NO_QUOTE
    assert G.halt_fill("long", Decimal("9.5"), synth, {"halted": False, "resume_t": t0})["why"] == G.GAP_NO_QUOTE
    assert G.limit_fill("long", Decimal("8.0"), synth)["px"] is None
    assert G.stop_fill("long", Decimal("9.5"), synth, "intraday")["px"] is None
    a = luk.step(luk_pos(), None, None, et(2026, 12, 21, 9, 32), {"quotes": synth})
    assert "exit_all" not in dos(a) and a[-1]["why"] == G.GAP_NO_QUOTE


def test_intraday_touch_and_no_touch():
    quotes = [q(et(2026, 12, 21, 10, 0), "9.60", "9.62"), q(et(2026, 12, 21, 10, 1), "9.49", "9.51")]
    r = G.stop_fill("long", Decimal("9.50"), quotes, "intraday")
    assert r["why"] == G.INTRADAY and r["px"] == Decimal("9.4805")
    n = G.stop_fill("long", Decimal("9.50"), quotes[:1], "intraday")
    assert n["px"] is None and n["why"] == G.NOT_TOUCHED


def test_market_fill_ignores_stop_and_needs_a_quote():
    t0 = et(2026, 12, 21, 9, 30)
    r = G.market_fill("long", [q(t0, "12.00", "12.02")], not_before=t0, why="carried_overnight")
    assert r["px"] == Decimal("11.9880") and r["why"] == "carried_overnight"
    assert G.market_fill("long", [q(et(2026, 12, 21, 9, 29), "12", "12.02")], not_before=t0, why="x")["px"] is None
