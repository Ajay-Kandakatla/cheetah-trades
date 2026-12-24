"""WP-5 — research context snapshot: sources, execution, outcomes, snapshot, store, probe and driver (spec 2026-12-24
§3, §4.4, §4.4a, §4.5). RESEARCH ONLY: no Mongo, no network, no key; the store writes only under tmp_path."""
from __future__ import annotations

import ast
import io
import json
import os
import socket
from datetime import date, datetime, timedelta, timezone

import pytest

from research_context import constants as C
from research_context import execution as X
from research_context import outcomes as O
from research_context import schema as S
from research_context import sessions as SS
from research_context import snapshot as SN
from research_context import sources as SRC
from research_context import store as ST
from tests._research_ctx_fakes import FakeDb, daily_frame, et_dt, market_days, meta

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(BACKEND, "research_context")
D = date(2026, 12, 23)                       # a full session (12-24 is a half day)
T = et_dt(2026, 12, 23, 11, 5)               # entry bar close
P = T + timedelta(seconds=71)                # claimed_at


# ── builders ──────────────────────────────────────────────────────────────────────────────────────────────────────
def gg_doc(**kw):
    d = {"_id": "GG:2026-12-23|NTZ|reversal_squeeze", "date": "2026-12-23", "symbol": "NTZ",
         "setup": "reversal_squeeze", "mode": "live", "entry_bar_t": "2026-12-23 11:05", "frame": "5m",
         "trigger": 0.40, "stop": 0.3819, "price": 0.401, "at": "2026-12-23T16:05:40+00:00",
         "claimed_at": P.astimezone(timezone.utc).isoformat(), "state": "pushed", "result": {"sent": 2},
         "would_push": {"title": "x"}, "break_on": "body_close", "break_close": 0.405}
    d.update(kw)
    return d


def minutes(day, start_et, n, *, px=1.0, step=0.0, vol=1000.0, hi_add=0.01, lo_sub=0.01):
    """1-minute bars (t_start_utc, o, h, l, c, v) from an ET wall time."""
    out = []
    t = datetime.combine(day, start_et, tzinfo=SS.ET)
    for i in range(n):
        c = px + step * i
        out.append(((t + timedelta(minutes=i)).astimezone(timezone.utc), c, c + hi_add, c - lo_sub, c, vol))
    return out


def sig(**kw):
    s = SN.signal_of(gg_doc(), "gajjala")
    s.update(kw)
    return s


def empty_liq():
    return {"adv_usd_50": S.field("adv_usd_50", None, kind="measured", source="t", as_of=None, reason="short_history"),
            "session_usd": S.field("session_usd", None, kind="measured", source="t", as_of=None,
                                   reason="minutes_not_cached")}


def quote(t, bid=0.40, ask=0.41, bs=100, asz=200, basis="historical_nbbo"):
    return {"bid": bid, "ask": ask, "bid_size": bs, "ask_size": asz, "t": t, "basis": basis}


def r_fields(block):
    return {k: block[k] for k in X.R_FIELDS}


def make_row(doc=None, strategy="gajjala", **blocks):
    s = SN.signal_of(doc or gg_doc(), strategy)
    exe = X.read(s, None, [], empty_liq(), SRC.flags({}, s["published_t"]), s["bar_close_t"], s["published_t"])
    return SN.row(s, dict({"execution": exe}, **blocks), "rebuilt", "seg-abc", captured_t=P + timedelta(hours=8))


# ── signals, allow-list, ids ──────────────────────────────────────────────────────────────────────────────────────
def test_volume_dried_and_cross_rows_are_never_signals():
    for _id in ("GGD:2026-12-23|NTZ|bull_flag", "GGX:2026-12-23|NTZ|bull_flag", "GGS:2026-12-23|NTZ|5m",
                "SHADOW:GGD:2026-12-23|NTZ|x", "GG1:2026-12-23|NTZ|x", "GG:2026-12-23|NTZ|x#late", "", None):
        assert SN.is_signal(_id, "gajjala") is False
        assert SN.signal_of(gg_doc(_id=_id), "gajjala") is None
    assert SN.is_signal("GG:2026-12-23|NTZ|x", "gajjala") and SN.is_signal("SHADOW:GG:2026-12-23|NTZ|x", "gajjala")
    assert SN.is_signal("LUK:2026-12-23|GDX|pullback", "luk_long")
    assert not SN.is_signal("LUK:2026-12-23|GDX|pullback#late", "luk_long")
    assert not SN.is_signal("GG:2026-12-23|GDX|pullback", "luk_long")


def test_event_id_is_the_mcp_join_key():
    assert SN.event_id("GG:x", "gajjala") == "gg:alert:GG:x"
    assert SN.event_id("LUK:x", "luk_long") == "luk:alert:LUK:x"
    assert SN.event_id("SHADOW:LUK:x", "luk_short") == "luk:short:SHADOW:LUK:x"


def test_state_and_result_never_reach_a_row():
    s = SN.signal_of(gg_doc(), "gajjala")
    for k in ("state", "result", "would_push", "note"):
        assert k not in s
    r = make_row()
    blob = json.dumps(r)
    assert "pushed" not in blob and '"result"' not in blob and "would_push" not in blob
    with pytest.raises(SN.SnapshotError):
        SN.row(dict(s, state="pushed"), {}, "rebuilt", "seg")


def test_gg_like_keeps_only_ema_hold():
    blk = {"v": 3, "verdict": "gg_like", "failed": [], "entry_bar_t": "2026-12-23 11:05", "as_of": "x",
           "checks": [{"key": "base_bars", "ok": True, "value": 9}, {"key": "ema_hold", "ok": True, "value": 0,
                                                                     "bars": 6, "need": "fast", "text": "t"}]}
    s = SN.signal_of(gg_doc(gg_like=blk), "gajjala")
    assert s["gg_like"] == {"entry_bar_t": "2026-12-23 11:05", "as_of": "x",
                            "checks": [{"key": "ema_hold", "ok": True, "value": 0, "bars": 6, "need": "fast"}]}


def test_naive_entry_bar_t_is_et_never_utc():
    s = SN.signal_of(gg_doc(), "gajjala")
    assert s["bar_close_t"] == T
    assert (s["published_t"] - s["bar_close_t"]).total_seconds() == 71


def test_live_mode_raises_and_only_rebuilt_is_stored(tmp_path):
    s = SN.signal_of(gg_doc(), "gajjala")
    with pytest.raises(SN.NotApproved):
        SN.row(s, {}, "live", "seg")
    with pytest.raises(SN.SnapshotError):
        SN.row(s, {}, "backfill", "seg")
    st = ST.Store(str(tmp_path))
    r = make_row()
    with pytest.raises(ST.StoreError):
        st.append([dict(r, mode="live")])


def test_lane_and_receipt_fields_in_a_row_raise():
    s = SN.signal_of(gg_doc(), "gajjala")
    for k in ("ordered_at", "fill_t", "fill_px", "notional", "order_source", "receipts"):
        bad = S.field("x", 1.0, kind="copied", source="t", as_of=None, inputs={k: 1})
        with pytest.raises(SN.SnapshotError):
            SN.row(s, {"execution": {"x": bad}}, "rebuilt", "seg")
    with pytest.raises(SN.SnapshotError):
        SN.row(dict(s, fill_t="2026-12-23T16:07:00+00:00"), {}, "rebuilt", "seg")


def test_rule_segment_pre_body_close_and_needs_a_hash():
    doc = gg_doc()
    doc.pop("break_on")
    s = SN.signal_of(doc, "gajjala")
    assert SN.row(s, {}, "rebuilt", None)["rule_segment"] == C.SEGMENT_PRE_BODY_CLOSE
    with pytest.raises(SN.SnapshotError):
        SN.row(SN.signal_of(gg_doc(), "gajjala"), {}, "rebuilt", None)
    r = make_row()
    assert r["rule_segment"] == "seg-abc" and r["rule_segment_basis"] == "at_capture"
    assert r["feed_candidate_id"]["reason"] == "feed_not_landed"
    assert r["_id"] == "rc1|gg:alert:GG:2026-12-23|NTZ|reversal_squeeze|rebuilt"


def test_a_non_field_block_value_raises_and_no_score_key():
    s = SN.signal_of(gg_doc(), "gajjala")
    with pytest.raises(SN.SnapshotError):
        SN.row(s, {"execution": {"x": 1.0}}, "rebuilt", "seg")
    with pytest.raises(S.ScoreLeak):
        SN.row(s, {"execution": {"score": S.field("y", 1.0, kind="measured", source="t", as_of=None)}},
               "rebuilt", "seg")


def test_times_after_P_are_refused():
    s = SN.signal_of(gg_doc(), "gajjala")
    with pytest.raises(SN.SnapshotError):
        SN.row(s, {}, "rebuilt", "seg", times={"quote_t": P + timedelta(seconds=1)})


# ── execution block ───────────────────────────────────────────────────────────────────────────────────────────────
def test_ntz_risk_and_rebuilt_quote_is_not_captured_live():
    s = sig()
    out = X.read(s, None, [], empty_liq(), {}, T, P)
    assert out["risk_ps"]["value"] == pytest.approx(0.0181)
    for k in ("quote", "exec_px", "spread_over_risk", "extension_r", "quote_age_s"):
        assert out[k]["value"] is None and out[k]["reason"] == "not_captured_live"
    assert out["close_extension_r"]["value"] == pytest.approx((0.405 - 0.40) / 0.0181)


def test_zero_risk_nulls_every_r_ratio_and_keeps_the_row():
    s = sig(trigger=0.40, stop=0.40)
    lv = [{"price": 1.0, "source": "psy_level", "date": None}]
    out = X.read(s, quote(P - timedelta(seconds=5)), lv, empty_liq(), {}, T, P)
    assert out["risk_ps"]["reason"] == "zero_risk"
    for k, f in r_fields(out).items():
        assert f["value"] is None, k
    assert out["obstacle_r"]["reason"] == "zero_risk" and out["exec_px"]["value"] == 0.41
    row = SN.row(s, {"execution": out}, "rebuilt", "seg")
    assert row["blocks"]["execution"]["risk_ps"]["reason"] == "zero_risk"


