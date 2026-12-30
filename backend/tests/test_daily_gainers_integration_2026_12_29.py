"""Daily Gainers · previous session, the packages together (2026-12-29, spec section 4 WP-D). Negative cases say NEGATIVE.

The REAL build, the REAL store module, the REAL serve / chart code and the REAL routes over one in-memory database that records
every read and write. Made-up names and prices only. Sockets are blocked for the whole module.

1. Source guard over the 13 package files: one writer, no order / push / alert / broker import, no fetching reader.
2. The two frozen fixtures agree, and a really built list has the frozen shape and, for the same bars, the frozen rows.
3. Refresh: the next session's list replaces the old one in one write. A failed refresh writes nothing.
4. His own list, the scanner's seats and their caps are not touched by a build, a rollover, a failed build or a GET.
5. A reverse split: held on its day; a later rewrite of the price store moves nothing already stored.
6. A GET never writes.
"""
from __future__ import annotations

import ast
import copy
import json
import re
import socket
import sys
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import bson
import pytest

from daily_gainers import build as DGB
from daily_gainers import constants as C
from daily_gainers import serve as SV
from daily_gainers import store
from tests import _daily_gainers_fakes as FK
from tests.test_antonacci_source_guard import _decorated_paths, _imports, _write_calls

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
PKG = BACKEND / "daily_gainers"
MODULES = ("__init__", "constants", "session", "store", "sources", "flags", "rank", "blocks", "profile", "build", "serve",
           "chart", "api")
FILES = [PKG / f"{m}.py" for m in MODULES]
IDS = [f.name for f in FILES]
FIX = json.loads((BACKEND / "tests" / "fixtures" / "daily_gainers_2026_12_29.json").read_text(encoding="utf-8"))
FE_FIXTURE = REPO / "frontend" / "src" / "test" / "fixtures" / "daily_gainers.json"
DOC_PAGE = REPO / "docs" / "common_watch" / "daily_gainers_2026_12_29.md"

UTC = timezone.utc
P, S, N = date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30)
BUILT = datetime(2026, 12, 30, 1, 16, 2, tzinfo=UTC)               # the frozen doc's `built_at`, 20:16 ET of S
BUILT_N = BUILT + timedelta(days=1)
OWNER = "owner@example.invalid"
HIS = [f"SW{chr(65 + i)}A" for i in range(17)] + ["AAAA"]          # his 18 names; the last one is also a gainer
SEATS = [f"AU{chr(65 + i)}A" for i in range(17)] + ["BBBB"]        # the scanner's 18 seats; the last one is also a gainer


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def nope(*_a, **_k):
        raise AssertionError("network used")
    monkeypatch.setattr(socket.socket, "connect", nope)


# ═════════════════════════════════════════ the made-up world ════════════════════════════════════════════════════════
def et(day: date, hh: int, mm: int, ss: int = 0) -> datetime:
    from catalysts.medical import reaction as RX
    return datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=RX.ET)


def bar(day: date, o, h, l, c, v) -> dict:
    return {"date": datetime(day.year, day.month, day.day, 2), "open": o, "high": h, "low": l, "close": c, "volume": v}


def price(sym: str, bars: list, stored: datetime) -> dict:
    return {"symbol": sym, "cached_at": int(stored.timestamp()), "bars": bars}


def flat(sym: str, prev_close: float, close, volume: float, stored: datetime, *, day=S, n=22) -> dict:
    """`n` quiet days up to `prev_close`, then the day's own bar (none when `close` is None)."""
    from catalysts.medical import reaction as RX
    days = [RX.prev_market_day(day)]
    while len(days) < n:
        days.append(RX.prev_market_day(days[-1]))
    bars = [bar(d, prev_close, prev_close * 1.01, prev_close * 0.99, prev_close, 1e6) for d in reversed(days)]
    if close is not None:
        bars.append(bar(day, prev_close, max(close, prev_close), min(close, prev_close), close, volume))
    return price(sym, bars, stored)


