"""🎯 POC tracker — si_poc: the profile, the facts, the night, the writes, the rounding check (2026-11-28, SPEC sipoc
rev 2 §4.2, WP be-track). Negatives first.

Ajay 2026-11-28: "Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track
them on the SI tab stocks only.."

Hermetic: the si_track test world (fake gajjala store) by import, injected 1-minute / split seams; si_poc_math is a
STUB in sys.modules where a test needs it (a sibling package), except the tests that `importorskip` the real one.
Not advice.
"""
from __future__ import annotations

import inspect
import json
import math
import re
import sys
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import si_follow as SF
from chart_maps.gajjala import si_poc as SP
from chart_maps.gajjala import si_track as SIT
from chart_maps.gajjala import store as ST
from tests.test_gajjala_si_track_2026_11_26 import HALF, N, NIGHT, S, bar, day, fake_store, flat, put, rdoc, utc
from tests.test_gajjala_si_track_2026_11_26 import P as PD
from tests.test_gajjala_si_track_2026_11_26 import et as _et

BACKEND = Path(__file__).resolve().parents[1]
SRC = (BACKEND / "chart_maps" / "gajjala" / "si_poc.py").read_text(encoding="utf-8")
TAB_SRC = (BACKEND / "chart_maps" / "gajjala" / "si_poc_tab.py").read_text(encoding="utf-8")
SCRIPT_SRC = (BACKEND / "scripts" / "gajjala_si_poc_backfill.py").read_text(encoding="utf-8")
MATH_PATH = BACKEND / "chart_maps" / "gajjala" / "si_poc_math.py"
LATER = utc(N, "21:00")                                           # N's night: S and N have both ended


# ── builders ──────────────────────────────────────────────────────────────────────────────────────────────────────
def mframe(d, px, vol=100.0, lo="04:00", hi="20:00", vwap=False):
    """1-minute rows of `d` (ET) from `lo` to `hi`: px(hhmm) / vol(hhmm) or constants; naive-UTC index (the loader's)."""
    rows = []
    t = _et(d, lo)
    while t < _et(d, hi):
        hhmm = t.strftime("%H:%M")
        p = px(hhmm) if callable(px) else px
        v = vol(hhmm) if callable(vol) else vol
        sess = "premarket" if hhmm < "09:30" else ("rth" if hhmm < "16:00" else "afterhours")
        row = {"ts": t.astimezone(timezone.utc).replace(tzinfo=None), "open": p, "high": p, "low": p, "close": p,
               "volume": v, "session": sess}
        if vwap:
            row["vwap_bar"] = p
        rows.append(row)
        t += timedelta(minutes=1)
    return pd.DataFrame(rows).set_index("ts")


def steps(table):
    """px(hhmm) from [(from_hhmm, price), …] ascending — the price in force at that minute."""
    def px(hhmm):
        cur = table[0][1]
        for at, p in table:
            if hhmm >= at:
                cur = p
        return cur
    return px


def profile_world_px(hhmm):
    """A regular session whose volume sits at 1.10: 09:30 1.00, 10:00 1.10 (the heavy block), 15:00 1.20."""
    return steps([("04:00", 1.05), ("09:30", 1.00), ("10:00", 1.10), ("15:00", 1.20), ("16:00", 1.25)])(hhmm)


def loader_of(frames: dict, calls=None):
    def load(sym, d):
        if calls is not None:
            calls.append((sym, d.isoformat()))
        f = frames.get((sym, d.isoformat()))
        if isinstance(f, Exception):
            raise f
        return f
    return load


def ctx_of(st, now=LATER, *, frames=None, split=lambda s, lo, hi: False, cap=100, status=None, calls=None):
    status = {} if status is None else status
    ctx = SIT.Ctx(st, now, load_1m=SF.loader(loader_of(frames or {}, calls), status), split_lookup=split,
                  budget=SIT.Budget(cap))
    return ctx, status


def ledger(st, rows_by_day: dict):
    """The 🏁 index + session docs: {date: [row…]} (rows = {"symbol", "outcome_state", "next"?})."""
    st.set_state(SIT.INDEX_ID, {"dates": sorted(d.isoformat() for d in rows_by_day)})
    for d, rows in rows_by_day.items():
        st.set_state(SIT.STATE_FMT.format(date=d.isoformat()),
                     {"date": d.isoformat(), "rows": [dict({"date": d.isoformat(), "outcome_state": "ok"}, **r)
                                                      for r in rows], "source": "nightly"})


def frames_for(syms, days, px=profile_world_px):
    return {(s, d.isoformat()): mframe(d, px) for s in syms for d in days}


class _FailSet:
    """tests/test_gajjala_si_track_nightly_2026_11_26.py's planted write fault: update_one raises on one _id."""

    def __init__(self, coll, sid, times=1):
        self.coll, self.sid, self.left = coll, sid, times

    def __getattr__(self, k):
        return getattr(self.coll, k)

    def update_one(self, q, upd, upsert=False):
        if self.left and q.get("_id") == self.sid:
            self.left -= 1
            raise RuntimeError("mongo down")
        return self.coll.update_one(q, upd, upsert)


def fail_write(st, sid, times=1):
    wrapped = _FailSet(st.coll(ST.STATE), sid, times)
    st.coll = lambda name, _c=st.coll: wrapped if name == ST.STATE else _c(name)
    return wrapped


