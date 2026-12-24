"""WP-2 market context (spec 2026-12-24 §2.3, §5 WP-2). RESEARCH ONLY — no Mongo, no network, no key.

Negatives required by the spec: a stock missing one of the two dates → null, never a shifted return; both legs show
identical dates; an unknown sector never becomes QQQ; an unadjusted 1:4 split → `split_suspect`; 7 peers →
`peers_thin`; the signal name is never its own peer; a stored value stamped after T is refused; adding later bars
changes nothing; before EQ lands `etf_basis` is only ever `sector`.
"""
from __future__ import annotations

import ast
import copy
import math
from datetime import date, timedelta
from pathlib import Path

import pytest

from research_context import constants as C
from research_context import market as M
from research_context import schema as S
from research_context import sessions as SS
from tests._research_ctx_fakes import daily_frame, et_dt, et_epoch, market_days, meta

D = date(2026, 12, 24)                         # a half day; daily fields must end 2026-12-23
END = date(2026, 12, 23)
T = et_dt(2026, 12, 24, 11, 5)
CACHED = et_epoch(2026, 12, 23, 20, 0)          # after 12-23's close + settle → `written_after_close`
DAYS = market_days(END, 300)


def _series(n, start, step, wob=0.0):
    return [start + i * step + wob * math.sin(i / 3.0) for i in range(n)]


def _frames(days=DAYS, cached=CACHED, **over):
    n = len(days)
    base = {
        "ABC": _series(n, 50.0, 0.05, 1.5),
        "SPY": _series(n, 400.0, 0.4, 3.0),
        "QQQ": _series(n, 300.0, 0.3, 4.0),
        "IWM": _series(n, 200.0, 0.1, 2.0),
        "XLK": _series(n, 150.0, 0.2, 1.0),
    }
    base.update(over)
    return {s: meta(daily_frame(days, c), cached) for s, c in base.items()}


def _companies(extra=None):
    out = {"ABC": {"symbol": "ABC", "sector": "Technology", "industry": "Software - Infrastructure",
                   "refreshed_at": "2026-12-20T00:00:00+00:00"}}
    out.update(extra or {})
    return out


def _close(frames, sym, d):
    f = frames[sym]["frame"]
    return float(f.loc[[ts for ts in f.index if ts.date() == d][0], "close"])


def _ret(frames, sym, a, e):
    return _close(frames, sym, e) / _close(frames, sym, a) - 1.0


def _read(frames=None, stores=None, sym="ABC", day=D, t=T):
    return M.read(sym, day, t, _frames() if frames is None else frames,
                  {"companies": _companies()} if stores is None else stores)


def _drop_day(frames, sym, d):
    f = frames[sym]["frame"]
    frames[sym] = meta(f[[ts.date() != d for ts in f.index]], frames[sym]["cached_at"])
    return frames


# ── shape ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_output_is_an_rc1_field_and_no_score():
    out = _read()
    assert out and all(S.is_field(v) for v in out.values())
    assert all(v["def"] == f"{k}@{C.RC_VERSION}" for k, v in out.items())
    S.check_row(out)
    names = set(out)
    for w in C.EXCESS_WINDOWS:
        for b in ("spy", "qqq", "iwm", "sector"):
            assert f"rs.excess_{w}.{b}" in names
    assert {"mkt.spy.trend", "mkt.qqq.trend", "mkt.iwm.trend", "rs.beta_60", "rs.weekly_1w", "sector.below_50",
            "sector.etf", "sector.etf_basis", "peers.group", "peers.n", "peers.dropped"} <= names


