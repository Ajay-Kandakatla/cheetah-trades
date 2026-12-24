"""🔌 Read-only MCP — read-only BY CONSTRUCTION (BUILD SPEC mcp 2026-12-24 §4.8 `test_mcp_rs_readonly`).

Ajay 2026-12-23: "Yes to all lets build it.. Try to reduce external subscriptions for this".

1. an AST check over every `mcp_rs/*.py` (attributes / called names, `print`, non-"ping" `command`), with negatives;
2. the SDK-free layers import in the 3.9 venv without `mcp` (and without pulling pymongo);
3. after every tool ran on the fixtures, `main`, `chart_maps.api`, `live_feed`, `live_hub` (and `portfolio.api`) are
   not loaded — in a fresh child process; plus the trap pin: without the import ban GT.build DOES load live_feed;
4. with the network refused, every tool still answers on the fixtures;
5. zero MongoClient constructions by builders (the accessor's own goes through its factory); plus the trap pin: without
   the guards a builder DOES open its own client (short_interest/client.py `_get_db`);
6. `portfolio.store.set_db`: with `_db` preset no `create_index`, the latch reset, no caller outside mcp_rs and tests.
"""
from __future__ import annotations

import ast
import json
import logging
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from mcp_rs import db as D
from mcp_rs import tools as T
from tests import _mcp_rs_fakes as F

BACKEND = Path(__file__).resolve().parents[1]
MCP_RS = BACKEND / "mcp_rs"
PY = sys.executable
BANNED_ATTRS = {"create_index", "create_indexes", "insert_one", "insert_many", "update_one", "update_many",
                "replace_one", "delete_one", "delete_many", "drop", "drop_collection", "drop_database", "drop_index",
                "drop_indexes", "bulk_write", "rename", "_disabled", "_get_db"}
CALLS = [("list_setups", {"board": "gajjala", "sub": "bull_flag"}), ("list_setups", {"board": "gajjala", "sub": "potential"}),
         ("list_setups", {"board": "luk", "sub": ""}), ("list_setups", {"board": "luk", "sub": "shorts"}),
         ("get_setup", {"board": "luk", "sub": "pullback_reversal", "symbol": "AAA"}),
         ("get_setup", {"board": "gajjala", "sub": "bull_flag", "symbol": "AAA"}), ("source_status", {})]


# ── 1. the AST check ──────────────────────────────────────────────────────────────────────────────────────────────
def violations(src: str) -> list:
    out = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Attribute):
            if node.attr in BANNED_ATTRS or node.attr.startswith("find_one_and_"):
                out.append(f"attribute {node.attr} (line {node.lineno})")
        if isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
            if isinstance(f, ast.Name) and (name in BANNED_ATTRS or name.startswith("find_one_and_")):
                out.append(f"call {name} (line {node.lineno})")
            if name == "print":
                out.append(f"print (line {node.lineno})")
            if name == "command":
                first = node.args[0] if node.args else None
                if not (isinstance(first, ast.Constant) and first.value == "ping"):
                    out.append(f"command other than ping (line {node.lineno})")
    return out


def test_every_mcp_rs_module_passes_the_ast_check():
    files = sorted(MCP_RS.glob("*.py"))
    assert {p.name for p in files} >= {"__init__.py", "db.py", "envelope.py", "tools.py", "server.py"}
    bad = {p.name: violations(p.read_text(encoding="utf-8")) for p in files}
    assert {k: v for k, v in bad.items() if v} == {}


@pytest.mark.parametrize("src", ["x.drop()", "print(1)", "c.create_index([('a', 1)])", "db.command('dropDatabase')",
                                 "c.find_one_and_update({}, {})", "s._disabled = True", "from_x = PS._get_db()",
                                 "db.command(name)", "drop(c)"])
def test_NEGATIVE_the_checker_catches_each_banned_shape(src):
    assert violations(src)


