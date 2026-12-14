"""🎓 Stock Fessor — our own nightly runner list (spec stockfessor rev 5 §3.4 / WP-2, HIS 2026-12-13 Q1 "Own nightly list").

Fixtures (tests/fixtures/stockfessor/): ONE read-only grouped-daily call per file (api container, 2026-12-13 23:04 ET,
outside RTH, nothing written) projected to every row ≥ +20% over its prior close + 30 seeded random rows (+ the prior
rows), and GG's stored type map read-only. No Mongo, no network: every db / http here is a fake.
"""
from __future__ import annotations

import ast
import json
import logging
import math
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import runners as RN
from chart_maps.stockfessor import nightly as N
from chart_maps.stockfessor import rules as SFR
from sepa import levered_etf as LE
from supply_demand import key_levels as KL

FIX = Path(__file__).parent / "fixtures" / "stockfessor"
SECRET = "SECRETKEY123"

RUNNERS_12_10 = ["YSXT", "CNEY", "TOPP", "JUNS", "PDC", "AURE", "ICCM", "YDKG", "JZ", "YXT", "NXL", "APUS", "LICN",
                 "SPWR", "VNDA", "AXG", "RANI"]                              # spec §1.4 / §1.3 — 17, regular hours
RUNNERS_12_11 = ["YSXT", "GNLN", "CABO", "AIIO", "ELPW", "ZSQR", "XHG", "PASW", "GVH", "PMEC", "XTLB", "SLNH", "SFIX",
                 "FISN", "ONCO", "BRNX", "NXL", "AUC"]                       # spec §1.4 — 18


def _load(name):
    return json.loads((FIX / name).read_text())


def _rows(name) -> dict:
    return {s: tuple(r) for s, r in _load(name)["rows"].items()}


@pytest.fixture(scope="module")
def fx():
    return {
        "2026-12-09": _rows("grouped_2026_12_09.json"),
        "2026-12-10": _rows("grouped_2026_12_10.json"),
        "2026-12-11": _rows("grouped_2026_12_11.json"),
        "raw10": _rows("grouped_2026_12_10_raw.json"),
        "types": _load("types_2026_12_11.json")["types"],
    }


def _as_study(rows: dict) -> dict:
    """The gajjala_study.superset row shape {SYM: {o, h, l, c, v}}."""
    return {s: dict(zip("ohlcv", r)) for s, r in rows.items()}


def _bar(o, h, l, c, v):
    return (o, h, l, c, v)


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, status=200, body=None, bad=False):
        self.status_code, self._body, self._bad = status, body, bad

    def json(self):
        if self._bad:
            raise ValueError("not json")
        return self._body


class FakeHttp:
    """Serves the grouped fixture of the day in the URL; counts calls; records params."""

    def __init__(self, days: dict, *, fail_day=None, status=200):
        self.days, self.fail_day, self.status = days, fail_day, status
        self.calls, self.params = [], []

    def get(self, url, params=None, timeout=None):
        day = url.rstrip("/").rsplit("/", 1)[-1]
        self.calls.append(day)
        self.params.append(dict(params or {}))
        assert timeout == LE.HTTP_TIMEOUT_SEC
        assert url == LE.GROUPED_URL_FMT.format(day=day)
        if day == self.fail_day:
            return _Resp(status=500)
        rows = self.days.get(day)
        if rows is None:
            return _Resp(status=404)
        return _Resp(self.status, {"results": [{"T": s, "o": r[0], "h": r[1], "l": r[2], "c": r[3], "v": r[4]}
                                               for s, r in rows.items()]})


class DuplicateKeyError(Exception):
    pass


class FakeColl:
    def __init__(self, docs=None, *, raise_read=False, raise_write=False):
        self.docs = dict(docs or {})
        self.raise_read, self.raise_write = raise_read, raise_write
        self.writes, self.indexes = [], []

    def find_one(self, flt):
        if self.raise_read:
            raise RuntimeError("mongo down")
        return self.docs.get(flt["_id"])

    def replace_one(self, flt, doc, upsert=False):
        if self.raise_write:
            raise RuntimeError("write refused")
        cur = self.docs.get(flt["_id"])
        if cur is not None and cur.get("complete") is True and flt.get("complete") == {"$ne": True}:
            raise DuplicateKeyError("dup")
        self.writes.append(doc)
        self.docs[doc["_id"]] = doc

    def create_index(self, *a, **kw):
        self.indexes.append((a, kw))


