"""`api_offload`: the two one-thread lanes, on their own. No network, no Mongo, no scan code.

The switch is OFF unless the env says exactly `thread` (C8). With it on: one lane = one job at a time, in arrival order;
identical requests share one run; a job past its limit is given up and the lane moves on (C3); an error the job raises,
TimeoutError included, reaches the caller as itself (C4); an old job never drops a newer job's key (C9); no callback and
no result is ever handled while the Lock is held (C2). The routes are in `test_offload_routes_2026_12_29.py`.
"""
from __future__ import annotations

import ast
import asyncio
import concurrent.futures
import gc
import inspect
import json
import logging
import socket
import threading
import time

import pytest

import api_offload as O

REAL_CONNECT = socket.socket.connect


@pytest.fixture(autouse=True)
def lanes(monkeypatch):
    """No outside socket, fresh lanes, switch on; every stuck job is let go at the end."""
    def connect(self, addr):
        if self.family == getattr(socket, "AF_UNIX", None) or (isinstance(addr, tuple) and addr[0] in ("127.0.0.1", "::1")):
            return REAL_CONNECT(self, addr)
        raise OSError(f"network blocked in tests: {addr!r}")
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setenv(O.ENV, "thread")
    O.reset()
    yield
    for ev in EVENTS:
        ev.set()
    EVENTS.clear()
    O.reset()


EVENTS: list = []


def gate() -> threading.Event:
    ev = threading.Event()
    EVENTS.append(ev)
    return ev


def go(coro):
    async def main():
        return await asyncio.wait_for(coro, 20)
    return asyncio.run(main())


async def until(cond, sec=5.0):
    end = time.monotonic() + sec
    while not cond():
        assert time.monotonic() < end, "condition not reached"
        await asyncio.sleep(0.005)


async def outcome(aw):
    try:
        return await aw
    except BaseException as exc:                               # noqa: BLE001
        return type(exc).__name__


def warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "api_offload" and r.levelno == logging.WARNING]


def n(lane="board"):
    return O.status()["lanes"][lane]


# ── C8 the switch ───────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("val", [None, "", " ", "off", "on", "1", "true", "yes", "inline", "banana", "thread1", "threads"])
def test_NEG_anything_but_the_word_thread_runs_on_the_loop_thread(monkeypatch, val):
    monkeypatch.delenv(O.ENV) if val is None else monkeypatch.setenv(O.ENV, val)

    async def main():
        return await O.run("board", ("r",), threading.get_ident, limit_sec=5), threading.get_ident()
    ran, loop = go(main())
    assert O.mode() == "inline" and ran == loop
    assert all(v in (0, None) for lane in O.status()["lanes"].values() for v in lane.values()), "no lane was touched"


@pytest.mark.parametrize("val", ["thread", " THREAD ", "Thread"])
def test_the_word_thread_runs_on_the_lane(monkeypatch, val):
    monkeypatch.setenv(O.ENV, val)
    name = go(O.run("board", ("r",), lambda: threading.current_thread().name, limit_sec=5))
    assert O.mode() == "thread" and name.startswith("offload-board")


def test_inline_raises_what_the_job_raises_and_ignores_a_closed_lane(monkeypatch):
    monkeypatch.setenv(O.ENV, "off")
    O._lanes["board"].hung.update({1, 2, 3})

    def boom():
        raise KeyError("x")
    assert go(O.run("board", ("r",), lambda: 7, limit_sec=5)) == 7
    with pytest.raises(KeyError):
        go(O.run("board", ("r",), boom, limit_sec=5))


# ── C2 nothing under the Lock ───────────────────────────────────────────────────────────────────────────────────
class SlowLock:
    """Holds on for 10 ms more after the block: long enough for an instant job to finish first."""
    def __init__(self):
        self.lk = threading.Lock()

    def __enter__(self):
        self.lk.acquire()

    def __exit__(self, *a):
        time.sleep(0.01)
        self.lk.release()


