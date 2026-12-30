"""chart_maps/luk/sector_undercuts.py — the pure daily rule of the ⤵️ Undercut subtab (spec undercut-tab §3.2 to §3.4, U1,
2026-12-30). Synthetic bars and names only; nothing here reads a store, a clock or a socket.
"""
from __future__ import annotations

import ast
import copy
import random
from datetime import date, time, timedelta
from pathlib import Path

import pandas as pd
import pytest

from catalysts.medical.reaction import is_market_day
from chart_maps import ema_reads as ER
from chart_maps.gajjala.ledger import _D
from chart_maps.luk import constants as LC
from chart_maps.luk import sector_undercuts as SU
from chart_maps.luk import undercut as U
from sepa.short_term import bars as SB
from supply_demand import key_levels as KL

SRC = Path(SU.__file__)
AS_OF = date(2026, 12, 29)


# ── synthetic bars (shared with the build tests) ───────────────────────────────────────────────────────────────
def market_days(n: int, end: date = AS_OF, skip=()) -> list:
    out, d = [], end
    while len(out) < n:
        if is_market_day(d) and d not in skip:
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def frame(closes, lows=None, *, end: date = AS_OF, skip=(), volume=1_000_000.0) -> pd.DataFrame:
    days = market_days(len(closes), end, skip)
    lows = list(lows) if lows is not None else [c - 1.0 for c in closes]
    vols = volume if isinstance(volume, list) else [volume] * len(closes)
    return pd.DataFrame({"open": closes, "high": [max(c, lo) + 1.0 for c, lo in zip(closes, lows)], "low": lows,
                         "close": closes, "volume": vols}, index=pd.DatetimeIndex(pd.to_datetime(days)))


def walk(n: int, seed: int, start: float = 50.0, step: float = 0.025) -> tuple:
    rnd, c, lo = random.Random(seed), [start], []
    for _ in range(n - 1):
        c.append(round(c[-1] * (1 + rnd.gauss(0, step)), 2))
    lo = [round(x * (1 - abs(rnd.gauss(0, 0.01))), 2) for x in c]
    return c, lo


def parts(df) -> tuple:
    return ([t.date() for t in df.index], [float(x) for x in df["close"]], [float(x) for x in df["low"]],
            SB.weeks({"closed": df, "partial": None}))


def run(rows, level=100.0, *, fixed=False):
    """`rows` = [(close, low)], one fixed level for every session unless `level` is a list."""
    days = market_days(len(rows))
    bars = [SU.Bar(d.isoformat(), float(c), float(lo)) for d, (c, lo) in zip(days, rows)]
    levels = level if isinstance(level, list) else [level] * len(rows)
    return SU.chain(bars, levels, fixed=fixed), [d.isoformat() for d in days]


CALM = (105, 104)                                               # closes above, never touches the level


# ── the chain ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_undercut_and_back_above_the_same_session():
    ev, d = run([CALM, CALM, CALM, CALM, CALM, (102, 98)])
    assert ev == {"state": "forming", "undercut_day": d[5], "level": 100.0, "level_day": d[4], "low": 98.0, "reclaim_day": d[5],
                  "again_day": None, "failed_day": None, "failed_before": None}


def test_back_above_the_next_session_with_the_lowest_low_in_between():
    ev, d = run([CALM, CALM, CALM, (99, 98), (98, 95), (101, 97)])
    assert (ev["state"], ev["undercut_day"], ev["reclaim_day"], ev["low"]) == ("forming", d[3], d[5], 95.0)


def test_never_back_above_stays_undercut():
    ev, d = run([CALM, CALM, CALM, (99, 98), (98, 95), (99.5, 97)])
    assert (ev["state"], ev["undercut_day"], ev["reclaim_day"], ev["low"]) == ("undercut", d[3], None, 95.0)


def test_the_low_traded_again_after_a_reclaim_fails_it_even_when_the_close_is_above():
    ev, d = run([CALM, CALM, CALM, (102, 98), (101, 98), CALM], [100.0] * 4 + [97.5, 97.5])
    assert (ev["state"], ev["failed_day"], ev["low"]) == ("failed", d[4], 98.0)      # at the low is enough
    ev, d = run([CALM, CALM, CALM, (102, 98), (99, 97), (104, 101)])
    assert (ev["state"], ev["failed_day"], ev["low"]) == ("failed", d[4], 98.0), "the level is never moved after a failure"


def test_failed_then_a_new_one_the_same_session_carries_failed_before():
    ev, d = run([CALM, CALM, CALM, (102, 98), (101, 97), CALM])
    assert (ev["state"], ev["undercut_day"], ev["low"], ev["failed_before"]) == ("forming", d[4], 97.0, d[4])


