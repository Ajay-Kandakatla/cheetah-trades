"""SEPA Short Term must not move anything live (spec sepa_short_term v2.1 §5.4 #1–3, WP-1). Written FIRST.

#1  Golden outputs of the live detectors on the frozen 2026-12-24 bars, recorded from the base commit before any
    edit of this build: `trend_template.evaluate`, `vcp.detect`, `power_play.detect`, `sepa.cheat.detect`,
    `setups.cheat._detect_cheat_variant`, `high_tight_flag._detect_htf`, `scanner._determine_setup` and
    `scanner._is_buyable`. The test recomputes them and compares BYTES of the canonical JSON.
#2  `git diff --name-only 35ff3adb 74961ad1` holds none of the protected live files (strict 8/8 scanner and its
    inputs, the live setup tabs, trading, push, chart_maps, supply_demand, crontab). The branch base, not
    origin/main: the MCP commit under it already touches `backend/chart_maps/`. Capped (2026-12-24 refix) at the
    last SEPA Short Term commit, so later work on other branches (e.g. `trading/pounce/`, `chart_maps/entry_feed/`)
    neither turns it red nor hides inside it; it checks exactly the SEPA Short Term build and stays meaningful.
#3  Nothing under trading/, push/, setups/, chart_maps/ or sepa/scanner.py imports `sepa.short_term`.

Re-record ONLY on the base commit, never to make a red test green:
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m tests.test_sst_live_unchanged --record
"""
from __future__ import annotations

import ast
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests import _sst_fixtures as FX

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
GOLDEN = FX.FIXTURE_DIR / "live_golden.json"
BASE_COMMIT = "35ff3adb"
SST_LAST_COMMIT = "74961ad1"  # last commit of the SEPA Short Term build (feat/sepa-short-term-2026-12-24 tip)
SST_PACKAGE = "backend/sepa/short_term/"

PROTECTED_FILES = tuple(f"backend/sepa/{m}.py" for m in (
    "scanner", "trend_template", "vcp", "power_play", "cheat", "stage", "stage_turn", "rs_rank", "adr", "volume",
    "market_regime", "prices")) + ("backend/crontab",)
PROTECTED_DIRS = ("backend/setups/", "backend/trading/", "backend/push/", "backend/chart_maps/",
                  "backend/supply_demand/")
NO_IMPORT_DIRS = ("trading", "push", "setups", "chart_maps")
NO_IMPORT_FILES = ("sepa/scanner.py",)


# ── #1 golden outputs ───────────────────────────────────────────────────────────────────────────────────────────
def _canon(x):
    """JSON-safe, order-stable copy: numpy → python, NaN/inf → tagged strings, tuples → lists, timestamps → ISO."""
    import numpy as np
    import pandas as pd
    if isinstance(x, dict):
        return {str(k): _canon(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0]))}
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        f = float(x)
        return f if math.isfinite(f) else f"__{f}__"
    if isinstance(x, (pd.Timestamp,)):
        return x.isoformat()
    if hasattr(x, "isoformat"):
        return x.isoformat()
    if hasattr(x, "to_dict"):
        return _canon(x.to_dict())
    if isinstance(x, np.ndarray):
        return _canon(x.tolist())
    return x


def _dumps(obj) -> str:
    return json.dumps(_canon(obj), sort_keys=True, separators=(",", ":"), allow_nan=False)


def _no_network(monkeypatch):
    import socket

    def _refuse(*_a, **_k):
        raise RuntimeError("network refused in test_sst_live_unchanged")
    monkeypatch.setattr(socket.socket, "connect", _refuse, raising=True)


