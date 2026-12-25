"""🥇 Luk ↓ shorts — the served short cards and the route's `side` (BUILD SPEC luk-shorts §3.7, package F, 2026-12-22).

Ajay 2026-12-22 (the video -XRflzsd2H0): "Luk has a new video now can you check if he has any new fórmulas or updates
and update our tab please i think he is also shorting stocks now not just bullish". His answers: "Build the short
section, display only? [yes]" · "Allow ETFs on the short side, like SOXS, GLD and SLV? [yes]".

`luk.tab.build("shorts")` over the test_luk_tab fixture store + short read docs (the store's `short_reads` is patched on
the instance, so the cases run with or without the store package's method): the tiles, their order, labels, lines,
markers, chips (the vehicle chip on SOXX, the inverse chip on SOXS [C14]), the ended fold, the four counts_text shapes
[C9] with the cover numbers from the pass doc's `shorts` block and the constants by name, the focus pick, `side`
reaching the 🏁 block. NEGATIVES: no short card under a long sub and the long subs deep-equal with and without short
reads; no BUY on a short line; `live_level` / `live_fold` None on every short tile; nothing read → `tiles == []` and a
counts sentence that never says "no shorts"; PAYLOAD_KEYS unchanged; the two contract-pinned lines of `build` [P2];
"sells nothing" nowhere; no b-word / "edge" on the short sub; a raising short read or a store with no short handle
still serves the board.
"""
from __future__ import annotations

import copy
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LG
from chart_maps.luk import run as LR
from chart_maps.luk import short_cards as SCD
from chart_maps.luk import tab as T
from chart_maps.luk import tiers as TI
from tests.test_luk_tab import (BWORD, EDGE, NOW, PASS_AT, S, _bars, _crit, _pass_body, _walk, fixture_store)

SHORT = LC.LUK_SHORT_SUB
PB_, PA_ = LC.LUK_SHORT_SETUPS                                   # pullback_short, parabolic_short
TAB_SRC = Path(T.__file__).read_text(encoding="utf-8")
SHORTS_BLOCK = {"on": True, "etf": 5, "universe_n": 5505, "facts_n": 659, "pool_n": 140, "candidates_n": 68,
                "cut_n": 43, "parabolic_n": 0, "read_n": 25, "states": {}, "aplus": 1, "alerts": {}, "bars": {},
                "ledger": None, "budget_s": 30.0, "wall_s": 4.2, "skipped": None}


def _sread(setup, state, **kw):
    return {"setup": setup, "side": "short", "state": state, "reason": kw.get("reason", ""),
            "frame": kw.get("frame", "5m"), "trigger": kw.get("trigger"), "stop": kw.get("stop"),
            "stop_src": "hod", "hod": kw.get("stop"), "risk_pct": kw.get("risk_pct"), "r_usd": kw.get("r_usd"),
            "entry_bar_t": kw.get("entry_bar_t"), "as_of_bar_t": "2026-11-03 10:10",
            "criteria": kw.get("criteria", [_crit("trigger_break")]), "listed_why": kw.get("listed_why"),
            "facts": {"gap_pct": kw.get("gap"), "touch_ema": kw.get("touch_ema"), "touch_bar_t": kw.get("touch"),
                      "vwap": None, "ext_w9_adr": kw.get("ext"), "fb9": kw.get("fb9", False),
                      "was_parabolic": kw.get("was_parabolic", False), "window_text": "his first 60 minutes",
                      "frame_text": "5-minute candle"}}


def _sdoc(sym, setups, **kw):
    return {"_id": f"{S.isoformat()}|{sym}", "date": S.isoformat(), "symbol": sym, "at": PASS_AT,
            "updated_at": PASS_AT, "as_of_bar_t5": "2026-11-03 10:10",
            "setups": {**{s: _sread(s, "none") for s in LC.LUK_SHORT_SETUPS}, **setups},
            "facts": {"adr20_pct": kw.get("adr", 2.1), "tier": kw.get("tier", "lag"), "px_vol": kw.get("px_vol"),
                      "failed_breakout_date": kw.get("fb_date"), "ext_w9_adr": kw.get("ext")},
            "tile": {"bars5": _bars(), "curves5": [], "vol_avg5": None}, "screens_rank": {},
            "tier": kw.get("tier", "lag"), "cap_text": kw.get("cap_text", "$12.0B"), "side": "short",
            "chg_pct": -1.2, "etf": kw.get("etf", False), "vehicle": kw.get("vehicle"),
            "inverse_of": kw.get("inverse_of")}


