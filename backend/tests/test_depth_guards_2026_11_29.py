"""📖 IBKR live order book — the source guards G1-G11 (spec 4 be-guards, wave 3, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please"
🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book). DISPLAY ONLY, UNMEASURED, READ-ONLY.

C10: these guards run only once every other package is on disk, so each one first asserts its target files EXIST
(no vacuous pass), and each one is also run against a planted bad snippet that must FAIL (a guard that passes
everything fails here). Banned words are built by concatenation, so this file never carries them itself.
Every guard is a pure function over source texts; the real tree and the planted snippets go through the same code.
NEGATIVE cases are marked "N:".

2026-12-07 (🧱 Order Flow tab, spec orderflow_tab rev 2, WP-D): `orderflow/depth_rank.py` joins the depth files (G1, G5,
G6, G7 stdlib + `.depth`; the service may import it). FE: `lib/depthRank.ts` and `hooks/useDepthRank.ts` join the FE
depth files; only `components/OrderFlowTab.tsx` reads them. Ajay allowed ONE rank, on the 🧱 tab only (his call Q1).
2026-12-08 (📖 book lean, spec booklean rev 2, 4.3 step 1): `lib/depthLean.ts` and `components/DepthLean.tsx` join the FE
depth files, so the G8 fence covers them (no alert / push / sort / 🚩 board file may import the lean).
"""
from __future__ import annotations

import ast
import importlib.util
import os
import re
import sys
import sysconfig
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

import pytest

from orderflow import depth as D

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FE_SRC = REPO / "frontend" / "src"

# The backend depth files (relative to backend/) and the probe script.
DEPTH_PY = "orderflow/depth.py"
DEPTH_IBKR_PY = "orderflow/depth_ibkr.py"
DEPTH_SERVICE_PY = "orderflow/depth_service.py"
DEPTH_API_PY = "orderflow/depth_api.py"
PROBE_PY = "scripts/depth_ib_async_probe.py"
ORDERFLOW_API_PY = "orderflow/api.py"
DEPTH_RANK_PY = "orderflow/depth_rank.py"            # 2026-12-07 🧱 tab (his call Q1: ONE rank, this tab only)
DEPTH_MODULE_FILES = (DEPTH_PY, DEPTH_IBKR_PY, DEPTH_SERVICE_PY, DEPTH_API_PY, DEPTH_RANK_PY)
DEPTH_BACKEND_FILES = DEPTH_MODULE_FILES + (PROBE_PY,)
DEPTH_MODS = ("orderflow.depth", "orderflow.depth_ibkr", "orderflow.depth_service", "orderflow.depth_api",
              "orderflow.depth_rank")

# The frontend depth files (relative to frontend/src/).
FE_RANK_FILES = ("lib/depthRank.ts", "hooks/useDepthRank.ts")       # 2026-12-07 🧱 tab
FE_RANK_TAB = "components/OrderFlowTab.tsx"
FE_DEPTH_FILES = ("lib/depthBook.ts", "lib/depthHeat.ts", "hooks/useDepthBook.ts", "components/DepthBookSlot.tsx",
                  "components/DepthLadder.tsx", "components/DepthHeatLayer.tsx",
                  "lib/depthLean.ts", "components/DepthLean.tsx") + FE_RANK_FILES
FE_DEPTH_NAMES = frozenset(Path(p).stem for p in FE_DEPTH_FILES)
FE_RANK_NAMES = frozenset(Path(p).stem for p in FE_RANK_FILES)
FE_ALLOWED_IMPORTERS = frozenset({"components/PatternChart.tsx", "components/GgCardView.tsx",
                                  "components/GajjalaWatchBoard.tsx", "components/CommonWatchBook.tsx",
                                  FE_RANK_TAB,
                                  "components/ExpandView.tsx"}) | frozenset(FE_DEPTH_FILES)   # 2026-12-29: the shared ⤢
# The rank is read by the 🧱 tab only (spec 3.4 "no alert, gate, push, size, lane or 🚩 board column reads this").
FE_RANK_IMPORTERS = frozenset({FE_RANK_TAB}) | frozenset(FE_RANK_FILES)
FE_NO_EMAIL_FILES = FE_DEPTH_FILES + (FE_RANK_TAB,)
FE_NEVER_IMPORTERS = ("components/GajjalaWatchTile.tsx", "components/GajjalaBoard.tsx")

SKIP_DIRS = {".venv", "tests", "__pycache__", "node_modules", ".git", ".pytest_cache", ".mypy_cache"}

# G1 — built by concatenation so this file never names them.
ORDER_TOKENS = tuple(a + b for a, b in (
    ("place", "Order"), ("cancel", "Order"), ("reqGlobal", "Cancel"), ("whatIf", "Order"), ("bracket", "Order"),
    ("oneCancels", "All"), ("exercise", "Options"), ("reqOpen", "Orders"), ("reqAllOpen", "Orders"),
    ("reqCompleted", "Orders"), ("req", "Executions"), ("req", "Positions"), ("reqAccount", "Updates"),
    ("reqAccount", "Summary"), ("Market", "Order"), ("Limit", "Order"), ("Stop", "Order")))

# G2 — the complete attribute lists of spec 3.5.
IB_ATTRS = frozenset({"connectAsync", "disconnect", "isConnected", "qualifyContractsAsync", "reqMktDepth",
                      "cancelMktDepth", "reqMktDepthExchangesAsync", "errorEvent", "disconnectedEvent",
                      "pendingTickersEvent"})
TICKER_ATTRS = frozenset({"domTicks"})
TICK_ATTRS = frozenset({"position", "operation", "side", "price", "size", "marketMaker"})

LIB_NAMES = ("ib_" + "async", "ib_" + "insync")
SIDE_DOOR = ("/orderflow/" + "depth", "DEPTH_SERVICE" + "_URL", "depth" + ":8010")

# G7 — the import lists of spec 3.2 / 3.5 / 3.6 / 3.8.
CORE_STDLIB = frozenset({"__future__", "array", "asyncio", "collections", "datetime", "json", "math", "os", "random",
                         "re", "time", "typing", "zlib", "zoneinfo"})
G7_BANNED_TOPS = frozenset({"trading", "push", "pymongo", "requests", "sepa", "live_feed", "live_hub"})
SERVICE_SIBLINGS = frozenset({"depth", "depth_rank"})          # 2026-12-07: the service may import the rank module


# ── helpers ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _require(paths: Iterable[Path]) -> None:
    """C10: no vacuous pass — every target of a guard is on disk."""
    missing = [str(p) for p in paths if not p.is_file()]
    assert not missing, f"guard target missing: {missing}"