def test_inverted_stop_is_invalid_stop_for_both_sides():
    assert X.read(sig(trigger=0.40, stop=0.41), None, [], empty_liq(), {}, T, P)["risk_ps"]["reason"] == "invalid_stop"
    short = dict(sig(), side="short", trigger=10.0, stop=9.5)
    assert X.read(short, None, [], empty_liq(), {}, T, P)["risk_ps"]["reason"] == "invalid_stop"
    short = dict(sig(), side="short", trigger=10.0, stop=10.28)
    assert X.read(short, None, [], empty_liq(), {}, T, P)["risk_ps"]["value"] == pytest.approx(0.28)


def test_crossed_missing_and_untimed_quotes_give_null():
    s = sig()
    crossed = X.read(s, quote(P, bid=0.42, ask=0.41), [], empty_liq(), {}, T, P)
    assert crossed["exec_px"]["reason"] == "quote_crossed" and crossed["extension_r"]["value"] is None
    nob = X.read(s, quote(P, bid=None), [], empty_liq(), {}, T, P)
    assert nob["exec_px"]["reason"] == "no_quote"
    untimed = X.read(s, dict(quote(P), t=None), [], empty_liq(), {}, T, P)
    assert untimed["exec_px"]["reason"] == "quote_no_timestamp"
    study = X.read(s, None, [], empty_liq(), {}, T, P, quote_missing_reason="no_quote")
    assert study["exec_px"]["reason"] == "no_quote"
    nobasis = X.read(s, dict(quote(P), basis=None), [], empty_liq(), {}, T, P)
    assert nobasis["exec_px"]["value"] is None


def test_a_quote_stamped_after_P_is_refused():
    with pytest.raises(SRC.LookAheadError):
        X.read(sig(), quote(P + timedelta(milliseconds=1)), [], empty_liq(), {}, T, P)
    with pytest.raises(SRC.LookAheadError):
        X.read(sig(), None, [], empty_liq(), {}, T, T - timedelta(seconds=1))


def test_stale_quote_nulls_ratios_and_ns_stamps_parse():
    s = sig()
    old = quote(P - timedelta(seconds=C.QUOTE_MAX_AGE_SEC + 1))
    out = X.read(s, old, [], empty_liq(), {}, T, P)
    assert out["extension_r"]["reason"] == "stale_quote" and out["quote_age_s"]["value"] == C.QUOTE_MAX_AGE_SEC + 1
    ns = int((P - timedelta(seconds=2)).timestamp() * 1e9)
    ok = X.read(s, dict(quote(None), sip_timestamp=ns), [], empty_liq(), {}, T, P)
    assert ok["quote_age_s"]["value"] == pytest.approx(2.0)
    assert ok["extension_r"]["value"] == pytest.approx((0.41 - 0.40) / 0.0181)
    assert ok["spread_over_risk"]["value"] == pytest.approx(0.01 / 0.0181)


def test_short_uses_bid_and_negative_extension_is_kept():
    short = dict(sig(), side="short", trigger=10.0, stop=10.28, entry_bar_close=9.9)
    out = X.read(short, quote(P, bid=10.05, ask=10.06), [], empty_liq(), {}, T, P)
    assert out["exec_px"]["value"] == 10.05
    assert out["extension_r"]["value"] == pytest.approx(-0.05 / 0.28)
    assert out["close_extension_r"]["value"] == pytest.approx(0.1 / 0.28)


def test_obstacles_direction_nearest_and_never_clear():
    s = sig()
    lv = [{"price": 0.39, "source": "prior_day_low", "date": "2026-12-22"},
          {"price": 0.45, "source": "prior_day_high", "date": "2026-12-22"},
          {"price": 1.0, "source": "psy_level", "date": None}]
    out = X.read(s, None, lv, empty_liq(), {}, T, P)
    assert [o["price"] for o in out["obstacles"]["value"]] == [0.45, 1.0]
    assert out["obstacle_r"]["value"] == pytest.approx(0.05 / 0.0181)
    none = X.read(s, None, lv[:1], empty_liq(), {}, T, P)
    assert none["obstacle_r"]["reason"] == "no_obstacle_found" and none["obstacles"]["value"] is None
    assert "clear" not in json.dumps(none).lower()


def test_a_zone_never_enters_obstacle_r():
    s = sig()
    with pytest.raises(X.RefusedError):
        X.read(s, None, [{"price": 0.5, "source": "daily_zone_edge", "date": "2026-12-20"}], empty_liq(), {}, T, P)
    out = X.read(s, None, [], empty_liq(), {}, T, P, zone_levels=[{"price": 0.42}])
    assert out["obstacle_r"]["reason"] == "no_obstacle_found"
    assert out["zone_obstacle_r"]["value"] == pytest.approx(0.02 / 0.0181)
    assert X.read(s, None, [], empty_liq(), {}, T, P)["zone_obstacle_r"]["reason"] == "not_covered"


# ── sources ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _daily(end=date(2026, 12, 22), n=60):
    days = market_days(end, n)
    return days, daily_frame(days, [10.0 + i * 0.1 for i in range(n)])


def test_levels_from_bars_only_and_later_bars_change_nothing():
    days, df = _daily()
    mins = minutes(D, datetime.min.time().replace(hour=9, minute=30), 120, px=10.0, step=0.01)
    lv = SRC.levels(mins, df, D, T, "gajjala", entry_frame_min=5)
    src = {x["source"] for x in lv}
    assert {"day_high_before_entry_bar", "day_low_before_entry_bar", "prior_day_high", "prior_day_low",
            "prior_week_high", "prior_week_low", "psy_level"} == src
    dh = next(x for x in lv if x["source"] == "day_high_before_entry_bar")
    entry_open = T - timedelta(minutes=5)
    assert dh["price"] == pytest.approx(max(b[2] for b in mins if b[0] + timedelta(minutes=1) <= entry_open))
    later_daily = daily_frame(days + [D, date(2026, 12, 24)], [10.0 + i * 0.1 for i in range(62)])
    later_mins = mins + minutes(D, datetime.min.time().replace(hour=11, minute=30), 60, px=50.0)
    assert SRC.levels(later_mins, later_daily, D, T, "gajjala", entry_frame_min=5) == lv
    assert "psy_level" not in {x["source"] for x in SRC.levels(mins, df, D, T, "luk_long", entry_frame_min=5)}


def test_prior_day_gap_and_partial_week_are_absent_not_shifted():
    days, _ = _daily()
    gap = daily_frame(days[:-1], [10.0] * (len(days) - 1))           # 12-22 missing
    src = {x["source"] for x in SRC.levels([], gap, D, T, "luk_long", entry_frame_min=5)}
    assert "prior_day_high" not in src and "prior_week_high" in src
    wk = [d for d in days if not (date(2026, 12, 15) <= d <= date(2026, 12, 19))] + [date(2026, 12, 15)]
    part = daily_frame(sorted(wk), [10.0] * len(wk))
    src = {x["source"] for x in SRC.levels([], part, D, T, "luk_long", entry_frame_min=5)}
    assert "prior_week_high" not in src and "prior_day_high" in src
    with pytest.raises(ValueError):
        SRC.levels([], gap, D, T, "luk_long", entry_frame_min=0)
    with pytest.raises(ValueError):
        SRC.levels([], gap, D, T, "momo", entry_frame_min=5)


def test_liquidity_short_history_zero_and_cut_at_T():
    days, df = _daily(n=49)
    liq = SRC.liquidity(df, [], D, T)
    assert liq["adv_usd_50"]["reason"] == "short_history" and liq["session_usd"]["reason"] == "minutes_not_cached"
    days, df = _daily(n=50)
    assert SRC.liquidity(df, [], D, T)["adv_usd_50"]["value"] > 0
    zero = daily_frame(days, [10.0] * 50, volumes=[0.0] * 50)
    assert SRC.liquidity(zero, [], D, T)["adv_usd_50"]["reason"] == "zero_median"
    mins = minutes(D, datetime.min.time().replace(hour=11, minute=0), 10, px=2.0, vol=100.0)
    ses = SRC.liquidity(df, mins, D, T)["session_usd"]
    assert ses["value"] == pytest.approx(5 * 2.0 * 100.0)              # 11:00..11:04 close by 11:05


def test_halt_after_P_never_reads_as_halted():
    later = {"date": "2026-12-23", "symbol": "NTZ", "first_halt_time": "11:30:00"}
    f = SRC.flags({"halt": later}, P)
    assert f["flags.halt.halted_before_P"]["value"] is False
    before = dict(later, first_halt_time="10:01:22")
    assert SRC.flags({"halt": before}, P)["flags.halt.halted_before_P"]["value"] is True
    none = SRC.flags({"halt": None}, P)["flags.halt.halted_before_P"]
    assert none["value"] is None and none["reason"] == "not_covered"
    for k in SRC.HALT_LATER_FIELDS:
        assert f[f"flags.halt.{k}"]["reason"] == "not_captured_live"


def test_no_news_row_is_never_no_news_and_stamps_gate_state_rows():
    f = SRC.flags({"catalyst": None}, P)
    assert f["flags.catalyst"]["value"] is None and f["flags.catalyst"]["reason"] == "not_covered"
    assert f["flags.borrow"]["reason"] == "not_captured_live"
    later = SRC.flags({"borrow": {"value": 1.9, "as_of": (P + timedelta(seconds=1)).isoformat()}}, P)
    assert later["flags.borrow"]["value"] is None and later["flags.borrow"]["reason"] == "not_captured_live"
    known = SRC.flags({"borrow": {"value": 1.9, "as_of": (P - timedelta(minutes=5)).isoformat()}}, P)
    assert known["flags.borrow"]["value"] == 1.9
    unstamped = SRC.flags({"short_interest": {"value": 0.3}}, P)
    assert unstamped["flags.short_interest"]["reason"] == "not_captured_live"
    assert "none" not in [str(v["value"]).lower() for v in f.values() if v["value"] is not None]


