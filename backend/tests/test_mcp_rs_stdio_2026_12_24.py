"""🔌 Read-only MCP — the stdio round trip (BUILD SPEC mcp 2026-12-24 §4.8 `test_mcp_rs_stdio`; mcp-ctx 2026-12-24
§6 WP-6: eight tools).

Two halves:
1. SDK-free (the repo's 3.9 venv too): server.py read as SOURCE (AST), never imported — exactly the eight tool names,
   each wrapper's parameters = tools.TOOL_ARGS = the harness's ALLOWED, no tool name that sounds like a write,
   the instructions still say "no live quotes … no orders", no served text says the b-word.
2. Needs the `mcp` SDK (Python >= 3.11; SKIPPED in the 3.9 venv). The optional SDK run (report only):
  PYTHONDONTWRITEBYTECODE=1 /Users/ajay/Documents/Skydive/pounce-mcp/.venv/bin/python -B -m unittest discover \
    -s /Users/ajay/clinet-test/.wt-mcp-ctx/backend/tests -t /Users/ajay/clinet-test/.wt-mcp-ctx/backend \
    -p 'test_mcp_rs_stdio_2026_12_24.py'
   The child is tests/mcp_rs_stdio_harness.py (the REAL build_server over canned fakes), started by absolute path
   with cwd="/" and a minimal env. Asserts: exactly the eight tools, all read_only_hint; a call returns structured
   content; an unknown key (`owner`) reaches the tool as a coded bad_argument (the SDK does not drop it); a
   malformed JSON-RPC line does not kill the child and the next request is answered; nothing but JSON-RPC on stdout.
"""
import ast
import json
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

try:
    import mcp  # noqa: F401
    from mcp import Client, StdioServerParameters
    HAVE_SDK = True
except Exception:                                                   # noqa: BLE001 — the 3.9 venv has no SDK
    HAVE_SDK = False

HERE = Path(__file__).resolve().parent
HARNESS = HERE / "mcp_rs_stdio_harness.py"
SERVER_PY = HERE.parent / "mcp_rs" / "server.py"
NAMES = sorted(["list_setups", "get_setup", "source_status", "list_signal_events", "get_entry_context",
                "get_ticker_context", "get_breakout_history", "get_quote", "list_board", "get_scan_rules"])
WRITE_WORDS = ("order", "alert", "push", "seat", "trade", "write", "delete", "set_", "create", "update", "arm")


# ── 1. SDK-free: server.py as source ─────────────────────────────────────────────────────────────────────────────
def _module_consts(src: str) -> dict:
    out = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                out[n.targets[0].id] = ast.literal_eval(n.value)
            except ValueError:
                pass
    return out


def wrapper_params(src: str) -> dict:
    """{tool name: (parameter names)} of the wrappers nested in build_server."""
    build = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "build_server")
    return {n.name: tuple(a.arg for a in n.args.args) for n in ast.walk(build)
            if isinstance(n, ast.FunctionDef) and n is not build and not n.name.startswith("_")}


def name_violations(names) -> list:
    return [n for n in names if any(w in n.lower() for w in WRITE_WORDS)]


class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = SERVER_PY.read_text("utf-8")
        cls.consts = _module_consts(cls.src)

    def test_exactly_the_ten_tool_names_and_one_wrapper_each(self):
        self.assertEqual(sorted(self.consts["TOOL_NAMES"]), NAMES)
        self.assertEqual(sorted(wrapper_params(self.src)), NAMES)
        self.assertEqual(sorted(self.consts["DESCRIPTIONS"]), NAMES)

    def test_the_harness_allow_list_is_imported_not_copied(self):
        text = HARNESS.read_text("utf-8")
        self.assertIn("ALLOWED = dict(T.TOOL_ARGS)", text)

    def test_schema_vocabularies_are_imported_from_tools_never_typed_in_server(self):
        for name in ("EVENT_STRATEGIES", "EVENT_TYPES", "ENTRY_STRATEGIES", "TICKER_SECTIONS", "LIST_BOARDS",
                     "SIDES", "EVENTS_LIMIT", "LIST_LIMIT_DEFAULT"):
            self.assertNotIn(name, self.consts)
            self.assertIn("V." + name, self.src)
        for word in ("luk_short", "daily_bars", "dual_momentum", "potential_again"):
            self.assertNotIn('"%s"' % word, self.src)

    def test_wrapper_parameters_equal_tools_TOOL_ARGS(self):
        try:
            from mcp_rs import tools as T
        except Exception as e:                                      # noqa: BLE001 — the SDK venv has no pymongo
            self.skipTest(f"mcp_rs.tools does not import here ({type(e).__name__})")
        got = wrapper_params(self.src)
        self.assertEqual({k: set(v) for k, v in got.items()}, {k: set(v) for k, v in T.TOOL_ARGS.items()})

    def test_NEGATIVE_no_tool_name_sounds_like_a_write(self):
        self.assertEqual(name_violations(self.consts["TOOL_NAMES"]), [])
        for bad in ("place_order", "set_alert", "push_now", "take_seat", "list_trades", "create_watch"):
            self.assertEqual(name_violations([bad]), [bad])

    def test_instructions_still_say_read_only_no_live_quotes_no_orders(self):
        ins = self.consts["INSTRUCTIONS"]
        # 2026-12-29: get_quote serves a last stored trade, so "no live prices" became "no live quotes" + what it is
        for phrase in ("Read-only", "no live quotes (get_quote is the last stored trade with its age, no bid / ask); "
                       "no orders", "not necessarily screened", "no_data",
                       "the first reply has no bars; follow next_cursor for them", "event_id"):
            self.assertIn(phrase, ins)

    def test_each_description_says_what_a_missing_row_does_not_mean(self):
        d = self.consts["DESCRIPTIONS"]
        for name in NAMES:
            if name == "source_status":
                continue
            self.assertRegex(d[name], r"\bnot\b", name)
        self.assertIn("the first reply has no bars; follow next_cursor for them", d["get_setup"].lower())
        self.assertIn("setup_invalid", d["list_signal_events"])
        self.assertIn("Dedupe by event_id", d["list_signal_events"])
        self.assertIn("published", d["list_signal_events"])
        self.assertIn("absence is not no news", d["get_ticker_context"])
        self.assertIn("not ownership data", d["get_breakout_history"])

    def test_NEGATIVE_no_served_text_says_bounce(self):
        text = json.dumps([self.consts["INSTRUCTIONS"], self.consts["DESCRIPTIONS"]]).lower()
        self.assertNotIn("bounce", text)
        self.assertIsNone(re.search(r"\bbounc", self.src.lower()))

    def test_every_tool_is_registered_read_only_and_unstructured(self):
        self.assertIn("annotations=READ_ONLY", self.src)
        self.assertIn("read_only_hint=True, destructive_hint=False", self.src)
        self.assertIn("structured_output=False", self.src)