def _backend_sources() -> Dict[str, str]:
    """Every backend .py, tests and .venv excluded, keyed by its path relative to backend/ (posix)."""
    out: Dict[str, str] = {}
    for root, dirs, files in os.walk(BACKEND):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for f in files:
            if f.endswith(".py"):
                p = Path(root) / f
                out[p.relative_to(BACKEND).as_posix()] = p.read_text(encoding="utf-8", errors="replace")
    return out


def _depth_backend_sources() -> Dict[str, str]:
    paths = [BACKEND / rel for rel in DEPTH_BACKEND_FILES]
    _require(paths)
    return {rel: _read(BACKEND / rel) for rel in DEPTH_BACKEND_FILES}


def _fe_sources() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for root, dirs, files in os.walk(FE_SRC):
        dirs[:] = [d for d in dirs if d != "node_modules" and not d.startswith(".")]
        for f in files:
            if f.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs")):
                p = Path(root) / f
                out[p.relative_to(FE_SRC).as_posix()] = p.read_text(encoding="utf-8", errors="replace")
    return out


def _parse(src: str) -> Optional[ast.Module]:
    try:
        return ast.parse(src)
    except SyntaxError:
        return None


# ── G1 read-only ────────────────────────────────────────────────────────────────────────────────────────────────
def g1_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    return [(rel, tok) for rel, src in files.items() for tok in ORDER_TOKENS if tok in src]


def test_g1_no_order_word_anywhere_in_the_depth_backend_files():
    """G1 (C8): no order-capable call is named anywhere (code, strings, comments) in the six backend files
    (`depth_rank.py` joined 2026-12-07)."""
    assert g1_offenders(_depth_backend_sources()) == []


@pytest.mark.parametrize("tok", ORDER_TOKENS)
def test_negative_g1_bites_on_every_banned_word(tok):
    assert g1_offenders({"orderflow/depth_ibkr.py": f"x = 1  # {tok}\n"}) == [("orderflow/depth_ibkr.py", tok)]


# ── G2 attribute allowlist ──────────────────────────────────────────────────────────────────────────────────────
def g2_reads(src: str) -> Dict[str, Set[str]]:
    """Attributes read off the ib object (`ib`, `self._ib`), a ticker (`ticker`, `self._tickers[...]`), a tick (`t`)."""
    seen: Dict[str, Set[str]] = {"ib": set(), "ticker": set(), "tick": set()}
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Attribute):
            continue
        v = node.value
        if isinstance(v, ast.Name) and v.id == "ib":
            seen["ib"].add(node.attr)
        elif isinstance(v, ast.Attribute) and v.attr == "_ib" and isinstance(v.value, ast.Name) and v.value.id == "self":
            seen["ib"].add(node.attr)
        elif isinstance(v, ast.Name) and v.id == "ticker":
            seen["ticker"].add(node.attr)
        elif isinstance(v, ast.Subscript) and isinstance(v.value, ast.Attribute) and v.value.attr == "_tickers":
            seen["ticker"].add(node.attr)
        elif isinstance(v, ast.Name) and v.id == "t":
            seen["tick"].add(node.attr)
    return seen


def g2_offenders(src: str) -> Set[str]:
    s = g2_reads(src)
    return (s["ib"] - IB_ATTRS) | (s["ticker"] - TICKER_ATTRS) | (s["tick"] - TICK_ATTRS)


def test_g2_depth_ibkr_reads_only_the_allowlisted_attributes():
    """G2 (C8): every attribute read off the ib object, a ticker and a tick is on the 3.5 lists (AST)."""
    _require([BACKEND / DEPTH_IBKR_PY])
    src = _read(BACKEND / DEPTH_IBKR_PY)
    seen = g2_reads(src)
    assert seen["ib"] and seen["ticker"] and seen["tick"], "no vacuous pass: the walker found the reads"
    assert g2_offenders(src) == set()
    assert not any(isinstance(n, ast.Attribute) and n.attr in ("domBids", "domAsks") for n in ast.walk(ast.parse(src)))


@pytest.mark.parametrize("snippet,bad", [
    ("def f(ib):\n    ib.reqAccountValues()\n", "reqAccountValues"),
    ("def f(self):\n    self._ib.client.send()\n", "client"),
    ("def f(ticker):\n    return ticker.domBids\n", "domBids"),
    ("def f(self, s):\n    return self._tickers[s].bidSize\n", "bidSize"),
    ("def f(ticks):\n    return [t.time for t in ticks]\n", "time"),
])
def test_negative_g2_bites_on_an_attribute_off_the_list(snippet, bad):
    assert g2_offenders(snippet) == {bad}


# ── G3 readonly=True literal ────────────────────────────────────────────────────────────────────────────────────
def g3_ok(src: str) -> bool:
    calls = [n for n in ast.walk(ast.parse(src))
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "connectAsync"]
    if len(calls) != 1:
        return False
    kws = {k.arg: k.value for k in calls[0].keywords if k.arg}
    v = kws.get("readonly")
    return isinstance(v, ast.Constant) and v.value is True


def test_g3_connect_carries_readonly_true_as_a_literal():
    """G3 (C8): the one `connectAsync` call carries `readonly=True` as a literal (AST)."""
    _require([BACKEND / DEPTH_IBKR_PY])
    assert g3_ok(_read(BACKEND / DEPTH_IBKR_PY))


@pytest.mark.parametrize("snippet", [
    "async def f(ib):\n    await ib.connectAsync('h', 1, clientId=1)\n",
    "async def f(ib, ro):\n    await ib.connectAsync('h', 1, clientId=1, readonly=ro)\n",
    "async def f(ib):\n    await ib.connectAsync('h', 1, clientId=1, readonly=False)\n",
    "async def f(ib):\n    await ib.connectAsync('h', 1, readonly=True)\n    await ib.connectAsync('h', 2)\n",
    "def f():\n    pass\n",
])
def test_negative_g3_bites(snippet):
    assert g3_ok(snippet) is False


# ── G4 the library stays in two files ───────────────────────────────────────────────────────────────────────────
G4_ALLOWED = frozenset({DEPTH_IBKR_PY, PROBE_PY})


def g4_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    return [(rel, n) for rel, src in sorted(files.items()) if rel not in G4_ALLOWED for n in LIB_NAMES if n in src]


def test_g4_the_ib_library_is_named_only_in_depth_ibkr_and_the_probe():
    """G4: the order-capable library is named in no backend .py outside depth_ibkr.py and the probe, and not in
    requirements.txt."""
    _require([BACKEND / DEPTH_IBKR_PY, BACKEND / PROBE_PY, BACKEND / "requirements.txt"])
    files = _backend_sources()
    assert DEPTH_IBKR_PY in files and PROBE_PY in files and len(files) > 50
    assert g4_offenders(files) == []
    req = _read(BACKEND / "requirements.txt")
    assert [n for n in LIB_NAMES if n in req] == []


