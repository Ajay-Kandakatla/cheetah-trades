"""🏷 GG tape + premarket tags — the fences (spec tapetags §4 be-serve guards G1–G8; tapetap rev 2 be-on-tap G6 + G9,
2026-12-10).

Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags".

INFO ONLY: never a filter, sort, gate, push, alert, lane or Auto-Pilot input. These guards keep it that way:

  G1  `chart_maps.gg_tags.*` is imported only by the package itself, chart_maps/gajjala/run.py (runner),
      main.py (api), tests/conftest.py (constants) and scripts/ — a resolver for absolute, RELATIVE,
      `importlib.import_module` / `__import__` and `import chart_maps` attribute-chain forms;
  G2  no alert / push / notif / lane / autopilot / sizing file mentions gg_tags or either collection;
  G3  the package imports nothing from trading, push, notifications, orderflow.depth*, or an alert / lane module;
  G4  each collection name appears only in gg_tags/constants.py;
  G5  tab.py, scanner.py, gajjala_watch/payload.py, gajjala_watch/auto.py never mention gg_tags / tape_tags;
  G6  frontend: GgTapeTags / useGgTapeTags / useGgTapeRead imported only by the three mounts and the component (the
      read hook by the component ONLY); JSX tag only; no email;
  G7  a tape key leaves C.TESTING only when every one of its study feature ids has words in MEASURED_TAPE;
  G8  tests/conftest.py ASSIGNS the switch "off" in a session fixture and restores it (read, never edited);
  G9  runner.py (the 🅿️ pass) never imports tape_read, on_tap or orderflow; on_tap.py never imports
      chart_maps.gg_tags.store, portfolio, pymongo or anything from orderflow (its one store import is
      chart_maps.gajjala_watch.store, for `normalize`);
  + the FE fixtures have the key shape of the BE goldens (the batched one AND the on-tap read one, eight cases).

Every guard has a planted NEGATIVE that must bite (in memory, never on disk).
"""
from __future__ import annotations

import ast
import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import pytest

from chart_maps.gg_tags import constants as C
from tests.test_depth_guards_2026_11_29 import _backend_sources

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND_SRC = BACKEND.parent / "frontend" / "src"
CONFTEST = BACKEND / "tests" / "conftest.py"
GOLDEN = BACKEND / "tests" / "fixtures" / "gg_tags" / "tape_tags_payload_2026_12_10.json"
FE_FIXTURE = FRONTEND_SRC / "components" / "__fixtures__" / "gg_tape_tags_2026_12_10.json"
READ_GOLDEN = BACKEND / "tests" / "fixtures" / "gg_tags" / "tape_read_2026_12_10.json"
FE_READ_FIXTURE = FRONTEND_SRC / "components" / "__fixtures__" / "gg_tape_read_2026_12_10.json"
READ_CASES = ("ok", "penny", "final", "thin", "none", "failed", "truncated", "busy")

PKG = "chart_maps.gg_tags"
PKG_DIR = "chart_maps/gg_tags/"


def M(name: str) -> str:
    return f"{PKG}.{name}"


ALLOWED: Dict[str, frozenset] = {
    "chart_maps/gajjala/run.py": frozenset({M("runner")}),
    "main.py": frozenset({M("api")}),
    "tests/conftest.py": frozenset({M("constants")}),
    # 2026-12-13 (spec ptag rev 2 F2 / C1) — the 🅰️ page prints each name's STORED 🅿️ over the window through ONE seam,
    # serve.page_history, imported lazily in one function. Ajay 2026-12-13: "Can you add an A+ page in Gajjalas like
    # SI.. Add P tag to SI and Past A+ too..". serve ONLY — store / runner / pm still bite.
    "chart_maps/gajjala/past_aplus.py": frozenset({M("serve")}),
}
COLLECTIONS = (C.COLL, C.COLL_STATE)
COLL_RE = re.compile(r"\b(" + "|".join(re.escape(c) for c in sorted(COLLECTIONS, key=len, reverse=True)) + r")\b")
PATH_WORDS = ("alert", "push", "notif", "lane", "autopilot", "sizing")
BOARD_FILES = ("chart_maps/gajjala/tab.py", "chart_maps/gajjala/scanner.py", "chart_maps/gajjala_watch/payload.py",
               "chart_maps/gajjala_watch/auto.py")
BOARD_WORDS = ("gg_tags", "tape_tags")
BANNED_TOPS = frozenset({"trading", "push", "notifications"})
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}")


