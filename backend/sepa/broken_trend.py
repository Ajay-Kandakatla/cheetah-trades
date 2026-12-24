"""📐 Broken Trend Recovery — SEPA Short Term section 5 (`SST-BT`). The engine: PURE, frames passed in.

Spec: broken_trend/spec.md (BT v2) §2, as amended by sepa_short_term_spec.md v2.1 §1.7 (2026-12-24).

RESEARCH ONLY. UNMEASURED. A RECLAIM IS NOT A SETUP. Every row is `pool`: never Watch, Ready or Buy-ready. A name
here reaches Ready or Buy-ready only through its own row in sections 1–3 of the SEPA Short Term view, under those
rules. The 35-day average is OUR experimental metric, not a Minervini rule (his answer 2026-12-24). RS 70 is not
applied here; RS is printed. Nothing here writes, pushes, trades or feeds a trade route; no trading module imports it.

`read(closed, ctx)` → one row (BT §2.6) or a skip reason. `closed` = `sepa.short_term.bars.closed(meta)` (the ONE
closed-bar rule, `mcp_rs.bars_ro.closed_split`). Every number comes from `rules.param("SST-BT" | "SST-STATE" |
"SST-F3" | "SST-F5", …)`; the live engines are imported, never retyped: `stage.classify` / `stage_turn.stage_as_of`
(stage), `trend_template.evaluate` (template), `vcp.detect` (base), `power_play.detect`, `adr.liquidity_check`,
`golden_cross_tab.slope_pct`, `fallen_tab._suspect` (split guard).

THE READ (BT §2.3–2.5)
  * Close and average compared at `px_dp` decimals; equal counts as NOT above.
  * Reclaim = a close above the average whose prior close was at or below it. Current reclaim = the start of the
    present unbroken run above; none when the last close is not above (the last reclaim and its loss are served).
  * `last_broken` = the most recent Stage 3 or 4 session BY AVERAGES before the anchor reclaim (the later one when
    both averages were reclaimed within W). Read from a one-pass geometric stage path that a test pins equal to
    `stage_turn.stage_as_of` on every geometric session. A Stage 2 stack marked 3 on volume alone is not broken.
  * Sections, first match wins: unreadable · etf · stage2_steady · volume_only_s3 · no_recent_reclaim · 1 (under a
    falling 200-day by either the 20- or the code's 21-session read) · 4 (Stage 2 now, a reclaim within W whose
    prior session was not Stage 2) · 2 (last_broken within L) · 3a (under the 200-day the session before the
    reclaim) · 3b.
  * W and L are display chips (UNMEASURED). The row carries the section for every chip pair (`by_chip`).
"""
from __future__ import annotations

import ast
import inspect
import math
from datetime import date
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from sepa.short_term import rules

RULE_ID = "SST-BT"

# ── fixed words (the screen prints these; no number lives in them) ─────────────────────────────────────────────────
NOT_A_SETUP = "A reclaim is not a setup. It needs a pivot and a stop."
OURS_35 = "The 35-day average is our experimental metric, not a Minervini rule."
BASE_TITLE = "Base levels, not an entry"
SECTION_TITLE = "Broken Trend Recovery — research only"
SECTION_ORDER = ("1", "2", "3a", "3b", "4")
SECTION_TITLES = {
    "1": "Reversal under a falling 200-day",
    "2": "From Stage 3/4",
    "3a": "Stage 1, was under the 200-day",
    "3b": "Stage 1, other",
    "4": "Back in Stage 2, not a recapture",
}
SECTION_TEXT = {
    "1": "Under a falling 200-day average. Not a SEPA buy.",
    "2": "Came back from a broken stage.",
    "3a": "Fell under its 200-day; not a base",
    "3b": "Stage 1 is the default label, not proof of a base",
    "4": "Already Stage 2 again; it was out of Stage 2 the session before the reclaim.",
}
SUB_35_ONLY = "35 only, still under the 50"
SUB_50 = "50 reclaimed"
SUB_35_50_HELD = "35 reclaimed, 50 already held"
TAG_STILL_S3 = "still Stage 3"
TAG_200_FALLING = "200-day still falling"
TAG_150_OVER_200 = "150 still above 200"
TAG_TYPE_UNKNOWN = "type unknown"
TAG_NOT_PROVABLE = "prior close not provable"

# skip kinds (counted, never listed)
SKIP_NO_BARS = "no_bars"
SKIP_STALE = "stale"
SKIP_SHORT = "short_history"
SKIP_SPLIT = "split_suspect"
SKIP_BAD = "bad_bars"
SKIP_MA200_UNKNOWN = "ma200_unknown"
SKIP_ETF = "etf"
SKIP_S2_STEADY = "stage2_steady"
SKIP_VOL_ONLY = "volume_only_s3"
SKIP_NO_RECLAIM = "no_recent_reclaim"
UNREADABLE = (SKIP_NO_BARS, SKIP_STALE, SKIP_SHORT, SKIP_SPLIT, SKIP_BAD, SKIP_MA200_UNKNOWN)
SKIPS = UNREADABLE + (SKIP_ETF, SKIP_S2_STEADY, SKIP_VOL_ONLY, SKIP_NO_RECLAIM)