def tile_bars(sym: str) -> list:
    """The frozen chart bars of a fixture name, as the price store holds them. A tile prints 4 decimals; the frozen profile of
    BBBB was made from its unrounded highs and lows (body + / - 0.3), which sit on its row edges, so those are put back."""
    tile = next(t["tile"] for t in FIX["doc"]["tiles"] if t["symbol"] == sym)
    bars = copy.deepcopy(tile["bars"])
    for b in bars[:-2] if sym == "BBBB" else ():
        b.update(h=max(b["o"], b["c"]) + 0.3, l=min(b["o"], b["c"]) - 0.3)
    return [bar(date.fromisoformat(b["t"]), b["o"], b["h"], b["l"], b["c"], b["v"]) for b in bars]


def basis(sym: str, checked: date, rows=(), kind="CS") -> dict:
    return {"_id": sym, "ref": {"status": "ok", "type": kind},
            "splits": {"status": "ok", "since": "2026-08-26", "rows": list(rows), "read_at": et(checked, 19, 9).isoformat()}}


def minutes(sym: str, day: date) -> dict:
    t0 = et(day, 9, 30).astimezone(UTC).replace(tzinfo=None)
    rows = [{"ts_utc": (t0 + timedelta(minutes=i)).isoformat(), "open": 4 + i * 0.01, "high": 4.02 + i * 0.01,
             "low": 3.99 + i * 0.01, "close": 4.01 + i * 0.01, "volume": 1000.0 + i, "session": "rth"} for i in range(60)]
    return {"symbol": sym, "date": day.isoformat(), "bars": rows}


def watch_docs() -> list:
    at = datetime(2026, 12, 29, 21)
    return [{"_id": "owner", "symbols": HIS, "by": OWNER, "updated_at": at, "added": {s: at for s in HIS}},
            {"_id": "auto", "session": S.isoformat(), "rev": 1, "removed": [], "dismissed": [],
             "entries": [{"symbol": s, "sources": ["gajjala"], "added_at": at} for s in SEATS]}]


def world() -> dict:
    """The inputs that give the frozen document: two ranked names, one held of each kind, and one name for every way out."""
    done = et(S, 16, 30, 12)
    nine = {"execution_date": S.isoformat(), "split_from": 9, "split_to": 1}
    ten = {"execution_date": "2026-11-19", "split_from": 10, "split_to": 1}
    lx = {"etf": "BBBB", "underlying": "AAAA", "factor": 2.0, "direction": "long", "rule": "ticker", "name": "Made up 2x",
          "type": "ETF", "dollar_vol": 24750000}
    return {
        "price_cache": [
            price("AAAA", tile_bars("AAAA"), done), price("BBBB", tile_bars("BBBB"), done),
            flat("CCCC", 1.18, 1.75, 53296160 / 1.75, et(S, 13, 0, 4)), flat("DDDD", 1.01, 9.1, 12e6 / 9.1, done),
            flat("EEEE", 3.0, None, 0, et(P, 16, 31)), dict(flat("FFFF", 5.0, None, 0, done), cached_at=0),
            flat("GGGG", 5.0, None, 0, et(P, 16, 31)),                 # no bar, and nothing says it moved: only counted
            flat("HHHH", 2.0, 4.0, 9e6, done),                         # OTC
            flat("IIII", 0.5, 0.9, 9e7, done), flat("JJJJ", 5.0, 6.0, 1000.0, done), flat("KKKK", 5.0, 4.0, 9e6, done)],
        "si_share_basis": [
            basis("AAAA", date(2026, 12, 24), [ten]), basis("BBBB", S, kind="ETF"), basis("CCCC", S),
            basis("DDDD", S, [nine])],
        "levered_etf_map": [{"_id": "latest", "as_of": S.isoformat(), "grouped_day": P.isoformat(), "complete": True,
                             "counts": {}, "rows": [lx]}],
        "etf_info_cache": [{"_id": "BBBB", "payload": {"is_etf": True, "category": "Trading--Leveraged Equity"}}],
        "promo_universe_adds": [{"_id": s, "exchange": x} for s, x in
                                (("BBBB", "ARCX"), ("DDDD", "XNAS"), ("EEEE", "XNAS"), ("FFFF", "XNYS"), ("HHHH", "OTC Link"))],
        "gajjala_reads": [
            {"_id": f"{S}|{s}", "date": S.isoformat(), "symbol": s, "ctx": {"reg_gain_pct": g}} for s, g in (("EEEE", 161.0), ("GGGG", -4.0))],
        "intraday_cache": [minutes("AAAA", S)],
        "gajjala_watch_list": watch_docs(),
        "watchlist": [{"_id": "w1", "user_email": OWNER, "symbols": ["AAAA", "ZZZZ"]}],
    }