# ── the resolver ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _target(name: str) -> Optional[str]:
    """`chart_maps.gg_tags.x[.y]` → `chart_maps.gg_tags.x`; the bare package → the package; else None."""
    if name == PKG:
        return PKG
    if name.startswith(PKG + "."):
        return ".".join(name.split(".")[:3])
    return None


def module_imports(rel: str, src: str) -> Set[str]:
    """Every module `rel` imports, fully qualified, in any form: `import a.b`, `from a import b` (as a.b), relative
    imports resolved by package level, importlib / __import__ string calls."""
    tree = ast.parse(src)
    pkg = list(Path(rel).parent.parts)
    out: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = node.level - 1
                base = pkg[:len(pkg) - up] if up <= len(pkg) else []
                full = ".".join(x for x in (".".join(base), node.module or "") if x)
            else:
                full = node.module or ""
            if full:
                out.add(full)
            for a in node.names:
                if a.name != "*":
                    out.add(f"{full}.{a.name}" if full else a.name)
        elif isinstance(node, ast.Call):
            f = node.func
            fname = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if fname in ("import_module", "__import__") and node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                name = node.args[0].value
                if name.startswith("."):
                    name = ".".join(pkg + [name.lstrip(".")])
                out.add(name)
    return out


def gg_imports(rel: str, src: str) -> Set[str]:
    """The gg_tags modules `rel` imports (the bare package only when nothing more specific was named)."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return {PKG} if "gg_tags" in src else set()
    hits = {t for t in (_target(n) for n in module_imports(rel, src)) if t}
    cm_names: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "chart_maps" or a.name.startswith("chart_maps."):
                    cm_names.add(a.asname if a.asname and a.name == "chart_maps" else "chart_maps")
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and cm_names:
            chain: List[str] = []
            cur: ast.AST = node
            while isinstance(cur, ast.Attribute):
                chain.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name) and cur.id in cm_names:
                t = _target(".".join(["chart_maps"] + chain[::-1]))
                if t:
                    hits.add(t)
    if len(hits) > 1:
        hits.discard(PKG)
    return hits


def importer_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    bad: List[Tuple[str, str]] = []
    for rel, src in sorted(files.items()):
        if rel.startswith(PKG_DIR) or rel.startswith("scripts/"):
            continue
        if rel.startswith("tests/") and rel != "tests/conftest.py":
            continue
        for m in sorted(gg_imports(rel, src) - ALLOWED.get(rel, frozenset())):
            bad.append((rel, m))
    return bad


def _sources_with_conftest() -> Dict[str, str]:
    files = _backend_sources()
    files["tests/conftest.py"] = CONFTEST.read_text(encoding="utf-8")
    return files


def _pkg_sources() -> Dict[str, str]:
    d = BACKEND / "chart_maps" / "gg_tags"
    return {f"{PKG_DIR}{p.name}": p.read_text(encoding="utf-8") for p in sorted(d.glob("*.py"))}


# ── G1 importers ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_g1_only_the_allow_list_imports_the_package():
    files = _sources_with_conftest()
    assert "main.py" in files and "chart_maps/gajjala/run.py" in files, "no vacuous pass"
    assert importer_offenders(files) == []


def test_g1_conftest_imports_the_constants():
    assert gg_imports("tests/conftest.py", CONFTEST.read_text(encoding="utf-8")) == {M("constants")}


@pytest.mark.parametrize("rel,src,mod", [
    ("chart_maps/gajjala/tab.py", "from chart_maps.gg_tags import serve\n", M("serve")),
    ("chart_maps/gajjala/x.py", "def f():\n    from ..gg_tags import store\n", M("store")),
    ("chart_maps/x.py", "from .gg_tags.api import router\n", M("api")),
    ("push/x.py", "import importlib\nm = importlib.import_module('chart_maps.gg_tags.serve')\n", M("serve")),
    ("events/x.py", "import chart_maps\nr = chart_maps.gg_tags.serve.payload\n", M("serve")),
    ("sepa/x.py", "x = __import__('chart_maps.gg_tags.runner')\n", M("runner")),
    ("growth/x.py", "import chart_maps.gg_tags.pm as P\n", M("pm")),
    ("trading/x.py", "from chart_maps import gg_tags\n", PKG),
    ("chart_maps/gajjala/run.py", "from chart_maps.gg_tags import serve\n", M("serve")),   # run.py: the runner only
    ("main.py", "from chart_maps.gg_tags import runner\n", M("runner")),                   # main.py: the api only
    ("tests/conftest.py", "from chart_maps.gg_tags import store\n", M("store")),         # conftest: constants only
    # 2026-12-13: past_aplus.py may import serve only — store / runner / pm still bite; tab.py importing serve still bites
    ("chart_maps/gajjala/past_aplus.py", "def f():\n    from chart_maps.gg_tags import store\n", M("store")),
    ("chart_maps/gajjala/past_aplus.py", "from chart_maps.gg_tags import runner\n", M("runner")),
    ("chart_maps/gajjala/past_aplus.py", "def f():\n    from ..gg_tags import pm\n", M("pm")),
    ("chart_maps/gajjala/past_aplus.py", "import importlib\nm = importlib.import_module('chart_maps.gg_tags.store')\n",
     M("store")),
    ("chart_maps/gajjala/high_si.py", "def f():\n    from chart_maps.gg_tags import serve\n", M("serve")),
])
def test_g1_negative_planted_importers_are_flagged(rel, src, mod):
    assert importer_offenders({rel: src}) == [(rel, mod)]


def test_g1_negative_a_bare_string_check_would_miss_the_relative_import():
    src = "def f():\n    from ..gg_tags import store\n"
    assert "chart_maps.gg_tags" not in src
    assert gg_imports("chart_maps/gajjala/x.py", src) == {M("store")}


def test_g1_allowed_forms_stay_quiet():
    assert importer_offenders({"chart_maps/gajjala/run.py": "from chart_maps.gg_tags import runner as TT\n"}) == []
    assert importer_offenders({"main.py": "from chart_maps.gg_tags.api import router\n"}) == []
    assert importer_offenders({"scripts/x.py": "from chart_maps.gg_tags import serve\n"}) == []
    assert importer_offenders({"chart_maps/gg_tags/runner.py": "from . import store, pm\n"}) == []
    assert importer_offenders({"tests/test_x.py": "from chart_maps.gg_tags import serve\n"}) == []
    assert importer_offenders({"trading/x.py": "import chart_maps\nr = chart_maps.gajjala.tab\n"}) == []
    # 2026-12-13 (spec ptag rev 2 F2): the 🅰️ page's ONE lazy seam import stays quiet
    assert importer_offenders({"chart_maps/gajjala/past_aplus.py":
                               "def _ptags_default(session, names):\n"
                               "    from chart_maps.gg_tags import serve as TG\n"
                               "    return TG.page_history(session, names)\n"}) == []


# ── G2 alert / push / lane paths ─────────────────────────────────────────────────────────────────────────────────────
def path_word_offenders(files: Dict[str, str]) -> List[str]:
    return [rel for rel, src in sorted(files.items())
            if not rel.startswith("tests/") and not rel.startswith(PKG_DIR)
            and any(w in rel.lower() for w in PATH_WORDS) and ("gg_tags" in src or COLL_RE.search(src))]


def test_g2_no_alert_push_notif_lane_autopilot_or_sizing_file_mentions_the_tags():
    files = _backend_sources()
    assert any(any(w in rel.lower() for w in PATH_WORDS) for rel in files), "no vacuous pass"
    assert path_word_offenders(files) == []


@pytest.mark.parametrize("rel,src", [
    ("trading/alert_gates.py", "from chart_maps.gg_tags import serve\n"),
    ("push/x.py", "c = db['gajjala_tape_tags']\n"),
    ("sepa/notify_x.py", "c = db['gajjala_tape_tags_state']\n"),
    ("chart_maps/gajjala/lane.py", "# gg_tags\n"),
    ("trading/autopilot.py", "import chart_maps.gg_tags\n"),
    ("trading/sizing.py", "x = 'gg_tags'\n"),
])
def test_g2_negative_a_planted_mention_in_a_guarded_path_bites(rel, src):
    assert path_word_offenders({rel: src}) == [rel]


# ── G3 the package imports no trading / push / depth / alert / lane module ──────────────────────────────────────────
def _banned(mod: str) -> bool:
    parts = mod.split(".")
    if parts[0] in BANNED_TOPS:
        return True
    if mod.startswith("orderflow.depth"):
        return True
    for p in parts:
        low = p.lower()
        if "alert" in low or "notif" in low or "autopilot" in low or low == "lane" or low.startswith("lane_") \
                or low.endswith("_lane") or low == "lanes":
            return True
    return False


def package_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    return [(rel, m) for rel, src in sorted(files.items()) for m in sorted(module_imports(rel, src)) if _banned(m)]


def test_g3_the_package_imports_no_trading_push_depth_alert_or_lane_module():
    files = _pkg_sources()
    assert {"chart_maps/gg_tags/constants.py", "chart_maps/gg_tags/serve.py", "chart_maps/gg_tags/api.py"} <= set(files)
    assert package_offenders(files) == []


@pytest.mark.parametrize("src,mod", [
    ("from trading import broker_alpaca\n", "trading"),
    ("import push.send\n", "push.send"),
    ("from notifications.x import y\n", "notifications.x"),
    ("from orderflow import depth\n", "orderflow.depth"),
    ("import orderflow.depth_rank as R\n", "orderflow.depth_rank"),
    ("from chart_maps.gajjala import alert_gates\n", "chart_maps.gajjala.alert_gates"),
    ("from chart_maps.gajjala import lane\n", "chart_maps.gajjala.lane"),
    ("import importlib\nm = importlib.import_module('trading.autopilot')\n", "trading.autopilot"),
])
def test_g3_negative_a_planted_import_bites(src, mod):
    bad = package_offenders({"chart_maps/gg_tags/x.py": src})
    assert ("chart_maps/gg_tags/x.py", mod) in bad


def test_g3_negative_ordinary_imports_stay_quiet():
    src = ("from orderflow import tape as TP\nfrom orderflow import darkpool as DP\n"
           "from chart_maps.gajjala import tab\nfrom chart_maps.gajjala_watch import colls as CO\n")
    assert package_offenders({"chart_maps/gg_tags/x.py": src}) == []


# ── G4 collection names ──────────────────────────────────────────────────────────────────────────────────────────────
def _code_strings(src: str) -> List[str]:
    """Every string literal of the CODE (f-string parts included) — docstrings and comments are prose, not an address.
    An unparsable file is read whole."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return [src]
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                    and isinstance(first.value.value, str):
                docs.add(id(first.value))
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


