"""scripts/stockfessor_float_split.py — the study's primary trades split by the float on file (spec sf_float rev 2 §3.6,
WP-D). Fixtures only: no Mongo, no network. NOT point-in-time — nothing here is a result in the filter's favour."""
from __future__ import annotations

import ast
import hashlib
import inspect
import json
from pathlib import Path

import pytest

from chart_maps.stockfessor import rules as SFR
from scripts import stockfessor_float_split as SFS

FIX = Path(__file__).resolve().parent / "fixtures" / "stockfessor"
ARMS_PATH = FIX / "float_split_arms_primary_2026_12_14.json"
CACHE_PATH = FIX / "float_split_cache_rows_2026_12_14.json"
ARMS_SHA = "8871aa1e998b1efbcf12567ebededebde30d330117b7e3d7b68981601359adf4"
CACHE_SHA = "3f3360084c7653d79c1b396ca8299ff8c739e7f9d454ead1e93361668272896b"

CAP = SFR.SF_FLOAT_MAX


def _load():
    return json.loads(ARMS_PATH.read_text()), json.loads(CACHE_PATH.read_text())


@pytest.fixture(scope="module")
def measured():
    arms, cache = _load()
    return {r: SFS.measure(arms, cache, rule=r) for r in SFS.RULES}


# 1 ─ bucket grid
def test_bucket_grid(monkeypatch):
    r0, r1 = SFS.RULES
    for rule in SFS.RULES:
        assert SFS.bucket({"float_shares": CAP - 1}, rule=rule) == "under"
        assert SFS.bucket({"float_shares": CAP}, rule=rule) == "over"
        assert SFS.bucket({"float_shares": CAP + 1, "shares_outstanding": CAP * 3}, rule=rule) == "over"
        assert SFS.bucket({"shares_outstanding": CAP - 1}, rule=rule) == "under"
        assert SFS.bucket({"float_shares": None, "shares_outstanding": CAP - 1}, rule=rule) == "under"
        # NEG suspect: float > shares out → unknown, even when both are under the cap
        assert SFS.bucket({"float_shares": 5_000_000, "shares_outstanding": 4_000_000}, rule=rule) == "unknown"
        assert SFS.bucket({"float_shares": CAP * 2, "shares_outstanding": CAP}, rule=rule) == "unknown"
        # NEG no row / both None / zero / junk → unknown
        for row in (None, {}, {"float_shares": None, "shares_outstanding": None},
                    {"float_shares": 0, "shares_outstanding": 0}, {"float_shares": -5, "shares_outstanding": -5},
                    {"float_shares": True, "shares_outstanding": True}, {"float_shares": "9", "shares_outstanding": "9"},
                    {"float_shares": float("nan"), "shares_outstanding": float("inf")}):
            assert SFS.bucket(row, rule=rule) == "unknown", row
    # NEG shares out only, at or over the cap: unknown under RULES[0], over under RULES[1]
    for so in (CAP, CAP + 1, CAP * 5):
        assert SFS.bucket({"shares_outstanding": so}, rule=r0) == "unknown"
        assert SFS.bucket({"float_shares": 0, "shares_outstanding": so}, rule=r0) == "unknown"
        assert SFS.bucket({"shares_outstanding": so}, rule=r1) == "over"
    assert SFS.bucket({"shares_outstanding": CAP}) == "unknown"          # the default rule is RULES[0]
    with pytest.raises(ValueError):
        SFS.bucket({"float_shares": 1}, rule="float_or_whatever")
    # the boundary follows SFR.SF_FLOAT_MAX, read at call time
    monkeypatch.setattr(SFR, "SF_FLOAT_MAX", 10_000_000)
    assert SFS.bucket({"float_shares": 15_000_000}) == "over"
    assert SFS.bucket({"float_shares": 9_999_999}) == "under"
    assert SFS.bucket({"shares_outstanding": 15_000_000}, rule=r0) == "unknown"
    assert SFS.bucket({"shares_outstanding": 15_000_000}, rule=r1) == "over"


# 2 ─ the filed inputs give the filed numbers
EXPECTED = {
    "float_only_over": {"under": (64, 0.04, -0.18, 0.16, 0.48), "over": (31, 0.93, 0.09, 0.00, 0.52),
                        "unknown": (19, -1.35, -0.51, 0.21, 0.32)},
    "shares_out_counts": {"under": (64, 0.04, -0.18, 0.16, 0.48), "over": (33, 1.08, 0.13, 0.00, 0.55),
                          "unknown": (17, -1.91, -0.83, 0.24, 0.24)},
}
EXPECTED_DIFF = {"float_only_over": -0.89, "shares_out_counts": -1.04}


