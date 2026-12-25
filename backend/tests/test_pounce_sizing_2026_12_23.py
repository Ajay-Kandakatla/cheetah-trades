"""Pounce C3 — total-risk sizing + costs (spec_CDE rev 4 §C3; HIS-A4 "size using the worst permitted fill, rounded stop
and transaction-cost allowance. $10 is the total planned trade risk, including adds"). Negatives first; every number
in a fixture is a price or a qty, never a new threshold."""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from scalping import costs as SC
from scalping import nbbo as NB
from trading.broker import MIN_STOP_GAP_USD, round_price
from trading.pounce import costs as C
from trading.pounce import params as P
from trading.pounce import sizing as Z

NOW = datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc)
VS = {"positions": [], "working_orders": [], "buying_power": D("50000")}
BORROW = {"fee_rate_annual": D("0.25"), "days_per_year": 365, "available": 10_000_000, "available_floor": True}


def q(bid, ask, bs=100, as_=100):
    return {"bid": D(str(bid)), "ask": D(str(ask)), "bid_size": bs, "ask_size": as_, "quote_t": NOW,
            "source": "test", "basis": "live_nbbo"}


def gg(max_entry="10.10", stop="9.50", trigger="9.80"):
    return {"strategy": "GG_LONG", "side": "long", "trigger": D(trigger), "stop": D(stop), "max_entry": D(max_entry),
            "session": "2026-12-22"}


def luk_short(min_entry="20.003", stop="20.504", trigger="20.10"):
    return {"strategy": "LUK_SHORT", "side": "short", "trigger": D(trigger), "stop": D(stop),
            "min_entry": D(min_entry), "session": "2026-12-22"}


def sf():
    return {"strategy": "SF_LONG", "side": "long", "trigger": None, "stop": None, "session": "2026-12-22"}


@pytest.fixture
def zero_cost(monkeypatch):
    def fake(L, quote, side, plan_sessions=0, borrow=None, *, session_d=None):
        return {"ok": True, "cost_ps": D(0), "parts": {"injected": True}, "why": None}
    monkeypatch.setattr(C, "cost_ps", fake)


# ═════════════════════════════════════════════ negatives first
def test_NEGATIVE_unknown_strategy_and_side_mismatch_refused():
    r = Z.size(dict(gg(), strategy="GG_SHORT"), q(9.99, 10), VS, {})
    assert not r["ok"] and r["refusal"]["kind"] == "unknown_strategy"
    r = Z.size(dict(gg(), side="short"), q(9.99, 10), VS, {})
    assert not r["ok"] and r["refusal"]["kind"] == "side_mismatch"
    r = Z.size(dict(luk_short(), side="long"), q(9.99, 10), VS, {}, borrow=BORROW)
    assert r["refusal"]["kind"] == "side_mismatch"


def test_NEGATIVE_missing_limit_or_stop_refused():
    assert Z.size(dict(gg(), max_entry=None), q(9.99, 10), VS, {})["refusal"]["kind"] == "no_max_entry"
    assert Z.size(dict(luk_short(), min_entry=None), q(9.99, 10), VS, {}, borrow=BORROW)["refusal"]["kind"] == \
        "no_min_entry"
    assert Z.size(dict(gg(), stop=None), q(9.99, 10), VS, {})["refusal"]["kind"] == "no_stop"
    assert Z.size(dict(gg(), trigger=None), q(9.99, 10), VS, {})["refusal"]["kind"] == "no_trigger"
    r = Z.size(sf(), {"bid": None, "ask": None}, VS, {})
    assert r["refusal"]["kind"] == "quote_missing" and r["refusal"]["transient"] is True


def test_NEGATIVE_stop_on_the_wrong_side_or_too_close_refused():
    r = Z.size(gg(max_entry="10.00", stop="10.00"), q(9.99, 10), VS, {})
    assert r["refusal"]["kind"] == "stop_too_close"
    r = Z.size(gg(max_entry="10.00", stop="10.50"), q(9.99, 10), VS, {})
    assert r["refusal"]["kind"] == "stop_too_close" and r["dist"] < 0
    r = Z.size(luk_short(min_entry="20.00", stop="19.50"), q(19.99, 20), VS, {}, borrow=BORROW)
    assert r["refusal"]["kind"] == "stop_too_close"