# ── cost model and fills (§4.4, §4.5) ─────────────────────────────────────────────────────────────────────────────
def _five_bars(fill_t, px=10.0, vol=1000.0, rng=0.10):
    out = []
    for i in range(5, 0, -1):
        t = fill_t - timedelta(minutes=i)
        out.append((t, px, px + rng / 2, px - rng / 2, px, vol))
    return out


def test_depth_term_zero_inside_displayed_size_and_cost_grows_with_order():
    ft = P + timedelta(seconds=56)
    q = {"bid": 9.99, "ask": 10.01, "bid_size": 5, "ask_size": 5}
    small = X.side_cost_ps(q, "ask", 100.0, _five_bars(ft), ft, size_unit="round_lots")
    assert small["inputs"]["depth"] == 0.0
    costs = [X.side_cost_ps(q, "ask", usd, _five_bars(ft), ft, size_unit="shares")["value"]
             for usd in (100, 754, 4104, 20000)]
    assert costs == sorted(costs) and costs[-1] > costs[0]


def test_doubling_the_spread_doubles_the_half_spread():
    ft = P + timedelta(seconds=56)
    a = X.side_cost_ps({"bid": 9.99, "ask": 10.01, "ask_size": 9, "bid_size": 9}, "ask", 100, _five_bars(ft), ft,
                       size_unit="round_lots")
    b = X.side_cost_ps({"bid": 9.98, "ask": 10.02, "ask_size": 9, "bid_size": 9}, "ask", 100, _five_bars(ft), ft,
                       size_unit="round_lots")
    assert b["inputs"]["half_spread"] == pytest.approx(2 * a["inputs"]["half_spread"])


def test_missing_size_unit_or_v5_is_cost_unknown_never_zero_or_5bps():
    ft = P + timedelta(seconds=56)
    q = {"bid": 9.99, "ask": 10.01, "bid_size": 5, "ask_size": 5}
    cases = [X.side_cost_ps(None, "ask", 754, _five_bars(ft), ft, size_unit="shares"),
             X.side_cost_ps(dict(q, ask_size=None), "ask", 754, _five_bars(ft), ft, size_unit="shares"),
             X.side_cost_ps(q, "ask", 754, _five_bars(ft), ft, size_unit=None),
             X.side_cost_ps(q, "ask", 754, _five_bars(ft), ft, size_unit="lots?"),
             X.side_cost_ps(q, "ask", 754, _five_bars(ft)[:4], ft, size_unit="shares"),
             X.side_cost_ps(q, "ask", 754, _five_bars(ft, vol=0.0), ft, size_unit="shares")]
    for c in cases:
        assert c["value"] is None and c["reason"] == "cost_unknown"


def test_fixed_30s_5bps_is_one_sensitivity_row():
    row = X.fixed_row_cost_ps({"bid": 9.99, "ask": 10.01})
    assert row["inputs"]["row"] == "sensitivity" and row["inputs"]["delay_s"] == C.SENS_FIXED_DELAY_SEC
    assert row["value"] == pytest.approx(0.01 + 10.0 * 5 / 1e4)
    assert X.fixed_row_cost_ps(None)["reason"] == "cost_unknown"
    for w in C.VERDICT_WORDS:
        assert w not in json.dumps(row)


def test_fill_delays_from_observed_and_zero_refused():
    ds = X.fill_delays([3, 10, 56, 90, 179])
    assert len(ds) == 5 and ds == sorted(ds) and ds[2] == 56
    with pytest.raises(X.RefusedError):
        X.fill_delays([0, 0, 0, 0, 1])
    with pytest.raises(X.RefusedError):
        X.simulated_fill([], P, 0, "long")
    with pytest.raises(X.RefusedError):
        X.simulated_fill([], P, -1, "long")


def test_feature_quote_before_fill_quote_and_waits_at_most_60s():
    qs = [quote(P - timedelta(seconds=3)), quote(P + timedelta(seconds=10), ask=0.42),
          quote(P + timedelta(seconds=100), ask=0.43)]
    feat = X.feature_quote(qs, P)
    fill = X.simulated_fill(qs, P, 5, "long")
    assert X.quote_t(feat) < fill["t"] and fill["px"] == 0.42 and fill["basis"] == "simulated"
    miss = X.simulated_fill(qs[:1] + qs[2:], P, 5, "long")
    assert miss["px"] is None and miss["reason"] == "no_quote"
    crossed = X.simulated_fill([quote(P + timedelta(seconds=10), bid=0.5, ask=0.4)], P, 5, "short")
    assert crossed["px"] is None
    assert X.fees_ps(10.0, selling=True) > X.fees_ps(10.0, selling=False) > 0


# ── outcomes ──────────────────────────────────────────────────────────────────────────────────────────────────────
def out_alert(**kw):
    a = {"event_id": "gg:alert:GG:x", "strategy": "gajjala", "side": "long", "trigger": 10.0, "stop": 9.5,
         "D": "2026-12-23", "published_t": P}
    a.update(kw)
    return a


def test_outcome_windows_against_trigger_from_first_whole_minute():
    t0 = SS.parse_ts(P).replace(second=0) + timedelta(minutes=1)
    bars = [(t0 - timedelta(minutes=1), 10, 20.0, 1.0, 10, 1)]            # before t0: never counted
    for i in range(70):
        bars.append((t0 + timedelta(minutes=i), 10, 10.0 + 0.01 * i, 9.9, 10.0 + 0.005 * i, 100))
    o = O.read(out_alert(), bars, list(C.HORIZONS_MIN) + [C.HORIZON_CLOSE])
    h5 = o["horizons"]["5"]
    assert h5["bars_n"] == 5 and h5["mfe_r"] == pytest.approx(0.04 / 0.5) and h5["mae_r"] == pytest.approx(-0.2)
    assert h5["complete"] is True and h5["truncated"] is False
    assert o["horizons"]["close"]["complete"] is False                   # data stops before the close
    assert o["stop"]["hit"] is False


def test_short_mae_uses_highs_and_mfe_lows():
    t0 = SS.parse_ts(P).replace(second=0) + timedelta(minutes=1)
    bars = [(t0 + timedelta(minutes=i), 10, 10.2, 9.7, 9.9, 100) for i in range(6)]
    o = O.read(out_alert(side="short", trigger=10.0, stop=10.5), bars, [5])
    assert o["horizons"]["5"]["mae_r"] == pytest.approx(-0.2 / 0.5)
    assert o["horizons"]["5"]["mfe_r"] == pytest.approx(0.3 / 0.5)


def test_stop_first_in_the_same_minute():
    t0 = SS.parse_ts(P).replace(second=0) + timedelta(minutes=1)
    bars = [(t0, 10, 10.1, 9.95, 10, 1), (t0 + timedelta(minutes=1), 10, 12.0, 9.4, 10, 1)]
    o = O.read(out_alert(), bars, [5])
    assert o["stop"]["hit"] is True and o["stop"]["mfe_before_stop_r"] == pytest.approx(0.1 / 0.5)


def test_early_close_truncates():
    d = date(2026, 12, 24)
    p = et_dt(2026, 12, 24, 12, 40, 10)
    t0 = p.astimezone(timezone.utc).replace(second=0) + timedelta(minutes=1)
    bars = [(t0 + timedelta(minutes=i), 10, 10.1, 9.9, 10, 1) for i in range(60)]
    o = O.read(out_alert(D=d.isoformat(), published_t=p), bars, [5, 30, 60])
    assert o["horizons"]["5"]["truncated"] is False
    assert o["horizons"]["30"]["truncated"] is True and o["horizons"]["30"]["complete"] is False
    assert o["horizons"]["30"]["bars_n"] == 19                           # 12:41 .. 12:59, cut at 13:00


def test_zero_risk_outcome_and_luk_sessions_and_failed_followthrough():
    t0 = SS.parse_ts(P).replace(second=0) + timedelta(minutes=1)
    bars = [(t0 + timedelta(minutes=i), 10, 10.2, 9.9, 10.1 if i < 9 else 9.9, 100) for i in range(30)]
    z = O.read(out_alert(stop=10.0), bars, [5], closes={})
    assert z["horizons"]["5"]["mfe_r"] is None and z["horizons"]["5"]["reason"] == "zero_risk"
    assert z["sessions"]["1"]["reason"] == "zero_risk"
    closes = {"2026-12-24": 10.5}
    o = O.read(out_alert(strategy="luk_long", entry_bar_volume=500), bars, [5], closes=closes)
    assert o["sessions"]["1"]["close_r"] == pytest.approx(1.0) and o["sessions"]["5"]["reason"] == "missing_end"
    ff = o["first_failed_followthrough"]
    assert ff["t"] is not None and ff["vol_over_break"] == pytest.approx(5 * 100 / 500)


def test_outcome_mfe_mae_parity_with_eq_journal_once_landed():
    J = pytest.importorskip("trading.pounce.journal")
    if not hasattr(J, "excursions"):
        pytest.skip("entry-quality not landed")
    t0 = SS.parse_ts(P).replace(second=0) + timedelta(minutes=1)
    bars = [(t0 + timedelta(minutes=i), 10, 10 + 0.03 * i, 9.8, 10, 1) for i in range(10)]
    o = O.read(out_alert(), bars, [5])["horizons"]["5"]
    ex = J.excursions(bars, "long", 10.0, 9.5, t0, t0 + timedelta(minutes=5))
    assert o["mfe_r"] == pytest.approx(float(ex["mfe_r"])) and o["mae_r"] == pytest.approx(float(ex["mae_r"]))


