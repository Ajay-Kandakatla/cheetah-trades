"""🥇 Luk short research — flags, tagged numbers, fingerprints and package-wide word / import guards (2026-12-27)."""
from __future__ import annotations

import ast
import re
from datetime import date
from pathlib import Path

import pytest

from catalysts.medical.reaction import is_market_day
from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.luk import weekly_params as WP
from chart_maps.luk.short_research import flags as SF
from chart_maps.luk.short_research import params as SP
from tests.test_luk_source_guard import EDGE, b_word_lines, import_hits, string_literals

PKG = Path(SP.__file__).resolve().parent
FILES = sorted(PKG.glob("*.py"))
TAGS = ("LUK", "IDEA LUK, RULE MINE", "HOUSE", "ASKED", "MINE")
WRITE_NAMES = re.compile(r"broker|alpaca|order_router|place_order|submit_order", re.I)


def _assignments() -> dict:
    src = (PKG / "params.py").read_text(encoding="utf-8")
    lines = src.splitlines()
    out = {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if not name.startswith("_") and name != "FINGERPRINT_PARTS":
                out[name] = lines[node.lineno - 1]
    return out


def test_both_switches_are_off_and_the_flag_file_imports_nothing():
    assert SF.RECORD_ON is False and SF.DISPLAY_ON is False
    for f in ("flags.py", "__init__.py"):
        tree = ast.parse((PKG / f).read_text(encoding="utf-8"))
        assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))], f


def test_every_number_carries_a_tag_and_says_unmeasured():
    rows = _assignments()
    assert len(rows) > 40
    for name, line in rows.items():
        comment = line.split("# ", 1)[1]
        assert comment.startswith(TAGS), name
        assert comment.rstrip().endswith("UNMEASURED") or "UNMEASURED" in comment, name


def test_reused_numbers_are_the_house_numbers_not_copies():
    assert SP.LIQUID_MIN_USD is WP.LUK_WK_LIQUID_MIN_USD
    assert SP.ROOM_MIN_R is LC.LUK_PARTIAL_R[0]
    assert SP.NO_CHASE_DAY_PCT is LC.LUK_NO_CHASE_PCT
    assert SP.FLUSH_LOOKBACK is LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS
    assert SP.CMP_FLOOR_WEEKS is LC.MEASURE_FLOOR_WEEKS
    assert SP.MEMO_SEC is GC.LEDGER_TODAY_MEMO_SEC
    assert SP.DAILY_EMAS == (9, 21, 50) and SP.WK_LOOKBACK_WEEKS == 5


@pytest.mark.parametrize("name,cite", [
    ("EXIT_TIME_SESSIONS", "0:12:33"), ("EARN_BLOCK_SESSIONS", "YXWBRbXQGBk 20:41"),
    ("EXT_DOWN_MAX_ADR", "YXWBRbXQGBk 35:24"), ("FLUSH_DROP_ADR", "QGPxe8TH27Y 1:00:10"),
    ("FLUSH_WAIT_WEEKS", "QGPxe8TH27Y 1:00:10"), ("EXIT_TARGET_FRAC", "enPWrvGoE60 2:29:54")])
def test_an_idea_of_his_is_never_tagged_as_his_rule(name, cite):
    c = _assignments()[name].split("# ", 1)[1]
    assert c.startswith("IDEA LUK, RULE MINE") and cite in c


def test_the_dollar_volume_cut_is_ours_and_never_his_rule():
    c = _assignments()["LIQUID_MIN_USD"].split("# ", 1)[1]
    assert c.startswith("MINE") and "never a rule on shorts" in c


def test_NEGATIVE_the_fan_page_is_the_source_of_nothing():
    assert "Not by Martin" in (PKG / "params.py").read_text(encoding="utf-8")
    for f in FILES:
        assert "SECOND-HAND" not in f.read_text(encoding="utf-8"), f.name
    for name, line in _assignments().items():
        assert not re.search(r"\b\d{1,2} (Oct|Nov)\b|martinluk\.com", line.split("# ", 1)[1]), name


