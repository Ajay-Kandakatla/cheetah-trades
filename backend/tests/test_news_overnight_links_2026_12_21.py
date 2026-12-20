"""🌙 Overnight news — the StockTwits-linked source (spec news_cron/spec.md §3.5, WP links).

Ajay 2026-12-20: "Look for Stockwitz too they actually have good new from various sources" — "yes to all".

Pins: link_rows reads only a post's time and links (the poster never leaks); scope / read_order (the feed's names
first from 04:00 ET — the simulated night with the rev-1 single-key mutation guard); first_stop (a 10:05 post of
the prior session is not overnight news); the after_read ledger table (six rows); harvest's hard request cap and
"any failed page ends the run"; the store; articles(); the CLI. No test opens a socket: every StockTwits / Massive
/ scan callable is injected, and the client's HTTP seam raises if anything reaches it.
"""
import io
import json
import math
import os
import socket
import sys
from datetime import date, datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import stocktwits_client as stc  # noqa: E402
from chart_maps import news_overnight_core as C  # noqa: E402
from chart_maps import news_overnight_links as L  # noqa: E402

SESSION = date(2026, 12, 22)                      # Tue; window Mon 12-21 16:00 ET → Tue 12-22 09:30 ET
PREV = date(2026, 12, 21)


def et(y, m, d, hh, mm, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=C.ET).astimezone(timezone.utc)


NIGHT = et(2026, 12, 21, 20, 10)                  # inside the window, before 04:00 ET


