"""📍 Pullback lines under "now" — the engine wrapper (spec pblines rev 5 §3.1, §4.1 be-engine, 2026-12-02).

Ajay 2026-12-02 ~11:35 ET, verbatim: "Can you add a new logic to add good potential entry lines on these watch lists..
Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please"

Hermetic: every world is real 1-minute bars through the REAL `bars.build_frames` — the 👀 Watch rules
(`rules=C.FRAMES`: 1m / 5m / 15m) or the 🚩 GG5 default rules (5m / 15m) — and the real engines
(`ict.structure`, `daytrading.amd_sessions`, `ledger`, `tab._px`). Positives first, then every NEGATIVE of §4.1.
"""
from __future__ import annotations

import ast
import copy
import json
import logging
import math
import os
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.gajjala import bars as B
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import gg_entry as GE
from chart_maps.gajjala_watch import pb_lines as PBL
from daytrading import amd_sessions as AMD
from ict import structure as ST

ET = ZoneInfo("America/New_York")
D = date(2026, 12, 1)
BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
SRC_PATH = BACKEND / "chart_maps" / "gajjala_watch" / "pb_lines.py"
SRC = SRC_PATH.read_text()
CLINET = Path("/Users/ajay/clinet-test")


# ── worlds ────────────────────────────────────────────────────────────────────────────────────────────────────────
def mins(spec, day=D):
    """1-minute bars [(hh, mm, o, h, l, c)] (ET bar START) → the loader's frame: UTC-naive index, OHLCV + session."""
    idx = [pd.Timestamp(datetime(day.year, day.month, day.day, hh, mm), tz=ET) for hh, mm, *_ in spec]
    rows = [{"open": o, "high": h, "low": lo, "close": c, "volume": 5000.0,
             "session": "premarket" if hh * 60 + mm < 570 else "rth"} for hh, mm, o, h, lo, c in spec]
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx).tz_convert("UTC").tz_localize(None))


