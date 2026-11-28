"""🎯 POC tracker — the pure math (SPEC sipoc rev 2 §3.2 / §4.1, WP be-math, 2026-11-28).

Negatives are named NEGATIVE. The scoreboard is driven with the REAL bootstrap module (`scripts.gajjala_study`); the
floor is always the module's own `MIN_CLUSTERS` (monkeypatched where a test needs a small world).
"""
from __future__ import annotations

import ast
import math
import random
import re
import types
from pathlib import Path

import pytest

from chart_maps.gajjala import si_poc_math as M
from scripts import gajjala_study as GS

SRC_PATH = Path(M.__file__)
SRC = SRC_PATH.read_text(encoding="utf-8")
D, N1, N2, N3 = "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19"
DP = 4


def net_spy(calls=None):
    def f(x, e):
        if calls is not None:
            calls.append((x, e))
        return (x / e - 1) * 100 - 1.0
    return f


# ── touch_of ────────────────────────────────────────────────────────────────────────────────────────────────────────
def P(*rows):
    return [list(r) for r in rows]


def test_touch_held_when_close_equals_level():
    t = M.touch_of(P(["09:30", 10.5, 9.8, 10.1], ["09:35", 10.2, 9.9, 10.0]), 10.0, 10.4, 10.0, open_hhmm="09:30")
    assert t["side"] == "above" and t["touched"] is True and t["result"] == "held"
    assert t["touch_at"] == "09:30" and t["minutes"] == 0 and t["level"] == 10.0
    assert set(t) == set(M.TOUCH_KEYS)


def test_touch_lost():
    t = M.touch_of(P(["09:30", 10.5, 10.2, 10.3], ["09:35", 10.3, 9.7, 9.8]), 10.0, 10.4, 9.99, open_hhmm="09:30")
    assert t["result"] == "lost" and t["touch_at"] == "09:35" and t["minutes"] == 5


def test_touch_reclaimed_and_stayed_under_at_equal_close():
    path = P(["09:30", 9.8, 9.5, 9.7], ["09:45", 10.2, 9.7, 10.1])
    assert M.touch_of(path, 10.0, 9.6, 10.01, open_hhmm="09:30")["result"] == "reclaimed"
    t = M.touch_of(path, 10.0, 9.6, 10.0, open_hhmm="09:30")
    assert t["result"] == "stayed_under" and t["side"] == "below" and t["minutes"] == 15


def test_touch_untouched_both_sides_and_at_open():
    path = P(["09:30", 10.9, 10.5, 10.6])
    a = M.touch_of(path, 10.0, 10.7, 10.6, open_hhmm="09:30")
    assert a["result"] == "untouched_above" and a["touched"] is False and a["touch_at"] is None
    assert a["minutes"] is None
    b = M.touch_of(path, 11.0, 10.7, 10.6, open_hhmm="09:30")
    assert b["result"] == "untouched_below"
    c = M.touch_of(path, 10.7, 10.7, 10.6, open_hhmm="09:30")
    assert c["side"] == "at" and c["result"] == "at_open"


def test_touch_first_touching_bar_wins():
    path = P(["09:30", 10.9, 10.5, 10.6], ["10:05", 10.6, 9.9, 10.0], ["11:00", 10.2, 9.5, 9.6])
    t = M.touch_of(path, 10.0, 10.7, 10.3, open_hhmm="09:30")
    assert t["touch_at"] == "10:05" and t["minutes"] == 35


def test_NEGATIVE_a_gap_through_the_level_is_not_a_touch():
    path = P(["09:30", 10.9, 10.5, 10.6], ["09:35", 9.8, 9.4, 9.5])      # 10.0 never traded
    t = M.touch_of(path, 10.0, 10.7, 9.5, open_hhmm="09:30")
    assert t["touched"] is False and t["result"] == "untouched_above"


@pytest.mark.parametrize("args", [
    (None, 10.0, 10.0), (float("nan"), 10.0, 10.0), (0, 10.0, 10.0),
    (10.0, None, 10.0), (10.0, float("nan"), 10.0), (10.0, 0, 10.0),
    (10.0, 10.0, None), (10.0, 10.0, float("inf")), (10.0, 10.0, 0), (True, 10.0, 10.0)])
def test_NEGATIVE_touch_of_missing_nan_or_zero_is_None(args):
    lv, o, c = args
    assert M.touch_of(P(["09:30", 11, 9, 10]), lv, o, c, open_hhmm="09:30") is None


def test_NEGATIVE_touch_of_empty_path_is_None_never_false():
    assert M.touch_of([], 10.0, 10.0, 10.0, open_hhmm="09:30") is None
    assert M.touch_of([["09:30", None, None, None]], 10.0, 10.0, 10.0, open_hhmm="09:30") is None
    assert M.touch_of(None, 10.0, 10.0, 10.0, open_hhmm="09:30") is None


