"""🌙 Overnight news — the 2026-12-21 filters (spec news_cron/spec.md §3.1-3.4, WP core): opinion pages out of labelling,
the law-firm keyword rule, the StockTwits-linked rows through the ONE counted chain (shadow pre-pass, hold, listed
outlet), the read-time exclusion inside C.aggregate, the run shell's links / plain state doc / harvest hook / clock
shift, and the served keys.

Ajay 2026-12-20, "yes to all": "Look for Stockwitz too they actually have good new from various sources" ·
"Drop the Motley Fool and other opinion pieces from labelling".

Fakes only: no Mongo, no network, NO real model call, NO StockTwits call (the links callable and the harvest are
injected). NEGATIVES are marked N in the test names.
"""
from __future__ import annotations

import asyncio
import copy
import inspect
import io
import json
import re
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from catalysts.medical import sources as SRC
from chart_maps import news_overnight as NO
from chart_maps import news_overnight_core as C
from tests.test_news_overnight_run_2026_12_20 import Chat, Clock, Fetch, FakeColl as _RunColl

MODEL = next(iter(C.NO_MODEL_CUTOFF_GUARD))
ET = C.ET
SESSION = date(2026, 12, 21)                                   # Mon; window Fri 12-18 16:00 → Mon 09:30 ET
NOW = datetime(2026, 12, 20, 3, 0, tzinfo=ET).astimezone(timezone.utc)   # Sun 03:00 ET — a free hour, window open
W_START, W_END = C.window_for(SESSION)
T0 = W_START.timestamp()
SRC_TEXT = Path(NO.__file__).read_text(encoding="utf-8")
CORE_TEXT = Path(C.__file__).read_text(encoding="utf-8")
_REAL_DEFAULT_LINKS, _REAL_DEFAULT_HARVEST = NO._default_links, NO._default_harvest

SMR_TITLE = ("NuScale Power Corporation (SMR) Class Action Lawsuit Seeks Recovery for Investors; January 11, 2027 "
             "Deadline- Contact Kessler Topaz Meltzer & Check, LLP")
SMR_KW = ["class action lawsuit", "lead plaintiff"]
INOD_HE = "תביעה ייצוגית נגד Innodata Inc. (INOD) — מועד אחרון למינוי תובע מייצג"
INOD_KW = ["securities class action", "lead plaintiff deadline", "class action lawsuit"]
NAMES = {"NVDA": "NVIDIA Corporation", "SMR": "NuScale Power Corporation", "INOD": "Innodata Inc.",
         "ACME": "Acme Corp", "ZETA": "Zeta Holdings", "LTRAF": "Lectra SA", "FRHC": "Freedom Holding Corp.",
         "LZ": "LegalZoom", "NBTX": "Nanobiotix S.A.", "TIGR": "UP Fintech Holding Ltd", "AAPL": "Apple Inc."}


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────
class FakeColl(_RunColl):
    """The run tests' fake plus replace_one (the plain state doc)."""

    def replace_one(self, flt, doc, upsert=False):
        self.calls.append(("replace_one", copy.deepcopy(flt)))
        if "replace_one" in self.fail:
            raise RuntimeError("replace down")
        self.rows = [d for d in self.rows if d.get("_id") != flt.get("_id")]
        self.rows.append({"_id": flt.get("_id"), **copy.deepcopy(doc)})


def _labels(rows=()):
    return FakeColl(rows, unique=("article_id", "ticker", "prompt_version"))


@pytest.fixture(autouse=True)
def _guards(monkeypatch):
    import llm

    def _refuse(*a, **k):
        raise AssertionError("a real model call was attempted")

    async def _refuse_http(*a, **k):
        raise AssertionError("a real Massive call was attempted")

    monkeypatch.setattr(llm, "chat", _refuse)
    monkeypatch.setattr(SRC, "_default_http_get", _refuse_http)
    monkeypatch.setattr(NO, "_default_harvest", lambda: (lambda *a, **k: pytest.fail("default harvest reached")))
    monkeypatch.setattr(NO, "_default_links", lambda: (lambda session: []))
    monkeypatch.setenv("LLM_MODEL", MODEL)
    monkeypatch.delenv(C.KILL_ENV, raising=False)
    yield
    for t in threading.enumerate():
        if t.name == "news-overnight-kick":
            t.join(timeout=5)
    assert not NO._LOCK.locked() and not NO._KICK_LOCK.locked()


def _feed(key, title, tickers, off=0, *, url="https://www.globenewswire.com/news-release/x", source="GlobeNewswire",
          keywords=None):
    a = {"key": key, "title": title, "url": url, "published": T0 + off, "source": source, "tickers_tagged": tickers}
    if keywords is not None:
        a["keywords"] = keywords
    return a


def _link(key, title, ticker, off=0, *, url="https://www.politico.com/news/2026/12/19/chips-00001"):
    return {"key": "st:" + key, "title": title, "url": url, "source": C.host_of(url), "published": T0 + off,
            "tickers_tagged": [ticker], "context": "", "feed": C.NO_FEED_ST}


def _elig(arts, **kw):
    kw.setdefault("names", NAMES)
    return C.eligible(arts, SESSION, **kw)


def _score(**kw):
    io_ = dict(now=NOW, clock=Clock(), names=NAMES, labels=_labels(), runs=FakeColl(), chat=Chat())
    io_.update(kw)
    return NO.score(**io_), io_


def _chat_titles(chat):
    return [c["prompt"].split("Headline: ", 1)[1] for c in chat.calls]


# ── 3.1 the URL helpers ──────────────────────────────────────────────────────────────────────────────────────────
def test_host_of_and_on_domains():
    assert C.host_of("https://WWW.Fool.com/investing/x") == "fool.com"
    assert C.host_of("http://finance.yahoo.com/news/a") == "finance.yahoo.com"
    assert C.host_of("https://www.www.reuters.com/x") == "www.reuters.com"           # ONE www. removed
    for bad in (None, 7, "", "ftp://fool.com/x", "javascript:alert(1)", "//fool.com/x", "https://[bad/x"):
        assert C.host_of(bad) == ""
    assert C.on_domains("uk.finance.yahoo.com", ("finance.yahoo.com",))
    assert not C.on_domains("", ("fool.com",)) and not C.on_domains(None, ("fool.com",))


def test_opinion_hosts_and_N_lookalikes():
    for url in ("https://www.fool.com/investing/2026/12/20/nvidia/", "https://zacks.com/stock/news/1",
                "https://m.fool.com/a", "https://www.zacks.com/commentary/2"):
        assert C.is_opinion(url), url
    for url in ("https://www.globenewswire.com/news-release/2026/12/19/1/0/en/x.html", "https://foolish.com/a",
                "https://fool.com.example.org/a", "https://notzacks.com/a", None, "ftp://fool.com/a", "fool.com/a"):
        assert not C.is_opinion(url), url


def test_canonical_url_and_url_key():
    a, b = "http://www.politico.com/a/b/", "https://politico.com/a/b?utm=1#x"
    assert C.canonical_url(a) == C.canonical_url(b) == "https://politico.com/a/b"
    assert C.url_key(a) == C.url_key(b) and len(C.url_key(a)) == 40
    assert C.canonical_url("https://m.cnbc.com/x/") == "https://cnbc.com/x"
    assert C.canonical_url("https://amp.reuters.com/x") == "https://reuters.com/x"
    s1 = "https://www.sec.gov/cgi-bin/browse-edgar?doc=1&action=getcompany"
    s2 = "https://www.sec.gov/cgi-bin/browse-edgar?doc=2&action=getcompany"
    assert C.url_key(s1) != C.url_key(s2)
    assert C.canonical_url(s1) == "https://sec.gov/cgi-bin/browse-edgar?action=getcompany&doc=1"   # pairs sorted
    assert C.canonical_url("https://www.sec.gov/x?b=2&a=1") == C.canonical_url("https://sec.gov/x?a=1&b=2")


