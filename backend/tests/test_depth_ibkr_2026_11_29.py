"""📖 IBKR depth provider — `orderflow/depth_ibkr.py` and the library probe (build spec 3.5, package be-ibkr, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please".

🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book). Ajay chose it anyway.
DISPLAY ONLY · UNMEASURED · READ-ONLY.

The real library is NEVER imported or installed here (the host venv is Python 3.9; ib_async needs 3.10+). A
hand-written `FakeIB` stands in. It models a PACKET the way the real library does (X11, executed in P5): `packet()`
clears `domTicks`, queues each tick into the ticker and into the library's own dict book (overwrite reading), and for
a 317 item appends one synthetic delete-at-0 per level that book holds, clears it, THEN emits `errorEvent`; it emits
`pendingTickersEvent` once at the end. The ticker stub RAISES when `domBids` / `domAsks` are read (X5).

No test sleeps on the wall clock and none opens a socket: the clock and the sleep are injected; async code runs under
`asyncio.run(...)` inside sync tests (F20).

NEGATIVES: `domBids` / `domAsks` never read; an unknown contract asks for no depth; the 317 cut disabled leaves
anomalies / a ghost row (the tests catch the defect they guard); a connection that dropped early keeps climbing the
backoff; `stop()` / `CancelledError` still end `run()`; no module-level library import; the probe carries no order token.
"""
from __future__ import annotations

import ast
import asyncio
import os
import subprocess
import sys
import types
from collections import namedtuple
from pathlib import Path
from typing import Any, Callable, List, Optional

import pytest

from orderflow import depth as D
from orderflow import depth_ibkr as K

BACKEND = Path(__file__).resolve().parents[1]
MODULE = BACKEND / "orderflow" / "depth_ibkr.py"
PROBE = BACKEND / "scripts" / "depth_ib_async_probe.py"
LIB = "ib" + "_async"
RESET_TEXT = "Market depth data has been RESET. Please empty deep book contents before applying any new entries."

ASK, BID = D.SIDE_ASK, D.SIDE_BID
INS, UPD, DEL = D.OP_INSERT, D.OP_UPDATE, D.OP_DELETE

# G1's list, built by concatenation so this file never carries the tokens itself.
ORDER_TOKENS = [
    "place" + "Order", "cancel" + "Order", "reqGlobal" + "Cancel", "whatIf" + "Order", "bracket" + "Order",
    "oneCancels" + "All", "exercise" + "Options", "reqOpen" + "Orders", "reqAllOpen" + "Orders",
    "reqCompleted" + "Orders", "req" + "Executions", "req" + "Positions", "reqAccount" + "Updates",
    "reqAccount" + "Summary", "Market" + "Order", "Limit" + "Order", "Stop" + "Order",
]

IB_ATTRS = {"connectAsync", "disconnect", "isConnected", "qualifyContractsAsync", "reqMktDepth", "cancelMktDepth",
            "reqMktDepthExchangesAsync", "errorEvent", "disconnectedEvent", "pendingTickersEvent"}
TICKER_ATTRS = {"domTicks"}
TICK_ATTRS = {"position", "operation", "side", "price", "size", "marketMaker"}


# ---------------------------------------------------------------------------------------------------------------
# The fake library
# ---------------------------------------------------------------------------------------------------------------

Tick = namedtuple("MktDepthData", "time position marketMaker operation side price size")


class Ev:
    """eventkit-like: `+=`, `-=`, `emit`. A raising slot propagates (so a swallowed error is OUR guard's doing)."""

    def __init__(self) -> None:
        self.slots: List[Callable] = []

    def __iadd__(self, fn: Callable) -> "Ev":
        self.slots.append(fn)
        return self

    def __isub__(self, fn: Callable) -> "Ev":
        if fn in self.slots:
            self.slots.remove(fn)
        return self

    def emit(self, *args: Any) -> None:
        for fn in list(self.slots):
            fn(*args)


class TickerStub:
    def __init__(self, contract: Any) -> None:
        self.contract = contract
        self.domTicks: List[Tick] = []
        self.lib_book = {ASK: {}, BID: {}}   # the library's own dict book (overwrite reading, X5)
        self.dom_reads = 0

    @property
    def domBids(self):
        self.dom_reads += 1
        raise AssertionError("domBids read — the provider must rebuild from domTicks (X5)")

    @property
    def domAsks(self):
        self.dom_reads += 1
        raise AssertionError("domAsks read — the provider must rebuild from domTicks (X5)")


class Contract:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.conId = 0


