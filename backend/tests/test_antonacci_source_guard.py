"""Antonacci tab — wiring and source guard (spec antonacci 2026-12-24 §3, §8 PR 3 WP-K). Negative cases say NEGATIVE.

1. `main.py` carries the router line once; `/sepa/antonacci` is matched by that router and by no other route the app
   registers (checked through starlette's own path compiler over every `@app.*` route and every included router's
   routes, prefixes included). The router is one GET route.
2. Through the wired router: switch off (`ANTONACCI_ON` False, the shipped value) answers `{"state":"off"}` and the
   build is never called; signed out is 401; the switch is read per call.
3. Every module of `backend/sepa/antonacci/` imports no broker, push, lane, alert sender or Mongo client — directly
   (module level and lazy imports inside functions) or transitively (each imported module loaded in a clean
   subprocess) — and makes no Mongo write call, no forced price-cache rewrite and no file write.
4. Every switch ships False. No b-word anywhere in the package.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
PKG = BACKEND / "sepa" / "antonacci"
FILES = sorted(PKG.glob("*.py"))
MAIN_SRC = (BACKEND / "main.py").read_text(encoding="utf-8")
ROUTE = "/sepa/antonacci"
IMPORT_LINE = "from sepa.antonacci.api import router as sepa_antonacci_router  # noqa: E402"
INCLUDE_LINE = "app.include_router(sepa_antonacci_router)"

# broker / orders, push / alerts / notifications, trading lanes, account data, Mongo clients
BANNED_TOP = re.compile(r"^(trading|push|fidelity|portfolio|common_watch|alpaca|alpaca_trade_api|ib_insync|ibapi|"
                        r"twilio|pywebpush|pymongo|motor)(\.|$)")
BANNED_SEGMENT = re.compile(r"(^|\.)(\w*_lane|lanes?|\w*_alerts?|alerts?|notify\w*|notifications?|broker\w*)(\.|$)")
WRITE_METHODS = {"insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
                 "bulk_write", "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "create_index",
                 "create_indexes", "drop", "drop_collection", "drop_index", "rename", "write_text", "write_bytes"}
B_WORD = re.compile("b" + "ounc", re.I)


def banned_module(name: str) -> bool:
    return bool(BANNED_TOP.match(name) or BANNED_SEGMENT.search(name))


# ═════════════════════════════════════════ 1. main.py wiring and route order ═════════════════════════════════════════
_METHODS = {"get", "post", "put", "delete", "patch", "head", "options", "api_route", "websocket"}


def _decorated_paths(tree, owner: str):
    """(lineno, path) for every `@<owner>.<method>("path")` decorator in the tree."""
    out = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in n.decorator_list:
                if (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in _METHODS
                        and isinstance(d.func.value, ast.Name) and d.func.value.id == owner and d.args
                        and isinstance(d.args[0], ast.Constant) and isinstance(d.args[0].value, str)):
                    out.append((n.lineno, d.args[0].value))
    return out


def _router_prefix(tree) -> str:
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "router" for t in n.targets) \
                and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", getattr(n.value.func, "attr", "")) == "APIRouter":
            for kw in n.value.keywords:
                if kw.arg == "prefix" and isinstance(kw.value, ast.Constant):
                    return kw.value.value
    return ""


def _module_file(mod: str):
    base = BACKEND.joinpath(*mod.split("."))
    for p in (base.with_suffix(".py"), base / "__init__.py"):
        if p.exists():
            return p
    return None


def registrations(main_src: str):
    """Every route the app registers, as (lineno in main.py, full path, origin). `origin` is "main" for an `@app.*`
    route, else the router module included at that line. Includes with an explicit `prefix=` are honoured."""
    tree = ast.parse(main_src)
    alias_to_mod = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            for a in n.names:
                if a.name == "router":
                    alias_to_mod[a.asname or a.name] = n.module
    regs = [(ln, p, "main") for ln, p in _decorated_paths(tree, "app")]
    for n in ast.walk(tree):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "include_router"
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "app" and n.args
                and isinstance(n.args[0], ast.Name) and n.args[0].id in alias_to_mod):
            mod = alias_to_mod[n.args[0].id]
            extra = next((kw.value.value for kw in n.keywords if kw.arg == "prefix" and isinstance(kw.value, ast.Constant)), "")
            f = _module_file(mod)
            if f is None:
                continue
            rt = ast.parse(f.read_text(encoding="utf-8"))
            pre = extra + _router_prefix(rt)
            regs.extend((n.lineno, pre + p, mod) for _ln, p in _decorated_paths(rt, "router"))
    return sorted(regs)


def matching(regs, url: str = ROUTE):
    from starlette.routing import compile_path
    return [r for r in sorted(regs) if compile_path(r[1])[0].match(url)]          # registration order


def test_main_carries_the_router_line_once():
    assert MAIN_SRC.count(IMPORT_LINE) == 1
    assert MAIN_SRC.count(INCLUDE_LINE) == 1
    assert MAIN_SRC.index(IMPORT_LINE) < MAIN_SRC.index(INCLUDE_LINE)
    assert MAIN_SRC.index("app.include_router(sepa_short_term_router)") < MAIN_SRC.index(INCLUDE_LINE)


def test_the_route_is_matched_by_the_antonacci_router_and_nothing_else():
    regs = registrations(MAIN_SRC)
    assert len(regs) > 300                                   # the walk sees the app's routes, not an empty list
    assert {"/sepa/short-term", "/sepa/dual-momentum", "/sepa/scan"} <= {p for _l, p, _o in regs}
    hits = matching(regs)
    assert [(p, o) for _l, p, o in hits] == [(ROUTE, "sepa.antonacci.api")]


def test_NEGATIVE_a_catch_all_registered_earlier_would_be_caught():
    regs = registrations(MAIN_SRC)
    first = min(l for l, _p, o in regs if o == "sepa.antonacci.api")
    shadow = regs + [(first - 1, "/sepa/{symbol}", "main")]
    hits = matching(shadow)
    assert len(hits) == 2 and hits[0][1] == "/sepa/{symbol}"
    assert matching(regs + [(1, "/sepa/{a}/{b}", "main")]) == matching(regs)     # a two-segment route does not match


def test_NEGATIVE_a_main_without_the_include_registers_no_antonacci_route():
    src = MAIN_SRC.replace(INCLUDE_LINE, "pass")
    assert matching(registrations(src)) == []
    pre = MAIN_SRC.replace(INCLUDE_LINE, 'app.include_router(sepa_antonacci_router, prefix="/x")')
    assert matching(registrations(pre)) == []                # a prefix moves it off /sepa/antonacci, and the walk sees it


def test_the_router_is_one_get_route():
    """Pin updated 2026-12-25 (P5): the router is exactly the two intended GET routes, the board and the swing card's
    lazy timing tab; both answer {"state": "off"} while ANTONACCI_ON is False (tests/test_antonacci_timing_2026_12_25)."""
    from sepa.antonacci import api as A
    assert [(r.path, sorted(r.methods)) for r in A.router.routes] == [(ROUTE, ["GET"]),
                                                                       (ROUTE + "/timing/{symbol}", ["GET"])]


def test_NEGATIVE_both_routes_answer_off_with_the_switch_off(client, monkeypatch):
    from sepa.antonacci import build as BLD
    from sepa.antonacci import constants as K

    def boom(*a, **k):
        raise AssertionError("built with the switch off")
    monkeypatch.setattr(BLD, "build_reply", boom)
    monkeypatch.setattr(BLD, "timing_reply", boom)
    assert K.ANTONACCI_ON is False
    for url in (ROUTE, ROUTE + "/timing/CART", ROUTE + "/timing/CART?industry_filter=true"):
        assert client.get(url, headers=HDR).json() == {"state": "off"}, url


# ═════════════════════════════════════════ 2. through the wired router ═════════════════════════════════════════════
HDR = {"X-User-Email": "reader@example.com"}


@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from sepa.antonacci import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


@pytest.fixture
def no_build(monkeypatch):
    from sepa.antonacci import build as BLD
    calls = []

    def boom(**k):
        calls.append(k)
        raise AssertionError("the build ran with the switch off")
    monkeypatch.setattr(BLD, "build_reply", boom)
    return calls


def test_switch_off_answers_off_and_never_builds(client, no_build):
    from sepa.antonacci import constants as K
    assert K.ANTONACCI_ON is False
    r = client.get(ROUTE, headers=HDR)
    assert r.status_code == 200 and r.json() == {"state": "off"}
    assert client.get(ROUTE + "?industry_filter=true", headers=HDR).json() == {"state": "off"}
    assert no_build == []


def test_NEGATIVE_signed_out_is_refused(client, no_build):
    assert client.get(ROUTE).status_code == 401
    assert no_build == []


def test_NEGATIVE_the_switch_is_read_per_call(client, monkeypatch):
    from sepa.antonacci import build as BLD
    from sepa.antonacci import constants as K
    monkeypatch.setattr(BLD, "build_reply", lambda **k: {"state": "ready", "industry_filter": k["industry_filter"]})
    assert client.get(ROUTE, headers=HDR).json() == {"state": "off"}
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    assert client.get(ROUTE, headers=HDR).json() == {"state": "ready", "industry_filter": False}
    monkeypatch.setattr(K, "ANTONACCI_ON", False)
    assert client.get(ROUTE, headers=HDR).json() == {"state": "off"}


# ═════════════════════════════════════════ 3. the package's imports and writes ════════════════════════════════════
def _imports(tree):
    """Every absolute module name an import statement names (module level and inside functions); `from a import b`
    yields both `a` and `a.b` (b may be a submodule)."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            out.add(n.module)
            out.update(f"{n.module}.{a.name}" for a in n.names)
    return out


