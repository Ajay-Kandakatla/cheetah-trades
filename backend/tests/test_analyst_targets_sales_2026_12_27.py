"""🔭 Analyst targets — the Bonde sales check and Sales Confidence (spec analyst-targets rev 4 §3.10, Appendix D WP-2b).

Ajay 2026-12-27: "MAKE SURE they have bonde sales check mark" / "Add a bonde score as a column".
Mongo is faked, and every write, provider or self-opened-handle path raises.
"""
from __future__ import annotations

import ast
import copy
import inspect
import itertools
import json
import socket
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from analyst_targets import sales as S
from mcp_rs.db import ReadDb
from sepa import bonde, bonde_picks, prices, qoq, research, sales
from sepa import buyable_verdict as BV
from tests._mcp_rs_fakes import FakeDb, RecColl
from tests.test_sepa_contracts import _attribution_violations

ET = ZoneInfo("America/New_York")
TODAY = date(2026, 12, 27)
NOW = datetime(2026, 12, 27, 12, 0, tzinfo=ET).timestamp()
DAY = 86400
SCAN_AT = NOW - DAY                      # 12-26
M = 1_000_000.0
PERIODS = [8106, 8105, 8104, 8103, 8102, 8101, 8100, 8099]     # FY2026 Q3 and back
ENDS = ["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30", "2025-06-30", "2025-03-31", "2024-12-31"]
PASS_REV = [130 * M, 125 * M, 120 * M, 110 * M, 100 * M, 100 * M, 98 * M, 97 * M]
FAIL_REV = [102 * M, 101 * M, 100 * M, 100 * M, 100 * M, 100 * M, 98 * M, 97 * M]
ZERO_REV = [50 * M, 60 * M, 70 * M, 80 * M, 100 * M, 100 * M, 98 * M, 97 * M]
SRC = Path(S.__file__).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _nothing_leaves_the_process(monkeypatch):
    def refuse(name):
        def _r(*a, **k):
            raise AssertionError(f"forbidden call: {name}")
        return _r
    import requests
    import yfinance
    monkeypatch.setattr(socket.socket, "connect", refuse("socket.connect"))
    monkeypatch.setattr(requests.sessions.Session, "request", refuse("requests"))
    monkeypatch.setattr(yfinance, "Ticker", refuse("yfinance.Ticker"))
    monkeypatch.setattr(yfinance, "download", refuse("yfinance.download"))
    for name in ("_get_cache", "decision_snapshot", "sales_snapshot", "get_research", "get_all_research"):
        monkeypatch.setattr(research, name, refuse(f"research.{name}"))
    monkeypatch.setattr(prices, "_get_mongo", refuse("prices._get_mongo"))


def fund(rev=PASS_REV, periods=PERIODS, ends=ENDS, source="massive"):
    return {"sales": sales.compute(rev), "rev_q_series": rev, "q_period_series": periods, "q_end_series": ends,
            "_source": source}


def scan(f=None, **kw):
    f = fund(**kw) if f is None else f
    return {"symbol": "AAA", "fundamentals": f, "buy_verdict": {"status": "pass", "bonde": BV._bonde_pillar({"fundamentals": f})}}


def cache(f=None, at=NOW - 3 * DAY, **kw):
    return {"symbol": "AAA", "cached_at": at, "fundamentals": fund(**kw) if f is None else f}


def block(scan_row=None, doc=None, scan_at=SCAN_AT, now=NOW, today=TODAY):
    return S.sales_block(scan_row=scan_row, scan_at=scan_at, doc=doc, now=now, today=today)


def strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from strings(v)


PENDING = dict(rev=[130 * M, 125 * M, 120 * M])


# ── the pillar's own answer ──────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("rev, state, passed, mark", [
    (PASS_REV, "pass", True, "✓ pass"), (FAIL_REV, "fail", False, "✗ fail"), (PENDING["rev"], "pending", None, "pending")])