class FakeDb:
    def __init__(self, coll=None):
        self.coll = coll or FakeColl()
        self.names = []

    def __getitem__(self, name):
        self.names.append(name)
        return self.coll


class RaisingDb:
    def __getitem__(self, name):
        raise AssertionError("dry must not touch Mongo")


def _types_fn(types, complete=True):
    calls = []

    def f():
        calls.append(1)
        return dict(types), complete, 1
    f.calls = calls
    return f


# ── the constants are GG's BY NAME ───────────────────────────────────────────────────────────────────────────────
def test_list_numbers_are_ggs_by_name():
    assert SFR.SF_LIST_MIN_PRICE == GC.SCAN_MIN_PRICE == 0.50
    assert SFR.SF_LIST_MAX_PRICE == GC.SCAN_MAX_PRICE
    assert SFR.SF_LIST_MIN_VOLUME == GC.SCAN_MIN_VOLUME
    assert SFR.SF_LIST_MIN_CHANGE_PCT == GC.SCAN_MIN_CHANGE_PCT
    assert SFR.SF_LIST_TYPES == GC.SCAN_INSTRUMENT_TYPES
    assert SFR.SF_LIST_OTC is GC.SCAN_INCLUDE_OTC is False
    assert SFR.SF_RAN_MIN_PCT == WC.RAN_MIN_PCT
    assert N.COLL == "stockfessor_runners"
    assert N.DOC_KEYS == ("_id", "day1", "prev_day", "built_at", "complete", "counts", "types_complete", "rows", "v")
    assert N.ROW_KEYS == ("symbol", "type", "prev_close", "o", "h", "l", "c", "v", "run_pct")
    assert N.COUNT_KEYS == ("rows", "prev_ok", "vol_ok", "band_ok", "type_ok", "type_unknown", "type_out", "ran")


def test_listed_reads_the_rules_module_not_a_copy(monkeypatch):
    bar, prev = _bar(0.40, 0.70, 0.44, 0.60, 5e6), 0.45
    assert N.listed("ZZZ", bar, prev, {"ZZZ": "CS"})
    monkeypatch.setattr(SFR, "SF_LIST_MIN_PRICE", 0.75)
    assert not N.listed("ZZZ", bar, prev, {"ZZZ": "CS"})


# ── parity with gajjala_study.superset (the daily-bar form of GG's listing) ──────────────────────────────────────
@pytest.mark.parametrize("day, prev", [("2026-12-10", "2026-12-09"), ("2026-12-11", "2026-12-10"),
                                       ("raw10", "2026-12-09"), ("2026-12-09", "2026-12-09")])
def test_listed_equals_gajjala_study_superset_every_symbol(fx, day, prev):
    from scripts import gajjala_study as GSTUDY
    today, prior, types = fx[day], fx[prev], fx["types"]
    want = {s for s, _ in GSTUDY.superset(_as_study(today), _as_study(prior), types)}
    got = set()
    for s, bar in today.items():
        pb = prior.get(s)
        if N.listed(s, bar, pb[3] if pb else None, types):
            got.add(s)
    assert got == want
    assert len(today) > 100


def test_listed_equals_superset_with_an_incomplete_map_and_resolve(fx):
    from scripts import gajjala_study as GSTUDY
    today, prior = fx["2026-12-11"], fx["2026-12-10"]
    types = {s: t for i, (s, t) in enumerate(sorted(fx["types"].items())) if i % 3}
    resolve = lambda s: "ETF" if s < "M" else None                       # noqa: E731
    want = {s for s, _ in GSTUDY.superset(_as_study(today), _as_study(prior), types, resolve=resolve)}
    got = {s for s, b in today.items() if prior.get(s) and N.listed(s, b, prior[s][3], types, resolve=resolve)}
    assert got == want


def test_fixture_bars_are_finite_positive(fx):
    for k in ("2026-12-09", "2026-12-10", "2026-12-11", "raw10"):
        for s, r in fx[k].items():
            assert len(r) == 5 and all(math.isfinite(float(x)) for x in r) and min(r[:4]) > 0 and r[4] >= 0, s


