"""🥇 Luk short research — the selection context, rule by rule, and its verdict (spec §3.3, 2026-12-27). Invented bars."""
from __future__ import annotations

import copy
import json
import re
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from chart_maps.luk import constants as LC
from chart_maps.luk import daily as D
from chart_maps.luk import weekly_params as WP
from chart_maps.luk.short_research import context as CX
from chart_maps.luk.short_research import levels as LV
from chart_maps.luk.short_research import params as SP
from tests.test_luk_short_levels_2026_12_27 import MONDAY, at, base, days, frame, gate_of, path

REQUIRED = {"pullback_short": {"former_leader", "weekly_break", "daily_emas_down", "sector_or_market_weak", "rel_20",
                               "liquid", "earnings_clear", "not_extended_down", "no_panic_flush", "rally_failed_5m",
                               "no_chase_day", "room"},
            "parabolic_short": {"extended_up", "liquid", "earnings_clear", "gap_up", "broke_vwap_1m", "room"}}


def tape(last, end="2026-12-18") -> pd.DataFrame:
    ds = days("2025-12-01", end)
    return frame(ds, path(len(ds), [(len(ds) - 1, 100.0), (30, 110.0), (0, last)]))


STRONG, WEAK = tape(180.0), tape(80.0)


def trigger(t=99.0, s=100.0, *, setup="pullback_short", session=MONDAY, **over) -> dict:
    keys = ("rally", "trigger_break") if setup == "pullback_short" else ("extended", "gap_up", "trigger_break")
    read = {"trigger": t, "stop": s, "criteria": [{"key": k, "ok": True, "value": k} for k in keys]}
    return dict({"at": at(session), "entry_bar_t": f"{session.isoformat()} 09:45", "trigger": t, "stop": s,
                 "read": read}, **over)


def earnings(next_date="2027-02-10", fetched=None) -> dict:
    return {"next_date": next_date, "fetched_at": (fetched or at(MONDAY, 8, 0)).timestamp()}


def run(df=None, *, setup="pullback_short", session=MONDAY, trig="own", now=None, facts="own", **over) -> dict:
    df = base() if df is None else df
    now = now or at(session)
    gate, facts = gate_of(df, session, facts=facts, now=now)
    kw = dict(setup=setup, symbol="AAA", session=session, facts=facts, frame=df, gate=gate,
              levels=LV.levels_at(frame=df, facts=facts, setup=setup, gate=gate), sector_etf="XLK", sector_frame=WEAK,
              bench_frame=STRONG, earnings=earnings(), instrument="stock",
              trigger=trigger(setup=setup, session=session) if trig == "own" else trig, now=now)
    kw.update(over)
    return CX.evaluate(**kw)


def row(res, key) -> dict:
    return next(c for c in res["criteria"] if c["key"] == key)


def ok(res, key):
    return row(res, key)["ok"]


# ── the whole answer ─────────────────────────────────────────────────────────────────────────────────────────────
def test_a_fitting_pullback_short_qualifies_and_says_why():
    res = run()
    assert (res["verdict"], res["failed"], res["unknown"]) == ("qualified", [], [])
    assert {c["key"] for c in res["criteria"] if c["required"]} == REQUIRED["pullback_short"]
    assert res["fingerprint"] == SP.fingerprint("context") and res["version"] == SP.CTX_VERSION
    assert res["as_of"] == "2026-12-18" and res["weekly"]["last_week"] == "2026-12-18"
    assert res["trigger_at"] == res["read_at"] == at().isoformat()
    json.dumps(res, allow_nan=False)


def test_every_row_names_whose_rule_it_is_and_only_required_rows_are_not_shown_only():
    for setup in REQUIRED:
        for c in run(setup=setup)["criteria"]:
            assert set(c) == {"key", "label", "ok", "value", "need", "phase", "required", "shown", "implied", "as_of",
                              "src_text"}
            assert c["src_text"].startswith(("LUK", "IDEA LUK, RULE MINE", "HOUSE", "ASKED", "MINE"))
            assert c["src_text"].endswith("UNMEASURED") and c["label"] and c["value"] and c["need"]
            assert c["shown"] is not c["required"] and c["ok"] in (True, False, None)