class FakeIB:
    def __init__(self, clock: Optional["Clock"] = None, unknown=(), connect_script=(), req_script=(),
                 exchanges=("NASDAQ", "ISLAND")) -> None:
        self.errorEvent = Ev()
        self.pendingTickersEvent = Ev()
        self.disconnectedEvent = Ev()
        self.clock = clock
        self.connected = False
        self.connect_calls: List[dict] = []
        self.calls: List[tuple] = []
        self.connect_script = list(connect_script)   # None = succeed, an exception = raise it
        self.req_script = list(req_script)           # None = fine, an exception = reqMktDepth raises it
        self.unknown = set(unknown)
        self.tickers = {}                            # symbol -> (reqId, contract, ticker)
        self.exchanges = [types.SimpleNamespace(exchange=e, secType="STK") for e in exchanges]
        self._req = 100
        self._con = 5000

    def _rec(self, name: str, *args: Any, **kw: Any) -> None:
        self.calls.append((name, args, kw, self.clock() if self.clock else None))

    def names(self) -> List[str]:
        return [c[0] for c in self.calls]

    async def connectAsync(self, host, port, clientId=1, timeout=4, readonly=False, account="", **kw):
        self.connect_calls.append(dict(host=host, port=port, clientId=clientId, timeout=timeout, readonly=readonly, **kw))
        outcome = self.connect_script.pop(0) if self.connect_script else None
        if isinstance(outcome, BaseException):
            raise outcome
        self.connected = True

    def disconnect(self) -> None:
        self._rec("disconnect")
        was, self.connected = self.connected, False
        if was:
            self.disconnectedEvent.emit()

    def isConnected(self) -> bool:
        return self.connected

    async def qualifyContractsAsync(self, *contracts):
        self._rec("qualifyContractsAsync", *contracts)
        out = []
        for c in contracts:
            if c.symbol in self.unknown:
                out.append(None)
            else:
                self._con += 1
                c.conId = self._con
                out.append(c)
        return out

    def reqMktDepth(self, contract, numRows=5, isSmartDepth=False, mktDepthOptions=None):
        self._rec("reqMktDepth", contract, numRows=numRows, isSmartDepth=isSmartDepth)
        if self.req_script:
            exc = self.req_script.pop(0)
            if exc is not None:
                raise exc
        self._req += 1
        ticker = TickerStub(contract)
        self.tickers[contract.symbol] = (self._req, contract, ticker)
        return ticker

    def cancelMktDepth(self, contract, isSmartDepth=False):
        self._rec("cancelMktDepth", contract, isSmartDepth=isSmartDepth)

    async def reqMktDepthExchangesAsync(self):
        self._rec("reqMktDepthExchangesAsync")
        return list(self.exchanges)

    def foreign(self, symbol: str) -> TickerStub:
        """A depth ticker the provider never asked for (another client of the same library object)."""
        c = Contract(symbol)
        self._req += 1
        t = TickerStub(c)
        self.tickers[symbol] = (self._req, c, t)
        return t

    def packet(self, items) -> None:
        """One TCP packet, the way the real library processes it (X11, P5)."""
        for _req, _c, t in self.tickers.values():
            t.domTicks = []
        pending: List[TickerStub] = []
        for it in items:
            if it[0] == "tick":
                _, sym, pos, oper, side, price, size, mm = it
                _req, _c, t = self.tickers[sym]
                book = t.lib_book[side]
                if oper in (INS, UPD):
                    book[pos] = (price, size, mm)
                elif oper == DEL:
                    book.pop(pos, None)
                t.domTicks.append(Tick(0.0, pos, mm, oper, side, price, size))
                if t not in pending:
                    pending.append(t)
            elif it[0] == "err":
                _, sym, code, text = it
                if sym is None:
                    self.errorEvent.emit(-1, code, text, None)
                    continue
                req, c, t = self.tickers[sym]
                if code == D.IB_RESET_CODE:
                    for side in (ASK, BID):
                        for price, _size, _mm in list(t.lib_book[side].values()):
                            t.domTicks.append(Tick(0.0, 0, "", DEL, side, price, 0.0))
                        t.lib_book[side].clear()
                    if t not in pending:
                        pending.append(t)
                self.errorEvent.emit(req, code, text, c)
        if pending:
            self.pendingTickersEvent.emit(pending)


def tick(sym, pos, oper, side, price, size, mm="NSDQ"):
    return ("tick", sym, pos, oper, side, price, size, mm)


def err(sym, code, text="x"):
    return ("err", sym, code, text)


class Clock:
    def __init__(self, t: float = 1000.0) -> None:
        self.t = t
        self.sleeps: List[float] = []

    def __call__(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.t += s
        await asyncio.sleep(0)


class Sink(D.DepthSink):
    """Records every call in order; feeds one Book per symbol on the given row rule."""

    def __init__(self, rule: str = D.ROW_RULE_SHIFT, raise_on_ops: int = 0) -> None:
        self.calls: List[tuple] = []
        self.rule = rule
        self.books = {}
        self.raise_on_ops = raise_on_ops

    def book(self, sym: str) -> D.Book:
        if sym not in self.books:
            self.books[sym] = D.Book(sym, num_rows=20, rule=self.rule)
        return self.books[sym]

    def on_ops(self, symbol, ops):
        if self.raise_on_ops > 0:
            self.raise_on_ops -= 1
            raise ValueError("sink blew up")
        ops = list(ops)
        self.calls.append(("ops", symbol, ops))
        for op in ops:
            self.book(symbol).apply(op, 0.0)

    def on_reset(self, symbol):
        self.calls.append(("reset", symbol))
        self.book(symbol).reset(0.0)

    def on_error(self, symbol, code, text):
        self.calls.append(("error", symbol, code, text))

    def on_conn(self, up, code=None, text=""):
        self.calls.append(("conn", up, code, text))

    def kinds(self, sym: Optional[str] = None) -> List[str]:
        return [c[0] for c in self.calls if sym is None or (len(c) > 1 and c[1] == sym)]

    def conns(self) -> List[tuple]:
        return [c for c in self.calls if c[0] == "conn"]


def make(fib: FakeIB, clock: Clock, cls=K.IbkrDepthProvider) -> K.IbkrDepthProvider:
    if fib.clock is None:
        fib.clock = clock
    return cls(host="gw.test", port=4002, client_id=71, ib_factory=lambda: fib, contract_factory=Contract,
               sleep=clock.sleep, clock=clock)


async def until(cond: Callable[[], bool], limit: int = 2000) -> None:
    for _ in range(limit):
        if cond():
            return
        await asyncio.sleep(0)
    raise AssertionError("condition never became true")


async def spin(n: int = 50) -> None:
    for _ in range(n):
        await asyncio.sleep(0)


async def up(prov, sink, fib, symbols=()):
    """Run the provider until it is connected and every symbol has its depth ticker."""
    task = asyncio.ensure_future(prov.run(sink))
    await until(lambda: ("conn", True, None, "") in sink.calls)
    for s in symbols:
        await prov.subscribe(s, 20)
    await until(lambda: all(s in prov._tickers for s in symbols))
    return task


async def down(prov, task) -> None:
    await prov.stop()
    await until(task.done)
    task.result()


@pytest.fixture(autouse=True)
def _no_library(monkeypatch):
    monkeypatch.delitem(sys.modules, LIB, raising=False)
    monkeypatch.delitem(sys.modules, LIB + ".ib", raising=False)


# ---------------------------------------------------------------------------------------------------------------
# Connect / subscribe / unsubscribe
# ---------------------------------------------------------------------------------------------------------------


def test_connect_is_readonly_with_the_configured_host_port_client_and_timeout():
    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib)
        await down(prov, task)
        return fib

    fib = asyncio.run(go())
    assert fib.connect_calls == [dict(host="gw.test", port=4002, clientId=71, timeout=D.IB_CONNECT_TIMEOUT_S, readonly=True)]


