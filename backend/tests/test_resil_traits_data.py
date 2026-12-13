"""resil_traits_data (design 3.0-3.2): constants by name, bars, legs, tiles,
renames, split check. No network, no Mongo."""
from __future__ import annotations

import ast
import gzip
import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from scripts import resil_traits_data as D
from scripts import resiliency_study as RS

BACKEND = Path(__file__).resolve().parents[1]
ET = D.ET

# The 500 SPY closes of the cache probe (design 1.2), 2024-12-09 .. 2026-12-07.
_PROBE = Path(__file__).resolve().parent / "fixtures" / "resil_traits_spy_probe.json"


def _probe():
    p = json.loads(_PROBE.read_text())
    return [a for a, _ in p], [b for _, b in p]


# ---------------------------------------------------------------------------
# constants
# ---------------------------------------------------------------------------
def test_constants_are_their_sources():
    from chart_maps import drop10_tab as D10, high_beta_tab as HB, resiliency_tab as RES
    from chart_maps.gajjala import constants as GC
    from rotation import tracker as RT
    from scripts import high_beta_study as HBS
    from scripts.explosive_study import MIN_BUCKET_N
    from sepa import beta as BETA
    from setups import episodic_pivot as EP
    from short_interest import ssr_corp as SC
    from supply_demand import hot_pullback as HP
    from trading import safety_floor as SF
    assert D.BENCH is RES.BENCH and D.QQQ is HB.QQQ_ETF
    assert D.BETA_N == BETA.BETA_LOOKBACK and D.SIGMA_N == RES.VOL_AVG_BARS
    assert D.FEATURE_END_OFFSET == HBS.FEATURE_END_OFFSET
    assert D.RET_3M == RT.WINDOW_MED and D.RET_6M == 2 * RT.WINDOW_MED and D.RET_12M == BETA.BETA_LOOKBACK
    assert D.H_FWD == (2 * RT.WINDOW_FAST, RT.WINDOW_SHORT, 8 * RT.WINDOW_FAST, RT.WINDOW_MED)
    assert D.H_PRIMARY == RT.WINDOW_SHORT
    assert D.MIN_PRICE == SF.MIN_SHARE_PRICE and D.MIN_DVOL == HP.MIN_DOLLAR_VOL_USD
    assert D.TYPES_OK is GC.SCAN_INSTRUMENT_TYPES
    assert D.PRECRASH_DROP_PCT == D10.THRESHOLD_PCT and D.PRECRASH_LOOKBACK == RT.WINDOW_SHORT
    assert D.PIN_MIN_SESSIONS == RT.WINDOW_FAST
    assert D.JUMP_SENS == {"episodic_pivot_gap": EP._MIN_GAP_PCT, "drop10": D10.THRESHOLD_PCT,
                           "gg_scanner": GC.SCAN_MIN_CHANGE_PCT}
    assert (D.DRAWS, D.CI_PCT, D.BLOCK) == (RS.DRAWS_DEFAULT, RS.CI_PCT, HBS.BLOCK_LEN)
    assert (D.BETA_BINS, D.SIGMA_BINS, D.MIN_SESSIONS) == (RS.BETA_BINS, RS.SIGMA_BINS, MIN_BUCKET_N)
    assert D.SPLITS_URL == SC.BASE_URL + SC.SPLITS_PATH
    assert D.SPLITS_PAGE_LIMIT == SC.CA_PAGE_LIMIT and D.SPLITS_MAX_PAGES == GC.TYPES_MAX_PAGES
    assert D.CACHE_TOL_PCT == D10.PREV_CLOSE_TOL_PCT


def test_window_literals_are_pinned():
    assert D.H_FWD == (10, 21, 40, 63)
    assert D.RET_6M == 126
    assert (D.RET_3M, D.RET_12M) == (63, 252)