def _write_calls(tree):
    bad = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
        if name in WRITE_METHODS:
            bad.append(name)
        if name == "load_prices" and any(kw.arg == "force" for kw in n.keywords):
            bad.append("load_prices(force=...)")
        if name == "open":
            mode = n.args[1] if len(n.args) > 1 else next((kw.value for kw in n.keywords if kw.arg == "mode"), None)
            if mode is not None and not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)
                                         and set(mode.value) <= set("rbt")):
                bad.append("open(..., write mode)")
    return bad


def test_the_guard_covers_the_package_files():
    names = {f.name for f in FILES}
    assert {"__init__.py", "api.py", "build.py", "candidates.py", "market.py", "momentum.py", "channel.py", "tri.py",
            "constants.py"} <= names


@pytest.mark.parametrize("path", FILES, ids=[f.name for f in FILES])
def test_no_broker_push_lane_or_mongo_import(path):
    mods = _imports(ast.parse(path.read_text(encoding="utf-8")))
    assert sorted(m for m in mods if banned_module(m)) == [], path.name


@pytest.mark.parametrize("path", FILES, ids=[f.name for f in FILES])
def test_no_mongo_write_no_forced_cache_rewrite_no_file_write(path):
    assert _write_calls(ast.parse(path.read_text(encoding="utf-8"))) == [], path.name


