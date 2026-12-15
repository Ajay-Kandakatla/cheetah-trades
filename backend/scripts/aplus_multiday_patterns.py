"""A+ multi-day patterns — the DESCRIPTIVE part of spec apluspat rev 1 (2026-12-14). EXPLORATORY. Research only.

Cohorts: (G) Gajjala 🚩 A+ live rings, 5-min page, 2026-10-19 → 12-14 (unit = first A+ ring of a name on its play day)
and (S) 🎓 Stock Fessor arm A (the frozen 12-14 study, 114 name-days). Controls: C1 point-in-time scanner twins (G),
C2 daily same-session control (G, outcome-tainted, descriptive only), S-ctrl (runner name-days with no arm-A entry,
matched on the SF cell). Nothing here changes a gate, writes Mongo, pushes or trades.

Stages (refused 09:30–16:00 ET on weekdays, and refused to START at/after 08:30 ET on weekdays):
  extract  — Mongo (read-only finds) + replay sidecars + the SF study files → data/manifest.json
  fetch    — Massive through house fetchers (grouped raw, per-name splits with ratios, raw 1-minute D−1..D+2),
             C1 / C2 / S-ctrl picks → data/controls.json, data/fetch.json
  features — labels (stored → sidecar → runseat.from_trigger; parity gate), S entries (setup.read offline; parity gate),
             point-in-time features, outcomes → data/features.csv, data/labels.json
  paths    — daily D−20..D+10 and 5-min D−1..D+2 paths → data/paths.json
  charts   — IS-only descriptive statistics → data/descriptive.md, data/describe_is.json, charts/*.png

One engine per concept: ledger / runseat / gg_like_track / stockfessor setup+ledger / stockfessor_study Cache /
daytrading.data minute fetch / drop10_tab.fetch_splits_strict / doji_sweep_study CI + Holm. Day bars come from grouped
files keyed by their REQUEST date (never an ET conversion of a bar stamp); `bar_date_utc` is the one place a Massive
day-bar stamp is turned into a date, by its UTC date.

Run (throwaway container only):
  docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default --env-file <key file> \\
    -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e PYTHONPATH=/pylibs:/app \\
    -e PYTHONDONTWRITEBYTECODE=1 -e MPLCONFIGDIR=/tmp/mpl -v <backend>:/app:ro -v <outdir>:/out -v <scratch cache>:/cache \\
    -v <sf cache>:/sfcache:ro -v <sf study>:/sf:ro -v <11-28 study>:/mh:ro -v <replays>:/replays:ro -v <pylibs>:/pylibs \\
    -w /app cheetah-api:latest python -m scripts.aplus_multiday_patterns <stage> --out /out --cache /cache
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import logging
import math
import os
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

log = logging.getLogger("scripts.aplus_multiday_patterns")
try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")
except Exception:                                               # noqa: BLE001
    ET = None
UTC = timezone.utc

STAGES = ("extract", "fetch", "features", "paths", "charts")
SEED = 20261215                     # spec §7
BOOT_DRAWS = 10_000                 # spec §7
SHUFFLE_WORLDS = 1_000              # spec §7
WIN_FROM = date(2026, 10, 13)       # shadow line starts 10-13; live 10-19
WIN_TO = date(2026, 12, 14)         # last complete session tonight
GROUPED_FROM = date(2025, 9, 22)    # D−60 look-back of the first S day 2 (2026-01-05) + slack
SPLITS_SINCE = "2025-06-01"
LATEST_START_ET = dtime(8, 30)      # spec §11: no stage starts after 08:30 ET
DAILY_BACK, DAILY_FWD = 20, 10      # spec §4
MIN_BACK, MIN_FWD = 1, 2            # 5-min D−1..D+2
CLOCK_FROM = dtime(4, 0)
DAY_CLOCK_MIN = 16 * 60             # 04:00–20:00 ET trading clock per session (pre + RTH + AH)
FIVE = 5
RTH_BARS_5M = 78
BIG_DAY_PCT = 20.0                  # spec F3/F4 (design number)
BASE_BAND_PCT = 15.0                # spec F18 (design number, not the win bar)
LARGE_SMD = 0.5                     # descriptive.md "large" = |SMD| ≥ 0.5 (my reading, printed)
MIN_GROUP = 30                      # spec §7 too_small
MIN_COVER = 0.60                    # spec §5
SHUFFLE_RANK = 97.5                 # spec §7
SCALE_LO, SCALE_HI = 1 / 2, 2.0     # spec §3.1 scale gate
CTRL_PER_UNIT = 3                   # spec §3.3
WORKERS = 4
DUMMY_FAR = 10.0                    # S-ctrl: a different day 1 costs this many SDs


# ── clock / refusal ────────────────────────────────────────────────────────────────────────────────────────────────
class Refused(RuntimeError):
    pass


def now_et() -> datetime:
    return datetime.now(ET)


def refuse_check(t: Optional[datetime] = None) -> None:
    """RTH refusal (scripts.gajjala_study.refused_window) + no start at/after 08:30 ET on a weekday."""
    from scripts.gajjala_study import refused_window
    t = t or now_et()
    if refused_window(t):
        raise Refused("09:30–16:00 ET weekday: refused")
    if t.weekday() < 5 and LATEST_START_ET <= t.timetz().replace(tzinfo=None) < dtime(9, 30):
        raise Refused("at/after 08:30 ET: refused to start")


# ── tiny pure helpers ──────────────────────────────────────────────────────────────────────────────────────────────
def _f(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _iso(d) -> str:
    return d.isoformat() if isinstance(d, (date, datetime)) else str(d)[:10]


def _d(x) -> date:
    return x if isinstance(x, date) and not isinstance(x, datetime) else date.fromisoformat(str(x)[:10])


def _t(x) -> Optional[datetime]:
    if x is None:
        return None
    if isinstance(x, datetime):
        return x if x.tzinfo else x.replace(tzinfo=UTC)
    s = str(x).replace(" ", "T")
    try:
        t = datetime.fromisoformat(s)
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def bar_date_utc(t_ms) -> date:
    """A Massive DAY bar's trade date = the UTC date of its stamp (05:00 UTC through 12-04, 02:00 UTC from 12-07).
    Never an ET conversion (a 02:00 UTC stamp is the previous evening in ET)."""
    return datetime.fromtimestamp(float(t_ms) / 1000.0, UTC).date()


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, default=str, sort_keys=True))
    tmp.replace(p)


def _read(p: Path):
    return json.loads(Path(p).read_text())


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _mean(xs) -> Optional[float]:
    v = [x for x in xs if x is not None and math.isfinite(x)]
    return float(np.mean(v)) if v else None


def _median(xs) -> Optional[float]:
    v = [x for x in xs if x is not None and math.isfinite(x)]
    return float(np.median(v)) if v else None


# ── calendar ───────────────────────────────────────────────────────────────────────────────────────────────────────
def market_days(a: date, b: date) -> list:
    from catalysts.medical import reaction as RX
    out, d = [], (a if RX.is_market_day(a) else RX.next_market_day(a))
    while d <= b:
        out.append(d)
        d = RX.next_market_day(d)
    return out


class Cal:
    """Session index over a fixed list of market days."""

    def __init__(self, days: list):
        self.days = sorted(days)
        self.ix = {d: i for i, d in enumerate(self.days)}

    def shift(self, d: date, k: int) -> Optional[date]:
        i = self.ix.get(d)
        if i is None or not (0 <= i + k < len(self.days)):
            return None
        return self.days[i + k]


# ── splits (ratios) and adjustment — ONE basis: raw grouped bars + the per-name split list ─────────────────────────
def split_factor_after(splits: list, d: date) -> float:
    """F(d) = Π (split_from / split_to) over splits executed AFTER d. adj price = raw × F(d); adj volume = raw / F(d).
    A 1-for-10 reverse split (from 10, to 1) on E multiplies every price before E by 10."""
    f = 1.0
    for s in splits or []:
        e = str((s or {}).get("execution_date") or "")[:10]
        fr, to = _f(s.get("split_from")), _f(s.get("split_to"))
        if not e or not fr or not to:
            continue
        if _d(e) > d:
            f *= fr / to
    return f


def split_between(splits: list, a: date, b: date) -> bool:
    """Any execution date in (a, b]."""
    for s in splits or []:
        e = str((s or {}).get("execution_date") or "")[:10]
        if e and a < _d(e) <= b:
            return True
    return False


def adjust_daily(raw: Dict[date, tuple], splits: list) -> Dict[date, tuple]:
    """{date: (o, h, l, c, v)} raw → adjusted to the latest basis."""
    out = {}
    for d, (o, h, l, c, v) in raw.items():       # noqa: E741
        f = split_factor_after(splits, d)
        out[d] = (o * f, h * f, l * f, c * f, v / f if f else v)
    return out


def last_reverse_split(splits: list, D: date, cal: Cal, within: int = 60) -> Optional[int]:
    """F28 rs_split_60: sessions from the last REVERSE split execution (split_to < split_from) on/before D to D, if
    within `within` sessions; None when none."""
    best = None
    for s in splits or []:
        e = str((s or {}).get("execution_date") or "")[:10]
        fr, to = _f(s.get("split_from")), _f(s.get("split_to"))
        if not e or not fr or not to or not (to < fr):
            continue
        ed = _d(e)
        if ed > D:
            continue
        if ed in cal.ix and D in cal.ix:
            n = cal.ix[D] - cal.ix[ed]
        else:
            n = int(np.busday_count(ed, D))
        if 0 <= n <= within and (best is None or n < best):
            best = n
    return best


# ── costs on AS-TRADED prices ──────────────────────────────────────────────────────────────────────────────────────
def net_raw(e: float, x_raw: float, ratio: float = 1.0) -> Optional[float]:
    """Net % of one share bought at e (as traded) and sold at x_raw (as traded, after any split inside the hold whose
    combined share ratio is `ratio` = Π split_to/split_from). The position value per original share = x_raw × ratio.
    The house formula (stockfessor.ledger.net_pct / divergence.net_pct): (x(1 − c_x) − e(1 + c_e)) / e × 100 with
    c_p = SF_COST_BPS + SF_SLIP_USD / p, each side charged on the price actually traded."""
    from chart_maps.stockfessor import rules as SFR
    e, x_raw = _f(e), _f(x_raw)
    if not e or not x_raw or e <= 0 or x_raw <= 0:
        return None
    ce = SFR.SF_COST_BPS + SFR.SF_SLIP_USD / e
    cx = SFR.SF_COST_BPS + SFR.SF_SLIP_USD / x_raw
    x_eq = x_raw * ratio
    return (x_eq * (1 - cx) - e * (1 + ce)) / e * 100.0


def gross_pct(e, x) -> Optional[float]:
    e, x = _f(e), _f(x)
    return None if not e or x is None else (x / e - 1) * 100.0


# ── minute frames ──────────────────────────────────────────────────────────────────────────────────────────────────
def rows_to_bars(rows: list) -> list:
    """Cache rows (naive-UTC minute START `ts`) → [(t_utc aware, o, h, l, c, v, session)] ascending."""
    out = []
    for r in rows or []:
        t = _t(r.get("ts"))
        vals = [_f(r.get(k)) for k in ("open", "high", "low", "close")]
        if t is None or any(v is None for v in vals):
            continue
        out.append((t, vals[0], vals[1], vals[2], vals[3], _f(r.get("volume")) or 0.0, r.get("session")))
    out.sort(key=lambda b: b[0])
    return out


def et_date(t: datetime) -> date:
    return t.astimezone(ET).date()


def et_clock_min(t: datetime) -> int:
    e = t.astimezone(ET)
    return e.hour * 60 + e.minute - (CLOCK_FROM.hour * 60 + CLOCK_FROM.minute)


def day_bars(bars: list, d: date) -> list:
    return [b for b in bars if et_date(b[0]) == d]


def _hm(t: datetime) -> Tuple[int, int]:
    e = t.astimezone(ET)
    return e.hour, e.minute


def is_rth(t: datetime) -> bool:
    h, m = _hm(t)
    return (h, m) >= (9, 30) and (h, m) < (16, 0)


def is_pre(t: datetime) -> bool:
    h, m = _hm(t)
    return (h, m) >= (4, 0) and (h, m) < (9, 30)


def minute_features(bars_D: list, t_star: datetime, prev_close: Optional[float], adv20: Optional[float],
                    float_shares: Optional[float]) -> dict:
    """Point-in-time minute features of day D at t* (only bars whose END ≤ t*, i.e. start + 1 min ≤ t*).
    Prices / volumes are on D's as-traded basis; `prev_close`, `adv20` must be given on that basis."""
    keys = ("gap_pct", "pm_vol_x", "pm_high_pct", "cumvol_x_t", "chg_at_t", "below_hod_t", "vwap_gap_t",
            "rotation_t", "px_t", "dollar_vol_t")
    out = {k: None for k in keys}
    seen = [b for b in bars_D if b[0] + timedelta(minutes=1) <= t_star]
    if not seen:
        return out
    pc = _f(prev_close)
    rth = [b for b in seen if is_rth(b[0])]
    pre = [b for b in seen if is_pre(b[0])]
    px = seen[-1][4]
    out["px_t"] = px
    if rth and pc:
        out["gap_pct"] = (rth[0][1] / pc - 1) * 100
    if pre:
        pv = sum(b[5] for b in pre)
        if adv20:
            out["pm_vol_x"] = pv / adv20
        if pc:
            out["pm_high_pct"] = (max(b[2] for b in pre) / pc - 1) * 100
    cv = sum(b[5] for b in seen)
    out["dollar_vol_t"] = sum(b[5] * b[4] for b in seen)
    if adv20:
        out["cumvol_x_t"] = cv / adv20
    if pc:
        out["chg_at_t"] = (px / pc - 1) * 100
    hod = max(b[2] for b in seen)
    out["below_hod_t"] = (px / hod - 1) * 100 if hod else None
    src = rth if rth else seen
    vv = sum(b[5] for b in src)
    if vv > 0:
        vwap = sum(b[5] * (b[2] + b[3] + b[4]) / 3 for b in src) / vv
        out["vwap_gap_t"] = (px / vwap - 1) * 100 if vwap else None
    fs = _f(float_shares)
    if fs and fs > 0:
        out["rotation_t"] = cv / fs
    return out


def t_bucket(t_star: datetime) -> str:
    h, m = _hm(t_star)
    hm = h * 60 + m
    if hm <= 9 * 60 + 45:
        return "a_le0945"
    if hm <= 10 * 60 + 30:
        return "b_0945_1030"
    if hm <= 12 * 60:
        return "c_1030_1200"
    if hm <= 15 * 60 + 30:
        return "d_1200_1530"
    return "e_ge1530"