# ── small helpers ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_va_state_edges():
    assert M.va_state(11.0, 11.0, 10.0) == "inside"                 # open == VAH is inside
    assert M.va_state(10.0, 11.0, 10.0) == "inside"
    assert M.va_state(11.01, 11.0, 10.0) == "above"
    assert M.va_state(9.99, 11.0, 10.0) == "below"
    assert M.va_state(None, 11.0, 10.0) is None


def test_mid_and_shuffled_level_to_the_digit():
    assert M.mid_of(0.3333, 0.1111, DP) == 0.2222
    assert M.mid_of(1.23457, 1.0, DP) == round((1.23457 + 1.0) / 2, DP)
    assert M.shuffled_level(2.0, 0.27, 0.30, DP) == 1.8
    assert M.shuffled_level(0.5, 3.3, 3.0, DP) == 0.55
    assert M.shuffled_level(1.0, 1.23456, 1.0, DP) == 1.2346


@pytest.mark.parametrize("dc", [0, None, float("nan"), -1.0])
def test_NEGATIVE_shuffled_level_bad_donor_close_is_None(dc):
    assert M.shuffled_level(2.0, 0.27, dc, DP) is None


def test_NEGATIVE_mid_of_missing_is_None():
    assert M.mid_of(None, 1.0, DP) is None and M.mid_of(1.0, 0, DP) is None


def test_donor_of_cyclic_shift_unsorted():
    c = ["DDD", "AAA", "CCC", "BBB"]
    assert M.donor_of("BBB", c, 1) == "CCC"
    assert M.donor_of("DDD", c, 1) == "AAA"                          # cyclic
    assert M.donor_of("BBB", c, 2) == "DDD"
    assert M.donor_of("CCC", c, 2) == "AAA"
    assert M.donor_of("BBC", ["AAA", "CCC"], 1) == "CCC"             # sym not among the candidates


def test_NEGATIVE_donor_of_never_itself_and_none_alone():
    c = ["AAA", "BBB", "CCC"]
    for s in range(1, 9):
        assert M.donor_of("BBB", c, s) != "BBB"
    assert M.donor_of("AAA", ["AAA"], 1) is None
    assert M.donor_of("AAA", [], 1) is None
    assert M.donor_of("AAA", c, 0) is None and M.donor_of("AAA", c, True) is None


def test_ret_pct_and_num():
    assert M.ret_pct(11.0, 10.0) == pytest.approx(10.0)
    assert M.ret_pct(11.0, 0) is None and M.ret_pct(None, 10) is None
    assert M.num(True) is None and M.num(float("nan")) is None and M.num("1.5") == 1.5


# ── hold_arm ────────────────────────────────────────────────────────────────────────────────────────────────────────
def day(k, state="ok", o=None, c=None, lv=None, key="poc"):
    return {"k": k, "date": "d%d" % k, "state": state, "open": o, "close": c, "levels": {key: lv}}


def test_NEGATIVE_open_equal_level_is_no_entry():
    a = M.hold_arm([day(1, o=1.0, c=1.2, lv=1.0)], "poc", net_pct=net_spy())
    assert a["state"] == "no_entry" and a["entry"] is None and a["net_pct"] is None


def test_out_on_day_1_and_net_pct_gets_exit_then_entry():
    calls = []
    a = M.hold_arm([day(1, o=1.2, c=0.9, lv=1.0), day(2, o=1, c=1, lv=1)], "poc", net_pct=net_spy(calls))
    assert a["state"] == "trade" and a["exit_day"] == 1 and a["reason"] == "below_level"
    assert a["entry"] == 1.2 and a["exit"] == 0.9 and calls == [(0.9, 1.2)]
    assert a["gross_pct"] == pytest.approx(-25.0) and a["net_pct"] == pytest.approx(-26.0)


def test_a_level_that_rises_day_by_day():
    ds = [day(1, o=1.2, c=1.3, lv=1.0), day(2, o=1.3, c=1.35, lv=1.3), day(3, o=1.35, c=1.38, lv=1.4),
          day(4, o=1.4, c=1.5, lv=1.38)]
    a = M.hold_arm(ds, "poc", net_pct=net_spy())
    assert a["exit_day"] == 3 and a["exit"] == 1.38 and a["reason"] == "below_level"


def test_day_H_exit():
    ds = [day(1, o=1.2, c=1.3, lv=1.0), day(2, o=1.3, c=1.4, lv=1.1)]
    a = M.hold_arm(ds, "poc", net_pct=net_spy())
    assert a["exit_day"] == 2 and a["reason"] == "horizon" and a["exit"] == 1.4


@pytest.mark.parametrize("bad", ["split", "no_read"])
def test_NEGATIVE_split_or_never_read_inside_the_hold_drops_the_numbers(bad):
    ds = [day(1, o=1.2, c=1.3, lv=1.0), day(2, state=bad), day(3, o=1.3, c=1.4, lv=1.1)]
    a = M.hold_arm(ds, "poc", net_pct=net_spy())
    assert a["state"] == bad
    assert a["exit"] is None and a["gross_pct"] is None and a["net_pct"] is None and a["reason"] is None


