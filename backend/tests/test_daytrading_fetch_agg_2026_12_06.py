"""⇄ daytrading/data.py — three keyword-only arguments on the minute fetcher (spec tvchart §3.1, 2026-12-06).

`_fetch_massive_minute(..., *, multiplier=1, timespan="minute", adjusted=True)`: the default call builds the URL and the
params byte-for-byte as before; a bad multiplier / timespan is a provider failure with NO GET. No network: every outside
call is a fake on the `_http_get` seam.
"""
from __future__ import annotations

from datetime import date

import pytest

from daytrading import data as D
from tests.test_daytrading_data_et_today import _R, _bars_payload

DAY = date(2026, 12, 4)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    D._CB["fails"] = 0
    D._CB["open_until"] = 0.0
    D.clear_fetch_failed()
    monkeypatch.setattr(D, "stocks_key", lambda: "k")
    yield
    D._CB["fails"] = 0
    D._CB["open_until"] = 0.0
    D.clear_fetch_failed()


def _recorder():
    calls = []

    def get(url, **kw):
        calls.append((url, kw))
        return _R(200, _bars_payload())
    return get, calls


def _url(mult="1", span="minute", sym="AAA"):
    return f"{D.BASE_URL}/v2/aggs/ticker/{sym}/range/{mult}/{span}/{DAY}/{DAY}"


PARAMS = {"adjusted": "true", "sort": "asc", "limit": 50000, "apiKey": "k"}


def test_the_default_call_is_byte_identical(monkeypatch):
    get, calls = _recorder()
    monkeypatch.setattr(D, "_http_get", get)
    out = D._fetch_massive_minute("aaa", DAY, DAY)
    assert out is not None and len(out) == 1
    assert calls == [(_url(), {"params": PARAMS, "timeout": D._FETCH_TIMEOUT_SEC})]
    assert "https://api.massive.com/v2/aggs/ticker/AAA/range/1/minute/2026-12-04/2026-12-04" == calls[0][0]
    assert D.last_fetch_failed() is False


def test_the_defaults_are_the_named_values():
    import inspect
    sig = inspect.signature(D._fetch_massive_minute)
    assert sig.parameters["multiplier"].default == 1 and sig.parameters["multiplier"].kind is inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["timespan"].default == "minute" and sig.parameters["timespan"].kind is inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["adjusted"].default is True and sig.parameters["adjusted"].kind is inspect.Parameter.KEYWORD_ONLY
    assert D._AGG_TIMESPANS == ("minute", "hour", "day")


@pytest.mark.parametrize("kw, url", [
    ({"multiplier": 5}, _url("5")),
    ({"multiplier": 60}, _url("60")),
    ({"timespan": "day"}, _url("1", "day")),
    ({"timespan": "hour"}, _url("1", "hour")),
])
def test_multiplier_and_timespan_reach_the_url(monkeypatch, kw, url):
    get, calls = _recorder()
    monkeypatch.setattr(D, "_http_get", get)
    assert D._fetch_massive_minute("AAA", DAY, DAY, **kw) is not None
    assert calls[0][0] == url and calls[0][1]["params"] == PARAMS


def test_adjusted_false_reads_unadjusted(monkeypatch):
    get, calls = _recorder()
    monkeypatch.setattr(D, "_http_get", get)
    D._fetch_massive_minute("AAA", DAY, DAY, adjusted=False)
    assert calls[0][1]["params"] == dict(PARAMS, adjusted="false")


def test_the_breaker_argument_still_works_with_the_new_keywords(monkeypatch):
    get, calls = _recorder()
    monkeypatch.setattr(D, "_http_get", get)
    cb = D.new_breaker()
    cb["open_until"] = 9e18
    assert D._fetch_massive_minute("AAA", DAY, DAY, cb=cb, multiplier=5) is None
    assert calls == [] and D.last_fetch_failed() is True


@pytest.mark.parametrize("kw", [
    {"multiplier": 0}, {"multiplier": -1}, {"multiplier": "5"}, {"multiplier": True}, {"multiplier": 2.0},
    {"timespan": "week"}, {"timespan": ""}, {"timespan": None}, {"timespan": "MINUTE"},
])
def test_NEGATIVE_a_bad_multiplier_or_timespan_is_a_failure_with_no_GET(monkeypatch, kw):
    get, calls = _recorder()
    monkeypatch.setattr(D, "_http_get", get)
    before = dict(D._CB)
    assert D._fetch_massive_minute("AAA", DAY, DAY, **kw) is None
    assert D.last_fetch_failed() is True
    assert calls == []
    assert D._CB == before                       # a bad argument is not a provider strike


def test_NEGATIVE_three_positional_stubs_still_serve_load_intraday(monkeypatch):
    seen = []

    def stub(symbol, frm, to):                  # the suite's three-positional stub shape
        seen.append((symbol, frm, to))
        import pandas as pd
        idx = pd.DatetimeIndex(["2026-12-04 15:00:00"])
        return pd.DataFrame({"open": [1.0], "high": [1.0], "low": [1.0], "close": [1.0], "volume": [1.0],
                             "session": ["rth"]}, index=idx)
    monkeypatch.setattr(D, "_fetch_massive_minute", stub)
    monkeypatch.setattr(D, "_today_et", lambda: DAY)
    out = D.load_intraday("AAA", DAY)
    assert out is not None and len(out) == 1 and seen == [("AAA", DAY, DAY)]
