"""🏆 Big winners (2026-12-18) — the pure core `sepa/big_winners.py` (spec 3.2 / 3.3, WP-1).

Synthetic frames only (business-day bars with a chosen close / open path and volume, holes spliced by hand). No
network, no Mongo, no real clock. Required negatives N1-N7 are marked. The replay goes through the two seams of
`rs_rank.rs_ranks(frame_fn=)` / `dual_momentum.compute(scan=, frame_fn=)`, never by swapping module attributes.

  cd backend && .venv/bin/python -m pytest tests/test_big_winners_core_2026_12_18.py -q -p no:cacheprovider
"""
import functools
import inspect
import json
import math
import os
import re
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sepa import big_winners as B  # noqa: E402
from sepa import adr, dual_momentum, prices, rs_rank, scanner, stage, trend_template, volume  # noqa: E402

YEAR = 2026
IDX = pd.bdate_range("2025-01-02", "2026-02-27")
BUILT_AT = 1766106000                      # 2025-12-18 20:00 ET — injected, never read from a clock


# ── fixture builders ──────────────────────────────────────────────────────────────────────────────────────────────
def mk(idx, closes, opens=None, vol=2_000_000, upvol=1.6):
    c = np.asarray(closes, dtype=float)
    o = np.r_[c[0], c[:-1]] if opens is None else np.asarray(opens, dtype=float)
    v = np.where(c >= o, vol * upvol, vol).astype(float)
    hi = np.fmax(o, c) * 1.01
    lo = np.fmin(o, c) * 0.99
    return pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c, "volume": v}, index=pd.DatetimeIndex(idx))


def path(n, start, drift, noise, seed):
    rng = np.random.default_rng(seed)
    return start * np.exp(np.cumsum(drift + noise * rng.standard_normal(n)))


def universe(idx=IDX, extra=None):
    n = len(idx)
    f = {"SPY": mk(idx, path(n, 500, 0.0005, 0.005, 1)),
         "QQQ": mk(idx, path(n, 400, 0.0006, 0.006, 2)),
         "IWM": mk(idx, path(n, 200, 0.0003, 0.007, 3)),
         "UPA": mk(idx, path(n, 20, 0.004, 0.01, 4)),
         "UPB": mk(idx, path(n, 30, 0.003, 0.01, 5)),
         "FLAT": mk(idx, path(n, 50, 0.0, 0.01, 6)),
         "DOWN": mk(idx, path(n, 80, -0.002, 0.01, 7)),
         "THIN": mk(idx, path(n, 10, 0.004, 0.01, 8), vol=1000),
         "MID": mk(idx, path(n, 40, 0.001, 0.01, 9), upvol=1.2)}
    f.update(extra or {})
    return f


def days_of(frames):
    return {s: B.day_values(df) for s, df in frames.items()}


def flat(idx, px=10.0):
    return mk(idx, np.full(len(idx), px))


def doc(date, s2=(), dm=(), rows=None, v=None, by="rebuild"):
    return {"date": date, "s2": list(s2), "dm": list(dm), "row_syms": list(rows) if rows is not None else None,
            "rows": len(rows or ()), "v": B.REPLAY_VERSION if v is None else v, "by": by}


def raiser(*a, **k):
    raise AssertionError("must not be called")


def payload(docs, frames, **kw):
    args = dict(year=YEAR, asof=docs[-1]["date"] if docs else "2026-02-27", built_at=BUILT_AT, etfs=(),
                delisted_n=56, splits_fn=lambda s, since: [], adjusted_fn=raiser)
    args.update(kw)
    return B.build_payload(docs, frames, **args)


def sessions():
    return [d.strftime("%Y-%m-%d") for d in IDX if d.year == YEAR]


S26 = sessions()


def series_docs(member_on, list_key="s2", extra_rows=()):
    """One doc per 2026 session of IDX; `member_on` = {sym: set(dates)} on `list_key`."""
    out = []
    for d in S26:
        on = [s for s, ds in member_on.items() if d in ds]
        out.append(doc(d, **{list_key: on}, rows=list(member_on) + list(extra_rows)))
    return out


@functools.lru_cache(maxsize=None)
def _uni():
    f = universe()
    return f, days_of(f)


# ── cut_dark_head (C1) — N7 ──────────────────────────────────────────────────────────────────────────────────────
def _jan_frame(idx_full):
    old = idx_full[idx_full <= "2024-07-12"][-140:]
    new = idx_full[idx_full >= "2026-03-20"][:190]
    c_old = path(140, 2.0, 0.0, 0.01, 11)
    c_new = 24.0 * np.exp(0.003 * np.arange(190))
    c = np.r_[c_old, c_new]
    o = np.r_[c[0], c[:-1]]
    o[140] = 23.5                                             # the new holder's first open, not the old close
    return mk(old.append(new), c, opens=o), new


def test_N7_cut_returns_the_own_bars_suffix_and_info():
    idx_full = pd.bdate_range("2023-06-01", "2026-12-18")
    jan, new = _jan_frame(idx_full)
    cut, info = B.cut_dark_head(jan)
    assert len(cut) == 190 and cut.index[0] == new[0]
    assert info["gap_days"] == 616 and info["ratio"] > 10
    assert info["last_old"] == "2024-07-12" and info["first_new"] == "2026-03-20"
    assert info["old_bars"] == 140 and info["new_bars"] == 190
    assert cut.index.equals(jan.index[-190:])                 # a suffix, no bar added or moved
    pd.testing.assert_frame_equal(cut, jan.iloc[140:])        # every kept bar unchanged


def test_N7_cut_frame_is_in_no_list_and_the_uncut_control_is_a_dm_pick():
    idx_full = pd.bdate_range("2023-06-01", "2026-12-18")
    jan, new = _jan_frame(idx_full)
    session = new[-1].strftime("%Y-%m-%d")
    base = universe(idx_full[idx_full <= new[-1]])
    uncut = dict(base, JAN=jan)
    d_uncut = B.replay_session(uncut, days_of(uncut), session, pool_n=3)
    assert "JAN" in d_uncut["dm"] and "JAN" in d_uncut["row_syms"]       # CONTROL: the test bites
    cutf = dict(base, JAN=B.cut_dark_head(jan)[0])
    d_cut = B.replay_session(cutf, days_of(cutf), session, pool_n=3)
    assert "JAN" not in d_cut["row_syms"] and "JAN" not in d_cut["dm"] and "JAN" not in d_cut["s2"]
    assert d_cut["ranked"] == d_uncut["ranked"] - 1                       # 190 own bars: no RS score at all


