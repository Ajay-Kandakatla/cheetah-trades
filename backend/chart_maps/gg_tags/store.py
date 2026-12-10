"""🏷 GG tape + premarket tags — the stored state (spec tapetags §3.4, package be-pass, 2026-12-10). INFO ONLY.

Collections (names in constants.py, MINE):
  gajjala_tape_tags        _id "{date}|{SYM}" (ST.key)   one doc per (session, symbol): the hop state (cursor, carry,
                           fails, b, bursts — engine state, NEVER served) + the small served read / pm block. TTL on `at`.
  gajjala_tape_tags_state  _id "lease"                   the child's lease (chart_maps.gajjala.store's claim, free-only)
                           _id C.PASS_DOC_ID ("latest")  the last CLAIMED pass's counts + busy_at / busy_n (note_busy).

Every hop is ONE compare-and-set on `cursor` (the 🚦 qqq_flow.apply_hop shape): a bucket is written only by the hop that
moves the cursor past it, so nothing is ever counted twice. `read` / `read_at` move ONLY with the hop that reaches the
pass target. `MemColl` / `DryDB` are the dict-backed collections of `runner --dry-run` (writes NOTHING real).
"""
from __future__ import annotations

import copy
import logging
from datetime import datetime, timezone
from typing import Optional

from chart_maps.gajjala import store as ST
from orderflow import qqq_flow as QF
from orderflow import tape as TP

from . import constants as C

log = logging.getLogger("chart_maps.gg_tags.store")

_DAY_SEC = 86400
SERVED_FIELDS = {"symbol": 1, "read": 1, "read_at": 1, "cursor": 1, "fails": 1, "pm": 1, "pm_why": 1, "pm_at": 1}
LOAD_FIELDS = {"symbol": 1, "cursor": 1, "carry": 1, "fails": 1, "b": 1, "bursts": 1, "read": 1, "read_at": 1}
TILE_FIELDS = {"symbol": 1, "session": 1, "loaded_at": 1, "frames.1m.bars.t": 1, "frames.1m.bars.v": 1,
               "frames.1m.bars.s": 1}


def _utc(now: Optional[datetime]) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)


def _sym(s) -> str:
    return str(s or "").upper()


def _matched(res) -> int:
    return int(getattr(res, "matched_count", 0) or 0)


# ── indexes / docs ────────────────────────────────────────────────────────────────────────────────────────────────
def ensure_indexes(db) -> None:
    """Idempotent: TTL C.TTL_DAYS on `at`, and {session: 1}. Never raises (one log line)."""
    try:
        c = db[C.COLL]
        c.create_index([("at", 1)], expireAfterSeconds=int(C.TTL_DAYS * _DAY_SEC), name="ttl_at")
        c.create_index([("session", 1)], name="session_1")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: index step failed: %s", type(exc).__name__)


def ensure(db, session_iso: str, sym: str, now) -> None:
    """The name's doc of the session at cursor QF.TAPE_OPEN when absent ($setOnInsert — an existing doc is untouched)."""
    now = _utc(now)
    db[C.COLL].update_one(
        {"_id": ST.key(session_iso, sym)},
        {"$setOnInsert": {"session": session_iso, "symbol": _sym(sym), "created_at": now, "updated_at": now, "at": now,
                          "cursor": QF._hm_s(QF.TAPE_OPEN), "carry": None, "b": {}, "bursts": [],
                          "fails": {"n": 0, "last_at": None, "last_why": None}}},
        upsert=True)


def load(db, session_iso: str, names) -> dict:
    """{SYM: doc} — ONE `_id $in` find WITH `b` (the hop state). RAISES on a fault (the caller reads nothing)."""
    ids = [ST.key(session_iso, s) for s in names]
    if not ids:
        return {}
    out: dict = {}
    for d in db[C.COLL].find({"_id": {"$in": ids}}, dict(LOAD_FIELDS)):
        if isinstance(d, dict) and isinstance(d.get("symbol"), str):
            out[_sym(d["symbol"])] = d
    return out


def apply_hop(db, session_iso: str, sym: str, old_cursor: str, new_cursor: str, rows: dict, carry, bursts: list,
              read: Optional[dict], now) -> bool:
    """ONE compare-and-set `update_one({_id, cursor: old_cursor})`: $set cursor / carry / b.<HHMM> (the whole row) /
    updated_at / at / fails.n 0 (+ read / read_at ONLY when `read` is not None), $push bursts {$each, $slice:
    −TP.BURSTS_MAX}. False = lost (another child moved the cursor — the hop is dropped, never counted twice) or the
    store failed (one log line). Every hop starts and ends on a 5-minute edge."""
    now = _utc(now)
    sets: dict = {"cursor": QF._hm_s(new_cursor), "carry": carry, "updated_at": now, "at": now, "fails.n": 0}
    for k, row in (rows or {}).items():
        sets[f"b.{k}"] = row
    if read is not None:
        sets["read"] = read
        sets["read_at"] = now
    upd = {"$set": sets, "$push": {"bursts": {"$each": list(bursts or []), "$slice": -TP.BURSTS_MAX}}}
    try:
        res = db[C.COLL].update_one({"_id": ST.key(session_iso, sym), "cursor": QF._hm_s(old_cursor)}, upd)
        return _matched(res) == 1
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: apply %s failed: %s", sym, type(exc).__name__)
        return False


