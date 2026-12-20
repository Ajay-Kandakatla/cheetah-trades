"""Hermetic tests for the record side of the two-feed build (spec news_cron/spec.md rev 2, §3.6, WP `record`).

Ajay 2026-12-20, "yes to all": StockTwits-linked news gets "their own source tag, so their win rate is tracked
separately from the current feed"; "Drop the Motley Fool and other opinion pieces from labelling".

What is pinned here: the measure reads the news feed only; the track record keeps the two feeds apart (never pooled,
identical top level with or without linked labels); the read-time exclusion reaches the record only because the
labels projection keeps `url` (a fake that HONOURS the projection fails on the old `{"title": 0, "url": 0}`); the
links block runs through the same M floors; the chip face is untouched, its tooltip gains a From line, and a row with
any StockTwits-linked headline keeps the unmeasured badge [C8]. Fakes only. N = negative case.
"""
from __future__ import annotations

import copy
import inspect
import json
import re
import sys
import types
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import chart_maps
from chart_maps import news_overnight_chip as NOCH
from chart_maps import news_overnight_core as C
from chart_maps import news_overnight_track as T
from studies import news_overnight_measure as M

MODEL = next(iter(C.NO_MODEL_CUTOFF_GUARD))
GUARD = date.fromisoformat(C.NO_MODEL_CUTOFF_GUARD[MODEL])
NOW = datetime(2027, 1, 15, 21, 0, tzinfo=timezone.utc)
WIRE = "https://www.globenewswire.com/news-release/2026/12/18/%s.html"
REUTERS = "https://www.reuters.com/business/%s-2026-12-18/"
FOOL = "https://www.fool.com/investing/2026/12/18/%s/"
ZACKS = "https://www.zacks.com/stock/news/%s"
YAHOO = "https://finance.yahoo.com/news/%s.html"
TRACK_SRC = Path(T.__file__).read_text(encoding="utf-8")
FACE_RE = re.compile(r"^\S+ (?:\S+ )?(?:bullish|bearish|no read) \u00b7 n \d+ \u00b7 .+$")
TRACK = "chart_maps.news_overnight_track"


# ── fakes ─────────────────────────────────────────────────────────────────────────────────────────────────────
class _Cursor:
    def __init__(self, rows):
        self.rows = list(rows)

    def sort(self, key, direction=1):
        self.rows.sort(key=lambda d: d.get(key) or "", reverse=direction < 0)
        return self

    def limit(self, n):
        self.rows = self.rows[:n]
        return self

    def __iter__(self):
        return iter(self.rows)


class ProjColl:
    """`find(flt, projection)` that HONOURS the projection the way Mongo does (0 → drop the key; 1 → keep only those
    keys plus _id). Every other method is refused."""

    def __init__(self, rows=()):
        self.rows = [copy.deepcopy(r) for r in rows]
        self.calls = []

    def __bool__(self):
        raise NotImplementedError("Collection objects do not implement truth value testing or bool()")

    def find(self, flt=None, projection=None):
        self.calls.append(("find", copy.deepcopy(flt), copy.deepcopy(projection)))
        out = []
        for d in self.rows:
            if not all(d.get(k) == v for k, v in (flt or {}).items()):
                continue
            d = copy.deepcopy(d)
            if projection:
                inc = {k for k, v in projection.items() if v}
                if inc:
                    d = {k: v for k, v in d.items() if k in inc or k == "_id"}
                for k in (k for k, v in projection.items() if not v):
                    d.pop(k, None)
            out.append(d)
        return _Cursor(out)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def _call(*a, **k):
            self.calls.append((name, a))
            raise AssertionError("unexpected store call %s" % name)
        return _call


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    T._reset()
    NOCH._reset()
    monkeypatch.setattr(C, "coll", lambda name: None)
    yield
    T._reset()
    NOCH._reset()


# ── synthetic docs ────────────────────────────────────────────────────────────────────────────────────────────
def days(n, start=GUARD):
    d = start if C.is_session(start) else C.next_session(start)
    out = []
    while len(out) < n:
        out.append(d.isoformat())
        d = C.next_session(d)
    return out


_WORD = {"bull": "YES", "bear": "NO", "none": "UNKNOWN"}
_SEQ = [0]


