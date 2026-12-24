"""🆕 New Stage 2 — sepa/stage_turn.py, its scanner wiring and its probe (2026-12-18).

Ajay 2026-12-18: "Can you do a filter for me in SEPA, recently moved from S3 to S2
or S1 to S2 or S4 to S2.. In what ever way but new one. I wanna see recent turned
ones.."

Hermetic. Sequence logic: `stage_turn.stage_as_of` monkeypatched with a scripted
list (index k = sessions before the last bar; k = 0 is the scan's own Stage 2).
Real-frame tests reuse the archetype builders of tests/test_stage_classifier.py.
NEGATIVE cases carry NEG in their name.
"""
from __future__ import annotations

import ast
import importlib.util
import inspect
import json
import math
import os
import random
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sepa import stage, volume  # noqa: E402
from sepa import scanner as sc  # noqa: E402
from sepa import stage_turn as ST  # noqa: E402
from tests.test_stage_classifier import (  # noqa: E402
    STAGE1_BASE, STAGE2, STAGE3_FLAT_TOP, STAGE4, _series,
)

SCANNER_SRC = (BACKEND / "sepa" / "scanner.py").read_text()
MAIN_SRC = (BACKEND / "main.py").read_text()
PROBE_PATH = BACKEND / "scripts" / "stage_turn_probe.py"
W = ST.NEW_STAGE2_WINDOW_SESSIONS
M = ST.NEW_STAGE2_MIN_SESSIONS_OUT
S2 = {"stage": 2, "label": "Advancing"}


def _load_probe():
    spec = importlib.util.spec_from_file_location("stage_turn_probe_under_test", PROBE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PROBE = _load_probe()


# ---------------------------------------------------------------------------
# builders
# ---------------------------------------------------------------------------
def _dates_frame(n=60, end="2026-12-18", hour=None, tz=None):
    idx = pd.bdate_range(end=end, periods=n)
    if hour is not None:
        idx = idx + pd.Timedelta(hours=hour)
    if tz:
        idx = idx.tz_localize(tz)
    return pd.DataFrame({"close": np.ones(n)}, index=idx)


def _norm(x):
    if x is None or isinstance(x, tuple):
        return x
    return (int(x), False)


def _script(stages):
    """k = 1.. reads from a list (index 0 = k 1); past the end -> unknown."""
    seq = [_norm(x) for x in stages]
    calls = []

    def fake(df, k):
        calls.append(k)
        return seq[k - 1] if 1 <= k <= len(seq) else None
    fake.calls = calls
    return fake


def run(monkeypatch, stages, df=None, stg=S2, **kw):
    fake = _script(stages)
    monkeypatch.setattr(ST, "stage_as_of", fake)
    out = ST.walk(_dates_frame() if df is None else df, stg, **kw)
    return out, fake.calls


def _frame(close, end="2026-12-18"):
    c = np.asarray(close, dtype=float)
    idx = pd.bdate_range(end=end, periods=len(c))
    vol = np.where(np.diff(np.r_[c[0], c]) >= 0, 2_000_000, 1_000_000).astype(float)
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": vol},
                        index=idx)


# A real turn on real bars: a rising stack, a pullback under the 50-day (Stage 3),
# then a rally back over it (Stage 2) — verified: new, from Stage 3, 5 sessions back.
REAL_NEW = _frame(_series([(250, 50, 150), (20, 150, 135), (8, 135, 175)]))
# A long-standing rising stack: Stage 2 on every read.
REAL_OLD = _frame(_series([(150, 50, 150), (150, 150, 260)]))


def _check_invariants(t, window=W, min_out=M):
    assert set(t) == {"from_stage", "entered_date", "sessions_ago", "back_in_sessions_ago",
                      "back_in_date", "as_of", "path", "from_volume_only", "stage2_sessions"}
    assert 0 <= t["back_in_sessions_ago"] <= t["sessions_ago"] <= window
    assert t["entered_date"] <= t["back_in_date"] <= t["as_of"]
    assert (t["back_in_sessions_ago"] < t["sessions_ago"]) == (t["stage2_sessions"] < t["sessions_ago"] + 1)
    p = t["path"]
    assert p and all(x in (1, 3, 4) for x in p)
    assert all(a != b for a, b in zip(p, p[1:]))
    assert p[-1] == t["from_stage"]
    assert 1 <= len(p) <= min_out
    assert 1 <= t["stage2_sessions"] <= t["sessions_ago"] + 1