@pytest.mark.parametrize("fixed", [True, False])
def test_forming_then_a_close_under_the_level_is_undercut_again(fixed):
    ev, d = run([CALM, CALM, (102, 96), (101, 100.5), (99, 97), (99.5, 98)], fixed=fixed)
    assert (ev["state"], ev["undercut_day"], ev["reclaim_day"], ev["again_day"], ev["low"]) == (
        "undercut", d[2], d[2], d[4], 96.0)
    ev, d = run([CALM, CALM, (102, 96), (101, 100.5), (100, 97), (101, 98)], fixed=fixed)
    assert (ev["state"], ev["reclaim_day"], ev["low"]) == ("forming", d[5], 96.0), "at the level is not above it"


def test_a_pinned_level_is_judged_after_the_week_turned():
    """The week's low moves from 100 to 90 on the fourth session; the event keeps the 100 it was made on."""
    rows, levels = [CALM, CALM, (99, 98), (99, 98.5), (99.5, 98.5), (101, 99)], [100.0] * 3 + [90.0] * 3
    assert run(rows, levels, fixed=True)[0]["state"] == "forming"
    assert run(rows[:5], levels[:5], fixed=True)[0]["state"] == "undercut", "99.5 is above 90 and still under its own 100"


def test_under_since_before_the_window_and_back_above_is_counted_not_an_event():
    ev, _ = run([(98, 97), (97, 96), (98, 97), (102, 97), CALM, CALM])
    assert ev == {"state": "back_long"}
    ev, d = run([(98, 97), (102, 97), CALM, (99, 98), (99, 98), (99, 98)])
    assert (ev["state"], ev["undercut_day"]) == ("undercut", d[3]), "a later real undercut is an event"
    assert run([(98, 97)] * 6)[0] is None, "still under: nothing happened inside the window"


def test_a_new_weeks_low_is_a_new_level_the_name_is_not_already_under():
    """Under the old week's low, above the new one: it never crossed the new one, so it is not back above it either."""
    levels = [72.0] * 4 + [68.38] * 2
    assert run([(69.5, 69.0)] * 6, levels, fixed=True)[0] is None
    # a real undercut and reclaim on the first session of the new week, its low traded again the next day
    mbx = [(70.5, 69.8), (70.1, 69.4), (69.8, 69.1), (69.55, 68.9), (68.44, 67.41), (67.9, 67.17)]
    ev, d = run(mbx[:-1], levels[:-1], fixed=True)
    assert (ev["state"], ev["undercut_day"], ev["low"]) == ("forming", d[4], 67.41)
    ev, d = run(mbx, levels, fixed=True)
    assert (ev["state"], ev["undercut_day"], ev["failed_day"], ev["level"]) == ("failed", d[4], d[5], 68.38)
    still = run([(65, 64)] * 4 + [(66, 65), (69, 66)], levels, fixed=True)[0]
    assert still == {"state": "back_long"}, "under the new low as well: already under it"


def test_negative_exactly_at_the_level():
    assert run([CALM] * 5 + [(102, 100)])[0] is None, "a low at the level is no undercut"
    ev, _ = run([CALM] * 4 + [(99, 98), (100, 98.5)])
    assert ev["state"] == "undercut", "a close at the level is not back above"


def test_negative_the_first_session_has_no_close_before_it():
    assert run([(102, 98)])[0] is None
    assert run([])[0] is None


def test_negative_an_event_older_than_the_window_is_none():
    old = [CALM, (102, 98)] + [CALM] * SU.EVENT_SESSIONS
    assert run(old)[0] is None and run(old[:-1])[0]["state"] == "forming"


def test_negative_an_unknown_level_gives_no_event_and_never_a_zero():
    assert run([CALM] * 5 + [(102, 98)], [None] * 6)[0] is None
    assert run([CALM] * 4 + [(99, 98), (99, 97)], [100.0] * 4 + [None, 100.0])[0] is None


# ── the levels ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_each_level_is_what_was_known_the_session_before():
    days, c, lo, weeks = parts(frame(*walk(140, 3)))
    got, n = SU.levels_before(days, c, weeks), len(days)
    assert set(got) == set(SU.KINDS) and {len(v) for v in got.values()} == {SU.EVENT_SESSIONS + 1}
    for size in ER.EMA_READ_SPANS:
        line = ER.ema_series(c, size)
        assert got[f"ema{size}"] == [line[i - 1] for i in range(n - 6, n)]
    nxt = SU.next_levels(days, c, lo, weeks)
    assert nxt["ema9"] == ER.ema_series(c, 9)[-1] and nxt["pdl"] == lo[-1]


