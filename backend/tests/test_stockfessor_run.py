"""🎓 Stock Fessor — the 5-minute day-2 pass (SPEC stockfessor rev 5 §3.1 / §3.4 `run.py` / §3.5 ring / §4 WP-3,
2026-12-13). SHADOW ONLY — nothing rings a phone.

Ajay 2026-12-13: "Can you build this guys setup please.. call it stock fessor" · HIS Q1 "Own nightly list" (the pass reads
OUR list through the injected Deps.list_for, never a GG cohort doc) · Q12 default: its own crontab line (no GG hook).
Hermetic: an in-memory fake Mongo that refuses any foreign collection; every reader is a counting fake handed through
`run.Deps`; WP-1's real YSXT fixtures (the 12-10 nightly rows, the closed daily frame, the 12-11 1-minute day) drive the
end-to-end case. NEGATIVES marked NEG.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.gajjala import store as ST
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import run as R
from chart_maps.stockfessor import setup
from chart_maps.stockfessor import store as S
from supply_demand import key_levels as KL
from tests.test_stockfessor_store import FakeDB

ET = ZoneInfo("America/New_York")
FIX = Path(__file__).parent / "fixtures" / "stockfessor"
D1, D2 = date(2026, 12, 10), date(2026, 12, 11)          # YSXT's day 1 (Thu) → day 2 (Fri)
MON = date(2026, 12, 14)                                 # day 2 of the 12-11 runners
SECRET = "SECRETKEY123"
RUN_SRC = Path(R.__file__).read_text(encoding="utf-8")


def et(h, m, day=D2) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, tzinfo=ET)


class Refused(BaseException):
    """BaseException ON PURPOSE: no `except Exception` in the pass can swallow it."""


@pytest.fixture(autouse=True)
def _switch_on(monkeypatch):
    monkeypatch.delenv(SFR.SF_ENV_SWITCH, raising=False)
    monkeypatch.setattr(SFR, "SF_ENABLED", True)


# ── fixtures ────────────────────────────────────────────────────────────────────────────────────────────────────
def _rows(day: str) -> list:
    return json.loads((FIX / "cohort_rows_2026_12_10_11.json").read_text())["days"][day]


def _ysxt_daily() -> pd.DataFrame:
    rows = json.loads((FIX / "ysxt_2026_12_10_daily.json").read_text())["rows"]
    df = pd.DataFrame(rows)
    df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("date")))
    return df


def _ysxt_minutes() -> pd.DataFrame:
    bars = json.loads((FIX / "ysxt_2026_12_11_bars1.json").read_text())["bars"]
    df = pd.DataFrame(bars)
    df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("ts_utc")))
    return df[df["session"].isin(["premarket", "rth"])]


def _synth_daily(row: dict, day1: date, n: int = 260) -> pd.DataFrame:
    """A closed daily frame that AGREES with a nightly row: n market days ending on day 1 (flat at the prior close),
    the last bar = the row's o / h / l / c."""
    days = [day1]
    while len(days) < n:
        days.append(KL.prev_market_day(days[-1]))
    days.reverse()
    p = float(row["prev_close"])
    o = [p] * (n - 1) + [row["o"]]
    h = [p] * (n - 1) + [row["h"]]
    lo = [p] * (n - 1) + [row["l"]]
    c = [p] * (n - 1) + [row["c"]]
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "volume": [1e6] * n},
                        index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]))


class Calls:
    """Counting readers for run.Deps. `minutes` / `daily` refuse day 1 of the cohort (no day-1 minute load ever)."""

    def __init__(self, rows, *, day1=D1, list_ok=True, list_doc="auto", split=None, split_raises=None,
                 daily_override=None, minutes_raise=None, spy=True, floats=None, float_raises=None):
        self.rows, self.day1 = rows, day1
        self.list_ok = list_ok
        self.list_doc = {"complete": True, "rows": rows} if list_doc == "auto" else list_doc
        self.split, self.split_raises = split or {}, split_raises
        self.daily_override = daily_override or {}
        self.minutes_raise = minutes_raise
        self.spy = spy
        self.floats = floats or {}          # per-symbol reading: {"shares", "src"} | None | anything (the raw answer)
        self.float_raises = float_raises
        self.float_answer = "auto"          # the WHOLE answer when not "auto" (a non-dict → a batch fault)
        self.float_names: list = []         # the `names` of every float_for call
        self.n = {"list_for": 0, "build_list": 0, "split": 0, "daily": 0, "minutes": 0, "float": 0, "spy_daily": 0,
                  "spy_minutes": 0}
        self.minute_calls: list = []
        self.daily_calls: list = []
        self.split_calls: list = []
        self.build_kw: list = []
        self.t = 0.0

    def deps(self, **kw) -> R.Deps:
        d = R.Deps(clock=lambda: self.t, list_for=self.list_for, build_list=self.build_list, types=self.types,
                   split_fetch=self.split_fetch, daily=self.daily, minutes=self.minutes, float_for=self.float_for)
        for k, v in kw.items():
            setattr(d, k, v)
        return d

    def list_for(self, day1):
        self.n["list_for"] += 1
        if self.list_ok is None:
            raise RuntimeError("list read boom")
        return (True, self.list_doc) if self.list_ok else (False, None)

    def build_list(self, day1, dry=True, **kw):
        self.n["build_list"] += 1
        self.build_kw.append(dict(kw, dry=dry, day1=day1))
        return {"complete": True, "rows": self.rows}

    @staticmethod
    def types():
        return {}, True, 0

    def split_fetch(self, sym, since_iso):
        self.n["split"] += 1
        self.split_calls.append((sym, since_iso))
        if self.split_raises is not None:
            raise self.split_raises
        return self.split.get(sym, [])

    def daily(self, sym, **kw):
        if sym == SFR.SF_SPX_SYMBOL:
            self.n["spy_daily"] += 1
            idx = pd.DatetimeIndex([pd.Timestamp(KL.prev_market_day(KL.prev_market_day(D2))), pd.Timestamp(D1),
                                    pd.Timestamp(D2), pd.Timestamp(MON)])
            return pd.DataFrame({"open": [600.0] * 4, "high": [601.0] * 4, "low": [599.0] * 4,
                                 "close": [600.0] * 4, "volume": [1.0] * 4}, index=idx)
        self.n["daily"] += 1
        self.daily_calls.append((sym, kw))
        if sym in self.daily_override:
            return self.daily_override[sym]()
        if sym == "YSXT" and self.day1 == D1:
            return _ysxt_daily()
        row = next(r for r in self.rows if r["symbol"] == sym)
        return _synth_daily(row, self.day1)

    def minutes(self, sym, day, include_premarket=True, **kw):
        if sym == SFR.SF_SPX_SYMBOL:
            self.n["spy_minutes"] += 1
            if day == self.day1:
                raise Refused("SPY day-1 minutes")
            return None
        self.n["minutes"] += 1
        self.minute_calls.append((sym, day))
        if day == self.day1 and sym in {r["symbol"] for r in self.rows}:
            raise Refused(f"day-1 minute load of {sym}")                         # NEG: never a day-1 minute load
        if self.minutes_raise is not None:
            raise self.minutes_raise
        if sym == "YSXT" and day == D2:
            return _ysxt_minutes()
        return None

    def float_for(self, names, session, now):
        """2026-12-14 shape (sf_float WP-A): {SYM: {"shares", "src"} | None}. DEFAULT: a Yahoo FLOAT figure for every
        name (YSXT's 9,412,574 — under SFR.SF_FLOAT_MAX), so the once-per-session pin keeps its meaning."""
        self.n["float"] += 1
        self.float_names.append(list(names))
        if self.float_raises is not None:
            raise self.float_raises
        if self.float_answer != "auto":
            return self.float_answer
        return {s: self.floats.get(s, {"shares": 9412574, "src": "float"}) for s in names}

    def fetches(self) -> int:
        return sum(v for k, v in self.n.items() if k not in ("list_for", "build_list"))


