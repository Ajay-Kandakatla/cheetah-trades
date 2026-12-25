"""SEPA Short Term — earlier failed breakouts kept apart from the fresh setup (spec sepa_short_term v2.1 §1.2, §5.1,
[his answer 2026-12-24 evening]: "retain earlier failed breakouts separately from fresh setups").

The rule (`sepa.short_term.cross.read_all`): an EARLIER window (not `current`) whose break failed — closed back at or
under the pivot (`crossed_and_lost`) or traded at or under the stop after the break (`stopped`) — never decides the
row. It goes to the row's `prior_breakouts` list {rule, pivot, stop, window_end, first_cross, outcome, failed_on}; the
row is the fresh read. An earlier cross still holding stays the row's state (crossed / extended). A winning window
that still HOLDS a failed break (it started on or before that break) is never above Watch.

Negative cases are mandatory (Rule #6): an old failed cross never makes Ready, never hides a fresh setup, and the
prior list never holds a bar after the as-of session. The frozen names prove behaviour; they never chose a number.
"""
from __future__ import annotations

import copy
import json
from datetime import date

import pytest

from tests import _sst_fixtures as FX
from tests import test_sst_detectors as TD
from sepa.short_term import bars as BR
from sepa.short_term import build as BLD
from sepa.short_term import cheat_book as CH
from sepa.short_term import contraction as CT
from sepa.short_term import cross as X
from sepa.short_term import filters as F
from sepa.short_term import power_play_book as PP

RS = FX.scan_rows()
BUY_STATES = ("ready", "buy_ready")
PRIOR_KEYS = {"rule", "pivot", "stop", "window_end", "first_cross", "outcome", "failed_on"}
NO_STORE = {"next": {}, "last": {}, "dilution": {}, "errors": {}}


@pytest.fixture(autouse=True)
def _price_cache_flag_open(monkeypatch):
    """The same reset test_sst_mcp uses: an earlier test may latch `prices._mongo_disabled`."""
    from sepa import prices
    monkeypatch.setattr(prices, "_mongo_disabled", False)


def _closed(sym):
    return BR.closed(FX.meta(sym))


def _ctx(sym):
    return {"symbol": sym, "rs": RS.get(sym, {}).get("rs")}


def _rows(closed, ctx):
    return [PP.read(closed, ctx), CH.read(closed, ctx)] + CT.read(closed, ctx)


def _w(start, end, pivot, stop, current=False):
    return {"start": start, "end": end, "pivot": pivot, "stop": stop, "current": current}


def _b(closes, highs=None, lows=None):
    return TD._bars_from(closes, highs=highs, lows=lows)


# ════════════════════════════════════════════ named cases (§5.1) ══════════════════════════════════════════════
def test_cxw_row_is_the_fresh_pause_and_the_three_failed_breaks_are_history():
    """CXW: before, the 12-02 break of the 11-20→12-01 pause (closed back under 12-07) decided the row. Now the row is
    the pause as read on 12-24 (pivot 33.10, 5.4% under) and the three failed breaks are history. The fresh pause
    began 11-30, so it still holds the failed 12-23 break: Watch, never Ready."""
    r = CH.read(_closed("CXW"), _ctx("CXW"))
    assert (r["rule"], r["state"], r["cross"]["state"]) == ("SST-CH-MID", "watch", "not_crossed")
    assert r["pivot"] == pytest.approx(33.10) and r["stop"] == pytest.approx(30.20)
    assert r["cross"]["window"]["start"] == "2026-11-30" and r["cross"]["window"]["end"] == "2026-12-24"
    assert CH.NO_CONTRACTION in r["reasons"] and "5.4% under the pivot" in r["reasons"]
    assert "holds the breakout of 2026-12-23 that failed on 2026-12-24" in r["reasons"]
    got = [(p["rule"], round(p["pivot"], 2), p["first_cross"], p["outcome"], p["failed_on"])
           for p in r["prior_breakouts"]]
    assert got == [("SST-CH-LOW", 31.60, "2026-12-02", "crossed_and_lost", "2026-12-07"),
                   ("SST-CH-MID", 31.73, "2026-12-03", "crossed_and_lost", "2026-12-07"),
                   ("SST-CH-MID", 32.48, "2026-12-23", "crossed_and_lost", "2026-12-24")]
    assert all(set(p) == PRIOR_KEYS for p in r["prior_breakouts"])


def test_sgry_earlier_flag_break_still_holds_so_it_stays_crossed_with_no_history():
    """SGRY: the flag to 12-17 broke on 12-21 (27.225), closed back under on 12-22 and is above it again (27.75).
    Still holding → the row stays crossed (Watch: light volume, lost since the break); nothing failed, so no
    history. The current read is no power play (high still being made); it does not replace a holding cross."""
    r = PP.read(_closed("SGRY"), _ctx("SGRY"))
    assert (r["state"], r["cross"]["state"], r["cross"]["first_cross"]) == ("watch", "crossed", "2026-12-21")
    assert r["pivot"] == pytest.approx(27.225) and r["cross"]["window"]["end"] == "2026-12-17"
    assert "closed back under $27.23 on 2026-12-22 since the break" in r["reasons"]
    assert r["prior_breakouts"] == [] and r["cross"]["holds_failed_breakout"] is None
    # [HIS CALL #15 "yes", 2026-12-24] the monthly read is handed the earlier months too: SGRY's 2026-06 monthly pivot
    # broke on 07-02 and was stopped on 08-31, so that row (only) now carries it as history.
    mo_hist = {"SST-MO": [("2026-07-02", X.PRIOR_STOPPED, "2026-08-31")]}
    for row in _rows(_closed("SGRY"), _ctx("SGRY")):
        got = [(p["first_cross"], p["outcome"], p["failed_on"]) for p in row["prior_breakouts"]]
        assert got == mo_hist.get(row["rule"], []) and row["state"] not in BUY_STATES, (row["rule"], row["state"])