_ALLOWED_TYPED = {"TIERS", "BOOK_DD_MULTS", "BOOK_NEAR_HIGH_PCT", "BOOK_OFF_RADAR_PCT", "TERCILES", "RS_GATE",
                  "SEED", "SIM_WORLD", "SIM_SEEDS", "SEC_LAG_Q", "SEC_LAG_FY"}
_MODULES = ("resil_traits_data.py", "resil_traits_rows.py", "resil_traits_stats.py", "resil_traits_study.py",
            "resil_traits_fund.py")


def _has_number(node) -> bool:
    return any(isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)
               for n in ast.walk(node))


def _pure_literal(node) -> bool:
    return all(isinstance(n, (ast.Constant, ast.Tuple, ast.List, ast.Dict, ast.Set, ast.Load, ast.UnaryOp, ast.USub))
               for n in ast.walk(node))


def test_no_other_typed_number():
    for name in _MODULES:
        p = BACKEND / "scripts" / name
        if not p.exists():
            continue
        for node in ast.parse(p.read_text()).body:
            if not isinstance(node, ast.Assign):
                continue
            for tg in node.targets:
                if isinstance(tg, ast.Name) and tg.id.isupper() and _pure_literal(node.value) \
                        and _has_number(node.value):
                    assert tg.id in _ALLOWED_TYPED, f"{name}: {tg.id}"


def test_typed_values_are_the_design_table():
    assert D.TIERS == {"pullback": 5.0, "correction": 10.0, "bear": 20.0} and D.PRIMARY_TIER == "correction"
    assert D.BOOK_DD_MULTS == (2.0, 2.5, 3.0) and D.BOOK_NEAR_HIGH_PCT == 15.0 and D.BOOK_OFF_RADAR_PCT == 60.0
    assert (D.TERCILES, D.RS_GATE, D.FETCH_FROM, D.SEED) == (3, 70, "2020-12-01", 20261207)


def test_grouped_url_is_the_gajjala_study_one():
    src = (BACKEND / "scripts" / "gajjala_study.py").read_text()
    m = re.search(r'^GROUPED_URL = "([^"]+)"', src, re.M)
    assert m and m.group(1) == D.GROUPED_URL


def test_block_writes_records_and_stores_nothing(monkeypatch):
    from pymongo.collection import Collection
    for meth in RS.WRITE_METHODS:
        if hasattr(Collection, meth):
            monkeypatch.setattr(Collection, meth, getattr(Collection, meth))
    RS.block_writes()

    class Fake:
        name = "price_cache"
    before = len(RS.ATTEMPTED)
    assert Collection.insert_one(Fake(), {"x": 1}) is None
    assert RS.ATTEMPTED[before:] == ["price_cache.insert_one"]


# ---------------------------------------------------------------------------
# legs and tiles
# ---------------------------------------------------------------------------
def test_legs_on_the_probe_series():
    days, cl = _probe()
    l5 = D.selloff_legs(days, cl, 5.0)
    assert [(g["peak"], g["trough"]) for g in l5] == [
        ("2025-02-19", "2025-04-08"), ("2025-04-09", "2025-04-21"), ("2025-10-29", "2025-11-20"),
        ("2026-01-27", "2026-03-30"), ("2026-10-06", "2026-11-20")]
    assert l5[-1]["confirmed_on"] == "2026-11-27" and not l5[-1]["open"]
    l10 = D.selloff_legs(days, cl, 10.0)
    assert [(g["peak"], g["trough"]) for g in l10] == [("2025-02-19", "2025-04-08"), ("2026-10-06", "2026-11-20")]
    assert l10[-1]["open"] and l10[-1]["confirmed_on"] is None and l10[-1]["c"] is None
    assert l10[-1]["spy_dd_pct"] == -11.46 and l10[-1]["sessions"] == 33
    assert l10[0]["dropped"] == "no_history" and "dropped" not in l10[-1]


