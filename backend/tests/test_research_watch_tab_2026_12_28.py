"""🔬 Research Watch List: the reads, the "now" label and the tab's answer (build spec 2026-12-28 §3.4, §3.5, package R2).

Dot, for Ajay, 2026-12-28: "Pins survive daily ranking or filter changes until explicitly archived" / "unknown not pass".

Mongo is the house fake behind the real read-only handle; every write, provider and order path raises (`_guards` of the #42 tab
test). The scan file is never there: `load_latest_shared` fails the test. Every ticker is made up. The JSON fixture is this file's
own answer, byte for byte: `AT_WRITE_FIXTURES=1` rewrites it, and the frontend's fixture test reads it.
"""
from __future__ import annotations

import copy
import itertools
import json
import re
from datetime import date, datetime, timedelta, timezone

import pytest

from analyst_targets import overlap as O
from analyst_targets import read as R
from analyst_targets import tab as AT
from chart_maps import news_fud
from research_watch import qualify as Q
from research_watch import read as READ
from research_watch import seed, store
from research_watch import tab as RT
from sepa import buyable_verdict as BV
from sepa import scanner
from tests.test_analyst_targets_paging_2026_12_27 import heavy, heavy_news
from tests.test_analyst_targets_sales_2026_12_27 import FAIL_REV, PENDING, strings
from tests.test_analyst_targets_tab_2026_12_27 import (BANNED, CHECKED, HERE, NOW, OWNER, TODAY, TOP_REV, WEAK_REV, World,  # noqa: F401
                                                       _guards, _pin as pin_file, env)
from tests.test_sepa_contracts import _attribution_violations

FIX = HERE / "fixtures" / "research_watch_served_2026_12_28.json"
UTC = timezone.utc
NEW_RUN, OLD_RUN = "run-new", "run-old"
SCAN_AT = int((NOW - timedelta(days=1)).timestamp())
SCAN_DAY = "2026-12-26"
OK = dict(price=4.54, mean=16.25, rev=TOP_REV, adr_pct=9.24, bars_adr=8.47, cap=564_600_000)
SNAP_KEYS = ("symbol", "adr_pct", "fundamentals")
ADDED = datetime(2026, 12, 28, 3, 0)                    # as Mongo hands it back: UTC without a zone, and still Dec 27 in New York


# ───────────────────────────────────────────── a roster beside the #42 world
def group(w, key, label=None, *, kind="theme", order=10):
    w.db.add(store.GROUPS_COLL, **store.new_group(key, label or key.title(), kind=kind, order=order, now=ADDED, by="owner"))


def pin(w, key, sym, **kw):
    doc = store.new_pin(key, sym, reason=kw.pop("reason", "To look at again"), now=kw.pop("now", ADDED), by="owner")
    w.db.add(store.PINS_COLL, **dict(doc, **kw))


def name(w, sym, *, etf=False, sector="Technology", company=True, **kw):
    """A name that meets every rule; a test changes one thing. `etf` = the stored flag, or None for no record."""
    w.name(sym, **dict(OK, **kw))
    if etf is not None:
        w.db.add(READ.ETF_COLL, _id=sym, payload={"is_etf": etf, "symbol": sym}, cached_at=int((NOW - timedelta(days=5)).timestamp()))
    if company:
        w.db.add(READ.COMPANIES_COLL, _id=f"c-{sym}", symbol=sym, name=f"{sym} Holdings", sector=sector, exchange="NMS")


def archive_scan(w, *, run=NEW_RUN, at=SCAN_AT, analyzed=None, skip=()):
    """The world's scan as the archive keeps it: the run, and its rows without a verdict, a name or a class."""
    rows = [r for r in w.scan["all_results"] if r["symbol"] not in skip]
    w.db.add(READ.RUNS_COLL, _id=run, generated_at=at, analyzed=len(rows) if analyzed is None else analyzed)
    for r in rows:
        w.db.add(READ.SNAPSHOTS_COLL, _id=f"{run}-{r['symbol']}", scan_run_id=run, generated_at=at, stage=2, stage_label="Advancing",
                 rs_rank=88, last_close=4.54, entry_setup={"pivot": 5.0, "stop": 4.0}, **{k: r.get(k) for k in SNAP_KEYS})


def no_scan_file():
    raise AssertionError("the scan file was opened")


@pytest.fixture
def bind(env, monkeypatch):
    def go(w):
        env(w)
        monkeypatch.setattr(scanner, "load_latest_shared", no_scan_file)
        return w
    return go


def one(sym="ZZOK", **kw):
    w = World()
    name(w, sym, **kw)
    group(w, "alpha")
    pin(w, "alpha", sym)
    return w


def served(**kw):
    p = RT.served(now=NOW, **kw)
    assert p["status"] == "ready", p["reason"]
    return p


def syms(p):
    return [r["symbol"] for r in p["list"]["rows"]]


def only(p):
    assert len(p["list"]["rows"]) == 1
    return p["list"]["rows"][0]


def parts(row):
    return {x["key"]: x["state"] for x in row["now"]["parts"]}


def whole(**kw):
    rows, n = [], 1
    while True:
        p = served(page=str(n), **kw)
        g = p["list"]["page"]
        assert (g["number"], g["from"], g["to"]) == (n, len(rows) + 1 if g["total"] else 0, len(rows) + len(p["list"]["rows"]))
        rows += p["list"]["rows"]
        if n >= g["pages"]:
            assert len(rows) == g["total"]
            return p, rows
        n += 1


def keys_of(v):
    if isinstance(v, dict):
        return set(v) | set().union(*map(keys_of, v.values()), set())
    return set().union(*map(keys_of, v), set()) if isinstance(v, list) else set()


# ───────────────────────────────────────────── the label
ETFS = {"pass": Q.NOT_ETF, "fail": Q.ETF, "unknown": "unknown"}


