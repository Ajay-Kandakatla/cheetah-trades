"""resil_traits audit fixes (2026-12-07): the cache gate reads closed days on
today's company row; renames are rebased on the new ticker's later splits and
a reused old string gets its own row; placebo tiles take the latest map on or
before their start; the price floor reads the close as it printed; the type is
tested before the row. Synthetic stores only - no network, no Mongo."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from scripts import resil_traits_data as D
from scripts import resil_traits_rows as R
from sepa import prices


def _store(tickers, n=40):
    days = [d.date().isoformat() for d in pd.bdate_range("2022-01-03", periods=n)]
    return D.empty_store(tickers, days)


def _fill(st, t, a, b, px=10.0, vol=1000.0):
    r = st.rows_for[t][0][2]
    for arr in (st.o, st.h, st.l, st.c):
        arr[r, a:b] = px
    st.v[r, a:b] = vol
    return r


def _maps(st, m1, m2, d1=5, d2=30, extra=()):
    out = [{"date": st.days[d1], "types": {k: v[0] for k, v in m1.items()}, "figi": {k: v[1] for k, v in m1.items()}},
           {"date": st.days[d2], "types": {k: v[0] for k, v in m2.items()}, "figi": {k: v[1] for k, v in m2.items()}}]
    for d, m in extra:
        out.append({"date": st.days[d], "types": {k: v[0] for k, v in m.items()},
                    "figi": {k: v[1] for k, v in m.items()}})
    return out


def _frame(st, closes):
    return pd.DataFrame({"close": closes}, index=pd.to_datetime(st.days))


# ---------------------------------------------------------------------------
# HIGH - the cache gate
# ---------------------------------------------------------------------------
def test_cache_gate_skips_the_as_of_partial_bar():
    st = _store(["SPY"], n=10)
    _fill(st, "SPY", 0, 10, px=20.0)
    cache = [20.0] * 9 + [20.9]                       # the as-of bar: a partial in-session print
    v = D.validate_against_cache(st, {"SPY": _frame(st, cache)}, st.days[-1])
    assert v["gate_ok"] is True and v["disagree"] == [] and v["names_agree_every_day"] == 1


def test_NEG_cache_gate_still_catches_a_closed_day_mismatch():
    st = _store(["SPY"], n=10)
    _fill(st, "SPY", 0, 10, px=20.0)
    cache = [20.0] * 8 + [20.9, 20.0]                 # a CLOSED day (before the as-of) disagrees
    v = D.validate_against_cache(st, {"SPY": _frame(st, cache)}, st.days[-1])
    assert v["gate_ok"] is False and v["disagree"][0]["sym"] == "SPY"


def test_cache_gate_reads_the_row_that_carries_the_ticker_today():
    st = _store(["OLDCO", "NEWCO"])
    _fill(st, "OLDCO", 0, 21, px=10.0)
    _fill(st, "NEWCO", 0, 5, px=77.0)                 # an earlier, different listing under the string
    _fill(st, "NEWCO", 21, 40, px=10.0)
    st, rep = D.stitch_renames(st, _maps(st, {"OLDCO": ("CS", "X"), "NEWCO": ("ETF", "E")},
                                         {"NEWCO": ("CS", "X")}))
    assert rep["n_links"] == 1
    cache = [10.0] * 40                               # the cache holds today's company across its rename
    v = D.validate_against_cache(st, {"NEWCO": _frame(st, cache)}, st.days[-1])
    assert v["gate_ok"] is True and v["disagree"] == []


def test_NEG_cache_gate_today_row_still_disagrees_on_a_bad_old_bar():
    st = _store(["OLDCO", "NEWCO"])
    _fill(st, "OLDCO", 0, 21, px=10.0)
    _fill(st, "NEWCO", 21, 40, px=10.0)
    st, _ = D.stitch_renames(st, _maps(st, {"OLDCO": ("CS", "X")}, {"NEWCO": ("CS", "X")}))
    cache = [10.0] * 40
    cache[3] = 11.0
    v = D.validate_against_cache(st, {"NEWCO": _frame(st, cache)}, st.days[-1])
    assert v["gate_ok"] is False and v["disagree"][0]["sym"] == "NEWCO"


def test_NEG_cache_gate_skips_a_name_not_stored_today():
    st = _store(["SPY"], n=10)
    _fill(st, "SPY", 0, 10, px=20.0)
    v = D.validate_against_cache(st, {"ZZZZ": _frame(st, [5.0] * 10)}, st.days[-1])
    assert v["names_checked"] == 0 and v["gate_ok"] is False


# ---------------------------------------------------------------------------
# MEDIUM - renames rebased on the new ticker's later splits
# ---------------------------------------------------------------------------
def _split(t, st, i, fr, to):
    return {"ticker": t, "execution_date": st.days[i], "split_from": float(fr), "split_to": float(to)}


def test_rename_is_rebased_on_a_later_forward_split():
    st = _store(["WSTG", "CLMB"])
    _fill(st, "WSTG", 0, 21, px=40.0, vol=1000.0)
    _fill(st, "CLMB", 21, 40, px=10.0)                 # adjusted for the 4:1 split at day 30
    spl = [_split("CLMB", st, 30, 1, 4)]
    st, rep = D.stitch_renames(st, _maps(st, {"WSTG": ("CS", "X")}, {"CLMB": ("CS", "X")}), spl)
    r = D.row_of(st, "CLMB", 35)
    assert rep["n_links"] == 1 and rep["rebased"] == 1 and rep["links"][0]["rebase"] == pytest.approx(0.25)
    assert r == D.row_of(st, "WSTG", 10)
    c = st.c[r].astype(float)
    assert np.allclose(c[:40], 10.0)                   # no false one-day step at the switch
    assert st.v[r, 10] == pytest.approx(4000.0)        # dollar volume is unchanged
    assert st.c[r, 10] * st.v[r, 10] == pytest.approx(40.0 * 1000.0)


def test_NEG_without_the_split_the_old_step_stays():
    st = _store(["WSTG", "CLMB"])
    _fill(st, "WSTG", 0, 21, px=40.0)
    _fill(st, "CLMB", 21, 40, px=10.0)
    st, rep = D.stitch_renames(st, _maps(st, {"WSTG": ("CS", "X")}, {"CLMB": ("CS", "X")}))
    r = D.row_of(st, "CLMB", 35)
    assert rep["rebased"] == 0 and st.c[r, 20] == 40.0 and st.c[r, 21] == 10.0


def test_reverse_split_rebase_turns_a_scale_refusal_into_a_link():
    st = _store(["LLNW", "EGIO"])
    _fill(st, "LLNW", 0, 21, px=2.46)
    _fill(st, "EGIO", 21, 40, px=24.6)                 # adjusted for a later 1-for-10 reverse split
    maps = _maps(st, {"LLNW": ("CS", "X")}, {"EGIO": ("CS", "X")})
    _, rep0 = D.stitch_renames(_reload(st), maps)
    assert rep0["n_links"] == 0 and rep0["not_linked"]["scale"] == 1
    st, rep = D.stitch_renames(st, maps, [_split("EGIO", st, 33, 10, 1)])
    r = D.row_of(st, "EGIO", 35)
    assert rep["n_links"] == 1 and np.allclose(st.c[r, :40], 24.6, rtol=1e-5)


def _reload(st):
    cp = D.empty_store(list(st.tickers), list(st.days))
    for k in ("o", "h", "l", "c", "v"):
        getattr(cp, k)[:] = getattr(st, k)
    return cp


def test_NEG_splits_before_the_switch_or_after_the_company_left_the_string_do_not_rebase():
    st = _store(["A", "B"])
    _fill(st, "A", 0, 21, px=10.0)
    _fill(st, "B", 21, 40, px=10.0)
    spl = [_split("B", st, 20, 1, 4),                   # on the switch day itself: already in A's bars
           _split("B", st, 36, 1, 4),                   # after a later map that no longer carries B
           _split("A", st, 25, 1, 4)]                   # the OLD ticker's string, not the new one
    maps = _maps(st, {"A": ("CS", "X")}, {"B": ("CS", "X")}, extra=[(35, {"C": ("CS", "X")})])
    st, rep = D.stitch_renames(st, maps, spl)
    r = D.row_of(st, "B", 30)
    assert rep["n_links"] >= 1 and rep["rebased"] == 0 and np.allclose(st.c[r, :30], 10.0)


# ---------------------------------------------------------------------------
# MEDIUM - an old string reused after the later map
# ---------------------------------------------------------------------------
def test_reused_old_string_links_and_gets_its_own_row():
    st = _store(["FB", "META"])
    _fill(st, "FB", 0, 21, px=10.0)                    # the company under FB to day 20
    _fill(st, "META", 21, 40, px=10.0)                 # the company under META from day 21
    _fill(st, "FB", 34, 40, px=3.0)                    # 'FB' reused by another listing after the later map
    st, rep = D.stitch_renames(st, _maps(st, {"FB": ("CS", "X")}, {"META": ("CS", "X")}))
    assert rep["n_links"] == 1 and rep["own_row"] == 1 and rep["not_linked"]["overlap"] == 0
    co = D.row_of(st, "META", 30)
    assert co == D.row_of(st, "FB", 10)
    assert np.allclose(st.c[co, :34], 10.0) and np.allclose(st.c[co, 34:40], 10.0)
    reuse = D.row_of(st, "FB", 36)
    assert reuse is not None and reuse != co
    assert st.c[reuse, 36] == 3.0 and not np.isfinite(st.c[reuse, :34]).any()
    assert st.row_tickers[co] == ("FB", "META") and st.row_tickers[reuse] == ("FB",)
    assert st.tickers[co] == "META" and st.tickers[reuse] == "FB"
    assert st.c.shape[0] == len(st.tickers) == len(st.row_tickers) == 3


def test_NEG_old_string_trading_on_the_later_map_session_is_overlap():
    st = _store(["A", "B"])
    _fill(st, "A", 0, 21, px=10.0)
    _fill(st, "A", 30, 31, px=10.0)                    # A prints ON the later map's session
    _fill(st, "B", 21, 40, px=10.0)
    _, rep = D.stitch_renames(st, _maps(st, {"A": ("CS", "X")}, {"B": ("CS", "X")}, d2=30))
    assert rep["n_links"] == 0 and rep["not_linked"]["overlap"] == 1


def test_save_and_load_keep_the_new_row_and_the_splits(tmp_path):
    st = _store(["FB", "META"])
    _fill(st, "FB", 0, 21)
    _fill(st, "META", 21, 40)
    _fill(st, "FB", 34, 40, px=3.0)
    st, _ = D.stitch_renames(st, _maps(st, {"FB": ("CS", "X")}, {"META": ("CS", "X")}))
    st.splits = [_split("META", st, 25, 1, 2)]
    D.save_store(st, tmp_path / "bars.npz")
    st2 = D.load_store(tmp_path / "bars.npz")
    assert st2.splits == st.splits and st2.c.shape == st.c.shape
    assert D.row_of(st2, "FB", 36) == D.row_of(st, "FB", 36) and D.row_of(st2, "FB", 3) == D.row_of(st, "META", 30)


# ---------------------------------------------------------------------------
# split events / the as-printed close
# ---------------------------------------------------------------------------
def test_split_events_follow_the_stitched_row_and_raw_mult():
    st = _store(["A", "B"])
    _fill(st, "A", 0, 21)
    _fill(st, "B", 21, 40)
    st, _ = D.stitch_renames(st, _maps(st, {"A": ("CS", "X")}, {"B": ("CS", "X")}))
    ev = D.split_events(st, [_split("A", st, 10, 50, 1), _split("B", st, 30, 1, 2),
                             {"ticker": "NOPE", "execution_date": st.days[5], "split_from": 1.0, "split_to": 2.0}])
    r = D.row_of(st, "B", 30)
    assert sorted(ev[r]) == [(10, pytest.approx(1 / 50)), (30, 2.0)] and len(ev) == 1
    assert D.raw_close_mult(ev, r, 5) == pytest.approx(2 / 50)
    assert D.raw_close_mult(ev, r, 10) == pytest.approx(2.0)     # a split ON the session is already in it
    assert D.raw_close_mult(ev, r, 30) == 1.0 and D.raw_close_mult({}, r, 0) == 1.0


# ---------------------------------------------------------------------------
# rows: the floor, the tile map, the type-before-row order
# ---------------------------------------------------------------------------
N_DAYS, J, T = 420, 330, 360


def _rows_store(names, price=30.0):
    days = [d.date().isoformat() for d in pd.bdate_range("2021-01-04", periods=N_DAYS)]
    rng = np.random.default_rng(3)
    m = rng.normal(0.0003, 0.01, N_DAYS)
    st = D.empty_store(["SPY"] + list(names), days)
    st.c[0] = 400 * np.exp(np.cumsum(m))
    for i, _ in enumerate(names):
        st.c[i + 1] = price * np.exp(np.cumsum(m + rng.normal(0, 0.012, N_DAYS)))
    st.o[:], st.h[:], st.l[:] = st.c, st.c * 1.01, st.c * 0.99
    st.v[:] = 1e6
    return st


def _types(st, date=None, drop=()):
    t = {k: "CS" for k in st.tickers if k != "SPY" and k not in drop}
    t["SPY"] = "ETF"
    return {"date": date or st.days[0], "types": t, "figi": {}}


def _win(st, j=J, t=T, kind="selloff", map_date=None):
    return {"id": f"{kind}:{st.days[j]}", "kind": kind, "tier": "correction", "start": st.days[j],
            "end": st.days[t], "j": j, "t": t, "sessions": t - j, "spy_ret_pct": None,
            "spy_dd_pct": -10.0 if kind == "selloff" else None, "open": False, "confirmed_on": None,
            "c": None if kind == "selloff" else t, "year": int(st.days[j][:4]),
            "role": "oos" if kind == "selloff" else None, "first_after_low": None, "map_date": map_date}


def _build(st, windows, maps):
    return R.build(st, windows=windows, maps=maps, log=lambda *a: None,
                   mcap_fn=lambda syms, closes: {s: 1e9 for s in syms})


def test_floor_reads_the_close_as_it_printed_after_a_later_reverse_split():
    st = _rows_store(["CEI", "OK"], price=42.5)
    st.c[1] *= 42.5 / st.c[1, J - 1]                   # adjusted 42.50 on the last session before the start
    st.o[:], st.h[:], st.l[:] = st.c, st.c * 1.01, st.c * 0.99
    st.v[:] = 1e8
    w = _win(st, map_date=None)
    st.splits = [{"ticker": "CEI", "execution_date": st.days[J + 40], "split_from": 50.0, "split_to": 1.0}]
    rows = _build(st, [w], [_types(st)])
    names = set(rows["names"][w["id"]].index)
    assert "CEI" not in names and "OK" in names        # printed ~0.85: under MIN_PRICE
    assert rows["drops"][w["id"]]["floor_price"] == 1


def test_NEG_split_before_the_session_and_forward_split_keep_the_name():
    st = _rows_store(["EARLY", "FWD"], price=1.5)
    st.c[1] *= 30.0 / st.c[1, J - 1]                   # EARLY: adjusted 30 (printed 0.60 before its split)
    st.c[2] *= 1.5 / st.c[2, J - 1]                    # FWD: adjusted 1.50, printed 6.00 (4:1 later)
    st.o[:], st.h[:], st.l[:] = st.c, st.c * 1.01, st.c * 0.99
    st.v[:] = 1e8
    st.splits = [{"ticker": "EARLY", "execution_date": st.days[J - 50], "split_from": 50.0, "split_to": 1.0},
                 {"ticker": "FWD", "execution_date": st.days[J + 10], "split_from": 1.0, "split_to": 4.0}]
    w = _win(st)
    rows = _build(st, [w], [_types(st)])
    names = set(rows["names"][w["id"]].index)
    assert names == {"EARLY", "FWD"}                   # FWD adjusted ~1.5, printed ~6: above the floor
    st.splits = []
    rows = _build(st, [w], [_types(st)])
    assert set(rows["names"][w["id"]].index) == {"EARLY"}


def test_map_on_or_before_and_NEG_not_the_nearest_later_list():
    maps = [{"date": "2022-01-03"}, {"date": "2022-03-29"}, {"date": "2022-08-16"}]
    assert R.map_on_or_before(maps, "2022-08-01")["date"] == "2022-03-29"   # 'nearest' was 08-16
    assert R.map_on_or_before(maps, "2022-03-29")["date"] == "2022-03-29"
    assert R.map_on_or_before(maps, "2021-12-01")["date"] == "2022-01-03"   # before every map
    assert R.map_on_or_before(list(reversed(maps)), "2030-01-01")["date"] == "2022-08-16"


def test_tile_keeps_a_name_that_ended_inside_it():
    st = _rows_store(["GONE", "STAYS"])
    st.c[1, J + 10:] = np.nan                         # GONE stops trading inside the tile
    st.o[:], st.h[:], st.l[:] = st.c, st.c * 1.01, st.c * 0.99
    m_before = _types(st, date=st.days[J - 60])
    m_after = _types(st, date=st.days[T + 2], drop=("GONE",))   # nearer, but dated after the tile ended
    tile = _win(st, kind="placebo")
    rows = _build(st, [tile], [m_before, m_after])
    df = rows["names"][tile["id"]]
    assert "GONE" in df.index and bool(df.loc["GONE", "ended_in_window"])


def test_type_is_tested_before_the_row():
    st = _rows_store(["A"])
    m = _types(st)
    m["types"].update({"SOMEETF": "ETF", "SOMEWT": "WARRANT", "NOROW": "CS"})
    cand, drops = R.cohort_candidates(st, m, 5)
    assert list(cand.values()) == ["A"]
    assert drops["type"] == 3 and drops["no_bars"] == 1     # SPY + two never-stored non-CS; one CS with no row


def test_NEG_cs_with_no_row_is_still_no_bars():
    st = _rows_store(["A"])
    m = {"date": st.days[0], "types": {"A": "CS", "GHOST": "ADRC"}, "figi": {}}
    cand, drops = R.cohort_candidates(st, m, 5)
    assert drops == {"no_bars": 1, "same_company": 0, "type": 0, "bench": 0}


def test_scale_check_is_the_prices_engine():
    assert prices._is_scale_glitch(10.0, 2.0) and not prices._is_scale_glitch(10.0, 2.5)
