"""Pounce C3 — total-risk sizing (spec_CDE rev 4 §C3; HIS-A4 "$10 is the total planned trade risk, including adds").

Decimal throughout. The price grid is the house one, `trading.broker.round_price` and `MIN_STOP_GAP_USD` (the
re-exported stock grid, sub-dollar 4-decimal line included); Pounce never re-implements it.

    worst entry L (params.POUNCE_LIMIT_RULE):  long  L = round_price(limit_src, "down")
                                               short L = round_price(min_entry, "up")
    rounded stop S, always outward:            long  S = round_price(stop, "down")    short S = round_price(stop, "up")
        SF: stop = L x (1 − POUNCE_SF_STOP_PCT/100), rounded down (the stop follows the fill; L is the worst case)
    dist = long L − S · short S − L ; dist < MIN_STOP_GAP_USD → stop_too_close
    cost = costs.cost_ps(...)  (unknown → cost_unknown; a short needs `borrow` from shortability.read first [C9])
    per_share_risk = risk_ps(side, L, S, cost)     # the ONE side-aware helper [C10] = dist + cost
    R              = r_ps(side, trigger, S)        # the trade's R, for the spread gate only [C6]; SF trigger = L
    single:   q_entry = floor(POUNCE_RISK_USD / per_share_risk)
    GG + POUNCE_GG_ADD_ON: Q = floor(RISK / prs); q_entry = floor(Q x POUNCE_GG_ENTRY_FRAC); q_add = Q − q_entry;
              the add's reservation R_add = q_add x prs, fixed at plan time
    caps:     q_alloc = floor((POUNCE_ALLOCATION_USD − committed_notional) / L)
              q_bp    = long floor(buying_power / L) · short floor(buying_power / (L x POUNCE_SHORT_MARGIN_MULT))
              a binding cap scales the legs down (q_add first), never above a leg's $ share
    planned_total = Σ legs q x prs ≤ POUNCE_RISK_USD (checked; a breach raises SizingInvariantError)
    qty < 1 on the entry leg → zero_shares, with q_risk, q_alloc and q_bp all shown

The served line: SLIPPAGE_WORDS. Python 3.9.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_FLOOR, Decimal
from typing import Optional

from trading.broker import MIN_STOP_GAP_USD, round_price
from trading.pounce import costs as C
from trading.pounce import params as P
from trading.pounce.types import SIDES, refusal

SLIPPAGE_WORDS = ("stop or gap slippage can make the actual loss larger than $10 — the $10 is planned risk at worst "
                  "permitted prices, adds included.")
SIZE_INPUT_KEYS = ("strategy", "side", "trigger", "stop", "max_entry", "min_entry", "session")
VENUE_STATE_KEYS = ("positions", "working_orders", "buying_power")
EXIT_ORDER_KINDS = ("stop", "partial", "exit", "cover")      # working orders that commit no new notional
BP_NOT_EVALUATED_SHADOW = "not_evaluated_shadow"             # spec_CDE [C12]: never counted as a pass
ENTRY_ORDER_SIDE = {"long": "buy", "short": "sell_short"}
STOP_ORDER_SIDE = {"long": "sell", "short": "buy_to_cover"}


class SizingInvariantError(RuntimeError):
    """planned_total above POUNCE_RISK_USD or a negative leg: a bug, never a plan."""


def _d(x) -> Optional[Decimal]:
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, Decimal):
        return x
    if isinstance(x, float):
        return Decimal(repr(x))
    return Decimal(x)


def grid(px, how: str) -> Decimal:
    """`px` on the house grid as a Decimal (round_price returns a float; its repr is the printed price)."""
    return Decimal(repr(round_price(_d(px), how)))


def _floor_int(x: Decimal) -> int:
    return int(x.to_integral_value(rounding=ROUND_FLOOR))


# ───────────────────────────────────────────── the side-aware helpers (journal and revalidate import these)
def risk_ps(side, fill, S, cost_ps) -> Decimal:
    """Per-share risk at `fill` to stop `S` plus cost: long fill − S + cost · short S − fill + cost [C10]."""
    if side not in SIDES:
        raise ValueError("side must be one of %s" % (SIDES,))
    f, s, c = _d(fill), _d(S), _d(cost_ps)
    return (f - s + c) if side == "long" else (s - f + c)


def r_ps(side, trigger, S) -> Decimal:
    """The trade's R: long trigger − S · short S − trigger [C6]."""
    if side not in SIDES:
        raise ValueError("side must be one of %s" % (SIDES,))
    t, s = _d(trigger), _d(S)
    return (t - s) if side == "long" else (s - t)