def entry_of(price, adr, sales, weak=False):
    def leg(key, state):
        return {"key": key, "state": state, "text": f"{key} words", "as_of": "2026-12-24", "why": "why" if state == "unknown" else None}
    return {"overlap": {"legs": [leg("price", price), leg("adr", adr)]}, "close": {"day": "2026-12-24"},
            "sales": {"state": sales, "weak_base": weak, "mark": sales, "source_day": SCAN_DAY, "reason": "words", "note": None}}


def test_all_81_combinations_and_met_exactly_once():
    seen = []
    for price, adr, sales, etf in itertools.product(("pass", "fail", "unknown"), repeat=4):
        b = Q.now_block(entry_of(price, adr, sales), {"state": ETFS[etf], "day": None, "why": None}, SCAN_DAY, today=TODAY)
        states = {"price": price, "adr": adr, "sales": sales, "etf": etf}
        assert {x["key"]: x["state"] for x in b["parts"]} == states
        want = "fail" if "fail" in states.values() else "unknown" if "unknown" in states.values() else "met"
        assert b["state"] == want
        assert b["days_text"] == "close of 2026-12-24, scan of 2026-12-26"
        assert b["weak_base"] is (False if sales == "pass" else None)
        words = {"price": "price", "adr": "ADR", "sales": "sales check", "etf": "an ETF" if want == "fail" else "ETF class"}
        named = ", ".join(words[k] for k, v in states.items() if v == want)
        assert b["text"] == {"met": "Meets the cohort rules now", "fail": f"Not qualified now: {named}",
                             "unknown": f"Cannot tell now: {named}"}[want]
        seen.append(b["state"])
    assert len(seen) == 81 and seen.count("met") == 1


@pytest.mark.parametrize("sales", ["pending", "stale", "unknown", None, "PASS", True, "met"])
def test_NEG_no_other_sales_state_is_a_pass(sales):
    b = Q.now_block(entry_of("pass", "pass", sales), {"state": Q.NOT_ETF, "day": None, "why": None}, SCAN_DAY, today=TODAY)
    assert b["state"] == "unknown" and b["weak_base"] is None and b["parts"][2]["state"] == "unknown" and b["parts"][2]["why"]


@pytest.mark.parametrize("entry", [{}, {"overlap": None}, {"overlap": {"legs": []}}, {"overlap": {"legs": [{"key": "price", "state": "none_found", "text": "x", "as_of": None, "why": None}]}, "sales": {"state": "pass"}}])
def test_NEG_a_missing_or_odd_block_is_unknown(entry):
    b = Q.now_block(entry, {}, None)
    assert b["state"] == "unknown" and "pass" not in {x["state"] for x in b["parts"] if x["key"] != "sales"}
    assert b["days_text"] == "no stored close, no complete SEPA scan on file"


@pytest.mark.parametrize("price, etf, state", [("pass", Q.NOT_ETF, "met"), ("unknown", Q.NOT_ETF, "unknown"), ("fail", Q.NOT_ETF, "fail"), ("pass", Q.ETF, "fail")])
def test_a_weak_base_is_said_in_every_state_and_stays_a_pass(price, etf, state):
    b = Q.now_block(entry_of(price, "pass", "pass", weak=True), {"state": etf, "day": None, "why": None}, SCAN_DAY, today=TODAY)
    assert b["state"] == state and b["weak_base"] is True and b["text"].endswith(" · weak revenue base")
    assert b["parts"][2]["state"] == "pass" and b["parts"][2]["why"] == Q.SALES.WEAK_BASE_NOTE


def test_NEG_a_sales_read_dated_tomorrow_is_never_a_pass():
    e = entry_of("pass", "pass", "pass")
    e["sales"]["source_day"] = (TODAY + timedelta(days=1)).isoformat()
    b = Q.now_block(e, {"state": Q.NOT_ETF, "day": None, "why": None}, SCAN_DAY, today=TODAY)
    assert b["state"] == "unknown" and "still to come" in b["parts"][2]["why"]


# ───────────────────────────────────────────── the ETF class
TECH = {"sector": "Technology"}


@pytest.mark.parametrize("record, company, state", [
    ({"payload": {"is_etf": False}}, TECH, "not_etf"), ({"payload": {"is_etf": True}}, TECH, "etf"), ({"payload": {"is_etf": True}}, None, "etf"),
    ({"payload": {"is_etf": False}}, {"sector": None}, "unknown"), ({"payload": {"is_etf": False}}, {"sector": "  "}, "unknown"),
    ({"payload": {"is_etf": False}}, {}, "unknown"), ({"payload": {"is_etf": False}}, None, "unknown"), ({"payload": {}}, TECH, "unknown"),
    ({"payload": None}, TECH, "unknown"), ({}, TECH, "unknown"), (None, TECH, "unknown"), ({"payload": {"is_etf": 0}}, TECH, "unknown"),
    ({"payload": {"is_etf": 1}}, TECH, "unknown"), ({"payload": {"is_etf": "false"}}, TECH, "unknown"), ({"payload": {"is_etf": None}}, TECH, "unknown")])
def test_the_etf_class_needs_more_than_a_stored_false(record, company, state):
    c = Q.etf_class(dict(record, cached_at=NOW.timestamp()) if record else record, company, today=TODAY)
    assert c["state"] == state and (c["why"] is None) == (state != "unknown")


def test_NEG_a_fund_record_dated_tomorrow_does_not_clear_a_name():
    at = (NOW + timedelta(days=2)).timestamp()
    assert Q.etf_class({"payload": {"is_etf": False}, "cached_at": at}, TECH, today=TODAY)["state"] == "unknown"
    assert Q.etf_class({"payload": {"is_etf": True}, "cached_at": at}, TECH, today=TODAY)["state"] == "etf"