def collection_offenders(files: Dict[str, str]) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for rel, src in sorted(files.items()):
        if rel.startswith("tests/") or rel == "chart_maps/gg_tags/constants.py":
            continue
        for lit in _code_strings(src):
            m = COLL_RE.search(lit)
            if m:
                out.append((rel, m.group(1)))
                break
    return out


def test_g4_each_collection_name_lives_only_in_the_constants():
    files = _backend_sources()
    assert collection_offenders(files) == []
    for name in COLLECTIONS:
        assert name in files["chart_maps/gg_tags/constants.py"], name


@pytest.mark.parametrize("name", sorted(COLLECTIONS))
@pytest.mark.parametrize("tpl", ["c = db['NAME']\n", "c = db[f'NAME']\n", "def f():\n    return cl.x['NAME']\n",
                                 "x = 1\nC = 'NAME'\n", "def f():\n    'doc'\n    return 'NAME'\n"])
def test_g4_negative_a_planted_collection_name_is_flagged(name, tpl):
    src = tpl.replace("NAME", name)
    assert collection_offenders({"chart_maps/gg_tags/serve.py": src}) == [("chart_maps/gg_tags/serve.py", name)]


def test_g4_a_docstring_or_comment_mention_is_prose_not_an_address():
    src = '"""Writes gajjala_tape_tags."""\n# gajjala_tape_tags_state\nfrom . import constants as C\n'
    assert collection_offenders({"chart_maps/gg_tags/store.py": src}) == []