@pytest.mark.parametrize("src", ["scan", "research_cache"])
def test_state_and_reason_are_the_functions_own(rev, state, passed, mark, src):
    f = fund(rev=rev)
    want = BV._bonde_pillar({"fundamentals": f})
    b = block(scan(f)) if src == "scan" else block(None, cache(f))
    assert (b["state"], b["passed"], b["mark"], b["source"]) == (state, passed, mark, src)
    assert b["pending"] is (state == "pending")
    assert b["pillar_passed"] is want["passed"]
    assert b["reason"] == want["reason"] and b["cite"] == want["cite"]
    assert b["score"] == want["score"] and b["tier"] == want["tier"]
    assert b["accelerating"] == want.get("accelerating")
    assert b["consecutive_growth_q"] == want.get("consecutive_growth_q")
    assert b["why"] == ("pending" if state == "pending" else "ok")


def test_NEG_a_steady_tier_alone_is_a_fail():
    rev = [110 * M, 101 * M, 100 * M, 100 * M, 100 * M, None, 98 * M, 97 * M]
    f = fund(rev=rev, periods=[8106, 8105, 8104, 8103, 8102, None, 8100, 8099])
    assert (f["sales"]["tier"], f["sales"]["accelerating"], f["sales"]["consecutive_growth_q"]) == ("steady", False, 1)
    for b in (block(scan(f)), block(None, cache(f))):
        assert (b["state"], b["passed"], b["tier"]) == ("fail", False, "steady")


def test_score_zero_is_a_score_and_none_is_not():
    b = block(scan(rev=ZERO_REV))
    assert b["score"] == 0 and b["score"] is not None and b["state"] == "fail"
    assert "Sales Confidence 0/100" in b["text"]
    p = block(scan(**PENDING))
    assert p["score"] is None and p["state"] == "pending"
    assert "Sales Confidence unknown" in p["text"] and "0/100" not in p["text"]


# ── stale ────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("src", ["scan", "research_cache"])
def test_source_old_at_the_limit_exactly(src):
    def at(age):
        return block(scan(), scan_at=NOW - age) if src == "scan" else block(None, cache(at=NOW - age))
    old, young = at(S.SALES_STALE_SEC), at(S.SALES_STALE_SEC - 1)
    assert (old["state"], old["why"], old["passed"], old["pillar_passed"]) == ("stale", "source_old", None, True)
    assert old["mark"] == "stale, was ✓ pass" and old["note"]
    assert old["score"] is not None and old["yoy"]["pct"] == 30.0          # values kept, marked stale
    assert (young["state"], young["passed"]) == ("pass", True)


def test_stale_marks_for_an_old_fail_and_an_old_pending():
    assert block(scan(rev=FAIL_REV), scan_at=NOW - 20 * DAY)["mark"] == "stale, was ✗ fail"
    p = block(scan(**PENDING), scan_at=NOW - 20 * DAY)
    assert (p["mark"], p["passed"], p["pending"]) == ("stale", None, False)


@pytest.mark.parametrize("rev", [PASS_REV, FAIL_REV])
@pytest.mark.parametrize("periods", [None, [8106, 8105, 8104, 8102, 8101, 8100, 8099, 8098]])
def test_NEG_a_stale_read_never_shows_figures_of_unconfirmed_quarters(rev, periods):
    f = fund(rev=rev, periods=periods, ends=None)
    young = block(None, cache(f))
    assert (young["state"], young["score"]) == ("unknown", None)
    other = fund(rev=FAIL_REV if rev is PASS_REV else PASS_REV)
    for why, b in (("source_old", block(None, cache(f, at=NOW - 20 * DAY))), ("source_old", block(scan(f), scan_at=NOW - 20 * DAY)),
                   ("superseded", block(scan(f), cache(other, at=SCAN_AT + 3600)))):
        assert (b["state"], b["why"], b["mark"], b["passed"]) == ("stale", why, "stale", None)
        assert [b[k] for k in ("score", "tier", "accelerating", "consecutive_growth_q")] == [None] * 4
        assert b["yoy"]["pct"] is None and b["yoy"]["comparable"] is False and b["note"]
        assert b["reason"] == young["reason"] and "%" not in b["reason"] + b["yoy"]["text"]
        assert "Sales Confidence unknown" in b["text"] and "was" not in b["mark"]


