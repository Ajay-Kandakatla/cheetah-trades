"""🥇 Luk undercut / reclaim — what it must never touch (spec luk-undercut §4 W3, 2026-12-30).

1. The package's five modules and the route name no way to tell, trade, judge or seat anything, and no other store.
2. The read-only outside server does not know the collection.
3. The switches ship off and the five limits ship unset, in the SOURCE.
4. Nothing served carries a banned word; the title says "unmeasured", the fold "not a signal".
5. The A+ path is byte for byte the base: a git diff from the base commit to the last commit that touched this file.
"""
from __future__ import annotations

import ast
import inspect
import json
import re
from pathlib import Path

import pytest

from chart_maps import api as API
from chart_maps.luk import constants as LC
from chart_maps.luk import undercut_view as UV
from tests.test_luk_source_guard import B_WORD, EDGE, string_literals
from tests.test_sst_live_unchanged import _changed_between, _git

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
LUK_DIR = BACKEND / "chart_maps" / "luk"
THIS = "backend/tests/test_luk_undercut_guards_2026_12_30.py"
BASE_COMMIT = "96606568"
MODULES = ["undercut.py", "undercut_cohorts.py", "undercut_run.py", "undercut_store.py", "undercut_view.py"]
FORBIDDEN = ("push", "notify_", "send_", "alpaca", "submit_order", "luk_alerts", "alerts_coll", "upsert_ledger", "grade",
             "websocket", "gajjala_watch", "common_watch", "evict")
SWITCHES = ("LUK_UNDERCUT_ON", "LUK_UNDERCUT_GOLDEN_BARS_ON")
LIMITS = ("LUK_UNDERCUT_TOLERANCE_PCT", "LUK_UNDERCUT_MIN_DEPTH_PCT", "LUK_UNDERCUT_MAX_BARS",
          "LUK_UNDERCUT_REARM", "LUK_UNDERCUT_COOLDOWN_SEC")
SERVED_BANNED = re.compile(r"\b(buy|entry)\b", re.I)


def text(name: str) -> str:
    return (LUK_DIR / name).read_text(encoding="utf-8")


def hits(src: str) -> list:
    return [w for w in FORBIDDEN if w in src.lower()]


# ── 1 the package ──────────────────────────────────────────────────────────────────────────────────────────────
def test_the_package_is_exactly_these_five_modules():
    assert sorted(p.name for p in LUK_DIR.glob("undercut*.py")) == MODULES


@pytest.mark.parametrize("name", MODULES)
def test_no_module_names_a_way_to_tell_trade_or_judge(name):
    assert hits(text(name)) == []


def test_the_route_names_none_either_and_is_a_get():
    src = inspect.getsource(API.chart_maps_undercut)
    assert hits(src) == [] and "undercut_run" not in src and "after_pass" not in src
    route = [r for r in API.router.routes if getattr(r, "path", "") == "/chart-maps/undercut"]
    assert len(route) == 1 and route[0].methods == {"GET"}


def test_the_hook_in_the_pass_names_none_either():
    from chart_maps.luk import run as LR
    assert hits(inspect.getsource(LR._undercut_step)) == []
    assert "undercut" not in inspect.getsource(LR._finish) + inspect.getsource(LR._finish_on_demand)


@pytest.mark.parametrize("planted", ["from push import hooks", "from trading import alpaca", "C = 'luk_alerts'",
                                     "import websockets", "from chart_maps import gajjala_watch", "def send_it(): pass"])
def test_negative_a_planted_name_is_caught(planted):
    assert hits(text("undercut_run.py") + "\n" + planted + "\n")


def test_only_the_store_names_the_collection_and_only_that_one():
    """Every collection name in the package's strings: `luk_undercut`, in the store module alone."""
    named = {n: {s for s in string_literals(text(n)) if re.fullmatch(r"(luk|gajjala)_[a-z_0-9]+", s)} for n in MODULES}
    assert named.pop("undercut_store.py") == {"luk_undercut"}
    assert {s for v in named.values() for s in v} <= {"luk_pass"}, "a cohort key, not a collection"


def test_only_the_store_writes_and_only_the_runner_calls_the_writers():
    calls = {n: {node.func.attr for node in ast.walk(ast.parse(text(n)))
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)} for n in MODULES}
    raw = {"update_one", "update_many", "replace_one", "insert_one", "insert_many", "delete_one", "delete_many",
           "bulk_write", "find_one_and_update", "find_one_and_replace", "drop", "create_index"}
    assert {n: sorted(c & raw) for n, c in calls.items() if c & raw} == {
        "undercut_store.py": ["create_index", "replace_one", "update_one"]}
    writers = {"claim", "write_members", "write_status", "ensure_index"}
    assert {n for n, c in calls.items() if c & writers} == {"undercut_run.py"}