# ---------------------------------------------------------------------------
# POSITIVE — the walk
# ---------------------------------------------------------------------------
def test_s1_to_s2_three_sessions_ago_every_key(monkeypatch):
    df = _dates_frame()
    days = [str(d.date()) for d in df.index]
    (status, t), _ = run(monkeypatch, [2, 2, 2] + [1] * M, df=df)
    assert status == "new"
    assert t == {
        "from_stage": 1, "entered_date": days[-4], "sessions_ago": 3,
        "back_in_sessions_ago": 3, "back_in_date": days[-4], "as_of": days[-1],
        "path": [1], "from_volume_only": False, "stage2_sessions": 4,
    }
    assert t["back_in_date"] == t["entered_date"]
    _check_invariants(t)


@pytest.mark.parametrize("frm", [3, 4])
def test_from_stage_3_and_4(monkeypatch, frm):
    (status, t), _ = run(monkeypatch, [2] + [frm] * M)
    assert status == "new" and t["from_stage"] == frm and t["path"] == [frm]
    _check_invariants(t)


def test_path_4_then_1(monkeypatch):
    # look-behind oldest -> newest: 4,4,4,4,4,1,1,1,1,1 (k = 1 is the newest)
    (status, t), _ = run(monkeypatch, [1] * 5 + [4] * 5)
    assert status == "new" and t["path"] == [4, 1] and t["from_stage"] == 1


def test_path_asst_shape_eight_items(monkeypatch):
    oldest_to_newest = [3, 3, 1, 3, 1, 3, 1, 3, 1, 1]
    (status, t), _ = run(monkeypatch, list(reversed(oldest_to_newest)))
    assert status == "new"
    assert t["path"] == [3, 1, 3, 1, 3, 1, 3, 1]
    assert t["from_stage"] == 1 and len(t["path"]) == 8 <= M
    _check_invariants(t)


def test_turn_on_the_last_bar(monkeypatch):
    (status, t), _ = run(monkeypatch, [3] * M)
    assert status == "new" and t["sessions_ago"] == 0 and t["back_in_sessions_ago"] == 0
    assert t["entered_date"] == t["as_of"] and t["stage2_sessions"] == 1


def test_window_edge_in(monkeypatch):
    (status, t), _ = run(monkeypatch, [2] * W + [1] * M)
    assert status == "new" and t["sessions_ago"] == W


def test_gap_exactly_min_out_is_new(monkeypatch):
    (status, t), _ = run(monkeypatch, [2, 2] + [3] * M + [2] * 20)
    assert status == "new" and t["sessions_ago"] == 2


def test_came_back_dates_the_first_turn_and_shows_the_return(monkeypatch):
    df = _dates_frame()
    # k: 1,2 out; 3,4,5 Stage 2; 6..15 out
    (status, t), _ = run(monkeypatch, [3, 3, 2, 2, 2] + [1] * M, df=df)
    assert status == "new"
    assert t["sessions_ago"] == 5
    assert t["back_in_sessions_ago"] == 0                    # NEG: the MOST RECENT turn, never 5
    assert t["back_in_sessions_ago"] != 5
    assert t["back_in_date"] == t["as_of"] == str(df.index[-1].date())
    assert t["stage2_sessions"] == 4
    _check_invariants(t)


def test_one_session_dip_after_the_turn(monkeypatch):
    # Stage 2 at k = 0, 1, 3, 4, 5; out at k = 2; out at 6..15
    (status, t), _ = run(monkeypatch, [2, 3, 2, 2, 2] + [1] * M)
    assert status == "new"
    assert t["sessions_ago"] == 5 and t["back_in_sessions_ago"] == 1 and t["stage2_sessions"] == 5
    _check_invariants(t)


def test_from_volume_only_true_and_false(monkeypatch):
    (s1, t1), _ = run(monkeypatch, [(3, True)] * M)
    assert s1 == "new" and t1["from_volume_only"] is True
    (s2, t2), _ = run(monkeypatch, [(3, True)] * (M - 1) + [(3, False)])
    assert s2 == "new" and t2["from_volume_only"] is False


