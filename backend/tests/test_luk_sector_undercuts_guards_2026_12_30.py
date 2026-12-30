"""🥇 Luk · ⤵️ Undercut subtab — what it must never touch (spec undercut-tab §4 U2, 2026-12-30).

Read-only over data already stored: no way to tell, trade, seat or fetch; no write; the parent's five limits and its switch
stay as they shipped; the served words stay clean.
"""
from __future__ import annotations

import ast
import inspect
import json
import re
import socket
from pathlib import Path

import pytest

from chart_maps import api as API
from chart_maps.luk import constants as LC
from chart_maps.luk import sector_undercuts as SU
from chart_maps.luk import sector_undercuts_build as SB2
from chart_maps.luk import sector_undercuts_view as SV
from tests import test_luk_sector_undercuts_build_2026_12_30 as TB
from tests import test_luk_sector_undercuts_view_2026_12_30 as TV
from tests.test_luk_source_guard import B_WORD, EDGE, import_hits, string_literals

BACKEND = Path(__file__).resolve().parents[1]
MODULES = ("sector_undercuts.py", "sector_undercuts_build.py", "sector_undercuts_view.py")
FORBIDDEN = re.compile(r"push|notify_|send_|alpaca|submit_order|websocket|evict|gajjala_watch|common_watch|live_feed|live_hub", re.I)
WRITES = {"update_one", "update_many", "replace_one", "insert_one", "insert_many", "delete_one", "delete_many", "bulk_write",
          "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "drop", "create_index", "save_doc", "claim",
          "upsert_read", "set_state", "write_status", "write_members", "ensure_index", "write_text", "write_bytes"}
OUT = {"post", "put", "patch", "request", "urlopen", "Session", "bulk_snapshot", "load_prices", "bulk_fetch", "_live_snapshot"}
SERVED_BANNED = re.compile(r"\b(buy|entry)\b", re.I)
LIMITS = ("LUK_UNDERCUT_TOLERANCE_PCT", "LUK_UNDERCUT_MIN_DEPTH_PCT", "LUK_UNDERCUT_MAX_BARS", "LUK_UNDERCUT_REARM",
          "LUK_UNDERCUT_COOLDOWN_SEC")


def text(name: str) -> str:
    return (BACKEND / "chart_maps" / "luk" / name).read_text(encoding="utf-8")


# every project module the three files may import, by name: an alert, a sender, an order or an MCP tool is red
ALLOWED = {
    "chart_maps.ema_reads", "chart_maps.golden_cross_tab", "chart_maps.gajjala.constants", "chart_maps.gajjala.store",
    "chart_maps.gajjala.ledger._D", "chart_maps.gajjala.ledger._px", "chart_maps.luk.constants", "chart_maps.luk.sector_undercuts",
    "chart_maps.gajjala.variant", "chart_maps.luk.variant.LUK", "chart_maps.luk.tier_boxes", "chart_maps.luk.tiers", "chart_maps.luk.ledger", "chart_maps.luk.store",
    "chart_maps.luk.undercut_store", "chart_maps.luk.undercut_view", "chart_maps.luk.tab", "chart_maps.luk.detectors.SRC_LOD",
    "chart_maps.luk.sector_undercuts_build.SCOPES", "catalysts.medical.reaction.is_market_day",
    "catalysts.medical.reaction.next_market_day", "catalysts.medical.reaction.prev_market_day",
    "catalysts.medical.reaction.rth_close_time", "daytrading.data.ET_RTH_OPEN",
    "mcp_rs.db", "rotation.tracker", "rotation.heat", "sepa.adr.adr_pct", "sepa.context_refresh", "pandas",
    "sepa.prices._get_mongo", "sepa.prices._cut_foreign_head", "sepa.prices._drop_phantom_tail", "mcp_rs.bars_ro",
    "chart_maps.luk.undercut_run.stored_splits", "market_hours.reminder.ALL_HOLIDAYS", "supply_demand.timeframes.HALF_DAYS",
    "supply_demand.alert_gates", "supply_demand.amd", "supply_demand.explosive",
    "supply_demand.index_intraday", "supply_demand.sd_liquidity", "supply_demand.smc", "supply_demand.zone_store"}
STDLIB = {"__future__", "argparse", "contextlib", "datetime", "json", "logging", "math", "os", "statistics", "subprocess", "sys",
          "threading", "time", "typing"}


def imports(src: str) -> set:
    out = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names if a.name not in STDLIB}
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(["chart_maps", "luk"][:3 - node.level]) if node.level else ""
            mod = ".".join(p for p in (base, node.module) if p)
            out |= {f"{mod}.{a.name}" for a in node.names if mod not in STDLIB}
    return out