def test_negative_g4_bites():
    planted = {"growth/x.py": "import " + LIB_NAMES[1] + "\n", DEPTH_PY: "# " + LIB_NAMES[0] + "\n",
               DEPTH_IBKR_PY: "importlib.import_module('" + LIB_NAMES[0] + "')\n"}
    assert g4_offenders(planted) == [("growth/x.py", LIB_NAMES[1]), (DEPTH_PY, LIB_NAMES[0])]


# ── G5 no depth import outside the depth files ──────────────────────────────────────────────────────────────────
def _package_of(rel: str) -> List[str]:
    return list(Path(rel).parent.parts)


def _depth_target(name: str) -> Optional[str]:
    for m in DEPTH_MODS:
        if name == m or name.startswith(m + "."):
            return m
    return None


STAR_IMPORT = "orderflow.*"


def depth_imports(rel: str, src: str) -> Set[str]:
    """Every depth module `rel` imports, in any form: `import x`, `from x import y`, `from . import depth`,
    `from ..orderflow import depth_api`, `importlib.import_module("...")`, `__import__("...")`."""
    tree = _parse(src)
    hits: Set[str] = set()
    if tree is None:                                   # not parseable on this Python: fall back to text
        for m in DEPTH_MODS:
            short = m.split(".")[1]
            if re.search(r"(?m)^\s*(from|import)\s+[\w.]*\b" + short + r"\b", src) or re.search(
                    r"orderflow\s+import\s+[^\n]*\b" + short + r"\b", src) or ("'" + m + "'") in src or (
                    '"' + m + '"') in src:
                hits.add(m)
        return hits
    pkg = _package_of(rel)
    pkg_names: Set[str] = set()                        # local names bound to the orderflow PACKAGE (`import orderflow`)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "orderflow" or a.name.startswith("orderflow."):
                    pkg_names.add(a.asname if a.asname and a.name == "orderflow" else "orderflow")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                t = _depth_target(a.name)
                if t:
                    hits.add(t)
        elif isinstance(node, ast.Attribute) and pkg_names:
            # 2026-11-29 (critic2): `import orderflow` then `orderflow.depth.Book` reaches the module with no import line
            chain: List[str] = []
            cur: ast.AST = node
            while isinstance(cur, ast.Attribute):
                chain.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name) and cur.id in pkg_names:
                t = _depth_target(".".join(["orderflow"] + chain[::-1]))
                if t:
                    hits.add(t)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = node.level - 1
                base_parts = pkg[:len(pkg) - up] if up <= len(pkg) else []
                base = ".".join(base_parts)
                full = ".".join(x for x in (base, node.module or "") if x)
            else:
                full = node.module or ""
            t = _depth_target(full)
            if t:
                hits.add(t)
            if full == "orderflow" and any(a.name == "*" for a in node.names):
                hits.add(STAR_IMPORT)                  # 2026-11-29 (critic2): `from orderflow import *` — no named module
            for a in node.names:
                t = _depth_target(f"{full}.{a.name}" if full else a.name)
                if t:
                    hits.add(t)
        elif isinstance(node, ast.Call):
            f = node.func
            fname = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if fname in ("import_module", "__import__") and node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                name = node.args[0].value
                if name.startswith("."):
                    name = ".".join(pkg + [name.lstrip(".")])
                t = _depth_target(name)
                if t:
                    hits.add(t)
    return hits


def g5_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    bad: List[Tuple[str, str]] = []
    for rel, src in sorted(files.items()):
        if rel in DEPTH_MODULE_FILES or rel == PROBE_PY:
            continue
        allowed = {"orderflow.depth_api"} if rel == ORDERFLOW_API_PY else set()
        for m in sorted(depth_imports(rel, src) - allowed):
            bad.append((rel, m))
    return bad


def test_g5_no_backend_module_imports_depth_outside_the_depth_files():
    """G5: an import of the depth modules is allowed only in the depth files, orderflow/api.py (depth_api only) and
    the probe. The failure names the offender."""
    _require([BACKEND / rel for rel in DEPTH_BACKEND_FILES] + [BACKEND / ORDERFLOW_API_PY])
    files = _backend_sources()
    bad = g5_offenders(files)
    assert bad == [], f"depth imported outside the depth files: {bad}"
    assert depth_imports(ORDERFLOW_API_PY, files[ORDERFLOW_API_PY]) == {"orderflow.depth_api"}


G5_TARGETS = ("trading/", "push/", "events/", "supply_demand/", "chart_maps/", "growth/", "*alert*", "live_feed.py",
              "live_hub.py", "main.py")


def _g5_slice(files: Dict[str, str], target: str) -> Dict[str, str]:
    if target == "*alert*":
        return {r: s for r, s in files.items() if "alert" in Path(r).name}
    if target.endswith("/"):
        return {r: s for r, s in files.items() if r.startswith(target)}
    return {r: s for r, s in files.items() if r == target}


@pytest.mark.parametrize("target", G5_TARGETS)
def test_g5_alerts_trading_push_and_the_live_paths_never_import_depth(target):
    """G5, explicit per area (the ask: "no depth import in alerts/trading/push modules"). The slice exists."""
    part = _g5_slice(_backend_sources(), target)
    assert part, f"no vacuous pass: {target} has files"
    bad = g5_offenders(part)
    assert bad == [], f"{target}: depth imported by {bad}"


@pytest.mark.parametrize("target", G5_TARGETS)
@pytest.mark.parametrize("line", [
    "from orderflow import depth\n",
    "import orderflow.depth_service as S\n",
    "from orderflow.depth_api import router\n",
    "from orderflow.depth import STATE_OK\n",
    "import importlib\nimportlib.import_module('orderflow.depth_ibkr')\n",
    "def f():\n    from orderflow import depth_api\n",
])
def test_negative_g5_bites_in_every_area(target, line):
    rel = {"*alert*": "sepa/new_alerts.py"}.get(target, target + "x.py" if target.endswith("/") else target)
    bad = g5_offenders(_g5_slice({rel: line}, target))
    assert bad and bad[0][0] == rel


@pytest.mark.parametrize("target", G5_TARGETS)
@pytest.mark.parametrize("line,mod", [
    ("import orderflow\nb = orderflow.depth.Book\n", "orderflow.depth"),
    ("import orderflow.api\nr = orderflow.depth_api.router\n", "orderflow.depth_api"),
    ("import orderflow as of\ns = of.depth_service.State\n", "orderflow.depth_service"),
    ("from orderflow import *\n", STAR_IMPORT),
])
def test_negative_g5_attribute_chain_and_star_import_bite_in_every_area(target, line, mod):
    """2026-11-29 (critic2 guard_bite.py): an attribute chain after `import orderflow`, and `from orderflow import *`,
    reach depth with no `orderflow.depth` import line — planted in memory in every guarded area, both are flagged."""
    rel = {"*alert*": "sepa/new_alerts.py"}.get(target, target + "x.py" if target.endswith("/") else target)
    assert g5_offenders(_g5_slice({rel: line}, target)) == [(rel, mod)]


