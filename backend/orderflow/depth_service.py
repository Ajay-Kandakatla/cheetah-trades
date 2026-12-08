"""📖 IBKR live order book — the depth service: the manager, the app, the entry point (2026-11-29).

Ajay, verbatim: "Let's do IBKR with API please"
🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book) — Ajay chose it anyway.
DISPLAY ONLY: nothing rings, gates, sorts or sizes on depth. UNMEASURED: no study says the book predicts price.
READ-ONLY: this process never places, changes or cancels an order.

A separate long-lived process (compose service `depth`, its own image), NEVER inside the api event loop. It owns
the provider (fake feed or IB Gateway), keeps up to N books (LRU), computes the per-second numbers and the heat
ring, and answers plain JSON on the compose network (http://depth:8010). No SSE here; the api throttles.

Spec sections 3.6 / 3.7. The critique fixes this file carries:
- C1  one per-symbol `rev`; `_refresh` is the ONLY place a state is computed and the ONLY caller of `_bump`;
      GET /book answers 204 only when `if_rev` equals the current `rev`.
- C2  `on_reset` owns book resets; an IBKR 317 error alone is words only.
- C5  a shadow book on the other row rule; row checks and the trim once a second; `sanity_note`; a failed check
      NEVER re-subscribes.
- C9a the previous snapshot is dropped on every reset, re-subscribe, down period and missed second.
- C9b both tasks supervised and restarted on the backoff; provider actions scheduled, never awaited in a callback.
- C9c `load` = ops per second and the 1 Hz loop's own lag.

🧱 Order Flow tab (spec orderflow_tab §3.2, WP-A, 2026-12-07). Ajay, verbatim: "create a new tab for order flow for
strategy to pick stock give me the top list of 5 based on most monstrous order book". His calls 12-07: Q1 yes (ONE
rank, 🧱 tab only), Q4 👀 Watch names only, Q6 = (a) the sampler NEVER takes a slot his 📖 books hold, Q7 it samples
only while the tab holds a lease, Q9 not answered (nothing stored). 🔴 OUTSIDE Gajjala. UNMEASURED.
- every active name has a role: "book" (his ⤢ open) or "sampler" (the tab's rotation). An interactive subscribe on a
  sampler name promotes it and keeps its ring; an interactive subscribe evicts sampler names first (never into the
  evicted map, `evicted: None`), then the LRU over book names.
- `_sampler_loop` is supervised like the provider and the ticker, one step a second, NEVER from `tick_second` (G10).
- `POST /rank` sets the lease, replaces the universe and answers `depth_rank.rank_payload`.

📖 Book lean (spec booklean §3.3, 2026-12-08). Ajay 2026-12-08 ~14:50 ET (relayed, unconfirmed — gate G0): "reg the
order flow can you implement a bullish vs bearish signal realtime sec on sec calculation based on ask vs spread."
🔴 OUTSIDE Gajjala. DISPLAY ONLY. UNMEASURED. One reading a second on his book only, appended
beside `col_seq += 1` (so every cell moves `rev`); the 🧱 sampler's names never get one; nothing stored.
"""
from __future__ import annotations

import asyncio
import collections
import contextlib
import json
import math
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import Response

from orderflow import depth as D
from orderflow import depth_rank as R

EVICTED_KEEP = 20          # names remembered in the evicted map (spec 3.6)
DROPPED_KEEP = 20          # names remembered in the dropped map (spec 3.6)
SKIP_AHEAD_S = 5.0         # the 1 Hz loop skips ahead instead of bursting once it is this far behind (spec 3.6)
ERR_CHARS = 200            # characters of an exception's text kept in last_error (spec 3.5 / 3.6)

_CONN_SOFT = (D.STATE_PACING, D.STATE_COMPETING, D.STATE_UPSTREAM_DOWN)     # cleared by the first applied op
_CONN_HARD = (D.STATE_NOT_CONNECTED, D.STATE_CLIENT_ID)                      # cleared only by on_conn(True)
_SYM_VERDICTS = (D.STATE_HALTED, D.STATE_ERROR)


def _err_text(ex: BaseException) -> str:
    return f"{type(ex).__name__}: {str(ex)[:ERR_CHARS]}"


class _Sym:
    """Everything the manager holds for one active symbol."""

    def __init__(self, symbol: str, num_rows: int, rule: str, shadow_rule: str, now: float,
                 ref_price: Optional[float], role: str = R.ROLE_BOOK) -> None:
        self.symbol = symbol
        self.role = role                            # "book" (his ⤢) | "sampler" (the 🧱 tab's rotation)
        self.book = D.Book(symbol, num_rows, rule)
        self.shadow = D.Book(symbol, num_rows, shadow_rule)
        self.ring: collections.deque = collections.deque(maxlen=D.HISTORY_MAX_S)
        self.lean: collections.deque = collections.deque(maxlen=D.BOOK_LEAN_STRIP_S)     # 📖 Book lean, his book only
        self.col_seq = 0
        self.agg: Optional[dict] = None
        self.prev: Optional[Tuple[int, List[dict], List[dict]]] = None
        self.last_t: Optional[int] = None
        self.verdict: Optional[str] = None          # halted | error (symbol scope)
        self.ib_text: Optional[str] = None
        self.nosub_at: Optional[float] = None       # time of the last no-permission message
        self.nosub_text: Optional[str] = None
        self.venues_note: Optional[str] = None
        self.sane_now = True
        self.rev = ""
        self.sig: Optional[tuple] = None
        self.state = D.STATE_WAITING
        self.text: Optional[str] = None
        self.shown_ib: Optional[str] = None
        self.sanity_note: Optional[str] = None
        self.since = now
        self.last_read: Optional[float] = None
        self.ref_price = ref_price
        self.resync_at: Optional[float] = None      # monotonic time of the last automatic re-subscribe

    def empty(self) -> bool:
        return not self.book.bids and not self.book.asks

    def reset(self, now: float) -> None:
        self.book.reset(now)
        self.shadow.reset(now)
        self.prev = None
        self.sane_now = True


