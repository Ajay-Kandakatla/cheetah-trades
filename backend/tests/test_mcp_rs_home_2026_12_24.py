"""🔌 Read-only MCP — an unwritable HOME (BUILD SPEC mcp 2026-12-24 §4.2 `ensure_writable_home`, §4.8, C1).

`sepa/prices.py:49-50` mkdirs `~/.cheetah/prices` at import, reached by gajjala/tab.py → … → gajjala/scanner.py:20.
In the read-only container that would fault every board tool. Hermetic child processes: HOME = a dir chmod 0o500.
Positive: after ensure_writable_home() the three builder modules import and the read-only dir stays empty. Trap pin:
without it they raise OSError (skips — never fails — once the upstream mkdir is gone). Inventory: what the import
created under the fallback HOME (report only).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
IMPORTS = "import chart_maps.gajjala.tab, chart_maps.luk.tab, chart_maps.gajjala.scanner"


def _child(code: str, home: Path) -> subprocess.CompletedProcess:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1",
           "MONGO_URL": "mongodb://mongo.disabled-in-tests.invalid:27017", "MONGO_DB": "cheetah_test_should_never_exist",
           "LUK_ENABLED": "0", "GAJJALA_BAR_CLOSE_MODE": "off"}
    return subprocess.run([sys.executable, "-B", "-c", code], cwd=str(BACKEND), env=env, capture_output=True,
                          text=True, timeout=240)


@pytest.fixture
def ro_home(tmp_path):
    home = tmp_path / "ro_home"
    home.mkdir()
    home.chmod(0o500)
    try:
        yield home
    finally:
        home.chmod(0o700)


def test_ensure_writable_home_lets_the_builders_import_and_writes_nothing_under_the_ro_home(ro_home, capsys):
    code = ("import json, os\nfrom mcp_rs import db\nnew = db.ensure_writable_home()\n" + IMPORTS + "\n"
            "made = sorted(os.path.relpath(os.path.join(r, n), new) for r, ds, fs in os.walk(new) for n in ds + fs)\n"
            "print(json.dumps({'new_home': bool(new), 'home_is_new': os.environ['HOME'] == new, 'made': made}))")
    if os.access(str(ro_home), os.W_OK):
        pytest.skip("this user can write a 0o500 dir (root?) — the case cannot be built here")
    r = _child(code, ro_home)
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["new_home"] is True and out["home_is_new"] is True
    assert list(ro_home.iterdir()) == []
    assert "home_not_writable fallback=tmp" in r.stderr and str(ro_home) not in r.stderr
    with capsys.disabled():
        sys.stderr.write(f"\n[mcp_rs inventory] created under the fallback HOME: {out['made']}\n")


def test_TRAP_PIN_without_the_fallback_the_builders_fail_to_import(ro_home):
    if os.access(str(ro_home), os.W_OK):
        pytest.skip("this user can write a 0o500 dir (root?) — the case cannot be built here")
    r = _child(IMPORTS, ro_home)
    if r.returncode == 0:
        pytest.skip("trap removed upstream")
    assert "OSError" in r.stderr or "PermissionError" in r.stderr or "Read-only file system" in r.stderr


def test_NEGATIVE_a_writable_home_is_left_alone(tmp_path):
    home = tmp_path / "rw_home"
    home.mkdir()
    r = _child("import os\nfrom mcp_rs import db\nprint(db.ensure_writable_home(), os.environ['HOME'])", home)
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.strip().splitlines()[-1] == f"None {home}"
    assert "home_not_writable" not in r.stderr


def test_NEGATIVE_a_missing_home_also_falls_back(tmp_path):
    home = tmp_path / "does_not_exist"
    r = _child("import os\nfrom mcp_rs import db\nnew = db.ensure_writable_home()\nprint(new is not None, "
               "os.environ['HOME'] == new, os.path.isdir(new))", home)
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.strip().splitlines()[-1] == "True True True"
    assert not home.exists()
