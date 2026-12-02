"""🕯 Body-close trigger — the lane and the scripts (WP-F be-lane-scripts, 2026-12-01).

Ajay 2026-12-01: "For triggers Ineed the candle body to go over not the wick". Runs on the SHIPPED default
(GC.BREAK_ON = "body_close"); this file is in no wick-era list. Pins:
  * the studies of record (gajjala_study, gajjala_replay through it, gajjala_examples, si_cradle_squeeze_study) read the
    WICK by name (`GC.BREAK_STUDY_ON`) under a live body default and leave `GC.BREAK_ON` restored, also on a raise;
  * importing any of the six scripts never changes the mode; the live-approximation tool names the mode it ran;
  * the 🤖 lane: `entry_plan` answers are the same in both modes, `entry_text` follows the live mode, no ⚓ owner number,
    switch default, order call or function body moved;
  * the count tool (`scripts/gajjala_break_count.py`): classify, fixture frames, cache-only, refused in RTH, restores the
    mode, carries no rate / R / verdict key.
Hermetic: no Mongo, no network, no clock (every `now` is injected).
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as D
from scripts import gajjala_break_count as BC
from scripts import gajjala_examples as EX
from scripts import gajjala_replay as R
from scripts import gajjala_si_ssr_replay as RP
from scripts import gajjala_study as S
from scripts import si_cradle_squeeze_study as CR
from tests import conftest as CF
from tests.fixtures.gajjala import detector_frames as FX
from tests.test_gajjala_study import PRIOR as S_PRIOR
from tests.test_gajjala_study import TODAY as S_TODAY
from tests.test_gajjala_study import _hf_day, flag_day, prev_day
from trading import gajjala_entry as GL

BACKEND = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")
TICK = 0.015625
BF_W = (10.875, 11.0, 10.84375, 10.9, 80_000)            # wicks over P2's high 10.96875, closes under it
BF_E2 = (10.9, 11.25, 10.875, 11.2, 250_000)             # closes over the wick bar's high
SIX = ("gajjala_study", "gajjala_replay", "gajjala_examples", "si_cradle_squeeze_study", "gajjala_si_ssr_replay",
       "gajjala_break_count")
STUDIES = ("gajjala_study", "gajjala_examples", "si_cradle_squeeze_study")
LEGACY = ("test_gajjala_study.py", "test_gajjala_replay_script.py", "test_si_cradle_squeeze_study.py")
REPLAY_FIXTURE = BACKEND / "tests" / "fixtures" / "gajjala" / "replay_cache_2026_10_12"


def _src(name: str) -> str:
    return (BACKEND / "scripts" / f"{name}.py").read_text(encoding="utf-8")


@pytest.fixture()
def spy_modes(monkeypatch):
    """Wrap a module's detector function: record (BR.mode(), GC.BREAK_ON) at each call; `boom` makes it raise."""
    def wrap(mod, name, boom=False):
        orig = getattr(mod, name)
        seen: list = []

        def fn(*a, **k):
            seen.append((BR.mode(k.get("mode")) if "mode" in k else BR.mode(), GC.BREAK_ON))
            if boom:
                raise RuntimeError("boom")
            return orig(*a, **k)
        monkeypatch.setattr(mod, name, fn)
        return seen
    return wrap


# ── the shipped default and the legacy suites ─────────────────────────────────────────────────────────────────────
def test_the_shipped_default_is_body_close_and_the_study_pin_is_the_wick():
    assert GC.BREAK_ON == BR.BODY and GC.BREAK_STUDY_ON == BR.WICK and GC.BREAK_STUDY_ON is GC.BREAK_MODES[0]


def test_NEGATIVE_the_three_legacy_study_suites_are_in_no_wick_era_list():
    files, nodes = CF.wick_era_entries()
    assert not set(LEGACY) & set(files)
    assert not [n for n in nodes if n[0] in LEGACY]
    own = (BACKEND / "tests" / "wick_era" / "be-lane-scripts.txt").read_text(encoding="utf-8")
    assert not [x for x in LEGACY if x in own]


