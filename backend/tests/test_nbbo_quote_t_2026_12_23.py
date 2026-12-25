"""scalping.nbbo.fetch_quote (spec_CDE rev 4 §E2): the snapshot's lastQuote WITH its own time, for the Pounce tick.

No network, no env: requests.get and nbbo._key are patched per test. fetch_nbbo (and every other existing function)
stays byte-identical: its source is pinned by sha256 of the function text as it stood before this change.
Negatives sit beside each positive.

LANDED 2026-12-24 (eq slices, spec common_watch §9): the two tests that run the quote through the Pounce
revalidation (test_quote_without_t_refused, test_NEGATIVE_a_timed_quote_passes_the_timestamp_check) stay in the
source tree with trading/pounce/{tick,revalidate}.py, which do not land."""
from __future__ import annotations

import ast
import hashlib
import inspect
import sys
import types
from datetime import datetime, timezone

import pytest

from scalping import nbbo

UTC = timezone.utc
T = datetime(2026, 12, 22, 15, 1, 29, 123456, tzinfo=UTC)
T_NS = int(T.timestamp()) * 10 ** 9 + 123456789
PINNED = {                                                  # sha256 of each function's source before E2
    "_key": "5324bd0a978e25b21558b538dffbf4963b3c4187f9dea9c0e8ed1eb6b919608e",
    "fetch_nbbo": "d4e2845155b9dab82f09000a91161f9ef6943113d7eaf43d6de09c05a57ff923",
    "fetch_nbbo_bulk": "e88e63a673ea48d39c21386346926dddc58aeaee38aca10db02e113fd1c15843",
    "spread_gate": "e5df86c47563297c171539e0cd7fec2ad6cdfa6197d92b1b2406e0b1e00689a9",
}


class _Resp:
    def __init__(self, body, status=200):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


@pytest.fixture
def wire(monkeypatch):
    """requests.get answered from `wire.body`; the key is a fake (never read from the environment)."""
    calls = []
    state = types.SimpleNamespace(body=None, status=200, calls=calls, raise_=None)

    def get(url, params=None, timeout=None):
        calls.append((url, dict(params or {}), timeout))
        if state.raise_ is not None:
            raise state.raise_
        return _Resp(state.body, state.status)
    fake = types.ModuleType("requests")
    fake.get = get
    monkeypatch.setitem(sys.modules, "requests", fake)
    monkeypatch.setattr(nbbo, "_key", lambda: "test-not-a-key")
    return state


def _snap(**q):
    return {"ticker": {"ticker": "ABC", "lastQuote": q}}


# ═════════════════════════════════════════════ fetch_quote
def test_fetch_quote_reads_t_as_aware_utc(wire):
    wire.body = _snap(p=10.20, P=10.22, s=3, S=5, t=T_NS)
    q = nbbo.fetch_quote("abc")
    assert q["bid"] == 10.20 and q["ask"] == 10.22 and q["bid_size"] == 3 and q["ask_size"] == 5
    assert q["quote_t"] == T and q["quote_t"].tzinfo is not None
    assert q["spread"] == pytest.approx(0.02) and q["spread_pct"] == pytest.approx(0.02 / 10.21 * 100)
    assert set(q) == {"bid", "ask", "bid_size", "ask_size", "spread", "spread_pct", "quote_t"}
    assert wire.calls[0][0].endswith("/tickers/ABC")


def test_fetch_quote_without_t_is_quote_t_none(wire):
    wire.body = _snap(p=10.20, P=10.22, s=3, S=5)
    q = nbbo.fetch_quote("ABC")
    assert q is not None and q["quote_t"] is None


@pytest.mark.parametrize("t", [1766415689, 1766415689123, "1766415689123456789", 1.7e18, True, None, 10 ** 19])
def test_NEGATIVE_a_t_that_is_not_ns_epoch_is_unknown(wire, t):
    wire.body = _snap(p=10.20, P=10.22, s=3, S=5, t=t)
    assert nbbo.fetch_quote("ABC")["quote_t"] is None






def test_missing_fields_stay_none_never_repaired(wire):
    wire.body = _snap(p=10.20, t=T_NS)
    q = nbbo.fetch_quote("ABC")
    assert q["ask"] is None and q["spread"] is None and q["spread_pct"] is None and q["ask_size"] is None
    assert q["bid"] == 10.20 and q["quote_t"] == T


@pytest.mark.parametrize("body,status", [(None, 200), ({"ticker": {}}, 200), (_snap(p=1, P=2, t=T_NS), 403),
                                         ({"ticker": {"lastQuote": "x"}}, 200)])
def test_NEGATIVE_no_quote_is_none(wire, body, status):
    wire.body, wire.status = body, status
    assert nbbo.fetch_quote("ABC") is None


def test_NEGATIVE_a_failed_call_is_none(wire):
    wire.raise_ = RuntimeError("down")
    assert nbbo.fetch_quote("ABC") is None


def test_NEGATIVE_no_key_no_call(wire, monkeypatch):
    monkeypatch.setattr(nbbo, "_key", lambda: "")
    assert nbbo.fetch_quote("ABC") is None and wire.calls == []


# ═════════════════════════════════════════════ fetch_nbbo byte-identical
def test_existing_functions_byte_identical():
    src = inspect.getsource(nbbo)
    got = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.FunctionDef) and n.name in PINNED:
            got[n.name] = hashlib.sha256(ast.get_source_segment(src, n).encode()).hexdigest()
    assert got == PINNED


def test_NEGATIVE_the_pin_catches_a_one_character_change():
    src = inspect.getsource(nbbo.fetch_nbbo).replace("round(bid, 4)", "round(bid, 3)")
    assert hashlib.sha256(src.rstrip("\n").encode()).hexdigest() != PINNED["fetch_nbbo"]


def test_fetch_nbbo_answer_unchanged(wire):
    wire.body = _snap(p=10.20, P=10.22, s=3, S=5, t=T_NS)
    assert nbbo.fetch_nbbo("ABC") == {"bid": 10.2, "ask": 10.22, "mid": 10.21, "spread": 0.02,
                                      "spread_pct": round(0.02 / 10.21 * 100.0, 4)}
