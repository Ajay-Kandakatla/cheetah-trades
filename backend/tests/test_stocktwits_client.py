"""StockTwits fetch — Cloudflare-challenge + pagination regression tests.

The bug (found 2026-09-01): GET /catalysts/{ticker} showed 0 StockTwits
messages for PETZ / LIDR / OLOX / NWGL while stocktwits.com showed active
streams (LIDR at "Extremely High" volume). Root cause was NOT a symbol
gap: Cloudflare fronted api.stocktwits.com with a bot challenge that 403s
every non-browser TLS fingerprint on EVERY symbol (AAPL included), and
both fetchers swallowed the 403 as "no stream for this ticker".

These tests pin the fix:
  1. profile rotation past the challenge (Safari passes, Chrome doesn't);
  2. a total block is a LOUD, machine-readable failure, not a silent 0;
  3. pagination via cursor.max so n_24h — and velocity_per_hour — can
     exceed the 30-msg single-page cap (velocity used to saturate at
     30/24 = 1.25/hr on frenzy names);
  4. pagination stops at the 24h cutoff (quiet tickers cost 1 request);
  5. created_at is parsed as UTC (time.mktime skewed it by the container's
     UTC offset).

All HTTP is faked at the stocktwits_client._http_get seam — no network.
"""
import asyncio
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import stocktwits_client as stc
from catalysts import chatter as cat_chatter
from sepa import forum_chatter


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------

class FakeResp:
    def __init__(self, status_code=200, headers=None, body=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._body = body if body is not None else {}

    def json(self):
        return self._body


CHALLENGE = FakeResp(403, headers={"cf-mitigated": "challenge"})


def msg(mid, epoch, sentiment=None, body="to the moon"):
    created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))
    entities = {"sentiment": {"basic": sentiment} if sentiment else None}
    return {"id": mid, "body": body, "created_at": created,
            "entities": entities, "user": {"username": "u", "followers": 1}}


def page(msgs, more=False):
    body = {"messages": msgs}
    if msgs:
        body["cursor"] = {"more": more, "max": min(m["id"] for m in msgs),
                          "since": max(m["id"] for m in msgs)}
    else:
        body["cursor"] = {"more": False}
    return FakeResp(200, body=body)


@pytest.fixture(autouse=True)
def _reset_client_state(monkeypatch):
    """Fresh profile memory per test; force the curl_cffi code path so the
    rotation logic is exercised even on hosts without curl_cffi."""
    monkeypatch.setattr(stc, "_working_profile", None)
    monkeypatch.setattr(stc, "HAVE_CURL_CFFI", True)
    yield


# ---------------------------------------------------------------------------
# 1+2 — challenge rotation and loud failure
# ---------------------------------------------------------------------------

def test_challenge_rotates_to_next_profile(monkeypatch):
    calls = []

    def fake_get(url, profile, timeout):
        calls.append(profile)
        if profile == stc.IMPERSONATE_PROFILES[0]:
            return CHALLENGE
        return page([msg(10, time.time() - 60, "Bullish")])

    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("LIDR")

    assert res["ok"] is True
    assert len(res["messages"]) == 1
    assert calls == list(stc.IMPERSONATE_PROFILES[:2])
    # The passing profile is remembered and tried first next time.
    assert stc._working_profile == stc.IMPERSONATE_PROFILES[1]
    stc.fetch_stream("PETZ")
    assert calls[2] == stc.IMPERSONATE_PROFILES[1]


def test_all_profiles_challenged_is_loud_not_silent_zero(monkeypatch):
    monkeypatch.setattr(stc, "_http_get", lambda u, p, t: CHALLENGE)
    res = stc.fetch_stream("PETZ")
    assert res["ok"] is False
    # 2026-10-21: served sentence, not the old "cloudflare challenge (…)".
    assert res["reason"] == "StockTwits is challenging this client (http 403)"
    assert res["reason_code"] == "challenge"
    assert res["messages"] == [] and res["pages"] == 0


def test_plain_404_does_not_burn_profiles(monkeypatch):
    calls = []

    def fake_get(url, profile, timeout):
        calls.append(profile)
        return FakeResp(404)

    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("NOSUCH")
    assert res["ok"] is False
    assert res["reason"] == "StockTwits answered http 404"
    assert res["reason_code"] == "http_other"
    assert len(calls) == 1  # only a challenge rotates; a real 404 is final


# ---------------------------------------------------------------------------
# 3+4 — pagination
# ---------------------------------------------------------------------------

