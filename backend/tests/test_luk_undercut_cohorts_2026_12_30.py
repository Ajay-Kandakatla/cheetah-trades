"""chart_maps/luk/undercut_cohorts.py — the two name sources of 🥇 Luk undercut / reclaim (spec luk-undercut §3.5, W2).

Ajay via Dot 2026-12-30: "make Golden Cross existing board … available as an additional research/watchlist cohort …
without manual watch eviction or relaxing Luk gates". Hermetic: synthetic frames, every reader injected, sockets refused.
"""
from __future__ import annotations

import ast
import re
import socket
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from chart_maps import board
from chart_maps import golden_cross_tab as GCT
from chart_maps.gajjala.context import history_window
from chart_maps.luk import constants as LC
from chart_maps.luk import undercut_cohorts as UC
from sepa import prices

ET = ZoneInfo("America/New_York")
S = date(2026, 12, 21)                       # Monday; its last closed session is Friday 12-18
NEXT = date(2026, 12, 22)
LAST = "2026-12-18"
SRC = Path(UC.__file__).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _no_socket(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a test reached for a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", (UC.LUK_PASS, UC.GOLDEN))       # ships (UC.LUK_PASS,): the guards file


# ── a synthetic board ──────────────────────────────────────────────────────────────────────────────────────────
def _market_days(end: str, n: int) -> list:
    from market_hours.reminder import ALL_HOLIDAYS
    out, d = [], pd.Timestamp(end)
    while len(out) < n:
        if d.weekday() < 5 and d.strftime("%Y-%m-%d") not in ALL_HOLIDAYS:
            out.append(d)
        d -= pd.Timedelta(days=1)
    return sorted(out)


def _frame(closes, *, end=LAST, vol=1_000_000.0) -> pd.DataFrame:
    c = np.asarray(closes, dtype=float)
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": vol},
                        index=pd.DatetimeIndex(_market_days(end, len(c))))


BASE = np.r_[np.linspace(150.0, 80.0, 250), np.linspace(80.0, 160.0, 150)]


def _cross_index() -> int:
    c = pd.Series(BASE)
    f, s = c.rolling(GCT.SMA_FAST).mean().round(4), c.rolling(GCT.SMA_SLOW).mean().round(4)
    ups = [i for i in range(GCT.SMA_SLOW, len(c)) if f[i] > s[i] and f[i - 1] <= s[i - 1]]
    assert len(ups) == 1
    return ups[0]


CX = _cross_index()


def _crossed(ago: int, *, end=LAST, vol=1_000_000.0) -> pd.DataFrame:
    """A name whose one up-cross was `ago` sessions before `end`."""
    return _frame(BASE[:CX + 1 + ago], end=end, vol=vol)


def _universe() -> dict:
    return {"OLDX": _crossed(3), "NEWX": _crossed(0), "THIN": _crossed(1, vol=1_000.0),
            "PAST": _crossed(GCT.CROSS_WINDOW_SESSIONS), "FLAT": _frame([100.0] * 300),
            "BABY": _frame([100.0] * 50), "LATE": _crossed(0, end="2026-12-17")}


def _members(frames: dict, session=S, *, extra=()) -> dict:
    return UC.golden_members(session, universe_fn=lambda u: list(frames) + list(extra),
                             frames_fn=lambda syms: {s: frames[s] for s in syms if s in frames})


def _names(doc) -> list:
    return UC.cohort(UC.GOLDEN, members=doc)


# ── golden_members ─────────────────────────────────────────────────────────────────────────────────────────────
def test_membership_is_the_boards_own_build_order_and_floor():
    frames = _universe()
    doc = _members(frames)
    built = GCT.build("full", S, universe_fn=lambda u: list(frames), frames_fn=lambda syms: frames)
    tier = board.default_min_tier(GCT.TAB_KEY)
    want = [r["symbol"] for r in GCT.rank(built) if board.passes_liquidity(r["adv50"], tier)]
    assert _names(doc) == want == ["NEWX", "OLDX"]
    assert set(built["rows"]) - set(want) == {"THIN"}, "fired, but under the board's floor"


