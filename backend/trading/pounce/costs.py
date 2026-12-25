"""Pounce C3 — per-share cost, planned and accrued borrow, short P&L (spec_CDE rev 4 §C3). Pure: no I/O, no clock.

* `cost_ps` — the house round trip (scalping.costs.round_trip_cost_pct, params.POUNCE_COST_MODEL, "configured ... not
  measured", HC-C4) on the LIVE spread, in dollars per share at the worst entry L. `is_short` is always False there:
  the house intraday short-borrow default (costs.py:31) is never used for a swing short. A short ADDS a planned borrow
  for `plan_sessions` market sessions, counted in CALENDAR days (weekends and holidays count) at the borrow file's
  yearly rate over the house day count carried inside the `borrow` dict (`days_per_year`, read by shortability.py).
  A spread that is not known, or a short whose rate is not known, is `cost_unknown` — never zero.
* `accrue_borrow` / `borrow_rows` — one row per calendar day held, at that day's close; a day with no rate carries the
  last known rate and is flagged `borrow_rate_stale`; a day with no close (a weekend) carries the last close.
* `pnl_short` — realized P&L of a short: proceeds minus cover cost, minus the house commission on both sides, minus
  SEC Section 31 + FINRA TAF on the SHORT SALE (the sell side, scalping/costs.py:27-30), minus borrow. No cap on the
  loss: a gap through the stop loses more than 1R.

Python 3.9. Decimal for every price and dollar amount.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from catalysts.medical import reaction as RX
from market_hours import reminder as MHR
from scalping import costs as SC
from trading.pounce import params as P
from trading.pounce import shortability as SH
from trading.pounce.types import SIDES

COST_MODEL_NAME = "scalping.costs.round_trip_cost_pct"   # the name the plan's cost_model carries (HC-C4)
CALENDAR_UNKNOWN = "calendar_unknown"


class BorrowUnknown(ValueError):
    """No rate or no close to start an accrual from: a borrow cost that cannot be priced is never zero."""


def _d(x) -> Optional[Decimal]:
    """A Decimal from Decimal / int / str / float (float through repr, the printed value). None stays None."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, Decimal):
        return x
    if isinstance(x, float):
        return Decimal(repr(x))
    return Decimal(x)


def spread_pct(quote) -> Optional[float]:
    """The house spread as a % of mid: round(spread / mid * 100, 4) on 4-decimal bid/ask (scalping/nbbo.py:46-53,
    parity test). A missing, non-positive or crossed side is unknown (None), never zero."""
    if not isinstance(quote, dict):
        return None
    bid, ask = quote.get("bid"), quote.get("ask")
    if bid is None or ask is None:
        return None
    bid, ask = float(bid), float(ask)
    if bid <= 0 or ask <= 0 or ask < bid:
        return None
    mid = (bid + ask) / 2.0
    spread = ask - bid
    return round(spread / mid * 100.0, 4) if mid > 0 else None


def covered_year(y: int) -> bool:
    """True when market_hours.reminder lists holidays for year `y` (reminder.py:71, read from the set, never retyped).
    The same source session.covered (C2) reads; outside it is_market_day silently means 'weekday'."""
    pre = "%04d-" % int(y)
    return any(str(s).startswith(pre) for s in MHR.ALL_HOLIDAYS)


def calendar_days(session_d: date, plan_sessions: int) -> Optional[int]:
    """Calendar days from the entry session to its `plan_sessions`-th next market day (reaction.add_market_days).
    None when either end lies outside the covered calendar (calendar_unknown)."""
    n = int(plan_sessions)
    if n < 0:
        raise ValueError("plan_sessions must be >= 0")
    if not covered_year(session_d.year):
        return None
    if n == 0:
        return 0
    end = RX.add_market_days(session_d, n)
    if not covered_year(end.year):
        return None
    return (end - session_d).days


def _unknown(why: str, parts: Optional[dict] = None) -> dict:
    return {"ok": False, "cost_ps": None, "parts": parts or {}, "why": why}