def _price_sizes(levels: List[dict]) -> List[Tuple[float, float]]:
    return [(lv["price"], lv["size"]) for lv in levels]


class DepthManager(D.DepthSink):
    def __init__(self, provider: D.DepthProvider, *, max_symbols: int, num_rows: int,
                 row_rule: str = D.ROW_RULE_DEFAULT, clock: Callable[[], float] = time.time,
                 mono: Callable[[], float] = time.monotonic, sleep=asyncio.sleep,
                 provider_problem: Optional[str] = None) -> None:
        self.provider = provider
        self.max_symbols = max(1, int(max_symbols))
        self.num_rows = int(num_rows)
        self.row_rule = row_rule if row_rule in D.ROW_RULES else D.ROW_RULE_DEFAULT
        self.shadow_rule = D.ROW_RULE_OVERWRITE if self.row_rule == D.ROW_RULE_SHIFT else D.ROW_RULE_SHIFT
        self.problem = provider_problem
        self._clock = clock
        self._mono = mono
        self._sleep = sleep
        self._t0 = mono()

        self._boot = os.urandom(4).hex()
        self._n = 0

        self._active: "collections.OrderedDict[str, _Sym]" = collections.OrderedDict()
        self._evicted: "collections.OrderedDict[str, str]" = collections.OrderedDict()       # symbol -> rev
        self._dropped: "collections.OrderedDict[str, dict]" = collections.OrderedDict()      # symbol -> payload

        self._conn: Optional[str] = None            # None (no attempt answered yet) | "up" | "down"
        self._hard: Optional[str] = None            # not_connected | client_id, until on_conn(True)
        self._conn_verdict: Optional[str] = None    # pacing | competing | upstream_down
        self._conn_ib: Optional[str] = None

        self._extra: Dict[str, Any] = {"late_errors": 0, "last_note": None, "last_conn_error": None}
        self._sanity: Dict[str, Any] = {
            "row_rule": self.row_rule, "shift_violations": 0, "overwrite_violations": 0, "diverged_s": 0,
            "max_rows": 0, "overflow": 0, "anomalies": 0, "last_at_et": None,
        }
        self._anomalies_gone = 0
        self._tasks: Dict[str, Any] = {"restarts": 0, "tick_errors": 0, "action_errors": 0, "last_error": None}
        self._load: Dict[str, Any] = {"ops_per_s": 0, "loop_lag_ms": 0, "loop_lag_ms_max": 0}
        self._ops = 0
        self._lags: collections.deque = collections.deque(maxlen=D.LAG_WINDOW_S)

        self._started = False
        self._stopping = False
        self._sup: Dict[str, "asyncio.Task"] = {}
        self._actions: set = set()
        self._deferred: List[Tuple[Callable, tuple]] = []
        self._lock: Optional[Tuple[Any, asyncio.Lock]] = None

        # 🧱 the rank sampler (spec orderflow_tab §3.2). Memory only: nothing is stored (Q9 not answered).
        self._lease_until = 0.0
        self._universe: List[str] = []
        self._results: Dict[str, dict] = {}         # symbol -> the latest result (any pass)
        self._completed: Optional[Dict[str, dict]] = None    # the frozen results of the latest COMPLETED pass
        self._pass_id = 0
        self._pass_started_at: Optional[float] = None
        self._pass_done_at: Optional[float] = None
        self._last_pass_s: Optional[float] = None

        self._bind_provider()

    # ── provider wiring ────────────────────────────────────────────────────────────────────────────────────────
    def _bind_provider(self) -> None:
        bind = getattr(self.provider, "bind", None)
        if callable(bind):
            bind(self)

    # ── rev ────────────────────────────────────────────────────────────────────────────────────────────────────
    def _mint(self) -> str:
        self._n += 1
        return f"{self._boot}:{self._n}"

    def _bump(self, e: _Sym) -> None:
        e.rev = self._mint()

    def _task_alive(self, name: str) -> bool:
        t = self._sup.get(name)
        return t is not None and not t.done()

    def _conn_state(self) -> Optional[Tuple[str, Optional[str]]]:
        """The state the CONNECTION forces on every symbol (rules 1-3), or None."""
        if self._started and not self._stopping and not self._task_alive("provider"):
            return D.STATE_ERROR, D.TASK_DEAD
        if self._hard is not None:
            return self._hard, None
        if self._conn is None:
            return D.STATE_CONNECTING, None
        if self._conn != "up":
            return D.STATE_NOT_CONNECTED, None
        if self._conn_verdict is not None:
            return self._conn_verdict, None
        return None

    def _refresh(self, symbol: str, now: Optional[float] = None) -> None:
        """The ONLY place a symbol's state is computed and the ONLY caller of `_bump` (C1)."""
        e = self._active.get(symbol)
        if e is None:
            return
        now = self._clock() if now is None else now
        conn = self._conn_state()
        ib = e.ib_text
        if conn is not None:
            state, text = conn
            if state != D.STATE_ERROR or text != D.TASK_DEAD:
                ib = self._conn_ib if self._conn_ib is not None else e.ib_text
        elif e.verdict is not None:
            state, text = e.verdict, None
        elif e.nosub_at is not None and e.empty() and now - e.nosub_at >= D.FIRST_BOOK_WAIT_S:
            state, text = D.STATE_NO_SUBSCRIPTION, None
        elif e.empty():
            state, text = D.STATE_WAITING, None
        else:
            state, text = D.STATE_OK, None
        if text is None:
            text = D.state_words(state, self.max_symbols)
        sanity_note = None if e.sane_now else D.SANITY_NOTE
        sig = (state, text, ib, e.venues_note, sanity_note, e.book.seq, e.col_seq)
        e.state, e.text, e.shown_ib, e.sanity_note = state, text, ib, sanity_note
        if sig != e.sig:
            e.sig = sig
            self._bump(e)

    def _refresh_all(self, now: Optional[float] = None) -> None:
        for sym in list(self._active):
            self._refresh(sym, now)

    # ── payloads ───────────────────────────────────────────────────────────────────────────────────────────────
    def _payload(self, e: _Sym) -> dict:
        return D.book_payload(
            e.symbol, state=e.state, provider=self.provider.name, fake=bool(self.provider.fake), rev=e.rev,
            book=e.book, num_rows=self.num_rows, agg=e.agg,
            lean=D.book_lean_payload(e.lean, self._clock()) if e.role == R.ROLE_BOOK else None,
            col_seq=e.col_seq, venues_note=e.venues_note,
            sanity_note=e.sanity_note, ib_text=e.shown_ib, text=e.text, max_symbols=self.max_symbols)

    def _inactive_payload(self, symbol: str) -> dict:
        if symbol in self._dropped:
            return self._dropped[symbol]
        if symbol in self._evicted:
            return D.book_payload(symbol, state=D.STATE_EVICTED, provider=self.provider.name,
                                  fake=bool(self.provider.fake), rev=self._evicted[symbol],
                                  num_rows=self.num_rows, text=D.limit_words(self.max_symbols),
                                  max_symbols=self.max_symbols)
        return D.book_payload(symbol, state=D.STATE_NOT_SUBSCRIBED, provider=self.provider.name,
                              fake=bool(self.provider.fake), rev=f"{self._boot}:0", num_rows=self.num_rows,
                              max_symbols=self.max_symbols)

    # ── scheduled provider actions (a sink callback never awaits) ──────────────────────────────────────────────
    def _spawn(self, fn: Callable, *args: Any) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self._deferred.append((fn, args))      # called outside a loop (a sync caller): run on the next drain()
            return
        task = loop.create_task(self._guard(fn(*args)))
        self._actions.add(task)
        task.add_done_callback(self._actions.discard)

    async def _guard(self, coro) -> None:
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except Exception as ex:  # noqa: BLE001 — an action must never kill the manager
            self._tasks["action_errors"] += 1
            self._tasks["last_error"] = "action: " + _err_text(ex)

    async def drain(self) -> None:
        """Await every scheduled provider action (tests; production never needs it)."""
        while self._deferred or self._actions:
            while self._deferred:
                fn, args = self._deferred.pop(0)
                self._spawn(fn, *args)
            if self._actions:
                await asyncio.gather(*list(self._actions), return_exceptions=True)

    def _schedule_resync(self, symbol: str) -> bool:
        e = self._active.get(symbol)
        if e is None:
            return False
        m = self._mono()
        if e.resync_at is not None and m - e.resync_at < D.RESYNC_MIN_S:
            return False
        e.resync_at = m
        self._spawn(self._resubscribe, symbol)
        return True

    async def _resubscribe(self, symbol: str) -> None:
        if symbol not in self._active:
            return
        await self.provider.unsubscribe(symbol)
        e = self._active.get(symbol)
        if e is None:
            return
        e.reset(self._clock())
        e.verdict = None
        e.nosub_at = None
        e.nosub_text = None
        e.venues_note = None
        e.ib_text = None
        self._refresh(symbol)
        await self.provider.subscribe(symbol, self.num_rows, e.ref_price)
        self._refresh(symbol)

    async def _unsubscribe_quiet(self, symbol: str) -> None:
        await self.provider.unsubscribe(symbol)

    # ── DepthSink ──────────────────────────────────────────────────────────────────────────────────────────────
    def on_ops(self, symbol: str, ops) -> None:
        sym = D.norm_symbol(symbol)
        e = self._active.get(sym) if sym else None
        if e is None:
            return
        now = self._clock()
        applied = 0
        for op in ops:
            if e.book.apply(op, now):
                applied += 1
            e.shadow.apply(op, now)
        self._ops += applied
        if not applied:
            self._refresh(sym, now)
            return
        e.verdict = None
        if e.nosub_at is not None:
            e.venues_note = e.nosub_text
            e.nosub_at = None
            e.nosub_text = None
        e.ib_text = None
        if self._conn_verdict is not None:
            self._conn_verdict = None
            self._conn_ib = None
            self._refresh_all(now)
        else:
            self._refresh(sym, now)

    def on_reset(self, symbol: str) -> None:
        sym = D.norm_symbol(symbol)
        e = self._active.get(sym) if sym else None
        if e is None:
            return
        now = self._clock()
        e.reset(now)
        self._refresh(sym, now)

    def on_error(self, symbol: Optional[str], code: int, text: str) -> None:
        text = "" if text is None else str(text)
        sym = D.norm_symbol(symbol) if symbol else None
        v = D.classify_ib_error(code, text, has_symbol=sym is not None)
        if v.action == D.ACT_IGNORE:
            return
        now = self._clock()
        ibt = f"IBKR {code}: {text}"
        if v.scope == D.SCOPE_CONN:
            if v.action == D.ACT_NOTE:
                self._extra["last_note"] = text
            elif v.state in _CONN_SOFT:
                self._conn_verdict = v.state
                self._conn_ib = ibt
            elif v.state in _CONN_HARD:
                self._hard = v.state
                self._conn_ib = ibt
            elif v.state == D.STATE_ERROR:
                self._extra["last_conn_error"] = ibt
            if v.action == D.ACT_RESUB_ALL:
                if self._conn_verdict == D.STATE_UPSTREAM_DOWN:
                    self._conn_verdict = None
                    self._conn_ib = None
                for sym in list(self._active):
                    self._schedule_resync(sym)
            self._refresh_all(now)
            return
        e = self._active.get(sym) if sym else None
        if e is None:
            self._extra["late_errors"] += 1
            return
        if v.action == D.ACT_DROP_SYMBOL:
            self._drop(sym, v.state or D.STATE_ERROR, ibt)
            return
        if v.action == D.ACT_NOTE:
            e.venues_note = text
        elif v.state == D.STATE_NO_SUBSCRIPTION:
            if e.empty():
                e.nosub_at = now
                e.nosub_text = text
                e.ib_text = ibt
            else:
                e.venues_note = text            # rows flowing: a partial-permission line never blanks the book
        elif v.state in _SYM_VERDICTS:
            e.verdict = v.state
            e.ib_text = ibt
        else:
            e.ib_text = ibt                     # e.g. 317: words only, the provider resets through on_reset (C2)
        if v.action == D.ACT_RESUB_SYMBOL:
            self._schedule_resync(sym)
        self._refresh(sym, now)

    def on_conn(self, up: bool, code: Optional[int] = None, text: str = "") -> None:
        now = self._clock()
        if up:
            self._conn = "up"
            self._hard = None
            self._conn_verdict = None
            self._conn_ib = None
            for e in self._active.values():
                e.verdict = None
                e.nosub_at = None
                e.nosub_text = None
                e.ib_text = None
                e.prev = None
        else:
            self._conn = "down"
            if code is not None:
                v = D.classify_ib_error(code, text or "")
                if v.state in _CONN_HARD:
                    self._hard = v.state
                    self._conn_ib = f"IBKR {code}: {text}"
            elif text:
                self._extra["last_conn_error"] = text
            for e in self._active.values():
                e.reset(now)
        self._refresh_all(now)

    # ── drop / evict ───────────────────────────────────────────────────────────────────────────────────────────
    def _forget(self, symbol: str) -> Optional[_Sym]:
        e = self._active.pop(symbol, None)
        if e is not None:
            self._anomalies_gone += e.book.anomalies
        return e

    def _drop(self, symbol: str, state: str, ibt: str) -> None:
        e = self._forget(symbol)
        if e is None:
            return
        self._spawn(self._unsubscribe_quiet, symbol)
        if e.role == R.ROLE_SAMPLER:                # 309 / 200 on the sampler: words, skipped for the rest of this pass
            self._record(symbol, e, self._clock(), state=state, text=f"{D.state_words(state, self.max_symbols)} ({ibt})")
            return
        payload = D.book_payload(symbol, state=state, provider=self.provider.name, fake=bool(self.provider.fake),
                                 rev=self._mint(), num_rows=self.num_rows, ib_text=ibt, max_symbols=self.max_symbols)
        self._evicted.pop(symbol, None)
        self._dropped.pop(symbol, None)
        self._dropped[symbol] = payload
        while len(self._dropped) > DROPPED_KEEP:
            self._dropped.popitem(last=False)

    def _subscribe_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock[0] is not loop:
            self._lock = (loop, asyncio.Lock())
        return self._lock[1]

    # ── public API ─────────────────────────────────────────────────────────────────────────────────────────────
    async def subscribe(self, symbol: str, ref_price: Optional[float] = None) -> dict:
        sym = D.norm_symbol(symbol)
        if sym is None:
            raise ValueError("bad symbol")
        if ref_price is not None:
            try:
                ref_price = float(ref_price)
            except (TypeError, ValueError):
                ref_price = None
            if ref_price is not None and (not math.isfinite(ref_price) or ref_price <= 0):
                ref_price = None
        async with self._subscribe_lock():
            now = self._clock()
            if sym in self._active:
                self._active[sym].role = R.ROLE_BOOK        # 🧱 a sampler name he opens is promoted; its ring stays
                self._active.move_to_end(sym)
                self._active[sym].last_read = now
                self._refresh(sym, now)
                return {"ok": True, "symbol": sym, "evicted": None, "notice": None,
                        "book": self._payload(self._active[sym])}
            evicted = None
            while len(self._active) >= self.max_symbols:
                samplers = [k for k, v in self._active.items() if v.role == R.ROLE_SAMPLER]
                if samplers:                                # 🧱 the tab's names go first, silently (never in _evicted)
                    await self.provider.unsubscribe(samplers[0])
                    self._forget(samplers[0])
                    continue
                old = next(iter(self._active))
                await self.provider.unsubscribe(old)        # cancel BEFORE request (IB answers 309 otherwise)
                if self._forget(old) is None:
                    continue
                self._dropped.pop(old, None)
                self._evicted.pop(old, None)
                self._evicted[old] = self._mint()
                while len(self._evicted) > EVICTED_KEEP:
                    self._evicted.popitem(last=False)
                evicted = old
            self._dropped.pop(sym, None)
            self._evicted.pop(sym, None)
            e = _Sym(sym, self.num_rows, self.row_rule, self.shadow_rule, now, ref_price)
            e.last_read = now
            self._active[sym] = e
            self._refresh(sym, now)
            try:
                await self.provider.subscribe(sym, self.num_rows, ref_price)
            except Exception as ex:  # noqa: BLE001 — words in the status, never a 500
                self._tasks["action_errors"] += 1
                self._tasks["last_error"] = "subscribe: " + _err_text(ex)
            self._refresh(sym)
            cur = self._active.get(sym)
            book = self._payload(cur) if cur is not None else self._inactive_payload(sym)
            return {"ok": True, "symbol": sym, "evicted": evicted,
                    "notice": D.limit_words(self.max_symbols) if evicted else None, "book": book}

    def book(self, symbol: str, *, touch: bool = True) -> dict:
        sym = D.norm_symbol(symbol) or str(symbol)
        e = self._active.get(sym)
        if e is None:
            return self._inactive_payload(sym)
        now = self._clock()
        self._refresh(sym, now)
        if touch:
            self._active.move_to_end(sym)
            e.last_read = now
        return self._payload(e)

    async def history(self, symbol: str, since: Optional[float] = None, step: Optional[int] = None) -> dict:
        sym = D.norm_symbol(symbol) or str(symbol)
        e = self._active.get(sym)
        fake = bool(self.provider.fake)
        if e is None:
            state = self._inactive_payload(sym).get("state", D.STATE_NOT_SUBSCRIBED)
            return D.history_payload(sym, state=state, fake=fake, step_s=D.pick_step(0, step), cols=[], col_seq=0,
                                     max_symbols=self.max_symbols)
        self._refresh(sym)
        part = []
        for col in reversed(e.ring):
            if since is not None and col[0] <= since:
                break
            part.append(col)
        part.reverse()
        span = (part[-1][0] - part[0][0] + D.HEAT_STEP_S) if part else 0
        step_s = D.pick_step(span, step)
        cols = await asyncio.to_thread(D.downsample, part, step_s)
        return D.history_payload(sym, state=e.state, fake=fake, step_s=step_s, cols=cols, col_seq=e.col_seq,
                                 max_symbols=self.max_symbols)

    def _status_state(self) -> Tuple[str, Optional[str]]:
        conn = self._conn_state()
        if conn is None:
            return D.STATE_OK, None
        return conn

    def status(self) -> dict:
        self._refresh_all()
        try:
            info = dict(self.provider.info() or {})
        except Exception as ex:  # noqa: BLE001
            info = {"info_error": _err_text(ex)}
        info.update(self._extra)
        state, text = self._status_state()
        if self._hard is not None:
            conn = "down"
        elif self._conn is None:
            conn = "connecting"
        else:
            conn = self._conn
        symbols = [{
            "symbol": e.symbol, "state": e.state, "rev": e.rev, "seq": e.book.seq, "col_seq": e.col_seq,
            "since_et": D.et_stamp(e.since), "last_read_et": D.et_stamp(e.last_read), "role": e.role,
        } for e in self._active.values()]
        sanity = dict(self._sanity)
        tasks = {"provider": "alive" if self._task_alive("provider") else "dead",
                 "ticker": "alive" if self._task_alive("ticker") else "dead",
                 "sampler": "alive" if self._task_alive("sampler") else "dead"}
        tasks.update(self._tasks)
        return D.status_payload(
            provider=self.provider.name, fake=bool(self.provider.fake), conn=conn, state=state,
            max_symbols=self.max_symbols, num_rows=self.num_rows, row_rule=self.row_rule, symbols=symbols,
            evicted=list(self._evicted), sanity=sanity, tasks=tasks, load=dict(self._load), info=info,
            problem=self.problem, uptime_s=round(self._mono() - self._t0, 1), text=text)

    # ── the second ─────────────────────────────────────────────────────────────────────────────────────────────
    def tick_second(self, now: Optional[float] = None) -> None:
        """Trim + row checks + per-second aggregates + one heat column per live symbol (spec 3.6)."""
        now = self._clock() if now is None else now
        t = int(now)
        for sym, e in list(self._active.items()):
            cut = e.book.trim()
            e.shadow.trim()
            self._sanity["overflow"] += cut
            self._refresh(sym, now)
            if e.state != D.STATE_OK or e.empty():
                e.prev = None
                continue
            if e.last_t is not None and t <= e.last_t:
                continue
            bids, asks = e.book.levels(D.SIDE_BID), e.book.levels(D.SIDE_ASK)
            e.sane_now = e.book.sane()
            if not e.sane_now:
                self._sanity[e.book.rule + "_violations"] += 1
                self._sanity["last_at_et"] = D.et_stamp(now)
            if not e.shadow.sane():
                self._sanity[e.shadow.rule + "_violations"] += 1
            if (_price_sizes(e.shadow.levels(D.SIDE_BID)) != _price_sizes(bids)
                    or _price_sizes(e.shadow.levels(D.SIDE_ASK)) != _price_sizes(asks)):
                self._sanity["diverged_s"] += 1
            p = e.prev if e.prev is not None and t - e.prev[0] == D.HEAT_STEP_S else None
            e.agg = D.aggregate(bids, asks, p[1] if p else None, p[2] if p else None)
            e.ring.append(D.heat_column(t, bids, asks, e.book.seq, e.ring[-1] if e.ring else None))
            if e.role == R.ROLE_BOOK:
                e.lean.append(D.book_lean_cell(t, bids, asks))
            e.col_seq += 1
            e.last_t = t
            e.prev = (t, bids, asks)
            self._refresh(sym, now)
        rows = [e.book.max_rows for e in self._active.values()]
        self._sanity["max_rows"] = max([self._sanity["max_rows"]] + rows)
        self._sanity["anomalies"] = self._anomalies_gone + sum(e.book.anomalies for e in self._active.values())
        self._load["ops_per_s"] = self._ops
        self._ops = 0

    async def _tick_loop(self) -> None:
        due = self._mono() + 1
        while not self._stopping:
            await self._sleep(max(0.0, due - self._mono()))
            lag_ms = max(0.0, (self._mono() - due) * 1000.0)
            self._lags.append(lag_ms)
            self._load["loop_lag_ms"] = int(round(lag_ms))
            self._load["loop_lag_ms_max"] = int(round(max(self._lags)))
            try:
                self.tick_second()
            except Exception as ex:  # noqa: BLE001 — the loop goes on
                self._tasks["tick_errors"] += 1
                self._tasks["last_error"] = "ticker: " + _err_text(ex)
            due += 1
            if self._mono() - due > SKIP_AHEAD_S:
                due = self._mono() + 1

    # ── 🧱 the rank sampler (spec orderflow_tab §3.2) ──────────────────────────────────────────────────────────
    def _books(self) -> List[str]:
        return [k for k, v in self._active.items() if v.role == R.ROLE_BOOK]

    def _samplers(self) -> List[str]:
        return [k for k, v in self._active.items() if v.role == R.ROLE_SAMPLER]

    def _leased(self, now: float) -> bool:
        return now <= self._lease_until

    def _stamped(self, sym: str) -> bool:
        r = self._results.get(sym)
        return r is not None and r.get("pass_id") == self._pass_id

    def _pending(self) -> List[str]:
        """Universe names this pass still needs: not one of his books, not stamped in the current pass."""
        books = set(self._books())
        return [s for s in self._universe if s not in books and not self._stamped(s)]

    def _record(self, sym: str, e: _Sym, now: float, *, state: Optional[str] = None,
                text: Optional[str] = None, cols: Optional[List[D.HeatCol]] = None) -> dict:
        st = e.state if state is None else state
        summary = None
        if st == D.STATE_OK:
            summary = R.summarise(list(e.ring) if cols is None else cols, dwell_s=R.RANK_DWELL_S)
        res = R.make_result(sym, summary, pass_id=self._pass_id, sampled_at=now, yours=e.role == R.ROLE_BOOK,
                            state=st, text=text if text is not None else e.text,
                            venues_seen=e.book.venues(), sane=e.book.sane())
        self._results[sym] = res
        return res

    async def _sample_start(self, sym: str) -> bool:
        """One swap in: only into a FREE slot (max - active). A book slot is never taken (Q6 = a)."""
        async with self._subscribe_lock():
            now = self._clock()
            if sym in self._active or len(self._active) >= self.max_symbols or not self._leased(now):
                return False
            e = _Sym(sym, self.num_rows, self.row_rule, self.shadow_rule, now, None, role=R.ROLE_SAMPLER)
            self._active[sym] = e
            self._refresh(sym, now)
            try:
                await self.provider.subscribe(sym, self.num_rows, None)
            except Exception as ex:  # noqa: BLE001 — words on the row, never a crash
                self._tasks["action_errors"] += 1
                self._tasks["last_error"] = "sampler subscribe: " + _err_text(ex)
                cur = self._active.get(sym)
                if cur is not None and cur.role == R.ROLE_SAMPLER:
                    self._forget(sym)
                    self._record(sym, cur, now, state=D.STATE_ERROR, text=_err_text(ex))
                return False
            self._refresh(sym)
            return True

    async def _sample_stop(self, sym: str) -> None:
        """One swap out, sampler names only: `_forget`, never the evicted map."""
        async with self._subscribe_lock():
            e = self._active.get(sym)
            if e is None or e.role != R.ROLE_SAMPLER:
                return
            self._forget(sym)
            try:
                await self.provider.unsubscribe(sym)
            except Exception as ex:  # noqa: BLE001
                self._tasks["action_errors"] += 1
                self._tasks["last_error"] = "sampler unsubscribe: " + _err_text(ex)

    def _close_pass(self, now: float) -> None:
        books = set(self._books())
        for sym in self._universe:
            if sym in books:                        # his book: its own ring's last dwell, no subscribe, yours
                e = self._active[sym]
                self._refresh(sym, now)
                self._record(sym, e, now, cols=R.tail(list(e.ring), R.RANK_DWELL_S))
        self._completed = {s: self._results[s] for s in self._universe if s in self._results}
        self._pass_done_at = now
        self._last_pass_s = round(now - self._pass_started_at, 1) if self._pass_started_at is not None else None
        self._pass_id += 1
        self._pass_started_at = now

    async def sampler_step(self, now: Optional[float] = None) -> None:
        """One step (spec §3.2 steps 1-6). Tests call it directly with a fake clock."""
        now = self._clock() if now is None else now
        if not self._leased(now):                   # 1. no lease: cancel every sampler name, keep the results
            for sym in self._samplers():
                await self._sample_stop(sym)
            if self._pass_started_at is not None:   # drop the pass in progress: a resumed pass never mixes
                self._pass_id += 1                  # samples taken before the lapse (spec §3.2, a pass apart)
                self._pass_started_at = None        # `_completed` (the last closed pass) is kept
            return
        if self._conn_state() is not None:          # the feed is down: nothing finishes, nothing new starts
            return
        if self._pass_started_at is None:
            self._pass_started_at = now
        for sym in self._samplers():                # 2. finished samples
            e = self._active.get(sym)
            if e is None or e.role != R.ROLE_SAMPLER:
                continue
            self._refresh(sym, now)
            first = next((c for c in e.ring if len(c.bp) and len(c.ap)), None)
            if first is not None and now - first.t >= R.RANK_DWELL_S:
                self._record(sym, e, now)
            elif first is None and now - e.since >= R.RANK_DWELL_S:
                self._record(sym, e, now, state=e.state if e.state != D.STATE_OK else D.STATE_WAITING)
            else:
                continue
            await self._sample_stop(sym)
        pending = self._pending()                   # 6. pass close
        if self._universe and not pending and not self._samplers():
            # early close only when a name ranked ok; a pass of only 309 / errors / waiting closes at most once
            # per RANK_DWELL_S, so held slots never turn into a nonstop subscribe/cancel churn (spec §6)
            ranked = any(self._stamped(s) and R._ranked(self._results.get(s)) for s in self._universe)
            if ranked or now - self._pass_started_at >= R.RANK_DWELL_S:
                self._close_pass(now)
                pending = self._pending()
        if self.max_symbols - len(self._books()) <= 0:
            return                                  # 3/5. every slot holds his book: paused (RANK_NO_SLOT words)
        idx = {s: i for i, s in enumerate(self._universe)}
        cand = [s for s in pending if s not in self._active]
        cand.sort(key=lambda s: (self._results[s]["sampled_at"] if s in self._results else -math.inf, idx[s]))
        for sym in cand:                            # 4. fill the free slots, one swap at a time
            if self.max_symbols - len(self._active) <= 0:
                break
            await self._sample_start(sym)

    async def _sampler_loop(self) -> None:
        while not self._stopping:
            await self._sleep(D.HEAT_STEP_S)
            try:
                await self.sampler_step()
            except Exception as ex:  # noqa: BLE001 — the loop goes on
                self._tasks["action_errors"] += 1
                self._tasks["last_error"] = "sampler: " + _err_text(ex)

    def _rank_state(self, now: float) -> Tuple[str, Optional[str]]:
        conn = self._conn_state()
        if conn is not None:
            state, text = conn
            return state, text if text is not None else D.state_words(state, self.max_symbols)
        if not self._leased(now):
            return R.RANK_STATE_IDLE, R.RANK_IDLE
        if self.max_symbols - len(self._books()) <= 0 and self._pending():
            return R.RANK_STATE_NO_SLOT, R.no_slot_words(self.max_symbols)
        if self._pass_done_at is None:
            books = set(self._books())
            names = len([s for s in self._universe if s not in books])
            return D.STATE_OK, R.first_pass_words(names, self.max_symbols - len(books), R.RANK_DWELL_S)
        return D.STATE_OK, None

    def rank(self, symbols: List[str], by: Any = None) -> dict:
        """POST /rank: holds the lease for RANK_LEASE_TTL_S, replaces the universe, answers the payload."""
        now = self._clock()
        self._lease_until = now + R.RANK_LEASE_TTL_S
        uni: List[str] = []
        for s in symbols:
            if s not in uni:
                uni.append(s)
        self._universe = uni
        return self.rank_payload(by, now)

    def rank_payload(self, by: Any = None, now: Optional[float] = None) -> dict:
        now = self._clock() if now is None else now
        state, text = self._rank_state(now)
        books = self._books()
        return R.rank_payload(
            self._results, by=R.pick_by(by), now=now, fake=bool(self.provider.fake), state=state, text=text,
            universe=list(self._universe), books_open=books, sampler_slots=self.max_symbols - len(books),
            max_symbols=self.max_symbols, pass_id=self._pass_id, pass_done_at=self._pass_done_at,
            last_pass_s=self._last_pass_s, completed=self._completed)

    # ── supervision ────────────────────────────────────────────────────────────────────────────────────────────
    async def _supervise(self, name: str, factory: Callable[[], Any]) -> None:
        i = 0
        while not self._stopping:
            began = self._mono()
            try:
                await factory()
                if self._stopping:
                    return
                why = "returned"
            except asyncio.CancelledError:
                raise
            except Exception as ex:  # noqa: BLE001
                if self._stopping:
                    return
                why = _err_text(ex)
            if self._mono() - began >= D.RECONNECT_STABLE_S:
                i = 0
            self._tasks["restarts"] += 1
            self._tasks["last_error"] = f"{name}: {why}"
            if name == "provider":
                self.on_conn(False, None, "provider task stopped")
            await self._sleep(D.RECONNECT_BACKOFF_S[min(i, len(D.RECONNECT_BACKOFF_S) - 1)])
            i += 1

    async def start(self) -> None:
        if self._started and not self._stopping:
            return
        self._started = True
        self._stopping = False
        loop = asyncio.get_running_loop()
        self._sup["provider"] = loop.create_task(self._supervise("provider", lambda: self.provider.run(self)))
        self._sup["ticker"] = loop.create_task(self._supervise("ticker", self._tick_loop))
        self._sup["sampler"] = loop.create_task(self._supervise("sampler", self._sampler_loop))

    async def stop(self) -> None:
        self._stopping = True
        with contextlib.suppress(Exception):
            await self.provider.stop()
        pending = list(self._sup.values()) + list(self._actions)
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._deferred.clear()