def lab(sess, sym, side, *, feed=None, url=None, aid=None, live=True):
    _SEQ[0] += 1
    i = _SEQ[0]
    d = {"session": sess, "prompt_version": C.NO_PROMPT_VERSION, "ticker": sym, "label": _WORD[side],
         "model": MODEL, "article_id": aid or "a%06d" % i, "published_epoch": 1790000000 + i, "publisher": "P",
         "name": sym, "title": "%s headline %d" % (sym, i), "scored_before_open": bool(live),
         "url": (url or (REUTERS if feed == C.NO_FEED_ST else WIRE)) % ("%s-%d" % (sym.lower(), i))}
    if feed is not None:
        d["feed"] = feed
    return d


def rx(sess, sym, oc, *, state="final"):
    return {"session": sess, "symbol": sym, "state": state, "oc": oc, "gap": 0.001, "prev_close": 12.0}


def feed_fixture(sessions):
    """Two bulls and two bears a session on the news feed (legacy docs: no `feed` key)."""
    labels, reacts = [], []
    for k, s in enumerate(sessions):
        for sym, side, oc in (("AAA", "bull", 0.02), ("BBB", "bull", -0.01), ("CCC", "bear", -0.03),
                              ("DDD", "bear", 0.004 + k / 1000.0)):
            labels.append(lab(s, sym, side))
            reacts.append(rx(s, sym, oc))
    return labels, reacts


def linked_fixture(sessions):
    """StockTwits-linked labels on the SAME sessions: AAA bearish here (bullish on the feed), plus three linked-only
    names (two bulls, so both legs hold M.MIN_LEG_NAMES). Their reactions are separate docs (the shared reaction store
    holds one doc per (session, symbol); AAA's comes from the feed fixture)."""
    labels, reacts = [], []
    for s in sessions:
        labels += [lab(s, "AAA", "bear", feed=C.NO_FEED_ST), lab(s, "LNK", "bull", feed=C.NO_FEED_ST),
                   lab(s, "LNY", "bull", feed=C.NO_FEED_ST), lab(s, "LNZ", "bear", feed=C.NO_FEED_ST)]
        reacts += [rx(s, "LNK", 0.015), rx(s, "LNY", -0.005), rx(s, "LNZ", -0.02)]
    return labels, reacts


def serve(labels, reactions, *, ci=True):
    return T.served(NOW, labels=ProjColl(labels), reactions=ProjColl(reactions), verdicts=ProjColl(), ci=ci)


def top(p):
    return {k: v for k, v in p.items() if k != "links"}


# ═════ measure ════════════════════════════════════════════════════════════════════════════════════════════════
def test_build_rows_default_is_the_news_feed_and_legacy_docs_are_the_news_feed():
    assert inspect.signature(M.build_rows).parameters["feed"].default == C.NO_FEED_MASSIVE
    S = days(3)
    fl, fr = feed_fixture(S)
    ll, lr = linked_fixture(S)
    tagged = [dict(d, feed=C.NO_FEED_MASSIVE) for d in fl]
    rows_legacy, _ = M.build_rows(fl, fr + lr)
    rows_mixed, info_mixed = M.build_rows(fl + ll, fr + lr)
    rows_tagged, _ = M.build_rows(tagged + ll, fr + lr)
    assert rows_mixed == rows_legacy == rows_tagged and len(rows_legacy) == 4 * len(S)
    assert {r["symbol"] for r in rows_mixed} == {"AAA", "BBB", "CCC", "DDD"}
    st_rows, _ = M.build_rows(fl + ll, fr + lr, feed=C.NO_FEED_ST)
    assert {r["symbol"] for r in st_rows} == {"AAA", "LNK", "LNY", "LNZ"} and len(st_rows) == 4 * len(S)
    aaa_feed = [r for r in rows_mixed if r["symbol"] == "AAA"]
    aaa_st = [r for r in st_rows if r["symbol"] == "AAA"]
    assert all(r["total"] > 0 for r in aaa_feed) and all(r["total"] < 0 for r in aaa_st)        # own score each
    every, _ = M.build_rows(fl + ll, fr + lr, feed=None)                                         # nobody uses it
    assert {r["symbol"] for r in every} == {"AAA", "BBB", "CCC", "DDD", "LNK", "LNY", "LNZ"}