# ── importing never sets the mode ─────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_importing_any_of_the_six_scripts_never_changes_the_mode():
    code = ("import json\nfrom chart_maps.gajjala import constants as GC\nout = [GC.BREAK_ON]\n"
            + "".join(f"import scripts.{m}\nout.append(GC.BREAK_ON)\n" for m in SIX)
            + "print(json.dumps(out))\n")
    p = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr[-2000:]
    got = json.loads(p.stdout.strip().splitlines()[-1])
    assert got == [GC.BREAK_ON] * (len(SIX) + 1) and got[0] == BR.BODY


@pytest.mark.parametrize("name", SIX)
def test_NEGATIVE_no_module_level_statement_touches_the_mode(name):
    tree = ast.parse(_src(name))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue                                                     # the docstring may NAME the mode
        text = ast.unparse(node) if hasattr(ast, "unparse") else ast.dump(node)
        assert "BREAK_ON" not in text and "using(" not in text, (name, text[:200])
    assert not re.search(r"--break-on", _src(name))                      # no flag: the mode is pinned by name


# ── the studies of record read the wick by name ───────────────────────────────────────────────────────────────────
def _with_items(node) -> list:
    return [ast.unparse(i.context_expr) for i in node.items] if isinstance(node, (ast.With, ast.AsyncWith)) else []


def _calls_inside_pin(src: str, callee: str) -> tuple:
    """(n calls to `callee`, n of them inside `with BR.using(GC.BREAK_STUDY_ON):`)."""
    tree = ast.parse(src)
    parents = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parents[c] = n
    total = pinned = 0
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and ast.unparse(n.func) == callee:
            total += 1
            p = parents.get(n)
            while p is not None:
                if "BR.using(GC.BREAK_STUDY_ON)" in _with_items(p):
                    pinned += 1
                    break
                p = parents.get(p)
    return total, pinned


@pytest.mark.parametrize("name,callee", [("gajjala_study", "D.read_all"), ("gajjala_examples", "D.read_all"),
                                         ("si_cradle_squeeze_study", "DET.reversal_squeeze")])
def test_every_detector_read_of_a_study_sits_inside_the_wick_pin(name, callee):
    total, pinned = _calls_inside_pin(_src(name), callee)
    assert total >= 1 and pinned == total, (name, total, pinned)