def test_C2_thirty_instant_jobs_with_a_slow_lock_do_not_deadlock(monkeypatch):
    slow = SlowLock()
    monkeypatch.setattr(O, "_LOCK", slow)
    got = []

    async def many():
        for i in range(30):
            got.append(await O.run("board", ("r", i), lambda i=i: i, limit_sec=5))
    t = threading.Thread(target=lambda: asyncio.run(many()), daemon=True)
    t.start()
    t.join(10)
    stuck = t.is_alive()
    if stuck:                                                  # let the process end after a red run
        slow.lk.release()
    assert not stuck and got == list(range(30))


def test_C2_no_callback_and_no_result_is_handled_inside_a_with_lock_block():
    tree = ast.parse(inspect.getsource(O))
    bad = {"add_done_callback", "wrap_future", "set_result", "set_exception", "_warn", "warning"}
    held = [w for w in ast.walk(tree) if isinstance(w, ast.With) and "_LOCK" in ast.dump(w.items[0])]
    under = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name in ("_drop", "_pump", "_sweep", "_due")]
    assert len(held) >= 5 and len(under) == 4
    names = {getattr(x, "attr", getattr(x, "id", None)) for b in held + under for x in ast.walk(b)}
    assert not names & bad
    assert bad <= {getattr(x, "attr", getattr(x, "id", None)) for x in ast.walk(tree)}, "the check still knows the names"


# ── C4 the job's own error ──────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("exc", [TimeoutError("mongo read"), asyncio.TimeoutError("mongo read"),
                                 concurrent.futures.TimeoutError("mongo read"), concurrent.futures.CancelledError(),
                                 ValueError("nan"), OSError("down")])
def test_C4_what_the_job_raises_reaches_every_waiter_as_itself(exc):
    def boom():
        time.sleep(0.05)
        raise exc

    async def one():
        with pytest.raises(type(exc)) as e:
            await O.run("board", ("r",), boom, limit_sec=5)
        return e.value

    async def main():
        return await asyncio.gather(one(), one())
    seen = go(main())
    assert all(e is exc and not isinstance(e, O.Busy) for e in seen)
    assert n()["failed"] == 1 and n()["shared"] == 1 and n()["timeouts"] == 0


def test_busy_is_not_a_timeout_error():
    assert not issubclass(O.Busy, (TimeoutError, asyncio.TimeoutError))


def test_a_job_that_leaks_stopiteration_answers_at_once_instead_of_hanging():
    t0 = time.monotonic()
    with pytest.raises(RuntimeError):
        go(O.run("board", ("r",), lambda: next(iter(())), limit_sec=5))
    assert time.monotonic() - t0 < 2


# ── sharing, order, room ────────────────────────────────────────────────────────────────────────────────────────
def test_twenty_identical_calls_make_one_run_and_a_finished_run_is_not_reused():
    runs = []

    def job():
        runs.append(1)
        time.sleep(0.1)
        return len(runs)

    async def main():
        first = await asyncio.gather(*(O.run("board", ("r", 1), job, limit_sec=5) for _ in range(20)))
        return first, await O.run("board", ("r", 1), job, limit_sec=5)
    first, second = go(main())
    assert first == [1] * 20 and second == 2 and len(runs) == 2
    assert n()["shared"] == 19 and n()["done"] == 2


def test_one_lane_runs_one_at_a_time_in_arrival_order_and_the_lanes_overlap():
    order, live, peak, both = [], {"board": 0, "page": 0}, {"board": 0, "page": 0}, []

    def job(lane, i):
        live[lane] += 1
        peak[lane] = max(peak[lane], live[lane])
        both.append(live["board"] and live["page"])
        time.sleep(0.03)
        order.append((lane, i))
        live[lane] -= 1

    async def main():
        await asyncio.gather(*(O.run(lane, ("r", i), lambda lane=lane, i=i: job(lane, i), limit_sec=5)
                               for i in range(8) for lane in O.LANES))
    go(main())
    assert peak == {"board": 1, "page": 1} and any(both)
    for lane in O.LANES:
        assert [i for x, i in order if x == lane] == list(range(8))


