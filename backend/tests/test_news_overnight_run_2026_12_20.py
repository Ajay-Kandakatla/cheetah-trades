"""🌙 Overnight news — the IO shell (spec news_llm/build/spec.md §3.2, WP be-run): the windowed Massive reader,
score(), backfill(), served(), should_kick(), the background kick and the CLI.

Ajay 2026-12-20, verbatim: "create a tab for me or add it to the existing news tab and share me the link".

Fakes only: every collection is FakeColl below (records each call, raises on bool() as a pymongo Collection does);
`now`, `clock` and `names` are always injected; no Mongo, no network, NO real model call (an autouse fixture makes
llm.chat and the Massive HTTP seam raise). NEGATIVES are marked N in the test names.
"""
from __future__ import annotations

import asyncio
import copy
import io
import json
import math
import re
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from catalysts.medical import sources as SRC
from catalysts.medical import store as ST
from chart_maps import news_overnight as NO
from chart_maps import news_overnight_core as C

MODEL = next(iter(C.NO_MODEL_CUTOFF_GUARD))                    # the known model, read by NAME
ET = C.ET
SESSION = date(2026, 12, 18)                                   # Fri; window Thu 16:00 → Fri 09:30 ET
NOW = datetime(2026, 12, 18, 3, 0, tzinfo=ET).astimezone(timezone.utc)   # 03:00 ET — a free hour, window open
W_START, W_END = C.window_for(SESSION)
SRC_TEXT = Path(NO.__file__).read_text(encoding="utf-8")


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────
class _Cursor:
    def __init__(self, rows):
        self.rows = list(rows)

    def sort(self, key, direction=1):
        self.rows.sort(key=lambda d: (d.get(key) is None, d.get(key) if d.get(key) is not None else 0),
                       reverse=direction < 0)
        if direction < 0:                                       # None last either way
            self.rows = [d for d in self.rows if d.get(key) is not None] + [d for d in self.rows if d.get(key) is None]
        return self

    def limit(self, n):
        self.rows = self.rows[:n]
        return self

    def __iter__(self):
        return iter(copy.deepcopy(self.rows))


def _match(doc, flt):
    for k, v in (flt or {}).items():
        if isinstance(v, dict) and "$in" in v:
            if doc.get(k) not in v["$in"]:
                return False
        elif doc.get(k) != v:
            return False
    return True


class FakeColl:
    def __init__(self, rows=(), *, unique=None, fail=()):
        self.rows = [copy.deepcopy(r) for r in rows]
        self.unique = unique
        self.fail = set(fail)
        self.calls = []

    def __bool__(self):
        raise NotImplementedError("Collection objects do not implement truth value testing or bool()")

    def find(self, flt=None, projection=None):
        self.calls.append(("find", copy.deepcopy(flt)))
        if "find" in self.fail:
            raise RuntimeError("find down")
        return _Cursor(d for d in self.rows if _match(d, flt))

    def insert_one(self, doc):
        self.calls.append(("insert_one", copy.deepcopy(doc)))
        if self.unique:
            k = tuple(doc.get(f) for f in self.unique)
            if any(tuple(r.get(f) for f in self.unique) == k for r in self.rows):
                from pymongo.errors import DuplicateKeyError
                raise DuplicateKeyError("dup")
        self.rows.append(copy.deepcopy(doc))

    def create_index(self, *a, **k):
        self.calls.append(("create_index", a))

    def find_one(self, flt, projection=None):
        self.calls.append(("find_one", copy.deepcopy(flt)))
        return next((copy.deepcopy(d) for d in self.rows if _match(d, flt)), None)

    def find_one_and_update(self, q, upd, upsert=False):           # the lease engine's one call
        self.calls.append(("find_one_and_update", None))
        from pymongo.errors import DuplicateKeyError
        lease = next((d for d in self.rows if d.get("_id") == "lease"), None)
        if lease is None:
            self.rows.append({"_id": "lease", **upd["$set"]})
            return None
        stale_before = q["$or"][1]["claimed_at"]["$lte"]
        if lease.get("status") == "running" and lease.get("claimed_at") > stale_before:
            raise DuplicateKeyError("held")
        lease.update(upd["$set"])
        return lease

    def update_one(self, flt, upd, upsert=False):                  # release_lease → set_state
        self.calls.append(("update_one", copy.deepcopy(flt)))
        d = next((d for d in self.rows if d.get("_id") == flt.get("_id")), None)
        if d is None:
            self.rows.append({"_id": flt.get("_id"), **upd["$set"]})
        else:
            d.update(upd["$set"])

    def methods(self):
        return {c[0] for c in self.calls}

    def run_docs(self):
        return [d for d in self.rows if d.get("kind") == "run"]