def test_every_entry_event_call_of_the_study_names_the_wick():
    tree = ast.parse(_src("gajjala_study"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == "D.entry_event"]
    assert len(calls) == 3
    for c in calls:
        kw = {k.arg: ast.unparse(k.value) for k in c.keywords}
        assert kw.get("mode") == "GC.BREAK_STUDY_ON", ast.unparse(c)


def test_NEGATIVE_the_pin_guard_bites_on_an_unpinned_read():
    src = "def f():\n    with BR.using(GC.BREAK_STUDY_ON):\n        a = D.read_all(x)\n    return D.read_all(y)\n"
    assert _calls_inside_pin(src, "D.read_all") == (2, 1)


def test_the_study_reads_the_wick_under_the_body_default(spy_modes):
    reads = spy_modes(S.D, "read_all")
    events = spy_modes(S.D, "entry_event")
    res = S.study_symbol_day("TEST", S_TODAY, prev_day(), flag_day(), 8.0, scope=S.DEFAULT_Q_SCOPE)
    assert reads and events
    assert {m for m, _g in reads} == {BR.WICK} and {g for _m, g in reads} == {BR.WICK}
    assert {m for m, _g in events} == {BR.WICK}
    assert BR.BODY in {g for _m, g in events}           # fill_of's calls run under the body global: the keyword pins them
    assert GC.BREAK_ON == BR.BODY
    e = next(x for x in res["events"] if x["setup"] == "bull_flag")
    assert e["fill_t"] == f"{S_TODAY} 10:11"                    # the wick fill minute (minute 1 of the entry bar)


def test_NEGATIVE_the_study_restores_the_mode_on_a_raise(spy_modes):
    spy_modes(S.D, "read_all", boom=True)
    with pytest.raises(RuntimeError):
        S.study_symbol_day("TEST", S_TODAY, prev_day(), flag_day(), 8.0, scope=S.DEFAULT_Q_SCOPE)
    assert GC.BREAK_ON == BR.BODY


def test_NEGATIVE_the_study_fill_is_the_wick_minute_never_the_body_answer():
    """Bar j's minutes: the high clears the trigger in minute 1. The wick answer is that minute; the body answer (no
    minute) would leave the study without a fill time."""
    import pandas as pd
    F = FX.bf_aplus()
    j = len(F.c) - 1
    labels = pd.DatetimeIndex([pd.Timestamp(t) for t in F.t])
    F.df = pd.DataFrame({"high": F.h, "low": F.l}, index=labels)
    trig, stop = FX.P2[1], FX.P2[2]
    t0 = labels[j] - pd.Timedelta(minutes=5)
    rows = [(10.875, 10.9, 10.85, 10.9, 1), (10.9, 11.25, 10.9, 11.2, 1), (11.2, 11.2, 11.2, 11.2, 1),
            (11.2, 11.2, 11.2, 11.2, 1), (11.2, 11.2, 11.2, 11.2, 1)]
    raw = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"],
                       index=pd.DatetimeIndex([t0 + pd.Timedelta(minutes=k) for k in range(5)]))
    ev, ts = S.fill_of(F, j, trig, stop, raw)
    assert (ev, ts) == ("break", t0 + pd.Timedelta(minutes=1))
    assert D.entry_event(F, j, trig, stop, rows) == ("break", None)      # the live default reads the bar, no minute


def test_the_examples_replay_reads_the_wick_and_restores(spy_modes):
    seen = spy_modes(EX.D, "read_all")
    best, _diag = EX.replay_day_full("HF", S_TODAY, prev_day(), _hf_day())
    assert seen and {m for m, _g in seen} == {BR.WICK} and GC.BREAK_ON == BR.BODY
    assert "horizontal_fade" in best


def test_NEGATIVE_the_examples_replay_restores_on_a_raise(spy_modes):
    spy_modes(EX.D, "read_all", boom=True)
    with pytest.raises(RuntimeError):
        EX.replay_day_full("HF", S_TODAY, prev_day(), _hf_day())
    assert GC.BREAK_ON == BR.BODY


def _rs_wick_only():
    """The 🎾 fixture with its entry bar closing one tick UNDER the trigger (the wick still over it)."""
    import copy
    F0 = FX.rs_frame()
    with BR.using(BR.WICK):
        r = D.reversal_squeeze(F0, float_read=FX.float_read(5_000_000))
    j = len(F0.c) - 1
    assert r["entry_bar_t"] == F0.t[j] and F0.h[j] > r["trigger"]
    F = copy.deepcopy(F0)
    F.c[j] = r["trigger"] - TICK
    return F, j, r["trigger"]


def test_the_cradle_study_reads_the_wick_on_a_wick_only_bar_under_the_body_default(spy_modes):
    F, j, trig = _rs_wick_only()
    live = D.reversal_squeeze(F, float_read=FX.float_read(5_000_000))
    assert live["broke"] is False and live["state"] != "aplus"                       # the live rule: no break
    seen = spy_modes(CR.DET, "reversal_squeeze")
    out = CR.rs_replay(F, FX.float_read(5_000_000))
    assert out["first_aplus_t"] == F.t[j] and out["aplus_trigger"] == trig           # the study: the wick break
    assert {m for m, _g in seen} == {BR.WICK} and GC.BREAK_ON == BR.BODY