@pytest.fixture
def stub_math(monkeypatch):
    """A stub si_poc_math (the sibling package) — records what write_stats hands it."""
    import chart_maps.gajjala as pkg
    seen = {}
    m = types.ModuleType("chart_maps.gajjala.si_poc_math")

    def units(rows, facts, after, ended, stale, **kw):
        seen["units"] = dict(rows=rows, facts=facts, after=after, ended=ended, stale=stale, **kw)
        return [{"symbol": "AAA", "date": "2026-11-18", "state": "ok"},
                {"symbol": "BBB", "date": "2026-11-18", "state": "no_profile"}]

    def scoreboard(us, **kw):
        seen["scoreboard"] = kw
        return {"n": len(us), "stub": True}
    m.units, m.scoreboard = units, scoreboard
    monkeypatch.setitem(sys.modules, "chart_maps.gajjala.si_poc_math", m)
    monkeypatch.setattr(pkg, "si_poc_math", m, raising=False)
    return seen


def real_math():
    return pytest.importorskip("chart_maps.gajjala.si_poc_math")


@pytest.fixture(autouse=True)
def _cohort_open_for_the_test_world(monkeypatch):
    """[Ajay 11-28 cohort] This file pins the mechanics on the mid-November si_track test world, which is before
    si_poc.COHORT_START (2026-11-27); the cohort gate itself is pinned in test_gajjala_si_poc_cohort_2026_11_28.py."""
    monkeypatch.setattr(SP, "COHORT_START", "2000-01-01")


# ── constants ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_constants_by_name_and_NEGATIVE_no_typed_horizon():
    import trading.broker_alpaca as BA
    assert SP.HORIZON is GC.LEDGER_SPAN_SESSIONS and SP.CARD_DAYS is GC.LEDGER_SPAN_SESSIONS
    assert SP.PRICE_SPLIT == BA.SUB_DOLLAR_LINE                   # the typed copy never drifts
    assert SP.PRIMARY_WINDOW == SP.WINDOWS[0] == "rth" and SP.PX_DP == 4 and SP.PRICE_UNIT == 100
    assert SP.STATE_FMT == "si_poc|{date}" and SP.STATS_ID == "si_poc_stats" and SP.CARDS_ID == "si_poc_cards"
    body = "\n".join(ln.split("#")[0] for ln in SRC.splitlines())
    assert not re.search(r"(?<![\w.])(5|10)(?![\w.-])", body), "a typed horizon / look-back"
    assert "trading" not in {m.split(".")[0] for m in _imports(SRC)}


def test_private_names_this_module_leans_on_exist():
    assert callable(SIT._write_session) and issubclass(SIT.WriteFault, Exception)
    assert issubclass(SIT.ReadFault, Exception) and callable(SIT.state_read)
    assert SIT.OUTCOME_STATES[0] == "ok" and SIT.NEXT_STATES[1] == "ok" and SF.LOADS[2] == "no_bars"


# ── the engine: profile_of / raw_profile ─────────────────────────────────────────────────────────────────────────
def test_profile_of_is_the_engine_on_the_cents_frame():
    from orderflow import tape as TP
    f = mframe(S, profile_world_px, lo="09:30", hi="16:00")
    cents = f.copy()
    cents["close"] = cents["close"] * SP.PRICE_UNIT
    eng = TP.volume_profile(cents)
    got = SP.profile_of(f)
    assert got == {"poc": round(eng["poc"] / SP.PRICE_UNIT, SP.PX_DP),
                   "vah": round(eng["value_area_high"] / SP.PRICE_UNIT, SP.PX_DP),
                   "val": round(eng["value_area_low"] / SP.PRICE_UNIT, SP.PX_DP)}


def test_profile_of_over_a_dollar_is_within_half_a_cent_plus_one_bucket_of_the_raw_print():
    from orderflow import tape as TP
    f = mframe(S, lambda h: 10.0 + (int(h[3:5]) % 23) * 0.0917, lo="09:30", hi="16:00")
    raw = TP.volume_profile(f)
    got = SP.profile_of(f)
    bucket = (raw["session_high"] - raw["session_low"]) / TP.PROFILE_BUCKETS
    assert abs(got["poc"] - raw["poc"]) <= 0.005 + bucket


def test_profile_of_keeps_four_decimals_under_a_dollar_where_the_raw_engine_prints_two():
    f = mframe(S, steps([("09:30", 0.24), ("10:00", 0.2472), ("15:00", 0.26)]), lo="09:30", hi="16:00")
    raw = SP.raw_profile(f)
    got = SP.profile_of(f)
    assert raw["poc"] == round(raw["poc"], 2)
    assert got["poc"] != round(got["poc"], 2) and got["poc"] == round(got["poc"], 4)
    assert abs(got["poc"] - 0.2472) < 0.0005


def test_the_engine_is_called_exactly_once_per_profile(monkeypatch):
    n = []
    real = SP._engine
    monkeypatch.setattr(SP, "_engine", lambda fr: n.append(1) or real(fr))
    SP.profile_of(mframe(S, profile_world_px, lo="09:30", hi="16:00"))
    assert n == [1]


