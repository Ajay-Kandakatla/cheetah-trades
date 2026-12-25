"""Antonacci tab: the two market reads, by name, never one blended answer (spec antonacci 2026-12-24 §3.3 gates 5 and
6, §3.5, HC-14, HC-24 "both"). Read-only: no fetch, no Mongo, no write.

GATE 5, house market state (`house_market_state`). Copied from Common Watch §1.2, stage 1:
  * look at `sepa.market_regime._CACHE`. ONLY when a value is present and inside its own `_CACHE_TTL_SEC` (15 minutes)
    call `setups.universe.is_bull_regime()`, which then answers from that memory, and read it through SEPA Short
    Term's own `filters.regime_state` (True = not_correction, False = correction, None = unknown);
  * otherwise the state is `unknown`, reason "house market state not read yet". Unknown = no cards (HC-14: SEPA Short
    Term leaves an unknown state uncapped; this tab does not).
  * Never `sepa.short_term.build.current_regime()` and never `sepa.market_regime.regime()` directly: on a cold cache
    either can fetch and store SPY / QQQ / VIX (spec §3.5).
  KNOWN GAP (named, not fixed here): the cache can expire in the instant between the age check and the call; the call
  would then recompute. The window is the time between two Python statements. PR 4 stores one read a day (HC-11).

GATE 6, SPY against the Treasury bill (`spy_vs_bill`). The FAQ's absolute momentum on the S&P 500: SPY's return over
the momentum window against the bill over the SAME two dates (`momentum.absolute_check`, imported, never retyped).
  pass -> risk_on; fail -> defensive (only possible on a total return: a price return at or below the bill is
  unknown, spec §2.1); unknown -> unknown. A bill that is not loaded is `unknown`, reason "Treasury-bill rate not
  loaded". `defensive` and `unknown` = no cards.
  Spec §3.3 asks for "the same function Dual Momentum v2 uses". WP-B (`sepa/bills.py`, DM v2) has not landed, so the
  build takes the function by injection and defaults to this one; when WP-B lands its function replaces the default.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

from sepa.antonacci import momentum as M

# ── gate 5 ───────────────────────────────────────────────────────────────────────────────────────────────────────
MARKET_SOURCE = "setups.universe.is_bull_regime, only when sepa.market_regime._CACHE is fresh"
NOT_READ = "house market state not read yet"
READ_UNKNOWN = "house market state unknown"
CORRECTION_TEXT = "house market in correction"


def _filters():
    from sepa.short_term import filters as F
    return F


def house_market_state(*, clock: Callable[[], float] = time.time) -> dict:
    """{state: correction|not_correction|unknown, read, reason, label, cache_age_sec, source}. Never fetches."""
    from sepa import market_regime as MR
    F = _filters()
    cache = MR._CACHE
    val, ts = cache.get("value"), cache.get("ts")
    age = None
    try:
        age = clock() - float(ts) if ts else None
    except (TypeError, ValueError):
        age = None
    base = {"source": MARKET_SOURCE, "cache_age_sec": None if age is None else round(age, 1), "label": None}
    if val is None or age is None or age < 0 or age >= float(MR._CACHE_TTL_SEC):
        return {**base, "state": F.REGIME_UNKNOWN, "read": False, "reason": NOT_READ}
    from setups import universe as U
    st = F.regime_state(U.is_bull_regime())
    label = val.get("label") if isinstance(val, dict) else None
    reason = {F.REGIME_UNKNOWN: READ_UNKNOWN, F.REGIME_CORRECTION: CORRECTION_TEXT}.get(st)
    return {**base, "state": st, "read": True, "reason": reason, "label": label}


def market_ok(market: Optional[dict]) -> bool:
    """Gate 5: known and not a correction."""
    return bool(market) and market.get("state") == _filters().REGIME_OK


# ── gate 6 ───────────────────────────────────────────────────────────────────────────────────────────────────────
RISK_ON, DEFENSIVE, UNKNOWN = "risk_on", "defensive", "unknown"
SPY_BILL_STATES = (RISK_ON, DEFENSIVE, UNKNOWN)
SPY_BILL_SOURCE = "sepa.antonacci.momentum.absolute_check on SPY (stand-in until Dual Momentum v2 lands)"
BILL_NOT_LOADED_TEXT = "Treasury-bill rate not loaded"
SPY_BILL_TEXT = {
    RISK_ON: "SPY vs bill: risk-on",
    DEFENSIVE: "SPY below the bill",
    UNKNOWN: "SPY vs bill not known",
}
_REASON_TEXT = {
    M.R_BILL_NOT_LOADED: BILL_NOT_LOADED_TEXT,
    M.R_PRICE_NOT_ABOVE_BILL: "SPY price return at or below the bill, dividends not counted",
    M.R_BELOW_BILL: "SPY total return not above the bill",
    M.R_NO_MOMENTUM: "SPY 12-1 return not known",
}


def spy_vs_bill(spy: Optional[M.SeriesMomentum], bill: Optional[M.BillReturn]) -> dict:
    """{state: risk_on|defensive|unknown, text, reason, basis, spy, bill, window, source}. Pure."""
    if spy is None:
        return {"state": UNKNOWN, "text": SPY_BILL_TEXT[UNKNOWN], "reason": _REASON_TEXT[M.R_NO_MOMENTUM],
                "basis": None, "spy": None, "bill": None if bill is None else bill.value, "window": None,
                "source": SPY_BILL_SOURCE}
    chk = M.absolute_check(spy, bill)
    state = {M.PASS: RISK_ON, M.FAIL: DEFENSIVE}.get(chk.state, UNKNOWN)
    win = spy.window
    return {"state": state, "text": SPY_BILL_TEXT[state],
            "reason": None if state == RISK_ON else _REASON_TEXT.get(chk.reason, chk.reason),
            "basis": chk.basis, "spy": chk.stock, "bill": chk.other,
            "window": None if win is None else {"start": win.start.isoformat(), "end": win.end.isoformat()},
            "source": SPY_BILL_SOURCE}


def spy_bill_ok(sb: Optional[dict]) -> bool:
    """Gate 6: risk_on only."""
    return bool(sb) and sb.get("state") == RISK_ON


__all__ = ["house_market_state", "market_ok", "spy_vs_bill", "spy_bill_ok", "RISK_ON", "DEFENSIVE", "UNKNOWN",
           "SPY_BILL_STATES", "NOT_READ", "READ_UNKNOWN", "CORRECTION_TEXT", "BILL_NOT_LOADED_TEXT", "SPY_BILL_TEXT",
           "MARKET_SOURCE", "SPY_BILL_SOURCE"]
