"""🔌 Remote MCP — the request guard (BUILD SPEC mcp-http 2026-12-24 §7 WP-1). Pure stdlib; runs in the 3.9 venv.

Drives `mcp_rs.http_guard.Guard` with asyncio.run, a fake ASGI app that records calls and a fake verify.
"""
from __future__ import annotations

import ast
import asyncio
import json
import re
import threading
import unittest
from pathlib import Path

from mcp_rs import http_guard as G

TOOLS = frozenset({"list_setups", "get_setup", "source_status"})
EMAIL = "canary@example.com"
JWT = "eyJcanary.eyJcanary.sig"
PEER = "203.0.113.77"
HVALUE = "hdr-secret-QQ9"
GOOD_ORIGIN = "https://claude.ai"
MODULE = Path(G.__file__)
# 2026-12-24 (reliable MCP data): every event loop of this module is bounded, so a mutation that leaves a waiter or a
# receive() pending FAILS (asyncio.TimeoutError) instead of hanging the suite. Above any wait a passing test makes
# (the queue tests use 0.05 s waits or release at once) and below the 20 s default queue wait.
LOOP_TIMEOUT_SEC = 10.0


def run_bounded(coro, timeout: float = LOOP_TIMEOUT_SEC):
    return asyncio.run(asyncio.wait_for(coro, timeout))


ZERO_QUEUE = {"since_start_sec": 0, "queued_n": 0, "served_after_wait_n": 0,
              "wait_ms": {"p50": None, "p95": None, "max": None}, "busy": {"queue_full": 0, "wait_expired": 0},
              "left_while_queued_n": 0, "cancelled_while_queued_n": 0, "inflight": 0, "queued_now": 0}


class StubRefusal(Exception):
    def __init__(self, code, http_status):
        super().__init__(code)
        self.code, self.http_status = code, http_status


class P:
    def __init__(self, kind="user", ref="0123456789"):
        self.kind, self.ref = kind, ref


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Logs:
    def __init__(self):
        self.lines = []

    def info(self, fmt, *args):
        self.lines.append(fmt % args)


class Verify:
    def __init__(self, result=None, exc=None):
        self.calls, self.threads, self.result, self.exc = 0, [], result or P(), exc
        self._lock = threading.Lock()

    def __call__(self, headers):
        with self._lock:
            self.calls += 1
            self.threads.append(threading.current_thread().name)
        if self.exc is not None:
            raise self.exc
        return self.result(headers) if callable(self.result) else self.result


class App:
    def __init__(self, block=None, raise_exc=None, second_receive=False):
        self.calls, self.bodies, self.scopes, self.second = 0, [], [], []
        self.block, self.raise_exc, self.second_receive = block, raise_exc, second_receive
        self.entered = 0

    async def __call__(self, scope, receive, send):
        self.calls += 1
        self.scopes.append(scope)
        if scope["type"] == "lifespan":
            return
        msg = await receive()
        self.bodies.append(msg)
        if self.second_receive:
            self.second.append(await receive())
        self.entered += 1
        if self.block is not None:
            await self.block.wait()
        if self.raise_exc is not None:
            raise self.raise_exc
        out = b'{"jsonrpc":"2.0","id":1,"result":{}}'
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": out, "more_body": False})


def cfg(**kw):
    kw.setdefault("allowed_origins", (GOOD_ORIGIN,))
    return G.GuardConfig(tool_names=TOOLS, **kw)


def make(app=None, verify=None, configured=True, clock=None, certs_state=None, **cfg_kw):
    app = app or App()
    verify = verify or Verify()
    logs = Logs()
    kw = {"configured": configured, "clock": clock or Clock(), "logger": logs}
    if certs_state is not None:
        kw["certs_state"] = certs_state
    guard = G.Guard(app, verify, cfg(**cfg_kw), **kw)
    return guard, app, verify, logs


def rpc(method="tools/list", params=None, rid=1, **extra):
    d = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        d["params"] = params
    d.update(extra)
    return json.dumps(d).encode()


class Recv:
    def __init__(self, body=b"", chunks=None, after=None):
        self.calls = 0
        self.msgs = list(chunks) if chunks is not None else [{"type": "http.request", "body": body, "more_body": False}]
        self.after = after or {"type": "http.disconnect"}

    async def __call__(self):
        self.calls += 1
        if self.msgs:
            return self.msgs.pop(0)
        return self.after


def request(guard, body=b"", method="POST", path="/mcp", headers=None, ctype=b"application/json", recv=None,
            content_length=True):
    hs = [(b"cf-access-jwt-assertion", JWT.encode()), (b"x-custom", HVALUE.encode()),
          (b"user-agent", b"agent/" + HVALUE.encode())]
    if ctype is not None:
        hs.append((b"content-type", ctype))
    if content_length and recv is None:
        hs.append((b"content-length", str(len(body)).encode()))
    hs.extend(headers or [])
    scope = {"type": "http", "method": method, "path": path, "raw_path": path.encode(), "headers": hs,
             "client": (PEER, 5555), "query_string": b""}
    recv = recv or Recv(body)
    sent = []

    async def send(m):
        sent.append(m)

    async def go():
        await guard(scope, recv, send)

    run_bounded(go())
    return Resp(sent, recv)


class Resp:
    def __init__(self, sent, recv):
        self.sent, self.recv = sent, recv
        start = next((m for m in sent if m["type"] == "http.response.start"), None)
        self.status = start["status"] if start else None
        self.headers = {k.decode(): v.decode() for k, v in (start["headers"] if start else [])}
        self.body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")

    def json(self):
        return json.loads(self.body)


class GuardTestBase(unittest.TestCase):
    def setUp(self):
        self._guards = []

    def tearDown(self):
        for g in self._guards:
            g.close()

    def mk(self, **kw):
        out = make(**kw)
        self._guards.append(out[0])
        return out