# ── daily features (point-in-time: rows dated < D only) ───────────────────────────────────────────────────────────
DAILY_KEYS = ("runup_20", "dd_60", "days_since_big", "n_big_20", "n_big_60", "n_scan_20", "dist_hi20", "dist_hi50",
              "ema9_gap", "ema21_gap", "ema9_gt_21", "rvol_d1", "atr_ratio", "range_10", "base_len", "nr7_d1",
              "updn_vol_20", "clv_d1", "range_d1", "close_d1", "ln_close_d1", "adv20", "n_hist")


def _ema(vals: list, span: int) -> Optional[float]:
    if len(vals) < span:
        return None
    a = 2.0 / (span + 1)
    e = vals[0]
    for v in vals[1:]:
        e = a * v + (1 - a) * e
    return e


def daily_features(adj: Dict[date, tuple], D: date, scan_rule=None) -> dict:
    """F1–F7, F11, F16–F22 on adjusted bars dated before D. `scan_rule(prev_c, h, v)` → bool for F5."""
    from chart_maps.gajjala.constants import EMA_FAST, EMA_SLOW
    out = {k: None for k in DAILY_KEYS}
    days = sorted(d for d in adj if d < D)
    out["n_hist"] = len(days)
    if len(days) < 2:
        return out
    O = np.array([adj[d][0] for d in days])
    H = np.array([adj[d][1] for d in days])
    Lo = np.array([adj[d][2] for d in days])
    C = np.array([adj[d][3] for d in days])
    V = np.array([adj[d][4] for d in days])
    c1 = C[-1]
    out["close_d1"] = float(c1)
    out["ln_close_d1"] = float(math.log(c1)) if c1 > 0 else None
    w20 = slice(max(0, len(days) - 20), len(days))
    w60 = slice(max(0, len(days) - 60), len(days))
    out["runup_20"] = float((c1 / Lo[w20].min() - 1) * 100)
    out["dd_60"] = float((c1 / H[w60].max() - 1) * 100)
    chg = np.r_[np.nan, (C[1:] / C[:-1] - 1) * 100]
    big = chg >= BIG_DAY_PCT
    idx = np.where(big)[0]
    out["days_since_big"] = int(min(60, len(days) - idx[-1])) if idx.size else 60
    out["n_big_20"] = int(np.nansum(big[w20]))
    out["n_big_60"] = int(np.nansum(big[w60]))
    if scan_rule is not None:
        n = 0
        for i in range(max(1, len(days) - 20), len(days)):
            if scan_rule(C[i - 1], H[i], V[i]):
                n += 1
        out["n_scan_20"] = n
    out["dist_hi20"] = float((c1 / H[w20].max() - 1) * 100)
    out["dist_hi50"] = float((c1 / H[max(0, len(days) - 50):].max() - 1) * 100)
    e9, e21 = _ema(list(C), EMA_FAST), _ema(list(C), EMA_SLOW)
    if e9:
        out["ema9_gap"] = float((c1 / e9 - 1) * 100)
    if e21:
        out["ema21_gap"] = float((c1 / e21 - 1) * 100)
    if e9 and e21:
        out["ema9_gt_21"] = int(e9 > e21)
    base = V[max(0, len(days) - 21):len(days) - 1]
    if base.size >= 5 and np.median(base) > 0:
        out["rvol_d1"] = float(V[-1] / np.median(base))
    out["adv20"] = float(V[w20].mean()) if V[w20].size else None
    pc = np.r_[np.nan, C[:-1]]
    tr = np.nanmax(np.vstack([H - Lo, np.abs(H - pc), np.abs(Lo - pc)]), axis=0)
    if len(tr) >= 20 and np.mean(tr[-20:]) > 0:
        out["atr_ratio"] = float(np.mean(tr[-5:]) / np.mean(tr[-20:]))
    w10 = slice(max(0, len(days) - 10), len(days))
    if Lo[w10].min() > 0:
        out["range_10"] = float((H[w10].max() - Lo[w10].min()) / Lo[w10].min() * 100)
    n = 0
    for i in range(len(days) - 2, -1, -1):
        if abs(C[i] / c1 - 1) * 100 <= BASE_BAND_PCT:
            n += 1
            if n >= 60:
                break
        else:
            break
    out["base_len"] = n
    rng = H - Lo
    if len(rng) >= 7:
        out["nr7_d1"] = int(rng[-1] <= rng[-7:].min())
    up = (C[w20] > pc[w20])
    dn = (C[w20] < pc[w20])
    vd = V[w20][dn].sum()
    if vd > 0:
        out["updn_vol_20"] = float(V[w20][up].sum() / vd)
    h1, l1 = H[-1], Lo[-1]
    out["clv_d1"] = float(((c1 - l1) - (h1 - c1)) / (h1 - l1)) if h1 > l1 else 0.0
    if len(days) >= 2 and C[-2] > 0:
        out["range_d1"] = float((h1 - l1) / C[-2] * 100)
    return out


# ── outcomes ───────────────────────────────────────────────────────────────────────────────────────────────────────
def first_reach(bars: list, start: datetime, end: datetime, level: float) -> Optional[datetime]:
    for b in bars:
        if start <= b[0] < end and b[2] >= level:
            return b[0]
    return None


def first_touch_low(bars: list, start: datetime, end: datetime, level: float) -> Optional[datetime]:
    for b in bars:
        if start <= b[0] < end and b[3] <= level:
            return b[0]
    return None


def intraday_outcomes(bars_D: list, D: date, t0: datetime, base: float, stop: Optional[float],
                      one_r: Optional[float], win_pct: float) -> dict:
    """O1, O4 (same session), O5, O6 on D's as-traded minutes from t0. `base` = trigger (G) / entry (S) / px at t* (C1)."""
    from daytrading.data import ET_AFTERHOURS_CLOSE
    from chart_maps.gajjala_watch import runseat as RS
    out = {"hi_same_rth": None, "hi_same_20": None, "mae_pre_mfe": None, "t_to_win": None,
           "stop_before_win": None, "stop_before_1r": None, "stop_same": None, "cl_rth_d0_px": None, "reached": None}
    end20 = datetime.combine(D, ET_AFTERHOURS_CLOSE, tzinfo=ET).astimezone(UTC)
    end16 = datetime.combine(D, dtime(16, 0), tzinfo=ET).astimezone(UTC)
    win = [b for b in bars_D if t0 <= b[0] < end20]
    if not win or not base:
        return out
    rth = [b for b in win if b[0] < end16]
    if rth:
        out["hi_same_rth"] = (max(b[2] for b in rth) / base - 1) * 100
        out["cl_rth_d0_px"] = rth[-1][4]
    hi = max(b[2] for b in win)
    out["hi_same_20"] = (hi / base - 1) * 100
    t_hi = next(b[0] for b in win if b[2] == hi)
    lows = [b[3] for b in win if b[0] <= t_hi]
    out["mae_pre_mfe"] = (min(lows) / base - 1) * 100 if lows else None
    t_win = next((b[0] for b in win if RS.reaches(b[2], base, win_pct)), None)
    out["reached"] = t_win is not None
    if t_win is not None:
        out["t_to_win"] = (t_win - t0).total_seconds() / 60.0
    if stop:
        t_stop = first_touch_low(win, t0, end20, stop)
        out["stop_same"] = t_stop is not None
        out["stop_before_win"] = t_stop is not None and (t_win is None or t_stop <= t_win)
        if one_r:
            t_1r = first_reach(win, t0, end20, one_r)
            out["stop_before_1r"] = t_stop is not None and (t_1r is None or t_stop <= t_1r)
    return out


def daily_forward(adj: Dict[date, tuple], cal: Cal, D: date, base_adj: float, last_day: date, ks=(1, 2, 3, 4, 5),
                  closes=(0, 1, 3, 5)) -> dict:
    """O2 / O3 on adjusted daily bars vs the base (on the same basis). gone_marked: a name with no bar on a session
    ≤ last_day → its last close (flag). A session past last_day → censored (None)."""
    out = {}
    have = sorted(d for d in adj if d >= D)
    run_hi = None
    for k in range(0, max(max(ks), max(closes)) + 1):
        dk = cal.shift(D, k)
        if dk is None or dk > last_day:
            if k in ks:
                out[f"hi_d{k}"] = None
            if k in closes:
                out[f"cl_d{k}"] = None
                out[f"gone_d{k}"] = None
            continue
        bar = adj.get(dk)
        gone = False
        if bar is None and any(d > dk for d in have):
            prev = [d for d in have if d <= dk]
            if prev:                                            # a halted / missing session, not gone: carry the close
                pb = adj[prev[-1]]
                bar = (pb[3], pb[3], pb[3], pb[3], 0.0)
        if bar is None:
            prev = [d for d in have if d <= dk]
            if not prev:
                if k in ks:
                    out[f"hi_d{k}"] = None
                if k in closes:
                    out[f"cl_d{k}"] = None
                    out[f"gone_d{k}"] = None
                continue
            pb = adj[prev[-1]]
            bar = (pb[3], pb[3], pb[3], pb[3], 0.0)
            gone = True
        if k >= 1:
            run_hi = bar[1] if run_hi is None else max(run_hi, bar[1])
        if k in ks:
            out[f"hi_d{k}"] = (run_hi / base_adj - 1) * 100 if run_hi else None
        if k in closes:
            out[f"cl_d{k}"] = (bar[3] / base_adj - 1) * 100
            out[f"gone_d{k}"] = gone
    return out


def daily_stop_by(adj: Dict[date, tuple], cal: Cal, D: date, stop_adj: float, k: int, last_day: date) -> Optional[bool]:
    """Stop touched (daily low ≤ stop) on any of D+1..D+k; None when censored."""
    for j in range(1, k + 1):
        dj = cal.shift(D, j)
        if dj is None or dj > last_day:
            return None
        b = adj.get(dj)
        if b is not None and b[2] <= stop_adj:
            return True
    return False


# ── statistics (cluster bootstrap, placebo, Holm) ─────────────────────────────────────────────────────────────────
def wilson(k: int, n: int, z: float = 1.959964) -> Tuple[Optional[float], Optional[float]]:
    if n <= 0:
        return None, None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - h, c + h


def smd(a: np.ndarray, b: np.ndarray) -> Optional[float]:
    if a.size < 2 or b.size < 2:
        return None
    s = math.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    return None if s == 0 or not math.isfinite(s) else float((a.mean() - b.mean()) / s)


def cluster_boot_diff(va: np.ndarray, ca: np.ndarray, vb: np.ndarray, cb: np.ndarray, *, draws: int, seed: int,
                      stat=np.median) -> np.ndarray:
    """Difference stat(A) − stat(B), resampling CLUSTERS (symbol or date) with replacement. A cluster that holds rows
    of both groups is drawn as one (its rows of A and B together)."""
    rng = np.random.default_rng(seed)
    keys = sorted(set(ca.tolist()) | set(cb.tolist()))
    ia = defaultdict(list)
    ib = defaultdict(list)
    for i, k in enumerate(ca.tolist()):
        ia[k].append(i)
    for i, k in enumerate(cb.tolist()):
        ib[k].append(i)
    A = [np.asarray(ia.get(k, []), dtype=int) for k in keys]
    B = [np.asarray(ib.get(k, []), dtype=int) for k in keys]
    n = len(keys)
    out = np.full(draws, np.nan)
    for t in range(draws):
        pick = rng.integers(0, n, n)
        xa = np.concatenate([A[j] for j in pick]) if n else np.array([], dtype=int)
        xb = np.concatenate([B[j] for j in pick]) if n else np.array([], dtype=int)
        if xa.size == 0 or xb.size == 0:
            continue
        out[t] = stat(va[xa]) - stat(vb[xb])
    return out


def shuffle_rank(v: np.ndarray, lab: np.ndarray, dates: np.ndarray, *, worlds: int, seed: int,
                 band: bool = False):
    """Rank (0–100) of the real |SMD| (lab True vs False) among within-date label shuffles; with band=True →
    (rank, the 95th percentile of the shuffled |SMD|)."""
    real = smd(v[lab], v[~lab])
    if real is None:
        return (None, None) if band else None
    rng = np.random.default_rng(seed)
    groups = defaultdict(list)
    for i, d in enumerate(dates.tolist()):
        groups[d].append(i)
    gi = [np.asarray(g) for g in groups.values()]
    null = []
    for _ in range(worlds):
        sh = lab.copy()
        for g in gi:
            sh[g] = rng.permutation(lab[g])
        s = smd(v[sh], v[~sh])
        if s is not None:
            null.append(abs(s))
    if not null:
        return (None, None) if band else None
    rank = float(np.mean(np.asarray(null) < abs(real)) * 100)
    return (rank, float(np.percentile(null, 95))) if band else rank


def halves_agree(v: np.ndarray, lab: np.ndarray, syms: np.ndarray) -> Optional[bool]:
    h = np.array([int(hashlib.sha256(s.encode()).hexdigest(), 16) % 2 for s in syms.tolist()], dtype=bool)
    s1 = smd(v[h & lab], v[h & ~lab])
    s2 = smd(v[~h & lab], v[~h & ~lab])
    if s1 is None or s2 is None:
        return None
    return (s1 > 0) == (s2 > 0)


# ── label precedence + parity ──────────────────────────────────────────────────────────────────────────────────────
class ParityStop(RuntimeError):
    pass


def choose_label(stored: Optional[bool], sidecar: Optional[bool], computed: Optional[dict]) -> Tuple[Optional[bool], str]:
    """Spec §3.1 precedence: stored win30 → replay sidecar (min_pct = the live bar, final) → runseat.from_trigger."""
    if isinstance(stored, bool):
        return stored, "stored_ledger"
    if isinstance(sidecar, bool):
        return sidecar, "replay_sidecar"
    if isinstance(computed, dict) and computed.get("measured") is True and isinstance(computed.get("passed"), bool):
        return computed["passed"], "computed_same_engine"
    return None, "unmeasurable"


def parity_check(rows: list) -> list:
    """rows = [{id, ref_passed, ref_run_pct, got_passed, got_run_pct}] → the misses (passed differs, or run_pct off by
    more than 0.1 pt). A row whose engine read is unmeasured is a miss too."""
    miss = []
    for r in rows:
        if r.get("ref_passed") is None:
            continue
        if r.get("got_passed") is None or bool(r["got_passed"]) != bool(r["ref_passed"]):
            miss.append(r)
            continue
        a, b = _f(r.get("ref_run_pct")), _f(r.get("got_run_pct"))
        if a is not None and b is not None and abs(a - b) > 0.1 + 1e-9:
            miss.append(r)
    return miss


