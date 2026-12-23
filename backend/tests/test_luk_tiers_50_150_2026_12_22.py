"""🥇 Luk 2026-12-22 (BUILD SPEC luk-shorts §3.3, package B-daily-tiers): the tier on the close vs the 50 and 150 EMA,
the $-volume chip, the six short-side daily facts, the no-prev-bar memo (Rev 2, C1), the index 50 EMA words and the
tier-count row. NEGATIVES throughout: ties → Mediocre, short windows → None, a real breakout is no failed one, a failed
fetch stores nothing and is retried, a no_prev_bar name is fetched once, an old-shape doc is refused."""
from __future__ import annotations

import inspect
import re
from datetime import date

import pandas as pd
import pytest

from chart_maps import ema_frames as EF
from chart_maps.gajjala import store as GS
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as DA
from chart_maps.luk import market_state as MS
from chart_maps.luk import screens as SC
from chart_maps.luk import tiers as T
from orderflow.signals import ema
from sepa.adr import adr_pct
from tests.test_luk_daily import NOW, SESSION, D, at, fake_luk, frame

B_WORD = re.compile("b" + "ounc", re.I)
EDGE = re.compile(r"\bedge\b", re.I)
NEW_KEYS = ("prev_ema9", "below50_sessions", "weekly_ema9", "ext_w9_adr", "was_parabolic", "failed_breakout_date")
KEY = f"{SESSION.isoformat()}|AAA"


def bars(closes, *, last=D, hl=0.5, highs=None):
    idx = pd.bdate_range(end=pd.Timestamp(last), periods=len(closes))
    hi = highs if highs is not None else [c + hl for c in closes]
    return pd.DataFrame({"open": closes, "high": hi, "low": [c - hl for c in closes], "close": closes,
                         "volume": [1e6] * len(closes)}, index=pd.DatetimeIndex(idx))


def flat_then(last_closes, n=100, base=100.0, hl=1.0):
    return bars([base] * (n - len(last_closes)) + list(last_closes), hl=hl)


# ── tiers: close vs the 50 and the 150 EMA ─────────────────────────────────────────────────────────────────────
def test_the_tier_emas_are_his_constant_and_the_texts_follow_it():
    assert LC.LUK_TIER_EMAS == (50, 150) and LC.LUK_TIER_RULE == "close_vs_50_150"
    for t in T.TIERS:
        assert "the 50 and the 150 EMA" in T.TIER_TEXT[t]


def test_facts_tier_is_the_close_vs_the_50_and_150():
    f = DA.facts_from_frame(frame(n=200))
    assert f["close"] > f["ema50"] and f["close"] > f["ema150"] and f["tier"] == "lead"
    down = DA.facts_from_frame(frame(n=200, base=100.0, step=-0.1))
    assert down["tier"] == "lag"


def test_NEGATIVE_the_old_triple_with_the_close_under_the_150_is_not_lead():
    """9 > 21 > 50 (his 2025 Lead) while the close sits under the 150 EMA → Mediocre now, never Lead."""
    closes = [100.0] * 120 + [100.0 - 50.0 * i / 30 for i in range(1, 31)] + [50.0 + 20.0 * i / 50 for i in range(1, 51)]
    f = DA.facts_from_frame(bars(closes))
    assert f["ema9"] > f["ema21"] > f["ema50"], "the old Lead order holds"
    assert f["close"] < f["ema150"] and f["close"] > f["ema50"]
    assert f["tier"] == "mediocre"
    assert T.tier_of(f["close"], f["ema50"], f["ema150"]) == "mediocre"


def test_NEGATIVE_under_150_bars_is_no_tier():
    assert DA.facts_from_frame(frame(n=149))["tier"] is None
    assert DA.facts_from_frame(frame(n=150))["tier"] == "lead"


# ── the $-volume chip ──────────────────────────────────────────────────────────────────────────────────────────
def test_px_vol_text_at_each_boundary():
    lo, hi = LC.LUK_WATCH_PXVOL_SPLIT_USD
    assert (lo, hi) == (100_000_000, 500_000_000)
    assert T.px_vol_text(hi + 1) == "$ volume over $500M — his first list"
    assert T.px_vol_text(hi) == "$ volume $100M–$500M — his second list"            # both ends included
    assert T.px_vol_text(lo) == "$ volume $100M–$500M — his second list"
    assert T.px_vol_text(lo + 1) == T.px_vol_text(lo)


