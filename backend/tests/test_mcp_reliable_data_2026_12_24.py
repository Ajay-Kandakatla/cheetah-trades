"""🔌 Reliable MCP data (2026-12-24 night): the real audit outcome, no exception text to the client, the queue counters
in /healthz and the once-a-minute log, the bounded in-flight test loop, no Massive key in `mcp-http`, and docs §2 of
docs/mcp_read_only.md pinned to the built envelope contract.

His words: "Id prioritize the live-feed instability (32 disconnects/hour), correct exchange-based close-outs and
reliable MCP data before adding more scans" and "Retain bounded concurrency and instrument queued calls".

The guard half is pure stdlib (the 3.9 venv). The server half needs the SDK (the image; SKIPPED here) — run it in a
throwaway container of cheetah-mcp:latest with --network none and the tree mounted read-only.
"""
from __future__ import annotations

import ast
import asyncio
import json
import os
import re
import threading
import time
import unittest
from pathlib import Path

import pytest
import yaml

from mcp_rs import envelope as E
from mcp_rs import http_guard as G
from tests import test_mcp_http_guard_2026_12_24 as GT

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
DOC_RO = ROOT / "docs" / "mcp_read_only.md"
COMPOSE = ROOT / "docker-compose.yml"

try:
    import mcp  # noqa: F401
    HAVE_SDK = True
except Exception:                                                   # noqa: BLE001 — the 3.9 venv has no SDK
    HAVE_SDK = False


# ── helpers ───────────────────────────────────────────────────────────────────────────────────────────────────────
class ReplyApp:
    """An ASGI app answering one fixed status + body (the SDK's refusals and answers, as bytes)."""

    def __init__(self, status=200, body=b'{"jsonrpc":"2.0","id":1,"result":{}}', send_nothing=False, chunks=None):
        self.status, self.body, self.send_nothing, self.chunks = status, body, send_nothing, chunks
        self.calls = 0

    async def __call__(self, scope, receive, send):
        self.calls += 1
        if scope["type"] == "lifespan":
            return
        await receive()
        if self.send_nothing:
            return
        await send({"type": "http.response.start", "status": self.status,
                    "headers": [(b"content-type", b"application/json")]})
        parts = self.chunks if self.chunks is not None else [self.body]
        for i, part in enumerate(parts):
            await send({"type": "http.response.body", "body": part, "more_body": i < len(parts) - 1})


class Base(GT.GuardTestBase):
    def outcome(self, app, body=None):
        g, _, _, logs = self.mk(app=app)
        r = GT.request(g, body if body is not None else GT.rpc())
        return r, logs.lines[-1]


