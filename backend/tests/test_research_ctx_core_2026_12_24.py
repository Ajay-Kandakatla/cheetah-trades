"""Research context WP-1 core (spec 2026-12-24 §2.1, §2.2, §2.7, §5): constants, schema, sessions, readonly.

Negatives first-class: unlisted reasons, score leaks, NaN / inf, stored-stamp days, the half-day finality rule,
calendar windows across Christmas and a Monday holiday, dates outside the tables, writes through ReadDb.
"""
from __future__ import annotations

import math
import re
import subprocess
import sys
from datetime import date, datetime, time, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from research_context import constants as C
from research_context import readonly as RO
from research_context import schema as S
from research_context import sessions as SS
from tests._research_ctx_fakes import FakeColl, FakeDb, daily_frame, et_dt, et_epoch, market_days, meta, utc_dt

BACKEND = Path(__file__).resolve().parents[1]


def _f(value, **kw):
    kw.setdefault("kind", "measured")
    kw.setdefault("source", "test")
    kw.setdefault("as_of", "2026-12-23")
    return S.field("x.y", value, **kw)


# ── constants ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_public_constant_is_tagged():
    public = {n for n in vars(C) if re.fullmatch(r"[A-Z][A-Z0-9_]*", n)} - {"TAGS"}
    missing = sorted(public - set(C.TAGS))
    assert not missing, missing
    assert set(C._LAZY) <= set(C.TAGS)
    extra = sorted(set(C.TAGS) - public - set(C._LAZY))
    assert not extra, extra
    for name, tag in C.TAGS.items():
        assert re.match(r"^(MINE|HYP|SPEC|SOURCE) ", tag), (name, tag)


def test_mine_numbers_are_tagged_mine():
    for name in ("BETA_SESSIONS", "PRIOR_LEADER_SESSIONS", "WK_FB_MAX_WEEKS_SINCE", "RVOL_SAME_CLOCK_SESSIONS",
                 "RVOL_SAME_CLOCK_MIN_SESSIONS", "QUOTE_MAX_AGE_SEC", "MATCH_MIN_FOUND", "CUT_MIN_ROWS",
                 "COVERAGE_MIN_ARM", "COVERAGE_MAX_NULL", "RECORDING_ONLY_GAP_R", "SLIP_DEPTH_MULT",
                 "SLIP_VOLUME_MULT", "FILL_QUOTE_WAIT_SEC", "CLUSTER_INFLATION_GUESS", "TESTS"):
        assert C.TAGS[name].startswith("MINE"), name
    for name in ("HORIZONS_MIN", "LUK_HORIZON_SESSIONS", "MAIN_BENCHMARK", "SECTOR_ETF_OVERRIDES"):
        assert C.TAGS[name].startswith("HYP"), name


def test_imported_constants_equal_their_sources():
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala_watch import constants as GWC
    from rotation import tracker
    from scalping import costs
    from scripts import gajjala_study as GS
    assert C.BAR_SETTLE_SEC == GC.BAR_SETTLE_SEC == 30
    assert C.PSY_LEVELS == GC.PSY_LEVELS
    assert C.LEDGER_R_MULT == GC.LEDGER_R_MULT
    assert C.APLUS_WINNER_PCT == GWC.RUNNERS_SEAT_APLUS_PCT
    assert C.PEERS_MIN == tracker.MIN_COHORT_N == 8
    assert C.SENS_FIXED_BPS_PER_SIDE == costs.DEFAULT_SLIPPAGE_BPS_PER_SIDE
    assert C.MIN_CLUSTERS == GS.MIN_CLUSTERS
    assert C.BOOT_DRAWS == GS.BOOT_DRAWS
    assert C.CI_PCT == GS.CI_PCT
    with pytest.raises(AttributeError):
        C.NOT_A_CONSTANT                                            # noqa: B018