@pytest.mark.parametrize("v", [LC.LUK_WATCH_PXVOL_SPLIT_USD[0] - 1, 0, -5, None, "x", float("nan"), True])
def test_NEGATIVE_px_vol_text_under_the_lower_split_or_junk_is_none(v):
    assert T.px_vol_text(v) is None


def test_px_vol_text_follows_the_constant(monkeypatch):
    monkeypatch.setattr(LC, "LUK_WATCH_PXVOL_SPLIT_USD", (50_000_000, 200_000_000))
    assert T.px_vol_text(60_000_000) == "$ volume $50M–$200M — his second list"
    assert T.px_vol_text(250_000_000) == "$ volume over $200M — his first list"
    assert T.px_vol_text(49_999_999) is None


def test_screen_rows_carry_the_px_vol_chip():
    f = {k: None for k in DA.FACT_KEYS}
    f.update(DA.facts_from_frame(frame(n=200)), px_vol=600_000_000)
    r = SC.row_of("AAA", {"close": 20.0, "open": 19.0, "change_pct": 1.0, "prev_day_close": 19.5}, f, 2e9, "2026-11-02")
    assert r["px_vol_text"] == "$ volume over $500M — his first list"
    assert SC.row_of("AAA", {"close": 20.0}, None, 2e9, "2026-11-02")["px_vol_text"] is None
    assert SC.row_of("AAA", {"close": 20.0}, DA.pending(), 2e9, "2026-11-02")["px_vol_text"] is None


# ── the six new facts ──────────────────────────────────────────────────────────────────────────────────────────
def test_the_new_keys_are_appended_and_the_ema_prefix_trap_is_closed():
    assert DA.FACT_KEYS[-len(NEW_KEYS):] == NEW_KEYS
    assert DA.EMA_SPANS == (9, 21, 50, 150), "no new key starts with 'ema'"
    assert tuple(DA.facts_from_frame(frame(n=200))) == DA.FACT_KEYS


def test_prev_ema9_is_the_9_ema_one_session_earlier():
    df = frame(n=200)
    assert DA.facts_from_frame(df)["prev_ema9"] == pytest.approx(ema(df["close"], 9).iloc[-2])
    assert DA.facts_from_frame(frame(n=10))["prev_ema9"] is not None


def test_NEGATIVE_prev_ema9_needs_one_bar_more_than_the_span():
    assert DA.facts_from_frame(frame(n=9))["prev_ema9"] is None


def test_below50_sessions_counts_the_closes_under_that_days_50_ema():
    df = flat_then([90.0, 89.0, 88.0], n=120)
    e = ema(df["close"], 50)
    assert all(df["close"].iloc[-3:] < e.iloc[-3:]) and df["close"].iloc[-4] >= e.iloc[-4]
    assert DA.facts_from_frame(df)["below50_sessions"] == 3


def test_NEGATIVE_below50_sessions_is_zero_at_or_over_and_none_under_50_bars():
    assert DA.facts_from_frame(frame(n=200))["below50_sessions"] == 0                    # rising: over its 50
    assert DA.facts_from_frame(flat_then([], n=120))["below50_sessions"] == 0          # flat: AT its 50 → 0
    assert DA.facts_from_frame(frame(n=49, step=-0.1, base=100))["below50_sessions"] is None


def test_NEGATIVE_below50_counts_only_bars_whose_50_ema_has_50_closes():
    """50 falling bars: every close after the first sits under the EMA, but only the 50th bar's EMA has 50 closes."""
    assert DA.facts_from_frame(frame(n=50, step=-0.1, base=100))["below50_sessions"] == 1


def test_below50_follows_the_constant_by_name(monkeypatch):
    monkeypatch.setattr(LC, "LUK_SHORT_BREAK_EMA", 20)
    assert DA.facts_from_frame(frame(n=30, step=-0.1, base=100))["below50_sessions"] == 11