# ── excess return ─────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("w", C.EXCESS_WINDOWS)
def test_excess_hand_computed_and_both_legs_on_identical_dates(w):
    fr = _frames()
    out = _read(fr)
    anchor, end = SS.window(D, w)
    from catalysts.medical.reaction import add_market_days, prev_market_day
    assert end == prev_market_day(D) == END and anchor == add_market_days(END, -w)
    for b in ("SPY", "QQQ", "IWM"):
        f = out[f"rs.excess_{w}.{b.lower()}"]
        exp = (_ret(fr, "ABC", anchor, end) - _ret(fr, b, anchor, end)) * 100.0
        assert f["state"] == "ok" and f["value"] == pytest.approx(exp, abs=1e-9)
        inp = f["inputs"]
        assert inp["anchor"] == anchor.isoformat() and inp["end"] == end.isoformat()
        assert inp["stock"]["sym"] == "ABC" and inp["bench"]["sym"] == b
        assert inp["stock"]["anchor_close"] == _close(fr, "ABC", anchor)
        assert inp["bench"]["end_close"] == _close(fr, b, end)
        assert f["as_of"] == END.isoformat()
    sec = out[f"rs.excess_{w}.sector"]
    assert sec["state"] == "ok" and sec["inputs"]["bench"]["sym"] == "XLK"


def test_stock_missing_anchor_is_null_never_a_shifted_window():
    anchor, _ = SS.window(D, 5)
    fr = _drop_day(_frames(), "ABC", anchor)
    out = _read(fr)
    for b in ("spy", "qqq", "iwm", "sector"):
        f = out[f"rs.excess_5.{b}"]
        assert f["value"] is None and f["reason"] == "missing_anchor"
        assert f["inputs"]["anchor"] == anchor.isoformat()          # the same date, not the session before it
        assert f["inputs"]["stock"]["anchor_close"] is None
    assert out["rs.excess_20.spy"]["state"] == "ok"                  # the other window is untouched


def test_stock_missing_end_is_null():
    fr = _drop_day(_frames(), "ABC", END)
    f = _read(fr)["rs.excess_20.qqq"]
    assert f["value"] is None and f["reason"] == "missing_end"


def test_bench_missing_a_date_is_null_and_dates_stay_identical():
    anchor, _ = SS.window(D, 20)
    fr = _drop_day(_frames(), "IWM", anchor)
    out = _read(fr)
    f = out["rs.excess_20.iwm"]
    assert f["value"] is None and f["reason"] == "missing_anchor"
    assert f["inputs"]["stock"]["anchor_close"] is not None and f["inputs"]["bench"]["anchor_close"] is None
    assert out["rs.excess_20.spy"]["inputs"]["anchor"] == f["inputs"]["anchor"]


def test_missing_stock_frame_is_no_cached_frame():
    fr = _frames()
    del fr["ABC"]
    f = _read(fr)["rs.excess_5.spy"]
    assert f["value"] is None and f["reason"] == "no_cached_frame"


def test_bar_not_final_when_cached_before_the_settle():
    fr = _frames(cached=et_epoch(2026, 12, 23, 12, 28))
    out = _read(fr)
    assert out["rs.excess_5.spy"]["reason"] == "bar_not_final"
    assert out["mkt.spy.trend"]["reason"] == "bar_not_final"


def test_adding_later_bars_changes_nothing():
    base = _read(_frames())
    extra = [d for d in market_days(date(2026, 12, 31), 10) if d > END]   # bars dated D and after
    later = DAYS + extra
    assert extra and extra[0] == D
    n = len(later)
    fr = _frames(later, cached=et_epoch(2026, 12, 31, 20),
                 **{s: _series(300, *a) + [999.0 + i for i in range(n - 300)] for s, a in
                    {"ABC": (50.0, 0.05, 1.5), "SPY": (400.0, 0.4, 3.0), "QQQ": (300.0, 0.3, 4.0),
                     "IWM": (200.0, 0.1, 2.0), "XLK": (150.0, 0.2, 1.0)}.items()})
    after = _read(fr)
    for k, v in base.items():
        assert after[k]["value"] == v["value"], k
        assert after[k]["reason"] == v["reason"], k
    # the only difference is the stated basis: a bar under a later stored bar is not provable (spec §2.2 #4)
    assert after["rs.excess_5.spy"]["inputs"]["stock"]["closed_basis"] == C.CLOSED_BASIS_NOT_PROVABLE
    assert base["rs.excess_5.spy"]["inputs"]["stock"]["closed_basis"] == C.CLOSED_BASIS_AFTER_CLOSE