def test_vrdn_earlier_flag_break_still_holds_so_it_stays_crossed_with_no_history():
    """VRDN: the flag to 12-14 broke on 12-17 (40.22), closed under on 12-18, is above it again (40.70). Holding →
    crossed (Watch); the 7-session flag forming today is not a new setup while that cross holds. No history."""
    r = PP.read(_closed("VRDN"), _ctx("VRDN"))
    assert (r["state"], r["cross"]["state"], r["cross"]["first_cross"]) == ("watch", "crossed", "2026-12-17")
    assert r["pivot"] == pytest.approx(40.22) and r["facts"]["current"] == "forming"
    assert r["prior_breakouts"] == []
    for row in _rows(_closed("VRDN"), _ctx("VRDN")):
        assert row["prior_breakouts"] == [] and row["state"] not in BUY_STATES


@pytest.mark.parametrize("sym,rule,cross_on,failed_on", [("IMVT", "SST-CH-MID", "2026-12-23", "2026-12-24"),
                                                         ("YUM", "SST-5W", "2026-12-14", "2026-12-15"),
                                                         ("BMBL", "SST-5W", "2026-12-22", "2026-12-23")])
def test_NEGATIVE_a_window_that_holds_a_failed_break_is_never_ready(sym, rule, cross_on, failed_on):
    """The same pause / five weeks re-read with the failed break day inside: shown on its own pivot, never Ready."""
    r = [x for x in _rows(_closed(sym), _ctx(sym)) if x["rule"] == rule][0]
    assert r["state"] == "watch" and r["cross"]["state"] == "not_crossed"
    assert f"holds the breakout of {cross_on} that failed on {failed_on}" in r["reasons"]
    assert [p["first_cross"] for p in r["prior_breakouts"]] == [cross_on]


def test_a_fresh_window_after_the_failed_break_is_judged_alone_on_the_frozen_bars():
    """REPL (flag from 12-04, failed break 11-30) and CALY (pause from 12-08, failed break 12-04): the history is
    listed and adds no reason; the row's reasons are its own."""
    repl = PP.read(_closed("REPL"), _ctx("REPL"))
    assert [p["first_cross"] for p in repl["prior_breakouts"]] == ["2026-11-30"]
    assert repl["cross"]["holds_failed_breakout"] is None
    assert not any(x.startswith(X.HOLDS_FAILED) for x in repl["reasons"])
    caly = CH.read(_closed("CALY"), _ctx("CALY"))
    assert [p["first_cross"] for p in caly["prior_breakouts"]] == ["2026-12-04"]
    assert caly["pivot"] == pytest.approx(18.175)


@pytest.mark.parametrize("sym", ["CBOE", "SXT", "YUM"])
def test_the_current_windows_own_failed_cross_stays_its_state(sym):
    """Monthly: the current month's own failed break is the row, not history. [HIS CALL #15 "yes", 2026-12-24] the
    earlier months are handed to the read too: SXT's 2026-07 pivot broke on 08-11 and was stopped on 10-30, before the
    current month began, so it is history that holds nothing. [his answer 1, 2026-12-24] YUM: October's high 157.49 (a
    month that missed the cut) broke on 11-02 and failed on 11-03, inside November, so November also holds it."""
    r = CT.read_mo(_closed(sym), _ctx(sym))
    assert r["cross"]["state"] == "crossed_and_lost" and r["state"] == "watch"
    assert [p["first_cross"] for p in r["prior_breakouts"]] == {"SXT": ["2026-08-11"], "YUM": ["2026-11-02"]}.get(sym, [])
    held = r["cross"]["holds_failed_breakout"]
    assert (held and held["failed_on"]) == {"YUM": "2026-11-03"}.get(sym)


@pytest.mark.parametrize("sym", FX.names())
def test_NEGATIVE_no_frozen_ready_row_holds_a_failed_break(sym):
    for r in _rows(_closed(sym), _ctx(sym)):
        for p in r["prior_breakouts"]:
            assert set(p) == PRIOR_KEYS and p["outcome"] in (X.PRIOR_LOST, X.PRIOR_STOPPED)
            assert p["first_cross"] < p["failed_on"] or p["outcome"] == X.PRIOR_STOPPED
        if r["state"] in BUY_STATES:
            assert (r["cross"] or {}).get("holds_failed_breakout") is None
            start = r["cross"]["window"]["start"]
            assert all(p["first_cross"] < start for p in r["prior_breakouts"]), (sym, r["rule"])


# ════════════════════════════════════════════ the window rule (synthetic) ═════════════════════════════════════
def test_NEGATIVE_an_old_failed_cross_with_no_fresh_window_decides_nothing():
    c = [10.0] * 10 + [10.5, 10.1, 10.0, 10.0]
    b = _b(c)
    cx, prior = X.read_all([_w(2, 8, 10.2, 9.5)], b, rule="SST-PP")
    assert cx is None
    assert prior == [{"rule": "SST-PP", "pivot": 10.2, "stop": 9.5, "window_end": b.day(8),
                      "first_cross": b.day(10), "outcome": "crossed_and_lost", "failed_on": b.day(11)}]
    assert X.read([_w(2, 8, 10.2, 9.5)], b) is None


def test_NEGATIVE_an_old_failed_cross_never_hides_a_fresh_setup():
    """Old: earliest cross wins and is crossed_and_lost (Watch). New: the pause that starts after it is the row and
    may be Ready on its own merits; the old break is history."""
    c = [10.0] * 10 + [10.5, 10.1] + [10.15] * 6
    b = _b(c)
    old, fresh = _w(2, 8, 10.2, 9.5), _w(12, 17, 10.19, 9.9, current=True)
    cx, prior = X.read_all([old, fresh], b)
    assert cx["pivot"] == 10.19 and cx["state"] == "not_crossed" and cx["holds_failed_breakout"] is None
    assert [p["first_cross"] for p in prior] == [b.day(10)]
    assert X.decide(cx, complete=True) == ("ready", [])


