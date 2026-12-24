"""🔌 The read-only Mongo accessor of the MCP (BUILD SPEC mcp 2026-12-24 §4.2).

ONE client per process (lazy), opened on `MCP_MONGO_URL` (the read-only Mongo user's URL, his runbook step) or else
`MONGO_URL`. Every handle a builder gets is wrapped: `ReadColl` lets only READ_OPS through (an allow list of exact
names; `find` is materialized to a list inside the try), and anything else — a write, an index, a drop — is recorded in
the bound `ReadLog.refused` and raises PermissionError. A read raise is recorded in `ReadLog.faults` (class name only)
and re-raised, so the builder softens it as it always does and the envelope can still tell "partial" from "empty".

The pattern is COPIED (not imported) from `.wt-entry-quality/backend/chart_maps/entry_feed/readonly.py` (ReadLog /
ReadColl / ReadDb), which is not on main. Merge note: when the entry feed lands on main, `mcp_rs` may import
`chart_maps.entry_feed.readonly` instead — the per-call log slot below (C10) is the one addition.

One log per call (C10): every ReadColl / ReadDb holds a log SLOT, not a log. `tools.py` binds a fresh ReadLog at the
start of each call (under the call lock) and puts the bounded orphan log back afterwards, so a fault or a refused write
a builder hits lands in THAT call's status, and nothing grows without bound between calls.

Cursor inventory (executor check, 2026-12-24, base eab87b28): `chart_maps/gajjala/store.py`, `chart_maps/luk/store.py`,
`chart_maps/luk/short_cards.py`, `chart_maps/luk/ledger.py` and the gajjala / luk modules the builders reach have NO
chained cursor call (`.find(...).sort(` / `.limit(` / `.skip(` / `aggregate(`): every read is `list(c.find(...))`,
`c.find_one(...)` or iterates `c.find(...)`. So `find` returns a plain list and there is no ReadCursor.

v2 (SPEC v2 mcp-ctx 2026-12-24 §3.1 / §3.5, package `db`):
- PRESETS: the readers that cache their OWN Mongo handle get the process ReadDb instead (short_interest.client `_db`,
  sepa.prices `_mongo_coll`), so they read through the same refusing wrapper instead of being refused as a stray
  client. sepa.prices `_fetch_one` becomes a stub that records `egress` and returns None (C6: yfinance uses
  curl_cffi, not requests, and a fetch that worked would end in a refused cache write). Every preset is a `setattr`
  recorded in `Guards.attrs`, so `undo()` restores it. READ_OPS, ReadDb and the stray refuser are UNCHANGED: a write
  through a preset handle is still refused, recorded and faults the call; `db.<name>` attribute access is still
  refused (C7 — `short_interest.client._cached_latest` stays refused, by design).
- EGRESS: `requests.sessions.Session.request` is refused process-wide (requests.get goes through it); each attempt is
  recorded in `ReadLog.egress` (kind only — never a URL, which can carry a key). `EGRESS_NOTE` is the envelope note.
  access_jwt uses urllib: untouched.
- NOISE: one logging filter on `chart_maps.gajjala.tab` lets the first record that carries the import-ban text of
  live_feed through and drops the rest in this process; any other record passes. The ban itself stays.

Never logged and never returned: the URL, the db name, an exception's message (a URI parse error can echo the URI).
pymongo is imported lazily: this module imports in the 3.9 venv without it.
"""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import logging
import os
import sys
import tempfile
import threading
import types
from pathlib import Path
from typing import Callable, Optional

log = logging.getLogger("mcp_rs.db")

READ_OPS = ("find", "find_one", "count_documents", "distinct")
NO_HANDLE = "NoHandle"
REFUSED_TEXT = "mcp_rs is read-only: {name}.{attr}"
DEFAULT_URL = "mongodb://mongo:27017"
DEFAULT_DB = "cheetah"
ORPHAN_CAP = 50                         # spec §4.2 (C10): the between-calls log keeps at most 50 entries
CLIENT_KWARGS = {"serverSelectionTimeoutMS": 2000, "connectTimeoutMS": 2000, "socketTimeoutMS": 15000,
                 "maxPoolSize": 2, "retryWrites": False, "appname": "pounce-mcp-ro"}   # spec §4.2
