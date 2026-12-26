"""Fund holdings evidence (2026-12-26): `sepa.antonacci.holdings`. NEGATIVE cases say NEGATIVE.

Every list is synthetic: made-up tickers and weights. No issuer's list is in this repo.
"""
from __future__ import annotations

import ast
import copy
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from sepa import split_market_read as MR
from sepa.antonacci import build as AB
from sepa.antonacci import channel as C
from sepa.antonacci import holdings as H
from sepa.antonacci import top_watch as T

AT = date(2026, 12, 24)
SHA = "a" * 64
ROWS = [("AAAA", 60.0), ("BRK/B", 25.0), ("CCCC", 14.5)]


def doc(rows=ROWS, seal=True, **over):
    d = {"schema": H.SCHEMA, "fund": "XBI", "issuer": "State Street", "source_url": "https://www.ssga.com/test/list-xbi.xlsx",
         "source_kind": H.KIND_FILE, "as_of": "2026-12-23", "published_at": "2026-12-24",
         "read_at": "2026-12-26T12:00:00+00:00", "stated_count": len(rows), "stated_weight_total": None,
         "rows": [{"ticker": t, "name": f"{t} name", "weight": w} for t, w in rows], "source_sha256": SHA,
         "content_sha256": ""}
    d.update(over)
    if seal:
        d["content_sha256"] = MR.content_sha(d)
    return d


def put(folder, d, name=None):
    (folder / f"{name or d['fund']}.json").write_text(json.dumps(d), encoding="utf-8")
    return str(folder)


def ask(folder, ticker="AAAA", fund="XBI", at=AT):
    return H.member(fund, ticker, at, directory=str(folder))


@pytest.fixture()
def limit(monkeypatch):
    """A made-up age limit, only to reach the code behind it. The shipped value is None."""
    monkeypatch.setattr(H, "MAX_AGE_DAYS", 5)


# ── the answer from a complete list ──────────────────────────────────────────────────────────────────────────────
def test_a_listed_ticker_in_a_complete_list_is_a_member_with_its_weight_and_stamps(tmp_path):
    a = ask(put(tmp_path, doc()), " aaaa ")
    assert (a.state, a.listed, a.weight, a.complete, a.reason) == (H.MEMBER, True, 60.0, True, None)
    assert (a.as_of, a.published_at, a.read_at, a.age_days) == ("2026-12-23", "2026-12-24",
                                                                "2026-12-26T12:00:00+00:00", 1)
    assert a.text == "held by XBI: 60% on 2026-12-23" and a.source_url.startswith("https://www.ssga.com/")


def test_not_member_comes_from_a_complete_list_only(tmp_path):
    a = ask(put(tmp_path, doc()), "ZZZZ")
    assert (a.state, a.listed, a.weight, a.verified) == (H.NOT_MEMBER, False, None, False)
    a = ask(put(tmp_path, doc(stated_count=4)), "ZZZZ")
    assert (a.state, a.reason, a.listed) == (H.UNKNOWN, H.R_PARTIAL, False)


@pytest.mark.parametrize("over,why", [
    (dict(stated_count=4), "3 of 4 holdings"), (dict(stated_count=2), "3 of 2 holdings"),
    (dict(stated_count=None), "number of holdings is not given"),
    (dict(rows=[("AAAA", 60.0), ("BBBB", None)]), "a weight is missing"),
    (dict(rows=[("AAAA", 60.0), ("BBBB", -0.1)]), "below zero"),
    (dict(rows=[("AAAA", 60.0), ("AAAA", 1.0)]), "listed twice"),
])
def test_NEGATIVE_a_partial_list_never_makes_a_member(tmp_path, over, why, limit):
    r = H.validate(doc(**over))
    assert r.complete is False and any(why in x for x in r.incomplete_why)
    a = ask(put(tmp_path, doc(**over)))
    assert (a.state, a.reason, a.listed, a.verified, a.text) == (H.UNKNOWN, H.R_PARTIAL, True, False,
                                                                 "listed (partial record)")
    assert H.card_words(a) == (False, "fund holdings not verified: listed (partial record)")


