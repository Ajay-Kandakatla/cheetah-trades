"""Daily Shortlist: the ONE module of the package that writes. One collection, one document per report, insert only.

`_id` = the report's own time in UTC. A new report never changes an old one; there is no removal, no expiry and no cap. Reads answer
(ok, value): `ok` False = the store did not answer, which is never the same as "no report". `put` never raises.
`WRITES_ON` False closes `put` before anything is read or opened, and `_write_db` refuses on its own as well.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Callable, Optional, Tuple

from pymongo.errors import DuplicateKeyError

from daily_shortlist import check
from daily_shortlist import constants as C

log = logging.getLogger("daily_shortlist.store")
_NO_TEXT = {"raw_text": 0}              # the list of reports never needs their full text


# ───────────────────────────────────────────── reading
def read_db():
    """The app's own database handle, or None when Mongo is away."""
    from sepa import prices
    coll = prices._get_mongo()
    return None if coll is None else coll.database


def _ask(read: Callable[[], Any]) -> Tuple[bool, Any]:
    try:
        return True, read()
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a message can hold a host
        log.warning("daily shortlist: read failed: %s", type(exc).__name__)
        return False, None


def latest(db) -> Tuple[bool, Optional[dict]]:
    """The newest report by its own time, or None."""
    return _ask(lambda: next(iter(db[C.COLL].find({}, sort=[("_id", -1)], limit=1)), None))


def get(db, _id: str) -> Tuple[bool, Optional[dict]]:
    return _ask(lambda: db[C.COLL].find_one({"_id": _id}))


def history(db) -> Tuple[bool, Optional[tuple]]:
    """(the newest HISTORY_LIST_MAX reports, newest first; how many are stored in all)."""
    return _ask(lambda: (list(db[C.COLL].find({}, _NO_TEXT, sort=[("_id", -1)], limit=C.HISTORY_LIST_MAX)),
                         db[C.COLL].count_documents({})))


# ───────────────────────────────────────────── writing
def _write_db():
    """The database handle for a write. Refuses while `WRITES_ON` is not True: a second lock behind `off`."""
    if C.WRITES_ON is not True:
        raise PermissionError("daily shortlist: writing is switched off")
    db = read_db()
    if db is None:
        raise RuntimeError("daily shortlist: no database")
    return db


def _said(state: str, text: str, _id: Optional[str] = None) -> dict:
    return {"state": state, "text": text, "id": _id}


def _insert(coll, doc: dict) -> bool:
    """One first write. False = a report with this time is there already, also when two sends met."""
    try:
        done = coll.update_one({"_id": doc["_id"]}, {"$setOnInsert": {k: v for k, v in doc.items() if k != "_id"}}, upsert=True)
    except DuplicateKeyError:
        return False
    return done.upserted_id is not None


def put(body: Any, now: datetime, db=None) -> dict:
    """One sent report: {"state", "text", "id"}. stored | already | conflict | off | error, or a state of `check`."""
    if C.WRITES_ON is not True:
        return _said("off", C.OFF_TEXT)
    try:
        doc = check.read_report(body, now)
        coll = (_write_db() if db is None else db)[C.COLL]
        if _insert(coll, doc):
            return _said("stored", C.STORED_TEXT, doc["_id"])
        if coll.find_one({"_id": doc["_id"]})["digest"] == doc["digest"]:
            return _said("already", C.ALREADY_TEXT, doc["_id"])
        return _said("conflict", C.CONFLICT_TEXT, doc["_id"])
    except check.Refused as no:
        return _said(no.state, no.text)
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a message can hold a host
        log.warning("daily shortlist: a report was not confirmed: %s", type(exc).__name__)
        return _said("error", C.UNCONFIRMED_TEXT)
