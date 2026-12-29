"""The four EMA 9 / 21 / 50 reads (Ajay via Dot 2026-12-28): Location, Slope, Order, Compression.
KNOWN-ANSWER synthetic series only, each checked against a hand formula or an independent pure-Python EMA.
NEGATIVES: a short history is unknown fact by fact, a bad close or a split problem is unknown as a whole, no word
comes from rounding, no verdict word is served."""
from __future__ import annotations

import inspect
import json
import math
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps import ema_reads as ER

ET = ZoneInfo("America/New_York")


def _run_async(coro):
    """A private loop: `asyncio.run` would clear the thread's loop, and other test files call `get_event_loop()`."""
    import asyncio as _a
    loop = _a.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()



def own_ema(closes, span):
    """Independent of pandas: e0 = c0, e_t = a·c_t + (1 − a)·e_(t−1), a = 2 / (span + 1)."""
    a, e, out = 2.0 / (span + 1.0), None, []
    for c in closes:
        e = c if e is None else a * c + (1.0 - a) * e
        out.append(e)
    return out


def by_span(r):
    return {e["span"]: e for e in r["emas"]}


def test_the_spans_and_the_lookback_are_his_words():
    assert ER.EMA_READ_SPANS == (9, 21, 50) and ER.EMA_READ_LOOKBACK == 5
    assert ER.BASIS_TEXT == {"daily": "daily completed bars", "weekly": "weekly completed weeks"}


def test_KNOWN_ANSWER_a_flat_series_sits_at_every_line_with_no_slope_and_no_width():
    r = ER.read([100.0] * 120, as_of=date(2026, 12, 23))
    assert tuple(r) == ER.READ_KEYS and r["state"] == "ok" and r["as_of"] == "2026-12-23" and r["bars"] == 120
    for e in r["emas"]:
        assert tuple(e) == ER.EMA_KEYS
        assert (e["value"], e["diff"], e["pct"], e["side"]) == (100.0, 0.0, 0.0, "at")
        assert (e["chg_pct"], e["slope"]) == (0.0, "flat")
    assert r["order"] == {"text": "9 = 21 = 50", "strict": False, "spans": [9, 21, 50]}
    assert r["compression"] == {"pct": 0.0, "prev_pct": 0.0, "back_pct": 0.0, "vs_prev": "same", "vs_back": "same"}


def test_KNOWN_ANSWER_a_long_ramp_lags_by_half_the_span_minus_one():
    """close_t = t. After the seed has decayed an EMA of span N trails by (N − 1) / 2: 4, 10 and 24.5."""
    T = 2000
    r = ER.read([float(t) for t in range(1, T + 1)])
    e = by_span(r)
    for span, lag in ((9, 4.0), (21, 10.0), (50, 24.5)):
        assert e[span]["value"] == pytest.approx(T - lag, abs=1e-9)
        assert e[span]["diff"] == pytest.approx(lag, abs=1e-9) and e[span]["side"] == "above"
        assert e[span]["pct"] == pytest.approx((T / (T - lag) - 1) * 100, abs=1e-9)
        assert e[span]["then"] == pytest.approx(T - 5 - lag, abs=1e-9)
        assert e[span]["chg_pct"] == pytest.approx(((T - lag) / (T - 5 - lag) - 1) * 100, abs=1e-9)
        assert e[span]["slope"] == "rising"
    assert r["order"] == {"text": "9 > 21 > 50", "strict": True, "spans": [9, 21, 50]}
    c = r["compression"]
    assert c["pct"] == pytest.approx(100 * 20.5 / T, abs=1e-9)                # (T − 4) − (T − 24.5) over the close
    assert c["prev_pct"] == pytest.approx(100 * 20.5 / (T - 1), abs=1e-9)
    assert c["back_pct"] == pytest.approx(100 * 20.5 / (T - 5), abs=1e-9)
    assert (c["vs_prev"], c["vs_back"]) == ("narrowing", "narrowing")         # the same gap over a higher close