# ── the runners of 12-10 / 12-11 (spec §1.4) ────────────────────────────────────────────────────────────────────
def test_runners_12_10_are_the_17(fx):
    rows, counts = N.runners_of(fx["2026-12-10"], fx["2026-12-09"], fx["types"])
    assert [r["symbol"] for r in rows] == RUNNERS_12_10
    assert counts["ran"] == 17 and set(counts) == set(N.COUNT_KEYS)
    assert all(tuple(r) == N.ROW_KEYS for r in rows)
    assert [(-r["run_pct"], r["symbol"]) for r in rows] == sorted((-r["run_pct"], r["symbol"]) for r in rows)
    y = rows[0]
    assert (y["o"], y["h"], y["l"], y["c"]) == (0.59, 4.60, 0.5599, 3.34)
    assert y["prev_close"] == 0.5299
    assert y["run_pct"] == RN._pct(4.60, 0.5299)
    assert y["type"] == "CS"


def test_runners_12_11_are_the_18(fx):
    rows, counts = N.runners_of(fx["2026-12-11"], fx["2026-12-10"], fx["types"])
    assert [r["symbol"] for r in rows] == RUNNERS_12_11
    assert counts["ran"] == 18
    assert all(r["run_pct"] >= SFR.SF_RAN_MIN_PCT for r in rows)
    by = {r["symbol"]: r for r in rows}
    assert (by["FISN"]["o"], by["FISN"]["h"], by["FISN"]["l"], by["FISN"]["c"]) == (3.32, 5.10, 3.31, 5.10)
    assert by["XTLB"]["type"] == "ADRC"


def test_counts_are_a_funnel(fx):
    _, c = N.runners_of(fx["2026-12-11"], fx["2026-12-10"], fx["types"])
    assert c["rows"] == len(fx["2026-12-11"])
    assert c["rows"] >= c["prev_ok"] >= c["vol_ok"] >= c["band_ok"]
    assert c["band_ok"] == c["type_ok"] + c["type_unknown"] + c["type_out"]
    assert c["type_ok"] + c["type_unknown"] >= c["ran"]


# ── negatives on synthetic bars ─────────────────────────────────────────────────────────────────────────────────
def _one(sym, bar, prev_close, types=None, **kw):
    return N.runners_of({sym: bar}, {sym: (1, 1, 1, prev_close, 1)}, {sym: "CS"} if types is None else types, **kw)


def test_ran_bar_is_rn_pct_at_40_exactly(monkeypatch):
    calls = []
    real = RN._pct

    def counting(hi, base):
        calls.append((hi, base))
        return real(hi, base)
    monkeypatch.setattr(RN, "_pct", counting)
    under = _bar(10.0, 13.999, 9.9, 13.0, 5e6)
    at = _bar(10.0, 14.0, 9.9, 13.0, 5e6)
    assert real(13.999, 10.0) == 39.99 and real(14.0, 10.0) == 40.0
    assert N.listed("UND", under, 10.0, {"UND": "CS"})                    # listed (+25% in band) …
    rows, c = _one("UND", under, 10.0)
    assert rows == [] and c["ran"] == 0                                    # … but +39.99% did not run
    rows, c = _one("AT", at, 10.0)
    assert [r["symbol"] for r in rows] == ["AT"] and rows[0]["run_pct"] == 40.0
    assert (13.999, 10.0) in calls and (14.0, 10.0) in calls           # RN._pct is the compare called
    monkeypatch.setattr(RN, "_pct", lambda hi, base: None)
    assert _one("AT", at, 10.0)[0] == []


def test_volume_under_one_million_not_listed():
    assert not N.listed("V", _bar(1.0, 2.0, 1.0, 1.9, 999_999), 1.0, {"V": "CS"})
    assert N.listed("V", _bar(1.0, 2.0, 1.0, 1.9, 1_000_000), 1.0, {"V": "CS"})
    rows, c = _one("V", _bar(1.0, 2.0, 1.0, 1.9, 999_999), 1.0)
    assert rows == [] and c["prev_ok"] == 1 and c["vol_ok"] == 0


