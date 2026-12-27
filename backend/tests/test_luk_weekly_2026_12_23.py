"""🥇 Luk weekly context — the pure engine (BUILD SPEC entry-quality 2026-12-23 §5 A1).

Display only: nothing here triggers a short. Every test that guards a "can't" has its negative beside it — missing data
never passes, a developing / partial / gapped week is never counted, an unadjusted split withholds every value.
"""
from __future__ import annotations

import ast
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from catalysts.medical.reaction import is_market_day
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as D
from chart_maps.luk import weekly as W
from chart_maps.luk import weekly_params as WP

ET = ZoneInfo("America/New_York")
PKG = Path(__file__).resolve().parents[1] / "chart_maps" / "luk"
LATE = datetime(2027, 6, 1, 12, 0, tzinfo=ET)              # a `now` after every fixture day


# ── fixtures ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _days(start: str, end: str, *, drop=()) -> list:
    d, e, out = date.fromisoformat(start), date.fromisoformat(end), []
    dropped = {date.fromisoformat(x) for x in drop}
    while d <= e:
        if is_market_day(d) and d not in dropped:
            out.append(d)
        d += timedelta(days=1)
    return out


def _frame(days: list, closes=None, vols=None, *, spread=1.0) -> pd.DataFrame:
    n = len(days)
    c = list(closes) if closes is not None else [100.0 + 0.1 * i for i in range(n)]
    v = list(vols) if vols is not None else [1_000_000.0] * n
    return pd.DataFrame({"open": [x - 0.2 for x in c], "high": [x + spread for x in c],
                         "low": [x - spread for x in c], "close": c, "volume": v},
                        index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]))


def _year(end="2026-12-18", start="2025-12-01", **kw) -> pd.DataFrame:
    return _frame(_days(start, end, **kw))


def _et(y, m, d, hh, mm, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=ET)


def _bins_by_week(out) -> dict:
    return {b["week"]: b for b in (out["weeks"] or [])}


def _flat_weeks(n, *, h=110.0, c=100.0):
    return [{"o": 100.0, "h": h, "l": 90.0, "c": c} for _ in range(n)]


def _weekly_frame_skip(weeks: list, start="2025-01-06") -> pd.DataFrame:
    """One Mon–Fri week per entry {o, h, l, c, v}: the first session opens at o, the last closes at c, the high / low
    land on the second session, every session carries v / 5 volume (a holiday week keeps its per-session volume and
    drops its holiday). Starts Monday 2025-01-06."""
    rows, idx = [], []
    d = date.fromisoformat(start)
    for wk in weeks:
        mdays = [d + timedelta(days=k) for k in range(5) if is_market_day(d + timedelta(days=k))]
        mid = (wk["o"] + wk["c"]) / 2
        for k, x in enumerate(mdays):
            first, last = k == 0, k == len(mdays) - 1
            o = wk["o"] if first else mid
            c = wk["c"] if last else mid
            h = wk["h"] if k == 1 else max(o, c)
            low = wk["l"] if k == 1 else min(o, c)
            rows.append({"open": o, "high": h, "low": low, "close": c, "volume": wk.get("v", 5e6) / 5})
            idx.append(pd.Timestamp(x))
        d += timedelta(days=7)
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx))


# ── 1. no future data ────────────────────────────────────────────────────────────────────────────────────────────
def test_no_future_data():
    df = _year()
    full = W.context(df, "2026-12-21", LATE, splits=[])
    assert full["state"] == "ok"
    full_weeks = _bins_by_week(full)
    full_tr = full["tier_history"]["transitions"]
    cuts = list(df.index[30::7]) + [df.index[-2]]
    for cut in cuts:
        part = W.context(df[df.index <= cut], "2026-12-21", LATE, splits=[])
        for wk, b in _bins_by_week(part).items():
            if b["kind"] == W.KIND_COMPLETE:
                assert b == full_weeks[wk], (cut, wk)
        if part["tier_history"]:
            assert [t for t in full_tr if t["date"] <= cut.date().isoformat()] == part["tier_history"]["transitions"]


def test_rows_after_now_are_dropped():
    """NEGATIVE: a row dated after `now`'s ET date never reaches a week."""
    df = _year()
    now = _et(2026, 12, 11, 17, 0)
    a = W.context(df, "2026-12-14", now, splits=[])
    b = W.context(df[df.index <= pd.Timestamp("2026-12-11")], "2026-12-14", now, splits=[])
    assert a["weeks"] == b["weeks"] and a["as_of"] == b["as_of"] == "2026-12-11"


