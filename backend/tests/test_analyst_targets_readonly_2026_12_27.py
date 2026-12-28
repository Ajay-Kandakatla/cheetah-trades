"""🔭 Analyst targets — the read-only proof (spec analyst-targets rev 4 §4 WP-2, Appendix D WP-2).

Both routes run for real over fake stores while every write, index, provider, push and order path raises AND is recorded
(`_guards` of the tab test, imported here: it fails a test at teardown for any recorded call, swallowed or not). `disk` does
the same for a file opened to write, made, moved or removed. The one outbound seam is Massive's whole-market snapshot, on the tab route only.
"""
from __future__ import annotations

import ast
import builtins
import io
import json
import os
import pathlib
import subprocess
import sys
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from analyst_targets import read as R
from analyst_targets import tab as AT
from mcp_rs import bars_ro
from mcp_rs import db as D
from ollama_chat.api import PRIMARY_ADMIN_EMAIL as OWNER
from sepa import analyst_pulse, prices, stock_analysis
from sepa.short_term import build as SST
from short_interest.share_basis import SB_COLL
from tests import test_sst_live_unchanged as LIVE
from tests._mcp_rs_fakes import WRITE_NAMES
from tests.test_analyst_targets_tab_2026_12_27 import (CHECKED, ET, MAP, OTHER, World, _guards, client, env, every_answer,  # noqa: F401
                                                       fixture_tape, fixture_world, fud_docs, get, overlap_world, strings, syms, whole)

BACKEND = Path(__file__).resolve().parents[1]
PACKAGE = BACKEND / "analyst_targets"
MODULES = ("read", "tab", "sales", "fud", "api", "risk", "overlap", "words")      # the last three: follow-up spec §5 F3
FILES = [PACKAGE / f"{m}.py" for m in MODULES]
NAMES = "PASS,NORC,SCAL,SPLT,FETF,NOTG,NOPX,GHOST"


@pytest.fixture
def disk(monkeypatch):
    """Every way a module writes a file, refused AND recorded, so a write swallowed by an `except` still shows.
    `Path.write_*`, `Path.open` and `json.dump(…, open(…))` all end in one of these."""
    seen: list = []

    def refuse(name, path):
        seen.append(f"{name}:{Path(os.fsdecode(path)).name if isinstance(path, (str, bytes, os.PathLike)) else path}")
        raise PermissionError(f"file write: {seen[-1]}")

    def opener(real):
        def _open(file, mode="r", *a, **k):
            return refuse("open", file) if set(str(mode)) & set("wax+") else real(file, mode, *a, **k)
        return _open
    writes = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    real_os_open = os.open

    def low_open(path, flags, *a, **k):
        return refuse("os.open", path) if flags & writes else real_os_open(path, flags, *a, **k)
    monkeypatch.setattr(builtins, "open", opener(builtins.open))
    monkeypatch.setattr(io, "open", opener(io.open))
    accessor = getattr(pathlib, "_NormalAccessor", None)            # Python 3.9: pathlib keeps its own references to these
    for owner in filter(None, (os, accessor)):
        monkeypatch.setattr(owner, "open", staticmethod(low_open) if owner is accessor else low_open)
        for name in ("mkdir", "makedirs", "rename", "replace", "remove", "unlink"):
            def moved(path, *a, _name=name, **k):
                return refuse(_name, path)
            if hasattr(owner, name):
                monkeypatch.setattr(owner, name, staticmethod(moved) if owner is accessor else moved)
    return seen