# what the five modules may import, module by module name: anything else (alerts, ledger grading, a sender) is red
ALLOWED = {
    "__future__.annotations", "typing.Callable", "typing.NamedTuple", "typing.Optional", "datetime.date", "datetime.datetime",
    "datetime.time", "datetime.timedelta", "datetime.timezone", "zoneinfo.ZoneInfo", "logging", "os", "time", "requests",
    "pymongo.errors.DuplicateKeyError", "daytrading.data.ET_RTH_OPEN", "catalysts.medical.reaction.prev_market_day",
    "catalysts.medical.reaction.rth_close_time", "chart_maps.board", "chart_maps.ema_reads", "chart_maps.golden_cross_tab",
    "chart_maps.gajjala.constants", "chart_maps.gajjala.store", "chart_maps.gajjala.tab", "chart_maps.gajjala.ledger._D",
    "chart_maps.gajjala.ledger._num", "chart_maps.gajjala.ledger._px", "chart_maps.luk.bars", "chart_maps.luk.constants",
    "chart_maps.luk.detectors", "chart_maps.luk.shorts", "chart_maps.luk.tab", "chart_maps.luk.tab.session_for",
    "chart_maps.luk.undercut", "chart_maps.luk.undercut.DAILY_STAGE", "chart_maps.luk.undercut.KINDS",
    "chart_maps.luk.undercut.STAGES", "chart_maps.luk.undercut_cohorts", "chart_maps.luk.undercut_cohorts.GOLDEN",
    "chart_maps.luk.undercut_run.SCALED_KINDS", "chart_maps.luk.undercut_store", "companies.store.get_many_cached",
    "rotation.heat", "sepa.context_refresh", "short_interest.share_basis.SB_COLL", "supply_demand.index_ema._cents"}
STORE_HELPERS = {"_coll", "_utc", "_iso"}                       # of the shared store module: no store object, no writer
TELLS = re.compile(r"alert|push|notif|ledger|grade|mcp|broker|order_", re.I)
DYNAMIC = {"__import__", "import_module", "exec", "eval"}
OUTGOING = {"post", "put", "patch", "delete", "request", "urlopen", "Session"}


def offences(src: str) -> list:
    """Imports off the list, and names or calls that could tell, trade, judge or send, by syntax tree."""
    out = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            out += [a.name for a in node.names if a.name not in ALLOWED]
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(["chart_maps", "luk"][:3 - node.level]) if node.level else ""
            mod = ".".join(p for p in (base, node.module) if p)
            out += [f"{mod}.{a.name}" for a in node.names if f"{mod}.{a.name}" not in ALLOWED]
        elif isinstance(node, ast.Attribute):
            if TELLS.search(node.attr) or node.attr in DYNAMIC | OUTGOING:
                out.append(node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == "GS" and node.attr not in STORE_HELPERS:
                out.append(f"GS.{node.attr}")
        elif isinstance(node, ast.Name) and (TELLS.search(node.id) or node.id in DYNAMIC):
            out.append(node.id)
    return out


@pytest.mark.parametrize("name", MODULES)
def test_every_import_is_on_the_list_and_nothing_tells_anybody(name):
    assert offences(text(name)) == []


def test_the_import_list_holds_nothing_that_is_not_used():
    used = set()
    for n in MODULES:
        for node in ast.walk(ast.parse(text(n))):
            if isinstance(node, ast.Import):
                used |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                base = ".".join(["chart_maps", "luk"][:3 - node.level]) if node.level else ""
                used |= {".".join(p for p in (base, node.module, a.name) if p) for a in node.names}
    assert ALLOWED - used == set()


@pytest.mark.parametrize("planted", [
    "from . import alerts as AL\nAL.run_pass({}, {}, None, None, store=None)", "from .alerts import run_pass",
    "from chart_maps.luk import alerts", "from chart_maps.gajjala import alerts as X", "import chart_maps.luk.alerts",
    "from . import ledger as LG", "from chart_maps.gajjala.ledger import grade_step", "from push import hooks",
    "from mcp_rs import events", "import mcp_rs.events", "from trading import broker", "from . import store as ST",
    "from . import short_gate", "import importlib", "__import__('push')", "UC.AL.run_alerts()", "LT.push_text()",
    "requests.post('x')", "GS.default().alerts_coll()", "GS.default()", "from .. import alerts"])
@pytest.mark.parametrize("name", MODULES)
def test_negative_a_planted_call_is_caught_in_every_module(name, planted):
    assert offences(text(name) + "\n" + planted + "\n")


# ── 2 the outside server ───────────────────────────────────────────────────────────────────────────────────────
def test_the_read_only_server_does_not_know_the_rows():
    files = sorted((BACKEND / "mcp_rs").glob("*.py"))
    assert files and [f.name for f in files if "undercut" in f.read_text(encoding="utf-8")] == []


# ── 3 the constants ship off ───────────────────────────────────────────────────────────────────────────────────
def _literal(name: str):
    tree = ast.parse(text("constants.py"))
    got = [n.value for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == name]
    assert len(got) == 1, name
    return ast.literal_eval(got[0])


@pytest.mark.parametrize("name", SWITCHES)
def test_the_switches_are_false_in_the_source(name):
    assert _literal(name) is False and getattr(LC, name) is False


@pytest.mark.parametrize("name", LIMITS)
def test_the_limits_are_none_in_the_source(name):
    assert _literal(name) is None and getattr(LC, name) is None


def test_the_other_constants_and_the_luk_mode():
    from chart_maps.gajjala import constants as GC
    assert _literal("LUK_UNDERCUT_COHORTS") == LC.LUK_UNDERCUT_COHORTS == ("luk_pass",)
    assert LC.LUK_UNDERCUT_TTL_DAYS == GC.LEDGER_TTL_DAYS and "LUK_UNDERCUT_TTL_DAYS = GC.LEDGER_TTL_DAYS" in text("constants.py")
    assert _literal("LUK_UNDERCUT_QQQ_TIMEOUT_SEC") == 3
    assert LC.LUK_UNDERCUT_ROWS_SHOWN == GC.TILE_LIMIT_DEFAULT
    assert LC.LUK_PUSH_MODE == "shadow"
    assert not [n for n in dir(LC) if n.startswith("LUK_UNDERCUT_")
                and n not in SWITCHES + LIMITS + ("LUK_UNDERCUT_COHORTS", "LUK_UNDERCUT_QQQ_TIMEOUT_SEC",
                                                  "LUK_UNDERCUT_ROWS_SHOWN", "LUK_UNDERCUT_TTL_DAYS")]


# ── 4 the words ────────────────────────────────────────────────────────────────────────────────────────────────
def _served() -> list:
    from tests import test_luk_undercut_view_2026_12_30 as TV
    out: list = []

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str):
            out.append(x)
    for which in ("luk_pass", "golden_cross"):
        walk(UV._payload(which, "", None, TV.NOW, status=TV.fixture_status(), members_doc=TV.members_doc(),
                         evs=TV.fixture_events()))
    walk(UV.unavailable(UV.FAULT_TEXT, now=TV.NOW))
    return out + string_literals(text("undercut_view.py"))


