"""🇸🇪 Qullamaggie WP-3 review fixes (2026-12-13) — chart_maps.qulla_tab.

1. A TOO_SMALL family (null CIs, null means — the likeliest EP result) reads as its word and its size, never as
   "not available", and one TOO_SMALL family no longer hides the other family's word.
2. The EP plan's catalyst line is OUR cache's text: tagged ENGINEERING with no source, never his words.
3. No EP doc (before the 09:20 pass, or ep-pre failed) serves `ep_empty`, a reason the FE prints.

Ajay 2026-12-13: "I need his setup with scanners and watch list and find stocks like he does and find other pages
where his strategies are mentioned"
"""
from __future__ import annotations

import copy
import json
from datetime import datetime

import pytest

from chart_maps import qulla_tab as QT
from supply_demand import key_levels as KL
from tests.test_qulla_scan_2026_12_13 import TODAY
from tests.test_qulla_tab_2026_12_13 import NOW, _fam, _measured, no_measured, world  # noqa: F401  (fixtures)


def _too_small(n=5, weeks=5):
    """The shape the study writes for a TOO_SMALL family (WP-5 smoke output): every CI null, some means null."""
    return {"word": "TOO_SMALL", "n_candidates": n, "n": n, "weeks": weeks, "symbols": n,
            "r_net": {"ci": None, "mean": -1.22}, "pct_net": {"ci": None, "mean": -1.84},
            "delta": {"ci_symbol": None, "ci_week": None, "mean": -0.13}, "delta_pct": {"ci_week": None, "mean": 1.83},
            "win_pct": 0.0, "stop_pct": 100.0, "median_pct": -1.84, "hold_median": 0.0, "longest_losing_streak": n,
            "skips": {}, "halves": [{"ci": None, "half": "H1", "mean": None, "n": 0}],
            "minus_top": [{"ci": None, "k": 5, "mean": None}],
            "risk_terciles": [{"delta": None, "n": 0, "tercile": 1}], "flags": []}


def _m(breakout, ep):
    m = _measured()
    m["families"] = {"breakout": breakout, "ep": ep}
    return m


# ---------------------------------------------------------------------------
# 1. TOO_SMALL with null CIs
# ---------------------------------------------------------------------------
def test_both_families_too_small_with_null_cis_read_as_too_small():
    got = QT.measured_block(_m(_too_small(5, 5), _too_small(1, 1)))
    assert got["verdict"] is not None
    assert {k: v["word"] for k, v in got["verdict"].items()} == {"breakout": "TOO_SMALL", "ep": "TOO_SMALL"}
    assert got["headline"] == "\U0001F534 Outside Gajjala — breakouts TOO_SMALL · EPs TOO_SMALL."
    assert got["verdict"]["breakout"]["lines"] == ["Breakouts: TOO_SMALL — 5 trades of 5 candidates, 5 weeks, 5 names."]
    assert got["verdict"]["ep"]["lines"] == ["EPs: TOO_SMALL — 1 trades of 1 candidates, 1 weeks, 1 names."]
    blob = json.dumps(got)
    assert "NOT AVAILABLE" not in blob.upper() and "CI" not in " ".join(got["verdict"]["ep"]["lines"])
    assert "-1.22" not in blob and "R a trade" not in blob          # no bare point estimate from a TOO_SMALL family


def test_one_too_small_family_does_not_hide_the_other_word():
    got = QT.measured_block(_m(_fam("LEAD"), _too_small(1, 1)))
    assert got["headline"] == "\U0001F534 Outside Gajjala — breakouts LEAD · EPs TOO_SMALL."
    assert any("+0.12R" in x and "CI" in x for x in got["verdict"]["breakout"]["lines"])
    assert got["verdict"]["ep"]["word"] == "TOO_SMALL"


def test_too_small_prints_its_flags():
    fam = _too_small()
    fam["flags"] = ["r_only"]
    got = QT.measured_block(_m(fam, _too_small()))
    assert got["verdict"]["breakout"]["lines"][-1] == "Flags: r_only."


def test_too_small_served_through_the_measured_file(world, monkeypatch, tmp_path):  # noqa: F811
    f = tmp_path / "m.json"
    f.write_text(json.dumps(_m(_too_small(), _too_small(1, 1)), allow_nan=False))
    monkeypatch.setattr(QT, "MEASURED_FILE", f)
    p = QT.served(now=NOW, db=world)
    assert p["status"] == "ready" and p["verdict"]["ep"]["word"] == "TOO_SMALL"
    assert p["lines"]["measured"][1].startswith("Breakouts: TOO_SMALL — 5 trades")


