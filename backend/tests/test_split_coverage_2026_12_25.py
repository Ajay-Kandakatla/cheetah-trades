"""Dot R2 blockers, package B (2026-12-25): the calendar and the split coverage, each reproduced first.

  1 calendar  `last_session` None or raising with STALE frames read risk-on (session None, picks blocked): now
              `unknown`, no pick, the reason in plain words, on the page, Chart Maps and MCP; also when SPY has no
              closed bar.
  2 coverage  a stored splits read counted for any day because its status was "ok". Dot's record (since 12-20, read
              12-21, no rows, a later Timeout on 12-24) now blocks; `sepa.split_coverage` proves days, not names.
NEGATIVE cases are mandatory (Rule #6). Tickers ZZ* and every split row are INVENTED.
"""
from __future__ import annotations

import copy
import types
from datetime import date, datetime, timedelta, timezone

import pytest

from chart_maps import drop10_tab as D10
from chart_maps import dual_momentum_tab as DMT
from mcp_rs import lists as L
from sepa import dual_momentum as DM
from sepa import eligibility as E
from sepa import prices as P
from sepa import scanner
from sepa import split_coverage as SC
from sepa.antonacci import momentum as M
from sepa.short_term import build as SB
from short_interest import ssr_corp as CORP
from short_interest import ssr_lists
from tests import test_dm_refix_2026_12_25 as R
from tests import test_dm_surfaces_v2_2026_12_24 as S
from tests import test_dual_momentum_v2_2026_12_24 as T
from tests import test_eligibility_2026_12_24 as TE
from tests import test_mcp_ctx_lists_2026_12_24 as TL
from tests.test_dm_surfaces_v2_2026_12_24 import egress_off, flag, patch_handle, reviewed  # noqa: F401
from tests.test_mcp_ctx_lists_2026_12_24 import _reset, egress  # noqa: F401

D = date
AFTER, THROUGH = D(2026, 12, 11), D(2026, 12, 24)               # needed: 12-14 … 12-24, nine sessions


def rec(since="2026-12-01", read_at="2026-12-24T19:00:00Z", rows=(), status="ok", **kw):
    return dict({"status": status, "since": since, "read_at": read_at, "rows": list(rows), "error": None,
                 "error_at": None, "strikes": 0}, **kw)


def row(day, fr, to):
    return {"execution_date": day, "split_from": fr, "split_to": to}


def day_doc(day, splits=(), **kw):
    """The shape `ssr_corp.refresh_due` stores (its own writer is run in one test below)."""
    return dict({"_id": f"corp|{day}", "kind": "corp", "date": day, "splits": [list(x) for x in splits],
                 "n_split": len(splits), "after_open": True, "read_at": f"{day}T18:00:00+00:00"}, **kw)


def cover(record, days=(), sym="ZZA", after=AFTER, through=THROUGH):
    return SC.cover(SC.Evidence(sym, record, SC.day_reads(days)), after, through)


DOT = rec(since="2026-12-20", read_at="2026-12-21T15:00:00Z", error="Timeout", error_at="2026-12-24T15:00:00Z")


# ═════════════════════════════════════════════ 1. the calendar ════════════════════════════════════════════════════
def _calendar(monkeypatch, mode):
    def boom(t):
        raise RuntimeError("calendar down")
    monkeypatch.setattr(SB, "last_session", boom if mode == "raise" else (lambda t: None))


STALE = {k: v.iloc[:-15] for k, v in T.FR.items()}


@pytest.mark.parametrize("mode", ["none", "raise"])
@pytest.mark.parametrize("stale", [True, False])
def test_NEGATIVE_no_house_session_is_unknown_never_risk_on(monkeypatch, mode, stale):
    """The finding: session None + frames 15 sessions old gave risk_on. Fresh frames cannot be told apart either."""
    _calendar(monkeypatch, mode)
    out = T.v2(frame_fn=T.frames(STALE) if stale else T.frames())
    reg = out["regime"]
    assert out["session"] is None and reg["state"] == DM.REGIME_UNKNOWN and reg["risk_on"] is False
    assert reg["reason"] == E.SESSION_NOT_READ and reg["label"].startswith("NOT KNOWN")
    assert "session could not be read" in reg["label"] and "RISK-ON" not in reg["label"]
    assert out["picks"] == [] and out["research"] == [] and out["needs_deal_check"] == []
    assert out["research_header"] == "Research only: market state not known"
    assert all(r["status"] == E.BLOCKED and E.SESSION_NOT_READ in r["reasons"] for r in out["rows"])