@pytest.mark.parametrize("src", ['"""the dropped keys and create_index are words here"""', "x = 'drop'",
                                 "c.admin.command('ping')", "REFUSED = ('insert_one', 'drop')", "log.dropped += 1"])
def test_NEGATIVE_docstrings_strings_and_ping_pass_the_checker(src):
    assert violations(src) == []


# ── 2. the SDK-free layers import without mcp ─────────────────────────────────────────────────────────────────────
def _child(code: str, env_extra=None) -> subprocess.CompletedProcess:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"),
           "PYTHONDONTWRITEBYTECODE": "1", "MONGO_URL": "mongodb://mongo.disabled-in-tests.invalid:27017",
           "MONGO_DB": "cheetah_test_should_never_exist", "LUK_ENABLED": "0", "GAJJALA_BAR_CLOSE_MODE": "off"}
    env.update(env_extra or {})
    return subprocess.run([PY, "-B", "-c", code], cwd=str(BACKEND), env=env, capture_output=True, text=True,
                          timeout=240)


def test_the_sdk_free_layers_import_in_this_venv_without_mcp_or_pymongo():
    r = _child("import sys\nsys.modules['mcp'] = None\n"
               "import mcp_rs.tools, mcp_rs.db, mcp_rs.envelope\n"
               "print('pymongo' in sys.modules, 'chart_maps.gajjala.tab' in sys.modules)")
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.strip().splitlines()[-1] == "False False"


def test_NEGATIVE_the_server_module_does_need_the_sdk():
    r = _child("import sys\nsys.modules['mcp'] = None\nimport mcp_rs.server")
    assert r.returncode != 0 and ("ImportError" in r.stderr or "ModuleNotFoundError" in r.stderr)


# ── 3 + 5. a fresh process: every tool on the fixtures, then sys.modules and the client counter ─────────────────────
RUN_ALL = r"""
import json, sys, logging
logging.disable(logging.CRITICAL)
import pymongo
made = []
def counter(*a, **k):
    made.append(1)
    raise RuntimeError("counter: no client in tests")
pymongo.MongoClient = counter
from tests import _mcp_rs_fakes as F
from mcp_rs import db as D, tools as T
GUARDS = __GUARDS__
fac = F.Factory(db=F.board_db())
acc = D.Accessor(factory=fac)
if GUARDS:
    D.install_process_guards(acc)
T.set_runtime(T.Runtime(acc=acc, clock=F.luk_now))
calls = json.loads(sys.argv[1]) if len(sys.argv) > 1 else __CALLS__
statuses = [T.call(n, a)["status"] for n, a in calls]
mods = ["main", "chart_maps.api", "live_feed", "live_hub", "portfolio.api", "fastapi", "starlette",
        "chart_maps.board", "websockets"]
print(json.dumps({"statuses": statuses, "loaded": [m for m in mods if m in sys.modules], "builder_clients": len(made),
                  "factory_made": len(fac.made), "writes": fac.db.write_calls()}))
"""


def _run_all(guards: bool) -> dict:
    code = RUN_ALL.replace("__GUARDS__", "True" if guards else "False").replace("__CALLS__", repr(CALLS))
    r = _child(code)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def guarded_run():
    return _run_all(True)


def test_after_every_tool_the_banned_modules_are_not_loaded(guarded_run):
    assert not {"main", "chart_maps.api", "live_feed", "live_hub", "portfolio.api"} & set(guarded_run["loaded"])
    assert guarded_run["statuses"] == ["ok", "empty", "ok", "ok", "ok", "ok", "ok"]


def test_heavy_module_inventory_is_reported(guarded_run, capsys):
    """Report only (spec §4.5): which heavy modules a fixture build loads under the guards."""
    with capsys.disabled():
        sys.stderr.write(f"\n[mcp_rs inventory] heavy modules loaded under the guards: {guarded_run['loaded']}\n")
    assert isinstance(guarded_run["loaded"], list)