def test_pagination_follows_cursor_past_single_page_cap(monkeypatch):
    now = time.time()
    # 3 pages of recent messages: 30 + 30 + 10 = 70, all inside 24h.
    pages = {
        None: page([msg(1000 - i, now - i * 60) for i in range(30)], more=True),         # ids 1000..971
        971:  page([msg(970 - i, now - (30 + i) * 60) for i in range(30)], more=True),   # ids 970..941
        941:  page([msg(940 - i, now - (60 + i) * 60) for i in range(10)], more=False),  # ids 940..931
    }
    seen = []

    def fake_get(url, profile, timeout):
        key = int(url.split("max=")[1]) if "max=" in url else None
        seen.append(key)
        return pages[key]

    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("LIDR", max_pages=4,
                           stop_before_epoch=now - 24 * 3600)
    assert res["ok"] is True
    assert res["pages"] == 3
    assert len(res["messages"]) == 70          # > the old 30-message cap
    assert seen == [None, 971, 941]


def test_pagination_stops_at_cutoff_for_quiet_tickers(monkeypatch):
    now = time.time()
    old = now - 3 * 86400  # stream tail is 3 days old
    calls = []

    def fake_get(url, profile, timeout):
        calls.append(url)
        return page([msg(50 - i, old - i * 60) for i in range(30)], more=True)

    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("QUIET", max_pages=4,
                           stop_before_epoch=now - 24 * 3600)
    assert res["ok"] is True
    assert len(calls) == 1  # deeper pages are older still — don't spend them


# ---------------------------------------------------------------------------
# 5 — UTC parsing
# ---------------------------------------------------------------------------

def test_created_at_parsed_as_utc(monkeypatch):
    # 1970-01-02T00:00:00Z is exactly 86400 — in any host timezone.
    # time.mktime (the old code) returns 86400 only when TZ=UTC.
    if hasattr(time, "tzset"):
        monkeypatch.setenv("TZ", "America/New_York")
        time.tzset()
        try:
            assert stc.parse_created_at("1970-01-02T00:00:00Z") == 86400.0
        finally:
            monkeypatch.delenv("TZ")
            time.tzset()
    assert stc.parse_created_at("1970-01-02T00:00:00Z") == 86400.0
    assert stc.parse_created_at(None) is None
    assert stc.parse_created_at("garbage") is None


# ---------------------------------------------------------------------------
# catalysts.chatter wiring
# ---------------------------------------------------------------------------

def test_catalysts_n24h_and_velocity_exceed_old_saturation(monkeypatch):
    now = time.time()
    msgs = [msg(1000 - i, now - i * 600,
                "Bullish" if i % 3 == 0 else ("Bearish" if i % 3 == 1 else None))
            for i in range(96)]
    for m in msgs:
        m["_epoch"] = stc.parse_created_at(m["created_at"])
    monkeypatch.setattr(cat_chatter.stocktwits_client, "fetch_stream",
                        lambda *a, **k: {"ok": True, "reason": None,
                                         "messages": msgs, "pages": 4})
    st = cat_chatter._fetch_stocktwits("LIDR")
    assert st["n_messages"] == 96
    assert st["n_24h"] == 96                   # old code could never pass 30
    assert st["n_bullish"] == 32 and st["n_bearish"] == 32
    assert st["sentiment_pct_bullish"] == 50

    monkeypatch.setattr(cat_chatter, "_fetch_stocktwits", lambda t: st)
    monkeypatch.setattr(cat_chatter, "_fetch_reddit",
                        lambda t: {"n_posts_24h": 0, "n_posts_7d": 0,
                                   "top": None, "subreddits": []})
    out = cat_chatter.get_chatter("LIDR")
    assert out["velocity_per_hour"] == 4.0     # was hard-capped at 1.25


def test_catalysts_block_reports_unavailable_not_zero_chatter(monkeypatch):
    reason = "StockTwits is challenging this client (http 403)"
    monkeypatch.setattr(cat_chatter.stocktwits_client, "fetch_stream",
                        lambda *a, **k: {"ok": False, "reason": reason,
                                         "reason_code": "challenge",
                                         "messages": [], "pages": 0})
    st = cat_chatter._fetch_stocktwits("PETZ")
    assert st["n_messages"] == 0 and st["n_24h"] == 0
    assert st["unavailable_reason"] == reason
    assert st["unavailable_code"] == "challenge"


