"""🎓 Stock Fessor — facts.py (SPEC stockfessor rev 5 §3.4 `facts.py`, WP-3 sf-pass, 2026-12-13).

The day-1 facts read ONCE per (session, SYM): a split check over (day 1, day 2], the closed daily frame → setup.day1_from
(no day-1 minute load at all — rev 5: the held / day-1 numbers are the NIGHTLY bar's), the float (since 2026-12-14 the float filter's STRICT input — a fault raises) and SPY
(display only — S8 shown, never a gate). Every reader is injected and counted; nothing touches the network or Mongo.
NEGATIVES marked NEG.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.stockfessor import facts as F
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup

ET = ZoneInfo("America/New_York")
FIX = Path(__file__).parent / "fixtures" / "stockfessor"
D1, D2 = date(2026, 12, 10), date(2026, 12, 11)
NOW = datetime(2026, 12, 11, 9, 40, tzinfo=ET)
SECRET = "SECRETKEY123"


def _cohort(day: str) -> list:
    return json.loads((FIX / "cohort_rows_2026_12_10_11.json").read_text())["days"][day]


def _row(sym: str, day: str = "2026-12-10") -> dict:
    return next(r for r in _cohort(day) if r["symbol"] == sym)


def _daily() -> pd.DataFrame:
    rows = json.loads((FIX / "ysxt_2026_12_10_daily.json").read_text())["rows"]
    df = pd.DataFrame(rows)
    df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("date")))
    return df


class Counter:
    def __init__(self, ret=None, raises=None):
        self.calls, self.ret, self.raises = [], ret, raises

    def __call__(self, *a, **k):
        self.calls.append((a, k))
        if self.raises is not None:
            raise self.raises
        return self.ret() if callable(self.ret) else self.ret


# ── splits_since ────────────────────────────────────────────────────────────────────────────────────────────────
def test_splits_window_is_day1_exclusive_day2_inclusive():
    f = Counter(ret=[{"execution_date": "2026-12-11", "split_from": 10, "split_to": 1},
                     {"execution_date": "2026-12-15", "split_from": 1, "split_to": 2}])
    got = F.splits_since("ysxt", D1, D2, fetch=f)
    assert f.calls == [(("YSXT", "2026-12-11"), {})]                              # ONE fetch, since = day 1 + 1
    assert got["split"] is True and [r["execution_date"] for r in got["rows"]] == ["2026-12-11"]
    none = F.splits_since("YSXT", D1, D2, fetch=Counter(ret=[{"execution_date": "2026-12-16"}]))
    assert none["split"] is False and none["rows"] == []                          # NEG: after day 2 is not ours
    assert F.splits_since("YSXT", D1, D2, fetch=Counter(ret=[]))["split"] is False


def test_split_fault_none_and_no_exception_text_logged(caplog):
    caplog.set_level(logging.DEBUG)
    f = Counter(raises=RuntimeError(f"splits HTTP 500 https://api.massive.com/v3?apiKey={SECRET}"))
    assert F.splits_since("YSXT", D1, D2, fetch=f) is None                        # NEG: a fault is never "no split"
    assert SECRET not in caplog.text and "apiKey" not in caplog.text and "http" not in caplog.text
    assert "RuntimeError" in caplog.text


# ── facts_for ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_facts_for_ysxt_reads_the_daily_frame_once():
    daily = Counter(ret=_daily)
    d1, why = F.facts_for("YSXT", D2, NOW, _row("YSXT"), daily=daily)
    assert why is None and isinstance(d1, setup.Day1)
    assert len(daily.calls) == 1
    (a, k), = daily.calls
    assert a == ("YSXT",) and k == {"now": NOW, "period": "2y", "use_cache": False}
    assert abs(d1.pdh - 4.60) < 1e-9 and abs(d1.c - 3.34) < 1e-9


def test_facts_for_bars_disagree():
    df = _daily()
    df.loc[df.index[-1], "high"] = 4.10                                           # the rev-4 FISN-style tile gap
    d1, why = F.facts_for("YSXT", D2, NOW, _row("YSXT"), daily=Counter(ret=lambda: df))
    assert d1 is None and why == "bars_disagree"                                  # NEG


def test_facts_for_no_daily_on_none_or_raise(caplog):
    caplog.set_level(logging.DEBUG)
    assert F.facts_for("YSXT", D2, NOW, _row("YSXT"), daily=Counter(ret=None)) == (None, "no_daily")    # NEG
    boom = Counter(raises=RuntimeError(f"apiKey={SECRET}"))
    assert F.facts_for("YSXT", D2, NOW, _row("YSXT"), daily=boom) == (None, "no_daily")                # NEG
    assert SECRET not in caplog.text


def test_facts_for_as_of_when_day1_missing():
    df = _daily().iloc[:-1]                                                       # last row is 12-09, not day 1
    d1, why = F.facts_for("YSXT", D2, NOW, _row("YSXT"), daily=Counter(ret=lambda: df))
    assert d1 is None and why == "as_of"                                         # NEG: never a Day1


def test_facts_source_never_loads_minutes_of_day1():
    src = Path(F.__file__).read_text(encoding="utf-8")
    body = src.split("def facts_for", 1)[1].split("\ndef ", 1)[0]
    assert "load_intraday" not in body and "minutes" not in body                  # NEG


# ── float_for — the float filter's STRICT input (2026-12-14, sf_float WP-A test 16) ────────────────────────────────
def _no_stale(block, now):
    return False


def _yf_block(fl, so, status, age_days, now):
    """A block built the way float_read.blocks builds a CACHE read: FR.served(tab._float_chip(CX._yf_read(row, status,
    now)), "cache", now) — the row's `as_of` (epoch s) `age_days` before `now`."""
    from chart_maps.gajjala import context as CX
    from chart_maps.gajjala import tab
    from chart_maps.gajjala_watch import float_read as FR
    row = {"float_shares": fl, "shares_outstanding": so, "as_of": (now - timedelta(days=age_days)).timestamp()}
    return FR.served(tab._float_chip(CX._yf_read(row, status, now)), "cache", now)