# ══ STAGE 1: extract ═══════════════════════════════════════════════════════════════════════════════════════════════
def _mongo():
    from pymongo import MongoClient
    return MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=15000)[os.environ.get("MONGO_DB", "cheetah")]


def _sidecars(root: Path, min_pct) -> dict:
    out = {}
    for p in root.rglob("*.json"):
        if "_superseded" in p.parts:
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:                                       # noqa: BLE001
            continue
        if not isinstance(d, dict):
            continue
        w = d.get("win30")
        if not isinstance(w, dict) or d.get("page") not in (None, "gajjala"):
            continue
        if w.get("final") is not True or w.get("measured") is not True or _f(w.get("min_pct")) != _f(min_pct):
            continue
        rid = d.get("ring_id") or w.get("ring_id")
        if not rid or w.get("label") not in ("winner", "loser"):
            continue
        out[rid] = {"passed": w["label"] == "winner", "run_pct": _f(w.get("run_pct")), "file": str(p)}
    return out


def extract(out: Path, mh: Path, sf: Path, replays: Path) -> dict:
    sys.path.insert(0, str(mh))
    import mh_dump_rings as MD                                  # the 11-28 study's row reader (one engine)
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import gg_like_track as GT
    from chart_maps.gajjala import ledger as L
    from chart_maps.gajjala import store as ST
    from chart_maps.gajjala import variant as V
    from chart_maps.gajjala_watch import constants as WC
    from chart_maps.gajjala_watch import runseat as RS
    from sepa.symbols import for_massive

    sessions = market_days(WIN_FROM, WIN_TO)
    st = ST.for_variant(V.GG5)
    pr = MD.page_rows(sessions, st, V.GG5, V.GG5.key)
    rows = pr["rows"]
    gg_like = {}
    for r in L.rows_for(sessions, st, variant=V.GG5):
        gg_like[r["id"]] = r.get("gg_like")
    db = _mongo()
    days = [s.isoformat() for s in sessions]
    pots = defaultdict(list)
    for d in db.gajjala_potentials.find({"date": {"$in": days}},
                                        {"date": 1, "symbol": 1, "setup": 1, "first_tells": 1, "promo": 1}):
        pots[(d["date"], str(d.get("symbol")).upper())].append(d)
    alerts = {}
    for d in db.gajjala_alerts.find({"date": {"$in": days}, "_id": {"$regex": "^GG:"}},
                                    {"risk_pct": 1, "gg_like": 1, "run_base_n": 1}):
        alerts[d["_id"]] = d
    scans = {}
    for d in db.gajjala_scan.find({"date": {"$in": days}},
                                  {"date": 1, "symbol": 1, "first_qualified_at": 1, "held": 1, "last": 1}):
        last = d.get("last") or {}
        scans[(d["date"], str(d["symbol"]).upper())] = {
            "date": d["date"], "symbol": str(d["symbol"]).upper(), "first_qualified_at": _iso_dt(d.get("first_qualified_at")),
            "held": d.get("held"), "type": last.get("type"), "source": last.get("source"), "src": "mongo"}
    try:
        mh_scan = _read(mh / "out" / "rings.json").get("scan") or []
    except Exception:                                           # noqa: BLE001
        mh_scan = []
    for s in mh_scan:
        k = (s["date"], str(s["symbol"]).upper())
        if k not in scans:
            scans[k] = {"date": s["date"], "symbol": k[1], "first_qualified_at": s.get("first_qualified_at"),
                        "held": s.get("held"), "type": None, "source": None, "src": "mh_rings"}
    si = {}
    for d in db.short_interest_latest.find({}, {"symbol": 1, "settlement_date": 1, "short_interest": 1,
                                               "prev_settlement_date": 1, "prev_short_interest": 1,
                                               "float_shares": 1}):
        si[str(d.get("symbol")).upper()] = {k: d.get(k) for k in ("settlement_date", "short_interest",
                                                                  "prev_settlement_date", "prev_short_interest",
                                                                  "float_shares")}
    side = _sidecars(replays / "videos", WC.RUNNERS_SEAT_APLUS_PCT)

    rings, ap = [], []
    for r in rows:
        at = _t(r.get("at_utc"))
        pdy = RS.play_day(_d(r["date"]), at) if at is not None else _d(r["date"])
        rings.append({"symbol": str(r["symbol"]).upper(), "date": r["date"], "kind": r["kind"], "line": r["line"],
                      "at_utc": _iso_dt(at), "play_day": pdy.isoformat()})
        if r["kind"] != L.KINDS[1]:
            continue
        ap.append((r, at, pdy))
    setup_rank = {s: i for i, s in enumerate(GC.SETUPS)}
    units, shadow, later = [], 0, Counter()
    by_nd = defaultdict(list)
    for r, at, pdy in ap:
        if r["line"] != L.LINES[0]:
            shadow += 1
            continue
        by_nd[(str(r["symbol"]).upper(), pdy)].append((r, at))
    all_rows = []
    for (sym, pdy), lst in sorted(by_nd.items(), key=lambda x: (x[0][1], x[0][0])):
        lst.sort(key=lambda x: (x[1] or datetime.max.replace(tzinfo=UTC), setup_rank.get(x[0]["setup"], 99)))
        for i, (r, at) in enumerate(lst):
            w = r.get("win30")
            stored = GT.win30_of({"win30": w}) if isinstance(w, dict) else None
            if stored is not None and _f((w or {}).get("min_pct")) != _f(WC.RUNNERS_SEAT_APLUS_PCT):
                stored = None
            sc = side.get(r["id"])
            alert = alerts.get(f"GG:{r['date']}|{sym}|{r['setup']}") or {}
            pl = pots.get((r["date"], sym)) or pots.get((pdy.isoformat(), sym)) or []
            pl.sort(key=lambda d: 0 if d.get("setup") == r["setup"] else 1)
            ft = (pl[0].get("first_tells") if pl else None) or {}
            promo = any(bool(d.get("promo")) for d in pl)
            scd = scans.get((pdy.isoformat(), sym)) or scans.get((r["date"], sym)) or {}
            ggl = gg_like.get(r["id"]) or alert.get("gg_like")
            rec = {
                "uid": f"G|{sym}|{pdy.isoformat()}", "cohort": "G", "id": r["id"], "symbol": sym,
                "msym": for_massive(sym), "D": pdy.isoformat(), "ring_date": r["date"], "at_utc": _iso_dt(at),
                "t_star": _iso_dt(RS.measure_start(pdy, at)) if at is not None else None,
                "rang": r.get("rang"), "setup": r.get("setup"), "trigger": r.get("trigger"), "stop": r.get("stop"),
                "r": r.get("r"), "r_pct": r.get("r_pct"), "thin": r.get("thin"), "plan": r.get("plan"),
                "price_at_alert": r.get("price_at_alert"), "same": r.get("same"), "next": r.get("next"),
                "stored_label": stored, "stored_run_pct": _f((w or {}).get("run_pct")) if stored is not None else None,
                "sidecar_label": sc["passed"] if sc else None, "sidecar_run_pct": sc["run_pct"] if sc else None,
                "gg_like": _gg_like_word(ggl), "risk_pct": _f(alert.get("risk_pct")),
                "run_base_n": r.get("run_base_n") if r.get("run_base_n") is not None else alert.get("run_base_n"),
                "float_shares": _f(ft.get("float_shares")), "halts_n": ft.get("halts_n"),
                "prior_max_change_pct": _f(ft.get("prior_max_change_pct")), "ah_move_pct": _f(ft.get("ah_move_pct")),
                "promo": bool(promo or scd.get("source") == "promo"), "trader": r.get("trader"),
                "rank_in_day": i, "n_rings_day": len(lst)}
            all_rows.append(rec)
            if i == 0:
                units.append(rec)
            else:
                later[sym] += 1
    # 🎓 S
    oc = _read(sf / "study_out" / "outcomes.json")
    man = _read(sf / "study_out" / "manifest.json")
    arow = {(r["symbol"], r["day2"]): r for r in oc["rows"]
            if r["arm"] == "A" and r["rule"] == "s3_partials" and r.get("variant") is None}
    mu = {(u["symbol"], u["day2"]): u for u in man["units"]}
    s_units = []
    for (sym, d2), r in sorted(arow.items(), key=lambda x: (x[0][1], x[0][0])):
        u = mu[(sym, d2)]
        s_units.append({"uid": f"S|{sym}|{d2}", "cohort": "S", "symbol": sym, "msym": for_massive(sym), "D": d2,
                        "day1": u["day1"], "row": u["row"], "cell": r["cell"], "band": r["band"], "holds": u["holds"],
                        "type": u.get("type"), "sf_net": r["net"], "sf_gross": r["gross"], "sf_metric": r["metric"],
                        "sf_stopped": r["stopped"], "sf_gain_pct": r.get("gain_pct")})
    s_pool = []
    for u in man["units"]:
        if u.get("excluded") or (u["symbol"], u["day2"]) in arow:
            continue
        s_pool.append({"symbol": u["symbol"], "day1": u["day1"], "day2": u["day2"], "band": u["band"],
                       "month": u["month"], "row": u["row"], "held": bool(u["holds"].get("open_high")),
                       "type": u.get("type")})
    types = {}
    for u in man["units"]:
        if u.get("type"):
            types[u["symbol"]] = u["type"]
    for k, s in scans.items():
        if s.get("type"):
            types[k[1]] = s["type"]
    precount = _read(sf / "study_out" / "precount.json")
    res = {"made": datetime.now(UTC).isoformat(), "sessions": days, "g_units": units, "g_rows": all_rows,
           "g_shadow_rows": shadow, "g_later_rings": dict(later), "rings": rings, "scans": list(scans.values()),
           "s_units": s_units, "s_pool": s_pool, "sf_tercile_cuts": precount.get("tercile_cuts"), "types": types,
           "si": si, "n_sidecars": len(side),
           "counts": {"g_rows_live": len(all_rows), "g_units": len(units), "g_shadow_rows": shadow,
                      "s_units": len(s_units), "s_pool": len(s_pool), "scan_docs": len(scans),
                      "stored_labels": sum(1 for r in all_rows if r["stored_label"] is not None),
                      "sidecar_labels": sum(1 for r in all_rows if r["sidecar_label"] is not None)}}
    _write(out / "data" / "manifest.json", res)
    return res["counts"]


def _iso_dt(v) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=UTC)).astimezone(UTC).isoformat()
    t = _t(v)
    return t.astimezone(UTC).isoformat() if t else None


def _gg_like_word(g) -> Optional[str]:
    if g is None:
        return None
    if isinstance(g, dict):
        for k in ("verdict", "word", "state", "like", "label"):
            if isinstance(g.get(k), (str, bool)):
                return str(g[k])
        return "dict"
    return str(g)


# ══ STAGE 2: fetch ═════════════════════════════════════════════════════════════════════════════════════════════════
class Store:
    """File cache: grouped/<D>_raw.json (read-through /sfcache first) · splits_r/<SYM>.json (with ratios) ·
    min/<SYM>/<D0>_<D1>.json (raw 1-minute, pre + RTH + AH). A failed fetch is never written."""

    def __init__(self, root: Path, sfcache: Optional[Path], offline: bool = False):
        self.root, self.sfc, self.offline = Path(root), (Path(sfcache) if sfcache else None), offline
        self.calls, self.fails = Counter(), Counter()
        self._lru: dict = {}

    LRU_N = 24

    def grouped_path(self, d: date) -> Optional[Path]:
        for base in ([self.sfc] if self.sfc else []) + [self.root]:
            p = base / "grouped" / f"{_iso(d)}_raw.json"
            if p.exists():
                return p
        return None

    def grouped(self, d: date) -> Optional[dict]:
        k = _iso(d)
        if k in self._lru:
            return self._lru[k]
        p = self.grouped_path(d)
        if p is not None:
            obj = _read(p)
            self._lru[k] = obj
            while len(self._lru) > self.LRU_N:
                self._lru.pop(next(iter(self._lru)))
            return obj
        if self.offline:
            return None
        from chart_maps.stockfessor import nightly as N
        self.calls["grouped"] += 1
        got = N.fetch_grouped_day(d, adjusted=False)
        if not got:
            self.fails["grouped"] += 1
            return None
        obj = {k: list(v) for k, v in got.items()}
        _write(self.root / "grouped" / f"{_iso(d)}_raw.json", obj)
        return obj

    def splits(self, sym: str) -> Optional[list]:
        p = self.root / "splits_r" / f"{sym}.json"
        if p.exists():
            return _read(p)["rows"]
        if self.offline:
            return None
        from chart_maps import drop10_tab
        self.calls["splits"] += 1
        try:
            got = drop10_tab.fetch_splits_strict(sym, SPLITS_SINCE)
        except Exception as exc:                                # noqa: BLE001 — the type only (the URL carries the key)
            self.fails["splits:" + type(exc).__name__] += 1
            return None
        rows = [{"execution_date": str(r.get("execution_date") or "")[:10], "split_from": r.get("split_from"),
                 "split_to": r.get("split_to")} for r in (got or []) if isinstance(r, dict)]
        _write(p, {"fetched_at": _iso(now_et().date()), "rows": rows})
        return rows

    def minutes_path(self, sym: str, a: date, b: date) -> Path:
        return self.root / "min" / sym / f"{_iso(a)}_{_iso(b)}.json"

    def minutes(self, sym: str, msym: str, a: date, b: date) -> Optional[list]:
        p = self.minutes_path(sym, a, b)
        if p.exists():
            return _read(p)["rows"]
        if self.offline:
            return None
        from daytrading import data as DT
        from scripts.stockfessor_study import _df_to_rows
        self.calls["minutes"] += 1
        try:
            df = DT._fetch_massive_minute(msym, a, b, adjusted=False)
        except Exception as exc:                                # noqa: BLE001
            self.fails["minutes:" + type(exc).__name__] += 1
            return None
        if df is None or getattr(df, "empty", True):
            if df is None and DT.last_fetch_failed():
                self.fails["minutes_failed"] += 1
                return None
            self.fails["minutes_empty"] += 1
            _write(p, {"fetched_at": _iso(now_et().date()), "rows": [], "empty": True})
            return []
        df = DT._filter_sessions(df, True, True)
        rows = _df_to_rows(df)
        _write(p, {"fetched_at": _iso(now_et().date()), "rows": rows})
        return rows


def scan_rule_factory():
    from chart_maps.gajjala import constants as GC
    up = 1 + GC.SCAN_MIN_CHANGE_PCT / 100.0

    def rule(prev_c, h, v) -> bool:
        if not prev_c or prev_c <= 0:
            return False
        lvl = prev_c * up
        return GC.SCAN_MIN_PRICE <= lvl <= GC.SCAN_MAX_PRICE and v >= GC.SCAN_MIN_VOLUME and h >= lvl
    return rule


