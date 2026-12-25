"""🧭 Entry feed — the publisher (BUILD SPEC entry-quality 2026-12-23 §5 B1 "Snapshot + events + status").

`after_gate(strategy, store, session, now, *, cron, extra)` is the ONE call the three hooks make (B2 GG `run.py` right
after its A+ gate, B3 Luk `run.py` right after its long gate / at the end of its short step, B4 Stock Fessor `run.py`
at the end of `_run`). It:
  - returns at once, writing NOTHING, unless `constants.ENTRY_FEED_PUBLISH_ON` is True (read at call time; shipped
    False), `cron` is True, and `extra` does not say dry / on-demand (an on-open pass "never rings",
    gajjala/run.py:756; Luk `dry=dry or on_demand`);
  - reads the strategy's stores ONLY through readonly.py (any write or index call there raises);
  - stamps every row with the WALL clock at publish (`published_t`, owner_5m.dispatch_now's pattern) and its
    `publish_lag_s` = published_t − bar_close_t — the measured latency HIS CALL #12 is sized from;
  - per side: inserts one `entry_feed_events` doc per (candidate, feed_state) transition (events.py), THEN replaces
    `entry_feed_snapshot` `_id "{session}|{strategy}|{side}"` (the whole list);
  - writes `entry_feed_status` `_id "{strategy}"` {last_ok_at, last_error, last_error_at, published_n,
    last_publish_lag_s}. Luk publishes its long and short sides in two calls per pass, so the per-side values live in
    `published_n_by_side` / `last_publish_lag_s_by_side` and the two top-level numbers are built from them
    (published_n = the sum of this session's latest per-side counts; last_publish_lag_s = the largest last-measured
    per-side lag). A side with no current A+ row (lag None) never overwrites its last measured lag. A publish fault is recorded THERE (type name only) and NEVER raised: the pass doc's `errors`
    and the pass output stay byte-identical (GG5's pass doc, gajjala/run.py:865; boards read `errors`).
A critical read fault (the reads collection itself) writes NO snapshot: the last good list stays, the fault is in the
status doc. The feed writes only its own entry_feed_* collections, through its own handle (`_db()`).

The feed never applies the Pounce allow-list and never imports the lane (an AST test pins it). UNMEASURED.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Callable, Optional

from . import build as B
from . import constants as EC
from . import events as EV
from . import readonly as RO

log = logging.getLogger("chart_maps.entry_feed.publish")

WHY = ("published", "off", "not_cron", "dry", "unknown_strategy", "no_db", "error")
_INDEXED: set = set()


class CriticalRead(RuntimeError):
    """The strategy's reads collection could not be read — nothing is replaced."""


def _db():
    """The feed's OWN handle (the house Mongo accessor); None when there is no Mongo."""
    try:
        from portfolio.store import _get_db
        return _get_db()
    except Exception as exc:                                        # noqa: BLE001
        log.debug("entry feed: no mongo: %s", type(exc).__name__)
        return None


def wall_now() -> datetime:
    """The WALL clock (aware UTC) — never the pass's `now`."""
    return datetime.now(timezone.utc)


def ensure_indexes(db) -> None:
    """Idempotent, once per process per handle: TTL FEED_EVENTS_TTL_DAYS on events / snapshots `published_at`, and the
    session / seq read keys. Soft-fails (one log line)."""
    key = id(db)
    if key in _INDEXED:
        return
    try:
        ttl = int(EC.FEED_EVENTS_TTL_DAYS * EC._DAY_SEC)
        db[EC.EVENTS].create_index([("published_at", 1)], expireAfterSeconds=ttl)
        db[EC.EVENTS].create_index([("session", 1), ("seq", 1)])
        db[EC.EVENTS].create_index([("seq", 1)])
        db[EC.SNAPSHOT].create_index([("published_at", 1)], expireAfterSeconds=ttl)
        db[EC.SNAPSHOT].create_index([("session", 1)])
        _INDEXED.add(key)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("entry feed: index step failed: %s", type(exc).__name__)


def _src(strategy: str, store, log_: RO.ReadLog):
    if strategy == EC.GG:
        return RO.read_store_gg(store, log=log_)
    if strategy == EC.LUK:
        return RO.read_store_luk(store, log=log_)
    return RO.read_db(store, log=log_)


def _iso(session) -> str:
    return session.isoformat()[:10] if isinstance(session, (date, datetime)) else str(session)[:10]


def _lag(rows: list) -> Optional[float]:
    """The largest publish lag of this publish's current A+ rows (None when there is none)."""
    lags = [c.get("publish_lag_s") for c in rows if c.get("state") == "current_aplus"
            and isinstance(c.get("publish_lag_s"), (int, float))]
    return max(lags) if lags else None


def _status(db, strategy: str, fields: dict) -> None:
    try:
        db[EC.STATUS].update_one({"_id": strategy}, {"$set": dict(fields, strategy=strategy)}, upsert=True)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("entry feed: status write failed for %s: %s", strategy, type(exc).__name__)


