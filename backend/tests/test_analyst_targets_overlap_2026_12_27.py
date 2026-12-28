"""🔭 Analyst targets — the High ADR overlap (follow-up spec 2026-12-27 §3.4, F2). Pure: no store, no network, no clock."""
from __future__ import annotations

import ast
import copy
import itertools
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from analyst_targets import overlap as O
from analyst_targets import sales as SALES
from chart_maps import high_adr_tab
from sepa import adr
from sepa import analyst_targets as T
from tests.test_analyst_targets_tab_2026_12_27 import BANNED
from tests.test_sepa_contracts import _attribution_violations

SRC = Path(O.__file__).read_text(encoding="utf-8")
TODAY = date(2026, 12, 27)
NOW = datetime(2026, 12, 27, 17, 0, tzinfo=timezone.utc)
NAN, INF = float("nan"), float("inf")
DEFAULT = O.limits()["values"]
FIVE = ["score", "adr", "price", "cap", "target"]
KEYS = FIVE + ["basis"]
OK_TEXT = "no split on record from 2026-09-22 to 2026-12-27, the day it was read; not proof of the target's share basis"
CHECKED = re.compile(r"split (basis )?check|checked (split|name)|basis checked", re.I)


def day(n):
    return (TODAY - timedelta(days=n)).isoformat()


def basis(state="ok", reason=None, text=OK_TEXT):
    return {"state": state, "reason": reason, "split": None, "record_read_day": "2026-12-27", "text": text}


def entry(symbol="BW", *, score=100, sales="pass", a=9.24, b=8.47, a_day="2026-12-20", b_day="2026-12-24", why=None, price=4.54,
          cap=564_600_000, cap_age=48, mean=16.25, median=16.0, copy_age=24, on_file=True, failed=False, b_=None, act_age=20, **kw):
    """One finished entry, as `tab._entry` makes it, that meets everything; a test changes one thing."""
    target = {"mean": mean, "median": median} if on_file else {}
    usable = on_file and T._pos(mean) is not None
    out = {
        "symbol": symbol, "name": None, "on_file": on_file, "raw_targets": target, "copy_failed": failed,
        "sales": {"state": sales, "score": score, "source_text": "SEPA scan of 12-26", "source_day": "2026-12-26"},
        "price": None if price is None else {"raw": price, "value": price, "source": "stored close", "as_of": "2026-12-24",
                                             "as_of_kind": "close", "text": "$%s, close of 12-24" % price},
        "target": {"mean": mean, "median": median, "fetched_day": day(copy_age) if copy_age is not None and on_file else None,
                   "fetched_age_days": copy_age if on_file else None},
        "actions": {"latest_single_firm_day": day(act_age) if act_age is not None else None, "latest_single_firm_age_days": act_age,
                    "latest_single_firm": "Needham" if act_age is not None else None, "read_failed": False},
        "context": {"adr_pct": a, "adr_as_of": a_day, "adr_why": why, "adr_bars_pct": b, "adr_bars_day": b_day, "market_cap": cap,
                    "market_cap_as_of": day(cap_age) if cap_age is not None else None},
        "basis": (b_ if b_ is not None else basis()) if usable else None, "math": None, "band": None, "section": None}
    out.update(kw)
    return out


def judge(e=None, asked=None, **kw):
    b = O.judge(e if e is not None else entry(**kw), O.limits(asked)["values"], TODAY)
    assert set(b) == {"group", "legs", "action", "missing"} and [x["key"] for x in b["legs"]] == KEYS
    for x in b["legs"]:
        assert set(x) == {"key", "label", "state", "value", "text", "source", "as_of", "why"}
        assert x["state"] in (("none_found", "unknown") if x["key"] == "basis" else ("pass", "fail", "unknown"))
        assert (x["why"] is not None) == (x["state"] == "unknown"), x
        assert x["text"] and (x["source"] or x["state"] == "unknown")
    json.dumps(b, allow_nan=False)
    return b


def leg(key, *a, **kw):
    return next(x for x in judge(*a, **kw)["legs"] if x["key"] == key)


def state(key, *a, **kw):
    return leg(key, *a, **kw)["state"]