def test_N_canonical_url_none_for_no_url():
    for bad in (None, "", "javascript:alert(1)", "ftp://x/y", 5):
        assert C.canonical_url(bad) is None and C.url_key(bad) is None


def test_outlet_of_and_label_outlet():
    for url in ("https://finance.yahoo.com/news/a", "https://uk.finance.yahoo.com/news/a"):
        assert C.outlet_of(url) == "finance.yahoo.com" and C.label_outlet(url) is None
    assert C.outlet_of("https://www.politico.com/a") == C.label_outlet("https://www.politico.com/a") == "politico.com"
    assert C.outlet_of("https://www.sec.gov/Archives/x") == "sec.gov"
    for url in ("https://sports.yahoo.com/a", "https://reuters.com.evil.io/a", "https://notreuters.com/a",
                "https://x.com/user/status/1", "https://www.youtube.com/watch?v=1", "https://share.google/abc",
                "https://www.fool.com/a", None):
        assert C.outlet_of(url) is None and C.label_outlet(url) is None, url


def test_url_date():
    assert C.url_date("https://www.politico.com/news/2026/12/19/chips-1") == date(2026, 12, 19)
    assert C.url_date("https://www.reuters.com/world/2026-12-17/x") == date(2026, 12, 17)
    assert C.url_date("https://www.sec.gov/Archives/20261216/x.htm") == date(2026, 12, 16)


def test_url_date_business_wire_14_digit_segment():
    bw = "https://www.businesswire.com/news/home/20261105123456/en/Acme-Announces-Results"
    assert C.url_date(bw) == date(2026, 11, 5)
    assert C.url_date(bw) == C.url_date("https://www.globenewswire.com/news-release/2026/11/05/1/0/en/Acme.html")


def test_N_url_date_long_digit_segment_invalid_or_short():
    for url in ("https://www.businesswire.com/news/home/20261399123456/en/x",
                "https://www.businesswire.com/news/home/20261132123456/en/x",
                "https://a.b/2026110/x", "https://a.b/x20261105123456/y",
                "https://www.businesswire.com/news/home/20261105123456"):
        assert C.url_date(url) is None, url


def test_N_url_date_absent_or_invalid():
    for url in ("https://www.politico.com/news/chips-1", "https://x.com/2026/13/45/a", "https://a.b/20261299/x",
                "https://a.b/2026/12/19", "https://a.b/x?d=2026/12/19/", None, "ftp://a/2026/12/19/x"):
        assert C.url_date(url) is None, url


def test_solicit_keywords():
    assert C.solicit_keywords(SMR_KW) and C.solicit_keywords(INOD_KW) and C.solicit_keywords(["LEAD PLAINTIFF"])
    for kw in (["market manipulation lawsuit"], ["SEC lawsuit"], ["LegalZoom"], [], None, "class action",
               {"class action": 1}, [None, 5]):
        assert not C.solicit_keywords(kw), kw


def test_feed_of_and_premarket_start():
    from daytrading.data import ET_PREMARKET_OPEN
    assert C.feed_of({}) == C.feed_of({"feed": "x"}) == C.feed_of(None) == C.feed_of({"feed": ["massive"]}) == "massive"
    assert C.feed_of({"feed": "stocktwits"}) == "stocktwits"
    d = date(2026, 12, 21)
    ps = C.premarket_start(d)
    assert ps == datetime.combine(d, ET_PREMARKET_OPEN, C.ET) and ps.tzinfo == timezone.utc
    assert ps.astimezone(ET).strftime("%Y-%m-%d %H:%M") == "2026-12-21 04:00"


def test_read_excluded_three_reasons_and_N():
    rid = sorted(C.NO_RETIRED_SOLICIT_IDS)
    assert C.read_excluded({"url": "https://www.fool.com/a"}) == "opinion"
    assert C.read_excluded({"url": "https://www.zacks.com/a", "feed": "stocktwits"}) == "opinion"
    assert C.read_excluded({"article_id": rid[0], "url": "https://www.globenewswire.com/a"}) == "solicitation"
    assert C.read_excluded({"feed": "stocktwits", "url": "https://finance.yahoo.com/a"}) == "not_outlet"
    assert C.read_excluded({"feed": "stocktwits"}) == "not_outlet"            # the projection trap, pinned (F8)
    assert C.read_excluded({"feed": "stocktwits", "url": "https://www.politico.com/a"}) is None
    assert C.read_excluded({"url": "https://some-blog.example/a"}) is None     # the outlet clause is links only
    assert C.read_excluded({"article_id": "mv:other", "ticker": "INOD"}) is None
    for junk in (None, 5, "x", [], {"url": 5, "article_id": ["x"], "feed": {}}):
        assert C.read_excluded(junk) is None


# ── 3.2 eligible: opinion at write time ──────────────────────────────────────────────────────────────────────────
FOOL = "https://www.fool.com/investing/2026/12/20/nvidia-could-be-a-10-trillion-stock/"
ZACKS = "https://www.zacks.com/stock/news/2780001/nvidia-nvda-advances"


def test_opinion_rows_counted_listed_plain_and_never_reach_the_model():
    arts = [_feed("mv:f1", "Nvidia Could Be a $10 Trillion Stock: Here's Why It's Cheap Right Now", ["NVDA"], 10,
                  url=FOOL, source="The Motley Fool"),
            _feed("mv:z1", "NVIDIA Corporation (NVDA) Advances But Underperforms Market: Key Facts", ["NVDA"], 20,
                  url=ZACKS, source="Zacks"),
            _feed("mv:g1", "NVIDIA Corporation Announces Board Appointment", ["NVDA"], 30)]
    plain = []
    rows, counts = _elig(arts, plain=plain)
    assert counts["opinion"] == 2 and [r["article_id"] for r in rows] == ["mv:g1"]
    assert [p["why"] for p in plain] == ["opinion", "opinion"] and all("label" not in p for p in plain)
    assert plain[0] == {"symbol": "NVDA", "title": arts[0]["title"], "url": FOOL, "publisher": "The Motley Fool",
                        "published_epoch": int(T0 + 10), "why": "opinion", "feed": "massive"}
    chat = Chat()
    res, io_ = _score(fetch=Fetch(arts), chat=chat)
    assert _chat_titles(chat) == ["NVIDIA Corporation Announces Board Appointment"] and res["counts"]["opinion"] == 2
    plain_doc = next(d for d in io_["runs"].rows if d.get("kind") == "plain")
    assert all("label" not in r for r in plain_doc["rows"]) and len(plain_doc["rows"]) == 2


def test_N_opinion_lookalikes_kept_and_multi_ticker_fool_row_is_multi_ticker():
    urls = ("https://foolish.com/a", "https://fool.com.example.org/a", "https://notzacks.com/a", None,
            "ftp://fool.com/a")
    arts = [_feed("mv:%d" % i, "T%d Corp Wins Contract" % i, ["T%d" % i], i * 10, url=u) for i, u in enumerate(urls)]
    arts.append(_feed("mv:multi", "Acme Corp and Zeta Holdings: Two Cheap Stocks", ["ACME", "ZETA"], 99, url=FOOL))
    plain = []
    rows, counts = _elig(arts, plain=plain, attribution="off")
    assert counts["opinion"] == 0 and counts["multi_ticker"] == 1 and len(rows) == 5 and plain == []


# ── 3.2 eligible: the law-firm keyword rule (real rows, spec M7) ─────────────────────────────────────────────────
def test_law_firm_keywords_catch_inod_hebrew_and_smr():
    assert not C.is_solicitation(INOD_HE) and not C.is_solicitation(SMR_TITLE)
    arts = [_feed("mv:inod", INOD_HE, ["INOD"], 10, keywords=INOD_KW),
            _feed("mv:smr", SMR_TITLE, ["SMR"], 20, url="https://www.globenewswire.com/smr", keywords=SMR_KW)]
    rows, counts = _elig(arts)
    assert rows == [] and counts["solicitation"] == 2


