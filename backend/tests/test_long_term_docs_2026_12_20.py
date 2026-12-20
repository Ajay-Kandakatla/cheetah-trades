"""wp-docs 2026-12-20: commands handed to Ajay must survive the merge.

Every shell line in a fenced block of the two docs below must point at the
main-tree backend and a durable out directory: never a worktree
(`/.wt-*`), never a session scratchpad (`/private/tmp/...`), never a `#`
comment (his zsh reads it literally).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = [
    ROOT / "docs/chart_maps/long_term_pankaj_zonestrader_2026_12_20.md",
    ROOT / "docs/chart_maps/long_term_zone_alerts_2026_11_12.md",
]
MAIN_BACKEND = "/Users/ajay/clinet-test/cheetah-market-app/backend"
BAD = (
    re.compile(r"/\.wt-[\w-]+"),
    re.compile(r"/private/tmp/"),
    re.compile(r"scratchpad"),
)


def _blocks(text: str) -> list[list[str]]:
    out, cur, inside = [], [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if inside:
                out.append(cur)
                cur = []
            inside = not inside
            continue
        if inside:
            cur.append(line)
    return out


def _faults(line: str) -> list[str]:
    hits = [p.pattern for p in BAD if p.search(line)]
    if line.lstrip().startswith("#"):
        hits.append("shell comment")
    return hits


def _shell_lines(path: Path) -> list[str]:
    return [ln for b in _blocks(path.read_text()) for ln in b if ln.strip()]


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.name)
def test_no_worktree_or_scratchpad_in_commands(path):
    lines = _shell_lines(path)
    assert lines, f"{path.name}: no fenced command found"
    bad = [(ln[:120], _faults(ln)) for ln in lines if _faults(ln)]
    assert bad == []


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.name)
def test_docker_runs_mount_main_tree_and_existing_out(path):
    runs = [ln for ln in _shell_lines(path) if "docker run" in ln]
    assert runs, f"{path.name}: no docker run command"
    for ln in runs:
        assert f"-v {MAIN_BACKEND}:/app:ro" in ln
        m = re.search(r"-v (\S+):/out\b", ln)
        assert m, ln[:120]
        assert ln.startswith(f"mkdir -p {m.group(1)} && docker run")


def test_reimport_recipe_runs_from_main_tree():
    path = DOCS[0]
    cmds = [ln for ln in _shell_lines(path) if "import_zonestrader" in ln]
    assert len(cmds) == 1
    assert cmds[0].startswith(f"cd {MAIN_BACKEND} && .venv/bin/python -m long_term_list.import_zonestrader ")


@pytest.mark.parametrize(
    "line",
    [
        "cd /Users/ajay/clinet-test/.wt-pankaj-zones/backend && .venv/bin/python -m x",
        "docker run -v /private/tmp/claude-501/x/scratchpad/live:/out img",
        "docker run -v /Users/ajay/clinet-test/.wt-basket/backend:/app:ro img",
        "# comment line",
    ],
)
def test_checker_flags_bad_lines(line):
    assert _faults(line)


def test_checker_passes_clean_line():
    assert _faults(f"cd {MAIN_BACKEND} && .venv/bin/python -m x") == []


def test_blocks_parser_ignores_prose():
    text = "prose /.wt-x/\n```bash\nls\n```\nmore /private/tmp/\n"
    assert _blocks(text) == [["ls"]]