def test_constants_shape():
    assert C.RC_VERSION == "rc1"
    assert len(C.NULL_REASONS) == len(set(C.NULL_REASONS)) == 32
    assert "cost_unknown" in C.NULL_REASONS and "subjective_not_measured" in C.NULL_REASONS
    assert C.CALENDAR_FIRST_YEAR == 2025 and C.CALENDAR_FIRST_DAY == date(2025, 1, 1)
    assert C.EXCESS_WINDOWS == (5, 20)
    assert C.HORIZONS_MIN == (5, 15, 30, 60) and C.LUK_HORIZON_SESSIONS == (1, 5, 10)
    assert C.FILL_DELAY_QUANTILES == (10, 25, 50, 75, 90)
    assert C.CAPTURE_MODE_BUILT == "rebuilt"
    assert sum(len(v) for v in C.TESTS.values()) == 8


def test_constants_import_stays_light():
    code = ("import sys, research_context.constants; "
            "print(int('scripts.gajjala_study' in sys.modules), int('pymongo' in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "0 0"


def test_no_app_module_imports_research_context():
    hits = []
    pat = re.compile(r"^\s*(from|import)\s+research_context\b", re.M)
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND).as_posix()
        if rel.startswith((".venv/", "research_context/", "tests/", "scripts/")) or "/site-packages/" in rel:
            continue
        if pat.search(p.read_text(encoding="utf-8", errors="ignore")):
            hits.append(rel)
    assert hits == []


# ── schema.field ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_field_shape_ok():
    f = _f(1.25, inputs={"a": 1}, as_of=datetime(2026, 12, 23, 21, 0, tzinfo=timezone.utc))
    assert f == {"value": 1.25, "state": "ok", "kind": "measured", "reason": None, "source": "test",
                 "as_of": "2026-12-23T21:00:00+00:00", "inputs": {"a": 1}, "def": "x.y@rc1"}
    assert S.is_field(f)


def test_field_null_needs_a_listed_reason():
    f = _f(None, reason="missing_anchor")
    assert f["state"] == "null" and f["value"] is None and f["reason"] == "missing_anchor"
    assert S.is_field(f)
    with pytest.raises(S.SchemaError):
        _f(None)
    with pytest.raises(S.SchemaError):
        _f(None, reason="no_data")
    with pytest.raises(S.SchemaError):
        _f(None, reason="Missing_Anchor")


def test_every_listed_reason_is_accepted():
    for r in C.NULL_REASONS:
        kind = "subjective" if r == "subjective_not_measured" else "measured"
        assert _f(None, reason=r, kind=kind)["reason"] == r


def test_valued_field_cannot_carry_a_null_reason():
    with pytest.raises(S.SchemaError):
        _f(0.3, reason="stale")
    assert _f(True, reason="first halt after P")["reason"] == "first halt after P"
    with pytest.raises(S.SchemaError):
        _f(True, reason="  ")


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), np.float64("nan"), np.inf])
def test_non_finite_becomes_null_with_the_callers_reason(bad):
    f = _f(bad, reason="zero_median")
    assert f["value"] is None and f["state"] == "null" and f["reason"] == "zero_median"
    with pytest.raises(S.SchemaError):
        _f(bad)
    with pytest.raises(S.SchemaError):
        _f(bad, reason="infinite")


def test_nested_non_finite_and_numpy_are_cleaned():
    f = _f({"ema9": np.float64(1.5), "dist": float("nan"), "n": np.int64(3), "ok": np.bool_(True),
            "arr": np.array([1.0, np.nan])}, inputs={"x": float("inf"), "t": (1, 2)})
    assert f["value"] == {"ema9": 1.5, "dist": None, "n": 3, "ok": True, "arr": [1.0, None]}
    assert type(f["value"]["n"]) is int and type(f["value"]["ok"]) is bool
    assert f["inputs"] == {"x": None, "t": [1, 2]}
    assert _f(np.int64(7))["value"] == 7
    assert _f(pd.NaT, reason="missing_end")["state"] == "null"


