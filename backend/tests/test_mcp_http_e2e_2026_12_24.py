"""🔌 Remote MCP — the Streamable-HTTP entry end to end (BUILD SPEC mcp-http 2026-12-24 §7 WP-3).

Ajay 2026-12-24: "I need our data to be accessed by agents directly through MCP instead of APP whcih is too slow now".

Two halves:
1. SDK-free (runs in the repo's 3.9 venv too): the one-engine AST checks (`server.main` and `http.main` both call
   `prepare_runtime`; the set-up lives only there; `http.py` defines no tool and imports no builder), the §2.7 log
   filter, the pinned uvicorn arguments (C2) and the port parsing.
2. The image stack (`mcp`, uvicorn, PyJWT, cryptography; SKIPPED where any is missing — run it in the image, see the
   spec §7 runner): the REAL `http.app_from_env` wiring (`access_jwt.Verifier` with a test RSA key behind a fake
   cert fetch + the real `http_guard.Guard` + the real `server.build_server(tools_impl=CountingTools)`) on uvicorn,
   127.0.0.1:<ephemeral>, driven by raw `http.client` requests and by the image's real `mcp` client (C11).
   All server-side log output of the module is captured by `http.configure_logging(stream=CAPTURE)` and checked for
   the sentinels last (C10).

The real SDK client: `mcp.Client(streamable_http_client(url, http_client=create_mcp_http_client(headers=...)))` in
its default `mode="auto"` — `create_mcp_http_client(headers=)` is the mcp==2.4.1 entry point that carries the test
JWT and the public Host (recorded per the spec).
"""
from __future__ import annotations

import ast
import asyncio
import io
import json
import logging
import re
import time
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
HTTP_PY = BACKEND / "mcp_rs" / "http.py"
SERVER_PY = BACKEND / "mcp_rs" / "server.py"
NAMES = sorted(["list_setups", "get_setup", "source_status", "list_signal_events", "get_entry_context",
                "get_ticker_context", "get_breakout_history", "get_quote", "list_board", "get_scan_rules"])
HEALTH_KEYS = {"ok", "configured", "tools", "certs", "queue"}   # `queue` 2026-12-24 (pin predicted)

try:
    import cryptography  # noqa: F401
    import jwt  # noqa: F401
    import mcp  # noqa: F401
    import uvicorn  # noqa: F401
    HAVE_STACK = True
except Exception:                                                   # noqa: BLE001 — the 3.9 venv has none of these
    HAVE_STACK = False

from mcp_rs import http as H                                        # noqa: E402 — SDK-free at import (lazy inside)

CAPTURE = io.StringIO()
_SAVED = {}


# Hermetic (2026-12-24, reliable MCP data): in a FULL run an earlier test starts uvicorn with its DEFAULT log_config
# (tests/test_depth_api_2026_11_29.py: `uvicorn.Config(..., log_level="critical")` → dictConfig(LOGGING_CONFIG)), which
# leaves the `uvicorn` logger with its own stderr handler and propagate=False for the rest of the process — so a
# `uvicorn.error` record never reached the one root handler (`exc=KeyError` missing). `mcp_rs.http.main` passes
# log_config=None, so production never has that state. Every logger these tests use is saved, reset to a plain
# propagating logger, and restored.
LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access", "x", "mcp", "mcp.server", "mcp.server.streamable_http",
           "mcp_rs", "mcp_rs.http", "mcp_rs.http_guard", "mcp_rs.server", "e2e.unfiltered")


def _save_logging():
    root = logging.getLogger()
    named = {}
    for name in LOGGERS:
        lg = logging.getLogger(name)
        named[name] = (list(lg.handlers), list(lg.filters), lg.level, lg.propagate, lg.disabled)
    return {"handlers": list(root.handlers), "level": root.level, "named": named}


def _clean_loggers():
    """Each logger of LOGGERS: no own handler / filter, NOTSET, propagating, enabled (as in a fresh process)."""
    for name in LOGGERS:
        lg = logging.getLogger(name)
        for h in list(lg.handlers):
            lg.removeHandler(h)
        for f in list(lg.filters):
            lg.removeFilter(f)
        lg.setLevel(logging.NOTSET)
        lg.propagate = True
        lg.disabled = False