# ── split check ───────────────────────────────────────────────────────────────────────────────────────────────────
def _split_frames(adjusted: bool):
    """A 1:4 reverse split (split_from 4 → split_to 1) executing inside the 5-session window."""
    anchor, end = SS.window(D, 5)
    e = DAYS[DAYS.index(anchor) + 2]
    closes = [10.0 + 0.01 * i for i in range(len(DAYS))]
    if not adjusted:
        closes = [c * (4.0 if d >= e else 1.0) for c, d in zip(closes, DAYS)]
    return _frames(ABC=closes), {"ABC": [{"execution_date": e.isoformat(), "split_from": 4, "split_to": 1}]}


def test_unadjusted_1_for_4_split_is_split_suspect():
    fr, splits = _split_frames(adjusted=False)
    out = M.read("ABC", D, T, fr, {"companies": _companies(), "splits": {**splits, "SPY": [], "XLK": []}})
    f = out["rs.excess_5.spy"]
    assert f["value"] is None and f["reason"] == "split_suspect"
    assert f["inputs"]["stock"]["split"] == M.SPLIT_SUSPECT
    assert f["inputs"]["stock"]["split_events"][0]["jump"] == pytest.approx(4.0, rel=0.01)
    assert out["rs.excess_20.spy"]["reason"] == "split_suspect"
    assert out["rs.beta_60"]["reason"] == "split_suspect"


def test_adjusted_frame_with_a_listed_split_keeps_the_value():
    fr, splits = _split_frames(adjusted=True)
    f = M.read("ABC", D, T, fr, {"companies": _companies(), "splits": {**splits, "SPY": []}})["rs.excess_5.spy"]
    assert f["state"] == "ok" and f["inputs"]["stock"]["split"] == M.SPLIT_ADJUSTED
    assert f["inputs"]["bench"]["split"] == M.SPLIT_NONE


def test_unread_split_list_keeps_value_marked_unchecked():
    f = _read()["rs.excess_5.spy"]
    assert f["state"] == "ok"
    assert f["inputs"]["stock"]["split"] == M.SPLIT_UNCHECKED == "unchecked"
    assert f["inputs"]["bench"]["split"] == "unchecked"


def test_split_that_cannot_be_judged_is_suspect():
    anchor, end = SS.window(D, 5)
    e = DAYS[DAYS.index(anchor) + 2]
    fr = _frames()
    splits = {"ABC": [{"execution_date": e.isoformat(), "split_from": 1, "split_to": 1}]}   # expected == 1
    f = M.read("ABC", D, T, fr, {"companies": _companies(), "splits": splits})["rs.excess_5.spy"]
    assert f["reason"] == "split_suspect"


def test_ratio_matches_split_formula():
    assert M.ratio_matches_split(4.0, 4.0) is True
    assert M.ratio_matches_split(1.02, 4.0) is False
    assert M.ratio_matches_split(0.25, 0.25) is True
    for bad in ((None, 4.0), (0.0, 4.0), (-1.0, 4.0), (4.0, 1.0), (float("nan"), 4.0), (2.0, float("inf"))):
        assert M.ratio_matches_split(*bad) is None


# ── sector ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_unknown_sector_never_becomes_qqq():
    for companies in ({}, {"ABC": {"symbol": "ABC"}}, {"ABC": {"symbol": "ABC", "sector": "Not A GICS Sector"}}):
        out = _read(stores={"companies": companies})
        for w in C.EXCESS_WINDOWS:
            f = out[f"rs.excess_{w}.sector"]
            assert f["value"] is None and f["reason"] == "sector_unmapped"
            assert "bench" not in f["inputs"]                       # no leg was read at all, QQQ least of all
            assert "QQQ" not in repr(f["inputs"])
        assert out["sector.etf"]["reason"] == "sector_unmapped"
        assert out["sector.etf_basis"]["value"] is None
        assert out["sector.below_50"]["reason"] == "sector_unmapped"