class PathAndHealth(GuardTestBase):
    def test_root_maps_to_mcp(self):
        g, app, v, _ = self.mk()
        r = request(g, rpc(), path="/")
        self.assertEqual(r.status, 200)
        self.assertEqual(app.scopes[0]["path"], "/mcp")
        self.assertEqual(app.scopes[0]["raw_path"], b"/mcp")

    def test_mcp_path_reaches_app(self):
        g, app, v, _ = self.mk()
        self.assertEqual(request(g, rpc()).status, 200)
        self.assertEqual(app.calls, 1)

    def test_health_no_verify_no_app(self):
        g, app, v, _ = self.mk(certs_state=lambda: "ok")
        r = request(g, method="GET", path="/healthz")
        self.assertEqual(r.status, 200)
        # 2026-12-24 (reliable MCP data, pin predicted): health also serves the queue counters as `queue`
        self.assertEqual(r.json(), {"ok": True, "configured": True, "tools": 3, "certs": "ok", "queue": ZERO_QUEUE})
        self.assertEqual(set(r.json()), {"ok", "configured", "tools", "certs", "queue"})
        self.assertEqual((app.calls, v.calls), (0, 0))

    def test_health_certs_default_empty_and_bad_values(self):
        g, *_ = self.mk()
        self.assertEqual(request(g, method="GET", path="/healthz").json()["certs"], "empty")
        g2, *_ = self.mk(certs_state=lambda: "kid=abc")
        self.assertEqual(request(g2, method="GET", path="/healthz").json()["certs"], "empty")

        def boom():
            raise RuntimeError("x")
        g3, *_ = self.mk(certs_state=boom)
        r = request(g3, method="GET", path="/healthz")
        self.assertEqual((r.status, r.json()["certs"]), (200, "empty"))

    def test_health_post_refused(self):
        g, app, v, _ = self.mk()
        self.assertEqual(request(g, rpc(), method="POST", path="/healthz").status, 405)
        self.assertEqual((app.calls, v.calls), (0, 0))

    def test_unknown_path_404(self):
        for p in ("/x", "/mcp/", "/mcpx", "/healthz/", "//mcp", "/MCP"):
            g, app, v, _ = self.mk()
            r = request(g, rpc(), path=p)
            self.assertEqual(r.status, 404, p)
            self.assertEqual(r.json(), {"error": "not_found"})
            self.assertEqual((app.calls, v.calls), (0, 0))

    def test_not_configured(self):
        g, app, v, _ = self.mk(configured=False)
        r = request(g, rpc())
        self.assertEqual((r.status, r.json()), (503, {"error": "not_configured"}))
        self.assertEqual((app.calls, v.calls), (0, 0))
        self.assertEqual(request(g, rpc(), path="/").status, 503)
        h = request(g, method="GET", path="/healthz")
        self.assertEqual(h.json()["configured"], False)

    def test_configured_must_be_true_bool(self):
        g, app, v, _ = self.mk(configured=1)
        self.assertEqual(request(g, rpc()).status, 503)


class Auth(GuardTestBase):
    def test_missing_jwt_401_no_www_authenticate(self):
        g, app, v, _ = self.mk(verify=Verify(exc=StubRefusal("jwt_missing", 401)))
        r = request(g, rpc())
        self.assertEqual((r.status, r.json()), (401, {"error": "jwt_missing"}))
        self.assertNotIn("www-authenticate", r.headers)
        self.assertEqual(app.calls, 0)

    def test_duck_typed_refusal_status(self):
        g, app, v, _ = self.mk(verify=Verify(exc=StubRefusal("jwt_bad_aud", 403)))
        r = request(g, rpc())
        self.assertEqual((r.status, r.json()), (403, {"error": "jwt_bad_aud"}))
        self.assertEqual(app.calls, 0)

    def test_non_refusal_exception_503(self):
        g, app, v, _ = self.mk(verify=Verify(exc=RuntimeError("ZZTOP " + EMAIL)))
        r = request(g, rpc())
        self.assertEqual((r.status, r.json()), (503, {"error": "verify_error"}))
        self.assertNotIn(b"ZZTOP", r.body)
        self.assertEqual(app.calls, 0)

    def test_malformed_refusal_attrs_503(self):
        for code, status in ((EMAIL, 403), ("jwt_x", True), ("jwt_x", 200), ("jwt_x", "403"), (None, 403),
                             ("jwt_x", 999)):
            g, app, v, _ = self.mk(verify=Verify(exc=StubRefusal(code, status)))
            r = request(g, rpc())
            self.assertEqual((r.status, r.json()), (503, {"error": "verify_error"}), (code, status))
            self.assertEqual(app.calls, 0)

    def test_bad_principal_shape_503(self):
        for p in (P("admin"), P("user", "zz"), P("user", "0123456789ab"), object(), None):
            g, app, v, _ = self.mk(verify=Verify(result=lambda h, p=p: p))
            r = request(g, rpc())
            self.assertEqual(r.status, 503)
            self.assertEqual(app.calls, 0)

    def test_verify_runs_on_guard_pool(self):
        g, app, v, _ = self.mk()
        request(g, rpc())
        self.assertEqual(len(v.threads), 1)
        self.assertTrue(v.threads[0].startswith(G.VERIFY_THREAD_PREFIX), v.threads[0])

    def test_methods_other_than_post_405_after_auth(self):
        for m in ("GET", "PUT", "DELETE", "PATCH", "HEAD"):
            g, app, v, _ = self.mk()
            r = request(g, b"", method=m)
            self.assertEqual((r.status, r.json()), (405, {"error": "method_not_allowed"}), m)
            self.assertEqual(v.calls, 1)
            self.assertEqual(app.calls, 0)
            self.assertEqual(r.recv.calls, 0)

    def test_unauthenticated_get_is_401_not_405(self):
        g, app, v, _ = self.mk(verify=Verify(exc=StubRefusal("jwt_missing", 401)))
        self.assertEqual(request(g, method="GET").status, 401)