# ---------------------------------------------------------------------------
# sepa.forum_chatter wiring
# ---------------------------------------------------------------------------

def test_forum_chatter_lane_uses_shared_client(monkeypatch):
    now = time.time()
    msgs = [msg(3, now - 60, "Bullish"), msg(2, now - 120, "Bullish"),
            msg(1, now - 180, "Bearish")]
    for m in msgs:
        m["_epoch"] = stc.parse_created_at(m["created_at"])
    monkeypatch.setattr(forum_chatter.stocktwits_client, "fetch_stream",
                        lambda *a, **k: {"ok": True, "reason": None,
                                         "messages": msgs, "pages": 1})
    out = asyncio.run(forum_chatter._stocktwits("LIDR"))
    assert out["available"] is True
    assert out["bullish"] == 2 and out["bearish"] == 1
    assert len(out["messages"]) == 3


def test_forum_chatter_lane_surfaces_block_reason(monkeypatch):
    monkeypatch.setattr(forum_chatter.stocktwits_client, "fetch_stream",
                        lambda *a, **k: {"ok": False,
                                         "reason": "StockTwits rate limit (http 429)",
                                         "reason_code": "rate_limited",
                                         "messages": [], "pages": 0})
    out = asyncio.run(forum_chatter._stocktwits("LIDR"))
    assert out["available"] is False
    assert out["reason"] == "StockTwits rate limit (http 429)"
    assert out["reason_code"] == "rate_limited"


# ---------------------------------------------------------------------------
# 2026-10-21 — outage words: served sentences + reason_code, no leak
# ---------------------------------------------------------------------------

CURL_MSG = ("Failed to perform, curl: (28) Operation timed out after 10003 "
            "milliseconds with 0 bytes received. See "
            "https://curl.se/libcurl/c/libcurl-errors.html first for more details.")


def _curl_timeout_exc():
    try:
        from curl_cffi.requests.exceptions import Timeout
        return Timeout(CURL_MSG)
    except Exception:  # pragma: no cover — curl_cffi is in the image
        class Timeout(Exception):
            pass
        return Timeout(CURL_MSG)


def _assert_clean(reason):
    assert reason
    for bad in ("http://", "https://", "curl", "(28)", "Failed to perform",
                "fetch failed", "Exception", "Error"):
        assert bad not in reason, (bad, reason)


def test_timeout_is_a_plain_sentence_without_curl_text(monkeypatch):
    def boom(url, profile, timeout):
        raise _curl_timeout_exc()
    monkeypatch.setattr(stc, "_http_get", boom)
    res = stc.fetch_stream("POM", timeout=10)
    assert res["ok"] is False
    assert res["reason"] == "StockTwits is not answering (timed out after 10s)"
    assert res["reason_code"] == "timeout"
    _assert_clean(res["reason"])


def test_connect_error_reads_not_reachable_and_never_leaks(monkeypatch):
    def boom(url, profile, timeout):
        raise OSError("curl: (7) Failed to connect https://curl.se/libcurl/c/x")
    monkeypatch.setattr(stc, "_http_get", boom)
    res = stc.fetch_stream("POM")
    assert res["reason"] == "StockTwits is not reachable"
    assert res["reason_code"] == "unreachable"
    _assert_clean(res["reason"])


def test_curl_message_in_plain_exception_is_not_misread_as_timeout(monkeypatch):
    # NEGATIVE: the text "timed out" inside a non-Timeout exception does not
    # make it a timeout, and its URL never reaches the reason.
    def boom(url, profile, timeout):
        raise RuntimeError(CURL_MSG)
    monkeypatch.setattr(stc, "_http_get", boom)
    res = stc.fetch_stream("POM")
    assert res["reason_code"] == "unreachable"
    _assert_clean(res["reason"])


def test_requests_fallback_timeout_classified_by_class_name(monkeypatch):
    monkeypatch.setattr(stc, "HAVE_CURL_CFFI", False)

    class ReadTimeout(Exception):
        pass

    def boom(url, profile, timeout):
        assert profile is None
        raise ReadTimeout("HTTPSConnectionPool(host='api.stocktwits.com'): "
                          "Read timed out. (read timeout=6)")
    monkeypatch.setattr(stc, "_http_get", boom)
    res = stc.fetch_stream("POM", timeout=6)
    assert res["reason"] == "StockTwits is not answering (timed out after 6s)"
    assert res["reason_code"] == "timeout"
    _assert_clean(res["reason"])


