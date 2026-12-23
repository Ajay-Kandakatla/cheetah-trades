"""🥇 Luk ↓ shorts — the re-runnable count `scripts/luk_short_frequency.py` (BUILD SPEC luk-shorts §3.9, package H).

Pins: read-only by construction (no write call, no fetch, no sender), counts only (no sentence claims a short pays),
no number of a rule typed in the script (they come from the constants by name), the multiple's arithmetic on a
hand-checked frame, the pullback daily test with its negatives, and the tier block's two modes.
"""
from __future__ import annotations

import ast
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps.luk import constants as LC

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "luk_short_frequency.py"
EDGE = re.compile(r"\bedge\b", re.I)                       # the package guard's form (a word, never "ledger")

_spec = importlib.util.spec_from_file_location("luk_short_frequency", SCRIPT)
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)

P = {"mult": 10, "weekly_ema": 9, "adr_n": 20, "look": 21, "break_ema": 50, "ema_fast": 9, "ema_slow": 21,
     "etfs": ("AAA", "BBB"), "tier_emas": (50, 150), "tier_rule": "close_vs_50_150"}
A_LANDED = hasattr(LC, "LUK_PARABOLIC_ADR_MULT")


def frame(closes, rng=0.01, start="2026-01-05"):
    idx = pd.bdate_range(start, periods=len(closes))
    c = np.array(closes, float)
    return pd.DataFrame({"open": c, "high": c * (1 + rng), "low": c * (1 - rng), "close": c, "volume": 1e6}, index=idx)


UP = list(np.linspace(100, 160, 120))


# ── read only, counts only ─────────────────────────────────────────────────────────────────────────────────────
BANNED_CALLS = {"load_prices", "upsert_daily", "update_one", "update_many", "insert_one", "insert_many", "delete_one",
                "delete_many", "replace_one", "bulk_write", "find_one_and_update", "find_one_and_replace",
                "find_one_and_delete", "drop", "create_index", "urlopen", "post", "put", "send", "_default_send"}
BANNED_IMPORTS = ("push", "trading", "requests", "httpx", "socket", "urllib")


def _tree():
    return ast.parse(SCRIPT.read_text())


def test_script_calls_no_write_and_no_fetch():
    called = set()
    for node in ast.walk(_tree()):
        if isinstance(node, ast.Call):
            fn = node.func
            called.add(fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", ""))
    assert not (called & BANNED_CALLS), called & BANNED_CALLS
    assert "bulk_cached_frames" in SCRIPT.read_text()


def test_script_imports_no_sender_and_no_network():
    mods = []
    for node in ast.walk(_tree()):
        if isinstance(node, ast.Import):
            mods += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods.append(node.module or "")
    for m in mods:
        assert m.split(".")[0] not in BANNED_IMPORTS, m


def test_no_rule_number_typed_in_the_script():
    """Only 0 / 1 / 2 / 100 (a percent) and the two report windows may appear as numbers; 10, 9, 20, 21, 50, 150 never."""
    nums = {n.value for n in ast.walk(_tree())
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)}
    assert nums <= {0, 1, 2, 100, F.DEFAULT_ETF_SESSIONS, F.DEFAULT_MIN_BARS}, nums
    for typed in (9, 10, 20, 21, 50, 150):
        assert typed not in nums


def test_no_claim_of_profit_and_no_banned_words():
    text = SCRIPT.read_text().lower()
    assert "bounce" not in text and not EDGE.search(text)
    for claim in ("profitable", "makes money", "wins more", "expectancy", "win rate"):
        assert claim not in text, claim


def test_help_says_read_only_and_counts_only():
    out = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, cwd=str(ROOT),
                         timeout=60)
    assert out.returncode == 0, out.stderr
    flat = " ".join(out.stdout.split())                              # argparse wraps the description
    assert "READ ONLY" in flat and "no write" in flat and "claims nothing about profit" in flat


def test_session_is_required():
    out = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, cwd=str(ROOT), timeout=60)
    assert out.returncode != 0 and "--session" in out.stderr