def test_weekly_ema9_is_the_ema_frames_engines_own_output():
    df = frame(n=200)
    wk = EF.resample_ohlcv(df, "weekly")
    want = EF.ema_values(list(wk["close"]), span=9, min_periods=9)[-1]
    assert DA.facts_from_frame(df)["weekly_ema9"] == want


def test_the_week_in_progress_counts_as_a_bar():
    wed = date(2026, 10, 28)                                       # a Wednesday: its week is not over
    df = frame(n=200, last=wed)
    wk = EF.resample_ohlcv(df, "weekly")
    assert wk["close"].iloc[-1] == df["close"].iloc[-1], "the partial week's close is the last close"
    assert DA.facts_from_frame(df)["weekly_ema9"] == EF.ema_values(list(wk["close"]), 9, 9)[-1]


def test_NEGATIVE_weekly_ema9_none_under_nine_weeks():
    f = DA.facts_from_frame(frame(n=40))                           # 8 weeks of bars
    assert f["weekly_ema9"] is None and f["ext_w9_adr"] is None


def test_ext_w9_adr_formula():
    df = flat_then([130.0], n=100)
    f = DA.facts_from_frame(df)
    w9, adr = f["weekly_ema9"], adr_pct(df, LC.LUK_ADR_SESSIONS)
    assert f["ext_w9_adr"] == round(((130.0 / w9 - 1) * 100) / adr, 2)
    assert f["ext_w9_adr"] >= LC.LUK_PARABOLIC_ADR_MULT


def test_NEGATIVE_ext_w9_adr_none_when_the_adr_is_missing():
    df = flat_then([130.0], n=100)
    df.iloc[-1, df.columns.get_loc("low")] = 0.0                    # adr_pct refuses a zero low
    f = DA.facts_from_frame(df)
    assert f["weekly_ema9"] is not None and f["ext_w9_adr"] is None


def test_was_parabolic_true_inside_the_window_false_when_never():
    assert DA.facts_from_frame(flat_then([130.0] + [100.0] * 5, n=100))["was_parabolic"] is True
    assert DA.facts_from_frame(flat_then([], n=100))["was_parabolic"] is False


def test_NEGATIVE_was_parabolic_outside_the_window_is_false():
    k = LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS
    assert DA.facts_from_frame(flat_then([130.0] + [100.0] * k, n=100))["was_parabolic"] is False
    assert DA.facts_from_frame(flat_then([130.0] + [100.0] * (k - 1), n=100))["was_parabolic"] is True


def test_NEGATIVE_was_parabolic_none_when_not_computable():
    assert DA.facts_from_frame(frame(n=30))["was_parabolic"] is None              # under nine weeks


def test_the_multiple_at_exactly_the_constant_passes(monkeypatch):
    df = flat_then([130.0], n=100)
    ext = DA.facts_from_frame(df)["ext_w9_adr"]
    monkeypatch.setattr(LC, "LUK_PARABOLIC_ADR_MULT", ext)
    assert DA.facts_from_frame(df)["was_parabolic"] is True
    monkeypatch.setattr(LC, "LUK_PARABOLIC_ADR_MULT", ext + 0.01)
    assert DA.facts_from_frame(df)["was_parabolic"] is False


def _fb(closes_tail, highs_tail, n=60):
    closes = [10.0] * (n - len(closes_tail)) + list(closes_tail)
    highs = [10.5] * (n - len(highs_tail)) + list(highs_tail)
    return bars(closes, highs=highs)


def test_failed_breakout_date_is_the_latest_poke_that_closed_back_under():
    df = _fb([10.4, 10.0, 10.0], [11.0, 10.5, 10.5])
    assert DA.facts_from_frame(df)["failed_breakout_date"] == df.index[-3].date().isoformat()
    df = _fb([10.4, 10.0, 11.0], [11.0, 10.5, 11.2])                # a second poke, closing AT the prior high (11.0)
    assert DA.facts_from_frame(df)["failed_breakout_date"] == df.index[-1].date().isoformat()