def _two_seg(gap_days, c_last, o_first, n_old=30, n_new=30, start="2025-01-06"):
    old = pd.bdate_range(start, periods=n_old)
    first = old[-1] + pd.Timedelta(days=gap_days)
    assert first.weekday() < 5, "pick a gap that lands on a weekday"
    new = pd.bdate_range(first, periods=n_new)
    c = np.r_[np.full(n_old, float(c_last)), np.full(n_new, float(o_first))]
    o = c.copy()
    o[n_old] = float(o_first)
    return mk(old.append(new), c, opens=o)


def test_N7_mirrors_that_are_not_cut():
    same = _two_seg(21, 100.0, 97.0)                          # a 21-day hole at 0.97: the same company
    out, info = B.cut_dark_head(same)
    assert out is same and info is None
    adj = mk(pd.bdate_range("2025-01-02", periods=40), np.r_[np.full(20, 2.0), np.full(20, 20.0)])
    out, info = B.cut_dark_head(adj)                          # 10x between ADJACENT sessions: not a hole
    assert out is adj and info is None
    g = _two_seg(prices.SPLICE_MAX_GAP_DAYS, 100.0, 500.0)    # gap exactly the limit: not cut
    assert B.cut_dark_head(g)[1] is None
    assert B.cut_dark_head(_two_seg(prices.SPLICE_MAX_GAP_DAYS + 1, 100.0, 500.0))[1] is not None   # control
    r = _two_seg(32, 100.0, 100.0 * prices.SPLICE_MAX_JUMP_RATIO)   # ratio exactly the limit: not cut
    assert B.cut_dark_head(r)[1] is None
    assert B.cut_dark_head(_two_seg(32, 100.0, 136.0))[1] is not None                               # control
    for bad in (float("nan"), 0.0):
        z = _two_seg(32, 100.0, 500.0)
        z.iloc[29, z.columns.get_loc("close")] = bad          # unusable boundary price: not a cut
        assert B.cut_dark_head(z)[1] is None
        z2 = _two_seg(32, 100.0, 500.0)
        z2.iloc[30, z2.columns.get_loc("open")] = bad
        assert B.cut_dark_head(z2)[1] is None


def test_N7_two_holes_cut_at_the_later_one_and_tiny_frames_pass():
    a = pd.bdate_range("2023-01-02", periods=20)
    b = pd.bdate_range(a[-1] + pd.Timedelta(days=100), periods=20)
    c = pd.bdate_range(b[-1] + pd.Timedelta(days=100), periods=20)
    closes = np.r_[np.full(20, 1.0), np.full(20, 5.0), np.full(20, 25.0)]
    f = mk(a.append(b).append(c), closes, opens=closes)
    out, info = B.cut_dark_head(f)
    assert len(out) == 20 and out.index[0] == c[0] and info["old_bars"] == 40
    empty = f.iloc[:0]
    assert B.cut_dark_head(empty) == (empty, None) or B.cut_dark_head(empty)[0] is empty
    one = f.iloc[:1]
    assert B.cut_dark_head(one)[0] is one and B.cut_dark_head(one)[1] is None
    assert B.cut_dark_head(None) == (None, None)


# ── sessions / carry (C4) / as-of ─────────────────────────────────────────────────────────────────────────────────
def test_sessions_of_and_carry_session():
    f, _ = _uni()
    ss = B.sessions_of(f["SPY"], YEAR, "2026-01-15")
    assert ss[0] == "2026-01-01" and ss[-1] == "2026-01-15" and ss == sorted(ss)
    assert all(d <= "2026-01-15" for d in ss)                                    # N5: never a date > through
    assert B.sessions_of(f["SPY"], YEAR, "2025-06-01") == []
    assert B.carry_session(f["SPY"], YEAR) == "2025-12-31"
    late = f["SPY"][f["SPY"].index >= "2026-01-05"]
    assert B.carry_session(late, YEAR) is None                                   # NEGATIVE: starts in 2026
    assert B.carry_session(None, YEAR) is None and B.sessions_of(None, YEAR, "2026-01-02") == []


# ── replay_session ───────────────────────────────────────────────────────────────────────────────────────────────
def test_replay_session_shape_and_benchmarks_never_members():
    f, d = _uni()
    out = B.replay_session(f, d, "2026-02-27", pool_n=3)
    assert set(out) >= {"date", "s2", "dm", "row_syms", "pool", "rows", "ranked", "cand", "spy_12m", "v"}
    assert out["v"] == B.REPLAY_VERSION and out["date"] == "2026-02-27"
    assert out["s2"] == ["UPA"] and out["dm"][0] == "UPA" and len(out["dm"]) == 3
    assert "THIN" not in out["row_syms"]                                         # illiquid: never a row
    for b in scanner._BENCHMARKS:
        assert b not in out["row_syms"] and b not in out["s2"] and b not in out["dm"]
    assert out["pool"] == 6                                                       # 9 frames − 3 benchmarks


def test_benchmarks_never_rows_even_when_they_would_qualify():
    n = len(IDX)
    strong = {b: mk(IDX, path(n, 100, 0.005, 0.005, 20 + i)) for i, b in enumerate(scanner._BENCHMARKS)}
    f = universe(extra=strong)
    out = B.replay_session(f, days_of(f), "2026-02-27", pool_n=80)
    for b in scanner._BENCHMARKS:
        assert b not in out["row_syms"] and b not in out["s2"] and b not in out["dm"]


def test_no_look_ahead_later_bars_and_absurd_later_bar_change_nothing():
    f, d = _uni()
    session = "2026-01-30"
    cut = {s: df[df.index <= session] for s, df in f.items()}
    a = B.replay_session(cut, days_of(cut), session, pool_n=3)
    absurd = {}
    for s, df in f.items():
        x = df.copy()
        x.iloc[-1, x.columns.get_loc("close")] *= 100.0
        absurd[s] = x
    b = B.replay_session(f, d, session, pool_n=3)
    c = B.replay_session(absurd, days_of(absurd), session, pool_n=3)
    assert a == b == c