def test_NEGATIVE_the_source_holds_one_engine_call_and_types_no_bucket_count_or_share():
    assert SRC.count("volume_profile(") == 1
    for f in (TAB_SRC, SCRIPT_SRC) + ((MATH_PATH.read_text(encoding="utf-8"),) if MATH_PATH.exists() else ()):
        assert "volume_profile(" not in f
    body = "\n".join(ln.split("#")[0] for ln in SRC.splitlines())
    assert not re.search(r"(?<![\w.])(40|0\.70?)(?![\w.])", body)
    assert "PROFILE_BUCKETS =" not in SRC and "VALUE_AREA_PCT =" not in SRC


def test_NEGATIVE_flat_empty_or_missing_frames_give_no_profile_never_zero():
    assert SP.profile_of(None) is None and SP.profile_of(pd.DataFrame()) is None
    assert SP.profile_of(mframe(S, 1.0, lo="09:30", hi="16:00")) is None            # flat: the engine says None
    assert SP.profile_of(mframe(S, profile_world_px, vol=0.0, lo="09:30", hi="16:00")) is None
    assert SP.profile_of(mframe(S, profile_world_px, lo="09:30", hi="16:00").drop(columns=["volume"])) is None


def test_NEGATIVE_a_nan_minute_never_reaches_the_engine():
    f = mframe(S, profile_world_px, lo="09:30", hi="16:00")
    g = f.copy()
    g.iloc[5, g.columns.get_loc("close")] = float("nan")
    g.iloc[6, g.columns.get_loc("volume")] = float("inf")
    got = SP.profile_of(g)
    assert got == SP.profile_of(f.drop(f.index[[5, 6]]))
    assert all(math.isfinite(v) for v in got.values())


def test_vwap_bar_is_scaled_too():
    f = mframe(S, profile_world_px, lo="09:30", hi="16:00", vwap=True)
    assert SP.profile_of(f) == SP.profile_of(f.drop(columns=["vwap_bar"]))


# ── windows / path ────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_half_day_13_05_is_not_regular_and_extended_holds_the_premarket():
    w = SP.windows_of(mframe(HALF, 1.0), HALF)
    rth = [t.tz_localize("UTC").tz_convert("America/New_York").strftime("%H:%M") for t in w["rth"].index]
    ext = [t.tz_localize("UTC").tz_convert("America/New_York").strftime("%H:%M") for t in w["ext"].index]
    assert rth[0] == "09:30" and rth[-1] == "12:59" and "13:05" not in rth
    assert ext[0] == "04:00" and "13:05" in ext and ext[-1] == "16:59"


def test_windows_on_a_regular_day_and_NEGATIVE_another_day_or_no_frame():
    w = SP.windows_of(mframe(S, 1.0), S)
    assert len(w["rth"]) == 390 and len(w["ext"]) == 960
    assert SP.windows_of(mframe(S, 1.0), N) == {"rth": None, "ext": None}
    assert SP.windows_of(None, S) == {"rth": None, "ext": None}


def test_path_of_reads_regular_bars_only_NEGATIVE_premarket_and_after_hours_never_enter():
    bars = day(S, px=1.0, pm=5.0, ah=9.0)
    for b in bars:
        if SIT.bar_start(b) == "10:00":
            b.update(h=1.3, l=0.9, c=1.1)
    p = SP.path_of(bars, S)
    assert len(p["path"]) == 78 and p["path"][0][0] == "09:30" and p["path"][-1][0] == "15:55"
    assert p["open"] == 1.0 and p["high"] == 1.3 and p["low"] == 0.9 and p["close"] == 1.0
    assert all(r[1] < 5.0 for r in p["path"])


def test_NEGATIVE_no_regular_bar_every_value_none_and_half_day_cut():
    only = flat(S, "04:00", "09:30", 1.0, s="pre") + flat(S, "16:00", "20:00", 1.0, s="ah")
    assert SP.path_of(only, S) == {"path": None, "open": None, "high": None, "low": None, "close": None}
    half = flat(HALF, "09:30", "16:00", 2.0)                     # untagged bars past the half-day close
    p = SP.path_of(half, HALF)
    assert p["path"][-1][0] == "12:55" and len(p["path"]) == 42


# ── ledger_traded [C6] ────────────────────────────────────────────────────────────────────────────────────────────
def test_ledger_traded_and_NEGATIVES():
    iso = S.isoformat()
    assert SP.ledger_traded({"AAA": {"outcome_state": "ok"}}, {}, "AAA", iso) is True
    assert SP.ledger_traded({}, {"AAA": {"next": {"date": iso, "state": "ok"}}}, "AAA", iso) is True
    assert SP.ledger_traded({"AAA": {"outcome_state": "no_bars"}}, {}, "AAA", iso) is False
    assert SP.ledger_traded({}, {"AAA": {"next": {"date": iso, "state": "pending"}}}, "AAA", iso) is False
    assert SP.ledger_traded({}, {"AAA": {"next": {"date": N.isoformat(), "state": "ok"}}}, "AAA", iso) is False
    assert SP.ledger_traded({}, {}, "AAA", iso) is False
    assert SP.ledger_traded(None, None, "AAA", iso) is False


# ── day_fact ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _fact(st=None, *, frames=None, split=lambda s, lo, hi: False, traded=False, sym="AAA", d=S, cap=100):
    st = st or fake_store()
    ctx, status = ctx_of(st, frames=frames, split=split, cap=cap)
    f, bars = SP.day_fact(ctx, sym, d, status, today=N, wide_lo=PD, traded=traded)
    return f, bars, ctx