# null reasons (RC's fixed words where they fit)
R_SHORT = "short_history"
R_NOT_ABOVE = "not_above"
R_RUN_BEFORE_HISTORY = "run_began_before_history"
R_NO_RECLAIM = "no_reclaim_on_file"
R_NOT_IN_SCAN = "not_in_latest_scan"
R_RS_UNKNOWN = "rs_unknown"
R_NO_BASE = "no_base"
R_HALF_DAY = "half_day"
R_ZERO_VOL = "zero_volume"
R_NEVER_BROKEN = "no_stage_3_or_4_on_file"
R_UNKNOWN = "unknown"
R_NOT_LISTED = "computed_on_listed_rows_only"

BASIS_FULL_FETCH = "full_fetch"
BASIS_NOT_PROVABLE = "not_provable"

TEMPLATE_RS_KEY = "rs_rank_at_least_70"       # the key trend_template.evaluate sets to True (trend_template.py:68)

# Stage ids as `stage.classify` returns them, in its label order (Basing, Advancing, Topping, Decline). Ids, not
# rule numbers; a test pins each one against the live classifier.
STAGE_LABELS = ("Basing", "Advancing", "Topping", "Decline")
S1, S2, S3, S4 = (i + 1 for i in range(len(STAGE_LABELS)))
BROKEN = (S3, S4)


# ── numbers: every one from the rules module ───────────────────────────────────────────────────────────────────────
def _bt(name: str):
    return rules.param(RULE_ID, name)


def _state(name: str):
    return rules.param("SST-STATE", name)


def params() -> dict:
    """The numbers this read uses, read at call time (a patched rule changes the answer)."""
    fast, slow = _bt("ma_fast_sessions"), _bt("ma_slow_sessions")
    return {
        "fast": int(fast), "slow": int(slow), "mid": int(_state("ma_mid_sessions")),
        "long": int(_state("ma_long_sessions")), "ma_set": tuple(int(k) for k in _bt("ma_set_sessions")),
        "min_bars": int(_bt("min_bars")), "rise21": int(_state("ma200_rise_sessions")),
        "fall20": int(_bt("ma200_fall_sessions")), "slopes": tuple(int(k) for k in _bt("slope_sessions")),
        "upcross": int(_bt("upcross_window_sessions")), "rel_vol": int(_bt("rel_vol_sessions")),
        "dp": int(_bt("px_dp")), "stamp_hours": tuple(int(h) for h in _bt("full_fetch_stamp_hours")),
        "w_chips": tuple(int(w) for w in _bt("reclaim_window_chips")),
        "l_chips": tuple(int(x) for x in _bt("origin_window_chips")),
        "w_open": int(_bt("reclaim_window_open")), "l_open": int(_bt("origin_window_open")),
        "rs_min": rules.param("SST-F3", "rs_min"),
        "liq_min": rules.param("SST-F5", "min_dollar_vol"), "liq_period": int(rules.param("SST-F5", "period_sessions")),
    }


_STAGE3_BAND: Optional[float] = None


def stage3_band() -> float:
    """The live Stage 3 band of `stage.classify` ("within N% of the 200-day": `p > s200 * band`), read from the
    live source, never retyped. Raises when the live line cannot be found — the one-pass path then refuses rather
    than guess (the parity test against `stage_as_of` pins the answer)."""
    global _STAGE3_BAND
    if _STAGE3_BAND is not None:
        return _STAGE3_BAND
    from sepa import stage
    tree = ast.parse(inspect.getsource(stage.classify))
    found = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult) and isinstance(node.left, ast.Name)
                and node.left.id == "s200" and isinstance(node.right, ast.Constant)
                and isinstance(node.right.value, float)):
            found.append(float(node.right.value))
    if len(set(found)) != 1:
        raise RuntimeError(f"stage.classify Stage 3 band not found exactly once: {found}")
    _STAGE3_BAND = found[0]
    return _STAGE3_BAND


# ── small helpers ──────────────────────────────────────────────────────────────────────────────────────────────────
def _f(v) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _r(v, dp: int) -> Optional[float]:
    x = _f(v)
    return None if x is None else round(x, dp) + 0.0


def _fld(value, reason: Optional[str] = None, as_of: Optional[str] = None) -> dict:
    """{value, reason, as_of}: null = unknown, never false and never zero."""
    return {"value": value, "reason": None if value is not None else (reason or R_UNKNOWN), "as_of": as_of}