def test_parity_with_the_engines_composed_by_hand():
    f, d = _uni()
    session = "2026-02-13"
    out = B.replay_session(f, d, session, pool_n=4)
    sub = B.asof_frames(f, d, session)
    pool = [s for s in sub if s not in scanner._BENCHMARKS and not prices.is_stale(sub[s], asof=pd.Timestamp(session))]
    rs = rs_rank.rs_ranks(pool, frame_fn=sub.get)
    rows = [s for s in pool if len(sub[s]) >= 220 and adr.liquidity_check(sub[s])["liquid"]]
    s2 = []
    for s in rows:
        tr = trend_template.evaluate(s, sub[s])
        r = rs.get(s)
        tr.checks["rs_rank_at_least_70"] = bool(r and r >= 70)
        if all(tr.checks.values()) and (stage.classify(sub[s], vol=volume.analyze(sub[s])) or {}).get("stage") == 2:
            s2.append(s)
    dmp = dual_momentum.compute(top_n=4, scan={"all_results": [{"symbol": s, "name": s, "rs_rank": rs.get(s)}
                                                               for s in rows]}, frame_fn=sub.get)["picks"]
    assert out["row_syms"] == rows
    assert out["s2"] == sorted(s2)
    assert out["dm"] == [p["symbol"] for p in dmp]
    assert out["ranked"] == len(rs) and out["pool"] == len(pool)


def test_N5_future_or_non_session_date_is_refused():
    f, d = _uni()
    with pytest.raises(ValueError):
        B.replay_session(f, d, "2026-03-02")                 # after the benchmark's last bar
    with pytest.raises(ValueError):
        B.replay_session(f, d, "2026-01-03")                 # a Saturday
    with pytest.raises(ValueError):
        B.replay_session({k: v for k, v in f.items() if k != "SPY"},
                         {k: v for k, v in d.items() if k != "SPY"}, "2026-01-02")


def test_N4_delisted_name_leaves_the_pool_once_stale():
    f, _ = _uni()
    gone = f["UPA"][f["UPA"].index <= "2026-02-10"].copy()
    g = dict(f, GONE=gone)
    gd = days_of(g)
    early = B.replay_session(g, gd, "2026-02-12", pool_n=80)
    late = B.replay_session(g, gd, "2026-02-27", pool_n=80)
    assert "GONE" in early["row_syms"]
    assert "GONE" not in late["row_syms"] and "GONE" not in late["dm"] and "GONE" not in late["s2"]
    assert late["pool"] == early["pool"] - 1


def test_C12a_replay_session_never_touches_mongo_or_the_shared_cache(monkeypatch):
    f, d = _uni()
    monkeypatch.setattr(prices, "_get_mongo", raiser)
    monkeypatch.setattr(prices, "load_prices", raiser)
    monkeypatch.setattr(rs_rank, "load_prices", raiser)
    monkeypatch.setattr(dual_momentum.sepa_scanner, "load_latest", raiser)
    monkeypatch.setattr(dual_momentum.company_names, "name_for", raiser)
    out = B.replay_session(f, d, "2026-02-27", pool_n=3)
    assert out["s2"] == ["UPA"]
    assert "_get_mongo" not in inspect.getsource(B)


# ── replay (C12b) ────────────────────────────────────────────────────────────────────────────────────────────────
def test_replay_equals_per_session_and_procs2_equals_procs1():
    f, d = _uni()
    ss = ["2026-02-26", "2026-02-24", "2026-02-25", "2026-02-27"]
    one = B.replay(f, ss, procs=1, pool_n=3)
    two = B.replay(f, ss, procs=2, pool_n=3)
    assert [x["date"] for x in one] == sorted(ss)
    assert one == two
    assert one[0] == B.replay_session(f, d, "2026-02-24", pool_n=3)
    assert B._FORK_STATE == {}


def test_C12b_stop_turning_true_returns_none_nothing_partial():
    f, _ = _uni()
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return calls["n"] > 2

    assert B.replay(f, S26[:5], procs=1, pool_n=3, stop=stop) is None
    assert calls["n"] == 3
    assert B.replay(f, S26[:4], procs=2, pool_n=3, stop=lambda: True) is None
    calls["n"] = 0
    assert B.replay(f, S26[:4], procs=2, pool_n=3, stop=stop) is None
    assert B._FORK_STATE == {}
    assert B.replay(f, S26[:2], procs=1, pool_n=3, stop=lambda: False) is not None


# ── membership (C4) / recorded_from (C5) ──────────────────────────────────────────────────────────────────────────
def test_membership_first_on_still_and_N5_ignores_future_and_other_v():
    docs = [doc("2026-01-02", s2=["A"]), doc("2026-01-05", s2=["A", "B"], dm=["A"]),
            doc("2026-01-06", s2=["B"]), doc("2026-01-07", s2=["Z"]), doc("2026-01-05", s2=["Y"], v=99)]
    m = B.membership(docs, asof="2026-01-06")
    assert m["ignored"] == 2 and m["sessions"] == 3
    assert m["s2"]["first"] == {"A": "2026-01-02", "B": "2026-01-05"}
    assert m["s2"]["on"]["A"] == ["2026-01-02", "2026-01-05"]
    assert m["s2"]["still"] == {"A": False, "B": True}
    assert m["dm"]["first"] == {"A": "2026-01-05"}
    assert m["first_session"] == "2026-01-02" and m["last_session"] == "2026-01-06"
    assert "Z" not in m["s2"]["first"] and "Y" not in m["s2"]["first"]


def test_C4_carried_rules():
    carry = doc("2025-12-31", s2=["A", "C"], dm=["A"])
    docs = [doc("2026-01-02", s2=["A", "B"], dm=["B"]), doc("2026-01-05", s2=["A"]), doc("2026-01-06", s2=["A", "C"])]
    m = B.membership(docs, asof="2026-01-06", carry_doc=carry)
    assert m["carry_known"] is True
    assert m["s2"]["carried"] == {"A"}                       # carry session AND first session
    assert "B" not in m["s2"]["carried"]                     # NEGATIVE: first session only
    assert "C" not in m["s2"]["carried"] and m["s2"]["first"]["C"] == "2026-01-06"   # off on the first, back later
    assert m["dm"]["carried"] == set()                       # A was dm on the carry session, not on the first
    for bad in (None, dict(carry, v=99)):
        m2 = B.membership(docs, asof="2026-01-06", carry_doc=bad)
        assert m2["carry_known"] is False and m2["s2"]["carried"] == set()