def test_the_65th_waiting_job_is_busy_but_a_record_job_never_is():
    ev, ran = gate(), []

    async def main():
        tasks = [asyncio.ensure_future(O.run("board", ("gate",), ev.wait, limit_sec=9))]
        tasks += [asyncio.ensure_future(O.run("board", ("r", i), lambda i=i: ran.append(i), limit_sec=9))
                  for i in range(O.MAX_WAITING)]
        await asyncio.sleep(0)
        assert n()["waiting"] == O.MAX_WAITING == 64
        with pytest.raises(O.Busy):
            await O.run("board", ("r", "extra"), lambda: ran.append("extra"), limit_sec=9)
        tasks.append(asyncio.ensure_future(O.run("board", ("r", 5), lambda: ran.append("twice"), limit_sec=9)))   # joins
        tasks.append(asyncio.ensure_future(O.run("board", ("rec",), lambda: ran.append("rec"), limit_sec=9, must_run=True)))
        await asyncio.sleep(0)
        ev.set()
        await asyncio.gather(*tasks)
    go(main())
    assert ran == list(range(64)) + ["rec"] and n()["refused"] == 1 and n()["shared"] == 1


# ── C9 the key ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_C9_an_old_job_never_drops_a_newer_jobs_key():
    lane = O._lanes["board"]
    a, b = (O._Job(("k",), lambda: None, 1, None) for _ in "ab")
    lane.jobs[("k",)] = b
    O._drop(lane, a)
    assert lane.jobs == {("k",): b}
    O._drop(lane, b)
    assert lane.jobs == {}


def test_C9_a_stuck_job_that_returns_late_leaves_the_new_run_joinable():
    stuck, slow, runs = gate(), gate(), []

    def second():
        runs.append(1)
        slow.wait(9)
        return "B"

    async def main():
        with pytest.raises(O.Busy):
            await O.run("board", ("k",), lambda: stuck.wait(9), limit_sec=0.2)
        b = asyncio.ensure_future(O.run("board", ("k",), second, limit_sec=9))
        await until(lambda: runs)
        stuck.set()                                            # A returns while B, same key, is running
        await until(lambda: n()["hung"] == 0)
        c = asyncio.ensure_future(O.run("board", ("k",), second, limit_sec=9))
        await asyncio.sleep(0.05)
        slow.set()
        return await asyncio.gather(b, c)
    assert go(main()) == ["B", "B"] and runs == [1]


# ── C3 a job past its limit ─────────────────────────────────────────────────────────────────────────────────────
def test_C3_the_caller_gets_busy_the_lane_moves_on_and_one_warning_is_logged(caplog):
    ev, hooks = gate(), []

    async def main():
        t0 = time.monotonic()
        two = await asyncio.gather(*(outcome(O.run("board", ("hot-pullback", "SECRETSYM"), lambda: ev.wait(9), limit_sec=0.3,
                                                   on_give_up=lambda: hooks.append(1))) for _ in range(2)))
        took = time.monotonic() - t0
        after = await O.run("board", ("hot-pullback", "SECRETSYM"), lambda: ("fresh", list(hooks)), limit_sec=0.3)
        mid = n()
        ev.set()
        await until(lambda: n()["hung"] == 0)
        return two, took, after, mid
    two, took, after, mid = go(main())
    assert two == ["Busy", "Busy"] and 0.25 < took < 1.5
    assert after == ("fresh", [1]), "the hook ran before the next job"
    assert mid["hung"] == 1 and mid["given_up"] == 1 and mid["timeouts"] == 2
    assert n()["done"] == 2, "the stuck job was never killed: it finished"
    msgs = warnings(caplog)
    assert len(msgs) == 1 and "board" in msgs[0] and "hot-pullback" in msgs[0] and "SECRETSYM" not in msgs[0]


def test_C3_a_job_queued_behind_a_stuck_one_still_runs_in_time():
    ev, stored = gate(), []

    async def main():
        a = asyncio.ensure_future(outcome(O.run("board", ("h",), lambda: ev.wait(9), limit_sec=0.4)))
        await asyncio.sleep(0.15)
        b = O.run("board", ("r",), lambda: stored.append(1) or "stored", limit_sec=0.6, must_run=True)
        return await asyncio.gather(a, b)
    assert go(main()) == ["Busy", "stored"] and stored == [1]