def test_no_served_string_carries_a_banned_word(monkeypatch):
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", ("luk_pass", "golden_cross"))      # the most words the page can serve
    served = _served()
    assert len(served) > 300
    assert [s for s in served if B_WORD.search(s) or EDGE.search(s) or SERVED_BANNED.search(s)] == []


def test_negative_the_word_check_bites():
    assert SERVED_BANNED.search("a Buy here") and SERVED_BANNED.search("the entry") and not SERVED_BANNED.search("buyer")


def test_the_title_and_the_fold_say_what_it_is():
    assert "unmeasured" in UV.TITLE and "not a signal" in UV.fold()[0] and "UNMEASURED" in UV.fold()[0]
    assert json.dumps(UV.OFF, ensure_ascii=False) == '{"state": "off", "title": "Undercut · reclaim"}'


# ── 5 the A+ path is the base's ────────────────────────────────────────────────────────────────────────────────
LUK_SAME = ("detectors", "alerts", "screens", "tiers", "tier_boxes", "shorts", "short_gate", "short_cards", "short_ledger",
            "ledger", "aplus_rows", "playbook", "daily", "bars", "store", "tab", "variant", "on_demand", "card_frames",
            "charts", "market_state", "tape")
SAME_FILES = tuple(f"backend/chart_maps/luk/{n}.py" for n in LUK_SAME) + (
    "backend/chart_maps/luk/verified_rules.json", "backend/chart_maps/ema_reads.py", "backend/chart_maps/golden_cross_tab.py",
    "backend/chart_maps/board.py", "backend/crontab")
SAME_DIRS = ("backend/chart_maps/gajjala/", "backend/chart_maps/gajjala_watch/", "backend/common_watch/", "backend/push/",
             "backend/mcp_rs/", "backend/trading/")


def touched(paths) -> list:
    return [p for p in paths if p in SAME_FILES or p.startswith(SAME_DIRS)]


def _changed() -> list:
    """Base → the last commit that touched this file; the working tree while this file is not committed as it is."""
    tip = "" if _git("status", "--porcelain", "--", THIS).strip() else _git("log", "-1", "--format=%H", "--", THIS).strip()
    if tip:
        return _changed_between(BASE_COMMIT, tip)
    return sorted(set(_git("diff", "--name-only", BASE_COMMIT).split())
                  | set(_git("ls-files", "--others", "--exclude-standard").split()))


def test_the_a_plus_path_and_the_watch_lists_are_untouched():
    changed = _changed()
    assert touched(changed) == []
    assert "backend/chart_maps/luk/run.py" in changed, "not vacuous: the range holds this work"


def test_every_guarded_path_exists_at_the_base():
    at_base = _git("ls-tree", "-r", "--name-only", BASE_COMMIT).split()
    assert [p for p in SAME_FILES if p not in at_base] == []
    assert [d for d in SAME_DIRS if not any(p.startswith(d) for p in at_base)] == []


def test_negative_the_path_check_bites():
    assert touched(["backend/chart_maps/luk/detectors.py", "backend/push/x.py", "backend/chart_maps/luk/run.py"]) == [
        "backend/chart_maps/luk/detectors.py", "backend/push/x.py"]
