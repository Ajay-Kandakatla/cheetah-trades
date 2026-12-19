"""D1 — the shared price cache never stores less than `prices.DEFAULT_PERIOD` (2026-12-19).

Root cause (spec pricefix §1.2): 🥇 Luk's `load_prices(sym, "1y", force=True)` stored 252 bars over the 2-year doc the
scan reads. 252 bars cannot give a 12-month return (needs 253), so 105 scan rows had no 12m, no RS rank and no Dual
Momentum rank on 2026-12-18 (MU / SNDK / STX among them). Now a written fetch covers at least `DEFAULT_PERIOD` and the
caller still gets the rows it always got (`_window`). Network and Mongo are doubled; nothing here reaches either.
"""
from __future__ import annotations

import inspect
from datetime import date

import pandas as pd
import pytest

from sepa import dual_momentum as DM
from sepa import prices as P
from sepa import rs_rank as RS


def _utc_today() -> pd.Timestamp:
    return pd.Timestamp.utcnow().tz_convert("UTC").tz_localize(None).normalize()


def _frame(n: int, *, hour: int = 5, end=None) -> pd.DataFrame:
    """`n` business-day bars ending the business day before UTC today (or `end`), stamped `hour`:00 naive UTC."""
    end = (_utc_today() - pd.offsets.BDay(1)) if end is None else pd.Timestamp(end)
    idx = pd.bdate_range(end=end, periods=n) + pd.Timedelta(hours=hour)
    closes = [100.0 + 0.37 * i for i in range(n)]
    return pd.DataFrame({"open": closes, "high": [c + 1 for c in closes], "low": [c - 1 for c in closes],
                         "close": closes, "volume": [1_000_000.0 + 13 * i for i in range(n)]}, index=idx)


TWO_Y = _frame(501)
ONE_Y = TWO_Y.iloc[-251:]          # what Massive returned for MU "1y" (holidays make it 251, not 261 weekdays)


class _Puts:
    def __init__(self):
        self.mongo, self.parquet = [], []


@pytest.fixture
def puts(monkeypatch):
    rec = _Puts()
    monkeypatch.setattr(P, "_mongo_put", lambda sym, df: rec.mongo.append((sym, df)))
    monkeypatch.setattr(P, "_parquet_put", lambda sym, df: rec.parquet.append((sym, df)))
    monkeypatch.setattr(P, "_mongo_get", lambda sym: None)
    monkeypatch.setattr(P, "_parquet_get", lambda sym: None)
    return rec


@pytest.fixture
def fetch_spy(monkeypatch):
    calls = []

    def _spy(symbol, period):
        calls.append((symbol, period))
        return {"2y": TWO_Y, "1y": ONE_Y}.get(period, TWO_Y).copy()

    monkeypatch.setattr(P, "_fetch", _spy)
    return calls


# --- _store_period ---------------------------------------------------------------------------------------------------

def test_store_period_widens_only_the_short_known_key():
    assert P._store_period("1y") == "2y"
    for p in ("2y", "3y", "5y", "max"):
        assert P._store_period(p) == p


@pytest.mark.parametrize("p", ["6mo", "3mo", "1mo", "10y"])
def test_NEG_store_period_leaves_unknown_periods_alone(p):
    assert P._store_period(p) == p


def test_default_period_is_the_load_prices_default():
    assert inspect.signature(P.load_prices).parameters["period"].default == P.DEFAULT_PERIOD == "2y"


# --- load_prices ------------------------------------------------------------------------------------------------------

def _assert_mu_replay(fetch_spy, puts, got):
    assert fetch_spy == [("MU", "2y")], "a 1y request is FETCHED at the store floor"
    stored = puts.mongo[0][1]
    assert len(stored) == 501 and len(puts.parquet[0][1]) == 501, "both caches receive the 2-year frame"
    start = _utc_today() - pd.Timedelta(days=365)
    assert (P._day_index(got) >= start).all(), "the caller still gets its 1-year slice"
    assert len(got) == int((P._day_index(stored) >= start).sum()) and len(got) < len(stored)
    assert DM._return_pct(stored, 252) is not None
    assert RS.rs_score(stored) is not None


def test_HEADLINE_mu_replay_forced_1y_stores_2y_returns_1y(fetch_spy, puts):
    got = P.load_prices("MU", "1y", force=True)
    _assert_mu_replay(fetch_spy, puts, got)


def test_same_on_a_plain_miss(fetch_spy, puts):
    got = P.load_prices("MU", "1y")
    _assert_mu_replay(fetch_spy, puts, got)


def test_NEG_old_behaviour_bites_when_the_floor_is_removed(fetch_spy, puts, monkeypatch):
    monkeypatch.setattr(P, "_store_period", lambda p: p)
    P.load_prices("MU", "1y", force=True)
    stored = puts.mongo[0][1]
    assert fetch_spy == [("MU", "1y")]
    assert len(stored) < 253
    assert DM._return_pct(stored, 252) is None, "the 1-year doc is exactly the no-12m defect"


class _Coll:
    def __init__(self, docs):
        self.docs = {d["symbol"]: d for d in docs}
        self.writes = []

    def find_one(self, q, *a, **k):
        return self.docs.get(q.get("symbol"))

    def update_one(self, *a, **k):
        self.writes.append(a)


