"""🔭 Every analyst chip says whose opinion it is, with the rating month (2026-12-31).

Ajay: "Make every analyst chip explicitly say Analyst: bullish (or respective rating)". Pure: no store, no network, no clock.
The rating label is COPIED; these tests pin that the relabel changed words only — no state, tone, band or number."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sepa import analyst_targets as AT

FIX = json.loads((Path(__file__).parent / "fixtures" / "analyst_targets_math_2026_12_27.json").read_text(encoding="utf-8"))
KNOWN = {"state": "known", "label": "Bullish", "period": "2026-12-01", "old": False}
STATES = ("ok", "unverified", "scale_unverified", "quarantined", "fetch_failed", "no_target", "no_copy", "no_price", "no_data")


def block(state, rating=KNOWN, **kw):
    return dict({"state": state, "rating": rating, "target": {"mean": 10.0, "fetched_day": "2026-12-25"},
                 "math": {"discount_text": "70.0% below"}, "flags": []}, **kw)


@pytest.mark.parametrize("state", STATES)
def test_every_state_leads_with_analyst_in_both_forms(state):
    out = AT.chip(block(state))
    assert out["text"].startswith("🔭 Analyst:") and out["compact"].startswith("🔭 Analyst:")
    assert len(out["compact"]) <= AT.COMPACT_MAX_CHARS


@pytest.mark.parametrize("label", ["Very Bullish", "Bullish", "Neutral", "Bearish", "Very Bearish"])
def test_the_respective_rating_is_copied_with_its_month(label):
    out = AT.chip(block("no_copy", dict(KNOWN, label=label)))
    assert out["text"] == "🔭 Analyst: %s (2026-12) · target not copied" % label
    assert out["compact"] == "🔭 Analyst: %s · not copied" % label


def test_the_title_says_it_is_an_opinion_and_not_the_chart_or_an_entry_read():
    for state in STATES[:-1]:
        t = AT.chip(block(state, price={"value": 3.0, "as_of": "2026-12-24"}))["title"]
        assert t.startswith("Analyst opinion (broker consensus). Not the chart trend, not an entry verdict.")


def test_NEG_an_unknown_rating_never_prints_a_label_or_a_month():
    for rating in (None, {}, {"state": "unknown", "label": "Bullish", "period": "2026-12-01"}, {"state": "known", "label": None}):
        out = AT.chip(block("ok", rating))
        assert out["text"].startswith("🔭 Analyst: rating ? · PT") and "Bullish" not in out["text"] and "(20" not in out["text"]
        assert out["compact"] == "🔭 Analyst: rating ? · 70.0% below"


def test_NEG_a_stale_rating_says_old_beside_its_month():
    old = dict(KNOWN, period="2026-06-01", old=True, period_age_days=209)
    out = AT.chip(block("ok", old))
    assert out["text"].startswith("🔭 Analyst: Bullish (2026-06, old) · PT")
    assert "old" not in AT.chip(block("ok"))["text"]


def test_NEG_a_known_rating_with_no_month_says_so():
    out = AT.chip(block("ok", dict(KNOWN, period=None)))
    assert out["text"].startswith("🔭 Analyst: Bullish (month ?) · PT")


def test_NEG_no_data_is_unknown_never_a_rating():
    out = AT.chip(None)
    assert (out["text"], out["compact"], out["tone"]) == ("🔭 Analyst: no data on file", "🔭 Analyst: no data", "muted")
    assert "Unknown, not a low rating" in out["title"]


def test_NEG_the_relabel_changed_no_state_or_tone():
    """Words only: the tone of every fixture chip is the one pinned before the relabel, and no good tone exists."""
    for c in FIX["chips"]:
        out = AT.chip(c["block"])
        assert (out["state"], out["tone"]) == (c["block"]["state"], c["tone"]) and out["tone"] in ("muted", "warn")


def test_NEG_a_bullish_rating_never_raises_the_tone():
    for label in ("Very Bullish", "Bullish"):
        assert AT.chip(block("ok", dict(KNOWN, label=label)))["tone"] == "muted"
