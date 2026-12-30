"""The three offloaded board routes, through their real handlers. No network, no Mongo, synthetic data only.

  /supply-demand/hot-pullback     /supply-demand/premarket-entry     /rotation/hottest

What is pinned
  * OFF (the default) = the api as it was: status, headers, body bytes, board caches, Mongo writes and provider calls equal
    a frozen copy of the handlers at 51c9ca54, for every flag mix. ON gives the same bytes too.
  * NEVER more scans, provider calls or records than the inline path, for any order and overlap of requests. The check is
    proved able to fail by a two-lane variant that does make more.
  * The critic's cases: a poll during a forced scan (C1), a lost or late record (C3), a scan's own TimeoutError (C4), a
    client that hangs up and a burst of sorts (C7).
  * The loop keeps running during a scan, and it does NOT when the switch is off: the ticker can see a freeze.
"""
from __future__ import annotations

import ast
import asyncio
import copy
import itertools
import json
import logging
import random
import re
import socket
import subprocess
import threading
import time
import types
from datetime import datetime
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
import pytest
from fastapi import FastAPI

import api_offload as O
import rotation as ROT
from rotation import api as RA
from rotation import hottest as H
from rotation import hottest_amd as HA
from sepa import prices, universe as U
from supply_demand import alert_gates as AG
from supply_demand import api as SD
from supply_demand import hot_pullback as HP
from supply_demand import premarket_entry as PE
from supply_demand import session_board as SB
from supply_demand import zone_store as ZS

BACKEND = Path(__file__).resolve().parents[1]
BASE = "51c9ca54"
ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 29, 17, 5, tzinfo=ET)                 # a Tuesday, after the close
REAL_CONNECT = socket.socket.connect
REAL_TIME = time.time
USER = {"X-User-Email": "tester@example.invalid"}
HOT, PRE, HOTTEST = "/supply-demand/hot-pullback", "/supply-demand/premarket-entry", "/rotation/hottest"

# ── the handlers as they were at BASE, docstrings and comments left out ─────────────────────────────────────────
FROZEN = {
    HOT: (SD, '''
async def get_hot_pullback(
    universe: str = Query("full", description="same universe key the demand boards use"),
    limit: int = Query(hot_pullback_mod.MAX_ROWS, ge=1, le=200),
    force: bool = Query(False, description="bypass the 3-minute cache and re-scan"),
    record: bool = Query(False,
                         description="persist the CLOSED session to hot_pullback_runs (the crons set it)"),
):
    data = hot_pullback_mod.cached_or_warm(
        universe_key=universe, limit=limit, force=force)
    if record:
        hot_pullback_mod.record(data)
    return JSONResponse(data)
'''),
    PRE: (SD, '''
async def get_premarket_entry(
    pass_name: Optional[str] = Query(None, alias="pass",
                                     description="premarket | session; omitted = whatever the ET clock is in"),
    universe: str = Query("full", description="same universe key the demand boards use"),
    limit: int = Query(premarket_mod.MAX_SYMBOLS, ge=1, le=300),
    force: bool = Query(False, description="bypass the 2-minute cache and re-read"),
    record: bool = Query(False,
                         description="persist this pass to premarket_entry_runs (the crons set it)"),
):
    if pass_name is not None and pass_name not in premarket_mod.PASSES:
        raise HTTPException(404, "unknown pass")
    data = premarket_mod.cached_or_warm(
        universe=universe, pass_name=pass_name, limit=limit, force=force)
    if record:
        data = {**data, "recorded": premarket_mod.record(data)}
    return JSONResponse(data)
'''),
    HOTTEST: (RA, '''
async def rotation_hottest(
    sort: str = Query(H.DEFAULT_SORT,
                      description="any key in the payload's `sortable` list"),
    dir: str = Query(H.DEFAULT_DIR, description="desc | asc"),
    then_by: str = Query("", description="up to 2 tie-break keys after `sort`, comma-separated "
        "key:dir (e.g. q_eps_yoy:desc,net_margin:asc); every key must be in `sortable`; a bad, "
        "duplicate or extra key is dropped, never a 4xx — `sorted_then_by` says what was applied"),
    names: int = Query(H.NAMES_PER_GROUP, ge=1, le=200,
                       description="names returned per sector/industry"),
    basis: str = Query(H.D1_CLOSE,
                       description="close (default) | premarket — the ☀️ "
                                   "Pre-market scan: one extra column, the day "
                                   "column untouched"),
):
    table, meta = _members_table()
    if table is None:
        return JSONResponse({"sectors": [], "reason": meta.get("reason") or "member table unavailable",
                             "sorted_by": sort, "sorted_dir": dir, "sorted_then_by": [],
                             **meta}, status_code=200)
    payload = dict(_members_payload() or {})
    payload[T.MEMBERS_KEY] = table
    b = _coerce_str(basis, H.D1_CLOSE)
    if b not in (H.D1_CLOSE, H.D1_PREMARKET):
        b = H.D1_CLOSE
    body = H.build_live(payload, sort=_coerce_str(sort, H.DEFAULT_SORT),
                        direction=_coerce_str(dir, H.DEFAULT_DIR),
                        names_per_group=_coerce_int(names, H.NAMES_PER_GROUP),
                        basis=b,
                        then_by=H.parse_then_by(_coerce_str(then_by, "")))
    body.update({k: v for k, v in meta.items() if k in ("source", "built_at_iso", "age_sec", "stale")})
    try:
        from . import sector_news_tags as SNT
        SNT.attach(body, SNT.latest_within())
    except Exception as exc:                                   # noqa: BLE001
        log.warning("rotation/hottest: day tags unavailable: %s", exc)
        for s in body.get("sectors") or []:
            if isinstance(s, dict):
                s.setdefault("day_tag", None)
    if HA is not None:
        try:
            body[HA.SUMMARY_KEY] = HA.attach(body)
        except Exception as exc:                               # noqa: BLE001
            log.warning("rotation/hottest: AMD read unavailable: %s", exc)
            body[HA.SUMMARY_KEY] = HA.unavailable()
    return JSONResponse(_scrub(body))
'''),
}


def frozen_handler(path):
    """The old function, reading its module's LIVE globals, so a patched scan or store is seen by old and new alike."""
    mod, src = FROZEN[path]
    ns = dict(mod.__dict__)
    exec(compile("from __future__ import annotations\n" + src, "frozen", "exec"), ns)      # noqa: S102 - our own text
    old = ns[ast.parse(src).body[0].name]
    fn = types.FunctionType(old.__code__, mod.__dict__, old.__name__, old.__defaults__)
    fn.__annotations__ = old.__annotations__
    return fn


