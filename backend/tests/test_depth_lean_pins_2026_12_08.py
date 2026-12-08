"""📖 Book lean — fences, words, doc and the served fixture (spec booklean rev 2 §4.3, pins-docs-e2e, 2026-12-08).

Ajay 2026-12-08 ~14:50 ET (relayed, unconfirmed — gate G0): "reg the order flow can you implement a bullish vs bearish
signal realtime sec on sec calculation based on ask vs spread."
🔴 OUTSIDE Gajjala (rule T2 "I don't use level2 at all"). DISPLAY ONLY: never an alert, gate, push, sort, size or
Auto-Pilot input. UNMEASURED. Nothing stored.

L1 backend fence · L2 frontend fence · L3 no new door · L4 nothing stored · L5 sign only · L6 tick wiring · L7 words
and doc · L8 the served fixture IS the code · L9 this file. Every check over source text also runs on a planted bad
snippet that must FAIL, and asserts its real targets exist (no vacuous pass). NEGATIVE cases are named `test_N_...`.

The fixture generator: `build_served_fixture()` drives the REAL `DepthManager` (a recording provider with
`fake = True`, a fake clock, `tick_second()` by hand; shapes copied from test_depth_service_2026_11_29.py) through one
scripted minute. Run as a script with `--write` it writes
`frontend/src/components/__fixtures__/book_lean_served_2026_12_08.json` with `D.dumps`; under pytest it writes nothing.
"""
from __future__ import annotations

import ast
import asyncio
import inspect
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from orderflow import depth as D            # noqa: E402
from orderflow import depth_service as S    # noqa: E402

REPO = BACKEND.parent
FRONTEND_SRC = REPO / "frontend" / "src"
DOCS = REPO / "docs" / "orderflow"
LEAN_DOC = DOCS / "book_lean.md"
DEPTH_DOC = DOCS / "depth_book.md"
FIXTURE = FRONTEND_SRC / "components" / "__fixtures__" / "book_lean_served_2026_12_08.json"
DEPTH_SRC = Path(D.__file__).read_text(encoding="utf-8")
SERVICE_SRC = Path(S.__file__).read_text(encoding="utf-8")
B_WORD = "bo" + "unce"
E_WORD = "ed" + "ge"
LEDG = "l" + E_WORD + "r"     # the store-file word, built so this file never holds the banned substring
ASK = ("reg the order flow can you implement a bullish vs bearish signal realtime sec on sec calculation based on ask "
       "vs spread.")

T0 = 1764421200.0          # 2025-11-29 08:00:00 ET (same clock as test_depth_service_2026_11_29.py)
ROWS = 5
FIXTURE_SYMBOL = "LEANA"
FIXTURE_BOOT = "f1x7"      # the manager's per-process `rev` prefix, pinned so the fixture is byte-stable