def test_rule_reads_the_constants_at_call_time(monkeypatch):
    assert ST.rule() == {"window_sessions": W, "min_sessions_out": M}
    monkeypatch.setattr(ST, "NEW_STAGE2_WINDOW_SESSIONS", 3)
    monkeypatch.setattr(ST, "NEW_STAGE2_MIN_SESSIONS_OUT", 2)
    assert ST.rule() == {"window_sessions": 3, "min_sessions_out": 2}
    assert "no more than 3 sessions" in ST.rule_lines()[0]
    (s_in, _), _ = run(monkeypatch, [2, 2, 2, 1, 1, 2])          # turn at 3, 2 out -> new
    assert s_in == "new"
    (s_out, _), _ = run(monkeypatch, [2, 2, 2, 2, 1, 1])         # turn at 4 > 3 -> old
    assert s_out == "old"


def test_window_zero_only_a_last_bar_turn(monkeypatch):
    monkeypatch.setattr(ST, "NEW_STAGE2_WINDOW_SESSIONS", 0)
    assert ST.rule()["window_sessions"] == 0
    (a, t), _ = run(monkeypatch, [1] * M)
    assert a == "new" and t["sessions_ago"] == 0
    (b, _), _ = run(monkeypatch, [2] + [1] * M)
    assert b == "old"


@pytest.mark.parametrize("bad", [0, -3])
def test_min_out_is_clamped_to_one(monkeypatch, bad):
    monkeypatch.setattr(ST, "NEW_STAGE2_MIN_SESSIONS_OUT", bad)
    assert ST.rule()["min_sessions_out"] == 1
    (status, t), _ = run(monkeypatch, [3, 2, 2, 2])              # one session out, then Stage 2
    assert status == "new" and t["path"] == [3]
    monkeypatch.setattr(ST, "NEW_STAGE2_WINDOW_SESSIONS", -5)
    assert ST.rule()["window_sessions"] == 0


def test_rule_lines_built_from_the_constants(monkeypatch):
    lines = ST.rule_lines()
    assert len(lines) == 4 and all(isinstance(x, str) and x for x in lines)
    monkeypatch.setattr(ST, "NEW_STAGE2_WINDOW_SESSIONS", 7)
    monkeypatch.setattr(ST, "NEW_STAGE2_MIN_SESSIONS_OUT", 4)
    text = " ".join(ST.rule_lines())
    assert "7" in text and "4" in text and "11" in text
    assert "10" not in text                                       # NEG: no typed number
    assert "no more than 7 sessions before the last bar" in ST.rule_lines()[0]
    assert "%%" not in text


def _random_sequences(n=300, seed=20261218):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        seq = []
        for _ in range(rng.randint(25, 40)):
            s = rng.choice((1, 2, 3, 4))
            seq.append((s, rng.random() < 0.4) if s == 3 else (s, False))
        out.append(seq)
    return out


RANDOM = _random_sequences()


def test_invariants_over_random_sequences(monkeypatch):
    statuses = set()
    for seq in RANDOM:
        (status, t), _ = run(monkeypatch, seq)
        statuses.add(status)
        if status == "new":
            _check_invariants(t)
        else:
            assert t is None
    assert {"new", "old"} <= statuses


# ---------------------------------------------------------------------------
# scanner wiring
# ---------------------------------------------------------------------------
def test_both_scan_builders_stamp_the_row_key_and_the_payload_rule():
    tree = ast.parse(SCANNER_SRC)
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for name in ("_analyze_symbol", "_hot_recompute"):
        src = ast.get_source_segment(SCANNER_SRC, fns[name])
        assert '"stage_turn": _stage_turn(df, stg)' in src, name
    assert SCANNER_SRC.count('"stage_turn_rule": stage_turn.rule()') == 2
    for name in ("scan_universe", "scan_universe_fast"):
        src = ast.get_source_segment(SCANNER_SRC, fns[name])
        assert '"stage_turn_rule": stage_turn.rule()' in src, name


def _bars(n_bars=300):
    from datetime import date
    idx = pd.bdate_range(end=pd.Timestamp(date.today()), periods=n_bars)
    px = pd.Series(100.0 + np.arange(n_bars) * 0.1, index=idx)
    return pd.DataFrame({"open": px, "high": px * 1.01, "low": px * 0.99,
                         "close": px, "volume": pd.Series(1_000_000, index=idx)})