def params():
    return StdioServerParameters(command=sys.executable, args=["-B", str(HARNESS)],
                                 env={"PYTHONDONTWRITEBYTECODE": "1"}, cwd="/")


@unittest.skipUnless(HAVE_SDK, "the mcp SDK is not importable here (needs Python >= 3.11); see the module docstring")

class StdioTests(unittest.IsolatedAsyncioTestCase):
    def test_paths_are_absolute(self):
        self.assertTrue(HARNESS.is_absolute() and HARNESS.is_file())

    async def test_exactly_ten_read_only_tools_and_a_structured_call(self):
        async with Client(params(), raise_exceptions=False) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual(sorted(t.name for t in tools), NAMES)
            self.assertTrue(all(t.annotations.read_only_hint for t in tools))
            self.assertTrue(all(t.annotations.destructive_hint is False for t in tools))
            res = await client.call_tool("list_setups", {"board": "luk", "sub": ""})
            self.assertFalse(res.is_error, repr(res.content)[:400])
            sc = res.structured_content
            from mcp_rs import envelope as E
            self.assertEqual((sc["tool"], sc["status"], sc["schema_version"]), ("list_setups", "ok", E.SCHEMA_VERSION))
            self.assertEqual(sc["data"]["arg_names"], ["board", "sub"])
            self.assertEqual(json.loads(res.content[0].text), sc)
            res = await client.call_tool("list_signal_events", {"since": "2026-12-24", "limit": 5})
            self.assertFalse(res.is_error, repr(res.content)[:400])
            self.assertEqual(res.structured_content["data"]["arg_names"], ["limit", "since"])
            by = {t.name: t for t in tools}
            props = by["list_signal_events"].input_schema["properties"]
            self.assertEqual(set(props), {"since", "strategy", "types", "symbol", "limit", "cursor"})
            self.assertEqual(by["list_board"].input_schema["properties"]["board"]["enum"],
                             ["stockfessor", "dual_momentum", "explosive_growth"])

    async def test_an_unknown_key_reaches_the_tool_as_a_bad_argument(self):
        async with Client(params(), raise_exceptions=False) as client:
            res = await client.call_tool("list_setups", {"board": "luk", "owner": True})
            self.assertTrue(res.is_error)
            self.assertEqual(res.structured_content["error"]["code"], "unknown_key")
            res = await client.call_tool("get_breakout_history", {"symbol": "XERS", "owner": True})
            self.assertTrue(res.is_error)
            self.assertEqual(res.structured_content["error"]["code"], "unknown_key")

    def test_a_malformed_line_does_not_kill_the_server_and_stdout_is_only_json_rpc(self):
        from mcp_types.version import LATEST_HANDSHAKE_VERSION
        child = subprocess.Popen([sys.executable, "-B", str(HARNESS)], cwd="/", stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": os.environ.get("PATH", "")})
        lines = []

        def send(obj):
            raw = obj if isinstance(obj, bytes) else (json.dumps(obj) + "\n").encode()
            child.stdin.write(raw)
            child.stdin.flush()

        def read_until(rid, limit=20):
            for _ in range(limit):
                line = child.stdout.readline()
                if not line:
                    return None
                lines.append(line)
                msg = json.loads(line)
                if msg.get("id") == rid:
                    return msg
            return None

        try:
            send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": LATEST_HANDSHAKE_VERSION, "capabilities": {},
                             "clientInfo": {"name": "t", "version": "0"}}})
            self.assertIsNotNone(read_until(1))
            send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            send(b"{not json\n")
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            listed = read_until(2)
            self.assertIsNotNone(listed)
            self.assertEqual(sorted(t["name"] for t in listed["result"]["tools"]), NAMES)
            time.sleep(0.2)
            self.assertIsNone(child.poll())                         # still alive
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
            child.stdout.close()
            child.stderr.close()
        for line in lines:
            self.assertEqual(json.loads(line).get("jsonrpc"), "2.0")


if __name__ == "__main__":
    unittest.main()