def test_in_band_part_under_50c_not_listed_but_045_to_070_is():
    low = _bar(0.31, 0.49, 0.30, 0.45, 5e6)                                # +63% but never printed ≥ 50¢
    assert not N.listed("LOW", low, 0.30, {"LOW": "CS"})
    rows, c = _one("LOW", low, 0.30)
    assert rows == [] and c["vol_ok"] == 1 and c["band_ok"] == 0
    ok = _bar(0.46, 0.70, 0.44, 0.66, 5e6)
    assert N.listed("OK", ok, 0.45, {"OK": "CS"})
    rows, _ = _one("OK", ok, 0.45)
    assert [r["symbol"] for r in rows] == ["OK"] and rows[0]["run_pct"] == RN._pct(0.70, 0.45)


def test_over_100_with_no_print_in_band_not_listed():
    assert not N.listed("BIG", _bar(130.0, 160.0, 125.0, 150.0, 5e6), 100.0, {"BIG": "CS"})


def test_etf_out_and_counted():
    bar = _bar(1.0, 2.0, 1.0, 1.9, 5e6)
    assert not N.listed("FND", bar, 1.0, {"FND": "ETF"})
    rows, c = _one("FND", bar, 1.0, types={"FND": "ETF"})
    assert rows == [] and c["type_out"] == 1 and c["band_ok"] == 1
    for t in ("WARRANT", "UNIT", "ETN"):
        assert not N.listed("X", bar, 1.0, {"X": t})


def test_unknown_type_listed_with_the_list_policy():
    bar = _bar(1.0, 2.0, 1.0, 1.9, 5e6)
    assert GC.SCAN_UNKNOWN_TYPE_POLICY == "list"
    assert N.listed("NEW", bar, 1.0, {})
    rows, c = _one("NEW", bar, 1.0, types={})
    assert [r["type"] for r in rows] == [GC.SCAN_UNKNOWN_TYPE] and c["type_unknown"] == 1


def test_resolve_types_an_unknown(monkeypatch):
    bar = _bar(1.0, 2.0, 1.0, 1.9, 5e6)
    assert not N.listed("NEW", bar, 1.0, {}, resolve=lambda s: "ETF")
    assert N.listed("NEW", bar, 1.0, {}, resolve=lambda s: "CS")
    assert N.runners_of({"NEW": bar}, {"NEW": (1, 1, 1, 1.0, 1)}, {}, resolve=lambda s: "CS")[0][0]["type"] == "CS"


@pytest.mark.parametrize("prev_rows", [{}, {"P": (1, 1, 1, 0.0, 1)}, {"P": (1, 1, 1, -1.0, 1)},
                                       {"P": (1, 1, 1, float("nan"), 1)}])
def test_prev_missing_or_zero_skipped_and_counted(prev_rows):
    rows, c = N.runners_of({"P": _bar(1.0, 2.0, 1.0, 1.9, 5e6)}, prev_rows, {"P": "CS"})
    assert rows == [] and c["rows"] == 1 and c["prev_ok"] == 0


# ── [D4] floor_rows: the floors read the as-traded bar, the run the adjusted pair ───────────────────────────────
def test_floor_rows_drive_the_floors():
    adj_200 = {"S": _bar(1.0, 2.0, 1.0, 2.0, 2e6)}                         # reads $2.00 adjusted …
    raw_010 = {"S": _bar(0.05, 0.10, 0.05, 0.10, 40e6)}                     # … traded at $0.10
    prev = {"S": (1, 1, 1, 1.0, 1)}
    assert [r["symbol"] for r in N.runners_of(adj_200, prev, {"S": "CS"})[0]] == ["S"]
    assert N.runners_of(adj_200, prev, {"S": "CS"}, floor_rows=raw_010)[0] == []
    assert not N.listed("S", adj_200["S"], 1.0, {"S": "CS"}, floor_bar=raw_010["S"])
    adj_010 = {"R": _bar(0.06, 0.10, 0.06, 0.10, 40e6)}                     # reads $0.10 adjusted …
    raw_200 = {"R": _bar(1.2, 2.0, 1.2, 2.0, 2e6)}                          # … traded at $2.00
    prev_r = {"R": (1, 1, 1, 0.06, 1)}
    assert N.runners_of(adj_010, prev_r, {"R": "CS"})[0] == []
    rows, _ = N.runners_of(adj_010, prev_r, {"R": "CS"}, floor_rows=raw_200)
    assert [r["symbol"] for r in rows] == ["R"] and rows[0]["run_pct"] == RN._pct(0.10, 0.06)
    assert rows[0]["c"] == 0.10                                            # the row stays the adjusted bar


