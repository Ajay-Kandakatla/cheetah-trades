"""Run a slow, blocking board build beside the event loop instead of on it.

Three api handlers build a board inside the request (`/supply-demand/hot-pullback`, `/supply-demand/premarket-entry`,
`/rotation/hottest`). They are `async def` and never await, so the whole api stands still until the build ends: no other
request, no price print, no bar-close hook. This module gives them two lanes of ONE thread each.

OFF BY DEFAULT. Only `API_SCAN_OFFLOAD=thread` turns it on. Unset, empty, a typo or anything else = `run()` calls the
function right there on the loop, which is the path the api had before this module existed.

The lanes
  board  every hot-pullback and premarket-entry call, forced or not. The loop runs those one after another in arrival
         order; one thread keeps that order, so a poll behind a forced scan finds the fresh board instead of starting a
         second scan. Never more scans, and so never more provider calls, than the inline path.
  page   Hot Sectors builds, so a sort click does not wait behind a cron scan.

Rules
  * Identical requests (same key) at the same moment share one run. A FINISHED run is never handed to a later caller:
    this is not a cache.
  * A waiter that runs out of time gets `Busy`; its job goes on and still records. `Busy` is deliberately not a
    TimeoutError: a TimeoutError raised BY the job reaches the caller as itself.
  * A job past its own limit is given up: the lane gets a new thread and moves on. The stuck thread is left alone. At
    MAX_HUNG stuck threads the lane closes (`Busy` at once) until one of them returns.
  * A job whose thread cannot be started fails at once with that error. It never ran, so it is not a stuck thread.
  * There is no timer thread. Limits are checked on each arrival and whenever a waiter wakes. When a waiter leaves while
    jobs are still queued, one timer on the event loop goes on checking, so a job that hangs after every waiter has gone
    cannot hold up a record queued behind it. Inline mode never sets it.
  * No future is completed, and no callback attached, while `_LOCK` is held: a callback on an already finished future runs
    at once in the same thread, and would wait for the Lock that thread is holding.

Lock order: `_LOCK`, then whatever `on_give_up` takes. Nothing that runs inside a job may call this module.
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Optional

log = logging.getLogger("api_offload")

ENV = "API_SCAN_OFFLOAD"
ON_WORD = "thread"
LANES = ("board", "page")
MAX_WAITING = 64        # memory guard, per lane; a must_run job (record=true) is never refused by it
MAX_HUNG = 3            # stuck threads a lane may leave behind before it closes
_MIN_WAIT_SEC = 0.01    # floor for a waiter's sleep, so a job exactly at its limit cannot make it spin

_LOCK = threading.Lock()
_mono = time.monotonic


class Busy(Exception):
    """No answer in time, or no room. Never raised by the job itself."""


def mode() -> str:
    """"thread" | "inline", read on every call."""
    return "thread" if (os.getenv(ENV) or "").strip().lower() == ON_WORD else "inline"


class _Job:
    def __init__(self, key: tuple, fn: Callable[[], Any], limit: float, on_give_up: Optional[Callable[[], None]]):
        self.key, self.fn, self.limit, self.on_give_up = key, fn, limit, on_give_up
        self.fut: Future = Future()
        self.fut.set_running_or_notify_cancel()     # from here on nobody can cancel it
        self.t_run: Optional[float] = None
        self.given_up = False
        self.warned = False


class _Lane:
    def __init__(self, name: str):
        self.name = name
        self.jobs: dict = {}                        # key -> the job a new identical request joins
        self.waiting: deque = deque()
        self.running: Optional[_Job] = None
        self.hung: set = set()
        self.unstarted: deque = deque()             # (job, error) whose thread did not start, for `_fail_unstarted`
        self.n = dict(done=0, failed=0, shared=0, timeouts=0, refused=0, given_up=0)
        self.run_ms = None                          # loop_metrics.Hist, made on the first finished job
        self.watch: Optional[asyncio.TimerHandle] = None    # set only while jobs are queued and a waiter has left
        self.pool = self.new_pool()

    def new_pool(self) -> ThreadPoolExecutor:
        return ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"offload-{self.name}")


_lanes = {name: _Lane(name) for name in LANES}


def reset() -> None:
    """Fresh lanes. Tests only."""
    for name in LANES:
        old, _lanes[name] = _lanes[name], _Lane(name)
        if old.watch is not None:
            old.watch.cancel()
        old.pool.shutdown(wait=False)


def _new_hist():
    try:
        from observability.loop_metrics import Hist
        return Hist()
    except Exception:                                          # noqa: BLE001 - counting must never fail a job
        return None


def _view(hist) -> Optional[dict]:
    """Run time of the finished jobs, ms. A percentile is its bucket's upper edge."""
    try:
        return {"n": hist.n, "p50": hist.pct(50), "p95": hist.pct(95), "p99": hist.pct(99), "max": round(hist.max, 1)}
    except Exception:                                          # noqa: BLE001 - none yet, or no histogram
        return None