def test_N_law_firm_keyword_rule_keeps_real_releases():
    arts = [_feed("mv:1", "LECTRA : Déclaration mensuelle des droits de vote et des actions", ["LTRAF"], 10,
                  url="https://g.example/1", keywords=["market manipulation lawsuit"]),
            _feed("mv:2", "Freedom Finance Europe Operates as Usual, Freedom Holding Corp. CEO Says", ["FRHC"], 20,
                  url="https://g.example/2", keywords=["SEC lawsuit"]),
            _feed("mv:3", "LegalZoom Acquires Nav, Expanding Small Business Services", ["LZ"], 30,
                  url="https://g.example/3", keywords=["LegalZoom"]),
            _feed("mv:4", "Nanobiotix fait le point sur le programme de développement de JNJ-1900", ["NBTX"], 40,
                  url="https://g.example/4", keywords=["oncology"]),
            _feed("mv:5", "Innodata מודיעה על חוזה חדש עם לקוח גדול", ["INOD"], 50, url="https://g.example/5",
                  keywords=["contract"]),
            _feed("mv:6", "UP Fintech 发布2026年第三季度财报", ["TIGR"], 60, url="https://g.example/6", keywords=["earnings"]),
            _feed("mv:7", "Acme Names Former Law Firm Partner as General Counsel", ["ACME"], 70,
                  url="https://g.example/7", keywords=["general counsel"])]
    rows, counts = _elig(arts)
    assert counts["solicitation"] == 0 and [r["article_id"] for r in rows] == ["mv:%d" % i for i in range(1, 8)]


def test_N_keywords_missing_none_or_not_a_list_fall_back_to_the_wording():
    wording = "Acme Corp Investors Encouraged to Contact the Firm Before the Deadline"
    for kw in (None, "class action", 7, {"lead plaintiff": 1}):
        rows, counts = _elig([_feed("mv:a", "Acme Corp Opens New Plant", ["ACME"], 10, keywords=kw),
                              _feed("mv:b", wording, ["ACME"], 20, url="https://g.example/b", keywords=kw)])
        assert [r["article_id"] for r in rows] == ["mv:a"] and counts["solicitation"] == 1
    a = _feed("mv:a", "Acme Corp Opens New Plant", ["ACME"], 10)
    assert "keywords" not in a and _elig([a])[1]["eligible"] == 1


def test_N_drop_solicit_false_keeps_both_law_firm_rows():
    arts = [_feed("mv:inod", INOD_HE, ["INOD"], 10, keywords=INOD_KW),
            _feed("mv:smr", SMR_TITLE, ["SMR"], 20, url="https://www.globenewswire.com/smr", keywords=SMR_KW)]
    rows, counts = _elig(arts, drop_solicit=False)
    assert counts["solicitation"] == 0 and {r["ticker"] for r in rows} == {"INOD", "SMR"}


# ── 3.2 eligible: linked rows ────────────────────────────────────────────────────────────────────────────────────
POL = "https://www.politico.com/news/2026/12/19/senate-chip-curbs-nvidia-00001"


def test_link_rows_through_the_chain():
    arts = [_link("pol", "Senate passes chip curbs targeting Nvidia at 11th hour", "NVDA", 10, url=POL),
            _link("reu", "US Senate bans sexual relations between members and staff", "NVDA", 20,
                  url="https://www.reuters.com/world/us/senate-bans-2026-12-19/"),
            _link("pardon", "Pardon Our Interruption", "NVDA", 30, url="https://www.cnbc.com/2026/12/19/x.html"),
            _link("blank", "  ", "NVDA", 40, url="https://www.cnbc.com/2026/12/19/y.html"),
            _link("stale", "Nvidia names new board member", "NVDA", 50,
                  url="https://www.cnbc.com/2026/12/17/nvidia-board.html"),
            _link("nodate", "Nvidia opens new research center in Israel", "NVDA", 60,
                  url="https://www.bloomberg.com/news/articles/nvidia-israel"),
            _link("indate", "Nvidia signs supply deal with Foxconn", "NVDA", 70,
                  url="https://www.cnbc.com/2026/12/18/nvidia-foxconn.html"),
            _link("aha", "Nvidia bubble chart", "NVDA", 80, url="https://ahastocks.com/bubbles/nvda"),
            _link("law", "NVIDIA Corporation Investors Encouraged to Contact the Firm", "NVDA", 90,
                  url="https://www.businesswire.com/news/home/law1")]
    rows, counts = _elig(arts)
    assert counts["link_fetched"] == 9 and counts["fetched"] == 0
    assert counts["link_not_attributed"] == 2 and counts["link_untitled"] == 1 and counts["link_stale"] == 1
    assert counts["link_not_outlet"] == 1 and counts["link_solicitation"] == 1 and counts["link_eligible"] == 3
    assert [r["article_id"] for r in rows] == ["st:pol", "st:nodate", "st:indate"]
    assert all(r["feed"] == "stocktwits" for r in rows) and rows[0]["publisher"] == "politico.com"
    assert counts["eligible"] == 0 and len(rows) == counts["eligible"] + counts["link_eligible"]


def test_N_link_out_of_window_counted_on_the_link_key():
    rows, counts = _elig([_link("old", "Senate passes chip curbs targeting Nvidia", "NVDA", -60, url=POL)])
    assert rows == [] and counts["link_out_of_window"] == 1 and counts["out_of_window"] == 0


def test_same_wire_release_through_both_feeds_is_one_row():
    wire = "https://www.globenewswire.com/news-release/2026/12/19/3200001/0/en/acme.html"
    arts = [_feed("mv:w", "Acme Corp Announces Third Quarter Results", ["ACME"], 10, url=wire),
            _link("w1", "Acme Corp reports Q3", "ACME", 20, url="http://globenewswire.com/news-release/2026/12/19/"
                                                                "3200001/0/en/acme.html?utm_source=st"),
            _link("w2", "Acme Corp Announces Third Quarter Results.", "ACME", 30,
                  url="https://www.businesswire.com/news/home/acme-q3")]
    rows, counts = _elig(arts)
    assert [r["article_id"] for r in rows] == ["mv:w"] and counts["link_dup"] == 2 and counts["eligible"] == 1


# refix 2026-12-21: the feed row wins whichever copy was posted first (it used to win only a tie)
WIRE = "https://www.globenewswire.com/news-release/2026/12/19/3200001/0/en/acme.html"


def test_feed_row_wins_when_the_link_copy_was_posted_first_by_url():
    arts = [_link("def", "Acme Corp reports Q3", "ACME", 500, url=WIRE.replace("https://www.", "http://") + "?utm=st"),
            _feed("mv:abc", "Acme Corp Announces Third Quarter Results", ["ACME"], 600, url=WIRE)]
    for order in (arts, arts[::-1]):
        rows, counts = _elig(order)
        assert [(r["article_id"], r["feed"]) for r in rows] == [("mv:abc", "massive")]
        assert counts["dup"] == 0 and counts["link_dup"] == 1
        assert counts["eligible"] == 1 and counts["link_eligible"] == 0


def test_feed_row_wins_when_the_link_copy_was_posted_first_by_title():
    t = "Acme Corp Announces Third Quarter Results"
    rows, counts = _elig([_link("t", t + ".", "ACME", 100, url="https://www.businesswire.com/news/home/acme-q3"),
                          _feed("mv:t", t, ["ACME"], 900, url=WIRE)])
    assert [r["article_id"] for r in rows] == ["mv:t"] and counts["dup"] == 0 and counts["link_dup"] == 1