@pytest.mark.skipif(not A_LANDED, reason="package A's constants not landed yet")
def test_params_are_the_constants_by_name():
    p = F.params()
    assert p["mult"] == LC.LUK_PARABOLIC_ADR_MULT and p["weekly_ema"] == LC.LUK_WEEKLY_EMA
    assert p["adr_n"] == LC.LUK_ADR_SESSIONS and p["look"] == LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS
    assert p["break_ema"] == LC.LUK_SHORT_BREAK_EMA
    assert (p["ema_fast"], p["ema_slow"]) == tuple(LC.LUK_SHORT_PULLBACK_EMAS)
    assert p["tier_emas"] == tuple(LC.LUK_TIER_EMAS)
    for s in tuple(LC.LUK_SHORT_ETFS) + tuple(LC.LUK_SHORT_VEHICLES.values()) + tuple(LC.LUK_INDEX_SYMBOLS):
        assert s in p["etfs"]
    assert len(p["etfs"]) == len(set(p["etfs"]))


# ── the multiple ───────────────────────────────────────────────────────────────────────────────────────────────
def test_ext_mult_hand_checked_week_in_progress_counts():
    """24 flat weeks at 100, then a Monday at 130: weekly 9 EMA = 100 + 0.2 × 30 = 106 (the week in progress is a bar);
    ADR = (1.01 / 0.99 − 1) × 100 = 2.02; (130 / 106 − 1) × 100 ÷ 2.02 = 11.21."""
    m = F.ext_mult(frame([100] * 120 + [130]), P)
    assert m == pytest.approx(round(((130 / 106 - 1) * 100) / 2.02, 2), abs=0.01)
    assert m >= P["mult"]


def test_ext_mult_negatives():
    assert F.ext_mult(frame([100] * 120), P) == 0.0                 # on its weekly EMA → 0, not None
    assert F.ext_mult(frame([100] * 20), P) is None                 # under 9 weekly bars
    assert F.ext_mult(frame([100] * 120, rng=0), P) is None         # ADR 0 → None, never a division
    assert F.ext_mult(None, P) is None
    assert F.ext_mult(frame([100] * 120 + [100.5]), P) < P["mult"]


def test_cut_drops_the_session_and_later():
    df = frame([100] * 10, start="2026-12-14")
    out = F.cut(df, "2026-12-22")
    assert out.index.max() < pd.Timestamp("2026-12-22") and len(out) == 6


# ── the pullback daily test ────────────────────────────────────────────────────────────────────────────────────
def test_pullback_true_after_a_fresh_loss_of_the_50():
    assert F.pullback_ctx(frame(UP + [150, 140, 130, 125, 120]), P) is True


def test_pullback_false_when_under_the_50_longer_than_the_window():
    assert F.pullback_ctx(frame(UP + list(np.linspace(150, 100, 30))), P) is False


def test_pullback_false_above_the_50_and_none_on_a_short_frame():
    assert F.pullback_ctx(frame(UP), P) is False
    assert F.pullback_ctx(frame(UP[:30]), P) is None
    assert F.pullback_ctx(None, P) is None


def test_below_sessions_counts_only_the_closing_run():
    close = pd.Series([5, 1, 1, 5, 1, 1, 1], dtype=float)
    line = pd.Series([3] * 7, dtype=float)
    assert F.below_sessions(close, line, 1) == 3
    assert F.below_sessions(pd.Series([5.0]), pd.Series([3.0]), 1) == 0


# ── tiers ──────────────────────────────────────────────────────────────────────────────────────────────────────
FACTS = [{"tier": "lead", "close": 10, "ema50": 9, "ema150": 8},
         {"tier": "lead", "close": 10, "ema50": 9, "ema150": None},
         {"tier": "lag", "close": 5, "ema50": 9, "ema150": 8},
         {"tier": None, "close": 5, "ema50": None, "ema150": None}]


def test_tiers_old_signature_is_never_fed_the_new_inputs(monkeypatch):
    from chart_maps.luk import tiers as TI
    monkeypatch.setattr(TI, "tier_of", lambda e9, e21, e50: "lead")
    tc = F.tier_counts(FACTS, P)
    assert tc["rebuilt"] is None and tc["lose"] is None
    assert tc["on_file"] == {"lead": 2, "lag": 1, None: 1}


def test_tiers_new_rule_counts_and_lost_tiers(monkeypatch):
    from chart_maps.luk import tiers as TI

    def stub(*, close, ema50, ema150):
        if close is None or ema50 is None or ema150 is None:
            return None
        return "lead" if close > max(ema50, ema150) else "lag" if close < min(ema50, ema150) else "mediocre"
    monkeypatch.setattr(TI, "tier_of", stub)
    tc = F.tier_counts(FACTS, P)
    assert tc["rebuilt"] == {"lead": 1, None: 2, "lag": 1}
    assert tc["lose"] == 1 and tc["lose_lead"] == 1