# ── the served fixture (C11) ───────────────────────────────────────────────────────────────────────────────────
class _Clock:
    def __init__(self, t: float = T0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class _RecProvider(D.DepthProvider):
    name = D.PROVIDER_FAKE
    fake = True

    def __init__(self) -> None:
        self.calls: list = []

    async def run(self, sink) -> None:
        await asyncio.Event().wait()

    async def stop(self) -> None:
        self.calls.append(("stop",))

    async def subscribe(self, symbol, num_rows, ref_price=None) -> None:
        self.calls.append(("sub", symbol))

    async def unsubscribe(self, symbol) -> None:
        self.calls.append(("unsub", symbol))

    def info(self) -> dict:
        return {"host": "test"}


def _op(pos, opn, side, price=0.0, size=0.0, mm="NSDQ"):
    return D.DepthOp(pos, opn, side, price, size, mm)


def _ins(side, price, size):
    return _op(0, D.OP_INSERT, side, price, size)


def _upd(side, price, size):
    return _op(0, D.OP_UPDATE, side, price, size)


def build_served_fixture() -> dict:
    """One scripted minute through the REAL manager, one second per step; returns the two served book payloads.

    buy (10.00 x 500 / 10.02 x 200) · no ops (a still second: the same bar again) · sell (200 / 500) · even (300 / 300) ·
    locked (the ask moved onto the bid) · crossed (the ask below the bid) · one_side (the ask deleted) · buy ·
    a two-second hole (the connection down, the way test_depth_service_2026_11_29.py makes a down period) · buy.
    """
    clock, mono, prov = _Clock(), _Clock(1000.0), _RecProvider()
    m = S.DepthManager(prov, max_symbols=3, num_rows=ROWS, row_rule=D.ROW_RULE_SHIFT, clock=clock, mono=mono)
    m._boot = FIXTURE_BOOT
    m.on_conn(True)
    asyncio.run(m.subscribe(FIXTURE_SYMBOL))
    t0 = int(T0)

    def step(i: int, ops: Optional[list] = None) -> None:
        if ops:
            m.on_ops(FIXTURE_SYMBOL, ops)
        clock.t = float(t0 + i)
        m.tick_second(clock.t)

    step(0, [_ins(D.SIDE_BID, 10.00, 500.0), _ins(D.SIDE_ASK, 10.02, 200.0)])          # buy
    step(1)                                                                             # still second: buy again
    step(2, [_upd(D.SIDE_BID, 10.00, 200.0), _upd(D.SIDE_ASK, 10.02, 500.0)])          # sell
    step(3, [_upd(D.SIDE_BID, 10.00, 300.0), _upd(D.SIDE_ASK, 10.02, 300.0)])          # even
    step(4, [_upd(D.SIDE_ASK, 10.00, 300.0)])                                          # locked
    blank_end = m.book(FIXTURE_SYMBOL)
    step(5, [_upd(D.SIDE_ASK, 9.98, 300.0)])                                           # crossed
    step(6, [_op(0, D.OP_DELETE, D.SIDE_ASK)])                                         # one_side
    step(7, [_ins(D.SIDE_ASK, 10.02, 200.0), _upd(D.SIDE_BID, 10.00, 500.0)])          # buy
    m.on_conn(False)                                                                    # the two-second hole
    step(8)
    step(9)
    m.on_conn(True)
    step(10, [_ins(D.SIDE_BID, 10.00, 500.0), _ins(D.SIDE_ASK, 10.02, 200.0)])         # buy
    valued_end = m.book(FIXTURE_SYMBOL)
    return {"valued_end": valued_end, "blank_end": blank_end}


def write_fixture() -> Path:
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(D.dumps(build_served_fixture()) + "\n", encoding="utf-8")
    return FIXTURE


# ── shared helpers ─────────────────────────────────────────────────────────────────────────────────────────────
SKIP_DIRS = frozenset({".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".git"})


def _walk(root: Path, exts: tuple) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if fn.endswith(exts):
                p = Path(dirpath) / fn
                try:
                    out[p.relative_to(root).as_posix()] = p.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
    return out


def _strict(text: str):
    def _no(c):
        raise ValueError(c)
    return json.loads(text, parse_constant=_no)


# ── L1 backend fence ───────────────────────────────────────────────────────────────────────────────────────────
BE_LEAN_RE = re.compile(r"book_lean|BOOK_LEAN_|BookLean")
BE_LEAN_ALLOWED = frozenset({"orderflow/depth.py", "orderflow/depth_service.py"})


def l1_offenders(files: Dict[str, str]) -> List[str]:
    """Backend `.py` files (tests excluded) that name the lean outside depth.py / depth_service.py."""
    return sorted(rel for rel, src in files.items()
                  if not rel.startswith("tests/") and rel not in BE_LEAN_ALLOWED and BE_LEAN_RE.search(src))


def _backend_files() -> Dict[str, str]:
    return _walk(BACKEND, (".py",))


def test_l1_the_lean_lives_in_depth_and_the_service_only():
    files = _backend_files()
    for rel in BE_LEAN_ALLOWED:
        assert rel in files and BE_LEAN_RE.search(files[rel]), rel          # no vacuous pass
    assert len(files) > 50
    assert l1_offenders(files) == []


PLANTED_BE = ["orderflow/depth_rank.py", "orderflow/depth_api.py", "orderflow/depth_ibkr.py",
              "trading/autopilot_engine.py", "push/sender.py", "supply_demand/demand_alerts.py",
              "supply_demand/zones.py", "chart_maps/gajjala/lane.py", "autopilot/engine.py", "events/x.py"]


def test_N_l1_planted_lean_names_outside_the_two_files_bite():
    for rel in PLANTED_BE:
        for snippet in ("x = D.book_lean(b, a)\n", "n = D.BOOK_LEAN_STRIP_S\n", "c: BookLean = None\n"):
            assert l1_offenders({rel: snippet}) == [rel], (rel, snippet)


def test_N_l1_tomorrow_bias_lean_names_do_not_bite():
    tb = BACKEND / "options" / "tomorrow_bias.py"
    assert tb.is_file()
    src = tb.read_text(encoding="utf-8")
    assert "LEAN_THRESH" in src and '"lean"' in src                          # the look-alike names are really there
    assert l1_offenders({"options/tomorrow_bias.py": src}) == []
    assert l1_offenders({"options/tomorrow_bias.py": 'LEAN_THRESH = 0.1\nout = {"lean": 1, "LEAN_UP": 2}\n'}) == []


# ── L2 frontend fence ──────────────────────────────────────────────────────────────────────────────────────────
FE_LEAN_RE = re.compile(r"book_lean|depthLean|DepthLean|BookLean")
FE_LEAN_ALLOWED = frozenset({"lib/depthLean.ts", "lib/depthBook.ts", "components/DepthLean.tsx",
                             "components/DepthLadder.tsx", "components/DepthBookSlot.tsx"})
FE_TEST_RE = re.compile(r"\.test\.tsx?$")


def l2_offenders(files: Dict[str, str]) -> List[str]:
    """FE source files (tests excluded) that name the lean outside the five lean / book files."""
    return sorted(rel for rel, src in files.items()
                  if not FE_TEST_RE.search(rel) and rel not in FE_LEAN_ALLOWED and FE_LEAN_RE.search(src))


def test_l2_the_lean_lives_in_five_fe_files_only():
    files = _walk(FRONTEND_SRC, (".ts", ".tsx"))
    for rel in FE_LEAN_ALLOWED:
        assert rel in files and FE_LEAN_RE.search(files[rel]), rel          # no vacuous pass
    assert len(files) > 100
    assert l2_offenders(files) == []


PLANTED_FE = ["components/OrderFlowTab.tsx", "lib/depthRank.ts", "hooks/useDepthRank.ts", "components/GajjalaBoard.tsx",
              "components/GajjalaWatchTile.tsx", "components/GajjalaWatchBoard.tsx", "components/AlertsPanel.tsx",
              "lib/pushRules.ts", "components/NotifBell.tsx", "lib/watchSort.ts", "pages/ChartMaps.tsx"]


def test_N_l2_planted_lean_names_outside_the_five_files_bite():
    for rel in PLANTED_FE:
        for snippet in ("import { DepthLean } from './DepthLean';\n", "const x = book.book_lean;\n",
                        "import { parseDepthLean } from '../lib/depthLean';\n"):
            assert l2_offenders({rel: snippet}) == [rel], (rel, snippet)
    assert l2_offenders({"components/OrderFlowTab.test.tsx": "const x = book.book_lean;\n"}) == []


# ── L3 no new door ─────────────────────────────────────────────────────────────────────────────────────────────
SERVICE_ROUTES = ["/health", "/status", "/subscribe", "/book/{symbol}", "/rank", "/history/{symbol}"]


def router_count(src: str) -> int:
    return len(re.findall(r"^\s*@router\.", src, re.M))


def app_routes(src: str) -> List[str]:
    return re.findall(r"^\s*@app\.\w+\(\s*\"([^\"]+)\"", src, re.M)


def dockerfile_copies(text: str) -> List[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip().upper().startswith("COPY ")]


def test_l3_no_new_route_no_new_file_no_new_slot():
    api_src = (BACKEND / "orderflow" / "depth_api.py").read_text(encoding="utf-8")
    assert router_count(api_src) == 6
    assert not BE_LEAN_RE.search(api_src)
    assert sorted(app_routes(SERVICE_SRC)) == sorted(SERVICE_ROUTES)
    copies = dockerfile_copies((BACKEND / "Dockerfile.depth").read_text(encoding="utf-8"))
    orderflow = [c for c in copies if "orderflow/" in c]
    assert len(orderflow) == 1
    assert orderflow[0].split()[1:-1] == ["orderflow/__init__.py", "orderflow/depth.py", "orderflow/depth_ibkr.py",
                                         "orderflow/depth_rank.py", "orderflow/depth_service.py"]
    assert D.MAX_SYMBOLS_DEFAULT == 3


def test_N_l3_a_seventh_route_or_a_lean_route_bites():
    api_src = (BACKEND / "orderflow" / "depth_api.py").read_text(encoding="utf-8")
    assert router_count(api_src + '\n@router.get("/orderflow/depth/{symbol}/lean")\nasync def x(): ...\n') == 7
    planted = SERVICE_SRC + '\n    @app.get("/lean/{symbol}")\n    async def lean(symbol: str): ...\n'
    assert sorted(app_routes(planted)) != sorted(SERVICE_ROUTES)
    assert BE_LEAN_RE.search('def f():\n    return book_lean_payload(x)\n')


# ── L4 nothing stored ──────────────────────────────────────────────────────────────────────────────────────────
_WRITE_MODES = ("w", "a", "x", "+")
_STORE_MODULES = frozenset({"pickle", "shelve", "sqlite3", "pymongo", "motor", "dbm", "csv", "tempfile", "shutil"})
_WRITE_ATTRS = frozenset({"write_text", "write_bytes", "dump", "touch", "mkdir", "makedirs", "insert_one",
                          "insert_many", "update_one", "replace_one"})


def disk_writes(src: str) -> List[str]:
    """Every way `src` could put a number on disk (re-implemented from test_depth_rank_pins_2026_12_07.py):
    `open(..., 'w'/'a'/'x'/'+')`, a store module import, `write_text` / `json.dump` / a Mongo insert. A read-only
    open (`__file__`, the replay file) is fine."""
    bad: List[str] = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            bad += [f"import {a.name}" for a in node.names if a.name.split(".")[0] in _STORE_MODULES]
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in _STORE_MODULES:
            bad.append(f"from {node.module}")
        elif isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if name == "open":
                mode: Optional[ast.AST] = node.args[1] if len(node.args) > 1 else None
                for k in node.keywords:
                    if k.arg == "mode":
                        mode = k.value
                if mode is not None and not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
                    bad.append("open with a computed mode")
                elif mode is not None and any(c in mode.value for c in _WRITE_MODES):
                    bad.append(f"open mode {mode.value!r}")
            elif name in _WRITE_ATTRS:
                bad.append(name)
    return bad


def test_l4_depth_and_service_write_nothing():
    assert "open(" in DEPTH_SRC                                              # the read-only opens are really there
    assert disk_writes(DEPTH_SRC) == []
    assert disk_writes(SERVICE_SRC) == []


def test_l4_no_lean_record_or_outcomes_file():
    hits = []
    for dirpath, dirnames, filenames in os.walk(BACKEND):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        hits += [f for f in filenames if re.search(r"book_lean.*(" + LEDG + "|outcomes)", f)]
    assert hits == []


def test_N_l4_planted_writes_bite():
    for snippet in ("open(p, 'w').write(x)\n", "open(p, mode='a')\n", "import sqlite3\n", "from pymongo import X\n",
                    "Path(p).write_text(s)\n", "json.dump(x, f)\n", "db.lean.insert_one(x)\n", "open(p, m)\n"):
        assert disk_writes(snippet), snippet
    assert disk_writes("open(__file__, 'rb').read()\nopen(path)\nopen(path, 'r')\n") == []


# ── L5 sign only ───────────────────────────────────────────────────────────────────────────────────────────────
SIZE_NAMES = frozenset({"bid_size", "ask_size", "total", "size"})
PRICE_NAMES = frozenset({"bid", "ask", "price", "micro"})
FE_HALF_RE = re.compile(r"[<>]=?\s*0?\.5\b|0?\.5\s*[<>]")
FE_LEAN_FILES = ("lib/depthLean.ts", "components/DepthLean.tsx")


def _func(src: str, name: str) -> ast.FunctionDef:
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"no function {name}")


def _is_none(n: ast.AST) -> bool:
    return isinstance(n, ast.Constant) and n.value is None


def _is_int_zero(n: ast.AST) -> bool:
    return isinstance(n, ast.Constant) and type(n.value) is int and n.value == 0


def sign_only_offenders(fn: ast.AST) -> List[str]:
    """Inside `fn`: any float constant, or a comparison that is not size-vs-size, price-vs-price, against the int 0,
    or `is` / `is not` against None."""
    bad: List[str] = []
    for node in ast.walk(fn):
        if isinstance(node, ast.Constant) and type(node.value) is float:
            bad.append(f"float constant {node.value!r}")
        if not isinstance(node, ast.Compare):
            continue
        left = node.left
        for opn, right in zip(node.ops, node.comparators):
            if isinstance(opn, (ast.Is, ast.IsNot)) and (_is_none(right) or _is_none(left)):
                ok = True
            elif isinstance(left, ast.Name) and isinstance(right, ast.Name):
                ok = ({left.id, right.id} <= SIZE_NAMES) or ({left.id, right.id} <= PRICE_NAMES)
            elif isinstance(left, ast.Name) and _is_int_zero(right):
                ok = left.id in SIZE_NAMES | PRICE_NAMES
            else:
                ok = False
            if not ok:
                bad.append(ast.unparse(node))
            left = right
    return bad


def test_l5_book_lean_decides_on_the_sign_only():
    fns = [_func(DEPTH_SRC, n) for n in ("book_lean", "_book_lean_best")]
    compares = [n for f in fns for n in ast.walk(f) if isinstance(n, ast.Compare)]
    assert len(compares) >= 6                                                 # no vacuous pass
    for f in fns:
        assert sign_only_offenders(f) == [], f.name


def test_l5_fe_lean_files_hold_no_comparison_against_a_half():
    for rel in FE_LEAN_FILES:
        p = FRONTEND_SRC / rel
        assert p.is_file(), rel
        assert not FE_HALF_RE.search(p.read_text(encoding="utf-8")), rel


def test_N_l5_planted_thresholds_bite_and_none_checks_do_not():
    for snippet in ("def book_lean(b, a):\n    if lean > 0.7:\n        pass\n",
                    "def book_lean(b, a):\n    return lean >= 0.5\n",
                    "def book_lean(b, a):\n    return bid_size > 100\n",
                    "def book_lean(b, a):\n    return bid_size > ask\n",
                    "def book_lean(b, a):\n    return round(lean, 4) > half\n"):
        assert sign_only_offenders(_func(snippet, "book_lean")), snippet
    assert sign_only_offenders(_func("def book_lean(b, a):\n    if x is None:\n        pass\n", "book_lean")) == []
    assert sign_only_offenders(_func("def book_lean(b, a):\n    return ask < bid or bid_size <= 0\n",
                                     "book_lean")) == []
    for ts in ("if (lean > 0.5) up = true;\n", "const up = c.lean >= .5;\n", "return 0.5 < lean;\n"):
        assert FE_HALF_RE.search(ts), ts


# ── L6 tick wiring ─────────────────────────────────────────────────────────────────────────────────────────────
def _is_col_seq_bump(st: ast.stmt) -> bool:
    return (isinstance(st, ast.AugAssign) and isinstance(st.target, ast.Attribute) and st.target.attr == "col_seq")


def _is_role_book_guard(test: ast.AST) -> bool:
    return (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)
            and isinstance(test.left, ast.Attribute) and test.left.attr == "role"
            and isinstance(test.comparators[0], ast.Attribute) and test.comparators[0].attr == "ROLE_BOOK")


def _appends_lean(nodes: List[ast.stmt]) -> bool:
    for st in nodes:
        for n in ast.walk(st):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "append"
                    and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "lean"):
                return True
    return False


