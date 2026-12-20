"""📝 Surge and breakout notes (2026-12-20) — the ⓘ Rules section, WP be-chart tests 41-44.

The section's picks ARE `chart_maps.dm_surges.rules_lines()` (the fold's lines, every number from that
module's constants), served under `dm_surge_notes`, which sits right after `key_levels` and right before
`zone_pad` so the zone_pad → … → short_interest chain pins stay put. Positive AND negative.
"""
from __future__ import annotations

import inspect
import io
import re
import tokenize

from chart_maps import dm_surges as DS
from chart_maps import dual_momentum_tab as DMT
from supply_demand import rules_info as RI

KEY = "dm_surge_notes"
CHAIN = ("zone_pad", "qqq_flow", "long_term", "luk", "stockfessor", "doji_sweep", "high_beta",
         "gajjala", "fallen", "drop10", "short_interest")


def test_41_the_key_sits_between_key_levels_and_zone_pad_and_the_chain_holds():
    keys = RI.SECTION_KEYS
    assert keys.count(KEY) == 1
    i = keys.index(KEY)
    assert keys[i - 1] == "key_levels" and keys[i + 1] == "zone_pad"
    j = keys.index("zone_pad")
    assert keys[j:j + len(CHAIN)] == CHAIN
    assert tuple(RI.sections()) == RI.SECTION_KEYS


def test_42_the_section_is_the_rules_lines():
    sec = RI.sections()[KEY]
    assert sec["title"] == f"{DS.BOARD_HEADLINE_WORDS} — {DMT.MARK} Dual Momentum charts"
    assert sec["emoji"] == DS.MARK
    assert sec["picks"] and len(sec["picks"]) <= 8 and sec["stops"]
    assert sec["picks"] == DS.rules_lines()
    assert DS.UNMEASURED_LINE in sec["picks"]
    assert all(isinstance(x, str) and x for x in sec["picks"] + sec["stops"] + sec["alerts"])
    assert sec["note"] == RI._DISCLAIMER


def test_43_NEG_no_numeric_literal_in_the_source_and_no_banned_word():
    src = inspect.getsource(RI._dm_surge_notes_section)
    nums = [t.string for t in tokenize.generate_tokens(io.StringIO(src).readline)
            if t.type == tokenize.NUMBER]
    assert nums == []
    sec = RI.sections()[KEY]
    # the section's OWN lines (the panel-wide `_DISCLAIMER` note is shared by every section)
    text = " ".join([sec["title"]] + sec["picks"] + sec["stops"] + sec["alerts"])
    assert not re.search(r"bounc|because|signal", text, re.I)


def test_44_NEG_a_raising_section_is_absent_and_every_other_still_serves(monkeypatch):
    full = RI.sections()

    def boom():
        raise RuntimeError("section exploded")

    monkeypatch.setattr(RI, "_dm_surge_notes_section", boom)
    secs = RI.sections()
    assert KEY not in secs
    assert tuple(secs) == tuple(k for k in RI.SECTION_KEYS if k != KEY)
    assert set(secs) == set(full) - {KEY}