# ── 2. the developing week ───────────────────────────────────────────────────────────────────────────────────────
def test_developing_week_excluded_from_emas_and_rvol():
    df = _year(end="2026-12-16")                             # Wed: the week of 12-18 is developing
    dev_vol = [1_000_000.0] * (len(df) - 3) + [9_000_000.0] * 3
    df["volume"] = dev_vol
    df.loc[df.index[-3:], "close"] = 60.0                    # a drop that must not move any EMA (under the 5× line)
    out = W.context(df, "2026-12-17", LATE, splits=[])
    assert out["developing"]["week"] == "2026-12-18"
    assert out["developing"]["complete"] is False
    assert out["developing"]["rvol_text"] == "partial week (3 sessions)"
    assert out["developing"]["rvol"] == pytest.approx(9.0)  # a value, never pro-rated
    assert out["emas"]["ema9"]["week"] == "2026-12-11"
    ref = W.context(df[df.index <= pd.Timestamp("2026-12-11")], "2026-12-14", LATE, splits=[])
    assert out["emas"] == ref["emas"]
    assert out["coc"] == ref["coc"]
    assert out["failed_breakout_why"] == ref["failed_breakout_why"]
    assert all(b.get("ema9") is None for b in out["weeks"] if b["kind"] == W.KIND_DEVELOPING)


def test_in_progress_day_keeps_week_developing():
    df = _year(end="2026-12-18")                             # holds Friday 12-18's bar
    at_1400 = W.context(df, "2026-12-18", _et(2026, 12, 18, 14, 0), splits=[])
    assert _bins_by_week(at_1400)["2026-12-18"]["kind"] == W.KIND_DEVELOPING
    assert at_1400["emas"]["ema9"]["week"] == "2026-12-11"
    assert at_1400["as_of"] == "2026-12-17"                 # the in-progress day is not a trusted daily row
    just_before = W.context(df, "2026-12-18", _et(2026, 12, 18, 16, 0, 29), splits=[])
    assert _bins_by_week(just_before)["2026-12-18"]["kind"] == W.KIND_DEVELOPING
    at_close = W.context(df, "2026-12-18", _et(2026, 12, 18, 16, 0, 30), splits=[])
    assert _bins_by_week(at_close)["2026-12-18"]["kind"] == W.KIND_COMPLETE
    assert at_close["developing"] is None
    assert at_close["emas"]["ema9"]["week"] == "2026-12-18"


def test_in_progress_day_not_in_adv():
    """NEGATIVE: today's in-progress bar never reaches the ADV / tier / rel_basis rows."""
    df = _year(end="2026-12-18")
    df.loc[df.index[-1], "volume"] = 1e12
    out = W.context(df, "2026-12-18", _et(2026, 12, 18, 14, 0), splits=[])
    ref = W.context(df.iloc[:-1], "2026-12-18", _et(2026, 12, 18, 14, 0), splits=[])
    assert out["liquidity"] == ref["liquidity"]
    assert out["rel_basis"]["daily"] == ref["rel_basis"]["daily"]


# ── 3. holiday weeks ─────────────────────────────────────────────────────────────────────────────────────────────
def test_good_friday_week_completes_thursday():
    assert not is_market_day(date(2026, 4, 3))
    df = _frame(_days("2026-01-05", "2026-04-02"))
    out = W.context(df, "2026-04-06", _et(2026, 4, 2, 16, 0, 30), splits=[])
    b = _bins_by_week(out)["2026-04-03"]
    assert (b["kind"], b["sessions_n"], b["market_days_n"], b["last_market_day"]) == \
        (W.KIND_COMPLETE, 4, 4, "2026-04-02")
    before = W.context(df, "2026-04-02", _et(2026, 4, 2, 15, 59), splits=[])
    assert _bins_by_week(before)["2026-04-03"]["kind"] == W.KIND_DEVELOPING
    # NEGATIVE: the same week without Thursday's bar is never complete
    short = W.context(df.iloc[:-1], "2026-04-06", LATE, splits=[])
    assert _bins_by_week(short)["2026-04-03"]["kind"] == W.KIND_DEVELOPING


@pytest.mark.parametrize("switch", [False, True])
def test_thanksgiving_week_half_day_friday_completes(monkeypatch, switch):
    monkeypatch.setattr(WP, "LUK_HALF_DAY_CLOSE_ON", switch)
    fri = date(2026, 11, 27)
    df = _frame(_days("2026-06-01", "2026-11-27"))
    wk = _bins_by_week(W.context(df, "2026-11-30", _et(2026, 11, 30, 4, 0), splits=[]))["2026-11-27"]
    assert (wk["kind"], wk["sessions_n"], wk["market_days_n"], wk["last_market_day"]) == \
        (W.KIND_COMPLETE, 4, 4, "2026-11-27")
    early = W.context(df, "2026-11-27", _et(2026, 11, 27, 12, 59), splits=[])
    assert _bins_by_week(early)["2026-11-27"]["kind"] == W.KIND_DEVELOPING
    mid = _et(2026, 11, 27, 13, 0, 30)
    got = _bins_by_week(W.context(df, "2026-11-27", mid, splits=[]))["2026-11-27"]["kind"] == W.KIND_COMPLETE
    assert got is D.trusted_through(mid.timestamp(), fri)    # the engine follows the ONE trust rule (A2 owns it)
    if not switch:
        assert got is False                                  # off → today's 16:00:30, byte-identical
    late = W.context(df, "2026-11-27", _et(2026, 11, 27, 16, 0, 30), splits=[])
    assert _bins_by_week(late)["2026-11-27"]["kind"] == W.KIND_COMPLETE