def test_C4_carried_reaches_the_block_and_note_6():
    idx = IDX
    f = {"A": flat(idx, 10.0), "B": flat(idx, 10.0)}
    docs = [doc(d, s2=["A", "B"] if d == S26[0] else ["A"], rows=["A", "B"]) for d in S26]
    carry = doc("2025-12-31", s2=["A"], rows=["A", "B"])
    p = payload(docs, f, carry_doc=carry)
    rows = {r["symbol"]: r for r in p["rows"]}
    assert rows["A"]["s2"]["carried"] is True and rows["B"]["s2"]["carried"] is False
    assert p["base"]["s2"]["carried"] == 1 and p["carry_session"] == "2025-12-31"
    assert "were already listed on 2025-12-31" in p["notes"][5]
    p2 = payload(docs, f, carry_doc=None)
    assert all(not r["s2"]["carried"] for r in p2["rows"]) and p2["carry_session"] is None
    assert "is not known" in p2["notes"][5] and S26[0] in p2["notes"][5]
    p3 = payload(docs, f, carry_doc=dict(carry, v=99))
    assert "is not known" in p3["notes"][5] and p3["base"]["s2"]["carried"] == 0


def test_C4_any_carried_counts_the_first_list_block_not_the_union():
    """Spec 3.2: `base.any` counts on the `first_list` block. A name NEW on Stage 2 on the first session but CARRIED on
    Dual Momentum ties on first date -> first_list "s2" -> not counted in `any.carried` (probe 4: 322, not the 324
    union of the 1.4 table)."""
    f = {s: flat(IDX, 10.0) for s in ("A", "B", "C", "D", "E")}
    carry = doc("2025-12-31", s2=["A", "C"], dm=["A", "B", "E"], rows=list(f))
    docs = [doc(S26[0], s2=["A", "B", "C", "D"], dm=["A", "B", "D", "E"], rows=list(f)),
            doc(S26[1], s2=["A"], dm=["A", "E"], rows=list(f)),
            doc(S26[2], s2=["A", "E"], dm=["A"], rows=list(f))]
    p = payload(docs, f, carry_doc=carry)
    rows = {r["symbol"]: r for r in p["rows"]}
    assert rows["A"]["first_list"] == "s2" and rows["A"]["s2"]["carried"] and rows["A"]["dm"]["carried"]
    assert rows["B"]["first_list"] == "s2"                          # tie on 01-02 -> s2
    assert rows["B"]["s2"]["carried"] is False and rows["B"]["dm"]["carried"] is True
    assert rows["C"]["s2"]["carried"] is True and rows["C"]["dm"] is None
    assert rows["D"]["s2"]["carried"] is False and rows["D"]["dm"]["carried"] is False
    assert rows["E"]["first_list"] == "dm" and rows["E"]["dm"]["carried"] is True and rows["E"]["s2"]["carried"] is False
    assert p["base"]["s2"]["carried"] == 2                          # A, C
    assert p["base"]["dm"]["carried"] == 3                          # A, B, E
    assert p["base"]["any"]["carried"] == 3                         # A, C (s2 block), E (dm block)
    union = sum(1 for r in p["rows"] if any((r.get(L) or {}).get("carried") for L in ("s2", "dm")))
    assert union == 4 and p["base"]["any"]["carried"] < union       # NEGATIVE: B is not counted on `any`
    assert p["base"]["any"]["members"] == 5


def test_C5_recorded_from():
    def ds(*bys):
        return [doc("2026-01-%02d" % (i + 2), by=b) for i, b in enumerate(bys)]
    assert B.recorded_from(ds("rebuild", "rebuild", "nightly", "nightly")) == "2026-01-04"
    assert B.recorded_from(ds("nightly", "rebuild", "nightly")) == "2026-01-04"
    assert B.recorded_from(ds("nightly", "nightly", "rebuild")) is None
    assert B.recorded_from([]) is None and B.recorded_from(None) is None
    f = {"A": flat(IDX, 10.0)}
    rb = [doc(d, s2=["A"], rows=["A"]) for d in S26]
    assert payload(rb, f)["notes"][2] == B.NOTE_3_REPLAY
    nt = [dict(x, by="nightly") if x["date"] >= S26[-3] else x for x in rb]
    p = payload(nt, f)
    assert p["recorded_from"] == S26[-3] and p["notes"][2] == B.NOTE_3_RECORDED.format(d=S26[-3])


# ── block / boundaries / N6 ─────────────────────────────────────────────────────────────────────────────────────
def test_block_fields_and_multiple_boundaries():
    idx = pd.bdate_range("2026-01-02", periods=6)
    f = mk(idx, [10.0, 12.0, 20.0, 15.0, 31.0, 25.0])
    b = B.block(f, B.day_values(f), "2026-01-02", on_dates=["2026-01-02", "2026-01-05"], last_session="2026-01-05")
    assert b["first_close"] == 10.0 and b["peak_close"] == 31.0 and b["peak_date"] == "2026-01-08"
    assert b["multiple"] == 3.1 and b["pct_peak"] == 210.0 and b["pct_last"] == 150.0 and b["sessions_to_peak"] == 4
    assert (b["x2_date"], b["x2_sessions"]) == ("2026-01-06", 2)
    assert (b["x3_date"], b["x3_sessions"]) == ("2026-01-08", 4)
    assert b["x5_date"] is None and b["x5_sessions"] is None
    assert b["sessions_on"] == 2 and b["still_on"] is True and b["last_on"] == "2026-01-05"
    assert b["months_on"] == [["2026-01", 2]] and b["chart_from"] == "2026-01-02" and b["carried"] is False
    exact = mk(idx[:2], [10.0, 20.0])
    e = B.block(exact, B.day_values(exact), "2026-01-02", on_dates=["2026-01-02"], last_session="2026-01-02")
    assert e["multiple"] == 2.0 and e["x2_date"] == "2026-01-05"
    under = mk(idx[:2], [10.0, 19.999])
    u = B.block(under, B.day_values(under), "2026-01-02", on_dates=["2026-01-02"], last_session="2026-01-02")
    assert u["multiple"] < 2.0 and u["x2_date"] is None
    assert B.block(f, B.day_values(f), "2026-01-03", on_dates=[], last_session=None) is None      # no such bar
    zero = mk(idx[:2], [0.0, 5.0])
    assert B.block(zero, B.day_values(zero), "2026-01-02", on_dates=[], last_session=None) is None


def test_block_chart_from_is_lead_sessions_before_the_anchor():
    f = flat(IDX, 10.0)
    dv = B.day_values(f)
    b = B.block(f, dv, "2026-02-27", on_dates=["2026-02-27"], last_session="2026-02-27")
    i0 = len(IDX) - 1
    assert b["chart_from"] == str(dv[i0 - B.chart_lead_sessions()])