def test_the_members_doc_is_the_frozen_shape_with_the_boards_counts():
    doc = _members(_universe(), extra=["GONE"])
    assert set(doc) == {"_id", "rec", "schema", "date", "cohort", "as_of", "built_at", "scanned_n", "stale_n", "no_bars_n",
                        "short_history_n", "fired_n", "floor_usd", "members"}
    assert (doc["_id"], doc["rec"], doc["schema"]) == ("members|golden_cross|2026-12-21", "members", 1)
    assert (doc["date"], doc["as_of"], doc["cohort"]) == ("2026-12-21", LAST, "golden_cross")
    assert (doc["scanned_n"], doc["stale_n"], doc["no_bars_n"], doc["short_history_n"], doc["fired_n"]) == (8, 1, 1, 1, 3)
    assert doc["floor_usd"] == board.LIQ_TIERS[board.default_min_tier(GCT.TAB_KEY)]
    assert doc["members"][0] == {"symbol": "NEWX", "cross_date": LAST, "sessions_ago": 0}
    assert doc["built_at"].tzinfo is timezone.utc


def test_the_floor_follows_the_board_not_a_copy(monkeypatch):
    monkeypatch.setitem(board.TAB_DEFAULT_MIN_TIER, GCT.TAB_KEY, "any")
    doc = _members(_universe())
    assert "THIN" in _names(doc) and doc["floor_usd"] == 0


def test_a_name_that_stops_crossing_leaves_and_a_new_one_joins():
    before = _names(_members({"AAA": _crossed(4), "BBB": _frame([100.0] * 300)}))
    after = _names(_members({"AAA": _crossed(5, end="2026-12-21"), "BBB": _crossed(0, end="2026-12-21")}, NEXT))
    assert before == ["AAA"] and after == ["BBB"]


def test_negative_todays_unfinished_bar_makes_no_member():
    assert _names(_members({"AAA": _crossed(0, end="2026-12-21")}, S)) == []


def test_negative_a_failed_build_raises_never_an_empty_list():
    with pytest.raises(RuntimeError):
        UC.golden_members(S, universe_fn=lambda u: ["AAA"], frames_fn=lambda syms: {})

    def boom(syms):
        raise ConnectionError("no mongo")
    with pytest.raises(ConnectionError):
        UC.golden_members(S, universe_fn=lambda u: ["AAA"], frames_fn=boom)


def test_the_full_universe_is_asked_and_only_saved_bars_are_read(monkeypatch):
    asked = []
    monkeypatch.setattr(prices, "bulk_cached_frames", lambda syms: asked.append(list(syms)) or {"AAA": _crossed(0)})
    doc = UC.golden_members(S, universe_fn=lambda u: asked.append(u) or ["AAA"])
    assert asked == ["full", ["AAA"]] and _names(doc) == ["AAA"]


# ── C6: old saved bars ─────────────────────────────────────────────────────────────────────────────────────────
def test_C6_an_all_stale_universe_is_zero_members_then_the_rebuild_lists_them():
    stale = {"AAA": _crossed(0, end="2026-12-17"), "BBB": _crossed(1, end="2026-12-17")}
    doc = _members(stale)
    assert doc["members"] == [] and doc["stale_n"] == doc["scanned_n"] == 2
    later = doc["built_at"] + timedelta(seconds=GCT.MEMO_TTL_SEC)
    assert UC.needs_build(doc, later)
    fresh = _members({"AAA": _crossed(0), "BBB": _crossed(1)})
    assert _names(fresh) == ["AAA", "BBB"] and fresh["stale_n"] == 0 and not UC.needs_build(fresh, later)


def test_needs_build_by_age_and_stale_count():
    built = datetime(2026, 12, 21, 9, 1, tzinfo=timezone.utc)
    at = lambda sec: (built + timedelta(seconds=sec)).astimezone(ET)                            # noqa: E731
    ttl = GCT.MEMO_TTL_SEC
    assert UC.needs_build(None, at(0)) and UC.needs_build({}, at(0))
    assert not UC.needs_build({"stale_n": 0, "built_at": built}, at(10 * ttl))
    old = {"stale_n": 8, "built_at": built}
    assert [UC.needs_build(old, at(s)) for s in (0, ttl - 1, ttl, ttl + 1)] == [False, False, True, True]


def test_needs_build_reads_a_naive_mongo_time_as_utc():
    doc = {"stale_n": 8, "built_at": datetime(2026, 12, 21, 14, 0)}                             # 09:00 ET
    assert not UC.needs_build(doc, datetime(2026, 12, 21, 9, 59, tzinfo=ET))
    assert UC.needs_build(doc, datetime(2026, 12, 21, 10, 0, tzinfo=ET))
    assert UC.needs_build(doc, datetime(2026, 12, 21, 10, 0)), "a naive now is the ET wall clock"