def test_flags_false_is_a_value_none_is_unknown():
    f = _f(False, kind="derived", reason="no weekly failed breakout in the window")
    assert f["value"] is False and f["state"] == "ok"
    u = _f(None, kind="derived", reason="short_history")
    assert u["value"] is None and u["state"] == "null"


def test_subjective_is_always_null():
    f = S.field("gg.clean_look", None, kind="subjective", source="GG by eye", as_of=None)
    assert f["value"] is None and f["reason"] == "subjective_not_measured" and f["state"] == "null"
    with pytest.raises(S.SchemaError):
        S.field("gg.clean_look", True, kind="subjective", source="x", as_of=None)
    with pytest.raises(S.SchemaError):
        S.field("gg.clean_look", None, kind="subjective", source="x", as_of=None, reason="stale")


def test_field_argument_refusals():
    with pytest.raises(S.SchemaError):
        _f(1.0, kind="guess")
    with pytest.raises(S.SchemaError):
        _f(1.0, source="")
    with pytest.raises(S.SchemaError):
        S.field("", 1.0, kind="measured", source="s", as_of=None)
    with pytest.raises(S.SchemaError):
        _f(1.0, as_of=True)
    with pytest.raises(S.SchemaError):
        _f(1.0, as_of=12345)
    with pytest.raises(S.SchemaError):
        _f(1.0, inputs=[1, 2])
    with pytest.raises(S.SchemaError):
        _f(object())
    with pytest.raises(S.SchemaError):
        _f(1.0, def_version="v2")
    assert _f(1.0, def_version="rc2")["def"] == "x.y@rc2"
    assert _f(1.0, as_of=date(2026, 12, 23))["as_of"] == "2026-12-23"


# ── §2.7 no score ─────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("row", [
    {"x": {"value": 1, "cut": 0.3}},
    {"x": {"cut_value": 0.3}},
    {"gg.score": 1},
    {"meta": {"n_true": 3}},
    {"flags": [{"true_count": 2}]},
    {"verdict": "x"},
    {"x": {"value": "kept"}},
    {"x": {"value": "DROPPED"}},
    {"x": {"value": "filtered out"}},
    {"x": {"inputs": {"arm": "keep"}}},
    {"x": {"value": "EDGE"}},
    {"x": {"value": "COST EFFECT"}},
    {"x": {"value": "TOO_SMALL"}},
    {"x": {"value": ["ok", "INVERTED"]}},
    {"summary": "PAYS"},
])
def test_check_row_refuses_score_material(row):
    with pytest.raises(S.ScoreLeak):
        S.check_row(row)


def test_field_refuses_score_material():
    with pytest.raises(S.ScoreLeak):
        S.field("luk.verdict", None, kind="derived", source="s", as_of=None, reason="stale")
    with pytest.raises(S.ScoreLeak):
        _f("kept")
    with pytest.raises(S.ScoreLeak):
        _f({"grade": "A"})
    with pytest.raises(S.ScoreLeak):
        _f(1.0, inputs={"cut": 0.5})


def test_check_row_allows_tickers_and_plain_words():
    row = {"symbol": "PAYS", "event_id": "gg:alert:EDGE-1", "sector.etf": {"value": "XLK"},
           "peers": ["EDGE", "PAYS", "NULL"], "x": {"value": "null", "state": "null"},
           "note": C.RESEARCH_ONLY_LINE, "peers.dropped": {"value": 2}, "y": {"value": "Edge case"}}
    assert S.check_row(row) is row
    assert S.field("peers.dropped", 2, kind="measured", source="s", as_of=None)["value"] == 2


# ── sessions.window ───────────────────────────────────────────────────────────────────────────────────────────────
def test_window_across_christmas():
    assert SS.window(date(2026, 12, 28), 5) == (date(2026, 12, 17), date(2026, 12, 24))
    assert SS.window(date(2026, 12, 24), 5) == (date(2026, 12, 16), date(2026, 12, 23))
    assert SS.window(date(2025, 12, 26), 1) == (date(2025, 12, 23), date(2025, 12, 24))
    a, e = SS.window(date(2026, 12, 28), 20)
    assert e == date(2026, 12, 24) and len(market_days(e, 21)) == 21 and market_days(e, 21)[0] == a


