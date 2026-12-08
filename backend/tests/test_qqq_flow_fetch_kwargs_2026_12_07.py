"""🚦 QQQ flow read — the opt-in fetcher kwargs (spec qqqflow rev 2 §3.2, 2026-12-07).

Ajay 2026-12-07: "today is it going to be bullish toward to qqq or bearish? bake this automation please".

`tape.fetch_trades` / `quotes.fetch_quotes` gain opt-in `start_hm` / `end_hm` / `edges` (and `max_429` on quotes);
defaults stay byte-identical. `tape.last_fetch_failed()` tells a failed pull from a clean empty one. Hermetic:
`fetch_windowed` is replaced by a recorder in both modules; no request leaves the process. NEGATIVES marked.
"""
from __future__ import annotations

import inspect
import threading
from datetime import date

import pandas as pd
import pytest

from orderflow import massive_pages as MP
from orderflow import quotes as Q
from orderflow import tape as TP

DAY = date(2026, 12, 7)


def _result(*, frames=(), failed=0, fault=None, truncated=False, windows=()):
    return MP.PullResult(frames=list(frames), n_rows=sum(len(f) for f in frames), truncated=truncated,
                         covered=[], fault=fault, failed=failed, windows=list(windows))


@pytest.fixture
def rec(monkeypatch):
    import massive_keys
    calls = []
    state = {"result": _result()}

    def fake(url, key, **kw):
        calls.append({"url": url, **kw})
        r = state["result"]
        return r(kw) if callable(r) else r

    monkeypatch.setattr(massive_keys, "stocks_key", lambda: "k")
    monkeypatch.setattr(TP, "fetch_windowed", fake)
    monkeypatch.setattr(Q, "fetch_windowed", fake)
    return calls, state


def _trade_frame(n=3):
    ts = MP._ns(DAY, (10, 1), MP._et_zone())
    return TP.label_kinds(pd.DataFrame({"sip_timestamp": [ts + i for i in range(n)],
                                        "participant_timestamp": [ts + i for i in range(n)],
                                        "price": [10.0] * n, "size": [100] * n}))


# ── defaults byte-identical ──────────────────────────────────────────────────
def test_fetch_trades_default_asks_for_the_13_windows_over_04_to_20_uncapped(rec):
    calls, _ = rec
    TP.fetch_trades("NVDA", DAY)
    assert len(calls) == 1
    assert calls[0]["windows"] == MP.windows_for(DAY, (4, 0), (20, 0))
    assert len(calls[0]["windows"]) == 13 and calls[0]["max_429"] is None
    assert calls[0]["pages_per_window"] == TP.TRADE_PAGES_PER_WINDOW


def test_fetch_quotes_default_asks_for_the_session_windows_with_max_429_none(rec):
    calls, _ = rec
    Q.fetch_quotes("NVDA", DAY)
    assert calls[0]["windows"] == MP.windows_for(DAY, Q.SESSION_START, Q.SESSION_END)
    assert len(calls[0]["windows"]) == Q.N_SESSION_WINDOWS and calls[0]["max_429"] is None


def test_default_edges_are_read_at_call_time(rec, monkeypatch):
    calls, _ = rec
    monkeypatch.setattr(MP, "WINDOW_EDGES_ET", ("04:00", "20:00"))
    TP.fetch_trades("NVDA", DAY)
    assert calls[0]["windows"] == [(MP._ns(DAY, (4, 0), MP._et_zone()), MP._ns(DAY, (20, 0), MP._et_zone()))]


def test_signatures_keep_the_old_defaults():
    pt = inspect.signature(TP.fetch_trades).parameters
    assert pt["max_429"].default is None and pt["start_hm"].default is None
    assert pt["end_hm"].default is None and pt["edges"].default is None
    pq = inspect.signature(Q.fetch_quotes).parameters
    assert pq["max_pages"].default == Q.MAX_QUOTE_PAGES and pq["max_429"].default is None
    assert pq["start_hm"].default is None and pq["end_hm"].default is None and pq["edges"].default is None
    assert "label_kinds(df)" in inspect.getsource(TP.fetch_trades)