def test_NEGATIVE_the_cradle_study_restores_on_a_raise(spy_modes):
    spy_modes(CR.DET, "reversal_squeeze", boom=True)
    with pytest.raises(RuntimeError):
        CR.rs_replay(FX.rs_frame(), FX.float_read(5_000_000))
    assert GC.BREAK_ON == BR.BODY


def test_NEGATIVE_the_cradle_study_adds_no_numeric_literal_for_the_pin():
    added = [ln for ln in _src("si_cradle_squeeze_study").splitlines() if "BREAK_STUDY_ON" in ln or "break_rule" in ln]
    assert added and not [ln for ln in added if re.search(r"(?<![\w.])\d", ln.split("#")[0])]


class _ReplayStore:
    def __init__(self):
        self.upserts: list = []

    def records_on(self, d):
        return 0

    def types_map(self):
        return {}

    def upsert_replay(self, doc):
        self.upserts.append(doc)
        return True


def _no_fetch(sym, day):
    raise AssertionError(f"fetch {sym} {day}")


def test_the_replay_names_the_wick_in_replay_json_and_its_rows_stay_unstamped(tmp_path):
    cache = tmp_path / "cache"
    shutil.copytree(REPLAY_FIXTURE, cache)
    st = _ReplayStore()
    rc = R.main(["--sessions", "2026-10-09", "2026-10-12", "--cache", str(cache), "--out", str(tmp_path / "o"),
                 "--types", "none", "--offline", "--write", "--sha", "abc1234"],
                now=datetime(2026, 10, 16, 22, 0, tzinfo=ET), store=st, fetch_minutes=_no_fetch,
                split_lookup=lambda *a, **k: False)
    assert rc == 0 and GC.BREAK_ON == BR.BODY
    summary = json.loads((tmp_path / "o" / "replay.json").read_text())
    assert summary["break_on"] == BR.WICK
    assert len(st.upserts) == 4                                     # the fixture README's four wick rings
    for doc in st.upserts:                                          # NEGATIVE: unstamped rows, the frozen doc shape
        assert BR.STAMP_KEY not in doc and BR.STAMP_KEY not in doc["alert"] and BR.CLOSE_KEY not in doc["alert"]
        assert not BR.stamped(doc) and not BR.stamped(doc["alert"])


def test_the_study_report_meta_names_the_mode():
    src = _src("gajjala_study")
    assert '"break_on": GC.BREAK_STUDY_ON' in src
    assert '"break_on": GC.BREAK_STUDY_ON' in _src("si_cradle_squeeze_study")
    assert "break_on: {GC.BREAK_STUDY_ON}" in _src("gajjala_examples")


# ── the live-approximation tool follows the live mode and says so ─────────────────────────────────────────────────
@pytest.fixture()
def ssr_world(monkeypatch):
    from chart_maps.gajjala import context as CX
    from chart_maps.gajjala import scanner as SC
    from chart_maps.gajjala import si_ssr_names as SSN
    from chart_maps.gajjala import store as ST
    from sepa import prices
    from short_interest import ssr as SSR

    class _St:
        def types_map(self):
            return {}
    monkeypatch.setattr(ST, "default", lambda: _St())
    monkeypatch.setattr(SC, "listed_symbols", lambda st, day: [])
    monkeypatch.setattr(SSN, "default_reader", lambda now, day: {"faults": []})
    monkeypatch.setattr(SSN, "source_tags", lambda read: {})
    monkeypatch.setattr(SSN, "resolve", lambda *a, **k: {"added": [], "queued": [], "skips": {}})
    monkeypatch.setattr(prices, "market_snapshot_with_meta", lambda include_otc=False: ({}, {"http": 200, "n": 0}))
    monkeypatch.setattr(SSR, "new_triggers", lambda day, now=None: {"rows": []})
    monkeypatch.setattr(CX, "floats_for", lambda names, **k: {})


