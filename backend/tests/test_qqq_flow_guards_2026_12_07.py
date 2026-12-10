"""🚦 QQQ flow — the fences (spec qqqflow rev 2 §4.3 guards [C12], be-ledger, 2026-12-07).

🔴 Outside GG: owner-only, DISPLAY ONLY. These guards keep it that way:

  * the book leg stays off, and the new files hold no road to the order-book modules (G5 / G6 strings);
  * IMPORTERS — a resolver modelled on G5's `depth_imports` (tests/test_depth_guards_2026_11_29.py) finds every
    importer of the four new modules in any form (`import x`, `from x import y`, RELATIVE imports by package level,
    `importlib.import_module` / `__import__` strings, an attribute chain after `import orderflow`, a star import);
    only the allow-list may import them;
  * COLLECTIONS — each collection name appears only in its owning module;
  * no alert / push / notif / lane / autopilot / sizing file mentions `qqq_flow`;
  * frontend: the chip and its hook are imported only by ChartMaps, the chip and tests; no email in the new files.

Every guard has a planted NEGATIVE that must bite (in memory, never on disk). A bare-string check would miss the
relative `from . import qqq_flow` inside orderflow/tape_control.py — the resolver catches it.
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import pytest

from tests.test_depth_guards_2026_11_29 import SIDE_DOOR, _backend_sources

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND_SRC = BACKEND.parent / "frontend" / "src"

QF, QL, QA, QB = ("orderflow.qqq_flow", "orderflow.qqq_flow_ledger", "orderflow.qqq_flow_api", "orderflow.qqq_basket")
QQQ_MODS = (QF, QL, QA, QB)
STAR = "orderflow.*"
DEPTH_LITERAL = "orderflow." + "depth"

NEW_BACKEND_FILES = ("orderflow/qqq_flow.py", "orderflow/qqq_flow_ledger.py", "orderflow/qqq_flow_api.py",
                     "orderflow/qqq_basket.py", "scripts/qqq_flow_ledger_report.py")
ALL = frozenset(QQQ_MODS)
ALLOWED: Dict[str, frozenset] = {
    "orderflow/api.py": frozenset({QA}),
    "orderflow/qqq_flow_api.py": ALL,
    "orderflow/qqq_flow.py": ALL,
    "orderflow/qqq_flow_ledger.py": ALL,
    "orderflow/qqq_basket.py": ALL,
    "orderflow/history.py": frozenset({QL}),
    "sepa/cli.py": frozenset({QF}),
    "scripts/qqq_flow_ledger_report.py": ALL,
    "supply_demand/rules_info.py": frozenset({QF, QL, QB}),      # constants for the rules line (§4.5); never the api
    # 🏷 2026-12-10 (spec tapetags §3.5 / §7.12): the GG tape-tags child reuses the 🚦 hop engine read-only — the
    # hop math (tape_read), the cursor compare-and-set + fail marks (store) and the bucket size / window (runner).
    "chart_maps/gg_tags/tape_read.py": frozenset({QF}),
    "chart_maps/gg_tags/store.py": frozenset({QF}),
    "chart_maps/gg_tags/runner.py": frozenset({QF}),
}
COLLECTIONS = {"qqq_flow_state": "orderflow/qqq_flow.py", "qqq_flow_reads": "orderflow/qqq_flow_ledger.py",
               "qqq_flow_basket": "orderflow/qqq_basket.py"}
PATH_WORDS = ("alert", "push", "notif", "lane", "autopilot", "sizing")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}")
FE_NEW = ("lib/qqqFlow.ts", "hooks/useQqqFlow.ts", "components/QqqFlowChip.tsx", "styles/qqqFlow.css")
FE_ALLOWED_IMPORTERS = ("pages/ChartMaps.tsx", "components/QqqFlowChip.tsx")


# ── the resolver ─────────────────────────────────────────────────────────────
def _target(name: str) -> Optional[str]:
    for m in QQQ_MODS:
        if name == m or name.startswith(m + "."):
            return m
    return None


def qqq_imports(rel: str, src: str) -> Set[str]:
    """Every new QQQ-flow module `rel` imports, in any form (G5's `depth_imports`, retargeted)."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        hits = set()
        for m in QQQ_MODS:
            short = m.split(".")[1]
            if re.search(r"\b" + short + r"\b", src):
                hits.add(m)
        return hits
    pkg = list(Path(rel).parent.parts)
    hits: Set[str] = set()
    pkg_names: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "orderflow" or a.name.startswith("orderflow."):
                    pkg_names.add(a.asname if a.asname and a.name == "orderflow" else "orderflow")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                t = _target(a.name)
                if t:
                    hits.add(t)
        elif isinstance(node, ast.Attribute) and pkg_names:
            chain: List[str] = []
            cur: ast.AST = node
            while isinstance(cur, ast.Attribute):
                chain.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name) and cur.id in pkg_names:
                t = _target(".".join(["orderflow"] + chain[::-1]))
                if t:
                    hits.add(t)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = node.level - 1
                base_parts = pkg[:len(pkg) - up] if up <= len(pkg) else []
                full = ".".join(x for x in (".".join(base_parts), node.module or "") if x)
            else:
                full = node.module or ""
            t = _target(full)
            if t:
                hits.add(t)
            if full == "orderflow" and any(a.name == "*" for a in node.names):
                hits.add(STAR)
            for a in node.names:
                t = _target(f"{full}.{a.name}" if full else a.name)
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
                t = _target(name)
                if t:
                    hits.add(t)
    return hits