# ── HTTP ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _json(payload: Any, status: int = 200) -> Response:
    return Response(content=D.dumps(payload), status_code=status, media_type="application/json",
                    headers=dict(D.JSON_HEADERS))


def _bad_symbol() -> Response:
    return _json({"ok": False, "state": D.STATE_ERROR, "text": "bad symbol"}, 400)


def _opt_float(raw: Optional[str]) -> Optional[float]:
    if raw is None:
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _opt_int(raw: Optional[str]) -> Optional[int]:
    v = _opt_float(raw)
    if v is None or v < 1:
        return None
    return int(v)


def build_manager(environ=os.environ) -> DepthManager:
    _, provider_problem = D.env_provider(environ)
    row_rule, rule_problem = D.env_row_rule(environ)
    problems = [p for p in (provider_problem, rule_problem) if p]
    return DepthManager(
        D.make_provider(environ),
        max_symbols=D.env_int(D.MAX_SYMBOLS_ENV, D.MAX_SYMBOLS_DEFAULT, 1, D.MAX_SYMBOLS_HARD, environ),
        num_rows=D.env_int(D.NUM_ROWS_ENV, D.NUM_ROWS_DEFAULT, D.NUM_ROWS_BOUNDS[0], D.NUM_ROWS_BOUNDS[1], environ),
        row_rule=row_rule,
        provider_problem="; ".join(problems) if problems else None,
    )