# ── G5 board payloads and the 🤖 seat order stay untouched ──────────────────────────────────────────────────────────
def board_offenders(files: Dict[str, str]) -> List[str]:
    return [rel for rel in BOARD_FILES if rel in files and any(w in files[rel] for w in BOARD_WORDS)]


def test_g5_board_files_never_mention_the_tags():
    files = _backend_sources()
    assert all(rel in files for rel in BOARD_FILES), "no vacuous pass"
    assert board_offenders(files) == []


@pytest.mark.parametrize("rel", BOARD_FILES)
def test_g5_negative_a_planted_mention_bites(rel):
    assert board_offenders({rel: "from chart_maps.gg_tags import serve\n"}) == [rel]
    assert board_offenders({rel: "x = 'tape_tags'\n"}) == [rel]


# ── G6 frontend ──────────────────────────────────────────────────────────────────────────────────────────────────────
FE_IMPORT = re.compile(r"""(?:import|from)\s*[^;]*?['"]([^'"]*(?:GgTapeTags|useGgTapeTags|useGgTapeRead))['"]""")
FE_READ_IMPORT = re.compile(r"""(?:import|from)\s*[^;]*?['"]([^'"]*useGgTapeRead)['"]""")
FE_MOUNTS = ("components/GajjalaBoard.tsx", "components/GajjalaWatchTile.tsx", "components/GajjalaWatchCompact.tsx")
FE_ALLOWED_IMPORTERS = FE_MOUNTS + ("components/GgTapeTags.tsx",)
FE_READ_IMPORTERS = ("components/GgTapeTags.tsx",)
FE_NEW = ("lib/ggTapeTags.ts", "hooks/useGgTapeTags.ts", "hooks/useGgTapeRead.ts", "components/GgTapeTags.tsx",
          "styles/ggTapeTags.css")