def test_connect_passes_startup_fetch_none_even_when_it_is_falsy(monkeypatch):
    """`StartupFetch(0)` is FALSY in the real library: the lookup must test `is not None`, never truthiness."""

    class Falsy:
        def __bool__(self):
            return False

    flag = Falsy()
    monkeypatch.setitem(sys.modules, LIB, types.SimpleNamespace(StartupFetchNONE=flag))

    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib)
        await down(prov, task)
        return fib

    fib = asyncio.run(go())
    assert fib.connect_calls[0]["fetchFields"] is flag
    assert fib.connect_calls[0]["readonly"] is True


def test_no_fetch_fields_keyword_when_the_library_has_no_startup_fetch_none(monkeypatch):
    monkeypatch.setitem(sys.modules, LIB, types.SimpleNamespace())

    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib)
        await down(prov, task)
        return fib

    assert "fetchFields" not in asyncio.run(go()).connect_calls[0]


def test_subscribe_qualifies_then_asks_smart_depth_and_unsubscribe_cancels_with_the_same_flag():
    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib, ["AAPL"])
        contract = prov._contracts["AAPL"]
        await prov.unsubscribe("AAPL")
        await down(prov, task)
        return fib, prov, contract

    fib, prov, contract = asyncio.run(go())
    names = [n for n in fib.names() if n != "reqMktDepthExchangesAsync"]
    assert names[:3] == ["qualifyContractsAsync", "reqMktDepth", "cancelMktDepth"]
    req = fib.calls[fib.names().index("reqMktDepth")]
    assert req[1] == (contract,) and req[2] == {"numRows": 20, "isSmartDepth": True}
    cancel = fib.calls[fib.names().index("cancelMktDepth")]
    assert cancel[1] == (contract,) and cancel[2] == {"isSmartDepth": True}
    assert "AAPL" not in prov._tickers and "AAPL" not in prov._wanted


def test_subscribe_while_down_only_remembers_and_the_connect_requests_it():
    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        await prov.subscribe("AAPL", 7)
        assert fib.calls == []
        task = await up(prov, sink, fib)
        await until(lambda: "AAPL" in prov._tickers)
        await down(prov, task)
        return fib

    fib = asyncio.run(go())
    req = fib.calls[fib.names().index("reqMktDepth")]
    assert req[2]["numRows"] == 7


def test_unknown_contract_gives_200_and_no_depth_request():
    """N: `qualifyContractsAsync` answers None -> on_error(symbol, 200, …) and reqMktDepth is never called."""

    async def go():
        clock, fib, sink = Clock(), FakeIB(unknown={"ZZZZ"}), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib)
        await prov.subscribe("ZZZZ", 20)
        await down(prov, task)
        return fib, sink, prov

    fib, sink, prov = asyncio.run(go())
    assert "reqMktDepth" not in fib.names()
    assert ("error", "ZZZZ", 200, "No security definition has been found for the request.") in sink.calls
    assert "ZZZZ" not in prov._tickers


def test_depth_exchanges_are_read_once_per_connection_best_effort():
    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib)
        await until(lambda: prov.info()["depth_exchanges"])
        info = prov.info()
        await down(prov, task)
        return fib, info

    fib, info = asyncio.run(go())
    assert info["depth_exchanges"] == ["NASDAQ", "ISLAND"]
    assert fib.names().count("reqMktDepthExchangesAsync") == 1
    for key in ("reconnects", "loop_errors", "callback_errors", "stale_cuts", "resets", "last_connect_error",
                "connected_since", "host", "port", "client_id", "depth_exchanges"):
        assert key in info
    assert (info["host"], info["port"], info["client_id"]) == ("gw.test", 4002, 71)


# ---------------------------------------------------------------------------------------------------------------
# Data and errors
# ---------------------------------------------------------------------------------------------------------------


def _connected(symbols=("AAPL",), cls=K.IbkrDepthProvider, sink=None, fib=None):
    """Sync helper: a provider connected with depth tickers for `symbols`; returns (prov, sink, fib, finish)."""
    loop = asyncio.new_event_loop()
    clock = Clock()
    fib = fib or FakeIB()
    sink = sink or Sink()
    prov = make(fib, clock, cls)
    task = loop.run_until_complete(up(prov, sink, fib, list(symbols)))

    def finish():
        loop.run_until_complete(down(prov, task))
        loop.close()

    return prov, sink, fib, finish