@pytest.mark.parametrize("age, state", [(158, "stale"), (157, "pass")])
def test_quarter_old_edge(age, state):
    end = TODAY - timedelta(days=age)
    ends = [end.isoformat(), None, None, None, (end - timedelta(days=365)).isoformat(), None, None, None]
    for b in (block(scan(ends=ends)), block(None, cache(ends=ends))):
        assert b["state"] == state and b["quarter"]["age_days"] == age
        assert b["quarter"]["end_day"] == end.isoformat()
        assert b["passed"] is (True if state == "pass" else None)
    if state == "stale":
        assert b["why"] == "quarter_old" and b["mark"] == "stale, was ✓ pass"


# ── period ───────────────────────────────────────────────────────────────────────────────────────────────────────
BAD_PERIODS = [8106, 8105, 8104, 8102, 8101, 8100, 8099, 8098]


@pytest.mark.parametrize("rev", [PASS_REV, FAIL_REV])
@pytest.mark.parametrize("periods, ok", [(BAD_PERIODS, False), (None, None)])
def test_unconfirmed_quarters_are_unknown(rev, periods, ok):
    f = fund(rev=rev, periods=periods, ends=None)
    assert qoq.period_ok(periods) is ok
    for b in (block(scan(f)), block(None, cache(f))):
        assert (b["state"], b["why"], b["mark"]) == ("unknown", "period", "unknown")
        assert b["passed"] is None and b["score"] is None and b["tier"] is None
        assert b["accelerating"] is None and b["consecutive_growth_q"] is None
        assert b["yoy"]["pct"] is None and b["yoy"]["comparable"] is False
        assert b["reason"] != BV._bonde_pillar({"fundamentals": f})["reason"]


def test_quarter_ends_not_a_year_apart_are_unknown():
    ends = list(ENDS)
    ends[4] = "2025-07-02"
    assert block(scan(ends=ends))["why"] == "period"


def test_headline_hole_is_pending():
    rev = [130 * M, 125 * M, 120 * M, 110 * M, None, 100 * M, 98 * M, 97 * M]
    b = block(scan(rev=rev, periods=[8106, 8105, 8104, 8103, None, 8101, 8100, 8099]))
    assert (b["state"], b["passed"]) == ("pending", None)


# ── source order ─────────────────────────────────────────────────────────────────────────────────────────────────
OLDER, NEWER = SCAN_AT - DAY, SCAN_AT + 3600


def test_scan_pass_older_cache_fail():
    b = block(scan(), cache(rev=FAIL_REV, at=OLDER))
    assert (b["state"], b["passed"], b["source"]) == ("pass", True, "scan")
    assert b["other"] == {"source": "research_cache", "day": "2026-12-25", "passed": False}


def test_scan_pass_newer_cache_fail_is_superseded():
    b = block(scan(), cache(rev=FAIL_REV, at=NEWER))
    assert (b["state"], b["why"], b["passed"], b["source"]) == ("stale", "superseded", None, "scan")
    assert b["mark"] == "stale, was ✓ pass" and b["other"]["passed"] is False


def test_NEG_scan_fail_newer_cache_pass_is_never_a_pass():
    b = block(scan(rev=FAIL_REV), cache(at=NEWER))
    assert (b["state"], b["why"], b["passed"], b["pillar_passed"]) == ("stale", "superseded", None, False)
    assert b["mark"] == "stale, was ✗ fail"


