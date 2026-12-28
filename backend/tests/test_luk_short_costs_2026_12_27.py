"""🥇 Luk short research — costs.py (spec §3.5, package B, 2026-12-27). Invented prices. NEGATIVES are marked."""
from __future__ import annotations

import re
from datetime import date, datetime

import pytest

from chart_maps.gajjala.ledger import ET, UTC
from chart_maps.luk.short_research import costs as CO
from chart_maps.luk.short_research import exits as EX
from chart_maps.luk.short_research import params as SP

D1, D2 = date(2026, 12, 14), date(2026, 12, 15)
CLAIM = {"id": "x", "date": D1.isoformat(), "symbol": "AAAA", "setup": "pullback_short", "trigger": 50.0, "stop": 51.0,
         "fill_px": 50.0, "fill_t": datetime(2026, 12, 14, 10, 0, tzinfo=ET).astimezone(UTC).isoformat()}
BANNED = re.compile(r"\b(total|net|at most|known)\b", re.I)


def leg(frac, px, why, d=D1, hh=11) -> dict:
    return {"frac": frac, "px": px, "why": why, "res": "1m",
            "t": datetime(d.year, d.month, d.day, hh, 0, tzinfo=ET).astimezone(UTC).isoformat()}


THIRD, REST = 1 / 3, 2 / 3


@pytest.mark.parametrize("legs,after", [
    ([leg(1, 50.3, "ema9_close", D2)], -0.384),
    ([leg(THIRD, 47.5, "target"), leg(REST, 50.3, "ema9_close", D2)], 0.566),
    ([leg(THIRD, 47.5, "target"), leg(REST, 46.9, "gap_cover", D2)], 2.835),
    ([leg(1, 48.9, "time_limit", D2)], 1.018),
    ([leg(1, 51.0, "stop")], -1.085),
    ([leg(1, 52.4, "stop_gap", D2)], -2.486)])
def test_the_worked_table_after_assumed_costs(legs, after):
    assert round(CO.cost_of(CLAIM, legs)["after_r"], 3) == after


def test_fees_and_slippage_add_up_to_gross_less_after():
    legs = [leg(THIRD, 47.5, "target"), leg(REST, 46.9, "gap_cover", D2)]
    c = CO.cost_of(CLAIM, legs)
    gross = sum(x["frac"] * (50.0 - x["px"]) for x in legs)
    assert gross - c["after_r"] == pytest.approx(c["fees_r"] + c["slip_r"])
    assert c["fees_r"] == pytest.approx(0.0171 / 100 * 50, abs=1e-4)
    assert sum(p["r"] for p in c["parts"]) == pytest.approx(c["fees_r"] + c["slip_r"])


def test_slippage_is_charged_once_per_fill_and_not_on_a_target():
    legs = [leg(THIRD, 47.5, "target"), leg(REST, 46.9, "gap_cover", D2)]
    parts = CO.cost_of(CLAIM, legs)["parts"]
    assert [p["key"] for p in parts] == ["fees", "slip_entry", "slip_target", "slip_gap_cover"]
    by = {p["key"]: p["r"] for p in parts}
    assert by["slip_target"] == 0
    assert by["slip_entry"] == pytest.approx(SP.ENTRY_SLIP_PCT / 100 * 50)
    assert by["slip_gap_cover"] == pytest.approx(REST * SP.GAP_SLIP_PCT / 100 * 46.9)


def test_every_cover_kind_the_engine_makes_has_a_slippage_rule(monkeypatch):
    for why in EX.WHYS:
        CO.cost_of(CLAIM, [leg(1, 49.0, why)])
    monkeypatch.setattr(SP, "GAP_SLIP_PCT", 1.0)                # the gap number is read by name, on gap covers only
    assert CO.cost_of(CLAIM, [leg(1, 50.0, "stop_gap")])["slip_r"] == pytest.approx(0.025 + 0.5)
    assert CO.cost_of(CLAIM, [leg(1, 50.0, "stop")])["slip_r"] == pytest.approx(0.025 + 0.05)


def test_an_r_that_is_a_sliver_of_price_makes_costs_large():
    tight = dict(CLAIM, stop=50.15)                             # R = 0.3% of price
    c = CO.cost_of(tight, [leg(1, 50.15, "stop")])
    assert c["fees_r"] + c["slip_r"] > 0.5