def base_app() -> FastAPI:
    app = FastAPI()
    for path in FROZEN:
        app.get(path)(frozen_handler(path))
    return app


def new_app() -> FastAPI:
    app = FastAPI()
    app.include_router(SD.router)
    app.include_router(RA.router)
    return app


def client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t",
                             headers=USER, timeout=30)


def go(coro):
    async def main():
        return await asyncio.wait_for(coro, 60)
    return asyncio.run(main())


async def until(cond, sec=8.0):
    end = time.monotonic() + sec
    while not cond():
        assert time.monotonic() < end, "condition not reached"
        await asyncio.sleep(0.005)


# ── a small world: three names, two boards, one provider, one store ─────────────────────────────────────────────
class FrozenDT(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)


class World:
    """Counts what costs money (provider calls) and what the paper lane reads (records)."""
    def __init__(self):
        self.calls, self.writes, self.clock = [], [], REAL_TIME()


def _frame(last):
    """260 closed bars climbing from 12 to 25; the last one is `last` (open, high, low, close)."""
    days = pd.bdate_range(end="2026-12-28", periods=259).strftime("%Y-%m-%d")
    rows = [{"date": d, "open": 12.0 + i * 0.05, "high": 12.6 + i * 0.05, "low": 11.6 + i * 0.05, "close": 12.2 + i * 0.05,
             "volume": 2e6} for i, d in enumerate(days)]
    o, h, l, c = last
    return pd.DataFrame(rows + [{"date": "2026-12-29", "open": o, "high": h, "low": l, "close": c, "volume": 9e6}])


FLUSH = (18.0, 20.0, 17.0, 19.6)                               # -34% off the high, +15% off the low
FRAMES = {"AAAA": _frame(FLUSH), "BBBB": _frame((25.0, 25.9, 24.9, 25.5)), "CCCC": _frame(FLUSH)}
BANDS = {"AAAA": {"bands": [{"kind": "demand", "lo": 16.5, "hi": 17.2, "touches": 4, "strength": 90.0}]},
         "BBBB": {"bands": [{"kind": "supply", "lo": 30.0, "hi": 31.0, "touches": 3, "strength": 50.0}]}}
RECS = [{"symbol": "AAAA", "name": "Aé Corp", "sources": ["back"], "band": {"kind": "demand", "lo": 16.5, "hi": 17.2}, "mood": None},
        {"symbol": "BBBB", "name": "B", "sources": ["deep"], "band": {"kind": "demand", "lo": 25.0, "hi": 25.4}, "mood": None}]


def _members():
    by, groups = {}, {}
    for i, (s, sec) in enumerate((("AAAA", "Tech"), ("BBBB", "Tech"), ("CCCC", "Energy"), ("DDDD", "Energy"))):
        by[s] = {"last_close": 100.0 + i, "ret_1d": 1.0 + i, "ret_5d": 2.0 - i, "ret_21d": 3.0 + i, "ret_63d": 4.0 + i,
                 "sector": sec, "industry": "Ind " + sec}
        groups.setdefault(sec, {"median_21d": 1.0, "symbols": []})["symbols"].append(s)
    return {"as_of": "2026-12-28", "industries": [], "themes": [], "sampled": {},
            "sectors": [{"group": g, "n": 2, "rel_1d": -0.5, "rel_5d": 2.0, "rel_21d": -4.2} for g in groups],
            H.T.MEMBERS_KEY: {"benchmark": {"symbol": "RSP", "ret_1d": 0.1, "ret_5d": 0.2, "ret_21d": 0.3, "ret_63d": 0.4},
                              "by_symbol": by, "groups": {"sector": groups}}}


@pytest.fixture(autouse=True)
def world(monkeypatch):
    def connect(self, addr):
        if self.family == getattr(socket, "AF_UNIX", None) or (isinstance(addr, tuple) and addr[0] in ("127.0.0.1", "::1")):
            return REAL_CONNECT(self, addr)
        raise OSError(f"network blocked in tests: {addr!r}")
    monkeypatch.setattr(socket.socket, "connect", connect)
    w = World()
    monkeypatch.setattr(time, "time", lambda: w.clock)
    for mod in (HP, PE, H):
        monkeypatch.setattr(mod, "datetime", FrozenDT)
    monkeypatch.setattr(U, "load_universe", lambda k: list(FRAMES))
    monkeypatch.setattr(HP, "_frames", lambda syms: {s: FRAMES[s] for s in syms})

    def snapshot(syms):
        w.calls.append(("snapshot", tuple(syms)))
        return {}
    monkeypatch.setattr(prices, "bulk_snapshot", snapshot)

    def live(syms):
        w.calls.append(("live", tuple(syms)))
        return {s: {"price": 17.1 + i, "prev_day_close": 17.0 + i, "change_pct": 0.6, "low": 16.9 + i} for i, s in enumerate(syms)}
    monkeypatch.setattr(prices, "bulk_live_prices", live)
    monkeypatch.setattr(ZS, "load_latest", lambda syms: (NOW.date(), copy.deepcopy(BANDS)))
    monkeypatch.setattr(SB, "board_symbols", lambda universe, limit: copy.deepcopy(RECS[:limit]))
    monkeypatch.setattr(AG, "mood_read", lambda sym: None)

    class Coll:
        def __init__(self, name):
            self.name = name

        def replace_one(self, flt, doc, upsert=False):
            w.writes.append((self.name, "replace", flt, copy.deepcopy(doc), upsert))

        def insert_one(self, doc):
            w.writes.append((self.name, "insert", copy.deepcopy(doc)))
    db = types.SimpleNamespace(hot_pullback_runs=Coll("hot_pullback_runs"), premarket_entry_runs=Coll("premarket_entry_runs"))
    monkeypatch.setattr(HP, "_db", lambda: db)
    monkeypatch.setattr(prices, "_get_mongo", lambda: types.SimpleNamespace(database=db))

    payload = _members()
    monkeypatch.setattr(RA, "_members_table", lambda: (payload[H.T.MEMBERS_KEY], {"source": "scan", "stale": False}))
    monkeypatch.setattr(RA, "_members_payload", lambda: payload)
    monkeypatch.setattr(H, "_decision_map", lambda syms: {})
    monkeypatch.setattr(H, "_earnings_map", lambda syms: {})
    monkeypatch.setattr(H, "_closed_reason", lambda now=None: None)
    monkeypatch.setattr(H, "_in_session", lambda now=None: True)
    monkeypatch.setattr(H, "_session_state", lambda now=None: "rth")
    monkeypatch.setattr(HA, "attach", lambda body, **k: {"n": len(body["sectors"]), "available": True})
    monkeypatch.setattr(ROT, "sector_news_tags", types.SimpleNamespace(latest_within=lambda: {}, attach=lambda b, t: b), raising=False)
    w.payload = payload

    monkeypatch.delenv(O.ENV, raising=False)
    clear()
    O.reset()
    yield w
    for ev in EVENTS:
        ev.set()
    EVENTS.clear()
    O.reset()
    clear()