def test_N6_peak_before_first_appearance_is_impossible():
    n = len(IDX)
    c = np.full(n, 10.0)
    i0 = int(np.searchsorted(IDX, pd.Timestamp("2026-02-02")))
    c[i0 - 30] = 50.0                                       # the highest close, 30 sessions BEFORE the first date
    f = mk(IDX, c)
    b = B.block(f, B.day_values(f), "2026-02-02", on_dates=["2026-02-02"], last_session="2026-02-02")
    assert b["peak_date"] >= b["first_date"] and b["multiple"] >= 1.0 and b["sessions_to_peak"] >= 0
    fall = mk(IDX, np.linspace(30.0, 5.0, n))
    b2 = B.block(fall, B.day_values(fall), "2026-02-02", on_dates=["2026-02-02"], last_session="2026-02-02")
    assert b2["multiple"] == 1.0 and b2["peak_date"] == b2["first_date"] and b2["pct_last"] < 0


def test_first_list_tie_is_s2_and_rename_keeps_the_first_date():
    f = {"A": flat(IDX, 10.0)}
    docs = [doc(S26[0], s2=["A"], dm=["A"], rows=["A"])] + [doc(d, rows=["A"]) for d in S26[1:]]
    p = payload(docs, f)
    assert p["rows"][0]["first_list"] == "s2"
    docs2 = [doc(S26[0], dm=["A"], rows=["A"]), doc(S26[1], s2=["A"], rows=["A"])]
    assert payload(docs2, f)["rows"][0]["first_list"] == "dm"
    ren = [doc("2026-01-02", s2=["OLD"]), doc("2026-01-05", s2=["NEW"])]
    m = B.membership(ren, asof="2026-01-05", resolve=lambda s: "NEW" if s == "OLD" else s)
    assert m["s2"]["first"] == {"NEW": "2026-01-02"} and m["s2"]["on"]["NEW"] == ["2026-01-02", "2026-01-05"]


# ── N1 / C8 split guard ─────────────────────────────────────────────────────────────────────────────────────────
def _split_frame(jump_at, lo=2.0, hi=20.0):
    n = len(IDX)
    j = int(np.searchsorted(IDX, pd.Timestamp(jump_at)))
    c = np.r_[lo * (1 + 0.0001 * np.arange(j)), hi * (1 + 0.0001 * np.arange(n - j))]
    return mk(IDX, c)


SPLIT_JUMP = "2026-01-12"
REV_SPLIT = {"execution_date": SPLIT_JUMP, "split_from": 10.0, "split_to": 1.0}


def _split_case(first="2026-01-05", jump=SPLIT_JUMP, **kw):
    f = {"SPL": _split_frame(jump), "OK": flat(IDX, 10.0)}
    docs = series_docs({"SPL": {first}, "OK": set(S26)})
    return payload(docs, f, **kw), f


def test_N1_unadjusted_listed_split_withholds_every_price_field():
    asked = []

    def splits(sym, since):
        asked.append((sym, since))
        return [REV_SPLIT]

    p, _ = _split_case(splits_fn=splits, adjusted_fn=lambda m, sp: (False, 1.0))
    r = next(x for x in p["rows"] if x["symbol"] == "SPL")
    assert r["state"] == "split_unadjusted" and r["split_check"] == "unadjusted" and r["winner"] is False
    assert all(r["s2"][k] is None for k in B.PRICE_FIELDS)
    assert r["s2"]["first_date"] == "2026-01-05" and r["s2"]["sessions_on"] == 1
    assert "1-for-10" in r["state_text"] and SPLIT_JUMP in r["state_text"]
    b = p["base"]["s2"]
    assert b["withheld"] == 1 and b["x2"] == 0 and b["x3"] == 0 and b["x5"] == 0 and b["measured"] == 1
    assert p["base"]["any"]["withheld"] == 1 and "(1 tonight)" in p["notes"][7]
    i0 = int(np.searchsorted(IDX, pd.Timestamp("2026-01-05")))
    assert asked == [("SPL", IDX[max(0, i0 - B.split_lookback_sessions())].strftime("%Y-%m-%d"))]


def test_N1_mirrors_clean_and_unchecked():
    p, _ = _split_case()                                     # same jump, NO listed split: a real move
    r = next(x for x in p["rows"] if x["symbol"] == "SPL")
    assert r["split_check"] == "clean" and r["state"] == "ok" and r["s2"]["multiple"] > 9 and r["winner"]
    p, _ = _split_case(splits_fn=lambda s, since: [REV_SPLIT], adjusted_fn=lambda m, sp: (True, 0.1))
    r = next(x for x in p["rows"] if x["symbol"] == "SPL")
    assert r["split_check"] == "clean" and r["s2"]["multiple"] > 9

    def boom(s, since):
        raise RuntimeError("provider down")
    p, _ = _split_case(splits_fn=boom)
    r = next(x for x in p["rows"] if x["symbol"] == "SPL")
    assert r["split_check"] == "unchecked" and r["state"] == "ok" and r["s2"]["multiple"] > 9
    assert r["state_text"] == B.STATE_UNCHECK and p["base"]["s2"]["unchecked"] == 1
    p, _ = _split_case(splits_fn=lambda s, since: [REV_SPLIT], adjusted_fn=lambda m, sp: (None, None))
    assert next(x for x in p["rows"] if x["symbol"] == "SPL")["split_check"] == "unchecked"
    calls = []
    f = {"OK": flat(IDX, 10.0)}
    payload(series_docs({"OK": set(S26)}), f, splits_fn=lambda s, since: calls.append(s) or [])
    assert calls == []                                       # a frame with no jump never asks for splits


def test_C8_split_before_the_listing_inside_the_lookback_is_screened():
    first = "2026-02-02"
    i0 = int(np.searchsorted(IDX, pd.Timestamp(first)))
    jump = IDX[i0 - 100].strftime("%Y-%m-%d")
    asked = []

    def splits(sym, since):
        asked.append(since)
        return [{"execution_date": jump, "split_from": 10.0, "split_to": 1.0}]

    p, f = _split_case(first=first, jump=jump, splits_fn=splits, adjusted_fn=lambda m, sp: (False, 1.0))
    r = next(x for x in p["rows"] if x["symbol"] == "SPL")
    assert r["state"] == "split_unadjusted"
    assert asked == [IDX[i0 - B.split_lookback_sessions()].strftime("%Y-%m-%d")]
    dv = B.day_values(f["SPL"])
    jd, since = B.jump_dates(f["SPL"], dv, first, lookback=B.split_lookback_sessions())
    assert jd == [jump] and since == asked[0]
    assert B.jump_dates(f["SPL"], dv, first)[0] == []        # lookback None: only bars after the anchor


