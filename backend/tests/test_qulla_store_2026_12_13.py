"""🇸🇪 Qullamaggie live store (qulla spec §3.3, WP-2) — G1-G7 + negatives.

Hermetic: a fake http, a Mongo double, a tmp dir. Never a real Mongo write, never a provider call.
"""
from __future__ import annotations

import ast
import json
import logging
import math
import pathlib
from datetime import date

import numpy as np
import pytest

from chart_maps import board
from chart_maps import qulla_rules as QR
from chart_maps import qulla_setup as QS
from chart_maps import qulla_store as ST
from chart_maps.gajjala import constants as GC
from sepa import levered_etf as LE
from short_interest import ssr_corp as SSR
from supply_demand import key_levels as KL

BACKEND = pathlib.Path(__file__).resolve().parents[1]
SECRET = "sekretKEY123"
EXP = date(2026, 12, 11)          # a Friday
TODAY = date(2026, 12, 11)


# ── doubles ─────────────────────────────────────────────────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, status=200, body=None, bad_json=False):
        self.status_code = status
        self._body = body
        self._bad = bad_json

    def json(self):
        if self._bad:
            raise ValueError("not json")
        return self._body


class _Http:
    """Records every GET; `script` = a list of responses (or exceptions) served in order, the last one repeats."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": dict(params or {}), "timeout": timeout})
        item = self.script[0] if len(self.script) == 1 else self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _Res:
    def __init__(self, n):
        self.deleted_count = n


class _Coll:
    """A Mongo collection double: find_one / replace_one / find / delete_many on `_id` only; records every call."""

    def __init__(self):
        self.docs = {}
        self.ops = []

    def find_one(self, flt):
        self.ops.append(("find_one", flt))
        d = self.docs.get(flt["_id"])
        return json.loads(json.dumps(d)) if d is not None else None

    def replace_one(self, flt, doc, upsert=False):
        self.ops.append(("replace_one", flt["_id"]))
        assert upsert is True
        self.docs[flt["_id"]] = json.loads(json.dumps(doc, allow_nan=False))

    def find(self, flt, proj=None):
        self.ops.append(("find", flt))
        ne = flt["_id"]["$ne"]
        return [{"_id": k} for k in self.docs if k != ne]

    def delete_many(self, flt):
        self.ops.append(("delete_many", flt))
        keep = set(flt["_id"]["$nin"])
        gone = [k for k in self.docs if k not in keep]
        for k in gone:
            del self.docs[k]
        return _Res(len(gone))


class _Db:
    def __init__(self):
        self.colls = {}

    def __getitem__(self, name):
        return self.colls.setdefault(name, _Coll())


def _bar(c, v=1000.0):
    return {"o": c, "h": c * 1.02, "l": c * 0.98, "c": c, "v": v}


def _grouped_body(rows):
    return {"status": "OK", "results": [{"T": t, **b} for t, b in rows]}


TYPES = {"AAA": "CS", "BBB": "ADRC", "BRK-B": "CS", "SPY": "ETF", "WWW": "WARRANT", "QQQ": "ETF", "SPLT": "CS"}


def _day_bars(day, extra=None):
    """A fake fetch_day result: prices that move with the day so columns differ."""
    k = (day.toordinal() % 50) + 1.0
    out = {"AAA": (10 + k, 10.5 + k, 9.5 + k, 10.2 + k, 1e6), "BBB": (20.0, 21.0, 19.0, 20.5, 5e5),
           "BRK-B": (400.0, 405.0, 398.0, 401.0, 3e6), "SPY": (600.0, 601.0, 599.0, 600.5, 7e7),
           "WWW": (0.5, 0.6, 0.4, 0.55, 1e4), "QQQ": (500.0 + k, 502.0 + k, 498.0 + k, 501.0 + k, 4e7),
           "ZZZ": (5.0, 5.1, 4.9, 5.05, 2e5)}
    out.update(extra or {})
    return out


def _types_ok():
    return dict(TYPES), True, 3


# ── G1 fetch_day ────────────────────────────────────────────────────────────────────────────────────────────────
def test_g1_fetch_day_parses_and_spells_yahoo():
    body = _grouped_body([
        ("BRK.B", _bar(400.0)), ("AAA", _bar(10.0)),
        ("NANH", {"o": 1.0, "h": float("nan"), "l": 0.9, "c": 1.0, "v": 10}),
        ("ZERO", {"o": 0.0, "h": 1.0, "l": 0.9, "c": 1.0, "v": 10}),
        ("ZEROC", {"o": 1.0, "h": 1.0, "l": 0.9, "c": 0.0, "v": 10}),
        ("NEGL", {"o": 1.0, "h": 1.0, "l": -0.9, "c": 1.0, "v": 10}),
        ("NOV", {"o": 1.0, "h": 1.0, "l": 0.9, "c": 1.0}),
        ("INFV", {"o": 1.0, "h": 1.0, "l": 0.9, "c": 1.0, "v": float("inf")}),
        ("STRC", {"o": "x", "h": 1.0, "l": 0.9, "c": 1.0, "v": 10}),
        ("", _bar(3.0)),
    ])
    http = _Http(_Resp(200, body))
    out = ST.fetch_day(EXP, http=http, key=SECRET)
    assert set(out) == {"BRK-B", "AAA"}
    assert out["AAA"] == (10.0, 10.2, 9.8, 10.0, 1000.0)
    assert len(http.calls) == 1
    call = http.calls[0]
    assert call["url"] == LE.GROUPED_URL_FMT.format(day="2026-12-11")
    assert {k: v for k, v in call["params"].items() if k != "apiKey"} == ST.GROUPED_PARAMS
    assert call["params"]["apiKey"] == SECRET
    assert call["timeout"] == LE.HTTP_TIMEOUT_SEC


@pytest.mark.parametrize("resp", [
    _Resp(500, {"results": []}), _Resp(429, None), _Resp(200, None, bad_json=True), _Resp(200, {"results": []}),
    _Resp(200, {"results": [{"T": "X", "o": 0, "h": 0, "l": 0, "c": 0, "v": 0}]}),
])
def test_g1_fetch_day_failure_is_none_and_never_logs_the_key(resp, caplog):
    caplog.set_level(logging.DEBUG)
    assert ST.fetch_day(EXP, http=_Http(resp), key=SECRET) is None
    assert SECRET not in caplog.text


def test_g1_fetch_day_exception_scrubs_the_key(caplog):
    caplog.set_level(logging.DEBUG)
    exc = ConnectionError(f"HTTPSConnectionPool: /v2/aggs/grouped/x?adjusted=true&apiKey={SECRET} timed out")
    assert ST.fetch_day(EXP, http=_Http(exc), key=SECRET) is None
    assert SECRET not in caplog.text
    assert "apiKey=<redacted>" in caplog.text


def test_g1_fetch_day_without_a_key_makes_no_call():
    http = _Http(_Resp(200, _grouped_body([("AAA", _bar(10.0))])))
    assert ST.fetch_day(EXP, http=http, key="") is None
    assert http.calls == []


def test_g1_default_key_goes_through_massive_keys(monkeypatch):
    import massive_keys
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: "routed")
    http = _Http(_Resp(200, _grouped_body([("AAA", _bar(10.0))])))
    assert ST.fetch_day(EXP, http=http) is not None
    assert http.calls[0]["params"]["apiKey"] == "routed"


# ── G2 one request shape with the study ─────────────────────────────────────────────────────────────────────────
def test_g2_grouped_params_equal_the_study_store():
    from scripts import resil_traits_data as mod                 # as its own test imports it (M0 file)
    assert ST.GROUPED_PARAMS == mod.GROUPED_PARAMS
    assert LE.GROUPED_URL_FMT.format(day="2026-12-11") == mod.GROUPED_URL.format(d="2026-12-11")


# ── fetch_splits ────────────────────────────────────────────────────────────────────────────────────────────────
def test_splits_paginate_and_clean_rows():
    p1 = {"results": [{"ticker": "BRK.B", "execution_date": "2026-11-02", "split_from": 1, "split_to": 2},
                      {"ticker": "BAD", "execution_date": "2026-11-03", "split_from": 0, "split_to": 2},
                      {"ticker": "NAN", "execution_date": "2026-11-03", "split_from": 1, "split_to": float("nan")},
                      {"ticker": "NODATE", "execution_date": None, "split_from": 1, "split_to": 2}],
          "next_url": "https://api.massive.com/v3/reference/splits?cursor=abc"}
    p2 = {"results": [{"ticker": "rev", "execution_date": "2026-11-20T00:00:00", "split_from": 10, "split_to": 1}]}
    http = _Http(_Resp(200, p1), _Resp(200, p2))
    rows, complete, calls = ST.fetch_splits("2026-03-01", "2026-12-11", http=http, key=SECRET)
    assert complete is True and calls == 2
    assert rows == [{"ticker": "BRK-B", "execution_date": "2026-11-02", "split_from": 1.0, "split_to": 2.0},
                    {"ticker": "REV", "execution_date": "2026-11-20", "split_from": 10.0, "split_to": 1.0}]
    first = http.calls[0]
    assert first["url"] == SSR.BASE_URL + SSR.SPLITS_PATH
    assert first["params"]["execution_date.gte"] == "2026-03-01"
    assert first["params"]["execution_date.lte"] == "2026-12-11"
    assert first["params"]["limit"] == SSR.CA_PAGE_LIMIT
    assert http.calls[1]["url"] == p1["next_url"] and set(http.calls[1]["params"]) == {"apiKey"}


def test_splits_page_cap_is_incomplete():
    page = {"results": [], "next_url": "https://api.massive.com/v3/reference/splits?cursor=more"}
    http = _Http(_Resp(200, page))
    rows, complete, calls = ST.fetch_splits("2026-03-01", "2026-12-11", http=http, key=SECRET)
    assert complete is False and calls == SSR.CA_MAX_PAGES == len(http.calls)


def test_splits_failure_is_incomplete_and_scrubbed(caplog):
    caplog.set_level(logging.DEBUG)
    rows, complete, calls = ST.fetch_splits("2026-03-01", "2026-12-11", key=SECRET,
                                            http=_Http(RuntimeError(f"x?apiKey={SECRET}")))
    assert (rows, complete, calls) == ([], False, 1)
    rows, complete, calls = ST.fetch_splits("2026-03-01", "2026-12-11", key=SECRET, http=_Http(_Resp(503, None)))
    assert (rows, complete, calls) == ([], False, 1)
    assert SECRET not in caplog.text
    assert ST.fetch_splits("2026-03-01", "2026-12-11", key="", http=_Http(_Resp(200, {}))) == ([], False, 0)


# ── G4 window ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_g4_window_length_order_and_holiday():
    w = ST.window(EXP)
    assert len(w) == ST.store_sessions()
    assert w[-1] == EXP and w == sorted(w) and len(set(w)) == len(w)
    assert all(d.weekday() < 5 for d in w)
    w5 = ST.window(date(2026, 11, 30), 5)
    assert date(2026, 11, 26) not in w5                      # Thanksgiving (house calendar)
    assert w5 == [date(2026, 11, 20), date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25),
                  date(2026, 11, 27), date(2026, 11, 30)][-5:]
    for a, b in zip(w5, w5[1:]):
        assert KL.prev_market_day(b) == a
    assert ST.window(EXP, 0) == []


# ── G3 update ───────────────────────────────────────────────────────────────────────────────────────────────────
class _DayFetch:
    def __init__(self, fail=(), extra=None):
        self.fail = set(fail)
        self.calls = []
        self.extra = extra or {}

    def __call__(self, d):
        self.calls.append(d)
        if d in self.fail:
            return None
        return _day_bars(d, self.extra.get(d))


class _Splits:
    def __init__(self, rows=(), complete=True):
        self.rows = list(rows)
        self.complete = complete
        self.calls = []

    def __call__(self, since, until):
        self.calls.append((since, until))
        return list(self.rows), self.complete, 1


@pytest.fixture
def small_window(monkeypatch):
    monkeypatch.setattr(ST, "store_sessions", lambda: 5)
    return ST.window(EXP)


def test_g3_update_seeds_filters_and_resumes(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    fd, sp = _DayFetch(), _Splits()
    rep = ST.update(EXP, backend=be, fetch_day_fn=fd, types_fn=_types_ok, splits_fn=sp, today=TODAY)
    isos = [d.isoformat() for d in small_window]
    assert rep["fetched"] == isos and rep["missing"] == []
    assert rep["calls"] == 3 + 5 + 1
    assert rep["types_complete"] is True and rep["splits_complete"] is True
    assert be.days() == isos
    doc = be.get(EXP.isoformat())
    assert doc["syms"] == ["AAA", "BBB", "BRK-B", "QQQ"]          # CS / ADRC + the market symbol; sorted
    assert doc["dropped"] == {"type_other": 2, "type_unknown": 1}  # SPY ETF + WWW WARRANT · ZZZ unknown
    assert doc["fetched_on"] == TODAY.isoformat() and doc["n"] == 4
    assert rep["type_unknown"] == 1
    assert sp.calls == [(isos[0], TODAY.isoformat())]
    meta = be.get_meta()
    assert meta["types_as_of"] == TODAY.isoformat() and meta["types_complete"] is True
    assert meta["splits_complete"] is True and meta["calls"] == rep["calls"]

    fd2 = _DayFetch()
    rep2 = ST.update(EXP, backend=be, fetch_day_fn=fd2, types_fn=_types_ok, splits_fn=_Splits(), today=TODAY)
    assert fd2.calls == [] and rep2["fetched"] == [] and rep2["missing"] == []
    assert rep2["calls"] == 3 + 1
    assert rep2["type_unknown"] == 1                              # read back from the stored as-of doc


def test_g3_failed_day_is_missing_never_a_doc_and_retried(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    bad = small_window[2]
    rep = ST.update(EXP, backend=be, fetch_day_fn=_DayFetch(fail={bad}), types_fn=_types_ok, splits_fn=_Splits(),
                    today=TODAY)
    assert rep["missing"] == [bad.isoformat()]
    assert bad.isoformat() not in be.days() and be.get(bad.isoformat()) is None
    fd = _DayFetch()
    rep2 = ST.update(EXP, backend=be, fetch_day_fn=fd, types_fn=_types_ok, splits_fn=_Splits(), today=TODAY)
    assert fd.calls == [bad] and rep2["fetched"] == [bad.isoformat()]


def test_g3_prunes_outside_the_window(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    old = {"_id": "2026-01-05", "fetched_on": "2026-01-05", "syms": [], "n": 0, "o": [], "h": [], "l": [], "c": [],
           "v": [], "dropped": {}}
    be.put(old)
    be.put({**old, "_id": "2026-12-14"})
    rep = ST.update(EXP, backend=be, fetch_day_fn=_DayFetch(), types_fn=_types_ok, splits_fn=_Splits(), today=TODAY)
    assert rep["pruned"] == 2
    assert be.days() == [d.isoformat() for d in small_window]


def test_g3_neg_incomplete_type_map_drops_unknown_never_guesses(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    partial = {"AAA": "CS", "SPY": "ETF"}
    rep = ST.update(EXP, backend=be, fetch_day_fn=_DayFetch(), types_fn=lambda: (partial, False, 15),
                    splits_fn=_Splits(), today=TODAY)
    assert rep["types_complete"] is False
    doc = be.get(EXP.isoformat())
    assert doc["syms"] == ["AAA", "QQQ"]
    assert doc["dropped"] == {"type_other": 1, "type_unknown": 4}  # SPY ETF · BBB BRK-B WWW ZZZ unknown; QQQ by name
    assert doc["types_complete"] is False
    assert be.get_meta()["types_complete"] is False


def test_g3_neg_empty_type_map_fetches_no_day(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    fd = _DayFetch()
    rep = ST.update(EXP, backend=be, fetch_day_fn=fd, types_fn=lambda: ({}, False, 1), splits_fn=_Splits(),
                    today=TODAY)
    assert fd.calls == [] and be.days() == []
    assert rep["missing"] == [d.isoformat() for d in small_window]
    assert rep["types_complete"] is False


def test_g3_neg_day_after_today_is_missing_without_a_call(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    fd = _DayFetch()
    rep = ST.update(EXP, backend=be, fetch_day_fn=fd, types_fn=_types_ok, splits_fn=_Splits(),
                    today=small_window[-2])
    assert EXP not in fd.calls and rep["missing"] == [EXP.isoformat()]


def test_g3_splits_incomplete_is_reported(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    rep = ST.update(EXP, backend=be, fetch_day_fn=_DayFetch(), types_fn=_types_ok,
                    splits_fn=_Splits(complete=False), today=TODAY)
    assert rep["splits_complete"] is False and be.get_meta()["splits_complete"] is False


# ── G5 load_matrix ──────────────────────────────────────────────────────────────────────────────────────────────
def _doc(iso, fetched_on, bars):
    syms = sorted(bars)
    d = {"_id": iso, "fetched_on": fetched_on, "syms": syms, "n": len(syms), "dropped": {}}
    for j, k in enumerate("ohlcv"):
        d[k] = [float(bars[s][j]) for s in syms]
    return d


def _split_store(be, small_window):
    d = [x.isoformat() for x in small_window]
    # SPLT: 2:1 executed on d[3]. Docs d[0], d[1] fetched on d[1] (before the split) -> adjusted at read;
    # d[2] fetched ON the execution day -> already adjusted; d[3], d[4] fetched after.
    be.put(_doc(d[0], d[1], {"SPLT": (100, 102, 98, 100, 1000), "QQQ": (500, 501, 499, 500, 9)}))
    be.put(_doc(d[1], d[1], {"SPLT": (100, 104, 99, 102, 1000), "QQQ": (501, 502, 500, 501, 9)}))
    be.put(_doc(d[2], d[3], {"SPLT": (51, 52, 50, 51, 2000), "QQQ": (502, 503, 501, 502, 9)}))
    be.put(_doc(d[3], d[3], {"SPLT": (52, 53, 51, 52, 2000), "QQQ": (503, 504, 502, 503, 9)}))
    be.put(_doc(d[4], d[4], {"SPLT": (53, 54, 52, 53, 2000), "QQQ": (504, 505, 503, 504, 9), "AAA": (5, 5, 5, 5, 1)}))
    be.put_meta({"splits": [{"ticker": "SPLT", "execution_date": d[3], "split_from": 1.0, "split_to": 2.0}]})
    return d


def test_g5_split_after_fetch_is_adjusted_at_read(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    d = _split_store(be, small_window)
    mx = ST.load_matrix(EXP, backend=be)
    assert mx["days"] == d and mx["syms"] == ["AAA", "QQQ", "SPLT"]
    i = mx["row_of"]["SPLT"]
    assert mx["c"][i].tolist() == [50.0, 51.0, 51.0, 52.0, 53.0]
    assert mx["h"][i][:2].tolist() == [51.0, 52.0] and mx["l"][i][:2].tolist() == [49.0, 49.5]
    assert mx["o"][i][:2].tolist() == [50.0, 50.0]
    assert mx["v"][i].tolist() == [2000.0] * 5
    q = mx["row_of"]["QQQ"]
    assert mx["c"][q].tolist() == [500.0, 501.0, 502.0, 503.0, 504.0]       # QQQ present, untouched
    a = mx["row_of"]["AAA"]
    assert np.isnan(mx["c"][a][:4]).all() and mx["c"][a][4] == 5.0           # NaN = no bar
    assert mx["raw_close"][i] == 53.0 and mx["skipped"] == []


def test_g5_raw_close_is_the_stored_as_of_close(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    d = _split_store(be, small_window)
    as_of = small_window[1]                                    # a replay: the split executed after this doc's fetch
    mx = ST.load_matrix(as_of, backend=be)
    assert mx["days"] == d[:2]
    i = mx["row_of"]["SPLT"]
    assert mx["c"][i][-1] == 51.0                              # adjusted for the later split
    assert mx["raw_close"][i] == 102.0                         # as it printed / was stored


def test_g5_split_factor_is_the_one_engine(tmp_path, small_window, monkeypatch):
    be = ST.DirDaily(tmp_path / "store")
    _split_store(be, small_window)
    seen = []
    real = QS.split_factor

    def spy(splits, after_iso):
        seen.append(after_iso)
        return real(splits, after_iso)

    monkeypatch.setattr(QS, "split_factor", spy)
    ST.load_matrix(EXP, backend=be)
    assert seen and set(seen) <= {x.isoformat() for x in small_window}


def test_g5_neg_damaged_doc_skipped(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    _split_store(be, small_window)
    bad = be.get(small_window[0].isoformat())
    bad["c"] = bad["c"][:-1]
    be.put(bad)
    mx = ST.load_matrix(EXP, backend=be)
    assert mx["skipped"] == [small_window[0].isoformat()] and small_window[0].isoformat() not in mx["days"]


def test_g5_neg_empty_store():
    class _Empty:
        def days(self):
            return []

        def get_meta(self):
            return None

    mx = ST.load_matrix(EXP, backend=_Empty())
    assert mx["days"] == [] and mx["syms"] == [] and mx["c"].shape == (0, 0)
    assert ST.frame_of(mx, "AAA") is None


def test_frame_of_rows_with_a_bar_only(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    _split_store(be, small_window)
    mx = ST.load_matrix(EXP, backend=be)
    f = ST.frame_of(mx, "AAA")
    assert list(f.columns) == ["open", "high", "low", "close", "volume"]
    assert len(f) == 1 and f.index[0].date() == EXP
    g = ST.frame_of(mx, "SPLT")
    assert len(g) == 5 and g["close"].iloc[-1] == 53.0
    a = QS.frame_arrays(g)
    assert a["dates"][-1] == EXP
    assert ST.frame_of(mx, "NOPE") is None


# ── G6 DirDaily == MongoDaily ───────────────────────────────────────────────────────────────────────────────────
def test_g6_dir_and_mongo_backends_build_identical_matrices(tmp_path, small_window, monkeypatch):
    from sepa import history

    def _no_mongo():
        raise AssertionError("DirDaily touched Mongo")

    monkeypatch.setattr(history, "_get_db", _no_mongo)
    split = [{"ticker": "AAA", "execution_date": small_window[-1].isoformat(), "split_from": 1.0, "split_to": 3.0}]
    dir_be = ST.DirDaily(tmp_path / "store")
    db = _Db()
    mongo_be = ST.MongoDaily(db)
    for be in (dir_be, mongo_be):
        ST.update(EXP, backend=be, fetch_day_fn=_DayFetch(), types_fn=_types_ok,
                  splits_fn=_Splits(rows=split), today=small_window[-2])
        ST.update(EXP, backend=be, fetch_day_fn=_DayFetch(), types_fn=_types_ok,
                  splits_fn=_Splits(rows=split), today=TODAY)
    m1 = ST.load_matrix(EXP, backend=dir_be)
    m2 = ST.load_matrix(EXP, backend=mongo_be)
    assert m1["days"] == m2["days"] and m1["syms"] == m2["syms"] and m1["row_of"] == m2["row_of"]
    for k in ("o", "h", "l", "c", "v", "raw_close"):
        np.testing.assert_array_equal(m1[k], m2[k])
    a = m1["row_of"]["AAA"]
    raw = _day_bars(small_window[0])["AAA"][3]
    assert math.isclose(m1["c"][a][0], raw / 3.0)               # fetched before the split -> / 3
    assert m1["c"][a][-1] == _day_bars(EXP)["AAA"][3]          # fetched on the split day -> as stored
    coll = db[ST.COLL]
    assert set(coll.docs) == {d.isoformat() for d in small_window} | {ST.META_ID}
    assert {op for op, *_ in coll.ops} <= {"find_one", "replace_one", "find", "delete_many"}
    assert db.colls.keys() == {ST.COLL}                          # one collection only


def test_g6_mongo_unavailable_raises_cleanly(monkeypatch):
    from sepa import history
    monkeypatch.setattr(history, "_get_db", lambda: None)
    with pytest.raises(RuntimeError):
        ST.MongoDaily().days()


def test_g6_mongo_prune_keeps_meta():
    db = _Db()
    be = ST.MongoDaily(db)
    be.put({"_id": "2026-01-02"})
    be.put({"_id": "2026-12-11"})
    be.put_meta({"x": 1})
    assert be.days() == ["2026-01-02", "2026-12-11"]
    assert be.prune(["2026-12-11"]) == 1
    assert be.days() == ["2026-12-11"] and be.get_meta() == {"x": 1, "_id": ST.META_ID}


# ── G7 json-safe, derived ───────────────────────────────────────────────────────────────────────────────────────
def test_g7_docs_and_meta_are_json_safe(tmp_path, small_window):
    be = ST.DirDaily(tmp_path / "store")
    body = _grouped_body([("AAA", _bar(10.0)), ("QQQ", _bar(500.0)),
                          ("NANX", {"o": float("nan"), "h": 1, "l": 1, "c": 1, "v": 1})])
    parsed = ST.fetch_day(EXP, http=_Http(_Resp(200, body)), key=SECRET)
    assert "NANX" not in parsed
    ST.update(EXP, backend=be, fetch_day_fn=lambda d: parsed, types_fn=_types_ok, splits_fn=_Splits(), today=TODAY)
    for iso in be.days():
        json.dumps(be.get(iso), allow_nan=False)
    json.dumps(be.get_meta(), allow_nan=False)


def test_g7_store_sessions_is_derived(monkeypatch):
    assert ST.store_sessions() == max(QR.GAIN_LOOKBACKS[-1][2] + 1, QR.SETUP_MIN_BARS,
                                      board.BARS_DEFAULT + QR.TILE_MA_SPECS[-1][2] - 1,
                                      QR.EP_ADV_N + 1, QR.EP_PRIOR_LOOKBACK + 1) == 179
    monkeypatch.setattr(QR, "EP_PRIOR_LOOKBACK", 300)
    assert ST.store_sessions() == 301
    assert len(ST.window(EXP)) == 301


# ── source guards ───────────────────────────────────────────────────────────────────────────────────────────────
def _src():
    return (BACKEND / "chart_maps" / "qulla_store.py").read_text(encoding="utf-8")


def test_no_gg_state_and_one_gg_function():
    tree = ast.parse(_src())
    gs_attrs = {n.attr for n in ast.walk(tree)
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "GS"}
    assert gs_attrs == {"fetch_type_map"}
    gc_attrs = {n.attr for n in ast.walk(tree)
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "GC"}
    assert gc_attrs == {"TYPES_MAX_PAGES"}
    for banned in ("ensure_type_map", "gajjala_state", "gajjala.store", "load_latest_shared"):
        assert banned not in _src()


def test_key_and_numbers_come_from_house_names():
    src = _src()
    assert "stocks_key" in src and "_scrub_key" in src
    assert "MASSIVE_API_KEY" not in src
    assert "api.massive.com" not in src                          # URLs by name (LE / SSR), never retyped
    assert GC.TYPES_MAX_PAGES and SSR.CA_MAX_PAGES


def test_no_banned_word():
    assert ("b" + "ounce") not in _src().lower()