def test_g5_attribute_chain_negatives_stay_quiet():
    """NEGATIVE of the new branch: `orderflow.api` after `import orderflow`, an unrelated `x.depth`, and a name
    `orderflow` that was never imported are NOT depth."""
    assert g5_offenders({"trading/x.py": "import orderflow\nr = orderflow.api.router\n"}) == []
    assert g5_offenders({"trading/x.py": "import books\nd = books.depth\n"}) == []
    assert g5_offenders({"trading/x.py": "orderflow = load()\nd = orderflow.depth\n"}) == []
    assert g5_offenders({"trading/x.py": "from orderflow.api import *\n"}) == []


@pytest.mark.parametrize("rel,line,mod", [
    ("trading/x.py", "from ..orderflow import depth\n", "orderflow.depth"),
    ("orderflow/other.py", "from . import depth_service\n", "orderflow.depth_service"),
    ("orderflow/other.py", "from .depth import Book\n", "orderflow.depth"),
    (ORDERFLOW_API_PY, "from .depth_api import router\nfrom . import depth\n", "orderflow.depth"),
    ("main.py", "x = __import__('orderflow.depth_api')\n", "orderflow.depth_api"),
])
def test_negative_g5_relative_and_dynamic_forms(rel, line, mod):
    assert g5_offenders({rel: line}) == [(rel, mod)]


# 2026-12-07 (🧱 tab, spec 4 WP-D): an alert / push / gate / size file importing the rank module bites, in any form.
G5_RANK_READERS = ("sepa/new_alerts.py", "supply_demand/alert_gates.py", "push/x.py", "trading/gajjala_entry.py",
                   "trading/gate_check.py", "trading/position_size.py", "chart_maps/gajjala/sizing.py", "live_hub.py",
                   "main.py", "events/x.py")


@pytest.mark.parametrize("rel", G5_RANK_READERS)
@pytest.mark.parametrize("line", [
    "from orderflow import depth_rank\n",
    "from orderflow.depth_rank import order_key\n",
    "import orderflow.depth_rank as R\n",
    "def f():\n    from orderflow import depth as D, depth_rank as R\n",
    "import importlib\nimportlib.import_module('orderflow.depth_rank')\n",
    "import orderflow\nk = orderflow.depth_rank.order_key\n",
])
def test_negative_g5_an_alert_push_gate_or_size_file_importing_depth_rank_bites(rel, line):
    """N: the rank feeds the 🧱 tab only — no alert, gate, push or size may read it (his call Q1, 2026-12-07)."""
    assert (rel, "orderflow.depth_rank") in g5_offenders({rel: line})


def test_negative_g5_orderflow_api_may_not_import_depth_rank():
    """N: orderflow/api.py keeps its one allowance (depth_api); the rank module is not part of it."""
    assert g5_offenders({ORDERFLOW_API_PY: "from .depth_rank import RANK_BY\n"}) == [
        (ORDERFLOW_API_PY, "orderflow.depth_rank")]


def test_g5_the_depth_files_may_import_depth_rank():
    assert g5_offenders({DEPTH_SERVICE_PY: "from orderflow import depth_rank as R\n",
                         DEPTH_RANK_PY: "from orderflow import depth as D\n"}) == []


def test_g5_allows_the_two_lines_in_orderflow_api_and_the_depth_files_themselves():
    assert g5_offenders({ORDERFLOW_API_PY: "from .depth_api import router as depth_router\n"}) == []
    assert g5_offenders({DEPTH_SERVICE_PY: "from orderflow import depth as D\n",
                         PROBE_PY: "from orderflow import depth_ibkr as K\n"}) == []


# ── G6 no side door ─────────────────────────────────────────────────────────────────────────────────────────────
def g6_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    return [(rel, s) for rel, src in sorted(files.items()) if rel not in DEPTH_BACKEND_FILES
            for s in SIDE_DOOR if s in src]


def test_g6_no_side_door_to_the_depth_service():
    """G6: the route prefix, the service-url env name and the service address appear in no backend .py outside the
    depth files."""
    files = _backend_sources()
    for rel in DEPTH_BACKEND_FILES:
        assert rel in files
    assert any(SIDE_DOOR[2] in files[rel] for rel in DEPTH_MODULE_FILES), "no vacuous pass: the address is real"
    assert g6_offenders(files) == []


@pytest.mark.parametrize("s", SIDE_DOOR)
def test_negative_g6_bites(s):
    assert g6_offenders({"growth/alerts.py": f"URL = 'http://{s}'\n"}) == [("growth/alerts.py", s)]


# ── G7 the depth files' imports ─────────────────────────────────────────────────────────────────────────────────
_STDLIB_DIR = os.path.realpath(sysconfig.get_paths()["stdlib"])


def _is_stdlib(name: str) -> bool:
    top = name.split(".")[0]
    if top == "__future__" or top in sys.builtin_module_names:
        return True
    spec = importlib.util.find_spec(top)
    if spec is None or not spec.origin:
        return False
    if spec.origin in ("built-in", "frozen"):
        return True
    origin = os.path.realpath(spec.origin)
    return origin.startswith(_STDLIB_DIR + os.sep) and "site-packages" not in origin


def _imports_of(src: str) -> List[Tuple[str, Tuple[str, ...], int, Optional[str], bool]]:
    """(module, imported names, relative level, enclosing top-level function, at module level)."""
    tree = ast.parse(src)
    out = []

    def visit(node: ast.AST, fn: Optional[str]) -> None:
        for child in ast.iter_child_nodes(node):
            cfn = fn
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn is None:
                cfn = child.name
            if isinstance(child, ast.Import):
                for a in child.names:
                    out.append((a.name, (), 0, fn, fn is None))
            elif isinstance(child, ast.ImportFrom):
                out.append((child.module or "", tuple(a.name for a in child.names), child.level, fn, fn is None))
            visit(child, cfn)

    visit(tree, None)
    return out