def test_zero_mongoclient_constructions_by_builders_and_one_by_the_accessor(guarded_run):
    assert guarded_run["builder_clients"] == 0
    assert guarded_run["factory_made"] == 1
    assert guarded_run["writes"] == []


def test_TRAP_PIN_without_the_guards_a_builder_opens_its_own_client_and_loads_live_feed():
    """The two facts the guards answer (found 2026-12-24). If upstream removes them this pin skips, never fails."""
    run = _run_all(False)
    if run["builder_clients"] == 0 and "live_feed" not in run["loaded"]:
        pytest.skip("trap removed upstream")
    assert run["builder_clients"] >= 1 or "live_feed" in run["loaded"]


# ── in-process: guards installed and undone around each test ──────────────────────────────────────────────────────
@pytest.fixture
def guarded(monkeypatch):
    import pymongo
    monkeypatch.setattr(pymongo, "MongoClient", pymongo.MongoClient)
    monkeypatch.setattr(T, "_RT", T._RT)
    had = {k: sys.modules.get(k) for k in ("portfolio", "portfolio.store")}
    fac = F.Factory(db=F.board_db())
    acc = D.Accessor(factory=fac)
    g = D.install_process_guards(acc)
    T.set_runtime(T.Runtime(acc=acc, clock=F.luk_now))
    try:
        yield fac, acc
    finally:
        g.undo()
        for k, v in had.items():
            if v is not None:
                sys.modules[k] = v


def test_with_the_network_refused_every_tool_still_answers(guarded, monkeypatch):
    def refuse(*a, **k):
        raise OSError("network refused in this test")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    out = [T.call(n, a) for n, a in CALLS]
    assert [e["status"] for e in out] == ["ok", "empty", "ok", "ok", "ok", "ok", "ok"]
    assert not any(e["status"] in ("unavailable", "fault") for e in out)


def test_with_the_presets_the_gajjala_build_opens_no_stray_client(guarded, monkeypatch):
    """PIN UPDATED 2026-12-24 (SPEC v2 mcp-ctx §1.8a / §3.1, predicted there): before the presets this build's
    short_interest/client.py `_get_db` opened its own client and was refused (the stray note). With `_db` preset to
    the process ReadDb it reads through the wrapper: 0 stray, 0 refused, no stray note."""
    import pymongo
    fac, _acc = guarded
    env = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["status"] == "ok"
    assert not any("open their own Mongo client were refused" in n for n in env["notes"])
    assert getattr(pymongo.MongoClient, "mcp_rs_refuser", False) is True
    assert fac.db.write_calls() == []


def test_NEGATIVE_undo_puts_the_client_class_the_ban_and_the_env_back(monkeypatch):
    import pymongo
    before = pymongo.MongoClient
    monkeypatch.setenv("MCP_MONGO_URL", "mongodb://ro.example.test:27017")
    monkeypatch.setenv("MONGO_URL", "mongodb://mongo.disabled-in-tests.invalid:27017")
    had = {k: sys.modules.get(k) for k in ("portfolio", "portfolio.store")}
    g = D.install_process_guards(D.Accessor(factory=F.Factory()))
    try:
        assert os.environ["MONGO_URL"] == "mongodb://ro.example.test:27017"
        assert pymongo.MongoClient is not before
        if "live_hub" not in sys.modules:                           # another test may have loaded it already
            with pytest.raises(ImportError):
                __import__("live_hub")
    finally:
        g.undo()
        for k, v in had.items():
            if v is not None:
                sys.modules[k] = v
    assert pymongo.MongoClient is before
    assert os.environ["MONGO_URL"] == "mongodb://mongo.disabled-in-tests.invalid:27017"
    assert not any(isinstance(f, D._BanFinder) for f in sys.meta_path)


# ── 6. portfolio.store.set_db ─────────────────────────────────────────────────────────────────────────────────────
class _RecDb:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def rec(*a, **k):
            self.calls.append(name)
        return rec

    def __getitem__(self, name):
        self.calls.append(f"[{name}]")
        return self


