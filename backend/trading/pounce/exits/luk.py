"""Pounce Luk exit engine (spec_CDE rev 4 §C5 luk.py): a SWING, held overnight (HIS-A5). One engine for both sides:
"luk_long" (LUK_LONG, LUK_INVERSE_ETF on the ETF) and "luk_short" (LUK_SHORT) — the short is the mirror, never a
separate engine. Pure. There is no flatten and no fixed clock: every time comes from session.py.

  stop       structural: the long's LOD (luk/constants.py:105-110), the short's HOD (:168-169). A standalone GTC stop
             at S, evaluated only in RTH (POUNCE_STOP_SESSION "rth", HC-C18), held across sessions, never moved.
  gap        a session after the entry: the first executable quote at or after the RTH open through S → filled there
             less POUNCE_GAP_SLIPPAGE_PCT (gap.stop_fill "gap_open", HIS-A7), never the open print; no quote → held,
             gap_no_quote. Pre-market / after-hours quotes through S are recorded (ah_breach), never filled.
  partials   long: POUNCE_LUK_PARTIALS — the house READING "3R / 5R" of the caption "three hour or five hour"
             [2:27:37], said right after "I actually don't have a very strict sell rule" [C19] (LC.LUK_PARTIAL_R :113,
             docs/luk/luk_tab_2026_11_01.md:174) × 15 % each [2:29:07] (LC.LUK_TRIM_PCT :114): resting GTC limits at
             fill + 3R / fill + 5R, floor(entry qty × 15 %), R = fill − S from the ACTUAL fill (luk/ledger.py stop_r).
             His "sometimes would not take partials if … the markets is really strong" [2:27:52] has no rule →
             partials stay on (HC-C13). Short: POUNCE_LUK_SHORT_PARTIALS None → none (HC-C16).
  EMA exit   long: first daily close below the daily 9 EMA [2:29:17] (LC.LUK_EXIT_RULE :115); short: first daily close
             ABOVE it (LC.LUK_SHORT_EXIT_RULE :175, Ajay 2026-12-22). POUNCE_LUK_EXIT_EXEC (HC-C14):
               "pre_close_provisional": at session.luk_decide_t(d) (actual close − 5; 12:55 on a half day) the
               provisional EMA9 = α·price + (1 − α)·facts.ema9, α = 2/(9 + 1) (orderflow.signals.ema adjust=False,
               signals.py:47-48), facts from luk_daily (FACT_KEYS ema9, daily.py:46) of rows BEFORE the session. Price
               [C16]: live / sim = the re-fetched quote's bid (long) / ask (short); replay = the close of the 1-min
               bar that closes AT decide_t (pit-checked: a bar closing after it raises). Replay fill = the first
               executable quote after the decision less POUNCE_INTRADAY_SLIPPAGE_PCT; under bar_synth the next 1-min
               bar's open made worse by the same slippage, labelled bar_synth (bar_synth_fill, after that bar
               closes). The session's daily close is NEVER read in this mode.
               "next_open": decide on the trusted daily close (luk daily.trusted_through), exit at the next RTH open
               through gap.market_fill (first executable quote + POUNCE_GAP_SLIPPAGE_PCT, HIS-A7).
  listed     trail EMAs 21 / 50 [0:42:37] (HC-C15), hourly "extended" trims [2:28:18], the short's 21 EMA cover
             target [0:11:48] and 2–3 day hold [0:12:33] (HC-C16): listed in NOT_APPLIED, never actions.
  max hold   none (POUNCE_LUK_MAX_HOLD_SESSIONS None; luk/ledger.py #11).
  corp act.  POUNCE_CORP_ACTION_HELD "freeze_and_flag" (HC-C24): a split, or an ex-dividend on a held short →
             frozen_corp_action (protect only, journaled); the dividend owed on a short is booked as a cost when known
             (shortability's corporate-action facts, passed in ctx), else "dividend not modeled".
Python 3.9.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from catalysts.medical import reaction as RX
from chart_maps.luk import daily as LD
from trading.pounce import params as P
from trading.pounce import session as S
from trading.pounce.exits import (D, SETTLE_SEC, WHY_CALENDAR_UNKNOWN, WHY_HALT_UNKNOWN, WHY_HALTED,
                                  WHY_NOT_MARKET_DAY, WHY_PREMARKET, act, bar_close, check_bars, entry_session, et_day,
                                  frac_qty, grid, halt_of, protect, quotes_of, r_ps, rth_open_t, session_state,
                                  validate)
from trading.pounce.exits import gap as G

PROFILES = ("luk_long", "luk_short")
FRAME = "1m"                                   # the replay decision bar (the 1-min bar closing at decide_t, [C16])
ALPHA = Decimal(2) / Decimal(P.POUNCE_LUK_TRAIL_EMA + 1)   # 2/(9+1): orderflow.signals.ema span=9, adjust=False

CITE_STOP_LONG = "LUK structural LOD stop (luk/constants.py:105-110); RTH-only, HC-C18"
CITE_STOP_SHORT = "LUK short HOD stop (luk/constants.py:168-169); RTH-only, HC-C18"
CITE_GAP = "HIS-A7 first executable bid/ask + POUNCE_GAP_SLIPPAGE_PCT (HC-C28); never the open print"
CITE_PARTIAL = ("house reading 3R/5R of 'three hour or five hour' [2:27:37] after 'I actually don't have a very "
                "strict sell rule' (luk/constants.py:113) x 15% [2:29:07] (:114); HC-C13")
CITE_EMA_LONG = "first daily close below the daily 9 EMA [2:29:17] (luk/constants.py:115); HC-C14"
CITE_EMA_SHORT = "first daily close above the daily 9 EMA (luk/constants.py:175, Ajay 2026-12-22); HC-C14"
CITE_CORP = "POUNCE_CORP_ACTION_HELD freeze_and_flag; HC-C24"

WHY_GAP_HOLD = "gap_open_hold"
WHY_PARTIAL = "luk_partial_limit"
WHY_PARTIAL_ZERO = "partial_zero_shares"
WHY_EMA_EXIT = "luk_ema9_exit"
WHY_EMA_HOLD = "ema_hold_overnight"
WHY_EMA_FACTS_MISSING = "ema_facts_missing"
WHY_EMA_FACTS_STALE = "ema_facts_not_prior_session"
WHY_EMA_PRICE_MISSING = "ema_price_missing"
WHY_EMA_BAR_UNSETTLED = "ema_bar_not_settled"
WHY_NEXT_OPEN_EXIT = "luk_ema9_exit_next_open"
WHY_FROZEN = "frozen_corp_action"
WHY_AFTER_CLOSE = "after_close_hold"
DIVIDEND_NOT_MODELED = "dividend not modeled"

NOT_APPLIED = (
    {"rule": "trail_ema_21_50", "cite": "[0:42:37] '21 or even the 50' (luk/constants.py:118)", "his_call": "HC-C15"},
    {"rule": "hourly_extended_trims", "cite": "[2:28:18] 'extended on the lower time frame especially the 1 hour'",
     "his_call": "no rule"},
    {"rule": "short_cover_21ema_target", "cite": "-XRflzsd2H0 [0:11:48] 'daily 21 EMA as my targets on the short side'",
     "his_call": "HC-C16"},
    {"rule": "short_hold_2_3_days", "cite": "-XRflzsd2H0 [0:12:33] 'hold it for like two to three days'",
     "his_call": "HC-C16"},
)


def provisional_ema9(price, prior_ema9) -> Decimal:
    """α·price + (1 − α)·prior EMA9 — the EMA9 the session would close at if it closed at `price`."""
    return ALPHA * D(price) + (Decimal(1) - ALPHA) * D(prior_ema9)


def ema_exit_due(side: str, price, prior_ema9) -> bool:
    """long: price strictly under the provisional EMA9; short: strictly over it."""
    e = provisional_ema9(price, prior_ema9)
    return D(price) < e if side == "long" else D(price) > e


def bar_synth_fill(next_bar: tuple, side: str) -> dict:
    """bar_synth replay fill of the pre-close exit: the open of the 1-min bar starting at decide_t, made worse by
    POUNCE_INTRADAY_SLIPPAGE_PCT, labelled bar_synth. Called by the replay only once that bar has closed (pit)."""
    return {"px": G.adverse(next_bar[1], side, P.POUNCE_INTRADAY_SLIPPAGE_PCT), "why": WHY_EMA_EXIT,
            "basis": G.SYNTH_BASIS, "quote_t": None}


def _facts_prior(facts: Optional[dict], d: date) -> tuple:
    """(ema9, None) from facts of rows BEFORE the session (as_of == the previous market day), else (None, why)."""
    if not isinstance(facts, dict) or D(facts.get("ema9")) is None or not facts.get("as_of"):
        return None, WHY_EMA_FACTS_MISSING
    if str(facts["as_of"])[:10] != RX.prev_market_day(d).isoformat():
        return None, WHY_EMA_FACTS_STALE
    return D(facts["ema9"]), None


def _side_words(side: str) -> tuple:
    return ("sell", CITE_STOP_LONG, CITE_EMA_LONG) if side == "long" else ("buy_to_cover", CITE_STOP_SHORT,
                                                                        CITE_EMA_SHORT)


def _exit(side: str, why: str, cite: str, px=None, **kw) -> dict:
    return act("exit_all", None, px, why, cite, side=_side_words(side)[0], **kw)


def _ah_hold(side, stop, quotes, rth_window, why) -> dict:
    br = G.ah_breaches(side, stop, quotes, rth_window)
    return act("hold", None, None, why, CITE_GAP, flag=G.AH_BREACH if br else None, breaches=br or None)


def _partials(position: dict, side: str, fill: Decimal, R: Decimal, qty: int) -> list:
    plan = P.POUNCE_LUK_PARTIALS if side == "long" else P.POUNCE_LUK_SHORT_PARTIALS
    if not plan or R <= 0:
        return []
    out = []
    parts = position.get("partials") or {}
    base = int(position.get("entry_qty") or qty)
    order_side = _side_words(side)[0]
    for k, (m, frac) in enumerate(plan, 1):
        if (parts.get(k) or {}).get("status") is not None:
            continue
        px = grid(fill + D(m) * R, "up") if side == "long" else grid(fill - D(m) * R, "down")
        n = min(frac_qty(base, frac), qty)
        if n <= 0:
            out.append(act("hold", 0, px, WHY_PARTIAL_ZERO, CITE_PARTIAL, k=k))
        else:
            out.append(act("sell_partial", n, px, WHY_PARTIAL, CITE_PARTIAL, k=k, side=order_side, tif="gtc"))
    return out


def _pre_close(position, side, frames, quote, quotes, now, ctx, d, close) -> Optional[list]:
    """The pre_close_provisional decision in [decide_t, close). Returns the decision actions, or None outside it."""
    decide = S.luk_decide_t(d)
    if not (decide <= now < close):
        return None
    if ((position.get("mgmt") or {}).get("ema_decided")) == d.isoformat():
        return []
    cite = _side_words(side)[2]
    ema9, why = _facts_prior(ctx.get("facts"), d)
    if ema9 is None:
        return [act("hold", None, None, why, cite)]
    need = "bid" if side == "long" else "ask"
    replay = ctx.get("mode") == "replay"
    if replay:
        if now < decide + timedelta(seconds=float(SETTLE_SEC)):
            return [act("hold", None, None, WHY_EMA_BAR_UNSETTLED, cite)]
        bar = next((b for b in frames.get(FRAME, []) if bar_close(b, FRAME) == decide), None)
        if bar is None:
            return [act("hold", None, None, WHY_EMA_PRICE_MISSING, cite)]
        price = D(bar[4])
    else:
        q = quote
        if not G.executable(q, need) or q["quote_t"] > now or \
                (now - q["quote_t"]).total_seconds() > float(P.POUNCE_QUOTE_MAX_AGE_SEC):
            return [act("hold", None, None, WHY_EMA_PRICE_MISSING, cite)]
        price = D(q[need])
    e = provisional_ema9(price, ema9)
    if not ema_exit_due(side, price, ema9):
        return [act("hold", None, None, WHY_EMA_HOLD, cite, decided_session=d.isoformat(), price=price, ema9=e)]
    if not replay:
        return [_exit(side, WHY_EMA_EXIT, cite, None, price=price, ema9=e)]
    synth = ctx.get("basis") == G.SYNTH_BASIS
    if synth:
        return [_exit(side, WHY_EMA_EXIT, cite, None, basis=G.SYNTH_BASIS, fill_model="next_1m_open_bar_synth",
                      price=price, ema9=e)]
    q = G.first_executable(quotes, need, now)
    if q is None:
        return [act("hold", None, None, G.GAP_NO_QUOTE, cite, flag=G.GAP_NO_QUOTE, price=price, ema9=e)]
    return [_exit(side, WHY_EMA_EXIT, cite, G.adverse(q[need], side, P.POUNCE_INTRADAY_SLIPPAGE_PCT),
                  quote_t=q["quote_t"], basis=q.get("basis"), price=price, ema9=e)]


def _next_open(position, side, quotes, ctx, d, o) -> Optional[list]:
    """next_open: the trusted daily close of the previous session vs its EMA9 → exit at this open (gap.market_fill)."""
    cite = _side_words(side)[2]
    f = ctx.get("facts")
    prev = RX.prev_market_day(d)
    if not isinstance(f, dict) or D(f.get("close")) is None or D(f.get("ema9")) is None or not f.get("as_of"):
        return [act("hold", None, None, WHY_EMA_FACTS_MISSING, cite)]
    if str(f["as_of"])[:10] != prev.isoformat() or not LD.trusted_through(f.get("daily_cached_at"), prev):
        return [act("hold", None, None, WHY_EMA_FACTS_STALE, cite)]
    c, e = D(f["close"]), D(f["ema9"])
    if not (c < e if side == "long" else c > e):
        return None
    r = G.market_fill(side, quotes, not_before=o, why=WHY_NEXT_OPEN_EXIT, fill_px=position["fill_px"],
                      r_ps=r_ps(side, position["fill_px"], position["stop_px"]))
    if r["px"] is None:
        return [act("hold", None, None, G.GAP_NO_QUOTE, CITE_GAP, flag=G.GAP_NO_QUOTE)]
    return [_exit(side, WHY_NEXT_OPEN_EXIT, cite, r["px"], quote_t=r["quote_t"], gap_r=r["gap_r"], basis=r["basis"])]


def step(position: dict, bars_closed: Optional[dict], quote: Optional[dict], now: datetime,
         ctx: Optional[dict] = None) -> list:
    ctx = ctx or {}
    prof = (position or {}).get("exit_profile")
    if prof not in PROFILES:
        raise ValueError("luk engine takes %s, got %r" % (PROFILES, prof))
    validate(position, prof)
    mode = ctx.get("luk_exit_exec", P.POUNCE_LUK_EXIT_EXEC)
    if mode not in P.POUNCE_LUK_EXIT_EXEC_MODES:
        raise ValueError("luk_exit_exec must be one of %s" % (P.POUNCE_LUK_EXIT_EXEC_MODES,))
    frames = check_bars(bars_closed, now)
    qty = int(position.get("qty") or 0)
    if qty <= 0:
        return []
    side = position["side"]
    fill, stop = D(position["fill_px"]), D(position["stop_px"])
    R = r_ps(side, fill, stop)                     # from the ACTUAL fill (luk/ledger.py stop_r)
    out = protect(position, stop, _side_words(side)[1])
    d = et_day(now)
    quotes = quotes_of(quote, ctx)

    ca = ctx.get("corp_action") or {}
    if ca.get("split") or (side == "short" and ca.get("ex_dividend")):
        div = D(ca.get("dividend_ps")) if side == "short" and ca.get("ex_dividend") else None
        return out + [act("hold", None, None, WHY_FROZEN, CITE_CORP, flag=WHY_FROZEN,
                          dividend_owed_usd=(div * qty) if div is not None else None,
                          dividend_text=DIVIDEND_NOT_MODELED if (side == "short" and ca.get("ex_dividend")
                                                                 and div is None) else None)]
    state = session_state(d)
    if state == "calendar_unknown":
        return out + [act("hold", None, None, WHY_CALENDAR_UNKNOWN, _side_words(side)[1])]
    if state == "not_market_day":
        return out + [act("hold", None, None, WHY_NOT_MARKET_DAY, _side_words(side)[1])]
    o, close = rth_open_t(d), S.close_t(d)

    h = halt_of(ctx)
    if h is not None:
        if h.get("halted") is None:
            return out + [act("hold", None, None, WHY_HALT_UNKNOWN, CITE_GAP)]
        if h.get("halted") and h.get("resume_t") is None:
            return out + [act("hold", None, None, WHY_HALTED, CITE_GAP)]
        if h.get("resume_t") is not None:
            r = G.halt_fill(side, stop, quotes, h, fill_px=fill, r_ps=R)
            if r["why"] == G.HALT_RESUME:
                return out + [_exit(side, G.HALT_RESUME, CITE_GAP, r["px"], quote_t=r["quote_t"], gap_r=r["gap_r"],
                                    basis=r["basis"])]
            if r["why"] == G.GAP_NO_QUOTE:
                return out + [act("hold", None, None, G.GAP_NO_QUOTE, CITE_GAP, flag=G.GAP_NO_QUOTE)]

    if now < o:
        return out + [_ah_hold(side, stop, quotes, (o, close), WHY_PREMARKET)]
    if now >= close:
        return out + [_ah_hold(side, stop, quotes, (o, close), WHY_AFTER_CLOSE)]
    mgmt = position.get("mgmt") or {}
    if entry_session(position) < d and mgmt.get("gap_checked") != d.isoformat():
        g = G.stop_fill(side, stop, quotes, "gap_open", not_before=o, fill_px=fill, r_ps=R)
        if g["why"] == G.GAP_OPEN:
            return out + [_exit(side, G.GAP_OPEN, CITE_GAP, g["px"], quote_t=g["quote_t"], gap_r=g["gap_r"],
                                basis=g["basis"], flag=G.GAP_OPEN)]
        if g["why"] == G.GAP_NO_QUOTE:
            return out + [act("hold", None, None, G.GAP_NO_QUOTE, CITE_GAP, flag=G.GAP_NO_QUOTE)]
        out.append(act("hold", None, None, G.OPEN_NOT_THROUGH, CITE_GAP, checked_session=d.isoformat(),
                       quote_t=g["quote_t"]))
    if entry_session(position) < d and mode == "next_open" and mgmt.get("next_open_decided") != d.isoformat():
        nxt = _next_open(position, side, quotes, ctx, d, o)
        if nxt and any(a["do"] == "exit_all" or a.get("flag") for a in nxt):
            return out + nxt
        out += nxt if nxt else [act("hold", None, None, WHY_EMA_HOLD, _side_words(side)[2],
                                    next_open_decided=d.isoformat())]
    out += _partials(position, side, fill, R, qty)
    if mode == "pre_close_provisional":
        dec = _pre_close(position, side, frames, quote, quotes, now, ctx, d, close)
        if dec:
            if any(a["do"] == "exit_all" for a in dec):
                return [a for a in out if a["do"] != "sell_partial"] + dec
            out += dec
    return out
