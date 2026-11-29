"""The library probe for the IBKR depth provider (build spec 3.5 / 5.3, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please".

🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book). Ajay chose it anyway.
DISPLAY ONLY · UNMEASURED · READ-ONLY.

Run by the main session INSIDE the depth image (the only place the real `ib_async` is installed), no gateway needed:

    docker run --rm --cpus 1 --memory 512m \
      -v <worktree>/backend/scripts/depth_ib_async_probe.py:/app/probe.py:ro cheetah-depth:verify python /app/probe.py

It builds a real `ib_async.IB()` WITHOUT connecting, starts depth tickers through the library's own wrapper, wires
`IbkrDepthProvider._on_pending` / `_on_error` to a recording sink that feeds two `Book`s (one per row rule), pushes
hand-written `updateMktDepthL2` and `error` calls through the REAL wrapper between the library's own packet start /
end calls, and prints one PASS / FAIL line per assumption. Exit status 1 on any FAIL. It connects to nothing and sends
nothing to anyone. Re-run it on every `ib_async` version change: assumptions 5-7 rest on the library's internals
(X11), not on a documented contract.
"""
from __future__ import annotations

import importlib
import inspect
import logging
import os
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (_HERE, os.path.dirname(_HERE)):
    if os.path.isfile(os.path.join(_cand, "orderflow", "depth_ibkr.py")) and _cand not in sys.path:
        sys.path.insert(0, _cand)

ASSUMPTIONS: Dict[int, str] = {
    1: "the ops reach the sink with the fields in the order X4 states",
    2: "domTicks is cleared between packets",
    3: "errorEvent arrives as (reqId, code, text, contract); an error on a depth request carries its contract, so the symbol is found",
    4: "StartupFetchNONE and Stock exist; connectAsync accepts readonly and fetchFields; reqMktDepthExchangesAsync exists",
    5: "C2: packet [3 bid inserts], then [update A, 317, insert B]: domTicks == 1 + 3 at the error; on_reset then ONE on_ops [B]; Book = B only, anomalies 0",
    6: "C2: the thin book [insert 0, insert 0, 317, insert 0]: the Book ends with exactly ONE row",
    7: "C2: a 317 alone on an EMPTY library book: on_reset at once, no on_ops; the next packet is delivered whole; stale_cuts 0",
    8: "C5: insert at 0 on a 3-row side: the library book has 3 rows, Book(shift) 4, Book(overwrite) 3",
}

RESET_TEXT = "Market depth data has been RESET. Please empty deep book contents before applying any new entries."
NOSUB_TEXT = "Not subscribed to requested market data."
SIDE_ASK, SIDE_BID = 0, 1
OP_INSERT, OP_UPDATE = 0, 1


class RecSink:
    """A recording `DepthSink`: every call in order, and per symbol one Book per row rule fed by the calls."""

    def __init__(self, D: Any) -> None:
        self.D = D
        self.calls: List[tuple] = []
        self.books: Dict[str, Dict[str, Any]] = {}

    def books_for(self, symbol: str) -> Dict[str, Any]:
        if symbol not in self.books:
            self.books[symbol] = {rule: self.D.Book(symbol, num_rows=20, rule=rule) for rule in self.D.ROW_RULES}
        return self.books[symbol]

    def on_ops(self, symbol: str, ops) -> None:
        ops = list(ops)
        self.calls.append(("ops", symbol, ops))
        for book in self.books_for(symbol).values():
            for op in ops:
                book.apply(op, 0.0)

    def on_reset(self, symbol: str) -> None:
        self.calls.append(("reset", symbol))
        for book in self.books_for(symbol).values():
            book.reset(0.0)

    def on_error(self, symbol, code: int, text: str) -> None:
        self.calls.append(("error", symbol, code, text))

    def on_conn(self, up: bool, code=None, text: str = "") -> None:
        self.calls.append(("conn", up, code, text))

    def since(self, mark: int, symbol: str) -> List[tuple]:
        return [c for c in self.calls[mark:] if len(c) > 1 and c[1] == symbol]


