"""High Beta strong / weak price action (2026-12-26): the rule, the default-off switch, and freshness by completed session.

Every frame here is invented. The board helpers come from tests/test_high_beta_tab.py; the frontend fixture
high_beta_price_action_on_2026_12_26.json is dumped from the real functions over invented rows and pinned equal
(rebuild: HB_ACTION_FIXTURE_WRITE=1).
"""
import json
import math
import os
import re
import time as _time
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import numpy as np

import pandas as pd
import pytest

from chart_maps import board as BOARD
from chart_maps import high_beta_price_action as PA
from chart_maps import high_beta_tab as HB
from chart_maps import membership as MEM
from supply_demand import rules_info as RI

from tests import test_high_beta_tab as T
from tests.test_high_beta_tab import BACKEND, ET, _clean  # noqa: F401 — _clean is the autouse memo reset

END = date(2026, 12, 24)  # holiday-shortened session, followed by Christmas
DAYS = PA.market_days(END)
BETA_DATE = date(2026, 12, 23)

def frame(growth=1.0):
    closes = [100 * growth ** i for i in range(len(DAYS))]
    return pd.DataFrame({"open": closes, "high": [v * 1.001 for v in closes],
                         "low": [v * 0.999 for v in closes], "close": closes},
                        index=pd.to_datetime(DAYS))

def member(beta=2):
    return {"beta": beta, "cats": ["b15"], "adv50": 2_000_000}

def board(frames, members):
    return PA.build(members, frames, end=END, beta_session=BETA_DATE)

def test_strong_weak_mirror_and_completed_week():
    result = board({"SPY": frame(), "UP": frame(1.02), "DN": frame(.98), "FLAT": frame()},
                   {s: member() for s in ("UP", "DN", "FLAT")})
    assert result["coverage"] == {"listed": 3, "strong": 1, "weak": 1, "mixed": 1, "unknown": 0}
    assert result["as_of_session"] == "2026-12-24"
    assert result["beta_reference_session"] == "2026-12-23"
    up, dn = result["strong"][0], result["weak"][0]
    assert up["symbol"] == "UP" and dn["symbol"] == "DN"
    assert up["relative_5d_pp"] == pytest.approx(100 * (1.02 ** 5 - 1))
    assert up["relative_21d_pp"] == pytest.approx(100 * (1.02 ** 21 - 1))
    assert up["last_close"] > up["prior_5_high"] and up["last_close"] > up["ema20"] > up["ema50"]
    assert dn["last_close"] < dn["prior_5_low"] and dn["last_close"] < dn["ema20"] < dn["ema50"]
    assert up["weekly"]["end"] == "2026-12-24"
    assert up["weekly"]["previous_end"] == "2026-12-18"
    assert dn["borrow_state"] == "not_read" and dn["intraday_state"] == "not_read"

def test_future_bars_cannot_change_classification_and_no_nonmembers():
    future = frame(1.02)
    future.loc[pd.Timestamp("2026-12-28")] = [5, 6, 4, 5]
    before = board({"SPY": frame(), "UP": frame(1.02)}, {"UP": member()})
    after = board({"SPY": frame(), "UP": future, "OTHER": frame(1.04)}, {"UP": member()})
    assert after == before

@pytest.mark.parametrize("issue,reason", [
    ("gap", "missing_session"), ("duplicate", "duplicate_session"),
    ("nan", "invalid_ohlc"), ("geometry", "invalid_ohlc"), ("scale", "suspect_scale"),
])
def test_missing_incomplete_duplicate_and_scale_holdouts(issue, reason):
    f = frame(1.02)
    if issue == "gap":
        f = f.drop(f.index[-5])
    elif issue == "duplicate":
        f = pd.concat([f, f.iloc[-1:]])
    elif issue == "nan":
        f.iloc[-1, 2] = math.nan
    elif issue == "geometry":
        f.iloc[-1, 1] = 1
    else:
        f.iloc[-1, :] = f.iloc[-1, :] * 2.1
    b = board({"SPY": frame(), "UP": f}, {"UP": member()})
    assert b["coverage"]["unknown"] == 1
    assert b["unknown_reasons"] == {reason: 1}
    assert b["strong"] == b["weak"] == []