READS = ("price_cache", "si_share_basis", "levered_etf_map", "etf_info_cache", "promo_universe_adds", "gajjala_reads")
HIS_COLLS = ("gajjala_watch_list", "watchlist")


def docs_of(db, name) -> list:
    """The stored documents themselves, not copies."""
    return db.data.setdefault(name, [])


def reset(db) -> None:
    """Forget what was read and written so far."""
    db.reads.clear()
    db.writes.clear()


def roll(db, *, gainers=(("LLLL", 10.0, 15.0), ("MMMM", 10.0, 12.0)), stored=None) -> None:
    """The next session: every stored name gets a flat 12-30 bar after the close, and new names rise."""
    done = stored or et(N, 16, 30, 40)
    docs = docs_of(db, "price_cache")
    for d in docs:
        c = d["bars"][-1]["close"]
        d["bars"].append(bar(N, c, c, c, c, 1e6))
        d["cached_at"] = int(done.timestamp())
    docs += [flat(s, a, z, 9e6, done, day=N) for s, a, z in gainers]


def dump(db, *names) -> bytes:
    return bson.encode({n: sorted((copy.deepcopy(d) for d in docs_of(db, n)), key=lambda d: str(d.get("_id", d.get("symbol")))) for n in names})


def built(db, now=BUILT, **kw) -> dict:
    res = DGB.build(now, db=db, **kw)
    assert res["state"] == "written", res
    return stored_doc(db, res["session"])


def stored_doc(db, iso=None):
    docs = sorted(docs_of(db, C.COLL), key=lambda d: d["_id"])
    return docs[-1] if iso is None else next(d for d in docs if d["_id"] == iso)


@pytest.fixture
def db():
    return FK.Db(world())


@pytest.fixture
def client(db, monkeypatch):
    """The two real routes over `db`, signed in as the made-up owner; `client.at(t)` moves the page's clock."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from chart_maps.gajjala import store as GS
    from daily_gainers import api as A
    from daytrading import data as DD
    clock = {"now": et(N, 10, 0)}
    monkeypatch.setattr(A, "_now", lambda: clock["now"])
    # a stand-in module: the real one does not import on the host's Python 3.9, and only this one name is asked of it
    monkeypatch.setitem(sys.modules, "ollama_chat.api", types.SimpleNamespace(is_primary_admin=lambda e: e == OWNER))
    monkeypatch.setattr(store, "default_db", lambda: db)
    monkeypatch.setattr(DD, "_get_mongo_coll", lambda: db["intraday_cache"])
    monkeypatch.setattr(GS, "_coll", lambda name: db[name])
    app = FastAPI()
    app.include_router(A.router)
    c = TestClient(app, headers={"X-User-Email": OWNER})
    c.at = lambda t: clock.update(now=t) or c
    c.list = lambda: c.get(C.API_PATH).json()
    c.chart = lambda s: c.get(C.CHART_PATH.format(symbol=s)).json()
    return c


def names(rows) -> list:
    return [r["symbol"] for r in rows]


def plain(x):
    return json.loads(json.dumps(x, allow_nan=False))


# ═════════════════════════════════════════ 1. source guard ══════════════════════════════════════════════════════════
BANNED = re.compile(r"^(trading|push|fidelity|alpaca|alpaca_trade_api|ib_insync|ibapi|twilio|pywebpush|requests|httpx|aiohttp|"
                    r"urllib|yfinance|motor|sepa\.short_term|portfolio)(\.|$)")
BANNED_PART = re.compile(r"(^|\.)(\w*_lane|lanes?|\w*_alerts?|alerts?|notify\w*|notifications?|broker\w*|orders?)(\.|$)")
FETCHERS = re.compile(r"^(load_prices|load_intraday\w*|bulk_snapshot|bulk_cached_frames|cached_frame_meta|cached_etf_set|_fetch\w*|"
                      r"patch_latest_closes|settle_closed_bars|ensure_async)$")
GGW = "chart_maps.gajjala_watch"
GGW_NAMES = {"vwap": {"minute_vwap", "frame_values", "sessions", "legend_label"}, "build": {"axis", "axis_end"}}


def banned_imports(tree) -> list:
    out = []
    for m in _imports(tree):
        if m.startswith("common_watch") and not re.match(r"^common_watch(\.frames(\.\w+)?)?$", m):
            out.append(m)
        if m.startswith(GGW + ".") and m.split(".")[2] not in GGW_NAMES:
            out.append(m)
        if m.startswith("pymongo") and not m.startswith("pymongo.errors"):
            out.append(m)
        if BANNED.match(m) or (BANNED_PART.search(m) and not m.startswith("chart_maps.gajjala.store.")):
            out.append(m)
    return sorted(out)


def identifiers(tree) -> set:
    """Every name the CODE uses: names, attributes, imported names. Comments and texts do not count."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            out.update(a.name.split(".")[-1] for a in n.names)
    return out