def test_KNOWN_ANSWER_a_falling_ramp_is_below_every_line_in_the_reverse_order():
    T = 2000
    r = ER.read([float(3000 - t) for t in range(1, T + 1)])
    e = by_span(r)
    close = 3000.0 - T
    for span, lag in ((9, 4.0), (21, 10.0), (50, 24.5)):
        assert e[span]["value"] == pytest.approx(close + lag, abs=1e-9)
        assert e[span]["side"] == "below" and e[span]["diff"] == pytest.approx(-lag, abs=1e-9)
        assert e[span]["slope"] == "falling" and e[span]["chg_pct"] < 0
    assert r["order"]["text"] == "50 > 21 > 9" and r["order"]["strict"] is True
    assert (r["compression"]["vs_prev"], r["compression"]["vs_back"]) == ("widening", "widening")


def test_every_figure_matches_an_independent_ema_on_a_zigzag():
    closes = [50.0 + 7.0 * math.sin(t / 5.0) + 0.11 * t + (3.0 if t % 17 == 0 else 0.0) for t in range(160)]
    r = ER.read(closes)
    last, k = len(closes) - 1, 5
    own = {s: own_ema(closes, s) for s in (9, 21, 50)}
    for s, e in by_span(r).items():
        assert e["value"] == pytest.approx(own[s][last], rel=1e-12)
        assert e["diff"] == pytest.approx(closes[last] - own[s][last], rel=1e-9, abs=1e-12)
        assert e["pct"] == pytest.approx((closes[last] / own[s][last] - 1) * 100, rel=1e-9, abs=1e-12)
        assert e["chg_pct"] == pytest.approx((own[s][last] / own[s][last - k] - 1) * 100, rel=1e-9, abs=1e-12)
        assert e["side"] == ("above" if closes[last] > own[s][last] else "below")
        assert e["slope"] == ("rising" if own[s][last] > own[s][last - k] else "falling")

    def spread(i):
        v = [own[s][i] for s in (9, 21, 50)]
        return 100 * (max(v) - min(v)) / closes[i]
    c = r["compression"]
    assert c["pct"] == pytest.approx(spread(last), rel=1e-9)
    assert c["prev_pct"] == pytest.approx(spread(last - 1), rel=1e-9)
    assert c["back_pct"] == pytest.approx(spread(last - k), rel=1e-9)
    assert c["vs_prev"] == ("narrowing" if spread(last) < spread(last - 1) else "widening")
    assert c["vs_back"] == ("narrowing" if spread(last) < spread(last - k) else "widening")
    want = sorted((9, 21, 50), key=lambda s: -own[s][last])
    assert r["order"]["spans"] == want and r["order"]["strict"] is True


def test_order_joins_equal_values_with_an_equals_sign_and_is_none_when_one_is_missing():
    assert ER.order_of({9: 3.0, 21: 3.0, 50: 1.0}) == {"text": "9 = 21 > 50", "strict": False, "spans": [9, 21, 50]}
    assert ER.order_of({9: 1.0, 21: 2.0, 50: 2.0})["text"] == "21 = 50 > 9"
    assert ER.order_of({9: 2.0, 21: 1.0, 50: 3.0}) == {"text": "50 > 9 > 21", "strict": True, "spans": [50, 9, 21]}
    assert ER.order_of({9: 2.0, 21: None, 50: 3.0}) is None


def test_NEGATIVE_no_word_comes_from_rounding():
    """Two EMAs that print alike at 2 decimals are still ordered, and a 1e-9 drift is still a direction."""
    assert ER.order_of({9: 10.001, 21: 10.002, 50: 10.003})["text"] == "50 > 21 > 9"
    assert ER._width(1.2340001, 1.2340002) == "narrowing" and ER._width(1.234, 1.234) == "same"
    r = ER.read([100.0] * 119 + [100.0000001])
    assert all(e["side"] == "above" and e["slope"] == "rising" for e in r["emas"])
    assert all(abs(e["pct"]) < 1e-6 for e in r["emas"]), "tiny, and served unrounded"


