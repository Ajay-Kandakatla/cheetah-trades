"""Pounce SF_LONG exit engine (spec_CDE rev 4 §C5 sf.py): his S3 exit, chart_maps/stockfessor/rules.py:85-95, with the
🏁 grader's semantics (stockfessor/ledger.py:1-10). Pure.

  stop      SFR.SF_STOP_PCT (8 %, rules.py:88, by name through params.POUNCE_SF_STOP_PCT) under the FILL: a standalone
            stop at round_down(fill × 0.92); SF_STOP_MOVES False (rules.py:91) — its price is never moved, only its qty
            follows the position down after each partial (the stop invariant).
  partials  SFR.SF_PARTIALS (+10 % sell ⅓, +20 % sell 40 %, S3 uxs0K5urmoc [9:56], rules.py:89) when
            POUNCE_SF_EXIT_RULE is "s3_partials": resting limit sells at round_up(fill × 1.10 / × 1.20) for
            floor(ORIGINAL qty × frac). A 0-share partial is skipped and journaled (partial_zero_shares).
  rest      SFR.SF_REST_EXIT_ET 10:30 "sell by 10:30" (rules.py:90): exit_all at session.flatten_t(d, "SF_LONG")
            (= min(10:30, the GG flatten); still 10:30 on a half day). Halted → flatten_blocked.
  ⅔         UuibHWRfdOw [11:15] "sold mine two-thirds into the spike"; [8:00] "I sold two-thirds at like 688"
            (tests/fixtures/stockfessor/UuibHWRfdOw.txt:33,46). The ⅔ is a SHARE COUNT; "the spike" (when) has no rule
            [C19]. NOT executable: SPIKE_ROW is served with its cite, never an action (HC-C26).
  gap/halt  SF_GAP_FILL "open" (rules.py:92) stays the 🏁 grader's rule. Pounce never fills at the open print
            (HIS-A7): a stop gapped through after a halt fills at the first executable bid less
            POUNCE_GAP_SLIPPAGE_PCT (gap.halt_fill); no quote → held, gap_no_quote. A position still open past the
            close exits at the next session's first executable bid less the gap slippage.

A stop and a target inside one minute → the stop (gap.walk_resting, the grader's stop-first rule). Python 3.9.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from chart_maps.stockfessor import rules as SFR
from trading.pounce import params as P
from trading.pounce import session as S
from trading.pounce.exits import (D, WHY_CALENDAR_UNKNOWN, WHY_CARRIED, WHY_FLATTEN_BLOCKED, WHY_HALT_UNKNOWN,
                                  WHY_HALTED, WHY_NOT_MARKET_DAY, act, check_bars, entry_session, et_day, frac_qty,
                                  grid, halt_of, halted_now, pct_dec, protect, quotes_of, r_ps, rth_open_t,
                                  session_state, validate)
from trading.pounce.exits import gap as G

PROFILE = "sf"
STRATEGY = "SF_LONG"
S3_PARTIALS = SFR.SF_EXIT_RULES[0]             # "s3_partials" by name (rules.py:86)

CITE_STOP = "SF S9 '5 to 8% below the entry', SF_STOP_PCT 8 (rules.py:88), SF_STOP_MOVES False (:91)"
CITE_PARTIAL = "SF S3 uxs0K5urmoc [9:56] 'sell a third at +10%, sell 40% at +20%' (rules.py:89)"
CITE_REST = "SF T [9:00] 'sell by 10:30' (rules.py:90)"
CITE_GAP = "HIS-A7 first executable bid + POUNCE_GAP_SLIPPAGE_PCT (HC-C28); SF_GAP_FILL 'open' stays the grader's"

WHY_PARTIAL = "sf_partial_limit"
WHY_PARTIAL_ZERO = "partial_zero_shares"
WHY_REST = "sf_rest_1030"
WHY_CAL_FLATTEN = "calendar_unknown_safe_flatten"

# the ⅔ row (HC-C26): shown with its cites, never an action
SPIKE_ROW = {
    "rule": "two_thirds_into_the_spike",
    "fraction": "2/3",
    "fraction_is": "a share count he sold",
    "cites": ("UuibHWRfdOw [11:15] 'sold mine two-thirds into the spike' (tests/fixtures/stockfessor/UuibHWRfdOw.txt:33)",
              "UuibHWRfdOw [8:00] 'I sold two-thirds at like 688' (tests/fixtures/stockfessor/UuibHWRfdOw.txt:46)"),
    "executable": False,
    "why_not": "no rule says when 'the spike' is; the 2/3 is shown, never applied",
    "his_call": "HC-C26",
}


def stop_px(fill) -> Decimal:
    """round_down(fill × (1 − POUNCE_SF_STOP_PCT/100))."""
    return grid(D(fill) * (Decimal(1) - pct_dec(P.POUNCE_SF_STOP_PCT)), "down")


def partial_plan(fill, entry_qty: int) -> list:
    """[(k, limit_px, qty)] of SFR.SF_PARTIALS: limit round_up(fill × (1 + pct/100)), qty floor(entry_qty × frac).
    Empty unless POUNCE_SF_EXIT_RULE is s3_partials."""
    if P.POUNCE_SF_EXIT_RULE != S3_PARTIALS:
        return []
    return [(k, grid(D(fill) * (Decimal(1) + pct_dec(pct)), "up"), frac_qty(entry_qty, frac))
            for k, (pct, frac) in enumerate(SFR.SF_PARTIALS, 1)]


def resolve_minute(stop, stop_qty: int, limits: list, quotes, **kw) -> list:
    """The resting stop + partial limits over an intraday quote stream, stop first inside one minute (gap.walk_resting)."""
    return G.walk_resting("long", stop, stop_qty, limits, quotes, **kw)


def _exit(why: str, cite: str, px=None, **kw) -> dict:
    return act("exit_all", None, px, why, cite, side="sell", **kw)


def _rest(ctx, why: str) -> dict:
    if halted_now(ctx) is True:
        return act("hold", None, None, WHY_FLATTEN_BLOCKED, CITE_REST, flag=WHY_FLATTEN_BLOCKED)
    return _exit(why, CITE_REST)


def step(position: dict, bars_closed: Optional[dict], quote: Optional[dict], now: datetime,
         ctx: Optional[dict] = None) -> list:
    ctx = ctx or {}
    validate(position, PROFILE)
    check_bars(bars_closed, now)
    qty = int(position.get("qty") or 0)
    if qty <= 0:
        return []
    fill = D(position["fill_px"])
    sp = stop_px(fill)
    out = protect(position, sp, CITE_STOP)
    d = et_day(now)
    quotes = quotes_of(quote, ctx)
    rr = r_ps("long", fill, sp)
    state = session_state(d)

    if entry_session(position) < d:                         # open past its session: out at the next first quote
        if state == "calendar_unknown":
            if now >= S.safe_flatten_t(d):
                return out + [_rest(ctx, WHY_CAL_FLATTEN)]
            return out + [act("hold", None, None, WHY_CALENDAR_UNKNOWN, CITE_REST, flag=WHY_CARRIED)]
        o = rth_open_t(d) if state == "market" else None
        if o is None or now < o or halted_now(ctx) is True:
            return out + [act("hold", None, None, WHY_CARRIED, CITE_REST, flag=WHY_CARRIED)]
        r = G.market_fill("long", quotes, not_before=o, why=WHY_CARRIED, fill_px=fill, r_ps=rr)
        if r["px"] is None:
            return out + [act("hold", None, None, G.GAP_NO_QUOTE, CITE_GAP, flag=G.GAP_NO_QUOTE)]
        return out + [_exit(WHY_CARRIED, CITE_GAP, r["px"], flag=WHY_CARRIED, quote_t=r["quote_t"],
                            gap_r=r["gap_r"], basis=r["basis"])]
    if state == "calendar_unknown":
        if now >= S.safe_flatten_t(d):
            return out + [_rest(ctx, WHY_CAL_FLATTEN)]
        return out + [act("hold", None, None, WHY_CALENDAR_UNKNOWN, CITE_REST)]
    if state == "not_market_day":
        return out + [act("hold", None, None, WHY_NOT_MARKET_DAY, CITE_REST)]

    if now >= S.close_t(d):
        return out + [act("hold", None, None, WHY_CARRIED, CITE_REST, flag=WHY_CARRIED)]
    h = halt_of(ctx)
    if h is not None:
        if h.get("halted") is None:
            out.append(act("hold", None, None, WHY_HALT_UNKNOWN, CITE_GAP))
        elif h.get("halted") and h.get("resume_t") is None:
            if now >= S.flatten_t(d, STRATEGY):
                return out + [_rest(ctx, WHY_REST)]
            return out + [act("hold", None, None, WHY_HALTED, CITE_GAP)]
        else:
            r = G.halt_fill("long", sp, quotes, h, fill_px=fill, r_ps=rr)
            if r["why"] == G.HALT_RESUME:
                return out + [_exit(G.HALT_RESUME, CITE_GAP, r["px"], quote_t=r["quote_t"], gap_r=r["gap_r"],
                                    basis=r["basis"])]
            if r["why"] == G.GAP_NO_QUOTE:
                return out + [act("hold", None, None, G.GAP_NO_QUOTE, CITE_GAP, flag=G.GAP_NO_QUOTE)]

    if now >= S.flatten_t(d, STRATEGY):
        return out + [_rest(ctx, WHY_REST)]

    parts = position.get("partials") or {}
    for k, px, n in partial_plan(fill, int(position.get("entry_qty") or qty)):
        if (parts.get(k) or {}).get("status") is not None:
            continue
        n = min(n, qty)
        if n <= 0:
            out.append(act("hold", 0, px, WHY_PARTIAL_ZERO, CITE_PARTIAL, k=k))
        else:
            out.append(act("sell_partial", n, px, WHY_PARTIAL, CITE_PARTIAL, k=k, side="sell", tif="day"))
    return out
