"""🌙 Overnight news — settle step (spec §3.2b, package P6 `be-settle`), 2026-12-20.

Fakes only: `now`, `final`, `fetch`, `names` and the three collections are always
injected. No network, no Mongo, no model call.
"""
from __future__ import annotations

import io
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from pymongo.errors import DuplicateKeyError

from chart_maps import news_overnight_core as C
from chart_maps import news_overnight_settle as S

ET = ZoneInfo("America/New_York")
SRC = Path(S.__file__).read_text()
ALLOWED_OPS = {"insert_one", "find", "create_index"}


def _et(y, m, d, hh=0, mm=0, ss=0) -> datetime:
    return datetime(y, m, d, hh, mm, ss, tzinfo=ET).astimezone(timezone.utc)


def _match(doc, flt) -> bool:
    return all(doc.get(k) == v for k, v in (flt or {}).items())


class FakeColl:
    def __init__(self, docs=None, *, unique=None, dup_on=None, find_raises=False):
        self.docs = [dict(d) for d in (docs or [])]
        self.ops = []
        self.unique = unique
        self.dup_on = set(dup_on or ())
        self.find_raises = find_raises

    def find(self, flt=None, projection=None):
        self.ops.append("find")
        if self.find_raises:
            raise RuntimeError("find down")
        return [dict(d) for d in self.docs if _match(d, flt)]

    def insert_one(self, doc):
        self.ops.append("insert_one")
        if self.unique:
            k = tuple(doc.get(f) for f in self.unique)
            if k in self.dup_on or any(tuple(d.get(f) for f in self.unique) == k for d in self.docs):
                raise DuplicateKeyError("dup")
        self.docs.append(dict(doc))

    def create_index(self, *a, **k):
        self.ops.append("create_index")


class FakeFinal:
    def __init__(self, maps, ok=None, raises=False):
        self.maps = maps
        self.ok = ok or {}
        self.calls = []
        self.raises = raises

    def __call__(self, day):
        self.calls.append(day)
        if self.raises:
            raise RuntimeError("massive down")
        return dict(self.maps.get(day, {})), self.ok.get(day, True)


class FakeFetch:
    def __init__(self, articles, raises=False):
        self.articles = articles
        self.calls = []
        self.raises = raises

    def __call__(self, start, end):
        self.calls.append((start, end))
        if self.raises:
            raise RuntimeError("news down")
        return list(self.articles), {"massive_items": len(self.articles)}


def _bar(o, c):
    return {"open": float(o), "high": float(max(o, c)), "low": float(min(o, c)), "close": float(c), "volume": 1e6}


SESSION = date(2026, 12, 18)
PREV = date(2026, 12, 17)
NOW = _et(2026, 12, 19, 10, 0)
NAMES = {"ACME": "Acme Corp", "BOLT": "Bolt Industries", "CRUX": "Crux Labs", "DYNE": "Dyne Systems"}


def _label(ticker, aid, *, pv=None, before=True, session=SESSION, label="YES"):
    return {"article_id": aid, "ticker": ticker, "prompt_version": pv or C.NO_PROMPT_VERSION,
            "session": session.isoformat(), "label": label, "scored_before_open": before,
            "published_epoch": _et(2026, 12, 17, 18, 0).timestamp()}


def _article(aid, ticker, title, epoch):
    return {"key": aid, "title": title, "url": "https://example.com/" + aid, "published": float(epoch),
            "source": "Wire", "tickers_tagged": [ticker]}


ARTICLES = [
    _article("mv:1", "ACME", "Acme Corp wins a large defense contract", _et(2026, 12, 17, 18, 5).timestamp()),
    _article("mv:2", "BOLT", "Bolt Industries names a new chief executive", _et(2026, 12, 18, 7, 10).timestamp()),
    _article("mv:3", "CRUX", "Crux Labs raises full-year revenue outlook", _et(2026, 12, 18, 9, 5).timestamp()),
]

LABELS3 = [_label("ACME", "mv:1"), _label("BOLT", "mv:2"), _label("CRUX", "mv:3", before=False)]

MAPS = {PREV: {"ACME": _bar(9, 10), "BOLT": _bar(19, 20), "CRUX": _bar(39, 40)},
        SESSION: {"ACME": _bar(11, 12.1), "BOLT": _bar(19, 18), "CRUX": _bar(40, 41)}}