def test_pending_tickers_give_one_batch_per_ticker_fields_mapped_in_arrival_order():
    prov, sink, fib, finish = _connected(("AAPL", "MSFT"))
    try:
        foreign = fib.foreign("TSLA")
        mark = len(sink.calls)
        fib.packet([tick("AAPL", 0, INS, BID, 10.0, 500, "NSDQ"), tick("MSFT", 0, INS, ASK, 20.5, 100, "ARCA"),
                    tick("AAPL", 0, INS, ASK, 10.02, 300, ""), tick("TSLA", 0, INS, BID, 5.0, 1, "X"),
                    tick("AAPL", 1, INS, BID, 9.99, 200, "BATS")])
        got = sink.calls[mark:]
        assert got == [
            ("ops", "AAPL", [D.DepthOp(0, INS, BID, 10.0, 500, "NSDQ"), D.DepthOp(0, INS, ASK, 10.02, 300, ""),
                             D.DepthOp(1, INS, BID, 9.99, 200, "BATS")]),
            ("ops", "MSFT", [D.DepthOp(0, INS, ASK, 20.5, 100, "ARCA")]),
        ]
        assert "TSLA" not in sink.kinds() and foreign.domTicks
        # N: the library's dict book is never read (the stub raises AND counts every read attempt)
        assert all(t.dom_reads == 0 for _r, _c, t in fib.tickers.values())
        assert prov.info()["callback_errors"] == 0
    finally:
        finish()


def test_a_none_market_maker_becomes_empty_text():
    prov, sink, fib, finish = _connected()
    try:
        fib.packet([tick("AAPL", 0, INS, BID, 10.0, 500, None)])
        assert sink.calls[-1] == ("ops", "AAPL", [D.DepthOp(0, INS, BID, 10.0, 500, "")])
    finally:
        finish()


def test_errors_are_forwarded_raw_with_the_symbol_and_none_without_a_contract():
    prov, sink, fib, finish = _connected(("AAPL", "MSFT"))
    try:
        mark = len(sink.calls)
        fib.packet([err("MSFT", 354, "Not subscribed to requested market data."), err(None, 1100, "lost"),
                    err("AAPL", 2152, "need additional market data permissions")])
        assert sink.calls[mark:] == [
            ("error", "MSFT", 354, "Not subscribed to requested market data."),
            ("error", None, 1100, "lost"),
            ("error", "AAPL", 2152, "need additional market data permissions"),
        ]
    finally:
        finish()


def test_a_late_error_for_an_unsubscribed_contract_keeps_its_symbol():
    """A late answer must reach the manager as THAT symbol (it counts it as late), never as a conn-wide error."""
    prov, sink, fib, finish = _connected(("AAPL",))
    try:
        req, contract, _t = fib.tickers["AAPL"]
        prov._contracts.pop("AAPL")
        prov._tickers.pop("AAPL")
        fib.errorEvent.emit(req, 354, "late", contract)
        assert sink.calls[-1] == ("error", "AAPL", 354, "late")
    finally:
        finish()


# ---------------------------------------------------------------------------------------------------------------
# The 317 cut (C2)
# ---------------------------------------------------------------------------------------------------------------


class ResetAtOnce(K.IbkrDepthProvider):
    """The cut DISABLED the naive way: reset the book the moment the 317 arrives (the revision-1 manager's behaviour)."""

    def _on_error(self, reqId, errorCode, errorString, contract=None):
        symbol = self._symbol_for(contract)
        if int(errorCode) == D.IB_RESET_CODE and symbol in self._tickers:
            self._sink.on_reset(symbol)
        self._sink.on_error(symbol, int(errorCode), str(errorString))


class NoReset(K.IbkrDepthProvider):
    """The cut DISABLED entirely: the 317 is forwarded as words and nothing else."""

    def _on_error(self, reqId, errorCode, errorString, contract=None):
        self._sink.on_error(self._symbol_for(contract), int(errorCode), str(errorString))


def _three_bids(fib):
    fib.packet([tick("AAPL", 0, INS, BID, 10.0, 500), tick("AAPL", 1, INS, BID, 9.99, 500),
                tick("AAPL", 2, INS, BID, 9.98, 500)])


CRITIC_PACKET = [tick("AAPL", 1, UPD, BID, 9.99, 900), err("AAPL", 317, RESET_TEXT), tick("AAPL", 0, INS, BID, 20.0, 300)]
THIN_PACKET = [tick("AAPL", 0, INS, BID, 10.0, 100), tick("AAPL", 0, INS, BID, 10.01, 200), err("AAPL", 317, RESET_TEXT),
               tick("AAPL", 0, INS, BID, 30.0, 300)]