def test_the_weight_sum_is_reported_and_never_judged():
    for w in (0.5, 100.0, 250.0):
        r = H.validate(doc(rows=[("AAAA", w)], stated_weight_total=100.0))
        assert r.complete is True and (r.weight_sum, r.stated_weight_total) == (w, 100.0)
    assert H.validate(doc(rows=[("AAAA", None)])).weight_sum is None


def test_NEGATIVE_a_complete_flag_in_the_file_is_refused_not_believed():
    with pytest.raises(H.Refused, match="must hold exactly"):
        H.validate(doc(complete=True))


# ── spelling ─────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("line,asked", [("BRK/B", "BRK.B"), ("BRKB", "BRK.B"), ("BRK.A", "BRK.B"), ("AAA US", "AAA"),
                                        ("AAA.CN", "AAA"), ("AAA", "AAA.B")])
def test_NEGATIVE_another_spelling_is_reported_and_never_matched_or_ruled_out(tmp_path, line, asked, limit):
    a = ask(put(tmp_path, doc(rows=[(line, 9.0), ("CCCC", 1.0)])), asked)
    assert (a.state, a.reason, a.listed, a.weight, a.verified) == (H.UNKNOWN, H.R_SPELLING, False, None, False)


def test_two_plain_tickers_that_only_start_alike_are_two_stocks(tmp_path):
    assert ask(put(tmp_path, doc(rows=[("AAAAB", 9.0)]))).state == H.NOT_MEMBER


def test_NEGATIVE_a_line_with_no_ticker_stops_a_not_held_answer_only(tmp_path):
    folder = put(tmp_path, doc(rows=[("AAAA", 9.0), (None, 1.0)]))
    assert ask(folder).state == H.MEMBER
    assert (ask(folder, "ZZZZ").state, ask(folder, "ZZZZ").reason) == (H.UNKNOWN, H.R_NO_TICKER)


# ── days ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_list_of_a_later_day_says_nothing_about_an_earlier_one(tmp_path):
    a = ask(put(tmp_path, doc()), at=date(2026, 12, 22))
    assert (a.state, a.reason, a.listed, a.weight, a.age_days) == (H.UNKNOWN, H.R_LATER, None, None, -1)
    put(tmp_path, doc(published_at="2026-12-23"))
    assert ask(tmp_path, at=date(2026, 12, 23)).state == H.MEMBER


# (published_at, the first New York day it can be used). The list is for 12-23 and was read on 12-26.
@pytest.mark.parametrize("pub,out", [
    ("2026-12-24", date(2026, 12, 24)), ("2026-12-25", date(2026, 12, 25)),
    ("2026-12-24T22:00:00-05:00", date(2026, 12, 24)),
    ("2026-12-25T02:00:00+00:00", date(2026, 12, 24)),                     # 21:00 on 12-24 in New York
    ("2026-12-24T23:30:00-08:00", date(2026, 12, 25)),                     # 02:30 on 12-25 in New York
])
def test_NEGATIVE_a_list_published_after_the_day_asked_is_unknown_and_shows_no_weight(tmp_path, limit, pub, out):
    folder, before = put(tmp_path, doc(published_at=pub)), out - timedelta(days=1)
    for ticker in ("AAAA", "ZZZZ"):                                        # neither a member nor a "not held"
        a = ask(folder, ticker, at=before)
        assert (a.state, a.reason, a.listed, a.weight, a.verified) == (H.UNKNOWN, H.R_NOT_OUT, None, None, False)
        assert (a.complete, a.as_of, a.published_at) == (True, "2026-12-23", pub)         # coverage is another fact
    assert H.card_words(a) == (False, "fund holdings not verified: the list on hand was not published yet on that day")
    assert ask(folder, at=out).state == H.MEMBER and ask(folder, "ZZZZ", at=out).state == H.NOT_MEMBER


def test_a_list_read_after_the_day_asked_is_fine_and_an_unknown_publication_day_stays_unknown_to_the_reader(tmp_path):
    a = ask(put(tmp_path, doc()), at=AT)                                   # read 12-26, asked for the 12-24 session
    assert (a.state, a.read_at) == (H.MEMBER, "2026-12-26T12:00:00+00:00")
    a = ask(put(tmp_path, doc(published_at=None)), at=AT)
    assert (a.state, a.published_at) == (H.MEMBER, None)


