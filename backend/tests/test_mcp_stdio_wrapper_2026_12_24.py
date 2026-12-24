"""🔌 Read-only MCP — the stdio wrapper and its doc (spec WP-OPS §5.3, §5.4, §5.6; 2026-12-24).

Ajay 2026-12-23, verbatim: "Yes to all lets build it.. Try to reduce external subscriptions for this".

scripts/mcp_stdio.sh is the ONE entry for Claude Code on the Mac and the ssh forced command for the Ubuntu box. It
ignores every argument and SSH_ORIGINAL_COMMAND, never builds or pulls, and caps running servers at 2 (C7). The run
checks use a stub docker (MCP_STDIO_DOCKER seam) that records argv: no real docker is ever called.
"""
from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WRAPPER = ROOT / "scripts" / "mcp_stdio.sh"
DOC = ROOT / "docs" / "mcp_read_only.md"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+")

STUB = """#!/bin/sh
printf '%s\\n' "$*" >> "$STUB_LOG"
case "$1" in
  image) exit "${STUB_INSPECT_RC:-0}" ;;
  ps)
    i=0
    while [ "$i" -lt "${STUB_PS_LINES:-0}" ]; do echo "c$i"; i=$((i+1)); done
    exit "${STUB_PS_RC:-0}" ;;
  compose) exit 0 ;;
esac
exit 0
"""


def _wrapper_text() -> str:
    return WRAPPER.read_text()


def _code_lines(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))


# ── text checks ────────────────────────────────────────────────────────────────────────────────────────────────
def check_wrapper_text(text: str) -> None:
    code = _code_lines(text)
    assert re.search(r"^set -eu\b", code, re.M)
    assert re.search(r"^exec ", code, re.M)
    assert "run --rm -T --no-deps" in code
    assert "--profile mcp" in code
    assert not re.search(r"\beval\b", code)
    assert "SSH_ORIGINAL_COMMAND" not in code  # the spec's header comment names it to say it is ignored
    assert "$@" not in code and "$*" not in code
    assert not re.search(r"\b(build|pull)\b(?! never)", code.replace("--pull never", "")), code


def test_wrapper_text():
    check_wrapper_text(_wrapper_text())


def test_wrapper_is_mode_755():
    assert stat.S_IMODE(WRAPPER.stat().st_mode) == 0o755


@pytest.mark.parametrize("bad", [
    lambda t: t.replace("set -eu", "set -u"),
    lambda t: t.replace('exec "$DOCKER" compose', '"$DOCKER" compose'),
    lambda t: t.replace("run --rm -T --no-deps", "run -T --no-deps"),
    lambda t: t.replace("--profile mcp ", ""),
    lambda t: t + '\neval "$1"\n',
    lambda t: t + '\necho "$SSH_ORIGINAL_COMMAND"\n',
    lambda t: t.replace("--pull never mcp", '--pull never mcp "$@"'),
    lambda t: t.replace("--pull never mcp", '--pull never mcp $*'),
    lambda t: t + '\n"$DOCKER" compose build mcp\n',
], ids=["no_e", "no_exec", "no_rm", "no_profile", "eval", "ssh_cmd", "dollar_at", "dollar_star", "build"])
def test_negative_wrapper_text_is_caught(bad):
    with pytest.raises(AssertionError):
        check_wrapper_text(bad(_wrapper_text()))


# ── run checks with a stub docker ──────────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def stub(tmp_path):
    p = tmp_path / "docker"
    p.write_text(STUB)
    p.chmod(0o755)
    return p