# ───────────────────────────────────────────── one name that meets everything, in full
def test_the_met_name_in_full():
    b = judge()
    legs = {x["key"]: (x["state"], x["value"], x["text"], x["source"], x["as_of"]) for x in b["legs"]}
    assert (b["group"], b["missing"]) == ("met", [])
    assert legs == {
        "score": ("pass", 100.0, "100/100, limit exactly 100", "SEPA scan of 12-26", "2026-12-26"),
        "adr": ("pass", 9.24, "9.24% on the High ADR tab (read 2026-12-20) · 8.47% from our stored bars to 2026-12-24",
                "SEPA scan and our stored daily bars", "2026-12-24"),
        "price": ("pass", 4.54, "$4.54, close of 12-24", "stored close", "2026-12-24"),
        "cap": ("pass", 564_600_000.0, "$565M, read 2026-11-09 (48 days ago), not today's", "Yahoo, our stored copy", "2026-11-09"),
        "target": ("pass", 0.279385, "27.9% of the mean target $16.25, copied 2026-12-03 (24 days ago); currency not on file",
                   "Yahoo via yfinance", "2026-12-03"),
        "basis": ("none_found", None, "no split on record from 2026-09-22 to 2026-12-27, the day it was read; when each target was set is "
                  "not on file, so the basis is not proven", "our stored split record", "2026-12-27")}
    assert b["action"] == {"day": day(20), "age_days": 20, "firm": "Needham", "old": False,
                           "text": "latest single-firm action 2026-12-07, Needham (20 days)"}
    assert dict((k, h) for k, h, _ in O.SECTIONS) == {"met": "Limits met, split basis not proven",
                                                      "unknown": "Undecided: something is missing"}


# ───────────────────────────────────────────── the edges of each limit
@pytest.mark.parametrize("key, kw, want", [
    ("score", {"score": 100}, "pass"), ("score", {"score": 99.9}, "fail"), ("score", {"score": 0, "sales": "fail"}, "fail"),
    ("score", {"score": 100, "sales": "fail"}, "pass"),
    ("price", {"price": 14.99}, "pass"), ("price", {"price": 15.0}, "fail"),
    ("cap", {"cap": 1_999_999_999}, "pass"), ("cap", {"cap": 2_000_000_000}, "fail"),
    ("cap", {"cap_age": 90}, "pass"), ("cap", {"cap_age": 91}, "unknown"), ("cap", {"cap": 9e9, "cap_age": 91}, "unknown"),
    ("cap", {"cap_age": None}, "unknown"),
    ("target", {"price": 5.0, "mean": 10.0}, "pass"), ("target", {"price": 5.00001, "mean": 10.0}, "fail"),
    ("target", {"copy_age": 90}, "pass"), ("target", {"copy_age": 91}, "unknown"), ("target", {"copy_age": None}, "unknown"),
    ("target", {"price": None}, "unknown"), ("price", {"price": None}, "unknown")])
def test_edges(key, kw, want):
    assert state(key, **kw) == want


@pytest.mark.parametrize("a, b, want", [(6.0, 6.0, "pass"), (5.99, 5.99, "fail"), (6.64, 5.17, "unknown"), (5.95, 6.84, "unknown"),
                                        (9.2, None, "unknown"), (None, 2.0, "unknown"), (None, 9.0, "unknown"), (None, None, "unknown")])
def test_adr_needs_both_figures_on_one_side(a, b, want):
    x = leg("adr", a=a, b=b)
    assert x["state"] == want
    if a is not None and b is not None:
        assert "%.2f%%" % a in x["text"] and "%.2f%%" % b in x["text"]
        assert x["why"] == (O.ADR_SPLIT_WHY if want == "unknown" else None)


def test_a_figure_under_the_tabs_floor_is_not_said_to_be_on_the_tab():
    assert "in the SEPA scan, under the High ADR tab's floor (read" in leg("adr", a=3.99, b=3.0)["text"]
    assert "on the High ADR tab (read" in leg("adr", a=4.0, b=3.0)["text"]


@pytest.mark.parametrize("kw", [{"why": "not in the latest SEPA scan", "a": None}, {"why": O.ADR_NO_DAY, "a_day": None}, {"a_day": None},
                                {"a_day": day(17)}, {"b_day": None}, {"why": "the figure is 16 days old"}])