def test_C8_negatives_old_jump_future_split_and_noop_split():
    old = IDX[5].strftime("%Y-%m-%d")                        # far older than the 252-session lookback
    p, _ = _split_case(first="2026-02-02", jump=old, splits_fn=raiser)
    assert next(x for x in p["rows"] if x["symbol"] == "SPL")["split_check"] == "none"
    for sp in ({"execution_date": "2026-03-10", "split_from": 10.0, "split_to": 1.0},    # after asof
               {"execution_date": SPLIT_JUMP, "split_from": 1.0, "split_to": 1.0}):    # from == to
        p, _ = _split_case(splits_fn=lambda s, since, sp=sp: [sp], adjusted_fn=raiser)
        r = next(x for x in p["rows"] if x["symbol"] == "SPL")
        assert r["split_check"] == "clean" and r["state"] == "ok"
    assert B.split_state("X", [], None, asof="2026-02-27", splits_fn=raiser, adjusted_fn=raiser) == ("none", None)
    assert B.jump_dates(flat(IDX), B.day_values(flat(IDX)), "2026-01-03") == ([], None)    # no anchor bar


# ── N2 / N3 / N4 ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_N2_no_frame_and_no_bar_on_the_first_date_are_no_bars():
    late = flat(IDX[IDX >= "2026-01-15"], 10.0)
    f = {"OK": flat(IDX, 10.0), "LATE": late}
    docs = series_docs({"OK": set(S26), "GHOST": {S26[0]}, "LATE": {"2026-01-05"}})
    p = payload(docs, f)
    rows = {r["symbol"]: r for r in p["rows"]}
    for s in ("GHOST", "LATE"):
        assert rows[s]["state"] == "no_bars" and rows[s]["state_text"] == B.STATE_NOBARS and not rows[s]["winner"]
        assert all(rows[s]["s2"][k] is None for k in B.PRICE_FIELDS)
    assert p["base"]["s2"]["members"] == 3 and p["base"]["s2"]["measured"] == 1
    assert rows["GHOST"]["last_bar"] is None and rows["LATE"]["last_bar"] == "2026-02-27"


def test_N3_one_session_only_is_a_counted_member():
    f = {"ONE": flat(IDX, 10.0), "OK": flat(IDX, 10.0)}
    p = payload(series_docs({"ONE": {"2026-01-20"}, "OK": set(S26)}), f)
    r = next(x for x in p["rows"] if x["symbol"] == "ONE")
    assert r["s2"]["sessions_on"] == 1 and p["base"]["s2"]["members"] == 2 and p["base"]["s2"]["one_session"] == 1
    assert "1 Stage 2 names" in p["notes"][8]


def test_N4_delisted_mid_year_is_ended_not_stale():
    n = len(IDX)
    c = np.r_[np.full(n - 20, 10.0), np.full(20, 30.0)]
    c[n - 25] = 40.0
    gone = mk(IDX, c)
    gone = gone[gone.index <= "2026-02-10"]
    f = {"GONE": gone, "OK": flat(IDX, 10.0)}
    on = {d for d in S26 if d <= "2026-02-10"}
    p = payload(series_docs({"GONE": on, "OK": set(S26)}), f, asof="2026-02-27")
    r = next(x for x in p["rows"] if x["symbol"] == "GONE")
    assert r["ended"] is True and r["last_bar"] == "2026-02-10" and r["stale"] is False
    assert r["s2"]["still_on"] is False and r["s2"]["peak_date"] <= r["last_bar"]
    assert r["s2"]["pct_last"] == round((float(gone["close"].iloc[-1]) / 10.0 - 1) * 100, 1)
    assert r["state_text"] == B.STATE_ENDED.format(last_bar="2026-02-10")
    ok = next(x for x in p["rows"] if x["symbol"] == "OK")
    assert ok["ended"] is False and ok["state_text"] is None


# ── C12c stale ───────────────────────────────────────────────────────────────────────────────────────────────────
def _stale_setup():
    n = len(IDX)
    c = np.r_[np.full(n - 10, 10.0), np.full(10, 25.0)]
    f = {"RUN": mk(IDX, c), "OK": flat(IDX, 10.0)}
    docs = series_docs({"RUN": set(S26), "OK": set(S26)})
    return f, docs


def test_C12c_missing_frame_with_a_good_prior_row_is_stale():
    f, docs = _stale_setup()
    night1 = payload(docs, f)
    r1 = next(x for x in night1["rows"] if x["symbol"] == "RUN")
    assert r1["state"] == "ok" and r1["winner"] and not r1["stale"]
    f2 = {"OK": f["OK"]}
    night2 = payload(docs, f2, prior=night1)
    r2 = next(x for x in night2["rows"] if x["symbol"] == "RUN")
    assert r2["stale"] is True and r2["state"] == "ok" and r2["stale_asof"] == night1["asof"]
    assert r2["state_text"] == B.STATE_STALE.format(stale_asof=night1["asof"])
    assert all(r2["s2"][k] == r1["s2"][k] for k in B.PRICE_FIELDS)
    assert night2["base"]["s2"]["stale"] == 1 and night2["base"]["s2"]["measured"] == 2 and r2["winner"]
    later = dict(night2, asof="2026-03-02")
    night3 = payload(docs, f2, prior=later)
    r3 = next(x for x in night3["rows"] if x["symbol"] == "RUN")
    assert r3["stale"] is True and r3["stale_asof"] == night1["asof"]       # unchanged on a second night


def test_C12c_negatives_never_bring_a_withheld_or_mismatched_number_back():
    f, docs = _stale_setup()
    night1 = payload(docs, f)
    f2 = {"OK": f["OK"]}

    def run_with(prior):
        return next(x for x in payload(docs, f2, prior=prior)["rows"] if x["symbol"] == "RUN")

    assert run_with(None)["state"] == "no_bars"
    for st in ("split_unadjusted", "no_bars"):
        pr = json.loads(json.dumps(night1))
        next(x for x in pr["rows"] if x["symbol"] == "RUN")["state"] = st
        assert run_with(pr)["state"] == "no_bars"
    pr = json.loads(json.dumps(night1))
    next(x for x in pr["rows"] if x["symbol"] == "RUN")["s2"]["first_date"] = "2026-01-05"
    assert run_with(pr)["state"] == "no_bars"
    assert run_with(dict(night1, v=99))["state"] == "no_bars"
    assert run_with(dict(night1, year=2025))["state"] == "no_bars"


