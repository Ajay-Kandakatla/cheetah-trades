"""The finds of the relative-volume read (2026-12-30). Stored documents only: no fetch, no write, no provider.

Every bar comes through the reader its own board already uses. The stored minute DAYS are counted straight from the
collection, by name: the minute loader is never imported, because a miss there goes to the provider.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from chart_maps import bnf_dip as BD
from chart_maps import bnf_universe as BU
from rvol_obs import engine as EN
from sepa import prices

log = logging.getLogger("rvol_obs.sources")

FLOAT_COLL = "shares_cache"
MINUTE_COLL = "intraday_cache"


def _syms(symbols) -> list:
    out: list = []
    for s in symbols or []:
        s = str(s or "").strip().upper()
        if s and s not in out:
            out.append(s)
    return out


def db():
    """The app's database through the price cache's own handle, or None."""
    coll = prices._get_mongo()
    return coll.database if coll is not None else None


def written(symbols) -> dict:
    """{SYM: cached_at} — when each price record was last saved, as stored (it may be 0 or junk). {} when unreadable."""
    syms = _syms(symbols)
    try:
        coll = prices._get_mongo()
        if coll is None or not syms:
            return {}
        return {str(d.get("symbol") or "").strip().upper(): d.get("cached_at")
                for d in coll.find({"symbol": {"$in": syms}}, {"symbol": 1, "cached_at": 1, "_id": 0})}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rvol_obs: save times unreadable: %s", type(exc).__name__)
        return {}


def frames(board: str, symbols) -> dict:
    """{SYM: stored daily frame} through the board's own reader; a name with nothing stored is absent."""
    syms = _syms(symbols)
    if not syms:
        return {}
    return BU.frames_source(syms) if board == "bnf_dip" else prices.bulk_cached_frames(syms)


def _utc_day(epoch) -> Optional[str]:
    v = BD._fin(epoch)
    if v is None or v <= 0:
        return None
    try:
        return datetime.fromtimestamp(v, tz=timezone.utc).date().isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def floats(symbols) -> dict:
    """{SYM: {"shares", "as_of"}} — the stored float, only where it is a number above 0. A fault -> {}."""
    syms = _syms(symbols)
    try:
        d = db()
        if d is None or not syms:
            return {}
        out = {}
        for doc in d[FLOAT_COLL].find({"_id": {"$in": syms}}, {"float_shares": 1, "as_of": 1}):
            v = BD._fin(doc.get("float_shares"))
            if v is not None and v > 0:
                out[str(doc.get("_id") or "").strip().upper()] = {"shares": v, "as_of": _utc_day(doc.get("as_of"))}
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rvol_obs: stored floats unreadable: %s", type(exc).__name__)
        return {}


def minute_days(symbols, days) -> Optional[dict]:
    """{SYM: how many of `days` have a stored minute record}. None when unreadable. It counts stored DAYS; it does not
    say a day has every minute."""
    syms = _syms(symbols)
    if not syms:
        return {}
    try:
        d = db()
        if d is None:
            return None
        got = d[MINUTE_COLL].aggregate([
            {"$match": {"symbol": {"$in": syms}, "date": {"$in": [EN.iso_day(x) for x in days]}}},
            {"$group": {"_id": "$symbol", "n": {"$sum": 1}}}])
        return {str(r.get("_id") or "").strip().upper(): int(r.get("n") or 0) for r in got}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rvol_obs: stored minute days unreadable: %s", type(exc).__name__)
        return None