def test_no_feature_module_imports_outcomes():
    for name in os.listdir(PKG):
        if not name.endswith(".py") or name == "outcomes.py":
            continue
        tree = ast.parse(open(os.path.join(PKG, name), encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                mods = [node.module or ""] + [f"{node.module}.{a.name}" for a in node.names]
                assert not any(m.endswith("outcomes") for m in mods), name
                assert not (node.level and any(a.name == "outcomes" for a in node.names)), name
            if isinstance(node, ast.Import):
                assert not any(a.name.endswith("outcomes") for a in node.names), name


def test_no_feature_module_reads_lane_or_receipts():
    for name in ("sources.py", "execution.py", "market.py", "gg_features.py", "luk_flags.py"):
        p = os.path.join(PKG, name)
        if not os.path.exists(p):
            continue
        src = open(p, encoding="utf-8").read()
        assert "gajjala_lane" not in src and "push_history" not in src and "receipts" not in src, name


# ── store ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def clock():
    t = [datetime(2026, 12, 24, 1, 0, tzinfo=timezone.utc)]

    def nxt():
        t[0] += timedelta(seconds=1)
        return t[0]
    return nxt


def test_second_run_appends_nothing_and_verify_passes(tmp_path):
    st = ST.Store(str(tmp_path), clock=clock(), code_sha_value="c1")
    r = make_row()
    assert st.append([r], inputs={r["_id"]: {"bars": [1, 2]}})["appended"] == 1
    again = dict(r, times=dict(r["times"], captured_t="2026-12-25T01:00:00+00:00"))
    assert st.append([again], inputs={r["_id"]: {"bars": [1, 2]}}) == {"appended": 0, "revisions": 0,
                                                                         "unchanged": 1, "refused": 0,
                                                                         "refused_ids": []}
    ok, head, n = st.verify()
    assert ok and n == 1 and head != ST.GENESIS
    assert st.verify(expect_head=head, expect_n=1)[0] and not st.verify(expect_n=2)[0]


def _three(tmp_path):
    st = ST.Store(str(tmp_path), clock=clock(), code_sha_value="c1")
    rows = [make_row(gg_doc(_id=f"GG:2026-12-23|N{i}|bull_flag", symbol=f"N{i}")) for i in range(3)]
    st.append(rows)
    return st, os.path.join(str(tmp_path), ST.SNAP_FILE)


def test_edited_reordered_or_removed_middle_line_fails_verify(tmp_path):
    for how in ("edit", "reorder", "remove"):
        d = tmp_path / how
        st, path = _three(str(d))
        lines = open(path, "rb").read().split(b"\n")[:-1]
        if how == "edit":
            lines[1] = lines[1].replace(b"N1", b"N9")
        elif how == "reorder":
            lines[0], lines[1] = lines[1], lines[0]
        else:
            del lines[1]
        open(path, "wb").write(b"\n".join(lines) + b"\n")
        assert st.verify()[0] is False, how
        with pytest.raises(ST.StoreError):
            st.append([make_row(gg_doc(_id="GG:2026-12-23|Z|x", symbol="Z"))])


def test_one_byte_changed_and_cut_last_line_exit_2(tmp_path):
    from scripts import research_context as RC
    st, path = _three(str(tmp_path / "a"))
    buf = io.StringIO()
    assert RC.main(["verify", "--store", str(tmp_path / "a")], out=buf) == 0
    data = bytearray(open(path, "rb").read())
    i = data.index(b'"N0"') + 2
    data[i] = ord("8")
    open(path, "wb").write(bytes(data))
    assert RC.main(["verify", "--store", str(tmp_path / "a")], out=io.StringIO()) == C.EXIT_VERIFY_BROKEN
    st, path = _three(str(tmp_path / "b"))
    data = open(path, "rb").read()
    open(path, "wb").write(data[:-20])
    assert RC.main(["verify", "--store", str(tmp_path / "b")], out=io.StringIO()) == C.EXIT_VERIFY_BROKEN


def test_stored_inputs_tampered_fail_verify(tmp_path):
    st = ST.Store(str(tmp_path), clock=clock(), code_sha_value="c1")
    r = make_row()
    st.append([r], inputs={r["_id"]: {"bars": [1, 2]}})
    (p,) = [os.path.join(st.inputs_dir, f) for f in os.listdir(st.inputs_dir)]
    import gzip
    with gzip.open(p, "wb") as fh:
        fh.write(b'{"bars":[9]}')
    assert st.verify()[0] is False


def _with_field(r, name, f):
    r = json.loads(json.dumps(r))
    r["blocks"]["execution"][name] = f
    return r


def test_late_fill_null_to_value_allowed_value_to_null_refused(tmp_path):
    st = ST.Store(str(tmp_path), clock=clock(), code_sha_value="c1")
    r = make_row()
    st.append([r])
    filled = _with_field(r, "session_usd", S.field("session_usd", 5000.0, kind="measured", source="1-minute bars",
                                                   as_of=T - timedelta(minutes=1)))
    assert st.append([filled])["revisions"] == 1
    assert st.verify()[0]
    back = _with_field(filled, "session_usd", r["blocks"]["execution"]["session_usd"])
    with pytest.raises(ST.RevisionRefused):
        st.append([back])
    changed = _with_field(filled, "session_usd", S.field("session_usd", 6000.0, kind="measured", source="x",
                                                         as_of=T))
    with pytest.raises(ST.RevisionRefused):
        st.append([changed])
    late = _with_field(r, "adv_usd_50", S.field("adv_usd_50", 1.0, kind="measured", source="x",
                                                as_of=P + timedelta(hours=1)))
    late["blocks"]["execution"]["session_usd"] = filled["blocks"]["execution"]["session_usd"]
    with pytest.raises(ST.RevisionRefused):
        st.append([late])
    copied = _with_field(filled, "flags.borrow", S.field("flags.borrow", 1.0, kind="copied", source="x", as_of=T))
    with pytest.raises(ST.RevisionRefused):
        st.append([copied])
    top = dict(filled, extra=1)
    with pytest.raises(ST.RevisionRefused):
        st.append([top])


def test_new_block_may_be_added_but_not_after_an_outcome(tmp_path):
    st = ST.Store(str(tmp_path), clock=clock(), code_sha_value="c1")
    r = make_row()
    st.append([r])
    luk = {"luk.prior_leader": S.field("luk.prior_leader", None, kind="derived", source="x", as_of=None,
                                       reason="engine_not_landed")}
    r2 = json.loads(json.dumps(r))
    r2["blocks"]["luk"] = luk
    assert st.append([r2])["revisions"] == 1
    t0 = SS.parse_ts(P).replace(second=0) + timedelta(minutes=1)
    o = O.read(dict(SN.signal_of(gg_doc(), "gajjala")), [(t0, 1, 1, 1, 1, 1)], [5])
    assert st.append_outcomes([o])["appended"] == 1
    assert st.append_outcomes([o])["appended"] == 0
    r3 = _with_field(r2, "session_usd", S.field("session_usd", 5.0, kind="measured", source="x", as_of=T))
    with pytest.raises(ST.RevisionRefused):
        st.append([r3])
    with pytest.raises(ST.RevisionRefused):
        st.append_outcomes([dict(o, risk_ps=1.0)])
    with pytest.raises(ST.StoreError):
        st.append_outcomes([dict(o, _id="rc1|gg:alert:nope|outcome", event_id="gg:alert:nope")])
    assert st.verify()[0] and st.verify_outcomes()[0]


def test_store_needs_an_explicit_root():
    with pytest.raises(ST.StoreError):
        ST.Store("")


# ── probe (read-only dump) ────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def probe():
    from scripts import research_context_probe as PR
    return PR


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network refused in this test")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _db():
    return FakeDb({
        "gajjala_alerts": [gg_doc(), gg_doc(_id="GGD:2026-12-23|NTZ|bull_flag"),
                           gg_doc(_id="GG:2026-12-23|NTZ|reversal_squeeze#late_bar", state="late_bar"),
                           gg_doc(_id="GGX:2026-12-23|NTZ|x")],
        "luk_alerts": [{"_id": "LUK:2026-12-23|AMD|pullback", "date": "2026-12-23", "symbol": "AMD",
                        "entry_bar_t": "2026-12-23 10:30", "claimed_at": "2026-12-23T15:34:04+00:00",
                        "state": "shadow", "frame": "5m", "trigger": 200.0, "stop": 196.0}],
        "luk_short_alerts": [{"_id": "SHADOW:LUK:2026-12-23|GDX|pullback_short", "date": "2026-12-23",
                              "symbol": "GDX", "side": "short", "state": "shadow", "frame": "5m",
                              "entry_bar_t": "2026-12-23 11:00", "claimed_at": "2026-12-23T16:01:19+00:00",
                              "trigger": 60.0, "stop": 60.28}],
        "gajjala_halts": [{"date": "2026-12-23", "symbol": "NTZ", "first_halt_time": "11:30:00", "n_halts": 2}],
        "gajjala_lane": [{"_id": "GG:2026-12-23|NTZ|reversal_squeeze", "ordered_at": "2026-12-23T16:06:30+00:00",
                          "fill_t": "2026-12-23T16:06:33+00:00", "fill_px": 0.41, "notional": 754.0,
                          "order_source": "hub_claim", "account": "secret"}],
        "push_history": [{"ts": int(P.timestamp()), "kind": "gajjala_setup", "title": "T", "body": "B",
                          "user_email": "u@x", "receipts": [{"at": int(P.timestamp()) + 1, "sub": "h"}]}],
    })


def test_probe_makes_zero_writes_and_zero_fetches(probe, no_network, tmp_path):
    db = _db()
    out = probe.dump(db, "2026-12-23", app_root=BACKEND, now=P)
    assert db.total_writes() == 0
    assert [a["_id"] for a in out["alerts"]["gajjala"]] == ["GG:2026-12-23|NTZ|reversal_squeeze"]
    assert out["alerts"]["luk_long"] and out["alerts"]["luk_short"]
    for rows in out["alerts"].values():
        for a in rows:
            assert "state" not in a and "result" not in a and "would_push" not in a
    assert out["halts"] == [{"date": "2026-12-23", "symbol": "NTZ", "first_halt_time": "11:30:00"}]
    lat = out["latency"]
    assert lat["lane"][0]["notional"] == 754.0 and "account" not in lat["lane"][0]
    blob = json.dumps(lat["push"])
    assert lat["push"][0]["receipts_at"] == [int(P.timestamp()) + 1]
    assert "title" not in blob and "u@x" not in blob and "body" not in blob and '"h"' not in blob
    assert all(v["hash"] for v in out["rule_segments"].values())
    b = probe.bars(db, "NTZ", "2026-12-23", sessions=["2026-12-22"])
    assert b["daily"] is None and b["intraday"] == {} and db.total_writes() == 0


def test_probe_read_only_wrapper_refuses_writes(probe):
    db = probe.RODb(FakeDb({}))
    with pytest.raises(probe.ReadOnlyError):
        db["gajjala_alerts"].insert_one({})
    with pytest.raises(probe.ReadOnlyError):
        db["gajjala_alerts"].update_one({}, {})
    with pytest.raises(probe.ReadOnlyError):
        db.command("ping")


def test_probe_pins_equal_the_package(probe):
    from catalysts.medical.alerts import SHADOW_CLAIM_PREFIX
    from chart_maps.gajjala.variant import GG5
    from chart_maps.luk import constants as LC
    assert probe.ALLOWED_ALERT_KEYS == SN.ALLOWED_ALERT_KEYS
    assert probe.SEGMENT_SPECS == SN.SEGMENT_SPECS
    assert probe.SHADOW == SHADOW_CLAIM_PREFIX and probe.GG_PREFIX == C.GG_SIGNAL_PREFIX
    assert probe.LUK_PREFIX == SN.LUK_SIGNAL_PREFIX and probe.GG_NON_SIGNAL == C.GG_NON_SIGNAL_PREFIXES
    assert probe.PUSH_KINDS == (GG5.push_kind_setup, LC.LUK_KIND)
    assert probe.COLL == SN.COLLECTIONS
    ids = ["GG:x", "SHADOW:GG:x", "GGD:x", "GG:x#late", "LUK:x", "SHADOW:LUK:x#late", "GGS:x", "", None]
    for strat in SN.STRATEGIES:
        for i in ids:
            assert probe.is_signal_id(i, strat) == SN.is_signal(i, strat), (strat, i)


def test_segment_hash_parity_and_sensitivity(probe):
    import importlib
    for strat, (mod, files) in SN.SEGMENT_SPECS.items():
        m = importlib.import_module(mod)
        a = SN.constants_by_value(m)
        assert a == probe.constants_by_value(m)
        srcs = {f: open(os.path.join(BACKEND, f), "rb").read() for f in files}
        h = SN.segment_hash(a, srcs)
        assert h == probe.segment_hash(a, srcs)
        assert SN.segment_hash(dict(a, ZZ_NEW=1), srcs) != h
        f0 = files[0]
        assert SN.segment_hash(a, dict(srcs, **{f0: srcs[f0] + b"\n"})) != h


# ── driver ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _bars_export(sym, day, *, cached_at):
    days = market_days(date(2026, 12, 22), 60)
    bars = [{"date": f"{d.isoformat()}T02:00:00", "open": 10.0, "high": 10.2, "low": 9.8, "close": 10.0,
             "volume": 1e6} for d in days]
    mins = []
    t = datetime.combine(date.fromisoformat(day), datetime.min.time().replace(hour=9, minute=30), tzinfo=SS.ET)
    for i in range(120):
        u = (t + timedelta(minutes=i)).astimezone(timezone.utc).replace(tzinfo=None)
        mins.append({"ts_utc": u.isoformat(), "open": 0.40, "high": 0.41, "low": 0.39, "close": 0.40,
                     "volume": 1000})
    return {"symbol": sym, "date": day, "daily": {"cached_at": cached_at, "bars": bars},
            "intraday": {day: {"bars": mins}}}


def test_compute_twice_appends_zero_and_never_reads_lane(probe, no_network, tmp_path):
    from scripts import research_context as RC
    dump = probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P)
    dpath = tmp_path / "dump.json"
    dpath.write_text(json.dumps(dump))
    bdir = tmp_path / "bars"
    bdir.mkdir()
    ca = SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60
    for s in ("NTZ", "AMD", "GDX", "SPY", "QQQ", "IWM"):
        (bdir / f"{s}_2026-12-23.json").write_text(json.dumps(_bars_export(s, "2026-12-23", cached_at=ca)))
    store = tmp_path / "store"
    args = ["compute", "--dump", str(dpath), "--bars", str(bdir), "--store", str(store), "--append"]
    buf = io.StringIO()
    assert RC.main(args, out=buf, now=P + timedelta(hours=9)) == 0
    res = json.loads(buf.getvalue())
    assert res["counts"]["rows"] == 3 and res["store"]["appended"] == 3 and res["verify_ok"]
    assert res["counts"]["market_error"] == 0 and res["counts"]["not_signal"] == 0
    buf2 = io.StringIO()
    assert RC.main(args, out=buf2, now=P + timedelta(hours=10)) == 0
    assert json.loads(buf2.getvalue())["store"] == {"appended": 0, "revisions": 0, "unchanged": 3, "refused": 0,
                                                    "refused_ids": []}
    rows = ST.Store(str(store)).rows()
    for r in rows.values():
        blob = json.dumps(r)
        assert "notional" not in blob and "fill_px" not in blob and "receipts" not in blob
        assert not any(d.startswith("2026-12-23") for d in
                       [lv["date"] or "" for lv in (r["blocks"]["execution"]["obstacles"]["value"] or [])
                        if lv["source"].startswith("prior")])
    gdx = next(r for r in rows.values() if r["symbol"] == "GDX")
    assert gdx["side"] == "short" and gdx["blocks"]["execution"]["risk_ps"]["value"] == pytest.approx(0.28)
    assert gdx["blocks"]["execution"]["quote"]["reason"] == "not_captured_live"
    ntz = next(r for r in rows.values() if r["symbol"] == "NTZ")
    assert "market" in ntz["blocks"] and ntz["blocks"]["market"]
    assert ntz["blocks"]["execution"]["adv_usd_50"]["value"] == pytest.approx(10.0 * 1e6)
    assert ntz["blocks"]["execution"]["close_extension_r"]["value"] == pytest.approx((0.405 - 0.40) / 0.0181)
    assert ntz["blocks"]["execution"]["flags.halt.halted_before_P"]["value"] is False


def test_latency_rows_go_to_their_own_file(probe, tmp_path):
    from scripts import research_context as RC
    dump = probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P)
    dpath = tmp_path / "dump.json"
    dpath.write_text(json.dumps(dump))
    store = tmp_path / "store"
    assert RC.main(["latency", "--dump", str(dpath), "--store", str(store)], out=io.StringIO()) == 0
    n1 = len(open(store / RC.LATENCY_FILE).readlines())
    assert RC.main(["latency", "--dump", str(dpath), "--store", str(store)], out=io.StringIO()) == 0
    assert len(open(store / RC.LATENCY_FILE).readlines()) == n1 > 0
    assert not os.path.exists(store / ST.SNAP_FILE)