def test_floor_rows_volume_is_as_traded_and_absent_means_out():
    adj = {"S": _bar(1.0, 2.0, 1.0, 2.0, 2e6)}
    prev = {"S": (1, 1, 1, 1.0, 1)}
    assert N.runners_of(adj, prev, {"S": "CS"}, floor_rows={"S": _bar(1.0, 2.0, 1.0, 2.0, 999_999)})[0] == []
    rows, c = N.runners_of(adj, prev, {"S": "CS"}, floor_rows={})
    assert rows == [] and c["prev_ok"] == 1 and c["vol_ok"] == 0


def test_floor_rows_on_the_12_10_fixture_keep_ysxt(fx):
    rows, _ = N.runners_of(fx["2026-12-10"], fx["2026-12-09"], fx["types"], floor_rows=fx["raw10"])
    assert "YSXT" in [r["symbol"] for r in rows]


# ── fetch_grouped_day ───────────────────────────────────────────────────────────────────────────────────────────
def test_fetch_grouped_day_params_and_shape():
    http = FakeHttp({"2026-12-11": {"YSXT": (4.30, 14.94, 2.75, 2.96, 1e8), "BRK.B": (1, 2, 1, 2, 5)}})
    out = N.fetch_grouped_day(date(2026, 12, 11), http=http, key=SECRET)
    assert out["YSXT"] == (4.30, 14.94, 2.75, 2.96, 1e8)
    assert "BRK-B" in out and "BRK.B" not in out                           # symbols.for_yahoo
    assert http.params == [{"adjusted": "true", "include_otc": "false", "apiKey": SECRET}]
    N.fetch_grouped_day(date(2026, 12, 11), adjusted=False, http=http, key=SECRET)
    assert http.params[-1]["adjusted"] == "false" and http.params[-1]["include_otc"] == "false"


def test_fetch_grouped_day_uses_house_http_and_key(monkeypatch):
    import massive_keys
    from sepa import prices
    http = FakeHttp({"2026-12-10": {"A": (1, 2, 1, 2, 5)}})
    monkeypatch.setattr(prices, "_http", lambda: http)
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: SECRET)
    assert N.fetch_grouped_day("2026-12-10") == {"A": (1.0, 2.0, 1.0, 2.0, 5.0)}
    assert http.params[0]["apiKey"] == SECRET


def test_fetch_grouped_day_drops_bad_bars():
    body = {"results": [{"T": "OK", "o": 1, "h": 2, "l": 1, "c": 1.5, "v": 0},
                        {"T": "ZO", "o": 0, "h": 2, "l": 1, "c": 1.5, "v": 9},
                        {"T": "NAN", "o": 1, "h": float("nan"), "l": 1, "c": 1.5, "v": 9},
                        {"T": "NEGV", "o": 1, "h": 2, "l": 1, "c": 1.5, "v": -1},
                        {"T": "NOV", "o": 1, "h": 2, "l": 1, "c": 1.5},
                        {"T": "", "o": 1, "h": 2, "l": 1, "c": 1.5, "v": 9},
                        {"o": 1, "h": 2, "l": 1, "c": 1.5, "v": 9}, "junk", None]}

    class H:
        def get(self, url, params=None, timeout=None):
            return _Resp(200, body)
    assert N.fetch_grouped_day("2026-12-10", http=H(), key=SECRET) == {"OK": (1.0, 2.0, 1.0, 1.5, 0.0)}


class _Boom:
    def get(self, url, params=None, timeout=None):
        raise ConnectionError(f"GET {url}?apiKey={params['apiKey']} refused")


@pytest.mark.parametrize("http", [FakeHttp({}, status=200), FakeHttp({"2026-12-10": {}}),
                                  FakeHttp({"2026-12-10": {"A": (1, 2, 1, 2, 5)}}, status=403),
                                  FakeHttp({}, fail_day="2026-12-10"), _Boom()], ids=["404", "empty", "403", "500", "exc"])
