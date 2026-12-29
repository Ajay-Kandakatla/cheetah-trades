"""EMA 9 / 21 / 50 overlay — the backend core (`chart_maps/ema_overlay.py`, spec ema-overlay §4 B, 2026-12-28).

What must hold: the overlay lives on its OWN tile key and never inside `curves`; the numbers are the house EMA with the
warm-up masked; a stored tile's 50 is served only when the rebuilt 21 equals the stored 21 and no session is missing;
the only outside read is one find on the minute cache, and nothing is ever fetched or written.
"""
from __future__ import annotations

import copy
import dataclasses
import json
import random
import socket
import sys
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chart_maps import board as B                       # noqa: E402
from chart_maps import ema_last as EL                   # noqa: E402
from chart_maps import ema_overlay as EO                # noqa: E402
from chart_maps import support as S                     # noqa: E402
from chart_maps.gajjala import bars as GB               # noqa: E402
from chart_maps.gajjala.context import history_window   # noqa: E402
from daytrading import data as DD                       # noqa: E402

ET = ZoneInfo("America/New_York")
SESSION = date(2026, 10, 13)
TRIO = ["ema9", "ema21", "ema50"]


class Refused(BaseException):
    """BaseException on purpose: no `except Exception` in the code under test can hide it."""


def _refuse(*a, **k):
    raise Refused("the overlay may not reach the network, a provider or a write")


@pytest.fixture(autouse=True)
def _sealed(monkeypatch):
    """Sockets blocked, every fetching / writing / opening seam of the minute cache refused, memos empty."""
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    for name in ("load_intraday", "load_intraday_range", "_fetch_massive_minute", "_mongo_put_day",
                 "_get_mongo_coll"):
        monkeypatch.setattr(DD, name, _refuse)
    EO._reset_for_tests()
    yield
    EO._reset_for_tests()


# ── helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────
def by_tone(curves):
    return {c["tone"]: c for c in (curves or [])}


def overlay(tile):
    return by_tone(tile.get(EO.KEY))


def dumps(x):
    return json.dumps(x, sort_keys=True)


def frame_of(closes, idx):
    return pd.DataFrame({"open": closes, "high": [c + 1 for c in closes], "low": [c - 1 for c in closes],
                         "close": closes, "volume": 1e6}, index=idx)


def walk(n, seed=1, start=100.0, step=0.8):
    rng = random.Random(seed)
    out, p = [], start
    for _ in range(n):
        p = max(1.0, p + rng.uniform(-step, step))
        out.append(round(p, 4))
    return out


def daily(n, seed=1):
    return frame_of(walk(n, seed), pd.bdate_range("2024-01-01", periods=n))


def full_ema(closes, period):
    vals = pd.Series(closes, dtype=float).ewm(span=period, adjust=False).mean().tolist()
    return [None] * min(period - 1, len(vals)) + vals[period - 1:]


def close_to(got, want):
    assert len(got) == len(want)
    for g, w in zip(got, want):
        assert (g is None) == (w is None)
        if w is not None:
            assert g == pytest.approx(w, rel=5.1e-5)


# ── 1. the math ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_math_by_hand_period_3(monkeypatch):
    monkeypatch.setattr(EO, "SPECS", (("ema3", "3 EMA", 3, "ema"),))
    got = EO.from_closes([2, 4, 6, 8, 10], 0, 5, label="3 EMA", tones=("ema3",))
    assert got == [{"tone": "ema3", "label": "3 EMA", "values": [None, None, 4.5, 6.25, 8.125], "last": 8.125}]


@pytest.mark.parametrize("tone,p", [("ema9", 9), ("ema21", 21), ("ema50", 50)])
def test_math_closed_form_on_1_to_120(tone, p):
    vals = EO.from_closes(range(1, 121), 0, 120, tones=(tone,))[0]["values"]
    r = (p - 1) / (p + 1)
    want = [None if t < p else t - (p - 1) / 2 * (1 - r ** (t - 1)) for t in range(1, 121)]
    close_to(vals, want)


def test_from_closes_equals_the_gajjala_masked_ema():
    closes = pd.Series(walk(150))
    for tone, _l, p in GB.EMA_TONES:
        close_to(EO.from_closes(closes, 0, 150, tones=(tone,))[0]["values"], GB._masked_ema(closes, p))


def test_from_closes_reads_ALL_closes_then_cuts_and_uses_the_label():
    closes = walk(100)
    c = EO.from_closes(closes, 80, 100, label="hourly 50 EMA")[0]
    assert c["label"] == "hourly 50 EMA" and c["tone"] == "ema50"
    close_to(c["values"], full_ema(closes, 50)[80:100])


def test_no_lookahead_a_later_close_never_moves_an_earlier_value():
    closes = walk(90)
    a = EO.from_closes(closes, 0, 70)[0]["values"]
    b = EO.from_closes(closes[:70] + [9999.0] * 20, 0, 70)[0]["values"]
    assert a == b