def calls(src: str) -> set:
    out = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call):
            out.add(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
    return out


@pytest.mark.parametrize("name", MODULES)
def test_no_module_names_a_way_to_tell_trade_seat_or_stream(name):
    assert FORBIDDEN.findall(text(name)) == [] and import_hits(text(name)) == []


@pytest.mark.parametrize("name", MODULES)
def test_no_module_writes_or_asks_a_provider(name):
    assert calls(text(name)) & (WRITES | OUT) == set()


def test_every_import_is_on_the_list_and_the_list_holds_nothing_unused():
    used = set().union(*(imports(text(n)) for n in MODULES))
    assert used == ALLOWED


def test_the_session_clock_is_the_key_level_one_without_importing_it():
    """The view takes its two dates from helpers it already imports; they equal the key-level engine's on every half hour of
    a span with weekends, Thanksgiving, a half day, Christmas and New Year."""
    from datetime import datetime, timedelta

    from supply_demand import key_levels as KL
    t = datetime(2026, 11, 20, tzinfo=SV.ET)
    while t < datetime(2027, 1, 20, tzinfo=SV.ET):
        session = KL.levels_session(t)
        assert SV.sessions_of(t) == (session, KL.prev_market_day(session)), t
        t += timedelta(minutes=30)
    assert "key_levels" not in text("sector_undercuts_view.py") and "rvol" + "_obs" not in text("sector_undercuts_view.py")


@pytest.mark.parametrize("planted", ["import requests", "from push import hooks", "from trading import broker", "from . import alerts",
                                     "from mcp_rs import events", "from sepa import prices", "from chart_maps import board",
                                     "from sepa.short_term import bars", "from sepa.prices import load_prices"])
def test_negative_a_planted_import_is_caught(planted):
    assert imports(text("sector_undercuts_view.py") + "\n" + planted + "\n") - ALLOWED


@pytest.mark.parametrize("planted", ["c.update_one({}, {})", "MC.save_doc('x', {})", "requests.post('x')", "bulk_snapshot([])"])
def test_negative_a_planted_call_is_caught(planted):
    assert calls(text("sector_undercuts_build.py") + "\n" + planted + "\n") & (WRITES | OUT)


def test_the_route_is_one_get_and_names_none_of_them():
    src = inspect.getsource(API.chart_maps_sector_undercuts)
    assert FORBIDDEN.findall(src) == [] and not calls(src) & (WRITES | OUT)
    route = [r for r in API.router.routes if "sector-undercuts" in getattr(r, "path", "")]
    assert [(r.path, r.methods) for r in route] == [("/chart-maps/sector-undercuts", {"GET"})]


def test_the_view_starts_one_process_and_only_the_builder():
    assert "sector_undercuts_build" in SV._MODULE and calls(text("sector_undercuts_view.py")) & {"Popen", "system", "spawn"} == set()
    assert "subprocess" not in text("sector_undercuts_build.py") + text("sector_undercuts.py")
    assert "environ" not in "".join(text(n) for n in MODULES)


def test_the_build_makes_no_provider_call(monkeypatch):
    import requests
    from sepa import prices

    def refuse(*a, **k):
        raise AssertionError("a provider call")
    monkeypatch.setattr(requests.sessions.Session, "request", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(prices, "load_prices", refuse)
    from daytrading import data
    monkeypatch.setattr(data, "bulk_snapshot", refuse, raising=False)
    assert len(TB.build()["rows"]) == 5 and TV.payload()["state"] == "ok"


# ── the parent stays as it shipped ─────────────────────────────────────────────────────────────────────────────
def test_the_parents_limits_and_switch_are_untouched():
    assert [getattr(LC, n) for n in LIMITS] == [None] * 5 and LC.LUK_UNDERCUT_ON is False
    assert LC.LUK_SECTOR_UC_ON is True and LC.LUK_SECTOR_UC_TIERS == ("lead", "mediocre") and LC.LUK_SECTOR_UC_MID_LEG == 10
    assert SU.LAG not in LC.LUK_SECTOR_UC_TIERS and SB2.SCOPES["lagging"] == (SU.LAG,)


def test_the_mediocre_check_is_the_default_until_he_picks_another():
    assert LC.LUK_SECTOR_UC_MED_GATE == "rs21_lead" and set(SU.MED_GATES) == {
        "off", "rs21_lead", "rs21_slope50", "rs21_stack", "rs5_lead", "rs_all_lead"}


# ── the words ──────────────────────────────────────────────────────────────────────────────────────────────────
def served() -> list:
    out: list = []

    def take(x):
        if isinstance(x, dict):
            for v in x.values():
                take(v)
        elif isinstance(x, list):
            for v in x:
                take(v)
        elif isinstance(x, str):
            out.append(x)
    worlds = [TV.payload(), TV.payload("lagging", e=TV.entry(scope="lagging")), TV.payload(focus="TTTT"),
              TV.payload(e=TV.entry(as_of=TV.D2)), TV.payload(s=TV.stored(aplus=None, reads=None, read_at={}, fault="aplus")),
              SV.unavailable(SV.FAULT_TEXT, now=TV.NOW), SV.off(), TB.build(doc=TB.rotation(leaders=[])),
              TV.payload(e=TV.held_world(), full=True), TV.payload(e=TV.held_world(), focus="WWWW")]
    for w in worlds:
        take(json.loads(json.dumps(w)))
    # sentences of the two files, the command line and the keys apart
    return out + [s for n in MODULES for s in string_literals(text(n)) if " " in s]


def test_no_served_string_carries_a_banned_word():
    strings = served()
    assert len(strings) > 400
    assert [s for s in strings if B_WORD.search(s) or EDGE.search(s) or SERVED_BANNED.search(s) or "evict" in s.lower()] == []


def test_the_titles_say_unmeasured_and_the_fold_not_a_signal():
    assert all("unmeasured" in t for t in SV.TITLES.values())
    assert "not a signal" in TV.payload()["fold"][0] and "UNMEASURED" in TV.payload()["fold"][0]


def test_nothing_stored_is_ever_worded_as_live():
    out = TV.payload()
    assert {r["last"]["live"] for g in out["groups"] for r in g["rows"] if "last" in r} == {False}
    assert not [s for s in served() if re.search(r"\breal.?time\b", s, re.I)]