@pytest.mark.parametrize("n,known,slope_known,comp,prev,back", [
    (8, [], [], False, False, False),
    (9, [9], [], False, False, False),
    (14, [9], [9], False, False, False),             # 9 + 5 bars: the 9 has a slope
    (49, [9, 21], [9, 21], False, False, False),
    (50, [9, 21, 50], [9, 21], True, False, False),  # the 50 exists, with no bar behind it yet
    (51, [9, 21, 50], [9, 21], True, True, False),
    (54, [9, 21, 50], [9, 21], True, True, False),
    (55, [9, 21, 50], [9, 21, 50], True, True, True),
])
def test_NEGATIVE_a_short_history_is_unknown_fact_by_fact(n, known, slope_known, comp, prev, back):
    r = ER.read([100.0 + 0.5 * i for i in range(n)])
    e = by_span(r)
    assert r["state"] == "ok" and r["bars"] == n
    assert [s for s in (9, 21, 50) if e[s]["value"] is not None] == known
    assert [s for s in (9, 21, 50) if e[s]["slope"] != "unknown"] == slope_known
    for s in (9, 21, 50):
        if s not in known:
            assert (e[s]["side"], e[s]["diff"], e[s]["pct"]) == ("unknown", None, None)
        if s not in slope_known:
            assert e[s]["chg_pct"] is None
    assert (r["order"] is not None) == comp and (r["compression"] is not None) == comp
    if comp:
        c = r["compression"]
        assert (c["prev_pct"] is not None) == prev and (c["back_pct"] is not None) == back
        assert (c["vs_prev"] != "unknown") == prev and (c["vs_back"] != "unknown") == back


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), 0.0, -3.0, "12", True])
def test_NEGATIVE_a_bad_close_anywhere_makes_the_whole_read_unknown(bad):
    closes = [100.0] * 60
    closes[20] = bad
    r = ER.read(closes)
    assert r["state"] == "unknown" and r["reason"] == ER.BAD_CLOSE and r["emas"] == [] and r["close"] is None
    assert r["order"] is None and r["compression"] is None and tuple(r) == ER.READ_KEYS


def test_NEGATIVE_no_bars_and_a_given_reason_are_unknown():
    assert ER.read([])["reason"] == ER.NO_BARS and ER.read(None)["state"] == "unknown"
    r = ER.read([100.0] * 80, unknown_reason="a split cliff", basis="weekly")
    assert (r["state"], r["reason"], r["basis_text"], r["bars"]) == ("unknown", "a split cliff", "weekly completed weeks", 80)


# ── from a closed frame: daily and weekly apart ────────────────────────────────────────────────────────────────
LAST = date(2026, 12, 23)
AFTER = datetime(2026, 12, 26, 12, 0, tzinfo=ET).timestamp()


def closed(closes, last=LAST):
    from sepa.short_term import bars as SB
    idx = pd.bdate_range(end=pd.Timestamp(last), periods=len(closes))
    df = pd.DataFrame({"open": closes, "high": [c + 0.5 for c in closes], "low": [c - 0.5 for c in closes],
                       "close": closes, "volume": [1e6] * len(closes)}, index=pd.DatetimeIndex(idx))
    return SB.closed({"frame": df, "cached_at": AFTER}, as_of=last)


def test_daily_and_weekly_are_separate_reads_on_completed_bars_only():
    got = closed([50.0 + 0.25 * i for i in range(480)])
    out = ER.from_closed(got, splits=[])
    d, w = out["daily"], out["weekly"]
    assert d["basis_text"] == "daily completed bars" and d["as_of"] == "2026-12-23" and d["bars"] == 480
    assert w["basis_text"] == "weekly completed weeks" and w["state"] == "ok"
    assert w["as_of"] < "2026-12-23", "the week of the 23rd is still developing: it is not in the weekly read"
    assert w["bars"] < d["bars"] / 4 and w["close"] != d["close"]
    assert d["order"]["text"] == "9 > 21 > 50" and w["order"]["text"] == "9 > 21 > 50"


