"""Dot R2 blockers, package B (2026-12-25): the calendar and the split coverage, each reproduced first.

  1 calendar  `last_session` None or raising with STALE frames read risk-on (session None, picks blocked): now
              `unknown`, no pick, the reason in plain words, on the page, Chart Maps and MCP; also when SPY has no
              closed bar.
  2 coverage  a stored splits read counted for any day because its status was "ok". Dot's record (since 12-20, read
              12-21, no rows, a later Timeout on 12-24) now blocks; `sepa.split_coverage` proves days, not names.
              Pins updated 2026-12-25 (package S): NO stored record or day doc proves a day any more, whatever it says;
              only the market-wide read does. The reads here are synthetic, through the shipped reader and validator.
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
from sepa import split_market_read as MR
from sepa.antonacci import momentum as M
from sepa.short_term import build as SB
from short_interest import ssr_corp as CORP
from short_interest import ssr_lists
from tests import split_market_fixture as MF
from tests import test_dm_refix_2026_12_25 as R
from tests import test_dm_surfaces_v2_2026_12_24 as S
from tests import test_dual_momentum_v2_2026_12_24 as T
from tests import test_eligibility_2026_12_24 as TE
from tests import test_mcp_ctx_lists_2026_12_24 as TL
from tests.split_market_fixture import market_on_file, put_market  # noqa: F401
from tests.test_dm_surfaces_v2_2026_12_24 import egress_off, flag, patch_handle, reviewed  # noqa: F401
from tests.test_dual_momentum_v2_2026_12_24 import h15_on_dec_24  # noqa: F401 — the frozen bill's pretended release day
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


def cover(record, days=(), sym="ZZA", after=AFTER, through=THROUGH, market=SC.NONE_ON_FILE):
    """`market` default: no market-wide read on file, so nothing is proven."""
    return SC.cover(SC.Evidence(sym, record, SC.day_reads(days), market), after, through)


def listed(*rows, **kw):
    """A complete synthetic market-wide read that lists `rows` = (ticker, day, from, to)."""
    return MF.market(tuple(rows), **kw)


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


# ═════════════════════════════════════════════ 2. a stored record proves nothing ═════════════════════════════════
def test_NEGATIVE_dots_record_blocks_though_its_status_is_ok():
    c = cover(DOT)
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.OLD_RECORD
    assert c["text"] == "old split record: its reader is not known to be complete"
    assert c["record"] == {"from": "2026-12-20", "read_on": "2026-12-21"} and c["market"] is None
    assert c["intervals"] == [] and c["missing"] == [["2026-12-14", "2026-12-24"]]
    r = E.judge("APP", TE.real("APP"), dict(TE.clean(), splits=E.SplitRows([], SC.Evidence("APP", DOT))), TE.D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLITS_NOT_READ]
    ck = r["checks"][E.SPLITS_NOT_READ]
    assert ck["reason"] == SC.OLD_RECORD and ck["text"] in r["tags"] and ck["need"]["through"] == "2026-12-24"


@pytest.mark.parametrize("record", [
    rec(), rec(since="2001-01-02"), rec(since="2001-01-02", read_at="2027-06-01T20:00:00Z"),
    rec(error="Timeout", error_at="2026-12-28T15:00:00Z", strikes=3), rec(rows=[row("2026-06-01", 1, 2)]),
    dict(rec(), reader="sepa.split_market_read", reader_version=1, complete=True)])
def test_NEGATIVE_a_good_old_record_is_never_covered_whatever_it_claims(record):
    c = cover(record)
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.OLD_RECORD and c["intervals"] == []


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


def test_NEGATIVE_a_full_page_is_named_as_one():
    n = D10.SPLITS_PAGE_LIMIT
    rows = [row((D(2010, 1, 4) + timedelta(days=7 * i)).isoformat(), 1, 2) for i in range(n)]
    assert SC.page_rows() == n == 50
    assert cover(rec(rows=rows))["reason"] == SC.PAGE_FULL and cover(rec(rows=rows[1:]))["reason"] == SC.OLD_RECORD


# ═════════════════════════════════════════════ the market-wide read, the only proof ══════════════════════════════
@pytest.mark.parametrize("record", [None, DOT, rec(), rec(status="failed", read_at=None), dict(rec(), rows=None)])
def test_a_genuine_complete_read_with_no_split_of_the_name_is_covered(record):
    c = cover(record, market=listed())
    assert c["status"] == SC.COVERED and c["reason"] is None and c["missing"] == [] and c["rows"] == []
    assert c["intervals"] == [["2026-12-14", "2026-12-24"]] and c["need"]["days"] == 9
    assert c["market"] == {"from": "2025-12-16", "through": "2026-12-24", "sha256": listed().sha}


def test_the_interval_is_first_judged_day_exclusive_and_session_inclusive():
    m = listed()
    assert cover(None, market=m, after=D(2025, 12, 15))["status"] == SC.COVERED
    c = cover(None, market=m, after=D(2025, 12, 12))
    assert c["reason"] == SC.STARTS_LATE and c["missing"] == [["2025-12-15", "2025-12-15"]]
    assert c["text"] == "the splits read does not go back far enough: from 2025-12-16, needed 2025-12-15"


def test_NEGATIVE_the_next_session_is_not_covered():
    c = cover(rec(read_at="2026-12-28T20:00:00Z"), [day_doc("2026-12-28")], market=listed(), through=D(2026, 12, 28))
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.NOT_READ_SINCE
    assert c["text"] == "splits not read since 2026-12-24" and c["missing"] == [["2026-12-28", "2026-12-28"]]


@pytest.mark.parametrize("end, last", [
    ("2026-12-24T14:30:00+00:00", "2026-12-24"),       # 09:30:00 ET
    ("2026-12-24T14:29:59+00:00", "2026-12-23"),       # one second before the open: proves 12-23 only
    ("2026-12-25T04:59:00+00:00", "2026-12-24"),       # 23:59 ET of 12-24
    ("2026-12-25T05:01:00+00:00", "2026-12-24"),       # 00:01 ET of 12-25
])
def test_the_last_day_counts_only_when_the_read_finished_after_its_open(end, last, monkeypatch):
    monkeypatch.setattr(MF, "START", "2026-12-24T14:00:00+00:00")
    m = listed(end=end)
    assert m.through.isoformat() == last
    assert cover(None, market=m)["status"] == (SC.COVERED if last == "2026-12-24" else SC.UNKNOWN)


def test_NEGATIVE_a_refused_file_is_the_reason_for_every_name():
    bad = SC.MarketRead(False, SC.REFUSED, "the market-wide splits read was refused: x")
    for record in (None, rec(), DOT):
        c = cover(record, market=bad)
        assert (c["status"], c["reason"], c["text"], c["market"]) == (SC.UNKNOWN, SC.REFUSED, bad.text, None)


# ═════════════════════════════════════════════ the by-day corporate-action docs ══════════════════════════════════
DAYS = ("2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23",
        "2026-12-24")


def test_the_needed_days_are_market_days_holiday_and_weekend_left_out():
    assert [d.isoformat() for d in SC.needed_days(AFTER, THROUGH)] == list(DAYS)
    assert [d.isoformat() for d in SC.needed_days(D(2026, 12, 24), D(2026, 12, 28))] == ["2026-12-28"]     # no 12-25
    assert SC.needed_days(THROUGH, THROUGH) == ()


def test_NEGATIVE_old_day_docs_for_every_day_prove_none_of_them():
    docs = [day_doc(d) for d in DAYS]
    c = cover(None, docs)
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.OLD_DAY_READS and c["intervals"] == []
    assert c["text"] == "old by-day split reads: their reader is not known to be complete"
    assert cover(rec(), docs)["reason"] == SC.OLD_RECORD
    assert cover(None, docs[1:])["reason"] == SC.NEVER_LOOKED_UP


def test_NEGATIVE_old_day_docs_never_extend_the_market_read():
    m = listed(lte="2026-12-22")
    c = cover(rec(), [day_doc(d) for d in DAYS], market=m)
    assert c["reason"] == SC.NOT_READ_SINCE and c["missing"] == [["2026-12-23", "2026-12-24"]]


@pytest.mark.parametrize("odd", [{}, {"after_open": False}, {"n_split": 7}, {"n_split": None}, {"read_at": None},
                                 {"read_at": "2026-12-24T14:29:00+00:00"}])
def test_NEGATIVE_a_split_an_old_day_doc_lists_counts_against_the_name_however_the_doc_was_read(odd):
    c = cover(None, [dict(day_doc("2026-12-24", [["ZZA", 1, 2]]), **odd)], market=listed())
    assert c["reason"] == SC.CONFLICT and c["rows"] == [row("2026-12-24", 1.0, 2.0)]


@pytest.mark.parametrize("bad", [{"splits": None}, {"splits": {}}, {"date": "2026-12-23"},
                                 {"_id": "corpstate|2026-12-24"}, {"splits": [[None, 1, 2]]}, {"splits": ["ZZA", 3]}])
def test_a_day_doc_that_says_nothing_readable_changes_nothing(bad):
    doc = dict(day_doc("2026-12-24", [["ZZA", 1, 2]]), **bad)
    assert cover(None, [doc], market=listed())["status"] == SC.COVERED
    assert cover(None, [doc])["status"] == SC.UNKNOWN


@pytest.mark.parametrize("bad", [["ZZA", None, 2], ["ZZA"], ["ZZA", 0, 0], ["ZZA", 1, True]])
def test_NEGATIVE_a_day_doc_with_no_usable_ratio_blocks_that_name_only(bad):
    docs, m = [day_doc("2026-12-24", [bad, ["ZZB", 1, 2]])], listed(("ZZB", "2026-12-24", 1, 2))
    assert cover(None, docs, market=m)["reason"] == SC.MALFORMED
    assert cover(None, docs, sym="ZZB", market=m)["status"] == SC.COVERED


def test_the_real_writers_doc_is_read_for_its_rows_only(monkeypatch):
    """`ssr_corp.refresh_due` writes, this module reads: one shape. No outside call (`fetch_day` is stubbed)."""
    db = S.F.fake_db({})
    coll = db[ssr_lists.SSR_COLL]
    monkeypatch.setattr(CORP, "fetch_day", lambda d, http=None: {"result": "found", "dividends": [], "splits":
                                                                 CORP._split_rows([{"ticker": "ZZA", "split_from": 10,
                                                                                    "split_to": 1},
                                                                                   {"ticker": "ZZ.B", "split_from": 1,
                                                                                    "split_to": 3}])})
    CORP.refresh_due(coll, [D(2026, 12, 23)], datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc))
    got = DM.read_splits(["ZZA", "ZZ-B"], db=db, market=SC.NONE_ON_FILE)
    assert dict(got["ZZA"].evidence.days) == {D(2026, 12, 23): {"ZZA": ((10.0, 1.0),), "ZZ-B": ((1.0, 3.0),)}}
    c = SC.cover(got["ZZA"].evidence, D(2026, 12, 22), D(2026, 12, 23))
    assert c["status"] == SC.UNKNOWN and c["rows"] == [row("2026-12-23", 10.0, 1.0)]


# ═════════════════════════════════════════════ rows: merged once, never adjusted twice ═══════════════════════════
def test_rows_of_every_source_are_listed_once_forward_and_reverse_kept():
    record = rec(rows=[row("2026-12-15", 10, 1), row("2026-12-21", 1, 4), row("2026-12-21", 1, 4)])
    docs = [day_doc("2026-12-15", [["ZZA", 10, 1]]), day_doc("2026-12-21", [["ZZA", 2, 8]]),
            day_doc("2026-12-23", [["ZZA", 1, 2], ["ZZQ", 1, 9]])]
    m = listed(("ZZA", "2026-12-15", 10, 1), ("ZZA", "2026-12-21", 1, 4), ("ZZA", "2026-12-23", 1, 2),
               ("ZZA", "2026-12-24", 1, 5))
    c = cover(record, docs, market=m)
    assert c["status"] == SC.COVERED
    assert c["rows"] == [row("2026-12-15", 10.0, 1.0), row("2026-12-21", 1.0, 4.0), row("2026-12-23", 1.0, 2.0),
                         row("2026-12-24", 1.0, 5.0)]


ONE_TWO = ("ZZA", "2026-12-15", 1, 2)


@pytest.mark.parametrize("record, docs, market", [
    (rec(rows=[row("2026-12-15", 1, 2), row("2026-12-15", 1, 3)]), (), (ONE_TWO,)),
    (rec(rows=[row("2026-12-15", 1, 2)]), [day_doc("2026-12-15", [["ZZA", 2, 1]])], (ONE_TWO,)),
    (rec(rows=[row("2026-12-15", 2, 1)]), (), (ONE_TWO,)),                      # the record says another ratio
    (rec(rows=[row("2026-12-15", 1, 2)]), (), ()),                              # the market read does not list it
    (rec(rows=[row("2026-12-14", 1, 2)]), (), (ONE_TWO,)),                      # ... on that day
    (rec(status="failed", rows=[row("2026-12-15", 1, 2)]), (), ()),             # a failed lookup's rows still count
    (rec(rows=[row("2026-12-15", 1, 2)]), (), (("ZZA", "2026-12-15", 1, 1),)),  # listed as no change at all
    (None, (), (ONE_TWO, ("ZZA", "2026-12-15", 1, 3))),                         # the market read itself: two ratios
    (None, (), (ONE_TWO, ("ZZA", "2026-12-15", 1, 1))),
])
def test_NEGATIVE_sources_that_do_not_agree_are_unknown_for_that_name_only(record, docs, market):
    c = cover(record, docs, market=listed(*market))
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.CONFLICT and "2026-12-1" in c["text"]
    assert cover(None, docs, sym="ZZC", market=listed(*market))["status"] == SC.COVERED


@pytest.mark.parametrize("bad, blocks", [(row("2026-12-15", None, 2), True), (row(None, 1, 2), True), ("x", True),
                                         (row("2015-01-05", None, 2), False)])
def test_NEGATIVE_an_unreadable_row_on_file_blocks_unless_its_day_is_not_judged(bad, blocks):
    c = cover(rec(rows=[bad]), market=listed())
    assert c["status"] == (SC.UNKNOWN if blocks else SC.COVERED) and (c["reason"] == SC.MALFORMED) is blocks


def test_two_ratios_in_an_old_record_on_a_day_nobody_judges_do_not_matter():
    old = rec(rows=[row("2015-01-05", 1, 2), row("2015-01-05", 1, 3)])
    assert cover(old, market=listed())["status"] == SC.COVERED
    assert cover(rec(rows=[row("2026-06-01", 1, 2)]), market=listed())["status"] == SC.COVERED      # the file lacks it


@pytest.mark.parametrize("day", ["2025-12-16", "2026-06-01", "2026-12-11", "2026-12-23", "2026-12-24"])
@pytest.mark.parametrize("ratios", [(2, 3), (1, 2)])
def test_NEGATIVE_two_ratios_in_the_market_file_block_that_name_whatever_is_asked(day, ratios):
    """2026-12-26: the file contradicts itself, so the name fails closed: before, on and after the days asked about."""
    m = listed(*(("ZZA", day, 1, r) for r in ratios))
    for after, through in ((AFTER, D(2026, 12, 22)), (AFTER, THROUGH), (THROUGH, THROUGH), (D(2025, 12, 12), THROUGH)):
        c = cover(rec(), market=m, after=after, through=through)
        assert (c["status"], c["reason"]) == (SC.UNKNOWN, SC.CONFLICT) and day in c["text"]
    assert cover(rec(), sym="ZZC", market=m)["status"] == SC.COVERED        # nobody else
    assert cover(rec(), market=listed(("ZZA", day, 1, 2), ("ZZB", day, 1, 3)))["status"] == SC.COVERED


@pytest.mark.parametrize("sym,held", [("HUCK", "DOMO"), ("VSXY", "VSCO"), ("ZZ.B", "ZZ-B")])
def test_NEGATIVE_two_ratios_under_the_names_other_spelling_block_it_too(sym, held):
    m = listed((held, "2026-01-07", 1, 2), (held, "2026-01-07", 1, 3))
    assert cover(None, sym=sym, market=m)["reason"] == SC.CONFLICT


def _split_app(ratio, **kw):
    """APP unadjusted at TE.SPLIT_DAY; the split known only to a day doc."""
    f = TE._split_at(TE.real("APP"), TE.SPLIT_DAY, ratio)
    day = TE.SPLIT_DAY.isoformat() if isinstance(TE.SPLIT_DAY, date) else str(TE.SPLIT_DAY)[:10]
    days = SC.day_reads([day_doc(day, [["APP", 1, ratio]])])
    return f, TE.split_rows(days=days, market=listed(("APP", day, 1, ratio), **kw))


def test_a_split_only_the_day_doc_knows_blocks_the_unadjusted_price_as_split():
    f, rows = _split_app(2)
    r = E.judge("APP", f, dict(TE.clean(), splits=rows), TE.D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLIT]
    clean = E.judge("APP", TE.real("APP"), dict(TE.clean(), splits=rows), TE.D24)
    assert clean["status"] == E.ELIGIBLE                             # already adjusted: listed, nothing adjusted again


def test_NEGATIVE_a_known_split_still_blocks_as_split_when_the_rest_is_not_covered():
    f, rows = _split_app(2, lte="2026-12-21")
    assert E.judge("APP", f, dict(TE.clean(), splits=rows), TE.D24)["reasons"] == [E.SPLIT, E.SPLITS_NOT_READ]


# ═════════════════════════════════════════════ names the stores cannot match ═════════════════════════════════════
def test_NEGATIVE_a_name_that_trades_under_another_ticker_is_unmapped():
    c = cover(rec(), [day_doc(d) for d in DAYS], sym="SATS", market=listed())
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.UNMAPPED and "ECHO" in c["text"]


@pytest.mark.parametrize("sym", ["ZZ/A", "ZZ-PA", "ZZ.PRA", ""])
def test_NEGATIVE_a_spelling_the_stores_do_not_share_is_unmapped(sym):
    assert cover(rec(), sym=sym, market=listed())["reason"] == SC.UNMAPPED


def test_a_share_class_matches_in_either_spelling():
    docs = [day_doc("2026-12-24", [["ZZ-B", 1, 2]])]
    for s in ("ZZ.B", "ZZ-B"):
        c = cover(None, docs, sym=s, market=listed(("ZZ.B", "2026-12-24", 1, 2)))
        assert c["status"] == SC.COVERED and c["rows"] == [row("2026-12-24", 1.0, 2.0)]


@pytest.mark.parametrize("rows, status, got", [
    ((), SC.COVERED, []),
    ((("DOMO", "2026-09-22", 1, 2),), SC.COVERED, [row("2026-09-22", 1.0, 2.0)]),          # its former ticker
    ((("HUCK", "2026-09-22", 1, 7),), SC.COVERED, [row("2026-09-22", 1.0, 7.0)]),          # its own, before the rename
    ((("DOMO", "2026-09-25", 1, 2),), SC.COVERED, [row("2026-09-25", 1.0, 2.0)]),          # listed late under the old one
    ((("DOMO", "2026-09-22", 1, 2), ("HUCK", "2026-09-22", 1, 7)), SC.UNKNOWN, None),
])
def test_a_renamed_ticker_is_looked_for_under_both_names(rows, status, got):
    """HUCK was DOMO until 2026-09-24. Any split of either name in the window counts."""
    c = cover(None, sym="HUCK", after=D(2026, 9, 21), through=D(2026, 9, 25), market=listed(*rows))
    assert c["status"] == status and (got is None or c["rows"] == got)
    assert status == SC.COVERED or c["reason"] == SC.CONFLICT


@pytest.mark.parametrize("sym", ["VSXY", "VSCO"])
@pytest.mark.parametrize("listed_as", ["VSXY", "VSCO"])
def test_a_rename_the_house_knows_but_does_not_splice_is_looked_for_under_both_names(sym, listed_as):
    """VSCO became VSXY on 2026-06-02 and is kept out of RENAMES (his call). The ratio is INVENTED."""
    c = cover(None, sym=sym, after=D(2025, 12, 22), market=listed((listed_as, "2026-03-02", 1, 10)))
    assert c["status"] == SC.COVERED and c["rows"] == [row("2026-03-02", 1.0, 10.0)]
    assert cover(None, sym="ZZA", after=D(2025, 12, 22), market=listed((listed_as, "2026-03-02", 1, 10)))["rows"] == []


def test_the_known_renames_are_not_in_the_splice_map():
    from sepa import symbols
    assert SC.NOT_SPLICED == (("VSCO", "VSXY"),)
    assert all(s not in symbols.RENAMES and symbols.former_names(s) == [] for p in SC.NOT_SPLICED for s in p)


CLOSED = "2026-07-03"                                               # a weekday the market was closed


@pytest.mark.parametrize("record, docs, market, reason", [
    (None, (), (("ZZA", CLOSED, 1, 2), ("ZZA", CLOSED, 1, 9)), SC.CONFLICT),
    (None, (), (("ZZA", CLOSED, 1, 2), ("ZZA", CLOSED, 1, 1)), SC.CONFLICT),
    (rec(rows=[row(CLOSED, 1, 3)]), (), (("ZZA", CLOSED, 1, 2),), SC.CONFLICT),
    (rec(rows=[row(CLOSED, 1, 3)]), (), (), SC.CONFLICT),
    (None, [day_doc(CLOSED, [["ZZA", 1, 3]])], (), SC.CONFLICT),
    (rec(rows=[row(CLOSED, None, 5)]), (), (), SC.MALFORMED),
    (None, [day_doc(CLOSED, [["ZZA", None, 5]])], (), SC.MALFORMED)])
def test_NEGATIVE_a_row_dated_on_a_closed_day_inside_the_interval_still_counts(record, docs, market, reason):
    after = D(2026, 6, 26)
    assert D(2026, 7, 3) not in SC.needed_days(after, THROUGH)
    c = cover(record, docs, after=after, market=listed(*market))
    assert c["status"] == SC.UNKNOWN and c["reason"] == reason and CLOSED in c["text"]
    later = cover(record, docs, after=D(2026, 7, 3), market=listed(*market))                # that day is before the interval
    assert later["status"] == (SC.UNKNOWN if len(market) == 2 else SC.COVERED)              # the file's own two ratios stay


# ═════════════════════════════════════════════ the judge, the engine, the surfaces ═══════════════════════════════
def test_a_longer_gate_needs_its_splits_read_further_back():
    f, base = TE.real("APP"), TE.clean()
    rows = TE.split_rows(market=listed())                            # from 2025-12-16
    assert E.judge("APP", f, dict(base, splits=rows), TE.D24)["status"] == E.ELIGIBLE
    r = E.judge("APP", f, dict(base, splits=rows, window_bars=300), TE.D24)
    assert r["reasons"] == [E.SPLITS_NOT_READ] and r["checks"][E.SPLITS_NOT_READ]["reason"] == SC.STARTS_LATE


def _with(docs, sym, sub):
    for d in docs["si_share_basis"]:
        if d["_id"] == sym:
            d["splits"] = sub
    return docs


def test_NEGATIVE_with_no_market_read_every_old_record_is_blocked_on_the_page_the_tab_and_mcp(reviewed, flag,
                                                                                              egress_off, monkeypatch):
    flag(True)
    monkeypatch.delenv(MR.ENV)
    page, tab, mcp = R._three(monkeypatch, _with(R._records(S._docs()), "ZAA", DOT))
    zaa = S._held(page["rows"])["ZAA"]
    assert zaa["status"] == E.BLOCKED and zaa["reasons"] == [E.SPLITS_NOT_READ]
    assert "old split record: its reader is not known to be complete" in zaa["tags"]
    assert R._picks(page) == tab["picks"] == mcp["data"]["rows"] == []
    n = page["splits"]["not_covered"]
    assert set(n) == {SC.OLD_RECORD} and mcp["data"]["splits"]["not_covered"] == n
    assert L.DM_SPLITS_NOT_COVERED_NOTE.format(n=sum(n.values()), why=", ".join(
        f"{k} {v}" for k, v in sorted(n.items()))) in mcp["notes"]


def test_the_chart_maps_key_moves_with_the_evidence_and_with_the_session(flag, monkeypatch, put_market):  # noqa: F811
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
    put_market([("ZZA", "2026-06-01", 1, 2)])
    k4 = DMT.v2_key(now)
    assert k4 not in (k, k2, k3)
    monkeypatch.delenv(MR.ENV)
    assert DMT.v2_key(now) not in (k, k2, k3, k4)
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