def _ysxt_rows():
    return [r for r in _rows("2026-12-10") if r["symbol"] == "YSXT"]


def _days(db) -> dict:
    return db[S.COLL_DAYS].docs


def _passes(db) -> list:
    return list(db[S.COLL_PASS].docs.values())


# ── the switch / the window ─────────────────────────────────────────────────────────────────────────────────────
def test_in_window():
    assert R.in_window(et(4, 0)) and R.in_window(et(10, 5)) and R.in_window(et(16, 5))
    assert not R.in_window(et(16, 6))                                             # NEG: past SF_PASS_CLOSE_ET
    assert not R.in_window(et(3, 59))                                             # NEG
    assert not R.in_window(et(10, 5, date(2026, 12, 12)))                         # NEG: Saturday
    assert not R.in_window(et(10, 5, date(2026, 12, 13)))                         # NEG: Sunday
    assert not R.in_window(et(10, 5, date(2026, 12, 25)))                         # NEG: Christmas (market holiday)


def test_switch_off_reads_nothing(monkeypatch):
    c = Calls(_ysxt_rows())
    db = FakeDB()
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "0")
    assert R.run_pass(et(10, 45), db=db, deps=c.deps()) == {"state": "off"}       # NEG
    assert c.n["list_for"] == 0 and c.fetches() == 0 and db.writes() == 0
    monkeypatch.setattr(R, "run_pass", lambda *a, **k: (_ for _ in ()).throw(Refused("read")))
    monkeypatch.setattr(R, "_run", lambda *a, **k: (_ for _ in ()).throw(Refused("read")))
    assert R.main(["--cron"]) == 0 and R.main(["--dry-run"]) == 0                 # NEG: exit 0, nothing read


def test_closed_window_reads_nothing():
    c = Calls(_ysxt_rows())
    db = FakeDB()
    assert R.run_pass(et(16, 6), db=db, deps=c.deps()) == {"state": "closed"}     # NEG
    assert c.n["list_for"] == 0 and db.writes() == 0


# ── the lease ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_busy_lease_writes_nothing():
    db = FakeDB()
    db[S.COLL_STATE].docs["lease"] = {"_id": "lease", "status": "running", "held_by": ST.LEASE_ON_DEMAND,
                                      "claimed_at": et(10, 44).astimezone(timezone.utc), "token": "other"}
    c = Calls(_ysxt_rows())
    assert R.run_pass(et(10, 45), db=db, deps=c.deps()) == {"state": "busy"}      # NEG
    assert _days(db) == {} and _passes(db) == []
    assert c.n["list_for"] == 0 and c.fetches() == 0
    assert db[S.COLL_STATE].docs["lease"]["token"] == "other"                     # never taken over


def test_lease_released_after_a_pass():
    db = FakeDB()
    c = Calls(_ysxt_rows())
    R.run_pass(et(10, 45), db=db, deps=c.deps())
    assert db[S.COLL_STATE].docs["lease"]["status"] == "done"
    assert R.run_pass(et(10, 50), db=db, deps=c.deps())["state"] == "ok"


# ── the list ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("list_ok", [False, None])
def test_list_fault_one_pass_doc_no_fetch(list_ok):
    db = FakeDB()
    c = Calls(_ysxt_rows(), list_ok=list_ok)
    out = R.run_pass(et(10, 45), db=db, deps=c.deps())
    assert out["state"] == "list_fault"                                           # NEG
    assert len(_passes(db)) == 1 and _passes(db)[0]["state"] == "list_fault"
    assert _days(db) == {} and c.fetches() == 0


@pytest.mark.parametrize("doc", [None, {"complete": False, "rows": [{"symbol": "YSXT"}]}, {"complete": True}])
def test_no_list_one_pass_doc_no_fetch(doc):
    db = FakeDB()
    c = Calls(_ysxt_rows(), list_doc=doc)
    out = R.run_pass(et(10, 45), db=db, deps=c.deps())
    assert out["state"] == "no_list"                                              # NEG: never "no runner"
    assert len(_passes(db)) == 1 and _passes(db)[0]["state"] == "no_list"
    assert _days(db) == {} and c.fetches() == 0 and c.n["build_list"] == 0        # NEG: a live pass never builds


def test_pass_doc_keys_and_day1():
    db = FakeDB()
    c = Calls(_ysxt_rows())
    out = R.run_pass(et(10, 45), db=db, deps=c.deps())
    assert tuple(out) == S.PASS_KEYS
    assert set(_passes(db)[0]) == set(S.PASS_KEYS)
    assert out["session"] == "2026-12-11" and out["day1"] == "2026-12-10"
    assert out["state"] in S.PASS_STATES