def cost_ps(L, quote, side, plan_sessions: int = 0, borrow=None, *, session_d: Optional[date] = None) -> dict:
    """{ok, cost_ps, parts, why}. cost_ps = L x round_trip_cost_pct(L, spread_pct, is_short=False).total_pct / 100,
    plus, for a short, L x fee_rate_annual/100 x calendar_days(plan_sessions) / borrow["days_per_year"]."""
    if side not in SIDES:
        raise ValueError("side must be one of %s" % (SIDES,))
    Ld = _d(L)
    if Ld is None or Ld <= 0:
        return _unknown("cost_unknown: no entry price")
    sp = spread_pct(quote)
    if sp is None:
        return _unknown("cost_unknown: spread not known (no executable bid/ask)")
    rt = P.POUNCE_COST_MODEL(float(Ld), spread_pct=sp, is_short=False)
    if rt.get("total_pct") is None or not rt.get("spread_known"):
        return _unknown("cost_unknown: the house cost model returned no total")
    total_pct = _d(rt["total_pct"])
    round_trip = Ld * total_pct / Decimal(100)
    parts = {"model": COST_MODEL_NAME, "spread_pct": sp, "round_trip_pct": total_pct,
             "breakdown": rt.get("breakdown"), "round_trip_ps": round_trip,
             "borrow_ps": Decimal(0), "borrow_days": 0, "plan_sessions": 0}
    if side == "short":
        if not isinstance(borrow, dict):
            return _unknown("cost_unknown: a short needs the borrow read first (shortability.read)", parts)
        fee = _d(borrow.get("fee_rate_annual"))
        dpy = borrow.get("days_per_year")
        if fee is None or fee < 0:
            return _unknown("cost_unknown: borrow rate not known", parts)
        if not dpy or int(dpy) <= 0:
            return _unknown("cost_unknown: borrow day count not known", parts)
        if session_d is None:
            return _unknown("cost_unknown: no entry session for the borrow days", parts)
        days = calendar_days(session_d, plan_sessions)
        if days is None:
            return _unknown("cost_unknown: " + CALENDAR_UNKNOWN, parts)
        borrow_ps = Ld * fee / Decimal(100) * Decimal(days) / Decimal(int(dpy))
        parts.update({"borrow_ps": borrow_ps, "borrow_days": days, "plan_sessions": int(plan_sessions),
                      "fee_rate_annual": fee, "days_per_year": int(dpy)})
    total = round_trip + parts["borrow_ps"]
    return {"ok": True, "cost_ps": total, "parts": parts, "why": None}


# ───────────────────────────────────────────── borrow accrual (E1 / D2 / journal)
def _series(x):
    return x if isinstance(x, dict) else None


def borrow_rows(qty, px_close, fee_rate_annual, d_from: date, d_to: date, *,
                days_per_year: Optional[int] = None) -> list:
    """One row per calendar day in [d_from, d_to): qty x that day's close x rate/100 / days_per_year.
    `px_close` and `fee_rate_annual` are one value or {date: value}. A day with no rate carries the last known rate
    (`borrow_rate_stale` True); a day with no close carries the last close (`px_carried` True)."""
    if d_to < d_from:
        raise ValueError("d_to before d_from")
    q = _d(qty)
    if q is None or q < 0:
        raise ValueError("qty must be >= 0")
    dpy = int(days_per_year) if days_per_year is not None else int(SH.days_per_year())
    if dpy <= 0:
        raise ValueError("days_per_year must be > 0")
    pxs, rates = _series(px_close), _series(fee_rate_annual)
    last_px = None if pxs is not None else _d(px_close)
    last_rate = None if rates is not None else _d(fee_rate_annual)
    rows = []
    d = d_from
    while d < d_to:
        px_today = _d(pxs.get(d)) if pxs is not None else last_px
        carried = px_today is None
        px = px_today if px_today is not None else last_px
        r_today = _d(rates.get(d)) if rates is not None else last_rate
        stale = r_today is None
        rate = r_today if r_today is not None else last_rate
        if px is None:
            raise BorrowUnknown("no close to accrue borrow from on %s" % d.isoformat())
        if rate is None:
            raise BorrowUnknown("no borrow rate known on or before %s" % d.isoformat())
        usd = q * px * rate / Decimal(100) / Decimal(dpy)
        rows.append({"date": d, "qty": q, "px_close": px, "fee_rate_annual": rate, "days_per_year": dpy,
                     "borrow_usd": usd, "borrow_rate_stale": bool(stale and rates is not None),
                     "px_carried": bool(carried and pxs is not None)})
        last_px, last_rate = px, rate
        d += timedelta(days=1)
    return rows


