"""🎓 Stock Fessor — facts.py (SPEC stockfessor rev 5 §3.4 `facts.py`, WP-3 sf-pass, 2026-12-13).

The day-1 facts read ONCE per (session, SYM): a split check over (day 1, day 2], the closed daily frame → setup.day1_from
(no day-1 minute load at all — rev 5: the held / day-1 numbers are the NIGHTLY bar's), the float (display only) and SPY
(display only — S8 shown, never a gate). Every reader is injected and counted; nothing touches the network or Mongo.
NEGATIVES marked NEG.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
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


# ── float_for ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_float_for_shares_only_and_fault_soft():
    sec = Counter(ret={"YSXT": {"shares": 9412574.0, "text": "Float 9.4M"}, "CABO": {"shares": None}})
    got = F.float_for(["YSXT", "CABO", "AXG"], D2, NOW, section=sec)
    assert got == {"YSXT": 9412574.0, "CABO": None, "AXG": None}
    assert len(sec.calls) == 1
    assert F.float_for(["YSXT"], D2, NOW, section=Counter(raises=RuntimeError("x"))) == {"YSXT": None}   # NEG
    empty = Counter(ret={})
    assert F.float_for([], D2, NOW, section=empty) == {} and empty.calls == []    # NEG: no names → no read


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