@pytest.mark.parametrize("pub,read,ok", [
    ("2026-12-27", "2026-12-26T12:00:00+00:00", False),
    ("2026-12-26T12:00:01+00:00", "2026-12-26T12:00:00+00:00", False),     # two moments: to the second
    ("2026-12-26T12:00:00+00:00", "2026-12-26T12:00:00+00:00", True),
    ("2026-12-26T08:00:00-05:00", "2026-12-26T12:30:00+00:00", False),     # 13:00 against 12:30 UTC
    ("2026-12-26T06:00:00-05:00", "2026-12-26T11:30:00+00:00", True),
    ("2026-12-26", "2026-12-26T06:00:00-05:00", True),                     # a bare day: the same day is fine
    ("2026-12-26", "2026-12-26T03:00:00+00:00", False),                    # still 12-25, 22:00, in New York
    ("2026-12-25", "2026-12-26T03:00:00+00:00", True),
])
def test_NEGATIVE_a_list_published_after_it_was_read_is_refused(tmp_path, pub, read, ok):
    d = doc(published_at=pub, read_at=read)
    if ok:
        assert H.validate(d).published_at == pub
        return
    with pytest.raises(H.Refused, match="published after it was read"):
        H.validate(d)
    assert ask(put(tmp_path, d), at=date(2026, 12, 28)).reason == H.R_MALFORMED


@pytest.mark.parametrize("over", [dict(read_at="2026-12-23T03:00:00+00:00", published_at=None),     # 12-22 in New York
                                  dict(published_at="2026-12-23T03:00:00+00:00")])
def test_NEGATIVE_read_or_published_before_its_own_day_in_new_york_is_refused(over):
    with pytest.raises(H.Refused, match="before its own as_of day"):
        H.validate(doc(**over))


@pytest.mark.parametrize("over", [dict(read_at="0001-01-01T00:00:00+00:00"), dict(published_at="0001-01-01T00:00:00+00:00"),
                                  dict(published_at="9999-12-31T23:59:00-23:00")])
def test_NEGATIVE_a_moment_at_the_edge_of_the_calendar_is_refused_not_raised(tmp_path, over):
    with pytest.raises(H.Refused):
        H.validate(doc(**over))
    assert ask(put(tmp_path, doc(**over))).reason == H.R_MALFORMED


def test_NEGATIVE_no_age_limit_is_set_so_nothing_is_verified_and_the_age_is_served(tmp_path):
    assert H.MAX_AGE_DAYS is None, "his call: never set here"
    a = ask(put(tmp_path, doc()))
    assert (a.state, a.verified, a.age_days) == (H.MEMBER, False, 1)
    assert H.card_words(a) == (False, "fund holdings not verified: held by XBI: 60% on 2026-12-23; no age limit is set")
    assert ask(tmp_path, at=date(2027, 12, 24)).age_days == 366


def test_with_a_limit_a_fresh_file_is_verified_and_an_old_one_is_unknown(tmp_path, limit):
    folder = put(tmp_path, doc())
    assert H.card_words(ask(folder, at=date(2026, 12, 28))) == (True, "held by XBI: 60% on 2026-12-23")     # 5 days
    a = ask(folder, at=date(2026, 12, 29))
    assert (a.state, a.reason, a.verified, a.age_days) == (H.UNKNOWN, H.R_STALE, False, 6)
    assert ask(folder, "ZZZZ", at=date(2026, 12, 29)).state == H.UNKNOWN


def test_NEGATIVE_a_page_read_is_weaker_than_a_file_and_never_verified(tmp_path, limit):
    a = ask(put(tmp_path, doc(source_kind=H.KIND_PAGE, source_sha256=None)))
    assert (a.state, a.verified) == (H.MEMBER, False)
    assert H.card_words(a)[1].endswith("; read from a page, not a file")


@pytest.mark.parametrize("at", [None, "2026-12-24", datetime(2026, 12, 24, tzinfo=timezone.utc)])
def test_NEGATIVE_a_day_that_is_not_a_day_is_unknown(tmp_path, at):
    assert ask(put(tmp_path, doc()), at=at).reason == H.R_ASK