def g7_violations(rel: str, src: str) -> List[str]:
    bad: List[str] = []
    for mod, names, level, fn, top in _imports_of(src):
        head = mod.split(".")[0] if mod else ""
        if head in G7_BANNED_TOPS or any(n in G7_BANNED_TOPS for n in names if not level and not mod):
            bad.append(f"banned import {mod or names}")
            continue
        if rel == DEPTH_PY:
            if level == 0 and head in CORE_STDLIB:
                continue
            if level == 1 and mod == "depth_ibkr" and fn == "make_provider":
                continue
            bad.append(f"{mod or names} (level {level}, in {fn})")
        elif rel == DEPTH_IBKR_PY:
            if level == 0 and _is_stdlib(mod):
                continue
            if (level == 1 and not mod and names == ("depth",)) or (level == 0 and mod == "orderflow" and
                                                                    names == ("depth",)):
                continue
            bad.append(f"{mod or names} (level {level})")
        elif rel == DEPTH_SERVICE_PY:
            if level == 0 and (_is_stdlib(mod) or head in ("fastapi", "uvicorn")):
                continue
            if (level == 0 and mod == "orderflow" and names == ("depth",)) or (level == 1 and not mod and
                                                                               names == ("depth",)):
                continue
            # 2026-12-07: the service may also import the rank module (spec 4 WP-D), and nothing else of ours.
            if ((level == 0 and mod == "orderflow") or (level == 1 and not mod)) and names and \
                    set(names) <= SERVICE_SIBLINGS:
                continue
            if (level == 0 and mod == "orderflow.depth_rank") or (level == 1 and mod == "depth_rank"):
                continue
            bad.append(f"{mod or names} (level {level})")
        elif rel == DEPTH_RANK_PY:
            # 2026-12-07: pure — stdlib + `.depth` only (spec 3.1).
            if level == 0 and _is_stdlib(mod):
                continue
            if ((level == 0 and mod == "orderflow") or (level == 1 and not mod)) and names == ("depth",):
                continue
            if (level == 0 and mod == "orderflow.depth") or (level == 1 and mod == "depth"):
                continue
            bad.append(f"{mod or names} (level {level})")
        elif rel == DEPTH_API_PY:
            if level == 0 and (_is_stdlib(mod) or head in ("fastapi", "httpx")):
                continue
            if level == 0 and mod == "ollama_chat.api" and names == ("require_primary_admin",):
                continue
            if level == 0 and mod == "events.sse_headers" and names == ("SSE_HEADERS",):
                continue
            if level == 1 and not mod and names == ("depth",):
                continue
            bad.append(f"{mod or names} (level {level})")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            fname = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if fname in ("import_module", "__import__"):
                arg = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
                if not (rel == DEPTH_IBKR_PY and arg == LIB_NAMES[0]):
                    bad.append(f"dynamic import {arg!r}")
    if "ALPACA" in src:
        bad.append("ALPACA")
    return bad


def test_g7_the_depth_files_import_nothing_beyond_their_lists():
    """G7: depth.py stdlib only (+ the lazy depth_ibkr inside make_provider); depth_ibkr stdlib + depth; the service
    stdlib + fastapi + uvicorn + depth + depth_rank; the api stdlib + fastapi + httpx + the owner gate + SSE_HEADERS +
    depth; depth_rank (2026-12-07) stdlib + depth.
    None imports trading / push / pymongo / requests / sepa / live_feed / live_hub; none says ALPACA."""
    files = _depth_backend_sources()
    for rel in DEPTH_MODULE_FILES:
        assert _imports_of(files[rel]), f"no vacuous pass: {rel} has imports"
        assert g7_violations(rel, files[rel]) == [], rel


@pytest.mark.parametrize("rel,snippet", [
    (DEPTH_PY, "import httpx\n"),
    (DEPTH_PY, "from .depth_ibkr import IbkrDepthProvider\n"),
    (DEPTH_PY, "def other():\n    from .depth_ibkr import IbkrDepthProvider\n"),
    (DEPTH_PY, "import logging\n"),
    (DEPTH_IBKR_PY, "import fastapi\n"),
    (DEPTH_IBKR_PY, "from . import depth_service\n"),
    (DEPTH_IBKR_PY, "import importlib\nimportlib.import_module('trading.alpaca')\n"),
    (DEPTH_SERVICE_PY, "import requests\n"),
    (DEPTH_SERVICE_PY, "import httpx\n"),
    (DEPTH_SERVICE_PY, "from orderflow import depth_ibkr\n"),
    (DEPTH_SERVICE_PY, "import pymongo\n"),
    (DEPTH_API_PY, "from orderflow import depth_service\n"),
    (DEPTH_API_PY, "from . import depth_ibkr\n"),
    (DEPTH_API_PY, "from ollama_chat.api import is_primary_admin\n"),
    (DEPTH_API_PY, "from trading import broker\n"),
    (DEPTH_API_PY, "import live_hub\n"),
    (DEPTH_API_PY, "from sepa.qoq import x\n"),
    (DEPTH_API_PY, "KEY = 'ALPACA_PAPER'\n"),
    # 2026-12-07 — the rank module and who may import it
    (DEPTH_API_PY, "from . import depth_rank\n"),
    (DEPTH_API_PY, "from orderflow.depth_rank import RANK_BY\n"),
    (DEPTH_PY, "from . import depth_rank\n"),
    (DEPTH_IBKR_PY, "from orderflow import depth_rank\n"),
    (DEPTH_SERVICE_PY, "from orderflow import depth_rank, depth_ibkr\n"),
    (DEPTH_SERVICE_PY, "from . import depth_api\n"),
    (DEPTH_RANK_PY, "import httpx\n"),
    (DEPTH_RANK_PY, "from fastapi import FastAPI\n"),
    (DEPTH_RANK_PY, "from . import depth_service\n"),
    (DEPTH_RANK_PY, "from orderflow import depth_ibkr\n"),
    (DEPTH_RANK_PY, "from orderflow import depth, depth_api\n"),
    (DEPTH_RANK_PY, "import live_hub\n"),
    (DEPTH_RANK_PY, "from chart_maps.gajjala import divergence\n"),
    (DEPTH_RANK_PY, "from trading import gajjala_entry\n"),
    (DEPTH_RANK_PY, "import pymongo\n"),
    (DEPTH_RANK_PY, "import importlib\nimportlib.import_module('orderflow.depth')\n"),
    (DEPTH_RANK_PY, "KEY = 'ALPACA_PAPER'\n"),
])
def test_negative_g7_bites(rel, snippet):
    assert g7_violations(rel, snippet)


def test_g7_allows_the_listed_shapes():
    assert g7_violations(DEPTH_PY, "import asyncio\nfrom typing import Any\ndef make_provider():\n"
                                   "    from .depth_ibkr import IbkrDepthProvider\n") == []
    assert g7_violations(DEPTH_API_PY, "import httpx\nfrom fastapi import APIRouter\nfrom . import depth as D\n"
                                       "from events.sse_headers import SSE_HEADERS\n") == []
    # 2026-12-07
    assert g7_violations(DEPTH_SERVICE_PY, "import uvicorn\nfrom orderflow import depth as D\n"
                                           "from orderflow import depth_rank as R\n") == []
    assert g7_violations(DEPTH_SERVICE_PY, "from . import depth, depth_rank\n") == []
    assert g7_violations(DEPTH_RANK_PY, "from __future__ import annotations\nimport hashlib\nimport math\n"
                                        "from datetime import datetime\nfrom typing import List, Optional\n"
                                        "from zoneinfo import ZoneInfo\nfrom orderflow import depth as D\n") == []
    assert g7_violations(DEPTH_RANK_PY, "from . import depth as D\nfrom .depth import HeatCol\n") == []