FIFTY_WHY = "trigger 30.00 is at or over the daily 50 EMA 29.50 — not under the level it lost"


def _short_reads():
    return [
        _sdoc("SOXX", {PB_: _sread(PB_, "aplus", trigger=230.0, stop=233.0, risk_pct=1.3, r_usd=3.0,
                                   entry_bar_t="2026-11-03 09:45", gap=1.24, touch_ema="9",
                                   touch="2026-11-03 09:40", fb9=True)},
              etf=True, vehicle="SOXS", px_vol=600_000_000, fb_date="2026-10-05"),
        _sdoc("SOXS", {PB_: _sread(PB_, "forming", trigger=20.0, stop=20.6, risk_pct=3.0, r_usd=0.6,
                                   touch_ema="21", touch="2026-11-03 09:50")},
              etf=True, inverse_of="SOXX", px_vol=150_000_000),
        _sdoc("GLD", {PA_: _sread(PA_, "triggered", frame="1m", trigger=400.0, stop=404.0, risk_pct=1.0, r_usd=4.0,
                                  entry_bar_t="2026-11-03 09:42", gap=0.8, ext=10.68, was_parabolic=True)},
              etf=True, ext=10.68),
        _sdoc("HHH", {PB_: _sread(PB_, "stopped", trigger=50.0, stop=51.0, risk_pct=2.0, r_usd=1.0,
                                  entry_bar_t="2026-11-03 09:50")}),
        _sdoc("III", {PB_: _sread(PB_, "listed", trigger=30.0, stop=30.9, risk_pct=3.0, r_usd=0.9,
                                  entry_bar_t="2026-11-03 09:35", listed_why=FIFTY_WHY)}),
        _sdoc("AAA", {PB_: _sread(PB_, "listed", trigger=12.0, stop=12.5, risk_pct=4.2, r_usd=0.5,
                                  entry_bar_t="2026-11-03 09:40", listed_why=FIFTY_WHY)}),
        _sdoc("JJJ", {}),                                                       # both none — never carded
    ]


def _store(*, short_docs=None, shorts=SHORTS_BLOCK, passes=True, **kw):
    st = fixture_store(passes=False, **kw)
    if passes:
        body = _pass_body()
        if shorts is not None:
            body["shorts"] = copy.deepcopy(shorts)
        st.record_pass(S, PASS_AT, body)
    docs = _short_reads() if short_docs is None else short_docs
    st.short_reads = lambda session, _d=docs: [d for d in _d if d.get("date") == session.isoformat()]
    return st


def _build(sub=SHORT, store=None, **kw):
    return T.build(sub, now=NOW, store=store or _store(), **kw)


def _cover(b=SHORTS_BLOCK):
    cut = (f" ({b['cut_n']} over the {LC.LUK_SHORT_SHORTLIST_MAX}-name cap not read)" if b["cut_n"] > 0 else "")
    return (f"last pass: {b['read_n']} read of {b['candidates_n']} names passing a daily short test{cut} · "
            f"{b['parabolic_n']} at or over {LC.LUK_PARABOLIC_ADR_MULT:g}× the weekly {LC.LUK_WEEKLY_EMA} EMA · daily "
            f"facts on file for {b['facts_n']} of {b['universe_n']} names ({LC.LUK_DAILY_MAX_NEW_PER_PASS} new a "
            "pass) — a name is judged only once its facts are in")


def _tile(out, sym):
    return next(t for t in out["tiles"] if t["symbol"] == sym)