def test_NEGATIVE_an_old_failed_cross_never_makes_ready_through_a_window_that_holds_it():
    """The pattern re-read with the failed day inside (start before the break) is shown, never Ready."""
    c = [10.0] * 10 + [10.5, 10.1, 10.15, 10.2]
    b = _b(c)
    old, same = _w(2, 8, 10.2, 9.5), _w(2, 13, 10.5, 9.5, current=True)
    cx, prior = X.read_all([old, same], b)
    assert cx["pivot"] == 10.5 and cx["holds_failed_breakout"]["first_cross"] == b.day(10)
    st, why = X.decide(cx, complete=True)
    assert st == "watch" and why == [f"holds the breakout of {b.day(10)} that failed on {b.day(11)}"]
    assert len(prior) == 1


def test_NEGATIVE_a_stop_hit_after_the_break_is_history_and_never_ready():
    c = [10.0] * 10 + [10.5, 10.3, 10.3]
    lows = [x * 0.995 for x in c]
    lows[11] = 9.4
    b = _b(c, lows=lows)
    cx, prior = X.read_all([_w(2, 8, 10.2, 9.5), _w(2, 12, 10.5, 9.4, current=True)], b)
    assert [(p["outcome"], p["failed_on"]) for p in prior] == [("stopped", b.day(11))]
    assert X.decide(cx, complete=True)[0] == "watch"


def test_an_earlier_cross_still_holding_stays_crossed_and_is_not_history():
    c = [10.0] * 10 + [10.5, 10.6, 10.7, 10.8]
    b = _b(c)
    cx, prior = X.read_all([_w(2, 8, 10.2, 9.5), _w(4, 13, 10.8, 10.4, current=True)], b)
    assert cx["state"] == "crossed" and cx["pivot"] == 10.2 and prior == []


def test_one_break_seen_by_several_look_back_days_is_one_history_entry():
    c = [10.0] * 10 + [10.35, 10.0, 10.0]
    b = _b(c)
    cx, prior = X.read_all([_w(2, 7, 10.3, 9.5), _w(3, 9, 10.1, 9.6), _w(11, 12, 10.1, 9.9, current=True)], b)
    assert len(prior) == 1 and prior[0]["pivot"] == 10.1, "the tie rule: the window as it stood before the break"
    assert cx["pivot"] == 10.1 and cx["window_end_i"] == 12


def test_after_a_failed_break_the_next_earliest_cross_is_judged():
    """Break 1 (pivot 10.20) fails; a later look-back window (pivot 10.15) breaks after it and holds → that cross is
    the row. That window started before break 1, so it holds the failed break: Watch, never Buy-ready."""
    c = [10.0] * 10 + [10.25, 10.1, 10.18, 10.19]
    b = _b(c)
    cx, prior = X.read_all([_w(2, 9, 10.2, 9.6), _w(5, 11, 10.15, 9.7), _w(6, 13, 10.25, 9.8, current=True)], b)
    assert [p["pivot"] for p in prior] == [10.2]
    assert cx["state"] == "crossed" and cx["pivot"] == 10.15 and cx["first_cross"] == b.day(12)
    assert cx["holds_failed_breakout"]["first_cross"] == b.day(10)
    st, why = X.decide(cx, complete=True)
    assert st == "watch" and f"holds the breakout of {b.day(10)} that failed on {b.day(11)}" in why


def test_a_holding_old_cross_with_a_new_pattern_after_it_is_still_judged_alone():
    """The §1.2 exception is unchanged: a pause that starts after a holding cross is a new setup; nothing failed."""
    c = [10.0] * 10 + [10.5, 11.0, 11.0, 11.0, 11.0, 11.0]
    b = _b(c)
    cx, prior = X.read_all([_w(2, 8, 10.2, 9.5), _w(11, 15, 11.0, 10.9, current=True)], b)
    assert cx["pivot"] == 11.0 and cx["state"] == "not_crossed" and prior == []


def test_NEGATIVE_a_stop_broken_before_any_cross_is_dropped_not_history():
    c = [10.0] * 10 + [9.0, 9.2, 9.3]
    b = _b(c)
    cx, prior = X.read_all([_w(2, 8, 10.2, 9.5), _w(10, 12, 9.4, 8.9, current=True)], b)
    assert prior == [] and cx["pivot"] == 9.4


def test_NEGATIVE_the_history_never_reaches_the_state_rule():
    """`decide` reads the cross read only; the list sits on the row, never on the cross read."""
    c = [10.0] * 10 + [10.5, 10.1] + [10.15] * 6
    b = _b(c)
    cx, prior = X.read_all([_w(2, 8, 10.2, 9.5), _w(12, 17, 10.19, 9.9, current=True)], b)
    assert prior and "prior_breakouts" not in cx
    alone, _ = X.read_all([_w(12, 17, 10.19, 9.9, current=True)], b)
    assert X.decide(cx, complete=True) == X.decide(alone, complete=True)
    row = X.row("SST-PP", symbol="SYN", b=b, state="ready", cross=cx, prior_breakouts=prior)
    assert row["prior_breakouts"] == prior and row["prior_breakouts"] is not prior


# ════════════════════════════════════════════ no look-ahead ═══════════════════════════════════════════════════
@pytest.mark.parametrize("sym", ["CXW", "IMVT", "YUM", "BMBL", "REPL", "CALY"])
@pytest.mark.parametrize("cut", [date(2026, 12, 4), date(2026, 12, 10), date(2026, 12, 23)])
def test_NEGATIVE_the_history_never_leaks_a_later_bar(sym, cut):
    full = FX.meta(sym)
    df = full["frame"]
    short = {"frame": df[[ts.date() <= cut for ts in df.index]], "cached_at": FX.epoch_et(cut, 20)}
    a = _rows(BR.closed(full, as_of=cut), _ctx(sym))
    b = _rows(BR.closed(short), _ctx(sym))
    assert [x["prior_breakouts"] for x in a] == [x["prior_breakouts"] for x in b]
    for r in a:
        for p in r["prior_breakouts"]:
            assert max(p["window_end"], p["first_cross"], p["failed_on"]) <= cut.isoformat(), (sym, r["rule"], p)