def test_an_adr_figure_that_cannot_be_dated_is_unknown_on_either_side_of_the_limit(kw):
    for v in (9.0, 2.0):
        x = leg("adr", **dict({"a": v, "b": v}, **kw))
        assert x["state"] == "unknown" and x["why"]
    assert state("adr", a_day=day(16)) == "pass"


def test_a_value_beside_its_limit_is_printed_apart_from_it():
    assert leg("cap", cap=1_999_999_999)["text"].startswith("$1,999,999,999, read")
    assert leg("cap", cap=2_000_000_000)["text"].startswith("$2B, read")
    assert leg("target", price=5.00001, mean=10.0)["text"].startswith("50.0001% of")
    assert leg("target", price=5.0, mean=10.0)["text"].startswith("50.0% of")


# ───────────────────────────────────────────── the first ADR figure and its day
SCAN_AT = (NOW - timedelta(days=1)).timestamp()


def stored(row=None, doc=None, now=NOW, at=SCAN_AT):
    return O.stored_adr(scan_row=row, generated_at=at, doc=doc, now=now)


def test_a_fast_scan_row_carries_the_day_of_the_research_read():
    read = (NOW - timedelta(days=6)).timestamp()
    row = {"adr_pct": 6.64, "from_cache": True, "as_of_close": "2026-12-24"}
    assert stored(row, {"cached_at": read, "adr_baseline": 6.64}) == {"pct": 6.64, "as_of": "2026-12-21", "why": None}
    for doc in (None, {}, {"cached_at": read}, {"cached_at": read, "adr_baseline": 6.63}, {"cached_at": SCAN_AT + 1, "adr_baseline": 6.64},
                {"cached_at": None, "adr_baseline": 6.64}):
        assert stored(row, doc) == {"pct": 6.64, "as_of": None, "why": O.ADR_NO_DAY}
    assert stored(dict(row, from_cache=False), None) == {"pct": 6.64, "as_of": "2026-12-24", "why": None}
    assert stored({"adr_pct": 6.64})["why"] == O.ADR_NO_DAY
    assert stored(None) == {"pct": None, "as_of": None, "why": "not in the latest SEPA scan"}
    for junk in (None, NAN, True, "6"):
        assert stored({"adr_pct": junk, "as_of_close": "2026-12-24"}) == {"pct": None, "as_of": None, "why": O.NO_ADR}


def test_the_figure_is_stale_at_sixteen_days_and_not_one_second_before():
    assert O.ADR_STALE_SEC is SALES.SALES_STALE_SEC and O.ADR_STALE_SEC == 16 * 86400
    row = {"adr_pct": 7.0, "from_cache": True}
    for age, why in ((O.ADR_STALE_SEC, "the figure is 16 days old"), (O.ADR_STALE_SEC - 1, None)):
        got = stored(row, {"cached_at": NOW.timestamp() - age, "adr_baseline": 7.0})
        assert got["why"] == why and got["as_of"]
        assert state("adr", a=7.0, b=7.0, a_day=got["as_of"], why=got["why"]) == ("unknown" if why else "pass")
    assert stored({"adr_pct": 7.0, "as_of_close": day(16)})["why"] and stored({"adr_pct": 7.0, "as_of_close": day(15)})["why"] is None


def test_high_adr_membership_is_the_tabs_own(monkeypatch):
    scan = {"generated_at": 1, "all_results": [{"symbol": "AAA", "adr_pct": 4.0}, {"symbol": "LOW", "adr_pct": 3.99},
                                               {"symbol": "ETF", "adr_pct": 9.0, "is_etf": True}, None, {"symbol": "NAN", "adr_pct": NAN}]}
    assert O.high_symbols(scan) == {"AAA"} and O.etf_symbols(scan) == {"ETF"}
    for empty in (None, {}, {"all_results": None}):
        assert O.high_symbols(empty) == O.etf_symbols(empty) == frozenset()
    monkeypatch.setattr(high_adr_tab, "build", lambda payload: {"rows": [{"symbol": "ZZZ"}]})
    assert O.high_symbols(scan) == {"ZZZ"}