def test_both_routes_answer_with_every_other_path_closed(_guards, disk, env, client, monkeypatch):
    """Only the network is shut: the snapshot is tried once, refused, and the tab serves stored closes with full rows."""
    real = prices.market_snapshot_with_meta
    w = env(fud_docs(fixture_world()))
    monkeypatch.setattr(prices, "market_snapshot_with_meta", real)
    monkeypatch.setattr(prices, "stocks_key", lambda: "k")
    for who in (OTHER, OWNER, OTHER):
        p = whole(client, who=who, sales="all", symbol="PASS")
        assert p["status"] == "ready" and p["quotes"]["state"] == "stored_close"
        assert set(syms(p)) == {"PASS", "WEAK", "ZERO", "PEND", "STAL", "UNKN", "CUTS", "ACTO", "ACTF", "COPO", "NORC", "LATE",
                                "JUMP"}                             # no live quote here, so nothing holds it out
        assert all(r["price"]["value"] and r["target"]["mean"] and r["sales"]["state"] for r in p["rows"])
        o = whole(client, who=who, view="overlap", symbol="PASS", ov_score="77")
        assert o["status"] == "ready" and o["rows"] and o["lookup"]["row"]["overlap"]
    r = client.get(MAP, params={"symbols": NAMES})
    assert r.status_code == 200 and len(r.json()["items"]) == 8
    assert _guards == ["Session.request"], "the one outbound call, tried once and backed off"
    _guards.clear()
    assert w.db.write_calls() == [] and R.handle().current_log().refused == []
    assert disk == [], "no file is written by either route"


WRITERS = {
    "open w": lambda p: open(p, "w").write("x"),
    "open a": lambda p: open(p, "a").write("x"),
    "open r+": lambda p: open(p, "r+").write("x"),
    "json.dump": lambda p: json.dump({}, open(p, "w")),
    "Path.write_text": lambda p: Path(p).write_text("x"),
    "Path.write_bytes": lambda p: Path(p).write_bytes(b"x"),
    "Path.open": lambda p: Path(p).open("w"),
    "Path.mkdir": lambda p: Path(p + "_dir").mkdir(),
    "os.open": lambda p: os.open(p, os.O_WRONLY | os.O_CREAT),
    "os.replace": lambda p: os.replace(p, p + "2"),
}


@pytest.mark.parametrize("how", WRITERS)
@pytest.mark.parametrize("path", ["tab", "map"])
def test_NEG_a_file_write_swallowed_inside_either_route_is_caught(tmp_path, disk, env, client, monkeypatch, how, path):
    """The proof has teeth: put a write to latest.json inside the build and the recorder sees it, `except` or not."""
    env(fixture_world())
    target = tmp_path / "latest.json"
    real = R.last_session

    def writes_too(now):
        try:
            WRITERS[how](str(target))
        except Exception:                                       # noqa: BLE001 — swallowed, as a best-effort cache write would be
            pass
        return real(now)
    monkeypatch.setattr(R, "last_session", writes_too)
    if path == "tab":
        assert get(client)["status"] == "ready"
    else:
        assert client.get(MAP, params={"symbols": NAMES}).status_code == 200
    assert disk and all("latest.json" in s for s in disk) and list(tmp_path.iterdir()) == []


def test_reading_a_file_is_not_a_write(disk):
    here = Path(__file__)
    assert here.read_text(encoding="utf-8") and open(here).read(1) and here.open("rb").read(1) and disk == []


def test_with_only_the_snapshot_stubbed_the_tab_is_live_and_it_is_hit_once(disk, env, client):
    w = env(fud_docs(fixture_world()), fixture_tape())
    for band in ("below_60_80", "at_60_80", "over_80_below"):
        assert get(client, who=OWNER, band=band)["quotes"]["state"] == "live"
    client.get(MAP, params={"symbols": NAMES})
    assert w.tape.calls == 1 and w.db.write_calls() == [] and R.handle().current_log().refused == [] and disk == []


@pytest.mark.parametrize("name", WRITE_NAMES)
def test_NEG_a_write_through_this_handle_raises_before_it_reaches_the_store(env, name):
    w = env(fixture_world())
    with pytest.raises(PermissionError):
        getattr(R.handle()[R.PULSE_COLL], name)({}, {})
    assert w.db.write_calls() == [] and R.handle().current_log().refused[-1]["op"] == name


def many_pages() -> World:
    w = fud_docs(overlap_world())
    for i in range(AT.PAGE_ROWS + 1):
        w.name(f"N{i:03d}")
    return w