EVENTS: list = []


def gate() -> threading.Event:
    ev = threading.Event()
    EVENTS.append(ev)
    return ev


def clear():
    for mod in (HP, PE):
        mod._CACHE.clear()
        mod._SCAN_LOCKS.clear()


def jobs_seen() -> int:
    return sum(lane[k] for lane in O.status()["lanes"].values() for k in ("done", "failed", "shared", "refused", "waiting", "hung"))


# ── 0. the frozen copy is the base code ─────────────────────────────────────────────────────────────────────────
def test_the_frozen_handlers_are_the_base_commits_own_text():
    for path, f in ((HOT, "supply_demand/api.py"), (PRE, "supply_demand/api.py"), (HOTTEST, "rotation/api.py")):
        got = subprocess.run(["git", "-C", str(BACKEND), "show", f"{BASE}:backend/{f}"], capture_output=True)
        if got.returncode:
            pytest.skip("no git history here")
        mine = ast.parse(FROZEN[path][1]).body[0]
        base = next(x for x in ast.parse(got.stdout.decode("utf-8")).body if getattr(x, "name", None) == mine.name)
        assert ast.get_docstring(base) and not ast.get_docstring(mine)
        base.body, base.decorator_list = base.body[1:], []
        assert ast.dump(base) == ast.dump(mine), path


# ── 1. same status, headers, bytes, caches, writes and provider calls ───────────────────────────────────────────
class NoThread:
    """The background refresh, held back until the answer is out: the outcome does not depend on a race."""
    pending: list = []

    def __init__(self, target=None, daemon=None):
        self.target = target

    def start(self):
        NoThread.pending.append(self.target)


HELD = {"none": None, "fresh": (0, False), "stale": (600, False), "stale, refreshing": (600, True)}


def _observe(w, monkeypatch, app, env, url, held):
    """One request from a fixed start; everything it left behind."""
    clear()
    O.reset()
    w.calls.clear()
    w.writes.clear()
    monkeypatch.delenv(O.ENV, raising=False) if env is None else monkeypatch.setenv(O.ENV, env)
    if HELD[held]:
        age, warming = HELD[held]
        for mod, keys in ((HP, ("full:40", "full:1")), (PE, ("full:session:200", "full:premarket:200", "full:session:1"))):
            for k in keys:
                mod._CACHE[k] = {"ts": w.clock - age, "warming": warming,
                                 "data": {"warming": False, "rows": [{"symbol": "OLD", "date": "2026-12-28"}], "pass": "session",
                                          "universe": "full", "n": 1}}

    async def main():
        async with client(app) as c:
            return await c.get(url)
    r = go(main())
    while NoThread.pending:
        NoThread.pending.pop(0)()
    return {"status": r.status_code, "headers": r.headers.raw, "body": r.content, "calls": list(w.calls), "writes": list(w.writes),
            "caches": repr([sorted(HP._CACHE.items()), sorted(PE._CACHE.items())])}


BOARD_URLS = [f"{HOT}?limit={n}&force={f}&record={r}" for n in (40, 1) for f in ("true", "false") for r in ("true", "false")] + \
             [f"{PRE}?{p}limit={n}&force={f}&record={r}" for p, n in (("", 200), ("pass=premarket&", 200), ("pass=session&", 1))
              for f in ("true", "false") for r in ("true", "false")]
PAGE_URLS = [HOTTEST + q for q in ("", "?sort=rel_21d&dir=asc", "?sort=&dir=&names=1", "?sort=junk&basis=junk", "?basis=premarket",
                                   "?then_by=rel_5d:asc,junk:desc", "?names=3&sort=pre_1d&basis=premarket")]
BAD_URLS = [PRE + "?pass=lunch", HOT + "?limit=0", HOT + "?force=maybe", PRE + "?limit=301", HOTTEST + "?names=0"]


@pytest.fixture
def held_refresh(monkeypatch):
    fake = types.SimpleNamespace(Lock=threading.Lock, Thread=NoThread)
    NoThread.pending.clear()
    monkeypatch.setattr(HP, "threading", fake)
    monkeypatch.setattr(PE, "threading", fake)


def _same_three_ways(w, monkeypatch, url, held="none"):
    base = _observe(w, monkeypatch, base_app(), None, url, held)
    for env in (None, "banana", "thread"):
        assert _observe(w, monkeypatch, new_app(), env, url, held) == base, (env, url, held)
        assert (jobs_seen() > 0) == (env == "thread" and base["status"] in (200, 500)), "the lane ran only when switched on"
    return base


@pytest.mark.parametrize("held", list(HELD))
@pytest.mark.parametrize("url", BOARD_URLS)
def test_board_routes_answer_and_store_the_same_as_the_base_code(world, monkeypatch, held_refresh, url, held):
    out = _same_three_ways(world, monkeypatch, url, held)
    body = json.loads(out["body"])
    assert out["status"] == 200 and dict(out["headers"])[b"content-type"] == b"application/json"
    if "force=true" in url:
        assert len(out["calls"]) == 1 and body["rows"] and body["rows"][0]["symbol"] == "AAAA"
        assert len(out["writes"]) == ("record=true" in url)
    if held.startswith("stale") and "force=false" in url and body.get("warming"):
        assert out["writes"] == [], "a warming board is never recorded"


@pytest.mark.parametrize("url", PAGE_URLS)
def test_hot_sectors_answers_the_same_as_the_base_code(world, monkeypatch, url):
    out = _same_three_ways(world, monkeypatch, url)
    assert out["status"] == 200 and len(json.loads(out["body"])["sectors"]) == 2 and len(out["calls"]) == 1


def test_hot_sectors_without_a_member_table_prints_the_raw_values_back(world, monkeypatch):
    monkeypatch.setattr(RA, "_members_table", lambda: (None, {"reason": "no build yet"}))
    out = _same_three_ways(world, monkeypatch, HOTTEST + "?sort=junk&dir=sideways")
    body = json.loads(out["body"])
    assert (body["sorted_by"], body["sorted_dir"], body["reason"]) == ("junk", "sideways", "no build yet") and out["calls"] == []