def test_N_build_rows_on_linked_labels_only_returns_nothing_by_default():
    S = days(2)
    ll, lr = linked_fixture(S)
    rows, info = M.build_rows(ll, lr)
    assert rows == [] and info["drops"] == {"before_guard": 0, "unsettled": 0, "no_bars": 0}


def test_measure_output_unchanged_when_linked_labels_are_added():
    S = days(4)
    fl, fr = feed_fixture(S)
    ll, lr = linked_fixture(S)
    a = M.measure(fl, fr + lr, [], now=NOW)
    b = M.measure(fl + ll, fr + lr, [], now=NOW)
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)
    assert a["counts"]["bull_names"] == 2 * len(S) and a["counts"]["bear_names"] == 2 * len(S)


def _settle(sess):
    return {"kind": "settle", "session": sess, "started_at_epoch": 1.0,
            "census": {"by_hour": [{"hour_et": 7, "eligible": 5, "live_scored": 3}]}}


OTHER_MODEL = "not-a-guarded-model-x"


def test_N_measure_unchanged_when_linked_labels_sit_on_a_later_session():
    """Refix: the stamp, the models and the census read the news feed only — a linked label on a LATER session with
    ANOTHER model moves none of them (the same-session test above could not see this)."""
    S = days(5)
    fl, fr = feed_fixture(S[:4])
    extra = [dict(lab(S[4], "LNK", "bull", feed=C.NO_FEED_ST), model=OTHER_MODEL),
             dict(lab(S[4], "LNZ", "bear", feed=C.NO_FEED_ST), model=OTHER_MODEL)]
    xr = [rx(S[4], "LNK", 0.01), rx(S[4], "LNZ", -0.01)]
    settles = [_settle(s) for s in S]
    a = M.measure(fl, fr + xr, settles, now=NOW)
    b = M.measure(fl + extra, fr + xr, settles, now=NOW)
    assert a["doc"]["as_of_session"] == S[3] and b["doc"]["as_of_session"] == S[3]
    assert b["doc"]["models"] == [MODEL]
    assert b["census"] == a["census"] and b["census"][0]["eligible"] == 5 * 4
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def test_N_measure_unchanged_by_a_lone_opinion_label_on_a_later_session():
    S = days(5)
    fl, fr = feed_fixture(S[:4])
    fool = dict(lab(S[4], "EEE", "bull", url=FOOL), model=OTHER_MODEL)
    assert C.feed_of(fool) == C.NO_FEED_MASSIVE and C.read_excluded(fool) == "opinion"
    xr = [rx(S[4], "EEE", 0.03)]
    settles = [_settle(s) for s in S]
    a = M.measure(fl, fr + xr, settles, now=NOW)
    b = M.measure(fl + [fool], fr + xr, settles, now=NOW)
    assert b["doc"]["as_of_session"] == S[3] and b["doc"]["models"] == [MODEL]
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def test_measure_stamp_does_move_for_a_news_feed_label_on_a_later_session():
    """Control for the two negatives above: a counted news-feed label on the 5th session DOES move the stamp, the
    models and the census, so those tests are not passing on a dead field."""
    S = days(5)
    fl, fr = feed_fixture(S[:4])
    extra = [dict(lab(S[4], "EEE", "bull"), model=OTHER_MODEL)]
    settles = [_settle(s) for s in S]
    b = M.measure(fl + extra, fr + [rx(S[4], "EEE", 0.03)], settles, now=NOW)
    assert b["doc"]["as_of_session"] == S[4]
    assert b["doc"]["models"] == sorted([MODEL, OTHER_MODEL])
    assert b["census"][0]["eligible"] == 5 * 5


def test_report_has_one_population_line_and_the_floors_are_untouched():
    want = ("Population: the news feed only. Labels from opinion pages, the two retired law-firm labels and "
            "StockTwits-linked labels are not in this measure (rule of 2026-12-21).")
    assert M.POPULATION_LINE == want
    S = days(2)
    fl, fr = feed_fixture(S)
    md = M.report_md(M.measure(fl, fr, [], now=NOW))
    assert md.count(want) == 1 and md.splitlines().count(want) == 1
    # Floors 60 / 200 / 30 and MIN_LEG_NAMES = 2 are HIS word (spec HIS CALL 11) — a tripwire, not a pick.
    assert (M.NO_MIN_SESSIONS, M.NO_MIN_NAMES, M.NO_MIN_SYMBOLS, M.MIN_LEG_NAMES) == (60, 200, 30, 2)