TURN = {"from_stage": 3, "entered_date": "2026-12-15", "sessions_ago": 3,
        "back_in_sessions_ago": 3, "back_in_date": "2026-12-15", "as_of": "2026-12-18",
        "path": [3], "from_volume_only": False, "stage2_sessions": 4}


def _hot(monkeypatch, ret):
    monkeypatch.setattr(sc.stage_turn, "recent_turn", ret)
    return sc._hot_recompute("MUX", _bars(), {}, {"liquidity": {"liquid": True}})


def _full(monkeypatch, ret):
    monkeypatch.setattr(sc.stage_turn, "recent_turn", ret)
    monkeypatch.setattr(sc.prices, "load_prices", lambda *a, **k: _bars())
    return sc._analyze_symbol("MUX", {}, require_liquidity=False)


@pytest.mark.parametrize("build", [_hot, _full])
def test_row_carries_exactly_what_recent_turn_returned(monkeypatch, build):
    seen = []

    def rt(df, stg):
        seen.append(stg)
        return dict(TURN)
    row = build(monkeypatch, rt)
    assert row is not None and row["stage_turn"] == TURN
    assert seen and seen[-1] is row["stage"]                  # the scan's own stage dict, not recomputed


@pytest.mark.parametrize("build", [_hot, _full])
def test_NEG_raising_recent_turn_still_builds_the_row(monkeypatch, build):
    def boom(df, stg):
        raise RuntimeError("walk exploded")
    row = build(monkeypatch, boom)
    assert row is not None and "stage_turn" in row and row["stage_turn"] is None


@pytest.mark.parametrize("build", [_hot, _full])
def test_NEG_no_gate_reads_it(monkeypatch, build):
    a = build(monkeypatch, lambda df, stg: None)
    b = build(monkeypatch, lambda df, stg: dict(TURN))
    for k in ("score", "rating", "is_candidate", "qualifier", "is_buyable", "setup_ready", "conviction"):
        assert a.get(k) == b.get(k), k
    assert (a.get("entry_exit") or {}).get("decision") == (b.get("entry_exit") or {}).get("decision")
    assert a["stage_turn"] is None and b["stage_turn"] == TURN


def test_NEG_no_other_reader():
    key = re.compile(r"""["']stage_turn["']""")
    imp = re.compile(r"(import\s+stage_turn|stage_turn\s+as|from\s+\.stage_turn|sepa\.stage_turn|"
                     r"from\s+\.\s+import\s+\([^)]*\bstage_turn\b|from\s+sepa\s+import\s+.*\bstage_turn\b)",
                     re.S)
    key_hits, importers = set(), set()
    files = []
    for root, dirs, names in os.walk(BACKEND):            # never follows the .venv symlink
        dirs[:] = [d for d in dirs if d not in (".venv", "tests", "scripts", "__pycache__", "node_modules")
                   and not d.startswith(".")]
        files += [Path(root) / n for n in names if n.endswith(".py")]
    for p in files:
        rel = p.relative_to(BACKEND).as_posix()
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if key.search(txt):
            key_hits.add(rel)
        if imp.search(txt) and rel != "sepa/stage_turn.py":
            importers.add(rel)
    # 2026-12-24: sepa/broken_trend.py (SEPA Short Term research view, read-only) reads the key for an
    # 'in New Stage 2' yes/no and calls stage_turn.stage_as_of for the origin stage; it never feeds a gate.
    assert key_hits <= {"sepa/stage_turn.py", "sepa/scanner.py", "sepa/broken_trend.py"}, key_hits
    assert importers == {"sepa/scanner.py", "supply_demand/rules_info.py", "sepa/broken_trend.py"}, importers
    ri = (BACKEND / "supply_demand" / "rules_info.py").read_text()
    assert set(re.findall(r"\bST\.(\w+)", ri)) == {"rule_lines"}
    for fn in (sc._is_buyable, sc._is_setup_ready):
        assert "stage_turn" not in inspect.getsource(fn)


# ---------------------------------------------------------------------------
# dates — prices._day_index, never ET
# ---------------------------------------------------------------------------
def test_dates_naive_0200_utc_stamp_reads_the_bars_own_day(monkeypatch):
    df = _dates_frame(n=40, end="2026-12-18", hour=2)          # the 12-07 Massive stamp, naive UTC
    i = [str(d.date()) for d in df.index].index("2026-12-07")
    e = len(df) - 1 - i
    (status, t), _ = run(monkeypatch, [2] * e + [1] * M, df=df)
    assert status == "new"
    assert t["entered_date"] == "2026-12-07"                  # NEG: never 2026-12-06
    assert t["back_in_date"] == "2026-12-07" and t["as_of"] == "2026-12-18"