def test_NEGATIVE_a_real_breakout_is_not_a_failed_breakout():
    assert DA.facts_from_frame(_fb([10.6], [11.0]))["failed_breakout_date"] is None
    assert DA.facts_from_frame(_fb([], []))["failed_breakout_date"] is None         # no poke at all


def test_NEGATIVE_a_failed_breakout_older_than_the_window_is_none():
    k = LC.LUK_FAILED_BREAKOUT_SESSIONS
    df = _fb([10.4] + [10.0] * k, [11.0] + [10.5] * k)
    assert DA.facts_from_frame(df)["failed_breakout_date"] is None


def test_NEGATIVE_failed_breakout_needs_the_prior_window():
    k = LC.LUK_FAILED_BREAKOUT_SESSIONS
    df = _fb([10.4], [11.0], n=k)                                   # the poke has fewer than k sessions before it
    assert DA.facts_from_frame(df)["failed_breakout_date"] is None


# ── the old-shape luk_daily doc ────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_an_old_shape_doc_is_refused_and_refetched():
    st = fake_luk()
    old = {k: v for k, v in DA.facts_from_frame(frame(n=200)).items() if k not in NEW_KEYS}
    st.upsert_daily(SESSION, "AAA", {"facts": old, "daily_cached_at": at(SESSION, 9, 31), "source": DA.SOURCE_FETCH},
                    now=NOW)
    seen = []
    out = DA.warm(st, SESSION, ["AAA"], now=NOW, cap_new=8, budget_sec=60,
                  fetch=lambda s, d: (seen.append(s), frame(n=200, extra_today=True))[1])
    assert seen == ["AAA"] and out["doc_hits"] == 0 and out["computed"] == 1
    assert set(st.coll(GS.DAILY).docs[KEY]["facts"]) == set(DA.FACT_KEYS)


def test_NEGATIVE_an_old_shape_doc_without_a_fetch_is_pending_never_read():
    st = fake_luk()
    old = {k: v for k, v in DA.facts_from_frame(frame(n=200)).items() if k != "failed_breakout_date"}
    st.upsert_daily(SESSION, "AAA", {"facts": old, "daily_cached_at": at(SESSION, 9, 31), "source": DA.SOURCE_FETCH},
                    now=NOW)
    out = DA.warm(st, SESSION, ["AAA"], now=NOW, cap_new=0, budget_sec=60, fetch=None)
    assert out["doc_hits"] == 0 and DA.is_pending(out["facts"]["AAA"])


# ── the no-prev-bar memo (Rev 2, C1) ───────────────────────────────────────────────────────────────────────────
def _warm(st, fetch, names=("AAA",), cap=8):
    return DA.warm(st, SESSION, list(names), now=NOW, cap_new=cap, budget_sec=60, fetch=fetch)


def test_warm_returns_the_new_counters():
    out = _warm(fake_luk(), None)
    for k in ("fetch_failed", "no_prev_bar", "no_frame_kept"):
        assert out[k] == 0
    assert out["no_frame_syms"] == []


def test_a_frame_without_the_last_market_day_writes_one_marker_with_its_last_bar():
    st = fake_luk()
    out = _warm(st, lambda s, d: frame(n=200, last=date(2026, 10, 29)))
    assert (out["no_frame"], out["no_prev_bar"], out["fetch_failed"]) == (1, 1, 0)
    assert out["no_frame_syms"] == ["AAA:no_prev_bar"] and "AAA" not in out["facts"]
    doc = st.coll(GS.DAILY).docs[KEY]
    assert doc["source"] == "no_prev_bar" == DA.SOURCE_NO_PREV_BAR and doc["facts"] is None
    assert doc["last_bar"] == "2026-10-29" and doc["daily_cached_at"] == NOW.timestamp()
    assert len(st.coll(GS.DAILY).docs) == 1


