"""📖 IBKR live order book — the compose + image pins (spec 3.7, be-service, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please"
🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book). DISPLAY ONLY, UNMEASURED, READ-ONLY.

The `depth` service runs its OWN image with no env_file, no ports, no volumes, no depends_on, no key of any
kind in its environment, and nothing depth-related leaks onto api / cron / frontend. Each checker is also run
against a mutated copy of the file (the replays-compose style) so a checker that passes everything fails here.
C5: DEPTH_ROW_RULE is present and one of D.ROW_RULES (the day-one lever).
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest
import yaml

from orderflow import depth as D

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
BACKEND = ROOT / "backend"
DOCKERFILE = BACKEND / "Dockerfile.depth"
REQ_DEPTH = BACKEND / "requirements-depth.txt"
REQ_API = BACKEND / "requirements.txt"

FORBIDDEN_ENV = ("ALPACA", "MASSIVE", "MONGO", "SECRET", "KEY", "TOKEN")
DEPTH_ONLY_ENV_PREFIXES = ("DEPTH_PROVIDER", "DEPTH_IB_", "DEPTH_ROW_RULE")
# 2026-12-07 (🧱 Order Flow tab, WP-A): four -> five, depth_rank.py joins the image (the service imports it).
FIVE_FILES = ["orderflow/__init__.py", "orderflow/depth.py", "orderflow/depth_ibkr.py", "orderflow/depth_rank.py",
              "orderflow/depth_service.py"]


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


# ── checkers ───────────────────────────────────────────────────────────────────────────────────────────────────
def check_service_shape(doc: dict) -> None:
    assert "depth" in doc["services"]
    s = _svc(doc, "depth")
    assert s.get("image") == "cheetah-depth:latest", s.get("image")
    assert (s.get("build") or {}).get("dockerfile") == "Dockerfile.depth"
    assert (s.get("build") or {}).get("context") == "./backend"
    assert s.get("cpus") is not None and s.get("mem_limit") is not None


def check_no_side_doors(doc: dict) -> None:
    s = _svc(doc, "depth")
    for k in ("env_file", "ports", "volumes", "depends_on"):
        assert k not in s, k


def check_env_values(doc: dict) -> None:
    env = _env(_svc(doc, "depth"))
    assert env.get("DEPTH_PROVIDER") in D.PROVIDERS, env.get("DEPTH_PROVIDER")
    assert "DEPTH_ROW_RULE" in env
    assert env.get("DEPTH_ROW_RULE") in D.ROW_RULES, env.get("DEPTH_ROW_RULE")
    assert str(env.get("DEPTH_IB_PORT")) in (str(D.IB_PORT_LIVE), str(D.IB_PORT_PAPER)), env.get("DEPTH_IB_PORT")


def check_no_keys(doc: dict) -> None:
    for k in _env(_svc(doc, "depth")):
        up = str(k).upper()
        for bad in FORBIDDEN_ENV:
            assert bad not in up, (k, bad)


def check_others_clean(doc: dict) -> None:
    for name, svc in doc["services"].items():
        if name == "depth":
            continue
        svc = svc or {}
        for k in _env(svc):
            assert not any(str(k).startswith(p) for p in DEPTH_ONLY_ENV_PREFIXES), (name, k)
        assert "depth" not in _deps(svc), name


def check_no_users_literal(text: str) -> None:
    assert "/Users" not in text


# ── the real file ──────────────────────────────────────────────────────────────────────────────────────────────
def test_depth_service_shape():
    check_service_shape(_doc())


def test_no_env_file_ports_volumes_or_depends_on():
    check_no_side_doors(_doc())


def test_env_values_are_known():
    """C5: the row rule line is present and a known rule."""
    check_env_values(_doc())
    assert _env(_svc(_doc(), "depth"))["DEPTH_ROW_RULE"] == D.ROW_RULE_DEFAULT


def test_no_key_like_env_on_depth():
    check_no_keys(_doc())


def test_api_cron_frontend_carry_no_depth_env_and_do_not_depend_on_it():
    check_others_clean(_doc())


def test_no_absolute_users_path():
    check_no_users_literal(_text())


def test_existing_services_still_there():
    for name in ("mongo", "api", "cron", "frontend"):
        assert name in _doc()["services"]


def test_command_runs_the_service_module():
    assert _svc(_doc(), "depth")["command"] == ["python", "-m", "orderflow.depth_service"]


# ── NEGATIVES: each checker fails on a mutated document ───────────────────────────────────────────────────────
def _mut(fn) -> dict:
    doc = copy.deepcopy(_doc())
    fn(doc)
    return doc


@pytest.mark.parametrize("key,val", [("env_file", "./backend/.env"), ("ports", ["127.0.0.1:8010:8010"]),
                                     ("volumes", ["cheetah-scans:/root/.cheetah"]), ("depends_on", ["api"])])
def test_negative_side_door_is_caught(key, val):
    bad = _mut(lambda d: d["services"]["depth"].__setitem__(key, val))
    with pytest.raises(AssertionError):
        check_no_side_doors(bad)


def test_negative_unknown_provider_is_caught():
    bad = _mut(lambda d: d["services"]["depth"]["environment"].__setitem__("DEPTH_PROVIDER", "ibkrr"))
    with pytest.raises(AssertionError):
        check_env_values(bad)


def test_negative_missing_row_rule_is_caught():
    """C5: the lever must be in the file."""
    bad = _mut(lambda d: d["services"]["depth"]["environment"].pop("DEPTH_ROW_RULE"))
    with pytest.raises(AssertionError):
        check_env_values(bad)


def test_negative_unknown_row_rule_is_caught():
    """C5."""
    bad = _mut(lambda d: d["services"]["depth"]["environment"].__setitem__("DEPTH_ROW_RULE", "shfit"))
    with pytest.raises(AssertionError):
        check_env_values(bad)


def test_negative_bad_port_is_caught():
    bad = _mut(lambda d: d["services"]["depth"]["environment"].__setitem__("DEPTH_IB_PORT", "7497"))
    with pytest.raises(AssertionError):
        check_env_values(bad)


@pytest.mark.parametrize("k", ["ALPACA_API_KEY", "MASSIVE_KEY", "MONGO_URL", "SOME_SECRET", "AUTH_TOKEN", "X_KEY"])
def test_negative_key_like_env_is_caught(k):
    bad = _mut(lambda d: d["services"]["depth"]["environment"].__setitem__(k, "x"))
    with pytest.raises(AssertionError):
        check_no_keys(bad)


@pytest.mark.parametrize("svc", ["api", "cron", "frontend"])
@pytest.mark.parametrize("k", ["DEPTH_PROVIDER", "DEPTH_IB_PORT", "DEPTH_ROW_RULE"])
def test_negative_depth_env_on_another_service_is_caught(svc, k):
    def f(d):
        s = d["services"][svc]
        s.setdefault("environment", {})
        s["environment"][k] = "x"
    with pytest.raises(AssertionError):
        check_others_clean(_mut(f))


@pytest.mark.parametrize("svc", ["api", "cron", "frontend"])
def test_negative_depends_on_depth_is_caught(svc):
    def f(d):
        s = d["services"][svc]
        s["depends_on"] = list(_deps(s)) + ["depth"]
    with pytest.raises(AssertionError):
        check_others_clean(_mut(f))


def test_negative_wrong_image_and_dockerfile_are_caught():
    with pytest.raises(AssertionError):
        check_service_shape(_mut(lambda d: d["services"]["depth"].__setitem__("image", "cheetah-api:latest")))
    with pytest.raises(AssertionError):
        check_service_shape(_mut(lambda d: d["services"]["depth"]["build"].__setitem__("dockerfile", "Dockerfile")))
    with pytest.raises(AssertionError):
        check_service_shape(_mut(lambda d: d["services"]["depth"].pop("mem_limit")))
    with pytest.raises(AssertionError):
        check_service_shape(_mut(lambda d: d["services"].pop("depth")))


def test_negative_users_literal_is_caught():
    with pytest.raises(AssertionError):
        check_no_users_literal(_text().replace("context: ./backend\n      dockerfile: Dockerfile.depth",
                                               "context: /Users/x/backend\n      dockerfile: Dockerfile.depth"))


# ── image pins ─────────────────────────────────────────────────────────────────────────────────────────────────
def _copy_lines(text: str) -> list:
    return [ln.strip() for ln in text.splitlines() if ln.strip().upper().startswith("COPY ")]


def check_dockerfile(text: str) -> None:
    copies = _copy_lines(text)
    for c in copies:
        assert not re.match(r"^COPY\s+\.\s+\.", c, re.I), c
    src_copies = [c for c in copies if "orderflow/" in c]
    assert len(src_copies) == 1, src_copies
    parts = src_copies[0].split()[1:]
    assert parts[-1] == "./orderflow/", parts
    assert parts[:-1] == FIVE_FILES, parts
    assert [c for c in copies if "orderflow/" not in c] == ["COPY requirements-depth.txt ."]
    assert re.search(r"^EXPOSE\s+%d\s*$" % D.SERVICE_PORT, text, re.M)
    assert "orderflow.depth_service" in text


def _pins(path: Path) -> dict:
    out = {}
    for ln in path.read_text().splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#") or "==" not in ln:
            continue
        name, ver = ln.split("==", 1)
        out[name.strip().lower()] = ver.strip()
    return out


def test_dockerfile_copies_exactly_the_five_files():
    check_dockerfile(DOCKERFILE.read_text())


def test_dockerfile_is_python_311_slim_without_uvloop():
    text = DOCKERFILE.read_text()
    assert "FROM python:3.11-slim" in text
    assert "uvloop" not in text


def test_negative_copy_all_is_caught():
    with pytest.raises(AssertionError):
        check_dockerfile(DOCKERFILE.read_text() + "\nCOPY . .\n")


def test_negative_a_sixth_file_is_caught():
    text = DOCKERFILE.read_text().replace("orderflow/depth_service.py ./orderflow/",
                                          "orderflow/depth_service.py orderflow/tape.py ./orderflow/")
    with pytest.raises(AssertionError):
        check_dockerfile(text)


def test_negative_the_old_four_file_line_is_caught():
    """2026-12-07: the service imports depth_rank, so an image without it would not start."""
    text = DOCKERFILE.read_text().replace("orderflow/depth_rank.py ", "")
    with pytest.raises(AssertionError):
        check_dockerfile(text)


def test_every_orderflow_import_of_the_service_is_in_the_image():
    """The service and the rank module import only image files (a missing COPY = a dead container)."""
    import ast
    for rel in ("orderflow/depth_service.py", "orderflow/depth_rank.py"):
        tree = ast.parse((BACKEND / rel).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "orderflow":
                for a in node.names:
                    assert f"orderflow/{a.name}.py" in FIVE_FILES, (rel, a.name)


def test_negative_wrong_expose_is_caught():
    with pytest.raises(AssertionError):
        check_dockerfile(DOCKERFILE.read_text().replace("EXPOSE %d" % D.SERVICE_PORT, "EXPOSE 8000"))


def test_requirements_depth_pins_equal_the_api_pins():
    depth = _pins(REQ_DEPTH)
    api = _pins(REQ_API)
    assert set(depth) == {"fastapi", "uvicorn", "ib_async"}, depth
    assert depth["fastapi"] == api["fastapi"]
    assert depth["uvicorn"] == api["uvicorn[standard]"]
    assert depth["ib_async"] == "2.1.0"
    assert "[standard]" not in REQ_DEPTH.read_text()


def test_negative_api_requirements_name_no_ib_library():
    text = REQ_API.read_text().lower()
    assert "ib_async" not in text and "ib_insync" not in text and "ib-async" not in text and "ib-insync" not in text