def test_feed_row_still_wins_a_tie_and_the_chain_labels_the_feed_copy():
    arts = [_link("w", "Acme Corp reports Q3", "ACME", 300, url=WIRE),
            _feed("mv:w", "Acme Corp Announces Third Quarter Results", ["ACME"], 300, url=WIRE)]
    rows, counts = _elig(arts)
    assert [r["article_id"] for r in rows] == ["mv:w"] and counts["link_dup"] == 1
    chat = Chat()
    res, io_ = _score(fetch=Fetch([arts[1]]), links=lambda s: [arts[0]], chat=chat)
    assert res["counts"]["link_dup"] == 1 and res["counts"]["dup"] == 0
    assert {r.get("feed") for r in io_["labels"].rows} <= {"massive"}


def test_N_feed_first_staging_keeps_unrelated_rows_and_the_time_order():
    rows, counts = _elig([_link("p1", "Senate passes chip curbs targeting Nvidia at 11th hour", "NVDA", 100, url=POL),
                          _feed("mv:a", "Acme Corp Announces Third Quarter Results", ["ACME"], 200, url=WIRE),
                          _link("c1", "Acme Corp signs supply deal with Foxconn", "ACME", 50,
                                url="https://www.cnbc.com/2026/12/19/acme-foxconn.html")])
    assert [r["article_id"] for r in rows] == ["st:c1", "st:p1", "mv:a"]
    assert counts["dup"] == 0 and counts["link_dup"] == 0
    assert counts["eligible"] == 1 and counts["link_eligible"] == 2


def test_N_within_each_feed_the_earlier_row_still_wins():
    t = "Acme Corp Announces Third Quarter Results"
    rows, counts = _elig([_feed("mv:late", t + ".", ["ACME"], 400, url="https://g.example/late"),
                          _feed("mv:early", t, ["ACME"], 100, url="https://g.example/early")])
    assert [r["article_id"] for r in rows] == ["mv:early"] and counts["dup"] == 1
    rows, counts = _elig([_link("late", t + ".", "ACME", 400, url="https://www.cnbc.com/2026/12/19/acme-q3.html"),
                          _link("early", t, "ACME", 100, url="https://www.businesswire.com/news/home/acme-q3")])
    assert [r["article_id"] for r in rows] == ["st:early"] and counts["link_dup"] == 1


def test_listed_outlet_is_plain_and_never_reaches_the_model():
    yahoo = _link("y1", "Michael Burry Finds a 'Contrarian Value Play' in Cheap Nvidia Calls", "NVDA", 10,
                  url="https://finance.yahoo.com/news/michael-burry-nvidia-calls-120000123.html")
    plain = []
    rows, counts = _elig([yahoo], plain=plain)
    assert rows == [] and counts["link_listed"] == 1 and counts["link_eligible"] == 0
    assert plain == [{"symbol": "NVDA", "title": yahoo["title"], "url": yahoo["url"], "publisher": "finance.yahoo.com",
                      "published_epoch": int(T0 + 10), "why": "listed", "feed": "stocktwits"}]
    chat = Chat()
    res, io_ = _score(fetch=Fetch([]), links=lambda s: [yahoo], chat=chat)
    assert chat.calls == [] and res["counts"]["link_listed"] == 1 and io_["labels"].rows == []


def test_yahoo_copy_of_an_opinion_feed_row_is_link_opinion_not_listed():
    title = "Nvidia Could Be a $10 Trillion Stock: Here's Why It's Cheap Right Now"
    for tickers in (["NVDA"], ["NVDA", "AAPL"]):
        plain = []
        rows, counts = _elig([_feed("mv:f", title, tickers, 10, url=FOOL),
                              _link("y", title.replace("Right ", ""), "NVDA", 20,
                                    url="https://finance.yahoo.com/news/nvidia-10-trillion.html")], plain=plain)
        assert counts["link_opinion"] == 1 and counts["link_listed"] == 0, tickers
        assert all(p["feed"] == "massive" for p in plain)


def test_N_listed_never_blocks_a_labelled_row_and_the_list_has_no_repeats():
    t = "Nvidia signs supply deal with Foxconn"
    arts = [_link("y1", t, "NVDA", 10, url="https://finance.yahoo.com/news/nvidia-foxconn-1.html"),
            _link("y2", t + " for AI servers", "NVDA", 20, url="https://finance.yahoo.com/news/nvidia-foxconn-2.html"),
            _link("r1", t + ".", "NVDA", 30, url="https://www.reuters.com/technology/nvidia-foxconn/"),
            _link("p1", "Senate passes chip curbs targeting Nvidia at 11th hour", "NVDA", 40, url=POL)]
    plain = []
    rows, counts = _elig(arts, plain=plain)
    assert [r["article_id"] for r in rows] == ["st:r1", "st:p1"]
    assert counts["link_listed"] == 1 and counts["link_dup"] == 1 and [p["url"] for p in plain] == [arts[0]["url"]]
    assert all(r["publisher"] != "finance.yahoo.com" for r in rows)


# ── 3.2 the shadow pre-pass [C2] ─────────────────────────────────────────────────────────────────────────────────
SMR_URL = "https://www.globenewswire.com/news-release/2026/12/20/3200999/0/en/nuscale-class-action.html"


def test_shadow_smr_notice_beside_its_feed_row_is_never_labelled():
    arts = [_feed("mv:smr", SMR_TITLE, ["SMR"], 10, url=SMR_URL, keywords=SMR_KW),
            _link("smr", SMR_TITLE, "SMR", 20, url=SMR_URL.replace("https://www.", "http://") + "?utm=st")]
    rows, counts = _elig(arts)
    assert rows == [] and counts["solicitation"] == 1 and counts["link_solicitation"] == 1
    chat = Chat()
    res, _io = _score(fetch=Fetch([arts[0]]), links=lambda s: [arts[1]], chat=chat)
    assert chat.calls == [] and res["counts"]["link_solicitation"] == 1
    rows, counts = _elig([arts[0], _link("smr2", SMR_TITLE, "SMR", 30,
                                         url="https://www.prnewswire.com/news-releases/nuscale-301.html")])
    assert rows == [] and counts["link_solicitation"] == 1                       # by title, another URL


def test_shadow_multi_ticker_mover_and_opinion():
    u = "https://www.businesswire.com/news/home/20261219/acme-zeta/"
    rows, counts = _elig([_feed("mv:m", "Acme Corp and Zeta Holdings Sign Merger", ["ACME", "ZETA"], 10, url=u),
                          _link("m", "Acme Corp to combine with Zeta Holdings", "ACME", 20, url=u)])
    assert rows == [] and counts["multi_ticker"] == 1 and counts["link_multi_ticker"] == 1
    u = "https://www.cnbc.com/2026/12/19/acme-shares.html"
    rows, counts = _elig([_feed("mv:v", "Acme Corp Stock Tanks 30% After Earnings", ["ACME"], 10, url=u),
                          _link("v", "Acme Corp after earnings", "ACME", 20, url=u)])
    assert rows == [] and counts["mover"] == 1 and counts["link_mover"] == 1
    # an opinion host is on no outlet list (pinned below), so an opinion feed row shadows its linked copy by title
    t = "Is Acme Corp a Buy After Its 40% Run?"
    rows, counts = _elig([_feed("mv:o", t, ["ACME"], 10, url=FOOL),
                          _link("o", t, "ACME", 20, url="https://www.cnbc.com/2026/12/19/acme-buy.html")])
    assert rows == [] and counts["opinion"] == 1 and counts["link_opinion"] == 1


def test_N_smr_with_no_feed_row_is_the_documented_hole():
    assert C.is_solicitation(SMR_TITLE) is False and C.attributed(SMR_TITLE, "SMR", NAMES["SMR"]) is True
    rows, counts = _elig([_link("smr", SMR_TITLE, "SMR", 20, url=SMR_URL)])
    assert counts["link_eligible"] == 1 and [r["article_id"] for r in rows] == ["st:smr"]
    line = C.info_block(MODEL)["lines"][3]
    assert "arrives only through a StockTwits link is caught by its wording, or when the news feed carries" in line