# ---------------------------------------------------------------------------
# guards + fakes
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _no_network_no_store(monkeypatch):
    def _no_socket(*a, **k):
        raise AssertionError("a test opened a socket")
    monkeypatch.setattr(socket.socket, "connect", _no_socket)
    monkeypatch.setattr(stc, "_http_get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("HTTP reached")))
    monkeypatch.setattr(C, "coll", lambda name: None)
    monkeypatch.delenv(C.KILL_ENV, raising=False)
    yield


class FakeColl:
    """In-memory collection: find ($gte / $lt / equality), update_one ($min / $max / $set / $setOnInsert, upsert),
    replace_one (upsert), create_index. Counts every write."""

    def __init__(self, docs=None):
        self.docs = {}
        self.writes = 0
        self.indexes = []
        for d in docs or ():
            self.docs[d["_id"]] = dict(d)

    @staticmethod
    def _match(d, flt):
        for k, v in (flt or {}).items():
            val = d.get(k)
            if isinstance(v, dict):
                for op, x in v.items():
                    if val is None:
                        return False
                    if op == "$gte" and not val >= x:
                        return False
                    if op == "$lt" and not val < x:
                        return False
            elif val != v:
                return False
        return True

    def find(self, flt=None, proj=None):
        return [dict(d) for d in self.docs.values() if self._match(d, flt)]

    def create_index(self, spec, **k):
        self.indexes.append(spec)

    def update_one(self, flt, upd, upsert=False):
        hit = next((d for d in self.docs.values() if self._match(d, flt)), None)
        if hit is None:
            if not upsert:
                return
            hit = {"_id": flt["_id"]}
            hit.update(upd.get("$setOnInsert") or {})
            self.docs[hit["_id"]] = hit
        for k, v in (upd.get("$min") or {}).items():
            hit[k] = v if k not in hit else min(hit[k], v)
        for k, v in (upd.get("$max") or {}).items():
            hit[k] = v if k not in hit else max(hit[k], v)
        for k, v in (upd.get("$set") or {}).items():
            hit[k] = v
        self.writes += 1

    def replace_one(self, flt, doc, upsert=False):
        d = dict(doc)
        d["_id"] = flt["_id"]
        self.docs[flt["_id"]] = d
        self.writes += 1

    def kind(self, k):
        return [d for d in self.docs.values() if d.get("kind") == k]


def lk(url, title, **extra):
    d = {"url": url, "title": title, "created_at": "2026-12-21T21:00:00Z", "description": "desc",
         "shortened_url": "https://stks.co/x", "shortened_expanded_url": url, "image": None,
         "source": {"name": "src", "website": "https://japantimes.co.jp"}, "video_url": None}
    d.update(extra)
    return d


def post(epoch, links, *, text="to the moon", tag=None, user="someone", mid=1):
    return {"id": mid, "body": text, "created_at": "2026-12-21T21:00:00Z", "_epoch": epoch,
            "entities": {"sentiment": {"basic": tag} if tag else None}, "user": {"username": user, "id": 7},
            "symbols": [{"symbol": "NVDA"}], "source": {"title": "StockTwits"}, "links": links,
            "mentioned_users": [], "prices": [], "discussion": False, "tokenized_body": None}


def ok_res(messages=(), pages=1, end="exhausted", end_reason_code=None):
    return {"ok": True, "reason": None, "reason_code": "ok", "messages": list(messages), "pages": pages,
            "end": end, "end_reason_code": end_reason_code}


def fail_res(code):
    return {"ok": False, "reason": "x", "reason_code": code, "messages": [], "pages": 0}


class Stream:
    """Fake fetch_stream: `answer(sym, call_no, kwargs)` → result. Records every call."""

    def __init__(self, answer=None):
        self.calls = []
        self.answer = answer or (lambda sym, n, kw: ok_res())

    def __call__(self, sym, **kw):
        self.calls.append((sym, kw))
        return self.answer(sym, len(self.calls), kw)


def feed_fetch(symbols):
    def _f(start, end):
        return [{"title": "t", "tickers_tagged": [s], "published": start.timestamp()} for s in symbols], {}
    return _f


def run(coll=None, *, now=NIGHT, feed=("NVDA",), cands=(), stream=None, sleep=None, **kw):
    return L.harvest(SESSION, now=now, fetch=feed_fetch(feed), candidates=list(cands),
                     stream=stream or Stream(), coll=FakeColl() if coll is None else coll,
                     sleep=sleep or (lambda s: None), **kw)


POL = "https://www.politico.com/news/2026/12/20/senate-chip-curbs-nvidia-00123"
POL_T = "Senate passes chip curbs targeting Nvidia at 11th hour"


# ---------------------------------------------------------------------------
# link_rows
# ---------------------------------------------------------------------------
def test_link_rows_keeps_harvest_outlets():
    t = NIGHT.timestamp()
    msgs = [post(t, [lk(POL, POL_T)]),
            post(t - 60, [lk("https://finance.yahoo.com/news/burry-contrarian-nvidia-calls-1.html",
                             "Michael Burry Finds a 'Contrarian Value Play' in Cheap Nvidia Calls")]),
            post(t - 120, [lk("https://www.reuters.com/technology/nvidia-2026-12-20/", "Nvidia item")]),
            post(t - 180, [lk("https://www.sec.gov/Archives/edgar/data/1045810/x.htm?doc=1", "8-K")]),
            post(t - 240, [lk("https://www.globenewswire.com/news-release/2026/12/20/1/0/en/x.html", "Release")])]
    rows, counts = L.link_rows(msgs, "nvda")
    assert {r["outlet"] for r in rows} == {"politico.com", "finance.yahoo.com", "reuters.com", "sec.gov",
                                           "globenewswire.com"}
    assert counts["kept"] == 5 and counts["links"] == 5 and counts["messages"] == 5
    pol = next(r for r in rows if r["outlet"] == "politico.com")
    assert pol == {"symbol": "NVDA", "url_key": C.url_key(POL), "url": C.canonical_url(POL),
                   "outlet": "politico.com", "title": POL_T, "first_post_epoch": t, "last_post_epoch": t}


@pytest.mark.parametrize("url", [
    "https://ahastocks.com/bubbles", "https://cmqc.io/nvda", "https://www.youtube.com/watch?v=avengers-doomsday",
    "https://dailyresetetf.vercel.app/", "https://bonkdat.com/investors/news", "https://x.com/someone/status/1",
    "https://share.google/abc123", "https://lnkd.in/xyz", "https://seekingalpha.com/article/123-nvidia",
    "https://www.fool.com/investing/2026/12/20/nvidia-10-trillion/", "https://techdamentals.com/nvda",
])
def test_link_rows_negatives_not_outlet(url):
    rows, counts = L.link_rows([post(NIGHT.timestamp(), [lk(url, "Avengers: Doomsday trailer")])], "NVDA")
    assert rows == [] and counts["not_outlet"] == 1 and counts["kept"] == 0


def test_link_rows_shortener_with_outlet_website_is_still_not_outlet():
    # NEGATIVE: the link's `source.website` is never read — share.google stays out even when it says japantimes.
    rows, counts = L.link_rows([post(NIGHT.timestamp(), [lk("https://share.google/q", "Japan item",
                                                           source={"website": "https://www.reuters.com"})])], "X")
    assert rows == [] and counts["not_outlet"] == 1


def test_link_rows_no_url_and_undated():
    t = NIGHT.timestamp()
    m_nourl = post(t, [{"title": "no url"}, lk(None, "none"), lk("ftp://reuters.com/a", "ftp")])
    m_undated = post(None, [lk(POL, POL_T)])
    m_nan = post(float("nan"), [lk(POL, POL_T)])
    rows, counts = L.link_rows([m_nourl, m_undated, m_nan], "NVDA")
    assert rows == []
    assert counts["no_url"] == 3 and counts["undated"] == 2 and counts["messages"] == 3


def test_one_article_three_posters_one_row_earliest():
    t = NIGHT.timestamp()
    msgs = [post(t, [lk(POL + "?utm=1", POL_T)], user="a"), post(t - 600, [lk("http://politico.com/news/2026/12/20/"
                                                                             "senate-chip-curbs-nvidia-00123/",
                                                                             "")], user="b"),
            post(t - 300, [lk(POL + "#frag", "Other title")], user="c")]
    rows, counts = L.link_rows(msgs, "NVDA")
    assert len(rows) == 1 and counts["links"] == 3
    r = rows[0]
    assert r["first_post_epoch"] == t - 600 and r["last_post_epoch"] == t
    assert r["title"] == "Other title"                 # earliest post had a blank title; first non-blank by time


class Rec(dict):
    def __init__(self, *a, log=None, **k):
        super().__init__(*a, **k)
        self.log = log if log is not None else []

    def get(self, key, default=None):
        self.log.append(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.log.append(key)
        return super().__getitem__(key)

    def __contains__(self, key):
        self.log.append(key)
        return super().__contains__(key)

    def keys(self):
        self.log.append("<keys>")
        return super().keys()

    def items(self):
        self.log.append("<items>")
        return super().items()

    def values(self):
        self.log.append("<values>")
        return super().values()

    def __iter__(self):
        self.log.append("<iter>")
        return super().__iter__()


def test_link_rows_reads_only_time_and_links_and_only_url_and_title():
    mlog, llog = [], []
    link = Rec(lk(POL, POL_T), log=llog)
    msg = Rec(post(NIGHT.timestamp(), [link], text="BEARISH scam, sell now", tag="Bearish", user="pumpking"),
              log=mlog)
    rows, _ = L.link_rows([msg], "NVDA")
    assert len(rows) == 1
    assert set(mlog) <= {"_epoch", "links"} and set(mlog) == {"_epoch", "links"}
    assert set(llog) == {"url", "title"}


def test_source_text_never_names_poster_fields():
    src = open(L.__file__, encoding="utf-8").read().lower()
    for word in ("body", "sentiment", "username", "entities"):
        assert word not in src, word


def test_poster_never_leaks_into_rows_store_or_articles():
    t = et(2026, 12, 21, 21, 0).timestamp()
    msgs = [post(t, [lk(POL, POL_T)], text="BEARISH scam, sell now", tag="Bearish", user="pumpking", mid=99)]
    coll = FakeColl()
    res = run(coll, stream=Stream(lambda s, n, kw: ok_res(msgs)))
    rows, _ = L.link_rows(msgs, "NVDA")
    arts = L.articles(SESSION, coll=coll)
    assert len(arts) == 1
    blob = json.dumps([rows, list(coll.docs.values()), arts, res], default=str)
    for bad in ("BEARISH scam, sell now", "Bearish", "pumpking"):
        assert bad not in blob
    link_doc = coll.kind("link")[0]
    assert set(link_doc) == {"_id", "kind", "symbol", "url_key", "url", "outlet", "title", "first_post_epoch",
                             "last_post_epoch", "seen_at_epoch"}


# ---------------------------------------------------------------------------
# scope
# ---------------------------------------------------------------------------
def test_scope_both_lists_rank0_wins_and_dedup():
    def fetch(start, end):
        return ([{"tickers_tagged": ["nvda"]}, {"tickers_tagged": ["NVDA"]}, {"tickers_tagged": ["AAPL", "MSFT"]},
                 {"tickers_tagged": ["mu"]}, {"tickers_tagged": []}, "junk"], {})
    rows = L.scope(SESSION, now=NIGHT, fetch=fetch, candidates=["mu", "TDOC", "tdoc"])
    assert rows == [("NVDA", 0), ("MU", 0), ("TDOC", 1)]
    assert L.scope(SESSION, now=NIGHT, fetch=fetch, candidates=["TDOC"], include_candidates=False) == [
        ("NVDA", 0), ("MU", 0)]


def test_scope_fetch_window_is_start_to_min_now_end():
    seen = []

    def fetch(start, end):
        seen.append((start, end))
        return [], {}
    L.scope(SESSION, now=NIGHT, fetch=fetch, candidates=[])
    L.scope(SESSION, now=et(2026, 12, 22, 12, 0), fetch=fetch, candidates=[])
    w0, w1 = C.window_for(SESSION)
    assert seen == [(w0, NIGHT), (w0, w1)]



def _fresh_loop(monkeypatch):
    """sepa.scanner -> sepa.insider builds asyncio objects at import; under Python 3.9 an earlier test file may have
    closed the default loop. Give the import a loop of its own (order-independence, 2026-12-20)."""
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    monkeypatch.setattr(asyncio, "_ntl_loop_keepalive", loop, raising=False)

def test_scope_candidates_from_load_latest_only_is_candidate(monkeypatch):
    _fresh_loop(monkeypatch)
    from sepa import scanner as SC
    called = []
    monkeypatch.setattr(SC, "load_latest", lambda: called.append(1) or {
        "candidates": [{"symbol": "aaa", "is_candidate": True}, {"symbol": "BBB", "is_candidate": False},
                       {"symbol": "CCC"}, {"symbol": "", "is_candidate": True}, "junk"]})
    for entry in ("scan_universe", "scan_universe_fast"):      # NEGATIVE: never a scan
        monkeypatch.setattr(SC, entry, lambda *a, **k: (_ for _ in ()).throw(AssertionError("scan started")))
    rows = L.scope(SESSION, now=NIGHT, fetch=lambda s, e: ([], {}))
    assert rows == [("AAA", 1)] and called == [1]
    src = open(L.__file__, encoding="utf-8").read()
    assert "growth/refresh" not in src and "scan_universe" not in src


def test_scope_load_latest_missing_is_empty(monkeypatch):
    _fresh_loop(monkeypatch)
    from sepa import scanner as SC
    monkeypatch.setattr(SC, "load_latest", lambda: None)
    assert L.scope(SESSION, now=NIGHT, fetch=lambda s, e: ([], {})) == []


def test_harvest_scope_modes_filter():
    feed, cands = ("NVDA", "MU"), ("TDOC", "SIRI", "MU")
    s_all = Stream()
    r_all = run(feed=feed, cands=cands, stream=s_all)
    assert r_all["scope"] == {"feed": 2, "candidates": 2, "total": 4}
    s_feed = Stream()
    r_feed = run(feed=feed, cands=cands, stream=s_feed, scope_mode="feed")
    assert r_feed["scope"] == {"feed": 2, "candidates": 0, "total": 2}
    assert {c[0] for c in s_feed.calls} == {"NVDA", "MU"}
    s_c = Stream()
    r_c = run(feed=feed, cands=cands, stream=s_c, scope_mode="candidates")
    assert r_c["scope"] == {"feed": 0, "candidates": 3, "total": 3}
    assert {c[0] for c in s_c.calls} == {"TDOC", "SIRI", "MU"}
    assert run(scope_mode="bogus") == {"ran": False, "reason": "bad_scope"}


# ---------------------------------------------------------------------------
# read_order  [C1]
# ---------------------------------------------------------------------------
FEED3 = [("F1", 0), ("F2", 0), ("F3", 0)]
CAND5 = [("C1", 1), ("C2", 1), ("C3", 1), ("C4", 1), ("C5", 1)]


def test_read_order_one_for_one_before_premarket_feed_first():
    order = L.read_order(FEED3 + CAND5, {}, SESSION, now=NIGHT)
    assert len(order) == 8 and len(set(order)) == 8
    assert [s[0] for s in order[:6]] == ["F", "C", "F", "C", "F", "C"]
    assert [s[0] for s in order[6:]] == ["C", "C"]                 # feed queue ended → the candidates follow
    order2 = L.read_order(FEED3[:1] + CAND5[:1] + FEED3[1:], {}, SESSION, now=NIGHT)
    assert [s[0] for s in order2] == ["F", "C", "F", "F"]


def test_read_order_at_and_after_premarket_every_feed_name_first():
    pm = C.premarket_start(SESSION)
    for now in (pm, et(2026, 12, 22, 8, 40)):
        order = L.read_order(CAND5 + FEED3, {}, SESSION, now=now)
        assert [s[0] for s in order] == ["F"] * 3 + ["C"] * 5


def test_read_order_one_second_before_premarket_still_alternates():
    # NEGATIVE: 03:59:59 ET is still the one-for-one phase.
    pm = C.premarket_start(SESSION)
    now = pm - timedelta(seconds=1)
    order = L.read_order(FEED3 + CAND5, {}, SESSION, now=now)
    assert [s[0] for s in order[:6]] == ["F", "C", "F", "C", "F", "C"]
    assert L.phase_of(SESSION, now) == "one_for_one" and L.phase_of(SESSION, pm) == "feed_first"


def test_read_order_never_read_first_then_oldest():
    ledger = {"F1": {"fetched_at_epoch": 300.0}, "F2": {"fetched_at_epoch": 100.0}, "C1": {"fetched_at_epoch": 50.0}}
    order = L.read_order(FEED3 + [("C1", 1), ("C2", 1)], ledger, SESSION, now=et(2026, 12, 22, 5, 0))
    assert order == ["F3", "F2", "F1", "C2", "C1"]


def test_read_order_never_read_tie_break_rotates_with_session_stable_within():
    rows = [("S%03d" % i, 0) for i in range(40)]
    a = L.read_order(rows, {}, SESSION, now=NIGHT)
    assert a == L.read_order(list(reversed(rows)), {}, SESSION, now=NIGHT)
    b = L.read_order(rows, {}, date(2026, 12, 23), now=et(2026, 12, 22, 20, 10))
    assert a != b and sorted(a) == sorted(b)
    assert a != sorted(a)                                          # not alphabetical


def test_read_order_symbol_once():
    order = L.read_order([("A", 0), ("a", 1), ("A", 0), ("B", 1)], {}, SESSION, now=NIGHT)
    assert sorted(order) == ["A", "B"] and len(order) == 2


# ---------------------------------------------------------------------------
# the simulated night  [C1]
# ---------------------------------------------------------------------------
def _weeknight_runs():
    out = [et(2026, 12, 21, h, m) for h in range(16, 24) for m in (10, 40)]
    out += [et(2026, 12, 22, h, m) for h in range(0, 9) for m in (10, 40)]
    return out


def _simulate():
    feed = ["F%03d" % i for i in range(93)]
    cands = ["C%03d" % i for i in range(275)]
    coll = FakeColl()
    reads, results = [], []
    run_no = {"i": 0}
    stream = Stream(lambda sym, n, kw: reads.append((run_no["i"], sym)) or ok_res([], pages=1, end="exhausted"))
    times = _weeknight_runs()
    for i, t in enumerate(times):
        run_no["i"] = i
        results.append(L.harvest(None, now=t, fetch=feed_fetch(feed), candidates=cands, stream=stream, coll=coll,
                                 sleep=lambda s: None))
    return feed, cands, times, reads, results


def test_simulated_night_feed_names_first_from_premarket():
    feed, cands, times, reads, results = _simulate()
    assert len(times) == 34
    pm = C.premarket_start(SESSION)
    after = {i for i, t in enumerate(times) if t >= pm}
    assert all(r["ran"] and r["session"] == SESSION.isoformat() for r in results)
    assert max(r["requests"] for r in results) <= C.NO_ST_PER_RUN
    last_run = {}
    for i, s in reads:
        last_run[s] = i
    tail = len(times) - math.ceil(len(feed) / C.NO_ST_PER_RUN)
    assert all(last_run[f] >= tail for f in feed)
    before_reads = {s for i, s in reads if i not in after}
    assert set(feed) <= before_reads
    assert not any(s.startswith("C") for i, s in reads if i in after)
    assert len({s for _i, s in reads if s.startswith("C")}) >= 240
    assert [r["phase"] for r in results].count("feed_first") == len(after)


def test_simulated_night_rev1_single_key_mutation_reads_no_feed_name_after_0400(monkeypatch):
    # NEGATIVE — proves the test above sees the defect: rev 1's one queue keyed (fetched_at or 0, rank, symbol).
    def rev1(scope_rows, ledger, session, *, now):
        rank = {}
        for s, r in scope_rows:
            rank.setdefault(s, r)
        return sorted(rank, key=lambda s: ((ledger.get(s) or {}).get("fetched_at_epoch") or 0, rank[s], s))
    monkeypatch.setattr(L, "read_order", rev1)
    feed, cands, times, reads, results = _simulate()
    pm = C.premarket_start(SESSION)
    after = {i for i, t in enumerate(times) if t >= pm}
    assert sum(1 for i, s in reads if i in after and s.startswith("F")) == 0


# ---------------------------------------------------------------------------
# first_stop  [C3]
# ---------------------------------------------------------------------------
def test_first_stop_prior_ledger_newest():
    ne = et(2026, 12, 21, 9, 12).timestamp()
    assert L.first_stop(SESSION, {"newest_epoch": ne}) == ne


def test_first_stop_no_prior_doc_is_prior_open():
    want = C.window_for(C.prev_session(SESSION))[1].timestamp()
    assert want == et(2026, 12, 21, 9, 30).timestamp()
    assert L.first_stop(SESSION, None) == want
    assert L.first_stop(SESSION, {"newest_epoch": float("nan")}) == want
    assert L.first_stop(SESSION, {"newest_epoch": None}) == want


def test_first_stop_never_later_than_window_start():
    w0 = C.window_for(SESSION)[0].timestamp()
    assert L.first_stop(SESSION, {"newest_epoch": w0 + 3600}) == w0


def test_harvest_passes_first_stop_then_session_stop():
    prev_ne = et(2026, 12, 21, 9, 5).timestamp()
    coll = FakeColl([{"_id": "f|2026-12-21|NVDA", "kind": "fetch", "session": "2026-12-21", "symbol": "NVDA",
                      "newest_epoch": prev_ne}])
    newest = et(2026, 12, 21, 20, 0).timestamp()
    s1 = Stream(lambda sym, n, kw: ok_res([post(newest, [])]))
    run(coll, feed=("NVDA", "MU"), stream=s1)
    stops = {sym: kw["stop_before_epoch"] for sym, kw in s1.calls}
    assert stops == {"NVDA": prev_ne, "MU": et(2026, 12, 21, 9, 30).timestamp()}
    s2 = Stream()
    run(coll, now=et(2026, 12, 21, 20, 40), feed=("NVDA", "MU"), stream=s2)
    assert {sym: kw["stop_before_epoch"] for sym, kw in s2.calls} == {"NVDA": newest, "MU": newest}


def test_prior_session_post_is_not_overnight_news():
    t1005, t1630 = et(2026, 12, 21, 10, 5).timestamp(), et(2026, 12, 21, 16, 30).timestamp()
    coll = FakeColl()
    s = Stream(lambda sym, n, kw: ok_res([post(t1630, [lk(POL, POL_T)]), post(t1005, [lk(POL, POL_T)])],
                                         end="stop"))
    r = run(coll, now=et(2026, 12, 21, 16, 40), stream=s)
    assert r["ran"] and s.calls[0][1]["stop_before_epoch"] == et(2026, 12, 21, 9, 30).timestamp()
    doc = coll.kind("link")[0]
    assert doc["first_post_epoch"] == t1005 and doc["last_post_epoch"] == t1630
    assert L.articles(SESSION, coll=coll) == []


def test_post_only_after_the_close_is_returned():
    t1630 = et(2026, 12, 21, 16, 30).timestamp()
    coll = FakeColl()
    run(coll, now=et(2026, 12, 21, 16, 40), stream=Stream(lambda sym, n, kw: ok_res([post(t1630, [lk(POL, POL_T)])])))
    arts = L.articles(SESSION, coll=coll)
    assert arts == [{"key": "st:" + C.url_key(POL), "title": POL_T, "url": C.canonical_url(POL),
                     "source": "politico.com", "published": t1630, "tickers_tagged": ["NVDA"], "context": "",
                     "feed": C.NO_FEED_ST}]


# ---------------------------------------------------------------------------
# after_read — one test a row  [C9]
# ---------------------------------------------------------------------------
S = 1_000_000.0
OLD = {"stop_epoch": S - 500, "newest_epoch": S - 100, "strikes": 0, "holes": 0}
ROW_FIELDS = {"fetched_at_epoch", "ok", "reason_code", "end", "pages", "messages", "kept"}


def _msgs(*eps):
    return [{"_epoch": e} for e in eps]


def test_after_read_first_page_failed():
    doc, hole = L.after_read(dict(OLD, strikes=1, holes=2), fail_res("timeout"), stop=S, now_epoch=S + 9)
    assert not hole
    assert ROW_FIELDS <= set(doc)
    assert doc["ok"] is False and doc["reason_code"] == "timeout" and doc["fetched_at_epoch"] == S + 9
    assert doc["stop_epoch"] == S and doc["newest_epoch"] == S - 100 and doc["strikes"] == 1 and doc["holes"] == 2
    assert doc["requests"] == 1 and doc["reads"] == 1


@pytest.mark.parametrize("end", ["stop", "exhausted"])
def test_after_read_stop_or_exhausted_moves(end):
    doc, hole = L.after_read(dict(OLD, strikes=1), dict(ok_res(_msgs(S + 50, S + 20, None), pages=2, end=end),
                                                       kept=3), stop=S, now_epoch=S + 60)
    assert not hole and ROW_FIELDS <= set(doc)
    assert doc["stop_epoch"] == doc["newest_epoch"] == S + 50 and doc["strikes"] == 0 and doc["holes"] == 0
    assert doc["messages"] == 3 and doc["kept"] == 3 and doc["end"] == end and doc["pages"] == 2
    empty, _ = L.after_read(None, ok_res([], end=end), stop=S, now_epoch=S + 60)
    assert empty["stop_epoch"] == empty["newest_epoch"] == S


def test_after_read_max_pages_full_walk_moves_and_records_hole():
    res = ok_res(_msgs(S + 900, S + 400, S + 300), pages=C.NO_ST_MAX_PAGES, end="max_pages")
    doc, hole = L.after_read(OLD, res, stop=S, now_epoch=S + 999)
    assert hole
    assert doc["stop_epoch"] == doc["newest_epoch"] == S + 900
    assert doc["holes"] == 1 and doc["hole_until_epoch"] == S + 300 and doc["strikes"] == 0


def test_after_read_budget_cut_keeps_stop_no_hole():
    # NEGATIVE: a walk cut by the run's own budget records no hole and keeps the stop.
    res = ok_res(_msgs(S + 900, S + 400), pages=C.NO_ST_MAX_PAGES - 1, end="max_pages")
    doc, hole = L.after_read(OLD, res, stop=S - 500, now_epoch=S + 999)
    assert not hole
    assert doc["stop_epoch"] == S - 500 and doc["newest_epoch"] == S + 900
    assert doc["holes"] == 0 and doc["strikes"] == 0 and doc.get("hole_until_epoch") is None


def test_after_read_page_failed_first_strike_keeps_stop_then_second_moves_with_hole():
    r1 = ok_res(_msgs(S + 700, S + 600), pages=1, end="page_failed", end_reason_code="rate_limited")
    d1, h1 = L.after_read(OLD, r1, stop=S - 500, now_epoch=S + 800)
    assert not h1
    assert d1["stop_epoch"] == S - 500 and d1["newest_epoch"] == S + 700 and d1["strikes"] == 1
    assert d1["holes"] == 0 and d1["reason_code"] == "rate_limited" and d1["requests"] == 2
    r2 = ok_res(_msgs(S + 990, S + 950), pages=1, end="page_failed", end_reason_code="http_5xx")
    d2, h2 = L.after_read(d1, r2, stop=d1["stop_epoch"], now_epoch=S + 1000)
    assert C.NO_ST_GAP_STRIKES == 2
    assert h2
    assert d2["stop_epoch"] == d2["newest_epoch"] == S + 990
    assert d2["holes"] == 1 and d2["hole_until_epoch"] == S + 950 and d2["strikes"] == 0
    assert d2["reads"] == 2 and d2["requests"] == 4


def test_after_read_never_raises_on_junk():
    doc, hole = L.after_read("junk", None, stop=S, now_epoch=S)
    assert doc["ok"] is False and not hole and doc["stop_epoch"] == S


# ---------------------------------------------------------------------------
# harvest — any failed page ends the run  [C5, C9]
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("code", ["timeout", "unreachable", "http_5xx", "rate_limited", "challenge", "http_other"])
def test_harvest_first_page_failure_on_third_symbol_ends_run(code):
    coll = FakeColl()
    s = Stream(lambda sym, n, kw: fail_res(code) if n == 3 else ok_res())
    r = run(coll, feed=("A", "B", "C", "D", "E"), stream=s)
    assert len(s.calls) == 3 and r["read"] == 3 and r["stopped"] == code
    assert r["requests"] == 3 and r["left_unread"] == 2
    failed_sym = s.calls[2][0]
    assert coll.docs["f|%s|%s" % (SESSION.isoformat(), failed_sym)]["ok"] is False


def test_harvest_later_page_429_keeps_page_one_links_and_ends():
    coll = FakeColl()
    t = et(2026, 12, 21, 19, 0).timestamp()

    def ans(sym, n, kw):
        if n == 2:
            return ok_res([post(t, [lk(POL, POL_T)])], pages=1, end="page_failed", end_reason_code="rate_limited")
        return ok_res()
    s = Stream(ans)
    r = run(coll, feed=("A", "B", "C"), stream=s)
    assert len(s.calls) == 2 and r["stopped"] == "rate_limited" and r["requests"] == 3
    second = s.calls[1][0]
    assert [d["symbol"] for d in coll.kind("link")] == [second]
    assert r["kept"] == 1


def test_harvest_stream_raising_never_raises():
    s = Stream(lambda sym, n, kw: (_ for _ in ()).throw(RuntimeError("boom")))
    r = run(feed=("A", "B"), stream=s)
    assert r["ran"] is True and r["read"] == 1 and r["stopped"] == "unreachable"


def test_harvest_never_raises_when_scope_breaks():
    def bad_fetch(start, end):
        raise RuntimeError("massive down")
    r = L.harvest(SESSION, now=NIGHT, fetch=bad_fetch, candidates=[], stream=Stream(), coll=FakeColl(),
                  sleep=lambda s: None)
    assert r["ran"] is True and r["read"] == 0 and r["stopped"] == "done"


# ---------------------------------------------------------------------------
# harvest — the request cap  [C11]
# ---------------------------------------------------------------------------
def _four_pages(sym, n, kw):
    return ok_res(_msgs(NIGHT.timestamp() - n), pages=kw["max_pages"], end="max_pages")


def test_request_cap_exactly_per_run():
    s = Stream(_four_pages)
    r = run(feed=["S%02d" % i for i in range(12)], stream=s)
    assert r["requests"] == C.NO_ST_PER_RUN == 20
    assert r["read"] == 5 and r["stopped"] == "cap" and r["left_unread"] == 7
    assert [kw["max_pages"] for _s, kw in s.calls] == [C.NO_ST_MAX_PAGES] * 5
    assert r["truncated"] == 5                                     # each walk used all its pages: a hole each


def test_first_page_failure_counts_one_request():
    s = Stream(lambda sym, n, kw: fail_res("challenge"))
    r = run(feed=("A", "B"), stream=s)
    assert r["requests"] == 1 and r["read"] == 1 and r["stopped"] == "challenge"


def test_cap_clamped_and_last_symbol_gets_requests_left():
    s = Stream(_four_pages)
    assert run(feed=["S%02d" % i for i in range(12)], stream=s, cap=500)["requests"] == C.NO_ST_PER_RUN
    s3 = Stream(_four_pages)
    r3 = run(feed=["S%02d" % i for i in range(12)], stream=s3, cap=3)
    assert r3["requests"] == 3 and [kw["max_pages"] for _s, kw in s3.calls] == [3]
    assert r3["truncated"] == 0                                    # budget cut, not a full walk
    s6 = Stream(_four_pages)
    r6 = run(feed=["S%02d" % i for i in range(12)], stream=s6, cap=6)
    assert [kw["max_pages"] for _s, kw in s6.calls] == [4, 2] and r6["requests"] == 6 and r6["stopped"] == "cap"


# ---------------------------------------------------------------------------
# harvest — the rest
# ---------------------------------------------------------------------------
def test_harvest_pause_between_reads_and_links_only():
    slept = []
    s = Stream()
    r = run(feed=("A", "B", "C"), stream=s, sleep=slept.append)
    assert slept == [C.NO_ST_PAUSE_SEC] * 2
    assert all(kw["links_only"] is True for _s, kw in s.calls)
    assert r["stopped"] == "done" and r["left_unread"] == 0 and r["phase"] == "one_for_one"


def test_harvest_window_closed_kill_switch_store_down(monkeypatch):
    s = Stream()
    r = run(now=et(2026, 12, 22, 9, 30), stream=s)
    assert r == {"ran": False, "reason": "window_closed"} and s.calls == []
    monkeypatch.setenv(C.KILL_ENV, "off")
    assert run(stream=s) == {"ran": False, "reason": "kill_switch"} and s.calls == []
    monkeypatch.delenv(C.KILL_ENV)
    r = L.harvest(SESSION, now=NIGHT, fetch=feed_fetch(["A"]), candidates=[], stream=s, sleep=lambda x: None)
    assert r == {"ran": False, "reason": "store_down"} and s.calls == []


def test_harvest_check_reads_but_writes_nothing():
    coll = FakeColl()
    t = et(2026, 12, 21, 19, 0).timestamp()
    s = Stream(lambda sym, n, kw: ok_res([post(t, [lk(POL, POL_T)])]))
    r = run(coll, feed=("A", "B"), stream=s, check=True)
    assert r["ran"] and len(s.calls) == 2 and r["kept"] == 2
    assert coll.writes == 0 and coll.docs == {} and coll.indexes == []
    r2 = L.harvest(SESSION, now=NIGHT, fetch=feed_fetch(["A"]), candidates=[], stream=Stream(), check=True,
                   sleep=lambda x: None)
    assert r2["ran"] is True and r2["read"] == 1                    # store down is fine under --check


def test_harvest_return_shape():
    r = run(feed=("A",), cands=("B",))
    assert set(r) == {"ran", "session", "phase", "scope", "read", "requests", "links", "kept", "truncated",
                      "left_unread", "stopped", "write_errors"}
    assert run(now=et(2026, 12, 22, 4, 10), feed=("A",))["phase"] == "feed_first"


# ---------------------------------------------------------------------------
# store
# ---------------------------------------------------------------------------
def test_store_keeps_earliest_and_fills_blank_title_only():
    coll = FakeColl()
    t = et(2026, 12, 21, 20, 0).timestamp()
    run(coll, stream=Stream(lambda sym, n, kw: ok_res([post(t, [lk(POL, "")])])))
    doc = coll.kind("link")[0]
    assert doc["title"] == "" and doc["first_post_epoch"] == t
    run(coll, now=et(2026, 12, 21, 20, 40),
        stream=Stream(lambda sym, n, kw: ok_res([post(t + 900, [lk(POL, POL_T)]), post(t - 600, [lk(POL, "")])])))
    doc = coll.kind("link")[0]
    assert doc["first_post_epoch"] == t - 600 and doc["last_post_epoch"] == t + 900 and doc["title"] == POL_T
    run(coll, now=et(2026, 12, 21, 21, 10),
        stream=Stream(lambda sym, n, kw: ok_res([post(t + 1200, [lk(POL, "A different later title")])])))
    doc = coll.kind("link")[0]
    assert doc["title"] == POL_T and doc["first_post_epoch"] == t - 600 and doc["last_post_epoch"] == t + 1200
    assert len(coll.kind("link")) == 1
    assert ([("kind", 1), ("first_post_epoch", 1)] in coll.indexes
            and [("kind", 1), ("session", 1)] in coll.indexes)


def test_ledger_doc_shape():
    coll = FakeColl()
    run(coll, stream=Stream(lambda sym, n, kw: ok_res([post(NIGHT.timestamp() - 60, [lk(POL, POL_T)])])))
    d = coll.docs["f|2026-12-22|NVDA"]
    for k in ("kind", "session", "symbol", "fetched_at_epoch", "ok", "reason_code", "end", "pages", "messages",
              "kept", "newest_epoch", "stop_epoch", "strikes", "holes", "hole_until_epoch"):
        assert k in d, k
    assert d["kind"] == "fetch" and d["session"] == "2026-12-22" and d["symbol"] == "NVDA" and d["kept"] == 1


# ---------------------------------------------------------------------------
# articles
# ---------------------------------------------------------------------------
def _link_doc(sym, key, first, last=None, title="T"):
    return {"_id": "l|%s|%s" % (sym, key), "kind": "link", "symbol": sym, "url_key": key,
            "url": "https://reuters.com/" + key, "outlet": "reuters.com", "title": title,
            "first_post_epoch": first, "last_post_epoch": last or first, "seen_at_epoch": first}


def test_articles_window_key_feed_and_repost():
    w0, w1 = (x.timestamp() for x in C.window_for(SESSION))
    coll = FakeColl([_link_doc("NVDA", "in1", w0 + 60), _link_doc("MU", "edge0", w0),
                     _link_doc("AAPL", "before", w0 - 60, last=w0 + 3600),   # first posted before, re-posted inside
                     _link_doc("TSM", "atend", w1), _link_doc("AMD", "late", w1 + 60),
                     {"_id": "f|2026-12-22|NVDA", "kind": "fetch", "session": "2026-12-22", "symbol": "NVDA",
                      "first_post_epoch": w0 + 5}])
    arts = L.articles(SESSION, coll=coll)
    assert [a["key"] for a in arts] == ["st:edge0", "st:in1"]
    for a in arts:
        assert a["feed"] == C.NO_FEED_ST == "stocktwits" and a["context"] == "" and a["source"] == "reuters.com"
        assert len(a["tickers_tagged"]) == 1 and isinstance(a["published"], float)


def test_articles_store_down_or_error_is_empty():
    assert L.articles(SESSION) == []

    class Boom:
        def find(self, *a, **k):
            raise RuntimeError("mongo down")
    assert L.articles(SESSION, coll=Boom()) == []


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _cli(argv, **io_kw):
    out = io.StringIO()
    code = L.main(argv, out, **io_kw)
    lines = out.getvalue().splitlines()
    assert len(lines) == 1
    return code, json.loads(lines[0])


def test_cli_harvest_one_json_line():
    coll = FakeColl()
    code, obj = _cli(["harvest", "--session", "2026-12-22"], now=NIGHT, coll=coll, fetch=feed_fetch(["NVDA"]),
                     candidates=[], stream=Stream(), sleep=lambda s: None)
    assert code == 0 and obj["command"] == "harvest" and obj["ran"] is True and obj["read"] == 1


def test_cli_max_clamped_and_small():
    s = Stream(_four_pages)
    code, obj = _cli(["harvest", "--max", "500"], now=NIGHT, coll=FakeColl(),
                     fetch=feed_fetch(["S%02d" % i for i in range(12)]), candidates=[], stream=s,
                     sleep=lambda x: None)
    assert code == 0 and obj["requests"] == C.NO_ST_PER_RUN
    s3 = Stream(_four_pages)
    code, obj = _cli(["harvest", "--max", "3", "--scope", "feed"], now=NIGHT, coll=FakeColl(),
                     fetch=feed_fetch(["S%02d" % i for i in range(12)]), candidates=["X"], stream=s3,
                     sleep=lambda x: None)
    assert obj["requests"] == 3 and [kw["max_pages"] for _s, kw in s3.calls] == [3]


@pytest.mark.parametrize("argv", [[], ["nope"], ["harvest", "--max", "0"], ["harvest", "--max", "x"],
                                  ["harvest", "--scope", "bogus"], ["harvest", "--session", "2026-12-19"],
                                  ["harvest", "--session", "12/22/2026"], ["show", "--session", "2026-02-30"],
                                  ["harvest", "--extra"]])
def test_cli_bad_args_exit_2(argv):
    s = Stream()
    code, obj = _cli(argv, now=NIGHT, coll=FakeColl(), stream=s, fetch=feed_fetch(["A"]), candidates=[],
                     sleep=lambda x: None)
    assert code == 2 and obj["ok"] is False and obj["reason"] == "bad_args"
    assert s.calls == []


def test_cli_store_down_exit_3():
    s = Stream()
    code, obj = _cli(["harvest"], now=NIGHT, stream=s, fetch=feed_fetch(["A"]), candidates=[], sleep=lambda x: None)
    assert code == 3 and obj["reason"] == "store_down" and s.calls == []
    code, obj = _cli(["show"], now=NIGHT)
    assert code == 3 and obj["ok"] is False and obj["reason"] == "store_down"


def test_cli_show_names_holes_and_failed_reads():
    w0 = C.window_for(SESSION)[0].timestamp()
    coll = FakeColl([
        _link_doc("NVDA", "k1", w0 + 60),
        {"_id": "f|2026-12-22|NVDA", "kind": "fetch", "session": "2026-12-22", "symbol": "NVDA", "ok": True,
         "end": "max_pages", "holes": 1, "requests": 8},
        {"_id": "f|2026-12-22|MU", "kind": "fetch", "session": "2026-12-22", "symbol": "MU", "ok": False,
         "end": None, "holes": 0, "requests": 1},
        {"_id": "f|2026-12-22|AMD", "kind": "fetch", "session": "2026-12-22", "symbol": "AMD", "ok": True,
         "end": "page_failed", "holes": 0, "requests": 2},
        {"_id": "f|2026-12-21|TSM", "kind": "fetch", "session": "2026-12-21", "symbol": "TSM", "ok": True,
         "end": "max_pages", "holes": 3, "requests": 4},
    ])
    code, obj = _cli(["show", "--session", "2026-12-22"], now=NIGHT, coll=coll)
    assert code == 0 and obj["command"] == "show" and obj["ok"] is True
    assert obj["link_count"] == 1 and obj["links"][0]["symbol"] == "NVDA"
    assert obj["ledger"] == {"symbols_read": 3, "requests": 11, "holes": ["NVDA"], "failed": ["AMD", "MU"]}
    assert coll.writes == 0