def test_window_across_a_monday_holiday():
    assert SS.window(date(2026, 1, 20), 5) == (date(2026, 1, 9), date(2026, 1, 16))      # MLK 01-19
    assert SS.window(date(2026, 1, 21), 1) == (date(2026, 1, 16), date(2026, 1, 20))
    assert SS.window("2026-09-08", 1) == (date(2026, 9, 3), date(2026, 9, 4))           # Labor Day 09-07


@pytest.mark.parametrize("D,n", [
    (date(2024, 12, 31), 5), (date(2025, 1, 3), 5), (date(2028, 1, 3), 5), (date(2026, 12, 26), 5),
    (date(2026, 12, 25), 5), (date(2026, 12, 24), 0), (date(2026, 12, 24), -1), (date(2026, 12, 24), True),
    (date(2026, 12, 24), 5.0), (datetime(2026, 12, 24, 10, 0), 5), ("not a day", 5), (None, 5),
])
def test_window_refusals(D, n):
    with pytest.raises(SS.CalendarError):
        SS.window(D, n)


def test_calendar_helpers():
    assert SS.close_et(date(2026, 12, 24)).time() == time(13, 0)
    assert SS.close_et(date(2026, 12, 23)).time() == time(16, 0)
    assert SS.is_half_day("2026-12-24") and not SS.is_half_day("2026-12-23")
    assert SS.is_session(date(2026, 12, 24)) and not SS.is_session(date(2026, 12, 25))
    with pytest.raises(SS.CalendarError):
        SS.is_session(date(2024, 7, 1))


# ── sessions.closed_daily ─────────────────────────────────────────────────────────────────────────────────────────
D28 = date(2026, 12, 28)


@pytest.mark.parametrize("hour", [0, 2, 4, 5])
def test_stored_stamp_hours_give_the_stored_day(hour):
    days = market_days(date(2026, 12, 23), 5)
    fr = daily_frame(days, stamp_hour=hour)
    out = SS.closed_daily(meta(fr, et_epoch(2026, 12, 23, 17, 0)), date(2026, 12, 24))
    assert out["reason"] is None and out["closed_basis"] == C.CLOSED_BASIS_AFTER_CLOSE
    assert SS.stored_day(out["frame"].index[-1]) == date(2026, 12, 23)
    assert len(out["frame"]) == 5


def test_aware_utc_0200_stamp_is_not_converted_to_et():
    days = market_days(date(2026, 12, 24), 5)
    fr = daily_frame(days, stamp_hour=2, tz="UTC")              # 12-24 02:00Z would be 12-23 21:00 in ET
    assert SS.stored_day(fr.index[-1]) == date(2026, 12, 24)
    out = SS.closed_daily(meta(fr, et_epoch(2026, 12, 24, 12, 0)), date(2026, 12, 24))
    assert out["closed_basis"] == C.CLOSED_BASIS_NOT_PROVABLE
    assert SS.stored_day(out["frame"].index[-1]) == date(2026, 12, 23)


def test_half_day_bar_cached_before_close_is_refused_after_settle_accepted():
    days = market_days(date(2026, 12, 24), 30)
    fr = daily_frame(days)
    for h, m, s in ((12, 28, 0), (13, 0, 0), (13, 0, 29)):
        out = SS.closed_daily(meta(fr, et_epoch(2026, 12, 24, h, m, s)), D28)
        assert out["frame"] is None and out["reason"] == "bar_not_final", (h, m, s)
    for h, m, s in ((13, 0, 30), (13, 0, 31), (16, 45, 0)):
        out = SS.closed_daily(meta(fr, et_epoch(2026, 12, 24, h, m, s)), D28)
        assert out["reason"] is None and out["closed_basis"] == C.CLOSED_BASIS_AFTER_CLOSE, (h, m, s)
        assert len(out["frame"]) == 30


