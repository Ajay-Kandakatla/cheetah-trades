"""Shared fakes for the research-context tests (spec 2026-12-24 WP-1). No Mongo, no network, no key.

  * `FakeColl` / `FakeDb`: in-memory collections. Reads support equality, dotted keys and $gt/$gte/$lt/$lte/$in/$nin/
    $ne/$exists; `find` returns a `FakeCursor` (sort / limit / skip). EVERY write or admin method is RECORDED in
    `.writes` (and on the db) and changes nothing, so a test can assert that nothing tried to write.
  * `market_days`, `daily_frame`, `meta`: daily bars in the `sepa.prices.cached_frame_meta` shape
    ({"frame": df indexed by the stored stamp, "cached_at": epoch s}).
  * `et_dt`, `et_epoch`, `utc_dt`: clocks.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable, List, Optional, Sequence
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")

WRITE_METHODS = (
    "insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
    "bulk_write", "create_index", "create_indexes", "drop", "drop_index", "drop_indexes", "find_one_and_update",
    "find_one_and_replace", "find_one_and_delete", "aggregate", "rename", "watch",
)
DB_WRITE_METHODS = ("command", "drop_collection", "create_collection")

_MISSING = object()


def _get(doc: dict, dotted: str) -> Any:
    cur: Any = doc
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return _MISSING
    return cur


def _match_one(v: Any, cond: Any) -> bool:
    if isinstance(cond, dict) and cond and all(str(k).startswith("$") for k in cond):
        for op, arg in cond.items():
            if op == "$exists":
                if bool(arg) != (v is not _MISSING):
                    return False
            elif op == "$ne":
                if v is not _MISSING and v == arg:
                    return False
            elif op == "$in":
                if v is _MISSING or v not in arg:
                    return False
            elif op == "$nin":
                if v is not _MISSING and v in arg:
                    return False
            elif op in ("$gt", "$gte", "$lt", "$lte"):
                if v is _MISSING or v is None:
                    return False
                try:
                    ok = {"$gt": v > arg, "$gte": v >= arg, "$lt": v < arg, "$lte": v <= arg}[op]
                except TypeError:
                    return False
                if not ok:
                    return False
            else:
                raise NotImplementedError(f"FakeColl: operator {op}")
        return True
    return v is not _MISSING and v == cond


def matches(doc: dict, flt: Optional[dict]) -> bool:
    for k, cond in (flt or {}).items():
        if k == "$and":
            if not all(matches(doc, f) for f in cond):
                return False
        elif k == "$or":
            if not any(matches(doc, f) for f in cond):
                return False
        elif not _match_one(_get(doc, k), cond):
            return False
    return True


def _project(doc: dict, projection: Optional[dict]) -> dict:
    if not projection:
        return dict(doc)
    incl = [k for k, v in projection.items() if v and k != "_id"]
    if incl:
        out = {k: doc[k] for k in incl if k in doc}
        if projection.get("_id", 1) and "_id" in doc:
            out["_id"] = doc["_id"]
        return out
    return {k: v for k, v in doc.items() if projection.get(k, 1)}


class FakeCursor:
    def __init__(self, docs: List[dict]):
        self._docs = list(docs)
        self._i = 0

    def sort(self, key, direction: int = 1):
        keys = key if isinstance(key, list) else [(key, direction)]
        for k, d in reversed(keys):
            self._docs.sort(key=lambda x: (_get(x, k) is _MISSING, _get(x, k)), reverse=(d < 0))
        return self

    def limit(self, n: int):
        if n:
            self._docs = self._docs[:n]
        return self

    def skip(self, n: int):
        self._docs = self._docs[n:]
        return self

    def __iter__(self):
        return self

    def __next__(self):
        if self._i >= len(self._docs):
            raise StopIteration
        self._i += 1
        return dict(self._docs[self._i - 1])

    def close(self):
        self._i = len(self._docs)


class FakeColl:
    def __init__(self, docs: Optional[Iterable[dict]] = None, name: str = "coll", db: Optional["FakeDb"] = None):
        self.docs = [dict(d) for d in (docs or [])]
        self.name = name
        self.writes: list = []
        self.reads = 0
        self._db = db

    def find(self, flt: Optional[dict] = None, projection: Optional[dict] = None, **kw):
        self.reads += 1
        out = [_project(d, projection) for d in self.docs if matches(d, flt)]
        cur = FakeCursor(out)
        if kw.get("sort"):
            cur.sort(kw["sort"])
        if kw.get("limit"):
            cur.limit(kw["limit"])
        return cur

    def find_one(self, flt: Optional[dict] = None, projection: Optional[dict] = None, **kw):
        for d in self.find(flt, projection, **kw):
            return d
        return None

    def count_documents(self, flt: Optional[dict] = None, **kw) -> int:
        self.reads += 1
        return sum(1 for d in self.docs if matches(d, flt))

    def distinct(self, key: str, flt: Optional[dict] = None, **kw) -> list:
        self.reads += 1
        seen: list = []
        for d in self.docs:
            if matches(d, flt):
                v = _get(d, key)
                vals = v if isinstance(v, list) else [v]
                for x in vals:
                    if x is not _MISSING and x not in seen:
                        seen.append(x)
        return seen

    def __getattr__(self, attr: str):
        if attr in WRITE_METHODS:
            def rec(*args, **kwargs):
                self.writes.append((attr, args, kwargs))
                if self._db is not None:
                    self._db.writes.append((self.name, attr))
                return None
            return rec
        raise AttributeError(attr)


class FakeDb:
    def __init__(self, collections: Optional[dict] = None):
        self.writes: list = []
        self._colls = {k: FakeColl(v, name=k, db=self) for k, v in (collections or {}).items()}

    def __getitem__(self, name: str) -> FakeColl:
        if name not in self._colls:
            self._colls[name] = FakeColl([], name=name, db=self)
        return self._colls[name]

    def __getattr__(self, attr: str):
        if attr.startswith("_"):
            raise AttributeError(attr)
        if attr in DB_WRITE_METHODS:
            def rec(*args, **kwargs):
                self.writes.append(("<db>", attr))
                return None
            return rec
        return self[attr]

    def total_writes(self) -> int:
        """Every recorded write or admin call (a collection's writes are mirrored here)."""
        return len(self.writes)


# ── clocks ────────────────────────────────────────────────────────────────────────────────────────────────────────
def et_dt(y: int, mo: int, d: int, h: int = 0, mi: int = 0, s: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=ET)


def et_epoch(y: int, mo: int, d: int, h: int = 0, mi: int = 0, s: int = 0) -> float:
    return et_dt(y, mo, d, h, mi, s).timestamp()


def utc_dt(y: int, mo: int, d: int, h: int = 0, mi: int = 0, s: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc)


# ── daily bars ────────────────────────────────────────────────────────────────────────────────────────────────────
def market_days(end: date, n: int) -> List[date]:
    """The `n` sessions ending at `end` (inclusive), oldest first, by the app's calendar."""
    from catalysts.medical.reaction import is_market_day
    out: List[date] = []
    d = end
    while len(out) < n:
        if is_market_day(d):
            out.append(d)
        d -= timedelta(days=1)
    return list(reversed(out))


def daily_frame(days: Sequence[date], closes: Optional[Sequence[float]] = None, *, stamp_hour: int = 2,
                volumes: Optional[Sequence[float]] = None, tz: Optional[str] = None) -> pd.DataFrame:
    """Daily bars stamped `stamp_hour`:00 on each day (naive unless `tz`), columns open high low close volume."""
    closes = list(closes) if closes is not None else [10.0 + i * 0.1 for i in range(len(days))]
    volumes = list(volumes) if volumes is not None else [1_000_000.0] * len(days)
    if len(closes) != len(days) or len(volumes) != len(days):
        raise ValueError("days, closes and volumes must have equal lengths")
    idx = pd.DatetimeIndex([pd.Timestamp(datetime(d.year, d.month, d.day, stamp_hour)) for d in days])
    if tz:
        idx = idx.tz_localize(tz)
    return pd.DataFrame({
        "open": closes, "high": [c * 1.01 for c in closes], "low": [c * 0.99 for c in closes],
        "close": closes, "volume": volumes,
    }, index=idx)


def meta(frame: Optional[pd.DataFrame], cached_at: Any) -> dict:
    """`sepa.prices.cached_frame_meta` shape."""
    return {"frame": frame, "cached_at": cached_at}
