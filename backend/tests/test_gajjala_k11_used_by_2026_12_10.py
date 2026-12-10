"""K11 link (2026-12-10, bnftab "baseline" refix): `K11_MIN_SESSION_VOLUME` is GG-tagged in constants.py — its comment
quotes U5's rule ("1M is a floor … it must SUSTAIN") — but no Playbook item named it in `used_by`, so
`test_gajjala_verified_rules.py::test_used_by_and_constants_pin_both_ways` was red on main (ae873c0f) too. The fix is the
link only: U5 (the item the comment quotes) now names K11 beside SCAN_MIN_VOLUME. No number, rule or gate moves —
K11 stays the one 1M scanner floor (`K11_MIN_SESSION_VOLUME = SCAN_MIN_VOLUME`).

The helpers are imported from the contract file, never retyped.
"""
import copy
from pathlib import Path

from chart_maps.gajjala import constants as GC
from tests.test_gajjala_verified_rules import (_constant_names, _gg_constants, _link_problems, _problems, _rules,
                                               doc)  # noqa: F401  (doc is the shared fixture)


def _u5(d):
    return next(r for r in _rules(d) if r["id"] == "U5")


def test_k11_is_gg_tagged_and_linked_from_u5(doc):
    assert "K11_MIN_SESSION_VOLUME" in _gg_constants()
    assert _u5(doc)["used_by"] == ["SCAN_MIN_VOLUME", "K11_MIN_SESSION_VOLUME"]
    assert _link_problems(doc, _constant_names(), _gg_constants()) == []
    assert _problems(doc) == []


def test_k11_is_still_the_one_scanner_floor():
    assert GC.K11_MIN_SESSION_VOLUME == GC.SCAN_MIN_VOLUME == 1_000_000


def test_u5_quotes_what_the_k11_comment_cites(doc):
    src = Path(GC.__file__).read_text(encoding="utf-8")
    line = next(ln for ln in src.splitlines() if ln.startswith("K11_MIN_SESSION_VOLUME"))
    assert "1M is a floor" in line and "1M is a floor" in _u5(doc)["rule"]
    assert "SUSTAIN" in line and "SUSTAIN" in _u5(doc)["rule"]


# ── NEGATIVES ────────────────────────────────────────────────────────────────────────────────────────────────────


def test_NEGATIVE_dropping_k11_from_u5_flags_it(doc):
    d = copy.deepcopy(doc)
    _u5(d)["used_by"] = ["SCAN_MIN_VOLUME"]
    probs = _link_problems(d, _constant_names(), _gg_constants())
    assert "K11_MIN_SESSION_VOLUME: GG-tagged constant with no Playbook item naming it in used_by" in probs


def test_NEGATIVE_misspelt_k11_link_flags_both_ways(doc):
    d = copy.deepcopy(doc)
    _u5(d)["used_by"] = ["SCAN_MIN_VOLUME", "K11_MIN_SESSION_VOL"]
    probs = _link_problems(d, _constant_names(), _gg_constants())
    assert "U5: used_by K11_MIN_SESSION_VOL is not a constant" in probs
    assert any(p.startswith("K11_MIN_SESSION_VOLUME:") for p in probs)


def test_NEGATIVE_u5_printing_a_number_k11_does_not_hold_fails(doc):
    d = copy.deepcopy(doc)
    _u5(d)["numbers"] = "volume ≥ 500,000"
    probs = _link_problems(d, _constant_names(), _gg_constants())
    assert any(p.startswith("U5: number 500,000") for p in probs)


def test_NEGATIVE_u5_printing_the_1m_floor_passes(doc):
    d = copy.deepcopy(doc)
    _u5(d)["numbers"] = "volume ≥ 1,000,000"
    assert _link_problems(d, _constant_names(), _gg_constants()) == []