@pytest.fixture
def ps(monkeypatch):
    had = {k: sys.modules.get(k) for k in ("portfolio", "portfolio.store")}
    g = D.Guards()
    mod = D._portfolio_store(g)
    monkeypatch.setattr(mod, "_db", None)
    monkeypatch.setattr(mod, "_disabled", False)
    try:
        yield mod
    finally:
        for name in g.modules:
            sys.modules.pop(name, None)
        for k, v in had.items():
            if v is not None:
                sys.modules[k] = v


def test_set_db_presets_the_handle_no_create_index_and_resets_the_latch(ps, monkeypatch):
    rec = _RecDb()
    monkeypatch.setattr(ps, "_disabled", True)
    ps.set_db(rec)
    assert ps._get_db() is rec
    assert ps._disabled is False
    assert "create_index" not in rec.calls and rec.calls == []


def test_NEGATIVE_without_set_db_the_latch_still_answers_none(ps, monkeypatch):
    monkeypatch.setattr(ps, "_disabled", True)
    assert ps._get_db() is None


def test_portfolio_store_loads_without_its_post_router():
    r = _child("import sys\nfrom mcp_rs import db as D\nm = D._portfolio_store()\n"
               "print(m.__name__, 'portfolio.api' in sys.modules, 'fastapi' in sys.modules, hasattr(m, 'set_db'))")
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.strip().splitlines()[-1] == "portfolio.store False False True"


def test_no_module_outside_mcp_rs_and_tests_calls_set_db():
    hits = []
    files = []
    for root, dirs, names in os.walk(BACKEND):
        rel = Path(root).relative_to(BACKEND).parts
        if rel and rel[0] in (".venv", "tests", "mcp_rs"):
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in (".venv", "node_modules", "__pycache__")]
        files += [Path(root) / n for n in names if n.endswith(".py")]
    for p in files:
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                f = node.func
                name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
                if name == "set_db":
                    hits.append(str(p.relative_to(BACKEND)))
    assert hits == []


# ── FIXED 2026-12-24 (live smoke after deploy): every ping answered mongo_unreachable ─────────────────────────────────
# The guard also replaced `MongoClient` in pymongo's OWN defining module (pymongo.synchronous.mongo_client on 4.10).
# pymongo's periodic executor calls `MongoClient._process_periodic_tasks(client)` through that module's global, so the
# real client's background thread raised AttributeError and server selection never finished. Fakes hid it.
def _true_pymongo_class():
    import importlib
    for name in ("pymongo.synchronous.mongo_client", "pymongo.mongo_client"):
        try:
            cls = getattr(importlib.import_module(name), "MongoClient", None)
        except ImportError:
            continue
        if isinstance(cls, type) and cls.__module__ == name:
            return cls
    pytest.skip("no pymongo defining module found")


def test_the_guard_never_replaces_the_client_in_pymongos_own_module(monkeypatch):
    import pymongo
    real = _true_pymongo_class()
    monkeypatch.setattr(pymongo, "MongoClient", real)            # conftest swaps the top-level name; use the real one
    monkeypatch.setattr(T, "_RT", T._RT)
    had = {k: sys.modules.get(k) for k in ("portfolio", "portfolio.store")}
    acc = D.Accessor(factory=F.Factory(db=F.board_db()))
    g = D.install_process_guards(acc)
    try:
        home = sys.modules[real.__module__]
        assert acc._client_cls is real
        assert home.MongoClient is real                          # the fix: pymongo's own module keeps its class
        assert getattr(pymongo.MongoClient, "mcp_rs_refuser", False) is True
        client = real("mongodb://127.0.0.1:1", serverSelectionTimeoutMS=50, connect=False)
        try:
            home.MongoClient._process_periodic_tasks(client)     # what pymongo's executor thread calls
        finally:
            client.close()
    finally:
        g.undo()
        for k, v in had.items():
            if v is not None:
                sys.modules[k] = v