def test_weekly_levels_come_from_the_complete_week_just_before():
    df = frame(*walk(140, 4))
    days, c, lo, weeks = parts(df)
    done = SB.completed(weeks)
    assert done[-1]["end"] == "2026-12-24" and weeks[-1]["kind"] == "developing"
    line = ER.ema_series([w["c"] for w in done], LC.LUK_WEEKLY_EMA)
    got = SU.levels_before(days, c, weeks)
    assert days[-3:] == [date(2026, 12, 24), date(2026, 12, 28), date(2026, 12, 29)]
    assert got["wema9"][-3:] == [line[-2], line[-1], line[-1]] and got["pwl"][-3:] == [done[-2]["l"], done[-1]["l"], done[-1]["l"]]
    assert SU.known_day("wema9", "2026-12-28", days, weeks) == "2026-12-24"
    assert SU.known_day("ema21", "2026-12-28", days, weeks) == "2026-12-24"
    assert SU.known_day("ema21", None, days, weeks) == "2026-12-29"


def test_the_prior_week_low_equals_the_key_levels_engine():
    for seed in range(4):
        df = frame(*walk(80, seed))
        days, c, lo, weeks = parts(df)
        got = SU.levels_before(days, c, weeks)["pwl"]
        for back in range(SU.EVENT_SESSIONS + 1):
            i = len(days) - 1 - back
            low = [m for m in KL.period_levels(df.iloc[:i], days[i], ("week",)) if m["kind"] == "low"][0]
            assert got[-1 - back] == pytest.approx(low.get("price", low.get("level")))


def test_after_a_friday_the_next_session_reads_the_week_just_finished():
    end = date(2026, 12, 18)
    days, c, lo, weeks = parts(frame(*walk(120, 6), end=end))
    assert weeks[-1]["kind"] == "complete"
    nxt = SU.next_levels(days, c, lo, weeks)
    assert nxt["pwl"] == weeks[-1]["l"] and SU.known_day("pwl", None, days, weeks) == end.isoformat()
    # a week that a holiday ends on a Thursday is finished on that Thursday
    days, c, lo, weeks = parts(frame(*walk(120, 6), end=date(2026, 12, 24)))
    assert SU.next_levels(days, c, lo, weeks)["pwl"] == weeks[-1]["l"]


def test_negative_a_gap_in_the_week_just_before_makes_both_weekly_levels_unknown():
    days, c, lo, weeks = parts(frame(*walk(140, 7), skip=(date(2026, 12, 22),)))
    got, nxt = SU.levels_before(days, c, weeks), SU.next_levels(days, c, lo, weeks)
    assert got["wema9"][-2:] == [None, None] and got["pwl"][-2:] == [None, None], "never the week before the gap week"
    assert nxt["wema9"] is None and nxt["pwl"] is None and nxt["ema9"] is not None
    assert SU.known_day("pwl", "2026-12-28", days, weeks) is None


def test_no_lookahead_a_later_bar_moves_no_level_and_no_event_of_a_session():
    c, lo = walk(140, 8)
    for cut in range(1, SU.EVENT_SESSIONS):
        c2, lo2 = c[:-cut] + [x * 3 for x in c[-cut:]], lo[:-cut] + [x * 0.2 for x in lo[-cut:]]
        a, b = parts(frame(c, lo)), parts(frame(c2, lo2))
        la, lb = SU.levels_before(a[0], a[1], a[3]), SU.levels_before(b[0], b[1], b[3])
        keep = SU.EVENT_SESSIONS + 2 - cut                      # the session after the last unchanged bar is still the same
        for kind in SU.KINDS:
            assert la[kind][:keep] == lb[kind][:keep], (kind, cut)
            assert la["ema9"][keep:] != lb["ema9"][keep:] or cut == 1, "not vacuous"


def test_no_lookahead_the_unfinished_week_never_moves_the_weekly_levels():
    c, lo = walk(140, 9)
    a = parts(frame(c, lo))
    b = parts(frame(c[:-2] + [c[-2] * 2, c[-1] * 3], lo[:-2] + [1.0, 0.5]))
    for kind in ("wema9", "pwl"):
        assert SU.next_levels(*a)[kind] == SU.next_levels(*b)[kind]