def test_NEGATIVE_adding_later_bars_leaves_an_as_of_history_unchanged():
    df = TD.add(TD.pp_base(), [(44.7, 43.9, 44.6, 6e6), (44.6, 43.8, 44.0, 1e6)])
    a = PP.read(df, {"symbol": "SYN"})
    longer = TD.add(df, [(44.9, 44.4, 44.7, 1e6)] * 3)
    b = PP.read(BR.closed({"frame": longer, "cached_at": FX.epoch_et(longer.index[-1].date(), 20)},
                          as_of=df.index[-1].date()), {"symbol": "SYN"})
    assert a["prior_breakouts"] == b["prior_breakouts"] and len(a["prior_breakouts"]) == 1


# ════════════════════════════════════════════ the API reply and the MCP section ═══════════════════════════════
def _one_scan(sym):
    r = RS.get(sym) or {}
    return {"generated_at": 1798146082, "permanent_failures": [],
            "all_results": [{"symbol": sym, "rs_rank": r.get("rs"), "is_etf": False, "is_candidate": False,
                             "last_close": None, "stage": {"stage": r.get("stage")},
                             "trend": {"passed": r.get("passed"), "pass_all": r.get("passed") == 8, "checks": {}},
                             "entry_exit": {}}]}


def test_the_api_reply_carries_the_history_on_the_row_and_it_is_json_clean():
    from sepa.short_term import api
    e = BLD.build(scan_fn=lambda: _one_scan("CXW"), load_fn=lambda syms: {s: FX.meta(s) for s in syms},
                  session=FX.AS_OF, etf_list=("SPY",), gather_fn=lambda syms: copy.deepcopy(NO_STORE))
    sv = api.clean(BLD.serve(e, switches={k: False for k in F.SWITCHES}, regime=F.REGIME_UNKNOWN))
    rows = [x for sec in sv["sections"] for s in F.LISTED for x in sec[s] if x["rule"] == "SST-CH-MID"]
    assert len(rows) == 1 and rows[0]["state"] == "watch"
    assert [p["first_cross"] for p in rows[0]["prior_breakouts"]] == ["2026-12-02", "2026-12-03", "2026-12-23"]
    json.dumps(sv, allow_nan=False)
    every = [x for sec in sv["sections"] for s in F.LISTED for x in sec[s]]
    assert all(isinstance(x.get("prior_breakouts"), list) for x in every if x["rule"] != "SST-BT")


def test_the_mcp_section_carries_the_history_and_says_what_it_is():
    from tests import test_sst_mcp as M
    from mcp_rs import ticker_context as TC
    env = M.st("CXW")
    ch = [r for r in M.rows_of(env) if r["rule"] == "SST-CH-MID"][0]
    assert [p["outcome"] for p in ch["prior_breakouts"]] == ["crossed_and_lost"] * 3
    assert TC.SST_PRIOR_NOTE in env["notes"]
    none = M.st("ICUI")              # [2026-12-24, his answer 1] CUZ's monthly row now holds October's failed break
    assert M.rows_of(none) and all(r.get("prior_breakouts") == [] for r in M.rows_of(none) if r["rule"] != "SST-BT")
    assert TC.SST_PRIOR_NOTE not in none["notes"], "the note only when a row has history"


# ════════════════════════════════════════════ the hold bound (fix 2026-12-24 night) ═══════════════════════════
# A window holds a failed break when it STARTED on or before that break's cross session, wherever it ended. The
# first build also required it to end on or after the break; a weekly window (it ends on the last completed week)
# or a look-back window that ended before the break escaped the hold and could read Ready / Buy-ready on the day
# the break failed. Every test here fails when `s0 <= p["_cross_i"]` gets its old `<= e0` back, or loses its bound.
def _holds(b, cross_i, fail_i):
    return f"{X.HOLDS_FAILED} {b.day(cross_i)} that failed on {b.day(fail_i)}"


def test_NEGATIVE_a_window_that_ended_before_the_failed_break_still_holds_it_on_the_failure_day():
    """Current window 2→9 (pivot 10.30); an earlier pattern's pivot 10.20 broke on bar 10 and closed back under on
    bar 11, the as-of session. The current window started before that break, so it holds it: Watch, never Ready."""
    c = [10.0] * 10 + [10.25, 10.15]
    b = _b(c)
    cx, prior = X.read_all([_w(1, 4, 10.2, 9.5), _w(2, 9, 10.3, 9.5, current=True)], b)
    assert cx["pivot"] == 10.3 and cx["state"] == "not_crossed" and cx["window_end_i"] == 9
    assert [(p["first_cross"], p["failed_on"]) for p in prior] == [(b.day(10), b.day(11))]
    assert cx["holds_failed_breakout"]["first_cross"] == b.day(10)
    assert X.decide(cx, complete=True) == ("watch", [_holds(b, 10, 11)])


def test_NEGATIVE_a_stop_hit_on_the_as_of_session_after_the_window_ended_is_never_ready():
    """The same shape with the earlier break stopped out (low at its stop) on the as-of session."""
    c = [10.0] * 10 + [10.25, 10.2]
    lows = list(c)
    lows[11] = 9.5
    b = _b(c, lows=lows)
    cx, prior = X.read_all([_w(1, 4, 10.2, 9.5), _w(2, 9, 10.3, 9.4, current=True)], b)
    assert [(p["outcome"], p["failed_on"]) for p in prior] == [(X.PRIOR_STOPPED, b.day(11))]
    assert cx["state"] == "not_crossed" and cx["holds_failed_breakout"]["outcome"] == X.PRIOR_STOPPED
    assert X.decide(cx, complete=True) == ("watch", [_holds(b, 10, 11)])