def test_NEGATIVE_a_stray_client_built_through_pymongo_top_level_is_still_refused(guarded):
    import pymongo
    with pytest.raises(RuntimeError, match="refused"):
        pymongo.MongoClient("mongodb://127.0.0.1:1", connect=False)


# ── SPEC v2 mcp-ctx 2026-12-24 §3.1: presets, egress refusal; §3.5: the noise filter ────────────────────────────────
def _modules():
    import requests.sessions as RS
    import short_interest.client as SIC
    from sepa import prices as PR
    return SIC, PR, RS


def _snapshot():
    import pymongo
    SIC, PR, RS = _modules()
    return {"si._db": SIC._db, "pr._mongo_coll": PR._mongo_coll, "pr._fetch_one": PR._fetch_one,
            "Session.request": RS.Session.__dict__["request"], "pymongo.MongoClient": pymongo.MongoClient,
            "noise_filters": list(logging.getLogger(D.NOISE_LOGGER).filters)}


@pytest.fixture
def bound(guarded):
    """The guarded runtime with a fresh call log bound to the process slot (as tools.py binds one per call)."""
    fac, acc = guarded
    lg = D.ReadLog()
    acc.read_db(lg)
    try:
        yield fac, acc, lg
    finally:
        acc.read_db().unbind()


def test_installing_the_guards_opens_no_client():
    fac = F.Factory(db=F.board_db())
    acc = D.Accessor(factory=fac)
    had = {k: sys.modules.get(k) for k in ("portfolio", "portfolio.store")}
    g = D.install_process_guards(acc)
    try:
        assert fac.made == []                                       # the price_cache preset is lazy (LazyReadColl)
    finally:
        g.undo()
        for k, v in had.items():
            if v is not None:
                sys.modules[k] = v


def test_the_three_presets_are_in_place(guarded):
    _fac, acc = guarded
    SIC, PR, _RS = _modules()
    assert [(m, a) for m, a, _k in D.PRESETS] == [("short_interest.client", "_db"), ("sepa.prices", "_mongo_coll"),
                                                  ("sepa.prices", "_fetch_one")]
    assert SIC._db is acc.read_db()
    assert isinstance(PR._mongo_coll, D.LazyReadColl) and PR._mongo_coll.name == "price_cache"
    assert getattr(PR._fetch_one, "mcp_rs_refuser", False) is True


def test_READ_OPS_is_unchanged():
    assert D.READ_OPS == ("find", "find_one", "count_documents", "distinct")


def test_the_presets_read_through_the_wrapper(bound):
    fac, _acc, lg = bound
    SIC, PR, _RS = _modules()
    fac.db["price_cache"].docs["p"] = {"_id": "p", "symbol": "AAA", "cached_at": 1.0}
    assert PR._mongo_coll.find_one({"symbol": "AAA"})["cached_at"] == 1.0
    assert SIC._db["short_interest_latest"].find({}) == []
    assert lg.n_reads == 2 and lg.refused == [] and lg.faults == []


@pytest.mark.parametrize("which,op", [("si", "update_one"), ("si", "create_index"), ("pr", "update_one"),
                                      ("pr", "create_index"), ("pr", "insert_one")])
def test_NEGATIVE_a_write_through_each_preset_handle_is_refused_and_recorded(bound, which, op):
    fac, _acc, lg = bound
    SIC, PR, _RS = _modules()
    handle = SIC._db["short_volume_cache"] if which == "si" else PR._mongo_coll
    with pytest.raises(PermissionError):
        getattr(handle, op)({"symbol": "AAA"}, {"$set": {"x": 1}})
    assert lg.refused == [{"coll": handle.name, "op": op}]
    assert fac.db.write_calls() == []