# ── opt-in hop windows ───────────────────────────────────────────────────────
def test_a_hop_asks_for_exactly_its_buckets(rec):
    calls, _ = rec
    TP.fetch_trades("NVDA", DAY, max_429=3, start_hm=(10, 0), end_hm=(10, 15), edges=("10:05", "10:10"))
    et = MP._et_zone()
    assert calls[0]["windows"] == [(MP._ns(DAY, (10, 0), et), MP._ns(DAY, (10, 5), et)),
                                   (MP._ns(DAY, (10, 5), et), MP._ns(DAY, (10, 10), et)),
                                   (MP._ns(DAY, (10, 10), et), MP._ns(DAY, (10, 15), et))]
    assert calls[0]["max_429"] == 3


def test_a_quote_hop_passes_its_window_and_max_429(rec):
    calls, _ = rec
    Q.fetch_quotes("NVDA", DAY, start_hm=(9, 59), end_hm=(10, 5), edges=("10:00",), max_429=3)
    et = MP._et_zone()
    assert calls[0]["windows"] == [(MP._ns(DAY, (9, 59), et), MP._ns(DAY, (10, 0), et)),
                                   (MP._ns(DAY, (10, 0), et), MP._ns(DAY, (10, 5), et))]
    assert calls[0]["max_429"] == 3


def test_NEGATIVE_edges_outside_the_hop_add_no_window(rec):
    calls, _ = rec
    TP.fetch_trades("NVDA", DAY, start_hm=(10, 0), end_hm=(10, 5), edges=("09:30", "10:05", "12:00"))
    assert len(calls[0]["windows"]) == 1


# ── last_fetch_failed ────────────────────────────────────────────────────────
def test_last_fetch_failed_true_after_a_failed_window(rec):
    _, state = rec
    state["result"] = _result(failed=1)
    assert TP.fetch_trades("NVDA", DAY) is None
    assert TP.last_fetch_failed() is True


def test_last_fetch_failed_true_after_a_rate_limit_abandon(rec):
    _, state = rec
    state["result"] = _result(fault="rate_limited", failed=1)
    assert TP.fetch_trades("NVDA", DAY, max_429=3) is None
    assert TP.last_fetch_failed() is True and TP.last_fetch_fault() == "rate_limited"


def test_last_fetch_failed_true_with_no_key(monkeypatch):
    import massive_keys
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: "")
    monkeypatch.setattr(TP, "fetch_windowed", lambda *a, **k: pytest.fail("no key → no request"))
    assert TP.fetch_trades("NVDA", DAY) is None
    assert TP.last_fetch_failed() is True


def test_NEGATIVE_last_fetch_failed_false_after_a_clean_pull_with_zero_prints(rec):
    _, state = rec
    state["result"] = _result(failed=1)
    TP.fetch_trades("NVDA", DAY)
    assert TP.last_fetch_failed() is True
    state["result"] = _result()                       # clean, no frames
    assert TP.fetch_trades("NVDA", DAY) is None
    assert TP.last_fetch_failed() is False, "reset at the top of every call; an empty tape is not a failure"
    assert TP.last_fetch_fault() is None


def test_NEGATIVE_last_fetch_failed_false_after_a_clean_pull_with_prints(rec):
    _, state = rec
    state["result"] = _result(frames=[_trade_frame()])
    df = TP.fetch_trades("NVDA", DAY)
    assert df is not None and len(df) == 3 and TP.last_fetch_failed() is False


def test_last_fetch_failed_is_thread_local(rec):
    _, state = rec
    state["result"] = _result(failed=1)
    TP.fetch_trades("NVDA", DAY)
    seen = []
    th = threading.Thread(target=lambda: seen.append(TP.last_fetch_failed()))
    th.start()
    th.join()
    assert seen == [False] and TP.last_fetch_failed() is True
