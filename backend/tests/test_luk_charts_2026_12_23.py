"""🥇 Luk strategy charts — the pure chart block (SPEC lukcharts rev 2 §3.1 / §3.2 / §4.1, 2026-12-23).

Ajay 2026-12-23, verbatim: "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the
trend" · "I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that too with the
correct moving averages on the charts".

`luk.charts` over fixture facts / reads / bars (no Mongo, no provider): the rule averages per setup from the constants
BY NAME, levels only on the 5- / 1-minute frames and nearest the last close first [C4/C7], the hourly "at the flush"
words [C8], the menu labels [C13], the prior-close distance [C6], the board block's keys / axis / quoted path [C18],
the ONE `chart` key on both `tile_of`s, and the golden moved by `chart` leaves only [C1]. NEGATIVES: a missing / bad
fact draws nothing and says so; a long card never carries a short's lines nor the reverse; no level on the 60-min /
Daily frames; tier / context never a level; an off-bar mark dropped; the kill switch and a raising helper give today's
card; the block holds no bars / curves / blinker at any depth; a foreign golden leaf fails the drift pin; the source
types no `ema9…` literal and no period number.
"""
from __future__ import annotations

import ast
import copy
import json
import math
from pathlib import Path

import pytest

from chart_maps.gajjala import tab as GT
from chart_maps.luk import card_frames as LCF
from chart_maps.luk import charts as LCH
from chart_maps.luk import constants as LC
from chart_maps.luk import short_cards as SCD
from chart_maps.luk import tab as T
from tests import test_luk_tab as LTT
from tests import test_luk_tab_shorts_2026_12_22 as LTS

PR, ORH, IDP = LC.SETUPS
PBS, PAS = LC.LUK_SHORT_SETUPS
ALL_SETUPS = tuple(LC.SETUPS) + tuple(LC.LUK_SHORT_SETUPS)
FACTS = {"close": 10.0, "ema9": 10.8, "ema21": 11.2, "ema50": 11.3, "ema150": 12.0, "weekly_ema9": 9.0,
         "prev_high": 10.6, "prev_low": 10.1, "prev2_high": 10.9, "prev2_low": 9.8, "as_of": "2026-11-02",
         "adr20_pct": 6.2, "tier": "lag"}
HOURLY = {"ema9": 10.45, "ema21": 10.7, "bar_t": "2026-11-03 10:00", "at_flush": True}
CHARTS_SRC = Path(LCH.__file__).read_text(encoding="utf-8")
FRAMES_SRC = Path(LCF.__file__).read_text(encoding="utf-8")
BLOCK_KEYS = {"tf", "label", "default_tf", "own_title", "options", "order", "live_tfs", "axis", "curve_labels",
              "level_src", "lines", "bands", "markers", "legend", "as_of_text", "frames_path"}


def _bars(lo=10.0, hi=10.5, close=10.4, n=4):
    return [{"t": f"2026-11-03 09:{35 + 5 * i}", "o": lo, "h": hi, "l": lo, "c": close, "v": 1000} for i in range(n)]


def _doc(setup, facts=None, read=None, bars=None, sym="AAA"):
    r = read if read is not None else {"setup": setup, "state": "aplus", "trigger": 10.5, "stop": 10.0,
                                       "entry_bar_t": "2026-11-03 09:40", "facts": {"touch_bar_t": "2026-11-03 09:40"}}
    return {"date": "2026-11-03", "symbol": sym, "facts": dict(FACTS if facts is None else facts),
            "setups": {setup: r}, "tile": {"bars5": bars if bars is not None else _bars(), "curves5": [],
                                           "vol_avg5": None}}


def _block(setup, **kw):
    d = _doc(setup, **kw)
    return LCH.board_block(d, setup, d["setups"][setup], d["tile"]["bars5"])


def _count(o, key):
    if isinstance(o, dict):
        return (key in o) + sum(_count(v, key) for v in o.values())
    if isinstance(o, list):
        return sum(_count(v, key) for v in o)
    return 0