@pytest.mark.parametrize("url", BAD_URLS)
def test_NEG_bad_parameters_fail_the_same_way_and_queue_nothing(world, monkeypatch, url):
    out = _same_three_ways(world, monkeypatch, url)
    assert out["status"] == (404 if "lunch" in url else 422) and out["calls"] == [] and jobs_seen() == 0


@pytest.mark.parametrize("exc", [TimeoutError("read"), asyncio.TimeoutError("read"), ValueError("bad")])
@pytest.mark.parametrize("url", [HOT + "?force=true&record=true", PRE + "?force=true&record=true", HOTTEST])
def test_C4_a_scan_that_raises_is_a_500_and_stores_nothing(world, monkeypatch, url, exc):
    def boom(*a, **k):
        raise exc
    for mod in (HP, PE):
        monkeypatch.setattr(mod, "scan", boom)
    monkeypatch.setattr(H, "build_live", boom)
    out = _same_three_ways(world, monkeypatch, url)
    assert out["status"] == 500 and out["writes"] == [] and out["caches"] == "[[], []]"


@pytest.mark.parametrize("url", [HOT, HOT + "?record=true", PRE, PRE + "?record=true", HOTTEST])
def test_NEG_a_busy_lane_is_a_503_never_a_200(world, monkeypatch, url):
    async def busy(*a, **k):
        raise O.Busy()
    monkeypatch.setattr(O, "run", busy)
    out = _observe(world, monkeypatch, new_app(), "thread", url, "none")
    assert out["status"] == 503 and out["writes"] == [] and "try again" in json.loads(out["body"])["detail"]


def test_a_declined_record_is_still_a_200(world, monkeypatch):
    monkeypatch.setattr(HP, "market_closed_reason", lambda now=None: "holiday")
    monkeypatch.setattr(PE, "market_closed_reason", lambda now=None: "holiday")
    for url in (HOT, PRE):
        out = _same_three_ways(world, monkeypatch, url + "?force=true&record=true")
        assert out["status"] == 200 and out["writes"] == []
    assert json.loads(out["body"])["recorded"] is False


def test_a_board_that_cannot_be_encoded_is_a_500_on_every_path(world, monkeypatch):
    monkeypatch.setattr(HP, "scan", lambda *a, **k: {"rows": [], "x": float("nan")})
    assert _same_three_ways(world, monkeypatch, HOT + "?force=true")["status"] == 500


def test_a_hot_sectors_build_leaves_the_shared_member_table_alone(world):
    before = copy.deepcopy(world.payload)
    for basis in ("close", "premarket"):
        H.build_live(world.payload, basis=basis)
    assert world.payload == before


# ── 2. auth: the app's own middleware, taken from main.py ───────────────────────────────────────────────────────
def test_NEG_anonymous_is_401_before_any_lane(world, monkeypatch):
    tree = ast.parse((BACKEND / "main.py").read_text(encoding="utf-8"))
    want = {"_PUBLIC_API_PATHS", "_PUBLIC_API_PREFIXES", "_PUBLIC_API_PATHS_FINNHUB_V2"}
    keep = []
    for x in tree.body:
        targets = [x.target] if isinstance(x, ast.AnnAssign) else getattr(x, "targets", [])
        if any(getattr(t, "id", None) in want for t in targets) or getattr(x, "name", None) == "require_auth_middleware":
            keep.append(x)
    assert len(keep) == 4
    app = new_app()
    from fastapi.responses import JSONResponse
    ns = {"app": app, "JSONResponse": JSONResponse}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "main.py", "exec"), ns)            # noqa: S102 - our own file
    monkeypatch.setenv(O.ENV, "thread")

    async def main():
        async with client(app) as c:
            anon = [await c.get(u + "?force=true", headers={"X-User-Email": ""}) for u in (HOT, PRE, HOTTEST)]
            return [r.status_code for r in anon], jobs_seen(), (await c.get(HOT)).status_code
    codes, seen, ok = go(main())
    assert codes == [401, 401, 401] and seen == 0 and world.calls and ok == 200


# ── 3. C1: a poll during a forced scan ──────────────────────────────────────────────────────────────────────────
BOTH = [pytest.param(HP, HOT, "full:40", id="hot-pullback"), pytest.param(PE, PRE, "full:session:200", id="premarket-entry")]


def _slow_scan(monkeypatch, mod, sec, log):
    live = [0]

    def scan(*a, **k):
        log["n"] = log.get("n", 0) + 1
        i = log["n"]
        live[0] += 1
        log["peak"] = max(log.get("peak", 0), live[0])
        time.sleep(sec)
        live[0] -= 1
        prices.bulk_live_prices(["X"])
        return {"warming": False, "rows": [{"symbol": "X", "date": "2026-12-29"}], "i": i, "pass": "session", "universe": "full"}
    monkeypatch.setattr(mod, "scan", scan)


@pytest.mark.parametrize("env", ["", "thread"])
@pytest.mark.parametrize("mod,url,key", BOTH)
def test_C1_a_poll_during_a_forced_scan_makes_one_scan_and_gets_the_fresh_board(world, monkeypatch, mod, url, key, env):
    monkeypatch.setenv(O.ENV, env)
    log: dict = {}
    _slow_scan(monkeypatch, mod, 0.6, log)
    mod._CACHE[key] = {"ts": world.clock - 600, "data": {"rows": [], "i": 0}, "warming": False}

    async def main():
        async with client(new_app()) as c:
            async def poll():
                await asyncio.sleep(0.2)
                return (await c.get(url)).json()
            _, p = await asyncio.gather(c.get(url + "?force=true"), poll())
            await asyncio.sleep(0.8)                           # a second scan, had one been started, would show by now
            return p
    p = go(main())
    assert log == {"n": 1, "peak": 1} and len(world.calls) == 1
    assert p["i"] == 1 and not p.get("warming")


# ── 4. the invariant: never more than today ─────────────────────────────────────────────────────────────────────
REQS = {"poll": (40, False, False), "force": (40, True, False), "force+record": (40, True, True), "poll20": (20, False, False)}
STARTS = [None, (0, False), (600, False), (600, True)]


