"""🔭 Analyst targets, the pure half (`sepa/analyst_targets.py`) — spec analyst-targets rev 3, WP-1 (2026-12-27).

Formulas, band edges, sections (a re-fetch never makes a name look recent), analyst actions (0 = not given), the
split / price basis, the live jump, coverage, rating, flags and the chip words. No database, no network, no clock.
"""
from __future__ import annotations

import ast
import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from sepa import analyst_targets as AT

HERE = Path(__file__).resolve().parent
FIX = json.loads((HERE / "fixtures" / "analyst_targets_math_2026_12_27.json").read_text(encoding="utf-8"))
SRC = Path(AT.__file__).read_text(encoding="utf-8")
TODAY = date(2026, 12, 27)
JUMP, WINDOW = 1.35, 90
BANNED = ("intrinsic", "fair value", "undervalued", "cheap", "bargain", "a+", "bounce", "will reach", "likely",
          "hit rate", "current")
NAN, INF = float("nan"), float("inf")
CHECKED = re.compile(r"split (basis )?check|checked (split|name)|basis checked", re.I)      # follow-up spec §5 F1


def ago(n):
    return (TODAY - timedelta(days=n)).isoformat()


def at(day, hour=12, minute=0, second=0):
    return datetime.fromisoformat(day).replace(hour=hour, minute=minute, second=second, tzinfo=timezone.utc).timestamp()


def z(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rec(rows=(), since="2026-01-01", read_at="2026-12-26T12:00:00Z", status="ok"):
    return {"status": status, "since": since, "read_at": read_at, "rows": list(rows)}


def split(day, fr, to):
    return {"execution_date": day, "split_from": fr, "split_to": to}


def basis(**kw):
    a = dict(fetched_at=at("2026-12-20"), fetched_day="2026-12-20", latest_action_day="2026-12-01", price_at_copy=10.0,
             close_on_copy_day=10.0, glitch=False, split_doc=rec(), max_jump=JUMP, window_days=WINDOW, today=TODAY)
    a.update(kw)
    return AT.basis(**a)


def act(day, prior=None, new=None, action="main", firm="Firm"):
    return {"date": day, "firm": firm, "action": action, "from_grade": "Hold", "to_grade": "Buy", "prior_pt": prior,
            "new_pt": new}


def analyst(**kw):
    a = {"available": True, "score_0_10": 7.5, "label": "Bullish", "firms_consolidated": 12,
         "distribution": {"strongBuy": 4, "buy": 5, "hold": 2, "sell": 1, "strongSell": 0, "bullish_pct": 75.0},
         "history": [{"period": "2026-11-01", "score": 7.0}, {"period": "2026-12-01", "score": 7.5}]}
    a.update(kw)
    return a


# ── the math ──────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("c", FIX["math"], ids=lambda c: "%s/%s" % (c["price"], c["target"]))
def test_fixture_math(c):
    m = AT.price_target_math(c["price"], c["target"])
    p, t = c["price"], c["target"]
    assert m["ratio"] == pytest.approx(p / t)
    assert m["discount_pct"] == pytest.approx((1 - p / t) * 100)
    assert m["upside_pct"] == pytest.approx((t / p - 1) * 100)
    assert m["midpoint"] == pytest.approx((p + t) / 2)
    assert AT.served_math(m) == c["served"]
    assert AT.band_of(m["ratio"]) == c["band"]


@pytest.mark.parametrize("c", FIX["no_math"], ids=str)
def test_fixture_no_math(c):
    assert AT.price_target_math(c["price"], c["target"]) is None


@pytest.mark.parametrize("bad", [NAN, INF, -INF])
def test_non_finite_is_no_math_and_no_band(bad):
    assert AT.price_target_math(bad, 10) is None
    assert AT.price_target_math(10, bad) is None
    assert AT.band_of(bad) is None
    assert AT.served_math(None) is None


@pytest.mark.parametrize("bad", [None, 0, -0.5, True, "0.3"])
def test_band_of_refuses_a_non_ratio(bad):
    assert AT.band_of(bad) is None


@pytest.mark.parametrize("r,at_edge,below,above", [
    (0.2, "below_60_80", "over_80_below", "below_60_80"),
    (0.4, "below_60_80", "below_60_80", "below_40_60"),
    (0.6, "at_60_80", "below_40_60", "at_60_80"),
    (0.8, "at_60_80", "at_60_80", "below_0_20"),
    (1.0, "at_or_above", "below_0_20", "at_or_above"),
])
def test_band_edges(r, at_edge, below, above):
    assert AT.band_of(r) == at_edge
    assert AT.band_of(r - 1e-9) == at_edge and AT.band_of(r + 1e-9) == at_edge
    assert AT.band_of(r - 1e-5) == below and AT.band_of(r + 1e-5) == above


def test_bands_cover_every_ratio_once_and_labels_come_from_the_constants():
    keys = [k for k, _, _ in AT.BANDS]
    seen = []
    for i in range(1, 2000):
        k = AT.band_of(i / 1000)
        assert k in keys
        if not seen or seen[-1] != k:
            seen.append(k)
    assert seen == keys
    assert [(label, listed) for _, label, listed in AT.BANDS] == [
        ("More than 80% below target", True), ("60–80% BELOW target", True), ("40–60% below target", True),
        ("Price AT 60–80% of target (20–40% below)", True), ("Less than 20% below target", False),
        ("At or above target", False)]
    assert AT.DEFAULT_BAND == "below_60_80"


@pytest.mark.parametrize("d,text", [
    ((1 - 0.4004) * 100, "59.96"), (60.05, "60.05"), (60.1, "60.10"), (60.2, "60.2"), (69.304, "69.3"), (20.04, "20.04"),
    (39.95, "39.95"), (79.93, "79.93"), (0.0, "0.0"), (-12.0, "12.0"), (None, "—"), (NAN, "—")])
def test_pct_text(d, text):
    assert AT.pct_text(d) == text


@pytest.mark.parametrize("d,text", [(0, "at target"), (0.0, "at target"), (-0.0, "at target"), (0.04, "0.0% below"),
                                    (-0.04, "0.0% above"), (12.0, "12.0% below"), (None, "—"), (False, "—"), (NAN, "—")])
def test_discount_text_exactly_at_the_target(d, text):
    assert AT.discount_text(d) == text


def test_prices_under_a_dollar_keep_four_decimals():
    assert AT.price_text(16.678) == "$16.68" and AT.price_text(0.12346) == "$0.1235"
    assert AT.round_price(0.123456) == 0.1235 and AT.round_price(16.678) == 16.68
    assert AT.price_text(None) == "—" and AT.round_price(NAN) is None


# ── sections ──────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("copy_age,action_age,failed,want", [
    (0, 91, False, "action_old"), (0, None, False, "action_old"), (0, 5, True, "action_old"), (0, None, True, "action_old"),
    (91, 5, False, "copy_old"), (91, 200, False, "copy_old"), (91, None, True, "copy_old"), (90, 90, False, "both_dates"),
    (0, 0, False, "both_dates"), (None, 5, False, "copy_old")])