def test_502_reads_down_not_fetch_failed(monkeypatch):
    calls = []

    def fake_get(url, profile, timeout):
        calls.append(profile)
        return FakeResp(502)
    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("POM")
    assert res["reason"] == "StockTwits is down (http 502)"
    assert res["reason_code"] == "http_5xx"
    assert "fetch failed" not in res["reason"]
    assert len(calls) == 1  # a 5xx does not rotate profiles


def test_429_sentence_and_code(monkeypatch):
    monkeypatch.setattr(stc, "_http_get", lambda u, p, t: FakeResp(429))
    res = stc.fetch_stream("POM")
    assert res["reason"] == "StockTwits rate limit (http 429)"
    assert res["reason_code"] == "rate_limited"


def test_unparseable_json_is_a_sentence(monkeypatch):
    class BadJson(FakeResp):
        def json(self):
            raise ValueError("Expecting value: line 1 column 1 (char 0)")
    monkeypatch.setattr(stc, "_http_get", lambda u, p, t: BadJson(200))
    res = stc.fetch_stream("POM")
    assert res["ok"] is False
    assert res["reason"] == "StockTwits answered something that is not JSON"
    assert res["reason_code"] in stc.REASON_CODES
    _assert_clean(res["reason"])


def test_ok_fetch_carries_ok_code(monkeypatch):
    monkeypatch.setattr(stc, "_http_get",
                        lambda u, p, t: page([msg(1, time.time() - 5)]))
    res = stc.fetch_stream("POM")
    assert res["ok"] is True and res["reason"] is None
    assert res["reason_code"] == "ok"


@pytest.mark.parametrize("make", [
    lambda: (_ for _ in ()).throw(_curl_timeout_exc()),
    lambda: (_ for _ in ()).throw(OSError("boom https://curl.se/x")),
    lambda: FakeResp(500), lambda: FakeResp(503), lambda: FakeResp(429),
    lambda: CHALLENGE, lambda: FakeResp(404), lambda: FakeResp(418),
])
def test_reason_code_always_in_the_closed_set(monkeypatch, make):
    def fake_get(url, profile, timeout):
        return make()
    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("POM")
    assert res["reason_code"] in {"timeout", "unreachable", "http_5xx",
                                  "rate_limited", "challenge", "http_other",
                                  "ok"}
    assert res["reason_code"] in stc.REASON_CODES
    _assert_clean(res["reason"])