class BodyCap(GuardTestBase):
    def test_declared_length_over_cap_before_read(self):
        g, app, v, _ = self.mk()
        hs = [(b"content-length", b"65537")]
        recv = Recv(b"{}")
        r = request(g, headers=hs, recv=recv)
        self.assertEqual((r.status, r.json()), (413, {"error": "payload_too_large"}))
        self.assertEqual(recv.calls, 0)
        self.assertEqual(app.calls, 0)

    def test_chunked_70kb_mid_stream(self):
        g, app, v, _ = self.mk()
        chunks = [{"type": "http.request", "body": b" " * 10240, "more_body": True} for _ in range(7)]
        chunks.append({"type": "http.request", "body": b"{}", "more_body": False})
        recv = Recv(chunks=chunks)
        r = request(g, headers=[(b"transfer-encoding", b"chunked")], recv=recv)
        self.assertEqual(r.status, 413)
        self.assertEqual(recv.calls, 7)
        self.assertEqual(app.calls, 0)

    def test_exactly_cap_allowed(self):
        g, app, v, _ = self.mk()
        base = rpc()
        body = base + b" " * (65536 - len(base))
        self.assertEqual(len(body), 65536)
        r = request(g, body)
        self.assertEqual(r.status, 200)
        self.assertEqual(app.bodies[0]["body"], body)

    def test_one_over_cap_streamed_without_length(self):
        g, app, v, _ = self.mk()
        body = rpc() + b" " * 65536
        r = request(g, recv=Recv(body))
        self.assertEqual(r.status, 413)
        self.assertEqual(app.calls, 0)

    def test_streamed_exactly_one_byte_over_cap(self):
        g, app, v, _ = self.mk()
        base = rpc()
        body = base + b" " * (65537 - len(base))
        chunks = [{"type": "http.request", "body": body[:40000], "more_body": True},
                  {"type": "http.request", "body": body[40000:], "more_body": False}]
        r = request(g, recv=Recv(chunks=chunks))
        self.assertEqual(r.status, 413)
        self.assertEqual(app.calls, 0)

    def test_bad_or_duplicate_content_length(self):
        for hs in ([(b"content-length", b"abc")], [(b"content-length", b"-1")],
                   [(b"content-length", b"10"), (b"content-length", b"10")]):
            g, app, v, _ = self.mk()
            r = request(g, rpc(), headers=hs, content_length=False)
            self.assertEqual(r.status, 400, hs)
            self.assertEqual(app.calls, 0)

    def test_disconnect_mid_body(self):
        g, app, v, logs = self.mk()
        recv = Recv(chunks=[{"type": "http.request", "body": b"{", "more_body": True}, {"type": "http.disconnect"}])
        r = request(g, recv=recv)
        self.assertIsNone(r.status)
        self.assertEqual(app.calls, 0)
        self.assertIn("outcome=refused:client_disconnect", logs.lines[-1])


class JsonAndRpc(GuardTestBase):
    def _rpc_err(self, r, code, msg=None):
        self.assertEqual(r.status, 400)
        d = r.json()
        self.assertEqual(d["error"]["code"], code)
        if msg:
            self.assertEqual(d["error"]["message"], msg)

    def test_non_json_400(self):
        for body in (b"not json", b"", b"{", b"\xff\xfe{}", "\ufeff{}".encode("utf-8")):
            g, app, v, _ = self.mk()
            self._rpc_err(request(g, body), -32700)
            self.assertEqual(app.calls, 0)

    def test_utf16_json_refused(self):
        g, app, v, _ = self.mk()
        self._rpc_err(request(g, '{"method":"ping"}'.encode("utf-16")), -32700)
        self.assertEqual(app.calls, 0)

    def test_batch_and_non_object_400(self):
        for body in (b'[{"jsonrpc":"2.0","id":1,"method":"ping"}]', b"1", b'"x"', b"null", b"true"):
            g, app, v, _ = self.mk()
            self._rpc_err(request(g, body), -32600)
            self.assertEqual(app.calls, 0)

    def test_disallowed_methods_32601(self):
        for m in ("resources/read", "prompts/get", "logging/setLevel", "sampling/createMessage",
                  "completion/complete", "tasks/get", "subscriptions/listen", "x/unknown", "TOOLS/LIST", ""):
            g, app, v, logs = self.mk()
            self._rpc_err(request(g, rpc(m)), -32601, "method_not_found")
            self.assertEqual(app.calls, 0, m)
            self.assertIn("rpc=other", logs.lines[-1])

    def test_unknown_tool_32602(self):
        for name in ("delete_setup", "set_alert", "LIST_SETUPS", ""):
            g, app, v, logs = self.mk()
            r = request(g, rpc("tools/call", {"name": name, "arguments": {}}))
            self._rpc_err(r, -32602, "unknown_tool")
            self.assertEqual(app.calls, 0)
            self.assertIn("tool=-", logs.lines[-1])

    def test_tools_call_without_params_unknown_tool(self):
        g, app, v, _ = self.mk()
        self._rpc_err(request(g, rpc("tools/call")), -32602, "unknown_tool")
        self.assertEqual(app.calls, 0)

    def test_name_shapes_refused_not_500(self):
        for name in (["list_setups"], {"x": 1}, 7, None, True):
            g, app, v, _ = self.mk()
            r = request(g, rpc("tools/call", {"name": name}))
            self._rpc_err(r, -32602, "unknown_tool")
            self.assertEqual(app.calls, 0)

    def test_params_shapes(self):
        g, app, v, _ = self.mk()
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": ["list_setups"]}).encode()
        self._rpc_err(request(g, body), -32602, "invalid_params")
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": None}).encode()
        self._rpc_err(request(g, body), -32602, "invalid_params")
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": 7}).encode()
        self._rpc_err(request(g, body), -32600, "invalid_request")
        body = json.dumps({"jsonrpc": "2.0", "id": 1}).encode()
        self._rpc_err(request(g, body), -32600, "invalid_request")
        r = request(g, rpc("tools/call", {"name": "list_setups", "arguments": "ZZTOP"}))
        self._rpc_err(r, -32602, "bad_arguments")
        r = request(g, rpc("tools/call", {"name": "list_setups", "arguments": ["a"]}))
        self._rpc_err(r, -32602, "bad_arguments")
        self.assertEqual(app.calls, 0)

    def test_rpc_id_echo_is_bounded(self):
        g, app, v, _ = self.mk()
        r = request(g, rpc("prompts/get", rid="abc"))
        self.assertEqual(r.json()["id"], "abc")
        r = request(g, rpc("prompts/get", rid="x" * 500))
        self.assertIsNone(r.json()["id"])
        r = request(g, rpc("prompts/get", rid={"a": 1}))
        self.assertIsNone(r.json()["id"])

    def test_strict_json(self):
        bodies = (b'{"jsonrpc":"2.0","id":1,"method":"tools/list","method":"resources/read"}',
                  b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_setups","name":"x"}}',
                  b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"a":NaN}}',
                  b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"a":Infinity}}',
                  b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"a":-Infinity}}',
                  b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"a":1e400}}',
                  b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"a":{"b":{"c":1,"c":2}}}}')
        for body in bodies:
            g, app, v, _ = self.mk()
            self._rpc_err(request(g, body), -32700, "parse_error")
            self.assertEqual(app.calls, 0, body)

    def test_deep_nesting_is_parse_error_not_crash(self):
        g, app, v, _ = self.mk()
        body = b'{"method":"ping","params":{"a":' + b"[" * 30000 + b"]" * 30000 + b"}}"
        self._rpc_err(request(g, body), -32700)
        self.assertEqual(app.calls, 0)

    def test_allowed_methods_reach_app_with_identical_bytes(self):
        for m in sorted(G.ALLOWED_METHODS):
            g, app, v, logs = self.mk()
            body = b'{"jsonrpc":"2.0","id":1,  "method":"%s" , "params":{"k":[1,2.5,"\\u00e9"]}}' % m.encode()
            if m == "tools/call":
                body = b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_setups",' \
                       b'"arguments":{"board":"gajjala"}}}'
            r = request(g, body)
            self.assertEqual(r.status, 200, m)
            self.assertEqual(app.calls, 1, m)
            self.assertEqual(app.bodies[0], {"type": "http.request", "body": body, "more_body": False})
            self.assertIn("rpc=%s " % m, logs.lines[-1])

    def test_allowed_method_list_is_the_spec_list(self):
        self.assertEqual(G.ALLOWED_METHODS, frozenset({
            "initialize", "server/discover", "ping", "tools/list", "tools/call", "resources/list",
            "resources/templates/list", "prompts/list", "notifications/initialized", "notifications/cancelled",
            "notifications/roots/list_changed"}))