def test_holiday_week_rvol_per_session(monkeypatch):
    days = _days("2026-01-05", "2026-04-02")                 # ends in the 4-session Good Friday week
    df = _frame(days, vols=[1_000_000.0] * len(days))
    out = W.context(df, "2026-04-06", LATE, splits=[])
    last = _bins_by_week(out)["2026-04-03"]
    assert last["sessions_n"] == 4 and last["rvol"] == pytest.approx(1.0)
    monkeypatch.setattr(WP, "LUK_WK_RVOL_BASIS", "total")
    tot = _bins_by_week(W.context(df, "2026-04-06", LATE, splits=[]))["2026-04-03"]
    # the raw sum reads the short week as low volume: 4 sessions vs the prior 10 weeks' mean of 4.8 (MLK and
    # Presidents' Day weeks hold 4 sessions each)
    assert tot["rvol"] == pytest.approx(4 / 4.8, abs=0.005)
    monkeypatch.setattr(WP, "LUK_WK_RVOL_BASIS", "bogus")
    bad = W.context(df, "2026-04-06", LATE, splits=[])
    assert _bins_by_week(bad)["2026-04-03"]["rvol"] is None  # NEGATIVE: an unknown basis serves no rvol
    assert next(c for c in bad["coc"] if c["key"] == "elevated_volume")["ok"] is None


# ── 4. edge bins ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_first_bin_partial_never_counted():
    df = _year(start="2025-12-03")                           # starts Wednesday
    out = W.context(df, "2026-12-21", LATE, splits=[])
    first = out["weeks"][0]
    assert first["kind"] == W.KIND_PARTIAL_START and first["week"] == "2025-12-05"
    assert out["partial_start"] == {"week": "2025-12-05", "sessions_n": 3, "market_days_n": 5}
    assert first["ema9"] is None and first["rvol"] is None
    ref = W.context(df[df.index >= pd.Timestamp("2025-12-08")], "2026-12-21", LATE, splits=[])
    assert out["complete_n"] == ref["complete_n"]
    assert out["emas"] == ref["emas"]
    # NEGATIVE: a frame starting Monday has no partial first bin
    assert W.context(_year(), "2026-12-21", LATE, splits=[])["partial_start"] is None


def test_inner_gap_is_data_gap_not_second_developing():
    df = _year(drop=("2026-09-15",))                         # a Tuesday missing mid-frame
    out = W.context(df, "2026-12-21", LATE, splits=[])
    assert out["state"] == "data_gap" and out["data_gap_week"] == "2026-09-18"
    for k in ("weeks", "emas", "failed_breakout", "coc", "deterioration_n", "tier_history", "liquidity", "rel_basis",
              "complete_n", "developing"):
        assert out[k] is None, k
    assert sum(1 for b in W.week_bins(df, LATE)["bins"] if b["kind"] == W.KIND_DEVELOPING) == 0
    # a whole missing week is a gap too (resample drops an empty bin; the engine must not)
    wk = _year(drop=tuple(d.isoformat() for d in _days("2026-09-14", "2026-09-18")))
    got = W.context(wk, "2026-12-21", LATE, splits=[])
    assert got["state"] == "data_gap" and got["data_gap_week"] == "2026-09-18"
    # a NaN close is a missing day, never a value
    nan = _year()
    nan.loc[pd.Timestamp("2026-09-16"), "close"] = float("nan")
    assert W.context(nan, "2026-12-21", LATE, splits=[])["state"] == "data_gap"


def test_last_bin_with_inner_gap_is_data_gap():
    """NEGATIVE: the last bin with its final day in but an earlier day missing is neither complete nor developing."""
    df = _year(drop=("2026-12-15",))
    out = W.context(df, "2026-12-21", LATE, splits=[])
    assert out["state"] == "data_gap" and out["data_gap_week"] == "2026-12-18"