def test_pending_and_unread():
    assert M.hold_arm([day(1, state="pending")], "poc", net_pct=net_spy())["state"] == "pending"
    a = M.hold_arm([day(1, o=1.2, c=1.3, lv=1.0), day(2, state="unread")], "poc", net_pct=net_spy())
    assert a["state"] == "unread" and a["entry"] == 1.2 and a["exit"] is None
    assert M.hold_arm([day(1, state="split")], "poc", net_pct=net_spy())["state"] == "split"
    assert M.hold_arm([day(1, state="no_trade")], "poc", net_pct=net_spy())["state"] == "no_entry"


def test_no_trade_day_holds_and_on_day_H_exits_at_last_close_on_file():
    ds = [day(1, o=1.2, c=1.3, lv=1.0), day(2, state="no_trade"), day(3, o=1.3, c=1.25, lv=1.1)]
    assert M.hold_arm(ds, "poc", net_pct=net_spy())["reason"] == "horizon"
    ds2 = [day(1, o=1.2, c=1.3, lv=1.0), day(2, state="no_trade")]
    a = M.hold_arm(ds2, "poc", net_pct=net_spy())
    assert a["state"] == "trade" and a["exit"] == 1.3 and a["exit_day"] == 2 and a["reason"] == "no_trade"


def test_NEGATIVE_close_exactly_on_the_level_in_force_keeps_the_hold():
    ds = [day(1, o=1.2, c=1.0, lv=1.0), day(2, o=1.0, c=1.1, lv=1.1), day(3, o=1.1, c=1.5, lv=1.2)]
    a = M.hold_arm(ds, "poc", net_pct=net_spy())
    assert a["state"] == "trade" and a["exit_day"] == 3 and a["reason"] == "horizon" and a["exit"] == 1.5
    ds2 = [day(1, o=1.2, c=1.0, lv=1.0), day(2, o=1.0, c=1.0999, lv=1.1), day(3, o=1.1, c=1.5, lv=1.2)]
    b = M.hold_arm(ds2, "poc", net_pct=net_spy())
    assert b["exit_day"] == 2 and b["reason"] == "below_level" and b["exit"] == 1.0999


def test_a_day_with_no_level_holds():
    ds = [day(1, o=1.2, c=1.3, lv=1.0), day(2, o=1.0, c=0.5, lv=None), day(3, o=0.5, c=0.6, lv=0.7)]
    a = M.hold_arm(ds, "poc", net_pct=net_spy())
    assert a["exit_day"] == 3 and a["reason"] == "below_level"


# ── units ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def F(o=1.0, h=1.2, l=0.9, c=1.1, poc=1.0, vah=1.1, val=0.95, *, path=None, state="ok", retry=False, ext="same",
      split_pair=False, split_prior=False):
    prof = {"poc": poc, "vah": vah, "val": val} if poc is not None else None
    return {"symbol": "X", "state": state, "retry": retry, "load": "reads", "split_pair": split_pair,
            "split_prior": split_prior, "rth": prof,
            "ext": (dict(prof, poc=poc * 1.01) if prof else None) if ext == "same" else ext,
            "open": o, "high": h, "low": l, "close": c,
            "path": path if path is not None else [["09:30", h, l, c]]}


def R(date, sym):
    return {"date": date, "symbol": sym}


def run(rows, facts, *, after=None, ended=None, stale=(), horizon=2, shift=1, window="rth"):
    after = after or {D: [N1, N2], N1: [N2, N3]}
    ended = ended if ended is not None else {D, N1, N2, N3}
    return M.units(rows, facts, after, ended, set(stale), window=window, shift=shift, horizon=horizon, dp=DP,
                   net_pct=net_spy())


def test_NEGATIVE_a_name_with_facts_but_no_row_never_appears():
    facts = {D: {"AAA": F(), "ZZZ": F()}, N1: {"AAA": F(), "ZZZ": F()}, N2: {"AAA": F(), "ZZZ": F()}}
    us = run([R(D, "AAA")], facts)
    assert [u["symbol"] for u in us] == ["AAA"]


def test_NEGATIVE_no_profile_is_no_profile_never_a_zero_level():
    facts = {D: {"AAA": F(poc=None)}, N1: {"AAA": F()}, N2: {"AAA": F()}}
    u = run([R(D, "AAA")], facts)[0]
    assert u["state"] == "no_profile" and u["levels"]["poc"] is None and u["d1"] is None
    assert all(a["state"] == "no_entry" for a in u["arm"].values())
    facts[D]["AAA"] = F(poc=0)
    assert run([R(D, "AAA")], facts)[0]["state"] == "no_profile"
    facts[D]["AAA"] = F(poc=float("nan"))
    assert run([R(D, "AAA")], facts)[0]["state"] == "no_profile"