def _warn(lane: _Lane, job: _Job, why: str, sec: float) -> None:
    """One WARNING per job, ever. Route name only: no symbol, email or query. Call it with the Lock released."""
    if not job.warned:
        job.warned = True
        log.warning("api_offload: lane %s, %s: %s after %.1f s", lane.name, job.key[0], why, sec)


# ── these four run with the Lock held ───────────────────────────────────────────────────────────────────────────────
def _drop(lane: _Lane, job: _Job) -> None:
    """Forget the key, but only while it is still THIS job's: a newer job may have taken it."""
    if lane.jobs.get(job.key) is job:
        del lane.jobs[job.key]


def _pump(lane: _Lane) -> None:
    """Start the next job when the lane is free. Only one job is ever handed to the executor. Whoever calls this calls
    `_fail_unstarted` after the Lock."""
    while lane.running is None and lane.waiting and len(lane.hung) < MAX_HUNG:
        job = lane.running = lane.waiting.popleft()
        job.t_run = _mono()
        try:
            lane.pool.submit(_work, lane, job)
        except Exception as exc:                               # noqa: BLE001 - "can't start new thread"
            lane.running = None
            lane.n["failed"] += 1
            _drop(lane, job)
            lane.unstarted.append((job, exc))
            old, lane.pool = lane.pool, lane.new_pool()        # the old one still holds the job and would run it later
            old.shutdown(wait=False)


def _sweep(lane: _Lane) -> Optional[tuple]:
    """Move on from a running job past its limit. Returns `_warn` arguments for after the Lock, or None."""
    job = lane.running
    if job is None or _mono() - job.t_run < job.limit:
        return None
    job.given_up = True
    lane.n["given_up"] += 1
    lane.hung.add(job)
    _drop(lane, job)
    lane.running = None
    old, lane.pool = lane.pool, lane.new_pool()
    old.shutdown(wait=False)
    why = "still running, the lane moves on"
    if len(lane.hung) >= MAX_HUNG:
        why = f"still running, {len(lane.hung)} stuck threads, the lane is closed until one returns"
    if job.on_give_up is not None:
        try:
            job.on_give_up()                                   # before the next job starts: it may need what this frees
        except Exception as exc:                               # noqa: BLE001
            why += f" (give-up hook failed: {type(exc).__name__})"
    _pump(lane)
    return lane, job, why, _mono() - job.t_run


def _due(lane: _Lane) -> float:
    """Seconds until a job of this lane can next reach its limit. A job that has not started yet cannot reach it sooner
    than its whole limit from now, so waking then and asking again never misses one."""
    left = [j.limit for j in lane.waiting]
    if lane.running is not None:
        left.append(lane.running.limit - (_mono() - lane.running.t_run))
    return max(_MIN_WAIT_SEC, min(left)) if left else float("inf")
# ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────


def _fail_unstarted(lane: _Lane) -> None:
    """Tell the waiters of every job `_pump` could not start. Call it with the Lock released."""
    while lane.unstarted:
        try:
            job, exc = lane.unstarted.popleft()
        except IndexError:                                     # another thread took the last one
            return
        _warn(lane, job, f"no thread could be started ({type(exc).__name__}), it did not run", _mono() - job.t_run)
        job.fut.set_exception(exc)