def test_the_same_frames_with_the_calendar_back_the_control():
    assert T.v2()["regime"]["state"] == DM.REGIME_RISK_ON
    assert T.v2(frame_fn=T.frames(STALE))["regime"]["reason"] == M.R_STALE


def test_NEGATIVE_spy_with_no_closed_bar_is_unknown():
    out = T.v2(frame_fn=T.frames(drop=("SPY",)))
    assert out["regime"]["state"] == DM.REGIME_UNKNOWN and out["regime"]["reason"] == M.R_SPY_MISSING
    assert out["regime"]["spy_last_bar"] is None and out["picks"] == []
    sm = T.v2()                                                    # the regime reader itself, with no last bar
    spy = DM._series("SPY", T.FR["SPY"], DM._window(T.FR["SPY"], 252), 0.2)
    reg = DM._regime(spy, None, "12-month", 20.0, T.D24, None)
    assert reg["state"] == DM.REGIME_UNKNOWN and reg["risk_on"] is False and sm["regime"]["risk_on"] is True


@pytest.mark.parametrize("mode", ["none", "raise"])
def test_NEGATIVE_no_house_session_is_unknown_on_the_page_the_tab_and_mcp(reviewed, flag, egress_off, monkeypatch,
                                                                          mode):
    flag(True)
    _calendar(monkeypatch, mode)
    page, tab, mcp = R._three(monkeypatch, R._records(S._docs()))
    data = mcp["data"]
    for reg in (page["regime"], tab["regime"], data["regime"]):
        assert reg["state"] == DM.REGIME_UNKNOWN and reg["risk_on"] is False and reg["reason"] == E.SESSION_NOT_READ
    assert page["picks"] == [] and tab["picks"] == [] and data["rows"] == []
    line = DMT.regime_line_v2(tab["regime"])
    assert "NOT KNOWN" in line and "RISK-ON" not in line
    assert page["research_header"] == tab["research_header"] == data["research_header"] == \
        "Research only: market state not known"
    assert L.DM_SESSION_NOT_READ_NOTE in mcp["notes"] and L._DM_MEMO == {}


# ═════════════════════════════════════════════ 2. what one stored read proves ════════════════════════════════════
def test_NEGATIVE_dots_record_blocks_though_its_status_is_ok():
    c = cover(DOT)
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.STARTS_LATE
    assert c["text"] == "the splits read does not go back far enough: from 2026-12-20, needed 2026-12-14"
    assert c["record"] == {"from": "2026-12-20", "through": "2026-12-21"}
    assert c["intervals"] == [["2026-12-21", "2026-12-21"]]
    assert c["missing"] == [["2026-12-14", "2026-12-18"], ["2026-12-22", "2026-12-24"]]
    r = E.judge("APP", TE.real("APP"), dict(TE.clean(), splits=E.SplitRows([], SC.Evidence("APP", DOT))), TE.D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLITS_NOT_READ]
    ck = r["checks"][E.SPLITS_NOT_READ]
    assert ck["reason"] == SC.STARTS_LATE and "from 2026-12-20" in ck["text"] and ck["text"] in r["tags"]
    assert ck["need"]["through"] == "2026-12-24"


def test_NEGATIVE_a_later_failure_never_extends_and_is_named():
    late = cover(rec(read_at="2026-12-21T15:00:00Z", error="Timeout", error_at="2026-12-24T15:00:00Z"))
    assert late["status"] == SC.UNKNOWN and late["reason"] == SC.NOT_READ_SINCE
    assert late["text"] == "splits not read since 2026-12-21 (a lookup on 2026-12-24 failed)"
    assert cover(rec(read_at="2026-12-21T15:00:00Z"))["text"] == "splits not read since 2026-12-21"


def test_a_later_failure_never_erases_an_interval_the_good_read_already_proved():
    ok = cover(rec(error="Timeout", error_at="2026-12-28T15:00:00Z", strikes=3))
    assert ok["status"] == SC.COVERED and ok["reason"] is None and ok["missing"] == []
    assert ok["intervals"] == [["2026-12-14", "2026-12-24"]] and ok["need"]["days"] == 9


