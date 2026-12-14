"""🎓 Stock Fessor — the stored state (SPEC stockfessor rev 5 §3.4 `store.py`, WP-3 sf-pass, 2026-12-13). SHADOW ONLY.

Three collections of its own (names MINE):
  stockfessor_days   _id "{session}|{SYM}" (ST.key)  one doc per (day-2 session, runner): the nightly row, the day-1 facts,
                     the hold readings, `qualifies`, the float + `float_state` (2026-12-14 float filter: "ok" = the
                     filter's read answered, "fault" = it raised — run.FLOAT_STATES), the read, both walks, the tile
                     and the shadow ring. TTL on `updated_at`, SFR.SF_DAYS_TTL_DAYS (an older 🏁 row carries no
                     🎓 — Q15).
  stockfessor_pass   one doc per non-dry pass that held the lease (PASS_KEYS) — the board's read state [D5]. TTL on `at`,
                     the same SFR.SF_DAYS_TTL_DAYS.
  stockfessor_state  the lease doc only — ST.GajjalaStore(colls={ST.STATE: db[COLL_STATE]}) + ST.LEASE_ON_DEMAND (the
                     free-only claim; the gg_tags pattern). Never a GG collection.

`qualifying` is THE read behind every 🎓 tag (tagging.py); `days_for` / `last_pass` are the board's reads. Readers answer
None / (False, None) on a fault — never an empty list that would read as "no runner". Nothing here rings a phone.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Optional

from chart_maps.gajjala import store as ST
from chart_maps.stockfessor import rules as SFR

log = logging.getLogger("chart_maps.stockfessor.store")

COLL_DAYS = "stockfessor_days"
COLL_PASS = "stockfessor_pass"
COLL_STATE = "stockfessor_state"
DAY_KEYS = ("_id", "session", "symbol", "day1", "run", "facts", "holds", "qualifies", "float", "float_state", "split",
            "why", "read", "walks", "spx", "tile", "ring", "updated_at", "v")
PASS_KEYS = ("_id", "at", "session", "day1", "state", "n_runners", "n_held", "names", "over_limit", "facts", "bars",
             "states", "graded", "faults", "wall_s")
PASS_STATES = ("ok", "no_list", "list_fault", "budget_cut")       # APPEND only [D5, rev 5]
QUAL_FIELDS = ("session", "symbol", "qualifies", "read", "facts.pdh")

_DAY_SEC = 86400


def _utc(now: Optional[datetime]) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)


def _iso(d) -> str:
    return d.isoformat()[:10] if isinstance(d, (date, datetime)) else str(d)[:10]


def _sym(s) -> str:
    return str(s or "").strip().upper()


def day_id(session, sym) -> str:
    """`"{session}|{SYM}"` — ST.key, the house per-session doc id."""
    return ST.key(_iso(session), _sym(sym))


def _db(db):
    if db is not None:
        return db
    from portfolio.store import _get_db
    return _get_db()


# ── indexes ─────────────────────────────────────────────────────────────────────────────────────────────────────
def ensure_indexes(db) -> None:
    """Idempotent: TTL SFR.SF_DAYS_TTL_DAYS on the day docs' `updated_at` and the pass docs' `at`, plus {session: 1} on
    both (the board's reads). Never raises (one log line, type name only)."""
    ttl = int(SFR.SF_DAYS_TTL_DAYS * _DAY_SEC)
    try:
        d = db[COLL_DAYS]
        d.create_index([("updated_at", 1)], expireAfterSeconds=ttl, name="ttl_updated_at")
        d.create_index([("session", 1)], name="session_1")
        p = db[COLL_PASS]
        p.create_index([("at", 1)], expireAfterSeconds=ttl, name="ttl_at")
        p.create_index([("session", 1), ("at", -1)], name="session_at")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: index step failed: %s", type(exc).__name__)


# ── readers ─────────────────────────────────────────────────────────────────────────────────────────────────────
def days_for(session, names=None, *, db=None) -> Optional[list]:
    """The day docs of `session` (optionally only `names`) — ONE find projected to DAY_KEYS. A fault (no handle
    included) → None, never []."""
    try:
        h = _db(db)
        if h is None:
            return None
        q: dict = {"session": _iso(session)}
        if names is not None:
            q["symbol"] = {"$in": sorted({_sym(s) for s in names if _sym(s)})}
        return [d for d in h[COLL_DAYS].find(q, {k: 1 for k in DAY_KEYS}) if isinstance(d, dict)]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: day docs unavailable: %s", type(exc).__name__)
        return None


def days_in(sessions, *, db=None) -> Optional[list]:
    """The day docs of several sessions (the 🏁 grade catch-up) — ONE find {session: {$in}} projected to DAY_KEYS.
    No sessions → [] and NO read. A fault → None."""
    isos = sorted({_iso(s) for s in sessions or ()})
    if not isos:
        return []
    try:
        h = _db(db)
        if h is None:
            return None
        return [d for d in h[COLL_DAYS].find({"session": {"$in": isos}}, {k: 1 for k in DAY_KEYS})
                if isinstance(d, dict)]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: catch-up docs unavailable: %s", type(exc).__name__)
        return None


def qualifying(pairs, *, db=None) -> Optional[dict]:
    """{(session_iso, SYM): doc} for the day docs of `pairs` with `qualifies` True — ONE find on `_id $in`, projected to
    QUAL_FIELDS. Empty pairs → {} and NO read. A fault → None. THE read behind every 🎓 tag."""
    ids = []
    for p in pairs or ():
        if isinstance(p, (tuple, list)) and len(p) == 2 and _sym(p[1]) and str(p[0] or "").strip():
            i = day_id(p[0], p[1])
            if i not in ids:
                ids.append(i)
    if not ids:
        return {}
    try:
        h = _db(db)
        if h is None:
            return None
        out: dict = {}
        for d in h[COLL_DAYS].find({"_id": {"$in": ids}, "qualifies": True}, {k: 1 for k in QUAL_FIELDS}):
            if not isinstance(d, dict) or d.get("qualifies") is not True:
                continue
            s, sym = d.get("session"), d.get("symbol")
            if not isinstance(s, str) or not isinstance(sym, str):
                s, _, sym = str(d.get("_id") or "").partition("|")
            if s and sym:
                out[(s[:10], _sym(sym))] = d
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: qualifying read failed: %s", type(exc).__name__)
        return None


def last_pass(session, *, db=None) -> tuple:
    """(True, the newest pass doc of `session` | None) — ONE find_one sorted on `at` descending; (False, None) on a
    fault [D5]."""
    try:
        h = _db(db)
        if h is None:
            return False, None
        doc = h[COLL_PASS].find_one({"session": _iso(session)}, sort=[("at", -1)])
        return True, doc if isinstance(doc, dict) else None
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: pass doc unavailable: %s", type(exc).__name__)
        return False, None


# ── writers (run.py only; a dry pass never calls them) ──────────────────────────────────────────────────────────
def write_day(db, doc) -> None:
    """$set the doc's DAY_KEYS (upsert on `_id`). `ring` is never written here — only `ring_once`. A key outside
    DAY_KEYS → ValueError (nothing written). RAISES on a write fault (the pass lists it)."""
    extra = sorted(k for k in doc if k not in DAY_KEYS)
    if extra:
        raise ValueError(f"stockfessor day doc keys outside DAY_KEYS: {extra}")
    _id = doc.get("_id") or day_id(doc.get("session"), doc.get("symbol"))
    sets = {k: v for k, v in doc.items() if k not in ("_id", "ring")}
    db[COLL_DAYS].update_one({"_id": _id}, {"$set": sets}, upsert=True)


def write_pass(db, doc) -> None:
    """Insert ONE pass doc (PASS_KEYS only; a key outside → ValueError). RAISES on a write fault."""
    extra = sorted(k for k in doc if k not in PASS_KEYS)
    if extra:
        raise ValueError(f"stockfessor pass doc keys outside PASS_KEYS: {extra}")
    db[COLL_PASS].insert_one(dict(doc))


def ring_once(db, session, sym, ring) -> bool:
    """Set the day doc's shadow `ring` ONLY when it has none — one update_one filtered on `ring $exists false`, no
    upsert (the day doc is written first). True when this call wrote it; an existing ring is never overwritten. The
    ring is NEVER sent (SFR.SF_PUSH_MODE "shadow")."""
    res = db[COLL_DAYS].update_one({"_id": day_id(session, sym), "ring": {"$exists": False}}, {"$set": {"ring": ring}})
    return int(getattr(res, "modified_count", 0) or 0) > 0


def lease(db):
    """The pass lease store: ST.GajjalaStore over COLL_STATE only — the caller claims with
    `.claim_lease(now, ST.LEASE_ON_DEMAND)` (free-only, no cron gap; the gg_tags pattern) and releases with the token."""
    return ST.GajjalaStore(colls={ST.STATE: db[COLL_STATE]})