def test_NEGATIVE_retry_fact_not_stale_is_unread_then_stale_is_no_read():
    facts = {D: {"AAA": F(state="no_bars", retry=True)}, N1: {"AAA": F()}, N2: {"AAA": F()}}
    u = run([R(D, "AAA")], facts)[0]
    assert u["state"] == "unread" and u["arm"]["poc"]["state"] == "unread"
    u2 = run([R(D, "AAA")], facts, stale={D})[0]
    assert u2["state"] == "no_read" and u2["arm"]["poc"]["state"] == "no_read"
    u3 = run([R(D, "AAA")], {N1: {"AAA": F()}}, stale={D})[0]          # missing outright
    assert u3["state"] == "no_read"


def test_NEGATIVE_missing_day_k_fact_stale_is_that_day_no_read_unit_unchanged():
    facts = {D: {"AAA": F()}, N1: {"AAA": F(o=1.05, c=1.06)}}
    u = run([R(D, "AAA")], facts, stale={N2})[0]
    assert u["state"] == "ok" and u["days"][1]["state"] == "no_read"
    u2 = run([R(D, "AAA")], facts)[0]
    assert u2["state"] == "ok" and u2["days"][1]["state"] == "unread"


def test_NEGATIVE_split_pair_on_day_k_or_split_prior_on_day_k_minus_1_is_split():
    facts = {D: {"AAA": F()}, N1: {"AAA": F(o=1.05, c=1.06)}, N2: {"AAA": F(split_pair=True)}}
    u = run([R(D, "AAA")], facts)[0]
    assert u["days"][1]["state"] == "split" and u["days"][0]["state"] == "ok"
    facts2 = {D: {"AAA": F()}, N1: {"AAA": F(o=1.05, c=1.06, split_prior=True)}, N2: {"AAA": F()}}
    assert run([R(D, "AAA")], facts2)[0]["days"][1]["state"] == "split"
    facts3 = {D: {"AAA": F(split_prior=True)}, N1: {"AAA": F()}, N2: {"AAA": F()}}
    u3 = run([R(D, "AAA")], facts3)[0]
    assert u3["days"][0]["state"] == "split" and u3["state"] == "split" and u3["arm"]["poc"]["state"] == "split"


def test_pending_when_not_ended_and_no_trade_day():
    facts = {D: {"AAA": F()}, N1: {"AAA": F(state="no_trade", poc=None, o=None, h=None, l=None, c=None, path=[])}}
    u = run([R(D, "AAA")], facts, ended={D, N1})[0]
    assert u["days"][0]["state"] == "no_trade" and u["days"][1]["state"] == "pending"
    assert u["state"] == "no_trade" and u["arm"]["poc"]["state"] == "no_entry"


def test_the_carried_level():
    facts = {D: {"AAA": F(poc=1.0)}, N1: {"AAA": F(o=1.2, c=1.3, poc=None, h=1.4, l=1.1)},
             N2: {"AAA": F(o=1.3, c=1.35)}}
    u = run([R(D, "AAA")], facts)[0]
    assert u["days"][0]["levels"]["poc"] == 1.0
    assert u["days"][1]["levels"]["poc"] == 1.0                      # day 1 had no POC → D's is carried
    assert u["days"][1]["levels"]["mid"] == M.mid_of(1.4, 1.1, DP)    # day 1's own middle
    facts[N1]["AAA"] = F(o=1.2, c=1.3, poc=1.25)
    u2 = run([R(D, "AAA")], facts)[0]
    assert u2["days"][1]["levels"]["poc"] == 1.25


def test_the_donor_is_re_picked_per_day():
    facts = {D: {"AAA": F(c=2.0), "BBB": F(c=1.0, poc=0.9), "CCC": F(c=4.0, poc=3.0)},
             N1: {"AAA": F(c=2.2), "BBB": F(poc=None), "CCC": F(c=5.0, poc=4.5)},
             N2: {"AAA": F(), "BBB": F(), "CCC": F()}}
    us = run([R(D, "AAA"), R(D, "BBB"), R(D, "CCC")], facts)
    a = next(u for u in us if u["symbol"] == "AAA")
    assert a["levels"]["donor"] == "BBB" and a["levels"]["shuf"] == M.shuffled_level(2.0, 0.9, 1.0, DP) == 1.8
    assert a["days"][1]["levels"]["shuf"] == M.shuffled_level(2.2, 4.5, 5.0, DP) == 1.98   # CCC on N1
    c = next(u for u in us if u["symbol"] == "CCC")
    assert c["levels"]["donor"] == "AAA"                              # cyclic


def test_the_order_is_date_desc_symbol_asc():
    facts = {D: {s: F() for s in ("AAA", "BBB")}, N1: {s: F() for s in ("AAA", "BBB", "CCC")},
             N2: {s: F() for s in ("AAA", "BBB", "CCC")}, N3: {s: F() for s in ("AAA", "BBB", "CCC")}}
    rows = [R(D, "BBB"), R(N1, "CCC"), R(D, "AAA"), R(N1, "AAA"), R(D, "BBB")]
    us = run(rows, facts)
    assert [(u["date"], u["symbol"]) for u in us] == [(N1, "AAA"), (N1, "CCC"), (D, "AAA"), (D, "BBB")]
    assert next(u for u in us if u["date"] == N1 and u["symbol"] == "AAA")["listed_before"] is True
    assert next(u for u in us if u["date"] == N1 and u["symbol"] == "CCC")["listed_before"] is False