def test_section_of(copy_age, action_age, failed, want):
    assert AT.section_of(copy_age, action_age, basis_state="ok", read_failed=failed) == want


@pytest.mark.parametrize("state", ["unverified", None, "", "scale_unverified", "quarantined"])
def test_a_basis_that_is_not_ok_is_never_in_a_dated_section(state):
    for copy_age, action_age in ((0, 0), (0, 200), (200, 0), (None, None)):
        assert AT.section_of(copy_age, action_age, basis_state=state) == "split_unverified"


def test_section_of_needs_the_basis_state():
    with pytest.raises(TypeError):
        AT.section_of(0, 0)


@pytest.mark.parametrize("last_action", [ago(91), ago(400), None])
def test_a_refetch_alone_never_enters_the_main_section(last_action):
    acts = AT.action_summary([act(last_action, 10, 12)] if last_action else [], TODAY)
    got = {AT.section_of(age, acts["latest_single_firm_age_days"], basis_state="ok", read_failed=acts["read_failed"])
           for age in range(0, 400)}
    assert got == {"action_old", "copy_old"}


def test_section_labels_name_the_dates_and_never_say_the_target_is_up_to_date():
    assert [k for k, _ in AT.SECTIONS] == ["both_dates", "action_old", "copy_old", "split_unverified"]
    assert [label for _, label in AT.SECTIONS] == [
        "Our target copy and the latest single-firm action are both within 90 days; no split on record, basis not proven",
        "Latest single-firm action is older than 90 days, or none on file",
        "Our target copy is older than 90 days", "Research only: split basis unverified"]
    assert not [w for _, label in AT.SECTIONS for w in ("current", "fresh") if w in label.lower()]


def test_main_section_label_names_both_cutoffs_when_they_differ(monkeypatch):
    monkeypatch.setattr(AT, "ACTION_OLD_DAYS", 60)
    assert AT._both_label() == (
        "Our target copy is within 90 days and the latest single-firm action is within 60 days; no split on "
        "record, basis not proven")


@pytest.mark.parametrize("age,copy_key,action_key", [
    (0, "copy_7d", "firm_action_90d"), (7, "copy_7d", "firm_action_90d"), (8, "copy_90d", "firm_action_90d"),
    (90, "copy_90d", "firm_action_90d"), (91, "copy_older", "firm_action_older"),
    (None, "copy_older", "firm_action_none")])
def test_age_keys(age, copy_key, action_key):
    assert AT.copy_age_key(age) == copy_key and AT.action_age_key(age) == action_key


# ── analyst actions ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("prior,new,want", [
    (14, 10, "cut"), (10, 14, "raise"), (10, 10, "same"), (0.0, 14, "new"), (None, 14, "new"), (14, 0.0, "none"),
    (14, None, "none"), (0, 0, "none"), (None, None, "none"), (-3, 14, "new"), (NAN, 14, "new"), (14, NAN, "none")])
def test_pt_change(prior, new, want):
    assert AT.pt_change(prior, new) == want


def test_action_summary_counts_and_orders():
    s = AT.action_summary([
        act("2026-10-01", 20, 15, "down", "A"), act("2026-12-03", 0.0, 14, "init", "B"), act("2026-11-10", 15, 18, "up", "C"),
        act("2026-09-15", 30, 20, "main", "D"), act(None, 9, 9, "reit", "E")], TODAY)
    assert (s["n"], s["cuts"], s["raises"], s["net"], s["upgrades"], s["downgrades"]) == (5, 2, 1, -1, 1, 1)
    assert (s["latest_single_firm_day"], s["latest_single_firm_age_days"], s["latest_single_firm"]) == ("2026-12-03", 24, "B")
    assert not {"latest_day", "latest_age_days"} & set(s)
    assert s["latest_change"] == {"day": "2026-11-10", "firm": "C", "prior": 15.0, "new": 18.0, "pct": 20.0, "dir": "raise"}
    assert [r["day"] for r in s["rows"]] == ["2026-12-03", "2026-11-10", "2026-10-01"] and len(s["rows"]) == AT.ACTIONS_SHOWN
    assert s["rows"][0]["prior"] is None and s["rows"][0]["dir"] == "new" and s["rows"][0]["pct"] is None
    assert all(set(x) == {"day", "firm", "action", "from_grade", "to_grade", "prior", "new", "dir", "pct"} for x in s["rows"])
    assert s["text"] == "latest single-firm action 12-03, B (24 days)" and s["read_failed"] is False


@pytest.mark.parametrize("firm", [None, "", "  ", 7])
def test_an_unnamed_firm_is_said_and_not_guessed(firm):
    s = AT.action_summary([act("2026-12-03", 10, 12, firm=firm), act("2026-12-01", 10, 12, firm="Needham")], TODAY)
    assert s["latest_single_firm"] is None
    assert s["text"] == "latest single-firm action 12-03, firm not named (24 days)"


def test_two_actions_on_one_day_name_the_first_on_file():
    s = AT.action_summary([act("2026-12-01", firm="Old"), act("2026-12-03", firm="First"), act("2026-12-03", firm="Second")],
                          TODAY)
    assert s["latest_single_firm"] == "First"


def test_zero_targets_are_never_a_cut_or_a_raise():
    s = AT.action_summary([act("2026-12-01", 0.0, 14), act("2026-12-02", 14, 0.0), act("2026-12-03", 0.0, 0.0)], TODAY)
    assert (s["cuts"], s["raises"], s["net"], s["latest_change"]) == (0, 0, 0, None)


def test_none_on_file_and_a_failed_read_are_different():
    none = AT.action_summary([], TODAY)
    assert (none["n"], none["cuts"], none["net"], none["read_failed"]) == (0, 0, 0, False)
    assert [none[k] for k in ("latest_single_firm_day", "latest_single_firm_age_days", "latest_single_firm")] == [None] * 3
    assert none["text"] == "no dated action on file"
    raw = "targets: boom; actions: HTTPSConnectionPool(host='secret.example')"
    bad = AT.action_summary([], TODAY, error=raw, copy_day="2026-12-12")
    assert bad["read_failed"] is True and bad["text"] == "analyst actions could not be read on 12-12"
    assert [bad[k] for k in ("n", "cuts", "raises", "net", "upgrades", "downgrades")] == [None] * 6
    assert "secret" not in json.dumps(bad) and "on file" not in bad["text"]


@pytest.mark.parametrize("error,want", [
    ("actions: x", True), ("targets: x; actions: y", True), ("targets: no actions: here", False), ("targets: x", False),
    ("", False), (None, False)])
def test_actions_read_failed(error, want):
    assert AT.actions_read_failed(error) is want