def _half_days() -> set:
    from supply_demand.timeframes import HALF_DAYS
    return set(HALF_DAYS)


def _iso(ts) -> str:
    return pd.Timestamp(ts).date().isoformat()


def _above(c: float, m: float, dp: int) -> Optional[bool]:
    """Close above the average at `dp` decimals; equal is NOT above. None when either is missing."""
    a, b = _r(c, dp), _r(m, dp)
    if a is None or b is None:
        return None
    return a > b


# ── the one-pass geometric stage path ──────────────────────────────────────────────────────────────────────────────
def stage_path(closed: pd.DataFrame, P: Optional[dict] = None) -> List[Optional[int]]:
    """Geometric stage (1–4, no volume) of every session, as `stage.classify(df.iloc[:i + 1])` reads it; None where
    the prefix is shorter than `min_bars`. One pass over the frame, not one classify call per session."""
    P = P or params()
    c = closed["close"].astype(float)
    m50 = c.rolling(P["slow"]).mean().to_numpy()
    m150 = c.rolling(P["mid"]).mean().to_numpy()
    m200 = c.rolling(P["long"]).mean().to_numpy()
    prev = np.full(len(c), np.nan)
    k = P["rise21"]
    if len(c) > k:
        prev[k:] = m200[:-k]
    p = c.to_numpy()
    band = stage3_band()
    with np.errstate(invalid="ignore"):
        up, dn = m200 > prev, m200 < prev
        s2 = up & (p > m50) & (m50 > m150) & (m150 > m200)
        s4 = dn & (p < m50) & (m50 < m150) & (m150 < m200)
        s3 = (p < m50) & (p > m200 * band) & (m150 > m200)
    out: List[Optional[int]] = []
    for i in range(len(p)):
        if i + 1 < P["min_bars"]:
            out.append(None)
        elif s2[i]:
            out.append(S2)
        elif s4[i]:
            out.append(S4)
        elif s3[i]:
            out.append(S3)
        else:
            out.append(S1)
    return out


def collapse(path: List[Optional[int]], days: List[str], start: int, end: int) -> List[dict]:
    """Run-length collapsed stage path over sessions start..end inclusive: [{stage, from, to, sessions}]."""
    out: List[dict] = []
    for i in range(max(0, start), end + 1):
        s = path[i]
        if out and out[-1]["stage"] == s:
            out[-1]["to"] = days[i]
            out[-1]["sessions"] += 1
        else:
            out.append({"stage": s, "from": days[i], "to": days[i], "sessions": 1})
    return out


# ── the reclaim of one average ─────────────────────────────────────────────────────────────────────────────────────
def reclaim_read(closed: pd.DataFrame, window: int, P: Optional[dict] = None) -> dict:
    """BT §2.3 for one simple moving average of `window` sessions. Indices are into `closed`."""
    P = P or params()
    dp = P["dp"]
    c = [float(x) for x in closed["close"].tolist()]
    lo = [_f(x) for x in closed["low"].tolist()]
    ma = closed["close"].astype(float).rolling(window).mean().tolist()
    n = len(c)
    ab = [_above(c[i], ma[i], dp) for i in range(n)]
    ups = [i for i in range(1, n) if ab[i] is True and ab[i - 1] is False]
    downs = [i for i in range(1, n) if ab[i] is False and ab[i - 1] is True]
    last = n - 1
    cur: Optional[int] = None
    why: Optional[str] = None
    if ab[last] is None:
        why = R_SHORT
    elif ab[last]:
        j = last
        while j - 1 >= 0 and ab[j - 1] is True:
            j -= 1
        if j - 1 < 0 or ab[j - 1] is None:
            why = R_RUN_BEFORE_HISTORY
        else:
            cur = j
    else:
        why = R_NOT_ABOVE
    ref = cur if cur is not None else (ups[-1] if ups else None)
    held = retests = None
    retest_last = None
    lost = None
    if ref is not None:
        end = last
        later_down = [d for d in downs if d > ref]
        if later_down:
            lost = later_down[0]
            end = lost - 1
        held = sum(1 for i in range(ref, end + 1) if ab[i] is True)
        rt = [i for i in range(ref + 1, end + 1)
              if ab[i] is True and lo[i] is not None and _r(lo[i], dp) <= _r(ma[i], dp)]
        retests = len(rt)
        retest_last = rt[-1] if rt else None
    win_lo = max(1, n - P["upcross"])
    up_in = [i for i in ups if i >= win_lo]
    return {"window": int(window), "ma": ma, "above": ab, "current": cur, "current_reason": why, "last_up": ref,
            "lost": lost, "last_down": downs[-1] if downs else None, "held": held, "retests": retests,
            "retest_last": retest_last, "upcrosses": up_in}