def type_ok(sym: str, types: dict) -> bool:
    from chart_maps.gajjala import constants as GC
    t = types.get(sym)
    if t is None:
        return GC.SCAN_UNKNOWN_TYPE_POLICY == "list"
    return t in GC.SCAN_INSTRUMENT_TYPES


def build_pools(store: Store, days: list, types: dict) -> Tuple[dict, list]:
    """C2 / U pool per day: grouped raw D with prev close (raw D−1) passing the scanner numbers on day bars."""
    rule = scan_rule_factory()
    pools, missing = {}, []
    prev = None
    for d in days:
        g = store.grouped(d)
        if g is None:
            missing.append(_iso(d))
            prev = None
            continue
        if prev is not None:
            rows = []
            for s, b in g.items():
                p = prev.get(s)
                if p is None:
                    continue
                pc = p[3]
                if rule(pc, b[1], b[4]) and type_ok(s, types):
                    rows.append([s, pc, b[0], b[1], b[2], b[3], b[4]])
            pools[_iso(d)] = rows
        prev = g
    return pools, missing


def _px_at(bars: list, t_star: datetime) -> Optional[float]:
    seen = [b for b in bars if b[0] + timedelta(minutes=1) <= t_star]
    if not seen or seen[-1][0] < t_star - timedelta(minutes=FIVE + 1):
        return None
    return seen[-1][4]


def c1_vector(bars_D: list, t_star: datetime, prev_close: Optional[float]) -> Optional[tuple]:
    """(ln price at t*, % vs prior close at t*, ln dollar volume to t*) — the 11-28 design §3.6 match vector."""
    p = _px_at(bars_D, t_star)
    pc = _f(prev_close)
    if p is None or not pc or p <= 0:
        return None
    dv = sum(b[5] * b[4] for b in bars_D if b[0] + timedelta(minutes=1) <= t_star)
    if dv <= 0:
        return None
    return (math.log(p), (p / pc - 1) * 100, math.log(dv))


def c1_eligible(scan: dict, unit_sym: str, t_star: datetime, rung_at: List[datetime]) -> bool:
    """Listed (first_qualified_at ≤ t*), not the unit's name, no ring (A+ or 🧠) at or before t*."""
    if scan.get("symbol") == unit_sym:
        return False
    fq = _t(scan.get("first_qualified_at"))
    if fq is None or fq > t_star:
        return False
    return not any(t is not None and t <= t_star for t in rung_at)


def nearest(vec: tuple, cands: List[Tuple[str, tuple]], sds: tuple, used: set, k: int = 1) -> list:
    sc = []
    for key, v in cands:
        if key in used:
            continue
        dist = math.sqrt(sum(((a - b) / s) ** 2 for a, b, s in zip(vec, v, sds) if s))
        sc.append((dist, key))
    sc.sort()
    return [k_ for _, k_ in sc[:k]]


def fetch(out: Path, store: Store) -> dict:
    refuse_check()
    man = _read(out / "data" / "manifest.json")
    t0 = time.monotonic()
    all_days = market_days(GROUPED_FROM, WIN_TO)
    cal = Cal(all_days)
    log.info("grouped: %d days", len(all_days))
    pools, missing = build_pools(store, all_days, man["types"])
    _write(out / "data" / "pools.json", pools)
    log.info("pools built (%d days, %d missing) in %.0fs", len(pools), len(missing), time.monotonic() - t0)

    def rng_of(D: date) -> Tuple[date, date]:
        a = cal.shift(D, -MIN_BACK) or D
        b = cal.shift(D, MIN_FWD) or WIN_TO
        return a, min(b, WIN_TO)

    jobs = []
    for u in man["g_units"] + man["s_units"]:
        a, b = rng_of(_d(u["D"]))
        jobs.append((u["symbol"], u["msym"], a, b))
    _run_minutes(store, jobs)
    log.info("unit minutes done %.0fs", time.monotonic() - t0)

    # C1 candidates: listings of D (eligible at t*), D-only minutes
    rings_by_sym = defaultdict(list)
    for r in man["rings"]:
        rings_by_sym[r["symbol"]].append(r)
    scans_by_day = defaultdict(list)
    for s in man["scans"]:
        scans_by_day[s["date"]].append(s)
    from sepa.symbols import for_massive
    cand_jobs, cand_of = set(), {}
    for u in man["g_units"]:
        ts = _t(u["t_star"])
        if ts is None:
            continue
        D = u["D"]
        cs = []
        for s in scans_by_day.get(D, []):
            rung = [_t(r["at_utc"]) for r in rings_by_sym.get(s["symbol"], []) if r["play_day"] == D or r["date"] == D]
            if c1_eligible(s, u["symbol"], ts, rung):
                cs.append(s["symbol"])
        cand_of[u["uid"]] = cs
        for c in cs:
            cand_jobs.add((c, for_massive(c), _d(D), _d(D)))
    _run_minutes(store, sorted(cand_jobs))
    log.info("C1 candidate minutes done (%d) %.0fs", len(cand_jobs), time.monotonic() - t0)

    # C1 match (outcome-blind): vectors at t*, pooled SDs, NN without replacement within a date in t* order
    prev_close_raw = {}

    def pc_raw(sym, D):
        k = (sym, D)
        if k not in prev_close_raw:
            p = cal.shift(_d(D), -1)
            g = store.grouped(p) if p else None
            b = (g or {}).get(sym)
            prev_close_raw[k] = b[3] if b else None
        return prev_close_raw[k]

    uvec, cvec = {}, {}
    for u in man["g_units"]:
        ts = _t(u["t_star"])
        if ts is None or u["uid"] not in cand_of:
            continue
        a, b = rng_of(_d(u["D"]))
        bars = day_bars(rows_to_bars(store.minutes(u["symbol"], u["msym"], a, b) or []), _d(u["D"]))
        v = c1_vector(bars, ts, pc_raw(u["symbol"], u["D"]))
        if v is not None:
            uvec[u["uid"]] = v
        for c in cand_of[u["uid"]]:
            cb = rows_to_bars(store.minutes(c, for_massive(c), _d(u["D"]), _d(u["D"])) or [])
            cv = c1_vector(cb, ts, pc_raw(c, u["D"]))
            if cv is not None:
                cvec[(u["uid"], c)] = cv
    allv = list(uvec.values()) + list(cvec.values())
    sds = tuple(float(np.std([v[i] for v in allv], ddof=1)) if len(allv) > 2 else 1.0 for i in range(3))
    twins, used_by_date, reuse = {}, defaultdict(set), Counter()
    for u in sorted(man["g_units"], key=lambda x: x["t_star"] or ""):
        v = uvec.get(u["uid"])
        if v is None:
            twins[u["uid"]] = {"twin": None, "why": "unmatched_no_listing" if not cand_of.get(u["uid"]) else "no_vector"}
            continue
        band = v[0] >= 0                                       # ln(px) ≥ 0  ⇔  px ≥ $1
        cands = [(c, cvec[(u["uid"], c)]) for c in cand_of[u["uid"]] if (u["uid"], c) in cvec
                 and (cvec[(u["uid"], c)][0] >= 0) == band]
        pick = nearest(v, cands, sds, used_by_date[u["D"]], 1)
        if not pick:
            twins[u["uid"]] = {"twin": None, "why": "no_eligible"}
            continue
        used_by_date[u["D"]].add(pick[0])
        reuse[pick[0]] += 1
        twins[u["uid"]] = {"twin": pick[0], "why": "", "vec_unit": v, "vec_twin": cvec[(u["uid"], pick[0])]}
    tw_jobs = []
    for uid, t in twins.items():
        if t["twin"]:
            D = _d(uid.split("|")[2])
            a, b = rng_of(D)
            tw_jobs.append((t["twin"], for_massive(t["twin"]), a, b))
    _run_minutes(store, tw_jobs)

    # C2 (G, daily, outcome-tainted) — same band, nearest on (ln prior close, high_D/prior − 1), 3 per unit
    ring_names_by_day = defaultdict(set)
    for r in man["rings"]:
        ring_names_by_day[r["play_day"]].add(r["symbol"])
        ring_names_by_day[r["date"]].add(r["symbol"])
    c2, c2_used = {}, defaultdict(set)
    for u in sorted(man["g_units"], key=lambda x: (x["D"], x["symbol"])):
        D = u["D"]
        pc = pc_raw(u["symbol"], D)
        g = store.grouped(_d(D)) or {}
        ub = g.get(u["symbol"])
        if not pc or ub is None:
            c2[u["uid"]] = []
            continue
        v = (math.log(pc), ub[1] / pc - 1)
        pool = [r for r in pools.get(D, []) if r[0] not in ring_names_by_day[D] and r[0] != u["symbol"]
                and ((r[1] >= 1) == (pc >= 1))]
        cands = [(r[0], (math.log(r[1]), r[3] / r[1] - 1)) for r in pool if r[1] > 0]
        pv = [c[1] for c in cands]
        s2 = tuple(float(np.std([x[i] for x in pv], ddof=1)) if len(pv) > 2 else 1.0 for i in range(2))
        pick = nearest(v, cands, s2, c2_used[D], CTRL_PER_UNIT + 2)
        c2_used[D].update(pick[:CTRL_PER_UNIT])
        c2[u["uid"]] = pick
    # S-ctrl — same SF cell, nearest on (ln day-1 close, day-1 run %), same day 1 preferred
    from scripts.stockfessor_study import cell_of
    cuts = man["sf_tercile_cuts"]
    pool_cells = defaultdict(list)
    for p in man["s_pool"]:
        p["cell"] = cell_of({"month": p["month"], "band": p["band"], "row": p["row"]}, cuts)
        pool_cells[p["cell"]].append(p)
    sctrl, s_used = {}, defaultdict(set)
    allp = [(math.log(p["row"]["c"]), p["row"]["run_pct"]) for p in man["s_pool"] if p["row"]["c"] > 0]
    ss = tuple(float(np.std([x[i] for x in allp], ddof=1)) for i in range(2))
    for u in man["s_units"]:
        v = (math.log(u["row"]["c"]), u["row"]["run_pct"])
        best = []
        for p in pool_cells.get(u["cell"], []):
            key = f"{p['symbol']}|{p['day2']}"
            if key in s_used[p["day2"]]:
                continue
            dist = math.sqrt(((v[0] - math.log(p["row"]["c"])) / ss[0]) ** 2 + ((v[1] - p["row"]["run_pct"]) / ss[1]) ** 2)
            dist += 0 if p["day1"] == u["day1"] else DUMMY_FAR
            best.append((dist, key, p))
        best.sort(key=lambda x: x[0])
        sel = best[:CTRL_PER_UNIT]
        for _, key, p in sel:
            s_used[p["day2"]].add(key)
        sctrl[u["uid"]] = [{"symbol": p["symbol"], "day1": p["day1"], "day2": p["day2"], "row": p["row"],
                            "same_day1": p["day1"] == u["day1"], "held": p["held"]} for _, _, p in sel]
    # splits (ratios) for every name that needs an adjusted daily series
    names = {u["symbol"] for u in man["g_units"]} | {u["symbol"] for u in man["s_units"]}
    names |= {t["twin"] for t in twins.values() if t["twin"]}
    names |= {s for v in c2.values() for s in v}
    names |= {c["symbol"] for v in sctrl.values() for c in v}
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(store.splits, sorted(names)))
    ctr = {"twins": twins, "twin_sds": sds, "twin_reuse": {k: v for k, v in reuse.items() if v > 1},
           "c1_candidates": {k: len(v) for k, v in cand_of.items()}, "c2": c2, "sctrl": sctrl}
    _write(out / "data" / "controls.json", ctr)
    fj = {"calls": dict(store.calls), "fails": dict(store.fails), "grouped_missing": missing, "names_split": len(names),
          "secs": round(time.monotonic() - t0, 1)}
    _write(out / "data" / "fetch.json", fj)
    return fj


def _run_minutes(store: Store, jobs) -> None:
    def one(j):
        refuse_check()
        sym, msym, a, b = j
        store.minutes(sym, msym, a, b)
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(one, list(jobs)))


# ══ STAGE 3: features (labels + parity + features + outcomes) ══════════════════════════════════════════════════════
class Panel:
    """Adjusted daily series per name, built from raw grouped files + the name's split list (one basis)."""

    def __init__(self, store: Store, days: list):
        self.store, self.days = store, days
        self._raw = defaultdict(dict)
        self._need = set()
        self._g = {}

    def load(self, names: set) -> None:
        self._need |= set(names)
        for d in self.days:
            g = self.store.grouped(d)
            if g is None:
                continue
            for s in names:
                b = g.get(s)
                if b:
                    self._raw[s][d] = tuple(float(x) for x in b[:5])

    def raw(self, s: str) -> Dict[date, tuple]:
        return self._raw.get(s, {})

    def adj(self, s: str) -> Tuple[Dict[date, tuple], Optional[list]]:
        sp = self.store.splits(s)
        return adjust_daily(self.raw(s), sp or []), sp