# ── G8 frontend import fence ────────────────────────────────────────────────────────────────────────────────────
_FE_SPEC_RE = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+|\brequire\s*\(\s*)['"]([^'"]+)['"]""")


def _fe_is_test(rel: str) -> bool:
    name = Path(rel).name
    return ".test." in name or ".spec." in name or "/__tests__/" in f"/{rel}" or rel.startswith("test/")


def fe_depth_imports(src: str) -> Set[str]:
    out: Set[str] = set()
    for spec in _FE_SPEC_RE.findall(src):
        stem = spec.rsplit("/", 1)[-1]
        stem = re.sub(r"\.(tsx?|jsx?|mjs)$", "", stem)
        if stem in FE_DEPTH_NAMES:
            out.add(stem)
    return out


def g8_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    bad: List[Tuple[str, str]] = []
    for rel, src in sorted(files.items()):
        got = fe_depth_imports(src)
        if not got:
            continue
        low = rel.lower()
        if any(w in low for w in ("alert", "sort", "push", "notif")):
            bad.append((rel, "alert/sort/push/notif file imports " + ",".join(sorted(got))))
            continue
        if rel in FE_NEVER_IMPORTERS:
            bad.append((rel, "must import no depth file: " + ",".join(sorted(got))))
            continue
        rank = got & FE_RANK_NAMES                     # 2026-12-07: the rank is read by the 🧱 tab only
        if rank and not _fe_is_test(rel) and rel not in FE_RANK_IMPORTERS:
            bad.append((rel, "rank read outside the order-flow tab: " + ",".join(sorted(rank))))
            continue
        if _fe_is_test(rel) or rel in FE_ALLOWED_IMPORTERS:
            continue
        bad.append((rel, "not an allowed importer: " + ",".join(sorted(got))))
    for rel in FE_NO_EMAIL_FILES:
        if "@gmail.com" in files.get(rel, ""):
            bad.append((rel, "@gmail.com literal"))
    return bad


def test_g8_frontend_depth_files_are_imported_only_by_the_fence():
    """G8: the ten FE depth modules are imported only by each other, PatternChart, GgCardView, GajjalaWatchBoard,
    CommonWatchBook (2026-12-29, the 👀 Watch List's one 📖 file),
    ExpandView (2026-12-29: the shared ⤢ view, owner only, mounted by ExpandViewHost, which imports none), OrderFlowTab and tests; the two rank modules (2026-12-07) only by each other, OrderFlowTab and tests;
    GajjalaWatchTile and GajjalaBoard import none; no alert / sort / push / notif file imports them; no FE depth file
    and not OrderFlowTab carries an @gmail.com literal."""
    _require([FE_SRC / rel for rel in FE_DEPTH_FILES + tuple(sorted(FE_ALLOWED_IMPORTERS)) + FE_NEVER_IMPORTERS])
    files = _fe_sources()
    importers = {rel for rel, src in files.items() if fe_depth_imports(src) and not _fe_is_test(rel)}
    assert "components/PatternChart.tsx" in importers, "no vacuous pass: the scan sees the real wiring"
    rank_readers = {rel for rel, src in files.items() if fe_depth_imports(src) & FE_RANK_NAMES and not _fe_is_test(rel)}
    assert FE_RANK_TAB in rank_readers, "no vacuous pass: the tab reads the rank"
    assert g8_offenders(files) == []


@pytest.mark.parametrize("rel,src", [
    ("components/AlertsPanel.tsx", "import { parseDepthBook } from '../lib/depthBook';\n"),
    ("lib/sortRows.ts", "import { depthCols } from './depthHeat';\n"),
    ("hooks/usePushToken.ts", "import { useDepthBook } from './useDepthBook';\n"),
    ("components/NotifBell.tsx", "const m = await import('./DepthLadder');\n"),
    ("components/GajjalaWatchTile.tsx", "import type { DepthBookSlot } from './DepthBookSlot';\n"),
    ("components/GajjalaBoard.tsx", "import { depthLastPrice } from '../lib/depthBook';\n"),
    ("components/AlertsPanel.tsx", "import { bookLean } from '../lib/depthLean';\n"),
    ("components/GajjalaBoard.tsx", "import { DepthLean } from './DepthLean';\n"),
    ("components/SomethingElse.tsx", "export { DepthHeatLayer } from './DepthHeatLayer';\n"),
    ("components/SomethingElse.tsx", "import '../lib/depthBook.ts';\n"),
    ("components/CommonWatchRich.tsx", "import { useDepthBook } from '../hooks/useDepthBook';\n"),
    ("components/ExpandViewHost.tsx", "import { useDepthBookSlot } from './DepthBookSlot';\n"),       # 2026-12-29
    ("components/ExpandButton.tsx", "import { useDepthBook } from '../hooks/useDepthBook';\n"),
])
def test_negative_g8_bites(rel, src):
    assert g8_offenders({rel: src})


def test_negative_g8_gmail_literal_in_a_depth_file_fails():
    assert g8_offenders({"lib/depthBook.ts": "const OWNER = 'someone' + '@gmail.com';\n"})


@pytest.mark.parametrize("rel,src", [
    ("lib/depthAlertRank.ts", "import { parseDepthRank } from './depthRank';\n"),
    ("hooks/usePushRank.ts", "import { useDepthRank } from './useDepthRank';\n"),
    ("lib/sortByBook.ts", "import { fmtUsd } from './depthRank';\n"),
    ("components/NotifBell.tsx", "const m = await import('../hooks/useDepthRank');\n"),
    ("lib/gajjalaGates.ts", "import { parseDepthRank } from './depthRank';\n"),
    ("lib/positionSize.ts", "import { DEPTH_RANK_PATH } from './depthRank';\n"),
    ("components/GajjalaWatchBoard.tsx", "import { useDepthRank } from '../hooks/useDepthRank';\n"),
    ("components/PatternChart.tsx", "import { parseDepthRank } from '../lib/depthRank';\n"),
    ("components/GgCardView.tsx", "export { useDepthRank } from '../hooks/useDepthRank';\n"),
    ("components/DepthBookSlot.tsx", "import '../lib/depthRank.ts';\n"),
    ("components/GajjalaBoard.tsx", "import { parseDepthRank } from '../lib/depthRank';\n"),
    ("components/GajjalaWatchTile.tsx", "import { useDepthRank } from '../hooks/useDepthRank';\n"),
    ("pages/ChartMaps.tsx", "import { useDepthRank } from '../hooks/useDepthRank';\n"),
])
def test_negative_g8_the_rank_is_read_by_the_order_flow_tab_only(rel, src):
    """N (2026-12-07): no alert / push / sort / notif / gate / size file, no 🚩 board or Watch file and not the page
    may import the rank modules — only OrderFlowTab does (his call Q1: ONE rank, this tab only)."""
    assert g8_offenders({rel: src})


def test_g8_the_shared_view_is_the_one_new_importer():
    """2026-12-29 (shared ⤢, spec shared-expand §6.3): of the Expand* files only ExpandView.tsx reads the book, and it
    never reads the 🧱 rank."""
    files = {rel: src for rel, src in _fe_sources().items() if "expand" in rel.lower() and not _fe_is_test(rel)}
    assert len(files) >= 6, "no vacuous pass: the shared view's files are there"
    assert [rel for rel, src in sorted(files.items()) if fe_depth_imports(src)] == ["components/ExpandView.tsx"]
    assert not fe_depth_imports(files["components/ExpandView.tsx"]) & FE_RANK_NAMES


def test_the_depth_routes_stay_six_the_slot_release_is_not_built():
    """2026-12-29: the shared ⤢'s slot release is ON HOLD. Six routes, no release path on either side, the switch off."""
    api = (BACKEND / DEPTH_API_PY).read_text(encoding="utf-8")
    assert len(re.findall(r"^@router\.(?:get|post|put|delete|patch)\(", api, re.M)) == 6
    for rel in (DEPTH_API_PY, DEPTH_SERVICE_PY):
        assert "/release" not in (BACKEND / rel).read_text(encoding="utf-8"), rel
    assert "export const DEPTH_RELEASE_ON: boolean = false;" in (FE_SRC / "lib/depthBook.ts").read_text(encoding="utf-8")


@pytest.mark.parametrize("rel", ["lib/depthRank.ts", "hooks/useDepthRank.ts", "components/OrderFlowTab.tsx"])
def test_negative_g8_gmail_literal_in_a_rank_file_fails(rel):
    assert g8_offenders({rel: "const OWNER = 'someone' + '@gmail.com';\n"})


def test_g8_allows_the_rank_inside_its_fence():
    ok = {"components/OrderFlowTab.tsx": "import { useDepthRank } from '../hooks/useDepthRank';\n"
                                         "import { fmtUsd, fmtAge } from '../lib/depthRank';\n"
                                         "import '../styles/orderFlow.css';\n",
          "hooks/useDepthRank.ts": "import { parseDepthRank, DEPTH_RANK_PATH } from '../lib/depthRank';\n",
          "components/OrderFlowTab.test.tsx": "import { parseDepthRank } from '../lib/depthRank';\n",
          "pages/ChartMaps.tsx": "import OrderFlowTab from '../components/OrderFlowTab';\n"}
    assert g8_offenders(ok) == []


def test_g8_allows_tests_and_the_three_wired_files():
    ok = {"components/ExpandView.tsx": "import { depthLastPrice } from '../lib/depthBook';\n"
                                       "import { useDepthBookSlot } from './DepthBookSlot';\n",
          "components/GgCardView.tsx": "import { useDepthBookSlot } from './DepthBookSlot';\n",
          "components/Foo.test.tsx": "import { DepthLadder } from './DepthLadder';\n",
          "components/DepthBookSlot.tsx": "import '../styles/depthBook.css';\nimport { x } from '../lib/depthBook';\n"}
    assert g8_offenders(ok) == []


# ── G9 no typed read-only flag ──────────────────────────────────────────────────────────────────────────────────
_RO_KEY = re.compile(r"(?<![A-Za-z0-9_])read_only(?![A-Za-z0-9_])")


def g9_text_offenders(files: Dict[str, str]) -> List[str]:
    return sorted(rel for rel, src in files.items() if _RO_KEY.search(src) or "read_only: true" in src
                  or '"read_only": True' in src)


def g9_assign_ok(files: Dict[str, str]) -> bool:
    found = []
    for rel, src in files.items():
        if not rel.endswith(".py"):
            continue
        for node in ast.walk(ast.parse(src)):
            targets: List[ast.AST] = []
            if isinstance(node, ast.Assign):
                targets = list(node.targets)
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
                targets = [node.target]
            for t in targets:
                elts = t.elts if isinstance(t, (ast.Tuple, ast.List)) else [t]
                for e in elts:
                    name = e.id if isinstance(e, ast.Name) else (e.attr if isinstance(e, ast.Attribute) else None)
                    if name == "CLIENT_SENDS_ORDERS":
                        found.append((rel, node))
    if len(found) != 1:
        return False
    rel, node = found[0]
    return (rel == DEPTH_PY and isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant)
            and node.value.value is False)