@pytest.mark.parametrize("stamp", [None, 0, -5, 1.0, 946_702_799, "2026-12-20", True, float("nan"), "none stored"])
def test_NEG_a_fund_record_without_a_usable_day_does_not_clear_a_name(bind, stamp):
    """946,702,799 = the last second of 1999 in New York."""
    dated = {} if stamp == "none stored" else {"cached_at": stamp}
    c = Q.etf_class(dict({"payload": {"is_etf": False}}, **dated), TECH, today=TODAY)
    assert c == {"state": "unknown", "day": None, "why": "the record has no usable day"}
    assert Q.etf_class(dict({"payload": {"is_etf": True}}, **dated), TECH, today=TODAY) == {"state": "etf", "day": None, "why": None}
    bind(w := one())
    archive_scan(w)
    doc = w.db[READ.ETF_COLL].docs["ZZOK"]
    del doc["cached_at"]
    doc.update(dated)
    r = only(served())
    assert r["now"]["text"] == "Cannot tell now: ETF class" and r["now"]["parts"][3]["text"] == "ETF class unknown"
    assert r["strict"] == {"group": "unknown", "text": "Undecided. Missing: ETF class."}


def test_the_first_day_of_2000_is_a_day():
    c = Q.etf_class({"payload": {"is_etf": False}, "cached_at": 946_702_800}, TECH, today=TODAY)
    assert c == {"state": "not_etf", "day": "2000-01-01", "why": None}


def test_an_etf_is_not_judged_by_the_strict_filter_and_is_not_qualified(bind):
    bind(w := one(etf=True))
    archive_scan(w)
    r = only(served())
    assert r["strict"] == {"group": "not_judged", "text": "Not judged: an ETF"} and "overlap" not in r["facts"]
    assert r["now"]["state"] == "fail" and r["now"]["text"] == "Not qualified now: an ETF"
    assert parts(r) == {"price": "pass", "adr": "pass", "sales": "pass", "etf": "fail"}


@pytest.mark.parametrize("kw", [dict(sector=None), dict(company=False), dict(etf=None)])
def test_NEG_an_unknown_class_with_every_leg_met_is_never_met(bind, kw):
    bind(w := one(**kw))
    archive_scan(w)
    r = only(served())
    assert r["now"]["state"] == "unknown" and r["now"]["text"] == "Cannot tell now: ETF class"
    assert r["strict"] == {"group": "unknown", "text": "Undecided. Missing: ETF class."}
    assert r["facts"]["overlap"]["group"] == "unknown" and r["facts"]["overlap"]["missing"] == ["ETF class"]


def test_the_strict_filter_changes_no_judged_block():
    judged = {"group": O.MET, "missing": [], "legs": []}
    keep = copy.deepcopy(judged)
    assert Q.strict_of(judged, {"state": "unknown"})[0]["group"] == "unknown" and judged == keep
    assert Q.strict_of(judged, {"state": Q.NOT_ETF}) == ({"group": "met", "text": O.lookup_text(judged)}, judged)
    missed = {"group": O.FAIL, "missing": [], "legs": [{"key": "cap", "state": "fail"}]}
    assert Q.strict_of(missed, {"state": "unknown"})[0] == {"group": "fail", "text": "Misses a known limit: market cap."}


# ───────────────────────────────────────────── one good name, end to end
def test_a_name_that_meets_everything(bind):
    bind(w := one())
    archive_scan(w)
    p = served()
    r = only(p)
    assert r["now"] == dict(r["now"], state="met", text="Meets the cohort rules now", weak_base=False,
                            days_text="close of 2026-12-24, scan of 2026-12-26")
    assert r["strict"] == {"group": "met", "text": "Limits met, split basis not proven."} and r["facts"]["overlap"]["group"] == "met"
    assert r["name"] == r["facts"]["name"] == "ZZOK Holdings", "the archive holds no name: the company record does"
    assert r["chart"] == {"stage": 2, "rs_rank": 88, "day": SCAN_DAY, "text": "Stage 2, RS rank 88, scan of 2026-12-26"}
    assert r["listing"] == {"state": "on_file", "exchange": "NMS", "text": "On file, exchange code NMS"}
    assert r["pin"]["added_day"] == "2026-12-27", "03:00 UTC is still the day before in New York"
    assert (p["session_close"], p["scan_at"][:10], p["generated_at"][:10]) == ("2026-12-24", SCAN_DAY, "2026-12-27")
    assert p["groups"][0]["now"] == {"met": 1, "unknown": 0, "fail": 0, "weak_base": 0}
    assert p["groups"][0]["line"] == "1 pin · 1 meets the cohort rules now · 0 cannot tell · 0 not qualified"
    assert p["counts"] == {"pins": 1, "names": 1, "groups": 1, "archived": 0, "not_on_file": 0, "line": "1 pin · 1 name · 1 group · 0 archived"}


def test_a_weak_base_is_counted_in_the_group_and_said_on_the_card(bind):
    bind(w := one(rev=WEAK_REV))
    archive_scan(w)
    p = served()
    assert only(p)["now"]["text"] == "Meets the cohort rules now · weak revenue base"
    assert p["groups"][0]["now"]["weak_base"] == 1 and p["groups"][0]["line"].endswith("1 on a weak revenue base")


@pytest.mark.parametrize("kw, part, state", [
    (dict(price=20.0), "price", "fail"), (dict(price=15.0), "price", "fail"), (dict(closes=[]), "price", "unknown"), (dict(last=date(2026, 12, 10)), "price", "unknown"),
    (dict(adr_pct=5.0, bars_adr=5.0), "adr", "fail"), (dict(bars_adr=5.0), "adr", "unknown"), (dict(adr_days=17), "adr", "unknown"),
    (dict(baseline=9.0), "adr", "unknown"), (dict(rev=FAIL_REV), "sales", "fail"), (dict(rev=PENDING["rev"]), "sales", "unknown")])