class Harness:
    def __init__(self, lib: Any, D: Any, K: Any) -> None:
        self.lib, self.D, self.K = lib, D, K
        self.ib = lib.IB()
        self.w = self.ib.wrapper
        self.sink = RecSink(D)
        self.prov = K.IbkrDepthProvider(host="127.0.0.1", port=D.IB_PORT_PAPER, client_id=D.IB_CLIENT_ID_DEFAULT,
                                        ib_factory=lambda: self.ib)
        self.prov._sink = self.sink
        self.prov._ib = self.ib
        self.prov._hook(self.ib)
        self._req = 9000

    def ticker(self, symbol: str, con_id: int) -> Tuple[int, Any, Any]:
        contract = self.lib.Stock(symbol, "SMART", "USD")
        contract.conId = con_id
        req = self._req
        self._req += 1
        self.w.startTicker(req, contract, "mktDepth")
        ticker = self.w.reqId2Ticker[req]
        self.prov._wanted[symbol] = 20
        self.prov._adopt(symbol, contract, ticker)
        return req, contract, ticker

    def packet(self, *steps: Callable[[], None]) -> None:
        arrived = getattr(self.w, "tcpDataArrived", None)
        processed = getattr(self.w, "tcpDataProcessed", None)
        if arrived is not None:
            arrived()
        for step in steps:
            step()
        if processed is not None:
            processed()

    def l2(self, req: int, pos: int, mm: str, op: int, side: int, price: float, size: float) -> Callable[[], None]:
        return lambda: self.w.updateMktDepthL2(req, pos, mm, op, side, price, size, True)

    def err(self, req: int, code: int, text: str) -> Callable[[], None]:
        def _send() -> None:
            params = list(inspect.signature(self.w.error).parameters)
            if "errorCode" in params and "errorString" in params:
                kw: Dict[str, Any] = {"reqId": req, "errorCode": code, "errorString": text}
                if "errorTime" in params:
                    kw["errorTime"] = 0
                if "advancedOrderRejectJson" in params:
                    kw["advancedOrderRejectJson"] = ""
                self.w.error(**kw)
            else:
                try:
                    self.w.error(req, code, text, "")
                except TypeError:
                    self.w.error(req, 0, code, text, "")
        return _send


def a1(h: Harness) -> Tuple[bool, str]:
    D = h.D
    req, _c, _t = h.ticker("PRBA", 1001)
    mark = len(h.sink.calls)
    h.packet(h.l2(req, 0, "NSDQ", OP_INSERT, SIDE_BID, 10.0, 500), h.l2(req, 0, "ARCA", OP_INSERT, SIDE_ASK, 10.02, 300))
    got = h.sink.since(mark, "PRBA")
    want = [("ops", "PRBA", [D.DepthOp(0, OP_INSERT, SIDE_BID, 10.0, 500, "NSDQ"),
                             D.DepthOp(0, OP_INSERT, SIDE_ASK, 10.02, 300, "ARCA")])]
    return got == want, "sink saw %r" % (got,)


def a2(h: Harness) -> Tuple[bool, str]:
    req, _c, ticker = h.ticker("PRBB", 1002)
    h.packet(h.l2(req, 0, "NSDQ", OP_INSERT, SIDE_BID, 10.0, 500), h.l2(req, 1, "NSDQ", OP_INSERT, SIDE_BID, 9.99, 500))
    before = len(ticker.domTicks)
    h.packet()
    after = len(ticker.domTicks)
    return before == 2 and after == 0, "domTicks %d in its packet, %d after the next packet" % (before, after)


