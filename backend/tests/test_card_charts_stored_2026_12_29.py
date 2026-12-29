"""⤢ Stored daily read — GET /chart-maps/card-charts?live=0 (2026-12-29, the shared expanded view, WP-C).

`live=0` = closed sessions only, ZERO provider calls, ZERO writes, nothing registered on the live feed. Every provider,
HTTP, socket and write entry point is a trap that both RECORDS and raises: a fault swallowed by an engine's own fence
still shows in `trap.hits`. Without the exact switch the route answers as before (a recorded golden + equality).

Synthetic bars only. No network, no database.
"""
from __future__ import annotations

import hashlib
import json
import socket
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps import api as API
from chart_maps import board as B
from chart_maps import card_charts as CC
from sepa import prices as P
from supply_demand import key_levels as KL
from supply_demand import zone_store
from tests.test_dual_momentum_tab import _doc
from tests.test_gajjala_tab import run_route

ET = ZoneInfo("America/New_York")
TODAY = "2026-12-29"                                        # a Tuesday market day
YDAY = "2026-12-28"
AT_11 = datetime(2026, 12, 29, 11, 0, tzinfo=ET)
AT_1959 = datetime(2026, 12, 29, 19, 59, tzinfo=ET)
AT_2001 = datetime(2026, 12, 29, 20, 1, tzinfo=ET)
SAT = datetime(2026, 12, 26, 12, 0, tzinfo=ET)
WRITE_VERBS = ("update_one", "update_many", "insert_one", "insert_many", "replace_one", "delete_one", "delete_many",
               "bulk_write", "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "create_index",
               "drop", "rename")
# sha256 of the no-parameter answer, recorded from the base commit 51c9ca54 BEFORE card_charts.py / api.py were edited.
# It moves only when the DEFAULT answer is changed on purpose.
GOLDEN_DEFAULT = "fe15d4088442b275890a2b54b28c5cd582f379b5a3610d761a48bf155767e10f"


# ── the traps (shared with the frames file) ──────────────────────────────────────────────────────────────────────
def arm(monkeypatch) -> list:
    """Every way out of the process and every price-cache writer: records, then raises."""
    import urllib.request

    import httpx
    import requests

    import live_hub
    from chart_maps.gajjala import card_frames as CF
    from chart_maps.gajjala_watch import build as BLD
    from chart_maps.gajjala_watch import levels as LV
    from daytrading import data as dt_data
    hits: list = []

    def trap(name):
        def f(*a, **k):
            hits.append(name)
            raise AssertionError(f"a stored read reached {name}")
        return f

    for owner, names in (
        (socket.socket, ("connect", "connect_ex")),
        (socket, ("create_connection", "getaddrinfo")),
        (requests.Session, ("request", "send")),
        (urllib.request, ("urlopen",)),
        (httpx.HTTPTransport, ("handle_request",)),
        (httpx.AsyncHTTPTransport, ("handle_async_request",)),
        (P, ("bulk_snapshot", "load_prices", "_fetch", "_fetch_one", "_fetch_massive", "_fetch_yfinance", "_http",
             "_mongo_put", "_parquet_put", "patch_latest_closes")),
        (dt_data, ("load_intraday", "load_intraday_range", "_fetch_massive_minute")),
        (CF, ("_on_demand_1m",)),
        (BLD, ("frames", "tile_update", "write")),
        (LV, ("default_loader", "_ensure_worker", "_job")),
        (LV._Q, ("put",)),
        (live_hub, ("register_interest",)),
    ):
        for n in names:
            monkeypatch.setattr(owner, n, trap(f"{getattr(owner, '__name__', type(owner).__name__)}.{n}"))
    return hits


class ReadOnlyColl:
    """A collection that answers `find` / `find_one` and traps every write verb."""

    def __init__(self, docs=(), key="symbol", hits=None, down=False):
        self.docs, self.key, self.hits, self.down = {d[key]: d for d in docs}, key, hits, down
        self.reads = 0

    def _read(self):
        self.reads += 1
        if self.down:
            raise RuntimeError("mongo down")

    def find(self, q=None, *a, **k):
        self._read()
        cond = (q or {}).get(self.key)
        want = cond.get("$in") if isinstance(cond, dict) else None if cond is None else [cond]
        return [json.loads(json.dumps(d, default=str)) for s, d in self.docs.items() if want is None or s in want]

    def find_one(self, q=None, *a, **k):
        self._read()
        d = self.docs.get((q or {}).get(self.key))
        return None if d is None else dict(d)

    def distinct(self, field):
        self._read()
        return sorted({d[field] for d in self.docs.values() if d.get(field) is not None})

    def __getattr__(self, name):
        if name in WRITE_VERBS:
            def f(*a, **k):
                self.hits.append(f"mongo.{name}")
                raise AssertionError(f"a stored read wrote: {name}")
            return f
        raise AttributeError(name)