def test_each_rule_can_miss_or_be_unknown_on_real_stores(bind, kw, part, state):
    bind(w := one(**kw))
    archive_scan(w)
    r = only(served())
    assert parts(r)[part] == state and r["now"]["state"] == state


def test_NEG_a_scan_stamped_in_the_future_never_reads_met(bind):
    bind(w := one())
    archive_scan(w, at=int((NOW + timedelta(days=2)).timestamp()))
    p = served()
    r = only(p)
    assert r["now"]["state"] == "unknown" and parts(r)["sales"] == parts(r)["adr"] == "unknown"
    assert r["strict"]["group"] == "unknown" and r["facts"]["overlap"]["group"] == "unknown"
    assert r["facts"]["sales"]["state"] != "pass" and p["scan_at"] is None and r["chart"]["text"] == Q.NO_SCAN_TEXT


@pytest.mark.parametrize("ahead", [1, 60, 2 * 86400])
def test_a_scan_stamped_after_now_is_passed_over_for_the_older_complete_one(bind, ahead):
    w = bind(one())
    archive_scan(w, run=OLD_RUN)
    for i in range(READ.RUNS_TRIED + 1):                           # more of them than runs are tried
        archive_scan(w, run=f"ahead-{i}", at=int(NOW.timestamp()) + ahead + i)
    p = served()
    assert READ.scan_of(R.handle(), ["ZZOK"], now=NOW)["generated_at"] == SCAN_AT
    assert p["scan_at"][:10] == SCAN_DAY and only(p)["now"]["state"] == only(p)["strict"]["group"] == "met"


def test_a_scan_stamped_at_this_very_second_is_used(bind):
    w = bind(one())
    archive_scan(w, at=int(NOW.timestamp()))
    assert READ.scan_of(R.handle(), ["ZZOK"], now=NOW)["generated_at"] == int(NOW.timestamp())


# ───────────────────────────────────────────── the archived scan
def test_the_archived_rows_mark_is_the_canonical_one(bind):
    w = World()
    revs = {"ZZA": TOP_REV, "ZZB": FAIL_REV, "ZZC": PENDING["rev"], "ZZD": WEAK_REV}
    for s, rev in revs.items():
        name(w, s, rev=rev)
    archive_scan(bind(w))
    scan = READ.scan_of(R.handle(), list(revs), now=NOW)
    assert scan["generated_at"] == SCAN_AT and {r["symbol"] for r in scan["all_results"]} == set(revs)
    for r in scan["all_results"]:
        assert r["buy_verdict"]["bonde"] == BV.compute({"fundamentals": r["fundamentals"]})["bonde"] and r["from_cache"] is True
        assert set(r) == {"symbol", "adr_pct", "fundamentals", "stage", "stage_label", "rs_rank", "from_cache", "buy_verdict"}


def test_NEG_a_malformed_archived_row_is_no_mark(bind):
    w = bind(one())
    w.scan["all_results"][0]["fundamentals"] = {"sales": {"score": 90, "consecutive_growth_q": "many"}}
    archive_scan(w)
    r = only(served())
    assert parts(r)["sales"] == "unknown" and r["now"]["state"] == "unknown"


def test_a_half_written_newest_run_is_passed_over(bind):
    w = bind(World())
    for s in ("ZZA", "ZZB"):
        name(w, s)
    archive_scan(w, run=OLD_RUN, at=SCAN_AT - 86400)
    archive_scan(w, skip=("ZZB",), analyzed=2)                     # ZZA is in it already
    assert READ.scan_of(R.handle(), ["ZZA", "ZZB"], now=NOW)["generated_at"] == SCAN_AT - 86400
    archive_scan(w, run="third", at=SCAN_AT + 60, analyzed=3)      # two incomplete ones on top: no scan, not a third try
    assert READ.scan_of(R.handle(), ["ZZA", "ZZB"], now=NOW) == {}


@pytest.mark.parametrize("analyzed", [0, True, "1", 1.0, 2])
def test_NEG_a_run_whose_size_cannot_be_confirmed_is_not_used(bind, analyzed):
    w = bind(one())
    archive_scan(w, analyzed=analyzed)
    w.db[READ.RUNS_COLL].docs[NEW_RUN]["analyzed"] = analyzed
    assert READ.scan_of(R.handle(), ["ZZOK"], now=NOW) == {}


def test_without_a_complete_scan_everything_it_feeds_is_unknown_and_the_file_is_never_opened(bind):
    w = bind(one())
    archive_scan(w, analyzed=5)
    p = served()                                                   # `load_latest_shared` would fail this test
    r = only(p)
    assert parts(r) == {"price": "pass", "adr": "unknown", "sales": "unknown", "etf": "pass"} and p["scan_at"] is None
    assert r["now"]["parts"][1]["why"] == r["chart"]["text"] == "no complete SEPA scan on file"
    assert r["now"]["days_text"] == "close of 2026-12-24, no complete SEPA scan on file"


def test_an_empty_scan_never_falls_back_to_the_file_and_a_given_one_is_used(env, monkeypatch):
    w = env(World().name("ZZA", **OK))
    monkeypatch.setattr(scanner, "load_latest_shared", no_scan_file)
    assert R.blocks_for(["ZZA"], now=NOW, with_context=True, scan={})["ZZA"]["name"] is None
    assert R.blocks_for(["ZZA"], now=NOW, with_context=True, scan=w.scan)["ZZA"]["name"] == "ZZA Inc"
    with pytest.raises(AssertionError):
        R.blocks_for(["ZZA"], now=NOW, with_context=True)
    monkeypatch.setattr(scanner, "load_latest_shared", lambda: w.scan)
    assert R.blocks_for(["ZZA"], now=NOW, with_context=True) == R.blocks_for(["ZZA"], now=NOW, with_context=True, scan=w.scan)


