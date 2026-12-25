"""✂️ `drop10_tab.fetch_splits_strict` follows `next_url` (Dot review 2026-12-24, R2 split coverage).

The defect: a 200 answer with `results: []` and a `next_url` was returned as "no split at all" after ONE request. A list
is now returned only when every page answered; anything else RAISES, so no caller can read a part as the whole. The
host rule, the key stripping and the page cap are `short_interest.ssr_corp`'s own. All HTTP is mocked.
"""
from __future__ import annotations

import logging
from datetime import date, datetime

import pytest
import requests

from chart_maps import drop10_tab as D10
from sepa import split_coverage as COV
from short_interest import share_basis as SB
from short_interest import ssr_corp as SC
from tests import split_market_fixture as MF

KEY = "SECRETKEY123"
SPLITS = "https://api.massive.com/v3/reference/splits"
SINCE = "2024-01-01"


class Resp:
    def __init__(self, body, code=200):
        self.status_code, self._body = code, body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class Http:
    """Answers in order; an Exception entry is raised. Records every GET."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {}), timeout))
        if not self.answers:
            raise AssertionError("one GET too many")
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, Resp) else Resp(a)


def raw(day, frm, to):
    return {"execution_date": day, "split_from": frm, "split_to": to, "ticker": "AAA", "id": "%s-%s-%s" % (day, frm, to)}


def row(day, frm, to):
    return {"execution_date": day, "split_from": float(frm), "split_to": float(to)}


def cur(c, extra=""):
    return "%s?cursor=%s%s" % (SPLITS, c, extra)


@pytest.fixture
def http(monkeypatch):
    import massive_keys
    from sepa import prices
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: KEY)

    def use(*answers):
        h = Http(*answers)
        monkeypatch.setattr(prices, "_http", lambda: h)
        return h
    return use


def chain(x):
    """The text of an exception and of everything it still holds behind it."""
    seen = []
    while x is not None:
        seen.append(repr(x) + str(x))
        x = x.__cause__ or x.__context__
    return "".join(seen)


def fetch():
    return D10.fetch_splits_strict("AAA", SINCE)


# ── the reported defect
def test_an_empty_first_page_with_a_next_url_is_not_no_split(http):
    h = http({"results": [], "next_url": cur("p2")}, {"results": [raw("2026-12-22", 10, 1)]})
    assert fetch() == [row("2026-12-22", 10, 1)]
    assert len(h.calls) == 2


def test_an_empty_first_page_whose_next_page_fails_raises_never_empty(http):
    http({"results": [], "next_url": cur("p2")}, Resp({}, 503))
    with pytest.raises(RuntimeError, match="503"):
        fetch()


# ── one page: exactly the read every caller had
@pytest.mark.parametrize("tail", [{}, {"next_url": None}, {"next_url": ""}])
def test_one_page_is_one_request_with_the_same_params_and_shape(http, tail):
    h = http(dict({"results": [raw("2025-01-02", 1, 4), raw("2025-06-02", 10, 1)]}, **tail))
    assert fetch() == [row("2025-01-02", 1, 4), row("2025-06-02", 10, 1)]
    assert h.calls == [(SPLITS, {"ticker": "AAA", "execution_date.gte": SINCE, "order": "asc",
                                 "limit": 50, "apiKey": KEY}, 15)]
    assert D10.SPLITS_PAGE_LIMIT == 50


def test_a_genuine_full_empty_answer_is_an_empty_list(http):
    h = http({"results": []})
    assert fetch() == [] and len(h.calls) == 1


def test_a_repeat_inside_one_page_is_served_as_before(http):
    http({"results": [raw("2025-01-02", 1, 4), raw("2025-01-02", 1, 4)]})
    assert fetch() == [row("2025-01-02", 1, 4)] * 2


# ── several pages
def test_forward_and_reverse_splits_across_pages_keep_their_order(http):
    h = http({"results": [raw("2024-02-01", 1, 4), raw("2024-09-03", 20, 1)], "next_url": cur("p2")},
             {"results": [raw("2025-03-03", 1, 2)], "next_url": cur("p3")},
             {"results": [raw("2026-12-22", 10, 1)]})
    assert fetch() == [row("2024-02-01", 1, 4), row("2024-09-03", 20, 1), row("2025-03-03", 1, 2),
                       row("2026-12-22", 10, 1)]
    assert [c[0] for c in h.calls] == [SPLITS, cur("p2"), cur("p3")]


def test_a_split_served_again_on_a_later_page_is_listed_once(http):
    http({"results": [raw("2024-02-01", 1, 4), raw("2024-09-03", 20, 1)], "next_url": cur("p2")},
         {"results": [raw("2024-09-03", 20, 1), raw("2025-03-03", 1, 2)]})
    assert fetch() == [row("2024-02-01", 1, 4), row("2024-09-03", 20, 1), row("2025-03-03", 1, 2)]


def test_two_different_ratios_on_one_day_are_both_kept(http):
    http({"results": [raw("2024-09-03", 20, 1)], "next_url": cur("p2")}, {"results": [raw("2024-09-03", 1, 20)]})
    assert fetch() == [row("2024-09-03", 20, 1), row("2024-09-03", 1, 20)]


def test_the_key_is_stripped_from_the_next_url_and_sent_as_a_param(http):
    h = http({"results": [], "next_url": cur("p2", "&apiKey=OTHER")}, {"results": []})
    assert fetch() == []
    assert h.calls[1] == (cur("p2"), {"apiKey": KEY}, 15)


def test_the_page_cap_itself_is_readable(http):
    n = SC.CA_MAX_PAGES
    pages = [{"results": [raw("2024-01-%02d" % (i + 1), 1, 2)], "next_url": cur(i)} for i in range(n - 1)]
    h = http(*pages, {"results": [raw("2024-01-%02d" % n, 1, 2)]})
    assert len(fetch()) == n and len(h.calls) == n


# ── NEGATIVE: never a part, never an empty list
def test_the_page_cap_reached_with_more_to_read_raises(http):
    h = http(*[{"results": [raw("2024-01-%02d" % (i + 1), 1, 2)], "next_url": cur(i)} for i in range(SC.CA_MAX_PAGES)])
    with pytest.raises(RuntimeError, match="truncated"):
        fetch()
    assert len(h.calls) == SC.CA_MAX_PAGES


@pytest.mark.parametrize("bad", [
    "https://evil.test/v3/reference/splits?cursor=p2",
    "https://api.massive.com.evil.test/v3/reference/splits?cursor=p2",
    "https://api.massive.com@evil.test/v3/reference/splits?cursor=p2",
    "http://api.massive.com/v3/reference/splits?cursor=p2",
    "/v3/reference/splits?cursor=p2", 7, False, {"cursor": "p2"}, ["x"]])
def test_a_bad_next_url_raises_and_is_never_called(http, bad):
    h = http({"results": [raw("2025-01-02", 1, 4)], "next_url": bad}, {"results": []})
    with pytest.raises(RuntimeError, match="next_url"):
        fetch()
    assert len(h.calls) == 1


@pytest.mark.parametrize("again", [cur("p2"), cur("p2", "&apiKey=OTHER"), SPLITS])
def test_a_repeated_cursor_raises(http, again):
    h = http({"results": [raw("2025-01-02", 1, 4)], "next_url": cur("p2")},
             {"results": [], "next_url": again}, {"results": []})
    with pytest.raises(RuntimeError, match="repeated"):
        fetch()
    assert len(h.calls) == 2


BAD_BODIES = [None, [], "x", {}, {"results": None}, {"results": {}}, {"results": "x"}, {"results": ["x"]},
              {"results": [None]}, ValueError("not json " + KEY)]


@pytest.mark.parametrize("body", BAD_BODIES)
@pytest.mark.parametrize("page", [1, 2])
def test_a_malformed_page_raises_on_the_first_page_and_on_a_later_one(http, body, page):
    first = [{"results": [raw("2025-01-02", 1, 4)], "next_url": cur("p2")}] if page == 2 else []
    http(*first, Resp(body))
    with pytest.raises(RuntimeError, match="malformed") as e:
        fetch()
    assert KEY not in chain(e.value)


@pytest.mark.parametrize("code", [401, 403, 429, 500, 503])
def test_a_later_page_with_a_bad_status_raises(http, code):
    http({"results": [raw("2025-01-02", 1, 4)], "next_url": cur("p2")}, Resp({"results": []}, code))
    with pytest.raises(RuntimeError, match=str(code)):
        fetch()


# ── the key never leaves in an exception
@pytest.mark.parametrize("page", [1, 2])
@pytest.mark.parametrize("kind", [requests.Timeout, requests.ConnectionError])
def test_a_transport_error_keeps_its_type_and_drops_the_key(http, caplog, page, kind):
    first = [{"results": [], "next_url": cur("p2")}] if page == 2 else []
    http(*first, kind("GET %s?apiKey=%s refused" % (SPLITS, KEY)))
    with caplog.at_level(logging.DEBUG), pytest.raises(kind) as e:
        fetch()
    assert KEY not in chain(e.value) and KEY not in caplog.text


def test_a_transport_error_that_cannot_be_rebuilt_still_raises_without_the_key(http):
    http(UnicodeDecodeError("utf-8", KEY.encode(), 0, 1, KEY))
    with pytest.raises(RuntimeError, match="UnicodeDecodeError") as e:
        fetch()
    assert KEY not in str(e.value) and e.value.__context__ is None


# ── the readers downstream
def test_the_stored_split_read_is_failed_not_ok_when_a_later_page_fails(http):
    http({"results": [], "next_url": cur("p2")}, requests.Timeout("t"))
    assert SB.fetch_splits("AAA", SINCE) == {"status": "failed", "error": "Timeout"}


def test_the_stored_split_read_holds_the_rows_of_every_page(http):
    http({"results": [], "next_url": cur("p2")}, {"results": [raw("2026-12-22", 10, 1)]})
    assert SB.fetch_splits("AAA", SINCE) == {
        "status": "ok", "rows": [{"execution_date": "2026-12-22", "split_from": 10, "split_to": 1}]}


def test_the_down_10_tab_counts_an_incomplete_read_as_unchecked(http):
    http({"results": [], "next_url": cur("p2")}, Resp({}, 500))
    with D10._lock:
        D10._splits_memo.pop(("AAA", SINCE), None)
    try:
        assert D10._splits_for(["AAA"], SINCE) == {"AAA": None}
    finally:
        with D10._lock:
            D10._splits_memo.pop(("AAA", SINCE), None)


# ── the gaps those stored reads still have (review 2026-12-25), and why they no longer matter to the judge: a stored
#    record or day doc proves nothing (`sepa.split_coverage`), only the market-wide read does. These six were strict
#    expected failures; they pass now, each against the record the REAL writer stores.
READ_AT = "2026-12-24T21:30:00Z"
UNREADABLE = [
    pytest.param({"ticker": "AAA", "execution_date": "2026-06-01"}, id="no-ratio"),
    pytest.param({"ticker": "AAA", "split_from": 10, "split_to": 1}, id="no-date"),
    pytest.param({"ticker": "AAA", "execution_date": "06/01/2026", "split_from": 10, "split_to": 1}, id="bad-date"),
    pytest.param({"ticker": "AAA", "execution_date": "2026-06-01", "split_from": 0, "split_to": 0}, id="zero-ratio")]


def judged(sub, market=COV.NONE_ON_FILE):
    return COV.cover(COV.Evidence("AAA", sub, {}, market), date(2025, 12, 24), date(2026, 12, 24))


def test_a_readable_split_is_on_the_record_the_judge_reads(http):
    http({"results": [raw("2026-06-01", 10, 1)]})
    sub = SB._splits_sub("AAA", None, SINCE, READ_AT)
    rows = [{"execution_date": "2026-06-01", "split_from": 10.0, "split_to": 1.0}]
    old, whole = judged(sub), judged(sub, MF.market((("AAA", "2026-06-01", 10, 1),)))
    assert old["status"] == COV.UNKNOWN and old["rows"] == rows             # no proof, but it still counts against AAA
    assert whole["status"] == COV.COVERED and whole["rows"] == rows
    assert judged(sub, MF.market())["reason"] == COV.CONFLICT


@pytest.mark.parametrize("bad", UNREADABLE)
def test_a_split_row_that_cannot_be_read_is_never_covered(http, bad):
    http({"results": [bad]})
    assert judged(SB._splits_sub("AAA", None, SINCE, READ_AT))["status"] == COV.UNKNOWN


def test_a_day_doc_that_lost_a_tickerless_split_does_not_prove_its_day():
    class Coll(dict):
        def find_one(self, q):
            return self.get(q["_id"])

        def replace_one(self, q, doc, upsert=False):
            self[q["_id"]] = doc

    class ByDay:
        def get(self, url, **kw):
            return Resp({"results": [{"execution_date": "2026-12-21", "split_from": 10, "split_to": 1}]
                         if url == SPLITS else []})

    coll, day = Coll(), date(2026, 12, 21)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(SC, "_key", lambda: KEY)
        ran = SC.refresh_due(coll, [day], datetime(2026, 12, 21, 17, 0, tzinfo=COV.ET), http=ByDay())
    if ran["results"] != {"2026-12-21": "found"}:
        raise RuntimeError("the day was not read: %r" % ran)            # not what is tested here
    days = COV.day_reads([coll["corp|2026-12-21"]])
    got = COV.cover(COV.Evidence("AAA", None, days), date(2026, 12, 18), day)
    assert got["status"] == COV.UNKNOWN and got["reason"] == COV.OLD_DAY_READS and got["intervals"] == []


def old_one_page_reader(sym, since):
    """The reader before 2026-12-25, reduced to its defect: page one's rows, `next_url` ignored."""
    from sepa import prices
    return list(prices._http().get(SPLITS, params={}).json()["results"])


def test_the_old_reader_and_a_genuine_empty_answer_leave_the_same_record(http):
    """Why no rule on the stored fields alone can tell them apart, so none of these records is ever proof."""
    http({"results": [], "next_url": cur("p2")})
    old = SB._splits_sub("AAA", None, SINCE, READ_AT, old_one_page_reader)
    http({"results": []})
    assert old == SB._splits_sub("AAA", None, SINCE, READ_AT)


def test_a_record_of_the_old_one_page_reader_is_never_covered(http):
    http({"results": [], "next_url": cur("p2")})
    assert judged(SB._splits_sub("AAA", None, SINCE, READ_AT, old_one_page_reader))["status"] == COV.UNKNOWN


def test_the_switches_that_would_use_this_coverage_are_off():
    from sepa.antonacci import constants as C
    assert (C.DM_V2_ON, C.ANTONACCI_ON, C.ANTONACCI_STORE_ON) == (False, False, False)