def test_a_second_page_the_overlap_and_the_owners_news_write_nothing(_guards, disk, env, client):
    """Follow-up spec §5 F3: 0 writes, only `find`, and the stores are read once for every view, list and page."""
    w = env(many_pages(), fixture_tape())
    for who in (OTHER, OWNER):
        assert get(client, who=who, page=2)["page"]["number"] == 2
        for section in ("met", "unknown"):
            p = get(client, who=who, view="overlap", section=section, symbol="PRCY")
            assert p["rows"] and p["lookup"]["row"]["overlap"]["group"] == "fail" and ("fud" in p) == (who == OWNER)
    news = w.db[AT.FUD.COLLECTION].read_calls
    assert w.db.finds() - len(news) == 7, "the same seven finds as before paging and the overlap"
    assert {op for c in w.db.colls.values() for op in c.read_calls} == {"find"} and w.tape.calls == 1
    assert w.db.write_calls() == [] and R.handle().current_log().refused == [] and disk == [] and _guards == []


@pytest.mark.parametrize("who, params, finds", [(OTHER, {}, 0), (OWNER, {}, 3), (OWNER, {"section": "copy_old"}, 2), (OTHER, {"view": "overlap"}, 0),
                                                (OWNER, {"view": "overlap"}, 2), (OWNER, {"view": "overlap", "symbol": "PASS"}, 3)])
def test_the_owner_costs_one_more_find_only_when_a_shown_name_is_in_a_report(env, client, who, params, finds):
    w = env(fud_docs(fixture_world()))
    get(client, who=who, **params)
    assert w.db.finds() == 7 + finds and len(w.db[AT.FUD.COLLECTION].read_calls) == finds


def test_NEG_the_claims_never_reach_anyone_else_in_either_view(env, client):
    w = env(fud_docs(fixture_world()), fixture_tape())
    asked = [{"view": v, "section": s, "symbol": "PASS"} for v, s in (("targets", "both_dates"), ("overlap", "met"), ("overlap", "unknown"))]
    first = [client.get(AT.API_PATH, params=q, headers={"X-User-Email": OTHER}).text for q in asked]
    assert w.db[AT.FUD.COLLECTION].read_calls == [] and all("fud" not in t.lower() and "Export ban" not in t for t in first)
    for q in asked:
        assert "Export ban" in client.get(AT.API_PATH, params=q, headers={"X-User-Email": OWNER}).text
    n = len(w.db[AT.FUD.COLLECTION].read_calls)
    assert [client.get(AT.API_PATH, params=q, headers={"X-User-Email": OTHER}).text for q in asked] == first
    assert len(w.db[AT.FUD.COLLECTION].read_calls) == n


def test_NEG_no_string_of_either_route_or_view_says_the_split_was_checked(env, client):
    for p in every_answer(env, client):
        for s in strings(p):
            assert not CHECKED.search(s), s
    for path in FILES:
        assert not CHECKED.search(path.read_text(encoding="utf-8")), path.name


def test_the_projections_are_wider_on_the_tab_only(env, client):
    w = env(fixture_world())
    client.get(MAP, params={"symbols": NAMES})
    assert (w.db[R.PRICE_COLL].queries[-1][1], w.db[R.SPLITS_COLL].queries[-1][1]) == (R.PRICE_PROJ, R.SPLIT_PROJ)
    assert R.PRICE_PROJ == {"symbol": 1, "bars.date": 1, "bars.close": 1} and R.SPLIT_PROJ == {"splits": 1}
    get(client)
    assert w.db[R.PRICE_COLL].queries[-1][1] == dict(R.PRICE_PROJ, **{"bars.high": 1, "bars.low": 1})
    assert w.db[R.SPLITS_COLL].queries[-1][1] == R.TAB_SPLIT_PROJ and set(R.TAB_SPLIT_PROJ) == {
        "splits", "sec.status", "sec.since", "sec.read_at", "sec.filings", "sec.filings_cap"}
    assert w.db[AT.SALES.RESEARCH_COLL].queries[-1][1]["adr_baseline"] == 1