def features(out: Path, store: Store, sfcache: Optional[Path], sf: Path) -> dict:
    refuse_check()
    from chart_maps.gajjala import ledger as L
    from chart_maps.gajjala_watch import constants as WC
    from chart_maps.gajjala_watch import runseat as RS
    from chart_maps.stockfessor import rules as SFR
    from sepa.symbols import for_massive
    man = _read(out / "data" / "manifest.json")
    ctr = _read(out / "data" / "controls.json")
    pools = _read(out / "data" / "pools.json")
    WIN = WC.RUNNERS_SEAT_APLUS_PCT
    all_days = market_days(GROUPED_FROM, WIN_TO)
    cal = Cal(all_days)
    last_day = all_days[-1]
    names = {u["symbol"] for u in man["g_units"]} | {u["symbol"] for u in man["s_units"]}
    names |= {t["twin"] for t in ctr["twins"].values() if t["twin"]}
    names |= {s for v in ctr["c2"].values() for s in v}
    names |= {c["symbol"] for v in ctr["sctrl"].values() for c in v}
    names |= {"SPY", "QQQ", "IWM"}
    panel = Panel(store, all_days)
    panel.load(names)
    rule = scan_rule_factory()
    mkt = market_features(panel, cal, pools)

    def rng_of(D):
        a = cal.shift(D, -MIN_BACK) or D
        b = cal.shift(D, MIN_FWD) or WIN_TO
        return a, min(b, WIN_TO)

    rows, parity_rows, why = [], [], Counter()
    # ── G labels + parity (every live row that has a stored or sidecar label) ──
    bars_cache = {}

    def unit_bars(sym, msym, D):
        k = (sym, D)
        if k not in bars_cache:
            a, b = rng_of(D)
            bars_cache[k] = rows_to_bars(store.minutes(sym, msym, a, b) or [])
        return bars_cache[k]

    def bars1_of(bars):
        return [(b[0], b[1], b[2], b[3], b[4]) for b in bars]

    for r in man["g_rows"]:
        D = _d(r["D"])
        at = _t(r["at_utc"])
        bars = unit_bars(r["symbol"], r["msym"], D)
        comp = RS.from_trigger(bars1_of(bars), D, at, r["trigger"]) if at is not None else None
        r["_computed"] = comp
        ref = r["stored_label"] if r["stored_label"] is not None else r["sidecar_label"]
        ref_run = r["stored_run_pct"] if r["stored_label"] is not None else r["sidecar_run_pct"]
        if ref is not None:
            parity_rows.append({"id": r["id"], "src": "stored" if r["stored_label"] is not None else "sidecar",
                                "ref_passed": ref, "ref_run_pct": ref_run,
                                "got_passed": (comp or {}).get("passed") if (comp or {}).get("measured") else None,
                                "got_run_pct": (comp or {}).get("run_pct"), "why": (comp or {}).get("why")})
    misses = parity_check(parity_rows)
    _write(out / "data" / "parity_g.json", {"n_checked": len(parity_rows), "misses": misses})
    if misses and not os.environ.get("APLUSPAT_PARITY_REPORT_ONLY"):
        raise ParityStop(f"G label parity RED: {len(misses)} of {len(parity_rows)} rows disagree (data/parity_g.json)")

    # ── S entries (setup.read offline on the SF cache) + parity ──
    s_entries, s_par = s_entries_offline(man, sfcache, sf)
    _write(out / "data" / "parity_s.json", s_par)
    if s_par["misses"] and not os.environ.get("APLUSPAT_PARITY_REPORT_ONLY"):
        raise ParityStop(f"S parity RED: {len(s_par['misses'])} of {s_par['n']} (data/parity_s.json)")

    prior_aplus = defaultdict(list)
    for u in man["g_units"]:
        prior_aplus[u["symbol"]].append(_d(u["D"]))

    # ── G units ──
    for u in man["g_units"]:
        D = _d(u["D"])
        rec = base_rec(u, "G")
        ts = _t(u["t_star"])
        at = _t(u["at_utc"])
        bars = unit_bars(u["symbol"], u["msym"], D)
        comp = next((r["_computed"] for r in man["g_rows"] if r["id"] == u["id"]), None)
        lab, src = choose_label(u["stored_label"], u["sidecar_label"], comp)
        trig = _f(u["trigger"])
        # scale gate on the fresh bars (30 min before the ring)
        sg = scale_gate(bars, at, trig)
        if sg is False:
            lab, src = None, "split_scale"
        rec.update(label=("W" if lab else "L") if lab is not None else None, label_source=src,
                   run_pct_engine=(comp or {}).get("run_pct"), t_star=u["t_star"], rang=u["rang"],
                   setup=u["setup"], r_pct=_f(u["r_pct"]), gg_like=u["gg_like"], risk_pct=u["risk_pct"],
                   run_base_n=u["run_base_n"], float_m=(u["float_shares"] / 1e6 if u["float_shares"] else None),
                   halts_before=(int((u["halts_n"] or 0) > 0) if (u["halts_n"] is not None or u["float_shares"]) else None),
                   promo_add=int(bool(u["promo"])), n_rings_day=u["n_rings_day"],
                   prior_aplus_20=sum(1 for d in prior_aplus[u["symbol"]] if d < D and cal.ix.get(D, 0) - cal.ix.get(d, -999) <= 20),
                   base_px=trig, stop_px=_f(u["stop"]))
        fill = (u.get("same") or {}).get("fill_px")
        rec["fill_px"] = _f(fill)
        rec["same_outcome"] = (u.get("same") or {}).get("outcome") or (u.get("same") or {}).get("entry")
        fill_and_outcomes(rec, panel, cal, D, ts, bars, trig, _f(u["stop"]),
                          (_f(fill) + _f(u["r"])) if _f(fill) and _f(u["r"]) else None, _f(fill), WIN, last_day,
                          mkt, rule, man, same=u.get("same"), r_pct=_f(u["r_pct"]))
        rows.append(rec)
        # C1 twin
        tw = ctr["twins"].get(u["uid"]) or {}
        if tw.get("twin"):
            c = tw["twin"]
            a, b = rng_of(D)
            cb = rows_to_bars(store.minutes(c, for_massive(c), a, b) or [])
            cbD = day_bars(cb, D)
            px = _px_at(cbD, ts)
            crec = {"uid": f"C1|{c}|{u['D']}|{u['symbol']}", "cohort": "C1", "of": u["uid"], "symbol": c, "D": u["D"],
                    "label": "C", "label_source": "control", "t_star": u["t_star"], "rang": u["rang"],
                    "setup": u["setup"], "base_px": px, "split": rec["split"]}
            if px:
                stop_c = px * (1 - (_f(u["r_pct"]) or 0) / 100) if _f(u["r_pct"]) else None
                fill_and_outcomes(crec, panel, cal, D, ts, cb, px, stop_c, None, px, WIN, last_day, mkt, rule, man)
            rows.append(crec)
        # C2
        for c in ctr["c2"].get(u["uid"], [])[:CTRL_PER_UNIT + 2]:
            if sum(1 for x in rows if x.get("of") == u["uid"] and x["cohort"] == "C2") >= CTRL_PER_UNIT:
                break
            adj, sp = panel.adj(c)
            if split_between(sp or [], cal.shift(D, -2) or D, D):
                why["c2_split_on_D"] += 1
                continue
            crec = {"uid": f"C2|{c}|{u['D']}|{u['symbol']}", "cohort": "C2", "of": u["uid"], "symbol": c,
                    "D": u["D"], "label": "C", "label_source": "control_tainted"}
            daily_block(crec, panel, cal, D, rule, mkt, c)
            rb = panel.raw(c).get(D)
            if rb:
                ob = rb[0]
                crec["base_px"] = ob
                F = split_factor_after(sp or [], D)
                crec.update(daily_forward(adj, cal, D, ob * F, last_day))
            rows.append(crec)
    # ── S units ──
    for u in man["s_units"]:
        D = _d(u["D"])
        rec = base_rec(u, "S")
        ent = s_entries.get(u["uid"]) or {}
        bars = unit_bars(u["symbol"], u["msym"], D)
        bD = day_bars(bars, D)
        e_t = _t(ent.get("entry_t"))
        e_px = _f(ent.get("entry_px"))
        k = raw_over_cache(bD, ent.get("cache_bars") or [])
        e_raw = e_px * k if e_px and k else None
        rec.update(t_star=_iso_dt(e_t), entry_px_cache=e_px, entry_px_raw=e_raw, raw_over_cache=k,
                   sf_level=_f(ent.get("level")), sf_day1_gain_pct=_f(u["row"].get("run_pct")),
                   sf_gain_at_entry=_f(ent.get("gain_pct")), sf_w52=ent.get("w52"), sf_metric=u["sf_metric"],
                   sf_net_parity=u["sf_net"], base_px=e_raw, fill_px=e_raw, setup="sf_A", rang="rth")
        lab = None
        if e_t is not None and e_raw:
            from daytrading.data import ET_AFTERHOURS_CLOSE
            start = e_t + L.SETTLE
            end = datetime.combine(D, ET_AFTERHOURS_CLOSE, tzinfo=ET).astimezone(UTC)
            hits = [b for b in bD if start <= b[0] < end]
            lab = (any(RS.reaches(b[2], e_raw, WIN) for b in hits)) if hits else None
        rec["label"] = ("W" if lab else "L") if lab is not None else None
        rec["label_source"] = "computed_his_bar_on_entry" if lab is not None else "unmeasurable"
        stop = e_raw * (1 - SFR.SF_STOP_PCT / 100) if e_raw else None
        one_r = e_raw * (1 + SFR.SF_STOP_PCT / 100) if e_raw else None
        if e_t is not None and e_raw:
            fill_and_outcomes(rec, panel, cal, D, e_t, bars, e_raw, stop, one_r, e_raw, WIN, last_day, mkt, rule, man)
        rows.append(rec)
        for c in ctr["sctrl"].get(u["uid"], []):
            crec = {"uid": f"SC|{c['symbol']}|{c['day2']}|{u['symbol']}", "cohort": "SC", "of": u["uid"],
                    "symbol": c["symbol"], "D": c["day2"], "label": "C", "label_source": "control",
                    "sf_day1_gain_pct": _f(c["row"].get("run_pct")), "same_day1": c["same_day1"]}
            Dc = _d(c["day2"])
            daily_block(crec, panel, cal, Dc, rule, mkt, c["symbol"])
            adj, sp = panel.adj(c["symbol"])
            rb = panel.raw(c["symbol"]).get(Dc)
            if rb:
                crec["base_px"] = rb[0]
                crec.update(daily_forward(adj, cal, Dc, rb[0] * split_factor_after(sp or [], Dc), last_day))
                # O7 (b) day-2 close from the open, as traded
                crec["net_b"] = net_raw(rb[0], rb[3])
            rows.append(crec)
    # IS / OOS split per cohort (spec §10.1): first ceil(2/3 N) distinct sessions of the cohort's units
    split = {}
    for coh in ("G", "S"):
        ss = sorted({r["D"] for r in rows if r["cohort"] == coh})
        n_is = math.ceil(len(ss) * 2 / 3)
        split[coh] = {"is_from": ss[0] if ss else None, "is_to": ss[n_is - 1] if ss else None,
                      "oos_from": ss[n_is] if len(ss) > n_is else None, "oos_to": ss[-1] if ss else None,
                      "n_sessions": len(ss), "n_is_sessions": n_is}
    for r in rows:
        coh = {"G": "G", "C1": "G", "C2": "G", "S": "S", "SC": "S"}[r["cohort"]]
        sp_ = split[coh]
        r["sample"] = "IS" if sp_["is_to"] and r["D"] <= sp_["is_to"] else "OOS"
        if r["cohort"] in ("C1", "C2", "SC"):
            parent = r["of"].split("|")[2]
            r["sample"] = "IS" if parent <= sp_["is_to"] else "OOS"
    write_csv(out / "data" / "features.csv", rows)
    lab = {"split": split, "why": dict(why), "parity_g": {"n": len(parity_rows), "misses": len(misses)},
           "parity_s": {"n": s_par["n"], "misses": len(s_par["misses"])},
           "counts": count_table(rows)}
    _write(out / "data" / "labels.json", lab)
    return lab


def count_table(rows: list) -> dict:
    c = defaultdict(Counter)
    for r in rows:
        c[r["cohort"]][f"{r.get('sample')}:{r.get('label')}"] += 1
        c[r["cohort"]]["all"] += 1
    return {k: dict(v) for k, v in c.items()}


def base_rec(u: dict, coh: str) -> dict:
    return {"uid": u["uid"], "cohort": coh, "symbol": u["symbol"], "D": u["D"]}


def scale_gate(bars: list, at: Optional[datetime], trig: Optional[float]) -> Optional[bool]:
    """Trigger within [½×, 2×] of the median 1-minute close of the 30 minutes before the ring; None = no bars."""
    if at is None or not trig:
        return None
    cl = [b[4] for b in bars if at - timedelta(minutes=30) <= b[0] < at]
    if not cl:
        return None
    m = float(np.median(cl))
    return SCALE_LO * m <= trig <= SCALE_HI * m


def raw_over_cache(raw_bars: list, cache_rows: list) -> Optional[float]:
    """Median raw / cache close over the minutes both hold (the SF cache is adjusted as of its fetch date)."""
    if not raw_bars or not cache_rows:
        return None
    cmap = {}
    for r in cache_rows:
        t = _t(r.get("ts"))
        c = _f(r.get("close"))
        if t is not None and c:
            cmap[t] = c
    ratios = [b[4] / cmap[b[0]] for b in raw_bars if b[0] in cmap and cmap[b[0]]]
    return float(np.median(ratios)) if ratios else None


def s_entries_offline(man: dict, sfcache: Optional[Path], sf: Path) -> Tuple[dict, dict]:
    """setup.read OFFLINE on the SF cache for the 114 arm-A name-days (exactly the SF study's outcomes loop), and the
    parity: net / gross under stockfessor.ledger must reproduce outcomes.json to 1e-9."""
    from chart_maps.gajjala import bars as GB
    from chart_maps.gajjala import ledger as LG
    from chart_maps.stockfessor import rules as SFR
    from chart_maps.stockfessor import setup as SU
    from scripts import stockfessor_study as SS
    sfm = _read(sf / "study_out" / "manifest.json")
    split_rows = sfm.get("split_rows") or {}
    cache = SS.Cache(sfcache, offline=True)
    out, misses = {}, []
    for u in man["s_units"]:
        sym, day2 = u["symbol"], _d(u["D"])
        sp = split_rows.get(sym)
        daily = cache.daily(sym, day2, sp)
        d1, w = (SU.day1_from(daily, day2, u["row"]) if daily is not None else (None, "no_daily"))
        rawdf = cache.minutes(sym, day2, sp)
        if d1 is None or rawdf is None or not len(rawdf):
            misses.append({"uid": u["uid"], "why": w or "no_bars"})
            continue
        now = datetime.combine(day2, dtime(23, 0), tzinfo=ET)
        frames = GB.build_frames(sym, day2, now, None, rawdf, rules=((SFR.SF_FRAME, GB.RULE_OF[SFR.SF_FRAME]),))
        bars1 = LG.bars_from_frame(rawdf)
        rd = SS.read_a(d1, frames, bars1)
        ent = SS._entry_of(rd)
        if ent is None:
            misses.append({"uid": u["uid"], "why": "no_entry"})
            continue
        g = SS.grade(ent[1], ent[0], bars1, day2, "s3_partials")
        if g is None or abs(g["net"] - u["sf_net"]) > 1e-9 or abs(g["gross"] - u["sf_gross"]) > 1e-9:
            misses.append({"uid": u["uid"], "why": "net_gross", "got": g and [g["net"], g["gross"]],
                           "want": [u["sf_net"], u["sf_gross"]]})
        p = Path(sfcache) / "minutes" / _iso(day2) / f"{sym}.json"
        out[u["uid"]] = {"entry_t": _iso_dt(ent[0]), "entry_px": ent[1], "level": rd.get("level"),
                         "gain_pct": rd.get("gain_pct"), "w52": rd.get("w52"),
                         "cache_bars": _read(p)["rows"] if p.exists() else []}
    return out, {"n": len(man["s_units"]), "misses": misses}