def _drop(o, key):
    if isinstance(o, dict):
        return {k: _drop(v, key) for k, v in o.items() if k != key}
    if isinstance(o, list):
        return [_drop(v, key) for v in o]
    return o


# ── the rule table, by name ────────────────────────────────────────────────────────────────────────────────────────
def test_rule_mas_are_the_constants_by_name():
    assert LCH.rule_mas(PR) == ((LCH.DAILY_TF, LC.LUK_PULLBACK_DAILY_EMA),) + tuple(
        (LCH.LB.HOURLY, p) for p in LC.LUK_HOURLY_EMAS)
    assert LCH.rule_mas(ORH) == () == LCH.rule_mas(IDP)
    assert LCH.rule_mas(PBS) == ((LCH.DAILY_TF, LC.LUK_SHORT_BREAK_EMA),) + tuple(
        (LCH.DAILY_TF, p) for p in LC.LUK_SHORT_PULLBACK_EMAS)
    assert LCH.rule_mas(PAS) == ((LCH.WEEKLY_TF, LC.LUK_WEEKLY_EMA),)
    assert LCH.rule_mas("junk") == ()


def test_tier_and_context_split_the_daily_spans_without_overlap():
    for s in ALL_SETUPS:
        rule, tier, ctx = set(LCH.rule_mas(s)), set(LCH.tier_mas(s)), set(LCH.context_mas(s))
        assert not (rule & tier) and not (rule & ctx) and not (tier & ctx)
        assert tier <= {(LCH.DAILY_TF, p) for p in LC.LUK_TIER_EMAS}
        assert {(LCH.DAILY_TF, p) for p in LCH.LD.EMA_SPANS} <= rule | tier | ctx
    assert LCH.tier_mas(PBS) == ((LCH.DAILY_TF, LC.LUK_TIER_EMAS[1]),)          # the 50 is the rule's own


def test_short_levels_three_lines_labelled_by_frame_and_period():
    out = LCH.levels(PBS, FACTS, tf="5m", ref_close=10.4)
    assert {ln["tone"] for ln in out} == {"ema" + str(LC.LUK_SHORT_BREAK_EMA)} | {
        "ema" + str(p) for p in LC.LUK_SHORT_PULLBACK_EMAS}
    by = {ln["tone"]: ln for ln in out}
    for tone, ln in by.items():
        v = FACTS[tone]
        assert ln["price"] == v and ln["text"] == GT._px(v) and ln["src"] == LCH.SRC == "luk_ma"
        assert ln["label"] == f"daily {tone[3:]} EMA {GT._px(v)}"


def test_C4_levels_nearest_the_last_close_first_else_the_table_order():
    facts = dict(FACTS, ema9=10.8, ema21=11.2, ema50=11.3)
    assert [ln["tone"] for ln in LCH.levels(PBS, facts, tf="5m", ref_close=10.4)] == ["ema9", "ema21", "ema50"]
    assert [ln["tone"] for ln in LCH.levels(PBS, facts, tf="5m", ref_close=None)] == ["ema50", "ema9", "ema21"]
    for bad in (float("nan"), 0, -1.0, "x"):
        assert [ln["tone"] for ln in LCH.levels(PBS, facts, tf="5m", ref_close=bad)] == ["ema50", "ema9", "ema21"]


def test_board_block_lines_are_nearest_the_last_drawn_bar_first():
    b = _block(PBS, bars=_bars(lo=10.0, hi=10.5, close=10.4))
    assert [ln["tone"] for ln in b["lines"]] == ["ema9", "ema21", "ema50"]


def test_pullback_reversal_daily_alone_without_hourly_three_with_it():
    one = LCH.levels(PR, FACTS, tf="5m", ref_close=10.4)
    assert [(ln["tone"], ln["label"]) for ln in one] == [("ema9", "daily 9 EMA 10.80")]
    three = LCH.levels(PR, FACTS, tf="5m", hourly=HOURLY, ref_close=10.4)
    assert len(three) == 3
    labels = {ln["label"] for ln in three}
    assert "hourly 9 EMA at the flush 10.45" in labels and "hourly 21 EMA at the flush 10.70" in labels
    asof = LCH.levels(PR, FACTS, tf="5m", hourly=dict(HOURLY, at_flush=False), ref_close=10.4)
    assert "hourly 9 EMA as of 10:00 10.45" in {ln["label"] for ln in asof}