# ── YSXT end to end ─────────────────────────────────────────────────────────────────────────────────────────────
def test_ysxt_end_to_end_triggered_1005():
    db = FakeDB()
    c = Calls(_ysxt_rows())
    out = R.run_pass(et(10, 45), db=db, deps=c.deps())
    d = _days(db)["2026-12-11|YSXT"]
    assert set(d) <= set(S.DAY_KEYS)
    assert d["qualifies"] is True and d["why"] is None
    assert d["holds"][SFR.SF_HOLD_RULE] is True
    rd = d["read"]
    assert tuple(rd) == setup.READ_KEYS
    assert rd["state"] == "triggered"
    assert rd["push_t"] == "2026-12-11 09:35" and rd["fail_t"] == "2026-12-11 09:40"
    assert rd["reclaim_t"] == "2026-12-11 10:05"
    assert rd["entry_px"] is not None and rd["gain_pct"] < SFR.SF_MAX_DAY_GAIN_PCT
    assert datetime.fromisoformat(rd["entry_t"]) >= et(10, 5) + timedelta(minutes=0, seconds=30)
    assert set(d["walks"]) == set(SFR.SF_EXIT_RULES)
    assert abs(d["facts"]["pdh"] - 4.60) < 1e-9 and d["float"] == 9412574.0
    assert d["run"]["run_pct"] == _ysxt_rows()[0]["run_pct"]
    assert d["tile"] and "bars" in d["tile"]
    assert out["states"] == {"triggered": 1} and out["names"] == 1 and out["n_held"] == 1
    ring = d["ring"]
    assert ring["key"] == "SHADOW:SF:2026-12-11|YSXT|day2" and ring["entry_px"] == rd["entry_px"]
    assert ring["hold_rule"] == SFR.SF_HOLD_RULE and ring["level"] == rd["level"]
    assert c.minute_calls == [("YSXT", D2)]


def test_ysxt_before_the_reclaim_is_push_failed_and_rings_nothing():
    db = FakeDB()
    c = Calls(_ysxt_rows())
    R.run_pass(et(9, 58), db=db, deps=c.deps())
    d = _days(db)["2026-12-11|YSXT"]
    assert d["read"]["state"] == "push_failed" and d["walks"] is None               # NEG: the bars after 09:58 unseen
    assert "ring" not in d


def test_ring_written_once_and_one_minute_load_per_pass():
    db = FakeDB()
    c = Calls(_ysxt_rows())
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    first = dict(_days(db)["2026-12-11|YSXT"]["ring"])
    assert c.n["minutes"] == 1                                                    # the walks reuse the SAME list
    walks = _days(db)["2026-12-11|YSXT"]["walks"]
    assert walks and not all(w["final"] for w in walks.values())
    R.run_pass(et(10, 20), db=db, deps=c.deps())
    assert c.n["minutes"] == 2                                                    # one per pass, even triggered
    assert _days(db)["2026-12-11|YSXT"]["ring"] == first                          # NEG: never re-rung
    rings = [u for _q, u in db[S.COLL_DAYS].updates if "ring" in (u.get("$set") or {})]
    assert len(rings) == 1


def test_final_walks_stop_the_minute_loads():
    db = FakeDB()
    c = Calls(_ysxt_rows())
    R.run_pass(et(10, 45), db=db, deps=c.deps())
    assert all(w["final"] for w in _days(db)["2026-12-11|YSXT"]["walks"].values())
    R.run_pass(et(10, 50), db=db, deps=c.deps())
    assert c.n["minutes"] == 1 and c.n["spy_minutes"] == 1                        # NEG: nothing left to read


def test_spy_once_per_pass_and_zero_with_no_held_name():
    db = FakeDB()
    c = Calls(_rows("2026-12-10"))
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    assert c.n["spy_minutes"] == 1 and c.n["spy_daily"] == 1                      # 13 held names, ONE SPY
    db2 = FakeDB()
    not_held = [r for r in _rows("2026-12-11") if r["symbol"] in ("YSXT", "NXL", "XHG")]
    c2 = Calls(not_held, day1=D2)
    R.run_pass(et(10, 15, MON), db=db2, deps=c2.deps())
    assert c2.n["spy_minutes"] == 0 and c2.n["spy_daily"] == 0                    # NEG: no held name → no SPY


# ── facts once, quiet reasons ───────────────────────────────────────────────────────────────────────────────────
def test_not_held_zero_daily_split_minute_calls():
    db = FakeDB()
    rows = [r for r in _rows("2026-12-11") if r["symbol"] in ("YSXT", "NXL")]     # both not held open→high
    c = Calls(rows, day1=D2)
    out = R.run_pass(et(10, 15, MON), db=db, deps=c.deps())
    for s in ("YSXT", "NXL"):
        d = _days(db)[f"2026-12-14|{s}"]
        assert d["why"] == "not_held" and d["qualifies"] is False                 # NEG
        assert d["holds"][SFR.SF_HOLD_RULE] is False and d["read"] is None
    assert c.n["daily"] == 0 and c.n["split"] == 0 and c.n["minutes"] == 0        # NEG: zero fetches
    assert out["n_runners"] == 2 and out["n_held"] == 0


def test_cohort_12_10_cards_and_quiet():
    db = FakeDB()
    c = Calls(_rows("2026-12-10"))
    out = R.run_pass(et(10, 15), db=db, deps=c.deps())
    q = {d["symbol"] for d in _days(db).values() if d["qualifies"]}
    nh = {d["symbol"] for d in _days(db).values() if d["why"] == "not_held"}
    assert q == {"YSXT", "CNEY", "TOPP", "JUNS", "AURE", "YDKG", "JZ", "YXT", "NXL", "APUS", "LICN", "SPWR", "AXG"}
    assert nh == {"PDC", "ICCM", "VNDA", "RANI"}                                   # NEG: listed, never dropped
    assert out["n_runners"] == 17 and out["n_held"] == 13
    assert c.n["daily"] == 13 and c.n["split"] == 13


def test_facts_once_per_session():
    """Re-pinned 2026-12-14 (sf_float WP-A test 18, [C4]): the default fake answers a FLOAT figure under the cap for
    every name, so the filter holds a figure for each and asks nothing on the 2nd pass. An UNKNOWN float is asked
    every pass — test_float_unknown_asked_every_pass_no_write."""
    db = FakeDB()
    c = Calls(_rows("2026-12-10"))
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    d0, s0, f0 = c.n["daily"], c.n["split"], c.n["float"]
    assert f0 == 1                                                                # ONE batch read for the 13 names
    R.run_pass(et(10, 20), db=db, deps=c.deps())
    assert c.n["daily"] == d0 and c.n["split"] == s0 and c.n["float"] == f0      # NEG: zero on the 2nd pass
    assert len({s for s, _k in c.daily_calls}) == len(c.daily_calls)


def test_split_is_final_no_minute_fetch():
    db = FakeDB()
    c = Calls(_ysxt_rows(), split={"YSXT": [{"execution_date": "2026-12-11", "split_from": 1, "split_to": 10}]})
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    d = _days(db)["2026-12-11|YSXT"]
    assert d["why"] == "split" and d["qualifies"] is False and d["split"]["split"] is True       # NEG
    assert c.n["minutes"] == 0 and c.n["daily"] == 0
    assert c.split_calls == [("YSXT", "2026-12-11")]
    R.run_pass(et(10, 20), db=db, deps=c.deps())
    assert c.n["split"] == 1                                                      # final — never re-checked