def test_c2_critic_packet_gives_error_then_one_reset_then_only_the_post_reset_ops():
    """C2: [update A, 317, insert B] on a 3-row book -> on_error(317), ONE on_reset, ONE on_ops [B]; Book = B, 0 anomalies."""
    prov, sink, fib, finish = _connected()
    try:
        _three_bids(fib)
        assert len(sink.book("AAPL").bids) == 3
        _r, _c, ticker = fib.tickers["AAPL"]
        at_err = []
        fib.errorEvent += lambda req, code, text, c: at_err.append(len(ticker.domTicks)) if code == 317 else None
        mark = len(sink.calls)
        fib.packet(CRITIC_PACKET)
        assert at_err == [1 + 3]          # the library queued A and its own 3 deletes before the error
        got = sink.calls[mark:]
        assert [c[0] for c in got] == ["error", "reset", "ops"]
        assert got[0] == ("error", "AAPL", 317, RESET_TEXT)
        assert got[2] == ("ops", "AAPL", [D.DepthOp(0, INS, BID, 20.0, 300, "NSDQ")])
        book = sink.book("AAPL")
        assert [(r.price, r.size) for r in book.bids] == [(20.0, 300.0)] and book.asks == []
        assert book.anomalies == 0
        assert prov.info()["resets"] == 1 and prov.info()["stale_cuts"] == 0 and prov._cut == {}
    finally:
        finish()


def test_c2_negative_with_the_cut_disabled_the_same_packet_counts_anomalies():
    """C2 N: proves the test above catches the defect — resetting at the error leaves the library's deletes to miss."""
    prov, sink, fib, finish = _connected(cls=ResetAtOnce)
    try:
        _three_bids(fib)
        fib.packet(CRITIC_PACKET)
        assert sink.book("AAPL").anomalies > 0
    finally:
        finish()


def test_c2_thin_book_ends_with_exactly_one_row():
    """C2: packet [insert 0, insert 0, 317, insert 0] -> exactly ONE row, the post-reset one."""
    prov, sink, fib, finish = _connected()
    try:
        fib.packet(THIN_PACKET)
        book = sink.book("AAPL")
        assert [(r.price, r.size) for r in book.bids] == [(30.0, 300.0)]
        assert book.anomalies == 0
    finally:
        finish()


def test_c2_thin_book_negative_without_the_cut_a_pre_reset_row_survives_under_it():
    """C2 N: with the cut disabled a pre-reset row (10.0) survives under the fresh one — the ghost row."""
    prov, sink, fib, finish = _connected(cls=NoReset)
    try:
        fib.packet(THIN_PACKET)
        prices = [r.price for r in sink.book("AAPL").bids]
        assert len(prices) == 2 and 10.0 in prices
    finally:
        finish()


def test_c2_a_317_alone_on_an_empty_book_resets_at_once_and_the_next_packet_is_whole():
    prov, sink, fib, finish = _connected()
    try:
        mark = len(sink.calls)
        fib.packet([err("AAPL", 317, RESET_TEXT)])
        assert sink.kinds("AAPL")[-2:] == ["reset", "error"]          # on_reset at once, BEFORE the forward
        assert "ops" not in [c[0] for c in sink.calls[mark:]]
        assert prov._cut == {}
        fib.packet([tick("AAPL", 0, INS, BID, 11.0, 100), tick("AAPL", 0, INS, ASK, 11.05, 100)])
        assert sink.calls[-1] == ("ops", "AAPL", [D.DepthOp(0, INS, BID, 11.0, 100, "NSDQ"),
                                                  D.DepthOp(0, INS, ASK, 11.05, 100, "NSDQ")])
        assert prov.info()["stale_cuts"] == 0
    finally:
        finish()


def test_c2_two_317s_in_one_packet_deliver_only_what_follows_the_last():
    prov, sink, fib, finish = _connected()
    try:
        _three_bids(fib)
        mark = len(sink.calls)
        fib.packet([tick("AAPL", 0, INS, BID, 10.5, 1), err("AAPL", 317, RESET_TEXT), tick("AAPL", 0, INS, BID, 40.0, 2),
                    err("AAPL", 317, RESET_TEXT), tick("AAPL", 0, INS, BID, 50.0, 3)])
        got = sink.calls[mark:]
        assert [c[0] for c in got] == ["error", "error", "reset", "ops"]
        assert got[-1] == ("ops", "AAPL", [D.DepthOp(0, INS, BID, 50.0, 3, "NSDQ")])
        book = sink.book("AAPL")
        assert [r.price for r in book.bids] == [50.0] and book.anomalies == 0
        assert prov.info()["resets"] == 2
    finally:
        finish()


def test_c2_a_cut_longer_than_the_ticks_on_hand_delivers_everything_and_is_counted():
    prov, sink, fib, finish = _connected()
    try:
        prov._cut["AAPL"] = 99
        fib.packet([tick("AAPL", 0, INS, BID, 10.0, 1), tick("AAPL", 1, INS, BID, 9.9, 1)])
        assert sink.kinds("AAPL")[-2:] == ["reset", "ops"]
        assert len(sink.calls[-1][2]) == 2
        assert prov.info()["stale_cuts"] == 1
    finally:
        finish()


def test_c2_unsubscribe_drops_a_pending_cut():
    prov, sink, fib, finish = _connected()
    try:
        _r, contract, ticker = fib.tickers["AAPL"]
        ticker.domTicks = [Tick(0.0, 0, "", DEL, BID, 10.0, 0.0)]
        prov._on_error(_r, 317, RESET_TEXT, contract)
        assert prov._cut == {"AAPL": 1}
        loop = asyncio.new_event_loop()
        loop.run_until_complete(prov.unsubscribe("AAPL"))
        loop.close()
        assert prov._cut == {}
        mark = len(sink.calls)
        prov._on_pending([ticker])
        assert sink.calls[mark:] == []
    finally:
        finish()