@pytest.mark.parametrize("read_at, status", [
    ("2026-12-24T14:30:00Z", SC.COVERED),              # 09:30:00 ET
    ("2026-12-24T14:29:59Z", SC.UNKNOWN),              # one second before the open: proves 12-23 only
    ("2026-12-25T04:59:00Z", SC.COVERED),              # 23:59 ET of 12-24, not 12-25
    ("2026-12-25T05:01:00Z", SC.COVERED),              # 00:01 ET of 12-25: 12-24 is proved
])
def test_the_read_day_counts_only_from_its_open(read_at, status):
    assert cover(rec(read_at=read_at))["status"] == status


def test_the_interval_is_first_judged_day_exclusive_and_session_inclusive():
    assert cover(rec(since="2026-12-14"))["status"] == SC.COVERED
    c = cover(rec(since="2026-12-15"))
    assert c["reason"] == SC.STARTS_LATE and c["missing"] == [["2026-12-14", "2026-12-14"]]
    assert cover(rec(since="2026-12-12"))["status"] == SC.COVERED        # a Saturday start: no session is missed


@pytest.mark.parametrize("record, reason", [
    (None, SC.NEVER_LOOKED_UP), ({}, SC.LOOKUP_FAILED), ("garbage", SC.NEVER_LOOKED_UP),
    (rec(status="failed", read_at=None, error="Timeout"), SC.LOOKUP_FAILED), (rec(status="none"), SC.LOOKUP_FAILED),
    (rec(since=None), SC.UNDATED), (rec(since="soon"), SC.UNDATED), (rec(read_at=None), SC.UNDATED),
    (rec(read_at="2026-12-24"), SC.UNDATED), (rec(read_at="2026-12-24T19:00:00"), SC.UNDATED),
    (rec(read_at="yesterday"), SC.UNDATED), (dict(rec(), rows=None), SC.MALFORMED), (dict(rec(), rows={}), SC.MALFORMED),
    (rec(rows=["x"]), SC.MALFORMED), (rec(rows=[row(None, 1, 2)]), SC.MALFORMED),
    (rec(rows=[row("2026-12-15", 0, 2)]), SC.MALFORMED), (rec(rows=[row("2026-12-15", 1, float("nan"))]), SC.MALFORMED),
    (rec(rows=[row("2026-12-15", None, 2)]), SC.MALFORMED), (rec(rows=[row("2026-12-15", 1, True)]), SC.MALFORMED),
])
def test_NEGATIVE_an_unusable_record_proves_no_day(record, reason):
    c = cover(record)
    assert c["status"] == SC.UNKNOWN and c["reason"] == reason and c["text"] and c["intervals"] == []


def test_NEGATIVE_a_full_page_may_be_cut_off_one_row_less_is_whole():
    n = D10.SPLITS_PAGE_LIMIT
    rows = [row((D(2010, 1, 4) + timedelta(days=7 * i)).isoformat(), 1, 2) for i in range(n)]
    assert SC.page_rows() == n == 50
    assert cover(rec(rows=rows))["reason"] == SC.PAGE_FULL and cover(rec(rows=rows[1:]))["status"] == SC.COVERED


def test_an_empty_full_read_is_covered_the_same_empty_answer_with_no_read_is_not():
    assert cover(rec(rows=[]))["status"] == SC.COVERED and cover(None)["status"] == SC.UNKNOWN


# ═════════════════════════════════════════════ the by-day corporate-action docs ══════════════════════════════════
DAYS = ("2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23",
        "2026-12-24")


def test_the_needed_days_are_market_days_holiday_and_weekend_left_out():
    assert [d.isoformat() for d in SC.needed_days(AFTER, THROUGH)] == list(DAYS)
    assert [d.isoformat() for d in SC.needed_days(D(2026, 12, 24), D(2026, 12, 28))] == ["2026-12-28"]     # no 12-25
    assert SC.needed_days(THROUGH, THROUGH) == ()


def test_day_docs_extend_a_records_end_and_can_prove_the_interval_alone():
    ends = rec(read_at="2026-12-21T15:00:00Z")
    assert cover(ends, [day_doc(d) for d in DAYS[-3:]])["status"] == SC.COVERED
    alone = cover(None, [day_doc(d) for d in DAYS])
    assert alone["status"] == SC.COVERED and alone["record"] is None


@pytest.mark.parametrize("gone", DAYS)
def test_NEGATIVE_one_missing_market_day_breaks_the_run(gone):
    c = cover(None, [day_doc(d) for d in DAYS if d != gone])
    assert c["status"] == SC.UNKNOWN and c["missing"] == [[gone, gone]] and c["reason"] == SC.NEVER_LOOKED_UP


