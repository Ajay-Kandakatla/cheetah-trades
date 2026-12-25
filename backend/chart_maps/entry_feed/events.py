"""🧭 Entry feed — the event log and its counter (BUILD SPEC entry-quality 2026-12-23 §5 B1, critique C5).

ONE event per (candidate, feed_state) transition: `_id "{candidate id}|{feed_state}"`, written with `insert_one` — a
DuplicateKey means another worker already published that transition, so concurrent publishers stay idempotent (one
event per transition, never two).

`seq` comes from a SERVER-SIDE counter: `entry_feed_state` `_id "seq"`, `find_one_and_update({$inc: {n: 1}}, upsert,
return after)`, so every event carries a distinct number. Publishers in different processes can still COMMIT out of
seq order: a `since=seq` read MAY MISS A LATE COMMIT. The lane (Phase E) therefore reads the WHOLE session's events and
dedupes on `_id` (no skip is possible); API consumers are told to re-read with overlap. A seq the counter handed out
whose insert then hit a duplicate is simply never used (gaps are allowed; order is not promised).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from . import constants as EC

log = logging.getLogger("chart_maps.entry_feed.events")

OVERLAP_TEXT = ("`since` is a seq cursor, not a commit order: publishers may commit out of seq order, so a since-read "
                "may miss a late commit — re-read with overlap, or read the whole session and dedupe on _id")
EVENT_KEYS = ("_id", "seq", "session", "strategy", "side", "candidate_id", "state", "prev_state", "published_t",
              "published_at", "candidate")


def event_id(candidate_id: str, state: str) -> str:
    return f"{candidate_id}|{state}"


def _is_dup(exc: Exception) -> bool:
    try:
        from pymongo.errors import DuplicateKeyError
        if isinstance(exc, DuplicateKeyError):
            return True
    except Exception:                                               # noqa: BLE001
        pass
    return type(exc).__name__ == "DuplicateKeyError"


def next_seq(state_coll) -> int:
    """The next server-side seq ($inc on `_id "seq"`, upsert, the document AFTER). Raises on a store fault or an
    unreadable answer — an event is never written without a seq."""
    try:
        from pymongo import ReturnDocument
        after = ReturnDocument.AFTER
    except Exception:                                               # noqa: BLE001
        after = True
    doc = state_coll.find_one_and_update({"_id": EC.SEQ_ID}, {"$inc": {"n": 1}}, upsert=True, return_document=after)
    n = (doc or {}).get("n") if isinstance(doc, dict) else None
    if isinstance(n, bool) or not isinstance(n, int):
        raise RuntimeError("entry feed: seq counter returned no number")
    return n


def insert(events_coll, doc: dict) -> bool:
    """True = THIS call wrote the event; False = already on file (DuplicateKey). Any other fault raises."""
    try:
        events_coll.insert_one(dict(doc))
        return True
    except Exception as exc:                                        # noqa: BLE001
        if _is_dup(exc):
            return False
        raise


def transitions(prev_states: dict, candidates: list) -> list:
    """The candidates whose feed state differs from the previous snapshot's (a new id counts) → [(candidate,
    prev_state)]. The insert's DuplicateKey is the real guard; this only saves a seq on an unchanged row."""
    out = []
    for c in candidates or []:
        cid, st = c.get("id"), c.get("state")
        if not cid or not st:
            continue
        prev = (prev_states or {}).get(cid)
        if prev != st:
            out.append((c, prev))
    return out


def read_session(events_coll, session, *, strategy: Optional[str] = None) -> list:
    """Every event of `session` (optionally one strategy), deduped on `_id`, in seq order — the lane's read (no skip
    possible). Raises on a read fault (the caller decides; a fault is never an empty log)."""
    q: dict = {"session": str(session)[:10]}
    if strategy:
        q["strategy"] = strategy
    seen: dict = {}
    for d in events_coll.find(q):
        if isinstance(d, dict) and d.get("_id") not in seen:
            seen[d["_id"]] = d
    return sorted(seen.values(), key=lambda d: (d.get("seq") if isinstance(d.get("seq"), int) else -1, d["_id"]))


