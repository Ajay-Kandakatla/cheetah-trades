"""Pounce GG_LONG exit engine (spec_CDE rev 4 §C5 gg.py): HIS management, docs/trading_gajjala_lane.md:50-58, on CLOSED
5-minute bars only. Pure. Every component is in params.POUNCE_GG_MGMT and can be switched off (HC-C9); a component
that is off never emits its action.

  stop       VR 11.2 — a standalone stop at S, re-asserted every step (the stop invariant; D2 also places it on fill).
  breakeven  VR 11.3 "breakeven once it moves" — the first closed 5-min bar ≥ GG_BE_AFTER_BARS bars after the entry
             bar whose CLOSE is above the fill → the stop moves to the fill rounded DOWN (never under S).
  add        VR 11.3 "then I added half" — only with POUNCE_GG_ADD_ON (off, HC-C8), inside the C3 reservation
             (position["add_leg"]), only after the breakeven stop is READ BACK active at the fill for the full entry
             qty (add_waiting_be, [C21]) and never at or after the entry cutoff (add_skipped).
  partial    VR 11.4 "peel off 1/3 or half into strength" — only after the add FILLED (GG_PARTIAL_AFTER "add"); the
             first closed bar after the breakeven bar closing above the highest high since the entry bar
             (GG_PARTIAL_STRENGTH "new_high") sells floor(held × GG_PARTIAL_FRAC). No add fill = no partial
             (docs/trading_gajjala_lane.md:51), stated.
  trail      VR 11.4 "trail the remaining along the 9 EMA" (21 on Kiss & Fly) — after breakeven, a closed 5-min
             CLOSE under the EMA (orderflow.signals.ema, adjust=False, warm-up masked as the lane) → exit_all. An
             intrabar low is never read.
  flatten    VR 0.8 "no overnight holds"; HIS-A5 — at session.flatten_t(d, "GG_LONG") (actual close − 5: 15:55, 12:55
             on a half day) → exit_all. Halted → flatten_blocked, retried each step. Still open after the close →
             carried_overnight (flagged), exited at the next session's first executable bid less
             POUNCE_GAP_SLIPPAGE_PCT through gap.py (HIS-A7), never the open print.

The lane numbers are COPIES (Pounce never imports trading.gajjala_entry: it builds a broker at import); the parity
test in tests/test_pounce_exits_gg_2026_12_23.py pins each against the lane source. Python 3.9.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

import pandas as pd

from chart_maps.gajjala import constants as GC
from orderflow.signals import ema
from trading.pounce import params as P
from trading.pounce import session as S
from trading.pounce.exits import (D, WHY_CALENDAR_UNKNOWN, WHY_CARRIED, WHY_FLATTEN_BLOCKED, WHY_HALT_UNKNOWN,
                                  WHY_HALTED, WHY_NOT_MARKET_DAY, act, bar_close, check_bars, entry_session, et_day,
                                  frac_qty, grid, halt_of, halted_now, protect, quotes_of, r_ps, rth_open_t,
                                  session_state, validate)
from trading.pounce.exits import gap as G

PROFILE = "gg"
FRAME = "5m"                                   # GC.RUN_BASE_FRAME (gajjala/constants.py:481, "I concluded on the five minute")
FRAME_MINUTES = 5                              # the 5-minute frame's minutes (exits.FRAME_MIN["5m"])

# ── COPIES of the GG lane (trading/gajjala_entry.py:104-112), parity-tested; Pounce never imports the lane ──────────
GG_BE_AFTER_BARS = 3                           # COPY gajjala_entry.py:104 — GG S8 24:46 "give it 15 minutes, three bars" (VR 11.4), HIS CALL #15 reading there
GG_PARTIAL_FRAC = 0.5                          # COPY gajjala_entry.py:105 — GG VR 11.4 "peel off 1/3 or half": "half" (HIS CALL #25 there)
GG_PARTIAL_AFTER = "add"                       # COPY gajjala_entry.py:109 — the peel comes after the breakeven + add (VR 11.3)
GG_PARTIAL_STRENGTH = "new_high"               # COPY gajjala_entry.py:110 — "into strength" = close above the highest high since the entry bar (HIS CALL #24 there)
GG_TRAIL_EMA = GC.EMA_FAST                     # = the lane's GG_TRAIL_EMA (gajjala_entry.py:111) = GC.EMA_FAST by name (9)
GG_TRAIL_EMA_KF = GC.EMA_SLOW                  # = the lane's GG_TRAIL_EMA_KF (gajjala_entry.py:112) = GC.EMA_SLOW by name (21), Kiss & Fly
KISS_FLY = GC.SETUPS[1]                        # "kiss_fly" (gajjala/constants.py:270), as the lane's trail_ema_period
PARTIAL_K = 1                                  # the one GG partial's key in position["partials"]

CITE_STOP = "VR 11.2 alert stop (docs/trading_gajjala_lane.md:52)"
CITE_BE = "VR 11.3 'breakeven once it moves' (gajjala_entry.py:33-35, GG_BE_AFTER_BARS :104)"
CITE_ADD = "VR 11.3 'then I added half' (docs/trading_gajjala_lane.md:50); POUNCE_GG_ADD_ON, HC-C8"
CITE_PARTIAL = "VR 11.4 'peel off 1/3 or half into strength' (gajjala_entry.py:105,109-110)"
CITE_TRAIL = "VR 11.4 'trail the remaining along the 9 EMA' (21 on Kiss & Fly) (gajjala_entry.py:111-112)"
CITE_FLATTEN = "VR 0.8 'no overnight holds' (docs/trading_gajjala_lane.md:58); HIS-A5 actual close - 5"
CITE_GAP = "HIS-A7 first executable bid + POUNCE_GAP_SLIPPAGE_PCT (HC-C28)"

WHY_BE = "breakeven"
WHY_ADD = "add_at_breakeven"
WHY_ADD_WAIT = "add_waiting_be"
WHY_ADD_SKIP = "add_skipped"
WHY_ADD_NO_RES = "add_no_reservation"
WHY_PARTIAL = "partial_into_strength"
WHY_PARTIAL_ZERO = "partial_zero_shares"
WHY_TRAIL = "trail_close_under_ema"
WHY_FLATTEN = "gg_flatten_close_minus_5"
WHY_CAL_FLATTEN = "calendar_unknown_safe_flatten"


# ─────────────────────────────────────────────── closed-bar reads (the lane's be_bar / trail_bar / strength_bar)
def entry_bar_close(fill_t: datetime) -> datetime:
    """The close of the 5-min bar holding the fill (left-closed buckets, the lane's bar_label)."""
    u = fill_t.astimezone(S.ET).replace(second=0, microsecond=0)
    return u - timedelta(minutes=u.minute % FRAME_MINUTES) + timedelta(minutes=FRAME_MINUTES)


def be_bar(bars: list, fill_t: datetime, fill_px) -> Optional[tuple]:
    """The first closed bar ≥ GG_BE_AFTER_BARS bars after the entry bar whose CLOSE is above the fill; None = the
    hard stop stands."""
    earliest = entry_bar_close(fill_t) + timedelta(minutes=GG_BE_AFTER_BARS * FRAME_MINUTES)
    for b in bars:
        if bar_close(b, FRAME) >= earliest and D(b[4]) > D(fill_px):
            return b
    return None


def trail_period(setup) -> int:
    return int(GG_TRAIL_EMA_KF) if setup == KISS_FLY else int(GG_TRAIL_EMA)


def masked_ema(bars: list, period: int) -> list:
    """EMA(period) of the closes (orderflow.signals.ema, adjust=False), the first period − 1 masked None as the lane's
    _masked_ema (gajjala/bars.py), rounded to 6 places."""
    if not bars:
        return []
    vals = ema(pd.Series([float(D(b[4])) for b in bars]), period).tolist()
    out = [None if (x is None or x != x) else Decimal(repr(round(float(x), 6))) for x in vals]
    for i in range(min(period - 1, len(out))):
        out[i] = None
    return out


def trail_bar(bars: list, after: datetime, period: int) -> Optional[tuple]:
    """The first closed bar after the breakeven bar whose CLOSE is under its EMA (warm-up None never)."""
    for b, e in zip(bars, masked_ema(bars, period)):
        if bar_close(b, FRAME) <= after or e is None:
            continue
        if D(b[4]) < e:
            return b
    return None


def strength_bar(bars: list, fill_t: datetime, after: datetime) -> Optional[tuple]:
    """The first closed bar after `after` whose CLOSE is strictly above the highest high of every closed bar from the
    entry bar through the bar before it (GG_PARTIAL_STRENGTH "new_high")."""
    if GG_PARTIAL_STRENGTH != "new_high":
        return None
    entry_close = entry_bar_close(fill_t)
    top = None
    for b in bars:
        c = bar_close(b, FRAME)
        if c < entry_close:
            continue
        if c > after and top is not None and D(b[4]) > top:
            return b
        h = D(b[2])
        if top is None or h > top:
            top = h
    return None


# ─────────────────────────────────────────────── step
def _stop_actions(position: dict, target: Decimal, be: bool, mgmt) -> list:
    if "stop" in mgmt:
        return protect(position, target, CITE_BE if be and target > D(position["stop_px"]) else CITE_STOP)
    st = position.get("stop") or {}
    if "breakeven" in mgmt and be and st.get("active") and D(st.get("px")) is not None and D(st["px"]) < target:
        return [act("move_stop", int(position["qty"]), target, WHY_BE, CITE_BE, side="sell", tif="gtc")]
    return []


def _exit(why: str, cite: str, px=None, **kw) -> dict:
    return act("exit_all", None, px, why, cite, side="sell", **kw)


def _flatten_or_blocked(ctx, why: str) -> dict:
    if halted_now(ctx) is True:
        return act("hold", None, None, WHY_FLATTEN_BLOCKED, CITE_FLATTEN, flag=WHY_FLATTEN_BLOCKED)
    return _exit(why, CITE_FLATTEN)


def _carried(position: dict, d, now: datetime, quotes: list, ctx: dict) -> list:
    """A GG position open past its session's close: protect, then out at the first executable bid at or after this
    session's open, less POUNCE_GAP_SLIPPAGE_PCT; no quote → held, gap_no_quote."""
    out = protect(position, D(position["stop_px"]), CITE_STOP) if "stop" in P.POUNCE_GG_MGMT else []
    state = session_state(d)
    if state == "calendar_unknown":
        if "flatten" in P.POUNCE_GG_MGMT and now >= S.safe_flatten_t(d):
            return out + [_flatten_or_blocked(ctx, WHY_CAL_FLATTEN)]
        return out + [act("hold", None, None, WHY_CALENDAR_UNKNOWN, CITE_FLATTEN, flag=WHY_CARRIED)]
    o = rth_open_t(d) if state == "market" else None
    if o is None or now < o:
        return out + [act("hold", None, None, WHY_CARRIED, CITE_FLATTEN, flag=WHY_CARRIED)]
    if "flatten" not in P.POUNCE_GG_MGMT:
        return out + [act("hold", None, None, WHY_CARRIED, CITE_FLATTEN, flag=WHY_CARRIED)]
    if halted_now(ctx) is True:
        return out + [act("hold", None, None, WHY_FLATTEN_BLOCKED, CITE_FLATTEN, flag=WHY_CARRIED)]
    r = G.market_fill("long", quotes, not_before=o, why=WHY_CARRIED, fill_px=position["fill_px"],
                      r_ps=r_ps("long", position.get("trigger") or position["fill_px"], position["stop_px"]))
    if r["px"] is None:
        return out + [act("hold", None, None, G.GAP_NO_QUOTE, CITE_GAP, flag=G.GAP_NO_QUOTE)]
    return out + [_exit(WHY_CARRIED, CITE_GAP, r["px"], flag=WHY_CARRIED, quote_t=r["quote_t"], gap_r=r["gap_r"],
                        basis=r["basis"])]


def step(position: dict, bars_closed: Optional[dict], quote: Optional[dict], now: datetime,
         ctx: Optional[dict] = None) -> list:
    ctx = ctx or {}
    validate(position, PROFILE)
    frames = check_bars(bars_closed, now)
    if int(position.get("qty") or 0) <= 0:
        return []
    mgmt = P.POUNCE_GG_MGMT
    bars = frames.get(FRAME, [])
    fill, stop0 = D(position["fill_px"]), D(position["stop_px"])
    fill_t = position["fill_t"]
    d = et_day(now)
    quotes = quotes_of(quote, ctx)
    if entry_session(position) < d:
        return _carried(position, d, now, quotes, ctx)
    state = session_state(d)
    if state == "calendar_unknown":
        out = protect(position, stop0, CITE_STOP) if "stop" in mgmt else []
        if "flatten" in mgmt and now >= S.safe_flatten_t(d):
            return out + [_flatten_or_blocked(ctx, WHY_CAL_FLATTEN)]
        return out + [act("hold", None, None, WHY_CALENDAR_UNKNOWN, CITE_FLATTEN)]
    if state == "not_market_day":
        out = protect(position, stop0, CITE_STOP) if "stop" in mgmt else []
        return out + [act("hold", None, None, WHY_NOT_MARKET_DAY, CITE_FLATTEN)]

    be = be_bar(bars, fill_t, fill) if "breakeven" in mgmt else None
    target = max(stop0, grid(fill, "down")) if be is not None else stop0
    out = _stop_actions(position, target, be is not None, mgmt)

    if now >= S.close_t(d):
        return out + [act("hold", None, None, WHY_CARRIED, CITE_FLATTEN, flag=WHY_CARRIED)]
    # halt across the stop (HIS-A7): halted → hold; resumed through S → first executable bid + gap slippage
    h = halt_of(ctx)
    if h is not None:
        if h.get("halted") is None:
            out.append(act("hold", None, None, WHY_HALT_UNKNOWN, CITE_GAP))
        elif h.get("halted") and h.get("resume_t") is None:
            if "flatten" in mgmt and now >= S.flatten_t(d, position.get("strategy") or "GG_LONG"):
                return out + [_flatten_or_blocked(ctx, WHY_FLATTEN)]
            return out + [act("hold", None, None, WHY_HALTED, CITE_GAP)]
        elif h.get("resume_t") is not None:
            st = position.get("stop") or {}
            sp = D(st.get("px")) if st.get("active") and D(st.get("px")) is not None else target
            r = G.halt_fill("long", sp, quotes, h, fill_px=fill,
                            r_ps=r_ps("long", position.get("trigger") or fill, stop0))
            if r["why"] == G.HALT_RESUME:
                return out + [_exit(G.HALT_RESUME, CITE_GAP, r["px"], quote_t=r["quote_t"], gap_r=r["gap_r"],
                                    basis=r["basis"])]
            if r["why"] == G.GAP_NO_QUOTE:
                return out + [act("hold", None, None, G.GAP_NO_QUOTE, CITE_GAP, flag=G.GAP_NO_QUOTE)]

    if "flatten" in mgmt and now >= S.flatten_t(d, position.get("strategy") or "GG_LONG"):
        return out + [_flatten_or_blocked(ctx, WHY_FLATTEN)]
    if be is None:
        return out
    after = bar_close(be, FRAME)

    if "trail" in mgmt:
        tb = trail_bar(bars, after, trail_period(position.get("setup")))
        if tb is not None:
            return out + [_exit(WHY_TRAIL, CITE_TRAIL)]

    add = position.get("add") or {}
    if P.POUNCE_GG_ADD_ON and add.get("status") is None:
        out.append(_add_action(position, target, now, d, moving=any(a["do"] in ("move_stop", "place_stop")
                                                                       for a in out)))

    part = (position.get("partials") or {}).get(PARTIAL_K) or {}
    if "partial" in mgmt and part.get("status") is None and GG_PARTIAL_AFTER == "add" and \
            int(add.get("fill_qty") or 0) >= 1:
        sb = strength_bar(bars, fill_t, after)
        if sb is not None:
            n = frac_qty(int(position["qty"]), GG_PARTIAL_FRAC)
            if n <= 0:
                out.append(act("hold", 0, None, WHY_PARTIAL_ZERO, CITE_PARTIAL, k=PARTIAL_K))
            else:
                out.append(act("sell_partial", n, None, WHY_PARTIAL, CITE_PARTIAL, k=PARTIAL_K, side="sell"))
    return out


def _add_action(position: dict, be_px: Decimal, now: datetime, d, moving: bool) -> dict:
    leg = position.get("add_leg") or {}
    if int(leg.get("qty") or 0) <= 0:
        return act("hold", None, None, WHY_ADD_NO_RES, CITE_ADD)
    if now >= S.gg_entry_window(d)[1]:
        return act("hold", None, None, WHY_ADD_SKIP, CITE_ADD)
    st = position.get("stop") or {}
    read_back = (not moving and st.get("active") and D(st.get("px")) == be_px
                 and int(st.get("qty") or 0) == int(position.get("entry_qty") or 0))
    if not read_back:
        return act("hold", None, None, WHY_ADD_WAIT, CITE_ADD)
    return act("add", int(leg["qty"]), D(leg.get("limit")), WHY_ADD, CITE_ADD, side="buy")