def client() -> TestClient:
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


# ── the seeded cache ─────────────────────────────────────────────────────────────────────────────────────────────
def daily(last=YDAY, n=300, base=100.0, partial=None):
    """n closed weekday bars ending `last` (exact binary fractions), then `partial` = today's unfinished bar."""
    out = []
    for i, d in enumerate(pd.bdate_range(end=pd.Timestamp(last), periods=n)):
        c = base + (i % 16) * 0.25 + i * 0.03125
        out.append({"date": d.to_pydatetime(), "open": c - 0.25, "high": c + 0.75, "low": c - 0.5, "close": c,
                    "volume": 1_000_000.0 + i * 16})
    if partial is not None:
        out.append({"date": pd.Timestamp(TODAY).to_pydatetime(), "open": partial, "high": partial + 40,
                    "low": partial - 1, "close": partial + 39, "volume": 12_345.0})
    return out


ZONE = {"date": YDAY, "symbol": "AAA", **_doc([(105.0, 108.0)], [(120.0, 122.0)], prev_close=112.0)}


@pytest.fixture
def st(monkeypatch):
    hits = arm(monkeypatch)
    coll = ReadOnlyColl([{"symbol": "AAA", "bars": daily(partial=400.0), "cached_at": 1},      # hours past any TTL
                         {"symbol": "BBB", "bars": daily(base=50.0), "cached_at": 1},
                         {"symbol": "NEWB", "bars": daily(n=0, partial=20.0), "cached_at": 1}], hits=hits)
    zones, first = ReadOnlyColl([ZONE], hits=hits), ReadOnlyColl([], "_id", hits=hits)
    clock = {"now": AT_11}

    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"].astimezone(tz) if tz else clock["now"].replace(tzinfo=None)

    monkeypatch.setattr(P, "_get_mongo", lambda: coll)
    monkeypatch.setattr(zone_store, "_coll", lambda coll=None: zones)
    monkeypatch.setattr(KL, "_coll", lambda name: first)
    monkeypatch.setattr(B, "datetime", Fixed)
    monkeypatch.setattr(CC, "datetime", Fixed)
    return SimpleNamespace(hits=hits, coll=coll, clock=clock, monkeypatch=monkeypatch)


def snapshots(st, rows=None):
    """Let the DEFAULT path make its one snapshot call (counted), as today."""
    calls: list = []
    st.monkeypatch.setattr(P, "bulk_snapshot", lambda syms: calls.append(list(syms)) or dict(rows or {}))
    return calls


SNAP = {"AAA": {"open": 109.0, "high": 112.0, "low": 108.0, "close": 111.0, "volume": 5_000.0, "date": TODAY,
                "prev_day_close": 110.0, "last_trade_price": 111.0},
        "BBB": {"open": 59.0, "high": 62.0, "low": 58.0, "close": 61.0, "volume": 6_000.0, "date": TODAY,
                "prev_day_close": 60.0, "last_trade_price": 61.0}}


# ══ live=0: closed sessions only ══════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("now, last", [(AT_11, YDAY), (AT_1959, YDAY), (AT_2001, TODAY)])
def test_todays_cached_bar_appears_only_once_the_house_rule_rolls(st, now, last):
    st.clock["now"] = now
    r = client().get(f"{CC.PATH}?symbols=aaa,BBB&live=0")
    assert r.status_code == 200
    body = r.json()
    assert body["live"] is False and list(body) == ["bars", "tiles", "missing", "failed", "live"]
    assert body["tiles"]["AAA"]["bars"][-1]["t"] == last
    assert body["tiles"]["BBB"]["bars"][-1]["t"] == YDAY                          # no bar invented for today
    assert len(body["tiles"]["AAA"]["bars"]) == B.ZONE_BARS_MAX
    assert st.hits == [] and st.coll.reads == 1                                   # ONE find, nothing else


def test_the_averages_and_levels_never_saw_the_unfinished_bar(st):
    """AAA with today's wild 439 bar on file answers exactly like the same name without it."""
    with_partial = CC.compose(["AAA"], live=False, now=AT_11)
    st.coll.docs["AAA"] = {"symbol": "AAA", "bars": daily(), "cached_at": 1}
    without = CC.compose(["AAA"], live=False, now=AT_11)
    assert with_partial == without
    t = with_partial["tiles"]["AAA"]
    assert set(t) <= set(CC.TILE_KEYS) and t["curves"] and t["ema_overlay"]
    assert max(b["h"] for b in t["bars"]) < 200
    assert [(b["kind"], b["lo"]) for b in t["bands"]] == [("demand", 105.0), ("supply", 120.0)]   # the stored zones stay
    assert any(ln.get("tone") == KL.TONE for ln in t["lines"])
    assert st.hits == []


