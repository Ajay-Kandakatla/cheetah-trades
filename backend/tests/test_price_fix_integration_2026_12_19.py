"""Price-fix integration pins (2026-12-19, spec pricefix §4 main-session): WP-A `prices` and WP-B
`repair_price_history` meet on the real engines.

- `repair_price_history.audit` with no `final_for` reads Massive's final bars through the REAL
  `prices.grouped_daily` (one stubbed HTTP body) and counts the AVPT 12-14 volume mismatch
  (1,341,730 stored as of 16:30 vs 2,605,319.25 final).
- The repair module's constants equal the prices constants they mirror.
- `repair()` with the REAL `load_prices` over a stubbed `_fetch` stores the 2-year frame.

No real HTTP (`prices._http` / `prices.stocks_key` stubbed), no real Mongo (`_get_mongo`, `_mongo_put`,
`_parquet_put` stubbed; the audit reads a fake collection).
"""
from __future__ import annotations

import copy
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from sepa import prices as P
from sepa import repair_price_history as R

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 19, 6, 0, tzinfo=ET)          # Saturday — session closed
DAY = "2026-12-14"


# --- fakes ---------------------------------------------------------------------------------------

class _Coll:
    """Read-only price_cache stand-in: `find` with `$in`; any write fails the test."""

    def __init__(self, docs):
        self.docs = {d["symbol"]: d for d in docs}
        self.finds = 0

    def find(self, flt, proj=None):
        self.finds += 1
        want = set(flt["symbol"]["$in"])
        return [copy.deepcopy(d) for s, d in self.docs.items() if s in want]

    def __getattr__(self, name):
        if name.startswith(("update", "insert", "delete", "replace", "find_one_and", "bulk")):
            raise AssertionError(f"audit wrote: {name}")
        raise AttributeError(name)


class _Resp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


class _Http:
    def __init__(self, resp):
        self.resp = resp
        self.calls = []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        return self.resp


def _bars(values):
    """Weekday bars 2024-12-20 .. 2026-12-18 stamped 05:00; `values` = {iso: overrides (incl. 'hour')}."""
    out = []
    for i, d in enumerate(pd.bdate_range(start="2024-12-20", end="2026-12-18")):
        iso = d.strftime("%Y-%m-%d")
        b = {"open": 10.0 + i * 0.01, "high": 11.0 + i * 0.01, "low": 9.0 + i * 0.01,
             "close": 10.5 + i * 0.01, "volume": 1_000_000.0 + i}
        ov = dict(values.get(iso, {}))
        h = ov.pop("hour", 5)
        b.update(ov)
        b["date"] = datetime(d.year, d.month, d.day, h, 0, 0)
        out.append(b)
    return out


AVPT_STORED = {"hour": 0, "open": 17.52, "high": 18.13, "low": 17.43, "close": 17.55, "volume": 1341730.0}
EQ_STORED = {"hour": 0, "open": 20.0, "high": 21.0, "low": 19.0, "close": 20.5, "volume": 4667371.0}
BODY = {"results": [
    {"T": "AVPT", "o": 17.52, "h": 18.13, "l": 17.43, "c": 17.55, "v": 2605319.252575},
    {"T": "EQ", "o": 20.0, "h": 21.0, "l": 19.0, "c": 20.5, "v": 4667371.103413},
]}


def _docs():
    return [{"symbol": "AVPT", "bars": _bars({DAY: AVPT_STORED})},
            {"symbol": "EQ", "bars": _bars({DAY: EQ_STORED})}]


@pytest.fixture(autouse=True)
def _no_io(monkeypatch):
    def _refuse(*a, **k):
        raise AssertionError("no real HTTP / Mongo / disk in this file")
    monkeypatch.setattr(P, "_http", _refuse)
    monkeypatch.setattr(P, "stocks_key", lambda: "")
    monkeypatch.setattr(P, "_get_mongo", lambda: None)
    monkeypatch.setattr(P, "_mongo_put", _refuse)
    monkeypatch.setattr(P, "_parquet_put", _refuse)


def _serve(monkeypatch, status, body):
    http = _Http(_Resp(status, body))
    monkeypatch.setattr(P, "_http", lambda: http)
    monkeypatch.setattr(P, "stocks_key", lambda: "TESTKEY")
    return http


# --- 1. audit's default reader is the real grouped_daily -----------------------------------------