def a3(h: Harness) -> Tuple[bool, str]:
    req, contract, _t = h.ticker("PRBC", 1003)
    seen: List[tuple] = []

    def slot(*args: Any) -> None:
        seen.append(args)

    h.ib.errorEvent += slot
    mark = len(h.sink.calls)
    try:
        h.packet(h.err(req, 354, NOSUB_TEXT))
    finally:
        h.ib.errorEvent -= slot
    mine = [a for a in seen if a and a[0] == req]
    ok_shape = len(mine) == 1 and len(mine[0]) == 4 and mine[0][1] == 354 and NOSUB_TEXT in str(mine[0][2])
    ok_contract = ok_shape and (mine[0][3] is contract or mine[0][3] == contract)
    errs = [c for c in h.sink.since(mark, "PRBC") if c[0] == "error"]
    ok_sink = len(errs) == 1 and errs[0][2] == 354
    return ok_shape and ok_contract and ok_sink, "errorEvent args %r; sink errors %r" % (mine, errs)


def a4(h: Harness) -> Tuple[bool, str]:
    lib = h.lib
    ibmod = importlib.import_module("ib_async.ib")
    has_none = getattr(lib, "StartupFetchNONE", None) is not None or getattr(ibmod, "StartupFetchNONE", None) is not None
    lookup = h.K._startup_fetch_none() is not None
    has_stock = hasattr(lib, "Stock")
    params = inspect.signature(lib.IB.connectAsync).parameters
    has_kw = "readonly" in params and "fetchFields" in params
    has_ex = hasattr(lib.IB, "reqMktDepthExchangesAsync")
    stock = h.K._default_contract_factory("AAPL")
    stock_ok = (getattr(stock, "symbol", None), getattr(stock, "exchange", None), getattr(stock, "currency", None)) == ("AAPL", "SMART", "USD")
    ok = has_none and lookup and has_stock and has_kw and has_ex and stock_ok
    return ok, ("StartupFetchNONE=%s provider_lookup=%s Stock=%s connectAsync(readonly,fetchFields)=%s "
                "reqMktDepthExchangesAsync=%s Stock(AAPL,SMART,USD)=%s" % (has_none, lookup, has_stock, has_kw, has_ex, stock_ok))


def a5(h: Harness) -> Tuple[bool, str]:
    D = h.D
    req, _c, ticker = h.ticker("PRBD", 1005)
    h.packet(*[h.l2(req, i, "NSDQ", OP_INSERT, SIDE_BID, px, 500) for i, px in enumerate((10.0, 9.99, 9.98))])
    at_err: List[int] = []

    def slot(*args: Any) -> None:
        if args and args[0] == req and args[1] == D.IB_RESET_CODE:
            at_err.append(len(ticker.domTicks))

    h.ib.errorEvent += slot
    mark = len(h.sink.calls)
    try:
        h.packet(h.l2(req, 1, "NSDQ", OP_UPDATE, SIDE_BID, 9.99, 900), h.err(req, D.IB_RESET_CODE, RESET_TEXT),
                 h.l2(req, 0, "NSDQ", OP_INSERT, SIDE_BID, 20.0, 300))
    finally:
        h.ib.errorEvent -= slot
    got = h.sink.since(mark, "PRBD")
    kinds = [c[0] for c in got]
    ops = [c[2] for c in got if c[0] == "ops"]
    book = h.sink.books_for("PRBD")[D.ROW_RULE_SHIFT]
    ok = (at_err == [4] and kinds == ["error", "reset", "ops"] and ops == [[D.DepthOp(0, OP_INSERT, SIDE_BID, 20.0, 300, "NSDQ")]]
          and [(r.price, r.size) for r in book.bids] == [(20.0, 300)] and not book.asks and book.anomalies == 0)
    return ok, "domTicks at the error %r; calls %r; bids %r; anomalies %d" % (at_err, kinds, list(book.bids), book.anomalies)