# ── the short sub ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_short_sub_serves_both_setups_in_one_list_in_the_served_order():
    out = _build()
    assert out["sub"] == SHORT == "shorts"
    assert [(t["symbol"], t["setup"], t["state"]) for t in out["tiles"]] == [
        ("SOXX", PB_, "aplus"), ("GLD", PA_, "triggered"), ("SOXS", PB_, "forming"),
        ("AAA", PB_, "listed"), ("III", PB_, "listed")]                  # listed: the newest breakdown first
    assert out["order_note"] == SCD.ORDER_NOTE != T.ORDER_NOTE
    assert out["counts_legend"] == SCD.legend()
    assert [r["key"] for r in out["counts_legend"]] == list(T.TILE_STATES) + ["late"]
    assert "JJJ" not in {t["symbol"] for t in out["tiles"]}                 # NEGATIVE: a none read is never carded


def test_the_short_tile_carries_the_long_tile_keys_plus_its_side():
    long_keys = set(_build("pullback_reversal")["tiles"][0])
    for t in _build()["tiles"]:
        assert set(t) == long_keys | {"side", "side_text", "setup_label"}
        assert t["side"] == "short" and t["side_text"] == "↓ short"
    s = _tile(_build(), "SOXX")
    assert s["setup_label"] == "↘️ Pullback short" and _tile(_build(), "GLD")["setup_label"] == "🎢 Parabolic short"
    assert s["state_label"] == "A+ short — broke down on the latest candle"
    assert s["trigger_text"] == "trigger 230.00 · broke down on the 5-minute candle closing 09:45 ET"
    assert s["stop_text"] == "stop 233.00 (+1.3% above) · R $3.00"
    assert _tile(_build(), "SOXS")["trigger_text"] == "trigger 20.00"
    assert _tile(_build(), "SOXS")["state_label"] == "forming — waiting for the breakdown"
    assert _tile(_build(), "III")["state_label"] == "listed — not an A+" and _tile(_build(), "III")["why"] == FIFTY_WHY
    assert s["gajjala"] == {"setup": PB_, "state": "aplus"} and s["href"] == "/sepa/SOXX?tab=supply"


def test_the_lines_say_short_never_buy():
    out = _build()
    s = _tile(out, "SOXX")
    assert s["lines"] == [{"price": 230.0, "label": "SHORT < 230.00", "tone": "buy", "text": "230.00"},
                          {"price": 233.0, "label": "STOP 233.00", "tone": "stop", "text": "233.00"}]
    assert _tile(out, "GLD")["lines"][0]["label"] == "SHORT < 400.00"
    assert _tile(out, "SOXS")["lines"][0]["label"] == "TRIGGER 20.00"              # forming: a level, not an entry
    assert _tile(out, "III")["lines"][0]["label"] == "TRIGGER 30.00"               # listed: a level, not an entry
    every = out["tiles"] + out["ended"]["tiles"]
    assert every and not any("BUY" in ln["label"] for t in every for ln in t["lines"])     # NEGATIVE


def test_the_marker_is_a_sell_tag_on_a_served_bar_only():
    out = _build()
    assert _tile(out, "SOXX")["markers"] == [{"date": "2026-11-03 09:45", "kind": "sell", "label": "short"}]
    assert _tile(out, "GLD")["markers"] == []                       # NEGATIVE: a 1-minute stamp has no 5-minute bar
    assert _tile(out, "SOXS")["markers"] == [] and _tile(out, "III")["markers"] == []   # forming / listed: none
    assert out["ended"]["tiles"][0]["markers"] == [{"date": "2026-11-03 09:50", "kind": "sell", "label": "short"}]