# ───────────────────────────────────────────── the limits
def test_the_defaults_are_the_named_ones():
    assert O.limits() == {"values": {"score": 100.0, "adr": 6.0, "price": 15.0, "cap": 2e9, "ratio": 0.5, "target": "mean"},
                          "ignored": [], "params": {}}
    assert O.ADR_MIN_PCT is adr.ADR_MOMENTUM_MIN and O.CAP_OLD_DAYS is T.COPY_OLD_DAYS and O.TARGET_FIELD is T.HEAD_TARGET
    rows = O.limit_rows(DEFAULT)
    assert [(r["key"], r["param"], r["value"], r["default"]) for r in rows] == [
        ("score", "ov_score", 100.0, 100.0), ("adr", "ov_adr", 6.0, 6.0), ("price", "ov_price", 15.0, 15.0), ("cap", "ov_cap", 2e9, 2e9),
        ("ratio", "ov_ratio", 0.5, 0.5)]
    assert [r["text"] for r in rows] == ["exactly 100", "6% or more, on both figures", "under $15", "under $2B",
                                         "at most 50% of the mean target"]
    assert all(set(r) == {"key", "param", "label", "value", "default", "text"} for r in rows)


@pytest.mark.parametrize("param, key, bad, good", [
    ("ov_score", "score", ["-1", "100.1"], ["0", "100", "72.5"]), ("ov_adr", "adr", ["3.99", "100.1", "0"], ["4", "8", "100"]),
    ("ov_price", "price", ["0", "-5"], ["0.01", "500"]), ("ov_cap", "cap", ["0", "-1"], ["1", "5000000000"]),
    ("ov_ratio", "ratio", ["0", "1.01", "-0.5"], ["0.01", "1"])])
def test_a_limit_out_of_range_or_junk_is_the_default_and_is_named(param, key, bad, good):
    for v in bad + ["x", "nan", "NaN", "inf", "-inf", "1e999", "15%", "$5", True, [1], {}]:
        got = O.limits({param: v})
        assert got["values"] == DEFAULT and got["ignored"] == [O.IGNORED_WORDS[param]] and got["params"] == {}, v
    for v in good:
        got = O.limits({param: v})
        assert got["values"] == dict(DEFAULT, **{key: float(v)}) and got["ignored"] == []
        assert O.limits(got["params"])["values"] == got["values"], "the echoed text gives the same limit back"
        assert bool(got["params"]) == (float(v) != DEFAULT[key]) and all(isinstance(x, str) for x in got["params"].values())
    for blank in (None, "", "  "):
        assert O.limits({param: blank}) == O.limits()


def test_the_target_choice_and_the_words_of_what_was_ignored():
    assert O.limits({"ov_target": "median"}) == {"values": dict(DEFAULT, target="median"), "ignored": [], "params": {"ov_target": "median"}}
    assert O.limits({"ov_target": "mean"})["params"] == {}
    assert O.limits({"ov_target": "high", "ov_cap": "x"})["ignored"] == ["market cap limit", "mean or median choice"]
    assert O.limits({"ov_cap": "2500000000"})["params"] == {"ov_cap": "2500000000"}
    for junk in (None, "x", 5, []):
        assert O.limits(junk) == O.limits()


@pytest.mark.parametrize("asked, key, kw", [({"ov_score": "72"}, "score", {"score": 72}), ({"ov_adr": "4"}, "adr", {"a": 4.5, "b": 4.5}),
                                            ({"ov_price": "20"}, "price", {"price": 18.0, "mean": 90.0}),
                                            ({"ov_cap": "5000000000"}, "cap", {"cap": 3e9}),
                                            ({"ov_ratio": "0.9"}, "target", {"price": 8.0, "mean": 10.0}),
                                            ({"ov_target": "median"}, "target", {"price": 5.0, "mean": 9.0, "median": 11.0})])
def test_each_limit_really_moves_the_result(asked, key, kw):
    assert (state(key, **kw), judge(**kw)["group"]) == ("fail", "fail")
    assert (state(key, asked=asked, **kw), judge(asked=asked, **kw)["group"]) == ("pass", "met")
    assert "median target" in leg("target", asked={"ov_target": "median"})["text"]