# ── relative volume ────────────────────────────────────────────────────────────────────────────────────────────────
def rel_volume(closed: pd.DataFrame, i: int, P: Optional[dict] = None) -> dict:
    """Volume of session i ÷ the average of the full sessions in the `rel_vol` sessions BEFORE it (its own bar left
    out). Half day → null `half_day`; a zero or missing volume → null `zero_volume`."""
    P = P or params()
    days = [_iso(t) for t in closed.index]
    half = _half_days()
    v = [_f(x) for x in closed["volume"].tolist()]
    if i < 0 or i >= len(v):
        return _fld(None, R_SHORT)
    if days[i] in half:
        return _fld(None, R_HALF_DAY, days[i])
    k = P["rel_vol"]
    if i < k:
        return _fld(None, R_SHORT, days[i])
    prior = [v[j] for j in range(i - k, i) if days[j] not in half]
    if v[i] is None or v[i] <= 0 or not prior or any(x is None or x <= 0 for x in prior):
        return _fld(None, R_ZERO_VOL, days[i])
    return _fld(_r(v[i] / (sum(prior) / len(prior)), P["dp"]), None, days[i])


# ── facts (W / L independent) ──────────────────────────────────────────────────────────────────────────────────────
def _unreadable(closed_res: Optional[dict], ctx: dict, P: dict) -> Tuple[Optional[str], Optional[str]]:
    df = (closed_res or {}).get("closed")
    if df is None or len(df) == 0:
        return SKIP_NO_BARS, (closed_res or {}).get("reason") or "no closed daily bar"
    as_of = (closed_res or {}).get("as_of") or pd.Timestamp(df.index[-1]).date()
    session = ctx.get("session")
    if session is not None and as_of < session:
        return SKIP_STALE, f"last closed bar {as_of.isoformat()} is older than the last session {session.isoformat()}"
    if len(df) < P["min_bars"]:
        return SKIP_SHORT, f"{len(df)} closed bars"
    for k in ("close", "high", "low"):
        col = [_f(x) for x in df[k].tolist()]
        if any(x is None or x <= 0 for x in col):
            return SKIP_BAD, f"a missing or non-positive {k} on file"
    from chart_maps import fallen_tab
    sus = fallen_tab._suspect(df)
    if sus is not None:
        return SKIP_SPLIT, f"scale jump on {sus['date']} ({sus['prev_close']} → {sus['close']})"
    return None, None


def _stage_reader(closed: pd.DataFrame) -> Callable[[int], Optional[tuple]]:
    """Memoised `stage_turn.stage_as_of(closed, k)` (the scan's full read, volume included)."""
    from sepa import stage_turn
    memo: Dict[int, Optional[tuple]] = {}

    def s(k: int) -> Optional[tuple]:
        if k not in memo:
            memo[k] = stage_turn.stage_as_of(closed, k)
        return memo[k]
    return s


def _ma200(closed: pd.DataFrame, P: dict) -> dict:
    c = closed["close"].astype(float)
    m = c.rolling(P["long"]).mean().tolist()
    n = len(m)
    last = n - 1
    now = _f(m[last])

    def back(k):
        return _f(m[last - k]) if last - k >= 0 else None

    def direction(old):
        if now is None or old is None:
            return None
        return "rising" if now > old else "falling" if now < old else "flat"
    b20, b21 = back(P["fall20"]), back(P["rise21"])
    d20, d21 = direction(b20), direction(b21)
    under = None if now is None else (_above(float(c.iloc[-1]), now, P["dp"]) is False)
    pct20 = None if (now is None or b20 is None or b20 <= 0) else (now / b20 - 1) * 100
    return {"series": m, "now": now, "dir20": d20, "dir21": d21, "pct20": pct20, "under_now": under,
            "falling": None if (d20 is None or d21 is None) else (d20 == "falling" or d21 == "falling")}


def _last_broken(path: List[Optional[int]], j: int) -> Optional[int]:
    """Most recent session before index j whose geometric stage is 3 or 4; None when none is readable."""
    i = j - 1
    while i >= 0 and path[i] is not None:
        if path[i] in BROKEN:
            return i
        i -= 1
    return None


def _anchor(rc: Dict[int, dict], last: int, W: int, P: dict) -> Optional[Tuple[int, int]]:
    """(window, index) of the anchor reclaim: the later current reclaim within W (sessions_ago ≤ W)."""
    cands = [(rc[k]["current"], k) for k in (P["fast"], P["slow"])
             if rc[k]["current"] is not None and last - rc[k]["current"] <= W]
    if not cands:
        return None
    idx, k = max(cands, key=lambda t: (t[0], t[1]))
    return k, idx