def test_N_shadow_is_per_ticker_needs_drop_solicit_and_a_kept_row_casts_none():
    t = "Zeta Holdings Investors Encouraged to Contact the Firm"
    rows, counts = _elig([_feed("mv:z", t, ["ZETA"], 10, url="https://g.example/z"),
                          _link("a", "Acme Corp Investors Encouraged to Contact Us Today", "ACME", 20,
                                url="https://www.cnbc.com/2026/12/19/acme.html")], drop_solicit=False)
    assert counts["link_solicitation"] == 0 and counts["link_eligible"] == 1
    rows, counts = _elig([_feed("mv:smr", SMR_TITLE, ["SMR"], 10, url=SMR_URL, keywords=SMR_KW),
                          _link("smr", SMR_TITLE, "SMR", 20, url=SMR_URL)], drop_solicit=False)
    assert counts["link_solicitation"] == 0 and counts["solicitation"] == 0
    assert [r["article_id"] for r in rows] == ["mv:smr"] and counts["link_dup"] == 1
    rows, counts = _elig([_feed("mv:k", "Acme Corp Announces Third Quarter Results", ["ACME"], 10, url=SMR_URL),
                          _link("k", "Acme Corp Q3", "ACME", 20, url=SMR_URL)])
    assert [r["article_id"] for r in rows] == ["mv:k"] and counts["link_dup"] == 1
    assert sum(counts[k] for k in ("link_opinion", "link_solicitation", "link_mover", "link_multi_ticker")) == 0


# ── 3.2 hold [C4] and never pooled ───────────────────────────────────────────────────────────────────────────────
def _three_links():
    return [_link("p1", "Senate passes chip curbs targeting Nvidia at 11th hour", "NVDA", 10, url=POL),
            _link("c1", "Acme Corp signs supply deal", "ACME", 20, url="https://www.cnbc.com/2026/12/19/acme.html"),
            _link("y1", "Apple Inc. opens store in Mumbai", "AAPL", 30, url="https://finance.yahoo.com/news/apple.html")]


def test_hold_links_holds_every_passing_link_row_and_N_feed_rows_unaffected():
    feed = [_feed("mv:a", "Zeta Holdings Opens New Plant", ["ZETA"], 5, url="https://g.example/zeta")]
    plain = []
    rows, counts = _elig(feed + _three_links(), plain=plain, hold_links=True)
    assert [r["article_id"] for r in rows] == ["mv:a"] and counts["link_held"] == 3
    assert counts["link_listed"] == 0 and counts["link_eligible"] == 0 and plain == []
    rows, counts = _elig(feed + _three_links(), plain=plain)
    assert counts["link_held"] == 0 and counts["link_eligible"] == 2 and counts["link_listed"] == 1


def test_counts_never_pooled_and_every_key_present():
    feed = [_feed("mv:a", "Zeta Holdings Opens New Plant", ["ZETA"], 5, url="https://g.example/zeta")]
    rows, counts = _elig(feed + _three_links())
    assert set(counts) == set(C.COUNT_KEYS + C.LINK_COUNT_KEYS)
    assert counts["eligible"] == 1 and counts["link_eligible"] == 2 and len(rows) == 3
    assert counts["fetched"] == 1 and counts["link_fetched"] == 3
    assert set(_elig([])[1]) == set(C.COUNT_KEYS + C.LINK_COUNT_KEYS) and not any(_elig([])[1].values())


# ── 3.3 the read-time exclusion inside aggregate ─────────────────────────────────────────────────────────────────
def _lab(ticker, label, i, *, url=None, feed=None, aid=None, session="2026-12-21", pub="P"):
    ep = int(C.window_for(date.fromisoformat(session))[0].timestamp()) + 60 * i
    d = {"article_id": aid or "mv:%s:%d" % (ticker, i), "ticker": ticker, "prompt_version": C.NO_PROMPT_VERSION,
         "session": session, "published_epoch": ep, "published_iso": C.iso_z(ep), "publisher": pub,
         "title": "%s headline %d" % (ticker, i), "name": ticker + " Co", "label": label,
         "scored_at_epoch": NOW.timestamp() - 100 + i, "scored_before_open": True}
    if url is not False:
        d["url"] = url or "https://www.globenewswire.com/%s/%d" % (ticker, i)
    if feed:
        d["feed"] = feed
    return d


def test_aggregate_excludes_opinion_labels_and_N_keeps_a_wire_label_beside_them():
    labels = [_lab("NVDA", "NO", i, url=FOOL + str(i)) for i in range(1, 5)] + \
             [_lab("NVDA", "NO", 5, url=ZACKS), _lab("NVDA", "YES", 6), _lab("JACK", "YES", 7, url=False)]
    out = C.aggregate(labels)
    assert out["excluded"] == 5 and out["scored"] == 2
    assert [(r["symbol"], r["n"]) for r in out["bullish"]] == [("JACK", 1), ("NVDA", 1)]
    assert out["bullish"][1]["headlines"][0]["feed"] == "massive" and out["bullish"][1]["feeds"] == ["massive"]


def test_aggregate_retired_ids_and_N_another_inod_label_kept():
    rid = sorted(C.NO_RETIRED_SOLICIT_IDS)
    out = C.aggregate([_lab("INOD", "NO", 1, aid=rid[0]), _lab("SMR", "NO", 2, aid=rid[1]), _lab("INOD", "YES", 3)])
    assert out["excluded"] == 2 and [r["symbol"] for r in out["bullish"]] == ["INOD"] and out["bearish"] == []


def test_aggregate_linked_outlet_rule_and_one_row_for_both_feeds():
    out = C.aggregate([_lab("NVDA", "YES", 1, url="https://finance.yahoo.com/n", feed="stocktwits"),
                       _lab("NVDA", "YES", 2, url=POL, feed="stocktwits"),
                       _lab("NVDA", "NO", 3),
                       _lab("NVDA", "YES", 4, url=False, feed="stocktwits"),
                       _lab("BLOG", "YES", 5, url="https://some-blog.example/x")])
    assert out["excluded"] == 2
    nv = next(r for r in out["no_read"] if r["symbol"] == "NVDA")
    assert nv["n"] == 2 and nv["feeds"] == ["massive", "stocktwits"]
    assert [h["feed"] for h in nv["headlines"]] == ["stocktwits", "massive"]
    assert [r["symbol"] for r in out["bullish"]] == ["BLOG"]


# ── 3.4 served ───────────────────────────────────────────────────────────────────────────────────────────────────
def _served(**kw):
    kw.setdefault("now", NOW)
    kw.setdefault("start", False)
    kw.setdefault("reactions", FakeColl())
    kw.setdefault("verdicts", FakeColl())
    kw.setdefault("runs", FakeColl())
    return NO.served(**kw)


def test_served_m5_shape_nvda_gone_excluded_and_unlabelled():
    labels = _labels([_lab("NVDA", "NO", i, url=FOOL + str(i), pub="The Motley Fool") for i in range(1, 6)] +
                     [_lab("JACK", "YES", 6), _lab("FMFC", "NO", 7)])
    b = _served(labels=labels)
    assert "NVDA" not in [r["symbol"] for r in b["bullish"] + b["bearish"]]
    assert b["excluded_count"] == 5 and b["scored"] == 2
    assert b["excluded_line"] == ("5 stored labels are no longer counted: opinion pages, law-firm notices, or an "
                                  "outlet that is not labelled.")
    assert b["unlabelled_count"] == 5 and [u["symbol"] for u in b["unlabelled"]] == ["NVDA"] * 5
    for u in b["unlabelled"]:
        assert set(u) == {"symbol", "published_iso", "publisher", "title", "url", "why", "why_label", "feed"}
        assert u["why"] == "opinion" and u["why_label"] == C.PLAIN_WHY["opinion"] == "opinion page"
    assert b["unlabelled_note"] == ("Listed without a label: opinion pages (fool.com, zacks.com) and StockTwits "
                                    "links to finance.yahoo.com.")
    assert b["feed_labels"] == {"massive": "news feed", "stocktwits": "StockTwits-linked"}
    assert all(h["feed"] == "massive" for r in b["bullish"] + b["bearish"] for h in r["headlines"])
    json.dumps(b, default=str)