def ggw_uses(tree) -> dict:
    """{module: names used} of the two Watch modules, by whichever alias they were imported under."""
    alias, used = {}, {k: set() for k in GGW_NAMES}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == GGW:
            alias.update({a.asname or a.name: a.name for a in n.names})
        elif isinstance(n, ast.ImportFrom) and (n.module or "").startswith(GGW + "."):
            used.setdefault(n.module.split(".")[2], set()).update(a.name for a in n.names)
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in alias:
            used.setdefault(alias[n.value.id], set()).add(n.attr)
    return used


def tree_of(path):
    return ast.parse(path.read_text(encoding="utf-8"))


def test_the_package_is_exactly_the_thirteen_files():
    assert sorted(f.name for f in PKG.glob("*.py")) == sorted(IDS)


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_only_the_store_writes_and_it_writes_one_way(path):
    calls = _write_calls(tree_of(path))
    assert set(calls) == ({"replace_one"} if path.name == "store.py" else set()), path.name


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_no_order_push_alert_broker_or_http_import(path):
    assert banned_imports(tree_of(path)) == [], path.name


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_no_reader_that_can_fetch_or_hide_a_fault(path):
    used = identifiers(tree_of(path))
    assert sorted(n for n in used if FETCHERS.match(n)) == [], path.name
    assert ("grouped_daily" in used) == (path.name == "sources.py"), path.name


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_the_watch_modules_are_used_by_their_named_functions_only(path):
    for mod, used in ggw_uses(tree_of(path)).items():
        assert used <= GGW_NAMES[mod], (path.name, mod, sorted(used - GGW_NAMES[mod]))


@pytest.mark.parametrize("path", FILES + [DOC_PAGE], ids=IDS + ["doc page"])
def test_words(path):
    src = path.read_text(encoding="utf-8")
    assert not re.search("b" + "ounc", src, re.I) and not re.search("insti" + "tutional", src, re.I), path.name
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", src), path.name
    assert not re.search(r"resting (orders?|liquidity)", src, re.I), path.name


def test_no_crontab_line_and_the_switches_ship_off():
    assert "daily_gainers" not in (BACKEND / "crontab").read_text(encoding="utf-8")
    assert (C.NIGHTLY_ON, C.GROUPED_ON, C.MIN_COVERAGE_SHARE, C.SERVE_ON) == (False, False, None, True)


def test_the_routes_are_two_gets():
    tree = tree_of(PKG / "api.py")
    decorators = [d.func.attr for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                  for d in n.decorator_list if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)]
    assert decorators == ["get", "get"]
    from daily_gainers import api as A
    assert sorted((r.path, sorted(r.methods)) for r in A.router.routes) == [(C.API_PATH, ["GET"]), (C.CHART_PATH, ["GET"])]
    assert _decorated_paths(tree, "router") == []            # both paths come from the constants, none is typed here


@pytest.mark.parametrize("src", [
    "from trading import broker_alpaca", "import push.hooks", "from push import send", "from fidelity import orders",
    "def f():\n    from trading.gajjala_entry import run", "import alpaca_trade_api", "from sepa import price_alerts",
    "from twilio.rest import Client", "import requests", "import httpx", "from pymongo import MongoClient",
    "from sepa.short_term import build", "from common_watch import risk", "from common_watch.adapters import bnf",
    "from chart_maps.gajjala_watch import store", "from chart_maps.gajjala_watch.runseat import seat"])