def market_features(panel: Panel, cal: Cal, pools: dict) -> dict:
    """Per session D: F33 iwm_trend, F34 qqq_d1 / qqq_gap, F35 spy_50dma, F36 hot_tape, F37 runner_climate."""
    from chart_maps.gajjala.constants import EMA_FAST, EMA_SLOW
    out = {}
    spy, qqq, iwm = panel.raw("SPY"), panel.raw("QQQ"), panel.raw("IWM")
    days = cal.days
    for i, D in enumerate(days):
        if i < 2:
            continue
        d1, d2 = days[i - 1], days[i - 2]
        f = {}
        ic = [iwm[d][3] for d in days[:i] if d in iwm]
        e9, e21 = _ema(ic, EMA_FAST), _ema(ic, EMA_SLOW)
        f["iwm_trend"] = int(e9 > e21) if e9 and e21 else None
        if d1 in qqq and d2 in qqq:
            f["qqq_d1"] = (qqq[d1][3] / qqq[d2][3] - 1) * 100
        if D in qqq and d1 in qqq:
            f["qqq_gap"] = (qqq[D][0] / qqq[d1][3] - 1) * 100
        sc = [spy[d][3] for d in days[:i] if d in spy]
        if len(sc) >= 50:
            f["spy_50dma"] = int(sc[-1] > float(np.mean(sc[-50:])))
        f["hot_tape"] = len(pools.get(_iso(d1), [])) if _iso(d1) in pools else None
        p2 = pools.get(_iso(d2))
        if p2:
            g1 = panel.store.grouped(d1) or {}
            rr = [g1[r[0]][3] / r[5] for r in p2 if r[0] in g1 and r[5]]
            f["runner_climate"] = (float(np.median(rr)) - 1) * 100 if rr else None
        out[D] = f
    return out


def daily_block(rec: dict, panel: Panel, cal: Cal, D: date, rule, mkt: dict, sym: str) -> None:
    adj, sp = panel.adj(sym)
    rec.update(daily_features(adj, D, rule))
    rec["split_unchecked"] = sp is None
    rec["rs_split_60"] = last_reverse_split(sp or [], D, cal)
    rec["has_rs_60"] = int(rec["rs_split_60"] is not None) if sp is not None else None
    a, b = cal.shift(D, -60) or D, cal.shift(D, DAILY_FWD) or WIN_TO
    rec["split_in_window"] = int(split_between(sp or [], a, b)) if sp is not None else None
    rec["dow"] = D.weekday()
    c1 = rec.get("close_d1")
    if c1 is not None:
        F = split_factor_after(sp or [], D)
        rec["price_band_ge1"] = int(c1 / F >= 1) if F else None
    rec.update(mkt.get(D, {}))


def fill_and_outcomes(rec, panel, cal, D, ts, bars, base, stop, one_r, entry, win_pct, last_day, mkt, rule, man,
                      same=None, r_pct=None) -> None:
    """Daily + minute features at t* and every outcome of one entity (G / S / C1)."""
    sym = rec["symbol"]
    daily_block(rec, panel, cal, D, rule, mkt, sym)
    adj, sp = panel.adj(sym)
    F = split_factor_after(sp or [], D)
    rec["split"] = bool(sp and split_between(sp, cal.shift(D, -1) or D, cal.shift(D, MIN_FWD) or D))
    bD = day_bars(bars, D)
    pc_adj = rec.get("close_d1")
    pc_raw = pc_adj / F if pc_adj and F else None
    adv_raw = rec["adv20"] * F if rec.get("adv20") and F else None
    fl = rec.get("float_m")
    mf = minute_features(bD, ts, pc_raw, adv_raw, fl * 1e6 if fl else None) if ts is not None else {}
    rec.update(mf)
    rec["t_bucket"] = t_bucket(ts) if ts is not None else None
    if not base or ts is None:
        return
    io = intraday_outcomes(bD, D, ts, base, stop, one_r, win_pct)
    rec.update(io)
    base_adj = base * F
    rec.update(daily_forward(adj, cal, D, base_adj, last_day))
    # D's high after t* belongs in the cumulative high (None when D+k is censored)
    for k in (1, 2, 3, 4, 5):
        hk, h0 = rec.get(f"hi_d{k}"), rec.get("hi_same_20")
        rec[f"hi_cum_{k}"] = None if hk is None else (hk if h0 is None else max(hk, h0))
    rec["md_winner"] = (int(rec["hi_d5"] >= win_pct) if rec.get("hi_d5") is not None else None)
    if stop:
        ds = daily_stop_by(adj, cal, D, stop * F, 5, last_day)
        rec["stop_by_d5"] = True if io.get("stop_same") else ds
    # O7 nets from the fill, on as-traded prices
    e = _f(entry)
    if not e:
        return
    d0 = (panel.raw(sym).get(D) or (None,) * 5)[3]
    rec["net_b"] = net_raw(e, d0) if d0 else None
    for k, key in ((1, "net_c"), (5, "net_d")):
        dk = cal.shift(D, k)
        if dk is None or dk > last_day:
            rec[key] = None
            continue
        raw = panel.raw(sym)
        have = [d for d in sorted(raw) if D < d <= dk]
        if not have:
            rec[key] = None
            continue
        x = raw[have[-1]][3]
        ratio = 1.0
        for s in sp or []:
            ex = str(s.get("execution_date") or "")[:10]
            if ex and D < _d(ex) <= have[-1]:
                ratio *= (_f(s.get("split_to")) or 1) / (_f(s.get("split_from")) or 1)
        rec[key] = net_raw(e, x, ratio)
        rec[f"{key}_gone"] = have[-1] < dk
    if same:
        rec["net_a"] = gg_same_net(same, e, stop)
    if r_pct:
        for key in ("net_a", "net_b", "net_c", "net_d"):
            if rec.get(key) is not None:
                rec[key.replace("net", "r")] = rec[key] / r_pct


def gg_same_net(same: dict, e: float, stop: Optional[float]) -> Optional[float]:
    """O7 (a) from the STORED same-session grade: win → its target; loss → the card stop; else the close_pct mark."""
    if not isinstance(same, dict) or same.get("entry") != "filled":
        return None
    o = same.get("outcome")
    if o == "win" and _f(same.get("target_px")):
        return net_raw(e, _f(same["target_px"]))
    if o == "loss" and stop:
        return net_raw(e, stop)
    cp = _f(same.get("close_pct"))
    return net_raw(e, e * (1 + cp / 100)) if cp is not None else None


FIRST_COLS = ("uid", "cohort", "of", "symbol", "D", "sample", "label", "label_source")


def write_csv(p: Path, rows: list) -> None:
    import csv
    keys = list(FIRST_COLS)
    for r in rows:
        for k in r:
            if k not in keys and not k.startswith("_") and k not in ("same", "next"):
                keys.append(k)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _cell(r.get(k)) for k in keys})


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, (list, dict)):
        return json.dumps(v, default=str)
    return v


def read_csv(p: Path) -> list:
    import csv
    out = []
    with open(p) as fh:
        for r in csv.DictReader(fh):
            out.append(r)
    return out


# ══ STAGE 4: paths ═════════════════════════════════════════════════════════════════════════════════════════════════
def paths(out: Path, store: Store) -> dict:
    refuse_check()
    from sepa.symbols import for_massive
    rows = read_csv(out / "data" / "features.csv")
    all_days = market_days(GROUPED_FROM, WIN_TO)
    cal = Cal(all_days)
    panel = Panel(store, all_days)
    panel.load({r["symbol"] for r in rows})
    res = {}
    for r in rows:
        D = _d(r["D"])
        adj, sp = panel.adj(r["symbol"])
        c1d = cal.shift(D, -1)
        c1 = adj.get(c1d, (None,) * 5)[3] if c1d else None
        rec = {"cohort": r["cohort"], "label": r["label"], "sample": r["sample"], "D": r["D"]}
        if c1:
            base_v = [adj[d][4] for d in (cal.shift(D, -k) for k in range(21, 61)) if d and d in adj]
            mv = float(np.median(base_v)) if len(base_v) >= 20 else None
            dl = []
            for k in range(-DAILY_BACK, DAILY_FWD + 1):
                dk = cal.shift(D, k)
                b = adj.get(dk) if dk else None
                if b is None or (dk and dk > WIN_TO):
                    dl.append(None)
                    continue
                dl.append([round(b[3] / c1, 5), round(b[1] / c1, 5), round(b[4] / mv, 4) if mv else None])
            rec["daily"] = dl
        bpx = _f(r.get("base_px"))
        if bpx and r["cohort"] in ("G", "S", "C1", "C2", "SC"):
            F = split_factor_after(sp or [], D)
            fw = []
            for k in range(0, DAILY_FWD + 1):
                dk = cal.shift(D, k)
                b = adj.get(dk) if dk else None
                fw.append(None if b is None else [round(b[3] / (bpx * F), 5), round(b[1] / (bpx * F), 5)])
            rec["fwd"] = fw
        ts = _t(r.get("t_star"))
        if r["cohort"] in ("G", "S", "C1") and ts is not None and bpx:
            a = cal.shift(D, -MIN_BACK) or D
            b_ = min(cal.shift(D, MIN_FWD) or WIN_TO, WIN_TO)
            mins = rows_to_bars(store.minutes(r["symbol"], for_massive(r["symbol"]), a, b_) or [])
            adv = _f(r.get("adv20"))
            F = split_factor_after(sp or [], D)
            rec["m5"] = five_min_path(mins, D, ts, bpx, adv * F if adv else None, cal)
        res[r["uid"]] = rec
    _write(out / "data" / "paths.json", res)
    return {"n": len(res)}


def five_min_path(bars: list, D: date, ts: datetime, base: float, adv_raw: Optional[float], cal: Cal) -> list:
    """[[x, y, v]]: x = trading-clock minutes from t* (each session = 04:00–20:00), y = 5-min close / base,
    v = 5-min volume ÷ (adv20 / 78)."""
    t0 = cal.ix.get(D)
    x0 = et_clock_min(ts)
    buckets = {}
    for b in bars:
        d = et_date(b[0])
        j = cal.ix.get(d)
        if j is None or t0 is None:
            continue
        m = et_clock_min(b[0])
        if not (0 <= m < DAY_CLOCK_MIN):
            continue
        x = (j - t0) * DAY_CLOCK_MIN + (m // FIVE) * FIVE - x0
        k = buckets.get(x)
        if k is None:
            buckets[x] = [b[4], b[5]]
        else:
            k[0] = b[4]
            k[1] += b[5]
    per = adv_raw / RTH_BARS_5M if adv_raw else None
    return [[x, round(c / base, 5), round(v / per, 3) if per else None] for x, (c, v) in sorted(buckets.items())]


# ══ STAGE 5: charts + descriptive (IS only) ════════════════════════════════════════════════════════════════════════
NUM_FEATURES = ("runup_20", "dd_60", "days_since_big", "n_big_20", "n_big_60", "n_scan_20", "dist_hi20", "dist_hi50",
                "ema9_gap", "ema21_gap", "ema9_gt_21", "gap_pct", "pm_vol_x", "pm_high_pct", "rvol_d1", "cumvol_x_t",
                "float_m", "rotation_t", "atr_ratio", "range_10", "base_len", "nr7_d1", "updn_vol_20", "clv_d1",
                "range_d1", "dow", "chg_at_t", "below_hod_t", "vwap_gap_t", "has_rs_60", "prior_aplus_20", "r_pct",
                "promo_add", "halts_before", "iwm_trend", "qqq_d1", "qqq_gap", "spy_50dma", "hot_tape",
                "runner_climate", "price_band_ge1", "ln_close_d1", "sf_day1_gain_pct", "sf_gain_at_entry",
                "n_rings_day", "run_base_n")
CAT_FEATURES = ("setup", "rang", "t_bucket", "price_band_ge1", "iwm_trend", "spy_50dma", "promo_add", "has_rs_60",
                "gg_like", "halts_before", "ema9_gt_21", "nr7_d1")
OUTCOMES = ("hi_same_rth", "hi_same_20", "hi_d1", "hi_d3", "hi_d5", "cl_d0", "cl_d1", "cl_d3", "cl_d5", "mae_pre_mfe",
            "net_a", "net_b", "net_c", "net_d")
CONTROL_OF = {"G": "C1", "S": "SC"}


def _num(r, k):
    v = r.get(k)
    if v in (None, ""):
        return None
    try:
        x = float(v)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def describe(rows: list, coh: str, *, draws: int = BOOT_DRAWS, worlds: int = SHUFFLE_WORLDS) -> dict:
    """Per feature: W / L / C medians + n, W−L / W−C / L−C differences of medians with symbol- and date-cluster CIs,
    SMD, within-date shuffle rank, symbol halves, Holm (W−L family), word."""
    from scripts.doji_sweep_study import ALPHA, ci_from_boot, holm, p_from_boot
    ctl = CONTROL_OF[coh]
    U = [r for r in rows if r["cohort"] == coh and r["label"] in ("W", "L")]
    C = [r for r in rows if r["cohort"] == ctl]
    C2 = [r for r in rows if r["cohort"] == "C2"] if coh == "G" else []
    feats = []
    for k in NUM_FEATURES:
        vals_u = [(_num(r, k), r) for r in U]
        cov = sum(1 for v, _ in vals_u if v is not None) / max(1, len(U))
        W = [(v, r) for v, r in vals_u if v is not None and r["label"] == "W"]
        Lr = [(v, r) for v, r in vals_u if v is not None and r["label"] == "L"]
        Cc = [(_num(r, k), r) for r in C if _num(r, k) is not None]
        C2c = [(_num(r, k), r) for r in C2 if _num(r, k) is not None]
        if not W and not Lr:
            continue
        f = {"key": k, "binary": False, "coverage": cov, "n_W": len(W), "n_L": len(Lr), "n_C": len(Cc), "n_C2": len(C2c),
             "med_W": _median([v for v, _ in W]), "med_L": _median([v for v, _ in Lr]),
             "med_C": _median([v for v, _ in Cc]), "med_C2": _median([v for v, _ in C2c]),
             "mean_W": _mean([v for v, _ in W]), "mean_L": _mean([v for v, _ in Lr]),
             "mean_C": _mean([v for v, _ in Cc]), "mean_C2": _mean([v for v, _ in C2c])}
        for name, A, B in (("WL", W, Lr), ("WC", W, Cc), ("LC", Lr, Cc)):
            if len(A) < 2 or len(B) < 2:
                f[name] = None
                continue
            va, vb = np.array([v for v, _ in A]), np.array([v for v, _ in B])
            sa, sb = np.array([r["symbol"] for _, r in A]), np.array([r["symbol"] for _, r in B])
            da, db = np.array([r["D"] for _, r in A]), np.array([r["D"] for _, r in B])
            binary = set(np.unique(np.r_[va, vb]).tolist()) <= {0.0, 1.0}
            stat = np.mean if binary else np.median           # a 0/1 feature: the RATE difference, not a median
            f["binary"] = binary
            bs = cluster_boot_diff(va, sa, vb, sb, draws=draws, seed=SEED, stat=stat)
            bd = cluster_boot_diff(va, da, vb, db, draws=draws, seed=SEED + 1, stat=stat)
            f[name] = {"diff_med": float(stat(va) - stat(vb)), "diff_mean": float(va.mean() - vb.mean()),
                       "smd": smd(va, vb), "ci_sym": ci_from_boot(bs), "ci_date": ci_from_boot(bd),
                       "p_sym": p_from_boot(bs)}
        if f.get("WL"):
            v = np.array([x for x, _ in W + Lr])
            lab = np.array([True] * len(W) + [False] * len(Lr))
            dts = np.array([r["D"] for _, r in W + Lr])
            sy = np.array([r["symbol"] for _, r in W + Lr])
            f["WL"]["shuffle_rank"], f["WL"]["shuffle_band95"] = shuffle_rank(v, lab, dts, worlds=worlds,
                                                                              seed=SEED + 2, band=True)
            f["WL"]["halves_agree"] = halves_agree(v, lab, sy)
        feats.append(f)
    ps = [(f["WL"] or {}).get("p_sym") if f.get("WL") else None for f in feats]
    hp = holm(ps)
    for f, h in zip(feats, hp):
        if f.get("WL"):
            f["WL"]["p_holm"] = h
        f["word"] = word_of(f, ALPHA)
        for nm in ("WC", "LC"):
            c = f.get(nm)
            if c:
                c["excl0_both"] = _excl0(c["ci_sym"]) and _excl0(c["ci_date"])
    # rates by stratum
    strata = {}
    for k in CAT_FEATURES:
        g = defaultdict(list)
        for r in U:
            v = r.get(k)
            if v in (None, ""):
                continue
            g[v].append(r)
        tab = []
        for v, rs in sorted(g.items(), key=lambda x: str(x[0])):
            n = len(rs)
            kw = sum(1 for r in rs if r["label"] == "W")
            lo, hi = wilson(kw, n)
            nets = [_num(r, "net_b") for r in rs if _num(r, "net_b") is not None]
            stops = [r.get("stop_same") for r in rs if r.get("stop_same") not in (None, "")]
            tab.append({"value": v, "n": n, "win_rate": kw / n, "wilson": [lo, hi],
                        "exp_net_b": float(np.mean(nets)) if nets else None, "n_net": len(nets),
                        "stop_rate": (sum(1 for s in stops if str(s) in ("1", "True")) / len(stops)) if stops else None})
        strata[k] = tab
    return {"cohort": coh, "control": ctl, "n_W": sum(1 for r in U if r["label"] == "W"),
            "n_L": sum(1 for r in U if r["label"] == "L"), "n_C": len(C), "n_C2": len(C2), "features": feats,
            "strata": strata, "draws": draws, "worlds": worlds}


def _excl0(ci) -> bool:
    return bool(ci) and (ci[0] > 0 or ci[1] < 0)


def word_of(f: dict, alpha: float) -> str:
    wl = f.get("WL")
    if f["coverage"] < MIN_COVER or min(f["n_W"], f["n_L"]) < MIN_GROUP:
        return "too_small"
    if not wl:
        return "too_small"
    ok = (_excl0(wl["ci_sym"]) and _excl0(wl["ci_date"]) and (wl.get("shuffle_rank") or 0) >= SHUFFLE_RANK
          and wl.get("halves_agree") is True and (wl.get("p_holm") if wl.get("p_holm") is not None else 1) < alpha)
    return "separates" if ok else "null"


def _fmt(x, nd=2) -> str:
    if x is None:
        return "—"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, (int,)) and not isinstance(x, bool):
        return str(x)
    return f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def _ci(ci) -> str:
    return "—" if not ci else f"[{ci[0]:+.2f}, {ci[1]:+.2f}]"