def test_the_context_numbers_did_not_move_and_the_exit_moved_with_version_3():
    assert SP.EXIT_VERSION == 3 and SP.HOLDOUT_FROM == "2026-12-28"       # version 3 = the split lookup, before the start
    assert {p: SP.fingerprint(p) for p in ("context", "exit")} == {"context": "38219c1e02bf", "exit": "a7cbb10f3a4e"}


def test_the_exit_numbers_are_frozen_and_the_holdout_starts_on_a_market_day():
    assert SP.fingerprint("exit") == SP.EXIT_FP_FROZEN
    assert is_market_day(date.fromisoformat(SP.HOLDOUT_FROM))
    keys = [v[0] for v in SP.EXIT_VARIANTS]
    assert SP.EXIT_BASE == keys[0] and SP.EXIT_PRIMARY in keys[1:] and len(set(keys)) == len(keys)


@pytest.mark.parametrize("part,other", [("exit", "context"), ("context", "exit")])
def test_a_fingerprint_moves_with_its_own_numbers_only(monkeypatch, part, other):
    own = set(SP.FINGERPRINT_PARTS[part]) - set(SP.FINGERPRINT_PARTS[other])
    base = {p: SP.fingerprint(p) for p in (part, other)}
    for name in sorted(own):
        with monkeypatch.context() as m:
            m.setattr(SP, name, "moved")
            assert SP.fingerprint(part) != base[part], name
            assert SP.fingerprint(other) == base[other], name


def test_a_shared_level_number_moves_both_and_an_engine_number_moves_context(monkeypatch):
    base = {p: SP.fingerprint(p) for p in ("exit", "context")}
    with monkeypatch.context() as m:
        m.setattr(SP, "SWING_WINDOW", 99)
        assert all(SP.fingerprint(p) != base[p] for p in base)
    with monkeypatch.context() as m:
        m.setattr(LC, "LUK_PARABOLIC_ADR_MULT", 99)
        assert SP.fingerprint("context") != base["context"] and SP.fingerprint("exit") == base["exit"]


def test_negative_switches_seed_and_transport_move_no_fingerprint(monkeypatch):
    base = {p: SP.fingerprint(p) for p in ("exit", "context")}
    monkeypatch.setattr(SF, "RECORD_ON", True)
    monkeypatch.setattr(SF, "DISPLAY_ON", True)
    for n in ("CMP_SEED", "MEMO_SEC", "RECORD_BUDGET_SEC", "HOLDOUT_FROM", "EXIT_FP_FROZEN"):
        monkeypatch.setattr(SP, n, "x")
    assert {p: SP.fingerprint(p) for p in base} == base


@pytest.mark.parametrize("path", FILES, ids=[f.name for f in FILES])
def test_package_words_and_imports(path):
    src = path.read_text(encoding="utf-8")
    assert b_word_lines(src) == []
    assert [s for s in string_literals(src) if EDGE.search(s)] == []
    assert import_hits(src) == []
    mods = [a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import) for a in n.names]
    mods += [n.module or "" for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)]
    assert not [m for m in mods if WRITE_NAMES.search(m)]


def test_the_doc_carries_the_sources_the_frozen_numbers_and_no_banned_word():
    doc = (PKG.parents[3] / "docs" / "luk" / "luk_short_research_2026_12_27.md").read_text(encoding="utf-8")
    for x in ("`YXWBRbXQGBk` 20:41", "`YXWBRbXQGBk` 35:24", "`QGPxe8TH27Y` 1:00:10", "`enPWrvGoE60` 2:29:54",
              "`QGPxe8TH27Y` 29:48", SP.fingerprint("context"), SP.EXIT_FP_FROZEN, SP.HOLDOUT_FROM, "UNMEASURED"):
        assert x in doc, x
    assert "gap-down into prior swing lows" in doc and "the resting level is ours" in doc
    assert "SECOND-HAND" not in doc and b_word_lines(doc) == [] and not EDGE.search(doc)