def facts(closed_res: dict, ctx: Optional[dict] = None) -> dict:
    """Everything the sections need, independent of W and L. `skip` is set when the name is unreadable or an ETF."""
    ctx = ctx or {}
    P = params()
    skip, why = _unreadable(closed_res, ctx, P)
    out: dict = {"skip": skip, "skip_reason": why, "P": P}
    if skip:
        return out
    df = closed_res["closed"]
    days = [_iso(t) for t in df.index]
    m2 = _ma200(df, P)
    if m2["now"] is None or m2["falling"] is None or m2["under_now"] is None:
        out.update(skip=SKIP_MA200_UNKNOWN, skip_reason="200-day position or slope unknown")
        return out
    row = ctx.get("scan_row")
    if isinstance(row, dict) and row.get("is_etf") is True:
        out.update(skip=SKIP_ETF, skip_reason="ETF (the scan's is_etf)")
        return out
    s_full = _stage_reader(df)
    now = s_full(0)
    if now is None:
        out.update(skip=SKIP_SHORT, skip_reason="stage unknown")
        return out
    out.update(df=df, days=days, m2=m2, path=stage_path(df, P), stage_full=s_full, now=now,
               rc={k: reclaim_read(df, k, P) for k in (P["fast"], P["slow"])})
    return out


# ── sections (W, L) ────────────────────────────────────────────────────────────────────────────────────────────────
def classify(F: dict, W: int, L: int) -> dict:
    """{section | None, skip | None, anchor, last_broken, prior_stage, sub, tags} for one chip pair."""
    if F.get("skip"):
        return {"section": None, "skip": F["skip"]}
    P, df, rc, path, s_full = F["P"], F["df"], F["rc"], F["path"], F["stage_full"]
    last = len(df) - 1
    st_now, vol_flag = F["now"]
    within = [(k, rc[k]["current"]) for k in (P["fast"], P["slow"])
              if rc[k]["current"] is not None and last - rc[k]["current"] <= W]
    res = {"section": None, "skip": None, "anchor": None, "last_broken": None, "prior_stage": None, "sub": None,
           "tags": []}
    if st_now == S2:
        not2 = []
        for k, j in within:
            pr = s_full(last - (j - 1))
            if pr is None:
                res["skip"] = SKIP_SHORT
                return res
            if pr[0] != S2:
                not2.append((k, j, pr))
        if not not2:
            res["skip"] = SKIP_S2_STEADY
            return res
        k, j, pr = max(not2, key=lambda t: (t[1], t[0]))
        res.update(section="4", anchor=(k, j), prior_stage=pr, last_broken=_last_broken(path, j))
        return res
    if st_now == S3 and vol_flag:
        res["skip"] = SKIP_VOL_ONLY
        return res
    anc = _anchor(rc, last, W, P)
    if anc is None:
        res["skip"] = SKIP_NO_RECLAIM
        return res
    k, j = anc
    res["anchor"] = anc
    res["prior_stage"] = s_full(last - (j - 1))
    lb = _last_broken(path, j)
    res["last_broken"] = lb
    slow = rc[P["slow"]]
    slow_within = slow["current"] is not None and last - slow["current"] <= W
    if slow_within:
        res["sub"] = SUB_50
    elif slow["above"][last] is True:
        res["sub"] = SUB_35_50_HELD
    else:
        res["sub"] = SUB_35_ONLY
    m2 = F["m2"]
    if m2["under_now"] and m2["falling"]:
        res["section"] = "1"
        return res
    if m2["falling"]:
        res["tags"].append(TAG_200_FALLING)
    if lb is not None and j - lb <= L:
        res["section"] = "2"
        if st_now == S3:
            res["tags"].append(TAG_STILL_S3)
        return res
    m200 = m2["series"]
    c_prior = float(df["close"].iloc[j - 1])
    if _above(c_prior, m200[j - 1], P["dp"]) is False:
        res["section"] = "3a"
        m150 = df["close"].astype(float).rolling(P["mid"]).mean().tolist()
        if _f(m150[j - 1]) is not None and _f(m200[j - 1]) is not None and m150[j - 1] > m200[j - 1]:
            res["tags"].append(TAG_150_OVER_200)
        return res
    res["section"] = "3b"
    return res


# ── the row ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _ma_order(vals: Dict[int, Optional[float]], dp: int) -> Optional[str]:
    if any(v is None for v in vals.values()):
        return None
    ks = sorted(vals, key=lambda k: (-_r(vals[k], dp), k))
    parts = [str(ks[0])]
    for a, b in zip(ks, ks[1:]):
        parts.append("=" if _r(vals[a], dp) == _r(vals[b], dp) else ">")
        parts.append(str(b))
    return " ".join(parts)