TEST_FILE = re.compile(r"\.test\.(ts|tsx|js|jsx)$")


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


def fe_importer_offenders(files: Dict[str, str]) -> List[str]:
    return [rel for rel, src in sorted(files.items())
            if not TEST_FILE.search(rel) and not rel.startswith("test/") and rel not in FE_ALLOWED_IMPORTERS
            and FE_IMPORT.search(src)]


def fe_read_importer_offenders(files: Dict[str, str]) -> List[str]:
    """The on-tap read hook is imported by the component ONLY — a mount reading the tape itself bites."""
    return [rel for rel, src in sorted(files.items())
            if not TEST_FILE.search(rel) and not rel.startswith("test/") and rel not in FE_READ_IMPORTERS
            and FE_READ_IMPORT.search(src)]


def fe_use_offenders(files: Dict[str, str]) -> List[str]:
    """In a mount file GgTapeTags appears only on its import line and as a JSX tag `<GgTapeTags`; never the hook, never
    on a line with `.sort(` / `.filter(`."""
    bad = []
    for rel in FE_MOUNTS:
        src = files.get(rel)
        if src is None:
            continue
        for line in src.splitlines():
            if "GgTapeTags" not in line:
                continue
            if FE_IMPORT.search(line):
                continue
            stripped = re.sub(r"<GgTapeTags\b", "", line)
            if "GgTapeTags" in stripped or ".sort(" in line or ".filter(" in line:
                bad.append(rel)
                break
    return bad


def test_g6_component_and_hook_are_imported_only_by_the_mounts_and_the_component():
    files = _fe_sources()
    if "components/GgTapeTags.tsx" not in files:
        pytest.skip("the component lands with fe-tags")
    assert fe_importer_offenders(files) == []


def test_g6_the_read_hook_is_imported_only_by_the_component():
    files = _fe_sources()
    if "hooks/useGgTapeRead.ts" not in files:
        pytest.skip("the read hook lands with fe-tags")
    assert fe_read_importer_offenders(files) == []
    assert FE_READ_IMPORT.search(files.get("components/GgTapeTags.tsx", "")), "no vacuous pass"


@pytest.mark.parametrize("rel,src", [
    ("components/GajjalaWatchCompact.tsx", "import { useGgTapeRead } from '../hooks/useGgTapeRead'\n"),
    ("components/GajjalaBoard.tsx", "import {\n  useGgTapeRead,\n} from '../hooks/useGgTapeRead';\n"),
    ("pages/Other.tsx", "import { useGgTapeRead } from '../hooks/useGgTapeRead'\n"),
])
def test_g6_negative_a_planted_read_hook_importer_bites(rel, src):
    assert fe_read_importer_offenders({rel: src}) == [rel]
    assert fe_importer_offenders({rel: src}) == ([] if rel in FE_MOUNTS else [rel])


def test_g6_the_component_importing_the_read_hook_stays_quiet():
    src = "import { useGgTapeRead } from '../hooks/useGgTapeRead';\n"
    assert fe_read_importer_offenders({"components/GgTapeTags.tsx": src}) == []
    assert fe_read_importer_offenders({"components/GgTapeTags.test.tsx": src}) == []


def test_g6_mount_files_use_it_only_as_a_jsx_tag():
    files = _fe_sources()
    present = [rel for rel in FE_MOUNTS if rel in files and "GgTapeTags" in files[rel]]
    if not present:
        pytest.skip("the mounts land with fe-tags")
    assert fe_use_offenders(files) == []


@pytest.mark.parametrize("rel,src", [
    ("components/GajjalaWatchBoard.tsx", "import { GgTapeTags } from './GgTapeTags'\n"),
    ("components/Alerts.tsx", "import { useGgTapeTags } from '../hooks/useGgTapeTags';\n"),
    ("pages/Other.tsx", "import {\n  useGgTapeTags,\n} from '../hooks/useGgTapeTags'\n"),
])
def test_g6_negative_a_planted_fe_importer_is_flagged(rel, src):
    assert fe_importer_offenders({rel: src}) == [rel]


@pytest.mark.parametrize("line", [
    "const rows = useGgTapeTags(symbols);",
    "tiles.filter((t) => GgTapeTags(t)).map(x => x)",
    "list.sort((a, b) => <GgTapeTags symbol={a} /> ? 1 : -1)",
])
def test_g6_negative_a_planted_non_jsx_use_bites(line):
    src = "import { GgTapeTags } from './GgTapeTags';\n" + line + "\n"
    assert fe_use_offenders({"components/GajjalaBoard.tsx": src}) == ["components/GajjalaBoard.tsx"]