def _io(labels=None, reactions=None, runs=None, final=None, fetch=None, names=None):
    return dict(labels=labels if labels is not None else FakeColl(LABELS3),
                reactions=reactions if reactions is not None else FakeColl(unique=("session", "symbol")),
                runs=runs if runs is not None else FakeColl(),
                final=final if final is not None else FakeFinal(MAPS),
                fetch=fetch if fetch is not None else FakeFetch(ARTICLES),
                names=NAMES if names is None else names)


def _append_only(*colls):
    for c in colls:
        assert set(c.ops) <= ALLOWED_OPS, c.ops


def _settle_runs(runs):
    return [d for d in runs.docs if d.get("kind") == "settle"]


# ── not closed / nothing missing ─────────────────────────────────────────────

@pytest.mark.parametrize("now", [_et(2026, 12, 18, 16, 45), _et(2026, 12, 18, 23, 59, 59), _et(2026, 12, 17, 12, 0)])
def test_not_closed_session_today_or_later_fetches_and_writes_nothing(now):
    io_ = _io()
    res = S.settle(SESSION, now=now, **io_)
    assert res["ran"] is False and res["reason"] == "not_closed"
    assert io_["final"].calls == [] and io_["fetch"].calls == []
    assert io_["reactions"].docs == [] and io_["runs"].docs == []
    assert io_["labels"].ops == [] and io_["reactions"].ops == [] and io_["runs"].ops == []


def test_due_at_midnight_et_the_day_after():
    io_ = _io()
    res = S.settle(SESSION, now=_et(2026, 12, 19, 0, 0, 0), **io_)
    assert res["ran"] is True and res["ok"] is True


def test_nothing_missing_makes_zero_final_calls_and_writes_nothing():
    have = [{"session": "2026-12-18", "symbol": s, "state": "final"} for s in ("ACME", "BOLT", "CRUX")]
    io_ = _io(reactions=FakeColl(have, unique=("session", "symbol")))
    res = S.settle(SESSION, now=NOW, **io_)
    assert res == {"ran": False, "reason": "nothing_missing", "session": "2026-12-18"}
    assert io_["final"].calls == [] and io_["fetch"].calls == []
    assert len(io_["reactions"].docs) == 3 and io_["runs"].docs == []


def test_no_labels_is_nothing_missing():
    io_ = _io(labels=FakeColl([]))
    assert S.settle(SESSION, now=NOW, **io_)["reason"] == "nothing_missing"
    assert io_["final"].calls == []


# ── happy path ───────────────────────────────────────────────────────────────

def test_happy_path_three_symbols_unrounded_fractions():
    io_ = _io()
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ran"] is True and res["ok"] is True and res["n_final"] == 3 and res["n_no_bars"] == 0
    docs = {d["symbol"]: d for d in io_["reactions"].docs}
    assert set(docs) == {"ACME", "BOLT", "CRUX"}
    a = docs["ACME"]
    assert a["oc"] == 12.1 / 11 - 1                              # exact, unrounded
    assert a["gap"] == 11 / 10 - 1
    assert a["oc"] != round(a["oc"], 4)
    assert a["state"] == "final" and a["session"] == "2026-12-18"
    assert (a["open"], a["close"], a["prev_close"]) == (11.0, 12.1, 10.0)
    assert a["basis"] == "massive_grouped_adjusted"
    assert a["settled_at_epoch"] == NOW.timestamp() and a["settled_at"] == C.iso_z(NOW.timestamp())
    assert docs["BOLT"]["oc"] == 18 / 19 - 1 and docs["BOLT"]["gap"] == 19 / 20 - 1
    runs = _settle_runs(io_["runs"])
    assert len(runs) == 1
    r = runs[0]
    assert r["ok"] is True and r["n_final"] == 3 and r["n_no_bars"] == 0 and r["reason"] is None
    assert r["session"] == "2026-12-18" and r["started_at_epoch"] == NOW.timestamp()
    assert r["ended_at_epoch"] >= r["started_at_epoch"] and r["ended_at"] == C.iso_z(r["ended_at_epoch"])
    assert io_["reactions"].ops.count("create_index") >= 1
    _append_only(io_["labels"], io_["reactions"], io_["runs"])