def test_live_mode_exits_3_and_export_refuses_inside_regular_hours(tmp_path):
    from scripts import research_context as RC
    assert RC.main(["compute", "--mode", "live"], out=io.StringIO()) == C.EXIT_SCOPE_NOT_APPROVED
    dpath = tmp_path / "d.json"
    dpath.write_text(json.dumps({"date": "2026-12-23", "alerts": {}}))
    called = []
    rc = RC.main(["export", "--dump", str(dpath), "--out", str(tmp_path / "b"), "--run"], out=io.StringIO(),
                 now=et_dt(2026, 12, 23, 10, 0), runner=lambda c, s: called.append(c) or "{}")
    assert rc == RC.EXIT_RTH and called == []
    assert RC.in_rth(et_dt(2026, 12, 23, 16, 1)) is False and RC.in_rth(et_dt(2026, 12, 26, 11, 0)) is False


def test_dump_without_run_executes_nothing(tmp_path):
    from scripts import research_context as RC
    called = []
    buf = io.StringIO()
    assert RC.main(["dump", "--date", "2026-12-23"], out=buf, runner=lambda c, s: called.append(c)) == 0
    assert called == [] and json.loads(buf.getvalue())["would_run"][:3] == ["docker", "exec", "-i"]
    cmd = RC.compute_cmd(str(tmp_path / "d.json"), str(tmp_path), str(tmp_path / "s"), "/wt")
    assert "--network" in cmd and cmd[cmd.index("--network") + 1] == "none" and f"/wt:/wt:ro" in cmd
    assert cmd[cmd.index("--memory") + 1] == C.COMPUTE_MEM


# ── refix 2026-12-24 (WP-5 review findings) ───────────────────────────────────────────────────────────────────────
def _write_dump(tmp_path, dump, name="dump.json"):
    p = tmp_path / name
    p.write_text(json.dumps(dump))
    return p


def _export(sym, day, *, cached_at, with_minutes=True, close=10.0):
    e = _bars_export(sym, day, cached_at=cached_at)
    for b in e["daily"]["bars"]:
        b["close"] = close
    if not with_minutes:
        e["intraday"] = {}
    return e