class OriginAndContentType(GuardTestBase):
    def test_bad_origin_403_before_body(self):
        g, app, v, _ = self.mk()
        recv = Recv(rpc())
        r = request(g, headers=[(b"origin", b"https://evil.example")], recv=recv)
        self.assertEqual((r.status, r.json()), (403, {"error": "origin_refused"}))
        self.assertEqual((app.calls, recv.calls), (0, 0))

    def test_two_origins_403(self):
        g, app, v, _ = self.mk()
        r = request(g, rpc(), headers=[(b"origin", GOOD_ORIGIN.encode()), (b"origin", GOOD_ORIGIN.encode())])
        self.assertEqual(r.status, 403)
        self.assertEqual(app.calls, 0)

    def test_origin_must_match_exactly(self):
        for o in (b"https://claude.ai/", b"https://CLAUDE.ai", b"http://claude.ai", b"https://claude.ai.evil.com",
                  b"null", b"", b"*"):
            g, app, v, _ = self.mk()
            self.assertEqual(request(g, rpc(), headers=[(b"origin", o)]).status, 403, o)
            self.assertEqual(app.calls, 0)

    def test_no_allowed_origins_refuses_any_origin(self):
        g, app, v, _ = self.mk(allowed_origins=())
        self.assertEqual(request(g, rpc(), headers=[(b"origin", GOOD_ORIGIN.encode())]).status, 403)
        self.assertEqual(request(g, rpc()).status, 200)

    def test_absent_origin_and_listed_origin_pass(self):
        g, app, v, _ = self.mk()
        self.assertEqual(request(g, rpc()).status, 200)
        self.assertEqual(request(g, rpc(), headers=[(b"origin", GOOD_ORIGIN.encode())]).status, 200)
        self.assertEqual(app.calls, 2)

    def test_bad_content_types_415(self):
        for ct in (b"text/plain", b"application/x-www-form-urlencoded", b"multipart/form-data; boundary=x", None,
                   b"application/jsonx", b"application/json-seq", b""):
            g, app, v, _ = self.mk()
            recv = Recv(rpc())
            r = request(g, ctype=ct, recv=recv)
            self.assertEqual((r.status, r.json()), (415, {"error": "unsupported_media_type"}), ct)
            self.assertEqual((app.calls, recv.calls), (0, 0))

    def test_two_content_types_415(self):
        g, app, v, _ = self.mk()
        r = request(g, rpc(), headers=[(b"content-type", b"application/json")])
        self.assertEqual(r.status, 415)
        self.assertEqual(app.calls, 0)

    def test_json_with_params_passes(self):
        for ct in (b"application/json; charset=utf-8", b"Application/JSON", b"application/json"):
            g, app, v, _ = self.mk()
            self.assertEqual(request(g, rpc(), ctype=ct).status, 200, ct)


class RateLimits(GuardTestBase):
    def test_principal_bucket_21st_429_then_refill(self):
        clock = Clock()
        g, app, v, _ = self.mk(clock=clock, pre_auth_cap=1000)
        for _ in range(20):
            self.assertEqual(request(g, rpc()).status, 200)
        r = request(g, rpc())
        self.assertEqual((r.status, r.json()), (429, {"error": "rate_limited"}))
        self.assertTrue(r.headers["retry-after"].isdigit())
        self.assertGreaterEqual(int(r.headers["retry-after"]), 1)
        self.assertEqual(app.calls, 20)
        clock.t += 2.0
        self.assertEqual(request(g, rpc()).status, 200)
        self.assertEqual(request(g, rpc()).status, 429)

    def test_second_principal_unaffected(self):
        who = {"p": P(ref="aaaaaaaaaa")}
        g, app, v, _ = self.mk(verify=Verify(result=lambda h: who["p"]), pre_auth_cap=1000)
        for _ in range(20):
            request(g, rpc())
        self.assertEqual(request(g, rpc()).status, 429)
        who["p"] = P(kind="svc", ref="bbbbbbbbbb")
        self.assertEqual(request(g, rpc()).status, 200)

    def test_same_ref_different_kind_is_a_different_bucket(self):
        who = {"p": P("user", "aaaaaaaaaa")}
        g, *_ = self.mk(verify=Verify(result=lambda h: who["p"]), pre_auth_cap=1000)
        for _ in range(21):
            request(g, rpc())
        who["p"] = P("svc", "aaaaaaaaaa")
        self.assertEqual(request(g, rpc()).status, 200)

    def test_global_bucket_trips_across_principals(self):
        n = {"i": 0}

        def nxt(h):
            n["i"] += 1
            return P(ref="%010x" % n["i"])
        g, app, v, _ = self.mk(verify=Verify(result=nxt), pre_auth_cap=1000)
        codes = [request(g, rpc()).status for _ in range(61)]
        self.assertEqual(codes[:60], [200] * 60)
        r = request(g, rpc())
        self.assertEqual((r.status, r.json()), (429, {"error": "global_rate_limited"}))
        self.assertIn("retry-after", r.headers)

    def test_table_bounded(self):
        n = {"i": 0}

        def nxt(h):
            n["i"] += 1
            return P(ref="%010x" % n["i"])
        clock = Clock()
        g, app, v, _ = self.mk(verify=Verify(result=nxt), clock=clock, pre_auth_cap=100000, global_cap=100000)
        for _ in range(2000):
            request(g, rpc())
        self.assertLessEqual(g.principal_table_size, G.PRINCIPAL_TABLE_MAX)
        self.assertEqual(g.principal_table_size, 1024)

    def test_pre_auth_bucket_does_not_call_verify(self):
        g, app, v, _ = self.mk(verify=Verify(exc=StubRefusal("jwt_missing", 401)))
        codes = [request(g, rpc()).status for _ in range(21)]
        self.assertEqual(codes[:20], [401] * 20)
        self.assertEqual(codes[20], 429)
        self.assertEqual(v.calls, 20)
        r = request(g, rpc())
        self.assertEqual((r.json(), r.headers["retry-after"]), ({"error": "pre_auth_rate_limited"}, "1"))

    def test_pre_auth_refills(self):
        clock = Clock()
        g, app, v, _ = self.mk(verify=Verify(exc=StubRefusal("jwt_missing", 401)), clock=clock)
        for _ in range(21):
            request(g, rpc())
        clock.t += 0.1
        self.assertEqual(request(g, rpc()).status, 401)

    def test_principal_bucket_counts_refused_methods(self):
        g, app, v, _ = self.mk(pre_auth_cap=1000)
        codes = [request(g, rpc("resources/read")).status for _ in range(21)]
        self.assertEqual(codes, [400] * 20 + [429])
        self.assertEqual(app.calls, 0)

    def test_health_and_404_do_not_take_tokens(self):
        g, app, v, _ = self.mk(verify=Verify(exc=StubRefusal("jwt_missing", 401)))
        for _ in range(50):
            request(g, method="GET", path="/healthz")
            request(g, path="/nope")
        self.assertEqual(request(g, rpc()).status, 401)


