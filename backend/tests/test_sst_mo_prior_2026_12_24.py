"""SEPA Short Term — the monthly section reads the earlier months too [HIS CALL #15, his answer 2026-12-24 "Yes to #3"].

Before: `contraction.read_mo` handed the one cross read (`cross.read_all`) a single window, the last finished month, so
an EARLIER month's pivot that broke and then failed inside that month never held the row: SPY SST-MO read Ready on
2026-09-10 / 09-15 / 09-16 (pivot 779.37) while the June pivot 760.40 broke on 08-04 and was back under by 09-10.

Now: the earlier months the read already compares with (`SST-MO.prior_months`) are handed to `cross.read_all` too,
each only when it passed the monthly cut itself (as 5W's look-back windows). The rule is NOT forked: the earliest
cross wins while it holds, a failed earlier break is `prior_breakouts` history, and a month that started on or before
that failed break holds it ("holds the breakout of DATE that failed on DATE", never above Watch).

Negative cases are mandatory (Rule #6): the change never loosens a state; a month that failed its own cut is no
pivot; a failed break before the current month began never blocks the fresh month. The frozen names prove behaviour;
they never chose a number.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

import pytest

from tests import _sst_fixtures as FX
from sepa.short_term import bars as BR
from sepa.short_term import contraction as CT
from sepa.short_term import cross as X
from sepa.short_term import rules as R

RS = FX.scan_rows()
BUY_STATES = ("ready", "buy_ready")


@pytest.fixture(autouse=True)
def _price_cache_flag_open(monkeypatch):
    """The same reset test_sst_mcp uses: an earlier test may latch `prices._mongo_disabled`."""
    from sepa import prices
    monkeypatch.setattr(prices, "_mongo_disabled", False)


def _ctx(sym):
    return {"symbol": sym, "rs": RS.get(sym, {}).get("rs")}


def _mo(sym, day):
    return CT.read_mo(BR.closed(FX.meta(sym), as_of=date.fromisoformat(day)), _ctx(sym))


def _old(monkeypatch):
    """The read as it was: no earlier month handed (every earlier month 'fails' its cut)."""
    monkeypatch.setattr(CT, "_month_passes", lambda *a, **k: False)


def _hist(r):
    return [(round(p["pivot"], 2), p["first_cross"], p["outcome"], p["failed_on"]) for p in r["prior_breakouts"]]


# ═══════════════════════════════════════════ the example in HIS CALL #15 ══════════════════════════════════════════
@pytest.mark.parametrize("day", ["2026-09-10", "2026-09-15", "2026-09-16"])
def test_NEGATIVE_spy_monthly_was_ready_and_now_reads_watch(day, monkeypatch):
    new = _mo("SPY", day)
    assert new["state"] == "watch", (day, new["reasons"])
    _old(monkeypatch)
    old = _mo("SPY", day)
    assert (old["state"], old["pivot"], old["prior_breakouts"]) == ("ready", pytest.approx(779.37), [])


@pytest.mark.parametrize("day,ago", [("2026-09-10", 27), ("2026-09-15", 30)])
def test_spy_on_09_10_and_09_15_the_july_pivot_still_holds_so_it_decides(day, ago):
    """read_all, not forked: July's 755.58 pivot crossed first (08-03) and still holds (close 757.83 on 09-10), so the
    earliest cross wins and its pivot is frozen: crossed, Watch 'broke out N sessions ago'. The June 760.40 break
    (08-04) came after that holding cross, so read_all lists it nowhere (the PGR 2025-05-01 rule); May's break is
    the only history."""
    r = _mo("SPY", day)
    assert (r["state"], r["sub"], r["cross"]["state"], r["cross"]["first_cross"]) == (
        "watch", "month of 2026-07", "crossed", "2026-08-03")
    assert r["pivot"] == pytest.approx(755.58) and r["stop"] == pytest.approx(729.10)
    assert f"broke out {ago} sessions ago" in r["reasons"]
    assert r["cross"]["holds_failed_breakout"] is None
    assert _hist(r) == [(758.08, "2026-06-01", "crossed_and_lost", "2026-06-03")]


def test_spy_on_09_16_the_august_month_holds_the_failed_760_40_break():
    """09-16: July's break fails too (close back under 755.58), so the current month (08-03 → 08-31, pivot 779.37)
    decides, and it started before the 08-04 break of the June pivot 760.40 that failed on 09-10: held, Watch."""
    r = _mo("SPY", "2026-09-16")
    assert (r["state"], r["sub"], r["cross"]["state"]) == ("watch", "month of 2026-08", "not_crossed")
    assert r["pivot"] == pytest.approx(779.37) and r["stop"] == pytest.approx(748.80)
    assert r["reasons"] == ["holds the breakout of 2026-08-04 that failed on 2026-09-10"]
    assert _hist(r) == [(758.08, "2026-06-01", "crossed_and_lost", "2026-06-03"),
                        (755.58, "2026-08-03", "crossed_and_lost", "2026-09-16"),
                        (760.40, "2026-08-04", "crossed_and_lost", "2026-09-10")]
    assert all(p["rule"] == "SST-MO" for p in r["prior_breakouts"])


# ═══════════════════════════════════ every frozen row whose state the change moves ════════════════════════════════
# Every frozen name × every session it has (SST-MO only; the other sections never read months). Two ways a row moves:
# HELD = the current month holds an earlier month's failed break (the his-call case); every other row = an earlier
# month's cross that still holds wins (read_all's earliest-cross rule: no fresh setup while it holds).
MO_CHANGED = {
    "GILD": [("2025-07-31", "ready", "watch"), ("2025-08-01", "ready", "watch"), ("2025-08-04", "ready", "watch"),
             ("2025-08-05", "ready", "watch"), ("2025-08-08", "buy_ready", "watch"),
             ("2025-08-14", "buy_ready", "watch"), ("2025-08-15", "buy_ready", "watch")],
    "CBOE": [("2025-07-31", "ready", "watch")],
    "SXT": [("2026-02-10", "buy_ready", "watch"), ("2026-02-11", "buy_ready", "watch")],
    "YUM": [("2025-08-04", "ready", "watch")],
    "SPY": [(d, "ready", "watch") for d in (
        "2025-07-31", "2025-08-01", "2025-08-04", "2025-08-05", "2025-08-06", "2025-08-07", "2025-08-08", "2025-08-11",
        "2026-08-31", "2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-08", "2026-09-09", "2026-09-10",
        "2026-09-11", "2026-09-14", "2026-09-15", "2026-09-16", "2026-09-17", "2026-09-18", "2026-09-21", "2026-09-22",
        "2026-09-23", "2026-09-24", "2026-09-25", "2026-09-28", "2026-09-29")],
}
HELD = {("GILD", "2025-07-31"), ("GILD", "2025-08-01"), ("GILD", "2025-08-05"), ("YUM", "2025-08-04"),
        ("SPY", "2026-09-16")}


@pytest.mark.parametrize("sym", FX.names())
def test_NEGATIVE_the_monthly_change_moves_only_the_known_rows_and_never_loosens(sym, monkeypatch):
    m = FX.meta(sym)
    ctx = _ctx(sym)
    days = [ts.date() for ts in m["frame"].index]
    new = {d: CT.read_mo(BR.closed(m, as_of=d), ctx) for d in days}
    _old(monkeypatch)
    changed = []
    for d in days:
        old = CT.read_mo(BR.closed(m, as_of=d), ctx)
        n = new[d]
        assert n["state"] not in BUY_STATES or old["state"] in BUY_STATES, ("the change never loosens", sym, d)
        if old["state"] != n["state"]:
            changed.append((d.isoformat(), old["state"], n["state"]))
            held = any(x.startswith(X.HOLDS_FAILED) for x in n["reasons"])
            assert held == ((sym, d.isoformat()) in HELD), (sym, d, n["reasons"])
            if not held:
                assert n["cross"]["state"] == X.CROSSED and n["cross"]["window_end_i"] < old["cross"]["window_end_i"]
    assert changed == MO_CHANGED.get(sym, []), (sym, changed)


def test_the_changed_rows_add_up():
    assert sum(len(v) for v in MO_CHANGED.values()) == 40 and len(HELD) == 5
    assert all(o in BUY_STATES and n == "watch" for v in MO_CHANGED.values() for _d, o, n in v)


# ═══════════════════════════════════════════════ synthetic months ═════════════════════════════════════════════════
# Daily bars on the app's own market days, grouped by calendar month (2025). high / low = close ± 1%. Under 200 bars,
# so the 200-day gate is the new-listing exception (listed, tagged). Numbers below shape a test; they choose no cut.
def _wide(n):
    return [95.0 if k % 2 == 0 else 105.0 for k in range(n)], 2e6


def _tight(lo, hi):
    return lambda n: ([lo if k % 2 == 0 else hi for k in range(n)], 1e6)


def _crosses(n):
    """Closes 104 on its 2nd session (over a 100/102 month's 103.02 high), then back to 101/102."""
    return [101.0, 104.0] + [101.0 if k % 2 == 0 else 102.0 for k in range(n - 2)], 1e6


def _frame(plan, dev_close, dev_n=5):
    by = defaultdict(list)
    for d in FX.market_days(date(2025, 1, 2), date(2025, 12, 31)):
        by[(d.year, d.month)].append(d)
    months = sorted(by)
    days, cl, vol = [], [], []
    for mk, fn in zip(months, plan):
        c, v = fn(len(by[mk]))
        days += by[mk]
        cl += c
        vol += [v] * len(c)
    dev = by[months[len(plan)]][:dev_n]
    days += dev
    cl += [dev_close] * dev_n
    vol += [1e6] * dev_n
    df = FX.synth(days, cl)
    df["volume"] = vol
    return df


def _scenario_held():
    """Jan–May wide; June tight (pivot 103.02, stop 99) passes its cut; July (the current month) breaks June's pivot
    on 07-02 and closes back under on 07-03; August (developing) sits 3.4% under July's high 105.04."""
    return _frame([_wide] * 5 + [_tight(100.0, 102.0), _crosses], 101.5)


def test_month_passes_reads_the_one_cut():
    df = _scenario_held()
    done = [x for x in BR.months(df) if x["kind"] != BR.KIND_DEVELOPING]
    n, mult = R.param("SST-MO", "prior_months"), R.param("SST-MO", "contraction_max_mult")
    assert [CT._month_passes(done, k, n, mult) for k in range(len(done))] == [False] * 5 + [True, True]


def test_NEGATIVE_month_passes_refuses_a_short_history_an_unfinished_month_and_a_wide_month():
    df = _scenario_held()
    done = [x for x in BR.months(df) if x["kind"] != BR.KIND_DEVELOPING]
    n, mult = R.param("SST-MO", "prior_months"), R.param("SST-MO", "contraction_max_mult")
    assert not CT._month_passes(done, n - 1, n, mult), "fewer than prior_months before it"
    bad = [dict(x) for x in done]
    bad[2]["kind"] = BR.KIND_GAP
    assert not CT._month_passes(bad, 5, n, mult), "an incomplete month in its comparison"
    assert not CT._month_passes(done, 4, n, mult), "a wide month is no monthly pivot"
    r6 = CT._range_pct(done[5])
    widest = max(CT._range_pct(x) for x in done[:5])
    assert CT._month_passes(done, 5, n, r6 / widest), "exactly at the cut passes"
    assert not CT._month_passes(done, 5, n, r6 / widest * 0.999)


def test_NEGATIVE_an_earlier_months_failed_break_inside_the_current_month_holds_it(monkeypatch):
    df = _scenario_held()
    r = CT.read_mo(df, {"symbol": "SYN"})
    assert (r["state"], r["sub"], r["cross"]["state"]) == ("watch", "month of 2025-07", "not_crossed")
    assert r["reasons"] == ["holds the breakout of 2025-07-02 that failed on 2025-07-03"]
    assert _hist(r) == [(103.02, "2025-07-02", "crossed_and_lost", "2025-07-03")]
    assert X.NEW_LISTING_TAG in r["tags"]
    _old(monkeypatch)
    old = CT.read_mo(df, {"symbol": "SYN"})
    assert (old["state"], old["prior_breakouts"], old["reasons"]) == ("ready", [], [])


def test_NEGATIVE_a_month_that_failed_its_own_cut_is_no_pivot():
    """June made wide (95, then 100/102: about 9% against a cut near 7%): its high is crossed on 07-02 and lost, but
    June is no monthly pattern, so nothing holds July: Ready, no history."""
    june = lambda n: ([95.0] + [100.0 if k % 2 == 0 else 102.0 for k in range(n - 1)], 1e6)  # noqa: E731
    r = CT.read_mo(_frame([_wide] * 5 + [june, _crosses], 101.5), {"symbol": "SYN"})
    assert (r["state"], r["prior_breakouts"], r["reasons"]) == ("ready", [], [])


def test_NEGATIVE_a_failed_break_before_the_current_month_never_blocks_the_fresh_month():
    """Jan–May wide; June tight; July breaks June's pivot and closes back under; August (the current month) is tight
    and never crossed; September (developing) sits under August's high. The July failure is history only: Ready."""
    df = _frame([_wide] * 5 + [_tight(100.0, 102.0), _crosses, _tight(100.5, 101.5)], 101.0)
    r = CT.read_mo(df, {"symbol": "SYN"})
    assert (r["state"], r["sub"]) == ("ready", "month of 2025-08"), r["reasons"]
    assert r["cross"]["holds_failed_breakout"] is None and r["reasons"] == []
    assert _hist(r) == [(103.02, "2025-07-02", "crossed_and_lost", "2025-07-03")]
    assert X.TRIGGER_NOT_HIT in r["tags"]


def test_NEGATIVE_the_current_month_alone_still_decides_when_no_earlier_month_crossed():
    """June tight, July tight and never over June's high: both handed, no cross anywhere → the current month alone."""
    df = _frame([_wide] * 5 + [_tight(100.0, 102.0), _tight(100.0, 101.5)], 100.8)
    r = CT.read_mo(df, {"symbol": "SYN"})
    assert (r["state"], r["sub"], r["prior_breakouts"]) == ("ready", "month of 2025-07", [])
    assert [w["end"] for w in r["facts"]["windows_checked"]] == ["2025-06-30", "2025-07-31"]


def test_the_monthly_read_still_goes_through_the_one_cross_read(monkeypatch):
    seen = []
    real = X.read_all

    def spy(windows, closed, rule=None):
        seen.append((rule, [bool(w.get("current")) for w in windows]))
        return real(windows, closed, rule)

    monkeypatch.setattr(X, "read_all", spy)
    CT.read_mo(_scenario_held(), {"symbol": "SYN"})
    assert seen == [("SST-MO", [False, True])]


# ═══════════════════ [refix 2026-12-24] the date that counts is the BREAK, not the failure ════════════════════════
def _july_holds_over_june(n):
    """Breaks June's 103.02 on its 2nd session (104) and stays over it all month (104 / 104.5)."""
    return [101.0, 104.0] + [104.0 if k % 2 == 0 else 104.5 for k in range(n - 2)], 1e6


def _august_loses_june(n):
    """Two sessions at 104, then back under June's 103.02 from 08-05 (102 / 102.5)."""
    return [104.0, 104.0] + [102.0 if k % 2 == 0 else 102.5 for k in range(n - 2)], 1e6


def _scenario_broke_before_failed_inside():
    """June pivot 103.02 broken 2025-07-02 (before the current month), lost 2025-08-05 (inside it). The current month
    is August (08-01 → 08-29); September (developing) closes 102.50, under both June's pivot and August's high."""
    return _frame([_wide] * 5 + [_tight(100.0, 102.0), _july_holds_over_june, _august_loses_june], 102.5)


def test_NEGATIVE_a_break_before_the_current_month_that_fails_inside_it_does_not_hold_it():
    """read_all's rule, unchanged: the window holds a failed break only when the BREAK came on or after its start.
    June's break (07-02) is before August began, so its failure on 08-05 is history only: Ready, no reasons."""
    r = CT.read_mo(_scenario_broke_before_failed_inside(), {"symbol": "SYN"})
    assert (r["state"], r["sub"], r["cross"]["state"]) == ("ready", "month of 2025-08", "not_crossed"), r["reasons"]
    assert r["reasons"] == [] and r["cross"]["holds_failed_breakout"] is None
    assert _hist(r) == [(103.02, "2025-07-02", "crossed_and_lost", "2025-08-05")]
    assert [w["end"] for w in r["facts"]["windows_checked"]] == ["2025-06-30", "2025-07-31", "2025-08-29"]


def test_the_published_monthly_rule_names_the_break_date_not_the_failure_date():
    """The SST-STATE text must say what read_all does (the old text said 'failed on or after', which was false)."""
    notes = " ".join(R.RULES["SST-STATE"]["notes"])
    assert "pivot that broke on or after the last month's start and has since failed holds the row" in notes
    assert "break that failed on or after the last month's start" not in notes
    assert "a break before the last month began is history only, even when it fails inside that month" in notes
    assert "HIS CALL: hold on the date it failed instead" in notes