def test_split_fault_unchecked_then_retried(caplog):
    caplog.set_level(logging.DEBUG)
    db = FakeDB()
    c = Calls(_ysxt_rows(), split_raises=RuntimeError(f"splits HTTP 500 https://api.massive.com?apiKey={SECRET}"))
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    d = _days(db)["2026-12-11|YSXT"]
    assert d["why"] == "split_unchecked" and d["qualifies"] is False              # NEG: a fault is never "no split"
    assert c.n["minutes"] == 0
    assert SECRET not in caplog.text and "apiKey" not in caplog.text and "massive.com" not in caplog.text
    c.split_raises = None
    R.run_pass(et(10, 20), db=db, deps=c.deps())
    assert c.n["split"] == 2                                                      # retried next pass
    assert _days(db)["2026-12-11|YSXT"]["qualifies"] is True


def test_bars_disagree_quiet_no_minute_fetch():
    def bad():
        df = _ysxt_daily()
        df.loc[df.index[-1], "high"] = 4.10
        return df
    db = FakeDB()
    c = Calls(_ysxt_rows(), daily_override={"YSXT": bad})
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    d = _days(db)["2026-12-11|YSXT"]
    assert d["why"] == "bars_disagree" and d["qualifies"] is False                # NEG
    assert c.n["minutes"] == 0
    R.run_pass(et(10, 20), db=db, deps=c.deps())
    assert c.n["daily"] == 1                                                      # final, not retried


def test_no_daily_retried():
    db = FakeDB()
    c = Calls(_ysxt_rows(), daily_override={"YSXT": lambda: None})
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    assert _days(db)["2026-12-11|YSXT"]["why"] == "no_facts"                      # NEG
    c.daily_override = {}
    R.run_pass(et(10, 20), db=db, deps=c.deps())
    assert c.n["daily"] == 2 and _days(db)["2026-12-11|YSXT"]["qualifies"] is True


def test_over_limit_kept(monkeypatch):
    monkeypatch.setattr(SFR, "SF_MAX_NAMES", 2)
    db = FakeDB()
    c = Calls(_rows("2026-12-10"))
    out = R.run_pass(et(10, 15), db=db, deps=c.deps())
    over = [d for d in _days(db).values() if d["why"] == "over_limit"]
    assert len(over) == 11 and all(d["qualifies"] is True for d in over)          # NEG: listed, never dropped
    assert out["over_limit"] == 11 and out["names"] == 2 and c.n["minutes"] == 2
    order = [r["symbol"] for r in _rows("2026-12-10")
             if _days(db)[f"2026-12-11|{r['symbol']}"]["qualifies"]]
    assert {d["symbol"] for d in over} == set(order[2:])                          # the cut follows the list order


def test_minute_fault_is_card_fault_without_exception_text(caplog):
    caplog.set_level(logging.DEBUG)
    db = FakeDB()
    c = Calls(_ysxt_rows(), minutes_raise=RuntimeError(f"https://api.massive.com/v2/aggs?apiKey={SECRET}"))
    out = R.run_pass(et(10, 15), db=db, deps=c.deps())
    assert _days(db)["2026-12-11|YSXT"]["why"] == "card_fault"                    # NEG
    assert any("RuntimeError" in f for f in out["faults"])
    assert SECRET not in caplog.text and "apiKey" not in caplog.text and "massive.com" not in caplog.text
    assert SECRET not in json.dumps(out, default=str)


def test_pass_raising_after_the_lease_still_writes_its_pass_doc(monkeypatch):
    db = FakeDB()
    c = Calls(_ysxt_rows())
    monkeypatch.setattr(S, "days_for", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    out = R.run_pass(et(10, 15), db=db, deps=c.deps())
    assert len(_passes(db)) == 1 and _passes(db)[0]["faults"]                     # NEG: one pass doc, faults listed
    assert out["faults"] == ["pass:RuntimeError"]
    assert db[S.COLL_STATE].docs["lease"]["status"] == "done"


def test_days_read_fault_reads_no_facts():
    db = FakeDB()
    c = Calls(_ysxt_rows())
    import tests.test_stockfessor_store as TS
    db.colls[S.COLL_DAYS].raises = True
    db.colls[S.COLL_PASS] = TS.FakeColl(S.COLL_PASS)
    out = R.run_pass(et(10, 15), db=db, deps=c.deps())
    assert "days_read" in out["faults"] and c.n["daily"] == 0 and c.n["split"] == 0      # NEG
    assert len(_passes(db)) == 1


def test_budget_cut(monkeypatch):
    db = FakeDB()
    c = Calls(_ysxt_rows())
    ticks = iter([0.0] + [SFR.SF_PASS_BUDGET_SEC + 1.0] * 50)
    out = R.run_pass(et(10, 15), db=db, deps=c.deps(clock=lambda: next(ticks)))
    assert out["state"] == "budget_cut" and c.n["minutes"] == 0                   # NEG: no load past the budget
    assert len(_passes(db)) == 1


# ── 🏁 catch-up ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_catch_up_finalises_yesterdays_open_rows(monkeypatch):
    monkeypatch.setattr(SFR, "SF_RECORD_FROM", "2026-12-01")
    db = FakeDB()
    c = Calls(_ysxt_rows())
    R.run_pass(et(10, 15), db=db, deps=c.deps())                                  # 12-11: triggered, walks open
    d = _days(db)["2026-12-11|YSXT"]
    assert not all(w["final"] for w in d["walks"].values())
    rows_mon = [r for r in _rows("2026-12-11") if r["symbol"] == "NXL"]          # Monday's list: not held, no fetch
    c2 = Calls(rows_mon, day1=D2)

    def minutes(sym, day, include_premarket=True, **kw):
        c2.n["minutes"] += 1
        c2.minute_calls.append((sym, day))
        assert (sym, day) == ("YSXT", D2)
        return _ysxt_minutes()
    out = R.run_pass(et(10, 15, MON), db=db, deps=c2.deps(minutes=minutes))
    assert out["graded"] == 1 and c2.minute_calls == [("YSXT", D2)]
    assert all(w["final"] for w in _days(db)["2026-12-11|YSXT"]["walks"].values())
    R.run_pass(et(10, 20, MON), db=db, deps=c2.deps(minutes=minutes))
    assert c2.minute_calls == [("YSXT", D2)]                                      # NEG: a final row is never re-read


def test_catch_up_off_until_record_from_is_a_date(monkeypatch):
    monkeypatch.setattr(SFR, "SF_RECORD_FROM", "<deploy date>")
    db = FakeDB()
    db[S.COLL_DAYS].docs["2026-12-11|YSXT"] = {"_id": "2026-12-11|YSXT", "session": "2026-12-11", "symbol": "YSXT",
                                               "read": {"state": "triggered", "entry_px": 5.0,
                                                        "entry_t": "2026-12-11T15:09:00+00:00"},
                                               "walks": {"s3_partials": {"final": False}}, "qualifies": True}
    c = Calls([r for r in _rows("2026-12-11") if r["symbol"] == "NXL"], day1=D2)
    out = R.run_pass(et(10, 15, MON), db=db, deps=c.deps())
    assert out["graded"] == 0 and c.n["minutes"] == 0                             # NEG: no 🏁 before SF_RECORD_FROM


# ── never a GG cohort doc, never day-1 minutes ──────────────────────────────────────────────────────────────────
def test_never_reads_gg_cohort_docs(monkeypatch):
    real_coll = ST.GajjalaStore.coll

    def guarded(self, name):
        if name != ST.STATE:
            raise Refused(f"GG collection {name} read")
        return real_coll(self, name)
    monkeypatch.setattr(ST.GajjalaStore, "coll", guarded)
    monkeypatch.setattr(ST, "default", lambda: (_ for _ in ()).throw(Refused("GG store")))
    from chart_maps.gajjala_watch import runners as RN
    for fn in ("read_day", "ran_of"):
        if hasattr(RN, fn):
            monkeypatch.setattr(RN, fn, lambda *a, **k: (_ for _ in ()).throw(Refused("GG runner read")))
    db = FakeDB()
    c = Calls(_rows("2026-12-10"))
    out = R.run_pass(et(10, 15), db=db, deps=c.deps())
    assert out["state"] == "ok" and out["n_runners"] == 17
    for bad in ("gajjala_scan", "gajjala_reads", "read_day", "ran_of", "runseat", "ST.SCAN", "ST.READS"):
        assert bad not in RUN_SRC, bad                                            # NEG


def test_no_day1_minute_load_anywhere():
    db = FakeDB()
    c = Calls(_rows("2026-12-10"))
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    R.run_pass(et(16, 5), db=db, deps=c.deps())
    assert c.minute_calls and all(day == D2 for _s, day in c.minute_calls)        # NEG: the Refused never fired


def test_source_guard_shadow_only():
    for bad in ("import push", "from push", "notifications", "from trading", "import trading",
                "chart_maps.gajjala.alerts", "gajjala_watch.runseat", "gajjala.run ", "send_push", "apns"):
        assert bad not in RUN_SRC, bad                                            # NEG
    assert "def spawn" not in RUN_SRC and "_popen" not in RUN_SRC                 # no detached child (Q12)


# ── CLI / dry ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("argv", [["--cron", "--now", "2026-12-11T10:45:00-05:00"], ["--now", "2026-12-11T10:45"],
                                  ["--cron", "--symbols", "YSXT"]])