def test_parabolic_reads_the_weekly_fact():
    out = LCH.levels(PAS, FACTS, tf="1m", ref_close=10.0)
    assert [(ln["tone"], ln["label"], ln["price"]) for ln in out] == [("ema9", "weekly 9 EMA 9.00", 9.0)]
    assert LCH.WEEKLY_KEY.format(period=LC.LUK_WEEKLY_EMA) == "weekly_ema9"
    assert LCH.levels(PAS, dict(FACTS, weekly_ema9=None), tf="1m") == []


def test_C13_menu_labels_frame_words_and_curve_labels():
    assert [o["label"] for o in LCH.options()] == ["Daily", "60-min", "5-min", "1-min"]
    assert [o["tf"] for o in LCH.options()] == list(LCH.FRAME_ORDER) == ["1d", "60m", "5m", "1m"]
    assert [LCH.frame_word(t) for t in ("1d", "1w", "60m", "5m", "1m")] == ["daily", "weekly", "hourly", "5-min",
                                                                            "1-min"]
    assert LCH.curve_labels("60m") == {"ema9": "hourly 9 EMA", "ema21": "hourly 21 EMA"}
    assert LCH.curve_labels("5m") == {"ema9": "5-min 9 EMA", "ema21": "5-min 21 EMA"}


def test_C6_distance_reads_the_prior_close_not_the_last_bar():
    facts = dict(FACTS, close=11.0, ema50=11.3)
    b = _block(PBS, facts=facts, bars=_bars(lo=11.4, hi=11.6, close=11.5))          # last bar OVER the 50
    row = next(i for i in b["legend"] if i["key"] == "1d_ema50")
    pct = abs(11.0 / 11.3 - 1) * 100
    assert row["dist_text"] == f"prior close {pct:.1f}% under it" and row["role"] == LCH.ROLE_RULE
    over = next(i for i in _block(PBS, facts=dict(FACTS, close=12.0))["legend"] if i["key"] == "1d_ema50")
    assert over["dist_text"].startswith("prior close ") and over["dist_text"].endswith("% over it")


def test_default_tf_and_own_title():
    assert LCH.default_tf(PAS) == LC.LUK_PARABOLIC_TRIGGER_FRAME == "1m"
    assert LCH.default_tf(PBS) == LC.LUK_SHORT_TRIGGER_FRAME
    assert all(LCH.default_tf(s) == "5m" for s in LC.SETUPS)
    assert "1-min" in _block(PAS)["own_title"] and "5-min" in _block(PR)["own_title"]


def test_board_block_keys_axis_and_frames():
    bars = _bars()
    b = _block(PR, bars=bars)
    assert set(b) == BLOCK_KEYS
    assert b["tf"] == "5m" and b["label"] == "5-min" and b["live_tfs"] == list(LCH.MINUTE_TFS)
    assert b["order"] == list(LCH.FRAME_ORDER) and b["level_src"] == LCH.SRC
    ax = b["axis"]
    assert ax["frame_min"] == 5 and ax["from_et"] == "04:00" and len(ax["x"]) == len(bars)
    assert b["as_of_text"] == "daily and weekly EMAs as of the close of 2026-11-02"
    assert b["curve_labels"] == LCH.curve_labels("5m")
    assert b["markers"] == [{"date": "2026-11-03 09:40", "kind": LCH.FLUSH_MARK_KIND}]


def test_C18_frames_path_is_quoted_under_the_route():
    p = LCH.frames_path("BRK.B", PBS)
    assert p == f"{LCF.API_BASE}/BRK.B?setup={PBS}" and p.startswith(LCF.API_BASE + "/")
    assert LCH.frames_path("A/B", "x y&z") == f"{LCF.API_BASE}/A%2FB?setup=x%20y%26z"
    assert _block(PR)["frames_path"] == f"{LCF.API_BASE}/AAA?setup={PR}"