def _reclaim_fields(F: dict, k: int, as_of: str) -> dict:
    P, df, days = F["P"], F["df"], F["days"]
    rc = F["rc"][k]
    dp = P["dp"]
    last = len(df) - 1
    ma = _f(rc["ma"][last])
    close = float(df["close"].iloc[last])
    cur, ref = rc["current"], rc["last_up"]
    why = rc["current_reason"]
    out = {
        "kind": "SMA",
        "window": k,
        "average": _fld(_r(ma, dp), R_SHORT, as_of),
        "gap_pct": _fld(None if ma is None or ma <= 0 else _r((close / ma - 1) * 100, dp), R_SHORT, as_of),
        "above_now": _fld(rc["above"][last], R_SHORT, as_of),
        "current": cur is not None,
        "reclaim_date": _fld(days[cur] if cur is not None else None, why, as_of),
        "sessions_ago": _fld(last - cur if cur is not None else None, why, as_of),
        "last_reclaim_date": _fld(days[ref] if ref is not None else None, R_NO_RECLAIM, as_of),
        "last_lost_date": _fld(days[rc["lost"]] if rc["lost"] is not None else (
            days[rc["last_down"]] if rc["last_down"] is not None else None), R_NO_RECLAIM, as_of),
        "held": _fld(rc["held"], R_NO_RECLAIM, as_of),
        "retests": _fld(rc["retests"], R_NO_RECLAIM, as_of),
        "last_retest_date": _fld(days[rc["retest_last"]] if rc["retest_last"] is not None else None,
                                 R_NO_RECLAIM if ref is None else "none_since_reclaim", as_of),
        "upcrosses": _fld(len(rc["upcrosses"]), None, as_of),
        "upcross_dates": [days[i] for i in rc["upcrosses"]],
        "upcross_window_sessions": P["upcross"],
    }
    if ref is not None and ref - 1 >= 0:
        stamp = pd.Timestamp(df.index[ref - 1])
        out["prior_close"] = _fld(_r(df["close"].iloc[ref - 1], dp), None, days[ref - 1])
        out["prior_average"] = _fld(_r(rc["ma"][ref - 1], dp), R_SHORT, days[ref - 1])
        out["prior_close_basis"] = _fld(BASIS_FULL_FETCH if stamp.hour in P["stamp_hours"] else BASIS_NOT_PROVABLE,
                                        None, days[ref - 1])
        out["reclaim_rel_volume"] = rel_volume(df, ref, P)
    else:
        for key in ("prior_close", "prior_average", "prior_close_basis", "reclaim_rel_volume"):
            out[key] = _fld(None, R_NO_RECLAIM, as_of)
    return out


def _template(F: dict, ctx: dict, as_of: str) -> dict:
    from sepa import trend_template
    P = F["P"]
    t = trend_template.evaluate(str(ctx.get("symbol") or ""), F["df"])
    if t is None:
        return {"passed": _fld(None, R_SHORT, as_of), "known": _fld(None, R_SHORT, as_of), "failed": [],
                "unknown": [], "rs": _fld(None, R_SHORT, as_of)}
    checks = dict(t.checks)
    row = ctx.get("scan_row")
    rs = _f(row.get("rs_rank")) if isinstance(row, dict) else None
    rs_reason = R_NOT_IN_SCAN if not isinstance(row, dict) else R_RS_UNKNOWN
    unknown = []
    if rs is None:
        checks.pop(TEMPLATE_RS_KEY, None)
        unknown.append(TEMPLATE_RS_KEY)
    else:
        checks[TEMPLATE_RS_KEY] = rs >= P["rs_min"]
    passed = sum(1 for v in checks.values() if v)
    return {"passed": _fld(passed, None, as_of), "known": _fld(len(checks), None, as_of),
            "failed": [k for k, v in checks.items() if not v], "unknown": unknown,
            "rs": _fld(int(rs) if rs is not None else None, rs_reason, ctx.get("scan_as_of")),
            "five_month": _fld(bool(t.preferred.get("ma200_trending_up_5mo")) if t.preferred else None, R_SHORT,
                               as_of)}


def _base(F: dict, as_of: str) -> dict:
    from sepa import vcp
    dp = F["P"]["dp"]
    b = vcp.detect(F["df"])
    if b is None:
        return {"title": BASE_TITLE, "has_base": _fld(None, R_SHORT, as_of), "depth_pct": _fld(None, R_SHORT, as_of),
                "pivot": _fld(None, R_SHORT, as_of), "stop": _fld(None, R_SHORT, as_of), "date_read": as_of}
    has = bool(b.get("has_base"))
    return {"title": BASE_TITLE, "has_base": _fld(has, None, as_of),
            "depth_pct": _fld(_r(b.get("base_depth_pct"), dp) if has else None, R_NO_BASE, as_of),
            "pivot": _fld(_r(b.get("pivot_buy_price"), dp) if has else None, R_NO_BASE, as_of),
            "stop": _fld(_r(b.get("suggested_stop"), dp) if has else None, R_NO_BASE, as_of),
            "date_read": as_of}