def test_now_or_symbols_without_dry_run_refuses(argv, monkeypatch):
    monkeypatch.setattr(R, "run_pass", lambda *a, **k: (_ for _ in ()).throw(Refused("ran")))
    monkeypatch.setattr(R, "_run", lambda *a, **k: (_ for _ in ()).throw(Refused("ran")))
    assert R.main(argv) == 2                                                      # NEG


def test_dry_writes_nothing_and_builds_the_list_in_memory():
    db = FakeDB(read_only=True)
    c = Calls(_ysxt_rows(), list_doc=None)
    out = R.run_pass(et(10, 45), db=db, deps=c.deps(), dry=True)
    assert out["state"] == "ok" and out["states"] == {"triggered": 1}
    assert c.n["build_list"] == 1
    kw = c.build_kw[0]
    assert kw["dry"] is True and kw["day1"] == D1 and kw["fetch_types"] is c.types
    assert db.writes() == 0 and _days(db) == {} and _passes(db) == []             # NEG: nothing written
    assert db[S.COLL_STATE].docs == {}                                             # NEG: no lease claimed


def test_dry_with_a_stored_list_never_builds():
    db = FakeDB(read_only=True)
    c = Calls(_ysxt_rows())
    R.run_pass(et(10, 45), db=db, deps=c.deps(), dry=True)
    assert c.n["build_list"] == 0 and db.writes() == 0


def test_main_dry_run_prints_and_writes_nothing(monkeypatch, capsys):
    db = FakeDB(read_only=True)
    c = Calls(_ysxt_rows())
    monkeypatch.setattr(R, "_real_db", lambda: db)
    monkeypatch.setattr(R, "_dry_deps", lambda: c.deps())
    assert R.main(["--dry-run", "--now", "2026-12-11T10:45:00-05:00"]) == 0
    text = capsys.readouterr().out
    assert "YSXT: triggered" in text and "2026-12-11 10:05" in text
    assert db.writes() == 0


def test_dry_deps_use_read_only_minute_loaders(monkeypatch):
    from daytrading import data as dt
    calls = []
    monkeypatch.setattr(dt, "load_intraday", lambda *a, **k: (_ for _ in ()).throw(Refused("caching loader")))
    monkeypatch.setattr(dt, "_mongo_get_day", lambda s, d: calls.append(("cache", s, d)) or None)
    monkeypatch.setattr(dt, "_fetch_massive_minute", lambda s, a, b: calls.append(("fetch", s, a)) or _ysxt_minutes())
    deps = R._dry_deps()
    assert deps.minutes is R._dry_minutes
    got = deps.minutes("YSXT", D2, include_premarket=True)
    assert got is not None and calls == [("cache", "YSXT", D2), ("fetch", "YSXT", D2)]


# ── 2026-12-14 float filter (sf_float WP-A) ─────────────────────────────────────────────────────────────────────
# Ajay 2026-12-14: "stockfessor has one more rule to chceck if its a low float stock did we add that" → "Yes make it
# hard filter please". His S3 [3:40] "float under 20 million" = SFR.SF_FLOAT_MAX, compared ONLY through setup.checks.
CAP = SFR.SF_FLOAT_MAX
FACTS_SRC = Path(R.SFF.__file__).read_text(encoding="utf-8")


def FL(shares, src="float"):
    return {"shares": shares, "src": src}


def _invariant(db) -> None:
    """Test 14: no stored doc is qualifying with an answered read whose figure fails the comparison."""
    for d in _days(db).values():
        if d.get("qualifies") is True and d.get("float_state") == R.FLOAT_OK:
            assert R._float_ok(d.get("float")) is not False, d["symbol"]


def _go(c, db, when, **kw) -> dict:
    out = R.run_pass(when, db=db, deps=c.deps(), **kw)
    _invariant(db)
    return out


def _day_writes(db, sym, session="2026-12-11") -> int:
    return sum(1 for q, _u in db[S.COLL_DAYS].updates if q.get("_id") == f"{session}|{sym}")