@pytest.mark.parametrize("ticker", ["", None, "  ", "-", "../"])
def test_NEGATIVE_a_ticker_that_is_no_ticker_is_unknown(tmp_path, ticker):
    assert ask(put(tmp_path, doc()), ticker).reason == H.R_ASK


# ── the record is refused whole ──────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("over", [
    dict(schema="x"), dict(fund="ZZZ"), dict(issuer="iShares"), dict(issuer=None),
    dict(source_url="http://www.ssga.com/xbi"), dict(source_url="https://ssga.com.example.com/xbi"),
    dict(source_url="https://www.ssga.com@example.com/xbi"), dict(source_url="https://www.ssga.com:8443/xbi"),
    dict(source_url="https://www.ishares.com/xbi"), dict(source_url=None),
    dict(source_kind="guess"), dict(source_sha256=None), dict(source_sha256="abc"),
    dict(as_of="12/23/2026"), dict(as_of=None), dict(read_at="2026-12-26"), dict(read_at="2026-12-26T12:00:00"),
    dict(read_at="2026-12-22T12:00:00+00:00"), dict(published_at="soon"), dict(published_at="2026-12-22"),
    dict(published_at="2026-12-24T12:00:00"),                              # a moment with no zone
    dict(stated_count="3"), dict(stated_count=0), dict(stated_count=True), dict(stated_weight_total="100"),
    dict(rows=[]), dict(issuer="iShares", source_url="https://www.ishares.com/xbi"),
])
def test_NEGATIVE_a_malformed_record_is_refused(tmp_path, over):
    with pytest.raises(H.Refused):
        H.validate(doc(**over))
    a = ask(put(tmp_path, doc(**over), name="XBI"))
    assert (a.state, a.reason, a.listed) == (H.UNKNOWN, H.R_MALFORMED, None)


SSGA = "https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-"


@pytest.mark.parametrize("fund,url,why", [
    ("XBI", SSGA + "rwr.xlsx", "names another fund: RWR"),                 # one host, another fund's file
    ("XBI", SSGA + "RWR.xlsx", "names another fund: RWR"),
    ("XBI", SSGA + "xbi.xlsx?from=xsd", "names another fund: XSD"),
    ("XBI", SSGA + "iyr.xlsx", "does not name XBI"),                       # a fund we do not know
    ("XBI", SSGA + "xbix.xlsx", "does not name XBI"),                      # a whole word, not a piece of one
    ("XBI", SSGA + "iyr.xlsx#xbi", "does not name XBI"),
    ("XBI", SSGA + "iyr.xlsx?x=xbi", "does not name XBI"),                 # the file is the path, not the query
    ("BUG", "https://www.globalxetfs.com/funds/gxdw?x=bug", "does not name BUG"),
    ("CIBR", "https://www.ftportfolios.com/Retail/Etf/EtfHoldings.aspx?Ticker=FDN", "does not name CIBR"),
    ("BUG", "https://www.globalxetfs.com/funds/gxdw", "does not name BUG"),
    ("IYZ", "https://www.ishares.com/us/products/1/x?fileName=REZ_holdings", "names another fund: REZ"),
    ("IYZ", "https://www.ishares.com/us/products/1/x?fileName=a%5Frez", "names another fund: REZ"),
])
def test_NEGATIVE_a_link_to_another_fund_of_the_same_issuer_is_refused(tmp_path, limit, fund, url, why):
    d = doc(fund=fund, issuer=H.ISSUER_OF[fund], source_url=url)
    with pytest.raises(H.Refused, match=why):
        H.validate(d)
    folder = put(tmp_path, d)
    for ticker in ("AAAA", "ZZZZ"):                                        # neither a member nor a "not held"
        a = ask(folder, ticker, fund=fund)
        assert (a.state, a.reason, a.listed, a.verified) == (H.UNKNOWN, H.R_MALFORMED, None, False)