@pytest.mark.parametrize("which", ["si", "pr"])
def test_NEGATIVE_a_builder_write_through_a_preset_faults_the_whole_call(guarded, which):
    from chart_maps.gajjala import tab as GT
    SIC, PR, _RS = _modules()
    fac, acc = guarded

    def writes_then_builds(*a, **k):
        try:
            if which == "si":
                SIC._db["short_volume_latest"].update_one({"symbol": "AAA"}, {"$set": {"x": 1}}, upsert=True)
            else:
                PR._mongo_coll.update_one({"symbol": "AAA"}, {"$set": {"x": 1}}, upsert=True)
        except PermissionError:
            pass                                                    # a builder that swallows it still faults
        return GT.build(*a, **k)

    T.set_runtime(T.Runtime(acc=acc, clock=F.luk_now, gt_build=writes_then_builds))
    env = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["status"] == "fault" and env["error"]["code"] == "write_refused"
    assert fac.db.write_calls() == []


def test_NEGATIVE_cached_latest_through_the_preset_is_still_refused(bound):
    """C7: `db.short_volume_latest` (attribute access) stays refused — ReadDb was NOT loosened for it."""
    _fac, _acc, lg = bound
    SIC, _PR, _RS = _modules()
    assert SIC._cached_latest("AAA") is None
    assert lg.refused == [{"coll": "db", "op": "short_volume_latest"}]


def test_NEGATIVE_an_unlisted_modules_own_client_is_still_refused(bound):
    import types as _types
    fac, _acc, lg = bound
    mod = _types.ModuleType("mcp_rs_test_unlisted_reader")
    exec("from pymongo import MongoClient\n"
         "def connect():\n"
         "    return MongoClient('mongodb://127.0.0.1:1', serverSelectionTimeoutMS=50)\n", mod.__dict__)
    with pytest.raises(RuntimeError, match="refused"):
        mod.connect()
    assert lg.stray == [{"coll": D.STRAY_CLIENT, "op": "MongoClient"}]
    assert len(fac.made) == 0


def test_NEGATIVE_requests_get_is_refused_and_recorded(bound, monkeypatch):
    import requests

    def no_socket(*a, **k):
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket.socket, "connect", no_socket)
    _fac, _acc, lg = bound
    with pytest.raises(requests.exceptions.ConnectionError) as ei:
        requests.get("http://127.0.0.1:9/?apiKey=SECRETKEY")
    with pytest.raises(requests.exceptions.RequestException):
        requests.Session().post("http://127.0.0.1:9/")
    assert "SECRETKEY" not in str(ei.value) and "127.0.0.1" not in str(ei.value)
    assert lg.egress == [{"kind": D.EGRESS_REQUESTS}, {"kind": D.EGRESS_REQUESTS}]
    assert lg.refused == [] and lg.stray == []
    assert D.EGRESS_NOTE.format(n=len(lg.egress)) == "2 reader(s) tried to fetch; refused"


