"""Read-only Mongo wrapper for the research context (spec 2026-12-24 §5 frozen interface).

`ReadDb(db)[name]` (or `ReadDb(db).name`) is a collection on which ONLY `find`, `find_one`, `count_documents` and
`distinct` exist. Every other method — a write, `create_index`, `drop`, `aggregate` (a `$out` / `$merge` stage
writes), `watch`, `with_options`, a sub-collection, `database` / `client` (the raw handle) — raises `ReadOnlyError`
before anything reaches the wrapped object. On the database: collection access only; `command`, `drop_collection`,
`create_collection`, `list_collection_names` and the rest raise.

The wrapped handle is held privately and never handed back. The research context never writes Mongo.
"""
from __future__ import annotations

from typing import Any

ALLOWED_READS = ("find", "find_one", "count_documents", "distinct")

# Names on the DATABASE that are never a collection here (pymongo Database methods and attributes).
_DB_REFUSED = frozenset({
    "command", "cursor_command", "drop_collection", "create_collection", "list_collection_names", "list_collections",
    "validate_collection", "aggregate", "watch", "with_options", "get_collection", "client", "name", "codec_options",
    "read_preference", "write_concern", "read_concern", "dereference", "insert_one", "insert_many", "update_one",
    "update_many", "replace_one", "delete_one", "delete_many", "bulk_write", "create_index", "create_indexes",
    "drop", "drop_index", "drop_indexes", "find_one_and_update", "find_one_and_replace", "find_one_and_delete",
    "rename", "create_search_index", "create_search_indexes", "drop_search_index", "update_search_index",
})


class ReadOnlyError(PermissionError):
    """A write or admin call through the research context's read-only handle."""


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _wrap(result: Any) -> Any:
    """A pymongo cursor carries its raw `.collection`: hand it out only behind `ReadCursor`."""
    return ReadCursor(result) if hasattr(type(result), "collection") else result


class ReadCursor:
    """A cursor without its `.collection` (the raw, writable handle). Iteration and chaining pass through."""

    __slots__ = ("_ReadCursor__cur",)

    def __init__(self, cur: Any):
        object.__setattr__(self, "_ReadCursor__cur", cur)

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.__cur)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        close = getattr(self.__cur, "close", None)
        if callable(close):
            close()
        return False

    def __getattr__(self, attr: str):
        if _is_dunder(attr) or attr.startswith("_ReadCursor__"):
            raise AttributeError(attr)
        if attr == "collection" or attr.startswith("_"):
            raise ReadOnlyError(f"cursor.{attr} refused: research context is read-only")
        v = getattr(self.__cur, attr)
        if callable(v):
            def call(*args, **kwargs):
                return _wrap(v(*args, **kwargs))
            return call
        return _wrap(v)

    def __setattr__(self, attr, value):
        raise ReadOnlyError("cursor attributes are read-only")


class ReadColl:
    """One collection, reads only."""

    __slots__ = ("_ReadColl__c", "_ReadColl__name")

    def __init__(self, coll: Any, name: str):
        if isinstance(coll, ReadColl):
            coll = coll._ReadColl__c
        object.__setattr__(self, "_ReadColl__c", coll)
        object.__setattr__(self, "_ReadColl__name", str(name))

    @property
    def collection_name(self) -> str:
        return self.__name

    def find(self, *args, **kwargs):
        return _wrap(self.__c.find(*args, **kwargs))

    def find_one(self, *args, **kwargs):
        return self.__c.find_one(*args, **kwargs)

    def count_documents(self, *args, **kwargs):
        return self.__c.count_documents(*args, **kwargs)

    def distinct(self, *args, **kwargs):
        return self.__c.distinct(*args, **kwargs)

    def __getattr__(self, attr: str):
        if _is_dunder(attr) or attr.startswith("_ReadColl__"):
            raise AttributeError(attr)
        raise ReadOnlyError(f"{self.__name}.{attr} refused: research context is read-only "
                            f"(allowed: {', '.join(ALLOWED_READS)})")

    def __getitem__(self, key):
        raise ReadOnlyError(f"{self.__name}[{key!r}] refused: no sub-collections")

    def __setattr__(self, attr, value):
        raise ReadOnlyError(f"{self.__name}: attributes are read-only")

    def __repr__(self) -> str:
        return f"ReadColl({self.__name!r})"


class ReadDb:
    """A database handle that only hands out `ReadColl`s."""

    __slots__ = ("_ReadDb__db",)

    def __init__(self, db: Any):
        if db is None:
            raise ValueError("ReadDb needs a database handle")
        if isinstance(db, ReadDb):
            db = db._ReadDb__db
        object.__setattr__(self, "_ReadDb__db", db)

    def __getitem__(self, name: str) -> ReadColl:
        if not isinstance(name, str) or not name.strip() or name.startswith("_") or name in _DB_REFUSED:
            raise ReadOnlyError(f"collection {name!r} refused")
        return ReadColl(self.__db[name], name)

    def __getattr__(self, name: str):
        if _is_dunder(name) or name.startswith("_ReadDb__"):
            raise AttributeError(name)
        if name in _DB_REFUSED or name.startswith("_"):
            raise ReadOnlyError(f"db.{name} refused: research context is read-only")
        return self[name]

    def __setattr__(self, attr, value):
        raise ReadOnlyError("ReadDb attributes are read-only")

    def __repr__(self) -> str:
        return "ReadDb(<read-only>)"