def test_fetch_grouped_day_none_and_log_never_carries_the_key(http, caplog):
    caplog.set_level(logging.DEBUG)
    assert N.fetch_grouped_day("2026-12-10", http=http, key=SECRET) is None
    text = caplog.text + " ".join(str(r.args) for r in caplog.records)
    assert SECRET not in text and "apiKey" not in text and "api.massive.com" not in text
    assert caplog.records                                                  # the failure IS logged


def test_fetch_grouped_day_bad_body_and_no_key(caplog):
    caplog.set_level(logging.DEBUG)

    class Bad:
        def get(self, url, params=None, timeout=None):
            return _Resp(200, bad=True)
    assert N.fetch_grouped_day("2026-12-10", http=Bad(), key=SECRET) is None
    http = FakeHttp({"2026-12-10": {"A": (1, 2, 1, 2, 5)}})
    assert N.fetch_grouped_day("2026-12-10", http=http, key="") is None and http.calls == []
    assert SECRET not in caplog.text and "apiKey" not in caplog.text


# ── build ───────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def served(fx):
    return {"2026-12-10": fx["2026-12-10"], "2026-12-11": fx["2026-12-11"], "2026-12-09": fx["2026-12-09"]}


NOW = datetime(2026, 12, 12, 2, 10, tzinfo=timezone.utc)                    # Fri 12-11 21:10 ET


def test_build_two_grouped_one_type_map_one_doc(fx, served):
    http, db, ft = FakeHttp(served), FakeDb(), _types_fn(fx["types"])
    res = N.build(date(2026, 12, 11), now=NOW, db=db, http=http, key=SECRET, fetch_types=ft)
    assert res["state"] == "written" and res["fetches"] == 3
    assert http.calls == ["2026-12-11", "2026-12-10"] and len(ft.calls) == 1
    doc = db.coll.docs["2026-12-11"]
    assert tuple(doc) == N.DOC_KEYS and doc is res["doc"]
    assert doc["_id"] == doc["day1"] == "2026-12-11" and doc["prev_day"] == "2026-12-10"
    assert doc["complete"] is True and doc["types_complete"] is True and doc["v"] == SFR.SF_VERSION
    assert doc["built_at"] == NOW
    assert [r["symbol"] for r in doc["rows"]] == RUNNERS_12_11
    assert set(doc["counts"]) == set(N.COUNT_KEYS) and doc["counts"]["ran"] == 18
    assert db.names and set(db.names) == {N.COLL}
    assert db.coll.indexes == [(("built_at",), {"expireAfterSeconds": SFR.SF_LIST_TTL_DAYS * 86400})]


def test_build_prev_day_is_the_market_day_before(fx, served):
    http = FakeHttp(served)
    N.build(date(2026, 12, 10), now=NOW, db=FakeDb(), http=http, key=SECRET, fetch_types=_types_fn(fx["types"]))
    assert http.calls == ["2026-12-10", str(KL.prev_market_day(date(2026, 12, 10)))]


def test_complete_doc_never_overwritten(fx, served):
    db = FakeDb()
    N.build(date(2026, 12, 11), now=NOW, db=db, http=FakeHttp(served), key=SECRET, fetch_types=_types_fn(fx["types"]))
    first = db.coll.docs["2026-12-11"]
    http, ft = FakeHttp(served), _types_fn({})
    res = N.build(date(2026, 12, 11), db=db, http=http, key=SECRET, fetch_types=ft)
    assert res["state"] == "have" and res["fetches"] == 0 and http.calls == [] and ft.calls == []
    assert db.coll.docs["2026-12-11"] is first and len(db.coll.writes) == 1


def test_complete_doc_guarded_at_the_write_too(fx, served, monkeypatch):
    coll = FakeColl({"2026-12-11": {"_id": "2026-12-11", "complete": True, "rows": ["kept"]}})
    db = FakeDb(coll)
    monkeypatch.setattr(N, "list_for", lambda day1, db=None: (True, None))   # a race: the read saw nothing
    res = N.build(date(2026, 12, 11), now=NOW, db=db, http=FakeHttp(served), key=SECRET,
                  fetch_types=_types_fn(fx["types"]))
    assert res["state"] == "have" and coll.docs["2026-12-11"]["rows"] == ["kept"] and coll.writes == []