def _two_rows():
    return [r for r in _rows("2026-12-10") if r["symbol"] in ("YSXT", "CNEY")]


def test_float_constants():
    assert R.FLOAT_OVER_WHY == "float_over"
    assert R.FLOAT_STATES == ("ok", "fault") and (R.FLOAT_OK, R.FLOAT_FAULT) == R.FLOAT_STATES
    assert R.SFF.FLOAT_SRC == "float"
    blank = R._blank_day("2026-12-11", D1, {"symbol": "ysxt"}, et(10, 0))
    assert set(blank) <= set(S.DAY_KEYS) and blank["float_state"] is None
    assert set(R._new_pass(et(10, 0), D2)["facts"]) == {"new", "daily", "split", "float", "float_over", "float_unknown"}


def test_float_just_under_the_cap_keeps_the_card():                               # 1
    db = FakeDB()
    c = Calls(_ysxt_rows(), floats={"YSXT": FL(CAP - 1)})
    out = _go(c, db, et(10, 45))
    d = _days(db)["2026-12-11|YSXT"]
    assert d["qualifies"] is True and d["why"] is None and d["float_state"] == "ok" and d["float"] == CAP - 1
    assert c.n["minutes"] == 1 and d["read"]["state"] == "triggered"
    assert out["facts"]["float"] == 1 and out["facts"]["float_over"] == 0 and out["facts"]["float_unknown"] == 0


def test_float_at_the_cap_is_filtered():                                          # 2 NEG boundary
    db = FakeDB()
    c = Calls(_ysxt_rows(), floats={"YSXT": FL(CAP)})
    out = _go(c, db, et(10, 45))
    d = _days(db)["2026-12-11|YSXT"]
    assert d["qualifies"] is False and d["why"] == "float_over" and d["read"] is None
    assert d["float"] == CAP and d["float_state"] == "ok"
    assert c.n["minutes"] == 0 and c.n["spy_minutes"] == 0 and "ring" not in d    # no minute read, no ring
    assert out["facts"]["float_over"] == 1 and out["names"] == 0 and out["states"] == {}
    assert _day_writes(db, "YSXT") == 1                                           # written ONCE, already quiet


def test_float_over_is_final_for_the_session():                                   # 3 NEG
    db = FakeDB()
    c = Calls(_ysxt_rows(), floats={"YSXT": FL(45_000_000)})
    _go(c, db, et(10, 15))
    assert _days(db)["2026-12-11|YSXT"]["why"] == "float_over"
    n_float, n_daily, writes = c.n["float"], c.n["daily"], _day_writes(db, "YSXT")
    c.floats = {}                                                                 # a later answer would be under …
    out = _go(c, db, et(10, 20))
    d = _days(db)["2026-12-11|YSXT"]
    assert c.n["float"] == n_float and c.n["minutes"] == 0 and c.n["daily"] == n_daily   # … never asked again
    assert d["why"] == "float_over" and d["qualifies"] is False and _day_writes(db, "YSXT") == writes
    assert out["facts"]["float"] == 0


def test_float_unknown_asked_every_pass_no_write():                               # 4 [C4]
    db = FakeDB()
    c = Calls(_two_rows(), floats={"YSXT": None})
    order = [r["symbol"] for r in _two_rows()]
    out = _go(c, db, et(10, 45))
    d = _days(db)["2026-12-11|YSXT"]
    assert d["qualifies"] is True and d["float"] is None and d["float_state"] == "ok"
    assert out["facts"]["float_unknown"] == 1 and out["facts"]["float"] == 2
    assert ("YSXT", D2) in c.minute_calls and d["read"]["state"] == "triggered"  # the card stays — minutes read
    stamp, writes = d["updated_at"], _day_writes(db, "YSXT")
    out2 = _go(c, db, et(10, 50))
    assert c.float_names == [order, ["YSXT"]]                                     # asked AGAIN, only the unknown name
    assert out2["facts"]["float_unknown"] == 1 and out2["facts"]["float"] == 1
    assert _day_writes(db, "YSXT") == writes and _days(db)["2026-12-11|YSXT"]["updated_at"] == stamp   # NEG: no write
    c.floats = {"YSXT": FL(45_000_000)}
    _go(c, db, et(10, 55))
    d = _days(db)["2026-12-11|YSXT"]
    assert d["why"] == "float_over" and d["qualifies"] is False and d["float"] == 45_000_000
    assert d["read"]["state"] == "triggered" and d["walks"]                       # its stored read kept
    assert c.float_names == [order, ["YSXT"], ["YSXT"]]                           # NEG: CNEY (9.4M) never asked again
    assert _days(db)["2026-12-11|CNEY"]["qualifies"] is True


@pytest.mark.parametrize("src", ["shares_out_yf", "shares_out_massive", None])
def test_shares_out_over_the_cap_keeps_the_card(src):                             # 5 [C3] NEG
    db = FakeDB()
    c = Calls(_ysxt_rows(), floats={"YSXT": FL(26_705_175, src)})
    out = _go(c, db, et(10, 45))
    d = _days(db)["2026-12-11|YSXT"]
    assert d["qualifies"] is True and d["why"] is None and d["float"] is None and d["float_state"] == "ok"
    assert out["facts"]["float_unknown"] == 1 and out["facts"]["float_over"] == 0
    assert d["read"]["state"] == "triggered"
    _go(c, db, et(10, 50))
    assert c.float_names == [["YSXT"], ["YSXT"]]                                  # unknown → asked again


def test_shares_out_under_the_cap_proves_under():                                 # 5
    db = FakeDB()
    c = Calls(_ysxt_rows(), floats={"YSXT": FL(2_197_626, "shares_out_yf")})
    out = _go(c, db, et(10, 45))
    d = _days(db)["2026-12-11|YSXT"]
    assert d["qualifies"] is True and d["float"] == 2_197_626 and d["float_state"] == "ok"
    assert out["facts"]["float_unknown"] == 0
    _go(c, db, et(10, 50))
    assert c.n["float"] == 1                                                      # a figure on file → not asked again