def initial_risk_usd(side, qty, fill, S, cost_ps) -> Decimal:
    """qty x risk_ps(side, fill, S, cost_ps) — the journal's initial_risk_usd, positive for a stop on the right side."""
    return _d(qty) * risk_ps(side, fill, S, cost_ps)


def committed_notional(venue_state) -> Optional[Decimal]:
    """Σ open Pounce positions |qty| x avg_entry + Σ working Pounce entry orders (qty − filled_qty) x limit.
    A missing list or field is unknown (None), never zero."""
    if not isinstance(venue_state, dict):
        return None
    pos, orders = venue_state.get("positions"), venue_state.get("working_orders")
    if not isinstance(pos, list) or not isinstance(orders, list):
        return None
    total = Decimal(0)
    try:
        for p in pos:
            q, px = _d(p.get("qty")), _d(p.get("avg_entry"))
            if q is None or px is None:
                return None
            total += abs(q) * px
        for o in orders:
            if o.get("kind") in EXIT_ORDER_KINDS:
                continue
            q, fq, lim = _d(o.get("qty")), _d(o.get("filled_qty", 0)), _d(o.get("limit"))
            if q is None or fq is None or lim is None:
                return None
            total += max(q - fq, Decimal(0)) * lim
    except (AttributeError, TypeError, ArithmeticError, ValueError):
        return None
    return total


def _session_date(v) -> Optional[date]:
    if isinstance(v, datetime):
        return None
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        try:
            return date.fromisoformat(v)
        except ValueError:
            return None
    return None


def _out(ok, ref, **kw) -> dict:
    base = {"ok": ok, "refusal": ref, "legs": [], "planned_total": None, "stop_leg": None, "L": None, "S": None,
            "dist": None, "cost_ps": None, "cost_parts": None, "risk_ps": None, "R": None, "q_risk": None,
            "q_alloc": None, "q_bp": None, "bp_label": None, "committed_notional": None,
            "slippage_words": SLIPPAGE_WORDS}
    base.update(kw)
    return base


def _no(kind, why, transient=False, **kw) -> dict:
    return _out(False, refusal(kind, why, transient=transient), **kw)