def test_NEGATIVE_load_prices_on_a_cache_miss_is_none_one_egress_zero_refused(bound, monkeypatch, tmp_path):
    """C6: the miss reaches `_fetch_one` (the no-fetch stub): None, 1 egress, 0 refused; neither provider — so never
    yfinance / curl_cffi — and never the cache write."""
    fac, _acc, lg = bound
    _SIC, PR, _RS = _modules()
    called = []
    monkeypatch.setattr(PR, "_mongo_disabled", False)
    monkeypatch.setattr(PR, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(PR, "_fetch_yfinance", lambda *a, **k: called.append("yfinance"))
    monkeypatch.setattr(PR, "_fetch_massive", lambda *a, **k: called.append("massive"))
    curl_before = "curl_cffi" in sys.modules
    assert PR.load_prices("ZZZZ") is None
    assert lg.egress == [{"kind": D.EGRESS_FETCH}]
    assert lg.refused == [] and lg.faults == [] and lg.stray == []
    assert called == []
    assert ("curl_cffi" in sys.modules) == curl_before
    assert "find_one" in fac.db["price_cache"].read_calls           # the miss was read through the preset
    assert fac.db.write_calls() == []


def test_load_prices_on_a_cache_hit_makes_no_egress(bound, monkeypatch, tmp_path):
    import time as _time
    from datetime import datetime as _dt
    fac, _acc, lg = bound
    _SIC, PR, _RS = _modules()
    monkeypatch.setattr(PR, "_mongo_disabled", False)
    monkeypatch.setattr(PR, "CACHE_DIR", tmp_path)
    bars = [{"date": _dt(2026, 12, d), "open": 1.0 + d, "high": 2.0 + d, "low": 0.5 + d, "close": 1.5 + d,
             "volume": 1000.0 + d} for d in (21, 22, 23)]
    fac.db["price_cache"].docs["h"] = {"_id": "h", "symbol": "HITS", "cached_at": int(_time.time()), "bars": bars}
    df = PR.load_prices("HITS")
    assert df is not None and list(df["close"]) == [22.5, 23.5, 24.5]
    meta = PR.cached_frame_meta("HITS")
    assert meta is not None and len(meta["frame"]) == 3
    assert lg.egress == [] and lg.refused == [] and lg.faults == []


def test_NEGATIVE_undo_restores_every_attribute_and_the_filter():
    import pymongo
    _modules()
    before = _snapshot()
    had = {k: sys.modules.get(k) for k in ("portfolio", "portfolio.store")}
    g = D.install_process_guards(D.Accessor(factory=F.Factory()))
    try:
        during = _snapshot()
        changed = [k for k in before if during[k] is not before[k] and during[k] != before[k]]
        assert set(changed) == {"si._db", "pr._mongo_coll", "pr._fetch_one", "Session.request",
                                "pymongo.MongoClient", "noise_filters"}
    finally:
        g.undo()
        for k, v in had.items():
            if v is not None:
                sys.modules[k] = v
    after = _snapshot()
    assert {k: (after[k] is before[k] or after[k] == before[k]) for k in before} == {k: True for k in before}
    assert g.attrs == [] and g.filters == []
    assert pymongo.MongoClient is before["pymongo.MongoClient"]


def test_the_second_noise_record_is_dropped_and_an_unrelated_warning_is_not(guarded, caplog):
    caplog.set_level(logging.WARNING)
    noise = logging.getLogger(D.NOISE_LOGGER)
    ban = ImportError(D.BAN_TEXT.format(name="live_feed"))
    noise.warning("gajjala tab: %s failed: %s", "break push line", ban)
    noise.warning("gajjala tab: %s failed: %s", "break push line", ban)
    noise.warning("gajjala tab: %s failed: %s", "potential", RuntimeError("other"))
    logging.getLogger("chart_maps.luk.tab").warning("x %s", ban)    # another logger: never filtered
    msgs = [(r.name, r.getMessage()) for r in caplog.records]
    assert msgs.count((D.NOISE_LOGGER, "gajjala tab: break push line failed: mcp_rs never loads live_feed")) == 1
    assert (D.NOISE_LOGGER, "gajjala tab: potential failed: other") in msgs
    assert ("chart_maps.luk.tab", "x mcp_rs never loads live_feed") in msgs


def test_NEGATIVE_a_ban_of_another_module_is_not_noise(guarded, caplog):
    caplog.set_level(logging.WARNING)
    noise = logging.getLogger(D.NOISE_LOGGER)
    for _ in range(2):
        noise.warning("failed: %s", D.BAN_TEXT.format(name="live_hub"))
    assert sum(1 for r in caplog.records if "never loads live_hub" in r.getMessage()) == 2


def test_the_import_ban_text_is_unchanged():
    finder = D._BanFinder()
    with pytest.raises(ImportError, match="^mcp_rs never loads live_feed$"):
        finder.find_spec("live_feed", None)