def test_iso_string_session_is_accepted():
    io_ = _io()
    assert S.settle("2026-12-18", now=NOW, **io_)["ok"] is True
    assert io_["final"].calls == [PREV, SESSION]


@pytest.mark.parametrize("session,expected", [
    (date(2026, 12, 21), [date(2026, 12, 18), date(2026, 12, 21)]),   # Monday → Friday + Monday
    (date(2026, 11, 27), [date(2026, 11, 25), date(2026, 11, 27)]),   # Thanksgiving 11-26 skipped
])
def test_final_called_for_exactly_prev_session_and_session(session, expected):
    labels = FakeColl([_label("ACME", "mv:1", session=session)])
    final = FakeFinal({expected[0]: {"ACME": _bar(9, 10)}, expected[1]: {"ACME": _bar(10, 11)}})
    io_ = _io(labels=labels, final=final, fetch=FakeFetch([]))
    res = S.settle(session, now=_et(2026, 12, 23, 12, 0), **io_)
    assert res["ok"] is True
    assert final.calls == expected
    assert expected[0] == C.prev_session(session)


def test_symbol_absent_from_day_map_is_no_bars():
    maps = {PREV: dict(MAPS[PREV]), SESSION: {k: v for k, v in MAPS[SESSION].items() if k != "BOLT"}}
    io_ = _io(final=FakeFinal(maps))
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["n_final"] == 2 and res["n_no_bars"] == 1
    b = next(d for d in io_["reactions"].docs if d["symbol"] == "BOLT")
    assert b["state"] == "no_bars" and b["oc"] is None and b["gap"] is None and b["open"] is None
    assert b["prev_close"] == 20.0
    assert _settle_runs(io_["runs"])[0]["n_no_bars"] == 1


def test_present_on_day_absent_on_prev_is_final_with_no_gap():
    maps = {PREV: {k: v for k, v in MAPS[PREV].items() if k != "CRUX"}, SESSION: dict(MAPS[SESSION])}
    io_ = _io(final=FakeFinal(maps))
    S.settle(SESSION, now=NOW, **io_)
    c = next(d for d in io_["reactions"].docs if d["symbol"] == "CRUX")
    assert c["state"] == "final" and c["gap"] is None and c["oc"] == 41 / 40 - 1 and c["prev_close"] is None


@pytest.mark.parametrize("ok", [{PREV: False}, {SESSION: False}, {PREV: False, SESSION: False}])
def test_either_map_not_ok_writes_no_reactions(ok):
    io_ = _io(final=FakeFinal(MAPS, ok=ok))
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ran"] is True and res["ok"] is False and res["reason"] == "no_final_bars"
    assert io_["reactions"].docs == []
    assert "insert_one" not in io_["reactions"].ops
    runs = _settle_runs(io_["runs"])
    assert len(runs) == 1 and runs[0]["ok"] is False and runs[0]["reason"] == "no_final_bars"
    assert runs[0]["census"] is None and io_["fetch"].calls == []
    assert io_["final"].calls == [PREV, SESSION]                 # both days asked in the same call


def test_final_raising_never_raises_and_writes_a_run_doc():
    io_ = _io(final=FakeFinal(MAPS, raises=True))
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ran"] is True and res["ok"] is False
    assert io_["reactions"].docs == []
    runs = _settle_runs(io_["runs"])
    assert len(runs) == 1 and runs[0]["ok"] is False


def test_reactions_find_raising_never_raises():
    io_ = _io(reactions=FakeColl(find_raises=True))
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ran"] is True and res["ok"] is False


# ── symbol lookup ────────────────────────────────────────────────────────────

def test_class_share_dash_finds_the_dot_row():
    labels = FakeColl([_label("BRK-B", "mv:9")])
    final = FakeFinal({PREV: {"BRK.B": _bar(500, 500)}, SESSION: {"BRK.B": _bar(505, 510)}})
    io_ = _io(labels=labels, final=final, fetch=FakeFetch([]))
    S.settle(SESSION, now=NOW, **io_)
    d = io_["reactions"].docs[0]
    assert d["symbol"] == "BRK-B" and d["state"] == "final" and d["oc"] == 510 / 505 - 1