# ── the basis ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_each_record_reason_alone_is_quarantined():
    cases = {"split_after_copy": dict(split_doc=rec([split("2026-12-21", 1, 4)])),
             "split_after_action": dict(split_doc=rec([split("2026-12-10", 10, 1)])),
             "split_no_action": dict(latest_action_day=None, split_doc=rec([split("2026-10-10", 1, 2)]))}
    for reason, kw in cases.items():
        b = basis(**kw)
        assert (b["state"], b["reason"]) == ("quarantined", reason) and AT.held_out(b) and b["split"] and b["text"]
    assert basis(**cases["split_no_action"])["text"] == (
        "2-for-1 split on 10-10, and no dated single-firm action after it.")


@pytest.mark.parametrize("kw,reason,text", [
    (dict(close_on_copy_day=2.5), "price_mismatch",
     "Price scale unverified: Yahoo's price in the copy ($10.00) and our close that day ($2.50) do not match. "
     "Cause not known."),
    (dict(close_on_copy_day=40.0), "price_mismatch",
     "Price scale unverified: Yahoo's price in the copy ($10.00) and our close that day ($40.00) do not match. "
     "Cause not known."),
    (dict(glitch=True), "price_glitch",
     "Price scale unverified: a very large one-day move in our closes since the copy. Cause not known; it can be a real "
     "move.")])
def test_a_price_ratio_is_a_scale_problem_and_never_a_split(kw, reason, text):
    for doc in (rec(), None, rec(status="error"), rec([split("2026-12-21", 1, 1.0106)])):
        b = basis(split_doc=doc, **kw)
        assert (b["state"], b["reason"], b["split"], b["text"]) == ("scale_unverified", reason, None, text)
        assert AT.held_out(b) and "split" not in b["text"].lower()


def test_no_ratio_without_a_split_row_is_quarantined():
    for close in (0.01, 1.0, 2.5, 5.0, 20.0, 40.0, 100.0, 5000.0):
        for glitch in (True, False):
            for action in ("2026-12-01", None):
                for doc in (rec(), None):
                    b = basis(close_on_copy_day=close, glitch=glitch, latest_action_day=action, split_doc=doc)
                    assert b["state"] == "scale_unverified"


def test_basis_precedence_record_then_mismatch_then_glitch():
    after_copy, after_action = split("2026-12-21", 1, 4), split("2026-12-10", 1, 2)
    every = dict(close_on_copy_day=2.5, glitch=True, split_doc=rec([after_action, after_copy]))
    assert basis(**every)["reason"] == "split_after_copy" and basis(**every)["split"] == after_copy
    every["split_doc"] = rec([after_action])
    assert basis(**every)["reason"] == "split_after_action" and basis(**every)["split"] == after_action
    assert basis(**dict(every, latest_action_day=None))["reason"] == "split_no_action"
    every["split_doc"] = rec()
    assert basis(**every)["reason"] == "price_mismatch"
    every.pop("close_on_copy_day")
    assert basis(**every)["reason"] == "price_glitch"
    assert basis(glitch=True, split_doc=None)["reason"] == "price_glitch"


def test_sndk_split_between_the_last_action_and_the_copy():
    b = basis(fetched_at=at("2026-12-25"), fetched_day="2026-12-25", latest_action_day="2026-11-02",
              split_doc=rec([split("2026-11-20", 1, 8)]))
    assert (b["state"], b["reason"]) == ("quarantined", "split_after_action")
    assert b["text"] == "8-for-1 split on 11-20, after the latest single-firm action of 11-02."


def test_a_split_still_to_come_is_announced_and_never_told_as_done():
    soon = split("2027-01-06", 20, 1)
    for kw in ({}, {"latest_action_day": None}):
        b = basis(split_doc=rec([soon]), **kw)
        assert (b["state"], b["reason"], b["split"]) == ("quarantined", "split_after_copy", soon) and AT.held_out(b)
        assert b["text"] == "1-for-20 reverse split announced for 01-06, not in effect yet."
    assert basis(split_doc=rec([split(TODAY.isoformat(), 20, 1)]))["text"] == (
        "1-for-20 reverse split on 12-27, after our target copy of 12-20.")
    done = split("2026-12-21", 1, 4)
    assert basis(split_doc=rec([done, soon]))["split"] == done                  # the one in effect is named first
    assert [f["text"] for f in flags(split_doc=rec([soon]))] == ["1-for-20 reverse split announced for 2027-01-06"]
    assert [f["text"] for f in flags(split_doc=rec([split("2026-02-03", 10, 1)]))] == ["1-for-10 reverse split on 2026-02-03"]


def test_a_small_stock_dividend_does_not_count_and_a_split_on_the_action_day_does():
    assert basis(split_doc=rec([split("2026-12-21", 1, 1.0106)]))["state"] == "ok"
    assert basis(split_doc=rec([split("2026-12-21", 100, 105)]))["state"] == "ok"
    # Follow-up spec §3.6 row 6: was "ok". An action on or after the split does not date the other targets.
    assert basis(split_doc=rec([split("2026-12-01", 1, 8)]))["reason"] == "split_before_copy"
    assert basis(split_doc=rec([split("2026-12-21", 100, 106)]))["reason"] == "split_after_copy"


def test_price_mismatch_edge_and_missing_prices():
    assert basis(price_at_copy=100.0, close_on_copy_day=135.0)["state"] == "ok"
    assert basis(price_at_copy=135.0, close_on_copy_day=100.0)["state"] == "ok"
    assert basis(price_at_copy=100.0, close_on_copy_day=135.1)["reason"] == "price_mismatch"
    assert basis(price_at_copy=None)["state"] == "ok" and basis(close_on_copy_day=None)["state"] == "ok"


@pytest.mark.parametrize("doc,reason", [
    (None, "no_record"), ({}, "no_record"), (rec(status="error"), "no_record"), (rec(status="failed"), "no_record"),
    (rec(since="2026-09-22"), "record_starts_late"), (rec(since=None), "record_starts_late"),
    (rec(read_at=z(at("2026-12-20") - 1)), "record_read_before_copy"), (rec(read_at=None), "record_read_before_copy")])
def test_unverified(doc, reason):
    b = basis(split_doc=doc)
    assert (b["state"], b["reason"]) == ("unverified", reason) and b["text"].startswith("split unverified: ")
    assert AT.held_out(b) is False


def test_ok_at_equality():
    """Follow-up spec §3.6 row 8: the record must reach the copy day − 90 (2026-09-21), not the latest action day."""
    b = basis(split_doc=rec(since="2026-09-21", read_at=z(at("2026-12-20"))))
    assert (b["state"], b["reason"], b["record_read_day"], b["split"]) == ("ok", None, "2026-12-20", None)
    assert b["text"] == ("no split on record from 2026-09-21 to 2026-12-20, the day it was read; not proof of the target's "
                         "share basis")
    assert basis(split_doc=rec(since="2026-01-01"))["text"].startswith("no split on record from 2026-01-01 to 2026-12-26,")