def test_NEGATIVE_a_nan_inside_a_fact_comes_out_None():
    facts = {D: {"AAA": F()}, N1: {"AAA": F(o=float("nan"), c=1.06)}, N2: {"AAA": F()}}
    u = run([R(D, "AAA")], facts)[0]
    assert u["d1"]["open"] is None and u["d1"]["ret_oc"] is None and u["d1"]["poc"] is None
    assert u["arm"]["poc"]["state"] == "no_entry"
    facts[D]["AAA"] = F(h=float("nan"))
    assert run([R(D, "AAA")], facts)[0]["levels"]["mid"] is None


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def test_NEGATIVE_no_unit_carries_a_close_to_close_return():
    facts = {D: {"AAA": F()}, N1: {"AAA": F(o=1.05, c=1.06)}, N2: {"AAA": F()}}
    us = run([R(D, "AAA")], facts)
    assert us[0]["d1"]["ret_oc"] == pytest.approx(M.ret_pct(1.06, 1.05))
    assert "ret_cc" not in set(_keys(us))
    assert "ret_cc" not in SRC


def test_d1_reads_every_level_and_the_other_window():
    path = [["09:30", 1.10, 1.04, 1.05], ["09:35", 1.06, 0.98, 1.02]]
    facts = {D: {"AAA": F(c=1.1, h=1.2, l=0.9, poc=1.0), "BBB": F(c=1.0, poc=1.03)},
             N1: {"AAA": F(o=1.08, c=1.02, path=path), "BBB": F()}, N2: {"AAA": F(), "BBB": F()}}
    u = next(x for x in run([R(D, "AAA"), R(D, "BBB")], facts) if x["symbol"] == "AAA")
    assert u["d1"]["poc"]["result"] == "held" and u["d1"]["poc"]["touch_at"] == "09:35"
    assert u["d1"]["mid"]["level"] == 1.05 and u["d1"]["mid"]["result"] == "lost"
    assert u["levels"]["other_poc"] == pytest.approx(1.01) and u["d1"]["other"]["level"] == pytest.approx(1.01)
    assert u["d1"]["va"] == "inside" and u["next"] == N1 and u["price"] == 1.1


# ── scoreboard fixtures (unit dicts as `units` emits them) ──────────────────────────────────────────────────────────
def T(touched=True, side="above", result="held", level=1.0):
    return {"level": level, "side": side, "touched": touched, "touch_at": "09:30" if touched else None,
            "minutes": 0 if touched else None, "result": result}


def A(state="trade", net=None, reason="horizon"):
    if state != "trade":
        return {"state": state, "entry": None, "exit": None, "exit_day": None, "reason": None, "gross_pct": None,
                "net_pct": None}
    return {"state": "trade", "entry": 1.0, "exit": 1.0, "exit_day": 1, "reason": reason, "gross_pct": net,
            "net_pct": net}


def U(sym, date, *, state="ok", price=2.0, poc=None, mid=None, shuf=None, arms=None, va="inside", ret_oc=0.0,
      day1="ok"):
    d1 = None if state != "ok" else {"open": 1.0, "close": 1.0, "va": va, "ret_oc": ret_oc,
                                     "poc": poc if poc is not None else T(), "mid": mid if mid is not None else T(),
                                     "shuf": shuf, "other": None}
    if d1 is not None and shuf is None:
        d1["shuf"] = T()
    arms = arms or {}
    return {"symbol": sym, "date": date, "next": None, "state": state, "price": price, "listed_before": False,
            "levels": {}, "d1": d1, "days": [{"k": 1, "state": day1}],
            "arm": {L: arms.get(L, A("no_entry")) for L in M.LEVELS}}