def test_g6_jsx_tag_stays_quiet():
    src = ("import { GgTapeTags } from './GgTapeTags';\n"
           "<GgTapeTags symbol={t.symbol} form=\"card\" testid={`gg-tt-${t.symbol}`} />\n")
    assert fe_use_offenders({"components/GajjalaBoard.tsx": src}) == []


def test_g6_new_fe_files_hold_no_email_address():
    present = {rel: (FRONTEND_SRC / rel).read_text(encoding="utf-8") for rel in FE_NEW if (FRONTEND_SRC / rel).exists()}
    if not present:
        pytest.skip("the frontend files land with fe-tags")
    assert {rel: EMAIL.findall(src) for rel, src in present.items() if EMAIL.search(src)} == {}


def test_g6_negative_the_email_regex_bites():
    assert EMAIL.search("const ADMIN = 'someone@example.com'")
    assert not EMAIL.search("credentials: 'include'")


# ── G7 the testing flag ──────────────────────────────────────────────────────────────────────────────────────────────
def g7_offenders(testing, load_words) -> List[str]:
    """Tape keys OUT of `testing` whose study feature ids are not all in MEASURED_TAPE["words"]. `load_words` is
    called only when some key is out (today: never — the file is not on the branch)."""
    out_keys = [k for k in C.TAPE_KEYS if k not in testing]
    if not out_keys:
        return []
    words = load_words()
    return [k for k in out_keys if not all(fid in words for fid in C.STUDY_FEATURES[k])]


def _load_measured() -> dict:
    return json.loads((BACKEND / C.MEASURED_TAPE).read_text(encoding="utf-8"))["words"]


def test_g7_every_tape_key_out_of_testing_has_its_measured_words():
    def never():
        raise AssertionError("MEASURED_TAPE opened while every tape key is testing")
    if set(C.TAPE_KEYS) <= C.TESTING:
        assert g7_offenders(C.TESTING, never) == []
    else:
        assert g7_offenders(C.TESTING, _load_measured) == []


def test_g7_today_every_tape_key_is_testing_and_pm_is_not():
    assert C.TESTING == frozenset(C.TAPE_KEYS) and "pm" not in C.TESTING
    assert set(C.STUDY_FEATURES) == set(C.TAPE_KEYS)


def test_g7_negative_a_key_out_without_its_words_bites():
    testing = frozenset(C.TAPE_KEYS) - {"dark"}
    assert g7_offenders(testing, lambda: {"trf_share_D": {}}) == ["dark"]
    assert g7_offenders(testing, lambda: {"trf_share_D": {}, "trf_share_H": {}}) == []
    with pytest.raises(FileNotFoundError):
        g7_offenders(testing, lambda: json.loads(Path("/nonexistent/gg_tags_measured.json").read_text()))


# ── G8 the conftest switch ───────────────────────────────────────────────────────────────────────────────────────────
def _is_switch(node) -> bool:
    """`os.environ[<X>.ENV_SWITCH]`."""
    if not (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "environ"):
        return False
    key = getattr(node.slice, "value", node.slice) if type(node.slice).__name__ == "Index" else node.slice
    return isinstance(key, ast.Attribute) and key.attr == "ENV_SWITCH"


def _session_fixture(dec_list) -> bool:
    for d in dec_list:
        if isinstance(d, ast.Call) and getattr(d.func, "attr", getattr(d.func, "id", "")) == "fixture":
            kw = {k.arg: k.value for k in d.keywords}
            if isinstance(kw.get("scope"), ast.Constant) and kw["scope"].value == "session" \
                    and isinstance(kw.get("autouse"), ast.Constant) and kw["autouse"].value is True:
                return True
    return False


def conftest_switch_ok(src: str) -> bool:
    """A session-scoped autouse fixture that imports gg_tags constants, ASSIGNS os.environ[..ENV_SWITCH] = "off" BEFORE
    its yield and restores the variable (pop / re-assign) AFTER it."""
    tree = ast.parse(src)
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or not _session_fixture(fn.decorator_list):
            continue
        body = list(ast.walk(fn))
        seg = ast.get_source_segment(src, fn) or ""
        if M("constants") not in module_imports("tests/conftest.py", "\n".join(l.strip() for l in seg.splitlines()
                                                                             if "import" in l)):
            continue
        y = [n for n in body if isinstance(n, ast.Yield)]
        if len(y) != 1:
            continue
        y_line = y[0].lineno
        body = [n for n in body if hasattr(n, "lineno")]
        assign_off = any(isinstance(n, ast.Assign) and n.lineno < y_line and any(_is_switch(t) for t in n.targets)
                         and isinstance(n.value, ast.Constant) and n.value.value == "off" for n in body)
        restore = any(
            n.lineno > y_line and (
                (isinstance(n, ast.Assign) and any(_is_switch(t) for t in n.targets)) or
                (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "pop"
                 and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "environ" and n.args
                 and isinstance(n.args[0], ast.Attribute) and n.args[0].attr == "ENV_SWITCH"))
            for n in body)
        if assign_off and restore:
            return True
    return False


