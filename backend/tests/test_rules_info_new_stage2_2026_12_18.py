"""🆕 New Stage 2 — the ℹ️ Rules section `sepa_new_stage2` (2026-12-18).

Ajay 2026-12-18: "Can you do a filter for me in SEPA, recently moved from S3 to S2
or S1 to S2 or S4 to S2.. In what ever way but new one. I wanna see recent turned
ones.."

The words are authored ONCE, by sepa.stage_turn.rule_lines(), from the two owner
constants; rules_info serves them under its own key right after `sepa_bounce`
(that section's list is shared with `catalysts`, so nothing is appended there).
NEGATIVE cases carry NEG in their name.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from sepa import stage_turn as ST
from supply_demand import rules_info as RI
from tests import test_sepa_contracts as SC

BACKEND = Path(__file__).resolve().parents[1]
RI_SRC = (BACKEND / "supply_demand" / "rules_info.py").read_text(encoding="utf-8")
KEY = "sepa_new_stage2"


def _text(sec: dict) -> str:
    return " ".join(sec["picks"] + sec["stops"] + sec["alerts"] + [sec["note"]])


def test_key_right_after_sepa_bounce_and_every_chain_pin_holds():
    keys = RI.SECTION_KEYS
    assert keys.count(KEY) == 1
    assert keys.index(KEY) == keys.index("sepa_bounce") + 1 == keys.index("catalysts") - 1
    assert tuple(RI.sections()) == keys
    assert keys.index("qqq_flow") == keys.index("zone_pad") + 1 == keys.index("long_term") - 1
    assert keys[-3:] == ("fallen", "drop10", "short_interest")


def test_house_shape_and_lines_come_from_the_module():
    sec = RI.sections()[KEY]
    assert sec["title"] == "New Stage 2" and sec["emoji"] == "🆕"
    assert sec["picks"] == ST.rule_lines()
    assert len(sec["picks"]) <= 8 and all(isinstance(x, str) and x for x in sec["picks"])
    assert len(sec["stops"]) == 1 and len(sec["alerts"]) == 1
    assert "UNMEASURED" in sec["note"]


def test_built_from_the_constants(monkeypatch):
    monkeypatch.setattr(ST, "NEW_STAGE2_WINDOW_SESSIONS", 7)
    monkeypatch.setattr(ST, "NEW_STAGE2_MIN_SESSIONS_OUT", 4)
    text = _text(RI.sections()[KEY])
    assert "7 sessions" in text and "4 sessions" in text and "11 sessions" in text
    assert "10" not in text                                   # NEG: never a typed number


def test_defaults_are_served():
    text = _text(RI.sections()[KEY])
    w, m = ST.NEW_STAGE2_WINDOW_SESSIONS, ST.NEW_STAGE2_MIN_SESSIONS_OUT
    assert ("no more than %d sessions before the last bar" % w) in text
    assert ("each of the %d sessions" % m) in text
    assert ("all %d sessions back" % (w + m)) in text


def test_payload_serves_exactly_that_key():
    p = RI.payload(KEY)
    assert list(p["sections"]) == [KEY]
    assert KEY in p["keys"]


@pytest.mark.anyio
async def test_route_answers_the_section():
    from supply_demand import api as SA
    res = await SA.supply_demand_rules(section=KEY)
    body = json.loads(res.body)
    assert list(body["sections"]) == [KEY]
    assert body["sections"][KEY]["picks"] == ST.rule_lines()


def test_NEG_wording():
    sec = RI.sections()[KEY]
    text = _text(sec)
    low = text.lower()
    for bad in ("bounce", "today", "minervini", "p.", "%%", "buy signal", "edge"):
        assert bad not in low, bad
    assert not re.search(r"\b39\b", text)
    assert "No push" in " ".join(sec["alerts"])
    assert "not an entry" in " ".join(sec["stops"])


def test_NEG_lazy_import():
    lines = RI_SRC.splitlines()
    imp = [ln for ln in lines if re.search(r"from sepa import stage_turn\b", ln)]
    assert len(imp) == 1 and imp[0].startswith("    "), imp     # inside the function
    assert not [ln for ln in lines if ln.startswith("from sepa") or ln.startswith("import sepa")]
    fn = RI_SRC[RI_SRC.index("def _new_stage2_section()"):]
    fn = fn[:fn.index("\ndef ")]
    assert "from sepa import stage_turn as ST" in fn


def test_NEG_guarded_file_sweep_still_passes():
    bad = SC._attribution_violations(RI_SRC, "backend/supply_demand/rules_info.py")
    assert not bad, bad
    assert "backend/supply_demand/rules_info.py" in SC._GUARDED_FILES


def test_NEG_a_broken_module_breaks_only_loudly_never_types_a_number(monkeypatch):
    """If the module's words change, the served section follows — there is no second copy."""
    monkeypatch.setattr(ST, "rule_lines", lambda: ["sentinel line"])
    assert RI.sections()[KEY]["picks"] == ["sentinel line"]