def test_tiles_are_exact_and_outside_the_lowest_legs():
    days, cl = _probe()
    low = D.selloff_legs(days, cl, 5.0)
    tiles, counts = D.placebo_tiles(days, cl, low, 33)
    assert tiles and counts["kept"] == len(tiles)
    mask = D.in_leg_mask(days, low)
    for t in tiles:
        assert t["t"] - t["j"] == 33
        assert not mask[t["j"]:t["t"] + 1].any()
        assert cl[t["t"]] >= cl[t["j"]]
        assert t["j"] >= D.BETA_N + 1 + D.FEATURE_END_OFFSET
    assert tiles[0]["first_after_low"] is True


def _series(vals):
    days = [f"2000-01-{i:04d}" for i in range(len(vals))]
    return days, list(map(float, vals))


def test_NEG_a_9_99_dip_is_no_leg_and_10_00_is():
    up = [100.0] * 300
    d1, c1 = _series(up + [100, 95, 90.01, 95, 101])
    assert D.selloff_legs(d1, c1, 10.0) == []
    d2, c2 = _series(up + [100, 95, 90.0, 95, 101])
    legs = D.selloff_legs(d2, c2, 10.0)
    assert len(legs) == 1 and legs[0]["spy_dd_pct"] == -10.0


def test_NEG_rising_series_gives_no_leg():
    d, c = _series(np.linspace(100, 200, 400))
    assert D.selloff_legs(d, c, 5.0) == []


def test_NEG_short_run_gives_no_tile_and_spy_down_tile_is_counted():
    d, c = _series(list(np.linspace(100, 110, 300)) + [110 - 0.01 * i for i in range(40)])
    tiles, counts = D.placebo_tiles(d, c, [], 500)
    assert tiles == [] and counts["kept"] == 0
    tiles, counts = D.placebo_tiles(d, c, [], 20)
    assert counts["spy_down"] >= 1
    assert all(c[t["t"]] >= c[t["j"]] for t in tiles)


# ---------------------------------------------------------------------------
# anchors, masks, years
# ---------------------------------------------------------------------------
def test_forward_anchors_stop_at_the_next_anchor():
    a = D.forward_anchors([{"id": "L1", "c": 300}, {"id": "L2", "c": 315}], 21, 1000)
    assert a[0]["n"] == 15 and a[0]["cut"] == 6
    assert a[1]["n"] == 21


def test_forward_anchors_thin_tiles_and_never_share_a_session():
    a = D.forward_anchors([{"id": "T1", "c": 300}, {"id": "T2", "c": 305}, {"id": "T3", "c": 330}], 21, 1000,
                          thin=True)
    assert [x["window_id"] for x in a] == ["T1", "T3"]
    s = [set(range(x["c"] + 1, x["stop"] + 1)) for x in a]
    assert not (s[0] & s[1])


def test_NEG_open_leg_has_no_anchor():
    assert D.forward_anchors([{"id": "open", "c": None}], 21, 1000) == []


def test_in_leg_mask_and_years():
    legs = [{"j": 10, "t": 15, "year": 2022, "sessions": 5}]
    m = D.in_leg_mask(30, legs)
    assert list(np.where(m)[0]) == [11, 12, 13, 14, 15]
    tiles = [{"year": 2023, "sessions": 5}, {"year": 2022, "sessions": 5}]
    y = D.windows_by_year(legs, tiles)
    assert y[2022] == {"legs": 1, "leg_sessions": 5, "tiles": 1, "tile_sessions": 5}
    assert sum(v["tiles"] for v in y.values()) == 2


# ---------------------------------------------------------------------------
# http readers (fake http)
# ---------------------------------------------------------------------------
class Resp:
    def __init__(self, status, body=None):
        self.status_code = status
        self._b = body or {}

    def json(self):
        return self._b


class Http:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {})))
        p = self.pages.pop(0)
        if isinstance(p, Exception):
            raise p
        return p