# ── C3 comparison ────────────────────────────────────────────────────────────────────────────────────────────────
D1, D2, D3, D4 = "2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07"


def _cmp_fixture():
    idx = pd.DatetimeIndex([D1, D2, D3, D4])
    f = {"A": mk(idx, [10, 10, 25, 19]), "B": mk(idx, [10, 5, 12, 31]), "C": mk(idx, [10, 10, 10, 9]),
         "D": mk(idx[1:], [5, 5, 5]), "E": mk(idx, [10, 21, 8, 8])}
    docs = [doc(D1, s2=["A", "E"], rows=["A", "B", "C", "D", "E"]),
            doc(D2, s2=["A", "B"], dm=["C"], rows=["A", "B", "C", "E"])]
    return f, docs


def test_C3_comparison_rates_exact():
    f, docs = _cmp_fixture()
    c = B.comparison(docs, f, days_of(f))
    assert c["ever_rows"] == 5
    assert c["rate"][D1] == {2.0: 0.75, 3.0: 0.25, 5.0: 0.0}          # A 2.5, B 3.1, C 1.0, E 2.1; D has no bar
    assert c["rate"][D2] == {2.0: 0.5, 3.0: 0.25, 5.0: 0.25}          # A 2.5, B 6.2, C 1.0, E 1.0
    no_a = [dict(docs[0], row_syms=["B", "C", "D", "E"])]
    assert B.comparison(no_a, f, days_of(f))["rate"][D1][2.0] == pytest.approx(2 / 3)   # the member is in the group


def test_C3_base_cmp_by_month_listed_pct_and_now_counts():
    f, docs = _cmp_fixture()
    p = payload(docs, f, asof=D2)
    a, s2, dm = p["base"]["any"], p["base"]["s2"], p["base"]["dm"]
    assert (s2["members"], s2["measured"], s2["x2"], s2["x3"], s2["x5"]) == (3, 3, 3, 1, 1)
    assert s2["cmp"] == {"x2_pct": 66.7, "x3_pct": 25.0, "x5_pct": 8.3}
    assert dm["cmp"] == {"x2_pct": 50.0, "x3_pct": 25.0, "x5_pct": 25.0} and dm["x2"] == 0
    assert a["measured"] == 4 and a["x2"] == 3 and a["cmp"]["x2_pct"] == 62.5
    assert a["line"] == ("3 of 4 at least doubled, listed close to peak close (75.0%). Any liquid name from the same "
                         "dates: 62.5%. One year, hindsight.")
    assert a["ever_rows"] == 5 and a["listed_pct"] == 80.0 and s2["listed_pct"] == 60.0 and dm["listed_pct"] == 20.0
    assert a["by_month"] == [{"month": "2026-01", "members": 4, "x2": 3, "x3": 1, "x2_pct": 75.0, "cmp_x2_pct": 62.5}]
    assert sum(m["members"] for m in a["by_month"]) == a["members"]
    assert a["now_under_x2"] == 2 and a["now_under_first"] == 1                # A +90%, E −20%; B +520%
    assert "Of the 3 that doubled, 2 are back under 2× and 1 are below their listed close." == p["notes"][11]


def test_C3_negative_doc_without_row_syms_drops_the_comparison():
    f, docs = _cmp_fixture()
    docs = [docs[0], dict(docs[1], row_syms=None)]
    c = B.comparison(docs, f, days_of(f))
    assert c["rate"][D2] is None and c["rate"][D1] is not None
    p = payload(docs, f, asof=D2)
    for k in ("any", "s2", "dm"):
        assert p["base"][k]["cmp"] is None
    assert p["base"]["any"]["line"] == "3 of 4 at least doubled, listed close to peak close (75.0%). One year, hindsight."
    assert p["base"]["any"]["by_month"][0]["cmp_x2_pct"] is None


# ── payload shape, NaN, wording, winners_view ────────────────────────────────────────────────────────────────────
def _rich_payload():
    n = len(IDX)
    c = np.r_[np.full(n - 30, 10.0), np.linspace(10, 35, 30)]
    c[n - 20] = float("nan")                                  # a NaN close inside the window
    f = {"WIN": mk(IDX, c), "OK": flat(IDX, 10.0), "ETFX": flat(IDX, 20.0)}
    docs = series_docs({"WIN": {d for d in S26 if d >= "2026-01-05"}, "OK": set(S26), "ETFX": {S26[3]}},
                       extra_rows=["NEVER"])
    docs[2]["dm"] = ["WIN"]
    return payload(docs, f, etfs={"ETFX"}, cut_n=25, live_rows_n=1830, carry_doc=doc("2025-12-31", s2=["OK"]))


def test_payload_top_level_rows_and_order():
    p = _rich_payload()
    for k in ("state", "year", "prev_year", "v", "title", "asof", "first_session", "carry_session", "sessions",
              "built_at", "built_at_et", "recorded_from", "asof_line", "hindsight_line", "chips", "lists", "sorts",
              "base", "labels", "mark_labels", "notes", "counts", "rows_scope", "rows"):
        assert k in p, k
    assert p["state"] == "ok" and p["year"] == 2026 and p["prev_year"] == 2025 and p["rows_scope"] == "all"
    assert p["title"] == "🏆 Big winners — Stage 2 & Dual Momentum, 2026"
    assert p["asof_line"] == ("Closed daily bars through Fri 2026-02-27 · %d sessions from 2026-01-01 · rebuilt "
                              "2025-12-18 20:00 ET" % len(S26))
    assert [c["key"] for c in p["chips"]] == ["x2", "x3", "x5", "all"] and p["chips"][3]["min"] is None
    assert [x["key"] for x in p["lists"]] == ["any", "s2", "dm"]
    assert [x["key"] for x in p["sorts"]] == ["multiple", "first", "double"]
    assert p["labels"]["carried"] == "On the list at the start of 2026" and p["mark_labels"]["carried_dm"] == "DM from 2025"
    assert [r["symbol"] for r in p["rows"]][0] == "WIN"
    win = p["rows"][0]
    assert win["winner"] and win["first_list"] == "s2" and win["dm"]["first_date"] == S26[2]
    assert next(r for r in p["rows"] if r["symbol"] == "ETFX")["is_etf"] is True
    assert p["counts"] == {"members": 3, "winners": 1, "rows": 3}
    row_keys = {"symbol", "is_etf", "first_list", "state", "state_text", "split_check", "stale", "stale_asof", "ended",
                "last_bar", "last_close", "winner", "s2", "dm"}
    assert all(set(r) == row_keys for r in p["rows"])
    assert set(win["s2"]) == set(B.MEMBER_FIELDS) | set(B.PRICE_FIELDS)
    assert "the live scan 1,830" in p["notes"][4]