def test_scan_pending_older_cache_pass_stays_pending_with_a_note():
    b = block(scan(**PENDING), cache(at=OLDER))
    assert (b["state"], b["passed"], b["other"]["passed"]) == ("pending", None, True)
    assert "12-25" in b["note"] and "pass" in b["note"]


def test_same_second_is_not_newer_and_agreement_has_no_other():
    assert block(scan(), cache(rev=FAIL_REV, at=SCAN_AT))["state"] == "pass"
    b = block(scan(), cache(at=NEWER))
    assert b["state"] == "pass" and b["other"] is None and b["note"] is None


def test_scan_row_without_a_verdict_uses_the_cache():
    for row in ({"symbol": "AAA", "fundamentals": fund(rev=FAIL_REV)}, {"symbol": "AAA", "buy_verdict": None}):
        b = block(row, cache())
        assert (b["source"], b["state"], b["source_day"]) == ("research_cache", "pass", "2026-12-24")
        assert "not in the latest scan" not in b["source_text"]            # it IS in the scan, without a mark
    assert block(None, cache())["source_text"] == "cached fundamentals read 12-24; not in the latest scan"


def test_NEG_an_unread_scan_is_not_said_to_lack_the_name():
    b = block(None, cache(), scan_at=None)
    assert (b["state"], b["source"]) == ("pass", "research_cache")
    assert b["source_text"] == "cached fundamentals read 12-24; the latest scan could not be read"
    none = block(scan_at=None)
    assert none["why"] == "no_data" and none["reason"] == "the latest scan could not be read, and no cached fundamentals read"
    assert block()["reason"].startswith("no sales mark in the latest scan")


def test_no_source_and_no_date():
    b = block()
    assert (b["state"], b["why"], b["source"], b["source_day"]) == ("unknown", "no_data", "none", None)
    assert b["passed"] is None and b["pillar_passed"] is None and b["score"] is None and b["mark"] == "unknown"
    for bad in (None, 0, -1, float("nan"), float("inf"), True, "2026-12-26", NOW * 1000):
        for b in (block(scan(), scan_at=bad), block(None, cache(at=bad))):
            assert (b["state"], b["why"], b["passed"], b["score"]) == ("unknown", "no_stamp", None, None)


def test_a_scan_mark_never_falls_back_to_the_cache_date():
    assert block(scan(), cache(), scan_at=None)["why"] == "no_stamp"


def test_scan_source_words_and_read_day():
    b = block(scan(), cache(at=OLDER))
    assert b["source_text"] == "SEPA scan of 12-26, same mark as its SEPA Analysis page"
    assert b["source_day"] == "2026-12-26" and b["fundamentals_read_day"] == "2026-12-25"
    for doc in (None, cache(at=NEWER), cache(at=SCAN_AT - S.SALES_STALE_SEC - 1)):
        n = block(scan(), doc)
        assert n["fundamentals_read_day"] is None and "read day not on file" in n["text"]
    assert block(scan(), cache(at=SCAN_AT - S.SALES_STALE_SEC))["fundamentals_read_day"] is not None


def test_persisted_pillar_is_copied_not_recomputed(monkeypatch):
    row = scan()
    row["buy_verdict"]["bonde"]["reason"] = "stored that day"
    def boom(_row):
        raise RuntimeError("recomputed")
    monkeypatch.setattr(BV, "_bonde_pillar", boom)
    b = block(row)
    assert (b["state"], b["reason"]) == ("pass", "stored that day")


def test_cache_mark_is_the_canonical_function(monkeypatch):
    seen = []
    def fake(row):
        seen.append(row)
        return {"passed": False, "score": 7, "tier": "x", "reason": "from the function", "cite": "c"}
    monkeypatch.setattr(BV, "_bonde_pillar", fake)
    doc = cache()
    b = block(None, doc)
    assert (b["state"], b["score"], b["reason"]) == ("fail", 7, "from the function")
    assert seen == [{"fundamentals": doc["fundamentals"]}]