def test_mapped_sector_with_no_etf_frame_is_etf_missing():
    fr = _frames()
    del fr["XLK"]
    out = _read(fr)
    assert out["rs.excess_5.sector"]["reason"] == "etf_missing"
    assert out["sector.below_50"]["reason"] == "etf_missing"
    assert out["sector.etf"]["value"] == "XLK"


def test_etf_basis_is_only_sector_before_eq_lands():
    comp = _companies({"ABC": {"symbol": "ABC", "sector": "Technology", "industry": "Semiconductors"}})
    out = M.read("ABC", D, T, _frames(), {"companies": comp})
    assert out["sector.etf"]["value"] == "XLK"                      # never SOXX before WP-4
    assert out["sector.etf_basis"]["value"] == M.ETF_BASIS_SECTOR == "sector"
    gold = M.read("ABC", D, T, _frames(), {"companies": {"ABC": {"sector": "Basic Materials", "industry": "Gold"}}})
    assert gold["sector.etf"]["value"] == "XLB" and gold["sector.etf_basis"]["value"] == "sector"
    assert "SOXX" not in repr(out) and "GDX" not in repr(gold)


def test_sector_labels_carry_today_as_of():
    out = _read()
    assert out["sector.sector"]["inputs"]["sector_label_as_of"] == C.AS_OF_TODAY
    assert out["peers.group"]["inputs"]["peer_list_as_of"] == C.AS_OF_TODAY


def test_sector_below_50_true_and_false():
    n = len(DAYS)
    falling = [200.0 - i * 0.3 for i in range(n)]
    rising = [100.0 + i * 0.3 for i in range(n)]
    assert M.read("ABC", D, T, _frames(XLK=falling), {"companies": _companies()})["sector.below_50"]["value"] is True
    f = M.read("ABC", D, T, _frames(XLK=rising), {"companies": _companies()})["sector.below_50"]
    assert f["value"] is False and f["inputs"]["etf"] == "XLK" and f["as_of"] == END.isoformat()


def test_sector_below_50_warmup_is_null():
    short = DAYS[-30:]
    fr = _frames()
    fr["XLK"] = meta(daily_frame(short, [100.0 + i for i in range(30)]), CACHED)
    f = M.read("ABC", D, T, fr, {"companies": _companies()})["sector.below_50"]
    assert f["value"] is None and f["reason"] == "ema_warmup"


# ── index trend ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_index_trend_values_and_distances():
    fr = _frames()
    f = _read(fr)["mkt.qqq.trend"]
    assert f["state"] == "ok" and f["kind"] == "derived" and f["value"]["date"] == END.isoformat()
    import pandas as pd
    from orderflow.signals import ema
    closes = pd.Series(list(fr["QQQ"]["frame"]["close"]), dtype=float)
    for span in C.MKT_TREND_EMAS:
        e = float(ema(closes, span).iloc[-1])
        assert f["value"][f"ema{span}"] == pytest.approx(e)
        assert f["value"][f"dist{span}_pct"] == pytest.approx((closes.iloc[-1] / e - 1) * 100)


def test_index_trend_warmup_and_stale_end():
    fr = _frames()
    fr["IWM"] = meta(daily_frame(DAYS[-30:]), CACHED)
    assert _read(fr)["mkt.iwm.trend"]["reason"] == "ema_warmup"
    fr2 = _frames(days=DAYS[:-1], cached=et_epoch(2026, 12, 22, 20))      # last bar 12-22, end is 12-23
    f = _read(fr2)["mkt.spy.trend"]
    assert f["value"] is None and f["reason"] == "missing_end"