@pytest.mark.parametrize("bad", [
    {"after_open": False}, {"after_open": None}, {"n_split": 1}, {"n_split": None}, {"splits": None}, {"splits": {}},
    {"read_at": None}, {"read_at": "2026-12-24"}, {"read_at": "2026-12-24T14:29:00+00:00"}, {"date": "2026-12-23"},
    {"_id": "corpstate|2026-12-24"}, {"splits": [["ZZA"]], "n_split": 1}, {"splits": [[None, 1, 2]], "n_split": 1},
    {"splits": ["ZZA"], "n_split": 1},
])
def test_NEGATIVE_a_day_doc_that_does_not_say_the_day_was_read_in_full_proves_nothing(bad):
    ends = rec(read_at="2026-12-23T15:00:00Z")
    assert cover(ends, [day_doc("2026-12-24")])["status"] == SC.COVERED
    c = cover(ends, [dict(day_doc("2026-12-24"), **bad)])
    assert c["status"] == SC.UNKNOWN and c["missing"] == [["2026-12-24", "2026-12-24"]]


def test_NEGATIVE_a_day_doc_with_no_usable_ratio_blocks_that_name_only():
    docs = [day_doc("2026-12-24", [["ZZA", None, 2], ["ZZB", 1, 2]])]
    ends = rec(read_at="2026-12-23T15:00:00Z")
    assert cover(ends, docs)["reason"] == SC.MALFORMED and cover(ends, docs, sym="ZZB")["status"] == SC.COVERED
    assert cover(rec(), docs)["reason"] == SC.MALFORMED             # the record misses a split the day doc lists


def test_the_real_writers_doc_is_read_and_a_pre_open_one_is_not(monkeypatch):
    """`ssr_corp.refresh_due` writes, this module reads: one shape. No outside call (`fetch_day` is stubbed)."""
    db = S.F.fake_db({})
    coll = db[ssr_lists.SSR_COLL]
    monkeypatch.setattr(CORP, "fetch_day", lambda d, http=None: {"result": "found", "dividends": [], "splits":
                                                                 CORP._split_rows([{"ticker": "ZZA", "split_from": 10,
                                                                                    "split_to": 1},
                                                                                   {"ticker": "ZZ.B", "split_from": 1,
                                                                                    "split_to": 3}])})
    CORP.refresh_due(coll, [D(2026, 12, 23)], datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc))      # 10:00 ET
    CORP.refresh_due(coll, [D(2026, 12, 24)], datetime(2026, 12, 24, 13, 0, tzinfo=timezone.utc))      # 08:00 ET
    got = DM.read_splits(["ZZA", "ZZ-B"], db=db)
    assert dict(got["ZZA"].evidence.days) == {D(2026, 12, 23): {"ZZA": ((10.0, 1.0),), "ZZ-B": ((1.0, 3.0),)}}


# ═════════════════════════════════════════════ rows: merged once, never adjusted twice ═══════════════════════════
def test_rows_of_both_sources_are_listed_once_forward_and_reverse_kept():
    record = rec(rows=[row("2026-12-15", 10, 1), row("2026-12-21", 1, 4), row("2026-12-21", 1, 4)])
    docs = [day_doc("2026-12-15", [["ZZA", 10, 1]]), day_doc("2026-12-21", [["ZZA", 2, 8]]),
            day_doc("2026-12-23", [["ZZA", 1, 2], ["ZZQ", 1, 9]])]
    c = cover(record, docs)
    assert c["status"] == SC.COVERED
    assert c["rows"] == [row("2026-12-15", 10.0, 1.0), row("2026-12-21", 1.0, 4.0), row("2026-12-23", 1.0, 2.0)]


@pytest.mark.parametrize("record, docs", [
    (rec(rows=[row("2026-12-15", 1, 2), row("2026-12-15", 1, 3)]), ()),
    (rec(rows=[row("2026-12-15", 1, 2)]), [day_doc("2026-12-15", [["ZZA", 2, 1]])]),
])
def test_NEGATIVE_two_ratios_on_one_day_are_unknown(record, docs):
    c = cover(record, docs)
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.CONFLICT and "2026-12-15" in c["text"]