def note_fail(db, session_iso: str, sym: str, why: str, now) -> None:
    """$inc fails.n, $set fails.last_at / last_why (QF.mark_fail, qqq_flow.py:485). Never raises."""
    try:
        db[C.COLL].update_one({"_id": ST.key(session_iso, sym)},
                              {"$inc": {"fails.n": 1}, "$set": {"fails.last_at": _utc(now), "fails.last_why": str(why)}})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: note_fail %s failed: %s", sym, type(exc).__name__)


def note_busy(db, now) -> None:
    """A child that found the lease held: $set busy_at, $inc busy_n on the pass doc — the counted fields stay the last
    finished pass's. Never raises."""
    try:
        db[C.COLL_STATE].update_one({"_id": C.PASS_DOC_ID}, {"$set": {"busy_at": _utc(now)}, "$inc": {"busy_n": 1}},
                                    upsert=True)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: note_busy failed: %s", type(exc).__name__)


def set_pm(db, session_iso: str, sym: str, pm: Optional[dict], pm_why: Optional[str], flags: dict, now) -> None:
    """$set pm (and $unset pm_why), or $unset pm + $set pm_why; on_board / watch from `flags`; pm_at = now."""
    now = _utc(now)
    sets = {"pm_at": now, "updated_at": now, "on_board": bool((flags or {}).get("on_board")),
            "watch": bool((flags or {}).get("watch"))}
    if pm is not None:
        sets["pm"] = pm
        unset = {"pm_why": ""}
    else:
        sets["pm_why"] = pm_why
        unset = {"pm": ""}
    db[C.COLL].update_one({"_id": ST.key(session_iso, sym)}, {"$set": sets, "$unset": unset})


def write_pass(db, body: dict) -> None:
    """$set the pass doc's counted fields (busy_at / busy_n — note_busy's — are kept). Never raises."""
    try:
        db[C.COLL_STATE].update_one({"_id": C.PASS_DOC_ID},
                                    {"$set": {k: v for k, v in body.items() if k != "_id"}}, upsert=True)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: pass doc write failed: %s", type(exc).__name__)


def read_pass(db) -> Optional[dict]:
    """The pass doc, or None when none is on file. RAISES on a fault (the endpoint answers `error`)."""
    return db[C.COLL_STATE].find_one({"_id": C.PASS_DOC_ID})


def served(db, session_iso: str, names) -> dict:
    """{SYM: doc} projected to SERVED_FIELDS — never `b`, `carry` or `bursts`. ONE find. RAISES on a fault."""
    ids = [ST.key(session_iso, s) for s in names or []]
    if not ids:
        return {}
    out: dict = {}
    for d in db[C.COLL].find({"_id": {"$in": ids}}, dict(SERVED_FIELDS)):
        if isinstance(d, dict) and isinstance(d.get("symbol"), str):
            out[_sym(d["symbol"])] = {k: v for k, v in d.items() if k in SERVED_FIELDS or k == "_id"}
    return out


def carded_today(st, session) -> list:
    """The read docs carded on today's 🚩 board — ONE projected find {"date": iso} with WT.TAGS_READ_FIELDS (never the
    tile bars), kept by WT.on_board (the board's own card rule). RAISES on no handle / a fault."""
    from chart_maps.gajjala_watch import tags as WT
    c = st.coll(ST.READS) if st is not None else None
    if c is None:
        raise LookupError("no reads handle")
    iso = session.isoformat()[:10] if hasattr(session, "isoformat") else str(session)[:10]
    return [d for d in c.find({"date": iso}, dict(WT.TAGS_READ_FIELDS))
            if isinstance(d, dict) and isinstance(d.get("symbol"), str) and WT.on_board(d)]


def tiles_for(db, names) -> dict:
    """{_id: tile doc} of the Watch tiles of `names` — ONE projected find (only the 1-minute bars' t / v / s, session,
    loaded_at). RAISES on a fault."""
    from chart_maps.gajjala_watch import constants as WC
    if not names:
        return {}
    return {d["_id"]: d for d in db[WC.COLL_TILES].find({"_id": {"$in": list(names)}}, dict(TILE_FIELDS))
            if isinstance(d, dict) and "_id" in d}


# ── dict-backed collections for --dry-run (same interface; nothing real is written) ─────────────────────────────────
def _get(doc, path):
    cur = doc
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None, False
        cur = cur[p]
    return cur, True


def _cmp(a, b):
    if isinstance(a, datetime) and isinstance(b, datetime):
        return _utc(a), _utc(b)
    return a, b


def _match_val(v, cond, present) -> bool:
    if isinstance(cond, dict) and cond and all(str(k).startswith("$") for k in cond):
        for op, arg in cond.items():
            if op == "$in" and v not in arg:
                return False
            if op == "$ne" and v == arg:
                return False
            if op == "$exists" and bool(present) != bool(arg):
                return False
            if op in ("$lte", "$gte"):
                if v is None:
                    return False
                a, b = _cmp(v, arg)
                if (op == "$lte" and not a <= b) or (op == "$gte" and not a >= b):
                    return False
        return True
    return v == cond