# ───────────────────────────────────────────── the groups
VARIANTS = {
    "score": {"pass": {}, "fail": {"score": 72}, "unknown": {"score": None, "sales": "pending"}},
    "adr": {"pass": {}, "fail": {"a": 5.0, "b": 5.0}, "unknown": {"b": None}},
    "cap": {"pass": {}, "fail": {"cap": 3e9}, "unknown": {"cap": None}},
    "target": {"pass": {}, "fail": {"mean": 5.0}, "unknown": {"copy_age": 200}},
}


def test_NEG_met_appears_exactly_once_over_every_combination():
    """3^5 leg states x 2 split states. Price is judged from the legs, since one raw price feeds two of them."""
    met, seen = 0, set()
    for states in itertools.product(("pass", "fail", "unknown"), repeat=5):
        for split in ("none_found", "unknown"):
            legs = [{"key": k, "state": s} for k, s in zip(KEYS, states + (split,))]
            group = O.group_of(legs)
            seen.add(group)
            met += group == "met"
            assert group == ("fail" if "fail" in states else "met" if set(states) == {"pass"} and split == "none_found" else "unknown")
    assert met == 1 and seen == {"met", "fail", "unknown"}
    assert O.group_of([]) == O.group_of([{"key": "basis", "state": "none_found"}]) == "unknown", "no leg is never a pass"


def test_NEG_the_same_through_whole_entries():
    met = 0
    for combo in itertools.product(*(VARIANTS[k] for k in VARIANTS)):
        for split in (basis(), basis("unverified", "no_record", "split unverified: no split record on file")):
            kw = {}
            for k, s in zip(VARIANTS, combo):
                kw.update(VARIANTS[k][s])
            b = judge(b_=split, **kw)
            got = {x["key"]: x["state"] for x in b["legs"]}
            assert [got[k] for k in VARIANTS] == list(combo)
            assert b["missing"] == [O.SHORT[k] for k in KEYS if got[k] == "unknown"]
            met += b["group"] == "met"
    assert met == 1


@pytest.mark.parametrize("b", [basis("unverified", "split_before_copy", "split unverified: 3-for-1 split on 2022-03-24, on or before our copy day"),
                               basis("unverified", "no_record"), basis("quarantined", "split_after_copy"), basis("scale_unverified", "price_glitch"),
                               basis("scale_unverified", "price_jump_live"), basis("pass"), basis("none_found"), basis(None), basis(True),
                               basis("OK"), {}, {"state": ["ok"]}, "ok", 5])
def test_NEG_the_split_leg_is_only_none_found_or_unknown(b):
    e = entry()
    e["basis"] = b
    if not isinstance(b, dict):
        e["basis"] = None
    x = next(x for x in judge(e)["legs"] if x["key"] == "basis")
    assert x["state"] == "unknown" and judge(e)["group"] != "met"
    assert "proven" not in x["text"].replace("not proven", "") and not CHECKED.search(x["text"] + str(x["why"]))
    assert "pass" not in (x["text"] + x["why"]).lower()


def test_NEG_a_fail_beside_an_unknown_is_a_fail():
    b = judge(cap=None, price=20.0, mean=90.0)
    assert b["group"] == "fail" and b["missing"] == ["market cap"]
    assert O.lookup_text(b) == "Misses a known limit: price. Missing: market cap."
    assert O.lookup_text(judge(cap=None, b=None)) == "Undecided. Missing: ADR, market cap."
    assert O.lookup_text(judge()) == "Limits met, split basis not proven."


@pytest.mark.parametrize("sales", ["stale", "pending", "unknown", None, "PASS", 1])
def test_NEG_a_score_of_100_on_a_read_that_does_not_count_is_unknown(sales):
    assert state("score", score=100, sales=sales) == state("score", score=5, sales=sales) == "unknown"


@pytest.mark.parametrize("reason", O.PRICE_DOUBT)
@pytest.mark.parametrize("limit", ["0.01", "15", "1000000"])
def test_NEG_a_price_in_doubt_is_unknown_under_any_limit(reason, limit):
    b = judge(b_=basis("scale_unverified", reason, "Price scale unverified: x."), asked={"ov_price": limit})
    got = {x["key"]: x["state"] for x in b["legs"]}
    assert (got["price"], got["target"], got["basis"], b["group"]) == ("unknown",) * 4


