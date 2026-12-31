"""Separate process for the owner-requested full-market scan. A persistent job
record prevents concurrent sweeps and keeps partial/failed coverage visible.
No cron, broker actions, streaming connection, or notification changes.
"""
from __future__ import annotations

import logging
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from . import intraday

log = logging.getLogger(__name__)
# Recovery lease; refreshed after every completed batch. A crash is not a scan.
LEASE = timedelta(minutes=15)
STATE_ID = "latest"
_BACKEND = Path(__file__).resolve().parents[1]


def collections():
    from chart_maps.gajjala.store import _coll
    state, rows = _coll("marketwide_intraday_state"), _coll("marketwide_intraday_rows")
    if state is None or rows is None:
        raise RuntimeError("Intraday scan storage unavailable")
    return state, rows


def _now():
    return datetime.now(timezone.utc)


def _stamp(dt):
    return dt.isoformat()


def start():
    state, _ = collections()
    now = _now()
    rid = uuid4().hex
    record = {"run_id": rid, "status": "running", "session": intraday.session_for(now).isoformat(),
              "as_of": _stamp(now), "heartbeat": _stamp(now), "total": 0, "done": 0,
              "coverage": {}, "counts": {}, "error": None, "finished_at": None}
    try:
        claim = state.find_one_and_update(
            {"_id": STATE_ID, "$or": [{"status": {"$ne": "running"}},
                                     {"heartbeat": {"$lt": _stamp(now - LEASE)}}]},
            {"$set": record}, upsert=True, return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:
        return status()
    if not claim or claim.get("run_id") != rid:
        return status()
    try:
        subprocess.Popen([sys.executable, "-m", "patterns.intraday_job", rid],
                         cwd=str(_BACKEND), start_new_session=True)
    except Exception:
        state.update_one({"_id": STATE_ID, "run_id": rid},
                         {"$set": {"status": "failed", "error": "Worker could not start"}})
    return status()


def status():
    state, _ = collections()
    doc = state.find_one({"_id": STATE_ID}, {"_id": 0}) or {"status": "not_run", "counts": {}, "coverage": {}}
    if doc.get("status") == "running" and doc.get("heartbeat", "") < _stamp(_now() - LEASE):
        doc["status"] = "interrupted"
        doc["error"] = "Worker heartbeat expired; partial results only"
    return doc


def run(rid: str):
    state, rows = collections()
    key = {"_id": STATE_ID, "run_id": rid, "status": "running"}
    doc = state.find_one(key)
    if not doc:
        return
    from datetime import date
    session, cutoff = date.fromisoformat(doc["session"]), datetime.fromisoformat(doc["as_of"])
    try:
        # Only this independent collection; efficient tab pagination, bounded
        # retention for historical scan results. No shared app data is touched.
        rows.create_index([("run_id", 1), ("patterns.setup", 1)])
        rows.create_index("expires_at", expireAfterSeconds=0)
        symbols = intraday.universe(session)
        state.update_one(key, {"$set": {"total": len(symbols), "heartbeat": _stamp(_now())}})
        coverage, counts, done = {}, {}, 0
        for batch in intraday.batches(symbols, session, cutoff):
            if not state.find_one(key, {"_id": 1}):
                return
            for row in batch:
                typ = row["coverage"]
                coverage[typ] = coverage.get(typ, 0) + 1
                for r in row.get("patterns", []):
                    counts[r["setup"]] = counts.get(r["setup"], 0) + 1
                if row.get("patterns"):
                    rows.replace_one({"_id": rid + ":" + row["symbol"]},
                                     {"_id": rid + ":" + row["symbol"], "run_id": rid,
                                      "expires_at": _now() + timedelta(days=30), **row}, upsert=True)
            done += len(batch)
            state.update_one(key, {"$set": {"done": done, "coverage": coverage, "counts": counts,
                                           "heartbeat": _stamp(_now())}})
        partial = any(coverage.get(x, 0) for x in ("failed", "no_prior"))
        state.update_one(key, {"$set": {"status": "partial" if partial else "complete",
                                       "finished_at": _stamp(_now())}})
    except Exception:
        log.exception("Marketwide scan failed")
        state.update_one(key, {"$set": {"status": "failed", "error": "Scan interrupted; coverage is partial"}})


def results(setup: str, offset: int, limit: int):
    meta = status()
    _, rows = collections()
    rid = meta.get("run_id")
    if not rid:
        return {**meta, "results": [], "matched": 0}
    # Group all matches across the universe; only a bounded UI page is returned.
    base = [{"$match": {"run_id": rid, "patterns.setup": setup}}, {"$unwind": "$patterns"},
            {"$match": {"patterns.setup": setup}}]
    found = list(rows.aggregate(base + [{"$replaceRoot": {"newRoot": "$patterns"}},
        {"$sort": {"rank": 1, "volume": -1, "symbol": 1}}, {"$skip": offset}, {"$limit": limit}]))
    return {**meta, "results": found, "matched": meta.get("counts", {}).get(setup, 0)}


def chart(symbol: str, rid: str):
    _, rows = collections()
    doc = rows.find_one({"_id": rid + ":" + symbol.upper(), "run_id": rid}, {"_id": 0, "charts": 1})
    return (doc or {}).get("charts", {})


if __name__ == "__main__":
    run(sys.argv[1])
