"""🧭 Entry feed — the READ-ONLY collection layer (BUILD SPEC entry-quality 2026-12-23 §5 B1).

A COPY of the pattern of the uncommitted 🗂 setups board (`.wt-golden-cross` setups_board.py: READ_OPS :169, `_ReadLog`
:176, `_ReadColl` :197, `_ReadDb` :245, the stores read without `ensure_indexes` :292 / :303). It does NOT import the
board. Merge point (spec §8b): when the board lands, the board imports THIS module.

Every collection handle a normalizer reads is wrapped in `ReadColl`: only READ_OPS (an allow list of exact names —
`find_one_and_*` is refused) pass through. A read raise is logged in the `ReadLog` and re-raised, so the store still
softens it as it always did, but the feed can tell "failed" from "empty". A missing handle logs NO_HANDLE and raises
LookupError. Any other attribute — a write, `create_index`, `drop` — is logged in `refused` and raises PermissionError.
`ReadDb` gives a database (Stock Fessor's readers take a `db`) the same wrapper.

The feed's own writes (publish.py) never go through here.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Optional

from chart_maps.gajjala import store as GS
from chart_maps.gajjala import variant as GV
from chart_maps.luk import store as LS

READ_OPS = ("find", "find_one", "count_documents", "distinct")
NO_HANDLE = "no handle"
REFUSED_TEXT = "entry feed is read-only: {name}.{attr}"


class ReadLog:
    """One per build: `faults` [{coll, op, error, at}], `refused` [(coll, attr)], `reads` [(coll, op)]. `at` = the
    build's own clock (aware UTC)."""

    def __init__(self, now: Optional[datetime] = None):
        self.faults: list = []
        self.refused: list = []
        self.reads: list = []
        self.now = now

    def fault(self, coll: str, op: str, error: str) -> None:
        at = self.now if isinstance(self.now, datetime) else datetime.now(timezone.utc)
        self.faults.append({"coll": coll, "op": op, "error": error, "at": at.astimezone(timezone.utc)})

    def faulted(self, coll: str) -> bool:
        return any(f.get("coll") == coll for f in self.faults)


class ReadColl:
    """A collection that ONLY reads (READ_OPS). See the module docstring."""

    def __init__(self, name: str, real, log_: ReadLog):
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "_real", real)
        object.__setattr__(self, "_log", log_)

    def _call(self, op: str, fn):
        if self._real is None:
            self._log.fault(self.name, op, NO_HANDLE)
            raise LookupError(self.name)
        try:
            out = fn()
        except Exception as exc:                                    # noqa: BLE001
            self._log.fault(self.name, op, type(exc).__name__)
            raise
        self._log.reads.append((self.name, op))
        return out

    def find(self, *a, **k):
        return self._call("find", lambda: list(self._real.find(*a, **k)))   # materialized inside the try

    def find_one(self, *a, **k):
        return self._call("find_one", lambda: self._real.find_one(*a, **k))

    def count_documents(self, *a, **k):
        return self._call("count_documents", lambda: self._real.count_documents(*a, **k))

    def distinct(self, *a, **k):
        return self._call("distinct", lambda: self._real.distinct(*a, **k))

    def __getattr__(self, attr):
        if attr.startswith("__"):                                   # protocol probes (copy, pickle) are not writes
            raise AttributeError(attr)
        self._log.refused.append((self.name, attr))
        raise PermissionError(REFUSED_TEXT.format(name=self.name, attr=attr))

    def __setattr__(self, attr, value):
        self._log.refused.append((self.name, attr))
        raise PermissionError(REFUSED_TEXT.format(name=self.name, attr=attr))


class ReadDb:
    """A database behind the same wrapper: `db[name]` / `get_collection(name)` → ReadColl; no database → every op a
    NO_HANDLE fault. Anything else is refused."""

    def __init__(self, real_db, log_: ReadLog):
        object.__setattr__(self, "_real", real_db)
        object.__setattr__(self, "_log", log_)

    def __getitem__(self, name: str) -> ReadColl:
        real = None
        if self._real is not None:
            try:
                real = self._real[name]
            except Exception as exc:                                # noqa: BLE001
                self._log.fault(name, "handle", type(exc).__name__)
        return ReadColl(name, real, self._log)

    def get_collection(self, name: str) -> ReadColl:
        return self[name]

    def __getattr__(self, attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        self._log.refused.append(("db", attr))
        raise PermissionError(REFUSED_TEXT.format(name="db", attr=attr))

    def __setattr__(self, attr, value):
        self._log.refused.append(("db", attr))
        raise PermissionError(REFUSED_TEXT.format(name="db", attr=attr))


class NotGG5(ValueError):
    """The real 🚩 store handed in is not GG5's (GG1 is retired and never fed)."""


def _physical(real_store, logical: str) -> str:
    try:
        return real_store.physical(logical)
    except Exception:                                               # noqa: BLE001
        return logical


def _handle(real_store, logical: str, log_: ReadLog):
    """`real_store.coll(logical)`; a raise → a logged fault + None (the wrapper then faults every op)."""
    try:
        return real_store.coll(logical)
    except Exception as exc:                                        # noqa: BLE001
        log_.fault(_physical(real_store, logical), "handle", type(exc).__name__)
        return None


def read_store_gg(real=None, *, log: ReadLog) -> GS.GajjalaStore:
    """A GG5 store over ReadColl wrappers of every GS.ALL name (read at call time; never `ensure_indexes`). A non-GG5
    real store raises NotGG5."""
    real = real if real is not None else GS.default()
    v = getattr(real, "variant", None)
    if v is None or not GV.is_gg5(v):
        raise NotGG5(getattr(v, "key", None))
    return GS.GajjalaStore(colls={n: ReadColl(_physical(real, n), _handle(real, n, log), log) for n in GS.ALL},
                           variant=real.variant)


def read_store_luk(real=None, *, log: ReadLog) -> LS.LukStore:
    """A LukStore over ReadColl wrappers of every LS.LOGICAL name, the screens collection and both short collections
    (LS.REFUSED names stay refused — LukStore's own stubs). Never `ensure_indexes`."""
    real = real if real is not None else LS.default()
    colls = {n: ReadColl(LS.LOGICAL[n], _handle(real, n, log), log) for n in LS.LOGICAL}

    def _attr(fn, phys):
        try:
            return fn()
        except Exception as exc:                                    # noqa: BLE001
            log.fault(phys, "handle", type(exc).__name__)
            return None
    colls[LS.SCREENS_KEY] = ReadColl(LS.SCREENS, _attr(lambda: real.screens, LS.SCREENS), log)
    colls[LS.SHORT_READS_KEY] = ReadColl(LS.SHORT_READS, _attr(real.short_reads_coll, LS.SHORT_READS), log)
    colls[LS.SHORT_ALERTS_KEY] = ReadColl(LS.SHORT_ALERTS, _attr(real.short_alerts_coll, LS.SHORT_ALERTS), log)
    return LS.LukStore(colls=colls)


def read_db(real_db, *, log: ReadLog) -> ReadDb:
    """Stock Fessor's readers take a `db` — the same wrapper over it."""
    return ReadDb(real_db, log)


def snapshot(doc):
    """A deep copy of a read doc, so a normalizer can never mutate what the store handed back."""
    return copy.deepcopy(doc) if isinstance(doc, (dict, list)) else doc


__all__ = ["READ_OPS", "NO_HANDLE", "ReadLog", "ReadColl", "ReadDb", "NotGG5", "read_store_gg", "read_store_luk",
           "read_db", "snapshot"]