@pytest.mark.parametrize("key,tag,cite", [
    ("earnings_clear", "IDEA LUK, RULE MINE", "YXWBRbXQGBk 20:41"),
    ("not_extended_down", "IDEA LUK, RULE MINE", "YXWBRbXQGBk 35:24"),
    ("no_panic_flush", "IDEA LUK, RULE MINE", "QGPxe8TH27Y 1:00:10"), ("liquid", "MINE", "-XRflzsd2H0 2:11:32")])
def test_a_source_is_served_with_its_video_and_time(key, tag, cite):
    src = row(run(), key)["src_text"]
    assert src.startswith(tag) and cite in src


def test_NEGATIVE_no_setting_name_of_the_engine_is_served(monkeypatch):
    name = re.compile(r"[a-z]\w*_\w+")
    for setup in REQUIRED:
        for basis in WP.LUK_WK_RVOL_BASES:
            monkeypatch.setattr(WP, "LUK_WK_RVOL_BASIS", basis)
            trig = trigger(setup=setup)
            for c in trig["read"]["criteria"]:
                c["value"] = "words"
            for c in run(setup=setup, trig=trig)["criteria"]:
                assert not name.search(f"{c['label']} {c['value']} {c['need']} {c['src_text']}"), c["key"]
    need = {c["key"]: c["need"] for c in run()["criteria"]}
    assert "close under the prior week's low" in need["close_deterioration"] and "weekly 9 EMA" in need["close_deterioration"]
    assert "whole week" in need["elevated_volume"]


def test_no_trigger_is_a_screen_never_qualified():
    res = run(trig=None)
    assert res["verdict"] == "screen" and res["trigger_at"] is None and res["unknown"] == []
    for k in ("rally_failed_5m", "no_chase_day", "room"):
        assert row(res, k)["phase"] == "trigger" and ok(res, k) is None and row(res, k)["value"] == CX.NO_TRIGGER
    assert run(trig=None, sector_frame=STRONG)["verdict"] == "rejected"
    assert run(trig=None, earnings=None)["verdict"] == "unknown"


def test_a_false_row_beats_an_unknown_one_and_shown_rows_never_count():
    res = run(earnings=None, sector_frame=STRONG)
    assert (res["verdict"], res["failed"], res["unknown"]) == ("rejected", ["sector_or_market_weak"], ["earnings_clear"])
    assert ok(run(), "rel_5") is None and "rel_5" not in run()["unknown"]
    rows = [{"key": "a", "ok": False, "required": False, "phase": "pre"}, {"key": "b", "ok": None, "required": False, "phase": "pre"},
            {"key": "c", "ok": True, "required": True, "phase": "pre"}]
    assert CX.verdict_of(rows, True) == ("qualified", [], [])


def test_later_bars_everywhere_change_nothing():
    extra = frame(days("2026-12-21", "2026-12-23"), [10.0, 11.0, 12.0])
    facts = D.facts_from_frame(base())
    grown = [pd.concat([x, extra]) for x in (base(), WEAK, STRONG)]
    assert run(grown[0], facts=facts, sector_frame=grown[1], bench_frame=grown[2]) == run()


def test_junk_setup_and_instrument_raise():
    with pytest.raises(ValueError):
        run(instrument="coin")
    with pytest.raises(ValueError):
        gate, facts = gate_of(base())
        CX.evaluate(setup="kisses", symbol="A", session=MONDAY, facts=facts, frame=base(), gate=gate, levels={},
                    sector_etf=None, sector_frame=None, bench_frame=None, earnings=None, instrument="stock", now=at())


# ── a frame that cannot be trusted ───────────────────────────────────────────────────────────────────────────────
def test_a_frame_that_misses_parity_leaves_every_frame_row_unknown():
    good = D.facts_from_frame(base())
    res = run(facts=dict(good, ema50=good["ema50"] * 1.01))
    assert res["verdict"] == "unknown" and res["frame_state"] == "parity_failed" and res["failed"] == []
    for k in REQUIRED["pullback_short"] - {"earnings_clear", "rally_failed_5m", "no_chase_day"}:
        assert ok(res, k) is None, k
    assert row(res, "room")["value"] == LV.NOT_KNOWN
    assert all(ok(res, k) is None for k in CX.W.COC_KEYS)