def test_full_day_settle_rule():
    fr = daily_frame(market_days(date(2026, 12, 23), 10))
    assert SS.closed_daily(meta(fr, et_epoch(2026, 12, 23, 16, 0, 29)), date(2026, 12, 24))["reason"] == "bar_not_final"
    assert SS.closed_daily(meta(fr, et_epoch(2026, 12, 23, 13, 5)), date(2026, 12, 24))["reason"] == "bar_not_final"
    ok = SS.closed_daily(meta(fr, et_epoch(2026, 12, 23, 16, 0, 30)), date(2026, 12, 24))
    assert ok["reason"] is None and ok["closed_basis"] == C.CLOSED_BASIS_AFTER_CLOSE


def test_bar_dated_D_is_cut_and_the_last_kept_bar_is_not_provable():
    days = market_days(date(2026, 12, 24), 10)
    fr = daily_frame(days)
    out = SS.closed_daily(meta(fr, et_epoch(2026, 12, 24, 11, 0)), date(2026, 12, 24))
    assert out["reason"] is None and out["closed_basis"] == C.CLOSED_BASIS_NOT_PROVABLE
    assert [SS.stored_day(t) for t in out["frame"].index] == days[:-1]


def test_later_bars_change_nothing():
    days = market_days(date(2026, 12, 31), 15)
    full = daily_frame(days, closes=[10.0 + i for i in range(15)])
    cut_at = days.index(date(2026, 12, 23)) + 1
    short = full.iloc[:cut_at + 1]                                   # through 12-24 only
    a = SS.closed_daily(meta(short, et_epoch(2026, 12, 24, 15, 0)), date(2026, 12, 24))
    b = SS.closed_daily(meta(full, et_epoch(2026, 12, 31, 20, 0)), date(2026, 12, 24))
    pd.testing.assert_frame_equal(a["frame"], b["frame"])
    assert a["closed_basis"] == b["closed_basis"] == C.CLOSED_BASIS_NOT_PROVABLE


@pytest.mark.parametrize("m", [
    None, {}, meta(None, 1.0), meta(daily_frame([]), et_epoch(2026, 12, 23, 17)),
    meta(daily_frame([date(2026, 12, 22)]), 0), meta(daily_frame([date(2026, 12, 22)]), None),
    meta(daily_frame([date(2026, 12, 22)]), True), meta(daily_frame([date(2026, 12, 22)]), float("nan")),
    meta(daily_frame([date(2026, 12, 22)]), "1766530000"),
])
def test_bad_meta_is_no_cached_frame(m):
    out = SS.closed_daily(m, date(2026, 12, 24))
    assert out == {"frame": None, "reason": "no_cached_frame", "closed_basis": None}


def test_unsorted_or_duplicate_days_are_refused():
    fr = daily_frame([date(2026, 12, 22), date(2026, 12, 21)])
    assert SS.closed_daily(meta(fr, et_epoch(2026, 12, 23, 17)), date(2026, 12, 24))["reason"] == "no_cached_frame"
    a = daily_frame([date(2026, 12, 22)], stamp_hour=2)
    b = daily_frame([date(2026, 12, 22)], stamp_hour=5)
    dup = pd.concat([a, b])
    assert SS.closed_daily(meta(dup, et_epoch(2026, 12, 23, 17)), date(2026, 12, 24))["reason"] == "no_cached_frame"


def test_no_bar_before_D_is_short_history():
    fr = daily_frame([date(2026, 12, 24)])
    out = SS.closed_daily(meta(fr, et_epoch(2026, 12, 24, 17)), date(2026, 12, 24))
    assert out == {"frame": None, "reason": "short_history", "closed_basis": None}


def test_closed_daily_refuses_days_outside_the_tables():
    fr = daily_frame([date(2024, 12, 30), date(2024, 12, 31)])
    with pytest.raises(SS.CalendarError):
        SS.closed_daily(meta(fr, et_epoch(2025, 1, 2, 17)), date(2024, 12, 31))
    out = SS.closed_daily(meta(fr, et_epoch(2025, 1, 2, 17)), date(2025, 1, 2))
    assert out["frame"] is None and out["reason"] == "bar_not_final"     # a 2024 day can never be proven final