# ── 5. tier history ──────────────────────────────────────────────────────────────────────────────────────────────
def test_tier_unjudged_before_min_bars(monkeypatch):
    days = _days("2026-01-05", "2026-09-04")
    n = len(days)
    closes = [100.0 + 2.0 * i if i < 20 else 140.0 - 0.5 * (i - 20) for i in range(n)]
    df = _frame(days, closes)
    th = W.context(df, "2026-09-08", LATE, splits=[])["tier_history"]
    assert th["unjudged_n"] == WP.LUK_WK_TIER_MIN_BARS == 150
    assert th["judged_n"] == n - 150
    assert th["first_judged_date"] == days[150].isoformat()
    assert th["last_lead_date"] is None and th["former_lead"] is False
    # the guard matters: judged from the seed, the early rise reads as a "former Lead"
    monkeypatch.setattr(WP, "LUK_WK_TIER_MIN_BARS", 0)
    seeded = W.context(df, "2026-09-08", LATE, splits=[])["tier_history"]
    assert seeded["former_lead"] is True
    # NEGATIVE: under the minimum nothing is judged and former_lead is None, never False
    monkeypatch.setattr(WP, "LUK_WK_TIER_MIN_BARS", 150)
    small = W.context(df.iloc[:120], "2026-07-01", LATE, splits=[])["tier_history"]
    assert small["judged_n"] == 0 and small["former_lead"] is None and small["current"] is None


def test_tier_transitions_and_former_lead():
    days = _days("2025-12-01", "2026-12-18")
    n = len(days)
    closes = [100.0 + 0.5 * i if i < 200 else 200.0 - 1.5 * (i - 200) for i in range(n)]
    out = W.context(_frame(days, closes), "2026-12-21", LATE, splits=[])
    th = out["tier_history"]
    assert [(t["from"], t["to"]) for t in th["transitions"]] == [("lead", "mediocre"), ("mediocre", "lag")]
    assert th["current"] == "lag" and th["former_lead"] is True
    assert th["last_lead_date"] < th["transitions"][0]["date"]
    # NEGATIVE: Lead now is never a former Lead
    up = W.context(_frame(days, [100.0 + 0.5 * i for i in range(n)]), "2026-12-21", LATE, splits=[])["tier_history"]
    assert up["current"] == "lead" and up["former_lead"] is False and up["transitions"] == []


# ── 6. failed weekly breakout ────────────────────────────────────────────────────────────────────────────────────
def _fb_context(n_prior, last):
    df = _weekly_frame_skip(_flat_weeks(n_prior) + [last])
    return W.context(df, "2027-01-04", LATE, splits=[])


def test_failed_breakout_needs_min_prior_weeks():
    last = {"o": 100.0, "h": 115.0, "l": 95.0, "c": 105.0}
    few = _fb_context(WP.LUK_WK_RESIST_MIN_WEEKS - 1, last)
    assert few["failed_breakout"] is None
    assert few["failed_breakout_why"] == f"too few prior weeks ({WP.LUK_WK_RESIST_MIN_WEEKS - 1} of 21)"
    ok = _fb_context(WP.LUK_WK_RESIST_MIN_WEEKS, last)
    fb = ok["failed_breakout"]
    assert fb["level"] == 110.0 and fb["high"] == 115.0 and fb["close"] == 105.0
    assert fb["prior_weeks_n"] == 21 and fb["version"] == W.WK_VERSION
    assert fb["definition"] == "wk_fb_v1: high above the prior complete weeks' high, close at/under it"
    assert set(fb) == {"level", "level_week", "week", "high", "close", "volume", "rvol", "prior_weeks_n", "definition",
                       "version"}


def test_failed_breakout_requires_close_at_or_under_level():
    at = _fb_context(25, {"o": 100.0, "h": 115.0, "l": 95.0, "c": 110.0})
    assert at["failed_breakout"]["close"] == 110.0           # AT the level counts
    over = _fb_context(25, {"o": 100.0, "h": 115.0, "l": 95.0, "c": 110.01})
    assert over["failed_breakout"] is None
    under_high = _fb_context(25, {"o": 100.0, "h": 110.0, "l": 95.0, "c": 105.0})
    assert under_high["failed_breakout"] is None             # a high AT the level is not above it
    assert "stayed under" in under_high["failed_breakout_why"]


def test_real_breakout_is_not_failed():
    out = _fb_context(25, {"o": 100.0, "h": 130.0, "l": 99.0, "c": 125.0})
    assert out["failed_breakout"] is None
    assert "a breakout, not a failed one" in out["failed_breakout_why"]


def test_failed_breakout_unknown_definition_serves_none(monkeypatch):
    monkeypatch.setattr(WP, "LUK_WK_RESIST", "pivot")
    out = _fb_context(25, {"o": 100.0, "h": 115.0, "l": 95.0, "c": 105.0})
    assert out["failed_breakout"] is None and "unknown resistance definition" in out["failed_breakout_why"]