# ── 1. the real audit outcome ─────────────────────────────────────────────────────────────────────────────────────
class RealOutcome(Base):
    def test_a_normal_answer_is_ok(self):
        _, line = self.outcome(ReplyApp())
        self.assertIn("http=200 outcome=ok ", line)

    def test_NEGATIVE_an_sdk_http_refusal_is_audited_with_its_status_not_ok(self):
        for status in (400, 406, 421, 500):
            r, line = self.outcome(ReplyApp(status=status, body=b'{"jsonrpc":"2.0","id":null,"error":{}}'))
            self.assertEqual(r.status, status)
            self.assertIn("http=%d outcome=refused:sdk_http_%d " % (status, status), line)
            self.assertNotIn("outcome=ok", line)

    def test_NEGATIVE_a_jsonrpc_error_in_a_200_is_refused_sdk_rpc_error(self):
        body = b'{"jsonrpc":"2.0","id":1,"error":{"code":-32602,"message":"ZZTOP canary@example.com"}}'
        r, line = self.outcome(ReplyApp(body=body))
        self.assertEqual(r.status, 200)
        self.assertIn("outcome=refused:sdk_rpc_error ", line)
        self.assertNotIn("ZZTOP", line)
        self.assertNotIn("canary", line)

    def test_NEGATIVE_a_tools_call_is_error_result_is_tool_error(self):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "x"}],
                                                                   "isError": True}}).encode()
        _, line = self.outcome(ReplyApp(body=body), GT.rpc("tools/call", {"name": "list_setups", "arguments": {}}))
        self.assertIn("tool=list_setups http=200 outcome=tool_error ", line)

    def test_is_error_false_and_is_error_outside_tools_call_stay_ok(self):
        ok_body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [], "isError": False}}).encode()
        _, line = self.outcome(ReplyApp(body=ok_body), GT.rpc("tools/call", {"name": "list_setups"}))
        self.assertIn("outcome=ok ", line)
        err_body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"isError": True}}).encode()
        _, line = self.outcome(ReplyApp(body=err_body), GT.rpc("tools/list"))
        self.assertIn("outcome=ok ", line)

    def test_NEGATIVE_an_app_that_sends_nothing_is_refused_no_response(self):
        _, line = self.outcome(ReplyApp(send_nothing=True))
        self.assertIn("http=0 outcome=refused:no_response ", line)

    def test_a_chunked_error_body_is_still_read(self):
        body = b'{"jsonrpc":"2.0","id":1,"error":{"code":-32600,"message":"m"}}'
        _, line = self.outcome(ReplyApp(chunks=[body[:7], body[7:20], body[20:]]))
        self.assertIn("outcome=refused:sdk_rpc_error ", line)

    def test_a_reply_over_the_peek_is_a_result_and_stays_ok_and_the_bytes_are_all_counted(self):
        big = b'{"jsonrpc":"2.0","id":1,"error":' + b" " * (G.OUTCOME_PEEK_BYTES + 10) + b"{}}"
        r, line = self.outcome(ReplyApp(chunks=[big[:100], big[100:]]))
        self.assertIn("outcome=ok ", line)
        self.assertIn("resp_bytes=%d" % len(big), line)
        self.assertEqual(len(r.body), len(big))                     # the client got every byte

    def test_a_non_json_body_stays_ok(self):
        _, line = self.outcome(ReplyApp(body=b"event: message\ndata: {}\n\n"))
        self.assertIn("outcome=ok ", line)

    def test_real_outcome_codes_fit_the_audit_code_shape(self):
        for st, body, rpc in ((421, b"", "-"), (200, b'{"error":1}', "-"), (200, b'{"result":{"isError":true}}',
                                                                              "tools/call"), (0, b"", "-")):
            code = G._real_outcome(st, body, False, rpc)
            self.assertRegex(code, r"^(ok|tool_error|refused:[a-z][a-z0-9_]{0,47})$")
        self.assertEqual(G._real_outcome(700, b"", False, "-"), "refused:sdk_http_other")