# ── NEGATIVE: what is not on file ─────────────────────────────────────────────────────────────────────────────────
def test_negative_the_spread_is_always_listed_and_never_zero():
    for legs, mark in (([leg(1, 49.0, "stop")], None), ([], 49.0), ([], None)):
        c = CO.cost_of(CLAIM, legs, open_px=mark)
        assert "spread" in c["unknown"]
        assert not [p for p in c["parts"] if "spread" in p["key"]]


@pytest.mark.parametrize("legs,mark,overnight", [
    ([leg(1, 49.0, "stop")], None, False),
    ([leg(1, 49.0, "ema9_close", hh=16)], None, False),
    ([leg(THIRD, 47.5, "target"), leg(REST, 49.0, "stop", D2)], None, True),
    ([leg(1, 49.0, "stop", D2)], None, True),
    ([leg(THIRD, 47.5, "target")], 48.0, True),
    ([dict(leg(1, 49.0, "ema9_close"), t=None)], None, True),
    ([dict(leg(1, 49.0, "ema9_close"), t=D1.isoformat())], None, False),
    ([dict(leg(1, 49.0, "ema9_close"), t=D2.isoformat())], None, True)])
def test_negative_borrow_is_unknown_overnight_and_not_listed_the_same_day(legs, mark, overnight):
    c = CO.cost_of(CLAIM, legs, open_px=mark)
    assert ("borrow" in c["unknown"]) is overnight
    assert not [p for p in c["parts"] if "borrow" in p["key"]]


def test_an_open_remainder_is_charged_as_a_market_cover_at_the_mark():
    a = CO.cost_of(CLAIM, [leg(THIRD, 47.5, "target")], open_px=48.0)
    b = CO.cost_of(CLAIM, [leg(THIRD, 47.5, "target"), leg(REST, 48.0, "time_limit", D2)])
    assert a["after_r"] == pytest.approx(b["after_r"]) and a["slip_r"] == pytest.approx(b["slip_r"])


def test_negative_size_left_without_a_mark_has_no_result():
    c = CO.cost_of(CLAIM, [leg(THIRD, 47.5, "target")])
    assert c["after_r"] is None and c["slip_r"] is None and c["fees_r"] > 0
    assert all(g["after_r"] is None for g in CO.grid(CLAIM, [leg(THIRD, 47.5, "target")]))


def test_a_mark_changes_nothing_once_all_is_covered():
    legs = [leg(1, 49.0, "stop")]
    assert CO.cost_of(CLAIM, legs, open_px=10.0) == CO.cost_of(CLAIM, legs)


def test_the_grid_takes_one_assumed_spread_per_trade():
    legs = [leg(THIRD, 47.5, "target"), leg(REST, 46.9, "gap_cover", D2)]
    after, rows = CO.cost_of(CLAIM, legs)["after_r"], CO.grid(CLAIM, legs)
    assert [g["spread_pct"] for g in rows] == list(SP.COST_SPREAD_GRID_PCT)
    for g in rows:
        assert after - g["after_r"] == pytest.approx(g["spread_pct"] / 100 * 50)


@pytest.mark.parametrize("claim,legs", [
    (dict(CLAIM, stop=50.0), [leg(1, 49.0, "stop")]),
    (dict(CLAIM, fill_px=None), [leg(1, 49.0, "stop")]),
    (dict(CLAIM, fill_px=0), [leg(1, 49.0, "stop")]),
    (CLAIM, [leg(1, 49.0, "hope")]),
    (CLAIM, [leg(REST, 49.0, "stop"), leg(REST, 49.0, "stop")])])
def test_negative_junk_raises(claim, legs):
    with pytest.raises(ValueError):
        CO.cost_of(claim, legs)


def test_negative_no_key_or_word_claims_a_bound():
    def words(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield k
                yield from words(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                yield from words(v)
        elif isinstance(x, str):
            yield x

    legs = [leg(THIRD, 47.5, "target")]
    said = list(words(CO.cost_of(CLAIM, legs, open_px=48.0))) + list(words(CO.grid(CLAIM, legs, open_px=48.0)))
    said.append(CO.NOT_MODELLED_TEXT)
    assert [w for w in said if BANNED.search(w.replace("_", " "))] == []
    assert BANNED.search("net r") and BANNED.search("at most 1R")   # the guard itself bites