def test_renamed_symbol_found_through_resolve_when_as_tagged_misses():
    from sepa.symbols import RENAMES
    old, (new, _eff, _why) = next(iter(RENAMES.items()))
    labels = FakeColl([_label(old, "mv:7")])
    final = FakeFinal({PREV: {new: _bar(50, 50)}, SESSION: {new: _bar(51, 52)}})
    io_ = _io(labels=labels, final=final, fetch=FakeFetch([]))
    S.settle(SESSION, now=NOW, **io_)
    d = io_["reactions"].docs[0]
    assert d["symbol"] == old and d["state"] == "final" and d["oc"] == 52 / 51 - 1 and d["gap"] == 51 / 50 - 1


def test_as_tagged_spelling_is_tried_first():
    from sepa.symbols import RENAMES
    old, (new, _eff, _why) = next(iter(RENAMES.items()))
    labels = FakeColl([_label(old, "mv:7")])
    final = FakeFinal({PREV: {old: _bar(10, 10), new: _bar(90, 90)},
                       SESSION: {old: _bar(10, 11), new: _bar(90, 99)}})
    io_ = _io(labels=labels, final=final, fetch=FakeFetch([]))
    S.settle(SESSION, now=NOW, **io_)
    d = io_["reactions"].docs[0]
    assert d["open"] == 10.0 and d["oc"] == 11 / 10 - 1


def test_symbol_unknown_to_both_spellings_is_no_bars():
    labels = FakeColl([_label("ZZZZ", "mv:8")])
    io_ = _io(labels=labels, fetch=FakeFetch([]))
    S.settle(SESSION, now=NOW, **io_)
    assert io_["reactions"].docs[0]["state"] == "no_bars"


# ── idempotent / append-only ─────────────────────────────────────────────────

def test_second_settle_inserts_nothing_and_fetches_nothing():
    io_ = _io()
    S.settle(SESSION, now=NOW, **io_)
    n_docs, n_runs = len(io_["reactions"].docs), len(io_["runs"].docs)
    final2, fetch2 = FakeFinal(MAPS), FakeFetch(ARTICLES)
    io2 = dict(io_, final=final2, fetch=fetch2)
    res = S.settle(SESSION, now=NOW, **io2)
    assert res["reason"] == "nothing_missing"
    assert final2.calls == [] and fetch2.calls == []
    assert len(io_["reactions"].docs) == n_docs and len(io_["runs"].docs) == n_runs
    _append_only(io_["labels"], io_["reactions"], io_["runs"])


def test_later_label_for_new_symbol_inserts_only_that_symbol():
    io_ = _io()
    S.settle(SESSION, now=NOW, **io_)
    before = {d["symbol"]: dict(d) for d in io_["reactions"].docs}
    io_["labels"].docs.append(_label("DYNE", "mv:4"))
    maps = {PREV: dict(MAPS[PREV], DYNE=_bar(4, 5)), SESSION: dict(MAPS[SESSION], DYNE=_bar(5, 6))}
    fetch2 = FakeFetch(ARTICLES)
    res = S.settle(SESSION, now=NOW, **dict(io_, final=FakeFinal(maps), fetch=fetch2))
    assert res["ok"] is True and res["n_final"] == 1
    after = {d["symbol"]: d for d in io_["reactions"].docs}
    assert set(after) == set(before) | {"DYNE"}
    assert all(after[s] == before[s] for s in before)            # nothing rewritten
    assert fetch2.calls == []                                     # census already stored
    assert _settle_runs(io_["runs"])[1]["census"] is None


def test_duplicate_key_error_is_skipped():
    reactions = FakeColl(unique=("session", "symbol"), dup_on={("2026-12-18", "BOLT")})
    io_ = _io(reactions=reactions)
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ok"] is True and res["n_final"] == 2
    assert {d["symbol"] for d in reactions.docs} == {"ACME", "CRUX"}


def test_labels_of_every_prompt_version_are_settled():
    labels = FakeColl([_label("ACME", "mv:1"), _label("BOLT", "mv:2", pv=C.NO_CHECK_VERSION)])
    io_ = _io(labels=labels)
    S.settle(SESSION, now=NOW, **io_)
    assert {d["symbol"] for d in io_["reactions"].docs} == {"ACME", "BOLT"}


def test_labels_of_another_session_are_ignored():
    labels = FakeColl([_label("ACME", "mv:1"), _label("BOLT", "mv:2", session=PREV)])
    io_ = _io(labels=labels)
    S.settle(SESSION, now=NOW, **io_)
    assert {d["symbol"] for d in io_["reactions"].docs} == {"ACME"}