@pytest.mark.parametrize("n,drawn", [(49, 0), (50, 1), (51, 2)])
def test_NEGATIVE_short_history_is_a_gap_never_a_guess(n, drawn):
    got = EO.from_closes(walk(n), 0, n)
    assert sum(v is not None for c in got for v in c["values"]) == drawn
    assert bool(got) is bool(drawn)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), None, "x"])
def test_NEGATIVE_a_close_that_is_not_a_number_draws_nothing(bad):
    closes = walk(80)
    closes[40] = bad
    assert EO.from_closes(closes, 0, 80) == []


def test_NEGATIVE_from_closes_empty_or_an_all_warm_up_slice():
    assert EO.from_closes([], 0, 0) == []
    assert EO.from_closes(walk(60), 0, 40) == []


# ── 2. attach: a full frame ──────────────────────────────────────────────────────────────────────────────────────
def test_attach_board_tile_only_the_missing_tones_on_the_full_frame():
    df = daily(300)
    tile = {"symbol": "ZZZZ", "bars": B._frame_to_bars(df.tail(60))}
    B._ma_curves(tile, df)
    curves, before = tile["curves"], dumps(tile["curves"])
    EO.attach(tile, df)
    assert tile["curves"] is curves and dumps(tile["curves"]) == before
    assert [c["tone"] for c in tile[EO.KEY]] == ["ema21", "ema50"]
    assert [c["label"] for c in tile[EO.KEY]] == ["21 EMA", "50 EMA"]
    for tone, p in (("ema21", 21), ("ema50", 50)):
        close_to(overlay(tile)[tone]["values"], full_ema(df["close"].tolist(), p)[-60:])
    tail_only = full_ema(df["close"].tolist()[-60:], 50)[-1]
    assert overlay(tile)["ema50"]["values"][-1] != pytest.approx(tail_only, rel=5.1e-5)


def test_attach_a_tile_with_no_curves_gets_all_three_and_still_has_no_curves_key():
    df = daily(120)
    tile = {"symbol": "ZZZZ", "bars": B._frame_to_bars(df)}
    EO.attach(tile, df)
    assert [c["tone"] for c in tile[EO.KEY]] == TRIO
    assert "curves" not in tile


def test_attach_nothing_missing_draws_no_duplicate():
    df = daily(120)
    tile = {"symbol": "ZZZZ", "bars": B._frame_to_bars(df),
            "curves": [{"tone": t, "label": t, "values": [1.0] * 120} for t in TRIO]}
    EO.attach(tile, df)
    assert EO.KEY not in tile and EO.CONTEXT_KEY not in tile


def test_attach_twice_changes_nothing():
    df = daily(120)
    tile = {"symbol": "SPY", "bars": B._frame_to_bars(df)}
    EO.attach(tile, df)
    first, snap = tile[EO.KEY], dumps(tile)
    EO.attach(tile, daily(120, seed=9))
    assert tile[EO.KEY] is first and dumps(tile) == snap


def test_attach_a_live_bar_the_frame_lacks_is_a_gap():
    df = daily(120)
    tile = {"symbol": "ZZZZ", "bars": B._frame_to_bars(df) + [{"t": "2099-01-05", "c": 1.0}]}
    EO.attach(tile, df)
    for c in tile[EO.KEY]:
        assert c["values"][-1] is None and c["values"][-2] is not None


@pytest.mark.parametrize("n,tones", [(8, None), (9, ["ema9"]), (30, ["ema9", "ema21"]), (49, ["ema9", "ema21"]),
                                     (50, TRIO)])
def test_NEGATIVE_attach_a_short_frame_omits_the_line(n, tones):
    df = daily(n)
    tile = {"symbol": "ZZZZ", "bars": B._frame_to_bars(df)}
    EO.attach(tile, df)
    assert ([c["tone"] for c in tile[EO.KEY]] if EO.KEY in tile else None) == tones
    assert (EO.CONTEXT_KEY in tile) is (EO.KEY in tile)


@pytest.mark.parametrize("tile,df", [({}, "ok"), ({"bars": []}, "ok"), ({"bars": [{"t": "2024-01-01"}]}, None),
                                     ({"bars": [{"t": "2024-01-01"}]}, "junk"), (None, "ok")])
def test_NEGATIVE_attach_never_raises(tile, df):
    before = copy.deepcopy(tile)
    EO.attach(tile, {"ok": daily(80), "junk": object(), None: None}[df])
    assert tile == before


def _five_min(n=120):
    return frame_of(walk(n), pd.date_range("2026-09-22 13:30", periods=n, freq="5min", tz="UTC"))


def test_intraday_stamps_join_and_the_date_only_default_draws_nothing():
    df = _five_min()
    good = {"symbol": "ZZZZ", "bars": S._frame_bars(df.tail(40))}
    EO.attach(good, df, stamp=S._intraday_stamp)
    assert [c["tone"] for c in good[EO.KEY]] == TRIO
    assert all(v is not None for c in good[EO.KEY] for v in c["values"])
    bad = {"symbol": "ZZZZ", "bars": S._frame_bars(df.tail(40))}
    EO.attach(bad, df)
    assert EO.KEY not in bad