# ── cohort / tags ──────────────────────────────────────────────────────────────────────────────────────────────
DOC = {"members": [{"symbol": "BBB"}, {"symbol": "CCC"}]}


def test_the_keys():
    assert (UC.LUK_PASS, UC.GOLDEN) == ("luk_pass", "golden_cross")


def test_each_cohort_reads_its_own_source_only():
    frames = {"AAA": object(), "BBB": object()}
    assert UC.cohort("luk_pass", frames=frames, members=DOC) == ["AAA", "BBB"]
    assert UC.cohort("golden_cross", frames=frames, members=DOC) == ["BBB", "CCC"]
    assert list(frames) == ["AAA", "BBB"] and len(DOC["members"]) == 2, "read, never changed"


def test_membership_is_read_again_each_time():
    frames = {"AAA": object()}
    assert UC.cohort("luk_pass", frames=frames) == ["AAA"]
    frames.pop("AAA"), frames.update(DDD=object())
    assert UC.cohort("luk_pass", frames=frames) == ["DDD"]


def test_negative_a_missing_source_is_empty_and_an_unknown_key_raises():
    assert UC.cohort("luk_pass") == UC.cohort("golden_cross") == UC.cohort("golden_cross", members={"members": []}) == []
    for bad in ("high_beta", "", None):
        with pytest.raises(ValueError):
            UC.cohort(bad, frames={"AAA": 1}, members=DOC)
        with pytest.raises(ValueError):
            UC.tags({bad: ["AAA"]})


def test_an_overlap_carries_both_tags_in_the_constants_order():
    got = UC.tags({"golden_cross": ["BBB", "CCC"], "luk_pass": ["AAA", "BBB", "BBB"]})
    assert got == {"AAA": ["luk_pass"], "BBB": ["luk_pass", "golden_cross"], "CCC": ["golden_cross"]}


def test_the_tag_order_follows_the_constant(monkeypatch):
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", ("golden_cross", "luk_pass"))
    assert UC.tags({"luk_pass": ["BBB"], "golden_cross": ["BBB"]}) == {"BBB": ["golden_cross", "luk_pass"]}


def test_negative_no_names_no_tags():
    assert UC.tags({}) == {} and UC.tags({"luk_pass": [], "golden_cross": None}) == {}


# ── extra_frames ───────────────────────────────────────────────────────────────────────────────────────────────
def _minutes(d=S, until=(10, 0)) -> pd.DataFrame:
    idx = pd.date_range(pd.Timestamp(datetime(d.year, d.month, d.day, 9, 30), tz=ET),
                        pd.Timestamp(datetime(d.year, d.month, d.day, *until), tz=ET), freq="1min", inclusive="left")
    return pd.DataFrame({"open": 10.0, "high": 10.1, "low": 9.9, "close": 10.0, "volume": 100.0, "session": "rth"},
                        index=idx.tz_convert("UTC").tz_localize(None))


class Loader:
    def __init__(self, out=_minutes):
        self.calls, self.out = [], out

    def __call__(self, sym, day, **kw):
        self.calls.append((sym, day))
        return self.out()


def at(hh, mm, ss=0):
    return datetime(S.year, S.month, S.day, hh, mm, ss, tzinfo=ET)


@pytest.fixture
def bars_on(monkeypatch):
    monkeypatch.setattr(LC, "LUK_UNDERCUT_GOLDEN_BARS_ON", True)


def test_flag_off_as_shipped_never_calls_the_loader():
    ld = Loader()
    assert LC.LUK_UNDERCUT_GOLDEN_BARS_ON is False
    assert UC.extra_frames(["AAA"], S, at(10, 1), load_day=ld, budget_sec=60) == ({}, None) and ld.calls == []


def test_flag_on_one_request_per_missing_name_session_day_only(bars_on):
    ld, loaded = Loader(), {"BBB": object()}
    missing = [s for s in _names({"members": [{"symbol": s} for s in ("AAA", "BBB", "CCC")]}) if s not in loaded]
    frames, stats = UC.extra_frames(missing + ["AAA"], S, at(10, 1), load_day=ld, budget_sec=60)
    assert sorted(ld.calls) == [("AAA", S), ("CCC", S)], "none for the name the pass already loaded, no past day"
    assert stats == {"asked": 2, "loaded": 2, "no_bars": 0, "failed": 0, "over_budget": 0}
    assert set(frames) == {"AAA", "CCC"} and list(frames["AAA"].by) == ["1m", "5m", "60m"]
    assert all(len(frames["AAA"].by[tf].today) for tf in ("1m", "5m", "60m"))