# ── beta ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_beta_hand_computed_two_x_qqq():
    n = len(DAYS)
    q = [300.0]
    for i in range(1, n):
        q.append(q[-1] * (1 + 0.01 * math.sin(i)))
    s = [50.0]
    for i in range(1, n):
        s.append(s[-1] * (1 + 2 * (q[i] / q[i - 1] - 1)))
    f = _read(_frames(ABC=s, QQQ=q))["rs.beta_60"]
    assert f["value"] == pytest.approx(2.0, abs=1e-9)
    assert f["inputs"]["n_returns"] == C.BETA_SESSIONS and f["inputs"]["bench"] == "QQQ"


def test_beta_gap_and_zero_variance():
    anchor, end = SS.window(D, C.BETA_SESSIONS)
    mid = DAYS[DAYS.index(anchor) + 10]
    assert _read(_drop_day(_frames(), "QQQ", mid))["rs.beta_60"]["reason"] == "short_history"
    flat = _read(_frames(QQQ=[300.0] * len(DAYS)))["rs.beta_60"]
    assert flat["value"] is None and flat["reason"] == "zero_range"


# ── peers ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _peer_setup(n_peers, include_self=True, industry="Software - Infrastructure"):
    peers = [f"P{i:02d}" for i in range(n_peers)]
    comp = _companies({p: {"symbol": p, "sector": "Technology", "industry": industry} for p in peers})
    comp["OTHER"] = {"symbol": "OTHER", "sector": "Technology", "industry": "Semiconductors"}
    over = {p: _series(len(DAYS), 20.0 + i, 0.02 * (1 if i % 2 else -1), 0.5) for i, p in enumerate(peers)}
    over["OTHER"] = _series(len(DAYS), 30.0, 0.1)
    fr = _frames(**over)
    pool = {"symbols": peers + ["OTHER"] + (["ABC", "abc"] if include_self else []), "source": "test",
            "as_of": "2026-12-23"}
    return fr, {"companies": comp, "peer_pool": pool}, peers


def test_seven_peers_is_peers_thin():
    fr, stores, _ = _peer_setup(int(C.PEERS_MIN) - 1)
    out = M.read("ABC", D, T, fr, stores)
    assert out["peers.n"]["value"] == int(C.PEERS_MIN) - 1 == 7
    for w in C.EXCESS_WINDOWS:
        assert out[f"peers.median_{w}"]["reason"] == "peers_thin"
        assert out[f"peers.share_up_{w}"]["reason"] == "peers_thin"


def test_eight_peers_hand_computed_and_signal_never_its_own_peer():
    fr, stores, peers = _peer_setup(int(C.PEERS_MIN))
    out = M.read("ABC", D, T, fr, stores)
    assert "ABC" not in out["peers.n"]["inputs"]["members"] and "OTHER" not in out["peers.n"]["inputs"]["members"]
    assert out["peers.group"]["value"] == {"basis": "industry", "label": "Software - Infrastructure"}
    import statistics
    for w in C.EXCESS_WINDOWS:
        a, e = SS.window(D, w)
        rets = [_ret(fr, p, a, e) * 100 for p in peers]
        assert out[f"peers.median_{w}"]["value"] == pytest.approx(statistics.median(rets))
        assert out[f"peers.share_up_{w}"]["value"] == pytest.approx(sum(r > 0 for r in rets) / len(rets))


def test_peer_without_a_frame_is_dropped_and_counted():
    fr, stores, peers = _peer_setup(int(C.PEERS_MIN))
    del fr[peers[0]]
    out = M.read("ABC", D, T, fr, stores)
    assert out["peers.dropped"]["value"] == {str(w): 1 for w in C.EXCESS_WINDOWS}
    assert out["peers.dropped"]["inputs"]["by_reason"]["5"] == {"no_cached_frame": 1}
    assert out["peers.median_5"]["reason"] == "peers_thin"