def test_the_chips_vehicle_on_soxx_inverse_on_soxs_and_the_short_words():
    out = _build()
    s, i, g = _tile(out, "SOXX")["chips"], _tile(out, "SOXS")["chips"], _tile(out, "GLD")["chips"]
    assert set(s) == {"tier_text", "adr_text", "cap_text", "px_vol_text", "window_text", "gap_text", "ext_text",
                      "fb9_text", "parabolic_text", "rally_text", "vehicle_text", "inverse_text"}
    assert s["vehicle_text"] == ("his vehicle: SOXS — the inverse ETF he buys instead of shorting this chart "
                                 "(2:18:31, 2:21:05)")
    assert LC.LUK_SHORT_VEHICLES["SOXX"] == "SOXS"
    assert i["inverse_text"] == ("inverse ETF of SOXX — he BUYS this to be short SOXX (2:21:05); a short on THIS chart "
                                 "is a bet that SOXX rises · carded by your answer of 2026-12-22")
    assert s["inverse_text"] is None and i["vehicle_text"] is None                  # NEGATIVE: each on its own chart
    assert g["vehicle_text"] is None and g["inverse_text"] is None                  # NEGATIVE: GLD has neither
    assert s["gap_text"] == "gap up 1.2% — he prefers a gap up for shorts (1:27:54)"
    assert s["rally_text"] == "rallied into the daily 9 EMA at 09:40 ET"
    assert i["rally_text"] == "rallied into the daily 21 EMA at 09:50 ET"
    assert s["fb9_text"] == ("failed breakout 10-05, now into the falling 9 EMA — his Oct 5 short (2:00:58) · the "
                             "breakout test is ours")
    assert s["ext_text"] is None and s["parabolic_text"] is None                    # NEGATIVE: pullback, no run
    assert g["ext_text"] == (f"10.7× its daily range above the weekly {LC.LUK_WEEKLY_EMA} EMA — the "
                             f"{LC.LUK_PARABOLIC_ADR_MULT:g}× mark is from ONE gold trade (0:09:18)")
    assert g["parabolic_text"] == ("after a parabolic run — a failed rally here is what he calls a fake-out / UTAD "
                                   "(0:27:46) · his eye, not computed")
    assert s["tier_text"] == TI.tier_text("lag") and s["px_vol_text"] == TI.px_vol_text(600_000_000)
    assert i["px_vol_text"] == TI.px_vol_text(150_000_000) and s["px_vol_text"] != i["px_vol_text"]
    assert s["adr_text"] == T.adr_text(2.1) and s["cap_text"] == "$12.0B"


def test_the_vehicle_and_inverse_chips_come_from_the_constants_when_the_doc_has_none():
    docs = [_sdoc("SOXX", {PB_: _sread(PB_, "forming", trigger=230.0, stop=233.0)}),
            _sdoc("SOXS", {PB_: _sread(PB_, "forming", trigger=20.0, stop=20.6)})]
    out = _build(store=_store(short_docs=docs))
    assert _tile(out, "SOXX")["chips"]["vehicle_text"].startswith("his vehicle: SOXS — ")
    assert _tile(out, "SOXS")["chips"]["inverse_text"].startswith("inverse ETF of SOXX — ")


def test_the_stopped_short_folds_under_the_cards_with_the_short_words():
    out = _build()
    assert "HHH" not in {t["symbol"] for t in out["tiles"]}
    e = out["ended"]
    assert set(e) == set(T.ENDED_KEYS) and e["n"] == 1
    h = e["tiles"][0]
    assert (h["symbol"], h["state"], h["ended"], h["ended_why"]) == ("HHH", "stopped", True, LG.EXITS[0])
    assert h["ended_text"] == ("🏁 ended — a closed bar after the trigger traded at or over the stop 51.00 (the high "
                               "of day)")
    assert e["head_text"] == "ended today — stopped at the high of day (the short stop)"
    assert "closed below" not in e["head_text"]                                     # NEGATIVE: the long exit words
    assert all(t["ended"] is False for t in out["tiles"])
    sub = next(s for s in out["subs"] if s["key"] == SHORT)
    assert sub["n"] == len(out["tiles"]) == 5
    assert sub["title"] == SCD.TITLE + T.ENDED_SUB_TAIL.format(n=1)


def test_NEGATIVE_no_short_tile_serves_a_live_level_or_a_live_fold():
    out = _build()
    every = out["tiles"] + out["ended"]["tiles"]
    assert len(every) == 6
    for t in every:
        assert t["live_level"] is None and t["live_fold"] is None, t["symbol"]
        assert t["not_rung_text"] is None and t["ema_blink"] is None and t["trade_text"] is None


