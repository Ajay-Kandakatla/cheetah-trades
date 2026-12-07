"""★ quote phase + the Massive quote rule (2026-12-06, spec overnight_fix §3.1) — PURE.

Ajay 2026-12-06: "Over night trading is enabled in US from tonight.. So Massive
must be providing current date too for us.." / "fix those bugs..".

BUG 1: `/quote/{ticker}` and `/quotes` served 0.0 overnight (Massive's day bar
is all zeros before the open, `price` is 0 not None) and a StockTwits page
scrape that returned the SAME ~652 for every ticker. This module is the one
place the ★ quote path decides:

- `phase(now)`        which session the CLOCK is in — off the ONE overnight
                      session clock (`overnight.session.session_for`, 20:00→04:00
                      the evening before a TRADE date, holiday-aware), then the
                      ONE market calendar (`market_hours.gate.closed_reason`),
                      then the exchange-hours word (`sepa.prices.trade_session`).
- `print_session(ep)` which session the PRINT is in (a stale Friday 19:58 print
                      read on Sunday night is PostMarket, never "Overnight").
- `from_massive(...)` one `bulk_live_prices` row → a quote payload, or None. A
                      price of 0 is never built.
- `servable(p)` / `door(sym, p)` / `miss(sym)` — nothing with `ok: True` and a
                      non-positive price is ever served or cached.

`sepa.prices.bulk_live_prices` is NOT changed: its `price` keeps meaning "day
aggregate close, 0 before the open" for its 30+ other readers.

Stdlib at import; the engines are imported lazily. No network, no Mongo, no
clock of its own (`now` is injected; default = `overnight.session.et_now()`).
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

PHASES = ("premarket", "regular", "afterhours", "overnight", "closed")
EXT_TYPES = {"overnight": "Overnight", "afterhours": "PostMarket", "premarket": "PreMarket"}

# `sepa.prices.trade_session` word → the ★ phase word.
_FROM_TRADE_SESSION = {"premarket": "premarket", "rth": "regular",
                       "afterhours": "afterhours", "closed": "closed"}


def positive(x) -> Optional[float]:
    """`float(x)` when finite and > 0, else None (None / 0 / negative / NaN /
    inf / a string that is not a number → None)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return v


def _finite(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def phase(now: Optional[datetime] = None) -> str:
    """'premarket' / 'regular' / 'afterhours' / 'overnight' / 'closed' for the
    clock. (1) the overnight session is open → 'overnight'; (2) the market
    calendar says closed (weekend / holiday) → 'closed'; (3) the exchange-hours
    word. Any exception → 'regular' (the old classifier's fail-open)."""
    try:
        from overnight import session as OS
        from market_hours import gate
        from sepa import prices

        et = OS.et_now(now)
        if OS.session_for(et)["open"]:
            return "overnight"
        if gate.closed_reason(et) is not None:
            return "closed"
        return _FROM_TRADE_SESSION.get(prices.trade_session(et), "closed")
    except Exception:
        return "regular"


def print_session(epoch_s) -> Optional[str]:
    """The session of the PRINT: 'overnight' when its instant sits inside an
    open overnight session, else `sepa.prices.trade_session` of its ET stamp
    ('premarket' / 'rth' / 'afterhours' / 'closed'). None on a bad epoch."""
    v = _finite(epoch_s)
    if v is None or v <= 0:
        return None
    try:
        from overnight import session as OS
        from sepa import prices

        dt = datetime.fromtimestamp(v, tz=OS.ET)
        if OS.session_for(dt)["open"]:
            return "overnight"
        return prices.trade_session(dt)
    except Exception:
        return None


def from_massive(sym: str, bar: dict, ph: str, *, now: Optional[datetime] = None) -> Optional[dict]:
    """One `sepa.prices.bulk_live_prices` row → the ★ quote payload, or None
    (the caller then tries the next source).

    regular → the day close first, the last trade second (the old order, now
    zero-safe). Every other phase → the last trade first (the print that keeps
    moving; the day bar is zero or frozen then — prices.py `_snapshot_row`)."""
    if not isinstance(bar, dict):
        return None
    from sepa import prices

    day_c = positive(bar.get("price"))
    lt = positive(bar.get("last_trade_price"))
    prev = positive(bar.get("prev_day_close"))
    ep = prices.extended_print(bar)

    order = (("day", day_c), ("trade", lt)) if ph == "regular" else (("trade", lt), ("day", day_c))
    src, last = next(((k, v) for k, v in order if v is not None), (None, None))
    if last is None:
        return None

    last_price = round(last, 2) if last >= 1 else round(last, 4)
    if last_price <= 0:
        # a print below 0.00005 rounds to 0.0 at 4 decimals — never build a 0.
        return None

    by_trade = src == "trade" and ep is not None
    ps = print_session(ep["epoch"]) if by_trade else None

    if by_trade:
        as_of = datetime.fromtimestamp(ep["epoch"], timezone.utc).isoformat(timespec="seconds")
    else:
        if now is None:
            stamp = datetime.now(timezone.utc)
        else:
            from overnight import session as OS
            stamp = OS.et_now(now).astimezone(timezone.utc)
        as_of = stamp.isoformat(timespec="seconds")

    cp = _finite(bar.get("change_pct"))
    if ph == "regular":
        if cp is not None:
            pct = cp
        elif prev:
            pct = (last - prev) / prev * 100.0
        else:
            pct = 0.0
    else:
        pct = (last - prev) / prev * 100.0 if prev else (cp or 0.0)

    return {
        "ticker": str(sym).upper(),
        "ok": True,
        "last_price": last_price,
        "day_pct": round(pct, 3),
        "as_of": as_of,
        "_source": "massive",
        "_extended": ps in EXT_TYPES,
        "_ext_type": EXT_TYPES.get(ps),
        "_ext_ts": ep["epoch"] if by_trade else None,
        "_prev_close": prev,
    }


def servable(payload) -> bool:
    """True only for `ok` with a finite price > 0 — what may be served AS A PRICE."""
    return bool(isinstance(payload, dict) and payload.get("ok")
                and positive(payload.get("last_price")) is not None)


def miss(sym: str, reason: str = "no price") -> dict:
    return {"ticker": str(sym).upper(), "ok": False, "reason": reason}


def door(sym: str, payload) -> dict:
    """The last door before a client: the payload ITSELF when servable, else a
    miss carrying the payload's own reason (or "no price"). Never returns
    `ok: True` with a non-positive price."""
    if servable(payload):
        return payload
    r = payload.get("reason") if isinstance(payload, dict) else None
    if not (isinstance(r, str) and r.strip()):
        r = "no price"
    return miss(sym, r)
