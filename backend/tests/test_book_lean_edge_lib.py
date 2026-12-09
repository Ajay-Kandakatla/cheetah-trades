"""📖 Book lean edge study — the PURE lib (design bookedge rev 2 §3.2–3.8, §4 WP-LIB). Hermetic: no Mongo, no network.
Negatives marked ✗ in the names' docstrings; tags name the critique item each one closes."""
import ast
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import divergence as DV
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala_watch import constants as WC
from orderflow import depth as DEP
from scripts import book_lean_edge_lib as B
from scripts import resiliency_study as RS

ET = B.ET
UTC = timezone.utc
HERE = Path(__file__).resolve().parents[1]
LIB = HERE / "scripts" / "book_lean_edge_lib.py"
STUDY = HERE / "scripts" / "book_lean_edge_study.py"
DUMP = Path("/Users/ajay/clinet-test/eod-audits/research/2026-11-14_shakeout_stops/out/scan.json")
ALLOWED = {0, 1, 2, 0.5, 60, 100, 1e4, 1e9}


# ── §3.2 typed numbers ────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("path", [LIB, STUDY])
def test_no_numeric_literal_outside_the_typed_block(path):
    """✗ no 15 / 25 / 40 / 8 / 30 / 50000 / 200 / 2000 / 12 / 0.05 literal outside the block, in either file."""
    bad = [(ln, v) for ln, v in B.literal_numbers_outside_block(str(path)) if v not in ALLOWED]
    assert bad == []


def test_his_number_typed_once_and_is_the_bin_edge():
    src = LIB.read_text()
    assert src.count("= 1000 ") + src.count("= 1000\n") == 1
    assert B.HIS_SIZE_SHARES in B.SIZE_BIN_EDGES
    assert all(v != B.HIS_SIZE_SHARES for _l, v in B.literal_numbers_outside_block(str(STUDY)))


def test_family_derived_and_resolvable():
    assert B.FAMILY_N == len(B.PRIMARY_IDS) * len(B.SIDES) == 12
    assert B.SHUFFLE_DRAWS_PRIMARY == RS.DRAWS_DEFAULT
    B.check_resolution()


def test_resolution_assert_trips_on_the_200_world_shuffle(monkeypatch):
    """✗ [C7] RS.SHUFFLE_DRAWS (200) cannot resolve ALPHA / FAMILY_N."""
    monkeypatch.setattr(B, "SHUFFLE_DRAWS_PRIMARY", RS.SHUFFLE_DRAWS)
    with pytest.raises(AssertionError):
        B.check_resolution()


def test_winner_bar_is_the_owner_number_by_name():
    """The +15 % bar is WC.RUNNERS_SEAT_APLUS_PCT read through runseat.reaches (no literal 15 in either file)."""
    base = 1.0
    assert B._reach(base * (1 + WC.RUNNERS_SEAT_APLUS_PCT / 100), base) is True
    assert B._reach(base * (1 + WC.RUNNERS_SEAT_APLUS_PCT / 100) - 0.001, base) is False


# ── the lean engine twin ──────────────────────────────────────────────────────────────────────────────────────────
GRID = [(1.00, 1.01, 300, 100), (1.00, 1.01, 100, 300), (1.00, 1.01, 200, 200), (2.5, 2.52, 1500, 100),
        (1.00, 1.00, 100, 100), (1.01, 1.00, 100, 100), (1.00, 1.01, 0, 100), (1.00, 1.01, 100, float("nan")),
        (float("nan"), 1.01, 100, 100), (0.0, 1.01, 100, 100), (1.00, 1.01, -5, 100), (0.3, 0.3001, 37000, 300)]


@pytest.mark.parametrize("bid,ask,bs,as_", GRID)
def test_vec_book_lean_equals_depth_book_lean(bid, ask, bs, as_):
    ref = DEP.book_lean([{"price": bid, "size": bs}], [{"price": ask, "size": as_}])
    lean, micro, why = B.vec_book_lean([bid], [ask], [bs], [as_])
    name = B.WHY_NAMES[int(why[0])]
    if ref["why"] is None:
        assert name == "valid"
        assert round(float(lean[0]), DEP.BOOK_LEAN_DP) == ref["lean"]
        assert round(float(micro[0]), DEP.BOOK_LEAN_MICRO_DP) == ref["micro"]
    else:
        assert name == ref["why"]
        assert math.isnan(lean[0]) and math.isnan(micro[0])


def test_blank_quotes_yield_no_lean_and_swapped_sizes_flip_the_side():
    """✗ crossed / locked / one-sided / zero-size / NaN → no lean; swapping the sizes flips the side."""
    lean, _m, why = B.vec_book_lean([1.01, 1.0, np.nan, 1.0, 1.0], [1.0, 1.0, 1.0, 1.01, 1.01],
                                    [100, 100, 100, 0, np.nan], [100, 100, 100, 100, 100])
    assert np.isnan(lean).all() and (why != 0).all()
    a, _m, _w = B.vec_book_lean([1.0], [1.01], [300], [100])
    b, _m, _w = B.vec_book_lean([1.0], [1.01], [100], [300])
    assert a[0] > 0.5 > b[0]