def test_the_si_ssr_replay_names_the_live_mode_it_ran(ssr_world, tmp_path, capsys):
    out = RP.run(date(2026, 11, 24))
    assert out["break_on"] == BR.BODY and out["approximate"] is True
    with BR.using(BR.WICK):
        assert RP.run(date(2026, 11, 24))["break_on"] == BR.WICK
    assert GC.BREAK_ON == BR.BODY
    assert RP.main(["--date", "2026-11-24", "--out", str(tmp_path / "x.json")]) == 0
    assert "break_on: body_close" in capsys.readouterr().out
    assert json.loads((tmp_path / "x.json").read_text())["break_on"] == BR.BODY


def test_NEGATIVE_the_si_ssr_replay_never_pins_a_mode():
    src = _src("gajjala_si_ssr_replay")
    assert "BR.using(" not in src and "BREAK_STUDY_ON" not in src and '"break_on": BR.mode()' in src


# ── the 🤖 lane ───────────────────────────────────────────────────────────────────────────────────────────────────
PLAN = {"trigger": 4.46, "stop": 4.31, "plan": "ok"}               # R = 0.15 → trigger + 1R = 4.61


def _plan_cases() -> dict:
    return {"wait_under": GL.entry_plan(PLAN, 4.45, 100_000, 100_000),
            "never_at_stop": GL.entry_plan(PLAN, 4.31, 100_000, 100_000),
            "never_under": GL.entry_plan(PLAN, 4.20, 100_000, 100_000),
            "at_trigger": GL.entry_plan(PLAN, 4.46, 100_000, 100_000),
            "at_1r": GL.entry_plan(PLAN, 4.61, 100_000, 100_000),
            "missed": GL.entry_plan(PLAN, 4.62, 100_000, 100_000),
            "no_last": GL.entry_plan(PLAN, None, 100_000, 100_000)}


def test_NEGATIVE_entry_plan_answers_are_identical_in_both_modes():
    body = _plan_cases()
    with BR.using(BR.WICK):
        wick = _plan_cases()
    assert body == wick
    assert body["wait_under"]["waiting"] and body["no_last"]["waiting"]
    assert body["never_at_stop"]["skip_kind"] == body["never_under"]["skip_kind"] == "never_triggered"
    assert body["missed"]["skip_kind"] == "missed" and body["at_1r"]["ok"] and body["at_trigger"]["ok"]


HALT = ("never during a halt — one clean closed bar after the resume (GG: 'when it's clean, when it's calmer, then I "
        "enter')")
LEGACY_ENTRY = ("market at the break, after the entry bar closes (GG: 'right at the break … sometimes I wait for the "
                "bar close'); " + HALT)


def test_entry_text_follows_the_live_mode():
    body = GL.rules_block()["entry_text"]
    assert body == f"{BR.word('lane_entry')}; {HALT}"
    assert body.startswith("market after the entry bar closes above the trigger — the candle body, never a wick")
    with BR.using(BR.WICK):
        wick = GL.rules_block()["entry_text"]
    assert wick == LEGACY_ENTRY                                      # the wick branch keeps today's bytes
    assert GC.BREAK_ON == BR.BODY


def test_NEGATIVE_the_body_entry_text_never_says_at_the_break_and_types_no_digit():
    body = GL.rules_block()["entry_text"]
    assert "market at the break" not in body and "GG's entry" not in body
    assert not re.search(r"\d", BR.word("lane_entry"))
    assert ("b" + "ounc") not in body.lower()


def test_NEGATIVE_the_other_rules_keys_are_the_same_in_both_modes():
    body = {k: v for k, v in GL.rules_block().items() if k != "entry_text"}
    with BR.using(BR.WICK):
        wick = {k: v for k, v in GL.rules_block().items() if k != "entry_text"}
    assert body == wick