# ── counts_text: the four shapes [C9] ─────────────────────────────────────────────────────────────────────────────
def test_counts_text_with_cards_is_the_counts_and_the_cover_sentence():
    out = _build()
    assert out["counts_text"] == ("1 A+ short · 1 broke down earlier · 1 forming · 2 listed · 1 stopped — recorded in "
                                  "shadow, never sent · " + _cover())
    assert "(43 over the 25-name cap not read)" in out["counts_text"]
    # RE-PINNED 2026-12-25 (Dot review): the dict was the long side's copy; it is the short setups' own now
    assert {k: out["counts"][k] for k in T.COUNT_STATES} == {"aplus": 1, "triggered": 1, "forming": 1, "listed": 2,
                                                             "stopped": 1, "none": 8}
    assert out["counts"]["screened"] is None and out["counts"]["shortlist"] is None
    assert _build("pullback_reversal")["counts"]["screened"] == 1200            # NEGATIVE: the long side keeps its own


def test_counts_text_with_a_block_and_no_card_is_the_cover_sentence():
    out = _build(store=_store(short_docs=[]))
    assert out["tiles"] == [] and out["ended"]["n"] == 0
    assert out["counts_text"] == "no short card — " + _cover()
    b = dict(SHORTS_BLOCK, cut_n=0)
    out = _build(store=_store(short_docs=[], shorts=b))
    assert out["counts_text"] == "no short card — " + _cover(b) and "cap not read" not in out["counts_text"]


def test_counts_text_with_no_block_says_nothing_was_read():
    out = _build(store=_store(short_docs=[], shorts=None))
    assert out["tiles"] == [] and out["counts_text"] == SCD.NOT_RUN_TEXT
    assert out["counts_text"] == "nothing read yet — no 🥇 pass has run the short step this session"
    out = _build(store=_store(short_docs=[], passes=False))
    assert out["counts_text"] == SCD.NOT_RUN_TEXT


def test_counts_text_on_a_skipped_step_says_why():
    b = dict(SHORTS_BLOCK, skipped=LR.SKIP_SHORTS_SYMBOLS)
    out = _build(store=_store(short_docs=[], shorts=b))
    assert out["counts_text"] == ("the short step did not run on the last pass — a hand-run pass on a few named "
                                  "symbols, which skips the short step")
    assert SCD.counts_text([], {"skipped": True}) == ("the short step did not run on the last pass — "
                                                      + SCD.SKIPPED_WHY_NONE)


def test_the_skip_words_cover_exactly_the_three_codes_of_the_pass():
    assert set(SCD.SKIPPED_WHY) == {LR.SKIP_SHORTS_OFF, LR.SKIP_SHORTS_SYMBOLS, LR.SKIP_SHORTS_ERROR}
    assert SCD.counts_text([], {"skipped": LR.SKIP_SHORTS_OFF}) == ("the short step did not run on the last pass — "
                                                                    "the short step is switched off")
    assert SCD.counts_text([], {"skipped": LR.SKIP_SHORTS_ERROR}) == ("the short step did not run on the last pass — "
                                                                      "it hit an error (the long cards still ran)")


@pytest.mark.parametrize("code", [LR.SKIP_SHORTS_OFF, LR.SKIP_SHORTS_SYMBOLS, LR.SKIP_SHORTS_ERROR, "boom_x9"])
def test_NEGATIVE_no_raw_skip_code_reaches_his_surface(code):
    b = dict(SHORTS_BLOCK, skipped=code)
    txt = _build(store=_store(short_docs=[], shorts=b))["counts_text"]
    assert txt != SCD.SKIPPED_TEXT.format(why=code) and "LUK_SHORTS_ON" not in txt and "--symbols" not in txt
    assert "boom_x9" not in txt and txt.startswith("the short step did not run on the last pass — ")
    assert txt.split(" — ", 1)[1] in set(SCD.SKIPPED_WHY.values()) | {SCD.SKIPPED_WHY_OTHER}
    if code == "boom_x9":
        assert txt.endswith(SCD.SKIPPED_WHY_OTHER)


def test_NEGATIVE_a_previous_sessions_block_is_not_this_sessions_cover():
    st = _store()
    out = T.build(SHORT, now=datetime(2026, 11, 4, 15, 0, tzinfo=timezone.utc), store=st)
    assert out["tiles"] == [] and out["counts_text"] == SCD.NOT_RUN_TEXT