# ── 7. change of character ───────────────────────────────────────────────────────────────────────────────────────
def test_coc_components_shape_and_values():
    weeks = _flat_weeks(25) + [{"o": 104.0, "h": 112.0, "l": 80.0, "c": 85.0, "v": 1e7}]
    out = W.context(_weekly_frame_skip(weeks), "2027-01-04", LATE, splits=[])
    comps = {c["key"]: c for c in out["coc"]}
    assert tuple(comps) == W.COC_KEYS
    for c in comps.values():
        assert set(c) == {"key", "label", "ok", "value", "need", "value_text", "need_text"}
    assert comps["bear_range_expansion"]["ok"] is True
    assert comps["elevated_volume"]["ok"] is True
    assert comps["close_deterioration"]["ok"] is True
    assert comps["extended_before"]["ok"] is None             # LUK_WK_EXT_ADR_MULT None → value only
    assert comps["extended_before"]["value"] != W.NOT_SERVED
    assert out["deterioration_n"] == 3


def test_coc_negatives():
    """NEGATIVE: a quiet up-week fires nothing; too little history is None, never False-or-True by guess."""
    weeks = _flat_weeks(25) + [{"o": 99.0, "h": 105.0, "l": 95.0, "c": 104.0, "v": 5e6}]
    comps = {c["key"]: c["ok"] for c in W.context(_weekly_frame_skip(weeks), "2027-01-04", LATE, splits=[])["coc"]}
    assert comps == {"bear_range_expansion": False, "elevated_volume": False, "close_deterioration": False,
                     "extended_before": None}
    one = W.context(_weekly_frame_skip(_flat_weeks(1)), "2027-01-04", LATE, splits=[])
    assert all(c["ok"] is None for c in one["coc"])
    assert one["deterioration_n"] == 0


def test_close_deterioration_modes(monkeypatch):
    # under the prior low but over the weekly 9 EMA (a rising series)
    weeks = [{"o": 50.0 + 2 * i, "h": 55.0 + 2 * i, "l": 48.0 + 2 * i, "c": 52.0 + 2 * i} for i in range(25)]
    weeks.append({"o": 100.0, "h": 101.0, "l": 95.0, "c": 95.5})
    df = _weekly_frame_skip(weeks)
    comp = lambda: next(c for c in W.context(df, "2027-01-04", LATE, splits=[])["coc"]
                        if c["key"] == "close_deterioration")["ok"]
    assert comp() is True
    monkeypatch.setattr(WP, "LUK_WK_CLOSE_DETERIORATION_MODE", "all")
    assert comp() is False
    monkeypatch.setattr(WP, "LUK_WK_CLOSE_DETERIORATION_MODE", "bogus")
    assert comp() is None


def test_extended_before_ok_follows_the_param(monkeypatch):
    weeks = _flat_weeks(25) + [{"o": 104.0, "h": 112.0, "l": 80.0, "c": 85.0}]
    df = _weekly_frame_skip(weeks)
    monkeypatch.setattr(WP, "LUK_WK_EXT_ADR_MULT", -1000.0)
    assert next(c for c in W.context(df, "2027-01-04", LATE, splits=[])["coc"]
                if c["key"] == "extended_before")["ok"] is True
    monkeypatch.setattr(WP, "LUK_WK_EXT_ADR_MULT", 1000.0)
    assert next(c for c in W.context(df, "2027-01-04", LATE, splits=[])["coc"]
                if c["key"] == "extended_before")["ok"] is False


# ── 8. liquidity ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_adv_bucket_edges():
    lo, hi = LC.LUK_WATCH_PXVOL_SPLIT_USD
    assert W.adv_bucket(hi + 1) == "over_500m"
    assert W.adv_bucket(hi) == "100m_500m"
    assert W.adv_bucket(lo) == "100m_500m"
    assert W.adv_bucket(lo - 0.01) == "under_100m"
    for junk in (None, float("nan"), float("inf"), True, "x"):
        assert W.adv_bucket(junk) is None
    days = _days("2026-10-01", "2026-12-18")
    df = _frame(days, closes=[100.0] * len(days), vols=[1_000_000.0] * len(days))
    liq = W.context(df, "2026-12-21", LATE, splits=[])["liquidity"]
    assert liq == {"adv_usd": 100_000_000.0, "adv_sessions": 10, "adv_bucket": "100m_500m", "liquid": True}
    thin = W.context(df.iloc[:9], "2026-10-14", LATE, splits=[])["liquidity"]
    assert thin["adv_usd"] is None and thin["adv_bucket"] is None and thin["liquid"] is None


# ── 9. relative performance ──────────────────────────────────────────────────────────────────────────────────────
def _basis(df):
    return W.context(df, "2026-12-21", LATE, splits=[])["rel_basis"]


def test_missing_sector_or_qqq_reads_none_not_zero():
    stock = _basis(_year())
    rows = W.relative(stock, None, {"daily": [], "weeks": []})
    for r in rows:
        assert r["stock_pct"] is not None
        assert r["sector_pct"] is None and r["bench_pct"] is None
        assert r["stock_vs_sector"] is None and r["sector_vs_bench"] is None
        assert r["why"] == {"sector": "not served", "bench": "not served"}
    # a zero / junk close is not a basis either
    junk = {"daily": [[d, 0.0] for d, _ in stock["daily"]], "weeks": [[w, t, None] for w, t, _ in stock["weeks"]]}
    assert all(r["sector_pct"] is None for r in W.relative(stock, junk, None))
    # NEGATIVE on the stock side: no stock basis → no window dates at all
    assert all(r["anchor"] is None and r["stock_pct"] is None for r in W.relative(None, stock, stock))