def test_NEG_benchmark_missing_or_another_session_lists_no_name():
    unavailable = board({"UP": frame(1.02)}, {"UP": member()})
    assert unavailable["state"] == "unavailable"
    assert unavailable["coverage"]["unknown"] == 1
    good = board({"SPY": frame(), "UP": frame(1.02)}, {"UP": member()})
    assert PA.served(good, END.isoformat()) is good
    for other in ("2026-12-23", "2026-12-28", None):
        hidden = PA.served(good, other)
        assert hidden["state"] == "unavailable" and hidden["reason"] == PA.REASON_SESSION
        assert hidden["as_of_session"] == END.isoformat() and hidden["expected_session"] == other
        assert hidden["strong"] == hidden["weak"] == [] and good["strong"]
    assert PA.served(None, END.isoformat()) is None and PA.served("junk", END.isoformat()) is None

def test_rank_all_members_before_cap_and_deterministic_ties():
    symbols = [f"A{i:02}" for i in range(PA.DISPLAY_LIMIT+2)]
    members = {s: member() for s in reversed(symbols)}
    frames = {"SPY": frame(), **{s: frame(1.01) for s in symbols}}
    frames["A21"] = frame(1.02)
    b = board(frames, members)
    assert b["coverage"]["listed"] == b["coverage"]["strong"] == len(symbols)
    assert [r["symbol"] for r in b["strong"]] == ["A21"] + symbols[:PA.DISPLAY_LIMIT-1]
    assert b["display_limit"] == PA.DISPLAY_LIMIT

def test_developing_week_never_looks_completed():
    end = date(2026, 12, 23)
    dates = PA.market_days(end)
    f = pd.DataFrame({"open": [100.0]*len(dates), "high": [101.0]*len(dates),
                      "low": [99.0]*len(dates), "close": [100.0]*len(dates)},
                     index=pd.to_datetime(dates))
    bars, err = PA.aligned(f, dates)
    assert err is None
    assert PA.weekly_context(bars, dates)["end"] == "2026-12-18"

@pytest.mark.parametrize("tz, hour", [(None, 2), ("UTC", 2), ("UTC", 5), ("America/New_York", 0)])
def test_nominal_session_timestamp_keeps_day(tz, hour):
    f = frame(1.02)
    f.index = f.index + pd.Timedelta(hours=hour)
    if tz:
        f.index = f.index.tz_localize(tz)
    expected = board({"SPY": frame(), "UP": frame(1.02)}, {"UP": member()})
    result = board({"SPY": frame(), "UP": f}, {"UP": member()})
    assert result == expected


# --------------------------------------------------------------------------
# the board: an invented world whose names trend against a quiet benchmark
# --------------------------------------------------------------------------
NAMES = {"ZZUP": 0.02, "ZZUQ": 0.015, "ZZDN": -0.02, "ZZMX": 0.0}
N = 300


def _world(end: str, *, developing=None):
    """Bars through `end`; `developing` adds an unfinished bar for that day which
    would flip every name if it were read."""
    idx = pd.DatetimeIndex(T._market_days(end, N))
    spy = np.random.RandomState(11).normal(0.0, 0.002, N)

    def mk(lr):
        c = 50 * np.exp(np.cumsum(lr) - np.sum(lr) / 2)
        return pd.DataFrame({"open": c, "high": c * 1.001, "low": c * 0.999, "close": c, "volume": 2e6}, index=idx)
    out = {"SPY": mk(spy), "RSP": mk(spy), "QQQ": mk(spy * 1.2)}
    out.update({s: mk(2.0 * spy + d) for s, d in NAMES.items()})
    if developing:
        for s, df in list(out.items()):
            c = float(df["close"].iloc[-1]) * (0.7 if NAMES.get(s, 0) > 0 else 1.3 if NAMES.get(s, 0) < 0 else 1.0)
            df.loc[pd.Timestamp(developing)] = [c, c * 1.001, c * 0.999, c, 2e6]
    return out