@pytest.mark.parametrize("action", ["2026-12-26", "2026-12-20", "2026-12-01", "2026-06-01", None])
def test_the_record_must_reach_ninety_days_before_the_copy_whatever_the_action(action):
    assert basis(latest_action_day=action, split_doc=rec(since="2026-09-21"))["state"] == "ok"
    late = basis(latest_action_day=action, split_doc=rec(since="2026-09-22"))
    assert (late["state"], late["reason"]) == ("unverified", "record_starts_late")


# Follow-up spec §3.6 row 6: one firm's action after a split is not proof of the average's basis.
def test_an_action_after_the_split_never_makes_the_name_ok():
    row = split("2026-09-03", 1, 8)
    b = basis(latest_action_day="2026-12-01", split_doc=rec([row]))
    assert (b["state"], b["reason"], b["split"]) == ("unverified", "split_before_copy", row) and AT.held_out(b) is False
    assert b["text"] == ("split unverified: 8-for-1 split on 2026-09-03, on or before our copy day; the dates of the individual "
                         "targets are not on file")
    assert AT.section_of(0, 0, basis_state=b["state"]) == "split_unverified"


@pytest.mark.parametrize("action", ["2026-12-01", None])
def test_an_old_split_counts_and_is_told_with_its_year(action):
    old, newer = split("2022-03-24", 1, 3), split("2024-06-10", 10, 1)
    b = basis(latest_action_day=action, split_doc=rec([old], since="2020-01-01"))
    assert (b["state"], b["reason"], b["split"]) == ("unverified", "split_before_copy", old)
    assert "3-for-1 split on 2022-03-24, on or before our copy day" in b["text"]
    two = basis(latest_action_day=action, split_doc=rec([newer, old], since="2020-01-01"))
    assert two["split"] == newer and "1-for-10 reverse split on 2024-06-10" in two["text"]          # the newest one


def test_a_split_on_the_copy_day_counts():
    for action in ("2026-12-20", "2026-12-22"):
        b = basis(latest_action_day=action, split_doc=rec([split("2026-12-20", 1, 2)]))
        assert b["reason"] == "split_before_copy"
        assert b["text"].startswith("split unverified: 2-for-1 split on 2026-12-20, on or before our copy day;")
    assert "on or before our copy day" in AT.UNVERIFIED_WORDS["split_before_copy"], "the warning's title says it too"


def test_NEG_a_split_the_day_after_the_copy_never_says_on_or_before():
    b = basis(latest_action_day="2026-12-20", split_doc=rec([split("2026-12-21", 1, 2)]))
    assert b["reason"] == "split_after_copy" and "on or before" not in b["text"]


def test_a_split_before_the_copy_comes_after_the_held_out_reasons_and_before_the_record_reasons():
    row = split("2026-09-03", 1, 8)
    assert basis(split_doc=rec([row]), close_on_copy_day=2.5)["reason"] == "price_mismatch"
    assert basis(split_doc=rec([row]), glitch=True)["reason"] == "price_glitch"
    assert basis(split_doc=rec([row, split("2026-12-10", 1, 2)]))["reason"] == "split_after_action"
    assert basis(split_doc=rec([row, split("2026-12-21", 1, 2)]))["reason"] == "split_after_copy"
    for doc in (rec([row], status="error"), rec([row], since="2026-12-01"), rec([row], read_at="2026-12-01T12:00:00Z")):
        assert basis(split_doc=doc, last_step_day="2026-12-26")["reason"] == "split_before_copy"


def test_the_record_reasons_keep_their_order():
    bad = dict(since="2026-12-01", read_at="2026-12-10T12:00:00Z")
    assert basis(split_doc=rec(status="error", **bad), last_step_day="2026-12-26")["reason"] == "no_record"
    assert basis(split_doc=rec(**bad), last_step_day="2026-12-26")["reason"] == "record_starts_late"
    assert basis(split_doc=rec(read_at=bad["read_at"]), last_step_day="2026-12-26")["reason"] == "record_read_before_copy"
    assert basis(last_step_day="2026-12-26")["reason"] == "move_after_record"


@pytest.mark.parametrize("day,reason", [
    (None, None), ("2026-12-21", None), ("2026-12-22", "move_after_record"), ("2026-12-23", "move_after_record"),
    (date(2026, 12, 21), None), (date(2026, 12, 22), "move_after_record")])
def test_a_big_move_on_or_after_the_read_day_is_unverified(day, reason):
    b = basis(split_doc=rec(read_at="2026-12-22T15:00:00Z"), last_step_day=day)
    assert (b["state"], b["reason"]) == ("unverified" if reason else "ok", reason) and b["split"] is None
    assert AT.held_out(b) is False
    if reason:
        assert b["text"] == ("split unverified: a large one-day move came on or after the day the split record was read")


def test_the_read_day_is_the_new_york_day():
    late = rec(read_at="2026-12-23T03:00:00Z")                                  # 22:00 ET on 12-22
    assert basis(split_doc=late)["record_read_day"] == "2026-12-22"
    assert basis(split_doc=late, last_step_day="2026-12-22")["reason"] == "move_after_record"
    assert basis(split_doc=late, last_step_day="2026-12-21")["state"] == "ok"


def test_NEG_no_path_is_ok_with_a_split_a_short_record_or_a_big_move():
    """Follow-up spec §5 F1: action day × split day × record start × read day × move day. Moving only the latest action
    day never turns a name ok."""
    copy, seen = "2026-12-20", set()
    actions = (None, "2026-06-01", "2026-09-20", "2026-09-21", "2026-12-01", "2026-12-20", "2026-12-26")
    for sp in (None, "2022-03-24", "2026-09-20", "2026-09-21", "2026-09-22", "2026-12-01", copy, "2026-12-21", "2027-01-06"):
        for since in ("2020-01-01", "2026-09-21", "2026-09-22", "2026-12-01", None):
            for read in ("2026-12-10", "2026-12-19", "2026-12-20", "2026-12-23", "2026-12-26"):
                for step in (None, "2026-12-21", "2026-12-23", "2026-12-26"):
                    doc = rec([split(sp, 1, 2)] if sp else [], since=since, read_at="%sT12:00:00Z" % read)
                    oks = {basis(latest_action_day=a, split_doc=doc, last_step_day=step)["state"] == "ok" for a in actions}
                    want = (sp is None and since is not None and since <= "2026-09-21" and read >= copy
                            and (step is None or step < read))
                    assert oks == {want}, (sp, since, read, step)
                    seen |= oks
    assert seen == {True, False}