@pytest.mark.parametrize("src", [
    "from trading import broker_alpaca", "import trading.auto_entry", "from trading.options_lane import x",
    "import push.hooks", "from push import send", "from sepa import price_alerts", "import sepa.pivot_alerts",
    "from fidelity import orders", "import pymongo", "from motor.motor_asyncio import AsyncIOMotorClient",
    "def f():\n    from trading.gajjala_entry import run", "import alpaca_trade_api", "from common_watch import risk",
])
def test_NEGATIVE_the_import_guard_catches_a_banned_import(src):
    assert any(banned_module(m) for m in _imports(ast.parse(src))), src


def test_NEGATIVE_the_import_guard_lets_the_house_read_layer_through():
    src = ("from sepa import prices, eligibility, deal_status, bills\nfrom sepa.short_term import build, filters\n"
           "from setups import universe\nfrom rotation.tracker import SECTOR_ETF\nimport pandas\n")
    assert [m for m in _imports(ast.parse(src)) if banned_module(m)] == []


@pytest.mark.parametrize("src", [
    "db.antonacci_journal.insert_one({})", "c.update_one({}, {'$set': {}}, upsert=True)", "c.bulk_write([])",
    "c.find_one_and_update({}, {})", "c.create_index('x')", "c.delete_many({})", "prices.load_prices(['A'], force=True)",
    "open(p, 'w')", "open(p, mode='a')", "Path(p).write_text('x')",
])
def test_NEGATIVE_the_write_guard_catches_a_write(src):
    assert _write_calls(ast.parse(src)), src


