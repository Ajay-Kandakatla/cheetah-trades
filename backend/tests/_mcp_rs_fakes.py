"""🔌 In-memory fakes for the read-only MCP tests (BUILD SPEC mcp 2026-12-24 §4.8). No Mongo, no mongomock.

`FakeClient` / `FakeDb` / `RecColl` stand in for pymongo: `RecColl` is the house `tests.test_gajjala_store.FakeColl`
(the query matcher every store test uses) that also COUNTS every write-shaped call that reaches it — through the
read-only wrappers that count must stay 0. The fixture loaders copy the docs of the existing board fixtures
(tests/test_gajjala_tab.py, tests/test_luk_tab.py, tests/test_luk_tab_shorts_2026_12_22.py) into their PHYSICAL
collection names, so the real builders read them through `mcp_rs.db.ReadDb` exactly as they would read Mongo.
"""
from __future__ import annotations

import contextlib
import copy
from datetime import datetime, timezone

from tests.test_gajjala_store import FakeColl, _get, match

WRITE_NAMES = ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
               "create_index", "create_indexes", "drop", "drop_index", "drop_indexes", "bulk_write", "rename",
               "find_one_and_update", "find_one_and_replace", "find_one_and_delete")


_TYPE_RANK = ((type(None), 0), (bool, 8), ((int, float), 1), (str, 2), (dict, 3), (list, 4), (datetime, 9))


def _sort_key(v, present: bool):
    if not present or v is None:
        return (0, 0)
    for types_, rank in _TYPE_RANK:
        if isinstance(v, types_):
            if isinstance(v, datetime):
                return (rank, v if v.tzinfo else v.replace(tzinfo=timezone.utc))
            if isinstance(v, (dict, list)):
                return (rank, repr(v))
            return (rank, v)
    return (10, repr(v))


def _norm_sort(sort) -> list:
    if sort is None:
        return []
    if isinstance(sort, str):
        return [(sort, 1)]
    if isinstance(sort, tuple) and len(sort) == 2 and isinstance(sort[0], str) and isinstance(sort[1], int):
        return [sort]
    out = []
    for item in sort:
        if isinstance(item, str):
            out.append((item, 1))
        else:
            key, direction = item
            if direction not in (1, -1):
                raise ValueError(f"sort direction must be 1 or -1, got {direction!r}")
            out.append((key, direction))
    return out


def sort_docs(rows: list, sort) -> list:
    """Stable multi-key sort in Mongo's order (the last key first, then each earlier key)."""
    rows = list(rows)
    for key, direction in reversed(_norm_sort(sort)):
        rows.sort(key=lambda d, k=key: _sort_key(*_get(d, k)), reverse=direction == -1)
    return rows


class RecColl(FakeColl):
    """FakeColl + count_documents + a counter of every write-shaped call that reaches the fake."""

    def __init__(self, docs=None, fail=False):
        super().__init__(docs, fail=fail)
        self.write_calls: list = []
        self.read_calls: list = []

    def find(self, q=None, projection=None, sort=None, limit=0):
        """pymongo's keyword shape (spec v2 §6 frozen interface, C28): `sort` = a key, a (key, dir) pair or a list of
        them (Mongo's order: missing / None first ascending, then by type, then value); `limit` 0 = all, negative =
        its absolute value (pymongo). The projection is ignored, as FakeColl always did."""
        self.read_calls.append("find")
        rows = super().find(q, projection)
        rows = sort_docs(rows, sort)
        n = abs(int(limit or 0))
        return rows[:n] if n else rows

    def find_one(self, q=None, projection=None, sort=None):
        self.read_calls.append("find_one")
        if sort is None:
            return super().find_one(q, projection)
        rows = sort_docs(super().find(q, projection), sort)
        return rows[0] if rows else None

    def count_documents(self, q=None, **kw):
        self._guard()
        self.read_calls.append("count_documents")
        return sum(1 for d in self.docs.values() if match(d, q or {}))

    def distinct(self, field, *a, **k):
        self.read_calls.append("distinct")
        return super().distinct(field)

    def __getattribute__(self, name):
        if name in WRITE_NAMES:
            object.__getattribute__(self, "write_calls").append(name)
        return object.__getattribute__(self, name)

    def insert_one(self, doc, *a, **k):
        self.docs[doc.get("_id", len(self.docs))] = copy.deepcopy(doc)

    def drop(self, *a, **k):
        self.docs.clear()


class FakeDb:
    """`db[name]` → a RecColl, created empty on first access (like Mongo)."""

    def __init__(self, colls=None, fail_names=()):
        self.colls: dict = dict(colls or {})
        self.fail_names = set(fail_names)

    def __getitem__(self, name):
        if name not in self.colls:
            self.colls[name] = RecColl(fail=name in self.fail_names)
        return self.colls[name]

    def get_collection(self, name):
        return self[name]

    def list_collection_names(self):
        return sorted(n for n, c in self.colls.items() if c.docs)

    def write_calls(self) -> list:
        return [(n, w) for n, c in self.colls.items() for w in c.write_calls]


class _Admin:
    def __init__(self, client):
        self.client = client

    def command(self, name, *a, **k):
        self.client.commands.append(name)
        if self.client.ping_error is not None:
            raise self.client.ping_error
        return {"ok": 1.0}


