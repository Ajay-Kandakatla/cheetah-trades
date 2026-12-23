"""chart_maps/luk/tiers.py — his Lead / Mediocre / Lag watchlists + the small-cap chip (BUILD SPEC luk-tab §3.5,
WP-A1). Since 2026-12-22 (spec luk-shorts §3.3) the tier is the close vs the 50 and 150 EMA; Lead and Lag are STRICT, a
tie → Mediocre. The $-volume chip lives in test_luk_tiers_50_150_2026_12_22.py. NEGATIVES."""
from __future__ import annotations

import ast
import pathlib

import pytest

from chart_maps.luk import constants as LC
from chart_maps.luk import tiers as T


# 2026-12-22 (spec luk-shorts §3.3, Ajay "switch"): the tier is the close vs the daily 50 and 150 EMA — pins moved
@pytest.mark.parametrize("close,e50,e150,want", [
    (12, 11, 10, "lead"),                # above both (50 over 150)
    (12, 10, 11, "lead"),                # above both (150 over 50)
    (9, 10, 11, "lag"),
    (9, 11, 10, "lag"),
    (10.5, 10, 11, "mediocre"),          # between, 50 under 150
    (10.5, 11, 10, "mediocre"),          # between, 50 over 150
    (11, 11, 10, "mediocre"),            # a tie with the 50 — never lead
    (12, 11, 12, "mediocre"),            # a tie with the 150 — never lead
    (10, 10, 11, "mediocre"),            # a tie with the 50 — never lag
    (5, 5, 5, "mediocre"),
    ("12", "11", "10", "lead"),
])
def test_tier_of(close, e50, e150, want):
    assert T.tier_of(close, e50, e150) == want


@pytest.mark.parametrize("args", [(None, 1, 2), (1, None, 2), (1, 2, None), (float("nan"), 1, 2), ("x", 1, 2),
                                  (float("inf"), 1, 2), (3, 1, float("-inf")), (True, 1, 2)])
def test_negative_a_missing_input_is_no_tier(args):
    assert T.tier_of(*args) is None


def test_tier_texts_are_his_words():
    assert T.TIER_TEXT == {"lead": "Lead — above the 50 and the 150 EMA",
                           "mediocre": "Mediocre — between the 50 and the 150 EMA",
                           "lag": "Lag — below the 50 and the 150 EMA"}
    assert [T.tier_text(t) for t in T.TIERS] == [T.TIER_TEXT[t] for t in T.TIERS]
    assert T.tier_text(None) is None and T.tier_text("unknown") is None


def test_small_cap_chip_boundary():
    assert T.small_cap_text(LC.LUK_SMALL_CAP_USD - 1) == "small cap (<$5B) — his second list"
    assert T.small_cap_text(LC.LUK_SMALL_CAP_USD) is None          # strict "<$5B"
    assert T.small_cap_text(LC.LUK_SMALL_CAP_USD * 2) is None


@pytest.mark.parametrize("cap", [None, 0, -1, "x", float("nan")])
def test_negative_an_unknown_cap_is_not_small(cap):
    assert T.small_cap_text(cap) is None


def test_the_chip_follows_the_constant(monkeypatch):
    monkeypatch.setattr(LC, "LUK_SMALL_CAP_USD", 2_000_000_000)
    assert T.small_cap_text(1_500_000_000) == "small cap (<$2B) — his second list"
    assert T.small_cap_text(3_000_000_000) is None


def test_no_number_is_typed_in_the_module():
    tree = ast.parse(pathlib.Path(T.__file__).read_text(encoding="utf-8"))
    nums = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))
            and not isinstance(n.value, bool)}
    assert nums == {0, 1_000_000, 1_000_000_000}                    # zero and the million / billion units only