NEG_TOO_SMALL = [
    lambda f: f.update({"n": None}),                    # counts stay strict
    lambda f: f.update({"weeks": "few"}),
    lambda f: f.pop("symbols"),
    lambda f: f.update({"n_candidates": 2.5}),
    lambda f: f.update({"flags": [1]}),
    lambda f: f.update({"word": "too small"}),          # not a served word after upper-casing
]


@pytest.mark.parametrize("damage", range(len(NEG_TOO_SMALL)))
def test_neg_damaged_too_small_family_is_not_available(damage):
    fam = _too_small()
    NEG_TOO_SMALL[damage](fam)
    got = QT.measured_block(_m(fam, _fam("NULL")))
    assert got["verdict"] is None and got["headline"] == QT.HEADLINE_NOT_AVAILABLE
    assert got["lines"] == [QT.NOT_AVAILABLE_LINE]


@pytest.mark.parametrize("word", ["EDGE", "LEAD", "NULL", "INVERTED"])
def test_neg_a_null_ci_on_a_sized_word_is_still_damaged(word):
    fam = _too_small()
    fam["word"] = word                                   # null CIs are accepted ONLY for TOO_SMALL
    got = QT.measured_block(_m(fam, _fam("NULL")))
    assert got["verdict"] is None and got["headline"] == QT.HEADLINE_NOT_AVAILABLE


# ---------------------------------------------------------------------------
# 2. the catalyst line is ours
# ---------------------------------------------------------------------------
def _cat_line(row):
    lines = QT.ep_plan(row)
    got = [x for x in lines if x["text"].startswith("Catalyst")]
    assert len(got) == 1
    return got[0], lines


@pytest.mark.parametrize("cat", [{"kind": "8-K", "text": "Q3 beat", "url": "https://x"}, None, {"text": "  "},
                                 {"text": 5}])
def test_catalyst_line_is_engineering_with_no_source(cat):
    line, lines = _cat_line({"catalyst": cat, "adr_pct": 6.0, "last": 10.0, "stop_floor": 9.1})
    assert line["tag"] == "ENGINEERING" and line["url"] is None
    want = "Catalyst on file: Q3 beat" if cat and cat.get("text") == "Q3 beat" else QT.CATALYST_NONE
    assert line["text"] == want


def test_neg_his_own_ep_lines_keep_his_tag():
    _line, lines = _cat_line({"catalyst": None, "prior_gaps": ["2026-10-01 +12%"]})
    assert lines[0]["tag"] == "STATED" and lines[0]["url"] == QT._src("ep_post") and lines[0]["url"]
    prior = [x for x in lines if x["text"].startswith("Prior gap")]
    assert prior and prior[0]["tag"] == "STATED" and prior[0]["url"] == QT._src("ep_post")


# ---------------------------------------------------------------------------
# 3. no EP doc -> a served reason
# ---------------------------------------------------------------------------
def test_ep_absent_on_a_market_day_names_the_day(world, no_measured):  # noqa: F811
    mon = datetime(2026, 12, 14, 9, 0, tzinfo=KL.ET)
    p = QT.served(now=mon, db=world)
    assert p["ep"] is None and p["ep_empty"] == "No premarket EP pass yet for 2026-12-14."


def test_ep_doc_without_a_pre_pass_serves_the_reason(world, no_measured):  # noqa: F811
    db = copy.deepcopy(world)
    db["qulla_ep"].docs[TODAY.isoformat()].pop("pre")
    p = QT.served(now=NOW, db=db)
    assert p["ep"] is None and p["ep_empty"] == f"No premarket EP pass yet for {TODAY.isoformat()}."


def test_ep_absent_on_a_closed_day_with_no_doc(world, no_measured):  # noqa: F811
    db = copy.deepcopy(world)
    db["qulla_ep"].docs.clear()
    sat = datetime(2026, 12, 12, 11, 0, tzinfo=KL.ET)
    p = QT.served(now=sat, db=db)
    assert p["ep"] is None and p["ep_empty"] == "No premarket EP pass on file."


def test_neg_ep_present_serves_no_absent_reason(world, no_measured):  # noqa: F811
    p = QT.served(now=NOW, db=world)
    assert p["ep"] is not None and p["ep_empty"] is None


def test_neg_error_payload_carries_the_key_as_none(no_measured):  # noqa: F811
    class Boom:
        def __getitem__(self, _):
            raise RuntimeError("down")
    p = QT.served(now=NOW, db=Boom())
    assert p["status"] == "error" and "ep_empty" in p and p["ep_empty"] is None