def test_the_board_gets_an_empty_snapshot_map_never_none(st):
    """`_attach_bars(snaps=None)` would fetch."""
    seen = []
    real = B._attach_bars
    st.monkeypatch.setattr(B, "_attach_bars", lambda *a, **k: seen.append(k["snaps"]) or real(*a, **k))
    CC.compose(["AAA"], live=False, now=AT_11)
    assert seen == [{}] and st.hits == []


def test_a_closed_day_keeps_the_last_session(st):
    st.coll.docs["AAA"] = {"symbol": "AAA", "bars": daily(last="2026-12-24"), "cached_at": 1}
    out = CC.compose(["AAA"], live=False, now=SAT)
    assert out["tiles"]["AAA"]["bars"][-1]["t"] == "2026-12-24"


def test_closed_only_is_the_house_rule_and_leaves_the_input_alone():
    df = pd.DataFrame(daily(partial=400.0)).set_index("date")
    before = df.copy(deep=True)
    got = CC.closed_only({"AAA": df}, AT_11)["AAA"]
    pd.testing.assert_frame_equal(got, KL.closed_frame(df, KL.levels_session(AT_11)))
    pd.testing.assert_frame_equal(df, before)
    assert len(got) == len(df) - 1


# ══ NEGATIVE ══════════════════════════════════════════════════════════════════════════════════════════════════════
def test_NEGATIVE_only_an_unfinished_bar_on_file_is_missing_not_drawn(st):
    r = client().get(f"{CC.PATH}?symbols=NEWB,ZZZZ&live=0")
    assert r.status_code == 200
    assert r.json() == {"bars": B.ZONE_BARS_MAX, "tiles": {}, "missing": ["NEWB", "ZZZZ"], "failed": [], "live": False}
    assert st.hits == []


@pytest.mark.parametrize("q, code, text", [("?live=0", 422, CC.BAD_QUERY_TEXT), ("?symbols=,,&live=0", 422, CC.BAD_QUERY_TEXT)])
def test_NEGATIVE_bad_symbols_still_422(st, q, code, text):
    r = client().get(CC.PATH + q)
    assert r.status_code == code and r.json() == {"detail": text}
    assert st.hits == [] and st.coll.reads == 0


def test_NEGATIVE_over_the_cap_still_413(st):
    r = client().get(f"{CC.PATH}?symbols=" + ",".join(f"S{i}" for i in range(CC.cap() + 1)) + "&live=0")
    assert r.status_code == 413 and st.coll.reads == 0 and st.hits == []


def test_NEGATIVE_store_down_is_503_never_no_history(st):
    st.monkeypatch.setattr(P, "_get_mongo", lambda: None)
    r = client().get(f"{CC.PATH}?symbols=AAA&live=0")
    assert r.status_code == 503 and r.json() == {"detail": CC.STORE_DOWN_TEXT}
    assert st.hits == []


def test_NEGATIVE_the_traps_bite(st):
    """The default path really would reach the provider here, so an empty `hits` above means something."""
    CC.compose(["AAA"])
    assert "sepa.prices.bulk_snapshot" in st.hits
    with pytest.raises(AssertionError):
        st.coll.update_one({}, {})
    assert "mongo.update_one" in st.hits


# ══ without the switch: today's answer, byte for byte ═════════════════════════════════════════════════════════════
def test_the_default_answer_is_the_recorded_one(st):
    calls = snapshots(st, SNAP)
    r = client().get(f"{CC.PATH}?symbols=AAA,BBB,ZZZZ")
    assert r.status_code == 200 and calls == [["AAA", "BBB"]]
    body = r.json()
    assert list(body) == ["bars", "tiles", "missing", "failed"]                   # no `live` key
    assert body["tiles"]["AAA"]["bars"][-1]["t"] == TODAY == body["tiles"]["BBB"]["bars"][-1]["t"]
    assert hashlib.sha256(r.content).hexdigest() == GOLDEN_DEFAULT


@pytest.mark.parametrize("q", ["live=1", "live=junk", "live=", "live=00", "live=false", "live=%200", "live=0.0", "stored=1"])
def test_NEGATIVE_any_other_value_is_the_default_byte_for_byte(st, q):
    calls = snapshots(st, SNAP)
    c = client()
    want = c.get(f"{CC.PATH}?symbols=AAA,BBB,ZZZZ").content
    assert c.get(f"{CC.PATH}?symbols=AAA,BBB,ZZZZ&{q}").content == want
    assert len(calls) == 2


def test_NEGATIVE_a_direct_call_with_the_query_object_is_the_default(st):
    calls = snapshots(st, SNAP)
    r = run_route(API.chart_maps_card_charts("AAA"))                            # `live` = the Query default object
    assert "live" not in json.loads(r.body) and calls == [["AAA"]]