# ───────────────────────────────────────────── pins survive
def survivors():
    w = World()
    group(w, "alpha")
    for i, s in enumerate(("ZZA", "ZZB", "ZZC")):
        name(w, s)
        pin(w, "alpha", s, rank=i + 1)
    return w


def ruin(w, how):
    if how == "fails":
        name(w, "ZZB", price=50.0, adr_pct=1.0, bars_adr=1.0, rev=FAIL_REV)
        w.scan["all_results"] = [r for i, r in enumerate(w.scan["all_results"]) if i != 1]
    if how == "scan":
        w.scan["all_results"] = [r for r in w.scan["all_results"] if r["symbol"] != "ZZB"]
    if how == "bars":
        del w.db[R.PRICE_COLL].docs["ZZB"]
    if how == "etf":
        w.db[READ.ETF_COLL].docs["ZZB"]["payload"]["is_etf"] = True
    if how == "gone":
        for c in w.db.colls:
            if c not in (store.PINS_COLL, store.GROUPS_COLL):
                w.db[c].docs = {k: d for k, d in w.db[c].docs.items() if "ZZB" not in (k, d.get("symbol"))}
        w.scan["all_results"] = [r for r in w.scan["all_results"] if r["symbol"] != "ZZB"]


@pytest.mark.parametrize("how, state", [("fails", "fail"), ("scan", "unknown"), ("bars", "unknown"), ("etf", "fail"), ("gone", "unknown")])
def test_a_pin_keeps_its_place_whatever_happens_to_the_name(bind, how, state):
    w = bind(survivors())
    ruin(w, how)
    archive_scan(w)
    p = served()
    assert syms(p) == ["ZZA", "ZZB", "ZZC"] and p["counts"]["pins"] == 3
    assert [r["now"]["state"] for r in p["list"]["rows"]] == ["met", state, "met"]


def test_a_name_outside_the_scan_is_not_called_a_failed_screen(bind):
    w = bind(survivors())
    ruin(w, "scan")
    archive_scan(w)
    r = served()["list"]["rows"][1]
    assert r["chart"] == {"stage": None, "rs_rank": None, "day": SCAN_DAY, "text": "not in the latest SEPA scan; that is not a failed screen"}


def test_the_order_is_the_rosters_own_and_no_market_figure_moves_it(bind):
    w = bind(World())
    group(w, "alpha")
    for s, kw in (("ZZD", dict(rank=None, now=ADDED)), ("ZZC", dict(rank=None, now=ADDED)), ("ZZB", dict(rank=None, now=ADDED - timedelta(days=3))),
                  ("ZZA", dict(rank=2)), ("ZZE", dict(rank=1))):
        name(w, s, price=9.0 if s == "ZZE" else 4.0)
        pin(w, "alpha", s, **kw)
    archive_scan(w)
    assert syms(served()) == ["ZZE", "ZZA", "ZZB", "ZZC", "ZZD"]


def test_a_pin_whose_group_document_is_missing_is_still_listed(bind):
    w = bind(one())
    pin(w, "lost", "ZZOK")
    archive_scan(w)
    p = served(group="lost")
    assert [g["key"] for g in p["groups"]] == ["alpha", "lost"] and p["groups"][1]["label"] == "lost" and syms(p) == ["ZZOK"]


# ───────────────────────────────────────────── a ticker nobody knows
def test_an_unknown_ticker_is_listed_with_everything_unknown(bind):
    w = bind(World())
    group(w, "alpha")
    pin(w, "alpha", "ZZNO", listing_note="Asked as ZZNO; two classes exist.")
    p = served()
    r = only(p)
    assert r["listing"] == {"state": "not_on_file", "exchange": None,
                            "text": "ZZNO is not a ticker in our stores. Nothing is known about it here. Asked as ZZNO; two classes exist."}
    assert r["now"]["state"] == "unknown" and set(parts(r).values()) == {"unknown"} and r["now"]["weak_base"] is None
    assert r["name"] is None and r["facts"]["price"] is None and r["strict"]["group"] == "unknown"
    assert p["counts"]["not_on_file"] == 1 and p["counts"]["line"].endswith("1 without price bars in our stores")


def test_NEG_nothing_is_known_is_not_said_of_a_name_with_a_company_record(bind):
    w = bind(one(closes=[]))
    archive_scan(w)
    text = only(served())["listing"]["text"]
    assert text.startswith("No price bars of ZZOK") and "Nothing is known" not in text


# ───────────────────────────────────────────── stores down, and an empty roster
@pytest.mark.parametrize("coll", [store.PINS_COLL, store.GROUPS_COLL, READ.RUNS_COLL, READ.SNAPSHOTS_COLL, READ.ETF_COLL, READ.COMPANIES_COLL, R.PRICE_COLL, R.PULSE_COLL])
def test_a_store_that_is_down_is_an_error_and_never_an_empty_list(bind, coll):
    w = bind(one())
    archive_scan(w)
    w.db.down(coll)
    p = RT.served(now=NOW)
    assert p["status"] == "error" and "does not mean that the list is empty" in p["reason"]
    assert set(p["counts"].values()) == {None} and p["groups"] == [] and p["list"] is None and p["lookup"] is None
    assert set(p) == set(served_after(w, coll)), "the same keys as a ready answer"


def served_after(w, coll):
    w.db.down(coll, up=True)
    return served()


def test_an_empty_roster_has_its_own_words(bind):
    bind(World())
    p = served()
    assert p["counts"] == {"pins": 0, "names": 0, "groups": 0, "archived": 0, "not_on_file": 0, "line": "Nothing is pinned yet."}
    assert p["groups"] == [] and p["list"]["rows"] == [] and p["list"]["group"] is None