# The tree at 95202547 (before this build): sha256 of its ⚓ lines, of its broker / TE order-call lines, of every
# module-level UPPERCASE assignment (owner numbers + switch defaults), and of every function body but rules_block.
ANCHOR_SHA = "ebdb6ff821b9cc426a70be8a3462ca6a43e6e0510861258b97ad986a0dab82ad"
ORDER_SHA = "ca3289d1344439dabb79164d29e275c501513d506a379b912744df9ddb51a15d"
CONST_SHA = "ffe8669061eee683d4080a690a69b59bbf47af7fe404b3a3d2309f9697a05bd8"
FUNCS_SHA = "58945289de67af7e3f223519f29f6a04a1cc23cff7109c5c8b9d7a36ba15ad84"


def _h(xs) -> str:
    return hashlib.sha256("\n".join(xs).encode()).hexdigest()


def _lane_pins(src: str) -> tuple:
    anchor = [ln.rstrip() for ln in src.splitlines() if "⚓" in ln]
    order = [ln.strip() for ln in src.splitlines() if re.search(r"\bbroker\.\w+\(|\bTE\.\w+\(", ln)]
    tree = ast.parse(src)
    consts = {}
    funcs = []
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name) and t.id.isupper():
                    consts[t.id] = ast.dump(n.value)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name != "rules_block":
            body = n.body
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
                body = body[1:]
            funcs.append(n.name + ":" + "".join(ast.dump(b) for b in body))
    return (_h(anchor), _h(order), _h([f"{k}={v}" for k, v in sorted(consts.items())]), _h(funcs),
            len(anchor), len(order), len(funcs))


def test_NEGATIVE_no_anchor_number_switch_default_order_call_or_logic_moved():
    got = _lane_pins(Path(GL.__file__).read_text(encoding="utf-8"))
    assert got[4:] == (31, 4, 118)
    assert got[:4] == (ANCHOR_SHA, ORDER_SHA, CONST_SHA, FUNCS_SHA)
    assert GL.GAJJALA_MISSED_R == 1.0


def test_NEGATIVE_the_lane_pin_bites_on_a_moved_owner_number():
    src = Path(GL.__file__).read_text(encoding="utf-8")
    moved = src.replace("GAJJALA_MISSED_R = 1.0 ", "GAJJALA_MISSED_R = 1.5 ", 1)
    assert moved != src and _lane_pins(moved)[0] != ANCHOR_SHA and _lane_pins(moved)[2] != CONST_SHA


# ── the count tool ────────────────────────────────────────────────────────────────────────────────────────────────
def _h5(t, frame="5m"):
    return {"entry_bar_t": t, "frame": frame, "trigger": 1.0, "stop": 0.9, "pass_t": t[-5:]}


def test_classify_on_hand_built_pairs():
    a, b = "2026-12-01 10:10", "2026-12-01 10:15"
    assert BC.classify(_h5(a), _h5(a)) == "same_bar"
    assert BC.classify(_h5(a), _h5(b)) == "later_bar"
    assert BC.classify(_h5(a), None) == "removed"
    assert BC.classify(None, _h5(b)) == "added"
    assert BC.classify(_h5(b), _h5(a)) == "other"                       # NEGATIVE: an EARLIER body bar is not "later"
    assert BC.classify(_h5(a), _h5(a, "15m")) == "other"                # NEGATIVE: another frame is not the same bar
    assert BC.classify(_h5(a), {"entry_bar_t": None, "frame": "5m"}) == "other"
    assert BC.classify(None, None) is None                              # NEGATIVE: nothing rang → not counted
    assert BC.CLASSES == ("same_bar", "later_bar", "removed", "added", "other")


def _passes(F):
    return [(F.t[k][-5:], {"5m": FX.prefix(F, k), "15m": None}, {"symbol": "T"}) for k in F.today]