class Blocker:
    """An asyncio.Event made lazily inside the running loop (none at import: Python 3.9 binds the loop)."""

    def __init__(self):
        self.ev = None

    async def wait(self):
        if self.ev is None:
            self.ev = asyncio.Event()
        await self.ev.wait()

    def set(self):
        if self.ev is None:
            self.ev = asyncio.Event()
        self.ev.set()


class HoldRecv:
    """The body, then a receive() that BLOCKS (as uvicorn's does after the body) until `release` is set."""

    def __init__(self, body, release=None, after=None):
        self.body, self.release, self.sent_body = body, release, False
        self.after = after or {"type": "http.disconnect"}

    async def __call__(self):
        if not self.sent_body:
            self.sent_body = True
            return {"type": "http.request", "body": self.body, "more_body": False}
        if self.release is None:
            await asyncio.sleep(3600)
        await self.release.wait()
        return self.after


async def _one(g, recv=None):
    sent = []

    async def send(m):
        sent.append(m)
    body = rpc()
    scope = {"type": "http", "method": "POST", "path": "/mcp", "raw_path": b"/mcp",
             "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
             "client": (PEER, 1)}
    await g(scope, recv or HoldRecv(body), send)
    return Resp(sent, None)


async def _until(cond, tries=400):
    for _ in range(tries):
        if cond():
            return
        await asyncio.sleep(0.005)
    raise AssertionError("condition never held")