def _write_bars(bdir, day, *, cached_at, with_minutes=True, syms=("NTZ", "AMD", "GDX", "SPY", "QQQ", "IWM"),
                closes=None):
    bdir.mkdir(exist_ok=True)
    for s in syms:
        e = _export(s, day, cached_at=cached_at, with_minutes=with_minutes, close=(closes or {}).get(s, 10.0))
        (bdir / f"{s}_{day}.json").write_text(json.dumps(e))


def _compute(RC, dpath, bdir, store, now):
    buf = io.StringIO()
    rc = RC.main(["compute", "--dump", str(dpath), "--bars", str(bdir), "--store", str(store), "--append"], out=buf,
                 now=now)
    return rc, json.loads(buf.getvalue())


def test_reexported_day_with_moved_cache_and_late_minutes_revises_never_refuses(probe, no_network, tmp_path):
    """F1 (a)+(b): the day's minutes arrive later and price_cache's cached_at moves. The rows revise (obstacles,
    session_usd, latest_closed_bar_t fill) and nothing is refused; a cache move alone appends nothing."""
    from scripts import research_context as RC
    dpath = _write_dump(tmp_path, probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P))
    ca = SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60
    store = tmp_path / "store"
    _write_bars(tmp_path / "b1", "2026-12-23", cached_at=ca, with_minutes=False)
    rc, res = _compute(RC, dpath, tmp_path / "b1", store, P + timedelta(hours=9))
    assert rc == 0 and res["store"]["appended"] == 3
    first = ST.Store(str(store)).rows()
    for r in first.values():
        ex = r["blocks"]["execution"]
        assert ex["obstacles"]["reason"] == "minutes_not_cached" and ex["obstacle_r"]["value"] is None
        assert ex["session_usd"]["reason"] == "minutes_not_cached" and r["times"]["latest_closed_bar_t"] is None
    _write_bars(tmp_path / "b2", "2026-12-23", cached_at=ca + 3600, with_minutes=False)
    rc, res = _compute(RC, dpath, tmp_path / "b2", store, P + timedelta(hours=10))
    assert rc == 0 and res["store"] == {"appended": 0, "revisions": 0, "unchanged": 3, "refused": 0,
                                        "refused_ids": []}
    _write_bars(tmp_path / "b3", "2026-12-23", cached_at=ca + 7200, with_minutes=True)
    rc, res = _compute(RC, dpath, tmp_path / "b3", store, P + timedelta(hours=11))
    assert rc == 0 and res["store"]["revisions"] == 3 and res["store"]["refused"] == 0 and res["verify_ok"]
    assert res["counts"]["gg_error"] == 0
    gg = next(r for r in ST.Store(str(store)).rows().values() if r["strategy"] == "gajjala")["blocks"]["gg"]
    assert gg["gg.break_close_loc"]["reason"] == "read_not_reproduced"         # flat synthetic bars never break
    for r in ST.Store(str(store)).rows().values():
        ex = r["blocks"]["execution"]
        assert ex["session_usd"]["value"] is not None and r["times"]["latest_closed_bar_t"] is not None
        assert ex["obstacles"]["state"] in ("ok", "null") and ex["obstacles"]["reason"] != "minutes_not_cached"
    rc, res = _compute(RC, dpath, tmp_path / "b3", store, P + timedelta(hours=12))
    assert rc == 0 and res["store"]["unchanged"] == 3 and res["store"]["appended"] == 0


def test_daily_fill_with_a_date_only_as_of_is_accepted(probe, no_network, tmp_path):
    """F1 (c): the daily bar was not final at the first run (cached before the close + settle); a later export
    fills adv_usd_50 / mkt.*.trend whose as_of is a DATE — read with sessions.known_by, not refused."""
    from scripts import research_context as RC
    dpath = _write_dump(tmp_path, probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P))
    early = SS.settle_deadline(date(2026, 12, 22)).timestamp() - 600
    store = tmp_path / "store"
    _write_bars(tmp_path / "b1", "2026-12-23", cached_at=early)
    rc, _res = _compute(RC, dpath, tmp_path / "b1", store, P + timedelta(hours=9))
    ntz = next(r for r in ST.Store(str(store)).rows().values() if r["symbol"] == "NTZ")
    assert rc == 0 and ntz["blocks"]["execution"]["adv_usd_50"]["value"] is None
    assert ntz["blocks"]["market"]["mkt.iwm.trend"]["reason"] == "bar_not_final"
    _write_bars(tmp_path / "b2", "2026-12-23", cached_at=early + 3600)
    rc, res = _compute(RC, dpath, tmp_path / "b2", store, P + timedelta(hours=10))
    assert rc == 0 and res["store"]["refused"] == 0 and res["store"]["revisions"] == 3
    ntz = next(r for r in ST.Store(str(store)).rows().values() if r["symbol"] == "NTZ")
    adv = ntz["blocks"]["execution"]["adv_usd_50"]
    assert adv["value"] == pytest.approx(1e7) and len(adv["as_of"]) == 10          # a date-only stamp
    assert ntz["blocks"]["market"]["mkt.iwm.trend"]["state"] == "ok"


def test_a_corrected_close_is_refused_with_its_own_exit_code_and_other_rows_written(probe, no_network, tmp_path):
    """F1: a stored value never changes. A re-export whose closes moved is refused per row with exit 5 (not 2, the
    broken-chain code); the chain stays whole and verify passes."""
    from scripts import research_context as RC
    dpath = _write_dump(tmp_path, probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P))
    ca = SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60
    store = tmp_path / "store"
    _write_bars(tmp_path / "b1", "2026-12-23", cached_at=ca)
    assert _compute(RC, dpath, tmp_path / "b1", store, P + timedelta(hours=9))[0] == 0
    _write_bars(tmp_path / "b2", "2026-12-23", cached_at=ca, closes={"NTZ": 11.0})
    rc, res = _compute(RC, dpath, tmp_path / "b2", store, P + timedelta(hours=10))
    assert rc == RC.EXIT_REVISION_REFUSED and rc != C.EXIT_VERIFY_BROKEN
    assert res["store"]["refused"] == 1 and "NTZ" in res["store"]["refused_ids"][0]["id"]
    assert res["store"]["unchanged"] == 2 and res["verify_ok"]
    assert RC.main(["verify", "--store", str(store)], out=io.StringIO()) == 0


def test_strict_append_writes_nothing_when_one_row_is_refused(tmp_path):
    st = ST.Store(str(tmp_path), clock=clock(), code_sha_value="c1")
    a, b = make_row(), make_row(gg_doc(_id="GG:2026-12-23|N2|bull_flag", symbol="N2"))
    st.append([a])
    n0 = len(st.snaps.lines())
    bad = _with_field(a, "risk_ps", S.field("risk_ps", 9.0, kind="measured", source="x", as_of=T))
    with pytest.raises(ST.RevisionRefused):
        st.append([b, bad])
    assert len(st.snaps.lines()) == n0 and "rc1|gg:alert:GG:2026-12-23|N2|bull_flag|rebuilt" not in st.rows()
    res = st.append([b, bad], strict=False)
    assert res["appended"] == 1 and res["refused"] == 1 and st.verify()[0]


def test_a_late_fill_without_as_of_or_from_a_quote_or_zone_is_refused(tmp_path):
    """F2: the guard never fails open on as_of None, and only bar-built fields may fill late."""
    st = ST.Store(str(tmp_path), clock=clock(), code_sha_value="c1")
    r = make_row()
    st.append([r])
    zone = _with_field(r, "zone_obstacle_r", S.field("zone_obstacle_r", 1.1, kind="measured", source="x", as_of=T))
    with pytest.raises(ST.RevisionRefused, match="bar-built"):
        st.append([zone])
    ext = _with_field(r, "extension_r", S.field("extension_r", 0.5, kind="measured", source="x", as_of=T))
    with pytest.raises(ST.RevisionRefused, match="bar-built"):
        st.append([ext])
    no_as_of = _with_field(r, "session_usd", S.field("session_usd", 5.0, kind="measured", source="x", as_of=None))
    with pytest.raises(ST.RevisionRefused, match="no as_of"):
        st.append([no_as_of])
    assert st.append([_with_field(r, "session_usd", S.field("session_usd", 5.0, kind="measured", source="x",
                                                            as_of=T))])["revisions"] == 1
    assert "zone_obstacle_r" not in ST.BAR_BUILT_FIELDS and "extension_r" not in ST.BAR_BUILT_FIELDS
    assert "spread_over_risk" not in ST.BAR_BUILT_FIELDS and "quote_age_s" not in ST.BAR_BUILT_FIELDS
    assert not any(n.startswith("peers.") or n.startswith("flags.") for n in ST.BAR_BUILT_FIELDS)


def test_execution_fields_carry_as_of():
    s = sig()
    out = X.read(s, quote(P - timedelta(seconds=5)), [{"price": 1.0, "source": "psy_level", "date": None}],
                 empty_liq(), {}, T, P)
    for k in ("obstacles", "obstacle_r", "close_extension_r"):
        assert SS.parse_ts(out[k]["as_of"]) == T, k
    for k in ("extension_r", "spread_over_risk"):
        assert SS.parse_ts(out[k]["as_of"]) == P - timedelta(seconds=5), k
    assert X.read(s, None, [], empty_liq(), {}, T, P)["extension_r"]["as_of"] is None


def test_a_bar_time_may_fill_once_and_never_after_T(tmp_path):
    st = ST.Store(str(tmp_path), clock=clock(), code_sha_value="c1")
    r = make_row()
    st.append([r])
    late = json.loads(json.dumps(r))
    late["times"]["latest_closed_bar_t"] = (T + timedelta(minutes=1)).isoformat()
    with pytest.raises(ST.RevisionRefused):
        st.append([late])
    ok = json.loads(json.dumps(r))
    ok["times"]["latest_closed_bar_t"] = T.astimezone(timezone.utc).isoformat()
    assert st.append([ok])["revisions"] == 1
    moved = json.loads(json.dumps(ok))
    moved["times"]["latest_closed_bar_t"] = (T - timedelta(minutes=1)).astimezone(timezone.utc).isoformat()
    with pytest.raises(ST.RevisionRefused):
        st.append([moved])