# ── sessions.known_by ─────────────────────────────────────────────────────────────────────────────────────────────
T = et_dt(2026, 12, 24, 11, 5)


def test_known_by_moments():
    assert SS.known_by(et_dt(2026, 12, 24, 11, 4, 59), T)
    assert SS.known_by(T, T)
    assert not SS.known_by(et_dt(2026, 12, 24, 11, 5, 1), T)
    assert SS.known_by(et_epoch(2026, 12, 24, 11, 0), T)
    assert SS.known_by(et_epoch(2026, 12, 24, 11, 0) * 1000, T)
    assert not SS.known_by(et_epoch(2026, 12, 24, 11, 6) * 1000, T)


def test_known_by_parses_offsets_never_sorts_text():
    late = "2026-12-24T11:30:00-05:00"                              # = 16:30Z, after T (16:05Z)
    assert not SS.known_by(late, "2026-12-24T16:05:00Z")
    assert late < "2026-12-24T16:05:00Z"                             # text order would have said known
    assert SS.known_by("2026-12-24T16:04:00+00:00", "2026-12-24T11:05:00-05:00")


def test_known_by_naive_is_utc():
    assert not SS.known_by(datetime(2026, 12, 24, 16, 6), T)         # naive UTC 16:06 = 11:06 ET
    assert SS.known_by(datetime(2026, 12, 24, 16, 4), T)


def test_known_by_date_only_waits_for_the_next_et_day():
    assert SS.known_by(date(2026, 12, 23), T)
    assert SS.known_by("2026-12-23", T)
    assert not SS.known_by(date(2026, 12, 24), T)
    assert not SS.known_by("2026-12-24", et_dt(2026, 12, 24, 23, 59))
    assert not SS.known_by(datetime(2026, 12, 24), et_dt(2026, 12, 24, 20, 0))   # naive midnight = a day
    assert not SS.known_by("2026-12-24T00:00:00", et_dt(2026, 12, 24, 20, 0))
    assert SS.known_by(datetime(2026, 12, 24), et_dt(2026, 12, 25, 0, 1))


@pytest.mark.parametrize("bad", [None, "", "garbage", True, float("nan"), 0, -5, object(), pd.NaT])
def test_known_by_unreadable_as_of_is_false(bad):
    assert SS.known_by(bad, T) is False


@pytest.mark.parametrize("badT", [None, "garbage", "2026-12-24", True])
def test_known_by_needs_a_moment_T(badT):
    with pytest.raises(ValueError):
        SS.known_by(et_dt(2026, 12, 24, 10), badT)


def test_parse_ts():
    assert SS.parse_ts("2026-12-24T16:05:00Z") == utc_dt(2026, 12, 24, 16, 5)
    assert SS.parse_ts("2026-12-24") is None
    assert SS.parse_ts(float("inf")) is None


# ── readonly.ReadDb ───────────────────────────────────────────────────────────────────────────────────────────────
def _db():
    return FakeDb({"gajjala_alerts": [{"_id": "a", "symbol": "NTZ", "n": 1}, {"_id": "b", "symbol": "GDX", "n": 2}]})


def test_reads_pass_through():
    raw = _db()
    rdb = RO.ReadDb(raw)
    coll = rdb["gajjala_alerts"]
    assert [d["_id"] for d in coll.find({"n": {"$gte": 1}})] == ["a", "b"]
    assert coll.find_one({"symbol": "GDX"})["_id"] == "b"
    assert coll.count_documents({}) == 2
    assert sorted(coll.distinct("symbol")) == ["GDX", "NTZ"]
    assert rdb.gajjala_alerts.find_one({"_id": "a"})["symbol"] == "NTZ"
    assert RO.ReadDb(rdb)["gajjala_alerts"].count_documents({}) == 2
    assert coll.collection_name == "gajjala_alerts"
    assert raw.total_writes() == 0