@pytest.mark.parametrize("fund,url", [
    ("XBI", SSGA + "xbi.xlsx"), ("RWR", SSGA + "rwr.xlsx"),
    ("CIBR", "https://www.ftportfolios.com/Retail/Etf/EtfHoldings.aspx?Ticker=CIBR"),
    ("BUG", "https://www.globalxetfs.com/funds/bug?download_full_holdings=true"),
    ("BUG", "https://assets.globalxetfs.com/x/bug_full.csv"),
    ("IYZ", "https://www.ishares.com/us/products/1/x"), ("INDS", "https://www.paceretfs.com/x"),
])
def test_a_link_to_the_funds_own_list_is_kept(fund, url):
    assert H.validate(doc(fund=fund, issuer=H.ISSUER_OF[fund], source_url=url)).source_url == url


@pytest.mark.parametrize("row", [
    None, {"ticker": "AAAA", "name": "x"}, {"ticker": "aaaa", "name": "x", "weight": 1}, {"ticker": " A", "name": "x",
    "weight": 1}, {"ticker": "-", "name": "x", "weight": 1}, {"ticker": 5, "name": "x", "weight": 1},
    {"ticker": None, "name": " ", "weight": 1}, {"ticker": "AAAA", "name": None, "weight": 1},
    {"ticker": "AAAA", "name": "x", "weight": "2.9%"}, {"ticker": "AAAA", "name": "x", "weight": True},
])
def test_NEGATIVE_one_bad_row_refuses_the_record(row):
    d = doc(seal=False)
    d["rows"].append(row)
    d["content_sha256"] = MR.content_sha(d)
    with pytest.raises(H.Refused, match="row 3"):
        H.validate(d)


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_NEGATIVE_a_weight_that_is_not_finite_refuses_the_record(tmp_path, bad):
    d = doc()
    d["rows"][0]["weight"] = bad
    assert ask(put(tmp_path, d)).reason == H.R_MALFORMED


def test_NEGATIVE_weights_that_add_up_to_no_number_refuse_the_record(tmp_path):
    d = doc(rows=[("AAAA", 1e308), ("BBBB", 1e308)])                       # each one alone is a finite number
    with pytest.raises(H.Refused, match="do not add up to a finite number"):
        H.validate(d)
    got = H.load("XBI", put(tmp_path, d))
    assert got == H.NotUsable(H.R_MALFORMED, ("the weights do not add up to a finite number",))
    a = ask(tmp_path)
    assert (a.state, a.reason, a.listed, a.weight, a.verified) == (H.UNKNOWN, H.R_MALFORMED, None, None, False)
    assert H.validate(doc(rows=[("AAAA", 1e308), ("BBBB", None)])).weight_sum is None


def test_NEGATIVE_load_never_raises_on_an_overflow_it_did_not_expect(tmp_path, monkeypatch):
    def boom(_):
        raise OverflowError("x")
    folder = put(tmp_path, doc())
    monkeypatch.setattr(H, "validate", boom)
    assert H.load("XBI", folder) == H.NotUsable(H.R_MALFORMED, ("OverflowError",))


def test_NEGATIVE_one_changed_number_breaks_the_hash(tmp_path):
    d = doc()
    d["rows"][0]["weight"] = 61.0
    with pytest.raises(H.Refused, match="content_sha256"):
        H.validate(d)


# ── the folder ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_folder_set_makes_everything_unknown(monkeypatch):
    monkeypatch.delenv(H.ENV, raising=False)
    for fund in T.FUNDS:
        a = H.member(fund, "AAAA", AT)
        assert (a.state, a.reason, a.verified) == (H.UNKNOWN, H.R_NO_DIR, False)
    monkeypatch.setenv(H.ENV, "")
    assert H.member("XBI", "AAAA", AT).reason == H.R_NO_DIR


def test_the_env_folder_is_read_when_set(monkeypatch, tmp_path):
    monkeypatch.setenv(H.ENV, put(tmp_path, doc()))
    assert H.member("XBI", "AAAA", AT).state == H.MEMBER and H.member("BUG", "AAAA", AT).reason == H.R_NO_FILE