def test_NEGATIVE_the_import_guard_catches(src):
    assert banned_imports(ast.parse(src)), src


def test_NEGATIVE_the_import_guard_lets_the_named_engines_through():
    src = ("from common_watch import frames\nfrom common_watch.frames import daily_tile\nfrom sepa import prices, deal_status\n"
           "from chart_maps.gajjala_watch import vwap as VW\nfrom pymongo.errors import DuplicateKeyError\n"
           "from supply_demand import smc\nfrom orderflow import tape\n")
    assert banned_imports(ast.parse(src)) == []


def test_NEGATIVE_the_other_guards_catch():
    assert any(FETCHERS.match(n) for n in identifiers(ast.parse("from sepa.prices import bulk_cached_frames as f")))
    assert any(FETCHERS.match(n) for n in identifiers(ast.parse("prices._fetch_massive('A')")))
    assert not any(FETCHERS.match(n) for n in identifiers(ast.parse("'never bulk_cached_frames'\nprices.grouped_daily(d)")))
    assert ggw_uses(ast.parse("from chart_maps.gajjala_watch import build as B\nB.build_board()"))["build"] == {"build_board"}
    assert _write_calls(ast.parse("db.gajjala_watch_list.update_one({}, {})")) == ["update_one"]


# ═════════════════════════════════════════ 2. one frozen shape ══════════════════════════════════════════════════════
def test_the_two_fixtures_agree():
    fe = json.loads(FE_FIXTURE.read_text(encoding="utf-8"))
    assert set(fe) == {"list", "chart"} and set(FIX) == {"doc", "list", "chart"}
    assert fe["list"] == FIX["list"] and fe["chart"] == FIX["chart"]


def paths(x, at="") -> set:
    """Every key path of a payload; list items share one path."""
    if isinstance(x, dict):
        return {f"{at}.{k}" for k in x}.union(*(paths(v, f"{at}.{k}") for k, v in x.items()))
    if isinstance(x, list):
        return set().union(*(paths(v, at + "[]") for v in x))
    return set()


def test_a_really_built_list_has_the_frozen_keys_and_rows(db):
    doc, want = plain(built(db)), FIX["doc"]
    assert paths(doc) == paths(want)
    assert set(doc) == set(want) and doc["_id"] == doc["session"] == S.isoformat() and doc["prev_session"] == P.isoformat()
    assert doc["rows"] == want["rows"]                       # prices, chips, order blocks and profiles, to the last decimal
    for key in C.GROUP_KEYS:
        assert doc["groups"][key]["rows"] == want["groups"][key]["rows"], key
    assert [doc["groups"][k]["total"] for k in C.GROUP_KEYS] == [1, 1, 2]
    assert doc["tiles"] == want["tiles"]
    assert doc["rules"] == want["rules"] and doc["levered_map"] == want["levered_map"] and doc["built_at"] == want["built_at"]
    assert doc["coverage"] == {"state": "thin", "stored": 11, "both": 8, "closed": 7, "not_confirmed": 1, "no_session_bar": 3,
                               "no_prev": 0, "exchange_missing": 1, "split_unchecked": 1}
    assert doc["counts"] == {"bad": 0, "otc": 1, "under_price": 1, "under_dollar_vol": 1, "not_up": 1, "passed": 3, "ranked": 2}


def test_the_served_list_over_that_doc_has_the_frozen_keys_and_rows(db):
    built(db)
    got, want = plain(SV.payload(et(N, 10, 0), db=db)), FIX["list"]
    assert paths(got) == paths(want)
    differ = {k for k in want if got[k] != want[k]}
    assert differ <= {"coverage", "finality", "counts", "groups"}     # the made-up store is smaller than the frozen one
    assert [dict(g, total=0) for g in got["groups"]] == [dict(g, total=0) for g in want["groups"]]
    assert "7 of 8 stored names have a confirmed 12-29 close. 3 more" in got["coverage"]["text"]