# ── weak base, dates ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("base", [61_000.0, -3_207_000.0])
def test_weak_base_stays_a_pass_with_words(base):
    rev = [5.6 * M, 5.5 * M, 5 * M, 4 * M, base, 5 * M, 5 * M, 5 * M]
    b = block(scan(rev=rev))
    assert (b["state"], b["passed"], b["weak_base"]) == ("pass", True, True)
    assert b["yoy"]["pct"] is None and b["yoy"]["comparable"] is False and b["yoy"]["why"]
    assert b["note"] == "This pass rests on a year-ago quarter with very little or negative revenue."
    if base > 0:
        assert f"${bonde.MIN_MATERIAL_BASE_REV:,.0f}" in b["yoy"]["why"]
    assert block(scan(rev=rev), scan_at=NOW - 20 * DAY)["weak_base"] is False
    assert block(scan())["weak_base"] is False


ROWS = [None, {}, "x", {"buy_verdict": {}}, {"buy_verdict": {"bonde": {}}}, {"buy_verdict": {"bonde": {"passed": True}}},
        {"buy_verdict": {"bonde": {"passed": "yes", "score": float("nan")}}, "fundamentals": "x"},
        scan(), scan(rev=FAIL_REV), scan(rev=ZERO_REV), scan(**PENDING), scan(periods=None), scan(periods=BAD_PERIODS)]
DOCS = [None, {}, "x", {"cached_at": NOW}, {"fundamentals": None, "cached_at": NOW}, {"fundamentals": {}, "cached_at": NOW},
        {"fundamentals": {"sales": "x"}, "cached_at": NOW}, {"fundamentals": {"sales": {"score": 5, "growth_yoy_pct": "x"}}, "cached_at": NOW},
        {"fundamentals": dict(fund(), q_period_series=["a", {}], q_end_series=5, rev_q_series="abc"), "cached_at": NOW},
        cache(at=OLDER), cache(at=NEWER), cache(rev=FAIL_REV, at=OLDER), cache(rev=FAIL_REV, at=NEWER), cache(**PENDING),
        cache(at=NOW - 30 * DAY), cache(at=float("nan"))]


def test_NEG_sweep_never_raises_never_passes_unless_state_is_pass():
    keys = {"state", "why", "passed", "pending", "pillar_passed", "mark", "score", "tier", "accelerating",
            "consecutive_growth_q", "reason", "yoy", "weak_base", "quarter", "source", "source_day", "source_text",
            "fundamentals_read_day", "other", "note", "text", "cite"}
    n_pass = 0
    for row, doc, at, now in itertools.product(ROWS, DOCS, (SCAN_AT, NOW - 20 * DAY, None), (NOW, None)):
        r0, d0 = copy.deepcopy(row), copy.deepcopy(doc)
        b = block(row, doc, scan_at=at, now=now)
        assert repr(row) == repr(r0) and repr(doc) == repr(d0)
        assert set(b) == keys and b["state"] in dict(S.STATES)
        assert (b["passed"] is True) == (b["state"] == "pass")
        assert (b["passed"] is False) == (b["state"] == "fail")
        assert ("✓ pass" == b["mark"]) == (b["state"] == "pass")
        if b["state"] == "unknown":
            assert b["score"] is None and b["tier"] is None and b["yoy"]["pct"] is None
        assert b["quarter"]["filed_day"] is None and b["quarter"]["filed_text"] == "filing date unknown"
        assert "filing date unknown" in b["text"]
        json.dumps(b, allow_nan=False)
        for s in strings(b):
            assert not _attribution_violations(s) and "bonde score" not in s.lower()
        n_pass += b["passed"] is True
    assert n_pass > 0