# ═════ track: never pooled ═══════════════════════════════════════════════════════════════════════════════════
def test_never_pooled_top_level_identical_and_links_block_identical():
    S = days(3)
    fl, fr = feed_fixture(S)
    ll, lr = linked_fixture(S)
    mixed = serve(fl + ll, fr + lr)
    feed_only = serve(fl, fr + lr)
    linked_only = serve(ll, fr + lr)
    assert mixed["ok"] is True and feed_only["ok"] is True and linked_only["ok"] is True
    assert top(mixed) == top(feed_only)
    for k in ("cost", "counts", "summary_line", "cumulative", "sessions", "state_line"):
        assert mixed[k] == feed_only[k], k
    assert mixed["links"] == linked_only["links"]
    assert mixed["links"]["sessions"] and mixed["links"]["counts"]["sessions_listed"] == len(S)
    assert "live_rows" not in mixed["links"] and "cost" not in mixed["links"]
    json.dumps(mixed, allow_nan=False)


def test_a_symbol_in_both_feeds_is_a_row_in_each_population_with_its_own_score():
    S = days(2)
    fl, fr = feed_fixture(S)
    ll, lr = linked_fixture(S)
    _, rows_m, _ = T.session_rows(fl + ll, fr + lr, now=NOW)
    _, rows_s, _ = T.session_rows(fl + ll, fr + lr, now=NOW, feed=C.NO_FEED_ST)
    am = [r for r in rows_m if r["symbol"] == "AAA"]
    ast = [r for r in rows_s if r["symbol"] == "AAA"]
    assert len(am) == len(ast) == len(S)
    assert all(r["total"] == 1 and r["score"] == 1.0 for r in am)
    assert all(r["total"] == -1 and r["score"] == -1.0 for r in ast)
    assert inspect.signature(T.session_rows).parameters["feed"].default == C.NO_FEED_MASSIVE


# ═════ track: read-time exclusion through served() with a projection-honouring fake ══════════════════════════
def _excluded_extras(sessions):
    """Labels that must change NOTHING: opinion pages on fool.com / zacks.com (opposite signs on existing names and a
    new name with a final reaction), the two retired law-firm ids on a wire URL, one session holding opinion labels
    only, and a StockTwits-linked label on finance.yahoo.com (listed outlet → `not_outlet`)."""
    s0, extra = sessions[0], C.next_session(date.fromisoformat(sessions[-1])).isoformat()
    labels = [lab(s0, "AAA", "bear", url=FOOL), lab(s0, "CCC", "bull", url=ZACKS), lab(s0, "OPN", "bull", url=FOOL),
              lab(extra, "OPN", "bull", url=FOOL), lab(extra, "OPZ", "bear", url=ZACKS),
              lab(s0, "YHO", "bull", feed=C.NO_FEED_ST, url=YAHOO)]
    for i, aid in enumerate(sorted(C.NO_RETIRED_SOLICIT_IDS)):
        labels.append(lab(s0, "BBB" if i == 0 else "DDD", "bull", aid=aid))
    reacts = [rx(s0, "OPN", 0.05), rx(extra, "OPN", 0.01), rx(extra, "OPZ", -0.01), rx(s0, "YHO", 0.03)]
    return labels, reacts, extra


def test_read_time_exclusion_reaches_the_record_through_served():
    S = days(2)
    fl, fr = feed_fixture(S)
    xl, xr, extra = _excluded_extras(S)
    base = serve(fl, fr + xr)
    withx = serve(fl + xl, fr + xr)
    assert withx == base
    assert extra not in {r["session"] for r in withx["sessions"]}                      # all-excluded: not listed
    assert withx["links"]["sessions"] == [] and withx["counts"]["sessions_refused_only"] == 0


def test_N_the_old_projection_makes_the_opinion_rule_a_silent_no_op(monkeypatch):
    S = days(2)
    fl, fr = feed_fixture(S)
    xl, xr, extra = _excluded_extras(S)
    monkeypatch.setattr(T, "_LABEL_PROJECTION", {"title": 0, "url": 0})
    base = serve(fl, fr + xr)
    withx = serve(fl + xl, fr + xr)
    assert withx != base                                     # the opinion labels count again without their url
    assert extra in {r["session"] for r in withx["sessions"]}


