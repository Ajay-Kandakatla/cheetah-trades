"""Pounce shared shapes (spec_CDE rev 4 §5 "Interfaces fixed up front"). Owned by C1; every package imports, never edits.

Prices and dollar amounts are Decimal everywhere. Times are timezone-aware UTC datetimes. Python 3.9: no `X | None`.
"""
from __future__ import annotations

from typing import Optional

StrategyKey = str     # one of STRATEGY_KEYS
Side = str            # one of SIDES (the TRADE side; LUK_INVERSE_ETF trades "long" on a "short" thesis)
Refusal = dict        # {ok: False, kind: str, why: str, transient: bool, hop: Optional[str]}
Quote = dict          # {bid, ask, bid_size, ask_size, quote_t (aware UTC), source, basis}; prices Decimal; basis in QUOTE_BASES
Bar = tuple           # (t_utc START aware, o, h, l, c, v): the gajjala.ledger bars_from_frame shape + v
Bars = dict           # {bars: [Bar], through_t: aware UTC or None}; a missing minute at/before through_t = no prints, after = unknown
Chain = dict          # TIMESTAMP_KEYS -> aware UTC or None, plus "<key>_src" clock-source words
Leg = dict            # {kind, side, qty, limit|stop Decimal, worst_px, stop_px, cost_ps, planned_risk_usd, cid}
Plan = dict           # {strategy, side, instrument, legs, planned_total_risk_usd, cost_model, reasons, setup_day_key,
                      #  candidate_id, chain, exit_profile, borrow}

STRATEGY_KEYS = ("GG_LONG", "LUK_LONG", "LUK_SHORT", "SF_LONG", "LUK_INVERSE_ETF")
SIDES = ("long", "short")
ORDER_SIDES = ("buy", "sell", "sell_short", "buy_to_cover")
QUOTE_BASES = ("live_nbbo", "massive_v3_quotes", "bar_synth")
QUOTE_KEYS = ("bid", "ask", "bid_size", "ask_size", "quote_t", "source", "basis")
BARS_KEYS = ("bars", "through_t")
TIMESTAMP_KEYS = ("bar_close_t", "observed_t", "published_t", "received_t", "decision_t",
                  "order_submitted_t", "acked_t", "filled_t", "protected_t", "quote_t")
LEG_KINDS = ("entry", "add", "stop", "partial", "exit", "cover")
LEG_KEYS = ("kind", "side", "qty", "limit", "stop", "worst_px", "stop_px", "cost_ps", "planned_risk_usd", "cid")
PLAN_KEYS = ("strategy", "side", "instrument", "legs", "planned_total_risk_usd", "cost_model", "reasons",
             "setup_day_key", "candidate_id", "chain", "exit_profile", "borrow")
REFUSAL_KEYS = ("ok", "kind", "why", "transient", "hop")
ACTION_DOS = ("place_stop", "move_stop", "sell_partial", "exit_all", "add", "hold")
ACTION_KEYS = ("do", "qty", "px", "why", "cite")


def refusal(kind: str, why: str, transient: bool = False, hop: Optional[str] = None) -> Refusal:
    """The one Refusal shape. transient defaults False: a refusal re-checks only when its maker says so."""
    if not isinstance(kind, str) or not kind:
        raise ValueError("refusal kind must be a non-empty str")
    return {"ok": False, "kind": kind, "why": str(why), "transient": bool(transient), "hop": hop}


def new_chain() -> Chain:
    """Every TIMESTAMP_KEYS hop unset (None) with its source word unset: a missing hop reads unknown, never zero."""
    out = {}
    for k in TIMESTAMP_KEYS:
        out[k] = None
        out[k + "_src"] = None
    return out