def test_only_find_reaches_the_stores(env, client):
    w = env(fud_docs(fixture_world()), fixture_tape())
    get(client, who=OWNER)
    client.get(MAP, params={"symbols": NAMES})
    assert {op for c in w.db.colls.values() for op in c.read_calls} == {"find"}
    assert isinstance(R._ACC, D.Accessor) and isinstance(R.handle(), D.ReadDb)
    for coll, tab, chip in ((R.PULSE_COLL, R.PULSE_PROJ, R.PULSE_PROJ), (R.RATING_COLL, R.RATING_PROJ, R.RATING_PROJ),
                            (R.SPLITS_COLL, R.TAB_SPLIT_PROJ, R.SPLIT_PROJ), (R.PRICE_COLL, R.TAB_PRICE_PROJ, R.PRICE_PROJ)):
        assert [proj for _, proj in w.db[coll].queries] == [tab, chip], coll      # the tab first, then the map: follow-up spec §4


def test_NEG_only_get_exists_and_each_path_once(client):
    from analyst_targets import api as API
    from chart_maps import api as CM
    for path in (AT.API_PATH, AT.MAP_PATH):
        assert [sorted(r.methods) for r in API.router.routes if r.path == path] == [["GET"]]
        assert not [r for r in CM.router.routes if r.path == path]
        for verb in (client.post, client.put, client.delete, client.patch):
            assert verb(path, headers={"X-User-Email": OWNER}).status_code == 405


def test_the_collection_names_are_the_owning_modules_own():
    def code(mod):
        return Path(mod.__file__).read_text(encoding="utf-8")
    assert f".{R.PULSE_COLL}" in code(analyst_pulse) and f".{R.RATING_COLL}" in code(stock_analysis) and f".{R.PRICE_COLL}" in code(prices)
    assert R.SPLITS_COLL is SB_COLL and SB_COLL == SST.SPLITS_COLL


def test_the_last_session_is_the_short_term_views_own_at_every_hour():
    """The reader keeps its own copy (it may not import `sepa.short_term`): equal at every minute-edge hour of a stretch with
    Thanksgiving, two half days, Christmas and New Year, and at the exact second a close settles."""
    t, end, seen = datetime(2026, 11, 20, tzinfo=ET), datetime(2027, 1, 6, tzinfo=ET), set()
    while t < end:
        assert R.last_session(t) == SST.last_session(t), t
        seen.add(R.last_session(t))
        t += timedelta(minutes=30)
    assert date(2026, 11, 27) in seen and date(2026, 12, 24) in seen and not {date(2026, 11, 26), date(2026, 12, 25)} & seen
    for d in (date(2026, 12, 23), date(2026, 12, 24)):                  # a full day and a half day
        edge = datetime.fromtimestamp(bars_ro.close_epoch(d) + bars_ro.settle_sec(), ET)
        for now, want in ((edge - timedelta(seconds=1), R.prev_market_day(d)), (edge, d)):
            assert R.last_session(now) == SST.last_session(now) == want


def test_the_money_words_are_the_long_term_lists_own():
    """The package keeps its own copy: importing `long_term_list.words` loads board, scalping and alert modules."""
    import random
    from long_term_list.words import money
    from analyst_targets import overlap, risk, words
    rng = random.Random(20261227)
    values = [None, True, False, "5", [], {}, float("nan"), float("inf"), float("-inf"), 0, 0.0, -0.0, 0.4, 0.5, 1.5, 2.5, 950, 999.4, 999.5, 999.9,
              1000, 999_499, 999_500, 999_999, 1e6, 62_811_000.0, 564_600_000, 999_999_999, 1e9, 1_999_999_999, 2_000_000_000, 1e12, 3.4567e12,
              9.99e15, 10 ** 18] + [round(rng.uniform(-1, 1) * 10 ** rng.uniform(0, 14), rng.randrange(4)) for _ in range(3000)]
    for v in values + [-v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]:
        assert words.money(v) == money(v), v
    assert risk.money is overlap.money is words.money