def test_linked_label_on_a_labelled_outlet_survives_and_N_vanishes_without_url(monkeypatch):
    S = days(2)
    ll, lr = linked_fixture(S)
    ok = serve(ll, lr)
    assert len(ok["links"]["sessions"]) == len(S) and ok["sessions"] == []
    monkeypatch.setattr(T, "_LABEL_PROJECTION", {"title": 0, "url": 0})
    gone = serve(ll, lr)
    assert gone["links"]["sessions"] == [] and gone["links"]["cumulative"] == {"live": None, "late": None}


def test_N_a_yahoo_finance_linked_label_is_in_neither_population():
    S = days(2)
    fl, fr = feed_fixture(S)
    y = [lab(s, "YHO", "bull", feed=C.NO_FEED_ST, url=YAHOO) for s in S]
    yr = [rx(s, "YHO", 0.02) for s in S]
    p = serve(fl + y, fr + yr)
    assert p == serve(fl, fr + yr)
    assert p["links"]["sessions"] == [] and "YHO" not in json.dumps(p)
    assert C.read_excluded(y[0]) == "not_outlet"


def test_exactly_one_labels_find_with_the_url_kept():
    S = days(1)
    fl, fr = feed_fixture(S)
    L, R = ProjColl(fl), ProjColl(fr)
    T.served(NOW, labels=L, reactions=R, verdicts=ProjColl())
    assert L.calls == [("find", {"prompt_version": C.NO_PROMPT_VERSION}, {"title": 0})]
    assert T._LABEL_PROJECTION == {"title": 0} and '{"title": 0, "url": 0}' not in TRACK_SRC


# ═════ track: the links block ════════════════════════════════════════════════════════════════════════════════
def test_links_block_is_none_safe_with_no_linked_label():
    S = days(2)
    fl, fr = feed_fixture(S)
    lk = serve(fl, fr)["links"]
    assert lk["label"] == "StockTwits-linked news"
    assert lk["apart_line"] == "StockTwits-linked news is its own record. It is never pooled with the news feed."
    assert lk["sessions"] == [] and lk["cumulative"] == {"live": None, "late": None}
    assert lk["state"] == T.STATE_EMPTY and lk["pending_line"] is None and lk["late_line"] is None
    assert lk["summary_line"] == "Track record \u00b7 StockTwits-linked: no session scored before the open has " \
                                 "settled yet."
    assert set(lk) == {"label", "apart_line", "state", "state_line", "late_line", "pending_line", "sessions",
                       "cumulative", "counts", "left_out_line", "summary_line"}
    empty = serve([], [])
    assert empty["links"]["sessions"] == [] and empty["links"]["counts"] == T._zero_counts()


def test_N_down_payload_has_links_none():
    d = T.served(NOW)                                                 # C.coll → None
    assert d["ok"] is False and d["links"] is None
    assert T.summary_line(d, feed=C.NO_FEED_ST) is None
    assert T.summary_line({"ok": True, "cumulative": {"live": None}, "links": None}, feed=C.NO_FEED_ST) is None


def test_links_state_line_reads_too_small_through_the_same_floors(monkeypatch):
    S = days(3)
    ll, lr = linked_fixture(S)
    lk = serve(ll, lr)["links"]
    live = lk["cumulative"]["live"]
    assert lk["state"] == T.STATE_TOO_SMALL and live["too_small"] is True
    assert lk["state_line"].startswith(C.VERDICT_BADGES["too_small"] + " to read")
    assert live["floors"] == {"sessions": M.NO_MIN_SESSIONS, "names": M.NO_MIN_NAMES, "symbols": M.NO_MIN_SYMBOLS}
    assert lk["summary_line"].startswith("Track record \u00b7 StockTwits-linked \u00b7 %d sessions scored before "
                                         "the open: bullish won " % len(S))
    assert lk["summary_line"].endswith(" \u00b7 " + C.VERDICT_BADGES["too_small"])
    # ONE set of floors: lowering M's floors moves BOTH populations out of TOO SMALL (no second set in the track).
    for k in ("NO_MIN_SESSIONS", "NO_MIN_NAMES", "NO_MIN_SYMBOLS"):
        monkeypatch.setattr(M, k, 1)
    fl, fr = feed_fixture(S)
    p = serve(fl + ll, fr + lr, ci=False)
    assert p["links"]["state"] == T.STATE_DESCRIPTIVE and p["state"] == T.STATE_DESCRIPTIVE