def _power_play(F: dict, as_of: str) -> dict:
    from sepa import power_play
    dp = F["P"]["dp"]
    p = power_play.detect(F["df"])
    if p is None:
        return {"title": BASE_TITLE, "is_power_play": _fld(None, R_SHORT, as_of),
                "gain_pct": _fld(None, R_SHORT, as_of), "pivot": _fld(None, R_SHORT, as_of),
                "stop": _fld(None, R_SHORT, as_of), "basis": "live power_play.detect"}
    yes = bool(p.get("is_power_play"))
    return {"title": BASE_TITLE, "is_power_play": _fld(yes, None, as_of),
            "gain_pct": _fld(_r(p.get("best_40d_gain_pct"), dp), None, as_of),
            "pivot": _fld(_r(p.get("pivot_buy_price"), dp) if yes else None, "not_a_power_play", as_of),
            "stop": _fld(_r(p.get("suggested_stop"), dp) if yes else None, "not_a_power_play", as_of),
            "basis": "live power_play.detect"}


def _liquidity(F: dict, as_of: str) -> dict:
    from sepa import adr
    P = F["P"]
    df = F["df"]
    if len(df) < P["liq_period"]:
        return {"avg_dollar_vol": _fld(None, R_SHORT, as_of), "liquid": _fld(None, R_SHORT, as_of)}
    lq = adr.liquidity_check(df, min_dollar_vol=P["liq_min"], period=P["liq_period"])
    return {"avg_dollar_vol": _fld(_f(lq.get("avg_dollar_vol")), R_SHORT, as_of),
            "liquid": _fld(bool(lq.get("liquid")), None, as_of), "floor": P["liq_min"]}


def _slopes(F: dict, as_of: str) -> dict:
    from chart_maps import golden_cross_tab as GC
    P, df = F["P"], F["df"]
    c = df["close"].astype(float)
    last = len(df) - 1
    out = {}
    for k in P["ma_set"]:
        vals = c.rolling(k).mean().tolist()
        out[str(k)] = {str(w): _fld(_r(GC.slope_pct(vals, last, w), P["dp"]), R_SHORT, as_of) for w in P["slopes"]}
    return out


def _position(F: dict, as_of: str) -> dict:
    P, df, m2 = F["P"], F["df"], F["m2"]
    c = df["close"].astype(float)
    last = len(df) - 1
    close = float(c.iloc[last])
    vals = {k: _f(c.rolling(k).mean().iloc[last]) for k in (P["slow"], P["mid"], P["long"])}

    def gap(m):
        return None if m is None or m <= 0 else _r((close / m - 1) * 100, P["dp"])
    return {"close": _fld(_r(close, P["dp"]), None, as_of),
            "gap_150_pct": _fld(gap(vals[P["mid"]]), R_SHORT, as_of),
            "gap_200_pct": _fld(gap(vals[P["long"]]), R_SHORT, as_of),
            "order": _fld(_ma_order(vals, P["dp"]), R_SHORT, as_of),
            "ma200_dir_20": _fld(m2["dir20"], R_SHORT, as_of),
            "ma200_dir_21": _fld(m2["dir21"], R_SHORT, as_of),
            "ma200_change_20_pct": _fld(_r(m2["pct20"], P["dp"]), R_SHORT, as_of),
            "under_200": _fld(m2["under_now"], R_SHORT, as_of)}


def _stage_fields(F: dict, c: dict, ctx: dict, as_of: str) -> dict:
    P, df, days, path = F["P"], F["df"], F["days"], F["path"]
    last = len(df) - 1
    st_now, vol_flag = F["now"]
    out = {"now": _fld(int(st_now), None, as_of), "now_volume_downgrade": bool(vol_flag),
           "geometric_now": _fld(path[last], R_SHORT, as_of)}
    anc = c.get("anchor")
    if anc is None:
        return out
    k, j = anc
    pr = c.get("prior_stage")
    out["anchor_window"] = k
    out["anchor_date"] = days[j]
    out["before_reclaim"] = _fld(int(pr[0]) if pr else None, R_SHORT, days[j - 1])
    out["before_reclaim_date"] = days[j - 1]
    lb = c.get("last_broken")
    out["last_broken"] = _fld(int(path[lb]) if lb is not None else None, R_NEVER_BROKEN, as_of)
    out["last_broken_date"] = days[lb] if lb is not None else None
    out["last_broken_sessions_before"] = _fld(j - lb if lb is not None else None, R_NEVER_BROKEN, as_of)
    m200 = F["m2"]["series"]
    m150 = df["close"].astype(float).rolling(P["mid"]).mean().tolist()
    out["under_200_before_reclaim"] = _fld(_above(float(df["close"].iloc[j - 1]), m200[j - 1], P["dp"]) is False
                                           if _f(m200[j - 1]) is not None else None, R_SHORT, days[j - 1])
    out["ma150_over_200_before_reclaim"] = _fld(
        bool(m150[j - 1] > m200[j - 1]) if _f(m150[j - 1]) is not None and _f(m200[j - 1]) is not None else None,
        R_SHORT, days[j - 1])
    start = j - max(P["l_chips"])
    out["path"] = collapse(path, days, start, last)
    if c.get("section") == "4":
        row = ctx.get("scan_row")
        nst = None
        if isinstance(row, dict) and "stage_turn" in row:
            nst = row.get("stage_turn") is not None
        out["in_new_stage2"] = _fld(nst, R_NOT_IN_SCAN if not isinstance(row, dict) else R_UNKNOWN,
                                    ctx.get("scan_as_of"))
    return out