def read_since(events_coll, since: Optional[int], *, strategy: Optional[str] = None, state: Optional[str] = None,
               limit: Optional[int] = None) -> list:
    """Events with seq > `since` (None → all), optionally one strategy / one feed state, seq order, at most `limit`.
    See OVERLAP_TEXT. Raises on a read fault."""
    q: dict = {}
    if isinstance(since, int) and not isinstance(since, bool):
        q["seq"] = {"$gt": since}
    if strategy:
        q["strategy"] = strategy
    if state:
        q["state"] = state
    rows = [d for d in events_coll.find(q) if isinstance(d, dict)]
    rows.sort(key=lambda d: (d.get("seq") if isinstance(d.get("seq"), int) else -1, str(d.get("_id"))))
    if isinstance(limit, int) and not isinstance(limit, bool) and limit >= 0:
        rows = rows[:limit]
    return rows


def _clean(d):
    """A stored doc made JSON-safe for serving: datetimes → stamps, `_id` kept, nothing else touched."""
    from . import build as B
    if isinstance(d, dict):
        return {k: (B.stamp(v) if isinstance(v, datetime) else _clean(v)) for k, v in d.items()}
    if isinstance(d, list):
        return [_clean(x) for x in d]
    return d


def read_feed(rdb, now, *, since: Optional[int] = None, strategy: Optional[str] = None, state: Optional[str] = None,
              limit: Optional[int] = None, session=None) -> dict:
    """The serve read (B5 builds its response from this). `rdb` = readonly.ReadDb over the feed's database (a write
    raises). The session's snapshots + the events after `since`, every candidate's `age_s` and `signal_ok` RECOMPUTED
    with the request's clock `now`; the publishers' status docs; each snapshot's pass block. No scan, no fetch, no
    write. Raises on a read fault (the route answers it)."""
    from . import build as B
    from . import schema as SC
    n = B.aware(now)
    iso = str(session)[:10] if session is not None else (n.astimezone(B.ET).date().isoformat() if n else None)
    q: dict = {"session": iso}
    if strategy:
        q["strategy"] = strategy
    snaps = sorted((d for d in rdb[EC.SNAPSHOT].find(q) if isinstance(d, dict)), key=lambda d: str(d.get("_id")))
    snapshot, cov = [], {}
    for s in snaps:
        cov[f"{s.get('strategy')}|{s.get('side')}"] = _clean(s.get("coverage"))
        for c in s.get("candidates") or []:
            if isinstance(c, dict) and (not state or c.get("state") == state):
                snapshot.append(B.recompute(c, now))
    evs = read_since(rdb[EC.EVENTS], since, strategy=strategy, state=state, limit=limit)
    events = []
    for e in evs:
        e2 = _clean({k: v for k, v in e.items() if k != "candidate"})
        e2["candidate"] = B.recompute(e.get("candidate"), now) if isinstance(e.get("candidate"), dict) else None
        events.append(e2)
    status = {}
    for d in rdb[EC.STATUS].find({}):
        if isinstance(d, dict) and d.get("_id") and (not strategy or d.get("_id") == strategy):
            status[str(d["_id"])] = _clean({k: v for k, v in d.items() if k != "_id"})
    return {"schema": EC.FEED_SCHEMA, "as_of": B.stamp(now), "cursor": cursor_of(evs, since), "snapshot": snapshot,
            "events": events, "status": status, "coverage": cov, "note": OVERLAP_TEXT,
            "serve_keys": list(SC.SERVE_KEYS)}


def cursor_of(rows: list, since: Optional[int]) -> Optional[int]:
    """The highest seq served (or `since` when nothing new) — the next request's `since`."""
    seqs = [d.get("seq") for d in rows or [] if isinstance(d.get("seq"), int) and not isinstance(d.get("seq"), bool)]
    return max(seqs) if seqs else since


__all__ = ["OVERLAP_TEXT", "EVENT_KEYS", "event_id", "next_seq", "insert", "transitions", "read_session",
           "read_since", "cursor_of", "read_feed"]