def test_g9_no_read_only_key_and_client_sends_orders_is_a_literal_false():
    """G9 (C8): no depth file, backend or frontend, carries a `read_only` key; `CLIENT_SENDS_ORDERS` is assigned
    exactly once, to the literal False (and the module value agrees)."""
    files = _depth_backend_sources()
    _require([FE_SRC / rel for rel in FE_DEPTH_FILES])
    fe = {rel: _read(FE_SRC / rel) for rel in FE_DEPTH_FILES}
    assert g9_text_offenders({**files, **fe}) == []
    assert g9_assign_ok(files)
    assert D.CLIENT_SENDS_ORDERS is False


@pytest.mark.parametrize("rel,src", [
    (DEPTH_PY, "STATUS = {'read_only': True}\n"),
    (DEPTH_SERVICE_PY, 'out = {"read_only": True}\n'),
    ("lib/depthBook.ts", "export type S = { read_only: true };\n"),
    ("components/DepthLadder.tsx", "const x = s.read_only;\n"),
])
def test_negative_g9_text_bites(rel, src):
    assert g9_text_offenders({rel: src}) == [rel]


def test_g9_text_rule_is_the_key_not_a_longer_name():
    assert g9_text_offenders({DEPTH_PY: "GATEWAY_READ_ONLY = 'x'\nout = {'gateway_read_only': 1}\n"}) == []


@pytest.mark.parametrize("files", [
    {DEPTH_PY: "CLIENT_SENDS_ORDERS = True\n"},
    {DEPTH_PY: "CLIENT_SENDS_ORDERS = 0\n"},
    {DEPTH_PY: "CLIENT_SENDS_ORDERS = False\n", DEPTH_SERVICE_PY: "D.CLIENT_SENDS_ORDERS = True\n"},
    {DEPTH_PY: "CLIENT_SENDS_ORDERS = False\nCLIENT_SENDS_ORDERS = False\n"},
    {DEPTH_PY: "CLIENT_SENDS_ORDERS = bool(0)\n"},
    {DEPTH_API_PY: "CLIENT_SENDS_ORDERS = False\n"},
    {DEPTH_PY: "x = 1\n"},
])
def test_negative_g9_assignment_bites(files):
    assert g9_assign_ok(files) is False


