"""🥇 Luk undercut / reclaim — the ONE module that names the collection (2026-12-30, spec luk-undercut §3.3 / §3.5, W3).

Everything this feature keeps sits in `luk_undercut`, apart from every other Luk collection: the A+ records are served and
judged as A+, and these rows are observations. `LukStore` does not know the name, so nothing creates it while the
switch is off. Three kinds of doc, told apart by `rec`:
  event     insert-once, `_id` "UR:{session}|{SYM}|{kind}|{stage}": the first write wins, no doc is ever changed
  members   one per session: the Golden Cross board's names and the counts of its build (none while that list is left out)
  status    one, replaced by each run

Every function takes the handle `c` (tests hand in an in-memory one). `stored` and the writers soft-fail and SAY so (None /
False); `read_status`, `read_members` and `events` raise on a fault, so that a store that cannot be read is never shown as
"nothing happened". Every doc carries `at` and expires LC.LUK_UNDERCUT_TTL_DAYS after it (the house retention, by name).
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

from chart_maps.gajjala import store as GS

from . import constants as LC
from .undercut import DAILY_STAGE

log = logging.getLogger("chart_maps.luk.undercut_store")

COLL, STATUS_ID = "luk_undercut", "status"
_DAY_SEC = 86400
EVENT, MEMBERS = "event", "members"
SERVED_FIELDS = ("date", "symbol", "cohorts", "kind", "stage", "bar_frame", "bar_t", "bar_close", "level", "level_as_of",
                 "inval_level", "lag_sec", "late", "context")          # what the page draws, nothing else


def _iso(d) -> str:
    return d.isoformat()[:10] if isinstance(d, (date, datetime)) else str(d)[:10]


def handle():
    """The Mongo handle, None without Mongo."""
    return GS._coll(COLL)


def ensure_index(c) -> None:
    """The one key every read uses, and the expiry on `at`. The runner calls it, never the route."""
    for key, opts in ((("date", "symbol"), {}), (("at",), {"expireAfterSeconds": int(LC.LUK_UNDERCUT_TTL_DAYS) * _DAY_SEC})):
        try:
            c.create_index([(k, 1) for k in key], **opts)
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk undercut: index build failed: %s", type(exc).__name__)


# ── the events ─────────────────────────────────────────────────────────────────────────────────────────────────
def events(c, session, prev) -> list:
    """What the page draws: the session's events and, of the day before, ONLY its daily-close rows, `SERVED_FIELDS` of each.
    One find; the page asks again every few seconds, so the day before's intraday rows are never read. Raises on a fault."""
    return list(c.find({"rec": EVENT, "$or": [{"date": _iso(session)}, {"date": _iso(prev), "stage": DAILY_STAGE}]},
                       {"_id": 0, **{f: 1 for f in SERVED_FIELDS}}))


def stored(c, date_iso) -> Optional[dict]:
    """{SYM: {kind: {stage: doc}}} of one day; {} = nothing on file; None = it could not be read."""
    if c is None:
        return None
    try:
        out: dict = {}
        for d in c.find({"rec": EVENT, "date": _iso(date_iso)}):
            out.setdefault(d["symbol"], {}).setdefault(d["kind"], {})[d["stage"]] = d
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: stored events not read: %s", type(exc).__name__)
        return None


def claim(c, _id: str, doc: dict) -> Optional[bool]:
    """ONE insert-if-absent. True = THIS call inserted it; False = it was already on file; None = not known to have landed
    (no handle, a raise, a driver answer that reports neither): the caller never counts a None as recorded."""
    if c is None:
        return None
    from pymongo.errors import DuplicateKeyError
    try:
        res = c.update_one({"_id": _id}, {"$setOnInsert": {k: v for k, v in doc.items() if k != "_id"}}, upsert=True)
    except DuplicateKeyError:                                   # another run inserted the same id in this very moment
        return False
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: event write failed for %s: %s", _id, type(exc).__name__)
        return None
    if getattr(res, "upserted_id", None) is not None:
        return True
    return False if getattr(res, "matched_count", 0) else None


# ── the members doc and the status doc ─────────────────────────────────────────────────────────────────────────
def members_id(session_iso) -> str:
    from chart_maps.luk.undercut_cohorts import GOLDEN
    return f"{MEMBERS}|{GOLDEN}|{_iso(session_iso)}"


def _replace(c, doc: dict) -> bool:
    try:
        c.replace_one({"_id": doc["_id"]}, doc, upsert=True)
        return True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: %s write failed: %s", doc.get("rec"), type(exc).__name__)
        return False


def read_members(c, session_iso) -> Optional[dict]:
    """The session's members doc, None = none on file. Raises on a fault."""
    return c.find_one({"_id": members_id(session_iso)})


def write_members(c, doc: dict) -> bool:
    return _replace(c, dict(doc, at=doc["built_at"]))           # the expiry reads `at`


def read_status(c) -> Optional[dict]:
    """The last run's status doc, None = no run ever. Raises on a fault."""
    return c.find_one({"_id": STATUS_ID})


def write_status(c, doc: dict) -> bool:
    return _replace(c, dict(doc, _id=STATUS_ID))


__all__ = ["COLL", "STATUS_ID", "handle", "ensure_index", "stored", "claim", "read_members", "write_members",
           "read_status", "write_status", "events"]
