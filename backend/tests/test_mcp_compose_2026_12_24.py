"""🔌 Read-only MCP — compose service, image and pin files (spec WP-OPS §5.1, §5.2, §5.6; 2026-12-24).

Ajay 2026-12-23, verbatim: "Yes to all lets build it.. Try to reduce external subscriptions for this".

The `mcp` service is profile-only, has no env_file / ports / volumes / network_mode, a read-only root with HOME on a
tmpfs, and no key-like env. Invariants (not a diff against a base commit, C9) keep every other service clean. Each
checker is also run against a mutated copy of the file (the `_mut` pattern of test_depth_compose_2026_11_29.py) so a
checker that passes everything fails here.
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
BACKEND = ROOT / "backend"
DOCKERFILE = BACKEND / "Dockerfile.mcp"
REQ_MCP = BACKEND / "mcp_rs" / "requirements.txt"
CONSTRAINTS = BACKEND / "mcp_rs" / "constraints.txt"
REQ_API = BACKEND / "requirements.txt"
PROTO_SITE = Path("/Users/ajay/Documents/Skydive/pounce-mcp/.venv/lib")

ENV_KEYS = {"MONGO_URL", "MONGO_DB", "TZ", "MCP_MONGO_URL", "PYTHONDONTWRITEBYTECODE", "HOME"}
FORBIDDEN_ENV = ("KEY", "SECRET", "TOKEN", "PASSWORD", "OAUTH", "MASSIVE", "FINNHUB", "VAPID")
# Frozen fallback = mcp 2.4.1's direct, non-extra, non-win32 Requires-Dist names (read 2026-12-24 from the
# prototype's mcp-2.4.1.dist-info/METADATA). Used only when that METADATA is not on this machine.
FROZEN_DIRECT = {"anyio", "httpx2", "jsonschema", "mcp-types", "opentelemetry-api", "pydantic", "pyjwt",
                 "python-multipart", "sse-starlette", "starlette", "typing-extensions", "typing-inspection", "uvicorn"}
PIN_RE = re.compile(r"^[A-Za-z0-9_.\-]+==[A-Za-z0-9_.+\-]+$")


def _text() -> str:
    return COMPOSE.read_text()


def _doc(text=None) -> dict:
    return yaml.safe_load(_text() if text is None else text)


def _svc(doc: dict, name: str) -> dict:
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


def _env_files(svc: dict) -> list:
    ef = svc.get("env_file")
    if ef is None:
        return []
    items = ef if isinstance(ef, list) else [ef]
    return [i.get("path") if isinstance(i, dict) else i for i in items]


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# ── checkers ───────────────────────────────────────────────────────────────────────────────────────────────────
def check_shape(doc: dict) -> None:
    assert "mcp" in doc["services"]
    s = _svc(doc, "mcp")
    assert s.get("profiles") == ["mcp"], s.get("profiles")
    for k in ("env_file", "ports", "volumes", "network_mode"):
        assert k not in s, k
    assert s.get("read_only") is True
    assert "ALL" in (s.get("cap_drop") or [])
    assert s.get("stdin_open") is True
    assert s.get("restart") == "no", s.get("restart")
    assert s.get("image") == "cheetah-mcp:latest", s.get("image")
    assert (s.get("build") or {}).get("dockerfile") == "Dockerfile.mcp"
    assert (s.get("build") or {}).get("context") == "./backend"
    assert s.get("command") == ["python", "-m", "mcp_rs.server"], s.get("command")


def check_env(doc: dict) -> None:
    s = _svc(doc, "mcp")
    env = _env(s)
    assert set(env) == ENV_KEYS, sorted(env)
    assert env["HOME"] == "/tmp", env["HOME"]
    tmpfs = s.get("tmpfs") or []
    tmpfs = tmpfs if isinstance(tmpfs, list) else [tmpfs]
    assert any(str(t).split(":", 1)[0] == env["HOME"] for t in tmpfs), tmpfs
    assert env["MCP_MONGO_URL"] == "${MCP_MONGO_URL:-}", env["MCP_MONGO_URL"]
    for k in env:
        up = str(k).upper()
        for bad in FORBIDDEN_ENV:
            assert bad not in up, (k, bad)


def check_invariants(doc: dict) -> None:
    """C9: invariants on the other services, so the auth branch's compose hunk never breaks this test."""
    for name, svc in doc["services"].items():
        # mcp-http and mcp-open share the image; checked by test_mcp_http_compose_2026_12_24.py and
        # test_mcp_open_stock_api_2026_12_29.py
        if name in ("mcp", "mcp-http", "mcp-open"):
            continue
        svc = svc or {}
        assert "mcp" not in (svc.get("profiles") or []), name
        assert svc.get("image") != "cheetah-mcp:latest", name
        assert (svc.get("build") or {}).get("dockerfile") != "Dockerfile.mcp", name
        assert "mcp" not in _deps(svc), name
    for name in ("api", "cron"):
        s = _svc(doc, name)
        assert s.get("image") == "cheetah-api:latest", (name, s.get("image"))
        assert "./backend/.env" in _env_files(s), name
    cmd = _svc(doc, "mongo").get("command") or []
    cmd = cmd if isinstance(cmd, list) else [cmd]
    assert not any("--auth" in str(c) for c in cmd), cmd