def test_the_served_chart_uses_the_stored_daily_bars_and_the_stored_minutes(db, client):
    built(db)
    got = client.chart("AAAA")
    assert set(got) == set(FIX["chart"]) and got["state"] == "ok"
    assert got["blocks"] == FIX["chart"]["blocks"] and got["frames"][3] == FIX["chart"]["frames"][3]
    assert got["profiles"]["daily"] == FIX["chart"]["profiles"]["daily"]
    assert [(f["tf"], f["state"]) for f in got["frames"]] == [("5m", "ok"), ("1m", "ok"), ("15m", "ok"), ("1D", "ok")]
    p = got["profiles"]["session"]
    assert p["label"] == "1-minute bars, 12-29 09:30 to 10:30 ET" and p["bars"] == 60
    assert p["buy"] + p["sell"] == pytest.approx(sum(1000 + i for i in range(60)), abs=1)
    assert set(p) == set(FIX["chart"]["profiles"]["session"])
    none = client.chart("BBBB")
    assert [f["state"] for f in none["frames"]] == ["none", "none", "none", "ok"] and none["profiles"]["session"] is None
    for held in ("CCCC", "DDDD", "EEEE", "HHHH"):
        assert client.chart(held)["state"] == "not_listed"


# ═════════════════════════════════════════ 3. refresh and failed refresh ════════════════════════════════════════════
def test_the_next_session_replaces_the_list_in_one_write(db, client):
    first = bson.encode(built(db))
    assert names(client.list()["rows"]) == ["AAAA", "BBBB"]
    roll(db)
    reset(db)
    built(db, BUILT_N)
    assert db.writes == [C.COLL]        # one document, one write: no moment with half a list
    got = client.at(et(date(2026, 12, 31), 10, 0)).list()
    assert (got["state"], got["session"], got["last_good"]) == ("ready", N.isoformat(), None)
    assert names(got["rows"]) == ["LLLL", "MMMM"]
    assert not {"AAAA", "BBBB"} & set(names(got["rows"]) + [s for g in got["groups"] for s in names(g["rows"])])
    assert bson.encode(stored_doc(db, S.isoformat())) == first   # history: the old list is kept as it was
    assert client.chart("AAAA")["state"] == "not_listed"


def test_between_the_close_and_the_build_the_old_names_are_only_in_the_last_good_fold(db, client):
    built(db)
    for t, state in ((et(N, 16, 0, 29), "ready"), (et(N, 16, 0, 30), "pending"), (et(date(2026, 12, 31), 3, 59, 59), "pending"),
                     (et(date(2026, 12, 31), 4, 0), "stale")):
        got = client.at(t).list()
        assert got["state"] == state, t
        if state == "ready":
            assert names(got["rows"]) == ["AAAA", "BBBB"] and got["last_good"] is None
        else:
            assert (got["rows"], got["groups"], got["session"]) == ([], [], None)
            assert got["last_good"]["session"] == S.isoformat() and names(got["last_good"]["rows"]) == ["AAAA", "BBBB"]
            assert "12-30" in got["status_text"] and got["last_success"]["session"] == S.isoformat()


@pytest.mark.parametrize("coll", READS)
def test_NEGATIVE_a_refresh_that_cannot_read_writes_nothing_and_the_last_good_list_is_served_as_old(db, client, coll):
    built(db)
    roll(db)
    before, watch = dump(db, C.COLL), dump(db, *HIS_COLLS)
    reset(db)
    db.fail.add(coll)
    res = DGB.build(BUILT_N, db=db)
    assert res["state"] == "failed" and res["reason"] == f"read:{coll}"
    assert db.writes == []
    db.fail.clear()
    assert dump(db, C.COLL) == before and dump(db, *HIS_COLLS) == watch
    got = client.at(et(date(2026, 12, 31), 5, 0)).list()
    assert got["state"] == "stale" and got["status_text"].startswith("The 12-30 list is missing.")
    assert got["rows"] == [] and names(got["last_good"]["rows"]) == ["AAAA", "BBBB"]
    assert got["last_success"] == {"session": S.isoformat(), "built_at": FIX["doc"]["built_at"]}