# ── census ───────────────────────────────────────────────────────────────────

def test_census_written_by_first_settle_equals_core_census():
    io_ = _io()
    res = S.settle(SESSION, now=NOW, **io_)
    start, end = C.window_for(SESSION)
    assert io_["fetch"].calls == [(start, end)]
    rows, _ = C.eligible(list(ARTICLES), SESSION, names=NAMES)
    live = [d for d in LABELS3 if d["prompt_version"] == C.NO_PROMPT_VERSION]
    want = C.census(rows, live)
    run = _settle_runs(io_["runs"])[0]
    assert run["census"] == want and res["census"] == want
    assert want["eligible"] == 3 and want["live_scored"] == 2 and want["missed_at_open"] == 1


def test_census_ignores_check_version_labels():
    labels = FakeColl([_label("ACME", "mv:1"), _label("BOLT", "mv:2", pv=C.NO_CHECK_VERSION),
                       _label("CRUX", "mv:3")])
    io_ = _io(labels=labels)
    S.settle(SESSION, now=NOW, **io_)
    rows, _ = C.eligible(list(ARTICLES), SESSION, names=NAMES)
    want = C.census(rows, [d for d in labels.docs if d["prompt_version"] == C.NO_PROMPT_VERSION])
    got = _settle_runs(io_["runs"])[0]["census"]
    assert got == want and got["live_scored"] == 2


def test_census_not_recomputed_when_an_earlier_settle_doc_has_one():
    prior = {"kind": "settle", "session": "2026-12-18", "ok": True, "census": {"eligible": 9}}
    io_ = _io(runs=FakeColl([prior]))
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ok"] is True and len(io_["reactions"].docs) == 3
    assert io_["fetch"].calls == []
    assert _settle_runs(io_["runs"])[-1]["census"] is None


def test_census_recomputed_when_earlier_settle_doc_has_none():
    prior = {"kind": "settle", "session": "2026-12-18", "ok": True, "census": None}
    io_ = _io(runs=FakeColl([prior]))
    S.settle(SESSION, now=NOW, **io_)
    assert len(io_["fetch"].calls) == 1
    assert _settle_runs(io_["runs"])[-1]["census"] is not None


def test_census_of_another_session_does_not_count():
    prior = {"kind": "settle", "session": "2026-12-17", "ok": True, "census": {"eligible": 9}}
    io_ = _io(runs=FakeColl([prior]))
    S.settle(SESSION, now=NOW, **io_)
    assert len(io_["fetch"].calls) == 1


def test_fetch_raising_census_none_reactions_still_written():
    io_ = _io(fetch=FakeFetch(ARTICLES, raises=True))
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ok"] is True and res["census"] is None and len(io_["reactions"].docs) == 3
    run = _settle_runs(io_["runs"])[0]
    assert run["ok"] is True and run["census"] is None and run["n_final"] == 3


def test_fetch_empty_census_none():
    io_ = _io(fetch=FakeFetch([]))
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ok"] is True and res["census"] is None


def test_empty_names_census_none_and_no_fetch():
    io_ = _io(names={})
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ok"] is True and res["census"] is None and len(io_["reactions"].docs) == 3
    assert io_["fetch"].calls == []


def test_empty_names_with_attribution_off_still_counts(monkeypatch):
    monkeypatch.setattr(C, "NO_ATTRIBUTION", "off")
    io_ = _io(names={})
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["census"] is not None and len(io_["fetch"].calls) == 1


# ── never the price cache, never a model ─────────────────────────────────────

def test_price_cache_never_read(monkeypatch):
    import sepa.prices as P
    calls = []

    def _boom(*a, **k):
        calls.append(1)
        raise AssertionError("price cache read")

    monkeypatch.setattr(P, "bulk_cached_frames", _boom, raising=False)
    monkeypatch.setattr(P, "load_prices", _boom, raising=False)
    io_ = _io()
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["ok"] is True and calls == []
    a = next(d for d in io_["reactions"].docs if d["symbol"] == "ACME")
    assert a["oc"] == 12.1 / 11 - 1                              # the final map's number