def test_two_ratios_on_a_day_nobody_judges_do_not_matter():
    assert cover(rec(rows=[row("2015-01-05", 1, 2), row("2015-01-05", 1, 3)]))["status"] == SC.COVERED


def _split_app(ratio, **kw):
    """APP unadjusted at TE.SPLIT_DAY; the split known only to a day doc."""
    f = TE._split_at(TE.real("APP"), TE.SPLIT_DAY, ratio)
    day = TE.SPLIT_DAY.isoformat() if isinstance(TE.SPLIT_DAY, date) else str(TE.SPLIT_DAY)[:10]
    days = SC.day_reads([day_doc(day, [["APP", 1, ratio]])])
    return f, TE.split_rows(days=days, **kw)


def test_a_split_only_the_day_doc_knows_blocks_the_unadjusted_price_as_split():
    f, rows = _split_app(2)
    r = E.judge("APP", f, dict(TE.clean(), splits=rows), TE.D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLIT]
    clean = E.judge("APP", TE.real("APP"), dict(TE.clean(), splits=rows), TE.D24)
    assert clean["status"] == E.ELIGIBLE                             # already adjusted: listed, nothing adjusted again


def test_NEGATIVE_a_known_split_still_blocks_as_split_when_the_rest_is_not_covered():
    f, rows = _split_app(2, read_at="2026-12-21T15:00:00Z")
    assert E.judge("APP", f, dict(TE.clean(), splits=rows), TE.D24)["reasons"] == [E.SPLIT, E.SPLITS_NOT_READ]


# ═════════════════════════════════════════════ names the stores cannot match ═════════════════════════════════════
def test_NEGATIVE_a_name_that_trades_under_another_ticker_is_unmapped():
    c = cover(rec(), [day_doc(d) for d in DAYS], sym="SATS")
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.UNMAPPED and "ECHO" in c["text"]


@pytest.mark.parametrize("sym", ["ZZ/A", "ZZ-PA", "ZZ.PRA", ""])
def test_NEGATIVE_a_spelling_the_stores_do_not_share_is_unmapped(sym):
    assert cover(rec(), sym=sym)["reason"] == SC.UNMAPPED


def test_a_share_class_matches_in_either_spelling():
    docs = [day_doc("2026-12-24", [["ZZ-B", 1, 2]])]
    for s in ("ZZ.B", "ZZ-B"):
        assert cover(rec(read_at="2026-12-23T15:00:00Z"), docs, sym=s)["rows"] == [row("2026-12-24", 1.0, 2.0)]


def test_NEGATIVE_a_renamed_ticker_is_not_proven_before_its_rename_by_its_own_ticker():
    """HUCK was DOMO until 2026-09-24: its record asked for HUCK only."""
    span = dict(sym="HUCK", after=D(2026, 9, 21), through=D(2026, 9, 25))
    c = cover(rec(since="2025-01-01"), **span)
    assert c["reason"] == SC.UNMAPPED and "DOMO" in c["text"] and c["missing"] == [["2026-09-22", "2026-09-23"]]
    docs = [day_doc("2026-09-22", [["DOMO", 1, 2], ["HUCK", 1, 7]]), day_doc("2026-09-23")]
    c = cover(rec(since="2025-01-01", rows=[row("2026-09-22", 1, 7)]), docs, **span)
    assert c["status"] == SC.COVERED and c["rows"] == [row("2026-09-22", 1.0, 2.0)]    # DOMO's, never the other HUCK's
    assert cover(rec(since="2025-01-01"), sym="HUCK")["status"] == SC.COVERED          # a window after the rename


# ═════════════════════════════════════════════ the judge, the engine, the surfaces ═══════════════════════════════
def test_a_longer_gate_needs_its_splits_read_further_back():
    f, base = TE.real("APP"), TE.clean()
    first = f.index[-253].date().isoformat()
    rows = TE.split_rows(since=first)
    assert E.judge("APP", f, dict(base, splits=rows), TE.D24)["status"] == E.ELIGIBLE
    r = E.judge("APP", f, dict(base, splits=rows, window_bars=300), TE.D24)
    assert r["reasons"] == [E.SPLITS_NOT_READ] and r["checks"][E.SPLITS_NOT_READ]["reason"] == SC.STARTS_LATE


def _with(docs, sym, sub):
    for d in docs["si_share_basis"]:
        if d["_id"] == sym:
            d["splits"] = sub
    return docs