def test_NEGATIVE_a_split_cliff_an_unadjusted_split_and_no_bars_are_unknown_on_both_frames():
    cliff = closed([100.0 + 0.1 * i for i in range(200)] + [10.0 + 0.01 * i for i in range(20)])
    out = ER.from_closed(cliff, splits=[])
    assert out["daily"]["state"] == out["weekly"]["state"] == "unknown" and "split" in out["daily"]["reason"]
    raw = closed([100.0] * 200 + [50.0] * 20)
    day = pd.bdate_range(end=pd.Timestamp(LAST), periods=220)[200].date().isoformat()
    out = ER.from_closed(raw, splits=[{"execution_date": day, "split_from": 1, "split_to": 2}])
    assert out["daily"]["state"] == "unknown" and "not adjusted" in out["daily"]["reason"]
    none = ER.from_closed({"closed": None, "reason": "no history", "as_of": None})
    assert none["daily"]["reason"] == "no history" and none["weekly"]["state"] == "unknown"
    assert ER.from_closed(closed([100.0] * 220), unknown_reason="stale")["daily"]["reason"] == "stale"


def test_NEGATIVE_no_verdict_word_no_threshold_and_no_write_or_fetch():
    src = inspect.getsource(ER)
    for bad in ("insert_", "update_", "replace_one", "requests", "httpx", "fetch_frame", "send_push", "submit_order"):
        assert bad not in src, bad
    served = json.dumps([ER.read([float(t) for t in range(1, 300)]), ER.read([100.0] * 10), ER.unknown("x")])
    for word in ("bull", "bear", "buy", "sell", "signal", "strong", "weak", "breakout", "squeeze"):
        assert not re.search(word, served, re.I), word
    assert not re.search(r"round\(", src), "figures are served unrounded"
    assert "tiers" not in re.sub(r'""".*?"""', "", src, flags=re.S), "the 50 / 150 tier is a different rule"


# ── many names in one read (the Hot Sectors drilldown) ─────────────────────────────────────────────────────────
NOW = datetime(2026, 12, 23, 18, 0, tzinfo=ET)


def meta(closes, last=LAST, cached_at=AFTER):
    idx = pd.bdate_range(end=pd.Timestamp(last), periods=len(closes))
    df = pd.DataFrame({"open": closes, "high": [c + 0.5 for c in closes], "low": [c - 0.5 for c in closes],
                       "close": closes, "volume": [1e6] * len(closes)}, index=pd.DatetimeIndex(idx))
    return {"frame": df, "cached_at": cached_at}


RISE = [50.0 + 0.25 * i for i in range(300)]


class Boom:
    def __call__(self, *a, **k):
        raise AssertionError("read while the switch is off")


def test_the_switch_ships_on_after_user_approval():
    assert ER.EMA_READS_ON is True


def test_off_reads_nothing(monkeypatch):
    monkeypatch.setattr(ER, "EMA_READS_ON", False)
    assert ER.reads_for(["AAA"], sector="Technology", frames_fn=Boom(), splits_fn=Boom()) == {"state": "off"}