def test_dates_tz_aware_et_index(monkeypatch):
    df = _dates_frame(n=40, end="2026-12-18", tz="America/New_York")
    (status, t), _ = run(monkeypatch, [3, 2, 2] + [1] * M, df=df)
    assert status == "new"
    assert t["entered_date"] == "2026-12-15" and t["back_in_date"] == "2026-12-18"
    assert t["as_of"] == "2026-12-18"


def test_NEG_never_converts_to_et(monkeypatch):
    df = _dates_frame(n=40, end="2026-12-07", hour=2)
    (status, t), _ = run(monkeypatch, [1] * M, df=df)
    assert status == "new" and t["as_of"] == "2026-12-07" != "2026-12-06"
    src = inspect.getsource(ST)
    assert "tz_convert" not in src


# ---------------------------------------------------------------------------
# JSON — builtins only, survives _scrub_nan
# ---------------------------------------------------------------------------
def _scrub():
    tree = ast.parse(MAIN_SRC)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_scrub_nan")
    ns = {"_math": math}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "main.py", "exec"), ns)
    return ns["_scrub_nan"]


def _assert_builtin(t):
    json.dumps(t, allow_nan=False)
    for k, v in t.items():
        if k == "path":
            assert type(v) is list and all(type(x) is int for x in v)
        elif k == "from_volume_only":
            assert type(v) is bool
        elif k in ("entered_date", "back_in_date", "as_of"):
            assert type(v) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)
        else:
            assert type(v) is int, (k, type(v))


def test_json_builtin_types_on_real_bars_and_scrub_nan_keeps_it():
    t = ST.recent_turn(REAL_NEW, S2)
    assert t is not None
    _assert_builtin(t)
    row = {"symbol": "X", "stage": S2, "stage_turn": t, "score": float("nan")}
    payload = {"stage_turn_rule": ST.rule(), "all_results": [row]}
    out = _scrub()(payload)
    assert out["stage_turn_rule"] == ST.rule()
    assert out["all_results"][0]["stage_turn"] == t
    assert out["all_results"][0]["score"] is None
    assert all(type(v) is int for v in ST.rule().values())
    json.dumps(out, allow_nan=False)


def test_NEG_numpy_int_would_fail_the_type_pin():
    with pytest.raises((AssertionError, TypeError)):
        _assert_builtin(dict(TURN, sessions_ago=np.int64(3)))
    with pytest.raises((AssertionError, TypeError)):
        _assert_builtin(dict(TURN, path=[np.int64(3)]))
    with pytest.raises(AssertionError):
        _assert_builtin(dict(TURN, from_volume_only=1))


# ---------------------------------------------------------------------------
# real frames
# ---------------------------------------------------------------------------
def test_real_bars_new_turn():
    status, t = ST.walk(REAL_NEW, S2)
    assert status == "new" and t["from_stage"] == 3 and t["sessions_ago"] == 5
    assert t["as_of"] == "2026-12-18"
    _check_invariants(t)


def test_real_bars_long_standing_is_old():
    assert ST.walk(REAL_OLD, S2) == ("old", None)


# ---------------------------------------------------------------------------
# NEGATIVE
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("stg", [{"stage": 1}, {"stage": 3}, {"stage": 4}, None, {}, 2, "2"])
def test_NEG_not_stage2_now_reads_nothing(monkeypatch, stg):
    (status, t), calls = run(monkeypatch, [1] * 30, stg=stg)
    assert (status, t) == ("not_stage2", None)
    assert calls == []


def test_NEG_stage2_yesterday_stage3_now_not_shown(monkeypatch):
    fake = _script([2] * 5 + [1] * 20)
    monkeypatch.setattr(ST, "stage_as_of", fake)
    assert ST.recent_turn(_dates_frame(), {"stage": 3, "volume_disagreement": True}) is None
    assert fake.calls == []


def test_NEG_long_standing_stage2_is_old_and_cheap(monkeypatch):
    (status, t), calls = run(monkeypatch, [2] * 40)
    assert (status, t) == ("old", None)
    assert len(calls) <= W + 1