def test_NEGATIVE_the_write_guard_lets_reads_through():
    src = "c.find({}, {'_id': 0})\nc.find_one({})\nopen(p)\nopen(p, 'rb')\nprices.load_prices(['A'])\njson.loads(s)"
    assert _write_calls(ast.parse(src)) == []


def test_transitively_no_broker_push_lane_or_mongo_client_is_loaded():
    """Import every module the package's import statements name (lazy ones included) in a clean interpreter, then list
    what got loaded. A fresh process: this test run may already hold other modules."""
    names = set()
    for f in FILES:
        names |= _imports(ast.parse(f.read_text(encoding="utf-8")))
    names.update(f"sepa.antonacci.{f.stem}" for f in FILES if f.stem != "__init__")
    code = ("import importlib, json, sys\n"
            f"for m in {sorted(names)!r}:\n"
            "    try:\n        importlib.import_module(m)\n    except ImportError:\n        pass\n"
            "print(json.dumps(sorted(sys.modules)))\n")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True,
                         env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin", "HOME": str(Path.home())},
                         timeout=300)
    assert out.returncode == 0, out.stderr[-2000:]
    loaded = json.loads(out.stdout.strip().splitlines()[-1])
    assert "sepa.antonacci.build" in loaded and "sepa.short_term.build" in loaded      # the walk really loaded them
    assert [m for m in loaded if banned_module(m)] == []


# ═════════════════════════════════════════ 4. switches and words ═══════════════════════════════════════════════════
def test_every_switch_ships_false():
    tree = ast.parse((PKG / "constants.py").read_text(encoding="utf-8"))
    from sepa.antonacci import constants as K
    assigned = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
                if isinstance(t, ast.Name) and t.id in K.FLAGS and isinstance(n.value, ast.Constant)}
    assert assigned == {k: False for k in K.FLAGS}
    assert set(K.FLAGS) == {"DM_V2_ON", "ANTONACCI_ON", "ANTONACCI_STORE_ON"}


@pytest.mark.parametrize("path", FILES + [PKG / "deal_checks.json", PKG / "industry_map.json"],
                         ids=[f.name for f in FILES] + ["deal_checks.json", "industry_map.json"])
def test_no_b_word_in_the_package(path):
    assert not B_WORD.search(path.read_text(encoding="utf-8")), path.name


def test_NEGATIVE_the_b_word_guard_sees_it():
    assert B_WORD.search("a quick " + "B" + "ounce") and not B_WORD.search("a reversal")


# ═════════════════════════════════════ 5. the split-coverage probe (2026-12-25) ════════════════════════════════════
PROBE = BACKEND / "scripts" / "split_coverage_probe.py"