def test_every_unverified_reason_has_words_and_no_flag_title_falls_back():
    cases = {"split_before_copy": dict(split_doc=rec([split("2026-09-03", 1, 8)])), "no_record": dict(split_doc=None),
             "record_starts_late": dict(split_doc=rec(since="2026-12-01")),
             "record_read_before_copy": dict(split_doc=rec(read_at="2026-12-10T12:00:00Z")),
             "move_after_record": dict(last_step_day="2026-12-26")}
    assert set(cases) == set(AT.UNVERIFIED_WORDS)
    for reason, kw in cases.items():
        b = basis(**kw)
        assert (b["state"], b["reason"]) == ("unverified", reason)
        title = next(f["title"] for f in flags(basis_block=b) if f["key"] == "split_unverified")
        assert title.lower().startswith(AT.UNVERIFIED_WORDS[reason] + ". ") and "not usable" not in title
    odd = flags(basis_block={"state": "unverified", "reason": "other"})
    assert odd[0]["title"] == "Split record not usable. No read on file."


def test_no_dated_action_uses_the_window_before_the_copy():
    start = (date(2026, 12, 20) - timedelta(days=WINDOW)).isoformat()
    late = (date(2026, 12, 20) - timedelta(days=WINDOW - 1)).isoformat()
    assert basis(latest_action_day=None, split_doc=rec(since=start))["state"] == "ok"
    assert basis(latest_action_day=None, split_doc=rec(since=late))["reason"] == "record_starts_late"
    assert basis(latest_action_day=None, split_doc=rec([split(start, 1, 2)], since=start))["reason"] == "split_before_copy"
    assert basis(latest_action_day=None, split_doc=rec([split(late, 1, 2)], since=start))["reason"] == "split_no_action"


def test_no_path_is_ok_without_a_good_record():
    for doc in (None, {}, [], "ok", {"status": "none"}, rec(status=None), {"rows": []}, rec(since="2026-09-22")):
        for action in ("2026-12-01", None):
            for close in (10.0, None, 99.0):
                for glitch in (True, False):
                    assert basis(split_doc=doc, latest_action_day=action, close_on_copy_day=close,
                                 glitch=glitch)["state"] != "ok"
    assert basis(fetched_at=None)["state"] != "ok" and basis(fetched_day=None, latest_action_day=None)["state"] != "ok"


def test_the_one_switch_moves_only_the_section(monkeypatch):
    b = basis(split_doc=None)
    assert AT.UNVERIFIED_LISTED is False
    assert AT.held_out(b) is False and AT.section_of(0, 0, basis_state=b["state"]) == "split_unverified"
    monkeypatch.setattr(AT, "UNVERIFIED_LISTED", True)
    assert AT.held_out(b) is False and AT.section_of(0, 0, basis_state=b["state"]) == "both_dates"
    assert AT.section_of(91, 0, basis_state=b["state"]) == "copy_old"


@pytest.mark.parametrize("listed", [True, False])
def test_held_out_is_every_state_but_ok_and_unverified(monkeypatch, listed):
    monkeypatch.setattr(AT, "UNVERIFIED_LISTED", listed)
    assert [AT.held_out({"state": x}) for x in ("ok", "unverified", "quarantined", "scale_unverified", "other", None)] == [
        False, False, True, True, True, True]
    assert AT.held_out(None) is True and AT.held_out({}) is True


# ── the live jump ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("live,last,want", [
    (135.0, 100.0, False), (100.0, 135.0, False), (135.1, 100.0, True), (100.0, 135.1, True), (22.5, 90.0, True),
    (100.0, 100.0, False), (None, 100.0, False), (100.0, None, False), (0, 100.0, False), (NAN, 100.0, False)])
def test_live_jump(live, last, want):
    assert AT.live_jump(live, last, max_jump=JUMP) is want


def test_live_jump_words():
    text = AT.live_jump_text(22.5, 90, "2026-12-24")
    assert text == ("Price scale unverified: $22.50 now vs $90.00 at the 12-24 close. Cause not known; it can be a real "
                    "move. It returns when our daily bar catches up.")
    assert "split" not in text.lower()


# ── coverage and rating ───────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("n,source,eps_n,text", [
    (3, "0q_row", 3, "coverage unknown (EPS-estimate count 3 shown for reference)"),
    (12, "0q_row", 12, "coverage unknown (EPS-estimate count 12 shown for reference)"),
    (0, "empty_frame", 0, "coverage unknown (EPS-estimate count 0 shown for reference)"),
    (5, None, 5, "coverage unknown (EPS-estimate count 5 shown for reference)"),
    (None, "0q_row", None, "coverage unknown"), (None, None, None, "coverage unknown"),
    (NAN, "0q_row", None, "coverage unknown"), (True, "0q_row", None, "coverage unknown"),
    (-1, "0q_row", None, "coverage unknown")])
def test_an_eps_count_is_never_target_coverage(n, source, eps_n, text):
    assert AT.TARGET_COUNT_SOURCES == frozenset()
    assert AT.coverage(n, source) == {"target_n": None, "thin": None, "eps_n": eps_n, "source": source, "text": text}
    assert flags(n_analysts=n, n_analysts_source=source) == []


def test_a_real_target_count_would_be_thin_at_four_and_not_at_five(monkeypatch):
    monkeypatch.setattr(AT, "TARGET_COUNT_SOURCES", frozenset({"pt_count"}))
    assert AT.coverage(4, "pt_count") == {"target_n": 4, "thin": True, "eps_n": None, "source": "pt_count",
                                          "text": "4 analysts with a price target"}
    assert AT.coverage(5, "pt_count")["thin"] is False and AT.coverage(1, "pt_count")["text"] == "1 analyst with a price target"
    none = AT.coverage(None, "pt_count")
    assert (none["target_n"], none["thin"], none["text"]) == (None, None, "coverage unknown")
    assert AT.coverage(3, "0q_row")["thin"] is None
    thin = flags(n_analysts=4, n_analysts_source="pt_count")
    assert [(f["key"], f["text"], f["title"]) for f in thin] == [
        ("thin_coverage", "thin: 4 analysts", "4 analysts with a price target, 4 or fewer is thin.")]
    assert flags(n_analysts=5, n_analysts_source="pt_count") == []


def test_rating_known_is_copied_and_dated_by_its_own_month():
    r = AT.rating_block(analyst(), at("2026-12-26"), TODAY)
    assert (r["state"], r["label"], r["score_0_10"], r["firms"], r["bullish_pct"]) == ("known", "Bullish", 7.5, 12, 75.0)
    assert (r["period"], r["period_age_days"], r["old"], r["read_at"]) == ("2026-12-01", 26, False, "2026-12-26T12:00:00Z")
    assert r["prev"] == {"period": "2026-11-01", "score": 7.0} and r["text"] == "Bullish 7.5/10 · 12 firms · 2026-12"
    odd = AT.rating_block(analyst(label="Neutral", score_0_10=9.9), None, TODAY)
    assert odd["label"] == "Neutral"


@pytest.mark.parametrize("a", [
    None, {}, analyst(available=False), analyst(label="—"), analyst(label=None), analyst(firms_consolidated=0),
    analyst(firms_consolidated=None)])
def test_rating_unknown(a):
    r = AT.rating_block(a, at("2026-12-26"), TODAY)
    assert (r["state"], r["label"], r["score_0_10"], r["firms"], r["text"]) == ("unknown", None, None, None, "rating unknown")
    assert AT.rating_is_high(r) is False


