"""WP be-earnings (spec §3.5, 2026-12-20): keep EVERY past report of the same
yfinance frame as an additive `reports` list.

- `_fetch_next` builds `reports` (newest first) with the ONE builder behind
  `last_report`, so `reports[0] == last_report`. A NaN Reported EPS row is not
  a report; the `Ticker.calendar` fallback carries no `reports` key.
- `merge_reports` is pure: union by date, the newer fetch wins a date, `last`
  added when its date is absent. A past fact is never erased by a fetch that
  did not see it.
- `reports_map` = the stored list, else `[last_report]`, absent with neither,
  `{}` on a read failure or with no Mongo. `last_report_map` is unchanged.
No network, fake Mongo.
"""
import math
import os
import sys
import time

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sepa import earnings_watch as ew  # noqa: E402

NY = "America/New_York"


class FakeColl:
    """House pattern (tests/test_earnings_watch_merge.py)."""

    def __init__(self, docs=None):
        self.docs = {d["_id"]: d for d in (docs or [])}

    def find(self, q=None, *a, **k):
        q = q or {}
        for d in self.docs.values():
            if "_id" in q and isinstance(q["_id"], dict):
                if d["_id"] not in q["_id"].get("$in", []):
                    continue
            yield dict(d)

    def find_one(self, q):
        d = self.docs.get(q.get("_id"))
        return dict(d) if d else None

    def replace_one(self, q, doc, upsert=False):
        self.docs[q["_id"]] = dict(doc)


class FakeTicker:
    def __init__(self, df=None, calendar=None, raise_dates=False):
        self._df = df
        self.calendar = calendar
        self._raise = raise_dates

    def get_earnings_dates(self, limit=8):
        if self._raise:
            raise RuntimeError("yahoo down")
        return self._df


def _frame(rows):
    """rows: [(ts_str, eps_est, reported, surprise)] — the yfinance layout."""
    idx = pd.DatetimeIndex([pd.Timestamp(r[0], tz=NY) for r in rows],
                           name="Earnings Date")
    return pd.DataFrame({"EPS Estimate": [r[1] for r in rows],
                         "Reported EPS": [r[2] for r in rows],
                         "Surprise(%)": [r[3] for r in rows]}, index=idx)


class _Today:
    def __init__(self, iso):
        self.iso = iso

    def date(self):
        from datetime import date
        return date.fromisoformat(self.iso)


@pytest.fixture
def wire(monkeypatch):
    def _wire(ticker, today="2026-12-20"):
        monkeypatch.setattr(ew.symbols, "yf_ticker", lambda s: ticker)
        monkeypatch.setattr(ew, "_today_et", lambda: _Today(today))
    return _wire


@pytest.fixture
def coll(monkeypatch):
    def _coll(docs):
        c = FakeColl(docs)
        monkeypatch.setattr(ew, "_coll", lambda: c)
        return c
    return _coll


# A frame like MU's: one future row (no Reported EPS yet) + past rows,
# deliberately NOT in date order, one past row with a NaN Reported EPS.
ROWS = [
    ("2027-03-18 16:05", 2.10, math.nan, math.nan),     # future
    ("2026-06-25 16:05", 1.60, 1.91, 19.4),             # past, AMC
    ("2026-09-23 16:05", 1.80, 2.05, 13.9),             # newest past, AMC
    ("2026-03-20 07:30", 1.20, math.nan, math.nan),     # past, NaN EPS
    ("2025-12-18 12:00", 1.00, 1.10, 10.0),             # past, mid-day
]


# ------------------------------------------------------------ _fetch_next

def test_fetch_reports_newest_first_and_head_is_last_report(wire):
    wire(FakeTicker(_frame(ROWS)))
    out = ew._fetch_next("MU")
    reps = out["reports"]
    assert [r["date"] for r in reps] == ["2026-09-23", "2026-06-25", "2025-12-18"]
    assert reps[0] == out["last_report"]
    assert all(tuple(r) == ew.REPORT_KEYS for r in reps)
    assert reps[0] == {"date": "2026-09-23", "when": "AMC", "eps_actual": 2.05,
                       "eps_estimate": 1.80, "surprise_pct": 13.9}
    assert reps[2]["when"] is None
    # the forward fields are untouched
    assert out["next_date"] == "2027-03-18"
    assert out["eps_estimate"] == 2.10


def test_NEG_a_NaN_reported_eps_row_is_not_a_report(wire):
    wire(FakeTicker(_frame(ROWS)))
    out = ew._fetch_next("MU")
    assert "2026-03-20" not in [r["date"] for r in out["reports"]]
    assert len(out["reports"]) == 3