def test_c2_a_disconnect_drops_every_pending_cut():
    prov, sink, fib, finish = _connected(("AAPL", "MSFT"))
    try:
        for sym in ("AAPL", "MSFT"):
            _r, contract, ticker = fib.tickers[sym]
            ticker.domTicks = [Tick(0.0, 0, "", DEL, BID, 10.0, 0.0)]
            prov._on_error(_r, 317, RESET_TEXT, contract)
        assert set(prov._cut) == {"AAPL", "MSFT"}
        fib.disconnectedEvent.emit()
        assert prov._cut == {}
        assert sink.calls[-1] == ("conn", False, None, "")
    finally:
        finish()


# ---------------------------------------------------------------------------------------------------------------
# Reconnect and the run loop (C9b)
# ---------------------------------------------------------------------------------------------------------------


def _backoffs(clock: Clock) -> List[float]:
    return [s for s in clock.sleeps if s in D.RECONNECT_BACKOFF_S]


def test_three_refusals_then_success_backs_off_and_rerequests_in_order():
    async def go():
        clock = Clock()
        fib = FakeIB(connect_script=[ConnectionRefusedError("no"), ConnectionRefusedError("no"),
                                     ConnectionRefusedError("no"), None])
        sink = Sink()
        prov = make(fib, clock)
        await prov.subscribe("AAPL", 20)
        await prov.subscribe("MSFT", 20)
        await prov.subscribe("NVDA", 20)
        task = asyncio.ensure_future(prov.run(sink))
        await until(lambda: len(prov._tickers) == 3)
        info = prov.info()
        await down(prov, task)
        return clock, fib, sink, info

    clock, fib, sink, info = asyncio.run(go())
    assert _backoffs(clock) == list(D.RECONNECT_BACKOFF_S[0:3])
    assert sink.conns() == [("conn", False, None, "ConnectionRefusedError")] * 3 + [("conn", True, None, "")]
    reqs = [c[1][0].symbol for c in fib.calls if c[0] == "reqMktDepth"]
    assert reqs == ["AAPL", "MSFT", "NVDA"]
    assert info["reconnects"] == 3 and info["loop_errors"] == 3
    assert info["last_connect_error"] is None   # cleared by the success


def test_a_disconnect_event_restarts_the_loop_and_rerequests():
    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib, ["AAPL"])
        fib.connected = False
        fib.disconnectedEvent.emit()
        await until(lambda: len(fib.connect_calls) == 2 and "AAPL" in prov._tickers)
        await down(prov, task)
        return fib, sink

    fib, sink = asyncio.run(go())
    assert [c[1] for c in sink.conns()] == [True, False, True]
    assert [c[1][0].symbol for c in fib.calls if c[0] == "reqMktDepth"] == ["AAPL", "AAPL"]
    # the old object's slots were unhooked: one disconnect, one on_conn(False)
    assert len(fib.disconnectedEvent.slots) == 0


def test_ten_failures_cap_at_the_last_backoff_value():
    async def go():
        clock = Clock()
        fib = FakeIB(connect_script=[OSError("refused")] * 10)
        prov = make(fib, clock)
        sink = Sink()
        task = asyncio.ensure_future(prov.run(sink))
        await until(lambda: ("conn", True, None, "") in sink.calls)
        await down(prov, task)
        return clock

    clock = asyncio.run(go())
    last = D.RECONNECT_BACKOFF_S[-1]
    assert _backoffs(clock) == list(D.RECONNECT_BACKOFF_S) + [last] * (10 - len(D.RECONNECT_BACKOFF_S))


def _drop_after(up_for: float):
    async def go():
        clock = Clock()
        fib = FakeIB(connect_script=[OSError("a"), OSError("b"), OSError("c"), None])
        sink = Sink()
        prov = make(fib, clock)
        task = asyncio.ensure_future(prov.run(sink))
        await until(lambda: ("conn", True, None, "") in sink.calls)
        before = len(_backoffs(clock))
        clock.t += up_for
        fib.connected = False
        fib.disconnectedEvent.emit()
        await until(lambda: len(_backoffs(clock)) > before)
        await down(prov, task)
        return _backoffs(clock)

    return asyncio.run(go())


def test_the_backoff_index_returns_to_zero_after_a_stable_connection():
    assert _drop_after(D.RECONNECT_STABLE_S)[-1] == D.RECONNECT_BACKOFF_S[0]


def test_negative_a_connection_that_dropped_sooner_keeps_climbing():
    assert _drop_after(D.RECONNECT_STABLE_S - 1)[-1] == D.RECONNECT_BACKOFF_S[3]


def test_c9b_a_value_error_out_of_connect_does_not_end_run():
    """C9b: an exception class no list named (ValueError) -> on_conn(False), loop_errors, the next turn connects."""

    async def go():
        clock = Clock()
        fib = FakeIB(connect_script=[ValueError("bad header from gateway"), None])
        sink = Sink()
        prov = make(fib, clock)
        task = asyncio.ensure_future(prov.run(sink))
        await until(lambda: ("conn", True, None, "") in sink.calls)
        info = dict(prov.info())
        alive = not task.done()
        await down(prov, task)
        return sink, info, alive

    sink, info, alive = asyncio.run(go())
    assert alive
    assert sink.conns()[0] == ("conn", False, None, "ValueError")
    assert info["loop_errors"] == 1