def test_luk_rows_carry_their_captured_hash_never_pre_body_close():
    """F3: the pre_body_close rule is Gajjala's; a Luk row (Luk never writes break_on) carries its hash."""
    luk = SN.signal_of({"_id": "LUK:2026-12-23|AMD|pullback", "date": "2026-12-23", "symbol": "AMD",
                        "entry_bar_t": "2026-12-23 10:30", "claimed_at": "2026-12-23T15:34:04+00:00", "frame": "5m",
                        "trigger": 200.0, "stop": 196.0}, "luk_long")
    assert luk["break_on"] is None
    r = SN.row(luk, {}, "rebuilt", "luk-seg-1")
    assert r["rule_segment"] == "luk-seg-1" and r["rule_segment_basis"] == "at_capture"
    assert SN.row(luk, {}, "rebuilt", "luk-seg-2")["rule_segment"] != r["rule_segment"]
    with pytest.raises(SN.SnapshotError):
        SN.row(luk, {}, "rebuilt", None)
    short = SN.signal_of({"_id": "SHADOW:LUK:2026-12-23|GDX|pullback_short", "date": "2026-12-23", "symbol": "GDX",
                          "side": "short", "frame": "5m", "entry_bar_t": "2026-12-23 11:00",
                          "claimed_at": "2026-12-23T16:01:19+00:00", "trigger": 60.0, "stop": 60.28}, "luk_short")
    assert SN.row(short, {}, "rebuilt", "s-seg")["rule_segment"] == "s-seg"
    doc = gg_doc()
    doc.pop("break_on")
    assert SN.row(SN.signal_of(doc, "gajjala"), {}, "rebuilt", "gg-seg")["rule_segment"] == C.SEGMENT_PRE_BODY_CLOSE


def test_compute_gives_luk_rows_the_dumped_hash(probe, no_network, tmp_path):
    from scripts import research_context as RC
    dump = probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P)
    dpath = _write_dump(tmp_path, dump)
    _write_bars(tmp_path / "b", "2026-12-23", cached_at=SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60)
    built = RC.build_rows(json.loads(dpath.read_text()), str(tmp_path / "b"), now=P + timedelta(hours=9))
    by = {r["strategy"]: r for r in built["rows"]}
    assert by["luk_long"]["rule_segment"] == dump["rule_segments"]["luk_long"]["hash"]
    assert by["luk_short"]["rule_segment"] == dump["rule_segments"]["luk_short"]["hash"]
    assert by["gajjala"]["rule_segment"] == dump["rule_segments"]["gajjala"]["hash"]      # NTZ has break_on


def test_gajjala_rows_carry_the_gg_block_luk_rows_do_not(probe, no_network, tmp_path):
    """F4: every Gajjala row has every gg.* field, valued or null with a reason; no minutes of D → the bar-built ones
    read minutes_not_cached and the claim's ema_hold stamp is still copied."""
    from research_context import gg_features as GF
    from scripts import research_context as RC
    stamp = {"entry_bar_t": "2026-12-23 11:05", "as_of": "2026-12-23 11:05",
             "checks": [{"key": "ema_hold", "ok": True, "value": 1, "bars": 6, "need": "ema9"}]}
    dump = probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P)
    dump["alerts"]["gajjala"][0]["gg_like"] = stamp
    _write_bars(tmp_path / "b", "2026-12-23", cached_at=SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60,
                with_minutes=False)
    built = RC.build_rows(dump, str(tmp_path / "b"), now=P + timedelta(hours=9))
    gg = next(r for r in built["rows"] if r["strategy"] == "gajjala")
    assert set(gg["blocks"]["gg"]) == set(GF.FIELDS) and built["counts"]["gg_error"] == 0
    for n in GF.BAR_FIELDS:
        assert gg["blocks"]["gg"][n]["reason"] == "minutes_not_cached", n
    assert gg["blocks"]["gg"][GF.F_EMA_HOLD]["value"] == 5 and gg["blocks"]["gg"][GF.F_EMA_HOLD]["kind"] == "copied"
    assert gg["blocks"]["gg"]["gg.clean_look"]["reason"] == "subjective_not_measured"
    assert all("gg" not in r["blocks"] for r in built["rows"] if r["strategy"] != "gajjala")


def test_gg_block_runs_the_reader_on_rebuilt_frames_and_a_changed_trigger_is_not_reproduced(monkeypatch, tmp_path):
    """F4: with minutes of D the detector is re-run at T (gg_features.rebuild) and the reader gets the Frames, the
    rebuilt read, the prior sessions' frames and the alert row; a read whose trigger differs → read_not_reproduced."""
    from research_context import gg_features as GF
    from scripts import research_context as RC
    s = dict(sig(), D="2026-12-23")
    exp = _bars_export("NTZ", "2026-12-23", cached_at=SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60)
    prior = market_days(date(2026, 12, 22), 3)
    for d in prior:
        exp["intraday"][d.isoformat()] = {"bars": _bars_export("NTZ", d.isoformat(), cached_at=0)["intraday"][
            d.isoformat()]["bars"]}
    seen = {}

    def fake_rebuild(frames, setup, T_, ctx=None, *, primary="5m", slow="15m"):
        seen["rebuild"] = (sorted(frames), setup, SS.parse_ts(T_), primary)
        return {"setup": setup, "entry_bar_t": s["entry_bar_t"], "trigger": 0.41, "stop": s["stop"], "broke": True,
                "frame": "5m", "as_of_bar_t": s["entry_bar_t"]}

    real_read = GF.read

    def spy_read(frame, rd, prior_days, T_, *, alert=None):
        seen["read"] = (type(frame).__name__, len(prior_days), sorted(alert))
        return real_read(frame, rd, prior_days, T_, alert=alert)

    monkeypatch.setattr(GF, "rebuild", fake_rebuild)
    monkeypatch.setattr(GF, "read", spy_read)
    blk = RC.gg_block(s, exp, T)
    assert seen["rebuild"] == (["15m", "5m"], "reversal_squeeze", T, "5m")
    assert seen["read"] == ("Frames", 3, sorted(RC.GG_ALERT_KEYS))
    for n in GF.BAR_FIELDS:
        assert blk[n]["reason"] == "read_not_reproduced", n
        assert blk[n]["inputs"]["why"] == "trigger_differs"


def test_probe_dumps_companies_healed_and_only_ok_split_lists(probe):
    """F5: the dump reads the company labels (sector, industry, refreshed_at only) and the si_share_basis split list
    (status ok only); 0 writes."""
    out = probe.companies(probe.RODb(FakeDb({"companies": [
        {"symbol": "NTZ", "sector": "Energy", "industry": "Oil & Gas", "refreshed_at": "2026-12-01", "summary": "s"}]})),
        {"NTZ", "AMD"})
    assert out == {"NTZ": {"symbol": "NTZ", "sector": "Energy", "industry": "Oil & Gas", "refreshed_at": "2026-12-01",
                           "healed": True}}
    sb = FakeDb({"si_share_basis": [
        {"_id": "NTZ", "splits": {"status": "ok", "since": "2025-01-01", "read_at": "2026-12-23T22:00:00+00:00",
                                  "rows": [{"execution_date": "2026-06-01", "split_from": 10, "split_to": 1,
                                            "x": 1}], "strikes": 0}},
        {"_id": "AMD", "splits": {"status": "failed", "rows": []}}]})
    sp = probe.splits(probe.RODb(sb), {"NTZ", "AMD"})
    assert list(sp) == ["NTZ"] and sp["NTZ"]["rows"] == [{"execution_date": "2026-06-01", "split_from": 10,
                                                          "split_to": 1}]
    assert sb.total_writes() == 0
    full = probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P)
    assert full["companies"] == {} and full["splits"] == {}
    from short_interest.share_basis import SB_COLL
    assert probe.SHARE_BASIS == SB_COLL


def test_sector_fields_read_the_company_store_and_unread_is_not_covered(probe, no_network, tmp_path):
    """F5: with the company store dumped, sector labels, the ETF frame and the sector legs are used; with no company
    store in the dump the reason is not_covered, never sector_unmapped. Export lists the mapped ETF."""
    from rotation.tracker import SECTOR_ETF
    from scripts import research_context as RC
    dump = probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P)
    ca = SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60
    etf = SECTOR_ETF["Energy"]
    _write_bars(tmp_path / "b", "2026-12-23", cached_at=ca, syms=("NTZ", "AMD", "GDX", "SPY", "QQQ", "IWM", etf))
    no_comp = dict(dump)
    no_comp.pop("companies")
    built = RC.build_rows(no_comp, str(tmp_path / "b"), now=P + timedelta(hours=9))
    for r in built["rows"]:
        m = r["blocks"]["market"]
        for n in ("sector.sector", "sector.etf", "sector.below_50", "rs.excess_20.sector"):
            assert m[n]["reason"] == "not_covered", (n, m[n]["reason"])
    dump["companies"] = {"NTZ": {"symbol": "NTZ", "sector": "Energy", "industry": "Oil & Gas",
                                 "refreshed_at": "2026-12-01"}}
    built = RC.build_rows(dump, str(tmp_path / "b"), now=P + timedelta(hours=9))
    ntz = next(r for r in built["rows"] if r["symbol"] == "NTZ")["blocks"]["market"]
    assert ntz["sector.sector"]["value"] == "Energy" and ntz["sector.etf"]["value"] == etf
    assert ntz["rs.excess_20.sector"]["state"] == "ok" and ntz["sector.below_50"]["state"] == "ok"
    amd = next(r for r in built["rows"] if r["symbol"] == "AMD")["blocks"]["market"]
    assert amd["sector.sector"]["reason"] == "sector_unmapped"          # read, and no label on file
    assert etf in RC.sector_etfs(dump) and RC.sector_etfs({"alerts": {}}) == set()