def test_NEGATIVE_a_window_that_starts_after_the_failed_break_is_still_a_fresh_setup():
    """The other side of the bound: start one bar after the failed cross → judged alone, may be Ready."""
    c = [10.0] * 10 + [10.25, 10.15, 10.15, 10.15]
    b = _b(c)
    cx, _prior = X.read_all([_w(1, 4, 10.2, 9.5), _w(11, 13, 10.3, 9.6, current=True)], b)
    assert cx["holds_failed_breakout"] is None
    assert X.decide(cx, complete=True) == ("ready", [])


def _fast_shape():
    """60 flat sessions; an earlier pattern (pivot 10.20, stop 9.50) breaks on bar 60 and is stopped on bar 61; a
    look-back window 52→59 (pivot 10.40) then breaks on bar 63 on 3× volume and holds."""
    c = [10.0] * 60 + [10.25, 10.1, 10.3, 10.5, 10.45]
    v = [1e6] * 63 + [3e6, 1e6]
    lows = list(c)
    lows[61] = 9.5
    return X.Bars(TD.frame(c, v, pad=0, lows=lows, start=100))


def test_NEGATIVE_a_look_back_winner_that_breaks_after_a_stopped_earlier_break_is_never_buy_ready():
    b = _fast_shape()
    assert b.full[63], "the breakout bar must be a full session for the volume read"
    old, look, cur = _w(51, 54, 10.2, 9.5), _w(52, 59, 10.4, 9.9), _w(55, 64, 10.5, 10.2, current=True)
    cx, prior = X.read_all([old, look, cur], b)
    assert [(p["outcome"], p["first_cross"], p["failed_on"]) for p in prior] == [(X.PRIOR_STOPPED, b.day(60),
                                                                                 b.day(61))]
    assert (cx["state"], cx["pivot"], cx["first_cross"]) == ("crossed", 10.4, b.day(63))
    assert cx["holds_failed_breakout"]["first_cross"] == b.day(60)
    assert X.decide(cx, complete=True) == ("watch", [_holds(b, 60, 61)])
    alone, _ = X.read_all([look, cur], b)
    assert X.decide(alone, complete=True) == ("buy_ready", []), "without the failed break this window is Buy-ready"


def _edited_5w(sym, as_of, edits):
    m = FX.meta(sym)
    f = m["frame"].copy()
    for day, col, fn in edits:
        i = [k for k, t in enumerate(f.index) if t.date().isoformat() == day][0]
        c = f.columns.get_loc(col)
        f.iloc[i, c] = fn(f.iloc[i, c])
    return CT.read_5w(BR.closed({**m, "frame": f}, as_of=as_of), {"symbol": sym})


YUM_CAPPED = [("2026-12-14", "high", lambda v: 171.30), ("2026-12-15", "high", lambda v: 171.0),
              ("2026-12-15", "open", lambda v: 170.6)]


@pytest.mark.parametrize("as_of", [date(2026, 12, 15), date(2026, 12, 16)])
def test_NEGATIVE_5w_failure_in_the_developing_week_is_never_ready(as_of):
    """YUM with the 12-14 / 12-15 highs capped under the five-week pivot (171.33): the window 11-09 → 12-11 ended the
    week before the 12-14 break of the earlier 170.235 pivot, which failed 12-15 (as-of 12-15 = the failure day).
    The first build read it Ready; it holds the failed break → Watch."""
    r = _edited_5w("YUM", as_of, YUM_CAPPED)
    assert r["cross"]["window"]["start"] == "2026-11-09" and r["cross"]["window"]["end"] == "2026-12-11"
    assert (r["state"], r["cross"]["state"]) == ("watch", "not_crossed")
    assert r["pivot"] == pytest.approx(171.33)
    assert r["reasons"] == ["holds the breakout of 2026-12-14 that failed on 2026-12-15"]
    assert [(p["first_cross"], p["failed_on"]) for p in r["prior_breakouts"]] == [("2026-12-14", "2026-12-15")]


@pytest.mark.parametrize("as_of", [date(2026, 10, 21), date(2026, 10, 22)])
def test_NEGATIVE_5w_look_back_break_after_a_stop_out_is_never_buy_ready(as_of):
    """FAST with the 10-21 volume ×3: the look-back window 08-24 → 09-25 breaks 52.15 on 10-21, after the 10-12 break
    of the 51.41 pivot was stopped 10-14. The first build read it Buy-ready; it holds the stopped break → Watch."""
    r = _edited_5w("FAST", as_of, [("2026-10-21", "volume", lambda v: v * 3)])
    assert (r["state"], r["cross"]["state"], r["cross"]["first_cross"]) == ("watch", "crossed", "2026-10-21")
    assert r["cross"]["window"]["start"] == "2026-08-24" and r["cross"]["window"]["end"] == "2026-09-25"
    assert r["reasons"] == ["holds the breakout of 2026-10-12 that failed on 2026-10-14"]
    assert [p["outcome"] for p in r["prior_breakouts"]] == [X.PRIOR_STOPPED]


# Unedited frozen rows whose winning window started before a failed break and ended before it (19 found by the
# verifier's sweep over the last 130 sessions of every frozen name; none was Ready on unedited bars).
ESCAPED = [("ICUI", "2026-07-08", "SST-CH-MID", "2026-07-06", "2026-07-08"),
           ("ICUI", "2026-11-12", "SST-CH-LOW", "2026-11-09", "2026-11-12"),
           ("CBOE", "2026-11-20", "SST-CH-MID", "2026-11-11", "2026-11-18"),
           ("CBOE", "2026-11-27", "SST-CH-MID", "2026-11-11", "2026-11-18"),
           ("PTEN", "2026-09-03", "SST-CH-LOW", "2026-08-31", "2026-09-03"),
           ("YUM", "2026-12-15", "SST-5W", "2026-12-14", "2026-12-15"),
           ("YUM", "2026-12-17", "SST-5W", "2026-12-14", "2026-12-15"),
           ("FAST", "2026-10-16", "SST-5W", "2026-10-12", "2026-10-14"),
           ("FAST", "2026-10-21", "SST-5W", "2026-10-12", "2026-10-14"),
           ("FAST", "2026-10-29", "SST-5W", "2026-10-12", "2026-10-14")]