def test_day_fact_ok_holds_observations_only():
    f, bars, _ = _fact(frames=frames_for(["AAA"], [S]))
    assert set(f) == set(SP.FACT_KEYS)
    assert f["state"] == "ok" and f["retry"] is False and f["load"] == "loaded"
    assert f["split_pair"] is False and f["split_prior"] is False
    assert f["rth"] and f["ext"] and f["rth"]["poc"] > 0 and f["rth"]["val"] <= f["rth"]["poc"] <= f["rth"]["vah"]
    assert f["open"] == 1.0 and f["close"] == 1.2 and f["high"] == 1.2 and f["low"] == 1.0
    assert f["path"][0][0] == "09:30" and len(f["path"]) == 78 and bars
    json.dumps(f, allow_nan=False)


def test_NEGATIVE_provider_empty_no_stored_bar_not_traded_is_no_trade_terminal():
    f, bars, _ = _fact(frames={("AAA", S.isoformat()): pd.DataFrame()})
    assert (f["state"], f["retry"], f["load"], bars) == ("no_trade", False, "no_bars", None)


def test_NEGATIVE_the_same_inputs_with_the_ledger_saying_it_traded_is_no_bars_retry():
    f, _b, _ = _fact(frames={("AAA", S.isoformat()): pd.DataFrame()}, traded=True)
    assert (f["state"], f["retry"]) == ("no_bars", True)


def test_NEGATIVE_provider_empty_but_a_stored_read_with_bars_is_no_bars_retry():
    st = fake_store()
    put(st, ST.READS, rdoc("AAA", S, day(S)))
    f, _b, _ = _fact(st, frames={("AAA", S.isoformat()): pd.DataFrame()})
    assert (f["state"], f["retry"]) == ("no_bars", True)


def test_NEGATIVE_a_failed_load_is_no_bars_retry():
    f, _b, _ = _fact(frames={("AAA", S.isoformat()): RuntimeError("429")})
    assert (f["state"], f["retry"], f["load"]) == ("no_bars", True, "failed")


def test_NEGATIVE_a_refused_budget_is_no_bars_retry_deferred():
    f, _b, ctx = _fact(frames=frames_for(["AAA"], [S]), cap=0)
    assert (f["state"], f["retry"], f["load"]) == ("no_bars", True, "deferred") and ctx.budget.deferred == 1


def test_NEGATIVE_an_unread_split_lookup_is_split_unread_retry():
    f, bars, _ = _fact(frames=frames_for(["AAA"], [S]), split=lambda s, lo, hi: None)
    assert (f["state"], f["retry"], bars) == ("split_unread", True, None)
    f2, _b, _ = _fact(frames=frames_for(["AAA"], [S]), split=lambda s, lo, hi: (_ for _ in ()).throw(OSError()))
    assert f2["state"] == "split_unread"


def test_NEGATIVE_one_wide_split_lookup_per_name_per_run_when_it_answers_false():
    calls = []
    st = fake_store()
    ctx, status = ctx_of(st, frames=frames_for(["AAA"], [S, N]), split=lambda s, lo, hi: calls.append((s, lo, hi))
                         or False)
    for d in (S, N):
        f, _b = SP.day_fact(ctx, "AAA", d, status, today=N, wide_lo=PD, traded=False)
        assert f["state"] == "ok"
    assert calls == [("AAA", PD, N)]


def test_a_split_in_the_window_flags_the_pair_and_the_prior():
    seen = []

    def split(s, lo, hi):
        seen.append((lo, hi))
        return "2026-11-20" if lo < N else False
    f, _b, _ = _fact(frames=frames_for(["AAA"], [S]), split=split)
    assert f["state"] == "ok" and f["split_pair"] is True and f["split_prior"] is True
    assert (PD, N) in seen and (S, N) in seen


def test_NEGATIVE_a_nan_minute_close_never_reaches_the_fact():
    fr = mframe(S, profile_world_px)
    fr.iloc[400, fr.columns.get_loc("close")] = float("nan")
    f, _b, _ = _fact(frames={("AAA", S.isoformat()): fr})
    assert f["state"] == "ok"
    json.dumps(f, allow_nan=False)


# ── fill_night ────────────────────────────────────────────────────────────────────────────────────────────────────
def night_world():
    """🏁 rows on PD (11-18): AAA, BBB, BRK.B; S = 11-19 is the next session. Night = S 20:15."""
    st = fake_store()
    ledger(st, {PD: [{"symbol": "AAA", "next": {"date": S.isoformat(), "state": "ok"}}, {"symbol": "BBB"},
                     {"symbol": "BRK.B"}]})
    return st, frames_for(["AAA", "BBB", "BRK.B"], [PD, S])


def facts_on(st, d):
    return {f["symbol"]: f for f in st.get_state(SP.STATE_FMT.format(date=d.isoformat())).get("facts") or []}


def test_fill_night_writes_the_tracked_facts_as_a_list_and_a_dotted_ticker_survives():
    st, fr = night_world()
    calls = []
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr, calls), split_lookup=lambda s, lo, hi: False)
    assert set(out) >= set(SP.NIGHT_KEYS) and out["faults"] == []
    assert out["sessions"] == [PD.isoformat(), S.isoformat()] and out["facts"] == 6
    doc = st.get_state(SP.STATE_FMT.format(date=S.isoformat()))
    assert isinstance(doc["facts"], list) and [f["symbol"] for f in doc["facts"]] == ["AAA", "BBB", "BRK.B"]
    assert all(f["state"] == "ok" for f in doc["facts"])
    assert set(out["_charts"]) == {(S.isoformat(), s) for s in ("AAA", "BBB", "BRK.B")}   # D+1 only
    assert sorted(out["_built"]) == [PD.isoformat(), S.isoformat()]