def test_C3_a_waiter_wakes_for_a_job_that_started_after_it_went_to_sleep():
    """X (long limit) ends, Y (short limit) starts and hangs; Z, already asleep, must still wake at Y's limit."""
    x, y = gate(), gate()

    async def main():
        t = [asyncio.ensure_future(outcome(O.run("board", ("x",), lambda: x.wait(9), limit_sec=5))),
             asyncio.ensure_future(outcome(O.run("board", ("y",), lambda: y.wait(9), limit_sec=0.5))),
             asyncio.ensure_future(outcome(O.run("board", ("z",), lambda: "z", limit_sec=1.2, must_run=True)))]
        await asyncio.sleep(0.2)
        x.set()
        return await asyncio.gather(*t)
    assert go(main()) == [True, "Busy", "z"]


def test_C3_three_stuck_threads_close_the_lane_and_one_return_opens_it(caplog):
    evs = [gate() for _ in range(O.MAX_HUNG)]
    ran = []

    async def main():
        for i, ev in enumerate(evs):
            assert await outcome(O.run("board", ("h", i), lambda ev=ev: ev.wait(9), limit_sec=0.1)) == "Busy"
        t0 = time.monotonic()
        with pytest.raises(O.Busy):
            await O.run("board", ("r",), lambda: ran.append("no"), limit_sec=5, must_run=True)
        assert time.monotonic() - t0 < 0.5, "refused at once"
        assert await O.run("page", ("r",), lambda: "page still works", limit_sec=5)
        evs[0].set()
        await until(lambda: n()["hung"] == O.MAX_HUNG - 1)
        return await O.run("board", ("r",), lambda: ran.append("yes") or "open", limit_sec=5)
    assert go(main()) == "open" and ran == ["yes"] and n()["refused"] == 1
    msgs = warnings(caplog)
    assert len(msgs) == 3 and "closed" in msgs[2] and "closed" not in msgs[1]


def test_NEG_a_give_up_hook_that_raises_does_not_stop_the_lane():
    ev = gate()

    def hook():
        raise RuntimeError("no such lock")

    async def main():
        first = await outcome(O.run("board", ("h",), lambda: ev.wait(9), limit_sec=0.1, on_give_up=hook))
        return first, await O.run("board", ("r",), lambda: "next", limit_sec=5)
    assert go(main()) == ("Busy", "next")


# ── C3 a hang nobody is left to see: the loop timer ─────────────────────────────────────────────────────────────
async def _late_hang(leave, limit=0.4):
    """A ends well, B then hangs, a record waits behind B. Both waiters have left before B reaches its limit."""
    a_ev, b_ev, stored = gate(), gate(), []
    a = asyncio.ensure_future(outcome(O.run("board", ("a",), lambda: a_ev.wait(9), limit_sec=9)))
    b = asyncio.ensure_future(outcome(O.run("board", ("b",), lambda: b_ev.wait(9), limit_sec=limit)))
    c = asyncio.ensure_future(outcome(O.run("board", ("rec",), lambda: stored.append(1), limit_sec=limit, must_run=True)))
    await asyncio.sleep(limit * 0.6)
    a_ev.set()
    await a
    if leave == "cancel":
        b.cancel()
        c.cancel()
    gone = await asyncio.gather(b, c)
    return gone, stored


@pytest.mark.parametrize("leave,want", [("time", "Busy"), ("cancel", "CancelledError")])
def test_C3_a_record_behind_a_late_hang_is_stored_with_no_new_request(leave, want, caplog):
    before = {t.name for t in threading.enumerate()}

    async def main():
        gone, stored = await _late_hang(leave)
        assert gone == [want, want] and stored == [], "both waiters left before the hang could be seen"
        assert n()["given_up"] == 0 and O._lanes["board"].watch is not None
        await until(lambda: stored, 3)                         # nobody calls run() again
        new = {t.name for t in threading.enumerate()} - before
        assert all(x.startswith("offload-") for x in new), "a timer on the loop, not a thread"
        return stored
    assert go(main()) == [1]
    assert n()["given_up"] == 1 and n()["hung"] == 1 and n()["waiting"] == 0
    assert O._lanes["board"].watch is None, "nothing is queued: the timer is gone"
    assert len(warnings(caplog)) == (2 if leave == "time" else 1), "still one line per job"