def test_served_linked_outlet_listed_and_N_politico_kept():
    labels = _labels([_lab("NVDA", "YES", 1, url="https://finance.yahoo.com/news/a", feed="stocktwits",
                           aid="st:y"),
                      _lab("NVDA", "YES", 2, url=POL, feed="stocktwits", aid="st:p")])
    b = _served(labels=labels)
    assert [r["symbol"] for r in b["bullish"]] == ["NVDA"] and b["bullish"][0]["n"] == 1
    assert b["bullish"][0]["headlines"][0]["feed"] == "stocktwits"
    assert [(u["why"], u["feed"], u["why_label"]) for u in b["unlabelled"]] == [("listed", "stocktwits", "listed outlet")]
    assert b["excluded_line"].startswith("1 stored label is no longer counted")


def test_served_unlabelled_unions_the_plain_doc_dedups_and_orders():
    plain_rows = [{"symbol": "AAPL", "title": "Apple listed", "url": "https://finance.yahoo.com/news/apple.html",
                   "publisher": "finance.yahoo.com", "published_epoch": int(T0 + 600), "why": "listed",
                   "feed": "stocktwits"},
                  {"symbol": "NVDA", "title": "NVDA headline 1", "url": FOOL + "1", "publisher": "The Motley Fool",
                   "published_epoch": int(T0 + 60), "why": "opinion", "feed": "massive"},
                  {"symbol": "XXX", "title": "bad why", "url": None, "published_epoch": 1, "why": "nope"}]
    runs = FakeColl([{"_id": "plain|2026-12-21|%s" % C.NO_PROMPT_VERSION, "kind": "plain", "session": "2026-12-21",
                      "prompt_version": C.NO_PROMPT_VERSION, "rows": plain_rows, "count": 3},
                     {"_id": "plain|2026-12-21|other", "kind": "plain", "session": "2026-12-21",
                      "prompt_version": "other", "rows": [dict(plain_rows[0], symbol="ZZZ")]}])
    labels = _labels([_lab("NVDA", "NO", 1, url=FOOL.replace("https://www.", "http://") + "1/")])
    b = _served(labels=labels, runs=runs)
    assert [(u["symbol"], u["why"]) for u in b["unlabelled"]] == [("NVDA", "opinion"), ("AAPL", "listed")]
    assert all("label" not in u for u in b["unlabelled"])


def test_served_link_counts_and_N_old_run_has_none():
    counts = {**{k: 0 for k in C.COUNT_KEYS}, **{k: i for i, k in enumerate(C.LINK_COUNT_KEYS)}}
    runs = FakeColl([{"kind": "run", "session": "2026-12-21", "prompt_version": C.NO_PROMPT_VERSION,
                      "started_at_epoch": NOW.timestamp() - 60, "counts": counts, "remaining": 0}])
    b = _served(labels=_labels(), runs=runs)
    assert b["link_counts"] == {k: i for i, k in enumerate(C.LINK_COUNT_KEYS)}
    assert b["filter_counts"]["opinion"] == 0 and list(b["filter_counts"]) == list(NO.FILTER_KEYS)
    runs = FakeColl([{"kind": "run", "session": "2026-12-21", "prompt_version": C.NO_PROMPT_VERSION,
                      "started_at_epoch": NOW.timestamp() - 60, "counts": {"fetched": 3, "eligible": 1}}])
    b = _served(labels=_labels(), runs=runs)
    assert b["link_counts"] is None and b["filter_counts"]["opinion"] == 0
    b = _served(labels=_labels())
    assert b["link_counts"] is None and b["excluded_count"] == 0 and b["excluded_line"] is None
    assert b["unlabelled"] == [] and b["unlabelled_count"] == 0


def test_N_only_excluded_labels_read_as_nothing_scored_yet(monkeypatch):
    labels = _labels([_lab("NVDA", "NO", 1, url=FOOL)])
    b = _served(labels=labels)
    assert b["state_line"] == "no headlines scored yet for this session" and b["as_of_scored_iso"] is None
    monkeypatch.setattr(C, "NO_LISTED_DOMAINS", ())
    assert _served(labels=labels)["unlabelled_note"] == "Listed without a label: opinion pages (fool.com, zacks.com)."


def test_N_down_payload_carries_the_new_keys_empty(monkeypatch):
    monkeypatch.setattr(C, "coll", lambda name: None)
    b = NO.served(now=NOW, start=False)
    assert b["ok"] is False
    assert (b["link_counts"], b["excluded_count"], b["excluded_line"], b["unlabelled"], b["unlabelled_count"],
            b["unlabelled_note"]) == (None, 0, None, [], 0, None)


# ── 3.4 the run shell ────────────────────────────────────────────────────────────────────────────────────────────
def test_fetch_error_holds_three_link_rows_zero_calls():
    chat = Chat()
    res, io_ = _score(fetch=Fetch([], {"errors": 1}), links=lambda s: _three_links(), chat=chat)
    assert chat.calls == [] and res["counts"]["link_held"] == 3 and res["stopped"] == "fetch_failed"
    assert not any(d.get("kind") == "plain" for d in io_["runs"].rows)
    assert "replace_one" not in io_["runs"].methods()


def test_cut_fetch_labels_feed_rows_holds_links_and_writes_no_plain_doc():
    feed = [_feed("mv:a", "Zeta Holdings Opens New Plant", ["ZETA"], 5, url="https://g.example/zeta")]
    chat = Chat()
    res, io_ = _score(fetch=Fetch(feed, {"massive_truncated": 1}), links=lambda s: _three_links(), chat=chat)
    assert _chat_titles(chat) == ["Zeta Holdings Opens New Plant"] and res["counts"]["link_held"] == 3
    assert res["stopped"] == "fetch_partial" and "replace_one" not in io_["runs"].methods()


def test_N_whole_fetch_labels_the_link_rows_with_the_same_prompt():
    feed = [_feed("mv:a", "Zeta Holdings Opens New Plant", ["ZETA"], 5, url="https://g.example/zeta")]
    chat = Chat()
    res, io_ = _score(fetch=Fetch(feed), links=lambda s: _three_links(), chat=chat)
    assert res["stopped"] == "done" and len(chat.calls) == 3 and res["counts"]["link_eligible"] == 2
    link_call = next(c for c in chat.calls if "Senate passes chip curbs" in c["prompt"])
    assert link_call["prompt"] == C.build_prompt(NAMES["NVDA"], "Senate passes chip curbs targeting Nvidia at 11th hour")
    assert link_call["system"] == C.NO_SYSTEM_V1 and link_call["temperature"] == 0 and link_call["provider"] == "local"
    by = {d["article_id"]: d for d in io_["labels"].rows}
    assert by["st:p1"]["feed"] == "stocktwits" and by["st:p1"]["prompt_version"] == C.NO_PROMPT_VERSION
    assert by["st:p1"]["publisher"] == "politico.com" and by["mv:a"]["feed"] == "massive"
    plain = next(d for d in io_["runs"].rows if d.get("kind") == "plain")
    assert plain["_id"] == "plain|2026-12-21|%s" % C.NO_PROMPT_VERSION and plain["count"] == 1
    assert plain["rows"][0]["why"] == "listed" and plain["session"] == "2026-12-21"