def test_cost_unknown_refused():
    for quote in ({"bid": None, "ask": D("10")}, q(10.01, 10.00), q(0, 10), None):
        r = Z.size(gg(), quote, VS, {})
        assert not r["ok"] and r["refusal"]["kind"] == "cost_unknown" and r["refusal"]["transient"] is True
        assert r["legs"] == [] and r["planned_total"] is None


def test_NEGATIVE_short_cost_needs_the_borrow_read_first():
    r = Z.size(luk_short(), q(20.00, 20.01), VS, {}, borrow=None)
    assert r["refusal"]["kind"] == "cost_unknown" and "borrow read first" in r["refusal"]["why"]
    for b in (dict(BORROW, fee_rate_annual=None), dict(BORROW, days_per_year=None)):
        assert Z.size(luk_short(), q(20.00, 20.01), VS, {}, borrow=b)["refusal"]["kind"] == "cost_unknown"
    r = Z.size(dict(luk_short(), session=None), q(20.00, 20.01), VS, {}, borrow=BORROW)
    assert r["refusal"]["kind"] == "cost_unknown" and "session" in r["refusal"]["why"]
    r = Z.size(dict(luk_short(), session="2028-01-03"), q(20.00, 20.01), VS, {}, borrow=BORROW)
    assert r["refusal"]["kind"] == "cost_unknown" and "calendar_unknown" in r["refusal"]["why"]


def test_zero_shares_all_caps_shown():
    r = Z.size(gg(), q(9.99, 10), dict(VS, positions=[{"qty": 5000, "avg_entry": D("10")}]), {})
    assert r["refusal"]["kind"] == "zero_shares" and r["refusal"]["transient"] is True
    assert r["q_risk"] > 0 and r["q_alloc"] == 0 and r["q_bp"] > 0
    assert "q_risk %d, q_alloc 0, q_bp %d" % (r["q_risk"], r["q_bp"]) in r["refusal"]["why"]
    r = Z.size(gg(), q(9.99, 10), dict(VS, buying_power=D("5")), {})
    assert r["refusal"]["kind"] == "zero_shares" and r["q_bp"] == 0 and r["q_alloc"] > 0
    r = Z.size(gg(max_entry="30", stop="18"), q(29.99, 30), VS, {})
    assert r["refusal"]["kind"] == "zero_shares" and r["q_risk"] == 0 and r["risk_ps"] > P.POUNCE_RISK_USD


def test_NEGATIVE_unreadable_allocation_or_buying_power_refused():
    assert Z.size(gg(), q(9.99, 10), {"buying_power": D("1")}, {})["refusal"]["kind"] == "allocation_unknown"
    bad = dict(VS, positions=[{"qty": 5}])
    assert Z.size(gg(), q(9.99, 10), bad, {})["refusal"]["kind"] == "allocation_unknown"
    r = Z.size(gg(), q(9.99, 10), dict(VS, buying_power=None), {})
    assert r["refusal"]["kind"] == "buying_power_unknown" and r["refusal"]["transient"] is True


def test_NEGATIVE_shadow_buying_power_is_not_evaluated_never_a_pass():
    r = Z.size(gg(), q(9.99, 10), dict(VS, buying_power=None), {"shadow": True})
    assert r["ok"] and r["q_bp"] is None and r["bp_label"] == Z.BP_NOT_EVALUATED_SHADOW == "not_evaluated_shadow"
    r2 = Z.size(gg(), q(9.99, 10), VS, {})
    assert r2["bp_label"] == "evaluated"


def test_NEGATIVE_invariant_breach_raises(monkeypatch):
    monkeypatch.setattr(Z, "_floor_int", lambda x: int(x) + 1)
    with pytest.raises(Z.SizingInvariantError):
        Z.size(gg(), q(9.99, 10), VS, {})


# ═════════════════════════════════════════════ worst price, grid, stop outward
def test_long_worst_price():
    r = Z.size(gg(max_entry="10.107", stop="9.503"), q(9.99, 10), VS, {})
    assert r["ok"] and r["L"] == D("10.1") and r["S"] == D("9.5") and r["dist"] == D("0.6")
    assert r["legs"][0]["side"] == "buy" and r["legs"][0]["limit"] == r["L"] == r["legs"][0]["worst_px"]
    assert r["stop_leg"]["side"] == "sell" and r["stop_leg"]["stop"] == r["S"] and r["stop_leg"]["qty"] == \
        r["legs"][0]["qty"]


