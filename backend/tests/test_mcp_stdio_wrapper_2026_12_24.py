"""🔌 Read-only MCP — the stdio wrapper and its doc (spec WP-OPS §5.3, §5.4, §5.6; 2026-12-24).

Ajay 2026-12-23, verbatim: "Yes to all lets build it.. Try to reduce external subscriptions for this".

scripts/mcp_stdio.sh is the ONE entry for Claude Code on the Mac and the ssh forced command for the Ubuntu box. It
ignores every argument and SSH_ORIGINAL_COMMAND, never builds or pulls, and caps running servers at 2 (C7). The run
checks use a stub docker (MCP_STDIO_DOCKER seam) that records argv: no real docker is ever called.
"""
from __future__ import annotations

import ast
import fcntl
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
  compose) sleep "${STUB_COMPOSE_SLEEP:-0}"; exit 0 ;;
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
           "STUB_INSPECT_RC": str(inspect_rc), "STUB_PS_LINES": str(ps_lines), "STUB_PS_RC": str(ps_rc),
           "MCP_STDIO_LOCK_DIR": str(tmp_path / "locks")}     # never the real /tmp/pounce-mcp-<uid> of live sessions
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
    env = {"PATH": "/usr/bin:/bin", "MCP_STDIO_DOCKER": str(stub), "STUB_LOG": str(log),
           "MCP_STDIO_LOCK_DIR": str(tmp_path / "locks")}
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


# ── the lock slots (spec mcp-ctx §3.6: the cap of 2 becomes real) ───────────────────────────────────────────────
HAVE_LOCKF = os.access("/usr/bin/lockf", os.X_OK)
needs_lockf = pytest.mark.skipif(not HAVE_LOCKF, reason="no /usr/bin/lockf here (the Ubuntu box): count check only")


def _hold(lock_dir: Path, *slots):
    """Hold slots with flock(2) from the test, as a running wrapper would (lockf(1) fd mode interoperates)."""
    lock_dir.mkdir(mode=0o700, exist_ok=True)
    fhs = []
    for i in slots:
        fh = open(lock_dir / f"slot{i}", "w")
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fhs.append(fh)
    return fhs