def match(doc, q) -> bool:
    for k, cond in (q or {}).items():
        if k == "$or":
            if not any(match(doc, sub) for sub in cond):
                return False
        elif k == "$and":
            if not all(match(doc, sub) for sub in cond):
                return False
        else:
            v, present = _get(doc, k)
            if not _match_val(v, cond, present):
                return False
    return True


def _set_path(doc, path, value):
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = copy.deepcopy(value)


def _unset_path(doc, path):
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        cur = cur.get(p) if isinstance(cur, dict) else None
        if cur is None:
            return
    if isinstance(cur, dict):
        cur.pop(parts[-1], None)


def _project(doc, proj):
    if not proj:
        return copy.deepcopy(doc)
    out = {"_id": doc.get("_id")}
    for path in proj:
        top = path.split(".")[0]
        if top in doc:
            out[top] = copy.deepcopy(doc[top])
    return out


class _Res:
    def __init__(self, matched=0, upserted_id=None):
        self.matched_count = matched
        self.modified_count = matched
        self.upserted_id = upserted_id


class MemColl:
    """A dict-backed collection: find / find_one / update_one / replace_one / find_one_and_update / create_index — the
    operators this package and the GG5 lease use."""

    def __init__(self):
        self.docs: dict = {}
        self.indexes: list = []

    def find(self, q=None, projection=None):
        return [_project(d, projection) for d in list(self.docs.values()) if match(d, q or {})]

    def find_one(self, q=None, projection=None):
        for d in list(self.docs.values()):
            if match(d, q or {}):
                return _project(d, projection)
        return None

    @staticmethod
    def _apply(doc, upd, inserting):
        for op, fields in upd.items():
            if op == "$set" or (op == "$setOnInsert" and inserting):
                for k, v in fields.items():
                    _set_path(doc, k, v)
            elif op == "$setOnInsert":
                continue
            elif op == "$inc":
                for k, v in fields.items():
                    cur, _ = _get(doc, k)
                    _set_path(doc, k, (cur or 0) + v)
            elif op == "$unset":
                for k in fields:
                    _unset_path(doc, k)
            elif op == "$push":
                for k, spec in fields.items():
                    cur, _ = _get(doc, k)
                    arr = list(cur or [])
                    if isinstance(spec, dict) and "$each" in spec:
                        arr.extend(copy.deepcopy(list(spec["$each"])))
                        sl = spec.get("$slice")
                        if isinstance(sl, int):
                            arr = arr[sl:] if sl < 0 else arr[:sl]
                    else:
                        arr.append(copy.deepcopy(spec))
                    _set_path(doc, k, arr)
            else:
                raise NotImplementedError(op)

    def update_one(self, q, upd, upsert=False):
        for d in self.docs.values():
            if match(d, q):
                self._apply(d, upd, False)
                return _Res(matched=1)
        if not upsert:
            return _Res()
        new = {k: v for k, v in q.items() if not k.startswith("$") and not isinstance(v, dict)}
        self._apply(new, upd, True)
        self.docs[new["_id"]] = new
        return _Res(upserted_id=new["_id"])

    def replace_one(self, q, doc, upsert=False):
        self.docs[q["_id"]] = copy.deepcopy(dict(doc, _id=q["_id"]))
        return _Res(matched=1)

    def find_one_and_update(self, q, upd, upsert=False):
        for d in self.docs.values():
            if match(d, q):
                before = copy.deepcopy(d)
                self._apply(d, upd, False)
                return before
        if upsert:
            if q.get("_id") in self.docs:
                from pymongo.errors import DuplicateKeyError
                raise DuplicateKeyError("dup")
            new = {"_id": q["_id"]}
            self._apply(new, upd, True)
            self.docs[new["_id"]] = new
        return None

    def create_index(self, spec, **kw):
        self.indexes.append((tuple(spec), kw))
        return kw.get("name")


class ReadOnlyColl:
    """A real collection read through; every write RAISES (the dry run writes nothing real)."""

    def __init__(self, coll):
        self._c = coll

    def find(self, *a, **k):
        return self._c.find(*a, **k)

    def find_one(self, *a, **k):
        return self._c.find_one(*a, **k)

    def __getattr__(self, name):
        if name.startswith(("update", "insert", "replace", "delete", "find_one_and", "bulk", "create", "drop")):
            def refuse(*a, **k):
                raise PermissionError(f"dry run: {name} refused")
            return refuse
        return getattr(self._c, name)


class DryDB:
    """`db[name]`: the package's own two collections → MemColl (kept across --passes); any other name → the real
    collection READ-ONLY (no real db → an empty MemColl)."""

    def __init__(self, real=None):
        self.real = real
        self.mem: dict = {}

    def __getitem__(self, name):
        if name in (C.COLL, C.COLL_STATE) or self.real is None:
            if name not in self.mem:
                self.mem[name] = MemColl()
            return self.mem[name]
        return ReadOnlyColl(self.real[name])