def test_the_cover_numbers_follow_the_constants_by_name(monkeypatch):
    monkeypatch.setattr(LC, "LUK_PARABOLIC_ADR_MULT", 12)
    monkeypatch.setattr(LC, "LUK_WEEKLY_EMA", 10)
    monkeypatch.setattr(LC, "LUK_SHORT_SHORTLIST_MAX", 30)
    monkeypatch.setattr(LC, "LUK_DAILY_MAX_NEW_PER_PASS", 7)
    c = SCD.cover_text(SHORTS_BLOCK)
    assert "at or over 12× the weekly 10 EMA" in c and "(43 over the 30-name cap not read)" in c
    assert "(7 new a pass)" in c and SCD.cover_text(None) is None


def test_NEGATIVE_nothing_read_serves_no_tiles_and_never_says_no_shorts():
    for st in (_store(short_docs=[]), _store(short_docs=[], shorts=None), _store(short_docs=[], passes=False)):
        out = _build(store=st)
        assert out["tiles"] == [] and isinstance(out["counts_text"], str) and out["counts_text"].strip()
        assert "no shorts" not in out["counts_text"].lower()


# ── the long subs are untouched ────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sub", list(T.SETUP_SUBS) + list(T.SCREEN_SUBS) + [""])
def test_NEGATIVE_the_long_subs_are_deep_equal_with_and_without_short_reads(sub):
    with_short = _build(sub, store=_store())
    without = _build(sub, store=_store(short_docs=[]))
    for k in ("tiles", "counts", "counts_text", "counts_legend", "order_note", "ended", "screens", "sub"):
        assert with_short[k] == without[k], k
    assert not any(t.get("side") == "short" for t in with_short["tiles"])


def test_NEGATIVE_a_short_symbol_is_never_carded_under_a_long_sub():
    for sub in T.SETUP_SUBS:
        syms = {t["symbol"] for t in _build(sub)["tiles"]}
        assert not syms & {"SOXX", "SOXS", "GLD", "HHH", "III"}, sub


def test_the_long_tiles_gain_only_the_px_vol_chip():
    out = _build("pullback_reversal")
    for t in out["tiles"]:
        assert set(t["chips"]) == {"tier_text", "adr_text", "cap_text", "small_cap_text", "confluence_text",
                                   "flush_text", "window_text", "screens_text", "px_vol_text"}
        assert "side" not in t and "setup_label" not in t
    st = _store()
    from tests.test_luk_tab import GS_READS
    st.coll(GS_READS()).docs[f"{S.isoformat()}|AAA"]["facts"]["px_vol"] = 600_000_000
    a = next(t for t in T.build("pullback_reversal", now=NOW, store=st)["tiles"] if t["symbol"] == "AAA")
    assert a["chips"]["px_vol_text"] == TI.px_vol_text(600_000_000) is not None


# ── the sub pick ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_focus_picks_the_short_sub_only_when_there_is_no_long_card():
    assert _build("", focus="gld")["sub"] == SHORT
    assert _build("", focus="SOXS")["sub"] == SHORT
    assert _build("", focus="AAA")["sub"] == "pullback_reversal"           # NEGATIVE: the long card wins
    assert _build("", focus="FFF")["sub"] == "leader"                       # NEGATIVE: a screen-only name
    assert _build("", focus="ZZZ")["sub"] == LC.DEFAULT_SUB
    assert _build("potent", focus="GLD")["sub"] == "potent"                 # NEGATIVE: an asked sub wins
    out = _build("", focus="III", limit=1)
    assert [t["symbol"] for t in out["tiles"]] == ["III"] and out["focus"] == "III"


def test_NEGATIVE_resolve_sub_without_short_tiles_is_todays_rule():
    assert T.resolve_sub("", "GLD", tiles_by={}, screens_doc=None) == LC.DEFAULT_SUB
    assert T.resolve_sub("", "GLD", tiles_by={}, screens_doc=None, short_tiles=[{"symbol": "GLD"}]) == SHORT


def test_the_short_sub_title_is_the_modules_title():
    assert T.sub_title(SHORT) == SCD.TITLE == ("🥇 Luk ↓ shorts — his pullback short and parabolic short · display "
                                               "only, recorded in shadow, never sent · UNMEASURED")