# ── 2. the queue counters ─────────────────────────────────────────────────────────────────────────────────────────
class Counters(Base):
    def test_caps_are_unchanged(self):
        c = G.GuardConfig(tool_names=GT.TOOLS)
        self.assertEqual((c.max_inflight, c.max_queue, c.queue_wait), (4, 8, 20.0))
        self.assertEqual(G.STATS_LOG_SEC, 60)

    def test_a_queued_call_is_counted_with_its_wait_and_health_serves_it(self):
        g, app, _, logs = self.mk(pre_auth_cap=1000, bucket_cap=1000, global_cap=1000)
        blk = GT.Blocker()
        app.block = blk

        async def go():
            tasks = [asyncio.ensure_future(GT._one(g)) for _ in range(5)]
            await GT._until(lambda: app.entered >= 4 and g.queued == 1)
            await asyncio.sleep(0.03)
            blk.set()
            return await asyncio.gather(*tasks)
        res = GT.run_bounded(go())
        self.assertEqual([r.status for r in res], [200] * 5)
        q = g.queue_stats()
        self.assertEqual((q["queued_n"], q["served_after_wait_n"], q["inflight"], q["queued_now"]), (1, 1, 0, 0))
        self.assertGreaterEqual(q["wait_ms"]["max"], 20)
        self.assertEqual(q["wait_ms"]["p50"], q["wait_ms"]["p95"])
        self.assertEqual(q["busy"], {"queue_full": 0, "wait_expired": 0})
        app.block = None
        h = GT.request(g, method="GET", path="/healthz").json()
        self.assertEqual(h["queue"]["queued_n"], 1)
        self.assertEqual(h["queue"]["wait_ms"], q["wait_ms"])

    def test_NEGATIVE_busy_refusals_are_counted_by_reason(self):
        g, app, _, _ = self.mk(pre_auth_cap=1000, bucket_cap=1000, global_cap=1000)
        blk = GT.Blocker()
        app.block = blk

        async def go():
            tasks = [asyncio.ensure_future(GT._one(g)) for _ in range(12)]
            await GT._until(lambda: app.entered >= 4 and g.queued == 8)
            over = await GT._one(g)
            blk.set()
            await asyncio.gather(*tasks)
            return over
        self.assertEqual(GT.run_bounded(go()).status, 503)
        q = g.queue_stats()
        self.assertEqual(q["busy"], {"queue_full": 1, "wait_expired": 0})
        self.assertEqual((q["queued_n"], q["served_after_wait_n"]), (8, 8))

        g2, app2, _, _ = self.mk(queue_wait=0.05)
        blk2 = GT.Blocker()
        app2.block = blk2

        async def go2():
            tasks = [asyncio.ensure_future(GT._one(g2)) for _ in range(4)]
            await GT._until(lambda: app2.entered >= 4)
            late = await GT._one(g2)
            blk2.set()
            await asyncio.gather(*tasks)
            return late
        self.assertEqual(GT.run_bounded(go2()).status, 503)
        q2 = g2.queue_stats()
        self.assertEqual(q2["busy"], {"queue_full": 0, "wait_expired": 1})
        self.assertEqual((q2["queued_n"], q2["served_after_wait_n"]), (1, 0))
        self.assertIsNone(q2["wait_ms"]["max"])                    # an expired wait is not a served wait

    def test_NEGATIVE_a_client_that_leaves_and_a_cancelled_waiter_are_counted(self):
        g, app, _, _ = self.mk(pre_auth_cap=1000, bucket_cap=1000, global_cap=1000)
        g._inflight = g.cfg.max_inflight

        async def go():
            gone = asyncio.Event()
            leaver = asyncio.ensure_future(GT._one(g, recv=GT.HoldRecv(GT.rpc(), release=gone)))
            await GT._until(lambda: g.queued == 1)
            gone.set()
            await GT._until(lambda: leaver.done())
            victim = asyncio.ensure_future(GT._one(g))
            await GT._until(lambda: g.queued == 1)
            victim.cancel()
            await GT._until(lambda: g.queued == 0)
        GT.run_bounded(go())
        q = g.queue_stats()
        self.assertEqual((q["left_while_queued_n"], q["cancelled_while_queued_n"], q["queued_n"]), (1, 1, 2))
        self.assertEqual(q["served_after_wait_n"], 0)

    def test_a_free_slot_is_not_counted_as_queued(self):
        g, *_ = self.mk()
        for _ in range(3):
            GT.request(g, GT.rpc())
        self.assertEqual(g.queue_stats()["queued_n"], 0)

    def test_NEGATIVE_health_and_the_log_line_carry_no_principal_no_config_value_no_secret(self):
        g, app, _, logs = self.mk(verify=GT.Verify(result=GT.P("user", "abcdef0123")))
        GT.request(g, GT.rpc("tools/call", {"name": "list_setups", "arguments": {"who": GT.EMAIL}}))
        h = GT.request(g, method="GET", path="/healthz")
        g.log_queue_stats()
        line = logs.lines[-1]
        self.assertRegex(line, r"^mcp_http_queue since_start_sec=\d+ queued_n=\d+ served_after_wait_n=\d+ "
                               r"wait_ms_p50=(\d+|-) wait_ms_p95=(\d+|-) wait_ms_max=(\d+|-) busy_queue_full=\d+ "
                               r"busy_wait_expired=\d+ left_while_queued_n=\d+ cancelled_while_queued_n=\d+ "
                               r"inflight=\d+ queued_now=\d+$")
        for text in (h.body.decode(), line):
            for bad in ("abcdef0123", "principal", GT.EMAIL, "eyJcanary", GT.HVALUE, GT.PEER, "claude.ai",
                        "max_inflight", "max_queue", "queue_wait"):
                self.assertNotIn(bad, text)
        self.assertEqual(set(h.json()["queue"]), set(GT.ZERO_QUEUE))