def test_NEG_junk_never_passes():
    for junk in ({}, None, "x", float("nan"), {"score": float("nan"), "growth_yoy_pct": 30.0, "accelerating": True}):
        f = dict(fund(), sales=junk)
        assert block(None, cache(f))["passed"] is None
    row = scan()
    row["buy_verdict"]["bonde"].update(passed="yes")
    assert block(row)["passed"] is None
    assert block(scan(), now="x", today="x")["passed"] is None


# ── the filter ───────────────────────────────────────────────────────────────────────────────────────────────────
B = {s: {"state": s} for s, _ in S.STATES}


def test_view_of_and_keep():
    assert [S.view_of(k) for k, _ in S.VIEWS] == ["pass", "fail", "pending", "stale", "unknown", "all"]
    for junk in (None, "", "PASS", "x", 3, object(), ["fail"]):
        assert S.view_of(junk) == "pass" == S.DEFAULT_VIEW
    for state, view in itertools.product(B, dict(S.VIEWS)):
        assert S.keep(B[state], view) is (view == "all" or view == state)
    for missing in (None, {}, {"state": "junk"}, "x"):
        assert not S.keep(missing, "pass") and S.keep(missing, "unknown") and S.keep(missing, "all")


def test_counts_line_and_empty_text():
    checked = [B["pass"]] * 2 + [B["fail"], B["stale"], None]
    views = S.view_counts(checked, [B["pass"], B["pending"]])
    assert [(v["key"], v["count"], v["split_unverified"]) for v in views] == [
        ("pass", 2, 1), ("fail", 1, 0), ("pending", 0, 1), ("stale", 1, 0), ("unknown", 1, 0), ("all", 5, 2)]
    assert S.line(views, "pass") == ("Bonde sales check in this band: 2 pass · 1 fail · 0 pending · 1 stale · 1 unknown. "
                                     "Shown: pass only.")
    assert S.line(views, "all").endswith("Shown: all.")
    assert S.line(views, "pass", "high rating").startswith("Bonde sales check in this band, high rating only: 2 pass · 1 fail")
    assert S.hidden_counts(checked, "pass") == [{"key": "fail", "label": "Fail", "count": 1},
                                                {"key": "stale", "label": "Stale", "count": 1},
                                                {"key": "unknown", "label": "Unknown", "count": 1}]
    assert S.hidden_counts(checked, "all") == []
    three = [B["stale"], B["fail"], B["pending"]]
    text = S.empty_text(3, S.hidden_counts(three, "pass"), "pass")
    assert text == "3 names here, none shown by the sales filter (Pass). Hidden: 1 fail · 1 pending · 1 stale."
    assert S.empty_text(1, S.hidden_counts([B["fail"]], "pass"), "pass").startswith("1 name here")
    assert S.empty_text(0, [], "pass") is None
    assert S.empty_text(5, S.hidden_counts(checked, "pass"), "pass") is None      # two passes are shown


# ── the read ─────────────────────────────────────────────────────────────────────────────────────────────────────
class OnlyFind:
    def __init__(self, docs=(), exc=None):
        self.docs, self.exc, self.calls = list(docs), exc, []

    def find(self, q, projection):
        self.calls.append((q, projection))
        if self.exc:
            raise self.exc
        return iter(copy.deepcopy(self.docs))

    def __getattr__(self, name):
        raise AssertionError(f"forbidden collection call: {name}")


def test_read_docs_is_one_projected_find_with_no_age_filter():
    coll = OnlyFind([cache(at=1.0), dict(cache(), symbol="BBB"), {"no": "symbol"}])
    got = S.read_docs({S.RESEARCH_COLL: coll}, ["aaa", "BBB", "BBB", None, ""])
    assert set(got) == {"AAA", "BBB"} and got["AAA"]["cached_at"] == 1.0
    assert coll.calls == [({"symbol": {"$in": ["AAA", "BBB"]}}, {"symbol": 1, "cached_at": 1, **{f: 1 for f in S.FIELDS}})]
    more = OnlyFind([cache()])                                    # follow-up spec §4: the tab's reader asks for one more field
    S.read_docs({S.RESEARCH_COLL: more}, ["AAA"], extra=("adr_baseline",))
    assert more.calls == [({"symbol": {"$in": ["AAA"]}}, dict(coll.calls[0][1], adr_baseline=1))]
    empty = OnlyFind()
    assert S.read_docs({S.RESEARCH_COLL: empty}, []) == {} and empty.calls == []