def test_NEGATIVE_dots_record_is_blocked_on_the_page_the_tab_and_mcp_with_a_count(reviewed, flag, egress_off,
                                                                                  monkeypatch):
    flag(True)
    page, tab, mcp = R._three(monkeypatch, _with(R._records(S._docs()), "ZAA", DOT))
    zaa = S._held(page["rows"])["ZAA"]
    assert zaa["status"] == E.BLOCKED and zaa["reasons"] == [E.SPLITS_NOT_READ]
    assert any("does not go back far enough" in t for t in zaa["tags"])
    assert R._picks(page) == [p["symbol"] for p in tab["picks"]] == \
        [x["symbol"] for x in mcp["data"]["rows"] if x["section"] == "pick"] == ["ZBB"]
    n = page["splits"]["not_covered"]
    assert n[SC.STARTS_LATE] == 1 and mcp["data"]["splits"]["not_covered"] == n
    assert L.DM_SPLITS_NOT_COVERED_NOTE.format(n=sum(n.values()), why=", ".join(
        f"{k} {v}" for k, v in sorted(n.items()))) in mcp["notes"]


def test_the_chart_maps_key_moves_with_the_evidence_and_with_the_session(flag, monkeypatch):
    flag(True)
    docs = R._records(S._docs())
    db = patch_handle(monkeypatch, docs)
    now = S.NOW
    k = DMT.v2_key(now)
    assert k == DMT.v2_key(now) and k[:2] == ("v2", "2026-12-23")
    db["si_share_basis"].docs["ZAA"]["splits"]["error_at"] = "2026-12-24T18:00:00Z"
    k2 = DMT.v2_key(now)
    assert k2 != k
    db[ssr_lists.SSR_COLL].docs["corp|2026-12-23"] = day_doc("2026-12-23")
    k3 = DMT.v2_key(now)
    assert k3 != k2 and db.write_calls() == []
    assert DMT.v2_key(now + timedelta(days=4))[1] != k3[1]
    _calendar(monkeypatch, "raise")
    assert DMT.v2_key(now)[1] == DMT.KEY_UNREAD
    monkeypatch.setattr(P, "_get_mongo", lambda: None)
    assert DMT.v2_key(now)[2] == DMT.KEY_UNREAD


def test_NEGATIVE_the_held_chart_maps_entry_is_rebuilt_when_the_evidence_changes(flag, monkeypatch):
    flag(True)
    db = patch_handle(monkeypatch, R._records(S._docs()))
    built = []
    monkeypatch.setattr(DMT, "scan_generation", lambda: 1)
    monkeypatch.setattr(DMT, "build", lambda pool, version=None: built.append(version) or {
        "built_ts": __import__("time").time(), "picks": []})
    DMT._memo.clear()
    try:
        for _ in range(2):
            DMT.cached_or_warm(now=S.NOW, pool_n=80, sync=True)
        assert built == ["v2"]
        db["si_share_basis"].docs["ZAA"]["splits"] = copy.deepcopy(DOT)
        DMT.cached_or_warm(now=S.NOW, pool_n=80, sync=True)
        assert built == ["v2", "v2"]
        flag(False)
        monkeypatch.setattr(DM, "splits_stamp", lambda *a: (_ for _ in ()).throw(AssertionError("v1 read a v2 stamp")))
        DMT.cached_or_warm(now=S.NOW, pool_n=80, sync=True)
        assert built == ["v2", "v2", None] and len(DMT._memo["key"]) == 3
    finally:
        DMT._memo.clear()


@pytest.fixture()
def held(flag, monkeypatch):
    """The Chart Maps memo, v2, holding a fresh risk-on entry of S.NOW; `spawned` = the background rebuilds asked for."""
    import time
    flag(True)
    w = types.SimpleNamespace(
        db=patch_handle(monkeypatch, R._records(S._docs())), spawned=[],
        entry={"built_ts": time.time(), "regime": {"state": "risk_on", "risk_on": True}, "picks": ["ZAA"]})
    monkeypatch.setattr(DMT, "scan_generation", lambda: 1)
    monkeypatch.setattr(DMT, "_spawn", lambda fn, name: w.spawned.append(fn))
    day = S.NOW.astimezone(DMT.ET).date().isoformat()

    def clear():
        for d in (DMT._memo, DMT._failed, DMT._warming):
            d.clear()

    def read(now=S.NOW):
        return DMT.cached_or_warm(now=now, pool_n=80)
    clear()
    DMT._memo.update(key=(1, day, 80) + DMT.v2_key(S.NOW), entry=w.entry)
    w.read = read
    assert read() == {"state": "ready", "entry": w.entry} and w.spawned == []          # the control
    yield w
    clear()