def _restore_logging(saved):
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    for h in saved["handlers"]:
        root.addHandler(h)
    root.setLevel(saved["level"])
    for name, (handlers, filters, level, propagate, disabled) in saved["named"].items():
        lg = logging.getLogger(name)
        for h in list(lg.handlers):
            lg.removeHandler(h)
        for h in handlers:
            lg.addHandler(h)
        for f in list(lg.filters):
            lg.removeFilter(f)
        for f in filters:
            lg.addFilter(f)
        lg.setLevel(level)
        lg.propagate, lg.disabled = propagate, disabled


def setUpModule():
    _SAVED.update(_save_logging())
    _clean_loggers()
    H.configure_logging(stream=CAPTURE)


def tearDownModule():
    _restore_logging(_SAVED)


# ── 1. SDK-free: one engine ───────────────────────────────────────────────────────────────────────────────────────
def _functions(src: str) -> dict:
    return {n.name: n for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _called_names(node) -> set:
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            f = n.func
            out.add(f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None)
    return out


def one_engine_violations(http_src: str) -> list:
    """`http.py` must define no tool function, register no tool, import no builder, and run the set-up only through
    `server.prepare_runtime` (never its own copy of the four steps)."""
    out = []
    tree = ast.parse(http_src)
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in NAMES:
            out.append(f"defines tool {n.name}")
        if isinstance(n, ast.Import):
            out += [f"imports {a.name}" for a in n.names if a.name.split(".")[0] == "chart_maps"]
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "chart_maps":
            out.append(f"imports {n.module}")
        if isinstance(n, ast.Call):
            f = n.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
            if name in ("add_tool", "tool", "ensure_writable_home", "install_process_guards", "set_runtime",
                        "Accessor"):
                out.append(f"calls {name}")
    return out


class OneEngineTests(unittest.TestCase):
    def test_server_main_and_http_main_both_call_prepare_runtime(self):
        s, h = _functions(SERVER_PY.read_text("utf-8")), _functions(HTTP_PY.read_text("utf-8"))
        self.assertIn("prepare_runtime", _called_names(s["main"]))
        self.assertIn("prepare_runtime", _called_names(h["main"]))

    def test_prepare_runtime_holds_the_moved_set_up_and_server_main_no_longer_copies_it(self):
        s = _functions(SERVER_PY.read_text("utf-8"))
        steps = {"ensure_writable_home", "Accessor", "install_process_guards", "set_runtime", "Runtime"}
        self.assertLessEqual(steps, _called_names(s["prepare_runtime"]))
        self.assertEqual(steps & _called_names(s["main"]), set())

    def test_http_py_defines_no_tool_and_imports_no_builder(self):
        self.assertEqual(one_engine_violations(HTTP_PY.read_text("utf-8")), [])

    def test_NEGATIVE_the_one_engine_checker_catches_each_planted_copy(self):
        for src in ("def list_setups(board=None):\n    return {}", "import chart_maps.gajjala.tab",
                    "from chart_maps.luk import tab", "srv.add_tool(f)", "D.install_process_guards(acc)",
                    "T.set_runtime(rt)", "acc = D.Accessor()"):
            self.assertTrue(one_engine_violations(src), src)

    def test_the_guard_gets_its_tool_names_from_tools_TOOL_ARGS(self):
        src = HTTP_PY.read_text("utf-8")
        self.assertIn("tool_names=frozenset(T.TOOL_ARGS)", src)


# ── 1. SDK-free: logging, uvicorn arguments, port ─────────────────────────────────────────────────────────────────
class LoggingTests(unittest.TestCase):
    def setUp(self):
        self.saved = _save_logging()
        _clean_loggers()

    def tearDown(self):
        _restore_logging(self.saved)

    def test_exc_info_is_reduced_to_the_class_name(self):
        buf = io.StringIO()
        H.configure_logging(stream=buf)
        lg = logging.getLogger("mcp.server.streamable_http")
        try:
            raise ValueError("ZZTOP input_value='canary@example.com'")
        except ValueError:
            lg.exception("Error handling POST request")
        out = buf.getvalue()
        self.assertIn("Error handling POST request exc=ValueError", out)
        for bad in ("ZZTOP", "canary@example.com", "Traceback", "input_value"):
            self.assertNotIn(bad, out)

    def test_exc_info_passed_as_an_exception_and_stack_info_are_stripped(self):
        buf = io.StringIO()
        H.configure_logging(stream=buf)
        logging.getLogger("uvicorn.error").error("Exception in ASGI application", exc_info=KeyError("ZZTOP"))
        logging.getLogger("x").warning("w %s", "arg", stack_info=True)
        out = buf.getvalue()
        self.assertIn("Exception in ASGI application exc=KeyError", out)
        self.assertIn("w arg exc=-", out)
        self.assertNotIn("ZZTOP", out)
        self.assertNotIn("Stack (most recent call last)", out)

    def test_NEGATIVE_without_the_filter_the_same_record_would_leak(self):
        buf = io.StringIO()
        h = logging.StreamHandler(buf)
        lg = logging.getLogger("e2e.unfiltered")
        lg.addHandler(h)
        lg.propagate = False
        try:
            try:
                raise ValueError("ZZTOP")
            except ValueError:
                lg.exception("boom")
        finally:
            lg.removeHandler(h)
            lg.propagate = True
        self.assertIn("ZZTOP", buf.getvalue())

    def test_NEGATIVE_the_leaked_uvicorn_logging_state_hides_the_record_and_the_reset_restores_it(self):
        uv = logging.getLogger("uvicorn")
        uv.addHandler(logging.StreamHandler(io.StringIO()))      # what uvicorn's LOGGING_CONFIG leaves behind
        uv.propagate = False
        buf = io.StringIO()
        H.configure_logging(stream=buf)
        logging.getLogger("uvicorn.error").error("leaked", exc_info=KeyError("ZZTOP"))
        self.assertNotIn("leaked", buf.getvalue())                # the full-run failure, reproduced
        _clean_loggers()
        buf2 = io.StringIO()
        H.configure_logging(stream=buf2)
        logging.getLogger("uvicorn.error").error("leaked", exc_info=KeyError("ZZTOP"))
        self.assertIn("leaked exc=KeyError", buf2.getvalue())
        self.assertNotIn("ZZTOP", buf2.getvalue())

    def test_one_root_handler_info_level_uvicorn_error_warning_access_off(self):
        logging.getLogger().addHandler(logging.StreamHandler(io.StringIO()))
        H.configure_logging(stream=io.StringIO())
        root = logging.getLogger()
        self.assertEqual(len(root.handlers), 1)
        self.assertEqual(root.level, logging.INFO)
        self.assertEqual(logging.getLogger("uvicorn.error").level, logging.WARNING)
        self.assertTrue(logging.getLogger("uvicorn.access").disabled)

    def test_plain_records_pass_unchanged(self):
        buf = io.StringIO()
        H.configure_logging(stream=buf)
        logging.getLogger("mcp_rs.http").info("mcp_http start configured=%s", True)
        self.assertIn("mcp_http start configured=True", buf.getvalue())
        self.assertNotIn("exc=", buf.getvalue())


class UvicornArgsTests(unittest.TestCase):
    def test_the_pinned_uvicorn_arguments(self):
        self.assertEqual(H.UVICORN_KW, {"proxy_headers": False, "server_header": False, "access_log": False,
                                        "limit_concurrency": 16, "timeout_keep_alive": 5, "workers": 1,
                                        "log_config": None, "ws": "none", "lifespan": "on"})

    def test_main_binds_all_interfaces_inside_the_container_on_the_env_port(self):
        src = _functions(HTTP_PY.read_text("utf-8"))["main"]
        text = ast.unparse(src) if hasattr(ast, "unparse") else HTTP_PY.read_text("utf-8")
        self.assertIn("host='0.0.0.0'", text.replace('"', "'"))
        self.assertIn("**UVICORN_KW", text)

    def test_port_from_env(self):
        self.assertEqual(H.port_from_env({}), 8765)
        self.assertEqual(H.port_from_env({"MCP_HTTP_PORT": " 9001 "}), 9001)
        self.assertEqual(H.port_from_env({"MCP_HTTP_PORT": ""}), 8765)

    def test_NEGATIVE_a_bad_port_fails_at_start_up(self):
        with self.assertRaises(ValueError):
            H.port_from_env({"MCP_HTTP_PORT": "eighty"})


# ── 2. the image stack ────────────────────────────────────────────────────────────────────────────────────────────
QUEUE_KEYS = {"since_start_sec", "queued_n", "served_after_wait_n", "wait_ms", "busy", "left_while_queued_n",
              "cancelled_while_queued_n", "inflight", "queued_now"}


def _no_queue(h: dict) -> dict:
    """The health body minus its `queue` counters (2026-12-24), after checking their key set."""
    h = dict(h)
    q = h.pop("queue")
    assert set(q) == QUEUE_KEYS, sorted(q)
    return h


def _wait_for(pattern: str, timeout: float = 3.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if re.search(pattern, CAPTURE.getvalue()):
            return True
        time.sleep(0.02)
    return False


if HAVE_STACK:
    from mcp_rs import envelope as E
    from mcp_rs import server as S
    from mcp_rs import tools as T
    from tests import mcp_rs_http_harness as X


@unittest.skipUnless(HAVE_STACK, "needs mcp + uvicorn + PyJWT + cryptography (the image); see the module docstring")
class E2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = X.CountingTools()
        cls.fetch = X.FakeFetch()
        cls.app, cls.info = H.app_from_env(X.env(**X.HIGH_LIMITS), fetch=cls.fetch, tools_impl=cls.tools)
        cls.srv = X.ServerThread(cls.app).__enter__()
        cls.port = cls.srv.port

    @classmethod
    def tearDownClass(cls):
        cls.srv.__exit__(None, None, None)

    def post(self, body: bytes, *, token=None, path="/mcp", extra=(), host=X.PUBLIC_HOST if HAVE_STACK else None,
             content_type="application/json"):
        return X.raw(self.port, "POST", path, body=body, host=host,
                     headers=X.mcp_headers(token, extra=extra, content_type=content_type))

    def call_body(self, name, arguments=None, rid=3):
        params = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments
        return X.rpc("tools/call", params, rid)

    # ---- the happy path, at /mcp and at /
    def test_initialize_list_and_call_at_mcp_and_at_root(self):
        tok = X.mint()
        for path in ("/mcp", "/"):
            r = self.post(X.rpc("initialize", X.initialize_params(), 1), token=tok, path=path)
            self.assertEqual(r.status, 200, r.body[:300])
            self.assertEqual(r.json()["result"]["serverInfo"]["name"], S.NAME)
            r = self.post(X.rpc("tools/list", None, 2), token=tok, path=path)
            self.assertEqual(r.status, 200, r.body[:300])
            tools = r.json()["result"]["tools"]
            self.assertEqual(sorted(t["name"] for t in tools), NAMES)
            self.assertTrue(all(t["annotations"]["readOnlyHint"] is True for t in tools))
            r = self.post(self.call_body("list_setups", {"board": "gajjala"}), token=tok, path=path)
            self.assertEqual(r.status, 200, r.body[:300])
            res = r.json()["result"]
            self.assertFalse(res["isError"])
            self.assertEqual(res["structuredContent"]["schema_version"], E.SCHEMA_VERSION)
            self.assertEqual(res["structuredContent"]["tool"], "list_setups")

    def test_the_tool_names_of_tools_and_server_are_one_set(self):
        self.assertEqual(set(T.TOOL_ARGS), set(S.TOOL_NAMES))
        self.assertEqual(self.app.cfg.tool_names, frozenset(T.TOOL_ARGS))

    def test_start_up_counts_and_the_cert_url(self):
        self.assertEqual(self.info, {"configured": True, "emails_n": 1, "svc_ids_n": 1, "origins_n": 1,
                                     "certs_prewarm": "ok"})
        self.assertTrue(self.fetch.urls)
        self.assertEqual(set(self.fetch.urls), {X.ISS + "/cdn-cgi/access/certs"})

    def test_a_service_token_principal_passes(self):
        r = self.post(X.rpc("tools/list"), token=X.mint(X.svc_claims()))
        self.assertEqual(r.status, 200, r.body[:300])
        self.assertTrue(_wait_for(r"principal=svc:[0-9a-f]{10} rpc=tools/list"))

    # ---- NEG auth: no FakeTools call for any of these
    def _refused(self, token, status, code, *, extra=()):
        before = self.tools.calls
        r = self.post(self.call_body("list_setups", {"board": "gajjala"}), token=token, extra=extra)
        self.assertEqual((r.status, r.json()), (status, {"error": code}), r.body[:300])
        self.assertIsNone(r.header("www-authenticate"))
        self.assertEqual(self.tools.calls, before)

    def test_NEGATIVE_no_jwt_is_401(self):
        self._refused(None, 401, "jwt_missing")

    def test_NEGATIVE_the_token_only_in_a_cookie_or_bearer_is_401(self):
        tok = X.mint()
        self._refused(None, 401, "jwt_missing", extra=[("Cookie", "CF_Authorization=" + tok)])
        self._refused(None, 401, "jwt_missing", extra=[("Authorization", "Bearer " + tok)])

    def test_NEGATIVE_bad_aud_is_403(self):
        self._refused(X.mint(X.claims(aud=[X.OTHER_AUD])), 403, "jwt_bad_aud")

    def test_NEGATIVE_expired_is_401(self):
        now = int(time.time())
        self._refused(X.mint(X.claims(exp=now - 120, iat=now - 900, nbf=now - 900)), 401, "jwt_expired")

    def test_NEGATIVE_wrong_issuer_is_403(self):
        self._refused(X.mint(X.claims(iss="https://other.cloudflareaccess.com")), 403, "jwt_bad_iss")

    def test_NEGATIVE_another_key_with_the_same_kid_is_403_signature(self):
        self._refused(X.mint(key=X.OTHER_KEY), 403, "jwt_signature")

    def test_NEGATIVE_an_unlisted_email_or_service_id_is_403(self):
        self._refused(X.mint(X.claims(email="someone@else.example")), 403, "principal_not_allowed")
        self._refused(X.mint(X.svc_claims(common_name="other.access")), 403, "principal_not_allowed")

    def test_NEGATIVE_an_org_token_is_403(self):
        self._refused(X.mint(X.claims(type="org")), 403, "jwt_type")

    # ---- NEG Host / Origin / Content-Type / size / method
    def test_NEGATIVE_a_foreign_host_with_a_valid_jwt_is_421(self):
        before = self.tools.calls
        r = self.post(self.call_body("list_setups", {"board": "gajjala"}), token=X.mint(), host="evil.example")
        self.assertEqual(r.status, 421)
        self.assertEqual(self.tools.calls, before)

    def test_NEGATIVE_csrf_a_foreign_origin_is_403_and_text_plain_is_415(self):
        tok, before = X.mint(), self.tools.calls
        r = self.post(self.call_body("list_setups", {"board": "gajjala"}), token=tok,
                      extra=[("Origin", "https://evil.example")])
        self.assertEqual((r.status, r.json()), (403, {"error": "origin_refused"}))
        r = self.post(self.call_body("list_setups", {"board": "gajjala"}), token=tok, content_type="text/plain")
        self.assertEqual((r.status, r.json()), (415, {"error": "unsupported_media_type"}))
        self.assertEqual(self.tools.calls, before)

    def test_an_origin_on_the_list_passes(self):
        r = self.post(X.rpc("tools/list"), token=X.mint(), extra=[("Origin", X.ORIGIN_OK)])
        self.assertEqual(r.status, 200, r.body[:300])

    def test_NEGATIVE_an_oversized_body_is_413(self):
        big = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"x": "a" * 70000}}).encode()
        r = self.post(big, token=X.mint())
        self.assertEqual(r.status, 413)

    def test_NEGATIVE_get_and_delete_on_mcp_are_405(self):
        tok = X.mint()
        for m in ("GET", "DELETE"):
            r = X.raw(self.port, m, "/mcp", headers=X.mcp_headers(tok))
            self.assertEqual(r.status, 405, m)

    def test_NEGATIVE_an_unknown_path_is_404(self):
        r = X.raw(self.port, "POST", "/admin", body=X.rpc("tools/list"), headers=X.mcp_headers(X.mint()))
        self.assertEqual(r.status, 404)

    # ---- NEG write attempts
    def test_NEGATIVE_an_unknown_tool_is_400_and_never_reaches_the_sdk(self):
        before = self.tools.calls
        for name in ("delete_setup", "set_alert"):
            r = self.post(self.call_body(name, {}), token=X.mint())
            self.assertEqual(r.status, 400)
            self.assertEqual(r.json()["error"]["code"], -32602)
        self.assertEqual(self.tools.calls, before)

    def test_NEGATIVE_a_disallowed_method_is_400_32601(self):
        for method in ("resources/read", "prompts/get", "logging/setLevel", "sampling/createMessage"):
            r = self.post(X.rpc(method, {}), token=X.mint())
            self.assertEqual((r.status, r.json()["error"]["code"]), (400, -32601), method)

    def test_NEGATIVE_an_owner_key_is_a_bad_argument_from_the_tool_rule(self):
        r = self.post(self.call_body("list_setups", {"board": "gajjala", "owner": True}), token=X.mint())
        self.assertEqual(r.status, 200, r.body[:300])
        res = r.json()["result"]
        self.assertTrue(res["isError"])
        self.assertEqual(res["structuredContent"]["status"], "bad_argument")

    # ---- NEG websocket (uvicorn ws="none")
    def test_NEGATIVE_a_websocket_upgrade_never_reaches_the_tools(self):
        before = self.tools.calls
        r = X.raw(self.port, "GET", "/mcp", headers=X.mcp_headers(X.mint()) + [
            ("Connection", "Upgrade"), ("Upgrade", "websocket"), ("Sec-WebSocket-Key", "dGhlIHNhbXBsZSBub25jZQ=="),
            ("Sec-WebSocket-Version", "13")])
        self.assertNotEqual(r.status, 101)
        self.assertEqual(r.status, 405)
        self.assertEqual(self.tools.calls, before)

    # ---- health
    def test_health_without_a_jwt_has_exactly_five_keys(self):
        r = X.raw(self.port, "GET", "/healthz", host="127.0.0.1")
        self.assertEqual(r.status, 200)
        self.assertEqual(_no_queue(r.json()), {"ok": True, "configured": True, "tools": len(NAMES), "certs": "ok"})

    # ---- the real SDK client (C11)
    def test_the_real_sdk_client_in_auto_mode_lists_and_calls(self):
        from mcp import Client
        from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
        tok = X.mint()
        n0 = len(re.findall(r"rpc=server/discover", CAPTURE.getvalue()))

        async def go():
            hc = create_mcp_http_client(headers={"Cf-Access-Jwt-Assertion": tok, "Host": X.PUBLIC_HOST})
            async with hc:
                async with Client(streamable_http_client(self.srv.url + "/mcp", http_client=hc)) as c:
                    listed = await c.list_tools()
                    called = await c.call_tool("list_setups", {"board": "gajjala"})
            return listed, called

        listed, called = asyncio.run(go())
        self.assertEqual(sorted(t.name for t in listed.tools), NAMES)
        self.assertFalse(called.is_error)
        self.assertEqual(called.structured_content["schema_version"], E.SCHEMA_VERSION)
        self.assertTrue(_wait_for(r"rpc=server/discover tool=- http=200 outcome=ok"))
        self.assertGreater(len(re.findall(r"rpc=server/discover", CAPTURE.getvalue())), n0)
        self.assertNotIn("rpc=server/discover tool=- http=400", CAPTURE.getvalue())