# ── main, on fakes: reads only ─────────────────────────────────────────────────────────────────────────────────
class _ReadOnlyColl:
    def __init__(self, docs):
        self.docs, self.calls = docs, []

    def find(self, q, proj=None):
        self.calls.append(("find", q))
        return [d for d in self.docs if d.get("date") == q.get("date")]

    def __getattr__(self, name):
        raise AssertionError(f"the count script touched {name}")


class _Store:
    def __init__(self, coll):
        self._c = coll

    def coll(self, name):
        return self._c


def test_main_on_fakes_counts_and_never_writes():
    hot = frame([100] * 120 + [130], start="2026-07-06")
    docs = [{"date": "2026-12-22", "symbol": "HOT", "facts": {"tier": "lead", "close": 130}},
            {"date": "2026-12-22", "symbol": "PEND", "facts": None},
            {"date": "2026-12-21", "symbol": "OLD", "facts": {"tier": "lag"}}]
    coll = _ReadOnlyColl(docs)
    frames = {"AAA": hot, "HOT": hot}
    lines: list = []
    res = F.main("2026-12-22", p=P, store=_Store(coll), frames_fn=lambda syms: {s: frames[s] for s in syms if s in frames},
                 out=lines.append)
    assert coll.calls == [("find", {"date": "2026-12-22"})]
    aaa, bbb = res["etfs"]
    assert aaa["symbol"] == "AAA" and len(aaa["hits"]) == 1 and aaa["hits"][0][1] >= P["mult"]
    assert bbb["rows"] == 0 and bbb["hits"] == []
    nb = res["names"]
    assert nb["stored"] == 1 and nb["judged"] == 1 and nb["hit_days"] == 1 and nb["at_last"] == 1
    assert nb["names_ever"] == 1
    text = "\n".join(lines).lower()
    assert "nothing here says a short pays" in text
    assert "bounce" not in text and not EDGE.search(text)


# ── no Mongo handle (refix 2026-12-22: the host venv crashed with AttributeError on None.find) ────────────────────
class _NoMongoStore:
    def __init__(self):
        self.asked = []

    def coll(self, name):
        self.asked.append(name)
        return None


def _no_frames(syms):
    raise AssertionError("the count script read frames with no Mongo handle")


def test_main_with_no_mongo_handle_answers_one_plain_line_and_stops():
    lines: list = []
    st = _NoMongoStore()
    res = F.main("2026-12-22", p=P, store=st, frames_fn=_no_frames, out=lines.append)
    assert lines == [F.NO_HANDLE]
    assert "no mongo handle" in lines[0].lower()
    assert res["error"] == F.NO_HANDLE
    assert "etfs" not in res and "names" not in res and "tiers" not in res
    assert st.asked


def test_stored_facts_answers_none_without_a_handle_never_raises():
    assert F.stored_facts(_NoMongoStore(), "2026-12-22") is None
    assert F.stored_facts(None, "2026-12-22") is None
    assert F.daily_handle(None) is None


def test_cli_exits_nonzero_with_no_mongo_handle(monkeypatch, capsys):
    from chart_maps.luk import store as LS
    from sepa import prices
    monkeypatch.setattr(LS, "default", lambda: _NoMongoStore())
    monkeypatch.setattr(prices, "bulk_cached_frames", _no_frames)
    monkeypatch.setattr(F, "params", lambda: P)
    assert F._cli(["--session", "2026-12-22"]) == 1
    assert capsys.readouterr().out.strip() == F.NO_HANDLE


def test_cli_exits_zero_when_the_handle_is_there(monkeypatch, capsys):
    from chart_maps.luk import store as LS
    from sepa import prices
    monkeypatch.setattr(LS, "default", lambda: _Store(_ReadOnlyColl([])))
    monkeypatch.setattr(prices, "bulk_cached_frames", lambda syms: {})
    monkeypatch.setattr(F, "params", lambda: P)
    assert F._cli(["--session", "2026-12-22"]) == 0
    assert F.NO_HANDLE not in capsys.readouterr().out