def test_forum_chatter_lane_exception_is_not_reachable(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("curl: (28) https://curl.se/libcurl/c/libcurl-errors.html")
    monkeypatch.setattr(forum_chatter.stocktwits_client, "fetch_stream", boom)
    out = asyncio.run(forum_chatter._stocktwits("POM"))
    assert out["available"] is False
    assert out["reason"] == "StockTwits is not reachable"
    assert out["reason_code"] == "unreachable"


# ---------------------------------------------------------------------------
# 2026-12-21 — overnight news (StockTwits-linked source): ?filter=links and
# the walk's `end` key (spec news_cron §3.5, F9 / F14, [C9])
# ---------------------------------------------------------------------------

def _url_recorder(pages_by_max):
    seen = []

    def fake_get(url, profile, timeout):
        seen.append(url)
        key = int(url.split("max=")[1]) if "max=" in url else None
        return pages_by_max[key]
    return seen, fake_get


def test_default_urls_unchanged_page_one_and_two(monkeypatch):
    now = time.time()
    seen, fake = _url_recorder({
        None: page([msg(100 - i, now - i * 60) for i in range(30)], more=True),
        71: page([msg(70, now - 4000)], more=False),
    })
    monkeypatch.setattr(stc, "_http_get", fake)
    res = stc.fetch_stream("nvda", max_pages=3)
    base = "https://api.stocktwits.com/api/2/streams/symbol/NVDA.json"
    assert seen == [base, base + "?max=71"]
    assert res["ok"] is True and res["end"] == "exhausted"


def test_links_only_adds_filter_then_joins_cursor_with_ampersand(monkeypatch):
    now = time.time()
    seen, fake = _url_recorder({
        None: page([msg(100 - i, now - i * 60) for i in range(30)], more=True),
        71: page([msg(70, now - 4000)], more=False),
    })
    monkeypatch.setattr(stc, "_http_get", fake)
    stc.fetch_stream("NVDA", max_pages=3, links_only=True)
    base = "https://api.stocktwits.com/api/2/streams/symbol/NVDA.json"
    assert seen == [base + "?filter=links", base + "?filter=links&max=71"]
    for u in seen:                                   # NEGATIVE: never two '?'
        assert u.count("?") == 1
        assert "?filter=links?max=" not in u


def test_user_stream_urls_unchanged(monkeypatch):
    now = time.time()
    seen, fake = _url_recorder({
        None: page([msg(100 - i, now - i * 60) for i in range(30)], more=True),
        71: page([msg(70, now - 4000)], more=False),
    })
    monkeypatch.setattr(stc, "_http_get", fake)
    res = stc.fetch_user_stream("algo888", max_pages=3)
    base = "https://api.stocktwits.com/api/2/streams/user/algo888.json"
    assert seen == [base, base + "?max=71"]
    assert res["end"] == "exhausted" and res["end_reason_code"] is None


def test_end_stop_when_a_page_crosses_the_stop(monkeypatch):
    now = time.time()
    monkeypatch.setattr(stc, "_http_get",
                        lambda u, p, t: page([msg(50 - i, now - 3 * 86400 - i) for i in range(30)], more=True))
    res = stc.fetch_stream("QUIET", max_pages=4, stop_before_epoch=now - 86400)
    assert res["ok"] is True and res["pages"] == 1
    assert res["end"] == "stop" and res["end_reason_code"] is None


def test_end_exhausted_on_last_page_and_on_empty_page(monkeypatch):
    monkeypatch.setattr(stc, "_http_get", lambda u, p, t: page([msg(1, time.time() - 5)], more=False))
    res = stc.fetch_stream("POM", max_pages=4)
    assert res["end"] == "exhausted" and res["end_reason_code"] is None
    monkeypatch.setattr(stc, "_http_get", lambda u, p, t: page([]))
    res = stc.fetch_stream("POM", max_pages=4)
    assert res["ok"] is True and res["end"] == "exhausted" and res["messages"] == []


def test_end_page_failed_on_a_later_429_keeps_page_one(monkeypatch):
    now = time.time()

    def fake_get(url, profile, timeout):
        if "max=" in url:
            return FakeResp(429)
        return page([msg(100 - i, now - i * 60) for i in range(30)], more=True)
    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("NVDA", max_pages=4, links_only=True)
    assert res["ok"] is True and res["reason_code"] == "ok"
    assert res["end"] == "page_failed" and res["end_reason_code"] == "rate_limited"
    assert res["pages"] == 1 and len(res["messages"]) == 30


def test_end_page_failed_when_a_later_page_is_not_json(monkeypatch):
    now = time.time()

    class BadJson(FakeResp):
        def json(self):
            raise ValueError("Expecting value")

    def fake_get(url, profile, timeout):
        if "max=" in url:
            return BadJson(200)
        return page([msg(100 - i, now - i * 60) for i in range(30)], more=True)
    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("NVDA", max_pages=4)
    assert res["ok"] is True
    assert res["end"] == "page_failed" and res["end_reason_code"] == "http_other"


def test_end_max_pages_with_more_to_read(monkeypatch):
    now = time.time()
    calls = []

    def fake_get(url, profile, timeout):
        calls.append(url)
        n = len(calls)
        return page([msg(1000 - n * 30 - i, now - n * 3000 - i) for i in range(30)], more=True)
    monkeypatch.setattr(stc, "_http_get", fake_get)
    res = stc.fetch_stream("NVDA", max_pages=2)
    assert len(calls) == 2 and res["pages"] == 2
    assert res["end"] == "max_pages" and res["end_reason_code"] is None


@pytest.mark.parametrize("make", [lambda: FakeResp(429), lambda: FakeResp(502), lambda: CHALLENGE,
                                  lambda: FakeResp(404)])
def test_failed_first_page_dict_keeps_exactly_five_keys(monkeypatch, make):
    # NEGATIVE: the ok-False return is byte-identical to before — no `end` keys.
    monkeypatch.setattr(stc, "_http_get", lambda u, p, t: make())
    res = stc.fetch_stream("POM", links_only=True)
    assert res["ok"] is False
    assert set(res) == {"ok", "reason", "reason_code", "messages", "pages"}


def test_failed_first_page_not_json_keeps_exactly_five_keys(monkeypatch):
    class BadJson(FakeResp):
        def json(self):
            raise ValueError("Expecting value")
    monkeypatch.setattr(stc, "_http_get", lambda u, p, t: BadJson(200))
    res = stc.fetch_stream("POM")
    assert set(res) == {"ok", "reason", "reason_code", "messages", "pages"}