def test_float_batch_fault_keeps_every_card_and_retries(caplog):                  # 6 NEG
    caplog.set_level(logging.DEBUG)
    db = FakeDB()
    c = Calls(_two_rows(), float_raises=RuntimeError(f"https://query2.finance.yahoo.com/x?apiKey={SECRET}"))
    order = [r["symbol"] for r in _two_rows()]
    out = _go(c, db, et(10, 45))
    for s in order:
        d = _days(db)[f"2026-12-11|{s}"]
        assert d["qualifies"] is True and d["float_state"] == "fault" and d["why"] != "float_over"
    assert out["faults"].count("float:RuntimeError") == 1
    assert not any(f.startswith("pass:") for f in out["faults"])
    assert _days(db)["2026-12-11|YSXT"]["read"]["state"] == "triggered"          # the minute read still ran
    assert out["facts"]["float_over"] == 0 and out["facts"]["float_unknown"] == 0
    blob = caplog.text + json.dumps(out, default=str) + json.dumps(_passes(db), default=str)
    assert SECRET not in blob and "apiKey" not in blob and "yahoo" not in blob
    c.float_raises = None
    c.floats = {s: FL(45_000_000) for s in order}
    _go(c, db, et(10, 50))
    assert c.float_names == [order, order]                                        # asked again, exactly those names
    d = _days(db)["2026-12-11|YSXT"]
    assert d["why"] == "float_over" and d["qualifies"] is False and d["float_state"] == "ok"
    assert d["read"]["state"] == "triggered"                                      # its stored read kept


@pytest.mark.parametrize("answer", [None, [("YSXT", 9412574)], "x"])
def test_float_non_dict_answer_is_a_batch_fault(answer):                          # 7 NEG
    db = FakeDB()
    c = Calls(_ysxt_rows())
    c.float_answer = answer
    out = _go(c, db, et(10, 45))
    d = _days(db)["2026-12-11|YSXT"]
    assert d["qualifies"] is True and d["float_state"] == "fault"                 # never "all unknown"
    assert "float:TypeError" in out["faults"] and out["facts"]["float_unknown"] == 0
    c.float_answer = "auto"
    _go(c, db, et(10, 50))
    assert c.float_names == [["YSXT"], ["YSXT"]]                                  # retried
    assert _days(db)["2026-12-11|YSXT"]["float_state"] == "ok"


def test_float_per_name_fault_decides_the_others(monkeypatch, caplog):            # 8 [C7]
    # step R 2026-12-14: THE comparison moved into setup.float_ok (run._float_ok calls it; setup.checks calls it too) —
    # the seam that raises for ONE figure moved with it (was setup.checks).
    caplog.set_level(logging.DEBUG)
    real = setup.float_ok
    bad = 12_345_678

    def float_ok(shares):
        if shares == bad:
            raise RuntimeError(f"apiKey={SECRET}")
        return real(shares)
    monkeypatch.setattr(setup, "float_ok", float_ok)
    db = FakeDB()
    c = Calls(_two_rows(), floats={"CNEY": FL(bad)})
    out = _go(c, db, et(10, 45))
    cney, ysxt = _days(db)["2026-12-11|CNEY"], _days(db)["2026-12-11|YSXT"]
    assert cney["float_state"] == "fault" and cney["qualifies"] is True and cney["float"] is None
    assert ysxt["float_state"] == "ok" and ysxt["float"] == 9412574 and ysxt["qualifies"] is True
    assert "float:CNEY:RuntimeError" in out["faults"]
    assert not any(f.startswith("pass:") for f in out["faults"])
    assert ("YSXT", D2) in c.minute_calls and ("CNEY", D2) in c.minute_calls       # minute reads still run
    assert _day_writes(db, "CNEY") >= 1 and _day_writes(db, "YSXT") >= 1          # the day docs are written
    assert SECRET not in caplog.text and SECRET not in json.dumps(out, default=str)


def test_float_bare_number_answer_faults_that_name():                             # 8 NEG the old shape
    db = FakeDB()
    c = Calls(_ysxt_rows(), floats={"YSXT": 45_000_000.0})
    out = _go(c, db, et(10, 45))
    d = _days(db)["2026-12-11|YSXT"]
    assert d["float_state"] == "fault" and d["qualifies"] is True and d["why"] != "float_over"   # never a figure
    assert "float:YSXT:TypeError" in out["faults"]


def test_only_qualifying_names_are_asked():                                       # 9
    def bad_daily():
        df = _ysxt_daily()
        df.loc[df.index[-1], "high"] = 4.10
        return df
    db = FakeDB()
    c = Calls(_rows("2026-12-10"), split={"CNEY": [{"execution_date": "2026-12-11", "split_from": 1, "split_to": 10}]},
              daily_override={"YSXT": bad_daily})
    _go(c, db, et(10, 15))
    q = [r["symbol"] for r in _rows("2026-12-10") if _days(db)[f"2026-12-11|{r['symbol']}"]["qualifies"] is True]
    assert len(c.float_names) == 1 and c.float_names[0] == q
    for s in ("PDC", "ICCM", "VNDA", "RANI", "CNEY", "YSXT"):                     # NEG not held / split / bars_disagree
        assert s not in c.float_names[0]
    db2 = FakeDB()
    not_held = [r for r in _rows("2026-12-11") if r["symbol"] in ("YSXT", "NXL", "XHG")]
    c2 = Calls(not_held, day1=D2)
    out = R.run_pass(et(10, 15, MON), db=db2, deps=c2.deps())
    assert c2.n["float"] == 0 and out["facts"]["float"] == 0                     # NEG: no qualifying name → no read


@pytest.mark.parametrize("answer,expect", [
    ("over", "float_over"), ("none", "unknown"), ("raise", "fault")])
def test_doc_stored_before_the_filter_is_asked(answer, expect):                  # 10 [C6]
    db = FakeDB()
    c = Calls(_ysxt_rows())
    _go(c, db, et(10, 45))
    stored = _days(db)["2026-12-11|YSXT"]
    stored.pop("float_state")
    stored["float"] = 45_000_000.0                                                # a raw stored figure, never judged
    if answer == "over":
        c.floats = {"YSXT": FL(45_000_000)}
    elif answer == "none":
        c.floats = {"YSXT": None}
    else:
        c.float_raises = RuntimeError("boom")
    _go(c, db, et(10, 50))
    assert c.float_names[-1] == ["YSXT"]
    d = _days(db)["2026-12-11|YSXT"]
    if expect == "float_over":
        assert d["why"] == "float_over" and d["qualifies"] is False and d["float_state"] == "ok"
    elif expect == "unknown":
        assert d["float"] is None and d["qualifies"] is True and d["float_state"] == "ok"   # NEG: the stored number dies
    else:
        assert d["float"] == 45_000_000.0 and d["float_state"] == "fault" and d["qualifies"] is True


def test_doc_stored_before_the_filter_under_the_cap():                            # 10
    db = FakeDB()
    c = Calls(_ysxt_rows())
    _go(c, db, et(10, 45))
    _days(db)["2026-12-11|YSXT"].pop("float_state")
    _go(c, db, et(10, 50))
    d = _days(db)["2026-12-11|YSXT"]
    assert c.n["float"] == 2 and d["float_state"] == "ok" and d["float"] == 9412574 and d["qualifies"] is True


