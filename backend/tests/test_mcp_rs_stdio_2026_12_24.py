"""🔌 Read-only MCP — the stdio round trip (BUILD SPEC mcp 2026-12-24 §4.8 `test_mcp_rs_stdio`).

Needs the `mcp` SDK (Python ≥ 3.11): SKIPPED in the repo's 3.9 venv. The optional SDK run (report only):
  PYTHONDONTWRITEBYTECODE=1 /Users/ajay/Documents/Skydive/pounce-mcp/.venv/bin/python -B -m unittest discover \
    -s /Users/ajay/clinet-test/.wt-mcp/backend/tests -t /Users/ajay/clinet-test/.wt-mcp/backend \
    -p 'test_mcp_rs_stdio_2026_12_24.py'

The child is tests/mcp_rs_stdio_harness.py (the REAL build_server over canned fakes), started by absolute path with
cwd="/" and a minimal env. Asserts: exactly the three tools, all read_only_hint; a call returns structured content;
an unknown key (`owner`) reaches the tool as a coded bad_argument (the SDK does not drop it); a malformed JSON-RPC line
does not kill the child and the next request is answered; nothing but JSON-RPC on stdout.
"""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

try:
    import mcp  # noqa: F401
    from mcp import Client, StdioServerParameters
except Exception:                                                   # noqa: BLE001 — the 3.9 venv has no SDK
    raise unittest.SkipTest("the mcp SDK is not importable here (needs Python >= 3.11); see the module docstring")

HERE = Path(__file__).resolve().parent
HARNESS = HERE / "mcp_rs_stdio_harness.py"
NAMES = ["get_setup", "list_setups", "source_status"]


def params():
    return StdioServerParameters(command=sys.executable, args=["-B", str(HARNESS)],
                                 env={"PYTHONDONTWRITEBYTECODE": "1"}, cwd="/")


class StdioTests(unittest.IsolatedAsyncioTestCase):
    def test_paths_are_absolute(self):
        self.assertTrue(HARNESS.is_absolute() and HARNESS.is_file())

    async def test_exactly_three_read_only_tools_and_a_structured_call(self):
        async with Client(params(), raise_exceptions=False) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual(sorted(t.name for t in tools), NAMES)
            self.assertTrue(all(t.annotations.read_only_hint for t in tools))
            self.assertTrue(all(t.annotations.destructive_hint is False for t in tools))
            res = await client.call_tool("list_setups", {"board": "luk", "sub": ""})
            self.assertFalse(res.is_error, repr(res.content)[:400])
            sc = res.structured_content
            self.assertEqual((sc["tool"], sc["status"], sc["schema_version"]), ("list_setups", "ok", "1"))
            self.assertEqual(sc["data"]["arg_names"], ["board", "sub"])
            self.assertEqual(json.loads(res.content[0].text), sc)

    async def test_an_unknown_key_reaches_the_tool_as_a_bad_argument(self):
        async with Client(params(), raise_exceptions=False) as client:
            res = await client.call_tool("list_setups", {"board": "luk", "owner": True})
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