def test_a_split_only_hold_keeps_the_price_leg_and_nothing_else():
    hold = basis("quarantined", "split_after_copy", "1-for-8 reverse split on 11-20, after our target copy of 11-10.")
    assert (state("price", b_=hold), state("price", b_=hold, price=20.0)) == ("pass", "fail")
    x = leg("target", b_=hold)
    assert (x["state"], x["value"]) == ("unknown", None) and "%" not in x["text"], "no distance is printed on a mixed share basis"
    assert judge(b_=hold)["group"] == "unknown" and judge(b_=hold, price=20.0)["group"] == "fail"


def test_NEG_a_split_unverified_name_is_never_met():
    b = judge(b_=basis("unverified", "record_starts_late", "split unverified: the split record starts after the span it must cover"))
    assert (b["group"], b["missing"]) == ("unknown", ["split basis"]) and state("target", b_=basis("unverified")) == "pass"


@pytest.mark.parametrize("age, old", [(0, False), (1, False), (90, False), (91, True), (147, True), (None, True)])
def test_NEG_the_firm_action_never_moves_a_name(age, old):
    for kw in ({}, {"cap": None}, {"cap": 3e9}):
        b = judge(act_age=age, **kw)
        assert b["group"] == judge(**kw)["group"] and b["legs"] == judge(**kw)["legs"] and b["action"]["old"] is old
    text = judge(act_age=age)["action"]["text"]
    assert text == ("no dated action on file" if age is None else "latest single-firm action %s, Needham (%d day%s)%s" % (
        day(age), age, "" if age == 1 else "s", ", over 90 days old" if old else ""))


def test_a_failed_actions_read_is_old_and_says_so():
    e = entry()
    e["actions"] = {"read_failed": True, "latest_single_firm_day": None, "latest_single_firm_age_days": None}
    b = judge(e)
    assert b["group"] == "met" and b["action"]["old"] is True and b["action"]["text"] == "broker actions could not be read"


def test_the_currency_and_the_age_are_always_said():
    for kw in ({}, {"price": None}, {"mean": None}, {"on_file": False}, {"failed": True, "mean": None}, {"copy_age": 200}, {"mean": 5.0},
               {"b_": basis("quarantined")}):
        assert leg("target", **kw)["text"].endswith("; currency not on file"), kw
    for kw in ({}, {"cap": 9e9}, {"cap_age": 200}, {"cap_age": 1}):
        assert re.search(r"\(\d+ days? ago\), not today's$", leg("cap", **kw)["text"]), kw
    assert "its age is unknown" in leg("cap", cap_age=None)["text"]


@pytest.mark.parametrize("bad", [None, NAN, INF, True, "100", [], {}])
def test_NEG_a_value_that_is_not_a_number_is_unknown_never_a_pass(bad):
    price = dict(entry()["price"], raw=bad)
    for key, kw in (("score", {"score": bad}), ("adr", {"a": bad}), ("adr", {"b": bad}), ("cap", {"cap": bad}), ("target", {"mean": bad})):
        e = entry(**kw)
        e["basis"] = basis()
        assert state(key, e) == "unknown", (key, bad)
        assert judge(e)["group"] == "unknown"
    e = dict(entry(), price=price)
    assert state("price", e) == state("target", e) == "unknown"


def test_NEG_an_empty_entry_does_not_raise_and_is_unknown():
    for e in ({"symbol": "X"}, dict.fromkeys(entry()), dict(entry(), context=None, price=None, basis=None, sales=None, actions=None, target=None)):
        b = judge(e)
        assert b["group"] == "unknown" and len(b["missing"]) >= 5 and b["action"]["old"] is True


# ───────────────────────────────────────────── every name together
def build(entries, high=(), etfs=(), asked=None):
    return O.build(entries, high=high, etfs=etfs, values=O.limits(asked)["values"], today=TODAY)