def test_one_bars_read_and_one_splits_read_for_the_names_and_the_sector_etf(monkeypatch):
    monkeypatch.setattr(ER, "EMA_READS_ON", True)
    calls = {"frames": [], "splits": []}

    def frames_fn(syms):
        calls["frames"].append(list(syms))
        return {"AAA": meta(RISE), "XLK": meta(RISE[::-1]), "OLD": meta(RISE, last=date(2026, 12, 22)),
                "OPN": meta(RISE, cached_at=datetime(2026, 12, 23, 11, 0, tzinfo=ET).timestamp())}

    def splits_fn(syms):
        calls["splits"].append(list(syms))
        return {}
    out = ER.reads_for(["aaa", "AAA", " old ", "OPN", "NON", "bad symbol!", ""], sector="Technology", now=NOW,
                       frames_fn=frames_fn, splits_fn=splits_fn)
    assert tuple(out) == ER.MANY_KEYS and out["state"] == "ok" and out["as_of"] == "2026-12-23"
    assert calls["frames"] == [["AAA", "NON", "OLD", "OPN", "XLK"]] and len(calls["splits"]) == 1
    assert (out["asked"], out["read"], out["not_read"], out["etf"], out["split_list_read"]) == (4, 4, [], "XLK", True)
    r = out["reads"]
    assert r["AAA"]["daily"]["order"]["text"] == "9 > 21 > 50" and r["XLK"]["daily"]["order"]["text"] == "50 > 21 > 9"
    assert r["AAA"]["weekly"]["basis_text"] == "weekly completed weeks"
    assert r["NON"]["daily"]["reason"] == ER.NO_SAVED_BARS
    assert r["OLD"]["daily"]["state"] == "unknown" and "expected 2026-12-23" in r["OLD"]["daily"]["reason"]
    assert r["OPN"]["daily"]["reason"] == ER.NOT_CLOSED and r["OPN"]["weekly"]["state"] == "unknown"
    json.dumps(out)


def test_NEGATIVE_the_cap_is_said_and_an_unmapped_sector_has_no_etf(monkeypatch):
    monkeypatch.setattr(ER, "EMA_READS_ON", True)
    names = [f"S{i:03d}" for i in range(ER.EMA_READS_MAX_SYMBOLS + 7)]
    seen = []
    out = ER.reads_for(names, sector="Shipping", now=NOW, frames_fn=lambda s: seen.append(list(s)) or {},
                       splits_fn=lambda s: {})
    assert len(seen[0]) == ER.EMA_READS_MAX_SYMBOLS and out["read"] == ER.EMA_READS_MAX_SYMBOLS
    assert out["asked"] == len(names) and out["not_read"] == names[ER.EMA_READS_MAX_SYMBOLS:]
    assert out["etf"] is None and out["etf_note"] == "no sector ETF mapped"
    assert ER.reads_for(["AAA"], now=NOW, frames_fn=lambda s: {}, splits_fn=lambda s: {})["etf_note"] is None


def test_NEGATIVE_a_failed_bars_store_is_unavailable_and_failed_splits_are_said(monkeypatch):
    monkeypatch.setattr(ER, "EMA_READS_ON", True)

    def boom(_):
        raise RuntimeError("down")
    out = ER.reads_for(["AAA"], now=NOW, frames_fn=boom, splits_fn=lambda s: {})
    assert out["state"] == "unavailable" and out["reads"] == {} and tuple(out) == ER.MANY_KEYS
    out = ER.reads_for(["AAA"], now=NOW, frames_fn=lambda s: {"AAA": meta(RISE)}, splits_fn=boom)
    assert out["state"] == "ok" and out["split_list_read"] is False and out["reads"]["AAA"]["daily"]["state"] == "ok"
    assert ER.reads_for([], now=NOW, frames_fn=boom, splits_fn=boom)["state"] == "unavailable"


def test_the_route_serves_off_when_disabled_never_500s_and_the_hot_sectors_windows_are_untouched(monkeypatch):
    import asyncio
    from rotation import api, heat, tracker
    monkeypatch.setattr(ER, "EMA_READS_ON", False)
    assert json.loads(_run_async(api.rotation_ema_reads(symbols="AAA", sector="")).body) == {"state": "off"}
    monkeypatch.setattr(ER, "EMA_READS_ON", True)

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(ER, "reads_for", boom)
    body = json.loads(_run_async(api.rotation_ema_reads(symbols="AAA", sector="")).body)
    assert body["state"] == "unavailable"
    assert (tracker.WINDOW_DAY, tracker.WINDOW_FAST, tracker.WINDOW_SHORT, tracker.WINDOW_MED) == (1, 5, 21, 63)
    assert heat.HEAT_KEY == "rel_5d"
    for mod in (tracker, heat):
        assert "ema_reads" not in inspect.getsource(mod), "the rotation math does not read the EMA facts"