def test_C3_the_timer_goes_on_over_two_hangs_in_a_row():
    evs, stored = [gate(), gate()], []

    async def main():
        ts = [asyncio.ensure_future(outcome(O.run("board", ("h", i), lambda ev=ev: ev.wait(9), limit_sec=0.3)))
              for i, ev in enumerate(evs)]
        ts.append(asyncio.ensure_future(outcome(O.run("board", ("rec",), lambda: stored.append(1), limit_sec=0.3,
                                                      must_run=True))))
        await asyncio.sleep(0.1)
        for t in ts:
            t.cancel()
        await asyncio.gather(*ts)
        await until(lambda: stored, 3)
    go(main())
    assert stored == [1] and n()["given_up"] == 2 and O._lanes["board"].watch is None


def test_C3_a_waiter_that_leaves_later_moves_the_timer_forward():
    """The first timer is set for a 9 s limit. A job with a short limit queued after it must not wait for that."""
    x, z, stored = gate(), gate(), []

    async def main():
        xt = asyncio.ensure_future(outcome(O.run("board", ("x",), lambda: x.wait(9), limit_sec=9)))
        yt = asyncio.ensure_future(outcome(O.run("board", ("y",), lambda: 1, limit_sec=9)))
        await asyncio.sleep(0.02)
        yt.cancel()
        await yt
        assert O._lanes["board"].watch is not None
        ts = [asyncio.ensure_future(outcome(O.run("board", ("z",), lambda: z.wait(9), limit_sec=0.4))),
              asyncio.ensure_future(outcome(O.run("board", ("rec",), lambda: stored.append(1), limit_sec=0.4,
                                                  must_run=True)))]
        await asyncio.sleep(0.2)
        x.set()
        await xt
        assert await asyncio.gather(*ts) == ["Busy", "Busy"] and stored == []
        await until(lambda: stored, 3)
    go(main())


@pytest.mark.parametrize("val", [None, "off", "banana"])
def test_NEG_inline_never_sets_a_timer(monkeypatch, val):
    monkeypatch.delenv(O.ENV) if val is None else monkeypatch.setenv(O.ENV, val)
    seen = []
    monkeypatch.setattr(O, "_watch", lambda lane: seen.append(lane))
    assert go(O.run("board", ("r",), lambda: 7, limit_sec=0.01)) == 7
    assert seen == [] and all(ln.watch is None for ln in O._lanes.values())


def test_NEG_no_timer_when_nothing_is_queued():
    ev = gate()

    async def main():
        assert await O.run("board", ("ok",), lambda: 1, limit_sec=5) == 1
        assert O._lanes["board"].watch is None
        assert await outcome(O.run("board", ("h",), lambda: ev.wait(9), limit_sec=0.1)) == "Busy"
        assert O._lanes["board"].watch is None
    go(main())


def test_C3_a_waiter_that_leaves_cancels_the_timer_before_it():
    """One live timer a lane, however many waiters leave."""
    ev, seen = gate(), []

    async def main():
        ts = [asyncio.ensure_future(outcome(O.run("board", ("x",), lambda: ev.wait(9), limit_sec=9)))]
        ts += [asyncio.ensure_future(outcome(O.run("board", ("q", i), lambda: 1, limit_sec=9))) for i in range(5)]
        await asyncio.sleep(0.02)
        for t in ts[1:]:
            t.cancel()
            await t
            seen.append(O._lanes["board"].watch)
        assert len({id(h) for h in seen}) == 5
        assert [h.cancelled() for h in seen] == [True] * 4 + [False]
        ev.set()
        await ts[0]
    go(main())


def test_C3_the_thread_of_a_given_up_job_ends_when_the_job_does():
    ev, ran = gate(), []
    old = O._lanes["board"].pool                               # held here, so only a shutdown can end its thread

    def stuck():
        ran.append(threading.current_thread())
        ev.wait(9)

    async def main():
        assert await outcome(O.run("board", ("h",), stuck, limit_sec=0.1)) == "Busy"
        assert ran[0].is_alive() and O._lanes["board"].pool is not old
        ev.set()
        await until(lambda: not ran[0].is_alive(), 3)
    go(main())
    with pytest.raises(RuntimeError):
        old.submit(int)