def _status_ok(db, strategy: str, iso: str, published_t: datetime, sides: dict) -> None:
    """The success write. `sides` = {side: (n, lag)} of THIS call only; other sides keep their stored values (a Luk
    short call never clobbers the long call's count or lag). Per-side counts reset on a new session; a None lag is
    never written (the last measured lag stays). Read-then-$set of whole sub-docs (no dotted paths)."""
    try:
        prev = db[EC.STATUS].find_one({"_id": strategy}) or {}
    except Exception as exc:                                        # noqa: BLE001
        log.warning("entry feed: status read failed for %s: %s", strategy, type(exc).__name__)
        prev = {}
    prev_n = prev.get("published_n_by_side") if prev.get("session") == iso else None
    n_by = {k: v for k, v in (prev_n or {}).items() if isinstance(v, int) and not isinstance(v, bool)}
    lag_by = {k: v for k, v in (prev.get("last_publish_lag_s_by_side") or {}).items()
              if isinstance(v, (int, float)) and not isinstance(v, bool)}
    for side, (n, lag) in sides.items():
        n_by[side] = int(n)
        if isinstance(lag, (int, float)) and not isinstance(lag, bool):
            lag_by[side] = lag
    fields = {"last_ok_at": published_t, "session": iso, "published_n": sum(n_by.values()),
              "published_n_by_side": n_by, "last_publish_lag_s_by_side": lag_by}
    if lag_by:
        fields["last_publish_lag_s"] = max(lag_by.values())
    _status(db, strategy, fields)


def _publish_side(db, iso: str, strategy: str, side: str, rows: list, block: dict, published_t: datetime) -> int:
    sid = f"{iso}|{strategy}|{side}"
    prev = db[EC.SNAPSHOT].find_one({"_id": sid})
    prev_states = {c.get("id"): c.get("state") for c in ((prev or {}).get("candidates") or [])
                   if isinstance(c, dict)}
    pub = B.stamp(published_t)
    n = 0
    for c, prev_state in EV.transitions(prev_states, rows):
        eid = EV.event_id(c["id"], c["state"])
        if db[EC.EVENTS].find_one({"_id": eid}) is not None:        # already published: never spend a seq on it
            continue
        seq = EV.next_seq(db[EC.STATE])
        if EV.insert(db[EC.EVENTS], {"_id": eid, "seq": seq, "session": iso, "strategy": strategy, "side": side,
                                     "candidate_id": c["id"], "state": c["state"], "prev_state": prev_state,
                                     "published_t": pub, "published_at": published_t, "candidate": dict(c)}):
            n += 1
    db[EC.SNAPSHOT].replace_one({"_id": sid}, {
        "_id": sid, "session": iso, "strategy": strategy, "side": side, "schema": EC.FEED_SCHEMA,
        "published_t": pub, "published_at": published_t, "coverage": block, "n": len(rows),
        "candidates": rows}, upsert=True)
    return n


def after_gate(strategy: str, store, session, now: datetime, *, cron: bool, extra: Optional[dict] = None,
               db=None, wall: Optional[Callable] = None) -> dict:
    """Publish one strategy's candidates (see the module docstring). Never raises. -> {published, why, strategy, n,
    events}. `store` = the strategy's REAL store (GG5 GajjalaStore / LukStore) or, for Stock Fessor, its db; `db` =
    the feed's handle (default `_db()`); `wall` = the wall clock (default `wall_now`)."""
    out = {"published": False, "why": None, "strategy": strategy, "n": 0, "events": 0}
    extra = extra if isinstance(extra, dict) else {}
    if EC.ENTRY_FEED_PUBLISH_ON is not True:
        out["why"] = "off"
        return out
    if cron is not True:
        out["why"] = "not_cron"
        return out
    if extra.get("dry") or extra.get("on_demand"):
        out["why"] = "dry"
        return out
    if strategy not in EC.STRATEGIES:
        out["why"] = "unknown_strategy"
        return out
    handle = db if db is not None else _db()
    if handle is None:
        out["why"] = "no_db"
        return out
    try:
        published_t = (wall or wall_now)()
    except Exception:                                               # noqa: BLE001
        published_t = wall_now()
    try:
        ensure_indexes(handle)
        rlog = RO.ReadLog(now)
        built = B.build(strategy, _src(strategy, store, rlog), session, now, cron=True, extra=extra,
                        published_t=published_t, log_=rlog)
        if built.get("critical"):
            raise CriticalRead(",".join(built["critical"]))
        iso = _iso(session)
        per_side = {}
        for side, rows in built["candidates"].items():
            out["events"] += _publish_side(handle, iso, strategy, side, rows, built["coverage"].get(side) or {},
                                           published_t)
            out["n"] += len(rows)
            per_side[side] = (len(rows), _lag(rows))
        _status_ok(handle, strategy, iso, published_t, per_side)
        out.update(published=True, why="published")
    except Exception as exc:                                        # noqa: BLE001 — NEVER the pass's errors
        log.warning("entry feed: publish failed for %s: %s", strategy, type(exc).__name__)
        _status(handle, strategy, {"last_error": type(exc).__name__, "last_error_at": published_t})
        out["why"] = "error"
    return out


__all__ = ["WHY", "CriticalRead", "after_gate", "ensure_indexes", "wall_now"]