def _work(lane: _Lane, job: _Job) -> None:
    """The lane thread."""
    ok, val = False, None
    try:
        val = job.fn()
        ok = True
    except StopIteration as exc:                               # a Future refuses it; a coroutine turns it into this too
        val = RuntimeError("job raised StopIteration")
        val.__cause__ = exc
    except BaseException as exc:                               # noqa: BLE001 - the waiters get it, whatever it is
        val = exc
    took_ms = (_mono() - job.t_run) * 1000.0
    try:
        with _LOCK:
            lane.n["done" if ok else "failed"] += 1
            lane.hung.discard(job)
            _drop(lane, job)
            if lane.running is job:
                lane.running = None
            _pump(lane)
    finally:                                                   # after the Lock is released, and whatever happened above
        (job.fut.set_result if ok else job.fut.set_exception)(val)
        _fail_unstarted(lane)
    try:
        lane.run_ms = lane.run_ms or _new_hist()
        if lane.run_ms is not None:
            lane.run_ms.add(took_ms)
    except Exception:                                          # noqa: BLE001
        pass


def _watch(lane: _Lane) -> None:
    """A waiter is leaving. Queued jobs may have nobody left to notice a hang ahead of them, so look again when the next
    limit can be reached, and go on until the queue is empty. On the loop's thread, with the Lock released."""
    with _LOCK:
        due = _due(lane) if lane.waiting else None
    if lane.watch is not None:
        lane.watch.cancel()                                    # its time may be too late for a job queued since
    lane.watch = None if due is None else asyncio.get_running_loop().call_later(due, _on_watch, lane)


def _on_watch(lane: _Lane) -> None:
    with _LOCK:
        note = _sweep(lane)
    if note:
        _warn(*note)
    _fail_unstarted(lane)
    _watch(lane)


async def run(lane: str, key: tuple, fn: Callable[[], Any], *, limit_sec: float, must_run: bool = False,
              on_give_up: Optional[Callable[[], None]] = None) -> Any:
    """`fn()`'s result, or whatever `fn` raised, or `Busy`.

    `key[0]` is the route's name, printed in logs and in `status()`. `limit_sec` is both how long this caller waits,
    queue time included, and how long the job may run before the lane gives it up.
    """
    if mode() == "inline":
        return fn()
    ln = _lanes[lane]
    refused = False
    with _LOCK:
        note = _sweep(ln)
        job = ln.jobs.get(key)
        if job is not None:
            ln.n["shared"] += 1
        elif len(ln.hung) >= MAX_HUNG or (len(ln.waiting) >= MAX_WAITING and not must_run):
            ln.n["refused"] += 1
            refused = True
        else:
            job = ln.jobs[key] = _Job(key, fn, limit_sec, on_give_up)
            ln.waiting.append(job)
            _pump(ln)
    if note:
        _warn(*note)
    _fail_unstarted(ln)
    if refused:
        raise Busy()

    fut = asyncio.wrap_future(job.fut)
    fut.add_done_callback(lambda f: f.cancelled() or f.exception())    # "seen": no never-retrieved noise when we left
    start = _mono()
    try:
        while not fut.done():
            left = limit_sec - (_mono() - start)
            if left <= 0 or job.given_up:
                with _LOCK:
                    ln.n["timeouts"] += 1
                _warn(ln, job, "not finished", _mono() - start)
                raise Busy()
            with _LOCK:
                due = _due(ln)
            await asyncio.wait({fut}, timeout=min(left, due))          # never cancels the job
            with _LOCK:
                note = _sweep(ln)
            if note:
                _warn(*note)
            _fail_unstarted(ln)
    finally:
        if not fut.done():                                             # out of time, or cancelled
            _watch(ln)
    return job.fut.result()                                            # the job's own exception object, unconverted


def status() -> dict:
    """What the lanes are doing now. Counts and route names only."""
    out: dict = {"mode": mode(), "lanes": {}}
    with _LOCK:
        for name, ln in _lanes.items():
            job, h = ln.running, ln.run_ms
            out["lanes"][name] = {
                "running": {"route": job.key[0], "sec": round(_mono() - job.t_run, 1)} if job is not None else None,
                "waiting": len(ln.waiting), "hung": len(ln.hung), **ln.n,
                "run_ms": _view(h),
            }
    return out
