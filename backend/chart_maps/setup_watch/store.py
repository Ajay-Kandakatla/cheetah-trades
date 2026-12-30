"""🔔 The setup watch — its own storage (spec §3.4 / §3.6, 2026-12-30). The ONLY module that names the collection; every
function takes the handle `c`. Written ONLY by run.py in the pass's process; the api reads.

Two kinds of doc, told apart by `rec`: "event" (`_id` = family:date|SYM|setup|state, one insert ever, never upgraded) and
"run" (`_id` = run|date, replaced each run: the feeds' baselines and the counts). TTL on `at`.

A fault is never an empty answer: `on_file` says None, `claim` says None, `read_run` says ok False, and `setups` /
`members` / `count` raise — the caller decides. Nothing here is graded, and no other tab reads it.
"""
from __future__ import annotations

import logging
from typing import Optional

from chart_maps.gajjala import store as GS

from . import constants as WC

log = logging.getLogger("chart_maps.setup_watch.store")

_DAY_SEC = 86400
EVENT, RUN = "event", "run"


def handle():
    """The collection, or None when there is no Mongo."""
    return GS._coll(WC.COLL)


def run_id(session_iso: str) -> str:
    return f"{RUN}|{session_iso}"


def ensure_indexes(c) -> None:
    """Idempotent: TTL on `at`, (date, family). Soft-fails."""
    try:
        c.create_index([("at", 1)], expireAfterSeconds=int(WC.TTL_DAYS * _DAY_SEC))
        c.create_index([("date", 1), ("family", 1)])
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: index build failed: %s", type(exc).__name__)


def on_file(c, session_iso: str) -> Optional[dict]:
    """{event_id: {symbol, state, push, lists}} of the session. None on a read fault ({} = none on file)."""
    try:
        docs = list(c.find({"date": session_iso, "rec": EVENT}, {"symbol": 1, "state": 1, "push": 1, "lists": 1}))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: events read failed: %s", type(exc).__name__)
        return None
    return {d["_id"]: {k: d.get(k) for k in ("symbol", "state", "push", "lists")} for d in docs}


def claim(c, _id: str, doc: dict) -> Optional[bool]:
    """ONE insert-if-absent (luk.store.claim_short_alert's contract): True = THIS call inserted it; False = already on
    file; None = it did not land or is not known to have landed. Never counted, never sent on a None."""
    try:
        res = c.update_one({"_id": _id}, {"$setOnInsert": dict(doc or {}, _id=_id)}, upsert=True)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: event write failed for %s: %s", _id, type(exc).__name__)
        return None
    if getattr(res, "upserted_id", None) is not None:
        return True
    return False if getattr(res, "matched_count", 0) else None


def add_list(c, _id: str, tag: str, hhmm: str) -> None:
    """A later list of a name already on file: its tag and the time, once. Nothing else on the doc moves."""
    try:
        c.update_one({"_id": _id, f"lists.{tag}": {"$exists": False}}, {"$set": {f"lists.{tag}": hhmm}})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: list tag write failed for %s: %s", _id, type(exc).__name__)


def settle(c, _id: str, push: dict) -> None:
    """The outcome of a send, on the event that claimed it."""
    try:
        c.update_one({"_id": _id}, {"$set": {"push": dict(push or {})}})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: settle failed for %s: %s", _id, type(exc).__name__)


def read_run(c, session_iso: str) -> tuple:
    """(ok, doc | None). ok False = a read fault."""
    try:
        return True, c.find_one({"_id": run_id(session_iso)})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: run doc read failed: %s", type(exc).__name__)
        return False, None


def write_run(c, doc: dict) -> bool:
    try:
        c.replace_one({"_id": doc["_id"]}, dict(doc), upsert=True)
        return True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: run doc write failed: %s", type(exc).__name__)
        return False


# ── the view's reads (a fault raises) ────────────────────────────────────────────────────────────────────────────
def setups(c, session_iso: str) -> list:
    """Every ORH and POT event of the session."""
    return list(c.find({"date": session_iso, "rec": EVENT, "family": {"$in": ["ORH", "POT"]}}))


def members(c, session_iso: str, *, limit: Optional[int]) -> list:
    """The "new on a list" events since the open, newest first, at most `limit` (None = all)."""
    cur = c.find({"date": session_iso, "rec": EVENT, "family": "MEM", "phase": "rth"})
    if hasattr(cur, "sort") and not isinstance(cur, list):
        cur = cur.sort([("seen_at", -1), ("symbol", 1)])
        return list(cur.limit(int(limit)) if limit else cur)
    docs = sorted(cur, key=lambda d: str(d.get("symbol") or ""))
    docs.sort(key=lambda d: str(d.get("seen_at") or ""), reverse=True)
    return docs[:int(limit)] if limit else docs


def count(c, session_iso: str, family: str, phase: str) -> int:
    q = {"date": session_iso, "rec": EVENT, "family": family, "phase": phase}
    fn = getattr(c, "count_documents", None)
    return int(fn(q)) if callable(fn) else len(list(c.find(q)))