def test_undercut_and_closed_under_is_the_existing_daily_rule():
    """`luk/undercut.py daily_under`: a new close under that day's own EMA. The level here is the EMA of the day before; the
    two say the same on every day of 300 random series."""
    checked = hits = 0
    for seed in range(300):
        c, _lo = walk(64, 1000 + seed)
        days = market_days(64)
        lines = {n: ER.ema_series(c, n) for n in ER.EMA_READ_SPANS}
        for i in (61, 62, 63):
            d1, d2 = days[i].isoformat(), days[i - 1].isoformat()
            r1, r2 = ER.read(c[:i + 1], as_of=days[i]), ER.read(c[:i], as_of=days[i - 1])
            theirs = {e["kind"] for e in U.daily_under(r1, r2, d1, d2, time(16, 0))["events"]}
            mine = set()
            for n in ER.EMA_READ_SPANS:
                bars = [SU.Bar(d2, c[i - 1], c[i - 1]), SU.Bar(d1, c[i], c[i])]
                ev = SU.chain(bars, [lines[n][i - 2], lines[n][i - 1]])
                if ev and ev["state"] == "undercut" and _D(c[i]) < _D(lines[n][i - 1]):
                    mine.add(f"ema{n}")
            assert mine == theirs, (seed, i)
            checked, hits = checked + 3, hits + len(mine)
    assert checked == 2700 and hits > 50


# ── approaching and the one state ──────────────────────────────────────────────────────────────────────────────
def state_of(closes, lows) -> tuple:
    days, c, lo, weeks = parts(frame(closes, lows))
    levels, nxt = SU.levels_before(days, c, weeks), SU.next_levels(days, c, lo, weeks)
    bars = [SU.Bar(d.isoformat(), a, b) for d, a, b in zip(days[-6:], c[-6:], lo[-6:])]
    events = {k: SU.chain(bars, levels[k], fixed=k in SU.FIXED) for k in SU.KINDS}
    near = SU.approaching(c, nxt, {k: v[-SU.EVENT_SESSIONS] for k, v in levels.items()})
    return SU.daily_state(events, near), events, near


def rise(n=120, start=50.0, step=0.5):
    return [start + step * i for i in range(n)]


def test_a_pullback_toward_a_rising_average_is_approaching():
    c = rise() + [114.0, 116.0, 117.0, 116.8, 116.6, 116.4]
    st, _ev, near = state_of(c, [x - 0.05 for x in c])
    assert st["state"] == "approaching" and st["kind"] == near[0]["kind"] and near[0]["dist_pct"] > 0
    assert [r["dist_pct"] for r in near] == sorted(r["dist_pct"] for r in near)


def test_negative_a_strong_name_moving_away_is_quiet():
    c = rise() + [111.0, 113.0, 116.0, 120.0, 125.0]
    st, _ev, near = state_of(c, [x - 0.05 for x in c])
    assert st["state"] == "quiet" and near == [] and st["kind"] is None


def test_negative_approaching_needs_both_ends_above_and_known():
    closes = [100.0] * 5 + [103.0]
    assert SU.approaching([110.0] + [105.0] * 5, {"ema21": 104.0}, {"ema21": 104.0})[0]["kind"] == "ema21"
    assert SU.approaching([110.0] + [105.0] * 5, {"pwl": 104.0}, {"pwl": 104.0}) == [], "a pinned low is not moving"
    assert SU.approaching(closes, {"ema21": 103.5}, {"ema21": 90.0}) == [], "under the level now"
    assert SU.approaching(closes, {"ema21": 102.0}, {"ema21": 101.0}) == [], "was under it then"
    assert SU.approaching(closes, {"ema21": None}, {"ema21": 90.0}) == []
    assert SU.approaching([1.0] * 5, {"ema21": 0.5}, {"ema21": 0.5}) == [], "too few closes"


def ev(state, day, low=98.0, **k):
    base = {"state": state, "undercut_day": day, "level": 100.0, "level_day": "2026-12-21", "low": low, "reclaim_day": None,
            "again_day": None, "failed_day": None, "failed_before": None}
    if state in ("forming", "failed"):
        base["reclaim_day"] = day
    if state == "failed":
        base["failed_day"] = day
    return {**base, **k}


def test_the_newest_change_heads_and_a_tie_goes_failed_forming_undercut_then_the_level_order():
    A, B = "2026-12-28", "2026-12-29"
    st = SU.daily_state({"ema50": ev("failed", A), "ema9": ev("undercut", B), "pwl": None}, [])
    assert (st["state"], st["kind"], st["session"], st["others"]) == ("undercut", "ema9", B, ["ema50"])
    st = SU.daily_state({"ema50": ev("forming", B), "ema21": ev("failed", B), "ema9": ev("undercut", B)}, [])
    assert (st["state"], st["kind"], st["others"]) == ("failed", "ema21", ["ema50", "ema9"])
    st = SU.daily_state({"ema9": ev("forming", B), "ema50": ev("forming", B)}, [])
    assert st["kind"] == "ema50"
    assert SU.when(ev("undercut", A, again_day=B)) == B
    assert SU.daily_state({"ema9": {"state": "back_long"}}, [{"kind": "ema21"}])["state"] == "back_long"


