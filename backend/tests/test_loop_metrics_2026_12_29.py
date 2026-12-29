"""observability/loop_metrics.py (spec api-isolation WP-A, 2026-12-29). Synthetic data only; sockets are blocked.

`test_main_wires_the_watcher` is RED until WP-M lands its two insertions in main.py.
"""
from __future__ import annotations

import ast
import asyncio
import json
import logging
import re
import socket
import sys
import time
import tracemalloc
import types
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from starlette.testclient import TestClient

import auth
import live_feed
import live_hub
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import latency as L
from chart_maps.gajjala import variant as V
from observability import loop_metrics as M
from trading import exit_engine as EE

BACKEND = Path(__file__).resolve().parents[1]
SRC = BACKEND / "observability" / "loop_metrics.py"
ET = M.ET
OWNER, OTHER = "owner@example.test", "someone@example.test"
T0 = datetime(2026, 12, 29, 11, 0, 0, tzinfo=ET).timestamp()
LOGGER = "observability.loop_metrics"


def go_loop(coro):
    """asyncio.run without its side effect: on Python 3.9 that leaves the main thread with NO event loop, and a later
    test file that builds an asyncio object outside a loop then fails."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    def refuse(*_a, **_k):
        raise OSError("network blocked in this test file")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.delenv(M.ENV, raising=False)
    monkeypatch.setattr(live_feed, "feed_state", dict(live_feed.feed_state, trades=0))
    monkeypatch.setattr(live_feed, "_lag", deque(maxlen=live_feed.LAG_SAMPLES))
    monkeypatch.setattr(auth, "HOUSE_OWNER_EMAILS", [OWNER])
    logging.getLogger("live_hub").setLevel(logging.INFO)          # main.py's basicConfig(INFO) does this in the api
    live_hub.reset()
    M.reset()
    yield
    logging.getLogger("live_hub").setLevel(logging.NOTSET)
    live_hub.reset()
    M.reset()


class Clock:
    """Fake monotonic + wall. `steps` = one entry per sleep: (mono seconds, wall seconds, hook or None)."""

    def __init__(self, steps, wall=T0):
        self.m, self.w, self.steps = 1000.0, wall, list(steps)

    async def sleep(self, _period):
        if not self.steps:
            raise asyncio.CancelledError()
        dm, dw, hook = self.steps.pop(0)
        self.m += dm
        self.w += dw
        if hook:
            hook()

    def run(self):
        async def go():
            try:
                await M.run(sleep=self.sleep, mono=lambda: self.m, wall=lambda: self.w)
            except asyncio.CancelledError:
                pass
        go_loop(go())
        return M.payload(60)


def ok(n=1, hook=None):
    return [(M.TICK_SEC, M.TICK_SEC, hook)] * n


def prints(n, lag_ms=5.0, first=None):
    """A hook: n prints reach the feed, their lags falling from `first` when given (the first waited longest)."""
    def hook():
        for i in range(n):
            live_feed._lag.append(lag_ms if first is None else first - i * 4.0)
        live_feed.feed_state["trades"] += n
    return hook


# ── loop lag ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_12s_stall_is_48_samples_one_stall_one_line(caplog):
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        p = Clock(ok(4) + [(12.25, 12.25, None)] + ok(4)).run()
    lp = p["loop"]
    assert lp["max"] == 12000.0
    assert lp["n"] == 8 + 48
    assert lp["stalls_over_limit"] == 1 and lp["stall_s"] == 12.0 and lp["host_sleep_s"] == 0.0
    lines = [r.getMessage() for r in caplog.records if r.name == LOGGER]
    assert len(lines) == 1 and "stalled 12.0 s" in lines[0] and "lanes running" in lines[0]
    assert lp["p95"] >= 10000.0                                   # one sample a stall would leave p95 at the bottom


def test_NEG_host_sleep_is_never_lag(caplog):
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        p = Clock(ok(4) + [(M.TICK_SEC, M.TICK_SEC + 1800.0, None)] + ok(4)).run()
    lp = p["loop"]
    assert lp["host_sleep_s"] == 1800.0
    assert lp["max"] == 0.0 and lp["n"] == 9 and lp["stall_s"] == 0.0 and lp["stalls_over_limit"] == 0
    assert not [r for r in caplog.records if r.name == LOGGER]


def test_NEG_a_stall_at_the_limit_is_not_over_it():
    lim = live_hub.BAR_CLOCK_LATE_MAX_SEC
    assert Clock([(M.TICK_SEC + lim, M.TICK_SEC + lim, None)]).run()["loop"]["stalls_over_limit"] == 0
    M.reset()
    assert Clock([(M.TICK_SEC + lim + 0.5,) * 2 + (None,)]).run()["loop"]["stalls_over_limit"] == 1


def test_small_jitter_is_not_stall_seconds():
    p = Clock([(0.26, 0.26, None)] * 20).run()
    assert p["loop"]["stall_s"] == 0.0 and p["loop"]["n"] == 20 and p["loop"]["p50"] == 10.0


def test_window_and_ring_hold_only_what_they_say():
    p = Clock([(60.0, 60.0, None)] * (M.RING_MIN + 50)).run()
    assert len(M._S.ring) == M.RING_MIN and len(p["minutes"]) == 60
    assert len(M.payload(99999)["minutes"]) == M.RING_MIN and len(M.payload(0)["minutes"]) == 1


def test_run_ticks_on_a_real_loop_and_takes_its_log_handler_away():
    before = list(logging.getLogger("live_hub").handlers)

    async def go():
        task = asyncio.create_task(M.run(period=0.01))
        await asyncio.sleep(0.15)
        assert len(logging.getLogger("live_hub").handlers) == len(before) + 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    go_loop(go())
    assert M.payload()["loop"]["n"] >= 3
    assert logging.getLogger("live_hub").handlers == before


# ── histogram ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_hist_edges_and_overflow():
    h = M.Hist()
    assert h.pct(50) is None and h.view()["max"] is None
    for v in (1, 1.5, 2, 60000):
        h.add(v)
    assert h.pct(25) == 1.0 and h.pct(50) == 2.0 and h.pct(75) == 2.0 and h.pct(100) == 60000.0
    h.add(-3.0)                                                   # a print stamped ahead of our clock
    assert h.n == 5 and h.counts[0] == 2


def test_pack_keeps_every_route_number():
    c = Clock([])
    M._S.wall = lambda: c.w
    want = {}
    for i, ms in enumerate((0.4, 3.0, 70.0, 70.0, 99999.0)):
        for label in ("/a/{x}", "/b"):
            h = M._minute(c.w).routes.setdefault(label, M.Hist())
            h.add(ms + i)
            want[label] = h.view()
    c.w += 60
    M._minute(c.w)
    assert M._S.ring[0].routes is None                            # closed, packed
    assert {r["path"]: {k: v for k, v in r.items() if k != "path"} for r in M.payload()["routes"]} == want


# ── prints ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_new_prints_only():
    p = Clock(ok() + ok(1, prints(5)) + ok(3)).run()
    assert p["prints"]["n"] == 5 and p["prints"]["unseen"] == 0 and p["prints"]["lower_bound"] is False
    M.reset()
    assert Clock(ok(5)).run()["prints"]["n"] == 0


def test_prints_from_before_the_watcher_are_not_counted():
    prints(400)()
    assert Clock(ok(3)).run()["prints"]["n"] == 0


def test_after_a_freeze_the_unseen_prints_count_as_at_least():
    p = Clock(ok(2) + [(12.25, 12.25, prints(3000, first=12000.0))] + ok(2)).run()
    pr, oldest = p["prints"], 12000.0 - 2000 * 4.0
    assert pr["n"] == 3000 and pr["unseen"] == 2000 and pr["lower_bound"] is True
    assert pr["p50"] >= oldest == pr["max"]
    row = [m for m in p["minutes"] if m["prints"]["lower_bound"]]
    assert len(row) == 1 and row[0]["loop"]["max"] == 12000.0     # its stall stands beside it


def test_NEG_a_normal_tick_on_a_full_ring_is_not_marked():
    p = Clock(ok() + ok(1, prints(1000)) + ok(6, prints(700))).run()
    assert p["prints"]["n"] == 1000 + 6 * 700
    assert p["prints"]["unseen"] == 0 and p["prints"]["lower_bound"] is False


def test_NEG_falling_counter_and_empty_ring_never_raise(monkeypatch):
    faults = []
    monkeypatch.setattr(M, "_fault", lambda where, exc: faults.append((where, exc)))

    def fall():
        live_feed.feed_state["trades"] = 3

    def no_stamp():                                               # prints with no exchange time: no lag is kept
        live_feed.feed_state["trades"] += 7
    p = Clock(ok() + ok(1, prints(50)) + ok(1, fall) + ok(1, prints(2)) + ok(1, live_feed._lag.clear)
              + ok(1, no_stamp)).run()
    assert p["prints"]["n"] == 52 and p["prints"]["unseen"] == 0 and p["on"] is True and faults == []


# ── the bar clock, through the REAL live_hub._bar_clock ─────────────────────────────────────────────────────────
def hub(clock_et):
    return lambda: live_hub._bar_clock(clock_et)


def at(h, m, s, ms=0):
    return datetime(2026, 12, 29, h, m, s, ms * 1000, tzinfo=ET)


def test_bar_clock_on_time_late_and_jumped():
    p = Clock(ok(1, hub(at(11, 0, 40))) + ok(1, hub(at(11, 5, 30, 400))) + ok(2)
              + ok(1, hub(at(11, 10, 39, 500))) + ok(1, hub(at(11, 25, 41)))).run()["bar_clock"]
    # 11:05:30 on time; 11:10:30 9.5 s late; then nothing until 11:25:41: 11:15:30 late, 11:20:30 and 11:25:30 lost
    assert [(b["boundary"][-8:], b["outcome"], b["late_s"]) for b in p["last"]] == [
        ("11:05:30", "handed", None), ("11:10:30", "skipped", 9.5), ("11:15:30", "skipped", 611.0),
        ("11:20:30", "jumped", None), ("11:25:30", "jumped", None)]
    assert (p["handed"], p["skipped"], p["jumped"]) == (1, 2, 2)
    assert "dup" not in json.dumps(M.payload())


def test_bar_clock_idle_expects_nothing_and_comes_back():
    p = Clock(ok(3) + ok(1, hub(at(11, 0, 40))) + ok(1, live_hub._go_idle) + ok(3)
              + ok(1, hub(at(12, 0, 40))) + ok(1, hub(at(12, 5, 31)))).run()["bar_clock"]
    assert [(b["boundary"], b["outcome"]) for b in p["last"]] == [("2026-12-29 12:05:30", "handed")]


def test_NEG_when_the_skip_line_cannot_reach_us_nothing_is_called_handed():
    logging.getLogger("live_hub").setLevel(logging.WARNING)
    p = Clock(ok(1, hub(at(11, 0, 40))) + ok(1, hub(at(11, 5, 45)))).run()["bar_clock"]
    assert (p["handed"], p["skipped"], p["jumped"]) == (0, 0, 0) and p["last"][0]["outcome"] == "unknown"


def test_NEG_other_hub_lines_are_not_skips():
    def lines():
        hl = logging.getLogger("live_hub")
        hl.info("live_hub: %d A+ already on file for %s", 3, "2026-12-29")
        hl.info("live_hub: started (poll %.1f s)", 1.0)
        hl.warning("live_hub: consumer %s not importable (%s)", "x", ImportError("y"))
        hl.info("%s %.1f", "not a time", 9.0)
    p = Clock(ok(1, hub(at(11, 0, 40))) + ok(1, lines) + ok(1, hub(at(11, 5, 31)))).run()["bar_clock"]
    assert (p["handed"], p["skipped"]) == (1, 0)


# ── requests ────────────────────────────────────────────────────────────────────────────────────────────────────
def make_app(watched=True):
    app = FastAPI()

    @app.middleware("http")
    async def gate(request, call_next):                           # stands in for main.py's require_auth_middleware
        if request.url.path == "/secret":
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail": "no"}, status_code=401)
        return await call_next(request)

    @app.get("/one/{sym}")
    async def one(sym: str):
        return {"sym": sym}

    @app.get("/gone")
    async def gone():
        raise HTTPException(404, "nothing")

    @app.get("/boom")
    async def boom():
        raise ValueError("as it was")

    @app.get("/sse")
    async def sse():
        async def gen():
            for i in range(5):
                yield f"data: {i}\n\n"
        return StreamingResponse(gen(), media_type="text/event-stream")
    if watched:
        assert M.install(app) is True
    return app


def test_middleware_changes_no_byte_and_labels_by_template():
    on_, off_ = TestClient(make_app()), TestClient(make_app(watched=False))
    for path in ("/one/CRML?email=a@b.c", "/gone", "/nope", "/secret", "/sse"):
        a, b = on_.get(path), off_.get(path)
        assert (a.status_code, a.content, sorted(a.headers.items())) == (b.status_code, b.content,
                                                                         sorted(b.headers.items())), path
    assert on_.get("/sse").text == "".join(f"data: {i}\n\n" for i in range(5))
    got = {r["path"]: r["n"] for r in M.payload()["routes"]}
    assert got == {"/one/{sym}": 1, "/gone": 1, "/sse": 2, M.UNMATCHED: 2}      # 404 without a route and the 401


def test_middleware_reraises_the_same_exception():
    with pytest.raises(ValueError, match="as it was"):
        TestClient(make_app()).get("/boom")


def test_sse_chunks_pass_one_by_one_in_order():
    seen = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        for i in range(3):
            await send({"type": "http.response.body", "body": b"%d" % i, "more_body": i < 2})
            seen.append(("app", i))

    async def send(m):
        seen.append(m["type"] if "body" not in m else m["body"])

    go_loop(M.LatencyMiddleware(app)({"type": "http"}, None, send))
    assert seen == ["http.response.start", b"0", ("app", 0), b"1", ("app", 1), b"2", ("app", 2)]


def test_latency_is_taken_at_the_response_start_not_at_the_first_body_chunk():
    seen = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        seen.append([r["n"] for r in M.payload()["routes"]])
        await send({"type": "http.response.body", "body": b"x"})
        seen.append([r["n"] for r in M.payload()["routes"]])

    async def send(m):
        pass
    go_loop(M.LatencyMiddleware(app)({"type": "http"}, None, send))
    assert seen == [[1], [1]]


def test_NEG_a_route_seen_before_its_first_number_does_not_break_the_page():
    """The page is built in a thread: it can look between `routes[label] = Hist()` and the first `add`."""
    routes = M._minute(M._S.wall()).routes
    routes["/new"] = M.Hist()
    routes["/old"] = M.Hist()
    routes["/old"].add(7.0)
    assert [(r["path"], r["n"], r["max"]) for r in M.payload()["routes"]] == [("/old", 1, 7.0), ("/new", 0, None)]


def test_NEG_a_websocket_or_lifespan_scope_is_not_timed():
    calls = []

    async def app(scope, receive, send):
        calls.append((receive, send))
    r, s = object(), object()
    for kind in ("websocket", "lifespan"):
        go_loop(M.LatencyMiddleware(app)({"type": kind}, r, s))
    assert calls == [(r, s), (r, s)] and M.payload()["routes"] == []


def test_NEG_a_broken_note_never_fails_a_request(monkeypatch, caplog):
    client = TestClient(make_app())

    def bad(*_a):
        raise RuntimeError("x")
    monkeypatch.setattr(M, "_note_request", bad)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert [client.get("/one/A").status_code for _ in range(5)] == [200] * 5
    assert M._S.off is True and len([r for r in caplog.records if r.name == LOGGER]) == 1


# ── the route ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_route_401_404_200(monkeypatch):
    monkeypatch.setitem(sys.modules, "api_offload", None)          # import fails = the module is missing
    c = TestClient(make_app())
    assert c.get("/health/loop").status_code == 401
    r = c.get("/health/loop", headers={"X-User-Email": OTHER})
    assert (r.status_code, r.json()) == (404, {"detail": "Not Found"})
    c.get("/one/ABC?who=me@x.y")
    r = c.get("/health/loop?minutes=5", headers={"X-User-Email": OWNER})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"on", "since", "loop", "prints", "bar_clock", "routes", "lanes", "minutes", "notes"}
    assert set(body["loop"]) == {"n", "p50", "p95", "p99", "max", "stalls_over_limit", "stall_s", "host_sleep_s"}
    assert set(body["prints"]) == {"n", "p50", "p95", "p99", "max", "unseen", "lower_bound"}
    assert set(body["bar_clock"]) == {"handed", "skipped", "jumped", "last"}
    assert body["on"] is True and body["lanes"] is None
    assert "@" not in r.text and "?" not in r.text and "ABC" not in r.text
    text = " ".join(body["notes"])
    assert "upper edge" in text and "kernel" in text


def test_lanes_come_from_api_offload_and_never_break_the_page(monkeypatch):
    mod = types.ModuleType("api_offload")
    h = M.Hist()
    h.add(8200.0)
    mod.status = lambda: {"mode": "thread", "board": {"running": ["hot-pullback", 3.1], "run_ms": h}}
    monkeypatch.setitem(sys.modules, "api_offload", mod)
    assert M.payload()["lanes"]["board"]["run_ms"]["max"] == 8200.0
    assert "hot-pullback" in M._running_lanes()

    def bad():
        raise RuntimeError("x")
    for status in (bad, lambda: {"x": object()}):
        mod.status = status
        assert M.payload()["lanes"] is None and M._running_lanes() == "unknown"


def test_stamps_are_read_only_when_asked(monkeypatch):
    seen = []
    monkeypatch.setattr(M, "stamps", lambda: seen.append(1) or [{"id": "x"}])
    c, h = TestClient(make_app()), {"X-User-Email": OWNER}
    assert "stamps" not in c.get("/health/loop", headers=h).json() and not seen
    assert c.get("/health/loop?stamps=true", headers=h).json()["stamps"] == [{"id": "x"}]


# ── the five stamps ─────────────────────────────────────────────────────────────────────────────────────────────
class Coll:
    def __init__(self, rows):
        self.rows = rows

    def find(self, q, *_a):
        def hit(r):
            for k, want in q.items():
                have = r.get(k)
                if not isinstance(want, dict):
                    if have != want:
                        return False
                elif "$in" in want:
                    if have not in want["$in"]:
                        return False
                elif have is None or not (want["$gte"] <= have < want["$lt"]):
                    return False
            return True
        return [r for r in self.rows if hit(r)]


def push(ticker, hms, day=29, kind="gajjala_setup"):
    t = datetime(2026, 12, day, *hms, tzinfo=ET)
    return {"kind": kind, "ticker": ticker, "ts": int(t.timestamp()), "ts_iso": t, "user_email": OWNER, "sent": 1}


@pytest.fixture
def world(monkeypatch):
    _id = "GG:2026-12-29|CRML|bull_flag"
    db = types.SimpleNamespace(
        gajjala_alerts=Coll([{"_id": _id, "state": "pushed", "date": "2026-12-29", "symbol": "CRML",
                              "setup": "bull_flag", "entry_bar_t": "2026-12-29 12:35",
                              "claimed_at": "2026-12-29T17:36:10.700000+00:00"}]),
        gajjala_lane=Coll([{"_id": _id, "state": "waiting"}]),
        gajjala_lane_stream=Coll([{"doc_id": _id, "event": "trigger", "print_t": "2026-12-29T17:40:00.100+00:00",
                                   "recv_t": "2026-12-29T17:40:00.350+00:00"}]),
        push_history=Coll([push("CRML", (12, 36, 10))]))
    monkeypatch.setattr(EE, "_db", lambda: db)
    return db


def test_five_stamps_each_from_its_own_record(world):
    (row,) = M.stamps("2026-12-29")
    assert {k: v for k, v in row.items() if k.startswith("t_")} == {
        "t_exchange": "2026-12-29T12:40:00.100-05:00", "t_receipt": "2026-12-29T12:40:00.350-05:00",
        "t_bar_close": "2026-12-29T12:35:00.000-05:00", "t_decision": "2026-12-29T12:36:10.700-05:00",
        "t_delivery": "2026-12-29T12:36:10.000-05:00"}
    assert row["why"] is None and row["lane_state"] == "waiting" and OWNER not in json.dumps(row)


def test_NEG_two_matching_pushes_are_null_with_why(world):
    world.push_history.rows.append(push("CRML", (13, 0, 0)))
    (row,) = M.stamps("2026-12-29")
    assert row["t_delivery"] is None and "2 pushes match" in row["why"]["t_delivery"]


def test_NEG_other_pushes_never_count(world):
    world.push_history.rows[:] = [push("CRMX", (12, 36, 11)), push("CRML", (12, 36, 9)), push("CRML", (12, 40, 0), 30),
                                  push("CRML", (12, 37, 0), kind="demand_alert")]
    (row,) = M.stamps("2026-12-29")
    assert row["t_delivery"] is None and "0 pushes match" in row["why"]["t_delivery"]


def test_NEG_a_missing_stamp_is_never_filled_from_another(world):
    world.gajjala_lane_stream.rows.clear()
    world.gajjala_alerts.rows[0].pop("claimed_at")
    del world.push_history
    (row,) = M.stamps("2026-12-29")
    assert [row[k] for k in ("t_exchange", "t_receipt", "t_decision", "t_delivery")] == [None] * 4
    assert set(row["why"]) == {"t_exchange", "t_receipt", "t_decision", "t_delivery"}
    assert row["t_bar_close"] == "2026-12-29T12:35:00.000-05:00"


def test_NEG_no_mongo_is_an_empty_list(monkeypatch):
    monkeypatch.setattr(EE, "_db", lambda: None)
    assert M.stamps("2026-12-29") == [] and M.stamps() == []


# ── switches and faults ─────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("word,want", [(None, True), ("", True), ("on", True), (" TRUE ", True), ("1", True),
                                       ("yes", True), ("banana", False), ("off", False), ("0", False), ("no", False)])
def test_switch_words(monkeypatch, word, want):
    if word is not None:
        monkeypatch.setenv(M.ENV, word)
    assert M.on() is want


def test_NEG_off_adds_nothing_and_does_not_tick(monkeypatch):
    monkeypatch.setenv(M.ENV, "banana")
    app = FastAPI()
    routes, mw = list(app.routes), list(app.user_middleware)
    assert M.install(app) is False
    assert app.routes == routes and app.user_middleware == mw
    c = Clock(ok(3))
    c.run()
    assert len(c.steps) == 3 and not M._S.ring


def test_NEG_install_never_raises():
    assert M.install(object()) is False


def test_NEG_three_faults_in_a_row_turn_it_off_two_do_not(monkeypatch, caplog):
    good = live_feed.feed_state

    def broken():
        live_feed.feed_state = {}

    def mended():
        live_feed.feed_state = good
    monkeypatch.setattr(live_feed, "feed_state", good)
    assert Clock(ok(2, broken) + ok(1, mended) + ok(2, broken) + ok(1, mended)).run()["on"] is True
    M.reset()
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        c = Clock(ok(3, broken) + ok(5))
        assert c.run()["on"] is False
    assert len(c.steps) == 5                                      # it stopped at the third
    assert len([r for r in caplog.records if r.name == LOGGER]) == 1


def test_NEG_a_live_module_that_does_not_import_turns_it_off(monkeypatch):
    monkeypatch.setitem(sys.modules, "live_hub", None)
    assert Clock(ok(3)).run()["on"] is False


# ── static guards ───────────────────────────────────────────────────────────────────────────────────────────────
WRITES = {"insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
          "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "bulk_write", "create_index", "drop",
          "add_listener", "subscribe_symbols", "watch", "unwatch", "send_to_user", "send_to_all", "submit", "Thread",
          "ThreadPoolExecutor"}
MODULES = {"requests", "websockets", "httpx", "aiohttp", "urllib", "socket", "pymongo", "threading", "push"}


def test_NEG_no_write_no_provider_no_listener():
    tree = ast.parse(SRC.read_text())
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    names |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not names & WRITES and not mods & MODULES
    assert "example.com" not in SRC.read_text() and not re.search(r"\w@\w+\.\w", SRC.read_text())


def test_the_five_read_names_exist():
    assert isinstance(live_feed._lag, deque) and live_feed._lag.maxlen == live_feed.LAG_SAMPLES
    assert isinstance(live_feed.feed_state["trades"], int)
    assert "next_fire" in live_hub._view
    assert live_hub.BAR_CLOCK_LATE_MAX_SEC == 5.0
    assert GC.PASS_CADENCE_SEC == 300
    assert V.GG5.push_kind_setup == "gajjala_setup" and L.ALERTS_COLL == "gajjala_alerts"


def test_main_wires_the_watcher():
    """RED until WP-M edits main.py (spec 3.5)."""
    src = (BACKEND / "main.py").read_text()
    imp = src.find("from observability import loop_metrics as _loop_metrics")
    inst = src.find("\n_loop_metrics.install(app)")
    task = src.find("tasks.append(asyncio.create_task(_loop_metrics.run()))")
    assert -1 not in (imp, inst, task), "main.py does not wire loop_metrics yet (WP-M)"
    assert src.find("async def require_auth_middleware") < imp < inst < src.find("# Day-trading module")
    assert src.find("cache.persist_drain()") < task < src.find("app = FastAPI(")


# ── budget (spec 3.1 item 10) ───────────────────────────────────────────────────────────────────────────────────
def test_budget_tick_middleware_memory():
    M._load_names()
    M._S.trades = 0
    best = 9.9
    for _ in range(20):                                           # the fullest tick: 1,000 kept + 2,000 unseen + a 4.9 s stall
        prints(3000)()
        t = time.perf_counter()
        M._tick(4.9, 0.0, T0, M.TICK_SEC)
        best = min(best, time.perf_counter() - t)
    assert best <= 0.005, best

    async def bare(scope, receive, send):
        await send({"type": "http.response.start"})

    async def send(_m):
        return None

    async def cost(app, n=2000):
        t = time.perf_counter()
        for _ in range(n):
            await app({"type": "http"}, None, send)
        return (time.perf_counter() - t) / n
    extra = min(go_loop(cost(M.LatencyMiddleware(bare))) for _ in range(3))
    assert extra <= 0.0002, extra

    M.reset()
    clock = [T0]
    M._S.wall = lambda: clock[0]
    labels = [types.SimpleNamespace(path="/r/%d/{x}" % i) for i in range(60)]
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        for _ in range(M.RING_MIN):                               # 24 h, 60 routes busy in every minute
            clock[0] += 60
            for i, r in enumerate(labels):
                for ms in (0.5, 30.0, 700.0):
                    M._note_request({"route": r}, time.monotonic() - (ms + i) / 1000.0)
        used = tracemalloc.get_traced_memory()[0] - base
    finally:
        tracemalloc.stop()
    assert used <= 10 * 1024 * 1024, used
    assert len(M._S.ring) == M.RING_MIN and M.payload(M.RING_MIN)["routes"][0]["n"] == 3 * M.RING_MIN
    assert timedelta(minutes=M.RING_MIN) == timedelta(hours=24)