class Page:
    """The board polled by one open page: the real memo on a fake clock, background builds run by hand."""

    def __init__(self, monkeypatch, spawned, frames):
        self.frames, self.spawned, self.reads = frames, spawned, 0
        self.off = 0.0
        t0 = _time.time()
        monkeypatch.setattr(HB, "time", SimpleNamespace(time=lambda: t0 + self.off))
        T._stub_board(monkeypatch, {"snap_calls": []})
        monkeypatch.setattr(MEM, "_db", lambda db=None: T._FakeDB())
        real = HB.build

        def frames_fn(syms):
            self.reads += 1
            return {s: self.frames[s] for s in syms if s in self.frames}

        def snap_fn(syms):
            at = self.now.replace(second=0) - timedelta(minutes=1)
            return {s: T._snap(float(self.frames[s]["close"].iloc[-1]), float(self.frames[s]["close"].iloc[-1]), at=at)
                    for s in syms if s in self.frames}
        monkeypatch.setattr(HB, "build", lambda u, now, **k: real(
            u, now, universe_fn=lambda _u: list(NAMES), frames_fn=frames_fn, qqq_fn=lambda: ["ZZUP"],
            etf_fn=lambda: {"SPY", "RSP", "QQQ"}, is_delisted=lambda s: False, snap_fn=snap_fn))

    def open(self, now, *, warm=True):
        """One request at `now`. `warm` = the background build it starts then lands, 5 s later."""
        if getattr(self, "now", None) is not None:
            self.off += (now - self.now).total_seconds()
        self.now = now
        out = BOARD.high_beta_tiles(now=now, hb_all=True, min_tier="any")["high_beta_board"]
        if warm:
            self.land()
        return out

    def land(self):
        while self.spawned:
            self.spawned.pop(0)[0]()


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(PA, "PRICE_ACTION_ON", True)


def at(*a):
    return datetime(*a, tzinfo=ET)


def _shown(board, session):
    b = board["price_action"]
    assert (b["state"], b["as_of_session"]) == ("ready", session), b.get("reason")
    assert [r["symbol"] for r in b["strong"]] == ["ZZUP", "ZZUQ"]
    assert [r["symbol"] for r in b["weak"]] == ["ZZDN"]


def _hidden(board, session, expected):
    b = board["price_action"]
    assert (b["state"], b["reason"]) == ("unavailable", PA.REASON_SESSION)
    assert (b["as_of_session"], b["expected_session"]) == (session, expected)
    assert b["strong"] == b["weak"] == []


# --------------------------------------------------------------------------
# off by default
# --------------------------------------------------------------------------
def test_NEG_off_by_default_no_key_no_compute_no_extra_read(monkeypatch, _clean):
    assert PA.PRICE_ACTION_ON is False and PA.enabled() is False
    for f in ("build", "served", "unavailable", "classify"):
        monkeypatch.setattr(PA, f, lambda *a, **k: (_ for _ in ()).throw(AssertionError("computed while off")))
    page = Page(monkeypatch, _clean, _world("2026-10-02"))
    assert "price_action" not in page.open(at(2026, 10, 2, 11, 0))                     # warming
    live = page.open(at(2026, 10, 2, 11, 0, 10))
    assert live["state"] == "ready" and set(live) == T._BOARD_KEYS
    page.open(at(2026, 10, 2, 20, 10))
    closed = page.open(at(2026, 10, 2, 20, 11))
    assert closed["mode"] == HB.MODE_CLOSED and set(closed) == T._BOARD_KEYS
    entry = next(iter(HB._memo.values()))
    assert "price_action" not in entry
    assert set(HB._base_memo) == {("2026-10-02", "full")}                              # the same one key as before
    assert all("price_action" not in v["base"] for v in HB._base_memo.values())


def test_NEG_off_only_true_turns_it_on(monkeypatch):
    for v in (None, 0, 1, "true", "False"):
        monkeypatch.setattr(PA, "PRICE_ACTION_ON", v)
        assert PA.enabled() is False