def test_read_docs_fault_propagates():
    with pytest.raises(RuntimeError):
        S.read_docs({S.RESEARCH_COLL: OnlyFind(exc=RuntimeError("down"))}, ["AAA"])


def test_read_docs_through_the_read_only_handle_writes_nothing():
    fake = FakeDb({S.RESEARCH_COLL: RecColl([dict(cache(), _id="AAA"), dict(cache(), _id="ZZZ", symbol="ZZZ")])})
    rdb = ReadDb(fake)
    assert set(S.read_docs(rdb, ["AAA"])) == {"AAA"}
    assert fake.write_calls() == [] and fake[S.RESEARCH_COLL].read_calls == ["find"]
    assert not rdb.current_log().refused


# ── pins ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_pins():
    source = Path(research.__file__).read_text(encoding="utf-8")
    body = next(ast.get_source_segment(source, n) for n in ast.parse(source).body
                if isinstance(n, ast.FunctionDef) and n.name == "_get_cache")
    assert S.RESEARCH_COLL in body
    assert set(S.FIELDS) <= set(research.DECISION_FIELDS)
    assert S.SALES_STALE_SEC is research.CACHE_TTL_SEC
    assert S.QUARTER_OLD_DAYS == bonde_picks.SURPRISE_STALE_DAYS
    assert S.STATES == (("pass", "Pass"), ("fail", "Fail"), ("pending", "Pending"), ("stale", "Stale"), ("unknown", "Unknown"))
    assert S.VIEWS == S.STATES + (("all", "All"),)
    assert list(inspect.signature(S.sales_block).parameters) == ["scan_row", "scan_at", "doc", "now", "today"]


def test_source_has_no_second_rule_and_no_forbidden_name():
    tree = ast.parse(SRC)
    typed = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) in (int, float)}
    assert not typed & {5, 25, 100, 16, 157}
    assert "load_latest_shared" not in SRC and "BONDE_PASS_TIERS" not in SRC
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert "_bonde_pillar" in used
    assert not used & {"_get_cache", "decision_snapshot", "sales_snapshot", "get_research", "_get_mongo", "create_index",
                       "update_one", "replace_one", "insert_one", "bulk_write", "MongoClient"}
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {
        n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert mods == {"__future__", "math", "datetime", "typing", "zoneinfo", "sepa"}


def test_words():
    lines = S.rule_lines()
    assert set(lines) == {"rules", "data", "gaps"} and all(lines.values())
    served = " ".join(strings(lines))
    assert f"{BV.SALES_FLOOR_PCT:.0f}%" in served and f"{S.QUARTER_OLD_DAYS} days" in served
    assert f"{S.SALES_STALE_SEC // DAY} days" in served
    assert "FUD" not in served                                   # these lines reach every user
    assert BV._bonde_pillar({})["cite"] in served                # said once here, not on every row
    assert not _attribution_violations(SRC) and not _attribution_violations(served)
    for word in ("bonde score", "intrinsic", "fair value", "undervalued", "cheap", "bargain", "a+", "bounce", "will reach", "likely"):
        assert word not in served.lower()


def test_rule_lines_follow_the_constants(monkeypatch):
    monkeypatch.setattr(BV, "BONDE_MIN_CONSEC_Q", 9)
    monkeypatch.setattr(S, "QUARTER_OLD_DAYS", 321)
    served = " ".join(strings(S.rule_lines()))
    assert "at least 9 quarters" in served and "321 days" in served