def test_every_synthetic_name_lands_in_exactly_one_bucket():
    seen = {}
    for seed in range(120):
        st, _events, _near = state_of(*walk(110, 5000 + seed))
        assert st["state"] in ("forming", "undercut", "failed", "approaching", "back_long", "quiet")
        seen[st["state"]] = seen.get(st["state"], 0) + 1
    assert sum(seen.values()) == 120 and len(seen) >= 5, seen


# ── the sector tier ────────────────────────────────────────────────────────────────────────────────────────────
ROWS = [{"group": g} for g in ("Healthcare", "Energy", "Technology")]


@pytest.mark.parametrize("sector, up, down, rows, want", [
    ("Healthcare", ["Healthcare"], ["Technology"], ROWS, "lead"),
    ("Technology", ["Healthcare"], ["Technology"], ROWS, "lag"),
    ("Energy", ["Healthcare"], ["Technology"], ROWS, "mediocre"),
    ("Healthcare", ["Healthcare"], ["Healthcare"], ROWS, None),
    ("Energy", [], ["Technology"], ROWS, None), ("Energy", ["Healthcare"], None, ROWS, None),
    ("Healthcare", ["Healthcare"], [], ROWS, None),
    ("Utilities", ["Healthcare"], ["Technology"], ROWS, None), ("Energy", ["Healthcare"], ["Technology"], None, None),
    (None, ["Healthcare"], ["Technology"], ROWS, None), ("", ["Healthcare"], ["Technology"], ROWS, None)])
def test_the_tier_is_the_one_hot_sectors_stored(sector, up, down, rows, want):
    assert SU.sector_tier(sector, up, down, rows) == want


@pytest.mark.parametrize("rank, want", [(1, "lead"), (3, "lead"), (4, "mediocre"), (8, "mediocre"), (9, "lag"), (11, "lag")])
def test_the_tier_a_rank_would_give_uses_the_sources_own_cut(rank, want):
    assert SU.rank_tier(rank, 11, 3, 3) == want


@pytest.mark.parametrize("args", [(None, 11, 3, 3), (4, 0, 3, 3), (4, None, 3, 3), (4, 11, 0, 3), (4, 11, 3, 0), (3, 5, 3, 3)])
def test_negative_no_rank_or_no_usable_cut_is_not_known_never_mediocre(args):
    assert SU.rank_tier(*args) is None


# ── the Mediocre check ─────────────────────────────────────────────────────────────────────────────────────────
def med(rs=((1.0, 1.0),) * 3, own="lead", slopes=("rising",) * 3, spans=(9, 21, 50), tier="mediocre", **k):
    return {"symbol": "MMMM", "tier": tier, "own_tier": own, "rs": [{"n": n, "vs_qqq": a, "vs_sector": b} for n, (a, b) in zip((5, 10, 21), rs)],
            "reads": {"daily": {"emas": [{"span": n, "slope": s} for n, s in zip((9, 21, 50), slopes)],
                                "order": spans and {"strict": True, "spans": list(spans), "text": " > ".join(map(str, spans))}}}, **k}


GOOD, BAD = (1.0, 1.0), (-1.0, 1.0)
FLAT50 = ("rising", "rising", "flat")


@pytest.mark.parametrize("which, r, want", [
    ("off", med(rs=(BAD,) * 3, own="lag"), None),
    ("rs21_lead", med(rs=(BAD, BAD, GOOD)), True), ("rs21_lead", med(rs=(GOOD, GOOD, BAD)), False),
    ("rs21_lead", med(own="mediocre"), False), ("rs21_lead", med(rs=(GOOD, GOOD, (1.0, -0.1))), False),
    ("rs21_slope50", med(own="lag"), True), ("rs21_slope50", med(slopes=FLAT50), False),
    ("rs21_slope50", med(slopes=("rising", "rising", "unknown")), None),
    ("rs21_stack", med(own="lag"), True), ("rs21_stack", med(spans=(21, 9, 50)), False),
    ("rs21_stack", med(slopes=("falling", "rising", "rising")), False), ("rs21_stack", med(spans=None), None),
    ("rs21_stack", med(slopes=("unknown", "rising", "rising")), None),
    ("rs5_lead", med(rs=(GOOD, BAD, BAD)), True), ("rs5_lead", med(rs=(BAD, GOOD, GOOD)), False),
    ("rs_all_lead", med(), True), ("rs_all_lead", med(rs=(GOOD, BAD, GOOD)), False)])
def test_the_mediocre_check_by_each_choice(which, r, want):
    got = SU.med_gate(r, which)
    assert (got and got["pass"]) is want