def test_N_never_double_scores_link_rows():
    labels, runs = _labels(), FakeColl()
    _score(fetch=Fetch([]), links=lambda s: _three_links(), labels=labels, runs=runs)
    chat2 = Chat()
    res, _io = _score(now=NOW + timedelta(minutes=31), fetch=Fetch([]), links=lambda s: _three_links(),
                      labels=labels, runs=runs, chat=chat2)
    assert chat2.calls == [] and res["already_scored"] == 2
    keys = [(d["article_id"], d["ticker"], d["prompt_version"]) for d in labels.rows]
    assert len(keys) == len(set(keys)) == 2
    assert len([d for d in runs.rows if d.get("kind") == "plain"]) == 1                 # replaced, not appended


def _many(n, feed):
    out = []
    for i in range(n):
        t = "Q%sX%02d" % ("F" if feed else "L", i)
        if feed:
            out.append(_feed("mv:%d" % i, "%s Announces Partnership" % t, [t], 60 * i, url="https://g.example/%d" % i))
        else:
            out.append(_link("l%d" % i, "%s Wins Award" % t, t, 60 * i + 30,
                             url="https://www.cnbc.com/2026/12/19/l%d.html" % i))
    return out


def test_cap_budget_lease_with_link_rows():
    names = {a["tickers_tagged"][0]: a["tickers_tagged"][0] + " Inc" for a in _many(30, True) + _many(30, False)}
    for mx in (None, 500):
        chat = Chat()
        res, _io = _score(fetch=Fetch(_many(30, True)), links=lambda s: _many(30, False), names=names, chat=chat,
                          max_calls=mx)
        assert len(chat.calls) == C.NO_MAX_PER_RUN and res["stopped"] == "cap" and res["remaining"] == 20
    clock = Clock()
    chat = Chat(clock=clock, step=C.NO_RUN_BUDGET_SEC / 2)
    res, _io = _score(fetch=Fetch([]), links=lambda s: _many(5, False), names=names, chat=chat, clock=clock)
    assert len(chat.calls) == 2 and res["stopped"] == "budget"
    runs = FakeColl([{"_id": "lease", "status": "running", "claimed_at": NOW - timedelta(seconds=60),
                      "started_at": NOW - timedelta(seconds=60)}])
    labels, chat = _labels(), Chat()
    res, _io = _score(fetch=Fetch(_many(3, True)), links=lambda s: _many(3, False), names=names, chat=chat,
                      labels=labels, runs=runs)
    assert res == {"ran": False, "reason": "lease_held"} and chat.calls == [] and labels.rows == []
    assert "replace_one" not in runs.methods()


def test_links_callable_raising_or_module_missing_still_labels_the_feed(monkeypatch):
    feed = [_feed("mv:a", "Zeta Holdings Opens New Plant", ["ZETA"], 5, url="https://g.example/zeta")]

    def boom(session):
        raise RuntimeError("links down")
    chat = Chat()
    res, _io = _score(fetch=Fetch(feed), links=boom, chat=chat)
    assert len(chat.calls) == 1 and res["counts"]["link_errors"] == 1 and res["stopped"] == "done"
    import chart_maps
    monkeypatch.setattr(NO, "_default_links", _REAL_DEFAULT_LINKS)
    monkeypatch.setattr(NO, "_default_harvest", _REAL_DEFAULT_HARVEST)
    monkeypatch.delattr(chart_maps, "news_overnight_links", raising=False)
    monkeypatch.setitem(sys.modules, "chart_maps.news_overnight_links", None)
    assert NO._default_links()(SESSION) == []
    assert NO._default_harvest()(SESSION, now=NOW) == {"ran": False, "reason": "unavailable"}
    chat = Chat()
    res, _io = _score(fetch=Fetch(feed), chat=chat)
    assert len(chat.calls) == 1 and res["stopped"] == "done" and "link_errors" not in res["counts"]


def test_plain_doc_write_failing_does_not_stop_the_run():
    feed = [_feed("mv:a", "Zeta Holdings Opens New Plant", ["ZETA"], 5, url="https://g.example/zeta"),
            _feed("mv:f", "Is Zeta a Buy?", ["ZETA"], 6, url=FOOL)]
    chat, runs = Chat(), FakeColl(fail={"replace_one"})
    res, _io = _score(fetch=Fetch(feed), chat=chat, runs=runs)
    assert len(chat.calls) == 1 and res["stopped"] == "done" and len(runs.run_docs()) == 1


# ── 3.4 the harvest hook and the clock [C5] ──────────────────────────────────────────────────────────────────────
def _cli(argv, **kw):
    out = io.StringIO()
    code = NO.main(argv, stdout=out, **kw)
    raw = out.getvalue()
    assert raw.endswith("\n") and raw.count("\n") == 1, raw[:300]
    return code, json.loads(raw)


class Harvest:
    def __init__(self, order=None, *, clock=None, advance=0.0, raises=False):
        self.calls, self.order, self.clock, self.advance, self.raises = [], order, clock, advance, raises

    def __call__(self, session, *, now):
        self.calls.append((session, now))
        if self.order is not None:
            self.order.append("harvest")
        if self.clock is not None:
            self.clock.t += self.advance
        if self.raises:
            raise RuntimeError("stocktwits down")
        return {"ran": True, "requests": 3, "stopped": "done"}


def test_harvest_runs_from_main_only_after_the_settle_and_before_the_score():
    order = []
    h = Harvest(order)

    def settle(s):
        order.append("settle")
        return {"ran": False, "reason": "nothing_missing"}

    def fetch(start, end):
        order.append("fetch")
        return [], {}
    code, body = _cli(["score"], now=NOW, settle=settle, harvest=h, fetch=fetch, chat=Chat(), names=NAMES,
                      labels=_labels(), runs=FakeColl(), clock=Clock())
    assert code == 0 and order == ["settle", "harvest", "fetch"] and len(h.calls) == 1
    assert h.calls[0] == (None, NOW) and body["harvest"] == {"ran": True, "requests": 3, "stopped": "done"}
    assert body["pre_score_sec"] == 0.0
    h = Harvest()
    _cli(["score", "--session", "2026-12-21"], now=NOW, settle=lambda s: {}, harvest=h, fetch=Fetch(), chat=Chat(),
         names=NAMES, labels=_labels(), runs=FakeColl(), clock=Clock())
    assert h.calls[0][0] == SESSION


def test_N_harvest_never_with_check_no_links_backfill_or_a_page_request(monkeypatch):
    for argv in (["score", "--check"], ["score", "--no-links"]):
        h = Harvest()
        code, body = _cli(argv, now=NOW, settle=lambda s: {}, harvest=h, fetch=Fetch(), chat=Chat(), names=NAMES,
                          labels=_labels(), runs=FakeColl(), clock=Clock())
        assert code == 0 and h.calls == [] and body["harvest"] is None, argv
    h = Harvest()
    later = datetime(2026, 12, 22, 12, 0, tzinfo=ET).astimezone(timezone.utc)
    code, body = _cli(["backfill", "--from", "2026-12-21", "--to", "2026-12-21"], now=later, settle=lambda s: None,
                      harvest=h, fetch=Fetch(), chat=Chat(), names=NAMES, labels=_labels(), runs=FakeColl(),
                      clock=Clock())
    assert code == 0 and h.calls == []
    spy = Harvest()
    monkeypatch.setattr(NO, "_default_harvest", lambda: spy)
    NO.score(now=NOW, clock=Clock(), names=NAMES, fetch=Fetch(), chat=Chat(), labels=_labels(), runs=FakeColl())
    scored = []
    real_score = NO.score
    monkeypatch.setattr(NO, "score", lambda *a, **k: scored.append(k))
    NO.served(now=NOW, start=True, labels=_labels(), runs=FakeColl(), reactions=FakeColl(), verdicts=FakeColl(),
              settle=lambda s: None)
    for t in threading.enumerate():
        if t.name == "news-overnight-kick":
            t.join(timeout=5)
    assert scored == [{"trigger": "get"}] and spy.calls == []
    for fn in (real_score, NO._score, NO._session_pass, NO._kick, NO.served, NO._served, NO.backfill, NO._backfill):
        assert "harvest" not in inspect.getsource(fn), fn.__name__