def _run(stub: Path, tmp_path: Path, *args, inspect_rc=0, ps_lines=0, ps_rc=0, extra_env=None):
    log = tmp_path / "argv.log"
    if log.exists():
        log.unlink()
    env = {"PATH": "/usr/bin:/bin", "MCP_STDIO_DOCKER": str(stub), "STUB_LOG": str(log),
           "STUB_INSPECT_RC": str(inspect_rc), "STUB_PS_LINES": str(ps_lines), "STUB_PS_RC": str(ps_rc)}
    env.update(extra_env or {})
    r = subprocess.run([str(WRAPPER), *args], env=env, cwd=str(tmp_path), capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    calls = log.read_text().splitlines() if log.exists() else []
    return r, calls


def _compose_calls(calls):
    return [c for c in calls if c.startswith("compose")]


def _expected_argv() -> list:
    tree = str(ROOT.resolve())
    base = f"compose -f {tree}/docker-compose.yml -p cheetah-market-app --profile mcp run --rm -T --no-deps"
    return [f"{base} --pull never mcp", f"{base} mcp"]


def test_run_calls_exactly_the_compose_argv(stub, tmp_path):
    r, calls = _run(stub, tmp_path)
    assert r.returncode == 0, r.stderr
    comp = _compose_calls(calls)
    assert len(comp) == 1, calls
    assert comp[0] in _expected_argv(), comp[0]
    assert r.stdout == ""


def test_run_ignores_args_and_ssh_original_command(stub, tmp_path):
    r, calls = _run(stub, tmp_path, "x; rm -rf /", "pounce-ro", extra_env={"SSH_ORIGINAL_COMMAND": "evil"})
    assert r.returncode == 0, r.stderr
    comp = _compose_calls(calls)
    assert len(comp) == 1 and comp[0] in _expected_argv(), comp
    joined = "\n".join(calls)
    assert "rm -rf" not in joined and "evil" not in joined and "pounce-ro" not in joined


def test_run_from_another_cwd_still_points_at_the_tree(stub, tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()
    log = tmp_path / "argv.log"
    env = {"PATH": "/usr/bin:/bin", "MCP_STDIO_DOCKER": str(stub), "STUB_LOG": str(log)}
    r = subprocess.run([str(WRAPPER)], env=env, cwd=str(other), capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    assert _compose_calls(log.read_text().splitlines())[0] in _expected_argv()


def test_image_missing_exits_69_without_compose(stub, tmp_path):
    r, calls = _run(stub, tmp_path, inspect_rc=1)
    assert r.returncode == 69
    assert "cheetah-mcp:latest" in r.stderr
    assert _compose_calls(calls) == []
    assert r.stdout == ""


def test_cap_two_running_exits_75_without_compose(stub, tmp_path):
    r, calls = _run(stub, tmp_path, ps_lines=2)
    assert r.returncode == 75
    assert "cap" in r.stderr
    assert _compose_calls(calls) == []
    assert r.stdout == ""


def test_cap_more_than_two_also_refused(stub, tmp_path):
    r, calls = _run(stub, tmp_path, ps_lines=5)
    assert r.returncode == 75 and _compose_calls(calls) == []


def test_one_running_still_starts(stub, tmp_path):
    r, calls = _run(stub, tmp_path, ps_lines=1)
    assert r.returncode == 0, r.stderr
    assert len(_compose_calls(calls)) == 1


def test_ps_failure_counts_as_zero(stub, tmp_path):
    r, calls = _run(stub, tmp_path, ps_lines=0, ps_rc=1)
    assert r.returncode == 0, r.stderr
    assert len(_compose_calls(calls)) == 1


def test_ps_filters_on_project_and_service(stub, tmp_path):
    _r, calls = _run(stub, tmp_path)
    ps = [c for c in calls if c.startswith("ps")]
    assert len(ps) == 1
    assert "label=com.docker.compose.project=cheetah-market-app" in ps[0]
    assert "label=com.docker.compose.service=mcp" in ps[0]


def test_never_builds_or_pulls(stub, tmp_path):
    _r, calls = _run(stub, tmp_path)
    for c in calls:
        words = c.split()
        assert "build" not in words and words[:1] != ["pull"], c
        if "--pull" in words:
            assert words[words.index("--pull") + 1] == "never", c


# ── the doc ────────────────────────────────────────────────────────────────────────────────────────────────────
def check_doc(text: str) -> None:
    assert 'restrict,command="' in text
    assert re.search(r"claude mcp add --transport stdio --scope local pounce-ro -- ", text)
    assert "--scope user" not in text
    assert ".zshenv" in text
    assert not EMAIL_RE.search(text), EMAIL_RE.search(text).group(0)
    assert 'pwd: "' not in text


def test_doc_text():
    check_doc(DOC.read_text())


def test_doc_names_the_three_tools_and_no_entry_feed_tool():
    text = DOC.read_text()
    for name in ("list_setups", "get_setup", "source_status"):
        assert name in text
    assert "list_entry_candidates" not in text and "get_entry_candidate" not in text


@pytest.mark.parametrize("bad", [
    lambda t: t.replace('restrict,command="', 'command="'),
    lambda t: t.replace("--scope local pounce-ro -- ", "--scope project pounce-ro -- "),
    lambda t: t + "\nclaude mcp add --scope user pounce-ro\n",
    lambda t: t.replace(".zshenv", ".zshrc"),
    lambda t: t + "\nmail someone@example.test\n",
    lambda t: t + '\ncreateUser({user:"x", pwd: "hunter2"})\n',
], ids=["no_restrict", "no_local", "user_scope", "no_zshenv", "email", "pwd_literal"])
def test_negative_doc_is_caught(bad):
    with pytest.raises(AssertionError):
        check_doc(bad(DOC.read_text()))


def test_stub_never_reaches_real_docker():
    """The seam is honoured: the wrapper text reads MCP_STDIO_DOCKER before the default path."""
    assert '"${MCP_STDIO_DOCKER:-/usr/local/bin/docker}"' in _wrapper_text()
    assert os.access(str(WRAPPER), os.X_OK)