# Modules the MCP process never loads (spec §4.5 / §4.8 #3). Found 2026-12-24: GT.build imports live_feed through
# gajjala/tab.py push_break_block → gajjala/break_watch.py:38 `import live_feed`, inside its `_soft` (a raise there
# serves push_break None and the board still builds — tab.py:826-832 docstring). The ban makes that import raise.
# + "portfolio.api" (MINE, 2026-12-24): `portfolio/__init__.py:22` imports its POST router; the MCP loads
# portfolio/store.py WITHOUT the package __init__ (_portfolio_store), so that route module never loads either.
BANNED_MODULES = ("main", "chart_maps.api", "live_feed", "live_hub", "portfolio.api")
STRAY_CLIENT = "own MongoClient"        # the `coll` word of a refused stray client in ReadLog.stray
BAN_TEXT = "mcp_rs never loads {name}"  # the ImportError text of _BanFinder
# §3.5: the builder logs this once per board build (gajjala/tab.py _soft → push_break); kept once per process.
NOISE_LOGGER = "chart_maps.gajjala.tab"
NOISE_TEXT = BAN_TEXT.format(name="live_feed")
# §3.1: the reader caches preset to the process handle — (module, attribute, value kind). "rdb" = the process ReadDb,
# "coll:<name>" = ReadDb[<name>], "no_fetch" = a stub that records egress and returns None.
PRESETS = (("short_interest.client", "_db", "rdb"),
           ("sepa.prices", "_mongo_coll", "coll:price_cache"),
           ("sepa.prices", "_fetch_one", "no_fetch"))
EGRESS_REQUESTS = "requests"            # the `kind` of a refused requests call in ReadLog.egress
EGRESS_FETCH = "sepa.prices._fetch_one"
EGRESS_TEXT = "mcp_rs is read-only: network egress refused"
EGRESS_NOTE = "{n} reader(s) tried to fetch; refused"

ERR_UNREACHABLE = "mongo_unreachable"
ERR_AUTH = "mongo_auth_failed"
ERR_CONFIG = "mongo_config_error"


def effective_url() -> str:
    """MCP_MONGO_URL when non-empty after strip(), else MONGO_URL, else DEFAULT_URL — read at call time. Never logged."""
    mcp_url = (os.environ.get("MCP_MONGO_URL") or "").strip()
    if mcp_url:
        return mcp_url
    return os.environ.get("MONGO_URL") or DEFAULT_URL


def db_name() -> str:
    return os.environ.get("MONGO_DB") or DEFAULT_DB


def error_code(exc: BaseException) -> str:
    """The ping failure as a CODE (never the message). InvalidURI / ConfigurationError → mongo_config_error;
    OperationFailure code 18 or an *Auth* class → mongo_auth_failed; anything else (ServerSelectionTimeoutError, any
    connect error) → mongo_unreachable."""
    names = {c.__name__ for c in type(exc).__mro__}
    if names & {"InvalidURI", "ConfigurationError", "InvalidName"}:
        return ERR_CONFIG
    if any("Auth" in n for n in names):
        return ERR_AUTH
    if "OperationFailure" in names and getattr(exc, "code", None) == 18:
        return ERR_AUTH
    return ERR_UNREACHABLE