def test_NEG_window_edge_out(monkeypatch):
    (status, t), _ = run(monkeypatch, [2] * (W + 1) + [1] * M)
    assert (status, t) == ("old", None)


@pytest.mark.parametrize("gap", list(range(1, M)))
@pytest.mark.parametrize("at", [0, 3, 7])
def test_NEG_flicker_on_long_standing_stage2_is_old(monkeypatch, gap, at):
    seq = [2] * 40
    for k in range(at + 1, at + 1 + gap):
        seq[k - 1] = 3
    (status, t), _ = run(monkeypatch, seq)
    assert status == "old" and t is None


def test_NEG_gap_min_out_minus_one_not_new(monkeypatch):
    (status, _), _ = run(monkeypatch, [2, 2] + [3] * (M - 1) + [2] * 20)
    assert status != "new"


def test_NEG_real_turn_outside_window_plus_flicker_inside_is_old(monkeypatch):
    seq = [2] * 3 + [3] + [2] * 7 + [1] * M + [2] * 5      # flicker at k=4, real turn at k=11
    (status, _), _ = run(monkeypatch, seq)
    assert status == "old"


def test_NEG_path_never_holds_2_never_equal_neighbours(monkeypatch):
    for seq in RANDOM:
        (status, t), _ = run(monkeypatch, seq)
        if status != "new":
            continue
        assert 2 not in t["path"]
        assert all(a != b for a, b in zip(t["path"], t["path"][1:]))
        assert t["path"][-1] == t["from_stage"]


def test_NEG_prior_stage_unknown(monkeypatch):
    assert run(monkeypatch, [None] + [1] * 20)[0] == ("unknown", None)
    assert run(monkeypatch, [1] * 5 + [None] + [1] * 20)[0] == ("unknown", None)   # look-behind hits None
    assert run(monkeypatch, [2, 2] + [1] * (M - 1))[0] == ("unknown", None)        # runs off the end
    monkeypatch.setattr(ST, "stage_as_of", _script([None] * 30))
    assert ST.recent_turn(_dates_frame(), S2) is None


def test_NEG_raising_stage_as_of_is_unknown(monkeypatch):
    def boom(df, k):
        raise RuntimeError("bad frame")
    monkeypatch.setattr(ST, "stage_as_of", boom)
    assert ST.walk(_dates_frame(), S2) == ("unknown", None)
    assert ST.recent_turn(_dates_frame(), S2) is None


def test_NEG_non_date_index_is_unknown(monkeypatch):
    df = pd.DataFrame({"close": np.ones(40)})                  # RangeIndex: no bar dates to print
    (status, t), _ = run(monkeypatch, [1] * M, df=df)
    assert (status, t) == ("unknown", None)


@pytest.mark.parametrize("df", [None, pd.DataFrame(), pd.DataFrame({"open": np.ones(300)})])
def test_NEG_no_bars(df):
    assert ST.stage_as_of(df, 0) is None
    assert ST.stage_as_of(df, 3) is None
    assert ST.walk(df, S2) == ("unknown", None)
    assert ST.recent_turn(df, S2) is None


def test_NEG_too_little_history_real_frames():
    full = _frame(STAGE2.values)
    d220 = full.iloc[:220]
    assert stage.classify(d220) is not None                    # classify still answers at 220 ...
    assert ST.stage_as_of(d220, 0) is None                     # ... the walk never reads it
    assert ST.stage_as_of(full.iloc[:221], 0) is not None
    assert ST.stage_as_of(full.iloc[:221], 1) is None
    short = _frame(_series([(ST.STAGE_MIN_BARS + 5, 50, 200)]))
    assert ST.stage_as_of(short, 0) == (2, False)
    status, t = ST.walk(short, S2)
    assert status == "unknown" and t is None


def test_NEG_no_look_ahead():
    df = REAL_NEW.copy()
    before = ST.stage_as_of(df, 5)
    rng = np.random.default_rng(7)
    for col in ("open", "high", "low", "close", "volume"):
        vals = df[col].to_numpy().copy()
        vals[-5:] = vals[-5:] * rng.uniform(0.3, 3.0, 5)
        df[col] = vals
    assert ST.stage_as_of(df, 5) == before
    for k in range(5, 16):
        assert ST.stage_as_of(df, k) == ST.stage_as_of(REAL_NEW, k), k