def test_legend_order_roles_and_words():
    items = LCH.legend(PR, FACTS)
    assert [(i["key"], i["role"]) for i in items] == [
        ("1d_ema9", "rule"), ("60m_ema9", "rule"), ("60m_ema21", "rule"), ("1d_ema50", "tier"),
        ("1d_ema150", "tier"), ("1d_ema21", "context")]
    assert items[1]["text"] == "hourly 9 EMA — on the 60-min frame" and items[1]["dist_text"] is None
    assert items[0]["text"] == "daily 9 EMA 10.80" and items[0]["dist_text"] == "prior close 7.4% under it"
    with_h = {i["key"]: i for i in LCH.legend(PR, FACTS, hourly=HOURLY)}
    assert with_h["60m_ema9"]["text"] == "hourly 9 EMA at the flush 10.45" and with_h["60m_ema9"]["dist_text"] is None


def test_setup_own_legend_lines():
    orh = LCH.legend(ORH, FACTS, read={"trigger": 10.55})[-1]
    assert orh["text"] == (f"first {LC.LUK_ORH_CANDLE_MIN}-minute candle high 10.55 = the trigger · "
                           f"{LC.LUK_ORH_SWITCH_MIN}-minute candles from 09:35 ET")
    assert LCH.legend(ORH, FACTS)[-1]["key"] != ORH                                   # no trigger → no row
    idp = LCH.legend(IDP, FACTS)[-1]
    assert idp["text"] == "yesterday 10.10–10.60 inside the day before 9.80–10.90"
    pas = LCH.legend(PAS, FACTS)[-1]
    assert pas["key"] == "1m_vwap" and pas["tone"] == "vwap" and pas["text"] == "anchored VWAP — on the 1-min frame"


def test_ORH_marks_on_the_first_regular_candle_of_each_minute_frame():
    b5 = [{"t": "2026-11-03 09:35"}, {"t": "2026-11-03 09:40"}]
    b1 = [{"t": "2026-11-03 09:31"}, {"t": "2026-11-03 09:32"}]
    m5 = LCH.setup_marks(ORH, {}, b5, tf="5m", session="2026-11-03")
    m1 = LCH.setup_marks(ORH, {}, b1, tf="1m", session="2026-11-03")
    assert m5 == [{"date": "2026-11-03 09:35", "kind": "orb_up", "label": "ORH"}]
    assert m1 == [{"date": "2026-11-03 09:31", "kind": "orb_up", "label": "ORH"}]
    assert LCH.setup_marks(ORH, {}, [{"t": "2026-11-03 10:00"}], tf="60m", session="2026-11-03") == []


def test_inside_day_band_and_context_lines_on_the_minute_frames():
    assert LCH.setup_bands(IDP, FACTS, tf="5m") == [{"kind": "neutral", "lo": 10.1, "hi": 10.6,
                                                     "label": "yesterday 10.10–10.60"}]
    lines = LCH.setup_lines(IDP, FACTS, tf="1m")
    assert [(ln["label"], ln["ctx"], ln["src"]) for ln in lines] == [("day-before high 10.90", True, LCH.SRC),
                                                                     ("day-before low 9.80", True, LCH.SRC)]


def test_relabel_copies_and_keeps_values():
    curves = [{"tone": "ema9", "label": "9 EMA", "values": [1.0]}, {"tone": "vwap", "label": "VWAP", "values": [2.0]}]
    out = LCH.relabel(curves, "1m")
    assert out[0] == {"tone": "ema9", "label": "1-min 9 EMA", "values": [1.0]} and out[1] == curves[1]
    assert curves[0]["label"] == "9 EMA"