class InFlight(GuardTestBase):
    def _run_concurrent(self, g, n, block, app):
        results = []

        async def one():
            sent = []

            async def send(m):
                sent.append(m)
            body = rpc()
            scope = {"type": "http", "method": "POST", "path": "/mcp", "raw_path": b"/mcp",
                     "headers": [(b"content-type", b"application/json"),
                                 (b"content-length", str(len(body)).encode())], "client": (PEER, 1)}
            try:
                await g(scope, Recv(body), send)
            except Exception as e:                                  # noqa: BLE001
                results.append(type(e).__name__)
                return
            results.append(Resp(sent, None))

        async def go():
            tasks = [asyncio.ensure_future(one()) for _ in range(n - 1)]
            for _ in range(200):
                if app.entered >= n - 1:
                    break
                await asyncio.sleep(0.01)
            self.assertEqual(app.entered, n - 1)
            await one()
            fifth = results[-1]
            block.set()
            await asyncio.gather(*tasks)
            return fifth

        return run_bounded(go()), results

    def test_fifth_concurrent_waits_and_returns_200(self):
        """spec mcp-ctx §3.2 (pin predicted): the 5th call no longer gets an instant 503 — it queues and is served."""
        g, app, v, logs = self.mk(pre_auth_cap=1000, bucket_cap=1000, global_cap=1000)
        blk = Blocker()
        app.block = blk

        async def go():
            tasks = [asyncio.ensure_future(_one(g)) for _ in range(5)]
            await _until(lambda: app.entered >= 4 and g.queued == 1)
            self.assertEqual((app.entered, g.inflight, g.queued), (4, 4, 1))
            blk.set()
            return await asyncio.gather(*tasks)
        res = run_bounded(go())
        self.assertEqual([r.status for r in res], [200] * 5)
        self.assertEqual((g.inflight, g.queued, app.entered), (0, 0, 5))
        waits = [int(re.search(r"wait_ms=(\d+)", ln).group(1)) for ln in logs.lines]
        self.assertEqual(len(waits), 5)

    def test_NEGATIVE_the_13th_gets_503_busy_with_retry_after(self):
        g, app, v, logs = self.mk(pre_auth_cap=1000, bucket_cap=1000, global_cap=1000)
        blk = Blocker()
        app.block = blk

        async def go():
            tasks = [asyncio.ensure_future(_one(g)) for _ in range(12)]
            await _until(lambda: app.entered >= 4 and g.queued == 8)
            self.assertEqual((g.inflight, g.queued), (4, 8))
            thirteenth = await _one(g)
            blk.set()
            return thirteenth, await asyncio.gather(*tasks)
        thirteenth, res = run_bounded(go())
        self.assertEqual(thirteenth.status, 503)
        self.assertEqual(thirteenth.json(), {"error": "busy"})
        self.assertTrue(thirteenth.headers["retry-after"].isdigit())
        self.assertEqual([r.status for r in res], [200] * 12)
        self.assertEqual(app.entered, 12)
        self.assertEqual((g.inflight, g.queued), (0, 0))
        self.assertEqual(sum("outcome=refused:busy" in ln for ln in logs.lines), 1)
        app.block = None
        self.assertEqual(request(g, rpc()).status, 200)

    def test_NEGATIVE_an_expired_wait_is_503_busy_and_never_builds(self):
        g, app, v, logs = self.mk(queue_wait=0.05)
        blk = Blocker()
        app.block = blk

        async def go():
            tasks = [asyncio.ensure_future(_one(g)) for _ in range(4)]
            await _until(lambda: app.entered >= 4)
            late = await _one(g)
            blk.set()
            await asyncio.gather(*tasks)
            return late
        late = run_bounded(go())
        self.assertEqual((late.status, late.json()), (503, {"error": "busy"}))
        self.assertEqual(app.entered, 4)
        self.assertEqual((g.inflight, g.queued), (0, 0))
        self.assertIn("outcome=refused:busy", "\n".join(logs.lines))

    def test_NEGATIVE_a_cancelled_waiter_frees_its_place(self):
        g, app, v, logs = self.mk(pre_auth_cap=1000, bucket_cap=1000, global_cap=1000)
        blk = Blocker()
        app.block = blk

        async def go():
            tasks = [asyncio.ensure_future(_one(g)) for _ in range(12)]
            await _until(lambda: app.entered >= 4 and g.queued == 8)
            victim = tasks[-1]
            victim.cancel()
            await _until(lambda: g.queued == 7)
            refill = asyncio.ensure_future(_one(g))             # takes the freed place: queued, not 503
            await _until(lambda: g.queued == 8)
            over = await _one(g)
            blk.set()
            others = await asyncio.gather(*tasks[:-1], refill)
            return victim, over, others
        victim, over, others = run_bounded(go())
        self.assertTrue(victim.cancelled() or isinstance(victim.result(), str))
        self.assertEqual(over.status, 503)
        self.assertEqual([r.status for r in others], [200] * 12)
        self.assertEqual(app.entered, 12)
        self.assertEqual((g.inflight, g.queued), (0, 0))
        self.assertIn("outcome=refused:cancelled", "\n".join(logs.lines))

    def test_NEGATIVE_a_client_that_disconnects_while_queued_frees_its_place_and_no_build_runs(self):
        g, app, v, logs = self.mk(pre_auth_cap=1000, bucket_cap=1000, global_cap=1000)
        blk = Blocker()
        app.block = blk

        async def go():
            tasks = [asyncio.ensure_future(_one(g)) for _ in range(4)]
            await _until(lambda: app.entered >= 4)
            gone = asyncio.Event()
            leaver = asyncio.ensure_future(_one(g, recv=HoldRecv(rpc(), release=gone)))
            await _until(lambda: g.queued == 1)
            stayer = asyncio.ensure_future(_one(g))
            await _until(lambda: g.queued == 2)
            gone.set()                                          # the client leaves while queued
            await _until(lambda: leaver.done())
            self.assertEqual(g.queued, 1)
            blk.set()
            return await leaver, await stayer, await asyncio.gather(*tasks)
        left, stayed, firsts = run_bounded(go())
        self.assertIsNone(left.status)                          # nothing sent to a client that is gone
        self.assertEqual(stayed.status, 200)
        self.assertEqual([r.status for r in firsts], [200] * 4)
        self.assertEqual(app.entered, 5)                        # the leaver never reached the app
        self.assertEqual((g.inflight, g.queued), (0, 0))
        self.assertEqual(sum("outcome=refused:client_disconnect" in ln for ln in logs.lines), 1)

    def test_a_disconnect_and_a_grant_together_disconnect_wins_and_the_slot_moves_on(self):
        g, app, v, logs = self.mk()
        g._inflight = g.cfg.max_inflight                       # every slot held by a caller outside this test

        async def go():
            gone = asyncio.Event()
            leaver = asyncio.ensure_future(_one(g, recv=HoldRecv(rpc(), release=gone)))
            await _until(lambda: g.queued == 1)
            stayer = asyncio.ensure_future(_one(g))
            await _until(lambda: g.queued == 2)
            gone.set()
            g._release()                                        # grant to the leaver in the same loop turn
            await _until(lambda: leaver.done())
            return await leaver, await stayer
        left, stayed = run_bounded(go())
        self.assertIsNone(left.status)
        self.assertEqual(stayed.status, 200)
        self.assertEqual(app.entered, 1)
        self.assertEqual((g.inflight, g.queued), (g.cfg.max_inflight - 1, 0))

    def test_a_message_received_while_queued_is_handed_to_the_app(self):
        app = App(second_receive=True)
        g, _, v, _ = self.mk(app=app)
        g._inflight = g.cfg.max_inflight

        async def go():
            gone = asyncio.Event()
            t = asyncio.ensure_future(_one(g, recv=HoldRecv(rpc(), release=gone, after={"type": "http.disconnect",
                                                                                         "marker": "late"})))
            await _until(lambda: g.queued == 1)
            g._release()                                        # the slot wins first …
            await _until(lambda: app.entered == 1 or len(app.bodies) == 1)
            gone.set()                                          # … then the pending receive() resolves
            return await t
        r = run_bounded(go())
        self.assertEqual(r.status, 200)
        self.assertEqual(app.second, [{"type": "http.disconnect", "marker": "late"}])

    def test_NEGATIVE_a_queued_call_never_skips_auth_or_the_buckets(self):
        g, app, v, _ = self.mk(verify=Verify(exc=StubRefusal("jwt_missing", 401)))
        g._inflight = g.cfg.max_inflight                        # full: a call that got past auth would queue
        self.assertEqual(request(g, rpc()).status, 401)
        self.assertEqual((g.queued, app.calls), (0, 0))
        g2, app2, v2, _ = self.mk(bucket_cap=1)
        g2._inflight = g2.cfg.max_inflight
        g2._take_principal("user:0123456789")                  # the principal's one token is gone
        self.assertEqual(request(g2, rpc()).status, 429)
        self.assertEqual((g2.queued, app2.calls), (0, 0))
        g3, app3, v3, _ = self.mk()
        g3._inflight = g3.cfg.max_inflight
        self.assertEqual(request(g3, rpc("tools/call", {"name": "set_alert"})).status, 400)
        self.assertEqual((g3.queued, app3.calls), (0, 0))

    def test_the_audit_line_carries_wait_ms(self):
        g, app, v, logs = self.mk()
        request(g, rpc())
        self.assertRegex(logs.lines[-1], r" ms=\d+ wait_ms=0 resp_bytes=\d+$")

    def test_slot_frees_after_app_error(self):
        g, app, v, logs = self.mk(app=App(raise_exc=RuntimeError("ZZTOP")))
        with self.assertRaises(RuntimeError):
            request(g, rpc())
        self.assertEqual(g.inflight, 0)
        self.assertIn("outcome=refused:app_error", logs.lines[-1])
        self.assertNotIn("ZZTOP", logs.lines[-1])

    def test_slot_frees_after_cancel(self):
        g, app, v, logs = self.mk()

        class Forever:
            async def wait(self):
                await asyncio.sleep(3600)
        app.block = Forever()

        async def go():
            body = rpc()
            scope = {"type": "http", "method": "POST", "path": "/mcp", "raw_path": b"/mcp",
                     "headers": [(b"content-type", b"application/json")], "client": (PEER, 1)}

            async def send(m):
                pass
            t = asyncio.ensure_future(g(scope, Recv(body), send))
            for _ in range(200):
                if app.entered:
                    break
                await asyncio.sleep(0.01)
            self.assertEqual(g.inflight, 1)
            t.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await t
        run_bounded(go())
        self.assertEqual(g.inflight, 0)
        self.assertIn("outcome=refused:cancelled", logs.lines[-1])