def test_any_other_fault_is_an_error_too(bind, monkeypatch, caplog):
    bind(one())

    def broken(db=None):
        raise RuntimeError("mongodb://secret-host")
    monkeypatch.setattr(store, "read", broken)
    p = RT.served(now=NOW)
    assert p["status"] == "error" and "secret-host" not in json.dumps(p) + caplog.text


def test_the_roster_is_read_through_the_module(bind, monkeypatch):
    bind(World())
    monkeypatch.setattr(store, "read", lambda db=None: {"groups": [store.new_group("beta", "Beta", kind="theme", order=1, now=ADDED, by="owner")], "pins": []})
    assert served()["counts"]["groups"] == 1


# ───────────────────────────────────────────── parameters, archived pins, lookup, reviews
def roster_world():
    w = World()
    group(w, "c_top", "Dec 26 cohort", kind="cohort", order=10)
    group(w, "beta", "Beta theme", order=20)
    group(w, "empty", "Nothing here", order=30)
    for s in ("ZZOK", "ZZWEA", "ZZETF", "ZZHI", "ZZOLD"):
        name(w, s, **{"ZZWEA": dict(rev=WEAK_REV), "ZZETF": dict(etf=True), "ZZHI": dict(price=20.0, mean=90.0)}.get(s, {}))
    origin = {"seed_id": "seed_x", "scan_run_id": "0" * 24, "scan_at": "2026-12-26T18:53:37Z"}
    pin(w, "c_top", "ZZOK", rank=1, origin=origin, flags=["discount_20"], review={"at": datetime(2026, 12, 24, 15), "note": "first look"})
    pin(w, "c_top", "ZZWEA", rank=2, origin=origin, flags=["discount_20", "weak_base"])
    pin(w, "c_top", "ZZETF", rank=3, origin=origin)
    pin(w, "beta", "ZZOK", rank=1, reason="Second home", review={"at": datetime(2026, 12, 26, 15), "note": "newer look"})
    pin(w, "beta", "ZZHI")
    pin(w, "beta", "ZZNO", asked="ZZ NO", listing_note="No listing found.")
    pin(w, "beta", "ZZOLD", status="archived", archived_at=datetime(2026, 12, 27, 2), archive_note="done with it")
    archive_scan(w)
    return w


JUNK = [None, "", "nope", " alpha", 5, ["beta"], {"$ne": 1}]


@pytest.mark.parametrize("junk", JUNK)
def test_junk_parameters_are_the_defaults(bind, junk):
    bind(roster_world())
    p = served(group=junk, status=junk, page=junk if junk != 5 else "0", symbol=junk if junk != "nope" else "a b")
    assert p["params"]["group"] == "c_top" and p["params"]["status"] == "active" and p["list"]["page"]["number"] == 1
    assert p["params"]["symbol"] in (None, "ALPHA") and syms(p) == ["ZZOK", "ZZWEA", "ZZETF"]


def test_the_archived_view_and_a_name_in_two_groups(bind):
    bind(roster_world())
    p = served(group="beta", status="archived")
    r = only(p)
    assert (r["symbol"], r["pin"]["status"], r["pin"]["archived_day"], r["pin"]["archive_note"], r["groups"]) == (
        "ZZOLD", "archived", "2026-12-26", "done with it", [])
    assert r["now"]["state"] == "met" and p["groups"][1]["archived"] == 1 and p["groups"][1]["active"] == 3 and p["counts"]["archived"] == 1
    a, b = served()["list"]["rows"][0], served(group="beta")["list"]["rows"][0]
    assert a["symbol"] == b["symbol"] == "ZZOK" and a["groups"] == b["groups"] == [{"key": "c_top", "label": "Dec 26 cohort"}, {"key": "beta", "label": "Beta theme"}]
    assert a["pin"]["reason"] != b["pin"]["reason"] and a["now"] == b["now"]
    assert a["pin"]["review"] == b["pin"]["review"] == {"day": "2026-12-26", "note": "newer look"} and a["pin"]["review_text"] == "reviewed 2026-12-26"


def test_the_words_of_that_day_stay_apart_from_now(bind):
    bind(roster_world())
    rows = served()["list"]["rows"]
    assert rows[1]["pin"]["origin_text"] == "From the scan of 2026-12-26 · " + " · ".join(seed.FLAGS[k] for k in ("discount_20", "weak_base"))
    assert rows[2]["pin"]["origin_text"] == "From the scan of 2026-12-26" and rows[2]["pin"]["review_text"] == "not reviewed yet"
    assert served(group="beta")["list"]["rows"][0]["pin"]["origin_text"] is None


@pytest.mark.parametrize("symbol, state, text", [
    ("zzok", "pinned", "ZZOK is pinned in: Dec 26 cohort, Beta theme."), ("ZZOLD", "archived", "ZZOLD is archived. It was pinned in: Beta theme."),
    ("ZZZZ", "not_pinned", "ZZZZ is not on this list.")])
def test_the_lookup(bind, symbol, state, text):
    bind(roster_world())
    p = served(symbol=symbol)
    look = p["lookup"]
    assert (look["state"], look["text"], look["symbol"]) == (state, text, symbol.upper()) and (look["row"] is None) == (state == "not_pinned")
    assert syms(p) == ["ZZOK", "ZZWEA", "ZZETF"], "the lookup moves no list"


def test_the_writes_words_follow_the_constant(bind, monkeypatch):
    bind(roster_world())
    assert served()["writes"] == {"on": False, "text": "Read only for now"}
    monkeypatch.setattr(store, "WRITES_ON", True)
    assert served()["writes"]["on"] is True
    monkeypatch.setattr(store, "WRITES_ON", 1)
    assert served()["writes"]["on"] is False, "only True opens it, as in the store"