def _probe():
    import importlib.util
    spec = importlib.util.spec_from_file_location("split_coverage_probe", PROBE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_split_coverage_probe_is_read_only():
    tree = ast.parse(PROBE.read_text(encoding="utf-8"))
    assert _write_calls(tree) == []
    # its one Mongo client is the probe's own read-only handle (finds only); nothing else banned
    assert sorted(m for m in _imports(tree) if banned_module(m) and not m.startswith("pymongo")) == []


class _Coll:
    def __init__(self, docs):
        self.docs, self.finds = docs, 0

    def find(self, q, proj=None):
        self.finds += 1
        ids = (q.get("_id") or {}).get("$in")
        return [d for d in self.docs if ids is None or d["_id"] in ids]


def test_the_probe_counts_by_record_with_one_find():
    db = {"si_share_basis": _Coll([{"_id": "A", "splits": {"status": "ok", "rows": []}},
                                   {"_id": "B", "splits": {"status": "ok", "rows": [{"x": 1}]}},
                                   {"_id": "C"}, {"_id": "state|x"}])}
    got = _probe().classify(db, ["a", "B", "C", "D", "", None])
    assert got["n"] == 4 and db["si_share_basis"].finds == 1
    assert got["counts"] == {"splits_status=ok|rows=none": 1, "splits_status=ok|rows=yes": 1,
                             "record_no_splits_subdoc": 1, "no_record": 1}


def test_NEGATIVE_the_probe_never_counts_a_state_row_or_an_etf(monkeypatch):
    db = {"si_share_basis": _Coll([{"_id": "A", "splits": {"status": "failed"}}, {"_id": "state|x", "splits": {}}])}
    assert _probe().by_status(db) == {"failed": 1}
    from sepa.antonacci import channel as C
    monkeypatch.setattr(C, "industry_etf", lambda lab, imap: {"etf": imap.get(lab)})
    imap = {"Semiconductors": "SMH"}
    rows = [{"symbol": "NVDA", "industry": "Semiconductors"}, {"symbol": "SMH", "industry": "Semiconductors"},
            {"symbol": "X", "industry": "Semiconductors", "is_etf": True}, {"symbol": "Y", "industry": None},
            {"symbol": "Z", "industry": "Unmapped"}]
    assert _probe().antonacci_stocks(rows, imap) == ["NVDA"]


def test_the_probe_reports_interval_coverage_the_reasons_and_the_read_that_would_close_the_gap():
    """2026-12-25: a good status is not coverage. Pure part of the probe, on the engine's own evidence shape."""
    from datetime import date

    from sepa import eligibility as E
    from sepa import split_coverage as SC
    P = _probe()

    def ev(sym, since=None, read="2026-12-24T19:00:00Z", status="ok"):
        rec = None if since is None else {"status": status, "since": since, "read_at": read, "rows": []}
        return E.SplitRows([], SC.Evidence(sym, rec, {}))
    after = date(2026, 12, 11)
    rows = {"AA": ev("AA", "2026-01-02"), "BB": ev("BB", "2026-12-20"), "CC": ev("CC"), "SATS": ev("SATS", "2026-01-02"),
            "DD": ev("DD", "2026-01-02", read="2026-12-22T19:00:00Z"), "NOBARS": ev("NOBARS", "2026-01-02")}
    got = P.coverage(list(rows), {s: after for s in rows if s != "NOBARS"}, date(2026, 12, 24), rows)
    assert (got["n"], got["covered"], got["blocked"]) == (6, 1, 5)
    assert got["reasons"] == {"starts_late": 1, "never_looked_up": 1, "unmapped": 1, "not_read_since": 1,
                              "no_closed_bars": 1}
    g = got["gap"]
    assert g["names_closed_by_a_market_wide_read"] == 3 and g["names_left_blocked"] == 1      # SATS: unmapped
    assert g["from_for_all_of_them"] == "2026-12-14" and g["from_for_the_not_read_since_names_only"] == "2026-12-23"


def test_NEGATIVE_the_probe_counts_only_day_docs_that_prove_their_day():
    doc = {"_id": "corp|2026-12-23", "date": "2026-12-23", "splits": [["A", 1, 2]], "n_split": 1, "after_open": True,
           "read_at": "2026-12-23T18:00:00+00:00"}
    early = dict(doc, _id="corp|2026-12-24", date="2026-12-24", read_at="2026-12-24T12:00:00+00:00", after_open=False)
    assert _probe().days_on_file([doc, early]) == {"stored": 2, "proving": ["2026-12-23"], "splits": 1,
                                                   "splits_a_day": 1.0}