def test_relative_same_anchor_every_leg():
    days = _days("2026-10-01", "2026-12-18")
    stock = _basis(_frame(days, [100.0 + i for i in range(len(days))]))
    sector = _basis(_frame(days, [50.0] * len(days)))
    bench = _basis(_frame(days, [200.0 + 2 * i for i in range(len(days))]))
    rows = {r["window"]: r for r in W.relative(stock, sector, bench)}
    d21 = rows["21d"]
    assert d21["end"] == days[-1].isoformat() and d21["anchor"] == days[-1 - 21].isoformat()
    a = 100.0 + (len(days) - 1 - 21)
    assert d21["stock_pct"] == round(((100.0 + len(days) - 1) / a - 1) * 100, 2)
    assert d21["sector_pct"] == 0.0
    assert d21["stock_vs_sector"] == d21["stock_pct"]
    assert rows["1w"]["anchor"] == "2026-12-11" and rows["1w"]["end"] == "2026-12-18"
    # NEGATIVE: a sector basis without the anchor date is "not served", never re-anchored on its own dates
    shifted = {"daily": [r for r in sector["daily"] if r[0] != d21["anchor"]], "weeks": sector["weeks"]}
    got = {r["window"]: r for r in W.relative(stock, shifted, bench)}["21d"]
    assert got["sector_pct"] is None and got["why"]["sector"] == "not served"
    assert got["stock_pct"] == d21["stock_pct"] and got["bench_pct"] == d21["bench_pct"]


def test_context_relative_only_when_given():
    df = _year()
    assert W.context(df, "2026-12-21", LATE, splits=[])["relative"] is None
    b = _basis(df)
    assert W.context(df, "2026-12-21", LATE, splits=[], sector=b, bench=b)["relative"][0]["stock_vs_sector"] == 0.0


def test_sector_etf_for():
    assert W.sector_etf_for("Semiconductors", "Technology") == ("SOXX", "industry")
    assert W.sector_etf_for("Gold", "Basic Materials") == ("GDX", "industry")
    assert W.sector_etf_for("Software—Infrastructure", "Technology") == ("XLK", "sector")
    assert W.sector_etf_for(None, None) == (None, None)
    assert W.sector_etf_for("", "Not A Sector") == (None, None)


# ── 10. split guard ──────────────────────────────────────────────────────────────────────────────────────────────
def _split_frame(adjusted: bool):
    days = _days("2025-12-01", "2026-12-18")
    e = days.index(date(2026, 9, 15))
    closes = [300.0 if (not adjusted and i < e) else 100.0 for i in range(len(days))]
    return _frame(days, closes), [{"execution_date": "2026-09-15", "split_from": 1.0, "split_to": 3.0}]


def test_split_list_unadjusted_nulls_all_weekly_values():
    from sepa.prices import _is_scale_glitch
    df, splits = _split_frame(adjusted=False)
    assert not _is_scale_glitch(100.0, 300.0)                # the 5× line misses a 3-for-1
    out = W.context(df, "2026-12-21", LATE, splits=splits)
    assert out["state"] == "split_suspect"
    assert out["split"]["check"] == "suspect" and out["split"]["split"]["execution_date"] == "2026-09-15"
    for k in ("weeks", "emas", "failed_breakout", "coc", "deterioration_n", "tier_history", "liquidity", "rel_basis",
              "complete_n", "developing", "relative"):
        assert out[k] is None, k
    # NEGATIVE: the adjusted frame with the same split listed reads ok
    adj, splits = _split_frame(adjusted=True)
    assert W.context(adj, "2026-12-21", LATE, splits=splits)["state"] == "ok"
    # a split outside the frame is no concern
    far = [{"execution_date": "2020-01-02", "split_from": 1.0, "split_to": 3.0}]
    assert W.context(df.iloc[200:], "2026-12-21", LATE, splits=far)["state"] in ("ok", "short_history")


def test_scale_glitch_is_a_second_check():
    df = _year()
    df.loc[df.index[100]:, ["open", "high", "low", "close"]] *= 10
    out = W.context(df, "2026-12-21", LATE, splits=[])
    assert out["state"] == "split_suspect" and "scale-glitch" in out["split"]["reason"]
    assert W.context(df, "2026-12-21", LATE, splits=None)["state"] == "split_suspect"