def test_an_unadjusted_split_and_a_missing_frame_are_unknown():
    df = base()
    cut = df.index < pd.Timestamp("2026-06-01")
    df.loc[cut, ["open", "high", "low", "close"]] *= 2.0
    assert run(df)["verdict"] == "unknown" and run(df)["frame_state"] == "jump_suspect"
    assert run(frame(days("2025-12-01", "2026-12-18"), base()["close"]), facts=None)["frame_state"] == "no_frame"


def test_a_weekly_gap_leaves_weekly_rows_and_room_unknown_and_daily_rows_judged():
    res = run(base(drop=("2026-11-11",)))
    assert res["verdict"] == "unknown" and res["weekly"]["state"] == "data_gap"
    for k in ("former_leader", "weekly_break", "not_extended_down", "room"):
        assert ok(res, k) is None, k
    assert ok(res, "daily_emas_down") is True and ok(res, "liquid") is True and ok(res, "rel_20") is True
    free = {"state": "ok", "why": "", "levels": [], "sessions_n": 260}
    assert ok(run(base(drop=("2026-11-11",)), levels=free), "room") is None         # the gate rules, whatever is passed in


# ── weekly signs ─────────────────────────────────────────────────────────────────────────────────────────────────
def weeks(closes, *, highs=None, lows=None, opens=None) -> list:
    out, d = [], date(2026, 1, 9)
    for i, c in enumerate(closes):
        o = (opens or {}).get(i, c)
        out.append({"o": o, "h": (highs or {}).get(i, max(o, c) + 1), "l": (lows or {}).get(i, min(o, c) - 1), "c": c,
                    "v": 1e6, "week": d.isoformat(), "through": d.isoformat(), "complete": True})
        d += timedelta(days=7)
    return out


FLAT = [100.0] * 30


def test_failed_weekly_breakout_holds_until_a_close_over_its_level():
    hit = weeks(FLAT, highs={27: 110.0})
    got = CX._failed_breakout(hit)
    assert got[0] is True and "101.00" in got[1] and got[2] == hit[27]["through"]
    assert CX._failed_breakout(weeks(FLAT[:28] + [102.0, 100.0], highs={27: 110.0}))[0] is False
    assert CX._failed_breakout(weeks(FLAT, highs={24: 110.0}))[0] is False          # six weeks back
    assert CX._failed_breakout(weeks(FLAT, highs={25: 110.0}))[0] is True           # five weeks back
    assert CX._failed_breakout(weeks(FLAT))[0] is False


def test_failed_weekly_breakout_is_unknown_while_the_history_is_too_short():
    assert CX._failed_breakout(weeks(FLAT[:22]))[0] is None
    assert CX._failed_breakout(weeks(FLAT[:22], highs={21: 110.0}))[0] is True


def test_a_weekly_pivot_low_must_be_confirmed_lost_and_still_lost():
    def go(tail, lows=None):
        return CX._pivot_lost(weeks(FLAT[:30 - len(tail)] + tail, lows=lows or {20: 95.0}))
    assert go([94.0])[0] is True and "95.00" in go([94.0])[1]
    assert go([95.0])[0] is False                                                   # at the low is not under it
    assert go([94.0, 96.0])[0] is False                                             # closed back over
    assert go([94.0, 93.0, 92.0, 91.0, 90.0, 89.0])[0] is False                     # lost six weeks back
    assert go([94.0], lows={28: 95.0})[0] is False                                  # its confirming week is the break week
    assert go([94.0], lows={5: 98.9})[0] is True and CX._pivot_lost(weeks(FLAT))[0] is False


def test_lower_weekly_high_needs_two_confirmed_highs_the_newer_one_recent():
    assert CX._lower_high(weeks(FLAT, highs={10: 120.0, 26: 110.0}))[0] is True
    assert CX._lower_high(weeks(FLAT, highs={10: 110.0, 26: 120.0}))[0] is False
    assert CX._lower_high(weeks(FLAT, highs={10: 120.0, 23: 110.0}))[0] is False    # confirmed in week 24, six back
    assert CX._lower_high(weeks(FLAT, highs={10: 120.0, 24: 110.0}))[0] is True
    assert CX._lower_high(weeks(FLAT, highs={10: 120.0, 29: 110.0}))[0] is False    # the last week is not confirmed
    assert CX._lower_high([])[0] is None