def compute_live() -> dict:
    """{SYM: {fn: output}} — every live detector named in spec §5.4 #1, on the frozen frame of each name."""
    from sepa import (adr, base_count, cheat as sepa_cheat, power_play, prices, scanner, sell_signals, stage,
                      trend_template, vcp, volume)
    from setups import cheat as setups_cheat, high_tight_flag
    rows = FX.scan_rows()
    rows.update({k: {"rs": FX.SYNTHETIC_RS} for k in FX.SYNTHETIC})
    frames = {s: FX.frame(s) for s in FX.names()}
    frames.update({k: build() for k, build in FX.SYNTHETIC.items()})
    real_load = prices.load_prices
    prices.load_prices = lambda symbol, *a, **k: frames[str(symbol).upper()].copy()
    try:
        out = {}
        for sym, df in frames.items():
            o = {}
            tr = trend_template.evaluate(sym, df)
            o["trend_template.evaluate"] = None if tr is None else tr.to_dict()
            v = vcp.detect(df)
            p = power_play.detect(df)
            o["vcp.detect"] = v
            o["power_play.detect"] = p
            vol = volume.analyze(df)
            stg = stage.classify(df, vol=vol)
            bc = base_count.count_bases(df)
            liq = adr.liquidity_check(df)
            last_px = float(df["close"].iloc[-1])
            es, base_mult, risk_mult, risk_pct = scanner._determine_setup(v, p, vol, last_px)
            o["scanner._determine_setup"] = [es, base_mult, risk_mult, risk_pct]
            buyable = None
            if tr is not None:
                rs = (rows.get(sym) or {}).get("rs")
                tr.checks["rs_rank_at_least_70"] = bool(rs and rs >= 70)
                tr.pass_all = all(tr.checks.values())
                tr.passed = sum(1 for x in tr.checks.values() if x)
                mvp_info, mvp_exh, _read = scanner._mvp_context(df, bc, sell_signals.evaluate(df))
                dist, _why, _climax = scanner._distribution_context(df, bc)
                buyable = scanner._is_buyable(tr, stg, bc, liq, vol, es, last_px, mvp=mvp_info,
                                              exhaustion=mvp_exh, distribution=dist)
            o["scanner._is_buyable"] = buyable
            row = {"trend": None if tr is None else tr.to_dict(), "volume": vol, "vcp": v or {},
                   "is_candidate": bool(tr is not None and tr.pass_all), "is_buyable": bool(buyable)}
            o["sepa.cheat.detect"] = sepa_cheat.detect(row)
            o["setups.cheat._detect_cheat_variant"] = {w: setups_cheat._detect_cheat_variant(sym, w)
                                                        for w in ("low", "mid", "high")}
            o["high_tight_flag._detect_htf"] = high_tight_flag._detect_htf(sym)
            out[sym] = o
        return out
    finally:
        prices.load_prices = real_load


def _record() -> None:
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "backend/sepa", "backend/setups"], cwd=REPO,
                           capture_output=True, text=True).stdout.strip()
    payload = {"recorded_on": head, "worktree_clean_for_live_dirs": not dirty, "outputs": compute_live()}
    GOLDEN.write_text(_dumps(payload) + "\n")
    print(f"recorded {GOLDEN} at {head}")


@pytest.fixture(scope="module")
def golden() -> dict:
    if not GOLDEN.exists():
        pytest.fail(f"{GOLDEN} missing: record it on the base commit, never on this branch's edits")
    return json.loads(GOLDEN.read_text())


def test_golden_was_recorded_on_the_base_commit(golden):
    assert golden["recorded_on"].startswith(BASE_COMMIT)
    assert golden["worktree_clean_for_live_dirs"] is True


def test_live_detectors_byte_identical_on_frozen_bars(golden, monkeypatch):
    _no_network(monkeypatch)
    now = json.loads(_dumps(compute_live()))
    want = golden["outputs"]
    assert sorted(now) == sorted(want) == sorted(FX.names() + list(FX.SYNTHETIC))
    diffs = [(s, fn) for s in want for fn in want[s]
             if json.dumps(now[s].get(fn), sort_keys=True) != json.dumps(want[s][fn], sort_keys=True)]
    assert not diffs, f"live detector output moved: {diffs[:10]}"
    assert _dumps(now) == _dumps(want)


def test_golden_is_not_vacuous(golden):
    """The pin must cover real answers, not a page of Nones: some names have a VCP base, some a power play, some a
    setup, and every name has a template read."""
    out = golden["outputs"]
    assert all(out[s]["trend_template.evaluate"] is not None for s in out)
    assert any((out[s]["vcp.detect"] or {}).get("has_base") for s in out)
    assert any((out[s]["power_play.detect"] or {}).get("is_power_play") for s in out)
    assert any(out[s]["scanner._determine_setup"][0] for s in out)
    assert {type(out[s]["scanner._is_buyable"]) for s in out} == {bool}
    assert out["SYN_BRK"]["scanner._is_buyable"] is True
    assert out["SYN_HTF"]["high_tight_flag._detect_htf"]["meta"]["flag_length"] > 0
    assert any(any(out[s]["setups.cheat._detect_cheat_variant"].values()) for s in out)


def test_byte_compare_catches_a_one_ulp_change(golden):
    """Negative: the comparison is on bytes, so the smallest change in one number fails it."""
    out = json.loads(json.dumps(golden["outputs"]))
    sym = next(s for s in out if (out[s]["vcp.detect"] or {}).get("has_base"))
    v = out[sym]["vcp.detect"]
    k = next(k for k, x in v.items() if isinstance(x, float))
    v[k] = math.nextafter(v[k], math.inf)
    assert _dumps(out) != _dumps(golden["outputs"])


# ── #2 protected files unchanged against the branch base ───────────────────────────────────────────────────────
def _git(*args):
    if shutil.which("git") is None or not (REPO / ".git").exists():
        pytest.skip("no git checkout here (container / tarball) — #2 runs in the worktree")
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"git {' '.join(args)} failed: {r.stderr.strip()[:200]}")
    return r.stdout


