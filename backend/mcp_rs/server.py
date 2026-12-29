"""🔌 The stdio MCP server `pounce-ro` (BUILD SPEC mcp 2026-12-24 §4.6). The ONLY module of mcp_rs that imports the SDK
(`mcp==2.4.1`, Python ≥ 3.11 — the image, never the 3.9 venv). Run: `python -m mcp_rs.server`.

Ten tools (BUILD SPEC mcp-ctx 2026-12-24 §2; the ninth, `get_scan_rules`, spec sepa_short_term v2.1 §7 WP-6; the
tenth, `get_quote`, 2026-12-29), all READ_ONLY. `build_server(open_tools=…)` (HTTP with no login) registers only the
named ones, with the texts of a stock-info API (INSTRUCTIONS_OPEN, OPEN_DESCRIPTIONS). The parameters are declared loosely (`Any`) so a wrong-typed argument reaches the tool's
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
INSTRUCTIONS = ("Read-only. The Gajjala / Luk boards, their stored signal events, entry and ticker context, breakout "
                "history and the Stock Fessor / Dual Momentum / Explosive Growth lists, all as stored in Mongo; "
                "no live quotes (get_quote is the last stored trade with its age, no bid / ask); no orders. "
                "A name not on a board was not necessarily screened, and no_data means nothing is stored for that question, "
                "not that there was no signal. Lists page: follow "
                "page.next_cursor. get_setup: the first reply has no bars; follow next_cursor for them. "
                "Dedupe signal events by event_id. SEPA Short Term (research, unmeasured, not the strict 8/8 list): "
                "get_scan_rules for its rules, get_ticker_context section short_term for one name; its market state "
                "is null here.")
# HTTP with no login (2026-12-29, Ajay: "I just need the existing stocks info to be exposed via MCP").
INSTRUCTIONS_OPEN = ("Read-only stock information as stored by one app: daily and weekly bars, indicators computed from "
                     "them, earnings dates, dilution and splits, short interest, some news and SEC filings "
                     "(get_ticker_context), past volume breakouts (get_breakout_history) and the last stored trade with "
                     "its age (get_quote). tools/list names every tool served. No live quotes, no bid / ask, no orders; "
                     "nothing here is an entry signal or advice. no_data means nothing is stored for that question, "
                     "not that there is nothing. Read each reply's dates and ages before using a number. Lists page: "
                     "follow page.next_cursor. On 429 or 503 wait for Retry-After; do not retry in a tight loop.")
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
TOOL_NAMES = ("list_setups", "get_setup", "source_status", "list_signal_events", "get_entry_context",
              "get_ticker_context", "get_breakout_history", "get_quote", "list_board", "get_scan_rules")
# Each description says what a missing row does NOT mean (spec mcp-ctx §6 WP-6).
DESCRIPTIONS = {
    "list_setups": ("The cards of one Gajjala or Luk board sub as stored in Mongo (read-only): status, freshness, "
                    "market_session, coverage, a plan and symbol_freshness per card, and a page. Not an entry "
                    "signal; no live price. A name that is not listed was not necessarily screened (see coverage). "
                    "Follow page.next_cursor for more cards; side (long / short) only for luk track_record."),
    "get_setup": ("One card of a board sub, or not_on_board: not on this board, which does not mean the name was "
                  "not screened. The first reply has no bars; follow next_cursor for them. Read-only."),
    "source_status": ("Mongo ping yes/no, market_session, and each board's and list's pass time, age, stale flag, "
                      "window and coverage. Read-only; runs no scan."),
    "list_signal_events": ("Stored signal events (A+, potentials, stop-outs, exits) in time order since a time, "
                           "read-only. since filters on when the event was published, else detected, not on the "
                           "bar time. Default types leave out setup_invalid (a setup that failed before or after a "
                           "signal, not a stop-out; ask for it by name) and state_change. Dedupe by event_id: a "
                           "regraded exit can come again with the same id. next_cursor is always returned, so it can "
                           "be polled. A missing event is not proof that nothing happened: coverage.not_stored lists "
                           "what is never stored (Luk potentials, Luk live stops, Stock Fessor)."),
    "get_entry_context": ("The stored context of one symbol for one strategy: its setups as read, daily / weekly bars "
                          "and EMAs (closed bars only, a partial bar apart), relative strength, levels, liquidity, "
                          "stop touch and today's event ids. no_data means not read or not stored, not a no-signal. "
                          "No quote. Read-only."),
    "get_ticker_context": ("What the store holds on one ticker, on a board or not: SEPA row, daily / weekly bars "
                           "(section daily_bars / weekly_bars, paged), zones, earnings, dilution, short interest, news "
                           "and filings. News covers medical catalysts and the overnight watch only: absence is not "
                           "no news. Not in the scan is not a failed screen. Section short_term: this one name's "
                           "SEPA Short Term research rows (closed bars; research, unmeasured, not the strict 8/8 "
                           "list); its market state is null, so no row there is capped for a correction, and not "
                           "listed is not a failed screen. Read-only."),
    "get_breakout_history": ("The ticker Breakouts tab: past volume breakouts (newest first, paged), the emerging "
                             "one, climax / distribution, from the same functions on the same stored bars. "
                             "'institutional' is a volume-pattern label, not ownership data. No breakout listed "
                             "means none in the stored window, not none ever. Read-only."),
    "get_quote": ("The last stored trade of one symbol: price, size, the exchange's trade time (UTC and ET) and age_s, "
                  "the seconds since that trade; plus the stored day fields, whose own time is not stored. Not a live "
                  "quote and not an entry signal: there is no bid / ask, and only names the app streams keep printing, "
                  "so many rows are days old. Judge age_s yourself; age_status unknown means the age cannot be told. "
                  "no_data means no trade is stored for this symbol, not that it did not trade. Read-only."),
    "list_board": ("One stored list: stockfessor, dual_momentum or explosive_growth, with its build time, coverage "
                   "and what was measured. no_data means the list has nothing stored (it never ran or was not "
                   "read), never an empty list. A name not listed was not necessarily screened. Read-only."),
    "get_scan_rules": ("The SEPA Short Term ruleset (research, unmeasured, not the strict 8/8 list): empty rule_id = "
                       "the index (id, version, section, labels, the UNMEASURED numbers); one id = its text, params, "
                       "labels and sources. The same rules_sha as the app's rules route. A rule here is not a buy "
                       "signal and is not a Minervini rule unless its label says BOOK or VIDEO. Reads no store. "
                       "Read-only."),
}
# The open server's own text where the full one describes parts it does not serve.
OPEN_DESCRIPTIONS = {
    "get_ticker_context": ("What the store holds on one ticker: daily / weekly bars (section daily_bars / weekly_bars, "
                           "paged), indicators computed from the closed bars, earnings, dilution and splits, short "
                           "interest, news and SEC filings. News covers medical catalysts and the overnight watch only: "
                           "absence is not no news. A missing part is not covered by the store, which is not the same "
                           "as none. Read-only."),
}
BOARD_SCHEMA = {"type": "string", "enum": ["gajjala", "luk"]}


log = logging.getLogger("mcp_rs.server")

# 2026-12-24 (reliable MCP data): a tool that RAISES answers this fixed text, never the exception's own text (the
# SDK's `_handle_call_tool` would echo `str(exc)` to the client — a message can carry a path, a URL or a value).
# The server log carries the tool name and the exception CLASS only.
TOOL_ERROR_TEXT = "the tool failed on the server; nothing was served (the detail is in the server log only)"


def result_of(env: dict) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(env, allow_nan=False))],
                          structured_content=env, is_error=env.get("status") in E.ERROR_STATUSES)


def tool_error_result() -> CallToolResult:
    """The SDK's own error shape (one text item, isError true) with the fixed text — no exception text."""
    return CallToolResult(content=[TextContent(type="text", text=TOOL_ERROR_TEXT)], is_error=True)