class Count:
    """Runs one order of requests today's way (one after another) and through the real handlers and lanes."""
    def __init__(self, w, monkeypatch, mod):
        self.w, self.mod, self.pend, self.at_once = w, mod, [], False
        self.scans, self.records = 0, 0
        outer = self

        class Refresh:
            def __init__(self, target=None, daemon=None):
                self.target = target

            def start(self):
                self.target() if outer.at_once else outer.pend.append(self.target)
        monkeypatch.setattr(mod, "threading", types.SimpleNamespace(Lock=threading.Lock, Thread=Refresh))
        monkeypatch.setattr(PE, "current_pass", lambda now=None: "session")

        def scan(*a, **k):
            self.scans += 1
            prices.bulk_live_prices(["X"])
            return {"warming": False, "rows": [], "i": self.scans}
        monkeypatch.setattr(mod, "scan", scan)

        def record(data):
            self.records += not data.get("warming")
            return True
        monkeypatch.setattr(mod, "record", record)
        self.key = "full:40" if mod is HP else "full:session:40"
        self.old = frozen_handler(HOT if mod is HP else PRE)

    def handler(self, fn, req):
        limit, force, record = REQS[req]
        kw = {} if self.mod is HP else {"pass_name": None}
        return fn(universe="full", limit=limit, force=force, record=record, **kw)

    def start(self, st):
        self.scans = self.records = 0
        self.w.calls.clear()
        self.pend.clear()
        clear()
        if st:
            self.mod._CACHE[self.key] = {"ts": self.w.clock - st[0], "data": {"rows": []}, "warming": st[1]}

    def total(self):
        while self.pend:
            self.pend.pop(0)()
        return self.scans, len(self.w.calls), self.records

    async def today(self, seq, st):
        self.start(st)
        for r in seq:
            await self.handler(self.old, r)
        return self.total()

    async def after(self, groups, st):
        """Each group overlaps: all its requests are waiting before the first one runs."""
        new = SD.get_hot_pullback if self.mod is HP else SD.get_premarket_entry
        self.start(st)
        O.reset()
        for group in groups:
            ev = threading.Event()
            hold = asyncio.ensure_future(O.run("board", ("gate",), partial(ev.wait, 30), limit_sec=30))
            await asyncio.sleep(0)
            tasks = [asyncio.ensure_future(self.handler(new, r)) for r in group]
            await asyncio.sleep(0)
            while O.status()["lanes"]["page"]["running"]:      # only the two-lane control ever gets here
                await asyncio.sleep(0.0005)
            ev.set()
            await asyncio.gather(hold, *tasks)
        return self.total()


def _cuts(seq):
    for bits in itertools.product((0, 1), repeat=len(seq) - 1):
        out = [[seq[0]]]
        for b, r in zip(bits, seq[1:]):
            out.append([r]) if b else out[-1].append(r)
        yield out


def _orders(rnd):
    for size in (1, 2, 3):
        for seq in itertools.product(REQS, repeat=size):
            for st in STARTS:
                for at_once in (True, False):
                    for groups in _cuts(seq):
                        yield seq, st, at_once, groups
    for _ in range(200):
        seq = tuple(rnd.choice(list(REQS)) for _ in range(rnd.randint(4, 8)))
        groups, i = [], 0
        while i < len(seq):
            k = rnd.randint(1, 5)
            groups.append(list(seq[i:i + k]))
            i += k
        yield seq, rnd.choice(STARTS), rnd.random() < 0.5, groups


async def _sweep(c, cases):
    n = fewer = 0
    more = []
    for seq, st, at_once, groups in cases:
        c.at_once = at_once
        t = await c.today(seq, st)
        a = await c.after(groups, st)
        n += 1
        fewer += a < t
        if any(x > y for x, y in zip(a, t)) or (t[2] and not a[2]):
            more.append((seq, st, at_once, groups, t, a))
    return n, fewer, more


@pytest.mark.parametrize("mod", [HP, PE], ids=["hot-pullback", "premarket-entry"])
def test_INVARIANT_never_more_scans_provider_calls_or_records_than_today(world, monkeypatch, mod):
    monkeypatch.setenv(O.ENV, "thread")
    c = Count(world, monkeypatch, mod)

    async def main():
        return await _sweep(c, _orders(random.Random(7)))
    n, fewer, more = asyncio.run(main())
    assert n == 2336 + 200 and more == [], more[:3]
    assert fewer > 0, "identical requests do share"


@pytest.mark.parametrize("mod", [HP, PE], ids=["hot-pullback", "premarket-entry"])
def test_CONTROL_the_same_check_catches_a_two_lane_design(world, monkeypatch, mod):
    """The first design ran unforced calls on their own lane. The check above must find it guilty, or it proves nothing."""
    monkeypatch.setenv(O.ENV, "thread")
    c = Count(world, monkeypatch, mod)
    real = O.run

    async def two_lanes(lane, key, fn, **kw):
        unforced = key[0] != "gate" and key[-2] is False
        return await real("page" if unforced else lane, key, fn, **kw)
    monkeypatch.setattr(O, "run", two_lanes)

    async def main():
        return await _sweep(c, itertools.islice(_orders(random.Random(7)), 0, None, 3))
    _, _, more = asyncio.run(main())
    assert len(more) > 20


def test_two_identical_recording_calls_at_once_store_one_row_and_get_the_same_bytes(world, monkeypatch):
    _slow_scan(monkeypatch, PE, 0.2, {})

    async def main():
        async with client(new_app()) as c:
            return await asyncio.gather(*(c.get(PRE + "?force=true&record=true") for _ in range(2)))
    a, b = go(main())
    assert len(world.writes) == 2 and a.status_code == b.status_code == 200, "today: one after another"
    world.writes.clear()
    world.calls.clear()
    clear()
    monkeypatch.setenv(O.ENV, "thread")
    a, b = go(main())
    assert len(world.writes) == len(world.calls) == 1 and a.content == b.content and a.json()["recorded"] is True


# ── 5. C3: late, hung and queued records ────────────────────────────────────────────────────────────────────────
def test_the_limits_are_the_crons_own():
    lines = [x for x in (BACKEND / "crontab").read_text(encoding="utf-8").splitlines() if "curl" in x and not x.lstrip().startswith("#")]
    for path, limit, n in ((HOT, SD.HOT_PULLBACK_LIMIT_SEC, 4), (PRE, SD.PREMARKET_LIMIT_SEC, 5)):
        got = [float(re.search(r"\s-m (\d+)\s", x).group(1)) for x in lines if path + "?" in x]
        assert got == [limit] * n
    assert RA.HOTTEST_LIMIT_SEC < 100, "Cloudflare cuts at about 100 s"


def _warned(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "api_offload" and r.levelno >= logging.WARNING]