def render_md(desc: dict, labels: dict, counts: dict) -> str:
    L = ["# A+ multi-day patterns — descriptive tables (IN-SAMPLE only)", "",
         "**EXPLORATORY.** Nothing here is an edge, a rule or a trade. These are in-sample descriptive contrasts for the "
         "persona debate; every cut a debater proposes must be frozen before any out-of-sample row is read (spec §9–§10). "
         "Out-of-sample rows exist in features.csv (column `sample`) but are NOT in any table or chart here "
         "(spec §7: `describe_full` refuses before prereg.sha256 exists).", "",
         f"Split: {json.dumps(labels.get('split'))}", "",
         "A 0/1 feature (marked `0/1: rates`) shows the share with the trait per group and Δ = the difference of "
         "those rates (a median of a 0/1 is not informative). "
         "Columns: medians per group (W = reached +15% above the trigger / entry the same session to 20:00 ET; L = did "
         "not; C = control: C1 point-in-time scanner twin for G, S-ctrl runner name-day with no arm-A entry for S; "
         "C2 = daily same-session control matched on D's own move — OUTCOME-TAINTED, descriptive only, never a word). "
         "Δ = difference of medians, 95% CI by symbol-cluster bootstrap and by date-cluster bootstrap "
         f"({desc['G']['draws'] if 'G' in desc else BOOT_DRAWS} draws, seed {SEED}). SMD = standardised mean difference. "
         f"shuf = rank of the real |SMD| among {SHUFFLE_WORLDS} within-date label shuffles (≥ {SHUFFLE_RANK} needed). "
         "halves = the sign agrees in two symbol-disjoint halves. Holm across the cohort's W−L family.", "",
         f"**Mark:** ★ = LARGE (|SMD| ≥ {LARGE_SMD}) AND both CIs exclude 0. Word `separates` needs ★-style CIs + shuffle "
         f"rank + halves + Holm p < 0.05; `too_small` = fewer than {MIN_GROUP} in the smaller group or coverage < "
         f"{int(MIN_COVER * 100)}%.", ""]
    for coh, d in desc.items():
        L += [f"## Cohort {coh} (IS) — W {d['n_W']} · L {d['n_L']} · {d['control']} {d['n_C']}"
              + (f" · C2 {d['n_C2']}" if coh == "G" else ""), "",
              "| feature | cov | n W/L/C | med W | med L | med C | " + ("med C2 | " if coh == "G" else "")
              + "Δ W−L | CI sym | CI date | SMD | shuf | halves | p Holm | ★ | word | Δ L−C | CI sym | CI date | ★ L−C |",
              "|" + "---|" * (20 if coh == "G" else 19)]
        for f in sorted(d["features"], key=lambda f: -abs(((f.get("WL") or {}).get("smd") or 0))):
            wl, lc = f.get("WL") or {}, f.get("LC") or {}
            star = "★" if (abs(wl.get("smd") or 0) >= LARGE_SMD and _excl0(wl.get("ci_sym")) and _excl0(wl.get("ci_date"))) else ""
            star_lc = "★" if (abs(lc.get("smd") or 0) >= LARGE_SMD and _excl0(lc.get("ci_sym")) and _excl0(lc.get("ci_date"))) else ""
            mk = "mean" if f.get("binary") else "med"
            L.append("| " + " | ".join([
                f["key"] + (" (0/1: rates)" if f.get("binary") else ""), f"{f['coverage']:.0%}",
                f"{f['n_W']}/{f['n_L']}/{f['n_C']}", _fmt(f[f"{mk}_W"]), _fmt(f[f"{mk}_L"]),
                _fmt(f[f"{mk}_C"])] + ([_fmt(f[f"{mk}_C2"])] if coh == "G" else []) + [
                _fmt(wl.get("diff_med")), _ci(wl.get("ci_sym")), _ci(wl.get("ci_date")), _fmt(wl.get("smd")),
                _fmt(wl.get("shuffle_rank"), 1), _fmt(wl.get("halves_agree")), _fmt(wl.get("p_holm"), 3), star,
                f["word"], _fmt(lc.get("diff_med")), _ci(lc.get("ci_sym")), _ci(lc.get("ci_date")), star_lc]) + " |")
        n_sep = sum(1 for f in d["features"] if f["word"] == "separates")
        L += ["", f"Features with word `separates`: {n_sep} of {len(d['features'])}.", ""]
        L += [f"### {coh} rates by stratum (IS) — winner rate with Wilson 95% CI, expectancy = mean net % to the D close "
              "after costs (as traded), stop rate = card / SF stop touched the same session", "",
              "| stratum | value | n | win rate | Wilson CI | exp net (D close) | n net | stop rate |", "|---|---|---|---|---|---|---|---|"]
        for k, tab in d["strata"].items():
            for t in tab:
                sr = "—" if t["stop_rate"] is None else f"{t['stop_rate']:.0%}"
                L.append(f"| {k} | {t['value']} | {t['n']} | {t['win_rate']:.0%} | "
                         f"[{(t['wilson'][0] or 0):.0%}, {(t['wilson'][1] or 0):.0%}] | {_fmt(t['exp_net_b'])} | "
                         f"{t['n_net']} | {sr} |")
        L.append("")
    L += ["## Counts (all samples, labels only — no outcome numbers)", "", "```", json.dumps(counts, indent=1), "```", ""]
    return "\n".join(L)


def top_separating(desc: dict, n: int = 10) -> list:
    out = []
    for coh, d in desc.items():
        for f in d["features"]:
            wl = f.get("WL") or {}
            if wl.get("smd") is None:
                continue
            out.append((coh, f))
    out.sort(key=lambda x: (-(x[1]["word"] == "separates"),
                            -int(_excl0((x[1].get("WL") or {}).get("ci_sym")) and _excl0((x[1].get("WL") or {}).get("ci_date"))),
                            -abs(x[1]["WL"]["smd"])))
    return out[:n]


def charts(out: Path, *, draws: int = BOOT_DRAWS, worlds: int = SHUFFLE_WORLDS) -> dict:
    refuse_check()
    rows = read_csv(out / "data" / "features.csv")
    labels = _read(out / "data" / "labels.json")
    pth = _read(out / "data" / "paths.json")
    IS = [r for r in rows if r["sample"] == "IS"]
    desc = {coh: describe(IS, coh, draws=draws, worlds=worlds) for coh in ("G", "S")}
    _write(out / "data" / "describe_is.json", desc)
    counts = labels.get("counts")
    md = render_md(desc, labels, counts)
    top = top_separating(desc)
    md += "\n## The 10 most separating features (IS; ranked: word, then both CIs exclude 0, then |SMD|)\n\n"
    md += "| # | cohort | feature | med W | med L | Δ W−L | CI sym | CI date | SMD | word |\n|---|---|---|---|---|---|---|---|---|---|\n"
    for i, (coh, f) in enumerate(top, 1):
        wl = f["WL"]
        mk = "mean" if f.get("binary") else "med"
        md += (f"| {i} | {coh} | {f['key']}{' (0/1 rate)' if f.get('binary') else ''} | {_fmt(f[mk + '_W'])} | "
               f"{_fmt(f[mk + '_L'])} | {_fmt(wl['diff_med'])} | "
               f"{_ci(wl['ci_sym'])} | {_ci(wl['ci_date'])} | {_fmt(wl['smd'])} | {f['word']} |\n")
    (out / "data" / "descriptive.md").write_text(md)
    files = render_charts(out / "charts", IS, pth, desc)
    return {"charts": files, "top": [(c, f["key"]) for c, f in top]}


# ── charts (matplotlib, 150 dpi, Okabe–Ito palette) ────────────────────────────────────────────────────────────────
PAL = {"W": "#0072B2", "L": "#D55E00", "C": "#009E73", "C1": "#009E73", "C2": "#999999", "SC": "#009E73"}
FOOT = "scripts/aplus_multiday_patterns.py · spec apluspat rev 1 · EXPLORATORY · IS only"


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _band(series_list: list, n_pos: int):
    arr = np.full((len(series_list), n_pos), np.nan)
    for i, s in enumerate(series_list):
        for j, v in enumerate(s[:n_pos]):
            if v is not None:
                arr[i, j] = v
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return (np.nanmedian(arr, 0), np.nanpercentile(arr, 25, 0), np.nanpercentile(arr, 75, 0),
                    np.nanmean(arr, 0), np.sum(~np.isnan(arr), 0))


def _save(fig, p: Path, files: list) -> None:
    fig.text(0.01, 0.005, FOOT, fontsize=6, color="#666666")
    from matplotlib.ticker import ScalarFormatter
    for ax in fig.axes:
        if ax.get_yscale() == "log":
            ax.yaxis.set_major_formatter(ScalarFormatter())
            ax.yaxis.set_minor_formatter(ScalarFormatter())
            ax.tick_params(axis="y", which="minor", labelsize=6)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=150, bbox_inches="tight")
    files.append(p.name)


def _groups(IS, pth, coh, keyf):
    ctl = CONTROL_OF[coh]
    g = {"W": [], "L": [], ctl: []}
    if coh == "G":
        g["C2"] = []
    for r in IS:
        p = pth.get(r["uid"]) or {}
        s = keyf(p)
        if s is None:
            continue
        if r["cohort"] == coh and r["label"] in ("W", "L"):
            g[r["label"]].append(s)
        elif r["cohort"] in g:
            g[r["cohort"]].append(s)
    return g