def _default_impl():
    from . import tools
    return tools


class _ReadOnlyServer(MCPServer):
    """MCPServer whose call_tool hands the RAW arguments of our tools to `tools_impl`."""

    def __init__(self, *a, tools_impl=None, served=TOOL_NAMES, **k):
        super().__init__(*a, **k)
        self._impl = tools_impl
        self._served = tuple(served)

    def _tools(self):
        return self._impl if self._impl is not None else _default_impl()

    async def call_tool(self, name, arguments, context=None):
        if name not in self._served:                                # an unregistered name → the SDK's unknown tool
            return await super().call_tool(name, arguments, context)
        impl = self._tools()
        args = dict(arguments or {}) if isinstance(arguments, dict) else {"_": arguments}
        try:
            env = await anyio.to_thread.run_sync(lambda: getattr(impl, name)(**args))
            return result_of(env)
        except Exception as exc:                                    # noqa: BLE001 — class only, never the message
            log.warning("tool %s raised exc=%s", name, type(exc).__name__)
            return tool_error_result()


def _limit_schema() -> tuple:
    """The `limit` schema from GC.TILE_LIMIT_DEFAULT / TILE_LIMIT_MAX, read at build time (never typed here). The
    constants import a builder dependency chain; where that fails (the optional SDK venv) the schema says only
    "integer" — the tool's own check is the rule either way."""
    try:
        from chart_maps.gajjala import constants as GC
        return ({"type": "integer", "minimum": 1, "maximum": int(GC.TILE_LIMIT_MAX)}, int(GC.TILE_LIMIT_DEFAULT))
    except Exception:                                               # noqa: BLE001
        return {"type": "integer", "minimum": 1}, None