def test_short_worst_price_stop_up():
    r = Z.size(luk_short(), q(20.00, 20.01), VS, {}, borrow=BORROW)
    assert r["ok"], r["refusal"]
    assert r["L"] == D("20.01") and r["S"] == D("20.51") and r["dist"] == D("0.50")
    assert r["S"] > r["L"] and r["legs"][0]["side"] == "sell_short" and r["stop_leg"]["side"] == "buy_to_cover"
    assert r["risk_ps"] == r["S"] - r["L"] + r["cost_ps"] and r["R"] == r["S"] - D("20.10")


def test_subdollar_grid_outward():
    r = Z.size(gg(max_entry="0.98765", stop="0.91234", trigger="0.95"), q(0.9500, 0.9510), VS, {})
    assert r["ok"] and r["L"] == D("0.9876") and r["S"] == D("0.9123")
    r = Z.size(luk_short(min_entry="0.51234", stop="0.55551", trigger="0.52"), q(0.5120, 0.5130), VS, {},
               borrow=BORROW)
    assert r["ok"] and r["L"] == D("0.5124") and r["S"] == D("0.5556")


def test_grid_is_the_house_round_price():
    for px in ("0.98765", "0.99995", "1.005", "12.3456", "250.019"):
        for how in ("up", "down"):
            assert Z.grid(D(px), how) == D(repr(round_price(D(px), how)))
    assert C._d(MIN_STOP_GAP_USD) == D("0.01")


def test_exact_ten_over_ten_cents_is_100(zero_cost):
    r = Z.size(gg(max_entry="10.10", stop="10.00"), q(10.09, 10.10), VS, {})
    assert r["ok"] and r["cost_ps"] == 0 and r["risk_ps"] == D("0.10")
    assert r["legs"][0]["qty"] == 100 and r["planned_total"] == D("10.00")


def test_per_share_risk_includes_cost():
    r = Z.size(gg(), q(9.99, 10), VS, {})
    assert r["ok"] and r["cost_ps"] > 0
    assert r["risk_ps"] == r["dist"] + r["cost_ps"] == Z.risk_ps("long", r["L"], r["S"], r["cost_ps"])
    assert r["legs"][0]["qty"] == int(P.POUNCE_RISK_USD / r["risk_ps"])
    assert r["legs"][0]["planned_risk_usd"] == r["legs"][0]["qty"] * r["risk_ps"] <= P.POUNCE_RISK_USD


def test_sf_stop_recomputed_from_L():
    r = Z.size(sf(), q(4.99, 5.00), VS, {})
    assert r["ok"] and r["L"] == D("5.0") and r["S"] == D("4.6")
    assert r["dist"] == r["L"] * D(str(P.POUNCE_SF_STOP_PCT)) / 100 and r["R"] == r["L"] - r["S"]
    r = Z.size(sf(), q(3.33, 3.337), VS, {})
    assert r["S"] == Z.grid(r["L"] * (1 - D(str(P.POUNCE_SF_STOP_PCT)) / 100), "down") and r["S"] <= r["L"] * D("0.92")


def test_NEGATIVE_wide_spread_still_sized_the_gate_reads_R_and_dist():
    tight = Z.size(gg(), q(9.99, 10.00), VS, {})
    wide = Z.size(gg(), q(9.50, 10.00), VS, {})
    assert tight["ok"] and wide["ok"]
    assert wide["cost_ps"] > tight["cost_ps"] and wide["legs"][0]["qty"] < tight["legs"][0]["qty"]
    assert wide["R"] == D("9.80") - wide["S"] and wide["dist"] == wide["L"] - wide["S"]
    assert (D("10.00") - D("9.50")) > D(str(P.POUNCE_MAX_SPREAD_FRAC_OF_R)) * wide["R"]


# ═════════════════════════════════════════════ caps
def test_allocation_cap_binds():
    r = Z.size(gg(max_entry="10.00", stop="9.99"), q(9.99, 10), dict(VS, positions=[{"qty": 4900, "avg_entry": D(10)}]),
               {})
    assert r["ok"] and r["q_alloc"] == 100 and r["q_risk"] > 100 and r["legs"][0]["qty"] == 100


def test_buying_power_cap_short_uses_the_margin_multiplier():
    assert P.POUNCE_SHORT_MARGIN_MULT == D("1.5")
    r = Z.size(luk_short(min_entry="10.00", stop="10.01", trigger="10.00"), q(10.00, 10.01),
               dict(VS, buying_power=D("1500")), {}, borrow=BORROW)
    assert r["ok"] and r["q_bp"] == 100 and r["legs"][0]["qty"] == 100
    r = Z.size(gg(max_entry="10.00", stop="9.99"), q(9.99, 10), dict(VS, buying_power=D("1500")), {})
    assert r["q_bp"] == 150 and r["legs"][0]["qty"] == 150


