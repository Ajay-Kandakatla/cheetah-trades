"""Common Watch wiring and source guard (contract 8, traps 30 and 31, 2026-12-26). Covers every file of the package, the
adapters included. The walkers are the Antonacci guard's own (tests/test_antonacci_source_guard.py)."""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_antonacci_source_guard import WRITE_METHODS, _imports, _write_calls

BACKEND = Path(__file__).resolve().parents[1]
PKG = BACKEND / "common_watch"
FILES = sorted(PKG.rglob("*.py"))
IDS = [str(f.relative_to(PKG)) for f in FILES]
MAIN = (BACKEND / "main.py").read_text(encoding="utf-8")
DOC = BACKEND.parent / "docs" / "common_watch" / "common_watch_stage1_2026_12_26.md"
WRITES = WRITE_METHODS | {"save", "remove_one", "ensure_indexes", "claim", "claim_push", "release"}
B_WORD = re.compile("b" + "ounc", re.I)
EMAIL = re.compile(r"[\w.]+@[\w-]+\.\w+")
BANNED = re.compile(r"^(trading|push|fidelity|portfolio|pymongo|motor|requests|httpx|urllib\.request|alpaca\w*|ib_insync|ibapi|twilio|"
                    r"subprocess|yfinance)(\.|$)|(^|\.)(entry_feed|gajjala_watch_list|lanes?|\w*_lane|broker|brokers|broker_alpaca\w*|notify\w*|"
                    r"notifications?|orders?|on_demand)(\.|$)|^chart_maps\.gajjala_watch\.(store|auto|allrules|runseat|loop|build)(\.|$)")


def _rel(tree):
    """Relative imports, as absolute names under common_watch."""
    return {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level}


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_no_order_push_lane_feed_client_or_fetch_import(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert sorted(m for m in _imports(tree) if BANNED.search(m)) == []
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert [s for s in strings if re.fullmatch(r"trading\.[\w.]+|push\.[\w.]+|chart_maps\.entry_feed[\w.]*", s)] == []


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_no_write_no_scan_start(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert _write_calls(tree) == []
    called = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
              for n in ast.walk(tree) if isinstance(n, ast.Call)}
    assert called & (WRITES | {"start_scan", "latest_qualifiers", "run_scan", "is_bull_regime", "send_push"}) == set()


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_words(path):
    src = path.read_text(encoding="utf-8")
    assert not B_WORD.search(src) and not EMAIL.search(src)


@pytest.mark.parametrize("src", [
    "from trading import gajjala_entry", "def f():\n    import trading.pounce.gates", "from push import hooks",
    "from chart_maps import entry_feed", "from chart_maps.entry_feed.read import x", "import pymongo", "import requests",
    "from chart_maps.gajjala_watch import store", "from chart_maps.gajjala import on_demand", "import subprocess",
    "from urllib.request import urlopen", "from trading import broker_alpaca"])
def test_NEGATIVE_the_guard_catches(src):
    assert [m for m in _imports(ast.parse(src)) if BANNED.search(m)]


def test_NEGATIVE_the_guard_lets_the_read_layer_through():
    src = ("from chart_maps.gajjala import store, tab, alerts, potential, card_frames\nfrom chart_maps.luk import tab\n"
           "from sepa import deal_status\nfrom sepa.short_term import build\nfrom chart_maps.gajjala_watch import api, payload\n"
           "from patterns import scan\n")
    assert [m for m in _imports(ast.parse(src)) if BANNED.search(m)] == []


def test_the_package_modules_exist():
    assert {"__init__.py", "constants.py", "schema.py", "states.py", "rank.py", "folds.py", "build.py", "api.py"} <= set(IDS)


def test_build_and_api_never_import_an_adapter_at_module_level():
    for name in ("build.py", "api.py", "constants.py", "schema.py", "states.py", "rank.py", "folds.py"):
        tree = ast.parse((PKG / name).read_text(encoding="utf-8"))
        top = {a.name for n in tree.body if isinstance(n, ast.ImportFrom) and n.level for a in n.names}
        assert "adapters" not in top and "exits" not in top and "frames" not in top, name


def _fresh(code: str) -> list:
    out = subprocess.run([sys.executable, "-c", code + "\nimport json, sys\nprint(json.dumps(sorted(sys.modules)))"],
                         cwd=str(BACKEND), capture_output=True, text=True, timeout=300,
                         env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin", "HOME": str(Path.home())})
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_importing_the_routes_starts_nothing_and_loads_no_adapter_and_no_lane():
    loaded = _fresh("import threading\nimport common_watch.api, common_watch.build\n"
                    "assert not [t for t in threading.enumerate() if t.name.startswith('common_watch')]")
    assert "common_watch.api" in loaded and not [m for m in loaded if m.startswith("common_watch.adapters")]
    assert not [m for m in loaded if m == "trading.gajjala_entry" or m.startswith("chart_maps.entry_feed")]


def test_importing_every_module_leaves_the_lane_unloaded():
    mods = ["common_watch" + "".join("." + p for p in f.relative_to(PKG).with_suffix("").parts if p != "__init__")
            for f in FILES]
    loaded = _fresh(f"import importlib\nfor m in {mods!r}:\n    importlib.import_module(m)")
    assert "trading.gajjala_entry" not in loaded


def test_main_carries_the_router_once_after_the_loud_router():
    imp = [i for i, ln in enumerate(MAIN.splitlines()) if ln.startswith("from common_watch.api import router as common_watch_router")]
    inc = [i for i, ln in enumerate(MAIN.splitlines()) if ln == "app.include_router(common_watch_router)"]
    loud = MAIN.splitlines().index("app.include_router(gajjala_loud_router)")
    assert imp == [loud + 1] and inc == [loud + 2]


def test_the_doc_page_says_what_it_is():
    txt = DOC.read_text(encoding="utf-8")
    assert "2026-12-26" in txt and "COMMON_WATCH_ON" in txt and "No proven edge" in txt
    assert not B_WORD.search(txt) and not EMAIL.search(txt)