def test_the_default_choice_is_read_at_call_time(monkeypatch):
    assert LC.LUK_SECTOR_UC_MED_GATE in SU.MED_GATES
    r = med(rs=(BAD, BAD, GOOD))
    assert SU.med_gate(r) == SU.med_gate(r, "rs21_lead") == {"pass": True, "parts": [
        ("vs_qqq", 21, 1.0, True), ("vs_sector", 21, 1.0, True), ("lead", None, "lead", True)]}
    monkeypatch.setattr(LC, "LUK_SECTOR_UC_MED_GATE", "rs_all_lead")
    assert SU.med_gate(r)["pass"] is False
    monkeypatch.setattr(LC, "LUK_SECTOR_UC_MED_GATE", "off")
    assert SU.med_gate(r) is None


def test_negative_what_is_not_known_never_passes_and_a_known_failure_wins():
    none = (None, 1.0)
    assert SU.med_gate(med(rs=(GOOD, GOOD, none)))["pass"] is None
    assert SU.med_gate(med(rs=(GOOD, GOOD, none), own="lag"))["pass"] is False
    assert SU.med_gate(med(own=None))["pass"] is None
    assert SU.med_gate(med(reads={}), "rs21_slope50")["pass"] is None and SU.med_gate(med(reads={}), "rs21_stack")["pass"] is None


@pytest.mark.parametrize("pair", [(0.0, 1.0), (1.0, 0.0), (-0.0, 1.0)])
def test_negative_a_tie_is_not_ahead(pair):
    assert SU.med_gate(med(rs=(GOOD, GOOD, pair)))["pass"] is False
    assert SU.med_gate(med(rs=(GOOD, GOOD, (1e-9, 1e-9))))["pass"] is True, "the unrounded value"


def test_negative_leading_lagging_and_stale_rows_get_no_check_and_an_unknown_choice_raises():
    assert [SU.med_gate(med(rs=(BAD,) * 3, own="lag", tier=t)) for t in ("lead", "lag", None)] == [None] * 3
    assert SU.med_gate({"symbol": "MMMM", "tier": "mediocre", "stale": "old bars"}) is None
    for r in (med(), med(tier="lead")):
        with pytest.raises(KeyError):
            SU.med_gate(r, "rs34_moon")


# ── the trend words ────────────────────────────────────────────────────────────────────────────────────────────
def test_tight_and_turning_up_is_not_tight_and_falling():
    up = rise(100, step=0.6) + [109.4, 109.0, 108.6, 108.4, 108.2, 108.0, 107.9, 107.8]
    down = [160 - x for x in up]
    a, b = SU.trend(ER.read(up), None), SU.trend(ER.read(down), None)
    assert a["key"] == "tightening" and a["text"] == "EMAs tightening over a rising 50"
    assert b["key"] == "weakening" and b["text"] == "50 EMA falling"


def test_a_falling_fast_average_warns_and_a_falling_50_is_weakening():
    d = ER.read(rise(100, step=0.6) + [104.0, 100.0, 97.0, 95.0])
    assert [r["slope"] for r in d["emas"]][0] == "falling" and [r["slope"] for r in d["emas"]][2] == "rising"
    t = SU.trend(d, None)
    assert t["key"] != "weakening" and t["warn"] == "9 EMA falling: a warning, not a veto"
    flat = SU.trend(ER.read([50.0] * 80), None)
    assert flat["warn"] == "9 EMA flat: a warning, not a veto" and flat["key"] == "plain"


def test_the_order_alone_can_be_weakening_and_an_unread_name_says_nothing():
    rows = [{"span": n, "slope": s, "side": "below"} for n, s in ((9, "rising"), (21, "falling"), (50, "rising"))]
    d = {"emas": rows, "order": {"text": "50 > 21 > 9", "strict": True, "spans": [50, 21, 9]}, "compression": {"vs_back": "widening"}}
    assert SU.trend(d, None) == {"key": "weakening", "text": "9 under 21 under 50", "warn": None}
    assert SU.trend(ER.unknown("no bars"), None) == {"key": "plain", "text": None, "warn": None}


# ── risk ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_risk_is_said_against_both_stop_caps_and_never_negative():
    got = SU.risk(42.55, 40.87, 6.4)
    assert round(got["risk_pct"], 1) == 3.9 and got["wide_text"] == "wider than half its daily range (3.2%)"
    assert SU.risk(100.0, 90.0, 6.0)["wide_text"] == "wider than half its daily range (3.0%) and his 5% cap"
    assert SU.risk(100.0, 99.0, 6.0)["wide_text"] is None and SU.risk(100.0, 90.0, None)["wide_text"] == "wider than his 5% cap"
    assert SU.risk(90.0, 90.0, 5.0) is None and SU.risk(89.0, 90.0, 5.0) is None
    assert SU.risk(None, 90.0, 5.0) is None and SU.risk(90.0, None, 5.0) is None