def _bf_class(bars, start="09:35"):
    F = FX.frame(bars, start=start)
    h = BC.first_hits(_passes(F), FX.TODAY)
    return BC.classify(h[BR.WICK].get("bull_flag"), h[BR.BODY].get("bull_flag")), h, F


def test_fixture_a_wick_only_bar_followed_by_a_body_close_is_later_bar():
    cls, h, F = _bf_class(FX.bf_bars(entry=BF_W, after=[BF_E2]))
    assert cls == "later_bar"
    assert h[BR.WICK]["bull_flag"]["entry_bar_t"] == F.t[-2] and h[BR.BODY]["bull_flag"]["entry_bar_t"] == F.t[-1]
    assert h[BR.BODY]["bull_flag"]["trigger"] == BF_W[1]                 # the wick bar's high is the next trigger
    assert GC.BREAK_ON == BR.BODY


def test_NEGATIVE_fixture_a_wick_only_bar_never_followed_is_removed():
    cls, h, _F = _bf_class(FX.bf_bars(entry=BF_W))
    assert cls == "removed" and "bull_flag" not in h[BR.BODY]


def test_fixture_a_body_ring_with_no_wick_ring_is_added():
    """The wick ring falls in his first 15 minutes (suppressed, and the next pass reads `triggered`); the body rule's
    ring is the next bar, inside the window."""
    cls, h, F = _bf_class(FX.bf_bars(entry=BF_W, after=[BF_E2]), start="09:10")
    assert cls == "added" and "bull_flag" not in h[BR.WICK] and h[BR.BODY]["bull_flag"]["entry_bar_t"] == F.t[-1]


def test_fixture_the_plain_flag_is_same_bar():
    cls, _h, _F = _bf_class(FX.bf_bars())
    assert cls == "same_bar"


class _Store:
    def __init__(self, docs):
        self.docs, self.calls = docs, []

    def scan_docs(self, sessions):
        self.calls.append(list(sessions))
        return list(self.docs)


def _deps(store, loads, warm=lambda s, d: s != "COLD"):
    day, prior = date.fromisoformat(S_TODAY), date.fromisoformat(S_PRIOR)

    def load(sym, d):
        loads.append((sym, d))
        return flag_day() if d == day else prev_day()
    return {"store": store, "is_warm": warm, "load_day": load, "floats": lambda names, d: {},
            "clocks": RP.pass_clocks, "is_market_day": lambda d: d == day, "prev_market_day": lambda d: prior}


def test_the_run_over_raw_minutes_counts_a_same_bar_flag_and_skips_a_cold_name_without_a_fetch():
    loads: list = []
    st = _Store([{"symbol": "TEST"}, {"symbol": "COLD"}, {"symbol": "TEST"}])
    day = date.fromisoformat(S_TODAY)
    out = BC.run(day, day, deps=_deps(st, loads))
    assert out["sessions"] == [S_TODAY] and out["modes"] == [BR.WICK, BR.BODY]
    assert out["names_read"] == 1 and out["skipped_cold"] == 1 and out["faulted"] == 0
    assert not [x for x in loads if x[0] == "COLD"]                     # NEGATIVE: the cold name is never loaded
    assert out["counts"]["bull_flag"]["same_bar"] == 1 and out["counts"]["all"]["same_bar"] >= 1
    assert out["rings"][BR.WICK]["bull_flag"] == out["rings"][BR.BODY]["bull_flag"] == 1
    row = next(r for r in out["rows"] if r["setup"] == "bull_flag")
    assert row[BR.WICK]["entry_bar_t"] == row[BR.BODY]["entry_bar_t"] == f"{S_TODAY} 10:15"
    assert GC.BREAK_ON == BR.BODY


def test_limit_reads_the_first_n_names():
    loads: list = []
    day = date.fromisoformat(S_TODAY)
    out = BC.run(day, day, limit=1, deps=_deps(_Store([{"symbol": "COLD"}, {"symbol": "TEST"}]), loads))
    assert out["skipped_cold"] == 1 and out["names_read"] == 0 and loads == []