def test_committed_notional_counts_working_orders_at_limit_times_remaining():
    vs = {"positions": [{"qty": 10, "avg_entry": D("5")}, {"qty": -10, "avg_entry": D("5")}],
          "working_orders": [{"kind": "entry", "qty": 100, "filled_qty": 40, "limit": D("2")},
                             {"kind": "stop", "qty": 100, "filled_qty": 0, "limit": D("99")},
                             {"qty": 10, "filled_qty": 0, "limit": D("1")}],
          "buying_power": D("1")}
    assert Z.committed_notional(vs) == D("50") + D("50") + D("120") + D("10")
    assert Z.committed_notional({"positions": [], "working_orders": [{"qty": 1, "limit": None}]}) is None
    assert Z.committed_notional({"positions": []}) is None and Z.committed_notional(None) is None


# ═════════════════════════════════════════════ total risk incl. the add (HIS-A4)
def test_total_risk_with_add_le_10(monkeypatch):
    monkeypatch.setattr(P, "POUNCE_GG_ADD_ON", True)
    r = Z.size(gg(), q(9.99, 10), VS, {})
    assert r["ok"] and [lg["kind"] for lg in r["legs"]] == ["entry", "add"]
    e, a = r["legs"]
    assert e["qty"] == (r["q_risk"] * P.POUNCE_GG_ENTRY_FRAC.numerator) // P.POUNCE_GG_ENTRY_FRAC.denominator
    assert e["qty"] + a["qty"] == r["q_risk"] and a["reservation_usd"] == a["qty"] * r["risk_ps"]
    assert r["planned_total"] == (e["qty"] + a["qty"]) * r["risk_ps"] <= P.POUNCE_RISK_USD


def test_NEGATIVE_add_is_gg_only(monkeypatch):
    monkeypatch.setattr(P, "POUNCE_GG_ADD_ON", True)
    r = Z.size(dict(gg(), strategy="LUK_LONG"), q(9.99, 10), VS, {})
    assert r["ok"] and [lg["kind"] for lg in r["legs"]] == ["entry"]
    monkeypatch.setattr(P, "POUNCE_GG_ADD_ON", False)
    assert [lg["kind"] for lg in Z.size(gg(), q(9.99, 10), VS, {})["legs"]] == ["entry"]


def test_cap_cuts_the_add_first(monkeypatch):
    monkeypatch.setattr(P, "POUNCE_GG_ADD_ON", True)
    full = Z.size(gg(max_entry="10.00", stop="9.95"), q(9.99, 10), VS, {})
    e_full = full["legs"][0]["qty"]
    r = Z.size(gg(max_entry="10.00", stop="9.95"), q(9.99, 10), dict(VS, buying_power=D(10) * (e_full + 3)), {})
    assert r["legs"][0]["qty"] == e_full and r["legs"][1]["qty"] == 3
    r = Z.size(gg(max_entry="10.00", stop="9.95"), q(9.99, 10), dict(VS, buying_power=D(10) * (e_full - 2)), {})
    assert [lg["kind"] for lg in r["legs"]] == ["entry"] and r["legs"][0]["qty"] == e_full - 2


def _add(ask, S2="10.00", reservation="5.00", q_add=10, confirmed=True, cutoff=NOW + timedelta(hours=1)):
    return Z.add_check(confirmed=confirmed, quote=q(D(ask) - D("0.01"), ask), S2=D(S2), reservation_usd=D(reservation),
                       q_add=q_add, now=NOW, cutoff_t=cutoff)


def test_add_refused_over_reservation():
    ok = _add("10.40")
    assert ok["ok"] and ok["L2"] >= D("10.40") and ok["add_risk_usd"] <= D("5.00")
    assert ok["L2"] == Z.grid(D("10.00") + D("0.5") - ok["cost2_ps"], "down") or ok["add_risk_usd"] <= D("5.00")
    bad = _add("10.50")
    assert not bad["ok"] and bad["refusal"]["kind"] == "add_over_reservation" and bad["refusal"]["transient"] is False
    assert bad["L2"] < D("10.50") and bad["add_risk_usd"] <= D("5.00")