# ── today's stored reads ───────────────────────────────────────────────────────────────────────────────────────
D1, D0 = "2026-12-29", "2026-12-30"


def aplus(**k):
    return {"setup": "pullback_reversal", "session": D0, "at": "09:41", "price": 101.0, "trigger": 100.9, "stop": 99.0,
            "ema9": 102.0, "state": "triggered", **k}


def daily(state="forming", kind="ema21", day=D1, *, nxt=100.0, **k):
    if state in ("quiet", "back_long"):
        return {"state": state, "kind": None, "session": None, "others": [], "events": {}, "next": {}}
    if state == "approaching":
        return {"state": state, "kind": kind, "session": None, "others": [], "events": {}, "next": {kind: nxt}}
    return {"state": state, "kind": kind, "session": day, "others": [], "events": {kind: ev(state, day, **k)}, "next": {kind: nxt}}


def price(p, at="10:05"):
    return {"price": p, "session": D0, "at": at}


def stage(kind, name, t="09:45"):
    return {"kind": kind, "stage": name, "bar_t": f"{D0} {t}", "level": 100.0}


def test_an_a_plus_confirms_the_a_plus_and_leaves_the_level_alone():
    d = daily()
    before = copy.deepcopy(d)
    got = SU.merge_today(d, aplus=[aplus()], last=price(101.0))
    assert (got["state"], got["source"], got["session"], got["kind"]) == ("confirmed", "aplus", D0, "ema21")
    assert got["aplus"][0]["under9"] is True and got["event"] == before["events"]["ema21"] and d == before
    assert SU.merge_today(d, aplus=[aplus(price=103.0)])["aplus"][0]["under9"] is False
    assert SU.merge_today(d, aplus=[aplus(ema9=None)])["aplus"][0]["under9"] is None


def test_an_a_plus_with_no_daily_event_has_no_level_and_says_why():
    for st in ("quiet", "back_long", "approaching"):
        got = SU.merge_today(daily(st), aplus=[aplus()])
        assert (got["state"], got["kind"], got["event"]) == ("confirmed", None, None)
        assert got["level_why"] == "no undercut of a level on daily closes in the last 5 sessions"


def test_an_a_plus_whose_outcome_is_not_known_confirms_nothing_and_fails_nothing():
    got = SU.merge_today(daily("undercut"), aplus=[aplus(state=None)])
    assert (got["state"], got["source"], got["aplus"][0]["unknown"]) == ("undercut", "daily", True)
    assert SU.merge_today(daily("quiet"), aplus=[aplus(state=None)])["state"] == "quiet"
    assert SU.merge_today(daily("quiet"), aplus=[aplus(state=None), aplus(state="stopped", session=D1)])["state"] == "quiet"
    assert SU.merge_today(daily("quiet"), aplus=[aplus(state=None), aplus(session=D1)])["session"] == D1


def test_an_a_plus_beside_an_event_on_another_level_is_two_separate_facts():
    got = SU.merge_today(daily("failed", "wema9"), aplus=[aplus()])
    assert got["state"] == "confirmed" and got["kind"] == "wema9" and got["event"]["state"] == "failed"
    assert "kind" not in got["aplus"][0] and got["level_why"] is None


def test_a_stopped_a_plus_keeps_its_line_and_fails_no_level():
    got = SU.merge_today(daily("undercut"), aplus=[aplus(state="stopped")])
    assert (got["state"], got["source"]) == ("undercut", "daily") and got["aplus"][0]["stopped"] is True
    got = SU.merge_today(daily("quiet"), aplus=[aplus(state="stopped")])
    assert (got["state"], got["source"], got["kind"]) == ("failed", "stopped", None) and got["level_why"]
    got = SU.merge_today(daily("quiet"), aplus=[aplus(state="stopped"), aplus(session=D1)])
    assert got["state"] == "confirmed" and got["session"] == D1 and len(got["aplus"]) == 2


@pytest.mark.parametrize("p, state, under", [(98.0, "failed", True), (97.0, "failed", True), (99.0, "forming", True),
                                             (100.0, "forming", False), (101.0, "forming", False)])
def test_todays_price_against_the_low_and_the_level(p, state, under):
    got = SU.merge_today(daily(), last=price(p))
    assert (got["state"], got["under_level"], got["fail_today"]) == (state, under, state == "failed")
    beside = SU.merge_today(daily(), last=price(p), aplus=[aplus()])
    assert beside["state"] == "confirmed" and beside["fail_today"] == (state == "failed"), "printed beside, never removed"


