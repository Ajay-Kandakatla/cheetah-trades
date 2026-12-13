"""🇸🇪 Qullamaggie study (2026-12-13, WP-5) — Y1-Y15 on synthetic data. Hermetic: no network, no Mongo, no clock.

The synthetic world (`make_world`) is a resil `Store` with fillers, three names that build his breakout setup, one
>= 10% gapper, a reverse-split name and QQQ / SPY; `synthetic_minutes` makes 1-minute days from each daily bar. The
same builders drive the scratch smoke run (all seven stages end to end, offline).
"""
from __future__ import annotations

import ast
import importlib.util
import json
import pathlib
import shutil
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from chart_maps import qulla_rules as QR
from chart_maps import qulla_setup as QS
from chart_maps.gajjala import constants as GC
from scripts import explosive_study as EX
from scripts import gajjala_study as S
from scripts import qulla_study_sim as SIM
from scripts import qulla_study_stats as ST
from scripts import qullamaggie_study as Q
from scripts import resil_traits_data as RD

BACKEND = pathlib.Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
ET = ZoneInfo("America/New_York")
EVENING = datetime(2026, 12, 14, 20, 0, tzinfo=ET)          # a Monday, after the close

HR_DIR = pathlib.Path("/Users/ajay/clinet-test/eod-audits/research/2026-11-22_hold_rules_k_l")
RA_DIR = pathlib.Path("/Users/ajay/clinet-test/eod-audits/research/2026-11-22_winners_running_again")
RA_DEPS = (pathlib.Path("/Users/ajay/clinet-test/eod-audits/research/2026-11-18_multiday_runners"),   # ra_data's
           pathlib.Path("/Users/ajay/clinet-test/eod-audits/research/2026-11-18_past_winners"),     # container mounts
           pathlib.Path("/Users/ajay/clinet-test/eod-audits/replays"))                               # (/multiday …)