@pytest.mark.parametrize("record", ["true", "false"])
@pytest.mark.parametrize("mod,url,key", BOTH)
def test_C3_a_scan_past_the_limit_is_a_503_and_still_records_once(world, monkeypatch, caplog, mod, url, key, record):
    monkeypatch.setenv(O.ENV, "thread")
    monkeypatch.setattr(SD, "HOT_PULLBACK_LIMIT_SEC", 0.3)
    monkeypatch.setattr(SD, "PREMARKET_LIMIT_SEC", 0.3)
    _slow_scan(monkeypatch, mod, 0.8, {})

    async def main():
        async with client(new_app()) as c:
            r = await c.get(f"{url}?force=true&record={record}")
            early = list(world.writes)
            await until(lambda: O.status()["lanes"]["board"]["hung"] == 0)
            return r, early
    r, early = go(main())
    assert r.status_code == 503 and "still building" in r.json()["detail"] and early == []
    assert len(world.writes) == (record == "true"), "the job went on and stored its record, once"
    msgs = _warned(caplog)
    assert len(msgs) == 1 and url.rsplit("/", 1)[1] in msgs[0] and "full" not in msgs[0] and "@" not in msgs[0]


@pytest.mark.parametrize("mod,url,key", BOTH)
def test_C3_after_a_hung_read_the_next_forced_call_works_and_a_queued_record_is_stored(world, monkeypatch, mod, url, key):
    monkeypatch.setenv(O.ENV, "thread")
    monkeypatch.setattr(SD, "HOT_PULLBACK_LIMIT_SEC", 0.6)
    monkeypatch.setattr(SD, "PREMARKET_LIMIT_SEC", 0.6)
    ev, n = gate(), []

    def scan(*a, **k):
        n.append(1)
        if len(n) == 1:
            ev.wait(20)
        return {"warming": False, "rows": [{"symbol": "X", "date": "2026-12-29"}], "i": len(n), "pass": "session", "universe": "full"}
    monkeypatch.setattr(mod, "scan", scan)

    async def main():
        async with client(new_app()) as c:
            async def later():
                await asyncio.sleep(0.2)
                return await c.get(url + "?force=true&record=true")
            hung, queued = await asyncio.gather(c.get(url + "?force=true"), later())
            stored = len(world.writes)
            again = await c.get(url + "?force=true")
            return hung, queued, stored, again
    hung, queued, stored, again = go(main())
    assert hung.status_code == 503
    assert queued.status_code == 200 and stored == 1
    assert again.status_code == 200 and again.json()["i"] == 3, "a new scan, not the stuck one"


# ── 5b. V2: a scan that ends late never replaces a newer stored row ─────────────────────────────────────────────
def _late_first(monkeypatch, mod, days=("2026-12-28", "2026-12-28"), slow=1.0):
    """The first scan is slow, the second quick; each board says which scan built it."""
    k = [0]

    def scan(*a, **kw):
        k[0] += 1
        i = k[0]
        time.sleep(slow if i == 1 else 0.05)
        return {"warming": False, "rows": [{"symbol": "X", "date": days[i - 1], "live": False}], "as_of": f"scan {i}",
                "pass": "session", "universe": "full"}
    monkeypatch.setattr(mod, "scan", scan)
    monkeypatch.setattr(SD, "HOT_PULLBACK_LIMIT_SEC", 0.4)
    monkeypatch.setattr(SD, "PREMARKET_LIMIT_SEC", 0.4)


def _two_recording_calls(url=HOT):
    async def main():
        async with client(new_app()) as c:
            codes = [(await c.get(url + "?force=true&record=true")).status_code for _ in range(2)]
            await until(lambda: O.status()["lanes"]["board"]["hung"] == 0)
            return codes
    return go(main())


def _rows_by_day(world):
    out = {}
    for _, _, flt, doc, _ in world.writes:
        out[flt["day"]] = doc["as_of"]
    return out


@pytest.mark.parametrize("env,codes,writes", [("", [200, 200], ["scan 1", "scan 2"]), ("thread", [503, 200], ["scan 2"])])
def test_V2_the_newer_scan_is_what_stays_stored(world, monkeypatch, caplog, env, codes, writes):
    monkeypatch.setenv(O.ENV, env)
    _late_first(monkeypatch, HP)
    assert _two_recording_calls() == codes
    assert _rows_by_day(world) == {"2026-12-28": "scan 2"} and [w[3]["as_of"] for w in world.writes] == writes
    said = [r for r in caplog.records if "late scan was not stored" in r.getMessage()]
    assert len(said) == (env == "thread")


def test_NEG_V2_a_late_scan_of_another_day_is_stored(world, monkeypatch):
    monkeypatch.setenv(O.ENV, "thread")
    _late_first(monkeypatch, HP, days=("2026-12-24", "2026-12-23"))
    assert _two_recording_calls() == [503, 200]
    assert _rows_by_day(world) == {"2026-12-23": "scan 2", "2026-12-24": "scan 1"}


def test_NEG_V2_a_late_scan_is_stored_when_the_newer_store_failed(world, monkeypatch):
    monkeypatch.setenv(O.ENV, "thread")
    _late_first(monkeypatch, HP)
    coll = HP._db().hot_pullback_runs
    real = coll.replace_one

    def replace_one(flt, doc, upsert=False):
        if doc["as_of"] == "scan 2":
            raise OSError("mongo down")
        real(flt, doc, upsert=upsert)
    monkeypatch.setattr(coll, "replace_one", replace_one)
    assert _two_recording_calls() == [503, 200]
    assert _rows_by_day(world) == {"2026-12-28": "scan 1"}


def test_V2_a_store_given_up_half_way_does_not_block_the_next_and_the_newer_row_is_put_back(world, monkeypatch):
    monkeypatch.setenv(O.ENV, "thread")
    _late_first(monkeypatch, HP, slow=0.0)
    coll, ev = HP._db().hot_pullback_runs, gate()
    real = coll.replace_one

    def replace_one(flt, doc, upsert=False):
        if doc["as_of"] == "scan 1":
            ev.wait(20)                                        # the write hangs, then lands late
        real(flt, doc, upsert=upsert)
    monkeypatch.setattr(coll, "replace_one", replace_one)

    async def main():
        async with client(new_app()) as c:
            codes = [(await c.get(HOT + "?force=true&record=true")).status_code for _ in range(2)]
            before = _rows_by_day(world)
            ev.set()
            await until(lambda: O.status()["lanes"]["board"]["hung"] == 0)
            return codes, before
    assert go(main()) == ([503, 200], {"2026-12-28": "scan 2"})
    assert [w[3]["as_of"] for w in world.writes] == ["scan 2", "scan 1", "scan 2"]


def test_V2_premarket_adds_a_row_per_pass_so_a_late_one_replaces_nothing(world, monkeypatch):
    monkeypatch.setenv(O.ENV, "thread")
    _late_first(monkeypatch, PE)
    assert _two_recording_calls(PRE) == [503, 200]
    assert [(w[1], w[2]["as_of"]) for w in world.writes] == [("insert", "scan 2"), ("insert", "scan 1")]