def test_rating_age_edge_and_high_filter():
    def rated(days, **kw):
        return AT.rating_block(analyst(history=[{"period": ago(days), "score": 7}], **kw), at("2026-12-26"), TODAY)
    assert rated(90)["old"] is False and rated(91)["old"] is True and rated(91)["prev"] is None
    assert AT.rating_is_high(rated(91)) and AT.rating_is_high(rated(5, label="Very Bullish"))
    assert not AT.rating_is_high(rated(5, label="Neutral")) and not AT.rating_is_high(None)
    undated = AT.rating_block(analyst(history=[]), None, TODAY)
    assert undated["period"] is None and undated["text"].endswith("month unknown")


# ── flags ─────────────────────────────────────────────────────────────────────────────────────────────────────
def flags(**kw):
    a = dict(basis_block=basis(), price_step=None, copy_day="2026-12-20", copy_age=7,
             actions=AT.action_summary([act("2026-12-01", 10, 12)], TODAY), split_doc=rec(), n_analysts=9,
             n_analysts_source="0q_row", rating=AT.rating_block(analyst(), None, TODAY), window_days=WINDOW, today=TODAY)
    a.update(kw)
    return AT.flags(**a)


def test_a_clean_name_has_no_flags():
    assert flags() == []


def test_every_flag_in_the_served_order():
    out = flags(basis_block=basis(split_doc=None), price_step={"ratio": 1.5649, "day": "2026-12-10"}, copy_day=ago(98),
                copy_age=98, actions=AT.action_summary([act(ago(100), 10, 8), act(ago(110), 12, 10), act(ago(120), 9, 12)], TODAY),
                split_doc=rec([split("2026-02-03", 10, 1)]), n_analysts=3,
                rating=AT.rating_block(analyst(history=[{"period": "2026-09-01"}]), None, TODAY))
    assert [f["key"] for f in out] == ["split_unverified", "price_step", "old_copy", "old_action", "target_cuts",
                                       "reverse_split", "rating_old"]
    assert {f["tone"] for f in out} == {"warn"}
    by = {f["key"]: f["text"] for f in out}
    assert by["split_unverified"] == "split unverified"
    assert by["price_step"] == "1.56x one-day move on 12-10, after this copy"
    assert out[1]["title"] == ("Our stored closes moved this much in one session after the target was copied. It can be a "
                               "real move; it does not prove a split.")
    assert by["old_action"] == "latest single-firm action 100 days old"
    assert by["target_cuts"] == "2 single-firm cuts / 1 raise in the 90 days before the copy"
    assert by["reverse_split"] == "1-for-10 reverse split on 2026-02-03"
    assert out[0]["title"] == "No usable split record on file. No read on file."


def test_flag_edges_and_negatives():
    def keys(**kw):
        return [f["key"] for f in flags(**kw)]
    assert keys(copy_age=90) == [] and keys(copy_age=91) == ["old_copy"]
    assert keys(actions=AT.action_summary([act(ago(90))], TODAY)) == []
    assert keys(actions=AT.action_summary([act(ago(91))], TODAY)) == ["old_action"]
    assert keys(actions=AT.action_summary([], TODAY)) == ["old_action"]
    failed = flags(actions=AT.action_summary([], TODAY, error="actions: x", copy_day="2026-12-20"))
    assert [f["text"] for f in failed] == ["actions not read"] and "could not be read on 12-20" in failed[0]["title"]
    assert keys(n_analysts=3) == [] and keys(n_analysts=None) == [] and keys(n_analysts=0, n_analysts_source=None) == []
    one = flags(actions=AT.action_summary([act("2026-12-01", 12, 10)], TODAY))
    assert [f["text"] for f in one] == ["1 single-firm cut / 0 raises in the 90 days before the copy"]
    assert keys(split_doc=rec([split("2026-02-03", 1, 10)])) == []
    assert keys(rating=AT.rating_block(None, None, TODAY)) == []
    read = flags(basis_block=basis(split_doc=rec(read_at="2026-12-10T12:00:00Z")))
    assert read[0]["title"] == "The split record was read before our target copy. Record read 2026-12-10."


# ── the state of a name, and the chip ─────────────────────────────────────────────────────────────────────────
def test_fetch_failed_is_not_no_target():
    assert AT.target_state(None, "targets: boom") == "fetch_failed"
    assert AT.target_state({"mean": 0.0}, "targets: boom") == "fetch_failed"
    assert AT.target_state(None, None) == "no_target" and AT.target_state({"mean": None, "median": 9}, "") == "no_target"
    assert AT.target_state({"mean": 9.0}, "actions: boom") == "ok"


def test_block_state():
    known, unknown = AT.rating_block(analyst(), None, TODAY), AT.rating_block(None, None, TODAY)

    def state(**kw):
        a = dict(on_file=True, targets={"mean": 9.0}, error=None, rating=known, basis_block=basis(), price=3.0)
        a.update(kw)
        return AT.block_state(**a)
    assert state() == "ok" and state(price=None) == "no_price"
    real = basis(split_doc=rec([split("2026-12-21", 1, 4)]))
    assert state(basis_block=real) == "quarantined" and state(basis_block=real, price=None) == "quarantined"
    assert state(basis_block=basis(glitch=True)) == "scale_unverified"
    assert state(basis_block=basis(close_on_copy_day=2.5), price=None) == "scale_unverified"
    assert state(basis_block=basis(split_doc=None)) == "unverified"
    assert state(basis_block=basis(split_doc=None), price=None) == "no_price"
    assert state(basis_block=None) == "scale_unverified"
    assert state(targets=None, error="targets: x") == "fetch_failed" and state(targets=None) == "no_target"
    assert state(on_file=False, targets=None, rating=unknown) == "no_data"
    assert state(on_file=False, targets=None) == "no_copy"


def test_NEG_a_name_we_never_copied_is_never_no_target():
    known = AT.rating_block(analyst(), None, TODAY)
    kw = dict(targets=None, basis_block=None, price=200.5, rating=known)
    assert AT.block_state(on_file=False, error=None, **kw) == "no_copy"
    assert AT.block_state(on_file=True, error=None, **kw) == "no_target"
    assert AT.block_state(on_file=True, error="targets: x", **kw) == "fetch_failed"
    out = AT.chip({"state": "no_copy", "price": {"value": 200.5, "as_of": "2026-12-24"}, "target": {}, "rating": known,
                   "actions": AT.action_summary([], TODAY)})
    assert out["text"] == "🔭 Analyst: Bullish (2026-12) · target not copied"
    said = " ".join((out["text"], out["compact"], out["title"])).lower()
    assert "no target" not in said and "no dated action on file" not in said      # neither was looked up
    assert "Target not copied: we hold no copy" in out["title"] and "Rating month 2026-12" in out["title"]
    held = AT.chip({"state": "no_target", "target": {"fetched_day": "2026-12-12"}, "rating": known})
    assert held["text"].endswith("no target") and "not copied" not in held["title"].lower()