def test_NEGATIVE_a_refresh_with_no_confirmed_close_fails_and_a_later_good_one_heals(db, client):
    built(db)
    before = dump(db, C.COLL)
    roll(db, stored=et(N, 13, 0))
    reset(db)
    res = DGB.build(BUILT_N, db=db)
    assert (res["state"], res["reason"]) == ("failed", "not_provable") and db.writes == [] and dump(db, C.COLL) == before
    for d in docs_of(db, "price_cache"):
        d["cached_at"] = int(et(N, 16, 31).timestamp())
    built(db, BUILT_N)
    assert names(client.at(et(N, 21, 0)).list()["rows"]) == ["LLLL", "MMMM"]


def test_a_second_run_and_a_thinner_rebuild_write_nothing(db):
    built(db)
    before = dump(db, C.COLL)
    reset(db)
    assert DGB.build(BUILT + timedelta(minutes=5), db=db)["state"] == "have"
    for d in docs_of(db, "price_cache"):
        if d["symbol"] == "KKKK":
            d["cached_at"] = int(et(S, 12, 0).timestamp())
    assert DGB.build(BUILT, db=db, rebuild=True)["state"] == "thinner"
    assert DGB.build(BUILT, db=db, dry=True) and db.writes == [] and dump(db, C.COLL) == before


def test_a_holiday_and_a_weekend_keep_the_last_session_current(db, client):
    """New Year's Day 2027 is a Friday: the 12-31 list stays the current one until Monday's close."""
    last = date(2026, 12, 31)
    w = world()
    w["price_cache"] = [flat("LLLL", 10.0, 15.0, 9e6, et(last, 16, 31), day=last)]
    fresh = FK.Db(w)
    assert DGB.build(et(date(2027, 1, 2), 9, 0), db=fresh)["state"] == "written"      # a Saturday run builds Thursday
    assert stored_doc(fresh)["_id"] == last.isoformat()
    for t, state in ((et(date(2027, 1, 1), 18, 0), "ready"), (et(date(2027, 1, 3), 12, 0), "ready"),
                     (et(date(2027, 1, 4), 16, 0, 29), "ready"), (et(date(2027, 1, 4), 16, 0, 30), "pending")):
        assert SV.payload(t, db=fresh)["state"] == state, t
    assert DGB.build(BUILT, db=fresh, session=date(2027, 1, 1))["state"] == "not_a_session"
    assert [d["_id"] for d in docs_of(fresh, C.COLL)] == [last.isoformat()]


# ═════════════════════════════════════════ 4. his list, the seats, the caps ═════════════════════════════════════════
def test_his_list_and_the_seats_are_byte_identical_through_every_step(db, client):
    start = dump(db, *HIS_COLLS)
    built(db)
    client.list(), client.chart("AAAA")
    assert dump(db, *HIS_COLLS) == start
    roll(db)
    built(db, BUILT_N)                                        # AAAA and BBBB rotate off the list ...
    client.at(et(date(2026, 12, 31), 10, 0)).list()
    db.fail.add("price_cache")
    assert DGB.build(BUILT_N, db=db, rebuild=True)["state"] == "failed"
    db.fail.clear()
    assert dump(db, *HIS_COLLS) == start                      # ... and stay on his list and on the scanner's seat
    owner, auto = watch_docs()
    from chart_maps.gajjala_watch import colls as CO
    assert CO.owner_symbols(db) == HIS and "AAAA" in owner["symbols"] and "BBBB" in names(auto["entries"])


def test_a_build_reads_only_its_inputs_and_writes_only_its_own_collection(db):
    reset(db)
    built(db)
    assert set(db.reads) <= set(READS) | {C.COLL}
    assert set(db.writes) == {C.COLL}


def test_the_eighteen_name_caps_are_untouched_and_never_apply_here(db):
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala_watch import constants as WC
    w = world()
    w["price_cache"] += [flat(f"GN{chr(65 + i // 26)}{chr(65 + i % 26)}", 10.0, 11.0 + i * 0.1, 9e6, et(S, 16, 31)) for i in range(40)]
    big = FK.Db(w)
    before = dump(big, *HIS_COLLS)
    doc = built(big)
    assert len(doc["rows"]) == C.TOP_N == 30                  # his list and the seats are both full at 18
    assert len(HIS) == len(SEATS) == WC.MAX_SYMBOLS == WC.AUTO_MAX_SYMBOLS == GC.GG_WATCH_N == 18
    assert dump(big, *HIS_COLLS) == before