# ── a thread that cannot start ──────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def no_threads(monkeypatch):
    """`no_threads[0] = True`: the lanes' threads fail to start, as when the process is out of them."""
    down, real = [False], threading.Thread.start

    def start(self):
        if down[0] and self.name.startswith("offload-"):
            raise RuntimeError("can't start new thread")
        return real(self)
    monkeypatch.setattr(threading.Thread, "start", start)
    return down


def _no_start(caplog):
    return [m for m in warnings(caplog) if "no thread could be started" in m]


def test_a_thread_that_cannot_start_fails_that_call_and_never_uses_a_stuck_slot(no_threads, caplog):
    ran = []

    async def main():
        for k in range(O.MAX_HUNG + 1):
            O._lanes["board"].pool = O._lanes["board"].new_pool()              # no idle thread left to reuse
            no_threads[0] = True
            t0 = time.monotonic()
            pair = await asyncio.gather(*(outcome(O.run("board", ("r", "SECRETSYM", k), lambda: ran.append("no"), limit_sec=0.3))
                                          for _ in range(2)))
            assert pair == ["RuntimeError"] * 2 and time.monotonic() - t0 < 0.25, "at once, not at the limit"
            no_threads[0] = False
            assert await O.run("board", ("n", k), lambda: "next", limit_sec=5) == "next"
            await asyncio.sleep(0.35)                          # past the first job's limit
            assert (n()["hung"], n()["given_up"], n()["running"], n()["waiting"]) == (0, 0, None, 0)
        return await O.run("board", ("r", "SECRETSYM", 0), lambda: "open", limit_sec=5)
    assert go(main()) == "open"
    assert ran == [], "the job that did not start is not run later either"
    msgs = _no_start(caplog)
    assert msgs and len(msgs) == n()["failed"] and not any("SECRETSYM" in m for m in msgs)


def test_a_thread_that_cannot_start_after_a_give_up_fails_the_queue_at_once(no_threads):
    ev = gate()

    async def main():
        a = asyncio.ensure_future(outcome(O.run("board", ("h",), lambda: ev.wait(9), limit_sec=0.3)))
        await asyncio.sleep(0.02)
        no_threads[0] = True
        q = [asyncio.ensure_future(outcome(O.run("board", ("q", i), lambda: 1, limit_sec=9, must_run=True))) for i in range(3)]
        t0 = time.monotonic()
        assert await asyncio.gather(a, *q) == ["Busy"] + ["RuntimeError"] * 3 and time.monotonic() - t0 < 3
        no_threads[0] = False
        assert await O.run("board", ("q", 0), lambda: "next", limit_sec=5) == "next"
    go(main())
    assert n()["given_up"] == n()["hung"] == 1 and n()["waiting"] == 0


def test_a_thread_that_cannot_start_when_a_closed_lane_opens_again(no_threads):
    ev = gate()
    O._lanes["board"].hung.update({1, 2})

    async def main():
        a = asyncio.ensure_future(outcome(O.run("board", ("h",), lambda: ev.wait(9), limit_sec=0.2)))
        await asyncio.sleep(0.02)
        rec = asyncio.ensure_future(outcome(O.run("board", ("rec",), lambda: 1, limit_sec=9, must_run=True)))
        assert await a == "Busy" and n()["hung"] == 3 and n()["waiting"] == 1
        no_threads[0] = True
        ev.set()                                               # the stuck job's own thread starts the next one
        assert await asyncio.wait_for(rec, 3) == "RuntimeError" and n()["hung"] == 2
        no_threads[0] = False
        assert await O.run("board", ("r",), lambda: "next", limit_sec=5) == "next"
    go(main())