def test_obstacle_r_refuses_a_split_inside_the_daily_levels_span():
    """F6: trigger 0.40, stop 0.3819, prior-day high 0.42 → 1.10R; the same bars re-adjusted ×10 by a later reverse
    split must not read 33.1R: split_suspect. An unread split list keeps the value, labelled unchecked."""
    s = sig()
    days = market_days(date(2026, 12, 22), 10)
    df = daily_frame(days, [0.38] * 10)                                   # highs 0.3838: under the trigger
    df.loc[df.index[-1], "high"] = 0.42
    mins = minutes(D, datetime.min.time().replace(hour=9, minute=30), 120, px=0.30, hi_add=0.001, lo_sub=0.001)
    lv = SRC.levels(mins, df, D, T, "luk_long", entry_frame_min=5)
    none = {"rows": [], "since": "2026-01-01", "read_at": "2026-12-24T01:00:00+00:00"}
    g = SRC.level_gaps(mins, df, D, T, entry_frame_min=5, splits=none, cache_day=date(2026, 12, 23))
    assert g["split"]["split"] == "none_in_window"
    out = X.read(s, None, lv, empty_liq(), {}, T, P, level_gaps=g)
    assert out["obstacle_r"]["value"] == pytest.approx((0.42 - 0.40) / 0.0181)
    adj = daily_frame(days, [3.8] * 10)
    adj.loc[adj.index[-1], "high"] = 4.20
    later = {"rows": [{"execution_date": "2027-01-05", "split_from": 10, "split_to": 1}], "since": "2026-01-01",
             "read_at": "2027-01-06T15:00:00+00:00"}
    lv2 = SRC.levels(mins, adj, D, T, "luk_long", entry_frame_min=5)
    g2 = SRC.level_gaps(mins, adj, D, T, entry_frame_min=5, splits=later, cache_day=date(2027, 1, 6))
    assert g2["split"]["split"] == "suspect"
    bad = X.read(s, None, lv2, empty_liq(), {}, T, P, level_gaps=g2)
    assert bad["obstacle_r"]["value"] is None and bad["obstacle_r"]["reason"] == "split_suspect"
    assert bad["obstacles"]["reason"] == "split_suspect"
    unread = SRC.level_gaps(mins, adj, D, T, entry_frame_min=5, splits=None, cache_day=date(2027, 1, 6))
    kept = X.read(s, None, lv2, empty_liq(), {}, T, P, level_gaps=unread)
    assert kept["obstacle_r"]["value"] is not None and kept["obstacle_r"]["inputs"]["split"] == "unchecked"
    short_list = dict(later, read_at="2026-12-30T01:00:00+00:00")            # read before the cache day
    assert SRC.level_gaps(mins, adj, D, T, entry_frame_min=5, splits=short_list,
                          cache_day=date(2027, 1, 6))["split"]["split"] == "unchecked"


def test_level_gaps_null_obstacles_until_every_source_is_built():
    s = sig()
    days, df = _daily()
    lv = [{"price": 1.0, "source": "psy_level", "date": None}]
    g = SRC.level_gaps([], df, D, T, entry_frame_min=5)
    assert g["intraday"] == "minutes_not_cached"
    out = X.read(s, None, lv, empty_liq(), {}, T, P, level_gaps=g)
    assert out["obstacles"]["reason"] == "minutes_not_cached" and out["obstacle_r"]["reason"] == "minutes_not_cached"
    cut = minutes(D, datetime.min.time().replace(hour=9, minute=30), 20)       # the cache stops at 09:50
    assert SRC.level_gaps(cut, df, D, T, entry_frame_min=5)["intraday"] == "minutes_not_cached"
    first = minutes(D, datetime.min.time().replace(hour=11, minute=0), 10)     # nothing before the entry bar: real
    assert SRC.level_gaps(first, df, D, T, entry_frame_min=5)["intraday"] is None
    nd = SRC.level_gaps(first, None, D, T, entry_frame_min=5, daily_reason="bar_not_final")
    assert nd["prior_day"] == "bar_not_final" and nd["prior_week"] == "bar_not_final"
    z = X.read(sig(trigger=0.40, stop=0.40), None, lv, empty_liq(), {}, T, P, level_gaps=g)
    assert z["obstacle_r"]["reason"] == "zero_risk"


def test_luk_session_outcomes_refuse_a_split_after_D():
    t0 = SS.parse_ts(P).replace(second=0) + timedelta(minutes=1)
    bars = [(t0 + timedelta(minutes=i), 10, 10.2, 9.9, 10.1, 100) for i in range(10)]
    closes = {"2026-12-24": 10.5, "2026-12-31": 1.05}
    sp = {"rows": [{"execution_date": "2026-12-29", "split_from": 1, "split_to": 10}], "since": "2026-01-01",
          "read_at": "2027-01-10T00:00:00+00:00"}
    o = O.read(out_alert(strategy="luk_long"), bars, [5], closes=closes, splits=sp, closes_cached_on="2027-01-08")
    assert o["sessions"]["1"]["reason"] == "split_suspect"                # the cache day is after the split
    assert o["sessions"]["5"]["reason"] == "split_suspect" and o["sessions"]["5"]["close_r"] is None
    none = O.read(out_alert(strategy="luk_long"), bars, [5], closes={"2026-12-24": 10.5},
                  splits=dict(sp, rows=[]), closes_cached_on="2027-01-08")
    assert none["sessions"]["1"]["close_r"] == pytest.approx(1.0) and none["sessions"]["1"]["split"] == "none_in_window"
    unread = O.read(out_alert(strategy="luk_long"), bars, [5], closes={"2026-12-24": 10.5})
    assert unread["sessions"]["1"]["close_r"] == pytest.approx(1.0) and unread["sessions"]["1"]["split"] == "unchecked"
    assert o["horizons"]["5"]["mfe_r"] is not None                       # 1-minute horizons need no split check


def test_raw_daily_frames_are_stored_once_and_rebuild_the_market_block(probe, no_network, tmp_path):
    """F7: the stock's and the benchmarks' daily docs are stored once each (shared blobs, named per row), and the
    market block recomputes from them after price_cache moves; a missing blob fails verify."""
    import gzip
    from research_context import market as MK
    from scripts import research_context as RC
    dpath = _write_dump(tmp_path, probe.dump(_db(), "2026-12-23", app_root=BACKEND, now=P))
    _write_bars(tmp_path / "b", "2026-12-23", cached_at=SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60)
    store = tmp_path / "store"
    assert _compute(RC, dpath, tmp_path / "b", store, P + timedelta(hours=9))[0] == 0
    st = ST.Store(str(store))
    lines = st.snaps.lines()
    spy = set()
    for ln in lines:
        inp = json.loads(gzip.open(os.path.join(st.inputs_dir, f"{ln['inputs_sha256']}.json.gz")).read())
        assert {"daily:SPY", "daily:QQQ", "daily:IWM", f"daily:{ln['row']['symbol']}"} <= set(inp["blobs"])
        spy.add(inp["blobs"]["daily:SPY"])
    assert len(spy) == 1
    ntz = next(ln for ln in lines if ln["row"]["symbol"] == "NTZ")
    inp = json.loads(gzip.open(os.path.join(st.inputs_dir, f"{ntz['inputs_sha256']}.json.gz")).read())
    frames = {}
    for name, h in inp["blobs"].items():
        if name.startswith("daily:"):
            b = json.loads(gzip.open(os.path.join(st.inputs_dir, f"{h}.json.gz")).read())
            frames[b["symbol"]] = RC.daily_meta({"daily": b})
    again = MK.read("NTZ", "2026-12-23", ntz["row"]["times"]["bar_close_t"], frames, {})
    assert {k: (f["value"], f["reason"]) for k, f in again.items()} == \
        {k: (f["value"], f["reason"]) for k, f in ntz["row"]["blocks"]["market"].items()}
    os.remove(os.path.join(st.inputs_dir, f"{next(iter(spy))}.json.gz"))
    ok, _h, _n = st.verify()
    assert ok is False and "blob" in st.last_why


def test_verify_catches_an_edited_last_envelope_and_an_empty_store(tmp_path):
    """F8: the last line's envelope is self-hashed; a missing or empty store fails unless expect_n is 0."""
    from scripts import research_context as RC
    for how in ("code_sha", "written_at", "inputs_sha256"):
        st = ST.Store(str(tmp_path / how), clock=clock(), code_sha_value="c1")
        rows = [make_row(gg_doc(_id=f"GG:2026-12-23|N{i}|bull_flag", symbol=f"N{i}")) for i in range(3)]
        st.append(rows, inputs={r["_id"]: {"bars": [i]} for i, r in enumerate(rows)})
        path = os.path.join(str(tmp_path / how), ST.SNAP_FILE)
        lines = open(path, "rb").read().split(b"\n")[:-1]
        last = json.loads(lines[-1])
        assert last["inputs_sha256"] is not None
        last[how] = None if how == "inputs_sha256" else "tampered"
        lines[-1] = ST.canonical(last)
        open(path, "wb").write(b"\n".join(lines) + b"\n")
        assert st.verify()[0] is False, how
        assert RC.main(["verify", "--store", str(tmp_path / how)], out=io.StringIO()) == C.EXIT_VERIFY_BROKEN
    missing = tmp_path / "nope"
    assert ST.Store(str(missing)).verify()[0] is False
    assert RC.main(["verify", "--store", str(missing)], out=io.StringIO()) == C.EXIT_VERIFY_BROKEN
    assert ST.Store(str(missing)).verify(expect_n=0)[0] is True
    (tmp_path / "empty").mkdir()
    (tmp_path / "empty" / ST.SNAP_FILE).write_bytes(b"")
    assert ST.Store(str(tmp_path / "empty")).verify()[0] is False