def test_nan_close_scrubs_to_strict_json():
    p = _rich_payload()
    json.dumps(B.scrub(p), allow_nan=False)
    assert B.scrub({"a": [float("nan"), float("inf"), np.float64("nan"), np.int64(3), 1.5]}) == {"a": [None, None, None, 3, 1.5]}


def _strings(o, path=()):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _strings(v, path + (k,))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _strings(v, path + (i,))
    elif isinstance(o, str):
        yield path, o


def test_wording_no_forbidden_words_no_unfilled_placeholders():
    p = _rich_payload()
    for path_, s in _strings(p):
        assert not re.search(r"bounc", s, re.I), (path_, s)
        assert not re.search(r"\bedge\b", s, re.I), (path_, s)
        assert not re.search(r"\bpredict", s, re.I), (path_, s)
        assert "signal" not in s.replace("not a signal", ""), (path_, s)
        if path_ in (("labels", "open_symbol"), ("labels", "show_more")):
            continue
        assert not re.search(r"\{[a-z_]*\}", s), (path_, s)
    assert p["labels"]["open_symbol"] == "Open {symbol}" and p["labels"]["show_more"] == "Show {n} more"
    for k in ("any", "s2", "dm"):
        line = p["base"][k]["line"]
        if p["base"][k]["measured"]:
            assert line.endswith("One year, hindsight.")
            if p["base"][k]["cmp"] is not None:
                assert "Any liquid name from the same dates: %.1f%%" % p["base"][k]["cmp"]["x2_pct"] in line
        else:
            assert line == B.BASE_EMPTY
    assert len(p["notes"]) == 13


def test_empty_list_line_is_base_empty():
    f = {"A": flat(IDX, 10.0)}
    p = payload(series_docs({"A": set(S26)}), f)
    assert p["base"]["dm"]["measured"] == 0 and p["base"]["dm"]["line"] == B.BASE_EMPTY
    assert p["base"]["dm"]["cmp"] is None
    assert len(p["notes"]) == 12                               # no note 13 when nothing was cut


def test_note_numbers_are_built_from_the_constants(monkeypatch):
    p = _rich_payload()
    n = p["notes"]
    assert "RS at least %d" % B.RS_MIN in n[0]
    assert "the top %d " % B.dm_pool_n() in n[1]
    assert "from %d sessions before" % B.split_lookback_sessions() in n[7]
    assert "%d+ daily bars" % B.ROW_MIN_BARS in n[9]
    assert "more than %d days" % prices.SPLICE_MAX_GAP_DAYS in n[12]
    assert "past {:g}×".format(prices.SPLICE_MAX_JUMP_RATIO) in n[12]
    monkeypatch.setattr(B, "RS_MIN", 71)
    monkeypatch.setattr(B, "ROW_MIN_BARS", 221)
    monkeypatch.setattr(prices, "SPLICE_MAX_GAP_DAYS", 11)
    monkeypatch.setattr(B, "split_lookback_sessions", lambda: 250)
    monkeypatch.setattr(B, "dm_pool_n", lambda: 79)
    m = _rich_payload()["notes"]
    assert "RS at least 71" in m[0] and "the top 79 " in m[1] and "from 250 sessions" in m[7]
    assert "221+ daily bars" in m[9] and "more than 11 days" in m[12]


def test_winners_view_keeps_everything_but_rows_and_does_not_mutate():
    p = _rich_payload()
    before = json.dumps(B.scrub(p), sort_keys=True)
    w = B.winners_view(p)
    assert json.dumps(B.scrub(p), sort_keys=True) == before
    assert set(w) == set(p) and w["rows_scope"] == "winners"
    assert [r["symbol"] for r in w["rows"]] == ["WIN"] and w["counts"]["rows"] == 1
    assert w["counts"]["members"] == p["counts"]["members"] and w["base"] == p["base"]
    for k in p:
        if k not in ("rows", "rows_scope", "counts"):
            assert w[k] == p[k] if not (isinstance(p[k], float) and math.isnan(p[k])) else True


def test_build_payload_ignores_docs_of_another_year_and_never_raises_on_empty():
    f = {"A": flat(IDX, 10.0)}
    docs = series_docs({"A": set(S26)}) + [doc("2025-12-31", s2=["ZZ"])]
    p = payload(docs, f, asof=S26[-1])
    assert "ZZ" not in {r["symbol"] for r in p["rows"]} and p["first_session"] == S26[0]
    e = payload([], {}, asof="2026-02-27")
    assert e["rows"] == [] and e["base"]["any"]["line"] == B.BASE_EMPTY and e["sessions"] == 0


# ── source pins (drift alarms) ───────────────────────────────────────────────────────────────────────────────────
def test_source_pins():
    src = inspect.getsource(scanner._analyze_symbol)
    assert 'tr.checks["rs_rank_at_least_70"] = bool(rs and rs >= 70)' in src
    assert "len(df) < 220" in src
    assert 'bool(tr.pass_all and liq["liquid"])' in src
    assert B.RS_MIN == 70 and B.ROW_MIN_BARS == 220
    from chart_maps import board
    assert B.dm_pool_n() == board.LIMIT_MAX
    assert B.chart_lead_sessions() == dual_momentum.LOOKBACKS["return_3m"]
    assert B.split_lookback_sessions() == dual_momentum.LOOKBACKS["return_12m"]
    lbs = [int(x) for x in re.findall(r"_return\(df,\s*(\d+)\)", inspect.getsource(rs_rank.rs_score))]
    assert lbs and max(lbs) <= B.split_lookback_sessions()
    sp = inspect.getsource(prices.splice_history)
    assert "gap_days > SPLICE_MAX_GAP_DAYS" in sp and "ratio > SPLICE_MAX_JUMP_RATIO" in sp
    assert B.FRAME_PERIOD in prices.PERIOD_DAYS
    assert B.WINNER_MIN_MULTIPLE == 2.0 and B.MARK_MULTIPLES == (2.0, 3.0)
    core = inspect.getsource(B)
    for forbidden in ("load_prices(", "_get_mongo", "time.time(", "datetime.now(", "requests", "_http("):
        assert forbidden not in core, forbidden