def test_NEG_only_NaN_past_rows_mean_no_reports_and_no_last_report(wire):
    wire(FakeTicker(_frame([("2027-03-18 16:05", 2.1, math.nan, math.nan),
                            ("2026-09-23 16:05", 1.8, math.nan, math.nan)])))
    out = ew._fetch_next("MU")
    assert out["reports"] == []
    assert out["last_report"] is None


def test_NEG_the_calendar_fallback_has_no_reports_key(wire):
    from datetime import date
    wire(FakeTicker(df=None, calendar={"Earnings Date": [date(2027, 1, 28)]}))
    out = ew._fetch_next("NTSK")
    assert out == {"next_date": "2027-01-28", "when": None,
                   "eps_estimate": None, "last_report": None}
    assert "reports" not in out
    wire(FakeTicker(calendar={"Earnings Date": [date(2027, 1, 28)]},
                    raise_dates=True))
    assert "reports" not in ew._fetch_next("NTSK")


def test_NEG_a_failed_fetch_is_None(wire):
    wire(FakeTicker(df=None, calendar=None, raise_dates=True))
    assert ew._fetch_next("ZZZZ") is None


# ---------------------------------------------------------- merge_reports

A = {"date": "2026-09-23", "eps_actual": 2.05}
B = {"date": "2026-06-25", "eps_actual": 1.91}
C = {"date": "2025-12-18", "eps_actual": 1.10}


def test_merge_unions_and_never_drops_an_older_date():
    out = ew.merge_reports([B, C], [A, B], A)
    assert [r["date"] for r in out] == ["2026-09-23", "2026-06-25", "2025-12-18"]


def test_merge_newer_fetch_wins_a_date():
    revised = {"date": "2026-06-25", "eps_actual": 1.95}
    out = ew.merge_reports([B], [revised], None)
    assert out == [revised]


def test_merge_adds_last_only_when_its_date_is_absent():
    other = {"date": "2026-09-23", "eps_actual": 9.99}
    assert ew.merge_reports([A], None, other) == [A]
    assert ew.merge_reports(None, None, C) == [C]
    assert ew.merge_reports([A], [], C) == [A, C]


def test_NEG_merge_of_nothing_is_empty_and_is_pure():
    assert ew.merge_reports(None, None, None) == []
    assert ew.merge_reports([], [], {}) == []
    assert ew.merge_reports("junk", [None, {"eps_actual": 1}, 3], {"date": None}) == []
    prev, new = [B, C], [A]
    ew.merge_reports(prev, new, A)
    assert prev == [B, C] and new == [A]


# ----------------------------------------------------- refresh(merge=...)

def _wire_fetch(monkeypatch, coll_fn, docs, res):
    c = coll_fn(docs)
    monkeypatch.setattr(ew, "_fetch_next", lambda s: res() if callable(res) else res)
    return c


FALLBACK = {"next_date": "2027-01-28", "when": None,
            "eps_estimate": None, "last_report": None}


def test_merge_true_stores_the_union(monkeypatch, coll):
    c = _wire_fetch(monkeypatch, coll,
                    [{"_id": "MU", "fetched_at": 1, "last_report": dict(B),
                      "reports": [dict(B), dict(C)]}],
                    lambda: {"next_date": None, "when": None, "eps_estimate": None,
                             "last_report": dict(A), "reports": [dict(A), dict(B)]})
    ew.refresh(symbols=["MU"], max_workers=1, force=True, merge=True)
    d = c.docs["MU"]
    assert [r["date"] for r in d["reports"]] == ["2026-09-23", "2026-06-25", "2025-12-18"]
    assert d["last_report"] == A
    assert d["reports"][0] == d["last_report"]


@pytest.mark.parametrize("res", [None, FALLBACK])
def test_NEG_a_failed_fetch_or_the_fallback_keeps_the_stored_reports(monkeypatch, coll, res):
    c = _wire_fetch(monkeypatch, coll,
                    [{"_id": "MU", "fetched_at": 1, "last_report": dict(A),
                      "reports": [dict(A), dict(B), dict(C)]}],
                    (lambda: dict(res)) if res else None)
    ew.refresh(symbols=["MU"], max_workers=1, force=True, merge=True)
    d = c.docs["MU"]
    assert d["reports"] == [A, B, C]
    assert d["last_report"] == A
    assert d["fetched_at"] > int(time.time()) - 60