# ───────────────────────────────────────────── the news claims
def test_the_claims_are_in_facts_and_for_their_readers_only(bind):
    w = bind(roster_world())
    w.db.add(news_fud.COLLECTION, _id="r1", run_id="r1", date="2026-12-21", written_at_epoch=5.0, claims=[
        {"id": "c1", "order": 1, "title": "Export ban", "label": "FUD", "md": "https://news.example/x", "exposed": [{"symbol": "ZZOK", "direction": "hit"}]}])
    plain = served(symbol="ZZOLD")
    assert w.db[news_fud.COLLECTION].read_calls == [] and "fud" not in keys_of(plain) and "Export ban" not in json.dumps(plain)
    p = served(symbol="ZZOLD", fud_reader=True)
    assert p["fud"]["state"] == "ok" and [r["facts"]["fud"]["state"] for r in p["list"]["rows"]] == ["named", "not_named", "not_named"]
    assert p["lookup"]["row"]["symbol"] == "ZZOLD" and p["lookup"]["row"]["facts"]["fud"]["state"] == "not_named" and len(p["list"]["rows"]) == 3
    assert "fud" not in keys_of(served(fud_reader="yes")), "only True opens it"


# ───────────────────────────────────────────── the cost
def crowd(n):
    w = World()
    group(w, "alpha")
    for i in range(n):
        name(w, f"ZZ{i:03d}")
        pin(w, "alpha", f"ZZ{i:03d}")
    archive_scan(w)
    return w


@pytest.mark.parametrize("n", [5, 200])
def test_thirteen_finds_and_one_count_whatever_the_size(bind, n):
    w = bind(crowd(n))
    served(symbol="ZZ001")
    calls = [op for c in w.db.colls.values() for op in c.read_calls]
    assert (calls.count("find"), calls.count("count_documents"), len(calls)) == (13, 1, 14)
    heavy_news(w)
    before = len(calls)
    served(symbol="ZZ001", fud_reader=True)
    calls = [op for c in w.db.colls.values() for op in c.read_calls]
    assert len(calls) - before == 17 and calls.count("count_documents") == 2 and w.db.write_calls() == []
    assert R.handle().current_log().refused == []


def test_a_half_written_scan_costs_one_more_count(bind):
    w = bind(crowd(3))
    archive_scan(w, run="newer", at=SCAN_AT + 60, analyzed=9)
    served()
    calls = [op for c in w.db.colls.values() for op in c.read_calls]
    assert (calls.count("find"), calls.count("count_documents")) == (13, 2)


# ───────────────────────────────────────────── paging and the budget
WIDE = "株"


def worst_world():
    """200 names with every fact a row can hold, and every text of a pin at its limit, in three-byte letters."""
    w = World()
    group(w, "alpha", WIDE * store.LABEL_MAX)
    for i in range(store.GROUPS_MAX - 1):
        group(w, f"g{i:02d}", WIDE * store.LABEL_MAX, order=20 + i)
    for i in range(store.SYMBOLS_MAX):
        s = f"ZZ{i:03d}"
        heavy(w, s, "at_60_80", "split_unverified")
        w.db.add(READ.ETF_COLL, _id=s, payload={"is_etf": False}, cached_at=NOW.timestamp())
        w.db.add(READ.COMPANIES_COLL, _id=s, symbol=s, name=WIDE * 60, sector="Technology", exchange="NMS")
        full = dict(reason=WIDE * store.REASON_MAX, asked=WIDE * store.LABEL_MAX, listing_note=WIDE * store.NOTE_MAX, flags=list(seed.FLAGS),
                    origin={"scan_at": "2026-12-26T18:53:37Z"}, review={"at": ADDED, "note": WIDE * store.NOTE_MAX})
        pin(w, "alpha", s, **full)
        for g in range(4):
            pin(w, f"g{g:02d}", s, **dict(full, status="active" if g else "archived", archived_at=ADDED, archive_note=WIDE * store.NOTE_MAX))
    heavy_news(w)
    archive_scan(w)
    return w


def test_every_page_of_the_worst_roster_is_under_the_budget_and_the_pages_join(bind):
    w = bind(worst_world())
    want, sizes = [f"ZZ{i:03d}" for i in range(store.SYMBOLS_MAX)], []
    for reader, key, status in ((True, "alpha", "active"), (True, "g00", "archived"), (False, "alpha", "active"), (False, "g01", "active"),
                                (True, "g38", "active")):
        got, n, pages = [], 1, 1
        while n <= pages:
            p = served(group=key, status=status, page=str(n), symbol="ZZ007", fud_reader=reader)
            body = json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            assert len(body) < AT.MAX_BYTES, (key, n, len(body))
            sizes.append(len(body))
            assert 0 < len(p["list"]["rows"]) <= AT.PAGE_ROWS or p["list"]["page"]["total"] == 0
            got += syms(p)
            pages, n = p["list"]["page"]["pages"], n + 1
        assert got == (want if key in ("alpha", "g00", "g01") else [])
        assert p["groups"][0]["active"] == 200 and sum(p["groups"][0]["now"][s] for s in Q.STATES) == 200
    assert max(sizes) > 300_000, "not vacuous"
    assert w.db.write_calls() == []


def test_a_plain_list_pages_at_25(bind):
    bind(crowd(60))
    p, rows = whole()
    assert p["list"]["page"]["pages"] == 3 and [r["symbol"] for r in rows] == [f"ZZ{i:03d}" for i in range(60)]
    assert served(page="99")["list"]["page"]["number"] == 3


@pytest.mark.parametrize("reader", [False, True])
def test_a_page_whose_rows_would_not_fit_holds_fewer_of_them(bind, monkeypatch, reader):
    bind(crowd(60))
    monkeypatch.setattr(AT, "MAX_BYTES", 120_000)
    p, rows = whole(symbol="ZZ007", fud_reader=reader)
    assert [r["symbol"] for r in rows] == [f"ZZ{i:03d}" for i in range(60)] and p["list"]["page"]["pages"] > 3
    for n in range(1, p["list"]["page"]["pages"] + 1):
        one_page = served(page=str(n), symbol="ZZ007", fud_reader=reader)
        assert AT._size(one_page) < 120_000