@pytest.mark.parametrize("bad", ["none", "raise", "empty", "today_only"])
def test_NEGATIVE_a_failed_fetch_stores_nothing_and_the_next_pass_computes(bad):
    st = fake_luk()

    def first(sym, session):
        if bad == "raise":
            raise RuntimeError("provider down")
        if bad == "empty":
            return frame(n=200).iloc[0:0]
        if bad == "today_only":
            return frame(n=1, last=SESSION)
        return None

    one = _warm(st, first)
    assert (one["no_frame"], one["fetch_failed"], one["no_prev_bar"], one["computed"]) == (1, 1, 0, 0)
    assert one["no_frame_syms"] == ["AAA:failed"]
    assert st.coll(GS.DAILY).docs == {}, "NOTHING is stored for a failed fetch"
    seen = []
    two = _warm(st, lambda s, d: (seen.append(s), frame(n=200, extra_today=True))[1])
    assert seen == ["AAA"] and two["computed"] == 1 and two["no_frame_kept"] == 0
    assert two["facts"]["AAA"]["as_of"] == D.isoformat()


def test_NEGATIVE_facts_from_frame_answering_nothing_or_raising_is_a_failed_fetch(monkeypatch):
    st = fake_luk()
    monkeypatch.setattr(DA, "facts_from_frame", lambda df: None)
    one = _warm(st, lambda s, d: frame(n=200))
    assert one["fetch_failed"] == 1 and st.coll(GS.DAILY).docs == {}
    monkeypatch.setattr(DA, "facts_from_frame", lambda df: 1 / 0)
    two = _warm(st, lambda s, d: frame(n=200))
    assert two["fetch_failed"] == 1 and two["no_frame_syms"] == ["AAA:failed"] and st.coll(GS.DAILY).docs == {}


def test_NEGATIVE_a_no_prev_bar_name_is_fetched_once_per_session():
    st = fake_luk()
    _warm(st, lambda s, d: frame(n=200, last=date(2026, 10, 29)))
    two = _warm(st, lambda s, d: pytest.fail("a no_prev_bar name is never fetched again this session"))
    assert two["no_frame_kept"] == 1 and two["fetched"] == 0 and two["untrusted"] == 0
    assert "AAA" not in two["facts"], "no facts slot — not even Pending"
    assert two["no_frame"] == 0 and two["no_frame_syms"] == []


def test_NEGATIVE_the_marker_never_spends_a_fetch_slot():
    st = fake_luk()
    _warm(st, lambda s, d: frame(n=200, last=date(2026, 10, 29)))
    seen = []
    out = _warm(st, lambda s, d: (seen.append(s), frame(n=200))[1], names=("AAA", "BBB"), cap=1)
    assert seen == ["BBB"] and out["computed"] == 1 and out["no_frame_kept"] == 1


def test_NEGATIVE_a_marker_of_another_session_is_ignored():
    st = fake_luk()
    st.upsert_daily(date(2026, 10, 30), "AAA", {"facts": None, "daily_cached_at": at(D, 9, 0),
                                                "source": DA.SOURCE_NO_PREV_BAR, "last_bar": "2026-10-28"}, now=NOW)
    seen = []
    out = _warm(st, lambda s, d: (seen.append(s), frame(n=200))[1])
    assert seen == ["AAA"] and out["computed"] == 1 and out["no_frame_kept"] == 0


def test_NEGATIVE_fetch_none_writes_no_marker_and_still_honours_one():
    st = fake_luk()
    out = _warm(st, None)
    assert st.coll(GS.DAILY).docs == {} and DA.is_pending(out["facts"]["AAA"])
    _warm(st, lambda s, d: frame(n=200, last=date(2026, 10, 29)))
    before = dict(st.coll(GS.DAILY).docs)
    pre = _warm(st, None)
    assert pre["no_frame_kept"] == 1 and "AAA" not in pre["facts"]
    assert st.coll(GS.DAILY).docs == before


def test_NEGATIVE_a_marker_never_yields_facts():
    st = fake_luk()
    _warm(st, lambda s, d: frame(n=200, last=date(2026, 10, 29)))
    doc = st.coll(GS.DAILY).docs[KEY]
    assert DA._own_doc_facts(doc, D) is None
    assert DA._own_doc_facts(dict(doc, facts={}), D) is None