def test_NEG_a_record_nobody_waits_for_that_cannot_start_is_logged(no_threads, caplog):
    noise = []

    async def main():
        asyncio.get_running_loop().set_exception_handler(lambda loop, ctx: noise.append(ctx["message"]))
        _, stored = await _late_hang("cancel")
        no_threads[0] = True
        await until(lambda: _no_start(caplog), 3)              # the loop timer gives the hang up and cannot go on
        assert stored == [] and n()["waiting"] == 0 and O._lanes["board"].watch is None
    go(main())
    assert noise == [] and len(_no_start(caplog)) == 1


def test_the_waiters_of_an_unstarted_job_are_told_after_the_lock():
    tree = ast.parse(inspect.getsource(O))
    held = [x for x in ast.walk(tree) if isinstance(x, ast.With) and "_LOCK" in ast.dump(x.items[0])]
    held += [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name in ("_drop", "_pump", "_sweep", "_due")]
    calls = lambda nodes: sum(isinstance(x, ast.Call) and getattr(x.func, "id", None) == "_fail_unstarted"   # noqa: E731
                              for b in nodes for x in ast.walk(b))
    assert calls(held) == 0 and calls([tree]) == 4


# ── leaving early ───────────────────────────────────────────────────────────────────────────────────────────────
def test_a_cancelled_waiter_leaves_the_job_and_the_other_waiter_alone():
    ev, done = gate(), []

    def job():
        ev.wait(9)
        done.append(1)
        return "ok"

    async def main():
        a, b = (asyncio.ensure_future(O.run("board", ("r",), job, limit_sec=5)) for _ in "ab")
        await asyncio.sleep(0.05)
        a.cancel()
        assert await outcome(a) == "CancelledError"
        ev.set()
        return await b
    assert go(main()) == "ok" and done == [1]


def test_NEG_a_late_failure_nobody_waits_for_makes_no_noise():
    ev, noise = gate(), []

    def boom():
        ev.wait(9)
        raise ValueError("late")

    async def main():
        asyncio.get_running_loop().set_exception_handler(lambda loop, ctx: noise.append(ctx["message"]))
        assert await outcome(O.run("board", ("r",), boom, limit_sec=0.1)) == "Busy"
        ev.set()
        await until(lambda: n()["failed"] == 1)
        await asyncio.sleep(0.05)
        gc.collect()
        await asyncio.sleep(0)
    go(main())
    assert noise == []


# ── status ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_status_is_plain_json_with_route_names_only():
    ev = gate()

    async def main():
        a = asyncio.ensure_future(O.run("board", ("hot-pullback", "SECRETSYM", 40), ev.wait, limit_sec=5))
        b = asyncio.ensure_future(O.run("board", ("premarket-entry", "SECRETSYM"), lambda: 1, limit_sec=5))
        await asyncio.sleep(0.05)
        mid = json.dumps(O.status())
        ev.set()
        await asyncio.gather(a, b)
        return mid
    mid = go(main())
    st = json.loads(mid)
    assert st["mode"] == "thread" and set(st["lanes"]) == {"board", "page"} and "SECRETSYM" not in mid
    assert st["lanes"]["board"]["running"]["route"] == "hot-pullback" and st["lanes"]["board"]["waiting"] == 1
    assert n()["running"] is None and n()["waiting"] == 0 and n()["done"] == 2


@pytest.mark.parametrize("hist", [None, "raises"])
def test_NEG_a_missing_or_broken_histogram_never_costs_a_job(monkeypatch, hist):
    class Bad:
        def add(self, ms):
            raise RuntimeError("full")
    monkeypatch.setattr(O, "_new_hist", lambda: Bad() if hist else None)
    assert [go(O.run("board", ("r", i), lambda i=i: i, limit_sec=5)) for i in range(3)] == [0, 1, 2]
    assert n()["done"] == 3 and n()["run_ms"] is None


def test_the_module_imports_no_scan_order_push_or_network_code():
    mods = {a.name for x in ast.walk(ast.parse(inspect.getsource(O))) if isinstance(x, ast.Import) for a in x.names}
    mods |= {x.module for x in ast.walk(ast.parse(inspect.getsource(O))) if isinstance(x, ast.ImportFrom)}
    assert mods == {"__future__", "asyncio", "logging", "os", "threading", "time", "collections", "concurrent.futures",
                    "typing", "observability.loop_metrics"}