class Percentiles(unittest.TestCase):
    def test_nearest_rank_p50_p95_max(self):
        s = G.QueueStats(lambda: 0.0, 20000)
        for ms in range(1, 101):
            s.served(ms)
        w = s.snapshot()["wait_ms"]
        self.assertEqual((w["p50"], w["p95"], w["max"]), (50, 95, 100))

    def test_one_value_and_ties(self):
        s = G.QueueStats(lambda: 0.0, 20000)
        s.served(7.4)
        self.assertEqual(s.snapshot()["wait_ms"], {"p50": 7, "p95": 7, "max": 7})
        for _ in range(19):
            s.served(3)
        self.assertEqual(s.snapshot()["wait_ms"], {"p50": 3, "p95": 3, "max": 7})

    def test_NEGATIVE_empty_is_none_never_zero(self):
        self.assertEqual(G.QueueStats(lambda: 0.0, 100).snapshot()["wait_ms"], {"p50": None, "p95": None, "max": None})

    def test_NEGATIVE_the_histogram_is_bounded_by_the_wait_cap_and_max_stays_exact(self):
        s = G.QueueStats(lambda: 0.0, 50)
        for ms in range(0, 5000, 7):
            s.served(ms)
        s.served(10 ** 9)
        self.assertLessEqual(len(s._hist), 51)
        self.assertEqual(s.snapshot()["wait_ms"]["max"], 10 ** 9)
        self.assertEqual(s.snapshot()["wait_ms"]["p95"], 50)

    def test_NEGATIVE_an_unknown_busy_reason_is_refused(self):
        with self.assertRaises(ValueError):
            G.QueueStats(lambda: 0.0, 1).refused("rate_limited")

    def test_since_start_follows_the_clock(self):
        t = {"v": 100.0}
        s = G.QueueStats(lambda: t["v"], 1)
        t["v"] = 165.9
        self.assertEqual(s.snapshot()["since_start_sec"], 65)

    def test_counters_are_thread_safe(self):
        s = G.QueueStats(lambda: 0.0, 1000)

        def work():
            for _ in range(500):
                s.queued()
                s.served(5)
        ts = [threading.Thread(target=work) for _ in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        snap = s.snapshot()
        self.assertEqual((snap["queued_n"], snap["served_after_wait_n"]), (4000, 4000))


class StatsLogger(Base):
    def test_no_thread_until_the_first_request_then_exactly_one(self):
        g, *_ = self.mk()
        self.assertIsNone(g._stats_thread)
        GT.request(g, GT.rpc())
        GT.request(g, method="GET", path="/healthz")
        t = g._stats_thread
        self.assertIsNotNone(t)
        self.assertTrue(t.daemon)
        self.assertEqual(t.name, G.STATS_THREAD_NAME)
        self.assertEqual(sum(1 for x in threading.enumerate() if x is t), 1)

    def test_the_loop_logs_each_interval_and_close_stops_it(self):
        old = G.STATS_LOG_SEC
        G.STATS_LOG_SEC = 0.02
        try:
            g, app, _, logs = self.mk()
            GT.request(g, GT.rpc())
            deadline = time.time() + 3
            while time.time() < deadline and sum(ln.startswith("mcp_http_queue ") for ln in logs.lines) < 2:
                time.sleep(0.01)
            self.assertGreaterEqual(sum(ln.startswith("mcp_http_queue ") for ln in logs.lines), 2)
            g.close()
            g._stats_thread.join(2)
            self.assertFalse(g._stats_thread.is_alive())
        finally:
            G.STATS_LOG_SEC = old

    def test_NEGATIVE_a_closed_guard_never_starts_the_thread(self):
        g, *_ = self.mk()
        g.close()
        GT.request(g, method="GET", path="/healthz")
        self.assertIsNone(g._stats_thread)

    def test_NEGATIVE_no_thread_or_event_is_made_in_init(self):
        src = (BACKEND / "mcp_rs" / "http_guard.py").read_text()
        tree = ast.parse(src)
        init = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "__init__"
                    and any(a.arg == "verify" for a in n.args.args))
        seg = ast.get_source_segment(src, init)
        for prim in ("Thread(", "Event(", "Timer("):
            self.assertNotIn(prim, seg)