def test_NEGATIVE_a_folder_inside_a_repo_is_not_read(tmp_path):
    put(tmp_path, doc())
    (tmp_path / ".git").mkdir()
    sub = tmp_path / "kept"
    sub.mkdir()
    put(sub, doc())
    assert ask(tmp_path).reason == ask(sub).reason == H.R_IN_REPO
    assert ask(Path(H.__file__).parent).reason == H.R_IN_REPO


def test_NEGATIVE_files_that_are_not_the_funds_list(tmp_path):
    put(tmp_path, doc(), name="RWR")                                       # XBI's list under RWR's name
    assert ask(tmp_path, fund="RWR").reason == H.R_WRONG_FUND
    assert H.load("RWR", str(tmp_path)) == H.NotUsable(H.R_WRONG_FUND, ("XBI",))
    assert H.answer(H.validate(doc()), "RWR", "AAAA", AT).reason == H.R_WRONG_FUND
    for text in ("", "{", "[]", "null", '{"fund": "XBI", "fund": "XBI"}', "[" * 100000):
        (tmp_path / "XBI.json").write_text(text)
        assert ask(tmp_path).reason == H.R_MALFORMED
    assert ask(tmp_path, fund="NOPE").reason == ask(tmp_path, fund="../XBI").reason == H.R_FUND


def test_one_build_reads_each_file_once(tmp_path, monkeypatch):
    put(tmp_path, doc())
    seen, real = [], H.load
    monkeypatch.setattr(H, "load", lambda f, d=None: seen.append(f) or real(f, d))
    read = H.reader(str(tmp_path))
    assert [read("XBI", s, AT).state for s in ("AAAA", "ZZZZ", "CCCC")] == [H.MEMBER, H.NOT_MEMBER, H.MEMBER]
    assert seen == ["XBI"]


# ── wiring and limits ────────────────────────────────────────────────────────────────────────────────────────────
def test_every_fund_of_the_list_has_an_issuer_and_a_host():
    assert set(T.FUNDS) | {"CIBR"} == set(H.ISSUER_OF)
    assert set(H.ISSUER_OF.values()) == set(H.ISSUER_HOSTS)
    assert C.industry_etf("x", {"x": {"etf": "XBI", "holdings": "unverified"}})["reason"] \
        == H.NOT_VERIFIED_TEXT


def test_NEGATIVE_words_for_anything_that_is_not_an_answer():
    for x in (None, True, "verified", {"verified": True}):
        assert H.card_words(x) == (False, "fund holdings not verified")


@pytest.mark.parametrize("state", [H.NOT_MEMBER, H.UNKNOWN, "", None, "MEMBER"])
def test_NEGATIVE_a_verified_mark_counts_on_a_member_only(state):
    a = H.Answer(state, "XBI", "AAAA", text="words", source_kind=H.KIND_FILE, verified=True)
    assert H.card_words(a) == (False, "fund holdings not verified: words")
    assert H.card_words(a._replace(state=H.MEMBER)) == (True, "words")
    assert H.card_words(a._replace(state=H.MEMBER, verified=1))[0] is False


def test_the_shipped_reader_is_this_one_and_the_default_is_not_verified(monkeypatch):
    monkeypatch.delenv(H.ENV, raising=False)
    assert AB.default_readers().holdings("XBI", "AAAA", AT).reason == H.R_NO_DIR
    assert AB._no_holdings("XBI", "AAAA", AT) is None


def test_NEGATIVE_the_industry_map_is_still_all_unverified():
    assert {r["holdings"] for r in C.load_industry_map().values()} == {C.HOLDINGS_UNVERIFIED}


def test_NEGATIVE_it_has_no_fetch_no_write_and_no_clock():
    tree = ast.parse(Path(H.__file__).read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert names == {"annotations", "math", "os", "re", "date", "datetime", "Path", "Any", "Callable", "Dict", "List",
                     "Mapping", "NamedTuple", "Optional", "Tuple", "Union", "unquote", "urlsplit", "split_market_read", "ET"}
    calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not calls & {"now", "today", "utcnow", "write_text", "write_bytes", "open", "mkdir", "unlink", "urlopen"}


def test_the_record_is_not_changed_by_being_checked():
    d = doc()
    before = copy.deepcopy(d)
    H.validate(d)
    assert d == before