def test_NEGATIVE_a_second_run_asks_no_load():
    st, fr = night_world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    calls = []
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr, calls), split_lookup=lambda s, lo, hi: False)
    assert calls == [] and out["facts"] == 0 and out["loads"] == 0 and out["sessions"] == []


def test_force_re_reads_terminal_facts():
    st, fr = night_world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    calls = []
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr, calls), split_lookup=lambda s, lo, hi: False, force=True)
    assert len(calls) == 6 and out["facts"] == 6


def test_NEGATIVE_a_faulted_session_read_is_skipped_and_the_doc_on_file_untouched():
    st, fr = night_world()
    sid = SP.STATE_FMT.format(date=S.isoformat())
    st.set_state(sid, {"date": S.isoformat(), "facts": [{"symbol": "OLD", "state": "ok", "retry": False}]})
    before = st.get_state(sid)
    st.coll(ST.STATE).fail_ids[sid] = 1
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert "read:" + S.isoformat() in out["faults"] and S.isoformat() not in out["sessions"]
    assert st.get_state(sid) == before


def test_NEGATIVE_a_spent_budget_defers_and_the_next_run_fills():
    st, fr = night_world()
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False, max_loads=2)
    assert out["deferred_cap"] > 0 and out["pending"] > 0
    assert any(f["retry"] for f in facts_on(st, S).values()) or not facts_on(st, S)
    out2 = SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert out2["pending"] == 0
    assert all(f["state"] == "ok" for d in (PD, S) for f in facts_on(st, d).values())


def test_NEGATIVE_a_name_outside_the_ledger_window_gets_no_fact():
    st = fake_store()
    old = date(2026, 11, 10)                                      # 7 sessions before S — out of HORIZON by S
    ledger(st, {old: [{"symbol": "ZZZ"}], PD: [{"symbol": "AAA"}]})
    put(st, ST.READS, rdoc("QQQ", S, day(S)))                     # read but never listed: never followed
    fr = frames_for(["ZZZ", "AAA", "QQQ"], [old, PD, S] + [date(2026, 11, x) for x in (11, 12, 13, 16, 17)])
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert "ZZZ" not in facts_on(st, S) and "QQQ" not in facts_on(st, S) and "AAA" in facts_on(st, S)
    assert "ZZZ" in facts_on(st, date(2026, 11, 17))              # the 5th session after its listing


def test_NEGATIVE_a_raising_loader_never_raises_out():
    st, _fr = night_world()

    def boom(sym, d):
        raise RuntimeError("provider down")
    out = SP.fill_night(st, NIGHT, load_1m=boom, split_lookup=lambda s, lo, hi: False)
    assert out["facts"] == 6 and out["pending"] == 6
    assert all((f["state"], f["retry"]) == ("no_bars", True) for f in facts_on(st, S).values())


def test_NEGATIVE_a_ledger_ok_row_with_a_provider_empty_answer_and_no_stored_reads_is_no_bars_retry():
    st, fr = night_world()                                        # the 11-12 case: reads aged out
    fr[("AAA", PD.isoformat())] = pd.DataFrame()                  # AAA's own 🏁 row on PD is graded "ok"
    fr[("BBB", S.isoformat())] = pd.DataFrame()                   # BBB on S: no row that day, no `next` ok
    fr[("AAA", S.isoformat())] = pd.DataFrame()                   # AAA on S: the PD row's next says it traded
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert (facts_on(st, PD)["AAA"]["state"], facts_on(st, PD)["AAA"]["retry"]) == ("no_bars", True)
    assert (facts_on(st, S)["AAA"]["state"], facts_on(st, S)["AAA"]["retry"]) == ("no_bars", True)
    assert (facts_on(st, S)["BBB"]["state"], facts_on(st, S)["BBB"]["retry"]) == ("no_trade", False)


def test_write_false_writes_nothing_and_built_holds_everything():
    st, fr = night_world()
    ops = list(st.coll(ST.STATE).ops)
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False, write=False)
    assert st.coll(ST.STATE).ops == ops and facts_on(st, S) == {}
    assert sum(len(v) for v in out["_built"].values()) == 6 and len(out["_charts"]) == 3


def test_NEGATIVE_an_index_read_fault_is_named_and_nothing_loads():
    st, fr = night_world()
    st.coll(ST.STATE).fail_ids[SIT.INDEX_ID] = 1
    calls = []
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr, calls), split_lookup=lambda s, lo, hi: False)
    assert out["faults"] == ["index_read"] and calls == []


# ── write faults [C4] ─────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_failed_facts_write_is_a_fault_not_counted_not_built_and_the_next_run_writes_it():
    st, fr = night_world()
    sid = SP.STATE_FMT.format(date=S.isoformat())
    fail_write(st, sid)
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert "write:" + sid in out["faults"]
    assert S.isoformat() not in out["sessions"] and out["facts"] == 3
    assert S.isoformat() not in out["_built"] and not [k for k in out["_charts"] if k[0] == S.isoformat()]
    assert st.get_state(sid) == {}
    out2 = SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert out2["sessions"] == [S.isoformat()] and len(facts_on(st, S)) == 3