def a6(h: Harness) -> Tuple[bool, str]:
    D = h.D
    req, _c, _t = h.ticker("PRBE", 1006)
    h.packet(h.l2(req, 0, "NSDQ", OP_INSERT, SIDE_BID, 10.0, 100), h.l2(req, 0, "NSDQ", OP_INSERT, SIDE_BID, 10.01, 200),
             h.err(req, D.IB_RESET_CODE, RESET_TEXT), h.l2(req, 0, "NSDQ", OP_INSERT, SIDE_BID, 30.0, 300))
    book = h.sink.books_for("PRBE")[D.ROW_RULE_SHIFT]
    rows = [(r.price, r.size) for r in book.bids]
    return rows == [(30.0, 300)] and book.anomalies == 0, "bids %r; anomalies %d" % (rows, book.anomalies)


def a7(h: Harness) -> Tuple[bool, str]:
    D = h.D
    req, _c, _t = h.ticker("PRBF", 1007)
    mark = len(h.sink.calls)
    h.packet(h.err(req, D.IB_RESET_CODE, RESET_TEXT))
    first = [c[0] for c in h.sink.since(mark, "PRBF")]
    mark2 = len(h.sink.calls)
    h.packet(h.l2(req, 0, "NSDQ", OP_INSERT, SIDE_BID, 11.0, 100), h.l2(req, 0, "NSDQ", OP_INSERT, SIDE_ASK, 11.05, 100))
    second = h.sink.since(mark2, "PRBF")
    stale = h.prov.info()["stale_cuts"]
    ok = (first == ["reset", "error"] and len(second) == 1 and second[0][0] == "ops" and len(second[0][2]) == 2 and stale == 0)
    return ok, "first packet %r; second packet %r; stale_cuts %d" % (first, second, stale)


def a8(h: Harness) -> Tuple[bool, str]:
    D = h.D
    req, _c, ticker = h.ticker("PRBG", 1008)
    h.packet(*[h.l2(req, i, "NSDQ", OP_INSERT, SIDE_BID, px, 500) for i, px in enumerate((10.0, 9.99, 9.98))])
    h.packet(h.l2(req, 0, "ARCA", OP_INSERT, SIDE_BID, 10.01, 100))
    lib_rows = len(ticker.domBids)
    books = h.sink.books_for("PRBG")
    shift_rows, over_rows = len(books[D.ROW_RULE_SHIFT].bids), len(books[D.ROW_RULE_OVERWRITE].bids)
    ok = lib_rows == 3 and shift_rows == 4 and over_rows == 3
    return ok, "library %d rows; Book(shift) %d; Book(overwrite) %d" % (lib_rows, shift_rows, over_rows)


CHECKS: Dict[int, Callable[[Harness], Tuple[bool, str]]] = {1: a1, 2: a2, 3: a3, 4: a4, 5: a5, 6: a6, 7: a7, 8: a8}


def main() -> int:
    logging.getLogger("ib_async").setLevel(logging.CRITICAL)
    try:
        lib = importlib.import_module("ib_async")
        from orderflow import depth as D
        from orderflow import depth_ibkr as K
    except Exception as exc:   # noqa: BLE001
        for n in sorted(ASSUMPTIONS):
            print("FAIL %d %s -- cannot load: %s: %s" % (n, ASSUMPTIONS[n], type(exc).__name__, exc))
        return 1
    print("ib_async %s · python %s" % (getattr(lib, "__version__", "?"), sys.version.split()[0]))
    h = Harness(lib, D, K)
    failed = 0
    for n in sorted(ASSUMPTIONS):
        try:
            ok, detail = CHECKS[n](h)
        except Exception as exc:   # noqa: BLE001
            ok, detail = False, "raised %s: %s" % (type(exc).__name__, exc)
        failed += 0 if ok else 1
        print("%s %d %s -- %s" % ("PASS" if ok else "FAIL", n, ASSUMPTIONS[n], detail))
    cb = h.prov.info()["callback_errors"]
    if cb:
        print("NOTE the provider counted %d callback errors: %s" % (cb, h.prov.info().get("last_callback_error")))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