# ── the synthetic world ─────────────────────────────────────────────────────────────────────────────────────────
def _base_path(pre_len, leg_len=12, base_len=20, leg_mult=1.49, pre_px=10.0):
    """WP-1's `_base_frame` shape with wider ranges (ADR >= his 5% floor): drift into a low, a +49% leg, a 20-bar
    base with three rising dips and tightening thirds. -> (o, h, l, c, pivot)."""
    c, r = [], []
    for i in range(pre_len):
        c.append(pre_px * (1.1 - 0.1 * i / max(pre_len - 1, 1)))
        r.append(0.03)
    low_q = c[-1] * (1 - 0.03)
    peak_h = low_q * leg_mult
    top = peak_h / 1.0143
    for k in range(1, leg_len + 1):
        c.append(c[pre_len - 1] * (top / c[pre_len - 1]) ** (k / leg_len))
        r.append(0.03)
    n0 = len(c)
    L = base_len
    pts = [(0, top), (0.2 * L, 0.918 * peak_h), (0.375 * L, 0.952 * peak_h), (0.55 * L, 0.931 * peak_h),
           (0.7 * L, 0.959 * peak_h), (0.85 * L, 0.945 * peak_h), (L, 0.962 * peak_h)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    for k in range(1, L + 1):
        c.append(float(np.interp(k, xs, ys)))
        r.append((0.045, 0.03, 0.02)[min((k - 1) * 3 // L, 2)])
    c, r = np.array(c), np.array(r)
    h, lo = c * (1 + r), c * (1 - r)
    h[n0:] = np.minimum(h[n0:], 0.99 * peak_h)
    h[n0 - 1] = peak_h
    lo[n0 - leg_len - 1] = low_q
    o = np.r_[c[0], c[:-1]]
    return o, h, lo, c, float(peak_h)


def _after(c0, pivot, n, rng, up=True):
    """The breakout day (open just under the pivot, high 1.5% over it) then n more days (up 1%/day, then down)."""
    o, h, l, c = [pivot * 0.995], [pivot * 1.015], [pivot * 0.99], [pivot * 1.01]
    for k in range(1, n):
        prev = c[-1]
        step = 1.01 if (up and k < 8) else 0.98
        cc = prev * step * (1 + rng.normal(0, 0.002))
        o.append(prev)
        h.append(max(prev, cc) * 1.02)
        l.append(min(prev, cc) * 0.98)
        c.append(cc)
    return np.array(o), np.array(h), np.array(l), np.array(c)


def make_world(*, n_days=330, n_fill=60, seed=7, breakouts=(200, 240, 280), gap_day=230, split_day=260):
    """-> (Panel, info). Days are business days from 2021-01-04; WINDOW = info["window_from"]."""
    rng = np.random.default_rng(seed)
    days = [d.date().isoformat() for d in pd.bdate_range("2021-01-04", periods=n_days)]
    fills = [f"F{k:02d}" for k in range(n_fill)]
    bos = [f"B{k}" for k in range(len(breakouts))]
    tickers = [QR.MARKET_SYMBOL, Q.SPY, "GAP", "RS"] + bos + fills
    st = RD.empty_store(tickers, days)
    row = {t: i for i, t in enumerate(tickers)}

    def put(t, o, h, l, c, v, start=0):
        n = len(c)
        r = row[t]
        st.o[r, start:start + n], st.h[r, start:start + n] = o, h
        st.l[r, start:start + n], st.c[r, start:start + n] = l, c
        st.v[r, start:start + n] = v

    k = np.arange(n_days)
    for t, px in ((QR.MARKET_SYMBOL, 300.0), (Q.SPY, 400.0)):
        c = px * 1.001 ** k
        put(t, np.r_[c[0], c[:-1]], c * 1.005, c * 0.995, c, np.full(n_days, 5e7))
    for t in fills:
        c = 20 * np.exp(np.cumsum(rng.normal(0, 0.01, n_days)))
        put(t, np.r_[c[0], c[:-1]], c * 1.03, c * 0.97, c, np.full(n_days, 1e6))
    pivots = {}
    for t, tb in zip(bos, breakouts):
        pre = tb - 32
        o, h, l, c, pivot = _base_path(pre)
        o2, h2, l2, c2 = _after(c[-1], pivot, n_days - tb, rng)
        put(t, np.r_[o, o2], np.r_[h, h2], np.r_[l, l2], np.r_[c, c2], np.full(n_days, 3e6))
        pivots[t] = pivot
    # the gapper: a filler-like name that opens +15% on gap_day
    c = 15 * np.exp(np.cumsum(rng.normal(0, 0.01, n_days)))
    c[gap_day:] = c[gap_day:] * 1.16
    o = np.r_[c[0], c[:-1]]
    o[gap_day] = c[gap_day - 1] * 1.15
    put("GAP", o, np.maximum(o, c) * 1.03, np.minimum(o, c) * 0.97, c, np.full(n_days, 1e6))
    # the reverse-split name: adjusted ~$8 after a big run (top gainer); a 1:10 split executes after split_day
    c = np.r_[np.full(split_day - 70, 4.0), np.linspace(4.0, 8.0, 70), np.full(n_days - split_day, 8.0)]
    c = c * (1 + rng.normal(0, 0.003, n_days))
    put("RS", np.r_[c[0], c[:-1]], c * 1.04, c * 0.96, c, np.full(n_days, 5e6))
    maps = [{"date": days[0], "figi": {},
             "types": {**{t: "CS" for t in fills + bos + ["GAP", "RS"]}, QR.MARKET_SYMBOL: "ETF", Q.SPY: "ETF"}}]
    splits = [{"ticker": "RS", "execution_date": days[split_day + 5], "split_from": 10.0, "split_to": 1.0}]
    st.maps, st.splits = maps, splits
    P = Q.Panel(st, maps, splits)
    info = {"days": days, "breakouts": dict(zip(bos, breakouts)), "pivots": pivots, "gap_day": gap_day,
            "split_day": split_day, "window_from": days[150], "row": row, "maps": maps, "splits": splits}
    return P, info


def synthetic_minutes(P: Q.Panel, *, ep_symbols=("GAP",), missing=()):
    """A dry-loader stand-in: one 1-minute day (04:00 premarket + 390 RTH bars, naive UTC) shaped from the daily bar
    (open -> high by 10:10 -> low by 12:50 -> close). EP names trade 3 x their average day before the open."""
    def load(sym, day):
        if (sym, day) in missing or sym in missing:
            return None
        r = P.row_of(sym)
        i = P.days.index(day)
        a = P.row(r)
        k = Q.kpos(a, i)
        if k is None:
            return None
        o, h, l, c = (float(a[x][k]) for x in ("o", "h", "l", "c"))
        adv = float(np.mean(a["v"][max(0, k - QR.EP_ADV_N):k])) if k else 1e6
        d = date.fromisoformat(day)
        pre = pd.date_range(datetime(d.year, d.month, d.day, 4, 0, tzinfo=ET), periods=330, freq="min")
        rth = pd.date_range(datetime(d.year, d.month, d.day, 9, 30, tzinfo=ET), periods=390, freq="min")
        path = np.r_[np.linspace(o, h, 41)[1:], np.linspace(h, l, 161)[1:], np.linspace(l, c, 190)]
        opens = np.r_[o, path[:-1]]
        pre_px = np.full(330, o)
        pre_v = np.full(330, (3.0 * adv if sym in ep_symbols else 100.0) / 330)
        idx = pre.append(rth).tz_convert("UTC").tz_localize(None)
        op = np.r_[pre_px, opens]
        cl = np.r_[pre_px, path]
        return pd.DataFrame({"open": op, "high": np.maximum(op, cl) * 1.0001, "low": np.minimum(op, cl) * 0.9999,
                             "close": cl, "volume": np.r_[pre_v, np.full(390, 1000.0)]}, index=idx)
    return load


def _arr_minutes(day, rows):
    """rows = [(HH:MM, o, h, l, c, v)] -> the walker's minute arrays."""
    d = date.fromisoformat(day)
    t = [int(datetime(d.year, d.month, d.day, int(x[0][:2]), int(x[0][3:]), tzinfo=ET).timestamp() * 1000)
         for x in rows]
    return {"t": np.asarray(t, dtype=np.int64), "o": np.array([x[1] for x in rows], float),
            "h": np.array([x[2] for x in rows], float), "l": np.array([x[3] for x in rows], float),
            "c": np.array([x[4] for x in rows], float), "v": np.array([x[5] for x in rows], float)}


def _session(day, *, open_px, cross_at=None, ramp_to=None, step=0.5, n=390):
    """A flat RTH day at `open_px` (each bar +/- 0.01) whose bars rise by `step` a bar to `ramp_to` from `cross_at`
    on."""
    rows = []
    t0 = datetime(2000, 1, 1, 9, 30)
    px = open_px
    for m in range(n):
        hhmm = (t0 + timedelta(minutes=m)).strftime("%H:%M")
        o = px
        if cross_at is not None and hhmm >= cross_at:
            px = min(ramp_to, px + step)
        rows.append((hhmm, o, max(o, px) + 0.01, min(o, px) - 0.01, px, 1000.0))
    return _arr_minutes(day, rows)


DAY = "2026-12-01"


# ── Y1 the CWT ladder (NEW code) ────────────────────────────────────────────────────────────────────────────────
def test_y1_gap_over_pivot_takes_orh1():
    a = _session(DAY, open_px=101.0, cross_at="09:31", ramp_to=110.0)
    e = SIM.ladder_entry(a, DAY, pivot=100.0, pc=95.0)
    assert e["ok"] and e["leg"] == "gap_orh1"
    ref = SIM.find_entry(a, DAY, orh_min=1, pc=95.0)
    assert (e["E"], e["j"], e["S0"]) == (ref["E"], ref["j"], ref["S0"])
    assert e["t_ms"] >= SIM.bounds_ms(DAY)["open"] + SIM.MS_PER_MIN       # from 9:31


def test_y1_cross_0933_takes_the_5_minute_high_from_0935():
    a = _session(DAY, open_px=99.0, cross_at="09:32", ramp_to=110.0)       # 99.5 at 09:32, 100 (crossed) at 09:33
    e = SIM.ladder_entry(a, DAY, pivot=100.0, pc=95.0)
    assert e["ok"] and e["leg"] == "orh5"
    b = SIM.bounds_ms(DAY)
    orh5 = float(a["h"][(a["t"] >= b["open"]) & (a["t"] < b["open"] + 5 * SIM.MS_PER_MIN)].max())
    assert e["orh"] == orh5 and e["E"] >= orh5 and e["t_ms"] >= b["open"] + 5 * SIM.MS_PER_MIN


def test_y1_cross_0947_takes_the_0930_0959_high_from_1000():
    a = _session(DAY, open_px=99.0, cross_at="09:46", ramp_to=100.6)
    e = SIM.ladder_entry(a, DAY, pivot=100.0, pc=95.0)
    b = SIM.bounds_ms(DAY)
    cross = int(a["t"][np.nonzero(a["h"] >= 100.0)[0][0]])
    assert cross == b["open"] + 17 * SIM.MS_PER_MIN                         # 09:47
    assert e["leg"] == "orh30"
    orh30 = float(a["h"][(a["t"] >= b["open"]) & (a["t"] < b["open"] + 30 * SIM.MS_PER_MIN)].max())
    assert e["orh"] == orh30
    if e["ok"]:
        assert e["t_ms"] >= b["open"] + 30 * SIM.MS_PER_MIN


def test_y1_cross_1102_takes_the_pivot():
    a = _session(DAY, open_px=99.0, cross_at="11:01", ramp_to=103.0)
    e = SIM.ladder_entry(a, DAY, pivot=100.0, pc=95.0)
    assert e["ok"] and e["leg"] == "pivot" and e["E"] == 100.0
    b = SIM.bounds_ms(DAY)
    assert e["t_ms"] == b["open"] + 92 * SIM.MS_PER_MIN                    # 11:02
    assert e["S0"] == pytest.approx(99.0 - 0.01)


def test_y1_neg_no_cross_no_entry_and_no_minutes():
    a = _session(DAY, open_px=99.0)
    assert SIM.ladder_entry(a, DAY, pivot=100.0, pc=95.0)["why"] == "no_break"
    assert SIM.ladder_entry(None, DAY, pivot=100.0, pc=95.0)["ok"] is False
    assert SIM.ladder_entry(a, DAY, pivot=None, pc=95.0)["why"] == "no_pivot"


# ── Y2 skips ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_y2_extended_ceiling_and_exactly_at_it():
    assert SIM.extended_ok(105.0, 100.0, 5.0) is True                      # exactly 1 x ADR -> taken
    assert SIM.extended_ok(105.01, 100.0, 5.0) is False
    assert SIM.extended_ok(105.0, 100.0, None) is None


def test_y2_stop_caps_breakout_1x_and_ep_15x_exactly_at_cap_taken():
    ent = {"risk_pct": 5.0}
    assert SIM.adr_ok(ent, 5.0, QR.STOP_ADR_MULT_BREAKOUT) is True
    assert SIM.adr_ok({"risk_pct": 5.0001}, 5.0, QR.STOP_ADR_MULT_BREAKOUT) is False
    assert SIM.adr_ok({"risk_pct": 7.5}, 5.0, QR.STOP_ADR_MULT_EP) is True
    assert SIM.adr_ok({"risk_pct": 7.5001}, 5.0, QR.STOP_ADR_MULT_EP) is False
    assert SIM.adr_ok(ent, None, QR.STOP_ADR_MULT_EP) is None


def test_y2_breakout_trade_reports_the_skip_reasons(world, mc_world):
    P, info = world
    b, tb = "B0", info["breakouts"]["B0"]
    r = P.row_of(b)
    assert Q.breakout_trade(P, r, tb, info["pivots"][b], 0.1, mc_world)["skip"] in ("extended", "stop_wide")
    assert Q.breakout_trade(P, r, tb, info["pivots"][b], None, mc_world)["skip"] == "adr_unknown"
    ok = Q.breakout_trade(P, r, tb, info["pivots"][b], Q.adr_prior(P, r, tb), mc_world)
    assert ok["skip"] is None and ok["risk_pct"] <= Q.adr_prior(P, r, tb) * QR.STOP_ADR_MULT_BREAKOUT


# ── Y3 exits ────────────────────────────────────────────────────────────────────────────────────────────────────
def _D(closes, opens=None, lows=None, gone_i=None):
    c = np.asarray(closes, float)
    o = np.asarray(opens if opens is not None else c, float)
    lo = np.asarray(lows if lows is not None else c * 0.995, float)
    return {"i": np.arange(len(c)), "o": o, "h": c * 1.005, "l": lo, "c": c, "gone_i": gone_i}


def _hold(D, i0, E, S0, end_i=None, **kw):
    spec = dict(SIM.primary_hold(), **kw)
    day0 = {"px": None, "k": None, "reason": None, "low_min": S0 + 0.5}
    return SIM.hold_k(D, i0, E, S0, day0, rth=lambda _t: None, days=spec["days"], frac=spec["frac"], ma=spec["ma"],
                      ma_kind=spec["ma_kind"], ma_fill=spec["ma_fill"], gone_px=spec["gone_px"],
                      end_i=len(D["c"]) - 1 if end_i is None else end_i, ma_gate_s0=spec.get("ma_gate_s0", False))


def test_y3_half_at_the_day3_close_then_breakeven():
    base = list(np.linspace(80, 99, 20))
    closes = base + [100, 101, 102, 104, 103]
    lows = [x * 0.995 for x in closes]
    lows[-1] = 99.9                                                          # day 4 trades through the entry
    D = _D(closes, lows=lows)
    i0 = 20
    tr = _hold(D, i0, 100.0, 95.0)
    assert tr["legs"][0] == {"f": 0.5, "px": 104.0, "i": i0 + 3, "reason": "partial"}
    assert tr["legs"][1]["reason"] == "breakeven_stop" and tr["legs"][1]["px"] == 100.0
    assert sum(leg["f"] for leg in tr["legs"]) == 1.0


def test_y3_first_close_under_sma10_exits_at_the_next_open():
    closes = list(np.linspace(80, 100, 21)) + [101, 90]                      # day 2 closes under its 10-day SMA
    opens = list(closes)
    opens.append(91.5)
    closes.append(92)
    D = _D(closes, opens=opens)
    tr = _hold(D, 20, 100.0, 85.0)
    assert tr["legs"][-1]["reason"] == "ma_exit_open" and tr["legs"][-1]["px"] == 91.5 and tr["legs"][-1]["i"] == 23


def test_y3_gap_through_the_stop_fills_at_the_open():
    closes = list(np.linspace(80, 100, 21)) + [101]
    opens = list(closes)
    opens[-1] = 93.0
    D = _D(closes, opens=opens)
    tr = _hold(D, 20, 100.0, 95.0)
    assert tr["legs"] == [{"f": 1.0, "px": 93.0, "i": 21, "reason": "gap_through_stop"}]


def test_y3_delisted_mid_trade_last_close_and_the_zero_twin():
    closes = list(np.linspace(80, 100, 21)) + [101, 102]
    D = _D(closes, gone_i=23)                                                # no bar after session 22
    tr = _hold(D, 20, 100.0, 95.0, end_i=40, days=99)
    assert tr["gone"] and tr["legs"][-1] == {"f": 1.0, "px": 102.0, "i": 22, "reason": "gone"}
    alive = _hold(_D(closes), 20, 100.0, 95.0, days=99)
    assert not alive["gone"] and alive["legs"][-1]["reason"] == "end_mark" and alive["censored"]
    z = _hold(D, 20, 100.0, 95.0, end_i=40, days=99, gone_px="zero")
    st = SIM.settle(z, factor_of=lambda _i: 1.0)
    assert st["net"]["zero"] == pytest.approx(-100.0)


def test_y3_costs_both_sides_house():
    closes = list(np.linspace(80, 100, 21)) + [101]
    opens = list(closes)
    opens[-1] = 93.0
    tr = _hold(_D(closes, opens=opens), 20, 100.0, 95.0)
    st = SIM.settle(tr, factor_of=lambda _i: 2.0)                          # printed = adjusted x 2
    cE = GC.DIVERGENCE_COST_BPS + GC.DIVERGENCE_SLIP_USD / 200.0
    cX = GC.DIVERGENCE_COST_BPS + GC.DIVERGENCE_SLIP_USD / 186.0
    want = (93.0 * (1 - cX) - 100.0 * (1 + cE)) / 100.0 * 100
    assert st["net"]["house"] == pytest.approx(want)
    assert st["net"]["zero"] == pytest.approx(-7.0)
    assert st["r"]["house"] == pytest.approx(want / 5.0)
    assert st["stop_out"] and st["exit"] == "gap_through_stop"


@pytest.mark.parametrize("seed", range(8))
def test_y3_ma_over_stop_twin_is_identical_by_construction(seed):
    """CWT "trail only once the MA is above the initial stop": a close under an MA that sits at or under the stop
    is a close under the stop, and the session's low has already stopped the trade — so on daily bars this twin
    equals the primary (pinned; the prereg prints it as a no-op twin)."""
    rng = np.random.default_rng(seed)
    c = 50 * np.exp(np.cumsum(rng.normal(0.0, 0.03, 80)))
    D = _D(c, opens=c * (1 + rng.normal(0, 0.01, 80)), lows=c * 0.97)
    E, S0 = float(c[30]), float(c[30]) * 0.9
    assert _hold(D, 30, E, S0) == _hold(D, 30, E, S0, ma_gate_s0=True)


def test_y3_ma_over_stop_gate_reads_the_initial_stop():
    D = _D([100.0] * 20 + [96.0])
    assert SIM._ma_below(D, 20, 10, "sma") is True
    assert SIM._ma_below(D, 20, 10, "sma", gate_s0=99.7) is False           # MA 99.6 is not above the stop
    assert SIM._ma_below(D, 20, 10, "sma", gate_s0=99.5) is True


# ── Y4 port parity with hr_sim ──────────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def hr():
    if not (HR_DIR / "hr_sim.py").exists() or not (RA_DIR / "ra_data.py").exists():
        pytest.skip("hr_sim.py or ra_data.py absent (outside the repo) — parity not checkable here")
    added = []
    for p in (HR_DIR, RA_DIR) + RA_DEPS:
        if p.is_dir() and str(p) not in sys.path:
            sys.path.append(str(p))
            added.append(str(p))
    try:
        spec = importlib.util.spec_from_file_location("hr_sim_parity", HR_DIR / "hr_sim.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as exc:                                                 # noqa: BLE001
        pytest.skip(f"hr_sim.py did not import here: {type(exc).__name__}: {exc}")
    yield mod
    for p in added:
        sys.path.remove(p)


def _ramp_day(day, seed):
    rng = np.random.default_rng(seed)
    rows = []
    t0 = datetime(2000, 1, 1, 4, 0)
    px = 50.0
    for m in range(330 + 390):
        hhmm = (t0 + timedelta(minutes=m)).strftime("%H:%M")
        o = px
        px = max(1.0, px * (1 + rng.normal(0.0004, 0.004)))
        rows.append((hhmm, o, max(o, px) * 1.001, min(o, px) * 0.999, px, float(rng.integers(100, 5000))))
    return _arr_minutes(day, rows)


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
@pytest.mark.parametrize("orh", SIM.ORH_MINUTES)
def test_y4_find_entry_parity(hr, seed, orh):
    a = _ramp_day(DAY, seed)
    mine = SIM.find_entry(a, DAY, orh_min=orh, pc=45.0)
    theirs = hr.find_entry(a, DAY, orh_min=orh, pc=45.0)
    if theirs["ok"]:
        assert mine == theirs
    else:
        assert mine["ok"] is False


@pytest.mark.parametrize("seed", [11, 12, 13])
@pytest.mark.parametrize("twin", ["primary", "frac_1_3", "day_5", "sma20", "fill_close", "gone_zero"])
def test_y4_hold_and_settle_parity(hr, seed, twin):
    rng = np.random.default_rng(seed)
    n = 60
    c = 50 * np.exp(np.cumsum(rng.normal(0.003, 0.02, n)))
    D = {"i": np.arange(n), "o": c * (1 + rng.normal(0, 0.005, n)), "h": c * 1.02, "l": c * 0.98, "c": c,
         "gone_i": 55 if twin == "gone_zero" else None}
    spec = SIM.primary_hold() if twin == "primary" else SIM.hold_twins()[twin]
    i0, E, S0 = 25, float(c[25]) * 0.99, float(c[25]) * 0.95
    day0 = {"px": None, "k": None, "reason": None, "low_min": S0 + 0.1}
    kw = dict(rth=lambda _t: None, days=spec["days"], frac=spec["frac"], ma=spec["ma"], ma_kind=spec["ma_kind"],
              ma_fill=spec["ma_fill"], gone_px=spec["gone_px"], end_i=n - 1)
    mine = SIM.hold_k({k: v for k, v in D.items()}, i0, E, S0, day0, **kw)
    theirs = hr.hold_k({k: v for k, v in D.items()}, i0, E, S0, day0, **kw)
    assert mine == theirs
    f = lambda i: 1.0 + 0.01 * (i % 3)                                       # noqa: E731
    assert SIM.settle(mine, factor_of=f) == hr.settle(theirs, factor_of=f)


@pytest.mark.parametrize("seed", [21, 22])
def test_y4_entry_day_walk_and_cost_parity(hr, seed):
    a = _ramp_day(DAY, seed)
    e = SIM.find_entry(a, DAY, orh_min=1, pc=45.0)
    if not e["ok"]:
        pytest.skip("this seed gives no ORH1 break")
    close_ms = SIM.bounds_ms(DAY)["close"]
    for S in (e["S0"], e["E"] * 0.999):
        assert SIM.walk_entry_day(a, e["j"], e["E"], S, close_ms) == hr.walk_entry_day(a, e["j"], e["E"], S, close_ms)
    for m in SIM.COSTS:
        assert SIM.cost_side(m, 12.34, 2.0) == hr.cost_side(m, 12.34, 2.0)


# ── the synthetic world fixtures ────────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def world():
    return make_world()


@pytest.fixture(scope="module")
def feat(world):
    P, info = world
    return Q.precount(P, window_from=info["window_from"])


@pytest.fixture(scope="module")
def mc_world(world, feat, tmp_path_factory):
    P, info = world
    out = tmp_path_factory.mktemp("mc")
    mc = Q.MinuteCache(out, synthetic_minutes(P))
    cand, plac = Q.minute_keys_a(P, feat)
    for s, d in cand + plac:
        mc.get(s, d)
    for b, tb in info["breakouts"].items():
        mc.get(b, P.days[tb])
    return mc


def test_world_breakout_names_meet_all_five_rules_and_are_candidates(world, feat):
    P, info = world
    got = {(x["symbol"], x["i"]) for x in feat["candidates"]["primary"]}
    for b, tb in info["breakouts"].items():
        a = P.row(P.row_of(b))
        s = QS.setup_at(a, Q.kpos(a, tb - 1))
        assert s["rules_met"] == QR.RULES_TOTAL, (b, s)
        assert (b, tb) in got
    assert feat["ep"]["gappers"] >= 1 and any(g["symbol"] == "GAP" for g in feat["gappers"])


# ── Y5 placebo matching ─────────────────────────────────────────────────────────────────────────────────────────
def test_y5_pc_excludes_a_candidate_at_t_minus_3_and_keeps_one_at_t_plus_5():
    t = 500
    assert Q.pc_eligible(t, [t - 3]) is False                             # a candidate inside [t - BASE_MAX, t]
    assert Q.pc_eligible(t, [t + 5]) is True                              # C1 negative: a LATER candidate stays
    assert Q.pc_eligible(t, [t - QR.BASE_MAX - 1]) is True
    assert Q.pc_eligible(t, [t - QR.BASE_MAX]) is False
    assert Q.pc_eligible(t, None) is True


def test_y5_pc_draws_same_tercile_other_name_frozen_seed():
    pool = [{"row": r, "tercile": r % 3, "pivot": 1.0, "symbol": f"S{r}"} for r in range(30)]
    rec = {"row": 4, "tercile": 1}
    a = Q.draw_pc(pool, rec, np.random.default_rng(Q.SEED))
    b = Q.draw_pc(pool, rec, np.random.default_rng(Q.SEED))
    assert a == b and len(a) == Q.PLACEBO_PER_EVENT_STUDY
    assert all(p["tercile"] == 1 and p["row"] != 4 for p in a)
    assert Q.draw_pc([p for p in pool if p["tercile"] != 1], rec, np.random.default_rng(1)) == []


def test_y5_pa_excludes_rules_met_total():
    assert Q.pa_eligible({"rules_met": QR.RULES_TOTAL}, 11.0, 10.0) is False
    assert Q.pa_eligible({"rules_met": QR.RULES_TOTAL - 1}, 11.0, 10.0) is True
    assert Q.pa_eligible({"rules_met": 0}, 10.0, 10.0) is False          # must BREAK the 20-session high
    assert Q.pa_eligible({"rules_met": 0}, 11.0, None) is False


def test_y5_world_draws_match_and_pb_is_the_same_name(world, feat):
    P, info = world
    assert feat["draws"]
    for key, dr in feat["draws"].items():
        rec = next(x for x in feat["union"] if f"{x['day']}|{x['row']}" == key)
        assert all(p["tercile"] == rec["tercile"] and p["row"] != rec["row"] for p in dr["pc"])
        assert 1 <= abs(dr["pb_offset"]) <= Q.PB_WINDOW
    cand, plac = Q.minute_keys_a(P, feat)
    for rec in feat["union"]:
        j = rec["i"] + feat["draws"][f"{rec['day']}|{rec['row']}"]["pb_offset"]
        if 0 <= j < P.n:
            assert (P.name_of(rec["row"], j), P.days[j]) in set(cand) | set(plac)


# ── Y6 no look-ahead ────────────────────────────────────────────────────────────────────────────────────────────
def _upto(feat, t):
    keep = lambda x: x["i"] <= t                                             # noqa: E731
    return json.dumps({"c": {a: [x for x in feat["candidates"][a] if keep(x)] for a in Q.ARMS},
                       "draws": {k: v for k, v in feat["draws"].items() if int(next(
                           x["i"] for x in feat["union"] if f"{x['day']}|{x['row']}" == k)) <= t},
                       "gappers": [g for g in feat["gappers"] if keep(g)]}, sort_keys=True)


def test_y6_mutating_every_bar_after_t_leaves_the_precount_identical(world, feat):
    P, info = world
    t = min(x["i"] for x in feat["candidates"]["primary"])
    P2, info2 = make_world()
    st = P2.store
    for arr in (st.o, st.h, st.l, st.c):
        arr[:, t + 1:] = arr[:, t + 1:] * np.float32(3.7)                    # wild future bars
    st.v[:, t + 1:] = 1.0
    P2 = Q.Panel(st, info2["maps"], info2["splits"])
    f2 = Q.precount(P2, window_from=info["window_from"])
    assert _upto(f2, t) == _upto(feat, t)
    assert len(feat["candidates"]["primary"]) >= 1


def test_y6_dedupe_reads_only_past_accepted_events():
    last = {}
    assert Q.dedupe_ok(last, "X", 100)
    last["X"] = 100
    assert not Q.dedupe_ok(last, "X", 100 + QR.EVENT_DEDUP_SESSIONS)
    assert Q.dedupe_ok(last, "X", 101 + QR.EVENT_DEDUP_SESSIONS)
    assert Q.dedupe_ok(last, "Y", 101)


# ── Y7 words ────────────────────────────────────────────────────────────────────────────────────────────────────
def _edge():
    pos = [0.1, 0.9]
    return {"n": 200, "weeks": 60, "n_matched": 600, "weeks_matched": 60, "d_week_ci_r": pos, "d_week_ci_pct": pos,
            "d_symbol_ci": pos, "set_placebo": "passed", "h1": 0.3, "h2": 0.4, "h2_ci": pos, "h2_weeks": 30,
            "loo_flip": False, "minus_top5": 0.2, "pa_delta": 0.1, "events_r_ci": pos, "events_mean_r": 0.5,
            "events_r_ci_zero": pos}


def test_y7_all_clauses_edge():
    assert ST.word_of(_edge())["word"] == "EDGE"


@pytest.mark.parametrize("breaks,want", [
    ({"d_symbol_ci": [-0.1, 0.5]}, "LEAD"),
    ({"set_placebo": "neither"}, "LEAD"),
    ({"h2_ci": [-0.1, 0.5]}, "LEAD"),
    ({"h2_weeks": S.MIN_CLUSTERS - 1}, "LEAD"),
    ({"h1": -0.1}, "LEAD"),
    ({"loo_flip": True}, "LEAD"),
    ({"minus_top5": -0.01}, "LEAD"),
    ({"pa_delta": -0.01}, "LEAD"),
    ({"events_r_ci": [-0.1, 0.9]}, "LEAD"),
    ({"d_week_ci_r": [-0.1, 0.9]}, "NULL"),
    ({"d_week_ci_pct": [-0.1, 0.9]}, "NULL"),
    ({"events_r_ci": [-0.1, 0.9], "events_mean_r": -0.01}, "NULL"),
])
def test_y7_each_clause_failing_alone(breaks, want):
    c = dict(_edge(), **breaks)
    got = ST.word_of(c)
    assert got["word"] == want, (breaks, got)


def test_y7_r_only_is_neither_edge_nor_lead():
    got = ST.word_of(dict(_edge(), d_week_ci_pct=[-0.2, 0.6]))
    assert got["word"] not in ("EDGE", "LEAD") and "r_only" in got["flags"]
    assert "r_only" not in ST.word_of(_edge())["flags"]


def test_y7_too_small_at_min_bucket_minus_one():
    assert ST.word_of(dict(_edge(), n=EX.MIN_BUCKET_N - 1))["word"] == "TOO_SMALL"
    assert ST.word_of(dict(_edge(), weeks=S.MIN_CLUSTERS - 1))["word"] == "TOO_SMALL"
    assert ST.word_of(dict(_edge(), n_matched=EX.MIN_BUCKET_N - 1))["word"] == "TOO_SMALL"
    assert ST.word_of(dict(_edge(), n=EX.MIN_BUCKET_N))["word"] == "EDGE"


def test_y7_all_negative_is_inverted():
    neg = [-0.9, -0.1]
    c = dict(_edge(), d_week_ci_r=neg, d_week_ci_pct=neg, d_symbol_ci=neg, set_placebo="failed_low", h1=-0.3,
             h2=-0.2, h2_ci=neg, minus_top5=-0.3, pa_delta=-0.2, events_r_ci=neg, events_mean_r=-0.4,
             events_r_ci_zero=neg)
    assert ST.word_of(c)["word"] == "INVERTED"
    assert ST.word_of(dict(c, loo_flip=True))["word"] == "NULL"


def test_y7_flags_before_costs_only_and_beats_placebo_but_loses():
    c = dict(_edge(), events_r_ci=[-0.2, 0.3], events_r_ci_zero=[0.05, 0.6])
    assert "before_costs_only" in ST.word_of(c)["flags"]
    assert "before_costs_only" not in ST.word_of(_edge())["flags"]
    c = dict(_edge(), events_mean_r=-0.1, events_r_ci=[-0.4, 0.1])
    got = ST.word_of(c)
    assert "beats_placebo_but_loses" in got["flags"] and got["word"] == "NULL"
    assert "beats_placebo_but_loses" not in ST.word_of(_edge())["flags"]


def test_y7_set_placebo_and_family_numbers():
    evs = [{"id": f"e{i}", "r": 1.0} for i in range(40)]
    matched = {f"e{i}": [{"r": -1.0}, {"r": 0.0}, {"r": -0.5}] for i in range(40)}
    assert ST.set_placebo(evs, matched, sets=200)["result"] == "passed"
    low = {f"e{i}": [{"r": 3.0}, {"r": 2.0}, {"r": 4.0}] for i in range(40)}
    assert ST.set_placebo(evs, low, sets=200)["result"] == "failed_low"
    assert ST.longest_losing_streak([1, -1, -2, 3, -1, -1, -1, 0]) == 3


# ── Y8 freeze ───────────────────────────────────────────────────────────────────────────────────────────────────
def _frozen_root(tmp_path):
    root = tmp_path / "repo"
    for rel in Q.FREEZE_FILES:
        src = REPO / rel
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():
            shutil.copyfile(src, dst)
        else:
            dst.write_text("prereg placeholder\n", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    (out / "features.json").write_text('{"union":[],"gappers":[],"draws":{}}', encoding="utf-8")
    Q.freeze(out, root)
    return root, out


def test_y8_one_changed_byte_in_qulla_rules_exits_3(tmp_path):
    root, out = _frozen_root(tmp_path)
    assert Q.freeze_ok(out, root) == (True, [])
    p = root / "backend/chart_maps/qulla_rules.py"
    b = bytearray(p.read_bytes())
    b[-2] = (b[-2] + 1) % 256
    p.write_bytes(bytes(b))
    ok, bad = Q.freeze_ok(out, root)
    assert not ok and bad == ["backend/chart_maps/qulla_rules.py"]
    assert Q.run_stage("analyze", out, now=EVENING, root=root) == Q.Exit.SHA == 3


def test_y8_neg_no_freeze_file_exits_3(tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    assert Q.run_stage("minute-a", out, now=EVENING) == 3


# ── Y9 R1 "opposite" never changes the word, never STOPs ────────────────────────────────────────────────────────
def test_y9_r1_opposite_family_word_stands_and_is_printed(world, feat, mc_world, monkeypatch):
    P, info = world
    epx = Q.ep_events_and_draws(P, feat, mc_world)
    base = Q.analyze(P, feat, mc_world, epx)
    monkeypatch.setattr(Q, "replication_r1", lambda _P: {"key": "R1_base_report", "claim": "c",
                                                         "ours": {"n": 9}, "read": "opposite"})
    res = Q.analyze(P, feat, mc_world, epx)
    assert {k: v["word"] for k, v in res["families"].items()} == {k: v["word"] for k, v in base["families"].items()}
    m = Q.measured(dict(res, window=feat["window"]), run_date="2026-12-14", window=feat["window"], sha12="x" * 12)
    assert m["replications"][0]["read"] == "opposite"
    assert "R1_base_report: opposite" in Q.results_txt(m, res)


# ── Y10 the RTH guard ───────────────────────────────────────────────────────────────────────────────────────────
def test_y10_refuses_at_1000_et_on_a_weekday_runs_at_2000(world, tmp_path):
    P, info = world
    ten = datetime(2026, 12, 14, 10, 0, tzinfo=ET)
    assert Q.refuse_now(ten) and not Q.refuse_now(EVENING)
    assert not Q.refuse_now(datetime(2026, 12, 12, 10, 0, tzinfo=ET))        # Saturday
    assert Q.refuse_now(datetime(2026, 12, 14, 9, 30, tzinfo=ET)) and not Q.refuse_now(
        datetime(2026, 12, 14, 16, 0, tzinfo=ET))
    for stage in Q.STAGES:
        assert Q.run_stage(stage, tmp_path / "o", now=ten, panel=P) == Q.Exit.REFUSED == 2
    assert not (tmp_path / "o" / "features.json").exists()
    assert Q.main(["precount", "--out", str(tmp_path / "o"), "--now", "2026-12-14T10:00:00"]) == 2


# ── Y11 render ──────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def results(world, feat, mc_world):
    P, info = world
    epx = Q.ep_events_and_draws(P, feat, mc_world)
    res = Q.analyze(P, feat, mc_world, epx)
    res["window"] = feat["window"]
    return Q._clean(res)


def test_y11_measured_json_keys_exactly_and_nan_free(results):
    m = Q.measured(results, run_date="2026-12-14", window=results["window"], sha12="abcdef012345")
    s = json.dumps(m, allow_nan=False)
    assert tuple(m) == Q.MEASURED_KEYS
    assert set(m["families"]) == {"breakout", "ep"}
    for fam in m["families"].values():
        assert tuple(fam) == Q.MEASURED_FAMILY_KEYS
        assert set(fam["r_net"]) == {"mean", "ci"} and set(fam["delta"]) == {"mean", "ci_week", "ci_symbol"}
        assert set(fam["delta_pct"]) == {"mean", "ci_week"} and fam["word"] in ST.WORDS
        for h in fam["halves"]:
            assert set(h) == {"half", "n", "mean", "ci"}
        for x in fam["minus_top"]:
            assert set(x) == {"k", "mean", "ci"}
        for x in fam["risk_terciles"]:
            assert set(x) == {"tercile", "n", "delta"}
    for t in m["twins"]:
        assert set(t) == {"key", "family", "n", "r_net", "delta"}
    for r in m["replications"]:
        assert set(r) == {"key", "claim", "ours", "read"} and r["read"] in ("same sign", "opposite", "n/a")
    assert m["limits"] == list(Q.LIMITS) and "earnings" in " ".join(m["limits"])
    assert "NaN" not in s and "Infinity" not in s
    assert "b" + "ounce" not in s.lower() and "b" + "ounce" not in Q.results_txt(m, results).lower()


def _filled(x):
    """A full-size run's shape: every null number / CI of the tiny smoke sample filled in."""
    if isinstance(x, dict):
        return {k: ([-0.1, 0.1] if (k.startswith("ci") and v is None) else _filled(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [_filled(v) for v in x]
    return 0.0 if x is None else x


def test_y11_the_tab_parser_reads_a_rendered_sample(results):
    qt = pytest.importorskip("chart_maps.qulla_tab", reason="WP-3's qulla_tab not in this tree yet")
    m = Q.measured(results, run_date="2026-12-14", window=results["window"], sha12="abcdef012345")
    full = _filled(json.loads(json.dumps(m, allow_nan=False)))
    got = qt.measured_block(full)
    assert got["verdict"] is not None, got
    assert {k: v["word"] for k, v in got["verdict"].items()} == {k: v["word"] for k, v in m["families"].items()}
    assert "NOT AVAILABLE" not in json.dumps(got).upper()


def test_y11_the_tab_parser_reads_a_too_small_sample_with_null_cis(results):
    qt = pytest.importorskip("chart_maps.qulla_tab", reason="WP-3's qulla_tab not in this tree yet")
    m = Q.measured(results, run_date="2026-12-14", window=results["window"], sha12="abcdef012345")
    assert m["families"]["breakout"]["word"] == "TOO_SMALL" and m["families"]["breakout"]["r_net"]["ci"] is None
    got = qt.measured_block(json.loads(json.dumps(m, allow_nan=False)))
    assert got["verdict"] is not None and got["verdict"]["breakout"]["word"] == "TOO_SMALL"


# ── Y12 the ci_pct keyword ──────────────────────────────────────────────────────────────────────────────────────
def test_y12_ci_pct_default_is_byte_identical_and_family_is_wider():
    rng = np.random.default_rng(3)
    vals = rng.normal(0.2, 1, 300).tolist()
    keys = [f"w{i % 40}" for i in range(300)]
    pl = rng.normal(0, 1, 600).tolist()
    pk = [f"w{i % 40}" for i in range(600)]
    assert json.dumps(S.cluster_ci(vals, keys)) == json.dumps(S.cluster_ci(vals, keys, ci_pct=S.CI_PCT))
    assert json.dumps(S.cluster_delta_ci(vals, keys, pl, pk)) == json.dumps(
        S.cluster_delta_ci(vals, keys, pl, pk, ci_pct=S.CI_PCT))
    fam = ST.family_ci_pct(Q.FAMILY_M)
    assert fam == (1.25, 98.75)
    a, b = S.cluster_delta_ci(vals, keys, pl, pk), S.cluster_delta_ci(vals, keys, pl, pk, ci_pct=fam)
    assert b[0] < a[0] and b[1] > a[1]
    c95, cf = S.cluster_ci(vals, keys), S.cluster_ci(vals, keys, ci_pct=fam)
    assert cf[0] < c95[0] and cf[1] > c95[1]


# ── Y13 one engine ──────────────────────────────────────────────────────────────────────────────────────────────
def _independent_rows(P, info, i):
    """The nightly's way: one frame per name (bars up to session i), the qulla_setup series at its last bar, the
    printed close via QS.split_factor on the splits — then QS.rank_lists."""
    rows = {}
    for t, r in info["row"].items():
        if t in (QR.MARKET_SYMBOL, Q.SPY):
            continue
        c = P.store.c[r, :i + 1]
        keep = np.isfinite(c)
        if not keep[-1]:
            continue
        o, h, l, cc, v = (getattr(P.store, k)[r, :i + 1][keep].astype(float) for k in ("o", "h", "l", "c", "v"))
        last = len(cc) - 1
        g = {key: QS._f(QS.gain_from_low(cc, l, n)[last]) for key, _l, n in QR.GAIN_LOOKBACKS}
        sp = [s for s in info["splits"] if s["ticker"] == t]
        raw = cc[last] * QS.split_factor(sp, info["days"][i])            # adjusted x the splits after the day
        rows[t] = dict(g, close=QS._f(raw), dv=QS._f(QS.dollar_vol_series(cc, v, QR.DVOL_N)[last]),
                       adr=QS._f(QS.adr_pct_series(h, l, QR.ADR_N)[last]))
    return rows


def test_y13_study_lists_are_rank_lists_called_directly(world):
    P, info = world
    for i in (info["breakouts"]["B0"] - 1, info["split_day"], P.n - 1):
        assert Q.lists_on(P, i) == QS.rank_lists(_independent_rows(P, info, i))


def test_y13_the_printed_close_reaches_the_price_floor(world):
    P, info = world
    i = info["split_day"]
    rows, _ = Q.rank_rows(P, i)
    r = info["row"]["RS"]
    adj = float(P.store.c[r, i])
    assert rows["RS"]["close"] == pytest.approx(adj * 0.1) and rows["RS"]["close"] < QR.PRICE_MIN <= adj
    L = Q.lists_on(P, i)
    assert any(L[k]["filtered"]["price"] >= 1 for k in ("g1", "g3", "g6"))
    assert all(row["symbol"] != "RS" for k in ("g1", "g3", "g6") for row in L[k]["rows"])


def test_y13_split_factor_equals_raw_close_mult_and_inverts_it(world):
    P, info = world
    r = info["row"]["RS"]
    sp = info["splits"]
    for i in (0, info["split_day"], info["split_day"] + 5, info["split_day"] + 6, P.n - 1):
        m = RD.raw_close_mult(P.events, r, i)
        f = QS.split_factor(sp, P.days[i])
        assert m == pytest.approx(f)
        adj = 8.0
        assert (adj * m) / f == pytest.approx(adj)                      # printed / split_factor == adjusted


# ── Y14 the minute-missing STOP ─────────────────────────────────────────────────────────────────────────────────
class _FakeMC:
    def __init__(self, missing):
        self.missing = set(missing)

    def get(self, s, d, fetch=True):
        return None if (s, d) in self.missing else {"t": np.array([1])}


def test_y14_eleven_pct_missing_stops_ten_pct_runs():
    keys = [(f"S{i}", "2024-01-02") for i in range(100)]
    s11 = Q.missing_share(_FakeMC(keys[:11]), keys)
    s10 = Q.missing_share(_FakeMC(keys[:10]), keys)
    assert s11 == 11.0 and Q.minute_stop(s11) is True
    assert s10 == 10.0 and Q.minute_stop(s10) is False
    assert Q.missing_share(_FakeMC([]), []) == 0.0


def test_y14_minute_a_stage_stops_and_reports(world, feat, tmp_path):
    P, info = world
    root, out = _frozen_root(tmp_path)
    (out / "features.json").write_text(Q._jdump(Q._clean(feat)), encoding="utf-8")
    Q.freeze(out, root)
    cand, _ = Q.minute_keys_a(P, feat)
    n_miss = int(len(cand) * 0.5) + 1
    loader = synthetic_minutes(P, missing=set(cand[:n_miss]))
    assert Q.run_stage("minute-a", out, now=EVENING, root=root, panel=P, minute_loader=loader) == Q.Exit.MINUTE_STOP
    assert (out / "minute_stop.md").exists() and "STOP" in (out / "minute_stop.md").read_text()


# ── Y15 the study's own constants ───────────────────────────────────────────────────────────────────────────────
_DATE = __import__("re").compile(r"^\d{4}-\d{2}-\d{2}$")


def _numeric(node) -> bool:
    if isinstance(node, ast.Constant):
        return (isinstance(node.value, (int, float)) and not isinstance(node.value, bool)) or (
            isinstance(node.value, str) and bool(_DATE.match(node.value)))
    if isinstance(node, ast.Tuple):
        return bool(node.elts) and all(_numeric(e) for e in node.elts)
    return False


@pytest.mark.parametrize("mod", [Q, SIM, ST])
def test_y15_every_study_constant_has_a_tag_and_a_his_call(mod):
    tree = ast.parse(pathlib.Path(mod.__file__).read_text(encoding="utf-8"))
    names = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            nm = node.targets[0].id
            if nm.isupper() and not nm.startswith("_") and _numeric(node.value):
                names.append(nm)
    assert names or mod is ST
    for nm in names:
        assert nm in Q.TAGS, nm
        assert Q.TAGS[nm][0] in QR.TAG_SET, nm
        assert 1 <= Q.HIS_CALL_KEYS.get(nm, 0) <= 41, nm
    for nm in Q.TAGS:
        assert nm in Q.HIS_CALL_KEYS
    for nm in ("PC_HIGH_N", "PB_WINDOW", "PLACEBO_PER_EVENT_STUDY", "WIDE_STOP_ADR_MULT", "MINUTE_MISSING_STOP_PCT",
               "FAMILY_M"):
        assert Q.TAGS[nm][0] == "INFERRED"
    assert Q.HIS_CALL_KEYS["WIDE_STOP_ADR_MULT"] == 37 and Q.HIS_CALL_KEYS["MINUTE_MISSING_STOP_PCT"] == 37
    assert Q.HIS_CALL_KEYS["PC_HIGH_N"] == 34 and Q.HIS_CALL_KEYS["FAMILY_M"] == 33


def test_y15_study_imports_no_key_levels_and_writes_no_mongo():
    for p in ("scripts/qullamaggie_study.py", "scripts/qulla_study_sim.py", "scripts/qulla_study_stats.py"):
        src = (BACKEND / p).read_text(encoding="utf-8")
        assert "key_levels" not in src, p
        for bad in ("pymongo", "_get_db", "insert_one", "replace_one", "update_one", "_mongo_put", "load_intraday(",
                    "apiKey=", "stocks_key()"):
            assert bad not in src, (p, bad)
        assert "b" + "ounce" not in src.lower(), p


def test_y15_his_numbers_are_read_from_qulla_rules_at_call_time(monkeypatch):
    p = SIM.primary_hold()
    assert (p["days"], p["frac"], p["ma"]) == (QR.PARTIAL_DAYS[0], QR.PARTIAL_FRACS[1], QR.TRAIL_SMAS[0])
    monkeypatch.setattr(QR, "PARTIAL_DAYS", (4, 5))
    assert SIM.primary_hold()["days"] == 4
    monkeypatch.setattr(QR, "EXTENDED_ADR_MULT", 2.0)
    assert SIM.extended_ok(109.0, 100.0, 5.0) is True