def test_audit_default_reader_real_grouped_daily_counts_avpt(monkeypatch):
    http = _serve(monkeypatch, 200, BODY)
    coll = _Coll(_docs())
    a = R.audit(coll, ["AVPT", "EQ"], [DAY], now=NOW)
    assert len(http.calls) == 1 and coll.finds == 1
    url, kw = http.calls[0]
    assert url == P._GROUPED_URL_FMT.format(day=DAY)
    assert kw["params"]["apiKey"] == "TESTKEY" and kw["params"]["adjusted"] == "true"
    d = a["by_day"][DAY]
    assert d == {"ok": True, "compared": 2, "snapshot_bars": 2, "vol_lower": 1, "vol_lower_gt1pct": 1,
                 "vol_equal": 1, "vol_higher": 0, "ohlc_diff": 0}
    assert a["mismatch_syms"] == ["AVPT"]
    assert a["targets"] == ["AVPT"], "NEG EQ (within 1 share of final) is not a target"


def test_NEG_audit_default_reader_non_200_is_not_ok_and_no_mismatch(monkeypatch):
    http = _serve(monkeypatch, 500, None)
    a = R.audit(_Coll(_docs()), ["AVPT", "EQ"], [DAY], now=NOW)
    assert len(http.calls) == 1
    assert a["by_day"][DAY]["ok"] is False and a["by_day"][DAY]["compared"] == 0
    assert a["mismatch_syms"] == [] and a["targets"] == []


def test_NEG_audit_default_reader_no_key_makes_no_http(monkeypatch):
    http = _Http(_Resp(200, BODY))
    monkeypatch.setattr(P, "_http", lambda: http)          # key stays "" (autouse)
    a = R.audit(_Coll(_docs()), ["AVPT", "EQ"], [DAY], now=NOW)
    assert http.calls == []
    assert a["by_day"][DAY]["ok"] is False and a["mismatch_syms"] == []


# --- 2. constants mirror prices -------------------------------------------------------------------

def test_repair_constants_equal_prices_constants():
    assert R.REPAIR_PERIOD == P.DEFAULT_PERIOD
    assert R.VOL_EQ_SHARES == P._SETTLE_VOL_EPS
    assert R.PX_EQ == P._SETTLE_PX_EPS
    assert P._store_period(R.REPAIR_PERIOD) == R.REPAIR_PERIOD
    assert R.REPAIR_PERIOD in P.PERIOD_DAYS


# --- 3. repair() through the real load_prices stores two years ------------------------------------

def _frame(n):
    end = pd.Timestamp.utcnow().tz_convert("UTC").tz_localize(None).normalize() - pd.offsets.BDay(1)
    idx = pd.bdate_range(end=end, periods=n) + pd.Timedelta(hours=5)
    closes = [100.0 + 0.37 * i for i in range(n)]
    return pd.DataFrame({"open": closes, "high": [c + 1 for c in closes], "low": [c - 1 for c in closes],
                         "close": closes, "volume": [1_000_000.0 + 13 * i for i in range(n)]}, index=idx)


TWO_Y = _frame(501)
ONE_Y = TWO_Y.iloc[-251:]


def _wire_store(monkeypatch, frames):
    fetched, mongo, parquet = [], [], []

    def _fetch(sym, period):
        fetched.append((sym, period))
        f = frames.get(period)
        return None if f is None else f.copy()

    monkeypatch.setattr(P, "_fetch", _fetch)
    monkeypatch.setattr(P, "_mongo_put", lambda s, df: mongo.append((s, df)))
    monkeypatch.setattr(P, "_parquet_put", lambda s, df: parquet.append((s, df)))
    return fetched, mongo, parquet


def test_repair_with_real_load_prices_stores_the_two_year_frame(monkeypatch):
    fetched, mongo, parquet = _wire_store(monkeypatch, {"2y": TWO_Y, "1y": ONE_Y})
    sleeps = []
    rep = R.repair(["MU"], sleeper=sleeps.append)
    assert rep["refetched"] == 1 and rep["failed"] == 0 and rep["aborted"] is False
    assert fetched == [("MU", "2y")]
    assert len(mongo) == 1 and mongo[0][0] == "MU" and len(mongo[0][1]) == len(TWO_Y) == 501
    assert len(parquet) == 1 and len(parquet[0][1]) == 501
    assert len(mongo[0][1]) >= R.SHORT_BARS
    assert sleeps == []


def test_NEG_repair_failed_fetch_stores_nothing(monkeypatch):
    fetched, mongo, parquet = _wire_store(monkeypatch, {})
    rep = R.repair(["DEAD"], sleeper=lambda s: None)
    assert fetched == [("DEAD", "2y")]
    assert rep["refetched"] == 0 and rep["failed"] == 1 and rep["failed_syms"] == ["DEAD"]
    assert mongo == [] and parquet == []