def test_NEGATIVE_add_waits_for_the_breakeven_stop_then_skips():
    r = _add("10.10", confirmed=False)
    assert r["refusal"]["kind"] == "add_waiting_be" and r["refusal"]["transient"] is True
    r = _add("10.10", confirmed=False, cutoff=NOW)
    assert r["refusal"]["kind"] == "add_skipped"
    r = _add("10.10", confirmed=True, cutoff=NOW - timedelta(seconds=1))
    assert r["refusal"]["kind"] == "add_skipped"
    assert _add("10.10", q_add=0)["refusal"]["kind"] == "add_over_reservation"


def test_stop_confirmed_readback():
    rb = {"status": "accepted", "stop_px": D("10.00"), "qty": 50}
    assert Z.stop_confirmed(rb, D("10.00"), 50, ("accepted", "new"))
    assert not Z.stop_confirmed(rb, D("9.99"), 50, ("accepted",))
    assert not Z.stop_confirmed(rb, D("10.00"), 49, ("accepted",))
    assert not Z.stop_confirmed(dict(rb, status="canceled"), D("10.00"), 50, ("accepted",))
    assert not Z.stop_confirmed(None, D("10.00"), 50, ("accepted",))


# ═════════════════════════════════════════════ property: planned_total ≤ 10, every leg ≥ 0
def test_property_planned_total_le_10(monkeypatch):
    rnd = random.Random(20261223)
    seen_ok = 0
    for i in range(1500):
        monkeypatch.setattr(P, "POUNCE_GG_ADD_ON", rnd.random() < 0.5)
        strat = rnd.choice(("GG_LONG", "LUK_LONG", "LUK_SHORT", "SF_LONG", "LUK_INVERSE_ETF"))
        side = P.STRATEGY_OF[strat][1]
        px = D(str(round(rnd.choice((rnd.uniform(0.05, 0.999), rnd.uniform(1, 400))), 5)))
        gap = px * D(str(round(rnd.uniform(0.0005, 0.12), 5)))
        spread = max(D("0.0001"), px * D(str(round(rnd.uniform(0, 0.01), 5))))
        bid, ask = px, px + spread
        quote = q(bid, ask)
        inputs = {"strategy": strat, "side": side, "session": "2026-12-22", "trigger": px}
        if side == "long":
            inputs.update(max_entry=px + gap / 3, stop=px - gap)
        else:
            inputs.update(min_entry=px - gap / 3, stop=px + gap)
        vs = {"positions": [{"qty": rnd.randint(0, 3000), "avg_entry": D(str(round(rnd.uniform(1, 30), 2)))}],
              "working_orders": [], "buying_power": D(str(rnd.randint(0, 60000)))}
        r = Z.size(inputs, quote, vs, {"shadow": rnd.random() < 0.2}, borrow=BORROW)
        if not r["ok"]:
            assert r["refusal"]["kind"] in ("stop_too_close", "zero_shares", "cost_unknown"), r["refusal"]
            continue
        seen_ok += 1
        assert r["planned_total"] <= P.POUNCE_RISK_USD
        assert all(lg["qty"] >= 0 and lg["planned_risk_usd"] >= 0 for lg in r["legs"])
        assert r["legs"][0]["qty"] >= 1
        assert sum(lg["qty"] for lg in r["legs"]) * r["L"] <= P.POUNCE_ALLOCATION_USD
        assert r["planned_total"] == sum(lg["qty"] for lg in r["legs"]) * r["risk_ps"]
        assert r["risk_ps"] > 0 and r["dist"] >= C._d(MIN_STOP_GAP_USD)
    assert seen_ok > 300


def test_initial_risk_positive_for_every_long_and_short():
    rnd = random.Random(7)
    for _ in range(500):
        fill = D(str(round(rnd.uniform(0.1, 300), 4)))
        d = D(str(round(rnd.uniform(0.0001, 5), 4)))
        cost = D(str(round(rnd.uniform(0, 0.05), 5)))
        qty = rnd.randint(1, 1000)
        assert Z.initial_risk_usd("long", qty, fill, fill - d, cost) > 0
        assert Z.initial_risk_usd("short", qty, fill, fill + d, cost) > 0
        assert Z.risk_ps("short", fill, fill + d, cost) == d + cost == Z.risk_ps("long", fill, fill - d, cost)
    with pytest.raises(ValueError):
        Z.risk_ps("sideways", D(1), D(1), D(0))
    with pytest.raises(ValueError):
        Z.r_ps("buy", D(1), D(1))