def test_filed_inputs_give_filed_numbers(measured):
    assert hashlib.sha256(ARMS_PATH.read_bytes()).hexdigest() == ARMS_SHA
    assert hashlib.sha256(CACHE_PATH.read_bytes()).hexdigest() == CACHE_SHA
    assert SFS.DEFAULT_ARMS == ARMS_PATH and SFS.DEFAULT_CACHE == CACHE_PATH
    for rule, per in EXPECTED.items():
        a = measured[rule]["split"]["A"]
        assert sum(a[b]["n"] for b in SFS.BUCKETS) == 114 == a["all"]["n"]
        for b, (n, mean, med, stop, win) in per.items():
            s = a[b]
            assert s["n"] == n, (rule, b)
            assert round(s["mean"], 2) == mean, (rule, b)
            assert round(s["median"], 2) == med, (rule, b)
            assert round(s["stop"], 2) == stop, (rule, b)
            assert round(s["win"], 2) == win, (rule, b)
        assert round(measured[rule]["diff"], 2) == EXPECTED_DIFF[rule]
        assert (measured[rule]["n_old"], measured[rule]["n_rows"]) == (90, 124)
    # the --ttl-days default equals the shares_cache TTL the live reader uses
    from sepa import volume_movers as VM
    assert SFS.TTL_DAYS * 86400 == VM._SHARES_TTL_SEC


# 3 ─ CI brackets the point estimate and straddles 0; placebo p > 0.05 — for both rules
def test_ci_straddles_zero_and_placebo_not_small(measured):
    for rule in SFS.RULES:
        m = measured[rule]
        lo, hi = m["ci"]
        assert lo < m["diff"] < hi, rule
        assert lo < 0 < hi, rule                     # NEG: no read in the filter's favour (or against it)
        assert m["p"] > 0.05, rule
    assert round(measured["float_only_over"]["p"], 2) == 0.43
    assert round(measured["shares_out_counts"]["p"], 2) == 0.35
    # same seed → same draws; another seed moves the CI (the seed is really used)
    arms, cache = _load()
    g = SFS.groups(arms["A"], cache["rows"], rule=SFS.RULES[0])
    assert SFS.boot_diff(g["under"], g["over"], draws=500) == SFS.boot_diff(g["under"], g["over"], draws=500)
    assert SFS.boot_diff(g["under"], g["over"], draws=500) != SFS.boot_diff(g["under"], g["over"], draws=500, seed=7)


# 4 ─ the printout says NOT point-in-time and no verdict word; the source types no cap and imports no store / network
def test_printout_and_source(measured, capsys):
    for rule in SFS.RULES:
        text = SFS.render(measured[rule])
        assert SFS.NOT_PIT in text
        assert ("NOT point-in-time — the float is the figure on file on the read date (lookahead in the float). "
                "A sensitivity, no verdict.") in text
        assert "Rows older than 7 days at the read: 90 of 124." in text
        for word in ("EDGE", "WINS", "works"):
            assert word.lower() not in text.lower(), word
    assert SFS.main([]) == 0
    out = capsys.readouterr().out
    assert out.count(SFS.NOT_PIT) == len(SFS.RULES)
    for word in ("edge", "wins", "works"):
        assert word not in out.lower()
    src = inspect.getsource(SFS)
    assert "20_000_000" not in src and "20000000" not in src and "20M" not in src
    assert "SFR.SF_FLOAT_MAX" in src
    mods = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
            mods |= {f"{node.module}.{a.name}" for a in node.names}
    for banned in ("pymongo", "requests", "httpx", "urllib.request", "socket"):
        assert not any(m == banned or m.startswith(banned + ".") for m in mods), banned
    for banned in ("run", "facts", "store"):
        assert f"chart_maps.stockfessor.{banned}" not in mods, banned
    assert {m.split(".")[0] for m in mods} <= {"__future__", "argparse", "json", "math", "random", "statistics", "sys",
                                                "pathlib", "typing", "chart_maps"}


# 5 ─ main() writes nothing without --out, and exactly that file with it
def test_main_writes_only_out(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    before = {p.name: p.stat().st_mtime_ns for p in FIX.iterdir()}
    assert SFS.main(["--draws", "200"]) == 0
    assert list(tmp_path.iterdir()) == []
    assert {p.name: p.stat().st_mtime_ns for p in FIX.iterdir()} == before
    printed = capsys.readouterr().out
    out = tmp_path / "sub_split.md"
    assert SFS.main(["--draws", "200", "--rule", SFS.RULES[1], "--out", str(out)]) == 0
    assert [p.name for p in tmp_path.iterdir()] == ["sub_split.md"]
    text = out.read_text()
    assert text == capsys.readouterr().out
    assert SFS.RULES[1] in text and f"`{SFS.RULES[0]}`" not in text
    assert f"`{SFS.RULES[0]}`" in printed and f"`{SFS.RULES[1]}`" in printed
    with pytest.raises(SystemExit):
        SFS.main(["--rule", "float_or_whatever"])
