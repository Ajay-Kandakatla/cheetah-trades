"""🚦 QQQ flow — the ℹ️ rules-page line (spec qqqflow §4.5 / C15, 2026-12-07).

`supply_demand.rules_info._qqq_flow_lines()` on the `_tape_control_lines` pattern: every number is read from
orderflow.qqq_flow / qqq_flow_ledger / qqq_basket / tape / quotes / darkpool; no numeric literal and no date in the
source (the AST walk of tests/test_tape_control_registry.py); its own section, NOT appended to "alerts"; a broken
qqq_flow import drops only its lines; NEGATIVE: it never names a ringing kind (alert / push / notif).
"""
from __future__ import annotations

import ast
import builtins
import inspect
import json
import re

import pytest

from orderflow import darkpool as DP
from orderflow import qqq_basket as QB
from orderflow import qqq_flow as QF
from orderflow import qqq_flow_ledger as QL
from orderflow import quotes as QT
from orderflow import tape as TP
from supply_demand import rules_info as RI

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
RINGING = re.compile(r"alert|push|notif|\bring", re.I)


def _blob(sec: dict) -> str:
    return " ".join([sec["title"]] + sec["picks"] + sec["stops"] + sec["alerts"] + [sec["note"]])


def _numeric_literals(fn) -> list:
    tree = ast.parse(inspect.getsource(fn).lstrip())
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
            and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)]


# ── shape and place ──────────────────────────────────────────────────────────
def test_its_own_section_between_zone_pad_and_long_term_and_every_chain_pin_holds():
    keys = RI.SECTION_KEYS
    assert keys.count("qqq_flow") == 1
    assert keys.index("qqq_flow") == keys.index("zone_pad") + 1 == keys.index("long_term") - 1
    assert keys.index("long_term") == keys.index("luk") - 1                  # test_rules_info_long_term.py
    assert keys[-3:] == ("fallen", "drop10", "short_interest")                # test_fallen_tab.py:879
    assert tuple(RI.sections()) == keys                                      # test_rules_info.py:30


def test_the_section_has_the_house_shape():
    sec = RI.sections()["qqq_flow"]
    assert sec["emoji"] == QF.MARK and sec["title"]
    assert sec["picks"] == RI._qqq_flow_lines() and 0 < len(sec["picks"]) <= 8
    assert sec["stops"] and len(sec["stops"]) <= 6 and sec["alerts"] == []
    assert QF.LABEL in sec["note"]


def test_NEGATIVE_not_appended_to_the_alerts_section():
    alerts = RI.sections()["alerts"]["alerts"]
    assert not any(QF.MARK in a or "QQQ flow" in a for a in alerts)
    assert len(alerts) == len(RI._non_zone_push_lines()) + len(RI._tape_control_lines())


# ── what it says, built from the constants ──────────────────────────────────
def test_the_lines_say_owner_only_display_only_unmeasured_and_the_rules():
    text = " ".join(RI._qqq_flow_lines())
    assert "owner-only" in text and "display only" in text and QF.LABEL in text
    assert f"last {TP.LATE_WINDOW_MIN} minutes must agree" in text
    assert f"{DP.BLOCK_MIN_SHARES:,}+ shares or ${DP.BLOCK_MIN_DOLLARS:,.0f}+" in text
    assert f"from {QF._hm_s(QF.TAPE_OPEN)} ET" in text
    assert f"{QF._hm_s(QT.SESSION_START)}–{QF._hm_s(QT.SESSION_END)} prints are sided at the bid / ask" in text
    assert f"{QF._hm_s(QF.RIDER_FIRST_HM)}–{QF._hm_s(QF.RIDER_LAST_HM)} ET" in text
    assert " · ".join(QL.SLOTS) in text
    slot, arm, _ = QL.PRIMARY_CELL
    assert f"the {slot} {arm} read" in text and f"{QL.N_CELLS} cells" in text
    assert f"Below {QL.MIN_GRADED} graded days" in text
    assert f"its {QB.BASKET_N} heaviest" in text
    for k in QB.GROUP_SHOW:
        assert QB.GROUP_LABELS[k] in text
    for w in QF.READ_WORDS[:3]:
        assert w in text
    assert "No dead band" in text