def test_ysxt_golden_unchanged_by_the_filter():                                   # 11
    db = FakeDB()
    c = Calls(_ysxt_rows())
    _go(c, db, et(10, 45))
    d = _days(db)["2026-12-11|YSXT"]
    rd = d["read"]
    assert d["float"] == 9412574 and d["float_state"] == "ok" and d["qualifies"] is True
    assert rd["push_t"] == "2026-12-11 09:35" and rd["fail_t"] == "2026-12-11 09:40"
    assert rd["reclaim_t"] == "2026-12-11 10:05"
    assert rd["entry_t"] == "2026-12-11T15:09:00+00:00" and rd["entry_px"] == 5.24
    rings = [u for _q, u in db[S.COLL_DAYS].updates if "ring" in (u.get("$set") or {})]
    assert len(rings) == 1 and d["ring"]["entry_px"] == 5.24


def test_dry_pass_applies_the_filter_in_memory(monkeypatch, capsys):             # 12
    db = FakeDB(read_only=True)
    c = Calls(_two_rows(), floats={"YSXT": FL(45_000_000), "CNEY": None})
    out = R.run_pass(et(10, 45), db=db, deps=c.deps(), dry=True)
    assert out["facts"]["float_over"] == 1 and out["facts"]["float_unknown"] == 1 and out["facts"]["float"] == 2
    assert c.minute_calls == [("CNEY", D2)] and db.writes() == 0                  # NEG: YSXT never read, nothing written
    c2 = Calls(_two_rows(), floats={"YSXT": FL(45_000_000), "CNEY": None})
    monkeypatch.setattr(R, "_real_db", lambda: db)
    monkeypatch.setattr(R, "_dry_deps", lambda: c2.deps())
    assert R.main(["--dry-run", "--now", "2026-12-11T10:45:00-05:00"]) == 0
    text = capsys.readouterr().out
    assert "  YSXT: quiet float_over · float 45000000" in text
    assert "float asked 2 · over 1 · unknown 1" in text
    assert "YSXT: triggered" not in text and "YSXT: None" not in text            # NEG: no read line for it
    assert db.writes() == 0


def test_float_ok_is_the_setup_checks_line(monkeypatch):                          # 13
    # step R 2026-12-14: the screen + THE comparison live in setup.float_ok; setup.checks' Float row and run._float_ok
    # both call it — so the raw checks line no longer answers True for 0, −1 and "9" (it did before step R).
    for x in (1, 0.5, 2_197_626, CAP - 1, CAP - 0.5, CAP, CAP + 1, float(CAP), 45_000_000, 1e12):
        raw = setup.checks(None, None, float_shares=x, spx_pct=None, price=None)["float_ok"]
        assert R._float_ok(x) is raw is setup.float_ok(x) and raw in (True, False), x
    for x in (0, -1, "9"):
        assert setup.checks(None, None, float_shares=x, spx_pct=None, price=None)["float_ok"] is None   # NEG the card row …
        assert R._float_ok(x) is None and setup.float_ok(x) is None, x          # NEG … and the filter refuse it
    for x in (float("nan"), float("inf"), -float("inf"), True, False, None, "x", [1], {"shares": 1}, 10 ** 400):
        assert R._float_ok(x) is None and R._figure(x) is None, x                 # NEG
        assert setup.checks(None, None, float_shares=x, spx_pct=None, price=None)["float_ok"] is None, x
    assert R._float_ok(CAP - 1) is True and R._float_ok(CAP) is False
    monkeypatch.setattr(SFR, "SF_FLOAT_MAX", 15_000_000)                         # the cap is read at call time
    assert R._float_ok(15_000_000 - 1) is True and R._float_ok(15_000_000) is False


def test_needs_float_grid_never_compares(monkeypatch):                           # 13
    monkeypatch.setattr(setup, "checks", lambda *a, **k: (_ for _ in ()).throw(Refused("compared")))
    monkeypatch.setattr(setup, "float_ok", lambda *a, **k: (_ for _ in ()).throw(Refused("compared")))
    q = {"qualifies": True}
    grid = [
        (dict(q, float=9412574, float_state="ok"), False),                        # a FLOAT figure under the cap
        ({"qualifies": False, "why": "float_over", "float": 45e6, "float_state": "ok"}, False),   # at or over — final
        (dict(q, float=2_197_626, float_state="ok"), False),                      # shares out under the cap
        (dict(q, float=None, float_state="ok"), True),                            # shares out at or over → unknown
        (dict(q, float=None, float_state="ok"), True),                            # nothing on file / suspect / expired
        (dict(q, float=9412574, float_state="fault"), True),                      # the read raised
        (dict(q, float=45e6), True),                                              # stored before the filter
        (dict(q, float=None, float_state=None), True),                            # new this pass
        (dict(q, float=0, float_state="ok"), True),                               # NEG: 0 is no figure
        (dict(q, float=True, float_state="ok"), True),                            # NEG: a bool is no figure
        ({"qualifies": False, "why": "not_held"}, False),
        ({"qualifies": "yes", "float": None}, False),                             # NEG: qualifies must be True
        (None, False), ("YSXT", False),
    ]
    for doc, want in grid:
        assert R._needs_float(doc) is want, doc


def test_filter_invariant_sweep():                                               # 14
    db = FakeDB()
    floats = {"YSXT": FL(45_000_000), "CNEY": FL(CAP), "TOPP": FL(CAP - 1), "JUNS": None,
              "AURE": FL(30_000_000, "shares_out_yf"), "YDKG": FL(1_000_000, "shares_out_massive"), "JZ": 7}
    c = Calls(_rows("2026-12-10"), floats=floats)
    out = _go(c, db, et(10, 15))
    assert out["facts"]["float_over"] == 2 and out["facts"]["float_unknown"] == 2
    assert {d["symbol"] for d in _days(db).values() if d.get("why") == "float_over"} == {"YSXT", "CNEY"}
    c.floats = {}
    _go(c, db, et(10, 20))
    _go(c, db, et(10, 25))
    for d in _days(db).values():
        if d.get("why") == "float_over":
            assert d["qualifies"] is False and R._float_ok(d["float"]) is False


def test_float_source_guards():                                                   # 15 NEG
    for src in (RUN_SRC, FACTS_SRC):
        for bad in ("20_000_000", "20000000", '"20M"'):
            assert bad not in src, bad
    assert ".section(" not in FACTS_SRC
    body = RUN_SRC.split("def _float_ok", 1)[1].split("\ndef ", 1)[0]
    assert "setup.float_ok(" in body and "SF_FLOAT_MAX" not in body.split('"""', 2)[2]   # THE comparison, never retyped
    assert "< SFR.SF_FLOAT_MAX" not in RUN_SRC and ">= SFR.SF_FLOAT_MAX" not in RUN_SRC