def test_no_frame_syms_names_each_name_with_its_kind():
    st = fake_luk()

    def fetch(sym, session):
        return {"AAA": None, "BBB": frame(n=200, last=date(2026, 10, 29)), "CCC": frame(n=200)}.get(sym)

    out = _warm(st, fetch, names=("AAA", "BBB", "CCC", "DDD"), cap=3)
    assert out["no_frame_syms"] == ["AAA:failed", "BBB:no_prev_bar"]
    assert (out["no_frame"], out["fetch_failed"], out["no_prev_bar"], out["computed"], out["deferred"]) == (2, 1, 1, 1, 1)
    assert len(out["no_frame_syms"]) <= 3
    assert set(st.coll(GS.DAILY).docs) == {f"{SESSION.isoformat()}|BBB", f"{SESSION.isoformat()}|CCC"}


def test_NEGATIVE_a_marker_write_fault_is_ignored():
    class Boom:
        def coll(self, name):
            return None

        def upsert_daily(self, *a, **k):
            raise RuntimeError("mongo down")

    out = DA.warm(Boom(), SESSION, ["AAA"], now=NOW, cap_new=8, budget_sec=60,
                  fetch=lambda s, d: frame(n=200, last=date(2026, 10, 29)))
    assert out["no_prev_bar"] == 1 and out["no_frame_syms"] == ["AAA:no_prev_bar"]


# ── index words ────────────────────────────────────────────────────────────────────────────────────────────────
def test_index_state_carries_the_50_ema():
    out = DA.index_state(SESSION, loader=lambda s: frame(n=60, extra_today=True))
    c = frame(n=60)["close"]
    q = out["QQQ"]
    assert q["ema50"] == pytest.approx(ema(c, 50).iloc[-1])
    assert q["dist_50_pct"] == pytest.approx((q["close"] / q["ema50"] - 1) * 100)


def test_NEGATIVE_index_ema50_none_under_50_bars():
    q = DA.index_state(SESSION, loader=lambda s: frame(n=30))["QQQ"]
    assert q["ema9"] is not None and q["ema50"] is None and q["dist_50_pct"] is None


def test_NEGATIVE_a_stored_index_state_without_ema50_reloads():
    st = fake_luk()
    st.set_state(LC.LUK_STATE_INDEX, {"session": SESSION.isoformat(),
                                      "states": {s: {"ema9": 1.0, "ema21": 1.0, "close": 1.0, "dist_9_pct": 0.0}
                                                 for s in LC.LUK_INDEX_SYMBOLS}})
    seen = []
    out = DA.index_state(SESSION, loader=lambda s: (seen.append(s), frame(n=60))[1], store=st, now=NOW)
    assert seen == list(LC.LUK_INDEX_SYMBOLS) and out["QQQ"]["ema50"] is not None
    again = DA.index_state(SESSION, loader=lambda s: pytest.fail("kept for the session"), store=st, now=NOW)
    assert again == out


# ── the market-state block ─────────────────────────────────────────────────────────────────────────────────────
def st9(e9, e21, close, e50=None):
    s = {"ema9": e9, "ema21": e21, "close": close}
    if e50 is not None:
        s["ema50"] = e50
    return s


def test_NEGATIVE_nine_21_only_states_and_no_breadth_equal_todays_block_exactly():
    b = MS.block({"QQQ": st9(2.0, 1.0, 2.04), "IWM": st9(1.0, 2.0, 1.0)})
    assert b == {"title": "🧭 Indices", "note": MS.NOTE, "rows": [
        {"symbol": "QQQ", "text": "QQQ: 9 EMA over 21", "dist_text": "QQQ +2.0% vs its 9 EMA"},
        {"symbol": "IWM", "text": "IWM: 9 EMA under 21 — his not-favourable-for-longs read",
         "dist_text": "IWM +0.0% vs its 9 EMA"}]}


def test_qqq_under_its_50_row():
    b = MS.block({"QQQ": st9(99.0, 100.0, 98.0, e50=100.0)})
    row = b["rows"][2]
    assert row == {"symbol": "QQQ·50",
                   "text": "QQQ is under its 50 EMA — he calls that level resistance and expects chop (0:44:16, 0:50:26)",
                   "dist_text": "QQQ -2.0% vs its 50 EMA"}
    assert b["rows"][:2] == MS.block({"QQQ": st9(99.0, 100.0, 98.0)})["rows"], "today's rows first, unchanged"