def test_g8_conftest_assigns_the_switch_off_for_the_session_and_restores_it():
    src = CONFTEST.read_text(encoding="utf-8")
    assert "def _gg_tape_tags_off" in src
    assert conftest_switch_ok(src)


def test_g8_the_switch_is_off_right_now():
    assert os.environ.get(C.ENV_SWITCH) == "off"


def _fixture_text(src: str) -> str:
    i = src.index("@pytest.fixture(autouse=True, scope=\"session\")\ndef _gg_tape_tags_off")
    return src[i:]


@pytest.mark.parametrize("mutate", [
    lambda s: s.replace('    os.environ[GT.ENV_SWITCH] = "off"\n', ""),                   # the assignment gone
    lambda s: s.replace('os.environ[GT.ENV_SWITCH] = "off"', 'os.environ[GT.ENV_SWITCH] = "on"'),
    lambda s: s.replace('scope="session"', 'scope="function"'),
    lambda s: s.replace("os.environ.pop(GT.ENV_SWITCH, None)", "pass").replace(
        "os.environ[GT.ENV_SWITCH] = prior", "pass"),                                       # never restored
])
def test_g8_negative_a_planted_copy_without_the_line_fails(mutate):
    src = "import pytest\n" + _fixture_text(CONFTEST.read_text(encoding="utf-8"))
    assert conftest_switch_ok(src)
    planted = mutate(src)
    assert planted != src
    assert not conftest_switch_ok(planted)


# ── FE fixture parity ────────────────────────────────────────────────────────────────────────────────────────────────
def _node(o) -> bool:
    """A dict, or a list holding a dict, is a node; every scalar (and a list of scalars) is a leaf."""
    return isinstance(o, dict) or (isinstance(o, list) and any(isinstance(x, dict) for x in o))


def shape_diff(fe: dict, be: dict) -> List[str]:
    """Key-shape differences: dict keys recursively, lists of dicts element by element (the tag and legend lists by
    their `key` order too). Values are never compared; `rows` compares only the symbols both hold."""
    out: List[str] = []

    def walk(a, b, path):
        if _node(a) != _node(b):
            out.append(f"{path}: leaf vs node")
        elif isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if path == "rows" and (k not in a or k not in b):
                    continue
                if k not in a:
                    out.append(f"{path}.{k}: only in the BE golden")
                elif k not in b:
                    out.append(f"{path}.{k}: only in the FE fixture")
                else:
                    walk(a[k], b[k], f"{path}.{k}" if path else k)
        elif isinstance(a, list) and isinstance(b, list):
            if path.endswith(".tags") or path == "legend":
                ka = [x.get("key") if isinstance(x, dict) else None for x in a]
                kb = [x.get("key") if isinstance(x, dict) else None for x in b]
                if ka != kb:
                    out.append(f"{path}: keys {ka} vs {kb}")
                    return
            for i, (x, y) in enumerate(zip(a, b)):
                walk(x, y, f"{path}[{i}]")

    walk(fe, be, "")
    return out


def test_fe_fixture_has_the_key_shape_of_the_golden():
    if not FE_FIXTURE.exists():
        pytest.skip("the FE fixture lands with fe-tags")
    fe = json.loads(FE_FIXTURE.read_text(encoding="utf-8"))
    be = json.loads(GOLDEN.read_text(encoding="utf-8"))["live"]
    shared = set(fe.get("rows", {})) & set(be["rows"])
    assert len(shared) >= 5, "no vacuous pass"
    assert shape_diff(fe, be) == []


def test_fe_parity_negative_a_planted_batched_drift_bites():
    be = json.loads(GOLDEN.read_text(encoding="utf-8"))["live"]
    fe = json.loads(json.dumps(be))
    assert shape_diff(fe, be) == []
    fe["rows"]["CODX"]["pm"]["extra"] = 1
    fe["pass"].pop("busy_at_et")
    fe["rows"]["CODX"]["tape"] = {"tags": []}
    got = shape_diff(fe, be)
    assert any("extra" in s for s in got) and any("busy_at_et" in s for s in got) and any(".tape" in s for s in got)