@pytest.mark.parametrize("sym,day,rule,cross_on,failed_on", ESCAPED)
def test_NEGATIVE_frozen_windows_that_ended_before_a_failed_break_hold_it(sym, day, rule, cross_on, failed_on):
    cl = BR.closed(FX.meta(sym), as_of=date.fromisoformat(day))
    rows = [x for x in _rows(cl, _ctx(sym)) if x["rule"] == rule]
    assert len(rows) == 1
    r = rows[0]
    assert r["cross"]["window"]["end"] < cross_on, "the case: the window ended before the failed break"
    assert f"holds the breakout of {cross_on} that failed on {failed_on}" in r["reasons"]
    assert r["state"] not in BUY_STATES
    for row in _rows(cl, _ctx(sym)):
        cx = row["cross"] or {}
        if not cx or row["state"] not in BUY_STATES:
            continue
        assert all(p["first_cross"] < cx["window"]["start"] for p in row["prior_breakouts"]), (sym, row["rule"])


@pytest.mark.parametrize("sym", ["YUM", "SGRY"])
def test_every_section_takes_its_state_and_hold_from_the_one_cross_read(sym, monkeypatch):
    """5W, MO, PP and the cheats all decide through `cross.read_all`, so the hold bound is the same everywhere: no
    detector keeps a parallel cross read."""
    seen = []
    real = X.read_all

    def spy(windows, closed, rule=None):
        out = real(windows, closed, rule)
        seen.append((rule, out[0]))
        return out

    monkeypatch.setattr(X, "read_all", spy)
    rows = _rows(_closed(sym), _ctx(sym))
    rules = {r for r, _ in seen}
    assert {"SST-PP", "SST-5W", "SST-MO"} <= rules and any(str(r).startswith("SST-CH") for r in rules), rules
    for row in rows:
        if row["cross"]:
            assert any(cx is not None and cx["pivot"] == row["cross"]["pivot"]
                       and cx["holds_failed_breakout"] == row["cross"]["holds_failed_breakout"] for _r, cx in seen)


def test_NEGATIVE_a_window_that_starts_ON_the_failed_break_bar_holds_it():
    """'Started on or before': a window that starts on the cross bar itself (the Power Play shape, the flag starts at
    the high bar) holds the failed break → Watch. Fails when `s0 <= p["_cross_i"]` becomes `<`."""
    c = [10.0] * 10 + [10.25, 10.15, 10.15, 10.15]
    b = _b(c)
    cx, prior = X.read_all([_w(1, 4, 10.2, 9.5), _w(10, 13, 10.3, 9.6, current=True)], b)
    assert [(p["first_cross"], p["failed_on"]) for p in prior] == [(b.day(10), b.day(11))]
    assert cx["window_start_i"] == 10 and cx["holds_failed_breakout"]["first_cross"] == b.day(10)
    assert X.decide(cx, complete=True) == ("watch", [_holds(b, 10, 11)])


# ════════════════════════════ a later failed break behind an older cross that holds (fix 2026-12-24 late night) ══
# `_pick` recorded a failed break only when it was the EARLIEST cross. With an older cross still holding it went to
# the windows that start after it and dropped a later look-back window whose break failed inside the winner's span,
# so the winner read Ready with no history (CBOE SST-CH-MID on 2026-08-03). `cross._later_failed` lists them.
def test_NEGATIVE_a_failed_break_behind_an_older_holding_cross_is_never_ready():
    """A (2→8, pivot 10.2) breaks on bar 10 and holds; B (9→11, pivot 11.0) breaks on bar 12 and closes back under on
    bar 13; the current window 11→15 contains B's failed break. Before: ('ready', []) with no history."""
    c = [10.0] * 10 + [10.5, 10.9, 11.2, 10.9, 10.95, 10.95]
    b = _b(c)
    a, bw, cur = _w(2, 8, 10.2, 9.5), _w(9, 11, 11.0, 10.4), _w(11, 15, 11.2, 10.8, current=True)
    cx, prior = X.read_all([a, bw, cur], b)
    assert cx["pivot"] == 11.2 and cx["state"] == "not_crossed"
    assert [(p["pivot"], p["first_cross"], p["failed_on"]) for p in prior] == [(11.0, b.day(12), b.day(13))]
    assert X.decide(cx, complete=True) == ("watch", [_holds(b, 12, 13)])
    alone, prior_alone = X.read_all([bw, cur], b)
    assert X.decide(alone, complete=True) == X.decide(cx, complete=True) and prior_alone == prior, \
        "the holding older cross A must not change the read"


def test_NEGATIVE_one_entry_per_failed_break_session_behind_a_holding_cross():
    """Two look-back windows see the same failed break (both first cross on bar 12): one history entry, the window
    that ended last before the break (the tie rule)."""
    c = [10.0] * 10 + [10.5, 10.9, 11.2, 10.9, 10.95, 10.95]
    b = _b(c)
    ws = [_w(2, 8, 10.2, 9.5), _w(7, 10, 10.95, 10.4), _w(9, 11, 11.0, 10.4), _w(11, 15, 11.2, 10.8, current=True)]
    cx, prior = X.read_all(ws, b)
    assert [(p["pivot"], p["first_cross"]) for p in prior] == [(11.0, b.day(12))]
    assert X.decide(cx, complete=True)[0] == "watch"


