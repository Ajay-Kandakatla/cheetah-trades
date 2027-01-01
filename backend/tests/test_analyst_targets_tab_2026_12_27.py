"""🔭 Analyst targets — the reader, the tab answer and the two routes (spec analyst-targets rev 4 §3.2-§3.5, WP-2; paging, the
High ADR overlap and the company facts: the follow-up spec §3.3-§3.6 and §4, F3).

Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet?" /
"MAKE SURE they have bonde sales check mark" / "Add a bonde score as a column".

Mongo is the house fake behind the real read-only `ReadDb`; its collections raise on every write. The clock is a Sunday
(2026-12-27), so the last closed session is Thursday 12-24 (a half day). The two JSON fixtures are this file's own answers,
byte for byte: `AT_WRITE_FIXTURES=1` rewrites them, and the frontend's fixture test reads them.
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from analyst_targets import overlap as O
from analyst_targets import read as R
from analyst_targets import sales as SALES
from analyst_targets import tab as AT
from chart_maps import news_fud
from mcp_rs.db import Accessor
from ollama_chat.api import PRIMARY_ADMIN_EMAIL as OWNER          # read by NAME, never retyped
from sepa import analyst_pulse, analyst_targets as T
from sepa import board_metrics, prices, research, scanner, stock_analysis
from sepa import adr, buyable_verdict as BV
from tests._mcp_rs_fakes import WRITE_NAMES, Factory, FakeDb, RecColl
from tests.test_analyst_targets_sales_2026_12_27 import FAIL_REV, PASS_REV, PENDING, ZERO_REV, M, fund, strings
from tests.test_sepa_contracts import _attribution_violations

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 27, 12, 0, tzinfo=ET)
TODAY, SESSION = NOW.date(), date(2026, 12, 24)
DAY = 86400
OTHER = "someone@example.com"
HERE = Path(__file__).parent
TAB_FIX = HERE / "fixtures" / "analyst_targets_served_2026_12_27.json"
MAP_FIX = HERE / "fixtures" / "analyst_targets_map_2026_12_27.json"
TAB, MAP = AT.API_PATH, AT.MAP_PATH
WEAK_REV = PASS_REV[:4] + [61_000.0] + PASS_REV[5:]
STATES = [k for k, _ in SALES.STATES]
BANNED = re.compile(r"will reach|\bA\+|intrinsic|hit rate|track record|bounce|fair value|undervalued|\bcheap|bargain|\blikely\b|"
                    r"confirmed split|consensus action|(current|fresh) (analyst )?(target|section)|Bonde score", re.I)
CHECKED = re.compile(r"split (basis )?check|checked (split|name)|basis checked", re.I)      # follow-up spec §5 F1: never said
TOP_REV = [400 * M, 250 * M, 170 * M, 130 * M, 100 * M, 90 * M, 85 * M, 80 * M]              # Sales Confidence 100


# ───────────────────────────────────────────── the fake stores
class NoWriteColl(RecColl):
    """The house fake whose write-shaped calls RAISE, and that keeps every query."""

    def __init__(self, docs=None, fail=False):
        super().__init__(docs, fail=fail)
        self.queries: list = []

    def find(self, q=None, projection=None, **kw):
        self.queries.append((q, projection))
        if q and "claims.exposed.symbol" in q:                     # the shared matcher does not walk arrays
            self.read_calls.append("find")
            self._guard()
            want = set(q["claims.exposed.symbol"]["$in"])
            return [copy.deepcopy(d) for d in self.docs.values()
                    if any(e["symbol"] in want for c in d["claims"] for e in c["exposed"])]
        return super().find(q, projection, **kw)

    def __getattribute__(self, name):
        if name in WRITE_NAMES:
            object.__getattribute__(self, "write_calls").append(name)
            raise AssertionError(f"write reached the store: {name}")
        return object.__getattribute__(self, name)


class Db(FakeDb):
    def __getitem__(self, name):
        if name not in self.colls:
            self.colls[name] = NoWriteColl(fail=name in self.fail_names)
        return self.colls[name]

    def add(self, coll, **doc):
        self[coll].docs[doc["_id"]] = copy.deepcopy(doc)

    def finds(self) -> int:
        return sum(len(c.read_calls) for c in self.colls.values())

    def down(self, *names, up=False):
        for n in names or list(self.colls):
            self[n].fail = not up


def day_ago(n) -> str:
    return (TODAY - timedelta(days=n)).isoformat()


def sessions(n, end=SESSION):
    out, d = [], end
    while len(out) < n:
        out.append(d)
        d = R.prev_market_day(d)
    return out[::-1]


class World:
    """One name at a time: every default makes a name 70% below target with no split on record, both dates recent and a passing
    sales mark; a test changes one thing."""

    def __init__(self):
        self.db, self.scan = Db(), {"generated_at": int((NOW - timedelta(days=1)).timestamp()), "all_results": []}

    def name(self, sym, *, price=3.0, mean=10.0, copy_days=2, action_days=24, at_copy=None, error=None, n=12, acts=None,
             record="ok", rows=(), rev=PASS_REV, in_scan=True, closes=None, last=SESSION, rating="Bullish", src="0q_row",
             f=None, research_days=3, adr_pct=None, bars_adr=None, baseline=None, adr_days=6, cap=None, cap_days=48, etf=False,
             from_cache=True):
        stamp = int((NOW - timedelta(days=copy_days)).timestamp())
        if acts is None:
            acts = [] if action_days is None else [
                {"date": day_ago(action_days), "firm": "Needham", "action": "main", "from_grade": "Buy", "to_grade": "Buy",
                 "prior_pt": 12.0, "new_pt": 14.0}]
        targets = None if mean is None else {"mean": mean, "median": mean, "high": mean * 1.5, "low": mean * 0.5,
                                             "current": at_copy if at_copy is not None else price}
        self.db.add(R.PULSE_COLL, _id=sym, symbol=sym, fetched_at=stamp, targets=targets, actions=acts, error=error,
                    n_analysts=n, n_analysts_source=src if n is not None else None)
        if rating:
            self.db.add(R.RATING_COLL, _id=sym, symbol=sym, cached_at=int(NOW.timestamp()) - DAY, payload={
                "secret": "raw payload", "analyst": {
                    "available": True, "label": rating, "score_0_10": 7.5, "firms_consolidated": 10,
                    "distribution": {"strongBuy": 4, "buy": 4, "hold": 2, "sell": 0, "strongSell": 0, "bullish_pct": 80.0},
                    "history": [{"period": "2026-11-01", "score": 7.0}, {"period": "2026-12-01", "score": 7.5}]}})
        if record:
            self.db.add(R.SPLITS_COLL, _id=sym, splits={
                "status": "ok", "since": "2026-06-01", "rows": list(rows),
                "read_at": record if record != "ok" else "2026-12-27T17:00:00Z"})
        series = closes if closes is not None else [price] * (6 if bars_adr is None else 25)
        if series:
            hi = {} if bars_adr is None else {"high": price * (1 + bars_adr / 100), "low": price}
            self.db.add(R.PRICE_COLL, _id=sym, symbol=sym, bars=[
                dict({"date": datetime(d.year, d.month, d.day), "close": c, "volume": 1}, **hi)
                for d, c in zip(sessions(len(series), last), series)])
        if cap is not None:
            self.db.add(R.SHARES_COLL, _id=sym, market_cap=cap, as_of=int((NOW - timedelta(days=cap_days)).timestamp()))
        f = f if f is not None else fund(rev=rev)
        if in_scan:
            self.scan["all_results"].append({
                "symbol": sym, "name": f"{sym} Inc", "as_of_close": SESSION.isoformat(), "fundamentals": f,
                "liquidity": {"avg_dollar_vol": 5e7}, "buy_verdict": {"bonde": BV._bonde_pillar({"fundamentals": f})}})
            if adr_pct is not None:                                # a fast-scan row: its ADR is copied from the research cache
                self.scan["all_results"][-1].update(adr_pct=adr_pct, from_cache=from_cache, is_etf=etf)
                self.db.add(SALES.RESEARCH_COLL, _id=sym, symbol=sym, cached_at=(NOW - timedelta(days=adr_days)).timestamp(),
                            adr_baseline=adr_pct if baseline is None else baseline)
        elif f:
            self.db.add(SALES.RESEARCH_COLL, _id=sym, symbol=sym, cached_at=(NOW - timedelta(days=research_days)).timestamp(),
                        fundamentals=f)
        return self


def snap(px, *, trade=None, at=None):
    """One market-snapshot row: a day bar, and a stamped last trade when `at` is given."""
    return {"close": px, "open": px, "high": px, "low": px, "volume": 10, "change_pct": 0.0, "prev_day_close": px,
            "last_trade_price": (trade or px) if at else None, "last_trade_ts_ms": int(at.timestamp() * 1000) if at else None}


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now.astimezone(timezone.utc)

    def tick(self, seconds):
        self.now += timedelta(seconds=seconds)


class Tape:
    """The one outbound seam. `rows` None = a failed read."""

    def __init__(self, rows=None):
        self.rows, self.calls, self.hook = rows, 0, None

    def __call__(self, include_otc=False):
        self.calls += 1
        if self.hook:
            self.hook()
        return (self.rows, {"http": 200}) if self.rows else ({}, {"error": "HTTP 500"})


@pytest.fixture(autouse=True)
def _guards(monkeypatch):
    """Every write, provider, push or order path raises AND is recorded: a call swallowed by an except still fails."""
    import socket
    import requests
    import yfinance
    from curl_cffi import requests as curl
    from push import hooks, sender
    from sepa import canslim, notify
    seen: list = []

    def refuse(name):
        def _r(*a, **k):
            seen.append(name)
            raise AssertionError(f"forbidden call: {name}")
        return _r
    for obj, names in ((socket.socket, ("connect",)), (requests.sessions.Session, ("request",)), (curl.Session, ("request",)),
                       (yfinance, ("Ticker", "download")), (analyst_pulse, ("_coll", "refresh", "fetch_one", "get_detail")),
                       (stock_analysis, ("_get_cache",)), (research, ("_get_cache", "decision_snapshot")),
                       (news_fud, ("_coll", "ingest")), (canslim, ("fundamentals_for",)), (prices, ("_get_mongo", "load_prices")),
                       (sender, ("send_to_all", "send_to_user")), (notify, ("send_alert", "send_whatsapp")),
                       (hooks, tuple(n for n in vars(hooks) if n.startswith("notify_")))):
        for n in names:
            monkeypatch.setattr(obj, n, refuse(f"{getattr(obj, '__name__', obj)}.{n}"))
    AT._reset_memos()
    yield seen
    AT._reset_memos()
    assert seen == [], f"forbidden calls were made: {seen}"


@pytest.fixture
def env(monkeypatch):
    """bind(world, rows=None) → the world with the real reader, the real handle, a stopped clock and the tape stub."""
    def bind(world, rows=None):
        world.clock, world.tape = Clock(), Tape(rows)
        monkeypatch.setattr(AT, "_clock", world.clock)
        monkeypatch.setattr(R, "_ACC", Accessor(factory=Factory(db=world.db)))
        monkeypatch.setattr(scanner, "load_latest_shared", lambda: world.scan)
        monkeypatch.setattr(prices, "market_snapshot_with_meta", world.tape)
        AT._reset_memos()
        return world
    return bind


@pytest.fixture
def client(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from analyst_targets import api as API
    from chart_maps import api as CM
    app = FastAPI()
    app.include_router(CM.router)                                  # main.py's order: an earlier path must not shadow ours
    app.include_router(API.router)
    return TestClient(app)


def get(client, who=OTHER, **params):
    r = client.get(TAB, params=params, headers={"X-User-Email": who} if who else {})
    assert r.status_code == 200, r.text
    return r.json()


def whole(client, who=OTHER, **params):
    """The first answer, with the rows of every list and every page of it joined in the served order."""
    out = get(client, who=who, **params)
    rows = []
    for s in out["sections"]:
        n = 1
        while True:
            p = get(client, who=who, **dict(params, section=s["key"], page=n))
            rows += p["rows"]
            if n >= p["page"]["pages"]:
                break
            n += 1
    return dict(out, rows=rows)


def section(p, key):
    return next(s for s in p["sections"] if s["key"] == key)


def syms(p, key=None):
    return [r["symbol"] for r in p["rows"] if key is None or r["section"] == key]


def band(p, key):
    return next(b for b in p["bands"] if b["key"] == key)


def fixture_world() -> World:
    """One name for every state the two answers can carry."""
    w = World()
    w.name("PASS")
    w.name("WEAK", price=3.5, rev=WEAK_REV)
    w.name("ZERO", price=3.2, rev=ZERO_REV)
    w.name("PEND", price=3.1, rev=PENDING["rev"])
    w.name("STAL", price=2.9, in_scan=False, research_days=20)
    w.name("UNKN", price=2.8, in_scan=False, f={})
    w.name("CUTS", price=2.5, rating=None, acts=[
        {"date": day_ago(24), "firm": None, "action": "down", "from_grade": "Buy", "to_grade": "Hold", "prior_pt": 20.0, "new_pt": 9.0},
        {"date": day_ago(40), "firm": "JP Morgan", "action": "main", "from_grade": None, "to_grade": "Buy", "prior_pt": 0.0, "new_pt": 20.0}])
    w.name("ACTO", price=3.3, copy_days=60, action_days=95)
    w.name("ACTF", price=3.4, action_days=None, error="actions: HTTPSConnectionPool(host='secret-host')")
    w.name("COPO", price=3.6, copy_days=98, action_days=110, rev=FAIL_REV)
    w.name("NORC", price=3.7, record=None)
    w.name("LATE", price=2.2, record="2026-12-20T08:00:00Z", rev=FAIL_REV)
    w.name("SPLT", mean=80.0, rows=[{"execution_date": day_ago(10), "split_from": 1, "split_to": 8}])
    w.name("SCAL", price=3.0, at_copy=30.0)
    w.name("JUMP", price=9.0, mean=30.0)
    w.name("FETF", mean=None, error="targets: ConnectionError(host='secret-host')")
    w.name("NOTG", mean=None)
    w.name("NOPX", closes=[])
    w.name("OLDC", price=3.0, last=date(2026, 12, 10), copy_days=16)
    w.name("DEEP", price=1.0)
    w.name("MIDD", price=5.0)
    w.name("NEAR", price=7.0)
    w.name("CLOS", price=9.0)
    w.name("OVER", price=12.0)
    w.db.add(R.SHARES_COLL, _id="PASS", market_cap=2_000_000_000, as_of=int((NOW - timedelta(days=120)).timestamp()))
    w.db.add(board_metrics.COLL, _id="PASS", fetched_at=NOW.timestamp() - DAY, shares_yoy={
        "pct": 12.5, "reason": None, "period": "Q3 2026", "prior_period": "Q3 2025", "filed": "2026-11-05"}, debt=62_811_000.0,
        cash=788_873_024.0, sector="Technology", balance_meaningful=True, capital_returns={
            "ttm_operating_cash_flow": -290_755_375.0, "ttm_fcf": -311_596_650.0, "period_end": "2026-09-30", "filing_date": "2026-11-05"})
    w.db[R.SPLITS_COLL].docs["PASS"]["sec"] = {"status": "ok", "since": "2026-09-13", "read_at": "2026-12-20T18:53:23Z", "filings": [
        {"form": "424B7", "filed": "2026-12-09", "items": ""}, {"form": "8-K", "filed": "2026-12-09", "items": "3.02,8.01"}]}
    rated_only(w, "NOCP")
    return w


def rated_only(w, sym):
    """A rating and closes on file, and no target copy at all."""
    w.name(sym)
    del w.db[R.PULSE_COLL].docs[sym]
    w.scan["all_results"] = [r for r in w.scan["all_results"] if r["symbol"] != sym]
    return w


def no_copy(w, *names):
    for sym in names:
        del w.db[R.PULSE_COLL].docs[sym]
    return w


def overlap_world() -> World:
    """BWOK meets everything; each other name changes one thing."""
    w = World()
    ok = dict(price=4.54, mean=16.25, rev=TOP_REV, adr_pct=9.24, bars_adr=8.47, cap=564_600_000)

    def add(sym, **kw):
        w.name(sym, **dict(ok, **kw))
    add("BWOK")
    add("SCOR", rev=PASS_REV)                                      # fail: 77 is not 100
    add("SPEN", rev=PENDING["rev"])                                # the sales read has no score
    add("SIDE", adr_pct=6.64, bars_adr=5.17)                       # the two ADR figures disagree
    add("LOWA", adr_pct=5.0, bars_adr=5.0)                         # fail: both under
    add("NOSC", in_scan=False, f={})                               # not in the latest scan
    add("BASE", baseline=9.0)                                      # the research doc no longer holds the scan's figure
    add("ADRO", adr_days=17)                                       # the figure is too old
    add("PRCY", price=20.0, mean=90.0)                             # fail
    add("NOPR", closes=[])                                         # no price, no bars
    add("CAPO", cap_days=91)
    add("CAPN", cap=None)
    add("CAPB", cap=3_000_000_000)                                 # fail
    add("RATI", mean=9.0)                                          # fail
    add("TOLD", copy_days=91)                                      # our copy is too old
    add("UNVR", record=None)                                       # split record missing
    add("HELD", rows=[{"execution_date": day_ago(10), "split_from": 1, "split_to": 8}])
    add("SCAL", at_copy=45.4)
    add("OACT", action_days=147)                                   # met: the age of the firm action is shown, not judged
    add("NCPY")                                                    # High ADR, never copied
    add("FCPY", mean=None, error="targets: ConnectionError(host='secret-host')")
    add("ECPY", mean=None)
    add("NCPF", price=20.0)                                        # High ADR, never copied, and over the price limit
    add("ETFX", etf=True)
    add("ETFN", etf=True)
    w.name("PLNO", mean=None)                                      # on file, no target, not a High ADR name
    return no_copy(w, "NCPY", "NCPF", "ETFN")


def fixture_tape():
    trade = datetime(2026, 12, 24, 16, 30, tzinfo=ET)
    return {"PASS": snap(3.0, trade=3.05, at=trade), "WEAK": snap(3.5), "JUMP": snap(9.0, trade=2.25, at=trade), "ZZZZ": snap(1.0)}


# ───────────────────────────────────────────── the pinned answers
def _pin(path: Path, got: dict) -> None:
    text = json.dumps(got, ensure_ascii=False, indent=1) + "\n"
    if os.environ.get("AT_WRITE_FIXTURES") == "1":
        path.write_text(text, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == text


def test_the_served_fixture_is_this_answer_byte_for_byte(env, client):
    env(fixture_world(), fixture_tape())
    got = {"default": get(client), "all": get(client, sales="all"),
           "older_copy": get(client, section="copy_old"), "unverified": get(client, section="split_unverified", sales="all")}
    env(overlap_world())
    got.update(overlap=get(client, view="overlap", symbol="PRCY"), overlap_undecided=get(client, view="overlap", section="unknown", ov_adr="8"))
    _pin(TAB_FIX, got)
    d, a = got["default"], got["all"]
    assert {r["sales"]["state"] for r in a["rows"]} == set(STATES)
    assert [r["symbol"] for r in a["rows"] if r["sales"]["score"] == 0] == ["ZERO"]
    assert [r["symbol"] for r in d["rows"] if r["sales"]["weak_base"]] == ["WEAK"]
    assert section(d, "copy_old")["count"] == 0 and section(d, "copy_old")["hidden"] == [{"key": "fail", "label": "Fail", "count": 1}]
    assert "fud" not in json.dumps(got).lower() and OWNER not in json.dumps(got)


def test_the_map_fixture_is_this_answer_byte_for_byte(env, client):
    env(fixture_world())
    names = ["PASS", "NORC", "SCAL", "SPLT", "FETF", "NOTG", "NOPX", "NOCP", "GHOST"]
    got = client.get(MAP, params={"symbols": ",".join(names)}).json()
    _pin(MAP_FIX, got)
    assert list(got["items"]) == names
    assert [got["items"][s]["state"] for s in names] == [
        "ok", "unverified", "scale_unverified", "quarantined", "fetch_failed", "no_target", "no_price", "no_copy", "no_data"]


# ───────────────────────────────────────────── the default answer
def test_default_is_the_60_80_below_band_passes_only_and_every_row_adds_up(env, client):
    env(fixture_world(), fixture_tape())
    assert syms(get(client)) == ["CUTS", "PASS", "WEAK"], "one answer = one list, the main one first (follow-up spec §3.3)"
    p = whole(client)
    assert p["params"] == {"view": "targets", "section": "both_dates", "band": "below_60_80", "sort": "discount", "dir": "desc", "rating": "all", "sales": "pass", "symbol": None}
    assert all(r["sales"]["state"] == "pass" and r["sales"]["passed"] is True for r in p["rows"])
    assert syms(p, "both_dates") == ["CUTS", "PASS", "WEAK"]
    assert syms(p, "action_old") == ["ACTO", "ACTF"] and syms(p, "copy_old") == [] and syms(p, "split_unverified") == ["NORC"]
    assert [s["key"] for s in p["sections"]] == [k for k, _ in T.SECTIONS]
    assert p["count_line"] == ("Any rating: 10 names with no split on record in the window read (basis not proven) · 7 of them with our "
                               "copy and the latest single-firm action within 90 days · 2 research only, split unverified")      # §3.6
    assert p["session_close"] == "2026-12-24" and p["action_feed_through"] == day_ago(24) and p["status"] == "ready"
    assert p["lines"]["honesty"] == ("Analyst targets are opinions with unknown dates. Nothing here shows that price moves to a target. "
                                     "Research and watch only.")


def identities(p):
    c = p["counts"]
    assert c["docs"] == c["with_target"] + c["fetch_failed"] + c["no_target"]
    counted, apart = sum(b["count"] for b in p["bands"]), sum(b["split_unverified"] for b in p["bands"])
    assert c["with_target"] == c["quarantined"] + c["scale_unverified"] + c["no_price"] + counted + apart
    assert c["split_ok"] == counted and c["split_unverified"] == apart
    for b in p["bands"]:
        assert b["count"] == b["both_dates"] + b["action_old"] + b["copy_old"]
    assert c["with_target"] == sum(c[f"sales_{s}"] for s in STATES)
    assert c["with_target"] == c["copy_7d"] + c["copy_90d"] + c["copy_older"]
    assert c["with_target"] == c["firm_action_90d"] + c["firm_action_older"] + c["firm_action_none"] == c["coverage_unknown"]
    assert c["price_jump_live"] <= c["scale_unverified"] and c["priced_live"] + c["priced_close"] == counted + apart
    assert c["thin"] is None
    for s in p["sections"]:
        assert s["before_sales"] == s["count"] + sum(h["count"] for h in s["hidden"])
        assert (s["empty"] is None) == (s["count"] > 0)
    v = {x["key"]: x for x in p["sales_views"]}
    for k in ("count", "split_unverified"):
        assert sum(v[s][k] for s in STATES) == v["all"][k]
    g = p["page"]
    assert g["total"] == section(p, g["section"])["count"] and len(p["rows"]) == (g["to"] - g["from"] + 1 if g["total"] else 0)
    assert not {"rows_max", "truncated"} & set(p) and "rows_max" not in p["thresholds"] and "shown" not in p["sections"][0]
    assert g["size"] == AT.PAGE_ROWS and {r["section"] for r in p["rows"]} <= {g["section"]}


@pytest.mark.parametrize("params", [{}, {"sales": "all"}, {"band": "at_60_80"}, {"rating": "high", "sales": "fail"}])
def test_the_identities_hold_in_every_view(env, client, params):
    env(fixture_world(), fixture_tape())
    p = get(client, **params)
    identities(p)
    assert p["counts"]["docs"] == 24 and p["counts"]["scale_unverified"] == 2 and p["counts"]["price_jump_live"] == 1
    assert (p["counts"]["fetch_failed"], p["counts"]["no_target"], p["counts"]["quarantined"], p["counts"]["no_price"]) == (1, 1, 1, 2)


# ───────────────────────────────────────────── band edges, through the route
@pytest.mark.parametrize("px, key, text", [
    (1.99, "over_80_below", "80.10% below"), (2.0, "below_60_80", "80.00% below"), (4.0, "below_60_80", "60.00% below"),
    (4.004, "below_40_60", "59.96% below"), (6.0, "at_60_80", "40.00% below"), (8.0, "at_60_80", "20.00% below")])
def test_band_edges_through_the_route(env, client, px, key, text):
    env(World().name("EDGE", price=px))
    p = get(client, band=key)
    assert syms(p) == ["EDGE"] and p["rows"][0]["band"] == key and p["rows"][0]["math"]["discount_text"] == text
    assert [b["key"] for b in p["bands"] if b["count"]] == [key]


@pytest.mark.parametrize("px, key", [(8.01, "below_0_20"), (10.0, "at_or_above"), (12.0, "at_or_above")])
def test_NEG_near_and_above_target_are_counted_never_listed(env, client, px, key):
    env(World().name("EDGE", price=px))
    p = get(client, band=key, symbol="edge")
    assert p["params"]["band"] == T.DEFAULT_BAND and p["rows"] == []           # an unlisted band is not a view
    assert band(p, key)["count"] == 1 and p["lookup"]["state"] == "row" and "Counted, not listed." in p["lookup"]["text"]


# ───────────────────────────────────────────── dates and sections
def test_NEG_a_refetched_copy_never_enters_the_main_list(env, client):
    for days in (98, 2, 0):
        env(World().name("AAA", copy_days=days, action_days=110))
        p = whole(client)
        assert section(p, "both_dates")["count"] == 0
        assert syms(p) == ["AAA"] and p["rows"][0]["section"] == ("copy_old" if days > 90 else "action_old")
    row = p["rows"][0]
    assert row["target"]["provider_as_of"] is None and row["target"]["provider_as_of_text"] == T.CONSENSUS_DATE_TEXT
    assert row["actions"]["latest_single_firm_day"] == day_ago(110) and row["target"]["fetched_day"] == day_ago(0)


@pytest.mark.parametrize("copy_days, action_days, key", [(90, 90, "both_dates"), (91, 90, "copy_old"), (90, 91, "action_old"), (91, 200, "copy_old")])
def test_the_ninety_day_edges_and_a_name_stale_on_both(env, client, copy_days, action_days, key):
    env(World().name("AAA", copy_days=copy_days, action_days=action_days))
    p = whole(client)
    assert syms(p, key) == ["AAA"]
    keys = [f["key"] for f in p["rows"][0]["flags"]]
    assert ("old_copy" in keys) is (copy_days > 90) and ("old_action" in keys) is (action_days > 90)


# ───────────────────────────────────────────── split basis
def test_an_unverified_name_is_research_only_until_its_record_is_read_again(env, client):
    env(World().name("AAA", record=None))
    p = whole(client)
    assert syms(p, "split_unverified") == ["AAA"] and p["rows"][0]["flags"][0]["key"] == "split_unverified"
    assert all(b["count"] == 0 for b in p["bands"]) and band(p, "below_60_80")["split_unverified"] == 1
    assert [section(p, k)["before_sales"] for k in ("both_dates", "action_old", "copy_old")] == [0, 0, 0]
    assert p["ratings"][0]["count"] == 0 and p["ratings"][0]["split_unverified"] == 1
    assert get(client, symbol="AAA")["lookup"]["row"]["section"] == "split_unverified"
    env(World().name("AAA"))
    q = get(client)
    assert syms(q, "both_dates") == ["AAA"] and band(q, "below_60_80")["count"] == 1


def test_NEG_a_split_on_record_and_a_scale_mismatch_are_two_lists_and_never_a_band(env, client):
    env(fixture_world())
    p = get(client, sales="all")
    assert [(x["symbol"], x["reason"]) for x in p["quarantine"]] == [("SPLT", "split_after_action")]
    assert [(x["symbol"], x["reason"]) for x in p["scale_unverified"]] == [("SCAL", "price_mismatch")]
    assert p["quarantine"][0]["split"] == {"execution_date": day_ago(10), "split_from": 1, "split_to": 8}
    assert (p["quarantine"][0]["latest_single_firm"], p["quarantine"][0]["latest_single_firm_day"]) == ("Needham", day_ago(24))
    assert "split" not in p["scale_unverified"][0] and "split" not in p["scale_unverified"][0]["text"].lower()
    for key in [k for k, _, listed in T.BANDS if listed]:
        assert not {"SPLT", "SCAL"} & set(syms(whole(client, band=key, sales="all")))
    assert get(client, symbol="SPLT")["lookup"]["state"] == "quarantine"
    look = get(client, symbol="SCAL")["lookup"]
    assert look["state"] == "scale_unverified" and look["row"] is None and look["band"] is None and "split" not in look["text"].lower()


def test_live_jump_is_held_out_then_a_step_warning_then_a_mismatch(env, client):
    """90 stored, 100 target, 22.50 live: out of the bands, cause not claimed. Later the stored history decides."""
    at = datetime(2026, 12, 28, 10, 0, tzinfo=ET)
    w = env(World().name("AAA", price=90.0, mean=100.0), {"AAA": snap(22.5, at=at)})
    w.clock.now = at
    p = get(client, symbol="AAA")
    assert [(x["symbol"], x["reason"]) for x in p["scale_unverified"]] == [("AAA", "price_jump_live")]
    assert p["scale_unverified"][0]["text"].startswith("Price scale unverified: $22.50 now vs $90.00 at the 12-24 close. Cause not known")
    assert p["rows"] == [] and all(b["count"] + b["split_unverified"] == 0 for b in p["bands"]) and p["counts"]["price_jump_live"] == 1
    assert p["lookup"]["state"] == "scale_unverified"

    nxt = datetime(2026, 12, 28, 18, 0, tzinfo=ET)
    w = env(World().name("AAA", mean=100.0, at_copy=90.0, closes=[90.0] * 5 + [22.5], last=date(2026, 12, 28)))
    w.clock.now = nxt
    row = whole(client)["rows"][0]
    assert row["symbol"] == "AAA" and [f["text"] for f in row["flags"] if f["key"] == "price_step"] == ["4.00x one-day move on 12-28, after this copy"]
    assert (row["section"], row["basis"]["reason"]) == ("split_unverified", "move_after_record"), "read 12-27, moved 12-28: follow-up spec §3.6 row 10"

    w = env(World().name("AAA", mean=100.0, at_copy=90.0, closes=[22.5] * 6, last=date(2026, 12, 28)))
    w.clock.now = nxt
    assert [x["reason"] for x in get(client)["scale_unverified"]] == ["price_mismatch"]


def test_live_jump_edge_is_the_named_ratio(env, client):
    at = datetime(2026, 12, 28, 10, 0, tzinfo=ET)
    assert R.JUMP_RATIO is prices.SPLICE_MAX_JUMP_RATIO
    for live, out in ((13.5, False), (13.6, True)):
        w = env(World().name("AAA", price=10.0, mean=40.0), {"AAA": snap(live, at=at)})
        w.clock.now = at
        assert bool(get(client)["scale_unverified"]) is out


def test_a_copy_taken_before_the_close_matches_the_bar_before_and_its_own_day_is_still_checked():
    closes = list(zip([d.isoformat() for d in sessions(4)], [10.0, 10.0, 15.0, 15.0]))
    chk = R.copy_day_checks(closes, date.fromisoformat(closes[2][0]), 10.0)
    assert chk["close_on_copy_day"] == 10.0 and chk["price_step"] == {"ratio": 1.5, "day": closes[2][0]}
    assert R.copy_day_checks(closes, date.fromisoformat(closes[2][0]), 15.0)["price_step"] is None
    six = [(d, c * (6 if i > 1 else 1)) for i, (d, c) in enumerate(closes)]
    assert R.copy_day_checks(six, date.fromisoformat(closes[2][0]), 10.0)["glitch"] is True
    gone = date.fromisoformat(closes[-1][0]) + timedelta(days=prices.SPLICE_MAX_GAP_DAYS + 1)
    assert R.copy_day_checks(closes, gone, 15.0)["close_on_copy_day"] is None
    assert R.copy_day_checks([], TODAY, 1.0) == {"close_on_copy_day": None, "glitch": False, "price_step": None, "last_step_day": None}


def test_the_newest_big_move_counts_the_copy_day_and_nothing_before_it():
    """Follow-up spec §3.6 row 10. `price_step` stays the largest; `last_step_day` is the newest over the ratio."""
    days = [d.isoformat() for d in sessions(6)]
    chk = R.copy_day_checks(list(zip(days, [10.0, 10.0, 20.0, 60.0, 60.0, 90.0])), date.fromisoformat(days[2]), 20.0)
    assert (chk["price_step"], chk["last_step_day"]) == ({"ratio": 3.0, "day": days[3]}, days[5])
    own = R.copy_day_checks(list(zip(days, [10.0, 10.0, 20.0, 20.0, 20.0, 20.0])), date.fromisoformat(days[2]), 20.0)
    assert (own["price_step"], own["last_step_day"]) == (None, days[2]), "the record can be read later on the copy day itself"
    before = R.copy_day_checks(list(zip(days, [10.0, 20.0, 20.0, 20.0, 20.0, 26.9])), date.fromisoformat(days[2]), 20.0)
    assert before["last_step_day"] is None, "a move before the copy, and one under the ratio"


@pytest.mark.parametrize("read, key", [("2026-12-23T12:00:00Z", "split_unverified"), ("2026-12-24T12:00:00Z", "split_unverified"),
                                       ("2026-12-26T12:00:00Z", "both_dates")])
def test_a_big_move_on_or_after_the_record_was_read_is_research_only(env, client, read, key):
    env(World().name("AAA", mean=14.0, copy_days=5, closes=[3.0] * 5 + [4.2], at_copy=3.0, record=read))
    p = whole(client)
    assert syms(p, key) == ["AAA"] and p["rows"][0]["basis"]["reason"] == ("move_after_record" if key != "both_dates" else None)
    assert client.get(MAP, params={"symbols": "AAA"}).json()["items"]["AAA"]["state"] == ("ok" if key == "both_dates" else "unverified")


# ───────────────────────────────────────────── prices
def test_a_close_one_session_behind_prices_with_its_own_date_and_two_behind_does_not(env, client):
    env(World().name("ONE", last=date(2026, 12, 23)).name("TWO", last=date(2026, 12, 22)))
    p = get(client)
    assert syms(p) == ["ONE"] and p["rows"][0]["price"] == {
        "value": 3.0, "source": "stored close", "as_of": "2026-12-23", "as_of_kind": "close", "text": "$3.00, close of 12-23"}
    assert p["unpriced"] == [{"symbol": "TWO", "text": "no live quote, and the last stored close is old (12-22)"}]
    m = client.get(MAP, params={"symbols": "ONE,TWO"}).json()["items"]
    assert m["ONE"]["as_of"]["price"] == "2026-12-23" and (m["TWO"]["state"], m["TWO"]["as_of"]["price"]) == ("no_price", None)


def test_NEG_a_bar_after_the_last_closed_session_is_not_a_close(env, client):
    w = env(World().name("AAA", closes=[3.0, 3.0, 9.0], last=date(2026, 12, 28)))
    w.clock.now = datetime(2026, 12, 28, 11, 0, tzinfo=ET)
    assert get(client)["rows"][0]["price"]["text"] == "$3.00, close of 12-24"


def test_a_trade_keeps_its_own_time_and_a_day_bar_says_when_it_was_read(env, client):
    env(fixture_world(), fixture_tape())
    p = get(client)
    by = {r["symbol"]: r["price"] for r in p["rows"]}
    assert (by["PASS"]["as_of_kind"], by["PASS"]["text"]) == ("print", "$3.05, last trade 12-24 16:30 ET")
    assert (by["WEAK"]["as_of_kind"], by["WEAK"]["text"]) == ("read", "$3.50, read 12:00 ET")
    assert by["CUTS"]["as_of_kind"] == "close"
    assert p["quotes"]["state"] == "live" and p["quotes"]["text"] == "Massive quotes read 12-27 12:00 ET, market closed"
    assert p["counts"]["priced_live"] == 2


@pytest.mark.parametrize("last", [SESSION, date(2026, 12, 10)])
@pytest.mark.parametrize("day, live", [(24, True), (23, True), (22, False), (10, False)])
def test_a_last_trade_older_than_the_stored_close_limit_is_no_quote(env, client, last, day, live):
    at = datetime(2026, 12, day, 15, 59, tzinfo=ET)
    env(World().name("AAA", last=last).name("BBB"), {"AAA": snap(3.0, trade=3.05, at=at), "BBB": snap(3.0)})
    p = get(client, symbol="AAA")
    by = {r["symbol"]: r["price"] for r in p["rows"]}
    assert by["BBB"]["as_of_kind"] == "read" and p["counts"]["priced_live"] == (2 if live else 1)
    assert "trade_day" not in by["BBB"]
    if live:
        assert by["AAA"]["text"] == "$3.05, last trade 12-%d 15:59 ET" % day
    elif last == SESSION:
        assert by["AAA"]["text"] == "$3.00, close of 12-24" and by["AAA"]["as_of_kind"] == "close"
    else:
        assert "AAA" not in by and p["lookup"]["state"] == "unpriced"
        assert p["unpriced"] == [{"symbol": "AAA", "text": "no live quote, and the last stored close is old (12-10)"}]


def test_the_last_trade_limit_is_the_stored_close_limit_itself():
    for n in range(4):
        day = sessions(4)[-1 - n].isoformat()
        assert (day >= R.oldest_price_day(SESSION)) is (R.close_block([(day, 1.0)], SESSION)["state"] == "ok") is (
            n <= R.CLOSE_MAX_SESSIONS_BEHIND)
    assert R.oldest_price_day(None) is None
    old = {"A": {"trade_day": "2026-12-24"}, "B": {"trade_day": None}}
    assert list(AT._recent(old, None)) == ["B"], "with no session a trade's age cannot be checked"


RTH = datetime(2026, 12, 28, 13, 50, tzinfo=ET)


def test_quotes_are_stamped_once_and_one_call_a_minute(env, client):
    w = env(World().name("AAA"), {"AAA": snap(3.1)})
    w.clock.now = RTH
    first = get(client)
    w.clock.tick(45)
    again = get(client)
    assert w.tape.calls == 1
    assert again["quotes"]["read_at"] == first["quotes"]["read_at"] == "2026-12-28T13:50:00-05:00"
    assert again["rows"][0]["price"] == first["rows"][0]["price"] and "read 13:50 ET" in again["rows"][0]["price"]["text"]
    w.clock.tick(AT.QUOTE_TTL_SEC - 46)
    get(client)
    assert w.tape.calls == 1
    w.clock.tick(1)
    assert "read 13:51 ET" in get(client)["rows"][0]["price"]["text"] and w.tape.calls == 2


def test_a_closed_market_reuses_quotes_for_the_longer_ttl(env, client):
    w = env(World().name("AAA"), {"AAA": snap(3.1)})
    get(client)
    w.clock.tick(AT.BASE_TTL_SEC - 1)
    get(client)
    assert w.tape.calls == 1
    w.clock.tick(1)
    get(client)
    assert w.tape.calls == 2


@pytest.mark.parametrize("bad", [None, {"ZZZZ": snap(1.0)}, "raise"])
def test_a_failed_or_empty_snapshot_backs_off_for_a_minute(env, client, bad):
    w = env(World().name("AAA"), bad if bad != "raise" else None)
    if bad == "raise":
        def boom():
            raise RuntimeError("https://host/?apiKey=SECRET")
        w.tape.hook = boom
    w.clock.now = RTH
    for _ in range(3):
        p = get(client)
        assert p["quotes"]["state"] == "stored_close" and p["quotes"]["read_at"] is None and syms(p) == ["AAA"]
        assert "SECRET" not in json.dumps(p)
        w.clock.tick(19)
    assert w.tape.calls == 1
    w.clock.tick(3)
    get(client)
    assert w.tape.calls == 2


def test_after_a_failure_the_previous_quotes_keep_their_own_time_and_expire(env, client):
    w = env(World().name("AAA"), {"AAA": snap(3.1)})
    w.clock.now = RTH
    get(client)
    w.tape.rows = None
    w.clock.tick(61)
    p = get(client)
    assert p["quotes"]["state"] == "live" and p["quotes"]["read_at"] == "2026-12-28T13:50:00-05:00" and w.tape.calls == 2
    w.clock.tick(AT.BASE_TTL_SEC - 61)
    assert get(client)["quotes"]["state"] == "stored_close"


def test_eight_callers_on_a_slow_snapshot_make_one_call_and_seven_never_wait(env):
    w = env(World().name("AAA"), {"AAA": snap(3.1)})
    AT.base(AT._clock)                                             # warm the Mongo build: only the quote read is slow
    started, release = threading.Event(), threading.Event()

    def slow():
        started.set()
        assert release.wait(20)
    w.tape.hook = slow
    out, slow_out = [], []
    one = threading.Thread(target=lambda: slow_out.append(AT.served()))
    one.start()
    assert started.wait(20)
    rest = [threading.Thread(target=lambda: out.append(AT.served())) for _ in range(7)]
    [t.start() for t in rest]
    [t.join(20) for t in rest]
    assert len(out) == 7 and slow_out == [], "seven answered while the snapshot was still running"
    assert all(p["quotes"]["state"] == "stored_close" and p["status"] == "ready" for p in out)
    release.set()
    one.join(20)
    assert w.tape.calls == 1 and slow_out[0]["quotes"]["state"] == "live"


def test_the_switch_off_makes_no_call(env, client, monkeypatch):
    w = env(World().name("AAA"), {"AAA": snap(3.1)})
    monkeypatch.setattr(AT, "QUOTES_LIVE", False)
    assert get(client)["quotes"]["state"] == "stored_close" and w.tape.calls == 0


# ───────────────────────────────────────────── the build memo
def test_the_build_is_read_once_per_ttl(env, client):
    w = env(World().name("AAA"))
    get(client)
    n = w.db.finds()
    assert n == 7                                                  # pulse, ratings, splits, closes, shares, metrics, research
    w.clock.tick(AT.BASE_TTL_SEC - 1)
    get(client, sales="all", band="at_60_80", sort="revision")
    assert w.db.finds() == n
    w.clock.tick(1)
    get(client)
    assert w.db.finds() == 2 * n


@pytest.mark.parametrize("coll", [R.PULSE_COLL, R.RATING_COLL, R.SPLITS_COLL, R.PRICE_COLL, R.SHARES_COLL, board_metrics.COLL,
                                  SALES.RESEARCH_COLL])
def test_a_store_down_on_a_cold_start_is_an_error_that_backs_off_and_recovers(env, client, coll):
    w = env(World().name("AAA"))
    w.db.down(coll)
    p = get(client)
    assert p["status"] == "error" and p["rows"] == [] and p["reason"] == AT.BUILD_FAILED_TEXT and p["lines"]["honesty"]
    assert set(p) == set(AT._shell(p["params"], NOW))
    n = w.db.finds()
    w.db.down(coll, up=True)
    get(client)
    assert w.db.finds() == n, "no read inside the back-off"
    w.clock.tick(AT.QUOTE_TTL_SEC)
    assert get(client)["status"] == "ready"


def test_a_failed_rebuild_serves_the_previous_build_marked_stale(env, client):
    w = env(World().name("AAA"))
    first = get(client)
    w.db.down()
    w.clock.tick(AT.BASE_TTL_SEC)
    p = get(client)
    assert p["status"] == "ready" and p["stale_build"] is True and syms(p) == ["AAA"]
    assert p["base_built_at"] == first["base_built_at"] != p["generated_at"]
    w.db.down(up=True)
    w.clock.tick(AT.QUOTE_TTL_SEC)
    assert get(client)["stale_build"] is False


# ───────────────────────────────────────────── failed copy vs no target
def test_NEG_a_failed_copy_is_never_no_target_on_either_route(env, client):
    env(fixture_world())
    p = get(client, symbol="FETF")
    assert [x["symbol"] for x in p["failed"]] == ["FETF"] and p["lookup"]["state"] == "fetch_failed"
    assert get(client, symbol="NOTG")["lookup"]["state"] == "no_target"
    m = client.get(MAP, params={"symbols": "FETF,NOTG"}).json()["items"]
    assert "copy failed" in m["FETF"]["text"] and "no target" not in m["FETF"]["text"] and "no target" in m["NOTG"]["text"]
    act = next(r for r in whole(client)["rows"] if r["symbol"] == "ACTF")
    assert act["actions"]["read_failed"] is True and "could not be read" in act["actions"]["text"] and act["section"] == "action_old"
    assert "secret" not in json.dumps([p, m])


def test_NEG_a_name_never_copied_is_not_copied_on_both_routes_and_never_no_target(env, client):
    env(rated_only(World().name("NOTG", mean=None), "NOCP"))
    m = client.get(MAP, params={"symbols": "NOCP,NOTG"}).json()["items"]
    assert (m["NOCP"]["state"], m["NOCP"]["text"]) == ("no_copy", "🔭 Analyst: Bullish (2026-12) · target not copied")
    assert (m["NOTG"]["state"], m["NOTG"]["text"]) == ("no_target", "🔭 Analyst: Bullish (2026-12) · no target")
    look = get(client, symbol="NOCP")["lookup"]
    assert (look["state"], look["text"]) == ("not_on_file", "Target not copied: no analyst target copy on file.")
    assert "no target" not in json.dumps([m["NOCP"], look]).lower()
    assert get(client, symbol="NOTG")["lookup"]["text"] == "Our copy of 12-25 holds no target."


# ───────────────────────────────────────────── the sales filter
@pytest.mark.parametrize("view", STATES)
def test_each_sales_view_shows_only_its_own_state(env, client, view):
    env(fixture_world(), fixture_tape())
    p = get(client, sales=view)
    assert p["rows"] and {r["sales"]["state"] for r in p["rows"]} == {view} and p["params"]["sales"] == view
    assert p["sales_line"].endswith(f"Shown: {view} only.")


def test_the_sales_filter_moves_no_band_rating_or_count(env, client):
    env(fixture_world(), fixture_tape())
    base = get(client)
    for view in STATES[1:] + ["all", "junk"]:
        p = get(client, sales=view)
        for k in ("bands", "ratings", "count_line", "counts", "sales_views", "quarantine", "scale_unverified"):
            assert p[k] == base[k], (view, k)
    assert get(client, sales="junk")["rows"] == base["rows"]
    held = {x["symbol"] for x in base["quarantine"] + base["scale_unverified"]}
    assert held and not held & set(syms(get(client, sales="all")))


def test_an_all_fail_main_list_says_why_it_is_empty(env, client):
    env(World().name("AAA", rev=FAIL_REV).name("BBB", rev=FAIL_REV).name("CCC", rev=PENDING["rev"]))
    s = section(get(client), "both_dates")
    assert (s["count"], s["before_sales"]) == (0, 3)
    assert s["hidden"] == [{"key": "fail", "label": "Fail", "count": 2}, {"key": "pending", "label": "Pending", "count": 1}]
    assert "2 fail" in s["empty"] and "1 pending" in s["empty"]
    env(World())
    p = get(client)
    assert p["status"] == "ready" and section(p, "both_dates")["empty"] == AT.EMPTY_TEXT["both_dates"] and p["counts"]["docs"] == 0


def test_the_filter_runs_before_the_page(env, client):
    w = World()
    for i in range(60):
        w.name(f"N{i:03d}", price=2.0 + i / 40, rev=PASS_REV if i >= 50 else FAIL_REV, rating=None)
    env(w)
    p = get(client)                                                # §3.3: nothing is cut, the sales filter comes first
    assert len(p["rows"]) == 10 and (p["page"]["pages"], p["page"]["total"]) == (1, 10)
    q = get(client, sales="all")
    assert len(q["rows"]) == AT.PAGE_ROWS and q["page"]["total"] == 60 == len(syms(whole(client, sales="all")))


def test_unverified_names_never_share_a_list_with_the_others(env, client):
    w = World()
    for i in range(80):
        w.name(f"N{i:03d}", price=2.0 + i / 60, record="ok" if i >= 40 else None, rating=None)
    env(w)
    p = whole(client)
    assert (section(p, "both_dates")["count"], section(p, "split_unverified")["count"]) == (40, 40) and len(p["rows"]) == 80
    assert all((r["basis"]["state"] == "ok") == (r["section"] != "split_unverified") for r in p["rows"])
    identities(get(client, section="split_unverified", page=2))


def test_lookup_ignores_the_filter_and_says_so(env, client):
    env(fixture_world(), fixture_tape())
    look = get(client, symbol=" pend ")["lookup"]
    assert look["symbol"] == "PEND" and look["state"] == "row" and look["row"]["sales"]["state"] == "pending"
    assert look["text"].endswith("Hidden by the sales filter (Bonde sales check: pending).")
    assert "Hidden" not in get(client, symbol="PEND", sales="all")["lookup"]["text"]
    states = {s: get(client, symbol=s)["lookup"]["state"] for s in ("SPLT", "JUMP", "NOPX", "GHOST", "MIDD")}
    assert states == {"SPLT": "quarantine", "JUMP": "scale_unverified", "NOPX": "unpriced", "GHOST": "not_on_file", "MIDD": "row"}
    assert get(client)["lookup"] is None and get(client, symbol="  ")["lookup"] is None


# ───────────────────────────────────────────── sorts
def sort_world():
    w = World()
    w.name("HIGH", price=3.0).name("ZERO", price=2.5, rev=ZERO_REV).name("NULL", price=2.2, rev=PENDING["rev"])
    w.name("TIES", price=3.5)
    return w


@pytest.mark.parametrize("d, want", [("desc", ["HIGH", "TIES", "ZERO", "NULL"]), ("asc", ["ZERO", "HIGH", "TIES", "NULL"])])
def test_sales_score_sorts_zero_as_a_value_and_null_last_both_ways(env, client, d, want):
    env(sort_world())
    p = get(client, sales="all", sort="sales_score", dir=d)
    assert syms(p) == want                                         # HIGH before TIES: the bigger discount breaks the tie
    assert [r["sales"]["score"] for r in p["rows"]][-1] is None and 0 in [r["sales"]["score"] for r in p["rows"]]


@pytest.mark.parametrize("sort", ["action_date", "eps_count", "revision"])
@pytest.mark.parametrize("d", ["asc", "desc"])
def test_unknown_sorts_last_in_both_directions(env, client, sort, d):
    w = World()
    for s, n, days in (("AAA", 12, 24), ("BBB", 0, 40)):
        w.name(s, n=n, action_days=days)
    w.name("NONE", price=2.1, n=None, action_days=None, error="actions: down", copy_days=2)
    env(w)
    entries = [e for e in (AT._entry(f, None) for f in R.blocks_for(None, now=NOW, with_context=True).values())]
    for e in entries:
        e["section"] = "both_dates"                                # one section, so only the sort value decides
    got = [e["symbol"] for e in AT.ordered(entries, sort, d)]
    assert got[-1] == "NONE"
    if sort != "revision":
        assert got == (["AAA", "BBB", "NONE"] if d == "desc" else ["BBB", "AAA", "NONE"])


def test_sections_come_before_the_sort(env, client):
    env(fixture_world())
    for s, _ in AT.SORTS:
        for d in AT.DIRS:
            order = [AT.SECTION_ORDER[r["section"]] for r in whole(client, sort=s, dir=d, sales="all")["rows"]]
            assert order == sorted(order), (s, d)


def test_rating_filter_and_its_counts(env, client):
    env(World().name("AAA").name("BBB", rating="Neutral").name("CCC", rating=None).name("DDD", rating="Very Bullish", record=None))
    p = whole(client, rating="high")
    assert syms(p) == ["AAA", "DDD"]
    assert [(r["key"], r["count"], r["split_unverified"]) for r in p["ratings"]] == [("all", 3, 1), ("high", 1, 1)]
    assert [v["count"] for v in p["sales_views"] if v["key"] == "all"] == [1] and band(p, "below_60_80")["count"] == 3
    assert next(r for r in get(client)["rows"] if r["symbol"] == "CCC")["rating"]["text"] == "rating unknown"


def test_the_two_head_lines_name_their_own_scope(env, client):
    env(World().name("AAA").name("BBB", rating="Neutral").name("CCC", rating=None, rev=FAIL_REV))
    p, h = get(client), get(client, rating="high")
    assert p["count_line"] == h["count_line"] and h["count_line"].startswith(
        "Any rating: 3 names with no split on record in the window read (basis not proven)")
    assert p["sales_line"].startswith("Bonde sales check in this band: 2 pass · 1 fail")
    assert h["sales_line"].startswith("Bonde sales check in this band, high rating only: 1 pass · 0 fail")
    assert set(AT.RATING_SCOPE) == set(dict(AT.RATINGS))


def test_NEG_bad_parameters_become_the_defaults(env, client):
    env(World().name("AAA"))
    want = {"view": "targets", "section": "both_dates", "band": "below_60_80", "sort": "discount", "dir": "desc", "rating": "all", "sales": "pass", "symbol": None}
    assert get(client, band="x", sort="coverage", dir="up", rating="1", sales="PASS")["params"] == want
    assert AT.served(band=1, sort=None, direction=[], rating={}, sales=float("nan"), symbol=3, view=[], section=5, page={}, limits=7,
                     now=NOW)["params"] == want
    assert get(client, view="OVERLAP", section="met", page="x", ov_adr="x")["params"] == want
    assert get(client, view="overlap", section="both_dates")["params"] == dict(want, view="overlap", section="met")


# ───────────────────────────────────────────── coverage, context, the shared scan
def test_an_eps_count_is_never_target_coverage(env, client):
    env(World().name("AAA", n=3).name("BBB", n=0, src="empty_frame").name("CCC", n=None))
    p = get(client)
    cov = {r["symbol"]: r["target"]["coverage"] for r in p["rows"]}
    assert all(c["target_n"] is None and c["thin"] is None for c in cov.values())
    assert [cov[s]["eps_n"] for s in ("AAA", "BBB", "CCC")] == [3, 0, None]
    assert p["counts"]["thin"] is None and p["counts"]["coverage_unknown"] == 3 and p["counts"]["eps_count_on_file"] == 2
    assert not [f for r in p["rows"] for f in r["flags"] if f["key"] == "thin_coverage"]
    said = [s for s in strings(p) if "target coverage" in s.lower()]
    assert said and all("unknown" in s for s in said)


def test_context_carries_each_source_with_its_own_date_or_null(env, client):
    env(fixture_world())
    by = {r["symbol"]: r for r in get(client)["rows"]}
    assert by["PASS"]["name"] == "PASS Inc" and by["PASS"]["context"] == {
        "market_cap": 2e9, "market_cap_as_of": day_ago(120), "avg_dollar_vol": 5e7, "liquidity_as_of": "2026-12-24",
        "shares_yoy_pct": 12.5, "shares_yoy_reason": None, "shares_yoy_period": "Q3 2026", "shares_filed": "2026-11-05",
        "adr_pct": None, "adr_as_of": None, "adr_why": O.NO_ADR, "adr_bars_pct": None, "adr_bars_day": None}
    assert by["WEAK"]["context"]["market_cap"] is None and by["WEAK"]["context"]["shares_yoy_pct"] is None


def test_the_shared_scan_is_never_touched_and_the_metrics_read_keeps_the_owners_filter(env, client):
    w = env(fixture_world(), fixture_tape())
    before = copy.deepcopy(w.scan)
    get(client, sales="all", symbol="PASS")
    get(client, view="overlap", symbol="PASS")
    assert w.scan == before
    (query, proj), = w.db[board_metrics.COLL].queries
    assert query["fetched_at"] == {"$gte": NOW.timestamp() - T.COPY_OLD_DAYS * DAY} and "PASS" in query["_id"]["$in"]
    assert set(query) == {"_id", "fetched_at"} and proj == R.METRICS_PROJ


def test_NEG_a_failed_share_count_read_is_never_not_on_file(env, client):
    """`board_metrics.snapshot` hides its own failure as {}; this reader must not."""
    w = env(fixture_world())
    assert board_metrics.snapshot(["PASS"], db=w.db, max_age_sec=10 ** 9)["PASS"]["shares_yoy"]["pct"] == 12.5
    w.db.down(board_metrics.COLL)
    assert board_metrics.snapshot(["PASS"], db=w.db) == {}
    with pytest.raises(R.StoreDown):
        R.blocks_for(["PASS"], now=NOW, with_context=True)
    p = get(client)
    assert p["status"] == "error" and p["rows"] == []


def test_an_old_metrics_doc_is_not_used(env, client):
    w = fixture_world()
    w.db[board_metrics.COLL].docs["PASS"]["fetched_at"] = NOW.timestamp() - (T.COPY_OLD_DAYS + 1) * DAY
    env(w)
    assert next(r for r in get(client)["rows"] if r["symbol"] == "PASS")["context"]["shares_yoy_pct"] is None


def test_no_scan_on_file_still_answers(env, client, monkeypatch):
    env(World().name("AAA", in_scan=False))
    monkeypatch.setattr(scanner, "load_latest_shared", lambda: None)
    row = get(client)["rows"][0]
    assert row["name"] is None and row["context"]["avg_dollar_vol"] is None and row["sales"]["source"] == "research_cache"
    assert row["sales"]["source_text"].endswith("the latest scan could not be read")


# ───────────────────────────────────────────── the High ADR overlap, through the route (follow-up spec §3.4)
MET = {"BWOK", "OACT"}
MISSED = {"SCOR": "Sales Confidence", "LOWA": "ADR", "PRCY": "price", "CAPB": "market cap", "RATI": "price against target", "NCPF": "price"}


def test_one_name_per_limit_and_state(env, client):
    env(overlap_world())
    p, u = get(client, view="overlap"), get(client, view="overlap", section="unknown")
    assert set(syms(p)) == MET and p["params"]["section"] == "met" and p["rows"][0]["overlap"]["missing"] == []
    assert {r["symbol"]: r["overlap"]["missing"] for r in u["rows"]} == {
        "SPEN": ["Sales Confidence"], "SIDE": ["ADR"], "NOSC": ["Sales Confidence", "ADR"], "BASE": ["ADR"], "ADRO": ["ADR"],
        "NOPR": ["ADR", "price", "price against target"], "CAPO": ["market cap"], "CAPN": ["market cap"], "TOLD": ["price against target"],
        "UNVR": ["split basis"], "HELD": ["price against target", "split basis"], "SCAL": ["price", "price against target", "split basis"],
        "NCPY": ["price against target", "split basis"], "FCPY": ["price against target", "split basis"],
        "ECPY": ["price against target", "split basis"]}
    assert p["overlap"]["counts"] == {"judged": 23, "met": 2, "unknown": 15, "fail": 6, "fail_with_unknown": 1, "unknown_no_target": 3,
                                      "fail_no_target": 1, "not_judged": 2}
    assert p["overlap"]["line"] == ("2 names meet the five limits, split basis not proven · 15 undecided, 3 of them High ADR names without a "
                                    "usable target · 6 miss a known limit")
    assert p["overlap"]["honesty"] == O.HONESTY and p["overlap"]["ignored"] == [] and p["overlap"]["target_field"] == "mean"
    assert [(s["key"], s["label"], s["short"], s["count"], s["before_sales"], s["hidden"], s["empty"]) for s in p["sections"]] == [
        ("met", "Limits met, split basis not proven", "Limits met", 2, 2, [], None),
        ("unknown", "Undecided: something is missing", "Undecided", 15, 15, [], None)]
    for sym, what in MISSED.items():
        look = get(client, view="overlap", symbol=sym)["lookup"]
        assert look["state"] == "row" and look["text"].startswith(f"Misses a known limit: {what}.") and look["row"]["overlap"]["group"] == "fail"
        assert "fail" in {x["state"] for x in look["row"]["overlap"]["legs"]} and sym not in syms(p) + syms(u)


def test_every_overlap_row_carries_its_limits_dates_and_unknowns(env, client):
    env(overlap_world())
    rows = whole(client, view="overlap")["rows"]
    assert len(rows) == 17
    for r in rows:
        legs = {x["key"]: x for x in r["overlap"]["legs"]}
        assert list(legs) == [k for k, _, _ in O.LEGS] and all(x["text"] for x in legs.values())
        assert legs["basis"]["state"] in ("none_found", "unknown") and "score" in r["sales"] and "source_day" in r["sales"]
        assert {"market_cap", "market_cap_as_of", "adr_pct", "adr_as_of", "adr_why", "adr_bars_pct", "adr_bars_day"} <= set(r["context"])
        assert {"mean", "median", "fetched_day", "provider_as_of"} <= set(r["target"]) and r["target"]["provider_as_of"] is None
        assert r["target"]["provider_as_of_text"].startswith("unknown") and r["target"]["coverage"]["text"].startswith("coverage unknown")
        assert "currency not on file" in legs["target"]["text"] and r["overlap"]["action"]["text"]
        assert r["risk"]["line"] and len(r["risk"]["facts"]) == 6 and r["chip"]["text"]
    by = {r["symbol"]: r for r in rows}
    assert by["OACT"]["overlap"]["action"]["old"] is True and "over 90 days old" in by["OACT"]["overlap"]["action"]["text"]
    legs = {x["key"]: x for x in by["BWOK"]["overlap"]["legs"]}
    assert legs["adr"]["text"] == "9.24% on the High ADR tab (read 2026-12-21) · 8.47% from our stored bars to 2026-12-24"
    assert legs["cap"]["text"] == "$565M, read 2026-11-09 (48 days ago), not today's" and legs["basis"]["state"] == "none_found"
    assert by["NCPY"]["target"]["fetched_day"] is None and [by["NCPY"][k] for k in ("math", "basis", "band", "section")] == [None] * 4
    assert by["NOPR"]["price"] is None and by["HELD"]["math"] is None and by["HELD"]["price"]["value"] == 4.54


def test_NEG_high_adr_names_without_a_copy_touch_nothing_of_the_targets_view(env, client):
    """Follow-up spec §4: they reach only the overlap and the quote list."""
    env(overlap_world())
    a = whole(client, sales="all", band="at_60_80")
    w = overlap_world()
    w.scan["all_results"] = [r for r in w.scan["all_results"] if r["symbol"] not in ("NCPY", "NCPF")]
    env(w)
    b = whole(client, sales="all", band="at_60_80")
    skip = ("views",)
    assert {k: v for k, v in a.items() if k not in skip} == {k: v for k, v in b.items() if k not in skip}
    assert (a["views"][1]["unknown"], b["views"][1]["unknown"]) == (15, 14)
    env(overlap_world())
    p = get(client, symbol="NCPY")
    assert (p["lookup"]["state"], p["lookup"]["text"]) == ("not_on_file", "Target not copied: no analyst target copy on file.")
    blob = json.dumps({k: v for k, v in p.items() if k not in ("lookup", "params")})
    assert "NCPY" not in blob and "NCPF" not in blob and p["counts"]["docs"] == 23
    assert [x["symbol"] for x in p["failed"]] == ["FCPY"] and p["counts"]["no_target"] == 2, "a failed or empty copy is on file, as before"
    texts = {s: next(x["text"] for x in r["overlap"]["legs"] if x["key"] == "target") for s, r in (
        (r["symbol"], r) for r in whole(client, view="overlap")["rows"]) if s in ("NCPY", "FCPY", "ECPY")}
    assert texts == {"NCPY": "no target copy on file; currency not on file", "FCPY": "our target copy of 2026-12-25 failed; currency not on file",
                     "ECPY": "our copy of 2026-12-25 holds no mean target; currency not on file"}


def test_a_name_without_a_copy_is_priced_by_the_same_quote_call(env, client):
    w = env(overlap_world(), {"NCPY": snap(16.0), "BWOK": snap(4.6), "ETFN": snap(9.0)})
    p = get(client, view="overlap", symbol="NCPY")
    assert w.tape.calls == 1 and p["lookup"]["text"].startswith("Misses a known limit: price.")
    assert p["lookup"]["row"]["price"]["source"] == "Massive"
    assert get(client)["counts"]["priced_live"] == 1, "BWOK only: the other is in no count"


def test_NEG_an_etf_and_a_name_outside_both_boards_are_not_judged(env, client):
    env(overlap_world())
    everyone = set(syms(whole(client, view="overlap")))
    assert not {"ETFX", "ETFN", "PLNO"} & everyone
    for sym, state in (("ETFX", "row"), ("ETFN", "not_on_file"), ("PLNO", "no_target"), ("GHOST", "not_on_file")):
        look = get(client, view="overlap", symbol=sym)["lookup"]
        assert look["state"] == state and look["text"].endswith(AT.NOT_JUDGED_TEXT) and "overlap" not in (look["row"] or {})
        assert "sales filter" not in look["text"]


def test_the_limits_are_echoed_named_and_really_applied(env, client):
    env(overlap_world())
    p = get(client, view="overlap", ov_score="77", ov_cap="junk", ov_ratio="2", ov_adr="3", ov_target="high", ov_price="")
    assert p["overlap"]["ignored"] == ["ADR limit", "market cap limit", "price against target limit", "mean or median choice"]
    assert {k: v for k, v in p["params"].items() if k.startswith("ov_")} == {"ov_score": "77"} and syms(p) == ["SCOR"]
    assert [(x["param"], x["value"], x["default"]) for x in p["overlap"]["limits"]][:2] == [("ov_score", 77.0, 100.0), ("ov_adr", 6.0, 6.0)]
    t = get(client, ov_score="77")
    assert t["overlap"] is None and t["params"]["ov_score"] == "77", "the other view keeps them, so going back restores them"
    assert t["views"] == [{"key": "targets", "label": "By discount"}, {"key": "overlap", "label": "📏 High ADR overlap", "met": 1,
                                                                       "unknown": section(p, "unknown")["count"]}] == p["views"]
    assert not [k for k in get(client, view="overlap", ov_adr="6", ov_target="mean")["params"] if k.startswith("ov_")]


def test_the_targets_controls_change_nothing_in_the_overlap_and_are_echoed(env, client):
    env(overlap_world())
    a = get(client, view="overlap", section="unknown")
    asked = {"band": "at_60_80", "rating": "high", "sales": "fail", "sort": "revision", "dir": "asc"}
    b = get(client, view="overlap", section="unknown", **asked)
    assert a["rows"] == b["rows"] and a["overlap"] == b["overlap"] and a["sections"] == b["sections"] and a["page"] == b["page"]
    assert {k: b["params"][k] for k in asked} == asked
    assert all("overlap" not in r for r in whole(client, sales="all")["rows"]), "the limits are on the overlap's rows only"


def test_NEG_the_overlap_serves_no_head_line_of_the_filters_it_ignores(env, client):
    env(overlap_world())
    for params in ({}, {"section": "unknown"}, {"sales": "fail"}, {"symbol": "PRCY"}, {"section": "met", "page": "9"}):
        p = get(client, view="overlap", **params)
        assert (p["status"], p["count_line"], p["sales_line"]) == ("ready", None, None)
        assert "Shown:" not in json.dumps(p) and p["overlap"]["line"].startswith("2 names meet the five limits")
    t = get(client)
    assert t["count_line"].startswith("Any rating:") and t["sales_line"].endswith("Shown: pass only."), "the other view keeps both"


def test_the_first_adr_figure_carries_the_day_of_the_research_read_not_the_scan(env, client):
    env(World().name("AAA", adr_pct=7.0, bars_adr=7.0).name("BBB", adr_pct=7.0, baseline=7.1, bars_adr=7.0).name("CCC", adr_pct=7.0, from_cache=False)
        .name("DDD", adr_pct=7.0, adr_days=0.5))
    ctx = {r["symbol"]: r["context"] for r in get(client)["rows"]}
    assert (ctx["AAA"]["adr_as_of"], ctx["AAA"]["adr_why"], ctx["AAA"]["liquidity_as_of"]) == ("2026-12-21", None, "2026-12-24")
    assert (ctx["BBB"]["adr_as_of"], ctx["BBB"]["adr_why"]) == (None, O.ADR_NO_DAY)
    assert ctx["CCC"]["adr_as_of"] == "2026-12-24", "worked out by the scan itself"
    assert ctx["DDD"]["adr_as_of"] is None, "a research read after the scan is not where the scan's figure came from"


def adr_bars(n=25, end=SESSION, bad=()):
    """n bars of different ranges; `bad` = positions from the newest whose low is unusable."""
    out = [{"date": datetime(d.year, d.month, d.day), "close": 10.0, "high": 10.0 + i % 7 / 10, "low": 9.0 + i % 5 / 10}
           for i, d in enumerate(sessions(n, end))]
    for i, low in bad:
        out[-1 - i]["low"] = low
    return out


def test_the_second_adr_figure_is_the_apps_own_formula_on_our_bars():
    import pandas as pd
    bars = adr_bars()
    got = R.adr_from_bars({"bars": bars}, SESSION)
    assert got == {"value": float(adr.adr_pct(pd.DataFrame(bars))), "day": "2026-12-24"} and type(got["value"]) is float
    after = dict(bars[-1], date=datetime(2026, 12, 28), high=99.0)
    twice = dict(bars[-1], high=99.0)
    assert R.adr_from_bars({"bars": bars + [after]}, SESSION) == got, "a bar after the last closed session"
    assert R.adr_from_bars({"bars": bars[:-1] + [twice, bars[-1]]}, SESSION) == got, "one bar a day, the last stored"
    assert R.adr_from_bars({"bars": bars[::-1]}, SESSION) == got, "whatever order they are stored in"


NO_ADR_BARS = {"value": None, "day": None}


@pytest.mark.parametrize("low", [None, 0, -1.0, float("nan"), "9", True])
def test_NEG_the_second_adr_figure_never_skips_a_bar(low):
    if low is not True:
        assert R.adr_from_bars({"bars": adr_bars(bad=[(19, low)])}, SESSION) == NO_ADR_BARS, "the 20th bar back"
        assert R.adr_from_bars({"bars": adr_bars(bad=[(0, low)])}, SESSION) == NO_ADR_BARS, "the newest bar"
        assert R.adr_from_bars({"bars": adr_bars(bad=[(20, low)])}, SESSION) == R.adr_from_bars({"bars": adr_bars()}, SESSION)
    assert R.adr_from_bars({"bars": adr_bars(bad=[(5, low)])}, SESSION) == NO_ADR_BARS


def test_NEG_too_few_or_old_bars_give_no_second_figure():
    assert R.adr_from_bars({"bars": adr_bars(20)}, SESSION)["value"] and R.adr_from_bars({"bars": adr_bars(19)}, SESSION) == NO_ADR_BARS
    assert R.adr_from_bars({"bars": adr_bars(end=date(2026, 12, 23))}, SESSION)["day"] == "2026-12-23", "the stored close's own limit"
    assert R.adr_from_bars({"bars": adr_bars(end=date(2026, 12, 22))}, SESSION) == NO_ADR_BARS
    for doc in (None, {}, {"bars": None}, {"bars": [None, 5, {}]}):
        assert R.adr_from_bars(doc, SESSION) == NO_ADR_BARS
    assert R.adr_from_bars({"bars": adr_bars()}, None) == NO_ADR_BARS


@pytest.mark.parametrize("coll", [R.PULSE_COLL, R.SPLITS_COLL, R.PRICE_COLL, R.SHARES_COLL, board_metrics.COLL, SALES.RESEARCH_COLL])
def test_NEG_a_store_that_is_down_is_an_error_never_a_missing_fact(env, client, coll):
    w = env(overlap_world())
    w.db.down(coll)
    p = get(client, view="overlap", symbol="BWOK")
    assert (p["status"], p["rows"], p["overlap"], p["lookup"], p["page"], p["views"]) == ("error", [], None, None, None, [])
    assert p["params"]["view"] == "overlap" and p["risk_legend"]["note"]


# ───────────────────────────────────────────── the company facts (follow-up spec §3.5)
def test_every_row_carries_the_company_facts_from_the_stored_docs(env, client):
    env(fixture_world())
    p = get(client, symbol="PASS")
    facts = {f["key"]: (f["state"], f["as_of"]) for f in p["lookup"]["row"]["risk"]["facts"]}
    assert facts == {"target_cuts": ("none_on_record", day_ago(2)), "share_count": ("on_record", "2026-11-05"),
                     "share_filings": ("on_record", "2026-12-09"), "cash_flow": ("on_record", "2026-11-05"), "debt": ("on_record", day_ago(1)),
                     "legal": ("not_checked", None)}
    by = {r["symbol"]: r for r in p["rows"]}
    assert by["PASS"]["risk"] == p["lookup"]["row"]["risk"] and "debt $62.8M" in by["PASS"]["risk"]["line"]
    assert [f["state"] for f in by["WEAK"]["risk"]["facts"]] == ["none_on_record"] + ["unknown"] * 4 + ["not_checked"]
    assert {f["key"] for f in p["risk_legend"]["facts"]} == set(facts) and "not a verdict" in p["risk_legend"]["note"]
    assert "risk" not in client.get(MAP, params={"symbols": "PASS"}).json()["items"]["PASS"]


# ───────────────────────────────────────────── FUD: its own readers only
def fud_docs(w):
    w.db.add(news_fud.COLLECTION, _id="2026-12-21", run_id="2026-12-21", date="2026-12-21", written_at_epoch=5.0, day={"x": 1}, claims=[
        {"id": "c1", "order": 1, "title": "Export ban", "label": "FUD", "md": "long", "exposed": [
            {"symbol": "PASS", "direction": "hit", "mechanism": "sales"}, {"symbol": "ZERO", "direction": "lifted", "mechanism": "share"}]}])
    return w


def test_fud_never_leaks_to_a_non_reader_before_or_after_the_owner(env, client):
    w = env(fud_docs(fixture_world()), fixture_tape())
    coll = w.db[news_fud.COLLECTION]
    first = client.get(TAB, params={"symbol": "PASS"}, headers={"X-User-Email": OTHER})
    assert coll.read_calls == [] and "fud" not in first.text.lower()
    own = get(client, who=OWNER, symbol="ZERO")
    assert len(coll.read_calls) == 3 and own["fud"]["state"] == "ok" and own["fud"]["newest_date"] == "2026-12-21"      # + the links, §3.5
    by = {r["symbol"]: r["fud"] for r in own["rows"]}
    assert by["PASS"]["state"] == "named" and by["WEAK"]["state"] == "not_named" and "not proof" in by["WEAK"]["text"]
    assert own["lookup"]["row"]["fud"]["claims"][0]["direction"] == "lifted"
    after = client.get(TAB, params={"symbol": "PASS"}, headers={"X-User-Email": OTHER})
    assert len(coll.read_calls) == 3 and after.text == first.text
    assert first.headers["cache-control"] == "no-store" and OWNER not in json.dumps(own)
    assert [r["symbol"] for r in own["rows"]] == [r["symbol"] for r in first.json()["rows"]], "it filters and sorts nothing"


def test_the_reader_gate_is_the_existing_one_and_runs_before_any_read(env, client, monkeypatch):
    w = env(fud_docs(fixture_world()))
    asked = []
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: asked.append((e, len(w.db[news_fud.COLLECTION].read_calls))) or False)
    assert "fud" not in get(client, who=OWNER) and asked == [(OWNER, 0)]
    monkeypatch.setattr(news_fud, "READERS", news_fud.READERS_TAB)
    assert "fud" in get(client, who=OTHER)
    assert client.get(TAB).status_code == 401


def test_a_fud_store_that_is_down_reads_unread_and_the_tab_still_loads(env, client):
    w = env(fud_docs(fixture_world()))
    w.db.down(news_fud.COLLECTION)
    p = get(client, who=OWNER)
    assert p["status"] == "ready" and p["fud"]["state"] == "unread" and {r["fud"]["state"] for r in p["rows"]} == {"unread"}


# ───────────────────────────────────────────── the map
def test_the_map_answers_200_names_in_four_finds_and_refuses_201(env, client):
    w = env(fixture_world(), fixture_tape())
    names = ["PASS"] + [f"X{i:03d}" for i in range(199)]
    r = client.get(MAP, params={"symbols": ",".join(names)})
    assert r.status_code == 200 and list(r.json()["items"]) == names and r.json()["n"] == 200 and r.json()["max_symbols"] == 200
    assert w.db.finds() == 4 and w.tape.calls == 0
    assert w.db[SALES.RESEARCH_COLL].read_calls == [] and w.db[news_fud.COLLECTION].read_calls == []
    over = client.get(MAP, params={"symbols": ",".join(names + ["ONE_MORE"])})
    assert over.status_code == 413 and "items" not in over.json() and w.db.finds() == 4
    for junk in ({}, {"symbols": ""}, {"symbols": " , ,"}):
        assert client.get(MAP, params=junk).status_code == 422


def test_the_map_is_503_when_a_store_is_down_then_200_again(env, client):
    w = env(fixture_world())
    for coll in (R.PULSE_COLL, R.RATING_COLL, R.SPLITS_COLL, R.PRICE_COLL):
        w.db.down(coll)
        r = client.get(MAP, params={"symbols": "PASS"})
        assert r.status_code == 503 and "no analyst data" not in r.text and "mongo" not in r.text.lower()
        w.db.down(coll, up=True)
        assert client.get(MAP, params={"symbols": "PASS"}).status_code == 200


def test_the_map_recovers_after_a_failed_connect(env, client, monkeypatch):
    w = env(fixture_world())
    fac = Factory(db=w.db, raise_on_make=RuntimeError("mongodb://secret"))
    monkeypatch.setattr(R, "_ACC", Accessor(factory=fac))
    assert client.get(MAP, params={"symbols": "PASS"}).status_code == 503
    fac.raise_on_make = None
    assert client.get(MAP, params={"symbols": "PASS"}).json()["items"]["PASS"]["state"] == "ok"


def test_the_chip_uses_the_stored_close_never_the_live_quote_and_names_a_band_only_without_a_split_doubt(env, client):
    env(fixture_world(), fixture_tape())
    m = client.get(MAP, params={"symbols": "pass, JUMP,NORC,PASS"}).json()
    assert list(m["items"]) == ["PASS", "JUMP", "NORC"] and m["price_basis"] == "stored_close"
    assert m["items"]["JUMP"]["state"] == "ok" and m["items"]["PASS"]["discount_pct"] == 70.0
    assert m["items"]["PASS"]["as_of"] == {"price": "2026-12-24", "copy": day_ago(2), "single_firm_action": day_ago(24), "rating": "2026-12-01"}
    assert m["items"]["PASS"]["band"] == "below_60_80" and m["items"]["NORC"]["band"] is None and "?" in m["items"]["NORC"]["compact"]


# ───────────────────────────────────────────── words
def every_answer(env, client):
    env(fud_docs(fixture_world()), fixture_tape())
    yield AT._shell(AT._params(*[None] * 6), NOW)
    for who in (OTHER, OWNER):
        for b in [k for k, _, listed in T.BANDS if listed]:
            for view in STATES + ["all"]:
                yield whole(client, who=who, band=b, sales=view)
    for s in ("PASS", "PEND", "SPLT", "SCAL", "JUMP", "FETF", "NOTG", "NOPX", "NOCP", "OLDC", "CLOS", "GHOST"):
        yield get(client, symbol=s)
    yield client.get(MAP, params={"symbols": "PASS,CUTS,WEAK,ACTF,NORC,SPLT,SCAL,FETF,NOTG,NOPX,NOCP,GHOST"}).json()
    env(fud_docs(overlap_world()))
    for who in (OTHER, OWNER):
        yield whole(client, who=who, view="overlap")
        yield whole(client, who=who, view="overlap", ov_adr="99", ov_cap="junk", ov_target="median", ov_score="x")
    for s in ("BWOK", "SCOR", "HELD", "NOPR", "NCPY", "NCPF", "FCPY", "ECPY", "ETFX", "ETFN", "PLNO", "GHOST"):
        yield get(client, view="overlap", symbol=s)
    w = World()
    for i in range(AT.PAGE_ROWS + 1):
        w.name(f"N{i:03d}")
    env(w)
    yield get(client, page=2)
    env(World().name("AAA"))
    yield get(client)
    yield {"texts": [AT.BAD_QUERY_TEXT, AT.too_many_text(201), R.STORE_DOWN_TEXT, AT.BUILD_FAILED_TEXT, *AT.EMPTY_TEXT.values()]}


def test_NEG_no_served_string_carries_a_banned_word_an_email_or_a_raw_payload(env, client):
    n = 0
    for p in every_answer(env, client):
        for s in strings(p):
            n += 1
            assert not BANNED.search(s) and not CHECKED.search(s), s
        blob = json.dumps(p)
        assert "@" not in blob and "secret" not in blob and "NaN" not in blob
        assert not _attribution_violations(json.dumps(p, indent=1, ensure_ascii=False)), "one value a line: a price can hold any figure"
    assert n > 1000
    for mod in (AT, R, SALES):
        src = Path(mod.__file__).read_text(encoding="utf-8").replace('"Add a bonde score as a', "")     # his words, quoted
        assert not BANNED.search(src) and not CHECKED.search(src), mod.__name__


def test_nan_and_junk_in_the_stores_never_reach_the_answer(env, client):
    w = World().name("AAA").name("NANS", mean=float("nan")).name("NEGT", mean=-4.0).name("ZERT", mean=0.0)
    w.db.add(R.PULSE_COLL, _id="JUNK", fetched_at="yesterday", targets=[1], actions="x", error=None)
    w.db.add(R.PRICE_COLL, _id="AAA", symbol="AAA", bars=[
        {"date": datetime(2026, 12, 23), "close": 3.0}, {"date": datetime(2026, 12, 24), "close": float("nan")}, None, {"close": 5.0}])
    env(w)
    p = get(client)
    assert syms(p) == ["AAA"] and p["rows"][0]["price"]["as_of"] == "2026-12-23" and p["counts"]["no_target"] == 4
    assert client.get(MAP, params={"symbols": "JUNK,NANS"}).status_code == 200


def test_thresholds_are_the_constants_by_name():
    t = AT.thresholds()
    assert (t["jump_ratio"], t["copy_old_days"], t["action_old_days"]) == (prices.SPLICE_MAX_JUMP_RATIO, T.COPY_OLD_DAYS, T.ACTION_OLD_DAYS)
    assert (t["sales_stale_days"], t["quarter_old_days"], t["sales_default_view"]) == (16, SALES.QUARTER_OLD_DAYS, "pass")
    assert R.ACTIONS_WINDOW_DAYS is analyst_pulse.ACTIONS_WINDOW_DAYS and AT.MAP_MAX_SYMBOLS == 200


# ───────────────────────────────────────────── the size of the answer (its budget: the paging test's own file)
def test_a_row_repeats_nothing_the_tab_does_not_read(env, client):
    env(fixture_world(), fixture_tape())
    p = get(client, sales="all", symbol="PASS")
    for r in p["rows"] + [p["lookup"]["row"]]:
        assert set(r["chip"]) == {"text", "title"} and not {"text", "cite"} & set(r["sales"])
    assert sum(BV._bonde_pillar({})["cite"] in s for s in strings(p["lines"])) == 1
    assert set(client.get(MAP, params={"symbols": "PASS"}).json()["items"]["PASS"]) >= {"state", "tone", "text", "compact", "title"}


# ───────────────────────────────────────────── the verifier's findings (2026-12-27), through the route
def aph_acts(*days):
    return [{"date": day_ago(d), "firm": f, "action": "main", "prior_pt": a, "new_pt": b} for d, f, a, b in days]


def test_a_split_is_no_cut_on_the_row_in_the_facts_or_in_the_sort(env, client):
    """V1: a 2-for-1 split 60 days ago. Two changes are the split, the third is a cut."""
    row = [{"execution_date": day_ago(60), "split_from": 1, "split_to": 2}]
    acts = aph_acts((24, "Baird", 105.0, 90.0), (54, "TD Cowen", 175.0, 90.0), (55, "Barclays", 200.0, 100.0))
    w = World().name("SPLT", acts=acts, rows=row).name("REAL", acts=acts, record="ok").name("NOCH", acts=aph_acts((24, "Baird", 90.0, 90.0)))
    env(w)
    ask = dict(section="split_unverified", sales="all")
    by = {r["symbol"]: r for r in whole(client, sales="all", sort="revision")["rows"]}
    a = by["SPLT"]["actions"]
    assert (a["cuts"], a["raises"], a["net"], a["across_split"]) == (1, 0, -1, 2) and [r["dir"] for r in a["rows"]] == ["cut", "across_split", "across_split"]
    assert by["REAL"]["actions"]["net"] == -3 and by["REAL"]["actions"]["across_split"] == 0
    fact = by["SPLT"]["risk"]["facts"][0]
    assert fact["state"] == "on_record" and fact["text"].count("may be the split, not a cut (2-for-1 split on %s)" % day_ago(60)) == 2
    assert next(f["text"] for f in by["SPLT"]["flags"] if f["key"] == "target_cuts").startswith("1 single-firm cut / 0 raises")
    assert syms(get(client, **ask)) == ["SPLT"]
    chip = client.get(MAP, params={"symbols": "SPLT"}).json()["items"]["SPLT"]["title"]
    assert "1 single-firm cut / 0 raises" in chip and "2 changes not counted, may be the split" in chip


def test_the_sort_puts_a_split_only_name_beside_the_names_without_a_change(env, client):
    row = [{"execution_date": day_ago(60), "split_from": 1, "split_to": 2}]
    w = World()
    w.name("AAAA", acts=aph_acts((55, "Barclays", 200.0, 100.0)), rows=row).name("CUTT", acts=aph_acts((55, "X", 20.0, 18.0)), rows=row)
    w.name("RAIS", acts=aph_acts((55, "X", 18.0, 20.0)), rows=row)
    env(w)
    assert syms(get(client, section="split_unverified", sort="revision")) == ["RAIS", "AAAA", "CUTT"]


@pytest.mark.parametrize("rows", [[{"execution_date": day_ago(37), "split_from": None, "split_to": 8}], None, "x"])
def test_NEG_an_unreadable_split_record_never_meets_the_overlap(env, client, rows):
    """V4: it was "no split on record", and the name could be met."""
    w = World().name("GOOD", price=4.0, mean=20.0, rev=TOP_REV, adr_pct=9.0, bars_adr=9.0, cap=5e8)
    w.name("BADR", price=4.0, mean=20.0, rev=TOP_REV, adr_pct=9.0, bars_adr=9.0, cap=5e8)
    w.db[R.SPLITS_COLL].docs["BADR"]["splits"]["rows"] = rows
    env(w)
    assert syms(get(client, view="overlap")) == ["GOOD"] and syms(get(client, view="overlap", section="unknown")) == ["BADR"]
    r = get(client, symbol="BADR", sales="all")["lookup"]["row"]
    assert (r["section"], r["basis"]["reason"]) == ("split_unverified", "no_record") and "no split on record" not in json.dumps(r)


def test_NEG_future_days_and_a_price_beside_its_limit_through_the_route(env, client):
    """V5 and V6."""
    w = World()
    for sym, kw in (("GOOD", {}), ("CAPF", {"cap_days": -64}), ("EDGE", {"price": 14.996, "mean": 90.0})):
        w.name(sym, **dict(dict(price=4.0, mean=20.0, rev=TOP_REV, adr_pct=9.0, bars_adr=9.0, cap=5e8), **kw))
    env(w)
    p = get(client, view="overlap")
    assert sorted(syms(p)) == ["EDGE", "GOOD"] and syms(get(client, view="overlap", section="unknown")) == ["CAPF"]
    edge = next(r for r in p["rows"] if r["symbol"] == "EDGE")
    assert next(x["text"] for x in edge["overlap"]["legs"] if x["key"] == "price").startswith("$14.996, close of")


def test_an_item_301_filing_reaches_the_row(env, client):
    """V2."""
    w = World().name("NOTC").name("NONE")
    for sym, items in (("NOTC", "3.01,9.01"), ("NONE", "3.02")):
        w.db[R.SPLITS_COLL].docs[sym]["sec"] = {"status": "ok", "since": "2026-09-13", "read_at": "2026-12-26T18:53:23Z",
                                                "filings": [{"form": "8-K", "filed": "2026-12-18", "items": items}]}
    env(w)
    by = {r["symbol"]: r["risk"]["facts"][5] for r in get(client)["rows"]}
    assert (by["NOTC"]["state"], by["NOTC"]["as_of"]) == ("on_record", "2026-12-18") and by["NONE"]["state"] == "not_checked"