SUBS_FALLBACK = "a setup sub of the board; empty = the board's default"


def subs_text(impl) -> str:
    """The served subs per board, from the tools' own `served_subs` (built from GC / LC, never typed here; spec
    mcp-ctx §3.3). A fake without it, or constants that do not import (the optional SDK venv) → the plain text."""
    fn = getattr(impl, "served_subs", None)
    if not callable(fn):
        return SUBS_FALLBACK
    try:
        parts = [f"{b}: {', '.join(fn(b))}" for b in ("gajjala", "luk")]
    except Exception:                                               # noqa: BLE001
        return SUBS_FALLBACK
    return ("a setup sub; empty = the board's default. The board's own label also works (Bull Flag = bull_flag). "
            + "; ".join(parts))


def _rule_enum(V) -> dict:
    """{"examples": [...]} of the rule ids from `tools.scan_rule_ids` (the rules module, never typed here); where it does
    not import, nothing — the tool's own check is the rule either way. Examples, not an enum: `id@version` passes."""
    try:
        return {"examples": ["", *V.scan_rule_ids()]}
    except Exception:                                               # noqa: BLE001
        return {}


def _s(desc: str, **schema) -> Any:
    return Field(json_schema_extra={"type": "string", **schema}, description=desc)


def build_server(tools_impl=None, open_tools=None) -> MCPServer:
    """The server with exactly the ten tools of TOOL_NAMES, or (`open_tools`, HTTP with no login) only the named ones
    with the open texts. `tools_impl` = the test seam (the stdio harness's
    fakes); None → the real `mcp_rs.tools`. The schema vocabularies always come from `mcp_rs.tools` (imported here,
    after `prepare_runtime` in both entries; it imports no builder and no pymongo at its top). Calls never run these wrapper bodies: the
    overridden call_tool hands the raw arguments to the tool. The wrappers only declare the schema."""
    from . import tools as V                                       # the vocabularies, imported, never typed here
    names = TOOL_NAMES if open_tools is None else tuple(n for n in TOOL_NAMES if n in open_tools)
    texts = DESCRIPTIONS if open_tools is None else dict(DESCRIPTIONS, **OPEN_DESCRIPTIONS)
    sections, sec_desc = V.TICKER_SECTIONS, "summary, paged bars, or the SEPA Short Term rows of this name"
    if open_tools is not None:
        sections, sec_desc = V.OPEN_TICKER_SECTIONS, "summary, or paged bars"
    srv = _ReadOnlyServer(NAME, instructions=INSTRUCTIONS if open_tools is None else INSTRUCTIONS_OPEN,
                          tools_impl=tools_impl, served=names)
    lim_schema, lim_default = _limit_schema()
    sub_desc = subs_text(tools_impl if tools_impl is not None else V)
    ev_lo, ev_hi, ev_default = V.EVENTS_LIMIT

    def _impl():
        return tools_impl if tools_impl is not None else _default_impl()

    def list_setups(
        board: Annotated[Any, Field(json_schema_extra=BOARD_SCHEMA, description="gajjala or luk")] = None,
        sub: Annotated[Any, _s(sub_desc)] = "",
        limit: Annotated[Any, Field(json_schema_extra=lim_schema, description="cards per page")] = lim_default,
        cursor: Annotated[Any, _s("page.next_cursor of the previous reply; empty = the first page")] = "",
        side: Annotated[Any, _s("long or short, only for luk track_record; empty = long", enum=["", *V.SIDES])] = "",
    ) -> CallToolResult:
        return result_of(_impl().list_setups(board=board, sub=sub, limit=limit, cursor=cursor, side=side))

    def get_setup(
        board: Annotated[Any, Field(json_schema_extra=BOARD_SCHEMA, description="gajjala or luk")] = None,
        sub: Annotated[Any, _s(sub_desc)] = "",
        symbol: Annotated[Any, _s("a ticker")] = None,
        cursor: Annotated[Any, _s("next_cursor of the previous reply (the bars follow page by page)")] = "",
    ) -> CallToolResult:
        return result_of(_impl().get_setup(board=board, sub=sub, symbol=symbol, cursor=cursor))

    def source_status() -> CallToolResult:
        return result_of(_impl().source_status())

    def list_signal_events(
        since: Annotated[Any, _s("ISO-8601 with an offset, or YYYY-MM-DD (= 00:00 ET); not needed with a cursor")
                         ] = None,
        strategy: Annotated[Any, _s("which strategy", enum=list(V.EVENT_STRATEGIES))] = "all",
        types: Annotated[Any, _s("comma list of " + ", ".join(V.EVENT_TYPES) + "; empty = all but setup_invalid "
                                 "and state_change")] = "",
        symbol: Annotated[Any, _s("a ticker; empty = every symbol")] = "",
        limit: Annotated[Any, Field(json_schema_extra={"type": "integer", "minimum": ev_lo, "maximum": ev_hi},
                                    description="events per page")] = ev_default,
        cursor: Annotated[Any, _s("page.next_cursor of the previous reply; also for polling")] = "",
    ) -> CallToolResult:
        return result_of(_impl().list_signal_events(since=since, strategy=strategy, types=types, symbol=symbol,
                                                    limit=limit, cursor=cursor))

    def get_entry_context(
        symbol: Annotated[Any, _s("a ticker")] = None,
        strategy: Annotated[Any, _s("which strategy", enum=list(V.ENTRY_STRATEGIES))] = None,
        setup: Annotated[Any, _s("a setup; empty = every setup with a stored read")] = "",
    ) -> CallToolResult:
        return result_of(_impl().get_entry_context(symbol=symbol, strategy=strategy, setup=setup))

    def get_ticker_context(
        symbol: Annotated[Any, _s("a ticker")] = None,
        section: Annotated[Any, _s(sec_desc, enum=list(sections))] = "summary",
        cursor: Annotated[Any, _s("page.next_cursor of the previous reply (bar sections)")] = "",
    ) -> CallToolResult:
        return result_of(_impl().get_ticker_context(symbol=symbol, section=section, cursor=cursor))

    def get_breakout_history(
        symbol: Annotated[Any, _s("a ticker")] = None,
        cursor: Annotated[Any, _s("page.next_cursor of the previous reply")] = "",
    ) -> CallToolResult:
        return result_of(_impl().get_breakout_history(symbol=symbol, cursor=cursor))

    def get_quote(
        symbol: Annotated[Any, _s("a ticker")] = None,
    ) -> CallToolResult:
        return result_of(_impl().get_quote(symbol=symbol))

    def list_board(
        board: Annotated[Any, _s("which list", enum=list(V.LIST_BOARDS))] = None,
        limit: Annotated[Any, Field(json_schema_extra=lim_schema, description="rows per page")
                         ] = V.LIST_LIMIT_DEFAULT,
        cursor: Annotated[Any, _s("page.next_cursor of the previous reply")] = "",
    ) -> CallToolResult:
        return result_of(_impl().list_board(board=board, limit=limit, cursor=cursor))

    def get_scan_rules(
        rule_id: Annotated[Any, _s("a rule id from the index (rule_id@version also works); empty = the index",
                                   **_rule_enum(V))] = "",
    ) -> CallToolResult:
        return result_of(_impl().get_scan_rules(rule_id=rule_id))

    fns = (list_setups, get_setup, source_status, list_signal_events, get_entry_context, get_ticker_context,
           get_breakout_history, get_quote, list_board, get_scan_rules)
    assert tuple(f.__name__ for f in fns) == TOOL_NAMES
    for fn in fns:
        if fn.__name__ not in names:
            continue
        srv.add_tool(fn, name=fn.__name__, description=texts[fn.__name__], annotations=READ_ONLY,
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