@pytest.mark.parametrize("method", [
    "insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
    "bulk_write", "create_index", "create_indexes", "drop", "drop_index", "find_one_and_update",
    "find_one_and_replace", "find_one_and_delete", "aggregate", "watch", "rename", "with_options", "database",
])
def test_collection_writes_raise_and_never_reach_the_db(method):
    raw = _db()
    coll = RO.ReadDb(raw)["gajjala_alerts"]
    with pytest.raises(RO.ReadOnlyError):
        getattr(coll, method)({"x": 1})
    assert raw.total_writes() == 0


@pytest.mark.parametrize("name", [
    "command", "drop_collection", "create_collection", "list_collection_names", "client", "get_collection",
    "with_options", "aggregate", "_private", "insert_one",
])
def test_db_admin_raises(name):
    raw = _db()
    rdb = RO.ReadDb(raw)
    with pytest.raises(RO.ReadOnlyError):
        getattr(rdb, name)
    with pytest.raises(RO.ReadOnlyError):
        rdb[name]
    assert raw.total_writes() == 0


def test_no_attribute_writes_no_subcollections_no_none():
    rdb = RO.ReadDb(_db())
    coll = rdb["gajjala_alerts"]
    with pytest.raises(RO.ReadOnlyError):
        coll.x = 1
    with pytest.raises(RO.ReadOnlyError):
        rdb.x = 1
    with pytest.raises(RO.ReadOnlyError):
        coll["sub"]
    with pytest.raises(RO.ReadOnlyError):
        coll.sub
    with pytest.raises(RO.ReadOnlyError):
        rdb[""]
    with pytest.raises(ValueError):
        RO.ReadDb(None)
    assert not hasattr(coll, "__iter__")                             # dunders stay AttributeError
    assert "read-only" in repr(rdb)


class _RawCursor:
    """Shaped like a pymongo Cursor: chaining returns itself, and it carries the raw `.collection`."""

    def __init__(self, coll, docs):
        self._coll, self._docs, self._i = coll, list(docs), 0

    @property
    def collection(self):
        return self._coll

    def sort(self, *a, **k):
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return self

    def __next__(self):
        if self._i >= len(self._docs):
            raise StopIteration
        self._i += 1
        return self._docs[self._i - 1]

    def close(self):
        pass


class _RawColl(FakeColl):
    def find(self, flt=None, projection=None, **kw):
        return _RawCursor(self, self.docs)


def test_cursor_never_hands_out_the_raw_collection():
    raw = _RawColl([{"_id": 1}, {"_id": 2}], name="c")
    coll = RO.ReadColl(raw, "c")
    cur = coll.find({})
    assert isinstance(cur, RO.ReadCursor)
    with pytest.raises(RO.ReadOnlyError):
        cur.collection
    chained = cur.sort("_id").limit(1)
    assert isinstance(chained, RO.ReadCursor)
    with pytest.raises(RO.ReadOnlyError):
        chained.collection.insert_one({"x": 1})
    assert [d["_id"] for d in chained] == [1]
    with coll.find({}) as c2:
        assert len(list(c2)) == 2
    assert raw.writes == []


# ── fakes sanity ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_fakes_record_writes_for_other_packages():
    raw = FakeDb({"x": [{"a": 1, "b": {"c": 2}}, {"a": 3}]})
    assert raw["x"].count_documents({"b.c": 2}) == 1
    assert raw["x"].count_documents({"b": {"$exists": False}}) == 1
    assert raw["x"].count_documents({"a": {"$in": [3]}}) == 1
    raw["x"].insert_one({"a": 9})
    raw.command("ping")
    assert raw.total_writes() == 2 and raw["x"].count_documents({}) == 2
    assert math.isclose(et_epoch(2026, 12, 24, 13, 0, 30) - et_epoch(2026, 12, 24, 13, 0), 30.0)