def test_a_high_adr_name_without_a_target_is_judged_and_counted():
    world = [entry(), entry("RXRX", on_file=False), entry("FAILD", on_file=False, price=40.0), entry("COPYF", mean=None, median=None, failed=True),
             entry("EMPTY", mean=None, median=None), entry("PLAIN", mean=None, median=None), entry("ETF"), entry("GHOST", on_file=False)]
    r = build(world, high={"BW", "RXRX", "FAILD", "COPYF", "EMPTY"}, etfs={"ETF"})
    group = {e["symbol"]: g for g in ("met", "unknown", "fail") for e in r[g]}
    assert group == {"BW": "met", "RXRX": "unknown", "COPYF": "unknown", "EMPTY": "unknown", "FAILD": "fail"}
    assert r["counts"] == {"judged": 5, "met": 1, "unknown": 3, "fail": 1, "fail_with_unknown": 1, "unknown_no_target": 3, "fail_no_target": 1,
                           "not_judged": 2}, "PLAIN and the ETF are on file; GHOST is not, so it is not counted"
    by = {e["symbol"]: e["overlap"] for g in ("unknown", "fail") for e in r[g]}
    assert by["RXRX"]["missing"] == ["price against target", "split basis"]
    texts = {s: next(x["text"] for x in by[s]["legs"] if x["key"] == "target") for s in ("RXRX", "COPYF", "EMPTY")}
    assert texts == {"RXRX": "no target copy on file; currency not on file",
                     "COPYF": "our target copy of 2026-12-03 failed; currency not on file",
                     "EMPTY": "our copy of 2026-12-03 holds no mean target; currency not on file"}
    assert r["line"] == ("1 name meets the five limits, split basis not proven · 3 undecided, 3 of them High ADR names without a usable "
                         "target · 1 misses a known limit")


def test_the_line_at_other_sizes():
    c = {"met": 0, "unknown": 1, "fail": 1621, "unknown_no_target": 0}
    assert O._line(c) == "0 names meet the five limits, split basis not proven · 1 undecided · 1,621 miss a known limit"
    assert "1 undecided, 1 of them a High ADR name without a usable target ·" in O._line(dict(c, unknown_no_target=1))
    assert "19 of them High ADR names without a usable target" in O._line(dict(c, unknown=124, unknown_no_target=19))


def test_the_order_of_both_lists():
    met = [entry("CCC", mean=10.0), entry("BBB", mean=20.0), entry("AAA", mean=20.0)]
    unknown = [entry("TWO", cap=None, b=None, mean=99.0), entry("NOPT", price=None), entry("ONEB", cap=None, mean=12.0),
               entry("ONEA", cap=None, mean=30.0), entry("ONEZ", score=None, on_file=True, b_=basis())]
    r = build(met + unknown)
    assert [e["symbol"] for e in r["met"]] == ["AAA", "BBB", "CCC"]
    assert [e["symbol"] for e in r["unknown"]] == ["ONEA", "ONEZ", "ONEB", "TWO", "NOPT"], "fewest missing, then price against target, unknown last"


def test_NEG_the_entries_are_never_changed_and_the_rows_are_new():
    world = [entry(), entry("U", cap=None), entry("F", price=40.0), entry("N", on_file=False)]
    before = copy.deepcopy(world)
    r = build(world, high={"N"})
    assert world == before and all("overlap" not in e for e in world)
    assert all(e["overlap"]["group"] == g for g in ("met", "unknown", "fail") for e in r[g])
    values = O.limits()["values"]
    O.judge(world[0], values, TODAY)
    assert values == DEFAULT


def test_the_counts_add_up_at_any_limits():
    world = [entry("S%d" % i, score=[100, 72, None][i % 3], cap=[1e9, None][i % 2], price=[4.0, 18.0][i % 5 == 0]) for i in range(60)]
    for asked in (None, {"ov_score": "72"}, {"ov_price": "50", "ov_ratio": "1"}):
        c = build(world, asked=asked)["counts"]
        assert c["judged"] == c["met"] + c["unknown"] + c["fail"] == 60 and c["fail_with_unknown"] <= c["fail"]


# ───────────────────────────────────────────── words and source
def strings(v):
    if isinstance(v, dict):
        return [s for x in v.values() for s in strings(x)]
    if isinstance(v, (list, tuple)):
        return [s for x in v for s in strings(x)]
    return [v] if isinstance(v, str) else []


