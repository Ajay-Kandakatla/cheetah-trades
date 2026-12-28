"""🔌 `list_setups` publishes `side` ("" · long · short) — read from the source, because the 3.9 venv has no MCP SDK. A
client that does not show it holds a stale tool list; the server is not the fault (2026-12-27)."""
from __future__ import annotations

import ast
from pathlib import Path

from chart_maps.luk import constants as LC
from mcp_rs import tools as V

SERVER = Path(V.__file__).resolve().parent / "server.py"


def _tool(src: str, name: str = "list_setups"):
    return next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == name)


def side_problems(src: str) -> list:
    """[] when the published function takes `side`, offers "" + every V.SIDES word, defaults to "" and passes it on."""
    fn, bad = _tool(src), []
    args = {a.arg: a for a in fn.args.args}
    if "side" not in args:
        return ["no side argument"]
    if 'enum=["", *V.SIDES]' not in ast.unparse(args["side"].annotation).replace("'", '"'):
        bad.append("enum")
    default = dict(zip([a.arg for a in fn.args.args][-len(fn.args.defaults):], fn.args.defaults))["side"]
    if not (isinstance(default, ast.Constant) and default.value == ""):
        bad.append("default")
    passed = [k for c in ast.walk(fn) if isinstance(c, ast.Call) for k in c.keywords if k.arg == "side"]
    if not any(isinstance(k.value, ast.Name) and k.value.id == "side" for k in passed):
        bad.append("not passed on")
    return bad


def test_the_tool_publishes_side_and_hands_it_on():
    assert side_problems(SERVER.read_text(encoding="utf-8")) == []
    assert set(V.SIDES) == {"long", "short"} == set(LC.LUK_LEDGER_SIDES)


def test_negative_the_pin_sees_a_dropped_or_unused_side():
    src = SERVER.read_text(encoding="utf-8")
    assert side_problems(src.replace('enum=["", *V.SIDES]', 'enum=[""]')) == ["enum"]
    assert side_problems(src.replace("cursor=cursor, side=side", "cursor=cursor")) == ["not passed on"]