def flat(h0, m0, n, px, w=0.01):
    out = []
    for k in range(n):
        m = h0 * 60 + m0 + k
        out.append((m // 60, m % 60, px, round(px + w, 6), round(px - w, 6), px))
    return out


def seg5(h0, m0, centers, w=0.08):
    """One 5-minute segment per centre, each minute flat at it ± w (w > the step → no bullish gap between them)."""
    out = []
    for k, c in enumerate(centers):
        m = h0 * 60 + m0 + 5 * k
        out += flat(m // 60, m % 60, 5, c, w)
    return out


def at(hh, mm, ss=40, day=D):
    return datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=ET)


def watch(spec, hh, mm, prev=None):
    return B.build_frames("DEMO", D, at(hh, mm), prev, mins(spec), rules=C.FRAMES)


def gg5(spec, hh, mm, prev=None):
    return B.build_frames("DEMO", D, at(hh, mm), prev, mins(spec))


# World A (the critic's case): gap [3.01, 3.39] on the 09:35 / 09:40 / 09:45 bars, swing high 3.71 at 09:50.
BASE = (flat(9, 30, 5, 3.00) + [(9, 35, 3.00, 3.30, 3.00, 3.30)] + flat(9, 36, 4, 3.30) + flat(9, 40, 5, 3.40)
        + flat(9, 45, 5, 3.70) + flat(9, 50, 5, 3.60) + flat(9, 55, 5, 3.55))


def world_a(low):
    return BASE + [(10, 0, 3.55, 3.55, 3.45, 3.45), (10, 1, 3.45, 3.45, low, 3.20), (10, 2, 3.20, 3.52, 3.20, 3.50)]


# The two clocks: the last closed 5-min bar 10:35, the last closed 1-min bar 10:37 (close 3.48).
CLOCKS = BASE + flat(10, 0, 35, 3.50) + [(10, 35, 3.50, 3.50, 3.48, 3.49), (10, 36, 3.49, 3.50, 3.47, 3.48)]

# World AMD: 04:00–08:00 low 2.95 swept to 2.80 at 08:30, the window closes back above; a gapless climb to a 3.38
# swing high, now back at 3.20 (10:30). No bullish gap anywhere.
PRE = flat(4, 0, 240, 3.00, 0.05) + flat(8, 0, 30, 3.00, 0.02) + [(8, 30, 3.00, 3.00, 2.80, 2.85)] \
    + flat(8, 31, 74, 3.02, 0.01)
CLIMB = seg5(9, 45, (3.05, 3.10, 3.15, 3.20, 3.25, 3.30, 3.25, 3.20, 3.20))
AMDW = PRE + CLIMB                                                         # last minute 10:29 → stamp 10:30

# World AMD + FVG: the same, the climb opens with a jump that leaves a bullish gap under now.
CLIMB_GAP = flat(9, 45, 5, 3.05) + flat(9, 50, 5, 3.12) + seg5(9, 55, (3.15, 3.20, 3.25, 3.30, 3.25, 3.20, 3.20))
BOTHW = PRE + CLIMB_GAP

# World gaps: farther [3.01, 3.39], nearer [3.31, 3.49] and [3.41, 3.47]; swing high 3.81 at 10:00; last 5-min 10:05.
TWO = (flat(9, 30, 5, 3.00) + [(9, 35, 3.00, 3.30, 3.00, 3.30)] + flat(9, 36, 4, 3.30) + flat(9, 40, 5, 3.40)
       + flat(9, 45, 5, 3.50) + flat(9, 50, 5, 3.48) + flat(9, 55, 5, 3.80) + flat(10, 0, 5, 3.70))


def two_gaps(dip):
    return TWO + [(10, 5, 3.70, 3.70, dip, 3.60), (10, 6, 3.60, 3.66, 3.60, 3.65)]


def df5(rows, h0=9, m0=35):
    """A 5-min engine frame [(o, h, l, c)], back-to-back close stamps from h0:m0 ET (UTC-naive index)."""
    idx = [pd.Timestamp(datetime(D.year, D.month, D.day, h0, m0), tz=ET) + pd.Timedelta(minutes=5 * k)
           for k in range(len(rows))]
    return pd.DataFrame([{"open": o, "high": h, "low": lo, "close": c} for o, h, lo, c in rows],
                        index=pd.DatetimeIndex(idx).tz_convert("UTC").tz_localize(None))


@pytest.fixture(autouse=True)
def _reset_warned():
    PBL._WARNED.clear()
    yield
    PBL._WARNED.clear()


def _block(fr):
    blk = PBL.compute(fr)
    assert blk is None or set(blk) == set(PBL.STORED_KEYS)
    return blk


def _kinds(blk):
    return [(ln["kind"], GT._px(ln["price"]), GT._px(ln["stop"])) for ln in (blk or {}).get("lines") or []]


# ── positives ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_one_fvg_under_now_after_pullback_hand_checked():
    fr = watch(world_a(3.02), 10, 3)
    blk = _block(fr)
    assert _kinds(blk) == [("fvg", "3.39", "3.01")]
    ln = blk["lines"][0]
    assert set(ln) == set(PBL.LINE_KEYS)
    assert ln["price"] == pytest.approx(3.39) and ln["stop"] == pytest.approx(3.01)
    assert ln["stop_kind"] == "gap_bottom"
    assert blk["ref"] == pytest.approx(3.50) and blk["ref_t"] == "10:03" and blk["ref_frame"] == "1m"
    assert blk["frame"] == "5m" and blk["as_of_bar_t"].endswith("10:00")
    assert ln["dist_pct"] == pytest.approx((3.50 - 3.39) / 3.50 * 100)          # 3.142857…
    assert ln["risk_pct"] == pytest.approx((3.39 - 3.01) / 3.39 * 100)          # 11.209…
    assert ln["now_r"] == pytest.approx(0.11 / 0.38)
    assert ln["now_r"] == LG.r_past(ln["price"], ln["stop"], blk["ref"])


def test_amd_swept_low_line_from_four_am():
    fr = watch(AMDW, 10, 30)
    blk = _block(fr)
    assert _kinds(blk) == [("amd", "2.95", "2.80")]
    cyc = AMD.session_cycle(PBL.start_indexed(PBL.engine_df(fr.frame("5m")), "5m"), day=None)
    ln = blk["lines"][0]
    assert ln["price"] == cyc["accumulation"]["lo"] and ln["stop"] == cyc["manipulation"]["price"]
    assert ln["stop_kind"] == "manipulation_low" and ln["gap_status"] is None
    s = PBL.served({PBL.TILE_KEY: blk}, stale=False)
    assert "(manipulation low)" in s["rows"][0]["text"]
    assert s["rows"][0]["text"].startswith("AMD 2.95 · ")


def test_fvg_and_amd_together_price_descending(monkeypatch):
    monkeypatch.setattr(PBL, "MAX_LINES", 1)                               # the cap reads the constant
    assert [k for k, *_ in _kinds(_block(watch(BOTHW, 10, 30)))] == ["fvg"]
    monkeypatch.undo()
    blk = _block(watch(BOTHW, 10, 30))
    kinds = _kinds(blk)
    assert [k for k, *_ in kinds] == ["fvg", "amd"]
    prices = [ln["price"] for ln in blk["lines"]]
    assert prices == sorted(prices, reverse=True)
    assert kinds[1] == ("amd", "2.95", "2.80")


def test_contiguous_gap_10_05_10_10_10_15_is_a_line():
    spec = (flat(9, 30, 35, 3.00) + [(10, 5, 3.00, 3.30, 3.00, 3.30)] + flat(10, 6, 4, 3.30) + flat(10, 10, 5, 3.40)
            + flat(10, 15, 5, 3.70) + flat(10, 20, 5, 3.60) + flat(10, 25, 5, 3.55))
    fr = watch(spec, 10, 30)
    df = PBL.engine_df(fr.frame("5m"))
    g = [g for g in ST.fair_value_gaps_raw(df) if g["kind"] == "bullish" and g["hi"] < 3.55]
    stamps = [df.index[g[0]["i"] - k].tz_localize("UTC").tz_convert(ET).strftime("%H:%M") for k in (2, 1, 0)]
    assert stamps == ["10:05", "10:10", "10:15"]
    assert _kinds(_block(fr)) == [("fvg", "3.39", "3.01")]


def test_start_indexed_shifts_by_one_bucket():
    df = df5([(1, 1, 1, 1), (1, 1, 1, 1)])
    for tf in ("1m", "5m", "15m"):
        out = PBL.start_indexed(df, tf)
        assert list(out.index) == list(df.index - pd.Timedelta(dict(C.FRAMES)[tf]))
        assert list(df.index) != list(out.index)                         # a copy; the input keeps its stamps
    assert (df.index[0] - PBL.start_indexed(df, "5m").index[0]) == pd.Timedelta(minutes=5)


def test_served_shape_and_byte_exact_hand_case_two_clocks():
    fr = watch(CLOCKS, 10, 37)
    blk = _block(fr)
    assert blk["as_of_bar_t"][11:16] == "10:35" and blk["ref_t"] == "10:37"
    s = PBL.served({PBL.TILE_KEY: blk}, stale=False)
    assert tuple(s) == PBL.SERVED_KEYS
    assert s["as_of"] == "10:35"
    assert s["title"] == ("📍 Pullback lines · 🔴 outside Gajjala's playbook · display only · UNMEASURED · "
                          "not proven better than GG's entry · 5-min chart, 10:35")
    assert s["title"].endswith("5-min chart, 10:35")
    assert s["lines"] == [{"price": 3.39, "label": "FVG 3.39", "tone": "alt_entry", "text": "3.39", "src": "pb",
                           "kind": "fvg", "ctx": True}]
    for ln in s["lines"]:
        assert tuple(ln) == PBL.LINE_OUT_KEYS
        assert ln["src"] == PBL.SRC and ln["tone"] == PBL.TONE and ln["ctx"] is True
    assert s["rows"] == [{"kind": "fvg", "text": (
        "FVG 3.39 · 2.6% under now (3.48, 10:37) — fills only if price comes down to it · stop 3.01 (gap bottom) · "
        "risk 11.2% · now is 0.2R past it")}]
    assert "(3.48, 10:37)" in s["rows"][0]["text"]


def test_ref_of_watch_is_one_min_and_gg5_is_five_min_never_fifteen():
    spec = world_a(3.02) + flat(10, 3, 3, 3.50)
    w = watch(spec, 10, 6)
    f1 = w.by["1m"]
    assert PBL.ref_of(w) == (f1.c[-1], f1.t[-1][11:16], "1m")
    g = gg5(spec, 10, 6)
    f5, f15 = g.by["5m"], g.by["15m"]
    assert f5.t[-1][11:16] == "10:05" and f15.t[-1][11:16] == "10:00"
    ref = PBL.ref_of(g)
    assert ref == (f5.c[-1], "10:05", "5m")
    assert ref[2] != "15m"


def test_floor_since_lowest_low_after_last_5min_bar():
    fr = watch(world_a(3.02), 10, 3)
    F = fr.frame("5m")
    assert PBL.floor_since(fr, F) == 3.02                                    # lows 3.45, 3.02, 3.20
    same = watch(BASE, 10, 0)                                                # last 1-min stamp == last 5-min stamp
    assert same.by["1m"].t[-1] == same.by["5m"].t[-1]
    assert PBL.floor_since(same, same.frame("5m")) is None
    g = gg5(world_a(3.02), 10, 3)                                           # GG5 builds no 1-min frame
    assert PBL.floor_since(g, g.frame("5m")) is None


def test_gap_status_active_mitigated_none_and_never_served():
    act = _block(watch(world_a(3.02), 10, 3))
    assert act["lines"][0]["gap_status"] == "active"
    mit = BASE[:-5] + [(9, 55, 3.55, 3.56, 3.30, 3.55)] + flat(9, 56, 4, 3.55)
    blk = _block(watch(mit, 10, 0))
    assert _kinds(blk) == [("fvg", "3.39", "3.01")] and blk["lines"][0]["gap_status"] == "mitigated"
    amd = _block(watch(AMDW, 10, 30))
    assert amd["lines"][0]["gap_status"] is None
    for b in (act, blk):
        flipped = copy.deepcopy(b)
        flipped["lines"][0]["gap_status"] = "mitigated" if b["lines"][0]["gap_status"] == "active" else "active"
        one = json.dumps(PBL.served({PBL.TILE_KEY: b}, stale=False), sort_keys=True)
        two = json.dumps(PBL.served({PBL.TILE_KEY: flipped}, stale=False), sort_keys=True)
        assert one == two
        del flipped["lines"][0]["gap_status"]
        assert json.dumps(PBL.served({PBL.TILE_KEY: flipped}, stale=False), sort_keys=True) == one


def test_rules_line_follows_the_constants(monkeypatch):
    txt = PBL.rules_line()
    acc, man = AMD.ACCUMULATION_WINDOW, AMD.MANIPULATION_WINDOW
    assert "AMD:" in txt and f"{acc[0]:%H:%M}–{acc[1]:%H:%M}" in txt and f"final at {man[1]:%H:%M}" in txt
    for p in PBL.PRIORS:
        assert (p["quote"] in txt) is p["serve"]
    served_keys = [p["key"] for p in PBL.PRIORS if p["serve"]]
    assert served_keys == ["fvg_1128", "alt_1124", "raid_0924"]
    assert f"the last closed {C.FRAME_WORDS[C.AXIS_FRAME]} bar on the 👀 Watch" in txt
    assert f"the last closed {C.FRAME_WORDS[PBL.ENGINE_FRAME]} bar on the 🚩 cards" in txt
    assert "past session's board" in txt
    assert PBL.PULLBACK_WORDS[PBL.PULLBACK_RULE] in txt and f"at most {PBL.MAX_LINES} lines" in txt
    monkeypatch.setattr(PBL, "KINDS_ON", ("fvg",))
    fv = PBL.rules_line()
    assert "AMD" not in fv
    for p in PBL.PRIORS:
        if p["kind"] == "amd":
            assert p["quote"] not in fv
    assert "955 trades" in fv and "None of these entries" in fv
    monkeypatch.setattr(PBL, "KINDS_ON", ("fvg", "amd"))
    pri = tuple(dict(p, serve=True) if p["key"] == "reclaim_1124" else p for p in PBL.PRIORS)
    monkeypatch.setattr(PBL, "PRIORS", pri)
    on = PBL.rules_line()
    rc = next(p for p in pri if p["key"] == "reclaim_1124")
    assert f"{rc['lead']} {rc['quote']}" in on
    monkeypatch.setattr(PBL, "PRIORS", tuple(dict(p, serve=False) if p["key"] == "reclaim_1124" else p for p in pri))
    assert rc["quote"] not in PBL.rules_line()


def test_board_words_is_text_plus_toggle():
    assert PBL.board_words() == {PBL.BOARD_TEXT_KEY: PBL.rules_line(), PBL.BOARD_TOGGLE_KEY: PBL.toggle_words()}
    assert PBL.toggle_words() == PBL.TOGGLE and PBL.toggle_words() is not PBL.TOGGLE


def test_shipped_defaults():
    assert PBL.ON is True
    assert PBL.KINDS_ON == ("fvg", "amd")
    assert PBL.MAX_LINES == 2
    assert PBL.ENGINE_FRAME == "5m"
    assert PBL.WATCH_DRAW_FRAMES == ("1m", "5m", "15m")
    assert PBL.PULLBACK_RULE == "swing_high" and PBL.PULLBACK_RULE in PBL.PULLBACK_RULES
    assert PBL.FVG_PICK == "nearest" and PBL.FVG_PICK in PBL.FVG_PICKS
    assert PBL.FVG_SKIP_TIME_HOLES is True
    tfs = [tf for tf, _ in C.FRAMES]
    assert PBL.ENGINE_FRAME in tfs and all(tf in tfs for tf in PBL.WATCH_DRAW_FRAMES)
    assert set(PBL.KINDS_ON) <= set(PBL.KINDS) and set(PBL.WORD) == set(PBL.KINDS)
    assert set(PBL.STOP_WORDS) == set(PBL.STOP_KINDS)
    assert (PBL.TILE_KEY, PBL.SRC, PBL.TONE, PBL.BOARD_TEXT_KEY, PBL.BOARD_TOGGLE_KEY) == (
        "pb_lines", "pb", "alt_entry", "pb_text", "pb_toggle")


def _stored(lines, **kw):
    blk = {"frame": "5m", "as_of_bar_t": "2026-12-01 10:35", "ref": 3.50, "ref_t": "10:37", "ref_frame": "1m",
           "lines": lines}
    blk.update(kw)
    return {PBL.TILE_KEY: blk}


def _ln(price=3.39, stop=3.01, kind="fvg", stop_kind="gap_bottom", ref=3.50, **kw):
    out = {"kind": kind, "price": price, "stop": stop, "stop_kind": stop_kind, "gap_status": None,
           "dist_pct": (ref - price) / ref * 100, "risk_pct": (price - stop) / price * 100,
           "now_r": (ref - price) / (price - stop)}
    out.update(kw)
    return out


def _tiles_out():
    gg_lines = [{"price": 3.60, "label": "BUY 3.60", "tone": "buy", "text": "3.60"},
                {"price": 3.30, "label": "STOP 3.30", "tone": "stop", "text": "3.30"}]
    t1 = {"symbol": "demo", "bars": [{"t": 1}], "lines": copy.deepcopy(gg_lines), "gajjala": {"setup": "kiss_fly"}}
    t2 = {"symbol": "DEMO", "bars": [{"t": 1}], "lines": copy.deepcopy(gg_lines), "gajjala": {"setup": "bull_flag"}}
    pm = {"symbol": "DEMO", "bars": [{"t": 1}], "lines": copy.deepcopy(gg_lines), "gajjala": {"state": "pre"}}
    return {"tiles": [t1, t2, pm], "pass": {"stale": False}}


def test_tag_cards_appends_after_buy_stop_as_independent_copies():
    out = _tiles_out()
    pm0 = copy.deepcopy(out["tiles"][2])
    reads = {"DEMO": _stored([_ln(), _ln(price=2.95, stop=2.80, kind="amd", stop_kind="manipulation_low")])}
    want = PBL.served(reads["DEMO"], stale=False)
    PBL.tag_cards(out, reads, stale=False)
    t1, t2, pm = out["tiles"]
    for t in (t1, t2):
        assert [ln["tone"] for ln in t["lines"]] == ["buy", "stop", "alt_entry", "alt_entry"]
        assert t["lines"][2:] == want["lines"]
        assert t[PBL.TILE_KEY] == {k: v for k, v in want.items() if k != "lines"}
    assert t1["lines"][2] is not t2["lines"][2]
    t1["lines"][2]["price"] = 9.99
    assert t2["lines"][2]["price"] == 3.39
    assert pm == pm0
    assert {k: out[k] for k in (PBL.BOARD_TEXT_KEY, PBL.BOARD_TOGGLE_KEY)} == PBL.board_words()
    assert set(out) == {"tiles", "pass", PBL.BOARD_TEXT_KEY, PBL.BOARD_TOGGLE_KEY}


def test_priors_hermetic_pin():
    assert [p["key"] for p in PBL.PRIORS] == ["fvg_1128", "alt_1124", "raid_0924", "reclaim_1124", "pm_low_1124"]
    for p in PBL.PRIORS:
        assert tuple(p) == ("key", "kind", "path", "quote", "lead", "serve")
        assert "sha256" not in p and p["kind"] in ("fvg", "amd", "any")
        assert "…" not in p["quote"] and "..." not in p["quote"]
    assert [p["serve"] for p in PBL.PRIORS] == [True, True, True, False, False]
    txt = PBL.rules_line()
    for p in PBL.PRIORS:
        if p["serve"]:
            assert p["quote"] in txt


@pytest.mark.parametrize("key", ["fvg_1128", "alt_1124", "raid_0924", "reclaim_1124", "pm_low_1124"])
def test_priors_quote_in_source_mac_only(key):
    p = next(p for p in PBL.PRIORS if p["key"] == key)
    if p["path"].startswith("git:"):
        _, ref, path = p["path"].split(":", 2)
        r = subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{path}"], capture_output=True)
        if r.returncode != 0:
            pytest.skip(f"git ref absent: {ref}")
        text = r.stdout.decode("utf-8")
    else:
        f = CLINET / p["path"]
        if not f.is_file():
            pytest.skip(f"source absent: {f}")
        text = f.read_text(encoding="utf-8")
    assert p["quote"] in text


# ── NEGATIVES ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_neg_no_pullback_new_high():
    spec = BASE + flat(10, 0, 10, 3.90)                                    # now above the last swing high
    fr = watch(spec, 10, 10)
    F = fr.frame("5m")
    assert PBL.pulled_back(PBL.engine_df(F), F, PBL.ref_of(fr)[0]) is False
    assert PBL.compute(fr) is None


def test_neg_no_pullback_no_swing_high():
    spec = seg5(9, 30, (3.00, 3.05, 3.10, 3.15, 3.20, 3.25))                # a straight climb: no 3-candle high
    fr = watch(spec, 10, 0)
    F = fr.frame("5m")
    assert ST.swing_points_fractal(PBL.engine_df(F))[1] == []
    assert PBL.pulled_back(PBL.engine_df(F), F, PBL.ref_of(fr)[0]) is None
    assert PBL.compute(fr) is None


def test_neg_pulled_back_other_rules():
    fr = watch(world_a(3.02), 10, 3)
    F = fr.frame("5m")
    df = PBL.engine_df(F)
    e = F.ema9[F.today.stop - 1]
    if e is not None:
        assert PBL.pulled_back(df, F, e + 1, "under_ema9") is False
        assert PBL.pulled_back(df, F, e, "under_ema9") is False
    fake = SimpleNamespace(ema9=[None], today=range(0, 1))
    assert PBL.pulled_back(df, fake, 1.0, "under_ema9") is None
    fake = SimpleNamespace(ema9=[float("nan")], today=range(0, 1))
    assert PBL.pulled_back(df, fake, 1.0, "under_ema9") is None
    assert PBL.pulled_back(df, F, 99.0, "always") is True
    assert PBL.pulled_back(df, F, 1.0, "nope") is None


def test_neg_no_fvg_and_no_sweep_no_line():
    spec = seg5(9, 30, (3.05, 3.10, 3.15, 3.20, 3.25, 3.30, 3.25, 3.20, 3.20))
    fr = watch(spec, 10, 15)
    F = fr.frame("5m")
    df = PBL.engine_df(F)
    ref = PBL.ref_of(fr)[0]
    assert PBL.pulled_back(df, F, ref) is True
    assert PBL.fvg_candidate(df, "5m", ref) is None
    assert PBL.amd_candidate(df, "5m", ref) is None
    assert PBL.compute(fr) is None and PBL.tile_block(fr) is None


def test_neg_line_at_or_above_now_excluded():
    df = PBL.engine_df(watch(world_a(3.02), 10, 3).frame("5m"))
    assert PBL.fvg_candidate(df, "5m", 3.39) is None                       # gap hi == ref
    assert PBL.fvg_candidate(df, "5m", 3.20) is None                       # now inside the gap
    assert PBL.fvg_candidate(df, "5m", 3.3901)["price"] == pytest.approx(3.39)
    c = {"kind": "amd", "price": 2.95, "stop": 2.80, "stop_kind": "manipulation_low", "gap_status": None}
    assert PBL.measure(c, 2.95) is None and PBL.measure(c, 2.90) is None
    assert PBL.measure(c, 3.20) is not None


def test_neg_bad_gaps_filled_inverted_bearish():
    up = [(3.00, 3.01, 2.99, 3.00), (3.00, 3.30, 3.00, 3.30), (3.40, 3.41, 3.39, 3.40), (3.70, 3.71, 3.69, 3.70)]
    assert PBL.fvg_candidate(df5(up + [(3.60, 3.61, 3.50, 3.60)]), "5m", 3.80)["price"] == pytest.approx(3.69)
    filled = up + [(3.60, 3.61, 3.00, 3.50), (3.50, 3.51, 3.49, 3.50)]       # a wick through BOTH gaps' bottoms
    gs = ST.fvg_state(ST.fair_value_gaps_raw(df5(filled)), df5(filled))
    assert {g["status"] for g in gs if g["kind"] == "bullish"} == {"filled"}
    assert PBL.fvg_candidate(df5(filled), "5m", 3.80) is None
    inv = up + [(3.60, 3.61, 2.90, 2.95)]                                  # a CLOSE under every gap bottom
    gs = ST.fvg_state(ST.fair_value_gaps_raw(df5(inv)), df5(inv))
    assert {g["status"] for g in gs if g["kind"] == "bullish"} == {"inverted"}
    assert PBL.fvg_candidate(df5(inv), "5m", 3.80) is None
    down = [(3.70, 3.71, 3.69, 3.70), (3.70, 3.70, 3.40, 3.40), (3.30, 3.31, 3.29, 3.30), (3.30, 3.31, 3.29, 3.30)]
    gs = ST.fair_value_gaps_raw(df5(down))
    assert gs and all(g["kind"] == "bearish" for g in gs)
    assert PBL.fvg_candidate(df5(down), "5m", 9.0) is None


def test_neg_prior_session_gap_excluded():
    prev_day = date(2026, 11, 30)
    prev = mins([(hh, mm, o, h, lo, c) for hh, mm, o, h, lo, c in
                 (flat(9, 30, 5, 2.00) + flat(9, 35, 5, 2.30) + flat(9, 40, 5, 2.60))], prev_day)
    today = seg5(9, 30, (3.05, 3.10, 3.15, 3.20, 3.25, 3.30, 3.25, 3.20, 3.20))
    fr = watch(today, 10, 15, prev=prev)
    full = fr.frame("5m").df[["open", "high", "low", "close"]].astype(float)
    assert any(g["kind"] == "bullish" and g["hi"] < 3.20 for g in ST.fair_value_gaps_raw(full))
    assert PBL.compute(fr) is None


def _holes(real_first):
    pre = []
    if real_first:
        pre += [(4, 0, 2.00, 2.01, 1.99, 2.00), (4, 5, 2.00, 2.20, 2.00, 2.20), (4, 10, 2.20, 2.21, 2.19, 2.20)]
    pre += [(4, 15, 2.20, 2.21, 2.19, 2.20), (4, 50, 2.30, 2.41, 2.30, 2.40), (5, 30, 2.60, 2.61, 2.59, 2.60)]
    rth = seg5(9, 30, (2.62, 2.67, 2.72, 2.77, 2.82, 2.87, 2.82, 2.77, 2.77))
    return pre + rth


def test_neg_time_hole_gap_no_line_and_flag_off_takes_it(monkeypatch):
    fr = watch(_holes(False), 10, 15)
    df = PBL.engine_df(fr.frame("5m"))
    holes = [g for g in ST.fair_value_gaps_raw(df) if g["kind"] == "bullish"]
    assert holes and all(df.index[g["i"]] - df.index[g["i"] - 2] > pd.Timedelta(minutes=10) for g in holes)
    assert PBL.compute(fr) is None
    monkeypatch.setattr(PBL, "FVG_SKIP_TIME_HOLES", False)
    blk = PBL.compute(fr)
    assert blk is not None and blk["lines"][0]["kind"] == "fvg"
    hi = max(g["hi"] for g in ST.fvg_state(holes, df) if g["status"] in PBL.FVG_STATUSES and g["hi"] < blk["ref"])
    assert blk["lines"][0]["price"] == hi


def test_neg_time_holes_04_05_04_40_05_15():
    spec = [(4, 4, 2.00, 2.01, 1.99, 2.00), (4, 39, 2.20, 2.30, 2.20, 2.30), (5, 14, 2.50, 2.60, 2.50, 2.55)] \
        + seg5(9, 30, (2.62, 2.67, 2.72, 2.77, 2.82, 2.87, 2.82, 2.77, 2.77))
    fr = watch(spec, 10, 15)
    df = PBL.engine_df(fr.frame("5m"))
    stamps = [t.tz_localize("UTC").tz_convert(ET).strftime("%H:%M") for t in df.index[:3]]
    assert stamps == ["04:05", "04:40", "05:15"]
    assert any(g["i"] == 2 and g["kind"] == "bullish" for g in ST.fair_value_gaps_raw(df))
    assert PBL.compute(fr) is None


def test_neg_nearer_hole_gap_gives_way_to_the_real_gap():
    fr = watch(_holes(True), 10, 15)
    df = PBL.engine_df(fr.frame("5m"))
    ref = PBL.ref_of(fr)[0]
    gs = [g for g in ST.fvg_state(ST.fair_value_gaps_raw(df), df)
          if g["kind"] == "bullish" and g["status"] in PBL.FVG_STATUSES and g["hi"] < ref]
    real = [g for g in gs if df.index[g["i"]] - df.index[g["i"] - 2] == pd.Timedelta(minutes=10)]
    hole = [g for g in gs if g not in real]
    assert real and hole and max(g["hi"] for g in hole) > max(g["hi"] for g in real)
    blk = PBL.compute(fr)
    assert blk["lines"][0]["price"] == max(g["hi"] for g in real)


def test_neg_broker_grid():
    c = {"kind": "fvg", "price": 3.4199, "stop": 3.4151, "stop_kind": "gap_bottom", "gap_status": "active"}
    assert GT._px(3.4199) == GT._px(3.4151)
    assert PBL.measure(c, 3.60) is None
    c2 = dict(c, stop=3.00)
    assert PBL.measure(c2, 3.4201) is None and GT._px(3.4201) == GT._px(3.4199)
    assert PBL.measure(c2, 3.60) is not None
    bad1 = _ln(price=3.4199, stop=3.4151)
    bad2 = _ln(price=3.4199, stop=3.00, ref=3.4201)
    good = _ln()
    s = PBL.served(_stored([bad1, good]), stale=False)
    assert [ln["text"] for ln in s["lines"]] == ["3.39"]
    assert PBL.served(_stored([bad2], ref=3.4201), stale=False) is None
    assert PBL.served(_stored([bad1]), stale=False) is None


def test_neg_amd_side_high_both_and_phase(monkeypatch):
    fr = watch(AMDW, 10, 30)
    df = PBL.engine_df(fr.frame("5m"))
    real = AMD.session_cycle(PBL.start_indexed(df, "5m"), day=None)
    assert real["manipulation"]["side"] == "low"
    for side in ("high", "both"):
        fake = dict(real, manipulation=dict(real["manipulation"], side=side))
        monkeypatch.setattr(AMD, "session_cycle", lambda *a, _f=fake, **k: _f)
        assert PBL.amd_candidate(df, "5m", 3.20) is None
    monkeypatch.setattr(AMD, "session_cycle", lambda *a, **k: dict(real, phase="manipulation"))
    assert PBL.amd_candidate(df, "5m", 3.20) is None
    monkeypatch.undo()
    early = watch(AMDW, 9, 40)                                            # before MANIPULATION_WINDOW[1]
    edf = PBL.engine_df(early.frame("5m"))
    cyc = AMD.session_cycle(PBL.start_indexed(edf, "5m"), day=None)
    assert cyc["phase"] != "distribution" and cyc["manipulation"]["side"] == "low"
    assert PBL.amd_candidate(edf, "5m", 3.20) is None


@pytest.mark.parametrize("low", [2.79, 2.80])
def test_neg_amd_manipulation_low_traded_after_window_touch_counts(low):
    spec = PRE + seg5(9, 45, (3.05,)) + [(9, 50, 3.05, 3.05, low, 3.10)] + flat(9, 51, 4, 3.10, 0.08) \
        + seg5(9, 55, (3.15, 3.20, 3.25, 3.30, 3.25, 3.20, 3.20))
    fr = watch(spec, 10, 30)
    df = PBL.engine_df(fr.frame("5m"))
    assert PBL.amd_candidate(df, "5m", 3.20) is None
    assert all(k != "amd" for k, *_ in _kinds(PBL.compute(fr)))


def test_neg_amd_low_above_stop_after_window_keeps_line():
    spec = PRE + seg5(9, 45, (3.05,)) + [(9, 50, 3.05, 3.05, 2.81, 3.10)] + flat(9, 51, 4, 3.10, 0.08) \
        + seg5(9, 55, (3.15, 3.20, 3.25, 3.30, 3.25, 3.20, 3.20))
    df = PBL.engine_df(watch(spec, 10, 30).frame("5m"))
    assert PBL.amd_candidate(df, "5m", 3.20)["stop"] == pytest.approx(2.80)


def test_neg_amd_no_premarket_and_no_sweep_no_raise():
    nopre = flat(9, 30, 40, 3.00, 0.02)
    fr = watch(nopre, 10, 10)
    df = PBL.engine_df(fr.frame("5m"))
    assert AMD.session_cycle(PBL.start_indexed(df, "5m"), day=None) is None
    assert PBL.amd_candidate(df, "5m", 3.00, PBL.floor_since(fr, fr.frame("5m"))) is None
    nosweep = flat(4, 0, 240, 3.00, 0.05) + flat(8, 0, 105, 3.02, 0.01) + flat(9, 45, 20, 3.05, 0.01)
    fr = watch(nosweep, 10, 5)
    df = PBL.engine_df(fr.frame("5m"))
    cyc = AMD.session_cycle(PBL.start_indexed(df, "5m"), day=None)
    assert isinstance(cyc, dict) and cyc["manipulation"] is None
    assert PBL.amd_candidate(df, "5m", 3.05, PBL.floor_since(fr, fr.frame("5m"))) is None


def test_neg_kinds_on_without_amd(monkeypatch):
    fr = watch(AMDW, 10, 30)
    assert _kinds(PBL.compute(fr)) == [("amd", "2.95", "2.80")]
    monkeypatch.setattr(PBL, "KINDS_ON", ("fvg",))
    assert PBL.compute(fr) is None
    blk = PBL.compute(watch(BOTHW, 10, 30))
    assert [k for k, *_ in _kinds(blk)] == ["fvg"]


def test_neg_stop_traded_on_one_min_bars_critic_case():
    assert PBL.compute(watch(world_a(2.90), 10, 3)) is None              # 2.90 ≤ 3.01 → gone
    kept = PBL.compute(watch(world_a(3.02), 10, 3))
    assert _kinds(kept) == [("fvg", "3.39", "3.01")] and kept["lines"][0]["gap_status"] == "active"
    assert PBL.compute(watch(world_a(3.01), 10, 3)) is None              # a touch counts
    g = PBL.compute(gg5(world_a(2.90), 10, 3))                            # GG5: no 1-min frame → kept
    assert _kinds(g) == [("fvg", "3.39", "3.01")] and g["ref_frame"] == "5m" and g["ref"] == pytest.approx(3.55)


def test_neg_nearer_gap_bottom_traded_farther_gap_is_the_line():
    clean = PBL.compute(watch(two_gaps(3.60), 10, 7))
    assert _kinds(clean) == [("fvg", "3.49", "3.31")]                     # the nearest of three gaps under now
    part = PBL.compute(watch(two_gaps(3.40), 10, 7))                       # only [3.41, 3.47]'s bottom traded
    assert _kinds(part) == [("fvg", "3.49", "3.31")]
    dipped = PBL.compute(watch(two_gaps(3.30), 10, 7))                     # both nearer bottoms traded
    assert _kinds(dipped) == [("fvg", "3.39", "3.01")]


def test_neg_amd_stop_touched_on_one_min_bar_after_last_5min():
    after = [(10, 30, 3.20, 3.20, 2.80, 3.10), (10, 31, 3.10, 3.15, 3.10, 3.12)]
    fr = watch(AMDW + after, 10, 32)
    assert fr.by["5m"].t[-1][11:16] == "10:30" and PBL.floor_since(fr, fr.frame("5m")) == 2.80
    assert PBL.compute(fr) is None
    ok = [(10, 30, 3.20, 3.20, 2.81, 3.10), (10, 31, 3.10, 3.15, 3.10, 3.12)]
    assert _kinds(PBL.compute(watch(AMDW + ok, 10, 32))) == [("amd", "2.95", "2.80")]


def test_neg_non_finite_one_min_low_no_line_of_either_kind():
    after = [(10, 30, 3.20, 3.21, 3.19, 3.20), (10, 31, 3.20, 3.21, 3.19, 3.20)]
    fr = watch(BOTHW + after, 10, 32)
    assert len(_kinds(PBL.compute(fr))) == 2
    F1 = fr.by["1m"]
    F1.l[F1.today.stop - 1] = float("nan")
    assert PBL.floor_since(fr, fr.frame("5m")) == 0.0
    assert PBL.compute(fr) is None


def _warnings(caplog, word):
    return [r for r in caplog.records if r.levelno == logging.WARNING and r.name == PBL.log.name
            and f"pullback lines {word} failed" in r.getMessage()]


def test_neg_per_kind_fence_amd_raise_keeps_fvg(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG, logger=PBL.log.name)

    def boom(*a, **k):
        raise RuntimeError("x")

    monkeypatch.setattr(PBL, "amd_candidate", boom)
    blk = PBL.tile_block(watch(world_a(3.02), 10, 3))
    assert _kinds(blk) == [("fvg", "3.39", "3.01")]
    assert len(_warnings(caplog, "amd")) == 1
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1
    caplog.clear()
    blk2 = PBL.tile_block(watch(two_gaps(3.60), 10, 7))                   # a second name, same fault
    assert _kinds(blk2) == [("fvg", "3.49", "3.31")]
    assert _warnings(caplog, "amd") == []
    assert any(r.levelno == logging.DEBUG and "pullback lines amd failed" in r.getMessage() for r in caplog.records)


def test_neg_per_kind_fence_fvg_raise_keeps_amd(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG, logger=PBL.log.name)
    monkeypatch.setattr(PBL, "fvg_candidate", lambda *a, **k: 1 / 0)
    blk = PBL.tile_block(watch(BOTHW, 10, 30))
    assert _kinds(blk) == [("amd", "2.95", "2.80")]
    assert len(_warnings(caplog, "fvg")) == 1


def test_neg_engine_fault_inside_fvg_kind_amd_survives(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG, logger=PBL.log.name)

    def boom(*a, **k):
        raise ValueError("engine")

    monkeypatch.setattr(ST, "fvg_state", boom)
    blk = PBL.tile_block(watch(BOTHW, 10, 30))
    assert _kinds(blk) == [("amd", "2.95", "2.80")]
    assert len(_warnings(caplog, "fvg")) == 1 and _warnings(caplog, "block") == []


def test_neg_warn_once_logger_raises_no_raise(monkeypatch):
    class Bad:
        name = "x"

        def warning(self, *a, **k):
            raise RuntimeError("log down")

        debug = warning

    monkeypatch.setattr(PBL, "log", Bad())
    PBL.warn_once("amd", RuntimeError("x"))
    PBL.warn_once("amd", RuntimeError("x"))


def test_neg_board_words_unusable_raises(monkeypatch):
    for bad in (lambda: None, lambda: "", lambda: "   "):
        monkeypatch.setattr(PBL, "rules_line", bad)
        with pytest.raises(ValueError):
            PBL.board_words()

    def boom():
        raise RuntimeError("words")

    monkeypatch.setattr(PBL, "rules_line", boom)
    with pytest.raises(RuntimeError):
        PBL.board_words()
    monkeypatch.undo()
    monkeypatch.setattr(PBL, "toggle_words", lambda: {"label": "📍 Pullback lines"})
    with pytest.raises(ValueError):
        PBL.board_words()
    monkeypatch.setattr(PBL, "toggle_words", lambda: {"label": "", "title": "t"})
    with pytest.raises(ValueError):
        PBL.board_words()
    monkeypatch.setattr(PBL, "toggle_words", lambda: None)
    with pytest.raises(ValueError):
        PBL.board_words()
    monkeypatch.setattr(PBL, "ON", False)
    assert PBL.board_words() == {}


def test_neg_amd_source_guard():
    for bad in ("raid_price", "AMD_ENTRY", "AMD_PRICE_STOP_PCT", "pct_under", "* (1 -"):
        assert bad not in SRC, bad
    calls = re.findall(r"session_cycle\(([^)]*)\)", SRC)
    assert calls == ["sdf, day=None"]
    tree = ast.parse(SRC)
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for name in ("amd_candidate", "compute"):
        args = fns[name].args
        names = [a.arg for a in args.args + args.kwonlyargs]
        assert "session" not in names and "day" not in names, name


def test_neg_plan_not_ok_and_bad_numbers():
    c = {"kind": "fvg", "price": 3.00, "stop": 3.10, "stop_kind": "gap_bottom", "gap_status": "active"}
    assert LG.plan_of(3.00, 3.10)[0] != LG.PLANS[0]
    assert PBL.measure(c, 3.50) is None
    assert PBL.measure(dict(c, stop=3.00), 3.50) is None                   # no_risk
    for ref in (None, 0, float("nan"), float("inf"), -1, True):
        assert PBL.measure(dict(c, stop=2.50), ref) is None
    for p in (float("nan"), float("inf"), 0, None, True):
        assert PBL.measure(dict(c, price=p, stop=2.50), 3.50) is None


def test_neg_engine_df_bad_bars_and_empty_today():
    F = watch(world_a(3.02), 10, 3).frame("5m")
    assert PBL.engine_df(F) is not None
    for bad in (float("nan"), float("inf"), 0.0, -1.0):
        df = F.df.copy()
        df.iloc[F.today.stop - 1, df.columns.get_loc("low")] = bad
        assert PBL.engine_df(SimpleNamespace(df=df, today=F.today)) is None
    assert PBL.engine_df(SimpleNamespace(df=F.df, today=range(0, 0))) is None
    early = watch(flat(4, 0, 3, 3.00), 4, 3)                              # 1-min bars only, no closed 5-min bar
    assert early is not None and not len(early.frame("5m").today)
    assert PBL.compute(early) is None and PBL.tile_block(early) is None


def test_neg_ref_none_zero_nan():
    fr = watch(world_a(3.02), 10, 3)
    F1 = fr.by["1m"]
    for bad in (None, 0.0, float("nan"), -2.0):
        F1.c[F1.today.stop - 1] = bad
        assert PBL.ref_of(fr) is None
        assert PBL.compute(fr) is None
    empty = SimpleNamespace(by={"1m": SimpleNamespace(today=range(0, 0), c=[], t=[], frame="1m")})
    assert PBL.ref_of(empty) is None


def test_neg_fence_block_engine_df_raise_warns_once(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG, logger=PBL.log.name)
    monkeypatch.setattr(PBL, "engine_df", lambda F: 1 / 0)
    fr = watch(world_a(3.02), 10, 3)
    assert PBL.tile_block(fr) is None
    assert len(_warnings(caplog, "block")) == 1
    caplog.clear()
    assert PBL.tile_block(fr) is None
    assert _warnings(caplog, "block") == []
    assert any(r.levelno == logging.DEBUG and "pullback lines block failed" in r.getMessage() for r in caplog.records)


def test_neg_off_switch(monkeypatch):
    fr = watch(world_a(3.02), 10, 3)
    doc = {PBL.TILE_KEY: PBL.compute(fr)}
    assert PBL.served(doc, stale=False) is not None
    monkeypatch.setattr(PBL, "ON", False)
    assert PBL.tile_block(fr) is None
    assert PBL.served(doc, stale=False) is None
    assert PBL.rules_line() is None and PBL.toggle_words() is None
    assert PBL.board_words() == {}
    out = _tiles_out()
    before = copy.deepcopy(out)
    PBL.tag_cards(out, {"DEMO": doc}, stale=False)
    assert out == before


@pytest.mark.parametrize("bad", [
    {"price": float("nan")}, {"price": float("inf")}, {"price": "3.39"}, {"price": True}, {"price": -3.39},
    {"price": 3.55}, {"price": 3.50}, {"stop": 3.39}, {"stop": 3.45}, {"stop": float("nan")}, {"stop": False},
    {"kind": "swing"}, {"stop_kind": "atr"}, {"dist_pct": float("nan")}, {"risk_pct": "1"}, {"now_r": None},
    {"now_r": float("inf")},
])
def test_neg_served_drops_bad_line(bad):
    s = PBL.served(_stored([dict(_ln(), **bad), _ln(price=2.95, stop=2.80, kind="amd",
                                                     stop_kind="manipulation_low")]), stale=False)
    assert [ln["kind"] for ln in s["lines"]] == ["amd"]
    assert PBL.served(_stored([dict(_ln(), **bad)]), stale=False) is None


def test_neg_served_cap_stale_clocks_frame_json():
    three = [_ln(), _ln(price=3.20, stop=3.00), _ln(price=2.95, stop=2.80, kind="amd", stop_kind="manipulation_low")]
    s = PBL.served(_stored(three), stale=False)
    assert len(s["lines"]) == PBL.MAX_LINES == len(s["rows"])
    assert [ln["text"] for ln in s["lines"]] == ["3.39", "3.20"]
    json.dumps(s, allow_nan=False)
    assert PBL.served(_stored(three), stale=True) is None
    for kw in ({"as_of_bar_t": None}, {"as_of_bar_t": 123}, {"as_of_bar_t": "10:35"},
               {"ref_t": None}, {"ref_t": ""}, {"ref_t": 5}, {"frame": "3m"}, {"frame": None},
               {"ref": float("nan")}, {"ref": 0}, {"ref": True}):
        assert PBL.served(_stored([_ln()], **kw), stale=False) is None, kw
    for bad_lines in (None, {}, "x", [None], []):
        assert PBL.served(_stored(bad_lines), stale=False) is None, bad_lines
    blk = _stored([_ln()])[PBL.TILE_KEY]
    del blk["as_of_bar_t"]
    assert PBL.served({PBL.TILE_KEY: blk}, stale=False) is None
    for doc in (None, {}, {PBL.TILE_KEY: None}, {PBL.TILE_KEY: [1]}, "x"):
        assert PBL.served(doc, stale=False) is None
    for kw in ({"price": 3.39}, {"price": 2.0, "stop": 1.0}):
        json.dumps(PBL.served(_stored([_ln(**kw)]), stale=False), allow_nan=False)


def test_neg_tag_cards_untouched_cases(monkeypatch):
    reads = {"DEMO": _stored([_ln()])}
    out = _tiles_out()
    before = copy.deepcopy(out)
    PBL.tag_cards(out, reads, stale=True)
    assert out == before
    PBL.tag_cards(out, {"OTHER": _stored([_ln()])}, stale=False)
    assert out == before
    out = _tiles_out()
    out["tiles"][0]["bars"] = []
    del out["tiles"][1]["bars"]
    before = copy.deepcopy(out)
    PBL.tag_cards(out, reads, stale=False)
    assert out == before
    monkeypatch.setattr(PBL, "served", lambda *a, **k: 1 / 0)
    out = _tiles_out()
    before = copy.deepcopy(out)
    with pytest.raises(ZeroDivisionError):
        PBL.tag_cards(out, reads, stale=False)
    assert out == before
    monkeypatch.undo()

    def boom():
        raise RuntimeError("words")

    monkeypatch.setattr(PBL, "rules_line", boom)
    out = _tiles_out()
    before = copy.deepcopy(out)
    with pytest.raises(RuntimeError):
        PBL.tag_cards(out, reads, stale=False)
    assert out == before
    assert not any(ln.get("src") == PBL.SRC for t in out["tiles"] for ln in t["lines"])
    monkeypatch.undo()
    out = _tiles_out()
    del out["tiles"][0]["lines"]
    PBL.tag_cards(out, reads, stale=False)
    assert out["tiles"][0]["lines"] == PBL.served(reads["DEMO"], stale=False)["lines"]


def test_append_lines_filters():
    tile = {"lines": [{"price": 1.0, "tone": "buy"}]}
    PBL.append_lines(tile, [{"price": 2.0}, {"price": True}, {"price": float("nan")}, {"price": 0}, "x",
                            {"price": "2"}])
    assert tile["lines"] == [{"price": 1.0, "tone": "buy"}, {"price": 2.0}]
    t2 = {}
    PBL.append_lines(t2, [{"price": 2.0}])
    assert t2 == {"lines": [{"price": 2.0}]}


def test_neg_no_collision_with_gg():
    assert PBL.SRC != GE.LINE_SRC
    assert PBL.TONE not in (GE.TONE_ENTRY, GE.TONE_LEVEL, GE.TONE_STOP)
    assert PBL.TILE_KEY != GE.ROW_KEY
    for node in ast.walk(ast.parse(SRC)):
        if isinstance(node, ast.Import):
            assert not any("gg_entry" in a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert "gg_entry" not in (node.module or "")
            assert not any("gg_entry" in a.name for a in node.names)


def test_neg_display_only_importers():
    allowed = {"chart_maps/gajjala_watch/pb_lines.py", "chart_maps/gajjala_watch/build.py",
               "chart_maps/gajjala_watch/payload.py", "chart_maps/gajjala/run.py", "chart_maps/gajjala/tab.py",
               "scripts/watch_pb_lines_probe_2026_12_02.py"}
    found = set()
    for root, dirs, files in os.walk(BACKEND):
        dirs[:] = [d for d in dirs if d not in (".venv", "node_modules", "__pycache__", "tests", ".git")]
        for f in files:
            if f.endswith(".py"):
                p = Path(root) / f
                if "pb_lines" in p.read_text(errors="ignore"):
                    found.add(p.relative_to(BACKEND).as_posix())
    assert found <= allowed, found - allowed
    assert "chart_maps/gajjala_watch/pb_lines.py" in found


def test_neg_one_engine_guard():
    for call in ("fair_value_gaps_raw(", "fvg_state(", "session_cycle(", "swing_points_fractal(", "plan_of(",
                 "r_past("):
        assert SRC.count(call) == 1, call
    for bad in ('"5min"', "'5min'", "timedelta(minutes=", "dtime(", "0.05", "+ 2]", ".shift("):
        assert bad not in SRC, bad


_BAD = (re.compile(r"bounc", re.I), re.compile(r"\bedges?\b", re.I), re.compile(r"\bsignals?\b", re.I))
_OK_BETTER = "proven better than GG's entry"


def _words_ok(s: str) -> bool:
    if any(rx.search(s) for rx in _BAD):
        return False
    return not re.search(r"better", s.replace(_OK_BETTER, ""), re.I)


def _served_strings():
    out = []
    for blk in (PBL.compute(watch(BOTHW, 10, 30)), PBL.compute(watch(CLOCKS, 10, 37))):
        s = PBL.served({PBL.TILE_KEY: blk}, stale=False)
        out += [ln["label"] for ln in s["lines"]] + [ln["text"] for ln in s["lines"]]
        out += [r["text"] for r in s["rows"]] + [s["title"]]
    out += list(PBL.toggle_words().values()) + [PBL.rules_line()]
    return out


def test_neg_words_guard():
    strings = _served_strings()
    assert len(strings) > 10
    for s in strings:
        assert _words_ok(s), s
    assert "not proven better than GG's entry" in PBL.TITLE_FMT
    assert "None of these entries is proven better than GG's entry." in PBL.rules_line()
    assert not _words_ok("a better entry") and not _words_ok(PBL.rules_line() + " Better lines.")
    assert not _words_ok("an edge") and not _words_ok("a signal") and not _words_ok("a bounce")
    for p in PBL.PRIORS:
        if not p["serve"]:
            assert _words_ok(p["lead"]) and _words_ok(p["quote"]), p["key"]
    assert " vs " not in PBL.ROW_FMT and "fills only if price comes down to it" in PBL.ROW_FMT
    for w in ("UNMEASURED", "display only", "🔴 outside Gajjala's playbook"):
        assert w in PBL.TITLE_FMT


@pytest.mark.parametrize("mod", ["chart_maps.gajjala_watch.pb_lines", "chart_maps.gajjala_watch.payload",
                                 "chart_maps.gajjala_watch.build", "chart_maps.gajjala.run", "chart_maps.gajjala.tab"])
def test_neg_import_no_cycle_fresh_interpreter(mod):
    env = dict(os.environ, PYTHONPATH=str(BACKEND), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-B", "-c", f"import {mod}"], cwd=str(BACKEND), env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