def test_c9b_a_runtime_error_out_of_the_rerequest_does_not_end_run():
    async def go():
        clock = Clock()
        fib = FakeIB(req_script=[RuntimeError("wrapper state")])
        sink = Sink()
        prov = make(fib, clock)
        await prov.subscribe("AAPL", 20)
        task = asyncio.ensure_future(prov.run(sink))
        await until(lambda: "AAPL" in prov._tickers)
        info = dict(prov.info())
        await down(prov, task)
        return fib, sink, info

    fib, sink, info = asyncio.run(go())
    assert [c[1:3] for c in sink.conns()] == [(True, None), (False, None), (True, None)]
    assert sink.conns()[1][3] == "RuntimeError"
    assert info["loop_errors"] == 1 and info["last_connect_error"] is None
    assert len(fib.connect_calls) == 2
    assert "disconnect" in fib.names()      # the half-open connection was closed before the retry


def test_c9b_a_raising_pending_callback_is_counted_and_the_next_packet_still_arrives():
    prov, sink, fib, finish = _connected(sink=Sink(raise_on_ops=1))
    try:
        fib.packet([tick("AAPL", 0, INS, BID, 10.0, 1)])               # the sink raises: must not escape the slot
        assert prov.info()["callback_errors"] == 1
        assert "ValueError" in prov.info()["last_callback_error"]
        fib.packet([tick("AAPL", 0, INS, BID, 10.5, 2)])
        assert sink.calls[-1] == ("ops", "AAPL", [D.DepthOp(0, INS, BID, 10.5, 2, "NSDQ")])
    finally:
        finish()


def test_c9b_a_raising_error_callback_is_counted_and_the_next_packet_still_arrives():
    class BadErrSink(Sink):
        def on_error(self, symbol, code, text):
            raise KeyError("boom")

    prov, sink, fib, finish = _connected(sink=BadErrSink())
    try:
        fib.packet([err("AAPL", 354, "Not subscribed to requested market data.")])
        assert prov.info()["callback_errors"] == 1
        fib.packet([tick("AAPL", 0, INS, BID, 10.0, 1)])
        assert sink.calls[-1][0] == "ops"
    finally:
        finish()


def test_c9b_negative_stop_still_ends_run_and_disconnects():
    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib, ["AAPL"])
        await prov.stop()
        await until(task.done)
        return fib, task, prov

    fib, task, prov = asyncio.run(go())
    assert task.exception() is None
    assert fib.connected is False and "disconnect" in fib.names()
    assert prov._ib is None and prov._tickers == {}


def test_c9b_negative_stop_during_a_long_backoff_ends_run_at_once():
    async def go():
        clock = Clock()
        never = asyncio.Event()

        async def slow_sleep(s):
            clock.sleeps.append(s)
            await never.wait()

        fib = FakeIB(connect_script=[OSError("x")])
        prov = K.IbkrDepthProvider(host="h", port=1, client_id=1, ib_factory=lambda: fib, contract_factory=Contract,
                                   sleep=slow_sleep, clock=clock)
        task = asyncio.ensure_future(prov.run(Sink()))
        await until(lambda: clock.sleeps)
        await prov.stop()
        await until(task.done)
        return task

    assert asyncio.run(go()).exception() is None


def test_c9b_negative_cancelled_error_still_propagates():
    async def go():
        clock, fib, sink = Clock(), FakeIB(), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib, ["AAPL"])
        task.cancel()
        await until(task.done)
        return task, fib, prov

    task, fib, prov = asyncio.run(go())
    assert task.cancelled()
    assert fib.connected is False and prov._ib is None
    assert prov.info()["loop_errors"] == 0


def test_stop_before_run_returns_without_connecting():
    async def go():
        clock, fib = Clock(), FakeIB()
        prov = make(fib, clock)
        await prov.stop()
        await prov.run(Sink())
        return fib

    assert asyncio.run(go()).connect_calls == []


# ---------------------------------------------------------------------------------------------------------------
# Pacing
# ---------------------------------------------------------------------------------------------------------------


def test_six_quick_requests_are_spaced_by_the_pace():
    async def go():
        clock, fib, sink = Clock(), FakeIB(exchanges=()), Sink()
        prov = make(fib, clock)
        task = await up(prov, sink, fib)
        await until(lambda: "reqMktDepthExchangesAsync" in fib.names())
        mark = len(fib.calls)
        for sym in ("AAPL", "MSFT", "NVDA"):
            await prov.subscribe(sym, 20)
        stamps = [c[3] for c in fib.calls[mark:] if c[0] in ("qualifyContractsAsync", "reqMktDepth")]
        await down(prov, task)
        return stamps

    stamps = asyncio.run(go())
    gap = 1.0 / D.IB_MAX_REQ_PER_S
    assert len(stamps) == 6
    assert all(b - a >= gap - 1e-9 for a, b in zip(stamps, stamps[1:])), stamps


def test_concurrent_requests_reserve_distinct_slots():
    """Six callers racing: each reserves its slot BEFORE awaiting, so the slots are one gap apart, never shared."""

    async def go():
        clock = Clock()
        prov = K.IbkrDepthProvider(host="h", port=1, client_id=1, ib_factory=FakeIB, contract_factory=Contract,
                                   sleep=clock.sleep, clock=clock)
        start = clock.t
        await asyncio.gather(*[prov._pace() for _ in range(6)])
        return prov._last_req - start, len(clock.sleeps)

    span, waits = asyncio.run(go())
    assert abs(span - 5 / D.IB_MAX_REQ_PER_S) < 1e-9
    assert waits == 5


def test_negative_the_first_request_after_a_quiet_spell_does_not_wait():
    async def go():
        clock = Clock()
        prov = K.IbkrDepthProvider(host="h", port=1, client_id=1, ib_factory=FakeIB, contract_factory=Contract,
                                   sleep=clock.sleep, clock=clock)
        await prov._pace()
        clock.t += 10
        await prov._pace()
        return clock.sleeps

    assert asyncio.run(go()) == []