class Replay(GuardTestBase):
    def test_replay_and_headers(self):
        app = App(second_receive=True)
        g, _, v, _ = self.mk(app=app)
        body = rpc()
        chunks = [{"type": "http.request", "body": body[:5], "more_body": True},
                  {"type": "http.request", "body": body[5:], "more_body": False}]
        recv = Recv(chunks=chunks, after={"type": "http.disconnect", "marker": "upstream"})
        r = request(g, headers=[(b"transfer-encoding", b"chunked"), (b"content-length", b"3")], recv=recv,
                    content_length=False)
        self.assertEqual(r.status, 200)
        self.assertEqual(app.bodies[0], {"type": "http.request", "body": body, "more_body": False})
        self.assertEqual(app.second[0], {"type": "http.disconnect", "marker": "upstream"})
        hs = app.scopes[0]["headers"]
        self.assertEqual([v for k, v in hs if k == b"content-length"], [str(len(body)).encode()])
        self.assertEqual([k for k, v in hs if k == b"transfer-encoding"], [])

    def test_scope_not_mutated(self):
        g, app, v, _ = self.mk()
        body = rpc()
        hs = [(b"content-type", b"application/json"), (b"transfer-encoding", b"chunked")]
        scope = {"type": "http", "method": "POST", "path": "/", "raw_path": b"/", "headers": list(hs)}

        async def send(m):
            pass
        run_bounded(g(scope, Recv(body), send))
        self.assertEqual(scope["headers"], hs)
        self.assertEqual(scope["path"], "/")
        self.assertIsNot(app.scopes[0], scope)

    def test_response_counted_in_audit(self):
        g, app, v, logs = self.mk()
        request(g, rpc())
        self.assertIn("http=200 outcome=ok", logs.lines[-1])
        self.assertIn("resp_bytes=%d" % len(b'{"jsonrpc":"2.0","id":1,"result":{}}'), logs.lines[-1])


class Audit(GuardTestBase):
    def _assert_clean(self, line):
        for s in (EMAIL, "eyJcanary", HVALUE, "ZZTOP", PEER, "peer=", "claude.ai", "evil"):
            self.assertNotIn(s, line)

    def test_ok_line_shape(self):
        g, app, v, logs = self.mk(verify=Verify(result=P("user", "abcdef0123")))
        request(g, rpc("tools/call", {"name": "list_setups", "arguments": {"board": "ZZTOP", "who": EMAIL}}))
        line = logs.lines[-1]
        self.assertRegex(line, r"^mcp_http rid=[0-9a-f]{8} principal=user:abcdef0123 rpc=tools/call "
                               r"tool=list_setups http=200 outcome=ok ms=\d+ wait_ms=\d+ resp_bytes=\d+$")
        self._assert_clean(line)

    def test_refused_lines_clean(self):
        cases = [
            (dict(verify=Verify(exc=StubRefusal("jwt_missing", 401))), {}, "refused:jwt_missing", "none:-"),
            (dict(verify=Verify(exc=RuntimeError("ZZTOP " + EMAIL))), {}, "refused:verify_error", "none:-"),
            ({}, {"headers": [(b"origin", b"https://evil.ZZTOP.example")]}, "refused:origin_refused", "user:"),
            ({}, {"body": rpc("tools/call", {"name": "ZZTOP" + EMAIL})}, "refused:unknown_tool", "user:"),
            ({}, {"body": rpc("ZZTOP/" + EMAIL)}, "refused:method_not_found", "user:"),
            ({}, {"body": b"ZZTOP " + EMAIL.encode()}, "refused:parse_error", "user:"),
        ]
        for mk_kw, req_kw, outcome, principal in cases:
            g, app, v, logs = self.mk(**mk_kw)
            req_kw.setdefault("body", rpc())
            request(g, **req_kw)
            self.assertEqual(len(logs.lines), 1)
            line = logs.lines[-1]
            self.assertIn("outcome=" + outcome, line)
            self.assertIn("principal=" + principal, line)
            self._assert_clean(line)

    def test_health_and_404_logged(self):
        g, app, v, logs = self.mk()
        request(g, method="GET", path="/healthz")
        request(g, path="/x")
        self.assertIn("http=200 outcome=ok", logs.lines[0])
        self.assertIn("http=404 outcome=refused:not_found", logs.lines[1])

    def test_default_logger_is_module_logger(self):
        guard = G.Guard(App(), Verify(), cfg(), configured=True)
        self._guards.append(guard)
        self.assertIs(guard._log, G.log)
        self.assertEqual(G.log.name, "mcp_rs.http_guard")


class ScopeTypes(GuardTestBase):
    def test_lifespan_passthrough_untouched(self):
        g, app, v, _ = self.mk()
        scope = {"type": "lifespan", "asgi": {"version": "3.0"}}
        seen = {}

        async def recv():
            return {"type": "lifespan.startup"}

        async def send(m):
            pass

        async def fake_app(s, r, se):
            seen.update(scope=s, recv=r, send=se)
        g.app = fake_app
        run_bounded(g(scope, recv, send))
        self.assertIs(seen["scope"], scope)
        self.assertIs(seen["recv"], recv)
        self.assertIs(seen["send"], send)
        self.assertEqual(v.calls, 0)

    def test_websocket_closed_1008(self):
        g, app, v, _ = self.mk()
        sent = []

        async def send(m):
            sent.append(m)

        async def recv():
            return {"type": "websocket.connect"}
        scope = {"type": "websocket", "path": "/mcp", "headers": [(b"cf-access-jwt-assertion", JWT.encode())]}
        run_bounded(g(scope, recv, send))
        self.assertEqual(sent, [{"type": "websocket.close", "code": 1008}])
        self.assertEqual((app.calls, v.calls), (0, 0))

    def test_unknown_scope_type_dropped(self):
        for t in ("http2", "webtransport", None):
            g, app, v, _ = self.mk()
            sent = []

            async def send(m):
                sent.append(m)

            async def recv():
                return {}
            run_bounded(g({"type": t, "path": "/mcp"}, recv, send))
            self.assertEqual((app.calls, v.calls, sent), (0, 0, []))