def test_a_constant_moves_the_drawing(monkeypatch):
    other = next(p for p in LCH.LD.EMA_SPANS if p != LC.LUK_SHORT_BREAK_EMA and p not in LC.LUK_SHORT_PULLBACK_EMAS)
    monkeypatch.setattr(LC, "LUK_SHORT_BREAK_EMA", other)
    tones = [ln["tone"] for ln in LCH.levels(PBS, FACTS, tf="5m")]
    assert tones[0] == f"ema{other}" and "ema50" not in tones
    assert any(ln["label"].startswith(f"daily {other} EMA") for ln in LCH.levels(PBS, FACTS, tf="5m"))


# ── the tile key ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_tile_of_long_serves_chart_and_every_other_key_is_unchanged(monkeypatch):
    d = _doc(PR)
    on = T.tile_of(copy.deepcopy(d), PR, caps={})
    assert set(on["chart"]) == BLOCK_KEYS
    monkeypatch.setattr(LCH, "CHARTS_ON", False)
    off = T.tile_of(copy.deepcopy(d), PR, caps={})
    assert off["chart"] is None
    assert {k: v for k, v in on.items() if k != "chart"} == {k: v for k, v in off.items() if k != "chart"}
    assert "chart" not in T.PAYLOAD_KEYS


def test_tile_of_short_serves_chart_and_every_other_key_is_unchanged(monkeypatch):
    d = _doc(PBS)
    on = SCD.tile_of(copy.deepcopy(d), PBS, caps={})
    assert set(on["chart"]) == BLOCK_KEYS and on["chart"]["default_tf"] == LC.LUK_SHORT_TRIGGER_FRAME
    monkeypatch.setattr(LCH, "CHARTS_ON", False)
    off = SCD.tile_of(copy.deepcopy(d), PBS, caps={})
    assert off["chart"] is None
    assert {k: v for k, v in on.items() if k != "chart"} == {k: v for k, v in off.items() if k != "chart"}


def test_the_board_carries_one_chart_per_card_on_long_and_short_subs():
    for out in (LTT._build(), LTS._build()):
        assert out["tiles"] and all(isinstance(t.get("chart"), dict) for t in out["tiles"])
        assert set(out) == set(T.PAYLOAD_KEYS)


# ── the golden [C1] ────────────────────────────────────────────────────────────────────────────────────────────────
def test_luk_golden_moved_only_by_the_chart_key():
    golden = json.loads(LTT.GOLDEN.read_text(encoding="utf-8"))
    fresh = json.loads(LTT._golden_text())
    assert _drop(fresh, "chart") == _drop(golden, "chart")


def test_luk_golden_carries_one_chart_leaf_per_card():
    golden = json.loads(LTT.GOLDEN.read_text(encoding="utf-8"))
    n_tiles = sum(len(b.get("tiles") or []) for b in golden.values() if isinstance(b, dict))
    assert n_tiles and _count(golden, "chart") == n_tiles
    assert _count(golden, "ema_blink") == n_tiles


def test_NEGATIVE_a_foreign_leaf_fails_the_chart_drift_pin():
    golden = json.loads(LTT.GOLDEN.read_text(encoding="utf-8"))
    moved = json.loads(json.dumps(golden))
    moved["default"]["tiles"][0]["chart"] = {"tf": "moved"}
    assert _drop(moved, "chart") == _drop(golden, "chart")
    moved["default"]["tiles"][0]["symbol"] = "ZZZZ"
    assert _drop(moved, "chart") != _drop(golden, "chart")


# ── NEGATIVES ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("bad", [None, float("nan"), 0, -1.0, float("inf"), "x", True])
def test_NEGATIVE_a_missing_or_bad_daily_fact_draws_no_line_and_says_so(bad):
    facts = dict(FACTS, ema50=bad)
    assert "ema50" not in {ln["tone"] for ln in LCH.levels(PBS, facts, tf="5m", ref_close=10.4)}
    row = next(i for i in LCH.legend(PBS, facts) if i["key"] == "1d_ema50")
    assert row["text"] == "daily 50 EMA — no value on file" and row["dist_text"] is None