# ── the per-call log ──────────────────────────────────────────────────────────────────────────────────────────────
class ReadLog:
    """One per call: `faults` [{coll, op, error_class}], `refused` [{coll, op}], `stray` [{coll, op}] (a reader that
    tried to open its OWN MongoClient and was refused), `egress` [{kind}] (a reader that tried the network and was
    refused, v2 §3.1), `n_reads`. `cap` None = unbounded (a call's log); an int = the orphan log: past `cap` entries
    in all, each new entry only counts in `dropped`."""

    def __init__(self, cap: Optional[int] = None):
        self.faults: list = []
        self.refused: list = []
        self.stray: list = []
        self.egress: list = []
        self.n_reads = 0
        self.dropped = 0
        self.cap = cap

    def _add(self, bucket: list, item: dict) -> None:
        n = len(self.faults) + len(self.refused) + len(self.stray) + len(self.egress)
        if self.cap is not None and n >= self.cap:
            self.dropped += 1
            return
        bucket.append(item)

    def fault(self, coll: str, op: str, error_class: str) -> None:
        self._add(self.faults, {"coll": str(coll), "op": str(op), "error_class": str(error_class)})

    def refuse(self, coll: str, op: str) -> None:
        self._add(self.refused, {"coll": str(coll), "op": str(op)})

    def stray_client(self) -> None:
        self._add(self.stray, {"coll": STRAY_CLIENT, "op": "MongoClient"})

    def egress_attempt(self, kind: str) -> None:
        self._add(self.egress, {"kind": str(kind)})

    def read(self) -> None:
        self.n_reads += 1


class LogSlot:
    """The log every wrapper writes to: `bind(log)` swaps it in and returns the one it replaced; `unbind()` puts the
    bounded orphan log back."""

    def __init__(self):
        self.orphan = ReadLog(cap=ORPHAN_CAP)
        self.current = self.orphan

    def bind(self, new_log: Optional[ReadLog]) -> ReadLog:
        prev = self.current
        self.current = new_log if isinstance(new_log, ReadLog) else self.orphan
        return prev

    def unbind(self) -> ReadLog:
        return self.bind(None)


class ReadColl:
    """A collection that ONLY reads (READ_OPS). See the module docstring."""

    def __init__(self, name: str, real, slot: LogSlot):
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "_real", real)
        object.__setattr__(self, "_slot", slot)

    def _call(self, op: str, fn):
        lg = self._slot.current
        if self._real is None:
            lg.fault(self.name, op, NO_HANDLE)
            raise LookupError(self.name)
        try:
            out = fn()
        except Exception as exc:                                    # noqa: BLE001
            lg.fault(self.name, op, type(exc).__name__)
            raise
        lg.read()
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
        self._slot.current.refuse(self.name, attr)
        raise PermissionError(REFUSED_TEXT.format(name=self.name, attr=attr))

    def __setattr__(self, attr, value):
        self._slot.current.refuse(self.name, attr)
        raise PermissionError(REFUSED_TEXT.format(name=self.name, attr=attr))


class LazyReadColl(ReadColl):
    """`rdb[name]` resolved at EVERY read instead of at hand-out (v2 §3.1 presets: installing the guards must open no
    client — a bad-argument call makes zero Mongo calls). Same refusals, same log slot, same faults: a handle that
    cannot be built is ReadDb's `handle` fault, then this read's NO_HANDLE fault."""

    def __init__(self, name: str, rdb: "ReadDb"):
        ReadColl.__init__(self, name, None, rdb._slot)
        object.__setattr__(self, "_rdb", rdb)

    def _call(self, op: str, fn):
        object.__setattr__(self, "_real", self._rdb[self.name]._real)
        return ReadColl._call(self, op, fn)