@pytest.mark.parametrize("fail_day", ["2026-12-11", "2026-12-10"])
def test_failed_grouped_writes_nothing(fx, served, fail_day):
    db, http, ft = FakeDb(), FakeHttp(served, fail_day=fail_day), _types_fn(fx["types"])
    res = N.build(date(2026, 12, 11), now=NOW, db=db, http=http, key=SECRET, fetch_types=ft)
    assert res == {"state": "fetch_failed", "doc": None, "fetches": len(http.calls)}
    assert db.coll.writes == [] and ft.calls == []


def test_incomplete_type_map_drops_unknowns_writes_and_retries(fx, served):
    types = {s: t for s, t in fx["types"].items() if s != "CABO"}           # CABO unmapped
    db = FakeDb()
    res = N.build(date(2026, 12, 11), now=NOW, db=db, http=FakeHttp(served), key=SECRET,
                  fetch_types=_types_fn(types, complete=False))
    doc = db.coll.docs["2026-12-11"]
    assert res["state"] == "written" and doc["complete"] is False and doc["types_complete"] is False
    assert "CABO" not in [r["symbol"] for r in doc["rows"]]
    assert doc["counts"]["type_unknown"] >= 1 and doc["counts"]["ran"] == len(doc["rows"]) == 17
    complete_map = FakeDb(FakeColl())
    res2 = N.build(date(2026, 12, 11), now=NOW, db=complete_map, http=FakeHttp(served), key=SECRET,
                   fetch_types=_types_fn(types, complete=True))
    assert "CABO" in [r["symbol"] for r in res2["doc"]["rows"]]           # a complete map lists the unknown
    http, ft = FakeHttp(served), _types_fn(fx["types"])
    res3 = N.build(date(2026, 12, 11), now=NOW, db=db, http=http, key=SECRET, fetch_types=ft)
    assert res3["state"] == "written" and len(http.calls) == 2 and len(ft.calls) == 1   # retried, not "have"
    assert db.coll.docs["2026-12-11"]["complete"] is True and "CABO" in [r["symbol"] for r in res3["doc"]["rows"]]


def test_type_map_raising_is_incomplete(fx, served):
    def boom():
        raise RuntimeError(SECRET)
    db = FakeDb()
    res = N.build(date(2026, 12, 11), now=NOW, db=db, http=FakeHttp(served), key=SECRET, fetch_types=boom)
    assert res["state"] == "written" and res["doc"]["complete"] is False
    assert all(r["type"] != GC.SCAN_UNKNOWN_TYPE for r in res["doc"]["rows"])


def test_dry_writes_nothing_and_reads_nothing(fx, served):
    http = FakeHttp(served)
    res = N.build(date(2026, 12, 11), now=NOW, db=RaisingDb(), http=http, key=SECRET,
                  fetch_types=_types_fn(fx["types"]), dry=True)
    assert res["state"] == "dry" and [r["symbol"] for r in res["doc"]["rows"]] == RUNNERS_12_11
    assert len(http.calls) == 2


def test_switch_off_zero_fetches(fx, served, monkeypatch):
    http, db, ft = FakeHttp(served), FakeDb(), _types_fn(fx["types"])
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "0")
    res = N.build(date(2026, 12, 11), now=NOW, db=db, http=http, key=SECRET, fetch_types=ft)
    assert res["state"] == "off" and http.calls == [] and ft.calls == [] and db.names == []
    monkeypatch.delenv(SFR.SF_ENV_SWITCH)
    monkeypatch.setattr(SFR, "SF_ENABLED", False)
    assert N.build(date(2026, 12, 11), db=db, http=http, key=SECRET, fetch_types=ft)["state"] == "off"
    assert http.calls == []


def test_read_fault_and_no_db_fetch_nothing(fx, served, monkeypatch):
    http = FakeHttp(served)
    res = N.build(date(2026, 12, 11), db=FakeDb(FakeColl(raise_read=True)), http=http, key=SECRET,
                  fetch_types=_types_fn(fx["types"]))
    assert res["state"] == "read_fault" and http.calls == []
    monkeypatch.setattr(N, "_db", lambda db=None: None)
    assert N.build(date(2026, 12, 11), http=http, key=SECRET)["state"] == "no_db" and http.calls == []