# ═════ track: pending line, summary line, cached line ════════════════════════════════════════════════════════
def test_pending_line_names_the_nightly_job_and_N_the_page_sentence_is_gone():
    S = days(2)
    fl, fr = feed_fixture(S)
    fr = [r for r in fr if not (r["session"] == S[0] and r["symbol"] in ("AAA", "CCC"))]
    p = serve(fl, fr)
    assert p["pending_line"] == ("1 closed session not settled yet (2 names). The nightly job settles a session "
                                 "after its close.")
    assert "Open a session's page to settle it." not in json.dumps(p, ensure_ascii=False)
    assert "Open a session's page" not in TRACK_SRC


def test_summary_line_per_feed_and_N_unknown_feed():
    S = days(2)
    fl, fr = feed_fixture(S)
    ll, lr = linked_fixture(S)
    p = serve(fl + ll, fr + lr)
    assert p["summary_line"] == T.summary_line(p) == T.summary_line(p, feed=None) == \
        T.summary_line(p, feed=C.NO_FEED_MASSIVE) == serve(fl, fr + lr)["summary_line"]
    assert p["summary_line"].startswith("Track record \u00b7 %d sessions scored before the open: " % len(S))
    st = T.summary_line(p, feed=C.NO_FEED_ST)
    assert st == p["links"]["summary_line"] and st.startswith("Track record \u00b7 StockTwits-linked \u00b7 ")
    assert st.split(": ", 1)[1] != p["summary_line"].split(": ", 1)[1]                 # its own numbers
    assert T.summary_line(p, feed="bogus") is None


def test_one_served_call_fills_both_memo_lines(monkeypatch):
    S = days(2)
    fl, fr = feed_fixture(S)
    ll, lr = linked_fixture(S)
    calls = []
    real = T.served

    def counting(at, ci=True, **k):
        calls.append(ci)
        return real(at, labels=ProjColl(fl + ll), reactions=ProjColl(fr + lr), verdicts=ProjColl(), ci=ci)
    monkeypatch.setattr(T, "served", counting)
    assert T.cached_line(NOW, spawn=lambda fn: fn()) is None                    # cold → one refresh, run inline
    assert calls == [False]
    want = real(NOW, labels=ProjColl(fl + ll), reactions=ProjColl(fr + lr), verdicts=ProjColl(), ci=False)
    assert T.cached_line(NOW, start=False) == want["summary_line"]
    assert T.cached_line(NOW, start=False, feed=C.NO_FEED_MASSIVE) == want["summary_line"]
    assert T.cached_line(NOW, start=False, feed=C.NO_FEED_ST) == want["links"]["summary_line"]
    assert T.cached_line(NOW, feed=C.NO_FEED_ST, spawn=lambda fn: fn()) == want["links"]["summary_line"]
    assert calls == [False]                                                     # fresh → no second read
    assert T.cached_line(NOW, feed="bogus", spawn=lambda fn: fn()) is None and calls == [False]


def test_N_a_failed_refresh_keeps_both_lines_and_the_clock(monkeypatch):
    T._MEMO.update({"line": "L", "links_line": "S", "at": 5.0})
    monkeypatch.setattr(T, "served", lambda *a, **k: {"ok": False})
    T._refresh(NOW)
    assert (T._MEMO["line"], T._MEMO["links_line"], T._MEMO["at"], T._MEMO["running"]) == ("L", "S", 5.0, False)


# ═════ chip ══════════════════════════════════════════════════════════════════════════════════════════════════
def _cur() -> str:
    return C.current_session(NOW).isoformat()