# ── 3. the in-flight tests fail instead of hanging ─────────────────────────────────────────────────────────────────
class BoundedLoop(Base):
    def test_NEGATIVE_a_mutated_release_that_never_hands_the_slot_on_fails_fast_instead_of_hanging(self):
        g, app, _, _ = self.mk(pre_auth_cap=1000, bucket_cap=1000, global_cap=1000)   # queue_wait 20 s (default)
        blk = GT.Blocker()
        app.block = blk

        def broken_release():                                      # the mutation: a slot never goes to a waiter
            with g._lock:
                g._inflight -= 1
        g._release = broken_release

        async def go():
            tasks = [asyncio.ensure_future(GT._one(g)) for _ in range(5)]
            await GT._until(lambda: app.entered >= 4 and g.queued == 1)
            blk.set()
            return await asyncio.gather(*tasks)
        t0 = time.monotonic()
        with self.assertRaises(asyncio.TimeoutError):
            GT.run_bounded(go(), timeout=1.0)
        self.assertLess(time.monotonic() - t0, 5.0)

    def test_NEGATIVE_a_receive_that_never_returns_fails_within_the_bound(self):
        async def forever():
            await asyncio.sleep(3600)
        t0 = time.monotonic()
        with self.assertRaises(asyncio.TimeoutError):
            GT.run_bounded(forever(), timeout=0.2)
        self.assertLess(time.monotonic() - t0, 3.0)

    def test_the_guard_module_bounds_every_event_loop(self):
        src = Path(GT.__file__).read_text()
        self.assertEqual(src.count("asyncio.run("), 1)                # only inside run_bounded
        self.assertIn("return asyncio.run(asyncio.wait_for(coro, timeout))", src)
        self.assertLess(GT.LOOP_TIMEOUT_SEC, G.GuardConfig(tool_names=GT.TOOLS).queue_wait)


# ── 4. no Massive key anywhere in mcp-http ─────────────────────────────────────────────────────────────────────────
MASSIVE_RE = re.compile(r"MASSIVE", re.I)


def massive_names_in_service(svc: dict) -> list:
    env = svc.get("environment") or {}
    pairs = ([str(x).partition("=")[::2] for x in env] if isinstance(env, list) else list(env.items()))
    out = [k for k, v in pairs if MASSIVE_RE.search(str(k)) or MASSIVE_RE.search(str(v))]
    for k in ("env_file", "secrets", "build"):
        if k in svc and MASSIVE_RE.search(json.dumps(svc[k], default=str)):
            out.append(k)
    return out


def massive_names_in_dockerfile(text: str) -> list:
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if re.match(r"(?i)^(ENV|ARG)\s", s) and MASSIVE_RE.search(s):
            out.append(s.split()[1].split("=")[0])
    return out


def _compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text())


@pytest.mark.parametrize("name", ["mcp-http", "mcp-open"])
def test_the_mcp_http_service_env_names_no_massive_variable(name):
    svc = _compose()["services"][name]
    assert massive_names_in_service(svc) == []


def test_the_mcp_stdio_service_env_names_no_massive_variable_either():
    assert massive_names_in_service(_compose()["services"]["mcp"]) == []