def check_no_users_literal(text: str) -> None:
    assert "/Users" not in text


def check_dockerfile(text: str) -> None:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    assert lines[0] == "FROM cheetah-api:latest", lines[0]
    pips = [ln for ln in lines if "pip install" in ln]
    assert len(pips) == 1, pips
    assert re.search(r"pip install\b.*-r \S*requirements\.txt -c \S*constraints\.txt", pips[0]), pips[0]
    user_i = next(i for i, ln in enumerate(lines) if ln == "USER mcpro")
    smoke_i = [i for i, ln in enumerate(lines) if ln.startswith("RUN") and "chart_maps.gajjala.scanner" in ln]
    assert smoke_i, "no smoke RUN importing chart_maps.gajjala.scanner"
    assert all(i > user_i for i in smoke_i), (user_i, smoke_i)
    assert "ENV HOME=/tmp" in lines
    useradd = [ln for ln in lines if "useradd" in ln]
    assert useradd and all("--home-dir /tmp" in ln for ln in useradd), useradd


def _proto_direct_names():
    metas = sorted(PROTO_SITE.glob("*/site-packages/mcp-2.4.1.dist-info/METADATA")) if PROTO_SITE.exists() else []
    if not metas:
        return None
    names = set()
    for ln in metas[0].read_text().splitlines():
        if not ln.startswith("Requires-Dist:"):
            continue
        spec = ln.split(":", 1)[1].strip()
        req, _, marker = spec.partition(";")
        if "extra ==" in marker or "sys_platform == 'win32'" in marker:
            continue
        m = re.match(r"[A-Za-z0-9_.\-]+", req.strip())
        if m:
            names.add(_norm(m.group(0)))
    return names


def check_constraints(text: str, direct: set) -> None:
    seen = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        assert PIN_RE.match(s), s
        seen.append(_norm(s.split("==", 1)[0]))
    assert len(seen) == len(set(seen)), sorted(n for n in seen if seen.count(n) > 1)
    missing = set(direct) - set(seen)
    assert not missing, sorted(missing)
    for ln in text.splitlines():
        s = ln.strip()
        if s and not s.startswith("#") and _norm(s.split("==", 1)[0]) == "mcp":
            assert s.split("==", 1)[1] == "2.4.1", s


def _reqs(text: str) -> list:
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]


# ── the real files ─────────────────────────────────────────────────────────────────────────────────────────────
def test_mcp_service_shape():
    check_shape(_doc())


def test_mcp_env_keys_home_tmpfs_and_no_key_like_names():
    check_env(_doc())


def test_invariants_on_other_services():
    check_invariants(_doc())


def test_no_absolute_users_path_in_compose():
    check_no_users_literal(_text())


def test_existing_services_still_there():
    for name in ("mongo", "api", "cron", "depth", "frontend"):
        assert name in _doc()["services"]


def test_dockerfile_mcp():
    check_dockerfile(DOCKERFILE.read_text())


def test_requirements_has_exactly_mcp_2_4_1():
    assert _reqs(REQ_MCP.read_text()) == ["mcp==2.4.1"]


def test_constraints_pin_the_closure():
    direct = _proto_direct_names()
    check_constraints(CONSTRAINTS.read_text(), direct if direct is not None else FROZEN_DIRECT)


def test_frozen_direct_list_matches_prototype_metadata_when_present():
    direct = _proto_direct_names()
    if direct is None:
        pytest.skip("prototype METADATA not on this machine")
    assert direct == FROZEN_DIRECT, sorted(direct ^ FROZEN_DIRECT)


def test_api_requirements_have_no_mcp_line():
    for ln in _reqs(REQ_API.read_text()):
        assert not re.match(r"^mcp\b", ln.lower()), ln


# ── NEGATIVES: each checker fails on a mutated document ───────────────────────────────────────────────────────
def _mut(fn) -> dict:
    doc = copy.deepcopy(_doc())
    fn(doc)
    return doc


@pytest.mark.parametrize("fn", [
    lambda d: d["services"]["mcp"].__setitem__("env_file", "./backend/.env"),
    lambda d: d["services"]["mcp"].__setitem__("ports", ["127.0.0.1:8020:8020"]),
    lambda d: d["services"]["mcp"].pop("profiles"),
    lambda d: d["services"]["mcp"].__setitem__("image", "cheetah-api:latest"),
    lambda d: d["services"]["mcp"].__setitem__("volumes", ["cheetah-scans:/root/.cheetah"]),
    lambda d: d["services"]["mcp"].__setitem__("network_mode", "host"),
    lambda d: d["services"]["mcp"].__setitem__("read_only", False),
    lambda d: d["services"]["mcp"].__setitem__("restart", "unless-stopped"),
    lambda d: d["services"]["mcp"].__setitem__("cap_drop", ["NET_RAW"]),
    lambda d: d["services"]["mcp"].__setitem__("stdin_open", False),
    lambda d: d["services"]["mcp"].__setitem__("command", ["uvicorn", "main:app"]),
    lambda d: d["services"].pop("mcp"),
], ids=["env_file", "port", "no_profile", "api_image", "volumes", "network_mode", "rw_root", "restart",
        "cap_drop", "stdin", "command", "missing"])