BANNED_KEY = re.compile(r"rate|verdict|edge|expect|win|pct|percent", re.I)


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def test_NEGATIVE_the_output_carries_no_rate_no_r_no_verdict_key():
    loads: list = []
    day = date.fromisoformat(S_TODAY)
    out = BC.run(day, day, deps=_deps(_Store([{"symbol": "TEST"}]), loads))
    keys = set(_keys(out))
    assert keys and not [k for k in keys if BANNED_KEY.search(str(k))]
    assert not {"r", "R", "r_mult", "risk"} & keys
    assert "%" not in json.dumps({k: v for k, v in out.items() if k != "rows"}, ensure_ascii=False)


def test_NEGATIVE_the_mode_is_restored_after_a_run_and_after_a_raise(monkeypatch):
    loads: list = []
    day = date.fromisoformat(S_TODAY)
    monkeypatch.setattr(GC, "BREAK_ON", BR.WICK)                        # restores the PRIOR value, not the default
    BC.run(day, day, deps=_deps(_Store([{"symbol": "TEST"}]), loads))
    assert GC.BREAK_ON == BR.WICK
    monkeypatch.setattr(GC, "BREAK_ON", BR.BODY)

    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(BC.D, "read_all", boom)
    out = BC.run(day, day, deps=_deps(_Store([{"symbol": "TEST"}]), loads))
    assert out["faulted"] == 1 and out["names_read"] == 0 and GC.BREAK_ON == BR.BODY

    class _Bad(_Store):
        def scan_docs(self, sessions):
            raise RuntimeError("store down")
    monkeypatch.setattr(GC, "BREAK_ON", BR.WICK)
    with pytest.raises(RuntimeError):
        BC.run(day, day, deps=_deps(_Bad([]), loads))
    assert GC.BREAK_ON == BR.WICK


@pytest.mark.parametrize("hhmm", ["09:30", "12:00", "15:59"])
def test_NEGATIVE_refused_inside_the_regular_session_on_a_weekday(monkeypatch, tmp_path, hhmm):
    called = []
    monkeypatch.setattr(BC, "_default_deps", lambda: called.append(1) or {})
    h, m = map(int, hhmm.split(":"))
    now = datetime(2026, 12, 1, h, m, tzinfo=ET)                         # a Tuesday
    rc = BC.main(["--from", S_TODAY, "--to", S_TODAY, "--out", str(tmp_path / "c.json")], now=now)
    assert rc == 2 and called == [] and not (tmp_path / "c.json").exists()


def test_main_runs_after_the_close_and_writes_the_counts(tmp_path, capsys):
    loads: list = []
    rc = BC.main(["--from", S_TODAY, "--to", S_TODAY, "--out", str(tmp_path / "c.json")],
                 now=datetime(2026, 12, 1, 16, 0, tzinfo=ET), deps=_deps(_Store([{"symbol": "TEST"}]), loads))
    assert rc == 0
    got = json.loads((tmp_path / "c.json").read_text())
    assert got["counts"]["bull_flag"]["same_bar"] == 1 and got["note"].startswith("COUNTS ONLY")
    assert "| bull_flag | 1 | 0 | 0 | 0 | 0 |" in capsys.readouterr().out
    assert GC.BREAK_ON == BR.BODY


def test_NEGATIVE_the_count_tool_never_writes_fetches_or_sends():
    src = _src("gajjala_break_count")
    for bad in ("update_one", "insert_one", "insert_many", "replace_one", "delete_", "upsert", "_mongo_put_day",
                "load_intraday(", "_dry_load_day(", "_fetch_massive_minute", "notify_", "send(", "record_pass"):
        assert bad not in src, bad
    assert "AX.is_warm" in src and "AX.load_day_df" in src and "massive_lookup=lambda s: None" in src
    assert ("b" + "ounc") not in src.lower()