def test_grouped_parse_keeps_good_and_NEG_drops_bad_bars():
    body = {"results": [{"T": "GOOD", "o": 1, "h": 2, "l": 1, "c": 1.5, "v": 10},
                        {"T": "ZV", "o": 1, "h": 2, "l": 1, "c": 1.5, "v": 0},
                        {"T": "ZC", "o": 1, "h": 2, "l": 1, "c": 0, "v": 10},
                        {"T": "NAN", "o": 1, "h": float("nan"), "l": 1, "c": 1.5, "v": 10}]}
    assert D.parse_grouped(body) == {"GOOD": (1.0, 2.0, 1.0, 1.5, 10.0)}


def test_NEG_http_500_returns_none_and_writes_no_file(tmp_path, monkeypatch):
    monkeypatch.setattr(D.time, "sleep", lambda s: None)
    http = Http([Resp(500)] * 5)
    c = D.Cache(tmp_path, http=http, key="K")
    assert c.grouped("2022-01-03") is None
    assert not list((tmp_path / "cache" / "grouped").glob("*"))
    assert c.stats["grouped_fail"] == 1


def test_grouped_cache_is_written_once_then_offline(tmp_path):
    http = Http([Resp(200, {"results": [{"T": "A", "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]})])
    c = D.Cache(tmp_path, http=http, key="K")
    assert c.grouped("2022-01-03") == {"A": (1.0, 1.0, 1.0, 1.0, 1.0)}
    c2 = D.Cache(tmp_path, offline=True)
    assert c2.grouped("2022-01-03") == {"A": (1.0, 1.0, 1.0, 1.0, 1.0)}
    assert c2.grouped("2022-01-04") is None
    assert http.calls[0][1]["adjusted"] == "true"


def test_NEG_exception_with_api_key_is_scrubbed():
    http = Http([RuntimeError("boom https://x?apiKey=SECRET123 failed")])
    status, body, err = D._get("https://x", {"apiKey": "SECRET123"}, http=http)
    assert body is None and "SECRET123" not in err and "<redacted>" in err


def test_type_twin_equals_the_house_reader_and_carries_figi():
    from chart_maps.gajjala import scanner
    from sepa import symbols
    pages = lambda: [Resp(200, {"results": [{"ticker": "BRK.B", "type": "CS", "share_class_figi": "F1"},  # noqa: E731
                                            {"ticker": "SPY", "type": "ETF"}],
                                "next_url": "https://next"}),
                     Resp(200, {"results": [{"ticker": "AAPL", "type": "CS", "share_class_figi": "F2"}]})]
    h1, h2 = Http(pages()), Http(pages())
    t_house, comp_h, calls_h = scanner.fetch_type_map(http=h1, key="K")
    t, f, comp, calls = D.fetch_type_map_asof(None, http=h2, key="K")
    assert {symbols.for_yahoo(k): v for k, v in t.items()} == t_house
    assert (comp, calls) == (comp_h, calls_h) and h1.calls == h2.calls
    assert f == {"BRK.B": "F1", "SPY": None, "AAPL": "F2"}
    h3 = Http(pages())
    D.fetch_type_map_asof("2022-01-03", http=h3, key="K")
    assert h3.calls[0][1]["date"] == "2022-01-03" and "date" not in h3.calls[1][1]


def test_NEG_cut_type_map_is_reported_and_not_cached(tmp_path):
    http = Http([Resp(200, {"results": [{"ticker": "A", "type": "CS"}], "next_url": "n"}), Resp(503)])
    c = D.Cache(tmp_path, http=http, key="K")
    t, f, complete, calls = c.types("2022-01-03")
    assert complete is False and t == {"A": "CS"}
    assert not (tmp_path / "cache" / "types" / "2022-01-03.json").exists()


def test_fetch_splits_range_follows_next_url_and_key_is_a_param():
    http = Http([Resp(200, {"results": [{"ticker": "x", "execution_date": "2022-07-18", "split_from": 1,
                                         "split_to": 20},
                                        {"ticker": "y", "execution_date": "2022-07-18", "split_from": 1,
                                         "split_to": 1}], "next_url": "https://n2"}),
                 Resp(200, {"results": []})])
    rows, complete, calls = D.fetch_splits_range("2022-01-01", "2022-12-31", http=http, key="K")
    assert complete and calls == 2 and rows == [{"ticker": "X", "execution_date": "2022-07-18",
                                                 "split_from": 1.0, "split_to": 20.0}]
    assert http.calls[1][0] == "https://n2" and http.calls[1][1] == {"apiKey": "K"}
    assert all("K" not in u for u, _ in http.calls)


# ---------------------------------------------------------------------------
# the store, renames, validation
# ---------------------------------------------------------------------------
def _store(tickers, n=40):
    days = [f"2022-{1 + i // 28:02d}-{1 + i % 28:02d}" for i in range(n)]
    return D.empty_store(tickers, days)


def _fill(st, t, a, b, px=10.0):
    r = st.rows_for[t][0][2]
    for arr in (st.o, st.h, st.l, st.c):
        arr[r, a:b] = px
    st.v[r, a:b] = 1000
    return r


def _maps(st, m1, m2, d1=5, d2=30):
    return [{"date": st.days[d1], "types": {k: v[0] for k, v in m1.items()}, "figi": {k: v[1] for k, v in m1.items()}},
            {"date": st.days[d2], "types": {k: v[0] for k, v in m2.items()}, "figi": {k: v[1] for k, v in m2.items()}}]


def test_stitch_fb_meta():
    st = _store(["FB", "META"])
    _fill(st, "FB", 0, 21)                      # FB to day e = 20
    _fill(st, "META", 0, 5, px=15.0)            # the META ETF, early
    _fill(st, "META", 21, 40)                   # META the company from e + 1
    st, rep = D.stitch_renames(st, _maps(st, {"FB": ("CS", "X"), "META": ("ETF", "E")}, {"META": ("CS", "X")}))
    assert rep["n_links"] == 1
    r = D.row_of(st, "FB", 15)
    assert r == D.row_of(st, "META", 25)
    assert np.isfinite(st.c[r, 0:40]).all()
    assert not np.any(st.c[r, 0:5] == 15.0)
    etf_row = D.row_of(st, "META", 2)
    assert etf_row != r and st.c[etf_row, 2] == 15.0
    assert D.row_of(st, "FB", 25) is None


def test_NEG_stitch_gap_scale_no_figi_overlap():
    st = _store(["A", "B"])
    _fill(st, "A", 0, 21)
    _fill(st, "B", 24, 40)
    _, rep = D.stitch_renames(st, _maps(st, {"A": ("CS", "X")}, {"B": ("CS", "X")}))
    assert rep["n_links"] == 0 and rep["not_linked"]["gap"] == 1
    st = _store(["A", "B"])
    _fill(st, "A", 0, 21)
    _fill(st, "B", 21, 40, px=100.0)
    _, rep = D.stitch_renames(st, _maps(st, {"A": ("CS", "X")}, {"B": ("CS", "X")}))
    assert rep["n_links"] == 0 and rep["not_linked"]["scale"] == 1
    st = _store(["A", "B"])
    _fill(st, "A", 0, 21)
    _fill(st, "B", 21, 40)
    _, rep = D.stitch_renames(st, _maps(st, {"A": ("CS", None)}, {"B": ("CS", None)}))
    assert rep["n_links"] == 0 and rep["not_linked"]["no_figi"] >= 1
    st = _store(["A", "B"])
    _fill(st, "A", 0, 21)
    _fill(st, "B", 15, 40)
    _, rep = D.stitch_renames(st, _maps(st, {"A": ("CS", "X")}, {"B": ("CS", "X")}))
    assert rep["n_links"] == 0 and rep["not_linked"]["overlap"] == 1


def test_NEG_recycled_string_keeps_its_earlier_company():
    st = _store(["OLD", "NEW"])
    _fill(st, "NEW", 0, 8, px=3.0)              # an earlier company under the string NEW
    _fill(st, "OLD", 0, 21)
    _fill(st, "NEW", 21, 40)
    st, rep = D.stitch_renames(st, _maps(st, {"OLD": ("CS", "X")}, {"NEW": ("CS", "X")}, d1=10))
    assert rep["n_links"] == 1
    early = D.row_of(st, "NEW", 3)
    assert st.c[early, 3] == 3.0 and early != D.row_of(st, "NEW", 30)


def test_save_and_load_store(tmp_path):
    st = _store(["A"])
    _fill(st, "A", 0, 10)
    D.save_store(st, tmp_path / "bars.npz")
    st2 = D.load_store(tmp_path / "bars.npz")
    assert st2.days == st.days and np.array_equal(np.isfinite(st2.c), np.isfinite(st.c))
    assert D.row_of(st2, "A", 3) == 0


def test_NEG_scale_mismatch_against_the_cache_fails_the_gate():
    import pandas as pd
    st = _store(["SPY"], n=10)
    _fill(st, "SPY", 0, 10, px=20.0)
    fr = pd.DataFrame({"close": [10.0] * 10}, index=pd.to_datetime(st.days))
    v = D.validate_against_cache(st, {"SPY": fr}, st.days[-1])
    assert v["gate_ok"] is False and v["disagree"][0]["sym"] == "SPY"
    fr2 = pd.DataFrame({"close": [20.0] * 10}, index=pd.to_datetime(st.days))
    assert D.validate_against_cache(st, {"SPY": fr2}, st.days[-1])["gate_ok"] is True


def _split_store(adjusted: bool, ratio=20.0):
    st = _store(["X"], n=80)
    r = st.rows_for["X"][0][2]
    rng = np.random.default_rng(1)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.03, 80)))
    if not adjusted:
        c[60:] = c[60:] / ratio
    st.c[r] = c
    return st, st.days[60]


def test_validate_splits_adjusted_ok_and_NEG_unadjusted_flagged():
    st, d = _split_store(True)
    v = D.validate_splits(st, [{"ticker": "X", "execution_date": d, "split_from": 1, "split_to": 20}])
    assert v["checked"] == 1 and v["flagged"] == 0 and v["gate_ok"]
    st, d = _split_store(False)
    v = D.validate_splits(st, [{"ticker": "X", "execution_date": d, "split_from": 1, "split_to": 20}])
    assert v["flagged"] == 1 and v["flagged_list"] == [{"ticker": "X", "execution_date": d}]
    assert v["gate_ok"] is False


def test_NEG_small_split_is_too_small_and_cut_table_fails():
    st, d = _split_store(True)
    v = D.validate_splits(st, [{"ticker": "X", "execution_date": d, "split_from": 20, "split_to": 21}])
    assert v["too_small_to_tell"] == 1 and v["flagged"] == 0
    v = D.validate_splits(st, [], complete=False)
    assert v["gate_ok"] is False


def test_NEG_analyse_refuses_incomplete_bars():
    with pytest.raises(D.GateError):
        D.check_complete({"complete": False, "cache_validation": {"gate_ok": True},
                          "split_validation": {"gate_ok": True}})
    with pytest.raises(D.GateError):
        D.check_complete({"complete": True, "cache_validation": {"gate_ok": False},
                          "split_validation": {"gate_ok": True}})
    D.check_complete({"complete": True, "cache_validation": {"gate_ok": True}, "split_validation": {"gate_ok": True}})


def test_NEG_refuse_inside_the_session():
    ten = datetime(2026, 12, 8, 10, 0, tzinfo=ET)
    assert D.refuse_now(ten) is True and D.refuse_now(ten, force=True) is False
    assert D.refuse_now(datetime(2026, 12, 7, 21, 0, tzinfo=ET)) is False