def test_bearish_engulfing_week():
    def go(o, c, later=(), prior_open=98.0):
        n = 30 - len(later)
        return CX._engulfing(weeks(FLAT[:n - 1] + [c] + list(later), opens={n - 2: prior_open, n - 1: o}))[0]
    assert go(100.0, 98.0) is True and go(101.0, 97.0) is True
    assert go(99.9, 97.0) is False and go(101.0, 98.1) is False                     # does not cover the prior body
    assert go(101.0, 97.0, prior_open=101.0) is False                               # the prior week was down
    assert go(101.0, 97.0, later=[102.5]) is False and go(101.0, 97.0, later=[101.5]) is True


def test_any_one_sign_is_enough_and_a_developing_engulfing_week_is_ignored():
    assert ok(run(), "weekly_break") is True
    rising = [(45, 80.0), (0, 97.0)]
    wed = base(end="2026-12-22", knots=rising)
    wed.loc[wed.index[-2], "open"] = wed["high"].iloc[-3] + 5                       # Mon and Tue swallow last week
    wed.loc[wed.index[-2], "high"] = wed["open"].iloc[-2]
    wed.loc[wed.index[-1], ["close", "low"]] = [80.0, 79.0]
    res = run(wed, session=date(2026, 12, 23))
    assert ok(res, "wk_bear_engulf") is False and ok(res, "weekly_break") is False
    done = pd.concat([wed, frame(days("2026-12-23", "2026-12-24"), [80.0, 80.0])])
    assert ok(run(done, session=date(2026, 12, 28)), "wk_bear_engulf") is True      # the same week, once complete


def test_a_monday_trigger_reads_last_week_a_thursday_one_does_not_read_this_week():
    assert run()["weekly"]["last_week"] == "2026-12-18"
    thursday = date(2026, 12, 17)
    assert run(base(end="2026-12-16"), session=thursday)["weekly"]["last_week"] == "2026-12-11"


# ── leader, averages, extension, panic ───────────────────────────────────────────────────────────────────────────
def test_former_leader_was_over_both_averages_and_is_not_now():
    assert ok(run(), "former_leader") is True
    up = run(base(knots=[(45, 90.0), (0, 120.0)]))
    assert ok(up, "former_leader") is False and up["verdict"] == "rejected"
    assert ok(run(base().iloc[-140:]), "former_leader") is None                     # too short to judge


def test_all_three_daily_averages_must_fall():
    assert ok(run(), "daily_emas_down") is True and row(run(), "daily_emas_down")["implied"] is True
    turning = run(base(knots=[(45, 120.0), (10, 92.0), (0, 104.0)]))
    assert ok(turning, "daily_emas_down") is False and "9 not down" in row(turning, "daily_emas_down")["value"]


def test_extension_reads_the_last_complete_week_only():
    wed = date(2026, 12, 16)
    a, b = base(end="2026-12-15"), base(end="2026-12-15")
    b.loc[b.index[-2], "close"] += 0.9                                              # Monday of the developing week
    for setup, key in (("pullback_short", "not_extended_down"), ("parabolic_short", "extended_up")):
        x, y = (row(run(df, session=wed, setup=setup), key) for df in (a, b))
        assert x == y and x["ok"] is not None and x["as_of"] == "2026-12-11"


def test_extension_limits(monkeypatch):
    for ext, want in ((-2.99, True), (-3.0, False), (-3.01, False), (None, None)):
        monkeypatch.setattr(CX, "_ext_w9", lambda *a, v=ext: v)
        assert ok(run(), "not_extended_down") is want
    for ext, want in ((10.0, True), (9.99, False), (None, None)):
        monkeypatch.setattr(CX, "_ext_w9", lambda *a, v=ext: v)
        assert ok(run(setup="parabolic_short"), "extended_up") is want


def panic_frame(back, *, green=False) -> pd.DataFrame:
    ds = days("2025-12-01", "2026-12-18")
    df = frame(ds, path(len(ds), [(len(ds) - 1, 200.0), (0, 100.0)]))
    i = df.index[-1 - back]
    df.loc[i, "low"] = float(df["close"].iloc[-2 - back]) - 10.0
    if green:
        df.loc[i, "open"] = float(df.loc[i, "close"]) - 0.5
    return df


@pytest.mark.parametrize("back,want", [(0, False), (4, False), (5, False), (9, False), (10, True), (20, True), (21, True)])
def test_a_panic_day_blocks_until_two_complete_weeks_have_passed(back, want):
    df = panic_frame(back)                                   # row -1 = Friday 12-18; 5 back = the week before
    gate, _ = gate_of(df)
    got = CX._panic(df, gate["weeks"])
    assert got[0] is want and ("none" == got[1]) is (back >= SP.FLUSH_LOOKBACK)