def test_NEG_cache_hit_unchanged(monkeypatch):
    import time
    bars = [{"date": ts.to_pydatetime(), "open": float(r.open), "high": float(r.high), "low": float(r.low),
             "close": float(r.close), "volume": float(r.volume)} for ts, r in TWO_Y.iterrows()]
    coll = _Coll([{"symbol": "AAA", "cached_at": int(time.time()), "bars": bars}])
    monkeypatch.setattr(P, "_get_mongo", lambda: coll)
    monkeypatch.setattr(P, "_fetch", lambda *a: (_ for _ in ()).throw(AssertionError("a hit must not fetch")))
    monkeypatch.setattr(P, "_parquet_put", lambda *a: (_ for _ in ()).throw(AssertionError("no write")))
    got = P.load_prices("AAA", "1y")
    assert len(got) == 501, "a hit returns the whole stored frame, as before"
    assert coll.writes == []


@pytest.mark.parametrize("period", ["2y", "max"])
def test_NEG_long_requests_untouched(fetch_spy, puts, period):
    got = P.load_prices("MU", period, force=True)
    assert fetch_spy == [("MU", period)]
    assert len(got) == len(puts.mongo[0][1]) == 501


def test_NEG_young_listing_returned_whole(monkeypatch, puts):
    young = _frame(100)
    monkeypatch.setattr(P, "_fetch", lambda s, p: young.copy())
    got = P.load_prices("NEWCO", "1y", force=True)
    assert len(got) == 100
    assert P._window(young, "1y") is young, "nothing outside the window -> the SAME object"


@pytest.mark.parametrize("empty", [None, pd.DataFrame(columns=["open", "high", "low", "close", "volume"])])
def test_NEG_failed_fetch_writes_nothing(monkeypatch, puts, empty):
    monkeypatch.setattr(P, "_fetch", lambda s, p: empty)
    assert P.load_prices("MU", "1y", force=True) is None
    assert puts.mongo == [] and puts.parquet == []


# --- _window ----------------------------------------------------------------------------------------------------------

NOW = pd.Timestamp("2026-12-19 15:00", tz="UTC")


def _days(df):
    return [d.date().isoformat() for d in P._day_index(df)]


def test_window_boundary_is_inclusive():
    idx = pd.DatetimeIndex(["2025-12-17 05:00", "2025-12-18 05:00", "2025-12-19 05:00", "2025-12-22 05:00"])
    df = pd.DataFrame({"close": [1.0, 2.0, 3.0, 4.0], "volume": [1.0] * 4}, index=idx)
    out = P._window(df, "1y", now=NOW)
    assert _days(out) == ["2025-12-19", "2025-12-22"], "UTC today − 365 d kept, the day before dropped"


def test_window_tz_aware_et_index():
    idx = pd.DatetimeIndex(["2025-12-18", "2025-12-19", "2025-12-22"]).tz_localize("America/New_York")
    df = pd.DataFrame({"close": [1.0, 2.0, 3.0], "volume": [1.0] * 3}, index=idx)
    out = P._window(df, "1y", now=NOW)
    assert _days(out) == ["2025-12-19", "2025-12-22"]


def test_window_cuts_mixed_02_04_05_stamps_by_utc_day():
    days = pd.bdate_range("2025-11-03", "2025-12-31")
    hours = [5] * (len(days) - 20) + [4] * 10 + [2] * 10     # last 10 bars at 02:00 UTC (Massive from 12-07)
    idx = pd.DatetimeIndex([d + pd.Timedelta(hours=h) for d, h in zip(days, hours)])
    df = pd.DataFrame({"close": range(1, len(idx) + 1), "volume": [1.0] * len(idx)}, index=idx, dtype=float)
    assert idx[-10].hour == 2 and idx[-10].date() <= date(2025, 12, 18)
    out = P._window(df, "1y", now=NOW)
    assert _days(out)[0] == "2025-12-19"
    assert all(d >= "2025-12-19" for d in _days(out))
    assert "2025-12-18" in _days(df), "the dropped 02:00 bar existed"


def test_NEG_window_long_or_unknown_period_same_object():
    df = _frame(30)
    for p in ("2y", "max", "6mo", "nonsense"):
        assert P._window(df, p, now=NOW) is df
    assert P._window(None, "1y") is None


# --- Luk's inputs do not move -----------------------------------------------------------------------------------------

def test_luk_fetch_frame_still_a_1y_slice(monkeypatch, puts):
    from chart_maps.luk import daily as LD
    seen = []

    def _fetch(symbol, period):
        seen.append(period)
        return TWO_Y.copy()

    monkeypatch.setattr(P, "_fetch", _fetch)
    session = P._day_index(TWO_Y)[-1].date()
    got = LD.fetch_frame("AAA", session)
    assert seen == ["2y"]
    days = P._day_index(got)
    assert days.min() >= _utc_today() - pd.Timedelta(days=365), "no bar older than UTC today − 365 d"
    assert days.max() < pd.Timestamp(session), "none on/after the session"
    assert len(puts.mongo[0][1]) == 501, "the shared doc keeps 2 years"


# --- source guards ----------------------------------------------------------------------------------------------------

def test_source_guard_fetch_at_the_floor_and_store_before_slice():
    src = inspect.getsource(P.load_prices)
    assert "_fetch(symbol, _store_period(period))" in src
    assert src.rindex("_mongo_put(symbol, df)") < src.rindex("return _window(")
    assert src.rindex("_parquet_put(symbol, df)") < src.rindex("return _window(")