def build_app(manager: Optional[DepthManager] = None, environ=os.environ) -> FastAPI:
    owned = manager is None
    mgr = build_manager(environ) if manager is None else manager

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        if owned:                    # an injected manager is driven by its owner (tests): no provider loop here
            await mgr.start()
        try:
            yield
        finally:
            if owned:
                await mgr.stop()

    app = FastAPI(title="cheetah depth service", lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url=None)
    app.state.manager = mgr

    @app.get("/health")
    async def health() -> Response:
        return _json({"ok": True})

    @app.get("/status")
    async def status() -> Response:
        return _json(mgr.status())

    @app.post("/subscribe")
    async def subscribe(request: Request) -> Response:
        raw = await request.body()
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except (ValueError, UnicodeDecodeError):
            body = {}
        if not isinstance(body, dict):
            body = {}
        sym = D.norm_symbol(body.get("symbol"))
        if sym is None:
            return _bad_symbol()
        ref = body.get("ref_price")
        ref_price = ref if isinstance(ref, (int, float)) and not isinstance(ref, bool) else None
        return _json(await mgr.subscribe(sym, ref_price))

    @app.get("/book/{symbol}")
    async def book(symbol: str, if_rev: Optional[str] = None) -> Response:
        sym = D.norm_symbol(symbol)
        if sym is None:
            return _bad_symbol()
        payload = mgr.book(sym)
        if if_rev is not None and if_rev == payload.get("rev"):
            return Response(status_code=204, headers=dict(D.JSON_HEADERS))
        return _json(payload)

    @app.post("/rank")
    async def rank(request: Request) -> Response:
        raw = await request.body()
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict) or not isinstance(body.get("symbols"), list):
            return _json({"ok": False, "state": D.STATE_ERROR, "text": "bad body"}, 400)
        raw_syms = body["symbols"]
        if len(raw_syms) > D.MAX_SYMBOLS_HARD:      # a memory bound only
            return _json({"ok": False, "state": D.STATE_ERROR,
                          "text": f"too many symbols (max {D.MAX_SYMBOLS_HARD})"}, 400)
        syms = [D.norm_symbol(x) for x in raw_syms]
        if any(x is None for x in syms):
            return _bad_symbol()
        return _json(mgr.rank(syms, body.get("by")))

    @app.get("/history/{symbol}")
    async def history(symbol: str, since: Optional[str] = None, step: Optional[str] = None) -> Response:
        sym = D.norm_symbol(symbol)
        if sym is None:
            return _bad_symbol()
        return _json(await mgr.history(sym, _opt_float(since), _opt_int(step)))

    return app


def main() -> None:
    uvicorn.run(build_app(), host="0.0.0.0", port=D.SERVICE_PORT, loop="asyncio", log_level="info")


if __name__ == "__main__":
    main()