@pytest.mark.parametrize("back,words", [(4, "0 full weeks since"), (9, "1 full week since"), (10, "2 full weeks since")])
def test_one_week_is_a_week(back, words):
    df = panic_frame(back)
    assert CX._panic(df, gate_of(df)[0]["weeks"])[1].endswith(", " + words)


def test_a_green_or_small_down_day_is_no_panic_and_a_return_to_the_21_clears_one():
    weeks_ = gate_of(panic_frame(4))[0]["weeks"]
    assert CX._panic(panic_frame(4, green=True), weeks_) == (True, "none")
    df = panic_frame(4)
    df.loc[df.index[-2], "high"] = 150.0
    assert CX._panic(df, weeks_)[0] is True and "21 EMA" in CX._panic(df, weeks_)[1]
    df = panic_frame(4)
    df.loc[df.index[-5], "high"] = 150.0                                            # the panic day itself is not later
    assert CX._panic(df, weeks_)[0] is False


def test_a_panic_day_with_no_weekly_read_is_unknown_and_none_seen_is_still_true():
    assert CX._panic(panic_frame(10), None)[0] is None
    assert CX._panic(base(), None) == (True, "none") and CX._panic(None, [])[0] is None
    assert CX._panic(base().iloc[-30:], [])[0] is None                              # too short for the daily range


# ── sector, market, relative strength ────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sector,bench,want", [
    (WEAK, STRONG, True), (STRONG, WEAK, True), (STRONG, STRONG, False), (None, WEAK, True), (None, STRONG, None),
    (STRONG, None, None), (None, None, None), (tape(80.0, end="2026-12-17"), STRONG, None)])
def test_sector_or_market_weak(sector, bench, want):
    assert ok(run(sector_frame=sector, bench_frame=bench), "sector_or_market_weak") is want


def test_a_sector_frame_with_a_split_jump_is_not_read_as_weak():
    cut = STRONG.copy()
    cut.loc[cut.index >= pd.Timestamp("2026-12-01"), ["open", "high", "low", "close"]] /= 3.0
    assert ok(run(sector_frame=cut), "sector_or_market_weak") is None


def test_relative_strength_uses_the_same_two_dates_and_only_20_is_asked():
    res = run()
    closes, q = base()["close"], STRONG["close"]
    want = (closes.iloc[-1] / closes.iloc[-21] - q.iloc[-1] / q.iloc[-21]) * 100
    assert float(row(res, "rel_20")["value"].split()[0]) == pytest.approx(want, abs=0.02)
    assert ok(res, "rel_20") is True and ok(run(bench_frame=WEAK), "rel_20") is False
    assert ok(run(bench_frame=None), "rel_20") is None
    assert [r["window"] for r in res["relative"]] == ["5d", "20d"]
    assert all(row(res, k)["shown"] and ok(res, k) is None for k in ("rel_5", "rel_vs_sector", "sector_vs_market"))
    holed = STRONG.drop(STRONG.index[-21])
    assert ok(run(bench_frame=holed), "rel_20") is None


def test_a_sector_etf_is_its_own_sector():
    res = run(instrument="sector_etf", symbol="SOXX", sector_etf=None, sector_frame=None, earnings=None)
    assert res["sector_etf"] == "SOXX" and "SOXX under" in row(res, "sector_or_market_weak")["value"]
    assert res["verdict"] == "qualified" and row(res, "earnings_clear")["value"] == "no earnings"


@pytest.mark.parametrize("setup", list(LC.LUK_SHORT_SETUPS))
def test_an_inverse_etf_never_qualifies(setup, monkeypatch):
    monkeypatch.setattr(CX, "_ext_w9", lambda *a: 12.0 if setup == "parabolic_short" else 0.0)
    trig = trigger(t=130.0, s=131.0, setup=setup) if setup == "parabolic_short" else "own"
    assert run(setup=setup, trig=trig)["verdict"] == "qualified"
    res = run(setup=setup, trig=trig, instrument="inverse_etf")
    assert res["verdict"] == "unknown" and "sector_or_market_weak" in res["unknown"]
    for k in ("sector_or_market_weak", "rel_20", "rel_5", "rel_vs_sector", "sector_vs_market"):
        assert ok(res, k) is None and row(res, k)["value"] == CX.INVERSE_TEXT


