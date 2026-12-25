"""The one market-wide splits read (Dot + Ajay, 2026-12-25, package S): the only thing that proves a day was read.

  reader     raw pages on disk before anything is judged; approved range, 5 requests, no retry, once
  validator  one bad row, page, date, link or count refuses the WHOLE read, every bad row named
  loader     judges the file again; one changed byte, another version or half a file = no proof, with a reason
  checker    a second, independent recount (standard library only) agrees with the file, and catches what is wrong
NEGATIVE cases are mandatory (Rule #6). Every ticker and ratio is INVENTED; no request leaves these tests.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import logging
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
import requests

from sepa import dual_momentum as DM
from sepa import split_coverage as SC
from sepa import split_market_read as MR
from tests import split_market_fixture as MF
from tests.split_market_fixture import Http, Resp, cur, ok, paged, raw

BACKEND = Path(__file__).resolve().parents[1]
ROWS = [raw("ZZA", "2025-12-16", 1, 4), raw("ZZB", "2026-02-02", 20, 1), raw("ZZ.C", "2026-02-02", 1, 1.5),
        raw("ZZD", "2026-12-24", 7, 3)]
GOOD = paged(ROWS[:2], ROWS[2:])


def script(name):
    spec = importlib.util.spec_from_file_location(name + "_script", BACKEND / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def refused(tmp_path, *answers, **kw):
    """The refusal of a read over `answers`. Nothing may be left that could count as proof."""
    out = MF.folder(tmp_path, *answers, **kw)
    with pytest.raises(MR.Refused) as e:
        MR.validate(out)
    assert not (out / MR.ARTIFACT).exists() and not MR.load(out / MR.ARTIFACT).ok
    return str(e.value)


def judged(market, sym="ZZQ", through=date(2026, 12, 24)):
    return SC.cover(SC.Evidence(sym, None, {}, market), date(2025, 12, 22), through)


# ═════════════════════════════════════════════ a good read ═══════════════════════════════════════════════════════
def test_a_complete_read_makes_one_file_that_proves_its_days(tmp_path):
    http = Http(*GOOD)
    out = MF.folder(tmp_path, http=http)
    doc, state = MR.validate(out)
    assert state == "written" and doc["complete"] is True and doc["n_rows"] == 4
    assert [(p["n"], p["status"], p["rows"], p["request_id"], p["had_next"]) for p in doc["pages"]] == \
        [(1, 200, 2, "req1", True), (2, 200, 2, "req2", False)]
    assert doc["rows"][2] == ["ZZ.C", "2026-02-02", 1, 1.5]                  # as served, in the order served
    assert doc["query"] == {"path": "/v3/reference/splits", "execution_date.gte": "2025-12-16",
                            "execution_date.lte": "2026-12-24", "order": "asc", "sort": "execution_date", "limit": 1000}
    m = MR.load(out / MR.ARTIFACT)
    assert m.ok and (m.gte, m.through, m.sha) == (date(2025, 12, 16), date(2026, 12, 24), doc["content_sha256"])
    assert m.rows["ZZ-C"] == ((date(2026, 2, 2), 1.0, 1.5),) and m.conflicts == {}
    assert judged(m)["status"] == SC.COVERED and judged(m)["rows"] == []     # none for the name
    for s, (fr, to) in (("ZZB", (20.0, 1.0)), ("ZZD", (7.0, 3.0))):          # reverse and forward
        c = judged(m, s)
        assert c["status"] == SC.COVERED and [(r["split_from"], r["split_to"]) for r in c["rows"]] == [(fr, to)]
    assert judged(m, through=date(2026, 12, 28))["reason"] == SC.NOT_READ_SINCE
    assert sorted(p.name for p in out.iterdir()) == ["raw", MR.ARTIFACT]     # no temporary file left


def test_the_requests_are_the_one_approved_question(tmp_path):
    http = Http(*GOOD)
    MF.folder(tmp_path, http=http)
    assert http.calls == [
        (MF.URL, {"execution_date.gte": "2025-12-16", "execution_date.lte": "2026-12-24", "order": "asc",
                  "sort": "execution_date", "limit": 1000, "apiKey": MF.KEY}, 15, False),
        (cur("p2"), {"apiKey": MF.KEY}, 15, False)]
    assert (MR.PAGE_LIMIT, MR.MAX_REQUESTS) == (1000, 5)
    assert (MR.APPROVED_GTE, MR.APPROVED_LTE) == (date(2025, 12, 16), date(2026, 12, 24))


def test_empty_pages_that_lead_on_are_followed_to_the_end(tmp_path):
    out = MF.folder(tmp_path, *paged([], ROWS, []))
    assert [p["rows"] for p in MR.validate(out)[0]["pages"]] == [0, 4, 0]


def test_five_pages_is_the_cap_itself_and_reads(tmp_path):
    out = MF.folder(tmp_path, *paged(*[[r] for r in ROWS], []))
    assert len(MR.validate(out)[0]["pages"]) == 5


def test_two_ratios_for_one_name_and_day_make_that_name_unknown_and_nobody_else(tmp_path):
    out = MF.folder(tmp_path, *paged(ROWS + [raw("ZZD", "2026-12-24", 1, 9)]))
    MR.validate(out)
    m = MR.load(out / MR.ARTIFACT)
    assert m.conflicts == {"ZZD": (date(2026, 12, 24),)}
    assert judged(m, "ZZD")["reason"] == SC.CONFLICT and judged(m, "ZZB")["status"] == SC.COVERED


def test_a_class_share_served_with_a_slash_reaches_its_name(tmp_path):
    m = MR.load(MF.artifact(tmp_path, [("ZZH/B", "2026-03-02", 1, 10)]))
    for s in ("ZZH.B", "ZZH-B"):
        assert [r["split_to"] for r in judged(m, s)["rows"]] == [10.0]


# ═════════════════════════════════════════════ the validator refuses ═════════════════════════════════════════════
def test_NEGATIVE_an_empty_first_page_whose_next_page_fails_is_no_read(tmp_path):
    first = ok([], next_url=cur("p2"))
    assert "HTTP 503" in refused(tmp_path, first, Resp({}, 503))


@pytest.mark.parametrize("last", [Resp(ok(ROWS[2:]), 429), Resp(ok(ROWS[2:]), 301), Resp(b"<html>"),
                                  Resp(b""), Resp({"status": "OK"}), Resp({"status": "OK", "results": None}),
                                  Resp({"status": "OK", "results": {}}), Resp(ok(["x"])), Resp(ok(ROWS[2:] + [None])),
                                  Resp([1]),
                                  requests.Timeout("t"), requests.ConnectionError("c")])
@pytest.mark.parametrize("page", [1, 2])
def test_NEGATIVE_a_page_that_fails_refuses_the_whole_read_and_is_not_asked_again(tmp_path, last, page):
    http = Http(*([GOOD[0]] if page == 2 else []), last)
    assert f"page {page}" in refused(tmp_path, http=http)
    assert len(http.calls) == page


BAD_ROWS = {
    "no ticker": [{"ticker": None}, {"ticker": ""}, {"ticker": "  "}, {"ticker": 7}, {"ticker": ["ZZX"]}],
    "a ticker that is not one": [{"ticker": t} for t in ("ZZHID\u200b", "ZZ HID", "ZZHID\x00", "$ZZHID", "ZZHID/", "/ZZHID",
                                                         "\uff3aZHID", " ZZHID", "ZZHID\n", "ZZ..A", ".", "ZZ_A")],
    "no real date": [{"execution_date": x} for x in (None, "", "2026-02-30", "02/02/2026", "20260202", 20260202,
                                                     "2026-02-02T00:00:00", " 2026-02-02", "2026-2-2")],
    "date outside the range": [{"execution_date": "2025-12-15"}, {"execution_date": "2026-12-25"}],
    "no usable ratio": [dict([(k, v)]) for k in ("split_from", "split_to")
                        for v in (None, 0, -1, True, False, "", "x", "10", float("nan"), float("inf"), [1], 10 ** 400)],
}


@pytest.mark.parametrize("why, change", [(k, c) for k, v in BAD_ROWS.items() for c in v])
@pytest.mark.parametrize("missing", [False, True])
def test_NEGATIVE_one_bad_row_refuses_the_whole_read_and_is_named(tmp_path, why, change, missing):
    bad = dict(raw("ZZX", "2026-02-02", 1, 2), **change)
    if missing:                                                              # the field is not there at all
        for k in change:
            bad.pop(k)
        why = {"date outside the range": "no real date", "a ticker that is not one": "no ticker"}.get(why, why)
    msg = refused(tmp_path, *paged(ROWS[:2], [bad] + ROWS[2:]))
    assert msg == f"page 2 row 1: {why}"


def test_NEGATIVE_zero_for_zero_and_every_bad_row_is_listed(tmp_path):
    msg = refused(tmp_path, *paged([{}, raw("ZZA", "2026-01-05", 0, 0)], [raw("", "2026-01-06", 1, 2)]))
    assert msg == ("page 1 row 1: no ticker, no real date, no usable ratio; page 1 row 2: no usable ratio; "
                   "page 2 row 1: no ticker")


@pytest.mark.parametrize("pages", [(ROWS[:2], ROWS[1:]), (ROWS[:2] + ROWS[1:2], ROWS[2:]), (ROWS, ROWS)])
def test_NEGATIVE_a_row_served_twice_means_the_paging_is_suspect(tmp_path, pages):
    assert "the same row as page 1 row" in refused(tmp_path, *paged(*pages))


def test_NEGATIVE_dates_out_of_the_asked_order(tmp_path):
    assert refused(tmp_path, *paged(ROWS[2:], ROWS[:1])) == "page 2 row 1: date out of order"


def test_NEGATIVE_no_split_at_all_in_the_whole_range(tmp_path):
    assert "no split at all" in refused(tmp_path, ok([]))


HOST = "https://api.massive.com"
BAD_LINKS = [
    HOST + "/v2/aggs/ticker/SPY/range/1/day/2025-01-01/2025-12-31?cursor=x",                       # Dot's two
    MF.URL + "?execution_date.gte=2015-01-01&cursor=x",
    "https://evil.test/v3/reference/splits?cursor=x", HOST + ".evil.test/v3/reference/splits?cursor=x",
    HOST + "@evil.test/v3/reference/splits?cursor=x", "https://u:p@api.massive.com/v3/reference/splits?cursor=x",
    HOST + ":443/v3/reference/splits?cursor=x", "http://api.massive.com/v3/reference/splits?cursor=x",
    "HTTPS://api.massive.com/v3/reference/splits?cursor=x", "https://API.massive.com/v3/reference/splits?cursor=x",
    "/v3/reference/splits?cursor=x", "//api.massive.com/v3/reference/splits?cursor=x",
    MF.URL + "/?cursor=x", MF.URL + ";a=b?cursor=x", MF.URL + "/../dividends?cursor=x", MF.URL + "%2F?cursor=x",
    HOST + "/v3/reference/%73plits?cursor=x", HOST + "/v3/./reference/splits?cursor=x", HOST + "//v3/reference/splits?cursor=x",
    MF.URL + "\\x?cursor=x", MF.URL + "?cursor=x#f", MF.URL + "#f?cursor=x", MF.URL + "?cursor=x#",
    HOST + "/v3/reference/spl1ts?cursor=x", HOST + "/v2/reference/splits?cursor=x",                 # as long as ours
    MF.URL, MF.URL + "?", MF.URL + "?limit=1000", MF.URL + "?cursor", MF.URL + "?cursor=", MF.URL + "?apiKey=K",
    MF.URL + "?cursor=x&cursor=y", MF.URL + "?cursor=x&cursor=x", MF.URL + "?Cursor=x", MF.URL + "?%63ursor=x",
    MF.URL + "?cursor=x&", MF.URL + "?&cursor=x", MF.URL + "?cursor=x;limit=1",
    *(MF.URL + f"?cursor=x&{p}" for p in ("limit=1", "order=desc", "sort=ticker", "ticker=ZZB", "a=", "execution_date=2026-01-02",
                                          "execution_date.lte=2026-12-31", "ticker.gt=ZZB")),
    *(MF.URL + f"?cursor=x{c}y" for c in ("\n", "\r", "\t", " ", "\x00", "\x7f", "\\", "\u200b", "\xe9", "%", "%zz", "%0A", "%00",
                                         "%20", "%C2%A0")), " " + cur("x"), cur("x") + "\n",
    # a link that carries a key as well: taking the key out must not make a bad link a good one
    *(MF.URL + q for q in ("?cursor=x&apiKey=K&apiKey=K", "?cursor=x&apiKey=", "?cursor=x&apikey=K", "?cursor=x&apiKey=K#f",
                           "?cursor=x&apiKey=K\n", "?%63ursor=x&apiKey=K", "?cursor=x\ny&apiKey=K", "?cursor=x&limit=1&apiKey=K",
                           "?cursor=&apiKey=K", "?cursor=x&&apiKey=K")),
    HOST + "/v3/reference/dividends?cursor=x&apiKey=K", "", 7, False, True, {"cursor": "x"}, [cur("x")]]


@pytest.mark.parametrize("nxt", BAD_LINKS, ids=ascii)
def test_NEGATIVE_a_link_that_is_not_one_cursor_of_the_one_question_gets_no_second_request(tmp_path, nxt):
    http = Http(ok(ROWS, next_url=nxt), ok([]))
    assert "page 1: a next_url" in refused(tmp_path, http=http)
    assert len(http.calls) == 1 and http.calls[0][0] == MF.URL
    assert json.loads((tmp_path / "read" / "raw" / "page_1.json").read_bytes())["results"] == ROWS       # kept


@pytest.mark.parametrize("cursor", ["YXA9MTIz", "YXA9%3D%3D", "YXA9==", "a-b_c.~", "a+b/c"])
@pytest.mark.parametrize("extra", ["", "&apiKey=K"])
def test_the_request_is_rebuilt_from_the_one_address_and_the_cursor_as_served(tmp_path, cursor, extra):
    http = Http(ok(ROWS[:2], next_url=cur(cursor, extra)), ok(ROWS[2:]))
    out = MF.folder(tmp_path, http=http)
    MR.validate(out)
    assert http.calls[1][:2] == (f"{MR.URL}?cursor={cursor}", {"apiKey": MF.KEY}) and _check(out)[0] == 0


@pytest.mark.parametrize("again", [cur("p2"), cur("p2", "&apiKey=OTHER"), cur("p%32")])
def test_NEGATIVE_a_repeated_cursor(tmp_path, again):
    http = Http(GOOD[0], ok(ROWS[2:], next_url=again))
    assert "repeated cursor" in refused(tmp_path, http=http) and len(http.calls) == 2


@pytest.mark.parametrize("day, why", [("2015-01-05", "date outside the range"), ("2026-12-28", "date outside the range"),
                                      ("2026-01-02", "date out of order")])
def test_NEGATIVE_a_good_cursor_that_leaves_the_question_is_caught_by_its_rows(tmp_path, day, why):
    assert refused(tmp_path, *paged(ROWS[:3], [raw("ZZX", day, 1, 2)])) == f"page 2 row 1: {why}"


BAD_BODIES = [({"status": s}, "not marked OK") for s in (None, "", "ERROR", "DELAYED", "ok", "OK ", True, ["OK"])] + \
    [({k: v}, "error or a message") for k, v in (("error", "partial"), ("error", None), ("message", "cut short"),
                                                 ("Error", "x"), ("errors", []))] + \
    [({k: v}, "not its number of rows") for k in ("count", "resultsCount", "queryCount", "total_count")
     for v in (999, 0, "2", 2.0, None, True)]


@pytest.mark.parametrize("extra, why", BAD_BODIES)
@pytest.mark.parametrize("page", [1, 2])
def test_NEGATIVE_a_page_that_says_it_failed_or_was_cut_short_ends_the_read(tmp_path, extra, why, page):
    pages = paged(ROWS[:2], ROWS[2:], [])
    pages[page - 1].update(extra)
    http = Http(*pages)
    msg = refused(tmp_path, http=http)
    assert f"page {page}: " in msg and why in msg and len(http.calls) == page


def test_NEGATIVE_a_page_with_no_status_ends_the_read(tmp_path):
    assert "page 1: not marked OK" in refused(tmp_path, {"results": ROWS})


def test_a_page_that_counts_its_own_rows_reads(tmp_path):
    out = MF.folder(tmp_path, *[dict(p, count=2, resultsCount=2, queryCount=2) for p in GOOD])
    assert MR.validate(out)[0]["n_rows"] == 4 and _check(out)[0] == 0


@pytest.mark.parametrize("body", ['{"status":"OK","results":%s,"next_url":"%s","next_url":null}',
                                  '{"status":"OK","results":%s,"next_url":"%s&apiKey=K","next_url":null}',
                                  '{"status":"OK","results":[],"results":%s,"x":"%s"}',
                                  '{"status":"ERROR","status":"OK","results":%s,"x":"%s"}'])
def test_NEGATIVE_a_name_given_twice_is_never_read_as_its_last_value(tmp_path, body):
    http = Http(Resp((body % (json.dumps(ROWS), cur("p2"))).encode()), ok([]))
    assert "given twice" in refused(tmp_path, http=http) and len(http.calls) == 1
    assert b"apiKey" not in _every_file(tmp_path)


def test_NEGATIVE_a_field_given_twice_in_a_row(tmp_path):
    body = json.dumps(ok(ROWS)).replace('"ticker": "ZZA"', '"ticker": "ZZHID", "ticker": "ZZA"')
    assert "given twice" in refused(tmp_path, Resp(body.encode()))


def test_NEGATIVE_more_pages_than_the_cap(tmp_path):
    http = Http(*[ok([], next_url=cur(i)) for i in range(9)])
    assert "more pages than the cap of 5 requests" in refused(tmp_path, http=http) and len(http.calls) == 5


def _edit(path, change):
    doc = json.loads(path.read_bytes())
    change(doc)
    path.write_bytes(MR.dump(doc))


@pytest.mark.parametrize("name, change, why", [
    ("read.json", lambda d: d.update(finished_at=None), "started and finished"),              # killed half way
    ("read.json", lambda d: d.update(started_at="2026-12-25T10:00:00"), "started and finished"),
    ("read.json", lambda d: d.update(started_at=MF.END, finished_at=MF.START), "started and finished"),
    ("read.json", lambda d: d.update(reader_version=1), "another version"),
    ("read.json", lambda d: d.update(requests=1), "not the pages the log counts"),
    ("read.json", lambda d: d.update(requests=0), "number of requests"),
    ("read.json", lambda d: d["query"].update(limit=50), "not the one this reader asks"),
    ("read.json", lambda d: d["query"].update({"execution_date.gte": "2025-12-15"}), "wider than the approved"),
    ("read.json", lambda d: d["query"].update(ticker="ZZA"), "not the one this reader asks"),
    ("page_2.meta.json", lambda d: d.update(status=500), "HTTP 500"),
    ("page_2.meta.json", lambda d: d.update(url=cur("p9")), "not the page the one before it points to"),
    ("page_2.meta.json", lambda d: d.update(n=1), "not its own"),
    ("page_1.json", lambda d: d["results"].pop(), "not the one that was saved"),
])
def test_NEGATIVE_raw_files_that_do_not_fit_together(tmp_path, name, change, why):
    out = MF.folder(tmp_path, *GOOD)
    _edit(out / "raw" / name, change)
    with pytest.raises(MR.Refused, match=why):
        MR.validate(out)


@pytest.mark.parametrize("name", ["read.json", "page_1.json", "page_2.meta.json"])
def test_NEGATIVE_a_missing_or_an_extra_raw_file(tmp_path, name):
    out = MF.folder(tmp_path, *GOOD)
    (out / "raw" / "page_3.json").write_text("{}")
    with pytest.raises(MR.Refused):
        MR.validate(out)
    (out / "raw" / "page_3.json").unlink()
    (out / "raw" / name).unlink()
    with pytest.raises(MR.Refused):
        MR.validate(out)


def _hide(out, requests):
    """A log that no longer says why the read stopped: the pages themselves must still refuse."""
    _edit(out / "raw" / "read.json", lambda d: d.update(stopped=None, requests=requests))


def test_NEGATIVE_the_pages_refuse_even_when_the_log_hides_why_it_stopped(tmp_path):
    out = MF.folder(tmp_path / "a", *GOOD)
    for x in ("json", "meta.json"):
        (out / "raw" / f"page_2.{x}").unlink()
    _hide(out, 1)
    with pytest.raises(MR.Refused, match="not complete: the last page read still points to another page"):
        MR.build_from_raw(out)
    out = MF.folder(tmp_path / "b", GOOD[0], ok(ROWS[2:3], next_url=cur("p2")))
    meta = json.loads((out / "raw" / "page_2.meta.json").read_bytes())
    (out / "raw" / "page_3.json").write_bytes((out / "raw" / "page_2.json").read_bytes())
    (out / "raw" / "page_3.meta.json").write_bytes(MR.dump(dict(meta, n=3)))
    _hide(out, 3)
    with pytest.raises(MR.Refused, match="page 3: a repeated cursor"):
        MR.build_from_raw(out)
    out = MF.folder(tmp_path / "c", *GOOD)
    meta = json.loads((out / "raw" / "page_2.meta.json").read_bytes())
    (out / "raw" / "page_3.json").write_bytes((out / "raw" / "page_2.json").read_bytes())
    (out / "raw" / "page_3.meta.json").write_bytes(MR.dump(dict(meta, n=3)))
    _hide(out, 3)
    with pytest.raises(MR.Refused, match="page 3: the page before it was the last one"):
        MR.build_from_raw(out)


# ═════════════════════════════════════════════ raw first, once, bounded ══════════════════════════════════════════
def test_a_refused_read_keeps_its_raw_pages_and_is_judged_again_offline(tmp_path):
    out = MF.folder(tmp_path, *paged(ROWS[:2], [dict(ROWS[2], ticker="")]))
    before = {p.name: p.read_bytes() for p in (out / "raw").iterdir()}
    for _ in range(2):
        with pytest.raises(MR.Refused, match="page 2 row 1: no ticker"):
            MR.validate(out)
    assert {p.name: p.read_bytes() for p in (out / "raw").iterdir()} == before and len(before) == 5
    assert json.loads(before["page_2.json"])["results"][0]["ticker"] == ""


def test_a_finished_file_is_never_replaced_only_compared(tmp_path):
    out = MF.folder(tmp_path, *GOOD)
    doc, _ = MR.validate(out)
    held = (out / MR.ARTIFACT).read_bytes()
    assert MR.validate(out)[1] == "same"
    with pytest.raises(MR.Refused, match="already there"):
        MR.write_artifact(out, doc)
    (out / MR.ARTIFACT).write_bytes(held.replace(b"ZZA", b"ZZX"))
    with pytest.raises(MR.Refused, match="not what its raw pages give"):
        MR.validate(out)


def test_NEGATIVE_a_write_that_fails_leaves_no_finished_file(tmp_path, monkeypatch):
    out = MF.folder(tmp_path, *GOOD)
    doc = MR.build_from_raw(out)

    def down(a, b):
        raise OSError("disk")
    monkeypatch.setattr(MR.os, "replace", down)
    with pytest.raises(OSError):
        MR.write_artifact(out, doc)
    assert [p.name for p in out.iterdir()] == ["raw"]


def test_NEGATIVE_a_second_read_is_refused_before_any_request(tmp_path):
    MF.folder(tmp_path, *GOOD)
    http = Http(*GOOD)
    with pytest.raises(MR.Refused, match="not empty"):
        MF.folder(tmp_path, http=http)
    with pytest.raises(MR.Refused, match="already asked once"):              # another folder beside it
        MR.read_raw(tmp_path / "other", MF.GTE, MF.LTE, approved=True, key=MF.KEY, http=http)
    assert http.calls == []


def test_NEGATIVE_a_read_that_failed_is_not_asked_again(tmp_path):
    MF.folder(tmp_path, requests.Timeout("t"))
    with pytest.raises(MR.Refused, match="already asked once"):
        MR.read_raw(tmp_path / "other", MF.GTE, MF.LTE, approved=True, key=MF.KEY, http=Http(*GOOD))


@pytest.mark.parametrize("gte, lte", [("2025-12-15", "2026-12-24"), ("2025-12-16", "2026-12-25"),
                                      ("2026-12-24", "2025-12-16"), ("2025-12-16", None), ("x", "2026-12-24"),
                                      ("2025-12-16T00:00:00", "2026-12-24")])
def test_NEGATIVE_a_wider_or_a_broken_range_asks_nothing(tmp_path, gte, lte):
    http = Http(*GOOD)
    with pytest.raises(MR.Refused):
        MR.read_raw(tmp_path / "r", gte, lte, approved=True, key=MF.KEY, http=http)
    assert http.calls == [] and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("kw", [{"approved": False}, {"approved": "yes"}, {"key": ""}, {"key": None}])
def test_NEGATIVE_not_approved_or_no_key_asks_nothing(tmp_path, kw):
    http = Http(*GOOD)
    with pytest.raises(MR.Refused, match="nothing was asked"):
        MR.read_raw(tmp_path / "r", MF.GTE, MF.LTE, **dict({"approved": True, "key": MF.KEY, "http": http}, **kw))
    assert http.calls == [] and list(tmp_path.iterdir()) == []


def test_NEGATIVE_a_folder_that_is_a_mount_itself_asks_nothing(tmp_path, monkeypatch):
    """`docker run -v x:/out ... --dir /out`: the note beside it would be lost with the container."""
    here = (tmp_path / "out").resolve()
    here.mkdir()
    monkeypatch.setattr(MR.os.path, "ismount", lambda p: Path(p) == here)
    http = Http(*GOOD)
    with pytest.raises(MR.Refused, match="mount itself"):
        MR.read_raw(tmp_path / "out", MF.GTE, MF.LTE, approved=True, key=MF.KEY, http=http)
    assert http.calls == [] and [p.name for p in tmp_path.iterdir()] == ["out"] and list(here.iterdir()) == []
    MR.read_raw(tmp_path / "out" / "read", MF.GTE, MF.LTE, approved=True, key=MF.KEY, http=http)          # inside it: fine
    assert len(http.calls) == 2 and (here / MR.MARKER).exists()


def test_NEGATIVE_a_folder_inside_a_repository_is_refused(tmp_path):
    (tmp_path / ".git").write_text("gitdir: x")
    with pytest.raises(MR.Refused, match="inside a repository"):
        MF.folder(tmp_path / "a", *GOOD)
    with pytest.raises(MR.Refused, match="inside a repository"):
        MF.folder(BACKEND / "tests", *GOOD)
    assert not (BACKEND / "tests" / "read").exists()


# ═════════════════════════════════════════════ the loader ════════════════════════════════════════════════════════
@pytest.fixture()
def made(tmp_path):
    out = MF.folder(tmp_path, *GOOD)
    MR.validate(out)
    return out / MR.ARTIFACT


def test_NEGATIVE_no_path_no_file_and_a_folder_are_reasons_never_errors(tmp_path, monkeypatch):
    monkeypatch.delenv(MR.ENV, raising=False)
    assert MR.on_file() is MR.NONE_ON_FILE and MR.load("") is MR.NONE_ON_FILE
    for p in (tmp_path / "nope.json", tmp_path):
        m = MR.load(p)
        assert not m.ok and m.reason == MR.REFUSED and judged(m)["reason"] == SC.REFUSED


def test_NEGATIVE_one_changed_byte_anywhere_is_no_proof(made):
    data = made.read_bytes()
    assert MR.load(made).ok
    for i in range(len(data)):
        made.write_bytes(data[:i] + bytes([data[i] ^ 1]) + data[i + 1:])
        assert not MR.load(made).ok, i
    for whole in (data[:-1], data[:len(data) // 2], b"", data + b" ", data + b"\n", b" " + data):
        made.write_bytes(whole)
        assert not MR.load(made).ok
    made.write_bytes(data)
    assert MR.load(made).ok


def _rehash(path, change):
    """A file changed by someone who also recomputes the hash: the rules alone must refuse it."""
    doc = json.loads(path.read_bytes())
    change(doc)
    doc["content_sha256"] = MR.content_sha(doc)
    path.write_bytes(MR.dump(doc))


@pytest.mark.parametrize("change, why", [
    (lambda d: d.update(reader_version=0), "another version"), (lambda d: d.update(reader_version=1), "another version"),
    (lambda d: d.update(reader_version=2.0), "another version"), (lambda d: d.update(reader="x"), "unknown reader"),
    (lambda d: d.update(schema="split_market_read/2"), "unknown schema"),
    (lambda d: d.update(complete=False), "not marked complete"), (lambda d: d.update(complete=1), "not marked complete"),
    (lambda d: d.pop("complete"), "not a finished"), (lambda d: d.update(more=1), "not a finished"),
    (lambda d: d.update(finished_at=None), "started and finished"),
    (lambda d: d.update(finished_at="2026-12-25T15:00:09"), "started and finished"),
    (lambda d: d["query"].update({"execution_date.lte": "2026-12-28"}), "wider than the approved"),
    (lambda d: d["query"].update(order="desc"), "not the one this reader asks"), (lambda d: d.update(query=None), "query"),
    (lambda d: d["pages"][0].update(status=206), "page 1 is not a good page"),
    (lambda d: d["pages"][0].update(sha256="x"), "page 1 is not a good page"),
    (lambda d: d["pages"][0].update(n=2), "page 1 is not a good page"),
    (lambda d: d["pages"][1].update(had_next=True), "do not run from the first to the last"),
    (lambda d: d["pages"].pop(), "do not run from the first to the last"), (lambda d: d.update(pages=[]), "number of pages"),
    (lambda d: d.update(pages=d["pages"] * 3), "number of pages"),
    (lambda d: d.update(n_rows=3), "row counts"), (lambda d: d["rows"].pop(), "row counts"),
    (lambda d: d["rows"][0].pop(), "rows cannot be read"), (lambda d: d["rows"][0].__setitem__(0, ""), "no ticker"),
    (lambda d: d["rows"][0].__setitem__(1, "2025-12-01"), "outside the range"),
    (lambda d: d["rows"][0].__setitem__(2, 0), "no usable ratio"),
    (lambda d: d["rows"].__setitem__(3, d["rows"][2]), "the same row as"),
    (lambda d: d["rows"].reverse(), "out of order"),
    (lambda d: d.update(started_at="2025-12-15T15:00:00+00:00", finished_at="2025-12-15T15:00:01+00:00"),
     "before the first day"),
])
def test_NEGATIVE_a_file_whose_hash_is_right_but_whose_content_is_not_a_complete_read(made, change, why):
    _rehash(made, change)
    m = MR.load(made)
    assert not m.ok and m.reason == MR.REFUSED and why in m.text, m.text
    assert judged(m)["status"] == SC.UNKNOWN and judged(m)["text"] == m.text


def test_the_last_day_needs_the_read_to_finish_after_its_open(made):
    _rehash(made, lambda d: d.update(started_at="2026-12-24T14:00:00+00:00", finished_at="2026-12-24T14:29:59+00:00"))
    assert MR.load(made).through == date(2026, 12, 23)
    _rehash(made, lambda d: d.update(finished_at="2026-12-24T14:30:00+00:00"))
    assert MR.load(made).through == date(2026, 12, 24)


# ═════════════════════════════════════════════ what the engine sees ══════════════════════════════════════════════
class _Db(dict):
    class _C:
        def __init__(self, docs):
            self.docs = docs

        def find(self, q=None, proj=None):
            return [dict(d) for d in self.docs]

    def __missing__(self, k):
        return self._C([])


def test_the_reader_takes_the_file_from_the_env_and_the_stamp_moves_with_it(tmp_path, monkeypatch):
    old = {"_id": "ZZQ", "splits": {"status": "ok", "since": "2001-01-02", "rows": [],
                                    "read_at": "2026-12-24T21:00:00Z"}}
    db = _Db({"si_share_basis": _Db._C([old])})

    def status():
        return SC.cover(DM.read_splits(["ZZQ"], db=db)["ZZQ"].evidence, date(2025, 12, 22), date(2026, 12, 24))
    monkeypatch.delenv(MR.ENV, raising=False)
    assert status()["reason"] == SC.OLD_RECORD
    stamps = [DM.splits_stamp(db)]
    path = MF.artifact(tmp_path / "a")
    monkeypatch.setenv(MR.ENV, str(path))
    assert status()["status"] == SC.COVERED
    stamps.append(DM.splits_stamp(db))
    assert DM.splits_stamp(db) == stamps[-1]                                  # the control: nothing changed
    monkeypatch.setenv(MR.ENV, str(MF.artifact(tmp_path / "b", [("ZZQ", "2026-06-01", 1, 2)])))
    stamps.append(DM.splits_stamp(db))
    path.write_bytes(path.read_bytes()[:-9])
    monkeypatch.setenv(MR.ENV, str(path))
    assert status()["reason"] == SC.REFUSED
    stamps.append(DM.splits_stamp(db))
    assert len(set(stamps)) == 4


def test_nothing_live_sets_the_path():
    root = BACKEND.parent
    found = [p for p in list(root.glob("docker-compose*")) + list(root.glob("*.sh")) + list(BACKEND.glob("Dockerfile*"))
             + list(BACKEND.glob("*cron*")) if p.is_file() and MR.ENV in p.read_text(errors="ignore")]
    assert found == []


# ═════════════════════════════════════════════ the key ═══════════════════════════════════════════════════════════
def _every_file(folder):
    return b"".join(p.read_bytes() for p in Path(folder).rglob("*") if p.is_file())


@pytest.mark.parametrize("answers", [
    [ok(ROWS[:2], next_url=cur("p2", "&apiKey=" + MF.KEY)), ok(ROWS[2:])],
    [ok(ROWS[:2], next_url=cur("p2", "&apiKey=OTHER")), ok(ROWS[2:])],
    [ok(ROWS[:2], next_url=f"{MF.URL}?apiKey={MF.KEY}&cursor=p2"), ok(ROWS[2:])],
    [ok(ROWS, next_url=f"https://evil.test/x?apiKey={MF.KEY}")], [ok(ROWS, next_url=f"{MF.URL}?cursor=x&apikey={MF.KEY}")],
    [Resp(json.dumps(ok(ROWS, next_url=cur("p2", "&apiKey=" + MF.KEY))).encode() + b"}")],
    [Resp({"error": f"bad key {MF.KEY}"}, 401)], [Resp(b"<html>" + MF.KEY.encode())],
    [requests.ConnectionError(f"GET {MF.URL}?apiKey={MF.KEY} refused")],
    [GOOD[0], requests.Timeout(f"{MF.URL}?apiKey={MF.KEY}")],
])
def test_NEGATIVE_the_key_is_in_no_file_no_text_and_no_log(tmp_path, monkeypatch, capsys, caplog, answers):
    import massive_keys
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: MF.KEY)
    http = Http(*answers)
    with caplog.at_level(logging.DEBUG):
        code = script("split_market_read").main(["--gte", MF.GTE, "--lte", MF.LTE, "--dir", str(tmp_path / "r"),
                                                 "--approved"], http=http)
    said = capsys.readouterr()
    kept = _every_file(tmp_path)
    assert code == (0 if len(answers) == 2 and isinstance(answers[1], dict) else 2)
    for text in (kept.decode("utf-8", "replace"), said.out, said.err, caplog.text):
        assert MF.KEY not in text and "apiKey" not in text and "cursor" not in said.out
    assert all(MF.KEY not in c[0] for c in http.calls)
    if code == 0:                                                             # a body kept without its key still reads
        assert http.calls[1][0] == cur("p2") and MR.load(tmp_path / "r" / MR.ARTIFACT).ok


# ═════════════════════════════════════════════ the command line ══════════════════════════════════════════════════
def test_the_command_only_prints_the_plan_without_approval(tmp_path, capsys):
    http = Http(*GOOD)
    args = ["--gte", MF.GTE, "--lte", MF.LTE, "--dir", str(tmp_path / "r")]
    assert script("split_market_read").main(args, http=http) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["asked"] == 0 and out["at_most_requests"] == 5 and http.calls == [] and list(tmp_path.iterdir()) == []


def test_the_command_reads_once_then_validates_offline_and_refuses_a_second_run(tmp_path, monkeypatch, capsys):
    import massive_keys
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: MF.KEY)
    run, http = script("split_market_read").main, Http(*GOOD)
    args = ["--gte", MF.GTE, "--lte", MF.LTE, "--dir", str(tmp_path / "r"), "--approved"]
    assert run(args, http=http) == 0
    said = capsys.readouterr().out
    assert '"requests": 2' in said and '"rows": 4' in said and "ZZA" not in said
    assert run(args, http=http) == 2 and "REFUSED" in capsys.readouterr().out
    assert run(["--validate-only", str(tmp_path / "r")], http=http) == 0
    assert '"file": "same"' in capsys.readouterr().out and len(http.calls) == 2


@pytest.mark.parametrize("args", [["--approved"], ["--gte", MF.GTE, "--lte", MF.LTE, "--approved"],
                                  ["--gte", "2024-01-01", "--lte", MF.LTE, "--dir", "x", "--approved"]])
def test_NEGATIVE_the_command_refuses_an_unbounded_run(args, capsys):
    http = Http(*GOOD)
    assert script("split_market_read").main(args, http=http) == 2 and http.calls == []
    assert "REFUSED" in capsys.readouterr().out


# ═════════════════════════════════════════════ the independent checker ═══════════════════════════════════════════
def _check(folder, *args):
    """Run as its own process, away from this app's modules."""
    p = subprocess.run([sys.executable, "-I", str(BACKEND / "scripts" / "split_market_check.py"), str(folder), *args],
                       capture_output=True, text=True, cwd=str(folder), env={"PATH": os.environ.get("PATH", "")})
    assert p.stderr == "", p.stderr
    return p.returncode, json.loads(p.stdout)