def test_split_unchecked_not_ranked():
    df = _year()
    out = W.context(df, "2026-12-21", LATE, splits=None)
    assert out["state"] == "split_unchecked" and out["state"] != "ok"
    assert out["split"]["check"] == "unchecked"
    assert out["emas"]["ema9"]["value"] is not None          # values served …
    assert W.STATE_TEXT["split_unchecked"] in out["notes"]   # … with the note
    # a split inside the frame that cannot be checked is unchecked too, never ok
    bad = [{"execution_date": "2026-09-15", "split_from": "x", "split_to": 3.0}]
    assert W.context(df, "2026-12-21", LATE, splits=bad)["state"] == "split_unchecked"
    nodate = [{"execution_date": None, "split_from": 1.0, "split_to": 3.0}]
    assert W.context(df, "2026-12-21", LATE, splits=nodate)["state"] == "split_unchecked"


def test_split_ratio_parity_with_tvc_adjusted_check():
    """`ratio_matches_split` is tvc_bars.adjusted_check's test (`:458`) as a pure function — pinned through its seam."""
    from chart_maps import tvc_bars as T
    split = {"execution_date": "2026-09-15", "split_from": 1.0, "split_to": 3.0}
    expected = 1.0 / 3.0
    for ratio in (1.0 / 3.0, 0.34, 0.5, 0.6, 0.9, 1.0, 1.2, 3.0):
        def fetch(msym, frm, to, cb=None, multiplier=1, timespan="minute", adjusted=True, _r=ratio):
            idx = pd.DatetimeIndex([pd.Timestamp("2026-09-11 04:00", tz="UTC")])
            return pd.DataFrame({"open": [1.0], "high": [1.0], "low": [1.0], "close": [_r * 30.0 if adjusted else 30.0],
                                 "volume": [1.0]}, index=idx)
        got, r = T.adjusted_check("AAA", split, fetch_fn=fetch, cb=object())
        assert got is W.ratio_matches_split(r, expected), ratio
    for junk in ((None, 1 / 3), (0.0, 1 / 3), (-1.0, 1 / 3), (0.5, 1.0), (float("nan"), 0.5)):
        assert W.ratio_matches_split(*junk) is None


# ── 11. states ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_short_history_states():
    for empty in (None, pd.DataFrame(), _year().drop(columns=["volume"])):
        out = W.context(empty, "2026-12-21", LATE, splits=[])
        assert out["state"] == "no_frame" and out["weeks"] is None
    part = _frame(_days("2026-12-16", "2026-12-18"))         # Wed–Fri only
    assert W.context(part, "2026-12-21", LATE, splits=[])["state"] == "partial_start_only"
    n = max(WP.LUK_WK_EMAS)
    short = _weekly_frame_skip(_flat_weeks(n - 1))
    s = W.context(short, "2027-01-04", LATE, splits=[])
    assert s["state"] == "short_history" and s["complete_n"] == n - 1
    assert s["emas"]["ema21"]["value"] is None and s["emas"]["ema9"]["value"] is not None
    assert W.context(_weekly_frame_skip(_flat_weeks(n)), "2027-01-04", LATE, splits=[])["state"] == "ok"
    one_dev = _frame(_days("2026-12-14", "2026-12-16"))       # Mon–Wed of the last week only
    assert W.context(one_dev, "2026-12-17", LATE, splits=[])["state"] == "short_history"


def test_context_keys_and_states_are_closed():
    out = W.context(_year(), "2026-12-21", LATE, splits=[])
    assert tuple(out) == W.WEEKLY_KEYS
    assert out["version"] == W.WK_VERSION == WP.WK_VERSION == 1
    assert out["session"] == "2026-12-21"
    for s in W.WK_STATES:
        assert s in W.STATE_TEXT
    assert tuple(W.context(None, "2026-12-21", LATE)) == W.WEEKLY_KEYS


def test_fault_is_served_as_no_frame(monkeypatch):
    monkeypatch.setattr(W, "_context", lambda *a, **k: 1 / 0)
    out = W.context(_year(), "2026-12-21", LATE, splits=[])
    assert out["state"] == "no_frame" and out["notes"] == ["weekly read failed (ZeroDivisionError)"]