def importer_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    bad: List[Tuple[str, str]] = []
    for rel, src in sorted(files.items()):
        if rel.startswith("tests/"):
            continue
        for m in sorted(qqq_imports(rel, src) - ALLOWED.get(rel, frozenset())):
            bad.append((rel, m))
    return bad


def collection_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    return [(rel, name) for rel, src in sorted(files.items()) if not rel.startswith("tests/")
            for name, owner in COLLECTIONS.items() if name in src and rel != owner]


def path_word_offenders(files: Dict[str, str]) -> List[str]:
    return [rel for rel, src in sorted(files.items()) if not rel.startswith("tests/")
            and any(w in rel.lower() for w in PATH_WORDS) and "qqq_flow" in src]


# ── book leg and the order-book road ─────────────────────────────────────────
def test_book_leg_is_off_in_the_engine_source():
    p = BACKEND / "orderflow" / "qqq_flow.py"
    if not p.exists():
        pytest.skip("orderflow/qqq_flow.py lands with be-engine")
    tree = ast.parse(p.read_text(encoding="utf-8"))
    vals = [n.value for n in tree.body if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "QQQ_FLOW_BOOK_LEG" for t in n.targets)]
    assert len(vals) == 1 and isinstance(vals[0], ast.Constant) and vals[0].value is False


def test_new_backend_files_hold_no_order_book_road():
    files = _backend_sources()
    present = [rel for rel in NEW_BACKEND_FILES if rel in files]
    assert {"orderflow/qqq_flow_ledger.py", "orderflow/qqq_flow_api.py", "scripts/qqq_flow_ledger_report.py"} <= \
        set(present), "no vacuous pass"
    for rel in present:
        src = files[rel]
        assert DEPTH_LITERAL not in src, rel
        for s in SIDE_DOOR:
            assert s not in src, (rel, s)


def test_negative_the_order_book_literal_check_bites():
    planted = {"orderflow/qqq_flow_api.py": "from " + DEPTH_LITERAL + "_api import router\n"}
    assert [rel for rel, src in planted.items() if DEPTH_LITERAL in src] == ["orderflow/qqq_flow_api.py"]


# ── importers ────────────────────────────────────────────────────────────────
def test_only_the_allow_list_imports_the_new_modules():
    files = _backend_sources()
    assert "orderflow/api.py" in files and "orderflow/history.py" in files
    assert importer_offenders(files) == []


def test_the_allowed_importers_import_exactly_what_the_spec_says():
    files = _backend_sources()
    assert qqq_imports("orderflow/api.py", files["orderflow/api.py"]) == {QA}
    assert qqq_imports("orderflow/history.py", files["orderflow/history.py"]) == {QL}
    assert QF in qqq_imports("orderflow/qqq_flow_api.py", files["orderflow/qqq_flow_api.py"])
    assert QL in qqq_imports("orderflow/qqq_flow_api.py", files["orderflow/qqq_flow_api.py"])
    assert {QF, QL, QA} <= qqq_imports("scripts/qqq_flow_ledger_report.py", files["scripts/qqq_flow_ledger_report.py"])


@pytest.mark.parametrize("rel,src,mod", [
    ("orderflow/tape_control.py", "def f():\n    from . import qqq_flow\n", QF),
    ("trading/x.py", "from ..orderflow import qqq_flow_ledger\n", QL),
    ("push/x.py", "import importlib\nm = importlib.import_module('orderflow.qqq_flow')\n", QF),
    ("events/x.py", "import orderflow\nr = orderflow.qqq_flow.latest_read()\n", QF),
    ("main.py", "from orderflow import *\n", STAR),
    ("growth/x.py", "import orderflow.qqq_basket as B\n", QB),
    ("orderflow/trade_flash.py", "from .qqq_flow_ledger import payload\n", QL),
    ("sepa/x.py", "x = __import__('orderflow.qqq_flow_api')\n", QA),
    ("orderflow/history.py", "from . import qqq_flow\n", QF),                # history may import the LEDGER only
    ("sepa/cli.py", "from orderflow import qqq_flow_ledger\n", QL),          # cli may import the ENGINE only
    ("orderflow/api.py", "from .qqq_flow_api import router\nfrom . import qqq_flow\n", QF),
])
def test_negative_planted_importers_are_flagged(rel, src, mod):
    assert importer_offenders({rel: src}) == [(rel, mod)]