@pytest.mark.parametrize("close", [STAGE1_BASE, STAGE3_FLAT_TOP, STAGE4])
def test_NEG_volume_cannot_change_a_non_stage2_geometry(close):
    df = _frame(close.values)
    worst = {"accumulation_strength": "distributing", "cmf_signal": "outflow"}
    assert stage.classify(df)["stage"] != 2
    assert stage.classify(df)["stage"] == stage.classify(df, vol=worst)["stage"]


def test_NEG_volume_read_only_for_a_stage2_geometry(monkeypatch):
    n = []

    def fake(df):
        n.append(1)
        return {"accumulation_strength": "distributing", "cmf_signal": "neutral"}
    monkeypatch.setattr(volume, "analyze", fake)
    for close in (STAGE1_BASE, STAGE3_FLAT_TOP, STAGE4):
        r = ST.stage_as_of(_frame(close.values), 0)
        assert r is not None and r[0] != 2 and r[1] is False
    assert n == []
    assert ST.stage_as_of(_frame(STAGE2.values), 0) == (3, True)
    assert len(n) == 1


# ---------------------------------------------------------------------------
# the probe — its own copy of the walk, pinned equal to the module
# ---------------------------------------------------------------------------
def test_probe_numbers_equal_the_module():
    assert PROBE.NEW_STAGE2_WINDOW_SESSIONS == ST.NEW_STAGE2_WINDOW_SESSIONS
    assert PROBE.NEW_STAGE2_MIN_SESSIONS_OUT == ST.NEW_STAGE2_MIN_SESSIONS_OUT
    assert PROBE.STAGE_MIN_BARS == ST.STAGE_MIN_BARS
    assert PROBE.rule() == ST.rule()


SCRIPTED = [
    [2, 2, 2] + [1] * M, [2] + [3] * M, [2] + [4] * M, [1] * 5 + [4] * 5,
    list(reversed([3, 3, 1, 3, 1, 3, 1, 3, 1, 1])), [3] * M, [2] * W + [1] * M,
    [2, 2] + [3] * M + [2] * 20, [3, 3, 2, 2, 2] + [1] * M, [2, 3, 2, 2, 2] + [1] * M,
    [(3, True)] * M, [(3, True)] * (M - 1) + [(3, False)], [2] * 40, [2] * (W + 1) + [1] * M,
    [2, 2] + [3] * (M - 1) + [2] * 20, [2] * 3 + [3] + [2] * 7 + [1] * M + [2] * 5,
    [None] + [1] * 20, [1] * 5 + [None] + [1] * 20,
]


def test_probe_walk_equals_the_module_on_every_scripted_and_random_sequence(monkeypatch):
    df = _dates_frame()
    for seq in SCRIPTED + RANDOM:
        fake = _script(seq)
        monkeypatch.setattr(ST, "stage_as_of", fake)
        mine = ST.walk(df, S2)
        probe = PROBE.walk(df, S2, reader=_script(seq))
        assert probe == mine, seq
        for stg in ({"stage": 3}, None):
            assert PROBE.walk(df, stg, reader=_script(seq)) == ST.walk(df, stg)


@pytest.mark.parametrize("df", [REAL_NEW, REAL_OLD], ids=["new", "old"])
def test_probe_walk_equals_the_module_on_synthetic_frames(df):
    assert PROBE.walk(df, S2) == ST.walk(df, S2)
    for k in (0, 1, 5, 12, 20):
        assert PROBE.read(df, k) == ST.stage_as_of(df, k)


def test_probe_is_import_safe_and_read_only():
    src = PROBE_PATH.read_text()
    assert 'if __name__ == "__main__":' in src
    assert "never inside the live api container" in src and "09:30-16:00 ET" in src
    for bad in ("insert_one", "insert_many", "update_one", "update_many", "replace_one",
                "delete_one", "delete_many", "write_text", "write_scan", "load_prices("):
        assert bad not in src, bad


def test_NEG_probe_never_takes_the_shared_scan_parse():
    """REFIX 2026-12-18: the probe takes its OWN parse (scanner.load_latest),
    never the shared read-only parse, so it stays off the audited-caller list
    pinned by test_scan_offloop_2026_09_30.test_NEG_every_shared_parse_caller_is_audited."""
    src = PROBE_PATH.read_text()
    assert "load_latest_shared" not in src
    assert "scanner.load_latest()" in src