# ---------------------------------------------------------------------------------------------------------------
# Source shape (the library stays lazy; the read-only literal; the attribute allowlist)
# ---------------------------------------------------------------------------------------------------------------


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def test_negative_no_module_level_library_import():
    tree = _tree(MODULE)
    for node in tree.body:
        if isinstance(node, ast.Import):
            assert all(not a.name.startswith(LIB) for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith(LIB)
    for node in ast.walk(tree):     # nowhere, at any depth, an import statement of the library
        if isinstance(node, ast.Import):
            assert all(not a.name.startswith(LIB) for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith(LIB)


def test_the_library_is_named_only_inside_the_two_default_factories_and_the_fetch_lookup():
    tree = _tree(MODULE)
    owners = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for node in ast.walk(fn):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith(LIB):
                    owners.add(fn.name)
    assert owners == {"_default_ib_factory", "_default_contract_factory", "_startup_fetch_none"}
    imports = {fn.name for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)
               for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == "import_module"}
    assert imports == {"_default_ib_factory", "_default_contract_factory"}


def test_negative_the_module_imports_on_this_python_without_the_library():
    code = ("import sys; import orderflow.depth_ibkr as K; "
            f"assert '{LIB}' not in sys.modules, 'library loaded'; print(K.IbkrDepthProvider.name)")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True,
                         env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == D.PROVIDER_IBKR


def test_the_default_factories_fail_loudly_without_the_library():
    with pytest.raises(ImportError):
        K._default_ib_factory()
    with pytest.raises(ImportError):
        K._default_contract_factory("AAPL")


def test_connect_call_carries_readonly_true_as_a_literal():
    calls = [n for n in ast.walk(_tree(MODULE)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "connectAsync"]
    assert len(calls) == 1
    kws = {k.arg: k.value for k in calls[0].keywords if k.arg}
    assert isinstance(kws.get("readonly"), ast.Constant) and kws["readonly"].value is True


def test_attributes_read_off_the_ib_object_a_ticker_and_a_tick_stay_on_the_allowlist():
    seen = {"ib": set(), "ticker": set(), "t": set()}
    for node in ast.walk(_tree(MODULE)):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in seen:
            seen[node.value.id].add(node.attr)
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Subscript)
                and isinstance(node.value.value, ast.Attribute) and node.value.value.attr == "_tickers"):
            seen["ticker"].add(node.attr)
    assert seen["ib"] and seen["ib"] <= IB_ATTRS, seen["ib"] - IB_ATTRS
    assert seen["ticker"] == TICKER_ATTRS
    assert seen["t"] == TICK_ATTRS
    assert not any(isinstance(n, ast.Attribute) and n.attr in ("domBids", "domAsks") for n in ast.walk(_tree(MODULE)))


@pytest.mark.parametrize("path", [MODULE, PROBE], ids=["depth_ibkr", "probe"])
def test_negative_no_order_token_anywhere_in_the_file(path):
    text = path.read_text(encoding="utf-8")
    assert [tok for tok in ORDER_TOKENS if tok in text] == []


@pytest.mark.parametrize("path", [MODULE, PROBE, Path(__file__)], ids=["depth_ibkr", "probe", "this_test"])
def test_every_new_file_header_carries_the_ask_and_the_tags(path):
    head = path.read_text(encoding="utf-8")[:1500]
    for words in ("Let's do IBKR with API please", "🔴", "DISPLAY ONLY", "UNMEASURED", "READ-ONLY"):
        assert words in head, words
    low = path.read_text(encoding="utf-8").lower()
    assert ("bou" + "nce") not in low and ("ed" + "ge") not in low


# ---------------------------------------------------------------------------------------------------------------
# The probe script
# ---------------------------------------------------------------------------------------------------------------


def _assigned(tree: ast.Module, name: str) -> ast.AST:
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else ([node.target] if isinstance(node, ast.AnnAssign) else [])
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            return node.value
    raise AssertionError(f"{name} not assigned at module level")


def test_the_probe_parses_and_names_all_eight_assumptions():
    tree = _tree(PROBE)
    assumptions = ast.literal_eval(_assigned(tree, "ASSUMPTIONS"))
    assert sorted(assumptions) == list(range(1, 9))
    assert all(isinstance(v, str) and v.strip() for v in assumptions.values())
    checks = _assigned(tree, "CHECKS")
    assert isinstance(checks, ast.Dict) and sorted(k.value for k in checks.keys) == list(range(1, 9))
    for n, needle in ((5, "317"), (6, "317"), (7, "317"), (8, "overwrite")):
        assert needle in assumptions[n]
    assert "C2" in assumptions[5] and "C5" in assumptions[8]


def test_negative_the_probe_never_connects_and_reads_the_library_only_at_run_time():
    tree = _tree(PROBE)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr in ("connectAsync", "connect", "run")]
    assert calls == []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
            assert not any(n.startswith(LIB) for n in names)


def test_the_probe_fails_cleanly_without_the_library():
    """On this Python the library is absent: every assumption prints FAIL and the exit status is 1 (never a crash)."""
    out = subprocess.run([sys.executable, str(PROBE)], cwd=str(BACKEND), capture_output=True, text=True,
                         env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert out.returncode == 1, out.stderr
    lines = [ln for ln in out.stdout.splitlines() if ln.startswith(("PASS", "FAIL"))]
    assert len(lines) == 8 and all(ln.startswith("FAIL") for ln in lines)