def test_the_image_and_its_base_declare_no_massive_variable_and_keep_env_out():
    mcp_df = (BACKEND / "Dockerfile.mcp").read_text()
    assert re.search(r"(?m)^FROM cheetah-api:latest\s*$", mcp_df)
    assert massive_names_in_dockerfile(mcp_df) == []
    assert massive_names_in_dockerfile((BACKEND / "Dockerfile").read_text()) == []
    ignore = [ln.strip() for ln in (BACKEND / ".dockerignore").read_text().splitlines()]
    assert ".env" in ignore


def test_mcp_rs_reads_no_massive_variable():
    for p in sorted((BACKEND / "mcp_rs").glob("*.py")):
        assert not MASSIVE_RE.search(p.read_text()), p.name


@pytest.mark.parametrize("plant", [
    lambda s: s["environment"].update({"MASSIVE_API_KEY": "${MASSIVE_API_KEY:-}"}),
    lambda s: s["environment"].update({"MCP_X": "${MASSIVE_API_KEY}"}),
    lambda s: s.update({"env_file": ["massive.env"]}),
], ids=["key", "interpolated_value", "env_file"])
def test_NEGATIVE_a_planted_massive_variable_in_the_service_is_caught(plant):
    svc = _compose()["services"]["mcp-http"]
    svc["environment"] = dict(svc.get("environment") or {})
    plant(svc)
    assert massive_names_in_service(svc)


@pytest.mark.parametrize("line", ["ENV MASSIVE_API_KEY=x", "ARG MASSIVE_API_KEY", "env massive_key=1"])
def test_NEGATIVE_a_planted_massive_line_in_a_dockerfile_is_caught(line):
    assert massive_names_in_dockerfile((BACKEND / "Dockerfile.mcp").read_text() + "\n" + line + "\n")


@pytest.mark.skipif(not HAVE_SDK, reason="only inside the cheetah-mcp image is os.environ the image's own")
def test_inside_the_image_no_massive_variable_is_set():
    assert [k for k in os.environ if MASSIVE_RE.search(k)] == []


# ── 5. docs §2 = the built contract ────────────────────────────────────────────────────────────────────────────────
def doc_contract_violations(text: str) -> list:
    sec = text[text.index("## 2. Tool schemas"):text.index("## 3. Threat model")]
    env = sec[sec.index("### 2.1"):sec.index("### 2.2")]
    out = []
    if '"schema_version": "%s"' % E.SCHEMA_VERSION not in env:
        out.append("schema_version")
    if re.search(r'"schema_version": "(?!%s")' % re.escape(E.SCHEMA_VERSION), sec):
        out.append("an old schema_version in §2")
    status_line = next((ln for ln in env.splitlines() if ln.startswith("- STATUS ∈")), "")
    listed = re.findall(r"[a-z_]+", status_line.split("∈", 1)[-1])
    if listed != list(E.STATUSES):
        out.append("statuses")
    for st in E.ERROR_STATUSES:
        if "`%s`" % st not in env:
            out.append("error status " + st)
    for lim in E.LIMITS:
        if '"%s".' % lim not in env:
            out.append("limit " + lim[:30])
    if '"market_session"' not in env or "`market_session`" not in env:
        out.append("market_session")
    for n in (E.DATA_CAP_BYTES, E.WIRE_CAP_BYTES):
        if format(n, ",") + " B" not in env:
            out.append("cap %d" % n)
    if "no_data" not in env:
        out.append("no_data")
    return out


def test_docs_section_2_is_the_built_envelope_contract():
    assert doc_contract_violations(DOC_RO.read_text()) == []


@pytest.mark.parametrize("bad", [
    lambda t: t.replace('{ "schema_version": "2"', '{ "schema_version": "1"'),
    lambda t: t.replace(" | bad_argument | no_data`.", " | bad_argument`."),
    lambda t: t.replace('"no live quote is served; get_quote', '"live quotes are served; get_quote'),
    lambda t: t.replace('"market_session": {...} | null, ', ""),
    lambda t: t.replace("24,000 B", "200 KB"),
    lambda t: t.replace('{"schema_version": "2", "tool": "get_setup"', '{"schema_version": "1", "tool": "get_setup"'),
], ids=["schema1", "no_no_data", "limit", "no_market_session", "old_cap", "old_example"])
def test_NEGATIVE_a_drifted_section_2_is_caught(bad):
    text = DOC_RO.read_text()
    planted = bad(text)
    assert planted != text
    assert doc_contract_violations(planted)