def names_days(n_names, n_days):
    return [("N%02d" % i, "2026-%02d-%02d" % (1 + j // 28, 1 + j % 28), i, j)
            for i in range(n_names) for j in range(n_days)]


def test_NEGATIVE_completeness_pending_or_unread_counts_nothing():
    us = [U("AAA", D), U("BBB", D), U("CCC", D),
          U("AAA", N1), U("BBB", N1, state="unread", day1="unread"),
          U("AAA", N2), U("BBB", N2, state="pending", day1="ok"),
          U("AAA", N3, state="pending", day1="pending")]
    sb = M.scoreboard(us, GS=GS, price_split=1.0)
    assert sb["own"]["touch"]["poc"] == {"k": 3, "n": 3, "rate": 1.0}           # day D only — hand tally
    assert sb["days_due"] == 3 and sb["days_complete"] == 1 and sb["days_waiting"] == 2
    assert sb["n"] == 3 and sb["names"] == 3 and sb["days"] == 1
    assert sb["excluded"]["unread"] == 1 and sb["excluded"]["pending"] == 2


def test_a_day_whose_only_unfinished_unit_is_no_read_is_complete():
    us = [U("AAA", D), U("BBB", D, state="no_read", day1="no_read", arms={L: A("no_read") for L in M.LEVELS})]
    sb = M.scoreboard(us, GS=GS, price_split=1.0)
    assert sb["days_complete"] == 1 and sb["days_waiting"] == 0
    assert sb["excluded"]["no_read"] == 1 and sb["own"]["touch"]["poc"]["n"] == 1
    assert sb["own"]["arm"]["poc"]["no_read"] == 1
    assert set(sb["excluded"]) == set(M.UNIT_STATES) - {"ok"}


def critic_world():
    """Identical exits on the shared holds; POC also enters cheap names (large cost), the middle also dear ones."""
    us = []
    for sym, date, i, j in names_days(25, 25):
        cat = (i + j) % 3
        if cat == 0:
            net = float((i * 7 + j * 3) % 11 - 5)
            arms = {"poc": A(net=net), "mid": A(net=net)}
        elif cat == 1:
            arms = {"poc": A(net=-15.0 - i % 3, reason="below_level"), "mid": A("no_entry")}
        else:
            arms = {"mid": A(net=3.0 + j % 2), "poc": A("no_entry")}
        us.append(U(sym, date, price=0.2 if cat == 1 else 5.0, arms=arms))
    return us


def test_like_for_like_the_critics_test():
    us = critic_world()
    sb = M.scoreboard(us, GS=GS, price_split=1.0)
    r = sb["reads"]["arm"]["mid"]
    assert r["verdict"] == "no_signal" and r["verdict"] != "measured_edge"
    assert r["diff"] == 0 and r["poc"] == r["other"]
    shared = [u for u in us if u["arm"]["poc"]["state"] == "trade" and u["arm"]["mid"]["state"] == "trade"]
    assert r["n"] == len(shared) == sum(1 for _s, _d, i, j in names_days(25, 25) if (i + j) % 3 == 0)
    assert r["mean_diff"]["diff"] == 0
    # NEGATIVE — the trap is real: the two OWN sets, read by the test itself, do separate
    ev = [(u["arm"]["poc"]["net_pct"], u["symbol"], u["date"]) for u in us if u["arm"]["poc"]["state"] == "trade"]
    pl = [(u["arm"]["mid"]["net_pct"], u["symbol"], u["date"]) for u in us if u["arm"]["mid"]["state"] == "trade"]
    ci_n = GS.cluster_delta_ci_stat([x[0] for x in ev], [x[1] for x in ev], [x[0] for x in pl], [x[1] for x in pl],
                                    stat="median")
    ci_d = GS.cluster_delta_ci_stat([x[0] for x in ev], [x[2] for x in ev], [x[0] for x in pl], [x[2] for x in pl],
                                    stat="median")
    assert GS.verdict(ci_d, ci_n) in ("measured_edge", "inverted")
    assert sb["own"]["arm"]["poc"]["n"] == len(ev) and sb["own"]["arm"]["mid"]["n"] == len(pl)


def recording_gs(calls):
    def wrap(name):
        fn = getattr(GS, name)

        def inner(ev, ek, pl, pk, *a, **kw):
            calls.append((name, list(ev), list(ek), list(pl), list(pk)))
            return fn(ev, ek, pl, pk, *a, **kw)
        return inner
    return types.SimpleNamespace(MIN_CLUSTERS=GS.MIN_CLUSTERS, VERDICTS=GS.VERDICTS, verdict=GS.verdict,
                                 cluster_delta_ci=wrap("cluster_delta_ci"),
                                 cluster_delta_ci_stat=wrap("cluster_delta_ci_stat"))


def test_shared_holds_hand_counted_and_both_sides_keys_equal():
    us = critic_world()
    calls = []
    sb = M.scoreboard(us, GS=recording_gs(calls), price_split=1.0)
    hand = {(u["symbol"], u["date"]) for u in us
            if u["arm"]["poc"]["state"] == "trade" and u["arm"]["mid"]["state"] == "trade"}
    assert sb["reads"]["arm"]["mid"]["n"] == len(hand)
    stat_calls = [c for c in calls if c[0] == "cluster_delta_ci_stat" and len(c[2]) == len(hand)]
    assert len(stat_calls) == 2                                           # names, then days
    for _name, ev, ek, pl, pk in calls:
        assert ek == pk and len(ev) == len(pl)
    assert {(s, d) for s, d in zip(stat_calls[0][2], stat_calls[1][2])} == hand


def test_NEGATIVE_no_held_read_and_own_holds_no_interval():
    sb = M.scoreboard(critic_world(), GS=GS, price_split=1.0)
    assert "held" not in sb["reads"] and set(sb["reads"]) == set(M.READ_METRICS)
    assert M.READ_METRICS == ("touch", "arm") and "held" in M.METRICS
    bad = {"ci_names", "ci_days", "verdict"}
    assert not bad & set(_keys(sb["own"]))
    assert not bad & set(_keys(sb["price"]))                              # the price split carries no interval


def test_the_identity_pinned_lower_level_holds_at_least_as_often():
    """Both levels touched from above on every unit: the higher one never holds while the lower is lost — so a read of
    `held` on shared name-days would only measure which level sits lower."""
    rnd = random.Random(20261128)
    both = 0
    for _ in range(500):
        hi, lo = 9.0 + rnd.random(), 8.0 + rnd.random() * 0.9
        o = hi + 0.1 + rnd.random()
        path = [["09:30", o + 0.1, o - 0.2, o - 0.1], ["09:35", o, lo - 0.5, lo - 0.3]]
        c = lo - 1 + rnd.random() * 4
        th, tl = (M.touch_of(path, x, o, c, open_hhmm="09:30") for x in (hi, lo))
        assert th["side"] == tl["side"] == "above" and th["touched"] and tl["touched"]
        assert not (th["result"] == "held" and tl["result"] == "lost")
        both += th["result"] != tl["result"]
    assert both > 0                                                        # disagreements exist — all one way


def test_touch_read_only_on_shared_units_a_unit_with_no_donor():
    us = [U("AAA", D), U("BBB", D), U("CCC", D)]
    us[1]["d1"]["shuf"] = None
    sb = M.scoreboard(us, GS=GS, price_split=1.0)
    assert sb["own"]["touch"]["poc"]["n"] == 3 and sb["own"]["touch"]["shuf"]["n"] == 2
    assert sb["reads"]["touch"]["shuf"]["n"] == 2 and sb["reads"]["touch"]["mid"]["n"] == 3


# ── scoreboard verdicts ─────────────────────────────────────────────────────────────────────────────────────────────
def touch_world(n, poc_fn, mid_fn):
    us = []
    for sym, date, i, j in names_days(n, n):
        us.append(U(sym, date, poc=T(touched=poc_fn(i, j)), mid=T(touched=mid_fn(i, j)),
                    shuf=T(touched=poc_fn(i, j))))
    return us


def test_NEGATIVE_under_the_floor_no_interval():
    sb = M.scoreboard(touch_world(5, lambda i, j: True, lambda i, j: (i + j) % 4 == 0), GS=GS, price_split=1.0)
    r = sb["reads"]["touch"]["mid"]
    assert r["verdict"] == "no_interval" and r["ci_names"] is None and r["ci_days"] is None
    k_mid = sum(1 for i in range(5) for j in range(5) if (i + j) % 4 == 0)
    assert r["diff"] == pytest.approx((1 - k_mid / 25) * 100) and sb["min_clusters"] == GS.MIN_CLUSTERS


def test_verdicts_measured_edge_inverted_and_identical():
    sb = M.scoreboard(touch_world(25, lambda i, j: True, lambda i, j: (i + j) % 4 == 0), GS=GS, price_split=1.0)
    assert sb["reads"]["touch"]["mid"]["verdict"] == "measured_edge"
    assert sb["reads"]["touch"]["shuf"]["verdict"] == "no_signal"           # identical
    assert sb["reads"]["touch"]["mid"]["ci_names"][0] > 0
    sb2 = M.scoreboard(touch_world(25, lambda i, j: (i + j) % 4 == 0, lambda i, j: True), GS=GS, price_split=1.0)
    assert sb2["reads"]["touch"]["mid"]["verdict"] == "inverted"
    assert sb["interval_ok"] is True and sb["looks"] == M.LOOKS == 4


def test_NEGATIVE_GS_None_no_interval_anywhere():
    sb = M.scoreboard(critic_world(), GS=None, price_split=1.0)
    assert sb["interval_ok"] is False and sb["min_clusters"] is None
    for m in M.READ_METRICS:
        for p in M.PLACEBOS:
            r = sb["reads"][m][p]
            assert r["verdict"] == "no_interval" and r["ci_names"] is None and r["ci_days"] is None
    assert sb["reads"]["arm"]["mid"]["mean_diff"]["ci_names"] is None


def test_min_clusters_is_the_handed_GS_floor(monkeypatch):
    monkeypatch.setattr(GS, "MIN_CLUSTERS", 3)
    sb = M.scoreboard(touch_world(4, lambda i, j: True, lambda i, j: (i + j) % 4 == 0), GS=GS, price_split=1.0)
    assert sb["min_clusters"] == 3
    assert sb["reads"]["touch"]["mid"]["ci_names"] is not None and sb["reads"]["touch"]["mid"]["ci_days"] is not None


def test_looks_and_verdict_words():
    assert M.LOOKS == len(M.READ_METRICS) * len(M.PLACEBOS) == 4
    assert set(M.VERDICT_WORD) == set(GS.VERDICTS)
    assert M.PLACEBOS == ("mid", "shuf")


def test_price_split_point_values_only():
    us = critic_world()
    sb = M.scoreboard(us, GS=GS, price_split=1.0)
    ge, under = sb["price"]["ge"], sb["price"]["under"]
    assert under["arm"]["poc"]["n"] == sum(1 for u in us if u["price"] < 1 and u["arm"]["poc"]["state"] == "trade")
    assert ge["arm"]["mid"]["n"] == sum(1 for u in us if u["price"] >= 1 and u["arm"]["mid"]["state"] == "trade")
    assert set(ge) == {"touch", "held", "arm"} and set(ge["arm"]["poc"]) == {"n", "median"}
    assert sb["price_split"] == 1.0


def test_own_arm_counts():
    us = [U("AAA", D, arms={"poc": A(net=-3.0, reason="below_level")}),
          U("BBB", D, arms={"poc": A(net=2.0, reason="horizon")}),
          U("CCC", D, arms={"poc": A("split")}),
          U("DDD", N1, arms={"poc": A(net=9.0)}), U("EEE", N1, arms={"poc": A("pending")})]
    o = M.scoreboard(us, GS=GS, price_split=1.0)["own"]["arm"]["poc"]
    assert o["n"] == 2 and o["median"] == pytest.approx(-0.5) and o["wins"] == 1
    assert o["stopped"] == 1 and o["horizon"] == 1 and o["split"] == 1 and o["no_entry"] == 0


# ── states: what is known at the open only ──────────────────────────────────────────────────────────────────────────
def test_states_rows_and_NEGATIVE_no_return_on_a_result_row():
    us = [U("AAA", D, poc=T(result="lost"), ret_oc=-8.0, va="above"),
          U("BBB", D, poc=T(side="below", result="reclaimed"), ret_oc=6.0, va="below"),
          U("CCC", D, poc=T(side="below", result="reclaimed"), ret_oc=4.0, va="below")]
    st = M.scoreboard(us, GS=GS, price_split=1.0)["states"]
    for row in st["result"].values():
        assert set(row) == {"n"}
    for key in ("va", "side"):
        for row in st[key].values():
            assert set(row) == {"n", "ret_oc"}
    assert st["result"]["lost"] == {"n": 1} and st["result"]["reclaimed"] == {"n": 2}
    assert st["va"]["below"] == {"n": 2, "ret_oc": 5.0} and st["side"]["above"]["ret_oc"] == -8.0
    assert set(st["result"]) == set(M.RESULTS) and set(st["va"]) == set(M.VA_STATES)


# ── end to end through units ────────────────────────────────────────────────────────────────────────────────────────
def test_units_into_scoreboard_end_to_end():
    facts = {D: {"AAA": F(c=1.1, poc=1.0), "BBB": F(c=2.0, poc=1.9, vah=2.1, val=1.8, h=2.2, l=1.7)},
             N1: {"AAA": F(o=1.2, c=1.15, h=1.25, l=0.99), "BBB": F(o=2.05, c=2.1, h=2.2, l=1.85, poc=2.0)},
             N2: {"AAA": F(o=1.1, c=1.12), "BBB": F(o=2.1, c=2.2)}}
    us = run([R(D, "AAA"), R(D, "BBB")], facts)
    sb = M.scoreboard(us, GS=GS, price_split=1.0)
    assert sb["days_complete"] == 1 and sb["n"] == 2
    assert sb["own"]["arm"]["poc"]["n"] == 2 and sb["reads"]["arm"]["mid"]["verdict"] == "no_interval"


# ── source ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_source_imports_only_the_allowed_modules():
    tree = ast.parse(SRC)
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
    assert mods <= {"__future__", "math", "statistics", "typing"}, mods


def test_NEGATIVE_source_names_no_io_store_or_provider():
    rx = re.compile(r"mongo|requests|httpx|urllib|load_intraday|get_state|set_state|_write_session|datetime|"
                    r"massive|alpaca|\bnow\(|\bopen\(|print\(|\bGC\.|DIVERGENCE_", re.I)
    assert not rx.search(SRC), rx.search(SRC)


BANNED = re.compile(r"short_interest|si_map|si_block|si_text|si_read|pct_of_float|days_to_cover|gajjala_watch|"
                    r"reg_sho|entry_check|tile_prior_payload|RS_TILE_PRIOR_|breakout_state|" + "b" + "ounc" +
                    r"|\bSEPA\b|minervini|bonde|\bTLSW\b|\bTTLAC\b|\b(?:bars|curves|vol_avg)\d*_prior\b", re.I)


def test_NEGATIVE_source_holds_none_of_the_banned_words():
    assert not BANNED.search(SRC), BANNED.search(SRC)


def test_NEGATIVE_the_only_number_literals_are_0_1_2_60_100():
    tree = ast.parse(SRC)
    nums = {n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)}
    assert nums <= {0, 1, 2, 60, 100}, nums


def test_the_docstring_carries_the_held_reason():
    doc = ast.get_docstring(ast.parse(SRC))
    assert "close >= higher" in doc and "close >= lower" in doc and "NO read" in doc


def test_NEGATIVE_the_number_literal_guard_bites():
    tree = ast.parse(SRC + "\nX = 0.70\n")
    nums = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, float)}
    assert 0.70 in nums and not math.isnan(0.70)