def size(inputs, quote, venue_state, ctx, borrow=None) -> dict:
    """{ok, refusal, legs, planned_total, ...}. `inputs` carries SIZE_INPUT_KEYS (strategy = a STRATEGY_FLAGS key);
    `venue_state` carries VENUE_STATE_KEYS; `ctx` may carry {"shadow": True} (buying power not evaluated)."""
    ctx = ctx if isinstance(ctx, dict) else {}
    inputs = inputs if isinstance(inputs, dict) else {}
    strat = inputs.get("strategy")
    if strat not in P.STRATEGY_OF:
        return _no("unknown_strategy", "strategy %r is not a Pounce flag" % (strat,))
    side = P.STRATEGY_OF[strat][1]
    if inputs.get("side") != side:
        return _no("side_mismatch", "%s trades %s, inputs say %r" % (strat, side, inputs.get("side")))
    rule = P.POUNCE_LIMIT_RULE[strat]

    # worst entry L
    if rule == "ask":
        ask = _d(quote.get("ask")) if isinstance(quote, dict) else None
        if ask is None or ask <= 0:
            return _no("quote_missing", "the limit is the ask and there is no ask", transient=True)
        L = grid(ask, "down")
    elif rule == "max_entry":
        src = _d(inputs.get("max_entry"))
        if src is None or src <= 0:
            return _no("no_max_entry", "no max acceptable entry")
        L = grid(src, "down")
    elif rule == "min_entry":
        src = _d(inputs.get("min_entry"))
        if src is None or src <= 0:
            return _no("no_min_entry", "no min acceptable short entry")
        L = grid(src, "up")
    else:
        return _no("unknown_limit_rule", "limit rule %r" % (rule,))

    # rounded stop S, outward
    if strat == "SF_LONG":
        raw_stop = L * (Decimal(1) - _d(P.POUNCE_SF_STOP_PCT) / Decimal(100))
        trigger = L
    else:
        raw_stop = _d(inputs.get("stop"))
        trigger = _d(inputs.get("trigger"))
        if raw_stop is None or raw_stop <= 0:
            return _no("no_stop", "no stop price", L=L)
        if trigger is None or trigger <= 0:
            return _no("no_trigger", "no trigger price", L=L)
    S = grid(raw_stop, "down" if side == "long" else "up")
    dist = (L - S) if side == "long" else (S - L)
    R = r_ps(side, trigger, S)
    if dist < _d(MIN_STOP_GAP_USD):
        return _no("stop_too_close", "dist %s < MIN_STOP_GAP_USD %s" % (dist, MIN_STOP_GAP_USD),
                   transient=(rule == "ask"), L=L, S=S, dist=dist, R=R)

    # cost
    plan_sessions = P.POUNCE_SHORT_BORROW_PLAN_SESSIONS if side == "short" else 0
    session_d = _session_date(inputs.get("session"))
    cost = C.cost_ps(L, quote, side, plan_sessions, borrow, session_d=session_d)
    if not cost["ok"]:
        return _no("cost_unknown", cost["why"], transient=True, L=L, S=S, dist=dist, R=R, cost_parts=cost["parts"])
    cps = cost["cost_ps"]
    prs = risk_ps(side, L, S, cps)
    common = {"L": L, "S": S, "dist": dist, "R": R, "cost_ps": cps, "cost_parts": cost["parts"], "risk_ps": prs}

    # risk legs
    Q = _floor_int(_d(P.POUNCE_RISK_USD) / prs)
    add_on = bool(strat == "GG_LONG" and P.POUNCE_GG_ADD_ON)
    if add_on:
        frac = P.POUNCE_GG_ENTRY_FRAC
        q_entry = (Q * frac.numerator) // frac.denominator
        q_add = Q - q_entry
    else:
        q_entry, q_add = Q, 0

    # caps
    committed = committed_notional(venue_state)
    if committed is None:
        return _no("allocation_unknown", "committed notional not readable", transient=True, q_risk=Q, **common)
    q_alloc = max(0, _floor_int((_d(P.POUNCE_ALLOCATION_USD) - committed) / L))
    if ctx.get("shadow"):
        q_bp, bp_label = None, BP_NOT_EVALUATED_SHADOW
    else:
        bp = _d(venue_state.get("buying_power"))
        if bp is None:
            return _no("buying_power_unknown", "buying power not readable", transient=True, q_risk=Q,
                       q_alloc=q_alloc, committed_notional=committed, **common)
        per = L if side == "long" else L * _d(P.POUNCE_SHORT_MARGIN_MULT)
        q_bp, bp_label = max(0, _floor_int(bp / per)), "evaluated"
    cap = q_alloc if q_bp is None else min(q_alloc, q_bp)
    over = q_entry + q_add - cap
    if over > 0:
        cut = min(over, q_add)
        q_add -= cut
        q_entry -= (over - cut)
    shown = {"q_risk": Q, "q_alloc": q_alloc, "q_bp": q_bp, "bp_label": bp_label, "committed_notional": committed}
    if q_entry < 1:
        return _no("zero_shares", "no affordable whole share: q_risk %d, q_alloc %d, q_bp %s" % (Q, q_alloc, q_bp),
                   transient=True, **shown, **common)

    legs = [{"kind": "entry", "side": ENTRY_ORDER_SIDE[side], "qty": q_entry, "limit": L, "stop": None,
             "worst_px": L, "stop_px": S, "cost_ps": cps, "planned_risk_usd": q_entry * prs, "cid": None}]
    if q_add > 0:
        legs.append({"kind": "add", "side": ENTRY_ORDER_SIDE[side], "qty": q_add, "limit": None, "stop": None,
                     "worst_px": L, "stop_px": S, "cost_ps": cps, "planned_risk_usd": q_add * prs, "cid": None,
                     "reservation_usd": q_add * prs})
    planned_total = sum((lg["planned_risk_usd"] for lg in legs), Decimal(0))
    if planned_total > _d(P.POUNCE_RISK_USD) or any(lg["qty"] < 0 or lg["planned_risk_usd"] < 0 for lg in legs):
        raise SizingInvariantError("planned_total %s > %s" % (planned_total, P.POUNCE_RISK_USD))
    stop_leg = {"kind": "stop", "side": STOP_ORDER_SIDE[side], "qty": q_entry, "limit": None, "stop": S,
                "worst_px": None, "stop_px": S, "cost_ps": cps, "planned_risk_usd": Decimal(0), "cid": None}
    return _out(True, None, legs=legs, planned_total=planned_total, stop_leg=stop_leg, **shown, **common)