def test_mutation_ask_over_total_fails_the_pin():
    ref = DEP.book_lean([{"price": 1.0, "size": 300}], [{"price": 1.01, "size": 100}])
    mutated = 100 / (300 + 100)
    assert round(mutated, DEP.BOOK_LEAN_DP) != ref["lean"]
    lean, _m, _w = B.vec_book_lean([1.0], [1.01], [300], [100])
    assert round(float(lean[0]), DEP.BOOK_LEAN_DP) == ref["lean"]


# ── window features ───────────────────────────────────────────────────────────────────────────────────────────────
NS = int(1e9)


def tape(rows):
    a = np.array(rows, dtype=float)
    return a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4]


def test_time_weights_exact_and_quote_at_w1_excluded():
    """✗ a quote at exactly w1 is excluded; time weights exact; blanks counted, not dropped."""
    w0, w1 = 0, 100 * NS
    t = tape([(10 * NS, 1.0, 1.01, 300, 100), (60 * NS, 1.0, 1.0, 100, 100), (80 * NS, 1.0, 1.01, 100, 300),
              (100 * NS, 1.0, 1.01, 900, 100)])
    f = B.window_features(*t, w0, w1, truncated=False)
    assert f["n_quotes"] == 3 and f["n_locked"] == 1 and f["n_valid"] == 2
    assert f["share_time_unknown"] == 0.1
    assert f["share_time_valid"] == 0.7
    assert f["lean_tw"] == round((0.75 * 50 + 0.25 * 20) / 70, B.DP)
    assert f["lean_last"] == 0.25
    assert f["bid_sz_med"] == 300.0


def test_truncated_window_has_no_last_reading():
    """✗ truncated=True → lean_last is None (its END is missing)."""
    t = tape([(10 * NS, 1.0, 1.01, 300, 100)])
    f = B.window_features(*t, 0, 100 * NS, truncated=True)
    assert f["lean_last"] is None and f["mid_last"] is None and f["lean_tw"] is not None


def test_carry_in_rules():
    """[C9] carry from an ok, non-truncated window stands from w0; ✗ truncated / failed windows give no carry; ✗ a
    carried LOCKED quote is blank time; ✗ carry=None reproduces the no-carry numbers bit for bit; ✗ only a carried
    quote is still a reading, without it the window is unread."""
    prev = tape([(5 * NS, 1.0, 1.01, 400, 100)])
    c = B.carry_of(*prev, status="ok", truncated=False)
    assert c == (1.0, 1.01, 400.0, 100.0)
    assert B.carry_of(*prev, status="ok", truncated=True) is None
    for st in ("http", "error", "rate_limited", "stopped"):
        assert B.carry_of(*prev, status=st, truncated=False) is None
    assert B.carry_of(np.zeros(0), [], [], [], [], status="ok", truncated=False) is None
    cur = tape([(40 * NS, 1.0, 1.01, 100, 300)])
    w0, w1 = 20 * NS, 120 * NS
    f = B.window_features(*cur, w0, w1, truncated=False, carry=c)
    assert f["carried_in"] is True and f["share_time_carried"] == 0.2 and f["share_time_valid"] == 1.0
    f0 = B.window_features(*cur, w0, w1, truncated=False, carry=None)
    f00 = B.window_features(*cur, w0, w1, truncated=False)
    assert f0 == f00 and f0["share_time_unknown"] == 0.2 and f0["share_time_valid"] == 0.8
    locked = B.window_features(*cur, w0, w1, truncated=False, carry=(1.0, 1.0, 100.0, 100.0))
    assert locked["share_time_valid"] == 0.8
    empty = tape([(200 * NS, 1.0, 1.01, 100, 100)])
    only = B.window_features(*empty, w0, w1, truncated=False, carry=c)
    assert only["share_time_valid"] == 1.0 and only["lean_tw"] == 0.8
    none = B.window_features(*empty, w0, w1, truncated=False, carry=None)
    assert none["share_time_valid"] == 0.0 and none["lean_tw"] is None


def test_size_bins_exhaustive_disjoint():
    assert B.size_bin(100) == 0
    assert B.size_bin(499) == 0 and B.size_bin(500) == 1
    assert B.size_bin(999) == 1 and B.size_bin(B.HIS_SIZE_SHARES) == 2
    assert B.size_bin(19999) == 3 and B.size_bin(20000) == 4 and B.size_bin(1e9) == 4
    assert len({B.size_bin(x) for x in (100, 700, 3000, 9000, 50000)}) == B.N_SIZE_BINS