def test_NEGATIVE_later_failed_breaks_are_listed_oldest_break_first():
    """C (11→13) fails inside the windows after the holding cross and is listed by `_pick`; B (9→11, break on bar 12)
    is found behind the holding cross. The list is oldest break first and the hold names the latest break."""
    c = [10.0] * 10 + [10.5, 10.9, 11.2, 10.9, 11.15, 10.95, 10.95]
    b = _b(c)
    ws = [_w(2, 8, 10.2, 9.5), _w(9, 11, 11.0, 10.4), _w(11, 13, 11.1, 10.6), _w(11, 16, 11.2, 10.8, current=True)]
    cx, prior = X.read_all(ws, b)
    assert [(p["pivot"], p["first_cross"], p["failed_on"]) for p in prior] == [(11.0, b.day(12), b.day(13)),
                                                                              (11.1, b.day(14), b.day(15))]
    assert cx["state"] == "not_crossed" and cx["holds_failed_breakout"]["first_cross"] == b.day(14)
    assert X.decide(cx, complete=True) == ("watch", [_holds(b, 14, 15)])


def test_a_fresh_window_after_a_later_failed_break_is_still_judged_alone():
    """The other side: the current window starts after B's failed break, so B is history only and the row may be
    Ready on its own merits. The fix's bound: behind a holding cross, only a break on or after the winner's start is
    collected, so B (bar 12, before the start 14) is not listed here [his call: list it as history too]."""
    c = [10.0] * 10 + [10.5, 10.9, 11.2, 10.9, 10.95, 10.95, 10.95]
    b = _b(c)
    cx, prior = X.read_all([_w(2, 8, 10.2, 9.5), _w(9, 11, 11.0, 10.4), _w(14, 16, 11.05, 10.85, current=True)], b)
    assert cx["holds_failed_breakout"] is None and cx["window_start_i"] == 14 and prior == []
    assert X.decide(cx, complete=True) == ("ready", [])


def test_NEGATIVE_a_crossed_winner_is_not_given_later_failed_breaks():
    """The exception: a break that failed AFTER the winner's own cross (bar 12 > bar 10) is not collected. An older
    cross still holding stays the row (crossed), with no history from a later look-back window."""
    c = [10.0] * 10 + [10.5, 10.9, 11.2, 10.9, 10.95, 10.95]
    b = _b(c)
    cx, prior = X.read_all([_w(2, 8, 10.2, 9.5), _w(9, 11, 11.0, 10.4), _w(4, 15, 11.2, 10.8, current=True)], b)
    assert cx["state"] == "crossed" and cx["pivot"] == 10.2 and prior == []


def test_NEGATIVE_cboe_cheat_on_2026_08_03_holds_the_failed_07_29_break():
    """Unedited frozen bars: the winning pause 07-28 → 08-03 (pivot 311.06) holds the 299.37 break of 07-29 that closed
    back under on 07-30 while the 07-22 break of 280.76 still holds. Before the fix: Ready, no reasons, no history."""
    cl = BR.closed(FX.meta("CBOE"), as_of=date(2026, 8, 3))
    r = CH.read(cl, _ctx("CBOE"))
    assert (r["rule"], r["state"], r["cross"]["state"]) == ("SST-CH-MID", "watch", "not_crossed")
    assert r["pivot"] == pytest.approx(311.06) and r["cross"]["window"]["start"] == "2026-07-28"
    assert r["reasons"] == ["holds the breakout of 2026-07-29 that failed on 2026-07-30"]
    got = [(p["rule"], round(p["pivot"], 2), p["first_cross"], p["outcome"], p["failed_on"])
           for p in r["prior_breakouts"]]
    assert got == [("SST-CH-MID", 299.37, "2026-07-29", "crossed_and_lost", "2026-07-30")]


# The rows whose STATE the fix changes over the last 160 sessions of every frozen name (all four detectors).
LATER_FAILED_CHANGED = {"CBOE": [("2026-08-03", "SST-CH-MID", "ready", "watch")]}


@pytest.mark.parametrize("sym", FX.names())
def test_the_later_failed_fix_changes_only_the_known_rows(sym, monkeypatch):
    """Every frozen name × its last 160 sessions × PP / CH / 5W / MO: the read with `_later_failed` against the read
    without it. Re-read without it only when it added an entry (a state can change only then)."""
    real = X._later_failed
    added = []

    def spy(kept, got, prior, b, rule):
        n = len(prior)
        real(kept, got, prior, b, rule)
        added.append(len(prior) > n)

    m = FX.meta(sym)
    ctx = _ctx(sym)
    changed = []
    for d in [ts.date() for ts in m["frame"].index][-160:]:
        cl = BR.closed(m, as_of=d)
        for f in (PP.read, CH.read, CT.read_5w, CT.read_mo):
            added.clear()
            monkeypatch.setattr(X, "_later_failed", spy)
            new = f(cl, ctx)
            if not any(added):
                continue
            monkeypatch.setattr(X, "_later_failed", lambda *a, **k: None)
            old = f(cl, ctx)
            if old["state"] != new["state"]:
                changed.append((d.isoformat(), new["rule"], old["state"], new["state"]))
            assert new["state"] not in BUY_STATES or old["state"] in BUY_STATES, "the fix never loosens"
    monkeypatch.setattr(X, "_later_failed", real)
    assert changed == LATER_FAILED_CHANGED.get(sym, []), (sym, changed)


# ═══════════════════ a crossed winner holds a failed break between its start and its own cross (round 3) ═══════════
# The first late-night fix collected later failed breaks only for a winner that had NOT crossed. A winner that crossed
# AFTER a failed look-back break inside its own span (an older cross still holding sent `_pick` past that break) read
# Buy-ready with no history. `_later_failed` now runs for every winner; for a crossed winner it collects the failed
# breaks with winner start <= cross < the winner's own first cross. Both NEGATIVE tests below fail when the call in
# `read_all` gets back its old `and got[1]["first_cross_i"] is None`.
def _stopped_b_shape():
    """A (62→68, pivot 10.2) breaks on bar 70 and holds; B (69→71, pivot 11.0, stop 10.4) breaks on bar 72 and trades
    at its stop on bar 73; C (71→74, pivot 11.1) breaks on bar 75, the as-of session, on 3× volume."""
    c = [10.0] * 70 + [10.5, 10.7, 11.05, 10.7, 10.9, 11.2]
    v = [1e6] * 75 + [3e6]
    lows = list(c)
    lows[73] = 10.4
    b = X.Bars(TD.frame(c, v, pad=0, lows=lows, start=100))
    ws = [_w(62, 68, 10.2, 9.5), _w(69, 71, 11.0, 10.4), _w(71, 74, 11.1, 10.4), _w(75, 75, 11.3, 10.8, current=True)]
    return b, ws