# ───────────────────────────────────────────── the words, and what is never there
def answers(bind):
    w = bind(roster_world())
    for reader in (False, True):
        for kw in ({}, {"group": "beta"}, {"group": "beta", "status": "archived"}, {"group": "empty"}, {"symbol": "ZZNO"}, {"symbol": "ZZZZ"}):
            yield served(fud_reader=reader, **kw)
    w.db.down(store.PINS_COLL)
    yield RT.served(now=NOW)
    bind(World())
    yield served()


def test_NEG_no_banned_word_and_no_trading_key_in_any_answer(bind):
    for p in answers(bind):
        for s in strings(p):
            assert not BANNED.search(s) and not CHECKED.search(s) and not _attribution_violations(s), s
        bad = {k for k in keys_of(p) if any(x in k.lower() for x in ("pivot", "stop", "entry", "position", "trigger", "email", "shares_held"))}
        assert bad == set() and OWNER not in json.dumps(p) and "added_by" not in keys_of(p) and "history" not in keys_of(p)


def test_the_fold_holds_the_numbers_of_the_constants_and_every_shared_line():
    ls = RT.lines()
    text = " ".join(ls["rules"])
    assert "under $15, ADR of 6% or more" in text and "under $2B" in text and set(ls) == {"honesty", "rules", "data", "sources", "gaps"}
    assert not any(s.startswith("The sales filter only") for s in ls["rules"]) and sum(s.startswith("Prices:") for s in ls["sources"]) == 1
    assert sum(s.startswith(RT.SHARED_GAPS) for s in ls["gaps"]) == len(RT.SHARED_GAPS)
    assert not any("live quote" in s for part in ls.values() for s in ([part] if isinstance(part, str) else part))


NO_LIVE = re.compile(r"no live (price|bar|quote)|no (data )?provider is called|never calls? (a|the) provider", re.I)


def test_NEG_the_words_never_claim_that_the_card_has_no_live_price():
    """The list reads stored data only; a card's chart is the shared one, which can call the provider and end with today's bar."""
    fold = " ".join(s for part in RT.lines().values() for s in ([part] if isinstance(part, str) else part))
    doc = (HERE.parents[1] / "docs" / "chart_maps" / "research_watch_list_2026_12_28.md").read_text(encoding="utf-8")
    for text in (fold, doc):                                       # the fixture's fold is this one, byte for byte
        assert not NO_LIVE.search(text), NO_LIVE.search(text)
    assert NO_LIVE.search("There is no live price on this tab.") and NO_LIVE.search("No provider is called"), "the old words are caught"
    assert "calls no data provider" in fold and "last stored close" in fold
    assert "can call the price provider once" in fold and "can end with today's live bar" in fold
    assert "Should the chart stop at the last stored close?" in doc and "today's live bar" in doc


def test_the_shape_of_the_answer_is_the_frozen_one(bind):
    bind(roster_world())
    p = served(symbol="ZZOK")
    assert set(p) == {"status", "reason", "tab", "label", "display_only", "headline", "generated_at", "session_close", "scan_at", "writes",
                      "limits", "counts", "groups", "params", "list", "lookup", "risk_legend", "lines"}
    assert set(p["list"]) == {"group", "status", "page", "rows"} and set(p["list"]["page"]) == {"number", "size", "total", "pages", "from", "to"}
    assert all(set(g) == {"key", "label", "kind", "note", "active", "archived", "now", "line"} for g in p["groups"])
    for r in p["list"]["rows"] + [p["lookup"]["row"]]:
        assert set(r) == {"symbol", "name", "group", "groups", "pin", "listing", "now", "strict", "chart", "facts"}
        assert set(r["pin"]) == {"status", "reason", "asked", "listing_note", "flags", "origin_text", "added_day", "archived_day", "archive_note",
                                 "review", "review_text"}
        assert set(r["now"]) == {"state", "text", "weak_base", "days_text", "parts"}
        assert all(set(x) == {"key", "label", "state", "text", "as_of", "why"} for x in r["now"]["parts"])
        assert set(r["facts"]) - {"overlap"} == set(AT.ROW_KEYS) | {"chip"}
    assert (RT.TAB_KEY, RT.TAB_LABEL, RT.API_PATH, RT.EDIT_PATH) == (
        "research_watch", "🔬 Research Watch List", "/chart-maps/research-watch", "/chart-maps/research-watch/edit")


def test_the_served_fixture_is_this_answer_byte_for_byte(bind):
    w = bind(roster_world())
    w.db.add(news_fud.COLLECTION, _id="r1", run_id="r1", date="2026-12-21", written_at_epoch=5.0, claims=[
        {"id": "c1", "order": 1, "title": "Export ban", "label": "FUD", "md": "https://news.example/x", "exposed": [{"symbol": "ZZOK", "direction": "hit"}]}])
    got = {"default": served(fud_reader=True), "other_group": served(group="beta", symbol="ZZOK", fud_reader=True),
           "archived": served(group="beta", status="archived", fud_reader=True), "empty_group": served(group="empty", fud_reader=True),
           "not_pinned": served(symbol="ZZZZ", fud_reader=True)}
    w.db.down(store.PINS_COLL)
    got["error"] = RT.served(now=NOW, fud_reader=True)
    bind(World())
    got["empty"] = served(fud_reader=True)
    pin_file(FIX, got)
    rows = [r for p in got.values() if p["list"] for r in p["list"]["rows"]]
    assert {r["now"]["state"] for r in rows} == {"met", "unknown", "fail"} and all(r["symbol"].startswith("ZZ") for r in rows)
