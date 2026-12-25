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

[his answer 1, 2026-12-24 late] "hold Watch when an earlier breakout fails inside the candidate month's actual base
window, even if the breakout began before it. Preserve the earlier failed event; a genuinely fresh base starting after
failure may independently qualify." Two changes, monthly only (`cross` marks set by `read_mo`): a monthly window also
holds a break that FAILED inside its own sessions (`hold_failed_inside`), and an earlier month that missed the cut is
read for its break as history only (`history_only`, never the row's pivot). BMBL 2026-12-24 (October's 6.00 high broke
11-12, failed 11-13) reads Watch on geometry alone. `_pre` = the read before that answer.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

import pytest

from tests import _sst_fixtures as FX
from tests import test_sst_detectors as TD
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


def _pre(monkeypatch):
    """The read before his answer 1 (2026-12-24 late): no history-only month, no fail-inside hold."""
    monkeypatch.setattr(CT, "_history_month", lambda *a, **k: None)
    monkeypatch.setattr(X, "_failed_inside", lambda *a, **k: None)
    monkeypatch.setattr(X, "_holds", lambda p, w: int(w["start"]) <= p["_cross_i"])


def _old(monkeypatch):
    """The read as it was before HIS CALL #15: no earlier month handed at all."""
    _pre(monkeypatch)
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
# [his answer 1, 2026-12-24 late] today's read against the read before it: every move is a hold (Watch, pivot kept).
ANSWER1_CHANGED = {
    "BMBL": [(d, "ready", "watch") for d in ("2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04",
        "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15",
        "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24",)],
    "MPC": [(d, "ready", "watch") for d in ("2025-06-30",)],
    "GILD": [(d, "ready", "watch") for d in ("2026-09-30", "2026-10-01", "2026-10-07", "2026-10-08", "2026-10-09",
        "2026-10-12", "2026-10-13", "2026-10-14",)],
    "WTRG": [(d, "ready", "watch") for d in ("2025-09-30",)],
    "CUZ": [(d, "ready", "watch") for d in ("2026-07-31", "2026-08-03", "2026-11-30", "2026-12-01", "2026-12-02",
        "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-11", "2026-12-14",
        "2026-12-15", "2026-12-17", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24",)],
    "EXEL": [(d, "ready", "watch") for d in ("2026-08-03", "2026-08-04", "2026-08-05",)],
    "DT": [(d, "ready", "watch") for d in ("2025-06-30", "2025-07-01", "2025-07-02",)],
    "IMVT": [(d, "ready", "watch") for d in ("2026-08-04", "2026-08-05", "2026-08-06", "2026-08-07", "2026-08-10",
        "2026-08-11",)],
    "FAST": [(d, "ready", "watch") for d in ("2025-06-30", "2025-09-30", "2025-10-02", "2025-10-03", "2026-09-30",
        "2026-10-01", "2026-10-02", "2026-10-05", "2026-10-06", "2026-10-07", "2026-10-08", "2026-10-09",)],
    "PGR": [(d, "ready", "watch") for d in ("2026-11-30", "2026-12-02", "2026-12-04", "2026-12-07", "2026-12-08",
        "2026-12-09",)],
    "SPY": [(d, "ready", "watch") for d in ("2025-08-29", "2025-09-02", "2025-09-03", "2025-09-04", "2026-05-29",
        "2026-09-30", "2026-10-01", "2026-10-02",)],
}
HELD = {("GILD", "2025-07-31"), ("GILD", "2025-08-01"), ("GILD", "2025-08-05"), ("YUM", "2025-08-04"),
        ("SPY", "2026-09-16")}


@pytest.mark.parametrize("sym", FX.names())
def test_NEGATIVE_the_monthly_change_moves_only_the_known_rows_and_never_loosens(sym, monkeypatch):
    """One pass per name, three reads per session: today's (`new`), before his answer 1 (`pre`), before HIS CALL #15
    (`old`). pre vs old = MO_CHANGED (unchanged pins); new vs pre = ANSWER1_CHANGED, every one a hold."""
    m = FX.meta(sym)
    ctx = _ctx(sym)
    days = [ts.date() for ts in m["frame"].index]
    new = {d: CT.read_mo(BR.closed(m, as_of=d), ctx) for d in days}
    _pre(monkeypatch)
    pre = {d: CT.read_mo(BR.closed(m, as_of=d), ctx) for d in days}
    monkeypatch.setattr(CT, "_month_passes", lambda *a, **k: False)
    changed, changed1 = [], []
    for d in days:
        old = CT.read_mo(BR.closed(m, as_of=d), ctx)
        p, n = pre[d], new[d]
        assert p["state"] not in BUY_STATES or old["state"] in BUY_STATES, ("the change never loosens", sym, d)
        assert n["state"] not in BUY_STATES or p["state"] in BUY_STATES, ("answer 1 never loosens", sym, d)
        if old["state"] != p["state"]:
            changed.append((d.isoformat(), old["state"], p["state"]))
            held = any(x.startswith(X.HOLDS_FAILED) for x in p["reasons"])
            assert held == ((sym, d.isoformat()) in HELD), (sym, d, p["reasons"])
            if not held:
                assert p["cross"]["state"] == X.CROSSED and p["cross"]["window_end_i"] < old["cross"]["window_end_i"]
        if p["state"] != n["state"]:
            changed1.append((d.isoformat(), p["state"], n["state"]))
            assert any(x.startswith(X.HOLDS_FAILED) for x in n["reasons"]), (sym, d, n["reasons"])
            assert n["cross"]["holds_failed_breakout"] is not None
            assert (n["pivot"], n["stop"], n["sub"]) == (p["pivot"], p["stop"], p["sub"]), "a hold never moves the pivot"
    assert changed == MO_CHANGED.get(sym, []), (sym, changed)
    assert changed1 == ANSWER1_CHANGED.get(sym, []), (sym, changed1)


def test_the_changed_rows_add_up():
    assert sum(len(v) for v in MO_CHANGED.values()) == 40 and len(HELD) == 5
    assert all(o in BUY_STATES and n == "watch" for v in MO_CHANGED.values() for _d, o, n in v)
    assert sum(len(v) for v in ANSWER1_CHANGED.values()) == 85 and len(ANSWER1_CHANGED) == 11
    assert all(o in BUY_STATES and n == "watch" for v in ANSWER1_CHANGED.values() for _d, o, n in v)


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


def _june_wide(n):
    """June made wide (95, then 100/102: about 9% against a cut near 7%): it misses the monthly cut."""
    return [95.0] + [100.0 if k % 2 == 0 else 102.0 for k in range(n - 1)], 1e6


def test_NEGATIVE_a_month_that_failed_its_own_cut_is_no_pivot_but_its_failed_break_holds(monkeypatch):
    """June missed the cut, so it is no monthly pattern: never the row's pivot (the row is July's). [his answer 1,
    2026-12-24] Its high is still a level: crossed on 07-02 and lost on 07-03, inside July, so July holds it: Watch,
    the break kept as history. Before the answer: Ready, no history."""
    df = _frame([_wide] * 5 + [_june_wide, _crosses], 101.5)
    r = CT.read_mo(df, {"symbol": "SYN"})
    assert (r["state"], r["sub"], r["cross"]["state"]) == ("watch", "month of 2025-07", "not_crossed")
    assert r["reasons"] == ["holds the breakout of 2025-07-02 that failed on 2025-07-03"]
    assert _hist(r) == [(103.02, "2025-07-02", "crossed_and_lost", "2025-07-03")]
    assert [w["end"] for w in r["facts"]["windows_checked"]] == ["2025-07-31"], "June is never a listed pattern"
    _pre(monkeypatch)
    pre = CT.read_mo(df, {"symbol": "SYN"})
    assert (pre["state"], pre["prior_breakouts"], pre["reasons"]) == ("ready", [], [])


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
    """One call. The patterns handed are June (passed its cut) and July (current), both marked to hold a break that
    fails inside them; February–May missed the cut (too short a history, or wide) and go as history only."""
    seen = []
    real = X.read_all

    def spy(windows, closed, rule=None):
        seen.append((rule, [(bool(w.get("current")), bool(w.get("history_only")), bool(w.get("hold_failed_inside")),
                             w["label"]) for w in windows]))
        return real(windows, closed, rule)

    monkeypatch.setattr(X, "read_all", spy)
    CT.read_mo(_scenario_held(), {"symbol": "SYN"})
    assert len(seen) == 1 and seen[0][0] == "SST-MO"
    got = seen[0][1]
    assert [x for x in got if not x[1]] == [(False, False, True, "month of 2025-06"), (True, False, True,
                                                                                      "month of 2025-07")]
    assert [x for x in got if x[1]] == [(False, True, False, f"month of 2025-0{k}") for k in (2, 3, 4, 5)]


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


def test_NEGATIVE_a_break_before_the_current_month_that_fails_inside_it_now_holds_it(monkeypatch):
    """[his answer 1, 2026-12-24 late: "even if the breakout began before it"] June's break (07-02) came before August
    began, but it FAILED on 08-05, inside August's own sessions: August holds it, Watch, pivot unchanged, the break
    kept as history. Before the answer (the break date counted): Ready, no reasons."""
    df = _scenario_broke_before_failed_inside()
    r = CT.read_mo(df, {"symbol": "SYN"})
    assert (r["state"], r["sub"], r["cross"]["state"]) == ("watch", "month of 2025-08", "not_crossed"), r["reasons"]
    assert r["reasons"] == ["holds the breakout of 2025-07-02 that failed on 2025-08-05"]
    assert r["cross"]["holds_failed_breakout"]["failed_on"] == "2025-08-05"
    assert _hist(r) == [(103.02, "2025-07-02", "crossed_and_lost", "2025-08-05")]
    assert [w["end"] for w in r["facts"]["windows_checked"]] == ["2025-06-30", "2025-07-31", "2025-08-29"]
    _pre(monkeypatch)
    pre = CT.read_mo(df, {"symbol": "SYN"})
    assert (pre["state"], pre["reasons"], pre["cross"]["holds_failed_breakout"]) == ("ready", [], None)
    assert pre["pivot"] == r["pivot"] and pre["stop"] == r["stop"]


def test_the_published_monthly_rule_says_what_the_read_does():
    """The SST-STATE text must say what read_all does: after his answer 1 the monthly hold counts the FAILURE inside
    the month too; the other sections keep the break date."""
    notes = " ".join(R.RULES["SST-STATE"]["notes"])
    assert "broke on or after its start and has since failed" in notes
    assert "FAILED inside the pattern's own sessions even though it broke before them" in notes
    assert "a month that missed the cut is read for its break as history only" in notes
    assert "A break that failed before the month began is history only" in notes
    assert "a break before the last month began is history only, even when it fails inside that month" not in notes
    assert "HIS CALL: hold on the date it failed instead" not in notes, "answered 2026-12-24 late"
    assert "Other sections keep the shared rule: there the date that counts is the break." in notes


# ══════════════════ [his answer 1, 2026-12-24 late] a break that FAILS inside the month holds it ══════════════════
def test_bmbl_monthly_holds_octobers_failed_break_on_geometry_alone(monkeypatch):
    """BMBL 2026-12-24: November (11-02 → 11-30, pivot 6.04, stop 5.96) read Ready. October missed the monthly cut
    (the 10-13 deal gap), but its 6.00 high broke on 11-12 (close 6.01) and closed back under on 11-13 (5.99), inside
    November: Watch on geometry alone, pivot and stop unchanged, the failed break kept as history. No deal input here:
    the deal block is a separate cap (test_sst_deals_2026_12_24)."""
    r = _mo("BMBL", "2026-12-24")
    assert (r["state"], r["sub"], r["cross"]["state"]) == ("watch", "month of 2026-11", "not_crossed")
    assert r["pivot"] == pytest.approx(6.04) and r["stop"] == pytest.approx(5.96)
    assert r["reasons"] == ["holds the breakout of 2026-11-12 that failed on 2026-11-13"]
    assert _hist(r) == [(6.0, "2026-11-12", "crossed_and_lost", "2026-11-13")]
    assert r["prior_breakouts"][0]["window_end"] == "2026-10-30" and r["prior_breakouts"][0]["rule"] == "SST-MO"
    assert "2026-10-30" not in [w["end"] for w in r["facts"]["windows_checked"]], "October is never a listed pattern"
    _pre(monkeypatch)
    pre = _mo("BMBL", "2026-12-24")
    assert (pre["state"], pre["prior_breakouts"], pre["reasons"]) == ("ready", [], [])
    assert (pre["pivot"], pre["stop"]) == (r["pivot"], r["stop"])


@pytest.mark.parametrize("day", ["2026-09-10", "2026-09-15", "2026-09-16"])
def test_NEGATIVE_spy_september_rows_are_the_same_read_after_answer_1(day, monkeypatch):
    """The SPY HIS CALL #15 rows: answer 1 adds nothing (no earlier break fails inside the deciding month)."""
    new = _mo("SPY", day)
    _pre(monkeypatch)
    pre = _mo("SPY", day)
    assert (new["state"], new["reasons"], new["pivot"], new["prior_breakouts"]) == \
        (pre["state"], pre["reasons"], pre["pivot"], pre["prior_breakouts"])


def test_NEGATIVE_a_fresh_month_after_a_failed_break_of_a_month_that_missed_the_cut_can_be_ready():
    """June missed the cut; July breaks June's high on 07-02 and fails on 07-03; August is tight and never crossed;
    September develops under August's high. The failure is before August began: August is a fresh base, Ready."""
    df = _frame([_wide] * 5 + [_june_wide, _crosses, _tight(100.5, 101.5)], 101.0)
    r = CT.read_mo(df, {"symbol": "SYN"})
    assert (r["state"], r["sub"], r["reasons"]) == ("ready", "month of 2025-08", [])
    assert r["cross"]["holds_failed_breakout"] is None
    assert X.TRIGGER_NOT_HIT in r["tags"]


# ── the cross read itself, on made-up windows (positions in a 40-session frame) ─────────────────────────────────────
def _bars(closes):
    return X.Bars(TD.frame(closes, [1e6] * len(closes), pad=0, start=100))


def _win(start, end, pivot, stop, **kw):
    return {"start": start, "end": end, "pivot": pivot, "stop": stop, **kw}


E_WIN = (5, 15, 10.4, 9.5)          # an earlier pattern, pivot 10.4
W_WIN = (20, 30, 10.8, 10.0)        # the candidate month, pivot 10.8, never crossed


def _read(closes, *, hold=False, hist=False, w_start=20):
    b = _bars(closes)
    e = _win(*E_WIN, **({"history_only": True} if hist else {}))
    w = _win(w_start, W_WIN[1], W_WIN[2], W_WIN[3], current=True, **({"hold_failed_inside": True} if hold else {}))
    cx, prior = X.read_all([e, w], b)
    return b, cx, prior, X.decide(cx, complete=True)


def _closes(cross, fail, n=40, base=10.0, above=10.45, after=10.3):
    """Flat 10.0; a close of 10.5 over 10.4 on `cross`; 10.45 until `fail`, then 10.3 (back under 10.4)."""
    return [base] * cross + [10.5] + [above] * (fail - cross - 1) + [after] * (n - fail)


def test_NEGATIVE_a_break_before_the_window_that_fails_inside_it_holds_only_with_the_monthly_mark():
    b, cx, prior, (st, why) = _read(_closes(18, 25), hold=True)
    assert (cx["window_start_i"], cx["state"]) == (20, X.NOT_CROSSED)
    assert (st, why) == ("watch", [f"{X.HOLDS_FAILED} {b.day(18)} that failed on {b.day(25)}"])
    assert [(p["first_cross"], p["failed_on"]) for p in prior] == [(b.day(18), b.day(25))]
    _b, _cx, prior0, unmarked = _read(_closes(18, 25), hold=False)
    assert unmarked == ("ready", []) and prior0 == prior, "every other section: the break date counts, history kept"


def test_NEGATIVE_a_break_that_failed_before_the_window_began_never_holds_it():
    _b, _cx, _p, got = _read(_closes(18, 19), hold=True)
    assert got == ("ready", [])


def test_NEGATIVE_a_break_from_before_the_window_that_fails_after_its_end_does_not_hold_it():
    _b, _cx, _p, got = _read(_closes(18, 33), hold=True)
    assert got == ("ready", [])


def test_a_re_crossed_lost_break_still_failed_on_its_day():
    """10.3 on bar 25, then back over 10.4 (10.45) to the end: the earlier window reads `crossed` again, but the
    break failed on bar 25, inside the window: held. Without the mark nothing holds (it is no failed cross)."""
    c = _closes(18, 25)
    c[26:] = [10.45] * (40 - 26)
    b, _cx, prior, got = _read(c, hold=True, hist=True)
    assert got == ("watch", [f"{X.HOLDS_FAILED} {b.day(18)} that failed on {b.day(25)}"])
    assert [p["outcome"] for p in prior] == [X.PRIOR_LOST]
    _b, _cx, prior0, unmarked = _read(c, hold=False, hist=True)
    assert unmarked == ("ready", []) and prior0 == []


def test_NEGATIVE_a_history_only_window_never_sets_the_row():
    """The earlier window's cross (bar 18) still holds and the candidate starts BEFORE it (bar 16): as a pattern the
    earlier window would be the row (crossed). As history only it is never the row: the candidate is judged alone,
    and a cross that still holds is no failed break, so nothing is held."""
    c = [10.0] * 18 + [10.5] + [10.45] * 21
    b, cx, prior, got = _read(c, hold=True, hist=False, w_start=16)
    assert (cx["pivot"], cx["state"]) == (10.4, X.CROSSED)
    b, cx, prior, got = _read(c, hold=True, hist=True, w_start=16)
    assert (cx["pivot"], cx["state"], prior) == (10.8, X.NOT_CROSSED, [])
    assert got == ("ready", [])


def test_NEGATIVE_the_pgr_round_3_shape_is_the_same_read_with_the_monthly_mark():
    """The PGR 2025-05-01 exception (test_sst_prior_breakouts): A breaks on bar 62 and holds; B breaks on 63 and fails
    on 64, AFTER A's own cross and after A's window ended (59). Marking every window changes nothing."""
    c = [10.0] * 62 + [10.5, 10.65, 10.5]
    v = [1e6] * 62 + [3e6, 1e6, 1e6]
    b = X.Bars(TD.frame(c, v, pad=0, start=100))
    plain = [_win(52, 59, 10.4, 9.9), _win(55, 62, 10.6, 10.2), _win(55, 64, 10.7, 10.2, current=True)]
    marked = [{**w, "hold_failed_inside": True} for w in plain]
    a, pa = X.read_all(plain, b)
    m, pm = X.read_all(marked, b)
    assert (m, pm) == (a, pa) and X.decide(m, complete=True) == ("buy_ready", [])


# ── no other section sets either mark ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sym", ["BMBL", "CUZ", "YUM", "CXW", "COMP", "SPY"])
def test_NEGATIVE_only_the_monthly_read_marks_its_windows(sym, monkeypatch):
    from sepa.short_term import cheat_book as CH
    from sepa.short_term import power_play_book as PP
    seen = []
    real = X.read_all

    def spy(windows, closed, rule=None):
        seen.append((rule, {k for w in windows for k in ("history_only", "hold_failed_inside") if w.get(k)}))
        return real(windows, closed, rule)

    monkeypatch.setattr(X, "read_all", spy)
    c = BR.closed(FX.meta(sym), as_of=FX.AS_OF)
    CT.read_5w(c, _ctx(sym))
    PP.read(c, _ctx(sym))
    CH.read(c, _ctx(sym))
    CT.read_mo(c, _ctx(sym))
    others = [(r, k) for r, k in seen if r != "SST-MO"]
    assert others and all(not k for _r, k in others), others