def test_peers_fall_back_to_sector_only_when_industry_unknown():
    fr, stores, _ = _peer_setup(int(C.PEERS_MIN))
    stores["companies"]["ABC"] = {"symbol": "ABC", "sector": "Technology"}
    out = M.read("ABC", D, T, fr, stores)
    assert out["peers.group"]["value"] == {"basis": "sector", "label": "Technology"}
    assert out["peers.n"]["value"] == int(C.PEERS_MIN) + 1                 # OTHER joins on the sector basis


def test_peers_not_covered_and_unmapped():
    out = _read()                                                   # no peer pool handed in
    assert out["peers.median_20"]["reason"] == "not_covered"
    fr, stores, _ = _peer_setup(10)
    stores["companies"]["ABC"] = {"symbol": "ABC"}
    assert M.read("ABC", D, T, fr, stores)["peers.n"]["reason"] == "sector_unmapped"


# ── stored values: as-of ≤ T ──────────────────────────────────────────────────────────────────────────────────────
def _stored_stores():
    before = int(et_epoch(2026, 12, 24, 4, 0))
    after = int(et_epoch(2026, 12, 24, 11, 30))
    scan_runs = [{"generated_at": before, "market_context": {"label": "mixed", "safe_to_long": True,
                                                             "spy": {"pass_all": True}}},
                 {"generated_at": after, "market_context": {"label": "caution", "safe_to_long": False}}]
    snaps = ([{"generated_at": before, "symbol": f"S{i}", "trend": {"price": 10.0, "ma200": 9.0 if i < 3 else 11.0}}
              for i in range(4)]
             + [{"generated_at": after, "symbol": f"S{i}", "trend": {"price": 10.0, "ma200": 9.0}} for i in range(4)])
    rot = [{"as_of": "2026-12-23", "benchmark": "RSP", "rank_key": "rel_5d",
            "grains": {"sectors": [{"group": "Energy", "rank": 1, "rel_1d": 0.1, "rel_5d": 1.2, "rel_21d": 3.0,
                                    "n": 30, "failure_rate": 0.5, "ft_rate": 0.4}]},
            "breakout_breadth": {"failure_rate": 0.5, "ft_rate": 0.4}},
           {"as_of": "2026-12-24", "grains": {"sectors": [{"group": "Utilities", "rank": 1}]}}]
    return {"companies": _companies(), "scan_runs": scan_runs, "candidate_snapshots": snaps, "rotation_history": rot}


def test_stored_values_use_only_stamps_known_by_T():
    out = _read(stores=_stored_stores())
    r = out["mkt.regime"]
    assert r["value"] == {"label": "mixed", "safe_to_long": True}   # the 11:30 run is after T = 11:05
    b = out["mkt.breadth_above_200"]
    assert b["value"] == {"pct_above_200ma": 75.0, "above": 3, "total": 4} and b["inputs"]["rows"] == 4
    rot = out["mkt.breadth_rotation"]
    assert rot["as_of"] == "2026-12-23" and rot["value"][0]["group"] == "Energy"   # the D row is not known on D


def test_stored_value_stamped_after_T_is_stale():
    st = _stored_stores()
    st["scan_runs"] = st["scan_runs"][1:]
    st["candidate_snapshots"] = st["candidate_snapshots"][4:]
    st["rotation_history"] = st["rotation_history"][1:]
    out = _read(stores=st)
    for k in ("mkt.regime", "mkt.breadth_above_200", "mkt.breadth_rotation"):
        assert out[k]["value"] is None and out[k]["reason"] == "stale", k


def test_stored_values_absent_are_not_covered():
    out = _read()
    for k in ("mkt.regime", "mkt.breadth_above_200", "mkt.breadth_rotation"):
        assert out[k]["reason"] == "not_covered", k


def test_later_filled_breadth_rates_never_ride_in():
    out = _read(stores=_stored_stores())
    for banned in M.BANNED_INPUT_KEYS:
        assert banned not in repr(out)