class FakeClient:
    def __init__(self, url, *, db=None, ping_error=None, **kw):
        self.url = url
        self.kw = kw
        self.commands: list = []
        self.ping_error = ping_error
        self.db = db if db is not None else FakeDb()
        self.db_names: list = []
        self.admin = _Admin(self)

    def __getitem__(self, name):
        self.db_names.append(name)
        return self.db


class Factory:
    """The Accessor's `factory=` seam: records each construction (url, kwargs) and hands back ONE FakeClient."""

    def __init__(self, db=None, ping_error=None, raise_on_make=None):
        self.db = db if db is not None else FakeDb()
        self.ping_error = ping_error
        self.raise_on_make = raise_on_make
        self.made: list = []
        self.client = None

    def __call__(self, url, **kw):
        self.made.append((url, dict(kw)))
        if self.raise_on_make is not None:
            raise self.raise_on_make
        if self.client is None:
            self.client = FakeClient(url, db=self.db, ping_error=self.ping_error, **kw)
        return self.client


# ── the fixture boards (one market day: the Luk fixture's 2026-11-03, 10:12 ET) ──────────────────────────────────
def luk_now() -> datetime:
    from tests import test_luk_tab as TL
    return TL.NOW


def gg_docs(sub_reads=None) -> dict:
    """{physical name: [docs]} of a 🚩 GG5 board on the Luk fixture day: two bull-flag cards (AAA aplus, BBB forming)."""
    from chart_maps.gajjala import store as GS
    from tests import test_gajjala_tab as TG
    from tests import test_luk_tab as TL
    day, now = TL.S, TL.NOW
    reads = sub_reads if sub_reads is not None else [
        TG.read_doc("AAA", {"bull_flag": TG.R("bull_flag", "aplus", entry_bar_t=f"{day.isoformat()} 09:55")},
                    day=day, updated_at=now, at=now),
        TG.read_doc("BBB", {"bull_flag": TG.R("bull_flag", "forming")}, day=day, updated_at=now, at=now)]
    scans = []
    for d in reads:
        s = TG.scan_doc(d["symbol"], day=day)
        s.update(first_qualified_at=now, last_qualified_at=now, at=now)
        scans.append(s)
    return {GS.READS: reads, GS.SCAN: scans, GS.PASSES: [TG.latest(at=now, day=day)]}


def luk_docs(*, shorts=True) -> dict:
    """{physical name: [docs]} of the 🥇 Luk fixture board (tests/test_luk_tab.fixture_store) + its short reads."""
    from chart_maps.luk import store as LS
    from tests import test_luk_tab as TL
    st = TL.fixture_store()
    out = {}
    for n, phys in LS.LOGICAL.items():
        c = st._injected.get(n)
        out[phys] = list(getattr(c, "docs", {}).values())
    out[LS.SCREENS] = list(st._screens.docs.values())
    if shorts:                                  # the shorts fixture's pass doc (carries the `shorts` block) + reads
        from chart_maps.gajjala import store as GS
        from tests import test_luk_tab_shorts_2026_12_22 as TS
        st2 = TS._store()
        out[LS.PASSES] = list(st2._injected[GS.PASSES].docs.values())
        out[LS.SHORT_READS] = TS._short_reads()
    return out


def fake_db(*parts, fail_names=()) -> FakeDb:
    db = FakeDb(fail_names=fail_names)
    for part in parts:
        for name, docs in part.items():
            coll = db[name]
            for d in docs:
                coll.docs[d["_id"]] = copy.deepcopy(d)
    return db


def board_db(**kw) -> FakeDb:
    """Both fixture boards in ONE fake database."""
    return fake_db(gg_docs(), luk_docs(), **kw)


def utc(y, mo, d, h, mi) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


@contextlib.contextmanager
def runtime(db=None, *, factory=None, guards=True, clock=None, **rt_kw):
    """The tools' process state for ONE test: an Accessor over `factory` (default: a Factory over `db`, default
    board_db()), the process guards installed (and undone), the runtime set (and put back). Yields (factory, acc)."""
    import sys
    import pymongo
    from mcp_rs import db as D
    from mcp_rs import tools as T
    fac = factory if factory is not None else Factory(db=db if db is not None else board_db())
    acc = D.Accessor(factory=fac)
    had = {k: sys.modules.get(k) for k in ("portfolio", "portfolio.store")}
    ps_prior = ((had["portfolio.store"].__dict__.get("_db"), had["portfolio.store"].__dict__.get("_disabled"))
                if had["portfolio.store"] is not None else None)
    real_mc = pymongo.MongoClient
    g = D.install_process_guards(acc) if guards else None
    prev = T.set_runtime(T.Runtime(acc=acc, clock=clock or luk_now, **rt_kw))
    try:
        yield fac, acc
    finally:
        T.set_runtime(prev)
        if g is not None:
            g.undo()
        pymongo.MongoClient = real_mc
        for k, v in had.items():
            if v is not None:
                sys.modules[k] = v
        if ps_prior is not None:
            had["portfolio.store"].__dict__["_db"], had["portfolio.store"].__dict__["_disabled"] = ps_prior


def walk_keys(o):
    """Every (key, value) pair of a nested payload."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield k, v
            yield from walk_keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk_keys(v)