# ───────────────────────────────────────────── the GG add at add time (pure; D2's executor calls it)
def stop_confirmed(readback, S2, entry_qty, active_statuses) -> bool:
    """The replaced stop read back (venue get_order) as active, at S2, for the full entry qty [C21]."""
    if not isinstance(readback, dict):
        return False
    return (readback.get("status") in tuple(active_statuses or ())
            and _d(readback.get("stop_px")) == _d(S2)
            and _d(readback.get("qty")) == _d(entry_qty))


def add_check(*, confirmed: bool, quote, S2, reservation_usd, q_add: int, now: datetime,
              cutoff_t: datetime) -> dict:
    """{ok, refusal, L2, cost2_ps, add_risk_usd}. The add is allowed only when q_add x (L2 − S2 + cost2) ≤ R_add:
    L2 = round_price(S2 + R_add/q_add − cost2, "down"); ask above L2 → add_over_reservation (never resized up).
    Before the breakeven stop is confirmed: add_waiting_be until the GG entry cutoff, then add_skipped."""
    out = {"ok": False, "refusal": None, "L2": None, "cost2_ps": None, "add_risk_usd": None}
    if now >= cutoff_t:
        out["refusal"] = refusal("add_skipped", "the GG entry cutoff passed before the add could go")
        return out
    if not confirmed:
        out["refusal"] = refusal("add_waiting_be", "the breakeven stop is not confirmed live yet", transient=True)
        return out
    if isinstance(q_add, bool) or not isinstance(q_add, int) or q_add < 1:
        out["refusal"] = refusal("add_over_reservation", "no add shares reserved")
        return out
    ask = _d(quote.get("ask")) if isinstance(quote, dict) else None
    if ask is None or ask <= 0:
        out["refusal"] = refusal("quote_missing", "no ask for the add", transient=True)
        return out
    R_add, s2 = _d(reservation_usd), _d(S2)
    c_ask = C.cost_ps(ask, quote, "long")
    if not c_ask["ok"]:
        out["refusal"] = refusal("cost_unknown", c_ask["why"], transient=True)
        return out
    L2 = grid(s2 + R_add / Decimal(q_add) - c_ask["cost_ps"], "down")
    c_l2 = C.cost_ps(L2, quote, "long") if L2 > 0 else {"ok": False, "why": "L2 not positive"}
    if not c_l2["ok"]:
        out["refusal"] = refusal("add_over_reservation", "no add price fits the reservation")
        return out
    if Decimal(q_add) * risk_ps("long", L2, s2, c_l2["cost_ps"]) > R_add:
        L2 = grid(s2 + R_add / Decimal(q_add) - c_l2["cost_ps"], "down")
        c_l2 = C.cost_ps(L2, quote, "long") if L2 > 0 else {"ok": False, "why": "L2 not positive"}
        if not c_l2["ok"] or Decimal(q_add) * risk_ps("long", L2, s2, c_l2["cost_ps"]) > R_add:
            out["refusal"] = refusal("add_over_reservation", "no add price fits the reservation")
            return out
    out.update({"L2": L2, "cost2_ps": c_l2["cost_ps"],
                "add_risk_usd": Decimal(q_add) * risk_ps("long", L2, s2, c_l2["cost_ps"])})
    if ask > L2:
        out["refusal"] = refusal("add_over_reservation", "ask %s > L2 %s: the add would exceed its reservation"
                                 % (ask, L2))
        return out
    out["ok"] = True
    return out