# ── the payload ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_payload_keys_are_unchanged():
    assert T.PAYLOAD_KEYS == ("tab", "label", "title", "honesty", "variant", "session", "pass", "strip", "subs", "sub",
                              "counts", "counts_text", "counts_legend", "tiles", "order_note", "screens", "playbook",
                              "track_record", "focus", "fault", "fault_text", "scan", "day_read", "counts_scope", "watch",
                              "ended")                              # + counts_scope, watch 2026-12-25
    for sub in ("", SHORT, T.TRACK_SUB):
        assert set(_build(sub)) == set(T.PAYLOAD_KEYS)
    assert set(T.fault_payload(SHORT)) == set(T.PAYLOAD_KEYS) and T.fault_payload(SHORT)["sub"] == SHORT


def test_NEGATIVE_the_two_contract_pinned_build_lines_are_still_textual():
    i = TAB_SRC.index("\ndef build(")
    j = TAB_SRC.index("\ndef ", i + 1)
    body = TAB_SRC[i:j]
    assert re.search(r'"ended": \(ended_block\(ended_by\[sub_k\], focus, lim, is_today=is_today, session=session\)'
                     r'\s*\n\s*if sub_k in SETUP_SUBS else None\)', body)
    assert re.search(r"tiles_by = \{s: live_tiles\(t\) for s, t in all_by\.items\(\)\}", body)
    assert "short" not in body[body.index("all_by = {"):body.index("\n", body.index("all_by = {"))]


@pytest.mark.parametrize("sub", list(T.SUB_KEYS))
def test_NEGATIVE_sells_nothing_is_served_nowhere(sub):
    out = _build(sub)
    assert not [s for s in _walk(out) if "sells nothing" in s]
    assert "He sells no product — no paid subscription or service (his X bio) — and trades both directions;" in \
        out["honesty"]


def test_NEGATIVE_no_b_word_and_no_edge_on_the_short_sub():
    out = _build()
    strings = list(_walk(out))
    assert strings and [s for s in strings if BWORD.search(s) or EDGE.search(s)] == []


def test_NEGATIVE_the_word_walk_catches_a_planted_word(monkeypatch):
    monkeypatch.setattr(SCD, "ORDER_NOTE", "the edge first")
    assert any(EDGE.search(s) for s in _walk(_build()))


# ── the 🏁 side ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_side_reaches_the_track_record_block(monkeypatch):
    calls = []
    real = LG.served_block
    monkeypatch.setattr(LG, "served_block", lambda *a, **k: calls.append(k) or real(*a, **k))
    _build(T.TRACK_SUB, side="short")
    _build(T.TRACK_SUB)
    _build(T.TRACK_SUB, side=object())                                     # a Query object → ""
    assert [c["side"] for c in calls] == ["short", "", ""]


@pytest.mark.parametrize("raw", ["all", "bogus", "", "LONGS"])
def test_an_unknown_side_serves_the_default_side(raw):
    tr = _build(T.TRACK_SUB, side=raw)["track_record"]
    assert tr["side"] == LC.LUK_LEDGER_SIDE_DEFAULT == "long"


def test_side_short_serves_the_short_side():
    tr = _build(T.TRACK_SUB, side="short")["track_record"]
    assert tr["side"] == "short" and tr.get("views") is None


# ── faults ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_raising_short_read_leaves_the_board_served():
    st = _store()
    st.short_reads = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("mongo down"))
    long_ = T.build("pullback_reversal", now=NOW, store=st)
    assert long_["fault"] is False and long_["tiles"] == _build("pullback_reversal")["tiles"]
    out = T.build(SHORT, now=NOW, store=st)
    assert out["fault"] is False and out["tiles"] == [] and out["counts_text"] == "no short card — " + _cover()


def test_NEGATIVE_a_store_with_no_short_handle_still_serves_the_board():
    st = fixture_store()                                                     # no short collection injected

    class NoShort:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            if name == "short_reads":
                raise AttributeError(name)
            return getattr(self._inner, name)

    for store in (st, NoShort(st)):
        out = T.build(SHORT, now=NOW, store=store)
        assert out["fault"] is False and out["sub"] == SHORT and out["tiles"] == []
        assert out["counts_text"] == SCD.NOT_RUN_TEXT
        assert T.build("pullback_reversal", now=NOW, store=store)["tiles"]