def test_no_score_key_is_ever_copied():
    st = _stored_stores()
    st["scan_runs"][0]["market_context"]["score"] = 77
    out = _read(stores=st)
    assert "score" not in out["mkt.regime"]["value"]


# ── refusals, purity, read-only ───────────────────────────────────────────────────────────────────────────────────
def test_weekly_is_engine_not_landed():
    f = _read()["rs.weekly_1w"]
    assert f["value"] is None and f["reason"] == "engine_not_landed"


@pytest.mark.parametrize("sym,day,t", [
    ("", D, T),
    ("ABC", date(2026, 12, 25), et_dt(2026, 12, 25, 11)),       # Christmas: not a session
    ("ABC", date(2024, 12, 24), et_dt(2024, 12, 24, 11)),       # outside the calendar tables
    ("ABC", D, et_dt(2026, 12, 23, 15)),                        # T not on D
    ("ABC", D, "not a time"),
    ("ABC", D, "2026-12-24"),                                   # a day, not a moment
])
def test_bad_inputs_raise(sym, day, t):
    with pytest.raises((ValueError, SS.CalendarError)):
        M.read(sym, day, t, _frames(), {"companies": _companies()})


def test_inputs_are_not_mutated():
    fr, stores, _ = _peer_setup(9)
    stores.update({k: v for k, v in _stored_stores().items() if k != "companies"})
    snap_f = {k: (v["frame"].copy(), v["cached_at"]) for k, v in fr.items()}
    snap_s = copy.deepcopy(stores)
    M.read("ABC", D, T, fr, stores)
    assert stores == snap_s
    for k, (f, c) in snap_f.items():
        assert fr[k]["frame"].equals(f) and fr[k]["cached_at"] == c


def test_module_never_fetches_or_writes():
    src = Path(M.__file__).read_text()
    tree = ast.parse(src)
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    for banned in ("pymongo", "requests", "httpx", "urllib", "socket", "sepa.prices", "massive_keys",
                   "orderflow.massive_pages", "outcomes", "research_context.outcomes"):
        assert banned not in mods, banned
    idents = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
        {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    for call in ("load_prices", "insert_one", "insert_many", "update_one", "update_many", "replace_one",
                 "delete_one", "delete_many", "bulk_write", "create_index", "get_many_cached", "cached_frame_meta",
                 "fetch_windowed", "fetch_nbbo", "drop_attribution", "_mongo_get", "_get_db"):
        assert call not in idents, call
    assert not any("fetch" in i.lower() for i in idents)


def test_non_finite_closes_never_reach_a_value():
    fr = _frames()
    f = fr["ABC"]["frame"].copy()
    anchor, _ = SS.window(D, 5)
    f.loc[[ts for ts in f.index if ts.date() == anchor][0], "close"] = float("nan")
    fr["ABC"] = meta(f, CACHED)
    out = _read(fr)
    assert out["rs.excess_5.spy"]["reason"] == "missing_anchor"


# ── parity once entry-quality lands ───────────────────────────────────────────────────────────────────────────────
def test_parity_with_eq_relative_once_landed():
    weekly = pytest.importorskip("chart_maps.luk.weekly")
    if not hasattr(weekly, "relative"):
        pytest.skip("entry-quality weekly.relative not landed")
    fr = _frames()
    out = _read(fr)
    need = max(C.EXCESS_WINDOWS) + 1

    def basis(sym):
        f = fr[sym]["frame"].iloc[-need:]
        return {"daily": [[ts.date().isoformat(), float(c)] for ts, c in zip(f.index, f["close"])], "weeks": []}
    rows = weekly.relative(basis("ABC"), basis("XLK"), basis("QQQ"), windows=C.EXCESS_WINDOWS)
    for row, w in zip(rows, C.EXCESS_WINDOWS):
        f = out[f"rs.excess_{w}.sector"]
        assert row["anchor"] == f["inputs"]["anchor"] and row["end"] == f["inputs"]["end"]
        assert row["stock_vs_sector"] == pytest.approx(f["value"], abs=0.01)