def test_the_rules_panel_mentions_the_views_only_while_on(monkeypatch):
    off = RI._high_beta_section()
    for text in (PA.RULES, PA.NOTE, PA.SOURCE):
        assert text not in " ".join(off["picks"])
    monkeypatch.setattr(PA, "PRICE_ACTION_ON", True)
    sec = RI._high_beta_section()
    assert len(sec["picks"]) == len(off["picks"]) <= 8
    changed = [(a, b) for a, b in zip(off["picks"], sec["picks"]) if a != b]
    assert len(changed) == 1 and changed[0][1] == " ".join((changed[0][0], PA.RULES, PA.NOTE, PA.SOURCE))


# --------------------------------------------------------------------------
# freshness = the completed session, never the memo's age
# --------------------------------------------------------------------------
def test_live_60s_polls_never_alternate_and_the_developing_bar_is_not_read(monkeypatch, _clean, on):
    page = Page(monkeypatch, _clean, _world("2026-10-01", developing="2026-10-02"))
    t = at(2026, 10, 2, 11, 0)
    page.open(t)
    stale = []
    for i in range(1, 60):
        b = page.open(t + timedelta(seconds=60 * i))
        _shown(b, "2026-10-01")
        stale.append(b["stale"])
    assert any(stale)                                    # the memo did expire under the page, and nothing blinked


def test_closed_opens_every_45_minutes_stay_visible(monkeypatch, _clean, on):
    page = Page(monkeypatch, _clean, _world("2026-10-02"))
    t = at(2026, 10, 3, 10, 0)                           # Saturday
    page.open(t)
    stale = []
    for i in range(1, 6):
        b = page.open(t + timedelta(minutes=45 * i))
        _shown(b, "2026-10-02")
        stale.append(b["stale"])
    assert all(stale[1:])


def test_a_refresh_that_never_lands_or_fails_keeps_the_right_session(monkeypatch, _clean, on):
    page = Page(monkeypatch, _clean, _world("2026-10-01"))
    page.open(at(2026, 10, 2, 11, 0))
    for m in (3, 9, 27):
        _shown(page.open(at(2026, 10, 2, 11, m), warm=False), "2026-10-01")


def test_live_to_after_hours_stays_and_live_to_closed_hides_until_the_new_read(monkeypatch, _clean, on):
    page = Page(monkeypatch, _clean, _world("2026-10-02"))
    page.open(at(2026, 10, 2, 15, 58))
    _shown(page.open(at(2026, 10, 2, 16, 5)), "2026-10-01")
    _shown(page.open(at(2026, 10, 2, 19, 50)), "2026-10-01")
    reads = page.reads
    held = page.open(at(2026, 10, 2, 20, 10), warm=False)                              # inside the base's own hour
    assert held["state"] == "ready" and held["mode"] != HB.MODE_CLOSED                  # Price still draws the held read
    _hidden(held, "2026-10-01", "2026-10-02")
    page.land()
    _shown(page.open(at(2026, 10, 2, 20, 11)), "2026-10-02")
    assert page.reads == reads + 1                       # a fresh read, not the one taken with the bar developing


def test_closed_to_the_next_premarket_then_the_open(monkeypatch, _clean, on):
    page = Page(monkeypatch, _clean, _world("2026-10-02"))
    page.open(at(2026, 10, 2, 21, 0))
    for now in (at(2026, 10, 5, 4, 5), at(2026, 10, 5, 9, 20)):                        # Monday premarket
        _shown(page.open(now), "2026-10-02")
    assert page.open(at(2026, 10, 5, 9, 31))["state"] == "warming"                     # a new session: the board's own rule
    _shown(page.open(at(2026, 10, 5, 9, 32)), "2026-10-02")


def test_half_day_then_the_holiday(monkeypatch, _clean, on):
    page = Page(monkeypatch, _clean, _world("2026-12-24"))
    page.open(at(2026, 12, 24, 11, 0))
    _shown(page.open(at(2026, 12, 24, 11, 1)), "2026-12-23")
    _shown(page.open(at(2026, 12, 24, 14, 0)), "2026-12-23")                           # after the 13:00 close
    _hidden(page.open(at(2026, 12, 24, 20, 10)), "2026-12-23", "2026-12-24")
    _shown(page.open(at(2026, 12, 24, 20, 11)), "2026-12-24")
    for now in (at(2026, 12, 25, 11, 0), at(2026, 12, 26, 11, 0), at(2026, 12, 28, 8, 0)):
        _shown(page.open(now), "2026-12-24")