def test_the_checker_imports_nothing_of_this_app():
    tree = ast.parse((BACKEND / "scripts" / "split_market_check.py").read_text())
    used = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | \
        {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert used == {"argparse", "datetime", "hashlib", "json", "math", "re", "sys", "pathlib", "urllib"}


def test_the_checker_recounts_the_same_file(made):
    code, out = _check(made.parent)
    assert code == 0 and out["ok"] and out["problems"] == []
    assert (out["rows"], out["tickers"], out["first"], out["last"]) == (4, 4, "2025-12-16", "2026-12-24")
    assert out["content_sha256"] == MR.load(made).sha and [p["rows"] for p in out["pages"]] == [2, 2]


def test_NEGATIVE_the_checker_sees_a_file_that_is_not_its_raw_pages(made):
    _rehash(made, lambda d: d["rows"][1].__setitem__(3, 2))                   # a valid file, not what was served
    assert MR.load(made).ok
    code, out = _check(made.parent)
    assert code == 1 and any("first at 2" in p for p in out["problems"])


def test_NEGATIVE_the_checker_judges_the_raw_pages_itself(tmp_path, monkeypatch):
    """The reader's own row rules switched off: the second pair of eyes must still refuse the file."""
    monkeypatch.setattr(MR, "row_problems", lambda rows, query: [])
    bad = [dict(ROWS[0], ticker=""), dict(ROWS[1], execution_date="2026-13-01"), dict(ROWS[2], split_to=0), ROWS[3],
           ROWS[3], dict(ROWS[3], ticker="ZZ HID"), dict(ROWS[3], execution_date="2015-01-05")]
    out = MF.folder(tmp_path, *paged(bad))
    MR.validate(out)
    code, got = _check(out)
    text = " ".join(got["problems"])
    assert code == 1
    for why in ("row 1: no ticker", "row 2: bad date", "row 3: bad ratio", "1 repeated rows", "not in order",
                "row 6: a ticker that is not one", "row 7: bad date"):
        assert why in text


def _forge(out, i, change):
    """Page `i` changed and every hash and mark made to fit it, as a reader without the rule would have left it."""
    page, meta = (out / "raw" / f"page_{i}.{x}" for x in ("json", "meta.json"))
    body = json.loads(page.read_bytes())
    change(body)
    page.write_bytes(json.dumps(body).encode())
    sha = MR.hashlib.sha256(page.read_bytes()).hexdigest()
    _edit(meta, lambda d: d.update(sha256=sha))
    _rehash(out / MR.ARTIFACT, lambda d: d["pages"][i - 1].update(sha256=sha, had_next=body.get("next_url") is not None))


@pytest.mark.parametrize("nxt", [x for x in BAD_LINKS if x is not None], ids=ascii)
def test_NEGATIVE_the_checker_refuses_every_bad_link_on_its_own(made, nxt):
    _forge(made.parent, 1, lambda b: b.update(next_url=nxt))
    code, out = _check(made.parent)
    assert code == 1 and "page 1: next_url is not the one address with one cursor" in out["problems"]


@pytest.mark.parametrize("extra, why", BAD_BODIES)
def test_NEGATIVE_the_checker_refuses_every_bad_body_on_its_own(made, extra, why):
    _forge(made.parent, 2, lambda b: b.update(extra))
    code, out = _check(made.parent)
    said = {"not marked OK": "not marked OK", "error or a message": "error or a message"}.get(why, "is not its 2 rows")
    assert code == 1 and len(out["problems"]) == 1 and said in out["problems"][0]


def test_the_forged_page_control(made):
    """The two tests above fail for the change they make: a harmless one passes."""
    _forge(made.parent, 1, lambda b: b.update(request_id="req1", more="x"))
    assert _check(made.parent)[1]["problems"] == []


@pytest.mark.parametrize("url", ["https://evil.test/v3/x?ticker=ZZA", MF.URL + "?ticker=ZZA", MF.URL + "/", cur("x")])
def test_NEGATIVE_the_checker_wants_page_one_asked_at_the_one_address(made, url):
    _edit(made.parent / "raw" / "page_1.meta.json", lambda d: d.update(url=url))
    code, out = _check(made.parent)
    assert code == 1 and out["problems"] == ["page 1: not asked at the one address"]


@pytest.mark.parametrize("change, key", [
    (lambda d: d.update(finished_at="2026-12-26T15:00:00+00:00"), "finished_at"),
    (lambda d: d.update(started_at="2026-12-25T14:00:00+00:00"), "started_at"),
    (lambda d: d["query"].update({"execution_date.gte": "2025-12-17"}), "query"),
    (lambda d: d.update(reader_version=99), "reader_version"), (lambda d: d.update(reader="someone"), "reader"),
    (lambda d: d.update(schema="x"), "schema"), (lambda d: d.pop("query"), "query")])
def test_NEGATIVE_the_checker_takes_what_was_asked_and_when_from_the_log(made, change, key):
    doc = json.loads(made.read_bytes())
    change(doc)
    doc["content_sha256"] = MR.content_sha(doc)
    made.write_bytes(MR.dump(doc))
    code, out = _check(made.parent)
    assert code == 1 and out["problems"] == [f"the finished file's {key} is not the log's"]


@pytest.mark.parametrize("change, why", [
    (lambda d: d.update(schema="x"), "known reader"), (lambda d: d.update(reader="x"), "known reader"),
    (lambda d: d.update(reader_version=1), "known reader"), (lambda d: d.update(finished_at=None), "started and finished"),
    (lambda d: d.update(finished_at="2026-12-25T15:00:09"), "started and finished"),
    (lambda d: d.update(finished_at="2026-12-24T15:00:00+00:00"), "started and finished"),
    (lambda d: d["query"].update(limit=50), "not the approved one"), (lambda d: d["query"].update(ticker="ZZA"), "not the approved one"),
    (lambda d: d["query"].update({"execution_date.gte": "2025-12-15"}), "not the approved one")])
def test_NEGATIVE_the_checker_holds_the_log_to_its_own_typed_values(made, change, why):
    """The same wrong value in the log AND the finished file: agreeing with each other is not enough."""
    _edit(made.parent / "raw" / "read.json", change)
    _rehash(made, change)
    code, out = _check(made.parent)
    assert code == 1 and len(out["problems"]) == 1 and why in out["problems"][0]


def test_NEGATIVE_the_checker_wants_a_log_that_ended_and_counts_the_pages(made):
    log = made.parent / "raw" / "read.json"
    good = log.read_bytes()
    for change, why in ((dict(stopped="page 2: Timeout"), "the log says the read stopped"),
                        (dict(requests=3), "the log counts 3 requests, there are 2 pages")):
        _edit(log, lambda d: d.update(change))
        assert _check(made.parent)[1]["problems"] == [why]
        log.write_bytes(good)
    log.unlink()
    code, out = _check(made.parent)
    assert code == 1 and out["ok"] is False and "cannot be read" in out["problems"][0]


def test_NEGATIVE_the_checker_refuses_a_name_given_twice(made):
    page = made.parent / "raw" / "page_2.json"
    page.write_bytes(page.read_bytes().replace(b'"status": "OK"', b'"status": "ERROR", "status": "OK"'))
    code, out = _check(made.parent)
    assert code == 1 and out["problems"] == ["the files cannot be read: ValueError"]


def test_the_checkers_typed_values_are_the_readers():
    C = script("split_market_check")
    assert ("https://" + C.HOST + C.PATH, C.FIRST, C.LAST, C.CAP, C.LIMIT, C.SCHEMA, C.READER, C.VERSION) == \
        (MR.URL, MF.GTE, MF.LTE, MR.MAX_REQUESTS, MR.PAGE_LIMIT, MR.SCHEMA, MR.READER, MR.READER_VERSION)


def test_the_checker_compares_with_the_stored_days(made, tmp_path):
    stored = tmp_path / "stored.json"
    stored.write_text(json.dumps({"days": ["2026-02-02", "2026-02-03", "2026-12-24"], "rows": [
        ["ZZB", "2026-02-02", 20.0, 1.0], ["ZZ-C", "2026-02-02", 1.0, 3.0], ["ZZE", "2026-02-03", 1.0, 2.0]]}))
    code, out = _check(made.parent, "--compare", str(stored))
    assert code == 0 and out["compare"] == {
        "days": 3, "in_both": 2, "only_in_A": [["ZZD", "2026-12-24"]], "only_in_B": [["ZZE", "2026-02-03"]],
        "ratio_mismatch": [["ZZ-C", "2026-02-02"]]}


# ═════════════════════════════════════════════ the probe ═════════════════════════════════════════════════════════
def test_the_probe_counts_by_reason_and_names_the_splits_in_the_window():
    from sepa import eligibility as E
    P, m = script("split_coverage_probe"), MF.market((("BB", "2026-06-01", 1, 2), ("CC", "2025-12-18", 1, 2)))
    old = {"status": "ok", "since": "2001-01-02", "read_at": "2026-12-24T21:00:00Z", "rows": []}

    def cov(market):
        rows = {s: E.SplitRows([], SC.Evidence(s, old if s == "AA" else None, {}, market))
                for s in ("AA", "BB", "CC", "SATS", "NOBARS")}
        starts = {s: date(2025, 12, 22) for s in rows if s != "NOBARS"}
        return P.coverage(list(rows), starts, date(2026, 12, 24), rows)
    got = cov(m)
    assert (got["n"], got["covered"], got["blocked"]) == (5, 3, 2)
    assert got["reasons"] == {"unmapped": 1, "no_closed_bars": 1}
    assert got["split_in_window"] == {"BB": [["2026-06-01", 1.0, 2.0]]} and got["split_in_window_n"] == 1
    none = cov(SC.NONE_ON_FILE)
    assert none["covered"] == 0 and none["reasons"] == {"old_record": 1, "never_looked_up": 2, "unmapped": 1,
                                                        "no_closed_bars": 1}


def test_the_probes_export_is_what_the_checker_compares():
    docs = [{"_id": "corp|2026-02-02", "date": "2026-02-02", "splits": [["ZZB", 20, 1], ["ZZX", None, 2]]},
            {"_id": "corp|2026-02-03", "date": "2026-02-03", "splits": []}, {"_id": "corpstate|2026-02-04"}]
    assert script("split_coverage_probe").export_days(docs) == {
        "days": ["2026-02-02", "2026-02-03"], "rows": [["ZZB", "2026-02-02", 20.0, 1.0], ["ZZX", "2026-02-02", None, None]]}