def _clab(ticker, label, i, *, feed=None, url=None):
    s = _cur()
    ep = int(C.window_for(date.fromisoformat(s))[0].timestamp()) + 60 * i
    d = {"article_id": "mv:%d" % i, "ticker": ticker, "prompt_version": C.NO_PROMPT_VERSION, "session": s,
         "published_epoch": ep, "published_iso": C.iso_z(ep), "publisher": "P", "title": "%s headline %d" % (ticker, i),
         "url": (url or (REUTERS if feed == C.NO_FEED_ST else WIRE)) % ("%s-%d" % (ticker.lower(), i)),
         "name": ticker + " Co", "label": label, "scored_at_epoch": ep + 5, "scored_before_open": True}
    if feed is not None:
        d["feed"] = feed
    return d


def _vdoc(verdict):
    """The chip suite's NULL verdict doc shape."""
    return {"prompt_version": C.NO_PROMPT_VERSION, "verdict": verdict, "written_at_iso": "2026-12-19T00:00:00Z",
            "ci_level_pct": 95, "look_sessions": 60, "as_of_session": "2026-12-18",
            "primary": {"gross_pct": 0.01, "ci_lo_pct": -0.2, "ci_hi_pct": 0.21, "placebo_p": 0.4,
                        "n_sessions": 60, "n_long": 300, "n_short": 300}}


def _fake_track(lines):
    mod = types.ModuleType(TRACK)
    mod.calls = []

    def cached_line(now=None, **k):
        mod.calls.append((now, k.get("feed")))
        return lines.get(k.get("feed"))
    mod.cached_line = cached_line
    return mod


def _rows():
    S = C.NO_FEED_ST
    return [_clab("FEED", "YES", 1), _clab("FEED", "YES", 2),                       # news feed only, 2 headlines
            _clab("MIXD", "YES", 3), _clab("MIXD", "YES", 4, feed=S), _clab("MIXD", "NO", 5, feed=S),
            _clab("LINK", "NO", 6, feed=S)]                                          # linked only


def test_chip_from_line_feeds_counts_and_the_face_is_untouched():
    labels = ProjColl(_rows())
    p = NOCH.chip_map(NOW, labels=labels, track_line=None)
    assert labels.calls == [("find", {"session": _cur(), "prompt_version": C.NO_PROMPT_VERSION}, None)]
    f, m, k = p["by_symbol"]["FEED"], p["by_symbol"]["MIXD"], p["by_symbol"]["LINK"]
    assert f["title"].split("\n")[2] == "From: news feed 2"
    assert m["title"].split("\n")[2] == "From: news feed 1 \u00b7 StockTwits-linked 2"
    assert k["title"].split("\n")[2] == "From: StockTwits-linked 1"
    assert f["feeds"] == {C.NO_FEED_MASSIVE: 2, C.NO_FEED_ST: 0}
    assert m["feeds"] == {C.NO_FEED_MASSIVE: 1, C.NO_FEED_ST: 2}
    assert k["feeds"] == {C.NO_FEED_MASSIVE: 0, C.NO_FEED_ST: 1}
    assert f["text"] == "\U0001F4F0 \U0001F7E2 bullish \u00b7 n 2 \u00b7 UNMEASURED"
    assert m["text"] == "\U0001F4F0 \U0001F7E2 bullish \u00b7 n 3 \u00b7 UNMEASURED"
    assert k["text"] == "\U0001F4F0 \U0001F534 bearish \u00b7 n 1 \u00b7 UNMEASURED"
    for blk in (f, m, k):
        assert FACE_RE.match(blk["text"]), blk["text"]
        assert "From:" not in blk["text"] and blk["title"].split("\n")[1].startswith("%d headline" % blk["n"])


def test_N_chip_block_without_headlines_has_no_empty_from_line():
    b = NOCH.chip_block({"symbol": "X", "n": 1, "score": 1.0, "headlines": []}, "bullish",
                        session_iso="2026-12-21", window=None, badge={}, track_line=None)
    assert not any(ln.startswith("From:") for ln in b["title"].split("\n"))
    assert b["feeds"] == {C.NO_FEED_MASSIVE: 0, C.NO_FEED_ST: 0}
    h = NOCH.chip_block({"symbol": "X", "n": 1, "score": 1.0, "headlines": [{"label": "YES", "feed": "weird"}]},
                        "bullish", session_iso="2026-12-21", window=None, badge={}, track_line=None)
    assert h["title"].split("\n")[2] == "From: news feed 1"                                    # unknown = news feed