def test_NEGATIVE_a_crossed_winner_that_holds_a_stopped_break_behind_an_older_cross_is_never_buy_ready():
    """Verifier round 3 (syn.py): before the fix ('buy_ready', []) with an empty history."""
    b, (a, bw, cw, cur) = _stopped_b_shape()
    assert b.full[75], "the breakout bar must be a full session for the volume read"
    cx, prior = X.read_all([a, bw, cw, cur], b)
    assert (cx["state"], cx["pivot"], cx["first_cross"], cx["window_start_i"]) == ("crossed", 11.1, b.day(75), 71)
    assert [(p["pivot"], p["first_cross"], p["outcome"], p["failed_on"]) for p in prior] == [
        (11.0, b.day(72), X.PRIOR_STOPPED, b.day(73))]
    assert X.decide(cx, complete=True) == ("watch", [_holds(b, 72, 73)])
    no_a, prior_no_a = X.read_all([bw, cw, cur], b)
    assert X.decide(no_a, complete=True) == X.decide(cx, complete=True) and prior_no_a == prior, \
        "the holding older cross A must not change the read"
    alone, _ = X.read_all([cw, cur], b)
    assert X.decide(alone, complete=True) == ("buy_ready", []), "without the failed break C is Buy-ready"


COMP_SHAKE = date(2025, 7, 22)
COMP_REBREAK = date(2025, 7, 23)


def test_NEGATIVE_comp_cheat_rebreak_after_a_shakeout_to_the_stop_is_never_buy_ready():
    """Verifier round 3 (reach.py): COMP frozen bars, only two sessions edited. On 2025-07-21 the 07-02 → 07-18 pause
    (pivot 6.775, stop 6.12) breaks while the 06-12 / 06-20 breaks of 07-09 still hold, and the 07-10 → 07-21 pause
    (pivot 7.02) reads Ready. Edit 07-22 to a shakeout to that stop (low 6.12) and 07-23 to a re-break of 7.02 on 4×
    the 50-session volume. Before the fix: SST-CH-LOW Buy-ready at 7.02 with prior []. It holds the stopped break."""
    m = FX.meta("COMP")
    f = m["frame"].copy()
    f["volume"] = f["volume"].astype(float)
    days = [t.date() for t in f.index]
    i = days.index(COMP_SHAKE) - 1
    base = CH.read(BR.closed(m, as_of=days[i]), _ctx("COMP"))
    assert (base["rule"], base["state"], base["pivot"]) == ("SST-CH-LOW", "ready", pytest.approx(7.02))
    stop, c0, hi = 6.12, float(f["close"].iloc[i]), float(f["high"].iloc[i])
    assert (c0, hi) == (6.95, 7.02)
    v = float(f["volume"].iloc[i - 49:i + 1].mean())
    mid = (stop + c0) / 2
    col = {k: f.columns.get_loc(k) for k in ("open", "high", "low", "close", "volume")}
    for r, vals in ((i + 1, (c0, c0, stop, mid, v * 0.6)),
                    (i + 2, (mid, hi * 1.003 * 1.002, mid, hi * 1.003, v * 4))):
        for k, x in zip(("open", "high", "low", "close", "volume"), vals):
            f.iloc[r, col[k]] = x
    r = CH.read(BR.closed({**m, "frame": f}, as_of=COMP_REBREAK), _ctx("COMP"))
    assert (r["rule"], r["state"], r["cross"]["state"]) == ("SST-CH-LOW", "watch", "crossed")
    assert r["pivot"] == pytest.approx(7.02) and r["cross"]["first_cross"] == "2025-07-23"
    assert r["cross"]["window"]["start"] == "2025-07-10" and r["cross"]["window"]["end"] == "2025-07-21"
    assert r["reasons"] == ["holds the breakout of 2025-07-21 that failed on 2025-07-22"]
    got = [(p["rule"], p["pivot"], p["stop"], p["first_cross"], p["outcome"], p["failed_on"])
           for p in r["prior_breakouts"]]
    assert got == [("SST-CH-LOW", 6.775, 6.12, "2025-07-21", X.PRIOR_STOPPED, "2025-07-22")]


def test_a_break_that_fails_after_the_winners_own_holding_cross_does_not_block_it():
    """The documented exception (PGR 2025-05-01 shape): A (52→59, pivot 10.40) breaks on bar 62 on 3× volume and
    holds; a later look-back window B (55→62, pivot 10.60) breaks on bar 63 and closes back under on bar 64. B failed
    AFTER A's own cross, so A is not holding it: A stays Buy-ready with no history, the same read as without B. Fails
    when the bound `first_cross < the winner's own first cross` is dropped from `_later_failed`."""
    c = [10.0] * 62 + [10.5, 10.65, 10.5]
    v = [1e6] * 62 + [3e6, 1e6, 1e6]
    b = X.Bars(TD.frame(c, v, pad=0, start=100))
    assert b.full[62]
    a, bw, cur = _w(52, 59, 10.4, 9.9), _w(55, 62, 10.6, 10.2), _w(55, 64, 10.7, 10.2, current=True)
    assert X._judge(bw, b)["state"] == X.CROSSED_AND_LOST and X._judge(bw, b)["first_cross_i"] == 63
    cx, prior = X.read_all([a, bw, cur], b)
    assert (cx["state"], cx["pivot"], cx["first_cross"]) == ("crossed", 10.4, b.day(62))
    assert prior == [] and cx["holds_failed_breakout"] is None
    assert X.decide(cx, complete=True) == ("buy_ready", [])
    without_b, _ = X.read_all([a, cur], b)
    assert X.decide(without_b, complete=True) == X.decide(cx, complete=True)