class Config(unittest.TestCase):
    def test_defaults_match_spec(self):
        c = G.GuardConfig(tool_names=TOOLS)
        self.assertEqual((c.max_body, c.pre_auth_cap, c.pre_auth_refill, c.bucket_cap, c.bucket_refill, c.global_cap,
                          c.global_refill, c.max_inflight, c.verify_workers, c.mcp_path, c.health_path,
                          c.allowed_origins),
                         (65536, 20, 10.0, 20, 0.5, 60, 2.0, 4, 2, "/mcp", "/healthz", ()))

    def test_queue_defaults_and_env_names(self):
        c = G.GuardConfig(tool_names=TOOLS)
        self.assertEqual((c.max_queue, c.queue_wait), (8, 20.0))
        self.assertEqual(G.ENV_KEYS["MCP_HTTP_MAX_QUEUE"], ("max_queue", int))
        self.assertEqual(G.ENV_KEYS["MCP_HTTP_QUEUE_WAIT"], ("queue_wait", float))
        e = G.GuardConfig.from_env({"MCP_HTTP_MAX_QUEUE": "3", "MCP_HTTP_QUEUE_WAIT": "2.5"}, tool_names=TOOLS)
        self.assertEqual((e.max_queue, e.queue_wait), (3, 2.5))
        self.assertLess(c.max_inflight + c.max_queue, 16)        # under uvicorn limit_concurrency (http.UVICORN_KW)

    def test_NEGATIVE_bad_queue_values(self):
        for kw in ({"max_queue": 0}, {"max_queue": True}, {"queue_wait": 0}, {"queue_wait": float("nan")}):
            with self.assertRaises(ValueError, msg=kw):
                G.GuardConfig(tool_names=TOOLS, **kw)
        bad = G.GuardConfig.from_env({"MCP_HTTP_MAX_QUEUE": "-1", "MCP_HTTP_QUEUE_WAIT": "inf"}, tool_names=TOOLS)
        self.assertEqual((bad.max_queue, bad.queue_wait), (8, 20.0))

    def test_NEGATIVE_no_asyncio_primitive_is_created_in_init(self):
        tree = ast.parse(MODULE.read_text())
        init = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "__init__"
                    and any(isinstance(a, ast.arg) and a.arg == "verify" for a in n.args.args))
        src = ast.get_source_segment(MODULE.read_text(), init)
        self.assertIn("self._waiters", src)
        for prim in ("asyncio.", "Event(", "Queue(", "Semaphore(", "Condition(", "create_future"):
            self.assertNotIn(prim, src)

    def test_tool_names_required(self):
        with self.assertRaises(TypeError):
            G.GuardConfig()                                         # noqa — no default by design
        with self.assertRaises(ValueError):
            G.GuardConfig(tool_names=frozenset())
        with self.assertRaises(ValueError):
            G.GuardConfig(tool_names=frozenset({1}))

    def test_bad_limits_raise(self):
        for kw in ({"max_body": 0}, {"bucket_refill": 0}, {"global_refill": float("inf")}, {"max_inflight": True},
                   {"verify_workers": -1}, {"pre_auth_cap": 2.5}):
            with self.assertRaises(ValueError, msg=kw):
                G.GuardConfig(tool_names=TOOLS, **kw)

    def test_from_env(self):
        c = G.GuardConfig.from_env({"MCP_HTTP_MAX_BODY": " 1024 ", "MCP_HTTP_BUCKET_REFILL": "1.5",
                                    "MCP_HTTP_MAX_INFLIGHT": "2"}, tool_names=TOOLS, allowed_origins=[GOOD_ORIGIN])
        self.assertEqual((c.max_body, c.bucket_refill, c.max_inflight, c.allowed_origins),
                         (1024, 1.5, 2, (GOOD_ORIGIN,)))
        self.assertEqual(c.tool_names, TOOLS)

    def test_from_env_invalid_keeps_default(self):
        bad = {"MCP_HTTP_MAX_BODY": "0", "MCP_HTTP_PRE_AUTH_CAP": "-5", "MCP_HTTP_BUCKET_CAP": "1e9",
               "MCP_HTTP_BUCKET_REFILL": "nan", "MCP_HTTP_GLOBAL_REFILL": "inf", "MCP_HTTP_MAX_INFLIGHT": "4\n5",
               "MCP_HTTP_VERIFY_WORKERS": "", "MCP_HTTP_GLOBAL_CAP": "abc", "MCP_HTTP_PRE_AUTH_REFILL": "0.0"}
        c = G.GuardConfig.from_env(bad, tool_names=TOOLS)
        self.assertEqual(c, G.GuardConfig(tool_names=TOOLS))
        self.assertEqual(G.GuardConfig.from_env(None, tool_names=TOOLS), G.GuardConfig(tool_names=TOOLS))

    def test_from_env_requires_tool_names(self):
        with self.assertRaises(TypeError):
            G.GuardConfig.from_env({})                              # noqa — keyword-only, required


class ModuleHygiene(unittest.TestCase):
    STDLIB_OK = {"__future__", "asyncio", "json", "logging", "math", "re", "secrets", "threading", "time",
                 "collections", "concurrent.futures", "dataclasses", "typing",
                 "hashlib", "ipaddress"}                # 2026-12-29: the open-mode ref (stdlib only, as before)

    def test_imports_nothing_from_mcp_rs_or_frameworks(self):
        tree = ast.parse(MODULE.read_text())
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0, "relative import in http_guard")
                mods.add(node.module)
        self.assertTrue(mods <= self.STDLIB_OK, mods - self.STDLIB_OK)
        src = MODULE.read_text()
        for banned in ("mcp_rs", "starlette", "Refusal", "pymongo", "uvicorn"):
            self.assertNotIn("import " + banned, src)
            self.assertNotIn("from " + banned, src)

    def test_no_www_authenticate_anywhere(self):
        self.assertNotIn("www-authenticate", MODULE.read_text().lower())


if __name__ == "__main__":
    unittest.main()