def test_NEG_every_served_string():
    texts = strings([O.SECTIONS, O.HONESTY, list(O.IGNORED_WORDS.values()), O.limit_rows(DEFAULT)])
    bases = [basis(), basis("unverified", "no_record", "split unverified: no split record on file"), basis("quarantined", "split_after_copy", "1-for-8")]
    for b_ in bases:
        for kw in ({}, {"score": None}, {"a": None}, {"b": None}, {"price": None}, {"cap": None}, {"cap_age": None}, {"cap_age": 200},
                   {"mean": None}, {"on_file": False}, {"copy_age": 200}, {"copy_age": None}, {"act_age": None}, {"act_age": 200}, {"mean": 5.0}):
            b = judge(b_=b_, **kw)
            texts += strings(b) + [O.lookup_text(b)]
    for t in texts:
        assert not BANNED.search(t) and not CHECKED.search(t) and "None" not in t and "fud" not in t.lower(), t
        assert "proven" not in t.replace("not proven", "").replace("basis is proven", "")
    assert O.HONESTY == ("A research filter on stored numbers. Not a setup, not a signal, not measured. A missing value is never counted as a "
                         "pass. No name's split basis is proven: the dates of the individual targets are not on file. Yahoo gives no target "
                         "currency on file, so a foreign listing can show a false gap.")
    assert not BANNED.search(SRC) and not CHECKED.search(SRC) and not _attribution_violations(SRC)


def test_source_no_store_no_clock_no_second_adr_formula():
    tree = ast.parse(SRC)
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {"utcnow", "find", "find_one", "create_index", "update_one", "insert_one", "MongoClient", "open", "mean", "iloc", "served"}
    assert "datetime.now" not in SRC and "load_latest_" + "shared" not in SRC and "pandas" not in SRC
    typed = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) in (int, float)}
    assert not typed & {6, 6.0, 4, 4.0, 90, 16}, "imported by name, never typed"
    for name in ("SCORE_EXACT", "PRICE_MAX, CAP_MAX, RATIO_MAX", "TARGET_FIELD", "CAP_OLD_DAYS", "ADR_STALE_SEC"):
        assert "HIS CALL (provisional)" in next(x for x in SRC.splitlines() if x.startswith(name + " ="))


# ───────────────────────────────────────────── V5, V6 (verifier, 2026-12-27)
@pytest.mark.parametrize("key, kw", [("cap", {"cap_age": -1}), ("cap", {"cap_age": -64}), ("target", {"copy_age": -5}), ("adr", {"a_day": day(-1)}),
                                     ("adr", {"b_day": day(-1)})])
def test_NEG_a_day_still_to_come_is_unknown_never_met(key, kw):
    b = judge(**kw)
    x = next(x for x in b["legs"] if x["key"] == key)
    assert (x["state"], b["group"]) == ("unknown", "unknown") and "still to come" in x["why"] and not re.search(r"-\d+ day", x["text"])
    over = {"cap": {"cap": 9e9}, "target": {"mean": 5.0}, "adr": {"a": 1.0, "b": 1.0}}[key]
    assert state(key, **dict(kw, **over)) == "unknown", "it is no fail either"


def test_a_value_read_today_still_passes():
    assert judge(cap_age=0, copy_age=0, a_day=day(0), b_day=day(0))["group"] == "met"


@pytest.mark.parametrize("price, want, shown", [
    (14.996, "pass", "$14.996"), (14.9999999, "pass", "$14.9999999"), (15.004, "fail", "$15.004"), (15.0, "fail", "$15.00"), (14.99, "pass", "$14.99"),
    (14.994, "pass", "$14.99"), (15.006, "fail", "$15.01")])
def test_a_price_beside_its_limit_is_judged_raw_and_printed_apart(price, want, shown):
    e = entry(mean=90.0)
    e["price"] = dict(e["price"], raw=price, value=T.round_price(price), text="%s, close of 12-24" % T.price_text(price))
    x = leg("price", e)
    assert (x["state"], x["value"], x["text"]) == (want, price, shown + ", close of 12-24")
    assert e["price"]["text"].startswith(T.price_text(price)), "the entry is not changed"


def test_the_price_words_follow_the_asked_limit():
    def text(price, limit):
        e = entry()
        e["price"] = dict(e["price"], raw=price, text=None)
        return leg("price", e, asked={"ov_price": limit})["text"]
    assert text(4.996, "5") == "$4.996" and text(4.996, "15") == "$5.00" and text(0.50001, "0.5") == "$0.50001" and text(0.5, "0.5") == "$0.5000"
    assert text(14.9955, "14.996") == "$14.9955"
