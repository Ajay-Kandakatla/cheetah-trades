"""🏷 GG premarket tag — the stored state (spec tapetap §3.3, package be-pass, 2026-12-10). INFO ONLY.

Collections (names in constants.py, MINE):
  gajjala_tape_tags        _id "{date}|{SYM}" (ST.key)   one doc per (session, symbol): the 🅿️ block (pm / pm_why /
                           pm_at) + on_board / watch. NO tape state — the tape tags are read on tap. TTL on `at`.
  gajjala_tape_tags_state  _id "lease"                   the child's lease (chart_maps.gajjala.store's claim, free-only)
                           _id C.PASS_DOC_ID ("latest")  the last CLAIMED pass's counts + busy_at / busy_n (note_busy).

`MemColl` / `DryDB` are the dict-backed collections of `runner --dry-run` (writes NOTHING real).
"""
from __future__ import annotations

import copy
import logging
from datetime import datetime, timezone
from typing import Optional

from chart_maps.gajjala import store as ST

from . import constants as C

log = logging.getLogger("chart_maps.gg_tags.store")

_DAY_SEC = 86400
SERVED_FIELDS = {"symbol": 1, "pm": 1, "pm_why": 1, "pm_at": 1}
TILE_FIELDS = {"symbol": 1, "session": 1, "loaded_at": 1, "frames.1m.bars.t": 1, "frames.1m.bars.v": 1,
               "frames.1m.bars.s": 1}
# 🅿️ on 🩳 + 🅰️ + the # (spec ptag rev 2 §3.2, package be-ptag, 2026-12-13). Ajay 2026-12-13: "Add P tag to SI and
# Past A+ too.. Give a # to Ptag to if its was more than one for a stocks.."
LISTED_FIELDS = {"symbol": 1, "ctx.si_ssr.hsi_text": 1}
HISTORY_FIELDS = {"symbol": 1, "session": 1, "pm.pct": 1, "pm.volume": 1, "pm.of": 1}


def _utc(now: Optional[datetime]) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)


def _sym(s) -> str:
    return str(s or "").upper()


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
    """The name's doc of the session when absent ($setOnInsert — an existing doc is untouched). No tape state."""
    now = _utc(now)
    db[C.COLL].update_one(
        {"_id": ST.key(session_iso, sym)},
        {"$setOnInsert": {"session": session_iso, "symbol": _sym(sym), "created_at": now, "updated_at": now, "at": now}},
        upsert=True)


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
    """{SYM: doc} projected to `_id` + SERVED_FIELDS only (an old doc's `read` / hop state never leaks). ONE find.
    RAISES on a fault."""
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


def listed_today(st, session) -> list:
    """Every GG5 read doc of the session, projected to LISTED_FIELDS — ONE find {"date": iso} →
    [{"symbol": SYM, "hsi": bool}] (hsi = the STORED 🩳 words `ctx.si_ssr.hsi_text` are a non-empty string; no second 🩳
    evaluation here). RAISES on no handle / a fault."""
    c = st.coll(ST.READS) if st is not None else None
    if c is None:
        raise LookupError("no reads handle")
    iso = session.isoformat()[:10] if hasattr(session, "isoformat") else str(session)[:10]
    out = []
    for d in c.find({"date": iso}, dict(LISTED_FIELDS)):
        if not isinstance(d, dict) or not isinstance(d.get("symbol"), str) or not d["symbol"].strip():
            continue
        ctx = d.get("ctx") if isinstance(d.get("ctx"), dict) else {}
        si = ctx.get("si_ssr") if isinstance(ctx.get("si_ssr"), dict) else {}
        t = si.get("hsi_text")
        out.append({"symbol": _sym(d["symbol"].strip()), "hsi": isinstance(t, str) and bool(t.strip())})
    return out


def pm_history(db, isos, names) -> dict:
    """{SYM: {session_iso: pm dict}} of `names` over `isos` — ONE find {"_id": {"$in": [ST.key(i, s) …]}} projected to
    HISTORY_FIELDS; a doc with no dict `pm` (a `pm_why`-only doc) is skipped. No ids → {} and NO find. RAISES on a
    fault."""
    ids = [ST.key(i, s) for i in (isos or []) for s in (names or [])]
    if not ids:
        return {}
    out: dict = {}
    for d in db[C.COLL].find({"_id": {"$in": ids}}, dict(HISTORY_FIELDS)):
        if not isinstance(d, dict) or not isinstance(d.get("pm"), dict) or not isinstance(d.get("symbol"), str):
            continue
        sess = d.get("session") if isinstance(d.get("session"), str) else str(d.get("_id") or "").split("|")[0]
        if not sess:
            continue
        out.setdefault(_sym(d["symbol"]), {})[sess[:10]] = d["pm"]
    return out


def sessions_on_file(db, isos) -> list:
    """The sessions of `isos` with at least one stored tag doc, sorted — ONE
    db[C.COLL].distinct("session", {"session": {"$in": isos}}) (the session_1 index). No isos → [] and no read.
    RAISES on a fault."""
    want = sorted({str(i)[:10] for i in (isos or [])})
    if not want:
        return []
    got = db[C.COLL].distinct("session", {"session": {"$in": want}})
    return sorted({v for v in (got or []) if isinstance(v, str) and v in want})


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
    """A dict-backed collection: find / find_one / distinct / update_one / replace_one / find_one_and_update /
    create_index — the operators this package and the GG5 lease use."""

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

    def distinct(self, key, q=None) -> list:
        """The distinct values of `key` over the docs matching `q`, first seen first (2026-12-13, spec ptag F5)."""
        out: list = []
        for d in list(self.docs.values()):
            if not match(d, q or {}):
                continue
            v, present = _get(d, key)
            if present and v not in out:
                out.append(copy.deepcopy(v))
        return out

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