def test_no_score_key():
    out = W.context(_year(), "2026-12-21", LATE, splits=[])

    def keys(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield str(k)
                yield from keys(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                yield from keys(v)
    ks = list(keys(out))
    assert ks and not [k for k in ks if "score" in k.lower() or "grade" in k.lower()]


def test_served_doc_is_mongo_safe():
    """Every dict key is a str (BSON) and every float finite."""
    out = W.context(_year(), "2026-12-21", LATE, splits=[], sector=_basis(_year()), bench=None)

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                assert isinstance(k, str), k
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
        elif isinstance(x, float):
            assert math.isfinite(x)
    walk(out)


# ── 12. parity with the daily scalar ─────────────────────────────────────────────────────────────────────────────
def test_weekly_ema9_scalar_parity():
    """`facts.weekly_ema9` (the developing week included) is untouched; on a frame ending on a complete Friday with no
    partial first week, the engine's complete-weeks 9 EMA equals it."""
    df = _year()                                             # Mon 2025-12-01 .. Fri 2026-12-18
    scalar = D._weekly_ema9(df)
    out = W.context(df, "2026-12-21", LATE, splits=[])
    assert out["emas"]["ema9"]["value"] == pytest.approx(scalar, abs=1e-4)
    from chart_maps import ema_frames as EF
    d = df.copy()
    wk = EF.resample_ohlcv(d, "weekly")
    assert scalar == EF.ema_values(list(wk["close"]), span=9, min_periods=9)[-1]
    # mid-week the scalar still counts the developing week; the engine does not
    mid = df[df.index <= pd.Timestamp("2026-12-16")]
    mid = mid.copy()
    mid.loc[mid.index[-3:], "close"] = 60.0
    assert D._weekly_ema9(mid) != W.context(mid, "2026-12-17", LATE, splits=[])["emas"]["ema9"]["value"]
    assert W.context(mid, "2026-12-17", LATE, splits=[])["emas"]["ema9"]["value"] == \
        W.context(df[df.index <= pd.Timestamp("2026-12-11")], "2026-12-14", LATE, splits=[])["emas"]["ema9"]["value"]


# ── 13. no literal thresholds ────────────────────────────────────────────────────────────────────────────────────
def _numeric_compares(src: str) -> list:
    hits = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Compare):
            for o in [n.left] + list(n.comparators):
                x = o.operand if isinstance(o, ast.UnaryOp) else o
                if isinstance(x, ast.Constant) and isinstance(x.value, (int, float)) and not isinstance(x.value, bool):
                    hits.append(n.lineno)
    return hits


def test_thresholds_are_named_params():
    src = (PKG / "weekly.py").read_text()
    assert _numeric_compares(src) == []
    # the scan is live: a literal compare would be caught
    assert _numeric_compares("x = a > 1.0\ny = 0 <= b\nz = c == -2") == [1, 2, 3]
    # every research parameter carries UNMEASURED and a cite / MINE / derived tag on its line
    for line in (PKG / "weekly_params.py").read_text().splitlines():
        if line and line[0].isupper() and "=" in line.split("#")[0]:
            name = line.split("=")[0].strip()
            if name == "WK_VERSION":
                continue
            assert "UNMEASURED" in line, name
            assert any(tag in line for tag in ("LUK ", "MINE", "derived")), name
    assert WP.LUK_WEEKLY_ON is False and WP.LUK_HALF_DAY_CLOSE_ON is False
    assert WP.LUK_WK_EMAS == (9, 21) and WP.LUK_WK_RVOL_WEEKS == 10 and WP.LUK_WK_RVOL_BASIS == "per_session"
    assert WP.LUK_WK_RVOL_MIN == 1.0 and WP.LUK_WK_RANGE_PRIOR_WEEKS == 1
    assert WP.LUK_WK_CLOSE_DETERIORATION == ("below_prior_low", "below_w9")
    assert WP.LUK_WK_CLOSE_DETERIORATION_MODE == "any"
    assert WP.LUK_WK_RESIST == "horizon_high" and WP.LUK_WK_RESIST_MIN_WEEKS == 21
    assert WP.LUK_WK_TIER_MIN_BARS == 150 and WP.LUK_WK_EXT_ADR_MULT is None
    assert WP.LUK_WK_REL_WINDOWS == ("1w", 21) and WP.LUK_WK_BENCH == "QQQ"
    assert WP.LUK_WK_LIQUID_MIN_USD == 100_000_000 and WP.LUK_WK_WATCH_MAX == 25
    assert WP.LUK_WK_RANK_KEY == ("liquid", "former_lead", "failed_weekly_breakout", "deterioration_n", "adv_usd")
    assert WP.LUK_WK_WARM_PRIOR_WATCH is True
    assert dict(WP.LUK_WK_SECTOR_ETFS) == {"semiconductor": "SOXX", "gold": "GDX"}


def test_weekly_module_reads_no_io():
    """PURE: no fetch, no Mongo, no push in weekly.py / weekly_params.py."""
    banned = ("load_prices", "fetch_frame", "fetch_splits", "requests", "pymongo", "_mongo", "store", "push", "alerts",
              "_http")
    for f in ("weekly.py", "weekly_params.py"):
        tree = ast.parse((PKG / f).read_text())
        names = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                names.add(n.module or "")
                names |= {a.name for a in n.names}
            elif isinstance(n, ast.Import):
                names |= {a.name for a in n.names}
            elif isinstance(n, ast.Attribute):
                names.add(n.attr)
        assert not [b for b in banned if any(b in x for x in names)], f


def test_served_words_say_reversal_never_the_b_word():
    import re
    for f in ("weekly.py", "weekly_params.py"):
        assert not re.search("b" + "ounc", (PKG / f).read_text(), re.I), f
