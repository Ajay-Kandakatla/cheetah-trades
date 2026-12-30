"""What rvol_obs may never do (2026-12-30) — spec_rvol A2: no provider, no socket, no push, no order, one writer."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from rvol_obs import constants as C

BACKEND = Path(__file__).resolve().parents[1]
PKG = BACKEND / "rvol_obs"
FILES = sorted(PKG.glob("*.py"))
BANNED_SEGS = {"push", "trading", "alpaca", "fidelity", "notifications", "twilio", "requests", "httpx", "urllib",
               "urllib3", "aiohttp", "websocket", "websockets", "socket", "yfinance", "daytrading", "live_feed",
               "live_hub", "alert_gates", "curl_cffi", "subprocess"}
BANNED_NAMES = {"load_prices", "load_intraday", "load_intraday_range", "bulk_snapshot", "patch_latest_closes",
                "settle_closed_bars", "closed_daily_frame"}
WRITES = ("insert", "update_", "delete_", "replace_one", "bulk_write", "find_one_and", "create_index", "send")
DROPS = {"drop", "drop_collection", "drop_database", "drop_index", "drop_indexes"}
ONE_WRITER = "store.py"


def violations(src: str, *, writer: bool = False) -> list:
    bad = []
    for node in ast.walk(ast.parse(src)):
        mods = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [f"{node.module or ''}.{a.name}" for a in node.names]
        for m in mods:
            segs = m.split(".")
            if set(segs) & BANNED_SEGS or any(s.endswith("_alerts") or s.startswith("alpaca") for s in segs):
                bad.append(m)
        name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""
        if name in BANNED_NAMES or name.startswith("_fetch"):
            bad.append(name)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and not writer \
                and (node.func.attr.startswith(WRITES) or node.func.attr in DROPS):
            bad.append(node.func.attr)
    return bad


def test_the_package_never_fetches_pushes_orders_or_writes():
    assert {"__init__.py", "constants.py", "engine.py", "read.py", "sources.py", "serve.py"} <= {p.name for p in FILES}
    for p in FILES:
        assert violations(p.read_text(encoding="utf-8"), writer=p.name == ONE_WRITER) == [], p.name


@pytest.mark.parametrize("src", ["import requests\n", "from push import subs\n", "from trading import broker\n",
                                 "from supply_demand import alert_gates\n", "from supply_demand import demand_alerts\n",
                                 "from daytrading import data\n", "import websockets.client\n", "import alpaca_trade_api\n",
                                 "def f(p):\n    return p.load_prices('A')\n", "def f(p):\n    p._fetch_x()\n",
                                 "def f(c):\n    c.update_one({}, {})\n", "from orderflow import live_feed\n"])
def test_NEGATIVE_the_guard_catches(src):
    assert violations(src)


def _sources():
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND)
        if rel.parts[0] in ("tests", ".venv", "rvol_obs") or "__pycache__" in rel.parts:
            continue
        yield rel.as_posix(), p.read_text(encoding="utf-8", errors="ignore")


def test_only_the_two_api_files_name_it_and_no_schedule_does():
    assert {rel for rel, src in _sources() if "rvol_obs" in src} == {"chart_maps/api.py", "growth/api.py"}
    assert "rvol" + "_obs" not in (BACKEND / "crontab").read_text(encoding="utf-8")
    for rel in ("chart_maps/bnf_dip.py", "chart_maps/bnf_dip_tab.py", "chart_maps/bnf_universe.py",
                "chart_maps/bnf_dip_scan.py", "chart_maps/oversold_tab.py", "growth/tracker.py"):
        assert "rvol" not in (BACKEND / rel).read_text(encoding="utf-8"), rel


def test_no_push_kind_was_added_and_every_switch_ships_off():
    from push import recent, subs
    assert len(recent.ITEM_KINDS) == 18
    assert not [k for k in list(subs.default_prefs()) + sorted(recent.ITEM_KINDS) if "rvol" in k]
    assert (C.MODE, C.ACCEL_DELTA_MIN, C.COOLDOWN_SESSIONS) == ("off", None, None)


def test_no_board_name_list_is_typed_in_the_package():
    """Membership comes from the payload: no upper-case ticker literal and no list of them."""
    allowed = {"RV", "ET"}
    for p in FILES:
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.isalpha() \
                    and node.value.isupper() and len(node.value) > 1:
                assert node.value in allowed, (p.name, node.value)