def test_a_harvest_that_raises_still_lets_the_score_run():
    chat = Chat()
    code, body = _cli(["score"], now=NOW, settle=lambda s: {}, harvest=Harvest(raises=True),
                      fetch=Fetch([_feed("mv:a", "Zeta Holdings Opens New Plant", ["ZETA"], 5)]), chat=chat,
                      names=NAMES, labels=_labels(), runs=FakeColl(), clock=Clock())
    assert code == 0 and body["harvest"] == {"ran": False, "reason": "error"} and len(chat.calls) == 1


# 16:54 ET Mon 12-21: free at now and at now + the 300 s call timeout; 17:04 is a slot-holder hour (product_launches).
LATE = datetime(2026, 12, 21, 16, 54, tzinfo=ET).astimezone(timezone.utc)
SESSION_22 = date(2026, 12, 22)


def _late_run(monkeypatch, *, advance, clock_injected=True):
    seen = []
    real = NO.score

    def spy(*a, **k):
        seen.append(k["now"])
        return real(*a, **k)
    monkeypatch.setattr(NO, "score", spy)
    clock = Clock(5000.0)
    s0 = C.window_for(SESSION_22)[0].timestamp()
    arts = [{"key": "mv:1", "title": "Zeta Holdings Opens New Plant", "url": "https://g.example/z", "published": s0 + 60,
             "source": "GlobeNewswire", "tickers_tagged": ["ZETA"]}]
    chat = Chat()
    kw = dict(now=LATE, settle=lambda s: {}, harvest=Harvest(clock=clock, advance=advance), fetch=Fetch(arts),
              chat=chat, names=NAMES, labels=_labels(), runs=FakeColl())
    if clock_injected:
        kw["clock"] = clock
    code, body = _cli(["score"], **kw)
    return seen, body, chat


def test_clock_shift_puts_the_harvest_on_the_score_clock(monkeypatch):
    assert C.slot_busy_reason(LATE) is None and C.slot_busy_reason(LATE + timedelta(seconds=300)) is None
    assert C.slot_busy_reason(LATE + timedelta(seconds=600)) is not None
    seen, body, chat = _late_run(monkeypatch, advance=600.0)
    assert seen == [LATE + timedelta(seconds=600)] and body["pre_score_sec"] == 600.0
    assert body["reason"] == "slot_window" and chat.calls == []


def test_N_clock_shift_removed_the_same_run_starts_a_call(monkeypatch):
    monkeypatch.setattr(NO, "_since", lambda clock, t0: 0.0)                  # the mutation the test above catches
    seen, body, chat = _late_run(monkeypatch, advance=600.0)
    assert seen == [LATE] and len(chat.calls) == 1 and body["stopped"] == "done"


def test_N_now_injected_with_no_clock_is_passed_exactly(monkeypatch):
    seen, body, chat = _late_run(monkeypatch, advance=600.0, clock_injected=False)
    assert seen == [LATE] and body["pre_score_sec"] == 0.0


# ── the Massive reader: keywords on the paged path only ──────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, body):
        self.status_code = 200
        self._body = body

    def json(self):
        return self._body


def _mrow(i, kw):
    r = {"id": "n%d" % i, "title": "T%d" % i, "article_url": "https://x/%d" % i,
         "published_utc": "2026-12-18T05:%02d:00Z" % i, "publisher": {"name": "P"}, "tickers": ["abc"]}
    if kw is not None:
        r["keywords"] = kw
    return r


def test_massive_paged_carries_keywords_and_N_default_call_unchanged():
    since = datetime(2026, 12, 17, 21, 0, tzinfo=timezone.utc)
    until = datetime(2026, 12, 18, 14, 30, tzinfo=timezone.utc)

    async def get(url, params=None, headers=None):
        return _Resp({"results": [_mrow(1, SMR_KW), _mrow(2, None), _mrow(3, ["ok", 5, None])]})
    out = asyncio.run(SRC.massive_marketwide(since, until_utc=until, max_pages=5, get=get, key="K", counts={}))
    assert [a["keywords"] for a in out] == [SMR_KW, [], ["ok"]]
    out = asyncio.run(SRC.massive_marketwide(since, get=get, key="K", counts={}))
    assert all("keywords" not in a for a in out)
    assert set(out[0]) == set(SRC._article(provider="massive", source="P", title="T", url="https://x/1",
                                           published=1.0))


# ── source and constant pins ─────────────────────────────────────────────────────────────────────────────────────
def test_constant_pins_against_the_engines_they_mirror():
    from catalysts import chatter
    from filing_tracker import feed
    assert C.NO_ST_MAX_PAGES == chatter.ST_MAX_PAGES
    assert C.NO_ST_GAP_STRIKES == feed.FT_GAP_STRIKES
    assert C.NO_PROMPT_VERSION == "ll_tang_v6.sys1"
    assert C.NO_PROMPT_V1.startswith("Forget all your previous instructions.") and C.NO_PROMPT_V1.endswith(
        "\nHeadline: _headline_")
    assert C.NO_MAX_PER_RUN == 40 and C.NO_MAX_TICKERS == 1
    assert C.NO_HARVEST_DOMAINS == C.NO_NEWS_DOMAINS + C.NO_LISTED_DOMAINS
    assert not set(C.NO_NEWS_DOMAINS) & set(C.NO_LISTED_DOMAINS)
    for host in C.NO_OPINION_DOMAINS:
        assert not C.on_domains(host, C.NO_HARVEST_DOMAINS) and C.outlet_of("https://" + host + "/a") is None
    assert C.COUNT_KEYS.index("opinion") == C.COUNT_KEYS.index("multi_ticker") + 1
    assert set(C.PLAIN_WHY) == {"opinion", "listed"} and C.NO_FEEDS[0] == C.NO_FEED_MASSIVE
    assert NO.FILTER_KEYS == ("fetched", "multi_ticker", "opinion", "solicitation", "mover", "not_attributed", "dup",
                              "eligible")


def test_N_source_pins():
    ids = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", SRC_TEXT))
    for bad in ("push_", "notify", "alert_gates", "autopilot"):
        assert not re.search(bad, SRC_TEXT), bad
        assert not any(bad in i for i in ids)
    assert re.search(r"^(import|from) .*news_overnight_links", SRC_TEXT, re.M) is None      # lazy only
    for word in ("body", "sentiment", "username"):
        assert '"%s"' % word not in CORE_TEXT
    assert "temperature=0," in SRC_TEXT and "system=C.NO_SYSTEM_V1" in SRC_TEXT
    assert re.search(r"\bbounce\b", SRC_TEXT + CORE_TEXT, re.I) is None


def test_url_date_ignores_an_sec_edgar_accession_path():
    """NEGATIVE (verifier 2026-12-20): an 18-digit EDGAR accession segment is not a date, so a real SEC filing is never dropped as stale."""
    from chart_maps import news_overnight_core as C
    for u in ("https://www.sec.gov/Archives/edgar/data/1011230/000101123026000005/acme-8k.htm",
              "https://www.sec.gov/Archives/edgar/data/1/000106299326000001/x.htm",
              "https://www.sec.gov/Archives/edgar/data/1/000107261326000001/x.htm"):
        assert C.url_date(u) is None, u


def test_url_date_still_reads_an_8_and_a_14_digit_stamp():
    from chart_maps import news_overnight_core as C
    assert str(C.url_date("https://www.businesswire.com/news/home/20261105123456/en/x")) == "2026-11-05"
    assert str(C.url_date("https://example.com/20261105/x")) == "2026-11-05"
    assert C.url_date("https://example.com/20261299/x") is None