def _start_many(stub: Path, tmp_path: Path, n: int, sleep: str = "1.5"):
    log = tmp_path / "argv.log"
    env = {"PATH": "/usr/bin:/bin", "MCP_STDIO_DOCKER": str(stub), "STUB_LOG": str(log),
           "STUB_COMPOSE_SLEEP": sleep, "MCP_STDIO_LOCK_DIR": str(tmp_path / "locks")}
    procs = [subprocess.Popen([str(WRAPPER)], env=env, cwd=str(tmp_path), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(n)]
    out = []
    for p in procs:
        o, e = p.communicate(timeout=30)
        out.append((p.returncode, o, e))
    calls = log.read_text().splitlines() if log.exists() else []
    return out, calls


def test_wrapper_text_takes_a_slot_before_the_count_and_keeps_fd_9_for_the_exec():
    code = _code_lines(_wrapper_text())
    assert '"$LOCKF" -s -t 0 9' in code and "LOCKF=/usr/bin/lockf" in code
    assert 'exec 9>"$DIR/slot$i"' in code
    assert '${MCP_STDIO_LOCK_DIR:-/tmp/pounce-mcp-$(id -u)}' in code
    assert "mkdir -m 700" in code and 'chmod 700 "$DIR"' in code
    assert code.index("-s -t 0 9") < code.index('"$DOCKER" ps -q')
    assert '[ -x "$LOCKF" ]' in code                            # no lockf → today's count check only
    assert "exec 9>&-" in code
    last = [ln for ln in code.splitlines() if ln.strip()][-1]
    assert last.startswith('exec "$DOCKER" compose') and "9>&-" not in last and "9<&-" not in last


@needs_lockf
def test_the_lock_dir_is_created_mode_700(stub, tmp_path):
    r, calls = _run(stub, tmp_path)
    assert r.returncode == 0, r.stderr
    d = tmp_path / "locks"
    assert d.is_dir() and stat.S_IMODE(d.stat().st_mode) == 0o700
    assert (d / "slot0").exists()


@needs_lockf
def test_NEGATIVE_both_slots_held_exits_75_before_ps_and_compose(stub, tmp_path):
    fhs = _hold(tmp_path / "locks", 0, 1)
    try:
        r, calls = _run(stub, tmp_path)
    finally:
        for fh in fhs:
            fh.close()
    assert r.returncode == 75 and "slots" in r.stderr and "cap 2" in r.stderr
    assert _compose_calls(calls) == [] and not [c for c in calls if c.startswith("ps")]
    assert r.stdout == ""


@needs_lockf
def test_one_slot_held_still_starts_on_the_other(stub, tmp_path):
    fhs = _hold(tmp_path / "locks", 0)
    try:
        r, calls = _run(stub, tmp_path)
    finally:
        for fh in fhs:
            fh.close()
    assert r.returncode == 0, r.stderr
    assert len(_compose_calls(calls)) == 1


@needs_lockf
def test_NEGATIVE_two_wrappers_started_together_at_a_cap_of_1_exactly_one_runs(stub, tmp_path):
    fhs = _hold(tmp_path / "locks", 1)                         # one of the two slots is taken: an effective cap of 1
    try:
        out, calls = _start_many(stub, tmp_path, 2)
    finally:
        for fh in fhs:
            fh.close()
    assert sorted(rc for rc, _o, _e in out) == [0, 75], out
    assert len(_compose_calls(calls)) == 1


@needs_lockf
def test_NEGATIVE_four_started_together_exactly_two_run(stub, tmp_path):
    out, calls = _start_many(stub, tmp_path, 4)
    assert sorted(rc for rc, _o, _e in out) == [0, 0, 75, 75], out
    assert len(_compose_calls(calls)) == 2


@needs_lockf
def test_the_slot_frees_when_the_server_process_ends(stub, tmp_path):
    for _ in range(3):
        r, calls = _run(stub, tmp_path)
        assert r.returncode == 0, r.stderr
    fhs = _hold(tmp_path / "locks", 0, 1)                      # both free again: the test can take them
    for fh in fhs:
        fh.close()


@needs_lockf
@pytest.mark.parametrize("kind", ["symlink", "file", "not_owned"])
def test_NEGATIVE_a_bad_lock_dir_is_refused(stub, tmp_path, kind):
    if kind == "symlink":
        real = tmp_path / "real"
        real.mkdir(mode=0o700)
        bad = tmp_path / "link"
        bad.symlink_to(real)
    elif kind == "file":
        bad = tmp_path / "afile"
        bad.write_text("x")
    else:
        bad = Path("/usr")                                     # a directory this user does not own (never chmod-ed)
        assert bad.stat().st_uid != os.getuid()
    r, calls = _run(stub, tmp_path, extra_env={"MCP_STDIO_LOCK_DIR": str(bad)})
    assert r.returncode == 77, (r.returncode, r.stderr)
    assert "refused" in r.stderr
    assert _compose_calls(calls) == []


# ── scripts/mcp_ctx_acceptance.py (spec mcp-ctx §4): hygiene + its pure helpers ─────────────────────────────────
ACCEPT = ROOT / "scripts" / "mcp_ctx_acceptance.py"
WRITE_CALLS = {"insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
               "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "bulk_write", "drop",
               "create_index", "save", "remove", "aggregate", "write_text", "write_bytes", "open"}


def _accept_mod():
    import importlib.util
    spec = importlib.util.spec_from_file_location("mcp_ctx_acceptance_under_test", str(ACCEPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def accept_violations(src: str) -> list:
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
            if name in WRITE_CALLS or name in ("MongoClient", "set_runtime", "install_process_guards"):
                out.append(name)
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
            out += [m for m in mods if m.split(".")[0] in ("pymongo", "requests", "urllib", "subprocess", "socket")]
    if "bounce" in src.lower():
        out.append("bounce")
    return out


def test_acceptance_script_never_writes_or_opens_its_own_client():
    assert accept_violations(ACCEPT.read_text()) == []


@pytest.mark.parametrize("planted", ["db['x'].insert_one({})", "c.update_many({}, {})", "import pymongo",
                                     "from pymongo import MongoClient", "MongoClient('m')", "rdb['x'].aggregate([])",
                                     "open('/tmp/x', 'w')", "import requests", "x = 'bounce'"])
def test_NEGATIVE_acceptance_hygiene_checker_catches_each_planted_write(planted):
    assert accept_violations(ACCEPT.read_text() + "\n" + planted + "\n")


def test_acceptance_main_prepares_the_runtime_before_any_tool_and_takes_a_date():
    src = ACCEPT.read_text()
    main = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "main")
    seg = ast.get_source_segment(src, main)
    assert seg.index("S.prepare_runtime()") < seg.index("Run(a.date)")
    assert '"--date", default=MEASURED_DATE' in seg and '"--api-xers"' in seg
    mod = _accept_mod()
    assert mod.MEASURED_DATE == "2026-12-24" and mod.BODY_CAP == 60_000
    with pytest.raises(SystemExit):
        mod.main(["--date", "24-12-2026"])                      # argparse error or bad date → never runs


def test_acceptance_parse_ts_reads_mixed_offsets_as_one_clock():
    m = _accept_mod()
    a = m.parse_ts("2026-12-24T11:06:06-05:00")
    b = m.parse_ts("2026-12-24T16:06:06+00:00")
    c = m.parse_ts("2026-12-24T16:06:06Z")
    from datetime import datetime as _dt
    d = m.parse_ts(_dt(2026, 12, 24, 16, 6, 6))                 # a naive datetime = UTC (the live client's stamps)
    assert a == b == c == d
    assert m.same_time("2026-12-24T15:21:19.400000+00:00", "2026-12-24T15:21:19Z")
    assert not m.same_time("2026-12-24T15:21:21Z", "2026-12-24T15:21:19Z")
    assert m.parse_ts("") is None and m.parse_ts("not a time") is None and m.parse_ts(5) is None


def test_acceptance_report_exit_code_and_lines():
    import io
    m = _accept_mod()
    buf = io.StringIO()
    assert m.report([("A1", m.PASS, "x"), ("A2", m.SKIP, "y")], out=buf) == 0
    assert "A1 PASS x" in buf.getvalue() and "SUMMARY pass=1 fail=0 skip=1" in buf.getvalue()
    assert m.report([("A1", m.PASS, ""), ("A2", m.FAIL, "z")], out=io.StringIO()) == 1


def test_acceptance_check_turns_a_crash_into_a_fail_without_the_message():
    m = _accept_mod()
    run = m.Run("2026-12-24")

    def boom():
        raise RuntimeError("ZZTOP secret")
    run.check("A0", boom)
    assert run.results[0][:2] == ("A0", m.FAIL)
    assert "RuntimeError" in run.results[0][2] and "ZZTOP" not in run.results[0][2]


def test_acceptance_digest_is_order_free_and_page_of_finds_both_homes():
    m = _accept_mod()
    a = [{"date": "2026-11-05", "close": 13.08, "volume": 12599275, "vol_ratio": 4.53, "footprint": {}},
         {"date": "2026-10-01", "close": 9.0, "volume": 1, "vol_ratio": 2.0}]
    assert m.xers_digest(a, 11, 250, 20.79, 20.93) == m.xers_digest(list(reversed(a)), 11, 250, 20.79, 20.93)
    assert m.xers_digest(a, 11, 250, 20.79, 20.93) != m.xers_digest(a[:1], 11, 250, 20.79, 20.93)
    assert m.page_of({"page": {"has_more": True}}) == {"has_more": True}
    assert m.page_of({"data": {"page": {"has_more": False}}}) == {"has_more": False}
    assert m.page_of({"data": None}) == {}


def test_acceptance_refusal_notes_and_measured_only_dates():
    m = _accept_mod()
    env = {"notes": ["2 reader(s) tried to fetch; refused", "fine", "1 reader(s) that open their own Mongo client "
                                                                    "were refused"]}
    assert len(m.refusal_notes(env)) == 2
    assert m.refusal_notes({"notes": ["ok"]}) == []
    assert m.Run("2026-12-24").measured_only() and not m.Run("2026-12-28").measured_only()
    assert m.Run("2026-12-28").a1()[0] == m.SKIP                # never compares 12-24 values to another day


def test_acceptance_independent_count_counts_rows_and_path_entries_by_their_own_clock():
    from datetime import datetime as _dt, timezone as _tz
    m = _accept_mod()

    class C:
        def __init__(self, docs):
            self.docs = docs

        def find(self, q=None, projection=None, sort=None, limit=0):
            return list(self.docs)

    db = {"gajjala_alerts": C([{"_id": "GG:2026-12-22|A|bull_flag", "at": "2026-12-22T10:00:00-05:00"},
                               {"_id": "GGD:2026-12-22|A|bull_flag", "at": "2026-12-22T10:00:00-05:00"},
                               {"_id": "GG:2026-12-19|B|bull_flag", "at": "2026-12-19T10:00:00-05:00"}]),
          "luk_alerts": C([{"_id": "LUK:x", "claimed_at": "2026-12-22T15:00:00+00:00"},
                           {"_id": "LUK:x#late", "at": "2026-12-22T15:00:00+00:00"},
                           {"_id": "LUK:x#other", "at": "2026-12-22T15:00:00+00:00"}]),
          "luk_short_alerts": C([]),
          "luk_ledger": C([{"walk": {"exit": "stop"}, "graded_at": "2026-12-22T21:00:00+00:00"},
                           {"walk": None, "graded_at": "2026-12-22T21:00:00+00:00"}]),
          "gajjala_potentials": C([{"first_seen": _dt(2026, 12, 22, 15, 0),
                                    "state_path": [{"at": "2026-12-22T10:00:00-05:00"},
                                                   {"at": "2026-12-22T10:30:00-05:00"},
                                                   {"at": "2026-12-20T10:30:00-05:00"}]}])}
    floor = _dt(2026, 12, 21, 5, 0, tzinfo=_tz.utc)
    now = _dt(2026, 12, 24, 20, 0, tzinfo=_tz.utc)
    assert m.independent_event_count(db, floor, now) == 1 + 2 + 1 + 1 + 1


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


def test_doc_names_the_ten_tools_and_no_entry_feed_tool():
    text = DOC.read_text()
    for name in ("list_setups", "get_setup", "source_status", "list_signal_events", "get_entry_context",
                 "get_ticker_context", "get_breakout_history", "get_quote", "list_board", "get_scan_rules"):
        assert name in text
    assert "list_entry_candidates" not in text and "get_entry_candidate" not in text
    assert "ten read-only tools" in text


def test_doc_section_8_says_what_the_spec_asks():
    text = DOC.read_text()
    sec = text[text.index("## 8. 2026-12-24 (evening)"):]
    for phrase in ("no_data", "Dedupe events by `event_id`", "closed_basis", "not_provable", "Egress is refused",
                   "cursor_expired", "exit 75", "mcp_ctx_acceptance.py", "no live prices, no orders",
                   "The first reply has no bars; follow `next_cursor` for them"):
        assert phrase in sec, phrase
    assert "bounce" not in sec.lower()
    remote = (ROOT / "docs" / "mcp_remote_http.md").read_text()
    sec9 = remote[remote.index("## 9. 2026-12-24 (evening)"):]
    for phrase in ("8 calls, each waits at most 20 s", "do nothing in production today", "wait_ms", "Eight tools",
                   "refused:client_disconnect", "60,000 B"):
        assert phrase in remote, phrase
    assert "MCP_HTTP_MAX_QUEUE" in sec9 and "MCP_HTTP_QUEUE_WAIT" in sec9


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