def accrue_borrow(qty, px_close, fee_rate_annual, d_from: date, d_to: date, *,
                  days_per_year: Optional[int] = None) -> Decimal:
    """Σ borrow_rows(...).borrow_usd — calendar days, so a Friday short covered Monday pays 3 days."""
    rows = borrow_rows(qty, px_close, fee_rate_annual, d_from, d_to, days_per_year=days_per_year)
    return sum((r["borrow_usd"] for r in rows), Decimal(0))


# ───────────────────────────────────────────── short P&L
def short_sale_fees(sold_qty, sold_notional, covered_qty) -> dict:
    """The house fee stack (scalping/costs.py:22-30) in dollars: commission on both sides; SEC Section 31 on the
    short-sale notional and FINRA TAF on the shares sold short (the sell side). TAF's cap is not modeled (higher cost)."""
    comm = _d(SC.COMMISSION_PER_SHARE) * (_d(sold_qty) + _d(covered_qty))
    sec = _d(sold_notional) * _d(SC.SEC_FEE_PCT_SELL) / Decimal(100)
    taf = _d(SC.FINRA_TAF_PER_SHARE_SELL) * _d(sold_qty)
    return {"commission_usd": comm, "sec_usd": sec, "taf_usd": taf, "total_usd": comm + sec + taf}


def pnl_short(entries, covers, borrow_rows, fees=None) -> dict:
    """Realized P&L of a short. `entries` / `covers`: [{qty, px}]. `borrow_rows`: rows with `borrow_usd` (or a list
    of Decimals). `fees`: None → the house fee stack on the short sale; else a Decimal total in dollars.
    gross = covered_qty x (avg short price − avg cover price); pnl = gross − fees − borrow. No cap on the loss."""
    sold_q = sum((_d(e["qty"]) for e in entries), Decimal(0))
    sold_n = sum((_d(e["qty"]) * _d(e["px"]) for e in entries), Decimal(0))
    cov_q = sum((_d(c["qty"]) for c in covers), Decimal(0))
    cov_n = sum((_d(c["qty"]) * _d(c["px"]) for c in covers), Decimal(0))
    if sold_q <= 0:
        raise ValueError("a short needs at least one entry")
    if cov_q > sold_q:
        raise ValueError("covered more shares than were sold short")
    avg_entry = sold_n / sold_q
    avg_cover = (cov_n / cov_q) if cov_q > 0 else None
    gross = (cov_q * avg_entry - cov_n) if cov_q > 0 else Decimal(0)
    if fees is None:
        fee_parts = short_sale_fees(sold_q, sold_n, cov_q)
        fee_usd = fee_parts["total_usd"]
    else:
        fee_parts = {"total_usd": _d(fees)}
        fee_usd = _d(fees)
    borrow = Decimal(0)
    for r in borrow_rows or []:
        borrow += _d(r["borrow_usd"] if isinstance(r, dict) else r)
    return {"gross_usd": gross, "fees_usd": fee_usd, "fee_parts": fee_parts, "borrow_usd": borrow,
            "pnl_usd": gross - fee_usd - borrow, "sold_qty": sold_q, "covered_qty": cov_q, "open_qty": sold_q - cov_q,
            "avg_entry": avg_entry, "avg_cover": avg_cover}


def realized_r(pnl_usd, initial_risk_usd) -> Optional[Decimal]:
    """pnl / initial risk (sizing.initial_risk_usd, positive). A non-positive or missing risk gives None, never a
    guessed R."""
    risk = _d(initial_risk_usd)
    pnl = _d(pnl_usd)
    if risk is None or pnl is None or risk <= 0:
        return None
    return pnl / risk