def render_charts(cdir: Path, IS: list, pth: dict, desc: dict) -> list:
    plt = _plt()
    files = []
    xs_d = list(range(-DAILY_BACK, DAILY_FWD + 1))
    n_d = len(xs_d)
    for num, coh, j, what in ((1, "G", 0, "close"), (2, "G", 1, "high"), (3, "S", 0, "close"), (4, "S", 1, "high")):
        g = _groups(IS, pth, coh, lambda p: [(x[j] if x else None) for x in p["daily"]] if p.get("daily") else None)
        fig, ax = plt.subplots(figsize=(9, 5))
        for k, ss in g.items():
            if not ss:
                continue
            med, q1, q3, mean, n = _band(ss, n_d)
            ax.plot(xs_d, med, color=PAL[k], lw=2, label=f"{k} median (n={len(ss)})")
            ax.plot(xs_d, mean, color=PAL[k], lw=1, ls=":", label=f"{k} mean")
            if k in ("W", "L"):
                ax.fill_between(xs_d, q1, q3, color=PAL[k], alpha=0.12)
        ax.set_yscale("log")
        ax.axvline(0, color="k", lw=0.8)
        ax.axhline(1, color="#888", lw=0.6)
        ax.set_xlabel("sessions from D (D = play day / day 2)")
        ax.set_ylabel(f"{what} / close(D−1), log")
        ttl = f"{coh}: daily {what} path D−20..D+10, winners vs losers vs control (IS)"
        if coh == "G":
            ttl += "\nC2 matched on D's own move = outcome-tainted (biased toward a big D), descriptive only"
        ax.set_title(ttl, fontsize=10)
        ax.legend(fontsize=7, ncol=2)
        _save(fig, cdir / f"{num:02d}_{coh}_daily_path_{what}.png", files)
        plt.close(fig)
    for num, coh in ((5, "G"), (6, "S")):
        fig, axs = plt.subplots(1, 2, figsize=(11, 4.5))
        xs = list(range(0, DAILY_FWD + 1))
        for ai, (j, what) in enumerate(((0, "close"), (1, "high"))):
            g = _groups(IS, pth, coh, lambda p: [(x[j] if x else None) for x in p["fwd"]] if p.get("fwd") else None)
            g.pop("C2", None)
            for k, ss in g.items():
                if not ss:
                    continue
                med, q1, q3, mean, n = _band(ss, len(xs))
                axs[ai].plot(xs, med, color=PAL[k], lw=2, label=f"{k} median (n={len(ss)})")
                axs[ai].fill_between(xs, q1, q3, color=PAL[k], alpha=0.12)
            axs[ai].axhline(1, color="#888", lw=0.6)
            axs[ai].set_title(f"{what} / {'trigger' if coh == 'G' else 'entry'}", fontsize=9)
            axs[ai].set_xlabel("sessions from D")
            axs[ai].legend(fontsize=7)
        fig.suptitle(f"{coh}: forward path from the {'A+ trigger' if coh == 'G' else 'SF entry'} D..D+10 (IS; later days censored)", fontsize=10)
        _save(fig, cdir / f"{num:02d}_{coh}_fwd_from_{'trigger' if coh == 'G' else 'entry'}.png", files)
        plt.close(fig)
    for num, coh in ((7, "G"), (8, "S")):
        g = _groups(IS, pth, coh, lambda p: [(x[2] if x else None) for x in p["daily"]] if p.get("daily") else None)
        fig, ax = plt.subplots(figsize=(9, 4.5))
        for k, ss in g.items():
            if not ss:
                continue
            med, q1, q3, mean, n = _band(ss, n_d)
            ax.plot(xs_d, med, color=PAL[k], lw=2, label=f"{k} median (n={len(ss)})")
            if k in ("W", "L"):
                ax.fill_between(xs_d, q1, q3, color=PAL[k], alpha=0.12)
        ax.set_yscale("log")
        ax.axvline(0, color="k", lw=0.8)
        ax.set_title(f"{coh}: relative volume (vol / median vol D−60..D−21), D−20..D+10 (IS)", fontsize=10)
        ax.set_xlabel("sessions from D")
        ax.legend(fontsize=7)
        _save(fig, cdir / f"{num:02d}_{coh}_relvol_path.png", files)
        plt.close(fig)
    for num, coh, j, nm in ((9, "G", 1, "aligned"), (10, "G", 2, "volume"), (11, "S", 1, "aligned"), (12, "S", 2, "volume")):
        grid = list(range(-DAY_CLOCK_MIN - 600, 2 * DAY_CLOCK_MIN + 600, FIVE))
        g = _groups(IS, pth, coh, lambda p: p.get("m5"))
        g.pop("C2", None)
        fig, ax = plt.subplots(figsize=(11, 4.5))
        for k, ss in g.items():
            if not ss:
                continue
            ser = []
            for s in ss:
                d = {x: (y if j == 1 else v) for x, y, v in s}
                ser.append([d.get(x) for x in grid])
            med, q1, q3, mean, n = _band(ser, len(grid))
            mask = n >= 5
            gx = np.array(grid) / 60.0
            ax.plot(gx[mask], med[mask], color=PAL[k], lw=1.4, label=f"{k} median (n={len(ss)})")
            if k in ("W", "L"):
                ax.fill_between(gx[mask], q1[mask], q3[mask], color=PAL[k], alpha=0.10)
        ax.axvline(0, color="k", lw=0.8)
        if j == 1:
            ax.axhline(1, color="#888", lw=0.6)
            ax.set_yscale("log")
        ax.set_xlabel("trading-clock hours from t* (each session 04:00–20:00 ET; overnight closed)")
        ax.set_ylabel("5-min close / base" if j == 1 else "5-min vol ÷ (adv20/78)")
        ax.set_title(f"{coh}: 5-min {'price' if j == 1 else 'volume'} aligned on t*, D−1..D+2 (IS)", fontsize=10)
        ax.legend(fontsize=7)
        _save(fig, cdir / f"{num:02d}_{coh}_intraday_5m_{nm}.png", files)
        plt.close(fig)
    for num, coh in ((13, "G"), (14, "S")):
        fs = [f for f in desc[coh]["features"] if f.get("WL") and f["WL"].get("smd") is not None]
        fs.sort(key=lambda f: f["WL"]["smd"])
        fig, ax = plt.subplots(figsize=(8, max(4, 0.25 * len(fs))))
        for i, f in enumerate(fs):
            wl = f["WL"]
            b95 = wl.get("shuffle_band95")
            if b95:
                ax.plot([-b95, b95], [i, i], color="#bbbbbb", lw=5, solid_capstyle="butt", zorder=1)
            ax.plot([wl["smd"]], [i], "o", color=PAL["W"] if wl["smd"] > 0 else PAL["L"], zorder=2)
            ax.text(ax.get_xlim()[1] if False else 1.6, i, f"{f['word']} (n {f['n_W']}/{f['n_L']})", fontsize=6,
                    va="center")
        ax.set_yticks(range(len(fs)))
        ax.set_yticklabels([f["key"] for f in fs], fontsize=7)
        ax.axvline(0, color="k", lw=0.6)
        ax.axvspan(-LARGE_SMD, LARGE_SMD, color="#cccccc", alpha=0.3, label=f"|SMD| < {LARGE_SMD}")
        ax.set_xlim(-1.6, 2.4)
        ax.set_xlabel("SMD winners − losers (dot); grey bar = 95% of within-date label shuffles; CIs in descriptive.md")
        ax.set_title(f"{coh}: which pre-entry features differ between winners and losers? (IS)", fontsize=10)
        ax.legend(fontsize=7, loc="lower right")
        _save(fig, cdir / f"{num:02d}_{coh}_forest.png", files)
        plt.close(fig)
    for num, coh in ((15, "G"), (16, "S")):
        fs = [f for f in desc[coh]["features"] if f.get("WL") and f["WL"].get("smd") is not None]
        fs.sort(key=lambda f: -abs(f["WL"]["smd"]))
        top = fs[:12]
        if not top:
            continue
        ctl = CONTROL_OF[coh]
        fig, axs = plt.subplots(3, 4, figsize=(13, 9))
        for ax, f in zip(axs.flat, top):
            k = f["key"]
            data, labs = [], []
            for grp, sel in (("W", lambda r: r["cohort"] == coh and r["label"] == "W"),
                             ("L", lambda r: r["cohort"] == coh and r["label"] == "L"),
                             (ctl, lambda r: r["cohort"] == ctl)):
                v = [_num(r, k) for r in IS if sel(r) and _num(r, k) is not None]
                data.append(v)
                labs.append(f"{grp}\nn={len(v)}")
            ax.boxplot([d if d else [np.nan] for d in data], showfliers=False)
            for i, d in enumerate(data, 1):
                if d:
                    ax.scatter(np.random.default_rng(i).normal(i, 0.06, len(d)), d, s=4, alpha=0.4,
                               color=list(PAL.values())[i - 1])
            ax.set_xticks([1, 2, 3])
            ax.set_xticklabels(labs, fontsize=7)
            ax.set_title(f"{k} (SMD {f['WL']['smd']:+.2f}, {f['word']})", fontsize=8)
        fig.suptitle(f"{coh}: top 12 features by |SMD| — strip + box per group (IS)", fontsize=10)
        _save(fig, cdir / f"{num:02d}_{coh}_feature_top12.png", files)
        plt.close(fig)
    for num, coh in ((17, "G"), (18, "S")):
        st = desc[coh]["strata"]
        items = [(k, t) for k, tab in st.items() for t in tab if t["n"] >= 5]
        if not items:
            continue
        fig, axs = plt.subplots(1, 2, figsize=(12, max(4, 0.28 * len(items))), sharey=True)
        ys = range(len(items))
        wr = [t["win_rate"] * 100 for _, t in items]
        lo = [(t["win_rate"] - (t["wilson"][0] or 0)) * 100 for _, t in items]
        hi = [((t["wilson"][1] or 0) - t["win_rate"]) * 100 for _, t in items]
        axs[0].errorbar(wr, list(ys), xerr=[lo, hi], fmt="o", color=PAL["W"])
        axs[0].set_yticks(list(ys))
        axs[0].set_yticklabels([f"{k}={t['value']} (n {t['n']})" for k, t in items], fontsize=6)
        axs[0].set_xlabel("winner rate % (Wilson 95% CI)")
        ex = [t["exp_net_b"] if t["exp_net_b"] is not None else np.nan for _, t in items]
        axs[1].barh(list(ys), ex, color=[PAL["W"] if (e or 0) > 0 else PAL["L"] for e in ex])
        axs[1].axvline(0, color="k", lw=0.6)
        axs[1].set_xlabel("expectancy: mean net % to the D close after costs (as traded)")
        fig.suptitle(f"{coh}: winner rate AND expectancy by stratum (IS) — never win rate alone", fontsize=10)
        _save(fig, cdir / f"{num:02d}_{coh}_rates_by_stratum.png", files)
        plt.close(fig)
    # 19 MFE / MAE, 20 survival
    G = [r for r in IS if r["cohort"] == "G" and r["label"] in ("W", "L")]
    fig, ax = plt.subplots(figsize=(7, 5))
    for k in ("W", "L"):
        xs = [(_num(r, "mae_pre_mfe"), _num(r, "hi_same_20")) for r in G if r["label"] == k]
        xs = [x for x in xs if None not in x]
        ax.scatter([a for a, _ in xs], [b for _, b in xs], s=12, color=PAL[k], alpha=0.7, label=f"{k} (n={len(xs)})")
    ax.set_xlabel("worst low before the day's high, % vs trigger (O5)")
    ax.set_ylabel("best high t*..20:00, % vs trigger (O1)")
    ax.set_title("G: how far did it dip before it ran? (IS)", fontsize=10)
    ax.legend(fontsize=7)
    _save(fig, cdir / "19_G_mfe_mae.png", files)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for coh_k, sel, col in (("W", lambda r: r["cohort"] == "G" and r["label"] == "W", PAL["W"]),
                            ("L", lambda r: r["cohort"] == "G" and r["label"] == "L", PAL["L"]),
                            ("C1", lambda r: r["cohort"] == "C1", PAL["C1"])):
        ys, ns = [], []
        for k in range(1, DAILY_FWD + 1):
            vals = [(pth.get(r["uid"]) or {}).get("fwd") for r in IS if sel(r)]
            vv = [f[k][0] for f in vals if f and len(f) > k and f[k]]
            ys.append(np.mean([v > 1 for v in vv]) * 100 if vv else np.nan)
            ns.append(len(vv))
        ax.plot(range(1, DAILY_FWD + 1), ys, "o-", color=col, label=f"{coh_k} (n D+1 {ns[0]} → D+10 {ns[-1]})")
    ax.set_xlabel("sessions after D")
    ax.set_ylabel("% still closing above base")
    ax.set_title("G: share still above the trigger (twin: its t* price) at D+1..D+10 (IS; censored days dropped)",
                 fontsize=9)
    ax.legend(fontsize=7)
    _save(fig, cdir / "20_G_survival.png", files)
    plt.close(fig)
    # 21 losers vs control
    fig, axs = plt.subplots(1, 2, figsize=(12, 9))
    for ax, coh in zip(axs, ("G", "S")):
        fs = [f for f in desc[coh]["features"] if f.get("LC") and f["LC"].get("smd") is not None]
        fs.sort(key=lambda f: f["LC"]["smd"])
        for i, f in enumerate(fs):
            lc = f["LC"]
            ax.plot([lc["smd"]], [i], "o", color=PAL["L"] if lc.get("excl0_both") else "#999999")
        ax.set_yticks(range(len(fs)))
        ax.set_yticklabels([f["key"] for f in fs], fontsize=6)
        ax.axvline(0, color="k", lw=0.6)
        ax.axvspan(-LARGE_SMD, LARGE_SMD, color="#cccccc", alpha=0.3)
        ax.set_title(f"{coh}: losers − {CONTROL_OF[coh]} (orange = both CIs exclude 0)", fontsize=9)
        ax.set_xlabel("SMD")
    fig.suptitle("What do the LOSERS share that the controls do not? (IS, 'what to avoid')", fontsize=10)
    _save(fig, cdir / "21_losers_vs_control.png", files)
    plt.close(fig)
    return files


# ══ main ═══════════════════════════════════════════════════════════════════════════════════════════════════════════
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=STAGES + ("all",))
    ap.add_argument("--out", default="/out")
    ap.add_argument("--cache", default="/cache")
    ap.add_argument("--sfcache", default="/sfcache")
    ap.add_argument("--sf", default="/sf")
    ap.add_argument("--mh", default="/mh")
    ap.add_argument("--replays", default="/replays")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="smoke: keep the first N G and N S units")
    ap.add_argument("--draws", type=int, default=BOOT_DRAWS)
    ap.add_argument("--worlds", type=int, default=SHUFFLE_WORLDS)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    out = Path(a.out)
    store = Store(Path(a.cache), Path(a.sfcache), offline=a.offline)
    stages = STAGES if a.stage == "all" else (a.stage,)
    try:
        for s in stages:
            t0 = time.monotonic()
            if s == "extract":
                res = extract(out, Path(a.mh), Path(a.sf), Path(a.replays))
                if a.limit:
                    m = _read(out / "data" / "manifest.json")
                    keep = {u["uid"] for u in m["g_units"][:a.limit]}
                    m["g_units"] = m["g_units"][:a.limit]
                    m["g_rows"] = [r for r in m["g_rows"] if f"G|{r['symbol']}|{r['D']}" in keep]
                    m["s_units"] = m["s_units"][:a.limit]
                    _write(out / "data" / "manifest.json", m)
            elif s == "fetch":
                res = fetch(out, store)
            elif s == "features":
                res = features(out, store, Path(a.sfcache), Path(a.sf))
            elif s == "paths":
                res = paths(out, store)
            else:
                res = charts(out, draws=a.draws, worlds=a.worlds)
            log.info("stage %s done in %.0fs: %s", s, time.monotonic() - t0, json.dumps(res, default=str)[:2000])
    except Refused as exc:
        log.error("REFUSED: %s", exc)
        return 2
    except ParityStop as exc:
        log.error("STOP: %s", exc)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
