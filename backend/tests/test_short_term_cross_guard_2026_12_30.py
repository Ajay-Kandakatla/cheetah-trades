"""Short-Term Cross: what the view may never touch (spec st_cross rev 2 §4 WP-3, 2026-12-30). Research only: no push, order,
gate or rank on another board; no write; no provider call; nothing live imports it; it ships off."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

from short_term_cross import build as B
from short_term_cross import tab as T
from tests import test_short_term_cross_engine_2026_12_30 as EN

BACKEND = Path(__file__).resolve().parents[1]
PKG = BACKEND / "short_term_cross"
VIEW = ("build.py", "tab.py", "api.py")
LIVE_DIRS = ("trading", "push", "setups", "supply_demand", "chart_maps", "sepa", "daytrading", "mcp_rs")
WRITES = {"update_one", "update_many", "replace_one", "insert_one", "insert_many", "delete_one", "delete_many", "bulk_write",
          "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "drop", "create_index", "aggregate", "write_text",
          "write_bytes", "unlink", "mkdir", "open"}
OUT = {"post", "put", "patch", "request", "urlopen", "Session", "Popen", "system", "load_prices", "bulk_snapshot", "market_snapshot"}
NEVER = re.compile(r"\bpush\b(?!,| or)|notify_|send_|alpaca|submit_order|websocket|live_feed|live_hub|gajjala_watch|common_watch|scheduler", re.I)
# every project name the three files import, by the exact name
ALLOWED = {"engine", "vendor", "build", "tab", "chart_maps.bnf_universe.scan_source", "chart_maps.luk.sector_undercuts_build._saved_bars",
           "chart_maps.luk.sector_undercuts_build._closed", "chart_maps.luk.sector_undercuts_build._days",
           "chart_maps.luk.sector_undercuts_build._plain", "chart_maps.luk.undercut_run.stored_splits",
           "chart_maps.fallen_catalysts.company_profiles", "sepa.prices._get_mongo", "catalysts.medical.reaction.is_market_day",
           "chart_maps.ema_reads.ET", "chart_maps.ema_reads.split_reason", "chart_maps.ema_reads", "chart_maps.golden_cross_tab",
           "chart_maps.luk.constants", "auth.is_admin_email", "auth.maybe_current_user", "rotation.api._scrub", "numpy",
           "fastapi.APIRouter", "fastapi.Depends", "fastapi.responses.JSONResponse"}
STDLIB = {"__future__", "argparse", "asyncio", "contextlib", "datetime", "hashlib", "json", "logging", "pathlib", "subprocess", "sys",
          "threading", "time", "typing"}


def text(name):
    return (PKG / name).read_text(encoding="utf-8")


def imports(src):
    out = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names if a.name not in STDLIB}
        elif isinstance(n, ast.ImportFrom) and n.module not in STDLIB:
            out |= {f"{n.module}.{a.name}" if n.module else a.name for a in n.names}
    return out


def calls(src):
    return {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "") for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)}


def names_package(src):
    """The package imported in any form, or started by name."""
    return bool(re.search(r"^\s*(from|import)\s+[\w. ,]*\bshort_term_cross\b", src, re.M) or re.search(r"[\"']short_term_cross\.", src))


# ── it ships off, and nothing live knows it ─────────────────────────────────────────────────────────────────────
def test_the_view_ships_off():
    assert T.ST_CROSS_ON is False and re.findall(r"^ST_CROSS_ON\b.*?=\s*(\w+)", text("tab.py"), re.M) == ["False"]
    assert "environ" not in "".join(text(n) for n in VIEW)


def test_nothing_live_imports_the_package():
    files = [p for d in LIVE_DIRS for p in sorted((BACKEND / d).rglob("*.py"))]
    assert len(files) > 300 and [str(p) for p in files if names_package(p.read_text(encoding="utf-8", errors="replace"))] == []


@pytest.mark.parametrize("src", ["import short_term_cross", "from short_term_cross import tab", "from short_term_cross.engine import arms",
                                 "    from short_term_cross import build as B", "run(['-m', 'short_term_cross.build'])"])
def test_NEG_the_import_scan_sees_each_form(src):
    assert names_package(src) and not names_package("from sepa.short_term import cross")


def test_main_only_mounts_the_router_after_the_research_list():
    lines = [x for x in (BACKEND / "main.py").read_text(encoding="utf-8").splitlines() if "short_term_cross" in x and not x.startswith("#")]
    assert lines == ["from short_term_cross.api import router as short_term_cross_router  # noqa: E402", "app.include_router(short_term_cross_router)"]
    src = (BACKEND / "main.py").read_text(encoding="utf-8")
    assert src.index("include_router(research_watch_router)") < src.index("include_router(short_term_cross_router)")


def test_no_schedule_runs_it():
    cron = (BACKEND / "crontab").read_text(encoding="utf-8")
    assert "short_term_cross" not in cron and "short-term-cross" not in cron


# ── what the three files may do ─────────────────────────────────────────────────────────────────────────────────
def test_every_import_is_on_the_list_and_the_list_holds_nothing_unused():
    assert set().union(*(imports(text(n)) for n in VIEW)) == ALLOWED


@pytest.mark.parametrize("planted", ["import requests", "from push import hooks", "from trading import broker", "from sepa import prices",
                                     "from sepa.prices import load_prices", "from sepa.short_term import bars", "from setups import store"])
def test_NEG_a_planted_import_is_caught(planted):
    assert imports(text("build.py") + "\n" + planted + "\n") - ALLOWED


@pytest.mark.parametrize("name", sorted(p.name for p in PKG.glob("*.py")))
def test_NEG_no_file_names_the_three_banned_modules(name):
    src = text(name)
    assert "key" + "_levels" not in src and "rvol" + "_obs" not in src and not re.search(r"sepa[./]short_term\b", src)


@pytest.mark.parametrize("name", VIEW)
def test_NEG_no_file_writes_asks_a_provider_or_tells_anyone(name):
    assert calls(text(name)) & (WRITES | OUT) == set()
    code = ast.unparse(_without_docs(text(name)))
    assert NEVER.findall(code) == []


def _without_docs(src):
    tree = ast.parse(src)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and ast.get_docstring(n) is not None:
            n.body = n.body[1:] or [ast.Pass()]
    return tree


@pytest.mark.parametrize("planted", ["c.update_one({}, {})", "requests.post('x')", "p.write_text('x')", "prices.load_prices('X')"])
def test_NEG_a_planted_call_is_caught(planted):
    assert calls(text("build.py") + "\n" + planted + "\n") & (WRITES | OUT)


def test_the_tab_starts_one_process_and_only_the_builder():
    assert T._MODULE == "short_term_cross.build" and text("tab.py").count("subprocess.run") == 1
    assert "subprocess" not in text("build.py") + text("api.py")


# ── the words ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_served_words_say_research_and_promise_nothing():
    fx = json.loads(EN.FIXTURE.read_text(encoding="utf-8"))
    strings = [T.TAB_LABEL, T.BANNER, B.NO_READ, B.NO_BARS]
    assert T.BANNER == fx["ready"]["banner"] and T.TAB_LABEL == fx["ready"]["label"] and T.TAB_KEY == fx["ready"]["key"]
    assert "Research" in T.BANNER and "Not measured" in T.BANNER
    assert [s for s in strings if re.search(r"\b(buy|sell|entry|green|signal|bounce|edge|win)\b|\d", s, re.I)] == []