@pytest.mark.parametrize("c", FIX["chips"], ids=lambda c: c["name"])
def test_fixture_chips(c):
    out = AT.chip(c["block"])
    assert (out["state"], out["tone"], out["text"], out["compact"]) == (c["block"]["state"], c["tone"], c["text"], c["compact"])
    assert len(out["compact"]) <= AT.COMPACT_MAX_CHARS and out["compact"].startswith(AT.CHIP_LEAD) and out["text"].startswith(AT.CHIP_LEAD) and out["tone"] in ("muted", "warn")
    blob = json.dumps(out, ensure_ascii=False)
    assert "secret" not in blob and "HTTPS" not in blob
    assert not [w for w in BANNED if w in blob.lower()]
    if out["state"] == "scale_unverified":
        assert "split" not in (out["text"] + out["compact"]).lower()


def test_an_unverified_chip_warns_and_keeps_its_question_mark_even_without_a_flag():
    out = AT.chip({"state": "unverified", "target": {"mean": 16.68}, "math": {"discount_text": "69.3% below"}, "flags": []})
    assert (out["tone"], out["compact"]) == ("warn", "🔭 Analyst: rating ? · 69.3% below? ⚠")
    assert out["text"].endswith(" · ⚠ split unverified")


def test_fixture_covers_every_chip_state():
    assert {c["block"]["state"] for c in FIX["chips"]} == {
        "ok", "unverified", "scale_unverified", "quarantined", "fetch_failed", "no_target", "no_copy", "no_price", "no_data"}
    assert AT.chip(None)["state"] == "no_data"


def test_NEG_nothing_on_file_is_unknown_and_never_a_poor_rating():
    """Follow-up spec §3.1: only the compact words and the title changed."""
    out = AT.chip({"state": "no_data"})
    assert out == {"state": "no_data", "tone": "muted", "text": "🔭 Analyst: no data on file", "compact": "🔭 Analyst: no data",
                   "title": "No target copy and no rating on file for this name. Unknown, not a low rating."}
    assert out == AT.chip(None) == AT.chip({"state": "no_data", "flags": [{"tone": "warn", "text": "x", "title": "x"}]})
    said = " ".join((out["text"], out["compact"], out["title"])).lower()
    assert "not a low rating" in said and not [w for w in ("fail", "bad", "weak") if w in said]


def test_chip_title_carries_every_date_flag_and_source():
    split_doc = rec(read_at="2026-12-10T12:00:00Z")
    b, acts = basis(split_doc=split_doc), AT.action_summary([act("2026-12-01", 12, 10, firm="JP Morgan")], TODAY)
    rating = AT.rating_block(analyst(), None, TODAY)
    fl = flags(basis_block=b, actions=acts, split_doc=split_doc)
    title = AT.chip({"state": "unverified", "price": {"value": 5.12, "as_of": "2026-12-24"},
                     "target": {"mean": 16.68, "fetched_day": "2026-12-20"}, "rating": rating, "actions": acts, "basis": b,
                     "flags": fl, "math": AT.served_math(AT.price_target_math(5.12, 16.68))})["title"]
    for part in ("Price $5.12 as of 2026-12-24", "Our copy 12-20", "Latest single-firm action 12-01, JP Morgan (26 days)",
                 "Consensus target date unknown — provider gives none", "Split record: split unverified", "Rating month 2026-12", AT.TARGET_SOURCE, AT.RATING_SOURCE):
        assert part in title
    assert len(fl) == 2 and all(f["title"].rstrip(".") in title for f in fl)


def test_titles_keep_the_firm_name_as_written():
    acts = AT.action_summary([act(ago(100), firm="JP Morgan")], TODAY)
    fl = flags(actions=acts)
    want = "Latest single-firm action 09-18, JP Morgan (100 days)"
    assert [f["title"] for f in fl] == [want + "."]
    title = AT.chip({"state": "ok", "actions": acts, "flags": fl})["title"]
    assert title.count(want) == 2 and "Jp morgan" not in title and "jp morgan" not in title


def test_a_scale_problem_has_its_own_check_words_in_the_title():
    b = basis(close_on_copy_day=2.5)
    title = AT.chip({"state": "scale_unverified", "target": {"mean": 9.0}, "basis": b})["title"]
    assert "Price scale check: Price scale unverified: " in title and "split" not in title.lower()


# ── the module itself ─────────────────────────────────────────────────────────────────────────────────────────
def test_the_module_is_stdlib_only_and_reads_no_clock():
    tree, roots = ast.parse(SRC), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            roots |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            roots.add((n.module or "").split(".")[0])
        elif isinstance(n, ast.Attribute):
            assert n.attr not in ("now", "today", "utcnow", "time")
    assert roots == {"__future__", "math", "datetime", "typing", "zoneinfo"}
    assert math.isclose(AT.SPLIT_IGNORE_MAX, 1.05)


def test_NEG_no_string_says_the_split_basis_was_checked():
    """Follow-up spec §3.6: the basis can never be validated, so no text or comment here says it was."""
    assert not CHECKED.search(SRC)
    assert not CHECKED.search(json.dumps([c["block"] for c in FIX["chips"]] + [AT.chip(c["block"]) for c in FIX["chips"]],
                                         ensure_ascii=False))
    for said in ("a checked split basis", "Split check: x", "a checked name", "split basis checked"):
        assert CHECKED.search(said)


def test_banned_words_and_provisional_marks():
    low = SRC.lower()
    assert not [w for w in BANNED if w in low]
    for name in ("HEAD_TARGET", "AT_BAND, BELOW_BAND", "COPY_FRESH_DAYS, COPY_OLD_DAYS", "ACTION_OLD_DAYS",
                 "THIN_COVERAGE_MAX", "RATING_OLD_DAYS", "HIGH_RATING_LABELS", "SPLIT_IGNORE_MAX", "UNVERIFIED_LISTED"):
        line = next(x for x in SRC.splitlines() if x.startswith(name + " ="))
        assert "HIS CALL (provisional)" in line


# ── V1 (verifier, 2026-12-27): a target change across a split is neither a cut nor a raise ──────────────────────
APH_SPLIT = split("2026-09-03", 1, 2)
APH = [act("2026-11-23", 105.0, 90.0, firm="Baird"), act("2026-10-29", 107.5, 112.0, firm="Truist"), act("2026-09-09", 175.0, 90.0, firm="TD Cowen"),
       act("2026-09-08", 200.0, 100.0, firm="Barclays")]


def summary(actions, *rows, copy="2026-12-02", **kw):
    return AT.action_summary(actions, TODAY, copy_day=copy, splits=AT.counted_splits(rec(rows)), window_days=WINDOW, **kw)


def across(actions, *rows, copy="2026-12-02"):
    return [AT.straddled_split(a, actions, AT.counted_splits(rec(rows)), copy_day=copy, window_days=WINDOW) is not None for a in actions]