@pytest.mark.parametrize("kind", ["daily", "weekly", "5m"])
def test_support_tiles_curves_are_byte_identical_and_the_overlay_is_in_that_frames_own_bars(kind, monkeypatch):
    if kind == "5m":
        df, intraday = _five_min(), True
        bars = S._frame_bars(df.tail(40))
    else:
        d = daily(700)
        df = d if kind == "daily" else d.resample("W-FRI").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        intraday, bars = False, B._frame_to_bars(df.tail(40))
    tile = {"symbol": "ZZZZ", "bars": bars}
    S._attach_ma(tile, df, intraday=intraday)
    with monkeypatch.context() as m:
        m.setattr(S.EO, "attach", lambda *a, **k: None)
        plain = {"symbol": "ZZZZ", "bars": bars}
        S._attach_ma(plain, df, intraday=intraday)
    assert dumps(tile["curves"]) == dumps(plain["curves"])
    assert {k: v for k, v in tile.items() if k not in (EO.KEY, EO.CONTEXT_KEY)} == plain
    close_to(overlay(tile)["ema50"]["values"], full_ema(df["close"].tolist(), 50)[-40:])


def test_NEGATIVE_support_an_overlay_fault_keeps_the_averages(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(S.EO, "attach", boom)
    df = daily(300)
    tile = {"symbol": "ZZZZ", "bars": B._frame_to_bars(df.tail(60))}
    S._attach_ma(tile, df, intraday=False)
    assert set(by_tone(tile["curves"])) == {"ema9", "sma20", "sma200"} and EO.KEY not in tile


def test_board_attach_bars_serves_the_overlay_beside_unchanged_curves(monkeypatch):
    from sepa import prices
    df = daily(300)
    monkeypatch.setattr(prices, "load_prices", lambda s, *a, **k: df)
    monkeypatch.setattr(prices, "with_today_bar", lambda d, s, **k: (d, None), raising=False)
    monkeypatch.setattr(prices, "bulk_snapshot", lambda syms: {}, raising=False)
    extra = (("sma50", "50 SMA", 50, "sma"),)
    tiles = [{"symbol": "SPY"}, {"symbol": "ZZZZ", "_bars": {"extra_ma": extra}}]
    B._attach_bars(tiles, days=120)
    with monkeypatch.context() as m:
        m.setattr(B.EO, "attach", lambda *a, **k: None)
        plain = [{"symbol": "SPY"}, {"symbol": "ZZZZ", "_bars": {"extra_ma": extra}}]
        B._attach_bars(plain, days=120)
    for t, p in zip(tiles, plain):
        assert dumps(t["curves"]) == dumps(p["curves"]) and EO.KEY not in p
        assert set(t) - set(p) == {EO.KEY, EO.CONTEXT_KEY}
        assert [c["tone"] for c in t[EO.KEY]] == ["ema21", "ema50"]
        close_to(overlay(t)["ema50"]["values"], full_ema(df["close"].tolist(), 50)[-120:])
    assert "sma50" in by_tone(tiles[1]["curves"])               # Golden Cross keeps its own 50 SMA
    assert [t[EO.CONTEXT_KEY] for t in tiles] == ["index", None]


@pytest.mark.parametrize("kind", ["amd", "keltner"])
def test_turning_bullish_tiles_serve_the_overlay_beside_unchanged_curves(kind, monkeypatch):
    from sepa import prices, scanner
    from supply_demand import turning_bullish as TB
    df = daily(300)
    row = {"symbol": "ZZZZ", "last_close": 100.0,
           kind: {"base_lo": 95.0, "base_hi": 110.0, "grade": "raided"}}

    def bars_for(sym, days=130, frame_out=None, **k):
        if frame_out is not None:
            frame_out.append(df)
        return B._frame_to_bars(df.tail(60))
    monkeypatch.setattr(TB, "board", lambda k, limit=120, db=None, grades=None: {
        "kind": k, "rows": [copy.deepcopy(row)], "n": 1, "n_all": 1, "capped": False, "n_scanned": 1, "n_rows": 1,
        "counts": {}, "built_at": None, "params": {}, "grades": ["raided"], "grades_all": ["raided"],
        "grade_counts": {"raided": 1}})
    monkeypatch.setattr(B, "_bulk_snaps", lambda syms: {})
    monkeypatch.setattr(scanner, "load_latest", lambda *a, **k: {"all_results": []})
    monkeypatch.setattr(prices, "load_prices", lambda s, *a, **k: df)
    monkeypatch.setattr(B, "bars_for", bars_for)
    monkeypatch.setattr(B, "_attach_bars", lambda tiles, days, **k: None)
    monkeypatch.setattr(B, "attach_explosive", lambda tiles: 0)
    monkeypatch.setattr(B, "attach_velocity", lambda tiles, **k: 0)
    monkeypatch.setattr(B, "_velocity_decor", lambda tiles: None)
    got = B.turning_bullish_tiles(kind, limit=5)["tiles"][0]
    with monkeypatch.context() as m:
        m.setattr(B.EO, "attach", lambda *a, **k: None)
        plain = B.turning_bullish_tiles(kind, limit=5)["tiles"][0]
    assert dumps(got["curves"]) == dumps(plain["curves"]) and EO.KEY not in plain
    assert [c["tone"] for c in got[EO.KEY]] == ["ema21", "ema50"]
    close_to(overlay(got)["ema50"]["values"], full_ema(df["close"].tolist(), 50)[-60:])


def test_the_engines_own_shapes_are_unchanged():
    assert B.MA_SPECS == (("ema9", "9 EMA", 9, "ema"), ("sma20", "20 SMA", 20, "sma"),
                          ("sma200", "200 SMA", 200, "sma"))
    assert [t for t, _l, _p in GB.EMA_TONES] == ["ema9", "ema21"]
    assert not [f.name for f in dataclasses.fields(GB.Frame) if "50" in f.name]
    fr, _raw = engine(walk_days(1))
    payload = GB.tile_payload(fr, "5m")
    assert set(payload) == {"bars", "curves", "vol_avg"}
    assert [c["tone"] for c in payload["curves"]] == ["ema9", "ema21"]
    assert [p for _t, _l, p, _k in EO.SPECS] == [9, 21, 50]


# ── 3. which tiles are an index or a sector fund ─────────────────────────────────────────────────────────────────
def test_context_of_known_names():
    assert [EO.context_of(s) for s in ("SPY", "QQQ", "IWM", " spy ")] == ["index"] * 4
    assert [EO.context_of(s) for s in ("XLK", "SMH", "SOXX")] == ["sector"] * 3


@pytest.mark.parametrize("sym", ["AAPL", "TQQQ", "TLT", "", None])
def test_NEGATIVE_context_of_anything_else(sym):
    assert EO.context_of(sym) is None


def test_context_of_is_the_four_lists_by_name(monkeypatch):
    from chart_maps.luk import constants as LC
    from rotation import tracker as RT
    from supply_demand import index_zones as IZ
    from supply_demand import sectors as SEC
    index = set(IZ.INDEXES) | set(LC.LUK_INDEX_SYMBOLS)
    sector = set(RT.SECTOR_ETF.values()) | {s["etf"] for s in SEC.SECTORS if s.get("etf")}
    assert all(EO.context_of(s) == "index" for s in index)
    assert all(EO.context_of(s) == "sector" for s in sector - index)
    assert EO._rosters() == (index, sector)
    for mod, name, value, sym, want in (
            (IZ, "INDEXES", ("QA1",), "QA1", "index"), (LC, "LUK_INDEX_SYMBOLS", ("QA2",), "QA2", "index"),
            (RT, "SECTOR_ETF", {"x": "QA3"}, "QA3", "sector"),
            (SEC, "SECTORS", [{"id": "a", "etf": "QA4"}, {"id": "b", "etf": ""}], "QA4", "sector")):
        EO._reset_for_tests()
        assert EO.context_of(sym) is None
        with monkeypatch.context() as m:
            m.setattr(mod, name, value)
            EO._reset_for_tests()
            assert EO.context_of(sym) == want


def test_no_ticker_is_typed_in_the_module():
    import re
    src = Path(EO.__file__).read_text()
    index, sector = EO._rosters()
    typed = set(re.findall(r"""["']([A-Z]{1,5})["']""", src))
    assert not typed & (index | sector | {"TLT", "UUP", "GLD", "DIA", "AAPL"})


def test_NEGATIVE_a_list_that_fails_to_import_is_empty_and_retried(monkeypatch):
    with monkeypatch.context() as m:
        m.setitem(sys.modules, "rotation.tracker", None)
        assert EO.context_of("XLK") is None and EO.context_of("SPY") == "index"
    assert EO.context_of("XLK") == "sector"


# ── 4. attach_minutes: a stored tile of today's bars ─────────────────────────────────────────────────────────────
def raw_day(d, seed, base, *, minutes=None, start=(4, 0), end=(20, 0)):
    """One session of 1-minute bars in the cache's own shape (naive UTC index + `session`). `minutes` = only this many
    evenly spread minutes, a thin name."""
    t0 = pd.Timestamp(datetime(d.year, d.month, d.day, *start), tz=ET)
    t1 = pd.Timestamp(datetime(d.year, d.month, d.day, *end), tz=ET)
    idx = pd.date_range(t0, t1, freq="1min", inclusive="left")
    if minutes:
        idx = idx[::max(1, len(idx) // minutes)][:minutes]
    rng, p, rows = random.Random(seed), base, []
    for ts in idx:
        o = p
        p = max(1.0, p + rng.uniform(-0.03, 0.03))
        m = ts.hour * 60 + ts.minute
        rows.append({"open": o, "high": max(o, p) + 0.01, "low": min(o, p) - 0.01, "close": p, "volume": 100.0,
                     "session": "premarket" if m < 570 else "rth" if m < 960 else "afterhours"})
    return pd.DataFrame(rows, index=idx.tz_convert("UTC").tz_localize(None))


def walk_days(prior, *, gap=3.0, minutes=None):
    """{iso: raw day} for `prior` sessions before SESSION plus SESSION, each opening `gap` dollars higher."""
    days = history_window(SESSION, prior) + [SESSION]
    return {str(d): raw_day(d, i, 20.0 + i * gap, minutes=minutes) for i, d in enumerate(days)}


NOW = datetime(2026, 10, 13, 15, 1, tzinfo=ET)


def engine(days, *, now=NOW):
    """The engine's own frames over those days (`gajjala.bars.build_frames`), 1m / 5m / 15m."""
    prior = [df for iso, df in days.items() if iso != str(SESSION)]
    fr = GB.build_frames("AAA", SESSION, now, pd.concat(prior) if prior else None, days[str(SESSION)],
                         rules=tuple((tf, GB.RULE_OF[tf]) for tf in ("1m", "5m", "15m")))
    return fr, days


def stored(fr, tf="5m", sym="AAA", **kw):
    return {"symbol": sym, **GB.tile_payload(fr, tf, **kw)}


class Reader:
    """A `read_minutes`-shaped double over held days."""

    def __init__(self, days, drop=(), syms=("AAA",)):
        self.calls, self.syms = [], syms
        self.days = {k: v for k, v in days.items() if k != str(SESSION) and k not in drop}

    def __call__(self, symbols, days):
        self.calls.append((list(symbols), list(days)))
        return {(s, d): self.days[d] for s in symbols if s in self.syms for d in days if d in self.days}


def want_50(fr, tf):
    f = fr.frame(tf)
    return full_ema(f.c, 50)[f.today.start:f.today.stop]


@pytest.mark.parametrize("tf", ["5m", "15m", "1m"])
@pytest.mark.parametrize("prior", [1, 3])
def test_minutes_50_equals_the_engine_frames_own_ema(tf, prior):
    fr, days = engine(walk_days(prior))
    tile, rd = stored(fr, tf), Reader(days)
    before = dumps(tile)
    assert EO.attach_minutes([(tile, tf)], prior_sessions=prior, reader=rd) == 1
    assert [c["tone"] for c in tile[EO.KEY]] == ["ema50"] and tile[EO.KEY][0]["label"] == "50 EMA"
    close_to(tile[EO.KEY][0]["values"], want_50(fr, tf))
    assert len(tile[EO.KEY][0]["values"]) == len(tile["bars"])
    assert dumps({k: v for k, v in tile.items() if k != EO.KEY}) == before
    assert rd.calls == [(["AAA"], [str(d) for d in history_window(SESSION, prior)])]


def test_minutes_the_surfaces_own_label():
    fr, days = engine(walk_days(1))
    tile = stored(fr)
    EO.attach_minutes([(tile, "5m")], prior_sessions=1, reader=Reader(days), labels={"ema50": "5-min 50 EMA"})
    assert tile[EO.KEY][0]["label"] == "5-min 50 EMA"


def test_minutes_one_reader_call_for_many_symbols_then_the_memo():
    fr, days = engine(walk_days(2))
    syms = ("AAA", "BBB", "CCC")
    rd = Reader(days, syms=syms)
    pairs = [(stored(fr, tf, s), tf) for s in syms for tf in ("5m", "15m")]
    assert EO.attach_minutes(pairs, prior_sessions=2, reader=rd) == 6
    assert len(rd.calls) == 1 and rd.calls[0][0] == list(syms)
    again = [(stored(fr, tf, s), tf) for s in syms for tf in ("5m", "15m")]
    assert EO.attach_minutes(again, prior_sessions=2, reader=rd) == 6
    assert len(rd.calls) == 1
    assert [t[EO.KEY] for t, _ in again] == [t[EO.KEY] for t, _ in pairs]


def test_minutes_the_memo_is_bounded(monkeypatch):
    monkeypatch.setattr(EO, "MEMO_MAX", 2)
    fr, days = engine(walk_days(1))
    syms = ("AAA", "BBB", "CCC")
    assert EO.attach_minutes([(stored(fr, "5m", s), "5m") for s in syms], prior_sessions=1,
                             reader=Reader(days, syms=syms)) == 3
    assert len(EO._MEMO) == 2


def test_minutes_no_prior_session_needs_no_reader():
    fr, _days = engine(walk_days(0))
    tile = stored(fr)
    assert EO.attach_minutes([(tile, "5m")], prior_sessions=0, reader=None) == 1
    vals = tile[EO.KEY][0]["values"]
    assert vals[:49] == [None] * 49 and vals[49] is not None
    close_to(vals, want_50(fr, "5m"))


def test_NEGATIVE_minutes_no_reader_while_prior_sessions_are_needed():
    fr, _days = engine(walk_days(1))
    tile = stored(fr)
    assert EO.attach_minutes([(tile, "5m")], prior_sessions=1, reader=None) == 0 and EO.KEY not in tile


def _no(tile, days, prior, *, drop=(), tf="5m"):
    before = dumps(tile)
    rd = Reader(days, drop=drop)
    assert EO.attach_minutes([(tile, tf)], prior_sessions=prior, reader=rd) == 0
    assert dumps(tile) == before
    return rd


@pytest.mark.parametrize("missing", [1, 2, 3, 4, 5])
def test_NEGATIVE_integrity_the_newest_or_a_middle_day_missing_draws_nothing(missing):
    """`missing` counts back from the newest of six prior sessions."""
    fr, days = engine(walk_days(6))
    iso = str(history_window(SESSION, 6)[-missing])
    _no(stored(fr), days, 6, drop=(iso,))
    assert not EO._MEMO                                         # a hole is never remembered
    tile = stored(fr)
    assert EO.attach_minutes([(tile, "5m")], prior_sessions=6, reader=Reader(days)) == 1


def test_NEGATIVE_integrity_an_empty_day_and_no_day_at_all():
    fr, days = engine(walk_days(3))
    held = {**days, str(history_window(SESSION, 3)[1]): days[str(SESSION)].iloc[0:0]}
    _no(stored(fr), held, 3)
    _no(stored(fr), days, 3, drop=tuple(days))


def test_integrity_only_the_oldest_missing_is_a_new_listing():
    fr, days = engine(walk_days(6))
    win = [str(d) for d in history_window(SESSION, 6)]
    tile = stored(fr)
    assert EO.attach_minutes([(tile, "5m")], prior_sessions=6, reader=Reader(days, drop=win[:2])) == 1
    close_to(tile[EO.KEY][0]["values"], want_50(fr, "5m"))


@pytest.mark.parametrize("shift,drawn", [(0.03, False), (-0.03, False), (0.01, True), (-0.01, True)])
def test_integrity_the_stored_21_is_the_proof(shift, drawn):
    fr, days = engine(walk_days(1))
    tile = stored(fr)
    c = by_tone(tile["curves"])["ema21"]
    c["values"] = [None if v is None else v * (1 + shift / 100) for v in c["values"]]
    EO.attach_minutes([(tile, "5m")], prior_sessions=1, reader=Reader(days))
    assert (EO.KEY in tile) is drawn


def test_NEGATIVE_integrity_one_wrong_bar_is_enough():
    fr, days = engine(walk_days(1))
    tile = stored(fr)
    by_tone(tile["curves"])["ema21"]["values"][30] *= 1.001
    _no(tile, days, 1)


def test_NEGATIVE_integrity_no_stored_21():
    fr, days = engine(walk_days(1))
    gone = stored(fr)
    gone["curves"] = [c for c in gone["curves"] if c["tone"] != "ema21"]
    assert _no(gone, days, 1).calls == []
    empty = stored(fr)
    by_tone(empty["curves"])["ema21"]["values"] = [None] * len(empty["bars"])
    _no(empty, days, 1)
    short = stored(fr)
    by_tone(short["curves"])["ema21"]["values"].pop()
    _no(short, days, 1)


def test_NEGATIVE_integrity_a_wrong_prior_session_count_on_a_gapped_series():
    fr, days = engine(walk_days(1))
    tile = stored(fr)
    before = dumps(tile)
    assert EO.attach_minutes([(tile, "5m")], prior_sessions=0, reader=None) == 0        # built with one, told none
    assert dumps(tile) == before
    thin, tdays = engine(walk_days(3, minutes=12))                                      # built with three, told one
    assert len(thin.f5.today) >= 5
    _no(stored(thin), tdays, 1)


def test_NEGATIVE_integrity_a_tile_cut_in_mid_session():
    fr, days = engine(walk_days(1))
    _no(stored(fr, "1m", max_bars=120), days, 1, tf="1m")


def test_NEGATIVE_minutes_under_50_closes_in_total():
    fr, days = engine(walk_days(1, minutes=20))
    assert 21 <= len(fr.f5) < 50
    tile = stored(fr)
    assert any(v is not None for v in by_tone(tile["curves"])["ema21"]["values"])
    _no(tile, days, 1)


@pytest.mark.parametrize("how", ["raises", "none"])
def test_NEGATIVE_minutes_a_dead_reader_leaves_every_tile_and_is_asked_once(how):
    fr, _days = engine(walk_days(1))
    calls = []

    def rd(symbols, days):
        calls.append(symbols)
        if how == "raises":
            raise RuntimeError("store down")
        return None
    pairs = [(stored(fr, tf, s), tf) for s in ("AAA", "BBB") for tf in ("5m", "15m")]
    before = dumps([t for t, _ in pairs])
    assert EO.attach_minutes(pairs, prior_sessions=1, reader=rd) == 0
    assert dumps([t for t, _ in pairs]) == before and len(calls) == 1


@pytest.mark.parametrize("bad", [None, {}, {"symbol": "AAA", "bars": []}, {"symbol": "AAA", "bars": [{"t": "x"}],
                                 "curves": [{"tone": "ema21", "values": [1.0]}]}])
def test_NEGATIVE_minutes_one_bad_tile_never_costs_the_next(bad):
    fr, days = engine(walk_days(1))
    good = stored(fr)
    assert EO.attach_minutes([(bad, "5m"), (stored(fr), "2h"), (good, "5m")], prior_sessions=1,
                             reader=Reader(days)) == 1
    assert EO.KEY in good


# ── 5. the one real reader ───────────────────────────────────────────────────────────────────────────────────────
class Coll:
    """`find` answers; every other attribute (a write, a second kind of read) refuses."""

    def __init__(self, docs):
        self.docs, self.finds = docs, []

    def find(self, query, projection=None):
        self.finds.append(query)
        return [d for d in self.docs if d["symbol"] in query["symbol"]["$in"] and d["date"] in query["date"]["$in"]]

    def __getattr__(self, name):
        raise Refused(f"unexpected collection call: {name}")


def docs_of(days, sym):
    return [{"symbol": sym, "date": iso,
             "bars": [{**r, "ts_utc": r["ts_utc"].isoformat()}
                      for r in df.rename_axis("ts_utc").reset_index().to_dict(orient="records")]}
            for iso, df in days.items() if iso != str(SESSION)]


def test_read_minutes_one_find_and_a_class_share_in_massives_spelling(monkeypatch):
    fr, days = engine(walk_days(2))
    coll = Coll(docs_of(days, "MOG.A") + docs_of(days, "AAA"))
    monkeypatch.setattr(DD, "_get_mongo_coll", lambda: coll)
    tiles = [stored(fr, "5m", s) for s in ("MOG-A", "AAA")]
    assert EO.attach_minutes([(t, "5m") for t in tiles], prior_sessions=2, reader=EO.read_minutes) == 2
    assert len(coll.finds) == 1 and coll.finds[0]["symbol"]["$in"] == ["AAA", "MOG.A"]
    for t in tiles:
        close_to(t[EO.KEY][0]["values"], want_50(fr, "5m"))


def test_NEGATIVE_read_minutes_store_down_empty_day_and_junk(monkeypatch):
    monkeypatch.setattr(DD, "_get_mongo_coll", lambda: None)
    assert EO.read_minutes(["AAA"], ["2026-10-12"]) is None
    coll = Coll([{"symbol": "AAA", "date": "2026-10-12", "bars": []},
                 {"symbol": "AAA", "date": "2026-10-09", "bars": [{"close": 1.0}]},
                 {"symbol": "AAA", "date": "2026-10-08", "bars": [{"ts_utc": "junk", "close": 1.0}]}])
    monkeypatch.setattr(DD, "_get_mongo_coll", lambda: coll)
    assert EO.read_minutes(["AAA"], ["2026-10-08", "2026-10-09", "2026-10-12"]) == {}


def test_NEGATIVE_read_minutes_asked_for_nothing_opens_nothing():
    assert EO.read_minutes([], ["2026-10-12"]) == {} and EO.read_minutes(["AAA"], []) == {}


def test_NEGATIVE_the_module_names_no_fetch_and_no_write():
    src = Path(EO.__file__).read_text()
    for word in ("load_intraday", "_fetch_massive_minute", "_mongo_put_day", "update_one", "insert", "replace_one",
                 "delete", "bulk_write", "requests"):
        assert word not in src, word


# ── 6. the size of what is served ────────────────────────────────────────────────────────────────────────────────
def test_size_and_rounding():
    closes = walk(1309, start=100.0, step=0.3)
    c = EO.from_closes(closes, 49, 1309)[0]
    vals = c["values"]
    assert len(vals) == 1260 and None not in vals
    assert len(json.dumps(vals, separators=(",", ":"))) / 1260 <= 8
    close_to(vals, full_ema(closes, 50)[49:])


@pytest.mark.parametrize("v", [0.51234567, 1.00005, 9.87654321, 99.99951, 676.18765, 1234.5678, 98765.4321])
def test_every_served_value_is_within_five_thousandths_of_a_percent(v):
    assert abs(EO._served(v) / v - 1) <= 0.00005


def test_served_rounding_keeps_two_decimals_over_a_thousand_and_refuses_junk():
    assert EO._served(1234.5678) == 1234.57 and EO._served(98765.4321) == 98765.43
    assert EO._served(0.51234567) == 0.51235 and EO._served(0) == 0
    assert EO._served(None) is None and EO._served(float("nan")) is None and EO._served(float("inf")) is None


# ── 7. the number to print: `last`, one rounding of the full-precision average ───────────────────────────────────
def cents(v):
    """A price as the page prints it at $1 and over (`pxText`, JS toFixed(2)): the exact binary value, halves up."""
    return str(Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def by_loop(closes, period):
    """The EMA by its own recurrence, seeded on the first close. Nothing shared with the code under test."""
    a, v = 2 / (period + 1), closes[0]
    for c in closes[1:]:
        v = a * c + (1 - a) * v
    return v


def test_the_cent_that_used_to_differ_prints_the_same_on_chip_and_column():
    """An average of 30.7154: the drawn value is 30.715, and printing THAT gave 30.71 beside the column's 30.72."""
    closes = [30.7154] * 120
    pair = EL.last_pair(closes)                                     # what the Antonacci columns and `ema_read` serve
    df = frame_of(closes, pd.bdate_range("2033-01-03", periods=120))
    tile = {"symbol": "SYN", "bars": B._frame_to_bars(df.tail(60))}
    EO.attach(tile, df)
    for c in (*tile[EO.KEY][:2], *EO.from_closes(closes, 60, 120, tones=("ema9", "ema21"))):
        assert cents(c["values"][-1]) == "30.71", "the drawn value alone still reads a cent low"
        assert c["last"] == pair[c["tone"]] == 30.7154
        assert cents(c["last"]) == cents(pair[c["tone"]]) == "30.72"


def test_over_many_made_up_series_every_printed_number_agrees():
    drawn_off = number_off = 0
    for seed in range(120):
        closes = walk(130, seed=seed, start=12.0 + seed / 2, step=0.4)
        pair = EL.last_pair(closes)
        for c in EO.from_closes(closes, 60, 130, tones=TRIO):
            p = int(c["tone"][3:])
            assert c["last"] == round(by_loop(closes, p), 6)
            column = pair.get(c["tone"], c["last"])
            drawn_off += cents(c["values"][-1]) != cents(column)
            number_off += cents(c["last"]) != cents(column)
    assert drawn_off > 0 and number_off == 0


def test_one_module_owns_the_rounding_of_a_number():
    v = 30.715393123456
    assert EL.READ_DECIMALS == 6 and EL.number(v) == 30.715393
    assert EO.SIG_DIGITS == 5 and EO._served(v) == 30.715           # the drawn values keep their size
    closes = walk(90, start=31.0)
    assert [EL.last_pair(closes)[t] for t in ("ema9", "ema21")] == [
        GB._masked_ema(pd.Series(closes), p)[-1] for p in (9, 21)]  # a stored 9 / 21 reads the same
    src = Path(EO.__file__).read_text()
    assert src.count("last_number(") == 1 and src.count("round(") == 1


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), "x"])
def test_NEGATIVE_no_number_is_none_never_a_guess(bad):
    assert EL.number(bad) is None and EL.last_number([bad]) is None and EL.last_number([]) is None
    assert EL.last_number([None, 1.23456789, bad]) == 1.234568


def test_last_names_the_bar_the_line_ends_on():
    """A live bar the frame lacks: the line ends one bar earlier, and so does the number."""
    df = daily(120)
    tile = {"symbol": "ZZZZ", "bars": B._frame_to_bars(df) + [{"t": "2099-01-05", "c": 1.0}]}
    EO.attach(tile, df)
    for c, p in zip(tile[EO.KEY], (9, 21, 50)):
        assert c["values"][-1] is None and c["last"] == round(by_loop(df["close"].tolist(), p), 6)
    # a window that ends before the last close prints the window's own last value
    closes = walk(100)
    assert EO.from_closes(closes, 40, 80)[0]["last"] == round(by_loop(closes[:80], 50), 6)


def test_NEGATIVE_last_is_the_frames_own_never_another_frames():
    fr, days = engine(walk_days(1))
    tiles = {tf: stored(fr, tf) for tf in ("5m", "15m")}
    EO.attach_minutes([(t, tf) for tf, t in tiles.items()], prior_sessions=1, reader=Reader(days))
    got = {tf: t[EO.KEY][0]["last"] for tf, t in tiles.items()}
    for tf in tiles:                                                # 1e-4: a stored tile's bars hold closes at 4 decimals
        assert got[tf] == pytest.approx(by_loop(fr.frame(tf).c, 50), abs=1e-4)
    assert abs(got["5m"] - got["15m"]) > 0.01


def test_last_costs_a_few_bytes_a_line():
    df = daily(200)
    tile = {"symbol": "ZZZZ", "bars": B._frame_to_bars(df.tail(130))}
    EO.attach(tile, df)
    size = lambda x: len(json.dumps(x, separators=(",", ":")))      # noqa: E731
    bare = [{k: v for k, v in c.items() if k != "last"} for c in tile[EO.KEY]]
    assert len(bare) == 3 and 0 < size(tile[EO.KEY]) - size(bare) <= 3 * 20