def test_half_day_windows_from_the_house_closes():
    """2026-11-27: AH_L60 = 16:00–17:00 ET from AL._closes (no typed 13 / 17)."""
    sw = B.session_windows(date(2026, 11, 27), date(2026, 11, 30))
    rc, ec = AL._closes(date(2026, 11, 27))
    lo, hi = sw["spans"]["AH_L60"]
    assert B.dt_of_ns(hi) == B.et_at(date(2026, 11, 27), ec)
    assert B.dt_of_ns(lo) == B.et_at(date(2026, 11, 27), ec) - timedelta(minutes=B.AH_LAST_MIN[0])
    assert B.dt_of_ns(sw["spans"]["AH_ALL"][0]) == B.et_at(date(2026, 11, 27), rc)
    assert len(sw["pulled"]) == 4


# ── bars: controls, leak, outcomes ────────────────────────────────────────────────────────────────────────────────
def frame(day, rows):
    """rows = [(ET 'HH:MM', o, h, l, c, v)] → a naive-UTC minute frame."""
    idx, data = [], []
    for hm, o, h, lo, c, v in rows:
        t = B.et_at(day, hm).replace(tzinfo=None)
        idx.append(pd.Timestamp(t))
        data.append({"open": o, "high": h, "low": lo, "close": c, "volume": v})
    return B.normalise_frame(pd.DataFrame(data, index=pd.DatetimeIndex(idx)))


D, D1 = date(2026, 12, 1), date(2026, 12, 2)


def day_d():
    return frame(D, [("09:30", 1.0, 1.0, 1.0, 1.0, 1000), ("15:59", 1.0, 1.0, 1.0, 1.0, 1000),
                     ("16:30", 1.1, 1.2, 1.1, 1.2, 500), ("19:00", 1.3, 1.3, 1.3, 1.3, 500)])


def test_controls_use_closed_bars_and_cut_px_is_the_last_print():
    """[C1] cut_px = the last after-hours close (19:00), not the regular close; controls from closed bars only."""
    c = B.bar_controls(day_d(), None, D, D1)
    assert c["reg_close"] == 1.0 and c["cut_px"] == 1.3 and c["cut_px_is_close"] is False
    assert c["ah_ret_pct"] == 30.0
    assert "pm_high" not in B.CONTROL_KEYS


def test_closed_slice_mutation_j_plus_one_fails():
    df = day_d()
    cut = B.et_at(D, "19:00")
    s = B.closed_slice(df, cut)
    assert s.index[-1] < pd.Timestamp(cut.replace(tzinfo=None))
    j = len(s)
    assert len(df.iloc[:j + 1]) > len(s) and df.index[j] >= pd.Timestamp(cut.replace(tzinfo=None)) - pd.Timedelta(minutes=1)


def test_leak_check_raises_on_a_later_cut_and_a_stale_base():
    """✗ moving the cut one bar later raises; ✗ a base older than the last closed bar raises "stale base"."""
    cut = B.et_at(D, "20:00")
    last = B.et_at(D, "19:00")
    B.check_no_leak(feature_ts_max=last, base_ts=last, last_closed_ts=last, outcome_ts_min=B.et_at(D1, "09:30"),
                    cut=cut)
    with pytest.raises(B.LeakError):
        B.check_no_leak(feature_ts_max=cut, base_ts=None, last_closed_ts=None, outcome_ts_min=None, cut=cut)
    with pytest.raises(B.LeakError, match="stale base"):
        B.check_no_leak(feature_ts_max=last, base_ts=B.et_at(D, "15:59"), last_closed_ts=last,
                        outcome_ts_min=None, cut=cut)
    with pytest.raises(B.LeakError):
        B.check_no_leak(feature_ts_max=None, base_ts=None, last_closed_ts=None, outcome_ts_min=last, cut=cut)


def test_critics_input_ran_on_paper_but_buyer_at_the_cut_lost():
    """[C1] +30 % after hours by 19:00, D1 opens +25 % vs the close and only falls → vs-cut outcome < 0, ran_aplus
    False, while ran_aplus_vs_close True sits in the described keys only."""
    d1 = frame(D1, [("09:30", 1.25, 1.25, 1.10, 1.12, 1000), ("10:00", 1.12, 1.12, 1.00, 1.01, 1000)])
    c = B.bar_controls(day_d(), d1, D, D1)
    o = B.outcomes(d1, D1, c["cut_px"], c["reg_close"])
    assert o["nd_high_vs_cut_pct"] < 0 and o["ran_aplus"] is False
    assert o["ran_aplus_vs_close"] is True
    assert "ran_aplus_vs_close" in B.DESCRIBED_KEYS and "ran_aplus_vs_close" not in B.OUTCOME_KEYS