def tick_wiring_problems(src: str) -> List[str]:
    """In `tick_second`: the lean append sits behind `role == R.ROLE_BOOK`, in the SAME statement list as
    `col_seq += 1` and before it (so every cell moves `rev`); no other lean append anywhere in the function."""
    fn = _func(src, "tick_second")
    blocks = [getattr(n, "body") for n in ast.walk(fn) if isinstance(getattr(n, "body", None), list)]
    good = 0
    for body in blocks:
        bump = [i for i, st in enumerate(body) if _is_col_seq_bump(st)]
        if not bump:
            continue
        for i, st in enumerate(body[:bump[0]]):
            if isinstance(st, ast.If) and _is_role_book_guard(st.test) and _appends_lean(st.body):
                good += 1
    total = sum(1 for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr == "append" and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "lean")
    out = []
    if good != 1:
        out.append(f"guarded lean appends beside col_seq: {good}")
    if total != 1:
        out.append(f"lean appends in tick_second: {total}")
    return out


SUBSCRIBE_CALLS = frozenset({"subscribe", "unsubscribe", "_schedule_resync", "_sample_start", "_spawn"})


def test_l6_the_cell_rides_col_seq_behind_his_book_only():
    assert tick_wiring_problems(SERVICE_SRC) == []
    fn = _func(SERVICE_SRC, "tick_second")
    called = {n.func.attr for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert "book_lean_cell" in called and not (called & SUBSCRIBE_CALLS)


def test_l6_on_ops_names_no_lean_and_no_quiet_or_ops_tick():
    assert "lean" not in inspect.getsource(S.DepthManager.on_ops)
    assert not re.search(r"\bops_tick\b", SERVICE_SRC)
    assert not re.search(r"\bquiet\b", SERVICE_SRC)       # `_unsubscribe_quiet` (pre-existing) is a different name
    assert not hasattr(S._Sym("X", ROWS, D.ROW_RULE_SHIFT, D.ROW_RULE_OVERWRITE, 0.0, None), "ops_tick")


def test_N_l6_planted_wiring_bites():
    unguarded = SERVICE_SRC.replace("            if e.role == R.ROLE_BOOK:\n                e.lean.append(",
                                    "            if True:\n                e.lean.append(")
    assert unguarded != SERVICE_SRC and tick_wiring_problems(unguarded)
    moved = SERVICE_SRC.replace("            e.col_seq += 1\n", "", 1)
    assert moved != SERVICE_SRC and tick_wiring_problems(moved)
    assert re.search(r"\bops_tick\b", "        e.ops_tick += applied\n")
    assert re.search(r"\bquiet\b", 'BOOK_LEAN_WHY_QUIET = "quiet"\n')
    assert not re.search(r"\bquiet\b", "async def _unsubscribe_quiet(self): ...\n")


# ── L7 words and doc ───────────────────────────────────────────────────────────────────────────────────────────
def served_words() -> Dict[str, str]:
    w = {"BOOK_LEAN_WHAT": D.BOOK_LEAN_WHAT, "BOOK_LEAN_HONESTY": D.BOOK_LEAN_HONESTY,
         "BOOK_LEAN_TEXT_BUY": D.BOOK_LEAN_TEXT_BUY, "BOOK_LEAN_TEXT_SELL": D.BOOK_LEAN_TEXT_SELL,
         "BOOK_LEAN_TEXT_EVEN": D.BOOK_LEAN_TEXT_EVEN, "BOOK_LEAN_TEXT_BLANK": D.BOOK_LEAN_TEXT_BLANK,
         "BOOK_LEAN_DETAIL": D.BOOK_LEAN_DETAIL, "BOOK_LEAN_TITLE": D.BOOK_LEAN_TITLE,
         "BOOK_LEAN_TITLE_BLANK": D.BOOK_LEAN_TITLE_BLANK, "BOOK_LEAN_LABEL": D.BOOK_LEAN_LABEL,
         "BOOK_LEAN_TAG": D.BOOK_LEAN_TAG}
    for k, v in D.BOOK_LEAN_WHY_WORDS.items():
        w[f"BOOK_LEAN_WHY_WORDS[{k}]"] = v
    return w


def doc_missing(doc: str, words: Dict[str, str]) -> List[str]:
    """Names whose exact served text is not in `doc`."""
    return sorted(n for n, w in words.items() if not isinstance(w, str) or not w or w not in doc)


DOC_MUST = [ASK, "🔴", "UNMEASURED", "DISPLAY ONLY", "1512.03492", "1312.0514", "2112.13213", "Stoikov",
            "weighted mid-price", "not his micro-price", "large liquid stocks", "none under $5", "HIS CALL",
            "Nothing is stored", "a still book repeats its bar"]
# Numbers from spec §1.4 (one window, no script / CI / placebo shipped) must never reach the doc (trap 6.22).
DOC_NEVER = ["18/27", "117/170", "85/115", "264/372", "241/425", "808/898", "434/726", "393/726", "463 / 263"]


def test_l7_book_lean_doc_quotes_every_served_word_byte_for_byte():
    doc = LEAN_DOC.read_text(encoding="utf-8")
    assert len(served_words()) == 16
    assert doc_missing(doc, served_words()) == []
    for words in DOC_MUST:
        assert words in doc, words
    for n in DOC_NEVER:
        assert n not in doc, n
    assert "Stoikov microprice" not in doc and "Stoikov's microprice" not in doc


def test_l7_depth_book_lists_the_key_and_links_the_doc():
    doc = DEPTH_DOC.read_text(encoding="utf-8")
    sec7 = doc.split("## 7. Payloads", 1)[1].split("## 8.", 1)[0]
    assert "agg, book_lean, col_seq" in sec7 and "book_lean.md" in sec7
    sec22 = doc.split("## 22. Tests", 1)[1]
    for f in ("test_depth_lean_2026_12_08.py", "test_depth_lean_pins_2026_12_08.py", "depthLean.test.ts",
              "DepthLean.test.tsx", "DepthLean.served_2026_12_08.test.tsx"):
        assert f in sec22, f
    row = re.search(r"^\| `HONESTY` \| `(.+)` \|$", doc, re.M)
    assert row and row.group(1) == D.HONESTY                                    # his words, untouched (C5)
    assert "no study says the book predicts price" in D.HONESTY


def test_l7_the_what_sentence_names_the_fe_imbalance_word():
    ts = (FRONTEND_SRC / "lib" / "depthBook.ts").read_text(encoding="utf-8")
    m = re.search(r"\bimbalance:\s*'([^']+)'", ts)
    assert m and m.group(1)
    assert f"the {m.group(1)} %" in D.BOOK_LEAN_WHAT
    assert f"({D.AGG_LEVELS} price levels a side)" in D.BOOK_LEAN_WHAT


def _lean_block() -> str:
    head = DEPTH_SRC.index("BOOK_LEAN_STRIP_S = ")
    return DEPTH_SRC[head:DEPTH_SRC.index("def book_lean_payload", head)]


def test_l7_the_b_word_is_on_no_lean_surface():
    surfaces = {"depth.py lean block": _lean_block(), "book_lean.md": LEAN_DOC.read_text(encoding="utf-8")}
    for rel in FE_LEAN_FILES:
        surfaces[rel] = (FRONTEND_SRC / rel).read_text(encoding="utf-8")
    for name, text in surfaces.items():
        assert len(text) > 500, name
        assert B_WORD not in text.lower(), name
    assert "reversal" not in D.BOOK_LEAN_WHAT                                   # the lean is not a reversal call


def test_N_l7_a_drifted_word_bites():
    doc = LEAN_DOC.read_text(encoding="utf-8")
    words = served_words()
    for name in ("BOOK_LEAN_WHAT", "BOOK_LEAN_TEXT_BUY", "BOOK_LEAN_WHY_WORDS[locked]", "BOOK_LEAN_TITLE"):
        drifted = dict(words)
        drifted[name] = words[name] + "!"
        assert doc_missing(doc, drifted) == [name], name
    assert doc_missing(doc.replace(D.BOOK_LEAN_HONESTY, D.BOOK_LEAN_HONESTY.replace("Not advice", "")), words) \
        == ["BOOK_LEAN_HONESTY"]


# ── L8 the fixture IS the code (C11) ───────────────────────────────────────────────────────────────────────────
ALL_MARKS = {"buy", "sell", "even", "locked", "crossed", "one_side", "gap"}


def _fixture() -> dict:
    assert FIXTURE.is_file(), "run: .venv/bin/python tests/test_depth_lean_pins_2026_12_08.py --write"
    return _strict(FIXTURE.read_text(encoding="utf-8"))


def test_l8_the_fixture_equals_a_fresh_build():
    built = _strict(D.dumps(build_served_fixture()))
    assert _fixture() == built


def test_l8_the_fixture_holds_every_mark_the_real_book_can_make():
    fx = _fixture()
    v, b = fx["valued_end"], fx["blank_end"]
    for p in (v, b):
        assert p["state"] == D.STATE_OK and p["banner"] == "FAKE FEED" and p["fake"] is True
        bl = p["book_lean"]
        assert list(bl) == list(D.BOOK_LEAN_KEYS) and list(bl["now"]) == list(D.BOOK_LEAN_NOW_KEYS)
        assert len(bl["lean"]) == len(bl["mark"]) == D.BOOK_LEAN_STRIP_S
    marks = set(v["book_lean"]["mark"]) | set(b["book_lean"]["mark"])
    assert marks == ALL_MARKS
    vm, vl = v["book_lean"]["mark"], v["book_lean"]["lean"]
    assert vm[-11:] == ["buy", "buy", "sell", "even", "locked", "crossed", "one_side", "buy", "gap", "gap", "buy"]
    assert any(vm[i] == vm[i + 1] == "buy" and vl[i] == vl[i + 1] is not None for i in range(59))   # the still second
    assert v["book_lean"]["now"]["side"] == "buy" and v["book_lean"]["now"]["detail"] == "best bid 500 vs best ask 200 only"
    assert b["book_lean"]["now"]["why"] == "locked" and b["book_lean"]["mark"][-1] == "locked"
    assert b["book_lean"]["now"]["text"] == D.BOOK_LEAN_TEXT_BLANK
    assert b["book_lean"]["now"]["detail"] == D.BOOK_LEAN_WHY_WORDS["locked"]
    assert "NaN" not in FIXTURE.read_text(encoding="utf-8") and "Infinity" not in FIXTURE.read_text(encoding="utf-8")


def test_N_l8_a_fixture_with_one_mark_changed_fails_the_equality():
    fx = _fixture()
    built = _strict(D.dumps(build_served_fixture()))
    fx["valued_end"]["book_lean"]["mark"][-1] = "sell"
    assert fx != built
    fx2 = _fixture()
    fx2["blank_end"]["book_lean"]["now"]["text"] = "drifted"
    assert fx2 != built


def test_N_l8_pytest_writes_nothing():
    before = FIXTURE.stat().st_mtime_ns
    build_served_fixture()
    assert FIXTURE.stat().st_mtime_ns == before


# ── L9 this file ───────────────────────────────────────────────────────────────────────────────────────────────
def test_l9_header_carries_the_ask_and_the_tags_and_names_no_banned_word():
    text = Path(__file__).read_text(encoding="utf-8")
    head = text[:1200]
    for words in ("signal realtime sec on sec calculation based on ask", "🔴", "DISPLAY ONLY", "UNMEASURED"):
        assert words in head, words
    low = text.lower()
    assert B_WORD not in low and E_WORD not in low


if __name__ == "__main__":
    if "--write" in sys.argv[1:]:
        print(write_fixture())
    else:
        print("usage: .venv/bin/python tests/test_depth_lean_pins_2026_12_08.py --write")