# ── 6. the server: a raising tool answers the fixed text only (needs the SDK — the image) ────────────────────────
@unittest.skipUnless(HAVE_SDK, "needs the mcp SDK (Python >= 3.11, the image)")
class ServerErrorText(unittest.TestCase):
    def _call(self, impl, name="list_setups", args=None):
        import anyio
        from mcp_rs import server as S
        srv = S._ReadOnlyServer(S.NAME, instructions=S.INSTRUCTIONS, tools_impl=impl)
        return anyio.run(srv.call_tool, name, args or {})

    def test_NEGATIVE_a_raising_tool_sends_no_exception_text(self):
        from mcp_rs import server as S

        class Raises:
            def list_setups(self, **kw):
                raise RuntimeError("ZZTOP /app/secret/path mongodb://user:pw@host canary@example.com")
        with self.assertLogs("mcp_rs.server", level="WARNING") as cm:
            res = self._call(Raises())
        self.assertTrue(res.is_error)
        self.assertEqual([c.text for c in res.content], [S.TOOL_ERROR_TEXT])
        dumped = res.model_dump_json()
        for bad in ("ZZTOP", "/app/", "mongodb://", "canary", "RuntimeError", "Traceback"):
            self.assertNotIn(bad, dumped)
        self.assertEqual(cm.output, ["WARNING:mcp_rs.server:tool list_setups raised exc=RuntimeError"])

    def test_a_normal_tool_result_is_unchanged(self):
        from mcp_rs import server as S
        env = E.make("list_setups", "ok", data={"cards": []})

        class Fine:
            def list_setups(self, **kw):
                return env
        res = self._call(Fine())
        self.assertEqual(res.model_dump(), S.result_of(env).model_dump())

    def test_a_bad_argument_envelope_is_still_served_as_the_envelope(self):
        from mcp_rs import server as S
        env = E.make("list_setups", "bad_argument", error=E.err("unknown_key", "owner is not an argument"))

        class Bad:
            def list_setups(self, **kw):
                return env
        res = self._call(Bad())
        self.assertTrue(res.is_error)
        self.assertEqual(json.loads(res.content[0].text), env)
        self.assertNotEqual(res.content[0].text, S.TOOL_ERROR_TEXT)


def test_the_tool_error_text_names_no_class_no_path_and_server_catches_around_the_tool_call():
    src = (BACKEND / "mcp_rs" / "server.py").read_text()
    m = re.search(r'^TOOL_ERROR_TEXT = "([^"]+)"$', src, re.M)
    assert m, "TOOL_ERROR_TEXT is a plain literal"
    text = m.group(1)
    for bad in ("{", "%", "/", "exc", "Error", "Traceback"):
        assert bad not in text, bad
    tree = ast.parse(src)
    call_tool = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "call_tool")
    tries = [n for n in ast.walk(call_tool) if isinstance(n, ast.Try)]
    assert tries, "call_tool must catch around the tool call"
    seg = ast.get_source_segment(src, tries[0])
    assert "run_sync" in seg and "tool_error_result()" in seg and "type(exc).__name__" in seg
    assert "str(exc)" not in seg and "exc_info" not in seg and "log.exception" not in seg


def test_NEGATIVE_the_server_source_check_catches_an_echoing_handler():
    src = (BACKEND / "mcp_rs" / "server.py").read_text()
    bad = src.replace('log.warning("tool %s raised exc=%s", name, type(exc).__name__)',
                      'log.warning("tool %s raised %s", name, str(exc))')
    assert bad != src
    tree = ast.parse(bad)
    call_tool = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "call_tool")
    seg = ast.get_source_segment(bad, [n for n in ast.walk(call_tool) if isinstance(n, ast.Try)][0])
    assert "str(exc)" in seg