# ── volume and earnings ──────────────────────────────────────────────────────────────────────────────────────────
def test_dollar_volume_at_the_line_passes_and_under_it_fails():
    ds = days("2025-12-01", "2026-12-18")
    for vol, want in ((1_000_000.0, True), (999_999.0, False)):
        assert ok(run(frame(ds, [100.0] * len(ds), volume=vol)), "liquid") is want
    assert CX._liquid(None)["ok"] is None


@pytest.mark.parametrize("doc,want", [
    (earnings("2026-12-30"), True),                     # the 6th session after Monday 12-21 (Christmas closed)
    (earnings("2026-12-29"), False), (earnings("2026-12-21"), False),
    (earnings("2026-12-18"), None), (earnings(None), None), (None, None), ({}, None),
    ({"next_date": "2027-02-10"}, None),
    (earnings(fetched=at(MONDAY, 9, 51)), None), (earnings(fetched=at(MONDAY, 9, 50)), True)])
def test_earnings(doc, want):
    assert ok(run(earnings=doc), "earnings_clear") is want


def test_an_etf_has_no_earnings():
    assert ok(run(instrument="etf", earnings=None), "earnings_clear") is True


# ── the trigger rows ─────────────────────────────────────────────────────────────────────────────────────────────
def test_the_failed_rally_is_the_detectors_own_and_must_be_this_trigger():
    assert ok(run(), "rally_failed_5m") is True and row(run(), "rally_failed_5m")["as_of"] == "2026-12-21 09:45"
    for change, want in (({"trigger": 98.9}, None), ({"stop": 100.1}, None), ({"criteria": []}, None),
                         ({"criteria": [{"key": "rally", "ok": True, "value": "x"},
                                        {"key": "trigger_break", "ok": False, "value": "y"}]}, False)):
        t = copy.deepcopy(trigger())
        t["read"].update(change)
        assert ok(run(trig=t), "rally_failed_5m") is want, change
    assert ok(run(trig=trigger(read=None)), "rally_failed_5m") is None


def test_no_chase_is_measured_from_the_high_of_day():
    for t, want in ((97.0, True), (96.99, False)):
        assert ok(run(trig=trigger(t=t, s=100.0)), "no_chase_day") is want
    assert ok(run(trig=trigger(s=None)), "no_chase_day") is None


def test_room_counts_r_to_the_nearest_low():
    lv = {"state": "ok", "why": "", "sessions_n": 260, "levels": [
        {"price": p, "kind": "swing_low", "label": "swing low", "date": "2026-11-20", "known_on": "2026-11-25"}
        for p in (99.0, 96.0, 90.0)]}
    assert ok(run(levels=lv), "room") is True                                       # 3.0R to 96, a low at 99 is not under
    assert ok(run(levels=lv, trig=trigger(t=98.99, s=99.99)), "room") is False
    assert ok(run(levels=lv, trig=trigger(t=99.0, s=99.0)), "room") is None
    none = run(levels=dict(lv, levels=[]))
    assert ok(none, "room") is True and row(none, "room")["value"] == "no prior low under it in 260 sessions"
    unknown = run(levels=dict(lv, state="unknown", levels=[]))
    assert ok(unknown, "room") is None and unknown["verdict"] == "unknown"


# ── parabolic ────────────────────────────────────────────────────────────────────────────────────────────────────
def spike() -> pd.DataFrame:
    """A year of small daily ranges, then a run that ends far over its weekly 9 EMA."""
    ds = days("2025-12-01", "2026-12-18")
    c = path(len(ds), [(len(ds) - 1, 60.0), (10, 100.0), (0, 150.0)])
    return frame(ds, c, spread=0.3)


def test_a_parabolic_in_a_strong_weekly_trend_can_qualify():
    df = spike()
    res = run(df, setup="parabolic_short", trig=trigger(t=155.0, s=158.0, setup="parabolic_short"), sector_frame=STRONG,
              sector_etf="XLK")
    assert (res["verdict"], res["failed"], res["unknown"]) == ("qualified", [], [])
    assert {c["key"] for c in res["criteria"] if c["required"]} == REQUIRED["parabolic_short"]
    assert ok(res, "sector_or_market_weak") is False and "strong weekly trend" in row(res, "weekly_trend")["value"]
    assert row(res, "extended_up")["implied"] is True and "not used" in row(res, "ext_live")["value"]
    assert "daily 21 EMA" in row(res, "room")["value"]