def test_any_linked_headline_keeps_the_unmeasured_badge_even_under_a_verdict():
    p = NOCH.chip_map(NOW, labels=ProjColl(_rows()), verdicts=ProjColl([_vdoc("NULL")]), track_line=None)
    vline = C.verdict_view(_vdoc("NULL"))["line"]
    assert p["badge"] == "NULL" and p["measured"] is True
    f, m, k = p["by_symbol"]["FEED"], p["by_symbol"]["MIXD"], p["by_symbol"]["LINK"]
    assert f["badge"] == "NULL" and f["measured"] is True and f["text"].endswith("\u00b7 NULL")
    assert vline in f["title"].split("\n")
    for blk in (m, k):                                              # mixed AND linked-only [C8]
        assert blk["badge"] == NOCH.BADGE_UNMEASURED and blk["measured"] is False
        assert blk["text"].endswith("\u00b7 UNMEASURED") and FACE_RE.match(blk["text"])
        assert NOCH.UNMEASURED_LINE in blk["title"].split("\n") and vline not in blk["title"]


def test_track_lines_of_each_rows_own_feeds_original_first(monkeypatch):
    mline, sline = "Track record \u00b7 news line", "Track record \u00b7 StockTwits-linked \u00b7 line"
    fake = _fake_track({C.NO_FEED_MASSIVE: mline, C.NO_FEED_ST: sline})
    monkeypatch.setitem(sys.modules, TRACK, fake)
    monkeypatch.setattr(chart_maps, "news_overnight_track", fake, raising=False)
    p = NOCH.chip_map(NOW, labels=ProjColl(_rows()))
    assert p["track_line"] == mline
    assert sorted(c[1] for c in fake.calls) == sorted([C.NO_FEED_MASSIVE, C.NO_FEED_ST])     # once per feed
    f = p["by_symbol"]["FEED"]["title"].split("\n")
    m = p["by_symbol"]["MIXD"]["title"].split("\n")
    k = p["by_symbol"]["LINK"]["title"].split("\n")
    assert mline in f and sline not in f
    assert sline in k and mline not in k
    assert m.index(mline) + 1 == m.index(sline)
    assert f[-1] == m[-1] == k[-1] == NOCH.TAIL_LINE


def test_N_no_linked_row_never_asks_for_the_linked_line(monkeypatch):
    fake = _fake_track({C.NO_FEED_MASSIVE: "Track record \u00b7 x", C.NO_FEED_ST: "SHOULD NOT APPEAR"})
    monkeypatch.setitem(sys.modules, TRACK, fake)
    monkeypatch.setattr(chart_maps, "news_overnight_track", fake, raising=False)
    p = NOCH.chip_map(NOW, labels=ProjColl([_clab("FEED", "YES", 1)]))
    assert fake.calls == [(NOW, C.NO_FEED_MASSIVE)]
    assert "SHOULD NOT APPEAR" not in json.dumps(p)


def test_injected_track_lines_dict_and_N_a_plain_line_is_the_news_feeds_only():
    p = NOCH.chip_map(NOW, labels=ProjColl(_rows()),
                      track_line={C.NO_FEED_MASSIVE: "M", C.NO_FEED_ST: lambda: "S"})
    assert "S" in p["by_symbol"]["LINK"]["title"].split("\n") and p["track_line"] == "M"
    q = NOCH.chip_map(NOW, labels=ProjColl(_rows()), track_line="Track record: plain")
    assert "Track record: plain" not in q["by_symbol"]["LINK"]["title"]
    assert "Track record: plain" in q["by_symbol"]["FEED"]["title"].split("\n")


def test_N_a_yahoo_linked_label_makes_no_chip_and_the_source_keeps_one_find():
    labels = ProjColl([_clab("YHOO", "YES", 1, feed=C.NO_FEED_ST, url=YAHOO), _clab("FEED", "YES", 2)])
    p = NOCH.chip_map(NOW, labels=labels, track_line=None)
    assert set(p["by_symbol"]) == {"FEED"} and len(labels.calls) == 1
    src = Path(NOCH.__file__).read_text(encoding="utf-8")
    assert src.count(".find(") == 1 and src.count("C.aggregate(") == 1
    assert '"%s %s%s \\u00b7 n %d \\u00b7 %s"' in src                    # the face format, byte for byte