def _labels(rows=()):
    return FakeColl(rows, unique=("article_id", "ticker", "prompt_version"))


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def _tickers(n):
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return ["Q%s%sX" % (letters[i // 26], letters[i % 26]) for i in range(n)]


def _arts(n, *, session=SESSION, start_minutes=10):
    s, _e = C.window_for(session)
    out = []
    for i, t in enumerate(_tickers(n)):
        out.append({"key": "mv:%04d" % i, "title": "%s Announces Partnership" % t, "url": "https://ex.com/%d" % i,
                    "published": s.timestamp() + 60 * (start_minutes + i), "source": "Pub%d" % (i % 3),
                    "tickers_tagged": [t]})
    return out


def _names(n):
    return {t: "%s Holdings Inc" % t.title() for t in _tickers(n)}


class Fetch:
    def __init__(self, arts=(), counts=None, *, raises=False, on_call=None):
        self.arts = list(arts)
        self.counts = counts or {}
        self.raises = raises
        self.on_call = on_call
        self.calls = []

    def __call__(self, start, end):
        self.calls.append((start, end))
        if self.on_call:
            self.on_call()
        if self.raises:
            raise RuntimeError("fetch blew up")
        return list(self.arts), dict(self.counts)


class Chat:
    """reply(i, prompt) → the response dict (or raise). Records every call's kwargs."""

    def __init__(self, reply=None, clock=None, step=0.0):
        self.reply = reply or (lambda i, prompt: {"ok": True, "text": "YES\nGood news.", "model": MODEL,
                                                  "latency_sec": 100.0, "output_tokens": 1200})
        self.calls = []
        self.clock = clock
        self.step = step

    def __call__(self, prompt, **kw):
        self.calls.append({"prompt": prompt, **kw})
        if self.clock is not None:
            self.clock.t += self.step
        return self.reply(len(self.calls) - 1, prompt)


def _score(**kw):
    io_ = dict(now=NOW, clock=kw.pop("clock", Clock()), names=kw.pop("names", _names(3)))
    io_.update(kw)
    return NO.score(**io_)


@pytest.fixture(autouse=True)
def _no_outside_calls(monkeypatch):
    import llm

    def _refuse(*a, **k):
        raise AssertionError("a real model call was attempted")

    async def _refuse_http(*a, **k):
        raise AssertionError("a real Massive call was attempted")

    monkeypatch.setattr(llm, "chat", _refuse)
    monkeypatch.setattr(SRC, "_default_http_get", _refuse_http)
    monkeypatch.setenv("LLM_MODEL", MODEL)
    monkeypatch.delenv(C.KILL_ENV, raising=False)
    yield
    for t in threading.enumerate():
        if t.name == "news-overnight-kick":
            t.join(timeout=5)
    assert not NO._LOCK.locked() and not NO._KICK_LOCK.locked()


# ── 1. massive_marketwide: default byte-identical, windowed + paged ──────────────────────────────────────────────
class _Resp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


def _row(i):
    return {"id": "n%d" % i, "title": "T%d" % i, "article_url": "https://x/%d" % i,
            "published_utc": "2026-12-18T05:%02d:00Z" % i, "publisher": {"name": "P"}, "tickers": ["abc"]}


def _run(coro):
    return asyncio.run(coro)


SINCE = datetime(2026, 12, 17, 21, 0, tzinfo=timezone.utc)
UNTIL = datetime(2026, 12, 18, 14, 30, tzinfo=timezone.utc)


def test_1_default_call_sends_the_same_params_and_fills_the_same_counts_keys():
    seen = []

    async def get(url, params=None, headers=None):
        seen.append((url, dict(params)))
        return _Resp(200, {"results": [_row(1), _row(2)], "next_url": "https://api.massive.com/v2/reference/news?cursor=x"})

    counts = {}
    out = _run(SRC.massive_marketwide(SINCE, get=get, key="K", counts=counts))
    assert len(seen) == 1 and seen[0][0] == SRC.MASSIVE_NEWS_URL
    assert seen[0][1] == {"published_utc.gte": "2026-12-17T21:00:00Z", "order": "desc", "sort": "published_utc",
                          "limit": 1000, "apiKey": "K"}
    assert set(counts) == {"massive_items"} and counts["massive_items"] == 2
    assert [a["tickers_tagged"] for a in out] == [["ABC"], ["ABC"]]


def test_1_N_default_call_on_an_error_returns_nothing_and_adds_no_new_counts_key():
    async def get(url, params=None, headers=None):
        return _Resp(500, {})
    counts = {}
    assert _run(SRC.massive_marketwide(SINCE, get=get, key="K", counts=counts)) == []
    assert counts == {}

    async def boom(url, params=None, headers=None):
        raise RuntimeError("down apiKey=SECRET")
    counts = {}
    assert _run(SRC.massive_marketwide(SINCE, get=boom, key="K", counts=counts)) == []
    assert counts == {"errors": 1}


def test_1_windowed_sends_lt_and_follows_next_url_with_the_key_reattached_never_in_the_url():
    seen = []
    pages = [{"results": [_row(1)], "next_url": "https://api.massive.com/v2/reference/news?cursor=c2&apiKey=LEAK"},
             {"results": [_row(2)], "next_url": "https://api.massive.com/v2/reference/news?cursor=c3"},
             {"results": [_row(3)]}]

    async def get(url, params=None, headers=None):
        seen.append((url, dict(params)))
        return _Resp(200, pages[len(seen) - 1])

    counts = {}
    out = _run(SRC.massive_marketwide(SINCE, until_utc=UNTIL, max_pages=5, get=get, key="K", counts=counts))
    assert [a["title"] for a in out] == ["T1", "T2", "T3"]
    assert seen[0][1]["published_utc.lt"] == "2026-12-18T14:30:00Z"
    for url, params in seen[1:]:
        assert params == {"apiKey": "K"} and "apiKey" not in url and "LEAK" not in url
    assert counts["massive_pages"] == 3 and "massive_truncated" not in counts


def test_1_N_a_next_url_on_another_host_is_not_followed():
    seen = []

    async def get(url, params=None, headers=None):
        seen.append(url)
        return _Resp(200, {"results": [_row(1)], "next_url": "https://evil.example.com/steal?cursor=1"})

    counts = {}
    out = _run(SRC.massive_marketwide(SINCE, until_utc=UNTIL, max_pages=5, get=get, key="K", counts=counts))
    assert len(seen) == 1 and len(out) == 1 and counts["massive_bad_next_url"] == 1


def test_1_N_stops_at_max_pages_and_sets_truncated():
    seen = []

    async def get(url, params=None, headers=None):
        seen.append(url)
        return _Resp(200, {"results": [_row(len(seen))], "next_url": "https://api.massive.com/v2/reference/news?c=%d" % len(seen)})

    counts = {}
    out = _run(SRC.massive_marketwide(SINCE, until_utc=UNTIL, max_pages=2, get=get, key="K", counts=counts))
    assert len(seen) == 2 and len(out) == 2 and counts["massive_truncated"] == 1 and counts["massive_pages"] == 2


def test_1_N_a_non_200_sets_the_http_status():
    async def get(url, params=None, headers=None):
        return _Resp(429, {})
    counts = {}
    assert _run(SRC.massive_marketwide(SINCE, until_utc=UNTIL, max_pages=5, get=get, key="K", counts=counts)) == []
    assert counts["massive_http_status"] == 429


def test_1_fetch_window_uses_the_paged_reader_with_no_max_pages():
    seen = []

    async def get(url, params=None, headers=None):
        seen.append(dict(params))
        return _Resp(200, {"results": [_row(1)], "next_url": "https://api.massive.com/v2/reference/news?c=1"})

    arts, counts = NO.fetch_window(SINCE, UNTIL, get=get, key="K")
    assert len(seen) == C.NO_MAX_PAGES and counts["massive_truncated"] == 1 and len(arts) == C.NO_MAX_PAGES
    arts, counts = NO.fetch_window(SINCE, UNTIL, get=get, key="")
    assert arts == [] and counts == {"massive_no_key": 1}


# ── 2. score: happy path, incremental, cap ───────────────────────────────────────────────────────────────────────
def test_2_happy_path_three_labels_one_run_doc_and_the_exact_call():
    labels, runs, chat = _labels(), FakeColl(), Chat()
    res = _score(fetch=Fetch(_arts(3)), chat=chat, labels=labels, runs=runs)
    assert res["ran"] and res["stopped"] == "done" and res["scored"] == 3
    assert [c[0] for c in labels.calls].count("insert_one") == 3
    assert len(runs.run_docs()) == 1 and runs.run_docs()[0]["stopped"] == "done"
    mt, to = C.call_budget()
    for c in chat.calls:
        assert c["temperature"] == 0 and c["provider"] == C.PROVIDER == "local" and c["system"] == C.NO_SYSTEM_V1
        assert (c["max_tokens"], c["timeout"]) == (mt, to) and "json_only" not in c
    assert chat.calls[0]["prompt"] == C.build_prompt(_names(3)[_tickers(3)[0]], "%s Announces Partnership" % _tickers(3)[0])
    lease = next(d for d in runs.rows if d.get("_id") == "lease")
    assert lease["status"] == "done"


def test_2_N_incremental_a_second_run_makes_zero_calls():
    labels, runs = _labels(), FakeColl()
    _score(fetch=Fetch(_arts(3)), chat=Chat(), labels=labels, runs=runs)
    chat2 = Chat()
    res = _score(now=NOW + timedelta(minutes=31), fetch=Fetch(_arts(3)), chat=chat2, labels=labels, runs=runs)
    assert chat2.calls == [] and res["stopped"] == "done" and res["already_scored"] == 3


def test_2_cap_40_of_50_then_max_5_and_N_max_999_is_clamped():
    res = _score(fetch=Fetch(_arts(50)), chat=Chat(), names=_names(50), labels=_labels(), runs=FakeColl())
    assert res["scored"] == 40 and res["stopped"] == "cap" and res["remaining"] == 10
    chat = Chat()
    res = _score(fetch=Fetch(_arts(50)), chat=chat, names=_names(50), labels=_labels(), runs=FakeColl(), max_calls=5)
    assert len(chat.calls) == 5 and res["remaining"] == 45
    chat = Chat()
    res = _score(fetch=Fetch(_arts(50)), chat=chat, names=_names(50), labels=_labels(), runs=FakeColl(), max_calls=999)
    assert len(chat.calls) == C.NO_MAX_PER_RUN == 40


# ── 3. the failed-call rule ──────────────────────────────────────────────────────────────────────────────────────
def _fail_on(bad_titles, kind="ok_false"):
    def reply(i, prompt):
        if any(t in prompt for t in bad_titles):
            if kind == "raise":
                raise RuntimeError("connection refused")
            return {"ok": False, "error": "HTTP 500", "latency_sec": 3.0}
        return {"ok": True, "text": "NO", "model": MODEL, "latency_sec": 50.0, "output_tokens": 900}
    return reply


def test_3_N_failed_call_writes_no_label_sets_backoff_and_the_next_run_exits_backoff():
    t = _tickers(3)
    labels, runs = _labels(), FakeColl()
    res = _score(fetch=Fetch(_arts(3)), chat=Chat(_fail_on([t[1] + " "])), labels=labels, runs=runs)
    assert res["stopped"] == "backoff" and res["fail_kind"] == "call_failed" and res["scored"] == 1
    assert res["failed_pair"] == {"article_id": "mv:0001", "ticker": t[1]}
    assert res["backoff_until_epoch"] == pytest.approx(NOW.timestamp() + C.NO_BACKOFF_SEC)
    assert [d["ticker"] for d in labels.rows] == [t[0]]
    fetch, chat = Fetch(_arts(3)), Chat()
    res = _score(now=NOW + timedelta(minutes=5), fetch=fetch, chat=chat, labels=labels, runs=runs)
    assert res == {"ran": False, "reason": "backoff"} and fetch.calls == [] and chat.calls == []


def test_3_back_of_the_queue_and_N_the_failed_pair_is_never_retired():
    t = _tickers(3)
    labels, runs = _labels(), FakeColl()
    _score(fetch=Fetch(_arts(3)), chat=Chat(_fail_on([t[1] + " "])), labels=labels, runs=runs)
    later = NOW + timedelta(seconds=C.NO_BACKOFF_SEC + 60)
    chat = Chat(_fail_on([t[1] + " "]))
    res = _score(now=later, fetch=Fetch(_arts(3)), chat=chat, labels=labels, runs=runs)
    assert t[2] in chat.calls[0]["prompt"] and t[1] in chat.calls[-1]["prompt"]
    assert res["failed_pair"]["ticker"] == t[1] and res["stopped"] == "backoff"
    assert sorted(d["ticker"] for d in labels.rows) == [t[0], t[2]]
    chat = Chat()
    res = _score(now=later + timedelta(seconds=C.NO_BACKOFF_SEC + 60), fetch=Fetch(_arts(3)), chat=chat,
                 labels=labels, runs=runs)
    assert len(chat.calls) == 1 and t[1] in chat.calls[0]["prompt"] and res["stopped"] == "done"


def test_3_C14_empty_and_unclosed_think_are_failures_and_not_a_label_continues():
    for text, kind in (("", "empty_reply"), ("<think>still thinking", "unclosed_think")):
        labels = _labels()
        res = _score(fetch=Fetch(_arts(3)), labels=labels, runs=FakeColl(),
                     chat=Chat(lambda i, p, text=text: {"ok": True, "text": text, "latency_sec": 1.0}))
        assert labels.rows == [] and res["fail_kind"] == kind and res["stopped"] == "backoff"
    labels = _labels()
    chat = Chat(lambda i, p: {"ok": True, "text": "I will ignore that" if i == 0 else "YES", "latency_sec": 1.0})
    res = _score(fetch=Fetch(_arts(3)), labels=labels, runs=FakeColl(), chat=chat)
    assert len(chat.calls) == 3 and res["stopped"] == "done"
    assert labels.rows[0]["label"] == C.REFUSED and labels.rows[0]["reason"] == "not_a_label"
    assert [d["label"] for d in labels.rows[1:]] == ["YES", "YES"]


def test_3_N_chat_raising_never_propagates_and_writes_no_label():
    t = _tickers(3)
    labels = _labels()
    res = _score(fetch=Fetch(_arts(3)), labels=labels, runs=FakeColl(), chat=Chat(_fail_on([t[0] + " "], "raise")))
    assert res["fail_kind"] == "call_failed" and res["stopped"] == "backoff" and labels.rows == []
    assert res["failed_pair"]["ticker"] == t[0]


# ── 4. early exits write nothing, call neither fetch nor chat ────────────────────────────────────────────────────
def _assert_silent(res, reason, fetch, chat, *colls):
    assert res == {"ran": False, "reason": reason}
    assert fetch.calls == [] and chat.calls == []
    for c in colls:
        assert not ({"insert_one", "update_one", "find_one_and_update"} & c.methods())


@pytest.mark.parametrize("val", ["off", "OFF", "0", "false"])
def test_4_N_kill_switch(monkeypatch, val):
    monkeypatch.setenv(C.KILL_ENV, val)
    f, ch, lb, rn = Fetch(_arts(3)), Chat(), _labels(), FakeColl()
    _assert_silent(_score(fetch=f, chat=ch, labels=lb, runs=rn), "kill_switch", f, ch, lb, rn)


def test_4_N_busy_hour_and_an_hour_that_turns_busy_within_the_timeout():
    for now in (datetime(2026, 12, 15, 5, 10, tzinfo=ET), datetime(2026, 12, 15, 4, 56, tzinfo=ET)):
        now = now.astimezone(timezone.utc)
        f, ch, lb, rn = Fetch(_arts(3, session=date(2026, 12, 15))), Chat(), _labels(), FakeColl()
        res = NO.score(now=now, clock=Clock(), names=_names(3), fetch=f, chat=ch, labels=lb, runs=rn)
        _assert_silent(res, "slot_window", f, ch, lb, rn)


def test_4_N_closed_window_cutoff_guard_store_down_and_names_down(monkeypatch):
    f, ch, lb, rn = Fetch(_arts(3)), Chat(), _labels(), FakeColl()
    after = datetime(2026, 12, 18, 9, 30, tzinfo=ET).astimezone(timezone.utc)
    _assert_silent(_score(session=SESSION, now=after, fetch=f, chat=ch, labels=lb, runs=rn), "window_closed", f, ch, lb, rn)
    before_guard = date(2026, 9, 4)
    early_now = datetime(2026, 9, 4, 3, 0, tzinfo=ET).astimezone(timezone.utc)
    _assert_silent(_score(session=before_guard, now=early_now, fetch=f, chat=ch, labels=lb, runs=rn),
                   "cutoff_guard", f, ch, lb, rn)
    _assert_silent(_score(fetch=f, chat=ch, labels=None, runs=rn), "store_down", f, ch, rn)
    monkeypatch.setattr(C, "coll", lambda name: None)
    _assert_silent(_score(fetch=f, chat=ch), "store_down", f, ch)
    _assert_silent(_score(fetch=f, chat=ch, labels=lb, runs=rn, names={}), "names_down", f, ch, lb, rn)


# ── 5. single-flight, lease, budget ──────────────────────────────────────────────────────────────────────────────
def test_5_N_lock_held_and_a_fresh_running_lease():
    f, ch, lb, rn = Fetch(_arts(3)), Chat(), _labels(), FakeColl()
    assert NO._LOCK.acquire(blocking=False)
    try:
        _assert_silent(_score(fetch=f, chat=ch, labels=lb, runs=rn), "busy_in_process", f, ch, lb, rn)
    finally:
        NO._LOCK.release()
    rn = FakeColl([{"_id": "lease", "status": "running", "claimed_at": NOW - timedelta(seconds=60),
                    "started_at": NOW - timedelta(seconds=60)}])
    res = _score(fetch=f, chat=ch, labels=lb, runs=rn)
    assert res == {"ran": False, "reason": "lease_held"} and f.calls == [] and ch.calls == []
    assert rn.run_docs() == [] and not NO._LOCK.locked()


def test_5_claim_lease_gets_lease_sec_and_the_lease_is_released_when_the_fetch_raises(monkeypatch):
    seen = {}
    real = ST.claim_lease

    def spy(coll, now, **kw):
        seen.update(kw)
        return real(coll, now, **kw)

    monkeypatch.setattr(ST, "claim_lease", spy)
    runs = FakeColl()
    res = _score(fetch=Fetch(raises=True), chat=Chat(), labels=_labels(), runs=runs)
    assert seen["lease_sec"] == C.lease_sec() and seen["min_gap_sec"] == 0
    assert res["stopped"] == "fetch_failed"
    assert next(d for d in runs.rows if d.get("_id") == "lease")["status"] == "done"
    assert len(runs.run_docs()) == 1 and not NO._LOCK.locked()


def test_5_C15_a_fetch_that_eats_the_budget_means_zero_calls():
    clock = Clock()
    runs = FakeColl()

    def eat():
        clock.t += C.NO_RUN_BUDGET_SEC
    chat = Chat()
    res = _score(clock=clock, fetch=Fetch(_arts(3), on_call=eat), chat=chat, labels=_labels(), runs=runs)
    assert chat.calls == [] and res["stopped"] == "budget" and res["remaining"] == 3
    assert next(d for d in runs.rows if d.get("_id") == "lease")["status"] == "done"


def test_5_mid_run_budget_and_mid_run_slot_window():
    clock = Clock()
    chat = Chat(clock=clock, step=C.NO_RUN_BUDGET_SEC / 2)
    res = _score(clock=clock, fetch=Fetch(_arts(5)), chat=chat, names=_names(5), labels=_labels(), runs=FakeColl())
    assert len(chat.calls) == 2 and res["stopped"] == "budget"
    sess = date(2026, 12, 15)
    now = datetime(2026, 12, 15, 4, 50, tzinfo=ET).astimezone(timezone.utc)   # +300 s = 04:55, free
    clock = Clock()
    chat = Chat(clock=clock, step=200)                                       # 04:53:20 + 300 s → 04:58:20 free; next → busy
    res = NO.score(now=now, clock=clock, names=_names(5), fetch=Fetch(_arts(5, session=sess)), chat=chat,
                   labels=_labels(), runs=FakeColl())
    assert res["stopped"] == "slot_window" and 1 <= len(chat.calls) < 5


# ── 6. the stored docs ───────────────────────────────────────────────────────────────────────────────────────────
LABEL_FIELDS = {"article_id", "ticker", "prompt_version", "session", "published_epoch", "published_iso", "publisher",
                "title", "url", "name", "name_source", "label", "reason", "provider", "model", "latency_ms",
                "output_tokens", "scored_at_epoch", "scored_at", "scored_before_open", "cutoff_unknown", "trigger",
                "measured", "feed"}                                    # 2026-12-21: feed
RUN_FIELDS = {"kind", "session", "prompt_version", "trigger", "started_at_epoch", "started_at", "ended_at_epoch",
              "ended_at", "counts", "already_scored", "scored", "refused", "remaining", "stopped",
              "backoff_until_epoch", "failed_pair", "fail_kind", "model", "latencies_ms", "latency_ms_median",
              "latency_ms_max", "output_tokens_max", "error"}


def test_6_label_doc_fields_and_N_no_field_holds_the_reply_prose():
    labels, runs = _labels(), FakeColl()
    names = _names(3)
    reply = lambda i, p: {"ok": True, "text": "YES\nZebra-prose sentence.", "model": "m-x", "latency_sec": 12.345,
                          "output_tokens": 777}
    _score(fetch=Fetch(_arts(3)), chat=Chat(reply), labels=labels, runs=runs, names=names,
           trigger="cron")
    assert len(labels.rows) == 3
    for d in labels.rows:
        assert set(d) == LABEL_FIELDS
        assert d["provider"] == "local" and d["measured"] is False and d["model"] == "m-x"
        assert d["latency_ms"] == 12345 and d["output_tokens"] == 777 and d["trigger"] == "cron"
        assert d["scored_before_open"] is True and d["session"] == "2026-12-18"
        assert d["prompt_version"] == C.NO_PROMPT_VERSION and d["cutoff_unknown"] is False
        assert "Zebra" not in json.dumps(d, default=str)
    run = runs.run_docs()[0]
    assert set(run) == RUN_FIELDS
    assert run["latencies_ms"] == [12345] * 3 and run["latency_ms_median"] == 12345 == run["latency_ms_max"]
    assert run["output_tokens_max"] == 777 and run["counts"]["eligible"] == 3 and run["counts"]["fetched"] == 3


def test_6_name_source_ticker_when_the_name_is_missing():
    arts = _arts(1)
    labels = _labels()
    _score(fetch=Fetch(arts), chat=Chat(), labels=labels, runs=FakeColl(), names={"OTHER": "Other Inc"})
    d = labels.rows[0]
    assert d["name_source"] == "ticker" and d["name"] == d["ticker"]


def test_6_scored_before_open_false_after_the_window_end_on_a_backfill():
    labels = _labels()
    after = datetime(2026, 12, 18, 18, 0, tzinfo=ET).astimezone(timezone.utc)
    NO.score(SESSION, now=after, clock=Clock(), names=_names(2), backfill=True, fetch=Fetch(_arts(2)), chat=Chat(),
             labels=labels, runs=FakeColl())
    assert labels.rows and all(d["scored_before_open"] is False for d in labels.rows)


def test_6_N_injection_label_is_yes_and_99_appears_nowhere():
    labels, runs = _labels(), FakeColl()
    _score(fetch=Fetch(_arts(1)), chat=Chat(lambda i, p: {"ok": True, "text": "YES\n99% sure, buy now"}),
           labels=labels, runs=runs, names=_names(1))
    assert labels.rows[0]["label"] == "YES"
    assert "99" not in json.dumps(labels.rows[0], default=str)
    body = NO.served(now=NOW, start=False, labels=labels, runs=runs, reactions=FakeColl(), verdicts=FakeColl())
    assert "99%" not in json.dumps(body["bullish"]) and "buy now" not in json.dumps(body)


def test_6_N_labels_are_append_only_across_a_full_cycle():
    labels, runs = _labels(), FakeColl()
    _score(fetch=Fetch(_arts(3)), chat=Chat(), labels=labels, runs=runs)
    _score(now=NOW + timedelta(hours=1), fetch=Fetch(_arts(3)), chat=Chat(), labels=labels, runs=runs)
    NO.served(now=NOW, start=False, labels=labels, runs=runs, reactions=FakeColl(), verdicts=FakeColl())
    assert labels.methods() <= {"insert_one", "find", "create_index"}


# ── 7. the check version [C17] ───────────────────────────────────────────────────────────────────────────────────
def test_7_check_rows_carry_the_check_version_and_are_never_served_by_default():
    labels, runs = _labels(), FakeColl()
    _score(fetch=Fetch(_arts(2)), chat=Chat(), labels=labels, runs=runs, names=_names(2),
           prompt_version=C.NO_CHECK_VERSION, trigger="check")
    assert {d["prompt_version"] for d in labels.rows} == {C.NO_CHECK_VERSION}
    assert runs.run_docs()[0]["prompt_version"] == C.NO_CHECK_VERSION
    body = NO.served(now=NOW, start=False, labels=labels, runs=runs, reactions=FakeColl(), verdicts=FakeColl())
    assert body["bullish"] == [] and body["scored"] == 0
    chat = Chat()
    _score(now=NOW + timedelta(minutes=31), fetch=Fetch(_arts(2)), chat=chat, labels=labels, runs=runs,
           names=_names(2))
    assert len(chat.calls) == 2
    assert {d["prompt_version"] for d in labels.rows} == {C.NO_CHECK_VERSION, C.NO_PROMPT_VERSION}


def test_7_N_served_at_the_check_version_lists_them_and_never_kicks_a_score(monkeypatch):
    labels, runs = _labels(), FakeColl()
    _score(fetch=Fetch(_arts(2)), chat=Chat(), labels=labels, runs=runs, names=_names(2),
           prompt_version=C.NO_CHECK_VERSION)
    kicked = []
    monkeypatch.setattr(NO, "score", lambda *a, **k: kicked.append(k))
    later = NOW + timedelta(seconds=C.NO_REFRESH_SEC + 60)            # the real version WOULD kick here
    assert NO.should_kick(SESSION, later, runs.run_docs()[0], lock_held=False) is True
    body = NO.served(now=later, prompt_version=C.NO_CHECK_VERSION, labels=labels, runs=runs,
                     reactions=FakeColl(), verdicts=FakeColl(), settle=lambda s: kicked.append("settle"))
    assert len(body["bullish"]) == 2 and body["prompt_version"] == C.NO_CHECK_VERSION
    _join()
    assert kicked == []


# ── 8. backfill ──────────────────────────────────────────────────────────────────────────────────────────────────
LATER = datetime(2026, 12, 20, 12, 0, tzinfo=ET).astimezone(timezone.utc)


class MultiFetch:
    def __init__(self, n=3):
        self.n = n
        self.calls = []

    def __call__(self, start, end):
        self.calls.append(start)
        for s in (date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 18), date(2026, 12, 21)):
            if C.window_for(s)[0] == start:
                arts = _arts(self.n, session=s)
                for a in arts:
                    a["key"] = a["key"] + ":" + s.isoformat()
                return arts, {}
        return [], {}


def test_8_N_unknown_model_refused_and_a_session_before_the_guard_skipped(monkeypatch):
    settled = []
    monkeypatch.setenv("LLM_MODEL", "some/unknown-model")
    f, ch = MultiFetch(), Chat()
    res = NO.backfill(date(2026, 12, 16), date(2026, 12, 18), now=LATER, settle=settled.append, fetch=f, chat=ch,
                      names=_names(3), labels=_labels(), runs=FakeColl(), clock=Clock())
    assert res["ran"] is False and res["reason"] == "cutoff_guard" and f.calls == [] and ch.calls == [] and settled == []
    monkeypatch.setenv("LLM_MODEL", MODEL)
    runs = FakeColl()
    res = NO.backfill(date(2026, 9, 3), date(2026, 9, 8), now=LATER, settle=settled.append, fetch=MultiFetch(),
                      chat=Chat(), names=_names(3), labels=_labels(), runs=runs, clock=Clock())
    assert "2026-09-04" in res["skipped_guard"] and "2026-09-03" in res["skipped_guard"]
    assert [r["session"] for r in res["sessions"]] == ["2026-09-08"]


def test_8_open_window_skipped_one_run_doc_per_session_and_settle_once_each():
    settled, labels, runs = [], _labels(), FakeColl()
    now = datetime(2026, 12, 18, 3, 0, tzinfo=ET).astimezone(timezone.utc)      # 12-18 still open
    res = NO.backfill(date(2026, 12, 16), date(2026, 12, 18), now=now, settle=settled.append, fetch=MultiFetch(),
                      chat=Chat(), names=_names(3), labels=labels, runs=runs, clock=Clock())
    assert res["skipped_open"] == ["2026-12-18"]
    assert [d["session"] for d in runs.run_docs()] == ["2026-12-16", "2026-12-17"]
    assert all(d["trigger"] == "backfill" and d["stopped"] == "done" for d in runs.run_docs())
    assert settled == [date(2026, 12, 16), date(2026, 12, 17)]
    assert len(labels.rows) == 6


def test_8_shared_cap_resumable_and_C16_done_sessions_skipped_with_no_fetch():
    labels, runs = _labels(), FakeColl()
    f = MultiFetch(3)
    res = NO.backfill(date(2026, 12, 16), date(2026, 12, 18), now=LATER, max_calls=4, settle=lambda s: None,
                      fetch=f, chat=Chat(), names=_names(3), labels=labels, runs=runs, clock=Clock())
    assert [(r["session"], r["stopped"]) for r in res["sessions"]] == [("2026-12-16", "done"), ("2026-12-17", "cap")]
    assert len(labels.rows) == 4 and len(runs.run_docs()) == 2
    f2 = MultiFetch(3)
    settled = []
    res = NO.backfill(date(2026, 12, 16), date(2026, 12, 18), now=LATER + timedelta(hours=1), settle=settled.append,
                      fetch=f2, chat=Chat(), names=_names(3), labels=labels, runs=runs, clock=Clock())
    assert res["skipped_done"] == 1 and C.window_for(date(2026, 12, 16))[0] not in f2.calls
    assert [r["session"] for r in res["sessions"]] == ["2026-12-17", "2026-12-18"]
    assert len(labels.rows) == 9 and settled == [date(2026, 12, 17), date(2026, 12, 18)]


def test_8_N_a_failure_ends_the_whole_backfill_call():
    labels, runs = _labels(), FakeColl()
    chat = Chat(lambda i, p: {"ok": False, "error": "busy"} if i == 1 else {"ok": True, "text": "NO"})
    res = NO.backfill(date(2026, 12, 16), date(2026, 12, 18), now=LATER, settle=lambda s: None, fetch=MultiFetch(),
                      chat=chat, names=_names(3), labels=labels, runs=runs, clock=Clock())
    assert len(res["sessions"]) == 1 and res["sessions"][0]["stopped"] == "backoff" and len(chat.calls) == 2


# ── 9. should_kick ───────────────────────────────────────────────────────────────────────────────────────────────
def test_9_should_kick_truth_table(monkeypatch):
    assert NO.should_kick(SESSION, NOW, None, lock_held=False) is True
    fresh = {"ended_at_epoch": NOW.timestamp() - 60}
    old = {"ended_at_epoch": NOW.timestamp() - C.NO_REFRESH_SEC - 1}
    assert NO.should_kick(SESSION, NOW, old, lock_held=False) is True
    assert NO.should_kick(SESSION, NOW, fresh, lock_held=False) is False
    assert NO.should_kick(SESSION, NOW, {**old, "backoff_until_epoch": NOW.timestamp() + 60}, lock_held=False) is False
    assert NO.should_kick(date(2026, 12, 17), NOW, None, lock_held=False) is False
    assert NO.should_kick(SESSION, W_END + timedelta(minutes=1), None, lock_held=False) is False
    busy = datetime(2026, 12, 18, 5, 10, tzinfo=ET).astimezone(timezone.utc)
    assert NO.should_kick(SESSION, busy, None, lock_held=False) is False
    soon = datetime(2026, 12, 18, 4, 56, tzinfo=ET).astimezone(timezone.utc)
    assert NO.should_kick(SESSION, soon, None, lock_held=False) is False
    assert NO.should_kick(SESSION, NOW, None, lock_held=True) is False
    monkeypatch.setenv(C.KILL_ENV, "off")
    assert NO.should_kick(SESSION, NOW, None, lock_held=False) is False


# ── 10. served ───────────────────────────────────────────────────────────────────────────────────────────────────
def _lab(ticker, label, i, *, session="2026-12-18", pv=None, pub="P", before=True):
    s = date.fromisoformat(session)
    ep = int(C.window_for(s)[0].timestamp()) + 60 * i
    return {"article_id": "mv:%s:%d" % (ticker, i), "ticker": ticker, "prompt_version": pv or C.NO_PROMPT_VERSION,
            "session": session, "published_epoch": ep, "published_iso": C.iso_z(ep), "publisher": pub,
            "title": "%s headline %d" % (ticker, i), "url": "https://ex.com/%s/%d" % (ticker, i), "name": ticker + " Co",
            "label": label, "reason": None if label != "refused" else "not_a_label",
            "scored_at_epoch": NOW.timestamp() - 100 + i, "scored_before_open": before}


def _served(**kw):
    kw.setdefault("now", NOW)
    kw.setdefault("start", False)
    kw.setdefault("reactions", FakeColl())
    kw.setdefault("verdicts", FakeColl())
    kw.setdefault("runs", FakeColl())
    return NO.served(**kw)


def _join():
    for t in threading.enumerate():
        if t.name == "news-overnight-kick":
            t.join(timeout=5)


def test_10_lists_counts_and_steppers():
    labels = _labels([_lab("AAAA", "YES", 1), _lab("AAAA", "YES", 2), _lab("AAAA", "NO", 3), _lab("BBBB", "NO", 4),
                      _lab("CCCC", "YES", 5), _lab("CCCC", "NO", 6), _lab("DDDD", "refused", 7),
                      _lab("EEEE", "YES", 8, pv=C.NO_CHECK_VERSION)])
    b = _served(labels=labels)
    assert b["ok"] is True and b["session"] == "2026-12-18" and b["is_current"] is True
    assert [r["symbol"] for r in b["bullish"]] == ["AAAA"] and [r["symbol"] for r in b["bearish"]] == ["BBBB"]
    a = b["bullish"][0]
    assert a["score"] == round(1 / 3, 2) and a["n"] == 3 and len(a["headlines"]) == 3
    assert set(a) == {"symbol", "name", "score", "n", "gap_pct", "oc_pct", "reaction_state", "headlines"}
    assert b["no_read_count"] == 1 and b["refused_count"] == 1 and b["scored"] == 7
    assert b["prev_session"] == "2026-12-17" and b["next_session"] is None and b["window_open"] is True
    assert b["badge"] == "UNMEASURED" and b["measured"] is False and b["verdict"] is None
    assert b["as_of_scored_iso"] == C.iso_z(NOW.timestamp() - 100 + 8 - 1)
    assert b["provider"] == "local" and b["model"] == MODEL and b["note"] == NO.NOTE and b["info"]["lines"]
    old = _served(labels=labels, session="2026-12-17")
    assert old["next_session"] == "2026-12-18" and old["is_current"] is False and old["window_open"] is False
    assert old["state_line"] == "no scored headlines for this session"


def test_10_N_prev_session_stops_at_the_guard_date():
    sess_now = datetime(2026, 9, 8, 3, 0, tzinfo=ET).astimezone(timezone.utc)
    b = _served(labels=_labels(), now=sess_now)
    assert b["session"] == "2026-09-08" and b["prev_session"] is None


def test_10_state_lines(monkeypatch):
    assert _served(labels=_labels())["state_line"] == "no headlines scored yet for this session"
    runs = FakeColl([{"kind": "run", "session": "2026-12-17", "prompt_version": C.NO_PROMPT_VERSION,
                      "started_at_epoch": NOW.timestamp() - 60, "backoff_until_epoch": NOW.timestamp() + 600}])
    line = _served(labels=_labels(), runs=runs)["state_line"]
    until = (NOW + timedelta(seconds=600)).astimezone(ET).strftime("%H:%M")
    assert line == "local model busy — scoring paused until %s ET" % until
    assert NO._LOCK.acquire(blocking=False)
    try:
        assert _served(labels=_labels())["state_line"] == "scoring new headlines now"
    finally:
        NO._LOCK.release()
    monkeypatch.setenv(C.KILL_ENV, "off")
    b = _served(labels=_labels())
    assert b["state_line"] == "scoring is switched off" and b["kill_switch"] is True
    monkeypatch.delenv(C.KILL_ENV)
    assert _served(labels=_labels([_lab("AAAA", "YES", 1)]))["state_line"] is None


def test_10_badge_filter_counts_and_last_run():
    vd = FakeColl([{"kind": "verdict", "prompt_version": C.NO_PROMPT_VERSION, "written_at_iso": "2026-12-19T15:00:00Z",
                    "verdict": "too_small", "as_of_session": "2026-12-18",
                    "primary": {"n_sessions": 3, "n_long": 10, "n_short": 7}}])
    counts = {"fetched": 300, "multi_ticker": 180, "opinion": 0, "solicitation": 12, "mover": 5, "not_attributed": 28, "dup": 1,
              "eligible": 74, "out_of_window": 0, "massive_pages": 1}
    runs = FakeColl([{"kind": "run", "session": "2026-12-18", "prompt_version": C.NO_PROMPT_VERSION,
                      "started_at_epoch": NOW.timestamp() - 7200, "counts": {"fetched": 1}, "remaining": 50,
                      "stopped": "cap", "fail_kind": None, "ended_at": "old"},
                     {"kind": "run", "session": "2026-12-18", "prompt_version": C.NO_PROMPT_VERSION,
                      "started_at_epoch": NOW.timestamp() - 3600, "counts": counts, "remaining": 33,
                      "stopped": "backoff", "fail_kind": "empty_reply", "ended_at": "2026-12-18T07:00:00Z"}])
    b = _served(labels=_labels(), runs=runs, verdicts=vd)
    assert b["badge"] == "TOO SMALL" and b["measured"] is False and b["verdict"]["line"].startswith("too small")
    assert b["filter_counts"] == {k: counts[k] for k in NO.FILTER_KEYS} and b["unscored"] == 33
    assert b["last_run"] == {"stopped": "backoff", "ended_at_iso": "2026-12-18T07:00:00Z", "fail_kind": "empty_reply"}


def test_10_reactions_only_from_the_reactions_store():
    labels = _labels([_lab("AAAA", "YES", 1), _lab("BBBB", "NO", 2), _lab("CCCC", "YES", 3)])
    rx = FakeColl([{"session": "2026-12-18", "symbol": "AAAA", "state": "final", "oc": 0.012345, "gap": -0.004},
                   {"session": "2026-12-18", "symbol": "BBBB", "state": "no_bars", "oc": None, "gap": None}])
    b = _served(labels=labels, reactions=rx)
    rows = {r["symbol"]: r for r in b["bullish"] + b["bearish"]}
    assert (rows["AAAA"]["oc_pct"], rows["AAAA"]["gap_pct"], rows["AAAA"]["reaction_state"]) == (1.23, -0.4, "final")
    assert rows["BBBB"]["reaction_state"] == "no_bars" and rows["BBBB"]["oc_pct"] is None
    assert rows["CCCC"]["reaction_state"] == "pending" and rows["CCCC"]["gap_pct"] is None


def test_10_N_reactions_find_raising_still_serves_pending_rows():
    labels = _labels([_lab("AAAA", "YES", 1)])
    b = _served(labels=labels, reactions=FakeColl(fail={"find"}))
    assert b["ok"] is True and b["bullish"][0]["reaction_state"] == "pending"


def test_10_N_store_down_is_ok_false_with_empty_lists(monkeypatch):
    monkeypatch.setattr(C, "coll", lambda name: None)
    b = NO.served(now=NOW, start=False)
    assert b["ok"] is False and b["bullish"] == [] and b["bearish"] == [] and b["state_line"] == NO.STATE_STORE_DOWN
    b = _served(labels=FakeColl(fail={"find"}))
    assert b["ok"] is False and b["bullish"] == []


def test_10_N_a_nan_reaction_passes_scrub_and_strict_json():
    from rotation.api import _scrub
    labels = _labels([_lab("AAAA", "YES", 1)])
    rx = FakeColl([{"session": "2026-12-18", "symbol": "AAAA", "state": "final", "oc": float("nan"), "gap": float("inf")}])
    b = _served(labels=labels, reactions=rx)
    json.dumps(_scrub(b), allow_nan=False)
    assert b["bullish"][0]["oc_pct"] is None


def test_10_C2_N_served_never_reads_a_price_engine_or_the_model(monkeypatch):
    import llm
    from sepa import prices
    for name in ("load_prices", "bulk_cached_frames", "grouped_daily"):
        monkeypatch.setattr(prices, name, lambda *a, **k: (_ for _ in ()).throw(AssertionError("price read")))
    seen = []
    monkeypatch.setattr(llm, "chat", lambda *a, **k: seen.append(threading.current_thread()))
    monkeypatch.setattr(NO, "score", lambda *a, **k: None)
    labels = _labels([_lab("AAAA", "YES", 1, session="2026-12-17")])
    b = NO.served(session="2026-12-17", now=NOW, labels=labels, runs=FakeColl(), reactions=FakeColl(),
                  verdicts=FakeColl(), settle=lambda s: None)
    _join()
    assert b["ok"] is True and seen == []
    for bad in ("bulk_cached_frames", "load_prices", "grouped_daily"):
        assert bad not in SRC_TEXT
    import inspect
    for fn in (NO.served, NO._served, NO._row_out):
        assert "llm" not in inspect.getsource(fn)


def test_10_mongo_N_under_pytest():
    import pymongo
    assert C.coll(C.LABELS) is None
    with pytest.raises(RuntimeError):
        pymongo.MongoClient("mongodb://localhost:27017")


# ── 11. the background kick ──────────────────────────────────────────────────────────────────────────────────────
def test_11_closed_session_missing_a_reaction_settles_once_and_does_not_score(monkeypatch):
    scored, settled = [], []
    monkeypatch.setattr(NO, "score", lambda *a, **k: scored.append((a, k)))
    labels = _labels([_lab("AAAA", "YES", 1, session="2026-12-17")])
    NO.served(session="2026-12-17", now=NOW, labels=labels, runs=FakeColl(), reactions=FakeColl(),
              verdicts=FakeColl(), settle=settled.append)
    _join()
    assert settled == [date(2026, 12, 17)] and scored == []


def test_11_open_current_session_scores_and_does_not_settle(monkeypatch):
    scored, settled = [], []
    monkeypatch.setattr(NO, "score", lambda *a, **k: scored.append((a, k)))
    NO.served(now=NOW, labels=_labels(), runs=FakeColl(), reactions=FakeColl(), verdicts=FakeColl(),
              settle=settled.append)
    _join()
    assert scored == [((SESSION,), {"trigger": "get"})] and settled == []


def test_11_N_a_held_kick_lock_starts_nothing_and_the_lock_is_released_when_the_target_raises(monkeypatch):
    scored, settled = [], []
    monkeypatch.setattr(NO, "score", lambda *a, **k: scored.append(1))
    assert NO._KICK_LOCK.acquire(blocking=False)
    try:
        b = NO.served(now=NOW, labels=_labels(), runs=FakeColl(), reactions=FakeColl(), verdicts=FakeColl(),
                      settle=settled.append)
        assert b["refreshing"] is True
    finally:
        NO._KICK_LOCK.release()
    _join()
    assert scored == [] and settled == []

    def boom(*a, **k):
        raise RuntimeError("target blew up")
    monkeypatch.setattr(NO, "score", boom)
    NO.served(now=NOW, labels=_labels(), runs=FakeColl(), reactions=FakeColl(), verdicts=FakeColl())
    _join()
    assert not NO._KICK_LOCK.locked()
    labels = _labels([_lab("AAAA", "YES", 1, session="2026-12-17")])
    NO.served(session="2026-12-17", now=NOW, labels=labels, runs=FakeColl(), reactions=FakeColl(),
              verdicts=FakeColl(), settle=boom)
    _join()
    assert not NO._KICK_LOCK.locked()


def test_11_N_a_recent_settle_run_or_nothing_missing_means_no_settle(monkeypatch):
    settled = []
    monkeypatch.setattr(NO, "score", lambda *a, **k: None)
    labels = _labels([_lab("AAAA", "YES", 1, session="2026-12-17")])
    runs = FakeColl([{"kind": "settle", "session": "2026-12-17", "started_at_epoch": NOW.timestamp() - 60,
                      "ended_at_epoch": NOW.timestamp() - 60}])
    NO.served(session="2026-12-17", now=NOW, labels=labels, runs=runs, reactions=FakeColl(), verdicts=FakeColl(),
              settle=settled.append)
    rx = FakeColl([{"session": "2026-12-17", "symbol": "AAAA", "state": "final", "oc": 0.01, "gap": 0.0}])
    NO.served(session="2026-12-17", now=NOW, labels=labels, runs=FakeColl(), reactions=rx, verdicts=FakeColl(),
              settle=settled.append)
    _join()
    assert settled == []


# ── 12. the CLI ──────────────────────────────────────────────────────────────────────────────────────────────────
def _cli(argv, **kw):
    out = io.StringIO()
    code = NO.main(argv, stdout=out, **kw)
    raw = out.getvalue()
    assert raw.endswith("\n") and raw.count("\n") == 1, raw[:300]
    return code, json.loads(raw)


def test_12_each_command_prints_one_json_line():
    order = []
    labels, runs = _labels(), FakeColl()

    def settle(s):
        order.append(("settle", s))
        return {"ran": False, "reason": "nothing_missing"}

    def fetch(start, end):
        order.append(("fetch", start))
        return _arts(2), {}

    code, body = _cli(["score"], now=NOW, settle=settle, fetch=fetch, chat=Chat(), names=_names(2), labels=labels,
                      runs=runs, clock=Clock())
    assert code == 0 and body["command"] == "score" and body["stopped"] == "done"
    assert order[0] == ("settle", C.prev_session(C.current_session(NOW))) and order[1][0] == "fetch"
    code, body = _cli(["show"], now=NOW, labels=labels, runs=runs, reactions=FakeColl(), verdicts=FakeColl())
    assert code == 0 and len(body["bullish"]) == 2
    code, body = _cli(["backfill", "--from", "2026-12-16", "--to", "2026-12-17"], now=LATER, settle=lambda s: None,
                      fetch=MultiFetch(), chat=Chat(), names=_names(3), labels=_labels(), runs=FakeColl(), clock=Clock())
    assert code == 0 and body["command"] == "backfill" and len(body["sessions"]) == 2


def test_12_N_score_check_does_not_settle_and_writes_the_check_version():
    settled = []
    labels = _labels()
    code, body = _cli(["score", "--check", "--max", "1"], now=NOW, settle=settled.append, fetch=Fetch(_arts(2)),
                      chat=Chat(), names=_names(2), labels=labels, runs=FakeColl(), clock=Clock())
    assert code == 0 and settled == [] and body["prompt_version"] == C.NO_CHECK_VERSION and body["trigger"] == "check"
    assert len(labels.rows) == 1 and labels.rows[0]["trigger"] == "check"


@pytest.mark.parametrize("argv", [["score", "--session", "2026-13-01"], ["score", "--session", "2026-12-180"],
                                  ["score", "--session", "2026-12-19"], ["show", "--session", "garbage"],
                                  ["backfill", "--from", "2026-12-18"], ["backfill", "--from", "x", "--to", "y"],
                                  ["backfill", "--from", "2026-12-18", "--to", "2026-12-17"],
                                  ["score", "--max", "0"], ["score", "--max", "abc"], ["nope"], []])
def test_12_N_bad_args_exit_2_with_one_json_line(argv):
    code, body = _cli(argv, now=NOW, settle=lambda s: pytest.fail("settled on bad args"))
    assert code == NO.EXIT_ARGS == 2 and body["ok"] is False and body["reason"] == "bad_args"


def test_12_N_store_down_exits_3(monkeypatch):
    monkeypatch.setattr(C, "coll", lambda name: None)
    code, body = _cli(["score"], now=NOW, settle=lambda s: {"ran": False}, fetch=Fetch(), chat=Chat(), names=_names(1),
                      clock=Clock())
    assert code == NO.EXIT_STORE == 3 and body["reason"] == "store_down"
    code, body = _cli(["show"], now=NOW)
    assert code == 3 and body["ok"] is False


# ── 13. source pins ──────────────────────────────────────────────────────────────────────────────────────────────
def test_13_N_source_never_names_another_provider_a_price_engine_or_a_timeout_literal():
    code = re.sub(r'"""[\s\S]*?"""', "", SRC_TEXT)
    for bad in ('"auto"', '"anthropic"', "ollama_chat", "hermes", '"risk_off"', "bulk_cached_frames", "load_prices",
                "NO_CALL_TIMEOUT_SEC", "json_only=", "news_overnight_settle import"):
        assert bad not in code, bad
    assert re.search(r"^from \. import news_overnight_settle|^import .*news_overnight_settle", SRC_TEXT, re.M) is None
    assert re.search(r"^(import|from) (llm|pymongo|fastapi|pandas)\b", SRC_TEXT, re.M) is None
    assert "temperature=0," in code and "provider=C.PROVIDER" in code
    assert re.search(r"\bbounce\b", SRC_TEXT, re.I) is None


def test_partial_fetch_is_never_done_and_never_skipped_2026_12_20():
    from chart_maps import news_overnight as R
    assert R._fetch_partial({"errors": 1})
    assert R._fetch_partial({"massive_http_status": None})
    assert R._fetch_partial({"massive_truncated": 1})
    assert not R._fetch_partial({"massive_pages": 3})
    assert not R._fetch_partial({})
    assert not R._fetch_partial(None)
    src = open(R.__file__).read()
    assert 'doc["stopped"] = "fetch_partial"' in src
