"""The ONE module of the package that writes: one collection, one doc per session, `_id` = the session's ISO day.

Reads never raise: (ok, doc). `ok` False = the store did not answer, which is never the same as "no doc". `put` RAISES on a
write fault (the build then says `failed`; nothing else is touched). No TTL, no delete, no other doc is ever changed."""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional, Tuple

from daily_gainers import constants as C

log = logging.getLogger("daily_gainers.store")
_LIST = {"tiles": 0}                    # the list never needs the charts' bars


def default_db():
    """The app's own database handle, or None when Mongo is away."""
    from sepa import prices
    coll = prices._get_mongo()
    return None if coll is None else coll.database


def newest(db, not_after: date) -> Tuple[bool, Optional[dict]]:
    """The newest complete doc dated `not_after` or earlier, without its tiles."""
    try:
        q = {"_id": {"$lte": not_after.isoformat()}, "complete": True}
        for doc in db[C.COLL].find(q, _LIST).sort("_id", -1).limit(1):
            return True, doc
        return True, None
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily gainers: read failed: %s", type(exc).__name__)
        return False, None


def get(db, session: date) -> Tuple[bool, Optional[dict]]:
    """One session's doc, without its tiles."""
    try:
        return True, db[C.COLL].find_one({"_id": session.isoformat()}, _LIST)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily gainers: read failed: %s", type(exc).__name__)
        return False, None


def tile(db, session_iso: str, symbol: str) -> Tuple[bool, Optional[dict]]:
    """The daily chart stored with the list, on the very bars its blocks and profile were computed from."""
    try:
        doc = db[C.COLL].find_one({"_id": session_iso}, {"tiles": 1}) or {}
        return True, next((t.get("tile") for t in doc.get("tiles") or [] if t.get("symbol") == symbol), None)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily gainers: tile read failed: %s", type(exc).__name__)
        return False, None


def put(db, doc: dict, rebuild: bool = False) -> str:
    """"written" | "have" | "thinner". One replace. A rebuild never replaces a list that had more confirmed closes."""
    from pymongo.errors import DuplicateKeyError
    coll, _id = db[C.COLL], doc["_id"]
    if rebuild:
        old = coll.find_one({"_id": _id}, {"coverage.closed": 1}) or {}
        if int((old.get("coverage") or {}).get("closed") or 0) > int(doc["coverage"]["closed"]):
            return "thinner"
        coll.replace_one({"_id": _id}, doc, upsert=True)
        return "written"
    try:
        coll.replace_one({"_id": _id, "complete": {"$ne": True}}, doc, upsert=True)
        return "written"
    except DuplicateKeyError:
        return "have"
