"""IBKR market depth provider — the ONLY file that names the `ib_async` library (build spec 3.5, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please".

🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book). Ajay chose it anyway.
DISPLAY ONLY · UNMEASURED (no study says the book predicts price) · READ-ONLY (this client asks for depth rows and
nothing else; it sends no trading instruction of any kind).

What it does: connects to the IB Gateway on this Mac, asks for SmartDepth rows for up to N symbols, and hands the RAW
row operations (`ticker.domTicks`) to the depth manager through the `DepthSink` interface of `orderflow.depth`. The
library's own dict book (`domBids` / `domAsks`) is never read: it overwrites on insert instead of shifting (X5).

The library is imported lazily, inside the two default factories, through `importlib` — this module imports cleanly
on Python 3.9 without it (the host test venv). Tests inject a hand-written fake IB object.

The 317 cut (critique C2): the real library fires `errorEvent` for an IBKR 317 ("Market depth data has been RESET")
in the MIDDLE of a packet, after it has already queued its own synthetic deletes into `domTicks`. This provider
remembers how many ticks were queued at that moment and, when the packet ends, hands the manager one `on_reset` plus
only the ops that came AFTER the reset. The manager's 317 verdict is words only.
"""
from __future__ import annotations

import asyncio
import importlib
import sys
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

from . import depth as D

_UNKNOWN_CONTRACT_TEXT = "No security definition has been found for the request."   # IBKR's own words for 200 (X8)
_UNKNOWN_CONTRACT_CODE = 200
_ERR_TEXT_MAX = 200


def _default_ib_factory() -> Any:
    """A real `ib_async.IB()`. The library is loaded here and in `_default_contract_factory` only."""
    lib = importlib.import_module("ib_async")
    return lib.IB()


def _default_contract_factory(symbol: str) -> Any:
    """`Stock(symbol, "SMART", "USD")` from the real library."""
    lib = importlib.import_module("ib_async")
    return lib.Stock(symbol, "SMART", "USD")


def _startup_fetch_none() -> Any:
    """The library's `StartupFetchNONE` when the library is ALREADY loaded and has it, else None.

    No import happens here: it only reads `sys.modules`. Note `StartupFetch(0)` is FALSY, so the test is `is not None`.
    """
    for name in ("ib_async", "ib_async.ib"):
        mod = sys.modules.get(name)
        if mod is None:
            continue
        val = getattr(mod, "StartupFetchNONE", None)
        if val is not None:
            return val
    return None


def _err_words(exc: BaseException) -> str:
    return type(exc).__name__ + ": " + str(exc)[:_ERR_TEXT_MAX]