# ───────────────────────────────────────────── imports
FORBIDDEN = {"yfinance", "requests", "httpx", "curl_cffi", "urllib", "pymongo", "push", "trading", "daytrading", "scalping", "fidelity",
             "options", "portfolio", "finnhub_client", "notify", "autopilot", "alerts", "price_alerts", "alert_gates", "stock_analysis",
             "news_search"}


def imported(path: Path):
    """[(module, name | None)] of every import statement, nested ones included."""
    out = []
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            out += [(a.name, None) for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            out += [(n.module or "", a.name) for a in n.names]
    return out


@pytest.mark.parametrize("path", FILES, ids=MODULES)
def test_NEG_no_provider_push_alert_or_order_import(path):
    for module, name in imported(path):
        parts = set(module.split(".")) | ({name} if name else set())
        assert not parts & FORBIDDEN, (path.name, module, name)
        if "analyst_pulse" in parts:
            assert (module, name) == ("sepa.analyst_pulse", "ACTIONS_WINDOW_DAYS"), (path.name, module, name)


FILE_CALLS = {"open", "fdopen", "write", "write_text", "write_bytes", "writelines", "dump", "mkdir", "makedirs", "touch", "rename",
              "unlink", "to_csv", "to_json", "to_pickle", "import_module", "__import__", "MongoClient", "exec", "eval"}


def file_calls(source: str) -> set:
    tree = ast.parse(source)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | {
        (n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    return (used & FILE_CALLS) | (mods & {"importlib", "pathlib", "os", "io", "shutil", "tempfile", "pickle", "sqlite3", "subprocess"})


@pytest.mark.parametrize("path", FILES + [BACKEND / "sepa" / "analyst_targets.py"], ids=MODULES + ("analyst_targets",))
def test_NEG_no_module_can_write_a_file_or_open_a_hidden_client(path):
    assert file_calls(path.read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize("bad", ["open('latest.json', 'w')", "Path('x').write_text('')", "json.dump({}, f)", "p.mkdir()",
                                 "import importlib", "from importlib import import_module", "import os", "x.MongoClient()"])
def test_NEG_the_file_check_sees_each_kind(bad):
    assert file_calls(bad)


def test_NEG_nothing_but_the_routes_reads_these_modules():
    """Scanner, trading, push, alert and cron code import none of them."""
    users = set()
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND).as_posix()
        if rel.startswith((".venv/", "tests/")):
            continue
        if "analyst_targets" in p.read_text(encoding="utf-8", errors="replace"):
            users.add(rel)
    research_watch = {"research_watch/store.py", "research_watch/read.py", "research_watch/qualify.py", "research_watch/tab.py",
                      "research_watch/brief.py"}                # the owner's research list: named one by one, never the folder
    assert users <= {"main.py", "sepa/analyst_targets.py"} | research_watch | {
        p.relative_to(BACKEND).as_posix() for p in PACKAGE.glob("*.py")}, users
    cron = (BACKEND / "crontab").read_text(encoding="utf-8")
    assert "analyst_targets" not in cron and "analyst-targets" not in cron


def test_NEG_loading_the_tab_loads_no_push_or_order_module():
    code = ("import sys, json, analyst_targets.tab\n"
            "bad = ('push', 'trading', 'daytrading', 'scalping', 'fidelity', 'live_feed')\n"
            "print(json.dumps(sorted(m for m in sys.modules if m.split('.')[0] in bad)))")
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=str(BACKEND), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    assert json.loads(r.stdout.strip().splitlines()[-1]) == []


def test_the_scan_is_read_in_one_place_only():
    n = {p.name: p.read_text(encoding="utf-8").count("load_latest_shared") for p in FILES}
    assert n == {f"{m}.py": int(m == "read") for m in MODULES}


def test_the_tab_module_makes_one_snapshot_call_site_and_the_reader_none():
    src = {p.name: p.read_text(encoding="utf-8") for p in FILES}
    assert src["tab.py"].count("market_snapshot_with_meta(") == 1
    assert all("market_snapshot" not in s and "bulk_snapshot(" not in s for n, s in src.items() if n != "tab.py")


# ───────────────────────────────────────────── where the package sits
def outside(source: str) -> list:
    """Every import that reaches `sepa.short_term` or a trading, push, broker, order or alert module, relative forms included."""
    hits = []
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.Import):
            names = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            names = [".".join(filter(None, (n.module, a.name))) for a in n.names]
        else:
            continue
        for name in names:
            parts = name.split(".")
            if "short_term" in parts or any(p in FORBIDDEN_AREAS or "alpaca" in p or "alert" in p for p in parts):
                hits.append(name)
    return hits + (["sepa.short_term"] if LIVE._imports_short_term(source) else [])


FORBIDDEN_AREAS = {"trading", "push", "live_feed", "notify", "broker", "order", "orders"}


def test_NEG_the_package_imports_no_short_term_trading_push_broker_or_alert_module():
    files = sorted(PACKAGE.rglob("*.py"))
    assert {p.stem for p in files} == set(MODULES) | {"__init__"}
    assert {p.name: outside(p.read_text(encoding="utf-8")) for p in files} == {p.name: [] for p in files}


@pytest.mark.parametrize("bad", ["import sepa.short_term.build", "from sepa.short_term.build import last_session", "from sepa import short_term",
                                 "def f():\n    from trading import auto_entry", "from push import sender", "import alpaca.trading.client",
                                 "from trading.alpaca_client import x", "from supply_demand import demand_alerts", "from trading.orders import submit",
                                 "from sepa import notify"])
def test_NEG_the_import_check_sees_each_kind(bad):
    assert outside(bad)


def test_the_import_check_ignores_neighbours():
    assert outside("from sepa import prices\nfrom chart_maps.news_fud import order_key\nfrom short_interest.share_basis import SB_COLL\n") == []


def test_NEG_this_branch_changes_no_protected_live_file():
    """The lists are the SEPA Short Term guard's own, read from its test."""
    changed = set(LIVE._git("diff", "--name-only", "origin/main").split()) | set(
        LIVE._git("ls-files", "--others", "--exclude-standard").split())
    assert LIVE._protected_hits(sorted(changed)) == []
    assert LIVE._protected_hits(["backend/chart_maps/analyst_targets_read.py"]), "the matcher still flags the old place"


def test_main_mounts_the_router_once_right_after_chart_maps():
    calls = [n.value.args[0].id for n in ast.parse((BACKEND / "main.py").read_text(encoding="utf-8")).body
             if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(n.value.func, "attr", "") == "include_router"
             and n.value.args and isinstance(n.value.args[0], ast.Name)]
    assert calls.count("analyst_targets_router") == 1
    assert calls[calls.index("chart_maps_router") + 1] == "analyst_targets_router"


@pytest.mark.parametrize("fn, path", [("served", AT.API_PATH), ("map_payload", AT.MAP_PATH)])
def test_each_route_builds_in_a_worker_thread_never_on_the_event_loop(env, client, monkeypatch, fn, path):
    """Off-loop: the loop's own thread is the one that ran the route's coroutine (`parse` / the reader check run on it)."""
    from analyst_targets import api as API
    env(fixture_world(), fixture_tape())
    loop, built, real = [], [], getattr(AT, fn)
    gate, parse = API._news_fud_reader, AT.parse
    monkeypatch.setattr(API, "_news_fud_reader", lambda e: loop.append(threading.get_ident()) or gate(e))
    monkeypatch.setattr(AT, "parse", lambda s: loop.append(threading.get_ident()) or parse(s))

    def spy(*a, **k):
        built.append(threading.get_ident())
        return real(*a, **k)
    monkeypatch.setattr(AT, fn, spy)
    r = client.get(path, params={"symbols": "PASS"}, headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and len(built) == 1 and loop and built[0] != loop[0]