def test_todays_level_is_the_next_one_and_a_pinned_low_is_its_own():
    assert SU.merge_today(daily(nxt=103.0), last=price(102.0))["under_level"] is True
    assert SU.merge_today(daily("forming", "pwl", nxt=103.0), last=price(102.0))["under_level"] is False
    assert SU.merge_today(daily(nxt=None), last=price(99.0))["under_level"] is False
    assert SU.merge_today(daily(nxt=103.0), last=price(102.0))["level_now"] == 103.0
    assert SU.merge_today(daily("forming", "pwl", nxt=103.0), last=price(102.0))["level_now"] == 100.0
    assert SU.merge_today(daily("quiet"), last=price(102.0))["level_now"] is None
    got = SU.merge_today(daily("approaching"), last=price(99.0))
    assert (got["state"], got["under_level"]) == ("approaching", True), "the group does not change"


def test_no_price_of_today_changes_nothing():
    got = SU.merge_today(daily())
    assert (got["state"], got["fail_today"], got["under_level"], got["chips"], got["steps"]) == ("forming", False, False, [], [])


@pytest.mark.parametrize("name, state", [("breach", "undercut"), ("reclaim_1m", "forming"), ("confirm_5m", "forming"),
                                         ("unconfirmed_5m", "failed"), ("invalidated", "failed")])
def test_a_one_minute_stage_sets_the_early_states_and_never_confirmed(name, state):
    got = SU.merge_today(daily("quiet"), stages=[stage("ema21", name)], on_list=True)
    assert (got["state"], got["source"], got["session"]) == (state, "minute", D0)
    assert got["state"] != "confirmed"


def test_negative_vwap_and_the_opening_range_never_set_a_state():
    both = [stage("vwap", "confirm_5m"), stage("orl", "breach")]
    got = SU.merge_today(daily("quiet"), stages=both, on_list=True)
    assert got["state"] == "quiet" and len(got["steps"]) == 2


def test_negative_off_the_list_a_stage_is_only_a_chip():
    got = SU.merge_today(daily(), stages=[stage("ema21", "invalidated")], on_list=False, last=price(101.0, "09:50"))
    assert got["state"] == "forming" and got["steps"] == [] and got["chips"] == ["1-minute read stopped 09:50"]


def test_negative_an_a_plus_of_another_setup_is_a_chip_never_a_state():
    label = {k: text for k, _e, text in LC.SUBS}["opening_range_high"]
    got = SU.merge_today(daily("quiet"), aplus=[aplus(setup="opening_range_high", at="09:33")])
    assert got["state"] == "quiet" and got["aplus"] == [] and got["chips"] == [f"Luk A+ {label} 12-30 09:33 ET"]


def test_negative_luks_own_forming_or_triggered_is_a_chip_never_a_state():
    for word in ("forming", "triggered"):
        got = SU.merge_today(daily("quiet"), luk_state=word)
        assert got["state"] == "quiet" and got["chips"] == [f"Luk's own pullback read today: {word}"]
    assert SU.merge_today(daily(), luk_state="triggered", last=price(101.0), aplus=[aplus()])["chips"] == []
    assert SU.merge_today(daily(), luk_state="none")["chips"] == []


# ── the module itself ──────────────────────────────────────────────────────────────────────────────────────────
ALLOWED = {"__future__.annotations", "datetime.date", "datetime.timedelta", "typing.NamedTuple", "typing.Optional",
           "chart_maps.ema_reads", "chart_maps.gajjala.ledger._D", "chart_maps.luk.constants"}


def imports(src: str) -> set:
    out = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            out |= {f"{node.module}.{a.name}" for a in node.names}
    return out


def test_no_store_clock_or_network_import():
    src = SRC.read_text(encoding="utf-8")
    assert imports(src) == ALLOWED
    calls = {n.func.attr for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not calls & {"now", "today", "utcnow", "find", "find_one", "load", "get_json", "urlopen"}


def test_negative_the_import_check_bites():
    assert imports("import requests\nfrom chart_maps.luk import store") - ALLOWED == {"requests", "chart_maps.luk.store"}


def test_the_window_and_the_kinds_are_the_named_ones():
    assert SU.EVENT_SESSIONS == ER.EMA_READ_LOOKBACK and SU.KINDS == ("ema50", "wema9", "ema21", "pwl", "ema9")
    assert SU.FIXED == ("pwl",) and SU.STATES == ("confirmed", "forming", "undercut", "approaching", "failed", "stale")
    assert set(SU.STAGE_STATE) == set(U.STAGES)
