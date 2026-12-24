"""🔌 The stdio MCP server `pounce-ro` (BUILD SPEC mcp 2026-12-24 §4.6). The ONLY module of mcp_rs that imports the SDK
(`mcp==2.4.1`, Python ≥ 3.11 — the image, never the 3.9 venv). Run: `python -m mcp_rs.server`.

Three tools, all READ_ONLY. The parameters are declared loosely (`Any`) so a wrong-typed argument reaches the tool's
own checks and gets a coded `bad_argument`, never the SDK's validation text. `call_tool` is overridden so the RAW
arguments reach `mcp_rs.tools` unchanged: an unknown key (e.g. `owner`) is a `bad_argument` there — the SDK's argument
model would drop it silently. No `outputSchema` (MINE: avoids SDK schema drift).

stdout is the protocol: logging goes to stderr only, and nothing in mcp_rs prints. This module imports no builder and
no pymongo at module top (the optional SDK test runs it in a venv that has neither).
"""
# NO `from __future__ import annotations` here: the SDK evaluates the tool signatures, whose Field() reads locals.
import json
import logging
import sys
from typing import Annotated, Any, Optional

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from . import envelope as E

NAME = "pounce-ro"
INSTRUCTIONS = ("Read-only. Gajjala / Luk boards as stored in Mongo; no live prices; no orders; a name not on a board "
                "was not necessarily screened.")
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
TOOL_NAMES = ("list_setups", "get_setup", "source_status")
DESCRIPTIONS = {
    "list_setups": ("The cards of one Gajjala or Luk board sub as stored in Mongo (read-only): status, freshness "
                    "(pass time, stale, pass age), coverage and the slim cards. Not an entry signal; no live price."),
    "get_setup": ("One card of a board sub (slim + the full served tile), or not_on_board — which says nothing about "
                  "whether the name was screened. Read-only."),
    "source_status": "Mongo ping yes/no and each board's pass time, age, stale flag and window. Read-only.",
}


def result_of(env: dict) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(env, allow_nan=False))],
                          structured_content=env, is_error=env.get("status") in E.ERROR_STATUSES)


def _default_impl():
    from . import tools
    return tools


class _ReadOnlyServer(MCPServer):
    """MCPServer whose call_tool hands the RAW arguments of our three tools to `tools_impl`."""

    def __init__(self, *a, tools_impl=None, **k):
        super().__init__(*a, **k)
        self._impl = tools_impl

    def _tools(self):
        return self._impl if self._impl is not None else _default_impl()

    async def call_tool(self, name, arguments, context=None):
        if name not in TOOL_NAMES:
            return await super().call_tool(name, arguments, context)
        impl = self._tools()
        args = dict(arguments or {}) if isinstance(arguments, dict) else {"_": arguments}
        env = await anyio.to_thread.run_sync(lambda: getattr(impl, name)(**args))
        return result_of(env)


def _limit_schema() -> tuple:
    """The `limit` schema from GC.TILE_LIMIT_DEFAULT / TILE_LIMIT_MAX, read at build time (never typed here). The
    constants import a builder dependency chain; where that fails (the optional SDK venv) the schema says only
    "integer" — the tool's own check is the rule either way."""
    try:
        from chart_maps.gajjala import constants as GC
        return ({"type": "integer", "minimum": 1, "maximum": int(GC.TILE_LIMIT_MAX)}, int(GC.TILE_LIMIT_DEFAULT))
    except Exception:                                               # noqa: BLE001
        return {"type": "integer", "minimum": 1}, None


def build_server(tools_impl=None) -> MCPServer:
    """The server with exactly the three tools. `tools_impl` = the test seam (the stdio harness's fakes); None → the
    real `mcp_rs.tools`, imported at the first call."""
    srv = _ReadOnlyServer(NAME, instructions=INSTRUCTIONS, tools_impl=tools_impl)
    lim_schema, lim_default = _limit_schema()

    def _impl():
        return tools_impl if tools_impl is not None else _default_impl()

    def list_setups(
        board: Annotated[Any, Field(json_schema_extra={"type": "string", "enum": ["gajjala", "luk"]},
                                    description="gajjala or luk")] = None,
        sub: Annotated[Any, Field(json_schema_extra={"type": "string"},
                                  description="a setup sub; empty = the board's default")] = "",
        limit: Annotated[Any, Field(json_schema_extra=lim_schema, description="cards per call")] = lim_default,
    ) -> CallToolResult:
        return result_of(_impl().list_setups(board=board, sub=sub, limit=limit))

    def get_setup(
        board: Annotated[Any, Field(json_schema_extra={"type": "string", "enum": ["gajjala", "luk"]},
                                    description="gajjala or luk")] = None,
        sub: Annotated[Any, Field(json_schema_extra={"type": "string"},
                                  description="a setup sub; empty = the board's default")] = "",
        symbol: Annotated[Any, Field(json_schema_extra={"type": "string"}, description="a ticker")] = None,
    ) -> CallToolResult:
        return result_of(_impl().get_setup(board=board, sub=sub, symbol=symbol))

    def source_status() -> CallToolResult:
        return result_of(_impl().source_status())

    for fn in (list_setups, get_setup, source_status):
        srv.add_tool(fn, name=fn.__name__, description=DESCRIPTIONS[fn.__name__], annotations=READ_ONLY,
                     structured_output=False)
    return srv


def prepare_runtime() -> None:
    """The process set-up shared by stdio (`main`) and Streamable HTTP (`mcp_rs.http.main`) — moved here from `main`
    (BUILD SPEC mcp-http 2026-12-24 §2.1), never copied: writable HOME, the one Accessor, the process guards (before
    any builder import), the tools runtime."""
    from . import db as D
    from . import tools as T
    D.ensure_writable_home()
    acc = D.Accessor()
    D.install_process_guards(acc)
    T.set_runtime(T.Runtime(acc=acc))


def main(argv: Optional[list] = None) -> None:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    prepare_runtime()
    build_server().run(transport="stdio")


if __name__ == "__main__":
    main()