def test_negative_shape_is_caught(fn):
    with pytest.raises(AssertionError):
        check_shape(_mut(fn))


@pytest.mark.parametrize("k", ["MASSIVE_API_KEY", "SOME_SECRET", "AUTH_TOKEN", "MONGO_PASSWORD", "OAUTH2_X",
                               "FINNHUB_X", "VAPID_PRIVATE"])
def test_negative_key_like_env_is_caught(k):
    with pytest.raises(AssertionError):
        check_env(_mut(lambda d: d["services"]["mcp"]["environment"].__setitem__(k, "x")))


def test_negative_env_drift_is_caught():
    with pytest.raises(AssertionError):
        check_env(_mut(lambda d: d["services"]["mcp"]["environment"].pop("HOME")))
    with pytest.raises(AssertionError):
        check_env(_mut(lambda d: d["services"]["mcp"]["environment"].__setitem__("HOME", "/root")))
    with pytest.raises(AssertionError):
        check_env(_mut(lambda d: d["services"]["mcp"].__setitem__("tmpfs", ["/run:size=8m"])))
    with pytest.raises(AssertionError):
        check_env(_mut(lambda d: d["services"]["mcp"]["environment"].__setitem__(
            "MCP_MONGO_URL", "mongodb://u:p@mongo:27017")))


@pytest.mark.parametrize("fn", [
    lambda d: d["services"]["api"].__setitem__("profiles", ["mcp"]),
    lambda d: d["services"]["cron"].__setitem__("image", "cheetah-mcp:latest"),
    lambda d: d["services"]["frontend"]["build"].__setitem__("dockerfile", "Dockerfile.mcp"),
    lambda d: d["services"]["api"].__setitem__("depends_on", ["mongo", "mcp"]),
    lambda d: d["services"]["api"].__setitem__("image", "cheetah-mcp:latest"),
    lambda d: d["services"]["cron"].pop("env_file"),
    lambda d: d["services"]["mongo"].__setitem__("command", ["--auth"]),
], ids=["api_profile", "cron_image", "frontend_dockerfile", "depends_on_mcp", "api_image", "cron_env_file",
        "mongo_auth"])
def test_negative_invariants_are_caught(fn):
    with pytest.raises(AssertionError):
        check_invariants(_mut(fn))


def test_negative_users_literal_is_caught():
    with pytest.raises(AssertionError):
        check_no_users_literal(_text().replace("dockerfile: Dockerfile.mcp",
                                               "dockerfile: /Users/x/Dockerfile.mcp"))


def test_negative_dockerfile_is_caught():
    good = DOCKERFILE.read_text()
    bad_from = good.replace("FROM cheetah-api:latest", "FROM python:3.11-slim")
    second_pip = good + "\nRUN pip install fastapi\n"
    no_c = good.replace(" -c /tmp/mcp-pins/constraints.txt", "")
    smoke_before_user = good.replace("USER mcpro\n", "") + "\nUSER mcpro\n"
    no_home = good.replace("ENV HOME=/tmp", "ENV HOME=/root")
    useradd_home = good.replace("--home-dir /tmp", "--home-dir /home/mcpro")
    no_scanner = good.replace("chart_maps.gajjala.scanner", "chart_maps.board")
    for bad in (bad_from, second_pip, no_c, smoke_before_user, no_home, useradd_home, no_scanner):
        assert bad != good
        with pytest.raises((AssertionError, StopIteration)):
            check_dockerfile(bad)


def test_negative_constraints_are_caught():
    good = "# seed\nanyio==4.9.0\npydantic==2.12.0\n"
    direct = {"anyio", "pydantic"}
    with pytest.raises(AssertionError):
        check_constraints(good + "\npydantic>=2.12\n", direct)
    with pytest.raises(AssertionError):
        check_constraints("anyio==4.9.0\nanyio==4.10.0\npydantic==2.12.0\n", direct)
    with pytest.raises(AssertionError):
        check_constraints("anyio==4.9.0\n", direct)
    with pytest.raises(AssertionError):
        check_constraints("anyio==4.9.0\npydantic==2.12.0\nmcp==2.4.0\n", direct)
    check_constraints("# c\nanyio==4.9.0\npydantic==2.12.0\n", direct)


def test_negative_api_requirements_with_mcp_is_caught():
    with pytest.raises(AssertionError):
        for ln in _reqs(REQ_API.read_text() + "\nmcp==2.4.1\n"):
            assert not re.match(r"^mcp\b", ln.lower()), ln