def _chips(F: dict) -> dict:
    P = F["P"]
    return {str(w): {str(x): (lambda c: c["section"] or c["skip"])(classify(F, w, x)) for x in P["l_chips"]}
            for w in P["w_chips"]}


def read(closed_res: Optional[dict], ctx: Optional[dict] = None) -> dict:
    """One row (BT §2.6) or a skip. ctx: {symbol, scan_row (the latest scan's row or None), scan_as_of, session (the
    last completed session; stale check), W, L (chips; default the opening values), extra (context fields from
    `broken_trend_context.fields`)}.

    Always `state` "pool" for a listed row, "none" for a counted skip, "unreadable" for bars that cannot answer.
    `pivot`, `stop` and `cross` are always None: a reclaim is not a setup."""
    ctx = dict(ctx or {})
    sym = str(ctx.get("symbol") or "").upper()
    F = facts(closed_res or {}, ctx)
    P = F["P"]
    W = int(ctx["W"]) if ctx.get("W") is not None else P["w_open"]
    L = int(ctx["L"]) if ctx.get("L") is not None else P["l_open"]
    base = {"rule": rules.ref(RULE_ID), "symbol": sym, "pivot": None, "stop": None, "cross": None, "W": W, "L": L,
            "not_a_setup": NOT_A_SETUP}
    if F.get("skip"):
        st = "unreadable" if F["skip"] in UNREADABLE else "none"
        return {**base, "state": st, "section": None, "skip": F["skip"], "sub": None, "facts": {},
                "reasons": [F.get("skip_reason") or F["skip"]], "tags": [], "by_chip": None,
                "as_of": None}
    c = classify(F, W, L)
    as_of = F["days"][-1]
    by_chip = _chips(F)
    if c.get("skip"):
        st = "unreadable" if c["skip"] in UNREADABLE else "none"
        return {**base, "state": st, "section": None, "skip": c["skip"], "sub": None, "facts": {},
                "reasons": [c["skip"]], "tags": [], "by_chip": by_chip, "as_of": as_of}
    tags = list(c.get("tags") or [])
    row = ctx.get("scan_row")
    if not isinstance(row, dict):
        tags.append(TAG_TYPE_UNKNOWN)
    k, j = c["anchor"]
    rf = {str(w): _reclaim_fields(F, w, as_of) for w in (P["fast"], P["slow"])}
    if rf[str(k)]["prior_close_basis"]["value"] == BASIS_NOT_PROVABLE:
        tags.append(TAG_NOT_PROVABLE)
    sec = c["section"]
    sub = c["sub"] if sec == "2" else None
    facts_out = {
        "stage": _stage_fields(F, c, ctx, as_of),
        "reclaim": rf,
        "slopes": _slopes(F, as_of),
        "position": _position(F, as_of),
        "template": _template(F, ctx, as_of),
        "base": _base(F, as_of),
        "power_play": _power_play(F, as_of),
        "volume": {"reclaim_day": rf[str(k)]["reclaim_rel_volume"],
                   "last_day": rel_volume(F["df"], len(F["df"]) - 1, P)},
        "liquidity": _liquidity(F, as_of),
        "last_close_basis": _fld((closed_res or {}).get("closed_basis"), (closed_res or {}).get("reason"), as_of),
    }
    for key, val in (ctx.get("extra") or {}).items():
        facts_out[key] = val
    return {**base, "state": "pool", "section": sec, "skip": None, "title": SECTION_TITLES[sec],
            "text": SECTION_TEXT[sec], "sub": sub, "which": c["sub"], "facts": facts_out, "reasons": [],
            "tags": tags, "by_chip": by_chip, "as_of": as_of, "anchor": {"window": k, "date": F["days"][j]}}


__all__ = ["RULE_ID", "S1", "S2", "S3", "S4", "STAGE_LABELS", "NOT_A_SETUP", "OURS_35", "BASE_TITLE",
           "SECTION_TITLE", "SECTION_ORDER", "SECTION_TITLES", "SECTION_TEXT", "SKIPS", "UNREADABLE", "params", "stage3_band", "stage_path", "collapse", "reclaim_read",
           "rel_volume", "facts", "classify", "read"]