def test_the_two_for_one_split_is_not_two_cuts():
    s = summary(APH, APH_SPLIT)
    assert (s["cuts"], s["raises"], s["net"], s["across_split"]) == (1, 1, 0, 2)
    assert across(APH, APH_SPLIT) == [False, False, True, True]
    row = s["rows"][2]
    assert (row["dir"], row["pct"], row["prior"], row["new"], row["split"]) == ("across_split", None, 175.0, 90.0, "2-for-1 split on 2026-09-03")
    assert all("split" not in r for r in s["rows"][:2])
    assert (s["latest_change"]["firm"], s["latest_change"]["dir"]) == ("Baird", "cut")
    alone = summary(APH[2:], APH_SPLIT)
    assert (alone["cuts"], alone["net"], alone["latest_change"], alone["across_split"]) == (0, 0, None, 2)
    f = flags(actions=s)
    assert next(x["text"] for x in f if x["key"] == "target_cuts") == (
        "1 single-firm cut / 1 raise in the 90 days before the copy · 2 changes not counted, may be the split")
    assert "target_cuts" not in [x["key"] for x in flags(actions=alone)]


def test_NEG_a_reverse_split_does_not_turn_a_cut_into_a_raise():
    s = summary([act("2026-12-10", 5.0, 30.0)], split("2026-12-01", 10, 1), copy="2026-12-20")
    assert (s["cuts"], s["raises"], s["net"], s["across_split"], s["latest_change"]) == (0, 0, 0, 1, None)
    assert s["rows"][0]["split"] == "1-for-10 reverse split on 2026-12-01"


def test_a_change_on_one_share_basis_still_counts_beside_a_split():
    rows = [split("2026-10-01", 1, 2)]
    late, before, small = act("2026-11-20", 24.0, 18.0, firm="A"), act("2026-09-30", 48.0, 24.0, firm="B"), act("2026-10-02", 24.0, 26.0, firm="C")
    assert across([late, before, small], *rows) == [False] * 3
    assert (summary([late, before, small], *rows)["cuts"], summary([late, before, small], *rows)["raises"]) == (2, 1)
    assert across([act("2026-10-01", 48.0, 24.0)], *rows) == [True], "on the split day either basis is possible"
    assert across([act("2026-10-02", 24.0, 18.0)], split("2026-10-01", 10, 1)) == [False]


def test_the_firms_own_earlier_action_decides_which_basis_the_prior_is_on():
    """The size alone cannot tell: the day this firm set the prior does, when it is on file."""
    cut = act("2026-11-20", 100.0, 50.0, firm="A")
    rows = [APH_SPLIT]
    assert across([cut], *rows) == [True]
    assert across([cut, act("2026-09-10", 90.0, 100.0, firm="A")], *rows) == [False, False], "set after the split: a real cut"
    assert across([cut, act("2026-09-10", 90.0, 100.0, firm="B")], *rows)[0] is True, "another firm proves nothing"
    assert across([cut, act("2026-09-10", 90.0, 99.0, firm="A")], *rows)[0] is True, "another prior proves nothing"
    kept = act("2026-09-20", 100.0, 95.0, firm="A")
    assert across([kept, act("2026-08-20", 90.0, 100.0, firm="A")], *rows)[0] is True, "set before the split"
    assert across([dict(kept, firm=None), act("2026-08-20", 90.0, 100.0, firm=None)], *rows)[0] is False, "no firm is not one firm"


def test_only_a_counted_split_up_to_the_window_before_the_action_is_looked_at():
    a = [act("2026-11-20", 175.0, 90.0)]
    assert across(a, split("2026-08-22", 1, 2)) == [True] and across(a, split("2026-08-21", 1, 2)) == [False]            # 90 and 91 days
    assert across(a, split("2015-03-19", 1, 4)) == across(a, split("2026-11-21", 1, 2)) == across(a, split("2026-11-01", 100, 105)) == [False]
    assert across([act(None, 175.0, 90.0)], APH_SPLIT) == [True], "an undated action is read at the copy day"
    assert across([act(None, 175.0, 90.0)], APH_SPLIT, copy=None) == [False]


def test_NEG_no_split_changes_nothing_and_a_failed_read_counts_nothing():
    plain, same = AT.action_summary(APH, TODAY, copy_day="2026-12-02"), summary(APH)
    assert plain == same and (same["cuts"], same["raises"], same["net"], same["across_split"]) == (3, 1, -2, 0)
    assert summary(APH, APH_SPLIT, error="actions: x")["across_split"] is None
    for a in (act("2026-09-09", 0.0, 90.0), act("2026-09-09", 175.0, None), act("2026-09-09", "175", 90.0), None, "x"):
        assert AT.straddled_split(a, [a], AT.counted_splits(rec([APH_SPLIT])), copy_day="2026-12-02", window_days=WINDOW) is None


# ── V4, V5 (verifier): a record that cannot be read is never "no split on record" ────────────────────────────────
@pytest.mark.parametrize("bad", [
    {"execution_date": "2026-11-20", "split_from": None, "split_to": 8}, {"execution_date": "2026-11-20", "split_from": 1, "split_to": 0},
    {"execution_date": "2026-11-20", "split_from": 1, "split_to": "8"}, {"execution_date": None, "split_from": 1, "split_to": 8},
    {"execution_date": "soon", "split_from": 1, "split_to": 8}, {"split_to": NAN, "split_from": 1, "execution_date": "2026-11-20"}, {}, None, "x", 5])
def test_an_unreadable_split_row_is_no_record(bad):
    for rows in ([bad], [split("2026-11-01", 1, 1.0106), bad]):
        b = basis(split_doc=dict(rec(), rows=rows))
        assert (b["state"], b["reason"]) == ("unverified", "no_record") and "no split on record" not in b["text"]
    known = split("2026-09-03", 1, 8)
    assert basis(split_doc=dict(rec(), rows=[bad, known]))["reason"] == "split_before_copy", "a readable split still counts"


@pytest.mark.parametrize("rows", [None, "x", 5, {}, True, ()])
def test_a_record_without_a_list_of_rows_is_no_record(rows):
    assert basis(split_doc=dict(rec(), rows=rows))["reason"] == "no_record" and AT.counted_splits({"rows": rows}) == []
    gone = rec()
    del gone["rows"]
    assert basis(split_doc=gone)["reason"] == "no_record"


def test_NEG_an_empty_list_and_an_ignored_dividend_are_still_readable():
    assert basis(split_doc=rec())["state"] == basis(split_doc=rec([split("2026-11-01", 1, 1.0106)]))["state"] == "ok"


def test_a_record_read_on_a_day_still_to_come_is_no_record():
    assert basis(split_doc=rec(read_at="2026-12-28T12:00:00Z"))["reason"] == "no_record"
    assert basis(split_doc=rec(read_at="2026-12-28T03:00:00Z"))["state"] == "ok"                      # still 12-27 in New York