def _changed_between(a: str, b: str) -> list:
    """Files changed from commit `a` to commit `b`. Two commits, never the working tree: what lands after `b` on
    any branch is outside the SEPA Short Term build and is not this test's business."""
    return sorted(set(_git("diff", "--name-only", a, b).split()))


def _changed_in_sst_build() -> list:
    return _changed_between(BASE_COMMIT, SST_LAST_COMMIT)


def _protected_hits(paths) -> list:
    return [p for p in paths if p in PROTECTED_FILES or any(p.startswith(d) for d in PROTECTED_DIRS)]


def test_no_protected_live_file_changed_since_branch_base():
    hits = _protected_hits(_changed_in_sst_build())
    assert not hits, f"protected live files changed in {BASE_COMMIT}..{SST_LAST_COMMIT}: {hits}"


def test_sst_range_is_the_real_build_not_empty():
    """Negative: a cap equal to the base, or a cap off the base's line, would pass vacuously. The cap descends from
    the base and the range carries the SEPA Short Term package itself."""
    _git("merge-base", "--is-ancestor", BASE_COMMIT, SST_LAST_COMMIT)
    assert _git("rev-parse", BASE_COMMIT).strip() != _git("rev-parse", SST_LAST_COMMIT).strip()
    changed = _changed_in_sst_build()
    assert any(p.startswith(SST_PACKAGE) for p in changed), changed[:20]
    assert "backend/tests/test_sst_live_unchanged.py" in changed


def test_range_diff_catches_a_protected_change():
    """Negative: the range diff + matcher really go red on a range that touched a protected dir. The MCP commit
    under the base edits `backend/chart_maps/` (module docstring #2)."""
    hits = _protected_hits(_changed_between(f"{BASE_COMMIT}~1", BASE_COMMIT))
    assert any(h.startswith("backend/chart_maps/") for h in hits), hits


def test_range_diff_ignores_the_working_tree(monkeypatch):
    """Negative: the check reads two commits only. The old one added `ls-files --others` and a bare `diff <base>`
    (working tree), so every later slice's new or edited file under a protected dir turned it red for good."""
    calls = []

    def fake_git(*args):
        calls.append(args)
        if args[0] == "ls-files":
            return "backend/trading/pounce/new.py\n"
        if args == ("diff", "--name-only", BASE_COMMIT):
            return "backend/chart_maps/entry_feed/x.py\n"
        return "backend/sepa/short_term/rules.py\n"
    monkeypatch.setattr(sys.modules[__name__], "_git", fake_git)
    assert _protected_hits(_changed_in_sst_build()) == []
    assert calls == [("diff", "--name-only", BASE_COMMIT, SST_LAST_COMMIT)]


def test_protected_matcher_catches_each_kind():
    """Negative: the matcher really flags a file, a directory member and the crontab."""
    assert _protected_hits(["backend/sepa/scanner.py", "backend/setups/cheat.py", "backend/crontab",
                            "backend/trading/auto_entry.py", "backend/sepa/short_term/rules.py",
                            "backend/sepa/broken_trend.py"]) == [
        "backend/sepa/scanner.py", "backend/setups/cheat.py", "backend/crontab", "backend/trading/auto_entry.py"]


# ── #3 no live module imports the new package ──────────────────────────────────────────────────────────────────
def _imports_short_term(src: str) -> bool:
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.name == "sepa.short_term" or a.name.startswith("sepa.short_term.") for a in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod == "sepa.short_term" or mod.startswith("sepa.short_term."):
                return True
            if mod == "sepa" and any(a.name == "short_term" for a in node.names):
                return True
            if node.level and (mod == "short_term" or mod.startswith("short_term.")):
                return True
            if node.level and not mod and any(a.name == "short_term" for a in node.names):
                return True
    return "sepa.short_term" in src and "importlib" in src


def _live_sources():
    for d in NO_IMPORT_DIRS:
        yield from sorted((BACKEND / d).rglob("*.py"))
    for f in NO_IMPORT_FILES:
        yield BACKEND / f


def test_no_live_module_imports_sepa_short_term():
    files = list(_live_sources())
    assert len(files) > 50
    bad = [str(p.relative_to(BACKEND)) for p in files if _imports_short_term(p.read_text(errors="replace"))]
    assert not bad, f"live modules import sepa.short_term: {bad}"


@pytest.mark.parametrize("src", [
    "import sepa.short_term\n",
    "from sepa.short_term import rules\n",
    "from sepa.short_term.rules import param\n",
    "from sepa import short_term\n",
    "from .short_term import bars\n",
    "from . import short_term\n",
    "import importlib\nimportlib.import_module('sepa.short_term.build')\n",
])
def test_import_scan_catches_every_form(src):
    """Negative: each import form is caught."""
    assert _imports_short_term(src)


def test_import_scan_ignores_neighbours():
    assert not _imports_short_term("from sepa import scanner, vcp\nimport sepa.short_interest\n")


if __name__ == "__main__":
    if "--record" in sys.argv:
        _record()
    else:
        print(__doc__)
