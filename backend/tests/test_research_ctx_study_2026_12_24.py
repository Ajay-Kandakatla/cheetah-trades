"""WP-6 research context study (spec 2026-12-24 §4, §5 WP-6). SYNTHETIC rows and quotes only — no fetch, no Mongo,
no outcome on a real signal. Every number here is a fixture, never a measured result."""
from __future__ import annotations

import inspect
import json
import os
import socket
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from research_context import constants as RC
from scripts import research_context_study as S

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
AFTER_CLOSE = datetime(2026, 12, 24, 15, 0, tzinfo=ET)        # half day: closed at 13:00 ET


# ── fixtures ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _rows(gap: float, *, n_dates: int = 40, per_date: int = 10, seed: int = 1, cost_kept: float = 0.05,
          cost_dropped: float = 0.05, seg: str = "seg_a", noise: float = 0.5):
    """Study rows with a PLANTED gross gap between kept (value >= 0.5) and dropped (value < 0.5)."""
    rng = np.random.default_rng(seed)
    out = []
    for d in range(n_dates):
        for j in range(per_date):
            v = float(rng.random())
            g = (gap if v >= 0.5 else 0.0) + float(rng.normal(0, noise))
            out.append({"event_id": f"gg:alert:{d}-{j}", "symbol": f"S{(d * 7 + j) % 40}",
                        "date": f"2026-{1 + d // 28:02d}-{1 + d % 28:02d}", "bucket": "10" if j % 2 else "11",
                        "rule_segment": seg, "break_on": "body_close", "value": v, "reason": None,
                        "filled": True, "miss": None, "gross_r": g,
                        "net_r": g - (cost_kept if v >= 0.5 else cost_dropped), "price": 2.0})
    return out


TEST_HIGH = ("G5", "rs.excess_20.iwm", "high")


def _line(src, **row):
    """One line of the WP-5 recorder's latency.jsonl (`scripts/research_context.py latency_rows`)."""
    return {"source": src, "row": row}


def _read(rows, window="HOLDOUT", target=50, draws=2000):
    return S.read_test(rows, TEST_HIGH, cut=0.5, window=window, target_per_arm=target, draws=draws)


def _word(rows, **kw):
    r = _read(rows, **kw)
    gate = {"recording_only": False}
    return S.cohort_verdicts({"G5": r}, gate)["G5"]


P = datetime(2026, 12, 22, 10, 6, 12, tzinfo=ET)                 # publication time


def _q(t, bid, ask, bs=10000, as_=10000):
    return {"quote_t": t, "bid": bid, "ask": ask, "bid_size": bs, "ask_size": as_}


def _bar(t, o, h, l, c, v=100000):
    return {"t": t, "o": o, "h": h, "l": l, "c": c, "v": v}


def _pre_bars():
    """Five closed 1-minute bars before P (10:01–10:05 start), for V5$."""
    return [_bar(datetime(2026, 12, 22, 10, m, tzinfo=ET), 1.0, 1.01, 0.99, 1.0) for m in range(0, 6)]


LONG = {"side": "long", "trigger": 1.00, "stop": 0.95, "P": P, "exit_rule": "gajjala"}
SESSION_END = datetime(2026, 12, 22, 16, 0, tzinfo=ET)
KW = dict(session_end=SESSION_END, q_usd=754.0, size_unit="shares")


# ── guards ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_refuses_inside_regular_hours():
    with pytest.raises(S.StudyRefused):
        S.refuse_inside_rth(datetime(2026, 12, 22, 11, 0, tzinfo=ET))
    with pytest.raises(S.StudyRefused):
        S.refuse_inside_rth(datetime(2026, 12, 24, 12, 59, tzinfo=ET))   # half day, still open
    S.refuse_inside_rth(datetime(2026, 12, 24, 13, 0, tzinfo=ET))       # half-day close
    S.refuse_inside_rth(datetime(2026, 12, 22, 16, 0, tzinfo=ET))
    S.refuse_inside_rth(datetime(2026, 12, 22, 9, 29, tzinfo=ET))
    S.refuse_inside_rth(datetime(2026, 12, 26, 11, 0, tzinfo=ET))       # Saturday
    with pytest.raises(S.StudyRefused):
        S.refuse_inside_rth(datetime(2026, 12, 22, 11, 0))              # naive refused
    assert S.main(["dry-run"], now=datetime(2026, 12, 22, 11, 0, tzinfo=ET)) == S.EXIT_REFUSED


def test_missing_or_changed_hash_refuses(tmp_path):
    with pytest.raises(S.StudyRefused):
        S.check_freeze(None)
    with pytest.raises(S.StudyRefused):
        S.check_freeze(tmp_path)
    for name in ("design", "prereg"):
        (tmp_path / f"{name}.json").write_text(json.dumps({"x": name}))
        (tmp_path / f"{name}.sha256").write_text(S.sha256_file(tmp_path / f"{name}.json") + "\n")
    assert set(S.check_freeze(tmp_path)) == {"design.sha256", "prereg.sha256"}
    (tmp_path / "prereg.json").write_text(json.dumps({"x": "edited"}))
    with pytest.raises(S.StudyRefused):
        S.check_freeze(tmp_path)
    assert S.main(["study"], now=AFTER_CLOSE) == S.EXIT_REFUSED
    assert S.main(["study", "--freeze", str(tmp_path)], now=AFTER_CLOSE) == S.EXIT_REFUSED