def test_negative_nothing_missing_is_no_call(bars_on):
    ld = Loader()
    frames, stats = UC.extra_frames([], S, at(10, 1), load_day=ld, budget_sec=60)
    assert frames == {} and ld.calls == [] and stats["asked"] == 0


def test_negative_before_the_open_or_without_budget_is_no_call(bars_on):
    ld = Loader()
    for now, budget in ((at(9, 29, 59), 60), (at(4, 1), 60), (at(10, 1), 0), (at(10, 1), -3.0),
                        (datetime(2026, 12, 21, 13, 0, tzinfo=timezone.utc), 60)):              # 08:00 ET
        assert UC.extra_frames(["AAA"], S, now, load_day=ld, budget_sec=budget) == ({}, None)
    assert ld.calls == []
    UC.extra_frames(["AAA"], S, at(9, 30), load_day=ld, budget_sec=60)
    assert ld.calls == [("AAA", S)], "09:30 itself is not before the open"


def test_negative_one_failing_and_one_empty_name_are_counted_not_loaded(bars_on):
    def ld(sym, day, **kw):
        if sym == "BAD":
            raise TimeoutError("provider")
        return None if sym == "NONE" else _minutes()
    frames, stats = UC.extra_frames(["BAD", "NONE", "AAA"], S, at(10, 1), load_day=ld, budget_sec=60)
    assert list(frames) == ["AAA"]
    assert stats == {"asked": 3, "loaded": 1, "no_bars": 1, "failed": 1, "over_budget": 0}


def test_today_only_passes_the_session_day_through_and_answers_none_for_any_other():
    ld = Loader(out=lambda: "bars")
    load = UC.today_only(ld, S)
    assert load("AAA", S, force=True) == "bars"
    assert [load("AAA", d) for d in history_window(S, 10)] == [None] * 10
    assert load("AAA", NEXT) is None and ld.calls == [("AAA", S)]


# ── source guards on this module ───────────────────────────────────────────────────────────────────────────────
BANNED_MODULES = re.compile(r"gajjala_watch|common_watch|watch_?list|\bstars?\b|luk\.(alerts|screens|short_gate)\b"
                            r"|\btrading\b|\bpush\b|\brequests\b|\bpymongo\b", re.I)
BANNED_NAMES = re.compile(r"(?i:seat|evict|shortlist)|CAP|(?:^|_)cap(?:_|$)|insert|update_one|replace_one|delete")
TICKER = re.compile(r"^[A-Z]{1,5}(?:[.\-][A-Z])?$")


def _imports(src: str) -> list:
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            out += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = ("chart_maps.luk" + ("." + n.module if n.module else "")) if n.level else (n.module or "")
            out += [f"{base}.{a.name}" for a in n.names]
    return out


def _identifiers(src: str) -> list:
    out = []
    for n in ast.walk(ast.parse(src)):
        out += [v for v in (getattr(n, "id", None), getattr(n, "attr", None), getattr(n, "arg", None),
                            getattr(n, "name", None)) if isinstance(v, str)]
    return out


def _tickers(src: str) -> list:
    return [n.value for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and TICKER.match(n.value)]


def test_this_module_reaches_no_watch_list_no_sender_and_no_order_path():
    assert [m for m in _imports(SRC) if BANNED_MODULES.search(m)] == []
    assert [i for i in _identifiers(SRC) if BANNED_NAMES.search(i)] == []


def test_this_module_types_no_ticker():
    assert _tickers(SRC) == []


@pytest.mark.parametrize("src", ["from chart_maps.gajjala_watch import store", "from . import screens",
                                 "from .alerts import x", "from . import short_gate", "import trading.engine",
                                 "from push import hooks", "from common_watch import core"])
def test_negative_the_import_guard_bites(src):
    assert [m for m in _imports(src) if BANNED_MODULES.search(m)]


def test_negative_the_name_and_ticker_guards_bite():
    for src in ("seat_name(1)", "x.evict()", "LC.LUK_SHORTLIST_MAX", "WATCH_CAP = 1"):
        assert [i for i in _identifiers(src) if BANNED_NAMES.search(i)], src
    assert _tickers('X = ["RKT", "BRK.B"]') == ["RKT", "BRK.B"]