def test_merge_true_seeds_the_list_from_a_stored_last_report(monkeypatch, coll):
    """A doc written before 2026-12-20 has `last_report` and no `reports`."""
    c = _wire_fetch(monkeypatch, coll,
                    [{"_id": "MU", "fetched_at": 1, "last_report": dict(B)}], None)
    ew.refresh(symbols=["MU"], max_workers=1, force=True, merge=True)
    assert c.docs["MU"]["reports"] == [B]


def test_NEG_merge_true_writes_no_empty_reports_key(monkeypatch, coll):
    c = _wire_fetch(monkeypatch, coll, [], lambda: {
        "next_date": "2027-01-28", "when": "AMC", "eps_estimate": 0.5,
        "last_report": None, "reports": []})
    ew.refresh(symbols=["ZZZZ"], max_workers=1, force=True, merge=True)
    assert "reports" not in c.docs["ZZZZ"]
    c = _wire_fetch(monkeypatch, coll, [], None)
    ew.refresh(symbols=["ZZZZ"], max_workers=1, force=True, merge=True)
    assert "reports" not in c.docs["ZZZZ"]


def test_merge_false_replaces_with_what_the_fetch_returned(monkeypatch, coll):
    stored = [{"_id": "MU", "fetched_at": 1, "last_report": dict(A),
               "reports": [dict(A), dict(B), dict(C)]}]
    c = _wire_fetch(monkeypatch, coll, stored, lambda: {
        "next_date": None, "when": None, "eps_estimate": None,
        "last_report": dict(A), "reports": [dict(A)]})
    ew.refresh(symbols=["MU"], max_workers=1, force=True, merge=False)
    assert c.docs["MU"]["reports"] == [A]
    for res in (None, FALLBACK):
        c = _wire_fetch(monkeypatch, coll, stored,
                        (lambda r=res: dict(r)) if res else None)
        ew.refresh(symbols=["MU"], max_workers=1, force=True, merge=False)
        assert "reports" not in c.docs["MU"]
        assert c.docs["MU"]["last_report"] is None


# ------------------------------------------------------------ reports_map

FULL_A = {"date": "2026-09-23", "when": "AMC", "eps_actual": 2.05,
          "eps_estimate": 1.80, "surprise_pct": 13.9}
FULL_B = {"date": "2026-06-25", "when": "AMC", "eps_actual": 1.91,
          "eps_estimate": 1.60, "surprise_pct": 19.4}


def test_reports_map_returns_the_stored_list_raw(coll):
    coll([{"_id": "MU", "fetched_at": 5, "last_report": dict(FULL_A),
           "reports": [dict(FULL_A, extra="x"), dict(FULL_B)]}])
    m = ew.reports_map(["mu", "MU"])
    assert m == {"MU": [FULL_A, FULL_B]}
    assert m["MU"][0]["surprise_pct"] == 13.9


def test_reports_map_falls_back_to_last_report(coll):
    coll([{"_id": "NTSK", "last_report": {"date": "2026-11-12", "eps_actual": 0.3}}])
    m = ew.reports_map(["NTSK"])
    assert m == {"NTSK": [{"date": "2026-11-12", "when": None, "eps_actual": 0.3,
                           "eps_estimate": None, "surprise_pct": None}]}


def test_NEG_reports_map_omits_a_name_with_neither(coll):
    coll([{"_id": "AAA", "last_report": None},
          {"_id": "BBB", "last_report": None, "reports": []},
          {"_id": "CCC", "last_report": dict(FULL_B)}])
    m = ew.reports_map(["AAA", "BBB", "CCC", "ZZZ"])
    assert set(m) == {"CCC"}


def test_NEG_reports_map_no_mongo_no_symbols_read_failure(monkeypatch, coll):
    monkeypatch.setattr(ew, "_coll", lambda: None)
    assert ew.reports_map(["MU"]) == {}
    coll([{"_id": "MU", "last_report": dict(FULL_A)}])
    assert ew.reports_map([]) == {}
    assert ew.reports_map(None) == {}

    class Boom:
        def find(self, *a, **k):
            raise RuntimeError("mongo down")

    monkeypatch.setattr(ew, "_coll", lambda: Boom())
    assert ew.reports_map(["MU"]) == {}


def test_last_report_map_output_is_unchanged_by_a_stored_reports_list(coll):
    coll([{"_id": "MU", "fetched_at": 7, "last_report": dict(FULL_A),
           "reports": [dict(FULL_A), dict(FULL_B)]}])
    assert ew.last_report_map(["MU"]) == {"MU": dict(FULL_A, fetched_at=7)}
