"""🥇 Luk short research — the side-by-side numbers (spec §3.6, package C). Every row here is invented."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from catalysts.medical.reaction import next_market_day
from chart_maps.luk import ledger as LL
from chart_maps.luk.short_research import compare as CP
from chart_maps.luk.short_research import params as SP
from long_term_list import forward as LF

OLD, NEW = "2026-12-23", "2026-12-28"
KEY = SP.EXIT_PRIMARY
DAYS = [NEW, "2026-12-29", "2026-12-30", "2026-12-31"]


def ex(state="closed", r=None, marks=(), date_=NEW, why="stop", flags=(), res="1m"):
    marks = list(marks)
    return {"state": state, "gross_r": r if state == "closed" else None, "marks": marks, "why": why, "flags": list(flags),
            "exit_date": date_ if state == "closed" else None, "known_through": marks[-1][0] if marks else None,
            "legs": [{"res": res}] if state == "closed" else []}


def crit(key, ok, required=True, **k):
    return dict({"key": key, "label": key.title(), "ok": ok, "required": required}, **k)


def ctx(verdict, liquid=True, failed=()):
    return {"verdict": verdict, "failed": list(failed), "criteria": [crit("liquid", liquid), crit("rel_5", None, False)]}


def row(sym="A", day=NEW, state="stopped", r=-1.0, r_now=None, base=None, var=None, verdict="qualified", basis="recorded",
        liquid=True, failed=(), **k):
    base = base or ex(r=r if r is not None else 0.0, date_=day)
    var = var or base
    exits = {v[0]: var for v in SP.EXIT_VARIANTS}
    exits[SP.EXIT_BASE] = base
    cost = {"fees_r": 0.1, "slip_r": 0.1}
    out = {"id": f"{day}|{sym}", "date": day, "symbol": sym, "dup_of": None,
           "ledger": {"state": state, "r": r, "r_now": r_now, "graded": state != "open" or r_now is not None,
                      "through_date": day if state != "open" or r_now is not None else None},
           "context": ctx(verdict, liquid, failed) if verdict else None, "context_basis": basis if verdict else None,
           "late": False, "old_rules": False, "exits": exits, "costs": dict({x: cost for x in exits}, ledger=cost)}
    out.update(k)
    return out


def cells(rows, part="holdout", key=KEY):
    return CP.cells(rows, key, part=part)


# ── the baseline ─────────────────────────────────────────────────────────────────────────────────────────────────
def record_like():
    """Shaped like the record: 32 rows, 29 filled, 21 stops, 1 EMA exit, 7 open of which 3 are marked, 3 no entry."""
    rows = [row(f"S{i}", OLD, r=-1.0 - i / 100) for i in range(21)]
    rows.append(row("E", OLD, state="ema9_close", r=0.18))
    rows += [row(f"O{i}", OLD, state="open", r=None, r_now=v) for i, v in enumerate((5.3, 0.2, -0.4, None, None, None, None))]
    return rows + [row(f"N{i}", OLD, state="no_entry", r=None) for i in range(3)]


def test_the_baseline_cell_is_the_ledgers_own_count_key_by_key():
    rows = record_like()
    want, _ = LL.counts_of([dict(r["ledger"], dup_of=None) for r in rows], 1, side="short")
    got = cells(rows, "illustration")["ledger"]["today"]
    assert (got["n"], got["mean"], got["n_open"]) == (want["filled"], want["mean_r_closed"], want["open"]) == (29, got["mean"], 7)
    assert got["n_closed"] == want["stopped"] + want["ema9_exits"] == 22
    assert got["win_pct"] == round(100 * want["closed_positive"] / 22, 1) and got["stop_pct"] == round(2100 / 22, 1)
    assert got["n_marked"] == 25 and got["marked_mean"] > got["mean"]
    assert cells(rows, "illustration")["counts"]["n_ungraded"] == 4
    assert cells(rows)["ledger"]["today"]["n"] == 0


def test_negative_a_stop_opened_over_moves_the_replay_and_never_the_baseline():
    r = row(r=-1.4545, base=ex(r=-1.6061, why="stop_gap"))
    c = cells([r])
    assert c["ledger"]["today"]["mean"] == -1.4545 and c["replay"]["base_replay"]["mean"] == -1.6061
    assert CP.parity([r])[0]["why"] == CP.WHY_GAP


def test_a_duplicate_and_an_unfilled_claim_enter_no_cell():
    rows = [row("A"), row("A", dup_of="x"), row("B", state="no_entry", r=None), row("C", state="pending", r=None)]
    c = cells(rows)
    assert c["ledger"]["today"]["n"] == 1 and c["replay"]["exit"]["n"] == 1 and c["ledger"]["context"]["n"] == 1


def test_after_costs_is_the_mean_less_each_rows_fees_and_slippage_and_unknown_costs_are_not_zero():
    a, b = row("A"), row("B", r=-2.0)
    assert cells([a, b])["ledger"]["today"]["after_mean"] == pytest.approx(-1.7)
    b["costs"]["ledger"] = None
    got = cells([a, b])["ledger"]["today"]
    assert got["after_mean"] is None and got["mean"] == -1.5


# ── the exit difference ──────────────────────────────────────────────────────────────────────────────────────────
BASE_ON = ex("open", marks=[(DAYS[0], 1.0), (DAYS[1], 2.0), (DAYS[2], 5.0), (DAYS[3], 7.0)])
OUT_AT_5 = ex(r=5.0, marks=[(DAYS[0], 1.0), (DAYS[1], 2.0), (DAYS[2], 5.0), (DAYS[3], 5.0)], date_=DAYS[2], why="time_limit")


def test_an_open_partner_counts_the_two_r_left_behind():
    d = CP.paired([row(base=BASE_ON, var=OUT_AT_5)], KEY)
    assert d["mean"] == -2.0 and d["closed_mean"] is None and (d["n"], d["closed_n"], d["n_base_open"]) == (1, 0, 1)


def test_a_pair_is_valued_at_the_last_close_both_sides_saw():
    blind = ex("not_observable", marks=[(DAYS[0], 1.0), (DAYS[1], 2.0)], why="session not fully saved")
    d = CP.paired([row(base=blind, var=OUT_AT_5)], KEY)
    assert d["mean"] == 0.0 and d["n_unseen"] == 0                  # the variant was not out yet at that close: its mark
    early = ex(r=1.5, marks=[(DAYS[0], 1.5)], date_=DAYS[0])
    assert CP.paired([row(base=blind, var=early)], KEY)["mean"] == -0.5


def test_two_sides_still_on_meet_at_the_earlier_last_seen_close():
    blind = ex("not_observable", marks=[(DAYS[0], 1.0), (DAYS[1], 3.0)], why="session not fully saved")
    assert CP.paired([row(base=BASE_ON, var=blind)], KEY)["mean"] == 1.0          # 3.0 less 2.0, both at the second close


def test_negative_a_side_never_seen_is_counted_and_not_valued():
    dark = ex("not_observable", why="prior lows not known")
    d = CP.paired([row(base=BASE_ON, var=dark), row("B", r=-1.0, var=ex(r=0.0))], KEY)
    assert d["n_unseen"] == 1 and d["n"] == 1 and d["mean"] == 1.0
    c = cells([row(base=BASE_ON, var=dark)])
    assert c["counts"]["n_not_observable"] == {"prior lows not known": 1}
    assert c["replay"]["exit"]["n"] == 1 and c["replay"]["exit"]["n_closed"] == 0 and c["replay"]["exit"]["marked_mean"] is None


def test_costs_come_off_both_sides_of_a_pair():
    r = row(r=-1.0, var=ex(r=0.0))
    r["costs"][KEY] = {"fees_r": 0.1, "slip_r": 0.4}
    d = CP.paired([r], KEY)
    assert d["mean"] == 1.0 and d["after_mean"] == pytest.approx(0.7)


def test_no_target_is_counted():
    assert cells([row(var=ex(r=0.0, flags=["no_prior_low"]))])["counts"]["n_no_target"] == 1


def test_negative_a_claim_that_was_not_replayed_stays_in_the_baseline():
    r = row(exits={}, costs={"ledger": None})
    c = cells([r])
    assert c["ledger"]["today"]["n"] == 1 and c["counts"]["n_not_observable"] == {CP.NOT_REPLAYED: 1}
    assert c["diff_exit"]["n_unseen"] == 1


# ── context lines ────────────────────────────────────────────────────────────────────────────────────────────────
def test_unknown_is_its_own_arm_and_on_neither_side_of_the_difference():
    rows = [row("Q", r=1.0), row("R", r=-1.0, verdict="rejected"), row("U", r=-50.0, verdict="unknown")]
    c = cells(rows)
    assert c["diff_context"]["mean"] == 2.0 and c["diff_context"]["n"] == 2
    assert (c["ledger"]["context"]["n"], c["ledger"]["rejected"]["n"], c["ledger"]["unknown"]["n"]) == (1, 1, 1)


def test_beyond_liquid_compares_with_the_rejected_that_pass_on_volume():
    rows = [row("Q", r=1.0), row("R", r=-1.0, verdict="rejected"), row("T", r=-3.0, verdict="rejected", liquid=False)]
    c = cells(rows)
    assert c["diff_beyond_liquid"]["mean"] == 2.0 and c["diff_context"]["mean"] == 3.0
    assert c["ledger"]["liquid_only"]["n"] == 2


def judged(verdict, volume, room, trend=True):
    """A context with the volume row, two other required rows and one that is only shown."""
    return {"verdict": verdict, "failed": [], "criteria": [crit("liquid", volume), crit("room", room), crit("trend", trend),
                                                           crit("rel_5", False, False)]}


def test_any_volume_takes_what_only_the_volume_row_turned_away():
    rows = [row("Q", r=1.0, context=judged("qualified", True, True)), row("V", r=-1.0, context=judged("rejected", False, True)),
            row("N", r=-3.0, context=judged("unknown", None, True))]
    c = cells(rows)["ledger"]
    assert (c["any_volume"]["n"], c["any_volume"]["mean"]) == (3, -1.0)
    assert (c["context"]["n"], c["rejected"]["n"], c["unknown"]["n"]) == (1, 1, 1)          # the other lines do not move


@pytest.mark.parametrize("context", [
    judged("rejected", True, False), judged("rejected", False, False), judged("unknown", True, None),
    judged("rejected", False, None), judged("rejected", False, True, trend=None), None, {},
    {"verdict": "rejected", "failed": ["liquid"], "criteria": [crit("liquid", False)]}])
def test_negative_a_failed_or_unknown_row_is_not_any_volume(context):
    assert cells([row(context=context)])["ledger"]["any_volume"]["n"] == 0


def test_any_volume_adds_no_difference():
    got = cells([row("V", context=judged("rejected", False, True))])
    assert {k for k in got if k.startswith("diff_")} == {"diff_exit", "diff_context", "diff_beyond_liquid", "diff_both"}
    assert "any_volume" not in got["replay"]


def test_open_shorts_count_at_the_mark_and_an_ungraded_one_only_as_unseen():
    rows = [row("Q", state="open", r=None, r_now=2.0), row("P", state="open", r=None), row("R", verdict="rejected")]
    d = cells(rows)["diff_context"]
    assert d["mean"] == 3.0 and d["closed_mean"] is None and d["n_unseen"] == 1 and d["n_base_open"] == 1


@pytest.mark.parametrize("change,bucket", [({"context_basis": "rebuilt"}, "n_rebuilt"), ({"late": True}, "n_late"),
                                           ({"old_rules": True}, "n_old_rules"),
                                           ({"context": None, "context_basis": None}, "n_unrecorded")])
def test_negative_the_holdout_reads_no_verdict_that_was_not_recorded_on_time(change, bucket):
    fits = {"context": judged("rejected", False, True)}
    assert cells([row(**fits)])["ledger"]["any_volume"]["n"] == 1
    fits.update(change)
    assert cells([row(**fits)])["ledger"]["any_volume"]["n"] == 0
    c = cells([row(**change)])
    for k in ("liquid_only", "context", "any_volume", "rejected", "unknown"):
        assert c["ledger"][k]["n"] == 0
    assert c["replay"]["both"]["n"] == 0 and c["diff_both"]["n"] == 0 and c["placebo"] is None
    assert c["ledger"]["today"]["n"] == c["replay"]["base_replay"]["n"] == c["replay"]["exit"]["n"] == c["diff_exit"]["n"] == 1
    assert {k: v for k, v in c["counts"].items() if k in CP.CONTEXT_COUNTS and v} == {bucket: 1}
    assert CP.context_from([row(**change)]) is None


def test_both_is_compared_with_todays_exit_on_the_same_judged_claims():
    rows = [row("Q", r=-1.0, var=ex(r=1.0)), row("R", r=-1.0, verdict="rejected"), row("X", r=-9.0, context_basis="rebuilt")]
    c = cells(rows)
    assert c["diff_both"]["mean"] == 2.0 and c["replay"]["base_replay"]["mean"] == pytest.approx(-11 / 3, abs=1e-4)


def test_the_illustration_may_read_a_rebuilt_context_but_never_an_old_rule_one():
    assert cells([row(day=OLD, context_basis="rebuilt")], "illustration")["ledger"]["context"]["n"] == 1
    assert cells([row(day=OLD, old_rules=True)], "illustration")["ledger"]["context"]["n"] == 0
    only = {"day": OLD, "context": judged("rejected", False, True)}
    assert cells([row(context_basis="rebuilt", **only)], "illustration")["ledger"]["any_volume"]["n"] == 1
    assert cells([row(old_rules=True, **only)], "illustration")["ledger"]["any_volume"]["n"] == 0


def test_negative_the_illustration_never_enters_the_holdout():
    out = CP.compare([row("A", OLD), row("B", NEW, r=2.0)])
    assert set(out["holdout"]) == set(out["illustration"]) == {v[0] for v in SP.EXIT_VARIANTS} - {SP.EXIT_BASE}
    for key in out["holdout"]:
        assert out["holdout"][key]["ledger"]["today"]["mean"] == 2.0
        assert out["illustration"][key]["ledger"]["today"]["mean"] == -1.0
    assert out["context_from"] == OLD and CP.compare([])["context_from"] is None
    with pytest.raises(ValueError):
        CP.cells([], KEY, part="all")


def test_an_empty_qualified_arm_is_n_zero_and_no_crash():
    c = cells([row(verdict="rejected")])
    assert c["ledger"]["context"] == {"key": "context", "n": 0, "n_closed": 0, "mean": None, "after_mean": None, "win_pct": None,
                                      "stop_pct": None, "n_stopped": 0, "n_open": 0, "n_marked": 0, "marked_mean": None}
    assert c["diff_context"]["mean"] is None and c["diff_both"]["mean"] is None and c["placebo"] is None
    assert cells([])["note"] == "too few days: 0 of 10"


def test_by_rule_counts_what_failed_what_is_not_known_and_what_failed_alone():
    a = row("A", verdict="rejected", liquid=False, failed=["liquid"])
    b = row("B", verdict="rejected", liquid=False, failed=["liquid", "room"])
    c = row("C", verdict="unknown", liquid=None)
    old = row("D", verdict="rejected", liquid=False, failed=["liquid"], old_rules=True)
    got, = CP.by_rule([a, b, c, old, row("E", state="no_entry", r=None)])
    assert got == {"key": "liquid", "label": "Liquid", "n": 3, "failed": 2, "unknown": 1, "only_failed": 1, "implied": False}


# ── ranges ───────────────────────────────────────────────────────────────────────────────────────────────────────
def market_days(n, first=date(2026, 12, 28)):
    out = [first]
    while len(out) < n:
        out.append(next_market_day(out[-1]))
    return [d.isoformat() for d in out]


def many(days, per=1):
    rng = np.random.default_rng(5)
    return [row(f"S{i}{j}", d, r=float(rng.normal(-1)), base=ex(r=float(rng.normal(-1)), date_=d),
                var=ex(r=float(rng.normal(-0.5)), date_=d), verdict="qualified" if j % 2 else "rejected")
            for i, d in enumerate(days) for j in range(per)]


def test_one_claim_a_date_is_the_house_bootstrap():
    xs = [0.3, -1.0, 2.5, -1.2, 0.0, 4.1]
    units = [(f"2026-01-{i + 1:02d}", x) for i, x in enumerate(xs)]
    assert CP.block_boot(units, draws=500, seed=7, ci_pct=95.0) == pytest.approx(LF.boot_ci(xs, draws=500, seed=7, ci_pct=95.0))


def test_claims_of_one_day_move_together():
    xs = [1.0, 1.0, 1.0, -1.0, -1.0, -1.0]
    lo, hi = CP.block_boot([("a" if x > 0 else "b", x) for x in xs], draws=500, seed=7)
    ilo, ihi = LF.boot_ci(xs, draws=500, seed=7)
    assert (lo, hi) == (-1.0, 1.0) and hi - lo > ihi - ilo
    assert CP.block_boot([]) == (None, None) and CP.block_boot([("a", None)]) == (None, None)


def test_negative_two_dates_give_no_range():
    c = cells(many(market_days(2), per=4))
    assert all(c[k]["lo"] is None and c[k]["hi"] is None for k in ("diff_exit", "diff_context", "diff_beyond_liquid", "diff_both"))
    assert c["enough"] is False and c["note"] == "too few days: 2 of 10" and c["n_dates"] == 2


def test_ten_dates_give_a_range_and_still_no_verdict_word():
    c = cells(many(market_days(SP.CMP_MIN_DATES), per=4))
    assert c["enough"] is True and c["n_weeks"] == 3 and c["note"] == "counting: 3 of 30 entry weeks"
    for k in ("diff_exit", "diff_context", "diff_both"):
        assert c[k]["lo"] < c[k]["mean"] < c[k]["hi"], k
    assert c == cells(many(market_days(SP.CMP_MIN_DATES), per=4))   # the seed is fixed


def test_negative_an_arm_short_of_dates_gives_no_range_even_when_the_part_has_enough():
    rows = [row(f"R{d}", d, verdict="rejected") for d in market_days(12)] + [row(f"Q{d}", d) for d in market_days(3)]
    c = cells(rows)
    assert c["enough"] is True and c["diff_context"]["n_dates"] == 3 and c["diff_context"]["lo"] is None


def test_negative_arms_that_rarely_meet_in_a_redraw_give_no_range():
    a = [(f"a{i}", 1.0) for i in range(1)]
    b = [(f"b{i}", 0.0) for i in range(9)]
    assert CP.block_boot_diff(a, b, draws=500, seed=3) == (None, None)
    assert CP.block_boot_diff([], b) == (None, None)
    both = [(f"b{i}", 1.0) for i in range(9)]
    assert CP.block_boot_diff(both, b, draws=500, seed=3) == (1.0, 1.0)


def test_the_placebo_draws_as_many_claims_on_the_same_dates():
    pool = [("a", 0.0), ("a", 1.0), ("a", 2.0), ("b", 9.0)]
    got = CP.placebo([("a", 2.0)], pool, draws=3000, seed=1)
    assert got["n"] == 1 and got["pool_n"] == 3 and got["median"] == 1.0 and 80 < got["pctile"] < 87
    assert CP.placebo([("a", x) for x in (0.0, 1.0, 2.0)], pool, draws=50, seed=1)["pctile"] == 50.0
    assert CP.placebo([], pool) is None


# ── parity ───────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("r,why", [
    (row(), None),
    (row(state="open", r=None, base=ex(r=-1.0)), CP.WHY_UNGRADED),
    (row(state="open", r=None, r_now=1.0, base=BASE_ON), CP.WHY_UNGRADED),
    (row(base=ex("not_observable", why="session not fully saved")), CP.WHY_NO_BAR),
    (row(base=ex("not_observable", why=CP.NO_DAILY)), CP.NO_DAILY),           # bars are saved; the close is the doubted part
    (row(base=ex(r=-1.2, res="5m")), CP.WHY_5M),
    (row(base=ex(r=-1.2)), CP.WHY_OTHER)])
def test_the_parity_reason(r, why):
    got, = CP.parity([r])
    assert got["why"] == why and (why is None) == (got["diff"] == 0)


# ── what a difference is made of (2026-12-27) ────────────────────────────────────────────────────────────────────
def leg(why, day=NEW):
    return {"why": why, "t": f"{day}T15:00:00+00:00", "frac": 1.0, "px": 1.0, "res": "1m"}


def with_legs(x, *legs):
    return dict(x, legs=list(legs))


def test_the_pairs_an_early_cover_filled_on_are_counted():
    same = with_legs(ex(r=-1.0), leg("stop"))
    early = [with_legs(ex(r=1.0), leg("target"), leg("stop")), with_legs(ex(r=1.0), leg("gap_cover")),
             with_legs(ex(r=1.0), leg("time_limit"))]
    assert CP.paired([row("A", base=same, var=same)], KEY)["n_acted"] == 0
    assert CP.paired([row(str(i), base=same, var=v) for i, v in enumerate(early)] + [row("Z", base=same, var=same)], KEY)["n_acted"] == 3
    assert cells([row(base=same)])["diff_context"]["n_acted"] is None


def test_negative_a_cover_after_the_close_a_pair_is_valued_at_is_not_counted():
    blind = ex("not_observable", marks=[(DAYS[0], 1.0)], why="session not fully saved")
    var = with_legs(ex(r=3.0, marks=[(DAYS[0], 1.0), (DAYS[1], 3.0)], date_=DAYS[1]), leg("target", DAYS[1]))
    d = CP.paired([row(base=blind, var=var)], KEY)
    assert d["mean"] == 0.0 and d["n_acted"] == 0


def test_negative_a_short_that_cannot_be_seen_is_not_an_open_one():
    blind = ex("not_observable", marks=[(DAYS[0], 0.2)], why="split or squeeze, not known")
    rows = [row("A", base=blind), row("B", base=BASE_ON, var=OUT_AT_5), row("C"), row("D", base=ex(r=1.0), var=blind)]
    d = CP.paired(rows, KEY)
    assert (d["n"], d["closed_n"], d["n_base_open"], d["n_blind"], d["n_unseen"]) == (4, 1, 1, 2, 0)
    both = cells(rows)["diff_both"]
    assert both["n_blind"] == 3 and both["n_base_open"] == 1 and both["n"] == sum(both["arms"])
    c = cells(rows)["replay"]
    assert (c["base_replay"]["n_unseen"], c["base_replay"]["n_open"], c["exit"]["n_unseen"]) == (1, 1, 2)
    assert "n_unseen" not in cells(rows)["ledger"]["today"]


def test_an_unpaired_difference_says_how_many_sit_in_each_arm():
    rows = [row("Q")] + [row(f"R{i}", verdict="rejected") for i in range(3)] + [row("P", state="open", r=None, r_now=1.0, verdict="rejected")]
    c = cells(rows)
    assert c["diff_context"]["arms"] == [1, 4] and c["diff_context"]["closed_arms"] == [1, 3]
    assert c["diff_both"]["arms"] == [1, 5]                         # the one that fits sits in both
    assert c["diff_exit"]["arms"] is None


@pytest.mark.parametrize("why", ["split or squeeze, not known", "split after the entry"])
def test_the_parity_reason_of_a_split_sized_move_is_its_own(why):
    assert CP.parity([row(base=ex("not_observable", why=why))])[0]["why"] == why and why in CP.PARITY_WHYS