@unittest.skipUnless(HAVE_STACK, "needs the image stack")
class LimitsTests(unittest.TestCase):
    """The DEFAULT GuardConfig limits (no env overrides): the 21st quick call of one principal is 429."""

    def test_NEGATIVE_the_21st_quick_call_is_429_with_an_integer_retry_after(self):
        tools = X.CountingTools()
        app, _ = H.app_from_env(X.env(), fetch=X.FakeFetch(), tools_impl=tools)
        with X.ServerThread(app) as srv:
            tok = X.mint()
            statuses = []
            for _ in range(21):
                r = X.raw(srv.port, "POST", "/mcp", body=X.rpc("tools/list"), headers=X.mcp_headers(tok))
                statuses.append(r.status)
            self.assertEqual(statuses[:20], [200] * 20)
            self.assertEqual(statuses[20], 429)
            self.assertRegex(r.header("retry-after") or "", r"^[0-9]+$")


@unittest.skipUnless(HAVE_STACK, "needs the image stack")
class QueueTests(unittest.TestCase):
    """spec mcp-ctx §3.2 on the REAL uvicorn: its receive() blocks after the body (so a queued call is not taken for
    a disconnect), the 5th concurrent call waits and is served, and a client that leaves while queued runs no tool."""

    def _fill(self, srv, tools, n):
        import threading
        out = [None] * n
        tok = X.mint()

        def one(i):
            body = X.rpc("tools/call", {"name": "list_setups", "arguments": {"board": "gajjala"}}, i + 10)
            out[i] = X.raw(srv.port, "POST", "/mcp", body=body, headers=X.mcp_headers(tok), timeout=40)
        ts = [threading.Thread(target=one, args=(i,), daemon=True) for i in range(n)]
        for t in ts:
            t.start()
        return ts, out

    def _until(self, cond, timeout=10.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if cond():
                return
            time.sleep(0.02)
        self.fail("condition never held")

    def test_the_fifth_concurrent_call_waits_and_returns_200(self):
        tools = X.BlockingTools()
        app, _ = H.app_from_env(X.env(**X.HIGH_LIMITS), fetch=X.FakeFetch(), tools_impl=tools)
        with X.ServerThread(app) as srv:
            ts, out = self._fill(srv, tools, 5)
            try:                                                    # a failed check never leaves the tools held
                self._until(lambda: tools.entered == 4 and app.queued == 1)
                time.sleep(0.3)
                self.assertEqual((tools.entered, app.queued), (4, 1))   # still queued: receive() did not end it
            finally:
                tools.gate.set()
            for t in ts:
                t.join(40)
            self.assertFalse(any(t.is_alive() for t in ts), "a request thread never finished")
            q = app.queue_stats()
            self.assertEqual((q["queued_n"], q["served_after_wait_n"]), (1, 1))
            self.assertGreater(q["wait_ms"]["max"], 0)
        self.assertEqual([r.status for r in out], [200] * 5)
        self.assertEqual(tools.entered, 5)
        self.assertTrue(_wait_for(r"outcome=ok ms=\d+ wait_ms=[1-9]\d* resp_bytes"))

    def test_NEGATIVE_a_client_that_leaves_while_queued_runs_no_tool(self):
        import socket
        tools = X.BlockingTools()
        app, _ = H.app_from_env(X.env(**X.HIGH_LIMITS), fetch=X.FakeFetch(), tools_impl=tools)
        with X.ServerThread(app) as srv:
            ts, out = self._fill(srv, tools, 4)
            self._until(lambda: tools.entered == 4)
            body = X.rpc("tools/call", {"name": "list_setups", "arguments": {"board": "luk"}}, 99)
            head = "".join(f"{k}: {v}\r\n" for k, v in X.mcp_headers(X.mint()))
            req = (f"POST /mcp HTTP/1.1\r\nHost: {X.PUBLIC_HOST}\r\n{head}Content-Length: {len(body)}\r\n\r\n"
                   ).encode() + body
            try:                                                    # a failed check never leaves the tools held
                s = socket.create_connection(("127.0.0.1", srv.port), timeout=10)
                s.sendall(req)
                self._until(lambda: app.queued == 1)
                s.close()                                           # the client leaves while queued
                self._until(lambda: app.queued == 0)
                self.assertTrue(_wait_for(r"outcome=refused:client_disconnect"))
                self.assertEqual(app.queue_stats()["left_while_queued_n"], 1)
            finally:
                tools.gate.set()
            for t in ts:
                t.join(40)
            self.assertFalse(any(t.is_alive() for t in ts), "a request thread never finished")
        self.assertEqual([r.status for r in out], [200] * 4)
        self.assertEqual(tools.entered, 4)                          # the leaver never reached a tool


@unittest.skipUnless(HAVE_STACK, "needs the image stack")
class ConfiguredTests(unittest.TestCase):
    def _health_and_post(self, e):
        app, info = H.app_from_env(e, fetch=X.FakeFetch(), tools_impl=X.CountingTools())
        with X.ServerThread(app) as srv:
            h = X.raw(srv.port, "GET", "/healthz", host="127.0.0.1")
            p = X.raw(srv.port, "POST", "/mcp", body=X.rpc("tools/list"), headers=X.mcp_headers(X.mint()),
                      host="127.0.0.1:%d" % srv.port)
        return info, h, p

    def test_NEGATIVE_an_empty_public_host_is_not_configured_and_every_mcp_request_is_503(self):
        for host in ("", "*", "mcp.e2e.example:443", "https://mcp.e2e.example"):
            info, h, p = self._health_and_post(X.env(MCP_HTTP_PUBLIC_HOST=host))
            self.assertFalse(info["configured"], host)
            self.assertEqual(set(h.json()), HEALTH_KEYS)
            self.assertEqual(h.json()["configured"], False, host)
            self.assertEqual((p.status, p.json()), (503, {"error": "not_configured"}), host)

    def test_NEGATIVE_no_access_config_is_not_configured_certs_empty_and_503(self):
        info, h, p = self._health_and_post(X.env(CF_ACCESS_TEAM_DOMAIN="evil.com"))
        self.assertEqual(info["certs_prewarm"], "not_configured")
        self.assertEqual(_no_queue(h.json()), {"ok": True, "configured": False, "tools": len(NAMES), "certs": "empty"})
        self.assertEqual((p.status, p.json()), (503, {"error": "not_configured"}))

    def test_NEGATIVE_a_failing_cert_prewarm_reports_its_code_and_certs_empty(self):
        def failing(url):
            raise OSError("no network")
        app, info = H.app_from_env(X.env(), fetch=failing, tools_impl=X.CountingTools())
        self.assertEqual(info["certs_prewarm"], "certs_unavailable")
        with X.ServerThread(app) as srv:
            h = X.raw(srv.port, "GET", "/healthz", host="127.0.0.1")
        self.assertEqual(_no_queue(h.json()), {"ok": True, "configured": True, "tools": len(NAMES), "certs": "empty"})

    def test_prepare_runtime_runs_the_four_steps_in_order(self):
        from unittest import mock
        from mcp_rs import db as D
        order = []
        acc = object()
        with mock.patch.object(D, "ensure_writable_home", lambda: order.append("home")), \
                mock.patch.object(D, "Accessor", lambda: order.append("acc") or acc), \
                mock.patch.object(D, "install_process_guards", lambda a: order.append(("guards", a is acc))), \
                mock.patch.object(T, "set_runtime", lambda rt: order.append(("runtime", rt.acc is acc))):
            S.prepare_runtime()
        self.assertEqual(order, ["home", "acc", ("guards", True), ("runtime", True)])


@unittest.skipUnless(HAVE_STACK, "needs the image stack")
class ZZLogSentinelTests(unittest.TestCase):
    """Runs LAST in this module (C10): everything the module's servers logged, plus a raising tool, ZZTOP argument
    values, a ZZTOP Origin, a canary JWT and a service-token call — no sentinel and no traceback anywhere."""

    def test_NEGATIVE_no_sentinel_and_no_traceback_in_any_server_log_line(self):
        tools = X.CountingTools()
        app, _ = H.app_from_env(X.env(**X.HIGH_LIMITS), fetch=X.FakeFetch(), tools_impl=tools)
        with X.ServerThread(app) as srv:
            tok = X.mint()

            def post(body, token=tok, extra=()):
                return X.raw(srv.port, "POST", "/mcp", body=body, headers=X.mcp_headers(token, extra=extra))

            tools.boom = True
            r = post(X.rpc("tools/call", {"name": "list_setups", "arguments": {"board": "ZZTOP", "sub": "ZZTOP"}}))
            self.assertEqual(r.status, 200)
            self.assertTrue(r.json()["result"]["isError"])
            # 2026-12-24: the fixed text only — never the exception's own text (was echoed by the SDK)
            self.assertEqual([c.get("text") for c in r.json()["result"]["content"]], [S.TOOL_ERROR_TEXT])
            for bad in X.SENTINELS + ("RuntimeError", "Traceback", "/app/"):
                self.assertNotIn(bad, r.body.decode("utf-8"))
            self.assertTrue(_wait_for(r"outcome=tool_error"))
            post(X.rpc("tools/call", {"name": "list_setups", "arguments": {"ZZTOP": "ZZTOP"}}))
            post(X.rpc("tools/call", {"name": "get_setup", "arguments": {"board": "luk", "symbol": "ZZTOP"}}))
            self.assertEqual(post(X.rpc("tools/list"), extra=[("Origin", "https://ZZTOP.example")]).status, 403)
            self.assertEqual(post(X.rpc("tools/list"), token="eyJcanary.eyJcanary.eyJcanary").status, 401)
            self.assertEqual(post(X.rpc("tools/list"), token="eyJcanary").status, 401)
            self.assertEqual(post(X.rpc("tools/list"), token=X.mint(X.svc_claims())).status, 200)
            self.assertEqual(post(X.rpc("tools/call", {"name": "ZZTOP", "arguments": {}})).status, 400)
            self.assertEqual(post(b'{"jsonrpc":"2.0","id":1,"method":"ZZTOP"}').status, 400)
            self.assertEqual(post(b"{ZZTOP not json").status, 400)
            self.assertTrue(_wait_for(r"exc=RuntimeError"))
            time.sleep(0.3)
        log = CAPTURE.getvalue()
        self.assertIn("mcp_http rid=", log)
        for s in X.SENTINELS:
            self.assertNotIn(s, log)
        self.assertNotIn(tok, log)
        self.assertNotIn(tok[:40], log)
        self.assertNotIn("Traceback", log)
        self.assertNotIn("input_value", log)
        self.assertNotIn("peer=", log)


if __name__ == "__main__":
    unittest.main()