@pytest.mark.parametrize("close", [102.0, 100.0])
def test_qqq_over_or_at_its_50_row(close):
    row = MS.block({"QQQ": st9(99.0, 100.0, close, e50=100.0)})["rows"][2]
    assert row["symbol"] == "QQQ·50" and row["text"] == "QQQ is above its 50 EMA"


def test_the_iwm_lagging_row():
    rows = MS.block({"QQQ": st9(1, 1, 102.0, e50=100.0), "IWM": st9(1, 1, 98.0, e50=100.0)})["rows"]
    assert [r["symbol"] for r in rows] == ["QQQ", "IWM", "QQQ·50", "IWM·QQQ"]
    assert rows[3]["text"] == ("IWM is under its 50 EMA while QQQ holds above its own — he reads IWM lagging as a "
                               "warning for longs (2:05:33)")


@pytest.mark.parametrize("q,i", [(98.0, 97.0), (102.0, 101.0), (100.0, 98.0), (102.0, 100.0), (102.0, None)])
def test_NEGATIVE_no_iwm_row_unless_iwm_under_and_qqq_over(q, i):
    states = {"QQQ": st9(1, 1, q, e50=100.0), "IWM": st9(1, 1, i, e50=100.0) if i else st9(1, 1, 1.0)}
    assert "IWM·QQQ" not in [r["symbol"] for r in MS.block(states)["rows"]]


def test_the_breadth_row():
    b = MS.block({}, breadth={"lead": 4, "mediocre": 7, "lag": 12, "pending": 3})
    assert b["rows"][-1] == {"symbol": "tiers", "dist_text": None, "text": (
        "On his three screens now: Lead 4 · Mediocre 7 · Lag 12 · 3 not read yet — he watches names slip from Lead "
        "toward Lag (2:06:52)")}
    b = MS.block({}, breadth={"lead": 1, "mediocre": 0, "lag": 2})
    assert b["rows"][-1]["text"].startswith("On his three screens now: Lead 1 · Mediocre 0 · Lag 2 — ")


@pytest.mark.parametrize("junk", [None, [], "x", 3])
def test_NEGATIVE_no_breadth_row_without_a_breadth_dict(junk):
    assert [r["symbol"] for r in MS.block({}, breadth=junk)["rows"]] == list(LC.LUK_INDEX_SYMBOLS)


def test_the_50_words_follow_the_constant(monkeypatch):
    monkeypatch.setattr(LC, "LUK_INDEX_TREND_EMA", 40)
    row = MS.block({"QQQ": st9(1, 1, 98.0, e50=100.0)})["rows"][2]
    assert row["symbol"] == "QQQ·40" and row["text"].startswith("QQQ is under its 40 EMA")


def test_NEGATIVE_the_block_is_words_only_never_a_gate():
    b = MS.block({"QQQ": st9(1, 1, 102.0, e50=100.0), "IWM": st9(1, 1, 98.0, e50=100.0)},
                 breadth={"lead": 1, "mediocre": 1, "lag": 1, "pending": 1})
    assert set(b) == {"title", "rows", "note"}
    for r in b["rows"]:
        assert set(r) == {"symbol", "text", "dist_text"}
        assert all(v is None or isinstance(v, str) for v in r.values())
    for name in ("trend_row", "lag_row", "breadth_row", "TREND_SYMBOL", "LAG_SYMBOL", "BREADTH_SYMBOL"):
        for mod in ("run", "detectors", "alerts", "screens", "ledger"):
            src = inspect.getsource(__import__(f"chart_maps.luk.{mod}", fromlist=[mod]))
            assert f"MS.{name}" not in src, (mod, name)


def test_no_b_word_no_edge_in_the_new_words():
    texts = [MS.TREND_UNDER, MS.TREND_OVER, MS.TREND_DIST_TEXT, MS.LAG_TEXT, MS.BREADTH_TEXT, MS.BREADTH_PENDING,
             T.PX_VOL_OVER_TEXT, T.PX_VOL_SPLIT_TEXT] + list(T.TIER_TEXT.values())
    for s in texts:
        assert not B_WORD.search(s) and not EDGE.search(s), s