class IbkrDepthProvider(D.DepthProvider):
    """Depth rows from IB Gateway through `ib_async`. See the module docstring."""

    name = D.PROVIDER_IBKR
    fake = False

    def __init__(self, *, host: str, port: int, client_id: int,
                 ib_factory: Optional[Callable[[], Any]] = None,
                 contract_factory: Optional[Callable[[str], Any]] = None,
                 sleep=asyncio.sleep, clock=time.monotonic) -> None:
        self._host = str(host)
        self._port = int(port)
        self._client_id = int(client_id)
        self._ib_factory = ib_factory or _default_ib_factory
        self._contract_factory = contract_factory or _default_contract_factory
        self._sleep = sleep
        self._clock = clock

        self._sink: Optional[D.DepthSink] = None
        self._ib: Any = None
        self._wanted: "OrderedDict[str, int]" = OrderedDict()   # symbol -> num_rows, in the order the manager gave them
        self._contracts: Dict[str, Any] = {}                    # symbol -> qualified contract (this connection)
        self._tickers: Dict[str, Any] = {}                      # symbol -> depth ticker (this connection)
        self._cut: Dict[str, int] = {}                          # symbol -> len(domTicks) at the LAST 317 of this packet
        self._inflight: Set[str] = set()

        self._stopping = False
        self._stop_ev: Optional[asyncio.Event] = None
        self._disc: Optional[asyncio.Event] = None
        self._up_at: Optional[float] = None                     # injected clock at the last successful connect
        self._last_req: Optional[float] = None                  # injected clock slot of the last outbound request

        self._turns = 0
        self._reconnects = 0
        self._loop_errors = 0
        self._callback_errors = 0
        self._stale_cuts = 0
        self._resets = 0
        self._last_connect_error: Optional[str] = None
        self._last_callback_error: Optional[str] = None
        self._connected_since: Optional[str] = None
        self._depth_exchanges: List[str] = []

    # ------------------------------------------------------------------ the provider interface

    async def run(self, sink: D.DepthSink) -> None:
        """Connect, re-request the wanted symbols, wait for the disconnect, back off, repeat — until `stop()`.

        Every turn sits in `try / except Exception` (critique C9b): no exception class ends this loop.
        `asyncio.CancelledError` is NOT caught.
        """
        self._sink = sink
        self._stop_ev = asyncio.Event()
        if self._stopping:
            self._stop_ev.set()
        i = 0
        try:
            while not self._stopping:
                self._up_at = None
                try:
                    await self._one_turn()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:   # noqa: BLE001 — C9b: any class, counted, the loop goes on
                    self._loop_errors += 1
                    self._last_connect_error = _err_words(exc)
                    self._teardown()
                    self._send_conn(False, None, type(exc).__name__)
                self._teardown()
                if self._stopping:
                    break
                if self._up_at is not None and self._clock() - self._up_at >= D.RECONNECT_STABLE_S:
                    i = 0
                backoff = D.RECONNECT_BACKOFF_S
                await self._nap(backoff[min(i, len(backoff) - 1)])
                i += 1
        finally:
            self._teardown()

    async def stop(self) -> None:
        """Ends `run()` and disconnects from the Gateway."""
        self._stopping = True
        if self._stop_ev is not None:
            self._stop_ev.set()
        if self._disc is not None:
            self._disc.set()
        self._teardown()

    async def subscribe(self, symbol: str, num_rows: int, ref_price: Optional[float] = None) -> None:
        """Remember the symbol (re-requested on every reconnect) and, when connected, ask for its depth now."""
        self._wanted.pop(symbol, None)
        self._wanted[symbol] = int(num_rows)
        if self._is_up():
            await self._request(symbol, int(num_rows))

    async def unsubscribe(self, symbol: str) -> None:
        """Forget the symbol; cancel its depth with the SAME `isSmartDepth` flag (X3). The ticker and any cut go first."""
        self._wanted.pop(symbol, None)
        self._cut.pop(symbol, None)
        self._inflight.discard(symbol)
        ticker = self._tickers.pop(symbol, None)
        contract = self._contracts.pop(symbol, None)
        ib = self._ib
        if ticker is None or contract is None or ib is None or not self._is_up():
            return
        await self._pace()
        if ib is self._ib:
            ib.cancelMktDepth(contract, isSmartDepth=True)

    def info(self) -> dict:
        return {
            "host": self._host,
            "port": self._port,
            "client_id": self._client_id,
            "connected_since": self._connected_since,
            "reconnects": self._reconnects,
            "loop_errors": self._loop_errors,
            "callback_errors": self._callback_errors,
            "stale_cuts": self._stale_cuts,
            "resets": self._resets,
            "last_connect_error": self._last_connect_error,
            "last_callback_error": self._last_callback_error,
            "depth_exchanges": list(self._depth_exchanges),
        }

    # ------------------------------------------------------------------ one connection

    async def _one_turn(self) -> None:
        self._turns += 1
        if self._turns > 1:
            self._reconnects += 1
        self._disc = asyncio.Event()
        if self._stopping:
            return
        ib = self._ib_factory()
        self._ib = ib
        self._hook(ib)
        extra: Dict[str, Any] = {}
        fetch_none = _startup_fetch_none()
        if fetch_none is not None:
            extra["fetchFields"] = fetch_none
        await ib.connectAsync(self._host, self._port, clientId=self._client_id,
                              timeout=D.IB_CONNECT_TIMEOUT_S, readonly=True, **extra)
        if self._stopping or ib is not self._ib:
            return
        self._up_at = self._clock()
        self._connected_since = D.et_stamp(time.time())
        self._last_connect_error = None
        self._send_conn(True)
        for symbol, rows in list(self._wanted.items()):
            if not self._is_up() or ib is not self._ib:
                break
            await self._request(symbol, rows)
        await self._load_depth_exchanges(ib)
        if not self._disc.is_set() and not self._stopping:
            await self._disc.wait()

    async def _load_depth_exchanges(self, ib: Any) -> None:
        """Once per connection, best effort, diagnostic only: where HIS subscriptions give depth (X12, C7)."""
        try:
            await self._pace()
            descs = await ib.reqMktDepthExchangesAsync()
            codes: List[str] = []
            for desc in descs or []:
                code = getattr(desc, "exchange", None)
                if isinstance(code, str) and code and code not in codes:
                    codes.append(code)
            self._depth_exchanges = codes
        except asyncio.CancelledError:
            raise
        except Exception:   # noqa: BLE001 — best effort; no state is derived from it
            pass

    async def _request(self, symbol: str, rows: int) -> None:
        """Qualify the contract, then ask for SmartDepth rows. An unknown contract -> on_error(200), no depth request."""
        if symbol in self._tickers or symbol in self._inflight:
            return
        ib = self._ib
        if ib is None:
            return
        self._inflight.add(symbol)
        try:
            contract = self._contract_factory(symbol)
            await self._pace()
            got = await ib.qualifyContractsAsync(contract)
            qualified = got[0] if got else None
            if isinstance(qualified, (list, tuple)):
                qualified = None   # ambiguous answer: treated as unknown
            if ib is not self._ib or symbol not in self._wanted:
                return
            if qualified is None:
                if self._sink is not None:
                    self._sink.on_error(symbol, _UNKNOWN_CONTRACT_CODE, _UNKNOWN_CONTRACT_TEXT)
                return
            await self._pace()
            if ib is not self._ib or symbol not in self._wanted:
                return
            ticker = ib.reqMktDepth(qualified, numRows=rows, isSmartDepth=True)
            self._adopt(symbol, qualified, ticker)
        finally:
            self._inflight.discard(symbol)

    def _adopt(self, symbol: str, contract: Any, ticker: Any) -> None:
        """Book-keeping for one live depth request (also used by the library probe)."""
        self._contracts[symbol] = contract
        self._tickers[symbol] = ticker
        self._cut.pop(symbol, None)

    def _hook(self, ib: Any) -> None:
        ib.errorEvent += self._on_error
        ib.pendingTickersEvent += self._on_pending
        ib.disconnectedEvent += self._on_disconnected

    def _unhook(self, ib: Any) -> None:
        for undo in (self._unhook_error, self._unhook_pending, self._unhook_disconnected):
            try:
                undo(ib)
            except Exception:   # noqa: BLE001 — a slot that was never hooked
                pass

    def _unhook_error(self, ib: Any) -> None:
        ib.errorEvent -= self._on_error

    def _unhook_pending(self, ib: Any) -> None:
        ib.pendingTickersEvent -= self._on_pending

    def _unhook_disconnected(self, ib: Any) -> None:
        ib.disconnectedEvent -= self._on_disconnected

    def _teardown(self) -> None:
        """Drop this connection's state; unhook BEFORE disconnecting so our own disconnect sends no event to us."""
        self._cut.clear()
        self._tickers.clear()
        self._contracts.clear()
        self._inflight.clear()
        self._connected_since = None
        ib = self._ib
        self._ib = None
        if ib is None:
            return
        self._unhook(ib)
        try:
            if ib.isConnected():
                ib.disconnect()
        except Exception:   # noqa: BLE001 — a half-dead socket
            pass

    def _is_up(self) -> bool:
        ib = self._ib
        if ib is None or self._up_at is None:
            return False
        try:
            return bool(ib.isConnected())
        except Exception:   # noqa: BLE001
            return False

    async def _pace(self) -> None:
        """Space outbound requests at least 1 / IB_MAX_REQ_PER_S apart (the slot is reserved before the await)."""
        gap = 1.0 / D.IB_MAX_REQ_PER_S
        now = self._clock()
        slot = now if self._last_req is None else max(now, self._last_req + gap)
        self._last_req = slot
        if slot > now:
            await self._sleep(slot - now)

    async def _nap(self, seconds: float) -> None:
        """The backoff sleep, cut short by `stop()`."""
        if self._stop_ev is None:
            await self._sleep(seconds)
            return
        sleeper = asyncio.ensure_future(self._sleep(seconds))
        stopper = asyncio.ensure_future(self._stop_ev.wait())
        try:
            await asyncio.wait({sleeper, stopper}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for fut in (sleeper, stopper):
                if not fut.done():
                    fut.cancel()

    def _send_conn(self, up: bool, code: Optional[int] = None, text: str = "") -> None:
        sink = self._sink
        if sink is None:
            return
        try:
            sink.on_conn(up, code, text)
        except Exception as exc:   # noqa: BLE001 — the loop must survive a sink failure (C9b)
            self._callback_errors += 1
            self._last_callback_error = _err_words(exc)

    # ------------------------------------------------------------------ library callbacks (never raise)

    def _symbol_for(self, contract: Any) -> Optional[str]:
        """The symbol whose contract matches; else the contract's own symbol (a late answer); else None."""
        if contract is None:
            return None
        for symbol, mine in self._contracts.items():
            if mine is contract:
                return symbol
        con_id = getattr(contract, "conId", 0) or 0
        if con_id:
            for symbol, mine in self._contracts.items():
                if (getattr(mine, "conId", 0) or 0) == con_id:
                    return symbol
        name = getattr(contract, "symbol", None)
        if isinstance(name, str) and name.strip():
            return name.strip().upper()
        return None

    def _on_error(self, reqId: Any, errorCode: Any, errorString: Any, contract: Any = None) -> None:
        """`errorEvent` slot `(reqId, errorCode, errorString, contract)` (X4). Forwards raw; owns the 317 cut (C2)."""
        try:
            code = int(errorCode)
            text = "" if errorString is None else str(errorString)
            symbol = self._symbol_for(contract)
            if code == D.IB_RESET_CODE:
                self._resets += 1
            if code == D.IB_RESET_CODE and symbol is not None and symbol in self._tickers:
                n = len(self._tickers[symbol].domTicks)
                if n == 0:
                    self._sink.on_reset(symbol)      # nothing is queued in this packet: reset now
                else:
                    self._cut[symbol] = n            # everything queued so far (older ops + the library's own deletes) is pre-reset
            self._sink.on_error(symbol, code, text)
        except Exception as exc:   # noqa: BLE001 — a bad message must not kill the library's event dispatch
            self._callback_errors += 1
            self._last_callback_error = _err_words(exc)

    def _on_pending(self, tickers: Sequence[Any]) -> None:
        """`pendingTickersEvent` slot: ONE `on_ops` batch per ticker of ours per packet, after the 317 cut."""
        try:
            pending = list(tickers)
        except Exception as exc:   # noqa: BLE001
            self._callback_errors += 1
            self._last_callback_error = _err_words(exc)
            return
        for ticker in pending:
            try:
                symbol = None
                for name, mine in self._tickers.items():
                    if mine is ticker:
                        symbol = name
                        break
                if symbol is None:
                    continue
                ticks = list(ticker.domTicks)
                cut = self._cut.pop(symbol, None)
                if cut is not None:
                    self._sink.on_reset(symbol)
                    if cut <= len(ticks):
                        ticks = ticks[cut:]          # drop the pre-reset ops and the library's synthetic deletes
                    else:
                        self._stale_cuts += 1        # a cut from an older packet: deliver everything (cannot happen per X11; counted, never trusted)
                if ticks:
                    self._sink.on_ops(symbol, [D.DepthOp(t.position, t.operation, t.side, t.price, t.size, t.marketMaker or "") for t in ticks])
            except Exception as exc:   # noqa: BLE001 — one bad ticker must not stop the others
                self._callback_errors += 1
                self._last_callback_error = _err_words(exc)

    def _on_disconnected(self) -> None:
        """`disconnectedEvent` slot: every pending cut is dropped, the manager hears `on_conn(False)`, the turn ends."""
        try:
            self._cut.clear()
            self._send_conn(False)
        except Exception as exc:   # noqa: BLE001
            self._callback_errors += 1
            self._last_callback_error = _err_words(exc)
        finally:
            if self._disc is not None:
                self._disc.set()