def test_fe_read_fixture_has_the_key_shape_of_the_read_golden():
    if not FE_READ_FIXTURE.exists():
        pytest.skip("the FE read fixture lands with fe-tags")
    fe = json.loads(FE_READ_FIXTURE.read_text(encoding="utf-8"))
    be = json.loads(READ_GOLDEN.read_text(encoding="utf-8"))
    assert tuple(be) == READ_CASES and set(fe) == set(READ_CASES)
    assert {c: shape_diff(fe[c], be[c]) for c in READ_CASES} == {c: [] for c in READ_CASES}


def test_fe_parity_negative_a_planted_read_drift_bites():
    be = json.loads(READ_GOLDEN.read_text(encoding="utf-8"))
    assert tuple(be) == READ_CASES
    fe = json.loads(json.dumps(be))
    assert all(shape_diff(fe[c], be[c]) == [] for c in READ_CASES)
    fe["ok"]["tape"]["tags"][0].pop("tone")
    fe["ok"]["tape"]["stale"] = False
    fe["failed"].pop("why")
    fe["busy"]["tape"] = {"tags": []}
    assert any("tone" in s for s in shape_diff(fe["ok"], be["ok"]))
    assert any("stale" in s for s in shape_diff(fe["ok"], be["ok"]))
    assert any("why" in s for s in shape_diff(fe["failed"], be["failed"]))
    assert any("tape" in s for s in shape_diff(fe["busy"], be["busy"]))
    fe2 = json.loads(json.dumps(be))
    fe2["ok"]["tape"]["tags"].reverse()
    assert any(".tags" in s for s in shape_diff(fe2["ok"], be["ok"]))


# ── G9 the 🅿️ pass reads no tape; on_tap reaches no store, Mongo or orderflow ──────────────────────────────────────
RUNNER_REL = "chart_maps/gg_tags/runner.py"
ON_TAP_REL = "chart_maps/gg_tags/on_tap.py"


def runner_offenders(src: str) -> List[str]:
    out = []
    for m in sorted(module_imports(RUNNER_REL, src)):
        if m.split(".")[0] == "orderflow" or m in (M("tape_read"), M("on_tap")) \
                or m.startswith((M("tape_read") + ".", M("on_tap") + ".")):
            out.append(m)
    return out


def on_tap_offenders(src: str) -> List[str]:
    out = []
    for m in sorted(module_imports(ON_TAP_REL, src)):
        top = m.split(".")[0]
        if top in ("orderflow", "portfolio", "pymongo") or m == M("store") or m.startswith(M("store") + "."):
            out.append(m)
    return out


def test_g9_runner_imports_no_tape_reader():
    src = (BACKEND / RUNNER_REL).read_text(encoding="utf-8")
    assert runner_offenders(src) == []


def test_g9_on_tap_imports_no_store_mongo_or_orderflow():
    src = (BACKEND / ON_TAP_REL).read_text(encoding="utf-8")
    assert on_tap_offenders(src) == []
    assert "chart_maps.gajjala_watch.store" in module_imports(ON_TAP_REL, src), "no vacuous pass: normalize's store"


@pytest.mark.parametrize("src", [
    "from orderflow import tape as TP\n",
    "import orderflow.qqq_flow as QF\n",
    "def f():\n    from . import tape_read\n",
    "from chart_maps.gg_tags import on_tap\n",
    "import importlib\nm = importlib.import_module('chart_maps.gg_tags.tape_read')\n",
])
def test_g9_negative_a_planted_runner_import_bites(src):
    assert runner_offenders(src)


@pytest.mark.parametrize("src", [
    "from orderflow import tape as TP\n",
    "def f():\n    from orderflow.massive_pages import x\n",
    "from chart_maps.gg_tags import store\n",
    "def f():\n    from . import store\n",
    "from .store import served\n",
    "from portfolio.store import _get_db\n",
    "import pymongo\n",
])
def test_g9_negative_a_planted_on_tap_import_bites(src):
    assert on_tap_offenders(src)


def test_g9_the_watch_store_and_the_siblings_stay_quiet():
    src = ("from chart_maps.gajjala_watch import store as WST\nfrom chart_maps.gg_tags import serve as SV\n"
           "from chart_maps.gg_tags import constants as C\nfrom chart_maps.gajjala_watch import constants as WC\n")
    assert on_tap_offenders(src) == []
    assert runner_offenders("from . import store, pm\nfrom chart_maps.gajjala import tab\n") == []
