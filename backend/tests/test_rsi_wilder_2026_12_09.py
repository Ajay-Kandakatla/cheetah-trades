from __future__ import annotations

"""WP-RSI (oversold spec §3.1 / §4.1, 2026-12-09): the ONE Wilder RSI engine lives in `sepa/rsi.py`;
`main.rsi_wilder` keeps its signature + docstring and lazily delegates.

Published worked example = StockCharts ChartSchool "Relative Strength Index (RSI)" worksheet (Wilder 1978 smoothing).
main.py's def is AST-extracted and compiled with the `annotations` future flag ONLY (dont_inherit=True) — the host venv
is 3.9.6, where `float | None` cannot be evaluated; this test must run there and is never skipped.
"""

import __future__
import ast
import os
import random
from pathlib import Path

import pytest

from sepa.rsi import rsi_wilder

BACKEND = Path(__file__).resolve().parents[1]
MAIN_SRC = (BACKEND / "main.py").read_text()

CLOSES = [
    44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4245, 45.8433, 46.0826, 45.8931, 46.0328,
    45.6140, 46.2820, 46.2820, 46.0028, 46.0328, 46.4116, 46.2222, 45.6439, 46.2122, 46.2521, 45.7137, 46.4515,
    45.7835, 45.3548, 44.0288, 44.1783, 44.2181, 44.5672, 43.4205, 42.6628, 43.1314,
]
RSI14 = [
    70.53, 66.32, 66.55, 69.41, 66.36, 57.97, 62.93, 63.26, 56.06, 62.38, 54.71, 50.42, 39.99, 41.46, 41.87,
    45.46, 37.30, 33.08, 37.77,
]


def _main_defs():
    tree = ast.parse(MAIN_SRC)
    return [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "rsi_wilder"]


def _main_rsi():
    (fn,) = _main_defs()
    code = compile(ast.Module(body=[fn], type_ignores=[]), "main.py", "exec",
                   flags=__future__.annotations.compiler_flag, dont_inherit=True)
    ns: dict = {}
    exec(code, ns)
    return ns["rsi_wilder"]


# ---------------------------------------------------------------- published values

def test_chartschool_worksheet_19_of_19():
    assert len(CLOSES) == 33 and len(RSI14) == 19
    got = [rsi_wilder(CLOSES[:k], 14) for k in range(15, len(CLOSES) + 1)]
    assert got == RSI14


def test_rsi2_hand_example():
    assert rsi_wilder([10, 11, 10.5, 10.2, 10.0, 9.8], 2) == 22.22


def test_default_period_is_14():
    assert rsi_wilder(CLOSES) == 37.77


# ---------------------------------------------------------------- negatives: too few prices

@pytest.mark.parametrize("prices,period", [
    ([], 14),
    ([44.0], 14),
    (CLOSES[:14], 14),
    ([10.0, 11.0], 2),
])
def test_NEG_too_few_prices_is_none_never_zero(prices, period):
    out = rsi_wilder(prices, period)
    assert out is None
    assert out != 0


def test_NEG_exactly_period_plus_one_is_a_number():
    assert rsi_wilder(CLOSES[:15], 14) == 70.53
    assert rsi_wilder([10.0, 11.0, 10.5], 2) is not None


# ---------------------------------------------------------------- negatives: degenerate series

def test_NEG_flat_is_100_no_zero_division():
    assert rsi_wilder([50.0] * 300, 14) == 100.0
    assert rsi_wilder([50.0] * 3, 2) == 100.0


def test_NEG_rising_only_is_100():
    assert rsi_wilder([float(i) for i in range(1, 60)], 14) == 100.0


def test_NEG_falling_only_is_0():
    assert rsi_wilder([float(i) for i in range(60, 1, -1)], 14) == 0.0
    assert rsi_wilder([float(i) for i in range(60, 1, -1)], 2) == 0.0


# ---------------------------------------------------------------- main.py delegate (AST, host 3.9 venv)

def test_main_def_equals_engine_on_worksheet():
    main_rsi = _main_rsi()
    for k in range(0, len(CLOSES) + 1):
        assert main_rsi(CLOSES[:k], 14) == rsi_wilder(CLOSES[:k], 14)
    assert [main_rsi(CLOSES[:k]) for k in range(15, len(CLOSES) + 1)] == RSI14


def test_main_def_equals_engine_on_random_walks():
    main_rsi = _main_rsi()
    rng = random.Random(20261209)
    for _ in range(200):
        n = rng.randint(1, 320)
        px = [100.0]
        for _ in range(n - 1):
            px.append(max(0.01, px[-1] * (1 + rng.gauss(0, 0.03))))
        for period in (2, 14):
            assert main_rsi(px, period) == rsi_wilder(px, period)


def test_NEG_compile_without_future_flag_fails_on_39_only():
    """Documents why the future flag is required: on 3.9 the bare compile cannot evaluate `float | None`."""
    import sys
    (fn,) = _main_defs()
    code = compile(ast.Module(body=[fn], type_ignores=[]), "main.py", "exec", dont_inherit=True)
    if sys.version_info < (3, 10):
        with pytest.raises(TypeError):
            exec(code, {})
    else:
        exec(code, {})


def test_NEG_main_signature_unchanged():
    (fn,) = _main_defs()
    assert ast.unparse(fn.returns) == "float | None"
    assert [a.arg for a in fn.args.args] == ["prices", "period"]
    assert ast.unparse(fn.args.args[0].annotation) == "list[float]"
    assert ast.unparse(fn.args.args[1].annotation) == "int"
    assert [ast.literal_eval(d) for d in fn.args.defaults] == [14]
    assert ast.get_docstring(fn) == "Classic Wilder RSI. Returns None if we don't yet have `period+1` prices."


# ---------------------------------------------------------------- single-engine source guard

def test_NEG_main_has_one_def_and_no_loop():
    defs = _main_defs()
    assert len(defs) == 1
    assert not any(isinstance(n, (ast.For, ast.While)) for n in ast.walk(defs[0]))
    assert len(MAIN_SRC.split("def rsi_wilder(")) == 2


def test_NEG_smoothing_expression_only_in_sepa_rsi():
    hits = []
    skip = {".venv", "tests", "scripts", "__pycache__", "node_modules", ".git"}
    for root, dirs, files in os.walk(BACKEND):
        dirs[:] = [d for d in dirs if d not in skip and not d.startswith(".")]
        for f in files:
            if not f.endswith(".py"):
                continue
            p = Path(root) / f
            try:
                txt = p.read_text()
            except (UnicodeDecodeError, OSError):
                continue
            if "(period - 1)" in txt:
                hits.append(p.relative_to(BACKEND).as_posix())
    assert hits == ["sepa/rsi.py"]


# ---------------------------------------------------------------- why the tab cannot use mood._rsi

def test_NEG_mood_rsi_is_cutler_not_wilder():
    from supply_demand.mood import _rsi
    cutler = _rsi(CLOSES, 14)
    assert round(cutler, 2) == 30.18
    assert rsi_wilder(CLOSES, 14) == 37.77
    assert round(cutler, 2) != rsi_wilder(CLOSES, 14)