def _roll(monkeypatch, w):
    monkeypatch.setattr(SB, "last_session", lambda t: D(2026, 12, 24))


def _evidence(monkeypatch, w):
    w.db["si_share_basis"].docs["ZAA"]["splits"] = copy.deepcopy(DOT)


HELD_CASES = {"calendar_none": lambda mp, w: _calendar(mp, "none"), "calendar_raises": lambda mp, w: _calendar(mp, "raise"),
              "session_rolls": _roll, "split_evidence": _evidence,
              "evidence_unreadable": lambda mp, w: mp.setattr(P, "_get_mongo", lambda: None)}


@pytest.mark.parametrize("case", sorted(HELD_CASES))
def test_NEGATIVE_a_held_green_entry_is_not_shown_once_its_session_or_evidence_is_not_the_current_one(case, held,
                                                                                                       monkeypatch):
    """Review 2026-12-25: the key moved but the held risk-on entry was still "ready", for as long as rebuilds failed."""
    HELD_CASES[case](monkeypatch, held)
    assert held.read() == {"state": "warming", "entry": None} and len(held.spawned) == 1

    def down(pool, version=None):
        raise RuntimeError("engine down")
    monkeypatch.setattr(DMT, "build", down)
    held.spawned[0]()                                                       # the rebuild fails: the reason, not the old green
    for _ in range(2):
        assert held.read() == {"state": "error", "entry": None, "reason": "engine down"}
    assert len(held.spawned) == 1, "retried once per FAIL_RETRY_SEC, as before"


def test_NEGATIVE_a_green_built_while_the_calendar_came_back_is_not_shown_under_an_unknown_session(held, monkeypatch):
    _calendar(monkeypatch, "none")
    held.read()
    monkeypatch.setattr(DMT, "build", lambda pool, version=None: copy.deepcopy(held.entry))
    held.spawned.pop()()
    assert held.read()["entry"] is None and len(held.spawned) == 1
    unknown = {"built_ts": held.entry["built_ts"], "regime": {"state": "unknown", "risk_on": False}, "picks": []}
    monkeypatch.setattr(DMT, "build", lambda pool, version=None: unknown)
    held.spawned.pop()()
    got = held.read()
    assert got["state"] == "ready" and got["entry"]["regime"]["state"] == "unknown" and held.spawned == []


def test_v2_still_shows_the_held_entry_over_a_new_scan_and_past_the_refresh_time(held, monkeypatch):
    held.entry["built_ts"] -= DMT.MEMO_TTL_SEC + 1
    assert held.read() == {"state": "ready", "entry": held.entry} and len(held.spawned) == 1
    monkeypatch.setattr(DMT, "scan_generation", lambda: 2)
    assert held.read() == {"state": "ready", "entry": held.entry} and len(held.spawned) == 2


def test_v2_never_shows_a_held_v1_entry_and_v1_keeps_showing_what_it_holds(held, flag, monkeypatch):
    v1_key = DMT._memo["key"][:3]
    DMT._memo.update(key=v1_key)
    assert held.read() == {"state": "warming", "entry": None}
    flag(False)
    _calendar(monkeypatch, "raise")
    assert held.read() == {"state": "ready", "entry": held.entry}
    monkeypatch.setattr(DMT, "scan_generation", lambda: 2)
    assert held.read() == {"state": "ready", "entry": held.entry}


def test_NEGATIVE_a_failing_day_store_blocks_every_name(reviewed, flag, egress_off, monkeypatch):
    """The day docs may hold a split the record does not: unreadable = nothing was checked."""
    flag(True)
    monkeypatch.setattr(scanner, "load_latest", lambda *a, **k: copy.deepcopy(S.SCAN))
    db = S.F.fake_db(R._records(S._docs()), fail_names=(ssr_lists.SSR_COLL,))
    monkeypatch.setattr(P, "_get_mongo", lambda: types.SimpleNamespace(find_one=db["price_cache"].find_one,
                                                                       database=db))
    page = S._page()
    assert page["splits"]["read"] is False and page["picks"] == []
    assert all(r["status"] == E.BLOCKED for r in page["rows"])