def test_NEGATIVE_a_failed_stats_write_answers_stats_false(stub_math):
    st, fr = night_world()
    fail_write(st, SP.STATS_ID)
    out = SP.record_night(NIGHT, store=st, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert out["stats"] is False and "write:" + SP.STATS_ID in out["faults"]
    assert st.get_state(SP.STATS_ID) == {}


def test_NEGATIVE_a_failed_cards_write_answers_cards_0(stub_math):
    st, fr = night_world()
    fail_write(st, SP.CARDS_ID)
    out = SP.record_night(NIGHT, store=st, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert out["cards"] == 0 and "write:" + SP.CARDS_ID in out["faults"] and st.get_state(SP.CARDS_ID) == {}
    assert out["stats"] is True


def test_NEGATIVE_a_faulted_cards_read_leaves_the_doc_on_file_untouched():
    st = fake_store()
    st.set_state(SP.CARDS_ID, {"days": [{"date": "2026-11-18", "cards": [{"symbol": "OLD", "bars": [1]}]}]})
    before = st.get_state(SP.CARDS_ID)
    st.coll(ST.STATE).fail_ids[SP.CARDS_ID] = 1
    with pytest.raises(SIT.ReadFault):
        SP.write_cards(st, {(S.isoformat(), "AAA"): [bar(S, "09:30", 1.0)]}, NIGHT)
    assert st.get_state(SP.CARDS_ID) == before


def test_record_night_counts_cards_and_stats_true_only_with_the_doc_on_file(stub_math):
    st, fr = night_world()
    out = SP.record_night(NIGHT, store=st, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert set(out) == set(SP.NIGHT_KEYS) and out["faults"] == []
    assert out["stats"] is True and st.get_state(SP.STATS_ID)["scoreboard"]["stub"] is True
    assert out["cards"] == 3 and out["facts"] == 6 and out["session"] == S.isoformat()


# ── record_night ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_store():
    out = SP.record_night(NIGHT, store=ST.GajjalaStore(colls={}))
    assert out["faults"] == ["no_store"] and out["stats"] is False


def test_NEGATIVE_an_empty_index_makes_zero_loader_or_split_calls():
    st = fake_store()
    calls, splits = [], []
    out = SP.record_night(NIGHT, store=st, load_1m=loader_of({}, calls),
                          split_lookup=lambda *a: splits.append(a) or False)
    assert calls == [] and splits == [] and out["faults"] == [] and out["stats"] is False
    assert st.get_state(SP.STATS_ID) == {} and st.get_state(SP.CARDS_ID) == {}


def test_NEGATIVE_record_night_never_raises():
    class Broken:
        def coll(self, name):
            raise RuntimeError("boom")
    out = SP.record_night(NIGHT, store=Broken())
    assert out["faults"] == ["night:RuntimeError"]
    st, _fr = night_world()
    st.coll(ST.STATE).fail_ids[SIT.INDEX_ID] = 1
    assert SP.record_night(NIGHT, store=st)["faults"] == ["index_read"]


def test_NEGATIVE_a_stats_read_fault_is_named_and_stores_nothing(stub_math):
    st, fr = night_world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    st.coll(ST.STATE).fail_ids[SP.STATE_FMT.format(date=S.isoformat())] = 3
    out = SP.record_night(NIGHT, store=st, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    assert "stats:ReadFault" in out["faults"] and out["stats"] is False and st.get_state(SP.STATS_ID) == {}


# ── stale_days [C5] ───────────────────────────────────────────────────────────────────────────────────────────────
def test_stale_days_is_before_the_lookback_first_session():
    first = SIT.lookback(SIT.tonight(NIGHT))[0]
    before = SIT._prev_day(first)
    got = SP.stale_days([before.isoformat(), first.isoformat(), S.isoformat()], NIGHT)
    assert got == {before.isoformat()}


def test_end_to_end_a_retry_fact_on_a_stale_day_completes_its_listing_day_as_never_read():
    real_math()
    st = fake_store()
    old, nxt = date(2026, 11, 2), date(2026, 11, 3)               # far before the look-back of S's night
    ledger(st, {old: [{"symbol": "AAA"}, {"symbol": "BBB"}]})
    days = SP.fact_days([old.isoformat()], NIGHT)
    fr = frames_for(["AAA", "BBB"], [date.fromisoformat(x) for x in days])
    fr[("BBB", nxt.isoformat())] = RuntimeError("provider down")
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False, sessions=days)
    fr_bbb = facts_on(st, nxt)["BBB"]
    assert (fr_bbb["state"], fr_bbb["retry"]) == ("no_bars", True)
    assert nxt.isoformat() in SP.stale_days(days, NIGHT)
    doc = SP.write_stats(st, NIGHT)
    sb = doc["scoreboard"]
    assert sb["days_complete"] == 1 and sb["days_waiting"] == 0
    assert sb["excluded"]["no_read"] >= 1


# ── write_stats / write_cards ─────────────────────────────────────────────────────────────────────────────────────
def test_write_stats_stores_what_the_math_returns_and_hands_it_no_floor(stub_math):
    st, fr = night_world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    doc = SP.write_stats(st, NIGHT)
    assert set(stub_math["scoreboard"]) == {"GS", "price_split"} and stub_math["scoreboard"]["price_split"] == 1.0
    from chart_maps.gajjala import divergence as DV
    u = stub_math["units"]
    assert u["net_pct"] is DV.net_pct and u["horizon"] == SP.HORIZON and u["dp"] == SP.PX_DP
    assert u["window"] == "rth" and u["shift"] == 1
    assert u["after"][PD.isoformat()][0] == S.isoformat() and len(u["after"][PD.isoformat()]) == SP.HORIZON
    assert S.isoformat() in u["ended"] and N.isoformat() not in u["ended"]
    on = st.get_state(SP.STATS_ID)
    assert on["scoreboard"] == {"n": 2, "stub": True} and [x["symbol"] for x in on["units"]] == ["AAA"]
    assert on["n_units"] == 2 and on["through"] == PD.isoformat() and doc["window"] == "rth"
    assert on["n_rows"] == 1                                      # the no_profile unit is never a table row


def test_write_stats_cuts_the_units_at_rows_max_newest_first_and_stores_the_uncut_count(stub_math, monkeypatch):
    m = sys.modules["chart_maps.gajjala.si_poc_math"]
    us = [{"symbol": "S%d" % i, "date": "2026-11-%02d" % d, "state": "ok"} for d in (16, 17, 18) for i in range(3)]
    us.append({"symbol": "NP", "date": "2026-11-18", "state": "no_profile"})
    monkeypatch.setattr(m, "units", lambda *a, **k: list(us))
    monkeypatch.setattr(SIT, "ROWS_MAX", 4)
    st, fr = night_world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    SP.write_stats(st, NIGHT)
    on = st.get_state(SP.STATS_ID)
    assert len(on["units"]) == 4 and on["n_rows"] == 9 and on["n_units"] == 10
    assert [u["date"] for u in on["units"]] == ["2026-11-18"] * 3 + ["2026-11-17"]
    assert "NP" not in [u["symbol"] for u in on["units"]]


def test_NEGATIVE_write_stats_under_rows_max_keeps_every_row(stub_math, monkeypatch):
    m = sys.modules["chart_maps.gajjala.si_poc_math"]
    us = [{"symbol": "S%d" % i, "date": "2026-11-18", "state": "ok"} for i in range(3)]
    monkeypatch.setattr(m, "units", lambda *a, **k: list(us))
    monkeypatch.setattr(SIT, "ROWS_MAX", 3)
    st, fr = night_world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    SP.write_stats(st, NIGHT)
    on = st.get_state(SP.STATS_ID)
    assert len(on["units"]) == 3 == on["n_rows"]


def test_NEGATIVE_write_stats_on_a_read_fault_stores_nothing(stub_math):
    st, fr = night_world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    st.coll(ST.STATE).fail_ids[SP.STATE_FMT.format(date=PD.isoformat())] = 1
    with pytest.raises(SIT.ReadFault):
        SP.write_stats(st, NIGHT)
    assert st.get_state(SP.STATS_ID) == {}


def test_NEGATIVE_a_non_default_window_or_shift_is_never_stored(stub_math):
    st, fr = night_world()
    SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False)
    doc = SP.write_stats(st, NIGHT, window="ext")
    assert doc["window"] == "ext" and st.get_state(SP.STATS_ID) == {}
    SP.write_stats(st, NIGHT, shift=2)
    assert st.get_state(SP.STATS_ID) == {} and stub_math["units"]["shift"] == 2
    SP.write_stats(st, NIGHT, write=False)
    assert st.get_state(SP.STATS_ID) == {}


def test_write_stats_overlays_built_facts(stub_math):
    st, fr = night_world()
    out = SP.fill_night(st, NIGHT, load_1m=loader_of(fr), split_lookup=lambda s, lo, hi: False, write=False)
    SP.write_stats(st, NIGHT, write=False, built=out["_built"])
    assert set(stub_math["units"]["facts"][S.isoformat()]) == {"AAA", "BBB", "BRK.B"}


def test_write_cards_keeps_the_newest_days_lists_only_and_replaces_a_card_by_symbol():
    st = fake_store()
    days = [date(2026, 11, d) for d in (12, 13, 16, 17, 18, 19)]
    for d in days:
        SP.write_cards(st, {(d.isoformat(), "AAA"): [bar(d, "09:30", 1.0)]}, NIGHT)
    doc = st.get_state(SP.CARDS_ID)
    assert [x["date"] for x in doc["days"]] == [d.isoformat() for d in days[::-1][:SP.CARD_DAYS]]
    assert isinstance(doc["days"], list) and all(isinstance(x["cards"], list) for x in doc["days"])
    n = SP.write_cards(st, {(S.isoformat(), "AAA"): [bar(S, "09:30", 2.0)], (S.isoformat(), "BRK.B"):
                            [bar(S, "09:30", 3.0)]}, NIGHT)
    doc = st.get_state(SP.CARDS_ID)
    top = doc["days"][0]
    assert n == 2 and [c["symbol"] for c in top["cards"]] == ["AAA", "BRK.B"] and top["cards"][0]["bars"][0]["o"] == 2.0
    assert SP.write_cards(st, {}, NIGHT) == 0


# ── the rounding check [C9] ───────────────────────────────────────────────────────────────────────────────────────
def sub_dollar_frame(d):
    return mframe(d, steps([("09:30", 0.10), ("10:00", 0.1037), ("15:30", 0.12)]), lo="09:30", hi="16:00")


def dollar_frame(d):
    return mframe(d, steps([("09:30", 10.0), ("10:00", 10.37), ("15:30", 12.0)]), lo="09:30", hi="16:00")


def rc_world():
    st = fake_store()
    ledger(st, {PD: [{"symbol": "SUB"}, {"symbol": "BIG"}, {"symbol": "GONE"}]})
    return st, loader_of({("SUB", PD.isoformat()): sub_dollar_frame(PD), ("BIG", PD.isoformat()): dollar_frame(PD)})


def test_rounding_check_counts_a_moved_sub_dollar_poc_and_NEGATIVE_none_over_a_dollar(monkeypatch):
    st, load = rc_world()
    monkeypatch.setattr(SIT, "Budget", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no budget")))
    ops = list(st.coll(ST.STATE).ops)
    out = SP.rounding_check(st, load=load)
    assert out["under"]["n"] == 1 and out["under"]["moved"] == 1
    assert out["ge"]["n"] == 1 and out["ge"]["moved"] == 0
    assert out["no_cache"] == 1 and out["rows"] == 3
    assert out["move_pct"] == SP.ROUND_MOVE_PCT and out["price_split"] == SP.PRICE_SPLIT and out["window"] == "rth"
    assert st.coll(ST.STATE).ops == ops                           # nothing written


def test_rounding_check_range_and_move_pct_moves_with_the_constant(monkeypatch):
    st, load = rc_world()
    assert SP.rounding_check(st, load=load, lo=S.isoformat())["rows"] == 0
    monkeypatch.setattr(SP, "ROUND_MOVE_PCT", 50.0)
    out = SP.rounding_check(st, load=load)
    assert out["move_pct"] == 50.0 and out["under"]["moved"] == 0


def test_NEGATIVE_a_raising_cache_read_is_no_cache_and_never_raises():
    st, _load = rc_world()
    out = SP.rounding_check(st, load=lambda s, d: (_ for _ in ()).throw(RuntimeError("mongo")))
    assert out["no_cache"] == 3


def test_NEGATIVE_cache_load_names_no_provider_loader():
    body = inspect.getsource(SP.cache_load_1m)
    assert "load_intraday" not in body and "_mongo_get_day" in body
    assert "default_load_1m" not in inspect.getsource(SP.rounding_check)


def test_rounding_row_shapes():
    f = sub_dollar_frame(S)
    r = SP.rounding_row(f, 0.11)
    assert r["none"] is False and r["moved"] is True and isinstance(r["collapsed_or_edge"], bool)
    assert SP.rounding_row(mframe(S, 1.0, lo="09:30", hi="16:00"), 1.0) == {"none": True}
    assert SP.rounding_row(f, None) == {"none": True}


# ── source guards ─────────────────────────────────────────────────────────────────────────────────────────────────
def _imports(src: str) -> set:
    from tests.test_gajjala_si_track_guards_2026_11_26 import _imports as imp
    return imp(src)


def _sources() -> dict:
    out = {"si_poc.py": SRC, "si_poc_tab.py": TAB_SRC, "script": SCRIPT_SRC}
    if MATH_PATH.exists():
        out["si_poc_math.py"] = MATH_PATH.read_text(encoding="utf-8")
    return out


def test_NEGATIVE_no_push_alert_trading_import_and_a_planted_one_trips():
    from tests.test_gajjala_si_track_guards_2026_11_26 import _sf_banned
    for name, src in _sources().items():
        assert _sf_banned(src) == [], name
    for planted in ("\nfrom chart_maps.gajjala import alerts as AL\n", "\nfrom push import hooks\n",
                    "\nimport trading.broker_alpaca\n", "\ndef _x():\n    from chart_maps.gajjala import high_si_cross\n"):
        assert _sf_banned(SRC + planted), planted


WRITE_CALLS = ("set_state(", "update_one", "insert_one", "replace_one")


def _writes(src: str) -> list:
    return [w for w in WRITE_CALLS if w in src]


def test_si_poc_writes_only_through_the_fault_aware_writer_and_a_planted_write_trips():
    assert "SIT._write_session(" in SRC and _writes(SRC) == []
    for w in ("st.set_state(sid, doc)", "c.update_one({}, {})", "c.insert_one({})", "c.replace_one({}, {})"):
        assert _writes(SRC + "\n" + w + "\n"), w


def test_NEGATIVE_the_tab_the_math_and_the_script_hold_no_write_call():
    for name, src in _sources().items():
        if name == "si_poc.py":
            continue
        assert _writes(src) == [] and "_write_session" not in src, name


BANNED_WORDS = ("short_interest", "si_map", "si_block", "si_text", "si_read", "pct_of_float", "days_to_cover",
                "gajjala_watch", "reg_sho", "entry_check", "tile_prior_payload", "RS_TILE_PRIOR_", "breakout_state")


def test_NEGATIVE_none_of_the_source_guard_words_in_the_package_files():
    prior = re.compile(r"\b(?:bars|curves|vol_avg)\d*_prior\b")
    b_word = re.compile("b" + "ounc", re.I)
    import ast
    from tests.test_gajjala_source_guard import NAMES, _string_literals
    for name, src in _sources().items():
        assert [w for w in BANNED_WORDS if w in src] == [], name
        assert not prior.search(src) and not b_word.search(src), name
        assert [x for x in _string_literals(ast.parse(src)) if NAMES.search(x)] == [], name
    assert [w for w in BANNED_WORDS if w in SRC + "\nx = si_read\n"]                     # the matcher bites