def test_r_ps_is_trigger_minus_stop_not_dist():
    assert Z.r_ps("long", D("10"), D("9.5")) == D("0.5")
    assert Z.r_ps("short", D("10"), D("10.5")) == D("0.5")
    r = Z.size(gg(max_entry="10.30", stop="9.50", trigger="9.90"), q(9.99, 10), VS, {})
    assert r["R"] == D("0.40") and r["dist"] == D("0.80")


def test_served_slippage_words():
    r = Z.size(gg(), q(9.99, 10), VS, {})
    assert r["slippage_words"] == Z.SLIPPAGE_WORDS
    assert "can make the actual loss larger than $10" in Z.SLIPPAGE_WORDS and "adds included" in Z.SLIPPAGE_WORDS


# ═════════════════════════════════════════════ costs.py
def test_cost_ps_is_the_house_round_trip_on_the_live_spread():
    quote = q(9.99, 10.00)
    c = C.cost_ps(D("10.00"), quote, "long")
    rt = SC.round_trip_cost_pct(10.0, spread_pct=C.spread_pct(quote), is_short=False)
    assert c["ok"] and c["cost_ps"] == D("10.00") * D(repr(rt["total_pct"])) / 100
    assert P.POUNCE_COST_MODEL is SC.round_trip_cost_pct and c["parts"]["model"] == C.COST_MODEL_NAME


def test_NEGATIVE_the_intraday_short_borrow_default_is_never_used(monkeypatch):
    base = C.cost_ps(D("20"), q(19.99, 20), "short", 3, BORROW, session_d=date(2026, 12, 22))
    monkeypatch.setattr(SC, "DEFAULT_SHORT_BORROW_PCT", 50.0)
    again = C.cost_ps(D("20"), q(19.99, 20), "short", 3, BORROW, session_d=date(2026, 12, 22))
    assert base["cost_ps"] == again["cost_ps"]


def test_short_planned_borrow_counts_calendar_days():
    assert C.calendar_days(date(2026, 12, 23), 3) == 6          # Thu 12-24, Mon 12-28, Tue 12-29 (Christmas off)
    assert C.calendar_days(date(2026, 12, 18), 3) == 5          # Fri → Mon, Tue, Wed
    assert C.calendar_days(date(2026, 12, 22), 0) == 0
    assert C.calendar_days(date(2028, 1, 3), 3) is None and C.calendar_days(date(2027, 12, 30), 3) is None
    long_c = C.cost_ps(D("20"), q(19.99, 20), "long")
    short_c = C.cost_ps(D("20"), q(19.99, 20), "short", P.POUNCE_SHORT_BORROW_PLAN_SESSIONS, BORROW,
                        session_d=date(2026, 12, 23))
    assert short_c["parts"]["borrow_days"] == 6
    assert short_c["parts"]["borrow_ps"] == D("20") * D("0.25") / D(100) * D(6) / D(365)
    assert short_c["cost_ps"] == long_c["cost_ps"] + short_c["parts"]["borrow_ps"]
    with pytest.raises(ValueError):
        C.calendar_days(date(2026, 12, 23), -1)


def test_NEGATIVE_cost_unknown_shapes():
    assert C.cost_ps(D("10"), q(10.01, 10.00), "long")["ok"] is False
    assert C.cost_ps(D("0"), q(9.99, 10), "long")["ok"] is False
    assert C.cost_ps(None, q(9.99, 10), "long")["ok"] is False
    assert C.cost_ps(D("10"), {"bid": D("9.99")}, "long")["why"].startswith("cost_unknown")
    with pytest.raises(ValueError):
        C.cost_ps(D("10"), q(9.99, 10), "flat")


def test_spread_pct_parity_with_the_house_nbbo(monkeypatch):
    import requests

    class Resp:
        status_code = 200

        def __init__(self, bid, ask):
            self.b, self.a = bid, ask

        def json(self):
            return {"ticker": {"lastQuote": {"p": self.b, "P": self.a}}}

    for bid, ask in ((9.99, 10.0), (0.5123, 0.5131), (123.45, 123.71), (2.0, 2.0)):
        monkeypatch.setattr(NB, "_key", lambda: "test-not-a-key")
        monkeypatch.setattr(requests, "get", lambda *a, _b=bid, _a=ask, **k: Resp(_b, _a))
        house = NB.fetch_nbbo("XYZ")
        assert house is not None and C.spread_pct({"bid": D(repr(bid)), "ask": D(repr(ask))}) == house["spread_pct"]
    assert C.spread_pct({"bid": D("10.01"), "ask": D("10.00")}) is None