def test_NEGATIVE_no_prior_close_no_distance_anywhere():
    for s in ALL_SETUPS:
        assert all(i["dist_text"] is None for i in LCH.legend(s, {k: v for k, v in FACTS.items() if k != "close"}))


def test_NEGATIVE_empty_facts_no_level_no_band_one_pending_row():
    for s in ALL_SETUPS:
        assert LCH.levels(s, {}, tf="5m", hourly=HOURLY) == [] or s == PR
        assert LCH.setup_bands(s, {}, tf="5m") == [] and LCH.setup_lines(s, {}, tf="5m") == []
        assert LCH.legend(s, {}) == [{"key": "pending", "tone": None, "text": LCH.LD.PENDING_TEXT, "dist_text": None,
                                      "role": None}]
    b = _block(PBS, facts={})
    assert b["lines"] == [] and b["bands"] == [] and b["as_of_text"] is None
    assert [i["key"] for i in b["legend"]] == ["pending"]
    assert [ln["tone"] for ln in LCH.levels(PR, {}, tf="5m", hourly=HOURLY)] == ["ema9", "ema21"]   # hourly only


def test_NEGATIVE_a_long_card_never_carries_a_short_line_and_the_reverse():
    for s in LC.SETUPS:
        for tf in LCH.LEVEL_FRAMES:
            out = LCH.levels(s, FACTS, tf=tf, hourly=HOURLY)
            assert "ema50" not in {ln["tone"] for ln in out}
            assert not any("weekly" in ln["label"] for ln in out)
    for s in LC.LUK_SHORT_SETUPS:
        for tf in LCH.LEVEL_FRAMES:
            assert not any("hourly" in ln["label"] for ln in LCH.levels(s, FACTS, tf=tf, hourly=HOURLY))


@pytest.mark.parametrize("tf", ["60m", "1d", "1w", "junk"])
def test_NEGATIVE_C7_no_level_on_a_multi_day_frame(tf):
    for s in ALL_SETUPS:
        assert LCH.levels(s, FACTS, tf=tf, hourly=HOURLY, ref_close=10.0) == []
        assert LCH.setup_lines(s, FACTS, tf=tf) == [] and LCH.setup_bands(s, FACTS, tf=tf) == []


def test_NEGATIVE_tier_and_context_averages_are_never_a_level():
    for s in ALL_SETUPS:
        rule_tones = {f"ema{p}" for _f, p in LCH.rule_mas(s)}
        for tf in LCH.LEVEL_FRAMES:
            got = {(ln["tone"], ln["label"].split(" ")[0]) for ln in LCH.levels(s, FACTS, tf=tf, hourly=HOURLY)}
            assert {t for t, _w in got} <= rule_tones
            rule_words = {(f"ema{p}", LCH.frame_word(f)) for f, p in LCH.rule_mas(s)}
            assert got <= rule_words


def test_NEGATIVE_an_off_bar_mark_draws_nothing():
    read = {"facts": {"touch_bar_t": "2026-11-03 11:11"}}
    assert LCH.setup_marks(PR, read, _bars(), tf="5m", session="2026-11-03") == []
    assert LCH.setup_marks(PBS, read, _bars(), tf="5m", session="2026-11-03") == []
    assert LCH.setup_marks(IDP, {"facts": {"touch_bar_t": "2026-11-03 09:40"}}, _bars(), tf="5m",
                           session="2026-11-03") == []
    assert LCH.setup_marks(ORH, {}, _bars(), tf="5m", session="not-a-date") == []


@pytest.mark.parametrize("facts", [dict(FACTS, prev_low=None), dict(FACTS, prev_high=float("nan")),
                                   dict(FACTS, prev_low=10.6, prev_high=10.6), dict(FACTS, prev_low=11.0)])
def test_NEGATIVE_inside_band_absent_when_a_fact_is_missing_or_low_not_under_high(facts):
    assert LCH.setup_bands(IDP, facts, tf="5m") == []
    assert LCH.setup_bands(PR, FACTS, tf="5m") == []