def test_planted_cache_frame_that_disagrees_changes_nothing(monkeypatch):
    import pandas as pd
    import sepa.prices as P
    frame = pd.DataFrame({"Open": [1.0], "Close": [100.0]}, index=pd.to_datetime(["2026-12-18"]))
    monkeypatch.setattr(P, "bulk_cached_frames", lambda *a, **k: {"ACME": frame}, raising=False)
    monkeypatch.setattr(P, "load_prices", lambda *a, **k: frame, raising=False)
    io_ = _io()
    S.settle(SESSION, now=NOW, **io_)
    a = next(d for d in io_["reactions"].docs if d["symbol"] == "ACME")
    assert a["oc"] == 12.1 / 11 - 1 and a["open"] == 11.0


def test_default_final_is_grouped_daily(monkeypatch):
    import sepa.prices as P
    seen = []

    def _gd(day, **k):
        seen.append(day)
        return dict(MAPS.get(day, {})), True

    monkeypatch.setattr(P, "grouped_daily", _gd)
    io_ = _io()
    io_.pop("final")
    S.settle(SESSION, now=NOW, **io_)
    assert seen == [PREV, SESSION]


def test_source_names_no_cache_reader_and_no_model():
    code = SRC
    assert "bulk_cached_frames" not in code
    assert "load_prices" not in code
    assert not re.search(r"\bllm\b", code)
    assert "llm" not in code
    assert "grouped_daily" in code
    assert not re.search(r"^(?:import|from)\s+(?:pymongo|fastapi|pandas|sepa|llm)", SRC, re.M)


# ── never raises / locks / store ─────────────────────────────────────────────

def test_lock_held_is_busy_in_process():
    io_ = _io()
    assert S._LOCK.acquire(blocking=False)
    try:
        res = S.settle(SESSION, now=NOW, **io_)
    finally:
        S._LOCK.release()
    assert res["ran"] is False and res["reason"] == "busy_in_process"
    assert io_["final"].calls == [] and io_["reactions"].docs == []


def test_lock_released_after_a_settle():
    S.settle(SESSION, now=NOW, **_io(final=FakeFinal(MAPS, raises=True)))
    assert not S._LOCK.locked()


def test_store_down_under_pytest():
    import pymongo
    assert C.coll(C.REACTIONS) is None
    with pytest.raises(Exception):
        pymongo.MongoClient("mongodb://localhost:27017")
    final, fetch = FakeFinal(MAPS), FakeFetch(ARTICLES)
    res = S.settle(SESSION, now=NOW, final=final, fetch=fetch, names=NAMES)
    assert res["ran"] is False and res["reason"] == "store_down"
    assert final.calls == [] and fetch.calls == []


@pytest.mark.parametrize("missing", ["labels", "reactions", "runs"])
def test_any_collection_none_is_store_down(missing, monkeypatch):
    monkeypatch.setattr(C, "coll", lambda name: None)
    io_ = _io()
    io_.pop(missing)
    res = S.settle(SESSION, now=NOW, **io_)
    assert res["reason"] == "store_down" and io_["final"].calls == []


@pytest.mark.parametrize("bad", ["2026-12-180", "garbage", None, 7, "x" * 5000])
def test_bad_session_never_raises(bad):
    io_ = _io()
    res = S.settle(bad, now=NOW, **io_)
    assert res["ran"] is False and io_["final"].calls == []


def test_ensure_indexes_unique_session_symbol():
    seen = []

    class _C:
        def create_index(self, keys, **k):
            seen.append((keys, k))

    S.ensure_indexes(_C())
    assert seen == [([("session", 1), ("symbol", 1)], {"unique": True, "name": "session_symbol_unique"})]

    class _Boom:
        def create_index(self, *a, **k):
            raise RuntimeError("down")

    S.ensure_indexes(_Boom())                                     # never raises


# ── settle_range ─────────────────────────────────────────────────────────────

def test_settle_range_ascending_market_days_only(monkeypatch):
    seen = []

    def _fake(session, **io_):
        seen.append(session)
        return {"ran": False, "reason": "nothing_missing"}

    monkeypatch.setattr(S, "settle", _fake)
    res = S.settle_range("2026-12-17", "2026-12-22", now=NOW)
    assert seen == [date(2026, 12, 17), date(2026, 12, 18), date(2026, 12, 21), date(2026, 12, 22)]
    assert date(2026, 12, 19) not in seen and date(2026, 12, 20) not in seen
    assert [r["session"] for r in res["sessions"]] == ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22"]
    assert res["ok"] is True