@pytest.mark.parametrize("env", [None, "off", "banana"])
def test_NEG_V2_the_inline_path_never_uses_the_turns(world, monkeypatch, env):
    monkeypatch.delenv(O.ENV, raising=False) if env is None else monkeypatch.setenv(O.ENV, env)
    monkeypatch.setattr(SD, "_TURNS", iter(()))
    monkeypatch.setattr(SD, "_record_in_turn", None)
    _late_first(monkeypatch, HP, slow=0.0)
    assert _two_recording_calls() == [200, 200] and len(world.writes) == 2


@pytest.mark.parametrize("mod,url,key", BOTH)
def test_a_give_up_frees_the_scan_locks_and_leaves_the_cached_boards(world, monkeypatch, mod, url, key):
    monkeypatch.setenv(O.ENV, "thread")
    _late_first(monkeypatch, mod, slow=0.8)
    other = {"ts": world.clock, "data": {"rows": [], "i": "other"}, "warming": False}
    mod._CACHE["other"] = other

    async def main():
        async with client(new_app()) as c:
            code = (await c.get(url + "?force=true")).status_code
            left = dict(mod._SCAN_LOCKS), dict(mod._CACHE)
            await until(lambda: O.status()["lanes"]["board"]["hung"] == 0)
            return code, left
    assert go(main()) == (503, ({}, {"other": other}))


# ── 6. C7: hang-ups and a burst of sorts ────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("env", ["", "thread"])
def test_C7_a_client_that_hangs_up_changes_nothing(world, monkeypatch, env):
    import uvicorn
    monkeypatch.setenv(O.ENV, env)
    log: dict = {}
    _slow_scan(monkeypatch, HP, 0.8, log)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(new_app(), log_level="critical", lifespan="off"))
    t = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[sock])), daemon=True)
    t.start()
    try:
        end = time.monotonic() + 10
        while not server.started and time.monotonic() < end:
            time.sleep(0.01)
        c = socket.create_connection(sock.getsockname())
        c.sendall(f"GET {HOT}?force=true&record=true HTTP/1.1\r\nHost: t\r\n\r\n".encode())
        time.sleep(0.3)
        c.close()
        while not world.writes and time.monotonic() < end:
            time.sleep(0.01)
    finally:
        server.should_exit = True
        t.join(10)
    assert log["n"] == 1 and len(world.writes) == 1 and not t.is_alive()


def test_C7_ten_sorts_at_once_all_answer_in_order_and_a_repeated_sort_is_built_once(world, monkeypatch):
    monkeypatch.setenv(O.ENV, "thread")
    built, answered = [], []

    def build(payload, **k):
        built.append(k["sort"])
        time.sleep(0.03)
        return {"sectors": [], "sorted_by": k["sort"]}
    monkeypatch.setattr(H, "build_live", build)
    sorts = [f"s{i}" for i in range(10)]

    async def main():
        async with client(new_app()) as c:
            async def one(s):
                r = await c.get(HOTTEST, params={"sort": s})
                answered.append(s)
                return r.status_code, r.json()["sorted_by"]
            return await asyncio.gather(*(one(s) for s in sorts + ["s9"]))
    out = go(main())
    assert out == [(200, s) for s in sorts + ["s9"]]
    assert built == sorts and answered[:9] == sorts[:9]


@pytest.mark.parametrize("path,a,b", [
    (HOTTEST, "sort=rel_5d", "sort=rel_21d"), (HOTTEST, "dir=asc", "dir=desc"), (HOTTEST, "names=1", "names=2"),
    (HOTTEST, "basis=close", "basis=premarket"), (HOTTEST, "then_by=rel_5d:asc", "then_by=rel_5d:desc"),
    (HOT, "limit=1", "limit=40"), (HOT, "universe=full", "universe=sp500"), (PRE, "pass=premarket", "pass=session"),
    (PRE, "limit=1", "limit=2"), (PRE, "universe=full", "universe=sp500")])
def test_NEG_requests_that_differ_never_share_an_answer(world, monkeypatch, path, a, b):
    """Both wait behind a held lane, so they would share if their keys were the same."""
    async def main(together):
        clear()
        async with client(new_app()) as c:
            if not together:
                return [(await c.get(f"{path}?{q}")).content for q in (a, b)]
            ev = gate()
            holds = [asyncio.ensure_future(O.run(lane, ("gate",), partial(ev.wait, 20), limit_sec=20)) for lane in O.LANES]
            await asyncio.sleep(0)
            asks = [asyncio.ensure_future(c.get(f"{path}?{q}")) for q in (a, b)]
            await until(lambda: sum(x["waiting"] + x["shared"] for x in O.status()["lanes"].values()) == 2)
            ev.set()
            out = [r.content for r in await asyncio.gather(*asks)]
            await asyncio.gather(*holds)
            return out
    alone = go(main(False))
    monkeypatch.setenv(O.ENV, "thread")
    assert go(main(True)) == alone
    assert all(x["shared"] == 0 for x in O.status()["lanes"].values())


def test_a_sort_click_does_not_wait_behind_a_board_scan(world, monkeypatch):
    monkeypatch.setenv(O.ENV, "thread")
    ev, order = gate(), []

    def scan(*a, **k):
        ev.wait(20)
        return {"warming": False, "rows": []}
    monkeypatch.setattr(HP, "scan", scan)

    async def main():
        async with client(new_app()) as c:
            async def one(name, url):
                assert (await c.get(url)).status_code == 200
                order.append(name)
                ev.set()
            cron = asyncio.ensure_future(one("cron", HOT + "?force=true"))
            await until(lambda: O.status()["lanes"]["board"]["running"])
            await asyncio.wait_for(one("sort", HOTTEST), 10)
            await cron
    go(main())
    assert order == ["sort", "cron"]


# ── 7. the loop keeps running ───────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("env", ["thread", "", "banana"])
def test_the_loop_ticks_through_a_two_second_scan_only_when_switched_on(world, monkeypatch, env):
    monkeypatch.setenv(O.ENV, env)
    _slow_scan(monkeypatch, HP, 2.0, {})
    gaps = []

    async def ticker():
        last = time.monotonic()
        while True:
            await asyncio.sleep(0.01)
            now = time.monotonic()
            gaps.append(now - last)
            last = now

    async def main():
        t = asyncio.ensure_future(ticker())
        await asyncio.sleep(0.05)
        async with client(new_app()) as c:
            r = await c.get(HOT + "?force=true")
        await asyncio.sleep(0.05)
        t.cancel()
        return r.status_code
    assert go(main()) == 200
    assert max(gaps) < 0.5 if env == "thread" else max(gaps) >= 1.9