class ReadDb:
    """A database behind the same wrapper: `db[name]` / `get_collection(name)` → ReadColl. `resolver` (a callable that
    returns the real database, the Accessor's) is asked on every `[name]`, so a client that could not be built yet is
    a NO_HANDLE fault, never a crash. Anything else is refused. `bind(log)` / `unbind()` swap the shared log slot."""

    def __init__(self, real_db, slot: Optional[LogSlot] = None, resolver: Optional[Callable] = None):
        object.__setattr__(self, "_real", real_db)
        object.__setattr__(self, "_slot", slot if isinstance(slot, LogSlot) else LogSlot())
        object.__setattr__(self, "_resolver", resolver)

    def bind(self, new_log: Optional[ReadLog]) -> ReadLog:
        return self._slot.bind(new_log)

    def unbind(self) -> ReadLog:
        return self._slot.unbind()

    def current_log(self) -> ReadLog:
        return self._slot.current

    def __getitem__(self, name: str) -> ReadColl:
        real = None
        try:
            base = self._real if self._real is not None else (self._resolver() if self._resolver else None)
            if base is not None:
                real = base[name]
        except Exception as exc:                                    # noqa: BLE001
            self._slot.current.fault(name, "handle", type(exc).__name__)
            real = None
        return ReadColl(name, real, self._slot)

    def get_collection(self, name: str) -> ReadColl:
        return self[name]

    def __getattr__(self, attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        self._slot.current.refuse("db", attr)
        raise PermissionError(REFUSED_TEXT.format(name="db", attr=attr))

    def __setattr__(self, attr, value):
        self._slot.current.refuse("db", attr)
        raise PermissionError(REFUSED_TEXT.format(name="db", attr=attr))


# ── the accessor ──────────────────────────────────────────────────────────────────────────────────────────────────
class Accessor:
    """ONE client, opened lazily through `factory(url, **CLIENT_KWARGS)`; `factory` None → pymongo.MongoClient (the
    class pinned by install_process_guards, else imported at call time). Only `ping` runs a command."""

    def __init__(self, factory: Optional[Callable] = None):
        self._factory = factory
        self._client = None
        self._client_cls = None
        self._lock = threading.Lock()
        self._slot = LogSlot()
        self._rdb: Optional[ReadDb] = None

    def pin_client_class(self, cls) -> None:
        """install_process_guards hands in the REAL client class before it refuses every other construction."""
        self._client_cls = cls

    def _default_factory(self, url: str, **kw):
        cls = self._client_cls
        if cls is None:
            import pymongo                                          # lazy: the module imports without pymongo
            cls = pymongo.MongoClient
        return cls(url, **kw)

    def _get_client(self):
        with self._lock:
            if self._client is None:
                make = self._factory or self._default_factory
                self._client = make(effective_url(), **CLIENT_KWARGS)
            return self._client

    def _database(self):
        return self._get_client()[db_name()]

    def ping(self) -> Optional[str]:
        """None when Mongo answers; else an error CODE. Logs the code and the class name only."""
        try:
            self._get_client().admin.command("ping")
            return None
        except Exception as exc:                                    # noqa: BLE001
            code = error_code(exc)
            log.warning("mcp_rs mongo_ping_failed code=%s class=%s", code, type(exc).__name__)
            return code

    def read_db(self, new_log: Optional[ReadLog] = None) -> ReadDb:
        """The process ReadDb (one per accessor, one log slot); `new_log` given → bound to it."""
        with self._lock:
            if self._rdb is None:
                self._rdb = ReadDb(None, self._slot, resolver=self._database)
            rdb = self._rdb
        if new_log is not None:
            rdb.bind(new_log)
        return rdb

    def has_collections(self, names) -> dict:
        """{name: bool} from `list_collection_names()` (a read: Mongo's `read` role covers it)."""
        have = set(self._database().list_collection_names())
        return {n: n in have for n in names}


# ── the stores the builders read (never ensure_indexes) ───────────────────────────────────────────────────────────
def read_store_gg(rdb: ReadDb, new_log: Optional[ReadLog] = None):
    """A GG5 GajjalaStore over ReadColl handles of every GS.ALL name (the physical names of GG5, read at call time).
    The same logical → physical names as entry_feed read_store_gg (readonly.py:160-170 there)."""
    from chart_maps.gajjala import store as GS
    from chart_maps.gajjala import variant as GV
    if new_log is not None:
        rdb.bind(new_log)
    probe = GS.GajjalaStore(colls={}, variant=GV.GG5)               # physical() only — touches no Mongo
    return GS.GajjalaStore(colls={n: rdb[probe.physical(n)] for n in GS.ALL}, variant=GV.GG5)


def read_store_luk(rdb: ReadDb, new_log: Optional[ReadLog] = None):
    """A LukStore over ReadColl handles of every LS.LOGICAL name, luk_screens and both short collections (LS.REFUSED
    names stay LukStore's own refusing stubs). The same names as entry_feed read_store_luk (readonly.py:173-185)."""
    from chart_maps.luk import store as LS
    if new_log is not None:
        rdb.bind(new_log)
    colls = {n: rdb[LS.LOGICAL[n]] for n in LS.LOGICAL}
    colls[LS.SCREENS_KEY] = rdb[LS.SCREENS]
    colls[LS.SHORT_READS_KEY] = rdb[LS.SHORT_READS]
    colls[LS.SHORT_ALERTS_KEY] = rdb[LS.SHORT_ALERTS]
    return LS.LukStore(colls=colls)


# ── process guards (server.main, before any builder import) ───────────────────────────────────────────────────────
class _BanFinder(importlib.abc.MetaPathFinder):
    """Refuses to import BANNED_MODULES (ImportError) — first on sys.meta_path."""

    def find_spec(self, fullname, path, target=None):
        if fullname in BANNED_MODULES:
            raise ImportError(BAN_TEXT.format(name=fullname))
        return None


def _make_stray_refuser(slot: LogSlot):
    def refuse_client(*a, **k):
        slot.current.stray_client()
        raise RuntimeError("mcp_rs: a reader's own MongoClient is refused (read-only by construction)")
    refuse_client.mcp_rs_refuser = True
    return refuse_client


def _egress_error(text: str) -> Exception:
    """requests' own ConnectionError (a RequestException and an OSError), so every reader's network handler takes
    it as the ordinary "fetch failed" path; OSError when requests is absent."""
    try:
        from requests.exceptions import ConnectionError as RequestsConnectionError
        return RequestsConnectionError(text)
    except Exception:                                               # noqa: BLE001
        return OSError(text)


def _make_egress_refuser(slot: LogSlot, kind: str):
    def refuse_egress(*a, **k):
        slot.current.egress_attempt(kind)
        raise _egress_error(EGRESS_TEXT)
    refuse_egress.mcp_rs_refuser = True
    return refuse_egress


def _make_no_fetch(slot: LogSlot, kind: str):
    def no_fetch(*a, **k):
        slot.current.egress_attempt(kind)
        return None
    no_fetch.mcp_rs_refuser = True
    return no_fetch


class _FirstOnlyFilter(logging.Filter):
    """Passes the FIRST record whose message contains `text`, drops every later one; any other record passes."""

    def __init__(self, text: str):
        super().__init__()
        self.text = text
        self.seen = 0
        self._lock = threading.Lock()

    def filter(self, record) -> bool:
        try:
            msg = record.getMessage()
        except Exception:                                           # noqa: BLE001 — a bad format arg is not noise
            return True
        if self.text not in msg:
            return True
        with self._lock:
            self.seen += 1
            return self.seen == 1


class Guards:
    """What install_process_guards changed, so a test can put it back (`undo`). Production never undoes."""

    def __init__(self):
        self.env: dict = {}
        self.attrs: list = []                                       # (module, name, old value)
        self.finder = None
        self.modules: list = []                                     # sys.modules keys this install added
        self.filters: list = []                                     # (logger, filter)
        self.skipped: list = []                                     # (module, attribute) a preset could not reach

    def undo(self) -> None:
        for mod, name, old in reversed(self.attrs):
            setattr(mod, name, old)
        self.attrs = []
        for lg, flt in reversed(self.filters):
            lg.removeFilter(flt)
        self.filters = []
        if self.finder is not None and self.finder in sys.meta_path:
            sys.meta_path.remove(self.finder)
        self.finder = None
        for name in reversed(self.modules):
            sys.modules.pop(name, None)
        self.modules = []
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.env = {}


def install_process_guards(acc: Accessor) -> Guards:
    """Once, in server.main(), before any builder import:
    (a) MCP_MONGO_URL set → MONGO_URL = effective_url(), so a module that opens its own client inherits the
        read-only user's URL;
    (b) a module that tries to open its OWN MongoClient is refused (recorded in the call's `ReadLog.stray`) — found
        2026-12-24: GT.build reaches short_interest/client.py:62-79 `_get_db`, which builds a client and runs two
        `create_index` calls; refused, it returns None ("no mongo", the documented path every module handles —
        tests/conftest.py's own guard). The accessor keeps the real class (pin_client_class);
    (c) BANNED_MODULES never import;
    (d) portfolio.store.set_db(<the process ReadDb>), so every `_coll()` path gets a read-only handle and the
        create_index / latch branch of portfolio.store is never reached. Its log slot is the per-call one (C10).
        portfolio/store.py is loaded without its package __init__ (_portfolio_store);
    (e) v2 §3.1: PRESETS (the reader caches → the process handle; `_fetch_one` → the no-fetch stub), then
        `requests.sessions.Session.request` refused (→ ReadLog.egress);
    (f) v2 §3.5: the first-only filter on NOISE_LOGGER."""
    g = Guards()
    if (os.environ.get("MCP_MONGO_URL") or "").strip():
        g.env["MONGO_URL"] = os.environ.get("MONGO_URL")
        os.environ["MONGO_URL"] = effective_url()
    try:
        import pymongo
        import pymongo.mongo_client as pmc
    except Exception:                                               # noqa: BLE001 — no pymongo: nothing to refuse
        pymongo = pmc = None
    if pymongo is not None:
        real = pymongo.MongoClient
        if not getattr(real, "mcp_rs_refuser", False):
            acc.pin_client_class(real)
            refuser = _make_stray_refuser(acc._slot)
            home = getattr(real, "__module__", "")               # FIXED 2026-12-24 (live smoke): never the defining
            for mod in list(sys.modules.values()):              # module — pymongo's own periodic executor calls
                if mod is None or getattr(mod, "MongoClient", None) is not real:   # `MongoClient._process_periodic_tasks`
                    continue                                    # through that module's global; replaced, every ping
                if getattr(mod, "__name__", "") == home:        # failed with AttributeError (mongo_unreachable).
                    continue
                try:
                    g.attrs.append((mod, "MongoClient", real))
                    setattr(mod, "MongoClient", refuser)
                except Exception:                                   # noqa: BLE001
                    g.attrs.pop()
            if pmc is not None and getattr(pmc, "MongoClient", None) is real and pmc.__name__ != home:
                g.attrs.append((pmc, "MongoClient", real))
                pmc.MongoClient = refuser
    finder = _BanFinder()
    sys.meta_path.insert(0, finder)
    g.finder = finder
    _portfolio_store(g).set_db(acc.read_db())
    _install_presets(acc, g)
    _install_egress_refuser(acc, g)
    flt = _FirstOnlyFilter(NOISE_TEXT)
    noise = logging.getLogger(NOISE_LOGGER)
    noise.addFilter(flt)
    g.filters.append((noise, flt))
    return g


def _preset_value(acc: Accessor, kind: str):
    rdb = acc.read_db()
    if kind == "rdb":
        return rdb
    if kind.startswith("coll:"):
        return LazyReadColl(kind[len("coll:"):], rdb)
    if kind == "no_fetch":
        return _make_no_fetch(acc._slot, EGRESS_FETCH)
    raise ValueError(kind)


def _install_presets(acc: Accessor, g: Guards) -> None:
    """Each PRESETS row through setattr, recorded in g.attrs. A module that does not import, or no longer has the
    attribute, is skipped (g.skipped, one WARNING with the names only): nothing is invented in its place."""
    for mod_name, attr, kind in PRESETS:
        try:
            mod = importlib.import_module(mod_name)
        except Exception as exc:                                    # noqa: BLE001
            g.skipped.append((mod_name, attr))
            log.warning("mcp_rs preset_skipped module=%s attr=%s class=%s", mod_name, attr, type(exc).__name__)
            continue
        if not hasattr(mod, attr):
            g.skipped.append((mod_name, attr))
            log.warning("mcp_rs preset_skipped module=%s attr=%s class=missing", mod_name, attr)
            continue
        g.attrs.append((mod, attr, getattr(mod, attr)))
        setattr(mod, attr, _preset_value(acc, kind))


def _install_egress_refuser(acc: Accessor, g: Guards) -> None:
    try:
        import requests.sessions as RS
    except Exception:                                               # noqa: BLE001 — no requests: nothing to refuse
        g.skipped.append(("requests.sessions", "Session.request"))
        return
    cls = RS.Session
    old = cls.__dict__.get("request")
    if old is None or getattr(old, "mcp_rs_refuser", False):
        return
    g.attrs.append((cls, "request", old))
    setattr(cls, "request", _make_egress_refuser(acc._slot, EGRESS_REQUESTS))


def _portfolio_store(g: Optional[Guards] = None):
    """`portfolio.store` WITHOUT running `portfolio/__init__.py` (it imports the POST router portfolio.api — and on the
    3.9 venv that router does not even import). When the package is not loaded yet, a bare package module over the
    same folder stands in for it, so `import portfolio.store` (and gajjala/store.py's lazy `from portfolio.store import
    …`) loads store.py alone. An already-loaded package is used as it is."""
    if "portfolio.store" in sys.modules:
        return sys.modules["portfolio.store"]
    if "portfolio" not in sys.modules:
        spec = importlib.machinery.PathFinder.find_spec("portfolio")
        if spec is None or not spec.submodule_search_locations:
            raise ImportError("portfolio package not found")
        pkg = types.ModuleType("portfolio")
        pkg.__path__ = list(spec.submodule_search_locations)
        pkg.__package__ = "portfolio"
        pkg.__file__ = spec.origin
        sys.modules["portfolio"] = pkg
        if g is not None:
            g.modules.append("portfolio")
    mod = importlib.import_module("portfolio.store")
    if g is not None:
        g.modules.append("portfolio.store")
    return mod


def ensure_writable_home() -> Optional[str]:
    """C1: `sepa/prices.py:49-50` mkdirs under HOME at import. HOME not writable → a fresh `pounce-ro-home-*` temp dir
    becomes HOME (one WARNING, no paths). Returns the new HOME, else None. Compose and the Dockerfile already set
    HOME=/tmp; this is the second line of defence."""
    try:
        ok = os.access(str(Path.home()), os.W_OK)
    except Exception:                                               # noqa: BLE001
        ok = False
    if ok:
        return None
    new_home = tempfile.mkdtemp(prefix="pounce-ro-home-")
    os.environ["HOME"] = new_home
    log.warning("mcp_rs home_not_writable fallback=tmp")
    return new_home


__all__ = ["READ_OPS", "BANNED_MODULES", "CLIENT_KWARGS", "ORPHAN_CAP", "ERR_UNREACHABLE", "ERR_AUTH", "ERR_CONFIG",
           "PRESETS", "EGRESS_NOTE", "EGRESS_REQUESTS", "EGRESS_FETCH", "NOISE_LOGGER", "NOISE_TEXT",
           "effective_url", "db_name", "error_code", "ReadLog", "LogSlot", "ReadColl", "LazyReadColl", "ReadDb",
           "Accessor",
           "read_store_gg", "read_store_luk", "Guards", "install_process_guards", "ensure_writable_home"]