def test_any_fetch_mode_exits_3_before_a_request(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    for argv in (["fetch"], ["fetch-quotes"], ["fetch-bars"], ["fetch-history"], ["dry-run", "--fetch"]):
        assert S.main(argv, now=AFTER_CLOSE) == RC.EXIT_SCOPE_NOT_APPROVED == 3
    called = []
    with pytest.raises(S.ScopeNotApproved):
        S.fetch_history({"windows": 10}, fetcher=lambda *a: called.append(a))
    assert called == []
    assert inspect.signature(S.fetch_history).parameters["fetcher"].default is inspect.Parameter.empty


def test_dry_run_completes_with_sockets_blocked_and_no_key(monkeypatch, tmp_path, capsys):
    def boom(*a, **k):
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    for k in list(os.environ):
        if "MASSIVE" in k.upper() or "POLYGON" in k.upper() or k.upper().endswith("_KEY"):
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setitem(sys.modules, "massive_keys", None)        # any key import would raise
    cache = tmp_path / "cache"
    (cache / "minutes" / "2026-12-22").mkdir(parents=True)
    (cache / "minutes" / "2026-12-22" / "AAA.json").write_text("{}")
    sig = tmp_path / "alerts.jsonl"
    rows = [
        {"source": "gajjala_alerts", "_id": "GG:AAA:1", "symbol": "AAA", "entry_bar_t": "2026-12-22 10:05",
         "claimed_at": "2026-12-22T15:06:12Z", "state": "pushed"},
        {"source": "gajjala_alerts", "_id": "GG:AAA:2", "symbol": "AAA", "entry_bar_t": "2026-12-22 10:05",
         "claimed_at": "2026-12-22T15:06:40Z", "state": "pushed"},
        {"source": "gajjala_alerts", "_id": "GG:BBB:1", "symbol": "BBB", "entry_bar_t": "2026-12-23 11:00",
         "claimed_at": "2026-12-23T16:01:12Z", "state": "pushed"},
        {"source": "gajjala_alerts", "_id": "GGD:CCC:1", "symbol": "CCC", "entry_bar_t": "2026-12-23 11:00",
         "claimed_at": "2026-12-23T16:01:12Z", "state": "pushed"},
        {"source": "luk_alerts", "_id": "x1", "symbol": "NVDA", "entry_bar_t": "2026-12-22 10:30",
         "claimed_at": "2026-12-22T15:34:00Z", "frame": "5m", "state": "pushed"},
    ]
    sig.write_text("\n".join(json.dumps(r) for r in rows))
    assert S.main(["dry-run", "--signals", str(sig), "--cache", str(cache)], now=AFTER_CLOSE) == 0
    out = capsys.readouterr().out
    assert "requests made: 0" in out and S.UNKNOWN_UNTIL_CALL in out
    d = S.dry_run(S.signals_from_rows(rows), cache)
    gg = next(r for r in d["rows"] if r["strategy"] == "gajjala" and r["window"] == "DEV")
    assert gg["signals"] == 3 and gg["names"] == 2                          # GGD: never a signal
    assert gg["minute_days_on_file"] == 1 and gg["minute_days_missing"] == 1
    assert gg["quote_calls_page_cap"] == gg["quote_windows"] * d["page_cap"]
    assert gg["coverage_now"] == 0.0                                       # no quote is on file
    hold = [r for r in d["rows"] if r["window"] == "HOLDOUT"]
    assert hold and all("not started" in r["note"] for r in hold)
    older = next(r for r in d["rows"] if r["window"] == "OLDER")
    assert "basis" in older and older["sessions"] > 100
    assert d["requests_made"] == 0


def test_dry_run_merges_adjacent_entry_windows():
    sigs = [{"strategy": "gajjala", "symbol": "AAA", "D": date(2026, 12, 22), "bar_close": P,
             "P": P + timedelta(seconds=s)} for s in (0, 30, 3600)]
    d = S.dry_run(sigs, None, fill_delays_s=[3.0, 56.0, 179.0])
    gg = next(r for r in d["rows"] if r["strategy"] == "gajjala" and r["window"] == "DEV")
    assert gg["entry_windows_merged"] == 2 and gg["exit_windows"] == 3


# ── clocks ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_naive_entry_bar_t_is_et_never_utc():
    a = {"entry_bar_t": "2026-12-22 11:05", "claimed_at": "2026-12-22T16:06:12Z"}
    assert S.publish_delay_s(a) == 72.0
    b = {"entry_bar_t": "2026-07-15 10:00", "claimed_at": "2026-07-15T14:01:10Z"}
    assert S.publish_delay_s(b) == 70.0


def test_at_is_never_publication():
    a = {"entry_bar_t": "2026-12-22 11:05", "at": "2026-12-22T16:05:30Z"}
    assert S.published_utc(a) is None and S.publish_delay_s(a) is None
    b = dict(a, claimed_at="2026-12-22T16:06:12Z")
    assert S.publish_delay_s(b) == 72.0
    tab = S.latency_table([_line("gajjala", **dict(a, _id="GG:X:1", state="pushed"))])
    assert tab[0]["n"] == 0
    with pytest.raises(S.StudyRefused):
        S.check_latency_inputs(tab)                                          # an all-zero table is refused


def test_luk_frames_never_pool():
    rows = []
    for i, (fr, st, delay) in enumerate([("1m", "pushed", 77), ("1m", "pushed", 79), ("5m", "pushed", 290),
                                         ("5m", "shadow", 295), ("5m", "pushed", 300)]):
        c = datetime(2026, 12, 22, 10, 30, tzinfo=ET)
        rows.append(_line("luk_long", _id=f"l{i}", frame=fr, state=st, entry_bar_t=c.strftime("%Y-%m-%d %H:%M"),
                          claimed_at=(c + timedelta(seconds=delay)).astimezone(UTC).isoformat()))
    tab = [t for t in S.latency_table(rows) if t["source"] == "luk_alerts"]
    groups = {t["group"]: t for t in tab}
    assert set(groups) == {"frame:1m pushed", "frame:5m pushed", "frame:5m shadow"}
    assert groups["frame:1m pushed"]["n"] == 2 and groups["frame:1m pushed"]["p90"] < 80
    assert groups["frame:5m pushed"]["p10"] > 280
    no_frame = S.latency_table([_line("luk_long", **dict(rows[0]["row"], frame=None))])
    assert no_frame[0]["group"].startswith("frame:unknown")


def test_latency_lane_join_hub_claim_and_borrowed():
    alert = _line("gajjala", _id="GG:A:1", state="pushed", entry_bar_t="2026-12-22 10:05",
                  claimed_at="2026-12-22T15:06:12Z")
    lane = _line("lane", _id="GG:A:1", ordered_at="2026-12-22T15:06:40Z", fill_t="2026-12-22T15:06:43Z",
                 order_source="hub_claim", notional=754.0)
    tab = S.latency_table([alert, lane])
    ttf = [t for t in tab if t["step"] == "time_to_fill"]
    assert {t["group"] for t in ttf if t["basis"] == "measured"} == {"all", "hub_claim"}
    assert all(t["p50"] == 31.0 for t in ttf)
    assert {t["source"] for t in ttf if t["basis"] == "borrowed"} == {"luk_alerts", "luk_short_alerts"}
    assert S.lane_notionals([lane])["primary"] == 754.0
    unfilled = _line("lane", **dict(lane["row"], _id="GG:A:2", fill_t=None, notional=99999.0))
    assert S.lane_notionals([lane, unfilled])["n"] == 1
    shadow = _line("gajjala", **dict(alert["row"], _id="SHADOW:GG:A:1"))
    assert not [t for t in S.latency_table([shadow]) if t["source"] == "gajjala_alerts"]


def test_delay_of_zero_or_less_is_refused():
    for d in (0, 0.0, -1, None, float("nan")):
        with pytest.raises(S.StudyRefused):
            S.check_delay(d)
    with pytest.raises(S.StudyRefused):
        S.fill_delays([0, 0, 0, 0, 5])
    with pytest.raises(S.StudyRefused):
        S.fill_one(LONG, [], [], 0, **KW)
    assert S.fill_delays([1, 2, 3, 4, 5]) == (1.4, 2.0, 3.0, 4.0, 4.6)


# ── quotes ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_quote_after_P_is_refused_as_a_feature():
    after = _q(P + timedelta(seconds=1), 0.99, 1.00)
    assert S.feature_quote([after], P) == (None, "no_quote")
    stale = _q(P - timedelta(seconds=RC.QUOTE_MAX_AGE_SEC + 1), 0.99, 1.00)
    assert S.feature_quote([stale, after], P) == (None, "stale_quote")
    good = _q(P - timedelta(seconds=5), 0.99, 1.00)
    q, why = S.feature_quote([good, after], P)
    assert q is good and why is None
    assert S.feature_quote([_q(P - timedelta(seconds=2), 1.01, 1.00)], P) == (None, "quote_crossed")
    with pytest.raises(S.StudyRefused):
        S.assert_feature_before_fill(good, good)
    S.assert_feature_before_fill(good, after)


def test_quote_at_semantics():
    q1, q2 = _q(P - timedelta(seconds=10), 1, 1.01), _q(P - timedelta(seconds=1), 1, 1.02)
    assert S.quote_at([q2, q1, {"bid": 1}], P) is q2
    assert S.quote_at([q1], P - timedelta(seconds=11)) is None
    with pytest.raises(ValueError):
        S.quote_at([q1], datetime(2026, 12, 22, 10, 0))


def test_quote_at_parity_with_entry_quality():
    pit = pytest.importorskip("trading.pounce.pit")
    qs = [_q(P - timedelta(seconds=s), 1, 1.01) for s in (30, 10, 10, 1)] + [_q(P + timedelta(seconds=2), 1, 1.03)]
    for t in (P - timedelta(seconds=40), P - timedelta(seconds=10), P, P + timedelta(seconds=5)):
        assert S.quote_at(qs, t) is pit.quote_at(qs, t)


# ── costs ──────────────────────────────────────────────────────────────────────────────────────────────────────────
BARS5 = [_bar(datetime(2026, 12, 22, 10, m, tzinfo=ET), 1.0, 1.02, 0.98, 1.0, 50000) for m in range(5)]


def test_order_inside_displayed_size_has_zero_depth():
    q = _q(P, 0.99, 1.00, as_=1000)
    c = S.side_cost(q, buy=True, q_usd=754.0, bars5=BARS5, size_unit="shares")
    assert c["depth"] == 0.0 and c["slip"] == c["volume"] > 0
    lots = S.side_cost(_q(P, 0.99, 1.00, as_=5), buy=True, q_usd=754.0, bars5=BARS5, size_unit="round_lots")
    assert lots["depth"] == pytest.approx(0.005 * (754 / 500 - 1))


def test_doubling_the_spread_doubles_the_half_spread_cost():
    a, b = _q(P, 0.99, 1.01, as_=100), _q(P, 0.98, 1.02, as_=100)
    assert S.half_spread(b) == pytest.approx(2 * S.half_spread(a))
    ca = S.side_cost(a, buy=True, q_usd=754.0, bars5=BARS5, size_unit="shares")
    cb = S.side_cost(b, buy=True, q_usd=754.0, bars5=BARS5, size_unit="shares")
    assert cb["half_spread"] == pytest.approx(2 * ca["half_spread"])
    assert S.depth_slip(0.02, 754, 100) == pytest.approx(2 * S.depth_slip(0.01, 754, 100))


def test_a_larger_order_never_costs_less():
    q = _q(P, 0.99, 1.00, as_=800)
    last = -1.0
    for usd in (50, 137, 754, 800, 2000, 4104, 20000):
        c = S.side_cost(q, buy=True, q_usd=float(usd), bars5=BARS5, size_unit="shares")["slip"]
        assert c >= last
        last = c


def test_missing_size_unit_or_v5_gives_cost_unknown_never_zero_or_5bps():
    base = dict(buy=True, q_usd=754.0, bars5=BARS5, size_unit="shares")
    assert S.side_cost(_q(P, 0.99, 1.0, as_=None), **base)["reason"] == "cost_unknown"
    assert S.side_cost(_q(P, 0.99, 1.0), **dict(base, size_unit=None))["reason"] == "cost_unknown"
    zero_v = [dict(b, v=0) for b in BARS5]
    assert S.side_cost(_q(P, 0.99, 1.0), **dict(base, bars5=zero_v))["slip"] is None
    assert S.side_cost(_q(P, 0.99, 1.0), **dict(base, bars5=BARS5[:4]))["slip"] is None
    assert S.side_cost(_q(P, 0.99, 1.0), **dict(base, q_usd=None))["slip"] is None
    quotes, bars = _target_path()
    t = S.simulate(LONG, quotes, bars, (2.0,), **dict(KW, size_unit=None))
    assert t["filled"] and t["gross_r"] is not None and t["net_r"] is None and t["net_reason"] == "cost_unknown"
    fixed = S.simulate(LONG, quotes, bars, (2.0,), fixed_bps=RC.SENS_FIXED_BPS_PER_SIDE, **dict(KW, size_unit=None))
    assert fixed["net_r"] is not None and t["net_r"] != fixed["net_r"]


def test_unknown_borrow_never_enters_net():
    short = {"side": "short", "trigger": 1.00, "stop": 1.05, "P": P, "exit_rule": "gajjala"}
    quotes = [_q(P - timedelta(seconds=5), 1.00, 1.01), _q(P + timedelta(seconds=3), 0.99, 1.00),
              _q(datetime(2026, 12, 22, 10, 9, 20, tzinfo=ET), 0.92, 0.93)]
    bars = _pre_bars() + [_bar(datetime(2026, 12, 22, 10, m, tzinfo=ET), 0.99, 0.995, 0.97, 0.98) for m in (7, 8)] \
        + [_bar(datetime(2026, 12, 22, 10, 9, tzinfo=ET), 0.98, 0.98, 0.91, 0.92)]
    t = S.simulate(short, quotes, bars, (2.0,), **KW)
    assert t["filled"] and t["gross_r"] > 0 and t["net_r"] is None and t["net_reason"] == "borrow_unknown"
    t2 = S.simulate(short, quotes, bars, (2.0,), borrow_annual_pct=5.0, **KW)
    assert t2["net_r"] is not None and t2["net_r"] < t2["gross_r"]
    rows = [dict(r, net_r=None) if i % 3 == 0 else r for i, r in enumerate(_rows(1.0))]
    rd = _read(rows)
    assert rd["n_net_unknown"] == sum(1 for r in rows if r["net_r"] is None)


def test_fixed_30s_5bps_row_never_carries_a_verdict_word():
    quotes, bars = _target_path()
    rows = S.sensitivity_rows(LONG, quotes, bars, (2.0, 3.0), (2.0,), **KW)
    assert len(rows) == 3 and rows[0]["row"].startswith("fixed 30 s")
    assert all("verdict" not in r for r in rows)
    text = S.render_sensitivity(rows)
    assert not any(w in text for w in RC.VERDICT_WORDS)


# ── trade model ────────────────────────────────────────────────────────────────────────────────────────────────────
def _target_path():
    quotes = [_q(P - timedelta(seconds=5), 0.99, 1.00), _q(P + timedelta(seconds=3), 1.00, 1.01),
              _q(datetime(2026, 12, 22, 10, 8, 20, tzinfo=ET), 1.07, 1.08)]
    bars = _pre_bars() + [_bar(datetime(2026, 12, 22, 10, 7, tzinfo=ET), 1.01, 1.03, 1.00, 1.02),
                          _bar(datetime(2026, 12, 22, 10, 8, tzinfo=ET), 1.02, 1.08, 1.02, 1.07)]
    return quotes, bars


def test_long_fills_at_the_ask_after_P_plus_d_and_exits_at_target():
    quotes, bars = _target_path()
    t = S.fill_one(LONG, quotes, bars, 2.0, **KW)
    assert t["filled"] and t["entry_px"] == 1.01 and t["exit"] == "target" and t["exit_px"] == 1.07
    assert t["entry_t"] > P
    assert t["gross_r"] == pytest.approx((1.075 - 1.005) / (1.005 - 0.95))
    assert t["net_r"] < t["gross_r"]


def test_stop_and_target_in_the_same_minute_is_the_stop_and_a_gap_fills_at_the_quote():
    quotes = [_q(P + timedelta(seconds=3), 1.00, 1.01),
              _q(datetime(2026, 12, 22, 10, 7, 30, tzinfo=ET), 0.90, 0.91)]
    bars = _pre_bars() + [_bar(datetime(2026, 12, 22, 10, 7, tzinfo=ET), 1.01, 1.10, 0.90, 0.91)]
    t = S.fill_one(LONG, quotes, bars, 2.0, **KW)
    assert t["exit"] == "stop" and t["exit_px"] == 0.90 and t["exit_px"] != LONG["stop"]
    assert t["gross_r"] < -1


def test_not_filled_kinds_are_counted():
    quotes, bars = _target_path()
    assert S.fill_one(dict(LONG, stop=1.00), quotes, bars, 2.0, **KW)["miss"] == "zero_risk"
    assert S.fill_one(dict(LONG, stop=1.02), quotes, bars, 2.0, **KW)["miss"] == "invalid_stop"
    assert S.fill_one(LONG, [], bars, 2.0, **KW)["miss"] == "no_quote"
    late = dict(LONG, P=datetime(2026, 12, 22, 15, 59, 59, tzinfo=ET))
    assert S.fill_one(late, quotes, bars, 2.0, **KW)["miss"] == "window_closed"
    through = [_q(P + timedelta(seconds=1), 0.94, 0.95)] + quotes
    assert S.fill_one(LONG, through, bars, 2.0, **KW)["miss"] == "stop_first"
    all_miss = S.simulate(LONG, [], bars, (1.0, 2.0, 3.0, 4.0, 5.0), **KW)
    assert not all_miss["filled"] and all_miss["misses"] == {"no_quote": 5}


def test_five_delays_mean_over_filled_only():
    quotes, bars = _target_path()
    t = S.simulate(LONG, quotes, bars, (2.0, 3.0, 200.0, 201.0, 202.0), **KW)
    assert t["filled"] and t["n_filled"] == 2 and t["misses"] == {"no_quote": 3}


def test_modeled_publication_has_25_cells():
    cells = S.modeled_publication(P, [67, 70, 72, 80, 90], [3, 10, 56, 100, 179])
    assert len(cells) == 25 and all(c["basis"] == "modeled" and c["P"] > P for c in cells)


def test_split_inside_the_window_gives_the_right_return():
    a, e = date(2026, 12, 1), date(2026, 12, 5)
    fwd = S.split_return(100.0, 26.0, [{"execution_date": "2026-12-03", "split_from": 1, "split_to": 4}], a, e)
    assert fwd["value"] == pytest.approx(0.04) and fwd["split"] == "applied"
    rev = S.split_return(1.0, 4.4, [{"execution_date": "2026-12-03", "split_from": 4, "split_to": 1}], a, e)
    assert rev["value"] == pytest.approx(0.10)
    outside = S.split_return(100.0, 26.0, [{"execution_date": "2026-12-08", "split_from": 1, "split_to": 4}], a, e)
    assert outside["value"] == pytest.approx(-0.74) and outside["split"] == "none"
    assert S.split_return(100.0, 101.0, None, a, e)["split"] == "unchecked"
    assert S.split_return(None, 101.0, [], a, e)["value"] is None


# ── verdicts ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_planted_1r_gross_gap_reads_edge():
    r = _word(_rows(1.0))
    assert r["verdict"] == "EDGE" and r["holm_pass"] and r["stat"] > 0.8
    assert r["ci_date"][0] > 0 and r["ci_symbol"][0] > 0


def test_inverted_plant_reads_inverted():
    assert _word(_rows(-1.0))["verdict"] == "INVERTED"


def test_shuffled_features_read_null():
    rows = _rows(1.0)
    rng = np.random.default_rng(7)
    vals = [r["value"] for r in rows]
    rng.shuffle(vals)
    shuffled = [dict(r, value=v) for r, v in zip(rows, vals)]
    assert _word(shuffled)["verdict"] == "NULL"


def test_under_the_power_target_reads_too_small():
    assert _word(_rows(1.0), target=10_000)["verdict"] == "TOO SMALL"
    assert _word(_rows(1.0), target=None)["verdict"] == "TOO SMALL"


def test_cost_only_gain_reads_cost_effect():
    rows = _rows(0.0, cost_kept=0.0, cost_dropped=2.0, noise=0.5)
    r = _word(rows)
    assert S._sep(r["ci_date"], r["ci_symbol"]) == 0
    assert r["verdict"] == "COST EFFECT"


def test_smallest_visible_gap_over_the_line_is_recording_only():
    gate = S.cohort_gate(2.6, 228, 3)
    assert gate["recording_only"] and gate["smallest_gap_r"] > RC.RECORDING_ONLY_GAP_R
    r = S.cohort_verdicts({"G5": _read(_rows(1.0))}, gate)["G5"]
    assert r["verdict"] is None and r["status"] == "recording_only" and r["pays"] is None
    assert not S.cohort_gate(1.0, 228, 3)["recording_only"]


def test_power_arithmetic_matches_spec_table():
    a = S.holm_first_step(3)
    assert a == pytest.approx(0.05 / 9)
    assert S.power_per_arm(1.0, 0.5, a) == pytest.approx(157, abs=2)
    assert S.power_per_arm(1.0, 1.0, a) == pytest.approx(39, abs=1)
    assert S.power_per_arm(2.6, 0.5, a) == pytest.approx(1060, abs=10)
    assert S.smallest_visible_gap(1.0, 228, a) == pytest.approx(0.41, abs=0.02)


def test_holm_step_down():
    assert S.holm({"a": 0.001, "b": 0.004, "c": 0.5}, 0.0167) == {"a": True, "b": True, "c": False}
    assert S.holm({"a": 0.012, "b": 0.009}, 0.0167) == {"a": False, "b": False}
    assert S.holm({"a": 0.012, "b": 0.001}, 0.0167) == {"a": True, "b": True}
    assert S.holm({"a": None, "b": 0.001}, 0.0167) == {"a": False, "b": True}


def test_older_never_prints_a_verdict_word():
    r = _word(_rows(1.0), window="OLDER")
    assert r["verdict"] is None and r["pays"] is None
    text = S.render_read(r)
    assert not any(w in text for w in RC.VERDICT_WORDS)
    dev = _word(_rows(1.0), window="DEV")
    assert dev["verdict"] is None
    hold = S.render_read(_word(_rows(1.0)))
    assert "EDGE" in hold


def test_no_table_joins_mkt_to_an_outcome():
    with pytest.raises(S.StudyRefused):
        S.read_test(_rows(1.0), ("X", "mkt.iwm.trend", "high"), cut=0.5, window="HOLDOUT", target_per_arm=50)
    with pytest.raises(S.StudyRefused):
        S.refuse_mkt_join("mkt.regime")
    c = S.regime_counts([{"mkt.regime": "up", "gross_r": 1.0}, {"mkt.regime": "down", "gross_r": -1.0}])
    assert c["by_regime"] == {"up": 1, "down": 1} and "gross_r" not in json.dumps(c)


def test_two_rule_segments_never_pool():
    rows = _rows(1.0, seg="pre_body_close")[:200] + _rows(1.0, seg="body_close_v1")[200:]
    with pytest.raises(S.StudyRefused):
        _read(rows)
    with pytest.raises(S.StudyRefused):
        S.assert_one_segment([{"rule_segment": None}])


def test_unknown_is_shown_and_counted_as_dropped_on_a_second_line():
    rows = [dict(r, value=None, reason="no_cached_frame") if i % 10 == 0 else r for i, r in enumerate(_rows(1.0))]
    r = _read(rows)
    assert r["n"]["unknown"] == 40 and r["gross"]["unknown"] is not None
    assert r["unknown_as_dropped"] is not None and r["unknown_as_dropped"] != r["stat"]


def test_g3_no_obstacle_is_a_separate_cell():
    rows = [dict(r, value=None, reason="no_obstacle_found") if i % 10 == 0 else r for i, r in enumerate(_rows(1.0))]
    r = S.read_test(rows, ("G3", "obstacle_r", "high"), cut=0.5, window="DEV", target_per_arm=50, draws=500)
    assert r["n"]["separate"] == 40 and r["n"]["unknown"] == 0


def test_funnel_sums_close_and_misses_are_never_dropped():
    rows = _rows(1.0, n_dates=2, per_date=10)
    rows[0].update(value=None, reason="stale")
    rows[1].update(filled=False, miss="no_quote", gross_r=None)
    rows[2].update(filled=False, miss="stop_first", gross_r=None)
    f = S.funnel(rows, TEST_HIGH, 0.5)
    assert f["closes"] and f["signals"] == 20 and f["unknown"] == 1
    assert f["unknown"] + f["kept"] + f["dropped"] + f["separate"] == 20
    assert sum(sum(v.values()) for v in f["missed"].values()) == 2
    rows[3].update(filled=False, miss="dropped_quietly")
    with pytest.raises(S.StudyRefused):
        S.funnel(rows, TEST_HIGH, 0.5)


def test_median_cut_needs_100_body_close_rows_and_ignores_outcomes():
    rows = _rows(1.0)
    c1 = S.median_cut(rows, "gajjala_long")
    c2 = S.median_cut([dict(r, gross_r=-r["gross_r"]) for r in rows], "gajjala_long")
    assert c1 == c2
    with pytest.raises(S.StudyRefused):
        S.median_cut(rows[:99], "gajjala_long")
    with pytest.raises(S.StudyRefused):
        S.median_cut([dict(r, break_on=None) for r in rows], "gajjala_long")


def test_coverage_rule_drops_thin_or_null_heavy_tests():
    rows = _rows(1.0)
    assert S.coverage_rule(rows, "high", 0.5)["registered"]
    assert not S.coverage_rule(rows, "high", 0.95)["registered"]            # smaller arm under 20%
    nulls = [dict(r, value=None) if i % 2 else r for i, r in enumerate(rows)]
    assert not S.coverage_rule(nulls, "high", 0.5)["registered"]             # null rate over 40%


def test_flag_tests_keep_true_and_unknown_is_never_false():
    assert S.arm_of(True, True, None) == "kept" and S.arm_of(False, True, None) == "dropped"
    assert S.arm_of(None, True, None) == "unknown"
    with pytest.raises(S.StudyRefused):
        S.arm_of(0.3, True, None)


def test_feature_of_finds_a_field_by_def():
    row = {"blocks": {"rs": {"rs.excess_20.iwm": {"value": None, "state": "null", "reason": "sector_unmapped",
                                                  "def": "rs.excess_20.iwm@rc1"}}},
           "execution": [{"value": 0.4, "def": "extension_r@rc1"}]}
    assert S.feature_of(row, "rs.excess_20.iwm") == (None, "sector_unmapped")
    assert S.feature_of(row, "extension_r") == (0.4, None)
    assert S.feature_of(row, "obstacle_r") == (None, "not_covered")


def test_tests_registered_are_the_constants():
    assert set(RC.TESTS) == {"gajjala_long", "luk_long", "luk_short"}
    assert S.COHORT_ALPHA == pytest.approx(RC.ALPHA_PER_COHORT / 3)


def test_module_never_imports_a_fetcher_or_mongo():
    src = inspect.getsource(S)
    for bad in ("massive_keys", "stocks_key", "pymongo", "requests.get", "_http(", "insert_one", "update_one"):
        assert bad not in src


# ── refix 2026-12-24: the Luk live-segment cut, and ONE latency format end to end ──────────────────────────────────
def _luk_snapshot_row():
    """A REAL Luk-shaped snapshot row from WP-5's `snapshot.row` (no `break_on`; segment = the Luk rule hash)."""
    from research_context import snapshot as SN
    doc = {"_id": "LUK:2026-12-22|AMD|pullback", "date": "2026-12-22", "symbol": "AMD", "setup": "pullback",
           "entry_bar_t": "2026-12-22 10:30", "claimed_at": "2026-12-22T15:34:04+00:00", "frame": "5m",
           "trigger": 200.0, "stop": 196.0}
    return SN.row(SN.signal_of(doc, "luk_long"), {}, "rebuilt", "luk-hash-read-at-capture")


def _luk_rows(n=120, *, seg=None, day="2026-12-22"):
    base = _luk_snapshot_row()
    keep = {k: base[k] for k in ("strategy", "rule_segment", "break_on", "D")}
    return [dict(keep, **({"rule_segment": seg} if seg else {}), D=day, event_id=f"luk:{i}", value=float(i))
            for i in range(n)]


def test_median_cut_luk_rows_use_their_live_segment():
    base = _luk_snapshot_row()
    assert base.get("break_on") is None and base["rule_segment"] == "luk-hash-read-at-capture"
    assert base["rule_segment"] != RC.SEGMENT_PRE_BODY_CLOSE
    rows = _luk_rows()
    assert S.live_segment(rows, "luk_long") == "luk-hash-read-at-capture"
    assert S.median_cut(rows, "luk_long") == pytest.approx(59.5)            # 0..119
    assert S.median_cut(rows, "luk_long") == S.median_cut(rows, "luk_long")
    older = _luk_rows(300, seg="old-luk-rule", day="2026-11-03")
    older = [dict(r, value=1000.0 + r["value"]) for r in older]
    assert S.median_cut(older + rows, "luk_long") == pytest.approx(59.5)    # an older segment never enters the cut
    with pytest.raises(S.StudyRefused):
        S.median_cut(rows[:99], "luk_long")                                  # under CUT_MIN_ROWS: the cut waits
    with pytest.raises(S.StudyRefused):
        S.median_cut(rows, "gajjala_long")                                   # Luk rows are never a Gajjala cut
    with pytest.raises(S.StudyRefused):
        S.median_cut(rows + [dict(rows[0], strategy="gajjala")], "luk_long")  # strategies never pool
    with pytest.raises(S.StudyRefused):
        S.median_cut(rows + [dict(rows[0], rule_segment="other")], "luk_long")  # two segments on the live day
    with pytest.raises(S.StudyRefused):
        S.median_cut([dict(r, D=None) for r in rows], "luk_long")            # undated: never placed
    with pytest.raises(S.StudyRefused):
        S.median_cut(rows, "luk_sideways")


def test_median_cut_gajjala_takes_its_live_body_close_segment_only():
    new = _rows(1.0, seg="gg-live")
    old = [dict(r, rule_segment="gg-old", date="2025-12-01", value=r["value"] + 10) for r in _rows(1.0, seed=2)]
    pre = [dict(r, rule_segment=RC.SEGMENT_PRE_BODY_CLOSE, break_on=None, date="2026-12-30", value=99.0)
           for r in _rows(1.0, seed=3)]
    assert S.live_segment(old + new + pre, "gajjala") == "gg-live"
    assert S.median_cut(old + new + pre, "gajjala_long") == S.median_cut(new, "gajjala_long")
    with pytest.raises(S.StudyRefused):
        S.median_cut([dict(r, rule_segment=RC.SEGMENT_PRE_BODY_CLOSE) for r in new], "gajjala_long")


def _probe_db():
    from tests._research_ctx_fakes import FakeDb
    P0 = datetime(2026, 12, 23, 11, 6, 11, tzinfo=ET)
    return FakeDb({
        "gajjala_alerts": [
            {"_id": "GG:2026-12-23|NTZ|reversal_squeeze", "date": "2026-12-23", "symbol": "NTZ", "frame": "5m",
             "entry_bar_t": "2026-12-23 11:05", "claimed_at": P0.astimezone(UTC).isoformat(), "state": "pushed"},
            {"_id": "GGD:2026-12-23|NTZ|bull_flag", "date": "2026-12-23", "symbol": "NTZ", "state": "pushed",
             "entry_bar_t": "2026-12-23 11:05", "claimed_at": P0.astimezone(UTC).isoformat()}],
        "luk_alerts": [{"_id": "LUK:2026-12-23|AMD|pullback", "date": "2026-12-23", "symbol": "AMD", "frame": "5m",
                        "entry_bar_t": "2026-12-23 10:30", "claimed_at": "2026-12-23T15:31:30+00:00",
                        "state": "pushed"}],
        "luk_short_alerts": [],
        "gajjala_lane": [{"_id": "GG:2026-12-23|NTZ|reversal_squeeze", "ordered_at": "2026-12-23T16:06:30+00:00",
                          "fill_t": "2026-12-23T16:06:33+00:00", "fill_px": 0.41, "notional": 754.0,
                          "order_source": "hub_claim", "account": "secret"}],
        "push_history": [{"ts": int(P0.timestamp()), "kind": "gajjala_setup", "title": "T", "body": "B",
                          "receipts": [{"at": int(P0.timestamp()) + 2, "sub": "h"}]}],
    })


def _record(tmp_path):
    """probe.dump → recorder (`scripts/research_context.py latency`) → latency.jsonl, exactly as WP-5 writes it."""
    import io
    from scripts import research_context as REC
    from scripts import research_context_probe as PR
    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dump = PR.dump(_probe_db(), "2026-12-23", app_root=backend, now=datetime(2026, 12, 23, 22, 0, tzinfo=UTC))
    dpath, store = tmp_path / "dump.json", tmp_path / "store"
    dpath.write_text(json.dumps(dump))
    assert REC.main(["latency", "--dump", str(dpath), "--store", str(store)], out=io.StringIO()) == 0
    return dump, store / REC.LATENCY_FILE


def test_probe_to_latency_file_to_study_end_to_end(tmp_path, capsys):
    dump, lat = _record(tmp_path)
    assert set(dump["latency"]) == set(S.LAT_SOURCE_OF)                     # the recorder keys ARE the study's
    lines = S.load_jsonl(lat)
    assert lines and all(set(ln) == {"source", "row"} for ln in lines)
    tab = S.latency_table(lines)
    got = {(t["step"], t["source"], t["group"], t["basis"]): (t["n"], t["p50"]) for t in tab}
    assert got[("publish_delay", "gajjala_alerts", "GG: pushed", "measured")] == (1, 71.0)
    assert got[("publish_delay", "luk_alerts", "frame:5m pushed", "measured")] == (1, 90.0)
    assert got[("time_to_fill", "gajjala_lane", "all", "measured")] == (1, 22.0)
    assert got[("time_to_fill", "gajjala_lane", "hub_claim", "measured")] == (1, 22.0)
    assert got[("order_to_fill", "gajjala_lane", "all", "measured")] == (1, 3.0)
    assert got[("push_to_device", "push_history", "gajjala_setup", "measured")] == (1, 2.0)
    assert got[("time_to_fill", "luk_alerts", "borrowed from gajjala_lane", "borrowed")] == (1, 22.0)
    assert S.lane_notionals(lines)["n"] == 1 and S.lane_notionals(lines)["primary"] == 754.0
    assert S.main(["latency", "--latency", str(lat)], now=AFTER_CLOSE) == S.EXIT_OK
    out = capsys.readouterr().out
    assert "time_to_fill    gajjala_lane      all" in out and "(1) [measured]" in out and "n 1)" in out
    sigs = S.signals_from_rows(lines)                                        # the same file names the signals
    assert {(x["strategy"], x["symbol"]) for x in sigs} == {("gajjala", "NTZ"), ("luk_long", "AMD")}
    assert S.main(["dry-run", "--signals", str(lat), "--latency", str(lat)], now=AFTER_CLOSE) == S.EXIT_OK
    assert "requests made: 0" in capsys.readouterr().out


def test_latency_refuses_unknown_sources_flat_rows_and_an_empty_table(tmp_path, capsys):
    flat = {"source": "gajjala_alerts", "_id": "GG:A:1", "state": "pushed", "entry_bar_t": "2026-12-22 10:05",
            "claimed_at": "2026-12-22T15:06:12Z"}
    for bad in ([flat], [_line("gajjala_alerts", _id="GG:A:1")], [_line("lane", source="x")], ["text"]):
        with pytest.raises(S.StudyRefused):
            S.latency_table(bad)
        with pytest.raises(S.StudyRefused):
            S.lane_notionals(bad)
    with pytest.raises(S.StudyRefused):
        S.signals_from_rows([_line("mystery", _id="GG:A:1")])
    assert S.signals_from_rows([_line("lane", _id="GG:A:1"), _line("push", ts=1)]) == []
    p = tmp_path / "lat.jsonl"

    def run(lines, *extra):
        p.write_text("\n".join(json.dumps(x) for x in lines))
        return S.main(list(extra) or ["latency", "--latency", str(p)], now=AFTER_CLOSE)

    assert run([flat]) == S.EXIT_REFUSED                                    # the old flat format: refused, not empty
    assert run([]) == S.EXIT_REFUSED                                        # empty table: refused, never exit 0
    alert_only = [_line("gajjala", _id="GG:A:1", state="pushed", entry_bar_t="2026-12-22 10:05",
                        claimed_at="2026-12-22T15:06:12Z")]
    assert run(alert_only) == S.EXIT_REFUSED                                # no time to fill / no order size
    unfilled = alert_only + [_line("lane", _id="GG:A:1", ordered_at="2026-12-22T15:06:40Z", fill_t=None,
                                   notional=None, order_source=None)]
    assert run(unfilled) == S.EXIT_REFUSED
    assert run(unfilled, "dry-run", "--latency", str(p)) == S.EXIT_REFUSED  # given, it must yield the time to fill
    assert S.main(["latency"], now=AFTER_CLOSE) == S.EXIT_REFUSED
    assert S.main(["latency", "--latency", str(tmp_path / "missing.jsonl")], now=AFTER_CLOSE) == S.EXIT_REFUSED
    assert S.main(["dry-run", "--latency", str(tmp_path / "missing.jsonl")], now=AFTER_CLOSE) == S.EXIT_REFUSED
    capsys.readouterr()


def test_dry_run_keeps_the_time_to_fill_from_the_recorder_file(tmp_path, monkeypatch, capsys):
    _, lat = _record(tmp_path)
    seen = {}
    real = S.dry_run

    def spy(sigs, cache, **kw):
        seen.update(kw, n=len(sigs))
        return real(sigs, cache, **kw)

    monkeypatch.setattr(S, "dry_run", spy)
    assert S.main(["dry-run", "--signals", str(lat), "--latency", str(lat)], now=AFTER_CLOSE) == S.EXIT_OK
    assert seen["fill_delays_s"] == [22.0, 22.0, 22.0] and seen["n"] == 2  # never silently lost
    seen.clear()
    assert S.main(["dry-run", "--signals", str(lat)], now=AFTER_CLOSE) == S.EXIT_OK
    assert seen["fill_delays_s"] is None                                     # no file given → none, stated
    capsys.readouterr()