def test_negative_a_bare_string_check_would_miss_the_relative_import():
    src = "def f():\n    from . import qqq_flow\n"
    assert "orderflow.qqq_flow" not in src
    assert qqq_imports("orderflow/tape_control.py", src) == {QF}


def test_resolver_negatives_stay_quiet():
    assert importer_offenders({"trading/x.py": "import orderflow\nr = orderflow.api.router\n"}) == []
    assert importer_offenders({"trading/x.py": "from orderflow.api import *\n"}) == []
    assert importer_offenders({"trading/x.py": "qqq_flow = load()\nx = qqq_flow.latest_read\n"}) == []
    assert importer_offenders({"orderflow/x.py": "from . import tape, quotes\n"}) == []
    assert importer_offenders({"tests/test_x.py": "from orderflow import qqq_flow\n"}) == []


# ── collections ──────────────────────────────────────────────────────────────
def test_each_collection_name_lives_only_in_its_owning_module():
    files = _backend_sources()
    assert collection_offenders(files) == []
    for name, owner in COLLECTIONS.items():
        if owner in files:
            assert name in files[owner], (name, owner)
    assert "qqq_flow_reads" in files[COLLECTIONS["qqq_flow_reads"]]


@pytest.mark.parametrize("name", sorted(COLLECTIONS))
def test_negative_a_planted_collection_name_is_flagged(name):
    assert collection_offenders({"growth/x.py": f"c = db['{name}']\n"}) == [("growth/x.py", name)]


def test_the_ledger_constant_is_the_guarded_name():
    from orderflow import qqq_flow_ledger as L
    assert L.COLLECTION == "qqq_flow_reads"


# ── alert / push / lane paths ────────────────────────────────────────────────
def test_no_alert_push_notif_lane_autopilot_or_sizing_file_mentions_qqq_flow():
    files = _backend_sources()
    assert any(any(w in rel.lower() for w in PATH_WORDS) for rel in files), "no vacuous pass"
    assert path_word_offenders(files) == []


@pytest.mark.parametrize("rel", ["trading/alert_gates.py", "push/x.py", "sepa/notify_x.py",
                                 "chart_maps/gajjala/lane.py", "trading/autopilot.py", "trading/sizing.py"])
def test_negative_a_planted_mention_in_a_guarded_path_bites(rel):
    assert path_word_offenders({rel: "from orderflow import qqq_flow  # qqq_flow\n"}) == [rel]


def test_rules_info_never_grows_a_guarded_path_word():
    assert not any(w in "supply_demand/rules_info.py" for w in PATH_WORDS)


# ── frontend ─────────────────────────────────────────────────────────────────
FE_IMPORT = re.compile(r"""(?:import|from)\s*[^;]*?['"]([^'"]*(?:QqqFlowChip|useQqqFlow))['"]""")


def _fe_sources() -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not FRONTEND_SRC.exists():
        return out
    for root, dirs, files in os.walk(FRONTEND_SRC):
        dirs[:] = [d for d in dirs if d not in ("node_modules", "dist")]
        for f in files:
            if f.endswith((".ts", ".tsx", ".js", ".jsx")):
                p = Path(root) / f
                out[p.relative_to(FRONTEND_SRC).as_posix()] = p.read_text(encoding="utf-8", errors="replace")
    return out


def fe_offenders(files: Dict[str, str]) -> List[str]:
    bad = []
    for rel, src in sorted(files.items()):
        if re.search(r"\.test\.(ts|tsx|js|jsx)$", rel) or rel.startswith("test/"):
            continue
        if rel in FE_ALLOWED_IMPORTERS:
            continue
        if FE_IMPORT.search(src):
            bad.append(rel)
    return bad


def test_fe_chip_and_hook_are_imported_only_by_chartmaps_the_chip_and_tests():
    files = _fe_sources()
    if "components/QqqFlowChip.tsx" not in files:
        pytest.skip("the chip lands with fe-chip")
    assert fe_offenders(files) == []


@pytest.mark.parametrize("rel,src", [
    ("components/GajjalaWatchBoard.tsx", "import QqqFlowChip from './QqqFlowChip'\n"),
    ("components/Alerts.tsx", "import { useQqqFlow } from '../hooks/useQqqFlow';\n"),
    ("pages/Other.tsx", "import {\n  useQqqFlow,\n} from '../hooks/useQqqFlow'\n"),
])
def test_negative_a_planted_fe_importer_is_flagged(rel, src):
    assert fe_offenders({rel: src}) == [rel]


def test_fe_new_files_hold_no_email_address():
    present = {rel: (FRONTEND_SRC / rel).read_text(encoding="utf-8") for rel in FE_NEW if (FRONTEND_SRC / rel).exists()}
    if not present:
        pytest.skip("the frontend files land with fe-chip")
    assert {rel: EMAIL.findall(src) for rel, src in present.items() if EMAIL.search(src)} == {}


def test_negative_the_email_regex_bites():
    assert EMAIL.search("const ADMIN = 'someone@example.com'")
    assert not EMAIL.search("credentials: 'include'")
