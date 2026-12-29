"""🔌 `get_quote(symbol)` — the LAST STORED TRADE of one symbol, with its age (2026-12-29, Ajay: "I just need the
existing stocks info to be exposed via MCP").

One `find_one` on Mongo `live_quote_cache`, the store the api writes from its one market-data
socket (main.QuoteCache.persist_drain, live_feed.py; docs/realtime/). This module opens no socket, asks no vendor, starts
no subscription and never imports live_feed (BANNED_MODULES): a symbol the api does not stream keeps its last row.

What a row is, and what is done about it:
- `trade_ts` = the exchange's trade time, epoch ms UTC. It is the ONLY time a trade's age may come from. `ts` and
  `_persisted_at` are not read: the api's 15-second snapshot poller moves them without any trade.
- Only the trade streams (labels ending in STREAM_SUFFIX) write `trade_ts` together with the price. Another writer
  (`finnhub_rest`) replaces the price and leaves an OLDER trade's `trade_ts` behind: such a row's age is unknown.
  Not detectable here: the per-second `A` channel (off by default) also writes a price without a trade time, under the
  stream's own label.
- `source` is sticky: the poller names no source, so a row that is months old still carries the stream's label.
- The day fields come from the poller; their own time is not stored. The stored `vwap` mixes the day's VWAP with a
  rolling one of the last prints, so it is not served.
- No bid / ask is stored anywhere: `quote` is null with the reason.
- The print is stored without its sale conditions, so an odd-lot, late or out-of-hours print can be the last one.

There is NO freshness verdict and no threshold here: the age is reported and the reader decides. A pure reader: no
envelope, no lock, no log.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
TOOL = "get_quote"
COLL = "live_quote_cache"
STREAM_SUFFIX = "_ws"                   # the labels of the writers that store price AND trade_ts of ONE trade
AGE_STATUSES = ("known", "unknown", "future")
DAY_PRICES = ("open", "high", "low", "prev_close")
DAY_FIELDS = DAY_PRICES + ("day_volume", "pct_change")
FIELDS = ("price", "volume", "trade_ts", "source") + DAY_FIELDS
# The calendar part of fresh.market_session (its scanner / trade windows belong to a strategy and are not served).
SESSION_KEYS = ("date", "market_day", "closed_reason", "half_day", "regular_open_utc", "regular_close_utc",
                "extended_close_utc", "phase")
_DAY_SEC = 86400.0

NO_QUOTE_REASON = "no bid or ask is stored"
NO_PRICE_REASON = "no usable trade price stored for this symbol"
NO_TRADE_TIME_REASON = "no trade time is stored with this price: its age is unknown"
OTHER_WRITER_REASON = ("the stored price did not come from a trade stream, so the stored trade time (if any) may belong "
                       "to an older trade: the age is unknown")
FUTURE_REASON = "the stored trade time is later than this server's clock: no age can be told"
NO_SIZE_REASON = "no size is stored for this trade"
NO_SOURCE_REASON = "no source is stored"
NOT_STORED_REASON = "not stored for this symbol"
VWAP_REASON = "the stored value mixes two different VWAPs, so it is not served"
DAY_TIME_REASON = "the time of the day fields is not stored"
PHASE_REASON = "no trade time, or the calendar could not be read"

AGE_NOTE = ("the last stored trade, not a live quote and not an entry signal: age_s = this server's clock minus the "
            "exchange trade time; judge it yourself")
STICKY_NOTE = ("source is the last label written and does not expire: an old row can still name the live stream, so it "
               "says nothing about the age")
DAY_NOTE = ("the day fields come from a separate 15-second poll whose time is not stored: they can be of another time, "
            "or another day, than the trade")
PRINT_NOTE = "sale conditions are not stored: the last trade can be an odd-lot, late or out-of-hours print"
NOT_STREAMED_NOTE = "no trade is stored for this symbol; it says nothing about whether it trades"


def _num(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v if math.isfinite(v) else None


def _price(v) -> Optional[float]:
    """A stored price: finite and above zero (a quote API answers 0 for a symbol it does not know)."""
    n = _num(v)
    return n if n is not None and n > 0 else None


def _trade_time(v) -> Optional[datetime]:
    """`trade_ts` (epoch ms UTC) as an aware datetime; None when absent, not a positive number or out of range."""
    n = _num(v)
    if n is None or n <= 0:
        return None
    try:
        return datetime.fromtimestamp(n / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _session(at: datetime) -> Optional[dict]:
    from mcp_rs import fresh as FR
    try:
        ms = FR.market_session("gajjala", at)                       # the calendar keys are the same for every strategy
    except Exception:                                               # noqa: BLE001 — a calendar raise never faults
        return None
    return {k: ms.get(k) for k in SESSION_KEYS}


def last_trade(row: dict, now: datetime, nr: dict) -> Optional[dict]:
    """The trade block of one stored row; None (with the reason) when no usable price is stored."""
    price = _price(row.get("price"))
    if price is None:
        nr["data.last_trade"] = NO_PRICE_REASON
        return None
    paired = isinstance(row.get("source"), str) and row["source"].endswith(STREAM_SUFFIX)
    at = _trade_time(row.get("trade_ts")) if paired else None
    size = _num(row.get("volume")) if paired else None
    out = {"price": price, "size": size, "trade_ts_ms": None, "at_utc": None, "at_et": None, "age_s": None,
           "age_days": None, "age_status": "unknown", "phase": None}
    if size is None:
        nr["data.last_trade.size"] = NO_SIZE_REASON
    if at is None:
        why = NO_TRADE_TIME_REASON if paired else OTHER_WRITER_REASON
        for f in ("trade_ts_ms", "at_utc", "at_et", "age_s", "age_days"):
            nr[f"data.last_trade.{f}"] = why
        nr["data.last_trade.phase"] = PHASE_REASON
        return out
    out.update(trade_ts_ms=int(row["trade_ts"]), at_utc=at.isoformat(),
               at_et=at.astimezone(ET).strftime("%Y-%m-%d %H:%M:%S ET"), phase=(_session(at) or {}).get("phase"))
    if out["phase"] is None:
        nr["data.last_trade.phase"] = PHASE_REASON
    age = (now - at).total_seconds()
    if age < 0:
        out["age_status"] = "future"
        nr["data.last_trade.age_s"] = nr["data.last_trade.age_days"] = FUTURE_REASON
    else:
        out.update(age_status="known", age_s=round(age, 1), age_days=round(age / _DAY_SEC, 1))
    return out


def day_block(row: dict, nr: dict) -> dict:
    out = {f: (_price if f in DAY_PRICES else _num)(row.get(f)) for f in DAY_FIELDS}
    for f, v in out.items():
        if v is None:
            nr[f"data.day.{f}"] = NOT_STORED_REASON
    out.update(vwap=None, at=None)
    nr["data.day.vwap"], nr["data.day.at"] = VWAP_REASON, DAY_TIME_REASON
    return out


def _result(status: str, **kw) -> dict:
    out = {"status": status, "data": None, "coverage": None, "freshness": None, "source": None, "notes": [],
           "null_reasons": {}, "error": None, "market_session": None}
    out.update(kw)
    return out


def read(rdb, now: datetime, args: dict) -> dict:
    """The `get_quote` reader: ONE find_one, then arithmetic."""
    from mcp_rs import envelope as E
    from mcp_rs import tools as T
    sym = T._check_symbol((args or {}).get("symbol", T._MISSING))
    now = now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)
    row = rdb[COLL].find_one({"symbol": sym}, {"_id": 0, **{f: 1 for f in FIELDS}})
    source = {"collection": COLL, "symbol": sym}
    session = _session(now)
    if not isinstance(row, dict):
        return _result("no_data", source=source, notes=[E.NO_DATA_NOTE, NOT_STREAMED_NOTE], market_session=session,
                       null_reasons={"data": NOT_STORED_REASON})
    nr: dict = {}
    trade, day = last_trade(row, now, nr), day_block(row, nr)
    if trade is None and all(day[f] is None for f in DAY_FIELDS):
        return _result("no_data", source=source, notes=[E.NO_DATA_NOTE], market_session=session,
                       null_reasons={"data": NO_PRICE_REASON})
    label = row.get("source") if isinstance(row.get("source"), str) else None
    nr["data.quote"] = NO_QUOTE_REASON
    if label is None:
        nr["data.stored_source"] = NO_SOURCE_REASON
    data = {"symbol": sym, "last_trade": trade, "day": day, "quote": None, "stored_source": label}
    fresh = {"trade_at": (trade or {}).get("at_utc"), "age_s": (trade or {}).get("age_s"),
             "age_status": (trade or {}).get("age_status", "unknown"), "response_at": now.isoformat()}
    for f in ("trade_at", "age_s"):
        if fresh[f] is None:
            key = "at_utc" if f == "trade_at" else f
            nr[f"freshness.{f}"] = nr.get(f"data.last_trade.{key}", NO_PRICE_REASON)
    return _result("ok", data=data, source=source, freshness=fresh, null_reasons=nr, market_session=session,
                   notes=[AGE_NOTE, STICKY_NOTE, DAY_NOTE, PRINT_NOTE])


__all__ = ["TOOL", "COLL", "FIELDS", "DAY_FIELDS", "AGE_STATUSES", "STREAM_SUFFIX", "SESSION_KEYS", "read",
           "last_trade", "day_block"]