# ── 8. guard: no new blocking route ─────────────────────────────────────────────────────────────────────────────
# Every `async def` route that never awaits, so all it does runs on the event loop. These are the ones left on 2026-12-29.
# A new one fails the test: await something, use `asyncio.to_thread`, write a plain `def`, or use a lane. Taking a name
# OFF this list is always right.
BLOCKING = {
    "access/api.py":
        "admin_access_catalog",
    "catalysts/api.py":
        "deep_dive gabbar_levels gabbar_levels_list get_alert_history get_calendar get_frenzy_radar get_halts "
        "get_insiders get_launches get_launches_batch get_multi_day_accum get_predictions get_premarket get_stale "
        "get_timeline list_recent_launches refresh_launches scan_catalysts trigger_alert_sweep",
    "chat/api.py":
        "chat_send",
    "daytrading/api.py":
        "backtest_symbol backtest_yesterday list_strategies paper_reset signal_lab_watch_add signal_lab_watch_remove "
        "signal_lab_watchlist",
    "desk/api.py":
        "get_history get_report",
    "finnhub_client/api.py":
        "finnhub_v2_cache_clear finnhub_v2_health",
    "food/api.py":
        "food_eat_out food_grocery food_history food_log food_pantry_get food_pantry_set food_prefs_get "
        "food_prefs_set food_recipe_detail food_recipes_list food_today",
    "giants/api.py":
        "giants_refresh_status",
    "growth/api.py":
        "growth_at_demand growth_refresh",
    "house/api.py":
        "house_comp_add house_comp_remove house_comps_list house_dashboard house_event_add house_event_remove "
        "house_events_list house_get_config house_scrape_now house_set_config house_snapshot_post",
    "kids/api.py":
        "kids_all kids_history kids_influencers kids_log_done kids_today",
    "local_auth/api.py":
        "logout me",
    "main.py":
        "admin_todos_recipients alert_settings_get alert_settings_post auth_me cheetah company_info competitors etfs "
        "learning_backfill learning_calibrate learning_headline learning_history learning_insights "
        "learning_market_history learning_recent learning_resolve learning_scoreboard learning_ticker "
        "learning_top_winners live_accumulation live_feed_status llm_health market_macro_risk_get "
        "push_list_subscriptions push_mac_register push_mac_stream push_mac_test push_mac_unregister push_public_key "
        "push_scope_diag push_subscribe push_test push_unsubscribe push_update_prefs sepa_breakouts_scan "
        "sepa_brief_get sepa_history_by_date sepa_history_diff sepa_history_runs sepa_history_symbol "
        "sepa_india_universe sepa_longterm sepa_notify_test sepa_position_plan sepa_watchlist_add sepa_watchlist_get "
        "sepa_watchlist_remove tiny_list tiny_methodology todos_add todos_brief_slice todos_delete todos_list "
        "todos_reminder_run todos_update tv_udf_config tv_udf_symbols tv_udf_time unicorns watchlist_add "
        "watchlist_list watchlist_refresh watchlist_remove",
    "morning/brief.py":
        "morning_brief",
    "ollama_chat/api.py":
        "ollama_chat",
    "ollama_chat/hermes.py":
        "hermes_chat",
    "options/api.py":
        "get_gex_history get_soir_for_symbol get_soir_scan reclassify_only refresh_soir soir_history_by_date "
        "soir_history_for_symbol soir_history_runs",
    "orderflow/api.py":
        "get_accuracy get_orderflow",
    "orderflow/depth_api.py":
        "depth_stream",
    "orderflow/depth_service.py":
        "book health status",
    "overnight/api.py":
        "overnight_movers overnight_symbol",
    "patterns/api.py":
        "patterns_scan_status",
    "political/api.py":
        "political_disclosures",
    "portfolio/api.py":
        "portfolio_alerts_ack portfolio_alerts_run portfolio_alerts_state portfolio_corp_actions_recent "
        "portfolio_corp_actions_scan portfolio_csv_clear portfolio_csv_disk_list portfolio_csv_disk_sync "
        "portfolio_delete portfolio_plaid_disconnect portfolio_plaid_exchange portfolio_plaid_link_token "
        "portfolio_position_meta_list portfolio_position_meta_set portfolio_status portfolio_transactions "
        "portfolio_upsert",
    "rotation/api.py":
        "rotation rotation_backtest rotation_changes rotation_hot rotation_members",
    "scalping/api.py":
        "scalping_config",
    "sepa/short_term/api.py":
        "sepa_short_term_rules",
    "short_interest/api.py":
        "get_short_volume get_short_volume_history",
    "supply_demand/api.py":
        "get_13d_flow_bulk get_demand_reentry_progress get_equity_premium get_flow get_for_ticker get_graph "
        "get_sector get_sectors get_session_board_progress get_subgraph get_thesis get_whales get_whales_13d "
        "get_whales_flow_bulk supply_demand_rules trade_flash_today",
    "traders/api.py":
        "trader_board traders_curated traders_list traders_refresh",
}
VERBS = {"get", "post", "put", "delete", "patch", "api_route", "head", "options"}


def _never_awaits(tree):
    for x in ast.walk(tree):
        if isinstance(x, ast.AsyncFunctionDef) and any(isinstance(d, ast.Call) and getattr(d.func, "attr", "") in VERBS
                                                       for d in x.decorator_list):
            if not any(isinstance(y, (ast.Await, ast.AsyncFor, ast.AsyncWith)) for y in ast.walk(x)):
                yield x.name


def test_no_new_route_blocks_the_loop():
    known = {(f, name) for f, names in BLOCKING.items() for name in names.split()}
    found = set()
    for p in sorted(BACKEND.rglob("*.py")):
        f = p.relative_to(BACKEND).as_posix()
        if not f.startswith((".venv/", "tests/", "scripts/")):
            found |= {(f, name) for name in _never_awaits(ast.parse(p.read_text(encoding="utf-8")))}
    assert len(known) == 194
    assert found - known == set(), "a route that never awaits blocks the whole api while it runs"
    assert not {"get_hot_pullback", "get_premarket_entry", "rotation_hottest"} & {name for _, name in found}


def test_NEG_the_guard_sees_a_blocking_route():
    src = "@router.get('/x')\nasync def a():\n    return scan()\n@router.get('/y')\nasync def b():\n    return await c()\n" \
          "@router.get('/z')\ndef d():\n    return scan()\n"
    assert list(_never_awaits(ast.parse(src))) == ["a"]