def test_a_parabolic_needs_its_gap_its_break_and_its_room():
    t = trigger(t=155.0, s=158.0, setup="parabolic_short")
    for key, name in (("gap_up", "gap_up"), ("trigger_break", "broke_vwap_1m")):
        bad = copy.deepcopy(t)
        next(c for c in bad["read"]["criteria"] if c["key"] == key)["ok"] = False
        assert run(spike(), setup="parabolic_short", trig=bad)["failed"] == [name]
    wide = run(spike(), setup="parabolic_short", trig=trigger(t=155.0, s=175.0, setup="parabolic_short"))
    assert wide["failed"] == ["room"]
    under = run(spike(), setup="parabolic_short", trig=trigger(t=100.0, s=101.0, setup="parabolic_short"))
    assert ok(under, "room") is None and under["verdict"] == "unknown"


def test_a_parabolic_keeps_its_level_through_a_weekly_gap_but_not_its_extension():
    df = spike().drop(pd.Timestamp("2026-11-11"))
    res = run(df, setup="parabolic_short", trig=trigger(t=155.0, s=158.0, setup="parabolic_short"))
    assert ok(res, "room") is True and ok(res, "extended_up") is None and res["verdict"] == "unknown"


def test_a_naive_or_text_trigger_time_is_read_as_utc():
    utc = at().astimezone(timezone.utc)
    assert run(trig=trigger(at=utc.isoformat()))["trigger_at"] == at().isoformat()
    assert run(trig=trigger(at=datetime(utc.year, utc.month, utc.day, utc.hour, utc.minute)))["trigger_at"] == at().isoformat()


# ── a rejection says what is true ────────────────────────────────────────────────────────────────────────────────
def test_every_required_rule_has_failed_words_of_its_own():
    assert set(CX.FAILED) == set().union(*REQUIRED.values())
    assert all(words != CX.RULES[k][0] for k, words in CX.FAILED.items())
    assert CX.failed_words("new_rule", "Some rule") == "Some rule: not met"      # NEGATIVE: never the bare condition


def test_NEGATIVE_a_rejection_never_prints_the_condition_it_missed():
    res = run(sector_frame=STRONG, trigger=trigger(99.9, 100.0 * 1.05))
    assert "sector_or_market_weak" in res["failed"] and "no_chase_day" in res["failed"]
    assert row(res, "sector_or_market_weak")["value"] == "XLK not under · QQQ not under"
    assert res["verdict_text"].startswith("Rejected: ") and "Sector and QQQ not under the 50 EMA" in res["verdict_text"]
    assert "Trigger too far under the high of day" in res["verdict_text"]
    for k in res["failed"]:
        assert row(res, k)["label"] not in res["verdict_text"], k


def test_NEGATIVE_the_failed_words_move_no_fingerprint(monkeypatch):
    fp = SP.fingerprint("context")
    monkeypatch.setitem(CX.FAILED, "room", "other words")
    assert SP.fingerprint("context") == fp


# ── no builder words (2026-12-27) ────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_label_or_need_carries_the_weekly_engines_builder_words():
    res = run()
    for c in res["criteria"]:
        for text in (c["label"], c["need"]):
            assert "(s)" not in text and "HIS CALL" not in text and "threshold" not in text and "_" not in text, text
    assert row(res, "extended_before")["need"] == CX.VALUE_ONLY == "shown only"
    assert row(res, "bear_range_expansion")["label"] == "weekly range wider than the prior week, closing under its open"
    assert row(res, "elevated_volume")["need"] == "over its average per session"


@pytest.mark.parametrize("text,words", [
    ("range over the max of the prior 1 complete week(s) and close < open",
     "range over that of the prior full week, closing under the open"),
    ("wider than the prior 3 week(s)", "wider than the prior 3 weeks"),
    ("over 1.5× (total)", "over 1.5× its average for the whole week"), ("2× or more", "2× or more"),
    ("any of below_prior_low, below_w9", "any of close under the prior week's low, close under the weekly 9 EMA")])
def test_the_weekly_engines_words_in_plain_ones(text, words):
    assert CX._in_words(text) == words