# ═════════════════════════════════════════ 5. reverse split ═════════════════════════════════════════════════════════
def test_a_reverse_split_on_the_day_is_held_not_ranked(db, client):
    built(db)
    got = client.list()
    held = next(g for g in got["groups"] if g["key"] == "split_held")
    assert "DDDD" not in names(got["rows"]) and names(held["rows"]) == ["DDDD"] and "rank" not in held["rows"][0]
    assert held["rows"][0]["reason_text"] == "Reverse split 1-for-9 on 12-29: adjustment not proven"


@pytest.mark.parametrize("rows, checked, where", [
    ([], S, "ranked"),                                                                          # checked, no split: a real move
    ([], date(2026, 12, 24), "split_held"),                                                     # 9x and nobody looked
    ([{"execution_date": "2026-12-29", "split_from": 1, "split_to": 4}], S, "split_held"),      # a forward split too
    ([{"execution_date": "2026-12-28", "split_from": 9, "split_to": 1}], S, "ranked"),          # on the day before: both closes after it
])
def test_the_split_gate(rows, checked, where):
    w = world()
    w["si_share_basis"] = [d for d in w["si_share_basis"] if d["_id"] != "DDDD"] + [basis("DDDD", checked, rows)]
    doc = built(FK.Db(w))
    assert ("DDDD" in names(doc["rows"])) == (where == "ranked")
    assert ("DDDD" in names(doc["groups"]["split_held"]["rows"])) == (where == "split_held")


def test_a_later_reverse_split_in_the_price_store_moves_nothing_already_stored(db, client):
    built(db)
    before, first, chart = dump(db, C.COLL), client.list(), client.chart("AAAA")
    for d in docs_of(db, "price_cache"):
        if d["symbol"] == "AAAA":
            for b in d["bars"]:
                b.update({k: b[k] * 10 for k in ("open", "high", "low", "close")}, volume=b["volume"] / 10)
    assert client.list() == first and client.chart("AAAA") == chart and dump(db, C.COLL) == before


# ═════════════════════════════════════════ 6. a GET never writes ════════════════════════════════════════════════════
def test_no_get_writes_in_any_state(db, client, monkeypatch):
    everything = tuple(world()) + (C.COLL,)

    def ask():
        for path in (C.API_PATH, C.CHART_PATH.format(symbol="AAAA"), C.CHART_PATH.format(symbol="ZZZZ"), C.CHART_PATH.format(symbol="1")):
            assert client.get(path).status_code in (200, 404)
    start = dump(db, *everything)
    ask()                                                     # never: a GET does not build the missing list
    assert client.list()["state"] == "never" and dump(db, *everything) == start and docs_of(db, C.COLL) == []
    built(db)
    start = dump(db, *everything)
    reset(db)
    for t in (et(N, 10, 0), et(N, 17, 0), et(date(2026, 12, 31), 5, 0)):
        client.at(t)
        ask()
    monkeypatch.setattr(C, "SERVE_ON", False)
    ask()
    assert client.list()["state"] == "off"
    monkeypatch.setattr(C, "SERVE_ON", True)
    db.fail.add(C.COLL)
    ask()
    assert client.list()["state"] == "error"
    db.fail.clear()
    assert db.writes == [] and dump(db, *everything) == start


def test_NEGATIVE_a_stranger_gets_nothing_and_nothing_is_read(db, client):
    built(db)
    reset(db)
    for headers in ({"X-User-Email": "someone@example.invalid"}, {"X-User-Email": ""}):
        for path in (C.API_PATH, C.CHART_PATH.format(symbol="AAAA")):
            got = client.get(path, headers=headers).json()
            assert got["state"] == "owner_only" and "AAAA" not in json.dumps(got)
    assert set(db.reads) == set() and db.writes == []


def test_NEGATIVE_no_write_method_but_get_is_routed(client):
    for path in (C.API_PATH, C.CHART_PATH.format(symbol="AAAA")):
        for method in ("post", "put", "patch", "delete"):
            assert getattr(client, method)(path).status_code == 405, (method, path)