@pytest.mark.parametrize("mode, session, want", [
    (HB.MODE_LIVE, date(2026, 12, 28), date(2026, 12, 24)), (HB.MODE_AFTER, date(2026, 12, 28), date(2026, 12, 24)),
    (HB.MODE_CLOSED, date(2026, 12, 24), date(2026, 12, 24)), (HB.MODE_LIVE, date(2026, 10, 5), date(2026, 10, 2))])
def test_signal_day(mode, session, want):
    assert HB.signal_day(mode, session) == want


def test_NEG_a_stale_tail_is_unknown_and_a_stale_benchmark_lists_no_name(monkeypatch, _clean, on):
    fr = _world("2026-10-02")
    fr["ZZUQ"] = fr["ZZUQ"].iloc[:-1]
    page = Page(monkeypatch, _clean, fr)
    page.open(at(2026, 10, 3, 10, 0))
    b = page.open(at(2026, 10, 3, 10, 1))["price_action"]
    assert [r["symbol"] for r in b["strong"]] == ["ZZUP"] and b["unknown_reasons"] == {"missing_session": 1}
    HB._memo.clear(), HB._base_memo.clear()
    fr["SPY"] = fr["SPY"].iloc[:-1]
    page.open(at(2026, 10, 3, 10, 2))
    board = page.open(at(2026, 10, 3, 10, 3))
    b = board["price_action"]
    assert (b["state"], b["reason"], b["as_of_session"]) == ("unavailable", "benchmark_missing_session", "2026-10-02")
    assert b["strong"] == b["weak"] == [] and board["state"] == "ready"


def test_NEG_a_failing_classifier_never_breaks_price_and_sales(monkeypatch, _clean, on):
    monkeypatch.setattr(PA, "build", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    page = Page(monkeypatch, _clean, _world("2026-10-02"))
    page.open(at(2026, 10, 3, 10, 0))
    b = page.open(at(2026, 10, 3, 10, 1))
    assert b["state"] == "ready" and b["table"] and set(b) == T._BOARD_KEYS | {"price_action"}
    assert b["price_action"]["reason"] == "classification_unavailable"


# --------------------------------------------------------------------------
# words, and the fixture the page is tested on
# --------------------------------------------------------------------------
def test_NEG_the_served_words_are_watch_only():
    assert [v["label"] for v in PA.VIEWS] == ["Strong price action — watch only", "Weak price action — watch only"]
    assert [v["order"] for v in PA.VIEWS] == ["strongest first", "weakest first"]
    assert PA.NOTE == "Watch only. No validated entry or short edge. Borrow and intraday are not read."
    words = T._strings(BACKEND / "chart_maps" / "high_beta_price_action.py")
    for w in HB.FORBIDDEN_WORDS:
        assert w not in words, w
    assert not re.search(r"(short|long)\s+watch|before\s+short|break\W?down|re\W?test|pre\W?reg|hold\W?out\b|candidate", words)


FIXTURE = (BACKEND.parent / "frontend" / "src" / "components" / "__fixtures__" / "high_beta_price_action_on_2026_12_26.json")


def _rounded(x):
    if isinstance(x, dict):
        return {k: _rounded(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_rounded(v) for v in x]
    return round(x, 2) if isinstance(x, float) else x


def test_the_on_fixture_equals_the_served_block_over_invented_rows():
    frames = {"SPY": frame(), "ZZUP": frame(1.02), "ZZUQ": frame(1.01), "ZZDN": frame(.98), "ZZMX": frame()}
    got = _rounded(PA.served(board(frames, {s: member() for s in (*NAMES, "ZZNO")}), END.isoformat()))
    if os.environ.get("HB_ACTION_FIXTURE_WRITE") == "1":
        FIXTURE.write_text(json.dumps(got, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert got == json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert got["coverage"] == {"listed": 5, "strong": 2, "weak": 1, "mixed": 1, "unknown": 1}
    assert all(r["symbol"].startswith("ZZ") for side in ("strong", "weak") for r in got[side])
