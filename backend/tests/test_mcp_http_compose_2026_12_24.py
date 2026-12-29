"""🌐 Remote read-only MCP — the `mcp-http` compose service, its docs and its SPECS row (spec WP-4; 2026-12-24).

Ajay 2026-12-24, verbatim: "I need our data to be accessed by agents directly through MCP instead of APP whcih is too
slow now".

The service is profile-only, uses the shared `cheetah-mcp:latest` image (no build), publishes 127.0.0.1:8765 only, has
no env_file / volumes / network_mode, a read-only root with HOME on a tmpfs, and only `${X:-}` interpolated Access
values (no literal email, team or AUD). Every checker also runs against a mutated copy (the `_mut` pattern of
test_mcp_compose_2026_12_24.py) so a checker that passes everything fails here.
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
DOC_REMOTE = ROOT / "docs" / "mcp_remote_http.md"
DOC_RO = ROOT / "docs" / "mcp_read_only.md"
SPECS = ROOT / "SPECS.md"
NAME = "mcp-http"

LITERAL_ENV = {
    "MONGO_URL": "mongodb://mongo:27017",
    "MONGO_DB": "cheetah",
    "TZ": "America/New_York",
    "PYTHONDONTWRITEBYTECODE": "1",
    "HOME": "/tmp",
    "MCP_HTTP_PORT": "8765",
    "MCP_HTTP_AUTH": "access",          # 2026-12-29: a literal, so no shell variable can open the full-tool service
}
EXTERNAL_ENV = ("MCP_MONGO_URL", "MCP_HTTP_PUBLIC_HOST", "MCP_HTTP_ALLOWED_ORIGINS", "CF_ACCESS_TEAM_DOMAIN",
                "CF_ACCESS_AUD", "MCP_HTTP_ALLOWED_EMAILS", "MCP_HTTP_ALLOWED_SVC_IDS")
ENV_KEYS = set(LITERAL_ENV) | set(EXTERNAL_ENV)
FORBIDDEN_ENV = ("KEY", "SECRET", "TOKEN", "PASSWORD", "OAUTH", "MASSIVE", "FINNHUB", "VAPID")
PORTS = ["127.0.0.1:8765:8765"]
COMMAND = ["python", "-m", "mcp_rs.http"]
HEALTH_TEST = ["CMD", "python", "-c",
               "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen("
               "'http://127.0.0.1:8765/healthz', timeout=3).status == 200 else 1)"]

# The spec's service block, exactly (WP-4 "The service").
EXPECTED = {
    "profiles": ["mcp-http"],
    "image": "cheetah-mcp:latest",
    "pull_policy": "never",
    "restart": "unless-stopped",
    "init": True,
    "read_only": True,
    "tmpfs": ["/tmp:size=64m,mode=1777"],
    "cap_drop": ["ALL"],
    "security_opt": ["no-new-privileges:true"],
    "cpus": 0.5,
    "mem_limit": "512m",
    "ports": PORTS,
    "environment": dict(LITERAL_ENV, **{k: "${%s:-}" % k for k in EXTERNAL_ENV}),
    "depends_on": ["mongo"],
    "healthcheck": {"test": HEALTH_TEST, "interval": "60s", "timeout": "5s", "retries": 3},
    "logging": {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}},
    "command": COMMAND,
}

CSRF_SENTENCE = "Access converts the cookie; Origin and Content-Type are the CSRF guard"
SIGNIN_RULE = "never complete an Access sign-in you did not start yourself"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+")


def _text() -> str:
    return COMPOSE.read_text()


def _doc(text=None) -> dict:
    return yaml.safe_load(_text() if text is None else text)


def _svc(doc: dict, name: str = NAME) -> dict:
    return doc["services"][name] or {}


def _env(svc: dict) -> dict:
    env = svc.get("environment") or {}
    if isinstance(env, list):
        out = {}
        for item in env:
            k, _, v = str(item).partition("=")
            out[k] = v
        return out
    return dict(env)


def _deps(svc: dict) -> list:
    d = svc.get("depends_on") or []
    return list(d.keys()) if isinstance(d, dict) else list(d)


# ── checkers ───────────────────────────────────────────────────────────────────────────────────────────────────
def check_exact_shape(doc: dict) -> None:
    assert NAME in doc["services"]
    s = _svc(doc)
    assert set(s) == set(EXPECTED), sorted(set(s) ^ set(EXPECTED))
    for k, v in EXPECTED.items():
        got = _env(s) if k == "environment" else s[k]
        assert got == v, (k, got)


def check_ports(doc: dict) -> None:
    s = _svc(doc)
    ports = s.get("ports")
    assert isinstance(ports, list), ports
    assert [str(p) for p in ports] == PORTS, ports
    for k in ("network_mode", "expose"):
        assert k not in s, k


def check_no_env_file_or_volumes(doc: dict) -> None:
    s = _svc(doc)
    assert "env_file" not in s, s.get("env_file")
    assert not s.get("volumes"), s.get("volumes")
    assert "volumes" not in s
    assert "build" not in s, "mcp-http must not build: the mcp service builds cheetah-mcp:latest"


def check_env(doc: dict) -> None:
    s = _svc(doc)
    env = _env(s)
    assert set(env) == ENV_KEYS, sorted(set(env) ^ ENV_KEYS)
    for k, v in LITERAL_ENV.items():
        assert str(env[k]) == v, (k, env[k])
    for k in EXTERNAL_ENV:
        assert env[k] == "${%s:-}" % k, (k, env[k])
    tmpfs = s.get("tmpfs") or []
    tmpfs = tmpfs if isinstance(tmpfs, list) else [tmpfs]
    assert any(str(t).split(":", 1)[0] == env["HOME"] for t in tmpfs), tmpfs
    for k in env:
        up = str(k).upper()
        for bad in FORBIDDEN_ENV:
            assert bad not in up, (k, bad)


def check_no_email_literal(doc: dict) -> None:
    """The email-literal guard: no `@` in any env value of any service."""
    for name, svc in doc["services"].items():
        for k, v in _env(svc or {}).items():
            assert "@" not in str(v), (name, k)


def check_wiring(doc: dict) -> None:
    s = _svc(doc)
    assert s.get("command") == COMMAND, s.get("command")
    assert s.get("profiles") == ["mcp-http"], s.get("profiles")
    assert s.get("image") == "cheetah-mcp:latest", s.get("image")
    assert s.get("read_only") is True
    assert s.get("cap_drop") == ["ALL"]
    for name, other in doc["services"].items():
        if name == NAME:
            continue
        assert NAME not in _deps(other or {}), name
        assert "mcp-http" not in ((other or {}).get("profiles") or []), name


def check_no_users_literal(text: str) -> None:
    assert "/Users" not in text


def _bash_blocks(text: str) -> list:
    blocks, cur = [], None
    for ln in text.splitlines():
        s = ln.strip()
        if cur is None:
            if s.startswith("```bash"):
                cur = []
        elif s.startswith("```"):
            blocks.append(cur)
            cur = None
        else:
            cur.append(ln)
    assert cur is None, "unclosed ```bash block"
    return blocks


def check_remote_doc(text: str) -> None:
    blocks = _bash_blocks(text)
    assert blocks, "no ```bash blocks"
    for b in blocks:
        for ln in b:
            assert not ln.lstrip().startswith("#"), ln
    for ln in text.splitlines():
        if " up " in ln and ("mcp-http" in ln or "mcp-open" in ln):
            assert "--no-deps" in ln, ln
    assert CSRF_SENTENCE in text
    assert SIGNIN_RULE in text
    assert "up -d --no-deps --force-recreate mcp-http" in text  # A9 (C14)
    assert "jwt_not_yet_valid" in text and "date -u" in text  # clock troubleshooting (C6)
    assert 'certs: "ok"' in text and "V0" in text  # pre-warm check (C8)
    assert "SDK warnings may contain Host/Origin values, which are not secrets" in text  # C10
    assert "originRequest:" in text and "required: true" in text and "audTag:" in text  # C15
    assert "--scope user" not in text
    m = EMAIL_RE.search(text)
    assert not m, m.group(0) if m else ""


def check_ro_doc(text: str) -> None:
    assert "stdio only" not in text
    assert "No Cloudflare Access" not in text
    assert "There is no `/mcp` web endpoint" not in text
    assert "docs/mcp_remote_http.md" in text


def check_specs(text: str) -> None:
    rows = [ln for ln in text.splitlines() if ln.startswith("| `mcp-http` |")]
    assert len(rows) == 1, rows
    row = rows[0]
    assert "127.0.0.1:8765" in row
    assert "up -d --no-deps --force-recreate mcp-http" in row
    assert "cheetah-api" in row
    lines = text.splitlines()
    i = lines.index(row)
    assert lines[i - 1].startswith("| `mcp` |"), lines[i - 1]


# ── the real files ─────────────────────────────────────────────────────────────────────────────────────────────
def test_mcp_http_exact_shape():
    check_exact_shape(_doc())


def test_mcp_http_ports_loopback_only():
    check_ports(_doc())


def test_mcp_http_no_env_file_no_volumes_no_build():
    check_no_env_file_or_volumes(_doc())


def test_mcp_http_env_keys_and_interpolation():
    check_env(_doc())


def test_no_email_literal_in_any_compose_env_value():
    check_no_email_literal(_doc())


def test_mcp_http_wiring():
    check_wiring(_doc())


def test_no_absolute_users_path_in_compose():
    check_no_users_literal(_text())


def test_mcp_stdio_service_unchanged_by_this_service():
    """The stdio `mcp` service keeps its own shape (its own test file pins the rest)."""
    s = _svc(_doc(), "mcp")
    assert s.get("profiles") == ["mcp"]
    assert s.get("command") == ["python", "-m", "mcp_rs.server"]
    assert "ports" not in s
    assert s.get("restart") == "no"


def test_remote_doc():
    check_remote_doc(DOC_REMOTE.read_text())


def test_read_only_doc_no_longer_says_stdio_only():
    check_ro_doc(DOC_RO.read_text())


def test_specs_row():
    check_specs(SPECS.read_text())


# ── NEGATIVES: each checker fails on a mutated document ───────────────────────────────────────────────────────
def _mut(fn) -> dict:
    doc = copy.deepcopy(_doc())
    fn(doc)
    return doc


def _s(d: dict) -> dict:
    return d["services"][NAME]


@pytest.mark.parametrize("fn", [
    lambda d: _s(d).__setitem__("restart", "always"),
    lambda d: _s(d).__setitem__("cpus", 2),
    lambda d: _s(d).__setitem__("mem_limit", "2g"),
    lambda d: _s(d).__setitem__("init", False),
    lambda d: _s(d).__setitem__("pull_policy", "always"),
    lambda d: _s(d).__setitem__("security_opt", []),
    lambda d: _s(d).__setitem__("tmpfs", ["/tmp:size=1g"]),
    lambda d: _s(d)["healthcheck"].__setitem__("interval", "1s"),
    lambda d: _s(d)["logging"]["options"].__setitem__("max-size", "1g"),
    lambda d: _s(d).__setitem__("stdin_open", True),
    lambda d: _s(d).__setitem__("privileged", True),
    lambda d: _s(d).pop("healthcheck"),
    lambda d: d["services"].pop(NAME),
], ids=["restart", "cpus", "mem", "init", "pull", "secopt", "tmpfs", "health", "logging", "extra_key",
        "privileged", "no_health", "missing"])
def test_negative_exact_shape_is_caught(fn):
    with pytest.raises((AssertionError, KeyError)):
        check_exact_shape(_mut(fn))


@pytest.mark.parametrize("ports", [
    ["8765:8765"],
    ["0.0.0.0:8765:8765"],
    ["127.0.0.1:8765:8765", "127.0.0.1:8766:8766"],
    ["[::]:8765:8765"],
    "127.0.0.1:8765:8765",
], ids=["no_ip", "all_ifaces", "second_port", "ipv6_any", "not_a_list"])
def test_negative_ports_are_caught(ports):
    with pytest.raises(AssertionError):
        check_ports(_mut(lambda d: _s(d).__setitem__("ports", ports)))
    with pytest.raises(AssertionError):
        check_exact_shape(_mut(lambda d: _s(d).__setitem__("ports", ports)))


def test_negative_network_mode_host_is_caught():
    with pytest.raises(AssertionError):
        check_ports(_mut(lambda d: _s(d).__setitem__("network_mode", "host")))


@pytest.mark.parametrize("fn", [
    lambda d: _s(d).__setitem__("env_file", "./backend/.env"),
    lambda d: _s(d).__setitem__("env_file", [".env"]),
    lambda d: _s(d).__setitem__("volumes", ["cheetah-scans:/root/.cheetah"]),
    lambda d: _s(d).__setitem__("volumes", ["./backend:/app:ro"]),
    lambda d: _s(d).__setitem__("build", {"context": "./backend", "dockerfile": "Dockerfile.mcp"}),
], ids=["backend_env_file", "root_env_file", "named_volume", "bind_mount", "build"])
def test_negative_env_file_volumes_build_are_caught(fn):
    with pytest.raises(AssertionError):
        check_no_env_file_or_volumes(_mut(fn))


@pytest.mark.parametrize("k", ["MASSIVE_API_KEY", "SOME_SECRET", "CF_ACCESS_CLIENT_SECRET", "AUTH_TOKEN",
                               "MONGO_PASSWORD", "OAUTH2_X", "FINNHUB_X", "VAPID_PRIVATE"])
def test_negative_key_like_env_is_caught(k):
    with pytest.raises(AssertionError):
        check_env(_mut(lambda d: _s(d)["environment"].__setitem__(k, "x")))


@pytest.mark.parametrize("fn", [
    lambda d: _s(d)["environment"].pop("CF_ACCESS_AUD"),
    lambda d: _s(d)["environment"].__setitem__("EXTRA", "1"),
    lambda d: _s(d)["environment"].__setitem__("CF_ACCESS_AUD", "a" * 64),
    lambda d: _s(d)["environment"].__setitem__("CF_ACCESS_TEAM_DOMAIN", "${CF_ACCESS_TEAM_DOMAIN}"),
    lambda d: _s(d)["environment"].__setitem__("CF_ACCESS_TEAM_DOMAIN", "${OTHER:-}"),
    lambda d: _s(d)["environment"].__setitem__("MCP_HTTP_PUBLIC_HOST", "mcp.example.dev"),
    lambda d: _s(d)["environment"].__setitem__("MCP_HTTP_PORT", "80"),
    lambda d: _s(d)["environment"].__setitem__("HOME", "/root"),
    lambda d: _s(d)["environment"].__setitem__("MCP_MONGO_URL", "mongodb://u:p@mongo:27017"),
    lambda d: _s(d).__setitem__("tmpfs", ["/run:size=8m"]),
    lambda d: _s(d)["environment"].pop("MCP_HTTP_AUTH"),
    lambda d: _s(d)["environment"].__setitem__("MCP_HTTP_AUTH", "open"),
    lambda d: _s(d)["environment"].__setitem__("MCP_HTTP_AUTH", "${MCP_HTTP_AUTH:-access}"),
    lambda d: _s(d)["environment"].__setitem__("MCP_HTTP_AUTH", "${MCP_HTTP_AUTH:-open}"),
    lambda d: _s(d)["environment"].__setitem__("MCP_HTTP_AUTH", "${MCP_HTTP_AUTH:-}"),
    lambda d: _s(d)["environment"].__setitem__("MCP_HTTP_OPEN_TOOLS", "${MCP_HTTP_OPEN_TOOLS:-}"),
], ids=["missing_aud", "extra_key", "literal_aud", "no_default", "wrong_var", "literal_host", "port", "home",
        "mongo_creds", "tmpfs", "no_auth_mode", "literal_open", "auth_from_shell", "default_open",
        "empty_auth_default", "open_tools_back"])
def test_negative_env_drift_is_caught(fn):
    with pytest.raises(AssertionError):
        check_env(_mut(fn))


@pytest.mark.parametrize("fn", [
    lambda d: _s(d)["environment"].__setitem__("MCP_HTTP_ALLOWED_EMAILS", "someone@example.test"),
    lambda d: d["services"]["api"].setdefault("environment", {}).__setitem__("X_OWNER", "a@b.c")
    if isinstance(d["services"]["api"].get("environment", {}), dict)
    else d["services"]["api"]["environment"].append("X_OWNER=a@b.c"),
], ids=["mcp_http_email", "other_service_email"])
def test_negative_email_literal_is_caught(fn):
    with pytest.raises(AssertionError):
        check_no_email_literal(_mut(fn))


@pytest.mark.parametrize("fn", [
    lambda d: _s(d).__setitem__("command", ["python", "-m", "mcp_rs.server"]),
    lambda d: _s(d).__setitem__("command", ["uvicorn", "main:app"]),
    lambda d: _s(d).__setitem__("profiles", ["mcp"]),
    lambda d: _s(d).__setitem__("profiles", ["mcp-http", "default"]),
    lambda d: _s(d).pop("profiles"),
    lambda d: _s(d).__setitem__("image", "cheetah-api:latest"),
    lambda d: _s(d).__setitem__("read_only", False),
    lambda d: _s(d).__setitem__("cap_drop", ["NET_RAW"]),
    lambda d: d["services"]["api"].__setitem__("depends_on", ["mongo", NAME]),
    lambda d: d["services"]["frontend"].__setitem__("depends_on", {"api": {}, NAME: {"condition": "service_healthy"}}),
    lambda d: d["services"]["cron"].__setitem__("profiles", ["mcp-http"]),
], ids=["stdio_cmd", "api_cmd", "wrong_profile", "two_profiles", "no_profile", "api_image", "rw_root", "cap_drop",
        "api_depends", "frontend_depends_dict", "cron_profile"])
def test_negative_wiring_is_caught(fn):
    with pytest.raises(AssertionError):
        check_wiring(_mut(fn))


def test_negative_users_literal_is_caught():
    with pytest.raises(AssertionError):
        check_no_users_literal(_text().replace("image: cheetah-mcp:latest", "image: /Users/x/cheetah-mcp", 1))


_UP_OK = ("docker compose -f /x/docker-compose.yml -p cheetah-market-app --profile mcp-http up -d --no-deps "
          "mcp-http")


@pytest.mark.parametrize("bad", [
    lambda t: t + "\n```bash\n# start it\n" + _UP_OK + "\n```\n",
    lambda t: t + "\n  ```bash\n  docker ps\n    #   indented comment\n  ```\n",
    lambda t: t + "\nRun: docker compose --profile mcp-http up -d mcp-http\n",
    lambda t: t + "\nRun: docker compose --profile mcp-open up -d mcp-open\n",
    lambda t: t.replace(_UP_OK.split(" -f ")[0], _UP_OK.split(" -f ")[0], 1)
    + "\n```bash\ndocker compose -p cheetah-market-app --profile mcp-http up -d --force-recreate mcp-http\n```\n",
    lambda t: t.replace("Access converts the cookie; Origin and Content-Type are the CSRF guard", "Origin guards"),
    lambda t: t.replace("never complete an Access sign-in you did not start yourself", "be careful"),
    lambda t: t.replace("up -d --no-deps --force-recreate mcp-http", "restart mcp-http"),
    lambda t: t.replace("jwt_not_yet_valid", "clock_skew"),
    lambda t: t.replace("SDK warnings may contain Host/Origin values, which are not secrets", "SDK logs"),
    lambda t: t.replace("originRequest:", "origin:"),
    lambda t: t + "\nclaude mcp add --transport http --scope user pounce-ro-remote x\n",
    lambda t: t + "\nmail someone@example.test\n",
    lambda t: t + "\n```bash\necho unclosed\n",
], ids=["hash_line", "indented_hash", "up_without_no_deps_prose", "open_up_without_no_deps",
        "up_without_no_deps_block", "no_csrf_sentence",
        "no_signin_rule", "no_a9", "no_clock", "no_sdk_line", "no_origin_request", "user_scope", "email", "unclosed"])
def test_negative_remote_doc_is_caught(bad):
    good = DOC_REMOTE.read_text()
    mutated = bad(good)
    assert mutated != good
    with pytest.raises(AssertionError):
        check_remote_doc(mutated)


def test_planted_up_line_with_no_deps_passes():
    check_remote_doc(DOC_REMOTE.read_text() + "\n```bash\n" + _UP_OK + "\n```\n")


@pytest.mark.parametrize("bad", [
    lambda t: t + "\n- It runs over **stdio only**.\n",
    lambda t: t + "\nNo Cloudflare Access, no hosted MCP.\n",
    lambda t: t.replace("docs/mcp_remote_http.md", "docs/elsewhere.md"),
], ids=["stdio_only", "no_cloudflare", "no_pointer"])
def test_negative_read_only_doc_is_caught(bad):
    with pytest.raises(AssertionError):
        check_ro_doc(bad(DOC_RO.read_text()))


@pytest.mark.parametrize("bad", [
    lambda t: "\n".join(ln for ln in t.splitlines() if not ln.startswith("| `mcp-http` |")),
    lambda t: t.replace("up -d --no-deps --force-recreate mcp-http", "up -d mcp-http"),
    lambda t: t.replace("| `mcp-http` |", "| `mcp-http` |", 1) + "\n| `mcp-http` | dup |\n",
], ids=["no_row", "no_recreate_note", "two_rows"])
def test_negative_specs_is_caught(bad):
    with pytest.raises(AssertionError):
        check_specs(bad(SPECS.read_text()))