def test_float_for_answer_shape_every_name_a_key():
    rd = Counter(ret={"YSXT": {"shares": 9412574.0, "src": "float", "suspect": False},
                      "APUS": {"shares": 2197626, "src": "shares_out_yf", "suspect": False},
                      "CABO": {"shares": None, "src": None}, "ZERO": {"shares": 0, "src": "float"},
                      "NEGV": {"shares": -5, "src": "float"}, "LIST": [1, 2]})
    got = F.float_for(["YSXT", "apus", "CABO", "ZERO", "NEGV", "LIST", "AXG"], D2, NOW, blocks=rd, stale=_no_stale)
    assert got == {"YSXT": {"shares": 9412574, "src": "float"}, "APUS": {"shares": 2197626, "src": "shares_out_yf"},
                   "CABO": None, "ZERO": None, "NEGV": None, "LIST": None, "AXG": None}   # NEG: ≤ 0 / missing / non-dict
    assert isinstance(got["YSXT"]["shares"], int)
    assert len(rd.calls) == 1 and rd.calls[0][0][0] == ["YSXT", "APUS", "CABO", "ZERO", "NEGV", "LIST", "AXG"]


def test_float_for_no_names_no_read():
    empty = Counter(ret={})
    assert F.float_for([], D2, NOW, blocks=empty) == {} and empty.calls == []     # NEG: no names → no read
    assert F.float_for(None, D2, NOW, blocks=empty) == {} and empty.calls == []


def test_float_for_fault_raises_type_name_only(caplog):
    caplog.set_level(logging.DEBUG)
    boom = Counter(raises=RuntimeError(f"https://query2.finance.yahoo.com?apiKey={SECRET}"))
    with pytest.raises(RuntimeError):
        F.float_for(["YSXT"], D2, NOW, blocks=boom)                               # NEG: never swallowed into None
    assert "RuntimeError" in caplog.text
    assert SECRET not in caplog.text and "apiKey" not in caplog.text and "yahoo" not in caplog.text
    with pytest.raises(TypeError):
        F.float_for(["YSXT"], D2, NOW, blocks=Counter(ret=None), stale=_no_stale)  # NEG: a non-dict answer
    with pytest.raises(TypeError):
        F.float_for(["YSXT"], D2, NOW, blocks=Counter(ret=[("YSXT", 1)]), stale=_no_stale)
    bad_stale = Counter(raises=ValueError("x"))
    with pytest.raises(ValueError):                                               # NEG: a raising `stale` RAISES
        F.float_for(["YSXT"], D2, NOW, blocks=Counter(ret={"YSXT": {"shares": 9e6, "src": "float"}}), stale=bad_stale)


def test_float_for_suspect_follows_the_house_policy(monkeypatch):
    from chart_maps.gajjala import constants as GC
    blk = {"YSXT": {"shares": 30_000_000, "src": "float", "suspect": "float_exceeds_shares"}}
    assert GC.FLOAT_SUSPECT_POLICY == "ineligible"
    assert F.float_for(["YSXT"], D2, NOW, blocks=Counter(ret=blk), stale=_no_stale) == {"YSXT": None}   # NEG
    monkeypatch.setattr(GC, "FLOAT_SUSPECT_POLICY", "shares_out")
    assert F.float_for(["YSXT"], D2, NOW, blocks=Counter(ret=blk), stale=_no_stale) == \
        {"YSXT": {"shares": 30_000_000, "src": "float"}}


def test_float_for_stale_served_row_is_unknown_C5():
    now = datetime(2026, 12, 14, 9, 0, tzinfo=ET)
    old = _yf_block(45_000_000, 60_000_000, "stale_served", 9, now)
    assert old["src"] == "float" and old["shares"] == 45_000_000                  # the raw block reads a figure …
    assert F.float_for(["ZSQR"], D2, now, blocks=Counter(ret={"ZSQR": old})) == {"ZSQR": None}   # NEG … the default `stale` says unknown
    fresh = _yf_block(45_000_000, 60_000_000, "cached", 2, now)
    assert F.float_for(["ZSQR"], D2, now, blocks=Counter(ret={"ZSQR": fresh})) == \
        {"ZSQR": {"shares": 45_000_000, "src": "float"}}
    naive = now.astimezone(timezone.utc).replace(tzinfo=None)
    with pytest.raises(TypeError):                                                # NEG: a naive now RAISES, never "not stale"
        F.float_for(["ZSQR"], D2, naive, blocks=Counter(ret={"ZSQR": fresh}))