def test_NEGATIVE_ma_value_never_computes_or_guesses():
    assert LCH.ma_value(FACTS, LCH.DAILY_TF, 20) is None                            # not a span the facts hold
    assert LCH.ma_value(dict(FACTS, weekly_ema21=5.0), LCH.WEEKLY_TF, 21) is None    # not the weekly rule's span
    assert LCH.ma_value(FACTS, "60m", 9) is None and LCH.ma_value(FACTS, "60m", 9, HOURLY) == 10.45
    assert LCH.ma_value(FACTS, "5m", 9) is None and LCH.ma_value(None, "1d", 9) is None


def test_NEGATIVE_axis_only_on_a_minute_frame_with_bars():
    assert LCH.axis_of("2026-11-03", "60m", _bars()) is None and LCH.axis_of("2026-11-03", "1d", _bars()) is None
    assert LCH.axis_of("2026-11-03", "5m", []) is None and LCH.axis_of("junk", "5m", _bars()) is None


def test_NEGATIVE_kill_switch_and_a_raising_helper_give_todays_card(monkeypatch):
    d = _doc(PR)
    monkeypatch.setattr(LCH, "CHARTS_ON", False)
    assert _block(PR) is None
    monkeypatch.setattr(LCH, "CHARTS_ON", True)
    monkeypatch.setattr(LCH, "legend", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert _block(PR) is None
    t = T.tile_of(copy.deepcopy(d), PR, caps={})
    assert t["chart"] is None and t["symbol"] == "AAA" and t["bars"] and t["lines"]
    s = SCD.tile_of(_doc(PBS), PBS, caps={})
    assert s["chart"] is None and s["symbol"] == "AAA"


def test_NEGATIVE_the_block_holds_no_bars_curves_or_blinker_at_any_depth():
    for s in ALL_SETUPS:
        b = _block(s)
        for k in ("bars", "curves", "ema_blink", "bars5", "curves5"):
            assert _count(b, k) == 0, (s, k)


def test_NEGATIVE_every_served_word_passes_the_package_guards():
    words = []
    for s in ALL_SETUPS:
        b = _block(s)
        words += [ln["label"] for ln in b["lines"]] + [i["text"] for i in b["legend"]] + [b["own_title"]]
        words += [i["dist_text"] for i in b["legend"] if i["dist_text"]]
    words += [LCH.HOURLY_FLUSH_LABEL, LCH.HOURLY_ASOF_LABEL, LCF.NO_READ_TEXT, LCF.EMPTY_TEXT, LCF.FAULT_TEXT]
    assert words and not any(LTT.BWORD.search(w) or LTT.EDGE.search(w) for w in words)


# ── source [C12] ───────────────────────────────────────────────────────────────────────────────────────────────────
def _consts(src: str):
    from tests.test_luk_source_guard import _docstring_ids
    tree = ast.parse(src)
    docs = _docstring_ids(tree)
    strs = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]
    nums = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))
            and not isinstance(n.value, bool)]
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    return strs, nums, names


@pytest.mark.parametrize("src", [CHARTS_SRC, FRAMES_SRC], ids=["charts", "card_frames"])
def test_source_types_no_average_name_and_no_period_number(src):
    import re
    strs, nums, _names = _consts(src)
    assert not [s for s in strs if re.search(r"\bema(9|21|50|150)\b", s)]
    assert not {9, 21, 50, 150, 130} & {n for n in nums if isinstance(n, int) or float(n).is_integer()}


def test_card_frames_source_reads_without_writing():
    _strs, _nums, names = _consts(FRAMES_SRC)
    assert "use_cache=False" in FRAMES_SRC
    for bad in ("_mongo_put_day", "load_intraday", "fetch_frame", "load_prices"):
        assert bad not in names and bad not in FRAMES_SRC, bad


def test_NEGATIVE_the_source_pins_bite():
    strs, nums, names = _consts('X = "ema50"\nY = 130\nfrom daytrading import data\ndata._mongo_put_day(1)\n')
    assert "ema50" in strs and 130 in nums and "_mongo_put_day" in names
    assert not math.isnan(float(len(strs)))