def test_word_and_gates_read_no_vs_close_key():
    """✗ no *_vs_close name in gates / word source (AST)."""
    src = LIB.read_text()
    tree = ast.parse(src)
    for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in ("gates", "word")):
        names = {c.value for c in ast.walk(fn) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
        assert not any("vs_close" in s for s in names)


# ── T_PMH ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def pm_rth(break_close=1.05, break_low=0.96, prior_low=0.94, extra_pm=None, wick_only=False, post_up=True):
    rows = [("08:00", 0.9, 1.00, 0.9, 0.95, 500), ("09:20", 0.95, 0.98, 0.95, 0.96, 500)]
    if extra_pm:
        rows.append(extra_pm)
    t = datetime(2026, 12, 2, 9, 30)
    while t < datetime(2026, 12, 2, 9, 45):
        rows.append((t.strftime("%H:%M"), 0.95, 0.97, 0.95, 0.96, 100))
        t += timedelta(minutes=1)
    start = datetime(2026, 12, 2, 9, 50)
    while t < start:
        rows.append((t.strftime("%H:%M"), 0.96, 0.97, prior_low, 0.96, 100))
        t += timedelta(minutes=1)
    for k in range(5):
        c = (0.97 if wick_only else break_close) if k == 4 else 0.97
        h = 1.10 if wick_only and k == 4 else max(c, 0.97)
        rows.append((t.strftime("%H:%M"), 0.96, h, break_low, c, 100))
        t += timedelta(minutes=1)
    for k in range(30):
        rows.append((t.strftime("%H:%M"), *((1.05, 1.20, 1.04, 1.15) if post_up else (0.97, 0.99, 0.96, 0.98)), 100))
        t += timedelta(minutes=1)
    return frame(D1, rows)


def test_t_pmh_trigger_is_the_house_pm_high_and_grader_confirms_on_the_break_bar():
    from chart_maps.gajjala import context as CTX
    df = pm_rth()
    tr = B.t_pmh(df, D1)
    assert tr["trigger"] == CTX.pm_levels_for(df, D1)["high"] == 1.00
    assert tr["filled"] is True and tr["stop"] == 0.94
    b_label = datetime.fromisoformat(tr["b_label"])
    assert b_label.astimezone(ET).strftime("%H:%M") == "09:55"
    fill_t = datetime.fromisoformat(tr["fill_t"])
    assert fill_t == b_label + timedelta(minutes=1)
    assert tr["r_net"] == round(DV.net_pct(tr["exit_px"], tr["fill_px"]) / 100 * tr["fill_px"] / tr["risk"], B.DP)


def test_t_pmh_a_0927_print_moves_the_trigger():
    """✗ [C12] a 09:27 print above the 09:25 high MOVES the trigger (full pre-market, the house engine)."""
    tr = B.t_pmh(pm_rth(extra_pm=("09:27", 0.99, 1.02, 0.99, 1.0, 100)), D1)
    assert tr["trigger"] == 1.02


def test_t_pmh_tz_aware_frame_is_normalised():
    """✗ a tz-aware frame is normalised before the house call (no raise)."""
    df = pm_rth()
    aware = df.copy()
    aware.index = aware.index.tz_localize("UTC")
    assert B.t_pmh(aware, D1)["trigger"] == 1.00


@pytest.mark.parametrize("kw,why", [({"break_close": 0.99, "post_up": False}, "no_entry"),
                                    ({"wick_only": True, "post_up": False}, "no_entry"),
                                    ({"break_low": 0.93}, "stop_before_break")])
def test_t_pmh_no_entry_cases(kw, why):
    """✗ no body close above → no_entry; ✗ a wick above with a close below → no_entry; ✗ break bar low under the prior
    bar's low → no entry."""
    tr = B.t_pmh(pm_rth(**kw), D1)
    assert tr["filled"] is False and tr["why"] == why


def test_t_pmh_entry_before_fill_from_is_skipped():
    """✗ a break whose entry minute is before LEDGER_FILL_FROM_ET is skipped (the 09:35 bucket)."""
    rows = [("08:00", 0.9, 1.00, 0.9, 0.95, 500)]
    t = datetime(2026, 12, 2, 9, 30)
    for k in range(5):
        rows.append((t.strftime("%H:%M"), 0.96, 1.06, 0.96, 1.05 if k == 4 else 0.97, 100))
        t += timedelta(minutes=1)
    while t < datetime(2026, 12, 2, 10, 30):
        rows.append((t.strftime("%H:%M"), 0.97, 0.98, 0.96, 0.97, 100))
        t += timedelta(minutes=1)
    tr = B.t_pmh(frame(D1, rows), D1)
    assert tr["filled"] is False


def test_t_pmh_no_premarket():
    df = frame(D1, [("09:30", 1, 1, 1, 1, 1), ("09:31", 1, 1, 1, 1, 1)])
    assert B.t_pmh(df, D1)["why"] == "no_pm"


def test_costs_are_the_house_net_pct():
    o = {"alert": {"trigger": 1.0, "stop": 0.9, "r": 0.1, "at": "2026-12-02T15:00:00+00:00", "thin": False},
         "same": {"entry": "filled", "fill_px": 1.0, "outcome": "loss", "end_date": "2026-12-02"}}
    tr = B.ring_trade(o, [])
    assert tr["r_gross"] == -1.0
    assert tr["r_net"] == round(DV.net_pct(0.9, 1.0) / 100 * 1.0 / 0.1, B.DP)
    assert tr["stopped"] is True


# ── cohort (C4) and membership at the cut (C11) ───────────────────────────────────────────────────────────────────
def test_cohort_units_collapse_and_disagree():
    """[C4] a duplicated key → ONE unit; ✗ a pair disagreeing on held is dropped and counted; ✗ a doubled merge raises."""
    rows = [{"date": "2026-10-13", "symbol": "AAA", "held": False, "first_qualified_at": "2026-10-13T20:00:00+00:00",
             "source": "live"},
            {"date": "2026-10-13", "symbol": "AAA", "held": False, "first_qualified_at": "2026-10-13T19:00:00+00:00",
             "source": "snapshot"},
            {"date": "2026-10-13", "symbol": "BBB", "held": True, "source": "live"},
            {"date": "2026-10-13", "symbol": "BBB", "held": False, "source": "snapshot"}]
    units, c = B.cohort_units(rows)
    assert [u["symbol"] for u in units] == ["AAA"]
    assert c["dupes_collapsed"] == 2 and c["pair_disagree"] == 1 and c["unique"] == 2
    assert units[0]["first_qualified_at"].startswith("2026-10-13T19:00")
    with pytest.raises(ValueError):
        B.assert_unique(units + units)
    live = [{"date": "2026-11-10", "symbol": "AAA"}]
    assert len(B.merge_units(units, B.cohort_units(live)[0], "2026-11-09")) == 2


@pytest.mark.skipif(not DUMP.exists(), reason="the frozen dump is not on this machine")
def test_real_dump_counts():
    rows = json.loads(DUMP.read_text())
    units, c = B.cohort_units(rows)
    assert c["rows"] == 1887 and c["unique"] == 1091 and c["dupes_collapsed"] == 796 and c["pair_disagree"] == 0
    assert sum(1 for u in units if u["date"] < "2026-11-09") == 731


def test_halves_declared():
    ds = [f"d{i:02d}" for i in range(39)]
    a, b = B.halves_of(ds)
    assert len(a) == 20 and len(b) == 19 and a[-1] < b[0]


# ── statistics: contributing, contrast, shuffle ───────────────────────────────────────────────────────────────────
def test_contributing_and_unit_contrib_pinned_to_cell_contrast():
    """[C2] (mask & top).sum() == w.sum(); unit_contrib summed by date == RS.cell_contrast."""
    rng = np.random.default_rng(1)
    n = 400
    cl = rng.integers(0, 20, n)
    cell = rng.integers(0, 6, n)
    lab = rng.integers(0, 2, n).astype(float)
    y = rng.normal(size=n)
    num, w = RS.cell_contrast(cl, cell, lab, y, 20)
    m = B.contributing(cl, cell, lab)
    assert (m & (lab == 1)).sum() == w.sum()
    cn, cw = B.unit_contrib(cl, cell, lab, y)
    assert np.allclose(np.bincount(cl, cn, 20), num) and np.allclose(np.bincount(cl, cw, 20), w)


def test_shuffle_p_formula():
    """[C7] p = (1 + k) / (n + 1), NaN worlds counted in; ✗ one world in 200 beating it cannot survive."""
    assert B.shuffle_p(0.5, [0.1, -0.6, np.nan, 0.2]) == (1 + 2) / 5
    worlds = np.r_[np.zeros(199), 1.0]
    p = B.shuffle_p(0.9, worlds)
    assert p == 2 / 201 and p > B.ALPHA / B.FAMILY_N


def test_label_terciles_refuses_global_edges_and_cuts_per_bucket():
    """✗ [C5] one global edge pair is refused; edges are keyed by price bucket."""
    with pytest.raises(TypeError):
        B.label_terciles([1, 2, 3], [0, 0, 0], [1.5, 2.5])
    x = np.r_[np.arange(30) * 10 + 500, np.arange(30) + 100.0]
    b = np.r_[np.zeros(30), np.ones(30)].astype(int)
    e = B.quantile_edges(x, b, np.ones(60, bool), B.TERCILES)
    lab = B.label_terciles(x, b, e)
    assert (lab[:30] == 1).sum() > 0 and (lab[30:] == 1).sum() > 0


def test_size_cells_carry_price_halves_in_strata():
    df = pd.DataFrame({"date": ["a"] * 8, "bucket": [0] * 8, "price": np.arange(8.0), "symbol": list("abcdefgh")})
    assert len(set(B.strata_of(df, "lean"))) == 1
    assert len(set(B.strata_of(df, "size"))) == B.Q5_PRICE_RANKS


def synth(n_dates=40, per=30, effect=0.0, seed=0, x_from=None):
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(n_dates):
        for i in range(per):
            b = i % 2
            x = rng.random()
            ret = rng.normal()
            xx = x if x_from is None else x_from(ret, rng)
            y = effect * xx + rng.normal() + (ret if x_from is not None else 0)
            rows.append({"date": f"2026-10-{d:02d}", "symbol": f"S{(d * per + i) % 300}", "bucket": b,
                         "price": rng.uniform(0.5, 1.9) if b == 0 else rng.uniform(2.1, 4.9),
                         "half": "is" if d < n_dates // 2 else "oos", "fresh": False, "x": xx, "xp": rng.random(),
                         "y_before": y, "c_ret": ret, "c_rvol": rng.random(), "c_dvol": rng.random(),
                         "c_price": rng.random(), "c_spread": rng.random()})
    return pd.DataFrame(rows)


def test_too_small_when_29_of_60_contribute():
    """✗ [C2] 60 labelled an arm of which 29 contribute → TOO_SMALL (rev 1 passed it)."""
    cell = {"r_cell": False, "n": {"contrib_top": 29, "contrib_bottom": 60, "dates_contrib": 39},
            "before": {"ci_used": [0.1, 0.2]}}
    assert B.word(B.gates(cell))[0] == "TOO_SMALL"


def test_dates_contrib_counts_only_dates_with_weight():
    df = synth(n_dates=4, per=10)
    df.loc[df["date"] == "2026-10-00", "x"] = 0.5
    dl = B.labelled(df, "x", B.quantile_edges(df["x"], df["bucket"], np.ones(len(df), bool), B.TERCILES))
    dl = dl[dl["lab"].notna()].reset_index(drop=True)
    dl.loc[dl["date"] == "2026-10-01", "lab"] = 1.0
    c = B.contrast(dl, "y_before", B.strata_of(dl, "lean"), date_cats=sorted(df["date"].unique()), draws=0, seed=1)
    assert c["dates_contrib"] == int((c["w"] > 0).sum()) <= 3


def test_proxy_of_a_control_fails_the_controls_gate():
    """✗ [C2] a feature that is a function of ah_ret_pct separates in the strata and fails the controls gate."""
    df = synth(effect=0.0, seed=3, x_from=lambda ret, rng: ret + rng.normal() * 1e-3)
    S = B.side_block(df, "x", "y_before", "lean",
                     edges=B.quantile_edges(df["x"], df["bucket"], (df["half"] == "is").to_numpy(), B.TERCILES),
                     date_cats=sorted(df["date"].unique()), draws=300, shuffle_draws=0, seed=1,
                     controls=("c_ret", "c_rvol", "c_dvol", "c_price", "c_spread"),
                     twin_covs=("c_ret", "c_rvol", "c_dvol", "c_price"))
    assert S["house"] == "separates"
    assert S["controls"]["passes"] is False


def test_planted_effect_separates_and_null_does_not():
    dc = sorted(synth(n_dates=2)["date"].unique())
    del dc
    for eff, want in ((2.0, "separates"), (0.0, None)):
        df = synth(effect=eff, seed=5)
        S = B.side_block(df, "x", "y_before", "lean",
                         edges=B.quantile_edges(df["x"], df["bucket"], (df["half"] == "is").to_numpy(), B.TERCILES),
                         date_cats=sorted(df["date"].unique()), draws=300, shuffle_draws=0, seed=1, full=False)
        if want:
            assert S["house"] == want
        else:
            assert S["house"] in ("no_signal", "too_small")


# ── the word ladder (C3, C8, C10, C5) ─────────────────────────────────────────────────────────────────────────────
def G(**kw):
    g = {"floor": True, "sep": {"before": True, "after": True}, "inv": {"before": False, "after": False},
         "halves": {"before": True, "after": True}, "controls": {"before": True, "after": True},
         "placebo": {"before": "ok", "after": "ok"}, "fill": True, "gross": True, "abs": True, "gross_inv": False}
    for k, v in kw.items():
        if isinstance(v, dict):
            g[k] = dict(g[k], **v)
        else:
            g[k] = v
    return g


def test_truth_table():
    assert B.word(G())[0] == "EDGE"
    assert B.word(G(abs=False))[0] == "SEPARATES, STILL LOSES"
    assert B.word(G(fill=False))[0] == "FEWER TRADES ONLY"
    assert B.word(G(sep={"after": False}))[0] == "BEFORE-COSTS ONLY"
    w, _r, would = B.word(G(placebo={"before": "unpowered", "after": "unpowered"}))
    assert w == "NOT CONFIRMED" and would == "EDGE"
    w, reasons, _ = B.word(G(placebo={"before": "name_trait", "after": "name_trait"}))
    assert w == "NULL" and "name_trait" in reasons
    w, reasons, _ = B.word(G(halves={"before": False, "after": False}))
    assert w == "NULL" and "oos_fail" in reasons
    w, reasons, _ = B.word(G(controls={"before": False, "after": False}))
    assert w == "NULL" and "proxy_of_controls" in reasons
    assert B.word(G(floor=False))[0] == "TOO_SMALL"


def test_fewer_trades_critic_input():
    """✗ [C3] top fills 20 %, bottom 40 %, both −1R a fill → per unit +0.2R separates, per fill 0 → FEWER TRADES ONLY."""
    top_unit, bot_unit = 0.2 * -1, 0.4 * -1
    assert top_unit - bot_unit > 0
    assert B.word(G(fill=False, gross=False, abs=False))[0] == "FEWER TRADES ONLY"


def test_per_unit_above_zero_per_fill_touching_zero_is_not_edge():
    cell = {"r_cell": False, "n": {"contrib_top": 40, "contrib_bottom": 40, "dates_contrib": 39},
            "before": {"ci_used": [0.1, 0.2]},
            "after_extra": {"top_arm": {"ci_unit": [0.01, 0.3], "ci_fill": [0.0, 0.4]}}}
    assert B.gates(cell)["abs"] is False


def test_oos_flipped_or_weak_is_not_edge_and_halves_never_bootstrap(monkeypatch):
    """✗ [C8] OOS sign flipped → oos_fail; ✗ OOS perm_p above ALPHA → not EDGE; gates never call RS.verdict /
    RS.boot_draws on a half (spy)."""
    calls = []
    real = RS.verdict
    monkeypatch.setattr(RS, "verdict", lambda n, ci: calls.append((n, tuple(ci or ()))) or real(n, ci))
    monkeypatch.setattr(RS, "boot_draws", lambda *a, **k: pytest.fail("bootstrap inside gates"))
    side = {"effect": 0.5, "ci_used": [0.1, 0.9], "dates_contrib": 39, "survives_family": True,
            "is": {"effect": 0.4, "perm_p": 0.01, "ci": [-9, 9]}, "oos": {"effect": -0.3, "perm_p": 0.01, "ci": [-7, 7]},
            "controls": {"passes": True}, "placebo": {"state": "ok"}}
    cell = {"r_cell": False, "n": {"contrib_top": 40, "contrib_bottom": 40, "dates_contrib": 39},
            "before": side, "after": side}
    g = B.gates(cell)
    assert g["halves"]["before"] is False
    assert all(ci != (-9, 9) and ci != (-7, 7) for _n, ci in calls)
    side2 = dict(side, oos={"effect": 0.3, "perm_p": B.ALPHA * 2})
    g2 = B.gates(dict(cell, before=side2, after=side2))
    assert g2["halves"]["after"] is False and B.word(g2)[0] != "EDGE"


def test_placebo_states():
    """✗ [C10] 29 contributing an arm → unpowered; ✗ MDE above the real effect → unpowered; ✗ a powered placebo
    separating on the effect's side → name_trait."""
    base = {"contrib_top": 40, "contrib_bottom": 40, "dates_contrib": 39, "mde": 0.1, "ci_used": [-0.1, 0.1]}
    assert B.placebo_state(0.5, base) == "ok"
    assert B.placebo_state(0.5, dict(base, contrib_top=29)) == "unpowered"
    assert B.placebo_state(0.5, dict(base, mde=0.6)) == "unpowered"
    assert B.placebo_state(0.5, dict(base, ci_used=[0.05, 0.4])) == "name_trait"


def test_net_only_inversion_is_cost_model_only_not_inverted():
    """✗ [C5] gross identical in both arms, net differs only through net_pct → NULL + cost_model_only."""
    g = G(sep={"before": False, "after": False}, inv={"before": False, "after": True}, gross_inv=False,
          halves={"before": False, "after": False}, fill=False, gross=False, abs=False)
    w, reasons, _ = B.word(g)
    assert w == "NULL" and "cost_model_only" in reasons
    assert B.word(dict(g, gross_inv=True))[0] == "INVERTED"


def test_seeded_nulls_never_pass_the_ladder():
    """✗ a seeded synthetic NULL never returns any word but NULL or TOO_SMALL — not INVERTED either — across the
    design's 200 seeds (§4 C3; full shuffle: each build runs the house 2,000-world shuffle on every side and half)."""
    for seed in range(200):
        df = synth(effect=0.0, seed=100 + seed, n_dates=32, per=12)
        df["y_after"] = df["y_before"]
        df["filled"] = True
        df["r_net_fill"] = df["y_before"]
        df["r_gross_fill"] = df["y_before"]
        df["stopped"] = False
        df["thin"] = False
        df["win15"] = 0.0
        df["best_r"] = 0.0
        spec = {"id": "Q4-AH", "feature": "x", "kind": "lean", "r_cell": True, "strata": ["date", "price_bucket"],
                "controls": ("c_ret",), "twin_covs": ("c_ret",)}
        cell = B.build_cell(df, spec, date_cats=sorted(df["date"].unique()), draws=200,
                            shuffle_draws=B.SHUFFLE_DRAWS_PRIMARY, seed=seed)
        assert cell["word"] in ("NULL", "TOO_SMALL"), (seed, cell["word"], cell["reasons"])


def test_aplus_alone_word_is_fixed():
    """[C6] declared in the prereg: A+ alone reads TOO_SMALL whatever the data (fixed in the CLI's q2.by_kind)."""
    src = STUDY.read_text()
    assert '"aplus": {"word": "TOO_SMALL", "why": "by count, declared in the prereg"}' in src


# ── boundary test ─────────────────────────────────────────────────────────────────────────────────────────────────
def size_df(step=0.0, smooth=0.0, n_dates=36, per=40, seed=9):
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(n_dates):
        for i in range(per):
            sz = float(rng.choice([300, 700, 2000, 8000, 30000]))
            k = B.size_bin(sz)
            y = rng.normal() + (step if k >= 2 else 0.0) + smooth * k
            rows.append({"date": f"2026-10-{d:02d}", "symbol": f"S{i}", "bucket": 0, "price": rng.uniform(0.3, 1.9),
                         "bid_bin": k, "y_before": y, "dvol": rng.random(), "x": sz, "half": "is"})
    return pd.DataFrame(rows)


def test_boundary_finds_a_step_at_his_number_not_a_smooth_gradient():
    """Finds a planted step at 1,000; ✗ a smooth gradient is NOT a break."""
    dc = [f"2026-10-{d:02d}" for d in range(36)]
    b = B.boundary_test(size_df(step=3.0), "y_before", date_cats=dc, draws=300, seed=1)
    assert b["break"] is True and b["his_step"]["house"] == "separates"
    sm = B.boundary_test(size_df(smooth=1.0), "y_before", date_cats=dc, draws=300, seed=1)
    assert sm["break"] is False


def test_boundary_step_with_29_contributing_reads_too_small():
    dc = [f"2026-10-{d:02d}" for d in range(36)]
    df = size_df(step=3.0, n_dates=36, per=40)
    hi = df[df["bid_bin"] == 2].index[29:]
    df = df.drop(hi)
    b = B.boundary_test(df, "y_before", date_cats=dc, draws=200, seed=1)
    assert b["his_step"]["too_small"] is True and b["break"] is False


def test_boundary_step_that_vanishes_in_price_strata_is_a_proxy():
    """✗ a step that only exists through price is called a proxy."""
    rng = np.random.default_rng(4)
    rows = []
    for d in range(36):
        for i in range(60):
            price = rng.uniform(0.3, 1.9)
            k = 1 if price > 1.1 else 2
            if rng.random() < 0.15:
                k = 3 - k
            rows.append({"date": f"2026-10-{d:02d}", "symbol": f"S{i}", "bucket": 0, "price": price, "bid_bin": k,
                         "y_before": -3.0 * price + rng.normal() * 0.3, "dvol": price, "half": "is"})
    df = pd.DataFrame(rows)
    b = B.boundary_test(df, "y_before", date_cats=[f"2026-10-{d:02d}" for d in range(36)], draws=200, seed=1)
    assert b["reads"] in ("proxy", "no break", "TOO_SMALL") and b["reads"] != "break"


# ── the artefact ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_measured_keys_exact_and_render_refuses_smoke():
    art = B.measured(study=B.STUDY)
    assert tuple(art) == B.MEASURED_KEYS
    with pytest.raises(KeyError):
        B.measured(nope=1)
    with pytest.raises(ValueError):
        B.render(dict(art, smoke=True))


def test_render_round_trips_numbers():
    cell = {"word": "NULL", "before": {"effect": 0.1234, "ci_used": [-0.5, 0.75], "shuffle_p": 0.4123,
                                       "placebo": {"state": "unpowered"}},
            "n": {"contrib_top": 41, "contrib_bottom": 43, "contrib_share": 0.91, "dates_contrib": 37},
            "after": {"effect": -0.25, "ci_used": [-0.9, 0.3]},
            "after_extra": {"top_arm": {"r_net_per_unit": -0.31, "r_gross_per_fill": 0.05, "fill_rate": 0.4,
                                        "stop_out_rate": 0.6}, "bottom_arm": {"r_net_per_unit": -0.29}}}
    art = dict(B.measured(), smoke=False, verdicts={"Q4": {"word": "NULL", "cells": {"Q4-AH": "NULL"}}},
               q4={"primary": {"Q4-AH": cell}})
    out = B.render(art)
    for v in ("0.1234", "-0.5", "0.75", "0.4123", "41", "43", "0.91", "37", "-0.25", "-0.31", "0.05", "0.4", "0.6",
              "-0.29", "unpowered", "**NULL**"):
        assert v in out


def test_no_bounce_word_in_either_file():
    for p in (LIB, STUDY):
        assert "bounce" not in p.read_text().lower()


def test_q1_one_sided_p():
    """[C7] Q1's statistic: one-sided bootstrap p of the taker mean = (1 + #{draws <= 0}) / (draws + 1)."""
    mean, p = B.one_sided_p([5.0] * 40, [1.0] * 40, 200, 1)
    assert mean == 5.0 and p == 1 / 201
    _m, p2 = B.one_sided_p([-1.0] * 40, [1.0] * 40, 200, 1)
    assert p2 == 1.0