def test_settle_range_holiday_skipped_and_real_settles():
    labels = FakeColl([_label("ACME", "mv:1", session=date(2026, 11, 25)),
                       _label("ACME", "mv:2", session=date(2026, 11, 27))])
    final = FakeFinal({date(2026, 11, 24): {"ACME": _bar(9, 10)}, date(2026, 11, 25): {"ACME": _bar(10, 11)},
                       date(2026, 11, 27): {"ACME": _bar(11, 12)}})
    io_ = _io(labels=labels, final=final, fetch=FakeFetch([]))
    res = S.settle_range(date(2026, 11, 25), date(2026, 11, 27), now=_et(2026, 12, 1, 12), **io_)
    assert [r["session"] for r in res["sessions"]] == ["2026-11-25", "2026-11-27"]
    assert final.calls == [date(2026, 11, 24), date(2026, 11, 25), date(2026, 11, 25), date(2026, 11, 27)]
    assert {d["session"] for d in io_["reactions"].docs} == {"2026-11-25", "2026-11-27"}


def test_settle_range_bad_or_reversed():
    assert S.settle_range("nope", "2026-12-18")["ok"] is False
    assert S.settle_range("2026-12-18", "2026-12-17")["sessions"] == []


def test_settle_range_store_down_flagged():
    res = S.settle_range("2026-12-17", "2026-12-18", now=NOW)
    assert res["ok"] is False and res["reason"] == "store_down"


# ── CLI ──────────────────────────────────────────────────────────────────────

def _cli(argv):
    out = io.StringIO()
    code = S.main(argv, stdout=out)
    lines = out.getvalue().splitlines()
    assert len(lines) == 1, lines
    return code, json.loads(lines[0])


def test_cli_session_ok(monkeypatch):
    seen = []
    monkeypatch.setattr(S, "settle", lambda s, **k: seen.append(s) or {"ran": True, "ok": True, "n_final": 2})
    code, body = _cli(["settle", "--session", "2026-12-18"])
    assert code == 0 and body["ok"] is True and seen == ["2026-12-18"]


def test_cli_range_ok(monkeypatch):
    monkeypatch.setattr(S, "settle", lambda s, **k: {"ran": False, "reason": "nothing_missing"})
    code, body = _cli(["settle", "--from", "2026-12-17", "--to", "2026-12-18"])
    assert code == 0 and len(body["sessions"]) == 2


@pytest.mark.parametrize("argv", [
    ["settle", "--session", "2026-12-180"],
    ["settle", "--session", "18-12-2026"],
    ["settle", "--session", "2026-13-01"],
    ["settle", "--session", "2026-12-18", "--from", "2026-12-17"],
    ["settle", "--session", "2026-12-18", "--to", "2026-12-18"],
    ["settle", "--from", "2026-12-17"],
    ["settle", "--to", "2026-12-17"],
    ["settle"],
    [],
    ["score", "--session", "2026-12-18"],
    ["settle", "--bogus"],
])
def test_cli_bad_args_exit_2(argv, monkeypatch):
    monkeypatch.setattr(S, "settle", lambda *a, **k: pytest.fail("settle must not run"))
    code, body = _cli(argv)
    assert code == 2 and body["ok"] is False and body["reason"] == "bad_args"


def test_cli_store_down_exit_3():
    code, body = _cli(["settle", "--session", "2026-12-18"])
    assert code == 3 and body["reason"] == "store_down"
    code, body = _cli(["settle", "--from", "2026-12-17", "--to", "2026-12-18"])
    assert code == 3


def test_cli_output_has_no_nan(monkeypatch):
    monkeypatch.setattr(S, "settle", lambda s, **k: {"ran": True, "ok": True, "census": {"eligible": 1}})
    out = io.StringIO()
    S.main(["settle", "--session", "2026-12-18"], stdout=out)
    assert "NaN" not in out.getvalue()
    json.loads(out.getvalue(), parse_constant=lambda c: pytest.fail(c))


def test_settle_census_refuses_a_partial_fetch_2026_12_20():
    import inspect
    from chart_maps import news_overnight_settle as S
    assert "_fetch_partial(fcounts)" in inspect.getsource(S)