def test_write_failure_reported(fx, served):
    res = N.build(date(2026, 12, 11), now=NOW, db=FakeDb(FakeColl(raise_write=True)), http=FakeHttp(served),
                  key=SECRET, fetch_types=_types_fn(fx["types"]))
    assert res["state"] == "write_failed"


# ── day_for ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _et(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=KL.ET)


@pytest.mark.parametrize("now, want", [
    (_et(2026, 12, 11, 21, 10), date(2026, 12, 11)),                      # Fri 21:10 → Fri
    (_et(2026, 12, 14, 4, 2), date(2026, 12, 11)),                        # Mon 04:02 → Fri
    (_et(2026, 12, 10, 19, 59), date(2026, 12, 9)),                       # Thu 19:59 → Wed
    (_et(2026, 12, 10, 20, 0), date(2026, 12, 10)),                       # Thu 20:00 → Thu
    (_et(2026, 11, 27, 4, 2), date(2026, 11, 25)),                        # day after Thanksgiving → Wed
    (_et(2026, 11, 26, 21, 10), date(2026, 11, 25)),                      # the holiday itself, evening → Wed
    (_et(2026, 12, 13, 21, 10), date(2026, 12, 11)),                      # Sunday → Fri
    (datetime(2026, 12, 12, 2, 10), date(2026, 12, 11)),                  # naive = UTC (Fri 21:10 ET)
])
def test_day_for(now, want):
    assert N.day_for(now) == want


# ── list_for ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_list_for_three_answers():
    assert N.list_for(date(2026, 12, 11), db=FakeDb()) == (True, None)
    assert N.list_for(date(2026, 12, 11), db=FakeDb(FakeColl(raise_read=True))) == (False, None)
    doc = {"_id": "2026-12-11", "complete": True}
    assert N.list_for(date(2026, 12, 11), db=FakeDb(FakeColl({"2026-12-11": doc}))) == (True, doc)


# ── main ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_main_day_without_dry_run_refuses(monkeypatch):
    def nope(*a, **k):
        raise AssertionError("no build")
    monkeypatch.setattr(N, "build", nope)
    assert N.main(["--day", "2026-12-11"]) == 2


def test_main_switch_off_no_build(monkeypatch):
    def nope(*a, **k):
        raise AssertionError("no build")
    monkeypatch.setattr(N, "build", nope)
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "0")
    assert N.main([]) == 0 and N.main(["--dry-run"]) == 0


def test_main_dry_day_and_cron(monkeypatch, capsys):
    seen = []

    def fake(day1, *, dry=False, **k):
        seen.append((day1, dry))
        return {"state": "dry" if dry else "fetch_failed", "doc": {"rows": [{"symbol": "YSXT", "run_pct": 347.3}],
                                                                   "complete": True, "counts": {}}, "fetches": 3}
    monkeypatch.setattr(N, "build", fake)
    assert N.main(["--dry-run", "--day", "2026-12-11"]) == 0
    assert seen[-1] == (date(2026, 12, 11), True) and "YSXT" in capsys.readouterr().out
    assert N.main(["--dry-run", "--day", "12/11"]) == 2
    monkeypatch.setattr(N, "day_for", lambda now=None: date(2026, 12, 10))
    assert N.main([]) == 1 and seen[-1] == (date(2026, 12, 10), False)


# ── source guards ───────────────────────────────────────────────────────────────────────────────────────────────
SRC = Path(N.__file__).read_text()


def test_source_imports_no_push_trading_or_gg_reads():
    mods = set()
    for node in ast.walk(ast.parse(SRC)):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
            mods |= {f"{node.module}.{a.name}" for a in node.names}
    bad = ("push", "trading", "notifications", "alerts", "runseat", "autopilot", "broker", "alpaca", "qulla",
           "gajjala.store", "gajjala.tab", "gajjala_watch.payload", "scripts")
    for m in mods:
        assert not any(b in m.split(".") or m.endswith(b) for b in bad), m


def test_source_reads_no_gg_doc_and_says_no_bounce():
    for word in ("gajjala_scan", "gajjala_reads", "read_day", "ran_of", "runseat", "send_to", "bounce", "Bounce"):
        assert word not in SRC, word
    for line in SRC.splitlines():
        if "log." in line and "warning" in line:
            assert "exc)" not in line.replace("type(exc)", ""), line          # exception text never logged