# ── G10 the row check never re-subscribes; apply never trims ────────────────────────────────────────────────────
_RESUB_NAMES = frozenset({"subscribe", "unsubscribe"})


def _class_methods(tree: ast.Module, cls: str) -> Dict[str, ast.AST]:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == cls:
            return {n.name: n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    return {}


def _reachable(tree: ast.Module, cls: str, start: str) -> Set[str]:
    """Methods of `cls` (self.X, called OR handed on, e.g. to _spawn) and module functions (by name) reachable from
    `start`."""
    methods = _class_methods(tree, cls)
    funcs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    seen: Set[str] = set()
    todo = [start]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        node = methods.get(name) or funcs.get(name.split(":", 1)[-1])
        if node is None:
            continue
        for n in ast.walk(node):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self" \
                    and n.attr in methods:
                todo.append(n.attr)
            elif isinstance(n, ast.Name) and n.id in funcs:
                todo.append("fn:" + n.id)
    return seen


def g10_service_ok(src: str) -> bool:
    tree = ast.parse(src)
    methods = _class_methods(tree, "DepthManager")
    if "tick_second" not in methods:
        return False
    funcs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for name in _reachable(tree, "DepthManager", "tick_second"):
        node = methods.get(name) or funcs.get(name.split(":", 1)[-1])
        if node is None:
            continue
        if any(isinstance(n, ast.Attribute) and n.attr in _RESUB_NAMES for n in ast.walk(node)):
            return False
    return True


def g10_core_ok(src: str) -> bool:
    tree = ast.parse(src)
    methods = _class_methods(tree, "Book")
    if "apply" not in methods or "trim" not in methods:
        return False
    for name in _reachable(tree, "Book", "apply"):
        node = methods.get(name)
        if node is None:
            continue
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                f = n.func
                if (isinstance(f, ast.Attribute) and f.attr == "trim") or (isinstance(f, ast.Name) and f.id == "trim"):
                    return False
    return True


def test_g10_tick_second_reaches_no_subscribe_and_apply_never_trims():
    """G10 (C5): no code path reachable from `tick_second` (the row check) names provider.subscribe / unsubscribe,
    directly or through a scheduled helper; `Book.apply` calls no `trim` (the trim runs at the second boundary)."""
    _require([BACKEND / DEPTH_SERVICE_PY, BACKEND / DEPTH_PY])
    src = _read(BACKEND / DEPTH_SERVICE_PY)
    reach = _reachable(ast.parse(src), "DepthManager", "tick_second")
    assert "_refresh" in reach, "no vacuous pass: the walker follows self calls"
    assert g10_service_ok(src)
    assert g10_core_ok(_read(BACKEND / DEPTH_PY))


@pytest.mark.parametrize("body", [
    "        self.provider.unsubscribe(now)\n",
    "        self._check(now)\n",
    "        self._spawn(self._resync, 'X')\n",
    "        helper(self)\n",
])
def test_negative_g10_service_bites(body):
    src = ("def helper(m):\n    return m.provider.subscribe('X', 5)\n"
           "class DepthManager:\n"
           "    def tick_second(self, now=None):\n" + body +
           "    def _check(self, now):\n        self._spawn(self._resync, 'X')\n"
           "    def _spawn(self, fn, *a):\n        pass\n"
           "    async def _resync(self, s):\n        await self.provider.unsubscribe(s)\n")
    assert g10_service_ok(src) is False


def test_negative_g10_core_bites():
    direct = ("class Book:\n    def apply(self, op, now):\n        self.trim()\n        return True\n"
              "    def trim(self):\n        return 0\n")
    nested = ("class Book:\n    def apply(self, op, now):\n        return self._ins(op)\n"
              "    def _ins(self, op):\n        self.trim()\n        return True\n"
              "    def trim(self):\n        return 0\n")
    assert g10_core_ok(direct) is False
    assert g10_core_ok(nested) is False
    clean = ("class Book:\n    def apply(self, op, now):\n        return True\n"
             "    def trim(self):\n        return 0\n")
    assert g10_core_ok(clean) is True


# ── G11 the FE stall window vs the server heartbeat ─────────────────────────────────────────────────────────────
def g11_check(ts_src: str, ping_s: float, hb_event: str) -> List[str]:
    bad: List[str] = []
    m = re.search(r"export\s+const\s+DEPTH_STALL_MS\s*(?::\s*\w+\s*)?=\s*([0-9_]+)\s*;", ts_src)
    h = re.search(r"export\s+const\s+DEPTH_HB_EVENT\s*(?::\s*\w+\s*)?=\s*['\"]([^'\"]+)['\"]", ts_src)
    if not m:
        bad.append("DEPTH_STALL_MS not found")
    elif int(m.group(1).replace("_", "")) < 2 * ping_s * 1000:
        bad.append(f"DEPTH_STALL_MS {m.group(1)} < 2 x {ping_s}s")
    if not h:
        bad.append("DEPTH_HB_EVENT not found")
    elif h.group(1) != hb_event:
        bad.append(f"DEPTH_HB_EVENT {h.group(1)!r} != {hb_event!r}")
    return bad


def test_g11_stall_window_is_longer_than_two_heartbeats_and_the_event_names_agree():
    """G11 (C3): DEPTH_STALL_MS >= 2 * STREAM_PING_S * 1000, and the FE's DEPTH_HB_EVENT equals STREAM_HB_EVENT."""
    _require([FE_SRC / "lib/depthBook.ts"])
    assert g11_check(_read(FE_SRC / "lib/depthBook.ts"), D.STREAM_PING_S, D.STREAM_HB_EVENT) == []


@pytest.mark.parametrize("ts", [
    "export const DEPTH_STALL_MS = 29999;\nexport const DEPTH_HB_EVENT = 'hb';\n",
    "export const DEPTH_STALL_MS = 40000;\nexport const DEPTH_HB_EVENT = 'ping';\n",
    "export const DEPTH_HB_EVENT = 'hb';\n",
    "export const DEPTH_STALL_MS = 40000;\n",
])
def test_negative_g11_bites(ts):
    assert g11_check(ts, 15.0, "hb")


def test_g11_reads_an_underscored_literal():
    assert g11_check("export const DEPTH_STALL_MS = 40_000;\nexport const DEPTH_HB_EVENT = \"hb\";\n", 15.0, "hb") == []


# ── this file ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_header_carries_the_ask_and_the_tags_and_names_no_banned_word():
    text = Path(__file__).read_text(encoding="utf-8")
    head = text[:1500]
    for words in ("Let's do IBKR with API please", "🔴", "DISPLAY ONLY", "UNMEASURED", "READ-ONLY", "C10"):
        assert words in head, words
    low = text.lower()
    assert ("bou" + "nce") not in low and ("ed" + "ge") not in low
    assert g1_offenders({"self": text}) == []