@pytest.mark.parametrize("mutate, expect", [
    ("late", "last 45 minutes must agree"),
    ("block", "25,000+ shares"),
    ("slots", "09:45 · 15:00 ET"),
    ("primary", "the 15:00 qqq read"),
    ("basket", "its 15 heaviest"),
    ("tape_open", "from 09:30 ET"),
])
def test_a_moved_constant_moves_the_line(monkeypatch, mutate, expect):
    if mutate == "late":
        monkeypatch.setattr(TP, "LATE_WINDOW_MIN", 45)
    elif mutate == "block":
        monkeypatch.setattr(DP, "BLOCK_MIN_SHARES", 25_000)
    elif mutate == "slots":
        monkeypatch.setattr(QL, "SLOTS", ("09:45", "15:00"))
    elif mutate == "primary":
        monkeypatch.setattr(QL, "PRIMARY_CELL", ("15:00", "qqq", "next_open"))
    elif mutate == "basket":
        monkeypatch.setattr(QB, "BASKET_N", 15)
    elif mutate == "tape_open":
        monkeypatch.setattr(QF, "TAPE_OPEN", (9, 30))
    assert expect in " ".join(RI._qqq_flow_lines())


def test_NEGATIVE_no_numeric_literal_and_no_date_in_the_source():
    for fn in (RI._qqq_flow_lines, RI._qqq_flow_section):
        assert _numeric_literals(fn) == [], fn.__name__
        assert not DATE_RE.search(inspect.getsource(fn)), fn.__name__


def test_NEGATIVE_every_number_printed_comes_from_a_constant():
    text = " ".join(RI._qqq_flow_lines())
    assert not DATE_RE.search(text)
    allowed = {str(QB.BASKET_N), str(TP.LATE_WINDOW_MIN), str(QF.BUCKET_SEC // 60), "%g" % QT.MIN_USEFUL_COVERAGE_PCT,
               str(QL.N_CELLS), str(QL.MIN_GRADED), str(len(QL.CONTROL_ARMS))}
    allowed |= set(re.findall(r"\d+", f"{DP.BLOCK_MIN_SHARES:,} {DP.BLOCK_MIN_DOLLARS:,.0f}"))
    allowed |= set(re.findall(r"\d+", " ".join(QL.SLOTS)))
    for hm in (QF.TAPE_OPEN, QF.RIDER_FIRST_HM, QF.RIDER_LAST_HM, QT.SESSION_START, QT.SESSION_END):
        allowed |= set(re.findall(r"\d+", QF._hm_s(hm)))
    printed = set(re.findall(r"\d+", text))
    assert printed <= allowed, printed - allowed


def test_NEGATIVE_the_section_never_names_a_ringing_kind():
    sec = RI.sections()["qqq_flow"]
    blob = _blob(sec)
    assert not RINGING.search(blob), RINGING.findall(blob)
    assert "bounc" not in blob.lower()
    assert "%%" not in json.dumps(sec, ensure_ascii=False)


def test_NEGATIVE_no_admin_email_and_no_depth_path_in_the_section():
    blob = _blob(RI.sections()["qqq_flow"])
    assert "@" not in blob and "orderflow.depth" not in blob and "/orderflow/depth" not in blob


# ── a broken import drops only its lines ─────────────────────────────────────
def test_NEGATIVE_a_broken_qqq_flow_import_drops_only_its_lines(monkeypatch):
    before = RI.sections()
    real = builtins.__import__

    def stub_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "orderflow" and fromlist and "qqq_flow" in fromlist:
            raise ImportError("qqq_flow unavailable")
        if name == "orderflow.qqq_flow":
            raise ImportError("qqq_flow unavailable")
        return real(name, globals, locals, fromlist, level)
    monkeypatch.setattr(builtins, "__import__", stub_import)
    assert RI._qqq_flow_lines() == []
    after = RI.sections()
    monkeypatch.setattr(builtins, "__import__", real)
    assert "qqq_flow" not in after
    assert tuple(after) == tuple(k for k in RI.SECTION_KEYS if k != "qqq_flow")
    assert after["alerts"] == before["alerts"] and after["long_term"]["title"] == before["long_term"]["title"]


def test_NEGATIVE_a_broken_ledger_import_drops_only_its_lines(monkeypatch):
    real = builtins.__import__

    def stub_import(name, globals=None, locals=None, fromlist=(), level=0):
        if (name == "orderflow" and fromlist and "qqq_flow_ledger" in fromlist) or name == "orderflow.qqq_flow_ledger":
            raise ImportError("ledger unavailable")
        return real(name, globals, locals, fromlist, level)
    monkeypatch.setattr(builtins, "__import__", stub_import)
    lines = RI._qqq_flow_lines()
    after = RI.sections()
    monkeypatch.setattr(builtins, "__import__", real)
    assert lines == [] and "qqq_flow" not in after and "zone_pad" in after and "long_term" in after