def test_float_for_src_passes_through_unjudged_C3():
    from chart_maps.gajjala_watch import float_read as FR
    now = datetime(2026, 12, 14, 9, 0, tzinfo=ET)
    fl_row = _yf_block(9_412_574, 26_705_175, "cached", 1, now)
    so_row = _yf_block(None, 26_705_175, "cached", 1, now)
    got = F.float_for(["A", "B"], D2, now, blocks=Counter(ret={"A": fl_row, "B": so_row}))
    assert got == {"A": {"shares": 9_412_574, "src": "float"}, "B": {"shares": 26_705_175, "src": "shares_out_yf"}}
    assert F.FLOAT_SRC == "float" and F.FLOAT_SRC in FR.FLOAT_SOURCE_WORDS


def test_float_for_default_reader_is_the_strict_blocks(monkeypatch):
    from chart_maps.gajjala_watch import float_read as FR
    seen = []

    def fake_blocks(names, session, now, tags_by=None, *, st, lookup):
        seen.append((list(names), tags_by, st, lookup))
        return {}
    st, lk = object(), object()
    monkeypatch.setattr(FR, "blocks", fake_blocks)
    monkeypatch.setattr(FR, "_store", lambda: st)
    monkeypatch.setattr(FR, "_status_lookup", lambda: lk)
    assert F.float_for(["ysxt"], D2, NOW) == {"YSXT": None}
    assert seen == [(["YSXT"], None, st, lk)]


def test_float_for_default_reader_raises_where_section_would_not(monkeypatch):
    from chart_maps.gajjala_watch import float_read as FR

    class NoHandle:
        @staticmethod
        def coll(_name):
            return None
    monkeypatch.setattr(FR, "_store", lambda: NoHandle())
    monkeypatch.setattr(FR, "_status_lookup", lambda: (lambda *a, **k: (None, "miss")))
    assert FR.section(["YSXT"], D2, NOW) == {}                                    # the fail-soft wrapper answers {}
    with pytest.raises(LookupError):
        F.float_for(["YSXT"], D2, NOW)                                            # NEG: the filter's reader RAISES


def test_facts_source_never_calls_section():
    src = Path(F.__file__).read_text(encoding="utf-8")
    assert ".section(" not in src and "float_read.section" not in src            # NEG
    assert "blocks(" in src and "is_stale(" in src
    for bad in ("20_000_000", "20000000", '"20M"'):
        assert bad not in src, bad                                                # NEG: the cap is SFR.SF_FLOAT_MAX by name


# ── spx_for ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _spy_daily():
    idx = pd.DatetimeIndex(["2026-12-09", "2026-12-10"])
    return pd.DataFrame({"open": [600.0, 601.0], "high": [602.0, 603.0], "low": [599.0, 600.0],
                         "close": [601.0, 602.0], "volume": [1.0, 1.0]}, index=idx)


def _spy_minutes():
    idx = pd.DatetimeIndex([datetime(2026, 12, 11, 14, 30), datetime(2026, 12, 11, 14, 31)])
    return pd.DataFrame({"open": [600.0, 599.0], "high": [600.5, 599.5], "low": [599.0, 598.0],
                         "close": [599.2, 598.5], "volume": [1.0, 1.0]}, index=idx)


def test_spx_for_one_daily_one_minute_read_of_spy():
    daily, minutes = Counter(ret=_spy_daily), Counter(ret=_spy_minutes)
    got = F.spx_for(D2, NOW, minutes=minutes, daily=daily)
    assert got["prev_close"] == 602.0 and len(got["bars1"]) == 2
    assert daily.calls[0][0] == (SFR.SF_SPX_SYMBOL,) and len(daily.calls) == 1
    assert minutes.calls == [((SFR.SF_SPX_SYMBOL, D2), {"include_premarket": False})]
    assert all(a[1] == D2 for a, _k in minutes.calls)                             # NEG: never day 1


def test_spx_for_faults_none(caplog):
    caplog.set_level(logging.DEBUG)
    assert F.spx_for(D2, NOW, minutes=Counter(ret=_spy_minutes), daily=Counter(ret=None)) is None       # NEG
    boom = Counter(raises=RuntimeError(f"apiKey={SECRET}"))
    assert F.spx_for(D2, NOW, minutes=boom, daily=Counter(ret=_spy_daily)) is None                      # NEG
    assert SECRET not in caplog.text


def test_facts_source_guard():
    src = Path(F.__file__).read_text(encoding="utf-8")
    for bad in ("import push", "from push", "notifications", "from trading", "import trading", "gajjala_scan", "gajjala_reads", "read_day",
                "ran_of", "runseat", "chart_maps.gajjala.alerts"):
        assert bad not in src, bad                                                # NEG
